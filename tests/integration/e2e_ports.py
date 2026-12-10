"""화면 흐름 시험이 둘째 서버를 띄울 포트 고르기(검증 R-01, 2026-12-10).

tests/integration/test_app_e2e.py 와 test_e2e_restart.py 가 씁니다. pytest 가 모으는 시험 파일이 아니라 도움 모듈입니다.

까닭
    둘째 흐름은 서버를 끈 뒤 같은 주소(127.0.0.1:포트)에 서버를 다시 띄웁니다(화면의 저장소가 주소마다 따로이므로 같은
    포트여야 합니다). 예전에는 둘째 서버도 '--port 0' 으로 띄워, 운영체제가 임시 포트 범위(Linux 기본 32768~60999)에서
    포트를 줬습니다. 그 포트는 서버를 끈 뒤 임시 포트 풀로 돌아가므로, 다른 시험이 함께 도는 PC 에서는 다시 띄우기 전에
    다른 소켓(다른 프로세스의 '--port 0' 서버 등)이 가져갈 수 있었습니다. 그러면 프로그램의 find_port 가 다음 포트로 넘어가거나
    옆 포트의 다른 plantimg 를 '이미 떠 있음'으로 알려 주소가 달라졌습니다(검증에서 바라는 45649 대신 같은 시험의 넷째
    서버 45651 이 나옴). 그래서 둘째 서버는 임시 포트 범위 밖의 빈 포트를 골라 '--port N' 으로 띄웁니다. 그 포트와
    find_port 가 보는 옆 포트(PORT_TRIES 개)를 운영체제가 임시 포트로 나눠 주지 않으므로, 끈 뒤에도 남이 가져가기 어렵습니다.
"""

import random
import socket
import sys

QUIET_LOW = 20000              # 고를 범위의 처음(잘 알려진 서비스 포트와 겹치지 않게 넉넉히 위)
QUIET_HIGH = 32767             # 고를 범위의 끝(Linux 기본 임시 포트 범위 32768~ 의 바로 앞)
PORT_TRIES = 20                # plantimg.app 의 find_port 가 보는 포트 수(plantimg/app/__main__.py 의 PORT_TRIES)
DEFAULT_DYNAMIC = (49152, 65535)   # Windows·macOS 의 기본 임시 포트 범위


def ephemeral_range():
    """운영체제가 임시 포트('--port 0' 의 bind, 밖으로 나가는 연결)로 나눠 주는 범위 (처음, 끝).
    Linux 는 /proc/sys/net/ipv4/ip_local_port_range 에서 읽고, Windows·macOS 는 기본값입니다. 모르면 None."""
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/sys/net/ipv4/ip_local_port_range", encoding="ascii") as f:
                low, high = (int(v) for v in f.read().split())
            return low, high
        except (OSError, ValueError):
            return None
    if sys.platform == "win32" or sys.platform == "darwin":
        return DEFAULT_DYNAMIC
    return None


def quiet_candidates(eph=None):
    """고를 수 있는 첫 포트 목록: 그 포트부터 PORT_TRIES 개가 모두 QUIET_LOW~QUIET_HIGH 안이고 임시 포트 범위 밖."""
    eph = ephemeral_range() if eph is None else eph
    if eph is None:
        return []
    low, high = eph
    out = []
    for port in range(QUIET_LOW, QUIET_HIGH - PORT_TRIES + 2):
        last = port + PORT_TRIES - 1
        if last < low or port > high:
            out.append(port)
    return out


def can_bind(port):
    """127.0.0.1:port 에 지금 붙을 수 있는지(SO_REUSEADDR 없이 붙어 보고 바로 닫음. 끝난 연결이 남은 포트도 피함)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", port))
    except OSError:
        return False
    finally:
        sock.close()
    return True


def quiet_port(rng=None, tries=200):
    """임시 포트 범위 밖에서 지금 붙을 수 있는 포트 하나(무작위). 고를 수 없으면 0('--port 0' 으로 띄우던 예전 방식)."""
    rng = rng or random.SystemRandom()
    candidates = quiet_candidates()
    if not candidates:
        return 0
    for _ in range(tries):
        port = rng.choice(candidates)
        if can_bind(port):
            return port
    return 0
