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


def _recent_cx(cx_dir: Path, league_slug: str, hours: int) -> List[Dict]:
    files = sorted((Path(cx_dir) / league_slug).glob("*/*.json.gz"))[-hours:]
    return [json.loads(gzip.decompress(f.read_bytes())) for f in files]


def anchor_for(league: str, cx_dir="data/cx", prices_dir="data/prices", window: int = 6) -> Dict:
    s = slug(league)
    vwap = div_ex_vwap(_recent_cx(Path(cx_dir), s, window), window=window)
    ninja_file = Path(prices_dir) / s / "latest.json"
    ninja = None
    if ninja_file.exists():
        ninja = (json.loads(ninja_file.read_text(encoding="utf-8")).get("rates") or {}).get("exalted")
    if vwap:
        dev = abs(vwap - ninja) / ninja if ninja else None
        return {"div_ex": vwap, "source": "cx_vwap6h", "ninja_div_ex": ninja, "dev": dev}
    if ninja:
        return {"div_ex": ninja, "source": "ninja", "ninja_div_ex": ninja, "dev": None}
    raise RuntimeError(f"{league}:cx 存档和 poe.ninja 都还没有 Div:Ex 数据,暂时无法定价")
