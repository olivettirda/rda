"""화면 흐름 통합 시험: 용지(A4) 축척 칸(Phase 9 갈래 S).

하는 일
    1) 합성 낟알 사진 셋을 한글·공백·괄호가 든 폴더에 만듭니다(tools/phase7_scenes.grain_photo. 실제 사진이 아닙니다).
       가: A4 비 420 × 594 px, 600 dpi(PNG pHYs) / 나: A4 비 840 × 1188 px, dpi 없음 / 다: 500 × 500 px, 300 dpi
    2) 시험 관문(PLANTIMG_BATCH_TEST_GATE)을 켠 화면 서버를 띄웁니다(이 시험이 띄운 것만 멈춤).
    3) node 로 tools/phase9_paper_e2e.js 를 돌립니다(Playwright 의 Chromium). 그 도구는 화면을 움직이고 본 것을 JSON 으로
       적습니다. 4) 그 JSON 을 이 파일에서 확인합니다.
node 나 Playwright(와 그 Chromium)가 없으면 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다.

기대값의 출처
    - mm/px = 용지 짧은 변 mm ÷ 사진 짧은 변 px(BRIEF 갈래 S 설계 1). 이 시험 안에서 계산합니다(210/420 = 0.5 등).
    - 화면 글: 서버의 출처 글('A4 용지 가정(210 × 297 mm)'), 축척 줄은 mm/px 의 유효숫자 4자리(app.js scaleText).
    - 잠금: dpi 칸과 같은 규칙(내보내기·모두 분석 중 잠김. BRIEF 설계 4).
    - 자리: 용지 줄의 칸·버튼이 한 줄에 들고 인스펙터 밖으로 넘치지 않음, 채우지 않은 버튼은 dpi 줄의 [적용]과 같은 모습,
      디자인 점검(tools/phase4_lib.js auditProblems: 채운 버튼 하나, 토큰 색, 잘린 글자, 꺾인 버튼, 쪽 넘침 등)에 문제 없음.
"""

import json
import os
import subprocess
import sys
import time

import pytest

from plantimg.api import write_image
from tests.integration.test_app_e2e import Server, _folder_state, _no_browser, _node_env

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PAPER_E2E_JS = os.path.join(ROOT, "tools", "phase9_paper_e2e.js")
NODE_TIMEOUT = 420

FIRST, BIG, SQUARE = "가 A4 420.png", "나 A4 840.png", "다 정사각.png"
PAPER = ["182", "257"]
BAD = "5"
A4_SOURCE = "A4 용지 가정(210 × 297 mm)"
LAYOUTS = ["%dx%d_%s" % (w, h, s) for s in ("light", "dark") for (w, h) in ((1100, 700), (1440, 900), (1920, 1080))]


def _scenes_tool():
    import importlib.util
    spec = importlib.util.spec_from_file_location("phase7_scenes_paper", os.path.join(ROOT, "tools", "phase7_scenes.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _photo(tool, folder, name, size_hw, dpi, index):
    path = os.path.join(folder, name)
    write_image(path, tool.grain_photo(index, size=size_hw))
    if dpi is not None:
        tool.add_png_dpi(path, dpi)


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("용지 축척 흐름 (합성)"))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.abspath(keep) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    folder = os.path.join(base, "사진 (합성)")
    os.makedirs(folder)
    tool = _scenes_tool()
    _photo(tool, folder, FIRST, (594, 420), 600, 1)
    _photo(tool, folder, BIG, (1188, 840), None, 2)
    _photo(tool, folder, SQUARE, (500, 500), 300, 3)
    gate = os.path.join(base, "관문")
    os.makedirs(gate)
    before = _folder_state(folder)
    server = Server(os.path.join(base, "결과 (용지)"), {"PLANTIMG_BATCH_TEST_GATE": gate})
    try:
        config = {"url": server.url, "folder": folder, "first": FIRST, "big": BIG, "square": SQUARE, "count": 3,
                  "paper": PAPER, "bad": BAD, "gate": gate,
                  "shots": os.path.join(out_dir, "그림") if keep else None}
        config_path = os.path.join(out_dir, "paper_config.json")
        report_path = os.path.join(out_dir, "paper_report.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=1)
        started = time.monotonic()
        done = subprocess.run([node, PAPER_E2E_JS, "--config", config_path, "--report", report_path], cwd=ROOT,
                              env=env, capture_output=True, timeout=NODE_TIMEOUT)
        seconds = time.monotonic() - started
        assert os.path.isfile(report_path), "보고 파일이 없습니다: %s" % done.stderr.decode("utf-8", "replace")
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
    finally:
        server.stop()
    return {"report": report, "steps": report["steps"], "seconds": seconds, "node_exit": done.returncode,
            "node_stderr": done.stderr.decode("utf-8", "replace"), "before": before, "after": _folder_state(folder)}


def step(run, name):
    if name not in run["steps"]:
        pytest.fail("흐름이 '%s' 단계까지 가지 못했습니다. 멈춘 곳: %s\n%s"
                    % (name, json.dumps(run["report"]["error"], ensure_ascii=False, indent=1), run["node_stderr"]))
    return run["steps"][name]


def mm_text(mm):
    """화면의 mm/px 글(app.js: toPrecision(4))."""
    return "%#.4g" % mm


def test_흐름이_끝까지_감(run):
    assert run["report"]["error"] is None, run["report"]["error"]
    assert run["node_exit"] == 0, run["node_stderr"]
    watch = run["report"]["watch"]
    assert watch["unexpected"] == [] and watch["pending"] == [], watch
    assert watch["external"] == [] and watch["noToken"] == [], watch
    # 틀린 용지 값 한 번(400 bad_scale)만 기대한 오류입니다(응답과 그 콘솔 줄)
    assert [e["text"] for e in watch["expected"] if e["kind"] == "http"] == [
        e["text"] for e in watch["expected"] if e["kind"] == "http" and e["text"].startswith("400 PUT /api/images/")]
    assert len([e for e in watch["expected"] if e["kind"] == "http"]) == 1, watch["expected"]
    assert watch["tiles"] == watch["tiles_ok"] and watch["tiles"] > 0
    assert run["before"] == run["after"], "원본 사진은 읽기만 합니다"


def test_A4_비_사진을_열면_A4_용지_가정(run):
    s = step(run, "opened")
    mm = 210.0 / 420
    assert s["scale"]["method"] == "paper" and s["scale"]["from"] == "auto"
    assert s["scale"]["mm_per_px"] == pytest.approx(mm) and s["scale"]["size_px"] == [420, 594]
    assert s["source"] == "출처: " + A4_SOURCE
    assert mm_text(mm) in s["value"] and mm_text(mm) in s["chip"]
    assert (s["width"], s["height"]) == ("210", "297")
    assert s["disabled"]["paper-apply-button"] is True            # 지금 용지와 같은 값은 다시 보내지 않음
    # 파일의 600 dpi 와 다르므로 두 값과 [파일 값 쓰기]를 안내합니다
    assert s["scale"]["warnings"] == ["paper_dpi"]
    assert "용지 가정 축척은 0.5000 mm/px이고 파일의 dpi(" in s["warnings"] and "[파일 값 쓰기]" in s["warnings"]


def test_숫자를_바꿔_적용(run):
    typed = step(run, "typed")
    assert typed["disabled"]["paper-apply-button"] is False
    s = step(run, "applied")
    mm = float(PAPER[0]) / 420
    assert s["scale"]["from"] == "input" and s["scale"]["paper_mm"] == [182.0, 257.0]
    assert s["scale"]["mm_per_px"] == pytest.approx(mm) and mm_text(mm) in s["value"]
    assert s["source"] == "출처: 용지 가정(182 × 257 mm)"
    assert (s["width"], s["height"]) == tuple(PAPER) and s["disabled"]["paper-apply-button"] is True
    assert s["error"] == ""


def test_틀린_값은_서버_글로_거절하고_칸에_남김(run):
    s = step(run, "bad")
    assert s["error"].startswith("용지 크기가 쓸 수 있는 범위 밖입니다.") and "10~2000 mm" in s["error"]
    assert s["width"] == BAD and s["scale"]["paper_mm"] == [182.0, 257.0]


def test_파일_값_쓰기로_돌아감(run):
    s = step(run, "file")
    assert s["scale"]["method"] == "dpi" and s["scale"]["from"] == "file"
    assert s["scale"]["mm_per_px"] == pytest.approx(1000.0 / round(600 / 0.0254))
    assert s["source"] == "출처: 파일" and s["error"] == ""
    assert (s["width"], s["height"]) == ("210", "297") and s["disabled"]["paper-apply-button"] is False
    assert s["disabled"]["scale-file-button"] is True


def test_같은_폴더에_적용(run):
    s = step(run, "folder")
    assert "같은 폴더의 사진 2장에 적용했습니다." in s["toast"]
    big = step(run, "big")
    assert big["scale"]["name"] == BIG and big["scale"]["from"] == "folder"
    assert big["scale"]["mm_per_px"] == pytest.approx(182.0 / 840) and big["scale"]["size_px"] == [840, 1188]
    assert big["source"] == "출처: 용지 가정(182 × 257 mm) · '%s'에서 가져옴" % FIRST
    assert big["scale"]["warnings"] == [] and (big["width"], big["height"]) == tuple(PAPER)
    sq = step(run, "square")
    assert sq["scale"]["mm_per_px"] == pytest.approx(182.0 / 500)
    assert sq["scale"]["warnings"] == ["paper_dpi", "paper_ratio"]
    assert "사진의 긴 변/짧은 변 비(1.000)가 용지(182 × 257 mm)의 비(1.412)와 1 % 넘게 다릅니다." in sq["warnings"]


def test_모두_분석_중에는_dpi_칸과_같이_잠김(run):
    s = step(run, "batch_running")
    assert s["frozenBy"] != ""
    for name in ("paper-width-input", "paper-height-input", "paper-apply-button", "dpi-input"):
        assert s["disabled"][name] is True, name
    done = step(run, "batch_done")
    assert done["frozenBy"] == ""
    assert done["disabled"]["paper-width-input"] is False and done["disabled"]["paper-height-input"] is False


@pytest.mark.parametrize("key", LAYOUTS)
def test_창_크기와_밝기마다_용지_줄이_한_줄에_듦(run, key):
    step(run, "batch_done")
    lay = run["report"]["layout"].get(key)
    assert lay is not None, run["report"]["layout"].keys()
    assert lay["problems"] == [], lay["problems"]
    kids = lay["kids"]
    assert [k["id"] for k in kids] == ["paper-label", "paper-width-input", "×", "paper-height-input", "mm",
                                       "paper-apply-button"]
    tops = {round(k["top"]) for k in kids}
    # 한 줄: 세로 자리가 겹침(가장 큰 칸 안에 듦)
    assert max(k["top"] for k in kids) < min(k["bottom"] for k in kids), kids
    for a, b in zip(kids, kids[1:]):
        assert a["right"] <= b["left"] + 0.5, (a, b)
    assert kids[-1]["right"] <= lay["section"]["right"] + 0.5 and kids[0]["left"] >= lay["section"]["left"] - 0.5
    # 칸이 '210'·'1188' 같은 글을 넉넉히 보이고(잘리지 않음) 버튼은 dpi 줄과 같은 크기·모습
    assert lay["widthText"] and lay["heightText"]
    assert lay["width"]["width"] >= 44 and lay["height"]["width"] >= 44, (lay["width"], lay["height"])
    assert lay["button"]["height"] == lay["dpiButton"]["height"]
    assert lay["buttonLook"] == lay["dpiButtonLook"]
    assert tops
