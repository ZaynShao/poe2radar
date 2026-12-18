"""过滤器生成与校验:策略 YAML → 过滤器规则块 → 拼在 NeverSink 基础过滤器前面。

我们的规则块放在最前面、不带 Continue,所以命中时以我们的样式为准。
样式 = 类别主色 × 价位档强度(参考“黑武僧过滤器”的“档位 × 类别”思路,配色为本项目自定):
- 类别决定主色、光柱/图标颜色和小地图图标形状(通货金、碎片紫、镶嵌物蓝、暗金橙、稀有装黄、宝石青、地图粉)。
- 档位决定醒目程度:S 整块填色 + 光柱 + 响亮提示音;A 深底类别色字粗框 + 光柱 + 提示音;B 深底类别色字带框;C 暗一号。
- Duet 写的规则用 T1/T2/T3(分别按 S/A/B 的强度显示);按实时价格生成的规则用 S/A/B/C。
图例见 reports/filter-legend.html。

用法:
  python -m poe2radar.filtergen --strategy strategy/rules.yaml \
      --base vendor/neversink/semi-strict.filter --items data/ref/items.json \
      --out filters/poe2radar.filter
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, NamedTuple, Set

from poe2radar.pricebands import build_base_rules, build_price_rules

TIERS = ("T1", "T2", "T3", "S", "A", "B", "C")
TIER_STRENGTH = {"T1": "S", "T2": "A", "T3": "B", "S": "S", "A": "A", "B": "B", "C": "C"}
CONFIDENCE = ("low", "medium", "high")
ACTIONS = ("highlight", "hide")
RARITIES = ("Normal", "Magic", "Rare", "Unique")
MATCH_KEYS = ("class", "base_type", "rarity", "item_level_min", "explicit_mod_any", "identified", "unid_tier_min")
CONFIDENCE_ALL = CONFIDENCE + ("price",)
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")

# 类别:主色(字/框 RGB)、光柱与图标颜色(游戏内置色名)、小地图图标形状、中文名
CATEGORIES = {
    "currency":   {"rgb": (240, 186, 82),  "fx": "Yellow", "shape": "Circle",   "label": "通货"},
    "fragment":   {"rgb": (196, 160, 240), "fx": "Purple", "shape": "Hexagon",  "label": "碎片/钥匙"},
    "socketable": {"rgb": (120, 180, 245), "fx": "Blue",   "shape": "Kite",     "label": "镶嵌物(符文/灵核/偶像)"},
    "unique":     {"rgb": (226, 128, 52),  "fx": "Orange", "shape": "Star",     "label": "暗金"},
    "rare":       {"rgb": (240, 228, 110), "fx": "White",  "shape": "Diamond",  "label": "稀有装/底子"},
    "gem":        {"rgb": (96, 206, 190),  "fx": "Cyan",   "shape": "Triangle", "label": "宝石"},
    "map":        {"rgb": (236, 140, 186), "fx": "Pink",   "shape": "Square",   "label": "地图/石板"},
    "gear":       {"rgb": (94, 240, 138),  "fx": "Green",  "shape": "Cross",    "label": "我的装备(名字带 ★,物品等级够得上身上的档位)"},
}
DARK_BG = (24, 20, 17)


def _rgb(c, a=255):
    return f"{c[0]} {c[1]} {c[2]} {a}"


def _dim(c, k=0.7):
    return tuple(int(x * k) for x in c)


def style_lines(category: str, tier: str) -> List[str]:
    cat = CATEGORIES[category]
    c, fx, shape = cat["rgb"], cat["fx"], cat["shape"]
    t = TIER_STRENGTH[tier]
    if t == "S":
        return [l.replace("PlayAlertSound 6 300", "PlayAlertSound 12 300") if category == "gear" else l for l in [f"SetFontSize 45", f"SetTextColor {_rgb((20, 16, 10))}", f"SetBackgroundColor {_rgb(c)}",
                "SetBorderColor 255 255 255 255", f"PlayEffect {fx}", f"MinimapIcon 0 {fx} {shape}",
                "PlayAlertSound 6 300"]]
    if t == "A":
        return [f"SetFontSize 42", f"SetTextColor {_rgb(c)}", f"SetBackgroundColor {_rgb(DARK_BG, 245)}",
                f"SetBorderColor {_rgb(c)}", f"PlayEffect {fx} Temp", f"MinimapIcon 1 {fx} {shape}",
                "PlayAlertSound 1 200"]
    if t == "B":
        return [f"SetFontSize 38", f"SetTextColor {_rgb(c)}", f"SetBackgroundColor {_rgb(DARK_BG, 230)}",
                f"SetBorderColor {_rgb(_dim(c), 220)}", f"MinimapIcon 2 {fx} {shape}"]
    return [f"SetFontSize 34", f"SetTextColor {_rgb(_dim(c, 0.8), 230)}",
            f"SetBackgroundColor {_rgb(DARK_BG, 200)}", f"SetBorderColor {_rgb(DARK_BG, 200)}"]


def infer_category(r: Dict) -> str:
    if r.get("category"):
        return r["category"]
    m = r.get("match") or {}
    classes = " ".join(m.get("class") or [])
    if "Unique" in (m.get("rarity") or []):
        return "unique"
    if "Gem" in classes:
        return "gem"
    if "Waystone" in classes or "Tablet" in classes:
        return "map"
    if "Currency" in classes:
        return "currency"
    return "rare"


class Known(NamedTuple):
    base_types: Set[str]
    classes: Set[str]


def _bad_text(s) -> bool:
    return not isinstance(s, str) or not s.strip() or '"' in s or "\n" in s or "\r" in s


def validate(rules: List[Dict], known: Known) -> List[str]:
    """返回错误列表;空列表表示通过。任何错误都应阻止发布(fail closed)。"""
    errs = []
    seen = set()
    for i, r in enumerate(rules):
        rid = r.get("id", f"#{i}")
        where = f"规则 {rid}"
        if not isinstance(r.get("id"), str) or not ID_RE.match(r["id"]):
            errs.append(f"{where}: id 必须是小写字母/数字/连字符")
        if rid in seen:
            errs.append(f"{where}: id 重复")
        seen.add(rid)
        if r.get("tier") not in TIERS:
            errs.append(f"{where}: tier 必须是 {TIERS}")
        if r.get("confidence") not in CONFIDENCE_ALL:
            errs.append(f"{where}: confidence 必须是 {CONFIDENCE}")
        if r.get("category") is not None and r["category"] not in CATEGORIES:
            errs.append(f"{where}: category 必须是 {tuple(CATEGORIES)}")
        if r.get("action") not in ACTIONS:
            errs.append(f"{where}: action 必须是 {ACTIONS}")
        if r.get("action") == "hide" and not (r.get("confidence") == "high" and r.get("approved") is True):
            errs.append(f"{where}: G4 隐藏规则必须 confidence=high 且 approved=true")
        m = r.get("match")
        if not isinstance(m, dict) or not m:
            errs.append(f"{where}: match 不能为空")
            continue
        for k, v in m.items():
            if k not in MATCH_KEYS:
                errs.append(f"{where}: 未知匹配字段 {k}")
            elif k == "item_level_min":
                if not isinstance(v, int) or not 1 <= v <= 100:
                    errs.append(f"{where}: item_level_min 必须是 1–100 的整数")
            elif k == "identified":
                if not isinstance(v, bool):
                    errs.append(f"{where}: identified 必须是 true/false")
            elif k == "unid_tier_min":
                if not isinstance(v, int) or not 1 <= v <= 5:
                    errs.append(f"{where}: unid_tier_min(未鉴定的阶段)必须是 1–5 的整数")
            else:
                if not isinstance(v, list) or not v:
                    errs.append(f"{where}: {k} 必须是非空列表")
                    continue
                for s in v:
                    if _bad_text(s):
                        errs.append(f"{where}: {k} 含非法文本 {s!r}")
                    elif k == "base_type" and s not in known.base_types:
                        errs.append(f"{where}: 未知基底 {s!r}(不在 trade2 物品表里)")
                    elif k == "class" and s not in known.classes:
                        errs.append(f"{where}: 未知类别 {s!r}(基础过滤器里没出现过)")
                    elif k == "rarity" and s not in RARITIES:
                        errs.append(f"{where}: 未知稀有度 {s!r}")
    return errs


def _quoted(values) -> str:
    return " ".join(f'"{v}"' for v in values)


def render_rule(r: Dict) -> str:
    head = "Hide" if r["action"] == "hide" else "Show"
    cat = infer_category(r)
    lines = [f"{head} # poe2radar:{r['id']} tier={r['tier']} cat={cat} conf={r['confidence']}"]
    m = r["match"]
    if "identified" in m:
        lines.append(f"\tIdentified {'True' if m['identified'] else 'False'}")
    if "rarity" in m:
        lines.append("\tRarity " + " ".join(m["rarity"]))
    if "class" in m:
        lines.append(f"\tClass == {_quoted(m['class'])}")
    if "base_type" in m:
        lines.append(f"\tBaseType == {_quoted(m['base_type'])}")
    if "item_level_min" in m:
        lines.append(f"\tItemLevel >= {m['item_level_min']}")
    if "explicit_mod_any" in m:
        lines.append(f"\tHasExplicitMod >=1 {_quoted(m['explicit_mod_any'])}")
    if "unid_tier_min" in m:
        lines.append(f"\tUnidentifiedItemTier >= {m['unid_tier_min']}")
    if head == "Show":
        lines += ["\t" + s for s in style_lines(cat, r["tier"])]
    return "\n".join(lines) + "\n"


UNID_TIER_MIN = 4      # 没鉴定的稀有装:阶段 ≥4 才算(NeverSink 的 ut->rare anyremaining4gear 从 4 起亮)


def gear_rules(latest: Dict, now=None) -> List[Dict]:
    """“我的装备”的专用颜色:和名字上的 ★ 同一套判断(stars.star_bases)——目标底子,且这一件的物品等级
    出得了身上那件现在的词缀档位;角色快照不够新就不加。只高亮(G4)。
    门槛表里写了 in_filter: false 的底子(药剂)不进过滤器,latest 的 filter 段是允许进的名单。"""
    from poe2radar.stars import star_bases, weapon_floor
    allowed = {f["base"] for f in (latest or {}).get("filter") or []}
    out = []
    wf = weapon_floor(latest, now)
    weapon_bases = [b for b in (wf or {}).get("bases") or [] if b in allowed]
    if weapon_bases:
        scope = {"class": wf["classes"]} if wf["classes"] else {"base_type": weapon_bases}   # 整个武器类别(★ 和不带 ★ 一样亮)
        # 用户 12-18:武器按单件的实际词缀档位亮,不按物品等级;够不上的交给下面的 NeverSink 分档
        why = (f"身上武器物伤% / 附加物理最差是 T{wf['tier']}" if wf["worn"] else "身上没有可比的(或快照过期),按 T2")
        out.append({"id": "gear-weapon-mods", "tier": "S", "category": "gear", "confidence": "high", "action": "highlight",
                    "match": {**scope, "rarity": ["Magic", "Rare"], "identified": True,
                              "explicit_mod_any": wf["names"]},
                    "note": f"我的武器(名字带 ★):物伤% 或附加物理达到 T{wf['tier']} 或更高;{why}"})
        out.append({"id": "gear-weapon-unid", "tier": "S", "category": "gear", "confidence": "high", "action": "highlight",
                    "match": {**scope, "rarity": ["Rare"], "identified": False,
                              "item_level_min": max(int(wf["level"]), 1), "unid_tier_min": UNID_TIER_MIN},
                    "note": f"我的武器,还没鉴定:物品等级出得了 T{wf['tier']} 且阶段 ≥{UNID_TIER_MIN}(NeverSink 从阶段 4 起亮装备)"})
    for base, p in sorted(star_bases(latest, now).items()):
        if base not in allowed or base in weapon_bases:
            continue
        lvl = max(int(p["lvl"]), 1)
        rid = "gear-" + re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")
        out.append({"id": rid[:64], "tier": "S", "category": "gear", "confidence": "high", "action": "highlight",
                    "match": {"base_type": [base], "item_level_min": lvl, "rarity": ["Normal", "Magic", "Rare"]},
                    "note": f"我的装备(名字带 ★):{base} 物品等级 ≥ {lvl},出得了身上现在的词缀档位"})
    return out


def build_filter(rules: List[Dict], base_text: str, strategy_version: str, prices_note: str = "") -> str:
    header = [
        "#" + "=" * 78,
        "# poe2radar 规则层(自动生成,勿手改;改 strategy/ 下的 YAML)",
        f"# strategy-version: {strategy_version}  rules: {len(rules)}",
        f"# prices: {prices_note or '无'}",
        "# 样式 = 类别主色 × 价位档(S/A/B/C,T1/T2/T3 同 S/A/B);图例 reports/filter-legend.html;其余样式来自下方 NeverSink",
        "#" + "=" * 78,
        "",
    ]
    body = "\n".join(render_rule(r) for r in rules)
    return "\n".join(header) + body + "\n" + base_text


def load_known(items_json: Path, base_filter_text: str) -> Known:
    data = json.loads(items_json.read_text(encoding="utf-8"))
    bases = {e["type"] for c in data["result"] for e in c["entries"] if e.get("type")}
    classes = set()
    for m in re.finditer(r'^\s*Class\s*(?:==)?\s*(.+)$', base_filter_text, re.M):
        classes.update(re.findall(r'"([^"]+)"', m.group(1)))
    return Known(base_types=bases, classes=classes)


def main(argv=None) -> int:
    import yaml

    ap = argparse.ArgumentParser()
    ap.add_argument("--strategy", default="strategy/rules.yaml")
    ap.add_argument("--base", default="vendor/neversink/semi-strict.filter")
    ap.add_argument("--items", default="data/ref/items.json")
    ap.add_argument("--out", default="filters/poe2radar.filter")
    ap.add_argument("--gear", default="auto",
                    help="装备门槛 data/gear/latest.json;auto=存在就用;none=不加“我的装备”规则")
    ap.add_argument("--prices", default="auto",
                    help="poe.ninja 快照 latest.json 路径;auto=取最近更新的赛季联赛(没有则 Standard);none=不生成价位档规则")
    ap.add_argument("--tiers-dir", default="vendor/neversink/tiers",
                    help="NeverSink 各档基底所在目录(<n>-<名字>.filter);每份输出 poe2radar-<n>-<名字>.filter;none=不出多档")
    a = ap.parse_args(argv)

    strategy_raw = Path(a.strategy).read_bytes()
    doc = yaml.safe_load(strategy_raw) or {}
    rules = doc.get("rules") or []
    base_text = Path(a.base).read_text(encoding="utf-8")
    known = load_known(Path(a.items), base_text)
    errs = validate(rules, known)
    if errs:
        print("校验失败,未生成过滤器(保留上一版):", file=sys.stderr)
        for e in errs:
            print("  - " + e, file=sys.stderr)
        return 1
    price_rules, skipped, prices_note = [], [], ""
    prices_file = _pick_prices(a.prices)
    if prices_file:
        snapshot = json.loads(Path(prices_file).read_text(encoding="utf-8"))
        prices_note = f"{snapshot.get('league', '?')} @ {snapshot.get('fetched_at', '?')}(poe.ninja)"
        price_rules, skipped = build_price_rules(snapshot, known.base_types)
        tl = Path("data/templates") / Path(prices_file).parent.name / "latest.json"
        if tl.exists():
            price_rules += build_base_rules(json.loads(tl.read_text(encoding="utf-8")))
        perrs = validate(price_rules, known)
        if perrs:
            print("价位档规则校验失败,本次不加价位档:", file=sys.stderr)
            for e in perrs:
                print("  - " + e, file=sys.stderr)
            price_rules = []
    gear_path = Path("data/gear/latest.json") if a.gear == "auto" else (None if a.gear == "none" else Path(a.gear))
    g_rules = []
    if gear_path and gear_path.exists():
        g_rules = gear_rules(json.loads(gear_path.read_text(encoding="utf-8")))
        gerrs = validate(g_rules, known)
        if gerrs:
            print("“我的装备”规则校验失败,本次不加:", file=sys.stderr)
            for e in gerrs:
                print("  - " + e, file=sys.stderr)
            g_rules = []
    version = hashlib.sha256(strategy_raw + json.dumps(g_rules + price_rules, sort_keys=True).encode()).hexdigest()[:12]
    out = build_filter(g_rules + rules + price_rules, base_text, strategy_version=version, prices_note=prices_note)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(out, encoding="utf-8")
    print(f"已生成 {a.out}:{len(g_rules)} 条“我的装备”规则 + {len(rules)} 条策略规则 + {len(price_rules)} 条价位档规则"
          f"({prices_file or '无价格数据'};跳过 {len(skipped)} 个非基底名),strategy-version={version}")
    tiers_dir = None if a.tiers_dir == "none" else Path(a.tiers_dir)
    if tiers_dir and tiers_dir.is_dir():
        all_rules = g_rules + rules + price_rules
        for tf in sorted(tiers_dir.glob("*.filter")):
            tier_out = Path(a.out).parent / f"poe2radar-{tf.stem}.filter"
            tier_out.write_text(build_filter(all_rules, tf.read_text(encoding="utf-8"), strategy_version=version,
                                             prices_note=prices_note), encoding="utf-8")
        print(f"多档:{len(list(tiers_dir.glob('*.filter')))} 份 → {Path(a.out).parent}/poe2radar-<档>.filter")
    return 0


def _pick_prices(arg: str):
    if arg == "none":
        return None
    if arg != "auto":
        return arg
    cands = []
    for f in Path("data/prices").glob("*/latest.json"):
        try:
            fetched = json.loads(f.read_text(encoding="utf-8")).get("fetched_at", "")
        except ValueError:
            continue
        cands.append((f.parent.name not in ("standard", "hardcore"), fetched, str(f)))
    return max(cands)[2] if cands else None


if __name__ == "__main__":
    sys.exit(main())
