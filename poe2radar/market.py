"""买家视角的市场查询(AW-C2):按“谁能用、预算、通用指标下限”搜一口价挂单,可选在用户 build 上逐件模拟,
标出增益对价格的前沿。

仪器只管怎么查、怎么算;查什么(哪个部件、哪些下限)由调用方决定。交易站不能按“对我的增益”排序,所以分两步:
查询只负责不漏(类别、需求等级、预算、通用指标下限,按价格升序),取回后逐件模拟再排。

额度:每次调用固定 1 次 search + 最多 2 次 fetch(前 20 条),走 TradeClient(匿名、只读、限速用一半余量),
与每日抽样共用 state/ 下的限速状态;受限时直接报错,不重试。结果写 data/research/market/<编号>.json(不存卖家账号)。

模拟的增益是对"主技能"算的。build 里有技能宝石时必须用 main_skill 说明按哪个技能算(AW-C7):
引擎不会替你挑,主技能没伤害时它还会悄悄改成默认攻击,那样排出来的前沿是错的。

用法(在仓库根目录):
  python -m poe2radar.market --category weapon.dagger --req-level-max 31 --price-max 5 --currency chaos \\
      --min dps=110 --fetch 10 --slot "Weapon 1" --main-skill "Shadow Assault" --note "主手升级"
"""
import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from poe2radar import pobxml, simulate
from poe2radar.pricing import evidence_url, listing_to_row
from poe2radar.trade import NetworkError, RateLimitHit, SessionInvalid, TradeError

EQUIP = ("damage", "aps", "crit", "dps", "pdps", "edps", "ar", "ev", "es", "block", "spirit", "rune_sockets")
MOD_KEYS = ("explicitMods", "fracturedMods", "desecratedMods", "craftedMods", "enchantMods", "runeMods")
MARKUP = re.compile(r"\[([^\]|]+)(?:\|([^\]]+))?\]")
MAX_FETCH = 20
# 排前沿可选的目标:主技能的主 DPS、命中 DPS、持续伤害 DPS、有效生命。后两项伤害直接取引擎给的变化。
OBJECTIVES = {"dps_pct": "主 DPS", "hit_pct": "命中", "dot_pct": "持续伤害", "ehp_pct": "有效生命"}
ENGINE_PCT = {"hit_pct": "TotalDPS", "dot_pct": "TotalDotDPS"}
OUT = Path("data/research/market")


def build_query(category: str, rarity: Optional[str] = "rare", base_type: Optional[str] = None,
                req_level_max: Optional[int] = None, price_max: Optional[float] = None,
                currency: Optional[str] = None, mins: Optional[Dict[str, float]] = None,
                exclude_corrupted: bool = True, price_min: Optional[float] = None,
                maxs: Optional[Dict[str, float]] = None) -> Dict:
    """mins / maxs 的键:交易站装备过滤项(dps、pdps、edps、ar、ev、es…,见 EQUIP)或词条编号(explicit.stat_X、pseudo.…)。
    同一个键上下限都给且相等 = 把这条数值锁死(和交易站页面上 min、max 填同一个数一样),用来做只命中某一件的链接。"""
    type_filters = {"category": {"option": category}}
    if rarity:
        type_filters["rarity"] = {"option": rarity}
    filters: Dict[str, Dict] = {"type_filters": {"filters": type_filters}}
    if req_level_max is not None:
        filters["req_filters"] = {"filters": {"lvl": {"max": req_level_max}}}
    equip, stat_vals = {}, {}
    for bound, vals in (("min", mins), ("max", maxs)):
        for k, v in (vals or {}).items():
            if k in EQUIP:
                equip.setdefault(k, {})[bound] = v
            elif "." in k:
                stat_vals.setdefault(k, {})[bound] = v
            else:
                raise ValueError(f"不认识的{'下限' if bound == 'min' else '上限'} {k}:"
                                 f"要么是装备过滤项 {EQUIP},要么是词条编号(如 explicit.stat_123)")
    stats = [{"id": k, "value": v} for k, v in stat_vals.items()]
    if equip:
        filters["equipment_filters"] = {"filters": equip}
    if price_max is not None or price_min is not None:
        if not currency:
            raise ValueError("给了 price_max / price_min 就要给 currency(chaos / exalted / divine)")
        price = {"min": price_min} if price_min is not None else {}       # 最低价:看贵的那一头(按价升序,从这个价往上取)
        if price_max is not None:
            price["max"] = price_max
        filters["trade_filters"] = {"filters": {"price": dict(price, option=currency)}}
    if exclude_corrupted:
        filters["misc_filters"] = {"filters": {"corrupted": {"option": "false"}}}
    q: Dict = {"status": {"option": "securable"}, "filters": filters}
    if stats:
        q["stats"] = [{"type": "and", "filters": stats}]
    if base_type:
        q["type"] = base_type
    return {"query": q, "sort": {"price": "asc"}}


def _clean(s: str) -> str:
    return MARKUP.sub(lambda m: m.group(2) or m.group(1), s)


def _mods(item: Dict, key: str) -> List[str]:
    out = []
    for m in item.get(key) or []:
        d = m.get("description") if isinstance(m, dict) else m
        if d and not d.startswith("Bonded:"):        # 命定词条要特定条件才生效,不算进模拟
            out.append(_clean(d))
    return out


def item_text(item: Dict) -> str:
    """交易站 fetch 的物品 → PoB 认的物品文字(what-if equip 的输入)。"""
    quality = next((p["values"][0][0] for p in item.get("properties") or [] if p.get("type") == 6 and p.get("values")),
                   None)
    implicits = _mods(item, "implicitMods")
    lines = ["Rarity: " + (item.get("rarity") or "Rare").upper(), item.get("name") or item.get("typeLine") or "",
             item.get("baseType") or ""]
    if quality:
        lines.append(f"Quality: {quality}")
    lines += [f"Item Level: {item.get('ilvl')}", f"Implicits: {len(implicits)}"] + implicits
    seen = set()
    for key in MOD_KEYS:
        for d in _mods(item, key):
            if d not in seen:
                seen.add(d)
                lines.append(d)
    return "\n".join(lines) + "\n"


def _req_level(item: Dict) -> Optional[int]:
    for r in item.get("requirements") or []:
        if "Level" in (r.get("name") or "") and r.get("values"):
            v = str(r["values"][0][0])
            return int(v) if v.isdigit() else None
    return None


def search(client, league: str, query: Dict, rates: Dict[str, float], fetch: int = 10) -> Dict:
    sr = client.search(league, query)
    ids = (sr.get("result") or [])[:max(1, min(int(fetch), MAX_FETCH))]
    fetched, n_fetch, stopped = [], 0, None
    for i in range(0, len(ids), 10):
        try:
            fetched += client.fetch(ids[i:i + 10], sr["id"]).get("result") or []
        except (NetworkError, RateLimitHit) as e:      # 搜索已经花掉:留下已有结果并写明原因,不重试
            stopped = f"{type(e).__name__}: {str(e)[:200]}"
            break
        n_fetch += 1
    rows = []
    for r in fetched:
        p = listing_to_row(r, rates) if r else None
        if not p:
            continue
        item, ext = r.get("item") or {}, (r.get("item") or {}).get("extended") or {}
        rows.append({"id": r.get("id"), "name": item.get("name"), "base": item.get("baseType"), "ilvl": item.get("ilvl"),
                     "req_level": _req_level(item), "price": f"{p['amount']:g} {p['currency']}",
                     "price_div": p["price_div"], "dps": ext.get("dps"), "pdps": ext.get("pdps"),
                     "edps": ext.get("edps"), "text": item_text(item)})
    out = {"query_id": sr["id"], "total": sr.get("total"), "url": evidence_url(league, sr["id"]), "rows": rows,
           "calls": {"search": 1, "fetch": n_fetch}}
    if stopped:
        out["stopped"] = stopped
    return out


def _pct(before: Optional[float], after: Optional[float]) -> Optional[float]:
    if not isinstance(before, (int, float)) or not isinstance(after, (int, float)) or not before:
        return None
    return round((after - before) / abs(before) * 100, 2)


class MainSkillCalibrated(RuntimeError):
    """引擎载入 build 时暗中把主技能换成了别的组:前沿会基于错误技能,必须取消模拟。
    专门一类,好跟普通引擎故障(超时、退出码、交易错误)区分开,不被 except RuntimeError 误吞。"""


def pick_main_skill(code: str, main_skill: Optional[str]) -> str:
    """把 build 的主技能组指到 main_skill,返回新的 build 码。按哪个技能算增益必须明确:
    build 没有技能宝石(技能没导入)→ 报错,不回退到默认攻击;有技能却没说 main_skill → 报错并列出候选。"""
    xml = pobxml.decode(code)
    names = [n for n in pobxml.skill_names(xml) if n]
    if not names:
        raise ValueError("这份 build 没有技能宝石,无法按主技能算增益;不回退到默认攻击,请换一份带技能的 build")
    if not main_skill:
        raise ValueError(f"这份 build 有 {len(names)} 个技能,要用 main_skill 说明增益按哪个算:{'、'.join(names)}")
    return pobxml.encode(pobxml.set_main_skill(xml, main_skill))


def simulate_rows(rows: List[Dict], slot: str, build_code_file: Path, runner=None,
                  preloaded_warnings=None) -> Dict:
    """逐件换上去模拟(不保存到 build)。用结果里换装前后的主 DPS 与有效生命算百分比;单件失败记下原因,不中断。
    返回 load_warnings(载入时引擎自己做的修正,比如主技能没伤害时改成别的技能)和 baseline(换装前的绝对值)。
    preloaded_warnings: 外部已做过 load 时传入 fixupWarnings 列表,跳过内部 load(守护进程只载入一次)。"""
    if preloaded_warnings is None:
        loaded = simulate.run(["load", "--file", str(build_code_file)], runner)
        lw: List[str] = list(loaded.get("fixupWarnings") or [])
    else:
        lw = list(preloaded_warnings)
    base: Dict[str, float] = {}
    for r in rows:
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
            fh.write(r["text"])
        try:
            res = simulate.run(["what-if", "equip", "--slot", slot, "--item-file", fh.name], runner)
            b, a = res.get("before") or {}, res.get("after") or {}
            r["sim"] = {"dps_key": b.get("primaryDpsKey"), "dps_pct": _pct(b.get("primaryDps"), a.get("primaryDps")),
                        "ehp_pct": _pct(b.get("totalEhp"), a.get("totalEhp")), "warnings": res.get("warnings") or []}
            delta = res.get("delta") or {}
            r["sim"].update({k: delta[m]["deltaPct"] for k, m in ENGINE_PCT.items() if m in delta})   # 引擎只列有变化的
            if isinstance(b.get("primaryDps"), (int, float)):
                base.setdefault("dps", b["primaryDps"])
            for k, m in ENGINE_PCT.items():
                if m in delta:
                    base.setdefault(k[:-4], delta[m]["before"])
        except RuntimeError as e:
            r["sim"] = {"error": str(e)[:300]}
        finally:
            os.unlink(fh.name)
    return {"load_warnings": lw, "baseline": base}


def mark_frontier(rows: List[Dict], key: str = "dps_pct") -> None:
    """前沿:增益为正,且没有同价或更便宜的挂单增益不低于它。"""
    best = 0.0
    for r in sorted(rows, key=lambda r: (r["price_div"], -((r.get("sim") or {}).get(key) or float("-inf")))):
        g = (r.get("sim") or {}).get(key)
        r["frontier"] = g is not None and g > best
        if r["frontier"]:
            best = g


def run(client, league: str, query: Dict, rates: Dict[str, float], fetch: int = 10, slot: Optional[str] = None,
        build_code_file: Optional[Path] = None, build_meta: Optional[Dict] = None, objective: str = "dps_pct",
        note: str = "", runner=None, out_dir: Path = OUT, today: Optional[str] = None,
        main_skill: Optional[str] = None) -> Dict:
    sim = bool(slot and build_code_file)
    sim_file: Optional[Path] = None
    if sim:
        # AW-C7 preflight:pick_main_skill 在花交易站额度之前校验主技能——没技能宝石或没指定 main_skill
        # 都报错(有技能时列出候选),一律不回退到默认攻击
        code = Path(build_code_file).read_text(encoding="utf-8")
        picked = pick_main_skill(code, main_skill)
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
            fh.write(picked)
        sim_file = Path(fh.name)
    try:
        res = search(client, league, query, rates, fetch)
        rec = {"id": "", "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "kind": "market",
               "note": note, "league": league, "query": query, **res}
        if sim:
            # 引擎 load 在交易站搜索之后、what-if 之前;每次 run() 独立载入,避免守护进程被并发调用覆盖
            loaded = simulate.run(["load", "--file", str(sim_file)], runner)
            load_warnings = list(loaded.get("fixupWarnings") or [])
            # 若引擎暗中换了主技能,立即拒绝,不跑任何 what-if
            if any("Main skill calibrated" in w for w in load_warnings):
                raise MainSkillCalibrated(
                    f"引擎载入时切换了主技能(fixupWarnings: {load_warnings!r});"
                    "前沿基于错误技能,模拟已取消。搜索额度已用。"
                )
            info = simulate_rows(rec["rows"], slot, sim_file, runner, preloaded_warnings=load_warnings)
            mark_frontier(rec["rows"], objective)
            rec.update(slot=slot, objective=objective, main_skill=main_skill,
                       build=simulate.build_block(code, build_meta), **info)
    finally:
        if sim_file is not None and sim_file.exists():
            sim_file.unlink()
    return simulate.write_record(rec, out_dir, today or datetime.now().strftime("%Y-%m-%d"))


def render(rec: Dict) -> str:
    lines = [f"{rec['league']}:符合条件的一口价挂单共 {rec['total']} 件,取回最便宜的 {len(rec['rows'])} 件"
             f"(用了 {rec['calls']['search']} 次搜索、{rec['calls']['fetch']} 次取回)", f"依据:{rec['url']}"]
    if rec.get("stopped"):
        lines.append(f"取回中途停止:{rec['stopped']}(没有重试;下面只是已取回的部分)")
    for r in rec["rows"]:
        s = r.get("sim") or {}
        if "error" in s:
            sim = f"模拟失败:{s['error'][:60]}"
        elif s:
            sim = (f"{s.get('dps_key') or 'DPS'} {s['dps_pct']:+.1f}%" if s.get("dps_pct") is not None else "DPS ?") + \
                  "".join(f",{OBJECTIVES[k]} {s[k]:+.1f}%" for k in ("hit_pct", "dot_pct", "ehp_pct")
                          if s.get(k) is not None) + \
                  (";有红字警告" if s.get("warnings") else "")
        else:
            sim = ""
        lines.append(f"{'★' if r.get('frontier') else ' '} {r['price']:>12} | {r['name'] or ''} {r['base']} "
                     f"(需求 {r['req_level']},面板 DPS {r['dps']}) {sim}".rstrip())
    if rec.get("slot"):
        lines.append(f"增益按主技能 {rec['main_skill']} 算" if rec.get("main_skill")
                     else "这份存档没有记录主技能,无法确认增益按哪个技能算")      # 旧存档(如 001)缺字段:别谎称某个技能
        lines.extend(f"引擎载入时的修正:{w}" for w in rec.get("load_warnings") or [])
        base = rec.get("baseline") or {}
        if base:
            lines.append("换装前:" + "、".join(f"{OBJECTIVES[k + '_pct']} {base[k]:.1f}" for k in ("dps", "hit", "dot")
                                           if k in base) + "(基线接近 0 的那一项,百分比没有意义)")
        lines.append(f"★ = 前沿,按 {OBJECTIVES.get(rec.get('objective'), '主 DPS')} 排(增益为正,且没有同价或更便宜的增益不低于它);"
                     f"只评估了取回的这 {len(rec['rows'])} 件,不是整个市场")
    lines.append(f"存档:{OUT / (rec['id'] + '.json')}")
    return "\n".join(lines)


def from_repo(repo: Path, league: str = "auto"):
    """按仓库里的数据准备联赛、汇率和匿名客户端(与每日抽样同一套限速状态)。"""
    from poe2radar.anchor import anchor_for
    from poe2radar.cxarchive import slug
    from poe2radar.sample import pick_trade_league, rates_from_ninja
    from poe2radar.trade import TradeClient, direct_transport

    repo = Path(repo)
    if league == "auto":
        league = pick_trade_league(json.loads((repo / "data/ref/leagues.json").read_text(encoding="utf-8")))
    anc = anchor_for(league, cx_dir=repo / "data/cx", prices_dir=repo / "data/prices")
    ninja = repo / "data/prices" / slug(league) / "latest.json"
    rates = rates_from_ninja(json.loads(ninja.read_text(encoding="utf-8")) if ninja.exists() else None, anc["div_ex"])
    (repo / "state").mkdir(exist_ok=True)
    client = TradeClient(None, repo / "state/anon.lock", transport=direct_transport,
                         rate_state_file=repo / "state/rate_state.json", min_interval=10.0)
    return league, rates, client


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m poe2radar.market")
    ap.add_argument("--repo", default=".", help="读汇率、build 和限速状态的仓库目录(限速状态要和每日抽样共用同一份)")
    ap.add_argument("--league", default="auto")
    ap.add_argument("--category", required=True, help="交易站类别,如 weapon.dagger、armour.boots、accessory.ring")
    ap.add_argument("--rarity", default="rare")
    ap.add_argument("--base", default=None)
    ap.add_argument("--req-level-max", type=int, default=None)
    ap.add_argument("--price-max", type=float, default=None)
    ap.add_argument("--price-min", type=float, default=None, help="最低价(要同时给 currency):看贵的那一头")
    ap.add_argument("--currency", default=None)
    ap.add_argument("--min", action="append", default=[], metavar="键=值", help="下限,可多次:dps=110、explicit.stat_X=65")
    ap.add_argument("--max", action="append", default=[], metavar="键=值",
                    help="上限,可多次,键同 --min;同一个键 --min 和 --max 填同一个数 = 锁死这条数值(做只命中某一件的链接)")
    ap.add_argument("--fetch", type=int, default=10, help="取回最便宜的多少件(最多 20)")
    ap.add_argument("--slot", default=None, help="给了就在 build 上逐件模拟,如 \"Weapon 1\"")
    ap.add_argument("--build", default=None, help="build 文件(默认 <repo>/data/builds/latest.json)")
    ap.add_argument("--main-skill", default=None, help="增益按哪个技能算(build 里有技能宝石时必填,英文名,如 \"Shadow Assault\")")
    ap.add_argument("--objective", default="dps_pct", choices=tuple(OBJECTIVES),
                    help="前沿按哪项排:" + "、".join(f"{k}={v}" for k, v in OBJECTIVES.items()))
    ap.add_argument("--note", default="")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    mins, maxs = {}, {}
    for pairs, into in ((a.min, mins), (a.max, maxs)):
        for kv in pairs:
            k, _, v = kv.partition("=")
            into[k] = float(v)
    query = build_query(a.category, a.rarity or None, a.base, a.req_level_max, a.price_max, a.currency, mins,
                        price_min=a.price_min, maxs=maxs)
    league, rates, client = from_repo(Path(a.repo), a.league)
    code_file, meta = None, None
    if a.slot:
        bf = Path(a.build) if a.build else Path(a.repo) / "data/builds/latest.json"
        b = json.loads(bf.read_text(encoding="utf-8"))
        # 存档进公开仓库:只记仓库内的相对位置或文件名,不写本机绝对路径
        meta = {"source": "data/builds/latest.json" if not a.build else bf.name, "fetched_at": b.get("fetched_at"),
                "level": b.get("level")}
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
            fh.write(b["pob_code"])
        code_file = Path(fh.name)
    try:
        rec = run(client, league, query, rates, a.fetch, a.slot, code_file, meta, a.objective, a.note,
                  out_dir=Path(a.out), main_skill=a.main_skill)
    except ValueError as e:
        print(f"没有查询:{e}")
        return 2
    except MainSkillCalibrated as e:
        print(f"模拟已取消:{e}")
        return 2
    except (NetworkError, RateLimitHit, TradeError, SessionInvalid) as e:
        print(f"查询没有完成:{type(e).__name__}: {e}(没有重试)")
        return 2
    finally:
        if code_file:
            code_file.unlink()
    print(render(rec))
    return 0


if __name__ == "__main__":
    sys.exit(main())
