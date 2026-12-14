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
    xml, added = pobxml.decode(code), []
    raw = Path(pob2_out) / "character.json"
    if raw.exists():
        char = json.loads(raw.read_text(encoding="utf-8")).get("character") or {}
        if char.get("name") == st.get("character"):          # 只认这次导入的那个角色
            xml, added = add_missing_skills(xml, char.get("skills") or [])
    if added:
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
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    (Path(out_dir) / "latest.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    res = {"state": "ok", "character": doc["character"], "level": doc["level"], "skills_added": added}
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
        if r.get("warning"):
            print(f"注意:{r['warning']}")
        return 0
    print(f"PoB2 自动导入未成功:{r.get('state')} {r.get('message', '')}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
