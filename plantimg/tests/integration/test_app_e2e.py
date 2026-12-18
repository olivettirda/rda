"""화면 흐름 통합 시험: 실제 서버와 실제 브라우저로 처음부터 끝까지 갑니다(docs/PHASE4_PLAN.md 13장, 15장 10단계).

하는 일
    1) 합성 사진 넷을 한글·공백·괄호가 든 폴더에 만듭니다(tools/phase4_scenes.py). 실제 사진이 아닙니다.
    2) 화면 서버를 다섯 띄웁니다(python -m plantimg.app --no-browser --port 0 --results <임시 폴더>).
       첫째는 마우스 흐름, 둘째는 키보드만 쓰는 흐름·잘못된 경로·서버 끄기에 씁니다. 둘째 서버를 끈 뒤에는 흐름 도구가
       같은 주소에 서버를 다시 띄워, 화면이 스스로 새로 열리고 목록이 비었다고 알리는지 봅니다(그 서버는 도구가 끕니다).
       둘째 서버만은 끈 사이에 남이 그 포트를 가져가지 않게 임시 포트 범위 밖의 빈 포트에 '--port N' 으로 띄웁니다
       (e2e_ports.py, 검증 R-01).
       셋째는 검증 지적을 다시 보는 흐름입니다: 표의 칸 값·정의 바꾸기·정렬·여러 개 고르기, 캔버스 픽셀(윤곽선 단면,
       화면 배율 150 %, 거친 단계 타일의 자리), 자로 축척 정하기, 보내지 않은 설정, 내보내는 동안 잠금, 연 뒤에 바뀐 원본,
       받지 못한 타일.
       넷째는 사진 두 장(합성 사본)으로 빠진 사진이 있는 내보내기, 두 장이 함께 바뀐 내보내기, 다시 읽은 뒤의 알림을 봅니다.
       다섯째는 마무리 수정을 봅니다: 물체 0개의 안내(잡티만 있는 사진), 분석이 도는 동안의 Ctrl+S, 파일 목록의
       '다시 분석 필요', 이어 내보내기가 실패했을 때의 잠깐 알림, 도구 막대의 '주의 N', [목록에서 빼기]와 다시 열기.
    3) node 로 tools/phase4_e2e.js 를 돌립니다(Playwright 의 Chromium). 그 도구는 화면을 움직이고 본 것을 JSON 으로 적습니다.
    4) 그 JSON 과 결과 폴더를 이 파일에서 확인합니다.
node 나 Playwright(와 그 Chromium)가 없으면 이 파일의 시험은 건너뜁니다(쓰는 사람의 PC 등).
환경 변수 PLANTIMG_REQUIRE_BROWSER=1 을 주면 건너뛰지 않고 실패합니다(화면 흐름을 꼭 돌려야 하는 확인 단계에서 씁니다).

기대값의 출처
    - 물체 수 36(레시피 기본)·40(붙은 물체 분리 켬), 프로그램이 뺀 물체 3: docs/PHASE4_PLAN.md 0장에서 잰 값
    - 화면 문구: docs/PHASE4_PLAN.md 2.2 와 서버의 글(plantimg.app.session·server·dialogs·paths, plantimg.export)
    - CSV 값: 같은 사진을 plantimg.api.analyze_image 로 이 파일 안에서 다시 잰 값(완전 일치)
    - 열 이름: 이 파일 안에 따로 적은 목록(SPEC 11장·PHASE4_PLAN 8장 표)
    - 표의 칸: 엔진으로 다시 잰 값을 소수 3자리(px 면적은 0자리)로 줄인 글. 화면은 잰 값의 자릿수만 줄여 보입니다
      (자릿수 3 과 0 은 이 파일에 따로 적은 값이고, 서버 응답 columns[].digits 의 뜻과 같습니다).
      줄이는 셈은 이 파일의 decimal 계산입니다(JS 의 toFixed 와 같은 규칙: 정확한 값에서 반올림, 반은 올림)
    - 윤곽선의 굵기: docs/DESIGN.md 2.4(물체 윤곽 = 흰 선 2 px + 바깥 검은 선 1 px, 고른 물체 = 틸블루 3 px + 바깥 흰 선 1 px).
      색은 화면이 tokens.css 에서 푼 값을 흐름 도구가 읽어 와 견줍니다(이 파일에 색 값을 적지 않습니다)

[폴더 열기]는 실제 탐색기를 열지 않습니다. Linux 에서는 첫째 서버의 PATH 앞에 가짜 xdg-open(받은 경로를 파일에 적기만 함)을
두고, 둘째 서버의 PATH 에는 xdg-open 이 없게 합니다(서버가 500 'reveal_failed' 를 주고 화면이 그 글을 보이는지 봄).
그 밖의 운영체제에서는 [폴더 열기]를 누르지 않습니다.
[파일 열기]는 파일 선택 창이 없는 환경(Windows 가 아니고 tkinter 가 없음)에서만 누릅니다. 창이 있는 PC 에서는 누르지 않습니다.

걸린 시간과 단계별 화면을 남기려면 환경 변수 PLANTIMG_E2E_KEEP 에 폴더를 주십시오(보고 JSON 과 캡처가 그 폴더에 남습니다).
"""

import csv
import decimal
import hashlib
import importlib.util
import json
import math
import os
import re
import shutil
import signal
import socket
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest

from plantimg.api import analyze_image, read_image, write_image
from plantimg.scale import mm_per_px_from_dpi, read_resolution

from .e2e_ports import ephemeral_range, quiet_candidates, quiet_port

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E2E_JS = os.path.join(ROOT, "tools", "phase4_e2e.js")
SCENES_PY = os.path.join(ROOT, "tools", "phase4_scenes.py")
URL_MARK = "PLANTIMG_URL "
START_TIMEOUT = 60
NODE_TIMEOUT = 300
ON_LINUX = sys.platform.startswith("linux")

# 시트 1 과 CSV 의 열 이름(축척 있음)과 값의 출처(엔진 행의 키, 또는 (분자, 분모)). 구현의 상수를 쓰지 않습니다.
HEADER_MM = [
    "영상 이름", "물체 번호", "면적_mm2(Area)",
    "최대지름_Feret_mm(Feret)", "최소지름_Feret_mm(MinFeret)", "장폭비_Feret",
    "장축_타원_mm(Major)", "단축_타원_mm(Minor)", "장폭비_타원(AR)",
    "긴변_사각형_mm", "짧은변_사각형_mm", "장폭비_사각형",
    "둘레_mm(Perim.)", "원형도(Circ.)", "충실도(Solidity)",
    "둥글기(Round)", "무게중심X_mm(X)", "무게중심Y_mm(Y)",
]
SOURCE = [None, "Label", "Area", "Feret", "MinFeret", ("Feret", "MinFeret"), "Major", "Minor", "AR",
          "RectL", "RectW", ("RectL", "RectW"), "Perim.", "Circ.", "Solidity", "Round", "X", "Y"]
# SG 3단계(2026-12-10, 사용자 결정 질문 B): 종자 레시피를 내보낸 표에는 SmartGrain 논문 정의로 잰 여섯 열이 맨 끝
# (무게중심Y 뒤)에 붙습니다. 위 18열은 그대로입니다. 값은 analyze_image 의 'sg_rows' 에서 같은 물체 번호의 행(이 키)입니다.
# 화면에도 SG 화면 단계(2026-12-10)부터 SG 값이 있습니다: 화면 API 의 결과(columns)는 앞 16열 뒤에 SG 여섯 열을 보내고,
# 화면 표는 정의 [SG]를 고르면 SG 표가 됩니다(그 흐름은 tests/integration/test_app_sg_e2e.py). 아래 HEAD_MM·HEAD_PX 는
# Feret 을 볼 때의 머리글이라 SG 열이 없습니다. (SG 3단계에 적은 '화면 표에는 아직 SG 열이 없습니다'를 고쳤습니다.)
SG_HEADER_MM = ["길이_SG_mm", "폭_SG_mm", "장폭비_SG", "면적_SG_mm2", "둘레_SG_mm", "원형도_SG"]
SG_SOURCE = ["SG_L", "SG_W", "SG_LWR", "SG_AS", "SG_PL", "SG_CS"]
EXPORT_FILES = ["개체별_결과.xlsx", "개체별_결과_서식.xlsx", "개체별_결과.csv", "분석조건.json"]
HEAD_MM = ["번호", "면적 mm²", "최대 지름 mm", "최소 지름 mm", "장폭비 Feret", "둘레 mm", "원형도", "충실도", "주의"]
HEAD_PX = ["번호", "면적 px²", "최대 지름 px", "최소 지름 px", "장폭비 Feret", "둘레 px", "원형도", "충실도", "주의"]
HEAD_ELLIPSE = ["번호", "면적 mm²", "장축 mm", "단축 mm", "장폭비 타원", "둘레 mm", "원형도", "충실도", "주의"]
HEAD_RECT = ["번호", "면적 mm²", "긴 변 mm", "짧은 변 mm", "장폭비 사각형", "둘레 mm", "원형도", "충실도", "주의"]
# 화면 표의 값 칸이 보이는 엔진 값(정의마다): 면적, 길이, 폭, 장폭비, 둘레, 원형도, 충실도
CELLS = {
    "Feret": ["Area", "Feret", "MinFeret", ("Feret", "MinFeret"), "Perim.", "Circ.", "Solidity"],
    "타원": ["Area", "Major", "Minor", "AR", "Perim.", "Circ.", "Solidity"],
    "사각형": ["Area", "RectL", "RectW", ("RectL", "RectW"), "Perim.", "Circ.", "Solidity"],
}
DISCONNECTED = "프로그램과 연결이 끊겼습니다. 실행.bat을 두 번 눌러 다시 열어 주십시오."
DISCONNECTED_LOSS = "내보내지 않은 작업은 다시 열면 남아 있지 않습니다."
EXPORT_BUSY = "내보내는 중에는 바꿀 수 없습니다. 내보내기가 끝난 뒤에 다시 해 주십시오."
EXPORT_DEFER = "내보내기 요청을 보낸 뒤에 적용합니다. 지금 내보내는 파일에는 들어가지 않습니다."
# [재수정 5차] 내보내기 잠금(누름~그 요청의 답) 동안의 진행 글과, 그 동안 누른 바꾸는 입력을 받지 않을 때의 알림.
# 재수정 6차에 잠금을 없앴으므로 이제는 나오지 않아야 하는 글입니다(PLAN 24.8 의 51)
EXPORT_PREPARING = "내보낼 내용을 정하는 중입니다. 그동안 설정과 편집은 잠깁니다."
EXPORT_LOCKED = "내보낼 내용을 정하는 중이라 받지 않았습니다. 잠긴 칸이 풀리면 다시 해 주십시오."
EXPORT_UNSENT = "아직 분석하지 않은 설정이 있어 내보내지 않았습니다."
EXPORT_AFTER_ANALYSIS = "고친 값으로 먼저 다시 분석합니다. 끝나면 이어서 내보냅니다."
# 다섯째 흐름(마무리 수정)의 화면 글. 구현의 상수를 쓰지 않고 여기에 따로 적습니다(docs/PHASE4_PLAN.md 22장).
EXPORT_AFTER_RUNNING = "분석이 끝나면 이어서 내보냅니다."
EXPORT_CHAIN_FAILED = "다시 분석하지 못해 내보내지 않았습니다. 오류를 확인한 뒤 다시 내보내 주십시오."
NO_OBJECTS = "물체를 찾지 못했습니다. 설정에서 임계값 방법을 바꿔 보십시오."
NO_OBJECTS_MANUAL = "물체를 찾지 못했습니다. 임계값을 낮춰 보십시오."
NO_OBJECTS_SPECKS = "물체를 찾지 못했습니다. 최소 면적보다 작아 지운 조각이 %d개 있습니다. 최소 면적을 낮춰 보십시오."
NO_OBJECTS_SPECKS_MANUAL = ("물체를 찾지 못했습니다. 최소 면적보다 작아 지운 조각이 %d개 있습니다. "
                            "최소 면적이나 임계값을 낮춰 보십시오.")
REMOVED = "사진 1장을 목록에서 뺐습니다. 원본 파일은 그대로입니다. 다시 열면 분석과 뺀 물체가 돌아옵니다."
RESTORED = "목록에서 뺐던 사진 1장을 다시 열었습니다. 분석과 뺀 물체를 되살렸습니다."
MIXED_ADVICE = "이 사진의 축척을 정해 주십시오. 이 사진 없이 내보내려면 사진 목록에서 빼 주십시오."
REREAD_NOTE = "'%s'가 연 뒤에 바뀌어 새로 읽었습니다. 다시 분석해 주십시오."
BATCH_NAMES = ["가.png", "나.png"]      # 넷째 흐름이 쓰는 합성 사본 둘(한 폴더)
FINISH_COPY = "현미 사본.png"          # 다섯째 흐름이 덮어쓰는 합성 사본(검증 V2-03·V2-06)
REMOVED_PLAIN = "사진 1장을 목록에서 뺐습니다. 원본 파일은 그대로입니다."   # 분석이 없던 사진을 뺐을 때
UNREADABLE = "이 파일을 사진으로 읽지 못했습니다."
BATCH_DPI = 300                       # 넷째 흐름이 둘째 사진에 넣는 dpi
REQUIRE_BROWSER = "PLANTIMG_REQUIRE_BROWSER"
ODD_SIZE = (1597, 1099)        # 홀수 크기 합성 사진의 (가로, 세로): 2 와 4 로 나누어떨어지지 않습니다


# ---------------------------------------------------------------------------
# node·Playwright 가 있는지
# ---------------------------------------------------------------------------

def _node_env():
    """node 와 전역 Playwright(와 그 Chromium)를 찾습니다. 돌려주는 값: (node 경로, 환경 변수 dict) 또는 (None, 까닭)."""
    node = shutil.which("node")
    if not node:
        return None, "node 가 없습니다"
    env = dict(os.environ)
    if not env.get("NODE_PATH"):
        npm = shutil.which("npm")
        if npm:
            try:
                out = subprocess.run([npm, "root", "-g"], capture_output=True, text=True, timeout=60)
                if out.returncode == 0 and out.stdout.strip():
                    env["NODE_PATH"] = out.stdout.strip()
            except (OSError, subprocess.SubprocessError):
                pass
    # 브라우저를 실제로 한 번 띄웠다 닫아 봅니다(깔려 있어도 뜨지 않는 PC 가 있습니다).
    probe = ("let pw; try { pw = require('playwright'); } catch (e) { process.exit(5); }"
             "pw.chromium.launch().then((b) => b.close()).then(() => process.exit(0), () => process.exit(4));")
    try:
        out = subprocess.run([node, "-e", probe], capture_output=True, text=True, timeout=120, env=env, cwd=ROOT)
    except (OSError, subprocess.SubprocessError) as e:
        return None, "node 를 돌리지 못했습니다(%s)" % e
    if out.returncode == 5:
        return None, "Playwright 를 불러오지 못했습니다"
    if out.returncode != 0:
        return None, "Playwright 의 Chromium 을 띄우지 못했습니다"
    return node, env


def _no_browser(reason):
    """node·Playwright 가 없을 때: 보통은 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다."""
    if os.environ.get(REQUIRE_BROWSER) == "1":
        pytest.fail("화면 흐름 시험을 돌리지 못했습니다: %s. %s=1 이므로 건너뛰지 않습니다." % (reason, REQUIRE_BROWSER))
    pytest.skip("화면 흐름 시험을 건너뜁니다: %s." % reason)


# ---------------------------------------------------------------------------
# 서버 띄우기
# ---------------------------------------------------------------------------

class Server:
    """python -m plantimg.app --no-browser --port <port> --results <폴더> 를 띄우고 주소를 읽습니다(port 기본 0 = 빈 포트).
    port 를 주면 프로그램이 그 포트부터 찾으므로(find_port) 다른 포트에 뜰 수 있습니다. 그때 port_ok 는 거짓입니다."""

    def __init__(self, results, extra_env, port=0):
        env = dict(os.environ)
        env.update({"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"})
        env.update(extra_env)
        self.lines = []
        self.url = None
        self._found = threading.Event()
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "plantimg.app", "--no-browser", "--port", str(port), "--results", results],
            cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()
        if not self._found.wait(START_TIMEOUT) or self.url is None:
            self.stop()
            raise RuntimeError("서버가 뜨지 않았습니다: %s" % "".join(self.lines))
        # 바란 포트에 이 프로세스가 떠 있는지(다른 포트에 뜨거나, 옆 포트의 다른 plantimg 를 알리고 끝났으면 거짓)
        self.port_ok = port == 0 or (self.url == "http://127.0.0.1:%d/" % port and self.proc.poll() is None)

    def _read(self):
        for raw in self.proc.stdout:
            line = raw.decode("utf-8", "replace")
            self.lines.append(line)
            if line.startswith(URL_MARK) and self.url is None:
                self.url = line[len(URL_MARK):].strip()
                self._found.set()
        self._found.set()

    @property
    def pid(self):
        return self.proc.pid

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(10)
        self._reader.join(5)


def _second_server(results, extra_env):
    """둘째 서버: 임시 포트 범위 밖의 빈 포트에 띄웁니다(검증 R-01. 끈 뒤 같은 주소에 다시 띄울 때 남이 그 포트를 가져가지
    않게. tests/integration/e2e_ports.py). 그 포트에 뜨지 못하면 다른 포트로 몇 번 해 보고, 고를 수 없으면 '--port 0'."""
    for _ in range(5):
        port = quiet_port()
        if port == 0:
            break
        server = Server(results, extra_env, port=port)
        if server.port_ok:
            return server
        server.stop()
    return Server(results, extra_env)


def _answers(url):
    """그 주소의 서버가 살아 있는지(GET /api/ping 이 200 인지)."""
    try:
        with urllib.request.urlopen(url + "api/ping", timeout=3) as response:
            return response.status == 200
    except (OSError, ValueError, urllib.error.URLError):
        return False


def _stop_left_server(url, pid_file):
    """흐름 도구가 다시 띄운 서버가 남아 있으면 끕니다(도구가 도중에 죽었을 때의 뒷정리). 돌려주는 값: 남아 있었는지.

    그 주소가 아직 답할 때만 pid 파일에 적힌 프로세스를 끕니다(이미 끝난 번호를 다른 프로세스가 쓰고 있을 수 있습니다)."""
    if not os.path.isfile(pid_file) or not _answers(url):
        return False
    try:
        with open(pid_file, encoding="utf-8") as f:
            os.kill(int(f.read().strip()), signal.SIGTERM)
    except (OSError, ValueError):
        pass
    return True


def _folder_state(folder):
    """폴더 안 모든 파일의 (상대 경로, 크기, 수정 시각 ns, SHA-256). 원본이 그대로인지 견줍니다."""
    out = []
    for dirpath, dirnames, filenames in os.walk(folder):
        for name in sorted(dirnames):
            p = os.path.join(dirpath, name)
            out.append((os.path.relpath(p, folder), -1, os.stat(p).st_mtime_ns, ""))
        for name in sorted(filenames):
            p = os.path.join(dirpath, name)
            st = os.stat(p)
            with open(p, "rb") as f:
                digest = hashlib.sha256(f.read()).hexdigest()
            out.append((os.path.relpath(p, folder), st.st_size, st.st_mtime_ns, digest))
    return sorted(out)


def _fake_opener(folder, log_name):
    """받은 경로를 log 파일에 한 줄 적기만 하는 가짜 xdg-open 을 folder 에 만듭니다."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "xdg-open")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write('#!/bin/sh\nprintf \'%s\\n\' "$1" >> "$' + log_name + '"\n')
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return folder


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """흐름을 한 번 돌리고 본 것을 모아 돌려줍니다. 이 파일의 시험이 모두 이 결과를 봅니다."""
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("화면 흐름 (합성)"))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.abspath(keep) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)

    made = subprocess.run([sys.executable, SCENES_PY, os.path.join(base, "사진")], capture_output=True, cwd=ROOT,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8"), timeout=120)
    assert made.returncode == 0, made.stderr.decode("utf-8", "replace")
    scenes = json.loads(made.stdout.decode("utf-8").strip().splitlines()[-1])
    folders = [scenes["seed_folder"], scenes["noscale_folder"], scenes["suspect_folder"], scenes["specks_folder"]]
    before = {f: _folder_state(f) for f in folders}

    # 셋째 흐름이 쓰는 합성 사진 둘: 열어 둔 뒤 덮어쓸 사본(원본 폴더의 사진은 건드리지 않습니다)과,
    # 가로·세로가 4 의 배수가 아닌 조각(거친 단계 타일이 제자리에 그려지는지 봅니다).
    changing = os.path.join(base, "바뀌는 사진 (합성)", "현미 바뀜.png")
    os.makedirs(os.path.dirname(changing))
    shutil.copyfile(scenes["seed"], changing)
    odd = os.path.join(base, "홀수 크기 (합성)", "현미 홀수.png")
    os.makedirs(os.path.dirname(odd))
    write_image(odd, read_image(scenes["seed"])[:ODD_SIZE[1], :ODD_SIZE[0]].copy())
    # 사진이 아닌 내용이 든 .png(읽지 못하는 사진): 열 수 있는 사진이 없을 때의 화면을 봅니다
    broken = os.path.join(base, "깨진 사진 (합성)", "깨짐.png")
    os.makedirs(os.path.dirname(broken))
    with open(broken, "wb") as f:
        f.write("이것은 PNG 가 아닙니다(시험).".encode("utf-8"))

    # 넷째 흐름이 쓰는 합성 사본 둘(한 폴더). 흐름 도중에 둘 다 다른 합성 사진으로 덮어씁니다.
    batch_folder = os.path.join(base, "두 장 (합성)")
    os.makedirs(batch_folder)
    batch_files = [os.path.join(batch_folder, name) for name in BATCH_NAMES]
    for target in batch_files:
        shutil.copyfile(scenes["seed"], target)
    # 다섯째 흐름이 쓰는 합성 사본 하나. 흐름 도중에 축척 없는 합성 사진으로, 그다음 다시 처음 사진으로 덮어씁니다
    # (분석 작업이 '연 뒤에 바뀜'으로 끝나는 길과, 뺀 뒤 바뀐 사진을 다시 여는 길. 검증 V2-03·V2-06).
    finish_copy = os.path.join(base, "마무리 사본 (합성)", FINISH_COPY)
    os.makedirs(os.path.dirname(finish_copy))
    shutil.copyfile(scenes["seed"], finish_copy)

    results_main = os.path.join(base, "결과 (첫째)")
    results_second = os.path.join(base, "결과 (둘째)")
    results_detail = os.path.join(base, "결과 (셋째)")
    results_batch = os.path.join(base, "결과 (넷째)")
    results_finish = os.path.join(base, "결과 (다섯째)")
    restart_pid_file = os.path.join(out_dir, "restarted.pid")
    if os.path.isfile(restart_pid_file):
        os.remove(restart_pid_file)
    reveal_log = os.path.join(base, "reveal.log")
    env_main, env_second = {}, {}
    reveal_main = reveal_second = "skip"
    if ON_LINUX:
        fake = _fake_opener(os.path.join(base, "bin"), "PLANTIMG_E2E_REVEAL_LOG")
        empty = os.path.join(base, "empty-bin")
        os.makedirs(empty, exist_ok=True)
        env_main = {"PATH": fake + os.pathsep + os.environ.get("PATH", ""), "PLANTIMG_E2E_REVEAL_LOG": reveal_log}
        env_second = {"PATH": empty}
        reveal_main, reveal_second = "opens", "fails"
    no_dialog = sys.platform != "win32" and importlib.util.find_spec("tkinter") is None

    servers = []
    second_url = None
    restart_left = False
    try:
        main = Server(results_main, env_main)
        servers.append(main)
        second = _second_server(results_second, env_second)
        servers.append(second)
        second_url = second.url
        detail = Server(results_detail, {})
        servers.append(detail)
        batch = Server(results_batch, {})
        servers.append(batch)
        finish = Server(results_finish, {})
        servers.append(finish)
        config = {
            "main": {"url": main.url},
            "second": {"url": second.url, "pid": second.pid},
            "detail": {"url": detail.url},
            "batch": {"url": batch.url, "folder": batch_folder, "first": batch_files[0], "second": batch_files[1]},
            "finish": {"url": finish.url, "changing": finish_copy, "replace_with": scenes["noscale"],
                       "restore_with": scenes["seed"]},
            # 둘째 서버를 끈 뒤 같은 주소에 다시 띄울 때 쓸 것(흐름 도구가 띄우고 끕니다)
            "restart": {"python": sys.executable, "results": results_second, "env": env_second,
                        "pid_file": restart_pid_file},
            "changing": changing,
            "replace_with": scenes["noscale"],
            "odd": odd,
            "broken": broken,
            "scenes": scenes,
            "reveal_main": reveal_main,
            "reveal_second": reveal_second,
            "dialog": "none" if no_dialog else "skip",
            "bad_path": os.path.join(base, "없는 폴더 (합성)", "없음.png"),
            "shots": os.path.join(out_dir, "shots") if keep else None,
        }
        config_path = os.path.join(out_dir, "config.json")
        report_path = os.path.join(out_dir, "report.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=1)
        started = time.monotonic()
        done = subprocess.run([node, E2E_JS, "--config", config_path, "--report", report_path], cwd=ROOT, env=env,
                              capture_output=True, timeout=NODE_TIMEOUT)
        seconds = time.monotonic() - started
        assert os.path.isfile(report_path), "보고 파일이 없습니다: %s" % done.stderr.decode("utf-8", "replace")
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
        second_exit = second.proc.poll()
    finally:
        for server in servers:
            server.stop()
        if second_url:
            restart_left = _stop_left_server(second_url, restart_pid_file)
    after = {f: _folder_state(f) for f in folders}
    revealed = []
    if os.path.isfile(reveal_log):
        with open(reveal_log, encoding="utf-8") as f:
            revealed = [line.rstrip("\n") for line in f if line.strip()]
    return {"report": report, "steps": report["steps"], "scenes": scenes, "config": config, "seconds": seconds,
            "node_exit": done.returncode, "node_stderr": done.stderr.decode("utf-8", "replace"),
            "before": before, "after": after, "results_main": results_main, "results_second": results_second,
            "results_detail": results_detail, "results_batch": results_batch, "results_finish": results_finish,
            "revealed": revealed,
            "second_exit": second_exit, "base": base, "restart_left": restart_left}


@pytest.fixture(scope="module")
def engine(run):
    """같은 사진을 엔진으로 다시 잰 값(화면을 거치지 않음)."""
    path = run["scenes"]["seed"]
    rgb = read_image(path)
    mm = mm_per_px_from_dpi(read_resolution(path)["dpi"])
    return {
        "mm": mm,
        "rgb": rgb,
        "otsu": analyze_image(rgb, auto=True, mm_per_px=mm, recipe="종자"),
        "triangle": analyze_image(rgb, auto={"method": "triangle"}, mm_per_px=mm, recipe="종자"),
        "split": analyze_image(rgb, auto=True, mm_per_px=mm, recipe="종자", settings={"split": True}),
        "px": analyze_image(read_image(run["scenes"]["noscale"]), auto=True, mm_per_px=None, recipe="종자"),
        # 넷째 흐름: 둘째 사진에 넣은 300 dpi 로 다시 잰 값
        "dpi300": analyze_image(rgb, auto=True, mm_per_px=mm_per_px_from_dpi(BATCH_DPI), recipe="종자"),
    }


def step(run, name):
    """그 단계에서 본 것. 흐름이 그 단계까지 가지 못했으면 멈춘 곳과 까닭을 보이며 실패합니다."""
    if name not in run["steps"]:
        pytest.fail("흐름이 '%s' 단계까지 가지 못했습니다. 멈춘 곳: %s\n%s"
                    % (name, json.dumps(run["report"]["error"], ensure_ascii=False, indent=1), run["node_stderr"]))
    return run["steps"][name]


def errors(snap):
    return [n for n in snap["notices"] if n["error"]]


# 흐름 도구가 적은 알림 글 기록(tools/phase4_e2e.js 의 Flow.watchTexts. 2026-12-10). 행동 직후에 화면을 한 번만 읽으면
# CPU 가 바쁜 PC 에서는 그 사이에 다음 글(분석 진행 등)로 바뀌어 처음 알린 글을 놓쳤습니다. 그래서 잠깐 알림과 화면
# 낭독기 글이 바뀔 때마다, 키를 누를 때마다 그때의 화면을 적은 기록의 차례로 봅니다. 한 번의 일에서 함께 바뀐 두 칸은
# 한 항목에 같이 적힙니다. 't' 는 화면 시계(ms)입니다.
# 글 항목의 상태(busy·exportAfter·analyzing·exportDisabled)는 글이 바뀐 순간이 아니라 그 바뀜을 일으킨 일(task)이 끝난 뒤
# 읽은 것입니다(검증 R-03). 같은 일에서 글을 바꾸고 이어서 내보내기를 시작하면(분석이 끝났다는 알림 뒤 이어 내보내기)
# 그 글의 항목에 이미 'export' 가 있습니다. 그래서 '먼저 알림'은 상태가 아니라 항목의 차례로 가릅니다(notice_before_export).
TOAST_SECONDS_MS = 3000          # 잠깐 알림이 스스로 사라지는 시간(docs/DESIGN.md 6장, app.js 의 TOAST_MS)


def texts_after(s, key):
    """그 단계의 기록에서 key 를 처음 누른 항목(누를 때의 화면)과 그 뒤의 글 항목 목록."""
    log = s["texts"]
    at = next((i for i, e in enumerate(log) if e["key"] == key), None)
    assert at is not None, "기록에 %s 를 누른 것이 없습니다: %s" % (key, json.dumps(log, ensure_ascii=False))
    return log[at], [e for e in log[at + 1:] if e["key"] == ""]


def first_change(pressed, after, field):
    """누른 뒤 그 칸('toast' 또는 'live')의 글이 처음 바뀐 항목."""
    for e in after:
        if e[field] != pressed[field]:
            return e
    pytest.fail("누른 뒤 %s 글이 바뀌지 않았습니다: %s" % (field, json.dumps(after, ensure_ascii=False)))


def first_with_live(after, text):
    """화면 낭독기 글이 처음 text 가 된 항목과 그 바로 앞 글 항목(없으면 None)."""
    for i, e in enumerate(after):
        if e["live"] == text:
            return e, (after[i - 1] if i > 0 else None)
    pytest.fail("화면 낭독기에 '%s' 를 알리지 않았습니다: %s" % (text, json.dumps(after, ensure_ascii=False)))


def first_exporting(after):
    """내보내기를 시작한 뒤의 첫 글 항목(하는 일에 'export' 가 있음. 내보내기 진행 글과 '내보냈습니다' 글이 여기부터).
    상태는 그 글을 바꾼 일이 끝난 뒤에 읽으므로, 같은 일에서 내보내기를 시작했으면 내보내기 진행 글이 아니라 그 앞의
    글(예: '분석이 끝났습니다. 물체 36개입니다.')의 항목일 수 있습니다. 내보내기 진행 글 없이 끝나면 None 일 수 있습니다.
    [재수정 5차] 이어 내보내기를 기다리는 동안에도 화면은 '내보내는 중'(busy 의 'export')을 보이므로(PLAN 24.8 의 47), 이어
    내보내기 예약(exportAfter)이 남은 항목은 아직 시작하지 않은 것으로 봅니다."""
    return next((e for e in after if "export" in e["busy"] and not e["exportAfter"]), None)


def notice_before_export(after, notice, done):
    """'알림이 내보내기보다 먼저'인지(검증 R-03): 내보내기를 시작한 뒤의 첫 글 항목(first_exporting)이 있으면 그 항목이,
    없으면(내보내기 진행 글 없이 끝나 'export' 가 든 글 항목이 없음) '내보냈습니다' 항목(done)이 알림 항목(notice)보다
    뒤입니다. 돌려주는 값: (참·거짓, 견준 항목)."""
    later = first_exporting(after)
    if later is None:
        later = done
    return later["n"] > notice["n"], later


def shown(value, digits):
    """화면 표가 보이는 글: 값을 소수 digits 자리로 줄입니다(정확한 값에서 반올림, 반은 올림. JS 의 toFixed 와 같습니다)."""
    step_ = decimal.Decimal(1).scaleb(-digits)
    return str(decimal.Decimal(value).quantize(step_, rounding=decimal.ROUND_HALF_UP))


def want_cells(rows, definition, area_digits=3):
    """엔진 행 → 화면 표의 칸(번호, 값 7칸). 장폭비 Feret·사각형은 표의 두 값으로 나눈 값입니다(CSV 와 같은 계산)."""
    out = []
    for row in rows:
        line = [str(row["Label"])]
        for i, source in enumerate(CELLS[definition]):
            value = row[source[0]] / row[source[1]] if isinstance(source, tuple) else row[source]
            line.append(shown(value, area_digits if i == 0 else 3))
        out.append(line)
    return out


def value_cells(snap):
    """화면에서 읽은 표의 칸에서 마지막 '주의' 칸을 뺀 것."""
    return [line[:-1] for line in snap["cells"]]


# ---------------------------------------------------------------------------
# 시험의 도움 함수(브라우저 없이 돕니다)
# ---------------------------------------------------------------------------

def _entry(n, live, busy):
    """합성 기록 항목(Flow.watchTexts 의 글 항목 꼴)."""
    return {"n": n, "t": 10.0 * n, "key": "", "toast": live, "live": live, "busy": list(busy), "exportAfter": False,
            "analyzing": "false", "exportDisabled": False}


def test_먼저_알림은_내보내기_진행_글이_없어도_내보냈습니다_항목으로_가른다():
    """검증 R-03: 글 항목의 상태는 그 글을 바꾼 일이 끝난 뒤에 읽습니다. 지금 앱은 '분석이 끝났습니다' 알림과 같은 일에서
    내보내기를 시작하므로 그 항목에 'export' 가 있고, 다섯째 흐름에서는 그 뒤에 내보내기 진행 글 없이 '내보냈습니다'가
    나왔습니다. 앱이 내보내기를 다음 일에서 시작하고 진행 글 없이 끝내면 'export' 가 든 글 항목이 없으므로, 그때는
    '내보냈습니다' 항목과 견줍니다(예전 확인은 이 경우 앱이 맞아도 실패했습니다). 합성 기록입니다."""
    notice = _entry(1, EXPORT_AFTER_ANALYSIS, ["analyze-request"])
    analyzed = _entry(2, "분석이 끝났습니다. 물체 36개입니다.", [])
    done = _entry(3, "사진 1장, 물체 36개를 내보냈습니다.", [])
    after = [notice, analyzed, done]
    assert first_exporting(after) is None
    assert notice_before_export(after, notice, done) == (True, done)
    # 지금 앱처럼 같은 일에서 내보내기를 시작하면 그 항목과 견줍니다
    started = _entry(2, "분석이 끝났습니다. 물체 36개입니다.", ["export"])
    assert notice_before_export([notice, started, done], notice, done) == (True, started)
    # 알림이 내보내기보다 늦으면 거짓입니다
    late = _entry(4, EXPORT_AFTER_ANALYSIS, [])
    assert notice_before_export([started, done, late], late, done) == (False, started)
    assert notice_before_export([analyzed, done, late], late, done) == (False, done)
    # [재수정 5차] 이어 내보내기를 기다리는 동안의 '내보내는 중'(예약이 남음)은 시작이 아닙니다
    waiting = dict(_entry(1, EXPORT_AFTER_ANALYSIS, ["analyze-request", "export"]), exportAfter=True)
    assert first_exporting([waiting, analyzed, done]) is None
    assert notice_before_export([waiting, started, done], waiting, done) == (True, started)


def test_둘째_서버의_포트는_임시_포트_범위와_find_port_가_보는_옆_포트까지_피한다():
    """검증 R-01: 고를 수 있는 포트는 그 포트부터 20개(plantimg.app 의 find_port 가 보는 수)가 모두 20000~32767 안이고
    임시 포트 범위 밖입니다. 고른 포트는 지금 붙을 수 있습니다."""
    linux = quiet_candidates((32768, 60999))
    assert linux[0] == 20000 and linux[-1] == 32767 - 19 and len(linux) == 32767 - 19 - 20000 + 1
    assert quiet_candidates((49152, 65535)) == linux                     # Windows·macOS 기본 범위
    assert quiet_candidates((20000, 65535)) == [] and quiet_candidates((1024, 65535)) == []
    mid = quiet_candidates((25000, 60999))
    assert mid and max(mid) + 19 < 25000 and min(mid) == 20000
    port = quiet_port()
    if not quiet_candidates():
        assert port == 0
        return
    low, high = ephemeral_range()
    assert all(not (low <= p <= high) for p in range(port, port + 20)), (port, low, high)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))                     # 지금 붙을 수 있는 포트입니다


# ---------------------------------------------------------------------------
# 흐름 전체
# ---------------------------------------------------------------------------

def test_두_흐름이_끝까지_갔다(run):
    report = run["report"]
    assert report["error"] is None, json.dumps(report["error"], ensure_ascii=False, indent=1)
    assert report["done"] == ["main", "second", "detail", "batch", "finish"], "다섯째 흐름(마무리 수정)까지 끝나야 합니다"
    assert run["node_exit"] == 0, run["node_stderr"]


def test_콘솔_오류와_실패한_요청이_없다(run):
    """미리 알린 것(없는 경로 404, 창 없음 503, 폴더 열기 500, 서버를 끈 뒤의 요청) 말고는 하나도 없어야 합니다."""
    step(run, "narrow")
    main = run["report"]["watch"]["main"]
    assert main["unexpected"] == []
    assert main["pending"] == []
    if run["config"]["reveal_main"] != "fails":
        assert main["expected"] == [], "첫째 흐름에는 400 이상 응답이 없어야 합니다"
    second = step(run, "server_down")["watchBeforeKill"]
    assert second["unexpected"] == []
    assert second["pending"] == []
    assert run["report"]["watch"]["second"]["unexpected"] == []
    # 셋째 흐름: 다른 창이 다른 사진을 연 뒤의 타일 409 만 기대한 것입니다(P-04)
    detail = run["report"]["watch"]["detail"]
    assert detail["unexpected"] == []
    assert detail["pending"] == []
    refused = [item["text"] for item in detail["expected"] if item["kind"] == "http"]
    assert refused and all(re.match(r"409 GET /api/images/[^/]+/tiles/\d+/\d+_\d+\.jpg", text) for text in refused)
    # 넷째 흐름: 400 이상 응답이 하나도 없습니다(바뀐 사진 때문에 막힌 내보내기는 작업의 오류로 옵니다)
    batch = run["report"]["watch"]["batch"]
    assert batch["unexpected"] == [] and batch["pending"] == [] and batch["expected"] == []
    # 다섯째 흐름: 일부러 넣은 틀린 최소 면적(-1)의 400 하나만 기대한 것입니다(R2-03)
    finish = run["report"]["watch"]["finish"]
    assert finish["unexpected"] == [] and finish["pending"] == []
    refused = [item["text"] for item in finish["expected"] if item["kind"] == "http"]
    assert len(refused) == 1 and re.fullmatch(r"400 POST /api/images/[^/]+/analyze", refused[0]), refused
    kinds = sorted(set(item["text"] for item in second["expected"] if item["kind"] == "http"))
    want = ["404 POST /api/open"]
    if run["config"]["dialog"] == "none":
        want.append("503 POST /api/dialog")
    if run["config"]["reveal_second"] == "fails":
        want.append("500 POST /api/reveal")
    assert kinds == sorted(want)


def test_상태를_바꾸는_요청에는_모두_토큰_머리글이_붙는다(run):
    """P-07: 화면이 보낸 POST·PUT 요청을 브라우저에서 지켜봅니다. 토큰 머리글(X-Plantimg-Token) 없이 나간 것이 없어야 합니다."""
    step(run, "server_down")
    for name in ("main", "second", "detail", "batch", "finish"):
        watch = run["report"]["watch"][name]
        assert watch["noToken"] == [], name
        assert watch["withToken"] >= 5, (name, watch["withToken"])      # 열기·읽기·분석·편집·내보내기를 실제로 지켜봤는지


def test_이_PC_밖으로_나가는_요청이_없다(run):
    step(run, "server_down")
    for name in ("main", "second", "detail", "batch", "finish"):
        watch = run["report"]["watch"][name]
        assert watch["external"] == [], name
        assert watch["requests"] > 20, name          # 요청을 실제로 지켜봤는지


# ---------------------------------------------------------------------------
# (가) 빈 화면 → 경로 붙여넣기 → 사진 → 분석
# ---------------------------------------------------------------------------

def test_가_빈_화면은_할_일_한_문장과_채운_버튼_하나(run):
    s = step(run, "empty")
    assert s["view"] == "empty"
    assert s["emptyTitle"] == "사진 파일이나 폴더를 열어 주십시오."
    assert s["primary"] == ["empty-open-files-button"]
    assert s["audit"]["filledButtons"] == ["empty-open-files-button"]
    assert s["files"] == [] and s["notices"] == []


def test_가_경로를_붙여_넣으면_사진이_보이고_채운_버튼은_분석(run):
    s = step(run, "opened")
    assert [f["name"] for f in s["files"]] == ["현미 600dpi.png"]
    assert s["files"][0]["current"] is True and s["status"] == "ready"
    assert len(s["tiles"]) >= 1 and set(s["tiles"]) == {200}, "타일 요청이 모두 200 이어야 합니다"
    assert s["zoom"] is not None and 0 < s["zoom"] <= 1
    assert s["chip"] == "축척 600 dpi · 0.04233 mm/px"
    # 출처는 짧게 적고, 파일에 적힌 원래 값은 접힌 줄에 둡니다(D-09)
    assert s["scaleSource"] == "출처: 파일" and s["scaleFileLine"] == "파일에 적힌 값: 599.9988 dpi"
    assert s["tableMessage"] == "분석을 눌러 주십시오."
    assert s["primary"] == ["analyze-button"] and s["audit"]["filledButtons"] == ["analyze-button"]
    assert s["notices"] == []


def test_가_분석하면_표_36행과_축척_글과_채운_버튼은_내보내기(run):
    s = step(run, "analyzed")
    assert s["status"] == "analyzed" and s["rowCount"] == 36 and s["app"]["rows"] == 36
    assert s["order"] == list(range(1, 37))
    assert s["head"] == HEAD_MM
    assert s["chip"] == "축척 600 dpi · 0.04233 mm/px"
    assert s["primary"] == ["export-button"] and s["audit"]["filledButtons"] == ["export-button"]
    assert s["summary"].startswith("개수 36 평균 최대 지름(Feret) ")
    assert "프로그램이 뺀 물체 3" in s["summary"] and "내가 뺀 물체 0" in s["summary"]
    assert s["tableMessage"] == "" and s["notices"] == []
    assert s["undoTitle"] == "분석 되돌리기" and s["undoDisabled"] is False
    assert s["liveStatus"] == "분석이 끝났습니다. 물체 36개입니다.", "분석이 끝난 것을 화면 낭독기에도 알립니다(U-06)"


# ---------------------------------------------------------------------------
# (나) 사진의 물체 ↔ 표의 행
# ---------------------------------------------------------------------------

def test_나_사진에서_물체를_누르면_표의_그_행이_골라진다(run):
    s = step(run, "photo_click")
    assert s["selectedRows"] == [s["clicked"]] == [7]
    assert s["viewerSelection"] == [7] and s["app"]["selection"] == [7]
    assert s["tableCount"] == "물체 36개 · 고른 물체 1개"


def test_나_표에서_행을_고르면_사진의_고른_물체가_바뀌고_화살표로_옮긴다(run):
    s = step(run, "row_click")
    assert s["selectedRows"] == [12] and s["viewerSelection"] == [12] and s["focus"] == "object-table"
    down = step(run, "arrow_down")
    assert down["selectedRows"] == [13] and down["viewerSelection"] == [13]
    up = step(run, "arrow_up")
    assert up["selectedRows"] == [11] and up["viewerSelection"] == [11]


# ---------------------------------------------------------------------------
# (다) 빼기 → 되돌리기 → 다시 하기
# ---------------------------------------------------------------------------

def test_다_Delete_로_빼고_CtrlZ_로_되돌리고_CtrlY_로_다시_한다(run):
    d = step(run, "delete")
    assert d["excludedRows"] == [11] and d["notes"] == [[11, "뺌"]]
    assert d["rowCount"] == 36, "뺀 물체의 행은 지우지 않고 회색으로 둡니다"
    assert d["summary"].startswith("개수 35 ") and "내가 뺀 물체 1" in d["summary"]
    assert d["undoTitle"] == "11번 빼기 되돌리기"           # 서버의 글(undo_text) + ' 되돌리기'
    u = step(run, "undo")
    assert u["excludedRows"] == [] and u["summary"].startswith("개수 36 ") and "내가 뺀 물체 0" in u["summary"]
    assert u["redoTitle"] == "11번 빼기 다시 하기" and u["redoDisabled"] is False
    assert u["toast"] == "되돌렸습니다(11번 빼기)."
    r = step(run, "redo")
    assert r["excludedRows"] == [11] and r["summary"].startswith("개수 35 ")
    assert r["redoDisabled"] is True and r["undoTitle"] == "11번 빼기 되돌리기"


# ---------------------------------------------------------------------------
# (라) 설정을 바꿔 다시 분석
# ---------------------------------------------------------------------------

def test_라_라벨이_같으면_뺀_물체를_그대로_둔다(run):
    """임계값 방법을 Triangle 로 바꿔도 이 장면의 라벨은 Otsu 와 픽셀까지 같습니다(이 파일의 다른 시험이 엔진으로 확인)."""
    s = step(run, "same_labels")
    assert s["method"] == "triangle" and s["rowCount"] == 36
    assert s["excludedRows"] == [11] and s["summary"].startswith("개수 35 ")
    assert s["undoTitle"] == "다시 분석 되돌리기"
    assert [n for n in s["notices"] if "풀렸습니다" in n["text"]] == []
    back = step(run, "same_labels_undo")
    assert back["method"] == "otsu" and back["excludedRows"] == [11] and back["rowCount"] == 36


def test_라_붙은_물체_분리를_켜면_40행이고_뺀_물체가_풀렸다고_알린다(run):
    s = step(run, "split")
    assert s["split"] == "true" and s["rowCount"] == 40 and s["order"] == list(range(1, 41))
    assert s["excludedRows"] == [] and s["summary"].startswith("개수 40 ") and "내가 뺀 물체 0" in s["summary"]
    released = "다시 분석해 뺀 물체 1개가 풀렸습니다. Ctrl+Z로 되돌릴 수 있습니다."
    assert s["toast"] == released
    assert [n["text"] for n in s["notices"]] == ["알림 " + released]
    marks = [note for _label, note in s["notes"]]
    assert len(marks) == 7 and set(marks) == {"! 분리로 생김"}, "분리로 생긴 물체 7개에 '!' 가 붙습니다(계획 0장)"


def test_라_CtrlZ_로_앞_결과와_뺀_물체가_돌아온다(run):
    s = step(run, "split_undo")
    assert s["split"] == "false" and s["method"] == "otsu" and s["rowCount"] == 36
    assert s["excludedRows"] == [11] and s["summary"].startswith("개수 35 ")
    assert s["toast"] == "되돌렸습니다(다시 분석)."
    assert s["redoTitle"] == "다시 분석 다시 하기"
    assert s["notices"] == [], "되돌린 뒤에는 '뺀 물체가 풀렸습니다' 알림이 남지 않아야 합니다"


def test_라_이_장면에서_Triangle_과_Otsu_의_라벨은_같고_분리를_켜면_다르다(engine):
    import numpy as np
    assert engine["otsu"]["auto_info"]["method"] == "otsu" and engine["triangle"]["auto_info"]["method"] == "triangle"
    assert engine["otsu"]["auto_info"]["threshold"] != engine["triangle"]["auto_info"]["threshold"], "임계값은 다릅니다"
    assert np.array_equal(engine["otsu"]["labels"], engine["triangle"]["labels"])
    assert len(engine["split"]["rows"]) == 40 and len(engine["otsu"]["rows"]) == 36


# ---------------------------------------------------------------------------
# (마) 내보내기
# ---------------------------------------------------------------------------

def test_마_내보내면_알림과_마지막_내보내기_줄이_보인다(run):
    s = step(run, "export")
    assert s["toast"] == "사진 1장, 물체 35개를 내보냈습니다.", "몇 장 몇 개가 나갔는지 함께 알립니다(U-03)"
    assert s["exportName"].endswith("_종자_형태") and s["exportCount"] == "사진 1장 · 물체 35개 · 파일 5개"
    assert s["focus"] == "reveal-button", "내보낸 뒤 초점은 [폴더 열기]로 갑니다(U-05)"
    assert os.path.dirname(s["exportPath"]) == run["results_main"]
    assert os.path.basename(s["exportPath"]) == s["exportName"]
    assert s["revealShown"] is True and errors(s) == []
    later = step(run, "noscale_analyzed")
    assert later["toast"] == "", "잠깐 알림은 3초 뒤 사라집니다"
    assert later["exportName"] == s["exportName"] and later["revealShown"] is True, "마지막 내보내기 줄은 남습니다"


def test_마_폴더_열기는_서버가_만든_결과_폴더를_연다(run):
    if run["config"]["reveal_main"] != "opens":
        pytest.skip("이 운영체제에서는 실제 탐색기가 열리므로 누르지 않았습니다.")
    s = step(run, "reveal")
    assert errors(s) == []
    assert run["revealed"] == [step(run, "export")["exportPath"]], "가짜 xdg-open 이 받은 경로"


def test_마_결과_폴더에_파일_다섯_종류가_있다(run):
    folder = step(run, "export")["exportPath"]
    listed = []
    for dirpath, _dirs, files in os.walk(folder):
        listed += [os.path.relpath(os.path.join(dirpath, name), folder).replace(os.sep, "/") for name in files]
    assert sorted(listed) == sorted(EXPORT_FILES + ["QA/현미 600dpi_QA.jpg"])
    qa = read_image(os.path.join(folder, "QA", "현미 600dpi_QA.jpg"))
    assert qa.shape[1] == 1600 and qa.shape[0] >= 1100 and qa.shape[2] == 3
    with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
        cond = json.load(f)
    image = cond["images"][0]
    assert image["name"] == "현미 600dpi.png" and image["user_excluded"] == [11] and image["n_rows"] == 35
    assert image["threshold"]["method"] == "otsu" and image["settings"]["split"] is False
    assert image["folder"] == run["scenes"]["seed_folder"]


def test_마_CSV_의_행과_값이_엔진으로_다시_잰_값과_완전히_같다(run, engine):
    folder = step(run, "export")["exportPath"]
    path = os.path.join(folder, "개체별_결과.csv")
    with open(path, "rb") as f:
        raw = f.read()
    assert raw[:3] == b"\xef\xbb\xbf", "엑셀에서 한글이 깨지지 않게 utf-8-sig 로 씁니다"
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
    with open(path, encoding="utf-8-sig", newline="") as f:
        table = list(csv.reader(f))
    assert table[0] == HEADER_MM + SG_HEADER_MM                         # SG 3단계: 맨 끝에 SG 여섯 열
    want_rows = [row for row in engine["otsu"]["rows"] if row["Label"] != 11]
    assert len(table) - 1 == len(want_rows) == 35
    assert [int(line[1]) for line in table[1:]] == [row["Label"] for row in want_rows], "뺀 11번이 빠지고 번호는 그대로"
    for line, row in zip(table[1:], want_rows):
        assert line[0] == "현미 600dpi.png"
        for cell, source in zip(line[2:], SOURCE[2:]):
            want = row[source[0]] / row[source[1]] if isinstance(source, tuple) else row[source]
            assert float(cell) == want, (row["Label"], source, cell, want)
    # SG 3단계: 맨 끝 여섯 칸은 엔진이 같은 물체 번호로 잰 SG 값 그대로입니다
    sg = {x["label"]: x for x in engine["otsu"]["sg_rows"]}
    for line, row in zip(table[1:], want_rows):
        assert len(line) == len(HEADER_MM) + len(SG_HEADER_MM)
        for cell, key in zip(line[len(HEADER_MM):], SG_SOURCE):
            assert float(cell) == sg[row["Label"]][key], (row["Label"], key, cell)


def test_마_원본_폴더는_바이트와_시각까지_그대로다(run):
    step(run, "server_down")
    for folder, before in run["before"].items():
        assert run["after"][folder] == before, folder
        assert len(before) == 1, "원본 폴더에는 사진 한 장만 있어야 합니다(결과·임시 파일이 생기지 않음)"


# ---------------------------------------------------------------------------
# (바) 축척 없는 사진
# ---------------------------------------------------------------------------

def test_바_축척_없는_사진은_주의와_px_머리글로_보인다(run):
    opened = step(run, "noscale_opened")
    assert opened["chip"] == "주의 축척 없음 · px 단위"
    assert [f["name"] for f in opened["files"]] == ["현미 600dpi.png", "현미 축척없음.png"]
    assert opened["primary"] == ["analyze-button"]
    assert any("축척 없음: 길이·면적이 px 단위입니다" in t for t in opened["scaleNotices"])
    s = step(run, "noscale_analyzed")
    assert s["rowCount"] == 36 and s["head"] == HEAD_PX
    assert s["chip"] == "주의 축척 없음 · px 단위"
    assert "평균 최대 지름(Feret)" in s["summary"] and " px " in s["summary"] and " mm" not in s["summary"]


def test_바_mm_사진과_함께_내보내면_막히고_서버의_글이_보인다(run):
    s = step(run, "export_mixed")
    found = [n for n in errors(s) if n["source"] == "export"]
    assert len(found) == 1
    assert "'현미 축척없음.png'에 축척이 없어 mm 표에 넣을 수 없습니다." in found[0]["text"]
    assert "이 사진의 축척을 정해 주십시오." in found[0]["text"]
    assert found[0]["text"].count("현미 축척없음.png") == 1, "글에 이미 있는 파일 이름을 아래에 한 번 더 적지 않습니다(D-09)"
    assert "내보냈습니다." not in s["toast"]
    assert s["exportName"] == step(run, "export")["exportName"], "막힌 내보내기는 마지막 내보내기 줄을 바꾸지 않습니다"
    assert len(os.listdir(run["results_main"])) == 1, "막힌 내보내기는 결과 폴더를 만들지 않습니다"


def test_바_dpi_를_넣으면_mm_로_바뀌고_다시_분석된다(run):
    s = step(run, "dpi_applied")
    assert s["chip"] == "축척 600 dpi · 0.04233 mm/px"
    assert s["status"] == "analyzed" and s["rowCount"] == 36 and s["head"] == HEAD_MM
    assert s["undoTitle"] == "축척 바꾸기 되돌리기"
    assert " mm" in s["summary"] and " px " not in s["summary"]
    assert s["scaleValue"] == "600 dpi · 0.04233 mm/px" and s["scaleError"] == ""
    assert s["focus"] == "dpi-input", "dpi 칸에서 Enter 를 눌러도 초점이 그 칸에 남습니다(U-05)"


# ---------------------------------------------------------------------------
# (자) 분리 의심 '?'
# ---------------------------------------------------------------------------

def test_자_분리_의심은_표의_주의_칸과_인스펙터_주의에_보인다(run):
    s = step(run, "suspect")
    assert s["rowCount"] == 5 and s["split"] == "true"
    notes = dict((label, note) for label, note in s["notes"])
    assert s["marked"] in notes and notes[s["marked"]] == "? 분리로 생김, 분리 의심"
    assert sorted(note for label, note in notes.items() if label != s["marked"]) == ["! 분리로 생김"] * 3
    found = [n for n in s["notices"] if n["code"] == "split_suspect"]
    assert len(found) == 1 and found[0]["kind"] == "주의" and found[0]["error"] is False
    assert found[0]["text"].startswith("주의 분리 조각 1개는 낟알이 아닐 수 있습니다(번호 옆 ?)")
    # 권고는 화면에서 할 수 있는 일입니다(D-04). 화면에 없는 'QA 그림'을 보라고 하지 않습니다.
    assert "사진에서 번호 옆 ? 물체를 확인해 주십시오. 낟알이 아니면 빼 주십시오." in found[0]["text"]
    assert "QA" not in found[0]["text"]
    assert s["selectedRows"] == [s["marked"]] == s["viewerSelection"]


# ---------------------------------------------------------------------------
# (사) 키보드만으로
# ---------------------------------------------------------------------------

def test_사_키보드만으로_열고_분석한다(run):
    opened = step(run, "kb_opened")
    assert opened["tabs"][-1] == "empty-path-input"
    assert opened["status"] == "ready" and opened["focus"] == "scale-chip"
    analyzed = step(run, "kb_analyzed")
    assert analyzed["tabs"][-1] == "analyze-button"
    assert len(analyzed["tabs"]) <= 3, "축척 확인 뒤 Tab 몇 번으로 [분석]에 닿아야 합니다"
    assert analyzed["rowCount"] == 36 and analyzed["focus"] == "object-table"


def test_사_초점은_2px_틸블루_링으로_보인다(run):
    for name in ("kb_opened", "kb_analyzed"):
        ring = step(run, name)["ring"]
        assert ring["style"] == "solid" and ring["width"] == "2px" and ring["offset"] == "2px", (name, ring)
        assert ring["isAccent"] is True, (name, ring)


def test_사_키보드만으로_빼고_되돌리고_내보낸다(run):
    cursor = step(run, "kb_cursor")
    assert cursor["selectedRows"] == [3] and cursor["viewerSelection"] == [3]
    deleted = step(run, "kb_delete")
    assert deleted["excludedRows"] == [3] and deleted["summary"].startswith("개수 35 ")
    undone = step(run, "kb_undo")
    assert undone["excludedRows"] == [] and undone["summary"].startswith("개수 36 ")
    redone = step(run, "kb_redo")
    assert redone["excludedRows"] == [3] and redone["summary"].startswith("개수 35 ")
    exported = step(run, "kb_export")
    assert exported["tabs"][-1] == "export-button" and exported["toast"] == "사진 1장, 물체 35개를 내보냈습니다."
    assert exported["focus"] == "reveal-button", "내보내는 동안 잠긴 버튼에서 초점이 사라지지 않고 [폴더 열기]로 갑니다(U-05)"
    folder = exported["exportPath"]
    assert os.path.dirname(folder) == run["results_second"]
    with open(os.path.join(folder, "개체별_결과.csv"), encoding="utf-8-sig", newline="") as f:
        table = list(csv.reader(f))
    assert len(table) - 1 == 35 and 3 not in [int(line[1]) for line in table[1:]]


def test_사_폴더를_열지_못하면_서버의_글과_폴더_경로가_보인다(run):
    if run["config"]["reveal_second"] != "fails":
        pytest.skip("이 운영체제에서는 실제 탐색기가 열리므로 누르지 않았습니다.")
    s = step(run, "kb_reveal")
    found = [n for n in errors(s) if n["source"] == "reveal"]
    assert len(found) == 1
    assert "결과 폴더를 열지 못했습니다." in found[0]["text"]
    assert "탐색기에서 결과 폴더를 직접 열어 주십시오." in found[0]["text"]
    assert step(run, "kb_export")["exportPath"] in found[0]["text"]


# ---------------------------------------------------------------------------
# (아) 오류와 연결 끊김
# ---------------------------------------------------------------------------

def test_아_파일_선택_창이_없으면_서버의_안내를_보이고_경로_입력칸에_초점을_둔다(run):
    if run["config"]["dialog"] != "none":
        pytest.skip("파일 선택 창이 뜨는 PC 에서는 [파일 열기]를 누르지 않았습니다.")
    s = step(run, "dialog")
    found = [n for n in errors(s) if n["source"] == "open"]
    assert len(found) == 1
    assert "이 PC에서는 파일 선택 창을 열 수 없습니다." in found[0]["text"]
    assert "파일이나 폴더 경로를 붙여 넣어 주십시오." in found[0]["text"]
    assert s["focus"] == "path-input"


def test_아_잘못된_경로의_오류_글은_알림_칸에_남는다(run):
    s = step(run, "bad_path")
    found = [n for n in errors(s) if n["source"] == "open"]
    assert len(found) == 1
    assert "이 경로에 파일이나 폴더가 없습니다." in found[0]["text"]
    assert "경로를 다시 확인해 주십시오." in found[0]["text"]
    assert [f["name"] for f in s["files"]] == ["현미 600dpi.png"], "잘못된 경로로는 목록이 바뀌지 않습니다"
    later = step(run, "server_down")
    assert later["secondsSinceError"] >= 3.2
    assert [n["text"] for n in errors(later) if n["source"] == "open"] == [found[0]["text"]], "3초가 지나도 남습니다"


def test_아_서버를_끄면_연결이_끊겼다는_글이_보인다(run):
    s = step(run, "server_down")
    assert s["alert"] == DISCONNECTED + " " + DISCONNECTED_LOSS, "다시 열면 무엇이 남지 않는지도 알립니다(U-11)"
    assert s["app"]["offline"] is True
    assert run["second_exit"] is not None, "둘째 서버는 흐름 도구가 껐어야 합니다"


def test_아_프로그램을_다시_띄우면_화면이_새로_열리고_목록이_비었다고_알린다(run):
    """U-11·R1-07: 끈 서버와 같은 주소에 새 서버를 띄웁니다(실행.bat 을 다시 누른 것과 같습니다).
    화면은 스스로 새로 열리고, 빈 화면에 목록이 비었다는 것을 한 번 알립니다. 연결이 끊겼다는 글은 사라집니다."""
    down = step(run, "server_down")
    assert [f["name"] for f in down["files"]] == ["현미 600dpi.png"], "끄기 전에는 목록에 사진이 있었습니다"
    s = step(run, "restarted")
    assert s["view"] == "empty" and s["files"] == []
    assert s["emptyNote"] == "프로그램이 다시 시작되어 목록이 비었습니다."
    assert s["emptyTitle"] == "사진 파일이나 폴더를 열어 주십시오."
    assert s["alert"] == "" and s["app"]["offline"] is False
    assert s["primary"] == ["empty-open-files-button"]
    restarted = run["report"]["restarted"]
    assert restarted["url"] == run["config"]["second"]["url"], "같은 주소에 다시 띄웠습니다"
    assert restarted["pid"] != run["config"]["second"]["pid"], "끈 서버가 아니라 새로 띄운 서버입니다"
    assert restarted["stopped"] is True and run["restart_left"] is False, "다시 띄운 서버는 흐름 도구가 껐어야 합니다"
    # 다시 띄워 본 기록(검증 R-01): 마지막이 바라는 주소이고, 그 앞(있으면)은 다른 주소에 떠서 끈 자식입니다
    attempts = restarted["attempts"]
    assert attempts and attempts[-1]["url"] == restarted["url"] and attempts[-1]["pid"] == restarted["pid"]
    assert all(a["url"] != restarted["url"] for a in attempts[:-1]), attempts


def test_아_둘째_서버는_임시_포트_범위_밖의_포트에_띄운다(run):
    """검증 R-01: 둘째 서버는 끈 뒤 같은 주소에 다시 띄우므로, 운영체제가 임시 포트로 나눠 주지 않는 포트(그 포트부터
    find_port 가 보는 20개까지 범위 밖)에 띄웁니다. 그래야 끈 사이에 다른 소켓이 그 포트를 가져가기 어렵습니다.
    고를 수 있는 포트가 없는 PC(임시 포트 범위가 20000~32767 을 덮음)에서는 예전처럼 빈 포트에 띄우므로 보지 않습니다."""
    port = int(run["config"]["second"]["url"].rsplit(":", 1)[1].strip("/"))
    if not quiet_candidates():
        pytest.skip("이 PC 의 임시 포트 범위 %s 밖에서 고를 수 있는 포트가 없습니다" % (ephemeral_range(),))
    assert port in quiet_candidates(), (port, ephemeral_range())


# ---------------------------------------------------------------------------
# 검증 지적 다시 보기(셋째 흐름): 표의 값, 정렬·고르기, 캔버스 픽셀, 자, 잠금, 바뀐 원본, 받지 못한 타일
# ---------------------------------------------------------------------------

def test_열_수_있는_사진이_없으면_할_일을_알리고_파일_열기를_채운다(run):
    """U-10: 사진이 아닌 파일 하나만 열었습니다. 서버의 오류 글이 알림에 남고, 가운데에는 할 일 한 문장이 보입니다.
    채운 버튼은 사이드바의 [파일 열기] 하나입니다(쓸 수 없는 [분석]·[내보내기]를 채우지 않습니다)."""
    s = step(run, "no_openable")
    assert s["view"] == "photo" and [(f["name"], f["status"], f["current"]) for f in s["files"]] == [("깨짐.png", "failed", False)]
    assert s["stageMessage"] == "열 수 있는 사진이 없습니다. 파일이나 폴더를 다시 열어 주십시오."
    assert s["primary"] == ["open-files-button"] == s["audit"]["filledButtons"]
    found = [n for n in errors(s) if n["source"] == "load"]
    assert len(found) == 1 and "이 파일을 사진으로 읽지 못했습니다." in found[0]["text"] and "깨짐.png" in found[0]["text"]
    assert s["focus"] == "path-input", "빈 화면의 입력칸이 사라져도 초점이 옆의 경로 입력칸으로 갑니다(U-05)"
    audit = s["audit"]
    assert audit["contrastFailureCount"] == 0 and audit["offTokenCount"] == 0
    assert audit["clipped"] == [] and audit["wrapped"] == []


def test_표의_칸은_엔진으로_다시_잰_값을_자릿수만_줄인_것이다(run, engine):
    """P-01: 표에 적힌 글 자체를 봅니다(행 수만 보지 않습니다). mm 사진은 소수 3자리입니다."""
    want = want_cells(engine["otsu"]["rows"], "Feret")
    assert len(want) == 36
    for name in ("analyzed", "d_analyzed"):
        s = step(run, name)
        assert s["head"] == HEAD_MM and s["definition"] == "Feret", name
        assert value_cells(s) == want, name
    assert want[0][1] != shown(engine["otsu"]["rows"][0]["Area"], 2), "자릿수를 실제로 견주는지(3자리와 2자리는 다릅니다)"


def test_축척_없는_사진의_표는_px_값이고_면적은_정수로_보인다(run, engine):
    s = step(run, "noscale_analyzed")
    want = want_cells(engine["px"]["rows"], "Feret", area_digits=0)
    assert value_cells(s) == want
    assert all("." not in line[1] for line in want), "px 면적은 소수점 없이 보입니다"
    assert any(title.endswith("면적_px2(Area)") for title in s["headTitles"])


@pytest.mark.parametrize("name, definition, head", [("def_ellipse", "타원", HEAD_ELLIPSE),
                                                   ("def_rect", "사각형", HEAD_RECT)])
def test_길이_폭_정의를_바꾸면_머리글과_값이_그_정의의_것이다(run, engine, name, definition, head):
    """P-01: 타원(Major·Minor·AR)과 사각형(긴 변·짧은 변·둘의 비)은 Feret 과 값이 다릅니다. 한 표에 정의를 섞지 않습니다."""
    s = step(run, name)
    assert s["definition"] == definition and s["head"] == head
    want = want_cells(engine["otsu"]["rows"], definition)
    assert value_cells(s) == want
    assert want != want_cells(engine["otsu"]["rows"], "Feret"), "이 장면에서 정의마다 값이 실제로 다른지"
    assert s["rowCount"] == 36 and s["order"] == list(range(1, 37)), "정의를 바꿔도 다시 분석하지 않습니다"


def test_머리글_풀이에_null_이_없고_ImageJ_에_없는_값은_그렇게_적는다(run):
    """D-01·U-07: ImageJ 이름이 없는 열(장폭비 Feret, 사각형 세 열)의 풀이에 'null' 이 보이면 안 됩니다."""
    for name in ("d_analyzed", "def_ellipse", "def_rect", "noscale_analyzed"):
        titles = step(run, name)["headTitles"]
        assert len(titles) == 9 and all(titles), name
        assert all("null" not in title and "undefined" not in title for title in titles), (name, titles)
    feret = step(run, "d_analyzed")["headTitles"]
    assert feret[1] == "면적 · ImageJ 이름 Area · 결과표 열 면적_mm2(Area)"
    assert feret[4] == "장폭비(Feret) · ImageJ에 없는 값 · 결과표 열 장폭비_Feret"
    rect = step(run, "def_rect")["headTitles"]
    assert [title.split(" · ")[1] for title in rect[2:5]] == ["ImageJ에 없는 값"] * 3
    ellipse = step(run, "def_ellipse")["headTitles"]
    assert [title.split(" · ")[1] for title in ellipse[2:5]] == ["ImageJ 이름 Major", "ImageJ 이름 Minor", "ImageJ 이름 AR"]


def test_머리글을_누르면_오름차순_내림차순_번호순으로_바뀐다(run, engine):
    """P-06: 면적 머리글을 세 번 누릅니다. 순서는 엔진 값으로 다시 정렬한 것과 같아야 합니다."""
    area = dict((row["Label"], row["Area"]) for row in engine["otsu"]["rows"])
    assert len(set(area.values())) == len(area), "이 장면의 면적은 모두 달라 순서가 하나로 정해집니다"
    up = step(run, "sort_asc")
    assert up["order"] == sorted(area, key=area.get)
    assert up["ariaSort"] == ["none", "ascending"] + ["none"] * 7
    assert [line[0] for line in up["cells"]] == [str(label) for label in up["order"]], "칸의 번호도 행과 함께 움직입니다"
    down = step(run, "sort_desc")
    assert down["order"] == sorted(area, key=area.get, reverse=True)
    assert down["ariaSort"] == ["none", "descending"] + ["none"] * 7
    back = step(run, "sort_reset")
    assert back["order"] == list(range(1, 37)) and back["ariaSort"] == ["none"] * 9


def test_Shift_로_이어_고르고_CtrlA_로_모두_고르고_Esc_로_푼다(run):
    """P-06: 표에서 고른 것이 사진의 고른 물체와 늘 같습니다."""
    ranged = step(run, "shift_range")
    assert ranged["selectedRows"] == [3, 4, 5, 6, 7] == ranged["viewerSelection"]
    assert ranged["tableCount"] == "물체 36개 · 고른 물체 5개"
    everything = step(run, "select_all")
    assert everything["selectedRows"] == list(range(1, 37)) == everything["viewerSelection"]
    assert everything["tableCount"] == "물체 36개 · 고른 물체 36개"
    nothing = step(run, "select_none")
    assert nothing["selectedRows"] == [] == nothing["viewerSelection"] and nothing["tableCount"] == "물체 36개"


def test_캔버스에_윤곽이_실제로_그려지고_끄면_지워진다(run):
    """P-02: 윤곽 캔버스의 픽셀을 셉니다. 윤곽과 번호를 끄면 한 픽셀도 남지 않습니다(고른 물체·가리킨 물체 없음)."""
    canvas = step(run, "canvas")
    on, off = canvas["on"], canvas["off"]
    assert on["dpr"] == 1 and on["viewerDpr"] == 1
    assert on["tiles"] == on["css"] == on["overlay"], "화면 배율 100 % 에서는 캔버스 크기가 칸의 CSS 크기와 같습니다"
    assert on["overlayPainted"] > 36 * 100, "물체 36개의 윤곽과 번호"
    assert off["overlayPainted"] == 0
    assert on["tilesPainted"] == off["tilesPainted"] > 0, "사진은 그대로입니다"
    extent = canvas["extent"]
    assert abs(extent["drawn"][0] - extent["expect"][0]) <= 1 and abs(extent["drawn"][1] - extent["expect"][1]) <= 1
    # 사진(1600 × 1100)이 이 배율로 그려진 넓이만큼 칠해집니다(가장자리 반 픽셀 차이는 1 % 안)
    assert on["tilesPainted"] == pytest.approx(1600 * 1100 * extent["zoom"] ** 2, rel=0.01)


def test_화면_배율_150_에서_캔버스는_기기_픽셀_크기이고_사진은_제자리에_그려진다(run):
    """P-02: 배율이 1.5 이면 캔버스는 칸의 1.5 배 픽셀이고, 사진의 오른쪽·아래 끝이 좌표 셈과 1픽셀 안에서 같습니다."""
    info, extent = step(run, "dpr")["info"], step(run, "dpr")["extent"]
    assert info["dpr"] == 1.5 and info["viewerDpr"] == 1.5
    want = [round(info["rect"][0] * 1.5), round(info["rect"][1] * 1.5)]
    assert info["tiles"] == want and info["overlay"] == want
    assert abs(extent["drawn"][0] - extent["expect"][0]) <= 1 and abs(extent["drawn"][1] - extent["expect"][1]) <= 1
    base = step(run, "canvas")["extent"]
    assert extent["expect"][0] == pytest.approx(base["expect"][0] * 1.5), "같은 사진이 1.5 배 픽셀로 그려집니다"


def test_거친_단계_타일은_단계의_실제_축소_비율로_제자리에_그려진다(run):
    """P-02: 가로·세로가 4 의 배수가 아닌 사진(1597 × 1099)에서 가장 고운 단계의 타일을 막고 크게 확대합니다.
    거친 단계(799 × 550)의 축소 비율은 2 가 아니라 1597/799 입니다. 2 로 그리면 사진 끝이 배율만큼(3 px 넘게) 어긋납니다."""
    coarse = step(run, "coarse")
    assert coarse["size"] == list(ODD_SIZE)
    level = coarse["levels"][1]
    assert [level["width"], level["height"]] == [799, 550]
    assert level["scale_x"] == pytest.approx(ODD_SIZE[0] / 799) and level["scale_y"] == pytest.approx(ODD_SIZE[1] / 550)
    assert coarse["zoom"] >= 3 and coarse["cornerInside"] is True
    wrong = (799 * 2 - ODD_SIZE[0]) * coarse["zoom"]
    assert wrong > 3, "비율을 2 로 잘못 쓰면 생길 어긋남(px)이 허용 오차 1 px 보다 커야 이 시험이 뜻이 있습니다"
    assert abs(coarse["drawn"][0] - coarse["expect"][0]) <= 1, coarse
    assert abs(coarse["drawn"][1] - coarse["expect"][1]) <= 1, coarse


def _pixels(line):
    """단면 한 줄 → 칸마다 색([r, g, b]) 또는 None(투명). 반쯤 투명한 픽셀(번진 선)이 있으면 실패합니다."""
    out = []
    for r, g, b, a in line:
        assert a in (0, 255), "윤곽선이 번졌습니다(반투명 픽셀): %s" % (line,)
        out.append([r, g, b] if a == 255 else None)
    return out


def test_윤곽선은_번지지_않고_DESIGN_의_굵기대로_그려진다(run):
    """D-07: 화면 배율 100 %, 400 % 확대에서 세로 직선 윤곽의 가로 단면(기기 픽셀)을 봅니다.
    단면의 가운데(n)가 물체 경계입니다. 왼쪽이 물체 밖, 오른쪽이 물체 안입니다. 색은 화면이 토큰에서 푼 값입니다."""
    e = step(run, "edges")
    tokens = e["tokens"]
    n = 6
    assert e["zoom"] == 4 and e["dpr"] == 1 and e["edge"]["length"] >= 8
    line, outer = tokens["--photo-outline"], tokens["--photo-outline-outer"]
    normal = _pixels(e["normal"])
    assert normal == [None] * (n - 2) + [outer, line, line] + [None] * (n - 1), "흰 선 2 px + 바깥 검은 선 1 px"
    picked, picked_outer = tokens["--photo-selected"], tokens["--photo-selected-outer"]
    selected = _pixels(e["selected"])
    assert selected == [None] * (n - 3) + [picked_outer, picked, picked, picked] + [None] * (n - 1), \
        "틸블루 3 px + 바깥 흰 선 1 px"
    assert picked != line and picked != outer, "고른 물체의 색이 실제로 다른 색인지"


def test_내가_뺀_물체의_윤곽은_또렷한_점선이다(run):
    """D-07: 뺀 물체는 가는 흰·검 점선입니다. 한 픽셀 폭으로 또렷하고(반투명 없음) 물체 안쪽은 칠하지 않습니다."""
    e = step(run, "edges")
    tokens = e["tokens"]
    n = 6
    light, dark = tokens["--photo-dash-light"], tokens["--photo-dash-dark"]
    seen = []
    assert len(e["excluded"]) == 9
    for raw in e["excluded"]:
        row = _pixels(raw)
        assert row[n:] == [None] * n, "물체 안쪽에는 그리지 않습니다"
        assert row[:n - 2] == [None] * (n - 2)
        assert row[n - 2] == tokens["--photo-outline-outer"] and row[n - 1] in (light, dark), row
        seen.append(row[n - 1])
    assert light in seen and dark in seen, "세로로 9줄을 보면 점선의 밝은 토막과 어두운 토막이 모두 보입니다"
    assert e["focusAfterExclude"] == "object-table", "[빼기]를 키보드로 눌러 버튼이 잠겨도 초점이 표로 갑니다(U-05)"


def test_자의_두_점이_같은_자리면_안내가_바뀌고_적용을_쓸_수_없다(run):
    """D-02: 거리 0 인 자는 서버에 보내지 않습니다. 오류 글이 남지 않고 할 일을 안내합니다."""
    start = step(run, "ruler_start")
    assert start["rulerGuide"] == "사진에서 자의 첫 눈금을 눌러 주십시오."
    assert "ruler-apply-button" in start["disabled"] and start["scaleError"] == ""
    same = step(run, "ruler_same")
    assert same["rulerGuide"] == "두 점이 같은 자리입니다. 자의 두 눈금을 따로 찍어 주십시오."
    assert "ruler-apply-button" in same["disabled"], "실제 길이를 넣어도 [적용]은 잠겨 있습니다"
    assert same["scaleError"] == "" and errors(same) == []
    assert same["scalePuts"] == 0, "길이 칸에서 Enter 를 눌러도 잠긴 [적용]을 지나쳐 서버로 가지 않습니다(R1-05)"
    assert same["chip"] == "축척 600 dpi · 0.04233 mm/px", "축척은 바뀌지 않았습니다"


def test_자로_정한_축척은_두_점_거리와_넣은_길이로_정해지고_표가_그_축척으로_바뀐다(run, engine):
    """P-06: 사진의 (200, 300) 과 (1400, 800) 을 누르고 50.8 mm 를 넣습니다. 거리는 √(1200² + 500²) = 1300 px 입니다."""
    points = step(run, "ruler_points")
    assert points["rulerGuide"].startswith("두 점 사이는 1300 px입니다. 실제 길이를 넣어 주십시오.")
    assert "ruler-apply-button" not in points["disabled"]
    s = step(run, "ruler_applied")
    scale = s["scale"]
    assert scale["method"] == "points" and scale["real_length_mm"] == 50.8
    (x0, y0), (x1, y1) = scale["points"]
    assert (x0, y0, x1, y1) == pytest.approx((200, 300, 1400, 800), abs=0.01), "누른 자리의 사진 좌표"
    mm = 50.8 / math.hypot(x1 - x0, y1 - y0)
    assert scale["mm_per_px"] == pytest.approx(mm, rel=1e-12)
    assert mm == pytest.approx(50.8 / 1300, rel=1e-6)
    dpi = ("%.1f" % (25.4 / mm)).rstrip("0").rstrip(".")
    assert s["chip"] == "축척 %s dpi · %.4g mm/px" % (dpi, mm) == "축척 650 dpi · 0.03908 mm/px"
    assert s["undoTitle"] == "축척 바꾸기 되돌리기" and s["status"] == "analyzed" and s["head"] == HEAD_MM
    again = analyze_image(engine["rgb"], auto=True, mm_per_px=scale["mm_per_px"], recipe="종자")
    assert value_cells(s) == want_cells(again["rows"], "Feret"), "표는 새 축척으로 다시 잰 값입니다"
    assert value_cells(s) != want_cells(engine["otsu"]["rows"], "Feret")
    assert s["rulerGuide"] == "" and s["focus"] == "scale-ruler-button", "자 칸이 닫혀도 초점이 사라지지 않습니다(U-05)"
    assert s["scaleSource"] == "출처: 두 점"
    undone = step(run, "ruler_undo")
    assert undone["chip"] == "축척 600 dpi · 0.04233 mm/px" and undone["toast"] == "되돌렸습니다(축척 바꾸기)."
    assert value_cells(undone) == want_cells(engine["otsu"]["rows"], "Feret")


def test_최소_면적_칸을_비워도_단위가_px_로_바뀌지_않는다(run):
    """U-01: 칸을 비운 채 0.8초 둔 뒤 0.5 를 넣습니다. 서버가 받은 값은 0.5 mm² 여야 합니다(0.5 px 이 아님)."""
    blank = step(run, "min_area_blank")
    assert blank["minAreaValue"] == "" and blank["minAreaUnit"] == "mm²"
    assert blank["status"] == "analyzed" and blank["rowCount"] == 36 and errors(blank) == []
    typed = step(run, "min_area_typed")
    assert typed["given"] == {"min_area_mm2": 0.5}
    assert typed["minAreaValue"] == "0.5" and typed["minAreaUnit"] == "mm²"


def test_수동_값_칸에는_지금_임계값이_들어_있고_그_값으로_분석한다(run, engine):
    """U-04: [수동 값]을 고르면 칸이 비어 있지 않습니다. 값의 뜻을 한 줄로 알리고, Enter 를 누르면 그 값으로 분석합니다."""
    threshold = engine["otsu"]["auto_info"]["threshold"]
    s = step(run, "manual_shown")
    assert s["method"] == "manual" and s["manualValue"] == shown(threshold, 2)
    assert s["manualHelp"] == ("배경과의 색 차이입니다. 값이 클수록 배경과 뚜렷이 다른 곳만 물체로 봅니다. "
                               "ImageJ의 0~255 값과 다릅니다.")
    assert s["status"] == "analyzed" and s["rowCount"] == 36, "값을 정하기 전에는 다시 분석하지 않습니다"
    assert s["manualPending"] == "Enter를 누르면 이 값으로 다시 분석합니다.", "무엇을 하면 분석되는지 한 줄로 알립니다(R1-01)"
    applied = step(run, "manual_applied")
    assert applied["settings"]["method"] == "manual" and applied["settings"]["value"] == float(s["manualValue"])
    assert applied["threshold"]["method"] == "manual" and applied["threshold"]["value"] == float(s["manualValue"])
    assert applied["status"] == "analyzed" and applied["rowCount"] == 36
    assert applied["manualPending"] == "" and applied["tableDimmed"] is False
    back = step(run, "settings_reset")
    assert back["method"] == "otsu" and back["manualHelp"] == "" and back["manualPending"] == ""


def test_수동_값만_고르고_분석하지_않은_동안에는_표가_흐리고_내보내지_않는다(run):
    """R1-01: [수동 값]을 고르면 칸에 값이 채워지지만 아직 그 값으로 분석한 것이 아닙니다. 그동안 표는 '다시 분석 필요'로
    흐리고 채운 버튼은 [분석]입니다. Ctrl+S 를 눌러도 내보내지 않고(요청 0건, 결과 폴더 그대로) 까닭과 할 일을 알립니다."""
    before = step(run, "settings_reset")
    assert before["tableDimmed"] is False and before["primary"] == ["export-button"]
    s = step(run, "unsent")
    assert s["method"] == "manual" and s["manualValue"] != ""
    assert s["tableDimmed"] is True and s["tableCount"] == "다시 분석 필요 · 물체 36개"
    assert s["primary"] == ["analyze-button"], "보이는 설정과 표가 다른 동안 채운 버튼은 [분석]입니다"
    assert s["manualPending"] == "Enter를 누르면 이 값으로 다시 분석합니다."
    assert s["status"] == "analyzed" and s["rowCount"] == 36 and errors(s) == []
    blocked = step(run, "unsent_export")
    assert blocked["exportPosts"] == 0, "내보내기 요청이 서버로 가지 않았습니다"
    found = errors(blocked)
    assert [n["source"] for n in found] == ["export-unsent"]
    assert found[0]["text"] == "오류 " + EXPORT_UNSENT + " 분석을 누른 뒤 다시 내보내 주십시오."
    assert "내보냈습니다." not in blocked["toast"]
    assert blocked["exportName"] == before["exportName"], "'마지막 내보내기' 줄은 그대로입니다"
    assert blocked["tableDimmed"] is True and blocked["primary"] == ["analyze-button"]
    audit = blocked["audit"]
    assert audit["filledButtons"] == ["analyze-button"]


def test_수동_값만_고른_채_다른_설정을_바꾸면_보이는_값으로_함께_다시_분석한다(run, engine):
    """R1-01: 그 상태에서 '붙은 물체 분리'를 켜면 바꾼 설정을 삼키지 않습니다. 칸에 보이는 수동 값과 함께 서버로 가고,
    표는 그 설정으로 엔진이 다시 잰 값이 됩니다. 내보내지 못했다는 오류 글은 분석을 시작하면 사라집니다."""
    value = float(step(run, "unsent")["manualValue"])
    s = step(run, "unsent_split")
    assert s["settings"]["method"] == "manual" and s["settings"]["value"] == value
    assert s["settings"]["resolved"]["split"] is True
    assert s["threshold"]["method"] == "manual" and s["threshold"]["value"] == value
    assert s["split"] == "true" and s["method"] == "manual" and s["manualValue"] == step(run, "unsent")["manualValue"]
    again = analyze_image(engine["rgb"], auto={"method": "manual", "value": value}, mm_per_px=engine["mm"],
                          recipe="종자", settings={"split": True})
    assert len(again["rows"]) != 36, "이 장면에서 분리를 켜면 물체 수가 실제로 달라집니다"
    assert s["rowCount"] == len(again["rows"]) and value_cells(s) == want_cells(again["rows"], "Feret")
    assert s["tableDimmed"] is False and s["tableCount"] == "물체 %d개" % len(again["rows"])
    assert s["primary"] == ["export-button"] and s["manualPending"] == ""
    assert errors(s) == [] and s["exportPosts"] == 0


def test_숫자를_고치자마자_CtrlS_를_누르면_다시_분석한_뒤_이어서_내보낸다(run, engine):
    """R1-02: 최소 면적을 0.5 로 고치고 바로(값을 보내기까지 기다리는 0.5초 안에) Ctrl+S 를 누릅니다.
    무슨 일을 하는지 바로 알리고, 고친 값으로 다시 분석한 뒤 이어서 내보냅니다. 내보낸 표는 고친 값으로 잰 것입니다."""
    s = step(run, "export_typed")
    # 누른 뒤 처음 나온 알림 글(누른 직후 한 번 읽은 값이 아니라 바뀔 때마다 적은 기록에서 봅니다. 2026-12-10)
    pressed, after = texts_after(s, "Control+s")
    assert pressed["analyzing"] != "true" and "analyze-request" not in pressed["busy"], \
        "누른 때는 고친 값을 아직 보내지 않았습니다(값을 보내기까지 기다리는 0.5초 안): %s" % pressed
    toast, live = first_change(pressed, after, "toast"), first_change(pressed, after, "live")
    first = {"toast": toast["toast"], "live": live["live"], "busy": live["busy"], "exportAfter": live["exportAfter"]}
    assert first["toast"] == EXPORT_AFTER_ANALYSIS and first["live"] == EXPORT_AFTER_ANALYSIS
    assert toast["n"] == live["n"], "잠깐 알림과 화면 낭독기에 함께 알립니다"
    # [재수정 5차] 이어 내보내기를 기다리는 동안에도 '내보내는 중'이 보입니다(PLAN 24.8 의 47. 예전 단언은 'export' 없음)
    # [재수정 6차] 누를 때 고친 값이 줄에 서 있으므로 예약의 cap 이 그 뒤에 섭니다(exportAfter. PLAN 24.8 의 53)
    # [재수정 7차, 2026-12-18] 예약은 누를 때 서버로 가고 cap 이 없습니다(PLAN 24.8 의 64). 속 상태 exportAfter 는 늘 False 라 보지 않고
    # (재수정 6차에는 True), '내보내는 중'이 누른 때부터 보이는지를 봅니다. 먼저 다시 분석하는지는 아래 단언(내보내기는 한 번, 내보낸 표와
    # 분석 조건이 고친 값의 것)이 그대로 봅니다
    assert "export" in first["busy"], "누른 때부터 '내보내는 중'이 보입니다(먼저 다시 분석한 뒤 내보냄)"
    # 그 알림이 내보내기의 글보다 먼저입니다(검증 R-03): 누른 뒤의 첫 글이 그 알림이고(위 first_change), '내보냈습니다'는 그 뒤의 항목입니다.
    # 재수정 6차까지는 '내보내기를 시작한 첫 글 항목'(busy 에 export 가 있고 exportAfter 가 아님)과 견주었는데, 이제 busy 의 export 는
    # 누른 때부터라 그 항목이 알림 자신입니다. 그래서 '내보냈습니다' 항목과 견줍니다(같은 뜻: 알림이 내보내기의 어떤 글보다도 먼저)
    exporting = first_with_live(after, s["toast"])[0]
    assert exporting["n"] > live["n"], "내보내기의 글보다 먼저 알립니다: %s" % exporting
    assert s["given"] == {"min_area_mm2": 0.5} and s["minAreaValue"] == "0.5"
    again = analyze_image(engine["rgb"], auto=True, mm_per_px=engine["mm"], recipe="종자",
                          settings={"min_area_mm2": 0.5})
    n = len(again["rows"])
    assert s["rows"] == n == s["rowCount"]
    assert s["exportPosts"] == 1, "내보내기는 한 번만 나갑니다"
    assert s["toast"] == "사진 1장, 물체 %d개를 내보냈습니다." % n
    done, _ = first_with_live(after, s["toast"])
    assert done["toast"] == s["toast"] and done["n"] >= exporting["n"], "다 내보낸 뒤에 '내보냈습니다'를 알립니다"
    assert s["exportCount"] == "사진 1장 · 물체 %d개 · 파일 5개" % n and errors(s) == []
    folder = s["exportPath"]
    assert os.path.dirname(folder) == run["results_detail"]
    with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
        image = json.load(f)["images"][0]
    assert image["settings"]["min_area_mm2"] == 0.5 and image["n_rows"] == n
    with open(os.path.join(folder, "개체별_결과.csv"), encoding="utf-8-sig", newline="") as f:
        table = list(csv.reader(f))
    assert [int(line[1]) for line in table[1:]] == [row["Label"] for row in again["rows"]]
    assert [float(line[2]) for line in table[1:]] == [row["Area"] for row in again["rows"]], "고친 값으로 잰 면적"
    # 막혔던 내보내기(보내지 않은 설정)는 결과 폴더를 만들지 않았습니다: 이 폴더와 그 뒤의 Ctrl+S 내보내기, 둘뿐입니다
    assert sorted(os.listdir(run["results_detail"])) == sorted(
        [os.path.basename(folder), os.path.basename(step(run, "export_then_delete")["exportPath"])])


def test_최소_면적으로_지운_조각_수를_설정_칸에_보인다(run, engine):
    """U-08: 엔진이 센 값(counts['specks_removed'])을 그대로 보입니다."""
    removed = engine["otsu"]["counts"]["specks_removed"]
    assert removed > 0, "이 장면에는 작은 조각이 있습니다"
    for name in ("d_analyzed", "settings_reset"):
        assert step(run, name)["minAreaRemoved"] == "최소 면적보다 작아 지운 조각 %d개" % removed, name


def test_내보내기를_누른_뒤의_Delete_는_잠금_없이_받고_CtrlS_로_누른_때의_표를_내보낸다(run):
    """U-12·재수정 6차 R5-01·R4-03(재수정 5차의 잠금을 없앰, PLAN 24.8 의 51): 5번을 고르고 Ctrl+S 로 내보낸 뒤, 내보내기 예약
    요청이 서버에 닿기 전에(그 요청을 1.5초 늦춤) Delete 를 누릅니다. 설정 칸과 편집 단추는 잠기지 않고 '내보낼 내용을 정하는 중'
    글도 없으며, Delete 는 평소대로 받아 끝에 5번이 빠집니다. 서버가 창마다 cseq 차례로 받으므로 늦춘 예약이 먼저 처리되어 내보낸
    표에는 5번이 그대로 있습니다(누른 때의 표). 예전(P-03)의 '내보내는 중에는 바꿀 수 없습니다' 도 쓰지 않습니다."""
    s = step(run, "export_then_delete")
    pressed, after = texts_after(s, "Delete")
    assert "export" in pressed["busy"], "내보내는 동안 Delete 를 눌렀습니다: %s" % pressed
    during = s["during"]
    assert "export" in during["busy"], during
    for name in ("split-toggle", "min-area-input", "dpi-input", "settings-reset-button", "exclude-button"):
        assert name not in during["disabled"], "내보내기를 누른 뒤에도 잠그지 않습니다: %s" % name
    shown = [t for e in after for t in (e["toast"], e["live"])]
    assert EXPORT_LOCKED not in shown and EXPORT_PREPARING not in shown, after
    assert EXPORT_BUSY not in shown and EXPORT_DEFER not in shown, after
    assert any(e["toast"] == "사진 1장, 물체 36개를 내보냈습니다." for e in after), after
    assert s["exportCount"] == "사진 1장 · 물체 36개 · 파일 5개"
    assert s["excludedAfter"] == [5] and s["excludedRows"] == [5], "받은 Delete 는 끝에 5번을 뺍니다"
    for name in ("analyze-button", "export-button", "split-toggle", "min-area-input", "dpi-input", "settings-reset-button"):
        assert name not in s["disabled"], "내보낸 뒤에도 쓸 수 있습니다: %s" % name
    assert s["focus"] == "object-table", "표에서 Ctrl+S 를 눌렀으면 초점은 표에 남습니다"
    assert os.path.dirname(s["exportPath"]) == run["results_detail"]
    with open(os.path.join(s["exportPath"], "개체별_결과.csv"), encoding="utf-8-sig", newline="") as f:
        table = list(csv.reader(f))
    assert [int(line[1]) for line in table[1:]] == list(range(1, 37)), "내보낸 표는 누른 때의 것(5번이 있음)"


def test_낮은_창에서_표가_사진을_밀어내지_않고_좁은_창에서_도구_막대가_넘치지_않는다(run):
    """D-08: 창 높이 600 px 에서 표는 창의 35 %(210 px)이고 사진이 표보다 높습니다.
    U-13: 창 폭 600 px 에서 도구 막대와 쪽이 가로로 넘치지 않습니다."""
    small = step(run, "small_window")
    low = small["low"]
    assert low["window"] == [1280, 600]
    assert low["table"] == round(600 * 0.35) == 210
    assert low["photo"][1] > low["table"], low
    slim = small["slim"]
    assert slim["window"] == [600, 800]
    assert slim["toolbar"][0] <= slim["toolbar"][1], "도구 막대의 내용 폭이 막대 폭을 넘지 않습니다"
    assert slim["page"][0] <= slim["page"][1]
    assert slim["table"] == 280, "창이 높으면 표는 280 px 그대로입니다"


def test_연_뒤에_원본이_바뀌면_다시_읽기_버튼으로_새로_읽는다(run):
    """U-02: 사본을 다른 합성 사진으로 덮어쓴 뒤 설정을 바꿉니다. 서버의 글과 [다시 읽기]가 보이고,
    누르면 새 파일을 읽어 '분석 전'이 됩니다(프로그램을 다시 열지 않아도 됩니다)."""
    changed = step(run, "changed")
    found = [n for n in errors(changed) if n["source"] == "analyze"]
    assert len(found) == 1
    assert "'현미 바뀜.png'가 연 뒤에 바뀌었습니다." in found[0]["text"]
    assert "다시 읽기" in changed["actions"]
    assert found[0]["text"].count("현미 바뀜.png") == 1, "사진이 하나면 버튼 옆에 이름을 한 번 더 적지 않습니다"
    assert changed["status"] == "analyzed" and changed["rowCount"] == 36, "앞 결과는 그대로 보입니다"
    s = step(run, "reread")
    assert errors(s) == [] and s["status"] == "ready" and s["app"]["rows"] == 0 and s["app"]["analyzed"] is False
    note = "'현미 바뀜.png'가 연 뒤에 바뀌어 새로 읽었습니다. 다시 분석해 주십시오."
    assert s["toast"] == note and [n["text"] for n in s["notices"]] == ["알림 " + note]
    assert s["chip"] == "주의 축척 없음 · px 단위", "새 파일(축척 없는 합성 사진)의 축척을 다시 읽었습니다"
    assert s["tableMessage"] == "분석을 눌러 주십시오." and s["primary"] == ["analyze-button"]
    assert s["focus"] == "analyze-button", "누른 버튼이 사라져도 초점은 다음 할 일로 갑니다(U-05)"


def test_받지_못한_타일은_세_번까지만_다시_받고_서버의_글과_다시_읽기를_보인다(run):
    """P-04·P-06: 다른 창이 다른 사진을 열면 이 창의 타일 요청은 409 입니다. 타일마다 세 번 받아 보고 멈춥니다
    (2.6초를 더 기다려도 늘지 않음). 화면은 서버의 글을 그대로 보이고, [다시 읽기]를 누르면 사진이 다시 그려집니다."""
    s = step(run, "tiles_failed")
    assert s["tries"] and set(s["tries"]) == {3}, s["tries"]
    assert s["failedTiles"] == len(s["tries"]) == s["triedTiles"]
    found = [n for n in errors(s) if n["source"] == "tiles"]
    assert len(found) == 1
    assert "이 사진은 아직 화면에 준비되지 않았습니다." in found[0]["text"]
    assert "목록에서 사진을 다시 눌러 주십시오." in found[0]["text"]
    assert "다시 읽기" in s["actions"]
    after = step(run, "tiles_reread")
    assert errors(after) == [] and after["status"] == "ready"
    extent = after["extent"]
    assert abs(extent["drawn"][0] - extent["expect"][0]) <= 1 and abs(extent["drawn"][1] - extent["expect"][1]) <= 1
    assert after["focus"] == "photo-view", "누른 버튼이 사라져도 초점이 문서 맨 앞으로 떨어지지 않습니다(U-05)"


# ---------------------------------------------------------------------------
# 넷째 흐름: 사진 두 장. 빠진 사진이 있는 내보내기, 두 장이 함께 바뀐 내보내기, 다시 읽은 뒤의 알림
# ---------------------------------------------------------------------------

def _file_status(snap):
    return [(f["name"], f["status"], f["current"]) for f in snap["files"]]


def test_빠진_사진이_있는_내보내기는_알림과_마지막_내보내기_줄에_빠진_장수를_적는다(run, engine):
    """U-03·R1-07: 둘째 사진의 축척을 300 dpi 로 바꿔 같은 폴더에 적용하면 첫째 사진은 '다시 분석 필요'가 됩니다.
    그대로 내보내면 둘째 사진만 나가고, 알림과 '마지막 내보내기' 줄이 한 장이 빠졌다고 알립니다."""
    stale = step(run, "left_stale")
    assert _file_status(stale) == [("가.png", "stale", False), ("나.png", "analyzed", True)]
    assert stale["toast"] == "같은 폴더의 사진 1장에 적용했습니다. 다시 분석해야 하는 사진은 1장입니다."
    assert stale["chip"] == "축척 300 dpi · 0.08467 mm/px"
    n = len(engine["dpi300"]["rows"])
    assert stale["rowCount"] == n
    s = step(run, "left_out")
    assert s["toast"] == "사진 1장, 물체 %d개를 내보냈습니다. 1장은 빠졌습니다." % n
    assert s["exportCount"] == "사진 1장 · 물체 %d개 · 파일 5개 · 빠진 사진 1장" % n
    notes = [item for item in s["notices"] if item["source"] == "export"]
    assert len(notes) == 1 and notes[0]["error"] is False
    assert notes[0]["text"].startswith("알림 내보내지 않은 사진 1개 가.png: ") and errors(s) == []
    folder = s["exportPath"]
    assert os.path.dirname(folder) == run["results_batch"]
    with open(os.path.join(folder, "개체별_결과.csv"), encoding="utf-8-sig", newline="") as f:
        table = list(csv.reader(f))
    assert set(line[0] for line in table[1:]) == {"나.png"} and len(table) - 1 == n
    assert [float(line[2]) for line in table[1:]] == [row["Area"] for row in engine["dpi300"]["rows"]]


def test_빠진_사진_장수는_새로_내보내기_전까지_마지막_내보내기_줄에_남는다(run):
    """R1-03: 새로 내보내지 않고 지금 사진만 다시 분석해도, 화면을 새로 열어도(서버가 기억한 값) '빠진 사진 1장'이 남습니다."""
    s = step(run, "left_out")
    assert s["exportCount"].endswith(" · 빠진 사진 1장")
    for name in ("left_out_kept", "left_out_reload"):
        later = step(run, name)
        assert later["exportName"] == s["exportName"], name
        assert later["exportPath"] == s["exportPath"], name
        assert later["exportCount"] == s["exportCount"], "%s: 새로 내보내지 않았으므로 그대로여야 합니다" % name
    assert os.listdir(run["results_batch"]) == [s["exportName"]], "그 사이에 새로 내보내지 않았습니다"
    assert step(run, "left_out_reload")["status"] == "analyzed"


def test_연_뒤에_바뀐_사진이_여럿이면_한_번에_알리고_사진마다_다시_읽기를_보인다(run):
    """R1-06: 두 사본을 모두 다른 합성 사진으로 덮어쓴 뒤 내보냅니다. 오류 글 하나에 두 장의 [다시 읽기]가 함께 보입니다.
    한 장을 다시 읽어도 나머지 사진의 버튼은 남습니다. 막힌 내보내기는 결과 폴더를 만들지 않습니다."""
    s = step(run, "two_changed")
    found = errors(s)
    assert [n["source"] for n in found] == ["export"]
    assert found[0]["text"].startswith("오류 연 뒤에 바뀐 사진이 있습니다. 사진을 다시 열어 분석해 주십시오.")
    assert found[0]["buttons"] == ["가.png 다시 읽기", "나.png 다시 읽기"]
    for name in BATCH_NAMES:
        assert found[0]["text"].count(name) == 1, "사진 이름은 [다시 읽기] 옆에 한 번만 적습니다: %s" % name
    assert _file_status(s) == [("가.png", "analyzed", True), ("나.png", "analyzed", False)]
    assert "내보냈습니다." not in s["toast"]
    assert s["exportName"] == step(run, "left_out")["exportName"], "막힌 내보내기는 '마지막 내보내기' 줄을 바꾸지 않습니다"
    assert os.listdir(run["results_batch"]) == [s["exportName"]], "막힌 내보내기는 결과 폴더를 만들지 않습니다"
    after = step(run, "two_changed_reread")
    assert _file_status(after) == [("가.png", "ready", True), ("나.png", "analyzed", False)]
    left = errors(after)
    assert [n["source"] for n in left] == ["export"], "나머지 사진의 오류 글은 남습니다"
    assert left[0]["buttons"] == ["나.png 다시 읽기"]
    assert "나.png" in left[0]["text"] and "가.png" not in left[0]["text"]
    notes = [item["text"] for item in after["notices"] if item["source"] == "load"]
    assert notes == ["알림 " + REREAD_NOTE % "가.png"]
    assert after["focus"] == "analyze-button", "누른 버튼이 사라져도 초점은 다음 할 일로 갑니다(U-05)"


def test_다시_읽은_사진을_분석하면_다시_분석하라는_알림이_사라진다(run):
    """R1-04: '…새로 읽었습니다. 다시 분석해 주십시오.'는 그 사진의 분석이 끝나면 지웁니다(이미 한 일을 또 하라고 하지 않습니다).
    다른 사진의 오류 글은 그대로 남습니다."""
    s = step(run, "reread_analyzed")
    assert _file_status(s) == [("가.png", "analyzed", True), ("나.png", "analyzed", False)]
    assert [item for item in s["notices"] if item["source"] == "load"] == []
    assert all("다시 분석해 주십시오" not in item["text"] for item in s["notices"])
    left = errors(s)
    assert [n["source"] for n in left] == ["export"] and left[0]["buttons"] == ["나.png 다시 읽기"]


def test_이미_열린_바뀐_사진의_경로를_다시_붙이면_그_사진으로_옮겨_새로_읽는다(run):
    """R1-04: 열려 있고 그 뒤에 바뀐 사진의 경로를 다시 붙여 넣으면 그 사진으로 옮겨 가 새로 읽습니다. 새로 읽었다는 알림만
    보이고 '이미 열린 사진입니다'는 함께 보이지 않습니다. 새로 읽었으므로 그 사진의 [다시 읽기] 오류 글도 사라집니다."""
    s = step(run, "repaste_changed")
    assert _file_status(s) == [("가.png", "analyzed", False), ("나.png", "ready", True)]
    assert [item["text"] for item in s["notices"] if item["source"] == "load"] == ["알림 " + REREAD_NOTE % "나.png"]
    assert [item for item in s["notices"] if item["source"] == "open"] == []
    assert all("이미 열린 사진입니다" not in item["text"] for item in s["notices"])
    assert errors(s) == []
    assert s["tableMessage"] == "분석을 눌러 주십시오." and s["primary"] == ["analyze-button"]


# ---------------------------------------------------------------------------
# 다섯째 흐름: 마무리 수정(검증 R2-01·R2-02·R2-03, D-03·D-10, U-09)
# ---------------------------------------------------------------------------

def _names(snap):
    return [(f["name"], f["current"]) for f in snap["files"]]


def test_물체가_0개이고_지운_조각이_있으면_까닭과_할_일을_알린다(run):
    """D-10: 잡티만 있는 합성 사진(5 × 5 px 조각 셋, 600 dpi)은 조각이 모두 최소 면적보다 작아 지워집니다.
    지운 조각 수는 엔진으로 다시 센 값입니다. 결과 요약에는 항목을 더하지 않습니다."""
    path = run["scenes"]["specks"]
    again = analyze_image(read_image(path), auto=True, mm_per_px=mm_per_px_from_dpi(read_resolution(path)["dpi"]),
                          recipe="종자")
    n = again["counts"]["specks_removed"]
    assert len(again["rows"]) == 0 and n == 3, "이 장면은 물체 0개, 지운 조각 3개입니다"
    s = step(run, "specks_only")
    assert s["serverRows"] == 0 and s["rowCount"] == 0 and s["status"] == "analyzed"
    assert s["counts"]["specks_removed"] == n and s["autoExcluded"] == 0, "물체가 0개여도 서버는 지운 조각 수를 줍니다"
    assert s["tableMessage"] == NO_OBJECTS_SPECKS % n
    assert s["liveStatus"] == NO_OBJECTS_SPECKS % n, "화면 낭독기에도 같은 글을 알립니다"
    assert s["minAreaRemoved"] == "최소 면적보다 작아 지운 조각 %d개" % n
    assert s["summary"].startswith("개수 0 ") and "조각" not in s["summary"] and "최소 면적" not in s["summary"]
    assert s["notices"] == [] and s["noticeCounter"] == "", "주의·알림 칸에 넣지 않습니다(표 자리의 글 하나)"
    manual = step(run, "specks_manual")
    assert manual["settings"]["method"] == "manual" and manual["rowCount"] == 0
    assert manual["tableMessage"] == NO_OBJECTS_SPECKS_MANUAL % n == manual["liveStatus"]


def test_지운_조각이_없는_0개는_앞의_글_그대로다(run):
    """D-10: 서버가 준 결과에서 지운 조각 수만 0 으로 바꿔 화면에 주었습니다. 기본 글과 수동 값 글이 그대로 나옵니다."""
    default = step(run, "none_default")
    assert default["method"] == "otsu" and default["rowCount"] == 0
    assert default["tableMessage"] == NO_OBJECTS == default["liveStatus"]
    assert default["minAreaRemoved"] == ""
    manual = step(run, "none_manual")
    assert manual["method"] == "manual" and manual["rowCount"] == 0
    assert manual["tableMessage"] == NO_OBJECTS_MANUAL == manual["liveStatus"]


def test_프로그램이_뺀_물체가_있는_0개도_앞의_글_그대로다(run):
    """D-10: 지운 조각이 3개 있어도 프로그램이 뺀 물체(테두리에 닿음 등)가 있으면 0개인 까닭이 최소 면적만은 아닙니다.
    서버가 준 결과에서 '프로그램이 뺀 물체' 수만 2 로 바꿔 화면에 주었습니다. 최소 면적을 낮추라고 하지 않습니다."""
    s = step(run, "specks_with_excluded")
    assert s["method"] == "otsu" and s["rowCount"] == 0
    assert s["counts"]["specks_removed"] == 3, "지운 조각 수는 서버가 준 그대로입니다"
    assert "프로그램이 뺀 물체 2" in s["summary"], "화면이 바꿔 준 결과를 받았습니다"
    assert s["tableMessage"] == NO_OBJECTS == s["liveStatus"]
    assert s["minAreaRemoved"] == "최소 면적보다 작아 지운 조각 3개", "칸 아래의 글은 그대로 지운 조각 수를 알립니다"


def test_분석이_도는_동안_CtrlS_를_누르면_끝난_뒤_누른_만큼_내보낸다(run, engine):
    """R2-01: 처음 하는 분석이 도는 동안 Ctrl+S 를 두 번 눌렀습니다. 버리지 않고 일어날 일을 한 문장으로 알리고,
    분석이 끝나면 이어서 내보냅니다. 처음 분석이므로 '고친 값으로'라고 하지 않습니다.
    [재수정 6차] 두 번 누르면 두 번 내보냅니다(PLAN 24.8 의 52. 재수정 5차까지는 '두 번 눌러도 한 번'). 결과 폴더가 둘이고
    둘 다 그 분석의 결과입니다."""
    s = step(run, "export_running")
    # 누른 뒤 처음 나온 알림 글(바뀔 때마다 적은 기록에서 봅니다. 그 사이에 분석 진행 글로 바뀔 수 있음. 2026-12-10)
    pressed, after = texts_after(s, "Control+s")
    assert pressed["analyzing"] == "true", "분석이 도는 동안 누른 것입니다"
    during = first_change(pressed, after, "toast")
    assert first_change(pressed, after, "live")["n"] == during["n"], "잠깐 알림과 화면 낭독기에 함께 알립니다"
    assert during["analyzing"] == "true" and during["exportDisabled"] is True, "분석이 도는 동안 누른 것입니다"
    assert during["toast"] == EXPORT_AFTER_RUNNING == during["live"]
    assert "고친 값" not in during["toast"]
    # [재수정 5차] 이어 내보내기를 기다리는 동안에도 '내보내는 중'이 보입니다(PLAN 24.8 의 47. 예전 단언은 'export' 없음)
    # [재수정 6차] 예약은 누를 때 서버로 갑니다(24.8 의 51·53). 예약의 cap 이 화면 줄에 서는지(exportAfter)는 누를 때 분석 요청의
    # 답을 이미 받았는지에 따라 갈리는 속 상태라 보지 않습니다(서버가 그 분석에 핀하든 cap 으로 정하든 끝이 같음. 이 흐름에서도
    # 돌릴 때마다 True·False 가 갈렸음)
    assert "export" in during["busy"], "누른 때부터 그 분석이 끝나 내보낼 때까지 '내보내는 중'이 보입니다"
    # 그 알림이 내보내기의 글보다 먼저입니다(검증 R-03). [재수정 7차, 2026-12-18] 누른 뒤의 첫 글이 그 알림이고(위 first_change),
    # '내보냈습니다'는 그 뒤의 항목입니다. 재수정 6차까지의 '내보내기를 시작한 첫 글 항목'(busy 에 export 가 있고 exportAfter 가 아님)은
    # 이제 알림 자신입니다(busy 의 export 는 누른 때부터이고 cap 이 없음: PLAN 24.8 의 64). 그래서 '내보냈습니다' 항목과 견줍니다
    exporting = first_with_live(after, s["toast"])[0]
    assert exporting["n"] > during["n"], "내보내기의 글보다 먼저 알립니다: %s" % exporting
    n = len(engine["otsu"]["rows"])
    assert s["exportPosts"] == 2, "[재수정 6차] 두 번 누르면 두 번 내보냅니다(PLAN 24.8 의 52)"
    assert s["toast"] == "사진 1장, 물체 %d개를 내보냈습니다." % n and s["rowCount"] == n
    assert errors(s) == [] and s["app"]["exportAfter"] is False
    folders = s["exportFolders"]
    assert len(folders) == 2 and s["exportPath"] in folders, "결과 폴더가 둘이고 화면은 그 가운데 하나를 보입니다"
    for folder in folders:
        assert os.path.dirname(folder) == run["results_finish"] and os.path.isdir(folder)
        with open(os.path.join(folder, "개체별_결과.csv"), encoding="utf-8-sig", newline="") as f:
            table = list(csv.reader(f))
        assert len(table) - 1 == n and set(line[0] for line in table[1:]) == {"현미 600dpi.png"}


def test_보내지_않은_설정이_있는_사진은_목록에서도_다시_분석_필요로_보인다(run):
    """R2-02: [수동 값]만 고르고 아직 분석하지 않았습니다. 서버 상태는 '분석함' 그대로이고 목록의 표시만 바뀝니다."""
    before = step(run, "export_running")["files"][0]
    assert (before["status"], before["shown"]) == ("analyzed", "analyzed") and "icon-check" in before["mark"]
    s = step(run, "unsent_list")
    item = s["files"][0]
    assert item["status"] == "analyzed", "서버 상태는 바꾸지 않습니다"
    assert item["shown"] == "stale" and "icon-refresh" in item["mark"] and "icon-check" not in item["mark"]
    assert item["title"] == "현미 600dpi.png · 지금 보는 사진 · 다시 분석 필요"
    assert item["words"] == "지금 보는 사진, 다시 분석 필요", "화면 낭독기가 읽는 글"
    assert s["tableCount"].startswith("다시 분석 필요 · ") and s["tableDimmed"] is True, "표의 글과 같은 말입니다"
    sent = step(run, "unsent_sent")["files"][0]
    assert (sent["status"], sent["shown"]) == ("analyzed", "analyzed") and "icon-check" in sent["mark"]
    assert sent["title"] == "현미 600dpi.png · 지금 보는 사진 · 분석함"


def test_이어_내보내기가_실패하면_잠깐_알림을_바로_거둔다(run):
    """R2-03: 최소 면적을 -1 로 고치고 바로 Ctrl+S 를 눌렀습니다. 다시 분석이 400 으로 실패하면 '…끝나면 이어서
    내보냅니다.'라던 잠깐 알림은 스스로 사라지는 3초를 기다리지 않고 바로 보이지 않습니다."""
    s = step(run, "chain_failed")
    # 알림 글은 바뀔 때마다 적은 기록에서 봅니다(2026-12-10). 실패를 알린 항목에서 잠깐 알림이 없고, 바로 앞 항목까지는
    # 그 알림이 보였으면 실패를 알린 그 일에서 거둔 것입니다(3초 타이머는 따로 일어나 따로 적힙니다). 걸린 시간은
    # 부하에 흔들리지 않게 화면 시계로 잽니다.
    pressed, after = texts_after(s, "Control+s")
    shown = first_change(pressed, after, "toast")
    assert shown["toast"] == EXPORT_AFTER_ANALYSIS == shown["live"], "먼저 다시 분석한다고 알렸습니다"
    failed, previous = first_with_live(after, EXPORT_CHAIN_FAILED)
    first = dict(failed, ms=failed["t"] - shown["t"])
    assert first["ms"] < TOAST_SECONDS_MS, "잠깐 알림이 스스로 사라지기(3초) 전에 본 값이어야 합니다: %s" % first["ms"]
    assert previous is not None and previous["toast"] == EXPORT_AFTER_ANALYSIS, \
        "실패를 알리기 바로 앞까지 알림이 보였습니다(스스로 사라진 것이 아님): %s" % previous
    assert first["toast"] == "", "잠깐 알림이 보이지 않습니다"
    assert first["live"] == EXPORT_CHAIN_FAILED and first["exportAfter"] is False
    assert [n["source"] for n in errors(s)] == ["analyze", "export-chain"]
    assert errors(s)[1]["text"] == "오류 " + EXPORT_CHAIN_FAILED
    # [재수정 6차] 내보내기 예약은 누를 때 서버로 갑니다(PLAN 24.8 의 51). 예전에는 화면이 분석 거절을 보고 요청을 보내지
    # 않았습니다. 내보내지 않았다는 것은 새 결과 폴더가 없는 것으로 봅니다.
    running = step(run, "export_running")
    assert s["exportPosts"] == running["exportPosts"] + 1, "누를 때 예약 하나가 나갑니다"
    assert s["exportFolders"] == running["exportFolders"], "내보내지 않았습니다(결과 폴더가 늘지 않음)"
    assert s["noticeCounter"] == "오류 2" and s["toast"] == ""


def test_도구_막대는_주의와_오류_수를_글자로만_알린다(run):
    """D-03: '주의·알림' 칸에 보이는 항목 수입니다. 오류는 '오류 N'으로 따로 세어 앞에 함께 적습니다(두 수의 합이 항목 수).
    상자·칩·배지가 없는지(바탕·테두리·그림자 없음)는 아래 AUDITED 의 valueBoxes 가 봅니다."""
    one = step(run, "counter_caution")
    assert one["noticeCounter"] == "주의 1" and one["noticeTotal"] == "1" and len(one["notices"]) == 1
    assert one["notices"][0]["code"] == "split_suspect" and errors(one) == []
    assert one["chip"] == "축척 600 dpi · 0.04233 mm/px", "축척 글은 그대로입니다"
    both = step(run, "counter_both")
    assert both["noticeCounter"] == "오류 1 · 주의 1" and both["noticeTotal"] == "2" and len(both["notices"]) == 2
    assert [n["source"] for n in errors(both)] == ["export-unsent"]
    jump = step(run, "counter_jump")
    assert jump["style"] == {"tag": "BUTTON", "errorIsDanger": True, "cautionIsText": True, "labelWeight": "600",
                             "toolbarIsWhite": True}, "'오류'는 흰 바탕 위 빨강 글자, '주의'는 본문 글자색 600"
    assert jump["ring"] == {"id": "notice-counter", "style": "solid", "width": "2px", "offset": "2px",
                            "isAccent": True}, "키보드(Tab)로 닿습니다"
    assert jump["place"] == {"focus": "notice-section", "inView": True, "expanded": "false"}, \
        "Enter 를 누르면 '주의·알림' 칸이 보이고 초점이 그 칸으로 갑니다"
    gone = step(run, "counter_gone")
    assert gone["notices"] == [] and gone["noticeCounter"] == "" and gone["noticeTotal"] == "0", "0 이면 숨깁니다"
    assert gone["toggleRaw"] == "설정"


def test_축척_없음_주의는_주의_수에_겹쳐_세지_않는다(run):
    """D-03: '주의 축척 없음 · px 단위'는 축척 글과 축척 칸에 있습니다. '주의·알림' 칸의 항목이 아니므로 세지 않습니다."""
    s = step(run, "restored_undo")
    assert s["chip"] == "주의 축척 없음 · px 단위"
    assert s["notices"] == [] and s["noticeCounter"] == "" and s["noticeTotal"] == "0"
    blocked = step(run, "remove_blocked")
    assert blocked["chip"] == "주의 축척 없음 · px 단위" and blocked["noticeCounter"] == "오류 1"


def test_좁은_창에서는_설정_버튼이_주의_수를_알린다(run):
    """D-03: 1100 px 보다 좁으면 '주의 N'은 숨고 [설정] 버튼에 붙습니다(같은 글을 두 번 적지 않음). 그 버튼에는
    한 가지만 붙입니다: 오류가 있으면 '설정 · 오류 N', 없으면 '설정 · 주의 N'. 누르면 그 칸에서 열립니다."""
    narrow = step(run, "counter_narrow")
    assert narrow["audit"]["viewport"][0] == 1099
    assert narrow["noticeCounter"] == "" and narrow["settingsToggle"] == "설정 · 오류 1"
    assert narrow["noticeTotal"] == "2"
    caution = step(run, "counter_narrow_caution")
    assert caution["opened"] == {"focus": "notice-section", "inView": True, "expanded": "true"}
    assert caution["settingsToggle"] == "설정 · 주의 1" and caution["noticeTotal"] == "1" and errors(caution) == []
    widths = step(run, "counter_widths")
    # 아주 좁은 창(420·400·380 px)은 검증 V2-05 로 더했습니다. 380 px 보다 좁은 창은 지키지 않습니다(계획 22장).
    for width in ("760", "600", "420", "400", "380"):
        got = widths[width]
        assert got["toggle"] == "설정 · 주의 1" and got["toggleFits"] is True, width
        assert got["toolbar"][0] <= got["toolbar"][1], "%s px: 도구 막대의 내용 폭이 막대 폭을 넘지 않습니다" % width
        assert got["page"][0] <= got["page"][1], width
        # 재확인 RC2-01: 좁은 창에서 축척 글 칸은 넘친 글을 자르고(overflow hidden), 보이는 '축척' 글의 오른쪽 끝이
        # 되돌리기 버튼의 왼쪽 끝을 넘지 않습니다(버튼 밑으로 들어가 반쯤 가려지지 않음).
        assert got["labelRight"] <= got["undoLeft"], "%s px: 축척 글이 되돌리기 버튼에 겹칩니다 %r" % (width, got)
        if int(width) < 480:
            assert got["chipOverflow"] == "hidden", width


def test_목록에서_빼기_버튼은_키보드로_닿고_이름이_있다(run):
    """U-09: 파일 목록에서 Home 으로 첫 사진(잡티 사진)을 가리키고 Tab 을 한 번 누르면 그 사진의 X 버튼입니다.
    Enter 로 누릅니다. 보고 있던 사진(현미)은 그대로 남습니다."""
    s = step(run, "removed_other")
    button = s["button"]
    assert (button["tag"], button["cls"], button["type"]) == ("BUTTON", "file-remove", "button")
    assert button["name"] == "잡티 셋 600dpi.png 목록에서 빼기" and button["title"] == "목록에서 빼기"
    assert "icons/close.svg" in button["icon"]
    assert button["opacity"] == "1", "초점이 가면 보입니다"
    assert button["ring"]["style"] == "solid" and button["ring"]["width"] == "2px" and button["ring"]["isAccent"] is True
    assert button["buttons"] == 2 and button["tabStops"] == 1, "Tab 자리는 사진 수와 상관없이 하나입니다"
    assert s["toast"] == REMOVED == s["liveStatus"]
    assert _names(s) == [("현미 600dpi.png", True)] and s["view"] == "photo" and s["status"] == "ready"
    assert s["focus"] == "file-list", "누른 버튼이 사라져도 초점이 사라지지 않습니다"
    assert errors(s) == []


def test_막힌_내보내기는_사진을_목록에서_빼면_풀린다(run, engine):
    """U-09: mm 사진과 px 사진이 섞여 막힌 내보내기의 오류 글은 목록에서 빼는 길도 알려 줍니다. 그 사진을 빼면
    오류 글이 사라지고 다음 사진으로 옮겨 가며, 남은 사진만 내보냅니다."""
    blocked = step(run, "remove_blocked")
    found = [n for n in errors(blocked) if n["source"] == "export"]
    assert len(found) == 1 and len(errors(blocked)) == 1
    assert found[0]["text"] == "오류 '현미 축척없음.png'에 축척이 없어 mm 표에 넣을 수 없습니다. " + MIXED_ADVICE
    assert blocked["excludedRows"] == [5]
    assert _names(blocked) == [("현미 600dpi.png", False), ("세 원 600dpi.png", False), ("현미 축척없음.png", True)]
    s = step(run, "removed")
    assert s["opacity"] == {"away": "0", "over": "1"}, "X 는 마우스를 올렸을 때만 보입니다"
    assert s["toast"] == REMOVED == s["liveStatus"]
    assert _names(s) == [("현미 600dpi.png", False), ("세 원 600dpi.png", True)], "다음 사진으로 옮겨 갑니다"
    assert s["status"] == "analyzed" and errors(s) == [], "그 사진 때문에 막혔다는 오류 글은 지웁니다"
    assert s["focus"] == "file-list"
    path = run["scenes"]["suspect"]
    discs = analyze_image(read_image(path), auto=True, mm_per_px=mm_per_px_from_dpi(read_resolution(path)["dpi"]),
                          recipe="종자")
    n = len(engine["otsu"]["rows"]) + len(discs["rows"])
    done = step(run, "removed_export")
    assert done["exportPosts"] == blocked["exportPosts"] + 1
    assert done["toast"] == "사진 2장, 물체 %d개를 내보냈습니다." % n and errors(done) == []
    folder = done["exportPath"]
    assert os.path.dirname(folder) == run["results_finish"]
    with open(os.path.join(folder, "개체별_결과.csv"), encoding="utf-8-sig", newline="") as f:
        table = list(csv.reader(f))
    assert table[0] == HEADER_MM + SG_HEADER_MM and len(table) - 1 == n      # SG 3단계: 맨 끝에 SG 여섯 열
    assert set(line[0] for line in table[1:]) == {"현미 600dpi.png", "세 원 600dpi.png"}, "뺀 사진은 나가지 않습니다"
    # 막힌 내보내기와 실패한 이어 내보내기는 결과 폴더를 만들지 않았습니다: 분석 중 Ctrl+S 의 폴더(재수정 6차: 두 번 눌러 둘)와
    # 이 폴더뿐입니다
    assert sorted(os.listdir(run["results_finish"])) == sorted(
        [os.path.basename(f) for f in step(run, "export_running")["exportFolders"]] + [os.path.basename(folder)])


def test_뺐던_사진을_다시_열면_분석과_뺀_물체와_되돌리기가_그대로다(run):
    """U-09: 같은 경로를 다시 붙여 넣었습니다. '이미 열린 사진'이 아니라 다시 열리고, 분석하지 않아도 표가 보이며,
    뺐던 5번은 빠진 채이고, Ctrl+Z 로 그 빼기를 되돌릴 수 있습니다."""
    before = step(run, "remove_blocked")
    s = step(run, "restored")
    assert s["backToast"] == RESTORED and s["liveStatus"] == RESTORED
    assert _names(s) == [("현미 600dpi.png", False), ("세 원 600dpi.png", False), ("현미 축척없음.png", True)]
    assert s["files"][2]["id"] == before["files"][2]["id"], "같은 사진으로 돌아옵니다"
    assert s["status"] == "analyzed" and s["rowCount"] == before["rowCount"] == 36 and s["head"] == HEAD_PX
    assert s["excludedRows"] == [5] and s["cells"] == before["cells"]
    assert s["undoDisabled"] is False and s["undoTitle"] == "5번 빼기 되돌리기"
    assert all("이미 열린" not in n["text"] for n in s["notices"]) and errors(s) == []
    undone = step(run, "restored_undo")
    assert undone["excludedRows"] == [] and undone["redoDisabled"] is False


def test_읽지_못한_파일을_목록에서_빼면_그_읽기_오류와_오류_수도_사라진다(run):
    """V2-02: 사진이 아닌 .png 를 열어 읽기 오류를 본 뒤 그 파일의 X 를 눌렀습니다. 읽기에 실패한 사진은 지금 보는
    사진이 아니지만, 그 파일의 오류 글과 도구 막대의 '오류 1'이 함께 사라져야 합니다(없는 사진의 오류가 남지 않음)."""
    failed = step(run, "broken_failed")
    found = errors(failed)
    assert [n["source"] for n in found] == ["load"]
    assert UNREADABLE in found[0]["text"] and "깨짐.png" in found[0]["text"]
    assert failed["noticeCounter"] == "오류 1" and failed["noticeTotal"] == "1"
    assert ("깨짐.png", "failed") in [(f["name"], f["status"]) for f in failed["files"]]
    # V2-04: 읽지 못한 줄에 마우스를 올리면 상태 기호와 [목록에서 빼기] 버튼이 함께 보입니다. 상태 기호는 원 안 느낌표,
    # 버튼은 X 라 둘이 같은 그림으로 겹쳐 보이지 않습니다.
    marks = failed["marks"]
    assert "icon-alert" in marks["markClass"] and "icons/alert.svg" in marks["markMask"], marks
    assert "icons/close.svg" in marks["removeMask"] and marks["removeOpacity"] == "1", marks
    s = step(run, "broken_removed")
    assert s["toast"] == REMOVED_PLAIN == s["liveStatus"], "분석이 없던 파일이라 '분석과 뺀 물체가 돌아온다'고 하지 않습니다"
    assert errors(s) == [] and s["notices"] == [], "뺀 파일의 읽기 오류는 남지 않습니다"
    assert s["noticeCounter"] == "" and s["noticeTotal"] == "0", "도구 막대의 '오류 N'도 사라집니다"
    assert [f["name"] for f in s["files"]] == ["현미 600dpi.png", "세 원 600dpi.png", "현미 축척없음.png"]


def test_분석_작업이_오류로_끝나면_이어_내보내기를_그만두고_까닭을_알린다(run):
    """V2-03: 분석이 도는 동안(작업 상태의 답을 0.7초 늦춤) Ctrl+S 를 눌렀습니다. 그 분석은 받아들여졌지만 원본이 읽은
    뒤에 바뀌어 작업이 오류로 끝납니다. 이어서 내보내지 않고, '…끝나면 이어서 내보냅니다.' 잠깐 알림을 바로 거두고,
    내보내지 않았다는 오류 글을 보입니다(R2-01 의 실패 길. R2-03 은 분석 '요청'이 400 인 길입니다)."""
    s = step(run, "running_failed")
    # 알림 글은 바뀔 때마다 적은 기록에서 봅니다(2026-12-10. test_이어_내보내기가_실패하면_잠깐_알림을_바로_거둔다 와 같은 방법)
    pressed, after = texts_after(s, "Control+s")
    assert pressed["analyzing"] == "true", "분석이 도는 동안 누른 것입니다"
    during = first_change(pressed, after, "toast")
    assert first_change(pressed, after, "live")["n"] == during["n"], "잠깐 알림과 화면 낭독기에 함께 알립니다"
    assert during["analyzing"] == "true" and during["toast"] == EXPORT_AFTER_RUNNING == during["live"]
    # [재수정 6차] 예약은 누를 때 서버로 가고 서버가 그 분석에 핀합니다(24.8 의 53). 예약의 cap 이 화면 줄에 서는지(exportAfter)는
    # 누를 때 분석 요청의 답을 받았는지에 따라 갈리는 속 상태라 보지 않고, '내보내는 중'이 보이는지를 봅니다
    assert "export" in during["busy"], "분석이 끝나면 이어서 내보내려고 걸어 둡니다"
    failed, previous = first_with_live(after, EXPORT_CHAIN_FAILED)
    first = dict(failed, ms=failed["t"] - during["t"])
    assert first["ms"] < TOAST_SECONDS_MS, "잠깐 알림이 스스로 사라지기(3초) 전에 본 값이어야 합니다: %s" % first["ms"]
    assert previous is not None and previous["toast"] == EXPORT_AFTER_RUNNING, \
        "실패를 알리기 바로 앞까지 알림이 보였습니다(스스로 사라진 것이 아님): %s" % previous
    assert first["exportAfter"] is False, "이어 내보내기를 그만둡니다"
    assert first["toast"] == "", "'끝나면 이어서 내보냅니다' 잠깐 알림을 바로 거둡니다"
    assert first["live"] == EXPORT_CHAIN_FAILED
    assert [n["source"] for n in errors(s)] == ["analyze", "export-chain"]
    assert "'%s'가 연 뒤에 바뀌었습니다." % FINISH_COPY in errors(s)[0]["text"]
    assert errors(s)[0]["buttons"] == [FINISH_COPY + " 다시 읽기"]
    assert errors(s)[1]["text"] == "오류 " + EXPORT_CHAIN_FAILED
    # [재수정 6차] 누를 때 예약은 나가고(PLAN 24.8 의 51) 서버가 핀한 분석의 오류로 그만둡니다. 결과 폴더는 늘지 않습니다.
    removed_export = step(run, "removed_export")
    assert s["exportPosts"] == removed_export["exportPosts"] + 1, "누를 때 예약 하나가 나갑니다"
    assert s["exportFolders"] == removed_export["exportFolders"], "내보내지 않았습니다(결과 폴더가 늘지 않음)"
    assert s["noticeCounter"] == "오류 2"
    # [다시 읽기]로 바뀐 사진(축척 없는 합성 사진)을 읽어 분석했습니다. 그동안에도 내보내지 않았습니다.
    done = step(run, "copy_analyzed")
    assert done["status"] == "analyzed" and done["head"] == HEAD_PX and errors(done) == []
    assert done["exportPosts"] == s["exportPosts"], "분석이 끝나도 그만둔 내보내기는 다시 나가지 않습니다"
    assert done["exportFolders"] == s["exportFolders"]
    assert sorted(os.listdir(run["results_finish"])) == sorted(
        [os.path.basename(f) for f in step(run, "export_running")["exportFolders"]]
        + [os.path.basename(step(run, "removed_export")["exportPath"])]), "결과 폴더가 더 생기지 않았습니다"


def test_뺀_뒤_바뀐_사진을_다시_열면_되살렸다고_하지_않고_새로_읽었다고_알린다(run):
    """V2-06: 분석한 사본을 목록에서 빼고, 원본을 다른 합성 사진으로 덮어쓴 뒤 같은 경로를 다시 붙여 넣었습니다.
    서버는 같은 번호로 되살리지만 읽을 때 바뀐 것을 알아채 앞 분석을 지웁니다. 화면은 되살린 사진 수에 이 사진을 세지
    않습니다: '되살렸습니다'라는 글 없이 '새로 읽었습니다'만 알리고, 상태는 '분석 전', 되돌리기는 잠겨 있습니다."""
    before = step(run, "copy_analyzed")
    s = step(run, "reopened_changed")
    copy = [f for f in s["files"] if f["name"] == FINISH_COPY]
    assert len(copy) == 1 and copy[0]["current"] is True and copy[0]["status"] == "ready"
    assert copy[0]["id"] == [f for f in before["files"] if f["name"] == FINISH_COPY][0]["id"], "같은 번호로 돌아옵니다"
    seen = s["seen"]
    assert seen["toasts"] == [REREAD_NOTE % FINISH_COPY], "잠깐 알림은 '새로 읽었습니다' 하나뿐입니다: %s" % seen
    assert all("되살렸" not in text and "다시 열었습니다" not in text for text in seen["toasts"] + seen["lives"]), seen
    assert s["status"] == "ready" and s["app"]["rows"] == 0 and s["app"]["analyzed"] is False
    assert s["undoDisabled"] is True and s["redoDisabled"] is True, "바뀐 사진의 앞 기록은 남기지 않습니다"
    assert [n["text"] for n in s["notices"]] == ["알림 " + REREAD_NOTE % FINISH_COPY]
    assert s["chip"] == "축척 600 dpi · 0.04233 mm/px", "새로 읽은 사진(처음 사진)의 축척입니다"


def test_건너뛰지_말라는_환경_변수가_있으면_브라우저가_없을_때_실패한다(monkeypatch):
    """P-07: node·Playwright 가 없으면 보통은 건너뛰지만, PLANTIMG_REQUIRE_BROWSER=1 이면 실패합니다
    (화면 흐름을 돌리지 못한 것을 '통과'로 잘못 읽지 않게 합니다). 이 시험은 브라우저가 없어도 돕니다."""
    monkeypatch.delenv(REQUIRE_BROWSER, raising=False)
    with pytest.raises(pytest.skip.Exception):
        _no_browser("node 가 없습니다")
    monkeypatch.setenv(REQUIRE_BROWSER, "1")
    with pytest.raises(pytest.fail.Exception) as caught:
        _no_browser("node 가 없습니다")
    assert "node 가 없습니다" in str(caught.value) and "건너뛰지 않습니다" in str(caught.value)
    monkeypatch.setenv(REQUIRE_BROWSER, "0")
    with pytest.raises(pytest.skip.Exception):
        _no_browser("node 가 없습니다")
    # node 를 찾지 못하게 PATH 를 비우면 찾는 함수가 까닭을 돌려줍니다
    monkeypatch.setenv("PATH", "")
    monkeypatch.delenv("NODE_PATH", raising=False)
    node, why = _node_env()
    assert node is None and why == "node 가 없습니다"


# ---------------------------------------------------------------------------
# DESIGN 8장: 화면에서 잰 것
# ---------------------------------------------------------------------------

# 화면을 잰 단계: 빈 화면, 분석 전, 분석함, 물체 뺌, 내보낸 뒤, 축척 없음, 오류(막힌 내보내기), 분리 의심(물체 고름),
# 어두운 화면, 1100 px(3단 화면의 가장 좁은 폭), 1099 px(인스펙터 접힘),
# 보내지 않은 설정 때문에 막힌 내보내기(수동 값 안내 줄 + 오류), 바뀐 사진 두 장의 [다시 읽기]
# 다섯째 흐름: 도구 막대의 '주의 N'(주의만, 오류와 함께), 1099 px 의 [설정 · 오류 N]
AUDITED = ("empty", "opened", "analyzed", "delete", "export", "noscale_analyzed", "export_mixed", "suspect", "dark",
           "min_width", "narrow", "unsent_export", "two_changed", "counter_caution", "counter_both", "counter_narrow")


@pytest.mark.parametrize("name", AUDITED)
def test_디자인_틸블루로_채운_버튼은_상태마다_하나다(run, name):
    audit = step(run, name)["audit"]
    assert len(audit["filledButtons"]) == 1, audit["filledButtons"]
    assert audit["filledButtons"] == audit["primaryClass"]


@pytest.mark.parametrize("name", AUDITED)
def test_디자인_화면에_쓰인_색은_토큰_값뿐이다(run, name):
    audit = step(run, name)["audit"]
    assert audit["offTokenCount"] == 0, audit["offToken"]
    assert len(audit["coloursUsed"]) >= 4
    assert all(item["token"] for item in audit["coloursUsed"])


@pytest.mark.parametrize("name", AUDITED)
def test_디자인_글꼴은_Pretendard_로_실제로_그려진다(run, name):
    audit = step(run, name)["audit"]
    assert [family for family, _n in audit["fontFamilies"]] == ["Pretendard"]
    assert audit["renderedFonts"] and all(key.startswith("Pretendard") for key in audit["renderedFonts"])
    used = sorted(int(weight) for weight, _n in audit["fontWeights"])
    assert audit["fontCheck"] == [[weight, True] for weight in used], "쓰인 굵기의 Pretendard 가 모두 불러와졌는지"
    loaded = sorted(face["weight"] for face in audit["fontFaces"] if face["status"] == "loaded")
    assert set(loaded) <= {"400", "500", "600", "700"} and len(loaded) >= 2
    assert audit["italics"] == [] and audit["smallFonts"] == []
    assert set(weight for weight, _n in audit["fontWeights"]) <= {"400", "500", "600", "700"}


@pytest.mark.parametrize("name", AUDITED)
def test_디자인_글자_대비가_기준을_넘고_잘리거나_넘치지_않는다(run, name):
    audit = step(run, name)["audit"]
    assert audit["contrastFailureCount"] == 0, audit["contrastFailures"]
    assert audit["contrastMin"]["ratio"] >= 4.5 - 0.005 or audit["contrastMin"]["need"] == 3
    # 비활성 글자(못 쓰는 버튼, 뺀 물체의 행)는 DESIGN 6장대로 --text-tertiary 이고 4.5:1 기준에서 뺍니다
    inactive = audit["contrastMinDisabled"]
    assert inactive is None or "--text-tertiary" in inactive["token"].split(), inactive
    assert audit["clipped"] == [], "잘린 버튼·제목"
    assert audit["wrapped"] == [], "여러 줄로 꺾인 버튼·작은 제목"
    assert audit["pageOverflow"][0] <= 0 and audit["pageOverflow"][1] <= 0


@pytest.mark.parametrize("name", AUDITED)
def test_디자인_그라데이션_글자_그림자_이모지가_없고_값을_상자에_넣지_않는다(run, name):
    audit = step(run, name)["audit"]
    assert audit["gradients"] == [] and audit["textShadows"] == []
    assert audit["emoji"] == 0
    assert audit["valueBoxes"] == []


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_디자인_호버와_눌림_상태에서도_글자가_읽히고_색은_토큰_값이다(run, scheme):
    """보이는 버튼·구획 칸·파일 줄·표의 행에 마우스를 올리고 버튼은 눌러도 본 값입니다(DESIGN 8장 4번)."""
    hover = step(run, "hover")[scheme]
    assert hover["hovered"] >= 20 and hover["pressed"] >= 10, "버튼을 실제로 올려 보고 눌러 봤는지"
    assert hover["failures"] == []
    assert hover["offToken"] == []
    assert hover["contrastMin"]["ratio"] >= 4.5 - 0.005


def test_디자인_어두운_화면과_좁은_창(run):
    dark = step(run, "dark")["audit"]
    assert dark["dark"] is True and dark["tokens"]["--bg"] != step(run, "analyzed")["audit"]["tokens"]["--bg"]
    assert step(run, "min_width")["audit"]["viewport"][0] == 1100
    narrow = step(run, "narrow")
    assert narrow["audit"]["viewport"][0] == 1099
    assert narrow["folded"] == {"toggle": True, "inspectorOnScreen": False}, "1100 px 보다 좁으면 인스펙터를 접습니다"
    assert narrow["opened"] == {"expanded": "true", "inspectorOnScreen": True}, "[설정]을 누르면 인스펙터가 열립니다"


def test_흐름은_오래_걸리지_않는다(run):
    """네 흐름을 브라우저 한 번으로 묶어 돌립니다. 2026-12-09 에 잰 값은 두 흐름 약 38초, 셋째 흐름(검증 지적 다시 보기)을
    더한 뒤 약 60초였습니다(목표 60초 안팎). 그 가운데 약 17초는 호버·눌림 점검(버튼마다 올려 보고 눌러 봄)이고,
    약 7초는 받지 못한 타일을 세 번까지만 다시 받아 보는지 기다리는 시간입니다.
    같은 날 2차 검증 지적의 단계(보내지 않은 설정, 숫자를 고치자마자 Ctrl+S, 서버 다시 띄우기, 넷째 흐름)를 더한 뒤에는
    약 78초였습니다(첫째 33초, 둘째 9초, 셋째 27초, 넷째 9초).
    같은 날 다섯째 흐름(마무리 수정: 0개 안내, 분석 중 Ctrl+S, 주의 N, 목록에서 빼기)을 더한 뒤에는 약 94초였습니다
    (첫째 28초, 둘째 9초, 셋째 27초, 넷째 9초, 다섯째 21초).
    2026-12-10 재수정(다섯째 흐름에 깨진 파일 빼기, 분석 작업이 오류로 끝나는 이어 내보내기, 뺀 뒤 바뀐 사진 다시 열기,
    좁은 창 폭 셋)을 더한 뒤에는 약 109초였습니다(첫째 29초, 둘째 9초, 셋째 27초, 넷째 9초, 다섯째 34초).
    다른 시험과 함께 도는 느린 PC 를 생각해 여기서는 잰 값의 약 1.6배인 175초까지 봅니다(앞서는 94초에 150초였습니다).
    이 상한은 다른 무거운 일이 없는 PC 를 기준으로 한 값입니다. CPU 를 바쁘게 쓰는 일과 다른 시험이 여럿 함께 도는 PC 에서는
    넘을 수 있습니다(2026-12-10 검증 R-02: 파이썬 바쁜 반복 3개와 다른 시험이 함께 돈 때 178.4초. 그 일이 없을 때는 같은
    코드가 107~112초). 그때는 함께 도는 일이 끝난 뒤 다시 재 주십시오. 상한을 올리면 흐름이 느려진 것을 잡지 못하므로
    올리지 않았습니다."""
    assert run["report"]["seconds"] < 175, run["report"]["seconds"]
