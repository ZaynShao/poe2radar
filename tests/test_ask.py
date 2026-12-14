# tests/test_ask.py
import json

import pytest

from poe2radar import ask
from poe2radar.book_build import build
from poe2radar.book_db import save_db
from tests.book_fixtures import tiny_src


@pytest.fixture
def repo(tmp_path):
    save_db(build(tiny_src()), {"repoe": "0.5.5.10"}, tmp_path / "data/ref/book")
    (tmp_path / "docs/book/变更").mkdir(parents=True)
    (tmp_path / "docs/book/变更/2026-12-01_a_to_b.md").write_text("旧变更", encoding="utf-8")
    (tmp_path / "docs/book/变更/2026-12-11_b_to_c.md").write_text("新变更", encoding="utf-8")
    (tmp_path / "reports/digest").mkdir(parents=True)
    (tmp_path / "reports/digest/2026-12-11.md").write_text("# 摘要", encoding="utf-8")
    return tmp_path


def test_lookup_exact_zh_and_fuzzy(repo):
    b = ask.Book(repo)
    r = b.lookup("混沌石")
    assert r["matches"][0]["kind"] == "item" and r["matches"][0]["name"] == "Chaos Orb"
    assert r["source"] == {"repoe": "0.5.5.10"}
    assert b.lookup("fireball")["matches"][0]["kind"] == "gem"
    fuzzy = b.lookup("Rusted Cuiras")
    assert fuzzy["matches"][0]["name"] == "Rusted Cuirass"
    assert b.lookup("zzzz")["matches"] == [] and "查不到" in b.lookup("zzzz")["summary"]


def test_tier(repo):
    b = ask.Book(repo)
    r = b.tier("maximum Life", 25, "Rusted Cuirass")
    c = r["candidates"][0]
    assert (c["tier"], c["of"], c["level"], c["range"]) == (1, 2, 6, [20, 29])
    assert "T1/2" in r["summary"]
    out = b.tier("最大生命", 99)
    assert out["candidates"][0]["tier"] is None and "不在任何档" in out["candidates"][0]["note"]
    assert "查不到" in b.tier("Mana", 5)["summary"]


def test_base_mods_and_which_bases(repo):
    b = ask.Book(repo)
    r = b.base_mods("鏽蝕胸甲")
    assert r["base"] == "Rusted Cuirass" and r["pool"] == "Body Armour#1"
    assert [g["group"] for g in r["prefix"]] == ["IncreasedLife"] and r["prefix"][0]["tiers"][0]["tier"] == 1
    w = b.which_bases("Fire Resistance")
    assert w["pools"][0]["bases"] == ["Rusted Cuirass"] and w["pools"][0]["group"] == "FireResistance"


def test_diff_and_digest(repo):
    b = ask.Book(repo)
    assert b.diff()["text"] == "新变更"
    assert b.diff("2026-12-01")["text"] == "旧变更"
    assert b.digest()["text"] == "# 摘要"


def test_call_and_cli(repo, capsys, monkeypatch):
    b = ask.Book(repo)
    assert ask.call(b, "lookup", {"q": "混沌石"})["matches"][0]["zh"] == "混沌石"
    with pytest.raises(ValueError):
        ask.call(b, "nope", {})
    monkeypatch.chdir(repo)
    assert ask.main(["tier", "maximum Life", "25", "--base", "Rusted Cuirass"]) == 0
    assert json.loads(capsys.readouterr().out)["candidates"][0]["tier"] == 1


def test_tools_registry_matches_methods():
    names = [t["name"] for t in ask.TOOLS]
    assert names == ["lookup", "tier", "base_mods", "which_bases", "diff", "appraise", "digest", "kb_find", "market"]
    for t in ask.TOOLS:
        assert callable(getattr(ask.Book, t["method"]))


def test_tier_negative_range(tmp_path):
    db = build(tiny_src())
    db["mods"]["Reduced1"] = {"name": "Slow", "affix": "suffix", "group": "ReducedBleed", "level": 10,
                              "text": "(56-60)% reduced Bleeding Duration",
                              "stats": [{"id": "bleed_dur", "min": -60, "max": -56, "trade_text": "#% reduced Bleeding Duration"}],
                              "trade": ["explicit.stat_1"], "trade_text": "#% reduced Bleeding Duration", "zh": "", "weight": 100}
    db["pools"]["Body Armour#1"]["suffix"]["ReducedBleed"] = ["Reduced1"]
    save_db(db, {"repoe": "0.5.5.10"}, tmp_path / "data/ref/book")
    c = ask.Book(tmp_path).tier("Bleeding Duration", 58, "Rusted Cuirass")["candidates"][0]
    assert c["tier"] == 1 and c["range"] == [-60, -56]


def test_kb_find(repo):
    import yaml
    (repo / "docs/kb").mkdir(parents=True)
    base = {"why": "w", "confidence": "传说", "evidence": [{"type": "user", "ref": "x"}], "game_version": "1.0.0",
            "checked": "2026-12-12"}
    (repo / "docs/kb/e.yaml").write_text(yaml.safe_dump({"entries": [
        dict(base, id="KN-0001", claim="鞋子要移速", status="有效", applies_to=["templates"]),
        dict(base, id="KN-0002", claim="旧结论", status="可能过期", applies_to=["templates"]),
        dict(base, id="KN-0003", claim="问答", status="有效", applies_to=["qa"])]}, allow_unicode=True),
        encoding="utf-8")
    b = ask.Book(repo)
    r = ask.call(b, "kb_find", {"applies": "templates"})
    assert [e["id"] for e in r["valid"]] == ["KN-0001"] and [e["id"] for e in r["stale"]] == ["KN-0002"]
    assert "_file" not in r["valid"][0] and "有效 1 条" in r["summary"] and "可能过期 1 条" in r["summary"]
    assert ask.call(b, "kb_find", {"applies": "templates", "q": "移速"})["stale"] == []
    with pytest.raises(Exception):
        ask.call(b, "kb_find", {"applies": "瞎写"})
    with pytest.raises(ValueError):
        ask.call(b, "kb_find", {})


def test_market_tool_builds_query_and_passes_repo_paths(repo, monkeypatch):
    """market 工具:参数 → 买家查询;联赛、汇率、限速状态、build 和存档都落在 --repo 指的仓库里。"""
    from poe2radar import market
    from pathlib import Path
    (repo / "data/builds").mkdir(parents=True)
    (repo / "data/builds/latest.json").write_text(json.dumps({"pob_code": "CODE", "level": 31}), encoding="utf-8")
    seen = {}
    monkeypatch.setattr(market, "from_repo", lambda r, league="auto": ("Lg", {"chaos": 0.05}, "CLIENT"))

    def fake_run(client, league, query, rates, fetch, slot, code_file, meta, objective, note, out_dir=None, **kw):
        seen.update(client=client, league=league, query=query, fetch=fetch, slot=slot, note=note, out_dir=out_dir,
                    code=Path(code_file).read_text(encoding="utf-8"), meta=meta, main_skill=kw.get("main_skill"),
                    objective=objective)
        return {"id": "2026-12-14-001", "league": league, "total": 0, "rows": [], "url": "u",
                "calls": {"search": 1, "fetch": 0}}

    monkeypatch.setattr(market, "run", fake_run)
    res = ask.call(ask.Book(repo), "market", {"category": "weapon.dagger", "mins": "dps=110, explicit.stat_1=65",
                                              "req_level_max": 31, "price_max": 5, "currency": "chaos",
                                              "slot": "Weapon 1", "main_skill": "Shadow Assault", "objective": "dot_pct",
                                              "fetch": 10,
                                              "note": "测试"})
    f = seen["query"]["query"]["filters"]
    assert f["req_filters"]["filters"]["lvl"] == {"max": 31} and f["equipment_filters"]["filters"] == {"dps": {"min": 110.0}}
    assert seen["query"]["query"]["stats"][0]["filters"] == [{"id": "explicit.stat_1", "value": {"min": 65.0}}]
    assert seen["client"] == "CLIENT" and seen["slot"] == "Weapon 1" and seen["fetch"] == 10 and seen["code"] == "CODE"
    assert seen["out_dir"] == repo / "data/research/market" and seen["meta"]["level"] == 31
    assert seen["main_skill"] == "Shadow Assault" and seen["objective"] == "dot_pct"
    with pytest.raises(ValueError, match="objective"):
        ask.call(ask.Book(repo), "market", {"category": "weapon.dagger", "objective": "vibes"})
    assert res["record"]["id"] == "2026-12-14-001" and "共 0 件" in res["summary"]
