import base64
import json
import zlib

from poe2radar.builds import collect

XML = '<?xml version="1.0"?><PathOfBuilding2><Build className="Ranger" level="90" ascendClassName="Deadeye"/></PathOfBuilding2>'
CODE = base64.urlsafe_b64encode(zlib.compress(XML.encode())).decode().rstrip("=")


def test_collect_ok_writes_latest(tmp_path):
    out = tmp_path / "pob2"
    out.mkdir()
    (out / "status.json").write_text(json.dumps({"state": "ok", "character": "MyWitch", "league": "Standard",
                                                 "level": 92, "class": "Infernalist", "time": 1796900000}))
    (out / "code.txt").write_text(CODE)
    r = collect(out, tmp_path / "builds")
    assert r["state"] == "ok"
    latest = json.loads((tmp_path / "builds" / "latest.json").read_text())
    assert latest["pob_code"] == CODE and latest["character"] == "MyWitch"
    assert latest["class"] == "Ranger" and latest["ascendancy"] == "Deadeye"
    assert latest["source"] == "pob2" and latest["fetched_at"].startswith("2026-")


def test_collect_failure_keeps_previous(tmp_path):
    out = tmp_path / "pob2"
    out.mkdir()
    builds = tmp_path / "builds"
    builds.mkdir()
    (builds / "latest.json").write_text('{"pob_code": "old"}')
    (out / "status.json").write_text(json.dumps({"state": "auth", "message": "需要重新登录"}))
    r = collect(out, builds)
    assert r["state"] == "auth"
    assert json.loads((builds / "latest.json").read_text())["pob_code"] == "old"
    assert collect(tmp_path / "missing", builds)["state"] == "no-status"
