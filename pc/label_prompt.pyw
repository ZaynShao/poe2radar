"""退出游戏后的价签确认框和完成提示(用户 2026-12-17 要求)。由 watch_game_exit.ps1 -Ask 启动。
右下角一个小窗,依次显示:要不要更新 → 正在更新 → 结果。
- 点“更新价签”才运行后面给的脚本;点“这次不用”就不写,下次退出游戏再问。不点就一直等着,不会自己写。
- 还没点游戏又开了:窗口自己关掉,不写。
- 写成功的提示 20 秒后自动关,游戏一开也会关;“这次没写”20 秒后关;出错的一直留着,直到点掉。
窗口不抢焦点,不会误吃键盘输入。只用标准库。

用法:pyw -3 label_prompt.pyw <脚本.ps1> [脚本参数...]
退出码:10 = 用户选了不写,11 = 没确认游戏又开了,其余 = 脚本自己的退出码。
"""
import json
import subprocess
import sys
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple

LAST_RUN = Path(__file__).resolve().parent / "work" / "last-run.json"   # update_price_labels.ps1 每次写完游戏就更新它
DECLINED, REOPENED = 10, 11
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
OK, NEUTRAL, BAD = "#7CFC8A", "#e8dcc0", "#ffb347"
LOG_HINT = "日志在 pc\\logs,可以让 PC 端的 Claude 看一下"


def read_last_run(path: Path = LAST_RUN) -> Optional[Dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):               # 没有,或正好写到一半
        return None


def describe(last: Optional[Dict], code: Optional[int]) -> Tuple[str, List[str], str]:
    """本次运行的结果 → (标题, 说明, 颜色)。last 为 None = 脚本没留下本次的结果,只能看退出码。"""
    if last is None:
        if code == 2:
            return "这次没写", ["已经有一个价签更新在运行,等它写完就行"], NEUTRAL
        return "价签没写成", [f"脚本没有留下结果(退出码 {code})", LOG_HINT], BAD
    status, detail = last.get("status"), last.get("detail") or ""
    if status == "完成":
        if last.get("unchanged"):
            return "价签已是最新", ["游戏里的名字不用改,可以开游戏了"], OK
        n = last.get("patched_names")
        return "价签已更新", [(f"写了 {n} 个名字," if n else "") + "可以开游戏了"], OK
    if status == "演练":
        return "演练完成", ["没有写游戏"], NEUTRAL
    if status == "跳过":
        return "这次没写", [detail, "下次退出游戏时会再问"], NEUTRAL
    return "价签没写成", [detail, LOG_HINT], BAD


def game_running() -> bool:
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq PathOfExile*", "/FO", "CSV", "/NH"],
                       capture_output=True, creationflags=NO_WINDOW)
    return b"PathOfExile" in r.stdout


# ---------- 以下只在 Windows 上用 ----------

class Prompt:
    def __init__(self, command: List[str], last_run: Path = LAST_RUN):
        import ctypes
        import tkinter as tk
        from ctypes import wintypes
        self.tk, self.ctypes, self.wintypes = tk, ctypes, wintypes
        self.u32 = ctypes.WinDLL("user32")
        self.u32.GetParent.argtypes, self.u32.GetParent.restype = [wintypes.HWND], wintypes.HWND
        self.u32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        self.u32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        self.u32.GetForegroundWindow.restype = wintypes.HWND
        self.u32.SetForegroundWindow.argtypes = [wintypes.HWND]
        try:
            ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
        except Exception:
            pass
        self.command, self.last_run = command, last_run
        self.code, self.proc, self.stage, self.before = DECLINED, None, "ask", None
        self.close_on_game = True
        self.buttons: Dict[str, object] = {}
        self.game_is_back, self.done = threading.Event(), threading.Event()
        front = self.u32.GetForegroundWindow()
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.update()
        if front and self.u32.GetForegroundWindow() != front:   # Tk 第一次初始化会抢焦点(2026-12-17 实测),还回去
            self.u32.SetForegroundWindow(front)
        self.frame = None

    def show(self, title: str, lines: List[str], color: str, buttons):
        tk, bg = self.tk, "#1b1b1b"
        if self.frame is not None:
            self.frame.destroy()
        self.frame = f = tk.Frame(self.root, bg=bg, highlightbackground="#c8a35a", highlightthickness=1)
        f.pack()
        font = "Microsoft YaHei UI"
        tk.Label(f, text="poe2radar 价签", bg=bg, fg="#9a9a9a", font=(font, 9), anchor="w").pack(
            fill="x", padx=16, pady=(12, 0))
        tk.Label(f, text=title, bg=bg, fg=color, font=(font, 13, "bold"), anchor="w").pack(fill="x", padx=16, pady=(2, 2))
        tk.Label(f, text="\n".join(x for x in lines if x), bg=bg, fg="#cfcfcf", font=(font, 10), anchor="w", justify="left",
                 wraplength=420).pack(fill="x", padx=16, pady=(0, 12))
        self.buttons = {}
        if buttons:
            row = tk.Frame(f, bg=bg)
            row.pack(fill="x", padx=16, pady=(0, 14))
            for i, (text, action) in enumerate(buttons):
                main = i == 0
                b = tk.Button(row, text=text, command=action, font=(font, 10), relief="flat", bd=0, padx=16, pady=5,
                              takefocus=0, cursor="hand2", bg="#c8a35a" if main else "#3a3a3a",
                              fg="#1b1b1b" if main else "#e0e0e0", activebackground="#dcb96e" if main else "#4a4a4a",
                              activeforeground="#1b1b1b" if main else "#ffffff")
                b.pack(side="left", padx=(0, 10))
                self.buttons[text] = b
        self._place()

    def _place(self):
        r = self.root
        r.update_idletasks()
        try:                                    # 不抢焦点:WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
            hwnd = self.u32.GetParent(r.winfo_id()) or r.winfo_id()
            self.u32.SetWindowLongW(hwnd, -20, self.u32.GetWindowLongW(hwnd, -20) | 0x08000000 | 0x80)
        except Exception:
            pass
        area = self.wintypes.RECT()             # 主屏去掉任务栏后的区域
        if not self.u32.SystemParametersInfoW(0x30, 0, self.ctypes.byref(area), 0):
            area.right, area.bottom = r.winfo_screenwidth(), r.winfo_screenheight()
        r.geometry(f"+{area.right - r.winfo_reqwidth() - 16}+{area.bottom - r.winfo_reqheight() - 16}")
        r.deiconify()

    def ask(self):
        last = read_last_run(self.last_run) or {}
        when = str(last.get("time") or "")[5:16].replace("T", " ")
        self.show("游戏已退出,要现在更新价签吗?",
                  ["拉最新价格写进游戏里的物品名,一般半分钟内写完。", f"上次运行:{when} {last.get('status', '')}" if when else ""],
                  NEUTRAL, [("更新价签", self.start), ("这次不用", self.close)])

    def start(self):
        self.stage, self.before = "run", self._mark()
        self.show("正在更新价签…", ["写完会在这里提示,先别开游戏。"], NEUTRAL, [])
        self.proc = subprocess.Popen(self.command, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _mark(self):
        try:
            return self.last_run.stat().st_mtime_ns
        except OSError:
            return None

    def finish(self, last: Optional[Dict], code: Optional[int]):
        self.stage = "result"
        title, lines, color = describe(last, code)
        self.show(title, lines, color, [("知道了", self.close)])
        self.close_on_game = color == OK        # 没写成的原因要让用户看到,游戏开了也不立刻收走
        if color != BAD:
            self.root.after(20000, self.close)

    def close(self):
        self.root.quit()

    def tick(self):
        if self.stage == "run":
            # 结果在写完游戏时就有了,后面脚本还要推送状态(网络差时要几分钟),不用等它
            code = self.proc.poll()
            last = read_last_run(self.last_run) if self._mark() != self.before else None
            if last is not None or code is not None:
                self.finish(last, code)
        elif self.game_is_back.is_set() and self.close_on_game:
            if self.stage == "ask":
                self.code = REOPENED
            self.close()
            return
        self.root.after(300, self.tick)

    def _watch_game(self):
        while not self.done.is_set():
            if self.stage != "run":
                (self.game_is_back.set if game_running() else self.game_is_back.clear)()
            self.done.wait(3)

    def run(self) -> int:
        self.ask()
        threading.Thread(target=self._watch_game, daemon=True).start()
        self.root.after(300, self.tick)
        self.root.mainloop()
        self.done.set()
        self.root.destroy()
        return self.proc.wait() if self.proc else self.code   # 提示关了也等脚本推送完


if __name__ == "__main__":
    sys.exit(Prompt(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", *sys.argv[1:]]).run())
