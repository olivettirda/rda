"""모두 분석(Phase 7) 검증 재수정 흐름 시험: 실제 서버와 브라우저로 검증 지적 U1·U3·U4·U5·U6·U7·U9 를 봅니다.

하는 일
    1) tools/phase7_scenes.py 로 정상 낟알 사진 3장을 만들고, 같은 폴더에 깨진 PNG 6장(이름이 길고 뒤에서만 갈림)과
       0바이트 PNG 1장을 둡니다. tools/phase6_scenes.py 의 '배 낟알(그리기)' 장면을 다른 폴더에 세 장 복사합니다.
       모두 합성 사진입니다(실제 사진이 아닙니다).
    2) 화면 서버를 띄웁니다(시험 관문 PLANTIMG_BATCH_TEST_GATE 켬).
    3) node 로 tools/phase7_refix_e2e.js 를 돌립니다(Chromium, 1440 × 900 과 1100 × 700, ko-KR).
node·Playwright 가 없으면 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다.
보고 JSON 과 캡처를 남기려면 PLANTIMG_E2E_KEEP 에 폴더를 주십시오.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import time

import numpy as np
import pytest

from tests.integration.test_app_batch_e2e import BatchServer
from tests.integration.test_app_e2e import _no_browser, _node_env

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E2E_JS = os.path.join(ROOT, "tools", "phase7_refix_e2e.js")
NODE_TIMEOUT = 420

FIRST = "현미 (001).png"
N_GOOD = 3
BROKEN = ["현미 (깨진 사진, 이름이 길어 뒤에서만 갈리는 사진 %d번).png" % i for i in range(1, 7)]
ZERO = "현미 (빈 0바이트).png"
N_FAIL = len(BROKEN) + 1
DRAW_NAMES = ["배 낟알 (%d).png" % i for i in (1, 2, 3)]

UNREADABLE = "이 파일을 사진으로 읽지 못했습니다."
NEED_ANALYSIS = "분석을 눌러 주십시오."
NEED_DRAFT = "그리던 영역을 닫거나 지운 뒤에 모두 분석할 수 있습니다."
PARTS_GUIDE_BATCH = "모두 분석하는 동안에는 영역을 그릴 수 없습니다."


def lead_text(photo, recipe, method, n):
    return "'%s'의 설정(%s · %s)으로 사진 %d장을 차례로 분석합니다." % (photo, recipe, method, n)


def _tool(name):
    spec = importlib.util.spec_from_file_location("plantimg_refix_" + name, os.path.join(ROOT, "tools", name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("모두 분석 재수정 (합성)"))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.abspath(keep) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    folder = os.path.join(base, "벼 사진 (합성)", "실패 많은 [재수정] 폴더")
    _tool("phase7_scenes").make_folder(base, n=N_GOOD, extras=False, folder=folder)
    rng = np.random.default_rng(11)
    for name in BROKEN:       # 일부러 망가뜨린 바이트(사진이 아님)라 write_image 를 쓰지 않습니다
        with open(os.path.join(folder, name), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + rng.integers(0, 256, 2048, dtype=np.uint8).tobytes())
    open(os.path.join(folder, ZERO), "wb").close()
    truth = _tool("phase6_scenes").make(os.path.join(base, "p6"))
    draw = os.path.join(base, "배 그리기 (합성)")
    os.makedirs(draw)
    for name in DRAW_NAMES:
        shutil.copy2(truth["draw"]["path"], os.path.join(draw, name))
    results = os.path.join(base, "결과")
    my_recipes = os.path.join(base, "내 레시피")
    regions = os.path.join(base, "영역 (시험)", "영역")
    gate = os.path.join(base, "관문")
    for d in (my_recipes, gate):
        os.makedirs(d, exist_ok=True)
    server = BatchServer(results, my_recipes, regions, gate)
    try:
        rects = [r["points"] for r in truth["draw"]["rects"]]
        config = {"url": server.url, "folder": folder, "first": FIRST, "count": N_GOOD + N_FAIL, "draw": draw,
                  "drawFirst": DRAW_NAMES[0], "points": truth["draw"]["points"], "rect": rects[1], "rect2": rects[0],
                  "gate": gate, "shots": os.path.join(out_dir, "shots") if keep else None}
        config_path = os.path.join(out_dir, "refix_config.json")
        report_path = os.path.join(out_dir, "refix_report.json")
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
    return {"report": report, "steps": report["steps"], "seconds": seconds, "node_exit": done.returncode,
            "node_stderr": done.stderr.decode("utf-8", "replace")}


def step(run, name):
    if name not in run["steps"]:
        pytest.fail("흐름이 '%s' 걸음까지 가지 못했습니다. 멈춘 곳: %s\n%s"
                    % (name, run["report"]["error"], run["node_stderr"]))
    return run["steps"][name]


def notes(view):
    return [ln["text"] for ln in view["lines"] if "note" in ln["cls"].split()]


def lines_of(view, cls):
    return [ln["text"] for ln in view["lines"] if cls in ln["cls"].split()]


def buttons(view):
    return {b["key"]: b for b in view["buttons"]}


def test_흐름이_끝까지_간다(run):
    report = run["report"]
    assert report["error"] is None, "%s\n%s" % (report["error"], run["node_stderr"])
    assert run["node_exit"] == 0
    for part in ("a", "b"):
        assert report["watch"][part]["unexpected"] == [], report["watch"][part]
        assert report["watch"][part]["external"] == []


def test_U4_일괄이_지금_사진을_분석하는_동안_분석을_누르라고_하지_않는다(run):
    view = step(run, "a2_running_current")
    assert view["frozenBy"] == "batch"
    assert view["tableMessage"] != NEED_ANALYSIS, view["tableMessage"]
    assert "모두 분석" in view["tableMessage"], view["tableMessage"]


def test_U9_일괄_중에는_목록의_빼기_단추가_잠긴다(run):
    view = step(run, "a2_running_current")
    assert view["removes"] and all(view["removes"]), view["removes"]
    done = step(run, "a3_done")
    assert done["removes"] and not any(done["removes"]), done["removes"]


def test_U1_실패가_많아도_사진_목록과_모두_분석이_보인다(run):
    # 1440 × 900: 굴리지 않아도 사진 줄 넷 이상과 [모두 분석]이 보입니다(실패 목록이 줄어듦)
    for name in ("a3_done", "a9_open_1440"):
        view = step(run, name)
        g = view["geom"]
        assert g["visibleFiles"] >= 4, (name, g)
        assert g["startVisible"] is True, (name, g)
        assert g["sideScroll"][0] <= g["sideScroll"][1] + 1, (name, g)
    # 1100 × 700: 자리가 모자라면 사이드바가 구르고, 굴리면 사진 줄 넷 이상과 [모두 분석]이 함께 보입니다
    for name in ("a7_small_scrolled", "a8_small_open_scrolled"):
        view = step(run, name)
        g = view["geom"]
        assert g["visibleFiles"] >= 4, (name, g)
        assert g["startVisible"] is True, (name, g)
    # 어느 크기에서도 사진 목록·batch-box·실패 목록 칸이 서로 겹치지 않습니다(겹치면 단추를 눌러도 다른 칸이 가로챕니다)
    for name in ("a3_done", "a7_small", "a7_small_scrolled", "a8_small_open", "a8_small_open_scrolled", "a9_open_1440"):
        g = step(run, name)["geom"]
        assert g["overlapListBox"] <= 1, (name, g)
        assert g["overlapBoxFail"] is not None and g["overlapBoxFail"] <= 1, (name, g)


def test_U9_실패_이름은_잘리지_않는다(run):
    view = step(run, "a9_open_1440")
    assert len(view["failRows"]) == N_FAIL
    assert not [r for r in view["failRows"] if r["clipped"]], view["failRows"]
    assert sorted(r["name"] for r in view["failRows"]) == sorted(BROKEN + [ZERO])


def test_U3_내보내기_알림은_빠진_사진을_두_번_세지_않는다(run):
    s = step(run, "a4_export")
    toast = s["toast"]
    assert "사진 %d장" % N_GOOD in toast and "%d장은 빠졌습니다." % N_FAIL in toast, toast
    assert "분석하지 않은 사진" not in toast, toast


def test_U7_확인_글의_첫_줄은_분석할_사진_수(run):
    first = step(run, "a1_plan")
    assert notes(first)[0] == lead_text(FIRST, "종자 형태", "Otsu 자동", N_GOOD + N_FAIL)
    view = step(run, "a5_plan_cannot")
    lines = notes(view)
    # 지금 사진은 이미 새 설정으로 분석했으므로 분석할 사진은 나머지 정상 사진 둘뿐이고, 깨진 사진은 '못 함'
    assert lines[0] == lead_text(FIRST, "종자 형태", "Otsu 자동", N_GOOD - 1), lines
    assert "이미 같은 설정으로 분석한 사진 1장은 건너뜁니다." in lines
    assert "분석할 수 없는 사진 %d장은 실패 목록에 넣습니다." % N_FAIL in lines


def test_U7_한_장_다시_시도_뒤의_두_실패_수가_헷갈리지_않는다(run):
    view = step(run, "a6_retry_again")
    progress = lines_of(view, "batch-line")
    assert progress == ["1장 중 0장 분석함 · 실패 1장 · 마쳤습니다"], progress
    head = [ln["text"] for ln in view["lines"] if ln["cls"] == ""]  # .batch-fail-head > span(클래스 없음)
    assert head == ["실패 목록 %d장" % N_FAIL], view["lines"]


def test_U2_화면에서도_읽지_못한_까닭이_그대로다(run):
    view = step(run, "a6_retry_again")
    texts = [ln["text"] for ln in view["lines"] if "batch-sub" in ln["cls"].split()]
    assert texts.count(UNREADABLE) == min(N_FAIL, 5), texts
    assert not [t for t in texts if "축척" in t], texts


def test_U5_그리던_영역이_있으면_모두_분석이_잠기고_까닭이_보인다(run):
    view = step(run, "b1_draft")
    assert view["parts"]["draftPoints"] == 2
    assert buttons(view)["start"]["disabled"] is True, view["buttons"]
    assert NEED_DRAFT in lines_of(view, "batch-sub")
    s = step(run, "b2_click_start")
    assert s["reqs"] == [] and s["look"]["parts"]["draftPoints"] == 2
    free = step(run, "b3_draw_no_points")
    assert free["parts"]["draftPoints"] == 0 and buttons(free)["start"]["disabled"] is False


def test_U6_일괄_중에는_사진을_눌러도_꼭짓점이_찍히지_않는다(run):
    running = step(run, "b4_running")
    assert running["frozenBy"] == "batch"
    assert running["parts"]["drawing"] is False, running["parts"]
    s = step(run, "b5_clicks")
    assert s["look"]["parts"]["draftPoints"] == 0, s["look"]["parts"]
    assert s["reqs"] == []
    assert s["look"]["drawBtn"]["disabled"] is True, s["look"]["drawBtn"]
    done = step(run, "b6_done")
    assert done["frozenBy"] == ""


def test_RV3_일괄_중에는_부분_영역_안내가_잠긴_영역_그리기를_누르라고_하지_않는다(run):
    """검증 재수정 RV-3: 도는 동안 [영역 그리기]는 잠겨 있으므로, 안내 줄도 끝난 뒤에 그리라고 적습니다."""
    for key in ("b4_running", "b5_clicks"):
        view = step(run, key)
        view = view.get("look", view)
        assert "[영역 그리기]를 누른 뒤" not in view["partsGuide"], view["partsGuide"]
        assert PARTS_GUIDE_BATCH in view["partsGuide"], view["partsGuide"]
    done = step(run, "b6_done")
    assert PARTS_GUIDE_BATCH not in done["partsGuide"], done["partsGuide"]
    assert "[영역 그리기]를 누른 뒤" in done["partsGuide"], done["partsGuide"]
