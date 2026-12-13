import json

import pytest

from poe2radar import pobxml, refbuild
from tests.pob_samples import REF_XML

CODE = pobxml.encode(REF_XML)
OK = dict(url="https://maxroll.gg/poe2/build-guides/x", title="雷霆之杖锐眼", author="某作者",
          game_version="1.0.0", by="claude-browser")


@pytest.mark.parametrize("url", [
    "https://poe.ninja/poe2/builds/conquerorsofwraeclast/character/a/b",
    "https://poe.ninja/api/protected/poe2/builds/abc/search?overview=x",
    "https://pobb.in/abc123/raw",
    "https://pobb.in/abc123/json",
    "https://pobb.in/api/v1/x",
    "https://pobb.in/pob/abc",
])
def test_forbidden_urls(url):
    assert refbuild.forbidden_reason(url)


@pytest.mark.parametrize("url", ["https://pobb.in/abc123", "https://maxroll.gg/poe2/build-guides/x",
                                 "https://poe.ninja/poe2/economy/currency"])
def test_allowed_urls(url):
    assert refbuild.forbidden_reason(url) is None


@pytest.mark.parametrize("url", [
    "https://m.pobb.in/a/raw",
    "https://pobb.in:443/a/raw",
    "https://pobb.in./a/raw",
    "https://user@pobb.in/api/x",
    "https://POBB.IN/a/RAW",
    "https://pobb.in/a/raw/",
    "https://poe.ninja/builds",
    "https://www.poe.ninja/poe2/builds/x",
    "https://poe.ninja/api/x/economy-foo",
    "https://poe.ninja/poe2/api/data/character/x",
])
def test_forbidden_url_variants(url):
    assert refbuild.forbidden_reason(url)


@pytest.mark.parametrize("url", [
    "https://pobb.in/abc123", "https://pobb.in/pobXYZ", "https://maxroll.gg/poe2/build-guides/x",
    "https://poe.ninja/poe2/economy/currency", "https://poe.ninja/poe2/api/economy/exchange/current/overview?league=x",
])
def test_allowed_url_variants(url):
    assert refbuild.forbidden_reason(url) is None


@pytest.mark.parametrize("url", [
    "https://pobb.in[/a/raw",
    "https://pobb.in\\a\\raw",
    "https://pobb.in/a/%72aw",
    "https://pobb.in/a/raw;x",
    "https://poe.ninja/pob/abc",
])
def test_forbidden_url_evasions(url):
    assert refbuild.forbidden_reason(url)


def test_add_writes_and_dedupes(tmp_path):
    rec, new = refbuild.add(CODE, out_dir=tmp_path, today="2026-12-14", **OK)
    assert new and rec["id"] == "2026-12-14-001"
    assert (rec["class"], rec["ascendancy"], rec["main_skill"]) == ("Ranger", "Deadeye", "Lightning Rod")
    assert rec["pob_code"] == CODE and len(rec["sha"]) == 64 and rec["by"] == "claude-browser"
    saved = json.loads((tmp_path / "2026-12-14-001.json").read_text(encoding="utf-8"))
    assert saved == rec
    again, new2 = refbuild.add(CODE + "\n", out_dir=tmp_path, today="2026-12-15", **OK)
    assert not new2 and again["id"] == "2026-12-14-001"
    assert [r["id"] for r in refbuild.list_refs(tmp_path)] == ["2026-12-14-001"]
    assert refbuild.load_ref("2026-12-14-001", tmp_path)["title"] == "雷霆之杖锐眼"
    with pytest.raises(ValueError):
        refbuild.load_ref("2026-01-01-009", tmp_path)


@pytest.mark.parametrize("over", [dict(url="https://pobb.in/x/raw"), dict(url="ftp://x"), dict(title=""),
                                  dict(author=" "), dict(game_version="1.0 beta"), dict(by="robot")])
def test_add_rejects_bad_fields(tmp_path, over):
    with pytest.raises(ValueError):
        refbuild.add(CODE, out_dir=tmp_path, today="2026-12-14", **dict(OK, **over))
    assert not list(tmp_path.glob("*.json"))


def test_add_rejects_broken_code(tmp_path):
    with pytest.raises(ValueError):
        refbuild.add("not-a-pob-code", out_dir=tmp_path, today="2026-12-14", **OK)
