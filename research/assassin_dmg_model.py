#!/usr/bin/env python3
"""双匕刺客各流派伤害对比模型（PoE2 1.0）。可重跑：python3 assassin_dmg_model.py

2026-12-13 起，天赋点规划是输入：Plan（主天赋点 + 两套武器组天赋点 + 装备给的 Shade 上限）
决定 Shade 上限和持续时间、各技能吃到的“伤害提高”、攻速、中毒强度和层数。
同日补：默认输出末尾多一段“武器组分开点值多少”（小波视频里武器组 I 只放暗影突袭、其他技能放武器组 II），
并加了“从潜行出手的一下夜刃伏击”这个量，用来看武器组 II 的伏击点；再多一段“按小波视频里的宝石算暗影突袭”
（渐入佳境 I / Crescendo I：终结击连做两次，没有 II 的攻速那条）。前面三个阶段的表没变。
  python3 assassin_dmg_model.py                 三个阶段 × 几套天赋规划的对比（默认）
  python3 assassin_dmg_model.py --legacy        2026-12-12 的两张表（不带天赋规划，结果应和当时一样）
  python3 assassin_dmg_model.py --plan 文件.json  评估你自己的规划（格式见 --help）
  python3 assassin_dmg_model.py --json 文件名     把结果另存成 JSON

单位：全部伤害以 H 计。H = 一把匕首一次命中的平均物理伤害，**不含天赋树的伤害提高**
（武器面板、宝石等级以外的部分由 Plan 给）。两把匕首一样，所以只比倍数。
不带 Plan 时等于 2026-12-12 的口径（当时把各流派都吃的增伤并进了 H）。

数据来源（poe2db 储存副本读于 2026-12-12；天赋树读于 2026-12-13）：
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
  天赋树    data/shadow_passive_tree_1_0.json，取自 Path of Building PoE2 的 1.0 树数据
            （PathOfBuildingCommunity/PathOfBuilding-PoE2，src/TreeData/1_0/tree.lua，commit 868135a）
  小波的规划 ksc小波《暗影/刺客匕首开荒教程》里的三张天赋图（https://www.bilibili.com/opus/1280254039317020672），
            我把截图按连线颜色对到树数据上得到节点；是我对的，不是作者给的节点表
  小波的视频 BV1NNyNznEXF（https://www.bilibili.com/video/BV1NNyNznEXF/），逐字稿在
            docs/knowledge/2026-12-13-ksc小波-刺客匕首.md；武器组怎么分见 04:55–05:33

没核实、按假设处理的地方见同目录 assassin_dmg_model_假设.md。
"""
from __future__ import annotations

import argparse
import json
import math
import re
from collections import defaultdict, deque
from dataclasses import dataclass, field, replace
from pathlib import Path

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
    "Cres1": dict(cres1=True),           # 终结击可连做两次（小波视频 00:51 的提示框；没有攻速那条）
    "Cres2": dict(cres2=True),           # 终结击可连做两次；非终结击攻速 +25%（增加）
    "CC2": dict(hit_more=1.30),          # 假设贴身 1 米内
    "Delib": dict(hit_more=1.20),
    "Ret2": dict(proj_more=1.25),        # 假设 8 秒内有近战命中
}


# ---------------------------------------------------------------- 天赋树和天赋规划
TREE_FILE = Path(__file__).resolve().parent / "data" / "shadow_passive_tree_1_0.json"
_TREE = None


def tree():
    global _TREE
    if _TREE is None:
        d = json.loads(TREE_FILE.read_text(encoding="utf-8"))
        _TREE = dict(start=d["_meta"]["start"], nodes=d["nodes"])
    return _TREE


# 词条 -> 模型里的量。条件一栏对应 Setup.cond 里的生效比例（0–1）。没列在这里的词条模型不算。
_N = r"(\d+(?:\.\d+)?)"
STAT_RULES = [
    (_N + r"% increased Attack Damage", "inc_hit", None),
    (_N + r"% increased Damage", "inc_hit", None),
    (_N + r"% increased Physical Damage", "inc_hit", None),
    (_N + r"% increased Attack Physical Damage", "inc_hit", None),
    (_N + r"% increased Damage with Daggers", "inc_hit", None),
    (_N + r"% increased Attack Damage while Dual Wielding", "inc_hit", None),
    (_N + r"% increased Damage with One Handed(?: Melee)? Weapons", "inc_hit", None),
    (_N + r"% increased Melee Damage", "inc_melee", None),
    (_N + r"% increased Damage with Ambushing Skills", "inc_ambush", None),
    (_N + r"% increased Damage with Hits against Blinded Enemies", "inc_hit", "blinded"),
    (_N + r"% increased Attack Damage while on Full Life", "inc_hit", "full_life"),
    (_N + r"% increased Damage with Hits against Rare and Unique Enemies", "inc_hit", "boss"),
    (_N + r"% increased Attack Damage against Rare or Unique Enemies", "inc_hit", "boss"),
    (_N + r"% increased Damage if you've inflicted a Damaging Ailment in the past \d+ seconds", "inc_hit", "ailment"),
    (_N + r"% increased Damage if your Hits have Extracted Impale in the past \d+ seconds", "inc_hit", "extract"),
    (_N + r"% increased Damage with Hits against Enemies affected by Ailments", "inc_hit", "ailment"),
    (_N + r"% increased Damage against High Alert Enemies", "inc_hit", "high_alert"),
    (_N + r"% increased damage with Shades", "inc_shade", None),
    (_N + r"% increased Attack Speed", "inc_as", None),
    (_N + r"% increased Skill Speed", "inc_as", None),
    (_N + r"% increased Melee Attack Speed", "inc_as", None),
    (_N + r"% increased Attack Speed with Daggers", "inc_as", None),
    (_N + r"% increased Attack Speed while Dual Wielding", "inc_as", None),
    (_N + r"% increased Attack Speed with One Handed Melee Weapons", "inc_as", None),
    (_N + r"% increased Attack Speed if you've been Hit Recently", "inc_as", "hit_recently"),
    (r"\+" + _N + r" to Shade Limit", "shade_limit", None),
    (_N + r"% increased Shade duration", "shade_dur", None),
    (_N + r"% increased Skill Effect Duration", "shade_dur", None),
    (r"\+" + _N + r" to Maximum Darkness", "dark_max", None),
    (_N + r"% increased Magnitude of Poison you inflict", "poison_mag", None),
    (_N + r"% increased Magnitude of Ailments you inflict", "poison_mag", None),
    (_N + r"% increased Magnitude of Damaging Ailments you inflict", "poison_mag", None),
    (_N + r"% reduced Magnitude of Poison you inflict", "poison_mag_neg", None),
    (r"Targets can be affected by \+" + _N + r" of your Poisons at the same time", "poison_stacks", None),
    (_N + r"% increased Poison Duration", "poison_dur", None),
    (_N + r"% increased Duration of Damaging Ailments on Enemies", "poison_dur", None),
    (_N + r"% reduced Poison Duration", "poison_dur_neg", None),
    (r"Poisons you inflict deal Damage " + _N + r"% faster", "poison_faster", None),
    (r"Damaging Ailments deal damage " + _N + r"% faster", "poison_faster", None),
    (r"Gain " + _N + r"% of Physical Damage as extra Chaos Damage", "extra", None),
    (r"Gain " + _N + r"% of Damage as Extra (?:Chaos|Physical) Damage", "extra", None),
    (r"Attacks Gain " + _N + r"% of Damage as extra Chaos Damage", "extra", None),
]
_RULES = [(re.compile(rx), key, cond) for rx, key, cond in STAT_RULES]
_PCT = {"shade_limit", "dark_max", "poison_stacks"}      # 这几个是个数，不是百分比
_NODE_MODS: dict[str, list] = {}


def node_mods(nid: str):
    """一个节点的词条 -> [(键, 数值, 条件)]；认不出的词条不算。"""
    if nid not in _NODE_MODS:
        out = []
        for st in tree()["nodes"][nid]["s"]:
            for rx, key, cond in _RULES:
                m = rx.fullmatch(st)
                if m:
                    v = float(m.group(1))
                    if key.endswith("_neg"):
                        key, v = key[:-4], -v
                    out.append((key, v if key in _PCT else v / 100.0, cond))
                    break
        _NODE_MODS[nid] = out
    return _NODE_MODS[nid]


WS1_SKILLS = {"SA", "VS", "VB"}     # 武器组 1 挂单体技能
WS2_SKILLS = {"BoN", "EK"}          # 武器组 2 挂伏击 / 清图技能


@dataclass
class Plan:
    """天赋点规划。main = 主天赋点；ws1 / ws2 = 两套武器组天赋点（只在用那一组武器的技能时生效）；
    gear_shade_limit = 装备给的 Shade 上限（匕首后缀“+1 to Shade Limit”，两把就是 2）。"""
    name: str = "不点天赋"
    main: list = field(default_factory=list)
    ws1: list = field(default_factory=list)
    ws2: list = field(default_factory=list)
    gear_shade_limit: int = 0
    source: str = ""

    def nodes_for(self, skill: str):
        return self.main + (self.ws1 if skill in WS1_SKILLS else self.ws2 if skill in WS2_SKILLS else [])

    def problems(self):
        """规划能不能真的点出来：节点在数据里、主天赋从起点连通、武器组天赋接在主天赋上、前置已点。"""
        T = tree()
        nodes, start = T["nodes"], T["start"]
        errs = [f"节点 {n} 不在树数据里" for n in self.main + self.ws1 + self.ws2 if n not in nodes]
        if errs:
            return errs
        for label, extra in (("主天赋", []), ("武器组 1", self.ws1), ("武器组 2", self.ws2)):
            have = set(self.main) | set(extra) | {start}
            seen, todo = {start}, [start]
            while todo:
                for v in nodes[todo.pop()]["a"]:
                    if v in have and v not in seen:
                        seen.add(v)
                        todo.append(v)
            errs += [f"{label}：{nodes[n]['n']}[{n}] 没接到已点的天赋上" for n in have - seen]
            errs += [f"{label}：{nodes[n]['n']}[{n}] 要先点 {'/'.join(nodes[u]['n'] for u in nodes[n]['u'])}"
                     for n in have if "u" in nodes[n] and not all(u in have for u in nodes[n]["u"])]
        return errs

    def totals(self, skill: str, cond: dict):
        out = defaultdict(float)
        for nid in self.nodes_for(skill):
            for key, v, c in node_mods(nid):
                out[key] += v * (1.0 if c is None else cond.get(c, 0.0))
        return out

    def describe(self):
        nodes = tree()["nodes"]
        big = [nodes[n]["n"] for n in self.main if nodes[n]["k"] in "NK"]
        return dict(name=self.name, source=self.source, main_points=len(self.main), ws1_points=len(self.ws1),
                    ws2_points=len(self.ws2), gear_shade_limit=self.gear_shade_limit, notables=big,
                    ws1_notables=[nodes[n]["n"] for n in self.ws1 if nodes[n]["k"] in "NK"],
                    ws2_notables=[nodes[n]["n"] for n in self.ws2 if nodes[n]["k"] in "NK"],
                    main=self.main, ws1=self.ws1, ws2=self.ws2)


def min_points(target: str, have=()):
    """从起点（或已点的节点）到某个节点最少要几点，返回 (点数, 路径)。"""
    T = tree()
    nodes = T["nodes"]
    src = set(have) | {T["start"]}
    prev, dq = {s: None for s in src}, deque(sorted(src))
    while dq:
        u = dq.popleft()
        if u == target:
            break
        for v in nodes[u]["a"]:
            if v not in prev and nodes[v]["k"] != "S":
                prev[v] = u
                dq.append(v)
    if target not in prev:
        return None, []
    path, u = [], target
    while u is not None and u not in src:
        path.append(u)
        u = prev[u]
    return len(path), path[::-1]


# ksc小波开荒文档三张天赋图里点亮的节点（我按截图连线颜色对到树数据上，2026-12-13）
_KSC_ACT1 = ["10364", "42857", "7576", "33866", "49220", "36778", "36479", "12925", "61196", "56045",
             "38676", "27910", "64056", "36931", "14725", "34233"]
_KSC_ACT2 = _KSC_ACT1 + ["11604", "17088", "42750", "56453", "37691", "9050", "24958", "41877", "33463",
                         "46442", "53065", "7207", "19206"]
_KSC_ACT3 = _KSC_ACT2 + ["16387", "51741", "57821", "31765", "31840", "34814", "63084", "5207",
                         "60184", "50587", "162", "47569"]
_KSC_WS1 = ["11871", "53471", "11836", "32721", "25971", "50635", "31286", "1599", "35173", "39881"]
_KSC_WS2 = ["24647", "30634", "63064", "27955", "51477", "44914", "5163", "26726", "48103", "2802"]
_KSC_SRC = "ksc小波开荒文档的天赋图（截图由我对到树数据）"
KSC_PLANS = {
    "act1": Plan("小波 第一章图（16 点）", _KSC_ACT1, source=_KSC_SRC),
    "act2": Plan("小波 第二章图（29 点）", _KSC_ACT2, source=_KSC_SRC),
    "act3": Plan("小波 第三章图（41 点 + 武器组 10/10）", _KSC_ACT3, _KSC_WS1, _KSC_WS2, source=_KSC_SRC),
}

COND_DEFAULT = dict(
    blinded=0.7,       # Shroud 会致盲附近目标（传奇怪 8 米内），按 70% 时间算（假设）
    full_life=0.5,     # “满血时”类词条按一半时间算（假设）
    hit_recently=0.5,  # “近期被击中”按一半时间算（假设）
    boss=1.0,          # 单体对比默认打稀有 / 传奇怪
    high_alert=0.0,    # High Alert 的触发条件没查到，不算
    ailment=0.0,       # “近期施加过伤害型异常”：毒路线算 1，其他路线 0
    extract=0.0,       # “近期抽取过穿刺”：循环里带虚空匕首时算 1
)


@dataclass
class Setup:
    gem: int
    inc_as: float                      # 装备的攻速“增加”（--legacy 两张表里也含天赋）
    supports: dict                     # 技能 -> 辅助列表
    hit_less_hits_poison: bool = False  # “命中伤害降低”是否也降中毒（未核实，默认否）
    shades_alive: int | None = None    # 给数字 = 固定按这么多个 Shade 算（--legacy 的口径）；None = 按上限、持续时间和出手节奏推
    repeat_dash_is_echo: bool = False  # 其他 Shade 重复冲刺是否按回响降 50%（未核实，默认否）
    lethal_venom: bool = False
    ek_hits_per_target: float = 5      # 一把扇形飞刀里打中同一个大目标的把数（假设）
    darkness: int = DARK_MAX
    eclipse_shades_poison_route: int = 1
    plan: Plan | None = None
    cond: dict = field(default_factory=lambda: dict(COND_DEFAULT))
    attack_uptime: float = 1.0         # 能站着输出的时间比例；1 = 打木桩
    cycle_on: float = 3.0              # 每段连续输出几秒（之后按 attack_uptime 空出躲技能的时间）
    shade_survive_s: float | None = None  # Shade 被 BOSS 打死前能活几秒；None = 活满持续时间
    ignore: tuple = ()                 # 拆开看用：把天赋规划里这几类加成当作没有（如 ("shade_limit",)）


def with_(s: Setup, **kw) -> Setup:
    return replace(s, **kw)


def plan_mods(s: Setup, skill: str, **cond_over):
    if s.plan is None:
        return defaultdict(float)
    pm = s.plan.totals(skill, {**s.cond, **cond_over} if cond_over else s.cond)
    for k in s.ignore:
        pm[k] = 0.0
    return pm


def hit_inc(pm, melee=True, ambush=False):
    return 1 + pm["inc_hit"] + (pm["inc_melee"] if melee else 0.0) + (pm["inc_ambush"] if ambush else 0.0)


def shade_limit(s: Setup, pm) -> int:
    return SHADE_LIMIT + int(round(pm["shade_limit"])) + (s.plan.gear_shade_limit if s.plan else 0)


def mods(s: Setup, skill: str):
    m = dict(hit_more=1.0, poison_more=1.0, dur_more=1.0, extra_poison=0, extra_phys=0.0,
             inc_as=0.0, as_more=1.0, melee_phys_more=1.0, proj_more=1.0, cres1=False, cres2=False)
    for name in s.supports.get(skill, []):
        for k, v in SUP[name].items():
            if k in ("hit_more", "poison_more", "dur_more", "as_more", "melee_phys_more", "proj_more"):
                m[k] *= v
            elif k in ("extra_poison", "extra_phys", "inc_as"):
                m[k] += v
            else:
                m[k] = v
    return m


def aps(s: Setup, skill_as: float, m: dict, base=1.75, more=1.0, extra_inc=0.0, pm=None):
    plan_as = pm["inc_as"] if pm else 0.0
    return base * skill_as * (1 + s.inc_as + m["inc_as"] + plan_as + extra_inc) * m["as_more"] * more


# ---------------------------------------------------------------- 中毒模拟（按事件推进）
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

    def advance(self, until: float):
        while self.t < until - 1e-12:
            nxt = min([p.end for p in self.poisons if p.end > self.t] + [until])
            reg = sorted((p.rate for p in self.poisons if not p.necro), reverse=True)[: self.limit]
            rate = sum(reg) + sum(p.rate for p in self.poisons if p.necro)
            self.dot += rate * (1.3 if self.lv else 1.0) * (nxt - self.t)
            self.t = nxt
            keep = []
            for p in self.poisons:
                if p.end > self.t + 1e-12:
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


def _off_time(s: Setup) -> float:
    u = min(1.0, max(0.05, s.attack_uptime))
    return s.cycle_on * (1 - u) / u


def poison_route(s: Setup, use_vb: bool, eclipse=False, horizon=60.0, warm=10.0):
    mv = mods(s, "VS")
    pm = plan_mods(s, "VS", ailment=1.0)
    dark = 1 + DARK_PER * (s.darkness + pm["dark_max"]) if eclipse else 1.0
    phys = (1 + mv["extra_phys"] + pm["extra"]) * mv["melee_phys_more"] * hit_inc(pm, ambush=eclipse)
    per_hit = VS[s.gem] * VS_DUAL_LESS * phys * dark            # 一把匕首一次命中（不含命中降伤）
    hit_dmg = per_hit * mv["hit_more"]
    poison_hit = hit_dmg if s.hit_less_hits_poison else per_hit
    faster = 1 + pm["poison_faster"]
    rate = POISON_BASE * poison_hit * VS_POISON_MORE * mv["poison_more"] * (1 + pm["poison_mag"]) * faster
    dur = POISON_DUR * mv["dur_more"] * (1 + pm["poison_dur"]) / faster
    limit = 1 + VS_DUAL_EXTRA_POISON + mv["extra_poison"] + int(round(pm["poison_stacks"]))
    t_vs = 1 / aps(s, VS_AS, mv, pm=pm)
    echo = s.eclipse_shades_poison_route * ECHO_LESS if eclipse else 0.0
    burst = VS_BURST[s.gem] * phys * dark * mv["hit_more"] if eclipse else 0.0
    vb_hit = t_vb = 0.0
    if use_vb:
        mb = mods(s, "VB")
        vb_hit = (2 * VB[s.gem] * VB_DUAL_LESS * (1 + mb["extra_phys"] + pm["extra"]) * mb["melee_phys_more"]
                  * mb["hit_more"] * dark * hit_inc(pm, ambush=eclipse))
        t_vb = 1 / aps(s, VB_AS, mb, pm=pm)
    tg = Target(limit=limit, lv=s.lethal_venom)
    t = 0.0
    hits_since_vb = 0
    snap = None
    off = _off_time(s)
    on_until = s.cycle_on if off > 0 else math.inf
    while t < horizon:
        if t >= warm and snap is None:
            tg.advance(t)
            snap = (tg.dot, tg.hit, t)
        if t >= on_until:                      # 躲技能：这段时间不出手，毒照常跳
            t += off
            on_until = t + s.cycle_on
            continue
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
    tg.advance(max(t, horizon))
    span = tg.t - snap[2]
    return dict(dot=(tg.dot - snap[0]) / span, hit=(tg.hit - snap[1]) / span,
                limit=limit, rate_per_poison=rate, dur=dur, t_vs=t_vs, t_vb=t_vb)


# ---------------------------------------------------------------- 命中型流派
def bon_route(s: Setup, eclipse=False, shades=None):
    m = mods(s, "BoN")
    pm = plan_mods(s, "BoN")
    phys = (1 + m["extra_phys"] + pm["extra"]) * m["melee_phys_more"] * m["hit_more"] * hit_inc(pm, ambush=eclipse)
    up = min(1.0, s.attack_uptime)
    if not eclipse:
        rate = aps(s, BON_AS, m, more=BON_DUAL_AS_MORE, pm=pm)
        return dict(hit=rate * BON[s.gem] * phys * up, uses=rate)
    dark = 1 + DARK_PER * (s.darkness + pm["dark_max"])
    rate = aps(s, BON_AS, m, more=BON_AMB_AS_MORE, pm=pm)
    sh = shades if shades is not None else s.shades_alive if s.shades_alive is not None else shade_limit(s, pm)
    per = 2 * BON[s.gem] * BON_AMB_DUAL_LESS * phys * dark * (1 + sh * ECHO_LESS)
    return dict(hit=rate * per, uses=rate, shades=sh)


def bon_ambush_once(s: Setup, shades=1):
    """从潜行出手的一下夜刃伏击（Eclipse 以外；清图时 Shroud 进潜行后接的那一下），单位 H / 次，打在一个目标上。
    Darkness 按满算（伏击花光 Darkness，每点总增 2%）；Shroud 进潜行时自己造 1 个 Shade，所以默认 1 个 Shade 回响。
    不算 Grasp of Darkness 的爆炸、打到几只怪、潜行有没有被识破。"""
    m = mods(s, "BoN")
    pm = plan_mods(s, "BoN")
    phys = (1 + m["extra_phys"] + pm["extra"]) * m["melee_phys_more"] * m["hit_more"] * hit_inc(pm, ambush=True)
    dark = 1 + DARK_PER * (s.darkness + pm["dark_max"])
    return 2 * BON[s.gem] * BON_AMB_DUAL_LESS * phys * dark * (1 + shades * ECHO_LESS)


def sa_route(s: Setup, eclipse=False, horizon=70.0, warm=10.0):
    """暗影突袭单体。终结击生成 1 个 Shade 冲刺，场上其他 Shade 传送过来重复冲刺。
    Shade 数由上限、持续时间、出手节奏和（可选）被打死的时间一起决定。"""
    m = mods(s, "SA")
    pm = plan_mods(s, "SA")
    base = (1 + m["extra_phys"] + pm["extra"]) * m["melee_phys_more"] * m["hit_more"]
    limit = shade_limit(s, pm)
    dur = SHADE_DUR * (1 + pm["shade_dur"])
    k = ECHO_LESS if s.repeat_dash_is_echo else 1.0
    inc_p = hit_inc(pm, ambush=eclipse)
    strike = SA_STRIKE[s.gem] * base * inc_p
    dash1 = 2 * SA_DASH[s.gem] * base * (inc_p + pm["inc_shade"])   # 一个 Shade 冲一次，两把分别命中
    t_final = 1 / aps(s, SA_AS, m, pm=pm)
    static = None if s.shades_alive is None else max(1, min(limit, s.shades_alive))
    if eclipse:
        n = static if static is not None else limit       # Eclipse 里 Shade 不过期，几下就满
        dark = 1 + DARK_PER * (s.darkness + pm["dark_max"])
        per = (2 * strike + dash1 * (1 + (n - 1) * k)) * dark   # 每次都是终结击；Darkness 只乘一次（假设）
        return dict(hit=per / t_final, combo_time=t_final, shades=n, limit=limit)
    t_nf = 1 / aps(s, SA_AS, m, extra_inc=.25 if m["cres2"] else 0.0, pm=pm)
    finals = 2 if m["cres2"] or m["cres1"] else 1
    seq = [(2, t_nf), (1, t_nf)] + [(0, t_final)] * finals   # (普通打击命中数, 耗时)；0 = 终结击
    combo = 2 * t_nf + finals * t_final
    life = dur if s.shade_survive_s is None else min(dur, s.shade_survive_s)
    off = _off_time(s)
    on_until = s.cycle_on if off > 0 else math.inf
    t, dmg, shades, snap = 0.0, 0.0, [], None
    n_sum = n_cnt = 0
    while t < horizon:
        if t >= on_until:
            t += off
            on_until = t + s.cycle_on
            continue
        if t >= warm and snap is None:
            snap = (dmg, t)                     # 从整套连段的开头开始量
        for hits, dt in seq:
            t += dt
            if hits:
                dmg += hits * strike
                continue
            alive = [c for c in shades if t - c < life]
            others = static - 1 if static is not None else min(len(alive), limit - 1)
            dmg += 2 * strike + dash1 * (1 + others * k)
            shades = (alive + [t])[-limit:]
            if snap is not None:
                n_sum += others + 1
                n_cnt += 1
    return dict(hit=(dmg - snap[0]) / (t - snap[1]), combo_time=combo, limit=limit, shade_dur=dur,
                shades=n_sum / max(1, n_cnt), ramp_s=limit * combo / finals)


def ek_route(s: Setup):
    m = mods(s, "EK")
    pm = plan_mods(s, "EK", extract=1.0)
    phys = (1 + m["extra_phys"] + pm["extra"]) * m["hit_more"] * m["proj_more"] * hit_inc(pm, melee=False)
    rate = aps(s, EK_AS, m, pm=pm)
    knives = min(s.ek_hits_per_target, EK_PROJ[s.gem] * EK_DUAL_PROJ_MORE)
    return dict(hit=rate * knives * EK[s.gem] * phys * min(1.0, s.attack_uptime),
                knives_total=EK_PROJ[s.gem] * EK_DUAL_PROJ_MORE)


# ---------------------------------------------------------------- 清图（很粗，只在 --legacy 里打印）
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
    finals = 2 if ms["cres2"] or ms["cres1"] else 1
    strikes = (3 + 2 * finals) * SA_STRIKE[s.gem] * phys_s * PACK_TARGETS["SA_strike"]
    dashes = finals * 2 * SA_DASH[s.gem] * phys_s * min(SHADE_LIMIT, s.shades_alive or SHADE_LIMIT) * PACK_TARGETS["SA_dash"]
    out["暗影突袭"] = (strikes + dashes) / sa["combo_time"]
    me = mods(s, "EK")
    r_e = aps(s, EK_AS, me)
    out["虚空匕首"] = r_e * EK[s.gem] * (1 + me["extra_phys"]) * me["hit_more"] * me["proj_more"] * min(
        EK_PROJ[s.gem] * EK_DUAL_PROJ_MORE, PACK_TARGETS["EK"] * 1.5)
    return out


# ---------------------------------------------------------------- 2026-12-12 的两张表（--legacy）
STAGES = {
    "开荒（约 26–30 级，宝石 8 级，每个技能 2 个辅助，无毒蛇之咬和 Eclipse，装备攻速 +0%）": Setup(
        gem=8, inc_as=0.0, shades_alive=3,
        supports={"VS": ["DP1", "SwA1"], "BoN": ["Brut1", "RA1"], "SA": ["Brut1", "RA1"],
                  "EK": ["Brut1", "Ret2"]}),
    "进图（约 66 级，宝石 16 级，每个技能 4 个辅助，装备天赋攻速 +30%）": Setup(
        gem=16, inc_as=0.30, shades_alive=3,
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
        s_lv = with_(s, lethal_venom=True)
        res["毒蛇打击+毒蛇之咬（点 Lethal Venom）"] = poison_route(s_lv, use_vb=True)
        res["毒蛇打击只用它（点 Lethal Venom）"] = poison_route(s_lv, use_vb=False)
    res["夜刃普通攻击"] = bon_route(s)
    res["暗影突袭（Shade 活 3 个）"] = sa_route(with_(s, shades_alive=3))
    res["暗影突袭（Shade 活 3 个，重复冲刺按回响降半）"] = sa_route(with_(s, shades_alive=3, repeat_dash_is_echo=True))
    res["暗影突袭（Shade 只活新的 1 个）"] = sa_route(with_(s, shades_alive=1))
    res["虚空匕首（大目标中 5 把）"] = ek_route(s)
    if late:
        res["[Eclipse 开着] 毒蛇打击+毒蛇之咬（1 个 Shade）"] = poison_route(s, use_vb=True, eclipse=True)
        res["[Eclipse 开着] 夜刃伏击（3 个 Shade 回响）"] = bon_route(s, eclipse=True, shades=3)
        res["[Eclipse 开着] 暗影突袭（3 个 Shade）"] = sa_route(with_(s, shades_alive=3), eclipse=True)
        res["[Eclipse 开着] 暗影突袭（只活 1 个 Shade）"] = sa_route(with_(s, shades_alive=1), eclipse=True)
    sens = {}
    if late:
        sens["若 Deadly Poison 的命中降伤也降中毒：毒蛇+毒蛇之咬"] = poison_route(
            with_(s, hit_less_hits_poison=True), use_vb=True)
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


def best_supports(s: Setup, skill: str, pool: list, k: int = 4):
    """在已知数值的辅助里挑 k 个，找单体最高的组合（毒路线连同毒蛇之咬轮换一起算）。"""
    from itertools import combinations
    best = None
    for combo in combinations(pool, k):
        sup = dict(s.supports)
        sup[skill] = list(combo)
        t = with_(s, supports=sup)
        if skill == "VS":
            r = poison_route(t, use_vb=t.gem >= 9)
            tot = r["hit"] + r["dot"]
        else:
            r = sa_route(t)
            tot = r["hit"]
        if best is None or tot > best[0]:
            best = (tot, combo, r)
    return best


def legacy(out: dict):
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


# ---------------------------------------------------------------- 带天赋规划的对比
def route_score(s: Setup, route: str) -> float:
    if route == "SA":
        return sa_route(s)["hit"]
    r = poison_route(s, use_vb=s.gem >= 9, horizon=40.0)
    return r["hit"] + r["dot"]


_ROUTE_KEYS = {
    "SA": {"inc_hit", "inc_melee", "inc_shade", "inc_as", "shade_limit", "shade_dur", "extra"},
    "poison": {"inc_hit", "inc_melee", "inc_as", "extra", "poison_mag", "poison_stacks", "poison_dur", "poison_faster"},
}


def greedy_plan(s: Setup, route: str, main_points: int, ws_points: int = 0, seed: Plan | None = None,
                name: str = "", reach: int = 12) -> Plan:
    """贪心配点：每一步在够得着的节点里挑“每点带来的伤害提高”最大的那条路，点完为止。
    不保证最优（看不到两步以后的事），只当“这条路线认真配点大概能到哪”的参照。"""
    T = tree()
    nodes = T["nodes"]
    keys = _ROUTE_KEYS[route]
    cands = sorted(n for n in nodes if any(k in keys for k, _, _ in node_mods(n)))
    plan = Plan(name or f"贪心配点（{route}）", list(seed.main) if seed else [], list(seed.ws1) if seed else [],
                list(seed.ws2) if seed else [], seed.gear_shade_limit if seed else 0,
                "模型自己配的（贪心），不是谁的攻略")

    def fill(target_list: list, budget: int):
        cur = route_score(with_(s, plan=plan), route)
        while len(target_list) < budget:
            have = set(plan.main) | set(plan.ws1 if target_list is not plan.ws2 else plan.ws2) | {T["start"]}
            if target_list is plan.main:
                have = set(plan.main) | {T["start"]}
            prev, dist, dq = {h: None for h in have}, {h: 0 for h in have}, deque(sorted(have))   # 排序：每次跑结果一样
            while dq:
                u = dq.popleft()
                if dist[u] >= reach:
                    continue
                for v in nodes[u]["a"]:
                    if v not in dist and nodes[v]["k"] != "S":
                        dist[v], prev[v] = dist[u] + 1, u
                        dq.append(v)
            left = budget - len(target_list)
            best = None
            for c in cands:
                if c in have or c not in dist or dist[c] > left:
                    continue
                path, u = [], c
                while u not in have:
                    path.append(u)
                    u = prev[u]
                need = [x for n in path for x in nodes[n].get("u", []) if x not in have and x not in path]
                if need:
                    continue
                target_list.extend(path)
                sc = route_score(with_(s, plan=plan), route)
                del target_list[-len(path):]
                gain = (sc - cur) / len(path)
                if gain > 1e-9 and (best is None or gain > best[0] + 1e-12):
                    best = (gain, path[::-1], sc)
            if best is None:
                break
            target_list.extend(best[1])
            cur = best[2]

    fill(plan.main, main_points)
    if ws_points:
        fill(plan.ws1, ws_points)
    return plan


SUP_A = {"VS": ["DP1", "SwA1"], "BoN": ["Brut1", "RA1"], "SA": ["Brut1", "RA1"], "EK": ["Brut1", "Ret2"]}
SUP_B = {"VS": ["DP2", "SwA2", "Brut2"], "VB": ["RA2", "Brut2", "HS"], "BoN": ["Brut2", "RA2", "HS"],
         "SA": ["Brut2", "RA2", "HS"], "EK": ["Brut2", "Ret2", "Delib"]}
SUP_C = STAGES["进图（约 66 级，宝石 16 级，每个技能 4 个辅助，装备天赋攻速 +30%）"].supports

# (阶段名, 基础设定, 主天赋点数, 武器组点数)
# 点数和等级的对应：主天赋点 = 等级 - 1 + 任务给的点（全流程 24 点，各章给多少没核实，下面的等级是估的）
PLAN_STAGES = [
    ("开荒：第二章末（约 25 级，29 点，宝石 8 级，2 个辅助，循环里带虚空匕首）",
     Setup(gem=8, inc_as=0.0, supports=SUP_A, cond={**COND_DEFAULT, "extract": 1.0}), 29, 0),
    ("进图前：第三章末（约 35 级，41 点 + 武器组 10/10，宝石 10 级，3 个辅助，循环里带虚空匕首）",
     Setup(gem=10, inc_as=0.05, supports=SUP_B, cond={**COND_DEFAULT, "extract": 1.0}), 41, 10),
    ("进图：约 66 级（89 点 + 武器组 20/20，宝石 16 级，4 个辅助，装备攻速 +15%）",
     Setup(gem=16, inc_as=0.15, supports=SUP_C), 89, 20),
]
REAL = dict(attack_uptime=0.6, cycle_on=3.0)       # “实战”：每输出 3 秒躲 2 秒（假设）
HARD = dict(attack_uptime=0.4, cycle_on=2.0)       # “难打的 BOSS”：每输出 2 秒躲 3 秒（假设）


def stage_plans(i: int, s: Setup, pts: int, ws: int):
    plans = [Plan()]
    real = with_(s, **REAL)
    if i == 0:
        plans.append(KSC_PLANS["act2"])
    elif i == 1:
        plans.append(KSC_PLANS["act3"])
    else:
        plans.append(KSC_PLANS["act3"])
        plans.append(greedy_plan(real, "SA", pts, ws, seed=KSC_PLANS["act3"],
                                 name=f"小波第三章图 + 贪心补到 {pts} + {ws}"))
        plans.append(replace(plans[-1], name=plans[-1].name + "，两把匕首各带 Shade 上限 +1", gear_shade_limit=2))
    plans.append(greedy_plan(real, "SA", pts, ws, name=f"暗影突袭贪心配点 {pts}" + (f" + {ws}" if ws else "")))
    plans.append(greedy_plan(real, "poison", pts, ws, name=f"中毒贪心配点 {pts}" + (f" + {ws}" if ws else "")))
    return plans


def _pct(x):
    return f"{x:+.0%}"


def plan_tables(out: dict):
    for i, (name, s, pts, ws) in enumerate(PLAN_STAGES):
        late = s.gem >= 9
        ecl = s.gem >= 13          # Eclipse 是 52 级技能
        print(f"\n== {name}")
        print("单体合计（H/秒）。木桩 = 一直站着打；实战 = 每打 3 秒躲 2 秒。Shade 列 = 暗影突袭终结击时场上平均个数（含新生成的）/ 上限。")
        head = "毒蛇打击+毒蛇之咬" if late else "毒蛇打击单用"
        print(f"  {'天赋规划':<40s} {'暗影突袭 木桩':>9s} {'实战':>7s} {'Shade':>9s} | {head + ' 木桩':>11s} {'实战':>7s} {'毒层':>3s}"
              + ("  | Eclipse 开着：暗影突袭 / 夜刃伏击 / 毒" if ecl else ""))
        rows = []
        for plan in stage_plans(i, s, pts, ws):
            errs = plan.problems()
            if errs:
                raise SystemExit(f"规划 {plan.name} 点不出来：{errs[:3]}")
            sp = with_(s, plan=plan)
            sr = with_(sp, **REAL)
            sa_d, sa_r = sa_route(sp), sa_route(sr)
            po_d, po_r = poison_route(sp, use_vb=late), poison_route(sr, use_vb=late)
            row = dict(plan=plan.describe(), sa_dummy=sa_d["hit"], sa_real=sa_r["hit"], shades_dummy=sa_d["shades"],
                       shades_real=sa_r["shades"], shade_limit=sa_d["limit"], shade_dur=sa_d["shade_dur"],
                       sa_real_echo=sa_route(with_(sr, repeat_dash_is_echo=True))["hit"],
                       sa_real_dying=sa_route(with_(sr, shade_survive_s=2.0))["hit"],
                       sa_real_no_limit=sa_route(with_(sr, ignore=("shade_limit",)))["hit"],
                       sa_real_no_dur=sa_route(with_(sr, ignore=("shade_dur",)))["hit"],
                       sa_dummy_no_limit=sa_route(with_(sp, ignore=("shade_limit",)))["hit"],
                       poison_dummy=po_d["hit"] + po_d["dot"], poison_real=po_r["hit"] + po_r["dot"],
                       poison_limit=po_d["limit"], bon=bon_route(sp)["hit"], ek=ek_route(sp)["hit"],
                       sa_real_20s=sa_route(sr, horizon=20.0, warm=0.0)["hit"],
                       poison_real_20s=sum(poison_route(sr, use_vb=late, horizon=20.0, warm=0.0)[k] for k in ("hit", "dot")),
                       sa_hard=sa_route(with_(sp, **HARD))["hit"],
                       sa_hard_no_dur=sa_route(with_(sp, ignore=("shade_dur",), **HARD))["hit"],
                       totals_sa={k: round(v, 3) for k, v in plan.totals("SA", s.cond).items() if v},
                       totals_poison={k: round(v, 3) for k, v in plan.totals("VS", {**s.cond, "ailment": 1.0}).items() if v})
            line = (f"  {plan.name:<40s} {row['sa_dummy']:9.1f} {row['sa_real']:7.1f} "
                    f"{row['shades_real']:4.1f} / {row['shade_limit']:<2d} | {row['poison_dummy']:11.1f} {row['poison_real']:7.1f} {row['poison_limit']:3d}")
            if ecl:
                pe = poison_route(sp, use_vb=True, eclipse=True)
                row.update(ecl_sa=sa_route(sp, eclipse=True)["hit"], ecl_bon=bon_route(sp, eclipse=True)["hit"],
                           ecl_poison=pe["hit"] + pe["dot"])
                line += f"  | {row['ecl_sa']:6.0f} / {row['ecl_bon']:5.0f} / {row['ecl_poison']:5.0f}"
            print(line)
            rows.append(row)
        print("  暗影突袭（实战）拆开看：重复冲刺按回响降半 / Shade 只活 2 秒 / 不算 Shade 上限的点 / 不算 Shade 持续时间的点")
        for r in rows:
            b = r["sa_real"]
            print(f"    {r['plan']['name']:<40s} {_pct(r['sa_real_echo'] / b - 1):>6s} / {_pct(r['sa_real_dying'] / b - 1):>6s} / "
                  f"{_pct(r['sa_real_no_limit'] / b - 1):>6s} / {_pct(r['sa_real_no_dur'] / b - 1):>6s}")
        print("  开打头 20 秒的平均（实战，含叠 Shade / 叠毒的时间）：暗影突袭 / 毒；以及难打的 BOSS（打 2 秒躲 3 秒）下 Shade 持续时间的点值多少")
        for r in rows:
            print(f"    {r['plan']['name']:<40s} {r['sa_real_20s']:7.1f} / {r['poison_real_20s']:7.1f}；"
                  f"难打的 BOSS：暗影突袭 {r['sa_hard']:.1f}，不算持续时间的点 {_pct(r['sa_hard_no_dur'] / r['sa_hard'] - 1)}")
        for r in rows[1:]:
            d, ts, tp = r["plan"], r["totals_sa"], r["totals_poison"]
            print(f"  [规划] {d['name']}：暗影突袭吃到 伤害提高 {ts.get('inc_hit', 0) + ts.get('inc_melee', 0):.0%}、攻速 {ts.get('inc_as', 0):.0%}、"
                  f"Shade 上限 +{ts.get('shade_limit', 0):.0f}、Shade 持续 +{ts.get('shade_dur', 0):.0%}；"
                  f"毒吃到 伤害提高 {tp.get('inc_hit', 0) + tp.get('inc_melee', 0):.0%}、中毒强度 {tp.get('poison_mag', 0):+.0%}、"
                  f"更快 {tp.get('poison_faster', 0):.0%}、持续 {tp.get('poison_dur', 0):+.0%}、层数 +{tp.get('poison_stacks', 0):.0f}")
            print(f"         大点：{', '.join(d['notables']) or '无'}"
                  + (f"；武器组 1：{', '.join(d['ws1_notables']) or '只有小点'}" if d["ws1_points"] else ""))
        out[name] = rows


def weapon_set_tables(out: dict):
    """武器组天赋分开点值多少（2026-12-13，小波视频 04:55–05:33：武器组 I 只放暗影突袭，其他技能都放武器组 II；
    组 I 点攻速和对致盲目标的伤害，组 II 点伏击）。武器组点是主天赋以外另给的点，每点两套武器组各能点一个；
    两套也可以点成一样。这里把同一份主天赋配上几种武器组点法比一比。"""
    res = {}
    for i, (name, s, pts, ws) in enumerate(PLAN_STAGES):
        if i != 1:
            continue        # 只比第三章末：小波只给了 10 / 10 这一档的武器组点法，进图 20 / 20 怎么点不知道
        base = KSC_PLANS["act3"]
        variants = [
            ("原样：组 1 单体 / 组 2 伏击", base),
            ("组 1 不点", replace(base, ws1=[])),
            ("组 2 不点", replace(base, ws2=[])),
            ("不分开：两组都点组 1 那套", replace(base, ws2=list(base.ws1))),
            ("不分开：两组都点组 2 那套", replace(base, ws1=list(base.ws2))),
        ]
        ecl = s.gem >= 13
        print(f"\n== 武器组分开点值多少：{name}")
        print(f"  主天赋用“{base.name}”，武器组 {len(base.ws1)} / {len(base.ws2)} 点。暗影突袭、毒在组 1；夜刃、虚空匕首在组 2。")
        print(f"  {'武器组点法':<24s} {'暗影突袭 实战':>9s} | {'夜刃伏击一下':>8s} {'目标没致盲':>7s} {'夜刃普通':>7s} {'虚空匕首':>7s}"
              + ("  Eclipse 夜刃伏击" if ecl else ""))
        rows = []
        for vn, plan in variants:
            errs = plan.problems()
            if errs:
                raise SystemExit(f"武器组点法 {vn} 点不出来：{errs[:3]}")
            sp = with_(s, plan=plan)
            row = dict(variant=vn, ws1=plan.ws1, ws2=plan.ws2,
                       sa_real=sa_route(with_(sp, **REAL))["hit"],
                       bon_ambush=bon_ambush_once(sp),
                       bon_ambush_unblinded=bon_ambush_once(with_(sp, cond={**s.cond, "blinded": 0.0})),
                       bon=bon_route(sp)["hit"], ek=ek_route(sp)["hit"])
            line = (f"  {vn:<24s} {row['sa_real']:9.1f} | {row['bon_ambush']:8.1f} {row['bon_ambush_unblinded']:7.1f} "
                    f"{row['bon']:7.1f} {row['ek']:7.1f}")
            if ecl:
                row["ecl_bon"] = bon_route(sp, eclipse=True)["hit"]
                line += f"  {row['ecl_bon']:8.0f}"
            print(line)
            rows.append(row)
        b = rows[0]
        print(f"  组 1 的点给暗影突袭 {_pct(b['sa_real'] / rows[1]['sa_real'] - 1)}；组 2 的点给夜刃伏击 {_pct(b['bon_ambush'] / rows[2]['bon_ambush'] - 1)}"
              f"（目标没致盲时 {_pct(b['bon_ambush_unblinded'] / rows[2]['bon_ambush_unblinded'] - 1)}）。")
        print(f"  不分开、两组都点组 1 那套：夜刃伏击 {_pct(rows[3]['bon_ambush'] / b['bon_ambush'] - 1)}"
              f"（目标没致盲时 {_pct(rows[3]['bon_ambush_unblinded'] / b['bon_ambush_unblinded'] - 1)}），"
              f"夜刃普通 {_pct(rows[3]['bon'] / b['bon'] - 1)}，虚空匕首 {_pct(rows[3]['ek'] / b['ek'] - 1)}；"
              f"两组都点组 2 那套：暗影突袭 {_pct(rows[4]['sa_real'] / b['sa_real'] - 1)}。")
        res[name] = rows
    print("  注：只比伤害提高。组 2 那套里的击退、眩晕积蓄、闪避、潜行移速不算；“对 High Alert 敌人伤害提高”的触发条件没查到，按 0 算；"
          "致盲默认按 70% 时间算（假设）；“两组点成同一套”在 1.0 里能不能这么点没核实。进图 20 / 20 那一档小波没给点法，没比。")
    out["weapon_sets"] = res


def ksc_gem_tables(out: dict):
    """按小波视频里的宝石算暗影突袭（2026-12-13）。视频 00:51 的提示框：渐入佳境 I（Crescendo I）让终结击连做两次，
    消耗倍率 120%，没有 II 的“非终结击攻速 +25%”。小波的连法是 暗影突袭 + Crescendo I + Concentrated Area，后加 Brutality II；
    Concentrated Area 的数值没读到，不算，所以第三个辅助给两种算法：空着，或按 Rapid Attacks 算。"""
    res = {}
    for i, (name, s, pts, ws) in enumerate(PLAN_STAGES[:2]):
        plan = KSC_PLANS["act2" if i == 0 else "act3"]
        brut, ra = ("Brut1", "RA1") if i == 0 else ("Brut2", "RA2")
        cands = [("表里原来的辅助（" + " + ".join(s.supports["SA"]) + "）", s.supports["SA"]),
                 ("Crescendo I + Brutality（第三个辅助空着）", ["Cres1", brut]),
                 ("Crescendo I + Brutality + Rapid Attacks", ["Cres1", brut, ra])]
        late = s.gem >= 9
        po = poison_route(with_(s, plan=greedy_plan(with_(s, **REAL), "poison", pts, ws), **REAL), use_vb=late)
        print(f"\n== 按小波视频里的宝石算暗影突袭：{name}")
        print(f"  天赋用“{plan.name}”。对照：中毒贪心配点的毒 实战 {po['hit'] + po['dot']:.1f}。")
        rows = []
        for cn, sup in cands:
            sp = with_(s, plan=plan, supports={**s.supports, "SA": sup})
            d, r = sa_route(sp), sa_route(with_(sp, **REAL))
            rows.append(dict(supports=sup, sa_dummy=d["hit"], sa_real=r["hit"], combo_time=d["combo_time"]))
            print(f"  {cn:<44s} 木桩 {d['hit']:7.1f}  实战 {r['hit']:7.1f}  一套连段 {d['combo_time']:.2f} 秒")
        res[name] = dict(rows=rows, poison_real=po["hit"] + po["dot"])
    out["ksc_gems"] = res


def shade_sources():
    """树上和 Shade 数量、时间、伤害有关的点，各自从暗影起点最少要几点。"""
    nodes = tree()["nodes"]
    rows = []
    for nid, n in nodes.items():
        if any("Shade" in st for st in n["s"]) and n["k"] in "NK":
            pts, path = min_points(nid)
            rows.append((pts, n["n"], nid, " / ".join(n["s"])))
    return sorted(rows)


def main():
    ap = argparse.ArgumentParser(description="双匕刺客伤害模型。--plan 的 JSON 格式："
                                 '{"name": "...", "main": ["节点 id", ...], "ws1": [...], "ws2": [...], "gear_shade_limit": 0}，'
                                 "节点 id 见 data/shadow_passive_tree_1_0.json。")
    ap.add_argument("--json", help="把结果另存成 JSON")
    ap.add_argument("--legacy", action="store_true", help="只打印 2026-12-12 的两张表（不带天赋规划）")
    ap.add_argument("--plan", help="评估这个 JSON 文件里的天赋规划")
    a = ap.parse_args()
    out = {}
    if a.legacy:
        legacy(out)
    elif a.plan:
        d = json.loads(Path(a.plan).read_text(encoding="utf-8"))
        plan = Plan(d.get("name", a.plan), d.get("main", []), d.get("ws1", []), d.get("ws2", []), d.get("gear_shade_limit", 0), "你给的")
        errs = plan.problems()
        print("规划检查：", "能点出来" if not errs else errs)
        for name, s, pts, ws in PLAN_STAGES:
            sp = with_(s, plan=plan, **REAL)
            sa, po = sa_route(sp), poison_route(sp, use_vb=s.gem >= 9)
            print(f"{name}\n  暗影突袭 实战 {sa['hit']:.1f}（Shade {sa['shades']:.1f} / {sa['limit']}，持续 {sa['shade_dur']:.1f} 秒）"
                  f"  毒 实战 {po['hit'] + po['dot']:.1f}（{po['limit']} 层）")
        out["plan"] = plan.describe()
    else:
        print("树上和 Shade 有关的大点（从暗影起点最少点数）")
        src = shade_sources()
        for pts, nm, nid, st in src:
            print(f"  {pts:2d} 点  {nm}[{nid}]：{st}")
        both, _ = min_points("5207", have=min_points("19206")[1])
        print(f"  两个“Shade 上限 +1”都拿：最少 {min_points('19206')[0]} + {both} = {min_points('19206')[0] + both} 点")
        out["shade_notables"] = src
        plan_tables(out)
        weapon_set_tables(out)
        ksc_gem_tables(out)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
