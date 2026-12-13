"""知识库校验与过期标记(KB-C3)。条目在 docs/kb/*.yaml 的 entries 列表里,规则见 docs/kb/README.md。

  python -m poe2radar.kb check                 校验(CI 跑)
  python -m poe2radar.kb mark-stale [--change P] 按说明书变更页把相关结论标“可能过期”(默认处理所有未处理页)
  python -m poe2radar.kb stats                 各状态条数
  python -m poe2radar.kb find --applies 用途 [--q 关键词] [--ref 名称]   决策前查相关知识(有效 / 可能过期分开列)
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
# 用途:templates 模板(什么值钱)/ gear_targets 装备门槛 / rules 过滤器规则 / pricing 定价与价签 / qa 仅问答
APPLIES = ("templates", "gear_targets", "rules", "pricing", "qa")
REQUIRED = ("id", "claim", "why", "confidence", "evidence", "game_version", "checked", "status", "applies_to")
# 决策文件:在这些文件里出现的 KN 编号才算“被决策引用”(AGENTS.md、README 之类说明文字不算)
DECISION_FILES = ("strategy/templates.yaml", "strategy/bases.yaml", "strategy/gear_targets.yaml", "strategy/rules.yaml")
DECISION_GLOBS = ("docs/specs/*.md",)
KN_RE = re.compile(r"KN-\d{4}")
GAME_VERSION_FILE = Path("data/ref/game_version.json")
ID_RE = re.compile(r"^KN-\d{4}$")
CHANGE_RE = re.compile(r"^- (?:新增|删除|改动) (.+?):", re.M)
KB_DIR = Path("docs/kb")


class KbError(ValueError):
    pass


def load_entries(kb_dir: Path = KB_DIR) -> List[Dict]:
    out = []
    for f in sorted(Path(kb_dir).glob("*.yaml")):
        try:
            doc = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as ex:
            mark = getattr(ex, "problem_mark", None)
            where = f"第 {mark.line + 1} 行" if mark else "位置不明"
            raise KbError(f"{f.name}: YAML 格式错({where})")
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
        ap = e.get("applies_to")
        if "applies_to" in e and ap not in (None, ""):
            if not isinstance(ap, list) or not ap:
                errs.append(f"{w}: applies_to 必须是非空列表,取值 {APPLIES}")
            else:
                for x in ap:
                    if x not in APPLIES:
                        errs.append(f"{w}: applies_to 的 {x} 不在 {APPLIES}")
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
        for x in ev:
            if isinstance(x, dict) and x.get("type") == "ref":
                if not x.get("ref"):
                    errs.append(f"{w}: ref 依据缺 ref 编号")
                elif not (Path(repo) / "data/research/refs" / f"{x.get('ref')}.json").exists():
                    errs.append(f"{w}: 参考 build {x.get('ref')} 不存在(先 refbuild add)")
        types = [x.get("type") for x in ev if isinstance(x, dict)]
        if "ref" in types and set(types) <= {"ref", "user"} and c not in ("推算", "传说"):
            errs.append(f"{w}: 只有参考 build(type: ref)的依据,可信度最高“推算”")
        if c != "传说" and types and all(t == "user" for t in types):
            errs.append(f"{w}: 只有用户说法的依据只能标“传说”")
        if c == "模拟":
            sims = [x for x in ev if isinstance(x, dict) and x.get("type") == "sim"]
            if not sims:
                errs.append(f"{w}: 可信度“模拟”必须引用模拟存档(type: sim)")
            for x in sims:
                f = Path(repo) / "data/research/sims" / f"{x.get('ref')}.json"
                if not f.exists():
                    errs.append(f"{w}: 模拟存档 {x.get('ref')} 不存在")
                    continue
                why_bad, rec = _sim_problem(f, str(x.get("ref")), e.get("game_version"))
                if why_bad:
                    errs.append(f"{w}: {x.get('ref')} 不是有效的模拟存档({why_bad})")
                elif any("RED-TEXT" in str(t) for t in (rec.get("warnings") or [])) and "红字" not in str(e.get("why") or ""):
                    errs.append(f"{w}: 引用的模拟有红字警告(PoB 未算的词条),why 里要说明影响")
        if c == "数据":
            data = [x for x in ev if isinstance(x, dict) and x.get("type") == "data"]
            if not data:
                errs.append(f"{w}: 可信度“数据”必须引用统计文件(type: data)")
            for x in data:
                if not (Path(repo) / str(x.get("ref"))).exists():
                    errs.append(f"{w}: 统计文件 {x.get('ref')} 不存在")
            if data and not any(x.get("n") for x in data):
                errs.append(f"{w}: 可信度“数据”的统计文件依据必须写样本量 n")
        if c == "实测" and not any(isinstance(x, dict) and x.get("n") and x.get("type") not in ("user", "ref")
                                   for x in ev):
            errs.append(f"{w}: 可信度“实测”必须在非用户说法、非参考 build 的依据上写样本量 n")
        if c == "官方" and "url" not in types:
            errs.append(f"{w}: 可信度“官方”必须有 type: url 的出处")
        if s == "已推翻" and e.get("replaced_by") == e.get("id"):
            errs.append(f"{w}: replaced_by 不能指向自己")
        elif s == "已推翻" and e.get("replaced_by") not in ids:
            errs.append(f"{w}: 已推翻必须写存在的 replaced_by")
    return errs


def norm_version(v) -> str:
    """游戏版本只比前三段,不足补 0:0.5.5.10 -> 0.5.5,1.0 -> 1.0.0。"""
    parts = str(v).split(".")[:3]
    if v is None:
        return "None"
    return ".".join(parts + ["0"] * (3 - len(parts)))


def _sim_problem(path: Path, stem: str, game_version):
    """返回 (问题描述 或 None, 存档内容)。"""
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return "不是合法 JSON", {}
    if not isinstance(rec, dict):
        return "顶层不是对象", {}
    if rec.get("tool") != "pob4agents":
        return "tool 不是 pob4agents", rec
    if rec.get("id") != stem:
        return "id 与文件名不符", rec
    if not rec.get("metrics"):
        return "metrics 为空", rec
    if not (rec.get("build") or {}).get("sha"):
        return "缺 build.sha", rec
    if not rec.get("pob2Version"):
        return "缺 pob2Version", rec
    if norm_version(rec.get("gamePatch")) != norm_version(game_version):
        return f"gamePatch {rec.get('gamePatch')} 与条目 game_version {game_version} 不一致", rec
    return None, rec


def load_game_version(path: Path = GAME_VERSION_FILE):
    """当前游戏版本(维护流程在补丁/开服后更新 data/ref/game_version.json,见 docs/book/维护.md)。没有文件返回 None。"""
    path = Path(path)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8")).get("version") or None


def version_lag(entries: List[Dict], current_version) -> List[str]:
    """游戏版本与当前游戏版本不同的“有效”条目编号。"""
    return [e["id"] for e in entries if isinstance(e, dict) and e.get("status") == "有效"
            and norm_version(e.get("game_version")) != norm_version(current_version)]


def find(entries: List[Dict], applies: str, q: str = None, ref: str = None):
    """决策前查知识:返回 (有效条目, 可能过期条目);已推翻的不返回。q 匹配 claim/why/question,ref 匹配 refs,都不分大小写。"""
    if applies not in APPLIES:
        raise KbError(f"用途 {applies} 不在 {APPLIES}")
    ql, rl = (q or "").lower(), (ref or "").lower()
    valid, stale = [], []
    for e in entries:
        if not isinstance(e, dict) or applies not in (e.get("applies_to") or []):
            continue
        text = " ".join(str(e.get(k) or "") for k in ("claim", "why", "question")).lower()
        if ql and ql not in text:
            continue
        if rl and rl not in [str(x).lower() for x in e.get("refs") or []]:
            continue
        if e.get("status") == "有效":
            valid.append(e)
        elif e.get("status") == "可能过期":
            stale.append(e)
    return valid, stale


def references(repo: Path = Path(".")) -> Set[str]:
    """决策文件(DECISION_FILES / DECISION_GLOBS)里出现过的 KN 编号。"""
    repo = Path(repo)
    files = [repo / f for f in DECISION_FILES] + [f for g in DECISION_GLOBS for f in sorted(repo.glob(g))]
    out: Set[str] = set()
    for f in files:
        if f.exists():
            out |= set(KN_RE.findall(f.read_text(encoding="utf-8")))
    return out


def idle(entries: List[Dict], refs: Set[str]) -> List[Dict]:
    """闲置知识:有效、用途不只是 qa,但没有任何决策文件引用。"""
    return [e for e in entries if isinstance(e, dict) and e.get("status") == "有效"
            and set(e.get("applies_to") or []) - {"qa"} and e.get("id") not in refs]


def _line(e: Dict) -> str:
    return (f"- {e['id']}({e.get('confidence')},游戏版本 {e.get('game_version')},核于 {e.get('checked')}):"
            f"{e.get('claim')}")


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
    fd = sub.add_parser("find")
    fd.add_argument("--applies", required=True, help="/".join(APPLIES))
    fd.add_argument("--q")
    fd.add_argument("--ref")
    a = ap.parse_args(argv)
    try:
        entries = load_entries(KB_DIR)
    except KbError as ex:
        print("  - " + str(ex), file=sys.stderr)
        return 1
    if a.cmd == "check":
        errs = check(entries, Path("."))
        for x in errs:
            print("  - " + x, file=sys.stderr)
        print(f"知识库 {len(entries)} 条," + ("校验通过" if not errs else f"{len(errs)} 处错误"))
        return 1 if errs else 0
    if a.cmd == "find":
        try:
            valid, stale = find(entries, a.applies, a.q, a.ref)
        except KbError as ex:
            print("  - " + str(ex), file=sys.stderr)
            return 1
        print(f"用途 {a.applies}:有效 {len(valid)} 条" + ("" if valid else "(没有可作依据的知识)"))
        for e in valid:
            print(_line(e))
        if stale:
            print(f"\n可能过期 {len(stale)} 条(不能单独作依据;用前先按 why 复核):")
            for e in stale:
                print(_line(e) + f"\n  why:{e.get('why')}")
        print("\n依据里写 KN 编号(如 evidence 的 kb: KN-0001)。")
        return 0
    if a.cmd == "mark-stale":
        errs = check(entries, Path("."))
        if errs:
            for x in errs:
                print("  - " + x, file=sys.stderr)
            print("知识库校验未过,不改写(先修好再标过期)")
            return 1
        marked_file = KB_DIR / ".stale_marked"
        done = set(marked_file.read_text(encoding="utf-8").split("\n")) if marked_file.exists() else set()
        if a.change:
            pages = [Path(a.change)]
        else:
            pages = [p for p in sorted(Path("docs/book/变更").glob("*.md")) if p.name not in done]
        if not pages:
            print("没有未处理的变更页")
            return 0
        hit = []
        for page in pages:
            hit += mark_stale(entries, page_keys(page))
            done.add(page.name)
        if hit:
            _save(entries, KB_DIR)
        marked_file.write_text("".join(n + "\n" for n in sorted(x for x in done if x)), encoding="utf-8")
        print(f"按 {'、'.join(p.name for p in pages)} 标记可能过期:{'、'.join(hit) or '无'}")
        return 0
    counts = {s: sum(1 for e in entries if e.get("status") == s) for s in STATUS}
    print("知识库:" + ",".join(f"{s} {n}" for s, n in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
