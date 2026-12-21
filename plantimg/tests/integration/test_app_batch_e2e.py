"""모두 분석(Phase 7) 화면 흐름 통합 시험: 실제 서버와 실제 브라우저로 [모두 분석] → 확인 → 진행 → 실패 목록 →
내보내기 → 다시 시도 → 멈추기까지 갑니다(DESIGN_P7 7.6).

하는 일
    1) tools/phase7_scenes.py 로 합성 낟알 사진 12장을 한글·공백·괄호가 든 폴더에 만들고, 같은 폴더에 깨진 사진 한 장
       (PNG 머리 + 난수 바이트, 읽기 실패)을 둡니다. 걸음 10 에 쓸 둘째 폴더(6장)와, 걸음 9 에서 깨진 사진 자리에
       덮어쓸 정상 사진 한 장도 만듭니다. 실제 사진이 아닙니다.
    2) 화면 서버를 하나 띄웁니다(python -m plantimg.app --no-browser --port 0 --results … --my-recipes … --regions …).
       환경 변수 PLANTIMG_BATCH_TEST_GATE 로 시험 관문을 켭니다. 앱이 사진마다 <관문>/at_<k> 를 만들고 go_<k> 또는
       go_all 을 기다리므로, 흐름이 시간에 기대지 않고 'k번째 사진을 분석하는 중'을 잡습니다(C-03·C-15).
    3) node 로 tools/phase7_batch_e2e.js 를 돌립니다(Playwright 의 Chromium, 1440 × 900, 기기 픽셀 2배, ko-KR).
    4) 그 JSON 과 결과 폴더를 이 파일에서 확인합니다.
node 나 Playwright(와 그 Chromium)가 없으면 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다
(test_app_e2e.py 의 _no_browser 를 그대로 씁니다).

기대값의 출처: DESIGN_P7 6.8 의 화면 글과 2.4 (라)의 진행 글 꼴(아래 상수. 구현의 상수를 쓰지 않습니다).
보고 JSON 과 캡처를 남기려면 환경 변수 PLANTIMG_E2E_KEEP 에 폴더를 주십시오(캡처는 <폴더>/shots/ 에 남습니다).
"""

import glob
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time

import numpy as np
import pytest

from tests.integration.test_app_e2e import START_TIMEOUT, URL_MARK, _folder_state, _no_browser, _node_env

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E2E_JS = os.path.join(ROOT, "tools", "phase7_batch_e2e.js")
SCENES_PY = os.path.join(ROOT, "tools", "phase7_scenes.py")
NODE_TIMEOUT = 420

N_PHOTOS = 12
N_SECOND = 6
FIRST = "현미 (001).png"
OTHER = "현미 (010).png"
BROKEN = "현미 (깨진 사진).png"      # '현미 (0…' 뒤에 오도록(숫자가 한글보다 앞) 이름을 지었습니다
FIRST2 = "현미 (101).png"
MIN_AREA2 = "0.1"                  # 걸음 10 의 빠른 입력(기본값 0.0896 mm² 와 다름)

# DESIGN_P7 6.8 의 화면 글
TEXT_BUTTON = "모두 분석"
TEXT_RUNNING = "모두 분석하는 중"
TEXT_BUSY = "모두 분석하는 중에는 바꿀 수 없습니다. [멈추기]를 누르거나 끝난 뒤에 다시 해 주십시오."
TEXT_SCALE = "축척은 사진마다 자기 것을 씁니다."
TEXT_NOT_DONE = "남은 사진 %d장은 분석하지 않았습니다."
TEXT_FAIL_HEAD = "실패 목록 %d장"      # 검증 재수정 U7


def lead_text(photo, recipe, method, n):
    return "'%s'의 설정(%s · %s)으로 사진 %d장을 차례로 분석합니다." % (photo, recipe, method, n)


# ---------------------------------------------------------------------------
# 장면과 서버
# ---------------------------------------------------------------------------

class BatchServer:
    """python -m plantimg.app --no-browser --port 0 --results … --my-recipes … --regions …(시험 관문 켬). 이 시험이 띄운
    것만 PID 로 멈춥니다."""

    def __init__(self, results, my_recipes, regions, gate):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8",
                   PLANTIMG_BATCH_TEST_GATE=gate)
        self.lines = []
        self.url = None
        self._found = threading.Event()
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "plantimg.app", "--no-browser", "--port", "0", "--results", results,
             "--my-recipes", my_recipes, "--regions", regions], cwd=ROOT, env=env, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT)
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()
        if not self._found.wait(START_TIMEOUT) or self.url is None:
            self.stop()
            raise RuntimeError("서버가 뜨지 않았습니다: %s" % "".join(self.lines))

    def _read(self):
        for raw in self.proc.stdout:
            line = raw.decode("utf-8", "replace")
            self.lines.append(line)
            if line.startswith(URL_MARK) and self.url is None:
                self.url = line[len(URL_MARK):].strip()
                self._found.set()
        self._found.set()

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(10)
        self._reader.join(5)


def _scenes():
    spec = importlib.util.spec_from_file_location("plantimg_phase7_scenes_e2e", SCENES_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """모두 분석 흐름을 한 번 돌리고 본 것을 모아 돌려줍니다. 이 파일의 시험이 모두 이 결과를 봅니다."""
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("모두 분석 흐름 (합성)"))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.abspath(keep) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    scenes = _scenes()
    first = scenes.make_folder(base, n=N_PHOTOS, extras=False)
    folder = first["folder"]
    # 깨진 사진: 사진이 아니라 일부러 망가뜨린 바이트이므로 write_image 를 쓰지 않습니다(tools/phase7_scenes.py 와 같은 꼴)
    rng = np.random.default_rng(7)
    with open(os.path.join(folder, BROKEN), "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + rng.integers(0, 256, 4096, dtype=np.uint8).tobytes())
    folder2 = os.path.join(base, "벼 사진 (합성) 2026", "둘째 [일괄] 폴더")
    scenes.make_folder(base, n=N_SECOND, extras=False, start=101, folder=folder2)
    fix_dir = os.path.join(base, "고칠 사진")
    fix = scenes.make_folder(base, n=1, extras=False, start=50, folder=fix_dir)
    fix_from = os.path.join(fix_dir, fix["photos"][0])
    before2 = _folder_state(folder2)
    results = os.path.join(base, "결과 (모두 분석)")
    my_recipes = os.path.join(base, "내 레시피 (시험)")
    regions = os.path.join(base, "영역")
    gate = os.path.join(base, "관문")
    os.makedirs(my_recipes, exist_ok=True)
    os.makedirs(gate, exist_ok=True)
    server = BatchServer(results, my_recipes, regions, gate)
    try:
        config = {"url": server.url, "folder": folder, "first": FIRST, "other": OTHER, "broken": BROKEN,
                  "fix_from": fix_from, "folder2": folder2, "first2": FIRST2, "count2": N_SECOND, "min_area2": MIN_AREA2, "gate": gate,
                  "shots": os.path.join(out_dir, "shots") if keep else None}
        config_path = os.path.join(out_dir, "batch_config.json")
        report_path = os.path.join(out_dir, "batch_report.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=1)
        if os.path.exists(report_path):
            os.remove(report_path)
        started = time.monotonic()
        done = subprocess.run([node, E2E_JS, "--config", config_path, "--report", report_path], cwd=ROOT, env=env,
                              capture_output=True, timeout=NODE_TIMEOUT)
        seconds = time.monotonic() - started
        assert os.path.isfile(report_path), "보고 파일이 없습니다: %s" % done.stderr.decode("utf-8", "replace")
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
    finally:
        server.stop()
    return {"report": report, "steps": report["steps"], "seconds": seconds, "results": results,
            "node_exit": done.returncode, "node_stderr": done.stderr.decode("utf-8", "replace"),
            "before2": before2, "after2": _folder_state(folder2), "server_lines": server.lines}


def step(run, name):
    """그 걸음에서 본 것. 흐름이 그 걸음까지 가지 못했으면 멈춘 곳과 까닭을 보이며 실패합니다."""
    if name not in run["steps"]:
        pytest.fail("흐름이 '%s' 걸음까지 가지 못했습니다. 멈춘 곳: %s\n%s"
                    % (name, json.dumps(run["report"]["error"], ensure_ascii=False, indent=1), run["node_stderr"]))
    return run["steps"][name]


def box_lines(view, cls):
    """batch-box 에서 그 class 를 가진 줄의 글"""
    return [line["text"] for line in view["lines"] if cls in line["cls"].split()]


def buttons(view):
    return {b["key"]: b for b in view["buttons"]}


# ---------------------------------------------------------------------------
# 시험
# ---------------------------------------------------------------------------

def test_흐름이_끝까지_간다(run):
    report = run["report"]
    assert report["error"] is None, "%s\n%s" % (json.dumps(report["error"], ensure_ascii=False, indent=1),
                                               run["node_stderr"])
    assert run["node_exit"] == 0
    assert report["done"] == ["batch"]


def test_콘솔_오류와_뜻밖의_요청_실패가_없다(run):
    watch = run["report"]["watch"].get("batch")
    assert watch is not None, run["report"]["error"]
    assert watch["unexpected"] == []
    assert watch["external"] == []
    assert watch["noToken"] == []
    assert watch["pending"] == []


def test_1_모두_분석_단추(run):
    view = step(run, "s1_start")["view"]
    assert view["shown"] is True
    assert view["ariaLive"] is None
    start = buttons(view)["start"]
    assert start["text"] == TEXT_BUTTON
    assert start["cls"] == "btn btn-side"
    assert start["disabled"] is False


def test_2_확인_상자의_글(run):
    s = step(run, "s2_plan")
    view = s["view"]
    notes = box_lines(view, "note")
    assert notes[0] == lead_text(FIRST, "종자 형태", "Otsu 자동", N_PHOTOS + 1)
    assert notes[-1] == TEXT_SCALE
    keys = buttons(view)
    assert keys["begin"]["text"] == "분석 시작" and keys["begin"]["disabled"] is False
    assert keys["cancel"]["text"] == "그만두기"
    assert "start" not in keys
    assert s["focused"] == "begin"
    assert s["requests"]["changing"] == []
    assert s["requests"]["failed"] == []


def test_3_도는_동안_잠그고_진행을_보인다(run):
    s = step(run, "s3_running_at1")
    view = s["view"]
    assert s["requests"]["changing"] == ["POST /api/batch"]
    assert s["requests"]["failed"] == []
    assert box_lines(view, "batch-head") == [TEXT_RUNNING]
    progress = [t for t in box_lines(view, "batch-line") if t != TEXT_RUNNING]
    assert len(progress) == 1 and re.fullmatch(r"13장 중 0장 분석함", progress[0]), progress
    assert box_lines(view, "batch-sub") == ["지금: " + FIRST]
    assert buttons(view)["stop"]["text"] == "멈추기"
    for name in ("analyze", "exportButton", "undo", "redo", "minArea", "split", "method", "recipeList"):
        assert view["disabled"][name] is True, name
    # 열기는 받습니다(DESIGN_P7 6.6)
    assert view["disabled"]["openFiles"] is False
    assert view["progressBoxShown"] is False
    progress_view = step(run, "s3_progress")["view"]
    line = [t for t in box_lines(progress_view, "batch-line") if t != TEXT_RUNNING]
    assert len(line) == 1 and re.fullmatch(r"13장 중 [2-9]장 분석함", line[0]), line
    assert progress_view["fill"] not in (None, "", "0%")
    assert float(progress_view["fill"].rstrip("%")) > 0


def test_4b_일괄이_분석하는_지금_사진을_다시_눌러도_따라가지_않는다(run):
    s = step(run, "s4b_reclick")
    view = s["view"]
    assert view["progressBoxShown"] is False
    assert view["progressBarShown"] is False
    assert view["errors"] == []
    assert s["requests"]["failed"] == []
    assert s["requests"]["changing"] == []


def test_5b_새로_고침에도_진행과_잠금이_돌아온다(run):
    s = step(run, "s5b_reload")
    view = s["view"]
    assert TEXT_RUNNING in view["text"]
    assert view["state"]["frozenBy"] == "batch"
    assert any(k.startswith("batch:") for k in view["state"]["busy"])
    line = [t for t in box_lines(view, "batch-line") if t != TEXT_RUNNING]
    assert len(line) == 1 and line[0].startswith("13장 중 ")
    for name in ("minArea", "exportButton", "split", "analyze"):
        assert view["disabled"][name] is True, name
    # 일괄이 넣은 지금 사진의 작업(pending_batch)은 따라가지 않습니다(C-03)
    assert view["progressBoxShown"] is False
    assert view["errors"] == []
    assert s["requests"]["failed"] == []
    assert s["requests"]["changing"] == []


def test_5_도는_중_입력과_키는_보내지_않는다(run):
    s = step(run, "s5_input")
    assert s["view"]["disabled"]["minArea"] is True
    assert s["minAreaAfter"] == s["minAreaBefore"]      # 잠긴 칸이라 글자가 들어가지 않음
    assert s["toastDelete"] == TEXT_BUSY
    assert s["toastUndo"] == TEXT_BUSY
    assert s["requests"]["changing"] == []
    assert s["requests"]["failed"] == []
    assert s["view"]["errors"] == []


def test_4_도는_중에도_사진을_보고_확대한다(run):
    s = step(run, "s4_other")
    assert s["view"]["state"]["currentId"] == s["otherId"]
    assert s["zoomAfter"] > s["zoomBefore"]
    assert s["requests"]["failed"] == []
    assert s["view"]["state"]["frozenBy"] == "batch"


def test_6_끝나면_서버_글_한_줄과_실패_목록(run):
    view = step(run, "s6_done")["view"]
    assert box_lines(view, "batch-line") == ["13장 중 12장 분석함 · 실패 1장 · 마쳤습니다"]
    assert view["text"].count("마쳤습니다") == 1
    assert TEXT_RUNNING not in view["text"]
    assert [r["name"] for r in view["failRows"]] == [BROKEN]
    assert view["failRows"][0]["reason"] != ""
    assert TEXT_FAIL_HEAD % 1 in view["text"]
    keys = buttons(view)
    retry = [b for k, b in keys.items() if k.startswith("retry:")]
    assert len(retry) == 1 and retry[0]["text"] == "다시 시도" and retry[0]["cls"] == "btn btn-side"
    assert "retry-all" not in keys          # 실패가 2장 이상일 때만
    assert keys["start"]["text"] == TEXT_BUTTON
    analyzed = [f for f in view["files"] if f["status"] == "analyzed"]
    assert len(analyzed) == N_PHOTOS
    assert view["state"]["frozenBy"] == ""
    for name in ("minArea", "split", "exportButton"):
        assert view["disabled"][name] is False, name


def test_7_실패_사진의_오류는_하나(run):
    view = step(run, "s7_failed_photo")["view"]
    assert len(view["errors"]) == 1, view["errors"]
    again = step(run, "s7_other_again")["view"]
    assert again["errors"] == []


def test_8_내보내기에서_실패_사진이_빠진다(run):
    s = step(run, "s8_export")
    assert "1장은 빠졌습니다." in s["toast"], s["toast"]
    last = s["lastExport"]
    folder = last["folder"]
    assert os.path.isdir(folder)
    names = [os.path.basename(p) for p in glob.glob(os.path.join(folder, "**", "*"), recursive=True)]
    stem = os.path.splitext(BROKEN)[0]
    assert not any(stem in n for n in names), names
    csvs = [p for p in glob.glob(os.path.join(folder, "*.csv")) if "실패" not in os.path.basename(p)]
    assert csvs
    for path in csvs:
        with open(path, encoding="utf-8-sig", newline="") as f:
            text = f.read()
        assert BROKEN not in text and stem not in text
    left = [item.get("name") for item in last.get("left_out", [])]
    assert left == [BROKEN]


def test_9_다시_시도하면_목록에서_빠지고_끝_줄은_하나(run):
    s = step(run, "s9_retry")
    view = s["view"]
    assert view["failRows"] == []
    assert box_lines(view, "batch-line") == ["1장 중 1장 분석함 · 마쳤습니다"]
    assert view["text"].count("마쳤습니다") == 1
    assert s["requests"]["changing"] == ["POST /api/batch"]
    assert s["requests"]["failed"] == []
    assert all(f["status"] == "analyzed" for f in view["files"])


def test_10_빠른_입력을_먼저_분석하고_계획한다(run):
    s = step(run, "s10_plan")
    # 0.5초를 기다리던 최소 면적을 [모두 분석]이 먼저 보내 지금 사진을 그 값으로 분석했습니다
    assert s["requests"]["changing"] == ["POST /api/images/%s/analyze" % s["id2"]]
    assert s["requests"]["failed"] == []
    assert s["minArea"] == MIN_AREA2
    notes = box_lines(s["view"], "note")
    # 설정이 바뀌었으므로 앞 13장도 다시 분석 대상이고, 방금 분석한 지금 사진만 건너뜁니다
    total = N_PHOTOS + 1 + N_SECOND - 1
    # 첫 줄은 실제로 분석할 사진 수입니다. 분석할 수 없는 사진 1장은 셋째 줄에서 따로 셉니다(검증 재수정 U7)
    assert notes[0] == lead_text(FIRST2, "종자 형태", "Otsu 자동", total - 1)
    assert "이미 같은 설정으로 분석한 사진 1장은 건너뜁니다." in notes
    # 걸음 9 에서 고친 사진은 열 때 읽지 못해 축척이 없으므로 mm² 최소 면적을 쓸 수 없습니다(분석할 수 없는 사진)
    assert "분석할 수 없는 사진 1장은 실패 목록에 넣습니다." in notes


def test_10_멈추기(run):
    total = N_PHOTOS + 1 + N_SECOND - 1
    stopping = step(run, "s10_stopping")["view"]
    line = [t for t in box_lines(stopping, "batch-line") if t != TEXT_RUNNING]
    assert line == ["%d장 중 1장 분석함 · 실패 1장 · 멈추는 중" % total], line
    assert "지금 사진까지 분석하고 멈춥니다." in box_lines(stopping, "batch-sub")
    assert buttons(stopping)["stop"]["disabled"] is True
    stopped = step(run, "s10_stopped")
    view = stopped["view"]
    assert box_lines(view, "batch-line") == ["%d장 중 2장 분석함 · 실패 1장 · 멈췄습니다" % total]
    assert TEXT_NOT_DONE % (total - 3) in box_lines(view, "batch-sub")
    assert view["text"].count("멈췄습니다") == 1
    assert [(r["name"], r["reason"]) for r in view["failRows"]] == [(BROKEN, "축척이 없어 최소 면적을 mm²로 쓸 수 없습니다.")]
    assert stopped["requests"]["changing"] == ["POST /api/batch", "POST /api/batch/stop"]
    assert stopped["requests"]["failed"] == []


def test_11_멈춘_뒤_잠금이_풀린다(run):
    view = step(run, "s11_unlocked")["view"]
    assert view["state"]["frozenBy"] == ""
    for name in ("minArea", "split", "method", "exportButton", "analyze"):
        assert view["disabled"][name] is False, name
    assert view["disabled"]["recipeList"] is False
    assert buttons(view)["start"]["disabled"] is False


def test_원본_사진_폴더는_그대로(run):
    assert run["after2"] == run["before2"]
