"""研究支线:存活复查——隔一段时间重新 fetch 同一批挂单 id,看哪些消失、哪些改价。

复用 trade2_measure.call(同一限速/预算/429 停机逻辑)。结果写 recheck_<search>_<offset>_<tag>.json,
并与第一次的 fetch_<search>_<offset>.json 对比打印。
用法:python research/recheck_listings.py <search_name> <offset> <tag>
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from trade2_measure import RAW, call  # noqa: E402


def key(r):
    p = r["listing"].get("price") or {}
    return (p.get("amount"), p.get("currency"), r["listing"].get("indexed"))


def main():
    name, offset, tag = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    sr = json.loads((RAW / f"search_{name}.json").read_text())
    first = json.loads((RAW / f"fetch_{name}_{offset}.json").read_text())
    ids = sr["result"][offset:offset + 10]
    out = call("fetch", "GET", f"/api/trade2/fetch/{','.join(ids)}?query={sr['id']}&realm=poe2")
    out["_t"] = time.time()
    (RAW / f"recheck_{name}_{offset}_{tag}.json").write_text(json.dumps(out, ensure_ascii=False))
    before = {r["id"]: r for r in first["result"] if r}
    after = {r["id"]: r for r in out["result"] if r}
    gap = (out["_t"] - first["_t"]) / 60
    print(f"  间隔 {gap:.0f} 分钟;第一次 {len(before)} 条,现在返回 {len(after)} 条(null={sum(1 for r in out['result'] if not r)})")
    for i in ids:
        b, a = before.get(i), after.get(i)
        if b and not a:
            print(f"   消失  {key(b)}")
        elif b and a and key(a) != key(b):
            print(f"   变化  {key(b)} -> {key(a)}")


if __name__ == "__main__":
    main()
