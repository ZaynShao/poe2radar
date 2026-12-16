"""无窗口运行一个 PowerShell 脚本(给计划任务用)。
powershell.exe -WindowStyle Hidden 在默认终端是 Windows Terminal 时仍会弹出窗口,用户一关,常驻的监视也跟着被关掉
(2026-12-16 实测,任务结果 0xC000013A)。这里用 pythonw + CREATE_NO_WINDOW,从头到尾没有窗口。
停止计划任务只会结束本进程,所以把自己放进“关闭即结束全部成员”的作业对象,PowerShell 子进程随之一起结束。
用法:pyw -3 run_hidden.pyw <脚本.ps1> [脚本参数...]
"""
import ctypes
import subprocess
import sys
from ctypes import wintypes


class _Basic(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]


class _Extended(ctypes.Structure):
    _fields_ = [("Basic", _Basic), ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t)]


def tie_children_to_me():
    """本进程结束(包括被强制结束)时,系统关闭作业句柄并结束所有子进程。句柄故意不关。"""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = k.CreateJobObjectW(None, None)
    info = _Extended()
    info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not (job and k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
            and k.AssignProcessToJobObject(job, k.GetCurrentProcess())):
        raise ctypes.WinError(ctypes.get_last_error())


if __name__ == "__main__":
    tie_children_to_me()
    cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", *sys.argv[1:]]
    sys.exit(subprocess.run(cmd, creationflags=subprocess.CREATE_NO_WINDOW).returncode)
