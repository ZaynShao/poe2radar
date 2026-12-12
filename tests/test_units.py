import pytest

from poe2radar.units import (amount_div, choose_unit, fmt_amount, fmt_value, majority, mix_note, qf_step,
                             step_below, unit_values, value_unit)

V = unit_values(200)                      # 1 D = 200 E,无 C
VC = unit_values(200, ex_per_chaos=10)    # 1 C = 10 E → C 值 0.05 D,比 E 值钱


def test_unit_values():
    assert V == {"divine": 1.0, "exalted": 1 / 200}
    assert VC["chaos"] == pytest.approx(0.05)


def test_value_unit_prefers_divine_then_more_valuable_small_unit():
    assert value_unit(1.0, VC) == "divine"
    assert value_unit(0.5, VC) == "chaos"           # 10 C,C 比 E 值钱
    assert value_unit(0.5, V) == "exalted"          # 没有 C 汇率就不考虑 C
    assert value_unit(0.03, VC) == "exalted"        # 0.6 C 不满 1 个 → 退到 E(6 E)
    assert value_unit(0.004, VC) is None            # 0.8 E 也不满 1 个


def test_majority_needs_five_and_unique_top():
    assert majority({"exalted": 4, "divine": 1}) == "exalted"
    assert majority({"exalted": 4}) is None                 # 不足 5 条
    assert majority({"exalted": 3, "chaos": 3}) is None     # 平票
    assert majority({"exalted": 6, "mirror": 9}) == "exalted"   # 只算 D/E/C
    assert majority(None) is None


def test_choose_unit_order_prefer_then_market_then_value():
    assert choose_unit(0.5, VC, mix={"exalted": 8, "chaos": 2}) == "exalted"        # 主流 E:100 个,舒服
    assert choose_unit(0.6, VC, mix={"exalted": 8, "chaos": 2}) == "chaos"          # 120 E 超 100 → 价值规则
    assert choose_unit(0.5, VC, mix={"exalted": 3, "chaos": 1}) == "chaos"          # 参考不足 5 条 → 价值规则
    assert choose_unit(0.5, V, mix={"chaos": 9}) == "exalted"                      # 无 C 汇率,主流 C 用不了
    assert choose_unit(3.0, VC, mix={"chaos": 9}) == "chaos"                        # 60 C,舒服
    assert choose_unit(0.5, VC, mix={"chaos": 9}, prefer="exalted") == "exalted"    # 原挂单单位优先
    assert choose_unit(2.0, VC, prefer="exalted") == "divine"                       # 400 E 不舒服 → 价值规则
    assert choose_unit(0.004, V) is None


def test_step_below_and_qf_step_match_old_divine_exalted_behaviour():
    assert step_below(3.5, "divine", V) == (3, "divine")
    assert step_below(3.0, "divine", V) == (2, "divine")
    assert step_below(0.25, "exalted", V) == (30, "exalted")
    assert qf_step(3.5, V) == (3, "divine")
    assert qf_step(1.0, V) == (150, "exalted")      # D 里没有更低台阶 → 换更小的单位
    assert qf_step(0.25, V) == (30, "exalted")
    assert qf_step(0.005, V) is None


def test_qf_step_uses_market_unit():
    assert qf_step(0.5, VC, mix={"exalted": 8, "chaos": 2}) == (70, "exalted")   # 100 E → 70 E
    assert qf_step(0.5, VC) == (7, "chaos")                                       # 价值规则 C:10 C → 7 C


def test_amount_div_and_formats():
    assert amount_div((70, "exalted"), VC) == pytest.approx(0.35)
    assert amount_div([7, "chaos"], VC) == pytest.approx(0.35)                       # json 读回来是 list
    assert fmt_amount((45, "exalted")) == "45E"
    assert fmt_amount((1.5, "divine")) == "1.5D"
    assert fmt_amount([3.0, "chaos"]) == "3C"
    assert fmt_value(12.37, V) == "12.3D"
    assert fmt_value(1.0, V) == "1D"
    assert fmt_value(0.2, V) == "40E"
    assert fmt_value(0.03, V) == "6E"
    assert fmt_value(0.004, V) == "<1E"
    assert fmt_value(0.2, VC) == "4C"
    assert fmt_value(0.5, VC, prefer="exalted") == "100E"
    assert fmt_value(None, V) == "-"


def test_mix_note():
    assert mix_note({"exalted": 8, "divine": 2, "mirror": 5}, "exalted") == "同档 8/10 标 E"
    assert mix_note({"divine": 2}, "exalted") == ""
    assert mix_note(None, "exalted") == ""


def test_fmt_value_no_float_floor_error():
    assert fmt_value(0.011, V) == "2.2E"
    assert fmt_value(0.013, V) == "2.6E"
    assert fmt_value(0.145, V) == "29E"
    assert fmt_value(0.235, V) == "47E"
