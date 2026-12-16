import csv
import gzip
import json

import pytest

from poe2radar.anchor import DIV, EX
from poe2radar.labels import build_label_rows, fmt_price, item_values, write_csv

CHAOS = "Metadata/Items/Currency/CurrencyRerollRare"
OMEN = "Metadata/Items/Currency/CurrencyOmenX"
RARE_ONLY_EX = "Metadata/Items/Currency/CurrencyOnlyEx"


def market(a, b, va, vb):
    return {"market_id": f"{a}|{b}", "volume_traded": {a: va, b: vb}}


HOURS = [
    {"markets": [market(EX, DIV, 2000, 10), market(CHAOS, DIV, 100, 20), market(OMEN, DIV, 3, 15),
                 market(RARE_ONLY_EX, EX, 4, 120)]},
    {"markets": [market(EX, DIV, 2000, 10), market(CHAOS, DIV, 100, 20), market(OMEN, DIV, 2, 10)]},
]


def test_fmt_price_ladder():
    assert fmt_price(12.37, 200) == "12.3D"
    assert fmt_price(1.0, 200) == "1D"
    assert fmt_price(0.2, 200) == "40E"
    assert fmt_price(0.03, 200) == "6E"
    assert fmt_price(0.004, 200) == "<1E"


def test_item_values_from_div_and_ex_pairs():
    v = item_values(HOURS, div_ex=200, min_volume=3)
    assert v[CHAOS]["div"] == pytest.approx(40 / 200)          # 每件 0.2 D
    assert v[OMEN]["div"] == pytest.approx(25 / 5)
    assert v[RARE_ONLY_EX]["div"] == pytest.approx(120 / 4 / 200)  # 只有对 Ex 的市场,按锚折算
    assert v[DIV]["div"] == 1.0
    assert EX not in v                                         # 计价单位本身不标


GEM = "Metadata/Items/Gems/SkillGemUncut12"


def test_cheap_item_follows_bulk_market_not_divine_small_packs():
    # 12-16 实例:12 级技能宝石对 Exalted 成交 3504 件(每件 0.88 E),对 Divine 只有 98 件整包(每件 0.112 D ≈ 22 E)。
    # 旧规则只要 Divine 市场够 3 件就只看它,价签高了 22 倍。
    hours = [{"markets": [market(EX, DIV, 2000, 10), market(GEM, EX, 3504, 3084), market(GEM, DIV, 98, 11),
                          market(GEM, CHAOS, 470, 180), market(EX, CHAOS, 650, 100)]}]
    v = item_values(hours, div_ex=200, min_volume=3, ex_per_chaos=6.5)
    assert v[GEM]["div"] == pytest.approx(3084 / 3504 / 200)
    assert v[GEM]["volume"] == 3504 + 98 + 470


def test_item_only_traded_for_chaos_is_priced():
    hours = [{"markets": [market(EX, DIV, 2000, 10), market(EX, CHAOS, 650, 100), market(OMEN, CHAOS, 10, 40)]}]
    v = item_values(hours, div_ex=200, min_volume=3, ex_per_chaos=6.5)
    assert v[OMEN]["div"] == pytest.approx(4 * 6.5 / 200)       # 每件 4 C,按现在的汇率写回 Divine


def test_other_markets_are_converted_at_that_hours_rate():
    # 主力市场是 Exalted(每件 100 E)。Divine 市场那 3 件成交在 1 D = 100 E 的那个小时:折成 100 E,和主力市场一致;
    # 要是按现在的锚(200)折,会变成 200 E,把中位价拉高。
    hours = [{"markets": [market(EX, DIV, 1000, 10), market(OMEN, DIV, 3, 3), market(OMEN, EX, 1, 90)]},
             {"markets": [market(EX, DIV, 2000, 10), market(OMEN, EX, 3, 330)]}]
    v = item_values(hours, div_ex=200, min_volume=3)
    assert v[OMEN]["div"] == pytest.approx(100 / 200)


def test_price_is_the_volume_weighted_middle_not_the_mean():
    # 5 件里 4 件每件 1 E、1 件 21 E:均价 5 E,中间那件是 1 E
    hours = [{"markets": [market(EX, DIV, 2000, 10), market(OMEN, EX, 4, 4)]},
             {"markets": [market(EX, DIV, 2000, 10), market(OMEN, EX, 1, 21)]}]
    v = item_values(hours, div_ex=200, min_volume=3)
    assert v[OMEN]["div"] == pytest.approx(1 / 200)


def test_rows_below_one_exalted_get_no_label():
    values = {OMEN: {"div": 0.004, "volume": 50}, GEM: {"div": 0.03, "volume": 50}, DIV: {"div": 1.0, "volume": 0}}
    by = {r["metadata_path"]: r["price"] for r in build_label_rows(values, div_ex=200)}
    assert by == {GEM: "6E", DIV: "200E"}                      # 不到 1 E 的不写(用户 12-16 决定)


def test_min_volume_filters_thin_markets():
    thin = [{"markets": [market(OMEN, DIV, 1, 5)]}]
    assert OMEN not in item_values(thin, div_ex=200, min_volume=3)


def test_build_rows_and_csv(tmp_path):
    rows = build_label_rows(item_values(HOURS, div_ex=200, min_volume=3), div_ex=200)
    by = {r["metadata_path"]: r for r in rows}
    assert by[CHAOS]["price"] == "40E" and by[OMEN]["price"] == "5D" and by[DIV]["price"] == "200E"
    out = tmp_path / "names.csv"
    write_csv(rows, out)
    got = list(csv.DictReader(out.open(encoding="utf-8")))
    assert {"metadata_path", "price", "price_div", "volume"} <= set(got[0])
    assert [g["metadata_path"] for g in got] == sorted(g["metadata_path"] for g in got)


def test_base_label_rows_use_english_name():
    from poe2radar.labels import base_label_rows
    latest = {"templates": {
        "base-a": {"kind": "base", "gate": "active", "base_type": "Gold Ring", "steps": {"base": {"qf_div": 0.2, "n_dedup": 12}}},
        "base-b": {"kind": "base", "gate": "trial", "base_type": "Prismatic Ring", "steps": {"base": {"qf_div": 3}}},
    }}
    rows = base_label_rows(latest, div_ex=200)
    assert rows == [{"metadata_path": "", "english_name": "Gold Ring", "price": "40E", "price_div": "0.2", "volume": 12}]


def test_star_gear_rows():
    from poe2radar.labels import star_gear_rows
    rows = [{"metadata_path": "", "english_name": "Rusted Cuirass", "price": "3E", "price_div": "0.01", "volume": 5},
            {"metadata_path": "Metadata/X", "price": "170E", "price_div": "1", "volume": 9}]
    latest = {"targets": [{"bases": [{"base": "Rusted Cuirass"}, {"base": "Gold Ring"}]}]}
    out = star_gear_rows(rows, latest)
    by = {r.get("english_name") or r["metadata_path"]: r["price"] for r in out}
    assert by == {"Rusted Cuirass": "★3E", "Gold Ring": "★", "Metadata/X": "170E"}
    assert star_gear_rows(rows, None) == rows


def test_fmt_price_uses_chaos_when_rate_known():
    assert fmt_price(0.2, 200, ex_per_chaos=10) == "4C"      # C = 0.05 D,比 E 值钱
    assert fmt_price(0.2, 200) == "40E"                       # 没有 C 汇率照旧


def test_chaos_orb_own_label_stays_in_exalted():
    from poe2radar.anchor import CH
    assert CH == CHAOS
    unit_div = {"divine": 1.0, "exalted": 1 / 200, "chaos": 1 / 20}
    rows = build_label_rows(item_values(HOURS, div_ex=200, min_volume=3), 200, unit_div)
    by = {r["metadata_path"]: r for r in rows}
    assert by[CHAOS]["price"].endswith("E")


def test_main_auto_league_uses_leagues_json_not_mtime(tmp_path, monkeypatch):
    import os
    from poe2radar import labels
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data/ref").mkdir(parents=True)
    (tmp_path / "data/ref/leagues.json").write_text(
        json.dumps({"result": [{"id": "Conquerors of Wraeclast", "realm": "poe2"}]}), encoding="utf-8")
    (tmp_path / "data/prices/conquerorsofwraeclast").mkdir(parents=True)
    (tmp_path / "data/prices/conquerorsofwraeclast/latest.json").write_text(json.dumps({"rates": {"exalted": 30}}))
    for lg, t in (("conquerorsofwraeclast", 1000), ("earlyaccess", 2000)):
        p = tmp_path / "data/cx" / lg / "2026-12-12" / "01.json.gz"
        p.parent.mkdir(parents=True)
        doc = {"league": lg, "markets": [market(EX, DIV, 3000, 100), market(OMEN, DIV, 5, 10)]}
        p.write_bytes(gzip.compress(json.dumps(doc).encode(), mtime=0))
        os.utime(p, (t, t))
    assert labels.main(["--out", "out"]) == 0
    assert (tmp_path / "out/conquerorsofwraeclast/names.csv").exists()
    assert not (tmp_path / "out/earlyaccess").exists()
