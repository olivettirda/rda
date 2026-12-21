"""용지 축척 칸(Phase 9 갈래 S 설계 4)의 정적 검사: index.html 의 칸·이름표, app.js 의 잠금·보내는 본문·기본값.

브라우저를 띄우지 않습니다. 실제로 눌러 보는 흐름은 tests/integration/test_app_paper_e2e.py 가 봅니다.
기대값의 출처: BRIEF 갈래 S 설계 4('용지 가로 [210] × 세로 [297] mm [적용]', dpi 칸과 같은 잠금 규칙, 채우지 않은 버튼),
session.PAPER_A4_MM(서버의 기본 용지).
"""

import os
import re
import sys

import pytest

from plantimg.app.session import PAPER_A4_MM

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_app_static_ui import APP_JS, INDEX_HTML, _Collector, by_id, has_class, read_text  # noqa: E402

PAPER_IDS = ("paper-width-input", "paper-height-input", "paper-apply-button")


@pytest.fixture(scope="module")
def page():
    c = _Collector()
    c.feed(read_text(INDEX_HTML))
    c.close()
    assert c.problems == [] and c.stack == []
    return c


@pytest.fixture(scope="module")
def js():
    return read_text(APP_JS)


def test_용지_칸은_축척_구획의_dpi_줄_다음(page):
    ids = by_id(page)
    for name in PAPER_IDS + ("paper-label",):
        assert name in ids, name
        assert re.fullmatch(r"[a-z]+(-[a-z]+)+", name)
    width, height, button = (ids[n] for n in PAPER_IDS)
    for el in (width, height, button):
        assert any(p["attrs"].get("id") == "scale-section" for p in el["parents"]), el
    # 한 줄(field-row) 안에 '용지' [가로] × [세로] mm [적용] 순서
    row = width["parents"][-1]
    assert has_class(row, "field-row") and row is height["parents"][-1] and row is button["parents"][-1]
    assert row["attrs"].get("role") == "group" and row["attrs"].get("aria-labelledby") == "paper-label"
    kids = [e for e in page.elements if e["parents"] and e["parents"][-1] is row]
    assert [(e["tag"], e["attrs"].get("id") or e["text"].strip()) for e in kids] == [
        ("span", "paper-label"), ("input", "paper-width-input"), ("span", "×"), ("input", "paper-height-input"),
        ("span", "mm"), ("button", "paper-apply-button")]
    assert ids["paper-label"]["text"].strip() == "용지"
    assert width["attrs"]["aria-label"] == "용지 가로(mm)" and height["attrs"]["aria-label"] == "용지 세로(mm)"
    assert (width["attrs"]["placeholder"], height["attrs"]["placeholder"]) == ("가로", "세로")
    assert width["attrs"]["title"] == "용지 가로(mm)" and height["attrs"]["title"] == "용지 세로(mm)"
    for el in (width, height):
        assert has_class(el, "text-input") and el["attrs"].get("type") == "text"
        assert el["attrs"].get("inputmode") == "decimal"
    # 버튼은 dpi 줄의 [적용]과 같은 채우지 않은 버튼(새 색·새 꼴 없음)
    assert button["attrs"]["class"] == ids["dpi-apply-button"]["attrs"]["class"] == "btn"
    assert button["text"].strip() == "적용" and button["attrs"].get("type") == "button"
    # dpi 줄 바로 다음, 버튼 줄(자로 정하기·파일 값 쓰기·…) 앞
    order = [e["attrs"].get("id") for e in page.elements if e["attrs"].get("id")]
    assert order.index("dpi-apply-button") < order.index("paper-label") < order.index("scale-ruler-button")
    for name in ("dpi-input", "scale-ruler-button", "scale-file-button", "scale-none-button", "scale-folder-button"):
        assert name in ids, "기존 칸은 그대로 둡니다: " + name


def test_용지_칸은_dpi_칸과_같이_잠김(js):
    ids = re.findall(r"'([a-z-]+)'", re.search(r"const EXPORT_LOCK_IDS = \[([^\]]+)\];", js).group(1))
    for name in PAPER_IDS:
        assert name in ids, name
    assert "dpi-input" in ids
    # 버튼의 잠금은 setDisabled 를 거칩니다(초점을 가진 채 잠기면 돌려줄 자리)
    assert re.search(r"setDisabled\(\$\('paper-apply-button'\)", js)
    assert "$('paper-apply-button').disabled =" not in js


def test_보내는_본문과_기본_용지(js):
    m = re.search(r"const PAPER_DEFAULT_MM = \[(\d+(?:\.\d+)?), (\d+(?:\.\d+)?)\];", js)
    assert m and (float(m.group(1)), float(m.group(2))) == tuple(PAPER_A4_MM)
    assert "putScale({method: 'paper', paper_mm: [width, height]})" in js
    body = js[js.index("function applyPaper()"):js.index("\n  }\n", js.index("function applyPaper()"))]
    assert "parseNumber($('paper-width-input').value)" in body and "parseNumber($('paper-height-input').value)" in body
    # 용지 축척의 출처 글은 줄이지 않습니다('A4 용지 가정(210 × 297 mm)'의 괄호가 가정한 크기)
    assert "'출처: ' + sourceText(scale)" in js
    assert re.search(r"function sourceText\(scale\) \{\n\s+return scale\.method === 'paper' \? String\(scale\.source", js)
    # 엔터·적용 버튼·입력 배선
    for name in ("paper-width-input", "paper-height-input"):
        assert name in js[js.index("for (const id of ['paper-width-input', 'paper-height-input'])"):][:400]
    assert "onEnter(id, applyPaper);" in js and "on('paper-apply-button', 'click', applyPaper);" in js
    # 서버가 받은 뒤에만 칸을 서버 값으로 맞춥니다(틀린 값은 칸에 남겨 고치게)
    put = js[js.index("async function putScale(body)"):]
    put = put[:put.index("\n  }\n")]
    assert put.index("state.paperSync = true;") > put.index("answer = await")
