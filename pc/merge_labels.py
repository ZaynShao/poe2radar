"""PC 端:把仓库的 names.csv 合成上游改名脚本能用的价格表。
names.csv 里通货等行已带 metadata_path;白装底子行只有 english_name,这里用游戏英文名字表的导出
(上游 poe2_name_price_patch.py export 的输出,列 metadata_path,name)换成 metadata_path。
带 ★ 的行(用户 12-18:★ 放名字最前面,如“★幻影曲刃 物%≈5D”):给了官方原表的导出(列 metadata_path,name)时,
写上游的 new_name 列 = ★ + 原表名字 + 分隔 + 其余后缀;原表里找不到这一行就退回旧写法(接在名字后面),不猜名字。
用法:python merge_labels.py <names.csv> <english_export.csv> <输出.csv> [<官方原表导出.csv> [<分隔>]]
"""
import csv
import sys


def _star_name(price, zh_name, separator):
    rest = price[1:]
    return "★" + zh_name + (separator + rest if rest else "")


def merge(labels_path, english_path, out_path, current_path=None, separator=" "):
    zh_by_path = {}
    if current_path:
        with open(current_path, encoding="utf-8-sig", newline="") as fh:
            zh_by_path = {r["metadata_path"]: r["name"] for r in csv.DictReader(fh)}
    by_name = {}
    with open(english_path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            by_name.setdefault(r["name"], []).append(r["metadata_path"])
    rows, missing = [], []
    with open(labels_path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("metadata_path"):
                rows.append({"metadata_path": r["metadata_path"], "price": r["price"]})
            elif r.get("english_name"):
                paths = by_name.get(r["english_name"])
                if not paths:
                    missing.append(r["english_name"])
                for p in paths or []:
                    rows.append({"metadata_path": p, "price": r["price"]})
    if current_path:
        for r in rows:
            zh = zh_by_path.get(r["metadata_path"])
            star = r["price"].startswith("★") and zh
            r["new_name"] = _star_name(r["price"], zh, separator) if star else ""
            if star:
                r["price"] = r["price"][1:]
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["metadata_path", "price"] + (["new_name"] if current_path else []))
        w.writeheader()
        w.writerows(rows)
    print(f"合成 {len(rows)} 行;英文名找不到 {len(missing)} 个:{', '.join(missing[:10])}")
    return rows, missing


if __name__ == "__main__":
    merge(*sys.argv[1:6])
