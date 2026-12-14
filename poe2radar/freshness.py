"""数据新鲜度:按 data/ref/sources.yaml 逐个比对我们用的数据和上游最新版本,落后的写清怎么办。

  python -m poe2radar.freshness check [--where ci]      比对上游,写 reports/freshness.md 和 .json
  python -m poe2radar.freshness mac-facts --refdata-ok 1 Mac 每轮记录本机才知道的事(data/ref/mac_facts.json)

结果分五种:落后(该刷新)/ 可退役(过渡做法的退役条件满足了)/ 读取失败(连不上上游,下次再试,
连续失败要查)/ 等上游(我们和上游一致,但上游还没跟上 1.0 等)/ 最新。读取失败不会被当成“最新”。
每日摘要的「数据新鲜度」一节读 reports/freshness.json。只访问公开文件和 git ls-remote,不用任何凭据;
有 GITHUB_TOKEN 时顺带用 GitHub API 算“落后几个提交”。
"""
import argparse
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from urllib.parse import urlparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

import yaml

REGISTRY = Path("data/ref/sources.yaml")
REPORT_MD = Path("reports/freshness.md")
REPORT_JSON = Path("reports/freshness.json")
MAC_FACTS = Path("data/ref/mac_facts.json")
UA = "poe2radar-freshness/1.0 (+personal use)"
HEARTBEAT_HOURS = 20      # 结果没变时也至少这么久重写一次,摘要据此判断检查有没有在跑
REPORT_STALE_HOURS = 36   # 摘要里检查结果比这更旧就提醒

STATUS_ORDER = ("落后", "可退役", "读取失败", "无法判断", "等上游", "最新")
CURRENT_KINDS = ("json", "text", "regex", "value")
UPSTREAM_KINDS = ("github_tag", "github_branch", "url_text", "url_sha256", "url_json_count", "local_trade2")

Getter = Callable[[str], bytes]
LsRemote = Callable[[str, List[str]], Dict[str, str]]


class RegistryError(ValueError):
    pass


# ---------- 网络(可替换,测试用假的) ----------

def http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def git_ls_remote(repo: str, patterns: List[str]) -> Dict[str, str]:
    p = subprocess.run(["git", "ls-remote", f"https://github.com/{repo}.git", *patterns],
                       capture_output=True, text=True, timeout=90)
    if p.returncode != 0:
        raise RuntimeError(f"git ls-remote 失败:{(p.stderr or '').strip()[:200]}")
    out = {}
    for line in p.stdout.splitlines():
        sha, _, ref = line.partition("\t")
        if ref:
            out[ref.strip()] = sha.strip()
    return out


def github_ahead_by(repo: str, base: str, head: str) -> Optional[int]:
    """有 GITHUB_TOKEN 时用 API 算 head 比 base 多几个提交;拿不到返回 None(只用于说明,不影响结论)。"""
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        return None
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/compare/{base}...{head}",
                                     headers={"User-Agent": UA, "Authorization": f"Bearer {token}",
                                              "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return int(json.loads(r.read())["ahead_by"])
    except Exception:
        return None


# ---------- 登记表 ----------

def load_registry(path: Path = REGISTRY) -> List[Dict]:
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    sources = doc.get("sources")
    if not isinstance(sources, list) or not sources:
        raise RegistryError("sources.yaml 里没有 sources 列表")
    seen = set()
    for s in sources:
        sid = s.get("id")
        if not sid or sid in seen:
            raise RegistryError(f"id 缺失或重复:{sid}")
        seen.add(sid)
        for f in ("name", "used_by", "refresh"):
            if not s.get(f):
                raise RegistryError(f"{sid}:缺 {f}")
        if bool(s.get("age")) == bool(s.get("upstream")):
            raise RegistryError(f"{sid}:upstream 和 age 必须二选一")
        if s.get("upstream"):
            cur = s.get("current") or {}
            if not any(k in cur for k in CURRENT_KINDS):
                raise RegistryError(f"{sid}:current 要写 {'/'.join(CURRENT_KINDS)} 之一")
            ups = s["upstream"] if isinstance(s["upstream"], list) else [s["upstream"]]
            for u in ups:
                if not isinstance(u, dict) or u.get("kind") not in UPSTREAM_KINDS:
                    raise RegistryError(f"{sid}:upstream.kind 只能是 {'/'.join(UPSTREAM_KINDS)}")
            if s.get("compare", "equal") not in ("equal", "version", "commit"):
                raise RegistryError(f"{sid}:compare 只能是 equal/version/commit")
            if isinstance(s["upstream"], list) and s.get("compare") != "version":
                raise RegistryError(f"{sid}:upstream 写多个时 compare 必须是 version(取几个上游里最高的版本)")
            if isinstance(s["upstream"], list) and s.get("lag_is_waiting"):
                raise RegistryError(f"{sid}:upstream 写多个时不支持 lag_is_waiting")
        else:
            a = s["age"]
            if not (a.get("mac_fact") or (a.get("json_glob") and a.get("key"))) or not a.get("max_hours"):
                raise RegistryError(f"{sid}:age 要写 mac_fact 或 json_glob+key,以及 max_hours")
        it = s.get("interim")
        if it:
            rw = it.get("retire_when") or {}
            if not it.get("what") or not it.get("retire_steps") or not rw.get("upstream") or not rw.get("when"):
                raise RegistryError(f"{sid}:interim 要写 what、retire_when(upstream+when)、retire_steps")
    return sources


# ---------- 读“我们现在用的” ----------

def _dig(doc, key: str):
    for part in key.split("."):
        doc = doc.get(part) if isinstance(doc, dict) else None
    return doc


def read_current(spec: Dict, repo: Path) -> str:
    if "value" in spec:
        return str(spec["value"])
    if "json" in spec:
        v = _dig(json.loads((repo / spec["json"]).read_text(encoding="utf-8")), spec["key"])
        if v in (None, ""):
            raise KeyError(f"{spec['json']} 里没有 {spec['key']}")
        return str(v)
    if "text" in spec:
        return (repo / spec["text"]).read_text(encoding="utf-8").strip()
    m = re.search(spec["pattern"], (repo / spec["regex"]).read_text(encoding="utf-8"))
    if not m:
        raise ValueError(f"{spec['regex']} 里找不到 {spec['pattern']}")
    return m.group(1)


# ---------- 读上游 ----------

def version_key(v: str):
    """1.0.0a > 1.0.0 > 0.52.0a;v 前缀忽略。"""
    return tuple((int(n), s) for n, s in re.findall(r"(\d+)([a-z]*)", str(v).lower()))


def _strip_html(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))


def read_upstream(spec: Dict, repo: Path, get: Getter, ls_remote: LsRemote) -> Dict:
    kind = spec["kind"]
    if kind == "github_tag":
        refs = ls_remote(spec["repo"], ["refs/tags/*"])
        pat = re.compile(spec.get("match") or "^(.*)$")
        tags = {}
        for ref, sha in refs.items():
            name = ref[len("refs/tags/"):] if ref.startswith("refs/tags/") else ref
            peeled = name.endswith("^{}")
            name = name[:-3] if peeled else name
            m = pat.match(name)
            if not m:
                continue
            ent = tags.setdefault(name, {"version": m.group(1) if m.groups() else name, "tag": name})
            if peeled or "commit" not in ent:
                ent["commit"] = sha
        if not tags:
            raise ValueError(f"{spec['repo']} 没有符合 {spec.get('match')} 的标签")
        best = max(tags.values(), key=lambda t: version_key(t["version"]))
        return best
    if kind == "github_branch":
        refs = ls_remote(spec["repo"], [f"refs/heads/{spec['branch']}"])
        sha = refs.get(f"refs/heads/{spec['branch']}")
        if not sha:
            raise ValueError(f"{spec['repo']} 没有分支 {spec['branch']}")
        return {"version": sha, "commit": sha}
    if kind == "url_text":
        text = get(spec["url"]).decode("utf-8", "replace")
        if spec.get("strip_html"):
            text = _strip_html(text)
        found = [re.sub(r"\s+", " ", m.group(1)).strip() for m in re.finditer(spec["pattern"], text, re.M)]
        if not found:
            raise ValueError(f"页面里找不到版本({spec['pattern']})")
        # pick: max = 页面上所有匹配里版本最高的(补丁列表页不保证最新的排第一)
        out = {"version": max(found, key=version_key) if spec.get("pick") == "max" else found[0]}
        if spec.get("detail"):
            d = re.search(spec["detail"], text)
            if d:
                out["detail"] = d.group(1).strip()[:80]
        return out
    if kind == "url_sha256":
        return {"version": hashlib.sha256(get(spec["url"])).hexdigest()}
    if kind == "url_json_count":
        doc = json.loads(get(spec["url"]))
        items = doc if isinstance(doc, list) else list(doc.values()) if isinstance(doc, dict) else []
        return {"version": str(sum(1 for e in items if isinstance(e, dict) and e.get(spec["field"])))}
    if kind == "local_trade2":
        from poe2radar.book_fetch import trade2_version
        return {"version": trade2_version(repo / "data/ref")}
    raise RegistryError(f"不认识的 upstream.kind:{kind}")


def is_current(current: str, up: Dict, compare: str) -> bool:
    if compare == "version":
        return version_key(current) >= version_key(up["version"])
    if compare == "commit":
        a, b = current.lower(), str(up.get("commit") or up["version"]).lower()
        return len(a) >= 7 and len(b) >= 7 and (a.startswith(b) or b.startswith(a))
    return current == up["version"]


# ---------- 按时间判断 ----------

def _parse_ts(s) -> Optional[datetime]:
    if not s:
        return None
    try:
        t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _fmt_ts(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def check_age(src: Dict, repo: Path, now: datetime) -> Dict:
    a = src["age"]
    res = {"id": src["id"], "name": src["name"], "used_by": src["used_by"]}
    if a.get("mac_fact"):
        f = repo / MAC_FACTS
        facts = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        ts = _parse_ts(facts.get(a["mac_fact"]))
        where = f"Mac 记录 {MAC_FACTS} 的 {a['mac_fact']}"
        if ts is None:
            return {**res, "status": "无法判断", "current": "-", "upstream": f"≤{a['max_hours']} 小时",
                    "error": f"{where} 还没有记录(Mac 下一轮跑完会写;一直没有说明 Mac 没在跑)",
                    "action": src["refresh"]}
    else:
        stamps = []
        for p in sorted(glob.glob(str(repo / a["json_glob"]))):
            try:
                t = _parse_ts(_dig(json.loads(Path(p).read_text(encoding="utf-8")), a["key"]))
            except ValueError:
                t = None
            if t:
                stamps.append(t)
        ts = max(stamps) if stamps else None
        if ts is None:
            return {**res, "status": "无法判断", "current": "-", "upstream": f"≤{a['max_hours']} 小时",
                    "error": f"{a['json_glob']} 里没有 {a['key']}", "action": src["refresh"]}
    hours = (now - ts).total_seconds() / 3600
    res.update(current=f"{_fmt_ts(ts)}({hours:.0f} 小时前)", upstream=f"≤{a['max_hours']} 小时")
    if hours > a["max_hours"]:
        return {**res, "status": "落后", "action": src["refresh"]}
    return {**res, "status": "最新"}


# ---------- 单个数据源 ----------

def _short(v) -> str:
    v = str(v)
    return v[:12] if re.fullmatch(r"[0-9a-f]{20,}", v) else v


def _upstream_label(spec: Dict) -> str:
    if spec.get("url"):
        return urlparse(spec["url"]).netloc or spec["url"]
    return spec.get("repo") or spec["kind"]


def check_source(src: Dict, repo: Path, get: Getter, ls_remote: LsRemote, now: datetime) -> Dict:
    if src.get("age"):
        return check_age(src, repo, now)
    res = {"id": src["id"], "name": src["name"], "used_by": src["used_by"]}
    try:
        cur = read_current(src["current"], repo)
    except Exception as ex:
        return {**res, "status": "无法判断", "current": "-", "upstream": "-",
                "error": f"读不到我们现在的版本:{ex}", "action": "修 data/ref/sources.yaml 里这条的 current"}
    res["current"] = _short(cur)
    up_spec = src["upstream"]
    notes: List[str] = []
    if isinstance(up_spec, list):
        # 多个上游(如两个补丁汇总站):各读各的,取版本最高的;读不到的写进说明,不挡住其余的。
        got, failed = [], []
        for spec in up_spec:
            label = _upstream_label(spec)
            try:
                got.append((label, read_upstream(spec, repo, get, ls_remote)))
            except Exception as ex:
                failed.append(f"{label} 读取失败({type(ex).__name__}: {str(ex)[:120]})")
        if not got:
            return {**res, "status": "读取失败", "upstream": "-", "error": ";".join(failed),
                    "action": "下次检查会再试;连续几天失败要查上游地址是不是变了"}
        up = max((u for _, u in got), key=lambda u: version_key(u["version"]))
        notes.append("各上游:" + ";".join(f"{lb} {_short(u['version'])}" for lb, u in got)
                     + ("" if not failed else ";" + ";".join(failed)) + "。")
    else:
        try:
            up = read_upstream(up_spec, repo, get, ls_remote)
        except Exception as ex:
            return {**res, "status": "读取失败", "upstream": "-", "error": f"{type(ex).__name__}: {str(ex)[:200]}",
                    "action": "下次检查会再试;连续几天失败要查上游地址是不是变了"}
    compare = src.get("compare", "equal")
    res["upstream"] = _short(up["tag"] if compare == "commit" and up.get("tag") else up["version"])
    if up.get("detail"):
        res["detail"] = up["detail"]
    if is_current(cur, up, compare):
        status = "最新"
    elif src.get("lag_is_waiting"):
        status = "等上游"
        n = github_ahead_by(up_spec["repo"], cur, up["version"]) if up_spec["kind"] == "github_branch" else None
        notes.append((f"上游比我们多 {n} 个提交。" if n is not None else "") + src["lag_is_waiting"])
    else:
        status = "落后"
        res["action"] = src["refresh"]
    w = src.get("waiting")
    if status == "最新" and w and str(w.get("while_current", cur)) == cur:
        status = "等上游"
        notes.append(w["reason"])
    it = src.get("interim")
    if it:
        rw = it["retire_when"]
        try:
            val = read_upstream(rw["upstream"], repo, get, ls_remote)["version"]
            ready = (rw["when"] == "nonzero" and val.isdigit() and int(val) > 0) or \
                    (isinstance(rw["when"], dict) and "differs" in rw["when"] and val != str(rw["when"]["differs"]))
            if ready:
                if status != "落后":
                    status = "可退役"
                    res["action"] = it["retire_steps"]
                notes.append(f"过渡做法可以退役了:{it['what']}")
            else:
                if status == "最新":
                    status = "等上游"
                notes.append(f"过渡中:{it['what']}")
        except Exception as ex:
            notes.append(f"过渡做法的退役条件读取失败({type(ex).__name__}),仍按过渡做法:{it['what']}")
    if notes:
        res["note"] = " ".join(notes)
    res["status"] = status
    return res


def check_all(repo: Path = Path("."), get: Getter = http_get, ls_remote: LsRemote = git_ls_remote,
              now: Optional[datetime] = None, registry: Optional[Path] = None) -> List[Dict]:
    repo = Path(repo)
    now = now or datetime.now(timezone.utc)
    return [check_source(s, repo, get, ls_remote, now) for s in load_registry(registry or repo / REGISTRY)]


# ---------- 报告 ----------

def summary_line(results: List[Dict]) -> str:
    counts = {k: sum(1 for r in results if r["status"] == k) for k in STATUS_ORDER}
    return "、".join(f"{k} {n} 个" for k, n in counts.items() if n)


def render_md(results: List[Dict], checked_at: str, where: str) -> str:
    out = ["# 数据新鲜度", "",
           f"- 检查时间:{checked_at}(在 {where} 上跑;登记表 data/ref/sources.yaml,程序 poe2radar/freshness.py)",
           f"- 结果:{summary_line(results)}", ""]
    act = [r for r in results if r["status"] in ("落后", "可退役", "读取失败", "无法判断")]
    if act:
        out += ["## 要处理", ""]
        for r in sorted(act, key=lambda r: STATUS_ORDER.index(r["status"])):
            line = f"- **{r['name']}**({r['status']}):我们 {r.get('current', '-')},上游 {r.get('upstream', '-')}。"
            if r.get("error"):
                line += f"原因:{r['error']}。"
            if r.get("note"):
                line += r["note"]
            out.append(line)
            if r.get("action"):
                out.append(f"  - 怎么办:{r['action']}")
        out.append("")
    wait = [r for r in results if r["status"] == "等上游"]
    if wait:
        out += ["## 等上游", ""]
        out += [f"- **{r['name']}**:我们 {r.get('current', '-')},上游 {r.get('upstream', '-')}"
                f"{'(' + r['detail'] + ')' if r.get('detail') else ''}。{r.get('note', '')}" for r in wait]
        out.append("")
    ok = [r for r in results if r["status"] == "最新"]
    if ok:
        out += ["## 最新", "", "| 数据 | 我们 | 上游 |", "|---|---|---|"]
        out += [f"| {r['name']} | {r.get('current', '-')} | {r.get('upstream', '-')} |" for r in ok]
        out.append("")
    return "\n".join(out)


def _comparable(results: List[Dict]) -> List[Dict]:
    """比较“结果变没变”时去掉按时间走的字段(几小时前)。"""
    keep = ("id", "status", "upstream", "error", "note", "action")
    return [{k: r.get(k) for k in keep} | ({"current": r.get("current")} if "小时前" not in str(r.get("current"))
                                           else {}) for r in results]


def write_reports(results: List[Dict], now: datetime, where: str, repo: Path = Path("."),
                  md: Path = REPORT_MD, js: Path = REPORT_JSON) -> bool:
    """结果有变化、或上次写入超过 HEARTBEAT_HOURS 才重写;返回是否写了。"""
    md, js = repo / md, repo / js
    if js.exists():
        try:
            old = json.loads(js.read_text(encoding="utf-8"))
            old_t = _parse_ts(old.get("checked_at"))
            if (_comparable(old.get("results") or []) == _comparable(results) and old_t
                    and now - old_t < timedelta(hours=HEARTBEAT_HOURS)):
                return False
        except ValueError:
            pass
    checked_at = _fmt_ts(now)
    js.parent.mkdir(parents=True, exist_ok=True)
    js.write_text(json.dumps({"checked_at": checked_at, "where": where, "results": results},
                             ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    md.write_text(render_md(results, checked_at, where) + "\n", encoding="utf-8")
    return True


def digest_section(path: Path = REPORT_JSON, now: Optional[datetime] = None) -> str:
    """每日摘要「数据新鲜度」一节:只列要处理的,等上游的一句带过;检查本身停了也要显出来。"""
    now = now or datetime.now(timezone.utc)
    path = Path(path)
    if not path.exists():
        return ("\n## 数据新鲜度\n\n⚠️ 还没有检查结果(reports/freshness.json):freshness 工作流没跑过或没跑成,"
                "去 GitHub Actions 看 freshness。\n")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as ex:
        return f"\n## 数据新鲜度\n\n⚠️ reports/freshness.json 读不了:{ex}\n"
    results = doc.get("results") or []
    t = _parse_ts(doc.get("checked_at"))
    out = ["", "## 数据新鲜度", ""]
    if t is None or now - t > timedelta(hours=REPORT_STALE_HOURS):
        out.append(f"⚠️ 检查结果停在 {doc.get('checked_at') or '?'},超过 {REPORT_STALE_HOURS} 小时没更新:"
                   "freshness 工作流可能没在跑,下面的结论可能过时。")
    act = [r for r in results if r.get("status") in ("落后", "可退役", "读取失败", "无法判断")]
    if not act:
        out.append(f"没有落后的数据源(检查于 {doc.get('checked_at')}:{summary_line(results)})。")
    else:
        out.append(f"检查于 {doc.get('checked_at')}:{summary_line(results)}。")
        out.append("")
        for r in sorted(act, key=lambda r: STATUS_ORDER.index(r["status"]) if r["status"] in STATUS_ORDER else 9):
            line = f"- {r['name']}({r['status']}):我们 {r.get('current', '-')},上游 {r.get('upstream', '-')}"
            if r.get("error"):
                line += f";{r['error']}"
            if r.get("action"):
                line += f"。怎么办:{r['action']}"
            out.append(line)
    wait = [r["name"] for r in results if r.get("status") == "等上游"]
    if wait:
        out += ["", "等上游跟上 1.0(详见 reports/freshness.md):" + "、".join(wait) + "。"]
    return "\n".join(out) + "\n"


# ---------- Mac 本机事实 ----------

def write_mac_facts(refdata_ok: bool, now: Optional[datetime] = None, path: Path = MAC_FACTS,
                    pob2_bin: Optional[str] = None) -> Dict:
    now = now or datetime.now(timezone.utc)
    path = Path(path)
    facts = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    facts["round_at"] = _fmt_ts(now)
    facts["refdata_ok"] = bool(refdata_ok)
    if refdata_ok:
        facts["refdata_ok_at"] = _fmt_ts(now)
    if pob2_bin:
        p = Path(pob2_bin).expanduser()
        if p.exists():
            rp = p.resolve()
            facts["pob2_bin"] = str(rp).replace(str(Path.home()), "~")
            facts["pob2_bin_mtime"] = _fmt_ts(datetime.fromtimestamp(rp.stat().st_mtime, timezone.utc))
        else:
            facts["pob2_bin"] = f"不存在:{pob2_bin}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(facts, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return facts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m poe2radar.freshness")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--where", default="本机")
    c.add_argument("--force", action="store_true", help="结果没变也重写报告")
    m = sub.add_parser("mac-facts")
    m.add_argument("--refdata-ok", type=int, choices=(0, 1), required=True)
    m.add_argument("--pob2-bin", default=os.environ.get("POB2_BIN", "~/.local/bin/pob2"))
    a = ap.parse_args(argv)
    if a.cmd == "mac-facts":
        f = write_mac_facts(bool(a.refdata_ok), pob2_bin=a.pob2_bin)
        print("已写入", MAC_FACTS, json.dumps(f, ensure_ascii=False))
        return 0
    now = datetime.now(timezone.utc)
    results = check_all(Path("."), now=now)
    for r in results:
        extra = r.get("error") or r.get("note") or ""
        print(f"[{r['status']}] {r['name']}:我们 {r.get('current', '-')},上游 {r.get('upstream', '-')} {extra}"[:300])
    if a.force and REPORT_JSON.exists():
        REPORT_JSON.unlink()
    wrote = write_reports(results, now, a.where)
    print("报告已更新" if wrote else "结果没变,报告不重写")
    return 0


if __name__ == "__main__":
    sys.exit(main())
