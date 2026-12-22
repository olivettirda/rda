"""개체 표 도구 줄: [표시로 고르기] 묶음 때문에 줄이 늘지 않는지 창 폭과 숫자 자릿수를 바꿔 훑어 봅니다(실제 서버, 실제
브라우저). Phase 10 재수정 2차(2026-12-22, 독립 재확인 R 의 남은 지적 V2-01, docs/DECISIONS.md 2026-12-22 Phase 10 재수정
2차 표).

지적: 재수정(F)은 창 폭 760~1519 px 에서 표 도구 줄을 조금 줄여 한 자리 수 단추('△ 2')로는 줄 수가 예전과 같게 했지만,
실제 스캔처럼 단추 수와 물체 수가 두세 자리이면 창 폭 약 944–972, 1264–1292(1280 포함), 1520–1533 px 띠에서 도구 줄이 한 줄
(49 px)에서 두 줄(85 px)이 되었습니다. 띠의 자리와 너비는 자릿수에 따라 달라집니다.
고친 것(app.js fitTableTools): 그리기 전에 실제로 잽니다. 지금 줄 높이가 묶음을 숨긴 예전 화면보다 높으면 한 단계씩 더
줄입니다(1: is-mark-compact, 1520 px 이상·760 px 미만에도 760~1519 px 의 줄이기를 씀, 2: is-mark-headless, 정의 머리글을 눈에서
숨김, 3: is-mark-tight, 단추의 개수를 눈에서 숨김. 숨긴 글은 화면 읽기 이름과 풍선 글에 남음). 3단계의 단추는 기호만이라
폭이 자릿수와 상관없이 일정합니다.

본 것(장면마다 700~1700 px 를 2 px 간격으로, 이웃한 두 폭의 결과가 다르면 그 사이는 1 px 간격으로)
    - 묶음이 있을 때의 높이·줄 수가 묶음을 숨긴 예전 화면보다 크지 않습니다.
    - 도구 줄 안에 잘린 글·꺾인 글·밀린 것이 없습니다. 묶음과 두 단추는 늘 보입니다.
    - 줄인 단계는 꼭 필요할 때만입니다: 한 단계 덜 줄이면 예전 화면보다 높습니다.
    - 단추의 개수는 3단계일 때만 눈에서 숨고, 이름(aria-label)에는 늘 개수가 있습니다. 정의 머리글의 화면 읽기 이름은 늘
      '길이·폭 정의'입니다.
    - 한두 자리 수('△ 2'·'△ 99')는 어느 폭에서도 개수를 숨기지 않습니다. 합성 장면 그대로('△ 2'·'싸 1', '물체 18개')는
      예전 판에서 두 줄이 되던 좁은 띠에서만 정의 머리글을 숨기고, 1520 px 이상에서는 이름과 머리글 전체가 보입니다.
장면(합성, tests/unit/object_mark_scenes.py 의 기본 장면을 분석한 뒤 화면이 받는 /result 의 행 수를 바꾼 시험용 큰 장면.
tools/phase10_fit_e2e.js 설명 참고)
    real   그대로                                   '△ 2'   '싸 1'   '물체 18개'
    d2     행 100, 두 표시 99                        '△ 99'  '싸 99'  '물체 100개'
    d3     행 1000, 두 표시 999(표 본문 숨김)         '△ 999' '싸 999' '물체 1000개'
    d3sel  d3 를 모두 고름(표 본문 숨김)              '물체 1000개 · 고른 물체 1000개'
    max    행 9999, 두 표시 999(몇 폭만, 표 본문 그대로)  '△ 999' '싸 999' '물체 9999개'
    d4     행 9999, 두 표시 9999(몇 폭만)             '△ 9999' '싸 9999' '물체 9999개'
표 본문을 숨긴 장면은 숨기기 전후로 네 폭에서 도구 줄이 같은지도 봅니다(행이 많으면 창 폭마다 표를 다시 그리는 데 오래
걸려 훑는 동안만 숨김. 재수정 3차부터 사진 보기도 함께 숨김: 사진 위 번호 글자를 다시 그리는 데도 오래 걸림).

재수정 3차(2026-12-22, 독립 재확인 R2 의 V2-01 남은 경우, docs/DECISIONS.md 2026-12-22 Phase 10 재수정 3차 표)
지적: 창 폭 700~715 px 에서 개수 글이 '다시 분석 필요 · 물체 ○○○개 · 고른 물체 ○○○개'(세 자리)처럼 길면 3단계까지 가도 표 도구 줄이
121 px(3줄)로, 묶음을 숨긴 예전 화면(85 px, 2줄)보다 한 줄 많았습니다. 좁은 창에서는 [빼기]·[되살리기] 묶음이 이미 따로 한
줄인데, 기호 단추 둘이 그 줄에 더 들어가 꺾였습니다. 위 장면들에는 앞글 '다시 분석 필요'가 없어 잡히지 않았습니다.
고친 것: 단계 둘을 더함. 4: is-mark-lift, 묶음을 정의 단추 줄 오른쪽 끝으로 올림(개수 글·[빼기]·[되살리기]는 다음 줄 오른쪽).
그 자리는 예전 화면에서 정의 머리글('길이·폭 정의')이 쓰던 폭이라 자리가 남아 수를 다시 보입니다. 5: is-mark-lift-tight,
올린 묶음의 수를 다시 숨김(기호 단추 둘의 폭이 머리글 폭보다 좁아 어느 폭에서도 줄이 늘지 않음).
더 본 것
    - stale800  실제 흐름: 행 800, 두 표시 200. 사진 레시피를 '종자 색 비율'로 바꿔 '다시 분석 필요'로 만든 뒤 Ctrl+A
                ('다시 분석 필요 · 물체 800개 · 고른 물체 800개', 표 본문 숨김. 수는 합성)
    - d4t      행 9999, 두 표시 9999 를 680~1700 px 전부(표 본문 숨김)
    - t1~t10   긴 개수 글 열 가지(앞글 '다시 분석 필요'가 든 글 여덟, 물체·고른 물체 9999개까지, LONG_TEXTS). 장면 real·d2·d3·
               d4t 를 훑을 때 폭마다 개수 칸의 글만 바꿔 넣고, 표 칸의 아래 안쪽 여백을 0 ↔ 1 px 로 바꿔(바깥 크기·폭은 그대로)
               앱의 표 칸 크기 관찰이 그 글로 다시 재게 합니다(앱 코드는 그대로). 단추 수는 그 장면의 수(한 자리 '△ 2'부터
               네 자리 '△ 9999'까지)
    - 훑는 폭은 680~1700 px 입니다. 줄 수·잘림·단계는 700 px 이상에서만 판정하고, 범위 밖 680~699 px 는 재서 적기만 합니다
      (보고 JSON 의 outside).
    - 4단계 이상이면 묶음은 정의 단추와 같은 줄의 오른쪽 끝에 있고, 개수 글과 [빼기]는 그 아랫줄입니다. 수는 3·5단계에서만
      눈에서 숨습니다.
node·Playwright 가 없으면 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다.
보고 JSON 을 남기려면 PLANTIMG_E2E_KEEP 에 폴더를 주십시오.
"""

import importlib.util
import json
import os
import subprocess

import pytest

from plantimg.api import write_image
from tests.integration.test_app_e2e import _no_browser, _node_env
from tests.integration.test_app_parts_e2e import PartsServer
from tests.unit import object_mark_scenes as S

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E2E_JS = os.path.join(ROOT, "tools", "phase10_fit_e2e.js")
NODE_TIMEOUT = 1500

FIRST = "표시 장면 (1).png"
SECOND = "물체 아홉 (2).png"
# 예전 판에서 두 줄이 되던 띠(독립 재확인 R 의 측정)와 그 둘레, 좁은 창·넓은 창의 몇 폭
SPOTS = [700, 720, 759, 760, 800, 944, 950, 958, 966, 972, 1000, 1024, 1050, 1100, 1240, 1264, 1270, 1280, 1286,
         1292, 1366, 1440, 1519, 1520, 1526, 1533, 1600, 1700]
FROM, LOW, TO = 680, 700, 1700      # 훑는 폭(LOW 보다 좁은 폭은 범위 밖이라 재서 적기만 합니다)
STALE = "다시 분석 필요 · "
# 긴 개수 글 열 가지(재수정 3차): 장면 이름 → [(이름, 개수 글)]. 그 장면의 단추 수로 폭마다 앱의 글과 이 글들로 차례로
# 바꿔 넣고 잽니다(tools/phase10_fit_e2e.js 의 texts). 'real' 은 합성 장면 그대로('△ 2'·'싸 1'), 'd4t' 는 '△ 9999'·'싸 9999'.
LONG_TEXTS = {
    "real": [("t1", STALE + "물체 9999개 · 고른 물체 9999개"), ("t2", STALE + "물체 780개 · 고른 물체 702개"),
             ("t3", STALE + "물체 9999개 · 고른 물체 1개"), ("t4", STALE + "물체 90개 · 고른 물체 90개")],
    "d2": [("t5", STALE + "물체 100개 · 고른 물체 100개")],
    "d3": [("t6", STALE + "물체 1000개 · 고른 물체 999개"), ("t7", STALE + "물체 1010개 · 고른 물체 1010개"),
           ("t8", "물체 1000개 · 고른 물체 1000개")],
    "d4t": [("t9", STALE + "물체 9999개 · 고른 물체 9999개"), ("t10", "물체 9999개 · 고른 물체 9999개")],
}
SCENARIOS = [
    {"name": "real", "rows": 0, "flagged": 0, "from": FROM, "to": TO, "step": 2},
    {"name": "d2", "rows": 100, "flagged": 99, "from": FROM, "to": TO, "step": 2},
    {"name": "d3", "rows": 1000, "flagged": 999, "hideTable": True, "from": FROM, "to": TO, "step": 2},
    {"name": "d3sel", "rows": 1000, "flagged": 999, "select": True, "hideTable": True, "from": FROM, "to": TO,
     "step": 2},
    {"name": "max", "rows": 9999, "flagged": 999, "widths": SPOTS},
    {"name": "d4", "rows": 9999, "flagged": 9999, "widths": [700, 760, 958, 1100, 1280, 1366, 1526, 1700]},
    {"name": "d4t", "rows": 9999, "flagged": 9999, "hideTable": True, "from": FROM, "to": TO, "step": 2},
    # 실제 흐름(레시피를 바꿔 '다시 분석 필요' → Ctrl+A). 레시피를 되돌리지 않으므로 마지막에 둡니다
    {"name": "stale800", "rows": 800, "flagged": 200, "stale": True, "select": True, "hideTable": True, "from": FROM,
     "to": TO, "step": 2},
]
for _sc in SCENARIOS:
    if _sc["name"] in LONG_TEXTS:
        _sc["texts"] = [{"name": n, "text": t} for n, t in LONG_TEXTS[_sc["name"]]]
WANT = {"real": ("2", "1", "물체 18개"), "d2": ("99", "99", "물체 100개"), "d3": ("999", "999", "물체 1000개"),
        "d3sel": ("999", "999", "물체 1000개 · 고른 물체 1000개"), "max": ("999", "999", "물체 9999개"),
        "d4": ("9999", "9999", "물체 9999개"), "d4t": ("9999", "9999", "물체 9999개"),
        "stale800": ("200", "200", STALE + "물체 800개 · 고른 물체 800개")}
for _base, _texts in LONG_TEXTS.items():
    WANT.update({n: WANT[_base][:2] + (t,) for n, t in _texts})
SWEPT = [s["name"] for s in SCENARIOS if "widths" not in s] + [n for ts in LONG_TEXTS.values() for n, _ in ts]
ALL = [s["name"] for s in SCENARIOS] + [n for ts in LONG_TEXTS.values() for n, _ in ts]
NAMES = {"odd": ("△", "모양 다름"), "short": ("싸", "싸라기 의심")}
ORDER = ["is-mark-compact", "is-mark-headless", "is-mark-tight", "is-mark-lift", "is-mark-lift-tight"]
COUNT_HIDDEN = (3, 5)        # 단추의 수를 눈에서 숨기는 단계(3: 묶음이 제자리, 5: 정의 줄로 올린 묶음)


def _tool(name):
    spec = importlib.util.spec_from_file_location("plantimg_p10f2_" + name, os.path.join(ROOT, "tools", name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("표 도구 줄 맞추기 (합성)"))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.abspath(keep) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    folder = os.path.join(base, "낟알 [표시] 사진")
    os.makedirs(folder)
    scenes = _tool("phase7_scenes")
    for name, rgb in ((FIRST, S.scene(S.MAIN_KINDS)), (SECOND, S.scene(S.NINE_KINDS))):
        path = os.path.join(folder, name)
        write_image(path, rgb)
        scenes.add_png_dpi(path, 600)
    results = os.path.join(base, "결과")
    my_recipes = os.path.join(base, "내 레시피")
    regions = os.path.join(base, "영역 (시험)", "영역")
    os.makedirs(my_recipes)
    server = PartsServer(results, my_recipes, regions)
    try:
        config = {"url": server.url, "folder": folder, "first": FIRST, "second": SECOND, "scenarios": SCENARIOS}
        config_path = os.path.join(out_dir, "fit_config.json")
        report_path = os.path.join(out_dir, "fit_report.json")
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
    return {"report": report, "node_exit": done.returncode, "node_stderr": done.stderr.decode("utf-8", "replace"),
            "out_dir": out_dir if keep else None}


def scenario(run, name):
    got = run["report"]["scenarios"].get(name)
    if got is None or not got["samples"]:
        pytest.fail("'%s' 장면까지 가지 못했습니다: %s\n%s" % (name, run["report"]["error"], run["node_stderr"]))
    return got


def in_range(run, name):
    """판정하는 폭(700~1700 px)의 측정만"""
    return [s for s in scenario(run, name)["samples"] if s["width"] >= LOW]


def test_흐름이_끝까지_돈다(run):
    assert run["report"]["error"] is None, run["report"]["error"]
    assert run["node_exit"] == 0, run["node_stderr"]
    watch = run["report"]["watch"]
    assert watch["external"] == [] and watch["unexpected"] == [], watch


@pytest.mark.parametrize("name", ALL)
def test_장면의_숫자_자릿수(run, name):
    info = scenario(run, name)["info"]
    odd, short, count = WANT[name]
    assert info["count"] == count, info
    assert info["group"] in ("△ %s 싸 %s" % (odd, short), "△ 싸"), info


@pytest.mark.parametrize("name", SWEPT)
def test_680_에서_1700_px_까지_2_px_간격으로_훑었다(run, name):
    widths = sorted({s["width"] for s in scenario(run, name)["samples"]})
    assert widths[0] == FROM and widths[-1] == TO
    assert max(b - a for a, b in zip(widths, widths[1:])) <= 2, "빈 폭이 없습니다"


@pytest.mark.parametrize("name", ALL)
def test_개수_글은_훑는_동안_그대로다(run, name):
    """긴 개수 글은 화면의 글만 바꿔 넣은 것이므로, 훑는 동안 앱이 글을 되돌리지 않았는지(모든 폭이 그 글로 잰 값인지) 봅니다."""
    want = WANT[name][2]
    assert {s["count"] for s in scenario(run, name)["samples"]} == {want}


def test_다시_분석_필요_장면은_실제_흐름으로_만들었다(run):
    """레시피를 '종자 색 비율'로 바꾸면 표본색이 없어 '다시 분석 필요'가 되고, 종자 형태 결과와 묶음은 남습니다. Ctrl+A 로
    모두 고르면 개수 글은 '다시 분석 필요 · 물체 800개 · 고른 물체 800개'입니다(독립 재확인 R2 의 재현과 같은 꼴. 수는 합성)."""
    info = scenario(run, "stale800")["info"]
    assert (info["status"], info["photoRecipe"], info["rows"], info["selected"]) == ("stale", "seed_color", 800, 800), info


@pytest.mark.parametrize("name", ALL)
def test_묶음이_있어도_줄_수가_예전보다_많지_않고_잘린_글자가_없다(run, name):
    bad = []
    for s in in_range(run, name):
        if s["h"] > s["h0"] + 0.5 or s["rows"] > s["rows0"]:
            bad.append((s["width"], "줄", s["rows"], s["rows0"], s["h"], s["h0"], s["level"]))
        if s["clipped"]:
            bad.append((s["width"], "잘림", s["clipped"]))
        if not (s["groupShown"] and s["odd"]["shown"] and s["short"]["shown"]):
            bad.append((s["width"], "묶음이 숨음"))
    assert bad == [], bad[:20]


@pytest.mark.parametrize("name", ALL)
def test_줄이기는_꼭_필요할_때만_한_단계씩(run, name):
    """한 단계 덜 줄이면 예전 화면보다 높습니다(줄인 단계가 꼭 필요했음). 단계는 앞 단계를 품습니다."""
    bad = []
    for s in in_range(run, name):
        if s["classes"] != ORDER[:s["level"]]:
            bad.append((s["width"], "단계", s["classes"]))
        if s["level"] and not s["hLess"] > s["h0"] + 0.5:
            bad.append((s["width"], "필요 없던 단계", s["level"], s["hLess"], s["h0"]))
    assert bad == [], bad[:20]


@pytest.mark.parametrize("name", ALL)
def test_개수는_3_5단계에서만_눈에서_숨고_이름에는_늘_있다(run, name):
    odd_n, short_n, _ = WANT[name]
    bad = []
    for s in in_range(run, name):
        hidden = s["level"] in COUNT_HIDDEN
        for key, n in (("odd", odd_n), ("short", short_n)):
            glyph, label = NAMES[key]
            b = s[key]
            if b["name"] != "%s %s개 고르기" % (label, n) or not b["glyph"]:
                bad.append((s["width"], key, b))
            if b["count"] is hidden:
                bad.append((s["width"], key, "개수", b["count"], s["level"]))
            if s["level"] >= 1 and b["label"]:
                bad.append((s["width"], key, "1단계부터 이름은 숨음", s["level"]))
            want = glyph if hidden else ("%s %s %s" % (glyph, label, n) if b["label"] else "%s %s" % (glyph, n))
            if b["text"] != want:
                bad.append((s["width"], key, b["text"], want))
        head = s["head"]
        if head["full"] != "길이·폭 정의" or head["text"] not in (("",) if s["level"] >= 2 else ("길이·폭 정의", "정의")):
            bad.append((s["width"], "머리글", head, s["level"]))
    assert bad == [], bad[:20]


@pytest.mark.parametrize("name", ALL)
def test_4단계부터_묶음은_정의_단추_줄의_오른쪽_끝이다(run, name):
    """4·5단계: 묶음은 정의 단추와 같은 줄(세로 가운데가 같음)의 오른쪽 끝(도구 줄 안쪽 끝과 1 px 안)에 있고 정의 단추와
    4 px 이상 떨어집니다. 개수 글과 [빼기]는 그 아랫줄입니다(같은 줄, 묶음보다 아래). 3단계까지는 묶음이 제자리(개수 글 앞)."""
    bad = []
    for s in in_range(run, name):
        p = s["place"]
        if s["level"] >= 4:
            if p["group"] != p["seg"] or abs(p["rightGap"]) > 1 or p["afterSeg"] < 4:
                bad.append((s["width"], s["level"], p))
            if not p["count"] == p["exclude"] > p["group"]:
                bad.append((s["width"], s["level"], "아랫줄", p))
    assert bad == [], bad[:20]


def test_좁은_창의_긴_개수_글에서는_묶음을_정의_줄로_올린다(run):
    """독립 재확인 R2 가 찾은 경우(700~715 px, '다시 분석 필요' + 세 자리 고름)에서 줄 수는 묶음을 숨긴 예전 화면과 같습니다
    (2줄). 3단계로 모자란 폭(적어도 700 px)에서는 4단계로 묶음을 정의 줄로 올리고, 수가 보이는 4단계로 충분해 5단계는 쓰지
    않습니다(합성 수 800 이라 4단계가 끝나는 폭은 R2 의 수와 1~2 px 다를 수 있음)."""
    narrow = [s for s in in_range(run, "stale800") if s["width"] <= 715]
    assert narrow and all(s["level"] >= 3 and s["rows"] == s["rows0"] == 2 for s in narrow), \
        [(s["width"], s["level"], s["rows"], s["rows0"]) for s in narrow]
    assert narrow[0]["width"] == LOW and narrow[0]["level"] == 4, narrow[0]
    assert all(s["level"] <= 4 for s in narrow), "수가 보이는 4단계로 충분합니다"


def test_범위_밖_680_699_px_도_재서_적는다(run):
    """범위 밖(680~699 px)은 판정하지 않고 재서 적기만 합니다(보고 JSON 의 outside: 장면마다 예전보다 줄이 많은 폭 목록)."""
    outside = {}
    for name in SWEPT:
        samples = [s for s in scenario(run, name)["samples"] if s["width"] < LOW]
        assert {s["width"] for s in samples} >= set(range(FROM, LOW, 2)), name
        outside[name] = [[s["width"], s["level"], s["rows"], s["rows0"]] for s in samples
                         if s["h"] > s["h0"] + 0.5 or s["rows"] > s["rows0"] or s["clipped"]]
    run["report"]["outside"] = outside
    if run.get("out_dir"):
        with open(os.path.join(run["out_dir"], "fit_outside.json"), "w", encoding="utf-8") as f:
            json.dump(outside, f, ensure_ascii=False, indent=1)


def test_한_두_자리_수는_개수를_숨기지_않고_넓은_창에서는_이름이_보인다(run):
    """합성 장면 그대로('△ 2'·'싸 1')와 두 자리 수('△ 99')는 어느 폭에서도 개수를 숨기지 않습니다(3단계 없음).
    한 자리 수는 거의 모든 폭에서 예전 화면 약속(760~1519 px 의 줄이기, 1520 px 이상의 이름) 그대로이고(0단계), 예전
    판에서 두 줄이 되던 좁은 띠(약 944~946, 1264~1266 px)에서만 정의 머리글을 숨깁니다(2단계)."""
    for name in ("real", "d2"):
        levels = {s["width"]: s["level"] for s in in_range(run, name)}
        assert max(levels.values()) <= 2, (name, sorted(w for w, lv in levels.items() if lv > 2))
    real = in_range(run, "real")
    changed = [s["width"] for s in real if s["level"]]
    assert len(changed) <= 0.05 * len(real), changed
    wide = [s for s in real if s["width"] >= 1520]
    assert wide and all(s["level"] == 0 and s["odd"]["label"] and s["head"]["text"] == "길이·폭 정의" for s in wide), \
        "1520 px 이상에서는 이름과 머리글 전체가 보입니다"


@pytest.mark.parametrize("name", [s["name"] for s in SCENARIOS if s.get("hideTable")])
def test_표_본문을_숨겨도_도구_줄은_같다(run, name):
    """표 본문과 사진 보기를 숨기기 전후(재수정 3차부터 사진 보기도 숨김)"""
    same = scenario(run, name)["same"]
    assert len(same) == 4
    for item in same:
        assert item["shown"] == item["hidden"], item
