"""开荒商店正则:按装备门槛表(strategy/gear_targets.yaml)的每个换装点,生成 NPC 商店搜索框用的正则。

门槛表一改,这里跟着变(CI 在 main 上 strategy/ 变更时重新生成 reports/shop-regex.md)。
每个换装点:
- 各部位“严格版”(繁中客户端、英文客户端各一条):底子名一段(写 classes 的部位不挑底子,没有这段)、每条门槛各一段,
  段与段之间用空格,按攻略里的写法这表示“几段都要满足”(KN-0041、KN-0083 的正则都这样写,1.0 未在游戏里核对);
  any_of 的几条放在同一段里用 | 连。写出来一样的部位(主副手、两个戒指、头胸腰带)合成一组。
- “全品类合并版”:只有一段,段里用 | 连上每个部位的核心词条(mods 第一条)和药剂底子名,命中任一条就亮。
  跨品类只能这样“任一”:多段是“都要满足”,一件物品不可能同时是鞋又是戒指。
另出一条“匕首合并版”:任何一个换装点的匕首底子,并且带任一门槛词条(取最低的数),不知道自己在哪个阶段时用。

数值门槛:min_tier 按该档第一个数的下限(附加物理伤害是“附加 X 至 Y”里的 X),min_value 按写的数。
繁中写法:一个数值的词条取 data/ref/zh-Hant.json 的 stats,两个数值的(附加 # 至 # 物理傷害)取 stats_multi;
都来自 EE2 v0.16.5(1.0 开服前),没在 1.0 游戏里核对过。英文写法取交易网站的词条文字,保留原大小写。
游戏里实际文字的空格不确定,片段之间用 .? 容错(同 stashregex)。

用法:python -m poe2radar.shopregex [--targets strategy/gear_targets.yaml] [--out reports/shop-regex.md]
"""
import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from poe2radar.stashregex import MAX_LEN, ge_regex

CHECKLIST = [
    "1.0 的 NPC 商店搜索框认不认正则:把当前换装点的“全品类合并版”整行粘进去,带移速的鞋、带攻击附加物理的戒指手套应该发亮(KN-0005 还没在 1.0 核对)。",
    "同一段里的 | 是不是“任一”:合并版只有一段,鞋、戒指、药剂应该各自都能亮;如果什么都不亮或只亮一类,告诉我。",
    "几段引号之间的空格是不是“都要满足”:换装点 3 匕首那条要求底子对、物理伤害提高够、附加物理也够,三样缺一样就不该亮。"
    "如果只满足一样也亮了,说明空格是“任一”,告诉我。",
    "搜索框长度上限:最长的一条有 {longest} 字。粘进去后看框里是不是整条都在;被截断的话告诉我截在第几个字(资料有 50 / 250 两说)。",
    "繁中字面:在商店里对物品按 Ctrl+C,看是不是“附加 X 至 Y 物理傷害”“攻擊附加 X 至 Y 物理傷害”“增加 N% 物理傷害”"
    "“增加 N% 移動速度”“+N 最大生命”“+N% 火焰抗性”“全部近戰技能的等級 +1”。不一样的话把复制出来的那一行发给我。",
    "底子繁中名:匕首(巫婆小刀、簡易匕首、剝皮刀、紋刻小刀、黑曜石匕首、格擋匕首)和药剂(中型 / 良質 / 優質 / 巨型 / 高階 / 巨大 / 卓越 / 終極 生命藥劑、魔力藥劑)和游戏里一致吗。",
    "第一章的戒指那条会让所有鍛鐵戒指(Iron Ring)都亮,因为它底子自带攻击附加物理;如果嫌吵告诉我,我改成第一个数 ≥2。",
]


_META = re.compile(r"([.^$*+?()\[\]{}|\\])")


def esc(s: str) -> str:
    """只转义正则元字符;空格和中文原样保留(游戏搜索框和攻略的写法都是直接写空格)。"""
    return _META.sub(r"\\\1", s)


def _words(tail: str, at_least: int) -> str:
    """从开头取整词,直到长度 ≥at_least。"""
    out = ""
    for w in re.findall(r"\s*\S+", tail):
        out += w
        if len(out) >= at_least:
            break
    return out


def _num(n: float) -> str:
    r"""≥n 的整数。整十、整百(如 20、60)写短一点:([6-9]\d|\d{3,}),和 ge_regex 等价。"""
    if n <= 1:
        return r"\d+"
    s = str(int(n))
    if len(s) > 1 and set(s[1:]) == {"0"}:
        k = len(s) - 1
        rest = r"\d" if k == 1 else rf"\d{{{k}}}"
        if s[0] == "1":
            return rf"\d{{{k + 1},}}"
        return rf"([{s[0]}-9]{rest}|\d{{{k + 2},}})"
    return ge_regex(int(n))


def zh_fragment(template: str, n: float) -> str:
    """繁中词条模板(如“附加#至#物理傷害”、“增加#%物理傷害”)→ 第一个数 ≥n 的正则片段。"""
    t = re.sub(r"\s+", "", template).replace("+#", "#")
    parts = t.split("#")
    tail = parts[-1]
    # 数字在最后的写法(如“全部近戰技能的等級#”)前面多取几个字,免得和“全部法術技能等級#”混;数字前可能有 +
    pre = parts[0][-2:] if tail else parts[0][-7:]
    out = (esc(pre) + (".?" if tail else r".?\+?") if pre else "") + _num(n)
    if len(parts) == 3:
        out += ".?" + esc(parts[1]) + r".?\d+"
    if tail.startswith("%"):
        out += "%.?" + esc(tail[1:5])
    elif tail:
        out += ".?" + esc(tail[:4])
    return out


_FILLER = {"to", "maximum", "of", "all", "a", "an", "the", "Level"}


def en_fragment(template: str, n: float) -> str:
    """英文词条模板(交易网站写法,如“Adds # to # Physical Damage”)→ 第一个数 ≥n 的正则片段。"""
    t = template.replace("+#", "#")
    parts = t.split("#")
    pre = parts[0][-8:]
    out = esc(pre) + _num(n)
    tail = parts[-1]
    if len(parts) == 3:
        out += esc(parts[1]) + r"\d+"
    # 尾巴取到能区分同类词条为止:不停在 to / maximum 这类虚词上(“to maximum”会混进魔力、能量护盾),
    # “to Level of all Melee Skills”要整句(Spell / Minion / Projectile 同一个开头)
    if tail.startswith("%"):
        cut = _words(tail, 15)
    elif "Level of all" in tail:
        cut = tail
    else:
        cut = _words(tail, 8)
        while cut != tail and cut.split()[-1] in _FILLER:
            cut = _words(tail, len(cut) + 1)
    return out + esc(cut)


def zh_template(stat: str, zh: Dict) -> Optional[str]:
    for sect in ("stats", "stats_multi"):
        for e in (zh.get(sect) or {}).values():
            if stat in (e.get("ids") or {}).get("explicit", []):
                text = next((s for s, neg in e["zh"] if not neg), None)
                if text:
                    return text
    return None


def _threshold(m: Dict) -> float:
    need = m.get("need") or ""
    if need.startswith("T"):
        return float(m["tiers"][int(need[1:]) - 1]["min"])
    return float(need.lstrip("≥"))


def _quote(alts: List[str]) -> str:
    return '"' + "|".join(alts) + '"'


def _req(m: Dict, zh: Dict) -> Dict:
    return {"stat": m["stat"], "n": _threshold(m), "need": m["need"], "en_t": m["trade_text"],
            "zh_t": zh_template(m["stat"], zh)}


def _spec(m: Dict, zh: Dict) -> Dict:
    """一条门槛 → {alts: [...]}:单一词条是一个 alt,any_of 是几个(同一段里用 | 连)。"""
    return {"alts": [_req(a, zh) for a in (m.get("any_of") or [m])]}


def _entry(t: Dict, db: Dict, zh: Dict) -> Dict:
    bases = [{"en": b["base"], "zh": b.get("zh") or "",
              "level": ((db["bases"].get(b["base"]) or {}).get("req") or {}).get("level")
              or (db["bases"].get(b["base"]) or {}).get("drop_level")} for b in t.get("bases") or []]
    src = (t.get("bases") or t.get("classes") or [{}])[0]
    return {"slots": [t["slot"]], "bases": bases, "classes": [c["class"] for c in t.get("classes") or []],
            "classes_zh": [c["zh"] for c in t.get("classes") or []],
            "mods": [_spec(m, zh) for m in src.get("mods") or []], "base_alone": bool(t.get("shop_base_alone"))}


def _frag(r: Dict, lang: str) -> Optional[str]:
    if lang == "zh":
        return zh_fragment(r["zh_t"], r["n"]) if r["zh_t"] else None
    return en_fragment(r["en_t"], r["n"])


def _seg(spec: Dict, lang: str) -> List[str]:
    return [f for f in (_frag(r, lang) for r in spec["alts"]) if f]


def _line(names: List[str], segs: List[List[str]]) -> str:
    parts = ([_quote([esc(x) for x in names])] if names else []) + [_quote(s) for s in segs if s]
    return " ".join(parts)


def _entry_line(e: Dict, lang: str) -> str:
    names = [b[lang] for b in e["bases"] if b[lang]]
    return _line(names, [_seg(m, lang) for m in e["mods"]])


def _dedup(xs: List[str]) -> List[str]:
    return list(dict.fromkeys(x for x in xs if x))


def stages(gear_out: Dict, db: Dict, zh: Dict) -> List[Dict]:
    """compute() 的结果 → 每个换装点:各部位(写出来一样的正则合成一组)+ 全品类合并版。"""
    seen: Dict[int, Dict] = {}
    names = {int(k): v for k, v in (gear_out.get("stages") or {}).items()}
    for t in gear_out.get("targets") or []:
        p = t.get("priority", 99)
        st = seen.setdefault(p, {"priority": p, "name": names.get(p, ""), "groups": []})
        e = _entry(t, db, zh)
        e["zh"], e["en"] = _entry_line(e, "zh"), _entry_line(e, "en")
        same = next((g for g in st["groups"] if g["zh"] == e["zh"] and g["en"] == e["en"]
                     and g["base_alone"] == e["base_alone"]), None)
        if same:
            same["slots"] += [s for s in e["slots"] if s not in same["slots"]]
            same["classes_zh"] += [c for c in e["classes_zh"] if c not in same["classes_zh"]]
        else:
            st["groups"].append(e)
    out = [seen[p] for p in sorted(seen)]
    for st in out:
        st["merged"] = merged_line(st["groups"])
    return out


def _factor(names: List[str], split) -> List[str]:
    """把“前缀 + 同一后半”的名字合成一条:卓越生命藥劑|終極生命藥劑|卓越魔力藥劑|終極魔力藥劑 → (卓越|終極)(生命|魔力)藥劑。"""
    rest_of: Dict[str, List[str]] = {}
    for n in names:
        pre, rest = split(n)
        rest_of.setdefault(rest, []).append(pre)
    by_pres: Dict[Tuple[str, ...], List[str]] = {}
    for rest, pres in rest_of.items():
        by_pres.setdefault(tuple(pres), []).append(rest)
    out = []
    for pres, rests in by_pres.items():
        p = esc(pres[0]) if len(pres) == 1 else "(" + "|".join(esc(x) for x in pres) + ")"
        if len(rests) == 1:
            out.append(p + esc(rests[0]))
            continue
        tails = {split(r)[1] for r in rests}
        if len(tails) == 1:
            mid = "(" + "|".join(esc(split(r)[0]) for r in rests) + ")"
            out.append(p + mid + esc(tails.pop()))
        else:
            out += [p + esc(r) for r in rests]
    return out


def _split_en(n: str) -> Tuple[str, str]:
    w = n.split(" ", 1)
    return (w[0] + " ", w[1]) if len(w) == 2 else (n, "")


def _split_zh(n: str) -> Tuple[str, str]:
    return (n[:2], n[2:]) if len(n) > 2 else (n, "")


def merged_line(groups: List[Dict]) -> Dict:
    """全品类合并版:只有一段,段里用 | 连——每个部位的核心词条(mods 第一条,any_of 全收),
    shop_base_alone 的部位(药剂)只放底子名。物品命中任一条就亮(引号之间的空格是“都要满足”,不能跨品类用)。
    写法相同、只差门槛的词条(武器附加物理和攻击附加物理、项链和防具的生命)只留门槛最低的一条。"""
    names_zh: List[str] = []
    names_en: List[str] = []
    name_conds: List[str] = []
    picks: Dict[Tuple[str, str], Dict] = {}
    for g in groups:
        if g["base_alone"]:
            names_zh += [b["zh"] for b in g["bases"] if b["zh"]]
            names_en += [b["en"] for b in g["bases"]]
            name_conds.append("底子是 " + "、".join(f"{b['zh'] or '?'}({b['en']})" for b in g["bases"])
                              + "(" + " / ".join(g["slots"]) + ")")
            continue
        if not g["mods"]:
            continue
        for r in g["mods"][0]["alts"]:
            one = {**r, "n": 1}
            key = (_frag(one, "zh") or "", _frag(one, "en"))
            cur = picks.get(key)
            if cur is None:
                picks[key] = {"r": r, "slots": list(g["slots"])}
            else:
                if r["n"] < cur["r"]["n"]:
                    cur["r"] = r
                cur["slots"] += [x for x in g["slots"] if x not in cur["slots"]]
    zh_alts = [f for f in (_frag(v["r"], "zh") for v in picks.values()) if f] + _factor(_dedup(names_zh), _split_zh)
    en_alts = [_frag(v["r"], "en") for v in picks.values()] + _factor(_dedup(names_en), _split_en)
    conds = [f"{_cond(v['r'])}({' / '.join(v['slots'])})" for v in picks.values()] + name_conds
    return {"conds": conds, "zh": _quote(_dedup(zh_alts)) if zh_alts else "",
            "en": _quote(_dedup(en_alts)) if en_alts else ""}


def build(gear_out: Dict, db: Dict, zh: Dict) -> Dict:
    sts = stages(gear_out, db, zh)
    missing: List[str] = []
    for st in sts:
        for g in st["groups"]:
            for spec in g["mods"]:
                for r in spec["alts"]:
                    if not r["zh_t"] and r["stat"] not in missing:
                        missing.append(r["stat"])
    # 匕首合并版(跨换装点):所有指定底子(药剂除外)+ 任一门槛词条(同一词条取最低门槛)
    low: Dict[str, Dict] = {}
    names_zh: List[str] = []
    names_en: List[str] = []
    for st in sts:
        for g in st["groups"]:
            if not g["bases"] or g["base_alone"]:
                continue
            names_zh += [b["zh"] for b in g["bases"] if b["zh"]]
            names_en += [b["en"] for b in g["bases"]]
            for spec in g["mods"]:
                for r in spec["alts"]:
                    if r["stat"] not in low or r["n"] < low[r["stat"]]["n"]:
                        low[r["stat"]] = r
    weapon = {"mods": list(low.values())}
    weapon["zh"] = _line(_dedup(names_zh), [[f for f in (_frag(r, "zh") for r in low.values()) if f]]) if low else ""
    weapon["en"] = _line(_dedup(names_en), [[_frag(r, "en") for r in low.values()]]) if low else ""
    return {"stages": sts, "merged": weapon, "missing_zh": missing}


def _cond(m: Dict) -> str:
    n = int(m["n"]) if float(m["n"]).is_integer() else m["n"]
    if m["en_t"].count("#") == 2:
        return f"{m['en_t']}(第一个数 ≥{n},门槛 {m['need']})" if n > 1 else f"{m['en_t']}(有就行,门槛 {m['need']})"
    if m["need"].startswith("T") and n <= 1:
        return f"{m['en_t']}(有就行,门槛 {m['need']})"
    return f"{m['en_t']}(≥{n},门槛 {m['need']})"


def _spec_cond(spec: Dict) -> str:
    return " 或 ".join(_cond(r) for r in spec["alts"])


def _block(label: str, line: str) -> List[str]:
    warn = f" ⚠ 超过 {MAX_LEN} 字" if len(line) > MAX_LEN else ""
    return [f"{label}({len(line)} 字{warn}):", "", f"```\n{line}\n```", ""]


def _all_lines(b: Dict) -> List[str]:
    out = [b["merged"].get("zh", ""), b["merged"].get("en", "")]
    for st in b["stages"]:
        out += [st["merged"]["zh"], st["merged"]["en"]] + [l for g in st["groups"] for l in (g["zh"], g["en"])]
    return [l for l in out if l]


def _group_title(g: Dict) -> str:
    if g["bases"]:
        what = "、".join(f"{x['zh'] or '?'}({x['en']})" for x in g["bases"])
    else:
        what = "任何" + " / ".join(g["classes_zh"]) + "(不挑底子)"
    return f"{' / '.join(g['slots'])}:{what}"


def render(gear_out: Dict, db: Dict, zh: Dict) -> str:
    b = build(gear_out, db, zh)
    longest = max([len(l) for l in _all_lines(b)] or [0])
    book = gear_out.get("book") or {}
    out = ["# 开荒商店正则", "",
           f"> 按装备门槛表 strategy/gear_targets.yaml(updated {gear_out.get('updated') or '-'})自动生成,门槛表一改这里跟着变。"
           f"繁中词条写法来自 EE2 {book.get('ee2', '-')}(1.0 当天版,部分 1.0 新词条还没有繁中),底子与分档来自说明书(RePoE {book.get('repoe', '-')})。", "",
           "用法:整行复制(含引号)粘进 NPC 商店的搜索框,发亮的就是符合当前门槛的装备。繁中客户端用“繁中”那条,英文客户端用“英文”那条。"
           "每个换装点先给一条**全品类合并版**(一条扫全身:任一条命中就亮,比严格版宽),再给**各部位严格版**(底子和每条门槛都要满足)。", "",
           "**全部未经游戏核对**:1.0 商店框认不认正则、空格是不是“都要满足”、| 是不是“任一”、长度上限、繁中实际字面,都还没在游戏里试过,"
           "核对清单在最后。", ""]
    if not b["stages"]:
        out += ["(门槛表里还没有目标,正则为空。)", ""]
        return "\n".join(out)
    for i, st in enumerate(b["stages"], 1):
        out += [f"## 换装点 {i}:{st['name'] or '优先级 ' + str(st['priority'])}", "",
                "### 全品类合并版", "",
                "只有一段,命中下面任一条就亮:" + ";".join(st["merged"]["conds"]) + "。", ""]
        out += _block("繁中", st["merged"]["zh"]) + _block("英文", st["merged"]["en"])
        out += ["### 各部位严格版", ""]
        for g in st["groups"]:
            lv = [x["level"] for x in g["bases"] if x["level"]]
            lvs = (f"{min(lv)}–{max(lv)}" if min(lv) != max(lv) else str(lv[0])) if lv else ""
            req = ";".join(_spec_cond(m) for m in g["mods"])
            note = "" if str(book.get("repoe", "")).startswith("1.") else ",1.0 可能不同"
            extra = f"底子需求等级 {lvs}(说明书 {book.get('repoe', '-')} 数据{note})。" if lvs else ""
            out += [f"**{_group_title(g)}**", "",
                    f"{extra}要同时满足:" + ("底子是上面之一;" if g["bases"] else "") + req + "。", ""]
            out += _block("繁中", g["zh"]) + _block("英文", g["en"])
    if b["merged"].get("zh") or b["merged"].get("en"):
        out += ["## 匕首合并版(不知道在哪个换装点时用)", "",
                "任何一个换装点的匕首底子,并且带下面任一条词条:"
                + ";".join(_cond(m) for m in b["merged"]["mods"]) + "。比严格版宽,会多亮一些。", ""]
        out += _block("繁中", b["merged"]["zh"]) + _block("英文", b["merged"]["en"])
    if gear_out.get("notes"):
        out += ["## 门槛表没写的、拿不准的", ""] + [f"- {n}" for n in gear_out["notes"]] + [""]
    if b["missing_zh"]:
        out += ["## 繁中对照表里没有写法的词条(繁中正则里少了这一段)", ""] + [f"- {s}" for s in b["missing_zh"]] + [""]
    out += ["## 在游戏里核对(核完告诉我结果,我改知识库和生成器)", ""]
    out += [f"{i}. {c.format(longest=longest)}" for i, c in enumerate(CHECKLIST, 1)] + [""]
    out += ["说明:附加伤害按“附加 X 至 Y”里的 X 算门槛,所以同一个 X 的低一档也会亮,影响很小。"
            "依据:商店可粘正则 KN-0005(可能过期)、繁中客户端要换中文词 KN-0017(可能过期)、攻略商店正则写法 KN-0041 / KN-0083。", ""]
    return "\n".join(out)


def main(argv=None) -> int:
    import yaml
    from poe2radar.book_db import load_db
    from poe2radar.gear import compute, validate_targets

    ap = argparse.ArgumentParser(prog="python -m poe2radar.shopregex")
    ap.add_argument("--targets", default="strategy/gear_targets.yaml")
    ap.add_argument("--out", default="reports/shop-regex.md")
    a = ap.parse_args(argv)
    db = load_db(Path("data/ref/book"))
    if db is None:
        print("还没有说明书资料库(data/ref/book/)", file=sys.stderr)
        return 1
    doc = yaml.safe_load(Path(a.targets).read_text(encoding="utf-8")) if Path(a.targets).exists() else {}
    errs = validate_targets(doc or {}, db)
    if errs:
        print("目标清单校验失败(未生成商店正则):", file=sys.stderr)
        for e in errs:
            print("  - " + e, file=sys.stderr)
        return 1
    stats = json.loads(Path("data/ref/stats.json").read_text(encoding="utf-8"))
    gear_out = compute(doc or {}, db, {}, stats, None)
    zh = json.loads(Path("data/ref/zh-Hant.json").read_text(encoding="utf-8"))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(render(gear_out, db, zh) + "\n", encoding="utf-8")
    print(f"已写入 {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
