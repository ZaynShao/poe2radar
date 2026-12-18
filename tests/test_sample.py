import json

from poe2radar.sample import build_query, pick_trade_league, rates_from_ninja, run, sample_step
from poe2radar.templates import expand_steps
from poe2radar.trade import RateLimitHit

T = {
    "id": "boots-ms-res", "status": "trial", "category": "armour.boots", "rarity": "rare",
    "exclude_corrupted": True, "ilvl_min": 82, "base_type": "Treerunner Shoes",
    "require": [{"stat": "pseudo.pseudo_increased_movement_speed", "min": 25}],
    "ladder": {"pseudo.pseudo_increased_movement_speed": [30]},
    "evidence": [{"source": "s", "date": "2026-12-10", "claim": "c"}],
}
RATES = {"divine": 1.0, "exalted": 1 / 200}


def test_build_query_structure():
    q = build_query(T, expand_steps(T)[1])
    assert q["sort"] == {"price": "asc"}
    qq = q["query"]
    assert qq["status"] == {"option": "securable"}
    assert qq["type"] == "Treerunner Shoes"
    assert qq["stats"] == [{"type": "and", "filters": [
        {"id": "pseudo.pseudo_increased_movement_speed", "value": {"min": 30}}]}]
    tf = qq["filters"]["type_filters"]["filters"]
    assert tf == {"category": {"option": "armour.boots"}, "rarity": {"option": "rare"}, "ilvl": {"min": 82}}
    assert qq["filters"]["misc_filters"] == {"filters": {"corrupted": {"option": "false"}}}


def test_build_query_minimal_has_no_optional_parts():
    t = {k: v for k, v in T.items() if k not in ("ilvl_min", "base_type", "exclude_corrupted")}
    qq = build_query(t, expand_steps(t)[0], status="any")["query"]
    assert "type" not in qq and "misc_filters" not in qq["filters"]
    assert "ilvl" not in qq["filters"]["type_filters"]["filters"]
    assert qq["status"] == {"option": "any"}


class FakeClient:
    def __init__(self, n=16, fail_after=None):
        self.n, self.fail_after, self.calls = n, fail_after, []

    def search(self, league, query):
        self.calls.append(("search", league))
        if self.fail_after is not None and len([c for c in self.calls if c[0] == "search"]) > self.fail_after:
            raise RateLimitHit("测试:受限")
        return {"id": f"Q{len(self.calls)}", "total": self.n, "result": [f"id{i}" for i in range(self.n)]}

    def fetch(self, ids, query_id):
        self.calls.append(("fetch", len(ids)))
        return {"result": [{"id": i, "listing": {
            "price": {"amount": 10 + int(i[2:]), "currency": "exalted"},
            "account": {"name": f"a{i}"}, "indexed": "2026-12-10T00:00:00Z", "fee": 50}} for i in ids]}


def test_sample_step_does_one_search_two_fetches():
    c = FakeClient(n=25)
    r = sample_step(c, "Standard", T, expand_steps(T)[0], RATES, div_ex=200, ts="2026-12-11T00:00:00Z")
    assert [x[0] for x in c.calls] == ["search", "fetch", "fetch"]
    assert [x[1] for x in c.calls if x[0] == "fetch"] == [10, 10]
    assert r["template"] == "boots-ms-res" and r["step"] == "base" and r["total"] == 25
    assert r["n_dedup"] == 20 and r["confidence"] in ("A", "B")
    assert r["evidence_url"].endswith("/Standard/Q1")
    assert r["fees"] == [50] * 20


def test_run_writes_round_and_latest_and_stops_on_rate_limit(tmp_path):
    c = FakeClient(n=16, fail_after=1)                     # 第 2 次 search(第二个模板)受限
    s = run("Standard", [T, dict(T, id="boots-2")], c, RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-11T02:00:00Z")
    assert s["stopped"].startswith("RateLimitHit") and s["results"] == 1
    day = json.loads((tmp_path / "standard" / "2026-12-11.json").read_text())
    assert len(day["rounds"]) == 1 and day["rounds"][0]["stopped"].startswith("RateLimitHit")
    latest = json.loads((tmp_path / "standard" / "latest.json").read_text())
    t = latest["templates"]["boots-ms-res"]
    assert t["gate"] == "trial" and "base" in t["steps"]
    assert t["steps"]["base"]["verdict"]["verdict"] in ("值得", "不值得", "需人工")


def test_gate_becomes_active_after_two_good_rounds(tmp_path):
    for hour in ("02", "08"):
        run("Standard", [T], FakeClient(n=16), RATES, div_ex=200, out_dir=tmp_path,
            ts=f"2026-12-11T{hour}:00:00Z")
    latest = json.loads((tmp_path / "standard" / "latest.json").read_text())
    assert latest["templates"]["boots-ms-res"]["gate"] == "active"
    day = json.loads((tmp_path / "standard" / "2026-12-11.json").read_text())
    assert len(day["rounds"]) == 2


def test_retired_templates_are_skipped(tmp_path):
    c = FakeClient()
    run("Standard", [dict(T, status="retired")], c, RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-11T02:00:00Z")
    assert c.calls == []


def test_pick_trade_league_and_rates():
    leagues = {"result": [{"id": "Standard", "realm": "poe2"}, {"id": "Hardcore", "realm": "poe2"},
                          {"id": "Conquerors of Wraeclast", "realm": "poe2"}]}
    assert pick_trade_league(leagues) == "Conquerors of Wraeclast"
    assert pick_trade_league({"result": leagues["result"][:2]}) == "Standard"
    snap = {"rates": {"exalted": 1213}, "rows": [
        {"category": "Currency", "id": "chaos", "divine": 0.2},
        {"category": "Currency", "id": "divine", "divine": 1},
        {"category": "Essences", "id": "x", "divine": 3}]}
    r = rates_from_ninja(snap, div_ex=1000)
    assert r["divine"] == 1 and r["chaos"] == 0.2 and "x" not in r
    assert r["exalted"] == 1 / 1000                          # Divine 锚优先
    assert rates_from_ninja(None, div_ex=50) == {"divine": 1.0, "exalted": 1 / 50}


def test_stale_templates_go_first(tmp_path):
    t2 = dict(T, id="ring-x")
    # 第一轮只有 3 条挂单 → 置信度 C,不算“差一轮过闸”,这里只测“最久没抽的先抽”
    run("Standard", [T], FakeClient(n=3), RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-11T02:00:00Z")
    c = FakeClient(n=16, fail_after=1)                     # 只够抽 1 步
    run("Standard", [T, t2], c, RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-11T08:00:00Z")
    day = json.loads((tmp_path / "standard" / "2026-12-11.json").read_text())
    assert day["rounds"][-1]["results"][0]["template"] == "ring-x"   # 从没抽过的先抽


def test_query_error_skips_template_and_continues(tmp_path):
    from poe2radar.trade import TradeError

    class BadFirst(FakeClient):
        def search(self, league, query):
            if query["query"]["stats"][0]["filters"][0]["id"] == "explicit.gone":
                self.calls.append(("search", league))
                raise TradeError("HTTP 400: Unknown stat")
            return super().search(league, query)

    bad = dict(T, id="bad-one", require=[{"stat": "explicit.gone", "min": 1}], ladder={})
    s = run("Standard", [bad, T], BadFirst(n=16), RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-11T02:00:00Z")
    assert s["stopped"] is None and s["errors"][0]["template"] == "bad-one"
    assert s["results"] == 1                                # T 照常抽到(没过闸,只抽 base)


def test_base_query_has_no_stats_and_daily_cadence(tmp_path):
    from poe2radar.sample import is_due
    base = {"id": "base-x", "kind": "base", "status": "trial", "category": "armour", "rarity": "normal",
            "base_type": "Treerunner Shoes", "ilvl_min": 82, "every_hours": 24, "evidence": [{}]}
    q = build_query(base, expand_steps(base)[0])["query"]
    assert "stats" not in q and q["type"] == "Treerunner Shoes"
    assert q["filters"]["type_filters"]["filters"]["rarity"] == {"option": "normal"}
    assert is_due(base, None, "2026-12-11T02:00:00Z")
    assert not is_due(base, "2026-12-11T02:00:00Z", "2026-12-11T20:00:00Z")
    assert is_due(base, "2026-12-11T02:00:00Z", "2026-12-12T02:00:00Z")
    c = FakeClient(n=16)
    run("Standard", [base], c, RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-11T02:00:00Z")
    c2 = FakeClient(n=16)
    run("Standard", [base], c2, RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-11T08:00:00Z")
    assert c2.calls == []                                   # 6 小时后不重复抽


class FetchBreaks(FakeClient):
    def __init__(self, exc, **kw):
        super().__init__(**kw)
        self.exc = exc

    def fetch(self, ids, query_id):
        self.calls.append(("fetch", len(ids)))
        raise self.exc


def test_network_error_stops_round_but_round_is_recorded(tmp_path):
    from poe2radar.trade import NetworkError
    c = FetchBreaks(NetworkError("URLError: EOF occurred in violation of protocol"))
    s = run("Standard", [T, dict(T, id="ring-x")], c, RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-12T08:05:00Z")
    assert s["stopped"].startswith("NetworkError") and s["results"] == 0
    assert [x[0] for x in c.calls] == ["search", "fetch"]          # 停下,不重试、不接着抽下一个模板
    day = json.loads((tmp_path / "standard" / "2026-12-12.json").read_text())
    assert day["rounds"][0]["stopped"].startswith("NetworkError")
    latest = json.loads((tmp_path / "standard" / "latest.json").read_text())
    assert latest["last_round"] == {"ts": "2026-12-12T08:05:00Z", "results": 0,
                                    "stopped": s["stopped"], "errors": [], "capped": False, "requests": 2}


def test_unexpected_exception_still_records_round(tmp_path):
    s = run("Standard", [T], FetchBreaks(KeyError("listing")), RATES, div_ex=200, out_dir=tmp_path,
            ts="2026-12-12T08:05:00Z")
    assert s["stopped"].startswith("KeyError")
    day = json.loads((tmp_path / "standard" / "2026-12-12.json").read_text())
    assert len(day["rounds"]) == 1 and day["rounds"][0]["stopped"].startswith("KeyError")


def test_main_records_round_when_preparation_fails(tmp_path, monkeypatch):
    import poe2radar.anchor as anchor
    from poe2radar.sample import main
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data" / "ref").mkdir(parents=True)
    (tmp_path / "data" / "ref" / "leagues.json").write_text(json.dumps({"result": [{"id": "Standard"}]}))
    # main() 按当天(UTC)写文件,所以先跑的这一轮也记在当天;原来写死 2026-12-12,过了那天这条测试就挂
    from datetime import datetime, timezone
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    seed_ts = f"{day}T00:00:00Z"
    run("Standard", [T], FakeClient(n=16), RATES, div_ex=200, out_dir=tmp_path / "data" / "templates",
        ts=seed_ts)

    def boom(league):
        raise RuntimeError("cx 和 poe.ninja 都没有 Div:Ex")
    monkeypatch.setattr(anchor, "anchor_for", boom)
    assert main(["--templates", "none.yaml"]) == 2
    d = tmp_path / "data" / "templates" / "standard"
    rounds = json.loads((d / f"{day}.json").read_text())["rounds"]
    assert len(rounds) == 2 and "RuntimeError" in rounds[-1]["stopped"] and rounds[-1]["results"] == []
    latest = json.loads((d / "latest.json").read_text())
    assert latest["updated"] == seed_ts                           # 价格数据没变,只记下失败的这一轮
    assert "RuntimeError" in latest["last_round"]["stopped"] and latest["last_round"]["ts"] >= latest["updated"]


class RatedClient(FakeClient):
    """像真客户端一样,每次响应后把限速头放在 last_rate 上。"""
    last_rate = {}

    def search(self, league, query):
        r = super().search(league, query)
        self.last_rate = {"x-rate-limit-ip": "5:10:60", "x-rate-limit-ip-state": f"{len(self.calls)}:10:0"}
        return r

    def fetch(self, ids, query_id):
        r = super().fetch(ids, query_id)
        self.last_rate = {"x-rate-limit-ip": "12:4:60", "x-rate-limit-ip-state": f"{len(self.calls)}:4:0"}
        return r


def test_run_stops_before_a_step_that_would_exceed_the_request_budget(tmp_path):
    c = FakeClient(n=16)                                   # 每步 1 次 search + 2 次 fetch = 3 次请求
    s = run("Standard", [T, dict(T, id="boots-2"), dict(T, id="boots-3")], c, RATES, div_ex=200,
            out_dir=tmp_path, ts="2026-12-11T02:00:00Z", max_requests=7)
    assert s["results"] == 2 and s["capped"] is True and s["stopped"] is None
    assert len(c.calls) == 6                               # 第 3 步要 3 次,6+3>7,一次都不发
    rd = json.loads((tmp_path / "standard" / "2026-12-11.json").read_text())["rounds"][0]
    assert rd["capped"] is True and rd["requests"] == 6 and rd["stopped"] is None
    lr = json.loads((tmp_path / "standard" / "latest.json").read_text())["last_round"]
    assert lr["capped"] is True and lr["requests"] == 6 and lr["results"] == 2


def test_run_without_budget_samples_everything_and_is_not_capped(tmp_path):
    c = FakeClient(n=16)
    s = run("Standard", [T, dict(T, id="boots-2")], c, RATES, div_ex=200, out_dir=tmp_path,
            ts="2026-12-11T02:00:00Z")
    assert s["results"] == 2 and s["capped"] is False and len(c.calls) == 6   # 两个都没过闸,各抽 base
    rd = json.loads((tmp_path / "standard" / "2026-12-11.json").read_text())["rounds"][0]
    assert rd["capped"] is False and rd["requests"] == 6


def test_capped_round_resumes_with_the_templates_it_left_out(tmp_path):
    ts2 = "2026-12-11T08:00:00Z"
    run("Standard", [T, dict(T, id="boots-2")], FakeClient(n=3), RATES, div_ex=200, out_dir=tmp_path,
        ts="2026-12-11T02:00:00Z", max_requests=3)         # 只够第一个模板的 1 步(3 条挂单 → C,不插队)
    run("Standard", [T, dict(T, id="boots-2")], FakeClient(n=16), RATES, div_ex=200, out_dir=tmp_path,
        ts=ts2, max_requests=3)
    rounds = json.loads((tmp_path / "standard" / "2026-12-11.json").read_text())["rounds"]
    assert {r["template"] for r in rounds[0]["results"]} == {"boots-ms-res"}
    assert {r["template"] for r in rounds[1]["results"]} == {"boots-2"}


def test_ladder_steps_eventually_run_when_singletons_eat_the_budget(tmp_path):
    # 七个单步模板各 3 次请求(21 次),加一个多步阶梯模板;上限 24 时每轮只剩 1 步给阶梯。
    # 修复前每轮都从 base 重来(所有模板的 ts 相同,排序稳定,顺序不变),阶梯尾部步永远抽不到。
    # 阶梯步只给过了市场闸的模板抽:先用两轮好的 base 把阶梯模板送过闸。
    singles = [dict(T, id=f"s{i}", ladder={}) for i in range(7)]
    ladder = dict(T, id="ladder", ladder={"pseudo.pseudo_increased_movement_speed": [30, 35]})
    for hour in ("00", "01"):
        run("Standard", [ladder], FakeClient(n=16), RATES, div_ex=200, out_dir=tmp_path,
            ts=f"2026-12-10T{hour}:00:00Z")
    templates = singles + [ladder]
    seen = set()
    for hour in ("02", "08", "14"):
        run("Standard", templates, FakeClient(n=16), RATES, div_ex=200, out_dir=tmp_path,
            ts=f"2026-12-11T{hour}:00:00Z", max_requests=24)
    rounds = json.loads((tmp_path / "standard" / "2026-12-11.json").read_text())["rounds"]
    for rd in rounds:
        seen.update(r["step"] for r in rd["results"] if r["template"] == "ladder")
    assert seen == {s["key"] for s in expand_steps(ladder)}   # base + 两个阶梯步都抽到了


def test_recipe_change_resets_resume_to_base(tmp_path):
    t1 = dict(T, id="lad", ladder={"pseudo.pseudo_increased_movement_speed": [30]})
    run("Standard", [t1], FakeClient(n=16), RATES, div_ex=200, out_dir=tmp_path,
        ts="2026-12-11T02:00:00Z", max_requests=3)          # 只抽到 base,记下进度 done=base
    t2 = dict(t1, ladder={"pseudo.pseudo_increased_movement_speed": [40]})   # 阶梯值变了 → 步 key 变了
    run("Standard", [t2], FakeClient(n=16), RATES, div_ex=200, out_dir=tmp_path,
        ts="2026-12-11T08:00:00Z", max_requests=3)          # 配方变 → 从 base 重开,不跳到不存在的旧步
    rounds = json.loads((tmp_path / "standard" / "2026-12-11.json").read_text())["rounds"]
    assert rounds[1]["results"][0]["step"] == "base"


def test_base_filter_change_resets_resume_even_when_keys_match(tmp_path):
    # 阶梯 / 步 key 完全没变,只改了 base 的过滤器(ilvl_min):只比步 key 的旧逻辑会误判“base 抽过了”跳过它,
    # 可实际查询已经变了。存实际查询指纹后应从 base 重开。
    t1 = dict(T, id="lad", ladder={"pseudo.pseudo_increased_movement_speed": [30]})
    run("Standard", [t1], FakeClient(n=16), RATES, div_ex=200, out_dir=tmp_path,
        ts="2026-12-11T02:00:00Z", max_requests=3)          # 只抽到 base,记下 done=base
    assert [s["key"] for s in expand_steps(t1)] == [s["key"] for s in expand_steps(dict(t1, ilvl_min=78))]
    t2 = dict(t1, ilvl_min=78)                              # 底子门槛变了,但步 key / 阶梯不变
    run("Standard", [t2], FakeClient(n=16), RATES, div_ex=200, out_dir=tmp_path,
        ts="2026-12-11T08:00:00Z", max_requests=3)          # 查询变了 → 从 base 重开
    rounds = json.loads((tmp_path / "standard" / "2026-12-11.json").read_text())["rounds"]
    assert rounds[1]["results"][0]["step"] == "base"


def test_old_progress_format_without_fingerprint_resets_to_base(tmp_path):
    league_dir = tmp_path / "standard"
    league_dir.mkdir(parents=True)
    t1 = dict(T, id="lad", ladder={"pseudo.pseudo_increased_movement_speed": [30]})
    keys = [s["key"] for s in expand_steps(t1)]
    (league_dir / "progress.json").write_text(                # 旧格式:只有 steps,没有指纹
        json.dumps({"lad": {"steps": keys, "done": "base"}}), encoding="utf-8")
    run("Standard", [t1], FakeClient(n=16), RATES, div_ex=200, out_dir=tmp_path,
        ts="2026-12-11T08:00:00Z", max_requests=3)
    rounds = json.loads((league_dir / "2026-12-11.json").read_text())["rounds"]
    assert rounds[0]["results"][0]["step"] == "base"          # 旧缓存无指纹 → 从 base 重来


def test_bad_progress_cache_is_ignored(tmp_path):
    league_dir = tmp_path / "standard"
    league_dir.mkdir(parents=True)
    (league_dir / "progress.json").write_text("{坏的 json", encoding="utf-8")
    s = run("Standard", [T], FakeClient(n=16), RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-11T02:00:00Z")
    assert s["results"] == 1                                # 坏缓存被忽略,从 base 正常抽(没过闸只抽 base)


def test_round_records_the_last_rate_limit_headers_of_search_and_fetch(tmp_path):
    c = RatedClient(n=16)
    run("Standard", [T], c, RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-11T02:00:00Z", max_requests=3)
    rd = json.loads((tmp_path / "standard" / "2026-12-11.json").read_text())["rounds"][0]
    assert rd["rate"] == {"search": {"x-rate-limit-ip": "5:10:60", "x-rate-limit-ip-state": "1:10:0"},
                          "fetch": {"x-rate-limit-ip": "12:4:60", "x-rate-limit-ip-state": "3:4:0"}}


def test_rate_limit_stop_is_not_reported_as_capped(tmp_path):
    c = FakeClient(n=16, fail_after=1)
    s = run("Standard", [T, dict(T, id="boots-2")], c, RATES, div_ex=200, out_dir=tmp_path,
            ts="2026-12-11T02:00:00Z", max_requests=24)
    assert s["stopped"].startswith("RateLimitHit") and s["capped"] is False


def _main_env(tmp_path, monkeypatch, n_templates):
    """给 main() 搭一个不联网的环境:假定价锚、假客户端、n 个各 2 步的模板。返回假客户端。"""
    import yaml

    import poe2radar.anchor as anchor
    import poe2radar.sample as sample
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data" / "ref").mkdir(parents=True)
    (tmp_path / "data" / "ref" / "leagues.json").write_text(json.dumps({"result": [{"id": "Standard"}]}))
    (tmp_path / "t.yaml").write_text(yaml.safe_dump(
        {"templates": [dict(T, id=f"boots-{i}") for i in range(n_templates)]}, allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(anchor, "anchor_for", lambda league: {"div_ex": 200, "ex_per_chaos": 6.0, "source": "测试"})
    c = FakeClient(n=16)
    monkeypatch.setattr(sample, "TradeClient", lambda *a, **k: c)
    return c


def test_main_stops_at_the_default_request_budget_and_exits_zero(tmp_path, monkeypatch, capsys):
    from poe2radar.sample import ROUND_REQUEST_BUDGET, main
    c = _main_env(tmp_path, monkeypatch, n_templates=20)   # 40 步 = 120 次请求,远超上限
    assert main(["--templates", "t.yaml"]) == 0            # 主动停不算失败
    assert len(c.calls) == ROUND_REQUEST_BUDGET - ROUND_REQUEST_BUDGET % 3 and len(c.calls) <= ROUND_REQUEST_BUDGET
    out = capsys.readouterr().out
    assert f"达到本轮请求上限 {ROUND_REQUEST_BUDGET}" in out and "主动停" in out and "中途停止" not in out


def test_main_max_requests_zero_means_no_budget(tmp_path, monkeypatch, capsys):
    from poe2radar.sample import main
    c = _main_env(tmp_path, monkeypatch, n_templates=20)
    assert main(["--templates", "t.yaml", "--max-requests", "0"]) == 0
    assert len(c.calls) == 60 and "无中断" in capsys.readouterr().out   # 20 个没过闸的模板各抽 base


def test_latest_carries_the_name_tag(tmp_path):
    from poe2radar.sample import _write_latest
    out = _write_latest(tmp_path, "L", [{"id": "dagger-a", "status": "trial", "category": "weapon.dagger", "rarity": "rare",
                                         "base_type": "Engraved Knife", "tag": "物傷"}], 200, "2026-12-16T00:00:00Z")
    assert out["templates"]["dagger-a"]["tag"] == "物傷"


# ---------- 没过市场闸的只抽 base(12-18:每天只抽得到约 24 步,阶梯价要等过了闸才用得上)----------

def test_trial_templates_sample_only_the_base_step(tmp_path):
    c = FakeClient(n=16)
    s = run("Standard", [T], c, RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-11T02:00:00Z")
    assert s["results"] == 1 and len(c.calls) == 3
    rd = json.loads((tmp_path / "standard" / "2026-12-11.json").read_text())["rounds"][0]
    assert [r["step"] for r in rd["results"]] == ["base"]


def test_active_templates_rotate_through_ladder_steps(tmp_path):
    for hour in ("02", "08"):                               # 两轮 A/B 的 base → 过闸
        run("Standard", [T], FakeClient(n=16), RATES, div_ex=200, out_dir=tmp_path, ts=f"2026-12-11T{hour}:00:00Z")
    run("Standard", [T], FakeClient(n=16), RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-11T14:00:00Z")
    rounds = json.loads((tmp_path / "standard" / "2026-12-11.json").read_text())["rounds"]
    assert [r["step"] for r in rounds[0]["results"]] == ["base"]
    assert [r["step"] for r in rounds[1]["results"]] == ["base"]
    assert [r["step"] for r in rounds[2]["results"]] == ["pseudo.pseudo_increased_movement_speed>=30", "base"]


def test_trial_base_only_keeps_the_resume_cursor_for_later(tmp_path):
    # 没过闸时只抽 base,也照样记进度;过闸后从 base 的下一步接着抽,不会再从 base 重来
    run("Standard", [T], FakeClient(n=16), RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-11T02:00:00Z")
    prog = json.loads((tmp_path / "standard" / "progress.json").read_text())
    assert prog["boots-ms-res"]["done"] == "base"


def test_one_good_round_from_the_gate_goes_first(tmp_path):
    # 开服当天那轮是 C、最近一轮已是 A/B 的模板,再抽一轮好的就过闸:排在从没抽过的模板前面
    d = tmp_path / "standard"
    d.mkdir(parents=True)
    row = lambda tid, conf, ts: {"template": tid, "step": "base", "ts": ts, "confidence": conf, "saturated": False}
    (d / "2026-12-12.json").write_text(json.dumps({"league": "Standard", "rounds": [
        {"ts": "2026-12-12T02:00:00Z", "results": [row("near", "C", "2026-12-12T02:00:00Z"),
                                                   row("both-c", "C", "2026-12-12T02:00:00Z")]},
        {"ts": "2026-12-15T02:00:00Z", "results": [row("near", "A", "2026-12-15T02:00:00Z"),
                                                   row("both-c", "C", "2026-12-15T02:00:00Z")]}]}))
    ts = [dict(T, id="fresh", ladder={}), dict(T, id="both-c", ladder={}), dict(T, id="near", ladder={})]
    c = FakeClient(n=16)
    run("Standard", ts, c, RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-18T02:00:00Z", max_requests=3)
    rd = json.loads((d / "2026-12-18.json").read_text())["rounds"][0]
    assert [r["template"] for r in rd["results"]] == ["near"]


def test_latest_carries_the_base_conditions_even_before_the_first_sample(tmp_path):
    # 热键的“接近组合”靠这份条件:新加的模板在抽到第一轮前也要能提示缺哪条(12-18)
    from poe2radar.sample import _write_latest
    out = _write_latest(tmp_path, "L", [T], 200, "2026-12-18T00:00:00Z")
    assert out["templates"]["boots-ms-res"]["steps"] == {}
    assert out["templates"]["boots-ms-res"]["require"] == [{"stat": "pseudo.pseudo_increased_movement_speed", "min": 25}]
