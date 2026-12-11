"""说明书:新旧两版资料库的差异 → docs/book/变更/<日期>_<旧>_to_<新>.md。"""
from typing import Dict, List

DIFF_SECTIONS = ("bases", "mods", "items", "uniques", "gems")
LABEL = {"bases": "底子", "mods": "词缀", "items": "通货道具", "uniques": "传奇装备", "gems": "技能宝石"}
LIST_MAX = 200


def diff_db(old: Dict, new: Dict) -> Dict[str, Dict[str, List[str]]]:
    out = {}
    for s in DIFF_SECTIONS:
        o, n = old.get(s) or {}, new.get(s) or {}
        out[s] = {"added": sorted(set(n) - set(o)), "removed": sorted(set(o) - set(n)),
                  "changed": sorted(k for k in set(o) & set(n) if o[k] != n[k])}
    return out


def is_empty(d: Dict) -> bool:
    return not any(v for sec in d.values() for v in sec.values())


def _desc(sec: str, rec: Dict) -> str:
    if sec == "mods":
        return f"{rec.get('text')}(物品等级 {rec.get('level')},权重 {rec.get('weight') or '未知'})"
    if sec == "items":
        return rec.get("description") or ""
    return rec.get("zh") or ""


def render_diff(d: Dict, old: Dict, new: Dict, old_v: str, new_v: str) -> str:
    out = [f"# 说明书变更:{old_v} → {new_v}", "", "> 程序生成。Dots 据此判断补丁改了什么(见 维护.md)。", ""]
    if is_empty(d):
        return "\n".join(out + ["没有变化。"]) + "\n"
    for s in DIFF_SECTIONS:
        x = d[s]
        out += [f"## {LABEL[s]}:新增 {len(x['added'])}、删除 {len(x['removed'])}、改动 {len(x['changed'])}", ""]
        for k in x["added"][:LIST_MAX]:
            out.append(f"- 新增 {k}:{_desc(s, new[s][k])}")
        for k in x["removed"][:LIST_MAX]:
            out.append(f"- 删除 {k}:{_desc(s, old[s][k])}")
        for k in x["changed"][:LIST_MAX]:
            out.append(f"- 改动 {k}:{_desc(s, old[s][k])} → {_desc(s, new[s][k])}")
        if max(len(v) for v in x.values()) > LIST_MAX:
            out.append(f"- ……超过 {LIST_MAX} 条只列前 {LIST_MAX} 条")
        out.append("")
    return "\n".join(out)
