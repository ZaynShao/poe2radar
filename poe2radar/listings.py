"""你的公开挂单追踪(X6 用户真值回路、调价都要用)。

挂单是公开数据,按账号名匿名搜索即可(status=any)。账号名从 state/account.txt 读,不进 git;
写进 data/ 的内容里不含账号名。与上一次对比,标出“消失”的挂单(可能已卖出,需你在 Earnings 页确认)。
输出:data/listings/<联赛 slug>/<日期>.json(当天各轮)与 latest.json。

用法:python -m poe2radar.listings [--league auto]
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from poe2radar.cxarchive import slug
from poe2radar.pricing import format_price

MAX_ITEMS = 40


def account_query(account: str) -> Dict:
    return {"query": {"status": {"option": "any"},
                      "filters": {"trade_filters": {"filters": {"account": {"input": account}}}}},
            "sort": {"price": "asc"}}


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
        "price": format_price((amount, cur)) if amount else None,
        "price_type": price.get("type"),
        "price_div": amount * rates[cur] if (amount and cur in rates) else None,
        "indexed": listing.get("indexed"),
    }


def track(client, league: str, account: str, rates: Dict[str, float], out_dir: Path,
          ts: Optional[str] = None) -> Dict:
    ts = ts or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sr = client.search(league, account_query(account))
    ids = (sr.get("result") or [])[:MAX_ITEMS]
    fetched: List[Dict] = []
    for i in range(0, len(ids), 10):
        fetched += client.fetch(ids[i:i + 10], sr["id"]).get("result") or []
    items = [item_row(r, rates) for r in fetched if r]
    league_dir = Path(out_dir) / slug(league)
    league_dir.mkdir(parents=True, exist_ok=True)
    latest_file = league_dir / "latest.json"
    prev_ids = set()
    if latest_file.exists():
        prev_ids = {i["id"] for i in json.loads(latest_file.read_text(encoding="utf-8")).get("items", [])}
    now_ids = {i["id"] for i in items}
    gone = sorted(prev_ids - now_ids)
    snap = {"league": league, "ts": ts, "total": sr.get("total"), "items": items, "gone_since_last": gone}
    day_file = league_dir / f"{ts[:10]}.json"
    day = json.loads(day_file.read_text(encoding="utf-8")) if day_file.exists() else {"league": league, "rounds": []}
    day["rounds"].append(snap)
    for f, doc in ((day_file, day), (latest_file, snap)):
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
    try:
        s = track(client, league, account, rates, Path(a.out))
    except RateLimitHit as e:
        print(f"挂单追踪跳过(受限):{e}")
        return 0
    print(f"{league}:你的挂单 {s['items']} 件;与上次相比消失 {len(s['gone'])} 件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
