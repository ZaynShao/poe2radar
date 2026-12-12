import pytest

from poe2radar.trade import (
    EndpointNotAllowed,
    RateLimitHit,
    SessionInvalid,
    TradeClient,
    check_endpoint,
    wait_seconds,
)


@pytest.mark.parametrize("method,path", [
    ("POST", "/api/trade2/search/poe2/Standard"),
    ("GET", "/api/trade2/fetch/abc,def?query=xyz&realm=poe2"),
    ("GET", "/api/trade2/data/items"),
    ("GET", "/api/trade2/data/stats"),
    ("GET", "/api/trade2/data/leagues"),
])
def test_s3_allowed_readonly_endpoints(method, path):
    check_endpoint(method, path)  # 不抛即通过


@pytest.mark.parametrize("method,path", [
    ("POST", "/api/trade2/whisper"),          # 私聊/传送:锁号先例
    ("POST", "/api/trade/whisper"),
    ("POST", "/api/trade2/exchange/poe2/Standard"),
    ("GET", "/character-window/get-stash-items"),  # 读仓库不在乙方案范围
    ("POST", "/my-account/item-filters"),     # 写过滤器需另行批准(F3b)
    ("GET", "/api/trade2/fetch/../whisper"),
    ("DELETE", "/api/trade2/search/poe2/Standard"),
])
def test_s3_everything_else_rejected(method, path):
    with pytest.raises(EndpointNotAllowed):
        check_endpoint(method, path)


def test_s4_wait_zero_when_far_below_half():
    h = {"x-rate-limit-ip": "5:10:60,600:21600:3600", "x-rate-limit-ip-state": "1:10:0,10:21600:0"}
    assert wait_seconds(h) == 0


def test_s4_wait_full_window_when_at_half():
    h = {"x-rate-limit-ip": "6:10:60,600:21600:3600", "x-rate-limit-ip-state": "3:10:0,10:21600:0"}
    assert wait_seconds(h) == 10


def test_s4_restricted_state_raises():
    h = {"x-rate-limit-ip": "5:10:60", "x-rate-limit-ip-state": "6:10:45"}
    with pytest.raises(RateLimitHit):
        wait_seconds(h)


class FakeTransport:
    def __init__(self, status, headers=None, body=b"{}"):
        self.status, self.headers, self.body = status, headers or {}, body
        self.calls = []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, headers))
        return self.status, self.headers, self.body


def make_client(tmp_path, transport, secret="a" * 32):
    f = tmp_path / "poesessid"
    f.write_text(secret)
    return TradeClient(secret_file=f, lock_file=tmp_path / "session.lock",
                       transport=transport, sleep=lambda s: None)


def test_s5_401_stops_and_locks(tmp_path):
    t = FakeTransport(401)
    c = make_client(tmp_path, t)
    with pytest.raises(SessionInvalid):
        c.search("Standard", {"query": {}})
    assert (tmp_path / "session.lock").exists()
    # 锁存在时不再发任何请求(不自动重试)
    with pytest.raises(SessionInvalid):
        c.search("Standard", {"query": {}})
    assert len(t.calls) == 1


def test_s6_honest_user_agent_and_cookie_only_in_header(tmp_path):
    t = FakeTransport(200, body=b'{"id":"q","result":[]}')
    c = make_client(tmp_path, t, secret="b" * 32)
    c.search("Standard", {"query": {}})
    method, url, headers = t.calls[0]
    assert headers["User-Agent"].startswith("poe2radar/")
    assert "Mozilla" not in headers["User-Agent"]
    assert headers["Cookie"] == "POESESSID=" + "b" * 32
    assert "b" * 32 not in url


def test_secret_never_in_repr(tmp_path):
    c = make_client(tmp_path, FakeTransport(200), secret="c" * 32)
    assert "c" * 32 not in repr(c)
    assert "c" * 32 not in str(vars(c))


def test_429_raises_without_retry(tmp_path):
    t = FakeTransport(429, headers={"Retry-After": "60"})
    c = make_client(tmp_path, t)
    with pytest.raises(RateLimitHit):
        c.search("Standard", {"query": {}})
    assert len(t.calls) == 1


from poe2radar.trade import client_from_env


def make_anon(tmp_path, transport):
    return TradeClient(None, tmp_path / "anon.lock", transport=transport, sleep=lambda s: None)


def test_anonymous_client_sends_no_cookie(tmp_path):
    t = FakeTransport(200, body=b'{"id":"q","result":[]}')
    c = make_anon(tmp_path, t)
    c.search("Standard", {"query": {}})
    _, _, headers = t.calls[0]
    assert "Cookie" not in headers
    assert headers["User-Agent"].startswith("poe2radar/")
    assert repr(c) == "TradeClient(anonymous)"


def test_anonymous_client_stops_and_locks_on_403(tmp_path):
    t = FakeTransport(403)
    c = make_anon(tmp_path, t)
    with pytest.raises(SessionInvalid):
        c.search("Standard", {"query": {}})
    assert (tmp_path / "anon.lock").exists()
    with pytest.raises(SessionInvalid):
        c.search("Standard", {"query": {}})
    assert len(t.calls) == 1


def test_data_endpoint_goes_through_whitelist(tmp_path):
    t = FakeTransport(200, body=b'{"result":[]}')
    c = make_anon(tmp_path, t)
    assert c.data("stats") == {"result": []}
    method, url, _ = t.calls[0]
    assert method == "GET" and url.endswith("/api/trade2/data/stats")
    with pytest.raises(EndpointNotAllowed):
        c.data("../whisper")


def test_client_from_env(tmp_path):
    anon = client_from_env(str(tmp_path), env={"POE2RADAR_ANON": "1"})
    assert repr(anon) == "TradeClient(anonymous)"
    assert anon._lock_file == tmp_path / "anon.lock"
    auth = client_from_env(str(tmp_path), env={})
    assert repr(auth) == "TradeClient(secret=<hidden>)"
    assert auth._lock_file == tmp_path / "session.lock"


# ---- 跨进程的限速状态(P1b 实跑发现:两轮间隔 30 秒,新进程不知道上一轮用了多少额度)----
import json as _json

from poe2radar.trade import carry_over_wait

H_HALF = {"x-rate-limit-ip": "5:10:60,15:60:300", "x-rate-limit-ip-state": "1:10:0,8:60:0"}


def test_carry_over_wait_from_previous_process():
    assert carry_over_wait(H_HALF, age=20) == 40           # 60 秒窗口用过一半,还要等 40 秒
    assert carry_over_wait(H_HALF, age=70) == 0
    restricted = {"x-rate-limit-ip": "30:300:1800", "x-rate-limit-ip-state": "31:300:1800"}
    assert carry_over_wait(restricted, age=100) == 1700


def test_rate_state_persists_and_next_client_waits(tmp_path):
    state = tmp_path / "rate.json"
    t = FakeTransport(200, headers=H_HALF, body=b'{"id":"q","result":[]}')
    c1 = TradeClient(None, tmp_path / "anon.lock", transport=t, sleep=lambda s: None, rate_state_file=state)
    c1.search("Standard", {"query": {}})
    saved = _json.loads(state.read_text())
    assert saved["headers"]["x-rate-limit-ip-state"] == "1:10:0,8:60:0" and "ts" in saved
    slept = []
    c2 = TradeClient(None, tmp_path / "anon.lock", transport=t, sleep=slept.append, rate_state_file=state)
    c2.search("Standard", {"query": {}})
    assert slept and 55 <= slept[0] <= 60


def test_429_is_remembered_and_next_client_does_not_hit_server(tmp_path):
    state = tmp_path / "rate.json"
    t = FakeTransport(429, headers={"Retry-After": "600", **H_HALF})
    c1 = TradeClient(None, tmp_path / "anon.lock", transport=t, sleep=lambda s: None, rate_state_file=state)
    with pytest.raises(RateLimitHit) as e:
        c1.search("Standard", {"query": {}})
    assert "x-rate-limit-ip-state" in str(e.value)              # 报错里带完整限速头,便于排查
    c2 = TradeClient(None, tmp_path / "anon.lock", transport=t, sleep=lambda s: None, rate_state_file=state)
    with pytest.raises(RateLimitHit):
        c2.search("Standard", {"query": {}})
    assert len(t.calls) == 1                                     # 受限期内不再请求


def test_min_interval_spaces_requests(tmp_path):
    t = FakeTransport(200, body=b'{"id":"q","result":[]}')
    clock = [1000.0]
    slept = []

    def fake_sleep(s):
        slept.append(s)
        clock[0] += s

    c = TradeClient(None, tmp_path / "anon.lock", transport=t, sleep=fake_sleep, min_interval=4.0,
                    clock=lambda: clock[0])
    c.search("Standard", {"query": {}})
    clock[0] += 1.0
    c.search("Standard", {"query": {}})
    assert slept == [pytest.approx(3.0)]


def test_network_failure_raises_network_error_not_raw_urlerror():
    import ssl
    import urllib.error

    from poe2radar.trade import NetworkError, _open_with

    class BrokenOpener:
        def __init__(self, exc):
            self.exc = exc

        def open(self, req, timeout=None):
            raise self.exc

    for exc in (urllib.error.URLError(ssl.SSLEOFError(8, "EOF occurred in violation of protocol")),
                TimeoutError("timed out"), ConnectionResetError("reset")):
        with pytest.raises(NetworkError) as ei:
            _open_with(BrokenOpener(exc), "GET", "https://www.pathofexile.com/x", {}, None)
        assert type(exc).__name__ in str(ei.value)


def test_200_with_non_json_body_raises_trade_error(tmp_path):
    from poe2radar.trade import TradeError
    c = make_anon(tmp_path, FakeTransport(200, body=b"<html>maintenance</html>"))
    with pytest.raises(TradeError, match="不是 JSON"):
        c.search("Standard", {"query": {}})
