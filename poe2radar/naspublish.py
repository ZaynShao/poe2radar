"""把名字标价清单(data/labels/<联赛>/names.csv)发布到 NAS 的共享文件夹。

用户 2026-12-14 决定:Mac 日常跑完、生成好 names.csv 之后,把它推到 NAS 的
`<price-labels 根>/<联赛 slug>/`,游戏电脑从那里取,不再依赖 git 拉取。

发布布局(内容寻址 + 单指针):
  <root>/<slug>/by-hash/<sha256>/names.csv     不可变:目录名就是文件内容的 sha256
  <root>/<slug>/by-hash/<sha256>/manifest.json 该版本自带的清单(留痕)
  <root>/<slug>/manifest.json                  指针:原子替换,消费者只认它引用的那份
  <root>/<slug>/receipts/<host>-<时间>.json    发布回执(尽力而为)

红线:
- source 时间写价格快照的真实时间(CX 存档最新那一小时的 hour_utc),不是发布时间。
- 空 / 损坏 / 拿不到真实 source 的一律不发布(不把旧数据标成新鲜)。
- 同内容(同 sha)去重;比 NAS 上现有版本更旧的拒绝;NAS 不通保留原有、只警告。
- 指针最后一步用临时文件 + os.replace 原子更新;中途失败不会污染原指针。

消费者侧(Windows PowerShell 用)语义在这里也实现一份(verify_manifest / plan_sync /
is_applied),既供 PC 脚本对照,也便于在本机用假数据演练;PC 脚本是它的直译。

用法:python -m poe2radar.naspublish --league <slug> --csv data/labels/<slug>/names.csv \
        --nas-root <price-labels 根> [--source-utc 2026-12-14T01:00Z] [--dry-run]
"""
import argparse
import csv
import gzip
import hashlib
import json
import os
import socket
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Dict, List, Optional, Tuple

SCHEMA = "poe2radar/price-labels/v1"
CSV_HEADER = ["metadata_path", "english_name", "price", "price_div", "volume"]
MANIFEST_NAME = "manifest.json"


class PublishError(Exception):
    """输入有问题,不该发布(空 / 损坏 / 拿不到真实 source)。"""


def slugify(name: str) -> str:
    return "".join(c for c in name.lower() if c.isalnum())


def check_slug(slug: str) -> str:
    """只接受已经是 slug 形式的联赛名(小写字母数字),挡掉路径穿越。"""
    if not slug or slugify(slug) != slug:
        raise PublishError(f"联赛 slug 不合法:{slug!r}(只能是小写字母和数字)")
    return slug


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def validate_csv(path: Path) -> List[Dict[str, str]]:
    """读 names.csv,校验表头与至少一行数据;空或表头不对一律拒绝。返回数据行。"""
    p = Path(path)
    if not p.exists():
        raise PublishError(f"找不到 names.csv:{p}")
    text = p.read_text(encoding="utf-8")
    if not text.strip():
        raise PublishError(f"names.csv 是空的:{p}")
    reader = csv.DictReader(text.splitlines())
    if reader.fieldnames is None or [f.strip() for f in reader.fieldnames] != CSV_HEADER:
        raise PublishError(f"names.csv 表头不是 {CSV_HEADER}:{reader.fieldnames}")
    rows = list(reader)
    if not rows:
        raise PublishError(f"names.csv 只有表头、没有数据行:{p}")
    return rows


def source_utc_from_cx(slug: str, cx_dir: Path) -> Optional[str]:
    """价格快照的真实时间 = 该联赛 CX 存档里最新那一小时的 hour_utc。拿不到返回 None。"""
    files = sorted((Path(cx_dir) / slug).glob("*/*.json.gz"))
    for f in reversed(files):
        try:
            doc = json.loads(gzip.decompress(f.read_bytes()))
        except (OSError, ValueError):
            continue
        hu = doc.get("hour_utc")
        if hu:
            return hu
    return None


def _parse_utc(s: str) -> datetime:
    """ISO UTC 解析:兼容 minute+Z(2026-12-14T01:00Z)和 second+Z(2026-12-14T01:00:00Z)。"""
    for fmt in ("%Y-%m-%dT%H:%MZ", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    raise ValueError(f"无法解析 source_utc:{s!r}(期望 ISO UTC,如 2026-12-14T01:00Z)")


def hash_relpath(sha256: str) -> PurePosixPath:
    """消费者只用 sha 构造固定子路径,绝不跟随 manifest 里的任意路径。"""
    return PurePosixPath("by-hash") / sha256 / "names.csv"


def build_manifest(slug: str, sha256: str, rows: int, source_utc: str,
                   now: datetime, host: str) -> Dict:
    return {
        "schema": SCHEMA,
        "league": slug,
        "sha256": sha256,
        "csv_relpath": str(hash_relpath(sha256)),   # 仅供人看;消费者按 sha 自己拼
        "rows": rows,
        "source_utc": source_utc,                    # 价格快照真实时间
        "published_utc": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "publisher_host": host,
        "generator": "poe2radar.labels",
    }


def read_manifest(path: Path) -> Optional[Dict]:
    """读指针 manifest;不存在或损坏返回 None(视作没有现成版本)。"""
    p = Path(path)
    if not p.exists():
        return None
    try:
        m = json.loads(p.read_text(encoding="utf-8"))
        return m if isinstance(m, dict) else None
    except (OSError, ValueError):
        return None


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)        # 同一目录内原子替换
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def publish(slug: str, csv_path: Path, nas_root: Path, *,
            cx_dir: Path = Path("data/cx"), source_utc: Optional[str] = None,
            now: Optional[datetime] = None, host: Optional[str] = None,
            dry_run: bool = False) -> Dict:
    """发布一次。返回 {"status": ...}。status:
    published / same(同版去重) / rejected-older(比现有旧) / nas-unreachable / dry-run。
    输入空或损坏 → 抛 PublishError(调用方只警告,不动 NAS)。
    """
    slug = check_slug(slug)
    now = now or datetime.now(timezone.utc)
    host = host or socket.gethostname()
    csv_path = Path(csv_path)

    rows = validate_csv(csv_path)                      # 空 / 损坏在这里挡掉
    data = csv_path.read_bytes()
    sha = sha256_bytes(data)
    src = source_utc or source_utc_from_cx(slug, cx_dir)
    if not src:
        raise PublishError(f"{slug}:拿不到价格快照真实时间(data/cx 里没有成交存档),不发布")

    try:
        src_time = _parse_utc(src)
    except (TypeError, ValueError) as exc:
        raise PublishError(f"成交来源时间无效:{src!r}") from exc
    manifest = build_manifest(slug, sha, len(rows), src, now, host)

    root = Path(nas_root)
    if not root.is_dir():                              # NAS 不通:保留原有,只报告
        return {"status": "nas-unreachable", "sha256": sha, "source_utc": src,
                "nas_root": str(root)}

    league_dir = root / slug
    pointer = league_dir / MANIFEST_NAME
    existing = read_manifest(pointer)
    if existing:
        old_src = existing.get("source_utc")
        try:
            old_time = _parse_utc(old_src) if old_src else None
        except (TypeError, ValueError) as exc:
            raise PublishError("现有 NAS 清单的来源时间不合法，拒绝覆盖") from exc
        if old_time and src_time < old_time:
            return {"status": "rejected-older", "sha256": sha, "source_utc": src,
                    "existing_source_utc": old_src}
        current_csv = league_dir / hash_relpath(sha)
        if (existing.get("sha256") == sha and current_csv.is_file()
                and sha256_file(current_csv) == sha):
            return {"status": "same", "sha256": sha, "source_utc": old_src or src}

    if dry_run:
        return {"status": "dry-run", "sha256": sha, "source_utc": src,
                "would_write": str(league_dir / hash_relpath(sha))}

    # 1) 不可变版本目录(内容寻址)。已存在同内容则幂等。
    ver_dir = league_dir / "by-hash" / sha
    ver_csv = ver_dir / "names.csv"
    ver_dir.mkdir(parents=True, exist_ok=True)
    if not ver_csv.exists() or sha256_file(ver_csv) != sha:
        _atomic_write(ver_csv, data)
    _atomic_write(ver_dir / MANIFEST_NAME, _json_bytes(manifest))

    # 2) 写后校验:回读重算 sha,内容对不上就是坏了,停下
    if sha256_file(ver_csv) != sha:
        raise PublishError(f"{slug}:写入 NAS 后回读校验不一致,疑似损坏:{ver_csv}")

    # 3) 最后一步:原子替换单个指针
    _atomic_write(pointer, _json_bytes(manifest))

    # 4) 回执(尽力而为,失败不影响发布结果)
    try:
        rcpt = {"event": "publish", "league": slug, "sha256": sha, "source_utc": src,
                "published_utc": manifest["published_utc"], "host": host}
        stamp = now.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        _atomic_write(league_dir / "receipts" / f"{slugify(host) or 'host'}-{stamp}.json",
                      _json_bytes(rcpt))
    except OSError:
        pass

    return {"status": "published", "sha256": sha, "source_utc": src,
            "pointer": str(pointer), "version_dir": str(ver_dir)}


def _json_bytes(obj: Dict) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


# ---- 消费者侧语义(Windows PowerShell 的对照实现;本机可用假数据演练)----

def verify_manifest(manifest: Optional[Dict], slug: str) -> Tuple[bool, str]:
    """消费者拿到指针 manifest 的校验:schema / 联赛 / sha 必须对得上。"""
    if not isinstance(manifest, dict):
        return False, "manifest 缺失或损坏"
    if manifest.get("schema") != SCHEMA:
        return False, f"schema 不是 {SCHEMA}:{manifest.get('schema')!r}"
    if manifest.get("league") != slug:
        return False, f"联赛不符:manifest={manifest.get('league')!r} 期望={slug!r}"
    sha = manifest.get("sha256")
    if not sha or not isinstance(sha, str) or len(sha) != 64 or not all(c in "0123456789abcdef" for c in sha):
        return False, f"sha256 不合法:{sha!r}"
    return True, "ok"


def is_applied(status: str) -> bool:
    """只有 update_price_labels.ps1 报“完成”才算真的写进了游戏。
    演练 / 跳过 / 失败都不算 applied(挡住 copy≠applied)。"""
    return status == "完成"


def plan_sync(nas_root: Path, slug: str, prior_receipt: Optional[Dict],
              game_token: Optional[str]) -> Dict:
    """消费者决定这次要不要 copy / apply。返回决策 dict(不真正改游戏)。
    - NAS 不通 → nas-unreachable:保留前版,绝不回退到 git 再 apply。
    - manifest 校验失败 → invalid。
    - 已按同一 sha 且游戏标识未变应用过 → skip(不重复 apply)。
    - sha 相同但 game_token 变了(游戏更新过)→ apply(重新验证,不凭 CSV 相同就认定仍已应用)。
    """
    slug = check_slug(slug)
    root = Path(nas_root)
    league_dir = root / slug
    pointer = league_dir / MANIFEST_NAME
    if not root.is_dir() or not pointer.exists():
        return {"decision": "nas-unreachable", "reason": "NAS 或 manifest 不可达,保留前版"}
    manifest = read_manifest(pointer)
    ok, reason = verify_manifest(manifest, slug)
    if not ok:
        return {"decision": "invalid", "reason": reason}
    sha = manifest["sha256"]
    csv_path = league_dir / hash_relpath(sha)          # 固定子路径,不跟随 manifest 任意路径
    if not csv_path.exists():
        return {"decision": "invalid", "reason": f"按 sha 构造的 CSV 不存在:{csv_path}"}
    prior = prior_receipt or {}
    already = (prior.get("applied") is True and prior.get("sha256") == sha
               and prior.get("game_token") == game_token)
    if already:
        return {"decision": "skip", "reason": "同一版本且游戏标识未变,已应用过",
                "sha256": sha, "csv_path": str(csv_path)}
    return {"decision": "apply", "sha256": sha, "csv_path": str(csv_path),
            "source_utc": manifest.get("source_utc")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--league", required=True, help="联赛 slug,如 conquerorsofwraeclast")
    ap.add_argument("--csv", required=True, help="names.csv 路径")
    ap.add_argument("--nas-root", required=True, help="price-labels 根目录(含各联赛子目录)")
    ap.add_argument("--cx-dir", default="data/cx")
    ap.add_argument("--source-utc", default=None, help="覆盖价格快照真实时间(默认从 data/cx 推断)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        r = publish(a.league, Path(a.csv), Path(a.nas_root), cx_dir=Path(a.cx_dir),
                    source_utc=a.source_utc, dry_run=a.dry_run)
    except PublishError as e:
        print(f"!! 不发布:{e}", file=sys.stderr)
        return 1
    print(f"NAS 发布:{r['status']}  sha={r.get('sha256', '')[:12]}  source={r.get('source_utc', '')}")
    if r["status"] == "nas-unreachable":
        print(f"   NAS 不通({r['nas_root']}),保留原有,未发布")
    elif r["status"] == "rejected-older":
        print(f"   比现有更旧(现有 {r['existing_source_utc']}),拒绝覆盖")
    return 0


if __name__ == "__main__":
    sys.exit(main())
