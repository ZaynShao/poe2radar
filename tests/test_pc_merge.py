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
