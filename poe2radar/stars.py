"""★ 底子:装备门槛里的目标底子,和身上现在的装备比过之后,哪些要标、物品等级至少多少。

名字补丁(labels.py 写 ★)和过滤器(filtergen.py 的“我的装备”专用颜色)共用这一份判断,两边说的是同一件事。
只用标准库:labels 在装依赖之前就要跑。
"""
import re
from typing import Dict, List, Optional

from poe2radar.appraise import snapshot_fresh, tier_index

PHYS_PCT, PHYS_FLAT = "explicit.stat_1509134228", "explicit.stat_1940865751"   # 物理伤害% / 附加物理(武器本地)
WEAPON_CORE = (PHYS_PCT, PHYS_FLAT)      # 用户 12-18:武器的核心词缀就这两条
FALLBACK_TIER = 2                        # 身上没有可比的(或快照过期)就按 T2
# 说明书底子类别 → 过滤器 Class 名(武器);不在表里的类别不按类别亮,退回按底子
FILTER_CLASS = {"Dagger": "Daggers", "Claw": "Claws", "One Hand Sword": "One Hand Swords",
                "Two Hand Sword": "Two Hand Swords", "One Hand Mace": "One Hand Maces", "Two Hand Mace": "Two Hand Maces",
                "One Hand Axe": "One Hand Axes", "Two Hand Axe": "Two Hand Axes", "Spear": "Spears", "Flail": "Flails",
                "Warstaff": "Quarterstaves", "Talisman": "Talismans", "Bow": "Bows", "Crossbow": "Crossbows",
                "Wand": "Wands", "Staff": "Staves", "Sceptre": "Sceptres", "TrapTool": "Traps"}


def _worn_weapon_values(latest: Dict, classes) -> Dict[str, List[float]]:
    """身上和目标同类的武器(稀有 / 魔法)上这两条核心词缀的数值;工艺台、亵渎、符文等带花括号标记的行不算。
    别的类别不算(12-20:副武器组的单手剑曾把匕首门槛拉到 T6);认不出类别的也不算。
    附加物理按第一个数分档(和说明书一致)。"""
    out: Dict[str, List[float]] = {}
    for slot, it in sorted((latest.get("current") or {}).items()):
        if not slot.startswith("Weapon") or str(it.get("rarity") or "").upper() not in ("RARE", "MAGIC"):
            continue
        if it.get("class") not in classes:
            continue
        for line in it.get("explicits") or []:
            if line.startswith("{"):
                continue
            m = re.fullmatch(r"(\d+)% increased Physical Damage", line)
            if m:
                out.setdefault(PHYS_PCT, []).append(float(m.group(1)))
            m = re.fullmatch(r"Adds (\d+) to (\d+) Physical Damage", line)
            if m:
                out.setdefault(PHYS_FLAT, []).append(float(m.group(1)))
    return out


def weapon_floor(latest: Optional[Dict], now=None) -> Optional[Dict]:
    """武器“我的装备”高亮的门槛(用户 12-18):身上和目标同类的武器这两条核心词缀里最差的那一档;单件有任一条达到这档或更高就算。
    身上一条都比不了、或角色快照不够新,就按 T2。→ {"tier", "worn": {词条: 档}, "names": 够格档位的词缀英文名,
    "level": 出得了门槛档的最低物品等级(没鉴定的稀有装用), "bases": 武器目标底子};没有武器目标底子返回 None。"""
    targets = [t for t in (latest or {}).get("targets") or [] if str(t.get("slot", "")).startswith("Weapon") and t.get("bases")]
    if not targets:
        return None
    tables: Dict[str, List[Dict]] = {}
    for t in targets:
        for b in t["bases"]:
            for m in b.get("mods") or []:
                if m.get("stat") in WEAPON_CORE and m.get("tiers"):
                    tables.setdefault(m["stat"], m["tiers"])
    all_bases = [b for t in targets for b in t["bases"]]
    worn: Dict[str, int] = {}
    if snapshot_fresh(latest, now):
        for stat, values in _worn_weapon_values(latest, {b.get("class") for b in all_bases} - {None}).items():
            tiers = tables.get(stat) or []
            for v in values:
                k = tier_index(tiers, v)
                if k is not None:
                    worn[stat] = max(worn.get(stat, 0), tiers[k]["tier"])     # 档号越大越差
    floor = max(worn.values()) if worn else FALLBACK_TIER
    names = [t["name"] for stat in WEAPON_CORE for t in tables.get(stat) or [] if t["tier"] <= floor and t.get("name")]
    level = min((t["level"] for stat in WEAPON_CORE for t in tables.get(stat) or [] if t["tier"] == floor), default=1)
    classes = {FILTER_CLASS.get(b.get("class")) for b in all_bases}
    return {"tier": floor, "worn": worn, "names": names, "level": level,
            "bases": sorted({b["base"] for b in all_bases}),
            # 用户 12-18:不带 ★ 的同类武器也一样亮,只是名字不带 ★;有底子认不出类别就退回只按底子
            "classes": sorted(classes) if None not in classes else []}


def _mod_level(m: Dict) -> int:
    """单条核心词缀要的物品等级:身上现在这一档认得出就用那一档的要求,认不出就用目标门槛(need_level)。
    任一(any_of)取身上认得出的几个分支里最低那档;一个都认不出(身上没有)才退回这组门槛,
    绝不让身上没有的分支压过身上有的那条。"""
    if m.get("any_of"):
        worn = []
        for a in m["any_of"]:
            k = tier_index(a.get("tiers") or [], a.get("current"))
            if k is not None:
                worn.append(a["tiers"][k]["level"])
        return min(worn) if worn else (m.get("need_level") or 0)
    tiers = m.get("tiers") or []
    k = tier_index(tiers, m.get("current"))
    return tiers[k]["level"] if k is not None else (m.get("need_level") or 0)


def match_level(base: Dict) -> int:
    """这个底子要出得了“身上那件现在的词缀档位”,物品等级至少多少:
    每条独立核心词缀按身上现在那一档的物品等级算(认不出就按它的目标门槛),几条里取最高;
    没有核心词缀才退回底子本身的门槛(ilvl_min)。不再拿聚合门槛垫底——否则身上低档会被门槛顶上去。"""
    levels = [_mod_level(m) for m in base.get("mods") or []]
    return max(levels) if levels else (base.get("ilvl_min") or 0)


def star_bases(latest: Optional[Dict], now=None) -> Dict[str, Dict]:
    """→ {底子英文名: {"lvl": 物品等级至少多少, "tag": 选它的原因, "drop": 最低掉落等级}}。
    角色快照不够新(appraise.FRESH_HOURS)就比不了,返回空:不标,不退回去用门槛表的数(用户 12-16)。
    同一个底子出现在几个换装点时取最后一个换装点;主副手都要它时取容易够上的那只手。"""
    if not latest or not snapshot_fresh(latest, now):
        return {}
    picked: Dict[str, Dict] = {}
    for t in latest.get("targets") or []:
        for b in t.get("bases") or []:
            lvl = match_level(b)
            cur = picked.get(b["base"])
            pr = t.get("priority", 99)
            if cur is None or pr > cur["priority"]:
                picked[b["base"]] = {"priority": pr, "lvl": lvl, "tag": t.get("tag"), "drop": b.get("drop_level") or 1}
            elif pr == cur["priority"]:
                cur["lvl"], cur["tag"] = min(cur["lvl"], lvl), cur["tag"] or t.get("tag")
    return picked
