"""单件查价核心(P2-Task2):物品文字 → 值不值得卖、标多少。

输入有两种:
- 游戏里悬停物品按 Ctrl+C(或 Ctrl+Alt+C 高级复制)得到的繁中文字(PC 热键工具、Duet 备选查价用);
- 交易站 fetch 回来的挂单(每条词条直接带编号,挂单调价用)。
两种都先变成“词条 → 数值”,再算伪属性(总元素抗性、总生命等,规则照 EE2),然后对模板取够得上的最高一档。

只认通过市场闸(active)的模板给价;trial 或可信度 C 只给“需人工”和依据链接(G4 补充)。
本模块只用标准库,PC 上不装依赖也能跑。

用法:python -m poe2radar.appraise --text-file 物品.txt [--repo .]
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from poe2radar.units import fmt_value, unit_values

SEP = "--------"
NUM_RE = re.compile(r"[+-]?\d+(?:\.\d+)?")
# 名字补丁(pc/)加在底子名后面的一段(里面不带空格),如“混沌石 6E”“格擋匕首 白82+13C|物傷≈23E”;
# 12-18 起目标底子的 ★ 放在名字最前面,如“★幻影曲刃 物%≈5D”
LABEL_SUFFIX = re.compile(r"\s+\S*(?:★|≈|(?:<1|\d+(?:\.\d+)?)[CDE])\S*$")
# 装备门槛写的是说明书的品类名,热键认物品用的是 EE2 的分类
CLASS_OF = {"accessory.ring": "Ring", "accessory.amulet": "Amulet", "accessory.belt": "Belt", "armour.boots": "Boots",
            "armour.gloves": "Gloves", "armour.helmet": "Helmet", "armour.chest": "Body Armour", "weapon.dagger": "Dagger"}
AFFIX_ZH = {"prefix": "前缀", "suffix": "后缀"}
MAX_AFFIX = 3         # 稀有装前缀、后缀各 3 条;蓝白装升成稀有后也是这个上限
RANGE_RE = re.compile(r"\([+-]?\d+(?:\.\d+)?-[+-]?\d+(?:\.\d+)?\)")    # 高级复制里的数值区间
SOURCE_TAGS = (("(added rune)", "rune"), ("(implicit)", "implicit"), ("(rune)", "rune"), ("(enchant)", "enchant"),
               ("(fractured)", "fractured"), ("(desecrated)", "desecrated"), ("(crafted)", "crafted"))
EXPLICIT_LIKE = ("explicit", "fractured", "desecrated", "crafted")   # 交易站 explicit 条件也算这几种来源
RARITY = {"普通": "normal", "中": "normal", "魔法": "magic", "稀有": "rare", "傳奇": "unique",
          "通貨": "currency", "寶石": "gem"}

_RES = {"#% to all Elemental Resistances": ("fire", "cold", "lightning"),
        "#% to Fire Resistance": ("fire",), "#% to Cold Resistance": ("cold",),
        "#% to Lightning Resistance": ("lightning",),
        "#% to Fire and Lightning Resistances": ("fire", "lightning"),
        "#% to Fire and Cold Resistances": ("fire", "cold"),
        "#% to Cold and Lightning Resistances": ("cold", "lightning"),
        "#% to Fire and Chaos Resistances": ("fire",), "#% to Cold and Chaos Resistances": ("cold",),
        "#% to Lightning and Chaos Resistances": ("lightning",)}
# 伪属性:交易站 pseudo 编号 → [(EE2 词条, 倍数)]。总生命 = 生命 + 2×力量(照 EE2)
PSEUDO: Dict[str, List[Tuple[str, float]]] = {
    "pseudo.pseudo_total_elemental_resistance": [(r, len(e)) for r, e in _RES.items()],
    "pseudo.pseudo_total_fire_resistance": [(r, 1) for r, e in _RES.items() if "fire" in e],
    "pseudo.pseudo_total_cold_resistance": [(r, 1) for r, e in _RES.items() if "cold" in e],
    "pseudo.pseudo_total_lightning_resistance": [(r, 1) for r, e in _RES.items() if "lightning" in e],
    "pseudo.pseudo_total_life": [("# to maximum Life", 1), ("# to Strength", 2), ("# to all Attributes", 2),
                                 ("# to Strength and Intelligence", 2), ("# to Strength and Dexterity", 2)],
    "pseudo.pseudo_total_energy_shield": [("# to maximum Energy Shield", 1)],
    "pseudo.pseudo_increased_movement_speed": [("#% increased Movement Speed", 1)],
}
PSEUDO_LABEL = {"pseudo.pseudo_total_elemental_resistance": "总元素抗", "pseudo.pseudo_total_fire_resistance": "总火抗",
                "pseudo.pseudo_total_cold_resistance": "总冰抗", "pseudo.pseudo_total_lightning_resistance": "总电抗",
                "pseudo.pseudo_total_life": "总生命", "pseudo.pseudo_total_energy_shield": "总能量护盾",
                "pseudo.pseudo_increased_movement_speed": "移速", "pseudo.pseudo_count_elemental_resistances": "元素抗种数"}


# ---------- 对照表 ----------

def _skeleton(s: str) -> str:
    return NUM_RE.sub("#", re.sub(r"\s+", "", s))


def _stat(zh: Dict, ref: Optional[str]) -> Dict:
    """词条记录:一个数值的在 stats,两个数值(附加 # 至 # 伤害)的在 stats_multi。"""
    return zh["stats"].get(ref) or (zh.get("stats_multi") or {}).get(ref) or {}


def prepare(zh: Dict) -> Dict:
    """给对照表建索引(只建一次):繁中写法骨架 → (词条, 是否取反);交易站编号 → 词条;底子按名字长度排序。"""
    if "_index" in zh:
        return zh
    index: Dict[str, Tuple[str, bool]] = {}
    ids: Dict[str, str] = {}
    for ref, s in zh["stats"].items():
        for text, neg in s["zh"]:
            key = re.sub(r"\s+", "", text).replace("+#", "#")
            if key.count("#") == 1 and not NUM_RE.search(key.replace("#", "")):
                index.setdefault(key, (ref, neg))
        for dom_ids in s["ids"].values():
            for i in dom_ids:
                ids.setdefault(i, ref)
    for ref, s in (zh.get("stats_multi") or {}).items():
        # 两个数值的词条只收“# 至 #”这种区间写法:交易站按两数的平均值筛,查价取同样的值
        keys = [(re.sub(r"\s+", "", text).replace("+#", "#"), neg) for text, neg in s["zh"]]
        keys = [(k, neg) for k, neg in keys if k.count("#") == 2 and "#至#" in k and not NUM_RE.search(k.replace("#", ""))]
        if not keys:
            continue
        for key, neg in keys:
            index.setdefault(key, (ref, neg))
        for dom_ids in s["ids"].values():
            for i in dom_ids:
                ids.setdefault(i, ref)
    zh["_index"], zh["_ids"] = index, ids
    zh["_bases_by_len"] = sorted(zh["bases"], key=len, reverse=True)
    zh["_en"] = {v[0]: v[1] for v in zh["bases"].values()}
    return zh


def _match_mod(line: str, zh: Dict) -> Optional[Dict]:
    src = "explicit"
    for tag, dom in SOURCE_TAGS:
        if line.endswith(tag):
            line, src = line[: -len(tag)].rstrip(), dom
            break
    line = RANGE_RE.sub("", line.replace(" — 無法變動的值", ""))
    nums = NUM_RE.findall(re.sub(r"\s+", "", line))
    if len(nums) not in (1, 2):
        return None
    hit = zh["_index"].get(_skeleton(line))
    if not hit:
        return None
    ref, neg = hit
    v = sum(float(n) for n in nums) / len(nums)       # 两个数值的取平均(见 prepare)
    mod = {"ref": ref, "value": -v if neg else v, "source": src, "text": line}
    if len(nums) == 2:
        mod["pair"] = [float(nums[0]), float(nums[1])]
    return mod


# ---------- 解析物品 ----------

def _resolve_base(names: List[str], rarity: Optional[str], zh: Dict) -> Optional[str]:
    if not names:
        return None
    cand = names[-1]
    if cand in zh["bases"]:
        return cand
    for b in zh["_bases_by_len"]:          # 魔法物品:名字里夹着前后缀,取最长的底子名
        if b in cand:
            return b
    return None


def parse_text(text: str, zh: Dict) -> Dict:
    zh = prepare(zh)
    lines = [l.strip() for l in text.replace("\r\n", "\n").split("\n")]
    sections: List[List[str]] = [[]]
    for l in lines:
        if l == SEP:
            sections.append([])
        elif l:
            sections[-1].append(l)
    item = {"rarity": None, "item_class": None, "name": None, "base_zh": None, "base_en": None, "category": None,
            "ilvl": None, "corrupted": False, "unidentified": False, "fractured": False, "mods": [], "affixes": None}
    affixes = {"prefix": 0, "suffix": 0}      # 高级复制(Ctrl+Alt+C)每条词缀前有一行 { 前綴詞綴 … } / { 後綴詞綴 … }
    names: List[str] = []
    for l in sections[0]:
        if l.startswith("物品種類:"):
            item["item_class"] = l.split(":", 1)[1].strip()
        elif l.startswith("稀有度:"):
            r = l.split(":", 1)[1].strip()
            item["rarity"] = RARITY.get(r, r)
        else:
            names.append(LABEL_SUFFIX.sub("", l).lstrip("★"))      # 12-18 起 ★ 放名字最前面
    item["name"] = " ".join(names) or None
    base = _resolve_base(names, item["rarity"], zh)
    if base:
        item["base_zh"] = base
        item["base_en"], item["category"] = zh["bases"][base]
    for sec in sections[1:]:
        for l in sec:
            if l.startswith("物品等級:"):
                m = NUM_RE.search(l)
                item["ilvl"] = int(m.group()) if m else None
            elif l == "已汙染":
                item["corrupted"] = True
            elif l.startswith("未鑑定"):
                item["unidentified"] = True
            elif l == "破裂之物":
                item["fractured"] = True
            elif l.startswith("{"):
                kind = "prefix" if "前綴" in l else ("suffix" if "後綴" in l else None)
                if kind:
                    affixes[kind] += 1
                    item["affixes"] = affixes
            else:
                m = _match_mod(l, zh)
                if m:
                    item["mods"].append(m)
                    item["fractured"] = item["fractured"] or m["source"] == "fractured"
    return item


def item_from_listing(row: Dict, zh: Dict) -> Dict:
    """挂单(listings.item_row 的一行)→ 与 parse_text 同样的结构。"""
    zh = prepare(zh)
    mods = []
    for sid, v in row.get("stats") or []:
        dom = sid.split(".", 1)[0]
        mods.append({"ref": zh["_ids"].get(sid), "id": sid, "value": v, "source": dom})
    return {"rarity": (row.get("rarity") or "").lower() or None, "base_en": row.get("base_type"),
            "base_zh": None, "category": zh["_en"].get(row.get("base_type")), "ilvl": row.get("ilvl"),
            "corrupted": bool(row.get("corrupted")), "unidentified": False,
            "fractured": any(m["source"] == "fractured" for m in mods), "mods": mods}


def stat_values(item: Dict, zh: Dict) -> Dict[str, float]:
    """词条 → 数值:交易站编号(explicit.stat_X 等)、EE2 词条名、伪属性三种键都有。"""
    zh = prepare(zh)
    vals: Dict[str, float] = {}

    def add(k, v):
        vals[k] = vals.get(k, 0.0) + v

    for m in item["mods"]:
        ref, v, src = m.get("ref"), m["value"], m["source"]
        ids = [m["id"]] if m.get("id") else (_stat(zh, ref).get("ids", {}).get(src) or [])
        for i in ids:
            suffix = i.split(".", 1)[1]
            add(f"{src}.{suffix}", v)
            if src in EXPLICIT_LIKE and src != "explicit":
                add(f"explicit.{suffix}", v)
        if ref:
            add(ref, v)
    for pid, parts in PSEUDO.items():
        total = sum(vals.get(r, 0.0) * k for r, k in parts)
        if total:
            vals[pid] = total
    n = sum(1 for e in ("fire", "cold", "lightning") if vals.get(f"pseudo.pseudo_total_{e}_resistance", 0) > 0)
    if n:
        vals["pseudo.pseudo_count_elemental_resistances"] = float(n)
    return vals


def _pairs(item: Dict, zh: Dict) -> Dict[str, List[float]]:
    """两个数值的词条原值 {交易站编号: [第一个数, 第二个数]}:说明书按第一个数分档,装备门槛提示要用它。"""
    out: Dict[str, List[float]] = {}
    for m in item["mods"]:
        if not m.get("pair"):
            continue
        src = m["source"]
        for i in _stat(zh, m.get("ref")).get("ids", {}).get(src) or []:
            suffix = i.split(".", 1)[1]
            out[f"{src}.{suffix}"] = m["pair"]
            if src in EXPLICIT_LIKE:
                out[f"explicit.{suffix}"] = m["pair"]
    return out


# ---------- 对模板 ----------

def _template_fits(item: Dict, t: Dict) -> bool:
    cat, ic = t.get("category"), item.get("category") or ""
    if not cat and t.get("kind", "rare") != "base":
        return False                        # 旧数据没有 category,宁可不配也不乱配
    if cat and not (ic == cat or ic.startswith(cat + ".")):
        return False
    r = t.get("rarity")
    if r == "nonunique":
        if item.get("rarity") == "unique":
            return False
    elif r and item.get("rarity") != r:
        return False
    if t.get("exclude_corrupted") and item.get("corrupted"):
        return False
    if t.get("kind") == "base":
        return item.get("base_en") == t.get("base_type") and (item.get("ilvl") or 0) >= (t.get("ilvl_min") or 0)
    if t.get("base_type") and item.get("base_en") != t.get("base_type"):
        return False                        # 按某个底子抽样的稀有装模板只套到那个底子(同类别别的底子价不一样)
    return True


def _step_ok(step: Dict, vals: Dict[str, float]) -> bool:
    for f in step.get("filters") or []:
        v = vals.get(f["stat"], 0.0)
        if f.get("min") is not None and v < f["min"]:
            return False
        if f.get("max") is not None and v > f["max"]:
            return False
    return True


def step_label(key: str, zh: Dict) -> str:
    if key == "base":
        return "基础条件"
    m = re.match(r"^(.+)>=(-?[\d.]+)$", key)
    if not m:
        return key
    sid, v = m.group(1), m.group(2)
    if sid in PSEUDO_LABEL:
        return f"{PSEUDO_LABEL[sid]} ≥{v}"
    ref = prepare(zh)["_ids"].get(sid)
    text = _stat(zh, ref)["zh"][0][0] if ref else sid
    if text.count("#") == 2:
        return f"{text}(两数平均 ≥{v})"
    return text.replace("#", f"≥{v}")


def _craft_flags(item: Dict) -> List[str]:
    if item.get("rarity") not in ("normal", "magic", "rare"):
        return []
    out = []
    if item.get("fractured"):
        out.append("带破裂词缀(做装底子)")
    if (item.get("ilvl") or 0) >= 82:
        out.append("物品等级 ≥82(能出最高档词缀)")
    n_exp = sum(1 for m in item.get("mods", []) if m["source"] in EXPLICIT_LIKE)
    if item.get("rarity") == "rare" and not item.get("corrupted") and n_exp < 6:
        out.append(f"只有 {n_exp} 条词缀,还有空位可做")
    return out


def appraise(item: Dict, latest: Optional[Dict], zh: Dict) -> Dict:
    res = {"verdict": None, "price": None, "qf_div": None, "qp_div": None, "confidence": None, "template": None,
           "step": None, "evidence_url": None, "sampled": None, "notes": [], "flags": _craft_flags(item),
           "near": [], "base_hint": None,
           "base": item.get("base_zh") or item.get("base_en"), "ilvl": item.get("ilvl")}
    if item.get("rarity") in ("currency", "gem", "unique"):
        res["verdict"] = "不在查价范围"
        res["notes"].append("通货看名字后的价签;传奇和宝石暂不估价")
        return res
    if not item.get("base_en"):
        res["verdict"] = "认不出底子"
        res["notes"].append("不是装备,或识别数据(data/ref/zh-Hant.json)比游戏旧,需要更新")
        return res
    if item.get("unidentified"):
        res["notes"].append("未鉴定:只按底子和物品等级查,鉴定后再查一次")
    if not latest:
        res["verdict"] = "需人工"
        res["notes"].append("还没有模板价格数据")
        return res
    vals = stat_values(item, zh)
    priced, cheap, pending = [], [], []
    for tid, t in sorted((latest.get("templates") or {}).items()):
        if not _template_fits(item, t):
            continue
        steps = t.get("steps") or {}
        if "base" not in steps and t.get("require") is not None:
            steps = {"base": {"filters": t["require"]}}      # 还没抽过的新模板:按基础条件判断命中,没有价
        if "base" not in steps or not _step_ok(steps["base"], vals):
            continue
        ok = [(k, s) for k, s in steps.items() if _step_ok(s, vals)]
        if t.get("gate") != "active":
            pending.append((tid, t, ok))
            continue
        higher = [k for k, _ in ok if k != "base"]
        for k, s in ok:
            v = (s.get("verdict") or {}).get("verdict")
            if v == "值得" and s.get("qf_div"):
                priced.append((s["qf_div"], tid, k, s, len(higher)))
            elif v == "不值得":
                cheap.append((tid, k, s))
            else:
                pending.append((tid, t, [(k, s)]))
    if priced:
        qf, tid, k, s, n_higher = max(priced, key=lambda x: x[0])
        res.update(verdict="值得卖", price=(s.get("verdict") or {}).get("price"), qf_div=qf, qp_div=s.get("qp_div"),
                   confidence=s.get("confidence"), template=tid, step=k, evidence_url=s.get("evidence_url"),
                   sampled=s.get("ts"))
        if n_higher >= 2:
            res["notes"].append("同时够到模板里 2 个以上更高档,可能比建议价更值钱,点依据链接再看看")
        return res
    if cheap:
        tid, k, s = cheap[0]
        res.update(verdict="不值得", template=tid, step=k, evidence_url=s.get("evidence_url"), sampled=s.get("ts"))
        res["notes"].append(f"对上的档位一口价低于最小计价单位({latest.get('min_list_div', 0.05)} Div)")
        return res
    if pending:
        tid, t, ok = pending[0]
        k, s = max(ok, key=lambda x: x[1].get("qf_div") or 0)
        res.update(verdict="需人工", template=tid, step=k, evidence_url=s.get("evidence_url"), sampled=s.get("ts"),
                   confidence=s.get("confidence"), tag=t.get("tag"))
        if not s.get("ts"):
            res["notes"].append("模板还在试运行,还没抽过样,不给价;" + ("去交易站搜同底子白板看看" if t.get("kind") == "base"
                                                                      else "去交易站按这几条词缀查一下"))
        else:
            why = "模板还在试运行,价格没通过市场闸" if t.get("gate") != "active" else "可信度不够(样本少或价格太散)"
            res["notes"].append(f"{why},不给价;点依据链接自己看同类挂单")
        return res
    res["verdict"] = "没有匹配的模板"
    res["near"] = _near(item, latest, vals)
    res["base_hint"] = _base_hint(item, latest)
    if res["near"]:
        res["evidence_url"] = res["near"][0].get("evidence_url")
    else:
        res["notes"].append("现有模板没覆盖这件,不代表不值钱;词缀好的话去交易站按词条查一下")
    return res


def _near(item: Dict, latest: Dict, vals: Dict[str, float]) -> List[Dict]:
    """没全中的词缀组合(用户 12-16:整套命中的概率太低,要说中了几条、缺哪条、补齐后值多少)。
    只看每个组合的基础条件;蓝装按“做成稀有装”算。最多给两个:中的比例高的在前,其次价高的在前。"""
    out = []
    for tid, t in sorted((latest.get("templates") or {}).items()):
        if t.get("kind", "rare") == "base" or (t.get("base_type") and t["base_type"] != item.get("base_en")):
            continue
        probe = dict(item, rarity="rare") if item.get("rarity") == "magic" and t.get("rarity") == "rare" else item
        if not _template_fits(probe, t):
            continue
        steps = t.get("steps") or {}
        s = steps.get("base") or {}
        conds = s.get("filters") if "filters" in s else t.get("require")   # 还没抽过的新模板用 latest 里写的基础条件
        fs = [f for f in conds or [] if f.get("min") is not None]
        ok = [f for f in fs if _step_ok({"filters": [f]}, vals)]
        if not ok or (len(ok) == len(fs) and probe is item):   # 蓝装全中也要说(稀有装全中走主流程)
            continue
        key = lambda f: f"{f['stat']}>={f['min']:g}"
        miss = {key(f) for f in fs if f not in ok}
        # 补齐缺的这几条之后够得到的档位:该档自己多出来的条件这件已经满足
        reach = [st for st in steps.values()
                 if {key(f) for f in st.get("filters") or [] if f.get("min") is not None
                     and not _step_ok({"filters": [f]}, vals)} <= miss]
        verdicts = {(st.get("verdict") or {}).get("verdict") for st in reach}
        worth = [st["qf_div"] for st in reach if (st.get("verdict") or {}).get("verdict") == "值得" and st.get("qf_div")]
        state = ("trial" if t.get("gate") != "active" else "priced" if worth else
                 "cheap" if verdicts == {"不值得"} else "unsure")
        out.append({"template": tid, "tag": t.get("tag"), "hit": len(ok), "total": len(fs), "ok": [key(f) for f in ok],
                    "miss": [{"key": key(f), "have": vals.get(f["stat"], 0.0)} for f in fs if f not in ok],
                    "state": state, "qf_div": max(worth) if state == "priced" else None,
                    "evidence_url": s.get("evidence_url")})
    out.sort(key=lambda n: (-n["hit"] / n["total"], -(n["qf_div"] or 0), n["template"]))
    return out[:2]


def _base_hint(item: Dict, latest: Dict) -> Optional[Dict]:
    """名字上写着“白82+13C”的底子,这件物品等级不够时说清楚要多少级才值这个价。"""
    for tid, t in sorted((latest.get("templates") or {}).items()):
        q = ((t.get("steps") or {}).get("base") or {}).get("qf_div")
        if (t.get("kind") == "base" and t.get("gate") == "active" and q and t.get("base_type") == item.get("base_en")
                and item.get("rarity") == "normal" and (item.get("ilvl") or 0) < (t.get("ilvl_min") or 0)):
            return {"ilvl_min": t["ilvl_min"], "qf_div": q}
    return None


# ---------- 显示 ----------

def _money(x_div: Optional[float], values: Optional[Dict[str, float]]) -> str:
    if x_div is None:
        return "-"
    if not values:
        return f"{x_div:.3g} Div"
    return fmt_value(x_div, values)


FRESH_HOURS = 24      # 角色快照超过这么久就不拿来和身上的装备比(用户 12-16:“前提是人物信息是新的”)


def snapshot_age_hours(gear: Optional[Dict], now: Optional[datetime] = None) -> Optional[float]:
    """角色快照(data/gear/latest.json 的 build.fetched_at)是几小时前读的;没有记录返回 None。"""
    ts = ((gear or {}).get("build") or {}).get("fetched_at")
    try:
        t = datetime.strptime(ts or "", "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return ((now or datetime.now(timezone.utc)) - t).total_seconds() / 3600


def snapshot_fresh(gear: Optional[Dict], now: Optional[datetime] = None) -> bool:
    age = snapshot_age_hours(gear, now)
    return age is not None and age <= FRESH_HOURS


def tier_index(tiers: List[Dict], value: Optional[float]) -> Optional[int]:
    """数值够得上的最好一档在 tiers 里的位置(tiers 从 T1 排起);够不上最低档或没有数值返回 None。"""
    if value is None:
        return None
    return next((i for i, t in enumerate(tiers) if abs(value) >= min(t["min"], t["max"])), None)


def _ago(ts: Optional[str], now: Optional[datetime] = None) -> str:
    if not ts:
        return ""
    try:
        t = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return ""
    h = ((now or datetime.now(timezone.utc)) - t).total_seconds() / 3600
    return f"{h:.0f} 小时前抽样" if h < 48 else f"{h / 24:.0f} 天前抽样"


def format_tip(res: Dict, zh: Dict, div_ex: Optional[float] = None, now: Optional[datetime] = None,
               values: Optional[Dict[str, float]] = None) -> List[str]:
    values = values or (unit_values(div_ex) if div_ex else None)
    head = f"{res.get('base') or '?'}" + (f" · 物品等级 {res['ilvl']}" if res.get("ilvl") else "")
    out = [head]
    v = res["verdict"]
    if v == "值得卖":
        out.append(f"值得卖 · 建议标价 {res.get('price') or _money(res['qf_div'], values)}(快卖)"
                   f" / 耐心价 {_money(res.get('qp_div'), values)} · 可信度 {res.get('confidence')}")
    elif v == "没有匹配的模板" and res.get("near"):
        full = any(n["hit"] == n["total"] for n in res["near"])
        out.append("蓝装已带齐值钱组合的基础词缀,可以做成稀有装" if full else "接近组合,没全中")
    else:
        out.append(v)
    if res.get("template"):
        out.append(f"依据:{res['template']}" + (f"({res['tag']})" if res.get("tag") else "")
                   + f" · {step_label(res['step'], zh)}"
                   + (f" · {_ago(res.get('sampled'), now)}" if res.get("sampled") else ""))
    out += res.get("notes") or []
    out += res.get("gear") or []            # 和自己 BD 有关的先说,再说能不能卖
    for n in res.get("near") or []:
        full = n["hit"] == n["total"]
        name = n.get("tag") or n["template"]
        out.append(" · ".join([f"蓝装已带齐:{name} {n['hit']}/{n['total']}" if full
                               else f"接近:{name} 中 {n['hit']}/{n['total']}"]
                              + ["✓" + step_label(k, zh) for k in n["ok"]]
                              + [f"✗{step_label(m['key'], zh)}(现 {m['have']:g})" for m in n["miss"]]))
        out.append({"priced": f"  {'做成稀有装后理想价' if full else '补齐后理想价'} ≈{_money(n.get('qf_div'), values)}(不是这件的实价)",
                    "trial": "  模板还在试运行,没有价", "cheap": "  补齐后也低于最小计价单位,不值得",
                    "unsure": "  可信度不够,没有价"}[n["state"]])
    h = res.get("base_hint")
    if h:
        out.append(f"这个底子的白板要物品等级 ≥{h['ilvl_min']} 才值 {_money(h['qf_div'], values)}(这件 {res.get('ilvl')})")
    if res.get("flags"):
        out.append("做装潜力:" + ";".join(res["flags"]))
    if res.get("evidence_url"):
        out.append("(点这个提示打开依据链接)")
    return out


# ---------- 优先词缀(BM-C2/C3,2026-12-18):热键只答“优先看有没有以下词缀”,防具按底子防御类型分开 ----------

DEFENCE = {"str_armour": "ar", "dex_armour": "ev", "int_armour": "es", "str_dex_armour": "ar_ev",
           "str_int_armour": "ar_es", "dex_int_armour": "ev_es", "str_dex_int_armour": "ar_ev_es"}


def defence_of(base_en: Optional[str], bases: Optional[Dict]) -> Optional[str]:
    """底子的防御类型(说明书底子数据的标签):ar 护甲 / ev 闪避 / es 能量护盾,两两组合用下划线连;不是防具返回 None。"""
    tags = ((bases or {}).get(base_en or "") or {}).get("tags") or []
    return next((DEFENCE[t] for t in tags if t in DEFENCE), None)


def prepare_priority(doc: Optional[Dict], bases: Optional[Dict]) -> Dict:
    return {"groups": (doc or {}).get("groups") or [], "bases": bases or {}}


def priority_for(item: Dict, prio: Optional[Dict]) -> Optional[Dict]:
    """这件装备该看哪张优先词缀表:类别对得上;写了 defence 的还要底子防御类型一致;越具体的越优先。"""
    ic = item.get("category") or ""
    if not prio or not ic:
        return None
    d = defence_of(item.get("base_en"), prio.get("bases"))
    best = None
    for g in prio.get("groups") or []:
        cat = g.get("category") or ""
        if not (ic == cat or ic.startswith(cat + ".")) or (g.get("defence") and g["defence"] != d):
            continue
        score = (bool(g.get("defence")), len(cat))
        if best is None or score > best[0]:
            best = (score, g)
    return best[1] if best else None


def priority_lines(item: Dict, group: Dict, zh: Dict) -> List[Dict]:
    vals = stat_values(item, zh)
    out = []
    for p in group.get("priority") or []:
        seen = [vals[k] for k in [p["stat"]] + list(p.get("also") or []) if vals.get(k) is not None]   # also:等价编号
        have, need = (max(seen) if seen else None), p.get("min")
        out.append({"stat": p["stat"], "min": need, "have": have,
                    "ok": have is not None and (need is None or have >= need)})
    return out


def format_brief(res: Dict, zh: Dict, div_ex: Optional[float] = None, values: Optional[Dict[str, float]] = None) -> List[str]:
    """热键用的简洁提示(用户 12-18):有价就给价,然后只列这类装备优先看的词缀,这件有的打 ✓。"""
    values = values or (unit_values(div_ex) if div_ex else None)
    out = [f"{res.get('base') or '?'}" + (f" · 物品等级 {res['ilvl']}" if res.get("ilvl") else "")]
    v = res["verdict"]
    if v in ("认不出底子", "不在查价范围"):
        return out + [v] + (res.get("notes") or [])
    if v == "值得卖":
        out.append(f"值得卖 · 建议标价 {res.get('price') or _money(res['qf_div'], values)}(快卖)"
                   f" / 耐心价 {_money(res.get('qp_div'), values)} · 可信度 {res.get('confidence')}")
    p = res.get("priority")
    if not p:
        out.append("这类装备还没整理优先词缀")
    else:
        out.append(f"优先看有没有以下词缀({p['label']}):")
        for i, l in enumerate(p["lines"], 1):
            label = step_label(f"{l['stat']}>={l['min']:g}", zh) if l.get("min") is not None else _bare_label(l["stat"], zh)
            if l["ok"]:
                label += f" ✓(这件 {l['have']:g})"
            elif l["have"] is not None:
                label += f" · 这件 {l['have']:g},不够"
            out.append(f"{i}. {label}")
    if v == "值得卖" and res.get("evidence_url"):
        out.append("(点这个提示打开依据链接)")
    return out


def _bare_label(sid: str, zh: Dict) -> str:
    """没写档位门槛的词缀:去掉数字占位,如“#最大生命”→“最大生命”、“攻擊附加#至#物理傷害”→“攻擊附加物理傷害”。"""
    if sid in PSEUDO_LABEL:
        return PSEUDO_LABEL[sid]
    ref = prepare(zh)["_ids"].get(sid)
    text = _stat(zh, ref)["zh"][0][0] if ref else sid
    return re.sub(r"#%?(至#%?)?", "", text).strip()


PRIORITY_DEFENCE = set(DEFENCE.values())


def validate_priority(doc: Dict, known) -> List[str]:
    """strategy/mod_priority.json 的格式校验(known = templates.load_known)。"""
    errs, seen = [], set()
    for g in (doc or {}).get("groups") or []:
        p = f"[{g.get('id', '?')}] "
        if g.get("id") in seen:
            errs.append(p + "id 重复")
        seen.add(g.get("id"))
        if not str(g.get("label") or "").strip():
            errs.append(p + "缺 label(热键里显示的品类名)")
        if g.get("category") not in known.categories:
            errs.append(p + f"未知 category:{g.get('category')}")
        if g.get("defence") is not None and g["defence"] not in PRIORITY_DEFENCE:
            errs.append(p + f"defence 只能是 {'/'.join(sorted(PRIORITY_DEFENCE))}")
        if not g.get("priority"):
            errs.append(p + "priority 至少一条")
        for x in g.get("priority") or []:
            for sid in [x.get("stat")] + list(x.get("also") or []):
                if sid not in known.stats:
                    errs.append(p + f"未知 stat:{sid}")
            if x.get("min") is not None and not isinstance(x["min"], (int, float)):
                errs.append(p + f"min 必须是数字:{x}")
        if not str(g.get("evidence") or "").strip():
            errs.append(p + "缺 evidence(依据:搜索存档、出现件数)")
    return errs


# ---------- 读数据 ----------

def load_context(repo: Path) -> Dict:
    """读对照表和最新一份模板价格(多个联赛时取更新时间最新的)。"""
    repo = Path(repo)
    zh = prepare(json.loads((repo / "data/ref/zh-Hant.json").read_text(encoding="utf-8")))
    latest = None
    for f in sorted((repo / "data/templates").glob("*/latest.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        if latest is None or (d.get("updated") or "") > (latest.get("updated") or ""):
            latest = d
    gp = repo / "data/gear/latest.json"
    gear = json.loads(gp.read_text(encoding="utf-8")) if gp.exists() else None
    pp, bp = repo / "strategy/mod_priority.json", repo / "data/ref/book/bases.json"
    prio = prepare_priority(json.loads(pp.read_text(encoding="utf-8")) if pp.exists() else None,
                            json.loads(bp.read_text(encoding="utf-8")) if bp.exists() else None)
    return {"zh": zh, "latest": latest, "gear": gear, "priority": prio}


def _tier_of(m: Dict, v: float) -> Optional[int]:
    return next((x["tier"] for x in m["tiers"] if min(x["min"], x["max"]) <= abs(v) <= max(x["min"], x["max"])), None)


def _need_ok(m: Dict, v: float) -> bool:
    n, tier = m["need"], _tier_of(m, v)
    return (tier is not None and tier <= int(n[1:])) if n.startswith("T") else abs(v) >= float(n[1:])


def _can_still_roll(item: Dict, m: Dict) -> str:
    """缺的这条还能不能做出来:看污染、物品等级够到第几档、这类词缀还有没有空位。"""
    if item.get("corrupted"):
        return "已污染,做不了"
    il = item.get("ilvl") or 0
    best = next((t for t in m.get("tiers") or [] if t["level"] <= il), None)
    if best is None:
        return f"物品等级 {il} 出不了这条"
    reach = f"物品等级 {il} 最高 T{best['tier']}" + (f",够不到目标 {m['need']}" if il < (m.get("need_level") or 0) else "")
    counts, kind = item.get("affixes"), m.get("affix")
    if counts and kind in counts:
        if counts[kind] >= MAX_AFFIX:
            return f"{AFFIX_ZH[kind]}已满,出不了"
        return f"还能出:{AFFIX_ZH[kind]}有空位,{reach}"
    n = sum(1 for x in item.get("mods") or [] if x.get("source") in EXPLICIT_LIKE)
    if n >= 2 * MAX_AFFIX:
        return f"{n} 条词缀已满,出不了"
    return f"{reach};有没有空位用 Ctrl+Alt+C 复制再查"


def _worn(m: Dict, v: float) -> str:
    """和身上那件的同一条词缀比档位。"""
    cur, tiers = m.get("current"), m.get("tiers") or []
    if cur is None:
        return " · 身上没有这条"
    kc, ki = tier_index(tiers, cur), tier_index(tiers, v)
    if kc is None or ki is None:
        return f" · 身上 {cur:g}"
    d = kc - ki
    return f" · 身上 T{tiers[kc]['tier']}({cur:g})," + (f"这件高 {d} 档" if d > 0 else f"这件低 {-d} 档" if d < 0 else "同档")


def _mod_line(item: Dict, m: Dict, vals: Dict[str, float], pairs: Dict[str, List[float]], fresh: bool,
              zh: Dict) -> Tuple[str, bool]:
    if m.get("any_of"):
        hit = [(a, vals.get(a["stat"])) for a in m["any_of"]]
        hit = [v for a, v in hit if v is not None and _need_ok(a, v)]
        return ("  任一(" + " / ".join(a.get("zh") or a["trade_text"] for a in m["any_of"]) + ")"
                + (f" {hit[0]:g}✓" if hit else "✗")), bool(hit)
    ref = zh.get("_ids", {}).get(m["stat"])
    name = m.get("zh") or (_stat(zh, ref)["zh"][0][0] if ref else None) or m["trade_text"]
    v = vals.get(m["stat"])
    if v is None:
        return f"  {name} 没有✗ 目标 {m['need']} · {_can_still_roll(item, m)}", False
    pair = pairs.get(m["stat"])
    shown = f"{pair[0]:g} 至 {pair[1]:g}" if pair else f"{v:g}"
    if pair and m["need"].startswith("T"):
        v = pair[0]                         # 说明书按第一个数分档
    tier, ok = _tier_of(m, v), _need_ok(m, v)
    return (f"  {name} " + (f"T{tier}" if tier else "档外") + f"({shown})" + ("✓" if ok else "✗") + f" 目标 {m['need']}"
            + (_worn(m, v) if fresh else "")), ok


def gear_notes(item: Dict, gear: Optional[Dict], zh: Dict, now: Optional[datetime] = None) -> List[str]:
    """装备门槛:这件是目标底子(或目标品类)时,核心词缀逐条说有没有、第几档、缺的还能不能做;
    角色快照够新才和身上那件比。同一个部位写了几个换装点时只看最后一个。"""
    if not gear or not item.get("base_en"):
        return []
    cls = CLASS_OF.get(item.get("category") or "")
    latest: Dict[str, Tuple[int, Dict]] = {}
    for t in gear.get("targets") or []:
        entry = next((b for b in t.get("bases") or [] if b["base"] == item["base_en"]), None) or \
            next((c for c in t.get("classes") or [] if cls and c["class"] == cls), None)
        if entry and t.get("priority", 99) >= latest.get(t["slot"], (-1, None))[0]:
            latest[t["slot"]] = (t.get("priority", 99), entry)
    if not latest:
        return []
    fresh = snapshot_fresh(gear, now)
    vals, pairs = stat_values(item, zh), _pairs(item, zh)
    blocks: Dict[Tuple, List[str]] = {}      # 写法完全一样的部位(主副手、两个戒指)并成一段
    for slot, (_, e) in sorted(latest.items()):
        lines = [_mod_line(item, m, vals, pairs, fresh, zh) for m in e.get("mods") or []]
        il = item.get("ilvl")
        lv = (f"物品等级 {il} 够" if il is not None and il >= e["ilvl_min"]
              else f"物品等级 {il if il is not None else '?'} 不够(要 ≥{e['ilvl_min']})")
        body = (f"核心 {len(lines)} 条中 {sum(ok for _, ok in lines)} 条;{lv}",) + tuple(text for text, _ in lines)
        blocks.setdefault(body, []).append(slot)
    out = []
    for body, slots in blocks.items():
        out.append(f"后续有用:{' / '.join(slots)} · {body[0]}")
        out += body[1:]
    if not fresh:
        age = snapshot_age_hours(gear, now)
        level = (gear.get("build") or {}).get("level")
        out.append("没有角色快照的时间,没和身上比" if age is None else
                   "角色快照是 " + (f"{age:.0f} 小时" if age < 48 else f"{age / 24:.0f} 天") + "前的"
                   + (f"({level} 级)" if level else "") + ",没和身上比")
    return out


def appraise_text(text: str, ctx: Dict) -> Dict:
    item = parse_text(text, ctx["zh"])
    res = appraise(item, ctx["latest"], ctx["zh"])
    res["gear"] = gear_notes(item, ctx.get("gear"), ctx["zh"])
    g = priority_for(item, ctx.get("priority")) if res["verdict"] not in ("认不出底子", "不在查价范围") else None
    res["priority"] = {"label": g["label"], "lines": priority_lines(item, g, ctx["zh"])} if g else None
    return res


def looks_like_item(text: str) -> bool:
    return bool(text) and ("稀有度:" in text or "物品種類:" in text) and SEP in text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--text-file", required=True)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--detail", action="store_true", help="详细版(接近组合、和身上装备比等);默认只给价和优先词缀")
    a = ap.parse_args(argv)
    ctx = load_context(Path(a.repo))
    text = Path(a.text_file).read_text(encoding="utf-8-sig")
    if not looks_like_item(text):
        print("这不像游戏里复制出的物品文字(悬停物品按 Ctrl+C)")
        return 1
    res = appraise_text(text, ctx)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print(f"[{(ctx['latest'] or {}).get('league', '?')}]")
        fmt = format_tip if a.detail else format_brief
        print("\n".join(fmt(res, ctx["zh"], (ctx["latest"] or {}).get("div_ex"), values=(ctx["latest"] or {}).get("unit_div"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
