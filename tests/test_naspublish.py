"""NAS 价签发布器 + 消费者语义的测试。覆盖:发布器、NAS 不可用、内容损坏 / 联赛错误、
不降级(旧版拒绝)、copy≠applied。全部用假数据,不碰真实 NAS。"""
import gzip
import json
from datetime import datetime, timezone

import pytest

from poe2radar import naspublish as np

HDR = "metadata_path,english_name,price,price_div,volume\n"
ROW = "Metadata/Items/Currency/CurrencyX,,170E,1.5,99\n"
NOW = datetime(2026, 12, 14, 2, 13, tzinfo=timezone.utc)


def write_csv(path, body=ROW):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HDR + body, encoding="utf-8")
    return path


def make_cx(cx_dir, slug, hour_utc, date="2026-12-14", hh="01"):
    p = cx_dir / slug / date / f"{hh}.json.gz"
    p.parent.mkdir(parents=True, exist_ok=True)
    doc = {"league": slug, "hour_utc": hour_utc, "markets": []}
    p.write_bytes(gzip.compress(json.dumps(doc).encode(), mtime=0))


# ---- 输入校验 ----

def test_validate_csv_rejects_empty_and_header_only(tmp_path):
    empty = tmp_path / "a.csv"; empty.write_text("", encoding="utf-8")
    with pytest.raises(np.PublishError):
        np.validate_csv(empty)
    header_only = tmp_path / "b.csv"; header_only.write_text(HDR, encoding="utf-8")
    with pytest.raises(np.PublishError):
        np.validate_csv(header_only)


def test_validate_csv_rejects_bad_header(tmp_path):
    bad = tmp_path / "c.csv"; bad.write_text("foo,bar\n1,2\n", encoding="utf-8")
    with pytest.raises(np.PublishError):
        np.validate_csv(bad)


def test_validate_csv_accepts_good(tmp_path):
    good = write_csv(tmp_path / "names.csv")
    assert len(np.validate_csv(good)) == 1


def test_check_slug_blocks_traversal():
    assert np.check_slug("conquerorsofwraeclast") == "conquerorsofwraeclast"
    for bad in ("", "../etc", "a/b", "A Big League", "x.y"):
        with pytest.raises(np.PublishError):
            np.check_slug(bad)


# ---- source 真实时间 ----

def test_source_utc_from_cx_picks_newest(tmp_path):
    cx = tmp_path / "cx"
    make_cx(cx, "lg", "2026-12-14T00:00Z", hh="00")
    make_cx(cx, "lg", "2026-12-14T01:00Z", hh="01")
    assert np.source_utc_from_cx("lg", cx) == "2026-12-14T01:00Z"
    assert np.source_utc_from_cx("missing", cx) is None


# ---- 发布器 happy path ----

def test_publish_writes_immutable_and_atomic_pointer(tmp_path):
    csv = write_csv(tmp_path / "names.csv")
    cx = tmp_path / "cx"; make_cx(cx, "lg", "2026-12-14T01:00Z")
    root = tmp_path / "nas"; root.mkdir()
    r = np.publish("lg", csv, root, cx_dir=cx, now=NOW, host="mac")
    assert r["status"] == "published"
    sha = r["sha256"]
    ver_csv = root / "lg" / "by-hash" / sha / "names.csv"
    assert ver_csv.read_text(encoding="utf-8") == HDR + ROW
    pointer = json.loads((root / "lg" / "manifest.json").read_text(encoding="utf-8"))
    assert pointer["sha256"] == sha
    assert pointer["league"] == "lg"
    assert pointer["schema"] == np.SCHEMA
    # source 时间是价格快照真实时间,不是发布时间
    assert pointer["source_utc"] == "2026-12-14T01:00Z"
    assert pointer["published_utc"] == "2026-12-14T02:13:00Z"
    assert pointer["source_utc"] != pointer["published_utc"]
    # 回执写了
    assert list((root / "lg" / "receipts").glob("*.json"))


def test_publish_refuses_without_real_source(tmp_path):
    csv = write_csv(tmp_path / "names.csv")
    root = tmp_path / "nas"; root.mkdir()
    with pytest.raises(np.PublishError):
        np.publish("lg", csv, root, cx_dir=tmp_path / "no-cx", now=NOW)
    assert not (root / "lg").exists()        # 什么都没发布


def test_publish_empty_csv_writes_nothing(tmp_path):
    csv = tmp_path / "names.csv"; csv.write_text(HDR, encoding="utf-8")
    cx = tmp_path / "cx"; make_cx(cx, "lg", "2026-12-14T01:00Z")
    root = tmp_path / "nas"; root.mkdir()
    with pytest.raises(np.PublishError):
        np.publish("lg", csv, root, cx_dir=cx, now=NOW)
    assert not (root / "lg").exists()


# ---- NAS 不可用:保留原有,不抛错 ----

def test_publish_nas_unreachable(tmp_path):
    csv = write_csv(tmp_path / "names.csv")
    cx = tmp_path / "cx"; make_cx(cx, "lg", "2026-12-14T01:00Z")
    r = np.publish("lg", csv, tmp_path / "does-not-exist", cx_dir=cx, now=NOW)
    assert r["status"] == "nas-unreachable"


# ---- 同版去重 ----

def test_publish_same_hash_dedups(tmp_path):
    csv = write_csv(tmp_path / "names.csv")
    cx = tmp_path / "cx"; make_cx(cx, "lg", "2026-12-14T01:00Z")
    root = tmp_path / "nas"; root.mkdir()
    np.publish("lg", csv, root, cx_dir=cx, now=NOW)
    r2 = np.publish("lg", csv, root, cx_dir=cx, now=NOW)
    assert r2["status"] == "same"


# ---- 不降级:比现有更旧的拒绝 ----

def test_publish_rejects_older_source(tmp_path):
    cx = tmp_path / "cx"; make_cx(cx, "lg", "2026-12-14T05:00Z")
    root = tmp_path / "nas"; root.mkdir()
    new_csv = write_csv(tmp_path / "new.csv", ROW)
    np.publish("lg", new_csv, root, cx_dir=cx, now=NOW)        # 新数据先上
    pointer_before = (root / "lg" / "manifest.json").read_text(encoding="utf-8")
    old_csv = write_csv(tmp_path / "old.csv", "Metadata/Items/Currency/Y,,1D,1,3\n")
    r = np.publish("lg", old_csv, root, cx_dir=cx, source_utc="2026-12-14T01:00Z", now=NOW)
    assert r["status"] == "rejected-older"
    # 指针没被动过
    assert (root / "lg" / "manifest.json").read_text(encoding="utf-8") == pointer_before


def test_publish_newer_replaces_pointer_keeps_old_version(tmp_path):
    cx = tmp_path / "cx"
    root = tmp_path / "nas"; root.mkdir()
    c1 = write_csv(tmp_path / "v1.csv", "Metadata/Items/Currency/A,,1D,1,3\n")
    r1 = np.publish("lg", c1, root, source_utc="2026-12-14T01:00Z", now=NOW)
    c2 = write_csv(tmp_path / "v2.csv", "Metadata/Items/Currency/B,,2D,2,4\n")
    r2 = np.publish("lg", c2, root, source_utc="2026-12-14T05:00Z", now=NOW)
    assert r2["status"] == "published"
    # 指针指向新版,旧版目录仍在(不可变)
    assert json.loads((root / "lg" / "manifest.json").read_text())["sha256"] == r2["sha256"]
    assert (root / "lg" / "by-hash" / r1["sha256"] / "names.csv").exists()


# ---- source_utc ISO UTC 解析比较 ----

def test_publish_rejects_older_source_second_format(tmp_path):
    """minute+Z 现有版 vs second+Z 传入版:解析后比较,不按字符串比较。"""
    root = tmp_path / "nas"; root.mkdir()
    new_csv = write_csv(tmp_path / "new.csv", ROW)
    # 现有版 source_utc 用 minute+Z
    np.publish("lg", new_csv, root, source_utc="2026-12-14T05:00Z", now=NOW)
    old_csv = write_csv(tmp_path / "old.csv", "Metadata/Items/Currency/Y,,1D,1,3\n")
    # 传入旧版用 second+Z(字符串 "2026-12-14T01:00:00Z" > "2026-12-14T05:00Z" 按字符串比较是错的)
    r = np.publish("lg", old_csv, root, source_utc="2026-12-14T01:00:00Z", now=NOW)
    assert r["status"] == "rejected-older"


def test_publish_accepts_newer_source_mixed_formats(tmp_path):
    """旧版 minute+Z,新版 second+Z:解析后比较,新版应被接受。"""
    root = tmp_path / "nas"; root.mkdir()
    old_csv = write_csv(tmp_path / "old.csv", "Metadata/Items/Currency/Y,,1D,1,3\n")
    np.publish("lg", old_csv, root, source_utc="2026-12-14T01:00Z", now=NOW)
    new_csv = write_csv(tmp_path / "new.csv", ROW)
    r = np.publish("lg", new_csv, root, source_utc="2026-12-14T05:00:00Z", now=NOW)
    assert r["status"] == "published"


# ---- 消费者:manifest 校验 ----

def test_verify_manifest():
    good = {"schema": np.SCHEMA, "league": "lg", "sha256": "a" * 64}
    assert np.verify_manifest(good, "lg")[0]
    assert not np.verify_manifest(None, "lg")[0]
    assert not np.verify_manifest({**good, "schema": "x"}, "lg")[0]
    assert not np.verify_manifest(good, "other")[0]          # 联赛错误
    assert not np.verify_manifest({**good, "sha256": "short"}, "lg")[0]


def test_hash_relpath_is_fixed():
    sha = "b" * 64
    assert str(np.hash_relpath(sha)) == f"by-hash/{sha}/names.csv"


# ---- 消费者:plan_sync 决策 ----

def _publish_one(tmp_path, src="2026-12-14T01:00Z"):
    root = tmp_path / "nas"; root.mkdir(exist_ok=True)
    csv = write_csv(tmp_path / "names.csv")
    r = np.publish("lg", csv, root, source_utc=src, now=NOW)
    return root, r["sha256"]


def test_plan_sync_apply_when_no_prior(tmp_path):
    root, sha = _publish_one(tmp_path)
    d = np.plan_sync(root, "lg", prior_receipt=None, game_token="v1")
    assert d["decision"] == "apply" and d["sha256"] == sha


def test_plan_sync_skip_when_already_applied_same_game(tmp_path):
    root, sha = _publish_one(tmp_path)
    prior = {"applied": True, "sha256": sha, "game_token": "v1"}
    assert np.plan_sync(root, "lg", prior, "v1")["decision"] == "skip"


def test_plan_sync_reapply_when_game_changed(tmp_path):
    root, sha = _publish_one(tmp_path)
    prior = {"applied": True, "sha256": sha, "game_token": "v1"}
    # 游戏更新过(token 变了):即使 CSV 相同也要重新 apply
    assert np.plan_sync(root, "lg", prior, "v2-patched")["decision"] == "apply"


def test_plan_sync_nas_unreachable_never_falls_back(tmp_path):
    d = np.plan_sync(tmp_path / "nope", "lg", None, "v1")
    assert d["decision"] == "nas-unreachable"


def test_plan_sync_invalid_manifest(tmp_path):
    root = tmp_path / "nas"; (root / "lg").mkdir(parents=True)
    (root / "lg" / "manifest.json").write_text("{not json", encoding="utf-8")
    assert np.plan_sync(root, "lg", None, "v1")["decision"] == "invalid"


# ---- copy≠applied:只有“完成”算 applied ----

def test_is_applied():
    assert np.is_applied("完成")
    for s in ("演练", "跳过", "失败", ""):
        assert not np.is_applied(s)


def test_same_hash_repairs_a_corrupt_nas_payload(tmp_path):
    root, sha = _publish_one(tmp_path)
    csv = tmp_path / "names.csv"
    stored = root / "lg" / np.hash_relpath(sha)
    stored.write_text("corrupt", encoding="utf-8")
    result = np.publish("lg", csv, root, source_utc="2026-12-14T01:00Z", now=NOW)
    assert result["status"] == "published" and stored.read_bytes() == csv.read_bytes()


def test_publish_rejects_invalid_source_time(tmp_path):
    root, _ = _publish_one(tmp_path)
    with pytest.raises(np.PublishError, match="时间无效"):
        np.publish("lg", tmp_path / "names.csv", root, source_utc="not a time")
