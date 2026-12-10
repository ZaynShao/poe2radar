"""PC 端:把仓库的 names.csv 合成上游改名脚本能用的价格表。
names.csv 里通货等行已带 metadata_path;白装底子行只有 english_name,这里用游戏英文名字表的导出
(上游 poe2_name_price_patch.py export 的输出,列 metadata_path,name)换成 metadata_path。
用法:python merge_labels.py <names.csv> <english_export.csv> <输出.csv>
"""
import csv
import sys


def merge(labels_path, english_path, out_path):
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
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["metadata_path", "price"])
        w.writeheader()
        w.writerows(rows)
    print(f"合成 {len(rows)} 行;英文名找不到 {len(missing)} 个:{', '.join(missing[:10])}")
    return rows, missing


if __name__ == "__main__":
    merge(*sys.argv[1:4])
