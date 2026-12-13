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
    c = FakeClient(n=16, fail_after=1)                     # 第 2 次 search 受限
    s = run("Standard", [T], c, RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-11T02:00:00Z")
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
    run("Standard", [T], FakeClient(n=16), RATES, div_ex=200, out_dir=tmp_path, ts="2026-12-11T02:00:00Z")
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
    assert s["results"] == 2                                # T 的 2 步照常抽到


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
                                    "stopped": s["stopped"], "errors": []}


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
