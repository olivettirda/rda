"""python -m plantimg.app(띄우기, docs/PHASE4_PLAN.md 11장)을 실제 프로세스와 함수 호출로 확인합니다.

- 실제 프로세스: --port 0 --no-browser 로 띄워 'PLANTIMG_URL http://127.0.0.1:NNNN/' 줄을 읽고 /api/ping 을 부릅니다.
  127.0.0.1 에서만 듣는지(Linux 의 /proc/net/tcp 와 127.0.0.2 로 붙어 보기), 같은 포트로 두 번째를 띄우면 '이미 열려 있음'
  으로 끝 코드 0 인지, 콘솔 글자가 cp949 로 읽히는지(경로 속 이모지는 '?'), 요청마다 남는 기록과 영어 개발 서버 경고가
  없는지, Ctrl+C(SIGINT)로 끝나는지 봅니다.
- 함수 호출: 꾸러미가 없거나 파이썬이 낮으면 끝 코드 2, 브라우저 열기 함수에 주소를 넘기는지, PLANTIMG_NO_BROWSER.
Windows 의 SO_EXCLUSIVEADDRUSE·오류 10013·빠른 편집 끄기는 이 Linux 컨테이너에서 확인하지 못합니다.
"""

import http.server
import io
import json
import os
import queue
import signal
import socket
import subprocess
import sys
import threading
import urllib.error
import urllib.request

import pytest

from plantimg.app import __main__ as launcher

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WAIT_S = 60.0
POSIX = os.name == "posix"


def no_proxy_get(url, headers=None, timeout=10):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def child_env(encoding):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = encoding
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PLANTIMG_NO_BROWSER", None)
    env["PYTHONPATH"] = ROOT + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env


class Child:
    """띄운 프로그램. 표준 출력을 줄 단위(bytes)로 모읍니다."""

    def __init__(self, args, encoding):
        self.encoding = encoding
        self.proc = subprocess.Popen([sys.executable, "-m", "plantimg.app"] + args, cwd=ROOT,
                                     env=child_env(encoding), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE)
        self.lines = []
        self.q = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for raw in iter(self.proc.stdout.readline, b""):
            self.lines.append(raw)
            self.q.put(raw)
        self.q.put(None)

    def wait_url(self):
        while True:
            raw = self.q.get(timeout=WAIT_S)
            assert raw is not None, "PLANTIMG_URL 줄 없이 끝났습니다: %r" % (b"".join(self.lines),)
            if raw.startswith(b"PLANTIMG_URL "):
                return raw.decode("ascii").split(" ", 1)[1].strip()

    def stop(self):
        if self.proc.poll() is None:
            if POSIX:
                self.proc.send_signal(signal.SIGINT)
            else:
                self.proc.terminate()
        code = self.proc.wait(timeout=WAIT_S)
        err = self.proc.stderr.read()
        self.proc.stdout.close()
        self.proc.stderr.close()
        return code, b"".join(self.lines), err


def listen_addresses(port):
    """Linux /proc/net/tcp 에서 port 를 듣는(LISTEN) 주소 목록. 읽지 못하면 None."""
    try:
        with open("/proc/net/tcp", encoding="ascii") as f:
            rows = f.read().splitlines()[1:]
    except OSError:
        return None
    out = []
    for row in rows:
        parts = row.split()
        addr, hexport = parts[1].split(":")
        if int(hexport, 16) == port and parts[3] == "0A":
            out.append(socket.inet_ntoa(bytes.fromhex(addr)[::-1]))
    return out


@pytest.fixture
def running(tmp_path):
    results = os.path.join(str(tmp_path), "결과 🌾 (시험)")
    child = Child(["--port", "0", "--no-browser", "--results", results], "cp949")
    url = child.wait_url()
    yield {"child": child, "url": url, "port": int(url.rsplit(":", 1)[1].strip("/")), "results": results}
    if child.proc.poll() is None:
        child.stop()


def test_빈_포트로_띄우고_ping_한_뒤_Ctrl_C_로_끝난다(running):
    url, port = running["url"], running["port"]
    assert url == "http://127.0.0.1:%d/" % port and port > 0
    status, body = no_proxy_get(url + "api/ping")
    assert status == 200
    ping = json.loads(body.decode("utf-8"))
    assert ping["app"] == "plantimg" and ping["version"]
    # 첫 화면은 토큰을 넣어 주고, 토큰 없는 POST 와 다른 Host 는 거절합니다
    status, html = no_proxy_get(url)
    assert status == 200 and b"__PLANTIMG_TOKEN__" not in html
    req = urllib.request.Request(url + "api/open", data=b'{"text": "x"}', method="POST",
                                 headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with pytest.raises(urllib.error.HTTPError) as e:
        opener.open(req, timeout=10)
    assert e.value.code == 403
    assert json.loads(e.value.read().decode("utf-8"))["error"]["code"] == "bad_token"
    status, body = no_proxy_get(url + "api/ping", headers={"Host": "evil.example:%d" % port})
    assert status == 403 and json.loads(body.decode("utf-8"))["error"]["code"] == "bad_host"
    code, out, err = running["child"].stop()
    assert code == 0
    text = out.decode("cp949")                      # cp949 로 엄격하게 읽힙니다(못 읽으면 UnicodeDecodeError)
    assert launcher.TEXT_STARTED in text and launcher.TEXT_STOPPED in text
    assert "결과 ? (시험)" in text                     # cp949 로 쓸 수 없는 글자는 '?'
    assert "GET /" not in text and "POST /" not in text
    both = text + err.decode("utf-8", errors="replace")
    assert "development server" not in both and "Traceback" not in both


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="/proc/net/tcp 와 127.0.0.2 는 Linux 에서만 봅니다")
def test_127_0_0_1_에서만_듣는다(running):
    port = running["port"]
    assert listen_addresses(port) == ["127.0.0.1"]
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(5)
    try:
        with pytest.raises(OSError):
            s.connect(("127.0.0.2", port))
    finally:
        s.close()


def test_이미_떠_있으면_그_주소를_알리고_끝_코드_0(running, tmp_path):
    port = running["port"]
    out = subprocess.run([sys.executable, "-m", "plantimg.app", "--port", str(port), "--no-browser",
                          "--results", str(tmp_path)], cwd=ROOT, env=child_env("utf-8"), stdin=subprocess.DEVNULL,
                         capture_output=True, timeout=WAIT_S)
    assert out.returncode == 0, out.stderr
    text = out.stdout.decode("utf-8")
    assert launcher.TEXT_ALREADY in text
    assert "PLANTIMG_URL http://127.0.0.1:%d/" % port in text
    assert launcher.TEXT_STARTED not in text
    # 앞 프로그램은 그대로 떠 있습니다
    assert no_proxy_get(running["url"] + "api/ping")[0] == 200


def test_꾸러미가_없으면_끝_코드_2(capsys):
    def find_spec(name):
        return None if name in ("flask", "openpyxl") else object()

    assert launcher.main(["--no-browser"], find_spec=find_spec) == 2
    out = capsys.readouterr().out
    assert launcher.TEXT_MISSING % "openpyxl, Flask" in out
    # 지금 이 파이썬과 requirements.txt 의 전체 경로로 설치하게 합니다(검증 SEC-05)
    assert launcher.install_command() in out
    assert '"%s" -m pip install -r "%s"' % (sys.executable, os.path.join(ROOT, "requirements.txt")) in out
    assert "PLANTIMG_URL" not in out and "!" not in out
    assert launcher.missing_packages(lambda name: object()) == []


def test_파이썬이_낮으면_끝_코드_2(capsys):
    assert launcher.main(["--no-browser"], version_info=(3, 9, 0)) == 2
    out = capsys.readouterr().out
    assert "파이썬 3.11 이상이 필요합니다. 지금 파이썬은 3.9.0입니다." in out
    assert launcher.main(["--no-browser"], version_info=(3, 10, 12)) == 2


def run_in_thread(argv, open_browser):
    """main 을 스레드에서 돌리고 서버가 뜨면 (server, 스레드, 결과 dict)를 돌려줍니다."""
    ready = threading.Event()
    box = {}

    def on_ready(server):
        box["server"] = server
        ready.set()

    def target():
        box["code"] = launcher.main(argv, open_browser=open_browser, ready=on_ready)

    t = threading.Thread(target=target, daemon=True)
    t.start()
    assert ready.wait(WAIT_S)
    return box["server"], t, box


def test_브라우저_열기에_주소를_넘긴다(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("PLANTIMG_NO_BROWSER", raising=False)
    opened = []
    got = threading.Event()

    def fake_open(url):
        opened.append(url)
        got.set()

    server, t, box = run_in_thread(["--port", "0", "--results", str(tmp_path)], fake_open)
    port = server.server_address[1]
    assert server.server_address[0] == "127.0.0.1"
    assert got.wait(WAIT_S)
    assert opened == ["http://127.0.0.1:%d/" % port]
    assert no_proxy_get(opened[0] + "api/ping")[0] == 200
    server.shutdown()
    t.join(WAIT_S)
    assert box["code"] == 0
    out = capsys.readouterr().out
    assert "PLANTIMG_URL http://127.0.0.1:%d/" % port in out and launcher.TEXT_STOPPED in out


def test_PLANTIMG_NO_BROWSER_이면_열지_않는다(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PLANTIMG_NO_BROWSER", "1")
    opened = []
    server, t, box = run_in_thread(["--port", "0", "--results", str(tmp_path)], opened.append)
    server.shutdown()
    t.join(WAIT_S)
    assert box["code"] == 0 and opened == []
    capsys.readouterr()


def test_소켓은_127_0_0_1_에_붙고_쓰는_포트에는_겹쳐_붙지_않는다():
    sock = launcher.bind_socket(0)
    try:
        host, port = sock.getsockname()
        assert host == "127.0.0.1" and port > 0
        with pytest.raises(OSError):
            launcher.bind_socket(port)
    finally:
        sock.close()


class _OtherApp(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"app": "다른 프로그램"}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


def test_ping_은_이_프로그램일_때만_True():
    other = http.server.HTTPServer(("127.0.0.1", 0), _OtherApp)
    t = threading.Thread(target=other.serve_forever, daemon=True)
    t.start()
    try:
        assert launcher.ping(other.server_address[1]) is False
    finally:
        other.shutdown()
        other.server_close()
    closed = launcher.bind_socket(0)
    port = closed.getsockname()[1]
    closed.close()
    assert launcher.ping(port) is False


def test_cp949_콘솔에서_못_쓰는_글자는_물음표():
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp949", errors="strict")
    launcher.say("결과 폴더: D:\\사진\\🌾 현미", stream)
    stream.flush()
    assert raw.getvalue().decode("cp949") == "결과 폴더: D:\\사진\\? 현미\n"


def test_소켓을_넘기지_못하면_다시_붙지_않고_한국어로_알린다(tmp_path, monkeypatch, capsys):
    """예전에는 같은 포트에 fd 없이 다시 붙었습니다. 그 길은 Werkzeug 가 SO_REUSEADDR 로 붙고 실패하면 영어 글로
    끝나므로 없앴습니다(검증 V4-12·SEC-12). 지금은 한국어 안내와 끝 코드 1 입니다."""
    import werkzeug.serving

    calls = []

    def flaky(*args, **kwargs):
        calls.append("fd" in kwargs)
        raise OSError("fromfd 를 쓸 수 없는 경우를 흉내 냅니다")

    monkeypatch.setattr(werkzeug.serving, "make_server", flaky)
    assert launcher.main(["--port", "0", "--no-browser", "--results", str(tmp_path)]) == 1
    assert calls == [True]
    out = capsys.readouterr().out
    assert "번 포트로 서버를 띄우지 못했습니다." in out and launcher.TEXT_SERVER_FAILED_ADVICE in out
    assert "PLANTIMG_URL" not in out and "!" not in out
