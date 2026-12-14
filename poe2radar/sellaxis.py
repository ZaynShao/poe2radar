"""
Sell-side axis instrument (RR3).

Reads ONE already-captured market archive (offline, read-only) and reports its
price-asc cheapest sample honestly. It does NOT estimate sale prices, suggest
cutoffs, or assume monotonic price↔axis relationships. Crucially, when the
capture is truncated (fewer rows fetched than the trade site matched) it refuses
to present the cheapest-N slice as a representative price curve — that slice is a
selection-biased sample, not a distribution.

002/003-style archives are offline replays of a single live capture (001): they
carry `sample_ts` (the original market time) alongside `ts` (the replay
generation time). One archive per invocation.

Usage:
  python -m poe2radar.sellaxis --archive data/research/market/2026-12-14-001.json --axis pdps --base "Engraved Knife"
"""
import argparse
import json
import math
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

KNOWN_AXES = ("dps", "pdps", "edps", "ilvl", "req_level")
MIN_BUCKET_N = 8          # fewer usable axis values than this → no binning


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def load_archive(path) -> Dict:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"存档不存在: {p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    if data.get("kind") != "market":
        raise ValueError(f"{p.name}: kind={data.get('kind')!r}, 只接受 kind=market 的存档")
    if "rows" not in data or "ts" not in data or "league" not in data:
        raise ValueError(f"{p.name}: 缺少必要字段 (rows / ts / league)")
    return data


# ---------------------------------------------------------------------------
# Time — stdlib datetime, timezone-aware, reject invalid/naive
# ---------------------------------------------------------------------------

def parse_iso(s: str) -> datetime:
    """Parse an ISO-8601 timestamp to a tz-aware datetime.

    Accepts the trailing-Z form (market.py output) and the microsecond+offset
    form (replay output). Rejects anything unparsable or without a timezone.
    """
    if not isinstance(s, str):
        raise ValueError(f"时间戳不是字符串: {s!r}")
    norm = s[:-1] + "+00:00" if s.endswith("Z") else s
    dt = datetime.fromisoformat(norm)  # raises ValueError on garbage
    if dt.tzinfo is None:
        raise ValueError(f"时间戳缺少时区: {s!r}")
    return dt


def sample_time(archive: Dict) -> Dict:
    """Effective market time = sample_ts when a replay, else ts.

    Returns {is_replay, market_iso, generated_iso}. Raises ValueError if the
    relevant timestamp is invalid.
    """
    generated = parse_iso(archive["ts"])
    raw_sample = archive.get("sample_ts")
    if raw_sample is not None:
        market = parse_iso(raw_sample)
        return {"is_replay": True,
                "market_iso": market.isoformat(),
                "generated_iso": generated.isoformat(),
                "sample_record": archive.get("sample_record")}
    return {"is_replay": False,
            "market_iso": generated.isoformat(),
            "generated_iso": generated.isoformat(),
            "sample_record": None}


# ---------------------------------------------------------------------------
# Numeric validation — positive & finite only
# ---------------------------------------------------------------------------

def _num(x) -> Optional[float]:
    """Return x as a positive finite float, else None."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    v = float(x)
    if not math.isfinite(v) or v <= 0:
        return None
    return v


def _level(x) -> Optional[int]:
    """Return x as a positive integer level, else None."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    v = float(x)
    if not math.isfinite(v) or v <= 0:
        return None
    return int(v)


# ---------------------------------------------------------------------------
# Query-side constraints — surface ALL limits, sanitized, with currency
# ---------------------------------------------------------------------------

_OPT_FIELDS = ("price",)  # fields whose "option" is a currency, shown inline


def _query_body(archive: Dict) -> Dict:
    """Return query.query if it is a dict, else {}."""
    try:
        body = archive["query"]["query"]
    except (KeyError, TypeError):
        return {}
    return body if isinstance(body, dict) else {}


def _filter_fields(archive: Dict) -> Dict[str, Dict]:
    """Flatten query.query.filters.<group>.filters into {field: spec}."""
    out: Dict[str, Dict] = {}
    groups = _query_body(archive).get("filters")
    if not isinstance(groups, dict):
        return out
    for group in groups.values():
        fields = (group or {}).get("filters") if isinstance(group, dict) else None
        if isinstance(fields, dict):
            for name, spec in fields.items():
                if isinstance(spec, dict):
                    out[name] = spec
    return out


def _scalar(v) -> Optional[str]:
    """Render only primitive values; drop nested/structured ones."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float, str)):
        return str(v)
    return None


def query_constraints(archive: Dict) -> List[str]:
    """Human-readable, sanitized summary of every query-side limit.

    Surfaces the query identity (name / type / online status) alongside the
    flattened filter groups, so the cohort is never read as the whole market.
    """
    out: List[str] = []
    body = _query_body(archive)
    qname = _scalar(body.get("name"))
    if qname is not None:
        out.append(f"name = {qname}")
    qtype = _scalar(body.get("type"))
    if qtype is not None:
        out.append(f"type = {qtype}")
    status = body.get("status")
    if isinstance(status, dict):
        opt = _scalar(status.get("option"))
        if opt is not None:
            out.append(f"status = {opt}")
    for name, spec in _filter_fields(archive).items():
        lo = _scalar(spec.get("min"))
        hi = _scalar(spec.get("max"))
        opt = _scalar(spec.get("option"))
        currency = f" {opt}" if name in _OPT_FIELDS and opt is not None else ""
        if lo is not None and hi is not None:
            out.append(f"{name} ∈ [{lo}, {hi}]{currency}")
        elif lo is not None:
            out.append(f"{name} ≥ {lo}{currency}")
        elif hi is not None:
            out.append(f"{name} ≤ {hi}{currency}")
        elif opt is not None and name not in _OPT_FIELDS:
            out.append(f"{name} = {opt}")
    return out


def axis_directly_filtered(archive: Dict, axis: str) -> bool:
    return axis in _filter_fields(archive)


def sort_summary(archive: Dict) -> Optional[str]:
    sort = (archive.get("query") or {}).get("sort")
    if isinstance(sort, dict) and sort:
        return ", ".join(f"{k}:{v}" for k, v in sort.items())
    return None


# ---------------------------------------------------------------------------
# Row extraction & filtering
# ---------------------------------------------------------------------------

def extract_rows(
    archive: Dict,
    axis: str,
    base_filter: Optional[str] = None,
    req_level_min: Optional[int] = None,
    req_level_max: Optional[int] = None,
    ilvl_min: Optional[int] = None,
    ilvl_max: Optional[int] = None,
) -> List[Dict]:
    """Collect rows from the archive, applying base/level filters.

    Inside an active level bound, rows missing that level are rejected.
    price_div and the axis value are validated (positive finite) — invalid
    values become None (counted as missing), never dropping the row.
    """
    req_bounded = req_level_min is not None or req_level_max is not None
    ilvl_bounded = ilvl_min is not None or ilvl_max is not None
    rows: List[Dict] = []

    for r in archive.get("rows") or []:
        base = r.get("base")
        if base_filter is not None and base != base_filter:
            continue

        req_level = _level(r.get("req_level"))
        if req_bounded:
            if req_level is None:
                continue
            if req_level_min is not None and req_level < req_level_min:
                continue
            if req_level_max is not None and req_level > req_level_max:
                continue

        ilvl = _level(r.get("ilvl"))
        if ilvl_bounded:
            if ilvl is None:
                continue
            if ilvl_min is not None and ilvl < ilvl_min:
                continue
            if ilvl_max is not None and ilvl > ilvl_max:
                continue

        rows.append({
            "base": base,
            "name": r.get("name"),
            "ilvl": ilvl,
            "req_level": req_level,
            "price_div": _num(r.get("price_div")),
            "axis_val": _num(r.get(axis)),
        })
    return rows


def base_counts(rows: List[Dict]) -> Dict[str, int]:
    c: Counter = Counter()
    for r in rows:
        b = r.get("base") or "（未知底材）"
        c[b] += 1
    return dict(c)


def single_base(rows: List[Dict]) -> Optional[str]:
    """Return the sole known base, or None if mixed / unknown present."""
    bases = {r.get("base") for r in rows}
    if len(bases) == 1:
        only = next(iter(bases))
        if only:  # non-empty, non-None
            return only
    return None


# ---------------------------------------------------------------------------
# Coverage / missingness / cheapest exposure
# ---------------------------------------------------------------------------

def _valid_total(x) -> Optional[int]:
    """Return x as a nonnegative integer total, else None (unknown)."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    v = float(x)
    if not math.isfinite(v) or v < 0 or v != int(v):
        return None
    return int(v)


def _price_asc(archive: Dict) -> bool:
    sort = (archive.get("query") or {}).get("sort")
    return isinstance(sort, dict) and sort.get("price") == "asc"


def coverage(archive: Dict) -> Dict:
    """Classify the capture's completeness. 'complete' requires a valid,
    nonnegative integer total exactly equal to rows fetched AND no mid-fetch
    stop; otherwise it is 'truncated' (fetched < total) or 'unknown'
    (missing/inconsistent total, or a stopped fetch). Only 'complete' may bin.
    """
    fetched = len(archive.get("rows") or [])
    total = _valid_total(archive.get("total"))
    raw_stopped = archive.get("stopped")
    stopped = raw_stopped if isinstance(raw_stopped, str) and raw_stopped else None

    if stopped is not None or total is None or fetched > total:
        status = "unknown"
    elif fetched == total:
        status = "complete"
    else:  # fetched < total
        status = "truncated"

    return {"fetched": fetched, "total": total, "status": status,
            "stopped": stopped, "sort": sort_summary(archive),
            "price_asc": _price_asc(archive),
            "truncated": status == "truncated"}


def missingness(rows: List[Dict], axis: str) -> Dict:
    n = len(rows)
    price_missing = sum(1 for r in rows if r.get("price_div") is None)
    axis_missing = sum(1 for r in rows if r.get("axis_val") is None)
    joint_valid = sum(1 for r in rows
                      if r.get("price_div") is not None and r.get("axis_val") is not None)
    return {"n": n, "price_missing": price_missing, "axis_missing": axis_missing,
            "joint_valid": joint_valid}


def cheapest(rows: List[Dict]) -> List[Dict]:
    """Rows with a valid price, ascending — the honest view of the sample."""
    priced = [r for r in rows if r.get("price_div") is not None]
    priced.sort(key=lambda r: r["price_div"])
    return [{"price_div": r["price_div"], "axis_val": r["axis_val"],
             "ilvl": r["ilvl"], "req_level": r["req_level"], "name": r["name"]}
            for r in priced]


# ---------------------------------------------------------------------------
# Binning — only for complete cohorts, tie-safe
# ---------------------------------------------------------------------------

def _percentile(values: List[float], p: float) -> float:
    s = sorted(values)
    idx = p / 100 * (len(s) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (idx - lo) * (s[hi] - s[lo])


def _price_stats(prices: List[float]) -> Dict:
    s = sorted(prices)
    return {
        "price_min": round(s[0], 6),
        "price_med": round(_percentile(s, 50), 6),
        "price_max": round(s[-1], 6),
    }


def buckets(rows: List[Dict], axis: str, n_buckets: int) -> List[Dict]:
    """Equal-count quantile bins that never split a run of equal axis values.

    Rows are grouped by axis value first, so identical axis values always land
    in the same bucket. No monotonic assumption is imposed on the stats.
    """
    priced = [(r["axis_val"], r["price_div"]) for r in rows
              if r.get("axis_val") is not None and r.get("price_div") is not None]
    if not priced:
        return []
    priced.sort(key=lambda x: x[0])

    # group by axis value, preserving order
    groups: List[tuple] = []  # (axis_val, [prices])
    for axis_val, price in priced:
        if groups and groups[-1][0] == axis_val:
            groups[-1][1].append(price)
        else:
            groups.append((axis_val, [price]))

    total = len(priced)
    target = total / n_buckets
    out: List[Dict] = []
    cur_prices: List[float] = []
    cur_vals: List[float] = []
    assigned = 0
    for i, (axis_val, prices) in enumerate(groups):
        cur_prices.extend(prices)
        cur_vals.append(axis_val)
        assigned += len(prices)
        # close the bucket once we've reached this bucket's share (and more
        # buckets remain to fill) — but a whole group stays intact.
        closing = len(out) + 1
        if closing < n_buckets and assigned >= round(closing * target) and i < len(groups) - 1:
            stats = _price_stats(cur_prices)
            stats.update({"label": f"Q{len(out) + 1}", "n": len(cur_prices),
                          "axis_min": round(cur_vals[0], 4), "axis_max": round(cur_vals[-1], 4)})
            out.append(stats)
            cur_prices, cur_vals = [], []
    if cur_prices:
        stats = _price_stats(cur_prices)
        stats.update({"label": f"Q{len(out) + 1}", "n": len(cur_prices),
                      "axis_min": round(cur_vals[0], 4), "axis_max": round(cur_vals[-1], 4)})
        out.append(stats)
    return out


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------

def analyze(
    archive_path,
    axis: str,
    n_buckets: int = 4,
    base_filter: Optional[str] = None,
    req_level_min: Optional[int] = None,
    req_level_max: Optional[int] = None,
    ilvl_min: Optional[int] = None,
    ilvl_max: Optional[int] = None,
) -> Dict:
    """Analyse a single market archive. One capture per invocation.

    result["refused"] is True when the cohort is unusable; see refused_reasons.
    """
    if axis not in KNOWN_AXES:
        return {"refused": True,
                "refused_reasons": [f"未知轴 {axis!r}, 支持: {', '.join(KNOWN_AXES)}"]}

    try:
        archive = load_archive(archive_path)
    except (FileNotFoundError, ValueError) as e:
        return {"refused": True, "refused_reasons": [str(e)]}

    try:
        st = sample_time(archive)
    except ValueError as e:
        return {"refused": True, "refused_reasons": [f"样本时间/日期无效: {e}"]}

    rows = extract_rows(archive, axis, base_filter,
                        req_level_min, req_level_max, ilvl_min, ilvl_max)
    if not rows:
        return {"refused": True, "refused_reasons": ["过滤后无可用记录"],
                "sample": st}

    counts = base_counts(rows)
    base = single_base(rows)
    if base is None:
        summary = ", ".join(f"{b}({n})" for b, n in sorted(counts.items(), key=lambda x: -x[1]))
        return {"refused": True,
                "refused_reasons": [
                    f"样本含多种/未知底材, 不同底材价格不可比 — 请用 --base 限定单一底材: {summary}"],
                "base_counts": counts,
                "sample": st}

    cov = coverage(archive)
    miss = missingness(rows, axis)
    cheap = cheapest(rows)
    constraints = query_constraints(archive)
    direct = axis_directly_filtered(archive, axis)

    # Only a KNOWN-complete capture may be binned, and only when there are
    # enough JOINT (axis AND price both valid) pairs to populate the bins.
    representative = cov["status"] == "complete"
    bkts: List[Dict] = []
    if representative and miss["joint_valid"] >= MIN_BUCKET_N:
        bkts = buckets(rows, axis, n_buckets)

    ilvls = [r["ilvl"] for r in rows if r["ilvl"] is not None]
    reqs = [r["req_level"] for r in rows if r["req_level"] is not None]

    notes: List[str] = []
    if cov["status"] == "truncated":
        if cov["price_asc"]:
            notes.append(
                f"非代表性样本: 这是按价格升序取回的最便宜 {cov['fetched']} 件, "
                f"站内共匹配 {cov['total']} 件 — 存在选择偏差, 不能当作价格分布曲线。"
            )
        else:
            notes.append(
                f"非代表性样本: 仅取回 {cov['fetched']}/{cov['total']} 件"
                f"(排序 {cov['sort'] or '未知'}, 非价格升序) — 不能当作价格分布曲线。"
            )
    elif cov["status"] == "unknown":
        total_txt = cov["total"] if cov["total"] is not None else "未记录"
        notes.append(
            f"覆盖未知/不一致: 取回 {cov['fetched']} 件, 站内匹配 {total_txt} — "
            f"无法确认是否完整, 仅作样本描述, 不分箱。"
        )
    if cov["stopped"]:
        notes.append(f"取回中途停止: {cov['stopped']}(没有重试; 上面只是已取回的部分)")
    if bkts:
        notes.append(
            "分箱仅描述满足查询条件(含任何价格上限)筛出的队列, 不代表整个市场的价格分布。"
        )
    elif representative:
        notes.append(
            f"覆盖完整, 但有效(轴+价格)配对仅 {miss['joint_valid']} 件"
            f"(需 ≥ {MIN_BUCKET_N} 才分箱) — 仅列样本。"
        )
    if not direct:
        notes.append(
            f"所选轴 {axis!r} 没有被直接过滤; 它受其它查询条件间接约束(见查询条件)。"
        )

    return {
        "refused": False,
        "axis": axis,
        "archive_id": archive.get("id"),
        "league": archive.get("league"),
        "sample": st,
        "base_counts": counts,
        "cohort": {
            "base": base,
            "n": miss["n"],
            "ilvl_min": min(ilvls) if ilvls else None,
            "ilvl_max": max(ilvls) if ilvls else None,
            "req_level_min": min(reqs) if reqs else None,
            "req_level_max": max(reqs) if reqs else None,
        },
        "coverage": cov,
        "constraints": constraints,
        "axis_directly_filtered": direct,
        "missingness": miss,
        "cheapest": cheap,
        "representative": representative,
        "buckets": bkts,
        "notes": notes,
    }


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def render_report(result: Dict) -> str:
    lines: List[str] = []

    if result.get("refused"):
        lines.append("== 卖侧轴: 拒绝出报告 ==")
        for r in result.get("refused_reasons") or []:
            lines.append(f"  拒绝原因: {r}")
        counts = result.get("base_counts")
        if counts:
            lines.append("  底材分布:")
            for b, n in sorted(counts.items(), key=lambda x: -x[1]):
                lines.append(f"    {b}: {n}")
        return "\n".join(lines)

    axis = result["axis"]
    st = result["sample"]
    cov = result["coverage"]
    cohort = result["cohort"]
    miss = result["missingness"]

    lines.append(f"== 卖侧轴: {axis} ==")
    prov = []
    if result.get("archive_id"):
        prov.append(f"存档 {result['archive_id']}")
    if result.get("league"):
        prov.append(f"联盟 {result['league']}")
    if prov:
        lines.append("  ·  ".join(prov))
    if st["is_replay"]:
        src = f", 源样本 {st['sample_record']}" if st.get("sample_record") else ""
        lines.append(f"市场样本时间: {st['market_iso']} (离线重放{src}, 生成于 {st['generated_iso']})")
    else:
        lines.append(f"市场样本时间: {st['market_iso']}")
    lines.append(f"底材: {cohort['base']}  ({cohort['n']} 件)")

    if cohort["ilvl_min"] is not None:
        lines.append(f"物品等级范围: {cohort['ilvl_min']}–{cohort['ilvl_max']}")
    if cohort["req_level_min"] is not None:
        lines.append(f"需求等级范围: {cohort['req_level_min']}–{cohort['req_level_max']}")

    total_str = cov["total"] if cov["total"] is not None else "未记录"
    sort_suffix = f" (排序 {cov['sort']})" if cov["sort"] else ""
    if cov["status"] == "complete":
        lines.append(f"覆盖: 完整 — 取回 {cov['fetched']} = 站内匹配 {total_str}{sort_suffix}")
    elif cov["status"] == "truncated":
        lines.append(f"覆盖: 截断 — 取回 {cov['fetched']} / 站内匹配 {total_str}{sort_suffix}")
    else:
        lines.append(f"覆盖: 未知/不一致 — 取回 {cov['fetched']}, 站内匹配 {total_str}{sort_suffix}")
    lines.append(f"缺失: 价格缺 {miss['price_missing']} / {axis} 缺 {miss['axis_missing']} "
                 f"(共 {miss['n']}; 有效轴+价格配对 {miss['joint_valid']})")

    if result["constraints"]:
        lines.append("查询条件(约束了样本, 含非所选轴):")
        for c in result["constraints"]:
            lines.append(f"  · {c}")

    for n in result.get("notes") or []:
        lines.append(f"⚠ {n}")

    lines.append("")
    if result["buckets"]:
        lines.append("满足查询条件的队列分箱(等分位, 不假设单调; "
                     "仅描述该查询(含任何价格上限)筛出的队列, 非整个市场):")
        lines.append(f"  {'箱':4}  {axis + ' 范围':20}  {'n':>4}  "
                     f"{'价格min':>10}  {'中位':>10}  {'价格max':>10}")
        for b in result["buckets"]:
            rng = f"[{b['axis_min']}, {b['axis_max']}]"
            lines.append(f"  {b['label']:4}  {rng:20}  {b['n']:>4}  "
                         f"{b['price_min']:>10.5f}  {b['price_med']:>10.5f}  {b['price_max']:>10.5f}")
    else:
        if cov["price_asc"]:
            lines.append("最便宜样本(按价格升序; 仅描述, 不是分布曲线):")
        else:
            lines.append("样本(本地按价格升序排列, 非站内最便宜; 仅描述, 不是分布曲线):")
        lines.append(f"  {'价格(Div)':>12}  {axis:>8}  {'ilvl':>5}  名称")
        for c in result["cheapest"]:
            av = f"{c['axis_val']:.2f}" if c["axis_val"] is not None else "?"
            il = c["ilvl"] if c["ilvl"] is not None else "?"
            lines.append(f"  {c['price_div']:>12.5f}  {av:>8}  {str(il):>5}  {c['name'] or ''}")

    lines.append("")
    lines.append("注: 价格单位 Divine。本仪器只报描述统计, 不估成交价、不建议价格点、不下轴有效性结论。")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m poe2radar.sellaxis",
        description=(
            "卖侧轴仪器 (RR3) — 离线只读, 读单个市场存档, 诚实报告其价格升序最便宜样本; "
            "截断样本不当作价格曲线, 不估价、不建议价格点。"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  python -m poe2radar.sellaxis \\\n"
            "      --archive data/research/market/2026-12-14-001.json \\\n"
            "      --axis pdps --base \"Engraved Knife\""),
    )
    ap.add_argument("--archive", required=True, metavar="FILE",
                    help="单个 market 存档文件")
    ap.add_argument("--axis", required=True, choices=KNOWN_AXES,
                    help=f"验证轴, 可选: {', '.join(KNOWN_AXES)}")
    ap.add_argument("--buckets", type=int, default=4, metavar="N",
                    help="完整队列时分几个等分位箱 (默认 4)")
    ap.add_argument("--base", default=None, metavar="底材名",
                    help="只分析指定底材 (混合底材默认拒绝)")
    ap.add_argument("--req-level-min", type=int, default=None, metavar="N")
    ap.add_argument("--req-level-max", type=int, default=None, metavar="N")
    ap.add_argument("--ilvl-min", type=int, default=None, metavar="N")
    ap.add_argument("--ilvl-max", type=int, default=None, metavar="N")
    ap.add_argument("--json", dest="output_json", action="store_true",
                    help="输出 JSON 原始结果")

    a = ap.parse_args(argv)
    if a.buckets < 2:
        print("--buckets 必须 >= 2", file=sys.stderr)
        return 2

    result = analyze(
        a.archive, a.axis, n_buckets=a.buckets, base_filter=a.base,
        req_level_min=a.req_level_min, req_level_max=a.req_level_max,
        ilvl_min=a.ilvl_min, ilvl_max=a.ilvl_max,
    )

    if a.output_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render_report(result))
    return 1 if result.get("refused") else 0


if __name__ == "__main__":
    sys.exit(main())
