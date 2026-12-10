"""trade2 元数据快照:/api/trade2/data/{items,stats,filters,leagues,static} → data/ref/<名称>.json。

开服当天和每次补丁后各跑一次;git diff 就是“这次补丁改了什么”(RK5(1.0 接口和语法会变))。
filtergen 用 data/ref/items.json 校验基底名;模板校验(P1b)用 data/ref/stats.json 校验 stat id。
只用匿名客户端,不需要凭据。用法:
  python -m poe2radar.refdata                                             # 本机
  sudo bash nas/run.sh --anon python -m poe2radar.refdata --out /state/ref --lock /state/anon.lock   # NAS
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Dict

from poe2radar.trade import TradeClient, direct_transport

NAMES = ("items", "stats", "filters", "leagues", "static")


def save_all(client, out_dir: Path, names=NAMES) -> Dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    counts = {}
    for n in names:
        doc = client.data(n)
        text = json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
        (out_dir / f"{n}.json").write_text(text, encoding="utf-8")
        counts[n] = len(doc.get("result", []))
    return counts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/ref")
    ap.add_argument("--lock", default="state/anon.lock")
    a = ap.parse_args(argv)
    Path(a.lock).parent.mkdir(parents=True, exist_ok=True)
    counts = save_all(TradeClient(None, Path(a.lock), transport=direct_transport,
                                  rate_state_file="state/rate_state.json", min_interval=10.0), Path(a.out))
    print("已写入 " + a.out + ":" + ",".join(f"{k} {v}" for k, v in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
