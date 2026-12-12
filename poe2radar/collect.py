"""每日价格快照:从 poe.ninja(PoE2)拉通货类兑换价和传奇物品价,统一成一张表。

单位:一律折算成 Divine。poe.ninja 的 primaryValue 以 core.primary 计——0.x 时是 divine;1.0 赛季联赛改成 exalted
(rates 变成“每 1 Exalted 换多少 X”,传奇接口 rates 为空)。换算系数取自通货接口,见 primary_to_divine。
注意(G3):传奇价格是 poe.ninja 根据交易网站挂单估出来的,不是成交价;赛季末或冷门物品
可能被挂假价拉高(如过期赛季里个别传奇报价上千 Divine),下游使用时要看 listings 数和离群情况。
通货类的真实成交量另由官方 currency-exchange 数据提供(后续接入)。

用法:python -m poe2radar.collect [--league "联赛名"] [--out data/prices]
不指定联赛时,自动选 poe.ninja 当前的非硬核赛季联赛,没有则用 Standard。
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

UA = "poe2radar/0.1 (personal research tool)"
NINJA = "https://poe.ninja"
EXCHANGE_TYPES = ["Currency", "Fragments", "Abyss", "UncutGems", "LineageSupportGems", "Essences",
                  "SoulCores", "Idols", "Runes", "Expedition", "Delirium", "Breach", "Verisium", "Ritual"]
UNIQUE_TYPES = ["UniqueWeapons", "UniqueArmours", "UniqueAccessories", "UniqueFlasks",
                "UniqueCharms", "UniqueJewels", "UniqueTablets"]


def primary_to_divine(core: Optional[Dict]) -> Optional[float]:
    """1 个计价基准货币值多少 Divine;基准是 divine(或没写)时为 1,换算不了返回 None。"""
    core = core or {}
    primary = core.get("primary") or "divine"
    if primary == "divine":
        return 1.0
    return (core.get("rates") or {}).get("divine")


def divine_based_rates(core: Optional[Dict]) -> Optional[Dict[str, float]]:
    """把 rates 统一成“每 1 Divine 换多少 X”(下游只认这个口径,含 exalted)。"""
    core = core or {}
    to_div = primary_to_divine(core)
    if not to_div:
        return None
    out = {k: v / to_div for k, v in (core.get("rates") or {}).items() if k != "divine" and v}
    primary = core.get("primary") or "divine"
    if primary != "divine":
        out[primary] = 1 / to_div
    return out


def _mul(x, f):
    return round(x * f, 6) if x is not None and f else None


def normalize_exchange(category: str, resp: Dict, to_div: Optional[float] = None) -> List[Dict]:
    names = {i["id"]: i.get("name") for i in resp.get("items", [])}
    f = primary_to_divine(resp.get("core")) or to_div
    ex_per_div = (divine_based_rates(resp.get("core")) or {}).get("exalted")
    rows = []
    for l in resp.get("lines", []):
        div = _mul(l.get("primaryValue"), f)
        rows.append({
            "source": "ninja-exchange", "category": category, "id": l["id"],
            "name": names.get(l["id"], l["id"]),
            "divine": div, "exalted": _mul(div, ex_per_div),
            "volume_divine": _mul(l.get("volumePrimaryValue"), f),
            "change_7d": (l.get("sparkline") or {}).get("totalChange"),
        })
    return rows


def normalize_uniques(category: str, resp: Dict, to_div: Optional[float] = None,
                      ex_per_div: Optional[float] = None) -> List[Dict]:
    f = primary_to_divine(resp.get("core")) or to_div
    ex_per_div = (divine_based_rates(resp.get("core")) or {}).get("exalted") or ex_per_div
    if f and not ex_per_div and (resp.get("core") or {}).get("primary") == "exalted":
        ex_per_div = 1 / f
    rows = []
    for l in resp.get("lines", []):
        div = _mul(l.get("primaryValue"), f)
        rows.append({
            "source": "ninja-unique", "category": category, "id": l.get("detailsId"),
            "name": l.get("name"), "base_type": l.get("baseType"),
            "divine": div, "exalted": _mul(div, ex_per_div),
            "listings": l.get("listingCount"),
            "change_7d": (l.get("sparkLine") or {}).get("totalChange"),
        })
    return rows


def pick_league(index: Dict) -> str:
    for lg in index.get("economyLeagues", []):
        if not lg.get("hardcore") and lg.get("name") not in ("Standard",):
            return lg["name"]
    return "Standard"


def _get(path: str) -> Dict:
    req = urllib.request.Request(NINJA + path, headers={"User-Agent": UA, "Accept": "application/json"})
    last = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except (urllib.error.URLError, TimeoutError) as e:
            last = e
            time.sleep(2)
    raise RuntimeError(f"请求失败 {path}: {last}")


def collect(league: str, delay: float = 0.5) -> Dict:
    lg = urllib.parse.quote(league)
    rows, coverage, rates, to_div = [], {}, None, None
    for t in EXCHANGE_TYPES:
        resp = _get(f"/poe2/api/economy/exchange/current/overview?league={lg}&type={t}")
        rates = rates or divine_based_rates(resp.get("core"))
        to_div = to_div or primary_to_divine(resp.get("core"))
        got = normalize_exchange(t, resp, to_div)
        coverage[t] = len(got)
        rows += got
        time.sleep(delay)
    for t in UNIQUE_TYPES:
        resp = _get(f"/poe2/api/economy/stash/current/item/overview?league={lg}&type={t}")
        got = normalize_uniques(t, resp, to_div, (rates or {}).get("exalted"))
        coverage[t] = len(got)
        rows += got
        time.sleep(delay)
    rows.sort(key=lambda r: (r["source"], r["category"], str(r["id"])))
    return {
        "league": league,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "unit": "divine(已从 poe.ninja 计价基准折算;rates = 每 1 Divine 换多少 X)",
        "rates": rates,
        "coverage": coverage,
        "rows": rows,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--league", default=None)
    ap.add_argument("--out", default="data/prices")
    a = ap.parse_args(argv)
    league = a.league or pick_league(_get("/poe2/api/data/index-state"))
    snap = collect(league)
    slug = "".join(c for c in league.lower() if c.isalnum()) or "league"
    day = snap["fetched_at"][:10]
    out_dir = Path(a.out) / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(snap, ensure_ascii=False, indent=1, sort_keys=True)
    (out_dir / f"{day}.json").write_text(text, encoding="utf-8")
    (out_dir / "latest.json").write_text(text, encoding="utf-8")
    total = len(snap["rows"])
    empty = [k for k, v in snap["coverage"].items() if v == 0]
    print(f"{league}:{total} 行 → {out_dir}/{day}.json;1 Divine = {(snap['rates'] or {}).get('exalted')} Exalted")
    if empty:
        print("无数据的类别:" + ", ".join(empty))
    return 0


if __name__ == "__main__":
    sys.exit(main())
