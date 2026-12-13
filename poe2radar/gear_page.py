"""装备页:data/gear/latest.json → reports/gear/index.html(单文件、离线、每次覆盖)。
上半部分仿 PoB 装备栏;下半部分按优先级列“下一步要换的”。"""
from html import escape
from pathlib import Path
from typing import Dict, List
from urllib.parse import quote

from poe2radar.gear import SLOTS

AREA = {"Weapon 1": "w1", "Weapon 2": "w2", "Helmet": "hel", "Body Armour": "body", "Gloves": "glo",
        "Boots": "boo", "Amulet": "amu", "Ring 1": "r1", "Ring 2": "r2", "Belt": "belt",
        "Flask 1": "f1", "Flask 2": "f2", "Charm 1": "c1", "Charm 2": "c2", "Charm 3": "c3"}
WAY = {"buy": "买", "craft": "做", "drop": "打"}
CSS = """body{font:14px/1.5 -apple-system,"PingFang SC",sans-serif;background:#15120f;color:#e8e0d0;margin:24px}
h1{font-size:20px}h2{font-size:16px;margin-top:28px}.muted{color:#9a8f7c}
.grid{display:grid;gap:8px;grid-template-columns:repeat(5,150px);grid-template-areas:
"w1 hel . . w2" "w1 body amu . w2" "r1 body r2 . ." "glo belt boo . ." "f1 f2 c1 c2 c3"}
.slot{background:#221c16;border:1px solid #4a3e30;border-radius:6px;padding:8px;min-height:64px}
.slot.t{border-color:#5ef08a}.slot b{display:block;font-size:12px;color:#c9a96e}
.RARE{color:#f0e46e}.UNIQUE{color:#e28034}.MAGIC{color:#8fb4ff}
table{border-collapse:collapse;margin:6px 0}td,th{border:1px solid #3a3026;padding:4px 8px;text-align:left}
.card{background:#1d1813;border:1px solid #3a3026;border-radius:6px;padding:12px;margin:10px 0}"""


def _e(x) -> str:
    return escape(str(x)) if x is not None else "—"


def _slot_cell(slot: str, it: Dict, targeted: bool) -> str:
    cls = "slot t" if targeted else "slot"
    body = (f'<span class="{_e(it.get("rarity"))}">{_e(it.get("name"))}</span><br>'
            f'<span class="muted">{_e(it.get("base"))} · 物品等级 {_e(it.get("ilvl"))}</span>') if it else '<span class="muted">空</span>'
    return f'<div class="{cls}" style="grid-area:{AREA[slot]}"><b>{_e(slot)}</b>{body}</div>'


def _mods_table(mods: List[Dict]) -> str:
    out = ["<table><tr><th>指标</th><th>繁中</th><th>要求</th><th>该档范围</th><th>要求物品等级</th><th>当前</th></tr>"]
    for m in mods:
        k = next((x for x in m["tiers"] if f'T{x["tier"]}' == m["need"]), None)
        rng = f'{k["min"]}–{k["max"]}' if k else "—"
        cur = f'当前 {m["current"]:g}' if m.get("current") is not None else "当前没有"
        out.append(f'<tr><td>{_e(m["trade_text"])}</td><td>{_e(m.get("zh"))}</td><td>{_e(m["need"])}</td>'
                   f'<td>{rng}</td><td>{_e(m["need_level"])}</td><td>{cur}</td></tr>')
    out.append("</table>")
    return "".join(out)


def _target(t: Dict, trade_url: str = "") -> str:
    out = [f'<div class="card"><h3>{_e(t["slot"])} · 优先级 {_e(t["priority"])}</h3>',
           f'<p>{_e(t.get("note"))} <span class="muted">(依据:{_e(t.get("evidence"))})</span></p>']
    for c in t.get("classes") or []:
        out.append(f'<p><b>任何{_e(c["zh"])}</b>({_e(c["class"])},不挑底子) · <b>物品等级 ≥ {c["ilvl_min"]}</b> · '
                   f'参考价:需人工查价</p>')
        out.append(_mods_table(c["mods"]))
    for b in t["bases"]:
        price = (f'参考价:白板快卖 {b["price"]["white_qf_div"]:.2f} Div({_e(b["price"]["source"])})'
                 if b.get("price") else "参考价:需人工查价(交易网站按下面条件搜)"
                 + (f' <a href="{_e(trade_url)}">打开交易网站</a>' if trade_url else ""))
        out.append(f'<p><b>{_e(b["base"])}</b>({_e(b.get("zh"))}) · <b>物品等级 ≥ {b["ilvl_min"]}</b> · {price}</p>')
        out.append(_mods_table(b["mods"]))
    acq = "".join(f'<li>{WAY.get(a["way"], a["way"])}:{_e(a.get("note"))} <span class="muted">({_e(a.get("evidence"))})</span></li>'
                  for a in t.get("acquire") or [])
    out.append(f"<p>获取途径:</p><ul>{acq}</ul></div>")
    return "".join(out)


def render(latest: Dict) -> str:
    b = latest.get("build") or {}
    cur = latest.get("current") or {}
    targeted = {t["slot"] for t in latest.get("targets") or []}
    cells = "".join(_slot_cell(s, cur.get(s), s in targeted) for s in SLOTS)
    lg = b.get("league")
    trade_url = "https://www.pathofexile.com/trade2/search/poe2" + (f"/{quote(str(lg), safe='')}" if lg else "")
    targets = "".join(_target(t, trade_url) for t in latest.get("targets") or []) or '<p class="muted">还没有目标(等 Duet 写 strategy/gear_targets.yaml)</p>'
    book = ";".join(f"{k} {v}" for k, v in sorted((latest.get("book") or {}).items()))
    return (f'<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8"><title>我的装备</title><style>{CSS}</style></head><body>'
            f'<h1>{_e(b.get("character"))} · {_e(b.get("class"))}/{_e(b.get("ascendancy"))} · 等级 {_e(b.get("level"))}</h1>'
            f'<p class="muted">目标更新:{_e(latest.get("updated"))} · 数据版本:{_e(book)} · 绿框 = 有升级目标</p>'
            f'<h2>当前装备</h2><div class="grid">{cells}</div><h2>下一步要换的</h2>{targets}</body></html>\n')


def write_page(latest: Dict, path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(latest), encoding="utf-8")
