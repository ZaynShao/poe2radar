"""速查页(docs/guides/*.html):页面自包含;页面里的搜索正则对着繁中对照表检查没写坏。

正则块写法见 docs/guides/README.md:
  <code class="rx" data-max="250" data-targets="英文词缀A||英文词缀B;;英文词缀C">"甲|乙" "丙"</code>
引号分出的每一段对应 data-targets 里用 ;; 分开的一组;组内每条英文词缀的每种繁中写法都必须被那一段命中。
"""
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUIDES = sorted((ROOT / "docs" / "guides").glob("*.html"))
_ZH = json.loads((ROOT / "data/ref/zh-Hant.json").read_text(encoding="utf-8"))


def _variants(ref):
    """这条英文词缀的全部正向繁中写法(对照表里同一条英文可能有两三种写法)。"""
    for table in (_ZH["stats"], _ZH["stats_multi"]):
        if ref in table:
            v = table[ref]
            return [t for t, neg in (v["zh"] if isinstance(v, dict) else v) if not neg]
    return []


class _RxBlocks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.blocks, self._cur, self.external = [], None, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "code" and "rx" in (a.get("class") or "").split():
            self._cur = {"attrs": a, "text": ""}
        if tag in ("script", "img", "iframe") and a.get("src") or tag == "link":
            self.external.append((tag, a.get("src") or a.get("href")))

    def handle_data(self, data):
        if self._cur is not None:
            self._cur["text"] += data

    def handle_endtag(self, tag):
        if tag == "code" and self._cur is not None:
            self.blocks.append(self._cur)
            self._cur = None


def _parse(path):
    p = _RxBlocks()
    p.feed(path.read_text(encoding="utf-8"))
    return p


_BLOCKS = [(g.name, i, b) for g in GUIDES for i, b in enumerate(_parse(g).blocks)]


@pytest.mark.parametrize("guide", GUIDES, ids=lambda g: g.name)
def test_guide_is_self_contained(guide):
    assert _parse(guide).external == []


@pytest.mark.parametrize("name,idx,block", _BLOCKS, ids=[f"{n}#{i}" for n, i, _ in _BLOCKS])
def test_guide_regex_matches_every_zh_variant(name, idx, block):
    text = block["text"].strip()
    assert len(text) <= int(block["attrs"]["data-max"]), (name, len(text))
    groups = re.findall(r'"([^"]*)"', text)
    targets = [[r for r in g.split("||") if r] for g in block["attrs"]["data-targets"].split(";;")]
    assert len(groups) == len(targets), (name, idx, "引号段数和 data-targets 组数不一致")
    for group, refs in zip(groups, targets):
        rx = re.compile(group)
        for ref in refs:
            variants = _variants(ref)
            assert variants, (name, ref, "繁中对照表里没有这条英文词缀")
            for t in variants:
                # 游戏里数字两边有没有空格不确定,三种写法都要命中
                for shown in (t.replace("#", "1"), t.replace("#", " 1 "), t.replace("#", "25")):
                    assert any(rx.search(line) for line in shown.split("\n")), (name, group, ref, shown)
