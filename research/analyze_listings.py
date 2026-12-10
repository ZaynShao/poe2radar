"""研究支线:离线分析 state/research/raw/fetch_*.json(不发任何请求)。

打印每组搜索的挂单结构:价格(换算成 exalted)、price.type、listing.method、
indexed 距今天数、账号重复、online 字段、fee,以及“最低价 vs 第 5/10 低价”的离散度。
汇率默认 1 divine = DIV_EX exalted,可用 --div-ex 覆盖(Standard 联赛仅作量级参考)。
用法:python research/analyze_listings.py [--div-ex 400] [--json out.json]
"""
import argparse
import collections
import datetime as dt
import glob
import json
import statistics
from pathlib import Path

RAW = Path("state/research/raw")


def to_ex(price, div_ex, chaos_ex):
    if not price:
        return None
    cur, amt = price.get("currency"), price.get("amount")
    if amt is None:
        return None
    rate = {"exalted": 1, "divine": div_ex, "chaos": chaos_ex}.get(cur)
    return None if rate is None else amt * rate


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--div-ex", type=float, default=400.0)
    ap.add_argument("--chaos-ex", type=float, default=20.0)
    ap.add_argument("--json")
    a = ap.parse_args()
    groups = collections.defaultdict(list)
    for f in sorted(glob.glob(str(RAW / "fetch_*.json"))):
        name = Path(f).stem[len("fetch_"):].rsplit("_", 1)[0]
        d = json.loads(Path(f).read_text())
        for r in d["result"]:
            if r:
                r["_fetched_t"] = d["_t"]
                groups[name].append(r)
    out = {}
    for name, rows in groups.items():
        now = dt.datetime.fromtimestamp(rows[0]["_fetched_t"], dt.timezone.utc)
        ages, prices, types, methods, onl, accts, fees, curs = [], [], [], [], [], [], [], []
        for r in rows:
            L = r["listing"]
            idx = dt.datetime.fromisoformat(L["indexed"].replace("Z", "+00:00"))
            ages.append((now - idx).total_seconds() / 86400)
            p = L.get("price") or {}
            prices.append(to_ex(p, a.div_ex, a.chaos_ex))
            types.append(p.get("type"))
            curs.append(p.get("currency"))
            methods.append(L.get("method"))
            onl.append(json.dumps((L.get("account") or {}).get("online")))
            accts.append((L.get("account") or {}).get("name"))
            fees.append(L.get("fee"))
        pv = [x for x in prices if x is not None]
        c = collections.Counter(accts)
        summary = {
            "n": len(rows),
            "price_ex_sorted": [round(x, 1) for x in pv],
            "min": min(pv) if pv else None,
            "p5th": pv[4] if len(pv) >= 5 else None,
            "p10th": pv[9] if len(pv) >= 10 else None,
            "median": statistics.median(pv) if pv else None,
            "price_type": dict(collections.Counter(types)),
            "currency": dict(collections.Counter(curs)),
            "method": dict(collections.Counter(methods)),
            "online_field": dict(collections.Counter(onl)),
            "distinct_accounts": len(c),
            "max_listings_one_account": max(c.values()) if c else 0,
            "age_days_median": round(statistics.median(ages), 1),
            "age_days_min": round(min(ages), 2),
            "age_days_max": round(max(ages), 1),
            "share_older_30d": round(sum(1 for x in ages if x > 30) / len(ages), 2),
            "fee_sample": fees[:5],
        }
        out[name] = summary
        print(f"\n== {name}  (n={summary['n']})")
        for k, v in summary.items():
            if k != "n":
                print(f"  {k}: {v}")
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
