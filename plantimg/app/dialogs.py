"""파일·폴더 고르기 대화상자(docs/PHASE4_PLAN.md 6장 '대화상자', SPEC 12장).

브라우저의 파일 선택은 실제 경로를 주지 않으므로 서버가 대화상자를 엽니다. 아래 순서로 해 봅니다.
1. tkinter 대화상자. 서버와 따로 띄운 파이썬 프로세스(sys.executable -I -c …)에서 엽니다. 맨 앞에 뜨게 합니다.
   고른 경로는 한글을 \\uXXXX 로 바꾼 JSON 한 줄(ASCII)로 받습니다. 그래서 콘솔 글자표(cp949)와 상관없습니다.
2. tkinter 가 없거나 창을 만들지 못하면 PowerShell 의 Windows 대화상자(System.Windows.Forms)로 엽니다(Windows 에서만).
   결과는 UTF-8 바이트를 Base64 로 바꿔 받습니다. PowerShell 출력은 cp949 라 그 밖의 글자가 깨지기 때문입니다.
3. 둘 다 안 되면 'no_dialog' 입니다. 화면은 '이 PC에서는 파일 선택 창을 열 수 없습니다.'와 붙여넣기 안내를 씁니다.

한 번에 하나만 엽니다. 이미 열려 있으면 기다리지 않고 'busy' 를 돌려줍니다(모듈 전체에 잠금 하나).
프로세스 실행은 바꿔 넣을 수 있습니다(시험용): open_dialog(runner=…) 인자나 모듈 변수 RUNNER.
runner(argv, timeout) 는 (끝 코드 int, 표준 출력 bytes, 표준 오류 bytes)를 돌려주고, 실행 파일이 없으면 OSError,
시간이 넘으면 subprocess.TimeoutExpired 를 냅니다(run_process 가 기본값).

Windows 에서 창이 정말 맨 앞에 뜨는지는 이 Linux 컨테이너에서 확인하지 못했습니다(tkinter 도 없음).
"""

import base64
import binascii
import json
import ntpath
import os
import posixpath
import subprocess
import sys
import threading

__all__ = [
    "KINDS",
    "DEFAULT_TIMEOUT",
    "RUNNER",
    "MESSAGES",
    "run_process",
    "open_dialog",
    "tk_command",
    "powershell_command",
    "parse_tk_output",
    "parse_powershell_output",
]

KINDS = ("files", "folder")
DEFAULT_TIMEOUT = 1800.0          # 초. 대화상자를 30분 넘게 열어 두면 닫고 '취소'로 봅니다.

# status → (무엇, 할 일). 'ok' 는 글이 없습니다.
MESSAGES = {
    "cancelled": ("", ""),
    "timeout": ("파일 선택 창이 오래 열려 있어 닫았습니다.", "다시 눌러 주십시오."),
    "busy": ("파일 선택 창이 이미 열려 있습니다.", "열린 창에서 고르거나 창을 닫아 주십시오."),
    "no_dialog": ("이 PC에서는 파일 선택 창을 열 수 없습니다.", "파일이나 폴더 경로를 붙여 넣어 주십시오."),
}

_TITLES = {"files": "사진 파일 고르기", "folder": "사진이 든 폴더 고르기"}
_FILTER_NAME = "사진 (png, tif, tiff, jpg, jpeg, bmp)"
_FILTER_PATTERN = "*.png *.tif *.tiff *.jpg *.jpeg *.bmp"
_ALL_NAME = "모든 파일"
_MARK = "plantimg_dialog"
_LOCK = threading.Lock()

# 따로 띄운 파이썬에서 도는 코드(ASCII 만). 설정은 argv[1] 의 ASCII JSON 으로 받습니다.
# 마지막 줄에 {"plantimg_dialog": 1, "status": ..., "paths": [...]} 를 ensure_ascii JSON 으로 씁니다.
_TK_CHILD = r'''
import json, sys
def out(obj):
    obj["plantimg_dialog"] = 1
    sys.stdout.write(json.dumps(obj, ensure_ascii=True) + "\n")
    sys.stdout.flush()
opts = json.loads(sys.argv[1])
try:
    import tkinter
    from tkinter import filedialog
except Exception as e:
    out({"status": "unavailable", "detail": "%s: %s" % (type(e).__name__, e)})
    sys.exit(0)
try:
    root = tkinter.Tk()
except Exception as e:
    out({"status": "unavailable", "detail": "%s: %s" % (type(e).__name__, e)})
    sys.exit(0)
paths = []
try:
    root.withdraw()
    try:
        root.attributes("-topmost", True)
        root.lift()
        root.focus_force()
    except Exception:
        pass
    root.update()
    common = {"parent": root, "title": opts["title"]}
    if opts.get("initial_dir"):
        common["initialdir"] = opts["initial_dir"]
    if opts["kind"] == "folder":
        got = filedialog.askdirectory(mustexist=True, **common)
        paths = [got] if got else []
    else:
        types = [tuple(t) for t in opts["filetypes"]]
        got = filedialog.askopenfilenames(filetypes=types, **common)
        paths = list(root.tk.splitlist(got)) if got else []
except Exception as e:
    out({"status": "error", "detail": "%s: %s" % (type(e).__name__, e)})
    sys.exit(0)
finally:
    try:
        root.destroy()
    except Exception:
        pass
out({"status": "ok" if paths else "cancelled", "paths": [str(p) for p in paths]})
'''

# PowerShell 대본. @@…@@ 자리에 Base64(UTF-8) 글을 넣습니다(따옴표 문제를 피하려고).
# 보이지 않는 TopMost 창을 주인으로 넘겨 대화상자가 브라우저 앞에 뜨게 합니다(Windows 에서 확인하지 못함).
_PS_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
try {
  Add-Type -AssemblyName System.Windows.Forms
} catch {
  [Console]::Out.WriteLine('PLANTIMG_UNAVAILABLE')
  exit 0
}
function Dec([string]$s) { return [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($s)) }
$kind = '@@KIND@@'
$title = Dec '@@TITLE@@'
$init = Dec '@@INIT@@'
[System.Windows.Forms.Application]::EnableVisualStyles()
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
$owner.ShowInTaskbar = $false
try {
  if ($kind -eq 'folder') {
    $d = New-Object System.Windows.Forms.FolderBrowserDialog
    $d.Description = $title
    $d.ShowNewFolderButton = $false
    if ($init) { $d.SelectedPath = $init }
    $r = $d.ShowDialog($owner)
    $paths = @($d.SelectedPath)
  } else {
    $d = New-Object System.Windows.Forms.OpenFileDialog
    $d.Title = $title
    $d.Multiselect = $true
    $d.Filter = (Dec '@@FILTER@@')
    if ($init) { $d.InitialDirectory = $init }
    $r = $d.ShowDialog($owner)
    $paths = $d.FileNames
  }
} finally {
  $owner.Dispose()
}
if ($r -ne [System.Windows.Forms.DialogResult]::OK) {
  [Console]::Out.WriteLine('PLANTIMG_CANCEL')
  exit 0
}
$text = [string]::Join("`n", [string[]]$paths)
[Console]::Out.WriteLine('PLANTIMG_OK ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($text)))
'''


def run_process(argv, timeout):
    """기본 실행기: argv 를 돌리고 (끝 코드, 표준 출력 bytes, 표준 오류 bytes)를 돌려줍니다.

    표준 입력은 비웁니다. Windows 에서는 콘솔 창을 새로 띄우지 않습니다(CREATE_NO_WINDOW. 대화상자 창은 뜹니다).
    예외: OSError(실행 파일이 없음), subprocess.TimeoutExpired(timeout 초가 넘음. 프로세스는 끝냅니다).
    """
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=timeout, **kwargs)
    return proc.returncode, proc.stdout, proc.stderr


RUNNER = run_process


def _b64(text):
    return base64.b64encode((text or "").encode("utf-8")).decode("ascii")


def tk_command(kind, initial_dir=None, python=None):
    """tkinter 대화상자를 여는 명령(argv 목록). 모든 글자가 ASCII 입니다(한글은 \\uXXXX)."""
    opts = {"kind": kind, "title": _TITLES[kind], "initial_dir": initial_dir or "",
            "filetypes": [[_FILTER_NAME, _FILTER_PATTERN], [_ALL_NAME, "*.*"]]}
    return [python or sys.executable, "-I", "-c", _TK_CHILD, json.dumps(opts, ensure_ascii=True)]


def _powershell_exe():
    root = os.environ.get("SystemRoot") or os.environ.get("windir")
    if root:
        exe = os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        if os.path.isfile(exe):
            return exe
    return "powershell.exe"


def powershell_command(kind, initial_dir=None):
    """PowerShell 대화상자를 여는 명령(argv 목록). 대본은 -EncodedCommand(UTF-16LE Base64)로 넘깁니다."""
    filt = "%s|%s|%s|*.*" % (_FILTER_NAME, ";".join(_FILTER_PATTERN.split()), _ALL_NAME)
    script = (_PS_SCRIPT.replace("@@KIND@@", "folder" if kind == "folder" else "files")
              .replace("@@TITLE@@", _b64(_TITLES[kind]))
              .replace("@@INIT@@", _b64(initial_dir or ""))
              .replace("@@FILTER@@", _b64(filt)))
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return [_powershell_exe(), "-NoProfile", "-NonInteractive", "-STA", "-ExecutionPolicy", "Bypass",
            "-EncodedCommand", encoded]


def _lines(raw):
    if isinstance(raw, str):
        text = raw
    else:
        text = bytes(raw or b"").decode("ascii", errors="replace")
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def parse_tk_output(stdout):
    """tkinter 프로세스의 표준 출력 → (결과, 경로 목록, 자세한 글).

    결과: 'ok', 'cancelled', 'unavailable'(tkinter 가 없거나 창을 만들지 못함), 'error'(읽을 줄이 없거나 실패).
    마지막에서부터 {"plantimg_dialog": 1, …} 표시가 있는 JSON 줄을 찾습니다. \\uXXXX 는 JSON 규칙으로 풉니다.
    """
    for line in reversed(_lines(stdout)):
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if not isinstance(obj, dict) or obj.get(_MARK) != 1:
            continue
        status = obj.get("status")
        if status == "ok":
            paths = [p for p in obj.get("paths") or [] if isinstance(p, str) and p]
            if paths:
                return "ok", paths, ""
            return "cancelled", [], ""
        if status in ("cancelled", "unavailable", "error"):
            return status, [], str(obj.get("detail") or "")
        return "error", [], "알 수 없는 결과: %r" % (status,)
    return "error", [], "결과 줄이 없습니다."


def parse_powershell_output(stdout):
    """PowerShell 프로세스의 표준 출력 → (결과, 경로 목록, 자세한 글).

    'PLANTIMG_OK <Base64>' 줄의 Base64 를 풀어 UTF-8 로 읽고 줄바꿈(LF)으로 나눕니다. 'PLANTIMG_CANCEL' 은 취소,
    'PLANTIMG_UNAVAILABLE' 은 System.Windows.Forms 를 불러오지 못한 것입니다. 표시 줄이 없거나 Base64·UTF-8 이
    깨졌으면 'error' 입니다.
    """
    for line in reversed(_lines(stdout)):
        if line == "PLANTIMG_CANCEL":
            return "cancelled", [], ""
        if line == "PLANTIMG_UNAVAILABLE":
            return "unavailable", [], "System.Windows.Forms 를 불러오지 못했습니다."
        if line.startswith("PLANTIMG_OK"):
            data = line[len("PLANTIMG_OK"):].strip()
            try:
                text = base64.b64decode(data, validate=True).decode("utf-8")
            except (binascii.Error, ValueError) as e:
                return "error", [], "Base64·UTF-8 을 풀지 못했습니다: %s" % e
            paths = [p for p in text.split("\n") if p.strip()]
            if paths:
                return "ok", paths, ""
            return "cancelled", [], ""
    return "error", [], "결과 줄이 없습니다."


def _normalize(paths, windows):
    mod = ntpath if windows else posixpath
    return [mod.normpath(p.strip()) for p in paths]


def _result(status, paths=(), method=None, tried=()):
    message, advice = MESSAGES.get(status, ("", ""))
    if status == "timeout":
        status = "cancelled"
    return {"status": status, "paths": list(paths), "method": method, "message": message, "advice": advice,
            "tried": list(tried)}


def _try(runner, argv, timeout, parse):
    """한 방법을 돌려 (결과, 경로, 자세한 글)을 돌려줍니다. 결과에 'timeout' 이 더해집니다."""
    try:
        code, out, err = runner(argv, timeout)
    except subprocess.TimeoutExpired:
        return "timeout", [], "%s초가 넘었습니다." % timeout
    except OSError as e:
        return "unavailable", [], "실행하지 못했습니다: %s" % e
    status, paths, detail = parse(out)
    if status == "error":
        if isinstance(err, str):
            tail = err
        else:
            tail = bytes(err or b"").decode("utf-8", errors="replace")
        detail = "%s 끝 코드 %s. %s" % (detail, code, tail.strip()[-300:])
    return status, paths, detail.strip()


def open_dialog(kind, initial_dir=None, runner=None, platform=None, python=None, timeout=None):
    """파일(여러 개)이나 폴더(하나)를 고르는 대화상자를 엽니다. 닫힐 때까지 기다립니다.

    매개변수
        kind        : 'files'(사진 파일 여러 개) 또는 'folder'(폴더 하나).
        initial_dir : 처음 보일 폴더(없으면 None).
        runner      : 프로세스 실행기(시험용). None 이면 모듈 변수 RUNNER(기본 run_process).
        platform    : sys.platform 대신 쓸 값(시험용). 'win' 으로 시작하면 PowerShell 을 시도하고 경로를 ntpath 로
                      정리합니다.
        python      : tkinter 를 띄울 파이썬(None 이면 sys.executable).
        timeout     : 한 방법을 기다릴 최대 초(None 이면 DEFAULT_TIMEOUT).

    돌려주는 값: dict
        'status'  : 'ok'(골랐음), 'cancelled'(취소했거나 timeout 이 넘음), 'busy'(이미 열려 있음),
                    'no_dialog'(tkinter 도 PowerShell 도 안 됨)
        'paths'   : 고른 경로 목록(ok 일 때만. 지금 운영체제 규칙으로 정리. 폴더는 한 개)
        'method'  : 'tkinter', 'powershell', None
        'message', 'advice' : 화면에 쓸 글(무엇 + 할 일). ok·cancelled 는 빈 글(시간이 넘은 취소는 글이 있음).
        'tried'   : [{'method', 'outcome', 'detail'}] 시도한 순서와 결과(서버 기록용).
    예외: ValueError(kind 가 'files'·'folder' 가 아님).
    """
    if kind not in KINDS:
        raise ValueError("kind 는 'files' 나 'folder' 여야 합니다. 받은 값: %r" % (kind,))
    run = runner if runner is not None else RUNNER
    plat = sys.platform if platform is None else platform
    windows = str(plat).startswith("win")
    wait = DEFAULT_TIMEOUT if timeout is None else float(timeout)
    if not _LOCK.acquire(blocking=False):
        return _result("busy")
    try:
        tried = []
        exe = python or sys.executable
        methods = []
        if exe:
            methods.append(("tkinter", tk_command(kind, initial_dir, exe), parse_tk_output))
        else:
            tried.append({"method": "tkinter", "outcome": "unavailable", "detail": "파이썬 실행 파일을 모릅니다."})
        if windows:
            methods.append(("powershell", powershell_command(kind, initial_dir), parse_powershell_output))
        for name, argv, parse in methods:
            status, got, detail = _try(run, argv, wait, parse)
            tried.append({"method": name, "outcome": status, "detail": detail})
            if status == "ok":
                return _result("ok", _normalize(got, windows), name, tried)
            if status in ("cancelled", "timeout"):
                return _result(status, (), name, tried)
        return _result("no_dialog", (), None, tried)
    finally:
        _LOCK.release()
