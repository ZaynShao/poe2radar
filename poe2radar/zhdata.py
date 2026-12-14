"""繁中识别对照表(P2-Task1):把游戏里 Ctrl+C 复制出的繁中词条、底子名,对到交易站的词条编号和英文底子名。

数据来自开源查价器 Exiled Exchange 2(Kvan7/Exiled-Exchange-2,MIT 许可)固定提交的
renderer/public/data/cmn-Hant/{stats,items}.ndjson。只保留查价要用的部分,写进 data/ref/zh-Hant.json(进 git,
PC 端热键工具和 Duet 直接读)。两个数值的写法(如“附加#至#物理傷害”)另存在 stats_multi,
商店正则(poe2radar/shopregex.py)和查价(poe2radar/appraise.py,只认“# 至 #”区间,取两数平均)都读它。1.0 开服后 EE2 更新了数据,改 EE2_COMMIT 重新生成即可。

用法:python -m poe2radar.zhdata [--commit <sha>] [--out data/ref/zh-Hant.json]
"""
import argparse
import json
import sys
import urllib.request
from pathlib import Path
from typing import Dict, Iterable

EE2_REPO = "Kvan7/Exiled-Exchange-2"
EE2_COMMIT = "ea5ef6ea9db83d4248b4e77a8c8f4f6b91f505b5"   # v0.16.5,2026-12-11(1.0 开服前)
DOMAINS = ("explicit", "implicit", "rune", "fractured", "desecrated", "crafted", "enchant")

# EE2 的物品类别(英文 item class)→ 交易站 category
CLASS_TO_CATEGORY = {
    "Body Armour": "armour.chest", "Helmet": "armour.helmet", "Gloves": "armour.gloves", "Boots": "armour.boots",
    "Shield": "armour.shield", "Buckler": "armour.buckler", "Focus": "armour.focus", "Quiver": "armour.quiver",
    "Targe": "armour.shield", "CrestShield": "armour.shield",   # EE2 v0.16.5 起盾牌拆成这两类
    "Ring": "accessory.ring", "Amulet": "accessory.amulet", "Belt": "accessory.belt",
    "One Hand Mace": "weapon.onemace", "Two Hand Mace": "weapon.twomace", "Warstaff": "weapon.warstaff",
    "Spear": "weapon.spear", "Bow": "weapon.bow", "Crossbow": "weapon.crossbow", "Talisman": "weapon.talisman",
    "Flail": "weapon.flail", "Wand": "weapon.wand", "Staff": "weapon.staff", "Sceptre": "weapon.sceptre",
    "Dagger": "weapon.dagger", "Claw": "weapon.claw", "One Hand Sword": "weapon.onesword",
    "Two Hand Sword": "weapon.twosword", "One Hand Axe": "weapon.oneaxe", "Two Hand Axe": "weapon.twoaxe",
    "Jewel": "jewel",
}


def build(stats_lines: Iterable[str], items_lines: Iterable[str], commit: str) -> Dict:
    stats: Dict[str, Dict] = {}
    multi: Dict[str, Dict] = {}
    for line in stats_lines:
        if not line.strip():
            continue
        doc = json.loads(line)
        # EE2 v0.16.5 起,同一英文写法的多条词条包在 {"resolve":…, "stats":[…]} 里:展开后按 ref 合并
        for e in doc.get("stats") or [doc]:
            ids = (e.get("trade") or {}).get("ids") or {}
            keep = {d: sorted(ids[d]) for d in DOMAINS if ids.get(d)}
            # 只收一个数值的写法(查价要的词条都是这种);固定值写法(如“無物理傷害”)不收
            zh = [[m["string"], bool(m.get("negate"))] for m in e.get("matchers") or []
                  if m.get("string", "").count("#") == 1]
            zh2 = [[m["string"], bool(m.get("negate"))] for m in e.get("matchers") or []
                   if m.get("string", "").count("#") == 2]
            if keep and zh2 and not zh:
                cur2 = multi.setdefault(e["ref"], {"zh": [], "ids": {}})
                cur2["zh"] += [z for z in zh2 if z not in cur2["zh"]]
                for d, v in keep.items():
                    cur2["ids"][d] = sorted(set(cur2["ids"].get(d, [])) | set(v))
            if not (keep and zh):
                continue
            cur = stats.setdefault(e["ref"], {"zh": [], "ids": {}})
            cur["zh"] += [z for z in zh if z not in cur["zh"]]
            for d, v in keep.items():
                cur["ids"][d] = sorted(set(cur["ids"].get(d, [])) | set(v))
    bases: Dict[str, list] = {}
    for line in items_lines:
        if not line.strip():
            continue
        e = json.loads(line)
        cat = CLASS_TO_CATEGORY.get((e.get("craftable") or {}).get("category"))
        if e.get("namespace") == "ITEM" and cat and e.get("name") and e["name"] not in bases:
            bases[e["name"]] = [e["refName"], cat]
    return {"source": f"https://github.com/{EE2_REPO} @ {commit}(MIT)", "stats": stats, "stats_multi": multi,
            "bases": bases}


def _fetch(commit: str, name: str) -> str:
    url = f"https://raw.githubusercontent.com/{EE2_REPO}/{commit}/renderer/public/data/cmn-Hant/{name}"
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read().decode("utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", default=EE2_COMMIT)
    ap.add_argument("--out", default="data/ref/zh-Hant.json")
    a = ap.parse_args(argv)
    doc = build(_fetch(a.commit, "stats.ndjson").splitlines(), _fetch(a.commit, "items.ndjson").splitlines(), a.commit)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    print(f"已写入 {out}:词条 {len(doc['stats'])} 条,装备底子 {len(doc['bases'])} 个")
    return 0


if __name__ == "__main__":
    sys.exit(main())
