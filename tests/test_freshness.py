import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from poe2radar import freshness as fr

NOW = datetime(2026, 12, 13, 6, 0, tzinfo=timezone.utc)
REPO_ROOT = Path(__file__).resolve().parents[1]


def write(p: Path, text: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def registry(tmp_path, sources):
    write(tmp_path / "data/ref/sources.yaml", yaml.safe_dump({"sources": sources}, allow_unicode=True))


def no_net(url):
    raise AssertionError(f"不该联网:{url}")


def no_git(repo, patterns):
    raise AssertionError(f"不该 ls-remote:{repo}")


def src(**kw):
    base = {"id": "x", "name": "某数据", "used_by": ["a"], "refresh": "刷新办法"}
    base.update(kw)
    return base


# ---------- 登记表本身 ----------

def test_repo_registry_is_valid_and_current_values_readable():
    sources = fr.load_registry(REPO_ROOT / "data/ref/sources.yaml")
    ids = {s["id"] for s in sources}
    assert {"repoe", "coe", "ee2-book", "zh-hant", "neversink", "game-version", "pob2-engine", "trade-meta"} <= ids
    for s in sources:
        if s.get("upstream"):
            assert fr.read_current(s["current"], REPO_ROOT)        # 每条“我们现在用的”都读得到


def test_registry_rejects_missing_fields(tmp_path):
    registry(tmp_path, [src(upstream={"kind": "github_tag", "repo": "a/b"})])     # 缺 current
    with pytest.raises(fr.RegistryError):
        fr.load_registry(tmp_path / "data/ref/sources.yaml")
    registry(tmp_path, [src(current={"value": "1"}, upstream={"kind": "nope"})])
    with pytest.raises(fr.RegistryError):
        fr.load_registry(tmp_path / "data/ref/sources.yaml")
    registry(tmp_path, [src(current={"value": "1"}, upstream={"kind": "local_trade2"}), src(current={"value": "1"},
                                                                                           upstream={"kind": "local_trade2"})])
    with pytest.raises(fr.RegistryError):                                          # id 重复
        fr.load_registry(tmp_path / "data/ref/sources.yaml")


# ---------- 版本比较 ----------

def test_version_key_orders_letter_suffix_and_hotfix():
    assert fr.version_key("1.0.0a") > fr.version_key("1.0.0") > fr.version_key("0.52.0a")
    assert fr.version_key("v0.16.10") > fr.version_key("v0.16.5")
    assert fr.version_key("1.0.1") > fr.version_key("1.0.0 Hotfix 5") > fr.version_key("1.0.0 Hotfix 4")


def test_is_current_modes():
    assert fr.is_current("1.0.0a", {"version": "1.0.0"}, "version")
    assert not fr.is_current("1.0.0", {"version": "1.0.0a"}, "version")
    assert fr.is_current("3a815eba", {"version": "3a815eba0000aaaa"}, "commit")
    assert not fr.is_current("3a815", {"version": "3a815eba0000"}, "commit")      # 太短不算
    assert fr.is_current("abc", {"version": "abc"}, "equal")


# ---------- 上游读取 ----------

def test_github_tag_picks_highest_and_peeled_commit():
    refs = {"refs/tags/v0.16.4": "t4", "refs/tags/v0.16.5": "tagobj", "refs/tags/v0.16.5^{}": "c5",
            "refs/tags/nightly": "n", "refs/tags/v0.9.9": "t9"}
    up = fr.read_upstream({"kind": "github_tag", "repo": "a/b", "match": r"^(v\d.*)$"}, Path("."), no_net,
                          lambda repo, pats: refs)
    assert up == {"version": "v0.16.5", "tag": "v0.16.5", "commit": "c5"}
    up = fr.read_upstream({"kind": "github_tag", "repo": "a/b", "match": r"^poe2-v(\d.*)$"}, Path("."), no_net,
                          lambda repo, pats: {"refs/tags/poe2-v0.2.3": "x", "refs/tags/v0.11.4": "y"})
    assert up["version"] == "0.2.3"


def test_url_text_strip_html_and_pick_max():
    page = b"<li><b>1.0.0</b> Hotfix 4</li><li><b>1.0.0</b>  Hotfix 5</li><li>0.5.5</li>"
    spec = {"kind": "url_text", "url": "u", "strip_html": True, "pick": "max",
            "pattern": r"(\d+\.\d+\.\d+[a-z]?(?:\s+Hotfix\s+\d+)?)"}
    assert fr.read_upstream(spec, Path("."), lambda u: page, no_git)["version"] == "1.0.0 Hotfix 5"


def test_url_json_count():
    body = json.dumps([{"English": []}, {"English": [{"string": "x"}]}, {"English": None}]).encode()
    spec = {"kind": "url_json_count", "url": "u", "field": "English"}
    assert fr.read_upstream(spec, Path("."), lambda u: body, no_git)["version"] == "1"


# ---------- 单条结论 ----------

def check(tmp_path, s, get=no_net, ls=no_git, now=NOW):
    registry(tmp_path, [s])
    return fr.check_all(tmp_path, get=get, ls_remote=ls, now=now)[0]


def test_lagging_source_gets_refresh_action(tmp_path):
    write(tmp_path / "scripts/neversink.ref", "1.0.0a\n")
    r = check(tmp_path, src(current={"text": "scripts/neversink.ref"}, compare="version",
                            upstream={"kind": "github_tag", "repo": "n/f", "match": r"^(\d.*)$"}),
              ls=lambda repo, pats: {"refs/tags/1.0.0a": "a", "refs/tags/1.0.1": "b"})
    assert r["status"] == "落后" and r["current"] == "1.0.0a" and r["upstream"] == "1.0.1"
    assert r["action"] == "刷新办法"


def test_unreachable_upstream_is_visible_not_current(tmp_path):
    def boom(url):
        raise OSError("connection refused")
    r = check(tmp_path, src(current={"value": "1"}, upstream={"kind": "url_text", "url": "u", "pattern": "(.)"}),
              get=boom)
    assert r["status"] == "读取失败" and "connection refused" in r["error"]


def test_waiting_only_while_current_matches(tmp_path):
    s = src(current={"value": "v0.16.5"}, compare="version",
            upstream={"kind": "github_tag", "repo": "e/e", "match": r"^(v\d.*)$"},
            waiting={"while_current": "v0.16.5", "reason": "开服前数据"})
    r = check(tmp_path, s, ls=lambda repo, pats: {"refs/tags/v0.16.5": "c"})
    assert r["status"] == "等上游" and "开服前数据" in r["note"]
    s["current"] = {"value": "v0.17.0"}
    r = check(tmp_path, s, ls=lambda repo, pats: {"refs/tags/v0.17.0": "c"})
    assert r["status"] == "最新"                                        # 我们升级后说明不再成立


def test_lag_is_waiting_for_bundled_engine(tmp_path):
    r = check(tmp_path, src(current={"value": "3a815eba"}, compare="commit", lag_is_waiting="等发布包",
                            upstream={"kind": "github_branch", "repo": "p/b", "branch": "dev"}),
              ls=lambda repo, pats: {"refs/heads/dev": "868135ae474ee4014a32e3bd6a4a1d7a6e1ad4e9"})
    assert r["status"] == "等上游" and "等发布包" in r["note"]


def test_interim_retire_condition(tmp_path):
    s = src(current={"value": "1.0.0.2.8"}, upstream={"kind": "url_text", "url": "ver", "pattern": r"^(\S+)"},
            interim={"what": "翻译是空的", "retire_steps": "退役步骤",
                     "retire_when": {"upstream": {"kind": "url_json_count", "url": "sd", "field": "English"},
                                     "when": "nonzero"}})
    empty = lambda u: b"1.0.0.2.8" if u == "ver" else json.dumps([{"English": []}]).encode()
    r = check(tmp_path, s, get=empty)
    assert r["status"] == "等上游" and "过渡中" in r["note"]
    full = lambda u: b"1.0.0.2.8" if u == "ver" else json.dumps([{"English": [{"s": 1}]}]).encode()
    r = check(tmp_path, s, get=full)
    assert r["status"] == "可退役" and r["action"] == "退役步骤"
    lag = lambda u: b"1.0.0.3.0" if u == "ver" else json.dumps([{"English": [{"s": 1}]}]).encode()
    r = check(tmp_path, s, get=lag)
    assert r["status"] == "落后" and r["action"] == "刷新办法"         # 先刷新,再说退役


def test_age_from_json_glob_and_mac_facts(tmp_path):
    write(tmp_path / "data/prices/l/latest.json", json.dumps({"fetched_at": "2026-12-12T20:00:00Z"}))
    s = src(age={"json_glob": "data/prices/*/latest.json", "key": "fetched_at", "max_hours": 9})
    r = check(tmp_path, s)
    assert r["status"] == "落后" and "10 小时前" in r["current"]
    s = src(age={"mac_fact": "refdata_ok_at", "max_hours": 30})
    assert check(tmp_path, s)["status"] == "无法判断"                  # Mac 还没写过
    fr.write_mac_facts(True, now=NOW - timedelta(hours=2), path=tmp_path / fr.MAC_FACTS)
    assert check(tmp_path, s)["status"] == "最新"
    fr.write_mac_facts(False, now=NOW, path=tmp_path / fr.MAC_FACTS)   # 这轮失败:保留上次成功时间
    facts = json.loads((tmp_path / fr.MAC_FACTS).read_text(encoding="utf-8"))
    assert facts["refdata_ok"] is False and facts["refdata_ok_at"] == "2026-12-13T04:00Z"
    assert check(tmp_path, s, now=NOW + timedelta(hours=40))["status"] == "落后"


def test_unreadable_current_is_flagged(tmp_path):
    r = check(tmp_path, src(current={"json": "missing.json", "key": "v"}, upstream={"kind": "local_trade2"}))
    assert r["status"] == "无法判断" and "读不到" in r["error"]


# ---------- 报告与摘要 ----------

RESULTS = [
    {"id": "a", "name": "NeverSink", "status": "落后", "current": "1.0.0a", "upstream": "1.0.1", "action": "开 PR"},
    {"id": "b", "name": "CoE", "status": "读取失败", "current": "1", "upstream": "-", "error": "URLError"},
    {"id": "c", "name": "EE2", "status": "等上游", "current": "v0.16.5", "upstream": "v0.16.5", "note": "开服前"},
    {"id": "d", "name": "RePoE", "status": "最新", "current": "1.0.0.2.8", "upstream": "1.0.0.2.8"},
]


def test_write_reports_skips_unchanged_until_heartbeat(tmp_path):
    assert fr.write_reports(RESULTS, NOW, "ci", repo=tmp_path)
    md = (tmp_path / fr.REPORT_MD).read_text(encoding="utf-8")
    assert "## 要处理" in md and "怎么办:开 PR" in md and "## 等上游" in md and "| RePoE |" in md
    assert not fr.write_reports(RESULTS, NOW + timedelta(hours=3), "ci", repo=tmp_path)     # 没变不重写
    assert fr.write_reports(RESULTS, NOW + timedelta(hours=21), "ci", repo=tmp_path)        # 心跳
    changed = [dict(RESULTS[0], upstream="1.0.2")] + RESULTS[1:]
    assert fr.write_reports(changed, NOW + timedelta(hours=22), "ci", repo=tmp_path)


def test_digest_section_lists_lagging_and_warns_when_stale(tmp_path):
    fr.write_reports(RESULTS, NOW, "ci", repo=tmp_path)
    s = fr.digest_section(tmp_path / fr.REPORT_JSON, now=NOW + timedelta(hours=1))
    assert "## 数据新鲜度" in s and "NeverSink(落后)" in s and "怎么办:开 PR" in s
    assert "CoE(读取失败)" in s and "等上游跟上 1.0" in s and "EE2" in s and "RePoE" not in s.split("等上游")[0]
    assert "⚠️" not in s
    assert "⚠️ 检查结果停在" in fr.digest_section(tmp_path / fr.REPORT_JSON, now=NOW + timedelta(hours=40))
    assert "还没有检查结果" in fr.digest_section(tmp_path / "nope.json", now=NOW)


def test_digest_uses_freshness_instead_of_old_sections(tmp_path):
    from poe2radar.digest import upstream_sections
    ns = tmp_path / "neversink.md"
    write(ns, "# 上游\n\n- 状态:**待处理** 新版本 9.9\n")
    assert "## 上游更新" in upstream_sections(tmp_path / "none.json", ns, tmp_path / "bw.md")
    fr.write_reports(RESULTS, datetime.now(timezone.utc), "ci", repo=tmp_path)
    s = upstream_sections(tmp_path / fr.REPORT_JSON, ns, tmp_path / "bw.md")
    assert "## 数据新鲜度" in s and "## 上游更新" not in s


def test_multiple_upstreams_take_newest_and_tolerate_one_failure(tmp_path):
    pat = r"(\d+\.\d+\.\d+[a-z]?(?:\s+Hotfix\s+\d+)?)"
    s = src(current={"value": "1.0.0 Hotfix 5"}, compare="version",
            upstream=[{"kind": "url_text", "url": "https://a.example/poe2", "pattern": pat, "pick": "max"},
                      {"kind": "url_text", "url": "https://b.example/hotfixes", "pattern": pat, "pick": "max"}])
    pages = {"https://a.example/poe2": b"1.0.0 Hotfix 5", "https://b.example/hotfixes": b"1.0.0 Hotfix 6 1.0.0 Hotfix 5"}
    r = check(tmp_path, s, get=lambda u: pages[u])
    assert r["status"] == "落后" and r["upstream"] == "1.0.0 Hotfix 6"
    assert "a.example 1.0.0 Hotfix 5" in r["note"] and "b.example 1.0.0 Hotfix 6" in r["note"]

    def one_down(u):                     # 较新的那个站读不到:按另一个判断,并写明谁失败了
        if "b.example" in u:
            raise OSError("down")
        return pages[u]
    r = check(tmp_path, s, get=one_down)
    assert r["status"] == "最新" and "b.example 读取失败" in r["note"]

    r = check(tmp_path, s, get=no_net)   # 都读不到才算读取失败
    assert r["status"] == "读取失败" and "a.example" in r["error"] and "b.example" in r["error"]


def test_multiple_upstreams_require_version_compare(tmp_path):
    registry(tmp_path, [src(current={"value": "1"}, upstream=[{"kind": "local_trade2"}, {"kind": "local_trade2"}])])
    with pytest.raises(fr.RegistryError):
        fr.load_registry(tmp_path / "data/ref/sources.yaml")


def test_game_version_upstreams_ignore_poe1_versions():
    sources = {s["id"]: s for s in fr.load_registry(REPO_ROOT / "data/ref/sources.yaml")}
    page = b"<li>3.27.0 Hotfix 2</li><li>3.28.0</li><h2>1.0.0 Hotfix 6</h2><h2>1.0.0 Hotfix 5</h2><p>0.5.5</p>"
    for spec in sources["game-version"]["upstream"]:
        assert fr.read_upstream(spec, REPO_ROOT, lambda u: page, no_git)["version"] == "1.0.0 Hotfix 6"
