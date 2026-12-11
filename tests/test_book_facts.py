"""真实资料库的关键事实与覆盖率门槛(data/ref/book/ 不存在时跳过,见 docs/book/维护.md)。"""
from pathlib import Path

import pytest
import yaml

from poe2radar.book_build import over_threshold
from poe2radar.book_db import find_base, group_tiers, load_db

REPO = Path(__file__).resolve().parents[1]
DB = load_db(REPO / "data/ref/book")
FACTS = yaml.safe_load((REPO / "tests/fixtures/book_facts.yaml").read_text(encoding="utf-8"))["facts"]
pytestmark = pytest.mark.skipif(DB is None, reason="还没有生成说明书资料库")


def _tiers(f):
    name = find_base(DB, f["base"])
    assert name, f"{f['id']}:找不到底子 {f['base']}"
    pid = DB["bases"][name]["pool"]
    groups = DB["pools"][pid][f["affix"]]
    for exact in (True, False):          # 先找只有这一条词条的组,避免选到“护甲+生命”这类混合词缀
        for group, ids in sorted(groups.items()):
            trade = DB["mods"][ids[0]]["trade"]
            if (trade == [f["trade"]]) if exact else (f["trade"] in trade):
                return group_tiers(DB, pid, f["affix"], group)
    raise AssertionError(f"{f['id']}:{f['base']} 的 {f['affix']} 里没有 {f['trade']}")


@pytest.mark.parametrize("f", FACTS, ids=[f["id"] for f in FACTS])
def test_fact(f):
    k = f["kind"]
    if k == "tiers":
        t = _tiers(f)
        if "count" in f:
            assert len(t) == f["count"]
            assert [t[0]["stats"][0]["min"], t[0]["stats"][0]["max"]] == f["top"] and t[0]["level"] == f["top_level"]
        else:
            x = t[f["tier"] - 1]
            assert [x["stats"][0]["min"], x["stats"][0]["max"]] == f["range"] and x["level"] == f["level"]
    elif k == "trade_id":
        assert any(s["id"] == f["stat"] and f["trade"] in m["trade"] for m in DB["mods"].values() for s in m["stats"])
    elif k == "pool_size":
        p = DB["pools"][DB["bases"][find_base(DB, f["base"])]["pool"]]
        assert (len(p["prefix"]), len(p["suffix"])) == (f["prefix"], f["suffix"])
    elif k == "item":
        it = DB["items"][f["name"]]
        assert it["zh"] == f["zh"] and f["description_contains"] in (it["description"] or "")
    elif k == "weight":
        assert _tiers(f)[f["tier"] - 1]["weight"] == f["weight"]
    else:
        raise AssertionError(f"未知事实类型 {k}")


def test_coverage_within_threshold():
    assert over_threshold(DB["coverage"]) == {}
