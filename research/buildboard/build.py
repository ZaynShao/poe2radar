"""配装板生成器:读方案文件,把每一整套(装备 + 技能 + 天赋)载入本机模拟引擎计算,画成自包含 HTML。

用法(在仓库根目录,先按 README 设好自己的引擎后台进程环境变量):
  python research/buildboard/build.py --plan research/buildboard/plan-2026-12-16.yaml \
      --out docs/research/2026-12-16-配装板.html [--sims data/research/sims] [--no-archive]

只读:角色快照、market 存档、说明书数据、繁中对照表、引擎的天赋树数据。只写:--out 的页面和 --sims 下的整套模拟存档。
不访问网络,不调用 pob4agents 的交易 / 价格 / 推荐命令。
"""
import argparse
import copy
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import deque
from pathlib import Path
from typing import Dict, List, Optional

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent))

import engine as E  # noqa: E402
import luatable  # noqa: E402
from poe2radar import book_db, pobxml, simulate  # noqa: E402

TREE_LUA = Path(os.environ.get("POB2_ENGINE_DIR", str(Path.home() / ".local/share/pob4agents2/engine"))) / "PoE2/TreeData/1_0/tree.lua"
SLOTS = ["Weapon 1", "Weapon 2", "Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Ring 1", "Ring 2", "Belt",
         "Flask 1", "Flask 2", "Charm 1", "Charm 2", "Charm 3"]
SLOT_ZH = {"Weapon 1": "主手", "Weapon 2": "副手", "Helmet": "头", "Body Armour": "胸", "Gloves": "手套", "Boots": "鞋",
           "Amulet": "项链", "Ring 1": "戒指 1", "Ring 2": "戒指 2", "Belt": "腰带", "Flask 1": "生命药剂", "Flask 2": "魔力药剂",
           "Charm 1": "护符 1", "Charm 2": "护符 2", "Charm 3": "护符 3"}
WARN_ZH = [
    (r"do not meet the Strength requirement of your total Strength support", "力量不够:力量系辅助宝石合计的力量需求没满足"),
    (r"do not meet the (\w+) requirement of (.+)", lambda m: "属性不够:%s 的 %s 需求没满足" % (m.group(2), {"Strength": "力量", "Dexterity": "敏捷", "Intelligence": "智力"}.get(m.group(1), m.group(1)))),
    (r"unreserved Spirit is negative", "精魂不够:引擎算出的未保留精魂为负(引擎没计任务奖励的精魂)"),
    (r"too many gem groups.*Max allowed is (\d+).*You have (\d+)", lambda m: "技能组超限:引擎数到 %s 组,上限 %s(导入补回的重复组也被算进去了)" % (m.group(2), m.group(1))),
]


# ---------- 繁中 ----------
class Zh:
    def __init__(self, repo: Path):
        z = json.loads((repo / "data/ref/zh-Hant.json").read_text(encoding="utf-8"))
        self.stats = {}
        for table in (z.get("stats") or {}, z.get("stats_multi") or {}):
            for en, v in table.items():
                self.stats[en.lower()] = v["zh"]
        db = book_db.load_db(repo / "data/ref/book") or {}
        self.bases = {k: v.get("zh") for k, v in (db.get("bases") or {}).items()}
        self.gems = {k: v for k, v in (db.get("gems") or {}).items()}
        self.uniques = db.get("uniques") or {}

    _NUM = re.compile(r"[+-]?\d+(?:\.\d+)?")

    def mod(self, line: str) -> Optional[str]:
        nums = self._NUM.findall(line)
        for neg, text in ((False, line), (True, line.replace("reduced", "increased").replace("less", "more"))):
            tpl = self._NUM.sub("#", text).lower()
            hit = self.stats.get(tpl)
            if not hit:
                continue
            cands = [z for z, is_neg in hit if is_neg == neg] or ([z for z, _ in hit] if not neg else [])
            if not cands:
                continue
            out = cands[0]
            for n in nums:
                out = out.replace("#", n, 1)
            return out
        return None

    def gem(self, name: str) -> Dict:
        g = self.gems.get(name) or {}
        return {"zh": g.get("zh"), "color": g.get("color"), "type": g.get("type")}


# ---------- 物品文字 ----------
_HDR = re.compile(r"^(Unique ID|Item Level|Quality|Sockets|Rune|LevelReq|Implicits|Charm Slots|Evasion|Energy Shield|Armour|Spirit|Radius|Limited to|Variant|Selected Variant|League|Source|Crafted|Prefix|Suffix|Catalyst|CatalystQuality|Talisman Tier)\s*:\s*(.*)$")
_TAG = re.compile(r"\{([a-zA-Z:,0-9_ ]+)\}")


def parse_item(text: str, zh: Zh) -> Dict:
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    rarity = "NORMAL"
    if lines and lines[0].startswith("Rarity:"):
        rarity = lines.pop(0).split(":", 1)[1].strip().upper()
    hdr_at = next((i for i, ln in enumerate(lines) if _HDR.match(ln)), len(lines))
    names = lines[:hdr_at]
    name = names[0] if names else ""
    base = names[1] if len(names) > 1 else names[0] if names else ""
    out = {"rarity": rarity, "name": name, "base": base, "ilvl": None, "quality": None, "runes": [], "mods": []}
    n_impl = 0
    body: List[str] = []
    for ln in lines[hdr_at:]:
        m = _HDR.match(ln)
        if m and not body:
            k, v = m.group(1), m.group(2)
            if k == "Item Level":
                out["ilvl"] = int(re.sub(r"\D", "", v) or 0)
            elif k == "Quality":
                out["quality"] = v
            elif k == "Rune":
                out["runes"].append(v)
            elif k == "Implicits":
                n_impl = int(v or 0)
            continue
        body.append(ln)
    merged: List[str] = []
    for ln in body:
        if merged and (merged[-1].endswith(" on") or ln.startswith("Hit equal to")):
            merged[-1] = merged[-1] + " " + ln
        else:
            merged.append(ln)
    # PoB 把符文 / 附魔行也算进 Implicits 的计数
    for i, ln in enumerate(merged):
        tags = _TAG.findall(ln)
        clean = _TAG.sub("", ln).strip()
        kind = "implicit" if i < n_impl else "explicit"
        if any(t in ("rune", "enchant") for t in tags) or clean.startswith("Bonded:"):
            kind = "rune"
        flags = [t for t in tags if t in ("fractured", "desecrated", "crafted")]
        out["mods"].append({"en": clean, "zh": zh.mod(clean), "kind": kind, "flags": flags})
    if rarity in ("MAGIC", "NORMAL"):
        # 魔法装的名字里带底子;药剂和护符只显示名字
        out["base_zh"] = None
    else:
        out["base_zh"] = zh.bases.get(base)
    u = zh.uniques.get(name)
    if u:
        out["name_zh"] = u.get("zh")
    return out


def slot_item_text(root: ET.Element, slot: str) -> Optional[str]:
    items = root.find("Items")
    sid = None
    for s in items.iter("Slot"):
        if s.get("name") == slot:
            sid = s.get("itemId")
    if not sid or sid == "0":
        return None
    for it in items.findall("Item"):
        if it.get("id") == sid:
            return (it.text or "").strip()
    return None


# ---------- 天赋树数据 ----------
def load_tree() -> Dict:
    t = luatable.parse(TREE_LUA.read_text(encoding="utf-8"))
    c = t["constants"]
    radii = luatable.as_list(c["orbitRadii"])
    angles = [luatable.as_list(a) for a in luatable.as_list(c["orbitAnglesByOrbit"])]
    groups = t["groups"]
    import math
    nodes, raw = {}, t["nodes"]
    for nid, n in raw.items():
        g = groups.get(n.get("group"))
        if not g:
            continue
        ang = angles[n["orbit"]][n["orbitIndex"]]
        r = radii[n["orbit"]]
        x = g["x"] + math.sin(ang) * r
        y = g["y"] - math.cos(ang) * r
        if n.get("classesStart"):
            typ = "c"
        elif n.get("isKeystone"):
            typ = "k"
        elif n.get("isNotable"):
            typ = "n"
        elif n.get("isJewelSocket"):
            typ = "j"
        elif n.get("isAttribute"):
            typ = "a"
        else:
            typ = "s"
        nodes[nid] = {"x": round(x, 1), "y": round(y, 1), "t": typ, "name": n.get("name") or "",
                      "stats": luatable.as_list(n.get("stats") or {}), "asc": n.get("ascendancyName"),
                      "ascStart": bool(n.get("isAscendancyStart"))}
    edges, seen = [], set()
    for nid, n in raw.items():
        for cn in luatable.as_list(n.get("connections") or {}):
            a, b = nid, cn["id"]
            if a not in nodes or b not in nodes:
                continue
            key = (min(a, b), max(a, b))
            if key in seen:
                continue
            seen.add(key)
            edges.append([a, b, cn.get("orbit") or 0])
    adj: Dict[int, List[int]] = {}
    for a, b, _ in edges:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    return {"nodes": nodes, "edges": edges, "radii": radii, "adj": adj}


def order_new_nodes(tree: Dict, allocated: List[int], new: List[int]) -> List[int]:
    """把一步里的节点按“从已点的往外”排好;连不上就报错。"""
    have, todo, out = set(allocated), set(new), []
    while todo:
        nxt = sorted(n for n in todo if any(m in have for m in tree["adj"].get(n, [])))
        if not nxt:
            raise ValueError("这些天赋和已点的不相连: %s" % sorted(todo))
        n = nxt[0]
        out.append(n)
        have.add(n)
        todo.remove(n)
    return out


# ---------- 组装 ----------
def resolve_items(lo: Dict, repo: Path) -> Dict:
    out = {}
    for slot, it in (lo.get("items") or {}).items():
        it = dict(it)
        ref = it.get("ref")
        if ref:
            arch = json.loads((repo / "data/research/market" / (ref["archive"] + ".json")).read_text(encoding="utf-8"))
            row = next(r for r in arch["rows"] if r["name"] == ref["name"] and r["base"] == ref["base"])
            it["text"] = row["text"]
            it["price"] = row["price"]
            it["src"] = "market %s(取样 %s)" % (ref["archive"], arch["ts"][:16].replace("T", " ") + " UTC")
        out[slot] = it
    return out


def describe_skills(root: ET.Element, base_root: ET.Element, plan: Dict, lo: Dict, zh: Zh) -> List[Dict]:
    def groups(r):
        out = {}
        for g in E._skill_groups(r):
            gems = g.findall("Gem")
            nm = gems[0].get("nameSpec")
            if not nm or nm in out:
                continue
            out[nm] = {"level": int(gems[0].get("level") or 0), "supports": [x.get("nameSpec") for x in gems[1:]]}
        return out
    cur, was = groups(root), groups(base_root)
    order = list(plan.get("main_skills") or []) + [k for k in list(cur) + list(was) if k not in (plan.get("main_skills") or [])]
    seen, res = set(), []
    for nm in order:
        if nm in seen:
            continue
        seen.add(nm)
        c, w = cur.get(nm), was.get(nm)
        g = {"name": nm, "role": (plan.get("roles") or {}).get(nm, ""), "main": nm in (plan.get("main_skills") or []), **zh.gem(nm)}
        if c is None:
            g.update({"tag": "drop", "level": w["level"], "supports": [{"name": s, "tag": "keep", **zh.gem(s)} for s in w["supports"]]})
        else:
            g["level"] = c["level"]
            g["tag"] = "add" if w is None else "keep"
            if w and w["level"] != c["level"]:
                g["level_was"] = w["level"]
            sup = []
            for s in c["supports"]:
                sup.append({"name": s, "tag": "keep" if (w and s in w["supports"]) else "add", **zh.gem(s)})
            for s in (w["supports"] if w else []):
                if s not in c["supports"]:
                    sup.append({"name": s, "tag": "drop", **zh.gem(s)})
            g["supports"] = sup
        for s in g["supports"]:
            s["note"] = (plan.get("gem_notes") or {}).get(s["name"])
        g["flag"] = (lo.get("flags") or {}).get(nm)
        res.append(g)
    for k in lo.get("kb_only") or []:
        res.append({"name": k["name"], "role": "按知识库 · 引擎不算", "tag": "kb", "level": None, "supports": [], "flag": k.get("note"), **zh.gem(k["name"])})
    return res


def zh_warnings(ws: List[str]) -> List[str]:
    out = []
    for w in ws:
        if "RED-TEXT" in w:
            continue
        for pat, rep in WARN_ZH:
            m = re.search(pat, w)
            if m:
                w = rep(m) if callable(rep) else rep
                break
        if w not in out:
            out.append(w)
    return out


def pick_stats(m: Dict, plan: Dict) -> Dict:
    sk0 = plan["main_skills"][0]
    b = m[sk0]["boss"]
    out = {"dps": {sk: {c: round(v["CombinedDPS"], 1) for c, v in d.items()} for sk, d in m.items()},
           "life": b["Life"], "mana": b["Mana"], "es": b["EnergyShield"], "armour": b["Armour"], "evasion": b["Evasion"],
           "ehp": round(b["TotalEHP"]), "ehp_normal": round(m[sk0]["normal"]["TotalEHP"]),
           "spirit": b["Spirit"], "spirit_free": b["SpiritUnreserved"],
           "res_raw": {k: b[k + "Resist"] + 60 for k in ("Fire", "Cold", "Lightning")}, "chaos_res": b["ChaosResist"],
           "attr": {"Str": b["Str"], "Dex": b["Dex"], "Int": b["Int"]}, "hit": b["HitChance"], "crit": round(b["CritChance"], 1),
           "speed": {sk: round(d["boss"]["Speed"], 2) for sk, d in m.items()},
           "mana_cost": {sk: d["boss"]["ManaCost"] for sk, d in m.items()}, "mana_regen": b["ManaRegenRecovery"],
           "mana_per_sec": {sk: round(d["boss"]["ManaCost"] * d["boss"]["Speed"], 1) for sk, d in m.items()},
           "warnings": zh_warnings([w for d in m.values() for v in d.values() for w in v["warnings"]])}
    return out


def build(plan_path: Path, repo: Path, sims_dir: Optional[Path]) -> Dict:
    plan = yaml.safe_load(plan_path.read_text(encoding="utf-8"))
    meta = json.loads((repo / plan["build"]).read_text(encoding="utf-8"))
    base_xml = pobxml.decode(meta["pob_code"])
    base_root = ET.fromstring(base_xml)
    zh = Zh(repo)
    tree = load_tree()
    base_alloc = E.allocated(base_root)
    base_attr = E.attr_overrides(base_root)
    data = {"title": plan["title"], "date": plan["date"],
            "meta": {"level": meta["level"], "league": meta["league"], "fetched_at": meta["fetched_at"],
                     "class": "暗影 · 刺客(Assassin)", "engine": "pob4agents 0.2.8 / PoB2 0.26.0(游戏 1.0.0)"},
            "loadouts": []}
    for lo in plan["loadouts"]:
        lo = dict(lo)
        lo["items"] = resolve_items(lo, repo)
        steps = (lo.get("tree") or {}).get("steps") or []
        new_nodes, attrs, alloc_now, step_out, order = [], {}, list(base_alloc), [], 0
        for st in steps:
            seq = order_new_nodes(tree, alloc_now, [int(n) for n in st["nodes"]])
            alloc_now += seq
            new_nodes += seq
            attrs.update({int(k): v for k, v in (st.get("attrs") or {}).items()})
            step_out.append({"title": st["title"], "zh": st.get("zh"), "note": st.get("note"), "nodes": seq,
                             "from": order + 1, "to": order + len(seq)})
            order += len(seq)
        sim_lo = dict(lo)
        sim_lo["tree"] = {"nodes": new_nodes, "attrs": attrs}
        root = E.apply_loadout(base_xml, sim_lo)
        m = E.measure(root, tuple(plan["main_skills"]), lo.get("extra_conf"))
        stats = pick_stats(m, plan)
        items = {}
        for slot in SLOTS:
            text = slot_item_text(root, slot)
            spec_it = lo["items"].get(slot) or {}
            if text is None:
                items[slot] = None
                continue
            it = parse_item(text, zh)
            it["slot_zh"] = SLOT_ZH[slot]
            changed = slot_item_text(base_root, slot) != text
            it["tag"] = spec_it.get("tag", "keep") if changed else "keep"
            it["note"] = spec_it.get("note")
            it["title"] = spec_it.get("title")
            it["price"] = spec_it.get("price")
            it["src"] = spec_it.get("src")
            if changed:
                it["was"] = parse_item(slot_item_text(base_root, slot) or "", zh)
            items[slot] = it
        rec_id = None
        if sims_dir is not None:
            rec = {"id": "", "date": plan["date"], "kind": "loadout", "label": "配装板整套:%s%s" % (lo["stage"], "·" + lo["variant"] if lo.get("variant") else ""),
                   "note": lo.get("blurb", ""), "loadout_id": lo["id"], "level": lo["level"],
                   "items": {s: {"tag": v.get("tag"), "text": v.get("text"), "price": v.get("price"), "src": v.get("src")} for s, v in lo["items"].items()},
                   "skills": lo.get("skills") or [], "add_groups": lo.get("add_groups") or [], "drop_groups": lo.get("drop_groups") or [],
                   "tree": {"nodes": new_nodes, "attrs": {str(k): v for k, v in attrs.items()}},
                   "results": {sk: {c: {k: v[k] for k in E.STAT_KEYS} for c, v in d.items()} for sk, d in m.items()},
                   "warnings": stats["warnings"],
                   "build": simulate.build_block(meta["pob_code"], {"source": plan["build"], "fetched_at": meta["fetched_at"], "character_level": meta["level"]}),
                   "pob2Version": "0.26.0+dev.3d6df1a66009", "cli": "pob4agents 0.2.8", "gamePatch": "1.0.0", "tool": "pob4agents",
                   "caveats": ["整套同时生效的结果,不是单项相加", "引擎未计月神强化、日蚀、Shade 冲刺、捷的爆炸、裂碎刺刃;任务奖励未计", "目标件是按说明书档位中值构造的,不是市场上的具体物品"]}
            rec_id = simulate.write_record(rec, sims_dir, plan["date"])["id"]
        data["loadouts"].append({
            "id": lo["id"], "stage": lo["stage"], "variant": lo.get("variant") or "", "recommended": bool(lo.get("recommended")),
            "level": lo["level"], "blurb": lo.get("blurb"), "stats": stats, "items": items, "sim_id": rec_id,
            "skills": describe_skills(root, base_root, plan, lo, zh),
            "tree": {"new": new_nodes, "attrs": {str(k): v for k, v in attrs.items()}, "steps": step_out,
                     "caveat": (lo.get("tree") or {}).get("caveat")}})
        print("算完", lo["id"], stats["dps"], "生命", stats["life"], "抗性", stats["res_raw"], "属性", stats["attr"], stats["warnings"], flush=True)
    asc_name = "Assassin"
    data["tree"] = {
        "nodes": {str(k): [v["x"], v["y"], v["t"], v["name"], " / ".join(v["stats"])] for k, v in tree["nodes"].items() if not v["asc"]},
        "edges": [e for e in tree["edges"] if not tree["nodes"][e[0]]["asc"] and not tree["nodes"][e[1]]["asc"]],
        "radii": tree["radii"], "alloc": [n for n in base_alloc if not tree["nodes"][n]["asc"]],
        "attrs": {str(k): v for k, v in base_attr.items()}}
    nxt = {x["name"]: x.get("note") for x in plan.get("asc_next") or []}
    data["asc"] = {"name": asc_name, "next": list(nxt), "notes": nxt, "nodes": [
        {"id": k, "name": v["name"], "stats": v["stats"], "notable": v["t"] == "n", "alloc": k in base_alloc}
        for k, v in sorted(tree["nodes"].items(), key=lambda kv: (kv[1]["t"] != "n", kv[1]["name"])) if v["asc"] == asc_name and not v["ascStart"]]}
    return data


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sims", default="data/research/sims")
    ap.add_argument("--no-archive", action="store_true", help="不写整套模拟存档(调试用)")
    ap.add_argument("--data-out", default=None, help="另存一份页面数据 JSON(调试用)")
    a = ap.parse_args(argv)
    repo = Path.cwd()
    data = build(Path(a.plan), repo, None if a.no_archive else Path(a.sims))
    if a.data_out:
        Path(a.data_out).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tpl = (HERE / "template.html").read_text(encoding="utf-8")
    html = tpl.replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    Path(a.out).write_text(html, encoding="utf-8")
    print("已写", a.out, len(html))
    return 0


if __name__ == "__main__":
    sys.exit(main())
