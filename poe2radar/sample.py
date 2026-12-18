"""模板抽样:模板的每一步 → trade2 一口价搜索(匿名)→ 汇总定价 → 写 data/templates/<联赛>/。

每一步 1 次 search + 最多 2 次 fetch(前 20 条);限速由 TradeClient 按一半余量自动等待,
受限(RateLimitHit)、被拒(SessionInvalid)、网络出错(NetworkError)或任何意外异常都立即停止本轮
(不重试);单个查询出错(TradeError)跳过该模板。无论哪种,这一轮都照常落盘并在 latest.last_round 写明原因;
抽样前的准备(选联赛之后的定价锚、汇率等)失败也记一轮失败。
每轮有请求上限(--max-requests,默认 ROUND_REQUEST_BUDGET):再抽一步就会超过时主动停,记 capped,不算失败;
没抽到的模板下一轮按“最久没抽的先抽”接着来。多阶梯模板按 progress.json 记的进度从上次的下一步接着抽
(到末尾绕回 base,配方变 / 缓存坏就从 base 重来),免得每轮都卡在 base、尾部阶梯步永远抽不到。
没过市场闸(gate 不是 active)的模板只抽 base:闸只看 base,阶梯价要过了闸才会被用到;每天只抽得到约 24 步,
先把额度给“让模板过闸”(2026-12-18:白底开服 6 天每个只抽到 1–2 轮)。同理,最近一轮 base 已是 A/B、
只差一轮就过闸的模板排在最前(常见于开服当天那轮是 C),其余仍按“最久没抽的先抽”。
输出:
  data/templates/<联赛 slug>/<日期>.json   当天每一轮的全部结果(rounds 列表,追加)
  data/templates/<联赛 slug>/latest.json  每个模板每一步的最新汇总 + 值不值得 + 市场闸状态

用法(Mac,匿名直连):python -m poe2radar.sample [--league auto] [--only boots-ms-res,...] [--max-requests 24]
"""
import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from poe2radar.cxarchive import is_trade_league, slug
from poe2radar.units import unit_values
from poe2radar.pricing import evidence_url, listing_to_row, summarize, verdict
from poe2radar.templates import expand_steps, gate
from poe2radar.trade import NetworkError, RateLimitHit, SessionInvalid, TradeClient, TradeError, direct_transport

FETCH_TOP = 20
MIN_LIST_DIV = 0.05      # 低于这个价不值得挂单(用户可改)
STEP_MAX_REQUESTS = 1 + (FETCH_TOP + 9) // 10     # 一步最多 1 次 search + 2 次 fetch
# 每轮最多发这么多次请求就主动停。依据:2026-12-12 至 12-14 被 429 打断的 5 轮,出事前已完成 33–36 次请求
# (10 秒一发、连着发 340–360 秒),每次罚 600 秒且 429 响应不带限速头,是哪条规则没查明;取 24 留三成余量,
# 也给紧接着跑的挂单追踪留几次。0 = 不设上限。等每轮记下的限速头(rounds[].rate)攒够了再据此调。
ROUND_REQUEST_BUDGET = 24


class _Meter:
    """包一层交易站客户端:数本轮发了多少次请求,并记下 search / fetch 各自最近一次带限速头的响应。"""

    def __init__(self, client):
        self._client, self.sent, self.rate = client, 0, {}

    def _call(self, kind: str, fn, *args):
        self.sent += 1
        try:
            return fn(*args)
        finally:
            seen = getattr(self._client, "last_rate", None)
            if seen:                       # 429 响应不带限速头:保留出事前最后一次看到的
                self.rate[kind] = dict(seen)

    def search(self, league, query):
        return self._call("search", self._client.search, league, query)

    def fetch(self, ids, query_id):
        return self._call("fetch", self._client.fetch, ids, query_id)


def build_query(t: Dict, step: Dict, status: str = "securable") -> Dict:
    type_filters = {"category": {"option": t["category"]}, "rarity": {"option": t["rarity"]}}
    if t.get("ilvl_min"):
        type_filters["ilvl"] = {"min": t["ilvl_min"]}
    filters = {"type_filters": {"filters": type_filters}}
    if t.get("exclude_corrupted"):
        filters["misc_filters"] = {"filters": {"corrupted": {"option": "false"}}}
    q = {"status": {"option": status}, "filters": filters}
    if step["filters"]:
        q["stats"] = [{"type": "and", "filters": [{"id": f["stat"], "value": {"min": f["min"]}}
                                                 for f in step["filters"]]}]
    if t.get("base_type"):
        q["type"] = t["base_type"]
    return {"query": q, "sort": {"price": "asc"}}


def sample_step(client, league: str, t: Dict, step: Dict, rates: Dict[str, float],
                div_ex: float, ts: str, values: Optional[Dict[str, float]] = None) -> Dict:
    sr = client.search(league, build_query(t, step))
    ids = (sr.get("result") or [])[:FETCH_TOP]
    fetched = []
    for i in range(0, len(ids), 10):
        fetched += (client.fetch(ids[i:i + 10], sr["id"]).get("result") or [])
    rows = [listing_to_row(r, rates) for r in fetched if r]
    s = summarize(rows, min_unit_div=1 / div_ex, div_ex=div_ex, values=values)
    return dict(s, template=t["id"], step=step["key"], filters=step["filters"], ts=ts,
                query_id=sr["id"], total=sr.get("total"), evidence_url=evidence_url(league, sr["id"]),
                fees=[r["fee"] for r in rows if r])


def _history(league_dir: Path) -> List[Dict]:
    rounds = []
    for f in sorted(league_dir.glob("20*.json")):
        rounds += json.loads(f.read_text(encoding="utf-8")).get("rounds", [])
    rounds.sort(key=lambda r: r["ts"])
    return rounds


def _write_latest(league_dir: Path, league: str, templates: List[Dict], div_ex: float, ts: str,
                  values: Optional[Dict[str, float]] = None, last_round: Optional[Dict] = None) -> Dict:
    rounds = _history(league_dir)
    out = {"league": league, "updated": ts, "div_ex": div_ex, "min_list_div": MIN_LIST_DIV, "templates": {},
           "last_round": last_round}
    out["unit_div"] = values or unit_values(div_ex)
    for t in templates:
        base_hist = [r for rd in rounds for r in rd["results"] if r["template"] == t["id"] and r["step"] == "base"]
        state, reason = gate(t, base_hist)
        steps = {}
        for rd in rounds:                       # 新的覆盖旧的
            for r in rd["results"]:
                if r["template"] == t["id"]:
                    steps[r["step"]] = dict(r, verdict=verdict(r, MIN_LIST_DIV))
        out["templates"][t["id"]] = {"gate": state, "gate_reason": reason, "note": t.get("note", ""),
                                     "kind": t.get("kind", "rare"), "base_type": t.get("base_type"), "tag": t.get("tag"),
                                     "ilvl_min": t.get("ilvl_min"), "category": t.get("category"),
                                     "rarity": t.get("rarity"), "exclude_corrupted": bool(t.get("exclude_corrupted")),
                                     # 基础条件:热键“接近组合”在模板抽到第一轮之前就要用(12-18)
                                     "require": expand_steps(t)[0]["filters"],
                                     "steps": steps}
    (league_dir / "latest.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                                            encoding="utf-8")
    return out


def _last_sampled(league_dir: Path) -> Dict[str, str]:
    last = {}
    for rd in _history(league_dir) if league_dir.exists() else []:
        for r in rd["results"]:
            last[r["template"]] = max(last.get(r["template"], ""), r["ts"])
    return last


def order_by_staleness(templates: List[Dict], league_dir: Path) -> List[Dict]:
    """最久没抽到的模板排前面(从没抽过的最先),这样某一轮被限速截断时,下一轮从被落下的模板接着抽。"""
    last = _last_sampled(league_dir)
    return sorted(templates, key=lambda t: last.get(t["id"], ""))


def _load_progress(league_dir: Path) -> Dict[str, Dict]:
    """读每个模板上一轮抽到哪一步。文件不存在 / 坏了 / 旧格式都当没有进度(从 base 重来)。"""
    f = league_dir / "progress.json"
    if not f.exists():
        return {}
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def _steps_fingerprint(t: Dict, steps: List[Dict]) -> str:
    """本模板所有步骤实际发出的查询(含全部过滤器,按顺序)的确定性指纹。
    只比步 key 不够:改 ilvl_min / category / rarity / require 等会让查询变、步 key 却不变;
    指纹覆盖整条 build_query,这些一变就变,触发从 base 重来。"""
    payload = json.dumps([build_query(t, s) for s in steps], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _resume_index(keys: List[str], fp: str, entry: Optional[Dict]) -> int:
    """上一轮抽到 entry['done'] 这一步,这一轮从下一步接着抽(到末尾绕回 base)。
    存的查询指纹和现在不一致(配方改了 / 旧缓存 / 旧格式没指纹)就从头(base)开始。"""
    if (isinstance(entry, dict) and entry.get("fp") == fp
            and entry.get("done") in keys):
        return (keys.index(entry["done"]) + 1) % len(keys)
    return 0


def _atomic_write(path: Path, text: str) -> None:
    """临时文件写好再原子替换:中途崩溃不会留下写了一半的游标文件。"""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def is_due(t: Dict, last_ts: Optional[str], now_ts: str) -> bool:
    """every_hours>0 的模板(如白装底子)距上次抽样不足这么多小时就跳过,省额度。"""
    eh = t.get("every_hours", 0)
    if not eh or not last_ts:
        return True
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    gap = datetime.strptime(now_ts, fmt) - datetime.strptime(last_ts, fmt)
    return gap.total_seconds() >= eh * 3600 - 600


def _gate_states(templates: List[Dict], league_dir: Path) -> Dict[str, str]:
    """抽样前按已有记录算每个模板现在的市场闸状态(和 _write_latest 同一个 gate)。
    另标 near:没过闸、但最近一轮 base 已是 A/B 且没饱和,再抽一轮好的就过闸。"""
    rounds = _history(league_dir) if league_dir.exists() else []
    states = {}
    for t in templates:
        base_hist = [r for rd in rounds for r in rd["results"] if r["template"] == t["id"] and r["step"] == "base"]
        state = gate(t, base_hist)[0]
        if (state == "trial" and base_hist and base_hist[-1].get("confidence") in ("A", "B")
                and not base_hist[-1].get("saturated")):
            state = "near"
        states[t["id"]] = state
    return states


def run(league: str, templates: List[Dict], client, rates: Dict[str, float], div_ex: float,
        out_dir: Path, ts: Optional[str] = None, values: Optional[Dict[str, float]] = None,
        max_requests: int = 0) -> Dict:
    ts = ts or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    results, stopped, errors, capped = [], None, [], False
    client = _Meter(client)
    league_dir = Path(out_dir) / slug(league)
    last = _last_sampled(league_dir)
    progress = _load_progress(league_dir)      # 上一轮每个模板抽到哪一步
    states = _gate_states(templates, league_dir)
    ordered = order_by_staleness(templates, league_dir)
    ordered = [t for t in ordered if states.get(t["id"]) == "near"] + [t for t in ordered if states.get(t["id"]) != "near"]
    for t in ordered:
        if t.get("status") == "retired" or not is_due(t, last.get(t["id"]), ts):
            continue
        steps = expand_steps(t)
        keys = [s["key"] for s in steps]
        fp = _steps_fingerprint(t, steps)
        start = _resume_index(keys, fp, progress.get(t["id"]))   # 从上次抽到的下一步接着抽(绕回 base)
        todo = steps[start:] + steps[:start]
        if states.get(t["id"]) != "active":
            todo = steps[:1]                   # 没过闸只抽 base(见文件头)
        for step in todo:
            if max_requests and client.sent + STEP_MAX_REQUESTS > max_requests:
                capped = True              # 再抽一步可能超过本轮上限:主动停,不去撞限速
                break
            try:
                results.append(sample_step(client, league, t, step, rates, div_ex, ts, values))
                progress[t["id"]] = {"fp": fp, "done": step["key"]}   # 抽成功才记进度(指纹 + 抽到哪步)
            except (RateLimitHit, SessionInvalid, NetworkError) as e:
                stopped = f"{type(e).__name__}: {e}"
                break
            except TradeError as e:          # 查询本身有问题(如开服后 stat id 变了):跳过这个模板,继续下一个
                errors.append({"template": t["id"], "step": step["key"], "error": str(e)[:300]})
                break
            except Exception as e:           # 意外异常(程序 bug 等):停下本轮,但照常落盘,不能无声退出
                stopped = f"{type(e).__name__}: {str(e)[:300]}(模板 {t['id']} 步骤 {step['key']})"
                break
        if stopped or capped:
            break
    league_dir.mkdir(parents=True, exist_ok=True)
    day_file = league_dir / f"{ts[:10]}.json"
    day = json.loads(day_file.read_text(encoding="utf-8")) if day_file.exists() else {"league": league, "rounds": []}
    day["rounds"].append({"ts": ts, "div_ex": div_ex, "unit_div": values or unit_values(div_ex), "stopped": stopped,
                          "capped": capped, "requests": client.sent, "rate": client.rate,
                          "errors": errors, "results": results})
    day_file.write_text(json.dumps(day, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    _write_latest(league_dir, league, templates, div_ex, ts, values,
                  last_round={"ts": ts, "results": len(results), "stopped": stopped, "errors": errors,
                              "capped": capped, "requests": client.sent})
    _atomic_write(league_dir / "progress.json",
                  json.dumps(progress, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    return {"results": len(results), "stopped": stopped, "errors": errors, "day_file": str(day_file),
            "capped": capped, "requests": client.sent}


def record_failed_round(league: str, out_dir: Path, reason: str, ts: Optional[str] = None) -> Path:
    """抽样前的准备就失败了(没有定价锚等):记一轮空的失败轮次;latest.json 只更新 last_round,价格数据不动。"""
    ts = ts or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    league_dir = Path(out_dir) / slug(league)
    league_dir.mkdir(parents=True, exist_ok=True)
    day_file = league_dir / f"{ts[:10]}.json"
    day = json.loads(day_file.read_text(encoding="utf-8")) if day_file.exists() else {"league": league, "rounds": []}
    day["rounds"].append({"ts": ts, "div_ex": None, "unit_div": None, "stopped": reason, "errors": [], "results": []})
    day_file.write_text(json.dumps(day, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    lf = league_dir / "latest.json"
    if lf.exists():
        latest = json.loads(lf.read_text(encoding="utf-8"))
        latest["last_round"] = {"ts": ts, "results": 0, "stopped": reason, "errors": []}
        lf.write_text(json.dumps(latest, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return day_file


def pick_trade_league(leagues_doc: Dict) -> str:
    for lg in leagues_doc.get("result", []):
        if lg.get("realm", "poe2") == "poe2" and is_trade_league(lg["id"]):
            return lg["id"]
    return "Standard"


def rates_from_ninja(snapshot: Optional[Dict], div_ex: float) -> Dict[str, float]:
    rates = {"divine": 1.0}
    for r in (snapshot or {}).get("rows", []):
        if r.get("category") == "Currency" and isinstance(r.get("divine"), (int, float)) and r["divine"] > 0:
            rates[r["id"]] = r["divine"]
    rates["divine"] = 1.0
    rates["exalted"] = 1 / div_ex
    return rates


def main(argv=None) -> int:
    import yaml

    from poe2radar.anchor import anchor_for

    ap = argparse.ArgumentParser()
    ap.add_argument("--league", default="auto")
    ap.add_argument("--templates", default="strategy/templates.yaml")
    ap.add_argument("--out", default="data/templates")
    ap.add_argument("--only", default="", help="只抽这些模板 id,逗号分隔")
    ap.add_argument("--lock", default="state/anon.lock")
    ap.add_argument("--max-requests", type=int, default=ROUND_REQUEST_BUDGET,
                    help="本轮最多发多少次请求,再抽一步会超过就主动停;0 = 不设上限")
    a = ap.parse_args(argv)
    league = a.league
    if league == "auto":
        league = pick_trade_league(json.loads(Path("data/ref/leagues.json").read_text(encoding="utf-8")))
    templates = []
    for f in (Path(a.templates), Path("strategy/bases.yaml")):     # 稀有装模板 + 白装底子模板
        if f.exists():
            templates += (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("templates") or []
    if a.only:
        wanted = set(a.only.split(","))
        templates = [t for t in templates if t["id"] in wanted]
    try:
        anc = anchor_for(league)
        ninja_file = Path("data/prices") / slug(league) / "latest.json"
        snapshot = json.loads(ninja_file.read_text(encoding="utf-8")) if ninja_file.exists() else None
        rates = rates_from_ninja(snapshot, anc["div_ex"])
        values = unit_values(anc["div_ex"], anc.get("ex_per_chaos"))
        Path(a.lock).parent.mkdir(parents=True, exist_ok=True)
        client = TradeClient(None, Path(a.lock), transport=direct_transport, rate_state_file="state/rate_state.json",
                             min_interval=10.0)
    except Exception as e:
        reason = f"准备阶段失败 {type(e).__name__}: {str(e)[:300]}"
        f = record_failed_round(league, Path(a.out), reason)
        print(f"{league}:本轮抽样失败,0 步;{reason} → 已记入 {f}")
        return 2
    t0 = time.time()
    s = run(league, templates, client, rates, anc["div_ex"], Path(a.out), values=values,
            max_requests=a.max_requests)
    if s["stopped"]:
        how = "中途停止:" + s["stopped"]
    elif s["capped"]:
        how = f"达到本轮请求上限 {a.max_requests}(已发 {s['requests']} 次),主动停,没抽到的模板下一轮接着抽"
    else:
        how = "无中断"
    print(f"{league}:{s['results']} 步完成,用时 {time.time() - t0:.0f} 秒;1 Div = {anc['div_ex']:.0f} Ex"
          + (f";1 C = {anc['ex_per_chaos']:.2f} Ex" if anc.get('ex_per_chaos') else ";缺 C 汇率") +
          f"({anc['source']});{how};"
          f"查询出错跳过 {len(s['errors'])} 个模板 → {s['day_file']}")
    for e in s["errors"]:
        print(f"  跳过 {e['template']}({e['step']}):{e['error']}")
    return 0 if not s["stopped"] else 2


if __name__ == "__main__":
    sys.exit(main())
