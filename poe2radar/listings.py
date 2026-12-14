"""你的公开挂单追踪(X6 用户真值回路、调价都要用)。

挂单是公开数据,按账号名匿名搜索即可(status=any)。账号名从 state/account.txt 读,不进 git;
写进 data/ 的内容里不含账号名。与上一次对比,标出“消失”的挂单(可能已卖出,需你在 Earnings 页确认)。
P2:每件挂单按模板估价,给调价建议(降到 / 可涨到 / 保持 / 需人工);X6 台账记每件首次看到的标价、
当时的快卖价与耐心价、消失时间,摘要据此报“按建议价挂出后多久卖掉”。
输出:data/listings/<联赛 slug>/<日期>.json(当天各轮)、latest.json、ledger.json(X6 台账)。

用法:python -m poe2radar.listings [--league auto]
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

from poe2radar.cxarchive import slug
from poe2radar.pricing import format_price
from poe2radar.units import fmt_value, unit_values

MAX_ITEMS = 40
MOD_KEYS = ("implicitMods", "explicitMods", "fracturedMods", "desecratedMods", "craftedMods", "runeMods", "enchantMods")
NUM = re.compile(r"[+-]?\d+(?:\.\d+)?")
MARKUP = re.compile(r"\[[^|\]]*\|([^\]]*)\]")
PAIR = re.compile(r"(\d+(?:\.\d+)?) to (\d+(?:\.\d+)?)")
STALE_H = 72          # 挂了这么久还在,建议往快卖价靠


def account_query(account: str) -> Dict:
    return {"query": {"status": {"option": "any"},
                      "filters": {"trade_filters": {"filters": {"account": {"input": account}}}}},
            "sort": {"price": "asc"}}


def trade_stats(item: Dict) -> List[List]:
    """挂单词条 → [[交易站编号, 数值], ...](编号取自 fetch 结果每条词条自带的 hash)。"""
    out = []
    for key in MOD_KEYS:
        for m in item.get(key) or []:
            if not isinstance(m, dict) or not m.get("hash"):
                continue
            desc = MARKUP.sub(r"\1", m.get("description") or "")
            n = NUM.search(desc)
            if not n:
                continue
            v = float(n.group())
            pair = PAIR.search(desc)
            if pair:                                  # “Adds 6 to 15 …”:交易站按两数的平均值筛
                v = (float(pair.group(1)) + float(pair.group(2))) / 2
            if re.search(r"\b(reduced|less)\b", desc):
                v = -abs(v)
            out.append([m["hash"][5:] if m["hash"].startswith("stat.") else m["hash"], v])
    return out


def item_row(result: Dict, rates: Dict[str, float]) -> Dict:
    listing, item = result.get("listing") or {}, result.get("item") or {}
    price = listing.get("price") or {}
    cur, amount = price.get("currency"), price.get("amount")
    mods = [m.get("description") if isinstance(m, dict) else m for m in item.get("explicitMods") or []]
    return {
        "id": result.get("id"),
        "name": " ".join(x for x in (item.get("name"), item.get("typeLine")) if x),
        "base_type": item.get("baseType"),
        "rarity": item.get("rarity"),
        "ilvl": item.get("ilvl"),
        "mods": mods,
        "stats": trade_stats(item),
        "corrupted": bool(item.get("corrupted")),
        "currency": cur,
        "price": format_price((amount, cur)) if amount else None,
        "price_type": price.get("type"),
        "price_div": amount * rates[cur] if (amount and cur in rates) else None,
        "indexed": listing.get("indexed"),
    }


def _hours(a: Optional[str], b: str) -> Optional[float]:
    try:
        ta = datetime.strptime(a[:19], "%Y-%m-%dT%H:%M:%S")
        tb = datetime.strptime(b[:19], "%Y-%m-%dT%H:%M:%S")
    except (TypeError, ValueError):
        return None
    return (tb - ta).total_seconds() / 3600


def advice(row: Dict, latest: Optional[Dict], zh: Dict, now: str) -> Dict:
    """一件挂单的调价建议。只有通过市场闸、可信度 A/B 的价格才给具体目标价。"""
    from poe2radar.appraise import appraise, item_from_listing

    res = appraise(item_from_listing(row, zh), latest, zh)
    div_ex = (latest or {}).get("div_ex") or 1.0
    values = (latest or {}).get("unit_div") or unit_values(div_ex)
    cur = row.get("currency")
    out = {"advice": None, "target": None, "target_div": None, "reason": "", "qf_div": res["qf_div"],
           "qp_div": res["qp_div"], "template": res["template"], "step": res["step"],
           "evidence_url": res["evidence_url"]}
    v = res["verdict"]
    if v != "值得卖":
        out["advice"] = {"不值得": "不值得挂", "没有匹配的模板": "不在模板内"}.get(v, "需人工")
        out["reason"] = ";".join(res["notes"])
        return out
    p, qf = row.get("price_div"), res["qf_div"]
    qp = res["qp_div"] or qf
    age = _hours(row.get("indexed"), now)
    if p is None:
        out.update(advice="需人工", reason="标价币种换算不了")
    elif p > qp * 1.15:
        stale = age is not None and age >= STALE_H
        tgt = qf if stale else qp
        out.update(advice="降价", target_div=tgt, target=fmt_value(tgt, values, prefer=cur),
                   reason=f"高于耐心价 {fmt_value(qp, values)}" + (f";已挂 {age / 24:.0f} 天,降到快卖价" if stale else ""))
    elif p < qf * 0.85:
        why = f"低于快卖价 {fmt_value(qf, values)}"
        if row.get("currency") == "exalted":
            why += "(按 Exalted 标价,Divine 涨了折合会变低)"
        out.update(advice="可涨价", target_div=qf, target=fmt_value(qf, values, prefer=cur), reason=why)
    elif age is not None and age >= STALE_H and p > qf * 1.05:
        out.update(advice="降价", target_div=qf, target=fmt_value(qf, values, prefer=cur), reason=f"已挂 {age / 24:.0f} 天没卖")
    else:
        out.update(advice="保持", reason=f"在快卖价 {fmt_value(qf, values)} 与耐心价 {fmt_value(qp, values)} 之间")
    return out


def update_ledger(ledger: Dict, items: List[Dict], present: Optional[set], ts: str) -> Dict:
    """X6 台账。present 为本轮搜索到的全部挂单 id;为 None 表示挂单太多没搜全,本轮不判断消失。"""
    for i in items:
        e = ledger.get(i["id"])
        adv = i.get("advice") or {}
        if e is None:
            ledger[i["id"]] = {"first_seen": ts, "last_seen": ts, "price": i.get("price"),
                               "price_div": i.get("price_div"), "qf_div": adv.get("qf_div"),
                               "qp_div": adv.get("qp_div"), "template": adv.get("template"),
                               "gone": None, "repriced": False}
        else:
            e.update(last_seen=ts, gone=None)
            if i.get("price") != e.get("price"):
                e["repriced"] = True
    if present is not None:
        for lid, e in ledger.items():
            if lid in present:
                e.update(last_seen=ts, gone=None)
            elif not e.get("gone"):
                e["gone"] = ts
    return ledger


def x6_summary(ledger: Dict, now: str) -> Dict:
    """按首次标价分组(≤1.1×快卖价算“按快卖价挂”,≤1.1×耐心价算“按耐心价挂”),算 24/72 小时内消失的比例。"""
    groups: Dict[str, List[Dict]] = {"QF": [], "QP": [], "更高": []}
    for e in ledger.values():
        if e.get("repriced") or not e.get("qf_div") or e.get("price_div") is None:
            continue
        p = e["price_div"]
        g = "QF" if p <= e["qf_div"] * 1.1 else ("QP" if p <= (e.get("qp_div") or e["qf_div"]) * 1.1 else "更高")
        groups[g].append(e)
    out = {}
    for g, es in groups.items():
        row = {"n": len(es)}
        for h in (24, 72):
            elig = [e for e in es if e.get("gone") or (_hours(e["first_seen"], now) or 0) >= h]
            sold = [e for e in elig if e.get("gone") and (_hours(e["first_seen"], e["gone"]) or 0) <= h]
            row[f"{h}h"] = [len(sold), len(elig)]
        out[g] = row
    s24, n24 = out["QF"]["24h"]
    s72, n72 = out["QF"]["72h"]
    if n72 < 10:
        out["judgement"] = f"样本不足(按快卖价挂出满 72 小时的有 {n72} 件,至少要 10 件)"
    elif s24 / max(n24, 1) >= 0.4 and s72 / n72 >= 0.6:
        out["judgement"] = "通过:定价可信"
    else:
        out["judgement"] = "未通过:快卖价偏高,需要调整定价参数(QF 再降一档或 A/B 门槛收紧)"
    return out


def track(client, league: str, account: str, rates: Dict[str, float], out_dir: Path,
          ts: Optional[str] = None, advise: Optional[Callable[[Dict], Dict]] = None) -> Dict:
    ts = ts or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sr = client.search(league, account_query(account))
    ids = (sr.get("result") or [])[:MAX_ITEMS]
    fetched: List[Dict] = []
    for i in range(0, len(ids), 10):
        fetched += client.fetch(ids[i:i + 10], sr["id"]).get("result") or []
    items = [item_row(r, rates) for r in fetched if r]
    if advise:
        for i in items:
            i["advice"] = advise(i)
    league_dir = Path(out_dir) / slug(league)
    league_dir.mkdir(parents=True, exist_ok=True)
    latest_file = league_dir / "latest.json"
    prev_ids = set()
    if latest_file.exists():
        prev_ids = {i["id"] for i in json.loads(latest_file.read_text(encoding="utf-8")).get("items", [])}
    all_ids = set(sr.get("result") or [])
    complete = (sr.get("total") or 0) <= len(all_ids)      # 搜索结果最多 100 条;超过就不判断消失
    gone = sorted(prev_ids - all_ids) if complete else []
    snap = {"league": league, "ts": ts, "total": sr.get("total"), "items": items, "gone_since_last": gone}
    day_file = league_dir / f"{ts[:10]}.json"
    day = json.loads(day_file.read_text(encoding="utf-8")) if day_file.exists() else {"league": league, "rounds": []}
    day["rounds"].append(snap)
    ledger_file = league_dir / "ledger.json"
    ledger = json.loads(ledger_file.read_text(encoding="utf-8")) if ledger_file.exists() else {}
    ledger = update_ledger(ledger, items, all_ids if complete else None, ts)
    for f, doc in ((day_file, day), (latest_file, snap), (ledger_file, ledger)):
        text = json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
        if account in text:
            raise RuntimeError("账号名不得写进 data/,已中止写入")
        f.write_text(text, encoding="utf-8")
    return {"items": len(items), "gone": gone}


def main(argv=None) -> int:
    from poe2radar.anchor import anchor_for
    from poe2radar.sample import pick_trade_league, rates_from_ninja
    from poe2radar.trade import RateLimitHit, TradeClient, direct_transport

    ap = argparse.ArgumentParser()
    ap.add_argument("--league", default="auto")
    ap.add_argument("--account-file", default="state/account.txt")
    ap.add_argument("--out", default="data/listings")
    ap.add_argument("--lock", default="state/anon.lock")
    a = ap.parse_args(argv)
    acct_file = Path(a.account_file)
    if not acct_file.exists():
        print(f"没有 {acct_file}(写入你的 PoE 账号名,如 名字#1234),跳过挂单追踪")
        return 0
    account = acct_file.read_text(encoding="utf-8").strip()
    league = a.league if a.league != "auto" else pick_trade_league(
        json.loads(Path("data/ref/leagues.json").read_text(encoding="utf-8")))
    anc = anchor_for(league)
    ninja_file = Path("data/prices") / slug(league) / "latest.json"
    rates = rates_from_ninja(json.loads(ninja_file.read_text(encoding="utf-8")) if ninja_file.exists() else None,
                             anc["div_ex"])
    client = TradeClient(None, Path(a.lock), transport=direct_transport, rate_state_file="state/rate_state.json", min_interval=10.0)
    tf = Path("data/templates") / slug(league) / "latest.json"
    latest = json.loads(tf.read_text(encoding="utf-8")) if tf.exists() else None
    zh = json.loads(Path("data/ref/zh-Hant.json").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        s = track(client, league, account, rates, Path(a.out), ts=now,
                  advise=lambda row: advice(row, latest, zh, now))
    except RateLimitHit as e:
        print(f"挂单追踪跳过(受限):{e}")
        return 0
    print(f"{league}:你的挂单 {s['items']} 件;与上次相比消失 {len(s['gone'])} 件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
