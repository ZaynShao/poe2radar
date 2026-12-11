import json
from pathlib import Path

from poe2radar import book, book_fetch
from tests.book_fixtures import tiny_src

PAGE = b"<script src=\"json/poe2/main/poec_data.json?v=1781640702\"></script>"


def fake_get(responses):
    def get(url):
        for k, v in responses.items():
            if url.endswith(k) or k in url:
                return v
        raise AssertionError(url)
    return get


def test_latest_versions():
    get = fake_get({"version.txt": b"0.5.5.10\n", "?game=poe2": PAGE,
                    "releases/latest": b'{"tag_name": "v0.16.3"}'})
    assert book_fetch.latest_versions(get) == {"repoe": "0.5.5.10", "coe": "1781640702", "ee2": "v0.16.3"}


def test_changed():
    assert book_fetch.changed({"repoe": "a", "coe": "1"}, {"repoe": "b", "coe": "1", "ee2": "v1"}) == \
        {"repoe": ("a", "b"), "ee2": (None, "v1")}


def _boom_coe(url):
    if "craftofexile" in url:
        raise OSError("down")
    return fake_get({"version.txt": b"0.5.5.10", "releases/latest": b'{"tag_name": "v0.16.3"}'})(url)


def test_trade2_version_canonical(tmp_path):
    ref = tmp_path
    a = {"result": [{"id": "x", "entries": [{"t": 1}, {"t": 2}]}, {"id": "a", "entries": []}]}
    b = {"result": [{"id": "a", "entries": []}, {"id": "x", "entries": [{"t": 2}, {"t": 1}]}]}
    (ref / "stats.json").write_text("{}", encoding="utf-8")
    (ref / "items.json").write_text(json.dumps(a), encoding="utf-8")
    v1 = book_fetch.trade2_version(ref)
    (ref / "items.json").write_text(json.dumps(b), encoding="utf-8")
    assert book_fetch.trade2_version(ref) == v1
    b["result"][0]["entries"].append({"t": 3})
    (ref / "items.json").write_text(json.dumps(b), encoding="utf-8")
    assert book_fetch.trade2_version(ref) != v1


def test_latest_versions_tolerates_failures():
    v = book_fetch.latest_versions(_boom_coe)
    assert v["coe"] is None and v["repoe"] == "0.5.5.10" and v["ee2"] == "v0.16.3"


def test_check_unreadable_source_is_unchanged(tmp_path, capsys):
    repo = _repo(tmp_path)
    get = fake_get({"version.txt": b"0.5.5.10", "?game=poe2": PAGE, "releases/latest": b'{"tag_name": "v0.16.3"}'})
    book.cmd_refresh(repo, get, fetch=False, today="2026-12-11")
    assert book.cmd_check(repo, repo / "reports/r.md", _boom_coe) == {}
    assert "coe 读取失败" in capsys.readouterr().out
    assert book.cmd_refresh(repo, _boom_coe, fetch=False, today="2026-12-12") == 2


def test_refresh_no_change_writes_no_page_and_keeps_existing(tmp_path):
    repo = _repo(tmp_path)
    get = fake_get({"version.txt": b"0.5.5.10", "?game=poe2": PAGE, "releases/latest": b'{"tag_name": "v0.16.3"}'})
    book.cmd_refresh(repo, get, fetch=False, today="2026-12-11")
    book.cmd_refresh(repo, get, fetch=False, today="2026-12-11")
    assert not (repo / "docs/book/变更").exists() or not list((repo / "docs/book/变更").glob("*"))
    d = repo / "docs/book/变更"
    d.mkdir(parents=True, exist_ok=True)
    (d / "real.md").write_text("真", encoding="utf-8")
    book.cmd_refresh(repo, get, fetch=False, today="2026-12-11")
    assert (d / "real.md").read_text(encoding="utf-8") == "真" and len(list(d.glob("*"))) == 1


def test_refresh_coe_only_change_names_page_after_coe(tmp_path):
    repo = _repo(tmp_path)
    get = fake_get({"version.txt": b"0.5.5.10", "?game=poe2": PAGE, "releases/latest": b'{"tag_name": "v0.16.3"}'})
    book.cmd_refresh(repo, get, fetch=False, today="2026-12-11")
    _tweak_mods(repo)
    get2 = fake_get({"version.txt": b"0.5.5.10", "?game=poe2": PAGE.replace(b"1781640702", b"1790000000"),
                     "releases/latest": b'{"tag_name": "v0.16.3"}'})
    book.cmd_refresh(repo, get2, fetch=False, today="2026-12-12")
    names = [x.name for x in (repo / "docs/book/变更").glob("*.md")]
    assert any(n.startswith("2026-12-12_coe") for n in names), names


def _tweak_mods(repo):
    p = repo / "vendor/book/repoe/mods.json"
    m = json.loads(p.read_text(encoding="utf-8"))
    m["IncreasedLife1"]["stats"][0]["max"] = 18
    p.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")


def _repo(tmp_path: Path) -> Path:
    src = tiny_src()
    ref = tmp_path / "data/ref"
    ref.mkdir(parents=True)
    (ref / "items.json").write_text(json.dumps(src["trade_items"]), encoding="utf-8")
    (ref / "stats.json").write_text("{}", encoding="utf-8")
    (ref / "zh-Hant.json").write_text(json.dumps({"stats": src["zh_stats"]}, ensure_ascii=False), encoding="utf-8")
    v = tmp_path / "vendor/book"
    (v / "repoe").mkdir(parents=True)
    (v / "coe").mkdir()
    (v / "ee2").mkdir()
    for name, key in (("base_items.json", "base_items"), ("mods.json", "mods"), ("mods_by_base.json", "mods_by_base"),
                      ("skill_gems.json", "skill_gems"), ("stat_descriptions.json", "stat_desc")):
        (v / "repoe" / name).write_text(json.dumps(src[key], ensure_ascii=False), encoding="utf-8")
    (v / "coe/poec_data.json").write_text("poecd=" + json.dumps(src["coe"]), encoding="utf-8")
    (v / "ee2/zh_items.ndjson").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in src["ee2_zh"]),
                                           encoding="utf-8")
    return tmp_path


def test_load_sources(tmp_path):
    src = book_fetch.load_sources(_repo(tmp_path) / "vendor/book", tmp_path)
    assert src["coe"] == tiny_src()["coe"] and src["zh_stats"] == tiny_src()["zh_stats"]


def test_refresh_no_fetch_writes_db_pages_and_diff(tmp_path):
    repo = _repo(tmp_path)
    (repo / "docs/book").mkdir(parents=True)
    (repo / "docs/book/机制.md").write_text("人工", encoding="utf-8")
    get = fake_get({"version.txt": b"0.5.5.10", "?game=poe2": PAGE, "releases/latest": b'{"tag_name": "v0.16.3"}'})
    assert book.cmd_refresh(repo, get, fetch=False, today="2026-12-11") == 1     # 合成数据 mods_no_zh 超门槛 → 返回 1
    assert (repo / "data/ref/book/mods.json").exists()
    s = json.loads((repo / "data/ref/book/sources.json").read_text(encoding="utf-8"))
    assert s["repoe"] == "0.5.5.10" and s["trade2"] == book_fetch.trade2_version(repo / "data/ref")
    assert (repo / "docs/book/装备/Body Armour.md").exists()
    assert (repo / "docs/book/机制.md").read_text(encoding="utf-8") == "人工"
    assert not (repo / "docs/book/变更").exists()             # 第一次没有旧版,不写变更页
    _tweak_mods(repo)
    get2 = fake_get({"version.txt": b"0.5.5.11", "?game=poe2": PAGE, "releases/latest": b'{"tag_name": "v0.16.3"}'})
    book.cmd_refresh(repo, get2, fetch=False, today="2026-12-12")
    assert (repo / "docs/book/变更/2026-12-12_repoe-0.5.5.10→0.5.5.11.md").exists()


def test_check_and_report(tmp_path):
    repo = _repo(tmp_path)
    report = repo / "reports/book-watch.md"
    get = fake_get({"version.txt": b"0.5.5.10", "?game=poe2": PAGE, "releases/latest": b'{"tag_name": "v0.16.3"}'})
    changes = book.cmd_check(repo, report, get)                      # 还没有 sources.json → 全部算变化
    assert "repoe" in changes and "待处理" in report.read_text(encoding="utf-8")
    book.cmd_refresh(repo, get, fetch=False, today="2026-12-11")
    assert book.cmd_check(repo, report, get) == {}
    assert "已处理" in report.read_text(encoding="utf-8")


def test_check_without_report_file_stays_silent(tmp_path):
    repo = _repo(tmp_path)
    get = fake_get({"version.txt": b"0.5.5.10", "?game=poe2": PAGE, "releases/latest": b'{"tag_name": "v0.16.3"}'})
    book.cmd_refresh(repo, get, fetch=False, today="2026-12-11")
    report = repo / "reports/book-watch.md"
    assert book.cmd_check(repo, report, get) == {} and not report.exists()


def test_refresh_writes_full_change_keys_json_and_keeps_it(tmp_path, monkeypatch):
    from poe2radar import book_diff
    monkeypatch.setattr(book_diff, "LIST_MAX", 0)     # md 一条都不列,只能靠 JSON 拿全清单
    repo = _repo(tmp_path)
    get = fake_get({"version.txt": b"0.5.5.10", "?game=poe2": PAGE, "releases/latest": b'{"tag_name": "v0.16.3"}'})
    book.cmd_refresh(repo, get, fetch=False, today="2026-12-11")
    _tweak_mods(repo)
    get2 = fake_get({"version.txt": b"0.5.5.11", "?game=poe2": PAGE, "releases/latest": b'{"tag_name": "v0.16.3"}'})
    book.cmd_refresh(repo, get2, fetch=False, today="2026-12-12")
    d = repo / "docs/book/变更"
    side = d / "2026-12-12_repoe-0.5.5.10→0.5.5.11.json"
    keys = json.loads(side.read_text(encoding="utf-8"))
    assert "IncreasedLife1" in keys and keys == sorted(keys)
    md = (d / "2026-12-12_repoe-0.5.5.10→0.5.5.11.md").read_text(encoding="utf-8")
    assert "IncreasedLife1" not in md
    # 无变化的再刷新不能把 JSON 清掉
    book.cmd_refresh(repo, get2, fetch=False, today="2026-12-13")
    assert side.exists()
