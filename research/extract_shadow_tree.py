#!/usr/bin/env python3
"""从 PoB2 的 tree.lua 重新生成 research/data/shadow_passive_tree_1_0.json(伤害模型用的暗影天赋树)。

  python research/extract_shadow_tree.py <tree.lua> <PoB2 提交号> <提交日期> [输出 json]

tree.lua = PathOfBuildingCommunity/PathOfBuilding-PoE2 的 src/TreeData/1_0/tree.lua。
用提交 868135a 的 tree.lua 跑,节点与 2026-12-13 那版完全一致(2386 个)。
"""
import json
import sys
from collections import deque
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "passive_tree"))
from luatable import parse  # noqa: E402

START, MAX_POINTS = 44683, 22
SKIP = ("ascendancyName", "isOnlyImage", "isQuestReward", "isQuestFlagNode")   # 升华、装饰、任务奖励节点不算


def arr(t):
    return [t[k] for k in sorted(t)] if t else []


def extract(nodes):
    use = {i: n for i, n in nodes.items() if not any(n.get(k) for k in SKIP)
           and (i == START or not n.get("classesStart"))
           and not (n.get("unlockConstraint") or {}).get("ascendancy")}
    adj = {i: set() for i in use}
    for i, n in use.items():
        for c in arr(n.get("connections")):
            if c["id"] in use and c["id"] != i:
                adj[i].add(c["id"])
                adj[c["id"]].add(i)
    dist, queue = {START: 0}, deque([START])
    while queue:
        i = queue.popleft()
        for j in adj[i] - dist.keys():
            dist[j] = dist[i] + 1
            queue.append(j)
    keep = {i for i, d in dist.items() if d <= MAX_POINTS}
    out = {}
    for i in sorted(keep):
        n = use[i]
        shown = (n.get("options") or {}).get("Shadow") if n.get("isSwitchable") else None
        shown = shown or n
        kind = ("S" if i == START else "K" if n.get("isKeystone") else "J" if n.get("isJewelSocket")
                else "N" if n.get("isNotable") else "s")
        out[str(i)] = {"n": shown["name"], "k": kind, "s": arr(shown.get("stats")),
                       "a": [str(x) for x in sorted(adj[i] & keep)]}
        unlock = arr((n.get("unlockConstraint") or {}).get("nodes"))
        if unlock:
            out[str(i)]["u"] = [str(x) for x in unlock]
    return out


def main(argv):
    lua, commit, day = argv[:3]
    path = Path(argv[3]) if len(argv) > 3 else HERE / "data/shadow_passive_tree_1_0.json"
    doc = json.loads((HERE / "data/shadow_passive_tree_1_0.json").read_text(encoding="utf-8"))
    doc["_meta"]["source"] = ("PathOfBuildingCommunity/PathOfBuilding-PoE2 (MIT), src/TreeData/1_0/tree.lua, "
                              f"commit {commit} ({day})")
    doc["_meta"]["extracted"] = date.today().isoformat()
    doc["nodes"] = extract(parse(Path(lua).read_text(encoding="utf-8"))["nodes"])
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"已写入 {path}:{len(doc['nodes'])} 个节点")


if __name__ == "__main__":
    main(sys.argv[1:])
