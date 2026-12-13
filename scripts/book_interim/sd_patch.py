"""临时补丁:RePoE 1.0 导出的词条翻译为空。用 0.5.5.10 的 stat_descriptions 提供交易编号,
文字换成 1.0 交易网站写法;0.5 里没有的 1.0 新 stat,按词缀文字与交易网站写法唯一匹配补上。
用法: sd_patch.py old_sd.json mods_1_0.json trade_stats.json out.json"""
import json, re, sys
old_sd, mods, trade, out = sys.argv[1:5]
sd = json.load(open(old_sd, encoding="utf-8"))
mods = json.load(open(mods, encoding="utf-8"))
tr = json.load(open(trade, encoding="utf-8"))
explicit = {}
for g in tr["result"]:
    if g.get("id") != "explicit":
        continue
    for e in g["entries"]:
        explicit[e["id"]] = e["text"]
fixed_text = 0
for e in sd:
    for t in e.get("trade_stats") or []:
        if t.get("type") == "explicit" and t["id"] in explicit and t["text"] != explicit[t["id"]]:
            t["text"] = explicit[t["id"]]; fixed_text += 1
known = {i for e in sd for i in e["ids"]}
MARK = re.compile(r"\[([^\]|]+)\|([^\]]+)\]|\[([^\]]+)\]")
NUM = re.compile(r"\(-?\d+(?:\.\d+)?--?\d+(?:\.\d+)?\)|-?\d+(?:\.\d+)?")
def norm(s):
    s = MARK.sub(lambda m: m.group(2) or m.group(3), s)
    s = NUM.sub("#", s)
    s = s.replace("+#", "#")
    return re.sub(r"\s+", " ", s).strip().lower()
by_text = {}
for tid, txt in explicit.items():
    by_text.setdefault(norm(txt), set()).add(tid)
added = {}
for m in mods.values():
    st = [s["id"] for s in m.get("stats") or []]
    if not st or not m.get("text") or all(s in known for s in st):
        continue
    lines = m["text"].split("\n")
    if len(lines) != 1:
        continue
    cand = by_text.get(norm(lines[0]))
    if not cand or len(cand) != 1:
        continue
    tid = next(iter(cand))
    for s in st:
        if s not in known and s not in added:
            added[s] = tid
for s, tid in sorted(added.items()):
    sd.append({"ids": [s], "English": [], "trade_stats": [{"id": tid, "text": explicit[tid], "type": "explicit"}],
               "_note": "interim: matched by text against trade2 1.0"})
json.dump(sd, open(out, "w", encoding="utf-8"), ensure_ascii=False)
print(f"文字改为 1.0 写法 {fixed_text} 处;按文字补上 1.0 新 stat {len(added)} 个")
for s in sorted(added):
    if "shade" in s: print("  ", s, added[s], explicit[added[s]])
