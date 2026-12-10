"""过滤器生成与校验:策略 YAML → 过滤器规则块 → 拼在 NeverSink 基础过滤器前面。

我们的规则块放在最前面、不带 Continue,所以命中时以我们的样式为准。
统一用紫/粉色系,和 NeverSink 的配色区分开,游戏里一眼能认出“这是 poe2radar 标的”。

用法:
  python -m poe2radar.filtergen --strategy strategy/rules.yaml \
      --base vendor/neversink/semi-strict.filter --items vendor/trade2_items.json \
      --out filters/poe2radar.filter
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, NamedTuple, Set

TIERS = ("T1", "T2", "T3")
CONFIDENCE = ("low", "medium", "high")
ACTIONS = ("highlight", "hide")
RARITIES = ("Normal", "Magic", "Rare", "Unique")
MATCH_KEYS = ("class", "base_type", "rarity", "item_level_min", "explicit_mod_any", "identified")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")

STYLES = {
    "T1": ["SetFontSize 45", "SetTextColor 255 255 255 255", "SetBorderColor 255 0 255 255",
           "SetBackgroundColor 140 0 140 255", "PlayAlertSound 6 300", "PlayEffect Purple",
           "MinimapIcon 0 Purple Star"],
    "T2": ["SetFontSize 42", "SetTextColor 255 0 255 255", "SetBorderColor 255 0 255 255",
           "SetBackgroundColor 40 0 40 255", "PlayEffect Purple Temp", "MinimapIcon 1 Purple Diamond"],
    "T3": ["SetFontSize 38", "SetTextColor 255 150 255 255", "SetBorderColor 255 150 255 200",
           "MinimapIcon 2 Purple Circle"],
}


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
        if r.get("confidence") not in CONFIDENCE:
            errs.append(f"{where}: confidence 必须是 {CONFIDENCE}")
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
    lines = [f"{head} # poe2radar:{r['id']} tier={r['tier']} conf={r['confidence']}"]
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
    if head == "Show":
        lines += ["\t" + s for s in STYLES[r["tier"]]]
    return "\n".join(lines) + "\n"


def build_filter(rules: List[Dict], base_text: str, strategy_version: str) -> str:
    header = [
        "#" + "=" * 78,
        "# poe2radar 规则层(自动生成,勿手改;改 strategy/ 下的 YAML)",
        f"# strategy-version: {strategy_version}  rules: {len(rules)}",
        "# 紫/粉色样式 = poe2radar 标注;其余样式来自下方 NeverSink 基础过滤器",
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
    ap.add_argument("--items", default="vendor/trade2_items.json")
    ap.add_argument("--out", default="filters/poe2radar.filter")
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
    version = hashlib.sha256(strategy_raw).hexdigest()[:12]
    out = build_filter(rules, base_text, strategy_version=version)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(out, encoding="utf-8")
    print(f"已生成 {a.out}:{len(rules)} 条规则,strategy-version={version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
