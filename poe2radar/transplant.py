"""BD 参考与移植(RB-C4–C8):用户 build 对比参考 build,装备与主技能辅助宝石逐项移植模拟,
出“提升输出 / 补短板”汇总。只用本机 pob4agents 离线命令(经 simulate.run),不联网。
用法:python -m poe2radar.simulate compare --ref <编号>;python -m poe2radar.simulate transplant --ref <编号>
"""
import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from poe2radar import pobxml
from poe2radar.gear import SLOTS, _parse_item
from poe2radar.kb import norm_version
from poe2radar.simulate import (SIMS, Runner, build_block, metric_pairs, run, simulate_equip, summary_metrics,
                                write_record)

HITS = (("PhysicalMaximumHitTaken", "物理"), ("FireMaximumHitTaken", "火"), ("ColdMaximumHitTaken", "冰"),
        ("LightningMaximumHitTaken", "电"), ("ChaosMaximumHitTaken", "混沌"))
RESISTS = (("FireResist", "火抗"), ("ColdResist", "冰抗"), ("LightningResist", "电抗"), ("ChaosResist", "混沌抗"))
RES_CAP = 75
WORST_DROP, ONE_HIT_DROP, EHP_DROP = 0.05, 0.10, 0.05     # RB-C7:经验值,用户新赛季 build 导入后校准
SECTIONS = ("提升输出", "补短板", "无提升")
ATTRS = (("strength", "Str", "力量"), ("dexterity", "Dex", "敏捷"), ("intelligence", "Int", "智力"))
EPS = 1e-9
POB_CONFIG = "用户 build 自带的 PoB 设置,本轮未改"


class PrecheckError(Exception):
    pass


def precheck_league(build_league: Optional[str], current_league: str) -> None:
    if not current_league or current_league == "Standard":
        raise PrecheckError("找不到当前赛季联赛(data/ref/leagues.json 里没有赛季交易联赛),"
                            "先跑 python -m poe2radar.refdata 更新")
    if build_league != current_league:
        raise PrecheckError(f"你的 build 属于 {build_league or '未知联赛'},不是当前赛季 {current_league}:"
                            "先刷新 build(新赛季角色导入后再跑)")


def precheck_engine(patch: Optional[str], game_version: str) -> None:
    if not patch:
        raise PrecheckError("引擎没有报告游戏版本,无法确认数据版本")
    if norm_version(patch) != norm_version(game_version):
        raise PrecheckError(f"引擎数据还是 {patch},当前游戏版本 {game_version}:"
                            "等 PoB2 正式版含新版数据并更新引擎后再跑(见 hub「等条件满足再做」)")


def engine_patch(doc: Dict) -> Optional[str]:
    return (doc.get("versionStamp") or {}).get("gamePatch") or doc.get("gamePatch")


def engine_data_patch(doc: Dict) -> Optional[str]:
    """引擎数据版本(targetGamePatch);旧引擎没有时退回 gamePatch。"""
    return (doc.get("versionStamp") or {}).get("targetGamePatch") or engine_patch(doc)


def full_metrics(partial: Dict[str, Dict], baseline: Dict[str, float]) -> Dict[str, Dict]:
    out = {k: {"before": v, "after": v, "delta": 0, "deltaPct": 0.0} for k, v in baseline.items()}
    out.update(partial)
    return out


def _v(m: Dict, k: str, side: str) -> Optional[float]:
    return (m.get(k) or {}).get(side)


def worst_hit(m: Dict, side: str) -> Optional[float]:
    vals = [_v(m, k, side) for k, _ in HITS if _v(m, k, side) is not None]
    return min(vals) if vals else None


def _dropped(b: Optional[float], a: Optional[float], frac: float) -> bool:
    return b is not None and a is not None and b > 0 and a < b * (1 - frac) - EPS


def cost_flags(m: Dict) -> List[str]:
    flags = []
    wb, wa = worst_hit(m, "before"), worst_hit(m, "after")
    if _dropped(wb, wa, WORST_DROP):
        flags.append(f"最弱一击 {wb:.0f}→{wa:.0f}")
    for k, name in HITS:
        if _dropped(_v(m, k, "before"), _v(m, k, "after"), ONE_HIT_DROP):
            flags.append(f"{name}最大一击 {_v(m, k, 'before'):.0f}→{_v(m, k, 'after'):.0f}")
    if _dropped(_v(m, "TotalEHP", "before"), _v(m, "TotalEHP", "after"), EHP_DROP):
        flags.append(f"有效血量 {_v(m, 'TotalEHP', 'before'):.0f}→{_v(m, 'TotalEHP', 'after'):.0f}")
    for k, name in RESISTS:
        b, a = _v(m, k, "before"), _v(m, k, "after")
        if b is None or a is None:
            continue
        if b >= RES_CAP and a < b:
            flags.append(f"{name}掉出上限 {b:.0f}%→{a:.0f}%")
        elif a < 0 <= b:
            flags.append(f"{name}变负 {b:.0f}%→{a:.0f}%")
    return flags


def _dps_gain(m: Dict) -> float:
    return (m.get("CombinedDPS") or {}).get("deltaPct") or 0.0


def _worst_gain(m: Dict) -> float:
    wb, wa = worst_hit(m, "before"), worst_hit(m, "after")
    return (wa / wb - 1) if (wb and wa is not None) else 0.0


def _fills_resist(m: Dict) -> bool:
    return any((_v(m, k, "before") or 0) < RES_CAP <= (_v(m, k, "after") or 0) for k, _ in RESISTS
               if _v(m, k, "before") is not None and _v(m, k, "after") is not None)


def classify(m: Dict) -> str:
    if _dps_gain(m) > EPS:
        return "提升输出"
    if _worst_gain(m) > EPS or _fills_resist(m):
        return "补短板"
    return "无提升"


def rank(entries: List[Dict]) -> Dict[str, List[Dict]]:
    sec: Dict[str, List[Dict]] = {s: [] for s in SECTIONS}
    for e in entries:
        sec[classify(e["metrics"])].append(e)
    sec["提升输出"].sort(key=lambda e: (bool(e["flags"]), -_dps_gain(e["metrics"])))
    sec["补短板"].sort(key=lambda e: (bool(e["flags"]), -_worst_gain(e["metrics"])))
    return sec


def requirement_gap(item_text: str, bases: Dict, level: Optional[int], attrs: Dict) -> Optional[str]:
    req = ((bases or {}).get(_parse_item(item_text).get("base") or "") or {}).get("req") or {}
    m = re.search(r"^LevelReq:\s*(\d+)", item_text, re.M)
    need_lv = max(int(m.group(1)) if m else 0, req.get("level") or 0)
    gaps = []
    if level is not None and need_lv > level:
        gaps.append(f"等级需 {need_lv}(你 {level})")
    for key, stat, zh in ATTRS:
        need, have = req.get(key) or 0, attrs.get(stat)
        if need and have is not None and need > have:
            gaps.append(f"{zh}需 {need}(你现在 {have:.0f})")
    return ";".join(gaps) or None


def _vt(v) -> tuple:
    return tuple(int(x) for x in norm_version(v).split(".") if x.isdigit())


def outdated(guide_version, current) -> bool:
    return bool(current) and _vt(guide_version) < _vt(current)


def _pct(m: Dict, k: str) -> str:
    return f"{(m.get(k) or {}).get('deltaPct') or 0.0:+.1f}%"


def render_md(r: Dict) -> str:
    b = r["baseline"]
    out = [f"# 参考 build 移植汇总 · {r['ref']} · {r['date']}", "",
           f"参考:{r['ref_title']}({r['ref_author']},攻略版本 {r['ref_game_version']});整体对比存档 {r['compare_sim']}"]
    if r.get("guide_outdated"):
        out += ["", f"> ⚠️ 攻略版本落后:攻略 {r['ref_game_version']},当前游戏 {r['game_version']}"]
    out += ["", f"你的基线:DPS {b.get('CombinedDPS') or 0:.0f},有效血量 {b.get('TotalEHP') or 0:.0f},"
                f"最弱一击 {b.get('worst_hit') or 0:.0f}", "",
            "输出与生存分开看,不合成一个分数;“有代价”规则见规格 RB-C7(5% / 10% 门槛待校准)。", ""]
    for s in SECTIONS:
        out += [f"## {s}", ""]
        rows = r["sections"].get(s) or []
        if not rows:
            out += ["(无)", ""]
            continue
        out += ["| 项目 | DPS | 最弱一击 | 有效血量 | 标记 | 模拟存档 |", "|---|---|---|---|---|---|"]
        for e in rows:
            m = e["metrics"]
            marks = list(e.get("flags") or [])
            if e.get("requirements"):
                marks.append(f"需求不满足:{e['requirements']}")
            if any("RED-TEXT" in str(w) for w in e.get("warnings") or []):
                marks.append("红字警告")
            out.append(f"| {e['label']} | {_pct(m, 'CombinedDPS')} | "
                       f"{worst_hit(m, 'before') or 0:.0f}→{worst_hit(m, 'after') or 0:.0f} | "
                       f"{_pct(m, 'TotalEHP')} | {';'.join(marks) or '-'} | {e['sim_id']} |")
        out.append("")
    if r.get("failed"):
        out += ["## 未能模拟", ""] + [f"- {f['label']}:{f['error']}" for f in r["failed"]] + [""]
    if r.get("skipped"):
        out += ["## 说明", ""] + [f"- {x}" for x in r["skipped"]] + [""]
    t = r.get("tree") or {}
    if t:
        out += ["## 天赋树差异(只列不算)", "",
                f"- 你点了、参考没点:{t.get('removed', 0)} 个;参考点了、你没点:{t.get('added', 0)} 个"
                f"(节点清单见整体对比存档 {r['compare_sim']})", ""]
    return "\n".join(out) + "\n"


REPORTS = Path("data/research/transplant")
SIM_ERRORS = (RuntimeError, ValueError, OSError, KeyError, TypeError)


def _tmp(text: str) -> str:
    fd, path = tempfile.mkstemp(suffix=".txt")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def _today(today: Optional[str]) -> str:
    return today or datetime.now().strftime("%Y-%m-%d")


def _record(kind: str, user_code: str, build_meta: Optional[Dict], ref_id: str, doc: Dict, metrics: Dict,
            today: str, **extra) -> Dict:
    rec = {"id": "", "date": today, "kind": kind, "ref": ref_id, "build": build_block(user_code, build_meta),
           "metrics": metrics, "pob_config": POB_CONFIG, "warnings": doc.get("warnings") or [], "pob2Version": doc.get("pob2Version"),
           "gamePatch": engine_patch(doc), "tool": "pob4agents"}
    rec.update(extra)
    return rec


def _load_and_check(code_file: str, runner: Optional[Runner], game_version: Optional[str]) -> Dict:
    run(["load", "--file", code_file], runner)
    doc = run(["summary"], runner)
    if game_version:
        precheck_engine(engine_data_patch(doc), game_version)
        vs = doc.get("versionStamp") or {}
        if vs.get("patchMismatch"):
            raise PrecheckError(f"你的 build 用的是 {vs.get('gamePatch')} 版数据,引擎是 {vs.get('targetGamePatch')}:"
                                "先导入新赛季角色再跑")
    return doc


def run_compare(ref: Dict, user_code: str, runner: Optional[Runner] = None, out_dir: Path = SIMS,
                today: Optional[str] = None, build_meta: Optional[Dict] = None,
                game_version: Optional[str] = None) -> Dict:
    today = _today(today)
    uf = None
    rf = None
    try:
        uf = _tmp(user_code)
        rf = _tmp(ref["pob_code"])
        _load_and_check(uf, runner, game_version)
        doc = run(["compare", "--file", rf], runner)
    finally:
        for f in (uf, rf):
            if f:
                os.unlink(f)
    mine, other = doc.get("main") or {}, doc.get("ref") or {}
    def side(d: Dict) -> Dict:
        raw = {"CombinedDPS": d.get("primaryDps"), "TotalEHP": d.get("totalEhp"), "Life": d.get("life")}
        return {k: v for k, v in raw.items() if v is not None}
    metrics = metric_pairs(side(mine), side(other))
    if not metrics:
        raise RuntimeError("对比结果没有可用指标")
    tree = doc.get("treeDiff") or {}
    rec = _record("compare", user_code, build_meta, ref["id"], doc, metrics, today, note=f"对比参考 {ref['id']}",
                  dimensions=doc.get("dimensions") or [],
                  treeDiff={"removedNodes": tree.get("removedNodes") or [], "addedNodes": tree.get("addedNodes") or []})
    return write_record(rec, Path(out_dir), today)


def _entry(label: str, kind: str, rec: Dict, baseline: Dict[str, float], req: Optional[str]) -> Dict:
    m = full_metrics(rec.get("metrics") or {}, baseline)
    return {"label": label, "kind": kind, "sim_id": rec["id"], "metrics": m, "flags": cost_flags(m),
            "requirements": req, "warnings": rec.get("warnings") or []}


def _gem_entries(uxml: str, rxml: str, user_code: str, ref: Dict, baseline: Dict[str, float],
                 runner: Optional[Runner], out_dir: Path, today: str, build_meta: Optional[Dict],
                 failed: List[Dict], skipped: List[str]) -> List[Dict]:
    mu, mr = pobxml.main_skill(uxml), pobxml.main_skill(rxml)
    if not mu or not mr or mu[0] != mr[0]:
        skipped.append(f"主技能不同(你:{mu[1] if mu else '无'};参考:{mr[1] if mr else '无'}),不移植辅助宝石")
        return []
    us, rs = pobxml.main_supports(uxml), pobxml.main_supports(rxml)
    uids, rids = {g.get("skillId") for g in us}, {g.get("skillId") for g in rs}
    ins = [g for g in rs if g.get("skillId") not in uids]
    outs = [g for g in us if g.get("skillId") not in rids]
    if ins and not outs:
        skipped.append("你的辅助宝石都在参考组里,不做宝石移植(不新增宝石槽)")
    found = []
    for s in ins:
        best = None
        for u in outs:
            if not u.get("skillId"):
                failed.append({"label": f"宝石 {s.get('nameSpec')} 换 {u.get('nameSpec')}", "error": "缺 skillId"})
                continue
            label = f"宝石 {s.get('nameSpec')} 换 {u.get('nameSpec')}"
            f = None
            try:
                f = _tmp(pobxml.encode(pobxml.swap_support(uxml, u["skillId"], s)))
                run(["load", "--file", f], runner)
                doc = run(["summary"], runner)
            except SIM_ERRORS as e:
                failed.append({"label": label, "error": str(e)[:200]})
                continue
            finally:
                if f:
                    os.unlink(f)
            pairs = metric_pairs(baseline, summary_metrics(doc))
            if not pairs:
                failed.append({"label": label, "error": "模拟结果缺指标(summary 无 coreStats)"})
                continue
            rec = write_record(_record("skill", user_code, build_meta, ref["id"], doc,
                                       pairs, today,
                                       gem_in=s.get("nameSpec"), gem_out=u.get("nameSpec"), requirements=None,
                                       note=f"移植参考 {ref['id']} 的辅助宝石"), Path(out_dir), today)
            e = _entry(label, "skill", rec, baseline, None)
            if best is None or (_dps_gain(e["metrics"]), _worst_gain(e["metrics"])) > \
                    (_dps_gain(best["metrics"]), _worst_gain(best["metrics"])):
                best = e
        if best:
            found.append(best)
    return found


def run_transplant(ref: Dict, user_code: str, runner: Optional[Runner] = None, out_dir: Path = SIMS,
                   reports_dir: Path = REPORTS, today: Optional[str] = None, build_meta: Optional[Dict] = None,
                   bases: Optional[Dict] = None, game_version: Optional[str] = None) -> Dict:
    today = _today(today)
    uf = _tmp(user_code)
    entries: List[Dict] = []
    failed: List[Dict] = []
    skipped: List[str] = []
    try:
        base_doc = _load_and_check(uf, runner, game_version)        # 引擎版本不对:任何存档之前就停
        baseline = summary_metrics(base_doc)
        if not baseline:
            raise RuntimeError("你的 build 汇总里没有指标(coreStats 为空),停止")
        cmp_rec = run_compare(ref, user_code, runner, out_dir, today, build_meta)
        core = base_doc.get("coreStats") or {}
        attrs = {k: core.get(k) for k in ("Str", "Dex", "Int")}
        uxml, rxml = pobxml.decode(user_code), pobxml.decode(ref["pob_code"])
        level = pobxml.build_info(uxml)["level"]
        mine, theirs = pobxml.slot_items(uxml), pobxml.slot_items(rxml)
        for slot in SLOTS:
            text = theirs.get(slot)
            if not text or text == mine.get(slot):
                continue
            label = f"装备 {slot}"
            req = requirement_gap(text, bases or {}, level, attrs)
            try:
                rec = simulate_equip(Path(uf), slot, text, f"移植参考 {ref['id']}", runner, Path(out_dir), today,
                                     build_meta, extra={"ref": ref["id"], "requirements": req,
                                                                    "pob_config": POB_CONFIG})
            except SIM_ERRORS as e:
                if "NO-OP" in str(e):
                    skipped.append(f"装备 {slot}:效果与现有相同,跳过")
                else:
                    failed.append({"label": label, "error": str(e)[:200]})
                continue
            entries.append(_entry(label, "equip", rec, baseline, req))
        entries += _gem_entries(uxml, rxml, user_code, ref, baseline, runner, Path(out_dir), today, build_meta,
                                failed, skipped)
    finally:
        os.unlink(uf)
        try:
            run(["stop"], runner)
        except SIM_ERRORS:
            pass                                    # 停后台失败不影响结果;下次 load 会复用或重启
    tree = cmp_rec.get("treeDiff") or {}
    report = {"ref": ref["id"], "date": today, "ref_title": ref.get("title"), "ref_author": ref.get("author"),
              "ref_url": ref.get("url"), "ref_game_version": ref.get("game_version"), "game_version": game_version,
              "guide_outdated": outdated(ref.get("game_version"), game_version), "compare_sim": cmp_rec["id"],
              "baseline": {"CombinedDPS": baseline.get("CombinedDPS"), "TotalEHP": baseline.get("TotalEHP"),
                           "worst_hit": worst_hit(full_metrics({}, baseline), "before")},
              "sections": rank(entries), "failed": failed, "skipped": skipped,
              "tree": {"removed": len(tree.get("removedNodes") or []), "added": len(tree.get("addedNodes") or [])}}
    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    stem = reports_dir / f"{today}_{ref['id']}"
    stem.with_suffix(".json").write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                                         encoding="utf-8")
    stem.with_suffix(".md").write_text(render_md(report), encoding="utf-8")
    return report


def cli(cmd: str, ref_id: str, build_path: Path) -> int:
    from poe2radar.kb import load_game_version
    from poe2radar.refbuild import load_ref
    from poe2radar.sample import pick_trade_league

    try:
        build = json.loads(Path(build_path).read_text(encoding="utf-8"))
        code = build["pob_code"]
        meta = {"source": str(build_path), "fetched_at": build.get("fetched_at"), "character": build.get("character")}
        ref = load_ref(ref_id)
        precheck_league(build.get("league"),
                        pick_trade_league(json.loads(Path("data/ref/leagues.json").read_text(encoding="utf-8"))))
        gv = load_game_version()
        if not gv:
            raise PrecheckError("缺 data/ref/game_version.json(当前游戏版本),先补上再跑")
        if cmd == "compare":
            rec = run_compare(ref, code, build_meta=meta, game_version=gv)
            print(f"对比存档 {rec['id']}:" + ",".join(f"{k} {v['deltaPct']:+.1f}%" for k, v in rec["metrics"].items()))
            return 0
        bp = Path("data/ref/book/bases.json")
        bases = json.loads(bp.read_text(encoding="utf-8")) if bp.exists() else {}
        rep = run_transplant(ref, code, build_meta=meta, bases=bases, game_version=gv)
    except (PrecheckError, ValueError, OSError, KeyError, RuntimeError) as e:
        print(f"不能运行:{e}")
        return 1
    n = {s: len(v) for s, v in rep["sections"].items()}
    print(f"移植汇总 {REPORTS / (rep['date'] + '_' + rep['ref'])}.md:提升输出 {n['提升输出']} 项、"
          f"补短板 {n['补短板']} 项、无提升 {n['无提升']} 项、未能模拟 {len(rep['failed'])} 项")
    return 0
