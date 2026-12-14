# tests/test_kb.py
import json

import yaml

from poe2radar import kb


def E(**over):
    e = {"id": "KN-0001", "claim": "胸甲换 X 不划算", "why": "闪避大降", "confidence": "推算",
         "evidence": [{"type": "doc", "ref": "docs/book/机制.md"}], "game_version": "0.5.5",
         "checked": "2026-12-12", "status": "有效", "refs": ["Wyrmscale Coat"], "applies_to": ["gear_targets"]}
    e.update(over)
    return e


def _sim(root, sid, **over):
    rec = {"id": sid, "tool": "pob4agents", "metrics": {"Life": {"before": 1, "after": 2, "delta": 1, "deltaPct": 100}},
           "build": {"sha": "abc"}, "pob2Version": "0.25.0", "gamePatch": "0.5.5", "warnings": []}
    rec.update(over)
    d = root / "data/research/sims"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{sid}.json").write_text(json.dumps(rec), encoding="utf-8")


def SIM(sid="2026-12-12-001", **over):
    return E(confidence="模拟", evidence=[{"type": "sim", "ref": sid}], **over)


def test_check_ok_and_field_errors(tmp_path):
    assert kb.check([E()], tmp_path) == []
    errs = kb.check([E(id="K1"), E(confidence="猜的"), E(id="KN-0002", status="作废")], tmp_path)
    assert any("K1" in x for x in errs) and any("猜的" in x for x in errs) and any("作废" in x for x in errs)
    errs = kb.check([E(), E()], tmp_path)
    assert any("重复" in x for x in errs)
    bad = E()
    del bad["why"]
    assert any("why" in x for x in kb.check([bad], tmp_path))


def test_confidence_requires_matching_evidence(tmp_path):
    (tmp_path / "data/research/sims").mkdir(parents=True)
    _sim(tmp_path, "2026-12-12-001")
    ok = E(confidence="模拟", evidence=[{"type": "sim", "ref": "2026-12-12-001"}])
    assert kb.check([ok], tmp_path) == []
    assert kb.check([E(confidence="模拟", evidence=[{"type": "sim", "ref": "nope"}])], tmp_path)
    assert kb.check([E(confidence="模拟")], tmp_path)
    assert kb.check([E(confidence="实测", evidence=[{"type": "url", "ref": "https://x"}])], tmp_path)
    assert kb.check([E(confidence="实测", evidence=[{"type": "url", "ref": "https://x", "n": 30}])], tmp_path) == []
    assert kb.check([E(confidence="官方")], tmp_path)
    assert kb.check([E(confidence="数据", evidence=[{"type": "data", "ref": "data/x.json"}])], tmp_path)
    assert kb.check([E(evidence=[])], tmp_path)


def test_overturned_needs_replacement(tmp_path):
    assert kb.check([E(status="已推翻")], tmp_path)
    assert kb.check([E(status="已推翻", replaced_by="KN-0002"), E(id="KN-0002")], tmp_path) == []


def test_changed_keys_and_mark_stale():
    md = "# 说明书变更\n\n## 底子:新增 1\n\n- 新增 Gold Ring:金戒指\n- 改动 IncreasedLife13:+(200-214) → +(210-224)\n- 删除 Wyrmscale Coat:\n"
    keys = kb.changed_keys(md)
    assert keys == {"Gold Ring", "IncreasedLife13", "Wyrmscale Coat"}
    es = [E(), E(id="KN-0002", refs=["Other"]), E(id="KN-0003", status="已推翻", replaced_by="KN-0002")]
    assert kb.mark_stale(es, keys) == ["KN-0001"]
    assert es[0]["status"] == "可能过期" and es[1]["status"] == "有效" and es[2]["status"] == "已推翻"


def test_load_and_cli(tmp_path, monkeypatch, capsys):
    (tmp_path / "docs/kb").mkdir(parents=True)
    (tmp_path / "docs/kb/entries.yaml").write_text(yaml.safe_dump({"entries": [E()]}, allow_unicode=True),
                                                   encoding="utf-8")
    (tmp_path / "docs/book/变更").mkdir(parents=True)
    (tmp_path / "docs/book/变更/2026-12-12_x.md").write_text("- 删除 Wyrmscale Coat:\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert kb.main(["check"]) == 0
    assert kb.main(["mark-stale"]) == 0
    assert kb.load_entries(tmp_path / "docs/kb")[0]["status"] == "可能过期"
    assert kb.main(["stats"]) == 0 and "可能过期 1" in capsys.readouterr().out
    (tmp_path / "docs/kb/entries.yaml").write_text(yaml.safe_dump({"entries": [E(id="bad")]}), encoding="utf-8")
    assert kb.main(["check"]) == 1


def test_refs_required_unless_legend(tmp_path):
    assert any("缺 refs" in x for x in kb.check([E(refs=[])], tmp_path))
    assert any("缺 refs" in x for x in kb.check([E(refs=None)], tmp_path))
    assert any("refs" in x for x in kb.check([E(refs="Wyrmscale Coat")], tmp_path))
    assert kb.check([E(confidence="传说", refs=[], evidence=[{"type": "user", "ref": "我的体感"}])], tmp_path) == []


def test_user_only_inference_must_be_legend(tmp_path):
    errs = kb.check([E(evidence=[{"type": "user", "ref": "我的体感"}])], tmp_path)
    assert any("只有用户说法" in x for x in errs)
    assert kb.check([E(confidence="传说", evidence=[{"type": "user", "ref": "我的体感"}])], tmp_path) == []


def test_malformed_entries_report_not_crash(tmp_path):
    errs = kb.check(["junk", E(evidence=["x"]), E(id="KN-0003", evidence="str"),
                     E(id="KN-0004", status="已推翻", replaced_by="KN-0004")], tmp_path)
    assert any("不是映射" in x for x in errs)
    assert any("evidence 每项" in x for x in errs)
    assert any("evidence 必须是列表" in x for x in errs)
    assert any("不能指向自己" in x for x in errs)


def test_save_keeps_header(tmp_path, monkeypatch):
    header = "# 知识库条目(头注释)\n# 第二行\n"
    (tmp_path / "docs/kb").mkdir(parents=True)
    (tmp_path / "docs/kb/entries.yaml").write_text(header + yaml.safe_dump({"entries": [E()]}, allow_unicode=True),
                                                   encoding="utf-8")
    (tmp_path / "docs/book/变更").mkdir(parents=True)
    (tmp_path / "docs/book/变更/2026-12-12_x.md").write_text("- 删除 Wyrmscale Coat:\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert kb.main(["mark-stale"]) == 0
    text = (tmp_path / "docs/kb/entries.yaml").read_text(encoding="utf-8")
    assert text.startswith(header)
    assert kb.load_entries(tmp_path / "docs/kb")[0]["status"] == "可能过期"


def test_mark_stale_prefers_json_sibling(tmp_path, monkeypatch):
    import json
    (tmp_path / "docs/kb").mkdir(parents=True)
    (tmp_path / "docs/kb/entries.yaml").write_text(yaml.safe_dump({"entries": [E()]}, allow_unicode=True),
                                                   encoding="utf-8")
    d = tmp_path / "docs/book/变更"
    d.mkdir(parents=True)
    (d / "2026-12-12_x.md").write_text("- 删除 Wyrmscale Coat:\n", encoding="utf-8")   # md 里有
    (d / "2026-12-12_x.json").write_text(json.dumps(["Other"]), encoding="utf-8")       # JSON 里没有
    monkeypatch.chdir(tmp_path)
    assert kb.main(["mark-stale"]) == 0
    assert kb.load_entries(tmp_path / "docs/kb")[0]["status"] == "有效"


def test_user_only_evidence_only_legend_for_every_confidence(tmp_path):
    errs = kb.check([E(confidence="实测", evidence=[{"type": "user", "ref": "x", "n": 5}])], tmp_path)
    assert any("只有用户说法" in x for x in errs)


def test_sim_archive_must_be_valid(tmp_path):
    _sim(tmp_path, "2026-12-12-001")
    assert kb.check([SIM()], tmp_path) == []
    cases = {"x1": {"tool": "other"}, "x2": {"id": "zzz"}, "x3": {"metrics": {}}, "x4": {"build": {}},
             "x5": {"pob2Version": None}, "x6": {"gamePatch": "0.5.4"}}
    for sid, over in cases.items():
        _sim(tmp_path, sid, **over)
        errs = kb.check([SIM(sid)], tmp_path)
        assert any("不是有效的模拟存档" in x and sid in x for x in errs), (sid, errs)
    d = tmp_path / "data/research/sims"
    (d / "bad.json").write_text("{not json", encoding="utf-8")
    (d / "lst.json").write_text("[]", encoding="utf-8")
    assert any("不是有效的模拟存档" in x for x in kb.check([SIM("bad")], tmp_path))
    assert any("不是有效的模拟存档" in x for x in kb.check([SIM("lst")], tmp_path))


def test_sim_red_text_needs_why(tmp_path):
    _sim(tmp_path, "2026-12-12-001", warnings=["[RED-TEXT-GATE] 2 lines"])
    errs = kb.check([SIM()], tmp_path)
    assert any("红字" in x for x in errs)
    assert kb.check([SIM(why="PoB 没算 2 条红字词条,实际略高")], tmp_path) == []


def test_data_needs_n(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data/x.json").write_text("{}", encoding="utf-8")
    assert any("n" in x for x in kb.check([E(confidence="数据", evidence=[{"type": "data", "ref": "data/x.json"}])], tmp_path))
    assert kb.check([E(confidence="数据", evidence=[{"type": "data", "ref": "data/x.json", "n": 9}])], tmp_path) == []


def test_version_lag():
    es = [E(), E(id="KN-0002", game_version="0.5.6"), E(id="KN-0003", game_version="0.4", status="已推翻"),
          E(id="KN-0004", game_version=0.5)]
    assert kb.version_lag(es, "0.5.6") == ["KN-0001", "KN-0004"]


def test_mark_stale_processes_all_unprocessed_pages(tmp_path, monkeypatch):
    (tmp_path / "docs/kb").mkdir(parents=True)
    (tmp_path / "docs/kb/entries.yaml").write_text(yaml.safe_dump({"entries": [
        E(), E(id="KN-0002", refs=["Other"])]}, allow_unicode=True), encoding="utf-8")
    d = tmp_path / "docs/book/变更"
    d.mkdir(parents=True)
    (d / "2026-12-10_a.md").write_text("- 删除 Wyrmscale Coat:\n", encoding="utf-8")
    (d / "2026-12-11_b.md").write_text("- 改动 Other:x\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert kb.main(["mark-stale"]) == 0
    es = {e["id"]: e["status"] for e in kb.load_entries(tmp_path / "docs/kb")}
    assert es == {"KN-0001": "可能过期", "KN-0002": "可能过期"}
    assert set((tmp_path / "docs/kb/.stale_marked").read_text(encoding="utf-8").split()) == \
        {"2026-12-10_a.md", "2026-12-11_b.md"}
    # 复核回有效后重跑:不再对已处理页动作
    p = tmp_path / "docs/kb/entries.yaml"
    p.write_text(p.read_text(encoding="utf-8").replace("可能过期", "有效"), encoding="utf-8")
    assert kb.main(["mark-stale"]) == 0
    assert {e["status"] for e in kb.load_entries(tmp_path / "docs/kb")} == {"有效"}
    # --change 只处理指定页
    assert kb.main(["mark-stale", "--change", str(d / "2026-12-10_a.md")]) == 0
    es = {e["id"]: e["status"] for e in kb.load_entries(tmp_path / "docs/kb")}
    assert es == {"KN-0001": "可能过期", "KN-0002": "有效"}


def test_yaml_error_is_readable(tmp_path, monkeypatch, capsys):
    (tmp_path / "docs/kb").mkdir(parents=True)
    (tmp_path / "docs/kb/entries.yaml").write_text("entries:\n  - id: [unclosed\n    x: 1\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert kb.main(["check"]) == 1
    err = capsys.readouterr().err
    assert "entries.yaml: YAML 格式错(第" in err and "Traceback" not in err


def test_norm_version_pads_to_three():
    assert kb.norm_version("1.0") == "1.0.0" and kb.norm_version("0.5") == "0.5.0"
    assert kb.norm_version("0.5.5.10") == "0.5.5" and kb.norm_version(None) == "None"


def test_norm_version_used_for_lag_and_sim(tmp_path):
    assert kb.norm_version("0.5.5.10") == "0.5.5" and kb.norm_version("0.5.5") == "0.5.5"
    assert kb.version_lag([E(game_version="0.5.5")], "0.5.5.10") == []
    assert kb.version_lag([E(game_version="0.5.4")], "0.5.5.10") == ["KN-0001"]
    _sim(tmp_path, "2026-12-12-001", gamePatch="0.5.5.10")
    assert kb.check([SIM()], tmp_path) == []
    _sim(tmp_path, "2026-12-12-002", gamePatch="0.5.6.1")
    assert kb.check([SIM("2026-12-12-002")], tmp_path)


def test_measured_n_must_be_on_non_user_evidence(tmp_path):
    from poe2radar import kb
    e = E(confidence="实测", evidence=[{"type": "user", "ref": "我说的", "n": 5}, {"type": "doc", "ref": "x"}])
    assert any("样本量" in x for x in kb.check([e], tmp_path))
    ok = E(confidence="实测", evidence=[{"type": "url", "ref": "https://x", "n": 30}])
    assert kb.check([ok], tmp_path) == []


def test_measured_n_not_satisfied_by_ref_evidence(tmp_path):
    from poe2radar import kb
    d = tmp_path / "data/research/refs"
    d.mkdir(parents=True)
    (d / "X.json").write_text("{}", encoding="utf-8")
    e = E(confidence="实测", evidence=[{"type": "ref", "ref": "X", "n": 3}, {"type": "doc", "ref": "docs/x.md"}])
    assert any("实测" in x for x in kb.check([e], tmp_path))


def test_applies_to_required_and_valid(tmp_path):
    bad = E()
    del bad["applies_to"]
    assert any("applies_to" in x for x in kb.check([bad], tmp_path))
    assert any("applies_to" in x for x in kb.check([E(applies_to=[])], tmp_path))
    assert any("applies_to" in x for x in kb.check([E(applies_to="qa")], tmp_path))
    assert any("瞎写" in x for x in kb.check([E(applies_to=["qa", "瞎写"])], tmp_path))
    assert kb.check([E(applies_to=["templates", "pricing"])], tmp_path) == []


def test_find_splits_valid_and_stale():
    es = [E(id="KN-0001", applies_to=["templates"], claim="鞋子要移速"),
          E(id="KN-0002", applies_to=["templates", "rules"], status="可能过期", claim="戒指补抗"),
          E(id="KN-0003", applies_to=["templates"], status="已推翻", replaced_by="KN-0001"),
          E(id="KN-0004", applies_to=["qa"]),
          E(id="KN-0005", applies_to=["templates"], refs=["Divine Orb"], why="开服 D 跌")]
    valid, stale = kb.find(es, "templates")
    assert [e["id"] for e in valid] == ["KN-0001", "KN-0005"] and [e["id"] for e in stale] == ["KN-0002"]
    valid, stale = kb.find(es, "templates", q="移速")
    assert [e["id"] for e in valid] == ["KN-0001"] and stale == []
    assert [e["id"] for e in kb.find(es, "templates", q="d 跌")[0]] == ["KN-0005"]     # 查 why,不分大小写
    assert [e["id"] for e in kb.find(es, "templates", ref="divine orb")[0]] == ["KN-0005"]
    try:
        kb.find(es, "瞎写")
        assert False
    except kb.KbError:
        pass


def test_references_and_idle(tmp_path):
    (tmp_path / "strategy").mkdir()
    (tmp_path / "strategy/templates.yaml").write_text("evidence:\n  - {kb: KN-0001}\n", encoding="utf-8")
    (tmp_path / "strategy/rules.yaml").write_text("# 依据 KN-0002(某某)\n", encoding="utf-8")
    (tmp_path / "docs/specs").mkdir(parents=True)
    (tmp_path / "docs/specs/x.md").write_text("起点是 KN-0003。", encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("KN-0004", encoding="utf-8")          # 不算决策引用
    assert kb.references(tmp_path) == {"KN-0001", "KN-0002", "KN-0003"}
    es = [E(id="KN-0001"), E(id="KN-0004"), E(id="KN-0005", applies_to=["qa"]),
          E(id="KN-0006", status="可能过期"), E(id="KN-0007", applies_to=["qa", "pricing"])]
    assert [e["id"] for e in kb.idle(es, kb.references(tmp_path))] == ["KN-0004", "KN-0007"]


def test_game_version_file(tmp_path):
    f = tmp_path / "game_version.json"
    assert kb.load_game_version(f) is None
    f.write_text(json.dumps({"version": "1.0.0", "source": "https://x", "updated": "2026-12-12"}), encoding="utf-8")
    assert kb.load_game_version(f) == "1.0.0"
    assert kb.version_lag([E(), E(id="KN-0002", game_version="1.0.0.2")], "1.0.0") == ["KN-0001"]


def test_find_cli(tmp_path, monkeypatch, capsys):
    (tmp_path / "docs/kb").mkdir(parents=True)
    (tmp_path / "docs/kb/entries.yaml").write_text(yaml.safe_dump({"entries": [
        E(claim="有效的那条"), E(id="KN-0002", status="可能过期", claim="旧的那条")]}, allow_unicode=True), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert kb.main(["find", "--applies", "gear_targets"]) == 0
    out = capsys.readouterr().out
    assert "KN-0001" in out and "有效的那条" in out and "可能过期" in out and "KN-0002" in out
    assert out.index("KN-0001") < out.index("KN-0002")
    assert kb.main(["find", "--applies", "rules"]) == 0 and "没有" in capsys.readouterr().out
    assert kb.main(["find", "--applies", "瞎写"]) == 1


def test_ref_evidence_must_exist(tmp_path):
    e = E(evidence=[{"type": "ref", "ref": "2026-12-14-001"}, {"type": "doc", "ref": "docs/x.md"}])
    assert any("参考 build 2026-12-14-001 不存在" in x for x in kb.check([e], tmp_path))
    d = tmp_path / "data/research/refs"
    d.mkdir(parents=True)
    (d / "2026-12-14-001.json").write_text("{}", encoding="utf-8")
    assert kb.check([e], tmp_path) == []


def test_ref_only_evidence_max_inferred(tmp_path):
    d = tmp_path / "data/research/refs"
    d.mkdir(parents=True)
    (d / "X.json").write_text("{}", encoding="utf-8")
    ev = [{"type": "ref", "ref": "X", "n": 3}]
    assert any("只有参考 build" in x for x in kb.check([E(confidence="实测", evidence=ev)], tmp_path))
    assert kb.check([E(confidence="推算", evidence=ev)], tmp_path) == []
    assert any("缺 ref 编号" in x and "None" not in x for x in kb.check([E(evidence=[{"type": "ref"}])], tmp_path))
    assert any("缺 ref 编号" in x for x in kb.check([E(evidence=[{"type": "ref", "ref": ""}])], tmp_path))
