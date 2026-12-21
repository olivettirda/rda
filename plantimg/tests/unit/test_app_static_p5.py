"""색 범주(Phase 5) 화면 틀의 정적 검사: index.html·app.js·viewer.js·app.css 와 tools/phase4_lib.js 를 파이썬으로 봅니다.

브라우저를 띄우지 않습니다(화면을 실제로 눌러 보는 흐름은 tests/integration/test_app_color_e2e.py). node 가 있으면 app.js 의
작은 함수 둘(colorFromRgb, roParticle)을 떼어 내 돌려 봅니다. node 가 없으면 그 시험만 건너뛰고,
PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다(test_app_sg_ui.py 의 도움 함수를 그대로 씁니다).
기대값의 출처: DESIGN_P5(색 범주 설계) 5장 화면, SPEC 6장 평균 색 안내, docs/DESIGN.md 2.4 '색 범주'(표본색은 잰 자료).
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
LIB_JS = os.path.join(ROOT, "tools", "phase4_lib.js")

SPEC6_NOTE = "평균 색은 같은 장비·같은 설정으로 찍은 사진끼리만 비교합니다."
# 범례 아래 글: 첫 문장만 보이고 둘째 문장은 [자세히] 안에 둡니다(Phase 8 P8-24, 사용자 확인 2026-12-21)
LEGEND_NOTE = "분석한 물체 안만 칠합니다(내가 뺀 물체는 칠하고, 프로그램이 뺀 가장자리·작은 물체는 칠하지 않습니다)."
LEGEND_MORE = "QA 그림에는 사진 전체의 분류를 칠합니다."
AREA_NOTE = "사진에서 잰 면적비입니다(무게비가 아닙니다)."
REANALYZE = "지금 레시피로 다시 분석"

# DESIGN_P5 5장의 화면 조각과 그 칸의 id(화면 구현에서 정함)
P5_IDS = [
    "recipe-head", "recipe-list", "recipe-skipped-note",                                    # 레시피 고르기(사이드바)
    "show-categories-button", "category-legend", "legend-items", "category-alpha-down",     # 겹쳐 보기·범례·진하기
    "category-alpha-up", "category-alpha-readout",
    "samples-recipe-box", "samples-recipe-note", "recipe-reanalyze-button",                  # 다른 레시피로 분석한 사진
    "samples-box", "samples-guide", "sample-pick-button", "sample-category-list",            # 표본색 칸
    "samples-missing", "samples-use-current-button", "category-add-button", "category-name-input",
    "category-rename-input", "samples-error", "mean-color-note",
    "recipe-save-button", "recipe-save-box", "recipe-save-name", "recipe-overwrite-button",  # 레시피로 저장
    "summary-category-line", "summary-category-note",                                       # 요약의 범주 평균 비율
]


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


@pytest.fixture(scope="module")
def css():
    return read(os.path.join(STATIC, "app.css"))


def test_색_범주_칸이_모두_있다(html, js_text):
    for name in P5_IDS:
        assert html.count('id="%s"' % name) == 1, name
        if name in ("recipe-head", "mean-color-note"):
            # 목록의 이름표(aria-labelledby)와 표본색 칸 안의 고정 안내(칸과 함께 보이고 숨음)라 app.js 가 만지지 않습니다
            continue
        assert ("$('%s')" % name) in js_text or ("'%s'" % name) in js_text, name


def test_안내_글이_그대로_있다(html, js_text):
    assert SPEC6_NOTE in html and SPEC6_NOTE in js_text
    assert '<p class="note legend-note">%s</p>' % LEGEND_NOTE in html
    assert ('<details class="more legend-more">\n          <summary>자세히</summary>\n'
            '          <p class="note">%s</p>\n        </details>' % LEGEND_MORE) in html
    assert AREA_NOTE in html
    assert REANALYZE in html


def test_잰_색은_colorFromRgb_한_곳에서만_색_글로_바뀐다(js_text, viewer):
    """표본색은 토큰이 아니라 잰 자료입니다(DESIGN 2.4). 화면 코드가 색 글을 만드는 곳은 colorFromRgb 하나이고, 칩은
    data-measured-color 를 달아 화면 감사가 잰 색으로 알아봅니다."""
    assert len(re.findall(r"return '#' \+", js_text)) == 1
    body = js_function(js_text, "colorFromRgb")
    assert "'#' +" in body
    assert js_text.count("data-measured-color") == 1
    assert "data-measured-color" in js_function(js_text, "colorChip")
    # 사진 위 표본 점은 '#rrggbb' 꼴만 받습니다
    assert "/^#[0-9a-f]{6}$/" in viewer


def test_범주_비율_열은_비고_앞에_붙는다(js_text):
    body = js_function(js_text, "tableColumns")
    at = body.index("column.source === 'color' && column.kind === 'percent'")
    assert at < body.index("out.push({id: 'note'})")


def test_보기의_setOptions_가_범주_그림_진하기_표본_점을_받는다(viewer):
    start = viewer.index("function setOptions(o)")
    body = viewer[start:viewer.index("\n    }\n", start)]
    for key in ("categoryImage", "categoryAlpha", "samplePoints"):
        assert "o." + key in body or "'%s'" % key in body, key


def test_새_글자_크기는_11px_이상이다(css):
    sizes = [int(v) for v in re.findall(r"font-size:\s*(\d+)px", css)]
    assert sizes and min(sizes) >= 11, sorted(set(sizes))


def test_화면_감사_도구가_잰_색을_뺀다():
    lib = read(LIB_JS)
    assert "measuredRects" in lib[lib.index("module.exports"):]
    assert "closest('[data-measured-color]')" in lib


def test_colorFromRgb_와_조사(tmp_path, js_text):
    _need_node()
    body = js_function(js_text, "colorFromRgb") + js_function(js_text, "roParticle")
    run = """
out = {color: input.rgb.map((c) => colorFromRgb(c[0], c[1], c[2])), ro: input.names.map((n) => roParticle(n))};
"""
    got = run_node(tmp_path, body + run, {"rgb": [[0, 0, 0], [255, 128, 1], [17, 34, 51], [256, 0, 0], [-1, 0, 0],
                                                  [1.5, 0, 0]],
                                          "names": ["잎 변색·병반", "종자 형태", "종자 색 비율", "잎 면적·형태", "길",
                                                    "SG"]})
    assert got["color"] == ["#000000", "#ff8001", "#112233", None, None, None]
    # 받침 없음·ㄹ 받침은 '로', 그 밖의 받침은 '으로', 한글이 아니면 '로'
    assert got["ro"] == ["으로", "로", "로", "로", "로", "로"]
