import json
import os
import shutil

import pytest

from poe2radar import simulate

WHATIF = {"ok": True, "game": "poe2", "applied": False,
          "delta": {"CombinedDPS": {"before": 100.0, "after": 90.0, "delta": -10.0, "deltaPct": -10.0},
                    "TotalEHP": {"before": 1000.0, "after": 1200.0, "delta": 200.0, "deltaPct": 20.0},
                    "Life": {"before": 1600, "after": 1790, "delta": 190, "deltaPct": 11.9}},
          "warnings": ["[RED-TEXT-GATE] 2 lines"], "pob2Version": "0.25.0", "gamePatch": "0.5.5"}


def fake_runner(calls):
    def r(cmd):
        calls.append(cmd)
        sub = cmd[3]
        if sub == "load":
            return json.dumps({"ok": True, "loaded": True})
        if sub == "what-if":
            return json.dumps(WHATIF)
        return json.dumps({"ok": False, "code": "X", "error": "nope"})
    return r


def test_run_rejects_disallowed():
    with pytest.raises(ValueError):
        simulate.run(["trade", "search"], runner=lambda c: "{}")
    with pytest.raises(ValueError):
        simulate.run(["craft", "plan"], runner=lambda c: "{}")


def test_run_adds_offline_and_raises_on_error():
    calls = []
    assert simulate.run(["load", "--file", "x"], runner=fake_runner(calls))["loaded"]
    assert calls[0][1:3] == ["--json", "--offline"]
    with pytest.raises(RuntimeError):
        simulate.run(["summary"], runner=fake_runner(calls))


def test_simulate_equip_writes_record(tmp_path):
    code = tmp_path / "b.txt"
    code.write_text("CODE123", encoding="utf-8")
    calls = []
    rec = simulate.simulate_equip(code, "Body Armour", "Rarity: RARE\nX\nWyrmscale Coat", "试胸甲",
                                  runner=fake_runner(calls), out_dir=tmp_path / "sims", today="2026-12-12")
    assert rec["id"] == "2026-12-12-001" and rec["kind"] == "equip" and rec["slot"] == "Body Armour"
    assert rec["metrics"]["TotalEHP"] == {"before": 1000.0, "after": 1200.0, "delta": 200.0, "deltaPct": 20.0}
    assert "FireResist" not in rec["metrics"]
    assert rec["warnings"] == ["[RED-TEXT-GATE] 2 lines"] and rec["pob2Version"] == "0.25.0"
    saved = json.loads((tmp_path / "sims/2026-12-12-001.json").read_text(encoding="utf-8"))
    assert saved == rec
    whatif = next(c for c in calls if c[3] == "what-if")
    assert whatif[4:7] == ["equip", "--slot", "Body Armour"] and "--item-file" in whatif
    rec2 = simulate.simulate_equip(code, "Body Armour", "x", "n", runner=fake_runner([]),
                                   out_dir=tmp_path / "sims", today="2026-12-12")
    assert rec2["id"] == "2026-12-12-002"


def test_id_uses_max_suffix_not_count(tmp_path):
    code = tmp_path / "b.txt"
    code.write_text("C", encoding="utf-8")
    kw = dict(runner=fake_runner([]), out_dir=tmp_path / "sims", today="2026-12-12")
    simulate.simulate_equip(code, "Body Armour", "x", "n", **kw)
    simulate.simulate_equip(code, "Body Armour", "x", "n", **kw)
    (tmp_path / "sims/2026-12-12-001.json").unlink()
    assert simulate.simulate_equip(code, "Body Armour", "x", "n", **kw)["id"] == "2026-12-12-003"


def test_id_retries_on_collision(tmp_path, monkeypatch):
    code = tmp_path / "b.txt"
    code.write_text("C", encoding="utf-8")
    out = tmp_path / "sims"
    out.mkdir()
    (out / "2026-12-12-001.json").write_text("{}", encoding="utf-8")
    ids = iter(["2026-12-12-001", "2026-12-12-002"])
    monkeypatch.setattr(simulate, "_next_id", lambda d, tday: next(ids))
    rec = simulate.simulate_equip(code, "Body Armour", "x", "n", runner=fake_runner([]), out_dir=out, today="2026-12-12")
    assert rec["id"] == "2026-12-12-002"
    assert json.loads((out / "2026-12-12-001.json").read_text()) == {}


def test_non_json_output_raises_with_subcommand():
    with pytest.raises(RuntimeError) as e:
        simulate.run(["summary"], runner=lambda c: "boom" * 100)
    assert "summary" in str(e.value) and "boom" in str(e.value)
    assert "boom" * 51 not in str(e.value)


def test_default_runner_blank_stdout_raises(monkeypatch):
    class P:
        stdout = ""
        stderr = "bad things"
        returncode = 3
    monkeypatch.setattr(simulate.subprocess, "run", lambda *a, **k: P())
    with pytest.raises(RuntimeError) as e:
        simulate._default_runner(["x"])
    assert "3" in str(e.value) and "bad things" in str(e.value)


@pytest.mark.parametrize("args", [["what-if", "equip", "--item-file", "http://x"],
                                  ["export", "HTTPS://x"], ["summary", "--Market"],
                                  ["what-if", "price-market"]])
def test_run_rejects_network_args(args):
    with pytest.raises(ValueError):
        simulate.run(args, runner=lambda c: "{}")


@pytest.mark.parametrize("args", [["load"], ["load", "--url", "u"], ["load", "--file"],
                                  ["load", "--file", "a", "b"], ["load", "code123"]])
def test_run_load_only_file_form(args):
    with pytest.raises(ValueError):
        simulate.run(args, runner=lambda c: '{"ok": true}')


def test_default_engine_path(monkeypatch):
    import importlib
    monkeypatch.delenv("POB2_BIN", raising=False)
    try:
        importlib.reload(simulate)
        assert str(simulate.POB2_BIN).endswith(".local/share/pob4agents2/bin/pob2")
    finally:
        monkeypatch.undo()
        importlib.reload(simulate)


@pytest.mark.skipif(os.environ.get("POE2RADAR_REAL_POB") != "1", reason="真引擎冒烟默认关;POE2RADAR_REAL_POB=1 开启")
@pytest.mark.skipif(not shutil.which(str(simulate.POB2_BIN)) and not simulate.POB2_BIN.exists(),
                    reason="本机没有 pob4agents")
def test_smoke_real_tool(tmp_path):
    from pathlib import Path
    repo = Path(__file__).resolve().parents[1]
    if not (repo / "data/builds/latest.json").exists():
        pytest.skip("没有 data/builds/latest.json")
    code = tmp_path / "b.txt"
    code.write_text(json.loads((repo / "data/builds/latest.json").read_text(encoding="utf-8"))["pob_code"],
                    encoding="utf-8")
    # 生命要远大于任何现装胸甲:latest.json 随角色更新,现装胸甲变好后 +190 生命会让 EHP/生命 下降(2026-12-18 就是这样)
    item = "Rarity: RARE\nTest Shell\nWyrmscale Coat\nItem Level: 82\nImplicits: 0\n+2000 to maximum Life\n"
    rec = simulate.simulate_equip(code, "Body Armour", item, "冒烟", out_dir=tmp_path / "sims", today="2026-12-12")
    try:
        # pob4agents 0.2.3 的 delta 只列有变化的指标:换胸甲不动 DPS,所以只验生存类
        assert rec["metrics"]["TotalEHP"]["delta"] > 0 and rec["metrics"]["Life"]["delta"] > 0
    finally:
        try:
            simulate.run(["stop"])
        except Exception:
            pass


def test_record_build_traceability(tmp_path):
    code = tmp_path / "b.txt"
    code.write_text("CODE123", encoding="utf-8")
    kw = dict(runner=fake_runner([]), out_dir=tmp_path / "sims", today="2026-12-12")
    rec = simulate.simulate_equip(code, "Body Armour", "x", "n", **kw)
    assert rec["build"]["source"] == str(code) and len(rec["build"]["sha"]) == 12
    rec = simulate.simulate_equip(code, "Body Armour", "x", "n", build_meta={
        "source": "data/builds/latest.json", "fetched_at": "2026-12-11T00:00:00Z", "character": "Foo"}, **kw)
    assert rec["build"]["source"] == "data/builds/latest.json" and rec["build"]["fetched_at"] == "2026-12-11T00:00:00Z"
    assert rec["build"]["character"] == "Foo" and rec["build"]["sha"]
    assert json.loads((tmp_path / "sims" / f"{rec['id']}.json").read_text())["build"] == rec["build"]


def test_default_date_is_local(tmp_path, monkeypatch):
    class FakeDT:
        @staticmethod
        def now(tz=None):
            assert tz is None
            import datetime as d
            return d.datetime(2027, 1, 2, 3, 4)
    monkeypatch.setattr(simulate, "datetime", FakeDT)
    code = tmp_path / "b.txt"
    code.write_text("C", encoding="utf-8")
    rec = simulate.simulate_equip(code, "Body Armour", "x", "n", runner=fake_runner([]), out_dir=tmp_path / "sims")
    assert rec["id"] == "2027-01-02-001"


@pytest.mark.parametrize("args", [["load", "--file", "a", "--share"], ["what-if", "--share", "equip"],
                                  ["compare"], ["compare", "--share"], ["compare", "--file"],
                                  ["compare", "--file", "a", "b"], ["compare", "code"]])
def test_run_rejects_share_and_bare_compare(args):
    with pytest.raises(ValueError):
        simulate.run(args, runner=lambda c: '{"ok": true}')


def test_run_allows_compare_file():
    calls = []
    simulate.run(["compare", "--file", "x.txt"], runner=lambda c: (calls.append(c), '{"ok": true}')[1])
    assert calls[0][-3:] == ["compare", "--file", "x.txt"]


def test_write_record_and_build_block(tmp_path):
    r1 = simulate.write_record({"id": "", "x": 1}, tmp_path, "2026-12-14")
    r2 = simulate.write_record({"id": "", "x": 2}, tmp_path, "2026-12-14")
    assert (r1["id"], r2["id"]) == ("2026-12-14-001", "2026-12-14-002")
    assert json.loads((tmp_path / "2026-12-14-002.json").read_text(encoding="utf-8"))["x"] == 2
    b = simulate.build_block(" CODE \n", {"source": "s", "character": None})
    assert b == {"sha": simulate.build_block("CODE", None)["sha"], "source": "s"} and len(b["sha"]) == 12


def test_summary_metrics_and_pairs():
    doc = {"coreStats": {"CombinedDPS": 100.0, "TotalEHP": 2000.0, "ChaosMaximumHitTaken": 1000,
                         "Str": 30, "ManaCost": 5, "FireResist": 75}}
    m = simulate.summary_metrics(doc)
    assert m == {"CombinedDPS": 100.0, "TotalEHP": 2000.0, "ChaosMaximumHitTaken": 1000, "FireResist": 75}
    p = simulate.metric_pairs(m, dict(m, CombinedDPS=110.0, FireResist=70))
    assert p["CombinedDPS"] == {"before": 100.0, "after": 110.0, "delta": 10.0, "deltaPct": 10.0}
    assert p["FireResist"]["deltaPct"] == -6.67
    assert simulate.metric_pairs({"Life": 0}, {"Life": 5})["Life"]["deltaPct"] == 0.0


def test_simulate_equip_extra_saved(tmp_path):
    code = tmp_path / "b.txt"
    code.write_text("CODE123", encoding="utf-8")
    rec = simulate.simulate_equip(code, "Helmet", "x", "n", runner=fake_runner([]), out_dir=tmp_path / "sims",
                                  today="2026-12-14", extra={"ref": "2026-12-14-001", "requirements": None})
    saved = json.loads((tmp_path / "sims" / f"{rec['id']}.json").read_text(encoding="utf-8"))
    assert saved["ref"] == "2026-12-14-001" and "requirements" in saved


def test_default_runner_timeout_is_runtime_error(monkeypatch):
    import subprocess

    def boom(*a, **k):
        raise subprocess.TimeoutExpired(a[0], 600)
    monkeypatch.setattr(simulate.subprocess, "run", boom)
    with pytest.raises(RuntimeError, match="超时"):
        simulate.run(["summary"])


def test_delta_pct_negative_base():
    assert simulate.metric_pairs({"ChaosResist": -20}, {"ChaosResist": -10})["ChaosResist"]["deltaPct"] == 50.0
