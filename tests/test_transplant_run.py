import json
from pathlib import Path

import pytest

from poe2radar import pobxml, transplant as tp
from tests.pob_samples import REF_XML, USER_XML

USER = pobxml.encode(USER_XML)
REF = {"id": "2026-12-14-001", "title": "T", "author": "A", "url": "https://x", "game_version": "1.0.0",
       "pob_code": pobxml.encode(REF_XML)}
HITS = ("PhysicalMaximumHitTaken", "FireMaximumHitTaken", "ColdMaximumHitTaken", "LightningMaximumHitTaken",
        "ChaosMaximumHitTaken")


def core(dps, phys=1000.0):
    c = {k: 2000.0 for k in HITS}
    c.update(CombinedDPS=dps, TotalEHP=5000.0, PhysicalMaximumHitTaken=phys, FireResist=75, ColdResist=75,
             LightningResist=75, ChaosResist=10, Str=30, Dex=200, Int=100)
    return c


def fake(calls, patch="1.0", target="1.0.0", mismatch=False):
    state = {"xml": None}

    def r(cmd):
        calls.append(cmd)
        sub = cmd[3]
        base = {"ok": True, "pob2Version": "0.25.0", "gamePatch": patch,
                "versionStamp": {"gamePatch": patch, "targetGamePatch": target, "patchMismatch": mismatch}}
        if sub == "load":
            state["xml"] = pobxml.decode(Path(cmd[5]).read_text(encoding="utf-8"))
            return json.dumps(dict(base, loaded=True))
        if sub == "summary":
            dps = 120.0 if "SupportHeftPlayer" in state["xml"] else 100.0
            return json.dumps(dict(base, coreStats=core(dps), warnings=[]))
        if sub == "compare":
            return json.dumps(dict(base, main={"primaryDps": 100.0, "totalEhp": 5000.0, "life": 1600},
                                   ref={"primaryDps": 150.0, "totalEhp": 4000.0, "life": 1500},
                                   dimensions=[{"dimension": "items", "deltaDps": 30}],
                                   treeDiff={"removedNodes": [1, 2], "addedNodes": [3, 4, 5]}))
        if sub == "what-if":
            slot = cmd[cmd.index("--slot") + 1]
            d = {"Body Armour": {"CombinedDPS": (100.0, 110.0)}, "Helmet": {"PhysicalMaximumHitTaken": (1000.0, 1200.0)}}
            delta = {k: {"before": b, "after": a, "delta": a - b, "deltaPct": round((a - b) / b * 100, 2)}
                     for k, (b, a) in d[slot].items()}
            return json.dumps(dict(base, delta=delta, warnings=[]))
        if sub == "stop":
            return json.dumps(base)
        return json.dumps({"ok": False, "code": "X", "error": "nope"})
    return r


def test_run_compare_record(tmp_path):
    calls = []
    rec = tp.run_compare(REF, USER, runner=fake(calls), out_dir=tmp_path, today="2026-12-14", game_version="1.0.0")
    assert rec["kind"] == "compare" and rec["ref"] == REF["id"] and rec["tool"] == "pob4agents"
    assert rec["metrics"]["CombinedDPS"]["after"] == 150.0 and rec["treeDiff"]["addedNodes"] == [3, 4, 5]
    cmp_call = next(c for c in calls if c[3] == "compare")
    assert cmp_call[4] == "--file" and not cmp_call[5].startswith("http")


def test_patch_mismatch_blocks_before_any_record(tmp_path):
    with pytest.raises(tp.PrecheckError, match="先导入新赛季角色"):
        tp.run_transplant(REF, USER, runner=fake([], patch="0.5", target="1.0.0", mismatch=True), out_dir=tmp_path / "s",
                          reports_dir=tmp_path / "r", today="2026-12-14", game_version="1.0.0")
    assert not list(tmp_path.rglob("*.json"))


def test_engine_precheck_blocks_before_any_record(tmp_path):
    with pytest.raises(tp.PrecheckError, match="引擎数据"):
        tp.run_transplant(REF, USER, runner=fake([], patch="0.5.5", target="0.5.5"), out_dir=tmp_path / "s",
                          reports_dir=tmp_path / "r", today="2026-12-14", game_version="1.0.0")
    assert not list(tmp_path.rglob("*.json"))


def test_run_transplant_equip_gems_and_report(tmp_path):
    calls = []
    bases = {"Ancestral Tiara": {"req": {"level": 70, "strength": 0, "dexterity": 0, "intelligence": 150}}}
    rep = tp.run_transplant(REF, USER, runner=fake(calls), out_dir=tmp_path / "s", reports_dir=tmp_path / "r",
                            today="2026-12-14", bases=bases, game_version="1.0.0")
    labels = {s: [e["label"] for e in rep["sections"][s]] for s in rep["sections"]}
    assert labels["提升输出"] == ["宝石 Heft 换 Close Combat I", "装备 Body Armour"]   # +20% 在 +10% 前
    assert labels["补短板"] == ["装备 Helmet"]
    helmet = rep["sections"]["补短板"][0]
    assert "智力需 150(你现在 100)" in helmet["requirements"]
    sims = sorted(p.name for p in (tmp_path / "s").glob("*.json"))
    assert len(sims) == 4                                   # 对比 1 + 装备 2 + 宝石 1
    gem = json.loads(next(p for p in (tmp_path / "s").glob("*.json")
                          if json.loads(p.read_text(encoding="utf-8"))["kind"] == "skill").read_text(encoding="utf-8"))
    assert gem["gem_in"] == "Heft" and gem["gem_out"] == "Close Combat I" and gem["build"]["sha"]
    assert gem["metrics"]["CombinedDPS"]["deltaPct"] == 20.0
    assert (tmp_path / "r" / "2026-12-14_2026-12-14-001.md").exists()
    assert json.loads((tmp_path / "r" / "2026-12-14_2026-12-14-001.json").read_text(encoding="utf-8"))["ref"] == REF["id"]
    assert rep["tree"] == {"removed": 2, "added": 3} and calls[-1][3] == "stop"
    assert all(not str(a).startswith("http") for c in calls for a in c)


def test_main_skill_differs_skips_gems(tmp_path):
    other = dict(REF, pob_code=pobxml.encode(REF_XML.replace("LightningRodPlayer", "LightningArrowPlayer")))
    rep = tp.run_transplant(other, USER, runner=fake([]), out_dir=tmp_path / "s", reports_dir=tmp_path / "r",
                            today="2026-12-14", game_version="1.0.0")
    assert any("主技能不同" in s for s in rep["skipped"])
    assert not any(e["kind"] == "skill" for sec in rep["sections"].values() for e in sec)


def test_failed_item_recorded_not_fatal(tmp_path):
    calls = []
    base_fake = fake(calls)

    def flaky(cmd):
        if cmd[3] == "what-if" and "Helmet" in cmd:
            return json.dumps({"ok": False, "code": "E", "error": "helmet broke"})
        return base_fake(cmd)
    rep = tp.run_transplant(REF, USER, runner=flaky, out_dir=tmp_path / "s", reports_dir=tmp_path / "r",
                            today="2026-12-14", game_version="1.0.0")
    assert rep["failed"] and rep["failed"][0]["label"] == "装备 Helmet" and "helmet broke" in rep["failed"][0]["error"]
    assert any(e["label"] == "装备 Body Armour" for e in rep["sections"]["提升输出"])


def test_compare_missing_metric_skipped(tmp_path):
    base_fake = fake([])

    def r(cmd):
        out = base_fake(cmd)
        if cmd[3] == "compare":
            d = json.loads(out)
            d["main"].pop("life"); d["ref"].pop("life")
            return json.dumps(d)
        return out
    rec = tp.run_compare(REF, USER, runner=r, out_dir=tmp_path, today="2026-12-14", game_version="1.0.0")
    assert "Life" not in rec["metrics"] and "CombinedDPS" in rec["metrics"]


def test_cli_missing_game_version_blocks(tmp_path, monkeypatch, capsys):
    import poe2radar.kb, poe2radar.refbuild, poe2radar.sample
    b = tmp_path / "b.json"
    b.write_text(json.dumps({"pob_code": USER, "league": "L"}), encoding="utf-8")
    (tmp_path / "data/ref").mkdir(parents=True)
    (tmp_path / "data/ref/leagues.json").write_text("[]", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(poe2radar.kb, "load_game_version", lambda: None)
    monkeypatch.setattr(poe2radar.refbuild, "load_ref", lambda i: REF)
    monkeypatch.setattr(poe2radar.sample, "pick_trade_league", lambda d: "L")
    called = []
    monkeypatch.setattr(tp, "run", lambda *a, **k: called.append(a))
    assert tp.cli("transplant", "x", b) == 1
    assert "不能运行" in capsys.readouterr().out and not called


def test_cli_missing_build_file(tmp_path, capsys):
    assert tp.cli("compare", "x", tmp_path / "nope.json") == 1
    assert "不能运行" in capsys.readouterr().out


def _recs(d):
    return [json.loads(p.read_text(encoding="utf-8")) for p in Path(d).glob("*.json")]


def test_gem_sim_failure_recorded(tmp_path):
    base_fake = fake([])
    st = {"heft": False}

    def r(cmd):
        if cmd[3] == "load":
            st["heft"] = "SupportHeftPlayer" in pobxml.decode(Path(cmd[5]).read_text(encoding="utf-8"))
        if cmd[3] == "summary" and st["heft"]:
            d = json.loads(base_fake(cmd))
            d.pop("coreStats")
            return json.dumps(d)
        return base_fake(cmd)
    rep = tp.run_transplant(REF, USER, runner=r, out_dir=tmp_path / "s", reports_dir=tmp_path / "r",
                            today="2026-12-14", game_version="1.0.0")
    assert any(f["label"].startswith("宝石") for f in rep["failed"])
    assert not any(x["kind"] == "skill" for x in _recs(tmp_path / "s"))
    assert any(e["label"] == "装备 Body Armour" for e in rep["sections"]["提升输出"])
    assert (tmp_path / "r" / "2026-12-14_2026-12-14-001.md").exists()


def test_baseline_without_metrics_stops_before_any_record(tmp_path):
    base_fake = fake([])

    def r(cmd):
        if cmd[3] == "summary":
            d = json.loads(base_fake(cmd))
            d.pop("coreStats")
            return json.dumps(d)
        return base_fake(cmd)
    with pytest.raises(RuntimeError, match="coreStats 为空"):
        tp.run_transplant(REF, USER, runner=r, out_dir=tmp_path / "s", reports_dir=tmp_path / "r",
                          today="2026-12-14", game_version="1.0.0")
    assert not list(tmp_path.rglob("*.json"))


def test_pob_config_on_all_record_kinds(tmp_path):
    tp.run_transplant(REF, USER, runner=fake([]), out_dir=tmp_path / "s", reports_dir=tmp_path / "r",
                      today="2026-12-14", game_version="1.0.0")
    recs = _recs(tmp_path / "s")
    assert {x["kind"] for x in recs} == {"compare", "skill", "equip"}
    assert all(x["pob_config"] == tp.POB_CONFIG for x in recs)
    assert next(x for x in recs if x["kind"] == "skill")["requirements"] is None


def test_compare_all_empty_metrics_raises(tmp_path):
    base_fake = fake([])

    def r(cmd):
        out = base_fake(cmd)
        if cmd[3] == "compare":
            return json.dumps(dict(json.loads(out), main={}, ref={}))
        return out
    with pytest.raises(RuntimeError, match="没有可用指标"):
        tp.run_compare(REF, USER, runner=r, out_dir=tmp_path, today="2026-12-14", game_version="1.0.0")
    assert not list(tmp_path.rglob("*.json"))


def test_best_swap_one_row_per_ref_support(tmp_path):
    user2 = USER_XML.replace('<Gem nameSpec="Close Combat I"',
                             '<Gem nameSpec="Foo" skillId="SupportFooPlayer" level="1" quality="0" enabled="true"/>\n'
                             '<Gem nameSpec="Close Combat I"')
    base_fake = fake([])
    st = {"x": ""}

    def r(cmd):
        if cmd[3] == "load":
            st["x"] = pobxml.decode(Path(cmd[5]).read_text(encoding="utf-8"))
        if cmd[3] == "summary" and "SupportHeftPlayer" in st["x"]:
            d = json.loads(base_fake(cmd))
            d["coreStats"]["CombinedDPS"] = 110.0 if "SupportFooPlayer" not in st["x"] else 130.0
            return json.dumps(d)
        return base_fake(cmd)
    rep = tp.run_transplant(REF, pobxml.encode(user2), runner=r, out_dir=tmp_path / "s", reports_dir=tmp_path / "r",
                            today="2026-12-14", game_version="1.0.0")
    rows = [e for sec in rep["sections"].values() for e in sec if e["kind"] == "skill"]
    assert [e["label"] for e in rows] == ["宝石 Heft 换 Close Combat I"]
    assert len([x for x in _recs(tmp_path / "s") if x["kind"] == "skill"]) == 2


def test_all_user_supports_in_ref_skips(tmp_path):
    user2 = USER_XML.replace('<Gem nameSpec="Close Combat I" skillId="SupportCloseCombatPlayer" level="1" quality="0" enabled="true"/>', "")
    rep = tp.run_transplant(REF, pobxml.encode(user2), runner=fake([]), out_dir=tmp_path / "s",
                            reports_dir=tmp_path / "r", today="2026-12-14", game_version="1.0.0")
    assert any("你的辅助宝石都在参考组里" in x for x in rep["skipped"])


def test_equip_no_op_is_skipped_not_failed(tmp_path):
    base_fake = fake([])

    def r(cmd):
        if cmd[3] == "what-if" and "Helmet" in cmd:
            return json.dumps({"ok": False, "code": "POE2-NO-OP", "error": "no change"})
        return base_fake(cmd)
    rep = tp.run_transplant(REF, USER, runner=r, out_dir=tmp_path / "s", reports_dir=tmp_path / "r",
                            today="2026-12-14", game_version="1.0.0")
    assert not rep["failed"]
    assert "装备 Helmet:效果与现有相同,跳过" in rep["skipped"]


def test_cli_engine_runtime_error_returns_1(tmp_path, monkeypatch, capsys):
    import poe2radar.kb, poe2radar.refbuild, poe2radar.sample
    b = tmp_path / "b.json"
    b.write_text(json.dumps({"pob_code": USER, "league": "L"}), encoding="utf-8")
    (tmp_path / "data/ref").mkdir(parents=True)
    (tmp_path / "data/ref/leagues.json").write_text("[]", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(poe2radar.kb, "load_game_version", lambda: "1.0.0")
    monkeypatch.setattr(poe2radar.refbuild, "load_ref", lambda i: REF)
    monkeypatch.setattr(poe2radar.sample, "pick_trade_league", lambda d: "L")

    def boom(*a, **k):
        raise RuntimeError("POE2-X: load failed")
    monkeypatch.setattr(tp, "run_transplant", boom)
    monkeypatch.setattr(tp, "run_compare", boom)
    assert tp.cli("transplant", "x", b) == 1
    assert tp.cli("compare", "x", b) == 1
    assert "不能运行" in capsys.readouterr().out
