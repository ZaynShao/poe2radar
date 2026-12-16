"""PoB 码 ↔ XML,以及参考 build 移植要用的读取 / 改写(RB-C3、RB-C6)。纯本地解析,不联网。

PoB 码 = urlsafe base64(zlib(XML))。主技能组 = <Build mainSocketGroup> 指定的那组(当前技能组集合里);
辅助宝石 = skillId 以 "Support" 开头的 <Gem>。
"""
import base64
import xml.etree.ElementTree as ET
import zlib
from typing import Dict, List, Optional, Tuple

def decode(code: str) -> str:
    code = code.strip()
    return zlib.decompress(base64.urlsafe_b64decode(code + "=" * (-len(code) % 4))).decode("utf-8")


def encode(xml: str) -> str:
    return base64.urlsafe_b64encode(zlib.compress(xml.encode("utf-8"))).decode("ascii")


def slot_items(xml: str) -> Dict[str, str]:
    """当前装备集里每个槽位的物品文字。用 XML 解析而不是正则:PoB2 0.25 的 <Slot> 属性顺序不固定
    (itemId 可能在 name 前),旧的扁平导出里 <Slot> 还可能在 <Items> 旁边。"""
    root = ET.fromstring(xml)
    inventory = root if root.tag == "Items" else root.find("Items")
    if inventory is None:
        inventory = root
    items = {}
    for node in inventory.iter("Item"):
        iid = node.get("id")
        if iid and iid.isdecimal():
            items[iid] = "".join(node.itertext()).strip()
    scope = root
    active = inventory.get("activeItemSet")
    if active:
        scope = next((n for n in inventory.findall("ItemSet") if n.get("id") == active), scope)
    out: Dict[str, str] = {}
    for node in scope.iter("Slot"):
        name, iid = node.get("name"), node.get("itemId")
        if name and iid != "0" and iid in items and name not in out:
            out[name] = items[iid]
    return out


def add_item(xml: str, slot_name: str, item_text: str) -> str:
    """把一件物品补进当前装备集的指定槽位(槽位原为 itemId=0 或不存在时);已占用则原样返回。
    新建 <Item> 用最大 id+1,挂到 activeItemSet 的 <Slot name=slot_name> 上——与 slot_items 读的是同一处。"""
    root = ET.fromstring(xml)
    inventory = root if root.tag == "Items" else root.find("Items")
    if inventory is None:
        inventory = root
    ids = [int(n.get("id")) for n in inventory.iter("Item") if (n.get("id") or "").isdecimal()]
    new_id = (max(ids) + 1) if ids else 1
    active = inventory.get("activeItemSet")
    scope = inventory
    if active:
        scope = next((n for n in inventory.findall("ItemSet") if n.get("id") == active), inventory)
    slot = next((s for s in scope.iter("Slot") if s.get("name") == slot_name), None)
    if slot is not None and slot.get("itemId") not in (None, "0"):
        return xml                                   # 已占用:保留 PoB 导入的那件,不覆盖
    item = ET.SubElement(inventory, "Item", {"id": str(new_id)})
    item.text = item_text.strip()
    if slot is None:
        ET.SubElement(scope, "Slot", {"name": slot_name, "itemId": str(new_id)})
    else:
        slot.set("itemId", str(new_id))
    return ET.tostring(root, encoding="unicode")


def _skill_holder(root: ET.Element) -> Optional[ET.Element]:
    """当前技能组集合:<Skills activeSkillSet> 指的那个 <SkillSet>;旧导出没有 SkillSet 时就是 <Skills> 本身。"""
    skills = root.find("Skills")
    if skills is None:
        return None
    sets = skills.findall("SkillSet")
    if not sets:
        return skills
    return next((s for s in sets if s.get("id") == skills.get("activeSkillSet")), sets[0])


def _main_group(root: ET.Element) -> Optional[ET.Element]:
    build, holder = root.find("Build"), _skill_holder(root)
    if build is None or holder is None:
        return None
    idx = build.get("mainSocketGroup") or ""
    if not idx.isdigit():
        return None
    groups = holder.findall("Skill")
    i = int(idx)
    return groups[i - 1] if 1 <= i <= len(groups) else None


def _is_support(gem: ET.Element) -> bool:
    return (gem.get("skillId") or "").startswith("Support")


def main_skill(xml: str) -> Optional[Tuple[str, str]]:
    grp = _main_group(ET.fromstring(xml))
    if grp is None:
        return None
    for g in grp.findall("Gem"):
        if not _is_support(g):
            return g.get("skillId"), g.get("nameSpec")
    return None


def main_supports(xml: str) -> List[Dict[str, str]]:
    grp = _main_group(ET.fromstring(xml))
    return [dict(g.attrib) for g in grp.findall("Gem") if _is_support(g)] if grp is not None else []


def build_info(xml: str) -> Dict:
    b = ET.fromstring(xml).find("Build")
    a = b.attrib if b is not None else {}
    ms = main_skill(xml)
    lv = a.get("level") or ""
    return {"class": a.get("className"), "ascendancy": a.get("ascendClassName"),
            "level": int(lv) if lv.isdigit() else None, "main_skill": ms[1] if ms else None}


def swap_support(xml: str, out_skill_id: str, in_attrs: Dict[str, str]) -> str:
    """把主技能组里 skillId == out_skill_id 的那颗辅助宝石整颗换成 in_attrs(位置不变)。"""
    root = ET.fromstring(xml)
    grp = _main_group(root)
    if grp is None:
        raise ValueError("找不到主技能组(Build mainSocketGroup)")
    for i, g in enumerate(list(grp)):
        if g.tag == "Gem" and g.get("skillId") == out_skill_id:
            new = ET.Element("Gem", dict(in_attrs))
            new.tail = g.tail
            grp.remove(g)
            grp.insert(i, new)
            return ET.tostring(root, encoding="unicode")
    raise ValueError(f"主技能组里没有 {out_skill_id}")


def _group_names(holder: Optional[ET.Element]) -> List[str]:
    out = []
    for grp in holder.findall("Skill") if holder is not None else []:
        gem = grp.find("Gem")
        out.append(gem.get("nameSpec") or "" if gem is not None else "")
    return out


def skill_names(xml: str) -> List[str]:
    """当前技能组集合里每组的技能名(每组第一颗宝石;导入时主动技能排在辅助前面)。"""
    return _group_names(_skill_holder(ET.fromstring(xml)))


def add_skill_groups(xml: str, groups: List[List[Dict[str, str]]]) -> str:
    """把技能组追加到当前技能组集合;每组是一串 <Gem> 属性,第一颗是主动技能。build 里没有 <Skills> 时原样返回。"""
    root = ET.fromstring(xml)
    holder = _skill_holder(root)
    if holder is None or not groups:
        return xml
    for gems in groups:
        grp = ET.SubElement(holder, "Skill", {"enabled": "true", "set1": "true", "set2": "true", "set3": "true"})
        for attrs in gems:
            ET.SubElement(grp, "Gem", dict(attrs))
    return ET.tostring(root, encoding="unicode")


def set_main_skill(xml: str, name: str) -> str:
    """把主技能组指到技能名为 name 的那一组(模拟的主 DPS 就按它算)。"""
    root = ET.fromstring(xml)
    names = _group_names(_skill_holder(root))
    build = root.find("Build")
    if build is None or name not in names:
        raise ValueError(f"build 里没有技能 {name};可选:{'、'.join(n for n in names if n) or '(没有技能宝石)'}")
    build.set("mainSocketGroup", str(names.index(name) + 1))
    return ET.tostring(root, encoding="unicode")
