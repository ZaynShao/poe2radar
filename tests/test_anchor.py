import gzip
import json

import pytest

from poe2radar.anchor import DIV, EX, anchor_for, div_ex_vwap


def hour(ex, div, extra=()):
    markets = [{"market_id": f"{EX}|{DIV}", "volume_traded": {EX: ex, DIV: div}}]
    markets += list(extra)
    return {"markets": markets}


def test_vwap_sums_volumes_over_window():
    docs = [hour(1000, 10), hour(3000, 20), hour(999999, 1)]   # 最后一小时 Divine 量太小,不计
    assert div_ex_vwap(docs, window=6, min_div_volume=5) == pytest.approx(4000 / 30)
    assert div_ex_vwap(docs[:1], window=6) == pytest.approx(100)


def test_vwap_uses_only_last_window_hours_and_handles_reversed_pair():
    rev = {"markets": [{"market_id": f"{DIV}|{EX}", "volume_traded": {EX: 600, DIV: 10}}]}
    docs = [hour(100, 10)] * 3 + [rev]
    assert div_ex_vwap(docs, window=1) == pytest.approx(60)
    assert div_ex_vwap([{"markets": []}], window=6) is None


def _write_cx(base, league_slug, day, hh, doc):
    p = base / league_slug / day / f"{hh}.json.gz"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(gzip.compress(json.dumps(doc).encode(), mtime=0))


def test_anchor_prefers_cx_and_reports_deviation(tmp_path):
    cx, prices = tmp_path / "cx", tmp_path / "prices"
    _write_cx(cx, "testleague", "2026-12-12", "01", hour(1100, 10))
    _write_cx(cx, "testleague", "2026-12-12", "02", hour(1100, 10))
    (prices / "testleague").mkdir(parents=True)
    (prices / "testleague" / "latest.json").write_text(json.dumps({"rates": {"exalted": 100}}))
    a = anchor_for("Test League", cx_dir=cx, prices_dir=prices)
    assert a["source"] == "cx_vwap6h" and a["div_ex"] == pytest.approx(110)
    assert a["ninja_div_ex"] == 100 and a["dev"] == pytest.approx(0.10)


def test_anchor_falls_back_to_ninja_then_fails(tmp_path):
    prices = tmp_path / "prices"
    (prices / "standard").mkdir(parents=True)
    (prices / "standard" / "latest.json").write_text(json.dumps({"rates": {"exalted": 1213}}))
    a = anchor_for("Standard", cx_dir=tmp_path / "cx", prices_dir=prices)
    assert a == {"div_ex": 1213, "source": "ninja", "ninja_div_ex": 1213, "dev": None}
    with pytest.raises(RuntimeError):
        anchor_for("Nowhere", cx_dir=tmp_path / "cx", prices_dir=prices)
