"""价签货币单位(PU-C1、PU-C4):D / E / C 选哪种、取什么台阶、怎么写。全项目只认这里。

规格:docs/specs/2026-12-12-价签货币单位-design.md
- values:每 1 个该石头值多少 Divine,如 {"divine": 1, "exalted": 1/30, "chaos": 1.8/30};
  没有 "chaos" 键 = 本轮拿不到 C 汇率,不考虑 C。
- 选单位:原挂单单位(prefer)→ 同档市场主流(mix)→ 价值规则;前两步要求换算后 1–100 个。
"""
from math import floor
from typing import Dict, List, Optional, Sequence, Tuple

UNITS = ("divine", "exalted", "chaos")
SHORT = {"divine": "D", "exalted": "E", "chaos": "C"}
MIX_MIN = 5
MIN_COUNT, MAX_COUNT = 1, 100
DIVINE_STEPS: List[float] = [1, 1.5, 2, 3, 4, 5, 7, 10, 15, 20, 30, 50, 70, 100, 150, 200, 300, 500, 700, 1000]
SMALL_STEPS: List[float] = sorted(set([m * 10 ** k for k in range(0, 6) for m in (1, 2, 3, 5, 7)]
                                      + [15 * 10 ** k for k in range(0, 5)]))
EPS = 1e-9


def unit_values(div_ex: float, ex_per_chaos: Optional[float] = None) -> Dict[str, float]:
    v = {"divine": 1.0, "exalted": 1.0 / div_ex}
    if ex_per_chaos:
        v["chaos"] = ex_per_chaos / div_ex
    return v


def _count(price_div: float, unit: str, values: Dict[str, float]) -> float:
    return price_div / values[unit]


def value_unit(price_div: float, values: Dict[str, float]) -> Optional[str]:
    """价值规则:≥1 D 用 D;否则在 E/C 里选更值钱且数量 ≥1 的;都不满 1 个返回 None(写 <1E)。"""
    if price_div >= 1 - EPS:
        return "divine"
    for u in sorted((u for u in ("exalted", "chaos") if u in values), key=lambda u: -values[u]):
        if _count(price_div, u, values) >= 1 - EPS:
            return u
    return None


def majority(mix: Optional[Dict[str, int]]) -> Optional[str]:
    """同档挂单里唯一最多的 D/E/C;合计不足 MIX_MIN 条或平票返回 None。"""
    m = {u: n for u, n in (mix or {}).items() if u in UNITS and n}
    if sum(m.values()) < MIX_MIN:
        return None
    best = max(m.values())
    top = [u for u, n in m.items() if n == best]
    return top[0] if len(top) == 1 else None


def _comfortable(price_div: float, unit: str, values: Dict[str, float]) -> bool:
    return unit in values and MIN_COUNT - EPS <= _count(price_div, unit, values) <= MAX_COUNT + EPS


def choose_unit(price_div: float, values: Dict[str, float], mix: Optional[Dict[str, int]] = None,
                prefer: Optional[str] = None) -> Optional[str]:
    for u in (prefer, majority(mix)):
        if u and _comfortable(price_div, u, values):
            return u
    return value_unit(price_div, values)


def step_below(price_div: float, unit: str, values: Dict[str, float]) -> Optional[Tuple[float, str]]:
    """该单位里严格低于 price_div 的最大价格台阶。"""
    steps = DIVINE_STEPS if unit == "divine" else SMALL_STEPS
    c = _count(price_div, unit, values)
    lower = [s for s in steps if s < c - EPS]
    return (lower[-1], unit) if lower else None


def qf_step(base_div: float, values: Dict[str, float],
            mix: Optional[Dict[str, int]] = None) -> Optional[Tuple[float, str]]:
    """快卖价 = base 再降一个台阶;单位按 choose_unit,该单位里没有更低台阶时依次换更小的单位。"""
    first = choose_unit(base_div, values, mix)
    order = ([first] if first else []) + sorted((u for u in values if u != first), key=lambda u: -values[u])
    for u in order:
        p = step_below(base_div, u, values)
        if p:
            return p
    return None


def amount_div(p: Sequence, values: Dict[str, float]) -> float:
    return float(p[0]) * values[p[1]]


def _trunc(x: float, nd: int) -> str:
    v = floor(x * 10 ** nd + EPS) / 10 ** nd
    if nd == 0:
        return str(int(v))
    return f"{v:.{nd}f}".rstrip("0").rstrip(".")


def fmt_amount(p: Sequence) -> str:
    a = float(p[0])
    return (str(int(a)) if a.is_integer() else f"{a:g}") + SHORT.get(p[1], p[1])


def fmt_value(price_div: Optional[float], values: Dict[str, float], mix: Optional[Dict[str, int]] = None,
              prefer: Optional[str] = None) -> str:
    """按 choose_unit 选单位后写成 “12.3D / 45E / 22C”(D 截一位小数;E/C ≥10 取整、<10 截一位)。"""
    if price_div is None:
        return "-"
    u = choose_unit(price_div, values, mix, prefer)
    if u is None:
        return "<1E"
    c = _count(price_div, u, values)
    s = _trunc(c, 1) if u == "divine" else (_trunc(c, 0) if c >= 10 else _trunc(c, 1))
    return s + SHORT[u]


def mix_note(mix: Optional[Dict[str, int]], unit: str) -> str:
    m = {u: n for u, n in (mix or {}).items() if u in UNITS and n}
    if unit not in m:
        return ""
    return f"同档 {m[unit]}/{sum(m.values())} 标 {SHORT[unit]}"
