"""说明书:把各数据源整理成统一资料库(纯函数,输入是已读入内存的原始数据)。

数据源与已知坑见 docs/specs/2026-12-11-说明书-design.md 第 2 节。要点:
- RePoE 的 spawn_weights 只有 0/1,不能算概率;权重只取 Craft of Exile,且 0/1 视为占位(未知)。
- 词条 → 交易网站编号:RePoE stat_descriptions.json 自带 trade_stats,只取 type=explicit。
- 繁中:装备/通货/传奇/宝石名来自 EE2 cmn-Hant items.ndjson;词条来自 data/ref/zh-Hant.json(按交易网站英文写法对)。
"""
import json
import re
from typing import Dict, List, Optional

EQUIP_GROUPS = ("accessory", "armour", "weapon", "flask", "jewel")
PROP_KEYS = ("armour", "evasion", "energy_shield", "block", "movement_speed", "attack_time",
             "critical_strike_chance", "physical_damage_min", "physical_damage_max", "range")
# 对不上的比例上限;超过即测试失败(test_book_facts),调整门槛须在数据说明卡写明理由
# 2026-12-13 临时放宽繁中三项和 mods_no_zh:EE2 v0.16.5(1.0 当天版,截至 12-13 仍是最新)缺不少 1.0 新底子、
# 新宝石、新传奇和新词条的繁中。EE2 补齐后改回 mods_no_zh 0.15、bases_no_zh 0.05、uniques_no_zh 0.10、gems_no_zh 0.10。
# mods_no_trade 2026-12-13 由 0.10 收紧到 0.05:改用 PoB2 词条表后实际 0.0166(34/2044),收紧以免退回。
MAX_MISSING = {"mods_no_trade": 0.05, "mods_no_zh": 0.20, "bases_no_zh": 0.13,
               "items_no_zh": 0.15, "uniques_no_zh": 0.14, "gems_no_zh": 0.14}
# 数据源给错或给不出交易编号的词条,在这里指定(编号, 交易网站文字)。多半是几个词条在交易网站上文字相同、编号不同。
# 依据:交易编号是词条内部名的哈希,测试里逐个重算,并核对 data/ref/stats.json 里有这个编号和文字。
# 护符持续时间(local_charm_duration_+%)等文字和交易网站对不上的不写,见 2026-12-25 补编号的 PR。
TRADE_OVERRIDES = {
    "local_critical_strike_chance_+%": ("explicit.stat_2375316951", "#% increased Critical Hit Chance"),
    "local_spirit_+%": ("explicit.stat_3984865854", "#% increased Spirit"),
    "spirit_+%": ("explicit.stat_1416406066", "#% increased Spirit"),
    "foci_mod_all_spell_damage_+%_final": ("explicit.stat_3217704906", "#% more Spell Damage"),
    "staff_mod_all_spell_damage_+%_final": ("explicit.stat_2886964002", "#% more Spell Damage"),
    "wand_mod_all_spell_damage_+%_final": ("explicit.stat_586295982", "#% more Spell Damage"),
    "real_weapon_attack_added_physical_damage_%_of_weapon_item_accuracy": (
        "explicit.stat_888649875",
        "Attacks using your Weapons have Added Physical Damage equal\nto #% of the Accuracy Rating on the Weapon"),
    "aura_grant_%_base_main_hand_attack_damage_to_nearby_allies": (
        "explicit.stat_3868419741",
        "Allies in your Presence gain added Attack Damage equal\nto #% of your main hand Weapon's damage"),
    "num_charm_slots": ("explicit.stat_554899692", "# Charm Slot (Global)"),
    "maximum_mana_%_gained_on_kill": ("explicit.stat_1604736568", "Recover #% of maximum Mana on Kill (Jewel)"),
}
_MARKUP = re.compile(r"\[([^\]|]+)\|([^\]]+)\]|\[([^\]]+)\]")


def strip_markup(s: Optional[str]) -> Optional[str]:
    if not s:
        return s
    return _MARKUP.sub(lambda m: m.group(2) or m.group(3), s)


def trade_index(stat_desc: List[Dict]) -> Dict[str, List[Dict]]:
    idx: Dict[str, List[Dict]] = {sid: [{"id": tid, "text": text}] for sid, (tid, text) in TRADE_OVERRIDES.items()}
    for e in stat_desc:
        ts = [t for t in (e.get("trade_stats") or []) if t.get("type") == "explicit"]
        for sid in e.get("ids") or []:
            if ts and sid not in idx:
                idx[sid] = ts
    return idx


def zh_names(lines: List[Dict], namespace: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for x in lines:
        if x.get("namespace") == namespace and x.get("refName"):
            out.setdefault(x["refName"], x["name"])
    return out


def coe_weights(coe: Dict) -> Dict[str, Optional[int]]:
    """(词缀组|物品等级) → 权重;忽略 0/1 占位后,多个底子给的值不一致、或没有有效值时为 None。"""
    groups = {m["id_modifier"]: json.loads(m.get("modgroups") or "[]") or [] for m in coe["modifiers"]["seq"]}
    seen: Dict[str, set] = {}
    for mid, per_base in coe.get("tiers", {}).items():
        for tiers in per_base.values():
            for t in tiers:
                for g in groups.get(mid, []):
                    w = int(t["weighting"])
                    seen.setdefault(f"{g}|{int(t['ilvl'])}", set())
                    if w > 1:                       # 0/1 是别的底子上的占位,不参与比较
                        seen[f"{g}|{int(t['ilvl'])}"].add(w)
    return {k: (next(iter(ws)) if len(ws) == 1 else None) for k, ws in seen.items()}


def _trade_types(trade_items: Dict, groups, unique: bool) -> Dict[str, Dict]:
    out: Dict[str, Dict] = {}
    for g in trade_items["result"]:
        if g["id"] not in groups:
            continue
        for e in g["entries"]:
            if bool((e.get("flags") or {}).get("unique")) != unique:
                continue
            key = e.get("name") if unique else e["type"]
            out.setdefault(key, {"group": g["id"], "type": e["type"]})
    return out


def zh_by_trade_id(zh_stats: Dict) -> Dict[str, Dict]:
    """繁中表按交易编号索引:同一英文键下列着全局和本地两个编号,交易网站写法带“(Local)”时英文键对不上。"""
    idx: Dict[str, Dict] = {}
    for v in zh_stats.values():
        for tid in ((v or {}).get("ids") or {}).get("explicit") or []:
            idx.setdefault(tid, v)
    return idx


def _mod_record(m: Dict, tidx, zh_stats, weights, zh_ids: Optional[Dict] = None) -> Dict:
    trade, stats, ttext = [], [], None
    for s in m.get("stats") or []:
        ts = tidx.get(s["id"], [])
        stats.append({"id": s["id"], "min": s["min"], "max": s["max"], "trade_text": ts[0]["text"] if ts else None})
        for t in ts:
            if t["id"] not in trade:
                trade.append(t["id"])
                ttext = ttext or t["text"]
    zh = (zh_stats.get(ttext) or {}).get("zh") if ttext else None
    if not zh and zh_ids:
        zh = next((zh_ids[t]["zh"] for t in trade if (zh_ids.get(t) or {}).get("zh")), None)
    group = (m.get("groups") or [m.get("type")])[0]
    return {"name": m.get("name"), "affix": m.get("generation_type"), "group": group, "level": m.get("required_level"),
            "text": strip_markup(m.get("text")), "stats": stats, "trade": trade, "trade_text": ttext,
            "zh": zh[0][0] if zh else None, "weight": weights.get(f"{group}|{m.get('required_level')}")}


def _equipment(src, tidx, zh_item, weights):
    bi, raw_mods = src["base_items"], src["mods"]
    tradeable = _trade_types(src["trade_items"], EQUIP_GROUPS, unique=False)
    content: Dict[str, Dict] = {}
    for cls_key in sorted(src["mods_by_base"]):
        for tagset in sorted(src["mods_by_base"][cls_key]):
            e = src["mods_by_base"][cls_key][tagset]
            keep = [b for b in e.get("bases") or [] if b in bi and bi[b].get("release_state") == "released"
                    and bi[b]["name"] in tradeable]
            if not keep:
                continue
            aff = {a: {g: [mid for mid, _ in sorted(ms.items(), key=lambda x: (-x[1], x[0])) if mid in raw_mods]
                       for g, ms in sorted((e.get("mods") or {}).get(a, {}).items())} for a in ("prefix", "suffix")}
            sig = json.dumps(aff, sort_keys=True)
            p = content.setdefault(sig, {"class": bi[keep[0]]["item_class"], "ids": [], **aff})
            p["ids"] += keep
    pools, bases, mods, counter = {}, {}, {}, {}
    zh_ids = zh_by_trade_id(src["zh_stats"])
    ordered = sorted(content.values(), key=lambda p: (p["class"], min(bi[b]["name"] for b in p["ids"])))
    for p in ordered:
        counter[p["class"]] = counter.get(p["class"], 0) + 1
        pid = f"{p['class']}#{counter[p['class']]}"
        names = {}
        for b in sorted(p["ids"]):
            names.setdefault(bi[b]["name"], b)
        pools[pid] = {"class": p["class"], "bases": sorted(names), "prefix": p["prefix"], "suffix": p["suffix"]}
        for name, b in names.items():
            v = bi[b]
            props = v.get("properties") or {}
            bases.setdefault(name, {
                "zh": zh_item.get(name), "class": v["item_class"], "tags": v.get("tags") or [],
                "drop_level": v.get("drop_level"), "req": v.get("requirements") or {},
                "props": {k: props[k] for k in PROP_KEYS if props.get(k) is not None},
                "implicits": [strip_markup(raw_mods[i]["text"]) for i in v.get("implicits") or []
                              if i in raw_mods and raw_mods[i].get("text")],   # 隐藏的固有词条(text 为空)不收
                "pool": pid})
        for a in ("prefix", "suffix"):
            for ids in p[a].values():
                for mid in ids:
                    mods.setdefault(mid, _mod_record(raw_mods[mid], tidx, src["zh_stats"], weights, zh_ids))
    return pools, bases, mods


def _items(src, zh_item):
    byname: Dict[str, Dict] = {}
    for k in sorted(src["base_items"]):
        v = src["base_items"][k]
        if v.get("release_state") == "released":
            byname.setdefault(v["name"], v)
    out = {}
    for name in sorted(_trade_types(src["trade_items"], ("currency",), unique=False)):
        v = byname.get(name) or {}
        props = v.get("properties") or {}
        out[name] = {"zh": zh_item.get(name), "class": v.get("item_class"),
                     "description": strip_markup(props.get("description")),
                     "directions": strip_markup(props.get("directions")), "stack": props.get("stack_size")}
    return out


def _uniques(src, zh_item, zh_unique):
    out = {}
    for name, t in sorted(_trade_types(src["trade_items"], EQUIP_GROUPS, unique=True).items()):
        out[name] = {"zh": zh_unique.get(name), "base": t["type"], "base_zh": zh_item.get(t["type"]),
                     "category": t["group"]}
    return out


def _gems(src, zh_gem):
    tradeable = _trade_types(src["trade_items"], ("gem",), unique=False)
    out = {}
    for k in sorted(src["skill_gems"]):
        g = src["skill_gems"][k]
        b = g.get("base_item") or {}
        name = b.get("display_name")
        if not name or b.get("release_state") != "released" or name not in tradeable or name in out:
            continue
        out[name] = {"zh": zh_gem.get(name), "type": g.get("gem_type"), "color": g.get("color"),
                     "tags": g.get("tags") or [], "attr": g.get("requirement_weights"),
                     "support_text": strip_markup(g.get("support_text"))}
    return out


def coverage(db: Dict) -> Dict:
    def ratio(d, f):
        return round(sum(1 for v in d.values() if f(v)) / len(d), 4) if d else 0.0
    return {"counts": {k: len(db[k]) for k in ("pools", "bases", "mods", "items", "uniques", "gems")},
            "mods_no_trade": ratio(db["mods"], lambda v: not v["trade"]),
            "mods_no_zh": ratio(db["mods"], lambda v: not v["zh"]),
            "bases_no_zh": ratio(db["bases"], lambda v: not v["zh"]),
            "items_no_zh": ratio(db["items"], lambda v: not v["zh"]),
            "uniques_no_zh": ratio(db["uniques"], lambda v: not v["zh"]),
            "gems_no_zh": ratio(db["gems"], lambda v: not v["zh"])}


def over_threshold(cov: Dict) -> Dict[str, float]:
    return {k: cov[k] for k, lim in MAX_MISSING.items() if cov.get(k, 0) > lim}


def build(src: Dict) -> Dict:
    tidx = trade_index(src["stat_desc"])
    zi = zh_names(src["ee2_zh"], "ITEM")
    pools, bases, mods = _equipment(src, tidx, zi, coe_weights(src["coe"]))
    db = {"pools": pools, "bases": bases, "mods": mods, "items": _items(src, zi),
          "uniques": _uniques(src, zi, zh_names(src["ee2_zh"], "UNIQUE")),
          "gems": _gems(src, zh_names(src["ee2_zh"], "GEM"))}
    db["coverage"] = coverage(db)
    return db
