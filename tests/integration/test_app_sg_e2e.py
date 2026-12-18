"""SG 화면 흐름 통합 시험: 실제 서버와 실제 브라우저로 SG 화면을 처음부터 끝까지 갑니다(SG 화면 단계 C, 2026-12-10).

하는 일
    1) 합성 정조 사진 둘(600 dpi, 해상도 정보 없음)을 한글·공백·괄호가 든 폴더에 만듭니다
       (tools/phase4_scenes.py --sg. 까락·지경이 달린 낟알과 SG 로 잴 수 없는 1 px 선이 있습니다). 실제 사진이 아닙니다.
    2) 화면 서버를 하나 띄웁니다(python -m plantimg.app --no-browser --port 0 --results <임시 폴더>).
    3) node 로 tools/phase4_sg_e2e.js 를 돌립니다(Playwright 의 Chromium). 그 도구는 화면을 움직이고 본 것을 JSON 으로 적습니다.
    4) 그 JSON 과 결과 폴더를 이 파일에서 확인합니다.
기존 흐름(tests/integration/test_app_e2e.py, tools/phase4_e2e.js)과 따로 둡니다(그 흐름의 시간 상한을 건드리지 않게).
node 나 Playwright(와 그 Chromium)가 없으면 이 파일의 시험은 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고
실패합니다(test_app_e2e.py 의 _no_browser 를 그대로 씁니다).

기대값의 출처
    - SG 값·선: 같은 사진을 plantimg.api.analyze_image 로 이 파일 안에서 다시 잰 값(sg_rows 의 SG_* 와 SG_draw). 완전 일치
    - 표의 칸: 그 값을 아래 SG_DIGITS 자릿수로 줄인 글(test_app_e2e.shown, JS toFixed 와 같은 규칙). 잴 수 없는 값은 '–'
    - 화면 글: 사용자 결정 2026-12-10 과 SG 화면 단계 B·C·재수정에서 정한 글(아래 상수. 구현의 상수를 쓰지 않습니다)
    - 사진 위 선의 굵기: docs/DESIGN.md 2.4 '계측 선'(윤곽 흰 선 2 px 이면 흰 1 px + 양쪽 검정 1 px. 화면 CSS px 기준).
      색은 화면이 tokens.css 에서 푼 값(--photo-outline, --photo-outline-outer)을 흐름 도구가 읽어 와 견줍니다
    - 결과 폴더: SG 로 내보낸 CSV 는 Feret 으로 내보낸 CSV 와 바이트까지 같고(SG 화면 단계 A), 분석조건.json 의 기본 정의와
      QA 그림의 선만 다릅니다

걸린 시간과 단계별 화면을 남기려면 환경 변수 PLANTIMG_E2E_KEEP 에 폴더를 주십시오(보고 JSON 과 캡처가 그 폴더에 남습니다).
"""

import json
import math
import os
import subprocess
import sys
import time

import numpy as np
import pytest

from plantimg.api import analyze_image, read_image
from plantimg.scale import mm_per_px_from_dpi, read_resolution
from tests.integration.test_app_e2e import Server, _folder_state, _no_browser, _node_env, shown

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SG_E2E_JS = os.path.join(ROOT, "tools", "phase4_sg_e2e.js")
SCENES_PY = os.path.join(ROOT, "tools", "phase4_scenes.py")
NODE_TIMEOUT = 300

SG_KEYS = ["SG_L", "SG_W", "SG_LWR", "SG_AS", "SG_PL", "SG_CS"]
# SG 표의 값 칸(번호 다음, 주의 앞): 면적, 길이, 폭, 장폭비, 둘레, 원형도(사용자 결정 S-3)
SG_CELLS = ["SG_AS", "SG_L", "SG_W", "SG_LWR", "SG_PL", "SG_CS"]
# 화면 자릿수(SG 화면 단계 A 결정 A-4: px 단위 SG 면적은 0.5 px² 단위 값이라 1자리, 나머지는 3자리)
SG_DIGITS = {"mm": {"SG_AS": 3, "SG_L": 3, "SG_W": 3, "SG_LWR": 3, "SG_PL": 3, "SG_CS": 3},
             "px": {"SG_AS": 1, "SG_L": 3, "SG_W": 3, "SG_LWR": 3, "SG_PL": 3, "SG_CS": 3}}
DEFINITIONS = ["Feret", "타원", "사각형", "SG"]
HEAD_FERET = ["번호", "면적 mm²", "최대 지름 mm", "최소 지름 mm", "장폭비 Feret", "둘레 mm", "원형도", "충실도", "주의"]
HEAD_SG_MM = ["번호", "면적 mm²", "길이 mm", "폭 mm", "장폭비 SG", "둘레 mm", "원형도 SG", "주의"]
HEAD_SG_PX = ["번호", "면적 px²", "길이 px", "폭 px", "장폭비 SG", "둘레 px", "원형도 SG", "주의"]
SG_TITLE = "SmartGrain 논문 정의(Tanabata 등 2012)"
SG_NOTE = ("SG: SmartGrain 논문 정의로 잰 값입니다. ImageJ 정의와 값이 다른 것이 정상입니다. "
           "충실도는 SG 정의가 없어 숨겼습니다.")
# 세기 0 의 안내와 '잽니다' 앞의 조사, 단위 칸(빈칸)은 SG 화면 재수정에서 바꿨습니다(UX-02. 사용자가 맡긴 범위 '헷갈리지
# 않게'에서 검증 추천 A 를 따라 정함, 사용자 확인 권장. 2차 RC-04 로 근거를 바로잡음).
# 예전 글: '0이면 끕니다. 세기 N을 넣으면 폭이 2N+1 px보다 가는 부분(까락·지경)을 지웁니다.', '…지운 모양으로 잽니다.', 단위 'px'
# (바로잡음, 합치기 검증 재수정 R-03: UX-02 는 사용자가 보고 답하신 것이 아니라 작업자가 검증의 추천을 골라 정한 것입니다.
# 사용자 확인 전입니다. docs/DECISIONS.md '합치기 검증 재수정')
THIN_OFF = "0이면 끕니다. 세기를 올릴수록 더 굵은 까락·지경까지 지웁니다."
THIN_RES = "해상도가 다르면 같은 세기라도 지우는 폭이 다릅니다."
THIN_RECT = "정사각형은 비스듬한 부분을 더 넓게(최대 약 1.4배) 지웁니다."
THIN_RECT_OFF = "켜면 정사각형은 비스듬한 부분을 더 넓게(최대 약 1.4배) 지웁니다."   # 세기 0(UX-07)
SCOPE_OFF = "켜면 모든 값을 까락·지경을 지운 모양에서 잽니다."
SCOPE_ON = "모든 값을 까락·지경을 지운 모양에서 잽니다."
THIN_UNIT = ""
SG_UNMEASURED = "SG로 잴 수 없음"                                          # 주의 칸·고른 물체 칸(UX-01)
SG_MEAN_NOTE = "SG로 잴 수 없는 물체 1개는 SG 평균에서 뺐습니다."           # 요약 아래(V-FUNC-02)
SG_NOTE_SHORT = "SG: ImageJ 정의와 값이 다른 것이 정상입니다."             # 좁은 창에서 눈에 보이는 안내 줄(UX-08)
THIN_BAD = "까락·지경 제거 세기 값이 맞지 않습니다. 0부터 15까지의 정수를 넣어 주십시오."
EXPORT_QA = "QA 그림에 SG 길이·폭 선을 넣었습니다."
DASH = "–"
# 보내지 않은 설정을 기다리는 표시의 글(Phase 4 마무리 검증 R1-01·R2-02 에서 정한 글. tests/integration/test_app_e2e.py 가
# 같은 글을 봅니다). RC2-01 에서는 글을 바꾸지 않았습니다
MANUAL_ENTER = "Enter를 누르면 이 값으로 다시 분석합니다."
TABLE_STALE = "다시 분석 필요 · 물체 "
FILE_STALE_WORDS = "지금 보는 사진, 다시 분석 필요"
FILE_DONE_WORDS = "지금 보는 사진, 분석함"
EXPORT_UNSENT = "오류 아직 분석하지 않은 설정이 있어 내보내지 않았습니다. 분석을 누른 뒤 다시 내보내 주십시오."


# ---------------------------------------------------------------------------
# 흐름 한 번
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """SG 흐름을 한 번 돌리고 본 것을 모아 돌려줍니다. 이 파일의 시험이 모두 이 결과를 봅니다."""
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("SG 화면 흐름 (합성)"))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.abspath(keep) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    made = subprocess.run([sys.executable, SCENES_PY, "--sg", os.path.join(base, "사진")], capture_output=True, cwd=ROOT,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8"), timeout=120)
    assert made.returncode == 0, made.stderr.decode("utf-8", "replace")
    scenes = json.loads(made.stdout.decode("utf-8").strip().splitlines()[-1])
    folders = [scenes["sg_folder"], scenes["sg_noscale_folder"]]
    before = {f: _folder_state(f) for f in folders}
    results = os.path.join(base, "결과 (SG)")
    server = Server(results, {})
    try:
        config = {"url": server.url, "scenes": scenes, "shots": os.path.join(out_dir, "shots") if keep else None}
        config_path = os.path.join(out_dir, "sg_config.json")
        report_path = os.path.join(out_dir, "sg_report.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=1)
        started = time.monotonic()
        done = subprocess.run([node, SG_E2E_JS, "--config", config_path, "--report", report_path], cwd=ROOT, env=env,
                              capture_output=True, timeout=NODE_TIMEOUT)
        seconds = time.monotonic() - started
        assert os.path.isfile(report_path), "보고 파일이 없습니다: %s" % done.stderr.decode("utf-8", "replace")
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
    finally:
        server.stop()
    after = {f: _folder_state(f) for f in folders}
    return {"report": report, "steps": report["steps"], "scenes": scenes, "seconds": seconds, "results": results,
            "node_exit": done.returncode, "node_stderr": done.stderr.decode("utf-8", "replace"),
            "before": before, "after": after}


@pytest.fixture(scope="module")
def engine(run):
    """같은 사진을 엔진으로 다시 잰 값(화면을 거치지 않음). 레시피 '종자', 자동 임계값(Otsu)은 화면의 기본값과 같습니다."""
    path = run["scenes"]["sg"]
    rgb = read_image(path)
    mm = mm_per_px_from_dpi(read_resolution(path)["dpi"])
    out = {"mm": mm, "rgb": rgb}
    for name, settings, scale in (("base", None, mm), ("thin4", {"thin_iterations": 4}, mm),
                                  ("thin4_rect", {"thin_iterations": 4, "thin_kernel": "rect"}, mm),
                                  ("px", None, None)):
        source = rgb if scale is not None else read_image(run["scenes"]["sg_noscale"])
        out[name] = analyze_image(source, auto=True, mm_per_px=scale, recipe="종자", settings=settings)
    return out


def step(run, name):
    """그 단계에서 본 것. 흐름이 그 단계까지 가지 못했으면 멈춘 곳과 까닭을 보이며 실패합니다."""
    if name not in run["steps"]:
        pytest.fail("흐름이 '%s' 단계까지 가지 못했습니다. 멈춘 곳: %s\n%s"
                    % (name, json.dumps(run["report"]["error"], ensure_ascii=False, indent=1), run["node_stderr"]))
    return run["steps"][name]


def sg_by_label(result):
    return {int(r["label"]): r for r in result["sg_rows"]}


def cell(value, digits):
    """화면 표가 보이는 글. 잴 수 없는 값(NaN, API 의 null)은 '–' 입니다."""
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return DASH
    return shown(value, digits)


def want_sg_cells(result, order, unit="mm"):
    """엔진 결과 → SG 표의 칸(번호, 값 6칸), 화면의 행 순서대로."""
    by = sg_by_label(result)
    return [[str(label)] + [cell(by[label][k], SG_DIGITS[unit][k]) for k in SG_CELLS] for label in order]


def value_cells(s):
    """화면에서 읽은 표의 칸에서 마지막 '주의' 칸을 뺀 것."""
    return [line[:-1] for line in s["snap"]["cells"]]


def lines_of(result):
    """엔진 결과 → {번호: (L, W)}(SG_draw 그대로). 잴 수 없는 물체는 넣지 않습니다."""
    return {int(r["label"]): (r["SG_draw"]["L"], r["SG_draw"]["W"]) for r in result["sg_rows"] if r["SG_draw"]}


# ---------------------------------------------------------------------------
# 흐름 전체
# ---------------------------------------------------------------------------

def test_SG_흐름이_끝까지_갔다(run):
    report = run["report"]
    assert report["error"] is None, json.dumps(report["error"], ensure_ascii=False, indent=1)
    assert report["done"] == ["sg"]
    assert run["node_exit"] == 0, run["node_stderr"]


def test_SG_흐름은_90초_안에_끝난다(run):
    """흐름 도구가 잰 시간(브라우저를 띄운 때부터 둘째 창을 닫을 때까지)입니다.

    SG 화면 단계 C 에서는 19.0초를 재고 약 1.6배인 30초를 상한으로 두었습니다. 검증(VT-02)에서 CPU 하나에 다른 일 둘을
    함께 돌리자 32.8초가 걸려 30초를 넘었습니다(재수정에서 다시 재어 같은 실패를 봄). 재수정에서 단계를 더해(경쟁 입력 둘,
    800 % 선 끝, 세기 0 정사각형 등) 흐름이 길어졌으므로, 바쁜 PC 에서 잰 값의 약 1.3배이자 혼자 돌 때의 두 배가
    넘는 60초를 상한으로 두었습니다. 재수정 2차(RC-01)에서 축척을 바꾸는 단계 다섯(다시 분석이 아홉 번 더 돎)을 더하자
    혼자 30.9초, CPU 하나 + 바쁜 일 둘이면 58.5초가 되어 60초에 바짝 붙었습니다. 그래서 바쁜 때의 약 1.5배이자 혼자일 때의
    약 2.9배인 90초로 올립니다. 이 시험은 흐름이 몇 배씩 느려지는 것(멈춤, 기다림 누락)을 잡으려는 것이지 빠르기를
    재려는 것이 아닙니다. 잰 값은 docs/PHASE4_PLAN.md 23.7·23.11 에 적었습니다.

    RC2-01(2026-12-10)에서 축척 단계 셋을 더한 뒤 다시 쟀습니다. 혼자 32.6~33.4초(세 번), CPU 하나 + 바쁜 반복 둘이면
    56.8~60.0초(일곱 번)였고, 같은 부하에서 단계를 더하기 전 흐름은 52.3·53.3초(두 번)였습니다. 90초는 가장 느린 60.0초의
    1.5배로 같은 기준(바쁜 때의 약 1.5배) 안이어서 상한을 그대로 둡니다. 여유가 그만큼 줄었으므로 단계를 더 넣을 때는
    다시 재야 합니다. 잰 값은 docs/PHASE4_PLAN.md 23.12 에 적었습니다.

    마지막 검증 재수정(FUNC2-01, 2026-12-10)에서 축척 단계 둘을 더한 뒤 다시 쟀습니다. 혼자 34.6~35.2초(세 번), CPU 하나 +
    바쁜 반복 둘이면 62.8~65.9초(일곱 번)였고, 같은 부하에서 단계를 더하기 전 흐름은 58.0~59.5초(세 번)였습니다. 90초는
    가장 느린 65.9초의 약 1.37배, 혼자일 때의 약 2.6배입니다. 재수정 2차의 기준(바쁜 때의 약 1.5배)에는 못 미치고 재수정의
    기준(바쁜 때의 약 1.3배, 혼자일 때의 두 배 넘게)에는 맞습니다. 기대값을 느슨하게 바꾸지 않으려고 상한은 그대로 둡니다
    (작업자가 정함. 1.5배로 맞추려면 100초입니다). 바쁜 반복이 셋이면 단계를 더하기 전 흐름도 99~101초로 90초를 넘었습니다.
    잰 값은 docs/PHASE4_PLAN.md 23.13 에 적었습니다.

    재확인 RCK-01(2026-12-10)에서 축척 단계 하나를 더한 뒤 다시 쟀습니다. 혼자 34.7~35.0초(세 번), CPU 하나 + 바쁜 반복
    둘이면 60.5~63.8초(세 번)였습니다(단계를 더하기 전 흐름은 이번에 같은 부하에서 다시 재지 않았습니다). 90초는 가장 느린
    63.8초의 약 1.41배, 혼자일 때의 약 2.6배이고 상한은 그대로 둡니다. 잰 값은 docs/PHASE4_PLAN.md 23.14 에 적었습니다."""
    step(run, "dpr2_feret")
    assert run["report"]["seconds"] < 90, run["report"]["seconds"]


def test_콘솔_오류와_실패한_요청과_외부_요청이_없다(run):
    """두 창(기기 픽셀 1배, 2배) 모두 400 이상 응답·콘솔 오류·끝나지 않은 요청·이 PC 밖으로 나간 요청이 하나도 없습니다.
    상태를 바꾸는 요청에는 모두 토큰 머리글이 붙습니다."""
    step(run, "dpr2_feret")
    for name in ("sg", "dpr2"):
        watch = run["report"]["watch"][name]
        assert watch["unexpected"] == [] and watch["expected"] == [] and watch["pending"] == [], name
        assert watch["external"] == [] and watch["noToken"] == [], name
        assert watch["tiles"] == watch["tiles_ok"] and watch["tiles"] > 0, name
    assert run["report"]["watch"]["sg"]["requests"] > 20                 # 요청을 실제로 지켜봤는지
    assert run["report"]["watch"]["sg"]["withToken"] >= 5                # 열기·분석·내보내기를 실제로 지켜봤는지


def test_원본_폴더는_바이트와_시각까지_그대로다(run):
    step(run, "noscale_sg")
    for folder, before in run["before"].items():
        assert run["after"][folder] == before, folder
        assert len(before) == 1, "원본 폴더에는 사진 한 장만 있어야 합니다"


# ---------------------------------------------------------------------------
# 까락·지경 제거 칸(분석 전)과 정의 단추
# ---------------------------------------------------------------------------

def test_연_사진의_까락_지경_제거_칸은_세기_0_원형이다(run):
    thin = step(run, "opened")["sg"]["thin"]
    assert thin == {"shown": True, "value": "0", "unit": THIN_UNIT, "invalid": "false", "error": "", "help": THIN_OFF,
                    "resolution": "", "rect": "", "scope": SCOPE_OFF, "removed": "", "kernel": "disk"}


def test_분석하면_정의_단추_넷이고_Feret_이_골라져_있고_사진_위_선이_없다(run):
    s = step(run, "analyzed")
    assert [(d["value"], d["text"], d["checked"]) for d in s["sg"]["defs"]] == [
        ("Feret", "Feret", "true"), ("타원", "타원", "false"), ("사각형", "사각형", "false"), ("SG", "SG", "false")]
    assert [d["title"] for d in s["sg"]["defs"]] == ["", "", "", SG_TITLE]
    assert [d["tab"] for d in s["sg"]["defs"]] == [0, -1, -1, -1], "골라진 단추 하나만 Tab 으로 갑니다"
    assert s["snap"]["head"] == HEAD_FERET and s["sg"]["defNote"] == ""
    assert s["viewer"]["measureLines"] is False and s["viewer"]["drawn"] == 0 and s["viewer"]["objectsDrawn"] == 21
    api = s["api"]
    assert api["definitions"] == DEFINITIONS and api["definition"] == "Feret" and api["sg_measured"] is True


def test_API_의_SG_값과_선은_엔진으로_다시_잰_값과_완전히_같다(run, engine):
    """화면 서버가 보낸 rows[].values 의 SG_* 와 rows[].sg_lines 가 엔진의 sg_rows(SG_* 와 SG_draw)와 같은지 봅니다.
    잴 수 없는 물체(1 px 선)는 값이 모두 null 이고 선도 null 입니다."""
    api = step(run, "analyzed")["api"]
    by = sg_by_label(engine["base"])
    assert sorted(int(r["label"]) for r in api["rows"]) == sorted(by)
    unmeasured = []
    for row in api["rows"]:
        want = by[int(row["label"])]
        for key in SG_KEYS:
            value = want[key]
            if isinstance(value, float) and not math.isfinite(value):
                assert row["values"][key] is None, (row["label"], key)
            else:
                assert row["values"][key] == value, (row["label"], key, row["values"][key], value)
        if want["SG_draw"]:
            got = row["sg_lines"]
            for key in ("L", "W"):
                assert np.array_equal(np.asarray(got[key], float), np.asarray(want["SG_draw"][key], float)), (row["label"], key)
        else:
            assert row["sg_lines"] is None
            unmeasured.append(int(row["label"]))
    assert unmeasured == [21], "1 px 선(번호 21) 하나만 잴 수 없습니다"


# ---------------------------------------------------------------------------
# SG 표·안내 줄·요약·사진 위 선 수
# ---------------------------------------------------------------------------

def plain_head(head):
    """정렬 화살표(' ↑', ' ↓')를 뺀 머리글."""
    return [h[:-2] if h.endswith((" ↑", " ↓")) else h for h in head]


def test_SG_를_마우스로_고르면_머리글_칸_안내_줄_요약이_SG_이다(run, engine):
    s = step(run, "sg_mouse")
    assert [d["checked"] for d in s["sg"]["defs"]] == ["false", "false", "false", "true"]
    assert [d["tab"] for d in s["sg"]["defs"]] == [-1, -1, -1, 0]
    assert s["snap"]["head"] == HEAD_SG_MM, "충실도 칸이 없어야 합니다"
    assert s["sg"]["headIds"] == ["label", "SG_AS", "role:length", "role:width", "role:ratio", "SG_PL", "SG_CS", "note"]
    assert s["sg"]["defNote"] == SG_NOTE and s["sg"]["defNoteTitle"] == SG_NOTE
    assert value_cells(s) == want_sg_cells(engine["base"], s["snap"]["order"])
    # 주의 칸: SG 로 잴 수 없는 물체(1 px 선, 번호 21)에만 'SG로 잴 수 없음'(SG 화면 재수정 UX-01. 예전에는 모두 빈칸)
    sg = sg_by_label(engine["base"])
    unmeasured = [label for label, r in sg.items() if not math.isfinite(r["SG_L"])]
    assert unmeasured == [21]
    assert [line[-1] for line in s["snap"]["cells"]] == [
        SG_UNMEASURED if int(label) in unmeasured else "" for label in s["snap"]["order"]]
    mean = {k: float(np.mean([r[k] for r in sg.values() if math.isfinite(r[k])])) for k in ("SG_L", "SG_W")}
    assert s["snap"]["summary"] == "개수 21 평균 길이(SG) %s mm 평균 폭(SG) %s mm 프로그램이 뺀 물체 1 내가 뺀 물체 0" % (
        shown(mean["SG_L"], 3), shown(mean["SG_W"], 3))
    # 평균에서 뺀 물체 수를 요약 바로 아래에 적습니다(SG 화면 재수정 V-FUNC-02). 화면 읽기 프로그램에는 안내 줄 전체를
    # 알립니다(UX-06)
    assert s["sg"]["summaryNote"] == SG_MEAN_NOTE
    assert s["sg"]["live"] == SG_NOTE
    # 사진 위 선: 잴 수 있는 물체 20개 × 선 둘(길이·폭). 잴 수 없는 1 px 선에는 그리지 않습니다
    assert s["viewer"]["measureLines"] is True
    assert s["viewer"]["drawn"] == 2 * len(lines_of(engine["base"])) == 40


def test_낮은_창에서도_쪽이_창보다_넘치지_않는다(run):
    """1100×720 창에서 축척 없는 사진을 SG 로 볼 때 쪽(문서)의 크기가 창과 같습니다. 까락·지경 제거 칸이 창 아래에
    있을 때 그 칸의 화면 읽기용 글(absolute)이 인스펙터 밖에 붙어 쪽을 76 px 늘리던 것(SG 화면 단계 B 에서 생김,
    캡처 도구가 찾음)을 단계 C 에서 고쳤습니다."""
    s = step(run, "small_window")
    width, height, inner_width, inner_height = s["page"]
    assert (inner_width, inner_height) == (1100, 720)
    assert s["thinBottom"] > 720, "까락·지경 제거 칸이 창 아래에 있어야 이 시험이 뜻이 있습니다"
    assert (width, height) == (1100, 720)


def test_SG_머리글_풀이는_SG_정의이고_결과표_열_이름을_적는다(run):
    s = step(run, "sg_mouse")
    columns = {c["key"]: c for c in step(run, "analyzed")["api"]["columns"]}
    want = ["사진 위 번호"]
    for key in SG_CELLS:
        want.append("%s(SG) · SmartGrain 논문 정의 · ImageJ에 없는 값 · 결과표 열 %s" % (columns[key]["name"], columns[key]["file_name"]))
    want.append("물체에 붙은 표시와 그 뜻")
    assert s["snap"]["headTitles"] == want
    assert all("null" not in t and "undefined" not in t for t in s["snap"]["headTitles"])


def test_키보드로_정의를_옮기면_충실도가_숨었다_돌아오고_선이_따라_켜지고_꺼진다(run):
    want = {"key_home": ("Feret", HEAD_FERET, False),
            "key_end": ("SG", HEAD_SG_MM, True),
            "key_left": ("사각형", ["번호", "면적 mm²", "긴 변 mm", "짧은 변 mm", "장폭비 사각형", "둘레 mm", "원형도", "충실도", "주의"],
                         False),
            "key_right": ("SG", HEAD_SG_MM, True)}
    for name, (definition, head, lines) in want.items():
        s = step(run, name)
        assert s["snap"]["definition"] == definition and s["sg"]["focusValue"] == definition, name
        assert s["snap"]["head"] == head, name
        assert s["viewer"]["measureLines"] is lines, name
        assert s["sg"]["defNote"] == (SG_NOTE if definition == "SG" else ""), name
        # 다른 정의에서는 안내 줄의 글까지 비웁니다. 정의 단추의 aria-describedby 가 숨은 SG 글을 읽지 않게 합니다(UX-06)
        assert s["sg"]["defNoteRaw"] == (SG_NOTE if definition == "SG" else ""), name
        assert s["sg"]["summaryNote"] == (SG_MEAN_NOTE if definition == "SG" else ""), name
    # Feret 에서 SG 로 돌아오면 안내 줄 전체를 알립니다(UX-06)
    assert step(run, "key_end")["sg"]["live"] == SG_NOTE


def test_SG_표의_정렬은_엔진_값_순서이고_잴_수_없는_행은_늘_끝이다(run, engine):
    sg = sg_by_label(engine["base"])
    blank = [label for label, r in sg.items() if not math.isfinite(r["SG_L"])]
    for name, key, reverse, column in (("sort_length_asc", "SG_L", False, 2), ("sort_length_desc", "SG_L", True, 2),
                                       ("sort_area_asc", "SG_AS", False, 1)):
        s = step(run, name)
        measured = sorted((label for label, r in sg.items() if math.isfinite(r[key])),
                          key=lambda label: sg[label][key], reverse=reverse)
        assert s["snap"]["order"] == measured + blank, name
        sort = ["none"] * 8
        sort[column] = "descending" if reverse else "ascending"
        assert s["sg"]["ariaSort"] == sort, name
        assert value_cells(s) == want_sg_cells(engine["base"], s["snap"]["order"]), name


def test_고른_물체_칸에_SG_소제목과_여섯_값이_있다(run, engine):
    s = step(run, "selected")
    label = run["report"]["lineObject"]["label"]
    assert s["snap"]["selectedRows"] == [label]
    assert s["sg"]["selectedHeads"] == [["Feret", ""], ["타원", ""], ["사각형", ""], ["SG", SG_TITLE]]
    r = sg_by_label(engine["base"])[label]
    title = "SmartGrain 논문 정의 · ImageJ에 없는 값"
    # 이름에 '(SG)'를 붙입니다. 바로 위 Feret 묶음의 '면적·둘레·원형도'와 같은 이름이 둘 보이지 않게(SG 화면 재수정 UX-04)
    assert s["sg"]["selectedSg"] == [
        ["길이(SG)", title, shown(r["SG_L"], 3) + "mm"], ["폭(SG)", title, shown(r["SG_W"], 3) + "mm"],
        ["장폭비(SG)", title, shown(r["SG_LWR"], 3)], ["면적(SG)", title, shown(r["SG_AS"], 3) + "mm²"],
        ["둘레(SG)", title, shown(r["SG_PL"], 3) + "mm"], ["원형도(SG)", title, shown(r["SG_CS"], 3)]]
    assert s["sg"]["selectedNote"] == ""


def test_잴_수_없는_물체를_고르면_SG_값은_단위_없는_줄표이고_주의가_보인다(run, engine):
    """1 px 선(번호 21)은 SG 로 잴 수 없습니다. 값 칸은 '–' 이고 단위를 붙이지 않습니다('–mm' 가 아님, SG 화면 재수정
    V-FUNC-03). 고른 물체 칸 아래 주의에 'SG로 잴 수 없음'(UX-01)."""
    s = step(run, "selected_unmeasured")
    assert s["snap"]["selectedRows"] == [21]
    assert not math.isfinite(sg_by_label(engine["base"])[21]["SG_L"])
    title = "SmartGrain 논문 정의 · ImageJ에 없는 값"
    assert s["sg"]["selectedSg"] == [[name, title, DASH] for name in
                                     ("길이(SG)", "폭(SG)", "장폭비(SG)", "면적(SG)", "둘레(SG)", "원형도(SG)")]
    assert s["sg"]["selectedNote"] == SG_UNMEASURED


# ---------------------------------------------------------------------------
# 사진 위 길이·폭 선의 캔버스 픽셀
# ---------------------------------------------------------------------------

def want_cross(cross, white_css=1, black_css=1):
    """선을 가로지르는 픽셀 열(cross['list'])이 어떠해야 하는지: 'white'·'black'·'clear'(투명) 의 열.

    굵기는 DESIGN.md 2.4 '계측 선'(윤곽 흰 선 2 px → 흰 1 px, 양쪽 검정 1 px. 화면 CSS px)에 기기 픽셀 배율을 곱한 값입니다.
    선의 가운데는 끝점을 기기 픽셀에 맞춘 자리입니다(흰 선 굵기가 홀수면 픽셀 가운데, 짝수면 픽셀 경계. JS Math.round 와 같은
    반올림). 물체 안은 윤곽을 그린 뒤 지워 두었으므로 선 밖은 투명합니다."""
    dpr = cross["dpr"]
    white = white_css * dpr
    black = black_css * dpr
    centre = math.floor(cross["at"]) + 0.5 if white % 2 == 1 else math.floor(cross["at"] + 0.5)
    first = int(centre - white / 2)
    out = []
    for i in range(len(cross["list"])):
        pixel = cross["start"] + i
        if first <= pixel < first + white:
            out.append("white")
        elif first - black <= pixel < first + white + black:
            out.append("black")
        else:
            out.append("clear")
    return out


def seen_cross(cross, tokens):
    """읽은 픽셀 → 'white'(--photo-outline 불투명)·'black'(--photo-outline-outer 불투명)·'clear'(알파 0)·그 밖의 값."""
    out = []
    for r, g, b, a in cross["list"]:
        if a == 0:
            out.append("clear")
        elif a == 255 and [r, g, b] == tokens["--photo-outline"]:
            out.append("white")
        elif a == 255 and [r, g, b] == tokens["--photo-outline-outer"]:
            out.append("black")
        else:
            out.append("rgba(%d,%d,%d,%d)" % (r, g, b, a))
    return out


def test_사진_위_선은_흰_1px_양쪽_검정_1px_이고_밖은_투명하다(run):
    """길이 선이 가로, 폭 선이 세로인 낟알(장면에 넣은 곧은 낟알)을 200 % 로 가운데에 두고, 길이 선과 폭 선의 1/4 지점에서
    선을 가로질러 10 픽셀을 읽습니다(가운데는 두 선이 겹치고 번호 알약이 놓이므로 피합니다)."""
    tokens = run["report"]["tokens"]
    assert tokens["--photo-outline"] == [255, 255, 255] and tokens["--photo-outline-outer"] == [0, 0, 0]
    obj = run["report"]["lineObject"]
    assert obj["L"] == [[380, 1050], [520, 1050]] and obj["W"] == [[450, 1020], [450, 1080]]
    for name in ("lines_on", "lines_outlines_on", "lines_restored"):
        s = step(run, name)
        assert s["viewer"]["dpr"] == 1 and s["viewer"]["zoom"] == 2, name
        assert s["viewer"]["measureLines"] is True and s["viewer"]["drawn"] == 2, name
        for which in ("length", "width"):
            cross = s["cross"][which]
            assert seen_cross(cross, tokens) == want_cross(cross), (name, which, cross)
            assert want_cross(cross).count("white") == 1 and want_cross(cross).count("black") == 2


def test_윤곽을_끄거나_다른_정의이거나_내가_뺀_물체이면_선이_없다(run):
    for name, lines in (("lines_outlines_off", False), ("lines_feret", False), ("lines_excluded", True)):
        s = step(run, name)
        assert s["viewer"]["measureLines"] is lines, name
        assert s["viewer"]["drawn"] == 0, name
        for which in ("length", "width"):
            assert all(p[3] == 0 for p in s["cross"][which]["list"]), (name, which)
    s = step(run, "lines_excluded")
    label = run["report"]["lineObject"]["label"]
    assert s["snap"]["excludedRows"] == [label]
    assert "내가 뺀 물체 1" in s["snap"]["summary"] and s["snap"]["summary"].startswith("개수 20 ")
    assert step(run, "lines_outlines_off")["viewer"]["outlines"] == "false"


def test_윤곽을_끈_채_물체를_골라도_선이_없다(run):
    """윤곽을 끄면 고른 물체의 윤곽만 그려집니다. 그때도 선은 그리지 않습니다(SG 화면 재수정 VT-03. 예전에는 이것을
    viewer.js 의 글로만 보아, 같은 뜻으로 고쳐 쓰면 깨지고 그리기가 틀려도 몰랐습니다)."""
    s = step(run, "lines_outlines_off_selected")
    label = run["report"]["lineObject"]["label"]
    assert s["snap"]["selectedRows"] == [label]
    assert s["viewer"]["outlines"] == "false" and s["viewer"]["objectsDrawn"] == 1, "고른 물체 하나만 그려야 뜻이 있습니다"
    assert s["viewer"]["measureLines"] is False and s["viewer"]["drawn"] == 0
    for which in ("length", "width"):
        assert all(p[3] == 0 for p in s["cross"][which]["list"]), which


def test_800_퍼센트에서_선_끝은_자르듯_긋고_윤곽과_선_끝_사이가_투명하다(run):
    """길이 선 왼쪽 끝을 800 %(기기 픽셀 1배)에서 선의 가운데 줄을 따라 읽습니다(SG 화면 재수정 VT-05).

    DESIGN.md 2.4 와 viewer.js 의 약속: 선 끝은 윤곽 픽셀 가운데(물체 경계에서 사진 픽셀 반 개 안쪽 = 화면 4 px)이고
    자르듯(butt) 긋습니다. 흰 선이 1 기기 픽셀(홀수)이므로 끝점은 기기 픽셀 가운데로 맞춥니다(Math.round(v - 0.5) + 0.5).
    그래서 윤곽의 안쪽 흰 선(경계 안쪽 1 px) 다음부터 선 끝이 걸친 픽셀 앞까지는 투명하고(800 % 에서 3 px), 선 끝이 걸친
    픽셀은 반쯤 칠해지고, 그다음은 흰 선입니다. 둥근 끝(round)이면 검은 띠가 굵기의 절반(1.5 px)만큼 경계 쪽으로 늘어
    투명한 틈이 2 px 로 줄어듭니다."""
    tokens = run["report"]["tokens"]
    end = step(run, "line_end")["end"]
    assert end["zoom"] == 8 and end["dpr"] == 1
    edge = end["edge"]
    assert abs(edge - round(edge)) < 1e-6, "보기 자리는 기기 픽셀에 맞춰져 있어야 합니다"
    edge = int(round(edge))
    assert abs(end["end"] - (edge + 4)) < 1e-6, "선 끝은 경계에서 사진 픽셀 반 개(800 % 에서 4 px) 안쪽입니다"
    placed = math.floor(end["end"] - 0.5 + 0.5) + 0.5            # JS Math.round(v - 0.5) + 0.5 (v - 0.5 의 반올림)
    first = int(math.floor(placed))                               # 선 끝이 걸친 픽셀
    pixel = {end["start"] + i: tuple(p) for i, p in enumerate(end["list"])}
    white = tuple(tokens["--photo-outline"]) + (255,)
    assert pixel[edge] == white, "윤곽의 안쪽 흰 선(경계 안쪽 1 px)"
    gap = [x for x in range(edge + 1, first)]
    assert len(gap) == 3, gap
    assert [pixel[x][3] for x in gap] == [0, 0, 0], [pixel[x] for x in range(edge - 2, first + 3)]
    assert 0 < pixel[first][3] < 255, "선 끝이 걸친 픽셀은 반쯤 칠해집니다"
    assert pixel[first + 1] == white and pixel[first + 2] == white, "그다음은 선의 흰 줄입니다"


def test_기기_픽셀_2배에서는_흰_2_기기픽셀_양쪽_검정_2_기기픽셀이다(run):
    """둘째 창(deviceScaleFactor 2)은 같은 서버의 지금 사진(축척 없는 사진)을 되살린 화면입니다. 같은 곧은 낟알을 봅니다."""
    tokens = run["report"]["tokens"]
    s = step(run, "dpr2_lines")
    assert s["object"]["L"] == run["report"]["lineObject"]["L"] and s["object"]["W"] == run["report"]["lineObject"]["W"]
    assert s["viewer"]["dpr"] == 2 and s["viewer"]["measureLines"] is True and s["viewer"]["drawn"] == 2
    for which in ("length", "width"):
        cross = s["cross"][which]
        want = want_cross(cross)
        assert want.count("white") == 2 and want.count("black") == 4
        assert seen_cross(cross, tokens) == want, (which, cross)
    s = step(run, "dpr2_feret")
    assert s["viewer"]["measureLines"] is False and s["viewer"]["drawn"] == 0
    for which in ("length", "width"):
        assert all(p[3] == 0 for p in s["cross"][which]["list"]), which


# ---------------------------------------------------------------------------
# 까락·지경 제거 세기·모양 → 다시 분석
# ---------------------------------------------------------------------------

def thin_help(result):
    objects = result["conditions"]["objects"]
    return "폭 %s mm(%d px)보다 가는 부분을 지웁니다." % (shown(objects["thin_removed_width_mm"], 2),
                                                 objects["thin_removed_width_px"])


def thin_removed(result):
    # '사라진 조각'이 무엇인지 알 수 없다는 검증(UX-05)에 따라 '통째로 지워진 작은 조각 …개(티끌·가는 선)'으로 바꿨고,
    # 낟알도 들어갈 수 있는데 '작은 조각(티끌·가는 선)'이라 단정한다는 2차 검증(RC-02)에 따라 어떤 조각인지만 적습니다
    return "까락·지경 제거로 지운 픽셀 %d개 · 통째로 지워진 조각 %d개(지우는 폭보다 가는 조각)" % (
        result["counts"]["thin_removed_px"], result["counts"]["thin_removed_pieces"])


def test_세기_4로_다시_분석하면_SG_길이가_줄고_지운_픽셀_수가_보인다(run, engine):
    s = step(run, "thin4")
    result = engine["thin4"]
    objects = result["conditions"]["objects"]
    assert s["sg"]["thin"] == {"shown": True, "value": "4", "unit": THIN_UNIT, "invalid": "false", "error": "",
                               "help": thin_help(result), "resolution": THIN_RES, "rect": "", "scope": SCOPE_ON,
                               "removed": thin_removed(result), "kernel": "disk"}
    assert s["api"]["thin"] == {"iterations": 4, "kernel": "disk", "removed_width_px": objects["thin_removed_width_px"],
                                "removed_width_mm": objects["thin_removed_width_mm"],
                                "removed_px": result["counts"]["thin_removed_px"],
                                "removed_pieces": result["counts"]["thin_removed_pieces"]}
    assert result["counts"]["thin_removed_px"] > 0
    assert value_cells(s) == want_sg_cells(result, s["snap"]["order"])
    # 까락·지경이 달린 낟알의 SG 길이가 줄었습니다(엔진 값과 화면 값 모두)
    before, after = sg_by_label(engine["base"]), sg_by_label(result)
    shorter = [label for label in after if math.isfinite(after[label]["SG_L"]) and math.isfinite(before[label]["SG_L"])
               and after[label]["SG_L"] < before[label]["SG_L"] - 0.5]
    assert len(shorter) >= 5, shorter
    base_cells = {line[0]: line for line in value_cells(step(run, "sg_mouse"))}
    for line in value_cells(s):
        if int(line[0]) in shorter:
            assert float(line[2]) < float(base_cells[line[0]][2]) - 0.5, line
    for label in after:
        if math.isfinite(after[label]["SG_L"]):
            assert s["api"]["rows"][[int(r["label"]) for r in s["api"]["rows"]].index(label)]["values"]["SG_L"] == after[label]["SG_L"]


def test_모양을_정사각형으로_바꾸면_바로_다시_분석하고_안내가_하나_늘어난다(run, engine):
    s = step(run, "thin4_rect")
    result = engine["thin4_rect"]
    assert s["sg"]["thin"] == {"shown": True, "value": "4", "unit": THIN_UNIT, "invalid": "false", "error": "",
                               "help": thin_help(result), "resolution": THIN_RES, "rect": THIN_RECT, "scope": SCOPE_ON,
                               "removed": thin_removed(result), "kernel": "rect"}
    assert s["api"]["thin"]["kernel"] == "rect"
    assert s["api"]["thin"]["removed_px"] == result["counts"]["thin_removed_px"] != engine["thin4"]["counts"]["thin_removed_px"]
    assert value_cells(s) == want_sg_cells(result, s["snap"]["order"])


def test_잘못된_세기는_칸_아래_오류이고_다시_분석하지_않고_떠나면_보인_값으로_돌아간다(run):
    """값은 page.fill 로 한 번에 넣습니다(SG 화면 재수정 VT-06). 예전에는 한 글자씩 쳐서, '16' 의 '1' 을 친 뒤 0.5초가
    지나면 세기 1 로 분석되어 이 시험이 키 속도에 기댔습니다."""
    for name, text in (("bad_16", "16"), ("bad_abc", "abc"), ("bad_half", "4.5")):
        s = step(run, name)
        thin = s["sg"]["thin"]
        assert thin["value"] == text and thin["invalid"] == "true" and thin["error"] == THIN_BAD, name
        assert s["versionBefore"] == s["versionAfter"], "잘못된 값으로는 다시 분석하지 않습니다"
        assert s["snap"]["tableDimmed"] is False and s["snap"]["primary"] == ["export-button"], name
        assert thin["removed"] == step(run, "thin4_rect")["sg"]["thin"]["removed"], "앞 결과가 그대로입니다"
    thin = step(run, "bad_left")["sg"]["thin"]
    assert thin["value"] == "4" and thin["invalid"] == "false" and thin["error"] == ""


def test_기본값_쓰기는_세기_0_원형으로_되돌리고_다시_분석한다(run, engine):
    s = step(run, "reset")
    assert s["sg"]["thin"] == step(run, "opened")["sg"]["thin"]
    assert s["api"]["thin"] == {"iterations": 0, "kernel": "disk", "removed_width_px": None, "removed_width_mm": None,
                                "removed_px": 0, "removed_pieces": 0}
    assert value_cells(s) == want_sg_cells(engine["base"], s["snap"]["order"])


def test_세기_0_에서_정사각형을_고르면_켜면_이라고_안내하고_값은_그대로다(run, engine):
    """세기 0 은 지우지 않으므로 정사각형 안내를 '켜면 …'으로 적습니다(SG 화면 재수정 UX-07). 값은 세기 0 원형과 같습니다."""
    s = step(run, "rect0")
    assert s["sg"]["thin"] == {"shown": True, "value": "0", "unit": THIN_UNIT, "invalid": "false", "error": "",
                               "help": THIN_OFF, "resolution": "", "rect": THIN_RECT_OFF, "scope": SCOPE_OFF,
                               "removed": "", "kernel": "rect"}
    assert s["api"]["thin"] == {"iterations": 0, "kernel": "rect", "removed_width_px": None, "removed_width_mm": None,
                                "removed_px": 0, "removed_pieces": 0}
    assert value_cells(s) == want_sg_cells(engine["base"], s["snap"]["order"])


@pytest.mark.parametrize("name, key, first, second", [("race_thin", "thin_iterations", 4, 7),
                                                      ("race_min_area", "min_area_mm2", 0.03, 0.02)])
def test_앞_분석이_끝날_때_넣은_값도_버리지_않고_다시_분석한다(run, name, key, first, second):
    """첫 값 + Enter 로 분석을 보낸 뒤, 화면이 그 작업이 끝났음을 알기 전에 둘째 값을 넣습니다(Enter 없음, 0.5초 기다림).
    흐름 도구는 작업을 묻는 응답을 잡아 두었다가 둘째 값을 넣은 뒤 풉니다(시간에 기대지 않음). 둘째 요청에 둘째 값이 실리고
    서버의 결과도 둘째 값이어야 합니다(SG 화면 재수정 V-FUNC-01. 예전에는 앞 분석이 끝날 때 둘째 값까지 지워, 둘째 요청에
    설정이 없고 결과는 첫 값이었습니다)."""
    s = step(run, name)
    bodies = s["race"]["bodies"]
    assert len(bodies) == 2, bodies
    assert bodies[0]["settings"] == {key: first}
    assert bodies[1].get("settings") == {key: second}, bodies
    assert bodies[1]["base_version"] > bodies[0]["base_version"]
    assert s["api"]["settings"]["given"][key] == second
    assert s["field"] == str(second)
    if key == "thin_iterations":
        assert s["api"]["thin"]["iterations"] == second


@pytest.mark.parametrize("name, key, value, dpi", [("scale_race_thin", "thin_iterations", 3, 300),
                                                   ("scale_race_min_area", "min_area_mm2", 0.02, 600)])
def test_축척을_바꿔_다시_분석하는_동안_넣은_값도_버리지_않고_다시_분석한다(run, name, key, value, dpi):
    """dpi 를 바꾸고 Enter 를 누르면 서버가 다시 분석합니다. 화면이 그 작업이 끝났음을 알기 전에 칸에 값을 넣으면(Enter 없음)
    그 값이 0.5초 뒤 다시 분석에 실려야 합니다. 흐름 도구가 작업을 묻는 응답과 0.5초 기다림을 붙잡아, '축척 작업이 끝났다고
    화면이 안 뒤 기다림이 끝나는' 순서를 시간에 기대지 않고 만듭니다(SG 화면 재수정 2차 RC-01). 고치기 전에는 축척 작업이
    끝날 때 넣은 값까지 지워, 이어진 분석 요청에 설정이 없고 칸을 떠나면 앞 값으로 돌아갔습니다."""
    s = step(run, name)
    race = s["race"]
    assert race["put"]["job"] is True
    assert race["beforeRelease"] == 0 and race["held"] == 1, race
    assert len(race["bodies"]) == 1, race["bodies"]
    assert race["bodies"][0].get("settings") == {key: value}, race["bodies"]
    assert s["api"]["settings"]["given"][key] == value
    assert s["api"]["scale"]["dpi"] == dpi
    assert race["field"] == str(value)
    if key == "thin_iterations":
        assert s["api"]["thin"]["iterations"] == value


def test_축척을_바꾸기_바로_앞에_넣은_값도_기다렸다가_보낸다(run):
    """세기 5 를 넣고(0.5초 기다림 중) 곧 dpi 를 바꿉니다. 사진이 작아 축척 다시 분석이 0.5초 안에 끝나도, 기다리던 값은
    아직 보내지 않은 값이므로 지우지 않고 기다림이 끝나면 보내야 합니다(SG 화면 재수정 2차 RC-01). 고치기 전에는 축척
    작업이 끝날 때 지워 설정 없는 분석이 나갔습니다(요청을 보낸 때의 번호만 견주는 고침으로도 같았습니다)."""
    s = step(run, "scale_wait_thin")
    race = s["race"]
    assert race["beforeRelease"] == 0 and race["held"] == 1, race
    assert len(race["bodies"]) == 1 and race["bodies"][0].get("settings") == {"thin_iterations": 5}, race["bodies"]
    assert s["api"]["settings"]["given"]["thin_iterations"] == 5 and s["api"]["thin"]["iterations"] == 5
    assert s["api"]["scale"]["dpi"] == 300
    assert race["field"] == "5"


def test_축척을_바꿔_다시_분석하는_동안_고른_수동_값은_남는다(run):
    """축척 작업이 도는 동안 [수동 값]을 고르면(값은 아직 정하지 않음) 작업이 끝나도 그 고름이 남아야 합니다. 값을 정할 때까지
    다시 분석하지 않습니다(SG 화면 재수정 2차 RC-01. 고치기 전에는 축척 작업이 끝날 때 지워져 'Otsu'로 돌아갔습니다)."""
    s = step(run, "scale_manual")
    race = s["race"]
    assert race["bodies"] == [] and race["held"] == 0, race
    assert race["method"] == "manual" and race["manualHidden"] is False
    assert s["api"]["scale"]["dpi"] == 600


def waiting(look, unsent=None):
    """[수동 값]만 골라 두고 값을 기다리는 표시가 맞는지 봅니다(waitingLook 이 읽은 것). 채워 둔 값은 숫자로 돌려줍니다.
    unsent 는 내보내기를 막은 글의 기대값입니다(None 이면 보지 않음. 앞 단계에서 눌러 남은 글이 있을 수 있습니다)."""
    assert look["method"] == "manual" and look["manualHidden"] is False, look
    assert look["manualPending"] == MANUAL_ENTER, look
    assert look["primary"] == ["analyze-button"], "주 버튼은 [분석]입니다"
    assert look["tableDimmed"] is True and look["tableCount"].startswith(TABLE_STALE), look
    assert look["fileShown"] == "stale" and look["fileWords"] == FILE_STALE_WORDS, look
    if unsent is not None:
        assert look["unsent"] == unsent, look
    return float(look["manualValue"])


def same_waiting(before, after):
    """축척을 바꾸기 전과 뒤의 기다리는 표시가 같은지. 표 위의 글은 물체 수가 축척에 따라 달라질 수 있어(최소 면적의 px
    문턱이 바뀜) '다시 분석 필요 · 물체 '까지만 견줍니다(waiting 이 봄)."""
    keys = [k for k in before if k != "tableCount"]
    assert {k: after[k] for k in keys} == {k: before[k] for k in keys}


def test_수동_값만_골라_둔_채_축척을_바꿔도_고름이_남고_기다리는_표시가_그대로다(run):
    """[수동 값]만 골라 두고(값은 아직 정하지 않음) dpi 를 바꿉니다. 축척 작업이 끝나도 그 고름은 아직 보내지 않은 변경이므로
    남아야 하고, 사용자가 보는 것(단추, 수동 값 칸과 채워 둔 값, 칸 아래 글, 주 버튼 [분석], 흐린 표, 목록의 ↻)이 축척을
    바꾸기 전과 같아야 합니다(RC2-01). 고치기 전에는 축척 작업이 끝날 때 말없이 'Otsu'로 돌아갔습니다. 같은 고름을 작업이
    도는 동안 하면 남았으므로(scale_manual), Enter 를 누르기 앞에 골랐는지 뒤에 골랐는지에 따라 결과가 갈렸습니다.
    그 상태에서 내보내기를 누르면 보내지 않은 설정 때문에 막힙니다(요청을 보내지 않음)."""
    s = step(run, "scale_pick_before")
    race = s["race"]
    assert race["put"]["job"] is True
    draft = waiting(race["before"], unsent=[])
    assert waiting(race["after"], unsent=[]) == draft, "채워 둔 값도 그대로입니다(임계값은 축척과 상관없습니다)"
    same_waiting(race["before"], race["after"])
    assert race["bodies"] == [], "값을 정할 때까지 다시 분석하지 않습니다"
    assert s["api"]["scale"]["dpi"] == 300
    assert s["api"]["settings"]["method"] == "otsu", "고른 [수동 값]은 아직 서버에 보내지 않았습니다"
    assert waiting(race["exportTried"], unsent=[EXPORT_UNSENT]) == draft
    assert race["exports"] == 0, "막힌 내보내기는 요청을 보내지 않습니다"


def test_수동_값만_골라_둔_채_다른_창이_넣은_축척_작업을_찾아_따라가도_고름이_남는다(run):
    """화면이 보내지 않은 작업을 사진 정보에서 찾아 따라가는 길도 같은 규칙입니다(RC2-01).
    흐름 도구가 화면에서 dpi 600 을 넣고, 그 작업이 끝났음을 화면이 알기 전에 다른 창이 하듯 서버에 바로 dpi 450 을 넣습니다.
    끝난 뒤에도 [수동 값] 고름과 기다리는 표시가 그대로여야 합니다.
    고치기 전에는 찾은 작업을 따라가기 시작할 때의 번호를 주어, 그 앞에 고른 [수동 값]이 작업이 끝날 때 지워졌습니다.
    (순서와 무관한 설정 맞추기, PHASE4_PLAN 24장: 흐름 도구가 사진 정보에 작업 번호를 끼워 넣던 것을 뺐습니다. 화면이 받은
    진짜 사진 정보에 다른 창의 작업이 기다리는 중이었으면(pendingSeen) 화면은 그 작업을 물어야 하고, 아니면 묻지 않아야
    합니다. '찾아서 따라가는 길'을 반드시 밟는 것은 test_app_sync_e2e.py 의 other_window_follow 걸음과 규칙 탐색기가 맡습니다.)"""
    s = step(run, "scale_pick_other_window")
    race = s["race"]
    assert race["put"]["job"] is True
    assert race["other"]["status"] == 200 and race["other"]["job"] is True, race["other"]
    assert isinstance(race["pendingSeen"], bool)
    if race["pendingSeen"]:
        assert race["followed"] >= 1, "사진 정보에서 다른 창의 작업을 보고도 따라가지 않았습니다"
    else:
        assert race["followed"] == 0, "사진 정보에 없던 작업을 물었습니다"
    draft = waiting(race["before"])
    assert waiting(race["after"]) == draft
    same_waiting(race["before"], race["after"])
    assert race["bodies"] == [], race["bodies"]
    assert s["api"]["scale"]["dpi"] == 450, "마지막에 넣은 것은 다른 창의 값입니다"
    assert s["api"]["settings"]["method"] == "otsu"


def test_이미_보낸_변경은_축척_작업이_끝나면_지워져_기다리는_표시가_남지_않는다(run):
    """세기 2 + Enter 로 분석을 보낸 바로 뒤(화면은 그 분석이 끝났는지 모름) dpi 를 바꿉니다. 보낸 설정은 서버가 이미 받았으므로
    축척 작업이 끝나면 화면의 보낼 설정에서 지워져야 합니다(RC2-01 의 다른 쪽. '보내지 않은 변경만 남긴다'). 지워지지 않으면
    서버가 그 값으로 다 분석했는데도 표가 '다시 분석 필요'로 흐리고 주 버튼이 [분석]이며 내보내기가 막힙니다.
    골라 둔 [수동 값]은 다른 설정을 바꿀 때 칸에 채워 둔 값과 함께 보냅니다(Phase 4 마무리 검증 R1-01). 분석 요청은 그
    하나뿐이어야 합니다(축척 작업 뒤에 설정을 또 보내지 않음).
    rebased 는 보낸 분석이 축척 요청보다 먼저 서버에서 끝나, 흐름 도구가 축척 요청의 판 번호를 서버 값으로 바꿔 다시
    보냈는지입니다(보통은 False. 어느 쪽이든 화면이 가는 길과 아래 기대값은 같습니다)."""
    s = step(run, "scale_sent_before")
    race = s["race"]
    draft = waiting(race["before"])
    assert race["sent"]["job"] is True and race["put"]["job"] is True
    assert isinstance(race["rebased"], bool)
    assert len(race["bodies"]) == 1, race["bodies"]
    body = race["bodies"][0]
    assert body.get("settings") == {"thin_iterations": 2} and body.get("method") == "manual" and body.get("value") == draft, body
    after = race["after"]
    assert after["tableDimmed"] is False and not after["tableCount"].startswith("다시 분석 필요"), after
    assert after["primary"] == ["export-button"], "주 버튼은 [내보내기]로 돌아옵니다"
    assert after["fileShown"] == "analyzed" and after["fileWords"] == FILE_DONE_WORDS, after
    assert after["unsent"] == [], "분석을 보내면 내보내기를 막았던 글도 지웁니다"
    assert after["method"] == "manual" and after["manualHidden"] is False and after["manualPending"] == ""
    assert float(after["manualValue"]) == draft
    assert race["field"] == "2"
    api = s["api"]
    assert api["settings"]["method"] == "manual" and api["settings"]["value"] == draft
    assert api["settings"]["given"]["thin_iterations"] == 2 and api["thin"]["iterations"] == 2
    assert api["scale"]["dpi"] == 300


def test_축척_요청의_답이_늦게_와도_그사이_보낸_변경이_보내지_않은_설정으로_남지_않는다(run):
    """dpi 를 바꾸고 Enter 를 누른 뒤, 그 축척 요청의 답이 오기 전에 모양 단추 [정사각형]을 누릅니다(바로 분석 요청이
    나갑니다). 흐름 도구가 축척 답을 붙잡아 분석 요청의 답보다 늦게 주고, 서버에서 그 분석이 끝난 뒤에야 작업을 묻는 응답을
    풉니다(마지막 검증 FUNC2-01). 서버는 축척도 모양도 받아 분석을 끝냈으므로, 화면에 기다리는 표시가 남지 않아야 합니다.
    고치기 전에는 늦게 온 축척 답으로 화면이 옛 축척 작업을 따라가기 시작해(새 분석 작업을 따라가던 쪽이 자리를 잃음),
    서버가 이미 쓴 변경이 '보내지 않은 설정'으로 남았습니다: 표가 '다시 분석 필요'로 흐리고 주 버튼이 [분석], 목록에 ↻,
    내보내기가 막혔습니다([분석]을 한 번 누르면 풀림. 결과 수치는 맞았습니다).
    scaleJobAsked 는 화면이 옛 축척 작업을 물은 횟수입니다. 0 이어야 새 분석 작업을 따라가던 쪽이 끝까지 따라가 그 작업의
    끝(화면 읽기용 알림 '분석이 끝났습니다.', 알림·오류 글, 이어 내보내기)을 받아 줍니다. 옛 작업을 따라간 뒤 뒤처리만 해도
    기다리는 표시는 지워지지만 그 끝은 받지 못합니다. (순서와 무관한 설정 맞추기, PHASE4_PLAN 24장 뒤에는 화면이 사진 상태의
    기다리는 작업 하나만 묻습니다. 이 순서에서 그 작업은 나중에 닿은 분석 작업이므로 단언은 그대로입니다.)
    [재수정 4차 (나), 2026-12-12] 분석 요청도 그 사진의 줄 뒤에 섭니다(docs/PHASE4_PLAN.md 24.8 의 40). 그래서 축척 답을 붙잡은
    동안 모양 단추의 분석 요청은 나가지 않고(postSentWhileHeld == 0) 축척 답을 준 뒤에 나가며(postSentAt > putDeliveredAt),
    '분석 요청의 답보다 축척 답을 늦게 받는' 차례는 이제 생기지 않습니다(scale_answer_first 의 재수정 3차와 같은 맞춤).
    그 밖의 단언(옛 축척 작업을 묻지 않음, 보낸 분석 작업을 따라감, 끝)은 그대로입니다."""
    s = step(run, "scale_put_late")
    race = s["race"]
    # [재수정 7차, 2026-12-18] 분석 요청은 줄에 서지 않고 누를 때 나갑니다(docs/PHASE4_PLAN.md 24.8 의 60). 이 걸음은 처음 뜻(분석 요청의
    # 답보다 축척 답을 늦게 받는 차례)으로 돌아갑니다. 재수정 4~6차에는 0 과 postSentAt > putDeliveredAt 였습니다(그 차례가 생기지 않음).
    # 아래 단언(옛 축척 작업을 묻지 않음, 보낸 분석 작업을 따라감, 끝)은 그대로여서 이 시험은 그 차례를 다시 봅니다
    assert race["postSentWhileHeld"] == 1, "축척 답을 붙잡은 동안 누른 모양 단추의 분석 요청이 누를 때 나가지 않았습니다"
    assert race["postSentAt"] < race["putDeliveredAt"], "분석 요청의 답을 받은 뒤에 축척 답을 줘야 합니다(보려는 순서)"
    assert race["put"] == {"status": 200, "version": race["put"]["version"], "job": True}, race["put"]
    assert race["sent"]["job"] is True
    assert len(race["bodies"]) == 1, race["bodies"]
    body = race["bodies"][0]
    assert body.get("settings") == {"thin_kernel": "rect"} and "method" not in body and "value" not in body, body
    assert race["sentJobAsked"] >= 1, "화면이 보낸 분석 작업을 따라가지 않았습니다"
    assert race["scaleJobAsked"] == 0, "늦게 온 축척 답으로 옛 축척 작업을 따라갔습니다"
    after = race["after"]
    assert after["tableDimmed"] is False and not after["tableCount"].startswith("다시 분석 필요"), after
    assert after["primary"] == ["export-button"], "주 버튼은 [내보내기]입니다"
    assert after["fileShown"] == "analyzed" and after["fileWords"] == FILE_DONE_WORDS, after
    assert after["unsent"] == [], after
    assert after["method"] == "manual" and after["manualPending"] == "", "앞 단계에서 보낸 수동 값은 그대로입니다"
    assert race["kernel"] == "rect"
    assert race["rows"] > 0 and race["live"] == "분석이 끝났습니다. 물체 %d개입니다." % race["rows"], race["live"]
    api = s["api"]
    assert api["settings"]["given"]["thin_kernel"] == "rect" and api["settings"]["given"]["thin_iterations"] == 2
    assert api["settings"]["method"] == "manual"
    assert api["thin"]["iterations"] == 2 and api["thin"]["kernel"] == "rect"
    assert api["scale"]["dpi"] == 600, "축척도 바뀌었습니다"
    assert s["snap"]["rowCount"] == race["rows"] == len(api["rows"])


def test_보낸_작업을_밀어낸_다른_창의_분석이_화면이_알기_전에_끝나도_기다리는_표시가_남지_않는다(run):
    """모양 단추 [원형]을 눌러 분석을 보낸 바로 뒤(화면은 그 작업을 따라가는 중), 다른 창이 하듯 서버에 바로 dpi 450 을
    넣습니다. 서버에서는 그 작업이 보낸 작업을 밀어내고 설정을 이어받아 분석을 끝냅니다. 화면은 따라가던 작업이 밀렸음을
    알고 사진 정보를 다시 받지만 기다리는 작업이 없습니다(마지막 검증 FUNC2-01 의 둘째 길). 고치기 전에는 이때 아무것도
    하지 않아, 서버가 이미 쓴 변경이 '보내지 않은 설정'으로 남았습니다(흐린 표, 주 버튼 [분석], 목록의 ↻).
    sentEnd 는 서버에서 보낸 작업의 끝 상태입니다. 보통은 'superseded'(밀림)이고, 다른 창의 요청보다 먼저 끝났으면 'done'
    입니다. 화면은 작업의 끝 상태가 아니라 사진 상태로 정리하므로(PHASE4_PLAN 24장) 흐름 도구는 답을 고치지 않습니다
    (예전에는 'done' 을 'superseded' 로 바꿔 주었습니다). otherJobAsked(화면이 다른 창의 작업을 물은 횟수)는 적기만 합니다.
    사진 정보에 그 작업이 기다리는 중이면 화면은 그 작업을 묻습니다."""
    s = step(run, "sent_other_window_done")
    race = s["race"]
    assert race["sent"]["job"] is True
    assert race["other"]["status"] == 200 and race["other"]["job"] is True, race["other"]
    assert race["sentEnd"] in ("superseded", "done"), race
    assert isinstance(race["otherJobAsked"], int)
    assert len(race["bodies"]) == 1 and race["bodies"][0].get("settings") == {"thin_kernel": "disk"}, race["bodies"]
    after = race["after"]
    assert after["tableDimmed"] is False and not after["tableCount"].startswith("다시 분석 필요"), after
    assert after["primary"] == ["export-button"], "주 버튼은 [내보내기]입니다"
    assert after["fileShown"] == "analyzed" and after["fileWords"] == FILE_DONE_WORDS, after
    assert after["unsent"] == [], after
    assert race["kernel"] == "disk"
    api = s["api"]
    assert api["settings"]["given"]["thin_kernel"] == "disk" and api["settings"]["given"]["thin_iterations"] == 2
    assert api["thin"]["iterations"] == 2 and api["thin"]["kernel"] == "disk"
    assert api["scale"]["dpi"] == 450, "마지막에 넣은 것은 다른 창의 값입니다"


def test_분석_요청의_답보다_축척_답을_먼저_받아도_보낸_변경이_보내지_않은_설정으로_남지_않는다(run):
    """모양 단추 [정사각형]을 누르고 곧 dpi 300 을 넣습니다. 두 요청이 함께 가는 중에 서버는 분석 요청을 먼저 받고(축척
    작업이 분석 작업을 밀어내고 그 설정을 이어받음) 화면은 축척 답을 먼저 받습니다(재확인 RCK-01). 서버는 모양도 축척도
    받아 분석을 끝냈으므로 화면에 기다리는 표시가 남지 않아야 합니다.
    고치기 전에는 같은 축척 작업을 둘이 따라가다 먼저 따라가던 쪽이 보낼 설정을 남기고 늦은 쪽은 자리를 잃어 말없이 돌아가,
    표가 '다시 분석 필요'로 흐리고 주 버튼이 [분석], 목록에 ↻, 내보내기가 막혔습니다([분석]을 한 번 누르면 풀림. 결과
    수치는 맞았습니다. 답을 붙잡지 않고 두 동작을 같은 순간에 냈을 때 60번에 5번 걸렸습니다. docs/PHASE4_PLAN.md 23.14).
    순서와 무관한 설정 맞추기(PHASE4_PLAN 24장)에서는 화면이 사진마다 한 작업만 묻습니다. 그래서 같은 작업을 동시에 둘이
    묻지 않아야 합니다(heldAsks == 1). 흐름 도구는 답을 고치지 않습니다(예전의 기다리는 작업 번호·끝 상태 끼워 넣기를 뺌).

    순서가 만들어지지 않은 실행을 통과로 세지 않으려고 다음을 봅니다.
      order.scaleJob > order.sentJob  서버가 분석 요청을 먼저 받았습니다(작업 번호는 서버가 만든 차례)
      order.heldAsks == 1             분석 답이 화면에 닿은 뒤 축척 작업의 끝을 풀 때, 그 작업을 묻는 쪽이 하나였습니다
      scaleJobAsked >= 1              화면이 축척 작업을 물었습니다. sentJobAsked(분석 작업을 물은 횟수)는 적기만 합니다: 이
                                      순서에서 분석 작업은 화면이 사진 상태를 받기 전에 축척 작업에 밀려나므로 화면은 그
                                      작업을 묻지 않습니다
      sentEnd                         서버에서 분석 작업의 끝 상태. 보통 'superseded'(밀림)입니다. 축척 요청이 닿기 전에
                                      끝나 버렸으면 'done' 이고, 그때는 흐름 도구가 축척 요청의 판 번호를 서버 값으로 바꿔
                                      다시 보냅니다(rebased). 서버의 끝 상태는 두 경우에 같습니다

    [재수정 3차, 2026-12-12] 축척은 그 사진의 분석 요청의 답과 그 작업의 끝(판이 오른 사진 상태)을 기다린 뒤 나갑니다(사진마다
    한 줄, docs/PHASE4_PLAN.md 24.8 의 29). 그래서 '화면이 축척 답을 먼저 받는' 차례는 이제 생기지 않습니다. 이 걸음은 분석 답을
    붙잡은 동안 축척 요청이 서버에 가지 않고(scaleSentWhileHeld == 0) 분석 답 뒤에 닿으며(scaleArrivedAt > postDeliveredAt),
    분석 작업은 밀리지 않고 끝나 축척 요청이 409 없이 받아들여지는지(sentEnd 'done', rebased False)를 봅니다. 끝(모양·축척·
    보내지 않은 설정 없음·같은 작업을 둘이 묻지 않음)의 기대값은 그대로입니다."""
    s = step(run, "scale_answer_first")
    race = s["race"]
    assert race["sent"] == {"status": 202, "version": race["sent"]["version"], "job": True}, race["sent"]
    assert race["put"] == {"status": 200, "version": race["put"]["version"], "job": True}, race["put"]
    order = race["order"]
    assert order["scaleJob"] > order["sentJob"], "서버가 분석 요청을 먼저 받은 순서가 아닙니다(보려는 순서가 만들어지지 않음)"
    assert order["heldAsks"] == 1, "같은 축척 작업을 둘이 동시에 물었습니다(사진마다 한 작업만 묻습니다)"
    assert race["scaleJobAsked"] >= 1, race
    assert isinstance(race["sentJobAsked"], int)
    # [재수정 7차, 2026-12-18] 축척은 줄에 서지 않고 누를 때 나갑니다(docs/PHASE4_PLAN.md 24.8 의 60). 이 걸음은 처음 뜻(RCK-01: 서버는
    # 분석 요청을 먼저 받고 화면은 축척 답을 먼저 받음)으로 돌아갑니다. 재수정 3~6차에는 0, scaleArrivedAt > postDeliveredAt, ("done", False)
    # 였습니다(그 차례가 생기지 않음). 분석 작업은 축척 작업에 밀리거나(보통) 그 전에 끝납니다. 서버가 화면 이름으로 판정하므로 축척은
    # 판 번호 충돌 없이 받아들여집니다(rebased False)
    assert race["scaleSentWhileHeld"] == 1, "분석 답을 붙잡은 동안 넣은 축척이 누를 때 나가지 않았습니다"
    assert race["scaleArrivedAt"] < race["postDeliveredAt"], "축척 답을 먼저 주고 분석 답을 나중에 줘야 합니다(보려는 순서)"
    assert race["sentEnd"] in ("superseded", "done") and race["rebased"] is False, race
    assert len(race["bodies"]) == 1, race["bodies"]
    body = race["bodies"][0]
    assert body.get("settings") == {"thin_kernel": "rect"} and "method" not in body and "value" not in body, body
    after = race["after"]
    assert after["tableDimmed"] is False and not after["tableCount"].startswith("다시 분석 필요"), after
    assert after["primary"] == ["export-button"], "주 버튼은 [내보내기]입니다"
    assert after["fileShown"] == "analyzed" and after["fileWords"] == FILE_DONE_WORDS, after
    assert after["unsent"] == [], after
    assert after["method"] == "manual" and after["manualPending"] == "", "앞 단계에서 보낸 수동 값은 그대로입니다"
    assert race["kernel"] == "rect"
    assert race["rows"] > 0 and race["live"] == "분석이 끝났습니다. 물체 %d개입니다." % race["rows"], race["live"]
    api = s["api"]
    assert api["settings"]["given"]["thin_kernel"] == "rect" and api["settings"]["given"]["thin_iterations"] == 2
    assert api["settings"]["method"] == "manual"
    assert api["thin"]["iterations"] == 2 and api["thin"]["kernel"] == "rect"
    assert api["scale"]["dpi"] == 300, "축척도 바뀌었습니다"
    assert s["snap"]["rowCount"] == race["rows"] == len(api["rows"])


def test_축척을_되돌린_뒤의_SG_표는_처음과_같다(run, engine):
    """축척 단계 열과 [기본값 쓰기], [파일의 해상도] 뒤에는 처음(파일의 600 dpi, 기본 설정)의 SG 값과 같습니다.
    (마지막 검증 FUNC2-01 에서 단계 둘(scale_put_late, sent_other_window_done)을 더해 일곱에서 아홉이 됐습니다. 기대값은
    그대로입니다. 재확인 RCK-01 에서 단계 하나(scale_answer_first)를 더해 열이 됐습니다. 기대값은 그대로입니다.)"""
    s = step(run, "scale_restored")
    assert s["api"]["settings"]["given"] == {}
    assert s["api"]["scale"]["from"] == "file" and s["api"]["scale"]["mm_per_px"] == engine["mm"]
    assert s["snap"]["definition"] == "SG"
    assert value_cells(s) == want_sg_cells(engine["base"], s["snap"]["order"])


@pytest.mark.parametrize("name, unit", [("opened", "mm²"), ("noscale_sg", "px")])
def test_세기_칸의_오른쪽_끝은_최소_면적_칸과_맞는다(run, name, unit):
    """세기 칸의 단위 자리는 글 없이(UX-02) 최소 면적 단위와 같은 폭을 남겨 두 칸의 오른쪽 끝을 맞춥니다(SG 화면 재수정 2차
    RC-03). 고치기 전에는 빈 단위 자리의 폭이 0 이 되어 세기 칸이 약 14 px 넓어졌고, 끝이 축척 있는 사진에서 26.8 px,
    없는 사진에서 13.9 px 어긋났습니다."""
    edges = step(run, name)["edges"]
    assert edges["thinUnit"] == THIN_UNIT and edges["minAreaUnit"] == unit
    assert abs(edges["thin"] - edges["minArea"]) < 0.5, edges


# ---------------------------------------------------------------------------
# 내보내기: SG 를 보며 → 기본 정의 SG·QA 그림에 선, Feret 을 보며 → 지금과 같음
# ---------------------------------------------------------------------------

def exported(run):
    """두 번 내보낸 결과 폴더(SG, Feret 순서)."""
    names = [step(run, name)["state"]["last_export"]["folder_name"] for name in ("export_sg", "export_feret")]
    assert names[0] != names[1]
    folders = [os.path.join(run["results"], name) for name in names]
    assert all(os.path.isdir(f) for f in folders)
    return folders


def test_SG_를_보며_내보내면_마지막_내보내기에_QA_선_줄이_보인다(run):
    s = step(run, "export_sg")
    last = s["state"]["last_export"]
    assert last["definition"] == "SG" and last["qa_lines"] is True
    # 파일 목록 전체를 글자 그대로 보지 않습니다(SG 화면 재수정 VT-04: 다른 단계에서 파일이 늘면 SG 와 상관없이 깨짐).
    # SG 에 걸린 것(결과표 CSV, 이 사진의 QA 그림)이 있고, 칸의 파일 수가 목록의 수와 같은지만 봅니다
    for wanted in ("개체별_결과.csv", "QA/정조 600dpi_QA.jpg", "분석조건.json"):
        assert wanted in last["files"], (wanted, last["files"])
    assert s["sg"]["exportQa"] == EXPORT_QA and s["sg"]["exportQaHidden"] is False
    f = step(run, "export_feret")
    assert f["state"]["last_export"]["definition"] == "Feret" and f["state"]["last_export"]["qa_lines"] is False
    assert f["sg"]["exportQaHidden"] is True
    assert f["state"]["last_export"]["files"] == last["files"], "정의만 다르고 같은 파일을 냅니다"
    for name in ("export_sg", "export_feret"):
        count = step(run, name)["snap"]["exportCount"]
        assert count == "사진 1장 · 물체 21개 · 파일 %d개" % len(last["files"]), (name, count)


def test_SG_로_내보낸_CSV_는_Feret_으로_내보낸_것과_바이트까지_같고_조건은_기본_정의만_다르다(run):
    sg, feret = exported(run)
    with open(os.path.join(sg, "개체별_결과.csv"), "rb") as a, open(os.path.join(feret, "개체별_결과.csv"), "rb") as b:
        assert a.read() == b.read()
    conditions = []
    for folder in (sg, feret):
        with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
            conditions.append(json.load(f))
    assert conditions[0]["recipe"]["definition"] == "SG" and conditions[1]["recipe"]["definition"] == "Feret"
    for c in conditions:
        c["recipe"].pop("definition")
        c.pop("exported_at")
        c["output"].pop("folder_name")
    assert conditions[0] == conditions[1]


def test_세기를_고치자마자_누른_내보내기는_다시_분석한_뒤_누를_때_보던_SG_로_내보낸다(run, engine):
    """SG 를 보며 세기 2 를 넣자마자 Ctrl+S 를 누르고, 기다리는 동안 [Feret] 을 눌렀습니다. 이어서 내보낸 결과는
    누를 때 보던 정의(SG)이고, 고친 세기로 다시 분석한 결과입니다."""
    s = step(run, "export_deferred")
    last = s["state"]["last_export"]
    assert last["definition"] == "SG" and last["qa_lines"] is True
    assert s["versionAfter"] > s["versionBefore"], "다시 분석한 뒤에 내보냈습니다"
    assert s["snap"]["definition"] == "Feret" and s["sg"]["exportQa"] == EXPORT_QA
    assert s["sg"]["thin"]["value"] == "2" and s["sg"]["thin"]["error"] == ""
    folder = os.path.join(run["results"], last["folder_name"])
    with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
        conditions = json.load(f)
    assert conditions["recipe"]["definition"] == "SG"
    assert '"thin_iterations": 2' in json.dumps(conditions, ensure_ascii=False)


def line_pixels(qa, obj):
    """QA 그림에서 곧은 낟알의 길이 선(가로)과 폭 선(세로) 위 픽셀 가운데 흰 선(밝기 230 이상)이고 양옆이 검정(40 이하)인
    칸의 수. JPEG 이라 조금 번지고, 번호 알약(반투명 검정)이 가운데를 덮으므로 모든 칸이 그렇지는 않습니다."""
    grey = qa.astype(float).mean(axis=2)
    (x0, y), (x1, _) = obj["L"]
    along = sum(1 for x in range(x0, x1 + 1) if grey[y, x] >= 230 and grey[y - 1, x] <= 40 and grey[y + 1, x] <= 40)
    (x, y0), (_, y1) = obj["W"]
    across = sum(1 for yy in range(y0, y1 + 1) if grey[yy, x] >= 230 and grey[yy, x - 1] <= 40 and grey[yy, x + 1] <= 40)
    return along, across


def test_SG_로_내보낸_QA_그림에는_길이_폭_선이_있고_Feret_QA_에는_없다(run):
    """곧은 낟알(길이 선 141 칸, 폭 선 61 칸)에서 셉니다. 2026-12-10 에 잰 값은 SG 70·16 칸, Feret 0·0 칸입니다."""
    sg, feret = exported(run)
    obj = run["report"]["lineObject"]
    images = [read_image(os.path.join(folder, "QA", "정조 600dpi_QA.jpg")) for folder in (sg, feret)]
    assert images[0].shape == images[1].shape
    assert not np.array_equal(images[0], images[1])
    along, across = line_pixels(images[0], obj)
    assert along >= 40 and across >= 8, (along, across)
    assert line_pixels(images[1], obj) == (0, 0)


# ---------------------------------------------------------------------------
# 축척 없는 사진과 화면 점검(채운 단추 하나·토큰 밖 색 0·대비)
# ---------------------------------------------------------------------------

def test_축척_없는_사진의_SG_표는_px_이고_면적은_소수_1자리다(run, engine):
    s = step(run, "noscale_sg")
    assert plain_head(s["snap"]["head"]) == HEAD_SG_PX
    assert value_cells(s) == want_sg_cells(engine["px"], s["snap"]["order"], unit="px")
    assert s["sg"]["defNote"] == SG_NOTE
    sg = sg_by_label(engine["px"])
    mean = {k: float(np.mean([r[k] for r in sg.values() if math.isfinite(r[k])])) for k in ("SG_L", "SG_W")}
    assert s["snap"]["summary"] == "개수 21 평균 길이(SG) %s px 평균 폭(SG) %s px 프로그램이 뺀 물체 1 내가 뺀 물체 0" % (
        shown(mean["SG_L"], 3), shown(mean["SG_W"], 3))
    assert s["sg"]["summaryNote"] == SG_MEAN_NOTE
    assert s["sg"]["thin"]["help"] == THIN_OFF and s["sg"]["thin"]["value"] == "0"


def test_SG_로_잴_수_없는_물체가_없으면_요약_아래_글도_없다(run):
    """세기 7 이면 1 px 선(번호 21)이 통째로 지워져 SG 로 잴 수 없는 물체가 없습니다. 그때는 요약 아래 글을 숨깁니다."""
    s = step(run, "race_thin")
    rows = s["api"]["rows"]
    assert all(r["values"]["SG_L"] is not None for r in rows if not r["user_excluded"])
    assert s["sg"]["summaryNote"] == ""
    assert all(line[-1] != SG_UNMEASURED for line in s["snap"]["cells"])


def test_좁은_창에서는_SG_안내_줄의_뜻있는_문장이_보이고_전체_글은_풍선과_화면_읽기로_남는다(run):
    """480 px 창에서는 안내 줄의 일부만 눈에 보입니다. 보이는 글은 'SG: ImageJ 정의와 값이 다른 것이 정상입니다.'
    (값이 다른 까닭을 알리는 문장)이고, 나머지는 눈에만 숨깁니다(풍선 글과 화면 읽기 프로그램은 전체 글을 읽음).
    SG 화면 재수정 UX-08: 예전에는 'SG: SmartGrain 논문 정의로 잰 값입니다.'만 보였습니다."""
    s = step(run, "narrow_note")
    assert s["snap"]["definition"] == "SG"
    assert s["sg"]["defNoteVisible"] == SG_NOTE_SHORT
    assert s["sg"]["defNoteRaw"] == SG_NOTE and s["sg"]["defNoteTitle"] == SG_NOTE
    assert 1 <= s["sg"]["defNoteLines"] <= 2, s["sg"]["defNoteLines"]


@pytest.mark.parametrize("name", ["sg_mouse", "thin4_rect", "export_sg"])
def test_SG_화면도_채운_단추_하나_토큰_밖_색_0_대비_45_이상이다(run, name):
    audit = step(run, name)["audit"]
    assert audit["filledButtons"] == ["export-button"]
    assert audit["offTokenCount"] == 0, audit["offToken"]
    assert audit["contrastFailureCount"] == 0, audit["contrastFailures"]
    assert audit["contrastMin"]["ratio"] >= 4.5
    assert audit["clipped"] == [] and audit["wrapped"] == []
    assert [pair[0] for pair in audit["fontFamilies"]] == ["Pretendard"]
