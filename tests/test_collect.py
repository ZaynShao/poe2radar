from poe2radar.collect import normalize_exchange, normalize_uniques, pick_league

EXCHANGE = {
    "core": {"primary": "divine", "secondary": "chaos", "rates": {"exalted": 500, "chaos": 5}},
    "items": [{"id": "alch", "name": "Orb of Alchemy", "category": "Currency"},
              {"id": "divine", "name": "Divine Orb", "category": "Currency"}],
    "lines": [{"id": "alch", "primaryValue": 0.004, "volumePrimaryValue": 8.2,
               "sparkline": {"totalChange": -12.5, "data": []}},
              {"id": "divine", "primaryValue": 1, "volumePrimaryValue": 6000,
               "sparkline": {"totalChange": 0, "data": []}}],
}

UNIQUES = {
    "core": {"primary": "divine", "rates": {"exalted": 500}},
    "lines": [{"detailsId": "redbeak-shortsword", "name": "Redbeak", "baseType": "Shortsword",
               "primaryValue": 0.5, "listingCount": 12, "sparkLine": {"totalChange": 3.0}}],
}


def test_exchange_rows_in_divine_and_exalted():
    rows = normalize_exchange("Currency", EXCHANGE)
    alch = next(r for r in rows if r["id"] == "alch")
    assert alch["name"] == "Orb of Alchemy"
    assert alch["divine"] == 0.004
    assert alch["exalted"] == 2.0
    assert alch["volume_divine"] == 8.2
    assert alch["change_7d"] == -12.5
    assert alch["source"] == "ninja-exchange"
    assert alch["category"] == "Currency"


def test_unique_rows_keep_listing_count_and_base():
    (row,) = normalize_uniques("UniqueWeapons", UNIQUES)
    assert row["name"] == "Redbeak"
    assert row["base_type"] == "Shortsword"
    assert row["listings"] == 12
    assert row["exalted"] == 250.0
    assert row["source"] == "ninja-unique"


def test_missing_sparkline_is_none_not_crash():
    resp = {"core": {"rates": {"exalted": 500}}, "items": [{"id": "x", "name": "X"}],
            "lines": [{"id": "x", "primaryValue": 1}]}
    (row,) = normalize_exchange("Currency", resp)
    assert row["change_7d"] is None and row["volume_divine"] is None


def test_empty_response_gives_no_rows():
    assert normalize_uniques("UniqueArmours", {"core": {}, "lines": []}) == []


def test_pick_league_prefers_current_softcore_challenge():
    index = {"economyLeagues": [
        {"name": "Standard", "hardcore": False},
        {"name": "Hardcore", "hardcore": True},
        {"name": "Conquerors of Wraeclast", "hardcore": False},
        {"name": "HC Conquerors of Wraeclast", "hardcore": True}]}
    assert pick_league(index) == "Conquerors of Wraeclast"


def test_pick_league_falls_back_to_standard():
    index = {"economyLeagues": [{"name": "Standard", "hardcore": False},
                                {"name": "Hardcore", "hardcore": True}]}
    assert pick_league(index) == "Standard"
