"""每日摘要:reports/digest/<日期>.md(程序写,Duet 读后写简报)。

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
from poe2radar.units import SHORT, fmt_value, unit_values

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


def last_round_section(lr: Optional[Dict]) -> List[str]:
    """最近一轮抽样的结果:失败/中途停止要一眼看出来、写明为什么(价格表沿用此前成功的数据)。"""
    if not lr:
        return []
    out = ["## 本轮抽样", ""]
    if lr.get("stopped"):
        out.append(f"⚠️ 最近一轮({lr.get('ts')} UTC)抽样失败或中途停止,完成 {lr.get('results', 0)} 步。"
                   f"原因:{lr['stopped']}。下面的价格沿用此前成功的抽样。")
    elif lr.get("capped"):
        out.append(f"最近一轮({lr.get('ts')} UTC)按请求上限主动停:发了 {lr.get('requests', 0)} 次请求,"
                   f"完成 {lr.get('results', 0)} 步;没抽到的模板下一轮接着抽。")
    else:
        out.append(f"最近一轮({lr.get('ts')} UTC)完成 {lr.get('results', 0)} 步,无中断。")
    errs = lr.get("errors") or []
    if errs:
        out.append(f"查询出错跳过 {len(errs)} 个模板:" + ";".join(f"{e['template']}({e['step']}):{e['error'][:80]}"
                                                       for e in errs[:10]))
    return out + [""]


def render_digest(date: str, latest: Dict, anchor: Dict, listings: Optional[Dict], stats: Dict[str, str],
                  x6: Optional[Dict] = None) -> str:
    league = latest.get("league", "?")
    values = latest.get("unit_div") or unit_values(latest.get("div_ex") or anchor["div_ex"], anchor.get("ex_per_chaos"))
    out = [f"# poe2radar 每日摘要 · {date} · {league}", "",
           f"> 抽样时间 {latest.get('updated', '-')}(UTC)。只列一口价;对你只给三种结论:值得卖(附建议标价)/ 不值得 / 需人工查价。", ""]
    dev = anchor.get("dev")
    warn = " ⚠️ 两个来源偏差超过 10%,以 cx 为准但需留意" if (dev is not None and dev > DEV_ALERT + 1e-9) else ""
    ninja = anchor.get("ninja_div_ex")
    out += ["## Divine 锚", "",
            f"1 Divine = {anchor['div_ex']:.0f} Exalted(来源 {anchor['source']};poe.ninja {_num(ninja, 4)};"
            f"偏差 {'-' if dev is None else f'{dev:.0%}'}){warn}", ""]
    if anchor.get("ex_per_chaos"):
        out += [f"1 Chaos = {anchor['ex_per_chaos']:.3g} Exalted(来源 {anchor.get('chaos_source')})", ""]
    elif "chaos" not in values:
        out += ["缺 C 汇率:本轮价格只用 D / E。", ""]

    out += last_round_section(latest.get("last_round"))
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
                   f"{fmt_value(b.get('ask1'), values)} |")
    out.append("")

    out += ["## 你的挂单", ""]
    if not listings:
        out += ["(未配置账号或本轮未追踪)", ""]
    else:
        items = listings.get("items", [])
        out += [f"共 {len(items)} 件(追踪时间 {listings.get('ts')})。与上次相比消失 {len(listings.get('gone_since_last', []))} 件,"
                "消失的可能已卖出,请在游戏里 Earnings 页确认。", "",
                "调价建议只按通过市场闸的模板给;“不在模板内”的不建议调。改价由你本人在游戏里操作。", "",
                "| 物品 | 标价 | ≈Divine | 建议 | 改到 | 原因 | 依据 |", "|---|---|---|---|---|---|---|"]
        order = {"降价": 0, "可涨价": 1, "不值得挂": 2, "需人工": 3, "保持": 4, "不在模板内": 5}
        for i in sorted(items, key=lambda i: order.get((i.get("advice") or {}).get("advice"), 9)):
            a = i.get("advice") or {}
            link = f"[链接]({a['evidence_url']})" if a.get("evidence_url") else "-"
            out.append(f"| {i.get('name')} | {i.get('price') or '-'} | {_num(i.get('price_div'))} | {a.get('advice') or '-'} | "
                       f"{a.get('target') or '-'} | {a.get('reason') or ''} | {link} |")
        out.append("")
    if x6:
        out += ["## X6 定价验收", "",
                "按首次看到的标价分组:≤1.1×快卖价算“按快卖价挂”,≤1.1×耐心价算“按耐心价挂”;中途改过价的不计。"
                "“卖出”按挂单从搜索里消失算(也可能是你撤下了),追踪每天 3 次,时间偏晚、比例偏保守。", "",
                "| 组 | 件数 | 24 小时内消失 | 72 小时内消失 |", "|---|---|---|---|"]
        for g, label in (("QF", "按快卖价挂"), ("QP", "按耐心价挂"), ("更高", "高于耐心价")):
            r = x6.get(g) or {}
            cells = []
            for h in ("24h", "72h"):
                s_, n_ = r.get(h, [0, 0])
                cells.append(f"{s_}/{n_}" + (f"({s_ / n_:.0%})" if n_ else ""))
            out.append(f"| {label} | {r.get('n', 0)} | {cells[0]} | {cells[1]} |")
        out += ["", f"验收线:按快卖价挂的 24 小时消失 ≥40%、72 小时 ≥60%。当前判定:**{x6.get('judgement', '-')}**", ""]
    out += ["## 查价工具", "",
            "- 包里/仓库里单件查价:游戏里悬停物品按 Ctrl+C,再按查价键(默认 F2),鼠标旁弹出建议价(PC 上的热键小工具,见 pc/README.md)。",
            "- 仓库粗筛:reports/stash-regex.md 里按价位档的仓库搜索正则,粘进仓库搜索框,值钱的会发亮。",
            "- 开荒商店:reports/shop-regex.md 里按装备门槛每个换装点的商店正则(繁中、英文各一条),粘进 NPC 商店搜索框。", ""]
    return "\n".join(out)


TREND_ALERT = -0.15


def trend_section(trend: Dict) -> str:
    """PU-C6:E、C 相对 D 的涨跌;24 小时跌超 15% 提醒。只提醒,不影响建议标价的单位。"""
    def pct(x):
        return "数据不足" if x is None else f"{x:+.0%}"
    out = ["## 通货走势", "", "以 Divine 为基准(Currency Exchange 6 小时成交量加权)。只做提醒,不影响建议标价用什么石头。", "",
           "| 石头 | 24 小时 | 3 天 |", "|---|---|---|"]
    alerts = []
    for u, name in (("exalted", "E(崇高石)"), ("chaos", "C(混沌石)")):
        d24 = (trend.get("24h") or {}).get(u)
        d3 = (trend.get("3d") or {}).get(u)
        out.append(f"| {name} | {pct(d24)} | {pct(d3)} |")
        if d24 is not None and d24 <= TREND_ALERT + 1e-9:
            alerts.append(f"- ⚠️ {SHORT[u]} 24 小时 {d24:+.0%},收到的 {SHORT[u]} 尽早换成 D")
    out.append("")
    if alerts:
        out += alerts + [""]
    return "\n".join(out) + "\n"


def book_watch_section(path: Path) -> str:
    """说明书数据源有新版本(reports/book-watch.md 状态为待处理)时,摘要里加一节提醒 Duet。"""
    if not path.exists():
        return ""
    text = path.read_text(encoding="utf-8")
    if "待处理" not in text:
        return ""
    return "\n## 说明书数据源有更新\n\n" + text.split("\n", 1)[1].strip() + "\n"


def upstream_sections(freshness_json: Path = Path("reports/freshness.json"),
                      neversink: Path = Path("reports/neversink.md"),
                      book_watch: Path = Path("reports/book-watch.md")) -> str:
    """数据源是否落后:有数据新鲜度检查结果(reports/freshness.json)时只出「数据新鲜度」一节,
    它已经包含 NeverSink 和说明书各数据源;还没有时退回旧的两节。"""
    if Path(freshness_json).exists():
        from poe2radar.freshness import digest_section
        return digest_section(Path(freshness_json))
    return neversink_section(Path(neversink)) + book_watch_section(Path(book_watch))


def neversink_section(path: Path) -> str:
    if path.exists() and "待处理" in path.read_text(encoding="utf-8"):
        return "\n## 上游更新\n\n" + path.read_text(encoding="utf-8").split("\n", 1)[1].strip() + "\n"
    return ""


def kb_section(kb_dir: Path, game_version_file: Path = Path("data/ref/game_version.json"),
               repo: Path = Path(".")) -> str:
    """知识库提醒(docs/kb/README.md):可能过期、游戏版本落后、闲置(有用途却没被任何决策文件引用)。"""
    from poe2radar.kb import KbError, idle, load_entries, load_game_version, references, version_lag
    try:
        entries = load_entries(kb_dir)
    except KbError as ex:
        return f"\n## 知识库读取失败\n\n{ex}\n"
    if not entries:
        return ""
    out = ""
    stale = [e for e in entries if e.get("status") == "可能过期"]
    if stale:
        lines = [f"- {e['id']}:{e.get('claim', '')}" for e in stale[:20]]
        out += f"\n## 知识库有 {len(stale)} 条可能过期\n\n" + "\n".join(lines) + "\n\n按 docs/kb/README.md 复核。\n"
    cur = load_game_version(game_version_file)
    if not cur:
        out += (f"\n## 知识库无法判断版本落后\n\n缺 {game_version_file}(当前游戏版本),"
                "按 docs/book/维护.md 补上。\n")
    else:
        lag = version_lag(entries, cur)
        if lag:
            out += (f"\n## 知识库有 {len(lag)} 条结论的游戏版本与当前游戏版本({cur})不同,需复核\n\n"
                    + "、".join(lag[:50]) + "\n")
    unused = idle(entries, references(repo))
    if unused:
        lines = [f"- {e['id']}({'/'.join(e.get('applies_to') or [])}):{str(e.get('claim', ''))[:30]}…" for e in unused]
        out += (f"\n## 知识库有 {len(unused)} 条知识闲置\n\n有效、标了决策用途,但模板/装备门槛/过滤器规则/规格都没引用。"
                "该进决策就引用编号,不该就改 applies_to 为 qa。\n\n" + "\n".join(lines) + "\n")
    return out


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
    tl = Path("data/templates") / s / "latest.json"
    if not tl.exists():   # 新赛季刚出现(补丁/开服中),还没有抽样:照样写摘要,只带提醒
        md = (f"# poe2radar 每日摘要 · {a.date} · {league}\n\n> 新赛季 {league} 还没有抽样数据"
              "(补丁或开服中);定价、挂单与 X6 等有数据后自动恢复。\n")
        if tl.parent.exists():
            from poe2radar.sample import _history
            hist = _history(tl.parent)
            if hist:
                r = hist[-1]
                md += "\n" + "\n".join(last_round_section({"ts": r["ts"], "results": len(r.get("results") or []),
                                                             "stopped": r.get("stopped"), "errors": r.get("errors"),
                                                             "capped": r.get("capped"), "requests": r.get("requests")}))
        md += upstream_sections() + kb_section(Path("docs/kb"))
        out = Path(a.out) / f"{a.date}.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md + "\n", encoding="utf-8")
        print(f"已写入 {out}(新赛季还没有抽样数据)")
        return 0
    latest = json.loads(tl.read_text(encoding="utf-8"))
    lf = Path("data/listings") / s / "latest.json"
    listings = json.loads(lf.read_text(encoding="utf-8")) if lf.exists() else None
    x6 = None
    ledger_file = Path("data/listings") / s / "ledger.json"
    if ledger_file.exists():
        from poe2radar.listings import x6_summary
        x6 = x6_summary(json.loads(ledger_file.read_text(encoding="utf-8")),
                        datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    md = render_digest(a.date, latest, anchor_for(league), listings, load_stat_texts(Path("data/ref/stats.json")), x6)
    from poe2radar.anchor import _recent_cx, currency_trend
    md += "\n" + trend_section(currency_trend(_recent_cx(Path("data/cx"), s, 24 * 3 + 6)))
    md += upstream_sections()
    md += kb_section(Path("docs/kb"))
    out = Path(a.out) / f"{a.date}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md + "\n", encoding="utf-8")
    print(f"已写入 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
