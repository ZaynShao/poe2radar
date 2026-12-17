"""把 PoB2 自动导入的结果(mac/pob2/refresh_build.sh 产出的 state/pob2/)整理成 data/builds/latest.json。

只收 build code 和角色基本信息;不收任何授权信息(钩子本身也不碰 token)。失败时保留上一份。
Mac 版 PoB2 的宝石数据比模拟引擎旧时,它查不到的技能会被整组跳过(1.0 的 Shadow 技能就是这样丢的);
所以这里按官方角色原始数据(state/pob2/character.json,只留在本机)把缺的技能组补回去,只写名字、等级、品质,由模拟引擎按名字认。
用法:python -m poe2radar.builds [--pob2-out state/pob2] [--out data/builds]
"""
import argparse
import base64
import json
import re
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from poe2radar import pobxml

NO_SKILLS = "build 里没有技能宝石,模拟只能按引擎补的默认攻击算;看 state/pob2/ 里有没有 character.json"

# 官方角色数据的 inventoryId → PoB 槽位名(只收能唯一对应单槽位的装备;武器换装组 Weapon2/Offhand2 由 API 明示,不是推断)。
INV_SLOT = {
    "Weapon": "Weapon 1", "Offhand": "Weapon 2", "Weapon2": "Weapon 1 Swap", "Offhand2": "Weapon 2 Swap",
    "Helm": "Helmet", "BodyArmour": "Body Armour", "Gloves": "Gloves", "Boots": "Boots",
    "Amulet": "Amulet", "Ring": "Ring 1", "Ring2": "Ring 2", "Belt": "Belt",
}
# 背包里的东西不是装备,不补也不报。药剂 / 护符 / 天赋珠宝的槽位编号要按 API 顺序推断,红线禁止猜,单独列出不回填。
IGNORE_INV = {"MainInventory"}
# item_text 能还原的词条类别;出现别的 *Mods 且非空,说明有还原不了的词条,这件就不静默塞半成品(失败闭合)。
CONSUMED_MOD_KEYS = {"implicitMods", "explicitMods", "fracturedMods", "desecratedMods",
                     "craftedMods", "enchantMods", "runeMods"}
# 刺客的普洛斯彼罗之币:官方数据里两枚共用 inventoryId "AssassinCoins",靠 (x, y) 区分(2026-12-17 真实响应:(0,0) 和 (1,0))。
# 引擎(PoB2 0.26.0)ItemsTab.lua 的槽位是 Prospero's Coin 1 / 2;它自带的导入(ImportTab.lua slotMap)只认 AssassinCoin1 / 2,
# 认不出这个共用编号,所以由这里按明确坐标补;坐标对不上就不补(失败闭合),不按数组顺序猜。
COIN_INV, COIN_BASE = "AssassinCoins", "Prospero's Coin"
COIN_SLOT = {(0, 0): "Prospero's Coin 1", (1, 0): "Prospero's Coin 2"}


def _unknown_mod_keys(item: Dict) -> List[str]:
    return sorted(k for k, v in item.items() if k.endswith("Mods") and k not in CONSUMED_MOD_KEYS and v)


def _coin_slot(item: Dict, positions: List[Tuple]) -> Tuple[Optional[str], str]:
    """一枚硬币 →(槽位,"");定不了槽位时返回(None,原因)。positions 是这次响应里所有硬币的坐标,用来查重。"""
    x, y = item.get("x"), item.get("y")
    if item.get("baseType") != COIN_BASE:
        return None, f"底子 {item.get('baseType')!r} 不是 {COIN_BASE},不猜槽位"
    if type(x) is not int or type(y) is not int:
        return None, f"硬币坐标缺失(x={x!r}, y={y!r}),不猜槽位"
    if (x, y) not in COIN_SLOT:
        return None, f"硬币坐标 ({x}, {y}) 越界,不猜槽位"
    if positions.count((x, y)) > 1:
        return None, f"硬币坐标 ({x}, {y}) 重复,不猜槽位"
    return COIN_SLOT[(x, y)], ""


def add_missing_equipment(xml: str, items: List[Dict]) -> Tuple[str, List[str], List[Dict]]:
    """官方角色数据里有、build 里没有的装备补回去,保留原槽位与词缀 / 品质 / 符文;
    返回(新 XML,补进的槽位名,没能安全补回的说明)。还原靠与 market 共用的 item_text(交易/角色物品 JSON → PoB 文本,已测)。"""
    from poe2radar.market import item_text          # 延迟引入:只有真有装备要还原时才拉 market/trade 栈
    filled = set(pobxml.slot_items(xml))             # build 里已占用的槽位(PoB 已导入的,保留不动)
    added: List[str] = []
    unfilled: List[Dict] = []
    coin_pos = [(it.get("x"), it.get("y")) for it in items if isinstance(it, dict) and it.get("inventoryId") == COIN_INV]
    for it in items:
        if not isinstance(it, dict):
            continue
        inv = it.get("inventoryId") or ""
        if inv in IGNORE_INV or inv.startswith("Flask") or "Jewel" in inv or "Charm" in inv:
            continue
        name = it.get("name") or it.get("typeLine") or it.get("baseType") or inv
        if inv == COIN_INV:
            slot, why = _coin_slot(it, coin_pos)
        else:
            slot, why = INV_SLOT.get(inv), f"未知 inventoryId {inv!r},不猜槽位"
        if slot is None:
            unfilled.append({"inventoryId": inv, "name": name, "reason": why})
            continue
        if slot in filled or slot in added:
            continue
        unknown = _unknown_mod_keys(it)
        if unknown:
            unfilled.append({"inventoryId": inv, "slot": slot, "name": name,
                             "reason": "有还原不了的词条类别:" + "、".join(unknown)})
            continue
        try:
            xml = pobxml.add_item(xml, slot, item_text(it))
        except Exception as e:                       # 还原过程出错一律不静默塞半成品
            unfilled.append({"inventoryId": inv, "slot": slot, "name": name, "reason": f"还原失败:{e}"[:120]})
            continue
        added.append(slot)
    return xml, added, unfilled


def _classes_from_code(code: str) -> Optional[Dict]:
    """解开 build code(base64url + zlib 的 PoB2 XML),读职业与升华;解不开返回 None。"""
    try:
        xml = zlib.decompress(base64.urlsafe_b64decode(code + "=" * (-len(code) % 4))).decode("utf-8")
    except (ValueError, zlib.error):
        return None
    m = re.search(r'<Build [^>]*className="([^"]*)"[^>]*ascendClassName="([^"]*)"', xml)
    return {"class": m.group(1), "ascendancy": m.group(2)} if m else None


def _gem_attrs(node: Dict) -> Dict[str, str]:
    """官方角色数据里的一颗宝石 → PoB <Gem> 属性。等级的取法照 PoB2 自己的导入:装备加了技能等级时取
    "N Levels from Gem" 那个数(宝石自己的等级);辅助宝石没有等级,先写 20,引擎会收到它的最高级。"""
    level, quality = "20", "0"
    for p in node.get("properties") or []:
        vals = p.get("values") or []
        text = str(vals[0][0]) if vals and vals[0] else ""
        own = re.match(r"(\d+) Levels? from Gem", text)
        num = re.match(r"\+?(\d+)", text)
        if own:
            level = own.group(1)
        elif p.get("name") == "Level" and num:
            level = num.group(1)
        elif p.get("name") == "Quality" and num:
            quality = num.group(1)
    return {"nameSpec": node.get("typeLine") or "", "level": level, "quality": quality, "enabled": "true", "count": "1"}


def add_missing_skills(xml: str, skills: List[Dict]) -> Tuple[str, List[str]]:
    """官方角色数据里有、build 里没有的技能组补进去;返回(新 XML,补进去的技能名)。"""
    have = set(pobxml.skill_names(xml))
    missing = [s for s in skills if s.get("typeLine") and s["typeLine"] not in have]
    groups = [[_gem_attrs(s)] + [_gem_attrs(x) for x in s.get("socketedItems") or []] for s in missing]
    return pobxml.add_skill_groups(xml, groups), [s["typeLine"] for s in missing]


def collect(pob2_out: Path, out_dir: Path) -> Dict:
    status_file = Path(pob2_out) / "status.json"
    if not status_file.exists():
        return {"state": "no-status", "message": "PoB2 没有写出状态(可能没启动或被提前结束),看 state/pob2/pob2.log"}
    st = json.loads(status_file.read_text(encoding="utf-8"))
    if st.get("state") != "ok":
        return st
    code = (Path(pob2_out) / "code.txt").read_text(encoding="utf-8").strip()
    xml = pobxml.decode(code)
    added, added_gear, unfilled_gear = [], [], []
    raw = Path(pob2_out) / "character.json"
    if raw.exists():
        data = json.loads(raw.read_text(encoding="utf-8"))
        char = data.get("character") or {}
        if char.get("name") == st.get("character"):          # 只认这次导入的那个角色
            xml, added = add_missing_skills(xml, char.get("skills") or [])
            # 官方角色数据里装备在 character.equipment(Dot 2026-12-16 核实真实响应用的是 equipment,不是 items)
            xml, added_gear, unfilled_gear = add_missing_equipment(xml, char.get("equipment") or [])
    if unfilled_gear:
        # 失败闭合(整次刷新):只要有一件装备没能从官方数据安全补回,就不替换 latest.json——
        # 缺的若是主手,会让所有换装模拟失真,不只是那一个槽位;整份基线一律不发布,保留上一份,返回非零。
        return {"state": "equipment-incomplete", "character": st.get("character"),
                "equipment_unfilled": unfilled_gear,
                "message": "有装备没能从官方角色数据安全补回,整次刷新已放弃,保留上一份 data/builds/latest.json"}
    if added or added_gear:
        code = pobxml.encode(xml)
    cls = _classes_from_code(code) or {}
    doc = {
        "character": st.get("character"), "league": st.get("league"), "level": st.get("level"),
        "class": cls.get("class") or st.get("class"), "ascendancy": cls.get("ascendancy"),
        "pob_code": code, "source": "pob2",
        "fetched_at": datetime.fromtimestamp(st.get("time", 0), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if added:
        doc["skills_added"] = added
    if added_gear:
        doc["equipment_added"] = added_gear
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    (Path(out_dir) / "latest.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    res = {"state": "ok", "character": doc["character"], "level": doc["level"], "skills_added": added}
    if added_gear:
        res["equipment_added"] = added_gear
    if not any(pobxml.skill_names(xml)):
        res["warning"] = NO_SKILLS
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pob2-out", default="state/pob2")
    ap.add_argument("--out", default="data/builds")
    a = ap.parse_args(argv)
    r = collect(Path(a.pob2_out), Path(a.out))
    if r.get("state") == "ok":
        print(f"已更新 data/builds/latest.json:{r['character']}(等级 {r['level']})")
        if r.get("skills_added"):
            print(f"PoB2 没认出、按官方角色数据补回的技能组 {len(r['skills_added'])} 个:{'、'.join(r['skills_added'])}")
        if r.get("equipment_added"):
            print(f"PoB2 没导入、按官方角色数据补回的装备 {len(r['equipment_added'])} 件:{'、'.join(r['equipment_added'])}")
        if r.get("warning"):
            print(f"注意:{r['warning']}")
        return 0
    if r.get("state") == "equipment-incomplete":
        print(f"刷新已放弃:{r['message']}")
        print(f"没能安全补回的装备 {len(r['equipment_unfilled'])} 件(先在 PoB2 手动确认或重新导入):")
        for u in r["equipment_unfilled"]:
            print(f"  - {u.get('slot') or u.get('inventoryId')}:{u.get('name')}({u.get('reason')})")
        return 1
    print(f"PoB2 自动导入未成功:{r.get('state')} {r.get('message', '')}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
