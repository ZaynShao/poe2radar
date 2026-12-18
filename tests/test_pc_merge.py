import csv
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("merge_labels", Path(__file__).parent.parent / "pc" / "merge_labels.py")
merge_labels = importlib.util.module_from_spec(spec)
spec.loader.exec_module(merge_labels)


def test_merge_resolves_english_names(tmp_path):
    labels = tmp_path / "names.csv"
    labels.write_text("metadata_path,english_name,price,price_div,volume\n"
                      "Metadata/Items/Currency/CurrencyRerollRare,,170E,0.17,100\n"
                      ",Gold Ring,40E,0.2,12\n"
                      ",Nope Ring,3D,3,5\n", encoding="utf-8")
    en = tmp_path / "en.csv"
    en.write_text("metadata_path,name,tablet_reference_patched\n"
                  "Metadata/Items/Rings/Ring7,Gold Ring,False\n", encoding="utf-8")
    out = tmp_path / "merged.csv"
    rows, missing = merge_labels.merge(labels, en, out)
    assert missing == ["Nope Ring"]
    got = list(csv.DictReader(out.open(encoding="utf-8")))
    assert got == [{"metadata_path": "Metadata/Items/Currency/CurrencyRerollRare", "price": "170E"},
                   {"metadata_path": "Metadata/Items/Rings/Ring7", "price": "40E"}]


def test_star_goes_in_front_of_the_name(tmp_path):
    # 用户 12-18:★ 放名字最前面,如“★幻影曲刃 物%≈5D”。上游工具的 new_name 列直接给整名(不改上游代码)
    labels = tmp_path / "names.csv"
    labels.write_text("metadata_path,english_name,price,price_div,volume\n"
                      ",Phantom Kris,★物%≈5D,5,20\n"
                      ",Plate Piercer,★,,0\n"
                      ",Honed Dagger,物%≈5D,5,20\n"
                      ",Spectral Kris,★,,0\n", encoding="utf-8")
    en = tmp_path / "en.csv"
    en.write_text("metadata_path,name\nM/Kris4,Phantom Kris\nM/Pierce,Plate Piercer\nM/Honed,Honed Dagger\nM/Kris9,Spectral Kris\n",
                  encoding="utf-8")
    cur = tmp_path / "source.csv"                          # 官方原表(繁中)导出:没有 Spectral Kris 这一行
    cur.write_text("metadata_path,name\nM/Kris4,幻影曲刃\nM/Pierce,穿甲匕首\nM/Honed,砥鋒匕首\n", encoding="utf-8")
    out = tmp_path / "merged.csv"
    merge_labels.merge(labels, en, out, cur, " ")
    got = {r["metadata_path"]: (r["price"], r["new_name"]) for r in csv.DictReader(out.open(encoding="utf-8"))}
    assert got["M/Kris4"] == ("物%≈5D", "★幻影曲刃 物%≈5D")
    assert got["M/Pierce"] == ("", "★穿甲匕首")
    assert got["M/Honed"] == ("物%≈5D", "")                 # 不带 ★ 的照旧接在后面
    assert got["M/Kris9"] == ("★", "")                     # 原表里找不到繁中名:退回旧写法(接在后面),不猜名字
