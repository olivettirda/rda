"""사진 위 SG 길이·폭 선과 SG 내보내기의 화면 쪽 약속(SG 화면 단계 C, 2026-12-10).

실제 브라우저로 픽셀까지 보는 시험은 tests/integration/test_app_sg_e2e.py 에 있습니다. 여기서는 브라우저 없이
    - viewer.js 의 prepareObjects 가 서버의 rows[].sg_lines 를 사진 좌표 선(+0.5)으로 바꾸는지, 틀린 자료는 버리는지(node)
    - app.js·index.html·viewer.js 의 글에 약속이 들어 있는지(정의를 실어 보내기, QA 선 줄, 새 색 없음)
를 봅니다. node 가 없으면 node 시험은 test_app_viewer_js 와 같이 건너뛰거나(PLANTIMG_REQUIRE_BROWSER=1 이면) 실패합니다.
"""

import os
import re

import pytest

from tests.unit.test_app_viewer_js import run_js

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATIC = os.path.join(ROOT, "plantimg", "app", "static")


def _read(name):
    with open(os.path.join(STATIC, name), encoding="utf-8") as f:
        return f.read()


_LINES_JS = r"""
const rows = input.rows.map((r, i) => Object.assign({ label: i + 1, bbox: [0, 0, 10, 10], anchor: [5, 5] }, r));
const items = V.prepareObjects(rows, new Map());
out = items.map((o) => (o.lines === null ? null : { type: o.lines.constructor.name, values: Array.from(o.lines) }));
"""


def test_SG_선은_픽셀_가운데_좌표에_0_5를_더한_사진_좌표이다(tmp_path):
    """sg_lines 는 OpenCV 방식(픽셀 가운데가 정수) 좌표입니다. 사진 보기는 픽셀 모서리가 정수이므로 0.5 를 더합니다.
    순서: 길이 선(L) 두 끝, 폭 선(W) 두 끝."""
    rows = [{"sg_lines": {"L": [[380, 1050], [520, 1050]], "W": [[450, 1020], [450, 1080]],
                          "CG": [450.0, 1050.0], "IS": [450.0, 1050.0]}},
            {"sg_lines": {"L": [[1626, 57], [1684, 276]], "W": [[1687, 137.13698630136986], [1612, 157]]}}]
    got = run_js(tmp_path, _LINES_JS, {"rows": rows})
    assert got[0] == {"type": "Float64Array", "values": [380.5, 1050.5, 520.5, 1050.5, 450.5, 1020.5, 450.5, 1080.5]}
    assert got[1]["type"] == "Float64Array"
    assert got[1]["values"] == [1626.5, 57.5, 1684.5, 276.5, 1687.5, 137.13698630136986 + 0.5, 1612.5, 157.5]


@pytest.mark.parametrize("sg_lines", [
    None,                                                     # 잴 수 없는 물체(서버가 null)
    "L",                                                      # 객체가 아님
    {"L": [[0, 0], [1, 1]]},                                  # 폭 선 없음
    {"L": [[0, 0]], "W": [[0, 0], [1, 1]]},                   # 끝점 하나
    {"L": [[0, 0], [1, 1], [2, 2]], "W": [[0, 0], [1, 1]]},   # 끝점 셋
    {"L": [[0, 0], [1]], "W": [[0, 0], [1, 1]]},              # 좌표 하나
    {"L": [[0, 0], [1, 1]], "W": [[0, "1"], [1, 1]]},         # 글자 좌표
    {"L": [[0, 0], [1, 1]], "W": [[0, None], [1, 1]]},        # 빈 좌표
])
def test_틀린_SG_선_자료는_버리고_선을_그리지_않는다(tmp_path, sg_lines):
    row = {} if sg_lines is None else {"sg_lines": sg_lines}
    got = run_js(tmp_path, _LINES_JS, {"rows": [row, {"sg_lines": sg_lines}]})
    assert got == [None, None]


def test_무한대_좌표도_버린다(tmp_path):
    # JSON 에는 Infinity 가 없으므로 JS 안에서 만듭니다
    body = r"""
const items = V.prepareObjects([{ label: 1, bbox: [0, 0, 2, 2], sg_lines: { L: [[0, 0], [Infinity, 1]], W: [[0, 0], [1, NaN]] } }],
                               new Map());
out = [items[0].lines];
"""
    assert run_js(tmp_path, body) == [None]


# ---------------------------------------------------------------------------
# 글로 보는 약속
# ---------------------------------------------------------------------------

def _function_body(source, name):
    start = source.index("function %s(" % name)
    depth = 0
    for i in range(source.index("{", start), len(source)):
        depth += {"{": 1, "}": -1}.get(source[i], 0)
        if depth == 0:
            return source[start:i + 1]
    raise AssertionError(name)


def test_사진_위_선은_윤곽_색_토큰만_쓰고_새_색이_없다():
    """DESIGN.md 2.4: 계측 선은 윤곽선과 같은 흰 선 + 검정 테두리입니다. 그리는 함수에 색 값을 직접 적지 않습니다."""
    body = _function_body(_read("viewer.js"), "drawMeasureLines")
    assert "style.outline" in body and "style.outlineOuter" in body
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", body)
    assert "o.userExcluded" in body, "내가 뺀 물체에는 그리지 않습니다"
    # 굵기: 흰 2·⌊윤곽 흰 선/4⌋+1, 검정 max(1, ⌊흰/2⌋)(qa._measure_line_widths 와 같은 식)
    assert "s.measureWhite = 2 * Math.floor(Math.max(2, s.outlinePx) / 4) + 1;" in _read("viewer.js")
    assert "s.measureBlack = Math.max(1, Math.floor(s.measureWhite / 2));" in _read("viewer.js")


def test_선은_윤곽을_켰을_때만_그리고_윤곽_흰_선_밑에_그린다():
    body = _function_body(_read("viewer.js"), "drawOverlay")
    call = body.index("drawMeasureLines(ctx, vis, a, ox, oy)")
    assert "show.measureLines && show.outlines" in body[max(0, call - 200):call]
    # 물체 안을 지운 뒤(destination-out), 윤곽의 안쪽(흰) 선과 번호 알약을 그리기 전
    assert body.index("destination-out") < call
    assert call < body.index("strokeLine(list, lines[s], (lines[s].w - half[s]) * u)")
    assert call < body.index("drawLabel(ctx, o, sp, a, ox, oy)")


def test_SG_를_볼_때만_선을_켜고_내보내기에_보이는_정의를_싣는다():
    app = _read("app.js")
    sync = _function_body(app, "syncMeasureLines")
    assert "state.definition === SG_DEFINITION" in sync and "sg_measured" in sync
    assert "viewerCall('setOptions', {measureLines: on})" in sync
    export = _function_body(app, "startExport")
    assert "body.definition = shownDefinition" in export
    assert "const shownDefinition = definition || state.definition || null;" in export
    # 분석이 끝나기를 기다렸다 내보낼 때도 누른 때의 정의로 내보냅니다
    assert export.count("state.exportAfter.definition = shownDefinition;") == 2
    assert "startExport(after.imageIds || undefined, after.definition || undefined)" in app
    assert "exportQaLines: 'QA 그림에 SG 길이·폭 선을 넣었습니다.'" in app


def test_마지막_내보내기_칸에_QA_선_줄이_숨은_채로_있다():
    html = _read("index.html")
    assert re.search(r'<p class="note" id="export-qa-lines" hidden></p>', html)
    section = html[html.index('id="export-section"'):]
    assert section.index('id="export-file-count"') < section.index('id="export-qa-lines"')
    render = _function_body(_read("app.js"), "renderExport")
    assert "last.qa_lines === true" in render and "qaLines.hidden = last.qa_lines !== true;" in render
