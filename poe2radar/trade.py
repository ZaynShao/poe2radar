"""NAS 上 poe-trade 容器用的交易网站客户端(乙方案)。凭据护栏在这里落地:

S1 凭据只从挂载进来的文件读,每次请求现读现用,不存进对象、不写日志。
S3 只允许 trade2 的只读接口(search / fetch / data),其余一律拒绝;私聊/传送等动作接口永远不放行。
S4 读限速响应头,用到一半就等满整个窗口;处于受限状态直接报错,不硬冲。
S5 401/403 立即写锁文件并停止;锁在时不再发请求,等用户重新录入凭据(录入脚本会清锁)。
S6 User-Agent 如实标明工具名,不冒充浏览器。

匿名模式:secret_file=None 时不带任何 Cookie,其余护栏(S3/S4/S5/S6)照旧。NAS 上匿名任务用
`nas/run.sh --anon` 起一个不挂凭据文件的容器(方案重评对 D9 的修订),物理上拿不到凭据。
"""
import http.client
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://www.pathofexile.com"
UA = "poe2radar/0.1 (personal research tool)"
SECRET_PATH = "/run/secrets/poesessid"

ALLOWED = (
    ("POST", re.compile(r"^/api/trade2/search/poe2/[A-Za-z0-9%._-]+$")),
    ("GET", re.compile(r"^/api/trade2/fetch/[A-Za-z0-9,]+\?query=[A-Za-z0-9_-]+&realm=poe2$")),
    ("GET", re.compile(r"^/api/trade2/data/(items|stats|leagues|static|filters)$")),
)


class EndpointNotAllowed(Exception):
    pass


class SessionInvalid(Exception):
    pass


class RateLimitHit(Exception):
    pass


class TradeError(Exception):
    pass


class NetworkError(Exception):
    """连不上 / 超时 / TLS 被断开 / 响应读到一半断了:请求没拿到 HTTP 响应。调用方应停下本轮,不重试。"""


def check_endpoint(method: str, path: str) -> None:
    if not any(m == method and rx.match(path) for m, rx in ALLOWED):
        raise EndpointNotAllowed(f"{method} {path} 不在只读白名单里(S3)")


def wait_seconds(headers: dict) -> int:
    """根据 X-Rate-Limit-<规则> 与 -State 头,算出下一次请求前要等多少秒。"""
    h = {k.lower(): v for k, v in headers.items()}
    need = 0
    for key, limits in h.items():
        if not key.startswith("x-rate-limit-") or key.endswith("-state"):
            continue
        if key in ("x-rate-limit-policy", "x-rate-limit-rules"):
            continue
        state = h.get(key + "-state")
        if not state:
            continue
        for lim, st in zip(limits.split(","), state.split(",")):
            max_hits, period, _ = (int(x) for x in lim.split(":"))
            hits, _, restricted = (int(x) for x in st.split(":"))
            if restricted > 0:
                raise RateLimitHit(f"{key} 受限中,还需 {restricted} 秒")
            if hits >= max_hits * 0.5:
                need = max(need, period)
    return need


def carry_over_wait(headers: dict, age: float) -> int:
    """上一个进程留下的限速状态,在过去 age 秒后还需要等多久(一半余量规则同 wait_seconds)。"""
    h = {k.lower(): v for k, v in headers.items()}
    need = 0.0
    for key, limits in h.items():
        if not key.startswith("x-rate-limit-") or key.endswith("-state") or key in ("x-rate-limit-policy", "x-rate-limit-rules"):
            continue
        state = h.get(key + "-state")
        if not state:
            continue
        for lim, st in zip(limits.split(","), state.split(",")):
            max_hits, period, _ = (int(x) for x in lim.split(":"))
            hits, _, restricted = (int(x) for x in st.split(":"))
            if restricted > 0:
                need = max(need, restricted - age)
            elif hits >= max_hits * 0.5:
                need = max(need, period - age)
    return max(0, int(need + 0.999))


def _open_with(opener, method, url, headers, body):
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with opener.open(req, timeout=30) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()
    except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
        raise NetworkError(f"{type(e).__name__}: {e}") from e


def _urllib_transport(method, url, headers, body):
    return _open_with(urllib.request.build_opener(), method, url, headers, body)


_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def direct_transport(method, url, headers, body):
    """不走任何代理,直连(Mac 上本机代理出口是日本,直连用家宽 IP)。"""
    return _open_with(_DIRECT_OPENER, method, url, headers, body)


class TradeClient:
    def __init__(self, secret_file, lock_file, transport=None, sleep=time.sleep, rate_state_file=None,
                 min_interval=0.0, clock=time.time):
        self._secret_file = Path(secret_file) if secret_file else None
        self._lock_file = Path(lock_file)
        self._transport = transport or _urllib_transport
        self._sleep = sleep
        self._wait = 0
        self.last_rate = {}  # 最近一次响应的限速头(只含 x-rate-limit-*,不含任何凭据)
        self._rate_file = Path(rate_state_file) if rate_state_file else None
        self._carry_checked = False
        self._min_interval = min_interval   # 两次请求的最小间隔(秒);家宽 IP 与用户手动搜索共用额度,避免短窗口扎堆
        self._clock = clock
        self._last_sent = None

    def __repr__(self):
        return "TradeClient(anonymous)" if self._secret_file is None else "TradeClient(secret=<hidden>)"

    def _request(self, method, path, body=None):
        if self._lock_file.exists():
            raise SessionInvalid("会话已标记失效,等待重新录入凭据(S5)")
        check_endpoint(method, path)
        if not self._carry_checked:
            self._carry_checked = True
            self._carry_over()
        if self._wait:
            self._sleep(self._wait)
        if self._min_interval and self._last_sent is not None:
            gap = self._min_interval - (self._clock() - self._last_sent)
            if gap > 0:
                self._sleep(gap)
        self._last_sent = self._clock()
        headers = {"User-Agent": UA, "Accept": "application/json"}
        if self._secret_file is not None:
            headers["Cookie"] = "POESESSID=" + self._secret_file.read_text().strip()
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        status, hdrs, raw = self._transport(method, BASE + path, headers, data)
        del headers  # 不让带凭据的头在对象里停留
        lower = {k.lower(): v for k, v in hdrs.items()}
        self.last_rate = {k: v for k, v in lower.items() if k.startswith("x-rate-limit")}
        if status in (401, 403):
            self._lock_file.write_text(
                f"HTTP {status} at {time.strftime('%Y-%m-%d %H:%M:%S')}:凭据失效或被拦截,请重新录入\n")
            raise SessionInvalid(f"HTTP {status}:已停用,等待重新录入凭据")
        retry_after = int(lower.get("retry-after") or 0) if status == 429 else 0
        self._save_rate(retry_after)
        if status == 429:
            raise RateLimitHit(f"HTTP 429,Retry-After={lower.get('retry-after')};限速头={json.dumps(self.last_rate)}")
        self._wait = wait_seconds(lower)
        if status != 200:
            raise TradeError(f"HTTP {status}: {raw[:200]!r}")
        try:
            return json.loads(raw)
        except ValueError:
            raise TradeError(f"HTTP 200 但响应不是 JSON: {raw[:200]!r}") from None

    def _save_rate(self, retry_after: int = 0):
        if self._rate_file:
            self._rate_file.parent.mkdir(parents=True, exist_ok=True)
            self._rate_file.write_text(json.dumps({"ts": time.time(), "headers": self.last_rate,
                                                   "retry_after": retry_after}))

    def _carry_over(self):
        """读上一个进程留下的限速状态:仍在 429 罚时内就直接报错(不再去撞服务器),否则补足等待。"""
        if not (self._rate_file and self._rate_file.exists()):
            return
        try:
            prev = json.loads(self._rate_file.read_text())
        except ValueError:
            return
        age = time.time() - prev.get("ts", 0)
        if prev.get("retry_after") and age < prev["retry_after"]:
            raise RateLimitHit(f"上次 429 的罚时还剩 {int(prev['retry_after'] - age)} 秒,本次不发请求")
        self._wait = max(self._wait, carry_over_wait(prev.get("headers") or {}, age))

    def search(self, league: str, query: dict) -> dict:
        return self._request("POST", "/api/trade2/search/poe2/" + urllib.parse.quote(league, safe=""), query)

    def fetch(self, ids, query_id: str) -> dict:
        return self._request("GET", f"/api/trade2/fetch/{','.join(ids)}?query={query_id}&realm=poe2")

    def data(self, name: str) -> dict:
        return self._request("GET", "/api/trade2/data/" + name)


def client_from_env(state_dir: str = "/state", env=None) -> "TradeClient":
    env = os.environ if env is None else env
    if env.get("POE2RADAR_ANON") == "1":
        return TradeClient(None, Path(state_dir) / "anon.lock")
    return TradeClient(SECRET_PATH, Path(state_dir) / "session.lock")
