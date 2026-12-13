"""参考 build 存档(RB-C2、RB-C3):作者公开分享的 PoB 码 + 来源,存 data/research/refs/<日期>-<NNN>.json。

纯本地:不联网。PoB 码由本机 Claude 按用户点名逐个打开攻略普通页面取得,或用户复制;
来源链接命中禁止模式(poe.ninja BD / 角色 / 非物价接口,pobb.in 原文接口)一律拒绝。
用法:python -m poe2radar.refbuild add --url U --title T --author A --game-version 1.0.0 --by claude-browser|user --code-file F [--published 日期]
      python -m poe2radar.refbuild list
"""
import argparse
import hashlib
import json
import re
import sys
import zlib
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import unquote, urlsplit
from xml.etree.ElementTree import ParseError

from poe2radar import pobxml
from poe2radar.simulate import write_record

REFS = Path("data/research/refs")
BY = ("claude-browser", "user")
VERSION_RE = re.compile(r"^\d+\.\d+(\.\d+)*$")


def _on(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def forbidden_reason(url: str) -> Optional[str]:
    try:
        parts = urlsplit((url or "").replace("\\", "/"))
        host = (parts.hostname or "").rstrip(".").lower()
    except ValueError:
        return "链接无法解析,拒绝入库"
    path = unquote(parts.path).replace("\\", "/").lower()
    segments = [s.split(";")[0] for s in path.split("/")]
    segments = [s for s in segments if s]
    if _on(host, "poe.ninja"):
        if any(s in ("builds", "character", "profile", "pob") for s in segments):
            return "poe.ninja 的 BD / 角色页面不对第三方开放(poe.ninja/docs/api)"
        if "api" in segments and "economy" not in segments:
            return "poe.ninja 只有物价接口对第三方开放(poe.ninja/docs/api)"
    if _on(host, "pobb.in"):
        if segments and segments[0] in ("api", "pob"):
            return "pobb.in 的 robots.txt 禁止自动访问该路径"
        if segments and segments[-1] in ("raw", "json", "xml"):
            return "pobb.in 的 robots.txt 禁止自动访问 PoB 码原文"
    return None


def list_refs(out_dir: Path = REFS) -> List[Dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(out_dir).glob("*.json"))]


def load_ref(ref_id: str, out_dir: Path = REFS) -> Dict:
    p = Path(out_dir) / f"{ref_id}.json"
    if not p.exists():
        raise ValueError(f"参考 build {ref_id} 不存在(先 refbuild add)")
    return json.loads(p.read_text(encoding="utf-8"))


def add(code: str, url: str, title: str, author: str, game_version: str, by: str,
        published: Optional[str] = None, out_dir: Path = REFS, today: Optional[str] = None) -> Tuple[Dict, bool]:
    code = (code or "").strip()
    for name, v in (("url", url), ("title", title), ("author", author), ("game_version", game_version)):
        if not (v or "").strip():
            raise ValueError(f"{name} 必填")
    if not re.match(r"^https?://", url):
        raise ValueError(f"来源必须是网址:{url}")
    why = forbidden_reason(url)
    if why:
        raise ValueError(f"拒绝入库:{why}")
    if not VERSION_RE.match(game_version.strip()):
        raise ValueError(f"游戏版本写成数字段,如 1.0.0:{game_version}")
    if by not in BY:
        raise ValueError(f"by 只能是 {BY}")
    try:
        info = pobxml.build_info(pobxml.decode(code))
    except (ValueError, zlib.error, ParseError, UnicodeDecodeError) as e:
        raise ValueError(f"PoB 码解不开(可能复制不完整):{e}")
    sha = hashlib.sha256(code.encode()).hexdigest()
    for r in list_refs(out_dir):
        if r.get("sha") == sha:
            return r, False
    today = today or datetime.now().strftime("%Y-%m-%d")
    rec = {"id": "", "url": url, "title": title.strip(), "author": author.strip(), "game_version": game_version.strip(),
           "by": by, "published": published, "fetched_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
           "class": info["class"], "ascendancy": info["ascendancy"], "main_skill": info["main_skill"],
           "pob_code": code, "sha": sha}
    return write_record(rec, Path(out_dir), today), True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m poe2radar.refbuild")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a_ = sub.add_parser("add")
    for f in ("--url", "--title", "--author", "--game-version", "--code-file"):
        a_.add_argument(f, required=True)
    a_.add_argument("--by", required=True, choices=BY)
    a_.add_argument("--published", default=None)
    sub.add_parser("list")
    a = ap.parse_args(argv)
    if a.cmd == "list":
        for r in list_refs():
            print(f"{r['id']}  {r.get('title')}({r.get('author')},{r.get('game_version')})  {r.get('ascendancy')} · {r.get('main_skill')}")
        return 0
    try:
        rec, new = add(Path(a.code_file).read_text(encoding="utf-8"), a.url, a.title, a.author, a.game_version,
                       a.by, a.published)
    except ValueError as e:
        print(f"不能入库:{e}")
        return 1
    print(("已存档 " if new else "已存在,沿用 ") + rec["id"] + f":{rec['ascendancy']} · {rec['main_skill']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
