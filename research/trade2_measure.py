"""研究支线:匿名 trade2 只读测量(不带任何凭据)。

只调 trade2 的 data / search / fetch;严格读 X-Rate-Limit-* 头,按一半余量等待;
遇 429 立即停并写停机标记;整个研究会话总请求数有硬上限(BUDGET)。
原始响应写 state/research/raw/(不进 git),每次请求的限速头追加到 requests.jsonl。

用法(在仓库根目录):
  python research/trade2_measure.py data filters
  python research/trade2_measure.py search <name> <query.json> [--league Standard]
  python research/trade2_measure.py fetch <search_name> [--offset 0] [--count 10]
"""
import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = "poe2radar/0.1 (personal research tool)"
BASE = "https://www.pathofexile.com"
RAW = Path("state/research/raw")
LOG = RAW / "requests.jsonl"
STOP = RAW / "STOP_429"
BUDGET = 45  # 本会话上限 50,留 5 次余量


def used():
    if not LOG.exists():
        return 0
    return sum(1 for _ in LOG.open())


def wait_from_state(policy):
    """读上一次同一 policy 的限速头;任一规则已用到一半,就等满该窗口。"""
    if not LOG.exists():
        return 0
    last = None
    for line in LOG.open():
        row = json.loads(line)
        if row.get("policy") == policy:
            last = row
    if not last:
        return 0
    h = last["rate"]
    need = 0
    for key, limits in h.items():
        if not key.startswith("x-rate-limit-") or key.endswith("-state"):
            continue
        if key in ("x-rate-limit-policy", "x-rate-limit-rules"):
            continue
        state = h.get(key + "-state")
        if not state:
            continue
        for lim, st in zip(limits.split(","), state.split(",")):
            max_hits, period, _ = (int(x) for x in lim.split(":"))
            hits, _, restricted = (int(x) for x in st.split(":"))
            if restricted > 0:
                raise SystemExit(f"{key} 受限中({restricted}s),停止")
            if hits >= max_hits * 0.5:
                need = max(need, period)
    elapsed = time.time() - last["t"]
    return max(0, need - elapsed)


def call(kind, method, path, body=None):
    if STOP.exists():
        raise SystemExit("已遇到过 429,停止(删除 STOP_429 前先人工确认)")
    if used() >= BUDGET:
        raise SystemExit(f"已用 {used()} 次,达到预算 {BUDGET}")
    w = wait_from_state(kind)
    if w:
        print(f"[{kind}] 限速余量不足一半,等待 {w:.0f}s")
        time.sleep(w + 1)
    headers = {"User-Agent": UA, "Accept": "application/json"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            status, hdrs, raw = resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        status, hdrs, raw = e.code, dict(e.headers), e.read()
    lower = {k.lower(): v for k, v in hdrs.items()}
    rate = {k: v for k, v in lower.items() if k.startswith("x-rate-limit") or k == "retry-after"}
    RAW.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as f:
        f.write(json.dumps({"t": t, "kind": kind, "policy": kind, "method": method, "path": path[:120],
                            "status": status, "rate": rate}, ensure_ascii=False) + "\n")
    print(f"[{kind}] {status} {path[:90]}  rate={ {k: v for k, v in rate.items() if 'state' in k} }")
    if status == 429:
        STOP.write_text(f"429 at {time.ctime(t)} retry-after={lower.get('retry-after')}\n")
        raise SystemExit("HTTP 429:立即停止")
    if status != 200:
        raise SystemExit(f"HTTP {status}: {raw[:300]!r}")
    return json.loads(raw)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("data")
    d.add_argument("what", choices=["filters", "stats", "static"])
    s = sub.add_parser("search")
    s.add_argument("name")
    s.add_argument("query_file")
    s.add_argument("--league", default="Standard")
    f = sub.add_parser("fetch")
    f.add_argument("search_name")
    f.add_argument("--offset", type=int, default=0)
    f.add_argument("--count", type=int, default=10)
    a = ap.parse_args()

    if a.cmd == "data":
        out = call("data", "GET", f"/api/trade2/data/{a.what}")
        (RAW / f"data_{a.what}.json").write_text(json.dumps(out, ensure_ascii=False))
    elif a.cmd == "search":
        q = json.loads(Path(a.query_file).read_text())
        lg = urllib.parse.quote(a.league, safe="")
        out = call("search", "POST", f"/api/trade2/search/poe2/{lg}", q)
        out["_query"] = q
        out["_league"] = a.league
        out["_t"] = time.time()
        (RAW / f"search_{a.name}.json").write_text(json.dumps(out, ensure_ascii=False))
        print(f"  total={out.get('total')} ids={len(out.get('result', []))} complexity={out.get('complexity')}")
    else:
        sr = json.loads((RAW / f"search_{a.search_name}.json").read_text())
        ids = sr["result"][a.offset:a.offset + min(a.count, 10)]
        if not ids:
            raise SystemExit("没有可取的 id")
        out = call("fetch", "GET", f"/api/trade2/fetch/{','.join(ids)}?query={sr['id']}&realm=poe2")
        out["_t"] = time.time()
        (RAW / f"fetch_{a.search_name}_{a.offset}.json").write_text(json.dumps(out, ensure_ascii=False))
        print(f"  fetched={len(out.get('result', []))}")


if __name__ == "__main__":
    main()
