"""PoB 码 ↔ XML,以及参考 build 移植要用的读取 / 改写(RB-C3、RB-C6)。纯本地解析,不联网。

PoB 码 = urlsafe base64(zlib(XML))。主技能组 = <Build mainSocketGroup> 指定的那组(当前技能组集合里);
辅助宝石 = skillId 以 "Support" 开头的 <Gem>。
"""
import base64
import html
import re
import xml.etree.ElementTree as ET
import zlib
from typing import Dict, List, Optional, Tuple

ITEM_RE = re.compile(r'<Item id="(\d+)"[^>]*>(.*?)</Item>', re.S)
SLOT_RE = re.compile(r'<Slot name="([^"]+)"[^>]*itemId="(\d+)"')


def decode(code: str) -> str:
    code = code.strip()
    return zlib.decompress(base64.urlsafe_b64decode(code + "=" * (-len(code) % 4))).decode("utf-8")


def encode(xml: str) -> str:
    return base64.urlsafe_b64encode(zlib.compress(xml.encode("utf-8"))).decode("ascii")


def item_text(raw: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", raw)).strip()


def slot_items(xml: str) -> Dict[str, str]:
    items = {iid: item_text(raw) for iid, raw in ITEM_RE.findall(xml)}
    scope = xml
    act = re.search(r'<Items\b[^>]*\bactiveItemSet="(\d+)"', xml)
    if act and re.search(r"<ItemSet\b", xml):
        blk = re.search(r'<ItemSet\b[^>]*\bid="%s"[^>]*>(.*?)</ItemSet>' % act.group(1), xml, re.S)
        if blk:
            scope = blk.group(1)
    out: Dict[str, str] = {}
    for name, iid in SLOT_RE.findall(scope):
        if iid != "0" and iid in items and name not in out:
            out[name] = items[iid]
    return out


def _main_group(root: ET.Element) -> Optional[ET.Element]:
    build, skills = root.find("Build"), root.find("Skills")
    if build is None or skills is None:
        return None
    idx = build.get("mainSocketGroup") or ""
    if not idx.isdigit():
        return None
    sets = skills.findall("SkillSet")
    holder = skills
    if sets:
        holder = next((s for s in sets if s.get("id") == skills.get("activeSkillSet")), sets[0])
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
