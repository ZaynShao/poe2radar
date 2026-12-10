"""官方 Currency Exchange 每小时成交摘要存档(X4 Divine 锚定、阶段指标的原始数据)。

数据源:https://web.poecdn.com/api/currency-exchange/poe2/<整点 unix 时间戳>,公开、经 CDN 缓存。
当前小时取不到(404);实测至少能回补 7 天,所以每 3 小时跑一次、补齐缺的小时即可。
只存赛季交易联赛(排除 Standard、硬核、SSF、私人联赛),每个联赛每小时一个 gzip 文件:
  data/cx/<联赛 slug>/<YYYY-MM-DD>/<HH>.json.gz   (UTC)
进度记在 data/cx/_cursor.json(最后处理到的小时);开服前没有赛季联赛时游标也照样推进。

用法:python -m poe2radar.cxarchive [--out data/cx] [--max-hours 48] [--league 名称 ...]
"""
import argparse
import gzip
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional

UA = "poe2radar/0.1 (personal research tool)"
CX = "https://web.poecdn.com/api/currency-exchange/poe2/"
HOUR = 3600


def is_trade_league(name: str) -> bool:
    if name in ("Standard", "Hardcore"):
        return False
    low = name.lower()
    return not (low.startswith("hc ") or "hardcore" in low or "ssf" in low or "(pl" in low)


def slug(name: str) -> str:
    return "".join(c for c in name.lower() if c.isalnum()) or "league"


def split_by_league(snapshot: Dict, leagues: Optional[Iterable[str]] = None) -> Dict[str, List[Dict]]:
    keep = set(leagues) if leagues else None
    out: Dict[str, List[Dict]] = {}
    for m in snapshot.get("markets", []):
        lg = m.get("league", "")
        wanted = (lg in keep) if keep is not None else is_trade_league(lg)
        if wanted:
            out.setdefault(lg, []).append({k: v for k, v in m.items() if k not in ("league", "market_pair")})
    for rows in out.values():
        rows.sort(key=lambda r: r["market_id"])
    return out


def hours_to_fetch(cursor: Optional[int], now: float, max_hours: int) -> List[int]:
    last_complete = int(now) // HOUR * HOUR - HOUR      # 当前小时取不到
    start = last_complete - (max_hours - 1) * HOUR
    if cursor is not None:
        start = max(start, cursor + HOUR)
    return list(range(start, last_complete + 1, HOUR))


def write_hour(out_dir: Path, hour: int, per_league: Dict[str, List[Dict]], next_change_id) -> List[Path]:
    t = datetime.fromtimestamp(hour, timezone.utc)
    written = []
    for lg, rows in per_league.items():
        p = out_dir / slug(lg) / t.strftime("%Y-%m-%d") / t.strftime("%H.json.gz")
        p.parent.mkdir(parents=True, exist_ok=True)
        doc = {"league": lg, "hour": hour, "hour_utc": t.strftime("%Y-%m-%dT%H:00Z"),
               "next_change_id": next_change_id, "markets": rows}
        raw = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        p.write_bytes(gzip.compress(raw, mtime=0))   # mtime=0:同样内容同样字节,不制造假 diff
        written.append(p)
    return written


def _get(hour: int) -> Optional[Dict]:
    req = urllib.request.Request(CX + str(hour), headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def run(out_dir: Path, now: float, max_hours: int, leagues=None, get=_get, sleep=time.sleep) -> Dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    cur_file = out_dir / "_cursor.json"
    cursor = json.loads(cur_file.read_text())["hour"] if cur_file.exists() else None
    hours = hours_to_fetch(cursor, now, max_hours)
    recent = hours[-2:]                                  # 最近两小时 404 = 还没生成,下次再补
    stats = {"fetched": 0, "missing": 0, "files": 0, "leagues": set()}
    for h in hours:
        snap = get(h)
        if snap is None:
            stats["missing"] += 1
            if h in recent:
                break
        else:
            per = split_by_league(snap, leagues)
            stats["files"] += len(write_hour(out_dir, h, per, snap.get("next_change_id")))
            stats["leagues"].update(per)
            stats["fetched"] += 1
        cur_file.write_text(json.dumps({"hour": h}) + "\n")
        sleep(1.0)
    stats["leagues"] = sorted(stats["leagues"])
    return stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/cx")
    ap.add_argument("--max-hours", type=int, default=48)
    ap.add_argument("--league", action="append", default=None, help="只存这些联赛(可重复);默认自动选赛季交易联赛")
    a = ap.parse_args(argv)
    s = run(Path(a.out), time.time(), a.max_hours, a.league)
    print(f"cx 存档:取到 {s['fetched']} 小时,写 {s['files']} 个文件,缺 {s['missing']} 小时;"
          f"联赛:{', '.join(s['leagues']) or '(暂无赛季交易联赛)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
