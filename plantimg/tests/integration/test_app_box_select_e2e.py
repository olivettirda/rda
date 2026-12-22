"""사각형 고르기(Phase 10 P10-5) 흐름 시험: 실제 서버와 실제 브라우저로 Shift+끌기와 [사각형 고르기] 단추를 봅니다.

본 것
    - Shift+끌기: 사각형 안에 경계 상자가 다 든 물체만, 지금 고른 것에 더해 고릅니다. 테두리에 걸친 물체는 고르지 않습니다.
      끄는 동안 사각형이 사진 위에 그려지고(틸블루 선과 바깥 흰 선, 채우지 않음), 떼면 지워집니다. 사진은 움직이지 않습니다.
    - 누르기 문턱 안의 Shift+누르기는 지금처럼 더하기입니다.
    - 물체가 다 든 것이 없는 사각형은 고른 것을 바꾸지 않고 잠깐 알림을 띄웁니다.
    - [사각형 고르기]를 켜면 그냥 끌기(마우스·터치)로 고릅니다. 끄는 중의 Esc 는 그 사각형만 버리고, 다시 Esc 로 끕니다.
      끈 뒤 그냥 끌기는 사진을 옮깁니다.
    - 고른 것은 표 줄 강조·'고른 물체' 칸·표 위 개수와 같고, Delete 로 빼고 Ctrl+Z 로 되살립니다. 내가 먼저 뺀 물체도
      사각형 안이면 고르며, [빼기]·Delete 는 그 가운데 빼지 않은 것만 뺍니다.
    - 확대·이동한 자리에서 셈합니다(1.5배로 확대하고 화살표로 옮긴 뒤).
    - 켠 채 다시 분석하거나 사진을 바꾸면 꺼집니다. 분석하지 않은 사진에서는 단추를 누를 수 없습니다.
    - 1100 px 창에서는 아이콘만 남고 사진 보기 도구 줄은 한 줄입니다.

하는 일
    1) 어두운 바탕에 밝은 타원 낟알 24개(4줄 × 6칸, 칸 가운데, 가로로 누움)를 그린 합성 사진 둘을 만듭니다(실제 사진이
       아닙니다. plantimg.api.write_image 로 쓰고 600 dpi 해상도 청크를 넣음).
    2) 화면 서버를 띄웁니다(이 시험이 띄운 것만 PID 로 멈춤).
    3) node 로 tools/phase10_box_e2e.js 를 돌려 본 것을 JSON 으로 받고, 기대값은 이 파일에서 결과의 경계 상자로 셈합니다.
node·Playwright 가 없으면 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다.
보고 JSON 을 남기려면 PLANTIMG_E2E_KEEP 에 폴더를 주십시오.
"""

import importlib.util
import json
import os
import subprocess

import cv2
import numpy as np
import pytest

from plantimg.api import write_image
from tests.integration.test_app_e2e import _no_browser, _node_env
from tests.integration.test_app_parts_e2e import PartsServer

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E2E_JS = os.path.join(ROOT, "tools", "phase10_box_e2e.js")
NODE_TIMEOUT = 420

FIRST = "낟알 격자 (1).png"
SECOND = "낟알 격자 (2).png"
ROWS, COLS = 4, 6
CELL_W, CELL_H = 120, 100
SEMI = (36, 16)                     # 타원 반지름(가로, 세로) px
BACKGROUND = 28
GRAIN = (236, 226, 196)
ZOOM = 1.5
GUARD = 3                           # 사각형 변과 경계 상자 변 사이에 둘 최소 거리(사진 px). 이보다 가까우면 시험이 모호합니다

# 사진 좌표. G(r, c) 낟알의 가운데는 (60 + 120c, 50 + 100r) 입니다.
POINTS = {"x": [300, 150],          # G(1,2): 먼저 뺄 물체(내가 뺀 물체가 사각형 안에 들 때)
          "a": [540, 250],          # G(2,4): 처음 그냥 눌러 고를 물체
          "e": [180, 250]}          # G(2,1): Shift+누르기로 더할 물체
RECTS = {"r1": [[410, 190], [130, 112]],      # Shift+끌기(오른쪽 아래 → 왼쪽 위): G(1,1)·G(1,2) 다 들고 G(1,3) 걸침
         "empty": [[225, 180], [255, 225]],   # 낟알 사이 빈 곳
         "r2": [[250, 220], [470, 282]],      # 단추 켜고 그냥 끌기: G(2,2)·G(2,3)
         "r3": [[490, 120], [600, 185]],      # 터치로 끌기: G(1,4)
         "esc": [[370, 125], [470, 180]],     # 끄는 중 Esc: G(1,3) 이 다 들지만 버리므로 고르지 않아야 함
         "pan": [[200, 190], [230, 205]]}     # 끈 뒤 그냥 끌기(이동. 사진 가장자리에 막히지 않을 만큼 조금)
EDGE = [270, 112]                   # r1 위 변(낟알 줄 사이 바탕)
INSIDE = [240, 150]                 # r1 안의 바탕(G(1,1)과 G(1,2) 사이)
ESC_EDGE = [420, 125]               # esc 사각형 위 변

TEXT_BOX_ON = "사각형 고르기를 켰습니다. 사진에서 끌면 사각형 안에 다 들어간 물체를 더 고릅니다. Esc를 누르면 끕니다."
TEXT_BOX_OFF = "사각형 고르기를 껐습니다."
TEXT_BOX_EMPTY = "사각형 안에 다 들어간 물체가 없습니다. 물체 전체가 들어가게 그려 주십시오."


def text_picked(n, total):
    return "사각형 안의 물체 %d개를 골랐습니다. 고른 물체는 모두 %d개입니다." % (n, total)


def _tool(name):
    spec = importlib.util.spec_from_file_location("plantimg_p10_" + name, os.path.join(ROOT, "tools", name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def grid_photo(shift=0):
    """4줄 × 6칸의 칸 가운데에 가로로 누운 타원 낟알. shift 는 둘째 사진을 조금 다르게 하려고 낟알을 옮기는 px."""
    rgb = np.full((ROWS * CELL_H, COLS * CELL_W, 3), BACKGROUND, np.uint8)
    for r in range(ROWS):
        for c in range(COLS):
            center = (60 + CELL_W * c + shift, 50 + CELL_H * r)
            cv2.ellipse(rgb, center, SEMI, 0, 0, 360, GRAIN, thickness=-1, lineType=cv2.LINE_8)
    return rgb


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("사각형 고르기 (합성)"))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.abspath(keep) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    folder = os.path.join(base, "낟알 [격자] 사진")
    os.makedirs(folder)
    scenes = _tool("phase7_scenes")
    for name, shift in ((FIRST, 0), (SECOND, 4)):
        path = os.path.join(folder, name)
        write_image(path, grid_photo(shift))
        scenes.add_png_dpi(path, 600)
    results = os.path.join(base, "결과")
    my_recipes = os.path.join(base, "내 레시피")
    regions = os.path.join(base, "영역 (시험)", "영역")
    os.makedirs(my_recipes)
    server = PartsServer(results, my_recipes, regions)
    try:
        config = {"url": server.url, "folder": folder, "first": FIRST, "second": SECOND, "zoom": ZOOM,
                  "points": POINTS, "rects": RECTS, "edge": EDGE, "inside": INSIDE, "escEdge": ESC_EDGE}
        config_path = os.path.join(out_dir, "box_config.json")
        report_path = os.path.join(out_dir, "box_report.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=1)
        if os.path.exists(report_path):
            os.remove(report_path)
        done = subprocess.run([node, E2E_JS, "--config", config_path, "--report", report_path], cwd=ROOT, env=env,
                              capture_output=True, timeout=NODE_TIMEOUT)
        assert os.path.isfile(report_path), "보고 파일이 없습니다: %s" % done.stderr.decode("utf-8", "replace")
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
    finally:
        server.stop()
    return {"report": report, "steps": report["steps"], "node_exit": done.returncode,
            "node_stderr": done.stderr.decode("utf-8", "replace")}


def step(run, name):
    if name not in run["steps"]:
        pytest.fail("흐름이 '%s' 걸음까지 가지 못했습니다. 멈춘 곳: %s\n%s"
                    % (name, run["report"]["error"], run["node_stderr"]))
    return run["steps"][name]


# ---------------------------------------------------------------------------
# 기대값: 서버 결과의 경계 상자 [x, y, w, h](픽셀 모서리 좌표, 오른쪽·아래 끝은 x + w, y + h)로 따로 셈합니다
# ---------------------------------------------------------------------------

def rows_of(run):
    return step(run, "analyzed")["result"]["rows"]


def label_at(run, point):
    found = [r["label"] for r in rows_of(run)
             if r["bbox"][0] <= point[0] < r["bbox"][0] + r["bbox"][2]
             and r["bbox"][1] <= point[1] < r["bbox"][1] + r["bbox"][3]]
    assert len(found) == 1, (point, found)
    return found[0]


def norm(rect):
    (x0, y0), (x1, y1) = rect
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def inside(run, rect):
    rx0, ry0, rx1, ry1 = norm(rect)
    return {r["label"] for r in rows_of(run)
            if r["bbox"][0] >= rx0 and r["bbox"][0] + r["bbox"][2] <= rx1
            and r["bbox"][1] >= ry0 and r["bbox"][1] + r["bbox"][3] <= ry1}


def straddling(run, rect):
    """사각형과 겹치지만 다 들지 않는 물체"""
    rx0, ry0, rx1, ry1 = norm(rect)
    out = set()
    for r in rows_of(run):
        x0, y0, w, h = r["bbox"]
        overlaps = x0 < rx1 and x0 + w > rx0 and y0 < ry1 and y0 + h > ry0
        if overlaps and r["label"] not in inside(run, rect):
            out.add(r["label"])
    return out


def selected_after(run, name):
    return set(step(run, name)["selection"])


def color_of(token):
    token = token.strip().lstrip("#")
    return tuple(int(token[i:i + 2], 16) for i in (0, 2, 4))


def near(px, rgb, tol=3):
    return px[3] == 255 and all(abs(px[i] - rgb[i]) <= tol for i in range(3))


# ---------------------------------------------------------------------------
# 시험
# ---------------------------------------------------------------------------

def test_흐름이_끝까지_돌고_콘솔_오류가_없음(run):
    assert run["report"]["error"] is None, (run["report"]["error"], run["node_stderr"])
    watch = run["report"]["watch"]
    assert watch["unexpected"] == [], watch["unexpected"]
    assert watch["external"] == [], "인터넷 없이 돌아야 합니다: %s" % watch["external"]


def test_장면이_모호하지_않음(run):
    # 낟알 24개가 모두 결과에 있고, 쓰는 사각형의 변이 어느 경계 상자 변과도 GUARD px 보다 가깝지 않습니다.
    rows = rows_of(run)
    assert len(rows) == ROWS * COLS
    for name, rect in RECTS.items():
        rx0, ry0, rx1, ry1 = norm(rect)
        for r in rows:
            x0, y0, w, h = r["bbox"]
            for edge in (rx0, rx1):
                for side in (x0, x0 + w):
                    assert abs(edge - side) >= GUARD or not (y0 < ry1 and y0 + h > ry0), (name, r)
            for edge in (ry0, ry1):
                for side in (y0, y0 + h):
                    assert abs(edge - side) >= GUARD or not (x0 < rx1 and x0 + w > rx0), (name, r)
    # 확대·이동한 화면에 모든 자리가 보입니다(보이지 않는 곳을 끌면 시험이 뜻이 없음)
    view = step(run, "zoomed")["view"]
    assert abs(view["zoom"] - ZOOM) < 1e-6 and view["x"] > 0 and view["y"] > 0, view
    vx0, vy0 = view["x"], view["y"]
    vx1, vy1 = vx0 + view["width"] / view["zoom"], vy0 + view["height"] / view["zoom"]
    spots = list(POINTS.values()) + [EDGE, INSIDE, ESC_EDGE] + [p for rect in RECTS.values() for p in rect]
    for p in spots:
        assert vx0 + 2 <= p[0] <= vx1 - 2 and vy0 + 2 <= p[1] <= vy1 - 2, (p, view)


def test_분석_전에는_단추를_누를_수_없고_분석하면_누를_수_있음(run):
    opened = step(run, "opened")
    assert opened["disabled"] is True and opened["pressed"] == "false" and opened["boxSelect"] is False
    analyzed = step(run, "analyzed")
    assert analyzed["disabled"] is False and analyzed["pressed"] == "false" and analyzed["mode"] == "pan"
    assert analyzed["buttonName"] == "사각형 고르기"
    assert analyzed["buttonTitle"].endswith("Esc를 누르면 끕니다.")
    # 1440 px 창에서는 아이콘과 글이 함께 보입니다
    assert analyzed["textShown"] is True and analyzed["buttonWidth"] > 32


def test_Shift_끌기는_사각형_안에_다_든_물체만_더함(run):
    x, a = label_at(run, POINTS["x"]), label_at(run, POINTS["a"])
    assert selected_after(run, "clickA") == {a}
    boxed = inside(run, RECTS["r1"])
    assert len(boxed) == 2 and x in boxed, boxed                  # 장면 확인: 두 낟알, 그 하나는 먼저 뺀 X
    cut = straddling(run, RECTS["r1"])
    assert len(cut) == 1, cut                                     # 장면 확인: 테두리에 걸친 낟알 하나
    after = step(run, "shiftDrag")
    assert set(after["selection"]) == {a} | boxed                 # 있던 고름 A 에 더함
    assert not (set(after["selection"]) & cut), "테두리에 걸친 물체는 고르지 않습니다"
    assert after["view"] == after["viewBefore"], "Shift+끌기로 사진이 움직이지 않습니다"
    assert after["during"]["mode"] == "pan"                       # 단추를 켜지 않은 보통 방식에서
    assert after["boxSelect"] is False
    assert after["live"] == text_picked(2, 3)


def test_내가_뺀_물체도_사각형_안이면_고름(run):
    x = label_at(run, POINTS["x"])
    excluded = {r["label"] for r in step(run, "excludedX")["result"]["rows"] if r["user_excluded"]}
    assert excluded == {x}
    assert x in selected_after(run, "shiftDrag")
    after = step(run, "shiftDrag")
    assert after["excludeEnabled"] is True and after["includeEnabled"] is True     # 섞인 고름: 둘 다 누를 수 있음


def test_고른_것이_표_칸_개수와_같음(run):
    for name in ("clickA", "shiftDrag", "shiftClick", "emptyBox", "plainDragOn", "touchDrag", "escDuringDrag",
                 "escOff", "panAfterOff"):
        s = step(run, name)
        assert s["ariaSelected"] == sorted(s["selection"]), name
        assert s["viewerSelection"] == sorted(s["selection"]), name
        n = len(s["selection"])
        assert ("고른 물체 %d개" % n) in s["tableCount"], (name, s["tableCount"])
        assert ("물체 %d개를 골랐습니다." % n) in s["selectedText"] if n > 1 else True, (name, s["selectedText"])


def test_사각형이_끄는_동안만_그려짐(run):
    tokens = run["report"]["tokens"]
    teal, white = color_of(tokens["selected"]), color_of(tokens["outer"])
    assert teal == (0x01, 0x7F, 0x97) and white == (0xFF, 0xFF, 0xFF)
    during = step(run, "shiftDrag")["during"]
    strip = during["edge"]
    assert any(near(px, teal) for px in strip), strip
    assert any(near(px, white) for px in strip), strip
    # 테두리 줄에는 투명·틸블루·흰색만(흐린 반투명 픽셀 없음)
    for px in strip:
        assert px[3] == 0 or near(px, teal) or near(px, white), strip
    # 틸블루 바깥 양쪽에 흰 선: 위에서 아래로 흰 → 틸블루 → 흰
    kinds = ["t" if near(px, teal) else "w" if near(px, white) else "." for px in strip]
    line = "".join(kinds).strip(".")
    assert line.startswith("w") and line.endswith("w") and "t" in line and "." not in line, line
    assert all(px[3] == 0 for px in during["inside"]), "사각형 안은 채우지 않습니다"
    assert all(px[3] == 0 for px in step(run, "shiftDrag")["edgeAfter"]), "떼면 사각형은 지워집니다"


def test_Shift_누르기는_지금처럼_더하기(run):
    e = label_at(run, POINTS["e"])
    s = step(run, "shiftClick")
    assert set(s["selection"]) == selected_after(run, "shiftDrag") | {e}
    assert s["view"] == s["viewBefore"]


def test_다_든_물체가_없으면_고른_것은_그대로이고_알림(run):
    assert inside(run, RECTS["empty"]) == set()
    s = step(run, "emptyBox")
    assert set(s["selection"]) == selected_after(run, "shiftClick")
    assert s["toast"] == TEXT_BOX_EMPTY


def test_단추를_켜면_그냥_끌기로_고름(run):
    on = step(run, "boxOn")
    assert on["pressed"] == "true" and on["boxSelect"] is True and on["mode"] == "box"
    assert on["live"] == TEXT_BOX_ON
    boxed = inside(run, RECTS["r2"])
    assert len(boxed) == 2 and not straddling(run, RECTS["r2"]), boxed
    s = step(run, "plainDragOn")
    assert set(s["selection"]) == selected_after(run, "emptyBox") | boxed
    assert s["view"] == s["viewBefore"], "켠 동안 그냥 끌기로 사진이 움직이지 않습니다"
    assert s["pressed"] == "true" and s["mode"] == "box"


def test_켠_채_터치로_끌어도_고름(run):
    s = step(run, "touchDrag")
    assert s["pointerTypes"] and set(s["pointerTypes"]) == {"touch"}, s["pointerTypes"]
    boxed = inside(run, RECTS["r3"])
    assert len(boxed) == 1, boxed
    assert set(s["selection"]) == selected_after(run, "plainDragOn") | boxed


def test_끄는_중의_Esc는_그_사각형만_버림(run):
    teal = color_of(run["report"]["tokens"]["selected"])
    s = step(run, "escDuringDrag")
    assert s["focusBeforeEsc"] == "photo-view"
    assert any(near(px, teal) for px in s["drawnEdge"]), "Esc 전에는 사각형이 그려져 있었습니다"
    assert s["boxSelectAfterEsc"] is True and s["modeAfterEsc"] == "box", "첫 Esc 는 고르기를 끄지 않습니다"
    assert inside(run, RECTS["esc"]), "장면 확인: 버린 사각형 안에 물체가 있어야 버린 것을 알 수 있음"
    assert set(s["selection"]) == selected_after(run, "touchDrag"), "버린 사각형으로는 고르지 않습니다"
    assert all(px[3] == 0 for px in s["edgeAfter"])


def test_Esc로_끄고_끈_뒤_그냥_끌기는_이동(run):
    off = step(run, "escOff")
    assert off["pressed"] == "false" and off["boxSelect"] is False and off["mode"] == "pan"
    assert off["live"] == TEXT_BOX_OFF
    assert set(off["selection"]) == selected_after(run, "touchDrag"), "끄면 고른 것은 그대로"
    pan = step(run, "panAfterOff")
    (x0, y0), (x1, y1) = RECTS["pan"]
    assert pan["view"]["x"] == pytest.approx(pan["viewBefore"]["x"] - (x1 - x0), abs=1.0)
    assert pan["view"]["y"] == pytest.approx(pan["viewBefore"]["y"] - (y1 - y0), abs=1.0)
    assert set(pan["selection"]) == set(off["selection"])


def test_Delete로_빼고_Ctrl_Z로_되살림(run):
    x = label_at(run, POINTS["x"])
    chosen = selected_after(run, "panAfterOff")
    assert x in chosen and len(chosen) == 7
    deleted = {r["label"] for r in step(run, "deleted")["result"]["rows"] if r["user_excluded"]}
    assert deleted == chosen, "고른 것 가운데 빼지 않은 것을 모두 빼고, 먼저 뺀 X 는 그대로"
    undone = {r["label"] for r in step(run, "undone")["result"]["rows"] if r["user_excluded"]}
    assert undone == {x}, "Ctrl+Z 는 방금 뺀 것만 되살립니다"


def test_켠_채_다시_분석하면_꺼짐(run):
    s = step(run, "reanalyzed")
    assert s["onBefore"]["pressed"] == "true" and s["onBefore"]["mode"] == "box"
    assert s["analyzing"]["boxSelect"] is False and s["analyzing"]["pressed"] == "false"
    assert s["analyzing"]["mode"] == "pan"
    assert s["boxSelect"] is False and s["pressed"] == "false" and s["disabled"] is False and s["mode"] == "pan"


def test_켠_채_사진을_바꾸면_꺼짐(run):
    s = step(run, "switched")
    assert s["onBefore"]["pressed"] == "true"
    assert s["boxSelect"] is False and s["pressed"] == "false" and s["mode"] == "pan"
    assert s["disabled"] is True, "분석하지 않은 사진에서는 누를 수 없습니다"
    back = step(run, "switchedBack")
    assert back["disabled"] is False and back["pressed"] == "false" and back["boxSelect"] is False


def test_1100_창에서는_아이콘만이고_도구_줄은_한_줄(run):
    s = step(run, "narrow")
    assert s["textShown"] is False and s["buttonWidth"] == 32
    assert s["toolRows"] == 1
