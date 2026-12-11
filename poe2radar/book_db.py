"""说明书资料库的读写与查询小工具(ask / render / 测试共用)。"""
import difflib
import json
from pathlib import Path
from typing import Dict, List, Optional

SECTIONS = ("pools", "bases", "mods", "items", "uniques", "gems", "coverage")
DB_DIR = Path("data/ref/book")


def _dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def save_db(db: Dict, sources: Dict, out_dir: Path = DB_DIR) -> None:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for s in SECTIONS:
        (out_dir / f"{s}.json").write_text(_dump(db[s]), encoding="utf-8")
    (out_dir / "sources.json").write_text(_dump(sources), encoding="utf-8")


def load_db(db_dir: Path = DB_DIR) -> Optional[Dict]:
    db_dir = Path(db_dir)
    if not (db_dir / "mods.json").exists():
        return None
    db = {s: json.loads((db_dir / f"{s}.json").read_text(encoding="utf-8")) for s in SECTIONS}
    src = db_dir / "sources.json"
    db["sources"] = json.loads(src.read_text(encoding="utf-8")) if src.exists() else {}
    return db


def find_base(db: Dict, q: str) -> Optional[str]:
    ql = q.strip().lower()
    for name, b in db["bases"].items():
        if name.lower() == ql or (b.get("zh") or "") == q.strip():
            return name
    names: Dict[str, str] = {}
    for name, b in db["bases"].items():
        names[name.lower()] = name
        if b.get("zh"):
            names[b["zh"]] = name
    hits = {names[m] for m in difflib.get_close_matches(ql, list(names), n=5, cutoff=0.75)}
    hits |= {names[m] for m in difflib.get_close_matches(q.strip(), list(names), n=5, cutoff=0.75)}
    return next(iter(hits)) if len(hits) == 1 else None


def group_tiers(db: Dict, pid: str, affix: str, group: str) -> List[Dict]:
    ids = db["pools"][pid][affix].get(group, [])
    out = []
    for i, mid in enumerate(ids):
        m = db["mods"][mid]
        out.append({"tier": i + 1, "of": len(ids), "mod": mid, "name": m["name"], "level": m["level"],
                    "text": m["text"], "weight": m["weight"], "stats": m["stats"]})
    return out


def stat_match(mod: Dict, q: str) -> bool:
    ql = q.strip().lower()
    fields = [mod.get("trade_text"), mod.get("zh"), mod.get("text"), mod.get("group")] + mod.get("trade", [])
    return any(ql in (f or "").lower() for f in fields)
