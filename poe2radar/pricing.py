"""一口价定价(纯函数):换算 Divine、按账号去重、ASK/WALL/QF/QP、置信度、价格台阶、值不值得。

口径(研究报告 Q-C、Q-E (b)(c);用户 12-11 简化):
- 只用一口价挂单(search 时 status=securable),每个账号只算最便宜的一条。
- QF(快速成交价)= min(ASK3, WALL) 再降一个价格台阶;对用户只展示这一个建议标价。
- 置信度:A = 去重后 ≥15 条、ASK5/ASK1 ≤ 2、未饱和;C = <5 条、或离散度 >4、或地板等于最小计价单位;其余 B。
- 对用户只给三种结论:值得(附建议标价)/ 不值得(卖商店)/ 需人工查价(置信度 C 或无数据,G4 补充)。
"""
import urllib.parse
from collections import Counter
from typing import Dict, List, Optional, Tuple

DIVINE_STEPS = [1, 1.5, 2, 3, 4, 5, 7, 10, 15, 20, 30, 50, 70, 100, 150, 200, 300, 500, 700, 1000]
EXALTED_STEPS = [m * 10 ** k for k in range(0, 6) for m in (1, 2, 3, 5, 7)] + [15 * 10 ** k for k in range(0, 5)]
EXALTED_STEPS = sorted(set(EXALTED_STEPS))
CURRENCY_NAMES = {"divine": "Divine", "exalted": "Exalted"}
WALL_TOP = 20
WALL_MIN = 3


def listing_to_row(result: Dict, rates: Dict[str, float]) -> Optional[Dict]:
    listing = (result or {}).get("listing") or {}
    price = listing.get("price") or {}
    cur, amount = price.get("currency"), price.get("amount")
    if cur not in rates or not isinstance(amount, (int, float)) or amount <= 0:
        return None
    return {
        "id": result.get("id"),
        "amount": amount,
        "currency": cur,
        "price_div": amount * rates[cur],
        "account": (listing.get("account") or {}).get("name"),
        "indexed": listing.get("indexed"),
        "fee": listing.get("fee"),
    }


def dedup_by_account(rows: List[Dict]) -> List[Dict]:
    best: Dict[str, Dict] = {}
    for r in rows:
        key = r.get("account") or r["id"]
        if key not in best or r["price_div"] < best[key]["price_div"]:
            best[key] = r
    return sorted(best.values(), key=lambda r: r["price_div"])


def confidence(n_dedup: int, disp: Optional[float], saturated: bool) -> str:
    if n_dedup < 5 or saturated or disp is None or disp > 4:
        return "C"
    if n_dedup >= 15 and disp <= 2:
        return "A"
    return "B"


def step_down(price_div: float, div_ex: float) -> Optional[Tuple[float, str]]:
    """取严格低于 price_div 的最大价格台阶;≥1 Div 用 Divine 台阶,否则用 Exalted 台阶。"""
    lower = [s for s in DIVINE_STEPS if s < price_div - 1e-9]
    if lower:
        return (lower[-1], "divine")
    ex = price_div * div_ex
    lower = [s for s in EXALTED_STEPS if s < ex - 1e-9]
    return (lower[-1], "exalted") if lower else None


def _price_div(p: Tuple[float, str], div_ex: float) -> float:
    return p[0] if p[1] == "divine" else p[0] / div_ex


def summarize(rows: List[Dict], min_unit_div: float, div_ex: float) -> Dict:
    rows = [r for r in rows if r]
    d = dedup_by_account(rows)
    n = len(d)

    def ask(k):
        return d[k - 1]["price_div"] if n >= k else None

    ask1, ask3, ask5 = ask(1), ask(3), ask(5)
    levels = Counter((r["amount"], r["currency"]) for r in d[:WALL_TOP])
    wall_rows = [r for r in d[:WALL_TOP] if levels[(r["amount"], r["currency"])] >= WALL_MIN]
    wall = wall_rows[0]["price_div"] if wall_rows else None
    base = min(x for x in (ask3, wall) if x is not None) if (ask3 is not None or wall is not None) else None
    qf = step_down(base, div_ex) if base is not None else None
    disp = (ask5 / ask1) if (ask5 is not None and ask1) else None
    saturated = ask1 is not None and ask1 <= min_unit_div * (1 + 1e-9)
    raw_top = sorted(rows, key=lambda r: r["price_div"])[:WALL_TOP]
    acct_counts = Counter(r.get("account") for r in raw_top)
    return {
        "n_dedup": n,
        "ask1": ask1, "ask3": ask3, "ask5": ask5,
        "wall": wall,
        "qf": qf,
        "qf_div": _price_div(qf, div_ex) if qf else None,
        "qp_div": wall if wall is not None else ask5,
        "disp": disp,
        "saturated": saturated,
        "acct_top_share": (max(acct_counts.values()) / len(raw_top)) if raw_top else None,
        "confidence": confidence(n, disp, saturated),
        "floor_ids": [r["id"] for r in d[:10]],
    }


def format_price(p: Tuple[float, str]) -> str:
    amount = int(p[0]) if float(p[0]).is_integer() else p[0]
    return f"{amount} {CURRENCY_NAMES.get(p[1], p[1])}"


def verdict(summary: Dict, min_list_div: float) -> Dict:
    conf = summary.get("confidence")
    if conf not in ("A", "B") or not summary.get("qf"):
        return {"verdict": "需人工", "price": None, "price_div": None,
                "reason": f"可信度 {conf or '-'},样本不足或价格太分散"}
    if summary["qf_div"] < min_list_div:
        return {"verdict": "不值得", "price": None, "price_div": summary["qf_div"],
                "reason": f"快速成交价低于最低挂单价 {min_list_div} Div"}
    return {"verdict": "值得", "price": format_price(summary["qf"]), "price_div": summary["qf_div"],
            "reason": f"可信度 {conf}"}


def evidence_url(league: str, query_id: str) -> str:
    return ("https://www.pathofexile.com/trade2/search/poe2/"
            + urllib.parse.quote(league, safe="") + "/" + query_id)
