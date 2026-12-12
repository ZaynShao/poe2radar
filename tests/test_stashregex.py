import json
import re
from pathlib import Path

import pytest

from poe2radar import appraise as ap
from poe2radar import stashregex as sr

ZH = ap.prepare(json.loads((Path(__file__).resolve().parents[1] / "data/ref/zh-Hant.json").read_text(encoding="utf-8")))
MS, RES = "pseudo.pseudo_increased_movement_speed", "pseudo.pseudo_total_elemental_resistance"


@pytest.mark.parametrize("n", list(range(0, 130)) + [199, 200, 250, 999, 1000])
def test_ge_regex_exhaustive(n):
    rx = re.compile(sr.ge_regex(n) + "%")
    for v in range(0, 1300):
        assert bool(rx.search(f"增加 +{v}% 移動速度")) is (v >= n), (n, v)


def test_fragment_matches_game_like_text_with_or_without_spaces():
    frag = sr.fragment(MS, 30, ZH)
    rx = re.compile(frag)
    assert rx.search("增加 30% 移動速度") and rx.search("增加35%移動速度")
    assert not rx.search("增加 25% 移動速度") and not rx.search("增加 30% 怪物移動速度")
    life = re.compile(sr.fragment("explicit.stat_3299347043", 70, ZH))
    assert life.search("+80 最大生命") and not life.search("+65 最大生命")
    proj = re.compile(sr.fragment("explicit.stat_1202301673", 2, ZH))
    # EE2 v0.16.5(1.0)起数字在前:“+2 全部投射物技能等級”;待用户在游戏里复制一件实物核对
    assert proj.search("+2 全部投射物技能等級") and not proj.search("+1 全部投射物技能等級")
    assert not proj.search("全部法術技能等級 +3")
    assert sr.fragment(RES, 60, ZH) is None             # 合计值表达不了


def _step(filters, qf, verdict="值得"):
    return {"filters": filters, "qf_div": qf, "verdict": {"verdict": verdict, "price": f"{qf} Div"}}


def test_build_groups_by_tier_and_lists_unexpressible():
    latest = {"league": "T", "updated": "x", "templates": {
        "boots": {"gate": "active", "kind": "rare", "steps": {
            "base": _step([{"stat": MS, "min": 25}, {"stat": RES, "min": 60}], 0.3),
            f"{MS}>=35": _step([{"stat": MS, "min": 35}, {"stat": RES, "min": 60}], 2.0)}},
        "ring": {"gate": "active", "kind": "rare", "steps": {"base": _step([{"stat": RES, "min": 80}], 0.5)}},
        "trial": {"gate": "trial", "kind": "rare", "steps": {"base": _step([{"stat": MS, "min": 10}], 9)}},
        "spear": {"gate": "active", "kind": "base", "base_type": "Akoyan Spear", "ilvl_min": 82,
                  "steps": {"base": _step([], 0.2)}},
        "cheap": {"gate": "active", "kind": "rare", "steps": {"base": _step([{"stat": MS, "min": 10}], 0.01, "不值得")}}}}
    b = sr.build(latest, ZH)
    assert set(b["tiers"]) == {"A", "B"}
    assert "35" not in b["tiers"]["B"][0] and re.search(b["tiers"]["A"][0].strip('"'), "增加 35% 移動速度")
    assert b["bases"]["B"][0].startswith('"物品等級: ') and "艾古亞長矛" in b["bases"]["B"][0]
    assert [s[0] for s in b["skipped"]] == ["ring"]
    md = sr.render(latest, ZH)
    assert "## A 档" in md and "ring" in md and "trial" not in md


def test_pack_splits_long_lines():
    lines = sr._pack([f"alt{i:03d}" + "x" * 40 for i in range(20)])
    assert len(lines) > 1 and all(len(l) <= sr.MAX_LEN for l in lines)


def test_empty_when_no_active():
    md = sr.render({"league": "T", "templates": {}}, ZH)
    assert "暂无通过市场闸的模板" in md
