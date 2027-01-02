"""配装板用的引擎小封装:改存档 XML、整套载入本机 pob4agents 离线计算。

只用离线命令(load / summary / skills / what-if config / tree rank-wheels),不用它的交易、价格、推荐命令。
需要环境变量 POB2_RUNTIME_DIR、POB2_ENGINE_DIR、POB2_DAEMON_PORT 指到自己的后台进程(见 README)。
"""
import copy
import json
import os
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from poe2radar import pobxml

POB2 = Path(os.environ.get("POB2_BIN", str(Path.home() / ".local/share/pob4agents2/bin/pob2")))
ALLOWED = ("load", "summary", "skills", "what-if", "tree", "audit", "stop", "status")
STAT_KEYS = ("CombinedDPS", "AverageDamage", "Speed", "CritChance", "HitChance", "ManaCost", "TotalEHP", "Life", "Mana",
             "Spirit", "SpiritUnreserved", "EnergyShield", "Armour", "Evasion", "FireResist", "ColdResist",
             "LightningResist", "ChaosResist", "Str", "Dex", "Int", "ManaRegenRecovery")


def pob(*args: str) -> Dict:
    if args[0] not in ALLOWED:
        raise ValueError("不允许的 pob4agents 命令: %s" % args[0])
    for a in args:
        low = str(a).lower()
        if "http://" in low or "https://" in low or low == "--share":
            raise ValueError("拒绝联网参数: %s" % a)
    p = subprocess.run([str(POB2), "--json", "--offline", *args], capture_output=True, text=True, timeout=900)
    try:
        return json.loads(p.stdout)
    except ValueError:
        raise RuntimeError("pob2 %s 输出不是 JSON: %s %s" % (args[0], p.stdout[:200], p.stderr[:200]))


# ---------- 改存档 ----------
def _skill_groups(root: ET.Element) -> List[ET.Element]:
    return [g for g in root.iter("Skill") if g.find("Gem") is not None]


def find_group(root: ET.Element, skill: str) -> ET.Element:
    for g in _skill_groups(root):
        if g.find("Gem").get("nameSpec") == skill:
            return g
    raise ValueError("存档里没有技能组 %s" % skill)


def set_item(root: ET.Element, slot: str, text: str) -> None:
    items = root.find("Items")
    new_id = max([int(i.get("id")) for i in items.findall("Item")] + [0]) + 1
    it = ET.SubElement(items, "Item", {"id": str(new_id)})
    it.text = "\n" + text.strip() + "\n"
    hit = False
    for s in items.iter("Slot"):
        if s.get("name") == slot:
            s.set("itemId", str(new_id))
            hit = True
    if not hit:
        raise ValueError("存档里没有槽位 %s" % slot)


def edit_skill(root: ET.Element, skill: str, level: Optional[int] = None, remove: Iterable[str] = (),
               add: Iterable[str] = ()) -> None:
    g = find_group(root, skill)
    gems = g.findall("Gem")
    if level is not None:
        gems[0].set("level", str(level))
    for gem in gems[1:]:
        if gem.get("nameSpec") in set(remove):
            g.remove(gem)
    have = {gem.get("nameSpec") for gem in g.findall("Gem")}
    for name in add:
        if name not in have:
            ET.SubElement(g, "Gem", {"nameSpec": name, "level": "1", "quality": "0", "enabled": "true", "count": "1"})


def add_group(root: ET.Element, gems: List[str], level: int) -> None:
    holder = None
    for h in root.iter("SkillSet"):
        holder = h
        break
    if holder is None:
        holder = root.find("Skills")
    g = ET.SubElement(holder, "Skill", {"enabled": "true", "set1": "true", "set2": "true", "set3": "true"})
    for i, name in enumerate(gems):
        ET.SubElement(g, "Gem", {"nameSpec": name, "level": str(level if i == 0 else 1), "quality": "0",
                                 "enabled": "true", "count": "1"})


def remove_group(root: ET.Element, skill: str) -> None:
    g = find_group(root, skill)
    for parent in root.iter():
        if g in list(parent):
            parent.remove(g)
            return


def spec(root: ET.Element) -> ET.Element:
    return root.find("Tree").find("Spec")


def allocated(root: ET.Element) -> List[int]:
    return [int(x) for x in spec(root).get("nodes").split(",") if x]


def attr_overrides(root: ET.Element) -> Dict[int, str]:
    out = {}
    ov = spec(root).find("Overrides")
    ao = ov.find("AttributeOverride") if ov is not None else None
    if ao is not None:
        for key, name in (("strNodes", "str"), ("dexNodes", "dex"), ("intNodes", "int")):
            for x in (ao.get(key) or "").split(","):
                if x:
                    out[int(x)] = name
    return out


def add_nodes(root: ET.Element, nodes: Iterable[int], attrs: Optional[Dict[int, str]] = None) -> None:
    sp = spec(root)
    cur = allocated(root)
    for n in nodes:
        if n not in cur:
            cur.append(n)
    sp.set("nodes", ",".join(str(n) for n in sorted(cur)))
    if attrs:
        ov = sp.find("Overrides")
        if ov is None:
            ov = ET.SubElement(sp, "Overrides")
        ao = ov.find("AttributeOverride")
        if ao is None:
            ao = ET.SubElement(ov, "AttributeOverride", {"strNodes": "", "dexNodes": "", "intNodes": ""})
        for n, a in attrs.items():
            key = a + "Nodes"
            cur_a = [x for x in (ao.get(key) or "").split(",") if x]
            if str(n) not in cur_a:
                cur_a.append(str(n))
            ao.set(key, ",".join(cur_a))


def set_level(root: ET.Element, level: int) -> None:
    root.find("Build").set("level", str(level))


def apply_loadout(base_xml: str, lo: Dict) -> ET.Element:
    """lo: {level, items:{slot:{text}}, skills:[{skill, level, remove, add}], add_groups, drop_groups, tree:{nodes, attrs}}"""
    root = ET.fromstring(base_xml)
    if lo.get("level"):
        set_level(root, int(lo["level"]))
    for slot, it in (lo.get("items") or {}).items():
        if it.get("text"):
            set_item(root, slot, it["text"])
    for s in lo.get("skills") or []:
        edit_skill(root, s["skill"], s.get("level"), s.get("remove") or (), s.get("add") or ())
    for g in lo.get("add_groups") or []:
        add_group(root, g["gems"], int(g.get("level", 1)))
    for name in lo.get("drop_groups") or []:
        remove_group(root, name)
    tr = lo.get("tree") or {}
    if tr.get("nodes"):
        add_nodes(root, [int(n) for n in tr["nodes"]], {int(k): v for k, v in (tr.get("attrs") or {}).items()})
    return root


# ---------- 载入与读数 ----------
def load(root: ET.Element, main_skill: str) -> Dict:
    xml = pobxml.set_main_skill(ET.tostring(root, encoding="unicode"), main_skill)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
        fh.write(pobxml.encode(xml))
        path = fh.name
    try:
        d = pob("load", "--file", path)
    finally:
        os.unlink(path)
    if not d.get("ok"):
        raise RuntimeError("载入失败: %s %s" % (d.get("code"), d.get("error")))
    g = pob("skills", "--fields", "groups")
    main = [x for x in g["groups"] if x.get("isMain")]
    if not main or main[0]["displayLabel"] != main_skill:
        raise RuntimeError("主技能被引擎换掉了: 要 %s 得 %s" % (main_skill, main[0]["displayLabel"] if main else None))
    return d


def config(pairs: Dict[str, str]) -> None:
    for k, v in pairs.items():
        d = pob("what-if", "config", "--config-key", k, "--config-value", str(v), "--apply")
        if not d.get("ok"):
            raise RuntimeError("改配置失败 %s=%s: %s" % (k, v, d.get("error")))


def summary() -> Dict:
    d = pob("summary", "--full")
    c = d["coreStats"]
    out = {k: c.get(k) for k in STAT_KEYS}
    out["warnings"] = d.get("warnings") or []
    out["dps_key"] = d.get("primaryDpsKey")
    return out


def measure(root: ET.Element, skills=("Shadow Assault", "Blade of Night"), extra: Optional[Dict[str, Dict[str, str]]] = None) -> Dict:
    """每个主技能 × (首领口径 / 普通怪口径 [/ 额外条件]) 的整套读数。"""
    out = {}
    confs = {"boss": {}, "normal": {"enemyIsBoss": "None"}}
    confs.update(extra or {})
    for sk in skills:
        out[sk] = {}
        for name, conf in confs.items():
            ld = load(copy.deepcopy(root), sk)
            if conf:
                config(conf)
            s = summary()
            s["load_warnings"] = ld.get("warnings") or []
            out[sk][name] = s
    return out
