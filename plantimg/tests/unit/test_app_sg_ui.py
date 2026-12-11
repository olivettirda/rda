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


def _call_args(text, start):
    """text[start] 가 '(' 일 때 짝 괄호까지의 인자를 맨 위 쉼표로 나눕니다(글 안의 쉼표는 이 파일의 대상 호출에 없음)."""
    depth, args, piece = 0, [], ""
    for ch in text[start:]:
        if ch in "([{":
            depth += 1
            if depth == 1:
                continue
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                args.append(piece.strip())
                return [a for a in args if a]
        elif ch == "," and depth == 1:
            args.append(piece.strip())
            piece = ""
            continue
        piece += ch
    raise AssertionError("괄호가 닫히지 않았습니다")


def _function_code(js_text, name):
    """app.js 에서 '  function <name>(' 이나 '  async function <name>(' 로 시작하는 함수 하나(두 칸 들여 쓴 닫는 괄호까지)의
    코드. 주석과 문자열은 뺍니다."""
    match = re.search(r"\n  (?:async )?function %s\(" % re.escape(name), js_text)
    assert match, name
    end = js_text.index("\n  }\n", match.start() + 1) + len("\n  }\n")
    return js_tokens(js_text[match.start() + 1:end])[2]


def _track_calls(code):
    """코드에서 trackAnalysis 를 부르는 곳마다의 인자 목록(함수 정의는 뺌)."""
    return [_call_args(code, m.end() - 1) for m in re.finditer(r"(?<![\w.])trackAnalysis\s*\(", code)
            if not code[max(0, m.start() - 9):m.start()].endswith("function ")]


def test_every_tracked_analysis_gets_the_overlay_number(js, js_text):
    """분석 작업을 따라가는 곳은 모두 보낼 설정(overlay)의 번호를 줍니다(SG 화면 재수정 2차 RC-01).

    번호 없이 부르면 작업이 끝날 때 보낼 설정을 조건 없이 지워, 그 작업이 도는 동안 넣은 값이 말없이 버려졌습니다(축척
    바꾸기와 새로 고침 뒤 찾은 작업).

    RC2-01(2026-12-10)부터는 어떤 번호를 주는지도 봅니다. 분석 요청(startAnalysis)은 그 요청에 실은 번호를 주고, 서버가
    요청을 받으면 그 번호를 사진마다 적어 둡니다(state.sentGen). 화면이 설정을 싣지 않은 작업(putScale 의 축척 바꾸기,
    refreshCurrent 가 찾은 작업)은 그 사진에서 마지막으로 보낸 번호(sentGenOf)를 줍니다. 예전처럼 따라가기 시작할 때의
    overlay 번호(overlayGenOf)를 주면 그 앞에 [수동 값]만 골라 둔 것이 작업이 끝날 때 지워지고, 0 을 주면 이미 보낸 변경이
    지워지지 않습니다. 세 곳의 동작은 흐름 시험(test_app_sg_e2e.py 의 scale_pick_before·scale_pick_other_window·
    scale_sent_before 단계)이 실제 화면에서 봅니다. 여기서는 부르는 꼴이 그 규칙에서 벗어나지 않았는지 봅니다.

    재확인 RCK-01(2026-12-10)부터는 작업이 끝났을 때 견주는 꼴도 봅니다. 받은 번호뿐 아니라 끝난 때의 마지막으로 보낸 번호
    (sentGenOf)와 같은 overlay 도 지우고, 숫자 칸이 기다리는 중이면 남깁니다. 부르는 세 곳의 꼴은 그대로입니다(따라가기
    시작할 때의 번호도 여전히 줍니다). 끝난 때의 overlay 번호(overlayGenOf)로 견주면 보내지 않은 변경까지 지우므로
    trackAnalysis 안에서는 그 함수를 쓰지 않습니다. 동작은 test_finished_job_clears_what_the_server_had_taken_by_the_time_it_ended
    와 흐름 시험의 scale_answer_first 단계가 봅니다."""
    calls = _track_calls(js["code"])
    assert len(calls) == 3, "startAnalysis, putScale, refreshCurrent 세 곳입니다. 늘리면 어떤 번호를 줄지 여기에 적어 주십시오"
    for args in calls:
        assert len(args) == 3, args
    third = {}
    for name in ("startAnalysis", "putScale", "refreshCurrent"):
        found = _track_calls(_function_code(js_text, name))
        assert len(found) == 1, (name, found)
        third[name] = re.sub(r"\s+", "", found[0][2])
    assert third == {"startAnalysis": "sentGen", "putScale": "sentGenOf(id)", "refreshCurrent": "sentGenOf(id)"}
    # 작업이 끝났을 때: 받은 번호와도, 끝난 때의 마지막으로 보낸 번호와도 견줍니다. 숫자 칸이 기다리는 중이면 남깁니다(RCK-01)
    track = re.sub(r"\s+", "", _function_code(js_text, "trackAnalysis"))
    assert ("if(!left||((sentGen===undefined||(left.gen||0)===sentGen||(left.gen||0)===sentGenOf(id))"
            "&&!numberWaiting(id))){state.overlay.delete(id);}") in track
    assert "overlayGenOf" not in track, "끝난 때의 overlay 번호로 견주면 보내지 않은 변경까지 지웁니다"
    # 요청이 받아들여진 뒤(따라가기 바로 앞)에 그 요청의 번호를 적습니다. 받지 않은 요청의 번호는 적지 않습니다
    start = re.sub(r"\s+", " ", _function_code(js_text, "startAnalysis"))
    assert re.search(r"state\.sentGen\.set\(id, sentGen\); trackAnalysis\(id, answer\.job_id, sentGen\);", start)
    assert len(re.findall(r"state\.sentGen\.set\(", re.sub(r"\s+", " ", js["code"]))) == 1, "번호를 적는 곳은 startAnalysis 하나입니다"
    # 목록에서 뺀 사진의 기록은 보낼 설정과 함께 지웁니다
    assert re.search(r"state\.sentGen\.delete\(id\)", _function_code(js_text, "removeImage"))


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
    ids = re.search(r"const EXPORT_LOCK_IDS = \[([^\]]+)\];", js_text).group(1)
    assert "'thin-input'" in ids and "'min-area-input'" in ids and "'settings-reset-button'" in ids
    groups = re.search(r"const EXPORT_LOCK_GROUPS = \[([^\]]+)\];", js_text).group(1)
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


def test_sent_number_is_kept_per_image_and_never_matches_an_unsent_change(tmp_path, js_text):
    """마지막으로 보낸 번호(sentGenOf)는 사진마다 따로 적히고, 번호는 바꿀 때마다 새로 매겨(touchOverlay) 사진끼리도 겹치지
    않습니다. 그래서 보내지 않은 변경의 번호는 어느 사진의 보낸 번호와도 같을 수 없고(RC2-01: 축척 작업이 끝날 때 지우지
    않음), 보낸 변경의 번호는 그 사진의 보낸 번호와 같습니다(지움). 보낸 뒤 또 바꾸면 달라집니다(남김)."""
    _need_node()
    stubs = """
const state = {overlay: new Map(), overlayGen: 0, sentGen: new Map()};
function change(id) {
  const overlay = state.overlay.get(id) || {settings: {}};
  touchOverlay(overlay);
  state.overlay.set(id, overlay);
}
"""
    body = "\n".join(js_function(js_text, n) for n in ("touchOverlay", "overlayGenOf", "sentGenOf"))
    run = """
out = {};
const pair = (id) => [overlayGenOf(id), sentGenOf(id)];
out.none = pair('p0');
change('p1');
state.sentGen.set('p1', overlayGenOf('p1'));      // p1: 바꾸고 보냄
change('p2');                                     // p2: 바꾸기만 함
out.sent = pair('p1');
out.unsent = pair('p2');
change('p1');                                     // p1: 보낸 뒤 또 바꿈
out.changedAfter = pair('p1');
state.overlay.delete('p1');
out.cleared = pair('p1');
"""
    got = run_node(tmp_path, stubs + body + run, {})
    assert got == {"none": [0, 0], "sent": [1, 1], "unsent": [2, 0], "changedAfter": [3, 1], "cleared": [0, 1]}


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


# 밀려난 작업·늦게 온 축척 답 시험이 함께 쓰는 토막: 화면 상태와, 부른 것을 적어 두는 가짜 함수들
_TRACK_STUBS = """
const state = {currentId: 'p1', info: null, overlay: new Map(), sentGen: new Map(), analysisJobs: new Map(),
               pendingScale: new Map(), requestWarnings: new Map(), exportAfter: null, version: 5, history: null};
const timers = new Map();
const busy = new Set();
let calls = [];
let onList = null;             // 목록을 새로 받는 동안 일어난 일
function isBusy(key) { return busy.has(key); }
function updateTableChrome() {}
function updateActions() {}
function renderAll() { calls.push('renderAll'); }
async function refreshList() {
  calls.push('refreshList');
  if (onList) { onList(); }
}
function startExport(imageIds, definition) { calls.push('export:' + JSON.stringify([imageIds || null, definition || null])); }
function reset() {
  state.currentId = 'p1';
  state.info = {id: 'p1', pending_job: null, analyzed: true};      // 작업을 따라가기 전에 받아 둔 사진 정보
  onList = null;
  for (const key of ['overlay', 'sentGen', 'analysisJobs', 'pendingScale', 'requestWarnings']) { state[key].clear(); }
  state.exportAfter = null;
  timers.clear();
  busy.clear();
  calls = [];
}
"""


def test_superseded_job_with_nothing_left_to_follow_is_settled(tmp_path, js_text):
    """밀려난(superseded) 작업을 따라가던 쪽이 사진 정보를 다시 받았는데 따라갈 작업이 없으면(밀어낸 작업이 벌써 끝남)
    정리를 합니다(마지막 검증 FUNC2-01). 예전에는 아무것도 하지 않아 서버가 이미 받은 변경이 '보내지 않은 설정'으로
    남았습니다(다른 창이 넣은 분석이 이 화면이 알기 전에 끝난 경우 등).

    app.js 의 trackAnalysis·nothingToFollow·settleSuperseded·sentGenOf·numberWaiting 을 떼어 내 node 로 돌립니다. 작업을
    묻는 일(followJob)은 'superseded' 를 돌려주는 가짜이고, 사진 정보를 다시 받는 일(refreshCurrent)은 경우마다 정한 답을
    화면 상태에 넣는 가짜입니다(진짜는 서버가 기다리는 작업을 알려 주면 그 작업을 따라가기 시작합니다. 가짜도 그렇게 적습니다).
    보는 것
      sent       서버가 이미 받은 변경(번호가 마지막으로 보낸 번호와 같음): 지우고, 축척 바꾸는 중 표시와 요청의 주의를 거두고,
                 목록을 새로 받고 화면을 다시 그립니다
      unsent     아직 보내지 않은 변경(번호가 다름): 남깁니다(RC2-01 과 같은 규칙). 나머지 정리는 합니다
      waiting    숫자 칸이 0.5초를 기다리는 중: 번호가 같아도 남깁니다
      neverDone  한 번도 분석하지 못한 사진: 남깁니다(고른 설정을 다음 [분석]에 실어야 합니다)
      pending    서버에 기다리는 작업이 있어 그 작업을 따라가기 시작함: 정리하지 않습니다(그 작업이 끝날 때 합니다)
      pendingOnly 서버에 기다리는 작업이 있는데 화면이 아직 따라가지 않음(가짜만 만드는 경우): 그래도 정리하지 않습니다
      trackedOnly 사진 정보에는 기다리는 작업이 없는데 화면이 그사이 다른 작업을 따라가기 시작함: 정리하지 않습니다
      failed     사진 정보를 받지 못함(연결 끊김 등): 정리하지 않습니다(전에 받아 둔 정보로 판단하지 않음)
      chained    분석이 끝나면 이어서 내보내기로 해 둠: 이어서 내보냅니다(누를 때의 사진 묶음·정의 그대로)
      chainedBusy 그런데 분석 요청이 가는 중: 내보내지 않고 그대로 둡니다(그 분석이 끝날 때 합니다)
      chainedNew 그런데 목록을 새로 받는 동안 새 작업을 따라가기 시작함: 내보내지 않고 그대로 둡니다
      otherImage 그사이 다른 사진을 고름: 사진 정보를 받지 않고 아무것도 하지 않습니다
      switched   사진 정보를 받는 동안 다른 사진을 고름: 그 사진의 정보로 이 사진을 정리하지 않습니다
      displaced  따라가던 자리를 더 새 작업에 내줌: 아무것도 하지 않습니다(전부터 있던 동작)"""
    _need_node()
    stubs = _TRACK_STUBS + """
let view = {status: 'superseded'};
let answer = null;             // refreshCurrent 가 받을 사진 정보(null 이면 받지 못함)
let takeover = null;           // followJob 이 도는 동안 자리를 가져갈 작업 번호
let follows = true;            // refreshCurrent 가 찾은 기다리는 작업을 따라가기 시작하는지(진짜는 늘 따라갑니다)
let alsoTracks = null;         // refreshCurrent 가 도는 동안 화면이 따라가기 시작한 다른 작업
let switchTo = null;           // refreshCurrent 가 도는 동안 고른 다른 사진
async function followJob(jobId) {
  calls.push('follow:' + jobId);
  if (takeover) { state.analysisJobs.set('p1', takeover); }
  return view;
}
async function refreshCurrent() {
  calls.push('refreshCurrent');
  if (!answer) { return false; }
  state.info = Object.assign({id: state.currentId}, answer);
  if (answer.pending_job && follows) { state.analysisJobs.set(state.currentId, answer.pending_job); }
  if (alsoTracks) { state.analysisJobs.set(state.currentId, alsoTracks); }
  if (switchTo) {
    state.currentId = switchTo;
    state.info = {id: switchTo, pending_job: null, analyzed: true};
  }
  return true;
}
function change(id, sent) {
  const overlay = {settings: {thin_kernel: 'rect'}, gen: 7};
  state.overlay.set(id, overlay);
  state.sentGen.set(id, sent ? 7 : 3);
  state.pendingScale.set(id, {scale: {}});
  state.requestWarnings.set(id, [{code: 'memory_low'}]);
}
function look() {
  return {overlay: state.overlay.has('p1'), pendingScale: state.pendingScale.has('p1'),
          warnings: state.requestWarnings.has('p1'), tracking: state.analysisJobs.get('p1') || null,
          exportAfter: Boolean(state.exportAfter), calls: calls.slice()};
}
"""
    body = "\n".join(js_any_function(js_text, n) for n in ("sentGenOf", "numberWaiting", "nothingToFollow",
                                                            "settleSuperseded", "trackAnalysis"))
    run = """
async function main() {
  const out = {};
  const run = async (name, prepare) => {
    reset();
    view = {status: 'superseded'};
    answer = {pending_job: null, analyzed: true};
    takeover = null;
    follows = true;
    alsoTracks = null;
    switchTo = null;
    change('p1', true);
    if (prepare) { prepare(); }
    await trackAnalysis('p1', 'j3', sentGenOf('p1'));
    out[name] = look();
  };
  await run('sent');
  await run('unsent', () => change('p1', false));
  await run('waiting', () => timers.set('settings', {owner: 'p1'}));
  await run('neverDone', () => { answer = {pending_job: null, analyzed: false}; });
  await run('pending', () => { answer = {pending_job: 'j4', analyzed: true}; });
  await run('pendingOnly', () => { answer = {pending_job: 'j4', analyzed: true}; follows = false; });
  await run('trackedOnly', () => { alsoTracks = 'j5'; });
  await run('failed', () => { answer = null; });
  await run('chained', () => { state.exportAfter = {id: 'p1', imageIds: ['p1', 'p2'], definition: 'SG'}; });
  await run('chainedBusy', () => { state.exportAfter = {id: 'p1', imageIds: null}; busy.add('analyze-request'); });
  await run('chainedNew', () => {
    state.exportAfter = {id: 'p1', imageIds: null};
    onList = () => state.analysisJobs.set('p1', 'j6');
  });
  await run('otherImage', () => { state.currentId = 'p2'; });
  await run('switched', () => { switchTo = 'p2'; });
  await run('displaced', () => { takeover = 'j9'; });
  return out;
}
"""
    got = run_node_async(tmp_path, stubs + body + run, {})
    settled = ["follow:j3", "refreshCurrent", "refreshList", "renderAll"]
    base = {"pendingScale": False, "warnings": False, "tracking": None, "exportAfter": False}
    assert got["sent"] == dict(base, overlay=False, calls=settled)
    assert got["unsent"] == dict(base, overlay=True, calls=settled)
    assert got["waiting"] == dict(base, overlay=True, calls=settled)
    assert got["neverDone"] == dict(base, overlay=True, calls=settled)
    kept = {"overlay": True, "pendingScale": True, "warnings": True, "exportAfter": False}
    assert got["pending"] == dict(kept, tracking="j4", calls=["follow:j3", "refreshCurrent"])
    assert got["pendingOnly"] == dict(kept, tracking=None, calls=["follow:j3", "refreshCurrent"])
    assert got["trackedOnly"] == dict(kept, tracking="j5", calls=["follow:j3", "refreshCurrent"])
    assert got["failed"] == dict(kept, tracking=None, calls=["follow:j3", "refreshCurrent"])
    assert got["chained"] == dict(base, overlay=False, calls=settled + ['export:[["p1","p2"],"SG"]'])
    assert got["chainedBusy"] == dict(base, overlay=False, exportAfter=True, calls=settled)
    assert got["chainedNew"] == dict(base, overlay=False, exportAfter=True, tracking="j6", calls=settled)
    assert got["otherImage"] == dict(kept, tracking=None, calls=["follow:j3"])
    assert got["switched"] == dict(kept, tracking=None, calls=["follow:j3", "refreshCurrent"])
    assert got["displaced"] == dict(kept, tracking="j9", calls=["follow:j3"])


def test_refresh_current_tells_whether_fresh_info_was_adopted(tmp_path, js_text):
    """refreshCurrent 는 방금 받은 사진 정보를 화면이 받아들였을 때만 true 를 돌려줍니다(마지막 검증 FUNC2-01). 밀려난 작업을
    따라가던 쪽이 '따라갈 작업이 없다'를 방금 받은 정보로만 판단하려고 이 값을 봅니다(받지 못했는데 전에 받아 둔 정보로
    정리하면 안 됩니다. 늘 false 이면 정리가 한 번도 일어나지 않습니다).

    app.js 의 refreshCurrent·sentGenOf 를 떼어 내 node 로 돌립니다. 서버에 묻는 일(request)과 받아들이는 일(adoptInfo)은
    경우마다 정한 대로 답하는 가짜입니다.
      none      고른 사진이 없음 → false(묻지 않음)
      lost      받지 못함(연결 끊김 등) → false
      stale     받는 동안 더 새 요청이 나감 → false
      switched  받는 동안 다른 사진을 고름 → false
      rejected  오래된 답이라 버림(adoptInfo 가 false) → false
      unloaded  서버가 사진을 메모리에 두고 있지 않아 다시 읽음 → false
      plain     분석 전 사진의 정보를 받아들임 → true
      analyzed  분석한 사진: 결과도 받음 → true
      pending   서버에 기다리는 작업이 있음: 마지막으로 보낸 번호를 주어 그 작업을 따라가고 → true
      tracked   그 작업을 이미 따라가고 있음: 한 번 더 따라가지 않고 → true"""
    _need_node()
    stubs = _TRACK_STUBS + """
state.seq = {info: 0};
state.loadingId = null;
let reply = null;              // request 가 돌려줄 사진 정보(null 이면 던짐)
let during = null;             // 받는 동안 일어난 일
let adopt = true;
let tracked = [];
class Lost extends Error {}
async function request(method, url) {
  calls.push(method + ' ' + url);
  if (during) { during(); }
  if (!reply) { throw new Lost('끊김'); }
  return reply;
}
function reportError(source) { calls.push('error:' + source); }
function adoptInfo(info) {
  if (adopt) { state.info = info; }
  return adopt;
}
async function selectImage(id) { calls.push('select:' + id); }
function trackAnalysis(id, jobId, sentGen) { tracked.push([id, jobId, sentGen]); state.analysisJobs.set(id, jobId); }
async function loadResult(attempt) { calls.push('loadResult:' + attempt); }
function dropResult() { calls.push('dropResult'); }
"""
    body = "\n".join(js_any_function(js_text, n) for n in ("sentGenOf", "refreshCurrent"))
    run = """
async function main() {
  const out = {};
  const run = async (name, info, prepare) => {
    reset();
    state.seq.info = 0;
    state.sentGen.set('p1', 7);
    tracked = [];
    reply = info;
    during = null;
    adopt = true;
    if (prepare) { prepare(); }
    const got = await refreshCurrent();
    out[name] = {got: got, calls: calls.slice(), tracked: tracked.slice()};
  };
  const info = (more) => Object.assign({id: 'p1', loaded: true, analyzed: false, pending_job: null}, more || {});
  await run('none', info(), () => { state.currentId = null; });
  await run('lost', null);
  await run('stale', info(), () => { during = () => { state.seq.info += 1; }; });
  await run('switched', info(), () => { during = () => { state.currentId = 'p2'; }; });
  await run('rejected', info(), () => { adopt = false; });
  await run('unloaded', info({loaded: false}));
  await run('plain', info());
  await run('analyzed', info({analyzed: true}));
  await run('pending', info({analyzed: true, pending_job: 'j4'}));
  await run('tracked', info({analyzed: true, pending_job: 'j4'}), () => state.analysisJobs.set('p1', 'j4'));
  return out;
}
"""
    got = run_node_async(tmp_path, stubs + body + run, {})
    ask = "GET /api/images/p1"
    assert got["none"] == {"got": False, "calls": [], "tracked": []}
    assert got["lost"] == {"got": False, "calls": [ask, "error:load"], "tracked": []}
    for name in ("stale", "switched", "rejected"):
        assert got[name] == {"got": False, "calls": [ask], "tracked": []}, name
    assert got["unloaded"] == {"got": False, "calls": [ask, "select:p1"], "tracked": []}
    assert got["plain"] == {"got": True, "calls": [ask, "dropResult", "renderAll"], "tracked": []}
    assert got["analyzed"] == {"got": True, "calls": [ask, "loadResult:0", "renderAll"], "tracked": []}
    assert got["pending"] == {"got": True, "calls": [ask, "loadResult:0", "renderAll"], "tracked": [["p1", "j4", 7]]}
    assert got["tracked"] == {"got": True, "calls": [ask, "loadResult:0", "renderAll"], "tracked": []}


def test_late_scale_answer_does_not_take_over_a_newer_job(tmp_path, js_text):
    """축척 요청(putScale)의 답이 오기를 기다리는 동안 화면이 다른 분석 작업을 따라가기 시작했으면(축척 요청 뒤에 누른 모양
    단추·토글의 분석 요청이 먼저 답을 받음. 서버에서는 그 작업이 축척 작업을 밀어냄), 늦게 온 축척 답의 작업으로 그 자리를
    빼앗지 않습니다(마지막 검증 FUNC2-01). 빼앗으면 새 작업이 끝난 것을 받아 줄 곳이 없어, 서버가 이미 쓴 변경이 '보내지
    않은 설정'으로 남았습니다. 따라가던 작업이 요청을 보낼 때와 같거나 없으면 예전처럼 축척 작업을 따라갑니다.

    app.js 의 putScale·sentGenOf 를 떼어 내 node 로 돌립니다. 서버에 묻는 일(request)은 답을 주기 전에 경우마다 정한 대로
    '그사이에 일어난 일'(따라가는 작업이 바뀜)을 화면 상태에 넣는 가짜입니다. 실제 화면에서의 같은 순서는 흐름 시험
    (tests/integration/test_app_sg_e2e.py 의 scale_put_late 단계)이 봅니다."""
    _need_node()
    stubs = _TRACK_STUBS + """
let during = null;             // 축척 답을 기다리는 동안 일어난 일
let tracked = [];
function exportLocked() { return false; }
function setScaleError() {}
function busyBegin(key) { busy.add(key); }
function busyEnd(key) { busy.delete(key); }
function restoreFocus() {}
function trackAnalysis(id, jobId, sentGen) { tracked.push([id, jobId, sentGen]); state.analysisJobs.set(id, jobId); }
async function request(method, url, body) {
  calls.push(method + ' ' + url + ' ' + JSON.stringify(body));
  if (during) { during(); }
  return {version: 5, job_id: 'j3', scale: {dpi: 300}, warnings: [], min_area: null, thin: null, history: null};
}
"""
    body = "\n".join(js_any_function(js_text, n) for n in ("sentGenOf", "putScale"))
    run = """
async function main() {
  const out = {};
  const run = async (name, before, happens) => {
    reset();
    tracked = [];
    state.info = {id: 'p1'};
    state.sentGen.set('p1', 7);
    if (before) { state.analysisJobs.set('p1', before); }
    during = happens || null;
    const ok = await putScale({method: 'dpi', dpi: 300});
    out[name] = {ok: ok, tracked: tracked.slice(), tracking: state.analysisJobs.get('p1') || null,
                 pendingScale: state.pendingScale.has('p1'), busy: Array.from(busy), sent: calls[0]};
  };
  await run('alone', null, null);
  await run('sameJob', 'j2', null);
  await run('newerJob', null, () => state.analysisJobs.set('p1', 'j4'));
  await run('replacedJob', 'j2', () => state.analysisJobs.set('p1', 'j4'));
  await run('endedJob', 'j2', () => state.analysisJobs.delete('p1'));
  await run('foundSame', null, () => state.analysisJobs.set('p1', 'j3'));
  return out;
}
"""
    got = run_node_async(tmp_path, stubs + body + run, {})
    sent = 'PUT /api/images/p1/scale {"base_version":5,"method":"dpi","dpi":300}'
    follow = {"ok": True, "tracked": [["p1", "j3", 7]], "tracking": "j3", "pendingScale": True, "busy": [], "sent": sent}
    assert got["alone"] == follow, "따라가던 작업이 없으면 축척 작업을 따라갑니다"
    assert got["sameJob"] == follow, "요청을 보낼 때 따라가던 작업 그대로이면 축척 작업이 더 새 작업입니다"
    assert got["endedJob"] == follow, "따라가던 작업이 그사이 끝났으면 축척 작업을 따라갑니다"
    keep = {"ok": True, "tracked": [], "pendingScale": True, "busy": [], "sent": sent}
    assert got["newerJob"] == dict(keep, tracking="j4"), "그사이 따라가기 시작한 작업의 자리를 빼앗지 않습니다"
    assert got["replacedJob"] == dict(keep, tracking="j4")
    assert got["foundSame"] == dict(keep, tracking="j3"), "이미 따라가고 있는 같은 작업을 한 번 더 따라가지 않습니다"


# 끝난 작업의 정리(trackAnalysis 의 '끝남' 갈래)를 돌려 보는 토막: 작업을 묻는 일(followJob)은 시험이 답을 줄 때까지 기다리는
# 가짜라서, 같은 작업을 따라가는 둘 가운데 누가 먼저 '끝남'을 받을지 시험이 정합니다. 사진 정보를 다시 받는 일(refreshCurrent)은
# 진짜처럼 서버에 기다리는 작업이 있으면 마지막으로 보낸 번호를 주어 그 작업을 따라가기 시작합니다
_DONE_STUBS = _TRACK_STUBS + """
state.notes = [];
state.result = null;
state.focusTableAfterAnalysis = false;
let waiters = [];              // followJob 이 답을 기다리는 곳(부른 차례대로): {jobId, give(view)}
let spawned = [];              // refreshCurrent 가 따라가기 시작한 작업의 약속
let pendingOnServer = null;    // refreshCurrent 가 받을 사진 정보의 pending_job
function followJob(jobId) {
  calls.push('follow:' + jobId);
  return new Promise((resolve) => waiters.push({jobId: jobId, give: resolve}));
}
async function refreshCurrent() {
  calls.push('refreshCurrent');
  state.info = {id: state.currentId, pending_job: pendingOnServer, analyzed: true};
  if (pendingOnServer && state.analysisJobs.get(state.currentId) !== pendingOnServer) {
    spawned.push(trackAnalysis(state.currentId, pendingOnServer, sentGenOf(state.currentId)));
  }
  return true;
}
function clearError(source) { calls.push('clearError:' + source); }
function clearNote(source) { calls.push('clearNote:' + source); }
function toast() {}
function setNote() {}
function setError(source) { calls.push('setError:' + source); }
function reportError(source) { calls.push('reportError:' + source); }
function dropExportAfter() {}
function imageBrief() { return {status: 'analyzed'}; }
function rereadActions() { return []; }
function analysisRunning() { return state.analysisJobs.size > 0; }
function announce() { calls.push('announce'); }
function noObjectsText() { return ''; }
function fresh() {
  reset();
  waiters = [];
  spawned = [];
  pendingOnServer = null;
}
function look() {
  return {overlay: state.overlay.has('p1'), tracking: state.analysisJobs.get('p1') || null, calls: calls.slice()};
}
const DONE = {status: 'done', result: {}};
"""


def test_finished_job_clears_what_the_server_had_taken_by_the_time_it_ended(tmp_path, js_text):
    """작업이 '끝남'으로 끝났을 때 보낼 설정(overlay)을 지울지는, 따라가기 시작할 때 받은 번호뿐 아니라 끝난 때의 마지막으로
    보낸 번호(sentGenOf)로도 견줍니다(재확인 RCK-01, 2026-12-10).

    분석 요청(모양 단추)과 축척 요청(dpi)이 함께 가는 중에 서버는 분석 요청을 먼저 받고 화면은 축척 답을 먼저 받으면,
    putScale 이 축척 작업을 따라가기 시작할 때 주는 번호는 아직 옛 값입니다(분석 요청의 답이 와야 state.sentGen 이 바뀜).
    그 뒤 분석 작업이 밀린 것을 보고 refreshCurrent 가 같은 축척 작업을 새 번호로 한 번 더 따라가는데, 옛 번호를 받은 쪽이
    먼저 '끝남'을 받으면 고치기 전에는 overlay 를 남겼고(번호가 다름) 늦은 쪽은 자리를 잃어 말없이 돌아가, 서버가 이미 받아
    분석까지 끝낸 변경이 '보내지 않은 설정'으로 남았습니다(표가 흐리고 주 버튼이 [분석], 목록에 ↻, 내보내기가 막힘).

    app.js 의 trackAnalysis·nothingToFollow·settleSuperseded·sentGenOf·overlayGenOf·numberWaiting 을 떼어 내 node 로 돌립니다.
    같은 작업 j8 을 둘이 따라갑니다(먼저 쪽은 그때의 마지막으로 보낸 번호, 나중 쪽은 그사이 바뀐 번호를 받음)
      sent          그사이 서버가 그 변경(번호 7)을 받음, 옛 번호 쪽이 먼저 끝남을 받음: 지웁니다(고치기 전에는 남김).
                    늦은 쪽은 아무것도 하지 않습니다(목록·사진 정보를 한 번 더 받지 않음)
      sentNewFirst  같은 경우에 새 번호 쪽이 먼저 받음: 지웁니다(전부터 그랬습니다). 누가 먼저 받든 결과가 같아야 합니다
      notAnswered   분석 요청의 답이 아직 오지 않음(마지막으로 보낸 번호가 그대로 옛 값): 남깁니다
      changedAfter  서버가 받은 뒤에 또 바꿈(번호가 더 새 것. 아직 보내지 않음): 남깁니다(RC2-01 의 규칙)
      waiting       번호는 같지만 숫자 칸이 0.5초를 기다리는 중: 남깁니다(RC-01)
    하나가 따라가는 경우(전부터 있던 규칙이 그대로인지)
      carried       그 요청에 실은 변경: 지웁니다(V-FUNC-01)
      carriedNumberOnly  받은 번호와는 같고 마지막으로 보낸 번호와는 다름(받은 번호로 견주는 줄이 그대로 있는지): 지웁니다
      carriedThenChanged  보낸 뒤에 또 바꿈: 남깁니다
      neverSent     한 번도 보내지 않은 변경(축척을 바꾸기 앞에 [수동 값]만 고름. 마지막으로 보낸 번호 0): 남깁니다(RC2-01)
      carriedWaiting 실은 변경이지만 숫자 칸이 기다리는 중: 남깁니다
      noNumber      번호 없이 부름: 예전처럼 지웁니다
      noOverlay     보낼 설정이 없음: 그대로 끝납니다
    chain 은 위의 순서를 처음부터 잇습니다: 축척 작업 j8 을 옛 번호로 따라감 → 분석 요청의 답이 와 번호 7 을 적고 분석 작업
    j7 을 따라감 → j7 이 밀려남 → 사진 정보에 기다리는 작업 j8 → 같은 작업을 번호 7 로 한 번 더 따라감 → 먼저 따라가던
    쪽이 먼저 '끝남'을 받음. 끝나면 overlay 가 없고 따라가는 작업도 없어야 합니다. 실제 화면에서의 같은 순서는 흐름 시험
    (tests/integration/test_app_sg_e2e.py 의 scale_answer_first 단계)이 봅니다."""
    _need_node()
    body = "\n".join(js_any_function(js_text, n) for n in ("sentGenOf", "overlayGenOf", "numberWaiting", "nothingToFollow",
                                                            "settleSuperseded", "trackAnalysis"))
    run = """
async function main() {
  const out = {};
  const two = async (name, o) => {
    fresh();
    state.overlay.set('p1', {settings: {thin_kernel: 'rect'}, gen: o.gen});
    state.sentGen.set('p1', o.sentAtStart);
    const first = trackAnalysis('p1', 'j8', sentGenOf('p1'));      // 먼저 따라가기 시작(putScale 이 부르는 꼴)
    state.sentGen.set('p1', o.sentAtEnd);                          // 그사이 분석 요청의 답이 옴(startAnalysis 가 적는 꼴)
    if (o.changedTo) { state.overlay.get('p1').gen = o.changedTo; }
    const second = trackAnalysis('p1', 'j8', sentGenOf('p1'));     // 같은 작업을 한 번 더 따라감(refreshCurrent 가 부르는 꼴)
    if (o.waiting) { timers.set('settings', {owner: 'p1'}); }
    const order = o.newFirst ? [[1, second], [0, first]] : [[0, first], [1, second]];
    waiters[order[0][0]].give(DONE);
    await order[0][1];
    const afterFirst = look();
    waiters[order[1][0]].give(DONE);
    await order[1][1];
    out[name] = {afterFirst: afterFirst, afterSecond: look()};
  };
  await two('sent', {gen: 7, sentAtStart: 3, sentAtEnd: 7});
  await two('sentNewFirst', {gen: 7, sentAtStart: 3, sentAtEnd: 7, newFirst: true});
  await two('notAnswered', {gen: 7, sentAtStart: 3, sentAtEnd: 3});
  await two('changedAfter', {gen: 7, sentAtStart: 3, sentAtEnd: 7, changedTo: 9});
  await two('waiting', {gen: 7, sentAtStart: 3, sentAtEnd: 7, waiting: true});
  const one = async (name, o, param) => {
    fresh();
    if (o.gen) { state.overlay.set('p1', {settings: {thin_kernel: 'rect'}, gen: o.gen}); }
    state.sentGen.set('p1', o.sent);
    if (o.waiting) { timers.set('settings', {owner: 'p1'}); }
    const done = trackAnalysis('p1', 'j8', param);
    waiters[0].give(DONE);
    await done;
    out[name] = look();
  };
  await one('carried', {gen: 7, sent: 7}, 7);
  await one('carriedNumberOnly', {gen: 7, sent: 3}, 7);
  await one('carriedThenChanged', {gen: 9, sent: 7}, 7);
  await one('neverSent', {gen: 9, sent: 0}, 0);
  await one('carriedWaiting', {gen: 7, sent: 7, waiting: true}, 7);
  await one('noNumber', {gen: 9, sent: 7}, undefined);
  await one('noOverlay', {gen: 0, sent: 7}, 7);
  // 같은 순간에 낸 분석 요청과 축척 요청: 서버는 분석 요청(작업 j7)을 먼저 받고, 화면은 축척 답(작업 j8)을 먼저 받음
  fresh();
  state.overlay.set('p1', {settings: {thin_kernel: 'rect'}, gen: 7});
  state.sentGen.set('p1', 3);
  const scale = trackAnalysis('p1', 'j8', sentGenOf('p1'));
  state.sentGen.set('p1', 7);
  const sent = trackAnalysis('p1', 'j7', 7);
  pendingOnServer = 'j8';
  waiters[1].give({status: 'superseded'});
  await sent;
  const followers = waiters.map((w) => w.jobId);
  const numbers = {tracking: state.analysisJobs.get('p1'), overlay: state.overlay.has('p1')};
  pendingOnServer = null;
  waiters[0].give(DONE);
  await scale;
  const afterFirst = look();
  waiters[2].give(DONE);
  await spawned[0];
  out.chain = {followers: followers, whileRunning: numbers, afterFirst: afterFirst, afterSecond: look()};
  return out;
}
"""
    got = run_node_async(tmp_path, _DONE_STUBS + body + run, {})
    both = ["follow:j8", "follow:j8"]
    ended = ["clearError:analyze", "clearNote:analysis", "refreshList", "refreshCurrent"]

    def after(overlay):
        return {"overlay": overlay, "tracking": None, "calls": both + ended}

    for name, kept in (("sent", False), ("sentNewFirst", False), ("notAnswered", True), ("changedAfter", True),
                       ("waiting", True)):
        # 먼저 '끝남'을 받은 쪽이 정리하고, 늦은 쪽은 자리가 없어 아무것도 하지 않습니다(부른 것이 늘지 않음)
        assert got[name] == {"afterFirst": after(kept), "afterSecond": after(kept)}, name
    for name, kept in (("carried", False), ("carriedNumberOnly", False), ("carriedThenChanged", True), ("neverSent", True),
                       ("carriedWaiting", True), ("noNumber", False), ("noOverlay", False)):
        assert got[name] == {"overlay": kept, "tracking": None, "calls": ["follow:j8"] + ended}, name
    chain = got["chain"]
    assert chain["followers"] == ["j8", "j7", "j8"], "밀려난 분석 작업을 따라가던 쪽이 축척 작업을 한 번 더 따라갑니다"
    assert chain["whileRunning"] == {"tracking": "j8", "overlay": True}
    calls = ["follow:j8", "follow:j7", "refreshCurrent", "follow:j8"] + ended
    assert chain["afterFirst"] == {"overlay": False, "tracking": None, "calls": calls}
    assert chain["afterSecond"] == chain["afterFirst"]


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
      idle     서버가 바쁘지 않으면(busy 아님) 축척을 바꾸는 중이라는 표시를 거둡니다. 바쁘면 그대로 둡니다"""
    _need_node()
    stubs = """
const state = {currentId: 'p1', info: null, version: 0, history: null, pendingScale: new Map()};
let shown = [];
function viewerCall(name, info) { shown.push(name + ':' + info.version); }
"""
    run = """
out = {};
const info = (version, more) => Object.assign({id: 'p1', version: version, loaded: true, busy: true, pending_job: 'j4',
                                               history: {v: version}}, more || {});
const look = () => ({version: state.version, pending: state.info ? state.info.pending_job : null, history: state.history,
                     scale: state.pendingScale.has('p1'), shown: shown.slice()});
state.pendingScale.set('p1', {scale: {}});
out.first = [adoptInfo(info(5)), look()];
out.same = [adoptInfo(info(5, {pending_job: 'j5'})), look()];
out.newer = [adoptInfo(info(6, {pending_job: 'j6'})), look()];
out.older = [adoptInfo(info(5, {pending_job: 'j4'})), look()];
out.other = [adoptInfo(info(9, {id: 'p2'})), look()];
out.idle = [adoptInfo(info(6, {busy: false, pending_job: null, loaded: false})), look()];
"""
    got = run_node(tmp_path, stubs + js_function(js_text, "adoptInfo") + run, {})
    assert got["first"] == [True, {"version": 5, "pending": "j4", "history": {"v": 5}, "scale": True, "shown": ["setImage:5"]}]
    assert got["same"] == [True, {"version": 5, "pending": "j5", "history": {"v": 5}, "scale": True,
                                  "shown": ["setImage:5", "setImage:5"]}]
    newer = {"version": 6, "pending": "j6", "history": {"v": 6}, "scale": True, "shown": ["setImage:5", "setImage:5", "setImage:6"]}
    assert got["newer"] == [True, newer]
    assert got["older"] == [False, newer], "오래된 답은 버리고 화면 상태를 그대로 둡니다"
    assert got["other"] == [False, newer]
    assert got["idle"] == [True, dict(newer, pending=None, scale=False)]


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
