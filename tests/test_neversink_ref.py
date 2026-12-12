"""NeverSink 固定版本只写在 scripts/neversink.ref:机器人升级时不碰 workflow 文件(GITHUB_TOKEN 没有 workflows 权限)。"""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_ref_file_is_single_version():
    ref = (ROOT / "scripts/neversink.ref").read_text(encoding="utf-8").strip()
    assert re.fullmatch(r"\d+\.\d+\.\d+[a-z]?", ref), ref


def test_workflows_do_not_pin_version():
    for wf in (ROOT / ".github/workflows").glob("*.yml"):
        text = wf.read_text(encoding="utf-8")
        yaml.safe_load(text)
        assert "NEVERSINK_REF:" not in text, f"{wf.name} 里不应再写 NEVERSINK_REF"


def test_filter_check_runs_when_ref_changes():
    wf = yaml.safe_load((ROOT / ".github/workflows/filter.yml").read_text(encoding="utf-8"))
    on = wf.get("on", wf.get(True))
    assert "scripts/**" in on["pull_request"]["paths"]
    assert "scripts/neversink.ref" in on["push"]["paths"]
