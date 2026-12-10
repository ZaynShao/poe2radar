"""探针③(公开价格源)+ 匿名 trade2 搜索探针。

只读、低频:每个端点请求一次。原始响应写到 state/probes/(不进 git),
终端打印摘要:HTTP 状态、限速头、关键字段。
用法:python -m poe2radar.probes.public_sources [--league Standard]
"""
import argparse
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

UA = "poe2radar/0.1 (personal research tool)"
OUT = Path("state/probes")
RATE_HEADERS = ("x-rate-limit-policy", "x-rate-limit-rules", "x-rate-limit-ip",
                "x-rate-limit-ip-state", "x-rate-limit-account", "x-rate-limit-account-state",
                "retry-after", "cf-ray", "server")


def call(name, url, data=None, method=None):
    headers = {"User-Agent": UA, "Accept": "application/json"}
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            status, hdrs, raw = resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        status, hdrs, raw = e.code, dict(e.headers), e.read()
    except Exception as e:  # 网络层失败也要记录,不抛
        status, hdrs, raw = None, {}, repr(e).encode()
    elapsed = round(time.time() - started, 2)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.raw").write_bytes(raw)
    try:
        parsed = json.loads(raw)
    except Exception:
        parsed = None
    lower = {k.lower(): v for k, v in hdrs.items()}
    rate = {k: lower[k] for k in RATE_HEADERS if k in lower}
    return {"name": name, "url": url, "status": status, "seconds": elapsed,
            "content_type": lower.get("content-type"), "bytes": len(raw),
            "rate_headers": rate, "json": parsed}


def shape(obj, depth=0):
    """粗略描述 JSON 结构,便于看字段而不倾倒内容。"""
    if depth > 2:
        return "…"
    if isinstance(obj, dict):
        return {k: shape(v, depth + 1) for k, v in list(obj.items())[:12]}
    if isinstance(obj, list):
        return [f"list[{len(obj)}]", shape(obj[0], depth + 1) if obj else None]
    return type(obj).__name__


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--league", default="Standard")
    a = ap.parse_args()
    lg = urllib.request.quote(a.league)
    hour = int(time.time()) // 3600 * 3600 - 2 * 3600  # 两小时前的整点(当前小时不可取)
    results = []
    results.append(call("ggg_trade2_leagues", "https://www.pathofexile.com/api/trade2/data/leagues"))
    results.append(call("ggg_cxapi_poe2", f"https://web.poecdn.com/api/currency-exchange/poe2/{hour}"))
    results.append(call("ninja_poe2_exchange_currency",
                        f"https://poe.ninja/poe2/api/economy/exchange/current/overview?league={lg}&type=Currency"))
    results.append(call("poe2scout_leagues", "https://api.poe2scout.com/leagues"))
    results.append(call("poe2scout_openapi", "https://api.poe2scout.com/openapi.json"))
    items = call("ggg_trade2_items", "https://www.pathofexile.com/api/trade2/data/items")
    results.append(items)
    base = "Recurve Bow"
    if items["json"]:
        bows = [e["type"] for c in items["json"]["result"] if c["id"] == "weapon"
                for e in c["entries"] if "Bow" in e.get("type", "") and "name" not in e]
        base = bows[-1] if bows else base
    # 匿名 trade2:一次搜索 + 一次取详情,只搜 Instant Buyout(securable)
    query = {"query": {"status": {"option": "securable"}, "type": base,
                       "filters": {"type_filters": {"filters": {"rarity": {"option": "rare"}}}}},
             "sort": {"price": "asc"}}
    s = call("trade2_search_anon", f"https://www.pathofexile.com/api/trade2/search/poe2/{lg}", data=query)
    results.append(s)
    if s["status"] == 200 and s["json"] and s["json"].get("result"):
        ids = ",".join(s["json"]["result"][:3])
        time.sleep(2)
        results.append(call("trade2_fetch_anon",
                            f"https://www.pathofexile.com/api/trade2/fetch/{ids}?query={s['json']['id']}&realm=poe2"))

    summary = []
    for r in results:
        row = {k: r[k] for k in ("name", "status", "seconds", "content_type", "bytes", "rate_headers")}
        row["shape"] = shape(r["json"]) if r["json"] is not None else None
        summary.append(row)
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    for row in summary:
        print(f"{row['name']:<32} status={row['status']} {row['seconds']}s bytes={row['bytes']} ct={row['content_type']}")
        if row["rate_headers"]:
            print("    rate:", row["rate_headers"])
    print(f"\n摘要写入 {OUT / 'summary.json'}")


if __name__ == "__main__":
    main()
