"""poe2radar 热键查价(P2-Task6)。在游戏 PC(Windows)上常驻;--text-file 可在任何系统上离线自测。

怎么用:游戏里悬停物品按 Ctrl+C(游戏自带的复制物品文字),再按查价键(默认 F2),鼠标旁弹出提示:
值不值得卖、建议标价(快卖/耐心)、可信度、依据;点提示打开依据链接(交易网站搜索页),8 秒后自动关。

守的边界(红线 D5):只在你按查价键时读一次剪贴板;不向游戏发送任何按键,不读屏,不读游戏内存,不碰账号。
价格数据就是本仓库(data/templates/*/latest.json、data/ref/zh-Hant.json),本机查表,不访问交易网站;
启动时和之后每 3 小时 git pull --ff-only 一次;拉到新数据或新的查价代码(poe2radar/*.py),下一次查价就用上,不用重启
(改了本文件自己才要重启)。只用 Python 标准库(ctypes + tkinter)。

  pythonw pc\\price_check.pyw [--hotkey F2] [--seconds 8] [--no-pull]
  python  pc\\price_check.pyw --text-file pc\\samples\\rare_boots.txt     (离线自测,打印结果)
"""
import argparse
import importlib
import logging
import queue
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))


def _stamp(files):
    return tuple((str(f), f.stat().st_mtime_ns, f.stat().st_size) for f in files if f.exists())


def _code_stamp():
    return _stamp(sorted((REPO / "poe2radar").glob("*.py")))


CODE_STAMP = _code_stamp()                          # 在导入之前记,之后变了就知道要重新载入
from poe2radar import appraise as ap  # noqa: E402

MOD_KEYS = {"ALT": 0x1, "CTRL": 0x2, "SHIFT": 0x4, "WIN": 0x8}
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
CF_UNICODETEXT = 13
PULL_EVERY = 3 * 3600
COLORS = {"值得卖": "#7CFC8A", "不值得": "#b0b0b0", "需人工": "#ffb347", "没有匹配的模板": "#b0b0b0"}


def parse_hotkey(spec: str):
    """'F2' / 'Ctrl+D' / 'Ctrl+Shift+F5' → (修饰键位, 虚拟键码)。"""
    mods, vk = 0, None
    for part in spec.replace(" ", "").upper().split("+"):
        if part in MOD_KEYS:
            mods |= MOD_KEYS[part]
        elif part.startswith("F") and part[1:].isdigit() and 1 <= int(part[1:]) <= 24:
            vk = 0x6F + int(part[1:])
        elif len(part) == 1 and part.isalnum():
            vk = ord(part)
        else:
            raise ValueError(f"不认识的按键:{part}")
    if vk is None:
        raise ValueError("缺少主键,如 F2 或 Ctrl+D")
    return mods, vk


def reload_appraise() -> bool:
    """重新载入查价代码;载入失败(如正好拉到一半)就留用旧的,下次查价再试。"""
    global ap
    log = logging.getLogger("price_check")
    old = {k: sys.modules.pop(k) for k in list(sys.modules) if k.startswith("poe2radar.")}
    importlib.invalidate_caches()
    try:
        ap = importlib.import_module("poe2radar.appraise")
    except Exception:
        log.exception("新的查价代码载入失败,先用旧的")
        for k in [k for k in sys.modules if k.startswith("poe2radar.")]:
            del sys.modules[k]
        sys.modules.update(old)
        return False
    log.info("查价代码有更新,已重新载入")
    return True


class Data:
    """仓库数据和查价代码;文件有变化(git pull 之后)就重新读。"""

    def __init__(self, repo: Path):
        self.repo, self.ctx, self.stamp, self.code = repo, None, None, CODE_STAMP

    def _files(self):
        return [self.repo / "data/ref/zh-Hant.json", self.repo / "data/gear/latest.json"] + \
            sorted((self.repo / "data/templates").glob("*/latest.json"))

    def get(self):
        code = _code_stamp()
        if code != self.code and reload_appraise():
            self.code, self.stamp = code, None
        stamp = _stamp(self._files())
        if stamp != self.stamp:
            self.ctx, self.stamp = ap.load_context(self.repo), stamp
        return self.ctx


def appraise_lines(text: str, data: Data, hotkey: str):
    """剪贴板文字 → (提示行, 依据链接, 结论)。"""
    if not ap.looks_like_item(text):
        return ["剪贴板里不是物品文字", f"先在游戏里悬停物品按 Ctrl+C,再按 {hotkey}"], None, "需人工"
    ctx = data.get()
    res = ap.appraise_text(text, ctx)
    latest = ctx["latest"] or {}
    lines = ap.format_tip(res, ctx["zh"], latest.get("div_ex"), values=latest.get("unit_div"))
    lines.append(f"[{latest.get('league', '?')} · 价格 {latest.get('updated', '-')}]")
    return lines, res.get("evidence_url"), res["verdict"]


# ---------- 以下只在 Windows 上用 ----------

def _win():
    import ctypes
    from ctypes import wintypes
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    u32.OpenClipboard.argtypes = [wintypes.HWND]
    u32.GetClipboardData.argtypes = [wintypes.UINT]
    u32.GetClipboardData.restype = wintypes.HANDLE
    k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k32.GlobalLock.restype = wintypes.LPVOID
    k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    k32.CreateMutexW.restype = wintypes.HANDLE
    u32.GetParent.argtypes = [wintypes.HWND]
    u32.GetParent.restype = wintypes.HWND
    u32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    u32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    return ctypes, wintypes, u32, k32


def read_clipboard() -> str:
    ctypes, _, u32, k32 = _win()
    for _ in range(20):
        if u32.OpenClipboard(None):
            break
        time.sleep(0.025)
    else:
        return ""
    try:
        h = u32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return ""
        p = k32.GlobalLock(h)
        if not p:
            return ""
        try:
            return ctypes.wstring_at(p)
        finally:
            k32.GlobalUnlock(h)
    finally:
        u32.CloseClipboard()


def cursor_pos():
    ctypes, wintypes, u32, _ = _win()
    pt = wintypes.POINT()
    u32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def hotkey_loop(mods: int, vk: int, q: "queue.Queue"):
    ctypes, wintypes, u32, _ = _win()
    if not u32.RegisterHotKey(None, 1, mods | MOD_NOREPEAT, vk):
        q.put(("error", "热键注册失败(可能被别的程序占用),换一个:--hotkey F3"))
        return
    msg = wintypes.MSG()
    while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == WM_HOTKEY:
            q.put(("hotkey", None))


def pull_loop(log):
    while True:
        try:
            r = subprocess.run(["git", "-C", str(REPO), "pull", "--ff-only", "-q"], capture_output=True, text=True,
                               timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            log.info("git pull %s %s", r.returncode, (r.stderr or "").strip()[:200])
        except Exception as e:                      # 网络/锁冲突:下次再拉
            log.warning("git pull 失败:%s", e)
        time.sleep(PULL_EVERY)


def run_gui(hotkey: str, seconds: int, pull: bool):
    import tkinter as tk

    logs = REPO / "pc" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=str(logs / "price_check.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
    log = logging.getLogger("price_check")
    ctypes, _, u32, k32 = _win()
    k32.CreateMutexW(None, False, "poe2radar-price-check")
    if ctypes.get_last_error() == 183:              # ERROR_ALREADY_EXISTS:已经在跑
        return
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    except Exception:
        pass
    mods, vk = parse_hotkey(hotkey)
    q: "queue.Queue" = queue.Queue()
    threading.Thread(target=hotkey_loop, args=(mods, vk, q), daemon=True).start()
    if pull:
        threading.Thread(target=pull_loop, args=(log,), daemon=True).start()
    data = Data(REPO)
    root = tk.Tk()
    root.withdraw()
    state = {"win": None}

    def close():
        if state["win"] is not None:
            state["win"].destroy()
            state["win"] = None

    def show(lines, url, verdict, secs):
        close()
        w = tk.Toplevel(root)
        w.withdraw()                                # 先藏着,改好窗口样式和位置再显示
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        frame = tk.Frame(w, bg="#1b1b1b", highlightbackground="#c8a35a", highlightthickness=1)
        frame.pack()
        font = ("Microsoft YaHei UI", 11)
        tk.Label(frame, text=lines[0], bg="#1b1b1b", fg="#e8dcc0", font=font, anchor="w", justify="left").pack(
            fill="x", padx=10, pady=(8, 0))
        tk.Label(frame, text=lines[1] if len(lines) > 1 else "", bg="#1b1b1b", fg=COLORS.get(verdict, "#e8dcc0"),
                 font=(font[0], 12, "bold"), anchor="w", justify="left", wraplength=560).pack(fill="x", padx=10)
        tk.Label(frame, text="\n".join(lines[2:]), bg="#1b1b1b", fg="#cfcfcf", font=(font[0], 10), anchor="w",
                 justify="left", wraplength=560).pack(fill="x", padx=10, pady=(2, 8))
        w.update_idletasks()
        try:                                        # 不抢游戏的焦点:WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
            hwnd = u32.GetParent(w.winfo_id())
            u32.SetWindowLongW(hwnd, -20, u32.GetWindowLongW(hwnd, -20) | 0x08000000 | 0x80)
        except Exception:
            pass
        x, y = cursor_pos()
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        ww, wh = w.winfo_reqwidth(), w.winfo_reqheight()
        w.geometry(f"+{min(x + 18, sw - ww - 4)}+{min(y + 18, sh - wh - 4)}")
        w.deiconify()

        def click(_e=None):
            if url:
                webbrowser.open(url)
            close()

        for widget in [w, frame] + list(frame.winfo_children()):
            widget.bind("<Button-1>", click)
        w.after(secs * 1000, lambda ww=w: (ww.destroy(), state.update(win=None)) if state["win"] is ww else None)
        state["win"] = w

    def poll():
        try:
            while True:
                kind, payload = q.get_nowait()
                if kind == "error":
                    log.error(payload)
                    show(["poe2radar 查价", payload], None, "需人工", seconds)
                    continue
                try:
                    lines, url, verdict = appraise_lines(read_clipboard(), data, hotkey)
                    log.info("查价 %s | %s", lines[0], lines[1] if len(lines) > 1 else "")
                except Exception as e:
                    log.exception("查价出错")
                    lines, url, verdict = ["poe2radar 查价出错", str(e)[:200], "详情见 pc\\logs\\price_check.log"], None, "需人工"
                show(lines, url, verdict, seconds)
        except queue.Empty:
            pass
        root.after(50, poll)

    show(["poe2radar 查价已启动", f"先悬停物品按 Ctrl+C,再按 {hotkey}"], None, "值得卖", 4)
    root.after(50, poll)
    root.mainloop()


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--hotkey", default="F2")
    p.add_argument("--seconds", type=int, default=8)
    p.add_argument("--no-pull", action="store_true")
    p.add_argument("--text-file", help="离线自测:对文件里的物品文字查价并打印")
    a = p.parse_args(argv)
    parse_hotkey(a.hotkey)
    if a.text_file:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        lines, url, _ = appraise_lines(Path(a.text_file).read_text(encoding="utf-8-sig"), Data(REPO), a.hotkey)
        print("\n".join(lines + ([url] if url else [])))
        return 0
    run_gui(a.hotkey, a.seconds, not a.no_pull)
    return 0


if __name__ == "__main__":
    sys.exit(main())
