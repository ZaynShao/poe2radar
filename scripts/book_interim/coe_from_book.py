"""用法: coe_from_book.py data/ref/book/mods.json vendor/book/coe/poec_data.json
从旧说明书 mods.json 反推 CoE 权重表(group|level -> weight),写成 coe_weights 能读的最小 poec_data.json。"""
import json, sys
mods = json.load(open(sys.argv[1], encoding="utf-8"))
seq, tiers, seen = [], {}, {}
for mid, m in mods.items():
    w = m.get("weight")
    if w is None:
        continue
    k = (m["group"], m["level"])
    if k in seen:
        assert seen[k] == w, (k, seen[k], w)
        continue
    seen[k] = w
    i = str(len(seq))
    seq.append({"id_modifier": i, "modgroups": json.dumps([m["group"]])})
    tiers[i] = {"carried": [{"ilvl": m["level"], "weighting": w}]}
out = {"modifiers": {"seq": seq}, "tiers": tiers}
open(sys.argv[2], "w", encoding="utf-8").write("poecd=" + json.dumps(out))
print("weights:", len(seen))
