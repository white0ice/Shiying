"""进程生命周期和跨平台文件名。"""
import ctypes
import os
import re
import signal
import subprocess
from tempfile import TemporaryDirectory


def filename(value):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', value).strip(' .')
    if re.fullmatch(r'(?i)(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³]|conin\$|conout\$)', value.split('.')[0].rstrip()):
        value = '_' + value
    return value or '作品'


def scratch(folder):
    # 父进程可为单次任务提供一个独占的临时目录，取消后由父进程回收。
    return TemporaryDirectory(dir=os.environ.get('SHIYING_SCRATCH') or folder, prefix='.拾影-')


def run_tool(args, **kwargs):
    return subprocess.run(args, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), **kwargs)


def prepare_process():
    if os.name != 'nt':
        if os.getpgrp() != os.getpid():
            os.setpgid(0, 0)
        def cancel(*_):
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            os.killpg(os.getpid(), signal.SIGTERM)
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, cancel)
        return
    # 每个引擎一个 Windows Job。其句柄仅由本进程持有，取消时随进程关闭并终止 FFmpeg。
    from ctypes import wintypes as w
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
    k.CreateJobObjectW.restype = w.HANDLE
    k.GetCurrentProcess.restype = w.HANDLE
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
    k.CloseHandle.argtypes = [w.HANDLE]
    job = k.CreateJobObjectW(None, None)
    if job:
        # JOBOBJECT_EXTENDED_LIMIT_INFORMATION 在 Win64 的大小为 144，LimitFlags 在偏移 16。
        limits = ctypes.create_string_buffer(144)
        w.DWORD.from_buffer(limits, 16).value = 0x2000
        if not (k.SetInformationJobObject(job, 9, limits, ctypes.sizeof(limits)) and
                k.AssignProcessToJobObject(job, k.GetCurrentProcess())):
            k.CloseHandle(job)
