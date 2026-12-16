"""稀有装“词条组合模板”:读取、校验、展开阶梯、市场闸判定。

模板由 Duet 写在 strategy/templates.yaml,格式见 docs/plans/2026-12-11-P1b-plan.md Task6。
两道闸(用户要求 U1:不靠模型直觉):
- 先验闸:每个模板必须带 evidence(出处 + 日期 + 结论),否则校验不通过、进不了仓库。
- 市场闸:Duet 只能写 trial / retired;active 由程序按抽样结果判定(gate),最近 2 轮置信度都是 A/B
  且没饱和才算 active。只有 active 模板的价格能进摘要和建议。

evidence 可写知识库引用 kb: KN-0001(或列表),校验编号存在、未被推翻(见 check_kb_refs)。

用法:python -m poe2radar.templates [--templates strategy/templates.yaml] [--ref data/ref] [--kb docs/kb]
"""
import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, NamedTuple, Set, Tuple

STATUSES = ("trial", "retired")
KINDS = ("rare", "base")      # rare:稀有装词条组合;base:白装底子(只看底子 + 物品等级,不看词条)
RARITIES = ("rare", "unique", "magic", "normal")
MAX_LADDER_DIMS = 3
MAX_STEPS = 6
MAX_FILTERS = 6
ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
TAG_RE = re.compile(r"^[^\s|]{1,6}$")


def tag_error(tag) -> str:
    """tag = 写进游戏物品名的短写法(名字补丁)。不带空格和 |:PC 端靠“后缀里没有空格”认旧价签,| 是各段的分隔。"""
    if tag is None or (isinstance(tag, str) and TAG_RE.match(tag)):
        return ""
    return "tag(进物品名的短写法)必须是 1–6 个字,不带空格和 |"


class Known(NamedTuple):
    stats: Set[str]
    categories: Set[str]
    bases: Set[str]


def load_known(ref_dir: Path) -> Known:
    stats = json.loads((ref_dir / "stats.json").read_text(encoding="utf-8"))
    filters = json.loads((ref_dir / "filters.json").read_text(encoding="utf-8"))
    items = json.loads((ref_dir / "items.json").read_text(encoding="utf-8"))
    stat_ids = {e["id"] for g in stats["result"] for e in g["entries"]}
    cats = set()
    for g in filters["result"]:
        for f in g.get("filters", []):
            if f.get("id") == "category":
                cats.update(o["id"] for o in f["option"]["options"] if o.get("id"))
    bases = {e["type"] for c in items["result"] for e in c["entries"] if e.get("type")}
    return Known(stats=stat_ids, categories=cats, bases=bases)


def expand_steps(t: Dict) -> List[Dict]:
    base = [{"stat": r["stat"], "min": r["min"]} for r in t.get("require") or []]
    steps = [{"key": "base", "filters": base}]
    for stat, values in (t.get("ladder") or {}).items():
        for v in values:
            filters = [{"stat": f["stat"], "min": v if f["stat"] == stat else f["min"]} for f in base]
            if all(f["stat"] != stat for f in base):
                filters.append({"stat": stat, "min": v})
            steps.append({"key": f"{stat}>={v}", "filters": filters})
    return steps


def _check_one(t: Dict, known: Known) -> List[str]:
    tid = t.get("id", "?")
    p = f"[{tid}] "
    errs = []
    if not isinstance(t.get("id"), str) or not ID_RE.match(t["id"]):
        errs.append(p + "id 必须是小写字母、数字和连字符")
    if t.get("status") not in STATUSES:
        errs.append(p + f"status 只能是 {'/'.join(STATUSES)}(active 由程序按市场闸判定,不能手写)")
    if t.get("rarity") not in RARITIES:
        errs.append(p + f"rarity 只能是 {'/'.join(RARITIES)}")
    if t.get("category") not in known.categories:
        errs.append(p + f"未知 category:{t.get('category')}")
    if t.get("base_type") and t["base_type"] not in known.bases:
        errs.append(p + f"未知 base_type:{t['base_type']}")
    kind = t.get("kind", "rare")
    if kind not in KINDS:
        errs.append(p + f"kind 只能是 {'/'.join(KINDS)}")
    if kind == "base":
        if not t.get("base_type"):
            errs.append(p + "底子模板必须写 base_type")
        if t.get("rarity") != "normal":
            errs.append(p + "底子模板的 rarity 必须是 normal(白板)")
        if not isinstance(t.get("ilvl_min"), int):
            errs.append(p + "底子模板必须写 ilvl_min(整数)")
        if t.get("ladder"):
            errs.append(p + "底子模板不用阶梯")
    elif not t.get("require"):
        errs.append(p + "稀有装模板至少要一条 require")
    if tag_error(t.get("tag")):
        errs.append(p + tag_error(t.get("tag")))
    eh = t.get("every_hours", 0)
    if not isinstance(eh, int) or eh < 0:
        errs.append(p + "every_hours 必须是非负整数")
    require = t.get("require") or []
    for r in require:
        if r.get("stat") not in known.stats:
            errs.append(p + f"未知 stat:{r.get('stat')}")
        if not isinstance(r.get("min"), (int, float)):
            errs.append(p + f"require 的 min 必须是数字:{r}")
    ladder = t.get("ladder") or {}
    if len(ladder) > MAX_LADDER_DIMS:
        errs.append(p + f"阶梯维度最多 {MAX_LADDER_DIMS} 个")
    for stat, values in ladder.items():
        if stat not in known.stats:
            errs.append(p + f"未知 stat(阶梯):{stat}")
        if (not values or not all(isinstance(v, (int, float)) for v in values)
                or any(b <= a for a, b in zip(values, values[1:]))):
            errs.append(p + f"阶梯 {stat} 的值必须是严格递增的数字")
    n_steps = 1 + sum(len(v or []) for v in ladder.values())
    if n_steps > MAX_STEPS:
        errs.append(p + f"展开后步数 {n_steps} 超过上限 {MAX_STEPS}")
    if any(len(s["filters"]) > MAX_FILTERS for s in expand_steps(t)):
        errs.append(p + f"单步词条条件超过 {MAX_FILTERS} 条(查询复杂度预算)")
    ev = t.get("evidence")
    if not ev:
        errs.append(p + "缺少 evidence:每个模板必须写明出处(先验闸)")
    else:
        for e in ev:
            need = ("date", "claim") if e.get("kb") else ("source", "date", "claim")   # 引知识库时出处就是那条知识
            missing = [k for k in need if not str(e.get(k) or "").strip()]
            if missing:
                errs.append(p + f"evidence 缺少 {','.join(missing)}:{e}")
    return errs


def validate_templates(doc: Dict, known: Known) -> List[str]:
    templates = (doc or {}).get("templates") or []
    errs, seen = [], set()
    for t in templates:
        if t.get("id") in seen:
            errs.append(f"[{t.get('id')}] id 重复")
        seen.add(t.get("id"))
        errs += _check_one(t, known)
    return errs


KN_ID = re.compile(r"^KN-\d{4}$")


def check_kb_refs(templates: List[Dict], entries: List[Dict]) -> Tuple[List[str], List[str]]:
    """evidence 里的知识库引用(kb: KN-0001 或列表)。返回 (错误, 警告)。
    不存在 / 已推翻 → 错误:依据已知是错的,不能进仓库(推翻条目的那个 PR 要一并改模板)。
    可能过期 → 警告:补丁后 mark-stale 会自动批量标记,报错会在开服/补丁时卡住所有 PR 和过滤器发布;
    复核由摘要「知识库有 N 条可能过期」驱动。"""
    by_id = {e.get("id"): e for e in entries if isinstance(e, dict)}
    errs, warns = [], []
    for t in templates:
        p = f"[{t.get('id', '?')}] "
        for ev in t.get("evidence") or []:
            if not isinstance(ev, dict) or ev.get("kb") in (None, ""):
                continue
            ids = ev["kb"] if isinstance(ev["kb"], list) else [ev["kb"]]
            for k in ids:
                k = str(k)
                e = by_id.get(k)
                if not KN_ID.match(k):
                    errs.append(p + f"知识库编号要写成 KN-0001 形式:{k}")
                elif e is None:
                    errs.append(p + f"引用的知识 {k} 不存在(docs/kb/)")
                elif e.get("status") == "已推翻":
                    errs.append(p + f"引用的知识 {k} 已推翻(由 {e.get('replaced_by')} 取代),改引新条目或重写依据")
                elif e.get("status") == "可能过期":
                    warns.append(p + f"引用的知识 {k} 可能过期,复核前不要据此新增或放宽模板")
    return errs, warns


def gate(t: Dict, history: List[Dict]) -> Tuple[str, str]:
    """history:该模板 base 步的汇总,按时间从旧到新。"""
    if t.get("status") == "retired":
        return "retired", "Duet 已淘汰"
    if len(history) < 2:
        return "trial", f"样本不足 2 轮(现有 {len(history)} 轮)"
    last2 = history[-2:]
    confs = [h.get("confidence") for h in last2]
    if any(h.get("saturated") for h in last2):
        return "trial", "地板价等于最小计价单位(模板太宽,需收窄)"
    if any(c not in ("A", "B") for c in confs):
        return "trial", f"最近 2 轮置信度 {'/'.join(str(c) for c in confs)},含 C"
    return "active", f"最近 2 轮置信度 {confs[0]}/{confs[1]}"


def main(argv=None) -> int:
    import yaml

    ap = argparse.ArgumentParser()
    ap.add_argument("--templates", nargs="+", default=["strategy/templates.yaml", "strategy/bases.yaml"])
    ap.add_argument("--ref", default="data/ref")
    ap.add_argument("--kb", default="docs/kb")
    a = ap.parse_args(argv)
    templates = []
    for f in a.templates:
        if Path(f).exists():
            templates += (yaml.safe_load(Path(f).read_text(encoding="utf-8")) or {}).get("templates") or []
    errs = validate_templates({"templates": templates}, load_known(Path(a.ref)))   # 合并校验,id 跨文件也不能重复
    from poe2radar.kb import KbError, load_entries
    try:
        entries = load_entries(Path(a.kb))
    except KbError as ex:
        entries = []
        errs.append(f"知识库读取失败:{ex}")
    kb_errs, kb_warns = check_kb_refs(templates, entries)
    errs += kb_errs
    for w in kb_warns:
        print("  警告:" + w, file=sys.stderr)
    if errs:
        print("模板校验失败:", file=sys.stderr)
        for e in errs:
            print("  - " + e, file=sys.stderr)
        return 1
    print(f"模板校验通过:{len(templates)} 个")
    return 0


if __name__ == "__main__":
    sys.exit(main())
