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
    get2 = fake_get({"version.txt": b"0.5.5.11", "?game=poe2": PAGE, "releases/latest": b'{"tag_name": "v0.16.3"}'})
    book.cmd_refresh(repo, get2, fetch=False, today="2026-12-12")
    assert (repo / "docs/book/变更/2026-12-12_0.5.5.10_to_0.5.5.11.md").exists()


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
