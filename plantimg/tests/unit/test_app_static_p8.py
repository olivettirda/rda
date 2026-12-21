"""화면 다듬기(Phase 8) 고침의 정적 검사: app.css·app.js·viewer.js·index.html 을 파이썬으로 봅니다.

docs/PHASE8_LIST.md 의 '고침' 항목 가운데 화면을 움직이지 않고 잴 수 있는 것(그리는 순서, CSS 값, 글자 꼴, 간격, 아이콘,
글 나누기)을 봅니다. 화면을 움직여 재는 것은 tests/integration/test_app_phase8_e2e.py 가 봅니다.
node 가 있으면 app.js·viewer.js 의 작은 함수를 떼어 내 돌려 봅니다. node 가 없으면 그 시험만 건너뛰고,
PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다(test_app_sg_ui.py 의 도움 함수를 그대로 씁니다).
기대값의 출처: docs/DESIGN.md(3장 글자 표, 4장 간격·호버, 6장 비활성·초점·아이콘, 2.4 그리는 순서)와 PHASE8_LIST 의 고침 칸.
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
SPACING = {0, 4, 8, 12, 16, 24, 32, 48}          # DESIGN 4장 간격 목록(px)


def read(name):
    with open(os.path.join(STATIC, name), encoding="utf-8") as f:
        return f.read()


@pytest.fixture(scope="module")
def css():
    return rules_of(read("app.css"))


@pytest.fixture(scope="module")
def js():
    return read("app.js")


@pytest.fixture(scope="module")
def viewer():
    return read("viewer.js")


@pytest.fixture(scope="module")
def html():
    return read("index.html")


def rules_of(text):
    """주석을 뺀 CSS → {선택자(쉼표 뒤 빈칸 하나로 고름): {속성: 값}}. @media 안의 규칙은 '@media … | 선택자' 로 둡니다."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    out = {}

    def walk(body, media):
        pos = 0
        while True:
            start = body.find("{", pos)
            if start < 0:
                return
            depth = 0
            for end in range(start, len(body)):
                if body[end] == "{":
                    depth += 1
                elif body[end] == "}":
                    depth -= 1
                    if depth == 0:
                        break
            prelude = " ".join(body[pos:start].split())
            inner = body[start + 1:end]
            if prelude.startswith("@media"):
                walk(inner, prelude)
            else:
                selector = ", ".join(part.strip() for part in prelude.split(","))
                key = (media + " | " + selector) if media else selector
                decl = out.setdefault(key, {})
                for line in inner.split(";"):
                    if ":" in line:
                        prop, value = line.split(":", 1)
                        decl[prop.strip()] = " ".join(value.split())
            pos = end + 1

    walk(text, "")
    return out


def rule(css, selector):
    assert selector in css, "app.css 에 '%s' 규칙이 없습니다." % selector
    return css[selector]


def viewer_function(text, name):
    """viewer.js 에서 '    function <name>(' 로 시작하는 함수 하나(네 칸 들여 쓴 닫는 괄호까지)."""
    start = text.index("\n    function %s(" % name) + 1
    end = text.index("\n    }\n", start) + len("\n    }\n")
    return text[start:end]


# ---------------------------------------------------------------------------
# P8-01·P8-21: 번호 알약은 표본 점 위, 흐림(dimmed)은 알약 앞까지만
# ---------------------------------------------------------------------------

def test_P8_01_P8_21_번호_알약은_표본_점과_흐림_뒤에_그린다(viewer):
    body = viewer_function(viewer, "drawOverlay")
    at = {name: body.index(mark) for name, mark in (
        ("regions", "drawRegions(ctx"), ("samples", "drawSamplePoints(ctx"), ("dim", "'destination-in'"),
        ("labels", "drawLabel(ctx"), ("points", "drawPoints(ctx"), ("draft", "drawRegionDraft(ctx"))}
    assert at["regions"] < at["samples"] < at["dim"] < at["labels"] < at["points"] < at["draft"], at
    assert "show.dimmed" in body[at["samples"]:at["labels"]]
    # 캔버스 전체를 CSS 투명도로 흐리던 길은 없습니다(그러면 알약도 흐려짐)
    assert ".style.opacity" not in viewer
    assert re.search(r"var DIM_ALPHA = 0\.35;", viewer)


def test_P8_01_알약이_점을_거의_다_가리면_비킨다(viewer, tmp_path):
    _need_node()
    source = viewer_function(viewer, "ringUnder") + """
out = input.cases.map((c) => { const g = ringUnder(input.rings, c[0], c[1], c[2], c[3]); return g ? g.x : null; });
"""
    rings = [{"x": 100, "y": 100, "r": 6}]
    cases = [[90, 92, 24, 16],      # 점을 다 덮음
             [103, 103, 24, 16],    # 귀퉁이(3 × 3 px)만 덮음
             [200, 200, 24, 16]]    # 떨어져 있음
    assert run_node(tmp_path, source, {"rings": rings, "cases": cases}) == [100, None, None]
    label = viewer_function(viewer, "drawLabel")
    assert "ringUnder(rings" in label and "ring.y - ring.r" in label


# ---------------------------------------------------------------------------
# P8-02: 잠긴 조작은 글자만 --text-tertiary, 마우스는 화살표
# ---------------------------------------------------------------------------

def test_P8_02_잠긴_구획_버튼_입력칸_토글은_흐린_글자(css):
    d = rule(css, ".seg:disabled, .text-input:disabled")
    assert d == {"color": "var(--text-tertiary)", "cursor": "default"}
    assert rule(css, ".toggle:disabled") == {"cursor": "default"}
    d = rule(css, ".toggle-row:has(.toggle:disabled) .toggle-name, .toggle-row:has(.toggle:disabled) .toggle-state")
    assert d == {"color": "var(--text-tertiary)"}
    for sel, decl in css.items():          # 바탕은 그대로(DESIGN 6장): 잠김 규칙은 바탕을 바꾸지 않습니다
        if sel == '.seg[aria-checked="true"]:disabled':
            continue                       # 고른 칸 하나만 예외(검증 재수정 VD-02, 아래 시험)
        if ":disabled" in sel and ("seg" in sel or "toggle" in sel or "text-input" in sel):
            assert "background" not in decl and "opacity" not in decl, sel


def _luminance(hex_value):
    c = [int(hex_value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _contrast(a, b):
    la, lb = _luminance(a), _luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _tokens():
    """tokens.css 의 밝은 화면·어두운 화면 토큰 값(#RRGGBB)."""
    text = read("tokens.css")
    dark_at = text.index("@media (prefers-color-scheme: dark)")
    light = dict(re.findall(r"(--[a-z-]+):\s*(#[0-9A-Fa-f]{6})", text[:dark_at]))
    dark = dict(light)
    dark.update(re.findall(r"(--[a-z-]+):\s*(#[0-9A-Fa-f]{6})", text[dark_at:text.index("}", text.index("}", dark_at) + 1)]))
    return light, dark


def test_VD_02_잠긴_구획_버튼의_고른_칸은_어두운_화면에서도_읽힌다(css):
    # 검증 재수정 VD-02: 고른 칸 바탕 --bg-raised(어두움 #636366) 위 --text-tertiary 가 1.84:1 이었습니다.
    # 잠긴 고른 칸은 --bg 위에 두어 글자는 그대로 --text-tertiary(6장 비활성)이고 대비는 밝음·어두움 모두 3:1 이상입니다.
    d = rule(css, '.seg[aria-checked="true"]:disabled')
    assert d == {"background": "var(--bg)"}
    light, dark = _tokens()
    # 밝은 화면에서는 --bg 와 --bg-raised 가 같아 겉모습이 바뀌지 않습니다
    assert light["--bg"].upper() == light["--bg-raised"].upper()
    for scheme in (light, dark):
        assert _contrast(scheme["--text-tertiary"], scheme["--bg"]) >= 3.0, scheme
        # 고른 칸이 묶음 바탕(--bg-tertiary)과 구별됩니다
        assert scheme["--bg"].upper() != scheme["--bg-tertiary"].upper()
    assert round(_contrast(dark["--text-tertiary"], dark["--bg-raised"]), 2) == 1.84     # 고치기 전의 값


# ---------------------------------------------------------------------------
# P8-05: 굴리는 칸 끝의 초점 링
# ---------------------------------------------------------------------------

def test_P8_05_칸_끝에_붙는_단추는_링을_안쪽에_그리고_굴리는_칸은_링_자리를_둔다(css):
    assert rule(css, ".file-remove:focus-visible") == {"outline-offset": "-2px"}
    assert rule(css, ".sidebar, .inspector, .file-list, .recipe-list") == {"scroll-padding-block": "8px"}
    assert rule(css, ".table-scroll")["scroll-padding-inline"] == "8px"
    box = rule(css, ".batch-fail-box")
    assert box["padding"] == "4px" and box["margin"] == "-4px" and box["scroll-padding-block"] == "8px"
    # 안쪽 높이는 전과 같은 96~320 px(둘레 4 px × 2 를 더함)
    assert box["min-height"] == "104px" and box["max-height"] == "328px"


def test_VD_01_표_머리글_링은_글자를_덮지_않게_바깥에_그린다(css):
    # 검증 재수정 VD-01: 머리글 단추는 안쪽 여백이 없어(padding 0) 안쪽(-2 px) 링이 첫 글자를 덮었습니다.
    # 머리글 단추의 링은 기본(2 px 띄움)이고, 링이 틀 위 끝에서 잘리던 좁은 꼴 머리글 칸은 위에 4 px 를 둡니다.
    assert rule(css, ":focus-visible") == {"outline": "2px solid var(--accent)", "outline-offset": "2px"}
    for sel, decl in css.items():
        if "th-button" in sel and "focus" in sel:
            assert "outline-offset" not in decl or not decl["outline-offset"].startswith("-"), sel
    assert rule(css, ".th-button")["padding"] == "0"
    compact = rule(css, ".object-table.is-compact th")
    assert compact["padding-top"] == "4px"
    assert rule(css, ".object-table th")["height"] == "32px" and rule(css, ".object-table th")["padding"] == "0 8px"


def test_P8_03_머리글에_초점이_가면_표를_가로로_굴린다(js):
    assert "on('object-table-head', 'focusin', onHeaderFocus)" in js
    body = js_function(js, "onHeaderFocus")
    assert "scrollLeft" in body and "HEADER_FOCUS_PAD" in body


# ---------------------------------------------------------------------------
# P8-07: 실패 목록 칸의 최소 높이는 첫 항목만큼
# ---------------------------------------------------------------------------

def test_P8_07_실패_목록_칸은_첫_항목_높이를_최소_높이로_쓴다(css, js):
    assert rule(css, ".batch-fail-box[data-min-height]") == {"min-height": "attr(data-min-height px, 104px)"}
    body = js_function(js, "fitFailBox")
    assert "dataset.minHeight" in body and "FAIL_BOX_MAX" in body and ".batch-fail-item" in body
    assert re.search(r"const FAIL_BOX_MIN = 104;", js) and re.search(r"const FAIL_BOX_MAX = 328;", js)
    assert "fitFailBox(failBox)" in js_function(js, "renderBatch")


# ---------------------------------------------------------------------------
# P8-08·P8-22·P8-06·P8-23: 목록·초점
# ---------------------------------------------------------------------------

def test_P8_08_지금_사진_줄을_보이게_굴린다(js):
    body = js_function(js, "keepCurrentFileInView")
    assert "scrollTop" in body and "FILE_VIEW_PAD" in body
    # 검증 재수정 VD-03: 읽지 못한 사진을 고른 줄(is-failed-pick)도 같은 방법으로 보입니다
    assert "state.currentId || failedPickId()" in body
    listing = js_function(js, "renderFileList")
    assert "failedPick !== fileShownFor" in listing
    # 재확인 NF-01: 모두 분석 칸을 그릴 때는 사진 목록 칸의 자리·높이가 바뀐 때만 굴립니다(진행 갱신마다 굴리지 않음)
    batch = js_function(js, "renderBatch")
    assert "keepCurrentFileInViewIfMoved()" in batch and "keepCurrentFileInView(false)" not in batch
    moved = js_function(js, "keepCurrentFileInViewIfMoved")
    assert "fileListBox(list) !== fileListBoxSeen" in moved
    assert "offsetTop" in js_function(js, "fileListBox") and "scrollTop" not in js_function(js, "fileListBox")
    assert "fileListBoxSeen = fileListBox(listNow)" in body
    assert "keepCurrentFileInView(false)" in js_function(js, "onWindowResize")
    assert "keepCurrentFileInView(true)" in js_function(js, "renderFileList")


def test_P8_22_빈_사진_목록은_Tab_이_건너뛴다(js):
    assert "list.tabIndex = state.images.length ? 0 : -1;" in js_function(js, "renderFileList")


def test_P8_06_구획_버튼은_다시_그린_뒤에도_초점이_그_무리에_남는다(js):
    body = js_function(js, "restoreFocus")
    assert ".segmented" in body and '.seg[aria-checked="true"]' in body
    # 검증 재수정 VF-01: 돌려줄 자리는 그 묶음의 고른 단추 하나입니다(고르지 않은 칸에 있었어도)
    assert "[keeper.node, checked]" not in body
    assert "checked.focus()" in body


def test_P8_23_다시_시도가_끝나면_그_항목의_다시_시도로_초점(js):
    assert "let batchRetryFocus = [];" in js
    assert "batchRetryFocus" in js_function(js, "renderBatch")
    assert "batchRetryFocus = imageIds.length === 1 ? ['retry:' + imageIds[0]]" in js


# ---------------------------------------------------------------------------
# P8-04: 범주 줄의 두 단추는 한 묶음
# ---------------------------------------------------------------------------

def test_P8_04_범주_줄_단추는_한_묶음에_둔다(css, js):
    d = rule(css, ".category-actions")
    assert d["display"] == "flex" and d["flex-wrap"] == "nowrap" and d["flex"] == "1 1 100%"
    assert d["gap"] == "8px" and d["margin-left"] == "12px"
    assert ".category-actions > .btn-quiet" in css and ".category-row > .btn-quiet" not in css
    assert "el('div', {class: 'category-actions'}" in js_function(js, "renderSamples")


# ---------------------------------------------------------------------------
# P8-09·P8-10·P8-11·P8-15: 글과 채운 단추
# ---------------------------------------------------------------------------

def test_P8_09_읽지_못한_사진을_고른_때의_글(js, css):
    for key, text in (("photoUnreadable", "이 사진을 읽지 못했습니다."),
                      ("photoUnreadableNext", "목록에서 다른 사진을 골라 주십시오."),
                      ("batchNeedReadable", "읽을 수 있는 사진을 고르면 모두 분석할 수 있습니다.")):
        assert "%s: '%s'," % (key, text) in js
    assert "TEXT.photoUnreadable + ' ' + TEXT.photoUnreadableNext" in js_function(js, "renderView")
    assert "TEXT.batchNeedReadable" in js_function(js, "batchStartLock")
    assert '.file-item[aria-selected="true"], .file-item.is-failed-pick' in css


def test_P8_10_내보낸_뒤_분석한_사진의_할_일(js, tmp_path):
    assert "leftOutNowAnalyzed: '이제 분석했습니다. 다시 내보내면 들어갑니다.'," in js
    _need_node()
    source = ("const TEXT = {leftOutNowAnalyzed: '이제 분석했습니다. 다시 내보내면 들어갑니다.'};\n"
              "const imageBrief = (id) => input.images[id] || null;\n" + js_function(js, "leftOutItemsNow")
              + "\nout = leftOutItemsNow(input.list);\n")
    item = {"name": "가.png", "reason": "모두 분석에서 실패한 사진이라 넣지 않았습니다.", "advice": "다시 시도해 주십시오."}
    payload = {"images": {"p1": {"status": "analyzed"}, "p2": {"status": "failed"},
                          "p3": {"status": "analyzed", "batch_error": {"code": "x"}}, "p4": {"status": "analyzed"}},
               "list": [dict(item, id="p1", statusThen="failed"), dict(item, id="p2", statusThen="failed"),
                        dict(item, id="p3", statusThen="failed"), dict(item, id="p4", statusThen="analyzed")]}
    got = run_node(tmp_path, source, payload)
    now = "가.png: 모두 분석에서 실패한 사진이라 넣지 않았습니다. 이제 분석했습니다. 다시 내보내면 들어갑니다."
    then = "가.png: 모두 분석에서 실패한 사진이라 넣지 않았습니다. 다시 시도해 주십시오."
    assert got == [now, then, then, then]


def test_P8_11_알림은_따로_센다(html, js):
    flat = " ".join(html.split())
    assert '<span class="counter-part" id="notice-counter-info" hidden><span class="counter-label">알림</span> ' \
           '<span id="notice-info-count"></span></span>' in flat
    assert 'id="notice-counter-dot-info"' in html
    body = js_function(js, "renderNoticeCounter")
    assert ".notice[data-kind=\"알림\"]" in body and "cautions = others - infos" in body
    assert "' · 알림 ' + infos" in body


def test_P8_15_읽지_못한_사진을_고르고_내보낼_사진이_있으면_내보내기(js):
    body = js_function(js, "primaryAction")
    assert "!state.currentId && !state.loadingId && !running" in body
    assert body.index("return 'export-button'") < body.rindex("return 'analyze-button'")
    assert js.count("is-primary") == 1


def test_P8_15_모두_분석_확인_상자가_열린_동안은_다른_단추를_채우지_않는다(js):
    # 확인 단계의 할 일은 [분석 시작]이므로 그 단추('batch-begin')를 채우고 도구 막대 [분석]·[내보내기]는 채우지 않습니다
    # (사용자 확인 2026-12-21 '전부 추천안대로'. 전에는 확인 상자 동안 null, 곧 채운 단추가 없었음). 분석할 사진이 없어
    # [닫기]만 있는 상자는 [분석 시작]이 없으므로 전 규칙입니다. 상태마다의 값은 test_app_static_p9b.py 가 돌려 봅니다.
    body = js_function(js, "primaryAction")
    assert "if (state.batchPlan && !batchPlanEmpty(state.batchPlan.plan)) {\n      return 'batch-begin';" in body
    assert "return null" not in body
    assert body.index("state.batchPlan") < body.index("return 'export-button'")
    assert "applyPrimary();" in js_function(js, "renderBatch")


# ---------------------------------------------------------------------------
# P8-12: 세 문장 이상인 주의·알림은 첫 문장만, 나머지는 [자세히]
# ---------------------------------------------------------------------------

EL_STUB = """
function el(tag, props, ...kids) {
  const node = {tag: tag, cls: (props && props.class) || '', text: (props && props.text) || '', kids: []};
  for (const k of kids.flat()) { if (k !== null && k !== undefined && k !== false && k !== '') node.kids.push(k); }
  return node;
}
function shown(n) {          // [자세히] 안을 뺀 글
  if (typeof n === 'string') return n;
  if (n.tag === 'details') return '';
  return n.text + n.kids.map(shown).join('');
}
function hidden(n) {
  if (typeof n === 'string') return '';
  if (n.tag === 'details') return n.kids.filter((k) => k.tag !== 'summary').map((k) => k.text).join(' ');
  return n.kids.map(hidden).join('');
}
"""


def test_P8_12_긴_알림은_첫_문장만_보이고_나머지는_자세히(js, tmp_path):
    _need_node()
    source = EL_STUB + js_function(js, "sentencesOf") + js_function(js, "warningNode") + """
out = input.map((w) => { const n = warningNode(w); return [shown(n), hidden(n)]; });
"""
    long_msg = ("'배경'과 '줄기' 사이의 중간색이 '염색 조직'으로 분류됩니다. 테두리가 흐리면 '염색 조직' 면적이 실제보다 "
                "커질 수 있습니다. 이 사진에서는 '배경'과 '줄기' 사이의 테두리에 얇게 낀 '염색 조직' 픽셀이 없습니다.")
    advice = "표본을 더 찍어 보십시오. 0.5 px 안쪽은 QA 그림에서 확인해 주십시오."
    short = {"kind": "알림", "message": "사진 1장을 목록에서 뺐습니다.", "advice": "다시 열면 돌아옵니다."}
    got = run_node(tmp_path, source, [{"kind": "알림", "code": "edge_midtone_category", "message": long_msg,
                                       "advice": advice, "banner": ""}, short])
    first, rest = got[0]
    assert first == "알림 '배경'과 '줄기' 사이의 중간색이 '염색 조직'으로 분류됩니다.", first
    assert "테두리가 흐리면" in rest and "픽셀이 없습니다." in rest and advice in rest
    # 두 문장 이하는 전과 같습니다(다 보임)
    assert got[1] == ["알림 사진 1장을 목록에서 뺐습니다.다시 열면 돌아옵니다.", ""]


# ---------------------------------------------------------------------------
# P8-16: 가운뎃점은 다음 낱말에 붙음
# ---------------------------------------------------------------------------

def test_P8_16_가운뎃점은_다음_낱말과_한_덩어리(js, css, tmp_path):
    assert rule(css, ".keep-dot") == {"white-space": "nowrap"}
    _need_node()
    source = (EL_STUB + "const KEEP_DOT_MAX = 12;\n"
              + "function append(n, ...xs) { for (const x of xs) if (x !== '') n.kids.push(x); }\n"
              + js_function(js, "batchLineNode").replace("node.append(", "append(node, ")
              + "\nout = input.map((t) => { const n = batchLineNode({cls: 'batch-line', text: t}); "
                "return [shown(n), n.kids.filter((k) => k.cls === 'keep-dot').map((k) => k.text)]; });\n")
    got = run_node(tmp_path, source, ["13장 중 12장 분석함 · 실패 1장 · 마쳤습니다", "모두 분석하는 중"])
    assert got[0] == ["13장 중 12장 분석함 · 실패 1장 · 마쳤습니다", ["· 실패", "· 마쳤습니다"]]
    assert got[1] == ["모두 분석하는 중", []]


# ---------------------------------------------------------------------------
# P8-17·P8-18·P8-19·P8-20: 글자 꼴, 간격, 펼침 아이콘, 호버
# ---------------------------------------------------------------------------

SMALL_HEAD = {"font-size": "12px", "line-height": "16px", "font-weight": "500", "letter-spacing": "0.06em"}
CAPTION = {"font-size": "13px", "line-height": "20px", "font-weight": "400"}


@pytest.mark.parametrize("selector, want", [
    (".batch-head", SMALL_HEAD), (".batch-fail-head", SMALL_HEAD),
    (".category-count", CAPTION), (".point-text", CAPTION), (".category-legend", CAPTION),
    (".batch-fail-name", CAPTION),
])
def test_P8_17_글자_꼴은_3장_표의_꼴(css, selector, want):
    d = rule(css, selector)
    for prop, value in want.items():
        assert d.get(prop) == value, (selector, prop, d)


def test_P8_17_레시피_묶음_이름은_작은_머리글(css):
    d = rule(css, ".recipe-group-name")
    assert d.get("font-weight") == "500" and d.get("letter-spacing") == "0.06em", d


def test_P8_18_간격은_4의_배수_목록(css):
    path = rule(css, ".path-input")
    assert path["padding"] == "4px 8px" and path["min-height"] == "32px"
    assert rule(css, ".sample-points")["padding"] == "0 0 0 16px"
    for value in (path["padding"], rule(css, ".sample-points")["padding"]):
        assert {int(v[:-2]) if v.endswith("px") else int(v) for v in value.split()} <= SPACING


def test_P8_19_펼침_글은_프로젝트_꺾쇠_아이콘(css):
    assert rule(css, "details > summary") == {"list-style": "none"}
    assert rule(css, "details > summary::-webkit-details-marker") == {"display": "none"}
    d = rule(css, "details > summary::before")
    assert d["background-color"] == "currentColor" and d["width"] == "16px" and d["height"] == "16px"
    assert 'url("/static/icons/chevron.svg")' in d["mask"]
    assert rule(css, "details[open] > summary::before") == {"transform": "rotate(90deg)"}
    with open(os.path.join(STATIC, "icons", "chevron.svg"), encoding="utf-8") as f:
        svg = f.read()
    assert 'stroke="currentColor"' in svg and 'stroke-width="1.5"' in svg and 'fill="none"' in svg
    assert "#" not in svg          # 색 값을 적지 않습니다(글자색을 따름)


def test_P8_20_실패_이름_호버는_색만_바꾼다(css):
    assert rule(css, ".batch-fail-name:hover") == {"color": "var(--text-secondary)"}
    for sel, decl in css.items():
        if sel.startswith(".batch-fail-name"):
            assert "text-decoration-line" not in decl and "text-decoration" not in decl, sel
