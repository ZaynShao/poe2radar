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

from poe2radar.units import DIVINE_STEPS, SMALL_STEPS, UNITS, amount_div, fmt_amount, mix_note, qf_step, unit_values

EXALTED_STEPS = SMALL_STEPS          # 旧名保留
MIX_TOP = 10                         # PU-C3:统计最便宜的这么多条去重挂单的币种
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
    """旧接口:按 D/E 价值规则降一个台阶(新代码用 units.qf_step)。"""
    return qf_step(price_div, unit_values(div_ex))


def summarize(rows: List[Dict], min_unit_div: float, div_ex: float,
              values: Optional[Dict[str, float]] = None) -> Dict:
    rows = [r for r in rows if r]
    values = values or unit_values(div_ex)
    d = dedup_by_account(rows)
    n = len(d)

    def ask(k):
        return d[k - 1]["price_div"] if n >= k else None

    ask1, ask3, ask5 = ask(1), ask(3), ask(5)
    levels = Counter((r["amount"], r["currency"]) for r in d[:WALL_TOP])
    wall_rows = [r for r in d[:WALL_TOP] if levels[(r["amount"], r["currency"])] >= WALL_MIN]
    wall = wall_rows[0]["price_div"] if wall_rows else None
    base = min(x for x in (ask3, wall) if x is not None) if (ask3 is not None or wall is not None) else None
    cur_mix = dict(Counter(r["currency"] for r in d[:MIX_TOP] if r.get("currency") in UNITS))
    qf = qf_step(base, values, cur_mix) if base is not None else None
    disp = (ask5 / ask1) if (ask5 is not None and ask1) else None
    saturated = ask1 is not None and ask1 <= min_unit_div * (1 + 1e-9)
    raw_top = sorted(rows, key=lambda r: r["price_div"])[:WALL_TOP]
    acct_counts = Counter(r.get("account") for r in raw_top)
    return {
        "n_dedup": n,
        "ask1": ask1, "ask3": ask3, "ask5": ask5,
        "wall": wall,
        "qf": qf,
        "qf_div": amount_div(qf, values) if qf else None,
        "qp_div": wall if wall is not None else ask5,
        "disp": disp,
        "saturated": saturated,
        "acct_top_share": (max(acct_counts.values()) / len(raw_top)) if raw_top else None,
        "confidence": confidence(n, disp, saturated),
        "cur_mix": cur_mix,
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
    note = mix_note(summary.get("cur_mix"), summary["qf"][1])
    return {"verdict": "值得", "price": fmt_amount(summary["qf"]) + (f"({note})" if note else ""),
            "price_div": summary["qf_div"], "reason": f"可信度 {conf}"}


def evidence_url(league: str, query_id: str) -> str:
    return ("https://www.pathofexile.com/trade2/search/poe2/"
            + urllib.parse.quote(league, safe="") + "/" + query_id)
