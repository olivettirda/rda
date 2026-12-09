"""plantimg/app/dialogs.py: 대화상자 고르는 순서와 결과 해석(PHASE4_PLAN 6장 '대화상자', 13장).

이 컨테이너(Linux)에는 tkinter 도 PowerShell 도 없습니다. 그래서 프로세스 실행기를 가짜로 바꿔 넣어
tkinter → PowerShell(Windows 에서만) → no_dialog 순서, \\uXXXX JSON·Base64 해석, 취소, busy 를 봅니다.
tkinter 쪽 자식 코드는 가짜 tkinter 꾸러미를 앞에 둔 실제 파이썬 프로세스로도 돌려 봅니다.
"""

import base64
import importlib.util
import json
import os
import subprocess
import sys
import threading

import pytest

from plantimg.app import dialogs as D

KO_PATH = "D:/사진/2026 현미 (1차)/현미_01.tif"
KO_PATH_WIN = "D:\\사진\\2026 현미 (1차)\\현미_01.tif"


def tk_stdout(status, paths=(), detail=""):
    """tkinter 자식 프로세스가 쓰는 꼴 그대로의 표준 출력(ensure_ascii JSON 한 줄)."""
    obj = {"status": status, "paths": list(paths), "plantimg_dialog": 1}
    if detail:
        obj["detail"] = detail
    return b"other line\n" + json.dumps(obj, ensure_ascii=True).encode("ascii") + b"\n"


def ps_stdout(paths):
    return ("PLANTIMG_OK " + base64.b64encode("\n".join(paths).encode("utf-8")).decode("ascii") + "\r\n").encode("ascii")


class FakeRunner:
    """argv[0] 로 tkinter(파이썬)인지 PowerShell 인지 가려 정해 둔 답을 돌려주고, 부른 순서를 적습니다."""

    def __init__(self, tk=None, ps=None):
        self.tk = tk
        self.ps = ps
        self.calls = []

    def __call__(self, argv, timeout):
        which = "powershell" if os.path.basename(argv[0]).lower().startswith("powershell") else "tkinter"
        self.calls.append(which)
        answer = self.tk if which == "tkinter" else self.ps
        if isinstance(answer, BaseException):
            raise answer
        if callable(answer):
            return answer(argv, timeout)
        if answer is None:
            raise FileNotFoundError(argv[0])
        return answer


def test_tkinter_first_and_unicode_escapes_are_decoded():
    out = tk_stdout("ok", [KO_PATH, "D:/사진/😀 이모지.png"])
    assert all(b < 128 for b in out)                          # 표준 출력은 ASCII 뿐(\uXXXX)
    run = FakeRunner(tk=(0, out, b""))
    res = D.open_dialog("files", runner=run, platform="win32", python="python.exe")
    assert run.calls == ["tkinter"]
    assert res["status"] == "ok" and res["method"] == "tkinter"
    assert res["paths"] == [KO_PATH_WIN, "D:\\사진\\😀 이모지.png"]
    assert res["message"] == "" and res["advice"] == ""


def test_folder_on_linux_keeps_posix_paths():
    run = FakeRunner(tk=(0, tk_stdout("ok", ["/home/사용자/사진 (1차)/"]), b""))
    res = D.open_dialog("folder", runner=run, platform="linux", python="python3")
    assert res["status"] == "ok" and res["paths"] == ["/home/사용자/사진 (1차)"]


def test_powershell_used_when_tkinter_missing_on_windows_and_base64_decoded():
    tk_missing = (0, tk_stdout("unavailable", detail="ModuleNotFoundError: No module named 'tkinter'"), b"")
    paths = ["D:\\사진\\현미_01.tif", "D:\\사진\\뷁 똠방각하 (cp949 밖).tif", "D:\\사진\\😀.png"]
    run = FakeRunner(tk=tk_missing, ps=(0, ps_stdout(paths), b""))
    res = D.open_dialog("files", runner=run, platform="win32", python="python.exe")
    assert run.calls == ["tkinter", "powershell"]
    assert res["status"] == "ok" and res["method"] == "powershell" and res["paths"] == paths
    assert [t["method"] for t in res["tried"]] == ["tkinter", "powershell"]
    assert res["tried"][0]["outcome"] == "unavailable" and "tkinter" in res["tried"][0]["detail"]


def test_powershell_not_tried_outside_windows():
    run = FakeRunner(tk=(0, tk_stdout("unavailable"), b""), ps=(0, ps_stdout(["/a.tif"]), b""))
    res = D.open_dialog("files", runner=run, platform="linux", python="python3")
    assert run.calls == ["tkinter"]
    assert res["status"] == "no_dialog"


def test_no_dialog_when_both_fail():
    run = FakeRunner(tk=FileNotFoundError("python.exe"), ps=None)
    res = D.open_dialog("folder", runner=run, platform="win32", python="python.exe")
    assert run.calls == ["tkinter", "powershell"]
    assert res["status"] == "no_dialog" and res["paths"] == [] and res["method"] is None
    assert res["message"] + " " + res["advice"] == "이 PC에서는 파일 선택 창을 열 수 없습니다. 파일이나 폴더 경로를 붙여 넣어 주십시오."
    assert [t["outcome"] for t in res["tried"]] == ["unavailable", "unavailable"]


def test_tkinter_crash_falls_back_to_powershell():
    run = FakeRunner(tk=(1, b"Traceback ...\n", b"_tkinter.TclError: no display"),
                     ps=(0, ps_stdout(["D:\\사진"]), b""))
    res = D.open_dialog("folder", runner=run, platform="win32", python="python.exe")
    assert res["status"] == "ok" and res["method"] == "powershell" and res["paths"] == ["D:\\사진"]
    assert res["tried"][0]["outcome"] == "error" and "TclError" in res["tried"][0]["detail"]


def test_broken_base64_counts_as_failure():
    run = FakeRunner(tk=(0, tk_stdout("unavailable"), b""), ps=(0, b"PLANTIMG_OK @@@not base64@@@\n", b""))
    res = D.open_dialog("files", runner=run, platform="win32", python="python.exe")
    assert res["status"] == "no_dialog" and res["tried"][1]["outcome"] == "error"


@pytest.mark.parametrize("which", ["tkinter", "powershell"])
def test_cancel_stops_without_trying_next(which):
    if which == "tkinter":
        run = FakeRunner(tk=(0, tk_stdout("cancelled"), b""), ps=(0, ps_stdout(["D:\\a.tif"]), b""))
    else:
        run = FakeRunner(tk=(0, tk_stdout("unavailable"), b""), ps=(0, b"PLANTIMG_CANCEL\r\n", b""))
    res = D.open_dialog("files", runner=run, platform="win32", python="python.exe")
    assert res["status"] == "cancelled" and res["method"] == which and res["paths"] == []
    assert res["message"] == "" and run.calls[-1] == which


def test_empty_ok_is_cancel():
    run = FakeRunner(tk=(0, tk_stdout("ok", []), b""))
    assert D.open_dialog("files", runner=run, platform="linux", python="p")["status"] == "cancelled"


def test_timeout_is_cancel_with_message_and_no_second_dialog():
    run = FakeRunner(tk=subprocess.TimeoutExpired("python", 5), ps=(0, ps_stdout(["D:\\a.tif"]), b""))
    res = D.open_dialog("files", runner=run, platform="win32", python="python.exe", timeout=5)
    assert run.calls == ["tkinter"]
    assert res["status"] == "cancelled" and res["message"].endswith("다.") and res["advice"].endswith("십시오.")
    assert res["tried"][0]["outcome"] == "timeout"


def test_busy_while_another_dialog_is_open():
    started, release = threading.Event(), threading.Event()

    def slow(argv, timeout):
        started.set()
        assert release.wait(5)
        return 0, tk_stdout("ok", ["/a/현미.tif"]), b""

    results = []
    th = threading.Thread(target=lambda: results.append(
        D.open_dialog("files", runner=FakeRunner(tk=slow), platform="linux", python="p")))
    th.start()
    assert started.wait(5)
    calls = FakeRunner(tk=(0, tk_stdout("ok", ["/b.tif"]), b""))
    busy = D.open_dialog("folder", runner=calls, platform="linux", python="p")
    assert busy["status"] == "busy" and calls.calls == []          # 기다리지도, 새로 띄우지도 않음
    assert busy["message"].endswith("다.") and busy["advice"].endswith("십시오.")
    release.set()
    th.join(5)
    assert results[0]["status"] == "ok" and results[0]["paths"] == ["/a/현미.tif"]
    # 끝난 뒤에는 다시 열 수 있습니다(잠금이 풀림).
    assert D.open_dialog("files", runner=calls, platform="linux", python="p")["status"] == "ok"


def test_lock_released_after_runner_exception():
    def boom(argv, timeout):
        raise RuntimeError("뜻밖의 오류")

    with pytest.raises(RuntimeError):
        D.open_dialog("files", runner=boom, platform="linux", python="p")
    run = FakeRunner(tk=(0, tk_stdout("cancelled"), b""))
    assert D.open_dialog("files", runner=run, platform="linux", python="p")["status"] == "cancelled"


def test_module_variable_runner_can_be_replaced(monkeypatch):
    run = FakeRunner(tk=(0, tk_stdout("ok", ["/x/사진.png"]), b""))
    monkeypatch.setattr(D, "RUNNER", run)
    assert D.open_dialog("files", platform="linux", python="p")["paths"] == ["/x/사진.png"]
    assert run.calls == ["tkinter"]


def test_bad_kind():
    with pytest.raises(ValueError):
        D.open_dialog("file")


def test_commands_are_ascii_and_carry_korean_safely():
    argv = D.tk_command("files", "D:\\사진\\2026 현미 (1차)", python="python.exe")
    assert argv[:3] == ["python.exe", "-I", "-c"]
    assert all(ord(c) < 128 for a in argv[1:] for c in a)
    opts = json.loads(argv[4])
    assert opts["kind"] == "files" and opts["title"] == "사진 파일 고르기"
    assert opts["initial_dir"] == "D:\\사진\\2026 현미 (1차)"

    ps = D.powershell_command("folder", "D:\\사진\\2026 현미 (1차)")
    assert os.path.basename(ps[0]).lower() == "powershell.exe" and "-STA" in ps and "-EncodedCommand" in ps
    script = base64.b64decode(ps[-1]).decode("utf-16-le")
    assert "@@" not in script and "$kind = 'folder'" in script
    b64s = [part.split("'")[0] for part in script.split("Dec '")[1:]]
    decoded = [base64.b64decode(b).decode("utf-8") for b in b64s]
    assert "사진이 든 폴더 고르기" in decoded and "D:\\사진\\2026 현미 (1차)" in decoded


def test_parsers_directly():
    assert D.parse_tk_output(b"") == ("error", [], "결과 줄이 없습니다.")
    assert D.parse_tk_output(b'{"status": "ok", "paths": ["/a"]}\n')[0] == "error"     # 표시가 없는 JSON 은 무시
    assert D.parse_tk_output(tk_stdout("ok", ["/\uc0ac\uc9c4"]))[1] == ["/사진"]
    assert D.parse_powershell_output(b"PLANTIMG_UNAVAILABLE\n")[0] == "unavailable"
    assert D.parse_powershell_output(b"junk\r\n" + ps_stdout(["D:\\a", "", "D:\\b"]))[1] == ["D:\\a", "D:\\b"]
    bad_utf8 = b"PLANTIMG_OK " + base64.b64encode(b"\xff\xfe") + b"\n"
    assert D.parse_powershell_output(bad_utf8)[0] == "error"


# ---------------------------------------------------------------------------
# tkinter 자식 코드를 실제 파이썬 프로세스로 돌려 봄
# ---------------------------------------------------------------------------

FAKE_TK_INIT = '''
import json, os
class _TkCore:
    def splitlist(self, value):
        return tuple(value)
class Tk:
    def __init__(self):
        if os.environ.get("FAKE_TK_FAIL"):
            raise RuntimeError("no display")
        self.tk = _TkCore()
    def withdraw(self): pass
    def attributes(self, *a): pass
    def lift(self): pass
    def focus_force(self): pass
    def update(self): pass
    def destroy(self): pass
'''
FAKE_TK_FILEDIALOG = '''
import json, os
def _answer():
    return json.loads(os.environ["FAKE_TK_ANSWER"])
def askopenfilenames(**kw):
    assert kw["title"] and kw["filetypes"][0][1].startswith("*.png")
    return tuple(_answer())
def askdirectory(**kw):
    got = _answer()
    return got[0] if got else ""
'''


def test_child_code_with_fake_tkinter_outputs_ascii_json(tmp_path, monkeypatch):
    answer = ["/사진/2026 현미 (1차)/현미_01.tif", "/사진/😀.png"]
    pkg = tmp_path / "fake" / "tkinter"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text(FAKE_TK_INIT, encoding="utf-8")
    (pkg / "filedialog.py").write_text(FAKE_TK_FILEDIALOG, encoding="utf-8")

    def runner(argv, timeout):
        argv = [a for a in argv if a != "-I"]
        env = dict(os.environ, PYTHONPATH=str(tmp_path / "fake"), FAKE_TK_ANSWER=json.dumps(runner.answer),
                   PYTHONIOENCODING="cp949")
        if runner.fail:
            env["FAKE_TK_FAIL"] = "1"
        p = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout, env=env)
        runner.stdout = p.stdout
        return p.returncode, p.stdout, p.stderr

    runner.answer, runner.fail = answer, False
    res = D.open_dialog("files", runner=runner, platform="linux", python=sys.executable, timeout=60)
    assert res["status"] == "ok" and res["paths"] == answer
    assert all(b < 128 for b in runner.stdout) and b"\\u" in runner.stdout

    runner.answer = []
    assert D.open_dialog("folder", runner=runner, platform="linux", python=sys.executable,
                         timeout=60)["status"] == "cancelled"
    runner.answer = ["/사진 (폴더)"]
    assert D.open_dialog("folder", runner=runner, platform="linux", python=sys.executable,
                         timeout=60)["paths"] == ["/사진 (폴더)"]

    runner.fail = True
    res = D.open_dialog("folder", runner=runner, platform="linux", python=sys.executable, timeout=60)
    assert res["status"] == "no_dialog" and res["tried"][0]["outcome"] == "unavailable"
    assert "no display" in res["tried"][0]["detail"]


@pytest.mark.skipif(importlib.util.find_spec("tkinter") is not None,
                    reason="tkinter 가 있으면 실제 창이 떠서 시험이 멈춥니다(사용자 PC).")
def test_real_process_without_tkinter_gives_no_dialog_here():
    res = D.open_dialog("files", platform="linux", timeout=60)
    assert res["status"] == "no_dialog"
    assert res["tried"][0]["method"] == "tkinter" and res["tried"][0]["outcome"] == "unavailable"
    assert "tkinter" in res["tried"][0]["detail"]
