"""부분 영역(Phase 6) 화면 흐름 통합 시험: 실제 서버와 실제 브라우저로 배 면적비(색으로·직접 그리기)와 줄기 단면을
처음부터 내보내기까지 갑니다(DESIGN_P6 7.6).

하는 일
    1) tools/phase6_scenes.py 로 합성 장면 셋('배 낟알(색)', '배 낟알(그리기)', '줄기 단면')을 한글·공백·괄호가 든 폴더에
       만듭니다. 실제 사진이 아닙니다. 정답은 깨끗한 판의 픽셀 수입니다(scene_truth_p6.json).
    2) 화면 서버를 하나 띄웁니다(python -m plantimg.app --no-browser --port 0 --results <임시> --my-recipes <임시>
       --regions <임시>/영역). --regions 를 주지 않으면 저장소의 '영역' 폴더에 쓰므로 반드시 줍니다.
    3) node 로 tools/phase6_parts_e2e.js 를 돌립니다(Playwright 의 Chromium, 기기 픽셀 2배). 그 도구는 화면을 움직이고
       본 것을 JSON 으로 적습니다.
    4) 그 JSON 과 결과 폴더·영역 폴더를 이 파일에서 확인합니다.
node 나 Playwright(와 그 Chromium)가 없으면 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다
(test_app_e2e.py 의 _no_browser 를 그대로 씁니다).

기대값의 출처
    - 배면적비·배/배유 면적비(색으로)·강면적비: 장면 정답(깨끗한 판의 픽셀 수). 화면 글은 소수 둘째 자리까지 같아야 하고,
      서버 값은 1e-9 안에서 같아야 합니다(깨끗한 판이라 분류가 정답과 같음)
    - 직접 그리기: 서버가 돌려준 꼭짓점으로 이 파일이 픽셀 가운데 규칙(짝홀)으로 다시 센 배 픽셀 수와, 사진에서 이 파일이
      다시 찾은 낟알 픽셀 수(정답 grain_px 와도 같음)의 비. 서버 값과 1e-9 안에서 같아야 합니다
    - 화면 글: DESIGN_P6 6.8 의 글(아래 상수. 구현의 상수를 쓰지 않습니다)
보고 JSON 과 캡처를 남기려면 환경 변수 PLANTIMG_E2E_KEEP 에 폴더를 주십시오(캡처는 <폴더>/shots/ 에 남습니다).
"""

import csv
import glob
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time

import numpy as np
import pytest
from scipy import ndimage

from plantimg.api import read_image
from tests.integration.test_app_e2e import START_TIMEOUT, URL_MARK, _folder_state, _no_browser, _node_env

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E2E_JS = os.path.join(ROOT, "tools", "phase6_parts_e2e.js")
SCENES_PY = os.path.join(ROOT, "tools", "phase6_scenes.py")
NODE_TIMEOUT = 300
EXACT = 1e-9

EXTRA_CATEGORY = "염색 조직"
TEXT_HELP = ("여기의 배면적비와 배/배유 면적비는 사진에서 잰 2차원 면적의 비율입니다. 벼 거대배 연구의 배 비율은 대부분 "
             "배와 배유를 떼어 잰 무게의 비율(배/배유 무게비, 현미 중 쌀눈 무게 비율)이므로 값을 바로 견주지 마십시오. "
             "면적비는 이와 정의가 다른 대용 지표입니다. 무게비가 필요하면 일부 시료로 면적비와 무게비의 관계를 먼저 "
             "확인해 주십시오.")
TEXT_LUMEN_HELP = "강면적비는 단면 사진에서 잰 2차원 면적비입니다."
TEXT_GUIDE_COLOR = "배는 '배' 범주의 표본색으로 찾습니다. 표본을 찍고 분석하면 낟알마다 배면적비가 나옵니다."
TEXT_GUIDE_NOT_ANALYZED = "영역은 분석한 뒤에 그릴 수 있습니다. 먼저 [분석]을 눌러 주십시오."
# 키 이름 뒤 조사는 붙여 씁니다(Phase 8 P8-27, 사용자 확인 2026-12-21. 전에는 'Enter 를')
TEXT_GUIDE_DRAW = ("[영역 그리기]를 누른 뒤 낟알의 배 둘레를 차례로 눌러 주십시오. 첫 점을 다시 누르거나, 마지막 점을 두 번 "
                   "누르거나, Enter를 누르면 닫힙니다.")
TEXT_EXPORT_LOCKED = ("내보내는 동안에는 영역을 닫을 수 없습니다. 찍은 꼭짓점은 그대로 있으니 내보내기가 끝난 뒤 닫아 "
                      "주십시오.")
TEXT_BRUSH = "붓은 다음 판에 넣습니다. 지금은 다각형으로 그려 주십시오."
TEXT_NO_REGION = "이 낟알에는 영역을 그리지 않았습니다."
TEXT_LUMEN_NOTE = ("강(가운데 빈 곳)은 단면 안의 가장 큰 구멍으로 자동으로 찾습니다. 구멍 메우기를 켜면 강을 찾을 수 "
                   "없습니다.")
TEXT_DRAW_HINT = ("배 색이 배유와 많이 다르면 '배' 범주에도 표본을 찍어 두십시오. 찍지 않으면 배 자리가 배경으로 분류되어 "
                  "낟알 윤곽에서 빠질 수 있습니다.")
# Phase 11(결정 P11-C): 기본 다섯째 '종자 형태(표본색)'가 부분 영역 레시피 둘 앞에 듭니다.
BASE_RECIPES = ["종자 형태", "종자 색 비율", "잎 면적·형태", "잎 변색·병반", "종자 형태(표본색)", "배 면적비", "줄기 단면"]


# ---------------------------------------------------------------------------
# 장면과 서버
# ---------------------------------------------------------------------------

class PartsServer:
    """python -m plantimg.app --no-browser --port 0 --results … --my-recipes … --regions …. 이 시험이 띄운 것만 PID 로
    멈춥니다."""

    def __init__(self, results, my_recipes, regions):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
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


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """부분 영역 흐름을 한 번 돌리고 본 것을 모아 돌려줍니다. 이 파일의 시험이 모두 이 결과를 봅니다."""
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("부분 영역 흐름 (합성)"))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.abspath(keep) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    spec = importlib.util.spec_from_file_location("plantimg_phase6_scenes_e2e", SCENES_PY)
    scenes_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scenes_mod)
    truth = scenes_mod.make(base)
    folder = os.path.dirname(truth["color"]["path"])
    before = _folder_state(folder)
    results = os.path.join(base, "결과 (부분 영역)")
    my_recipes = os.path.join(base, "내 레시피 (시험)")
    regions = os.path.join(base, "영역")
    os.makedirs(my_recipes, exist_ok=True)
    server = PartsServer(results, my_recipes, regions)
    try:
        color, draw, stem = truth["color"], truth["draw"], truth["stem"]
        config = {"url": server.url,
                  "color": {"path": color["path"], "categories": color["names"], "points": color["points"],
                            "grains": color["grains"]},
                  "draw": {"path": draw["path"], "categories": ["배경", "배유"], "points": draw["points"],
                           "grains": draw["grains"], "rects": draw["rects"]},
                  "stem": {"path": stem["path"], "categories": ["배경", "조직"], "extra": EXTRA_CATEGORY,
                           "points": stem["points"]},
                  "shots": os.path.join(out_dir, "shots") if keep else None}
        config_path = os.path.join(out_dir, "parts_config.json")
        report_path = os.path.join(out_dir, "parts_report.json")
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
    return {"report": report, "steps": report["steps"], "truth": truth, "seconds": seconds, "results": results,
            "regions": regions, "node_exit": done.returncode, "node_stderr": done.stderr.decode("utf-8", "replace"),
            "before": before, "after": _folder_state(folder), "draw_rgb": read_image(draw["path"]),
            "server_lines": server.lines}


def step(run, name):
    """그 단계에서 본 것. 흐름이 그 단계까지 가지 못했으면 멈춘 곳과 까닭을 보이며 실패합니다."""
    if name not in run["steps"]:
        pytest.fail("흐름이 '%s' 단계까지 가지 못했습니다. 멈춘 곳: %s\n%s"
                    % (name, json.dumps(run["report"]["error"], ensure_ascii=False, indent=1), run["node_stderr"]))
    return run["steps"][name]


def match(rows, grains):
    """결과 행과 정답 낟알을 경계 상자 가운데 ↔ 정답 가운데로 짝짓습니다."""
    out = []
    for g in grains:
        cx, cy = g["center"]
        best = min(rows, key=lambda r: (r["bbox"][0] + r["bbox"][2] / 2.0 - cx) ** 2
                   + (r["bbox"][1] + r["bbox"][3] / 2.0 - cy) ** 2)
        out.append((best, g))
    return out


def inside_polygon(points, shape):
    """픽셀 가운데 (c + 0.5, r + 0.5) 가 다각형 안(짝홀 규칙)인 픽셀의 마스크. 구현과 따로 쓴 기준 계산입니다."""
    h, w = shape
    ys, xs = np.mgrid[0:h, 0:w]
    px = xs + 0.5
    py = ys + 0.5
    inside = np.zeros(shape, dtype=bool)
    n = len(points)
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        if y1 == y2:
            continue
        crosses = (py >= min(y1, y2)) & (py < max(y1, y2))
        x_at = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
        inside ^= crosses & (px < x_at)
    return inside


def grain_masks(rgb, background_point):
    """'배 낟알(그리기)' 사진에서 배경색과 다른 픽셀을 이어 낟알 마스크를 찾습니다(깨끗한 판)."""
    x, y = int(background_point[0]), int(background_point[1])
    bg = rgb[y, x].astype(int)
    fg = np.abs(rgb.astype(int) - bg).sum(axis=2) > 30
    labels, _ = ndimage.label(fg)
    return labels


def parts_texts(view):
    """부분 영역 칸에 보이는 글(도움말 빼고)"""
    return " ".join([view["guide"], view["lumenNote"], view["drawHint"], view["fileNote"], view["error"],
                     view["brush"]["note"], view["selected"]])


# ---------------------------------------------------------------------------
# 흐름 전체
# ---------------------------------------------------------------------------

def test_흐름이_끝까지_가고_실패한_요청이_없다(run):
    report = run["report"]
    assert report["error"] is None, json.dumps(report["error"], ensure_ascii=False, indent=1) + run["node_stderr"]
    assert report["done"] == ["parts"] and run["node_exit"] == 0
    watch = report["watch"]["parts"]
    assert watch["external"] == [] and watch["noToken"] == [] and watch["unexpected"] == [], watch
    # 409(version_conflict 등)·400 이 하나도 없습니다(되돌리기를 미루고 다각형을 차례로 보냄, C-07)
    assert report["requests"]["failed"] == [], report["requests"]
    assert run["before"] == run["after"], "원본 사진 폴더가 바뀌었습니다"


def test_레시피_목록에_둘이_더해지고_목록_칸_안에_다_보인다(run):
    recipes = step(run, "a_opened") and step(run, "a_recipe")["recipes"]
    base = [r["name"] for r in recipes if r["group"] == "기본"]
    assert base == BASE_RECIPES
    assert all(r["inView"] for r in recipes), recipes


# -- A. 배 색으로 ---------------------------------------------------------------------

def test_색으로_배면적비가_정답과_같다(run):
    a = step(run, "a_analyzed")
    rows = a["api"]["result"]["rows"]
    view = a["parts"]
    assert [h["name"] for h in view["heads"]][-3:] == ["배면적비", "배/배유 면적비", "주의"]
    assert [h["unit"] for h in view["heads"]][-3:-1] == ["%", "%"]
    pairs = match(rows, run["truth"]["color"]["grains"])
    assert len({r["label"] for r, _ in pairs}) == 3
    for row, g in pairs:
        assert abs(row["values"]["part:embryo_pct"] - g["embryo_pct"]) < EXACT, (row["label"], g)
        assert abs(row["values"]["part:embryo_rest_pct"] - g["rest_pct"]) < EXACT, (row["label"], g)
        cells = view["rows"][str(row["label"])]
        assert cells["배면적비"]["text"] == "%.2f" % g["embryo_pct"]
        assert cells["배/배유 면적비"]["text"] == "%.2f" % g["rest_pct"]
        assert not cells["배면적비"]["clipped"] and not cells["배/배유 면적비"]["clipped"]
        assert row["part"]["has_part"] and row["part"]["pieces"] == 1
    assert view["tableCompact"]
    assert "평균 배면적비" in view["summary"]
    assert view["guide"] == TEXT_GUIDE_COLOR and view["source"] == "color" and not view["drawToolsShown"]


def test_색으로_배_윤곽이_틸블루로_칠해진다(run):
    a = step(run, "a_analyzed")
    samples = list(run["truth"]["color"]["points"].values())
    seen = 0
    for label, item in a["regionPixels"].items():
        x, y = item["at"]
        if min((x - p[0]) ** 2 + (y - p[1]) ** 2 for p in samples) < 12 ** 2:
            continue                          # 표본 점 표시가 가리는 자리는 보지 않습니다
        r, g, b, alpha = item["px"]
        assert alpha > 0 and b > r and g > r, (label, item)
        seen += 1
    assert seen >= 2


def test_도움말과_고른_물체_칸(run):
    sel = step(run, "a_selected")["parts"]
    assert sel["helpSummary"] == "면적비와 무게비"
    assert sel["helpText"] == TEXT_HELP
    assert "부분 영역" in sel["selected"] and "배면적비" in sel["selected"] and "배 길이(Feret)" in sel["selected"]
    for name in ("a_recipe", "a_analyzed", "a_selected"):
        assert "배 비율" not in parts_texts(step(run, name)["parts"])     # '배 비율'은 도움말의 문헌 인용에만


def test_디자인_감사에_문제가_없다(run):
    for name in ("a_analyzed", "a_selected", "a_narrow", "c_analyzed"):
        assert step(run, name)["problems"] == [], (name, step(run, name)["problems"])


# -- B·G. 직접 그리기 -------------------------------------------------------------------

def test_분석_전에_직접_그리기를_고르면_배_표본_없이_분석된다(run):
    g = step(run, "g_source_draw")
    assert g["parts"]["source"] == "draw" and g["parts"]["state"]["source"] == "draw"
    assert "배" not in g["parts"]["samplesMissing"]
    assert g["parts"]["guide"] == TEXT_GUIDE_NOT_ANALYZED
    assert g["parts"]["drawHint"] == TEXT_DRAW_HINT
    assert g["parts"]["drawButton"]["disabled"]
    picked = step(run, "g_picked")["parts"]
    assert picked["samplesMissing"] == [] and not picked["analyzeDisabled"]
    analyzed = step(run, "b_analyzed")
    samples = {c["name"]: c for c in analyzed["api"]["info"]["settings"]["samples"]}
    assert samples["배"]["points"] == []                                # '배' 표본 없이 분석했습니다
    assert analyzed["api"]["info"]["status"] == "analyzed"
    assert analyzed["parts"]["guide"].startswith(TEXT_GUIDE_DRAW)


def test_붓_단추는_꺼져_있고_안내와_이어진다(run):
    view = step(run, "b_draw_on")["parts"]
    assert view["brush"] == {"disabled": True, "describedby": "region-brush-note", "note": TEXT_BRUSH,
                             "noteShown": True}
    assert view["sourceRole"] == "radiogroup"
    assert [r[:3] for r in view["sourceRadios"]] == [["radio", "color", "색으로"], ["radio", "draw", "직접 그리기"]]
    assert view["drawButton"]["pressed"] == "true" and view["state"]["drawing"]


def test_그리기_걸음(run):
    st = lambda name: step(run, name)["parts"]["state"]       # noqa: E731
    assert st("b_four_points")["draftPoints"] == 4
    assert st("b_closed_repeat")["regions"] == 1 and st("b_closed_repeat")["draftPoints"] == 0
    assert st("b_closed_repeat")["drawing"]                    # 닫은 뒤에도 그리기는 켠 채
    assert st("b_draft3")["draftPoints"] == 3
    assert st("b_closed_enter")["regions"] == 2
    assert st("b_escape")["draftPoints"] == 0 and st("b_escape")["drawing"] and st("b_escape")["regions"] == 2
    ctrlz = step(run, "b_ctrlz_point")
    assert ctrlz["parts"]["state"]["draftPoints"] == 2 and ctrlz["requests"]["undo"] == 0
    assert st("b_three")["regions"] == 3
    assert st("b_undo")["regions"] == 2 and st("b_redo")["regions"] == 3
    empty = step(run, "b_selected_empty")["parts"]
    assert TEXT_NO_REGION in empty["selected"]
    assert st("b_clear_selected")["regions"] == 2
    assert TEXT_NO_REGION in step(run, "b_clear_selected")["parts"]["selected"]
    assert st("b_clear_undone")["regions"] == 3
    assert TEXT_NO_REGION not in step(run, "b_clear_undone")["parts"]["selected"]


def _check_drawn_values(run, name):
    s = step(run, name)
    result = s["api"]["result"]
    rgb = run["draw_rgb"]
    labels = grain_masks(rgb, run["truth"]["draw"]["points"]["배경"])
    shape = rgb.shape[:2]
    by_owner = {}
    for region in result["parts"]["regions"]:
        by_owner.setdefault(region["object"], []).append(region["points"])
    assert None not in by_owner
    checked = 0
    for row in result["rows"]:
        cx = int(row["bbox"][0] + row["bbox"][2] / 2.0)
        cy = int(row["bbox"][1] + row["bbox"][3] / 2.0)
        grain = labels == labels[cy, cx]
        obj = int(grain.sum())
        assert obj in [g["grain_px"] for g in run["truth"]["draw"]["grains"]]
        cell = s["parts"]["rows"][str(row["label"])]["배면적비"]["text"]
        if row["label"] not in by_owner:
            assert row["values"]["part:embryo_pct"] is None and cell == "–"
            continue
        union = np.zeros(shape, dtype=bool)
        for points in by_owner[row["label"]]:
            union |= inside_polygon(points, shape)
        e = int((union & grain).sum())
        assert abs(row["values"]["part:embryo_pct"] - 100.0 * e / obj) < EXACT, (name, row["label"])
        assert abs(row["values"]["part:embryo_rest_pct"] - 100.0 * e / (obj - e)) < EXACT, (name, row["label"])
        assert cell == "%.2f" % (100.0 * e / obj)
        checked += 1
    return checked


def test_그린_영역의_값이_꼭짓점으로_다시_센_값과_같다(run):
    assert _check_drawn_values(run, "b_closed_repeat") == 1
    assert _check_drawn_values(run, "b_closed_enter") == 2
    assert _check_drawn_values(run, "b_three") == 3
    assert _check_drawn_values(run, "b_undo") == 2               # 되돌린 뒤 표 값이 바뀝니다
    assert _check_drawn_values(run, "f_composing") == 3


# -- F. 순서 -------------------------------------------------------------------------

def test_닫은_직후의_되돌리기는_답_뒤에_한_번(run):
    f = step(run, "f_undo_after_close")
    assert f["during"]["parts"]["draining"] or "regions" in f["during"]["busy"]
    assert f["requests"]["regions"] == 1 and f["requests"]["undo"] == 1 and f["requests"]["failed"] == []
    assert f["parts"]["state"]["regions"] == 3 and f["parts"]["error"] == ""


def test_빠르게_닫은_다각형_셋이_모두_들어간다(run):
    f = step(run, "f_three_fast")
    assert max(q["queued"] for q in f["queued"]) >= 1              # 앞 답을 기다리는 동안 대기열로 갔습니다
    assert f["requests"]["regions"] == 3 and f["requests"]["failed"] == []
    assert f["parts"]["state"]["regions"] == 6


def test_내보내는_동안_꼭짓점이_남고_끝난_뒤_닫힌다(run):
    f = step(run, "f_export_draft")
    assert f["locked"]["state"]["draftPoints"] == 3 and f["locked"]["guide"] == TEXT_EXPORT_LOCKED
    assert f["afterExport"]["state"]["draftPoints"] == 3
    assert f["parts"]["state"]["regions"] == 7 and f["parts"]["guide"] != TEXT_EXPORT_LOCKED
    assert f["requests"]["failed"] == []


def test_한글_조합_중의_Enter_는_닫지_않는다(run):
    f = step(run, "f_composing")
    assert f["composing"]["state"]["draftPoints"] == 3 and f["composing"]["state"]["regions"] == 7
    assert not f["parts"]["state"]["drawing"]


# -- C. 줄기 단면 ---------------------------------------------------------------------

def test_줄기_단면_강면적비가_정답과_같다(run):
    c = step(run, "c_analyzed")
    view = c["parts"]
    rows = c["api"]["result"]["rows"]
    assert len(rows) == 1
    truth = run["truth"]["stem"]
    assert abs(rows[0]["values"]["part:lumen_pct"] - truth["lumen_pct"]) < EXACT
    cells = view["rows"]["1"]
    assert cells["강면적비"]["text"] == "%.2f" % truth["lumen_pct"] == "38.70"
    assert cells["등가 벽 두께"]["text"] not in ("", "–")
    assert [h["name"] for h in view["heads"]][-3:] == ["강면적비", "등가 벽 두께", "주의"]
    assert view["lumenNote"] == TEXT_LUMEN_NOTE and view["helpText"] == TEXT_LUMEN_HELP
    assert not view["embryoShown"] and not view["drawToolsShown"]
    assert EXTRA_CATEGORY + " 비율" in [h["name"] for h in view["heads"]]
    for label, item in c["regionPixels"].items():
        r, g, b, alpha = item["px"]
        assert alpha > 0 and b > r and g > r, (label, item)


# -- D·E. 내보내기와 종자 형태 ----------------------------------------------------------

def test_내보낸_CSV_의_부분_영역_열과_영역_파일(run):
    d = step(run, "d_exported")
    last = d["lastExport"]
    folder = last["folder"]
    with open(os.path.join(folder, "개체별_결과.csv"), encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    by_image = {}
    for r in rows:
        by_image.setdefault(r["영상 이름"], []).append(r)
    assert set(by_image) == {"배 낟알(색).png", "배 낟알(그리기).png", "줄기 단면.png"}
    color_rows = step(run, "a_analyzed")["api"]["result"]["rows"]
    for r in by_image["배 낟알(색).png"]:
        api = next(x for x in color_rows if x["label"] == int(r["물체 번호"]))
        assert abs(float(r["배면적비_%"]) - api["values"]["part:embryo_pct"]) < EXACT
        assert r["강면적비_%"] == ""
    stem = by_image["줄기 단면.png"][0]
    assert abs(float(stem["강면적비_%"]) - run["truth"]["stem"]["lumen_pct"]) < EXACT
    assert stem["배면적비_%"] == ""
    region_files = [name for name in last["files"] if name.startswith("영역/")]
    assert len(region_files) == 1 and region_files[0].startswith("영역/배 낟알(그리기).png")
    assert os.path.isfile(os.path.join(folder, region_files[0]))
    # 앱의 영역 폴더(--regions)에도 그 사진의 영역 파일이 있고 영역 7개가 들어 있습니다
    saved = glob.glob(os.path.join(run["regions"], "*.json"))
    assert len(saved) == 1 and os.path.basename(saved[0]).startswith("배 낟알(그리기).png")
    with open(saved[0], encoding="utf-8") as f:
        assert len(json.load(f)["regions"]) == 7


def test_종자_형태로_바꾸면_부분_영역_칸이_숨는다(run):
    e = step(run, "e_seed_shape")
    assert not e["parts"]["boxShown"]
    assert not any(h["name"] in ("강면적비", "배면적비") for h in e["parts"]["heads"])
    assert e["requests"]["failed"] == []
