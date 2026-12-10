"""每日摘要:reports/digest/<日期>.md(程序写,Dots 读后写简报)。

内容按用户 12-11 的简化口径:Divine 锚;值得卖(只列 active 模板,每步一个结论 + 建议标价 + 依据链接);
试运行中的模板及差在哪;你的挂单;本轮抽样情况。置信度 C 只显示“需人工”,不给价(G4 补充)。

用法:python -m poe2radar.digest [--league auto] [--date YYYY-MM-DD]
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from poe2radar.cxarchive import slug

DEV_ALERT = 0.10


def load_stat_texts(stats_json: Path) -> Dict[str, str]:
    d = json.loads(stats_json.read_text(encoding="utf-8"))
    return {e["id"]: e["text"].split("\n")[0] for g in d["result"] for e in g["entries"]}


def _cond(stat: str, v, stats: Dict[str, str]) -> str:
    text = stats.get(stat)
    return text.replace("#", f"≥{v:g}" if isinstance(v, float) else f"≥{v}") if text else f"{stat} ≥ {v}"


def step_label(key: str, filters: List[Dict], stats: Dict[str, str]) -> str:
    if key == "base":
        return ";".join(_cond(f["stat"], f["min"], stats) for f in filters)
    m = re.match(r"^(.+)>=(-?[\d.]+)$", key)
    if not m:
        return key
    v = float(m.group(2))
    return "提到 " + _cond(m.group(1), int(v) if v.is_integer() else v, stats)


def _num(x, nd=3):
    return "-" if x is None else f"{x:.{nd}g}"


def _money(x_div, div_ex):
    """Divine 值转成好读的写法:≥1 Div 写 Divine,否则写 Exalted。"""
    if x_div is None:
        return "-"
    return f"{x_div:.3g} Div" if x_div >= 1 else f"{x_div * div_ex:.3g} Ex"


def render_digest(date: str, latest: Dict, anchor: Dict, listings: Optional[Dict], stats: Dict[str, str]) -> str:
    league = latest.get("league", "?")
    out = [f"# poe2radar 每日摘要 · {date} · {league}", "",
           f"> 抽样时间 {latest.get('updated', '-')}(UTC)。只列一口价;对你只给三种结论:值得卖(附建议标价)/ 不值得 / 需人工查价。", ""]
    dev = anchor.get("dev")
    warn = " ⚠️ 两个来源偏差超过 10%,以 cx 为准但需留意" if (dev is not None and dev > DEV_ALERT + 1e-9) else ""
    ninja = anchor.get("ninja_div_ex")
    out += ["## Divine 锚", "",
            f"1 Divine = {anchor['div_ex']:.0f} Exalted(来源 {anchor['source']};poe.ninja {_num(ninja, 4)};"
            f"偏差 {'-' if dev is None else f'{dev:.0%}'}){warn}", ""]

    out += ["## 值得卖", "", "只列已通过市场闸(连续 2 轮可信度 A/B)的模板。", "",
            "| 模板 | 档位 | 结论 | 建议标价 | 可信度 | 一口价在售(去重) | 依据 |", "|---|---|---|---|---|---|---|"]
    n_active = 0
    for tid, t in sorted(latest.get("templates", {}).items()):
        if t.get("gate") != "active":
            continue
        n_active += 1
        for key, s in t["steps"].items():
            v = s.get("verdict") or {}
            out.append(f"| {tid} | {step_label(key, s.get('filters') or [], stats)} | {v.get('verdict', '-')} | "
                       f"{v.get('price') or '-'} | {s.get('confidence', '-')} | {s.get('total', '-')}({s.get('n_dedup', '-')}) | "
                       f"[链接]({s.get('evidence_url')}) |")
    if not n_active:
        out.append("| (暂无通过市场闸的模板) | | | | | | |")
    out.append("")

    out += ["## 试运行中", "", "| 模板 | 还差什么 | 最近一轮基础条件:可信度 / 去重样本 / 一口价地板 |", "|---|---|---|"]
    for tid, t in sorted(latest.get("templates", {}).items()):
        if t.get("gate") == "active":
            continue
        b = t["steps"].get("base") or {}
        out.append(f"| {tid} | {t.get('gate_reason', '')} | {b.get('confidence', '-')} / {b.get('n_dedup', '-')} / "
                   f"{_money(b.get('ask1'), latest.get('div_ex') or anchor['div_ex'])} |")
    out.append("")

    out += ["## 你的挂单", ""]
    if not listings:
        out += ["(未配置账号或本轮未追踪)", ""]
    else:
        items = listings.get("items", [])
        out += [f"共 {len(items)} 件(追踪时间 {listings.get('ts')})。与上次相比消失 {len(listings.get('gone_since_last', []))} 件,"
                "消失的可能已卖出,请在游戏里 Earnings 页确认。调价建议在 P2 提供。", "",
                "| 物品 | 标价 | ≈Divine | 最近刷新 |", "|---|---|---|---|"]
        for i in items:
            out.append(f"| {i.get('name')} | {i.get('price') or '-'} | {_num(i.get('price_div'))} | {i.get('indexed', '-')} |")
        out.append("")
    return "\n".join(out)


def main(argv=None) -> int:
    from poe2radar.anchor import anchor_for
    from poe2radar.sample import pick_trade_league

    ap = argparse.ArgumentParser()
    ap.add_argument("--league", default="auto")
    ap.add_argument("--date", default=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    ap.add_argument("--out", default="reports/digest")
    a = ap.parse_args(argv)
    league = a.league if a.league != "auto" else pick_trade_league(
        json.loads(Path("data/ref/leagues.json").read_text(encoding="utf-8")))
    s = slug(league)
    latest = json.loads((Path("data/templates") / s / "latest.json").read_text(encoding="utf-8"))
    lf = Path("data/listings") / s / "latest.json"
    listings = json.loads(lf.read_text(encoding="utf-8")) if lf.exists() else None
    md = render_digest(a.date, latest, anchor_for(league), listings, load_stat_texts(Path("data/ref/stats.json")))
    ns = Path("reports/neversink.md")
    if ns.exists() and "待处理" in ns.read_text(encoding="utf-8"):
        md += "\n## 上游更新\n\n" + ns.read_text(encoding="utf-8").split("\n", 1)[1].strip() + "\n"
    out = Path(a.out) / f"{a.date}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md + "\n", encoding="utf-8")
    print(f"已写入 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
