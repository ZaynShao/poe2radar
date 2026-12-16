"""★ 底子:装备门槛里的目标底子,和身上现在的装备比过之后,哪些要标、物品等级至少多少。

名字补丁(labels.py 写 ★)和过滤器(filtergen.py 的“我的装备”专用颜色)共用这一份判断,两边说的是同一件事。
只用标准库:labels 在装依赖之前就要跑。
"""
from typing import Dict, Optional

from poe2radar.appraise import snapshot_fresh, tier_index


def match_level(base: Dict) -> int:
    """这个底子要出得了“身上那件现在的词缀档位”,物品等级至少多少:
    每条核心词缀取身上那一档的物品等级要求,身上没有这条的取门槛要求的,几条里取最高。"""
    lvl = base.get("ilvl_min") or 0
    for m in base.get("mods") or []:
        tiers = m.get("tiers") or []
        k = tier_index(tiers, m.get("current"))
        if k is not None:
            lvl = max(lvl, tiers[k]["level"])
    return lvl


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
