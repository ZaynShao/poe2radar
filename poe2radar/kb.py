"""知识库校验与过期标记(KB-C3)。条目在 docs/kb/*.yaml 的 entries 列表里,规则见 docs/kb/README.md。

  python -m poe2radar.kb check                 校验(CI 跑)
  python -m poe2radar.kb mark-stale [--change P] 按说明书变更页把相关结论标“可能过期”(默认最新一页)
  python -m poe2radar.kb stats                 各状态条数
"""
import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Set

import yaml

CONFIDENCE = ("实测", "官方", "数据", "模拟", "推算", "传说")
STATUS = ("有效", "可能过期", "已推翻")
REQUIRED = ("id", "claim", "why", "confidence", "evidence", "game_version", "checked", "status")
ID_RE = re.compile(r"^KN-\d{4}$")
CHANGE_RE = re.compile(r"^- (?:新增|删除|改动) (.+?):", re.M)
KB_DIR = Path("docs/kb")


def load_entries(kb_dir: Path = KB_DIR) -> List[Dict]:
    out = []
    for f in sorted(Path(kb_dir).glob("*.yaml")):
        doc = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        if not isinstance(doc, dict):
            out.append(doc)     # 留给 check 报错
            continue
        for e in doc.get("entries") or []:
            if isinstance(e, dict):
                e["_file"] = f.name
            out.append(e)
    return out


def check(entries: List[Dict], repo: Path) -> List[str]:
    errs = []
    for i, e in enumerate(entries, 1):
        if not isinstance(e, dict):
            errs.append(f"第 {i} 条不是映射(键值对)")
    entries = [e for e in entries if isinstance(e, dict)]
    ids = [e.get("id") for e in entries]
    for e in entries:
        w = e.get("id") or "?"
        for k in REQUIRED:
            if k not in e or e[k] in (None, ""):
                errs.append(f"{w}: 缺 {k}")
        if e.get("id") and not ID_RE.match(str(e["id"])):
            errs.append(f"{w}: 编号要写成 KN-0001 形式")
        if ids.count(e.get("id")) > 1:
            errs.append(f"{w}: 编号重复")
        c, s, ev = e.get("confidence"), e.get("status"), e.get("evidence") or []
        if c != "传说" and not e.get("refs"):
            errs.append(f"{w}: 缺 refs(涉及的物品/词缀),否则补丁后无法标过期")
        if e.get("refs") is not None and not isinstance(e.get("refs"), list):
            errs.append(f"{w}: refs 必须是列表")
        if c not in CONFIDENCE:
            errs.append(f"{w}: 可信度 {c} 不在 {CONFIDENCE}")
        if s not in STATUS:
            errs.append(f"{w}: 状态 {s} 不在 {STATUS}")
        if not isinstance(ev, list):
            errs.append(f"{w}: evidence 必须是列表")
            ev = []
        if not ev:
            errs.append(f"{w}: evidence 不能为空")
        if any(not isinstance(x, dict) for x in ev):
            errs.append(f"{w}: evidence 每项必须是映射(type/ref)")
        types = [x.get("type") for x in ev if isinstance(x, dict)]
        if c == "推算" and types and all(t == "user" for t in types):
            errs.append(f"{w}: 只有用户说法的依据只能标“传说”")
        if c == "模拟":
            sims = [x for x in ev if isinstance(x, dict) and x.get("type") == "sim"]
            if not sims:
                errs.append(f"{w}: 可信度“模拟”必须引用模拟存档(type: sim)")
            for x in sims:
                if not (Path(repo) / "data/research/sims" / f"{x.get('ref')}.json").exists():
                    errs.append(f"{w}: 模拟存档 {x.get('ref')} 不存在")
        if c == "数据":
            data = [x for x in ev if isinstance(x, dict) and x.get("type") == "data"]
            if not data:
                errs.append(f"{w}: 可信度“数据”必须引用统计文件(type: data)")
            for x in data:
                if not (Path(repo) / str(x.get("ref"))).exists():
                    errs.append(f"{w}: 统计文件 {x.get('ref')} 不存在")
        if c == "实测" and not any(isinstance(x, dict) and x.get("n") for x in ev):
            errs.append(f"{w}: 可信度“实测”必须写样本量 n")
        if c == "官方" and "url" not in types:
            errs.append(f"{w}: 可信度“官方”必须有 type: url 的出处")
        if s == "已推翻" and e.get("replaced_by") == e.get("id"):
            errs.append(f"{w}: replaced_by 不能指向自己")
        elif s == "已推翻" and e.get("replaced_by") not in ids:
            errs.append(f"{w}: 已推翻必须写存在的 replaced_by")
    return errs


def changed_keys(change_md: str) -> Set[str]:
    return set(CHANGE_RE.findall(change_md))


def page_keys(page: Path) -> Set[str]:
    """变更页的全部 key:有同名 .json(cmd_refresh 写的完整清单)就用它,否则解析 md(可能被 200 条截断)。"""
    side = page.with_suffix(".json")
    if side.exists():
        return set(json.loads(side.read_text(encoding="utf-8")))
    return changed_keys(page.read_text(encoding="utf-8"))


def mark_stale(entries: List[Dict], keys: Set[str]) -> List[str]:
    hit = []
    for e in entries:
        if not isinstance(e, dict):
            continue
        if e.get("status") == "有效" and set(e.get("refs") or []) & keys:
            e["status"] = "可能过期"
            hit.append(e["id"])
    return hit


def _header(path: Path) -> str:
    """保留文件开头连续的 # 注释行(人写的说明),改写时原样放回。"""
    if not path.exists():
        return ""
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            break
        lines.append(line)
    return "".join(x + "\n" for x in lines)


def _save(entries: List[Dict], kb_dir: Path) -> None:
    by_file: Dict[str, List[Dict]] = {}
    for e in entries:
        by_file.setdefault(e["_file"], []).append({k: v for k, v in e.items() if k != "_file"})
    for name, es in by_file.items():
        path = Path(kb_dir) / name
        body = yaml.safe_dump({"entries": es}, allow_unicode=True, sort_keys=False)
        path.write_text(_header(path) + body, encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m poe2radar.kb")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    m = sub.add_parser("mark-stale")
    m.add_argument("--change")
    sub.add_parser("stats")
    a = ap.parse_args(argv)
    entries = load_entries(KB_DIR)
    if a.cmd == "check":
        errs = check(entries, Path("."))
        for x in errs:
            print("  - " + x, file=sys.stderr)
        print(f"知识库 {len(entries)} 条," + ("校验通过" if not errs else f"{len(errs)} 处错误"))
        return 1 if errs else 0
    if a.cmd == "mark-stale":
        errs = check(entries, Path("."))
        if errs:
            for x in errs:
                print("  - " + x, file=sys.stderr)
            print("知识库校验未过,不改写(先修好再标过期)")
            return 1
        pages = sorted(Path("docs/book/变更").glob("*.md"))
        page = Path(a.change) if a.change else (pages[-1] if pages else None)
        if not page:
            print("没有变更页")
            return 0
        hit = mark_stale(entries, page_keys(page))
        if hit:
            _save(entries, KB_DIR)
        print(f"按 {page.name} 标记可能过期:{'、'.join(hit) or '无'}")
        return 0
    counts = {s: sum(1 for e in entries if e.get("status") == s) for s in STATUS}
    print("知识库:" + ",".join(f"{s} {n}" for s, n in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
