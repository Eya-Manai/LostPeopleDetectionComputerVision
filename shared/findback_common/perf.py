"""Windows: keep background AI processes on the fast cores.

On hybrid Intel CPUs (P-cores + E-cores), Windows applies "power throttling" (EcoQoS) to processes that
have no visible window, especially on battery: they get moved to the slow efficiency cores. A console
service like ours looks exactly like that. This opts the current process out. No-op elsewhere.
"""
import ctypes
import sys

PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1
ProcessPowerThrottling = 4


class _State(ctypes.Structure):
    _fields_ = [("Version", ctypes.c_ulong), ("ControlMask", ctypes.c_ulong), ("StateMask", ctypes.c_ulong)]


def disable_power_throttling() -> bool:
    if sys.platform != "win32":
        return False
    try:
        st = _State(PROCESS_POWER_THROTTLING_CURRENT_VERSION, PROCESS_POWER_THROTTLING_EXECUTION_SPEED, 0)
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE              # 64-bit handle, not a C int
        k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k32.SetProcessInformation.restype = wintypes.BOOL
        return bool(k32.SetProcessInformation(k32.GetCurrentProcess(), ProcessPowerThrottling,
                                              ctypes.byref(st), ctypes.sizeof(st)))
    except Exception:
        return False
