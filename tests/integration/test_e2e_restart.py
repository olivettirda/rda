"""흐름 도구가 서버를 같은 주소에 다시 띄우는 도움 함수(tools/phase4_lib.js 의 startServerAt) 시험(검증 R-01, 2026-12-10).

화면 흐름 시험(test_app_e2e.py)의 둘째 흐름은 서버를 끈 뒤 같은 주소에 서버를 다시 띄웁니다. 그 사이에 다른 프로세스가 그
포트를 잠깐 쥐면 프로그램(find_port)이 다른 포트에 떠서 흐름이 실패했습니다(검증에서 약 38번에 1번). 이제 흐름 도구는
다른 주소에 뜬 자식을 끄고 포트가 빌 때까지 기다렸다가 다시 띄웁니다. 여기서는 브라우저 없이 그 함수만 봅니다:
이 시험이 포트를 잠깐(또는 끝까지) 쥐고, node 로 startServerAt 을 불러 실제 서버(python -m plantimg.app)를 띄웁니다.

node 가 없으면 건너뜁니다(Playwright 는 쓰지 않음). PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다.
"""

import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest

from .e2e_ports import quiet_port

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB_JS = os.path.join(ROOT, "tools", "phase4_lib.js")
REQUIRE_BROWSER = "PLANTIMG_REQUIRE_BROWSER"
ON_LINUX = sys.platform.startswith("linux")

SCRIPT = r"""
const lib = require(process.argv[2]);
const cfg = JSON.parse(process.argv[3]);
(async () => {
  const out = { attempts: [] };
  try {
    const server = await lib.startServerAt(cfg.python, cfg.results, {}, cfg.port,
                                           { want: cfg.want, tries: cfg.tries, waitMs: cfg.waitMs,
                                             attempts: out.attempts });
    out.url = server.url;
    out.pid = server.pid;
    out.answered = await fetch(server.url + 'api/ping').then((r) => r.status, () => null);
    await server.stop();
    out.stopped = true;
  } catch (e) {
    out.error = String(e && e.message ? e.message : e);
  }
  process.stdout.write(JSON.stringify(out));
})();
"""


@pytest.fixture(scope="module")
def node():
    found = shutil.which("node")
    if not found:
        if os.environ.get(REQUIRE_BROWSER) == "1":
            pytest.fail("node 가 없습니다. %s=1 이므로 건너뛰지 않습니다." % REQUIRE_BROWSER)
        pytest.skip("node 가 없어 흐름 도구의 도움 함수 시험을 건너뜁니다.")
    return found


def _hold(port):
    """127.0.0.1:port 에서 듣는 소켓(다른 프로세스가 그 포트를 쥔 것처럼). 받아 주지 않으므로 들어온 연결은 대기열에 남습니다."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if not sys.platform.startswith("win"):
        # 닫은 뒤 남는 연결 때문에 프로그램(SO_REUSEADDR 로 붙음)이 붙지 못하는 일이 없게 합니다(Windows 는 뜻이 달라 켜지 않음)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", port))
    sock.listen(8)
    return sock


def _hold_until_knocked(port):
    """_hold 와 같고, 처음 들어온 연결(프로그램의 find_port 가 그 포트에 붙지 못해 '이 프로그램인지' 묻는 연결)을 받으면
    그 연결을 바로 끊고(RST) 포트를 놓습니다. 그래서 첫 번째 띄우기는 반드시 다른 주소에 뜨고, 그 뒤에는 포트가 비어
    있습니다. 시간으로 놓지 않으므로 PC 가 느려도 차례가 같습니다. 돌려주는 값: (듣는 소켓, 연결을 받았는지 Event)."""
    sock = _hold(port)
    knocked = threading.Event()

    def serve():
        try:
            conn, _ = sock.accept()
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            conn.close()
            knocked.set()
        except OSError:
            pass
        finally:
            sock.close()

    sock.settimeout(120)
    threading.Thread(target=serve, daemon=True).start()
    return sock, knocked


def _answers(url):
    try:
        with urllib.request.urlopen(url + "api/ping", timeout=2) as response:
            return response.status == 200
    except (OSError, ValueError, urllib.error.URLError):
        return False


def _start_at(node, tmp_path, port, tries, wait_ms):
    want = "http://127.0.0.1:%d/" % port
    cfg = {"python": sys.executable, "results": str(tmp_path / "결과"), "port": port, "want": want,
           "tries": tries, "waitMs": wait_ms}
    script = tmp_path / "start_at.js"
    script.write_text(SCRIPT, encoding="utf-8")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run([node, str(script), LIB_JS, json.dumps(cfg, ensure_ascii=False)], cwd=ROOT, env=env,
                          capture_output=True, timeout=180)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    return want, json.loads(done.stdout.decode("utf-8"))


def _port():
    port = quiet_port()
    if port == 0:
        pytest.skip("이 PC 에서 고를 수 있는 빈 포트가 없습니다(임시 포트 범위가 20000~32767 을 덮음)")
    return port


def test_다른_프로세스가_포트를_잠깐_쥐면_다른_주소에_뜬_자식을_끄고_풀린_뒤에_같은_주소에_띄운다(node, tmp_path):
    """그 포트를 쥔 소켓은 첫 번째 띄우기가 그 포트에 붙지 못한 뒤(그 프로그램이 묻는 연결이 온 뒤) 포트를 놓습니다."""
    port = _port()
    holder, knocked = _hold_until_knocked(port)
    try:
        started = time.monotonic()
        want, out = _start_at(node, tmp_path, port, tries=6, wait_ms=4000)
        seconds = time.monotonic() - started
    finally:
        holder.close()
    assert knocked.is_set(), "첫 번째 띄우기는 쥔 포트에 붙지 못했습니다"
    assert out.get("error") is None, out
    assert out["url"] == want and out["answered"] == 200 and out["stopped"] is True
    attempts = out["attempts"]
    assert len(attempts) >= 2 and attempts[-1]["url"] == want and attempts[-1]["pid"] == out["pid"], attempts
    assert all(a["url"] != want for a in attempts[:-1]), attempts
    first = attempts[0]
    assert not _answers(first["url"]), "다른 주소에 뜬 자식은 껐습니다"
    if ON_LINUX:
        assert isinstance(first["holders"], list), first     # 주소가 달랐을 때 그 포트의 소켓을 읽었습니다
    assert not _answers(want), "다시 띄운 서버는 이 함수를 부른 쪽이 껐습니다"
    assert seconds < 60, seconds


def test_포트를_끝까지_쥐고_있으면_해_본_횟수와_쥔_소켓을_알리고_띄운_자식은_모두_끈다(node, tmp_path):
    port = _port()
    holder = _hold(port)
    try:
        want, out = _start_at(node, tmp_path, port, tries=2, wait_ms=300)
    finally:
        holder.close()
    assert "url" not in out, out
    error = out["error"]
    assert error.startswith("서버를 같은 주소에 다시 띄우지 못했습니다: ") and "(바라는 주소 %s)" % want in error
    assert "2번 해 봤지만 바라는 포트 %d 를 다른 프로세스가 쓰고 있었습니다" % port in error
    attempts = out["attempts"]
    assert len(attempts) == 2 and all(a["url"] != want for a in attempts), attempts
    assert not any(_answers(a["url"]) for a in attempts), "띄운 자식은 모두 껐습니다"
    if ON_LINUX:
        # 그 포트를 쥔 소켓(이 시험의 듣는 소켓, 이 프로세스)을 기록하고 알렸습니다
        assert '"LISTEN"' in error
        assert all(any(h["state"] == "LISTEN" and os.getpid() in h["pids"] for h in a["holders"]) for a in attempts)
