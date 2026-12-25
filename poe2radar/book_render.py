"""说明书:资料库 → docs/book/*.md(程序生成页;机制.md、维护.md 人工维护,不在这里)。"""
from typing import Dict, List

from poe2radar.book_db import group_tiers

MANUAL_PAGES = ("机制.md", "维护.md")
GEN_NOTE = "> 程序生成(`python -m poe2radar.book refresh`),不要手改。数据版本:{v}\n"


def _v(db: Dict) -> str:
    s = db.get("sources") or {}
    return ";".join(f"{k} {s[k]}" for k in sorted(s)) or "未知"


def _c(x) -> str:
    if x is None or x == "":
        return "—"
    return str(x).replace("|", "\\|").replace("\n", "<br>")


def _row(cells: List) -> str:
    return "| " + " | ".join(_c(c) for c in cells) + " |"


def _weight(w) -> str:
    return str(w) if w else "未知"


def _req(r: Dict) -> str:
    return " ".join(f"{k} {r[k]}" for k in sorted(r)) if r else ""


def _props(p: Dict) -> str:
    parts = []
    for k in sorted(p):
        v = p[k]
        parts.append(f"{k} {v['min']}-{v['max']}" if isinstance(v, dict) else f"{k} {v}")
    return " ".join(parts)


def _class_page(db: Dict, cls: str, pids: List[str]) -> str:
    out = [f"# {cls}(装备底子与词缀)", "", GEN_NOTE.format(v=_v(db)), "## 底子", "",
           _row(["底子", "繁中", "掉落等级", "需求", "基础属性", "固有词条", "词缀池"]), "|---|---|---|---|---|---|---|"]
    names = sorted(n for n, b in db["bases"].items() if b["class"] == cls)
    for n in names:
        b = db["bases"][n]
        out.append(_row([n, b["zh"], b["drop_level"], _req(b["req"]), _props(b["props"]),
                         "<br>".join(b["implicits"]), b["pool"]]))
    for pid in pids:
        p = db["pools"][pid]
        out += ["", f"## 词缀池 {pid}", "", "适用底子:" + "、".join(p["bases"])]
        for affix, label in (("prefix", "前缀"), ("suffix", "后缀")):
            out += ["", f"### {label}"]
            for group in sorted(p[affix]):
                tiers = group_tiers(db, pid, affix, group)
                top = db["mods"][tiers[0]["mod"]]
                head = top["trade_text"] or top["text"]
                out += ["", f"#### {group}:{head}(交易网站 {', '.join(top['trade']) or '无'};繁中 {top['zh'] or '无'})",
                        "", _row(["档", "名称", "物品等级", "数值", "权重"]), "|---|---|---|---|---|"]
                for t in tiers:
                    out.append(_row([f"T{t['tier']}", t["name"], t["level"], t["text"], _weight(t["weight"])]))
    return "\n".join(out) + "\n"


def _items_page(db: Dict) -> str:
    out = ["# 通货道具(通货、精华、预兆、符文等)", "", GEN_NOTE.format(v=_v(db)),
           "用法规则(怎么做装)见 [机制.md](机制.md)。", ""]
    by_cls: Dict[str, List[str]] = {}
    for n, it in db["items"].items():
        by_cls.setdefault(it["class"] or "未分类", []).append(n)
    for cls in sorted(by_cls):
        out += [f"## {cls}", "", _row(["名称", "繁中", "说明", "用法", "堆叠"]), "|---|---|---|---|---|"]
        for n in sorted(by_cls[cls]):
            it = db["items"][n]
            out.append(_row([n, it["zh"], it["description"], it["directions"], it["stack"]]))
        out.append("")
    return "\n".join(out)


def _uniques_page(db: Dict, cat: str) -> str:
    out = [f"# 传奇装备:{cat}", "", GEN_NOTE.format(v=_v(db)),
           "注意:本期没有传奇词条文字的数据源(见数据说明卡),这里只有名字和底子。", "",
           _row(["名称", "繁中", "底子", "底子繁中"]), "|---|---|---|---|"]
    for n in sorted(k for k, u in db["uniques"].items() if u["category"] == cat):
        u = db["uniques"][n]
        out.append(_row([n, u["zh"], u["base"], u["base_zh"]]))
    return "\n".join(out) + "\n"


def _gems_page(db: Dict) -> str:
    out = ["# 技能宝石", "", GEN_NOTE.format(v=_v(db)),
           _row(["名称", "繁中", "类型", "颜色", "标签", "属性偏向", "辅助说明"]), "|---|---|---|---|---|---|---|"]
    for n in sorted(db["gems"]):
        g = db["gems"][n]
        attr = " ".join(f"{k} {v}" for k, v in sorted((g["attr"] or {}).items()) if v)
        out.append(_row([n, g["zh"], g["type"], g["color"], ", ".join(g["tags"]), attr, g["support_text"]]))
    return "\n".join(out) + "\n"


CARD_PITFALLS = """## 已知的坑(下判断前必读)
- **权重**:只来自 Craft of Exile 的社区估计;其中占位值(0/1)和各底子不一致的一律显示“未知”,**不能用于算概率**。RePoE 的 spawn_weights 只有 0/1,表示能否出现,不是概率。
- **分档**:T1 = 同一词缀组里物品等级要求最高的一档;不同词缀池(力量/敏捷/智力等底子)分档可能不同,先确认底子属于哪个池。
- **数值**:是该档的随机范围;品质、符文、腐化、混合词缀会让实际数值落在范围外,工具会提示“不在任何档的范围内”。
- **传奇装备**:没有词条文字数据源(RePoE 的 uniques 只有名字,poe.ninja 赛季间无数据),只给名字与底子。
- **繁中**:来自 EE2 固定版本;上游仍未提供繁中名的条目保持缺失(显示“—”)。
- **交易编号的过渡做法(2026-12-13 起)**:RePoE 自带的词条翻译把本地词缀(底子自身的护甲、闪避、护盾等)指到全局编号,所以交易网站编号改用 PoB2 dev 的 1.0 英文词条表(钉在一个提交上)与交易网站文字唯一匹配,对不上的才用 RePoE 0.5.5.10 的翻译表或 1.0 词缀文字;同文字对上多个编号的不猜,这些词缀暂时没有交易编号。做法见 `scripts/book_interim/README.md`。
- **权重的版本**:2026-12-18 起是 Craft of Exile 的 1.0.0 数据;1.0.1 新增或改过的词缀,权重可能还没跟上。
- **做装规则**:不在本资料库里,见 机制.md(人工整理,每条标实测/传说与版本)。
"""


def _card(db: Dict) -> str:
    s, cov = db.get("sources") or {}, db["coverage"]
    out = ["# 数据说明卡", "", GEN_NOTE.format(v=_v(db)), "## 数据源与版本", "",
           _row(["数据源", "版本", "提供什么"]), "|---|---|---|"]
    what = {"repoe": "RePoE(poe2db 背后的游戏数据):底子、词缀分档、宝石、通货说明;版本是游戏版本号",
            "coe": "Craft of Exile:词缀权重(社区估计);版本是其数据文件时间戳",
            "ee2": "Exiled Exchange 2:繁中名;版本是发布标签",
            "trade2": "交易网站元数据(data/ref/):可交易物品清单、交易网站编号;版本是文件哈希"}
    for k in sorted(what):
        out.append(_row([k, s.get(k), what[k]]))
    out += ["", "## 字段含义", "",
            "- 词缀:`level` 物品等级要求;`text` 该档数值范围;`trade` 交易网站编号;`zh` 繁中写法;`weight` 权重或未知",
            "- 底子:`req` 穿戴需求;`props` 基础属性;`implicits` 固有词条;`pool` 所属词缀池", "",
            CARD_PITFALLS, "## 覆盖率(对不上的比例)", "", _row(["项", "比例"]), "|---|---|"]
    for k in sorted(cov):
        if k != "counts":
            out.append(_row([k, cov[k]]))
    out += ["", "数量:" + ",".join(f"{k} {v}" for k, v in sorted(cov["counts"].items()))]
    return "\n".join(out) + "\n"


def _index(db: Dict, pages: List[str]) -> str:
    out = ["# PoE2 说明书", "", GEN_NOTE.format(v=_v(db)),
           "先读 [数据说明卡.md](数据说明卡.md)(已知的坑)和 [机制.md](机制.md)(做装规则)。更新与测试见 [维护.md](维护.md)。", "",
           "## 怎么查", "",
           "- 能运行程序时:`python -m poe2radar.ask <工具> ...`(在仓库根目录),工具:`lookup` 这是什么、`tier` 词缀几档、"
           "`base_mods` 底子能出什么、`which_bases` 哪些底子能出这条词缀、`diff` 补丁改了什么、`appraise` 单件查价、`digest` 每日摘要。",
           "- 本机 agent 也可通过 MCP 服务 `poe2radar` 调同样的工具。",
           "- 不能运行程序时:在下面的页面里按英文名、繁中名或交易网站编号搜索。", "", "## 页面", ""]
    for p in sorted(pages):
        out.append(f"- [{p}]({p.replace(' ', '%20')})")
    return "\n".join(out) + "\n"


def render_all(db: Dict) -> Dict[str, str]:
    pages: Dict[str, str] = {}
    by_class: Dict[str, List[str]] = {}
    for pid in sorted(db["pools"]):
        by_class.setdefault(db["pools"][pid]["class"], []).append(pid)
    for cls, pids in sorted(by_class.items()):
        pages[f"装备/{cls}.md"] = _class_page(db, cls, pids)
    pages["通货道具.md"] = _items_page(db)
    for cat in sorted({u["category"] for u in db["uniques"].values()}):
        pages[f"传奇/{cat}.md"] = _uniques_page(db, cat)
    pages["宝石.md"] = _gems_page(db)
    pages["数据说明卡.md"] = _card(db)
    pages["README.md"] = _index(db, list(pages) + list(MANUAL_PAGES))
    return pages
