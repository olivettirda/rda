"""python -m plantimg.app: 화면 서버를 띄우고 브라우저를 엽니다(docs/PHASE4_PLAN.md 11장).

실행.bat 이 이 모듈을 부릅니다. 하는 일
1. 파이썬이 3.11 이상인지, 필요한 꾸러미(numpy, scipy, cv2, skimage, PIL, tifffile, openpyxl, flask)가 있는지 봅니다.
   있으면 실제로 불러 봅니다(설치는 됐지만 'DLL load failed' 등으로 불러오지 못하는 것도 잡음, 검증 SEC-07).
   없거나 불러오지 못하면 한국어로 알리고, 지금 이 파이썬으로 설치하는 명령(sys.executable 과 requirements.txt 의
   전체 경로)을 보이고 끝 코드 2 로 끝냅니다. 불러오지 못할 때의 다시 설치 명령도 requirements.txt 의 고정 판으로
   다시 설치하게 합니다(검증 R-03). 인터넷이 없는 PC 를 생각해 저절로 설치하지 않습니다.
2. 8765 번(또는 --port)부터 20 개 포트를 모두 봅니다(find_port). 포트마다 먼저 붙어 보고, 처음 붙은 포트는 쥐고
   있습니다. 붙지 못한 포트(누가 쓰고 있음)만 /api/ping 으로 이 프로그램인지 묻습니다. 앞 포트가 비어 있어도 뒤 포트에
   이 프로그램이 떠 있으면 쥔 포트를 놓고 그 화면을 브라우저로 열고 끝냅니다(한 번만 뜨기, 검증 SEC-01).
3. 이 프로그램이 없으면 쥐고 있던 포트(127.0.0.1)로 띄웁니다. 포트를 이미 쓰고 있거나 Windows 가 막은 포트(오류
   10013)는 건너뜁니다. Windows 에서는 SO_REUSEADDR 대신 SO_EXCLUSIVEADDRUSE 로 붙습니다(다른 프로그램이 쓰는 포트에
   겹쳐 붙지 않게). 붙인 소켓을 그대로 서버에 넘기고, 넘기지 못하면 같은 포트에 SO_REUSEADDR 로 다시 붙지 않고
   한국어로 알린 뒤 끝 코드 1 로 끝냅니다(검증 V4-12·SEC-12).
   Windows 에서의 동작은 이 Linux 컨테이너에서 확인하지 못했습니다.
4. werkzeug.serving.make_server(threaded=True)로 띄우고(영어 개발 서버 경고가 나오지 않음), 요청마다 남는 콘솔 기록을
   끕니다. Windows 콘솔의 빠른 편집 모드를 끕니다.
5. 콘솔에는 시작·끝 안내만 씁니다. 글자는 cp949 로 쓸 수 있는 것만 쓰고, 그래도 못 쓰는 글자(경로 속 이모지 등)는 '?'
   로 바꿔 멈추지 않게 합니다. 주소는 'PLANTIMG_URL http://127.0.0.1:NNNN/' 한 줄(ASCII)로도 씁니다.

인자
    --port N       처음 볼 포트(0~65535, 기본 8765). 0 이면 운영체제가 고른 빈 포트에 붙고 앞의 '떠 있는지' 확인을
                   건너뜁니다(시험용). 65535 를 넘는 포트는 보지 않습니다.
    --no-browser   브라우저를 열지 않습니다(시험용). 환경 변수 PLANTIMG_NO_BROWSER=1 도 같습니다.
    --results DIR  결과 폴더의 상위 폴더(기본: 저장소 뿌리의 results).
    --my-recipes DIR  '내 레시피' 폴더(기본: 저장소 뿌리의 '내 레시피'). 화면의 [레시피로 저장]이 여기에 쓰고, 시작할 때
                   여기의 레시피 파일을 읽습니다(Phase 5). 폴더는 저장할 때 만듭니다.
    --regions DIR  영역 파일 폴더(기본: 저장소 뿌리의 '영역'). 직접 그린 배 영역을 사진마다 한 파일로 여기에 쓰고,
                   사진을 열 때 읽습니다(Phase 6 설계 4.4). 폴더는 쓸 때 만듭니다.
    경로 …         실행.bat 위에 사진을 끌어다 놓으면 들어오는 경로. 열지 않고, 화면에서 열라고 콘솔에 알립니다
                   (검증 SEC-06).
끝 코드: 0 정상, 1 포트를 찾지 못함·서버를 띄우지 못함, 2 파이썬 판·꾸러미가 맞지 않음, 3 실행 인자를 읽지 못함.
인자 오류는 argparse 의 영어 쓰임새 글(usage) 대신 한국어 두 줄과 괄호 안의 자세한 글 한 줄로 알립니다. 자세한 글은
흔한 것(모르는 인자, 값이 빠짐, 값을 붙일 수 없는 인자, 포트 값)만 한국어로 바꿉니다(argument_error_text, 검증 R-06).
그 밖의 것은 argparse 가 만든 영어 글 그대로 보입니다.

이 파일은 3.11 보다 낮은 파이썬에서도 읽혀서 안내를 써야 하므로 새 문법을 쓰지 않습니다.
"""

import argparse
import importlib.util
import json
import os
import re
import socket
import sys
import threading

MIN_PYTHON = (3, 11)
DEFAULT_PORT = 8765
PORT_TRIES = 20
PING_TIMEOUT = 0.5
HOST = "127.0.0.1"
URL_LINE = "PLANTIMG_URL %s"
# (불러올 이름, 설치할 꾸러미 이름). 설치 이름은 requirements.txt 와 같습니다.
REQUIRED_MODULES = (
    ("numpy", "numpy"),
    ("scipy", "scipy"),
    ("cv2", "opencv-python-headless"),
    ("skimage", "scikit-image"),
    ("PIL", "Pillow"),
    ("tifffile", "tifffile"),
    ("openpyxl", "openpyxl"),
    ("flask", "Flask"),
)

TEXT_OLD_PYTHON = "파이썬 %d.%d 이상이 필요합니다. 지금 파이썬은 %s입니다."
TEXT_OLD_PYTHON_ADVICE = "실행_도움말.txt를 보고 파이썬을 새로 설치해 주십시오."
TEXT_MISSING = "필요한 꾸러미가 설치되어 있지 않습니다: %s"
TEXT_MISSING_ADVICE = "인터넷이 되는 상태에서 아래 명령으로 설치한 뒤 다시 실행해 주십시오."
TEXT_MISSING_COMMAND = "    python -m pip install -r requirements.txt"   # 예전 글(남겨 둠). 지금은 install_command() 를 씁니다
TEXT_BROKEN = "설치된 꾸러미를 불러오지 못했습니다: %s"
TEXT_BROKEN_ADVICE = "아래 명령으로 다시 설치한 뒤 다시 실행해 주십시오."
TEXT_BROKEN_DETAIL = "    (%s: %s)"
TEXT_SERVER_FAILED = "%d번 포트로 서버를 띄우지 못했습니다."
TEXT_SERVER_FAILED_ADVICE = "컴퓨터를 다시 켠 뒤 실행해 주십시오. 그래도 안 되면 이 창의 글을 담당자에게 보내 주십시오."
TEXT_BAD_ARGS = "실행 인자를 읽지 못했습니다."
TEXT_BAD_ARGS_ADVICE = "실행.bat을 두 번 눌러 실행해 주십시오."
TEXT_BAD_ARGS_DETAIL = "    (%s)"
TEXT_BAD_PORT = "포트는 0~65535 사이의 정수여야 합니다. 받은 값: %s"
# 인자 오류의 자세한 글(괄호 안). argparse 의 영어 글에서 흔한 것만 한국어로 바꿉니다(argument_error_text).
TEXT_ARG_UNKNOWN = "모르는 인자: %s"
TEXT_ARG_NO_VALUE = "%s 뒤에 값이 없습니다."
TEXT_ARG_EXTRA_VALUE = "%s 에는 값을 붙이지 않습니다. 받은 값: %s"
TEXT_DROPPED = "실행.bat에 끌어다 놓은 파일은 열지 않았습니다."
TEXT_DROPPED_ADVICE = "화면에서 파일 열기를 누르거나 경로를 붙여 넣어 주십시오."
# requirements.txt 의 전체 경로(plantimg/app/__main__.py 에서 세 단계 위가 프로그램 폴더)
REQUIREMENTS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                            "requirements.txt")
PORT_MAX = 65535
TEXT_ALREADY = "프로그램이 이미 열려 있어 그 화면을 엽니다."
TEXT_NO_PORT = "쓸 수 있는 포트를 찾지 못했습니다(%d~%d번)."
TEXT_NO_PORT_ADVICE = "다른 프로그램을 닫거나 컴퓨터를 다시 켠 뒤 실행해 주십시오."
TEXT_NO_FREE_PORT = "쓸 수 있는 포트를 찾지 못했습니다."
TEXT_STARTED = "식물 영상 분석기를 시작했습니다."
TEXT_ADDRESS = "주소: %s"
TEXT_RESULTS = "결과 폴더: %s"
TEXT_MY_RECIPES = "내 레시피 폴더: %s"
TEXT_REGIONS = "영역 파일 폴더: %s"
TEXT_BROWSER = "브라우저가 열리지 않으면 위 주소를 브라우저 주소 칸에 붙여 넣어 주십시오."
TEXT_CLOSE = "이 창을 닫으면 프로그램이 끝납니다."
TEXT_STOPPED = "프로그램을 끝냈습니다."


def say(text, stream=None):
    """콘솔에 한 줄을 씁니다. 그 콘솔 글자표로 못 쓰는 글자는 '?' 로 바꿔 멈추지 않게 합니다."""
    stream = stream if stream is not None else sys.stdout
    if stream is None:                      # 창 없는 실행(pythonw)
        return
    try:
        stream.write(text + "\n")
    except UnicodeEncodeError:
        enc = getattr(stream, "encoding", None) or "ascii"
        stream.write(text.encode(enc, errors="replace").decode(enc, errors="replace") + "\n")
    try:
        stream.flush()
    except (OSError, ValueError):
        pass


def _quiet_encoding_errors():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def install_command(packages=None, executable=None):
    """콘솔에 보일 설치 명령 한 줄(앞에 빈칸 넷).

    지금 돌고 있는 파이썬(sys.executable)으로 설치하게 합니다. 실행.bat 이 .venv → py -3 → python 순서로 고른 파이썬과
    같은 파이썬에 설치되도록 하려는 것입니다(검증 SEC-05). 언제나 requirements.txt(전체 경로)의 고정 판으로
    설치합니다. packages(불러오지 못한 꾸러미 이름들)가 있으면 --force-reinstall 을 붙여 이미 있는 것도 다시
    설치하게 합니다. 꾸러미 이름만 적어 다시 설치하면 판 고정 없이 그 파이썬에 맞는 최신 판이 들어와 시험하지 않은
    판으로 바뀌므로(검증 R-03) 이름은 명령에 적지 않습니다.
    """
    exe = executable if executable is not None else (sys.executable or "python")
    if packages:
        return '    "%s" -m pip install --force-reinstall -r "%s"' % (exe, REQUIREMENTS)
    return '    "%s" -m pip install -r "%s"' % (exe, REQUIREMENTS)


def broken_packages(import_module=None, modules=None):
    """설치는 됐지만 불러오지 못하는 꾸러미: [(설치 이름, 오류 종류, 오류 글 첫 줄)]. 없으면 빈 목록.

    import_module 은 시험용입니다(기본 importlib.import_module). modules 는 볼 (불러올 이름, 설치 이름) 목록(기본
    REQUIRED_MODULES).
    """
    imp = import_module if import_module is not None else importlib.import_module
    broken = []
    for module, dist in (modules if modules is not None else REQUIRED_MODULES):
        try:
            imp(module)
        except Exception as e:              # DLL load failed(ImportError·OSError), 판이 맞지 않음 등
            lines = str(e).strip().splitlines()
            broken.append((dist, type(e).__name__, (lines[0] if lines else "")[:200]))
    return broken


def missing_packages(find_spec=None, modules=None):
    """설치되지 않은 꾸러미의 설치 이름 목록(없으면 빈 목록). find_spec 은 시험용입니다.

    modules 를 주면 REQUIRED_MODULES 대신 그 (모듈, 설치 이름) 목록을 봅니다(명령줄 일괄 처리는 Flask 를 빼고 봄,
    DESIGN_P7 4.1, C-24). 주지 않으면 지금처럼 REQUIRED_MODULES 를 봅니다."""
    find = find_spec if find_spec is not None else importlib.util.find_spec
    missing = []
    for module, dist in (REQUIRED_MODULES if modules is None else modules):
        try:
            found = find(module)
        except (ImportError, ValueError):
            found = None
        if found is None:
            missing.append(dist)
    return missing


def ping(port, timeout=PING_TIMEOUT):
    """127.0.0.1:port 에 이 프로그램이 떠 있으면 True. 프록시 설정을 거치지 않고 바로 묻습니다."""
    import urllib.request
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open("http://%s:%d/api/ping" % (HOST, port), timeout=timeout) as resp:
            data = json.loads(resp.read(4096).decode("utf-8"))
    except Exception:                       # 다른 프로그램·닫힌 포트·응답 없음은 모두 '아님'
        return False
    return isinstance(data, dict) and data.get("app") == "plantimg"


def find_port(start, tries=PORT_TRIES, bind=None, is_ours=None):
    """start 부터 tries 개 포트를 모두 보고 쓸 포트를 고릅니다(65535 를 넘는 포트는 보지 않음).

    포트마다 먼저 붙어 봅니다(bind). 처음 붙은 포트의 소켓은 쥐고 있고, 뒤에 붙은 것은 바로 닫습니다. 붙지 못한
    포트만 이 프로그램인지 묻습니다(is_ours, 기본 ping). 이 프로그램이 있으면 쥔 소켓을 닫고 그 포트를 돌려줍니다.
    그래서 앞 포트가 비어 있어도 뒤 포트에 떠 있는 이 프로그램을 찾습니다(검증 SEC-01). 빈 포트에는 묻지 않으므로
    Windows 에서 닫힌 포트로의 연결이 늦게 실패하는 지연도 없습니다.

    돌려주는 값: ('running', 포트, None) | ('free', 포트, 듣는 소켓) | ('none', None, None)
    bind·is_ours 는 시험용입니다(기본 bind_socket, ping).
    """
    bind = bind if bind is not None else bind_socket
    is_ours = is_ours if is_ours is not None else ping
    held = None
    for port in range(int(start), min(int(start) + int(tries), PORT_MAX + 1)):
        try:
            sock = bind(port)
        except (OSError, OverflowError):
            if is_ours(port):
                if held is not None:
                    held[1].close()
                return "running", port, None
            continue
        if held is None:
            held = (port, sock)
        else:
            sock.close()
    if held is None:
        return "none", None, None
    return "free", held[0], held[1]


def bind_socket(port, windows=None):
    """127.0.0.1:port 에 듣는 소켓을 만듭니다. 실패하면 OSError(쓰는 포트, Windows 오류 10013 등).

    Windows: SO_EXCLUSIVEADDRUSE 를 켭니다(SO_REUSEADDR 는 켜지 않음). 그 밖: SO_REUSEADDR 를 켭니다
    (끝난 연결이 남아 있어도 다시 붙을 수 있게. 리눅스에서는 이것으로 남이 듣는 포트에 붙지는 않습니다).
    """
    windows = sys.platform.startswith("win") if windows is None else windows
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if windows:
            exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
            if exclusive is not None:
                sock.setsockopt(socket.SOL_SOCKET, exclusive, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((HOST, int(port)))
        sock.listen(128)
    except OSError:
        sock.close()
        raise
    return sock


def _url(port):
    return "http://%s:%d/" % (HOST, port)


def _open_browser(url):
    import webbrowser
    try:
        webbrowser.open(url)
    except Exception:                       # 브라우저를 못 열어도 서버는 띄웁니다(주소를 콘솔에 씀)
        pass


class ArgumentsError(Exception):
    """실행 인자를 읽지 못했을 때(argparse 의 영어 오류 글과 끝 코드 2 대신 한국어 안내와 끝 코드 3)."""


# argparse 가 만드는 영어 글의 꼴(3.11·3.13 에서 확인). 'argument --port: …' 머리는 인자 이름과 속 글로 나눕니다.
_ARG_UNRECOGNIZED = re.compile(r"^unrecognized arguments: (?P<rest>.+)$", re.S)
_ARG_HEAD = re.compile(r"^argument (?P<name>[^:\s]+): (?P<rest>.+)$", re.S)
_ARG_EXPLICIT = re.compile(r"^ignored explicit argument (?P<value>.+)$", re.S)


def argument_error_text(message):
    """argparse 의 오류 글 → 콘솔 괄호 안에 보일 글. 흔한 것만 한국어로 바꾸고 모르는 꼴은 받은 글 그대로 돌려줍니다.

    'unrecognized arguments: X'                  → TEXT_ARG_UNKNOWN % X          ('모르는 인자: X')
    'argument --port: expected one argument'     → TEXT_ARG_NO_VALUE % '--port'  ('--port 뒤에 값이 없습니다.')
    "argument --no-browser: ignored explicit argument '1'" → TEXT_ARG_EXTRA_VALUE % ('--no-browser', '1')
    'argument --port: <한국어 글>'(TEXT_BAD_PORT) → 머리를 뺀 한국어 글
    """
    text = str(message).strip()
    m = _ARG_UNRECOGNIZED.match(text)
    if m:
        return TEXT_ARG_UNKNOWN % m.group("rest")
    m = _ARG_HEAD.match(text)
    if not m:
        return text
    name, rest = m.group("name"), m.group("rest")
    if rest == "expected one argument":
        return TEXT_ARG_NO_VALUE % name
    explicit = _ARG_EXPLICIT.match(rest)
    if explicit:
        value = explicit.group("value")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        return TEXT_ARG_EXTRA_VALUE % (name, value)
    if all(ord(ch) < 128 for ch in rest):   # 바꾸지 못한 argparse 글(영어)은 머리까지 그대로 둡니다
        return text
    return rest                             # 이 파일이 만든 한국어 글(TEXT_BAD_PORT)은 머리만 뺍니다


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ArgumentsError(argument_error_text(message))


def _port_value(text):
    try:
        value = int(text)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError(TEXT_BAD_PORT % text) from None
    if not 0 <= value <= PORT_MAX:
        raise argparse.ArgumentTypeError(TEXT_BAD_PORT % text)
    return value


def _parse(argv):
    parser = _Parser(prog="python -m plantimg.app", description="식물 영상 분석기 화면을 띄웁니다.")
    parser.add_argument("--port", type=_port_value, default=DEFAULT_PORT, help="처음 볼 포트(0 이면 빈 포트)")
    parser.add_argument("--no-browser", action="store_true", help="브라우저를 열지 않음")
    parser.add_argument("--results", default=None, help="결과 폴더의 상위 폴더")
    parser.add_argument("--my-recipes", default=None, help="내 레시피 폴더(기본: 저장소 뿌리의 '내 레시피')")
    parser.add_argument("--regions", default=None, help="영역 파일 폴더(기본: 저장소 뿌리의 '영역')")
    parser.add_argument("paths", nargs="*", help="(열지 않음) 실행.bat 위에 끌어다 놓은 파일")
    return parser.parse_args(argv)


def main(argv=None, find_spec=None, open_browser=None, version_info=None, ready=None, import_module=None):
    """명령 줄 실행. 돌려주는 값: 끝 코드(0, 1, 2, 3).

    시험용 인자: find_spec(꾸러미 찾기), open_browser(url 을 받는 함수), version_info(파이썬 판 흉내),
    ready(서버가 듣기 시작한 뒤 server 객체를 받는 함수. 시험이 서버를 끌 때 씀), import_module(꾸러미 불러오기).
    """
    _quiet_encoding_errors()
    try:
        args = _parse(argv)
    except ArgumentsError as e:
        say(TEXT_BAD_ARGS)
        say(TEXT_BAD_ARGS_ADVICE)
        say(TEXT_BAD_ARGS_DETAIL % e)
        return 3
    version = tuple(version_info if version_info is not None else sys.version_info)[:3]
    if tuple(version[:2]) < MIN_PYTHON:
        say(TEXT_OLD_PYTHON % (MIN_PYTHON[0], MIN_PYTHON[1], ".".join(str(v) for v in version)))
        say(TEXT_OLD_PYTHON_ADVICE)
        return 2
    missing = missing_packages(find_spec)
    if missing:
        say(TEXT_MISSING % ", ".join(missing))
        say(TEXT_MISSING_ADVICE)
        say(install_command())
        return 2
    broken = broken_packages(import_module)
    if broken:
        say(TEXT_BROKEN % ", ".join(b[0] for b in broken))
        say(TEXT_BROKEN_ADVICE)
        say(install_command([b[0] for b in broken]))
        for _dist, kind, text in broken:
            say(TEXT_BROKEN_DETAIL % (kind, text))
        return 2
    if args.paths:
        say(TEXT_DROPPED)
        say(TEXT_DROPPED_ADVICE)
    no_browser = args.no_browser or os.environ.get("PLANTIMG_NO_BROWSER", "") not in ("", "0")
    opener = open_browser if open_browser is not None else _open_browser

    from werkzeug.serving import make_server

    from .paths import DEFAULT_MY_RECIPES_DIR, DEFAULT_REGIONS_DIR, DEFAULT_RESULTS_DIR
    from .server import QuietRequestHandler, create_app
    from .session import Session
    from .winconsole import disable_quick_edit

    if args.port == 0:
        try:
            sock = bind_socket(0)
        except OSError:
            say(TEXT_NO_FREE_PORT)
            say(TEXT_NO_PORT_ADVICE)
            return 1
    else:
        start = args.port
        found, port, sock = find_port(start)
        if found == "running":
            url = _url(port)
            say(TEXT_ALREADY)
            say(URL_LINE % url)
            if not no_browser:
                opener(url)
            return 0
        if found == "none":
            say(TEXT_NO_PORT % (start, min(start + PORT_TRIES, PORT_MAX + 1) - 1))
            say(TEXT_NO_PORT_ADVICE)
            return 1
    port = sock.getsockname()[1]
    url = _url(port)
    results_dir = os.path.abspath(args.results or DEFAULT_RESULTS_DIR)
    my_recipes_dir = os.path.abspath(args.my_recipes or DEFAULT_MY_RECIPES_DIR)
    regions_dir = os.path.abspath(args.regions or DEFAULT_REGIONS_DIR)
    # Phase 6(설계 1.3): 실행한 앱은 부분 영역 레시피 둘을 보이고 영역 파일을 씁니다
    session = Session(results_dir=results_dir, my_recipes_dir=my_recipes_dir, part_recipes=True,
                      regions_dir=regions_dir)
    # Phase 7 시험 관문(DESIGN_P7 7.6, C-03·C-15): 환경 변수가 있을 때만 둡니다. 없으면 None 이고 동작은 그대로입니다
    gate_folder = os.environ.get("PLANTIMG_BATCH_TEST_GATE", "")
    if gate_folder:
        from ..batch import make_test_gate
        session.batch_before_photo = make_test_gate(gate_folder)
    app = create_app(port=port, session=session)
    try:
        server = make_server(HOST, port, app, threaded=True, request_handler=QuietRequestHandler, fd=sock.fileno())
    except (OSError, ValueError, SystemExit) as e:
        # 붙여 둔 소켓을 넘기지 못하면 같은 포트에 Werkzeug 가 SO_REUSEADDR 로 다시 붙게 하지 않습니다(Windows 에서
        # 남의 포트에 겹쳐 붙을 수 있고, 실패하면 영어 글로 끝남). 한국어로 알리고 끝냅니다(검증 V4-12·SEC-12).
        sock.close()
        session.close()
        say(TEXT_SERVER_FAILED % port)
        say(TEXT_SERVER_FAILED_ADVICE)
        say(TEXT_BAD_ARGS_DETAIL % ("%s: %s" % (type(e).__name__, e)))
        return 1
    sock.close()                            # make_server 가 복제해 가졌습니다
    disable_quick_edit()
    say(TEXT_STARTED)
    say(TEXT_ADDRESS % url)
    say(TEXT_RESULTS % results_dir)
    say(TEXT_MY_RECIPES % my_recipes_dir)
    say(TEXT_REGIONS % regions_dir)
    say(TEXT_BROWSER)
    say(TEXT_CLOSE)
    say(URL_LINE % url)
    if not no_browser:
        threading.Thread(target=opener, args=(url,), daemon=True).start()
    if ready is not None:
        ready(server)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        session.close()
        say(TEXT_STOPPED)
    return 0


if __name__ == "__main__":
    sys.exit(main())
