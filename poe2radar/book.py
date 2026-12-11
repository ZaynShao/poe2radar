# poe2radar/book.py
"""说明书命令行(Dots 按 docs/book/维护.md 使用)。

  python -m poe2radar.book check [--report reports/book-watch.md]   比对各数据源最新版本(不下载大文件)
  python -m poe2radar.book refresh [--no-fetch]                      下载 → 整理 → 生成说明书 → 写变更页
refresh 返回 1 表示覆盖率超门槛(资料已写出,但不要合并,交 Claude 排查)。
"""
import argparse
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

from poe2radar.book_build import build, over_threshold
from poe2radar.book_db import load_db, save_db
from poe2radar.book_diff import diff_db, render_diff
from poe2radar.book_fetch import changed, fetch_all, http_get, latest_versions, load_sources, trade2_version
from poe2radar.book_render import MANUAL_PAGES, render_all

DB = Path("data/ref/book")
PAGES = Path("docs/book")
VENDOR = Path("vendor/book")
REPORT = Path("reports/book-watch.md")


def _latest(repo: Path, get) -> Dict[str, str]:
    v = latest_versions(get)
    v["trade2"] = trade2_version(repo / "data/ref")
    return v


def watch_report(changes: Dict, latest: Dict) -> str:
    if changes:
        lines = ["# 说明书数据源更新", "", "- 状态:**待处理**(Dots 按 docs/book/维护.md 更新说明书)", ""]
        lines += [f"- {k}:{old or '无'} → {new}" for k, (old, new) in sorted(changes.items())]
    else:
        lines = ["# 说明书数据源更新", "", "- 状态:已处理(说明书与各数据源最新版本一致)", ""]
        lines += [f"- {k}:{v}" for k, v in sorted(latest.items())]
    return "\n".join(lines) + "\n"


def cmd_check(repo: Path, report: Path, get=http_get) -> Dict:
    repo = Path(repo)
    db = load_db(repo / DB)
    latest = _latest(repo, get)
    changes = changed((db or {}).get("sources") or {}, latest)
    report = Path(report)
    if changes or report.exists():
        text = watch_report(changes, latest)
        if not report.exists() or report.read_text(encoding="utf-8") != text:
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_text(text, encoding="utf-8")
    for k, (old, new) in changes.items():
        print(f"{k}: {old or '无'} → {new}")
    print("有更新" if changes else "无更新")
    return changes


def cmd_refresh(repo: Path, get=http_get, fetch: bool = True, today: Optional[str] = None) -> int:
    repo = Path(repo)
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    versions = _latest(repo, get)
    if fetch:
        fetch_all(repo / VENDOR, versions, get)
    old = load_db(repo / DB)
    new = build(load_sources(repo / VENDOR, repo))
    save_db(new, versions, repo / DB)
    new["sources"] = versions
    pages_dir = repo / PAGES
    keep = {p: (pages_dir / p).read_text(encoding="utf-8") for p in MANUAL_PAGES if (pages_dir / p).exists()}
    changes_dir = pages_dir / "变更"
    kept_changes = {p.name: p.read_text(encoding="utf-8") for p in changes_dir.glob("*.md")} if changes_dir.exists() else {}
    if pages_dir.exists():
        shutil.rmtree(pages_dir)
    for rel, text in render_all(new).items():
        p = pages_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    for rel, text in keep.items():
        (pages_dir / rel).write_text(text, encoding="utf-8")
    for name, text in kept_changes.items():
        changes_dir.mkdir(parents=True, exist_ok=True)
        (changes_dir / name).write_text(text, encoding="utf-8")
    if old is not None:
        ov, nv = (old.get("sources") or {}).get("repoe", "?"), versions["repoe"]
        d = diff_db(old, new)
        changes_dir.mkdir(parents=True, exist_ok=True)
        (changes_dir / f"{today}_{ov}_to_{nv}.md").write_text(render_diff(d, old, new, ov, nv), encoding="utf-8")
    bad = over_threshold(new["coverage"])
    print("覆盖率:", {k: v for k, v in new["coverage"].items() if k != "counts"}, new["coverage"]["counts"])
    if bad:
        print("超过门槛(不要合并,交 Claude 排查):", bad)
        return 1
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m poe2radar.book")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--report", default=str(REPORT))
    r = sub.add_parser("refresh")
    r.add_argument("--no-fetch", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        cmd_check(Path("."), Path(a.report))
        return 0
    return cmd_refresh(Path("."), fetch=not a.no_fetch)


if __name__ == "__main__":
    sys.exit(main())
