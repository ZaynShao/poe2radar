# poe2radar/ask.py
"""说明书查询工具(命令行与本机 MCP 共用)。只查不算:不估价、不算概率。

  python -m poe2radar.ask lookup 混沌石
  python -m poe2radar.ask tier "maximum Life" 150 --base "Rusted Cuirass"
  python -m poe2radar.ask base_mods 生鏽胸甲
  python -m poe2radar.ask which_bases "movement Speed"
  python -m poe2radar.ask diff [日期前缀]
  python -m poe2radar.ask appraise --text-file item.txt
  python -m poe2radar.ask digest
  python -m poe2radar.ask kb_find templates --q 移速
"""
import argparse
import difflib
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

from poe2radar.book_db import find_base, group_tiers, load_db, stat_match

KINDS = (("bases", "base"), ("items", "item"), ("uniques", "unique"), ("gems", "gem"))
LIMIT = 10


class Book:
    def __init__(self, repo: Path = Path(".")):
        self.repo = Path(repo)
        self.db = load_db(self.repo / "data/ref/book")
        if self.db is None:
            raise RuntimeError("还没有说明书资料库(data/ref/book/),先运行 python -m poe2radar.book refresh")

    def _out(self, summary: str, **kw) -> Dict:
        kw.update({"summary": summary, "source": self.db.get("sources") or {}})
        return kw

    # a 这是什么
    def lookup(self, q: str) -> Dict:
        ql = q.strip().lower()
        exact, part, names = [], [], {}
        for sec, kind in KINDS:
            for name, rec in self.db[sec].items():
                zh = rec.get("zh") or ""
                names[name.lower()] = (kind, name)
                if zh:
                    names[zh.lower()] = (kind, name)
                if ql in (name.lower(), zh.lower()):
                    exact.append((kind, name))
                elif ql and (ql in name.lower() or ql in zh.lower()):
                    part.append((kind, name))
        hits = exact or part
        if not hits:
            hits = [names[n] for n in difflib.get_close_matches(ql, list(names), n=5, cutoff=0.6)]
        seen, matches = set(), []
        for kind, name in hits:
            if (kind, name) in seen:
                continue
            seen.add((kind, name))
            sec = dict((k, s) for s, k in KINDS)[kind]
            matches.append({"kind": kind, "name": name, **self.db[sec][name]})
            if len(matches) >= LIMIT:
                break
        if not matches:
            return self._out(f"查不到“{q}”", query=q, matches=[])
        m = matches[0]
        return self._out(f"{m['name']}({m.get('zh') or '无繁中'}),类别 {m['kind']};共 {len(matches)} 个匹配",
                         query=q, matches=matches)

    def _pools_for(self, base: Optional[str]) -> List[str]:
        if base:
            name = find_base(self.db, base)
            return [self.db["bases"][name]["pool"]] if name else []
        return sorted(self.db["pools"])

    # b 这条词缀几档
    def tier(self, stat: str, value: float, base: Optional[str] = None) -> Dict:
        cands = []
        for pid in self._pools_for(base):
            p = self.db["pools"][pid]
            for affix in ("prefix", "suffix"):
                for group, ids in sorted(p[affix].items()):
                    if not any(stat_match(self.db["mods"][i], stat) for i in ids):
                        continue
                    tiers = group_tiers(self.db, pid, affix, group)
                    hit = None
                    for t in tiers:
                        st = next((s for s in t["stats"] if stat_match({"trade_text": s["trade_text"], "text": s["id"]}, stat)),
                                  t["stats"][0])
                        if st["min"] <= value <= st["max"] or st["min"] <= -value <= st["max"]:
                            hit = (t, st)
                            break
                    top = tiers[0]
                    c = {"pool": pid, "class": p["class"], "bases": p["bases"][:5], "affix": affix, "group": group,
                         "hybrid": len(self.db["mods"][top["mod"]]["trade"]) > 1,
                         "top": {"text": top["text"], "level": top["level"]}}
                    if hit:
                        t, st = hit
                        c.update({"tier": t["tier"], "of": t["of"], "mod": t["mod"], "name": t["name"],
                                  "level": t["level"], "text": t["text"], "range": [st["min"], st["max"]],
                                  "weight": t["weight"]})
                    else:
                        c.update({"tier": None, "of": len(tiers),
                                  "note": "不在任何档的范围内(可能是品质/符文/腐化加成、混合词缀或底子不对)"})
                    cands.append(c)
        if not cands:
            return self._out(f"查不到能出“{stat}”的词缀" + (f"(底子 {base})" if base else ""), candidates=[])
        cands.sort(key=lambda c: (c["tier"] is None, c["hybrid"]))   # 命中档位的、单一词条的排前面
        c = cands[0]
        if c["tier"]:
            s = (f"{value} 在 {c['pool']}({'、'.join(c['bases'][:3])} 等)属于 T{c['tier']}/{c['of']}"
                 f"(物品等级 {c['level']}),最高 T1 {c['top']['text']}")
        else:
            s = f"{value} {c['note']};最高 T1 {c['top']['text']}"
        return self._out(s + f";共 {len(cands)} 个候选", candidates=cands)

    # c 这个底子能出什么
    def base_mods(self, base: str) -> Dict:
        name = find_base(self.db, base)
        if not name:
            return self._out(f"查不到底子“{base}”(用 lookup 试试模糊查)", base=None)
        b = self.db["bases"][name]
        pid = b["pool"]
        out = {}
        for affix in ("prefix", "suffix"):
            out[affix] = []
            for group in sorted(self.db["pools"][pid][affix]):
                tiers = group_tiers(self.db, pid, affix, group)
                top = self.db["mods"][tiers[0]["mod"]]
                out[affix].append({"group": group, "trade_text": top["trade_text"], "trade": top["trade"], "zh": top["zh"],
                                   "tiers": [{k: t[k] for k in ("tier", "of", "name", "level", "text", "weight")} for t in tiers]})
        return self._out(f"{name}({b['zh'] or '无繁中'})属于 {pid}:前缀 {len(out['prefix'])} 组、后缀 {len(out['suffix'])} 组",
                         base=name, info=b, pool=pid, **out)

    # d 哪些底子能出这条词缀
    def which_bases(self, stat: str) -> Dict:
        pools = []
        for pid in sorted(self.db["pools"]):
            p = self.db["pools"][pid]
            for affix in ("prefix", "suffix"):
                for group, ids in sorted(p[affix].items()):
                    if any(stat_match(self.db["mods"][i], stat) for i in ids):
                        top = self.db["mods"][ids[0]]
                        pools.append({"pool": pid, "class": p["class"], "bases": p["bases"], "affix": affix,
                                      "group": group, "top_text": top["text"], "top_level": top["level"]})
        classes = sorted({x["class"] for x in pools})
        s = f"“{stat}”可出现在 {len(pools)} 个词缀池(类别:{'、'.join(classes)})" if pools else f"查不到能出“{stat}”的底子"
        return self._out(s, pools=pools)

    # e 补丁改了什么
    def diff(self, version: Optional[str] = None) -> Dict:
        d = self.repo / "docs/book/变更"
        files = sorted(d.glob("*.md")) if d.exists() else []
        if version:
            files = [f for f in files if f.name.startswith(version) or version in f.name]
        if not files:
            return self._out("还没有变更记录" + (f"(匹配 {version})" if version else ""), text=None)
        f = files[-1]
        return self._out(f"变更页 {f.name}", file=str(f.relative_to(self.repo)), text=f.read_text(encoding="utf-8"))

    def appraise(self, text: str) -> Dict:
        from poe2radar.appraise import appraise_text, format_tip, load_context, looks_like_item
        if not looks_like_item(text):
            return self._out("这不像游戏里复制出的物品文字(悬停物品按 Ctrl+C)", result=None)
        ctx = load_context(self.repo)
        res = appraise_text(text, ctx)
        return self._out(" ".join(format_tip(res, ctx["zh"], values=(ctx["latest"] or {}).get("unit_div"))), result=res)

    # f 决策前查知识库(与 python -m poe2radar.kb find 相同)
    def kb_find(self, applies: str, q: Optional[str] = None, ref: Optional[str] = None) -> Dict:
        from poe2radar.kb import find, load_entries
        valid, stale = find(load_entries(self.repo / "docs/kb"), applies, q, ref)
        clean = lambda es: [{k: v for k, v in e.items() if k != "_file"} for e in es]   # noqa: E731
        s = f"用途 {applies}:有效 {len(valid)} 条" + (f",可能过期 {len(stale)} 条(不能单独作依据,先复核)" if stale else "")
        return self._out(s + ";依据里写 KN 编号", valid=clean(valid), stale=clean(stale))

    # g 买家视角搜市场 + 在用户 build 上模拟(与 python -m poe2radar.market 相同;会访问交易站)
    def market(self, category: str, mins: Optional[str] = None, req_level_max: Optional[float] = None,
               maxs: Optional[str] = None,
               price_max: Optional[float] = None, currency: Optional[str] = None, base: Optional[str] = None,
               slot: Optional[str] = None, fetch: float = 10, note: str = "",
               main_skill: Optional[str] = None, objective: str = "dps_pct") -> Dict:
        import tempfile

        from poe2radar import market as mk
        if objective not in mk.OBJECTIVES:
            raise ValueError(f"objective 只能是 {'、'.join(mk.OBJECTIVES)}")
        lows, highs = {}, {}
        for text, into in ((mins, lows), (maxs, highs)):
            for kv in (text or "").split(","):
                if kv.strip():
                    k, _, v = kv.partition("=")
                    into[k.strip()] = float(v)
        query = mk.build_query(category, base_type=base, mins=lows, maxs=highs, price_max=price_max, currency=currency,
                               req_level_max=int(req_level_max) if req_level_max is not None else None)
        league, rates, client = mk.from_repo(self.repo)
        code_file, meta = None, None
        if slot:
            bf = self.repo / "data/builds/latest.json"
            b = json.loads(bf.read_text(encoding="utf-8"))
            meta = {"source": "data/builds/latest.json", "fetched_at": b.get("fetched_at"), "level": b.get("level")}
            with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
                fh.write(b["pob_code"])
            code_file = Path(fh.name)
        try:
            rec = mk.run(client, league, query, rates, int(fetch), slot, code_file, meta, objective, note,
                         out_dir=self.repo / "data/research/market", main_skill=main_skill)
        finally:
            if code_file:
                code_file.unlink()
        return self._out(mk.render(rec), record=rec)

    def digest(self) -> Dict:
        files = sorted((self.repo / "reports/digest").glob("*.md"))
        if not files:
            return self._out("还没有每日摘要", text=None)
        return self._out(f"每日摘要 {files[-1].name}", file=files[-1].name, text=files[-1].read_text(encoding="utf-8"))


TOOLS: List[Dict] = [
    {"name": "lookup", "method": "lookup", "description": "这是什么:按英文或繁中名查底子、通货道具、传奇装备、技能宝石(支持模糊)",
     "params": [("q", "string", True, "名字,英文或繁中")]},
    {"name": "tier", "method": "tier", "description": "这条词缀几档:给词条(英文/繁中/交易网站编号片段)和数值,可选底子",
     "params": [("stat", "string", True, "词条,如 maximum Life 或 最大生命"), ("value", "number", True, "数值"),
                ("base", "string", False, "底子名,英文或繁中")]},
    {"name": "base_mods", "method": "base_mods", "description": "这个底子能出什么:列出全部前缀/后缀与分档",
     "params": [("base", "string", True, "底子名,英文或繁中")]},
    {"name": "which_bases", "method": "which_bases", "description": "哪些底子能出这条词缀",
     "params": [("stat", "string", True, "词条,英文/繁中")]},
    {"name": "diff", "method": "diff", "description": "补丁改了什么:最新一份(或按日期/版本匹配的)变更页",
     "params": [("version", "string", False, "日期前缀或版本号片段")]},
    {"name": "appraise", "method": "appraise", "description": "单件查价:游戏里 Ctrl+C 复制的物品文字(只给 active 模板结论)",
     "params": [("text", "string", True, "物品文字")]},
    {"name": "digest", "method": "digest", "description": "读最新一份每日摘要", "params": []},
    {"name": "kb_find", "method": "kb_find",
     "description": "决策前查知识库:改模板/装备门槛/过滤器规则或给定价建议前,按用途列出有效知识与可能过期知识(KN 编号)",
     "params": [("applies", "string", True, "用途:templates / gear_targets / rules / pricing / qa"),
                ("q", "string", False, "关键词(匹配结论/理由/问题)"), ("ref", "string", False, "物品或词缀名(匹配 refs)")]},
    {"name": "market", "method": "market",
     "description": "买家视角搜市场:按类别、需求等级、预算和下限搜一口价挂单(按价格升序),给了 slot 就在用户 build 上逐件模拟并标出"
                    "增益对价格的前沿。会访问交易站:每次 1 次搜索 + 最多 2 次取回,和每日抽样共用匿名额度,受限或断网时报错、不重试;"
                    "可能要等十几秒到几分钟。只评估取回的那几件,不是整个市场。查什么由你定,结果存 data/research/market/。"
                    "模拟的增益是对主技能算的:build 里有技能宝石时必须给 main_skill,没给会直接报错并列出可选技能(不花额度)",
     "params": [("category", "string", True, "交易站类别,如 weapon.dagger、armour.boots、accessory.ring"),
                ("mins", "string", False, "下限,逗号分隔:装备过滤项(dps、pdps、edps、ar、ev、es…)或词条编号,如 dps=110,explicit.stat_123=65"),
                ("maxs", "string", False, "上限,逗号分隔,键同 mins;同一个键 mins 和 maxs 填同一个数 = 锁死这条数值,用来做只命中某一件的链接"),
                ("req_level_max", "number", False, "需求等级上限(一般填角色等级)"),
                ("price_max", "number", False, "预算上限(要同时给 currency)"),
                ("currency", "string", False, "预算的货币:chaos / exalted / divine"),
                ("base", "string", False, "指定底子(英文名)"),
                ("slot", "string", False, "给了就模拟:PoB 槽位名,如 Weapon 1、Helmet"),
                ("main_skill", "string", False, "增益按哪个技能算(英文技能名,如 Shadow Assault);换一个技能,最优件可能不同"),
                ("objective", "string", False, "前沿按哪项排:dps_pct 主 DPS(默认)、hit_pct 命中、dot_pct 持续伤害、"
                                               "ehp_pct 有效生命。走持续伤害的技能别用默认:命中涨了持续伤害可能反而掉"),
                ("fetch", "number", False, "取回最便宜的多少件,默认 10,最多 20"),
                ("note", "string", False, "这次为什么查(写进存档)")]},
]


def call(book: Book, name: str, args: Dict) -> Dict:
    tool = next((t for t in TOOLS if t["name"] == name), None)
    if tool is None:
        raise ValueError(f"没有这个工具:{name}")
    kw = {}
    for pname, ptype, required, _ in tool["params"]:
        if pname in args and args[pname] is not None:
            kw[pname] = float(args[pname]) if ptype == "number" else str(args[pname])
        elif required:
            raise ValueError(f"缺少参数 {pname}")
    return getattr(book, tool["method"])(**kw)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m poe2radar.ask")
    ap.add_argument("--repo", default=".")
    sub = ap.add_subparsers(dest="tool", required=True)
    for t in TOOLS:
        sp = sub.add_parser(t["name"], help=t["description"])
        for pname, ptype, required, desc in t["params"]:
            if t["name"] == "appraise":
                sp.add_argument("--text-file", required=True, help="物品文字文件")
            elif required:
                sp.add_argument(pname, help=desc)
            else:
                sp.add_argument(f"--{pname}", help=desc)
    a = ap.parse_args(argv)
    args = {k: v for k, v in vars(a).items() if k not in ("repo", "tool")}
    if a.tool == "appraise":
        args = {"text": Path(args.pop("text_file")).read_text(encoding="utf-8-sig")}
    res = call(Book(Path(a.repo)), a.tool, args)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
