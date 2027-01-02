"""在仓库根目录运行 python -m research.passive_tree.build <本机输出.html>。

--plan 用本工具保存的方案代替角色快照作为页面方案；--planned 再给一份目标方案，
多出来的点作为“未来加点”图层显示。
"""
import argparse
import base64
import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from poe2radar.pobxml import decode
from .luatable import parse
from .s2t import to_traditional

HERE = Path(__file__).resolve().parent
ENGINE = Path.home() / ".local/share/pob4agents2/engine"
ART = Path("/Applications/Path of Building (PoE2).app/Contents/Resources/src/TreeData/1_0")


def initial_spec(snapshot):
    # 不嵌入角色名、装备、技能或分享码，只带激活方案的天赋信息。
    root = ET.fromstring(decode(snapshot["pob_code"]))
    tree = root.find("Tree")
    spec = tree.findall("Spec")[int(tree.get("activeSpec", "1")) - 1]
    return {
        "level": root.find("Build").get("level"),
        "spec": {k: spec.get(k) for k in ("classId", "classInternalId", "ascendClassId",
                 "ascendancyInternalId", "treeVersion", "nodes", "secondaryAscendClassId")},
        "sets": [s.get("nodes") if s is not None else "" for s in
                 (spec.find(f"WeaponSet{i}") for i in range(1, 4))],
        "attrs": next((x.attrib for x in spec.findall("Overrides/AttributeOverride")), {}),
        "variants": [v.attrib for v in spec.findall("Overrides/VariantOverride")],
        "sockets": [x.get("nodeId") for x in spec.findall("Sockets/Socket") if x.get("itemId") != "0"],
    }


MARK = re.compile(r"\[(?:[^\]|]*\|)?([^\]]*)\]")
TOKEN = re.compile(r"([+-]?)\{(\d+)(?::([^}]*))?\}|(?<![\w.])[+-]?\d+(?:\.\d+)?")
SLOT = re.compile(r"\{(\d+)(?::([^}]*))?\}")


def stat_translator(entries):
    """用繁体词条模板翻译英文词条行。数字位置和模板里写死的数字都对上才翻，否则返回 None。"""
    index = {}
    for key, value in entries.items():
        if "{{" in key or "{}" in key:
            continue
        plain = MARK.sub(r"\1", key)
        index.setdefault(TOKEN.sub("#", plain), []).append((list(TOKEN.finditer(plain)), MARK.sub(r"\1", value)))

    def fill(found, slot):
        number = found[slot.group(1)]
        return "+" + number if "+" in (slot.group(2) or "") and number[0] not in "+-" else number

    def translate(line):
        numbers = [m.group() for m in TOKEN.finditer(line)]
        for slots, value in index.get(TOKEN.sub("#", line), ()):
            found = {}
            for slot, number in zip(slots, numbers):
                if slot.group(2) is None:
                    if slot.group() != number:
                        break
                elif not number.startswith(slot.group(1)):
                    break
                else:
                    found[slot.group(2)] = number[len(slot.group(1)):]
            else:
                try:
                    return SLOT.sub(lambda slot: fill(found, slot), value)
                except KeyError:
                    continue
        return None

    return translate


def plan_spec(saved):
    """把本工具保存的方案整理成页面方案的格式。"""
    plan = saved["plan"]
    points = {int(i): mode for i, mode in plan["points"].items()}
    attrs = plan.get("attrs", {})

    def ids(keep):
        return ",".join(str(i) for i in sorted(points) if keep(i))

    return {
        "level": str(plan["level"]),
        "spec": {"classId": str(plan["classId"]), "classInternalId": str(plan["classId"]),
                 "ascendClassId": str(plan["ascId"]), "ascendancyInternalId": plan.get("ascInternal", ""),
                 "treeVersion": plan["version"], "nodes": ids(lambda i: True), "secondaryAscendClassId": None},
        "sets": [ids(lambda i, k=k: points[i] == k) for k in (1, 2, 3)],
        "attrs": {key + "Nodes": ",".join(sorted((i for i, a in attrs.items() if a == key), key=int))
                  for key in ("dex", "int", "str")},
        "variants": [{"nodeId": str(i), "effectId": str(v)} for i, v in plan.get("variants", {}).items()],
        "sockets": [str(i) for i in plan.get("sockets", [])],
    }


def planned_points(page, target):
    """目标方案比页面方案多出来的点。写了 order 的先排，其余按编号；属性点带上所选属性。"""
    have = set(page["spec"]["nodes"].split(","))
    plan = target["plan"]
    extra = {int(i): mode for i, mode in plan["points"].items() if i not in have}
    order = [i for i in target.get("order", []) if i in extra]
    order += sorted(set(extra) - set(order))
    attrs = plan.get("attrs", {})
    return [[i, extra[i], *([attrs[str(i)]] if str(i) in attrs else [])] for i in order]


def make_tree():
    source = parse((ENGINE / "PoE2/TreeData/1_0/tree.lua").read_text())
    constants = source["constants"]
    packs = ENGINE / "Data/poe2"
    simplified = json.loads((packs / "zh-rCN/passives.json").read_text())["entries"]
    traditional = json.loads((packs / "zh-rTW/passives.json").read_text())["entries"]
    template = stat_translator(json.loads((packs / "zh-rTW/stats.json").read_text())["entries"])

    def shown(text, stat=False):
        # 页面显示繁体：繁体词条包优先；英文词条行按繁体模板翻；再不行把简体按字转繁体；都没有才留英文。
        if text in traditional:
            return traditional[text]
        lines = text.split("\n")
        # 有的词条在模板里本身就带换行，先整条对，再逐行对。
        parts = [template(text)] if stat and template(text) else [template(line) for line in lines] if stat else [None]
        if all(parts):
            return "\n".join(parts)
        if text in simplified:
            return to_traditional(simplified[text])
        return "\n".join(part or line for part, line in zip(parts, lines)) if stat else text
    sprites = source["spriteCoords"]["skills.webp"]
    icons = {key: i for i, key in enumerate(sprites)}

    def desc(n):
        stats = list(n.get("stats", {}).values())
        result = {"name": shown(n["name"]), "en": n["name"], "stats": [shown(s, True) for s in stats],
                  "icon": icons.get(n.get("icon"))}
        # 搜索时仍可用简体写法和英文原文。
        aliases = [simplified[s] for s in [n["name"], *stats] if s in simplified]
        aliases += [s for s, text in zip(stats, result["stats"]) if s != text]
        aliases = [s for s in aliases if s not in (result["name"], *result["stats"])]
        if aliases:
            result["search"] = " ".join(aliases)
        return result

    nodes = {}
    for i, n in source["nodes"].items():
        if n.get("isOnlyImage") or n.get("sinister"):
            continue
        g = source["groups"][n["group"]]
        orbit = n["orbit"] + 1
        a = constants["orbitAnglesByOrbit"][orbit][n["orbitIndex"] + 1]
        r = constants["orbitRadii"][orbit]
        p = dict(desc(n), x=round(g["x"] + math.sin(a)*r, 2), y=round(g["y"] - math.cos(a)*r, 2))
        for flag, kind in [("classesStart", "start"), ("isAscendancyStart", "ascStart"),
                           ("isJewelSocket", "socket"), ("isAttribute", "attr"),
                           ("isKeystone", "key"), ("isNotable", "notable")]:
            if n.get(flag):
                p["kind"] = kind
                break
        if n.get("classesStart"):
            p["classes"] = list(n["classesStart"].values())
        if n.get("ascendancyName"):
            p["asc"] = n["ascendancyName"]
        if n.get("isSwitchable"):
            p["alts"] = {k: desc(v) for k, v in n["options"].items() if v.get("name")}
        if n.get("isMultipleChoiceVariant"):
            p["variants"] = {v["effectId"]: desc(v) for v in n["options"].values()}
        if n.get("isFreeAllocate"):
            p["free"] = True
        if n.get("unlockConstraint"):
            lock = n["unlockConstraint"]
            p["requires"] = list(lock["nodes"].values())
            if lock.get("ascendancy"):
                p["only"] = lock["ascendancy"]
        # 第一版不处理武器大师的多重专精和附属分支。
        if n.get("variantRequirement") or n.get("isMultipleChoice") or n.get("isMultipleChoiceOption"):
            p["special"] = True
        stats = list(n.get("stats", {}).values())
        if "Grants 1 Passive Skill Point" in stats:
            p["extra"] = 1
        if i in (8272, 50042):
            p["weaponExtra"] = 100 if i == 8272 else 6
        nodes[i] = p
    edges = []
    for i in nodes:
        n = source["nodes"][i]
        for c in n["connections"].values():
            j = c["id"]
            if j not in nodes:
                continue
            # 同组同轨按圆弧绘制，跨组连接不改变图的拓扑。
            other = source["nodes"][j]
            edge = [i, j]
            if n["group"] == other["group"] and n["orbit"] == other["orbit"] and c["orbit"]:
                g = source["groups"][n["group"]]
                edge += [round(g["x"], 2), round(g["y"], 2)]
            edges.append(edge)
    classes = {c["integerId"]: {"name": c["name"], "asc": [
        [v["id"], v["internalId"]] for v in c["ascendancies"].values()]}
        for c in source["classes"].values()}
    return {"nodes": nodes, "edges": edges, "classes": classes,
            "icons": [[v[k] for k in ("x", "y", "w", "h")] for v in sprites.values()]}


def build(out, plan=None, planned=None):
    if plan:
        initial = plan_spec(json.loads(plan.read_text()))
    else:
        initial = initial_spec(json.loads(Path("data/builds/latest.json").read_text()))
    payload = {"tree": make_tree(), "initial": initial}
    if planned:
        payload["planned"] = planned_points(initial, json.loads(planned.read_text()))
    html = (HERE / "index.html").read_text()
    for script in ("rules.js", "app.js"):
        html = html.replace(f"/* {script} */", (HERE / script).read_text())
    atlas = ART / "skills.webp"
    html = html.replace("__ATLAS__", base64.b64encode(atlas.read_bytes()).decode() if atlas.exists() else "")
    html = html.replace("__PAYLOAD__", json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"))
    out.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--plan", type=Path, help="本工具保存的方案，代替角色快照")
    parser.add_argument("--planned", type=Path, help="目标方案，多出来的点显示为未来加点")
    args = parser.parse_args()
    build(args.out, args.plan, args.planned)
