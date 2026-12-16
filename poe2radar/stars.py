"""★ 底子:装备门槛里的目标底子,和身上现在的装备比过之后,哪些要标、物品等级至少多少。

名字补丁(labels.py 写 ★)和过滤器(filtergen.py 的“我的装备”专用颜色)共用这一份判断,两边说的是同一件事。
只用标准库:labels 在装依赖之前就要跑。
"""
from typing import Dict, Optional

from poe2radar.appraise import snapshot_fresh, tier_index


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
