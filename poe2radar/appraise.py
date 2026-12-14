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
# 名字标价补丁(pc/)给底子名加的价签,如“藍玉戒指 3E”“神聖石 <1E”
PRICE_SUFFIX = re.compile(r"\s+(?:<1|\d+(?:\.\d+)?)[CDE]$")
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
            "ilvl": None, "corrupted": False, "unidentified": False, "fractured": False, "mods": []}
    names: List[str] = []
    for l in sections[0]:
        if l.startswith("物品種類:"):
            item["item_class"] = l.split(":", 1)[1].strip()
        elif l.startswith("稀有度:"):
            r = l.split(":", 1)[1].strip()
            item["rarity"] = RARITY.get(r, r)
        else:
            names.append(PRICE_SUFFIX.sub("", l))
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
            elif not l.startswith("{"):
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
                   confidence=s.get("confidence"))
        why = "模板还在试运行,价格没通过市场闸" if t.get("gate") != "active" else "可信度不够(样本少或价格太散)"
        res["notes"].append(f"{why},不给价;点依据链接自己看同类挂单")
        return res
    res["verdict"] = "没有匹配的模板"
    res["notes"].append("现有模板没覆盖这件,不代表不值钱;词缀好的话去交易站按词条查一下")
    return res


# ---------- 显示 ----------

def _money(x_div: Optional[float], values: Optional[Dict[str, float]]) -> str:
    if x_div is None:
        return "-"
    if not values:
        return f"{x_div:.3g} Div"
    return fmt_value(x_div, values)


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
    else:
        out.append(v)
    if res.get("template"):
        out.append(f"依据:{res['template']} · {step_label(res['step'], zh)}"
                   + (f" · {_ago(res.get('sampled'), now)}" if res.get("sampled") else ""))
    out += res.get("notes") or []
    out += res.get("gear") or []
    if res.get("flags"):
        out.append("做装潜力:" + ";".join(res["flags"]))
    if res.get("evidence_url"):
        out.append("(点这个提示打开依据链接)")
    return out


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
    return {"zh": zh, "latest": latest, "gear": gear}


def _tier_of(m: Dict, v: float) -> Optional[int]:
    return next((x["tier"] for x in m["tiers"] if min(x["min"], x["max"]) <= abs(v) <= max(x["min"], x["max"])), None)


def _need_ok(m: Dict, v: float) -> bool:
    n, tier = m["need"], _tier_of(m, v)
    return (tier is not None and tier <= int(n[1:])) if n.startswith("T") else abs(v) >= float(n[1:])


def gear_notes(item: Dict, gear: Optional[Dict], zh: Dict) -> List[str]:
    """装备门槛:物品底子是目标底子时,说明哪些词缀后续有用、到第几档、物品等级够不够。"""
    out = []
    if not gear or not item.get("base_en"):
        return out
    vals, pairs = stat_values(item, zh), _pairs(item, zh)
    for t in gear.get("targets") or []:
        for b in t.get("bases") or []:
            if b["base"] != item["base_en"]:
                continue
            parts = []
            for m in b["mods"]:
                if m.get("any_of"):
                    sub = [(a, vals.get(a["stat"])) for a in m["any_of"]]
                    hit = [(a, v) for a, v in sub if v is not None and _need_ok(a, v)]
                    parts.append("任一(" + " / ".join(a.get("zh") or a["trade_text"] for a in m["any_of"]) + ")"
                                 + (f" {hit[0][1]:g}✓" if hit else "✗"))
                    continue
                v = vals.get(m["stat"])
                if v is None:
                    parts.append(f"{m.get('zh') or m['trade_text']} 没有✗")
                    continue
                pair = pairs.get(m["stat"])
                shown = f"{pair[0]:g} 至 {pair[1]:g}" if pair else f"{v:g}"
                if pair and m["need"].startswith("T"):
                    v = pair[0]                     # 说明书按第一个数分档
                tier = _tier_of(m, v)
                ok = _need_ok(m, v)
                parts.append(f"{m.get('zh') or m['trade_text']} " + (f"T{tier}" if tier else "档外") + f"({shown})"
                             + ("✓" if ok else "✗"))
            need = "、".join(m["need"] for m in b["mods"])
            il = item.get("ilvl")
            lv = (f"物品等级 {il} 够" if il is not None and il >= b["ilvl_min"]
                  else f"物品等级 {il if il is not None else '?'} 不够(要 ≥{b['ilvl_min']})")
            out.append(f"后续有用:{t['slot']} · {';'.join(parts)},目标 {need};{lv}")
    return out


def appraise_text(text: str, ctx: Dict) -> Dict:
    item = parse_text(text, ctx["zh"])
    res = appraise(item, ctx["latest"], ctx["zh"])
    res["gear"] = gear_notes(item, ctx.get("gear"), ctx["zh"])
    return res


def looks_like_item(text: str) -> bool:
    return bool(text) and ("稀有度:" in text or "物品種類:" in text) and SEP in text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--text-file", required=True)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--json", action="store_true")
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
        print("\n".join(format_tip(res, ctx["zh"], (ctx["latest"] or {}).get("div_ex"), values=(ctx["latest"] or {}).get("unit_div"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
