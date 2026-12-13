# poe2radar/gear.py
"""装备门槛:目标清单(strategy/gear_targets.yaml,Duet 维护)+ 当前装备(PoB)+ 说明书 → data/gear/latest.json。

只算不想:门槛 = 所需各词缀达到要求档位的物品等级要求的最大值;价格只引用 active 白装底子模板(G3),
没有就留空,由页面写“需人工查价”。不调用交易网站任何接口。
槽位写 bases(指定底子,进过滤器“我的装备”)或 classes(该品类任何底子,如 Ring、Boots;不挑底子,所以不进过滤器)。
mods 每条是单一词条 {stat, min_tier|min_value},或 {any_of: [单一词条, ...]}(任一条达标即可,用于“抗性任一”这类门槛)。
用法:python -m poe2radar.gear [--targets strategy/gear_targets.yaml] [--out data/gear/latest.json]
                              [--page reports/gear/index.html|none]
"""
import argparse
import base64
import json
import re
import sys
import zlib
from xml.etree import ElementTree as ET
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from poe2radar.book_db import find_base, group_tiers, load_db

WAYS = ("buy", "craft", "drop")
SLOTS = ("Weapon 1", "Weapon 2", "Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Ring 1", "Ring 2",
         "Belt", "Flask 1", "Flask 2", "Charm 1", "Charm 2", "Charm 3")
SLOT_NAMES = SLOTS + ("Weapon 1 Swap", "Weapon 2 Swap")
CLASS_ZH = {"Ring": "戒指", "Amulet": "项链", "Belt": "腰带", "Gloves": "手套", "Boots": "鞋", "Helmet": "头盔",
            "Body Armour": "胸甲", "LifeFlask": "生命药剂", "ManaFlask": "魔力药剂", "Dagger": "匕首"}
NUM = re.compile(r"[+-]?\d+(?:\.\d+)?")
KV = re.compile(r"^[A-Za-z][A-Za-z ]*: ")


def _xml(code: str) -> str:
    return zlib.decompress(base64.urlsafe_b64decode(code + "=" * (-len(code) % 4))).decode("utf-8")


def _parse_item(text: str) -> Dict:
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    rarity = lines[0].split(":", 1)[1].strip() if lines and lines[0].startswith("Rarity:") else None
    names, i = [], 1
    while i < len(lines) and not KV.match(lines[i]):
        names.append(lines[i])
        i += 1
    item = {"rarity": rarity, "name": names[0] if names else None, "base": names[-1] if names else None,
            "ilvl": None, "implicits": [], "explicits": []}
    n_impl = 0
    while i < len(lines) and KV.match(lines[i]):
        k, v = lines[i].split(":", 1)
        if k == "Item Level":
            item["ilvl"] = int(v.strip()) if v.strip().isdigit() else None
        if k == "Implicits":
            n_impl = int(v.strip()) if v.strip().isdigit() else 0
            i += 1
            break
        i += 1
    item["implicits"] = lines[i:i + n_impl]
    item["explicits"] = lines[i + n_impl:]
    return item


def parse_pob(code: str, known_bases: Optional[Iterable[str]] = None) -> Dict[str, Dict]:
    root = ET.fromstring(_xml(code))
    inventory = root if root.tag == "Items" else root.find("Items")
    if inventory is None:
        inventory = root  # also accept legacy flat exports
    items = {}
    for node in inventory.iter("Item"):
        iid = node.get("id")
        if not iid or not iid.isdecimal():
            continue
        it = _parse_item("".join(node.itertext()))
        if it["rarity"] == "MAGIC" and known_bases and it["name"]:
            hit = [b for b in known_bases if b in it["name"]]
            if hit:
                it["base"] = max(hit, key=len)
        items[iid] = it
    scope = root  # legacy exports may place Slot elements beside, not inside, Items
    active = inventory.get("activeItemSet")
    if active:
        scope = next((node for node in inventory.findall("ItemSet") if node.get("id") == active), scope)
    out: Dict[str, Dict] = {}
    # PoB's XML serializer can emit itemId before name (and with other attributes in between).
    for node in scope.iter("Slot"):
        name, iid = node.get("name"), node.get("itemId")
        if name and iid != "0" and iid in items and name not in out:
            out[name] = items[iid]
    return out


def stat_texts(stats_json: Dict) -> Dict[str, str]:
    return {e["id"]: e["text"] for g in stats_json.get("result", []) for e in g.get("entries", [])
            if e.get("type") == "explicit"}


def line_value(line: str, trade_text: str) -> Optional[float]:
    clean = re.sub(r"^\{[^}]*\}", "", line).strip()
    if NUM.sub("#", clean).replace("+#", "#") != trade_text.replace("+#", "#"):
        return None
    m = NUM.search(clean)
    return abs(float(m.group())) if m else None


def _group_for(db: Dict, pid: str, stat: str) -> Optional[Tuple[str, str]]:
    for affix in ("prefix", "suffix"):
        for group, ids in sorted(db["pools"][pid][affix].items()):
            if ids and db["mods"][ids[0]]["trade"] == [stat]:
                return affix, group
    return None


def _tiers(db: Dict, pid: str, stat: str):
    hit = _group_for(db, pid, stat)
    if not hit:
        return None
    return [{"tier": t["tier"], "level": t["level"], "min": abs(t["stats"][0]["min"]), "max": abs(t["stats"][0]["max"])}
            for t in group_tiers(db, pid, hit[0], hit[1])]


def _need(req: Dict, tiers: List[Dict]) -> Tuple[Optional[str], Optional[int], Optional[str]]:
    """→ (显示, 物品等级要求, 错误)"""
    if "min_tier" in req:
        k = req["min_tier"]
        if not isinstance(k, int) or isinstance(k, bool) or k < 1 or k > len(tiers):
            return None, None, f"min_tier {k} 超出 1–{len(tiers)}"
        return f"T{k}", tiers[k - 1]["level"], None
    if "min_value" in req:
        mv = req["min_value"]
        if isinstance(mv, bool) or not isinstance(mv, (int, float)):
            return None, None, f"min_value {mv!r} 不是数字"
        v = abs(float(mv))
        for t in reversed(tiers):
            if max(t["min"], t["max"]) >= v:
                return f"≥{req['min_value']}", t["level"], None
        return None, None, f"min_value {req['min_value']} 超过最高档"
    return None, None, "要写 min_tier 或 min_value"


def class_pools(db: Dict, cls: str) -> List[str]:
    """品类里所有底子的词缀池(按名字排序,去重)。"""
    return sorted({b["pool"] for b in db["bases"].values() if b.get("class") == cls and b.get("pool") in db["pools"]})


def class_pool_for(db: Dict, cls: str, stat: str) -> Optional[str]:
    """品类里第一个能出这条词条的词缀池(同品类各池的分档一样,取一个当代表)。"""
    return next((p for p in class_pools(db, cls) if _group_for(db, p, stat)), None)


def validate_targets(doc: Dict, db: Dict) -> List[str]:
    if doc is None:
        doc = {}
    if not isinstance(doc, dict):
        return ["目标清单顶层必须是对象(含 updated、slots)"]
    slots = doc.get("slots")
    if slots is None:
        slots = []
    if not isinstance(slots, list):
        return ["slots 必须是列表"]
    errs = []
    st = doc.get("stages")
    if st is not None and (not isinstance(st, dict) or not all(isinstance(k, int) and not isinstance(k, bool)
                                                              and isinstance(v, str) for k, v in st.items())):
        errs.append("stages 必须是 {priority 整数: 换装点名字}")
    nt = doc.get("notes")
    if nt is not None and (not isinstance(nt, list) or not all(isinstance(x, str) for x in nt)):
        errs.append("notes 必须是文字列表")
    for i, t in enumerate(slots):
        if not isinstance(t, dict):
            errs.append(f"slots[{i}]: 条目必须是对象")
            continue
        where = f"slots[{i}]({t.get('slot')})"
        if not t.get("slot"):
            errs.append(f"{where}: 缺 slot")
        elif t["slot"] not in SLOT_NAMES:
            errs.append(f"{where}: slot 必须是 PoB 英文槽位名之一 {SLOT_NAMES}")
        p = t.get("priority")
        if p is not None and (not isinstance(p, int) or isinstance(p, bool)):
            errs.append(f"{where}: priority 必须是整数(1 = 最先换)")
        if not t.get("mods"):
            errs.append(f"{where}: mods 至少一条")
        if not str(t.get("evidence") or "").strip():
            errs.append(f"{where}: 缺 evidence(出处 + 日期)")
        acq = t.get("acquire") or []
        if not acq:
            errs.append(f"{where}: acquire 至少一条")
        for a in acq:
            if not isinstance(a, dict):
                errs.append(f"{where}: acquire 条目必须是对象")
                continue
            if a.get("way") not in WAYS:
                errs.append(f"{where}: acquire.way 只能是 {WAYS}")
            if not str(a.get("evidence") or "").strip():
                errs.append(f"{where}: acquire 缺 evidence")
        has_b, has_c = bool(t.get("bases")), bool(t.get("classes"))
        if has_b == has_c:
            errs.append(f"{where}: bases(指定底子)和 classes(整个品类)二选一,必须写其中一个")
        if t.get("shop_base_alone") is not None and not isinstance(t.get("shop_base_alone"), bool):
            errs.append(f"{where}: shop_base_alone 只能是 true / false")
        if t.get("shop_base_alone") and not has_b:
            errs.append(f"{where}: shop_base_alone 只能和 bases 一起用")
        if t.get("in_filter") is not None and not isinstance(t.get("in_filter"), bool):
            errs.append(f"{where}: in_filter 只能是 true / false")
        reqs = []
        for req in t.get("mods") or []:
            if not isinstance(req, dict):
                errs.append(f"{where}: mods 条目必须是对象")
                continue
            if "any_of" in req:
                alts = req["any_of"]
                if not isinstance(alts, list) or len(alts) < 2 or not all(isinstance(a, dict) for a in alts):
                    errs.append(f"{where}: any_of 至少写两条单一词条")
                    continue
                reqs += alts
            else:
                reqs.append(req)
        for b in t.get("bases") or []:
            name = find_base(db, b)
            if not name:
                errs.append(f"{where}: 说明书里没有底子 {b}")
                continue
            pid = db["bases"][name]["pool"]
            for req in reqs:
                tiers = _tiers(db, pid, req.get("stat", ""))
                if tiers is None:
                    errs.append(f"{where}: {name} 出不了 {req.get('stat')}(或它只在混合词缀里,暂不支持)")
                    continue
                _, _, e = _need(req, tiers)
                if e:
                    errs.append(f"{where}: {name} {req.get('stat')}: {e}")
        for c in t.get("classes") or []:
            if not class_pools(db, c):
                errs.append(f"{where}: 说明书里没有品类 {c}(写说明书的英文品类名,如 Ring、Body Armour、LifeFlask)")
                continue
            for req in reqs:
                pid = class_pool_for(db, c, req.get("stat", ""))
                if pid is None:
                    errs.append(f"{where}: {c} 品类的底子都出不了 {req.get('stat')}(或它只在混合词缀里,暂不支持)")
                    continue
                _, _, e = _need(req, _tiers(db, pid, req["stat"]))
                if e:
                    errs.append(f"{where}: {c} {req.get('stat')}: {e}")
    return errs


def _price(templates_latest: Optional[Dict], base: str) -> Optional[Dict]:
    for tid, t in sorted(((templates_latest or {}).get("templates") or {}).items()):
        q = ((t.get("steps") or {}).get("base") or {}).get("qf_div")
        if t.get("kind") == "base" and t.get("gate") == "active" and t.get("base_type") == base and q:
            return {"white_qf_div": q, "source": f"模板 {tid}(白板快卖价)"}
    return None


def _one_mod(db: Dict, pid: str, req: Dict, texts: Dict[str, str], cur: Dict) -> Dict:
    tiers = _tiers(db, pid, req["stat"])
    need, need_level, _ = _need(req, tiers)
    affix, group = _group_for(db, pid, req["stat"])
    top = db["mods"][db["pools"][pid][affix][group][0]]
    tt = texts.get(req["stat"]) or top["trade_text"]
    cv = next((v for v in (line_value(l, tt) for l in cur.get("explicits") or []) if v is not None), None)
    return {"stat": req["stat"], "trade_text": tt, "zh": top["zh"], "need": need,
            "need_level": need_level, "tiers": tiers, "current": cv}


def _mod_out(db: Dict, pool_of, req: Dict, texts: Dict[str, str], cur: Dict) -> Dict:
    """一条门槛 → 输出;any_of 输出 {any_of: [...]},要求物品等级取各条里最低的(任一条达标即可)。"""
    if "any_of" not in req:
        return _one_mod(db, pool_of(req["stat"]), req, texts, cur)
    alts = [_one_mod(db, pool_of(a["stat"]), a, texts, cur) for a in req["any_of"]]
    return {"any_of": alts, "stat": None, "need": "任一",
            "trade_text": " / ".join(f"{a['trade_text']} {a['need']}" for a in alts),
            "zh": " / ".join(a["zh"] or a["trade_text"] for a in alts),
            "need_level": min(a["need_level"] for a in alts), "tiers": [],
            "current": next((a["current"] for a in alts if a["current"] is not None), None)}


def compute(doc: Dict, db: Dict, build: Dict, stats_json: Dict, templates_latest: Optional[Dict]) -> Dict:
    known = set(db["bases"]) | set(db.get("items", {}))
    current = parse_pob(build["pob_code"], known) if build.get("pob_code") else {}
    texts = stat_texts(stats_json)
    targets, flt = [], {}
    for t in sorted((doc or {}).get("slots") or [], key=lambda x: (x.get("priority", 99), x.get("slot", ""))):
        cur = current.get(t["slot"]) or {}
        bases, classes = [], []
        for b in t.get("bases") or []:
            name = find_base(db, b)
            pid = db["bases"][name]["pool"]
            mods = [_mod_out(db, lambda st: pid, req, texts, cur) for req in t.get("mods") or []]
            lvl = max([1] + [m["need_level"] for m in mods])
            bases.append({"base": name, "zh": db["bases"][name]["zh"], "ilvl_min": lvl, "mods": mods,
                          "price": _price(templates_latest, name)})
            if t.get("in_filter", True):
                flt[name] = max(flt.get(name, 0), lvl)
        for c in t.get("classes") or []:
            mods = [_mod_out(db, lambda st, c=c: class_pool_for(db, c, st), req, texts, cur) for req in t.get("mods") or []]
            classes.append({"class": c, "zh": CLASS_ZH.get(c, c), "ilvl_min": max([1] + [m["need_level"] for m in mods]),
                            "mods": mods})
        targets.append({"slot": t["slot"], "priority": t.get("priority", 99), "note": t.get("note"),
                        "evidence": t.get("evidence"), "acquire": t.get("acquire") or [], "bases": bases,
                        "classes": classes, "shop_base_alone": bool(t.get("shop_base_alone"))})
    return {"updated": (doc or {}).get("updated"), "stages": (doc or {}).get("stages") or {},
            "notes": (doc or {}).get("notes") or [], "build": {k: build.get(k) for k in
                                                           ("character", "class", "ascendancy", "level", "league")},
            "book": db.get("sources") or {}, "current": current, "targets": targets,
            "filter": [{"base": b, "ilvl_min": lv} for b, lv in sorted(flt.items())]}


def _dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def _templates_latest() -> Optional[Dict]:
    best = None
    for f in sorted(Path("data/templates").glob("*/latest.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        if best is None or (d.get("updated") or "") > (best.get("updated") or ""):
            best = d
    return best


def main(argv=None) -> int:
    import yaml
    ap = argparse.ArgumentParser(prog="python -m poe2radar.gear")
    ap.add_argument("--targets", default="strategy/gear_targets.yaml")
    ap.add_argument("--out", default="data/gear/latest.json")
    ap.add_argument("--page", default="reports/gear/index.html")
    a = ap.parse_args(argv)
    db = load_db(Path("data/ref/book"))
    if db is None:
        print("还没有说明书资料库(data/ref/book/)", file=sys.stderr)
        return 1
    doc = yaml.safe_load(Path(a.targets).read_text(encoding="utf-8")) if Path(a.targets).exists() else {}
    errs = validate_targets(doc or {}, db)
    if errs:
        print("目标清单校验失败(未生成):", file=sys.stderr)
        for e in errs:
            print("  - " + e, file=sys.stderr)
        return 1
    bf = Path("data/builds/latest.json")
    build = json.loads(bf.read_text(encoding="utf-8")) if bf.exists() else {}
    stats = json.loads(Path("data/ref/stats.json").read_text(encoding="utf-8"))
    out = compute(doc or {}, db, build, stats, _templates_latest())
    p = Path(a.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(_dump(out), encoding="utf-8")
    if a.page != "none":
        from poe2radar.gear_page import write_page
        write_page(out, Path(a.page))
    print(f"已生成 {p}:{len(out['targets'])} 个目标槽位,过滤器规则 {len(out['filter'])} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main())
