import json

from poe2radar.refdata import NAMES, save_all


class FakeClient:
    def __init__(self):
        self.asked = []

    def data(self, name):
        self.asked.append(name)
        return {"result": [{"id": name, "z": 1, "a": 2}]}


def test_save_all_writes_sorted_json_per_endpoint(tmp_path):
    c = FakeClient()
    counts = save_all(c, tmp_path / "ref")
    assert c.asked == list(NAMES)
    assert counts == {n: 1 for n in NAMES}
    text = (tmp_path / "ref" / "stats.json").read_text(encoding="utf-8")
    assert json.loads(text) == {"result": [{"id": "stats", "z": 1, "a": 2}]}
    assert text.index('"a"') < text.index('"z"')    # sort_keys,保证 diff 稳定
    assert text.endswith("\n")
