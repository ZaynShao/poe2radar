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
