"""每日价格快照:从 poe.ninja(PoE2)拉通货类兑换价和传奇物品价,统一成一张表。

单位:poe.ninja 的 primaryValue 以 Divine 计;用同一响应里的 rates 换算成 Exalted。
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


def _exalted_rate(resp: Dict) -> Optional[float]:
    return ((resp.get("core") or {}).get("rates") or {}).get("exalted")


def _ex(divine, rate):
    return round(divine * rate, 4) if divine is not None and rate else None


def normalize_exchange(category: str, resp: Dict) -> List[Dict]:
    names = {i["id"]: i.get("name") for i in resp.get("items", [])}
    rate = _exalted_rate(resp)
    rows = []
    for l in resp.get("lines", []):
        rows.append({
            "source": "ninja-exchange", "category": category, "id": l["id"],
            "name": names.get(l["id"], l["id"]),
            "divine": l.get("primaryValue"), "exalted": _ex(l.get("primaryValue"), rate),
            "volume_divine": l.get("volumePrimaryValue"),
            "change_7d": (l.get("sparkline") or {}).get("totalChange"),
        })
    return rows


def normalize_uniques(category: str, resp: Dict) -> List[Dict]:
    rate = _exalted_rate(resp)
    rows = []
    for l in resp.get("lines", []):
        rows.append({
            "source": "ninja-unique", "category": category, "id": l.get("detailsId"),
            "name": l.get("name"), "base_type": l.get("baseType"),
            "divine": l.get("primaryValue"), "exalted": _ex(l.get("primaryValue"), rate),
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
    rows, coverage, rates = [], {}, None
    for t in EXCHANGE_TYPES:
        resp = _get(f"/poe2/api/economy/exchange/current/overview?league={lg}&type={t}")
        rates = rates or (resp.get("core") or {}).get("rates")
        got = normalize_exchange(t, resp)
        coverage[t] = len(got)
        rows += got
        time.sleep(delay)
    for t in UNIQUE_TYPES:
        resp = _get(f"/poe2/api/economy/stash/current/item/overview?league={lg}&type={t}")
        got = normalize_uniques(t, resp)
        coverage[t] = len(got)
        rows += got
        time.sleep(delay)
    rows.sort(key=lambda r: (r["source"], r["category"], str(r["id"])))
    return {
        "league": league,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "unit": "divine(exalted 由 rates 换算)",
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
