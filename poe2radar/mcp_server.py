"""本机 MCP 服务(stdio,每行一条 JSON-RPC 2.0)。只用标准库(官方 SDK 要求 Python ≥3.10,本机 3.9)。
不开端口;工具与 python -m poe2radar.ask 完全相同。除 market 以外都不联网;market 会访问交易站
(只读搜索,走 TradeClient 的限速护栏,和每日抽样共用匿名额度)。

登记(Codex,~/.codex/config.toml):
  [mcp_servers.poe2radar]
  command = "<仓库>/.venv/bin/python"
  args = ["<仓库>/poe2radar/mcp_server.py", "--repo", "<仓库>"]
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Optional

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from poe2radar.ask import TOOLS, Book, call  # noqa: E402

DEFAULT_PROTOCOL = "2025-06-18"


def _schema(tool: Dict) -> Dict:
    props = {n: {"type": t, "description": d} for n, t, _, d in tool["params"]}
    return {"type": "object", "properties": props, "required": [n for n, _, req, _ in tool["params"] if req]}


def _ok(mid, result) -> Dict:
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _err(mid, code: int, msg: str) -> Dict:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": msg}}


def handle(book: Book, msg: Dict) -> Optional[Dict]:
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:
        return None
    if method == "initialize":
        pv = (msg.get("params") or {}).get("protocolVersion") or DEFAULT_PROTOCOL
        return _ok(mid, {"protocolVersion": pv, "capabilities": {"tools": {}},
                         "serverInfo": {"name": "poe2radar", "version": "1.0"},
                         "instructions": "PoE2 说明书查询工具。只查不算;权重“未知”时不能算概率。先读 docs/book/数据说明卡.md。"
                                         "market 工具会访问交易站并花匿名额度(每次 1 次搜索 + 最多 2 次取回),按需要用。"})
    if method == "ping":
        return _ok(mid, {})
    if method == "tools/list":
        return _ok(mid, {"tools": [{"name": t["name"], "description": t["description"], "inputSchema": _schema(t)}
                                   for t in TOOLS]})
    if method == "tools/call":
        p = msg.get("params") or {}
        try:
            res = call(book, p.get("name"), p.get("arguments") or {})
            return _ok(mid, {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}], "isError": False})
        except Exception as e:  # 工具错误按 MCP 约定放进结果,让调用方看到原因
            return _ok(mid, {"content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}], "isError": True})
    return _err(mid, -32601, f"不支持的方法:{method}")


def serve(book: Book, stdin=sys.stdin, stdout=sys.stdout) -> None:
    for line in stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            stdout.write(json.dumps(_err(None, -32700, "JSON 解析失败"), ensure_ascii=False) + "\n")
            stdout.flush()
            continue
        resp = handle(book, msg) if isinstance(msg, dict) else _err(None, -32600, "无效请求")
        if resp is not None:
            stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            stdout.flush()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=str(Path(__file__).resolve().parents[1]))
    a = ap.parse_args(argv)
    serve(Book(Path(a.repo)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
