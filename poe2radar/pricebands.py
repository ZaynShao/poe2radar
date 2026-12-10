"""按实时价格给“掉落时就能认出来”的物品分价位档,生成过滤器规则(用户 12-11 要求:样式清晰、分类明确、突出值多少钱)。

数据:poe.ninja 快照(data/prices/<联赛>/latest.json,Actions 每 3 小时更新)。
- 可兑换类(通货、预兆、精华、碎片、符文、灵核、偶像、宝石等):按 BaseType 定档。
- 暗金:过滤器分不清同底子的不同暗金,按同底子里最贵的那件定档(宁可多亮,不漏);挂单少于 5 条的不参与(防假价)。
- 只收 trade2 物品表里真实存在的基底名;其余(如带等级的未切割宝石条目)跳过并列出。
档位(Divine):S ≥ 5、A ≥ 1、B ≥ 0.1、C ≥ 0.02;更便宜的不出规则,沿用 NeverSink 默认样式。
注意:这是挂单/兑换估价,不是成交价(G3);它只决定“掉落时多醒目”,不进卖单建议。
"""
from collections import defaultdict
from typing import Dict, List, Optional, Set, Tuple

TIER_MIN_DIV = {"S": 5.0, "A": 1.0, "B": 0.1, "C": 0.02}
MIN_UNIQUE_LISTINGS = 5
EXCHANGE_CATEGORY = {
    "Currency": "currency", "Essences": "currency", "Abyss": "currency", "Expedition": "currency",
    "Delirium": "currency", "Ritual": "currency", "Verisium": "currency",
    "Breach": "fragment", "Fragments": "fragment",
    "Runes": "socketable", "SoulCores": "socketable", "Idols": "socketable",
    "UncutGems": "gem", "LineageSupportGems": "gem",
}
CATEGORY_ORDER = ("currency", "fragment", "socketable", "gem", "unique")


def tier_for(div: Optional[float]) -> Optional[str]:
    if not isinstance(div, (int, float)):
        return None
    for t in ("S", "A", "B", "C"):
        if div >= TIER_MIN_DIV[t]:
            return t
    return None


def build_price_rules(snapshot: Optional[Dict], known_bases: Set[str]) -> Tuple[List[Dict], List[str]]:
    groups: Dict[Tuple[str, str], Set[str]] = defaultdict(set)
    skipped: List[str] = []
    unique_best: Dict[str, float] = {}
    for r in (snapshot or {}).get("rows", []):
        if r.get("source") == "ninja-exchange":
            cat = EXCHANGE_CATEGORY.get(r.get("category"))
            name = r.get("name")
            if not cat:
                continue
            if name not in known_bases:
                skipped.append(name)
                continue
            t = tier_for(r.get("divine"))
            if t:
                groups[(cat, t)].add(name)
        elif r.get("source") == "ninja-unique":
            base = r.get("base_type")
            if (r.get("listings") or 0) < MIN_UNIQUE_LISTINGS or not isinstance(r.get("divine"), (int, float)):
                continue
            if base not in known_bases:
                skipped.append(f"{r.get('name')}({base})")
                continue
            unique_best[base] = max(unique_best.get(base, 0.0), r["divine"])
    for base, div in unique_best.items():
        t = tier_for(div)
        if t:
            groups[("unique", t)].add(base)
    rules = []
    for t in ("S", "A", "B", "C"):
        for cat in CATEGORY_ORDER:
            names = sorted(groups.get((cat, t), ()))
            if not names:
                continue
            match = {"rarity": ["Unique"], "base_type": names} if cat == "unique" else {"base_type": names}
            rules.append({"id": f"price-{cat}-{t.lower()}", "tier": t, "category": cat, "confidence": "price",
                          "action": "highlight", "match": match,
                          "note": f"按 poe.ninja 估价自动分档:{t} 档(≥{TIER_MIN_DIV[t]} Div)"})
    return rules, sorted(set(skipped))


def build_base_rules(templates_latest: Optional[Dict]) -> List[Dict]:
    """白装底子:只取通过市场闸(active)的底子模板,按 82 级(或 ilvl_min)白板的快速成交价分档。
    规则 = 白板 + 物品等级达标 + 底子名;按(档位, 物品等级门槛)分组。"""
    groups: Dict[Tuple[str, int], Set[str]] = defaultdict(set)
    for tid, t in ((templates_latest or {}).get("templates") or {}).items():
        if t.get("kind") != "base" or t.get("gate") != "active" or not t.get("base_type"):
            continue
        tier = tier_for(((t.get("steps") or {}).get("base") or {}).get("qf_div"))
        if tier:
            groups[(tier, int(t.get("ilvl_min") or 82))].add(t["base_type"])
    rules = []
    for (tier, ilvl) in sorted(groups, key=lambda k: ("SABC".index(k[0]), -k[1])):
        rules.append({"id": f"price-base-{tier.lower()}-i{ilvl}", "tier": tier, "category": "rare",
                      "confidence": "price", "action": "highlight",
                      "match": {"rarity": ["Normal"], "item_level_min": ilvl, "base_type": sorted(groups[(tier, ilvl)])},
                      "note": f"白装底子按一口价分档:{tier} 档,物品等级 ≥{ilvl}"})
    return rules
