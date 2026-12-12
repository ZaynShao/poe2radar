import pytest

from poe2radar.pricing import (
    confidence,
    dedup_by_account,
    evidence_url,
    listing_to_row,
    step_down,
    summarize,
    verdict,
)

RATES = {"divine": 1.0, "exalted": 1 / 200, "chaos": 1 / 20}
DIV_EX = 200


def fetched(i, amount, currency="exalted", account=None):
    return {"id": f"id{i}", "listing": {
        "indexed": "2026-12-10T10:00:00Z", "fee": 100,
        "price": {"type": "~b/o", "amount": amount, "currency": currency},
        "account": {"name": account or f"acct{i}#0001"}}, "item": {}}


def rows(prices, currency="exalted"):
    return [listing_to_row(fetched(i, p, currency), RATES) for i, p in enumerate(prices)]


def test_listing_to_row_converts_and_rejects_unknown_currency():
    r = listing_to_row(fetched(1, 50), RATES)
    assert r["price_div"] == pytest.approx(0.25) and r["account"] == "acct1#0001"
    assert r["amount"] == 50 and r["currency"] == "exalted"
    assert listing_to_row(fetched(2, 3, "mirror"), RATES) is None
    assert listing_to_row({"id": "x", "listing": {"price": None}}, RATES) is None


def test_dedup_keeps_cheapest_per_account_sorted():
    rs = [listing_to_row(fetched(1, 30, account="a"), RATES),
          listing_to_row(fetched(2, 10, account="a"), RATES),
          listing_to_row(fetched(3, 20, account="b"), RATES)]
    out = dedup_by_account(rs)
    assert [r["id"] for r in out] == ["id2", "id3"]


def test_confidence_bands():
    assert confidence(15, 2.0, False) == "A"
    assert confidence(14, 2.0, False) == "B"
    assert confidence(15, 2.1, False) == "B"
    assert confidence(4, 1.0, False) == "C"
    assert confidence(20, 4.5, False) == "C"
    assert confidence(20, 1.0, True) == "C"


def test_step_down_divine_and_exalted_ranges():
    assert step_down(3.5, DIV_EX) == (3, "divine")
    assert step_down(3.0, DIV_EX) == (2, "divine")          # 正好在台阶上 → 下一档
    assert step_down(1.0, DIV_EX) == (150, "exalted")       # 1 Div = 200 Ex → 150 Ex
    assert step_down(0.25, DIV_EX) == (30, "exalted")       # 50 Ex → 30 Ex
    assert step_down(0.005, DIV_EX) is None                 # 1 Ex 以下没有更低台阶


def test_summarize_with_wall():
    # 去重后价格(Ex):10, 12, 15, 15, 15, 20, 25 ... 共 16 条,15 Ex 堆成墙
    prices = [10, 12, 15, 15, 15, 20, 25, 30, 30, 35, 40, 45, 50, 60, 70, 80]
    s = summarize(rows(prices), min_unit_div=1 / DIV_EX, div_ex=DIV_EX)
    assert s["n_dedup"] == 16
    assert s["ask1"] == pytest.approx(10 / 200) and s["ask3"] == pytest.approx(15 / 200)
    assert s["ask5"] == pytest.approx(15 / 200)
    assert s["wall"] == pytest.approx(15 / 200)
    assert s["qf"] == (10, "exalted")                       # min(ASK3, WALL)=15 Ex → 下一档 10 Ex
    assert s["qf_div"] == pytest.approx(10 / 200)
    assert s["qp_div"] == pytest.approx(15 / 200)
    assert s["disp"] == pytest.approx(1.5)
    assert s["confidence"] == "A" and s["saturated"] is False


def test_summarize_without_wall_and_thin_market():
    s = summarize(rows([100, 200, 300]), min_unit_div=1 / DIV_EX, div_ex=DIV_EX)
    assert s["wall"] is None and s["ask5"] is None and s["disp"] is None
    assert s["qf"] == (1, "divine")                         # ASK3 = 300 Ex = 1.5 Div → 1 Div
    assert s["confidence"] == "C"


def test_summarize_saturated_and_empty():
    s = summarize(rows([1] * 20), min_unit_div=1 / DIV_EX, div_ex=DIV_EX)
    assert s["saturated"] is True and s["confidence"] == "C"
    empty = summarize([], min_unit_div=1 / DIV_EX, div_ex=DIV_EX)
    assert empty["n_dedup"] == 0 and empty["qf"] is None and empty["confidence"] == "C"


def test_acct_top_share_counts_raw_rows():
    rs = [listing_to_row(fetched(i, 10 + i, account="big" if i < 6 else None), RATES) for i in range(10)]
    s = summarize(rs, min_unit_div=1 / DIV_EX, div_ex=DIV_EX)
    assert s["acct_top_share"] == pytest.approx(0.6)


def test_verdict_three_outcomes():
    good = {"confidence": "A", "qf": (10, "exalted"), "qf_div": 0.05}
    assert verdict(good, min_list_div=0.05) == {"verdict": "值得", "price": "10E", "price_div": 0.05,
                                                "reason": "可信度 A"}
    cheap = dict(good, qf=(5, "exalted"), qf_div=0.025)
    v = verdict(cheap, min_list_div=0.05)
    assert v["verdict"] == "不值得" and v["price"] is None
    unsure = dict(good, confidence="C")
    assert verdict(unsure, min_list_div=0.05)["verdict"] == "需人工"
    assert verdict(dict(good, qf=None, qf_div=None), min_list_div=0.05)["verdict"] == "需人工"


def test_evidence_url():
    assert evidence_url("Standard", "AbC123") == "https://www.pathofexile.com/trade2/search/poe2/Standard/AbC123"
    assert evidence_url("Conquerors of Wraeclast", "q") == \
        "https://www.pathofexile.com/trade2/search/poe2/Conquerors%20of%20Wraeclast/q"


from poe2radar.units import unit_values


def test_summarize_records_currency_mix_of_cheapest_ten():
    rs = rows([12] * 8) + [listing_to_row(fetched(100 + i, 1, "chaos"), RATES) for i in range(3)] \
        + [listing_to_row(fetched(200, 50, "divine"), RATES)]
    s = summarize(rs, min_unit_div=1 / DIV_EX, div_ex=DIV_EX)
    assert s["cur_mix"] == {"chaos": 3, "exalted": 7}        # 最便宜 10 条:3 条 1 C(0.05 D)+ 7 条 12 E(0.06 D)


def test_summarize_qf_follows_market_unit_and_verdict_notes_it():
    vals = unit_values(DIV_EX, ex_per_chaos=10)            # C = 0.05 D,比 E 值钱
    s = summarize(rows([40] * 12), min_unit_div=1 / DIV_EX, div_ex=DIV_EX, values=vals)
    assert s["cur_mix"] == {"exalted": 10}
    assert s["qf"] == (30, "exalted") and s["qf_div"] == pytest.approx(0.15)   # 墙 40 E → 主流 E 降一档 30 E
    v = verdict(dict(s, confidence="A"), min_list_div=0.05)
    assert v["price"] == "30E(同档 10/10 标 E)"
    thin = summarize(rows([40] * 3), min_unit_div=1 / DIV_EX, div_ex=DIV_EX, values=vals)
    assert thin["qf"] == (3, "chaos")                        # 参考不足 5 条 → 价值规则选 C:0.2 D = 4 C → 降一档 3 C
