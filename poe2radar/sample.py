"""模板抽样:模板的每一步 → trade2 一口价搜索(匿名)→ 汇总定价 → 写 data/templates/<联赛>/。

每一步 1 次 search + 最多 2 次 fetch(前 20 条);限速由 TradeClient 按一半余量自动等待,
受限(RateLimitHit)、被拒(SessionInvalid)、网络出错(NetworkError)或任何意外异常都立即停止本轮
(不重试);单个查询出错(TradeError)跳过该模板。无论哪种,这一轮都照常落盘并在 latest.last_round 写明原因;
抽样前的准备(选联赛之后的定价锚、汇率等)失败也记一轮失败。
输出:
  data/templates/<联赛 slug>/<日期>.json   当天每一轮的全部结果(rounds 列表,追加)
  data/templates/<联赛 slug>/latest.json  每个模板每一步的最新汇总 + 值不值得 + 市场闸状态

用法(Mac,匿名直连):python -m poe2radar.sample [--league auto] [--only boots-ms-res,...]
"""
import argparse
import json
import sys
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
                                     "kind": t.get("kind", "rare"), "base_type": t.get("base_type"),
                                     "ilvl_min": t.get("ilvl_min"), "category": t.get("category"),
                                     "rarity": t.get("rarity"), "exclude_corrupted": bool(t.get("exclude_corrupted")),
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


def is_due(t: Dict, last_ts: Optional[str], now_ts: str) -> bool:
    """every_hours>0 的模板(如白装底子)距上次抽样不足这么多小时就跳过,省额度。"""
    eh = t.get("every_hours", 0)
    if not eh or not last_ts:
        return True
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    gap = datetime.strptime(now_ts, fmt) - datetime.strptime(last_ts, fmt)
    return gap.total_seconds() >= eh * 3600 - 600


def run(league: str, templates: List[Dict], client, rates: Dict[str, float], div_ex: float,
        out_dir: Path, ts: Optional[str] = None, values: Optional[Dict[str, float]] = None) -> Dict:
    ts = ts or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    results, stopped, errors = [], None, []
    last = _last_sampled(Path(out_dir) / slug(league))
    for t in order_by_staleness(templates, Path(out_dir) / slug(league)):
        if t.get("status") == "retired" or not is_due(t, last.get(t["id"]), ts):
            continue
        for step in expand_steps(t):
            try:
                results.append(sample_step(client, league, t, step, rates, div_ex, ts, values))
            except (RateLimitHit, SessionInvalid, NetworkError) as e:
                stopped = f"{type(e).__name__}: {e}"
                break
            except TradeError as e:          # 查询本身有问题(如开服后 stat id 变了):跳过这个模板,继续下一个
                errors.append({"template": t["id"], "step": step["key"], "error": str(e)[:300]})
                break
            except Exception as e:           # 意外异常(程序 bug 等):停下本轮,但照常落盘,不能无声退出
                stopped = f"{type(e).__name__}: {str(e)[:300]}(模板 {t['id']} 步骤 {step['key']})"
                break
        if stopped:
            break
    league_dir = Path(out_dir) / slug(league)
    league_dir.mkdir(parents=True, exist_ok=True)
    day_file = league_dir / f"{ts[:10]}.json"
    day = json.loads(day_file.read_text(encoding="utf-8")) if day_file.exists() else {"league": league, "rounds": []}
    day["rounds"].append({"ts": ts, "div_ex": div_ex, "unit_div": values or unit_values(div_ex), "stopped": stopped,
                          "errors": errors, "results": results})
    day_file.write_text(json.dumps(day, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    _write_latest(league_dir, league, templates, div_ex, ts, values,
                  last_round={"ts": ts, "results": len(results), "stopped": stopped, "errors": errors})
    return {"results": len(results), "stopped": stopped, "errors": errors, "day_file": str(day_file)}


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
    s = run(league, templates, client, rates, anc["div_ex"], Path(a.out), values=values)
    print(f"{league}:{s['results']} 步完成,用时 {time.time() - t0:.0f} 秒;1 Div = {anc['div_ex']:.0f} Ex"
          + (f";1 C = {anc['ex_per_chaos']:.2f} Ex" if anc.get('ex_per_chaos') else ";缺 C 汇率") +
          f"({anc['source']});{'中途停止:' + s['stopped'] if s['stopped'] else '无中断'};"
          f"查询出错跳过 {len(s['errors'])} 个模板 → {s['day_file']}")
    for e in s["errors"]:
        print(f"  跳过 {e['template']}({e['step']}):{e['error']}")
    return 0 if not s["stopped"] else 2


if __name__ == "__main__":
    sys.exit(main())
