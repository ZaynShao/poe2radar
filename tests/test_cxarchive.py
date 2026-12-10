import gzip
import json

from poe2radar.cxarchive import HOUR, hours_to_fetch, is_trade_league, run, slug, split_by_league


def test_is_trade_league():
    assert is_trade_league("Conquerors of Wraeclast")
    for name in ["Standard", "Hardcore", "HC Conquerors of Wraeclast", "Hardcore Conquerors of Wraeclast",
                 "SSF Conquerors of Wraeclast", "Worlds End Dance Hall suikunlea (PL87432)"]:
        assert not is_trade_league(name), name


def test_slug():
    assert slug("Conquerors of Wraeclast") == "conquerorsofwraeclast"


def _market(league, mid, vol=5):
    a, b = mid.split("|")
    return {"league": league, "market_id": mid, "market_pair": [a, b],
            "volume_traded": {a: vol, b: vol * 2}, "lowest_stock": {a: 1, b: 2},
            "highest_stock": {a: 3, b: 4}, "lowest_ratio": {a: 1, b: 2}, "highest_ratio": {a: 1, b: 3}}


SNAP = {"next_change_id": 7 * HOUR, "markets": [
    _market("Standard", "x|y"),
    _market("Conquerors of Wraeclast", "div|ex"),
    _market("Conquerors of Wraeclast", "chaos|div"),
    _market("HC Conquerors of Wraeclast", "div|ex"),
]}


def test_split_by_league_keeps_trade_leagues_and_drops_pair():
    out = split_by_league(SNAP)
    assert list(out) == ["Conquerors of Wraeclast"]
    rows = out["Conquerors of Wraeclast"]
    assert [r["market_id"] for r in rows] == ["chaos|div", "div|ex"]  # 按 market_id 排序
    assert "market_pair" not in rows[0] and "league" not in rows[0]


def test_split_by_league_explicit_list():
    assert list(split_by_league(SNAP, ["Standard"])) == ["Standard"]


def test_hours_to_fetch_first_run_goes_back_max_hours():
    now = 10 * HOUR + 1234                      # 当前小时(10)取不到,最近完整小时是 9
    assert hours_to_fetch(None, now, 3) == [7 * HOUR, 8 * HOUR, 9 * HOUR]


def test_hours_to_fetch_resumes_after_cursor():
    now = 10 * HOUR + 5
    assert hours_to_fetch(8 * HOUR, now, 48) == [9 * HOUR]
    assert hours_to_fetch(9 * HOUR, now, 48) == []


def _runner(snaps):
    calls = []

    def get(hour):
        calls.append(hour)
        return snaps.get(hour)
    return get, calls


def test_run_writes_gzip_per_league_and_cursor(tmp_path):
    now = 10 * HOUR + 60
    get, calls = _runner({9 * HOUR: SNAP})
    s = run(tmp_path, now, 1, get=get, sleep=lambda x: None)
    assert calls == [9 * HOUR]
    p = tmp_path / "conquerorsofwraeclast" / "1970-01-01" / "09.json.gz"
    doc = json.loads(gzip.decompress(p.read_bytes()))
    assert doc["league"] == "Conquerors of Wraeclast" and doc["hour"] == 9 * HOUR
    assert doc["hour_utc"] == "1970-01-01T09:00Z" and len(doc["markets"]) == 2
    assert json.loads((tmp_path / "_cursor.json").read_text()) == {"hour": 9 * HOUR}
    assert s["fetched"] == 1 and s["leagues"] == ["Conquerors of Wraeclast"]


def test_run_is_byte_deterministic(tmp_path):
    now = 10 * HOUR + 60
    for d in ("a", "b"):
        get, _ = _runner({9 * HOUR: SNAP})
        run(tmp_path / d, now, 1, get=get, sleep=lambda x: None)
    rel = "conquerorsofwraeclast/1970-01-01/09.json.gz"
    assert (tmp_path / "a" / rel).read_bytes() == (tmp_path / "b" / rel).read_bytes()


def test_run_advances_cursor_even_without_trade_league(tmp_path):
    now = 10 * HOUR + 60
    get, _ = _runner({9 * HOUR: {"next_change_id": 0, "markets": [_market("Standard", "x|y")]}})
    s = run(tmp_path, now, 1, get=get, sleep=lambda x: None)
    assert s["files"] == 0
    assert json.loads((tmp_path / "_cursor.json").read_text()) == {"hour": 9 * HOUR}


def test_run_stops_at_recent_404_without_advancing(tmp_path):
    now = 10 * HOUR + 60
    (tmp_path / "_cursor.json").write_text(json.dumps({"hour": 8 * HOUR}))
    get, _ = _runner({})                        # 9 点这一小时还没生成
    s = run(tmp_path, now, 48, get=get, sleep=lambda x: None)
    assert s["missing"] == 1
    assert json.loads((tmp_path / "_cursor.json").read_text()) == {"hour": 8 * HOUR}


def test_run_skips_old_404_and_continues(tmp_path):
    now = 10 * HOUR + 60
    get, calls = _runner({8 * HOUR: SNAP, 9 * HOUR: SNAP})   # 7 点那一小时已被删除
    s = run(tmp_path, now, 3, get=get, sleep=lambda x: None)
    assert calls == [7 * HOUR, 8 * HOUR, 9 * HOUR]
    assert s["missing"] == 1 and s["fetched"] == 2
    assert json.loads((tmp_path / "_cursor.json").read_text()) == {"hour": 9 * HOUR}
