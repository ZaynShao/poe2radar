import json

import pytest

from poe2radar import market, pobxml, simulate

RATES = {"divine": 1.0, "chaos": 0.05, "exalted": 0.01}


def _listing(i, amount, cur="chaos", pdps=100.0, name="Pain Stinger"):
    return {"id": f"id{i}",
            "listing": {"price": {"type": "~b/o", "amount": amount, "currency": cur},
                        "account": {"name": "SomeSeller#1234"}},
            "item": {"name": name, "baseType": "Engraved Knife", "typeLine": "Engraved Knife", "rarity": "Rare",
                     "ilvl": 31, "properties": [{"name": "[Quality]", "values": [["+10%", 1]], "type": 6}],
                     "requirements": [{"name": "Level", "values": [["27", 0]]}],
                     "implicitMods": [{"description": "Damage of [Ambushing] [Hit|Hits] with this weapon is [Lucky]"}],
                     "explicitMods": [{"description": "Adds 9 to 15 [Physical|Physical] Damage"},
                                      {"description": "72% increased [Physical] Damage"}],
                     "runeMods": [{"description": "16% increased [Physical] Damage"},
                                  {"description": "Bonded: 20% increased effect of Fully Broken Armour"}],
                     "extended": {"dps": pdps, "pdps": pdps, "edps": 0}}}


class FakeClient:
    def __init__(self, n):
        self.calls, self.n = [], n

    def search(self, league, query):
        self.calls.append(("search", league, query))
        return {"id": "QID", "total": 32, "result": [f"id{i}" for i in range(self.n)]}

    def fetch(self, ids, query_id):
        self.calls.append(("fetch", list(ids), query_id))
        return {"result": [_listing(int(i[2:]), 3 + int(i[2:])) for i in ids]}


def test_build_query_buyer_filters():
    q = market.build_query("weapon.dagger", req_level_max=31, price_max=5, currency="chaos",
                           mins={"dps": 110, "explicit.stat_1509134228": 65})
    f = q["query"]["filters"]
    assert q["query"]["status"] == {"option": "securable"} and q["sort"] == {"price": "asc"}
    assert f["type_filters"]["filters"] == {"category": {"option": "weapon.dagger"}, "rarity": {"option": "rare"}}
    assert f["req_filters"]["filters"] == {"lvl": {"max": 31}}
    assert f["equipment_filters"]["filters"] == {"dps": {"min": 110}}
    assert f["trade_filters"]["filters"] == {"price": {"max": 5, "option": "chaos"}}
    assert f["misc_filters"]["filters"] == {"corrupted": {"option": "false"}}
    assert q["query"]["stats"] == [{"type": "and", "filters": [{"id": "explicit.stat_1509134228", "value": {"min": 65}}]}]


def test_build_query_minimal_and_base_type():
    q = market.build_query("armour.boots", base_type="Daggerfoot Shoes", exclude_corrupted=False)
    assert q["query"]["type"] == "Daggerfoot Shoes" and "stats" not in q["query"]
    assert set(q["query"]["filters"]) == {"type_filters"}


def test_build_query_rejects_unknown_min_and_price_without_currency():
    with pytest.raises(ValueError):
        market.build_query("weapon.dagger", mins={"damage_per_second": 1})
    with pytest.raises(ValueError):
        market.build_query("weapon.dagger", price_max=5)


def test_item_text_for_pob():
    text = market.item_text(_listing(0, 3)["item"])
    assert text.splitlines() == [
        "Rarity: RARE", "Pain Stinger", "Engraved Knife", "Quality: +10%", "Item Level: 31", "Implicits: 1",
        "Damage of Ambushing Hits with this weapon is Lucky",
        "Adds 9 to 15 Physical Damage", "72% increased Physical Damage", "16% increased Physical Damage"]


def test_search_spends_one_search_and_at_most_two_fetches_and_drops_seller_names():
    c = FakeClient(30)
    res = market.search(c, "Lg", market.build_query("weapon.dagger"), RATES, fetch=99)
    assert [x[0] for x in c.calls] == ["search", "fetch", "fetch"] and len(res["rows"]) == 20
    assert res["total"] == 32 and res["url"].endswith("/Lg/QID") and res["calls"] == {"search": 1, "fetch": 2}
    r = res["rows"][0]
    assert r["price"] == "3 chaos" and r["price_div"] == pytest.approx(0.15) and r["pdps"] == 100.0
    assert r["req_level"] == 27 and "SomeSeller" not in json.dumps(res)


def test_simulate_rows_reads_before_after_and_keeps_going_on_error(tmp_path):
    code = tmp_path / "b.txt"
    code.write_text("CODE", encoding="utf-8")
    outs = iter([{"ok": True},
                 {"ok": True, "before": {"primaryDpsKey": "CombinedDPS", "primaryDps": 200.0, "totalEhp": 500.0},
                  "after": {"primaryDpsKey": "CombinedDPS", "primaryDps": 250.0, "totalEhp": 450.0}, "warnings": ["w"]},
                 {"ok": False, "code": "POE2-UNKNOWN-BASE", "error": "bad"}])
    seen = []

    def runner(cmd):
        seen.append(cmd)
        return json.dumps(next(outs))

    rows = [{"id": "a", "text": "Rarity: RARE\nA\nEngraved Knife\n"}, {"id": "b", "text": "x"}]
    market.simulate_rows(rows, "Weapon 1", code, runner=runner)
    assert rows[0]["sim"] == {"dps_key": "CombinedDPS", "dps_pct": 25.0, "ehp_pct": -10.0, "warnings": ["w"]}
    assert "POE2-UNKNOWN-BASE" in rows[1]["sim"]["error"]
    assert [c[3] for c in seen] == ["load", "what-if", "what-if"]


def test_frontier_marks_only_gains_no_cheaper_row_matches():
    rows = [{"id": "a", "price_div": 0.15, "sim": {"dps_pct": 14.0}},
            {"id": "b", "price_div": 0.15, "sim": {"dps_pct": 11.0}},
            {"id": "c", "price_div": 0.20, "sim": {"dps_pct": 4.0}},
            {"id": "d", "price_div": 0.25, "sim": {"dps_pct": 28.0}},
            {"id": "e", "price_div": 0.25, "sim": {"dps_pct": -3.0}},
            {"id": "f", "price_div": 0.30, "sim": {"error": "x"}}]
    market.mark_frontier(rows, "dps_pct")
    assert [r["id"] for r in rows if r.get("frontier")] == ["a", "d"]


def test_run_writes_record_without_seller_names(tmp_path):
    rec = market.run(FakeClient(3), "Lg", market.build_query("weapon.dagger"), RATES, fetch=10, note="测试",
                     out_dir=tmp_path, today="2026-12-14")
    saved = json.loads((tmp_path / "2026-12-14-001.json").read_text(encoding="utf-8"))
    assert saved["id"] == rec["id"] == "2026-12-14-001" and saved["note"] == "测试" and saved["league"] == "Lg"
    assert saved["query"]["query"]["status"]["option"] == "securable" and len(saved["rows"]) == 3
    assert "SomeSeller" not in json.dumps(saved)


def test_fetch_failure_keeps_search_result_and_says_why():
    """取回阶段断网或受限:搜索已经花掉了,总数和依据链接要留下,并写明停在哪。不重试。"""
    from poe2radar.trade import NetworkError

    class Flaky(FakeClient):
        def fetch(self, ids, query_id):
            if self.calls and self.calls[-1][0] == "fetch":
                raise NetworkError("URLError: EOF")
            return super().fetch(ids, query_id)

    c = Flaky(20)
    res = market.search(c, "Lg", market.build_query("weapon.dagger"), RATES, fetch=20)
    assert len(res["rows"]) == 10 and res["total"] == 32 and res["calls"] == {"search": 1, "fetch": 1}
    assert res["stopped"].startswith("NetworkError") and "stopped" not in market.search(
        FakeClient(3), "Lg", market.build_query("weapon.dagger"), RATES)
    assert "中途停止" in market.render({**res, "league": "Lg", "id": "x"})


SKILL_XML = ('<PathOfBuilding2><Build level="31" mainSocketGroup="1"/><Skills activeSkillSet="1"><SkillSet id="1">'
             '<Skill><Gem nameSpec="Bloodstalker"/></Skill><Skill><Gem nameSpec="Shadow Assault"/></Skill>'
             '</SkillSet></Skills></PathOfBuilding2>')
NO_SKILL_XML = '<PathOfBuilding2><Build level="31" mainSocketGroup="1"/><Skills activeSkillSet="1"><SkillSet id="1"/></Skills></PathOfBuilding2>'


def test_pick_main_skill_requires_an_explicit_choice_when_build_has_skills():
    code = pobxml.encode(SKILL_XML)
    with pytest.raises(ValueError, match="main_skill.*Bloodstalker、Shadow Assault"):
        market.pick_main_skill(code, None)                       # 不替调用方猜按哪个技能算
    picked = market.pick_main_skill(code, "Shadow Assault")
    assert pobxml.build_info(pobxml.decode(picked))["main_skill"] == "Shadow Assault"
    bare = pobxml.encode(NO_SKILL_XML)
    with pytest.raises(ValueError, match="没有技能"):             # 没技能宝石:拒绝,不回退默认攻击
        market.pick_main_skill(bare, None)
    with pytest.raises(ValueError, match="没有技能"):             # 给了名字也一样拒绝(zero names regardless of name)
        market.pick_main_skill(bare, "Shadow Assault")


def test_run_checks_main_skill_before_spending_any_trade_call(tmp_path):
    """有技能却没指定 main_skill:在交易站搜索之前报错,且报错要列出候选(blanket None 检查会把列表吞掉)。"""
    build = tmp_path / "b.txt"
    build.write_text(pobxml.encode(SKILL_XML), encoding="utf-8")
    client = FakeClient(2)
    with pytest.raises(ValueError, match="main_skill.*Bloodstalker、Shadow Assault"):
        market.run(client, "Lg", market.build_query("weapon.dagger"), RATES, slot="Weapon 1", build_code_file=build,
                   out_dir=tmp_path / "out", today="2026-12-14")
    assert client.calls == []


def test_run_simulates_against_chosen_main_skill_and_records_it(tmp_path):
    """无校准警告时:load 传入正确主技能,what-if 跑完,结果正确写入。"""
    code = pobxml.encode(SKILL_XML)
    build = tmp_path / "b.txt"
    build.write_text(code, encoding="utf-8")
    loaded = []

    def runner(cmd):
        if cmd[3] == "load":
            loaded.append(pobxml.build_info(pobxml.decode(open(cmd[5], encoding="utf-8").read()))["main_skill"])
            return json.dumps({"ok": True})   # no calibration
        return json.dumps({"ok": True, "before": {"primaryDpsKey": "CombinedDPS", "primaryDps": 100.0, "totalEhp": 500.0},
                           "after": {"primaryDpsKey": "CombinedDPS", "primaryDps": 120.0, "totalEhp": 500.0}})

    rec = market.run(FakeClient(2), "Lg", market.build_query("weapon.dagger"), RATES, slot="Weapon 1",
                     build_code_file=build, main_skill="Shadow Assault", runner=runner, out_dir=tmp_path / "out",
                     today="2026-12-14")
    assert loaded == ["Shadow Assault"]
    assert rec["main_skill"] == "Shadow Assault" and rec["rows"][0]["sim"]["dps_pct"] == 20.0
    assert rec["build"]["sha"] == simulate.build_block(code, None)["sha"]
    assert rec["load_warnings"] == [] and rec["baseline"] == {"dps": 100.0}
    assert any(r.get("frontier") for r in rec["rows"])


def test_run_rejects_simulation_when_engine_calibrates_main_skill(tmp_path):
    """引擎载入时切换了主技能:立即 RuntimeError,不跑任何 what-if,搜索额度已用须如实报告。"""
    code = pobxml.encode(SKILL_XML)
    build = tmp_path / "b.txt"
    build.write_text(code, encoding="utf-8")
    what_if_calls = []

    def runner(cmd):
        if cmd[3] == "load":
            return json.dumps({"ok": True, "fixupWarnings": ["[#2536] Main skill calibrated to group #3 'Dagger Stab'"]})
        what_if_calls.append(cmd)
        return json.dumps({"ok": True, "before": {}, "after": {}})

    client = FakeClient(2)
    with pytest.raises(market.MainSkillCalibrated, match="切换了主技能"):   # 专门一类,不是泛 RuntimeError
        market.run(client, "Lg", market.build_query("weapon.dagger"), RATES, slot="Weapon 1",
                   build_code_file=build, main_skill="Shadow Assault", runner=runner,
                   out_dir=tmp_path / "out", today="2026-12-14")
    assert what_if_calls == []          # 一次 what-if 都没跑
    assert any(c[0] == "search" for c in client.calls)   # 搜索已经发生


def test_run_rejects_slot_without_main_skill_including_skill_less_build(tmp_path):
    """slot/build 路径:没有技能宝石的旧 build 也必须在交易站搜索之前报错,不回退到默认攻击。"""
    build = tmp_path / "b.txt"
    build.write_text(pobxml.encode(NO_SKILL_XML), encoding="utf-8")
    client = FakeClient(1)
    with pytest.raises(ValueError, match="没有技能"):
        market.run(client, "Lg", market.build_query("weapon.dagger"), RATES, slot="Weapon 1",
                   build_code_file=build, out_dir=tmp_path / "out", today="2026-12-14")
    assert client.calls == []   # 没有花交易站额度


def test_render_historical_record_without_main_skill_is_honest():
    """旧存档(如 2026-12-14-001)可能没有 main_skill 字段:渲染不能崩,也不能谎称按某个命名技能算。"""
    rec = {"league": "Lg", "total": 1, "url": "u", "id": "2026-12-14-001",
           "calls": {"search": 1, "fetch": 1}, "slot": "Weapon 1", "objective": "dps_pct",
           "rows": [{"price": "3 chaos", "name": "A", "base": "Engraved Knife", "req_level": 27, "dps": 100,
                     "sim": {"dps_key": "CombinedDPS", "dps_pct": 10.0}}]}
    text = market.render(rec)                      # 缺 main_skill 字段不应 KeyError
    assert "增益按主技能" not in text              # 不谎称按某个命名技能算
    assert "没有记录主技能" in text


def test_run_loads_engine_after_search_and_frontier_shown_without_calibration(tmp_path):
    """引擎 load 在交易站 search 之后、what-if 之前;没有校准警告时前沿正常展示。"""
    code = pobxml.encode(SKILL_XML)
    build = tmp_path / "b.txt"
    build.write_text(code, encoding="utf-8")
    events = []

    class OrderClient(FakeClient):
        def search(self, league, query):
            events.append("search")
            return super().search(league, query)

    def runner(cmd):
        if cmd[3] == "load":
            events.append("load")
            return json.dumps({"ok": True})   # no calibration warning
        events.append("what-if")
        return json.dumps({"ok": True, "before": {"primaryDpsKey": "CombinedDPS", "primaryDps": 100.0, "totalEhp": 500.0},
                           "after": {"primaryDpsKey": "CombinedDPS", "primaryDps": 130.0, "totalEhp": 500.0}})

    client = OrderClient(2)
    rec = market.run(client, "Lg", market.build_query("weapon.dagger"), RATES, slot="Weapon 1",
                     build_code_file=build, main_skill="Shadow Assault", runner=runner,
                     out_dir=tmp_path / "out", today="2026-12-14")
    assert events[0] == "search" and events[1] == "load"   # 交易站搜索先于引擎载入
    assert rec["load_warnings"] == []
    # 无校准警告 → 前沿正常标注
    assert any(r.get("frontier") for r in rec["rows"])


def test_simulate_rows_keeps_hit_and_dot_changes_so_objective_can_be_either(tmp_path):
    """主 DPS 之外,引擎还给命中 DPS(TotalDPS)和持续伤害 DPS(TotalDotDPS)的变化;持续伤害类技能两者方向可以相反。"""
    code = tmp_path / "b.txt"
    code.write_text("CODE", encoding="utf-8")
    outs = iter([{"ok": True},
                 {"ok": True, "before": {"primaryDpsKey": "CombinedDPS", "primaryDps": 26.49},
                  "after": {"primaryDpsKey": "CombinedDPS", "primaryDps": 40.03},
                  "delta": {"TotalDPS": {"before": 94, "after": 145.37, "delta": 51.37, "deltaPct": 54.64},
                            "TotalDotDPS": {"before": 102.34, "after": 64.55, "delta": -37.79, "deltaPct": -36.93}}},
                 {"ok": True, "before": {"primaryDps": 26.49}, "after": {"primaryDps": 30.0},
                  "delta": {"TotalDotDPS": {"before": 102.34, "after": 130.0, "delta": 27.66, "deltaPct": 27.03}}}])
    rows = [{"id": "a", "text": "x", "price_div": 0.1, "price": "2 chaos", "name": "A", "base": "B", "req_level": 1, "dps": 1},
            {"id": "b", "text": "y", "price_div": 0.2, "price": "4 chaos", "name": "C", "base": "B", "req_level": 1, "dps": 1}]
    info = market.simulate_rows(rows, "Weapon 1", code, runner=lambda cmd: json.dumps(next(outs)))
    assert info["baseline"] == {"dps": 26.49, "hit": 94, "dot": 102.34}      # 换装前的绝对值:基线接近 0 时百分比没有意义
    assert rows[0]["sim"]["hit_pct"] == 54.64 and rows[0]["sim"]["dot_pct"] == -36.93
    assert "hit_pct" not in rows[1]["sim"] and rows[1]["sim"]["dot_pct"] == 27.03      # 引擎只列有变化的指标
    market.mark_frontier(rows, "dps_pct")
    assert [r["id"] for r in rows if r["frontier"]] == ["a"]
    market.mark_frontier(rows, "dot_pct")
    assert [r["id"] for r in rows if r["frontier"]] == ["b"]                           # 按毒伤排,前沿换了一件
    text = market.render({"league": "Lg", "total": 2, "rows": rows, "calls": {"search": 1, "fetch": 1}, "url": "u",
                          "id": "x", "slot": "Weapon 1", "objective": "dot_pct", "main_skill": "Shadow Assault",
                          **info})
    assert "命中 +54.6%" in text and "持续伤害 -36.9%" in text and "按 持续伤害 排" in text
    assert "换装前:主 DPS 26.5、命中 94.0、持续伤害 102.3" in text


def test_build_query_price_floor_to_look_at_the_expensive_end():
    # 12-18 用户:先看“特别贵的稀有装”都有哪些词缀 → 按最低价筛,再从这个价往上取最便宜的几件
    q = market.build_query("weapon.dagger", price_min=5, currency="divine")
    assert q["query"]["filters"]["trade_filters"]["filters"] == {"price": {"min": 5, "option": "divine"}}
    q = market.build_query("weapon.dagger", price_min=5, price_max=50, currency="divine")
    assert q["query"]["filters"]["trade_filters"]["filters"] == {"price": {"min": 5, "max": 50, "option": "divine"}}
    with pytest.raises(ValueError):
        market.build_query("weapon.dagger", price_min=5)


def test_build_query_max_and_exact_pin():
    q = market.build_query("accessory.ring", mins={"explicit.stat_1": 15, "es": 100, "explicit.stat_2": 5},
                           maxs={"explicit.stat_1": 15, "es": 120, "explicit.stat_3": 9})["query"]
    stats = {f["id"]: f["value"] for f in q["stats"][0]["filters"]}
    assert stats["explicit.stat_1"] == {"min": 15, "max": 15}      # 上下限相同 = 锁死这条数值
    assert stats["explicit.stat_2"] == {"min": 5}
    assert stats["explicit.stat_3"] == {"max": 9}                  # 只给上限也行
    assert q["filters"]["equipment_filters"]["filters"]["es"] == {"min": 100, "max": 120}


def test_build_query_rejects_unknown_max():
    with pytest.raises(ValueError):
        market.build_query("weapon.dagger", maxs={"damage_per_second": 1})


def test_cli_parses_max(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(market, "from_repo", lambda repo, league="auto": ("Lg", RATES, object()))
    monkeypatch.setattr(market, "run", lambda client, league, query, rates, *a, **kw: seen.update(q=query) or {"rows": [], "total": 0})
    monkeypatch.setattr(market, "render", lambda rec: "")
    market.main(["--category", "jewel", "--min", "explicit.stat_1=12", "--max", "explicit.stat_1=12", "--out", str(tmp_path)])
    f = seen["q"]["query"]["stats"][0]["filters"]
    assert f == [{"id": "explicit.stat_1", "value": {"min": 12.0, "max": 12.0}}]
