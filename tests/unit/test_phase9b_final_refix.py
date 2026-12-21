"""Phase 9b 마무리 뒤 독립 검증(VA·VB)의 지적을 고친 것을 확인합니다(2026-12-21 마무리 재수정).

지적 번호와 시험
- VA-01  흐린 테두리(edge_midtone_category)의 화면 권고는 [색 범주]를 켜고 '사진을 확대해' 테두리를 보라고 합니다.
         테두리 띠는 1~2 px 이라 100 %에서는 흰·검 윤곽선에 가려 거의 보이지 않습니다(검증 VA 의 캡처). 문장 수는
         엔진 글 그대로이고(세 문장 이하), 사용법 9.1 에도 확대와 [윤곽] 끄기를 적습니다.
- VA-02  번호를 들어 할 일을 말하는 화면 권고(배경 두 색 '주의', 까락·지경 제거로 잘린 조각)는 그 번호가 있는 곳('자세히')을
         말합니다. 번호는 엔진 message 에만 있고, 화면은 짧은 글(banner)이 있는 경고의 message 를 '자세히' 안에 둡니다.
- VB-01  코드 주석의 예시 수는 흔한 dpi 에서 그 함수가 실제로 내는 글입니다(사용자 스캔에서 나온 수를 적지 않음, 결정
         E2·D9b-3). 이 시험은 사용자 자료의 수를 적지 않고, 예시가 합성 값에서 나오는지만 봅니다.
- VB-02  새 문서(검증기록)와 사용법·SPEC 에 저장소 밖 작업 폴더의 경로가 없습니다.

장면은 tests/unit/test_pipeline_scan_warnings.py 의 합성 장면입니다(사용자 사진이 아닙니다).
기대값의 출처: 이 시험 안에 적은 글, plantimg/app/static/index.html·app.js 의 단추와 '자세히' 글, 흔한 dpi 와 앱 기본
최소 면적(pipeline.DEFAULT_MIN_AREA_MM2)으로 이 시험 안에서 센 값.
이 파일의 시험은 고치기 전 판(775321d)에서 실패하고 고친 뒤 통과합니다(작업 보고에 실행 출력).
"""

import os
import re
import sys

import pytest

from plantimg import pipeline
from plantimg.pipeline import analyze_image
from tests.unit.test_pipeline_warning_text import one_meaning_problems, sentences

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import test_pipeline_scan_warnings as SW  # noqa: E402

# 흔한 스캔 해상도(dpi). 주석의 예시 수는 이 가운데 하나에서 나와야 합니다.
COMMON_DPI = (75, 100, 150, 200, 300, 400, 600, 1200, 2400)
ZOOM_WORD = "확대"
DETAILS_WORD = "'자세히'에 적힌 번호의 물체"


def read_doc(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def screen_sentences():
    """화면 권고의 모든 글: [(code, 글)]. SCREEN_ADVICE 의 권고 전체와 SCREEN_SENTENCES 의 화면 문장."""
    from plantimg.app import session as SS
    out = [(code, text) for code, text in SS.SCREEN_ADVICE.items()]
    for code, rules in SS.SCREEN_SENTENCES.items():
        out += [(code, screen) for _, screen in rules]
    return out


def split_sentences(text):
    return [s for s in re.split(r"(?<=[.])\s+", text) if s.strip()]


# ---------------------------------------------------------------------------
# VA-01: 흐린 테두리의 화면 권고는 확대해서 보라고 합니다
# ---------------------------------------------------------------------------

def midtone_engine_advices():
    """엔진의 흐린 테두리 권고 가운데 'QA 그림'이 든 갈래(근거 0 의 '알림', 다른 배경에서도 경고가 나오는 '주의')."""
    failing = {"example": None, "candidates": [{"name": "파랑", "warning_categories": ["배유"]},
                                               {"name": "검정", "warning_categories": []}]}
    return [pipeline._midtone_advice("배", ["배유"], failing, has_evidence=False),
            pipeline._midtone_advice("배", ["배유"], failing),
            pipeline._midtone_advice("심복백(흰)", ["배유"], None, has_evidence=False)]


def test_VA_01_흐린_테두리_화면_권고는_색_범주를_켜고_확대해서_보라고_한다():
    from plantimg.app import session as SS
    for advice in midtone_engine_advices():
        assert "QA 그림" in advice, advice
        screen = SS.screen_advice("edge_midtone_category", advice)
        assert "QA" not in screen, screen
        (look,) = [s for s in split_sentences(screen) if "[색 범주]" in s]
        assert ZOOM_WORD in look, look
        # 문장 수는 엔진 글 그대로이고 세 문장 이하입니다(SPEC 5.5 글 약속, MC-6 의 [자세히] 접힘).
        assert sentences(screen) == sentences(advice) <= pipeline.WARNING_MAX_SENTENCES, screen
        assert one_meaning_problems(screen) == [], screen
        assert "!" not in screen
        screen.encode("cp949")
    # 확대는 화면에서 할 수 있습니다([+] 단추의 이름이 '확대', 휠로도 확대).
    html = read_doc("plantimg", "app", "static", "index.html")
    assert re.search(r'id="zoom-in-button" aria-label="확대"', html)


def test_VA_01_사용법_9_1_흐린_테두리의_할_일에_확대와_윤곽_끄기를_적는다():
    guide = read_doc("docs", "사용법.md")
    (row,) = [ln for ln in guide.splitlines() if ln.startswith("| 흐린 테두리 |")]
    todo = row.split("|")[3]
    assert "[색 범주]" in todo and ZOOM_WORD in todo and "[윤곽]" in todo, todo
    html = read_doc("plantimg", "app", "static", "index.html")
    assert re.search(r'id="show-outlines-button" aria-pressed="true">윤곽</button>', html)


# ---------------------------------------------------------------------------
# VA-02: 번호를 말하는 화면 권고는 번호가 있는 곳을 말합니다
# ---------------------------------------------------------------------------

def test_VA_02_번호의_물체를_말하는_화면_글은_자세히를_가리킨다():
    found = []
    for code, text in screen_sentences():
        for s in split_sentences(text):
            if "번호의 물체" in s:
                found.append(code)
                assert s.startswith(DETAILS_WORD), (code, s)
                assert one_meaning_problems(s) == [], s
        assert "그 번호의 물체" not in text, (code, text)
    assert set(found) == {"background_midtone_category", "thin_fragments"}, found


def test_VA_02_배경_두_색_주의의_번호는_자세히_안의_message_에_있다():
    """화면에서 보이는 것은 banner 와 권고이고, 번호가 든 message 는 '자세히' 안에 있습니다(app.js warningNode)."""
    from plantimg.app import session as SS
    r = analyze_image(SW.paper_edge_scene(), samples=SW.TWO_BG, mm_per_px=0.1, recipe="종자")
    (w,) = [w for w in r["warnings"] if w["code"] == "background_midtone_category"]
    assert w["level"] == "warning" and w["banner"], w
    assert re.search(r"\(번호 \d", w["message"]), w["message"]
    assert not re.search(r"번호 \d", w["banner"]), w["banner"]
    screen = SS.screen_advice(w["code"], w["advice"])
    assert screen.startswith(DETAILS_WORD + "가 재야 할 물체인지 사진에서 확인해 주십시오. "), screen
    assert sentences(screen) == sentences(w["advice"])
    # 까락·지경 제거로 잘린 조각: 엔진 message 에 번호가 있고 banner 가 있습니다(test_pipeline_scan_warnings_9b).
    assert SS.SCREEN_ADVICE["thin_fragments"].startswith(DETAILS_WORD + "를 사진에서 확인해 주십시오. ")
    # 화면: banner 가 있으면 message 를 '자세히'(summary) 안에 둡니다.
    js = read_doc("plantimg", "app", "static", "app.js")
    assert re.search(r"banner && w\.message\s*\n\s*\? el\('details', \{class: 'more'\}, el\('summary', "
                     r"\{text: '자세히'\}\), el\('p', \{class: 'note', text: w\.message\}\)\)", js)


def test_VA_02_사용법_9_2_9_3_의_할_일도_자세히의_번호를_가리킨다():
    guide = read_doc("docs", "사용법.md")
    for code in ("background_midtone_category", "thin_fragments"):
        (row,) = [ln for ln in guide.splitlines() if ln.startswith("| '") and "(`%s`)" % code in ln]
        todo = row.split("|")[4]
        assert "'자세히'에 적힌 번호의 물체" in todo, (code, todo)
        assert "그 번호의 물체" not in todo, (code, todo)


# ---------------------------------------------------------------------------
# VB-01: 주석의 예시 수는 흔한 dpi 에서 함수가 내는 글
# ---------------------------------------------------------------------------

def _min_area_used(dpi):
    mm = 25.4 / dpi
    return {"unit": "mm2", "value": pipeline.DEFAULT_MIN_AREA_MM2,
            "px_equivalent": pipeline.DEFAULT_MIN_AREA_MM2 / (mm * mm)}


def test_VB_01_최소_면적_글의_예시는_흔한_dpi_의_기본_최소_면적이다():
    doc = pipeline._min_area_text.__doc__
    examples = re.findall(r"'([0-9.]+ mm²\([0-9.]+ px\))'", doc)
    assert examples, doc
    made = {pipeline._min_area_text(_min_area_used(dpi)) for dpi in COMMON_DPI}
    for ex in examples:
        assert ex in made, (ex, sorted(made))


def test_VB_01_수_글_꼴의_예시는_정수_기본_최소_면적_흔한_dpi_의_px_에서_나온다():
    doc = pipeline._num.__doc__
    m = re.search(r"\(예: ([^)]*)\)", doc)
    assert m, doc
    allowed = {pipeline._num(v) for v in range(0, 1001)}
    allowed.add(pipeline._num(pipeline.DEFAULT_MIN_AREA_MM2))
    allowed |= {pipeline._num(_min_area_used(dpi)["px_equivalent"]) for dpi in COMMON_DPI}
    for ex in [s.strip() for s in m.group(1).split(",")]:
        assert ex in allowed, ex


def test_VB_01_mm_px_글_꼴의_예시는_흔한_dpi_나_둥근_수에서_나온다():
    from plantimg.app import session as SS
    doc = SS._fmt_mm.__doc__
    pairs = re.findall(r"([0-9.]+) → '([0-9.]+)'", doc)
    assert pairs, doc
    for given, shown in pairs:
        value = float(given)
        assert SS._fmt_mm(value) == shown, (given, shown)
        round_number = len(given.rstrip("0").split(".")[-1]) <= 2           # 0.1, 0.25 처럼 둥근 수
        from_dpi = any(abs(value - 25.4 / dpi) <= 0.5 * 10 ** -(len(given.split(".")[-1])) for dpi in COMMON_DPI)
        assert round_number or from_dpi, given


# ---------------------------------------------------------------------------
# VB-02: 공개 문서에 저장소 밖 작업 폴더의 경로가 없음
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["검증기록.md", "사용법.md", "SPEC.md"])
def test_VB_02_공개_문서에_작업_폴더_경로가_없다(name):
    text = read_doc("docs", name)
    for bad in ("scratchpad", "/tmp/", "/home/", "C:\\Users"):
        assert bad not in text, (name, bad)
