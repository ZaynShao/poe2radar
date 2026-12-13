"""BD 参考与移植(RB-C4–C8):用户 build 对比参考 build,装备与主技能辅助宝石逐项移植模拟,
出“提升输出 / 补短板”汇总。只用本机 pob4agents 离线命令(经 simulate.run),不联网。
用法:python -m poe2radar.simulate compare --ref <编号>;python -m poe2radar.simulate transplant --ref <编号>
"""
import re
from typing import Dict, List, Optional

from poe2radar.gear import _parse_item
from poe2radar.kb import norm_version

HITS = (("PhysicalMaximumHitTaken", "物理"), ("FireMaximumHitTaken", "火"), ("ColdMaximumHitTaken", "冰"),
        ("LightningMaximumHitTaken", "电"), ("ChaosMaximumHitTaken", "混沌"))
RESISTS = (("FireResist", "火抗"), ("ColdResist", "冰抗"), ("LightningResist", "电抗"), ("ChaosResist", "混沌抗"))
RES_CAP = 75
WORST_DROP, ONE_HIT_DROP, EHP_DROP = 0.05, 0.10, 0.05     # RB-C7:经验值,用户新赛季 build 导入后校准
SECTIONS = ("提升输出", "补短板", "无提升")
ATTRS = (("strength", "Str", "力量"), ("dexterity", "Dex", "敏捷"), ("intelligence", "Int", "智力"))
EPS = 1e-9


class PrecheckError(Exception):
    pass


def precheck_league(build_league: Optional[str], current_league: str) -> None:
    if build_league != current_league:
        raise PrecheckError(f"你的 build 属于 {build_league or '未知联赛'},不是当前赛季 {current_league}:"
                            "先刷新 build(新赛季角色导入后再跑)")


def precheck_engine(patch: Optional[str], game_version: str) -> None:
    if norm_version(patch) != norm_version(game_version):
        raise PrecheckError(f"引擎数据还是 {patch},当前游戏版本 {game_version}:"
                            "等 PoB2 正式版含新版数据并更新引擎后再跑(见 hub「等条件满足再做」)")


def engine_patch(doc: Dict) -> Optional[str]:
    return (doc.get("versionStamp") or {}).get("gamePatch") or doc.get("gamePatch")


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
