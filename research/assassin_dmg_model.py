#!/usr/bin/env python3
"""双匕刺客各流派伤害对比模型（PoE2 1.0）。可重跑：python3 assassin_dmg_model.py

单位：全部伤害以 H 计。H = 一把匕首一次命中的平均物理伤害（已含天赋和装备的
“增加伤害”、暴击期望等对所有流派都一样的部分）。两把匕首一样，所以只比倍数。
例如单把面板 160 DPS、攻速 1.75 的匕首，H 约为 91 再乘上天赋增伤。

数据来源（读于 2026-12-12，poe2db 储存副本）：
  中毒      https://poe2db.tw/us/Poison  每秒混沌伤害 = 命中的物理+混沌伤害(减伤前) x 20%，默认 4 秒
  毒蛇打击  https://poe2db.tw/us/Viper_Strike
  夜刃      https://poe2db.tw/us/Blade_of_Night
  暗影突袭  https://poe2db.tw/us/Shadow_Assault
  虚空匕首  https://poe2db.tw/us/Ethereal_Knives
  毒蛇之咬  https://poe2db.tw/us/Vipers_Bite
  辅助宝石  poe2db 各辅助页（Deadly Poison I/II、Swift Affliction I/II、Escalating Poison、
            Brutality I/II、Rapid Attacks I/II、Heavy Swing、Crescendo II、Close Combat II、
            Deliberation、Retreat II）
  Darkness  https://poe2db.tw/us/Darkness  伏击每点 Darkness 伤害总增 2%，默认上限 30
  Shade     https://poe2db.tw/us/Shade     默认 6 秒、上限 3；伏击近战攻击时 Shade 回响该攻击（伤害总降 50%）
  Eclipse   https://poe2db.tw/us/Eclipse   开着时所有攻击视为从潜行中使用并消耗最大 Darkness

没核实、按假设处理的地方见 ASSUMPTIONS（同目录 assassin_dmg_model_假设.md 有中文说明）。
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field

# ---------------------------------------------------------------- 宝石逐级数值
# 键 = 宝石等级；值 = 攻击伤害 % / 100（poe2db 逐级表）
VS = {1: .60, 2: .66, 3: .73, 4: .79, 5: .86, 6: .93, 7: 1.00, 8: 1.06, 9: 1.12, 10: 1.19,
      11: 1.25, 12: 1.33, 13: 1.41, 14: 1.50, 15: 1.59, 16: 1.69, 17: 1.80, 18: 1.91, 19: 2.04, 20: 2.17}
VS_BURST = {1: .18, 2: .20, 3: .22, 4: .24, 5: .26, 6: .28, 7: .31, 8: .33, 9: .35, 10: .37,
            11: .39, 12: .42, 13: .45, 14: .48, 15: .51, 16: .55, 17: .59, 18: .63, 19: .68, 20: .73}
BON = {3: .67, 4: .73, 5: .78, 6: .84, 7: .90, 8: .96, 9: 1.00, 10: 1.05, 11: 1.11, 12: 1.16,
       13: 1.22, 14: 1.28, 15: 1.34, 16: 1.41, 17: 1.48, 18: 1.56, 19: 1.63, 20: 1.72}
BON_GRASP = {3: .30, 4: .33, 5: .36, 6: .39, 7: .42, 8: .45, 9: .48, 10: .51, 11: .55, 12: .58,
             13: .62, 14: .67, 15: .71, 16: .76, 17: .82, 18: .88, 19: .95, 20: 1.02}
SA_STRIKE = {5: .57, 6: .61, 7: .66, 8: .69, 9: .73, 10: .77, 11: .80, 12: .84, 13: .89, 14: .93,
             15: .98, 16: 1.03, 17: 1.08, 18: 1.13, 19: 1.19, 20: 1.25}
SA_DASH = {5: 1.28, 6: 1.38, 7: 1.47, 8: 1.56, 9: 1.64, 10: 1.72, 11: 1.81, 12: 1.90, 13: 1.99,
           14: 2.09, 15: 2.20, 16: 2.31, 17: 2.42, 18: 2.55, 19: 2.67, 20: 2.81}
EK = {1: .30, 2: .33, 3: .36, 4: .39, 5: .42, 6: .45, 7: .48, 8: .51, 9: .53, 10: .55,
      11: .57, 12: .60, 13: .62, 14: .64, 15: .67, 16: .69, 17: .72, 18: .74, 19: .77, 20: .79}
EK_PROJ = {lv: (10 if lv < 10 else 11 if lv < 18 else 12) for lv in range(1, 21)}
VB = {9: 1.82, 10: 1.91, 11: 2.01, 12: 2.11, 13: 2.22, 14: 2.33, 15: 2.44, 16: 2.57, 17: 2.69,
      18: 2.83, 19: 2.97, 20: 3.12}

# 技能固定数值
VS_AS, BON_AS, SA_AS, EK_AS, VB_AS = .85, .80, 1.10, .75, .70
VS_DUAL_LESS = .70          # 双持两把分别命中，各降 30%
VS_POISON_MORE = 2.20       # 中毒强度总增 120%
VS_DUAL_EXTRA_POISON = 1    # 双持时本技能可多上 1 层中毒
BURST_POISON_MORE = 3.00    # Virulent Burst 中毒强度总增 200%
BON_DUAL_AS_MORE = 1.30     # 普通夜刃：双持攻速总增 30%（交替出手）
BON_AMB_AS_MORE = 1.40      # 伏击夜刃：攻速总增 40%
BON_AMB_DUAL_LESS = .65     # 伏击夜刃：两把分别命中，各降 35%
VB_DUAL_LESS = .65
EK_DUAL_PROJ_MORE = 1.35
POISON_BASE = .20           # 每秒 = 命中物理+混沌 x 20%
POISON_DUR = 4.0
SHADE_DUR, SHADE_LIMIT = 6.0, 3
ECHO_LESS = .50
DARK_PER = .02
DARK_MAX = 30

# 辅助宝石（poe2db 数值；Rapid Attacks II 按 1.0 补丁 20%）
SUP = {
    "DP1": dict(hit_more=.75, poison_more=1.75),
    "DP2": dict(hit_more=.70, poison_more=2.00),
    "SwA1": dict(poison_more=1.30, dur_more=.80),
    "SwA2": dict(poison_more=1.30, dur_more=.90),
    "EscP": dict(extra_poison=1, dur_more=.80),
    "Brut1": dict(extra_phys=.25),
    "Brut2": dict(extra_phys=.30),
    "RA1": dict(inc_as=.15),
    "RA2": dict(inc_as=.20),
    "HS": dict(melee_phys_more=1.35, as_more=.90),
    "Cres2": dict(cres2=True),           # 终结击可连做两次；非终结击攻速 +25%（增加）
    "CC2": dict(hit_more=1.30),          # 假设贴身 1 米内
    "Delib": dict(hit_more=1.20),
    "Ret2": dict(proj_more=1.25),        # 假设 8 秒内有近战命中
}


@dataclass
class Setup:
    gem: int
    inc_as: float                      # 天赋+装备的攻速“增加”
    supports: dict[str, list[str]]     # 技能 -> 辅助列表
    hit_less_hits_poison: bool = False  # “命中伤害降低”是否也降中毒（未核实，默认否）
    shades_alive: int = 3              # 打 BOSS 时 Shade 能活几个（BOSS 范围伤害会打死 Shade）
    repeat_dash_is_echo: bool = False  # 其他 Shade 重复冲刺是否按回响降 50%（未核实，默认否）
    lethal_venom: bool = False
    ek_hits_per_target: float = 5      # 一把扇形飞刀里打中同一个大目标的把数（假设）
    darkness: int = DARK_MAX
    eclipse_shades_poison_route: int = 1


def mods(s: Setup, skill: str):
    m = dict(hit_more=1.0, poison_more=1.0, dur_more=1.0, extra_poison=0, extra_phys=0.0,
             inc_as=0.0, as_more=1.0, melee_phys_more=1.0, proj_more=1.0, cres2=False)
    for name in s.supports.get(skill, []):
        for k, v in SUP[name].items():
            if k in ("hit_more", "poison_more", "dur_more", "as_more", "melee_phys_more", "proj_more"):
                m[k] *= v
            elif k in ("extra_poison", "extra_phys", "inc_as"):
                m[k] += v
            else:
                m[k] = v
    return m


def aps(s: Setup, skill_as: float, m: dict, base=1.75, more=1.0, extra_inc=0.0):
    return base * skill_as * (1 + s.inc_as + m["inc_as"] + extra_inc) * m["as_more"] * more


# ---------------------------------------------------------------- 中毒逐帧模拟
@dataclass
class Poison:
    rate: float
    end: float
    dur: float
    necro: bool = False


@dataclass
class Target:
    limit: int
    lv: bool = False
    t: float = 0.0
    poisons: list = field(default_factory=list)
    dot: float = 0.0
    hit: float = 0.0

    def advance(self, until: float, dt: float = 0.005):
        while self.t < until - 1e-9:
            step = min(dt, until - self.t)
            reg = sorted((p for p in self.poisons if not p.necro), key=lambda p: -p.rate)
            active = reg[: self.limit] + [p for p in self.poisons if p.necro]
            speed = 1.3 if self.lv else 1.0
            self.dot += sum(p.rate for p in active) * speed * step
            self.t += step
            keep = []
            for p in self.poisons:
                if p.end > self.t:
                    keep.append(p)
                elif self.lv and not p.necro:
                    # Lethal Venom：普通中毒过期 50% 几率以 16 秒坏死中毒重上（按期望取一半强度）
                    keep.append(Poison(p.rate * .5, self.t + 16.0, 16.0, True))
            self.poisons = keep

    def add(self, rate: float, dur: float):
        if self.lv:
            dur /= 1.3
            if any(not p.necro for p in self.poisons):
                return  # Lethal Venom：已有普通中毒时不能再上普通中毒
        self.poisons.append(Poison(rate, self.t + dur, dur))
        reg = sorted((p for p in self.poisons if not p.necro), key=lambda p: -p.rate)
        drop = set(id(p) for p in reg[self.limit:])  # 超过上限：最弱的被挤掉（假设）
        self.poisons = [p for p in self.poisons if id(p) not in drop]

    def convert(self):
        for p in self.poisons:
            if not p.necro:
                p.necro = True
                p.end = self.t + p.dur  # 毒蛇之咬：转成坏死并刷新持续时间


def poison_route(s: Setup, use_vb: bool, eclipse=False, horizon=60.0, warm=10.0):
    mv = mods(s, "VS")
    dark = 1 + DARK_PER * s.darkness if eclipse else 1.0
    phys = (1 + mv["extra_phys"]) * mv["melee_phys_more"]
    per_hit = VS[s.gem] * VS_DUAL_LESS * phys * dark            # 一把匕首一次命中（不含命中降伤）
    hit_dmg = per_hit * mv["hit_more"]
    poison_hit = hit_dmg if s.hit_less_hits_poison else per_hit
    rate = POISON_BASE * poison_hit * VS_POISON_MORE * mv["poison_more"]
    dur = POISON_DUR * mv["dur_more"]
    limit = 1 + VS_DUAL_EXTRA_POISON + mv["extra_poison"]
    t_vs = 1 / aps(s, VS_AS, mv)
    echo = s.eclipse_shades_poison_route * ECHO_LESS if eclipse else 0.0
    burst = VS_BURST[s.gem] * phys * dark * mv["hit_more"] if eclipse else 0.0
    vb_hit = t_vb = 0.0
    if use_vb:
        mb = mods(s, "VB")
        vb_hit = 2 * VB[s.gem] * VB_DUAL_LESS * (1 + mb["extra_phys"]) * mb["melee_phys_more"] * mb["hit_more"] * dark
        t_vb = 1 / aps(s, VB_AS, mb)
    tg = Target(limit=limit, lv=s.lethal_venom)
    t = 0.0
    hits_since_vb = 0
    snap = None
    while t < horizon:
        if t >= warm and snap is None:
            tg.advance(t)
            snap = (tg.dot, tg.hit, t)
        tg.advance(t)
        regular = sum(1 for p in tg.poisons if not p.necro)
        need = 1 if s.lethal_venom else limit
        if use_vb and regular >= need and hits_since_vb >= 1:
            tg.convert()
            tg.hit += vb_hit * (1 + echo)
            hits_since_vb = 0
            t += t_vb
        else:
            for _ in range(2):  # 两把匕首各命中一次，各上一层毒
                tg.add(rate, dur)
            tg.hit += 2 * hit_dmg * (1 + echo) + burst
            hits_since_vb += 1
            t += t_vs
    tg.advance(horizon)
    span = horizon - snap[2]
    return dict(dot=(tg.dot - snap[0]) / span, hit=(tg.hit - snap[1]) / span,
                limit=limit, rate_per_poison=rate, dur=dur, t_vs=t_vs, t_vb=t_vb)


# ---------------------------------------------------------------- 命中型流派（直接算）
def bon_route(s: Setup, eclipse=False, shades=None):
    m = mods(s, "BoN")
    phys = (1 + m["extra_phys"]) * m["melee_phys_more"] * m["hit_more"]
    if not eclipse:
        rate = aps(s, BON_AS, m, more=BON_DUAL_AS_MORE)
        return dict(hit=rate * BON[s.gem] * phys, uses=rate)
    dark = 1 + DARK_PER * s.darkness
    rate = aps(s, BON_AS, m, more=BON_AMB_AS_MORE)
    sh = s.shades_alive if shades is None else shades
    per = 2 * BON[s.gem] * BON_AMB_DUAL_LESS * phys * dark * (1 + sh * ECHO_LESS)
    return dict(hit=rate * per, uses=rate)


def sa_route(s: Setup, eclipse=False):
    m = mods(s, "SA")
    phys = (1 + m["extra_phys"]) * m["melee_phys_more"] * m["hit_more"]
    sh = max(1, min(SHADE_LIMIT, s.shades_alive))
    other = sh - 1
    dash_mult = 1 + other * (ECHO_LESS if s.repeat_dash_is_echo else 1.0)
    dash = 2 * SA_DASH[s.gem] * phys * dash_mult            # 新 Shade 冲刺 + 其他 Shade 重复，两把分别命中
    t_final = 1 / aps(s, SA_AS, m)
    if eclipse:
        dark = 1 + DARK_PER * s.darkness
        per = (2 * SA_STRIKE[s.gem] * phys + dash) * dark   # 每次都是终结击；只把 Darkness 算到整次（假设）
        return dict(hit=per / t_final, combo_time=t_final)
    t_nf = 1 / aps(s, SA_AS, m, extra_inc=.25 if m["cres2"] else 0.0)
    finals = 2 if m["cres2"] else 1
    strikes = (2 + 1) * SA_STRIKE[s.gem] * phys + finals * (2 * SA_STRIKE[s.gem] * phys + dash)
    combo = 2 * t_nf + finals * t_final
    return dict(hit=strikes / combo, combo_time=combo)


def ek_route(s: Setup):
    m = mods(s, "EK")
    phys = (1 + m["extra_phys"]) * m["hit_more"] * m["proj_more"]
    rate = aps(s, EK_AS, m)
    knives = min(s.ek_hits_per_target, EK_PROJ[s.gem] * EK_DUAL_PROJ_MORE)
    return dict(hit=rate * knives * EK[s.gem] * phys, knives_total=EK_PROJ[s.gem] * EK_DUAL_PROJ_MORE)


# ---------------------------------------------------------------- 清图（很粗）
PACK_TARGETS = dict(VS=1, VS_burst=3, BoN=3, BoN_grasp=3, SA_strike=2, SA_dash=3, EK=6, VB_serpent=4)


def clear_scores(s: Setup):
    """一群 8 只普通怪时每秒打到所有怪身上的命中伤害之和（H/秒），目标数是按范围猜的。
    不算移动、走位、怪的血量和密度，所以只能看量级，不能当清图快慢的结论。"""
    out = {}
    mv = mods(s, "VS")
    phys_v = (1 + mv["extra_phys"]) * mv["melee_phys_more"] * mv["hit_more"]
    r_vs = aps(s, VS_AS, mv)
    # 一半出手是冲刺触发 Virulent Burst（假设）；毒的伤害要几秒才打完，清图时不算
    out["毒蛇打击（只算命中）"] = r_vs * (2 * VS[s.gem] * VS_DUAL_LESS * phys_v * PACK_TARGETS["VS"]
                                   + .5 * VS_BURST[s.gem] * phys_v * PACK_TARGETS["VS_burst"])
    mb = mods(s, "BoN")
    phys_b = (1 + mb["extra_phys"]) * mb["melee_phys_more"] * mb["hit_more"]
    r_b = aps(s, BON_AS, mb, more=BON_DUAL_AS_MORE)
    # 每次出手按杀 1 只、爆炸打 3 只算（假设）
    out["夜刃"] = r_b * (BON[s.gem] * phys_b * PACK_TARGETS["BoN"] + BON_GRASP[s.gem] * phys_b * PACK_TARGETS["BoN_grasp"])
    sa = sa_route(s)
    ms = mods(s, "SA")
    phys_s = (1 + ms["extra_phys"]) * ms["melee_phys_more"] * ms["hit_more"]
    finals = 2 if ms["cres2"] else 1
    strikes = (3 + 2 * finals) * SA_STRIKE[s.gem] * phys_s * PACK_TARGETS["SA_strike"]
    dashes = finals * 2 * SA_DASH[s.gem] * phys_s * min(SHADE_LIMIT, s.shades_alive) * PACK_TARGETS["SA_dash"]
    out["暗影突袭"] = (strikes + dashes) / sa["combo_time"]
    me = mods(s, "EK")
    r_e = aps(s, EK_AS, me)
    out["虚空匕首"] = r_e * EK[s.gem] * (1 + me["extra_phys"]) * me["hit_more"] * me["proj_more"] * min(
        EK_PROJ[s.gem] * EK_DUAL_PROJ_MORE, PACK_TARGETS["EK"] * 1.5)
    return out


# ---------------------------------------------------------------- 两个阶段
STAGES = {
    "开荒（约 26–30 级，宝石 8 级，每个技能 2 个辅助，无毒蛇之咬和 Eclipse，装备攻速 +0%）": Setup(
        gem=8, inc_as=0.0,
        supports={"VS": ["DP1", "SwA1"], "BoN": ["Brut1", "RA1"], "SA": ["Brut1", "RA1"],
                  "EK": ["Brut1", "Ret2"]}),
    "进图（约 66 级，宝石 16 级，每个技能 4 个辅助，装备天赋攻速 +30%）": Setup(
        gem=16, inc_as=0.30,
        supports={"VS": ["DP2", "SwA2", "EscP", "Brut2"],
                  "VB": ["RA2", "Brut2", "CC2", "HS"],
                  "BoN": ["Brut2", "RA2", "HS", "CC2"],
                  "SA": ["Cres2", "RA2", "Brut2", "HS"],
                  "EK": ["Brut2", "Ret2", "Delib"]}),
}


def run(stage_name: str, s: Setup, out: dict):
    late = s.gem >= 9
    res = {}
    p = poison_route(s, use_vb=False)
    res["毒蛇打击（只用它）"] = p
    if late:
        res["毒蛇打击+毒蛇之咬轮换"] = poison_route(s, use_vb=True)
        s_lv = Setup(**{**s.__dict__, "lethal_venom": True})
        res["毒蛇打击+毒蛇之咬（点 Lethal Venom）"] = poison_route(s_lv, use_vb=True)
        res["毒蛇打击只用它（点 Lethal Venom）"] = poison_route(s_lv, use_vb=False)
    res["夜刃普通攻击"] = bon_route(s)
    res["暗影突袭（Shade 活 3 个）"] = sa_route(Setup(**{**s.__dict__, "shades_alive": 3}))
    res["暗影突袭（Shade 活 3 个，重复冲刺按回响降半）"] = sa_route(
        Setup(**{**s.__dict__, "shades_alive": 3, "repeat_dash_is_echo": True}))
    res["暗影突袭（Shade 只活新的 1 个）"] = sa_route(Setup(**{**s.__dict__, "shades_alive": 1}))
    res["虚空匕首（大目标中 5 把）"] = ek_route(s)
    if late:
        res["[Eclipse 开着] 毒蛇打击+毒蛇之咬（1 个 Shade）"] = poison_route(s, use_vb=True, eclipse=True)
        res["[Eclipse 开着] 夜刃伏击（3 个 Shade 回响）"] = bon_route(s, eclipse=True, shades=3)
        res["[Eclipse 开着] 暗影突袭（3 个 Shade）"] = sa_route(Setup(**{**s.__dict__, "shades_alive": 3}), eclipse=True)
        res["[Eclipse 开着] 暗影突袭（只活 1 个 Shade）"] = sa_route(Setup(**{**s.__dict__, "shades_alive": 1}), eclipse=True)
    sens = {}
    if late:
        s2 = Setup(**{**s.__dict__, "hit_less_hits_poison": True})
        sens["若 Deadly Poison 的命中降伤也降中毒：毒蛇+毒蛇之咬"] = poison_route(s2, use_vb=True)
    rows = []
    for k, v in res.items():
        dot = v.get("dot", 0.0)
        rows.append((k, v["hit"], dot, v["hit"] + dot))
    for k, v in sens.items():
        rows.append((k, v["hit"], v["dot"], v["hit"] + v["dot"]))
    out[stage_name] = dict(rows=rows, clear=clear_scores(s),
                           poison_detail={k: {kk: round(vv, 3) for kk, vv in v.items()}
                                          for k, v in res.items() if "dot" in v})
    return rows


def best_supports(s: Setup, skill: str, pool: list[str], k: int = 4):
    """在已知数值的辅助里挑 k 个，找单体最高的组合（毒路线连同毒蛇之咬轮换一起算）。"""
    from itertools import combinations
    best = None
    for combo in combinations(pool, k):
        sup = dict(s.supports)
        sup[skill] = list(combo)
        t = Setup(**{**s.__dict__, "supports": sup})
        if skill == "VS":
            r = poison_route(t, use_vb=t.gem >= 9)
            tot = r["hit"] + r["dot"]
        else:
            r = sa_route(t)
            tot = r["hit"]
        if best is None or tot > best[0]:
            best = (tot, combo, r)
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="把结果另存成 JSON")
    a = ap.parse_args()
    out = {}
    for name, s in STAGES.items():
        rows = run(name, s, out)
        print(f"\n== {name}")
        print("单体（H/秒，只比倍数；不算 Reaper's Touch 等各流派一样的加成）")
        best = max(r[3] for r in rows if not r[0].startswith("[Eclipse") and not r[0].startswith("若"))
        for k, hit, dot, tot in rows:
            print(f"  {k:<44s} 命中 {hit:6.2f}  中毒 {dot:6.2f}  合计 {tot:6.2f}  ({tot / best:4.0%} of 非 Eclipse 最高)")
        print("清图（8 只普通怪一群，每秒打到所有怪的命中伤害合计，目标数是猜的）")
        for k, v in out[name]["clear"].items():
            print(f"  {k:<20s} {v:6.2f}")
        if s.gem >= 9:
            bv = best_supports(s, "VS", ["DP2", "SwA2", "EscP", "Brut2", "HS", "CC2", "RA2"])
            bs = best_supports(s, "SA", ["Cres2", "RA2", "Brut2", "HS", "CC2", "Delib"])
            print(f"  [挑辅助] 毒蛇打击+毒蛇之咬最好的 4 个辅助 {bv[1]}：合计 {bv[0]:.2f}"
                  f"（命中占 {bv[2]['hit'] / bv[0]:.0%}）")
            print(f"  [挑辅助] 暗影突袭（3 个 Shade）最好的 4 个辅助 {bs[1]}：合计 {bs[0]:.2f}")
            out[name]["best"] = dict(VS=[bv[0], bv[1], bv[2]["hit"] / bv[0]], SA=[bs[0], bs[1]])
        for k, d in out[name]["poison_detail"].items():
            print(f"  [细节] {k}: 层数上限 {d['limit']}，每层每秒 {d['rate_per_poison']} H，持续 {d['dur']} 秒")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
