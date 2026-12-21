"""Phase 8 '사용자 확인' 9건의 답(2026-12-21, 사용자 말 '전부 추천안대로 해')을 화면 파일과 문서에서 봅니다.

docs/PHASE8_LIST.md 끝의 '사용자 확인 답(2026-12-21)' 절이 출처입니다. 고친 것은 다섯입니다.
    P8-24  색 범주 범례 아래 글은 첫 문장만 보이고, 둘째 문장('QA 그림에는 …')은 [자세히](기존 접는 꼴) 안
    P8-25  화면에서 사진 수는 '장'으로 셈('내보내지 않은 사진 N장' 등)
    P8-26  '마지막 내보내기'의 단추는 [결과 폴더 열기](사이드바의 [폴더 열기]와 다른 일)
    P8-27  키 이름 뒤 조사는 붙여 씀('Enter를', 'Enter로', 'Esc를')
    P8-15  모두 분석 확인 상자가 열린 동안 채운 단추는 [분석 시작] 하나
P8-14 는 docs/DESIGN.md 3장의 예외 한 줄을, 나머지(P8-13·P8-28 그대로, P8-29 뒤로 미룸)는 결정 기록만 봅니다.
화면을 움직여 재는 것은 흐름 시험(test_app_color_e2e·test_app_phase8_e2e·test_app_e2e·test_app_parts_e2e)이 봅니다.
node 가 있으면 app.js 의 작은 함수를 떼어 돌려 봅니다(없으면 건너뛰고, PLANTIMG_REQUIRE_BROWSER=1 이면 실패).
"""

import os
import re
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_app_sg_ui import _need_node, js_function, run_node  # noqa: E402
from test_app_static_ui import _Collector, by_id, has_class, js_tokens, screen_strings  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
STATIC = os.path.join(ROOT, "plantimg", "app", "static")
DOCS = os.path.join(ROOT, "docs")

LEGEND_FIRST = "분석한 물체 안만 칠합니다(내가 뺀 물체는 칠하고, 프로그램이 뺀 가장자리·작은 물체는 칠하지 않습니다)."
LEGEND_MORE = "QA 그림에는 사진 전체의 분류를 칠합니다."
# 키 이름 뒤에 띄어 쓴 조사(P8-27). '키'(명사)는 띄어 쓰므로 넣지 않습니다
KEY_SPACE_PARTICLE = re.compile(
    r"\b(Enter|Esc|Escape|Delete|Backspace|Tab|Space|Shift|Ctrl|Alt|Home|End|PageUp|PageDown|Ctrl\+[A-Z])"
    r" +(를|을|으로|로|는|은|가|와|과|도|만|에서|에|이나|나)(?=[\s,.)'\"]|$)")


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


@pytest.fixture(scope="module")
def html():
    return read(STATIC, "index.html")


@pytest.fixture(scope="module")
def js():
    return read(STATIC, "app.js")


@pytest.fixture(scope="module")
def page(html):
    c = _Collector()
    c.feed(html)
    c.close()
    assert c.problems == [] and c.stack == []
    return c


def _inside(e, tag, cls=None, ident=None):
    return any(p["tag"] == tag and (cls is None or has_class(p, cls)) and (ident is None or p["attrs"].get("id") == ident)
               for p in e["parents"])


# ---------------------------------------------------------------------------
# P8-24: 범례 아래 둘째 문장은 [자세히] 안
# ---------------------------------------------------------------------------

def test_P8_24_범례_아래는_첫_문장만_보이고_둘째_문장은_자세히_안(page):
    legend = [e for e in page.elements if _inside(e, "div", ident="category-legend")]
    notes = [e for e in legend if has_class(e, "legend-note")]
    assert len(notes) == 1 and notes[0]["tag"] == "p" and notes[0]["text"].strip() == LEGEND_FIRST, notes
    assert not _inside(notes[0], "details")
    details = [e for e in legend if e["tag"] == "details"]
    assert len(details) == 1 and has_class(details[0], "more") and has_class(details[0], "legend-more")
    assert "open" not in details[0]["attrs"], "처음에는 접혀 있습니다"
    inner = [e for e in legend if details[0] in e["parents"]]
    assert [(e["tag"], e["text"].strip()) for e in inner] == [("summary", "자세히"), ("p", LEGEND_MORE)], inner
    # 둘째 문장은 범례 안에 한 번만(보이는 줄에 남지 않음)
    assert sum(LEGEND_MORE in e["text"] for e in legend) == 1


def test_P8_24_자세히는_첫_문장_아래_한_줄을_다_쓴다():
    css = re.sub(r"/\*.*?\*/", "", read(STATIC, "app.css"), flags=re.S)
    m = re.search(r"\n\.legend-more \{([^}]*)\}", css)
    assert m, ".legend-more 규칙이 없습니다"
    body = " ".join(m.group(1).split())
    assert "flex: 1 1 100%;" in body and "margin-top: 0;" in body, body


# ---------------------------------------------------------------------------
# P8-25: 사진 수는 '장'
# ---------------------------------------------------------------------------

def test_P8_25_사진을_개로_세는_글이_없다(js):
    # 주석을 뺀 코드에서 봅니다: '…사진 ' + 수 + '개…' 꼴(이어 붙인 글)과 '사진 3개' 꼴(한 글 안)
    no_comments = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    no_comments = re.sub(r"(?m)^\s*//.*$", "", no_comments)
    joined = re.findall(r"사진 ' \+ [^'\n;]+ \+ '개", no_comments)     # 수 자리에 글이 없는 한 덩어리만
    assert joined == [], joined
    for text in js_tokens(js)[0]:
        assert not re.search(r"사진 \d+개", text), text
    assert "title: '내보내지 않은 사진 ' + leftOut.length + '장'" in js
    assert "title: '축척을 적용하지 못한 사진 ' + skipped.length + '장'" in js


def test_P8_25_사진_목록의_나머지도_장으로_센다(js, tmp_path):
    """알림 아래 목록은 다섯 줄만 보이고 나머지는 [나머지 N…]으로 접습니다. 사진 목록이면 '장', 파일 목록이면 '개'."""
    for source in ("'export'", "'scale-folder'"):
        start = js.index("setNote(%s, {title: " % source)
        call = js[start:js.index("});", start)]
        assert "unit: '장'" in call, call
    start = js.index("setNote('open', {title: '열지 않은 파일 ")
    assert "unit:" not in js[start:js.index("});", start)], "파일은 '개'로 셉니다"
    _need_node()
    stub = """
const SKIPPED_SHOWN = 5;
function el(tag, props, ...kids) {
  const node = {tag: tag, text: (props && props.text) || '', kids: []};
  for (const k of kids.flat()) { if (k !== null && k !== undefined && k !== false && k !== '') node.kids.push(k); }
  return node;
}
function summaryOf(n) {
  if (!n || typeof n === 'string') return null;
  if (n.tag === 'summary') return n.text;
  for (const k of n.kids) { const s = summaryOf(k); if (s !== null) return s; }
  return null;
}
function leftOutItemsNow(list) { return list.map((x) => x.name); }
"""
    source = (stub + js_function(js, "itemList") + js_function(js, "noteNode")
              + "\nout = input.map((note) => summaryOf(noteNode(note)));\n")
    seven = ["가%d.png: 까닭" % k for k in range(7)]
    notes = [{"kind": "알림", "source": "export", "title": "내보내지 않은 사진 7장", "message": "", "advice": "",
              "items": seven, "unit": "장"},
             {"kind": "알림", "source": "export", "title": "내보내지 않은 사진 7장", "message": "", "advice": "",
              "items": [], "unit": "장", "leftOut": [{"name": n} for n in seven]},
             {"kind": "알림", "source": "open", "title": "열지 않은 파일 7개", "message": "", "advice": "",
              "items": seven}]
    assert run_node(tmp_path, source, notes) == ["나머지 2장", "나머지 2장", "나머지 2개"]


# ---------------------------------------------------------------------------
# P8-26: '마지막 내보내기'의 [결과 폴더 열기]
# ---------------------------------------------------------------------------

def test_P8_26_마지막_내보내기의_단추는_결과_폴더_열기(page):
    ids = by_id(page)
    assert ids["reveal-button"]["text"].strip() == "결과 폴더 열기"
    assert _inside(ids["reveal-button"], "section", ident="export-section")
    # 사진 폴더를 고르는 단추는 그대로 [폴더 열기]입니다
    assert ids["open-folder-button"]["text"].strip() == "폴더 열기"
    assert ids["empty-open-folder-button"]["text"].strip() == "폴더 열기"
    named = [e["attrs"].get("id") for e in page.elements if e["tag"] == "button" and e["text"].strip() == "폴더 열기"]
    assert sorted(named) == ["empty-open-folder-button", "open-folder-button"], named


# ---------------------------------------------------------------------------
# P8-27: 키 이름 뒤 조사는 붙여 씀
# ---------------------------------------------------------------------------

def test_P8_27_키_이름_뒤_조사를_붙여_쓴다(page, js):
    strings, _, _ = js_tokens(js)
    shown = screen_strings(page, {"strings": strings})
    shown += [s for s in js_tokens(read(STATIC, "viewer.js"))[0] if re.search(r"[가-힣]", s)]
    spaced = [s for s in shown if KEY_SPACE_PARTICLE.search(s)]
    assert spaced == [], spaced
    joined = " ".join(strings)
    for text in ("Enter를 누르면 닫힙니다.", "Esc를 누르면 그리던 영역을 버립니다.", "Enter로 닫아 주십시오.",
                 "Enter를 누르면 이 값으로 다시 분석합니다."):
        assert text in joined, text


def test_P8_27_찾는_틀이_띄어_쓴_조사를_잡는다():
    for bad in ("Enter 를 누르면", "Esc 를 누르면", "Enter 로 닫아", "Delete 로 뺍니다", "Ctrl+S 로 내보냅니다"):
        assert KEY_SPACE_PARTICLE.search(bad), bad
    for good in ("Enter를 누르면", "Esc를", "Enter로", "Esc 키를 누르면", "경로를 붙여 넣고 Enter", "Tab 순서"):
        assert not KEY_SPACE_PARTICLE.search(good), good


# ---------------------------------------------------------------------------
# P8-15: 모두 분석 확인 상자가 열린 동안 채운 단추는 [분석 시작]
# ---------------------------------------------------------------------------

_PRIMARY_STUB = """
let state = null;
let flags = null;
function analysisRunning() { return flags.running; }
function noOpenablePhoto() { return flags.noOpenable; }
function settingsWaiting() { return flags.waiting; }
function frozenBy() { return flags.frozen; }
"""


def test_P8_15_확인_상자가_열린_동안_채운_단추는_분석_시작(js, tmp_path):
    _need_node()
    source = (_PRIMARY_STUB + js_function(js, "batchPlanEmpty") + js_function(js, "primaryAction") + """
out = input.map((c) => {
  flags = Object.assign({running: false, noOpenable: false, waiting: false, frozen: ''}, c.flags || {});
  state = Object.assign({images: [{id: 'a', status: 'analyzed'}, {id: 'b', status: 'new'}], loadingId: null,
                         currentId: 'a', info: {loaded: true, status: 'analyzed'}, result: {rows: []}, batchPlan: null},
                        c.state || {});
  return primaryAction();
});
""")
    plan = lambda targets, cannot: {"plan": {"targets": targets, "cannot": cannot}}  # noqa: E731
    cases = [
        {},                                                                  # 분석함, 상자 없음 → [내보내기]
        {"state": {"batchPlan": plan([{"id": "b"}], [])}},                    # 상자: 분석할 사진 있음 → [분석 시작]
        {"state": {"batchPlan": plan([], [{"id": "c"}])}},                    # 분석할 수 없는 사진만 → [분석 시작]
        {"state": {"batchPlan": plan([], [])}},                               # [닫기]만 있는 상자 → 전 규칙([내보내기])
        {"state": {"batchPlan": plan([{"id": "b"}], []),                      # 분석 전 사진에서 연 상자도 [분석 시작]
                   "info": {"loaded": True, "status": "ready"}, "result": None}},
        {"state": {"batchPlan": plan([], []), "info": {"loaded": True, "status": "ready"}, "result": None}},
        {"state": {"images": [], "batchPlan": plan([{"id": "b"}], [])}},      # 사진이 없으면 가운데 [파일 열기]
    ]
    assert run_node(tmp_path, source, cases) == [
        "export-button", "batch-begin", "batch-begin", "export-button", "batch-begin", "analyze-button",
        "empty-open-files-button"]


def test_P8_15_채운_단추는_언제나_하나(js, tmp_path):
    """applyPrimary 는 후보(HTML 의 네 단추 + [분석 시작]) 가운데 primaryAction 이 고른 하나에만 is-primary 를 붙입니다.
    [분석 시작]이 아직 없으면(상자를 그리기 전) 아무것도 채우지 않고, renderBatch 가 그 단추를 만든 뒤 다시 부릅니다."""
    _need_node()
    source = """
const nodes = {};
function makeNode(name) {
  const cls = new Set();
  return {name: name, classList: {toggle: (c, on) => { if (on) cls.add(c); else cls.delete(c); }, has: (c) => cls.has(c)}};
}
for (const id of ['empty-open-files-button', 'open-files-button', 'analyze-button', 'export-button']) {
  nodes[id] = makeNode(id);
}
function $(id) { return nodes[id]; }
let batchBeginButton = null;
let chosen = null;
function primaryAction() { return chosen; }
""" + js_function(js, "applyPrimary") + """
const filled = () => Object.values(nodes).concat(batchBeginButton ? [batchBeginButton] : [])
  .filter((n) => n.classList.has('is-primary')).map((n) => n.name);
out = [];
for (const step of input) {
  if (step.begin === 'make') { batchBeginButton = makeNode('batch-begin'); }
  if (step.begin === 'drop') { batchBeginButton = null; }
  chosen = step.primary;
  applyPrimary();
  out.push(filled());
}
"""
    steps = [{"primary": "export-button"},
             {"primary": "batch-begin"},                    # 상자를 열었지만 아직 그리기 전
             {"primary": "batch-begin", "begin": "make"},   # renderBatch 가 [분석 시작]을 만든 뒤
             {"primary": "export-button", "begin": "drop"},  # 상자를 닫음
             {"primary": "analyze-button"}]
    assert run_node(tmp_path, source, steps) == [["export-button"], [], ["batch-begin"], ["export-button"],
                                                  ["analyze-button"]]


def test_P8_15_renderBatch_가_분석_시작을_쥐고_채운_단추를_다시_정한다(js):
    body = js_function(js, "renderBatch")
    cleared = body.index("batchBeginButton = null;")
    made = body.index("batchBeginButton = button(TEXT.batchStartButton, 'begin', model.plan.busy, startBatch);")
    assert body.index("clear(box);") < cleared < made
    assert body.index("applyPrimary();", made) > made
    # [닫기]만 있는 상자에서는 [분석 시작]을 만들지 않습니다
    assert "row.append(button(TEXT.batchCloseButton, 'close', false, closeBatchPlan));" in body
    assert js.count("is-primary") == 1


def test_P8_15_계획서_주_버튼_표가_분석_시작이다():
    plan = read(DOCS, "PHASE4_PLAN.md")
    rows = [line for line in plan.splitlines() if line.startswith("| [모두 분석] 확인 상자가 열림 |")]
    assert len(rows) == 1 and rows[0].split("|")[2].strip() == "확인 상자의 [분석 시작]", rows


# ---------------------------------------------------------------------------
# P8-14 와 결정 기록
# ---------------------------------------------------------------------------

def test_P8_14_DESIGN_3장에_두_줄_머리글_예외가_있다():
    design = read(DOCS, "DESIGN.md")
    part = design[design.index("## 3. 글자"):design.index("## 4. ")]
    assert "표 머리글은 한 줄로 둔다." in part
    assert "색 범주·부분 영역 열이 있는 표는 머리글을 이름 / 단위 두 줄로 쓴다" in part


def test_사용자_확인_답이_PHASE8_LIST_끝에_있다():
    text = read(DOCS, "PHASE8_LIST.md")
    head = "## 사용자 확인 답(2026-12-21)"
    assert text.count(head) == 1
    part = text[text.index(head):]
    assert "\n## " not in part[len(head):], "이 절이 문서의 끝입니다"
    assert "전부 추천안대로 해" in part
    for pid in ("P8-13", "P8-14", "P8-24", "P8-25", "P8-26", "P8-27", "P8-28", "P8-29", "P8-15"):
        assert pid in part, pid
