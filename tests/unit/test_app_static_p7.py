"""모두 분석(Phase 7) 화면 틀의 정적 검사: index.html·app.js·app.css 를 파이썬으로 봅니다(DESIGN_P7 7.5).

브라우저를 띄우지 않습니다(화면을 실제로 눌러 보는 흐름은 tests/integration/test_app_batch_e2e.py).
기대값의 출처: DESIGN_P7 6장(화면), 6.6(잠금과 바꾸는 요청 함수 표), 6.8(화면 글 한 표), 7.5(정적 시험).
글은 설계의 글을 이 파일에 그대로 적었습니다(구현의 상수를 쓰지 않습니다).
"""

import os
import re
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_app_sg_ui import js_function  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
STATIC = os.path.join(ROOT, "plantimg", "app", "static")
SESSION_PY = os.path.join(ROOT, "plantimg", "app", "session.py")

# 6.8 의 화면 글 가운데 app.js 에 있는 것(글자 그대로 한 번씩)
SCREEN_TEXTS = [
    "'모두 분석'", "'분석 시작'", "'멈추기'", "'모두 다시 시도'", "'접기'",
    "'모두 분석하는 중'",
    "'지금 사진까지 분석하고 멈춥니다.'",
    "'모두 분석하는 중에는 바꿀 수 없습니다. [멈추기]를 누르거나 끝난 뒤에 다시 해 주십시오.'",
    "'표본색을 모두 찍은 뒤에 모두 분석할 수 있습니다.'",
    "'그리던 영역을 닫거나 지운 뒤에 모두 분석할 수 있습니다.'",
    "'사진이 그사이 바뀌어 시작하지 않았습니다. [모두 분석]을 다시 눌러 주십시오.'",
    "'축척은 사진마다 자기 것을 씁니다.'",
    "'분석할 사진이 없습니다. 열린 사진을 모두 지금 설정으로 분석했습니다.'",
]
# 6.8 의 TEXT 키와 그 키가 만드는 글(n 을 넣어 이어 붙인 꼴)
TEXT_FORMS = {
    "batchMore": "나머지 %d장 보기",
    "batchNotDone": "남은 사진 %d장은 분석하지 않았습니다.",
    "batchNow": "지금: %s",
    "batchFailHead": "실패 목록 %d장",                  # 검증 재수정 U7: 진행 줄의 '실패 N장'과 구별
    "batchPlanAlready": "이미 같은 설정으로 분석한 사진 %d장은 건너뜁니다.",
    "batchPlanCannot": "분석할 수 없는 사진 %d장은 실패 목록에 넣습니다.",
    "batchPlanNoScale": "파일에 해상도가 없는 사진 %d장은 px 로 잽니다. 내보내기 전에 그 사진의 축척을 넣어 주십시오.",
}
# 서버만 만드는 글(app.js 에 있으면 화면이 서버 글에 덧붙일 수 있음, C-14). '표본 찍기를 마쳤습니다.' 같은 다른 글과
# 가르려고 진행 글의 꼬리(' · …')로 봅니다
SERVER_ONLY = [" · 마쳤습니다", " · 멈췄습니다", " · 멈추는 중", " · 끊겼습니다", "모두 분석하는 중이라 받지 않았습니다."]

# 6.6 의 바꾸는 요청 함수 표(2판 칸): 함수 → 몸통에 있어야 할 막는 글
LOCKED = {
    "chooseRecipe": "exportLocked()",
    "reanalyzeWithCurrentRecipe": "exportLocked()",
    "removeImage": "exportLocked()",
    "putScale": "exportLocked()",
    "applyScaleToFolder": "exportLocked()",
    "saveRecipe": "exportLocked()",
    "startAnalysis": "exportLocked()",
    "editRequest": "exportLocked()",
    "postRegions": "frozenBy()",
    "startExport": "frozenBy()",
    # 모두 분석 자신: 내보내는 중이거나 이미 도는 중이면 시작·다시 시도를 보내지 않습니다
    "startBatch": "exportLocked()",
    "retryBatch": "exportLocked()",
    # Phase 11 [표본 자동 찍기](P11-D): 레시피·표본·분석을 함께 바꾸는 요청
    "suggestSamples": "exportLocked()",
}
# 표본색 요청은 postSamples 가 보내고, 부르는 쪽(addSamplePoint·enterPick·openCategoryAdd 등)과 postSamples 가 막습니다
LOCKED_BY_CALLERS = {"postSamples": ["addSamplePoint", "enterPick", "openCategoryAdd"]}
# 받는 요청(일괄 중에도 서버가 받음, 2.6): 열기·대화상자·폴더 열어 보기·사진 고르기 load·멈추기
ACCEPTED = {"openDialog", "openPaths", "selectImage", "revealExport", "stopBatch"}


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
def css():
    return read(os.path.join(STATIC, "app.css"))


def any_function(js_text, name):
    """'function <name>(' 또는 'async function <name>(' 로 시작하는 함수 하나"""
    m = re.search(r"\n  (?:async )?function %s\(" % re.escape(name), js_text)
    assert m, name
    start = m.start() + 1
    return js_text[start:js_text.index("\n  }\n", start) + 4]


def text_entry(js_text, key):
    start = js_text.index("\n    %s:" % key)
    nxt = re.search(r"\n    (?:[A-Za-z]+:|//)", js_text[start + 1:])
    end = start + 1 + nxt.start() if nxt else js_text.index("\n  };", start)
    return js_text[start:end]


def strings_of(entry):
    parts = re.findall(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"", entry)
    return "".join(a or b for a, b in parts)


def css_rules(css):
    """(선택자, 몸통) 목록(주석은 뺍니다)"""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return [(m.group(1).strip(), m.group(2)) for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css)]


# ---------------------------------------------------------------------------
# 6.1 자리와 정적 HTML
# ---------------------------------------------------------------------------

def test_batch_box_는_하나이고_자리가_맞다(html):
    assert html.count('id="batch-box"') == 1
    i_note = html.index('id="recipe-skipped-note"')
    i_box = html.index('id="batch-box"')
    i_head = html.index('id="file-list-head"')
    assert i_note < i_box < i_head


def test_batch_box_에는_정적_단추와_aria_live_가_없다(html):
    m = re.search(r"<div[^>]*id=\"batch-box\"[^>]*>(.*?)</div>", html, re.S)
    assert m and m.group(1).strip() == ""
    tag = re.search(r"<div[^>]*id=\"batch-box\"[^>]*>", html).group(0)
    assert "aria-live" not in tag
    assert 'class="batch-box"' in tag


# ---------------------------------------------------------------------------
# 경로와 따라가기
# ---------------------------------------------------------------------------

def test_일괄_경로를_쓴다(js_text):
    for route in ("'/api/batch/plan?image_id='", "'/api/batch'", "'/api/batch/stop'"):
        assert route in js_text, route


def test_followBatch_는_사진마다의_작업을_따라가지_않는다(js_text):
    body = any_function(js_text, "followBatch")
    assert "trackAnalysis" not in body
    assert "followJob" not in body
    assert "busyBegin(busyKey)" in body and "'batch:' + batchId" in body
    assert "POLL_MS" in body


def test_refreshCurrent_는_일괄의_사진_작업을_따라가지_않는다(js_text):
    body = any_function(js_text, "refreshCurrent")
    cond = body[:body.index("trackAnalysis(")]
    last_if = cond[cond.rindex("if ("):]
    assert "!info.pending_batch" in last_if
    assert "info.pending_job" in last_if


def test_pending_job_을_읽는_자리(js_text):
    # 일괄 중에 닿는 자리(refreshCurrent)는 pending_batch 를 함께 봅니다. nothingToFollow 는 trackAnalysis 가 밀려난
    # 작업을 다룰 때만 부르고, 일괄의 사진 작업은 trackAnalysis 로 따라가지 않으므로 닿지 않습니다(6.4)
    readers = []
    funcs = [(m.start(), m.group(1)) for m in re.finditer(r"\n  (?:async )?function (\w+)\(", js_text)]
    for m in re.finditer(r"info\.pending_job", js_text):
        readers.append([n for p, n in funcs if p < m.start()][-1])
    assert set(readers) == {"refreshCurrent", "nothingToFollow"}
    assert "nothingToFollow(" in any_function(js_text, "trackAnalysis")


# ---------------------------------------------------------------------------
# 6.6 잠금
# ---------------------------------------------------------------------------

def test_frozenBy_는_따라가기와_서버_상태를_함께_본다(js_text):
    body = js_function(js_text, "frozenBy")
    assert "isBusy('export')" in body
    assert "isBusy('batch:')" in body
    assert "state.batch" in body and "'running'" in body


def test_exportLocked_는_까닭에_맞는_글을_보인다(js_text):
    body = js_function(js_text, "exportLocked")
    assert "frozenBy()" in body
    assert "TEXT.batchBusy" in body and "TEXT.exportBusy" in body


def test_잠금_자리는_frozenBy_를_쓴다(js_text):
    for name in ("renderLocks", "recipeLocked", "updateTableTools", "updateActions", "samplesLocked", "partsLocked",
                 "renderRecipeSave", "renderRuler"):
        assert "frozenBy() !== ''" in js_function(js_text, name), name
    assert "const exporting = frozenBy() !== '';" in js_function(js_text, "renderLocks")
    start = any_function(js_text, "startExport")
    first = start.split("\n")[1].strip()
    assert first == "if (frozenBy() === 'batch') { exportLocked(); return; }      // 모두 분석하는 중(DESIGN_P7 6.6)"
    assert "TEXT.batchBusy" in js_function(js_text, "closeDraft")


def test_일괄이_끝나면_잠금을_다시_그린다(js_text):
    body = js_function(js_text, "busyEnd")
    assert "key.startsWith('batch:')" in body
    assert "renderLocks()" in body


def test_서버의_batch_running_은_한_곳에서_받는다(js_text):
    req = any_function(js_text, "request")
    assert "'batch_running'" in req and "noteBatchRunning(" in req
    rep = js_function(js_text, "reportError")
    i_skip = rep.index("'batch_running'")
    assert rep[i_skip:].lstrip().startswith("'batch_running') {\n      return;")
    assert i_skip < rep.index("setError(")
    note = js_function(js_text, "noteBatchRunning")
    assert "TEXT.batchBusy" in note and "followBatch(" in note


def test_새로_고침에도_따라가기를_시작한다(js_text):
    assert "adoptBatchState(st.batch);" in js_function(js_text, "applyState")
    body = js_function(js_text, "adoptBatchState")
    assert "followBatch(sb.id)" in body and "'running'" in body


def test_바꾸는_요청은_잠금을_거친다(js_text):
    funcs = [(m.start(), m.group(1)) for m in re.finditer(r"\n  (?:async )?function (\w+)\(", js_text)]
    senders = set()
    for m in re.finditer(r"request\('(POST|PUT|DELETE)'", js_text):
        senders.add([n for p, n in funcs if p < m.start()][-1])
    unknown = senders - set(LOCKED) - set(LOCKED_BY_CALLERS) - ACCEPTED
    assert unknown == set(), "표에 없는 바꾸는 요청 함수: %s" % sorted(unknown)
    for name, guard in LOCKED.items():
        assert guard in any_function(js_text, name), name
    for name, callers in LOCKED_BY_CALLERS.items():
        for caller in callers:
            assert "exportLocked()" in any_function(js_text, caller), caller
    # 받는 요청 가운데 [다시 읽기](reload)는 rereadImage 가 막고 selectImage 로 보냅니다(S-01)
    assert "exportLocked()" in any_function(js_text, "rereadImage")


# ---------------------------------------------------------------------------
# 6.8 화면 글
# ---------------------------------------------------------------------------

def test_화면_글은_app_js_에_한_번씩(js_text):
    for text in SCREEN_TEXTS:
        assert js_text.count(text) == 1, text


def test_틀에서_만드는_글(js_text):
    for key, form in TEXT_FORMS.items():
        made = strings_of(text_entry(js_text, key))
        assert made == form.replace("%d", "").replace("%s", ""), key
    lead = strings_of(text_entry(js_text, "batchPlanLead"))
    assert lead == "''의 설정( · )으로 사진 장을 차례로 분석합니다."
    recipe = strings_of(text_entry(js_text, "batchPlanRecipe"))
    assert recipe == "다른 레시피로 분석했거나 다른 레시피가 정해진 사진 장도 '' 다시 분석합니다."


def test_서버_글은_app_js_에_없다(js_text, html):
    for text in SERVER_ONLY:
        assert text not in js_text, text
    for doc in (js_text, html):
        assert "일괄 처리 중" not in doc
    session = read(SESSION_PY)
    for text in SERVER_ONLY[:4]:
        assert text in session, text


def test_단추는_btn_btn_side(js_text):
    body = js_function(js_text, "renderBatch")
    assert "class: 'btn btn-side'" in body
    # 채움(is-primary)은 renderBatch 가 직접 붙이지 않습니다. 확인 상자의 [분석 시작]은 batchBeginButton 에 쥐고
    # applyPrimary 가 채운 단추로 정합니다(Phase 8 P8-15, 사용자 확인 2026-12-21. 전에는 모두 분석 칸 단추를 채우지 않음)
    assert "is-primary" not in body
    begin = body.index("batchBeginButton = button(TEXT.batchStartButton, 'begin', ")
    assert body.index("batchBeginButton = null;") < begin < body.index("applyPrimary();", begin)
    assert "$('batch-box')" in body
    # 만든 단추를 $() 로 찾지 않습니다(정적 HTML 의 id 만 $() 로 찾음)
    # 실패 목록 칸(batch-fail-box)도 정적 HTML 에 있는 칸입니다(검증 재수정 U1)
    assert re.findall(r"\$\('([^']+)'\)", body) == ["batch-box", "batch-fail-box"]
    assert "innerHTML" not in body


def test_진행_막대는_기존_채움을_다시_쓴다(js_text):
    body = js_function(js_text, "renderBatch")
    assert "{class: 'progress-fill'}" in body
    assert "'batch-bar'" in body
    assert "fill.style.width" in body


# ---------------------------------------------------------------------------
# 새 CSS
# ---------------------------------------------------------------------------

def test_새_CSS_는_강조색과_빨강을_쓰지_않는다(css):
    rules = [(s, b) for s, b in css_rules(css) if ".batch-" in s]
    assert rules
    for selector, body in rules:
        assert selector.lstrip().startswith(".batch-"), selector
        for word in ("--accent", "--danger"):
            assert word not in body, selector
        for name in re.findall(r"var\((--[a-z0-9-]+)", body):
            assert name in ("--text", "--text-secondary", "--separator"), (selector, name)
        assert "box-shadow" not in body


def test_보조_글은_13_20(css):
    body = dict(css_rules(css))[".batch-sub"]
    assert "font-size: 13px;" in body and "line-height: 20px;" in body and "font-weight: 400;" in body
    assert "color: var(--text-secondary);" in body
