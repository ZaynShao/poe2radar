# poe2radar/simulate.py
"""本机 pob4agents 离线模拟封装(KB-C2):先算后说。

只许离线命令(load / what-if / summary / compare / export / status / stop),一律 --json --offline;
任何交易网站相关命令都拒绝(D5:交易搜索只走我们自己的流程)。每次模拟写 data/research/sims/<id>.json。
用法:python -m poe2radar.simulate equip --slot "Body Armour" --item-file item.txt --note "试胸甲"
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional

POB2_BIN = Path(os.environ.get("POB2_BIN", str(Path.home() / "tools/pob4agents/poe2-v0.1.18/pob2")))
ALLOWED = ("load", "what-if", "summary", "compare", "export", "status", "stop")
METRICS = ("CombinedDPS", "TotalEHP", "Life", "Spirit", "FireResist", "ColdResist", "LightningResist",
           "ChaosResist", "Evasion", "Armour", "EnergyShield")
SIMS = Path("data/research/sims")
Runner = Callable[[List[str]], str]


def _default_runner(cmd: List[str]) -> str:
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if not (p.stdout or "").strip():
        raise RuntimeError(f"pob2 退出码 {p.returncode}: {(p.stderr or '')[:300]}")
    return p.stdout


def run(args: List[str], runner: Optional[Runner] = None) -> Dict:
    if not args or args[0] not in ALLOWED:
        raise ValueError(f"不允许的 pob4agents 命令:{args[:1]}(只许 {ALLOWED})")
    for a in args:
        low = str(a).lower()
        if low == "--share":
            raise ValueError("拒绝 --share(会把存档发到外部)")
        if "http://" in low or "https://" in low or "market" in low:
            raise ValueError(f"拒绝联网/市场相关参数:{a}")
    if args[0] == "load" and not (len(args) == 3 and args[1] == "--file"):
        raise ValueError("load 只许 load --file <path>")
    if args[0] == "compare" and not (len(args) == 3 and args[1] == "--file"):
        raise ValueError("compare 只许 compare --file <path>")
    out = (runner or _default_runner)([str(POB2_BIN), "--json", "--offline", *args])
    try:
        doc = json.loads(out)
    except ValueError:
        raise RuntimeError(f"pob2 {args[0]} 输出不是 JSON:{out[:200]}")
    if not doc.get("ok"):
        raise RuntimeError(f"{doc.get('code')}: {doc.get('error')}")
    return doc


def _next_id(out_dir: Path, today: str) -> str:
    nums = [int(p.stem.rsplit("-", 1)[1]) for p in out_dir.glob(f"{today}-*.json")
            if p.stem.rsplit("-", 1)[1].isdigit()] if out_dir.exists() else []
    n = max(nums, default=0) + 1
    return f"{today}-{n:03d}"


def simulate_equip(build_code_file: Path, slot: str, item_text: str, note: str, runner: Optional[Runner] = None,
                   out_dir: Path = SIMS, today: Optional[str] = None,
                   build_meta: Optional[Dict] = None) -> Dict:
    today = today or datetime.now().strftime("%Y-%m-%d")
    code = Path(build_code_file).read_text(encoding="utf-8").strip()
    run(["load", "--file", str(build_code_file)], runner)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
        fh.write(item_text)
        item_file = fh.name
    try:
        res = run(["what-if", "equip", "--slot", slot, "--item-file", item_file], runner)
    finally:
        os.unlink(item_file)
    delta = res.get("delta") or {}
    out_dir = Path(out_dir)
    rec = {"id": "", "date": today, "kind": "equip", "slot": slot, "item_text": item_text,
           "note": note, "build": {"sha": hashlib.sha256(code.encode()).hexdigest()[:12],
                                   "source": str(build_code_file)},
           "metrics": {k: {f: delta[k][f] for f in ("before", "after", "delta", "deltaPct")}
                       for k in METRICS if k in delta},
           "warnings": res.get("warnings") or [], "pob2Version": res.get("pob2Version"),
           "gamePatch": res.get("gamePatch"), "tool": "pob4agents"}
    rec["build"].update({k: v for k, v in (build_meta or {}).items() if v is not None})
    out_dir.mkdir(parents=True, exist_ok=True)
    while True:
        rec["id"] = _next_id(out_dir, today)
        try:
            with open(out_dir / f"{rec['id']}.json", "x", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
            break
        except FileExistsError:
            continue
    return rec


def _summary(rec: Dict) -> str:
    parts = [f"{k} {v['deltaPct']:+.1f}%" for k, v in rec["metrics"].items() if k in ("CombinedDPS", "TotalEHP", "Life")]
    return f"模拟 {rec['id']}:{rec['slot']} → " + "、".join(parts) + (";有红字警告" if rec["warnings"] else "")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m poe2radar.simulate")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("equip")
    e.add_argument("--slot", required=True)
    e.add_argument("--item-file", required=True)
    e.add_argument("--note", default="")
    e.add_argument("--build", default="data/builds/latest.json")
    a = ap.parse_args(argv)
    build_json = json.loads(Path(a.build).read_text(encoding="utf-8"))
    code = build_json["pob_code"]
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
        fh.write(code)
        code_file = Path(fh.name)
    try:
        rec = simulate_equip(code_file, a.slot, Path(a.item_file).read_text(encoding="utf-8"), a.note,
                             build_meta={"source": a.build, "fetched_at": build_json.get("fetched_at"),
                                         "character": build_json.get("character")})
    finally:
        code_file.unlink()
    print(_summary(rec))
    print(f"存档:{SIMS / (rec['id'] + '.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
