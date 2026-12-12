"""名字标价清单:给 PC 端“物价补丁”用(用户 12-11 决定采用改游戏文件的价签,风险自担)。

数据:官方 Currency Exchange 存档(data/cx,真实成交量),最近 24 小时成交量加权:
  某物品值多少 Divine = Σ成交的 Divine ÷ Σ成交的件数(与 Divine 的市场);只有对 Exalted 的市场时按 Divine 锚折算。
  成交件数少于 min_volume 的不标(薄市场会乱跳)。Exalted 本身是计价单位,不标。
输出:data/labels/<联赛 slug>/names.csv,列 metadata_path,price,price_div,volume。
  PC 端用开源工具 weixiao030/poe2_price 的 poe2_name_price_patch.py 按 metadata_path 给中文名字加价,再用其引擎写回游戏
  (见 pc/README.md)。价格写法见 units.fmt_value:≥1 Div 写 xD,否则在 E/C 里选更值钱的写 xE / xC,不足 1 Exalted 写 <1E。

用法:python -m poe2radar.labels [--league auto] [--hours 24]
"""
import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

from poe2radar.anchor import CH, DIV, EX, _recent_cx, anchor_for
from poe2radar.cxarchive import slug
from poe2radar.units import _trunc, fmt_value, unit_values


def fmt_price(div: float, div_ex: float, ex_per_chaos: Optional[float] = None) -> str:
    """价签只用价值规则(PU-C4 第 3 条):≥1 D 写 xD,否则在 E/C 里选更值钱的,不足 1 个写 <1E。"""
    return fmt_value(div, unit_values(div_ex, ex_per_chaos))


def item_values(hour_docs: List[Dict], div_ex: float, min_volume: int = 3) -> Dict[str, Dict]:
    agg: Dict[str, Dict[str, float]] = {}
    for d in hour_docs:
        for m in d.get("markets", []):
            pair = m.get("market_id", "").split("|")
            v = m.get("volume_traded") or {}
            if len(pair) != 2 or set(pair) == {EX, DIV}:
                continue
            for unit, div_per_unit in ((DIV, 1.0), (EX, 1.0 / div_ex)):
                if unit not in pair:
                    continue
                item = pair[0] if pair[1] == unit else pair[1]
                n, paid = v.get(item, 0), v.get(unit, 0)
                if n <= 0 or paid <= 0:
                    continue
                a = agg.setdefault(item, {"n_div": 0, "paid_div": 0.0, "n_ex": 0, "paid_ex_div": 0.0})
                if unit == DIV:
                    a["n_div"] += n
                    a["paid_div"] += paid
                else:
                    a["n_ex"] += n
                    a["paid_ex_div"] += paid * div_per_unit
    out = {}
    for item, a in agg.items():
        if a["n_div"] >= min_volume:
            out[item] = {"div": a["paid_div"] / a["n_div"], "volume": a["n_div"]}
        elif a["n_ex"] >= min_volume:
            out[item] = {"div": a["paid_ex_div"] / a["n_ex"], "volume": a["n_ex"]}
    out[DIV] = {"div": 1.0, "volume": 0}
    return out


def build_label_rows(values: Dict[str, Dict], div_ex: float, unit_div: Optional[Dict[str, float]] = None) -> List[Dict]:
    rows = []
    for path, v in sorted(values.items()):
        if path == DIV:
            price = _trunc(div_ex, 0) + "E"                       # Divine 本身标成多少 Ex
        elif path == CH:
            price = fmt_value(v["div"], unit_values(div_ex))      # Chaos 本身不用 C 标,免得在 1C / 1.7E 间跳
        else:
            price = fmt_value(v["div"], unit_div or unit_values(div_ex))
        rows.append({"metadata_path": path, "price": price,
                     "price_div": f"{v['div']:.6g}", "volume": int(v["volume"])})
    return rows


def base_label_rows(templates_latest: Dict, div_ex: float, unit_div: Optional[Dict[str, float]] = None) -> List[Dict]:
    """白装底子标记:通过市场闸的底子模板,名字后面写“该底子 ilvl_min 级白板”的快速成交价。
    只有英文名,metadata_path 由 PC 端用英文名字表换算(pc/merge_labels.py)。"""
    rows = []
    for t in ((templates_latest or {}).get("templates") or {}).values():
        b = (t.get("steps") or {}).get("base") or {}
        if t.get("kind") == "base" and t.get("gate") == "active" and t.get("base_type") and b.get("qf_div"):
            rows.append({"metadata_path": "", "english_name": t["base_type"], "price": fmt_value(b["qf_div"], unit_div or unit_values(div_ex)),
                         "price_div": f"{b['qf_div']:.6g}", "volume": b.get("n_dedup", 0)})
    return rows


def star_gear_rows(rows: List[Dict], latest: Optional[Dict]) -> List[Dict]:
    """装备门槛的目标底子:价签前加 ★(上游工具把价签加在名字后面,名字槽位定长,底子名可能被截短)。"""
    if not latest:
        return rows
    bases = {b["base"] for t in latest.get("targets") or [] for b in t.get("bases") or []}
    out, seen = [], set()
    for r in rows:
        if r.get("english_name") in bases:
            r = {**r, "price": "★" + (r.get("price") or "")}
            seen.add(r["english_name"])
        out.append(r)
    for b in sorted(bases - seen):
        out.append({"metadata_path": "", "english_name": b, "price": "★", "price_div": "", "volume": 0})
    return out


def write_csv(rows: List[Dict], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["metadata_path", "english_name", "price", "price_div", "volume"])
        w.writeheader()
        for r in sorted(rows, key=lambda r: (r.get("metadata_path", ""), r.get("english_name", ""))):
            w.writerow({"english_name": "", **r})


def main(argv=None) -> int:
    from poe2radar.cxarchive import is_trade_league

    ap = argparse.ArgumentParser()
    ap.add_argument("--league", default="auto")
    ap.add_argument("--hours", type=int, default=24)
    ap.add_argument("--out", default="data/labels")
    a = ap.parse_args(argv)
    league = a.league
    if league == "auto":
        from poe2radar.sample import pick_trade_league
        league = pick_trade_league(json.loads(Path("data/ref/leagues.json").read_text(encoding="utf-8")))
        league_slug = slug(league)
    else:
        league_slug = slug(league)
    docs = _recent_cx(Path("data/cx"), league_slug, a.hours)
    if not docs:
        print(f"{league_slug}:没有成交存档,跳过")
        return 0
    league_name = docs[-1].get("league", league_slug)
    anc = anchor_for(league_name)
    div_ex = anc["div_ex"]
    unit_div = unit_values(div_ex, anc.get("ex_per_chaos"))
    rows = build_label_rows(item_values(docs, div_ex), div_ex, unit_div)
    tl = Path("data/templates") / league_slug / "latest.json"
    if tl.exists():
        rows += base_label_rows(json.loads(tl.read_text(encoding="utf-8")), div_ex, unit_div)
    gp = Path("data/gear/latest.json")
    rows = star_gear_rows(rows, json.loads(gp.read_text(encoding="utf-8")) if gp.exists() else None)
    out = Path(a.out) / league_slug / "names.csv"
    write_csv(rows, out)
    print(f"{league_name}:{len(rows)} 种物品的名字标价 → {out}(最近 {len(docs)} 小时成交,1 Div = {div_ex:.0f} Ex)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
