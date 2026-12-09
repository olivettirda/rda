"""Windows 콘솔과 메모리 도우미(docs/PHASE4_PLAN.md 3장 '메모리', 11장 '빠른 편집 모드').

- disable_quick_edit(): Windows 콘솔의 빠른 편집 모드를 끕니다. 켜져 있으면 콘솔 창을 누르는 순간 출력이 멈추고
  서버도 멈춥니다. Windows 가 아니면 아무것도 하지 않습니다(ctypes 만 씀).
- available_memory_bytes(): 남은 실제 메모리(바이트). Windows 는 GlobalMemoryStatusEx 의 ullAvailPhys,
  Linux 는 /proc/meminfo 의 MemAvailable. 읽지 못하면 None 입니다(psutil 없이 표준 라이브러리만 씀).
Windows 에서의 실제 동작은 이 Linux 컨테이너에서 확인하지 못했습니다(가짜 kernel32 로 순서와 값만 시험함).
"""

import ctypes
import sys

__all__ = [
    "ENABLE_QUICK_EDIT_MODE",
    "ENABLE_EXTENDED_FLAGS",
    "quick_edit_off_mode",
    "disable_quick_edit",
    "available_memory_bytes",
]

STD_INPUT_HANDLE = -10
ENABLE_QUICK_EDIT_MODE = 0x0040
ENABLE_EXTENDED_FLAGS = 0x0080


class MEMORYSTATUSEX(ctypes.Structure):
    """Windows 의 MEMORYSTATUSEX 구조체(DWORD = 32비트, DWORDLONG = 64비트)."""
    _fields_ = [
        ("dwLength", ctypes.c_uint32),
        ("dwMemoryLoad", ctypes.c_uint32),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


def _is_windows(platform):
    return str(sys.platform if platform is None else platform).startswith("win")


def _kernel32(kernel32):
    """시험용 kernel32 가 있으면 그것을, 없으면 실제 kernel32 를 인자·돌려주는 값의 꼴을 정해 돌려줍니다."""
    if kernel32 is not None:
        return kernel32
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetStdHandle.restype = ctypes.c_void_p              # HANDLE 은 포인터 크기입니다
    k32.GetStdHandle.argtypes = [ctypes.c_int32]
    k32.GetConsoleMode.restype = ctypes.c_int32
    k32.GetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    k32.SetConsoleMode.restype = ctypes.c_int32
    k32.SetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k32.GlobalMemoryStatusEx.restype = ctypes.c_int32
    k32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(MEMORYSTATUSEX)]
    return k32


def quick_edit_off_mode(mode):
    """콘솔 입력 모드 값에서 빠른 편집을 끈 값. ENABLE_EXTENDED_FLAGS 를 켜야 빠른 편집 끄기가 적용됩니다."""
    return (int(mode) & ~ENABLE_QUICK_EDIT_MODE) | ENABLE_EXTENDED_FLAGS


def disable_quick_edit(platform=None, kernel32=None):
    """Windows 콘솔의 빠른 편집 모드를 끕니다.

    매개변수(시험용): platform 은 sys.platform 대신 쓸 값, kernel32 는 ctypes kernel32 대신 쓸 것
        (GetStdHandle, GetConsoleMode, SetConsoleMode 를 가진 것).
    돌려주는 값: 바꿨으면 True. Windows 가 아니거나, 콘솔이 없거나(창 없는 실행·입력 돌려받기), 실패하면 False.
    예외를 내지 않습니다.
    """
    if not _is_windows(platform):
        return False
    try:
        k32 = _kernel32(kernel32)
        handle = k32.GetStdHandle(STD_INPUT_HANDLE)
        if handle in (None, 0, -1, ctypes.c_void_p(-1).value):
            return False
        mode = ctypes.c_uint32(0)
        if not k32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        new = quick_edit_off_mode(mode.value)
        if new == mode.value:
            return True
        return bool(k32.SetConsoleMode(handle, ctypes.c_uint32(new)))
    except (OSError, AttributeError, ValueError, TypeError):
        return False


def _meminfo_available(path):
    try:
        with open(path, encoding="ascii", errors="replace") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    parts = line.split()
                    value = int(parts[1])
                    unit = parts[2].lower() if len(parts) > 2 else "b"
                    scale = {"kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3, "b": 1}.get(unit)
                    if scale is None or value < 0:
                        return None
                    return value * scale
    except (OSError, ValueError, IndexError):
        return None
    return None


def available_memory_bytes(platform=None, kernel32=None, meminfo_path="/proc/meminfo"):
    """남은 실제 메모리(바이트, int). 읽지 못하면 None.

    Windows: GlobalMemoryStatusEx 의 ullAvailPhys(페이지 파일은 넣지 않음).
    그 밖: meminfo_path(기본 /proc/meminfo)의 'MemAvailable:' 줄(kB). 없거나 읽지 못하면 None(macOS 등).
    매개변수 platform, kernel32 는 시험용입니다. 예외를 내지 않습니다.
    """
    if _is_windows(platform):
        try:
            k32 = _kernel32(kernel32)
            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if not k32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return None
            return int(stat.ullAvailPhys)
        except (OSError, AttributeError, ValueError, TypeError):
            return None
    return _meminfo_available(meminfo_path)
