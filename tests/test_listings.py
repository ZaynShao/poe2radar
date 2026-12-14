import json

from poe2radar.listings import account_query, item_row, track

RATES = {"divine": 1.0, "exalted": 1 / 200}
ACCT = "Someone#1234"


def fetched(i, amount=20, mods_as_dicts=True):
    mods = [{"description": "+30% to Fire Resistance"}] if mods_as_dicts else ["+30% to Fire Resistance"]
    return {"id": f"L{i}", "listing": {"indexed": "2026-12-10T00:00:00Z",
                                       "price": {"type": "~price", "amount": amount, "currency": "exalted"},
                                       "account": {"name": ACCT}},
            "item": {"name": "Gale Stride", "typeLine": "Treerunner Shoes", "baseType": "Treerunner Shoes",
                     "rarity": "Rare", "ilvl": 80, "explicitMods": mods}}


class FakeClient:
    def __init__(self, ids):
        self.ids, self.calls = ids, []

    def search(self, league, query):
        self.calls.append(("search", query))
        return {"id": "Q", "total": len(self.ids), "result": list(self.ids)}

    def fetch(self, ids, qid):
        self.calls.append(("fetch", len(ids)))
        return {"result": [fetched(int(i[1:])) for i in ids]}


def test_account_query_shape():
    q = account_query(ACCT)
    assert q["query"]["status"] == {"option": "any"}
    assert q["query"]["filters"]["trade_filters"]["filters"]["account"] == {"input": ACCT}


def test_item_row_strips_account_and_reads_mods():
    r = item_row(fetched(1), RATES)
    assert r["id"] == "L1" and r["price_div"] == 0.1 and r["price"] == "20 Exalted"
    assert r["mods"] == ["+30% to Fire Resistance"]
    assert item_row(fetched(2, mods_as_dicts=False), RATES)["mods"] == ["+30% to Fire Resistance"]
    assert ACCT not in json.dumps(r)


def test_track_marks_gone_and_never_writes_account(tmp_path):
    track(FakeClient(["L1", "L2", "L3"]), "Standard", ACCT, RATES, tmp_path, ts="2026-12-11T02:00:00Z")
    c = FakeClient(["L1", "L3"])
    s = track(c, "Standard", ACCT, RATES, tmp_path, ts="2026-12-11T08:00:00Z")
    assert s == {"items": 2, "gone": ["L2"]}
    latest = json.loads((tmp_path / "standard" / "latest.json").read_text())
    assert [i["id"] for i in latest["items"]] == ["L1", "L3"] and latest["gone_since_last"] == ["L2"]
    for f in (tmp_path / "standard").glob("*.json"):
        assert ACCT not in f.read_text()


def test_track_fetches_in_chunks_of_ten_up_to_forty(tmp_path):
    c = FakeClient([f"L{i}" for i in range(55)])
    track(c, "Standard", ACCT, RATES, tmp_path, ts="2026-12-11T02:00:00Z")
    assert [x[1] for x in c.calls if x[0] == "fetch"] == [10, 10, 10, 10]


# ---------- P2:调价建议与 X6 台账 ----------
from pathlib import Path

from poe2radar.listings import advice, trade_stats, update_ledger, x6_summary

ZH = json.loads((Path(__file__).resolve().parents[1] / "data/ref/zh-Hant.json").read_text(encoding="utf-8"))
MS, RES = "pseudo.pseudo_increased_movement_speed", "pseudo.pseudo_total_elemental_resistance"
LATEST = {"div_ex": 200, "min_list_div": 0.05, "templates": {"boots": {
    "gate": "active", "kind": "rare", "category": "armour.boots", "rarity": "rare", "exclude_corrupted": True,
    "steps": {"base": {"filters": [{"stat": MS, "min": 25}, {"stat": RES, "min": 60}], "qf_div": 0.5, "qp_div": 0.8,
                       "confidence": "A", "evidence_url": "u", "verdict": {"verdict": "值得", "price": "100 Exalted"}}}}}}


def boots_row(price_div, currency="exalted", indexed="2026-12-12T00:00:00Z"):
    return {"id": "L1", "rarity": "Rare", "base_type": "Treerunner Shoes", "ilvl": 80, "corrupted": False,
            "stats": [["explicit.stat_2250533757", 30], ["explicit.stat_4220027924", 33], ["explicit.stat_1671376347", 34]],
            "price_div": price_div, "currency": currency, "indexed": indexed, "price": "x"}


def test_trade_stats_reads_hash_value_and_sign():
    item = {"explicitMods": [{"description": "+33% to [Resistances|Cold Resistance]", "hash": "stat.explicit.stat_4220027924"},
                             {"description": "10% reduced Movement Speed", "hash": "stat.explicit.stat_2250533757"}],
            "implicitMods": [{"description": "+20% to [Resistances|Fire Resistance]", "hash": "stat.implicit.stat_3372524247"}],
            "runeMods": ["old string format is skipped"]}
    assert trade_stats(item) == [["implicit.stat_3372524247", 20.0], ["explicit.stat_4220027924", 33.0],
                                 ["explicit.stat_2250533757", -10.0]]


def test_advice_lower_raise_keep_and_stale():
    now = "2026-12-12T06:00:00Z"
    assert advice(boots_row(0.6), LATEST, ZH, now)["advice"] == "保持"
    hi = advice(boots_row(2.0), LATEST, ZH, now)
    assert hi["advice"] == "降价" and hi["target_div"] == 0.8 and hi["target"] == "160E"
    lo = advice(boots_row(0.2), LATEST, ZH, now)
    assert lo["advice"] == "可涨价" and lo["target_div"] == 0.5 and "Divine 涨了" in lo["reason"]
    stale = advice(boots_row(2.0, indexed="2026-12-08T00:00:00Z"), LATEST, ZH, now)
    assert stale["advice"] == "降价" and stale["target_div"] == 0.5
    stale_mid = advice(boots_row(0.7, indexed="2026-12-08T00:00:00Z"), LATEST, ZH, now)
    assert stale_mid["advice"] == "降价" and stale_mid["target_div"] == 0.5
    other = dict(boots_row(1.0), base_type="Sapphire Ring")
    assert advice(other, LATEST, ZH, now)["advice"] == "不在模板内"


def test_ledger_and_x6_summary():
    led = {}
    items = [{"id": f"L{i}", "price": "50 Exalted", "price_div": 0.5, "advice": {"qf_div": 0.5, "qp_div": 0.8}}
             for i in range(12)]
    items += [{"id": "P1", "price": "160 Exalted", "price_div": 0.8, "advice": {"qf_div": 0.5, "qp_div": 0.8}}]
    update_ledger(led, items, {i["id"] for i in items}, "2026-12-12T00:00:00Z")
    sold = {f"L{i}" for i in range(6)}
    update_ledger(led, [], {i["id"] for i in items} - sold, "2026-12-12T16:00:00Z")      # 16 小时后 6 件消失
    update_ledger(led, [], {i["id"] for i in items} - sold - {"L6", "L7"}, "2026-12-14T00:00:00Z")
    assert led["L0"]["gone"] == "2026-12-12T16:00:00Z" and led["L6"]["gone"] == "2026-12-14T00:00:00Z"
    s = x6_summary(led, "2026-12-15T06:00:00Z")
    assert s["QF"]["n"] == 12 and s["QF"]["24h"] == [6, 12] and s["QF"]["72h"] == [8, 12]
    assert s["QP"]["n"] == 1 and s["judgement"].startswith("通过")
    update_ledger(led, [{"id": "L11", "price": "40 Exalted", "price_div": 0.4}], None, "2026-12-15T07:00:00Z")
    assert led["L11"]["repriced"] and x6_summary(led, "2026-12-15T07:00:00Z")["QF"]["n"] == 11


def test_ledger_skips_gone_when_search_incomplete():
    led = update_ledger({}, [{"id": "A", "price": "1", "price_div": 1}], {"A"}, "2026-12-12T00:00:00Z")
    update_ledger(led, [], None, "2026-12-12T08:00:00Z")
    assert led["A"]["gone"] is None


def test_track_writes_advice_and_ledger(tmp_path):
    track(FakeClient(["L1", "L2"]), "Standard", ACCT, RATES, tmp_path, ts="2026-12-11T02:00:00Z",
          advise=lambda row: {"advice": "保持", "qf_div": 0.1, "qp_div": 0.2})
    latest = json.loads((tmp_path / "standard" / "latest.json").read_text())
    assert latest["items"][0]["advice"]["advice"] == "保持"
    led = json.loads((tmp_path / "standard" / "ledger.json").read_text())
    assert set(led) == {"L1", "L2"} and led["L1"]["qf_div"] == 0.1
    assert ACCT not in (tmp_path / "standard" / "ledger.json").read_text()


def test_advice_keeps_original_unit_when_comfortable():
    latest = dict(LATEST, unit_div={"divine": 1.0, "exalted": 1 / 200, "chaos": 1 / 20})
    now = "2026-12-12T06:00:00Z"
    stale = advice(boots_row(2.0, currency="exalted", indexed="2026-12-08T00:00:00Z"), latest, ZH, now)
    assert stale["target_div"] == 0.5 and stale["target"] == "100E"      # 原标 E,100 个仍舒服 → 沿用 E
    hi = advice(boots_row(2.0, currency="exalted"), latest, ZH, now)
    assert hi["target_div"] == 0.8 and hi["target"] == "16C"             # 160 E 超 100 → 价值规则选 C


def test_trade_stats_two_number_mod_takes_average():
    """“Adds 6 to 15 Physical Damage”:交易站按平均值 10.5 筛(实测:下限 9 的查询返回了这一条),不是取第一个数 6。"""
    item = {"explicitMods": [{"description": "Adds 6 to 15 [Physical|Physical] Damage",
                              "hash": "stat.explicit.stat_1940865751"},
                             {"description": "Grants 2 Life per Enemy Hit", "hash": "stat.explicit.stat_2797971005"}]}
    assert trade_stats(item) == [["explicit.stat_1940865751", 10.5], ["explicit.stat_2797971005", 2.0]]
