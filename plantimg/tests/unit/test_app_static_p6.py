"""부분 영역(Phase 6) 화면 틀의 정적 검사: index.html·app.js·viewer.js 를 파이썬으로 봅니다(DESIGN_P6 6.9).

브라우저를 띄우지 않습니다(화면을 실제로 눌러 보는 흐름은 tests/integration/test_app_parts_e2e.py). node 가 있으면 app.js 의
작은 함수(missingCategories)를 떼어 내 돌려 봅니다. node 가 없으면 그 시험만 건너뛰고, PLANTIMG_REQUIRE_BROWSER=1 이면
건너뛰지 않고 실패합니다(test_app_sg_ui.py 의 도움 함수를 그대로 씁니다).
기대값의 출처: DESIGN_P6 6장(화면), 6.8(화면 글), 6.9(정적 시험 제약). 글은 설계의 글을 이 파일에 그대로 적었습니다.
"""

import os
import re
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_app_sg_ui import _need_node, js_function, run_node  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
STATIC = os.path.join(ROOT, "plantimg", "app", "static")

# DESIGN_P6 6.2 의 새 id(이것이 전부입니다)
P6_IDS = [
    "parts-box", "parts-head", "parts-guide", "embryo-controls", "part-source-head", "part-source-control",
    "draw-tools", "region-draw-button", "region-brush-button", "region-brush-note", "draw-samples-hint",
    "region-clear-row", "region-clear-selected-button", "region-clear-orphans-button", "region-clear-all-button",
    "region-file-note", "lumen-note", "parts-error", "area-ratio-help", "area-ratio-help-text",
]
BRUSH_NOTE = "붓은 다음 판에 넣습니다. 지금은 다각형으로 그려 주십시오."
LUMEN_NOTE = "강(가운데 빈 곳)은 단면 안의 가장 큰 구멍으로 자동으로 찾습니다. 구멍 메우기를 켜면 강을 찾을 수 없습니다."
# 6.8 의 TEXT 키(글은 흐름 시험이 화면에서 봅니다)
P6_TEXT_KEYS = [
    "partsGuideColor", "partsGuideDraw", "partsGuideDrawNotAnalyzed", "partsGuideLumen", "drawStarted", "drawEnded",
    "draftPoints", "regionTooFew", "regionDiscarded", "regionQueued", "regionBusy", "regionAdded", "regionCleared",
    "sourceColor", "sourceDraw", "brushLater", "areaRatioHelp", "lumenRatioHelp", "partsGuideStale",
    "regionExportLocked", "regionClipped", "drawSamplesHint", "regionsNotDrawn", "orphansCleared",
]
# areaRatioHelp 는 문헌의 '배 비율'(무게비)을 인용해 견주지 말라고 알리는 글이라 그 말을 씁니다(6.6). 그 밖의 새 글에는
# 없어야 합니다.
QUOTES_LITERATURE = {"areaRatioHelp"}
REGION_TOKENS = ["--photo-region-fill", "--photo-region-fill-alpha", "--photo-region-line", "--photo-region-line-px"]


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


@pytest.fixture(scope="module")
def html():
    return read(os.path.join(STATIC, "index.html"))


@pytest.fixture(scope="module")
def js_text():
    return read(os.path.join(STATIC, "app.js"))


@pytest.fixture(scope="module")
def viewer():
    return read(os.path.join(STATIC, "viewer.js"))


def async_function(js_text, name):
    """app.js 에서 '  async function <name>(' 로 시작하는 함수 하나(두 칸 들여 쓴 닫는 괄호까지)"""
    start = js_text.index("\n  async function %s(" % name) + 1
    return js_text[start:js_text.index("\n  }\n", start) + 4]


def text_entry(js_text, key):
    """TEXT 의 그 키 한 항목(다음 키 앞까지)의 글"""
    start = js_text.index("\n    %s:" % key)
    nxt = re.search(r"\n    (?:[A-Za-z]+:|//)", js_text[start + 1:])
    end = start + 1 + nxt.start() if nxt else js_text.index("\n  };", start)
    return js_text[start:end]


def strings_of(entry):
    """항목 안의 글자 조각을 이어 붙입니다('…' + '…' 와 (n) => '…' + n + '…')."""
    parts = re.findall(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"", entry)
    return "".join(a or b for a, b in parts)


def test_부분_영역_칸의_id_가_모두_있다(html):
    for name in P6_IDS:
        assert html.count('id="%s"' % name) == 1, name


def test_부분_영역_칸은_표본색_칸_다음_설정_구역_안이다(html):
    samples = html.index('id="samples-box"')
    parts = html.index('id="parts-box"')
    method = html.index('id="method-head"')
    assert samples < parts < method
    assert re.search(r'<div class="parts-box" id="parts-box" hidden>', html)


def test_붓_단추는_꺼져_있고_안내와_이어진다(html, js_text):
    button = re.search(r"<button[^>]*id=\"region-brush-button\"[^>]*>", html).group(0)
    assert " disabled" in button and 'aria-describedby="region-brush-note"' in button
    assert re.search(r'id="region-brush-note">%s</p>' % re.escape(BRUSH_NOTE), html)
    assert "'region-brush-button', 'click'" not in js_text           # 잇지 않습니다(틀만, 6.7)


def test_줄기_안내와_그리기_단추(html):
    assert LUMEN_NOTE in html
    assert re.search(r'id="region-draw-button" aria-pressed="false"', html)


def test_배_재는_법은_구획_버튼이고_select_를_쓰지_않는다(html, js_text):
    body = js_function(js_text, "buildPartSourceControl")
    assert "role', 'radiogroup'" in body and "role: 'radio'" in body
    assert "'color', '색으로'" in body and "'draw', '직접 그리기'" in body
    assert "wireSegmented($('part-source-control'), setPartSource)" in js_text
    assert "<select" not in html and 'type="range"' not in html


def test_보기의_setOptions_가_regions_와_regionDraft_를_받는다(viewer):
    body = viewer[viewer.index("function setOptions("):]
    body = body[:body.index("\n    }\n")]
    assert "'regions' in o" in body and "'regionDraft' in o" in body


def test_보기가_부분_영역_토큰_넷을_읽는다(viewer):
    for token in REGION_TOKENS:
        assert "'%s'" % token in viewer, token
    assert "REGION_VERTEX_MAX = 300000" in viewer
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", viewer)


def test_사진_누르기의_첫_분기는_영역_그리기다(js_text):
    body = js_function(js_text, "onViewerPoint")
    first = [line.strip() for line in body.splitlines()[1:] if line.strip()][0]
    assert first.startswith("if (state.draw.active) { addDraftPoint(x, y); return; }")


def test_닫기는_viewerCall_imageToScreen_으로_재고_조합_중_Enter_를_받지_않는다(js_text):
    near = js_function(js_text, "nearOnScreen")
    assert "viewerCall('imageToScreen'" in near
    assert "viewer.imageToScreen(" not in js_text
    keys = js_function(js_text, "onGlobalKey")
    branch = keys[keys.index("if (state.draw.active && state.draw.points.length)"):]
    assert "e.key === 'Enter' && !e.isComposing" in branch[:branch.index("closeDraft()")]
    assert "CLOSE_FIRST_PX = 8" in js_text and "CLOSE_REPEAT_PX = 4" in js_text


def test_되돌리기는_영역_요청을_기다린다(js_text):
    for name in ("deferHistory", "runDeferredHistory"):
        body = js_function(js_text, name)
        assert "regionDraining" in body and "isBusy('regions')" in body, name
    for name in ("recipeLocked", "samplesLocked"):
        body = js_function(js_text, name)
        assert "isBusy('regions')" in body and "regionDraining" in body, name
    assert "'regions'" in re.search(r"const LOCKING_BUSY = new Set\(\[[^\]]*\]\)", js_text).group(0)
    start = async_function(js_text, "startAnalysis")
    assert "isBusy('regions') || regionDraining" in start


def test_모자란_범주는_직접_그리기의_배_범주를_뺀다(js_text):
    body = js_function(js_text, "missingCategories")
    assert "parts" in body and "source" in body and "category" in body


def test_새_화면_글은_존댓말이고_배_비율을_쓰지_않는다(js_text):
    for key in P6_TEXT_KEYS:
        words = strings_of(text_entry(js_text, key))
        assert words, key
        assert words.rstrip().endswith(("니다.", "십시오.")), (key, words)
        assert "!" not in words, key
        if key not in QUOTES_LITERATURE:
            assert "배 비율" not in words, key
    assert "무게비" in strings_of(text_entry(js_text, "areaRatioHelp"))


def test_부분_영역_열은_색_범주_열_다음_비고_앞이다(js_text):
    body = js_function(js_text, "tableColumns")
    keys = "['part:embryo_pct', 'part:embryo_rest_pct', 'part:lumen_pct', 'part:wall_thickness']"
    assert body.index("column.source === 'color'") < body.index(keys) < body.index("{id: 'note'}")


def test_missingCategories_를_돌려_본다(tmp_path, js_text):
    _need_node()
    source = "const state = input.state;\n" + js_function(js_text, "missingCategories") + \
        "\nout = input.cases.map((c) => { state.info = c.info; return missingCategories(c.samples); });\n"
    samples = [{"name": "배경", "points": [{"x": 1}]}, {"name": "배유", "points": []}, {"name": "배", "points": []}]
    cases = [
        {"info": {"parts": {"kind": "embryo", "source": "draw", "category": "배"}}, "samples": samples},
        {"info": {"parts": {"kind": "embryo", "source": "color", "category": "배"}}, "samples": samples},
        {"info": {"parts": None}, "samples": samples},
        {"info": None, "samples": samples},
    ]
    out = run_node(tmp_path, source, {"state": {"info": None}, "cases": cases})
    assert out == [["배유"], ["배유", "배"], ["배유", "배"], ["배유", "배"]]
