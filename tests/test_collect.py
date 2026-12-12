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


# 1.0 起 poe.ninja 赛季联赛以 Exalted 计价(core.primary = exalted,rates 是“每 1 Exalted 换多少 X”);
# 传奇接口 rates 为空,要借用通货接口的换算系数。程序一律折回 Divine。
EXCHANGE_EX = {
    "core": {"primary": "exalted", "secondary": "divine", "rates": {"divine": 0.04, "chaos": 0.5}},
    "items": [{"id": "chaos", "name": "Chaos Orb"}, {"id": "divine", "name": "Divine Orb"}],
    "lines": [{"id": "chaos", "primaryValue": 2.0, "volumePrimaryValue": 100},
              {"id": "divine", "primaryValue": 25.0, "volumePrimaryValue": 500}],
}
UNIQUES_EX = {"core": {"primary": "exalted", "secondary": "divine", "rates": {}},
              "lines": [{"detailsId": "x", "name": "X", "baseType": "B", "primaryValue": 50.0, "listingCount": 3}]}


def test_primary_to_divine():
    from poe2radar.collect import primary_to_divine
    assert primary_to_divine(EXCHANGE["core"]) == 1.0
    assert primary_to_divine(EXCHANGE_EX["core"]) == 0.04
    assert primary_to_divine(UNIQUES_EX["core"]) is None
    assert primary_to_divine({"primary": "chaos", "rates": {}}) is None


def test_exchange_rows_converted_from_exalted_primary():
    rows = {r["id"]: r for r in normalize_exchange("Currency", EXCHANGE_EX)}
    assert rows["divine"]["divine"] == 1.0
    assert rows["chaos"]["divine"] == 0.08            # 2 Ex × 0.04
    assert rows["chaos"]["exalted"] == 2.0
    assert rows["chaos"]["volume_divine"] == 4.0      # 100 Ex × 0.04


def test_uniques_borrow_factor_when_rates_empty():
    (row,) = normalize_uniques("UniqueWeapons", UNIQUES_EX, to_div=0.04)
    assert row["divine"] == 2.0 and row["exalted"] == 50.0
    (row,) = normalize_uniques("UniqueWeapons", UNIQUES_EX)   # 换算不了就留空,不能把 Ex 当 Div
    assert row["divine"] is None and row["exalted"] is None


def test_divine_based_rates():
    from poe2radar.collect import divine_based_rates
    assert divine_based_rates(EXCHANGE["core"]) == {"exalted": 500, "chaos": 5}
    assert divine_based_rates(EXCHANGE_EX["core"]) == {"exalted": 25.0, "chaos": 12.5}
