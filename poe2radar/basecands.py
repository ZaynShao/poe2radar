"""从 NeverSink 过滤器的“白装做装底子”分档里取候选,生成白装底子模板 strategy/bases.yaml。

出处(先验闸):NeverSink 0.10.4a 静态版里这几组:
  $type->endgame->normalcraft->economy(经济档白底,82/81/79 级)、$type->endgame->jewellery jt1/jt2(一二档首饰白底,82 级)。
它们是上赛季的社区分档,所以全部写成 trial;每天抽一次 82 级白板的一口价,由市场闸决定哪些转 active。
Duet 可以增删条目(同样要写 evidence)。重新生成会覆盖 bases.yaml,保留已有条目的 status。
用法:python -m poe2radar.basecands [--base vendor/neversink/semi-strict.filter]
"""
import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List

WANTED = ("$type->endgame->normalcraft->economy", "$type->endgame->jewellery $tier->jt1ideallevel",
          "$type->endgame->jewellery $tier->jt2ideallevel")


def parse_candidates(filter_text: str) -> Dict[str, Dict]:
    """返回 {底子名: {"ilvl": 最低物品等级, "tags": [来源分档...]}}"""
    out: Dict[str, Dict] = {}
    for block in re.split(r"\n(?=(?:Show|Hide|Minimal)\b)", filter_text):
        head = block.split("\n", 1)[0]
        if not any(w in head for w in WANTED):
            continue
        tag = " ".join(re.findall(r"\$(?:type|tier)->\S+", head))
        for line in re.findall(r"^\s*BaseType[^\n]*$", block, re.M):
            ilvls = [int(x) for x in re.findall(r"ItemLevel >= (\d+)", block)] or [82]
            for name in re.findall(r'"([^"]+)"', line):
                c = out.setdefault(name, {"ilvl": max(ilvls), "tags": []})
                c["ilvl"] = max(c["ilvl"], max(ilvls))
                if tag not in c["tags"]:
                    c["tags"].append(tag)
    return out


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def build_templates(cands: Dict[str, Dict], base_category: Dict[str, str], keep_status: Dict[str, str]) -> List[Dict]:
    out = []
    for name in sorted(cands):
        cat = base_category.get(name)
        if not cat:
            continue
        tid = "base-" + _slug(name)
        out.append({
            "id": tid, "kind": "base", "status": keep_status.get(tid, "trial"), "category": cat,
            "rarity": "normal", "base_type": name, "ilvl_min": cands[name]["ilvl"], "every_hours": 24,
            "evidence": [{"source": "NeverSink 0.10.4a 静态版过滤器 " + ";".join(cands[name]["tags"]),
                          "date": "2026-12-11", "claim": "NeverSink 把它列为高等级白装做装底子(上赛季分档,需新赛季市场验证)"}],
            "note": "白装底子;每天抽一次一口价",
        })
    return out


def main(argv=None) -> int:
    import yaml

    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="vendor/neversink/semi-strict.filter")
    ap.add_argument("--items", default="data/ref/items.json")
    ap.add_argument("--out", default="strategy/bases.yaml")
    a = ap.parse_args(argv)
    cands = parse_candidates(Path(a.base).read_text(encoding="utf-8"))
    items = json.loads(Path(a.items).read_text(encoding="utf-8"))
    base_category = {e["type"]: c["id"] for c in items["result"] for e in c["entries"] if e.get("type")}
    keep = {}
    if Path(a.out).exists():
        for t in (yaml.safe_load(Path(a.out).read_text(encoding="utf-8")) or {}).get("templates") or []:
            keep[t["id"]] = t.get("status", "trial")
    templates = build_templates(cands, base_category, keep)
    head = ("# 白装底子模板(kind: base)。由 python -m poe2radar.basecands 从 NeverSink 分档生成,Duet 可增删(要写 evidence)。\n"
            "# 每天抽一次“该底子、达到 ilvl_min 的白板”一口价;active 由市场闸判定。\n")
    Path(a.out).write_text(head + yaml.safe_dump({"version": 1, "templates": templates}, allow_unicode=True,
                                                 sort_keys=False, width=200), encoding="utf-8")
    print(f"已写入 {a.out}:{len(templates)} 个白装底子模板(候选 {len(cands)} 个,找不到类别的跳过)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
