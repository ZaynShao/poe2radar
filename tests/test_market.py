import json

import pytest

from poe2radar import market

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
