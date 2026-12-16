import copy

from poe2radar.templates import Known, expand_steps, gate, validate_templates

KNOWN = Known(
    stats={"pseudo.pseudo_increased_movement_speed", "pseudo.pseudo_total_elemental_resistance",
           "pseudo.pseudo_total_life", "explicit.stat_1", "explicit.stat_2", "explicit.stat_3", "explicit.stat_4"},
    categories={"armour.boots", "accessory.ring"},
    bases={"Treerunner Shoes"},
)

GOOD = {
    "id": "boots-ms-res",
    "status": "trial",
    "category": "armour.boots",
    "rarity": "rare",
    "exclude_corrupted": True,
    "require": [
        {"stat": "pseudo.pseudo_increased_movement_speed", "min": 25},
        {"stat": "pseudo.pseudo_total_elemental_resistance", "min": 60},
    ],
    "ladder": {"pseudo.pseudo_increased_movement_speed": [30, 35],
               "pseudo.pseudo_total_life": [70]},
    "evidence": [{"source": "研究报告 Q-A 开荒行", "date": "2026-12-10", "claim": "进图门槛 = 75% 抗 + 25–30% 移速"}],
}


def doc(*templates):
    return {"version": 1, "templates": list(templates)}


def errs_for(**changes):
    t = copy.deepcopy(GOOD)
    for k, v in changes.items():
        if v is None:
            t.pop(k, None)
        else:
            t[k] = v
    return validate_templates(doc(t), KNOWN)


def test_good_template_passes():
    assert validate_templates(doc(GOOD), KNOWN) == []


def test_evidence_is_required():
    assert any("evidence" in e for e in errs_for(evidence=None))
    assert any("evidence" in e for e in errs_for(evidence=[]))
    assert any("claim" in e for e in errs_for(evidence=[{"source": "x", "date": "2026-12-10"}]))


def test_active_cannot_be_written_by_hand():
    assert any("status" in e for e in errs_for(status="active"))


def test_unknown_stat_category_base_rejected():
    assert any("stat" in e for e in errs_for(require=[{"stat": "explicit.nope", "min": 1}]))
    assert any("category" in e for e in errs_for(category="armour.nope"))
    assert any("base_type" in e for e in errs_for(base_type="Nope Shoes"))
    assert errs_for(base_type="Treerunner Shoes") == []


def test_ladder_must_increase_and_stay_small():
    assert any("递增" in e for e in errs_for(ladder={"pseudo.pseudo_total_life": [70, 50]}))
    too_many = {f"explicit.stat_{i}": [1] for i in range(1, 5)}
    assert any("维度" in e for e in errs_for(ladder=too_many))
    long_ladder = {"pseudo.pseudo_increased_movement_speed": [26, 27, 28, 29, 30, 31]}
    assert any("步数" in e for e in errs_for(ladder=long_ladder))


def test_query_complexity_budget():
    req = [{"stat": s, "min": 1} for s in sorted(KNOWN.stats)]   # 7 条
    assert any("复杂度" in e for e in errs_for(require=req, ladder={}))


def test_duplicate_id_and_bad_id():
    assert any("重复" in e for e in validate_templates(doc(GOOD, GOOD), KNOWN))
    assert any("id" in e for e in errs_for(id="Boots MS"))


def test_expand_steps_one_dimension_at_a_time():
    steps = expand_steps(GOOD)
    assert [s["key"] for s in steps] == [
        "base",
        "pseudo.pseudo_increased_movement_speed>=30",
        "pseudo.pseudo_increased_movement_speed>=35",
        "pseudo.pseudo_total_life>=70",
    ]
    base = {f["stat"]: f["min"] for f in steps[0]["filters"]}
    assert base == {"pseudo.pseudo_increased_movement_speed": 25, "pseudo.pseudo_total_elemental_resistance": 60}
    ms35 = {f["stat"]: f["min"] for f in steps[2]["filters"]}
    assert ms35["pseudo.pseudo_increased_movement_speed"] == 35
    assert ms35["pseudo.pseudo_total_elemental_resistance"] == 60
    life = {f["stat"]: f["min"] for f in steps[3]["filters"]}
    assert life["pseudo.pseudo_total_life"] == 70 and life["pseudo.pseudo_increased_movement_speed"] == 25


def _round(conf, saturated=False):
    return {"confidence": conf, "saturated": saturated}


def test_gate_states():
    assert gate({"status": "retired"}, [_round("A"), _round("A")])[0] == "retired"
    state, reason = gate(GOOD, [_round("A")])
    assert state == "trial" and "2 轮" in reason
    assert gate(GOOD, [_round("B"), _round("A")]) == ("active", "最近 2 轮置信度 B/A")
    state, reason = gate(GOOD, [_round("A"), _round("C")])
    assert state == "trial" and "C" in reason
    state, reason = gate(GOOD, [_round("A"), _round("A", saturated=True)])
    assert state == "trial" and "最小计价单位" in reason


BASE = {"id": "base-gold-ring", "kind": "base", "status": "trial", "category": "accessory.ring", "rarity": "normal",
        "base_type": "Treerunner Shoes", "ilvl_min": 82, "every_hours": 24,
        "evidence": [{"source": "NeverSink", "date": "2026-12-11", "claim": "经济档白底"}]}


def test_base_template_rules():
    assert validate_templates(doc(BASE), KNOWN) == []
    errs = validate_templates(doc(dict(BASE, rarity="rare", ilvl_min=None, base_type=None)), KNOWN)
    assert any("rarity" in e for e in errs) and any("ilvl_min" in e for e in errs) and any("base_type" in e for e in errs)
    assert any("require" in e for e in errs_for(require=[]))           # 稀有装模板不能没有词条条件
    assert any("every_hours" in e for e in validate_templates(doc(dict(BASE, every_hours=-1)), KNOWN))
    assert expand_steps(BASE) == [{"key": "base", "filters": []}]


def _kb(id_, status="有效", **over):
    e = {"id": id_, "status": status, "claim": "x", "applies_to": ["templates"]}
    e.update(over)
    return e


def test_evidence_kb_refs():
    from poe2radar.templates import check_kb_refs
    entries = [_kb("KN-0001"), _kb("KN-0002", "可能过期"), _kb("KN-0003", "已推翻", replaced_by="KN-0001")]

    def run(kb_value, **ev):
        t = copy.deepcopy(GOOD)
        t["evidence"].append(dict({"kb": kb_value, "date": "2026-12-12", "claim": "腐化装不能再改"}, **ev))
        return check_kb_refs([t], entries)

    assert run("KN-0001") == ([], [])
    assert run(["KN-0001"]) == ([], [])
    errs, warns = run("KN-0009")
    assert any("KN-0009" in e and "不存在" in e for e in errs)
    errs, warns = run("KN-0003")
    assert any("KN-0003" in e and "已推翻" in e and "KN-0001" in e for e in errs)
    errs, warns = run("KN-0002")
    assert errs == [] and any("KN-0002" in w and "可能过期" in w for w in warns)
    errs, _ = run("kn-1")
    assert any("编号" in e for e in errs)
    assert check_kb_refs([GOOD], entries) == ([], [])          # 不引用知识库照样合法


def test_kb_evidence_item_needs_no_source():
    t = copy.deepcopy(GOOD)
    t["evidence"] = [{"kb": "KN-0001", "date": "2026-12-12", "claim": "c"}]
    assert validate_templates(doc(t), KNOWN) == []
    t["evidence"] = [{"kb": "KN-0001", "date": "2026-12-12"}]
    assert any("claim" in e for e in validate_templates(doc(t), KNOWN))


def test_tag_is_a_short_text_without_spaces():
    assert errs_for(tag="物傷暴擊") == []
    for bad in ("物 傷", "超过六个字的短写法", "a|b", 5, ""):
        assert any("tag" in e for e in errs_for(tag=bad)), bad
