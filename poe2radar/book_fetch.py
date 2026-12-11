"""说明书数据源:地址、下载到 vendor/book/、读取各源最新版本。只访问公开静态文件与 GitHub API。"""
import hashlib
import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

UA = "poe2radar-book/1.0 (+personal use)"
REPOE = "https://repoe-fork.github.io/poe2/"
REPOE_FILES = ("mods.json", "mods_by_base.json", "base_items.json", "skill_gems.json",
               "stat_translations/stat_descriptions.json")
COE_PAGE = "https://www.craftofexile.com/?game=poe2"
COE_DATA = "https://www.craftofexile.com/json/poe2/main/poec_data.json"
EE2_REPO = "Kvan7/Exiled-Exchange-2"
EE2_FILES = {"en_items.ndjson": "renderer/public/data/en/items.ndjson",
             "zh_items.ndjson": "renderer/public/data/cmn-Hant/items.ndjson"}
Getter = Callable[[str], bytes]


def http_get(url: str) -> bytes:
    headers = {"User-Agent": UA}
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def _repoe(get: Getter) -> str:
    return get(REPOE + "version.txt").decode("utf-8").strip()


def _coe(get: Getter) -> str:
    m = re.search(r"poec_data\.json\?v=(\d+)", get(COE_PAGE).decode("utf-8", "replace"))
    if not m:
        raise ValueError("no poec_data version")
    return m.group(1)


def _ee2(get: Getter) -> str:
    return json.loads(get(f"https://api.github.com/repos/{EE2_REPO}/releases/latest"))["tag_name"]


def latest_versions(get: Getter = http_get) -> Dict[str, Optional[str]]:
    """每个源单独容错:读取失败的源返回 None(调用方沿用已记录的版本)。"""
    out: Dict[str, Optional[str]] = {}
    for k, fn in (("repoe", _repoe), ("coe", _coe), ("ee2", _ee2)):
        try:
            out[k] = fn(get)
        except Exception:
            out[k] = None
    return out


def _canon(p: Path):
    doc = json.loads(Path(p).read_text(encoding="utf-8"))
    res = doc.get("result") if isinstance(doc, dict) else None
    if isinstance(res, list):
        groups = [g for g in res if isinstance(g, dict)]
        for g in groups:
            if isinstance(g.get("entries"), list):
                g["entries"] = sorted(g["entries"], key=lambda e: json.dumps(e, sort_keys=True, ensure_ascii=False))
        doc["result"] = sorted(groups, key=lambda g: str(g.get("id")))
    return doc


def trade2_version(ref_dir: Path) -> str:
    """规范化后再哈希:采样任务每次重写这两个文件的顺序不同,不能按原始字节算。"""
    h = hashlib.sha256()
    for n in ("items.json", "stats.json"):
        h.update(json.dumps(_canon(Path(ref_dir) / n), sort_keys=True, ensure_ascii=False).encode("utf-8"))
    return h.hexdigest()[:12]


def changed(pinned: Dict, latest: Dict) -> Dict[str, Tuple[Optional[str], str]]:
    return {k: (pinned.get(k), v) for k, v in sorted(latest.items()) if v is not None and pinned.get(k) != v}


def fetch_all(vendor: Path, versions: Dict[str, str], get: Getter = http_get) -> None:
    vendor = Path(vendor)
    for d in ("repoe", "coe", "ee2"):
        (vendor / d).mkdir(parents=True, exist_ok=True)
    for f in REPOE_FILES:
        (vendor / "repoe" / Path(f).name).write_bytes(get(REPOE + f))
    (vendor / "coe/poec_data.json").write_bytes(get(f"{COE_DATA}?v={versions['coe']}"))
    for local, remote in EE2_FILES.items():
        (vendor / "ee2" / local).write_bytes(get(f"https://raw.githubusercontent.com/{EE2_REPO}/{versions['ee2']}/{remote}"))


def _json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def load_sources(vendor: Path, repo: Path) -> Dict:
    vendor, repo = Path(vendor), Path(repo)
    coe_raw = (vendor / "coe/poec_data.json").read_text(encoding="utf-8")
    zh_lines = [json.loads(l) for l in (vendor / "ee2/zh_items.ndjson").read_text(encoding="utf-8").splitlines() if l.strip()]
    return {"base_items": _json(vendor / "repoe/base_items.json"), "mods": _json(vendor / "repoe/mods.json"),
            "mods_by_base": _json(vendor / "repoe/mods_by_base.json"), "skill_gems": _json(vendor / "repoe/skill_gems.json"),
            "stat_desc": _json(vendor / "repoe/stat_descriptions.json"),
            "coe": json.loads(coe_raw[coe_raw.index("{"):]), "ee2_zh": zh_lines,
            "trade_items": _json(repo / "data/ref/items.json"),
            "zh_stats": _json(repo / "data/ref/zh-Hant.json")["stats"]}
