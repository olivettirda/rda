"""SG 화면 단계 B(2026-12-10)에서 화면 틀(index.html, app.css, app.js)에 더한 것을 봅니다.

보는 것
  (가) 까락·지경 제거 칸(S-1): 자리(최소 면적 줄 뒤, [기본값 쓰기] 앞), 이름표, aria-describedby, role=alert 오류 글,
       모양 고르기 radiogroup/radio(원형·정사각형), 고정 글.
  (나) 정의 단추의 SG(S-2): 풍선 글, SG 안내 줄(S-3)의 자리와 글, 표 머리글 풍선 글의 꼴.
  (다) 내보내는 동안의 잠금(renderLocks)과 PlantimgApp.getState 에 더한 열쇠.
  (라) app.css: 새 규칙의 간격(4의 배수)과 좁은 창 규칙(760 px 미만에서만, 단추가 넷일 때만).
  (마) node 가 있으면 app.js 의 함수를 떼어 내어 돌려 봅니다: 세기 칸 글 읽기(parseThin), 지우는 폭 안내(thinHelpText),
       SG 를 고른 표의 열 목록(tableColumns)과 정렬 열쇠 옮기기(carriedSortKey). 열 정의는 서버(Session._columns)가
       실제로 보내는 값을 씁니다.
화면을 실제로 눌러 보는 확인(SG 표·세기 흐름·좁은 창 캡처)은 브라우저로 따로 했습니다(이 시험 밖).

기대값의 출처
  - 글: 이 시험 안에 따로 적은 글(SG 화면 단계 B 의 명세 S-1~S-3, 글자 그대로 봅니다).
  - 지우는 폭: 엔진의 식 2N + 1 px, (2N + 1) × mm/px(plantimg/pipeline.py 의 _conditions). 이 시험에서 손으로 셉니다.
  - 열 id: 명세 S-3 의 열 순서(번호, 면적(SG), 길이(SG), 폭(SG), 장폭비(SG), 둘레(SG), 원형도(SG), 주의)와
    서버의 SG_REPLACES(SG_AS→Area, SG_PL→Perim., SG_CS→Circ.).

node 가 없으면 (마)는 건너뜁니다. 환경 변수 PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다
(tests/unit/test_app_viewer_js.py 와 같은 규칙).
"""

import json
import os
import re
import shutil
import subprocess

import pytest

from plantimg.app.session import SG_REPLACES, Session
from tests.unit.test_app_static_ui import (APP_CSS, APP_JS, INDEX_HTML, _Collector, by_id, css_rules, has_class,
                                           js_tokens, read_text, strip_css_comments)

NODE = shutil.which("node")
REQUIRE_BROWSER = "PLANTIMG_REQUIRE_BROWSER"

THIN_IDS = ["thin-box", "thin-head", "thin-input", "thin-unit", "thin-error", "thin-kernel-name",
            "thin-kernel-control", "thin-help", "thin-resolution", "thin-rect-note", "thin-scope", "thin-removed"]
SG_NOTE = ("SG: SmartGrain 논문 정의로 잰 값입니다. ImageJ 정의와 값이 다른 것이 정상입니다. "
           "충실도는 SG 정의가 없어 숨겼습니다.")
SG_TITLE = "SmartGrain 논문 정의(Tanabata 등 2012)"
# 세기 0 의 안내, '잽니다' 앞의 조사, 단위 칸(빈칸)은 SG 화면 재수정에서 바꿨습니다(UX-02. 사용자가 맡긴 범위 '헷갈리지
# 않게'에서 검증 추천 A 를 따라 정함, 사용자 확인 권장. 2차 RC-04 로 근거를 바로잡음).
# (합치기 검증 재수정 R-03 도 같은 바로잡음입니다: UX-02 는 사용자가 보고 답하신 것이 아니라 작업자가 검증의 추천을 골라
# 정한 것이고, 사용자 확인 전입니다. docs/DECISIONS.md '합치기 검증 재수정')
THIN_OFF = "0이면 끕니다. 세기를 올릴수록 더 굵은 까락·지경까지 지웁니다."
THIN_RES = "해상도가 다르면 같은 세기라도 지우는 폭이 다릅니다."
THIN_RECT = "정사각형은 비스듬한 부분을 더 넓게(최대 약 1.4배) 지웁니다."
THIN_RECT_OFF = "켜면 정사각형은 비스듬한 부분을 더 넓게(최대 약 1.4배) 지웁니다."
THIN_SCOPE_OFF = "켜면 모든 값을 까락·지경을 지운 모양에서 잽니다."
THIN_SCOPE_ON = "모든 값을 까락·지경을 지운 모양에서 잽니다."
THIN_BAD = "까락·지경 제거 세기 값이 맞지 않습니다."
SG_NOTE_SHORT = "SG: ImageJ 정의와 값이 다른 것이 정상입니다."
SG_UNMEASURED = "SG로 잴 수 없음"


@pytest.fixture(scope="module")
def page():
    c = _Collector()
    c.feed(read_text(INDEX_HTML))
    c.close()
    assert c.problems == [] and c.stack == []
    return c


@pytest.fixture(scope="module")
def js_text():
    return read_text(APP_JS)


@pytest.fixture(scope="module")
def js(js_text):
    strings, comments, code = js_tokens(js_text)
    return {"strings": strings, "comments": comments, "code": code}


@pytest.fixture(scope="module")
def rules():
    return css_rules(strip_css_comments(read_text(APP_CSS)))


def inner_text(page, el):
    return "".join(x["text"] for x in page.elements if el in x["parents"] or x is el).strip()


def hidden_prefix(page, el):
    """이름표 앞에 눈에만 숨긴 글(visually-hidden). 화면 읽기 프로그램은 '까락·지경 제거 세기'처럼 읽습니다."""
    spans = [x for x in page.elements if x["parents"] and x["parents"][-1] is el and has_class(x, "visually-hidden")]
    assert len(spans) == 1
    return spans[0]["text"].strip()


# ---------------------------------------------------------------------------
# (가) 까락·지경 제거 칸(S-1)
# ---------------------------------------------------------------------------

def test_thin_box_ids_and_place(page):
    by = by_id(page)
    assert [i for i in THIN_IDS + ["definition-note"] if i not in by] == []
    order = [e["attrs"]["id"] for e in page.elements if "id" in e["attrs"]]
    pos = {name: order.index(name) for name in order}
    # 물체 분리 설정 안, 최소 면적 줄 뒤, [기본값 쓰기] 앞
    assert pos["settings-section"] < pos["min-area-input"] < pos["min-area-removed"] < pos["thin-box"] \
        < pos["thin-input"] < pos["thin-kernel-control"] < pos["thin-removed"] < pos["settings-reset-button"]
    assert by["settings-section"] in by["thin-box"]["parents"]
    # 처음에는 숨깁니다(종자 레시피이고 서버 설정에 세기 열쇠가 있을 때만 app.js 가 보입니다).
    assert "hidden" in by["thin-box"]["attrs"]
    assert has_class(by["thin-head"], "small-head") and inner_text(page, by["thin-head"]) == "까락·지경 제거"


def test_thin_input_label_and_error(page):
    by = by_id(page)
    field = by["thin-input"]
    labels = [e for e in page.elements if e["tag"] == "label" and e["attrs"].get("for") == "thin-input"]
    assert len(labels) == 1
    # 눈에 보이는 이름은 '세기'이고, 화면 읽기 프로그램에는 '까락·지경 제거 세기'로 읽힙니다.
    assert labels[0]["text"].strip() == "세기" and hidden_prefix(page, labels[0]) == "까락·지경 제거"
    assert field["attrs"].get("type") == "text" and field["attrs"].get("inputmode") == "numeric"
    assert field["attrs"].get("autocomplete") == "off" and field["attrs"].get("spellcheck") == "false"
    assert field["attrs"].get("aria-describedby") == "thin-error thin-help"
    # 단위 칸은 비워 둡니다. 세기는 반복 횟수이지 px 가 아닙니다(SG 화면 재수정 UX-02). 빈 자리는 폭이 0 이 되므로
    # 최소 면적 단위와 같은 폭을 data-match 로 남깁니다(2차 RC-03, test_thin_unit_keeps_min_area_unit_width)
    assert by["thin-unit"]["tag"] == "span" and inner_text(page, by["thin-unit"]) == ""
    error = by["thin-error"]
    assert error["attrs"].get("role") == "alert" and "hidden" in error["attrs"] and has_class(error, "error-text")


def test_thin_unit_keeps_min_area_unit_width(page, rules):
    """세기 칸의 빈 단위 자리가 최소 면적 칸의 단위('mm²'·'px')와 같은 폭을 갖게 합니다(SG 화면 재수정 2차 RC-03).
    글을 보이지 않게 깔아 폭만 쓰므로 화면 글(textContent)은 빈칸 그대로이고, 화면 읽기 프로그램에는 숨깁니다.
    두 칸의 오른쪽 끝이 실제로 맞는지는 흐름 시험(test_app_sg_e2e.py 의 test_세기_칸의_오른쪽_끝은…)이 봅니다."""
    by = by_id(page)
    assert by["thin-unit"]["attrs"].get("aria-hidden") == "true" and has_class(by["thin-unit"], "unit")
    plain = {sel: d for media, sel, d in rules if media == ""}
    assert plain[".unit[data-match]::before"] == {"content": "attr(data-match)", "visibility": "hidden"}


def test_thin_kernel_radiogroup(page):
    by = by_id(page)
    group = by["thin-kernel-control"]
    assert group["attrs"].get("role") == "radiogroup" and group["attrs"].get("aria-labelledby") == "thin-kernel-name"
    assert by["thin-kernel-name"]["text"].strip() == "모양" and hidden_prefix(page, by["thin-kernel-name"]) == "까락·지경 제거"
    radios = [e for e in page.elements if group in e["parents"] and e["tag"] == "button"]
    assert [(b["attrs"].get("data-value"), inner_text(page, b)) for b in radios] == [("disk", "원형"), ("rect", "정사각형")]
    for b in radios:
        assert b["attrs"].get("type") == "button" and b["attrs"].get("role") == "radio"
        assert b["attrs"].get("aria-checked") == "false" and b["attrs"].get("tabindex") == "-1"


def test_thin_fixed_texts(page, js):
    by = by_id(page)
    assert inner_text(page, by["thin-resolution"]) == THIN_RES and "hidden" in by["thin-resolution"]["attrs"]
    assert inner_text(page, by["thin-rect-note"]) == THIN_RECT and "hidden" in by["thin-rect-note"]["attrs"]
    for text in (THIN_OFF, THIN_SCOPE_OFF, THIN_SCOPE_ON, THIN_BAD, THIN_RECT, THIN_RECT_OFF, SG_UNMEASURED):
        assert text in js["strings"], text
    # 통째로 지워진 조각은 무엇인지 단정하지 않고 어떤 조각인지만 적습니다(SG 화면 재수정 2차 RC-02. 해상도가 낮거나 세기가
    # 크면 낟알도 여기에 듭니다)
    for part in ("폭 ", "보다 가는 부분을 지웁니다.", "까락·지경 제거로 지운 픽셀 ", "통째로 지워진 조각 ",
                 "개(지우는 폭보다 가는 조각)", "까지의 정수를 넣어 주십시오.", "SG로 잴 수 없는 물체 ",
                 "개는 SG 평균에서 뺐습니다."):
        assert part in js["strings"], part
    # 예전 글이 남아 있지 않습니다(SG 화면 재수정 UX-02, UX-05, 2차 RC-02)
    for old in ("2N+1 px", "지운 모양으로 잽니다.", "사라진 조각 ", "작은 조각", "티끌·가는 선"):
        assert not any(old in text for text in js["strings"]), old


def test_thin_wiring(js_text):
    """입력 0.5초 뒤 다시 분석(changeSetting wait), Enter 는 바로, 칸을 떠나면 보인 값으로 되돌림, 모양은 radiogroup.

    동작은 흐름 시험(tests/integration/test_app_sg_e2e.py: 세기 4·정사각형·잘못된 세기·경쟁 입력)이 실제 화면에서 봅니다.
    여기서는 어떤 처리기에 이어져 있는지만 봅니다. 같은 뜻으로 고쳐 쓰면(처리기를 화살표 함수로 감싸기, 공백·줄바꿈)
    깨지지 않게 글자 그대로가 아니라 정규식으로 봅니다(SG 화면 재수정 VT-04)."""
    code = re.sub(r"\s+", " ", js_text)
    handler = r"(?:%s|\(\w*\) => %s\(\w*\))"
    assert re.search(r"on\('thin-input', 'input', %s\)" % (handler % ("onThinInput", "onThinInput")), code)
    assert re.search(r"onEnter\('thin-input', \(\) => \{? ?flushDebounce\('settings'\);? ?\}?\)", code)
    assert re.search(r"on\('thin-input', 'blur', %s\)" % (handler % ("renderSettings", "renderSettings")), code)
    assert re.search(r"wireSegmented\(\$\('thin-kernel-control'\), %s\)" % (handler % ("onThinKernel", "onThinKernel")), code)
    assert re.search(r"changeSetting\(\{ ?settings: \{ ?thin_iterations: [\w.]+ ?\} ?\}, \{ ?wait: true ?\}\)", code)
    assert re.search(r"changeSetting\(\{ ?settings: \{ ?thin_kernel: \w+ ?\} ?\}\)", code)
    assert re.search(r"dropPendingSetting\('thin_iterations'\)", code)


def _function_code(js_text, name):
    """app.js 에서 '  function <name>(' 이나 '  async function <name>(' 로 시작하는 함수 하나(두 칸 들여 쓴 닫는 괄호까지)의
    코드. 주석과 문자열은 뺍니다."""
    match = re.search(r"\n  (?:async )?function %s\(" % re.escape(name), js_text)
    assert match, name
    end = js_text.index("\n  }\n", match.start() + 1) + len("\n  }\n")
    return js_tokens(js_text[match.start() + 1:end])[2]


def test_old_tracking_machinery_does_not_come_back(js, js_text):
    """옛 시험 test_every_tracked_analysis_gets_the_overlay_number 는 분석 작업을 따라가는 세 곳(startAnalysis·putScale·
    refreshCurrent)이 trackAnalysis 에 주는 셋째 인자(보낸 번호)와 state.sentGen 을 적는 곳을 글자로 봤습니다(SG 화면 재수정
    2차 RC-01, RC2-01, RCK-01). 순서와 무관한 구조(PHASE4_PLAN 24장)에서 그 장치는 없어지고, '실어 보낸 변경은 적용되면 지우고
    싣지 않은 변경은 남긴다'는 뜻은 규칙(sync.js)이 사진 상태의 applied 로 판정합니다. 그 뜻은 세 길(분석 요청·축척 작업·사진
    정보에서 찾은 작업) 모두에서 test_app_sync_rules.py 의 test_세_길_모두_실어_보낸_변경만_지우고_싣지_않은_변경은_남기며_빼면_지운다
    가 끝 상태로 봅니다. 여기서는 옛 장치가 app.js 에 되살아나지 않았는지와, 분석 작업을 묻는 곳이 규칙의 명령 poll 의 실행기
    하나인지 봅니다(같은 작업을 둘이 따라가던 옛 순서가 생길 수 없게)."""
    code = js["code"]
    for word in ("state.overlay", "state.overlayGen", "state.sentGen", "state.pendingScale", "state.requestWarnings",
                 "state.analysisJobs", "trackAnalysis", "touchOverlay", "overlayGenOf", "sentGenOf", "analysisBody",
                 "settleSuperseded", "nothingToFollow", "adoptManualDraft"):
        assert not re.search(r"(?<![\w.])%s(?![\w])" % re.escape(word), code), word
    # 분석 작업을 묻는 곳은 명령 poll 의 실행기(followAnalysis) 하나이고, 묻기가 끝나면 규칙에 jobEnd 를 넣습니다.
    # 다른 곳의 followJob 은 그 요청이 방금 받은 작업(읽기·내보내기의 answer.job_id)만 묻습니다
    firsts = sorted(m.group(1) for m in re.finditer(r"(?<!function )followJob\(\s*([\w.]+)", code))
    assert firsts == ["answer.job_id", "answer.job_id", "cmd.job"], firsts
    follow = re.sub(r"\s+", " ", js_any_function(js_text, "followAnalysis"))
    assert "followJob(cmd.job, 'analyze:' + cmd.job)" in follow
    assert "runSync({t: 'jobEnd', id: cmd.id, job: cmd.job})" in follow
    # 분석 요청과 축척 요청의 본문은 규칙이 만들고(cmd.body) 실행기는 그대로 싣습니다
    assert "'/analyze', cmd.body)" in re.sub(r"\s+", " ", js_any_function(js_text, "sendAnalysis"))
    assert "'/scale', cmd.body)" in re.sub(r"\s+", " ", js_any_function(js_text, "sendScale"))


# ---------------------------------------------------------------------------
# (나) 정의 단추의 SG 와 안내 줄(S-2, S-3)
# ---------------------------------------------------------------------------

def test_definition_note_markup(page):
    by = by_id(page)
    note = by["definition-note"]
    assert note["tag"] == "p" and has_class(note, "note") and has_class(note, "definition-note")
    assert "hidden" in note["attrs"]
    tools = [e for e in page.elements if has_class(e, "table-tools")]
    assert len(tools) == 1 and tools[0] in note["parents"]
    assert by["definition-control"]["attrs"].get("aria-describedby") == "definition-note"


def test_sg_texts_in_script(js, js_text):
    assert SG_TITLE in js["strings"]
    assert "SmartGrain 논문 정의" in js["strings"]
    # 안내 줄은 앞 문장과 뒤 문장 두 토막입니다(좁은 창에서는 앞 문장만 눈에 보입니다). 이어 붙이면 명세의 글입니다.
    lead = re.search(r"sgNoteLead: '([^']*)'", js_text).group(1)
    more = re.search(r"sgNoteMore: '([^']*)'", js_text).group(1)
    assert lead + " " + more == SG_NOTE
    # 안내 줄을 그리는 토막(SG_NOTE_PIECES): 이어 붙이면 명세의 글이고, 눈에만 숨기는 토막(true)을 빼면 좁은 창에서
    # 보이는 글('SG: ImageJ 정의와 값이 다른 것이 정상입니다.')입니다(SG 화면 재수정 UX-08). 풍선 글·화면 읽기는 전체 글.
    pieces = re.findall(r"\['([^']*)', (true|false)\]", re.search(r"const SG_NOTE_PIECES = \[(.*?)\];", js_text, re.S).group(1))
    assert "".join(text for text, _ in pieces) == SG_NOTE
    assert "".join(text for text, more in pieces if more == "false") == SG_NOTE_SHORT
    assert re.search(r"sgNoteShort: '%s'" % re.escape(SG_NOTE_SHORT), js_text)
    # 풍선 글(title)과 표 머리글 풍선 글은 흐름 시험이 실제 화면에서 글자 그대로 봅니다(test_app_sg_e2e.py 의
    # test_SG_를_마우스로…, test_SG_머리글_풀이는…). 여기서 코드의 글을 다시 보지 않습니다(SG 화면 재수정 VT-04).


def test_export_locks_and_state_keys(js_text):
    # [재수정 4차 R3-05] 설정 칸(얇은 부분 지우기·최소 면적·설정 되돌리기·방법·커널)은 내보내기 작업이 도는 동안에는 잠그지 않습니다.
    # 규칙을 거치지 않고 서버를 바로 바꾸는 폴더 전체 축척 단추만 작업 끝까지 잠급니다(EXPORT_LOCK_IDS).
    # [재수정 5차] [내보내기]를 누른 때부터 그 요청의 답까지(내보내기 잠금)는 규칙이 바꾸는 입력을 받지 않으므로 화면도 그 칸들을 잠급니다
    # (FENCE_LOCK_IDS·FENCE_LOCK_GROUPS: 재수정 3차까지의 P-03 목록에서 폴더 단추를 뺀 것)
    ids = re.search(r"const EXPORT_LOCK_IDS = \[([^\]]*)\];", js_text).group(1)
    assert re.findall(r"'([a-z-]+)'", ids) == ["scale-folder-button"]
    fence = re.search(r"const FENCE_LOCK_IDS = \[([^\]]*)\];", js_text).group(1)
    assert re.findall(r"'([a-z-]+)'", fence) == ["dpi-input", "scale-ruler-button", "scale-file-button", "scale-none-button",
                                                "scale-exif-button", "manual-input", "split-toggle", "fill-toggle",
                                                "edges-toggle", "min-area-input", "thin-input", "settings-reset-button"]
    groups = re.search(r"const FENCE_LOCK_GROUPS = \[([^\]]*)\];", js_text).group(1)
    assert re.findall(r"'([a-z-]+)'", groups) == ["method-control", "thin-kernel-control"]
    # PlantimgApp.getState 에 더한 열쇠(흐름·캡처 도구가 읽습니다). 열쇠가 있는지만 봅니다(값을 만드는 식은 고쳐 쓸 수 있게.
    # SG 화면 재수정 VT-04)
    start = js_text.index("getState: function () {")
    body = js_text[start:js_text.index("\n    },", start)]
    for key in ("columns", "definitions", "thin", "definition"):
        assert re.search(r"\n\s+%s: " % key, body), key


# ---------------------------------------------------------------------------
# (라) app.css
# ---------------------------------------------------------------------------

def test_css_new_rules(rules):
    plain = {sel: d for media, sel, d in rules if media == ""}
    assert plain[".thin-box"]["margin-top"] == "8px"
    assert plain[".table-tools .segmented"]["width"] == "240px", "단추가 셋인 정의 묶음은 예전 폭 그대로입니다"
    assert plain[".table-tools .segmented[data-count=\"4\"]"]["width"] == "288px"
    assert plain[".table-tools .definition-note"] == {"flex": "1 0 100%", "margin": "0"}
    assert plain[".field-row .segmented"] == {"flex": "1 1 0", "min-width": "0"}
    slim = {sel: d for media, sel, d in rules if "759.98px" in media}
    four = slim[".table-tools .segmented[data-count=\"4\"]"]
    assert four["flex-wrap"] == "wrap" and four["width"] == "auto" and four["max-width"] == "100%"
    assert ".table-tools .segmented" not in slim, "좁은 창 규칙은 단추가 넷일 때만 씁니다(잎·줄기 레시피는 예전 그대로)"
    more = slim[".table-tools .definition-note .note-more"]
    assert more["clip-path"] == "inset(50%)" and more["position"] == "absolute", "뒤 문장은 눈에만 숨깁니다"
    # 새 규칙 어디에도 4의 배수가 아닌 px 간격이 없습니다(DESIGN 4장).
    for media, sel, d in rules:
        if "thin" in sel or "definition-note" in sel or "data-count" in sel:
            for prop in ("margin", "margin-top", "padding", "gap"):
                for px in re.findall(r"(\d+)px", d.get(prop, "")):
                    assert int(px) % 4 == 0, (sel, prop, d[prop])


# ---------------------------------------------------------------------------
# (마) app.js 의 함수를 node 로 돌려 봅니다
# ---------------------------------------------------------------------------

def _need_node():
    if NODE is None:
        if os.environ.get(REQUIRE_BROWSER) == "1":
            pytest.fail("node 가 없어 app.js 의 함수를 돌릴 수 없습니다. %s=1 이므로 건너뛰지 않습니다." % REQUIRE_BROWSER)
        pytest.skip("node 가 없습니다.")


def js_function(js_text, name):
    """app.js 에서 '  function <name>(' 로 시작하는 함수 하나를 떼어 냅니다(두 칸 들여 쓴 닫는 괄호까지)."""
    start = js_text.index("\n  function %s(" % name) + 1
    end = js_text.index("\n  }\n", start) + len("\n  }\n")
    return js_text[start:end]


def js_const(js_text, name):
    match = re.search(r"\n  (const %s = [^;]+;)" % re.escape(name), js_text)
    return match.group(1)


def run_node(tmp_path, source, payload):
    script = tmp_path / "run.js"
    data = tmp_path / "in.json"
    out = tmp_path / "out.json"
    data.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    script.write_text("'use strict';\nconst fs = require('fs');\nconst input = JSON.parse(fs.readFileSync(process.argv[2], "
                      "'utf8'));\nlet out = null;\n" + source + "\nfs.writeFileSync(process.argv[3], JSON.stringify(out));\n",
                      encoding="utf-8")
    done = subprocess.run([NODE, str(script), str(data), str(out)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(out.read_text(encoding="utf-8"))


def test_parse_thin_and_help_text(tmp_path, js_text):
    _need_node()
    stubs = """
const THIN_LIMITS_DEFAULT = {min: 0, max: 15, kernels: ['disk', 'rect'], default_kernel: 'disk'};
const TEXT = {thinOff: 'OFF'};
const isNumber = (v) => typeof v === 'number' && Number.isFinite(v);
let state = {recipe: null, info: null};
let scale = null;
const pendingScaleOf = () => null;
const shownScale = () => scale;
"""
    body = "\n".join(js_function(js_text, n) for n in ("thinLimits", "parseThin", "thinWidth", "thinHelpText"))
    run = """
out = {parse: input.texts.map((t) => parseThin(t)), help: {}};
for (const n of [0, 1, 4, 15]) { out.help['px' + n] = thinHelpText(n); }
scale = {mm_per_px: input.mm};
for (const n of [0, 1, 4, 15]) { out.help['mm' + n] = thinHelpText(n); }
// 서버가 보낸 같은 세기의 엔진 값이 있으면 그 값을 씁니다(다른 세기면 식으로 셉니다)
state.info = {thin: {iterations: 4, removed_width_px: 9, removed_width_mm: 0.5}};
out.help.served4 = thinHelpText(4);
out.help.served5 = thinHelpText(5);
"""
    texts = ["0", "4", "15", " 7 ", "", "  ", "16", "-1", "4.5", "abc", "1e1", "+3", "0x3", "４"]
    mm = 25.4 / 600
    got = run_node(tmp_path, stubs + body + run, {"texts": texts, "mm": mm})
    assert got["parse"] == [{"value": 0}, {"value": 4}, {"value": 15}, {"value": 7}, {"empty": True}, {"empty": True}] \
        + [{"error": True}] * 8
    assert got["help"]["px0"] == "OFF" and got["help"]["mm0"] == "OFF"
    for n in (1, 4, 15):
        width = 2 * n + 1
        assert got["help"]["px%d" % n] == "폭 %d px보다 가는 부분을 지웁니다." % width
        assert got["help"]["mm%d" % n] == "폭 %.2f mm(%d px)보다 가는 부분을 지웁니다." % (width * mm, width)
    assert got["help"]["served4"] == "폭 0.50 mm(9 px)보다 가는 부분을 지웁니다."
    assert got["help"]["served5"] == "폭 %.2f mm(11 px)보다 가는 부분을 지웁니다." % (11 * mm)


def test_number_waiting_belongs_to_one_image(tmp_path, js_text):
    """숫자 칸의 0.5초 기다림은 그 사진의 것으로 적힙니다(debounce 의 owner). 다른 사진의 분석 작업이 끝날 때 이 사진의
    기다림을 보고 그 사진의 보낼 설정을 남기면 안 됩니다(SG 화면 재수정 2차 RC-01, numberWaiting). 기다림이 끝나거나
    취소되면 더는 기다리는 중이 아닙니다."""
    _need_node()
    stubs = """
const timers = new Map();
let fired = [];
"""
    body = "\n".join(js_function(js_text, n) for n in ("debounce", "cancelDebounce", "numberWaiting"))
    run = """
out = {};
debounce('settings', 60000, () => fired.push('p1'), 'p1');
out.p1 = numberWaiting('p1');
out.p2 = numberWaiting('p2');
debounce('settings', 60000, () => fired.push('p2'), 'p2');
out.afterOther = [numberWaiting('p1'), numberWaiting('p2')];
cancelDebounce('settings');
out.cancelled = [numberWaiting('p1'), numberWaiting('p2')];
debounce('other', 60000, () => fired.push('x'), 'p1');
out.otherKey = numberWaiting('p1');
cancelDebounce('other');
out.fired = fired;
"""
    got = run_node(tmp_path, stubs + body + run, {})
    assert got == {"p1": True, "p2": False, "afterOther": [False, True], "cancelled": [False, False],
                   "otherKey": False, "fired": []}


def js_any_function(js_text, name):
    """js_function 과 같되 'async function' 도 떼어 냅니다."""
    match = re.search(r"\n  (?:async )?function %s\(" % re.escape(name), js_text)
    assert match, "app.js 에 함수 %s 가 없습니다" % name
    start = match.start() + 1
    end = js_text.index("\n  }\n", start) + len("\n  }\n")
    return js_text[start:end]


def run_node_async(tmp_path, source, payload):
    """run_node 와 같되, source 가 정의한 async function main() 이 끝난 뒤 그 값을 돌려줍니다."""
    script = tmp_path / "run_async.js"
    data = tmp_path / "in_async.json"
    out = tmp_path / "out_async.json"
    data.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    script.write_text("'use strict';\nconst fs = require('fs');\nconst input = JSON.parse(fs.readFileSync(process.argv[2], "
                      "'utf8'));\n" + source + "\nmain().then((value) => fs.writeFileSync(process.argv[3], "
                      "JSON.stringify(value)), (e) => { console.error(e); process.exit(1); });\n", encoding="utf-8")
    done = subprocess.run([NODE, str(script), str(data), str(out)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(out.read_text(encoding="utf-8"))


def js_class(js_text, name):
    """app.js 에서 '  class <name> extends' 로 시작하는 클래스 하나(한 줄짜리이거나 두 칸 들여 쓴 닫는 괄호까지)."""
    start = js_text.index("\n  class %s extends" % name) + 1
    line_end = js_text.index("\n", start)
    if js_text[start:line_end].rstrip().endswith("{}"):
        return js_text[start:line_end + 1]
    end = js_text.index("\n  }\n", start) + len("\n  }\n")
    return js_text[start:end]


SYNC_JS = os.path.join(os.path.dirname(APP_JS), "sync.js")


def test_refresh_current_tells_whether_fresh_info_was_adopted(tmp_path, js_text):
    """refreshCurrent 는 방금 받은 사진 정보를 화면이 받아들였을 때만 true 를 돌려줍니다(마지막 검증 FUNC2-01).

    순서와 무관한 구조(PHASE4_PLAN 24장)부터 refreshCurrent 는 규칙에 사건 online 을 넣고, 그 물음(명령 http info)의 답에서
    지금 사진의 명령 view 가 나와 화면이 받아들였는지로 답합니다. 그래서 규칙(sync.js)과 해석기(runSync·syncExec·fetchInfo·
    showView·adoptInfo·refreshCurrent)는 진짜를 떼어 돌리고, 서버에 묻는 일(request)과 화면 함수(loadResult·dropResult·
    renderAll·reportError)와 작업 묻기(followAnalysis)·읽기(loadImage)만 적어 두는 가짜입니다. 사진 상태는 진짜 서버의 꼴
    (sync{rev, pending, …})이고, 화면은 그 사진을 rev 1 로 받아 둔 채 시작합니다.
      none      고른 사진이 없음 → false(묻지 않음)
      lost      받지 못함(연결 끊김 등) → false
      stale     받는 동안 더 새 물음이 나가 그 답을 먼저 받음(같은 rev 의 먼저 물은 답은 보이지 않음. D6) → false
      switched  받는 동안 다른 사진을 고름 → false
      rejected  오래된 답(화면이 아는 rev 보다 낮음. R1) → false
      unloaded  서버가 사진을 메모리에 두고 있지 않아 규칙이 다시 읽음(POST …/load. R17) → false
      plain     분석 전 사진의 정보를 받아들임 → true
      analyzed  분석한 사진: 결과도 받음 → true
      pending   서버에 기다리는 작업이 있음: 그 작업을 묻기 시작하고(명령 poll 한 번. R7) → true
      tracked   그 작업을 이미 묻고 있음: 한 번 더 묻지 않고 → true"""
    _need_node()
    stubs = """
const PlantimgSync = require(input.sync);
const TEXT = {disconnected: '끊김', fallbackMessage: '모름', fallbackAdvice: '다시'};
const state = {currentId: 'p1', info: null, version: 0, history: null, sync: null, result: null, doneSay: null,
               listAnswer: null, listDrawn: null, errors: [], notes: [], focusTableAfterAnalysis: false, scaleWaiters: [],
               busy: new Set(), exportSending: false, fenceShown: false, selection: new Set()};
const timers = new Map();
let calls = [];
let polls = [];
let reply = null;              // request 가 돌려줄 사진 정보(null 이면 끊김)
let during = null;             // 받는 동안 일어난 일
async function request(method, url, body, options) {
  calls.push(method + ' ' + url);
  if (during) { const d = during; during = null; d(); }
  if (!reply) { throw new NetworkError('끊김'); }
  return options && options.status ? {status: 200, data: reply} : reply;
}
function reportError(source) { calls.push('error:' + source); }
async function loadResult(attempt) { calls.push('loadResult:' + attempt); }
function dropResult() { calls.push('dropResult'); }
function renderAll() { calls.push('renderAll'); }
function followAnalysis(cmd) { polls.push(cmd.id + ':' + cmd.job); }
async function loadImage(cmd) { await request('POST', '/api/images/' + cmd.id + '/load'); }
function viewerCall() {}
function renderView() {}
function renderScale() {}
function renderSettings() {}
function renderWaiting() {}
function restoreFocus() {}
function manualDraftValue() { return null; }
function refreshList() {}
// 재수정 5차: runSync 는 내보내기 잠금(규칙의 울타리)을 화면에 맞춥니다(syncExportFence). 이 시험에서는 울타리가 없음
function isBusy(key) { return state.busy.has(key); }
function busyBegin(key) { state.busy.add(key); }
function busyEnd(key) { state.busy.delete(key); }
function setProgress() {}
function clearProgress() {}
function updateActions() {}
function renderLocks() {}
"""
    names = ("runSync", "syncShape", "renderSync", "syncTimer", "waitNumber", "syncExec", "syncNote", "clearErrorOf",
             "settled", "replyOf", "requestReply", "syncError", "fetchInfo", "showView", "sayDone", "adoptInfo",
             "refreshCurrent", "analysisRunning", "debounce", "cancelDebounce", "numberWaiting",
             # 재수정 3차 (ㄱ): runSync 는 줄에서 없어진 축척을 기다리던 곳을 풉니다(이 시험에서는 기다리는 곳이 없음)
             "takeScaleWaiter", "settleScaleWaiters",
             # 재수정 4차: runSync 는 내보내기 울타리를 봅니다. 재수정 5차: 기다리던 파일 열기를 푸는 대신 잠금을 화면에 맞춤
             "syncExportFence")
    body = js_class(js_text, "ApiError") + js_class(js_text, "NetworkError") \
        + "\n".join(js_any_function(js_text, n) for n in names)
    run = """
const snap = (rev, more) => {
  const o = Object.assign({analyzed: false, loaded: true, pending: null}, more || {});
  return {id: 'p1', status: o.analyzed ? 'analyzed' : 'ready', version: 1, loaded: o.loaded, analyzed: o.analyzed,
          settings: {method: 'otsu', value: null, resolved: {}},
          sync: {rev: rev, opened: 1, applied: {}, seen: {}, fails: [], done: null,
                 pending: o.pending ? {job_id: o.pending, kind: 'analysis', settings: {method: 'otsu', value: null},
                                       scale: null, scale_changed: false, warnings: [], acks: {}, since: 1, by: []} : null}};
};
/** 화면이 p1 을 골라 다 읽고 사진 상태(first)를 받아 둔 채 시작합니다(규칙에 사건을 바로 넣음) */
function open(first) {
  state.sync = PlantimgSync.create('w1', null);
  const load = PlantimgSync.step(state.sync, {t: 'select', id: 'p1'}).find((c) => c.c === 'http');
  const ask = PlantimgSync.step(state.sync, {t: 'reply', req: load, res: {http: 200, state: 'done'}}).find((c) => c.c === 'http');
  PlantimgSync.step(state.sync, {t: 'reply', req: ask, res: Object.assign({http: 200}, first)});
  state.currentId = 'p1';
  state.info = first;
  state.version = first.version;
}
async function main() {
  const out = {};
  const run = async (name, first, answer, prepare) => {
    open(first);
    calls = [];
    polls = [];
    reply = answer;
    during = null;
    if (prepare) { prepare(); }
    const got = await refreshCurrent();
    out[name] = {got: got, calls: calls.slice(), polls: polls.slice()};
  };
  await run('none', snap(1), snap(2), () => { state.currentId = null; });
  await run('lost', snap(1), null);
  await run('stale', snap(1), snap(2), () => {
    during = () => {
      // 받는 동안 더 새 물음이 나가 그 답(같은 rev)을 먼저 받음
      const newer = PlantimgSync.step(state.sync, {t: 'online'}).find((c) => c.c === 'http');
      PlantimgSync.step(state.sync, {t: 'reply', req: newer, res: Object.assign({http: 200}, snap(2))});
    };
  });
  await run('switched', snap(1), snap(2), () => {
    during = () => { state.currentId = 'p2'; PlantimgSync.step(state.sync, {t: 'select', id: 'p2'}); };
  });
  await run('rejected', snap(2), snap(1));
  await run('unloaded', snap(1), snap(2, {loaded: false}));
  await run('plain', snap(1), snap(2));
  await run('analyzed', snap(1, {analyzed: true}), snap(2, {analyzed: true}));
  await run('pending', snap(1, {analyzed: true}), snap(2, {analyzed: true, pending: 'j4'}));
  await run('tracked', snap(1, {analyzed: true, pending: 'j4'}), snap(2, {analyzed: true, pending: 'j4'}));
  return out;
}
"""
    got = run_node_async(tmp_path, stubs + body + run, {"sync": SYNC_JS})
    ask = "GET /api/images/p1"
    assert got["none"] == {"got": False, "calls": [], "polls": []}
    assert got["lost"] == {"got": False, "calls": [ask, "error:load"], "polls": []}
    for name in ("stale", "switched", "rejected"):
        assert got[name] == {"got": False, "calls": [ask], "polls": []}, name
    unloaded = got["unloaded"]
    assert unloaded["got"] is False and unloaded["polls"] == []
    assert unloaded["calls"].count(ask) == 1 and unloaded["calls"][-1] == "POST /api/images/p1/load", unloaded
    assert "error:load" not in unloaded["calls"]
    assert got["plain"] == {"got": True, "calls": [ask, "dropResult", "renderAll"], "polls": []}
    assert got["analyzed"] == {"got": True, "calls": [ask, "loadResult:0", "renderAll"], "polls": []}
    assert got["pending"] == {"got": True, "calls": [ask, "loadResult:0", "renderAll"], "polls": ["p1:j4"]}
    assert got["tracked"] == {"got": True, "calls": [ask, "loadResult:0", "renderAll"], "polls": []}


def test_adopt_info_drops_an_answer_older_than_what_the_screen_knows(tmp_path, js_text):
    """사진 정보(GET /api/images/<id>)의 답은 판 번호가 화면이 아는 것보다 낮으면(오래된 답) 버립니다.

    RCK-01 의 고침(끝난 때의 마지막으로 보낸 번호와 같은 overlay 도 지움)이 기대는 지키개입니다. 서버가 분석 요청을 받으려면
    요청의 판 번호가 서버와 같아야 하므로, 그 요청보다 앞에 끝난 작업이 있으면 화면은 그 작업이 끝난 뒤의 판 번호를 이미
    압니다. 그 작업이 아직 기다리는 중이던 때의 사진 정보(판 번호가 더 낮음)가 늦게 와도 버리므로, 화면이 그 옛 작업을 다시
    따라가 '끝남'을 받는 일이 없습니다(받으면 그 작업의 결과에 없는 변경을 '이미 보낸 변경'으로 보고 지우게 됩니다. 이
    지키개를 뺀 사본에서 답을 붙잡아 그 순서를 만들어 확인했습니다. docs/PHASE4_PLAN.md 23.14).
      first    받아 둔 정보가 없음: 받아들입니다
      same     같은 판 번호(기다리는 작업만 달라짐): 받아들입니다
      newer    더 높은 판 번호: 받아들이고 화면의 판 번호를 올립니다
      older    더 낮은 판 번호: 버립니다(화면 상태 그대로)
      other    다른 사진의 정보: 버립니다
      idle     서버가 바쁘지 않으면(busy 아님) 축척을 바꾸는 중이라는 표시를 거둡니다. 바쁘면 그대로 둡니다
    순서와 무관한 구조(PHASE4_PLAN 24장)부터 '바뀌는 중' 표시는 보기용 사본(state.pendingScale)이 아니라 화면이 받아들인 장의
    기다리는 요청에서 읽습니다(pendingScaleOf → PlantimgSync.pendingView. 여기서는 그 장만 보는 가짜). 그래서 idle 뒤에 옛 장이
    늦게 와도(버림) 표시가 되살아나지 않습니다(olderAfterIdle)."""
    _need_node()
    stubs = """
const state = {currentId: 'p1', info: null, version: 0, history: null, sync: {}};
let shown = [];
function viewerCall(name, info) { shown.push(name + ':' + info.version); }
// 규칙의 가짜: 화면이 받아들인 장(state.info)의 기다리는 요청이 축척을 바꾸는 중일 때만 새 축척을 돌려줍니다
const PlantimgSync = {pendingView: (st, id) => {
  const p = state.info && state.info.id === id && state.info.sync ? state.info.sync.pending : null;
  return p && p.scale_changed ? {scale: p.scale} : null;
}};
"""
    run = """
out = {};
const info = (version, more) => {
  const got = Object.assign({id: 'p1', version: version, loaded: true, busy: true, pending_job: 'j4', history: {v: version}},
                            more || {});
  // 서버가 바쁘면 기다리는 요청(축척을 바꾸는 중)이 sync.pending 에 있습니다
  got.sync = {pending: got.busy && got.pending_job ? {job_id: got.pending_job, scale_changed: true, scale: {}} : null};
  return got;
};
const look = () => ({version: state.version, pending: state.info ? state.info.pending_job : null, history: state.history,
                     scale: pendingScaleOf(state.info) !== null, shown: shown.slice()});
out.first = [adoptInfo(info(5)), look()];
out.same = [adoptInfo(info(5, {pending_job: 'j5'})), look()];
out.newer = [adoptInfo(info(6, {pending_job: 'j6'})), look()];
out.older = [adoptInfo(info(5, {pending_job: 'j4'})), look()];
out.other = [adoptInfo(info(9, {id: 'p2'})), look()];
out.idle = [adoptInfo(info(6, {busy: false, pending_job: null, loaded: false})), look()];
out.olderAfterIdle = [adoptInfo(info(5, {pending_job: 'j4'})), look()];
"""
    body = "\n".join(js_function(js_text, n) for n in ("adoptInfo", "pendingScaleOf"))
    got = run_node(tmp_path, stubs + body + run, {})
    assert got["first"] == [True, {"version": 5, "pending": "j4", "history": {"v": 5}, "scale": True, "shown": ["setImage:5"]}]
    assert got["same"] == [True, {"version": 5, "pending": "j5", "history": {"v": 5}, "scale": True,
                                  "shown": ["setImage:5", "setImage:5"]}]
    newer = {"version": 6, "pending": "j6", "history": {"v": 6}, "scale": True, "shown": ["setImage:5", "setImage:5", "setImage:6"]}
    assert got["newer"] == [True, newer]
    assert got["older"] == [False, newer], "오래된 답은 버리고 화면 상태를 그대로 둡니다"
    assert got["other"] == [False, newer]
    assert got["idle"] == [True, dict(newer, pending=None, scale=False)]
    # 옛 장(축척을 바꾸는 중이던 때)이 늦게 와도 '바뀌는 중' 표시를 되살리지 않습니다(보기용 사본이 없음. 순서와 무관한 구조 F1)
    assert got["olderAfterIdle"] == [False, dict(newer, pending=None, scale=False)]


@pytest.fixture(scope="module")
def server_columns(tmp_path_factory):
    """서버가 화면에 보내는 열 정의(종자 레시피, SG 값 있음·없음, mm 단위)."""
    session = Session(results_dir=str(tmp_path_factory.mktemp("SG 화면 열 (합성)")),
                      app_info={"program": "plantimg", "version": "시험"}, memory_probe=lambda: None)
    try:
        return {"sg": session._columns("mm", sg=True), "plain": session._columns("mm", sg=False)}
    finally:
        session.close()


def test_sg_table_columns_and_sort_carry(tmp_path, js_text, server_columns):
    _need_node()
    consts = "\n".join(js_const(js_text, n) for n in ("TABLE_BEFORE_GROUP", "TABLE_AFTER_GROUP", "ROLES"))
    body = "\n".join(js_function(js_text, n) for n in ("columnByKey", "outsideColumn", "tableColumns", "carriedSortKey"))
    run = """
const state = {result: {columns: input.sg}, definition: 'Feret'};
const ids = (d) => tableColumns(d).map((s) => s.id);
out = {sg: {}, plain: {}, carry: {}, names: {}};
for (const d of ['Feret', '타원', '사각형', 'SG']) { out.sg[d] = ids(d); }
out.names.SG = tableColumns('SG').filter((s) => s.column).map((s) => s.column.key);
out.carry.areaToSg = carriedSortKey('Area', 'SG');
out.carry.perimToSg = carriedSortKey('Perim.', 'SG');
out.carry.circToSg = carriedSortKey('Circ.', 'SG');
out.carry.solidityToSg = carriedSortKey('Solidity', 'SG');
out.carry.sgAreaToFeret = carriedSortKey('SG_AS', 'Feret');
out.carry.sgCircToRect = carriedSortKey('SG_CS', '사각형');
out.carry.role = carriedSortKey('role:length', 'SG');
out.carry.label = carriedSortKey('label', 'SG');
state.result.columns = input.plain;
for (const d of ['Feret', '타원', '사각형']) { out.plain[d] = ids(d); }
"""
    got = run_node(tmp_path, consts + "\n" + body + run, server_columns)
    imagej = ["label", "Area", "role:length", "role:width", "role:ratio", "Perim.", "Circ.", "Solidity", "note"]
    for d in ("Feret", "타원", "사각형"):
        assert got["sg"][d] == imagej, "SG 값이 있어도 다른 정의의 표는 예전 그대로입니다: %s" % d
        assert got["plain"][d] == imagej
    # 명세 S-3: 번호, 면적(SG), 길이(SG), 폭(SG), 장폭비(SG), 둘레(SG), 원형도(SG), 주의. 충실도는 숨깁니다.
    assert got["sg"]["SG"] == ["label", "SG_AS", "role:length", "role:width", "role:ratio", "SG_PL", "SG_CS", "note"]
    assert got["names"]["SG"] == ["SG_AS", "SG_L", "SG_W", "SG_LWR", "SG_PL", "SG_CS"], "한 표 안에서 정의를 섞지 않습니다"
    assert {v: k for k, v in SG_REPLACES.items()} == {"Area": "SG_AS", "Perim.": "SG_PL", "Circ.": "SG_CS"}
    assert got["carry"] == {"areaToSg": "SG_AS", "perimToSg": "SG_PL", "circToSg": "SG_CS", "solidityToSg": "Solidity",
                            "sgAreaToFeret": "Area", "sgCircToRect": "Circ.", "role": "role:length", "label": "label"}
    # 서버가 보낸 SG 열의 머리글 재료: 정의 이름 'SG', 결과표 열 이름, source 'sg'
    sg_cols = [c for c in server_columns["sg"] if c.get("source") == "sg"]
    assert [c["key"] for c in sg_cols] == ["SG_L", "SG_W", "SG_LWR", "SG_AS", "SG_PL", "SG_CS"]
    assert all(c["group"] == "SG" and c["imagej"] is None and c["file_name"] for c in sg_cols)
