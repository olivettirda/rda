"""사진 위 SG 길이·폭 선과 SG 내보내기의 화면 쪽 약속(SG 화면 단계 C, 2026-12-10).

실제 브라우저로 픽셀까지 보는 시험은 tests/integration/test_app_sg_e2e.py 에 있습니다. 여기서는 브라우저 없이
    - viewer.js 의 prepareObjects 가 서버의 rows[].sg_lines 를 사진 좌표 선(+0.5)으로 바꾸는지, 틀린 자료는 버리는지(node)
    - app.js·index.html·viewer.js 의 글에 약속이 들어 있는지(정의를 실어 보내기, QA 선 줄, 새 색 없음)
를 봅니다. node 가 없으면 node 시험은 test_app_viewer_js 와 같이 건너뛰거나(PLANTIMG_REQUIRE_BROWSER=1 이면) 실패합니다.

글로 보는 약속은 같은 뜻으로 고쳐 쓰면(변수 이름, 식의 항 순서, 같은 뜻의 다른 조건) 깨지지 않게 정규식이나 식의 값으로
봅니다(SG 화면 재수정 VT-04). 동작 자체(선을 켜고 끄기, 내보낸 정의, QA 선 줄)는 흐름 시험이 실제 화면에서 봅니다.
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
    assert re.search(r"\bo\.userExcluded\b", body), "내가 뺀 물체에는 그리지 않습니다"


def test_선_굵기_식은_QA_그림과_같은_값을_낸다(tmp_path):
    """굵기: 흰 2·⌊윤곽 흰 선/4⌋+1, 검정 max(1, ⌊흰/2⌋)(plantimg.qa._measure_line_widths). viewer.js 의 readStyle 에 적힌
    두 식을 떼어 node 로 셈해, 윤곽 흰 선 1~20 px 에서 QA 그림의 식과 값이 같은지 봅니다(글자 그대로 보지 않습니다.
    SG 화면 재수정 VT-04: 항 순서만 바꿔도 깨졌습니다)."""
    from plantimg.qa import _measure_line_widths

    viewer = _read("viewer.js")
    white = re.search(r"s\.measureWhite\s*=\s*([^;]+);", viewer).group(1)
    black = re.search(r"s\.measureBlack\s*=\s*([^;]+);", viewer).group(1)
    body = ("out = input.ks.map((k) => { const s = { outlinePx: k }; s.measureWhite = %s; s.measureBlack = %s; "
            "return [s.measureWhite, s.measureBlack]; });" % (white, black))
    ks = list(range(1, 21))
    got = run_js(tmp_path, body, {"ks": ks})
    assert got == [list(_measure_line_widths(k)) for k in ks]


def test_선은_윤곽을_켰을_때만_그리고_윤곽_흰_선_밑에_그린다():
    """윤곽을 끄면(고른 물체가 있어도) 선이 없다는 것은 흐름 시험(test_윤곽을_끈_채_물체를_골라도_선이_없다)이 픽셀로
    봅니다(SG 화면 재수정 VT-03). 여기서는 그리는 차례만 봅니다: 물체 안을 지운 뒤(destination-out), 윤곽의 안쪽(흰) 선과
    번호 알약을 그리기 전. 선 끝이 윤곽 흰 선 밑에 들어가야 200 % 에서 선 끝이 윤곽에 닿아 보입니다."""
    body = _function_body(_read("viewer.js"), "drawOverlay")
    call = re.search(r"drawMeasureLines\(", body).start()
    guard = body[max(0, call - 200):call]
    assert re.search(r"show\.measureLines\s*&&\s*show\.outlines|show\.outlines\s*&&\s*show\.measureLines", guard)
    assert body.index("destination-out") < call
    assert call < re.search(r"strokeLine\(\s*list,\s*lines\[s\],\s*\(\s*lines\[s\]\.w\s*-\s*half\[s\]\s*\)", body).start()
    assert call < re.search(r"drawLabel\(", body).start()


def test_SG_를_볼_때만_선을_켜고_내보내기에_보이는_정의를_싣는다():
    """동작은 흐름 시험이 봅니다(정의를 옮기면 선이 켜지고 꺼짐, 세기를 고치자마자 누른 내보내기는 누를 때 보던 SG 로).
    여기서는 이어진 곳만 정규식으로 봅니다(변수 이름을 바꿔도 깨지지 않게. SG 화면 재수정 VT-04)."""
    app = _read("app.js")
    sync = re.sub(r"\s+", " ", _function_body(app, "syncMeasureLines"))
    assert "state.definition === SG_DEFINITION" in sync and "sg_measured" in sync
    assert re.search(r"viewerCall\('setOptions', \{ ?measureLines: \w+ ?\}\)", sync)
    # 누를 때 받은 정의가 지금 정의보다 먼저이고, 그 정의를 실을 것(payload)에 담아 규칙에 넘깁니다(이어 내보내기에서 누른
    # 때의 정의로). 순서와 무관한 구조(PHASE4_PLAN 24장)부터 이어 내보내기의 두 갈래(도는 중 / 숫자 기다림)는 규칙이 걸어 두고
    # 그 payload 를 그대로 돌려줍니다(test_app_sync_rules.py 의 test_이어_내보내기는_도는_중을_먼저_보고_…)
    start = re.sub(r"\s+", " ", _function_body(app, "startExport"))
    assert re.search(r"definition: definition \|\| state\.definition\b", start)
    assert re.search(r"runSync\(\{t: 'export', [^;]*payload: payload", start)
    # 내보내기 실행기는 받은 payload 의 정의를 싣습니다
    export = re.sub(r"\s+", " ", _function_body(app, "sendExport"))
    assert re.search(r"body\.definition = payload\.definition", export)
    assert "exportQaLines: 'QA 그림에 SG 길이·폭 선을 넣었습니다.'" in app


def test_마지막_내보내기_칸에_QA_선_줄이_숨은_채로_있다():
    html = _read("index.html")
    assert re.search(r'<p class="note" id="export-qa-lines" hidden></p>', html)
    section = html[html.index('id="export-section"'):]
    assert section.index('id="export-file-count"') < section.index('id="export-qa-lines"')
    # 보이고 숨는 것은 흐름 시험이 봅니다(SG 로 내보내면 보이고 Feret 이면 숨음). 여기서는 qa_lines 를 보고 숨김을 정하는지만
    # 봅니다(같은 뜻의 다른 조건으로 고쳐 써도 깨지지 않게. SG 화면 재수정 VT-04)
    render = re.sub(r"\s+", " ", _function_body(_read("app.js"), "renderExport"))
    assert re.search(r"qaLines\.hidden = [^;]*\bqa_lines\b", render)
