"""사각형 고르기(Phase 10 P10-5)의 화면 틀을 브라우저 없이 봅니다(docs/DECISIONS.md '2026-12-22 Phase 10' 갈래 S1).

브라우저로 실제로 끌어 보는 흐름은 tests/integration/test_app_box_select_e2e.py 가 봅니다. 이 파일은 node·Playwright 가 없는
PC 에서도 도는 약속(단추의 이름·설명, 아이콘, 넓은 창 규칙, 사진 위 사각형의 토큰, 사진 보기 계약)을 봅니다.
"""

import os
import re

from tests.unit.test_app_static_ui import (APP_CSS, APP_JS, ICONS_DIR, INDEX_HTML, STATIC_DIR, _Collector, by_id,
                                          css_rules, read_text, strip_css_comments)

VIEWER_JS = os.path.join(STATIC_DIR, "viewer.js")


def page_of(text):
    c = _Collector()
    c.feed(text)
    c.close()
    assert c.problems == [] and c.stack == []
    return c


def test_단추는_도구_줄의_켜고_끄는_단추이고_이름과_설명이_있음():
    page = page_of(read_text(INDEX_HTML))
    ids = by_id(page)
    button = ids["box-select-button"]
    attrs = button["attrs"]
    assert button["tag"] == "button" and attrs["type"] == "button"
    assert "view-tools" in [p["attrs"].get("id") for p in button["parents"]], "사진 보기 도구 줄 안에 둡니다"
    assert attrs["aria-pressed"] == "false" and "disabled" in attrs, "처음에는 꺼져 있고 결과가 없으면 누를 수 없습니다"
    assert attrs["aria-label"] == "사각형 고르기"
    assert attrs["title"].endswith("Esc를 누르면 끕니다.") and "Shift" in attrs["title"]
    classes = attrs["class"].split()
    assert {"btn", "btn-quiet", "btn-toggle", "box-select-button"} <= set(classes)


def test_아이콘과_넓은_창에서만_보이는_글():
    assert os.path.isfile(os.path.join(ICONS_DIR, "box-select.svg"))
    rules = css_rules(strip_css_comments(read_text(APP_CSS)))
    plain = {sel: d for media, sel, d in rules if media == ""}
    wide = {sel: d for media, sel, d in rules if media == "@media (min-width: 1240px)"}
    assert plain[".icon-box-select"]["mask-image"] == 'url("/static/icons/box-select.svg")'
    assert plain[".view-tools .btn.btn-toggle.box-select-button"] == {"width": "32px", "padding": "0"}
    assert plain[".box-select-text"] == {"display": "none"}
    assert wide[".box-select-text"] == {"display": "inline"}
    assert wide[".view-tools .btn.btn-toggle.box-select-button"] == {"width": "auto", "padding": "0 12px"}
    # [색 범주]가 붙은 1100 px 도구 줄이 한 줄이도록 좁은 창에서는 구분선 여백이 0, 넓은 창에서는 예전 4 px
    assert plain[".view-tools.has-categories .tools-line"] == {"margin": "0"}
    assert wide[".view-tools.has-categories .tools-line"] == {"margin": "0 4px"}


def test_사진_위_사각형은_고른_물체의_토큰만_씀():
    js = read_text(VIEWER_JS)
    assert "boxLine: color('--photo-selected')" in js
    assert "boxOuter: color('--photo-selected-outer')" in js
    assert "boxLinePx: number('--photo-outline-px', 2)" in js
    body = js[js.index("function drawBox("):js.index("function drawLabel(")]
    assert "fill" not in body.replace("fillStyle", ""), "사각형 안은 채우지 않습니다"
    assert not re.search(r"#[0-9A-Fa-f]{3,8}\b|rgba?\(", body), "색은 토큰으로만"


def test_사진_보기_계약은_그대로이고_방식에_box_가_더해짐():
    js = read_text(VIEWER_JS)
    assert "mode = next === 'points' || next === 'box' ? next : 'pan';" in js
    app = read_text(APP_JS)
    # 사각형 고르기는 새 메서드·생성 옵션 없이 setMode 와 onSelect(info.box)로만 잇습니다
    assert "viewerCall('setMode', 'box')" in app
    assert "if (info && info.box) {" in app
    assert "on('box-select-button', 'click', toggleBox);" in app
