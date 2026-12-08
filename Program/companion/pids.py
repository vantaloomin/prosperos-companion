"""Whether a process the app wrote down is still there: a LoRA trainer (companion/lora/training.py), or another
running copy of the Companion (companion/world_locks.py)."""
import os
import sys


def alive(pid: int | None) -> bool:
    """Whether a recorded process still exists, without touching it."""
    if not pid:
        return False
    if sys.platform == 'win32':
        import ctypes
        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259  # STILL_ACTIVE
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
