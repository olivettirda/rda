"""plantimg/app/winconsole.py: 빠른 편집 끄기와 남은 메모리(PHASE4_PLAN 3·11장).

이 컨테이너는 Linux 입니다. Windows 쪽은 가짜 kernel32 로 부르는 순서와 값 계산만 봅니다(실제 콘솔·메모리는 확인하지
못함). Linux 쪽은 실제 /proc/meminfo 와 가짜 파일로 봅니다.
"""

import ctypes
import sys

import pytest

from plantimg.app import winconsole as WC


class FakeKernel32:
    """GetStdHandle·GetConsoleMode·SetConsoleMode·GlobalMemoryStatusEx 흉내. byref 로 받은 값은 _obj 로 씁니다."""

    def __init__(self, mode=0x01F7, handle=44, ok=True, avail=123456789):
        self.mode, self.handle, self.ok, self.avail = mode, handle, ok, avail
        self.calls = []

    def GetStdHandle(self, which):
        self.calls.append(("GetStdHandle", which))
        return self.handle

    def GetConsoleMode(self, handle, ref):
        self.calls.append(("GetConsoleMode", handle))
        ref._obj.value = self.mode
        return 1 if self.ok else 0

    def SetConsoleMode(self, handle, mode):
        self.calls.append(("SetConsoleMode", handle, int(getattr(mode, "value", mode))))
        self.mode = int(getattr(mode, "value", mode))
        return 1

    def GlobalMemoryStatusEx(self, ref):
        stat = ref._obj
        self.calls.append(("GlobalMemoryStatusEx", stat.dwLength))
        if not self.ok:
            return 0
        stat.ullAvailPhys = self.avail
        return 1


def test_quick_edit_bits():
    assert WC.ENABLE_QUICK_EDIT_MODE == 0x40 and WC.ENABLE_EXTENDED_FLAGS == 0x80
    assert WC.quick_edit_off_mode(0x01F7) == 0x01B7          # 0x40 끔, 0x80 켬, 나머지는 그대로
    assert WC.quick_edit_off_mode(0x0000) == 0x0080


def test_disable_quick_edit_does_nothing_outside_windows():
    k = FakeKernel32()
    assert WC.disable_quick_edit(platform="linux", kernel32=k) is False
    assert k.calls == []
    if not sys.platform.startswith("win"):
        assert WC.disable_quick_edit() is False


def test_disable_quick_edit_with_fake_kernel32():
    k = FakeKernel32(mode=0x01F7)
    assert WC.disable_quick_edit(platform="win32", kernel32=k) is True
    assert k.calls[0] == ("GetStdHandle", -10)
    assert k.calls[-1] == ("SetConsoleMode", 44, 0x01B7)
    assert k.mode & WC.ENABLE_QUICK_EDIT_MODE == 0


def test_disable_quick_edit_without_console_is_false():
    assert WC.disable_quick_edit(platform="win32", kernel32=FakeKernel32(handle=None)) is False
    assert WC.disable_quick_edit(platform="win32", kernel32=FakeKernel32(handle=-1)) is False
    k = FakeKernel32(ok=False)
    assert WC.disable_quick_edit(platform="win32", kernel32=k) is False
    assert not any(c[0] == "SetConsoleMode" for c in k.calls)


def test_windows_memory_with_fake_kernel32():
    k = FakeKernel32(avail=8 * 1024 ** 3)
    assert WC.available_memory_bytes(platform="win32", kernel32=k) == 8 * 1024 ** 3
    assert k.calls == [("GlobalMemoryStatusEx", ctypes.sizeof(WC.MEMORYSTATUSEX))]
    assert ctypes.sizeof(WC.MEMORYSTATUSEX) == 64                # Windows 구조체 크기와 같음
    assert WC.available_memory_bytes(platform="win32", kernel32=FakeKernel32(ok=False)) is None


def test_linux_meminfo_parsing(tmp_path):
    p = tmp_path / "meminfo"
    p.write_text("MemTotal:       16384000 kB\nMemFree:         1000 kB\nMemAvailable:    8000000 kB\n",
                 encoding="ascii")
    assert WC.available_memory_bytes(platform="linux", meminfo_path=str(p)) == 8000000 * 1024
    p.write_text("MemTotal:       16384000 kB\n", encoding="ascii")
    assert WC.available_memory_bytes(platform="linux", meminfo_path=str(p)) is None
    p.write_text("MemAvailable: 많음 kB\n", encoding="utf-8")
    assert WC.available_memory_bytes(platform="linux", meminfo_path=str(p)) is None
    assert WC.available_memory_bytes(platform="linux", meminfo_path=str(tmp_path / "없음")) is None


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux 의 /proc/meminfo 를 봅니다.")
def test_real_linux_memory_is_positive():
    value = WC.available_memory_bytes()
    assert isinstance(value, int) and value > 0
