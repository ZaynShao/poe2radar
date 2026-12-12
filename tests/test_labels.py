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


def test_item_values_vwap_from_div_and_ex_pairs():
    v = item_values(HOURS, div_ex=200, min_volume=3)
    assert v[CHAOS]["div"] == pytest.approx(40 / 200)          # Σdiv ÷ Σ件数
    assert v[OMEN]["div"] == pytest.approx(25 / 5)
    assert v[RARE_ONLY_EX]["div"] == pytest.approx(120 / 4 / 200)  # 只有对 Ex 的市场,按锚折算
    assert v[DIV]["div"] == 1.0
    assert EX not in v                                         # 计价单位本身不标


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
