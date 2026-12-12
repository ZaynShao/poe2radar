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
    assert a == {"div_ex": 1213, "source": "ninja", "ninja_div_ex": 1213, "dev": None,
                 "ex_per_chaos": None, "chaos_source": None}
    with pytest.raises(RuntimeError):
        anchor_for("Nowhere", cx_dir=tmp_path / "cx", prices_dir=prices)


from poe2radar.anchor import CH, currency_trend, ex_chaos_vwap


def ch_market(ex, ch):
    return {"market_id": f"{CH}|{EX}", "volume_traded": {EX: ex, CH: ch}}


def test_ex_chaos_vwap_weights_and_skips_thin_hours():
    docs = [{"markets": [ch_market(180, 100)]}, {"markets": [ch_market(20, 10)]}, {"markets": [ch_market(999, 1)]}]
    assert ex_chaos_vwap(docs, window=6, min_ch_volume=5) == pytest.approx(200 / 110)
    assert ex_chaos_vwap([{"markets": []}]) is None


def test_anchor_reports_chaos_from_cx_then_ninja(tmp_path):
    cx, prices = tmp_path / "cx", tmp_path / "prices"
    _write_cx(cx, "testleague", "2026-12-12", "01", {"markets": hour(3000, 100)["markets"] + [ch_market(180, 100)]})
    (prices / "testleague").mkdir(parents=True)
    (prices / "testleague" / "latest.json").write_text(json.dumps({"rates": {"exalted": 30, "chaos": 15}}))
    a = anchor_for("Test League", cx_dir=cx, prices_dir=prices)
    assert a["ex_per_chaos"] == pytest.approx(1.8) and a["chaos_source"] == "cx_vwap6h"
    b = anchor_for("Test League", cx_dir=tmp_path / "nocx", prices_dir=prices)
    assert b["ex_per_chaos"] == pytest.approx(2.0) and b["chaos_source"] == "ninja"   # 30 E/D ÷ 15 C/D


def _h(hour_idx, div_ex, ex_per_ch):
    return {"hour": 1797000000 + hour_idx * 3600,
            "markets": hour(div_ex * 10, 10)["markets"] + [ch_market(ex_per_ch * 10, 10)]}


def test_currency_trend_24h_and_3d():
    docs = [_h(i, 30, 2.0) for i in range(0, 6)]          # 3 天前:1 D = 30 E,1 C = 2 E
    docs += [_h(i, 30, 2.0) for i in range(48, 54)]       # 24 小时前:同上
    docs += [_h(i, 40, 2.0) for i in range(72, 78)]       # 现在:1 D = 40 E(E 相对 D 跌 25%)
    t = currency_trend(docs)
    assert t["24h"]["exalted"] == pytest.approx(30 / 40 - 1)
    assert t["24h"]["chaos"] == pytest.approx(30 / 40 - 1)  # C 值 = 2/40 vs 2/30
    assert t["3d"]["exalted"] == pytest.approx(30 / 40 - 1)


def test_currency_trend_not_enough_data():
    t = currency_trend([_h(i, 30, 2.0) for i in range(0, 6)])
    assert t["24h"] == {"exalted": None, "chaos": None} and t["3d"] == {"exalted": None, "chaos": None}
    assert currency_trend([]) == {}


def test_currency_trend_div_only_gives_none_chaos():
    docs = [{"hour": 1797000000 + i * 3600, "markets": hour(300, 10)["markets"]} for i in range(0, 6)]
    docs += [{"hour": 1797000000 + i * 3600, "markets": hour(300, 10)["markets"]} for i in range(48, 54)]
    docs += [{"hour": 1797000000 + i * 3600, "markets": hour(400, 10)["markets"]} for i in range(72, 78)]
    t = currency_trend(docs)
    assert t["24h"] == {"exalted": pytest.approx(30 / 40 - 1), "chaos": None}
