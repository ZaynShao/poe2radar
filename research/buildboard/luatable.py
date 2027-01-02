"""极简 Lua 表解析:只支持 PoB 数据文件用到的写法(return { key=值, [n]=值, "字符串", 数字, true/false/nil, 嵌套表 })。"""
import re

_TOK = re.compile(r'\s*(?:(--[^\n]*)|("(?:[^"\\]|\\.)*")|(-?\d+\.?\d*(?:[eE][-+]?\d+)?)|([A-Za-z_][A-Za-z0-9_]*)|(\[|\]|\{|\}|=|,|;))')


def parse(text):
    pos = text.index("{")
    toks = []
    i = pos
    n = len(text)
    while i < n:
        m = _TOK.match(text, i)
        if not m:
            if text[i:].strip() == "":
                break
            raise ValueError("无法解析: %r" % text[i:i + 40])
        i = m.end()
        if m.group(1):
            continue
        if m.group(2) is not None:
            toks.append(("s", bytes(m.group(2)[1:-1], "utf-8").decode("unicode_escape").encode("latin-1").decode("utf-8") if "\\" in m.group(2) else m.group(2)[1:-1]))
        elif m.group(3) is not None:
            v = m.group(3)
            toks.append(("n", float(v) if ("." in v or "e" in v or "E" in v) else int(v)))
        elif m.group(4) is not None:
            toks.append(("id", m.group(4)))
        else:
            toks.append(("p", m.group(5)))
    idx = [0]

    def value():
        k, v = toks[idx[0]]
        if k == "p" and v == "{":
            return table()
        idx[0] += 1
        if k in ("s", "n"):
            return v
        if k == "id":
            return {"true": True, "false": False, "nil": None}.get(v, v)
        raise ValueError("意外的记号 %r" % (v,))

    def table():
        idx[0] += 1  # {
        d = {}
        auto = 1
        while True:
            k, v = toks[idx[0]]
            if k == "p" and v == "}":
                idx[0] += 1
                break
            if k == "p" and v in (",", ";"):
                idx[0] += 1
                continue
            if k == "p" and v == "[":
                idx[0] += 1
                key = value()
                idx[0] += 2  # ] =
                d[key] = value()
            elif k == "id" and toks[idx[0] + 1] == ("p", "="):
                idx[0] += 2
                d[v] = value()
            else:
                d[auto] = value()
                auto += 1
        return d

    return value()


def as_list(d):
    """把 {1:..,2:..} 形式的表转成 list。"""
    return [d[k] for k in sorted(k for k in d if isinstance(k, int))] if isinstance(d, dict) else []
