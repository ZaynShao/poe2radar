"""过滤器图例:reports/filter-legend.html。不进游戏也能看到每个“类别 × 价位档”的样子,以及当前各档里有哪些东西。

用法:python -m poe2radar.legend [--filter filters/poe2radar.filter] [--out reports/filter-legend.html]
"""
import argparse
import html
import re
import sys
from pathlib import Path
from typing import Dict, List

from poe2radar.filtergen import CATEGORIES, style_lines
from poe2radar.pricebands import TIER_MIN_DIV

TIER_TEXT = {
    "S": f"S 档 ≥{TIER_MIN_DIV['S']:g} Div:整块填色 + 光柱 + 响亮提示音 + 大图标",
    "A": f"A 档 ≥{TIER_MIN_DIV['A']:g} Div:深底类别色字粗框 + 短光柱 + 提示音 + 中图标",
    "B": f"B 档 ≥{TIER_MIN_DIV['B']:g} Div:深底类别色字带框 + 小图标",
    "C": f"C 档 ≥{TIER_MIN_DIV['C']:g} Div:暗一号,无框无图标",
}
SHAPE_ZH = {"Circle": "圆", "Hexagon": "六边形", "Kite": "风筝", "Star": "星", "Diamond": "菱形",
            "Triangle": "三角", "Square": "方块"}


def _css(lines: List[str]) -> str:
    css, size = [], 38
    for l in lines:
        k, *v = l.split()
        if k in ("SetTextColor", "SetBackgroundColor", "SetBorderColor"):
            r, g, b = v[:3]
            a = int(v[3]) / 255 if len(v) > 3 else 1
            prop = {"SetTextColor": "color", "SetBackgroundColor": "background",
                    "SetBorderColor": "border-color"}[k]
            css.append(f"{prop}: rgba({r},{g},{b},{a:.2f})")
        elif k == "SetFontSize":
            size = int(v[0])
    css.append(f"font-size: {size * 0.42:.1f}px")
    return ";".join(css)


def _extras(lines: List[str], shape_zh: str) -> str:
    out = []
    for l in lines:
        if l.startswith("PlayEffect"):
            out.append("光柱" + ("(短)" if l.endswith("Temp") else ""))
        elif l.startswith("MinimapIcon"):
            size = l.split()[1]
            out.append(f"地图图标·{shape_zh}·{'大中小'[int(size)]}")
        elif l.startswith("PlayAlertSound"):
            out.append("提示音")
    return " / ".join(out) or "—"


def price_contents(filter_text: str) -> Dict[str, List[str]]:
    out = {}
    for m in re.finditer(r'^Show # poe2radar:(price-[a-z]+-[a-z]) .*?\n\t(?:Rarity Unique\n\t)?BaseType == (.+)$',
                         filter_text, re.M):
        out[m.group(1)] = re.findall(r'"([^"]+)"', m.group(2))
    return out


def render(filter_text: str, generated: str) -> str:
    contents = price_contents(filter_text)
    rows = []
    for cat, c in CATEGORIES.items():
        shape = SHAPE_ZH.get(c["shape"], c["shape"])
        cells = []
        for t in ("S", "A", "B", "C"):
            lines = style_lines(cat, t)
            names = contents.get(f"price-{cat}-{t.lower()}", [])
            sample = html.escape(names[0]) if names else "示例物品"
            more = f"<div class='n'>当前 {len(names)} 种:{html.escape('、'.join(names[:6]))}{'…' if len(names) > 6 else ''}</div>" if names else "<div class='n'>当前无</div>"
            cells.append(f"<td><span class='lab' style='{_css(lines)}'>{sample}</span>"
                         f"<div class='x'>{_extras(lines, shape)}</div>{more}</td>")
        rows.append(f"<tr><th>{html.escape(c['label'])}<div class='x'>主色 / 光柱 {c['fx']} / 图标{shape}</div></th>{''.join(cells)}</tr>")
    head = "".join(f"<th>{html.escape(TIER_TEXT[t])}</th>" for t in ("S", "A", "B", "C"))
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>poe2radar 过滤器图例</title>
<style>
body{{font-family:-apple-system,"PingFang SC",sans-serif;background:#111;color:#ddd;margin:24px}}
h1{{font-size:20px}} .meta{{color:#999;font-size:13px;margin-bottom:14px}}
table{{border-collapse:collapse;width:100%}} th,td{{border:1px solid #333;padding:8px;vertical-align:top;font-size:12px}}
th{{background:#1b1b1b;text-align:left;font-weight:600}}
.lab{{display:inline-block;padding:2px 8px;border:2px solid transparent;font-family:Georgia,serif;margin:4px 0}}
.x{{color:#aaa;font-size:11px;margin-top:2px}} .n{{color:#888;font-size:11px;margin-top:4px}}
ul{{font-size:13px;color:#bbb;line-height:1.7}}
</style></head><body>
<h1>poe2radar 过滤器图例</h1>
<div class="meta">价格数据:{generated}。样式 = 类别主色 × 价位档。参考“黑武僧过滤器”的“档位 × 类别”思路,配色为本项目自定。</div>
<table><tr><th>类别</th>{head}</tr>{''.join(rows)}</table>
<ul>
<li>通货、碎片、镶嵌物、宝石:按 poe.ninja 当前估价定档;暗金:按同底子里最贵的那件定档(挂单少于 5 条的不算),所以“亮了不一定是贵的那件”。</li>
<li>稀有装:掉落时多半未鉴定,过滤器看不到词缀,只能按底子/物品等级标(Dots 写的规则,T1/T2/T3 分别按 S/A/B 的强度显示)。鉴定后用热键查价(P2)。</li>
<li>价格是挂单/兑换估价,不是成交价;只决定“掉落时多醒目”,不作为卖价建议。比 C 档便宜的东西沿用 NeverSink 默认样式。</li>
</ul></body></html>
"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--filter", default="filters/poe2radar.filter")
    ap.add_argument("--out", default="reports/filter-legend.html")
    a = ap.parse_args(argv)
    text = Path(a.filter).read_text(encoding="utf-8")
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    m = re.search(r"^# prices: (.+)$", text, re.M)
    out.write_text(render(text, m.group(1) if m else "无"), encoding="utf-8")   # 同样的输入 → 同样的字节,避免工作流互相冲突
    print(f"已写入 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
