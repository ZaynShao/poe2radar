"""在仓库根目录运行 python -m research.passive_tree.build <本机输出.html>。"""
import argparse
import base64
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

from poe2radar.pobxml import decode
from .luatable import parse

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


def make_tree():
    source = parse((ENGINE / "PoE2/TreeData/1_0/tree.lua").read_text())
    constants = source["constants"]
    simplified = json.loads((ENGINE / "Data/poe2/zh-rCN/passives.json").read_text())["entries"]
    names = {**simplified, **json.loads((ENGINE / "Data/poe2/zh-rTW/passives.json").read_text())["entries"]}
    sprites = source["spriteCoords"]["skills.webp"]
    icons = {key: i for i, key in enumerate(sprites)}

    def desc(n):
        result = {"name": names.get(n["name"], n["name"]), "en": n["name"],
                  "stats": [names.get(s, s) for s in n.get("stats", {}).values()],
                  "icon": icons.get(n.get("icon"))}
        aliases = [simplified[s] for s in [n["name"], *n.get("stats", {}).values()]
                   if s in simplified and simplified[s] != names.get(s)]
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


def build(out):
    snapshot = json.loads(Path("data/builds/latest.json").read_text())
    payload = {"tree": make_tree(), "initial": initial_spec(snapshot)}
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
    build(parser.parse_args().out)
