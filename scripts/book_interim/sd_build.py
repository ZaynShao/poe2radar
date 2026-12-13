"""说明书 1.0 过渡期:生成 vendor/book/repoe/stat_descriptions.json(只含 book 用到的交易编号)。

RePoE 1.0 导出的词条翻译是空的。交易编号按优先级取:
  1. PoB2 dev 的 1.0 英文词条表(src/Data/StatDescriptions/*.lua),文字与交易网站 1.0 写法唯一匹配
     (本地词条 local_* 先找带“(Local)”的写法);
  2. 1 没对上或有歧义时,用 RePoE 0.5.5.10 翻译表里的交易编号(文字换成 1.0 交易网站写法);
     非本地词条 1 和 2 不一致时用 2(交易网站用“Global”、基石名区分的,PoB 文字对不准);
  3. 仍没有时,用 RePoE 1.0 mods.json 的词缀文字与交易网站唯一匹配。
有歧义的(一段文字对上多个交易编号)不猜,写进报告。

用法: sd_build.py <PoB StatDescriptions 目录> <0.5 stat_descriptions.json> <RePoE 1.0 mods.json> <data/ref/stats.json> <输出 json> [报告 json]
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lua_table  # noqa: E402

pob_dir, old_sd_p, mods_p, trade_p, out_p = sys.argv[1:6]
report_p = sys.argv[6] if len(sys.argv) > 6 else None

MARK = re.compile(r"\[([^\]|]+)\|([^\]]+)\]|\[([^\]]+)\]")
PH = re.compile(r"\{\d*(?::[^}]*)?\}")
NUM = re.compile(r"\(-?\d+(?:\.\d+)?--?\d+(?:\.\d+)?\)|-?\d+(?:\.\d+)?")


def norm(s, numbers=False):
    s = MARK.sub(lambda m: m.group(2) or m.group(3), s)
    s = PH.sub("#", s)
    if numbers:
        s = NUM.sub("#", s)
    s = s.replace("+#", "#")
    return re.sub(r"\s+", " ", s).strip().lower()


trade = json.load(open(trade_p, encoding="utf-8"))
explicit = {e["id"]: e["text"] for g in trade["result"] if g.get("id") == "explicit" for e in g["entries"]}
by_text = {}
for tid, txt in explicit.items():
    by_text.setdefault(norm(txt), set()).add(tid)

mods = json.load(open(mods_p, encoding="utf-8"))
need = sorted({s["id"] for m in mods.values() for s in m.get("stats") or []})
need_set = set(need)

# 1) PoB2 1.0 英文词条表
pob, pob_amb, pob_desc = {}, {}, {}
for f in sorted(Path(pob_dir).glob("*.lua")):
    d = lua_table.parse(f.read_text(encoding="utf-8"))
    for k, e in d.items():
        if not isinstance(k, int) or not isinstance(e, dict):
            continue
        stats = lua_table.arr(e.get("stats") or {})
        if not stats or not any(s in need_set for s in stats):
            continue
        variants = lua_table.arr(e.get(1) or {})
        texts = [v.get("text") for v in variants if isinstance(v, dict) and v.get("text")]
        local = all(s.startswith("local_") for s in stats)
        hits = set()
        for t in texts:
            for line in t.split("\n"):
                n = norm(line)
                if local and (n + " (local)") in by_text:
                    hits |= by_text[n + " (local)"]
                elif n in by_text:
                    hits |= by_text[n]
        for s in stats:
            if s in pob or s in pob_amb:
                continue
            pob_desc[s] = texts[0] if texts else None
            if len(hits) == 1:
                pob[s] = next(iter(hits))
            elif len(hits) > 1:
                pob_amb[s] = sorted(hits)

# 2) RePoE 0.5.5.10
old = {}
for e in json.load(open(old_sd_p, encoding="utf-8")):
    ts = [t for t in (e.get("trade_stats") or []) if t.get("type") == "explicit"]
    for s in e.get("ids") or []:
        if ts and s not in old:
            old[s] = [t["id"] for t in ts]

# 3) RePoE 1.0 词缀文字
modtext, mod_amb = {}, {}
for m in mods.values():
    st = [s["id"] for s in m.get("stats") or []]
    if not st or not m.get("text") or "\n" in m["text"]:
        continue
    cand = by_text.get(norm(m["text"], numbers=True)) or set()
    for s in st:
        if len(cand) == 1:
            modtext.setdefault(s, next(iter(cand)))
        elif len(cand) > 1:
            mod_amb.setdefault(s, sorted(cand))

def _valid(v):
    """一个或多个交易编号 → 仍在 1.0 交易网站上的那些(列表);没有时返回空列表。"""
    if not v:
        return []
    return [t for t in ([v] if isinstance(v, str) else v) if t in explicit]


final, src = {}, {}
for s in need:
    order = (("pob", pob), ("repoe0.5", old), ("modtext", modtext))
    # 非本地词条两边不一致时信 0.5:交易网站用“Global”和基石名区分的那些,PoB 的文字对不准;
    # 本地词条(local_*)信 PoB:交易网站带“(Local)”,RePoE 0.5 的翻译表没有这个区分。
    if not s.startswith("local_") and s in pob and _valid(old.get(s)) and pob[s] not in old[s]:
        order = (("repoe0.5", old), ("pob", pob), ("modtext", modtext))
    for name, table in order:
        tids = _valid(table.get(s))
        if tids:
            final[s], src[s] = tids, name
            break

entries = [{"ids": [s], "English": [], "trade_stats": [{"id": t, "text": explicit[t], "type": "explicit"} for t in ts],
            "_source": src[s]} for s, ts in sorted(final.items())]
json.dump(entries, open(out_p, "w", encoding="utf-8"), ensure_ascii=False)

conflicts = {s: {"pob": pob[s], "repoe0.5": old[s], "used": src.get(s)} for s in pob
             if _valid(old.get(s)) and pob[s] not in old[s]}
rep = {"need": len(need), "matched": len(final),
       "by_source": {k: sum(1 for v in src.values() if v == k) for k in ("pob", "repoe0.5", "modtext")},
       "pob_ambiguous": {s: pob_amb[s] for s in sorted(pob_amb) if s not in final or src[s] != "pob"},
       "pob_vs_repoe05_conflicts": conflicts}
if report_p:
    json.dump(rep, open(report_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps({k: v for k, v in rep.items() if k in ("need", "matched", "by_source")}, ensure_ascii=False),
      "PoB 有歧义", len(pob_amb), "PoB 与 0.5 不一致", len(conflicts))
