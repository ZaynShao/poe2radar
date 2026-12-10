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
