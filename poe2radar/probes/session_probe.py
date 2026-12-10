"""探针②⑤:在 NAS 的 poe-trade 容器里,用登录态做一次搜索 + 一次取详情,记录限速头。
可选 --account 搜你自己的挂单(探针⑤)。只走 trade.TradeClient(S1–S6 护栏)。

容器内运行:python -m poe2radar.probes.session_probe [--league Standard] [--account 名字#1234]
"""
import argparse
import json
import os
from pathlib import Path

from poe2radar.trade import TradeClient

STATE = Path(os.environ.get("POE2RADAR_STATE", "/state"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--league", default="Standard")
    ap.add_argument("--account", default=None)
    a = ap.parse_args()
    client = TradeClient(secret_file=os.environ.get("POE2RADAR_SECRET", "/run/secrets/poesessid"),
                         lock_file=STATE / "session.lock")
    out = {}
    q = {"query": {"status": {"option": "securable"},
                   "filters": {"type_filters": {"filters": {"category": {"option": "weapon.bow"},
                                                            "rarity": {"option": "rare"}}}}},
         "sort": {"price": "asc"}}
    s = client.search(a.league, q)
    out["search"] = {"total": s.get("total"), "result": len(s.get("result", [])), "rate": client.last_rate}
    if s.get("result"):
        f = client.fetch(s["result"][:3], s["id"])
        out["fetch"] = {"items": len(f.get("result", [])), "rate": client.last_rate}
    if a.account:
        mq = {"query": {"status": {"option": "any"},
                        "filters": {"trade_filters": {"filters": {"account": {"input": a.account}}}}},
              "sort": {"price": "asc"}}
        m = client.search(a.league, mq)
        out["my_listings"] = {"total": m.get("total"), "rate": client.last_rate}
    (STATE / "probes").mkdir(parents=True, exist_ok=True)
    (STATE / "probes" / "session_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
