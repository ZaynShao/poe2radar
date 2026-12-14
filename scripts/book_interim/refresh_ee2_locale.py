"""繁中局部刷新:以本地新版 EE2 items.ndjson 更新 book 中的 zh / base_zh 字段。

用法(仓库根目录):
  python scripts/book_interim/refresh_ee2_locale.py <items_ndjson_path> <ee2_tag>

  <items_ndjson_path>  本地 EE2 cmn-Hant/items.ndjson 路径(已下载好的新版本)
  <ee2_tag>            对应的 EE2 发布标签(如 v1.0.101),记录进 sources.json

前置条件:
  - data/ref/book/ 存在且完整(已有说明书资料库)
  - data/ref/zh-Hant.json 是最新版(mods zh 从它重新推导)

更新策略:
  - bases.zh / items.zh / gems.zh:在新 items.ndjson 中按 English refName 精确匹配 → 更新
  - uniques.zh:在新 items.ndjson 的 UNIQUE 命名空间按英文名精确匹配 → 更新
  - uniques.base_zh:在新 items.ndjson 的 ITEM 命名空间按底子英文名精确匹配 → 更新
  - mods.zh:从 data/ref/zh-Hant.json 重新推导(zh_stats 英文精确优先,再按 trade ID 精确匹配)
  - 若新数据不存在精确匹配或仅回退英文,保留旧值
  - pools / counts / 其他字段全部不动

做完后:
  - 重新计算 coverage 并保存
  - sources.json 中 ee2 更新为 <ee2_tag>,其余版本不变
  - 重新生成 docs/book/ 下所有程序生成页
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, ".")
from poe2radar.book_build import coverage, over_threshold, zh_by_trade_id, zh_names  # noqa: E402
from poe2radar.book_db import SECTIONS, load_db, save_db  # noqa: E402
from poe2radar.book_render import MANUAL_PAGES, render_all  # noqa: E402

DB_DIR = Path("data/ref/book")
ZH_HANT = Path("data/ref/zh-Hant.json")
PAGES_DIR = Path("docs/book")


def _load_items_ndjson(path: str):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [json.loads(l) for l in lines if l.strip()]


def _translated(text: str) -> bool:
    # EE2 falls back to the English name when a localized string is unavailable.
    return bool(re.search(r"[\u3400-\u9fff]", text or ""))


def _localized_names(rows, namespace):
    return {key: value for key, value in zh_names(rows, namespace).items() if _translated(value)}


def _derive_mod_zh(mod: dict, zh_stats: dict, zh_ids: dict):
    """mods.zh 重推导:zh_stats 英文 trade_text 精确优先,再按 trade ID 精确匹配。
    与 book_build._mod_record 逻辑相同,但使用已存的 trade_text / trade 字段。
    """
    ttext = mod.get("trade_text")
    trade = mod.get("trade") or []
    zh = (zh_stats.get(ttext) or {}).get("zh") if ttext else None
    if not zh:
        zh = next((zh_ids[t]["zh"] for t in trade if (zh_ids.get(t) or {}).get("zh")), None)
    return zh[0][0] if zh else None


def _assert_db_shape(db: dict) -> None:
    """基本断言:资料库结构完整。"""
    for s in SECTIONS:
        assert s in db, f"DB 缺少 {s} 节"
    assert db["bases"], "bases 为空"
    assert db["mods"], "mods 为空"


def refresh(items_ndjson_path: str, ee2_tag: str, repo: Path = Path(".")) -> int:
    db_dir = repo / DB_DIR
    zh_hant_path = repo / ZH_HANT
    pages_dir = repo / PAGES_DIR

    db = load_db(db_dir)
    if db is None:
        print("错误:data/ref/book/ 不存在或不完整,先跑 book refresh 建库。")
        return 2
    _assert_db_shape(db)
    prior_coverage = coverage(db)

    if not zh_hant_path.exists():
        print(f"错误:找不到 {zh_hant_path},先用 python -m poe2radar.zhdata 生成。")
        return 2

    zh_data = json.loads(zh_hant_path.read_text(encoding="utf-8"))
    zh_stats = zh_data["stats"]
    zh_ids = zh_by_trade_id(zh_stats)

    new_lines = _load_items_ndjson(items_ndjson_path)
    zh_item = _localized_names(new_lines, "ITEM")     # refName → zh (装备/通货/底子)
    zh_unique = _localized_names(new_lines, "UNIQUE")  # refName → zh (传奇)
    zh_gem = _localized_names(new_lines, "GEM")        # refName → zh (宝石)

    updated = {"bases": 0, "items": 0, "uniques_zh": 0, "uniques_base_zh": 0, "gems": 0, "mods": 0}

    for name, rec in db["bases"].items():
        if name in zh_item:
            if rec.get("zh") != zh_item[name]:
                rec["zh"] = zh_item[name]
                updated["bases"] += 1
        # else: 新数据无此名 → 保留旧值

    for name, rec in db["items"].items():
        if name in zh_item:
            if rec.get("zh") != zh_item[name]:
                rec["zh"] = zh_item[name]
                updated["items"] += 1

    for name, rec in db["uniques"].items():
        if name in zh_unique:
            if rec.get("zh") != zh_unique[name]:
                rec["zh"] = zh_unique[name]
                updated["uniques_zh"] += 1
        base = rec.get("base")
        if base and base in zh_item:
            if rec.get("base_zh") != zh_item[base]:
                rec["base_zh"] = zh_item[base]
                updated["uniques_base_zh"] += 1

    for name, rec in db["gems"].items():
        if name in zh_gem:
            if rec.get("zh") != zh_gem[name]:
                rec["zh"] = zh_gem[name]
                updated["gems"] += 1

    for mid, rec in db["mods"].items():
        new_zh = _derive_mod_zh(rec, zh_stats, zh_ids)
        # 只在有新值时更新;原无翻译且推导仍无结果时保留 None(不退化)
        if _translated(new_zh) and rec.get("zh") != new_zh:
            rec["zh"] = new_zh
            updated["mods"] += 1

    db["coverage"] = coverage(db)
    if bad := {k: v for k, v in over_threshold(db["coverage"]).items() if v > prior_coverage[k]}:
        print(f"覆盖率超出门槛,未写入:{bad}")
        return 1

    old_sources = db.get("sources") or {}
    new_sources = dict(old_sources)
    new_sources["ee2"] = ee2_tag
    save_db(db, new_sources, db_dir)

    # Only overwrite generated files; do not delete change history or manual docs.
    db["sources"] = new_sources
    for rel, text in render_all(db).items():
        if rel in MANUAL_PAGES:
            continue
        p = pages_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    cov = db["coverage"]
    print(f"updated: {updated}")
    print(f"coverage: { {k: v for k, v in cov.items() if k != 'counts'} }")
    print(f"sources: ee2 {old_sources.get('ee2')} → {ee2_tag}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    sys.exit(refresh(sys.argv[1], sys.argv[2]))
