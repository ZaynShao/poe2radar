"""开荒商店正则:按装备门槛表(strategy/gear_targets.yaml)的每个换装点,生成 NPC 商店搜索框用的正则。

门槛表一改,这里跟着变(CI 在 main 上 strategy/ 变更时重新生成 reports/shop-regex.md)。
每个换装点出两条“严格版”(繁中客户端、英文客户端):底子名一段、每个门槛词条各一段,段与段之间用空格,
按攻略里的写法这表示“几段都要满足”(KN-0041、KN-0083 的正则都这样写,1.0 未在游戏里核对)。
另出一条“合并版”:任何一个换装点的底子,并且带任一门槛词条(取各换装点里最低的数),不知道自己在哪个阶段时用。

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
    "1.0 的 NPC 商店搜索框认不认正则:把“合并版”整行粘进去,带附加物理伤害的匕首应该发亮,别的东西不亮(KN-0005 还没在 1.0 核对)。",
    "几段引号之间的空格是不是“都要满足”:换装点 3 那条要求底子对、物理伤害提高够、附加物理也够,三样缺一样就不该亮。"
    "如果只满足一样也亮了,说明空格是“任一”,告诉我。",
    "搜索框长度上限:最长的一条有 {longest} 字。粘进去后看框里是不是整条都在;被截断的话告诉我截在第几个字。",
    "繁中字面:在商店里对一把带附加物理伤害的匕首按 Ctrl+C,看是不是“附加 X 至 Y 物理傷害”;"
    "物理伤害提高那条是不是“增加 N% 物理傷害”。不一样的话把复制出来的那一行发给我。",
    "底子繁中名:巫婆小刀、簡易匕首、剝皮刀、紋刻小刀、黑曜石匕首、格擋匕首这几个名字和游戏里一致吗。",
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
    return r"\d+" if n <= 1 else ge_regex(int(n))


def zh_fragment(template: str, n: float) -> str:
    """繁中词条模板(如“附加#至#物理傷害”、“增加#%物理傷害”)→ 第一个数 ≥n 的正则片段。"""
    t = re.sub(r"\s+", "", template).replace("+#", "#")
    parts = t.split("#")
    pre = parts[0][-2:]
    out = (esc(pre) + ".?" if pre else "") + _num(n)
    tail = parts[-1]
    if len(parts) == 3:
        out += ".?" + esc(parts[1]) + r".?\d+"
    if tail.startswith("%"):
        out += "%.?" + esc(tail[1:5])
    elif tail:
        out += ".?" + esc(tail[:4])
    return out


def en_fragment(template: str, n: float) -> str:
    """英文词条模板(交易网站写法,如“Adds # to # Physical Damage”)→ 第一个数 ≥n 的正则片段。"""
    t = template.replace("+#", "#")
    parts = t.split("#")
    pre = parts[0][-8:]
    out = esc(pre) + _num(n)
    tail = parts[-1]
    if len(parts) == 3:
        out += esc(parts[1]) + r"\d+"
    return out + esc(_words(tail, 15 if tail.startswith("%") else 8))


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


def stages(gear_out: Dict, db: Dict, zh: Dict) -> List[Dict]:
    """compute() 的结果 → 每个换装点(按 priority,主副手相同的合并)。"""
    seen: Dict[int, Dict] = {}
    for t in gear_out.get("targets") or []:
        p = t.get("priority", 99)
        st = seen.setdefault(p, {"priority": p, "slots": [], "bases": [], "mods": {}})
        st["slots"].append(t["slot"])
        for b in t["bases"]:
            if b["base"] not in [x["en"] for x in st["bases"]]:
                st["bases"].append({"en": b["base"], "zh": b.get("zh") or "",
                                    "level": ((db["bases"].get(b["base"]) or {}).get("req") or {}).get("level")})
            for m in b["mods"]:
                n = _threshold(m)
                cur = st["mods"].get(m["stat"])
                if cur is None or n > cur["n"]:
                    st["mods"][m["stat"]] = {"stat": m["stat"], "n": n, "need": m["need"], "en_t": m["trade_text"],
                                             "zh_t": zh_template(m["stat"], zh)}
    return [seen[p] for p in sorted(seen)]


def _line(names: List[str], frags: List[List[str]]) -> str:
    return " ".join([_quote([esc(x) for x in names])] + [_quote(f) for f in frags])


def build(gear_out: Dict, db: Dict, zh: Dict) -> Dict:
    sts = stages(gear_out, db, zh)
    missing: List[str] = []
    for st in sts:
        mods = list(st["mods"].values())
        for m in mods:
            if not m["zh_t"] and m["stat"] not in missing:
                missing.append(m["stat"])
        st["zh"] = _line([b["zh"] for b in st["bases"] if b["zh"]],
                         [[zh_fragment(m["zh_t"], m["n"])] for m in mods if m["zh_t"]])
        st["en"] = _line([b["en"] for b in st["bases"]], [[en_fragment(m["en_t"], m["n"])] for m in mods])
    # 合并版:所有底子 + 任一门槛词条(同一词条取最低门槛)
    low: Dict[str, Dict] = {}
    for st in sts:
        for m in st["mods"].values():
            if m["stat"] not in low or m["n"] < low[m["stat"]]["n"]:
                low[m["stat"]] = m
    names_zh = [b["zh"] for st in sts for b in st["bases"] if b["zh"]]
    names_en = [b["en"] for st in sts for b in st["bases"]]
    merged = {"mods": list(low.values())}
    merged["zh"] = _line(list(dict.fromkeys(names_zh)),
                         [[zh_fragment(m["zh_t"], m["n"]) for m in low.values() if m["zh_t"]]]) if low else ""
    merged["en"] = _line(list(dict.fromkeys(names_en)),
                         [[en_fragment(m["en_t"], m["n"]) for m in low.values()]]) if low else ""
    return {"stages": sts, "merged": merged, "missing_zh": missing}


def _cond(m: Dict) -> str:
    n = int(m["n"]) if float(m["n"]).is_integer() else m["n"]
    if "#" in m["en_t"] and m["en_t"].count("#") == 2:
        return f"{m['en_t']}(第一个数 ≥{n},门槛 {m['need']})" if n > 1 else f"{m['en_t']}(有就行,门槛 {m['need']})"
    return f"{m['en_t']}(≥{n},门槛 {m['need']})"


def _block(label: str, line: str) -> List[str]:
    warn = f" ⚠ 超过 {MAX_LEN} 字" if len(line) > MAX_LEN else ""
    return [f"{label}({len(line)} 字{warn}):", "", f"```\n{line}\n```", ""]


def render(gear_out: Dict, db: Dict, zh: Dict) -> str:
    b = build(gear_out, db, zh)
    lines = [l for st in b["stages"] for l in (st["zh"], st["en"])] + [b["merged"].get("zh", ""), b["merged"].get("en", "")]
    longest = max([len(l) for l in lines if l] or [0])
    book = gear_out.get("book") or {}
    out = ["# 开荒商店正则", "",
           f"> 按装备门槛表 strategy/gear_targets.yaml(updated {gear_out.get('updated') or '-'})自动生成,门槛表一改这里跟着变。"
           f"繁中词条写法来自 EE2 {book.get('ee2', '-')}(1.0 开服前的数据),底子与分档来自说明书(RePoE {book.get('repoe', '-')})。", "",
           "用法:整行复制(含引号)粘进 NPC 商店的搜索框,发亮的就是符合当前门槛的装备。繁中客户端用“繁中”那条,英文客户端用“英文”那条。", "",
           "**全部未经游戏核对**:1.0 商店框认不认正则、空格是不是“都要满足”、长度上限、繁中实际字面,都还没在游戏里试过,"
           "核对清单在最后。附加物理伤害的繁中写法“附加#至#物理傷害”取自 EE2 数据,不是推测,但同样没在 1.0 里核对。", ""]
    if not b["stages"]:
        out += ["(门槛表里还没有目标,正则为空。)", ""]
        return "\n".join(out)
    out += ["## 合并版(不知道在哪个阶段时用)", "",
            "任何一个换装点的底子,并且带下面任一条词条:"
            + ";".join(_cond(m) for m in b["merged"]["mods"]) + "。比严格版宽,会多亮一些。", ""]
    out += _block("繁中", b["merged"]["zh"]) + _block("英文", b["merged"]["en"])
    for i, st in enumerate(b["stages"], 1):
        lv = [x["level"] for x in st["bases"] if x["level"]]
        lvs = f"{min(lv)}–{max(lv)}" if lv and min(lv) != max(lv) else (str(lv[0]) if lv else "-")
        names = "、".join(f"{x['zh'] or '?'}({x['en']})" for x in st["bases"])
        out += [f"## 换装点 {i}:{names}", "",
                f"底子需求等级 {lvs}(说明书 {book.get('repoe', '-')} 数据,1.0 可能不同);{' / '.join(st['slots'])}。要同时满足:底子是上面之一;"
                + ";".join(_cond(m) for m in st["mods"].values()) + "。", ""]
        out += _block("繁中", st["zh"]) + _block("英文", st["en"])
    if b["missing_zh"]:
        out += ["## 繁中对照表里没有写法的词条(繁中正则里少了这一段)", ""] + [f"- {s}" for s in b["missing_zh"]] + [""]
    out += ["## 在游戏里核对(核完告诉我结果,我改知识库和生成器)", ""]
    out += [f"{i}. {c.format(longest=longest)}" for i, c in enumerate(CHECKLIST, 1)] + [""]
    out += ["说明:附加物理伤害按“附加 X 至 Y”里的 X 算门槛。T7 的 X 是 6–9,T8 是 4–6,所以 X 正好是 6 的 T8 也会亮,影响很小。"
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
