"""把 PoB2 自动导入的结果(mac/pob2/refresh_build.sh 产出的 state/pob2/)整理成 data/builds/latest.json。

只收 build code 和角色基本信息;不收任何授权信息(钩子本身也不碰 token)。失败时保留上一份。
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
from typing import Dict, Optional


def _classes_from_code(code: str) -> Optional[Dict]:
    """解开 build code(base64url + zlib 的 PoB2 XML),读职业与升华;解不开返回 None。"""
    try:
        xml = zlib.decompress(base64.urlsafe_b64decode(code + "=" * (-len(code) % 4))).decode("utf-8")
    except (ValueError, zlib.error):
        return None
    m = re.search(r'<Build [^>]*className="([^"]*)"[^>]*ascendClassName="([^"]*)"', xml)
    return {"class": m.group(1), "ascendancy": m.group(2)} if m else None


def collect(pob2_out: Path, out_dir: Path) -> Dict:
    status_file = Path(pob2_out) / "status.json"
    if not status_file.exists():
        return {"state": "no-status", "message": "PoB2 没有写出状态(可能没启动或被提前结束),看 state/pob2/pob2.log"}
    st = json.loads(status_file.read_text(encoding="utf-8"))
    if st.get("state") != "ok":
        return st
    code = (Path(pob2_out) / "code.txt").read_text(encoding="utf-8").strip()
    cls = _classes_from_code(code) or {}
    doc = {
        "character": st.get("character"), "league": st.get("league"), "level": st.get("level"),
        "class": cls.get("class") or st.get("class"), "ascendancy": cls.get("ascendancy"),
        "pob_code": code, "source": "pob2",
        "fetched_at": datetime.fromtimestamp(st.get("time", 0), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    (Path(out_dir) / "latest.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return {"state": "ok", "character": doc["character"], "level": doc["level"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pob2-out", default="state/pob2")
    ap.add_argument("--out", default="data/builds")
    a = ap.parse_args(argv)
    r = collect(Path(a.pob2_out), Path(a.out))
    if r.get("state") == "ok":
        print(f"已更新 data/builds/latest.json:{r['character']}(等级 {r['level']})")
        return 0
    print(f"PoB2 自动导入未成功:{r.get('state')} {r.get('message', '')}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
