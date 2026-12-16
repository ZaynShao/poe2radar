from poe2radar.digest import render_digest, step_label

STATS = {"pseudo.pseudo_increased_movement_speed": "#% increased Movement Speed",
         "pseudo.pseudo_total_elemental_resistance": "+#% total Elemental Resistance"}


def step(key, conf, verdict, price=None, n=16, ask1=0.05, url="https://x/q"):
    return {"step": key, "filters": [{"stat": "pseudo.pseudo_increased_movement_speed", "min": 25}],
            "confidence": conf, "n_dedup": n, "total": n * 3, "ask1": ask1, "evidence_url": url,
            "verdict": {"verdict": verdict, "price": price, "reason": "r"}}


LATEST = {"league": "Standard", "updated": "2026-12-11T02:00:00Z", "div_ex": 200, "templates": {
    "boots-ms-res": {"gate": "active", "gate_reason": "最近 2 轮置信度 A/A", "note": "门槛装", "steps": {
        "base": step("base", "A", "值得", "10 Exalted"),
        "pseudo.pseudo_increased_movement_speed>=30": step("pseudo.pseudo_increased_movement_speed>=30", "C",
                                                           "需人工")}},
    "ring-ele-res": {"gate": "trial", "gate_reason": "样本不足 2 轮(现有 1 轮)", "note": "", "steps": {
        "base": step("base", "B", "值得", "5 Exalted")}},
}}
ANCHOR = {"div_ex": 220, "source": "cx_vwap6h", "ninja_div_ex": 200, "dev": 0.10}


def test_step_label():
    assert step_label("base", [{"stat": "pseudo.pseudo_increased_movement_speed", "min": 25}], STATS) == \
        "≥25% increased Movement Speed"
    assert step_label("pseudo.pseudo_total_elemental_resistance>=60", [], STATS) == \
        "提到 +≥60% total Elemental Resistance"
    assert step_label("unknown.stat>=3", [], STATS) == "提到 unknown.stat ≥ 3"


def test_digest_sections_and_gating():
    md = render_digest("2026-12-11", LATEST, ANCHOR, listings=None, stats=STATS)
    assert "# poe2radar 每日摘要 · 2026-12-11 · Standard" in md
    assert "1 Divine = 220 Exalted" in md and "cx_vwap6h" in md
    assert "⚠️" not in md                                   # 偏差 10% 不超过阈值
    worth = md.split("## 值得卖")[1].split("## ")[0]
    assert "boots-ms-res" in worth and "10 Exalted" in worth and "https://x/q" in worth
    assert "ring-ele-res" not in worth                      # trial 模板不进“值得卖”
    trial = md.split("## 试运行中")[1].split("## ")[0]
    assert "ring-ele-res" in trial and "样本不足" in trial
    assert "需人工" in worth                                # C 档步骤显示为需人工,不给价


def test_digest_warns_on_anchor_deviation_and_lists_my_listings():
    listings = {"ts": "2026-12-11T02:00:00Z", "items": [
        {"id": "L1", "name": "Gale Stride Treerunner Shoes", "price": "20 Exalted", "price_div": 0.1,
         "indexed": "2026-12-10T00:00:00Z"}], "gone_since_last": ["L9"]}
    md = render_digest("2026-12-11", LATEST, dict(ANCHOR, dev=0.2), listings=listings, stats=STATS)
    assert "⚠️" in md
    mine = md.split("## 你的挂单")[1]
    assert "Gale Stride" in mine and "20 Exalted" in mine and "1 件" in mine


def test_digest_shows_reprice_advice_and_x6():
    listings = {"ts": "2026-12-12T02:00:00Z", "gone_since_last": [], "items": [
        {"id": "L1", "name": "Keep", "price": "100 Exalted", "price_div": 0.5, "advice": {"advice": "保持", "reason": "ok"}},
        {"id": "L2", "name": "Lower", "price": "3 Divine", "price_div": 3,
         "advice": {"advice": "降价", "target": "0.8 Div", "reason": "高于耐心价", "evidence_url": "https://x"}}]}
    x6 = {"QF": {"n": 12, "24h": [6, 12], "72h": [8, 12]}, "QP": {"n": 1, "24h": [0, 1], "72h": [0, 1]},
          "更高": {"n": 0, "24h": [0, 0], "72h": [0, 0]}, "judgement": "通过:定价可信"}
    md = render_digest("2026-12-12", LATEST, ANCHOR, listings=listings, stats=STATS, x6=x6)
    mine = md.split("## 你的挂单")[1].split("## X6")[0]
    assert mine.index("Lower") < mine.index("Keep")              # 要动的排前面
    assert "| 降价 | 0.8 Div | 高于耐心价 | [链接](https://x) |" in mine
    x = md.split("## X6 定价验收")[1]
    assert "6/12(50%)" in x and "8/12(67%)" in x and "通过:定价可信" in x
    assert "## 查价工具" in md


def test_book_watch_section(tmp_path):
    from poe2radar.digest import book_watch_section
    p = tmp_path / "book-watch.md"
    assert book_watch_section(p) == ""
    p.write_text("# 说明书数据源更新\n\n- 状态:**待处理**(Duet 按 docs/book/维护.md 更新说明书)\n\n- repoe:0.5.5.10 → 0.5.6.0\n",
                 encoding="utf-8")
    s = book_watch_section(p)
    assert s.startswith("\n## 说明书数据源有更新") and "0.5.6.0" in s and "维护.md" in s
    p.write_text("# 说明书数据源更新\n\n- 状态:已处理\n", encoding="utf-8")
    assert book_watch_section(p) == ""


def test_kb_section(tmp_path):
    import yaml
    from poe2radar.digest import kb_section
    nogv = tmp_path / "none.json"
    assert kb_section(tmp_path, nogv, tmp_path) == ""
    (tmp_path / "e.yaml").write_text(yaml.safe_dump({"entries": [
        {"id": "KN-0001", "status": "可能过期", "claim": "A"}, {"id": "KN-0002", "status": "有效", "claim": "B"}]},
        allow_unicode=True), encoding="utf-8")
    s = kb_section(tmp_path, nogv, tmp_path)
    assert "知识库有 1 条可能过期" in s and "KN-0001" in s and "KN-0002" not in s.split("可能过期")[1].split("##")[0]
    assert "无法判断版本落后" in s and "none.json" in s               # 没记当前游戏版本:提醒,而不是静默


def test_main_without_samples_writes_placeholder(tmp_path, monkeypatch):
    import json
    from poe2radar import digest
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data/ref").mkdir(parents=True)
    (tmp_path / "data/ref/leagues.json").write_text(json.dumps({"result": [
        {"id": "Conquerors of Wraeclast", "realm": "poe2", "text": "Conquerors of Wraeclast"}]}), encoding="utf-8")
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports/book-watch.md").write_text("# 说明书数据源更新\n\n- 状态:**待处理**\n", encoding="utf-8")
    assert digest.main(["--date", "2026-12-12", "--out", "out"]) == 0
    md = (tmp_path / "out/2026-12-12.md").read_text(encoding="utf-8")
    assert "Conquerors of Wraeclast" in md and "还没有抽样数据" in md and "说明书数据源有更新" in md


def test_kb_section_lists_version_lag(tmp_path):
    import json
    import yaml
    from poe2radar.digest import kb_section
    (tmp_path / "e.yaml").write_text(yaml.safe_dump({"entries": [
        {"id": "KN-0001", "status": "有效", "claim": "A", "game_version": "0.5.5", "applies_to": ["qa"]},
        {"id": "KN-0002", "status": "有效", "claim": "B", "game_version": "1.0.0", "applies_to": ["qa"]}]},
        allow_unicode=True), encoding="utf-8")
    gv = tmp_path / "game_version.json"
    gv.write_text(json.dumps({"version": "1.0.0"}), encoding="utf-8")
    s = kb_section(tmp_path, gv, tmp_path)
    assert "1 条结论的游戏版本与当前游戏版本(1.0.0)不同,需复核" in s and "KN-0001" in s and "KN-0002" not in s


def test_kb_section_lists_idle(tmp_path):
    import json
    import yaml
    from poe2radar.digest import kb_section
    (tmp_path / "kb").mkdir()
    (tmp_path / "kb/e.yaml").write_text(yaml.safe_dump({"entries": [
        {"id": "KN-0001", "status": "有效", "claim": "鞋子移速是门槛" * 5, "game_version": "1.0.0", "applies_to": ["templates"]},
        {"id": "KN-0002", "status": "有效", "claim": "被引用", "game_version": "1.0.0", "applies_to": ["templates"]},
        {"id": "KN-0003", "status": "有效", "claim": "只问答", "game_version": "1.0.0", "applies_to": ["qa"]}]},
        allow_unicode=True), encoding="utf-8")
    (tmp_path / "strategy").mkdir()
    (tmp_path / "strategy/templates.yaml").write_text("# KN-0002\n", encoding="utf-8")
    gv = tmp_path / "game_version.json"
    gv.write_text(json.dumps({"version": "1.0.0"}), encoding="utf-8")
    s = kb_section(tmp_path / "kb", gv, tmp_path)
    assert "1 条知识闲置" in s and "KN-0001" in s and "KN-0002" not in s and "KN-0003" not in s
    assert "鞋子移速是门槛" in s and ("鞋子移速是门槛" * 5) not in s                   # 只列结论开头
    (tmp_path / "strategy/templates.yaml").write_text("# KN-0001 KN-0002\n", encoding="utf-8")
    assert kb_section(tmp_path / "kb", gv, tmp_path) == ""                        # 没有闲置就不出这一段


def test_placeholder_includes_neversink_section(tmp_path, monkeypatch):
    import json
    from poe2radar import digest
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data/ref").mkdir(parents=True)
    (tmp_path / "data/ref/leagues.json").write_text(json.dumps({"result": [
        {"id": "Conquerors of Wraeclast", "realm": "poe2", "text": "Conquerors of Wraeclast"}]}), encoding="utf-8")
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports/neversink.md").write_text("# 上游\n\n- 状态:**待处理** 新版本 9.9\n", encoding="utf-8")
    assert digest.main(["--date", "2026-12-12", "--out", "out"]) == 0
    md = (tmp_path / "out/2026-12-12.md").read_text(encoding="utf-8")
    assert "还没有抽样数据" in md and "## 上游更新" in md and "新版本 9.9" in md


def test_digest_reference_numbers_use_units_and_show_chaos_rate():
    latest = dict(LATEST, unit_div={"divine": 1.0, "exalted": 1 / 200, "chaos": 1 / 20})
    md = render_digest("2026-12-11", latest, dict(ANCHOR, ex_per_chaos=10, chaos_source="cx_vwap6h"),
                       listings=None, stats=STATS)
    assert "1 Chaos = 10 Exalted" in md
    trial = md.split("## 试运行中")[1].split("## ")[0]
    assert "/ 1C |" in trial                                  # ask1 0.05 D = 1 C


from poe2radar.digest import trend_section


def test_trend_section_alerts_on_15_percent_drop():
    md = trend_section({"24h": {"exalted": -0.18, "chaos": -0.05}, "3d": {"exalted": None, "chaos": None}})
    assert "## 通货走势" in md
    assert "| E(崇高石) | -18% | 数据不足 |" in md
    assert "| C(混沌石) | -5% | 数据不足 |" in md
    assert "E 24 小时 -18%,收到的 E 尽早换成 D" in md
    assert "C 24 小时" not in md


def test_trend_section_without_data():
    md = trend_section({})
    assert "| E(崇高石) | 数据不足 | 数据不足 |" in md and "⚠️" not in md


def test_digest_missing_chaos_line_follows_values():
    md = render_digest("2026-12-11", LATEST, ANCHOR, listings=None, stats=STATS)
    assert "缺 C 汇率" in md
    latest = dict(LATEST, unit_div={"divine": 1.0, "exalted": 1 / 200, "chaos": 1 / 20})
    md = render_digest("2026-12-11", latest, ANCHOR, listings=None, stats=STATS)
    assert "缺 C 汇率" not in md


def test_digest_shows_failed_last_round():
    lr = {"ts": "2026-12-12T08:05:00Z", "results": 3, "errors": [{"template": "bad", "step": "base", "error": "HTTP 400"}],
          "stopped": "NetworkError: URLError: EOF occurred in violation of protocol"}
    md = render_digest("2026-12-12", dict(LATEST, last_round=lr), ANCHOR, listings=None, stats=STATS)
    sec = md.split("## 本轮抽样")[1].split("## ")[0]
    assert "⚠️" in sec and "失败" in sec and "NetworkError" in sec and "2026-12-12T08:05:00Z" in sec
    assert "完成 3 步" in sec and "bad" in sec


def test_digest_shows_ok_last_round_and_tolerates_missing():
    ok = {"ts": "2026-12-12T02:05:00Z", "results": 68, "errors": [], "stopped": None}
    sec = render_digest("2026-12-12", dict(LATEST, last_round=ok), ANCHOR, None, STATS).split("## 本轮抽样")[1].split("## ")[0]
    assert "完成 68 步" in sec and "⚠️" not in sec
    assert "## 本轮抽样" not in render_digest("2026-12-12", LATEST, ANCHOR, None, STATS)


def test_placeholder_shows_failed_round_for_new_league(tmp_path, monkeypatch):
    import json as _json
    from poe2radar.digest import main
    from poe2radar.sample import record_failed_round
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data" / "ref").mkdir(parents=True)
    (tmp_path / "data" / "ref" / "leagues.json").write_text(_json.dumps({"result": [{"id": "Standard"}]}))
    record_failed_round("Standard", tmp_path / "data" / "templates", "准备阶段失败 RuntimeError: 没有 Div:Ex",
                        ts="2026-12-11T14:05:00Z")
    assert main(["--date", "2026-12-11"]) == 0
    md = (tmp_path / "reports" / "digest" / "2026-12-11.md").read_text()
    assert "还没有抽样数据" in md and "⚠️" in md and "没有 Div:Ex" in md


def test_last_round_section_says_capped_round_stopped_on_purpose():
    from poe2radar.digest import last_round_section
    text = "\n".join(last_round_section({"ts": "2026-12-15T02:05:00Z", "results": 8, "stopped": None, "errors": [],
                                         "capped": True, "requests": 24}))
    assert "主动停" in text and "24 次请求" in text and "8 步" in text
    assert "⚠️" not in text and "无中断" not in text


def test_last_round_section_keeps_warning_for_rate_limited_round():
    from poe2radar.digest import last_round_section
    text = "\n".join(last_round_section({"ts": "2026-12-14T14:05:56Z", "results": 13, "errors": [], "capped": False,
                                         "stopped": "RateLimitHit: HTTP 429,Retry-After=600"}))
    assert "⚠️" in text and "RateLimitHit" in text and "主动停" not in text
