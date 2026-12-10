"""仓库搜索正则(P2-Task3):按价位档,把已通过市场闸的模板写成仓库/商人窗口搜索框能用的正则。

正则只做“粗筛发亮”:每个模板档位取一条能单行表达的关键词条(如移速 ≥30),
发亮的物品再用热键逐件查价。依赖合计值的条件(总元素抗、总生命)单行表达不了,列在最后改用热键查。
繁中写法来自 data/ref/zh-Hant.json;游戏里实际文字的空格不确定,词条片段之间用 .? 容错。

用法:python -m poe2radar.stashregex [--league auto] [--out reports/stash-regex.md]
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from poe2radar.appraise import PSEUDO_LABEL, prepare, step_label
from poe2radar.pricebands import TIER_MIN_DIV

MAX_LEN = 250            # PoE2 搜索框长度上限资料有 50/250 两说,按 250 拆行,开服后实测
SINGLE = {"pseudo.pseudo_increased_movement_speed": "#% increased Movement Speed",
          "pseudo.pseudo_total_fire_resistance": "#% to Fire Resistance",      # 只认单抗词条(不含全抗)
          "pseudo.pseudo_total_cold_resistance": "#% to Cold Resistance",
          "pseudo.pseudo_total_lightning_resistance": "#% to Lightning Resistance"}


def ge_regex(n: int) -> str:
    """匹配 ≥n 的非负整数(写在数字结尾处,后面紧跟 % 或文字)。"""
    s = str(int(n))
    d = len(s)
    alts = []
    for i in range(d):
        lo = int(s[i]) + (0 if i == d - 1 else 1)
        if lo > 9:
            continue
        rest = d - 1 - i
        tail = "" if rest == 0 else ("\\d" if rest == 1 else f"\\d{{{rest}}}")
        alts.append(s[:i] + (f"[{lo}-9]" if lo < 9 else "9") + tail)
    alts.append(f"\\d{{{d + 1},}}")
    return "(" + "|".join(alts) + ")"


def _ref_for(stat: str, zh: Dict) -> Optional[str]:
    if stat in SINGLE:
        return SINGLE[stat]
    if stat.startswith("explicit."):
        return zh["_ids"].get(stat)
    return None


def fragment(stat: str, n: float, zh: Dict) -> Optional[str]:
    ref = _ref_for(stat, zh)
    if not ref or ref not in zh["stats"]:
        return None
    text = next((t for t, neg in zh["stats"][ref]["zh"] if not neg), None)
    if not text:
        return None
    before, after = re.sub(r"\s+", "", text).replace("+#", "#").split("#")
    num = ge_regex(math.ceil(n))
    if after.startswith("%") and len(after) > 1:
        return num + "%.?" + re.escape(after[1:5])
    if after:
        return num + ".?" + re.escape(after[:4])
    return re.escape(before[-5:]) + ".{0,2}" + num


def _key_filter(key: str, step: Dict) -> List[Dict]:
    """先试这一档抬高的那个维度,再试其他条件。"""
    fs = list(step.get("filters") or [])
    m = re.match(r"^(.+)>=(-?[\d.]+)$", key)
    if m:
        fs.sort(key=lambda f: f["stat"] != m.group(1))
    return fs


def _tier(qf: float) -> Optional[str]:
    for t in ("S", "A", "B", "C"):
        if qf >= TIER_MIN_DIV[t]:
            return t
    return None


def _pack(alts: List[str]) -> List[str]:
    lines, cur = [], []
    for a in sorted(set(alts)):
        if cur and len('"' + "|".join(cur + [a]) + '"') > MAX_LEN:
            lines.append('"' + "|".join(cur) + '"')
            cur = []
        cur.append(a)
    if cur:
        lines.append('"' + "|".join(cur) + '"')
    return lines


def build(latest: Dict, zh: Dict) -> Dict:
    zh = prepare(zh)
    zh_by_en = {v[0]: k for k, v in zh["bases"].items()}
    tiers: Dict[str, List[str]] = {}
    bases: Dict[Tuple[str, int], List[str]] = {}
    covered: List[Tuple[str, str, str, str]] = []
    skipped: List[Tuple[str, str]] = []
    for tid, t in sorted((latest.get("templates") or {}).items()):
        if t.get("gate") != "active":
            continue
        for key, s in sorted((t.get("steps") or {}).items()):
            v = s.get("verdict") or {}
            tier = _tier(s.get("qf_div") or 0) if v.get("verdict") == "值得" else None
            if not tier:
                continue
            if t.get("kind") == "base":
                name = zh_by_en.get(t.get("base_type"))
                if name:
                    bases.setdefault((tier, int(t.get("ilvl_min") or 0)), []).append(re.escape(name))
                    covered.append((tier, tid, "底子", v.get("price") or ""))
                else:
                    skipped.append((tid, "对照表里没有这个底子的繁中名"))
                continue
            frag = None
            for f in _key_filter(key, s):
                frag = fragment(f["stat"], f.get("min", 0), zh)
                if frag:
                    covered.append((tier, tid, step_label(key, zh) + f"(正则按:{PSEUDO_LABEL.get(f['stat'], f['stat'])} ≥{f.get('min')})",
                                    v.get("price") or ""))
                    break
            if frag:
                tiers.setdefault(tier, []).append(frag)
            else:
                skipped.append((tid, step_label(key, zh) + ":条件都是合计值,单行正则表达不了"))
    out_tiers = {t: _pack(a) for t, a in tiers.items()}
    out_bases = {}
    for (tier, ilvl), names in bases.items():
        lvl = '"物品等級: ' + ge_regex(ilvl) + '"' if ilvl else ""
        out_bases.setdefault(tier, []).extend((lvl + " " + p).strip() for p in _pack(names))
    return {"tiers": out_tiers, "bases": out_bases, "covered": covered, "skipped": skipped}


def render(latest: Dict, zh: Dict) -> str:
    b = build(latest, zh)
    out = [f"# 仓库搜索正则 · {latest.get('league', '?')}", "",
           f"> 价格时间 {latest.get('updated', '-')}(UTC)。只含已通过市场闸的模板;每档按建议标价(快卖价)分:"
           "S ≥5 Div、A ≥1 Div、B ≥0.1 Div、C ≥0.02 Div。", "",
           "用法:整行复制(含引号)粘进仓库或商人窗口的搜索框,发亮的就是可能值钱的;再对它按 Ctrl+C、按查价键看具体价格。"
           "正则只是粗筛(每个档位只按一条关键词条),以热键查价为准。搜索框长度上限待实测,超过 250 字已拆成多行。", ""]
    if not b["tiers"] and not b["bases"]:
        out += ["(暂无通过市场闸的模板,正则为空。开服后模板连续 2 轮抽样达标才会出现。)", ""]
    for tier in ("S", "A", "B", "C"):
        lines = b["tiers"].get(tier, []) + b["bases"].get(tier, [])
        if not lines:
            continue
        out += [f"## {tier} 档", ""] + [f"```\n{l}\n```" for l in lines] + [""]
    if b["covered"]:
        out += ["## 正则包含的模板档位", "", "| 档 | 模板 | 档位 | 建议标价 |", "|---|---|---|---|"]
        out += [f"| {t} | {tid} | {lab} | {p} |" for t, tid, lab, p in b["covered"]] + [""]
    if b["skipped"]:
        out += ["## 正则表达不了的(请用热键查价)", ""] + [f"- {tid}:{why}" for tid, why in b["skipped"]] + [""]
    return "\n".join(out)


def main(argv=None) -> int:
    from poe2radar.cxarchive import slug
    from poe2radar.sample import pick_trade_league

    ap = argparse.ArgumentParser()
    ap.add_argument("--league", default="auto")
    ap.add_argument("--out", default="reports/stash-regex.md")
    a = ap.parse_args(argv)
    league = a.league if a.league != "auto" else pick_trade_league(
        json.loads(Path("data/ref/leagues.json").read_text(encoding="utf-8")))
    latest = json.loads((Path("data/templates") / slug(league) / "latest.json").read_text(encoding="utf-8"))
    zh = json.loads(Path("data/ref/zh-Hant.json").read_text(encoding="utf-8"))
    Path(a.out).write_text(render(latest, zh) + "\n", encoding="utf-8")
    print(f"已写入 {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
