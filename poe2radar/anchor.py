"""Divine 锚:所有价格按同一时刻的 Div:Ex 归一(G3、RK12(计价单位通胀误判))。

主锚:官方 Currency Exchange 存档(data/cx,见 cxarchive.py)最近 6 小时 Exalted↔Divine 成交量加权比;
Divine 成交量低于门槛的小时不计(薄市场会让比率跳变)。
副锚:poe.ninja 快照里的 rates.exalted;两者偏差超过 10% 时摘要里标出。cx 没数据时退回 poe.ninja。
"""
import gzip
import json
from pathlib import Path
from typing import Dict, List, Optional

from poe2radar.cxarchive import slug

EX = "Metadata/Items/Currency/CurrencyAddModToRare"   # Exalted Orb
DIV = "Metadata/Items/Currency/CurrencyModValues"     # Divine Orb
CH = "Metadata/Items/Currency/CurrencyRerollRare"    # Chaos Orb
DEV_ALERT = 0.10


def div_ex_vwap(hour_docs: List[Dict], window: int = 6, min_div_volume: int = 5) -> Optional[float]:
    ex_sum = div_sum = 0
    for d in hour_docs[-window:]:
        for m in d.get("markets", []):
            if set(m.get("market_id", "").split("|")) != {EX, DIV}:
                continue
            v = m.get("volume_traded") or {}
            if v.get(DIV, 0) < min_div_volume:
                continue
            ex_sum += v.get(EX, 0)
            div_sum += v.get(DIV, 0)
    return ex_sum / div_sum if div_sum else None


def ex_chaos_vwap(hour_docs: List[Dict], window: int = 6, min_ch_volume: int = 5) -> Optional[float]:
    """最近 window 小时 Exalted↔Chaos 成交量加权:1 Chaos 值多少 Exalted(PU-C2)。"""
    ex_sum = ch_sum = 0
    for d in hour_docs[-window:]:
        for m in d.get("markets", []):
            if set(m.get("market_id", "").split("|")) != {EX, CH}:
                continue
            v = m.get("volume_traded") or {}
            if v.get(CH, 0) < min_ch_volume:
                continue
            ex_sum += v.get(EX, 0)
            ch_sum += v.get(CH, 0)
    return ex_sum / ch_sum if ch_sum else None


def _recent_cx(cx_dir: Path, league_slug: str, hours: int) -> List[Dict]:
    files = sorted((Path(cx_dir) / league_slug).glob("*/*.json.gz"))[-hours:]
    return [json.loads(gzip.decompress(f.read_bytes())) for f in files]


def anchor_for(league: str, cx_dir="data/cx", prices_dir="data/prices", window: int = 6) -> Dict:
    s = slug(league)
    docs = _recent_cx(Path(cx_dir), s, window)
    vwap = div_ex_vwap(docs, window=window)
    ch = ex_chaos_vwap(docs, window=window)
    ninja_file = Path(prices_dir) / s / "latest.json"
    rates: Dict = {}
    if ninja_file.exists():
        rates = json.loads(ninja_file.read_text(encoding="utf-8")).get("rates") or {}
    ninja = rates.get("exalted")
    ninja_ch = rates["exalted"] / rates["chaos"] if rates.get("exalted") and rates.get("chaos") else None
    chaos = {"ex_per_chaos": ch or ninja_ch, "chaos_source": "cx_vwap6h" if ch else ("ninja" if ninja_ch else None)}
    if vwap:
        dev = abs(vwap - ninja) / ninja if ninja else None
        return {"div_ex": vwap, "source": "cx_vwap6h", "ninja_div_ex": ninja, "dev": dev, **chaos}
    if ninja:
        return {"div_ex": ninja, "source": "ninja", "ninja_div_ex": ninja, "dev": None, **chaos}
    raise RuntimeError(f"{league}:cx 存档和 poe.ninja 都还没有 Div:Ex 数据,暂时无法定价")


def currency_trend(hour_docs: List[Dict], window: int = 6) -> Dict:
    """PU-C6:E、C 相对 D 的 24 小时 / 3 天涨跌。E 值 = 1/Div:Ex,C 值 = Ex:Chaos/Div:Ex(都以 D 计);
    按 doc["hour"](Unix 秒)取“截止某时刻的 window 小时”,缺小时不补,算不了为 None。"""
    docs = sorted((d for d in hour_docs if d.get("hour")), key=lambda d: d["hour"])
    if not docs:
        return {}
    end = docs[-1]["hour"]

    def vals(hours_ago: int) -> Optional[Dict[str, Optional[float]]]:
        hi = end - hours_ago * 3600
        win = [d for d in docs if hi - (window - 1) * 3600 <= d["hour"] <= hi]
        de = div_ex_vwap(win, window=len(win)) if win else None
        if not de:
            return None
        ch = ex_chaos_vwap(win, window=len(win))
        return {"exalted": 1 / de, "chaos": ch / de if ch else None}

    now = vals(0)
    out = {}
    for label, h in (("24h", 24), ("3d", 72)):
        then = vals(h)
        out[label] = {u: (now[u] / then[u] - 1) if (now and then and now.get(u) and then.get(u)) else None
                      for u in ("exalted", "chaos")}
    return out
