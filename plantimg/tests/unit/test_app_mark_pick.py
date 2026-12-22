"""표시로 고르기(Phase 10 P10-4)와 화면의 표시 글자(P10-3)를 브라우저 없이 봅니다(docs/DECISIONS.md '2026-12-22 Phase 10'
갈래 S2).

브라우저로 누르고 빼 보는 흐름은 tests/integration/test_app_mark_pick_e2e.py 가 봅니다. 이 파일은 node·Playwright 가 없는
PC 에서도 도는 약속을 봅니다:
  - 단추 묶음의 자리·이름(role=group, '표시로 고르기')과 단추 둘의 표시 이름(data-flag)이 엔진의 표시 이름과 같은지.
  - app.js 의 기호·뜻 글이 QA 그림의 기호(plantimg.qa)와 같은지, 단추를 채우지 않는지(주 버튼만 채움).
  - 화면이 '표시를 세는 레시피'를 결과의 sg_measured 로 가르는 근거(엔진에서 두 레시피 목록이 같음).
  - viewer.js: 번호 옆에 붙이는 글자가 QA 그림의 '!'·'△'·'싸' 와 같고, 점선은 글자가 아니라 표시 목록으로 정하는지
    (node 가 있으면 prepareObjects 를 돌려 봄).
"""

import os
import re

import pytest

from plantimg import pipeline, qa
from tests.unit.test_app_static_ui import APP_CSS, APP_JS, INDEX_HTML, STATIC_DIR, by_id, css_rules, read_text, \
    strip_css_comments
from tests.unit.test_app_box_select_static import page_of
from tests.unit.test_app_viewer_js import run_js

VIEWER_JS = os.path.join(STATIC_DIR, "viewer.js")


def test_묶음은_빼기_되살리기와_같은_자리이고_이름이_있음():
    page = page_of(read_text(INDEX_HTML))
    ids = by_id(page)
    group = ids["mark-pick"]
    assert group["tag"] == "div" and group["attrs"]["role"] == "group"
    assert group["attrs"]["aria-label"] == "표시로 고르기"
    assert "hidden" in group["attrs"], "결과가 없을 때는 숨어 있습니다"
    parents = [p["attrs"].get("class", "") for p in group["parents"]]
    assert "table-actions" in parents, "개체 표 위 [빼기][되살리기] 묶음 안에 둡니다"
    flags = []
    for key in ("pick-odd-button", "pick-short-button"):
        button = ids[key]
        attrs = button["attrs"]
        assert button["tag"] == "button" and attrs["type"] == "button" and "disabled" in attrs
        assert set(attrs["class"].split()) == {"btn", "mark-pick-button"}, "보통 버튼(채우지 않음)입니다"
        assert "mark-pick" in [p["attrs"].get("id") for p in button["parents"]]
        flags.append(attrs["data-flag"])
    # 결과가 없을 때의 글(app.js 가 개수에 맞춰 다시 넣는 것과 같은 꼴): 기호는 화면 읽기에서 숨기고 이름은 aria-label
    texts = [(x["attrs"].get("class"), x["attrs"].get("aria-hidden"), x["text"].strip()) for x in page.elements
             if ids["pick-odd-button"] in x["parents"] or ids["pick-short-button"] in x["parents"]]
    assert texts == [("mark-pick-glyph", "true", qa.ODD_MARK), ("mark-pick-name", None, "모양 다름"),
                     ("mark-pick-count", None, "0"),
                     ("mark-pick-glyph", "true", qa.SHORT_MARK), ("mark-pick-name", None, "싸라기 의심"),
                     ("mark-pick-count", None, "0")]
    assert ids["pick-odd-button"]["attrs"]["aria-label"] == "모양 다름 0개 고르기"
    assert ids["pick-short-button"]["attrs"]["aria-label"] == "싸라기 의심 0개 고르기"
    assert flags == [pipeline.ODD_SHAPE_FLAG, pipeline.SHORT_PIECE_FLAG]
    html = read_text(INDEX_HTML)
    assert html.index('id="mark-pick"') < html.index('id="table-count"') < html.index('id="exclude-button"'), \
        "Tab 차례: 단추 둘 → [빼기] → [되살리기]"


def test_기호와_뜻은_QA_그림과_엔진과_같음():
    js = read_text(APP_JS)
    picks = re.findall(r"\{flag: '(\w+)', glyph: '(.)', button: '([\w-]+)'", js)
    assert picks == [(pipeline.ODD_SHAPE_FLAG, qa.ODD_MARK, "pick-odd-button"),
                     (pipeline.SHORT_PIECE_FLAG, qa.SHORT_MARK, "pick-short-button")]
    assert "odd_shape: '모양 다름'," in js and "short_piece: '싸라기 의심'," in js
    # 기존 표시의 뜻은 그대로
    for line in ("split: '분리로 생김',", "edge: '테두리에 닿음',", "split_suspect: '분리 의심',"):
        assert line in js
    assert "markPickName: (name, n) => name + ' ' + n + '개 고르기'," in js
    # 잠금은 [빼기]와 같은 값을 받습니다
    body = js[js.index("function updateTableTools()"):js.index("function canBoxSelect()")]
    assert "setDisabled($('exclude-button'), !canExclude || locked, ['object-table']);" in body
    assert "syncMarkPick(locked);" in body


def test_표시를_세는_레시피와_SG_를_재는_레시피가_같음():
    """화면은 결과의 sg_measured 로 '표시를 세는 레시피'인지 가립니다(app.js markRecipeResult). 그 근거가 깨지면 알립니다."""
    assert tuple(pipeline.OBJECT_MARK_RECIPES) == tuple(pipeline.SG_RECIPES) == ("종자",)
    js = read_text(APP_JS)
    body = js[js.index("function markRecipeResult(result)"):js.index("function markedLabels(flag)")]
    assert "result.sg_measured === true" in body


def test_좁은_창에서는_기호와_개수만():
    rules = css_rules(strip_css_comments(read_text(APP_CSS)))
    plain = {sel: d for media, sel, d in rules if media == ""}
    wide = {sel: d for media, sel, d in rules if media == "@media (min-width: 1520px)"}
    assert plain[".mark-pick-name"] == {"display": "none"}
    assert wide[".mark-pick-name"] == {"display": "inline"}
    assert plain[".mark-pick[hidden]"] == {"display": "none"}
    css = strip_css_comments(read_text(APP_CSS))
    block = css[css.index(".mark-pick {"):css.index("}", css.index(".mark-pick {"))]
    assert "background" not in block and "accent" not in block, "묶음에 바탕·강조색을 깔지 않습니다"


def test_사진_보기의_번호_옆_글자는_QA_그림과_같음():
    js = read_text(VIEWER_JS)
    found = re.search(r"var INLINE_MARKS = \[([^\]]*)\];", js)
    assert found
    marks = re.findall(r"'([^']*)'", found.group(1))
    assert marks == [qa.CAUTION_MARK, qa.ODD_MARK, qa.SHORT_MARK]
    assert "sprite('num', String(o.label), INLINE_MARKS.indexOf(o.mark) >= 0 ? o.mark : '')" in js
    assert "return o.dashed ? STYLE_DASH : STYLE_SOLID;" in js
    # '△'·'싸' 가 붙어도 번호만이면 보였을 알약은 숨지 않습니다(맞춤 배율의 짧은 조각. 흐름 시험이 픽셀로 봄)
    assert "var FIT_NUMBER_ONLY = ['%s', '%s'];" % (qa.ODD_MARK, qa.SHORT_MARK) in js
    assert "labelFits(fitWidth(o, sp), sp.h, o.inset, o.x1 - o.x0, o.y1 - o.y0, zoom)" in js
    assert "var DASH_FLAGS = ['split', 'edge', 'split_suspect'];" in js
    assert set(qa.CAUTION_FLAGS) | {qa.SUSPECT_FLAG} == {"split", "edge", "split_suspect"}


@pytest.mark.parametrize("row, dashed", [
    ({"flags": ["odd_shape"], "mark": "△"}, False),
    ({"flags": ["short_piece"], "mark": "싸"}, False),
    ({"flags": ["odd_shape", "short_piece"], "mark": "△"}, False),
    ({"flags": ["split", "odd_shape"], "mark": "△"}, True),
    ({"flags": ["edge", "short_piece"], "mark": "싸"}, True),
    ({"flags": ["split_suspect", "odd_shape"], "mark": "?"}, True),
    ({"flags": ["split"], "mark": "!"}, True),
    ({"flags": [], "mark": ""}, False),
    ({"mark": "!"}, True),            # flags 가 없는 예전 꼴: 글자로 봄
    ({"mark": "?"}, True),
    ({"mark": ""}, False),
])
def test_점선은_표시_목록으로_정함(tmp_path, row, dashed):
    payload = {"rows": [dict(row, label=1, bbox=[0, 0, 10, 10], anchor=[5, 5], area_px=100)]}
    out = run_js(tmp_path, "const items = V.prepareObjects(input.rows, null);\n"
                           "out = items.map((o) => ({dashed: o.dashed, mark: o.mark}));", payload)
    assert out == [{"dashed": dashed, "mark": row["mark"]}]
    # 서버의 글자(rows[].mark)와 같은 우선순위인지도 함께(flags 가 있는 행)
    if "flags" in row:
        assert qa.mark_for_flags(row["flags"]) == row["mark"]


def test_표_도구_줄_맞추기_4_5단계의_덩어리와_차례():
    """재수정 3차(독립 재확인 R2 의 V2-01 남은 경우, docs/DECISIONS.md 재수정 3차 H-1): 단계는 다섯이고 차례가 정해져 있습니다.
    개수 글·[빼기]·[되살리기]는 .table-actions 안의 덩어리 .table-actions-main 에 들고, 그 덩어리는 보통 상자를 만들지 않아
    (display: contents) 0~3단계 배치가 예전 그대로입니다. 4단계(.is-mark-lift)에서만 오른쪽 묶음의 상자를 풀어 [표시로 고르기]
    묶음을 정의 단추 줄 오른쪽 끝으로, 덩어리를 그 아랫줄 오른쪽으로 둡니다. 4단계는 수를 다시 보이고 5단계가 다시 숨깁니다.
    요소를 옮기지 않으므로 HTML 차례(= Tab 차례)는 묶음 → 개수 글 → [빼기] → [되살리기] 그대로입니다. 실제 배치는
    tests/integration/test_app_mark_fit_e2e.py 가 봅니다."""
    js = read_text(APP_JS)
    assert ("const TOOLS_FIT_STEPS = ['is-mark-compact', 'is-mark-headless', 'is-mark-tight', 'is-mark-lift', "
            "'is-mark-lift-tight'];") in js
    page = page_of(read_text(INDEX_HTML))
    ids = by_id(page)
    mains = [e for e in page.elements if "table-actions-main" in (e["attrs"].get("class") or "").split()]
    assert len(mains) == 1
    main = mains[0]
    assert main["tag"] == "div" and "role" not in main["attrs"], "역할이 없는 덩어리(화면 읽기에 드러나지 않음)"
    assert "table-actions" in [p["attrs"].get("class", "") for p in main["parents"]]
    for key in ("table-count", "exclude-button", "include-button"):
        assert main in ids[key]["parents"], key
    assert main not in ids["mark-pick"]["parents"]
    html = read_text(INDEX_HTML)
    assert html.index('id="mark-pick"') < html.index('class="table-actions-main"') < html.index('id="table-count"') \
        < html.index('id="exclude-button"') < html.index('id="include-button"')
    rules = css_rules(strip_css_comments(read_text(APP_CSS)))
    top = {sel: d for media, sel, d in rules if media == ""}
    assert top[".table-actions-main"] == {"display": "contents"}
    lift = ".table-tools.has-mark-pick.is-mark-lift"
    assert top[lift] == {"column-gap": "4px"}
    assert top[lift + " .table-actions"] == {"display": "contents"}
    assert top[lift + " .mark-pick"] == {"margin-left": "auto"}
    main_rule = top[lift + " .table-actions-main"]
    assert (main_rule["display"], main_rule["flex-wrap"], main_rule["justify-content"], main_rule["margin-left"],
            main_rule["gap"]) == ("flex", "wrap", "flex-end", "auto", "4px")
    assert top[lift + " .mark-pick-count"] == {"display": "inline"}
    assert top[".table-tools.has-mark-pick.is-mark-lift-tight .mark-pick-count"] == {"display": "none"}
    # 4단계의 '수 보임'은 3단계의 '수 숨김' 뒤에, 5단계의 '수 숨김'은 그 뒤에 있어야 이깁니다(선택자 무게가 같음)
    order = [sel for media, sel, d in rules if media == ""]
    tight = next(i for i, sel in enumerate(order) if ".is-mark-tight .mark-pick-count" in sel)
    assert tight < order.index(lift + " .mark-pick-count") \
        < order.index(".table-tools.has-mark-pick.is-mark-lift-tight .mark-pick-count")
