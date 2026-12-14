"""
Tests for poe2radar.sellaxis (RR3 sell-side axis verification instrument).

The instrument reads ONE already-captured market archive (offline, read-only)
and reports its price-asc cheapest sample honestly: it never treats a truncated
cheapest-N slice as a representative price curve. Covers:
- single known base (mixed base → refuse + counts)
- sample_ts (replay) vs ts (live), stdlib datetime, invalid/naive rejected
- item-level / req-level bounds reject rows missing that level
- cheapest-asc exposure, coverage/truncation, selection-bias labelling
- all query-side constraints surfaced (incl. non-axis, with currency)
- missingness of price and axis
- tie-safe binning only for complete cohorts
- real 2026-12-14-001 capture and its 002 replay
"""
import json
import math
from pathlib import Path

import pytest

from poe2radar import sellaxis

REAL_001 = Path("data/research/market/2026-12-14-001.json")
REAL_002 = Path("data/research/market/2026-12-14-002.json")


# ---------------------------------------------------------------------------
# Fixture helpers — ONE archive per build
# ---------------------------------------------------------------------------

def _row(pdps=100.0, price_div=0.1, base="Engraved Knife",
         ilvl=31, req_level=27, name=None, dps=120.0, edps=0.0):
    return {
        "base": base, "ilvl": ilvl, "req_level": req_level,
        "price_div": price_div, "price": f"{price_div} div",
        "name": name or f"item_{pdps}_{price_div}",
        "pdps": pdps, "dps": dps, "edps": edps,
    }


def _archive(rows, league="Conquerors of Wraeclast", ts="2026-12-14T10:05:19Z",
             archive_id="t-001", total=None, sort_price_asc=True,
             price_max=None, price_option="chaos", equip=None, req_lvl_max=None,
             sample_ts=None, extra=None):
    filters = {"type_filters": {"filters": {"category": {"option": "weapon.dagger"}}}}
    if price_max is not None:
        filters["trade_filters"] = {"filters": {"price": {"max": price_max, "option": price_option}}}
    if equip:
        filters["equipment_filters"] = {"filters": dict(equip)}
    if req_lvl_max is not None:
        filters["req_filters"] = {"filters": {"lvl": {"max": req_lvl_max}}}
    query = {"query": {"filters": filters}}
    if sort_price_asc:
        query["sort"] = {"price": "asc"}
    arc = {
        "id": archive_id, "ts": ts, "kind": "market", "league": league,
        "note": "", "query": query,
        "total": len(rows) if total is None else total,
        "rows": rows,
    }
    if sample_ts is not None:
        arc["sample_ts"] = sample_ts
        arc["sample_record"] = "2026-12-14-001"
    if extra:
        arc.update(extra)
    return arc


def _write(arc, tmp_path):
    p = tmp_path / f"{arc['id']}.json"
    p.write_text(json.dumps(arc), encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# load_archive
# ---------------------------------------------------------------------------

def test_load_archive_rejects_wrong_kind(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps({"kind": "pricing", "ts": "x", "league": "X", "rows": []}))
    with pytest.raises(ValueError, match="kind="):
        sellaxis.load_archive(p)


def test_load_archive_rejects_missing_fields(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps({"kind": "market", "league": "X"}))
    with pytest.raises(ValueError, match="缺少必要字段"):
        sellaxis.load_archive(p)


def test_load_archive_raises_on_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        sellaxis.load_archive(tmp_path / "nope.json")


# ---------------------------------------------------------------------------
# date parsing — stdlib datetime, tz-aware, reject invalid/naive
# ---------------------------------------------------------------------------

def test_parse_iso_z_suffix_is_utc():
    dt = sellaxis.parse_iso("2026-12-14T10:05:19Z")
    assert dt.tzinfo is not None
    assert dt.utcoffset().total_seconds() == 0


def test_parse_iso_microsecond_offset_form():
    dt = sellaxis.parse_iso("2026-12-14T12:57:59.502892+00:00")
    assert dt.tzinfo is not None


def test_parse_iso_rejects_garbage():
    with pytest.raises(ValueError):
        sellaxis.parse_iso("not-a-date")


def test_parse_iso_rejects_naive():
    with pytest.raises(ValueError):
        sellaxis.parse_iso("2026-12-14T10:05:19")


def test_sample_time_uses_ts_when_live():
    st = sellaxis.sample_time(_archive([_row()]))
    assert st["is_replay"] is False
    assert st["market_iso"].startswith("2026-12-14T10:05:19")


def test_sample_time_uses_sample_ts_when_replay():
    arc = _archive([_row()], ts="2026-12-14T12:57:59.502892+00:00",
                   sample_ts="2026-12-14T10:05:19Z")
    st = sellaxis.sample_time(arc)
    assert st["is_replay"] is True
    # effective market time is the ORIGINAL sample, not the replay generation time
    assert st["market_iso"].startswith("2026-12-14T10:05:19")
    assert st["generated_iso"].startswith("2026-12-14T12:57:59")


def test_analyze_refuses_invalid_sample_date(tmp_path):
    arc = _archive([_row() for _ in range(3)], ts="garbage")
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert result["refused"]
    assert any("时间" in r or "日期" in r for r in result["refused_reasons"])


# ---------------------------------------------------------------------------
# single known base — mixed base refused by default
# ---------------------------------------------------------------------------

def test_mixed_base_refused_with_counts(tmp_path):
    rows = [_row(base="Engraved Knife")] * 6 + [_row(base="Skinning Knife")] * 2
    p = _write(_archive(rows), tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert result["refused"]
    reason = " ".join(result["refused_reasons"])
    assert "底材" in reason or "base" in reason.lower()
    # per-base counts must be shown
    assert result.get("base_counts", {}).get("Engraved Knife") == 6
    assert result.get("base_counts", {}).get("Skinning Knife") == 2


def test_base_filter_yields_single_base(tmp_path):
    rows = [_row(base="Engraved Knife")] * 6 + [_row(base="Skinning Knife")] * 2
    p = _write(_archive(rows), tmp_path)
    result = sellaxis.analyze(p, "pdps", base_filter="Engraved Knife")
    assert not result["refused"]
    assert result["cohort"]["base"] == "Engraved Knife"
    assert result["cohort"]["n"] == 6


def test_unknown_empty_base_refused(tmp_path):
    rows = [_row(base="")] * 4
    p = _write(_archive(rows), tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert result["refused"]


# ---------------------------------------------------------------------------
# item-level / req-level bounds — reject rows missing that level
# ---------------------------------------------------------------------------

def test_ilvl_bounds_filter_rows(tmp_path):
    rows = ([_row(ilvl=20) for _ in range(4)] + [_row(ilvl=40) for _ in range(4)])
    p = _write(_archive(rows), tmp_path)
    result = sellaxis.analyze(p, "pdps", ilvl_min=30)
    assert not result["refused"]
    assert result["cohort"]["n"] == 4
    assert result["cohort"]["ilvl_min"] >= 30


def test_ilvl_bound_rejects_missing_level(tmp_path):
    rows = [_row(ilvl=35) for _ in range(4)] + [_row(ilvl=None) for _ in range(3)]
    p = _write(_archive(rows), tmp_path)
    # bounded cohort: the 3 rows missing ilvl must be rejected, not silently kept
    result = sellaxis.analyze(p, "pdps", ilvl_min=30, ilvl_max=40)
    assert not result["refused"]
    assert result["cohort"]["n"] == 4


def test_req_level_bound_rejects_missing_level(tmp_path):
    rows = [_row(req_level=27) for _ in range(4)] + [_row(req_level=None) for _ in range(3)]
    p = _write(_archive(rows), tmp_path)
    result = sellaxis.analyze(p, "pdps", req_level_max=30)
    assert not result["refused"]
    assert result["cohort"]["n"] == 4


def test_unbounded_keeps_rows_missing_level(tmp_path):
    rows = [_row(ilvl=35) for _ in range(4)] + [_row(ilvl=None) for _ in range(3)]
    p = _write(_archive(rows), tmp_path)
    result = sellaxis.analyze(p, "pdps")  # no ilvl bound → keep all
    assert not result["refused"]
    assert result["cohort"]["n"] == 7


# ---------------------------------------------------------------------------
# raw number validation — positive finite only
# ---------------------------------------------------------------------------

def test_nonpositive_or_nonfinite_price_counts_as_missing(tmp_path):
    rows = [_row(price_div=0.1) for _ in range(3)]
    rows.append(_row(price_div=0.0))     # non-positive
    rows.append(_row(price_div=-1.0))    # negative
    p = _write(_archive(rows), tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert not result["refused"]
    assert result["missingness"]["price_missing"] == 2
    # the 3 valid-priced rows are the only ones in the cheapest exposure
    assert len(result["cheapest"]) == 3


def test_nonfinite_axis_counts_as_missing(tmp_path):
    rows = [_row(pdps=float(i * 10)) for i in range(1, 4)]
    bad = _row(pdps=100.0)
    bad["pdps"] = float("inf")
    rows.append(bad)
    p = _write(_archive(rows), tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert result["missingness"]["axis_missing"] == 1


# ---------------------------------------------------------------------------
# query-side constraints — all of them, incl. non-axis, with currency
# ---------------------------------------------------------------------------

def test_constraints_surface_price_cap_with_currency(tmp_path):
    p = _write(_archive([_row() for _ in range(3)], price_max=5.0, price_option="chaos"), tmp_path)
    result = sellaxis.analyze(p, "pdps")
    text = " ".join(result["constraints"])
    assert "5" in text and "chaos" in text


def test_constraints_surface_non_axis_limit(tmp_path):
    # axis is pdps, but the cohort is constrained by a total dps floor
    arc = _archive([_row() for _ in range(3)], equip={"dps": {"min": 110.0}})
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    text = " ".join(result["constraints"])
    assert "dps" in text and "110" in text
    # and we flag that the chosen axis is only indirectly constrained
    assert result["axis_directly_filtered"] is False


def test_constraints_sanitize_nested_values(tmp_path):
    arc = _archive([_row() for _ in range(3)])
    # inject a hostile nested blob under a filter group
    arc["query"]["query"]["filters"]["stat_filters"] = {
        "filters": {"weird": {"min": {"nested": "x"}, "note": ["list"]}}
    }
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")  # must not raise
    assert not result["refused"]


# ---------------------------------------------------------------------------
# cheapest exposure, coverage, truncation, selection bias
# ---------------------------------------------------------------------------

def test_total_only_reported_when_recorded(tmp_path):
    arc = _archive([_row() for _ in range(3)])
    del arc["total"]
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert result["coverage"]["total"] is None


def test_truncated_sample_is_not_representative_and_has_no_buckets(tmp_path):
    rows = [_row(pdps=float(i * 10), price_div=0.01 * i) for i in range(1, 13)]
    arc = _archive(rows, total=41)  # 12 fetched of 41 → truncated
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert not result["refused"]
    assert result["coverage"]["truncated"] is True
    assert result["representative"] is False
    assert result["buckets"] == []
    # selection-bias note present
    assert any("最便宜" in n or "选择偏差" in n or "非代表" in n for n in result["notes"])


def test_cheapest_sorted_ascending(tmp_path):
    rows = [_row(pdps=50.0, price_div=0.3), _row(pdps=60.0, price_div=0.1),
            _row(pdps=70.0, price_div=0.2)]
    arc = _archive(rows, total=41)
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    prices = [c["price_div"] for c in result["cheapest"]]
    assert prices == sorted(prices)
    assert prices[0] == 0.1


# ---------------------------------------------------------------------------
# missingness
# ---------------------------------------------------------------------------

def test_missingness_reports_price_and_axis(tmp_path):
    rows = [_row(pdps=100.0) for _ in range(3)]
    miss_axis = _row(pdps=100.0)
    miss_axis["pdps"] = None
    rows.append(miss_axis)
    p = _write(_archive(rows), tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert result["missingness"]["n"] == 4
    assert result["missingness"]["axis_missing"] == 1
    assert result["missingness"]["price_missing"] == 0


# ---------------------------------------------------------------------------
# binning — only for complete cohorts, tie-safe
# ---------------------------------------------------------------------------

def test_complete_cohort_produces_buckets(tmp_path):
    rows = [_row(pdps=float(i), price_div=0.01 * i) for i in range(1, 21)]
    arc = _archive(rows, total=20)  # fetched == total → complete
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps", n_buckets=4)
    assert not result["refused"]
    assert result["representative"] is True
    assert len(result["buckets"]) == 4
    assert sum(b["n"] for b in result["buckets"]) == 20


def test_buckets_never_split_equal_axis_values(tmp_path):
    # Heavy ties at pdps=100 straddling a natural quartile boundary.
    rows = ([_row(pdps=100.0, price_div=0.01 * i) for i in range(1, 13)] +
            [_row(pdps=200.0, price_div=0.5)] * 4 +
            [_row(pdps=300.0, price_div=0.9)] * 4)
    arc = _archive(rows, total=len(rows))
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps", n_buckets=4)
    assert result["representative"] is True
    # no axis value may appear in more than one bucket
    seen = {}
    for b in result["buckets"]:
        for v in (b["axis_min"], b["axis_max"]):
            seen.setdefault(v, set()).add(b["label"])
    for v, labels in seen.items():
        assert len(labels) == 1, f"axis value {v} split across bins {labels}"
    # specifically the pdps=100 tie-run is entirely within one bucket
    owning = [b for b in result["buckets"] if b["axis_min"] <= 100.0 <= b["axis_max"]]
    assert all(b["axis_min"] == b["axis_max"] == 100.0 for b in owning if b["n"] == 12) or \
        any(b["n"] >= 12 for b in owning)


# ---------------------------------------------------------------------------
# render — honest labelling, no sale/cutoff language
# ---------------------------------------------------------------------------

def test_render_refused_shows_reason_and_counts(tmp_path):
    rows = [_row(base="Engraved Knife")] * 3 + [_row(base="Skinning Knife")] * 2
    p = _write(_archive(rows), tmp_path)
    result = sellaxis.analyze(p, "pdps")
    report = sellaxis.render_report(result)
    assert "拒绝" in report
    assert "Engraved Knife" in report and "Skinning Knife" in report


def test_render_truncated_label_unambiguous_no_curve(tmp_path):
    rows = [_row(pdps=float(i * 10), price_div=0.01 * i) for i in range(1, 13)]
    arc = _archive(rows, total=41)
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    report = sellaxis.render_report(result)
    assert "非代表" in report or "最便宜" in report
    # must NOT present a quartile price curve
    assert "Q1" not in report and "Q4" not in report


def test_render_has_no_sale_or_cutoff_language(tmp_path):
    rows = [_row(pdps=float(i), price_div=0.01 * i) for i in range(1, 21)]
    arc = _archive(rows, total=20)
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    report = sellaxis.render_report(result)
    for phrase in ["建议售价", "应该卖", "建议卖", "sale estimate", "cutoff", "截断点建议"]:
        assert phrase not in report


# ---------------------------------------------------------------------------
# RR3 blockers — coverage must be KNOWN-complete before bins; otherwise
# unknown/inconsistent → descriptions only, joint axis+price gate, provenance
# ---------------------------------------------------------------------------

def test_missing_total_is_unknown_not_representative_no_bins(tmp_path):
    # 20 rows, plenty of joint axis+price pairs, but total is absent → coverage
    # is UNKNOWN, not complete. Must not fabricate a representative curve.
    rows = [_row(pdps=float(i), price_div=0.01 * i) for i in range(1, 21)]
    arc = _archive(rows)
    del arc["total"]
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert not result["refused"]
    assert result["coverage"]["total"] is None
    assert result["coverage"]["status"] == "unknown"
    assert result["representative"] is False
    assert result["buckets"] == []
    assert any("未知" in n or "不一致" in n for n in result["notes"])


def test_fetched_exceeds_total_is_unknown(tmp_path):
    # inconsistent: more rows fetched than the site claims to match
    rows = [_row(pdps=float(i), price_div=0.01 * i) for i in range(1, 11)]
    arc = _archive(rows, total=5)
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert result["coverage"]["status"] == "unknown"
    assert result["representative"] is False
    assert result["buckets"] == []


def test_non_integer_total_is_unknown(tmp_path):
    rows = [_row(pdps=float(i), price_div=0.01 * i) for i in range(1, 21)]
    arc = _archive(rows, total=20.5)
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert result["coverage"]["total"] is None
    assert result["coverage"]["status"] == "unknown"
    assert result["buckets"] == []


def test_stopped_flag_forces_unknown_even_if_counts_match(tmp_path):
    # fetched == total, but the fetch stopped mid-way → cannot be called complete
    rows = [_row(pdps=float(i), price_div=0.01 * i) for i in range(1, 21)]
    arc = _archive(rows, total=20, extra={"stopped": "NetworkError: boom"})
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert result["coverage"]["status"] == "unknown"
    assert result["representative"] is False
    assert result["buckets"] == []
    assert any("停止" in n for n in result["notes"])


def test_sparse_joint_complete_cohort_no_bins_no_empty_header(tmp_path):
    # complete coverage, 10 rows, but only 5 have BOTH a valid axis AND price →
    # fewer than MIN_BUCKET_N joint pairs → no bins, and NO empty bucket header.
    rows = [_row(pdps=float(i * 10), price_div=0.01 * i) for i in range(1, 6)]
    for i in range(5):
        r = _row(pdps=100.0, price_div=0.1)
        r["pdps"] = None  # axis missing → not a joint pair
        rows.append(r)
    arc = _archive(rows, total=10)
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert not result["refused"]
    assert result["coverage"]["status"] == "complete"
    assert result["representative"] is True
    assert result["missingness"]["joint_valid"] == 5
    assert result["buckets"] == []
    report = sellaxis.render_report(result)
    assert "价格min" not in report          # no empty bucket table header
    assert "轴+价格配对" in report            # joint count surfaced


def test_sparse_joint_count_reported_even_truncated(tmp_path):
    rows = [_row(pdps=float(i * 10), price_div=0.01 * i) for i in range(1, 13)]
    arc = _archive(rows, total=41)
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert result["missingness"]["joint_valid"] == 12


def test_no_cheapest_claim_without_price_asc_sort(tmp_path):
    # truncated, but the sort is NOT price:asc → we cannot claim these are the
    # market's cheapest; only a local price-ordered description of the sample.
    rows = [_row(pdps=float(i * 10), price_div=0.01 * i) for i in range(1, 13)]
    arc = _archive(rows, total=41, sort_price_asc=False)
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert result["coverage"]["price_asc"] is False
    report = sellaxis.render_report(result)
    assert "最便宜样本" not in report      # no positive cheapest claim
    assert "非站内最便宜" in report          # explicitly disclaims it


def test_cheapest_claim_allowed_with_price_asc(tmp_path):
    rows = [_row(pdps=float(i * 10), price_div=0.01 * i) for i in range(1, 13)]
    arc = _archive(rows, total=41, sort_price_asc=True)
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert result["coverage"]["price_asc"] is True
    report = sellaxis.render_report(result)
    assert "最便宜" in report


def test_provenance_returned_and_rendered(tmp_path):
    rows = [_row() for _ in range(3)]
    arc = _archive(rows, archive_id="t-xyz", league="Standard")
    arc["query"]["query"]["status"] = {"option": "online"}
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert result["archive_id"] == "t-xyz"
    assert result["league"] == "Standard"
    ctext = " ".join(result["constraints"])
    assert "online" in ctext            # status surfaced
    report = sellaxis.render_report(result)
    assert "t-xyz" in report and "Standard" in report
    assert "2026-12-14T10:05:19" in report  # market timestamp rendered


def test_name_and_type_surfaced_in_constraints(tmp_path):
    arc = _archive([_row() for _ in range(3)])
    arc["query"]["query"]["name"] = "Foobar"
    arc["query"]["query"]["type"] = "Engraved Knife"
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    ctext = " ".join(result["constraints"])
    assert "Foobar" in ctext and "Engraved Knife" in ctext
    # pre-existing filter (category) is still retained
    assert "weapon.dagger" in ctext


def test_sample_record_in_replay_provenance(tmp_path):
    arc = _archive([_row() for _ in range(3)], ts="2026-12-14T12:57:59.502892+00:00",
                   sample_ts="2026-12-14T10:05:19Z")
    p = _write(arc, tmp_path)
    result = sellaxis.analyze(p, "pdps")
    assert result["sample"]["is_replay"] is True
    assert result["sample"]["sample_record"] == "2026-12-14-001"
    report = sellaxis.render_report(result)
    assert "2026-12-14-001" in report


# ---------------------------------------------------------------------------
# real captured fixtures — 001 live + 002 replay
# ---------------------------------------------------------------------------

def test_real_001_default_refuses_mixed_base():
    if not REAL_001.exists():
        pytest.skip("real 001 fixture not present")
    result = sellaxis.analyze(REAL_001, "pdps")
    # 001's 10 cheapest are 9 Engraved Knife + 1 Skinning Knife → mixed → refuse
    assert result["refused"]
    assert result["base_counts"].get("Engraved Knife")
    assert result["base_counts"].get("Skinning Knife")


def test_real_001_base_filtered_exposes_selection_bias():
    if not REAL_001.exists():
        pytest.skip("real 001 fixture not present")
    result = sellaxis.analyze(REAL_001, "pdps", base_filter="Engraved Knife")
    assert not result["refused"]
    assert result["coverage"]["total"] == 41
    assert result["coverage"]["truncated"] is True
    assert result["representative"] is False
    assert result["buckets"] == []
    # the non-axis dps>=110 constraint and the chaos price cap are surfaced
    ctext = " ".join(result["constraints"])
    assert "dps" in ctext and "110" in ctext
    assert "chaos" in ctext
    assert result["axis_directly_filtered"] is False


def test_real_002_is_replay_with_original_sample_time():
    if not REAL_002.exists():
        pytest.skip("real 002 fixture not present")
    result = sellaxis.analyze(REAL_002, "pdps", base_filter="Engraved Knife")
    assert not result["refused"]
    assert result["sample"]["is_replay"] is True
    assert result["sample"]["market_iso"].startswith("2026-12-14T10:05:19")
    # generation time is later than the market sample it replays
    assert result["sample"]["generated_iso"] > result["sample"]["market_iso"]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def test_cli_help(capsys):
    with pytest.raises(SystemExit) as exc:
        sellaxis.main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "--axis" in out and "--archive" in out


def test_cli_single_archive_runs(tmp_path):
    rows = [_row(pdps=float(i * 10)) for i in range(1, 6)]
    p = _write(_archive(rows, total=5), tmp_path)
    rc = sellaxis.main(["--archive", str(p), "--axis", "pdps"])
    assert rc == 0


def test_cli_json_output(tmp_path, capsys):
    rows = [_row(pdps=float(i * 10)) for i in range(1, 6)]
    p = _write(_archive(rows, total=5), tmp_path)
    rc = sellaxis.main(["--archive", str(p), "--axis", "pdps", "--json"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert "coverage" in data and "cheapest" in data


def test_cli_refuses_invalid_buckets(tmp_path, capsys):
    rows = [_row(pdps=float(i * 10)) for i in range(1, 6)]
    p = _write(_archive(rows, total=5), tmp_path)
    rc = sellaxis.main(["--archive", str(p), "--axis", "pdps", "--buckets", "1"])
    assert rc == 2
