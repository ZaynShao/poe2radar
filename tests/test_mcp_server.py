# tests/test_mcp_server.py
import io
import json

from poe2radar import mcp_server
from poe2radar.ask import Book
from poe2radar.book_build import build
from poe2radar.book_db import save_db
from tests.book_fixtures import tiny_src


def _book(tmp_path):
    save_db(build(tiny_src()), {"repoe": "x"}, tmp_path / "data/ref/book")
    return Book(tmp_path)


def test_initialize_and_list(tmp_path):
    b = _book(tmp_path)
    r = mcp_server.handle(b, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                              "params": {"protocolVersion": "2025-06-18"}})
    assert r["result"]["protocolVersion"] == "2025-06-18" and "tools" in r["result"]["capabilities"]
    assert mcp_server.handle(b, {"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    tools = mcp_server.handle(b, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    tier = next(t for t in tools if t["name"] == "tier")
    assert tier["inputSchema"]["required"] == ["stat", "value"]
    assert tier["inputSchema"]["properties"]["value"]["type"] == "number"


def test_call_ok_and_errors(tmp_path):
    b = _book(tmp_path)
    r = mcp_server.handle(b, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                              "params": {"name": "lookup", "arguments": {"q": "混沌石"}}})
    assert not r["result"]["isError"]
    assert json.loads(r["result"]["content"][0]["text"])["matches"][0]["name"] == "Chaos Orb"
    bad = mcp_server.handle(b, {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                                "params": {"name": "tier", "arguments": {"stat": "Life"}}})
    assert bad["result"]["isError"] and "缺少参数" in bad["result"]["content"][0]["text"]
    assert mcp_server.handle(b, {"jsonrpc": "2.0", "id": 5, "method": "nope"})["error"]["code"] == -32601


def test_serve_loop(tmp_path):
    b = _book(tmp_path)
    inp = io.StringIO(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\nnot json\n")
    out = io.StringIO()
    mcp_server.serve(b, inp, out)
    lines = [json.loads(l) for l in out.getvalue().splitlines()]
    assert lines[0] == {"jsonrpc": "2.0", "id": 1, "result": {}}
    assert lines[1]["error"]["code"] == -32700


def test_serve_non_dict_message(tmp_path):
    b = _book(tmp_path)
    inp = io.StringIO("[1]\n123\n" + json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n")
    out = io.StringIO()
    mcp_server.serve(b, inp, out)
    lines = [json.loads(l) for l in out.getvalue().splitlines()]
    assert [l.get("error", {}).get("code") for l in lines[:2]] == [-32600, -32600] and lines[0]["id"] is None
    assert lines[2]["result"] == {}
