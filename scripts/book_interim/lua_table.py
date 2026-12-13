"""最小 Lua 表解析器:只认 PoB 生成的数据文件(return { ... },键 [n]= / ["s"]= / name=,值为字符串、数字、布尔、表)。"""
import re

_TOK = re.compile(r'\s+|--[^\n]*|"(?:\\.|[^"\\])*"|\[|\]|\{|\}|=|,|;|-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?|[A-Za-z_][A-Za-z0-9_]*')


def _tokens(s):
    pos, n = 0, len(s)
    while pos < n:
        m = _TOK.match(s, pos)
        if not m:
            raise ValueError(f"bad char at {pos}: {s[pos:pos+30]!r}")
        t = m.group(0)
        pos = m.end()
        if t[0].isspace() or t.startswith("--"):
            continue
        yield t


def _str(t):
    return bytes(t[1:-1], "utf-8").decode("unicode_escape").encode("latin-1").decode("utf-8")


def parse(s):
    toks = list(_tokens(s))
    i = 0
    if toks[0] == "return":
        i = 1

    def value(i):
        t = toks[i]
        if t == "{":
            return table(i + 1)
        if t[0] == '"':
            return _str(t), i + 1
        if t in ("true", "false"):
            return t == "true", i + 1
        if t == "nil":
            return None, i + 1
        if re.match(r"-?\d", t):
            return (float(t) if any(c in t for c in ".eE") else int(t)), i + 1
        raise ValueError(f"unexpected {t!r} at token {i}")

    def table(i):
        out, auto = {}, 1
        while toks[i] != "}":
            if toks[i] == "[":
                k, i = value(i + 1)
                assert toks[i] == "]" and toks[i + 1] == "=", toks[i:i + 2]
                v, i = value(i + 2)
            elif re.match(r"[A-Za-z_]", toks[i]) and toks[i + 1] == "=":
                k = toks[i]
                v, i = value(i + 2)
            else:
                k = auto
                auto += 1
                v, i = value(i)
            out[k] = v
            if toks[i] in (",", ";"):
                i += 1
        return out, i + 1

    v, _ = value(i)
    return v


def arr(t):
    """{1=..,2=..} → list(按整数键顺序);其它原样返回。"""
    if isinstance(t, dict) and t and all(isinstance(k, int) for k in t):
        return [t[k] for k in sorted(t)]
    return t
