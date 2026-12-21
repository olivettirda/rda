"""화면 틀(plantimg/app/static 의 index.html, app.css, app.js, icons/*.svg)을 파이썬만으로 보는 정적 검사입니다.

브라우저를 띄우지 않습니다. 화면을 실제로 눌러 보는 흐름 확인은 따로 합니다(docs/PHASE4_PLAN.md 13장).
기대값은 이 파일에 따로 적고, 어디서 온 값인지 주석에 장 번호로 밝힙니다.
    DESIGN  = docs/DESIGN.md
    계획    = docs/PHASE4_PLAN.md
고정 문구(계획 2.2)는 계획 문서에도 같은 글이 있는지 함께 봅니다(문서와 시험이 따로 놀지 않게).

색 값(#RRGGBB, rgb( 등)과 그라데이션·글자 그림자는 tests/unit/test_design_rules.py 가, 토큰 값·바깥 주소·글꼴 파일은
tests/unit/test_app_static.py 가 이미 봅니다. 이 파일은 그 두 파일이 보지 않는 화면 틀의 약속을 봅니다.
"""

import os
import re
import shutil
import subprocess
from html.parser import HTMLParser

import pytest

from plantimg.app import server

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATIC_DIR = os.path.join(ROOT, "plantimg", "app", "static")
ICONS_DIR = os.path.join(STATIC_DIR, "icons")
FONTS_DIR = os.path.join(ROOT, "plantimg", "fonts")
INDEX_HTML = os.path.join(STATIC_DIR, "index.html")
APP_CSS = os.path.join(STATIC_DIR, "app.css")
APP_JS = os.path.join(STATIC_DIR, "app.js")
TOKENS_CSS = os.path.join(STATIC_DIR, "tokens.css")
PLAN_MD = os.path.join(ROOT, "docs", "PHASE4_PLAN.md")

HANGUL = re.compile(r"[가-힣]")


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------------------
# 도움 함수: HTML
# ---------------------------------------------------------------------------

VOID_TAGS = {"meta", "link", "input", "br", "hr", "img", "area", "base", "col", "embed", "source", "track", "wbr"}


class _Collector(HTMLParser):
    """index.html 을 요소 목록으로 읽습니다: [{'tag', 'attrs', 'text', 'path', 'line'}]. text 는 그 요소 바로 안의 글입니다."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.elements = []
        self.stack = []
        self.comments = []
        self.problems = []

    def handle_starttag(self, tag, attrs):
        names = [k for k, _ in attrs]
        if len(names) != len(set(names)):
            self.problems.append("속성이 겹칩니다: <%s> %r" % (tag, names))
        el = {"tag": tag, "attrs": dict(attrs), "text": "", "path": [e["tag"] for e in self.stack],
              "line": self.getpos()[0], "parents": list(self.stack)}
        self.elements.append(el)
        if tag not in VOID_TAGS:
            self.stack.append(el)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        if not self.stack or self.stack[-1]["tag"] != tag:
            self.problems.append("닫는 태그가 맞지 않습니다: </%s> (%d줄)" % (tag, self.getpos()[0]))
            return
        self.stack.pop()

    def handle_data(self, data):
        if self.stack:
            self.stack[-1]["text"] += data

    def handle_comment(self, data):
        self.comments.append(data)


@pytest.fixture(scope="module")
def html_text():
    return read_text(INDEX_HTML)


@pytest.fixture(scope="module")
def page(html_text):
    c = _Collector()
    c.feed(html_text)
    c.close()
    assert c.problems == [], c.problems
    assert c.stack == [], "닫히지 않은 요소: %r" % [e["tag"] for e in c.stack]
    return c


def by_id(page):
    return {e["attrs"]["id"]: e for e in page.elements if "id" in e["attrs"]}


def has_class(el, name):
    return name in (el["attrs"].get("class") or "").split()


# ---------------------------------------------------------------------------
# 도움 함수: CSS
# ---------------------------------------------------------------------------

def strip_css_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def css_rules(css, media=""):
    """주석을 뺀 CSS → [(media 앞머리, 선택자, {속성: 값})]. @media 안은 한 단계만 풉니다. @font-face 도 규칙으로 돌려줍니다."""
    out, pos = [], 0
    while True:
        start = css.find("{", pos)
        if start < 0:
            assert css[pos:].strip() == "", "닫히지 않은 글: %r" % css[pos:][:60]
            return out
        depth, end = 0, start
        for end in range(start, len(css)):
            if css[end] == "{":
                depth += 1
            elif css[end] == "}":
                depth -= 1
                if depth == 0:
                    break
        else:
            raise AssertionError("중괄호 짝이 맞지 않습니다: %r" % css[start:][:60])
        prelude = " ".join(css[pos:start].split())
        body = css[start + 1:end]
        if prelude.startswith("@media"):
            out += css_rules(body, media=prelude)
        else:
            decls = {}
            for name, value in re.findall(r"([A-Za-z-]+)\s*:\s*([^;{}]+);", body):
                decls[name.strip().lower()] = " ".join(value.split())
            assert re.sub(r"[A-Za-z-]+\s*:\s*[^;{}]+;", "", body).strip() == "", \
                "세미콜론으로 끝나지 않은 선언이 있습니다: %s { %s }" % (prelude, body.strip()[:80])
            out.append((media, prelude, decls))
        pos = end + 1


@pytest.fixture(scope="module")
def css_text():
    return strip_css_comments(read_text(APP_CSS))


@pytest.fixture(scope="module")
def rules(css_text):
    return css_rules(css_text)


def token_names():
    return set(re.findall(r"(--[A-Za-z0-9-]+)\s*:", strip_css_comments(read_text(TOKENS_CSS))))


# ---------------------------------------------------------------------------
# 도움 함수: JS(문자열과 주석을 가려 읽습니다)
# ---------------------------------------------------------------------------

_REGEX_BEFORE = set("(,=:[!&|?{};+-*%<>~^")


def js_tokens(src):
    """JS 글을 훑어 (문자열 리터럴 목록, 주석 목록, 문자열·주석·정규식을 뺀 코드)를 돌려줍니다.

    템플릿 문자열의 ${…} 는 문자열의 일부로 둡니다(이 파일은 그 안에 화면 문구가 있는지만 봅니다).
    정규식 리터럴은 앞 글자로 알아봅니다(연산자·여는 괄호 뒤의 '/').
    """
    strings, comments, code = [], [], []
    i, n = 0, len(src)
    last = ""                     # 빈칸을 뺀 바로 앞 코드 글자
    while i < n:
        ch = src[i]
        two = src[i:i + 2]
        if two == "//":
            j = src.find("\n", i)
            j = n if j < 0 else j
            comments.append(src[i + 2:j])
            i = j
        elif two == "/*":
            j = src.find("*/", i + 2)
            assert j >= 0, "닫히지 않은 주석"
            comments.append(src[i + 2:j])
            i = j + 2
        elif ch in "'\"`":
            j = i + 1
            buf = []
            while j < n and src[j] != ch:
                if src[j] == "\\":
                    buf.append(src[j:j + 2])
                    j += 2
                else:
                    buf.append(src[j])
                    j += 1
            assert j < n, "닫히지 않은 문자열(%d번째 글자)" % i
            strings.append("".join(buf))
            code.append('""')
            last = '"'
            i = j + 1
        elif ch == "/" and (last == "" or last in _REGEX_BEFORE or _ends_with_keyword(code)):
            j = i + 1
            in_class = False
            while j < n and (src[j] != "/" or in_class):
                if src[j] == "\\":
                    j += 1
                elif src[j] == "[":
                    in_class = True
                elif src[j] == "]":
                    in_class = False
                assert src[j] != "\n", "정규식으로 읽다가 줄이 끝났습니다(%d번째 글자)" % i
                j += 1
            code.append("/re/")
            last = "/"
            i = j + 1
        else:
            code.append(ch)
            if not ch.isspace():
                last = ch
            i += 1
    return strings, comments, "".join(code)


def _ends_with_keyword(code):
    tail = "".join(code[-12:]).rstrip()
    return bool(re.search(r"(?:^|[^A-Za-z0-9_$])(?:return|typeof|case|in|of)$", tail))


@pytest.fixture(scope="module")
def js_text():
    return read_text(APP_JS)


@pytest.fixture(scope="module")
def js(js_text):
    strings, comments, code = js_tokens(js_text)
    return {"strings": strings, "comments": comments, "code": code}


def test_js_reader_separates_strings_comments_and_regex():
    strings, comments, code = js_tokens("const a = 'x // y'; // 주석 'q'\nconst r = /[\\\\/]'/; /* 덩이 */ f(`t ${a}`);")
    assert strings == ["x // y", "t ${a}"]
    assert comments == [" 주석 'q'", " 덩이 "]
    assert "주석" not in code and "/re/" in code


# ---------------------------------------------------------------------------
# 1) index.html 의 뼈대(계획 5장 '첫 화면', 10장, 12장)
# ---------------------------------------------------------------------------

def test_files_exist():
    for path in (INDEX_HTML, APP_CSS, APP_JS):
        assert os.path.isfile(path), path
    assert os.path.isdir(ICONS_DIR)


def test_token_meta_is_verbatim_once(html_text, page):
    # 서버(server.py)가 이 글자를 실행 토큰으로 바꿉니다. 글자 그대로 한 번, <head> 안에 있어야 합니다(계획 12장).
    literal = '<meta name="plantimg-token" content="__PLANTIMG_TOKEN__">'
    assert server.TOKEN_META == literal
    assert html_text.count(literal) == 1
    assert html_text.count(server.TOKEN_PLACEHOLDER) == 1, "토큰 자리 글자는 한 번만 있어야 합니다(다른 곳에 새지 않게)."
    metas = [e for e in page.elements if e["tag"] == "meta" and e["attrs"].get("name") == "plantimg-token"]
    assert len(metas) == 1 and metas[0]["path"] == ["html", "head"]


def test_document_language_title_and_charset(html_text, page):
    assert html_text.lstrip().lower().startswith("<!doctype html>")
    html = [e for e in page.elements if e["tag"] == "html"]
    assert len(html) == 1 and html[0]["attrs"].get("lang") == "ko"          # 쓰는 사람은 한국어 사용자(CLAUDE.md)
    titles = [e for e in page.elements if e["tag"] == "title"]
    assert len(titles) == 1 and titles[0]["text"].strip() == "식물 영상 분석기"   # server.APP_NAME 과 같은 이름
    assert titles[0]["text"].strip() == server.APP_NAME
    assert any(e["tag"] == "meta" and (e["attrs"].get("charset") or "").lower() == "utf-8" for e in page.elements)


def test_stylesheets_and_scripts_order(page):
    # tokens.css → app.css, viewer.js → app.js 순서(계획 10장 파일 구조, viewer.js 와 app.js 의 약속).
    links = [e["attrs"].get("href") for e in page.elements
             if e["tag"] == "link" and e["attrs"].get("rel") == "stylesheet"]
    assert links == ["/static/tokens.css", "/static/app.css"]
    scripts = [e for e in page.elements if e["tag"] == "script"]
    assert [s["attrs"].get("src") for s in scripts] == ["/static/viewer.js", "/static/app.js"]
    for s in scripts:
        assert "defer" in s["attrs"], s["attrs"]
        assert s["path"] == ["html", "head"]
        assert s["text"].strip() == "", "인라인 스크립트를 두지 않습니다."
        assert "async" not in s["attrs"], "async 는 순서를 지키지 않습니다."


def test_no_inline_script_style_or_handlers(page):
    # 인라인 스크립트·style 속성·on… 속성 없음(모양은 app.css, 동작은 app.js 한 곳에).
    assert [e for e in page.elements if e["tag"] == "style"] == []
    bad = []
    for e in page.elements:
        for name, value in e["attrs"].items():
            if name == "style" or name.startswith("on"):
                bad.append("%d줄 <%s %s>" % (e["line"], e["tag"], name))
            if isinstance(value, str) and value.strip().lower().startswith("javascript:"):
                bad.append("%d줄 <%s %s=javascript:>" % (e["line"], e["tag"], name))
    assert bad == [], bad


def test_local_addresses_only(page, css_text):
    # 인터넷 없는 PC 에서 돌아가야 합니다(CLAUDE.md '함정', 계획 12장). 주소는 서버의 /static/ 과 /fonts/ 만 씁니다.
    bad = []
    for e in page.elements:
        for name in ("src", "href", "action", "poster", "data", "srcset"):
            value = e["attrs"].get(name)
            if value is not None and not (value.startswith("/static/") or value.startswith("#")):
                bad.append("%d줄 <%s %s=%r>" % (e["line"], e["tag"], name, value))
    for url in re.findall(r"""url\(\s*["']?([^"')]+)["']?\s*\)""", css_text):
        if not (url.startswith("/static/") or url.startswith("/fonts/")):
            bad.append("app.css url(%s)" % url)
    assert "@import" not in css_text
    assert bad == [], bad


def test_no_theme_color_or_colour_attributes(page):
    # 색 값을 담는 줄을 두지 않습니다(계획 10장: <meta name="theme-color"> 금지).
    for e in page.elements:
        assert not (e["tag"] == "meta" and (e["attrs"].get("name") or "").lower() in ("theme-color", "color-scheme"))
        for name in ("color", "bgcolor", "fill", "stroke"):
            assert name not in e["attrs"], (e["line"], e["tag"], name)


# ---------------------------------------------------------------------------
# 2) 브라우저 기본 요소를 쓰지 않음(계획 2.3)
# ---------------------------------------------------------------------------

def test_no_native_select_progress_checkbox_radio_colour(page, js):
    # 고르기 목록은 구획 버튼, 체크 상자는 토글, 진행 요소는 4 px 막대로 직접 만듭니다(계획 2.3, DESIGN 6장).
    banned_tags = {"select", "progress", "meter", "datalist", "option", "optgroup", "dialog", "marquee", "font"}
    found = [(e["line"], e["tag"]) for e in page.elements if e["tag"] in banned_tags]
    assert found == [], found
    banned_types = {"checkbox", "radio", "color", "range", "file", "date", "submit", "reset", "image"}
    inputs = [e for e in page.elements if e["tag"] == "input"]
    assert [(e["line"], e["attrs"].get("type")) for e in inputs if e["attrs"].get("type") in banned_types] == []
    # 화면 코드가 그런 요소를 만들어 넣지도 않습니다.
    tags_made = set()
    for m in re.finditer(r"\bel\(\s*(['\"])([a-z0-9]+)\1", read_text(APP_JS)):
        tags_made.add(m.group(2))
    for m in re.finditer(r"createElement\(\s*(['\"])([a-z0-9]+)\1", read_text(APP_JS)):
        tags_made.add(m.group(2))
    assert tags_made & banned_tags == set(), tags_made & banned_tags
    assert "input" not in tags_made, "입력칸은 index.html 에 둡니다(종류와 autocomplete 를 이 시험이 볼 수 있게)."


def test_text_inputs_turn_off_autocomplete(page):
    # 자동 완성의 노란·파란 바탕을 막습니다(계획 2.3). 경로 입력칸은 여러 줄을 붙여 넣을 수 있는 textarea 입니다(계획 6장).
    ids = by_id(page)
    for name in ("path-input", "empty-path-input"):
        assert name in ids, name
        el = ids[name]
        assert el["tag"] == "textarea", "경로 입력칸은 여러 줄(탐색기의 '경로로 복사')을 받습니다."
        assert el["attrs"].get("autocomplete") == "off"
        assert el["attrs"].get("spellcheck") == "false"
    fields = [e for e in page.elements if e["tag"] in ("input", "textarea")]
    assert fields, "입력칸이 하나도 없습니다."
    for e in fields:
        assert e["attrs"].get("autocomplete") == "off", (e["line"], e["attrs"].get("id"))
        if e["tag"] == "input":
            assert e["attrs"].get("type") == "text", (e["line"], e["attrs"].get("type"))


def test_css_blocks_browser_default_colours(rules, css_text):
    # 계획 2.3: 초점 링은 :focus-visible 에 --accent 2 px(2 px 띄움)만, accent-color 는 토큰, ::selection 은 --accent-tint,
    # color-scheme: light dark.
    plain = [(sel, d) for media, sel, d in rules if media == ""]
    focus = [d for sel, d in plain if sel == ":focus-visible"]
    assert len(focus) == 1, "':focus-visible' 규칙이 하나 있어야 합니다."
    assert focus[0].get("outline") == "2px solid var(--accent)"            # DESIGN 6장 '초점'
    assert focus[0].get("outline-offset") == "2px"
    # 브라우저 기본 링을 끕니다. 다만 끄기만 하고 대신할 링이 없는 규칙은 두지 않습니다.
    assert any(sel == ":focus" and d.get("outline") == "none" for sel, d in plain)
    for sel, d in plain:
        if "outline" in d and d["outline"] not in ("none", "2px solid var(--accent)"):
            raise AssertionError("초점 링은 2 px --accent 하나입니다: %s { outline: %s }" % (sel, d["outline"]))
        if d.get("outline") == "none" and sel != ":focus":
            # 링을 끈 요소는 다른 요소에 링을 대신 그립니다(같은 요소를 가리키는 :has 규칙이 있어야 함).
            target = sel.split(":")[0]
            assert any(target in s and ":has(" in s and dd.get("outline") == "2px solid var(--accent)"
                       for s, dd in plain), "초점 링을 끄기만 했습니다: %s" % sel
    root = {}
    for sel, d in plain:
        if sel == ":root":
            root.update(d)
    assert root.get("color-scheme") == "light dark"
    assert root.get("accent-color") == "var(--accent-fill)"
    selection = [d for sel, d in plain if sel == "::selection"]
    assert len(selection) == 1 and selection[0].get("background") == "var(--accent-tint)"
    assert selection[0].get("color") == "var(--text)"                       # 선택한 글자는 검정 그대로(DESIGN 2.3)


def test_reduced_motion_and_durations(rules):
    # DESIGN 4장: 움직임은 150~200 ms, prefers-reduced-motion 이면 끕니다.
    reduced = [(sel, d) for media, sel, d in rules if "prefers-reduced-motion" in media]
    assert reduced, "@media (prefers-reduced-motion: reduce) 규칙이 없습니다."
    assert any("reduce" in media for media, _, _ in rules if "prefers-reduced-motion" in media)
    merged = {}
    for sel, d in reduced:
        assert "*" in sel, sel
        merged.update(d)
    assert merged.get("transition") == "none !important"
    assert merged.get("animation") == "none !important"
    seen = 0
    for media, sel, d in rules:
        if "prefers-reduced-motion" in media:
            continue
        for prop in ("transition", "transition-duration", "animation", "animation-duration"):
            if prop not in d:
                continue
            times = re.findall(r"(\d*\.?\d+)(ms|s)\b", d[prop])
            assert times, "%s { %s: %s } 에 시간이 없습니다." % (sel, prop, d[prop])
            for value, unit in times:
                ms = float(value) * (1000 if unit == "s" else 1)
                assert 150 <= ms <= 200, "%s { %s: %s }" % (sel, prop, d[prop])
                seen += 1
            assert "all" not in d[prop].split(), "바뀌는 속성을 밝혀 적습니다: %s" % sel
    assert seen > 0
    # 호버는 색만 바꿉니다. 크기·위치를 움직이지 않습니다(DESIGN 4장).
    moving = {"transform", "width", "height", "margin", "padding", "top", "left", "right", "bottom", "font-size",
              "font-weight", "border", "border-width"}
    for media, sel, d in rules:
        if ":hover" in sel:
            assert set(d) & moving == set(), "%s 가 호버에서 크기·위치를 바꿉니다: %r" % (sel, sorted(set(d) & moving))


# ---------------------------------------------------------------------------
# 3) 색은 토큰으로만(DESIGN 2.1, 8장)
# ---------------------------------------------------------------------------

COLOUR_PROPS = ("color", "background", "background-color", "border", "border-top", "border-right", "border-bottom",
                "border-left", "border-color", "outline", "outline-color", "box-shadow", "fill", "stroke",
                "caret-color", "accent-color", "text-decoration", "text-decoration-color", "column-rule")
# CSS 색 이름(기본 16색과 자주 쓰는 것). test_design_rules.py 는 색 이름을 보지 않으므로 여기서 봅니다.
COLOUR_NAMES = {
    "black", "white", "red", "green", "blue", "yellow", "orange", "gray", "grey", "silver", "purple", "pink", "teal",
    "cyan", "aqua", "navy", "maroon", "olive", "lime", "fuchsia", "magenta", "brown", "gold", "tomato", "crimson",
    "coral", "salmon", "khaki", "indigo", "violet", "orchid", "plum", "tan", "beige", "ivory", "azure", "lavender",
    "turquoise", "skyblue", "steelblue", "royalblue", "dodgerblue", "lightgray", "lightgrey", "darkgray", "darkgrey",
    "dimgray", "dimgrey", "gainsboro", "whitesmoke", "snow", "darkred", "darkgreen", "darkblue", "lightblue",
    "lightgreen", "lightyellow", "slategray", "slategrey", "rebeccapurple", "canvas", "canvastext", "highlight",
    "highlighttext", "buttonface", "buttontext", "linktext", "graytext", "field", "fieldtext",
}


def test_css_variables_are_all_tokens(css_text):
    # app.css 가 쓰는 var(--…) 는 모두 tokens.css 에 있어야 합니다(계획 13장 test_app_static 줄).
    used = set(re.findall(r"var\(\s*(--[A-Za-z0-9-]+)", css_text))
    assert used, "app.css 가 토큰을 하나도 쓰지 않습니다."
    assert used - token_names() == set(), sorted(used - token_names())
    assert re.findall(r"var\(\s*--[A-Za-z0-9-]+\s*,", css_text) == [], "토큰에 대체 값을 붙이지 않습니다(색 값이 숨어듭니다)."
    assert re.findall(r"(?m)^\s*--[A-Za-z0-9-]+\s*:", css_text) == [], "토큰은 tokens.css 에만 정의합니다."


def test_css_colour_declarations_use_tokens_only(rules):
    allowed_words = {"none", "inherit", "currentcolor", "transparent", "solid", "dashed", "dotted", "0", "!important"}
    for media, sel, d in rules:
        for prop in COLOUR_PROPS:
            if prop not in d:
                continue
            rest = re.sub(r"var\(\s*--[a-z0-9-]+\s*\)", " ", d[prop].lower())
            rest = re.sub(r"-?\d*\.?\d+(px|em|rem|%)?", " ", rest)
            words = [w for w in re.split(r"[\s,/]+", rest) if w]
            extra = [w for w in words if w not in allowed_words]
            assert extra == [], "%s { %s: %s } 에 토큰이 아닌 색이 있습니다: %r" % (sel, prop, d[prop], extra)
            assert set(words) & COLOUR_NAMES == set()


def test_js_and_html_have_no_colour_names_in_style_code(js_text, js):
    # 화면 코드는 색을 직접 넣지 않습니다. 모양은 클래스로만 바꿉니다(크기만 style 로 넣음: 진행 막대 폭, 표 높이).
    props = set(re.findall(r"\.style\.([A-Za-z]+)", js["code"]))
    assert props <= {"width", "height"}, props
    assert "setProperty" not in js["code"] and "cssText" not in js["code"]
    assert "getContext" not in js["code"], "캔버스는 viewer.js 가 맡습니다."
    for word in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
        assert word not in js["code"], "글은 textContent 로만 넣습니다(파일 이름이 태그로 읽히지 않게): %s" % word


def test_accent_fill_is_only_for_primary_button_toggle_and_progress(rules):
    # DESIGN 2.2: 틸블루 채움은 주 버튼 하나, 켜진 토글, 진행 막대에만 씁니다.
    filled = sorted(sel for media, sel, d in rules
                    if any("--accent-fill" in d.get(p, "") or "--accent-pressed" in d.get(p, "")
                           for p in ("background", "background-color")))
    assert filled == sorted([
        ".btn.is-primary:not(:disabled)",
        ".btn.is-primary:hover:not(:disabled), .btn.is-primary:active:not(:disabled)",
        ".toggle[aria-checked=\"true\"]",
        ".progress-fill",
    ]), filled
    # 구획 버튼의 선택 칸은 틸블루로 채우지 않습니다(DESIGN 6장): --bg-raised + 글자 600.
    seg = [d for media, sel, d in rules if sel == ".seg[aria-checked=\"true\"]"]
    assert len(seg) == 1 and seg[0].get("background") == "var(--bg-raised)" and seg[0].get("font-weight") == "600"
    # 선택한 표 행은 --accent-tint, 글자는 그대로(DESIGN 6장 '표').
    row = [d for media, sel, d in rules if sel == ".object-table tbody tr[aria-selected=\"true\"]"]
    assert len(row) == 1 and row[0].get("background") == "var(--accent-tint)" and "color" not in row[0]


def test_primary_button_is_one(page, js_text):
    # 계획 2.1 '주 버튼': 채운 버튼은 화면에 언제나 하나. HTML 에는 빈 화면의 [파일 열기] 하나만 채워 두고,
    # app.js 가 상태에 따라 후보 가운데 하나에만 is-primary 를 붙입니다. 후보는 빈 화면의 [파일 열기], [분석],
    # [내보내기], 목록에 읽지 못한 파일만 있을 때의 사이드바 [파일 열기](검증 U-10), 그리고 모두 분석 확인 상자가
    # 열린 동안의 [분석 시작]('batch-begin', renderBatch 가 만들어 batchBeginButton 에 쥠)입니다
    # (Phase 8 P8-15, 사용자 확인 2026-12-21. 전에는 HTML 의 네 단추만 후보였고 확인 상자 동안은 채운 단추가 없었음).
    primary = [e["attrs"].get("id") for e in page.elements if has_class(e, "is-primary")]
    assert primary == ["empty-open-files-button"]
    m = re.search(r"const candidates = \[([^\]]+)\]\s*\.map\(\(id\) => \[id, \$\(id\)\]\)"
                  r"\.concat\(\[\['batch-begin', batchBeginButton\]\]\);\s*"
                  r"for \(const \[name, node\] of candidates\) \{\s*if \(node\) \{\s*"
                  r"node\.classList\.toggle\('is-primary', name === primary\);", js_text)
    assert m, "주 버튼을 하나만 고르는 자리를 찾지 못했습니다."
    assert sorted(re.findall(r"'([^']+)'", m.group(1))) == ["analyze-button", "empty-open-files-button",
                                                            "export-button", "open-files-button"]
    assert js_text.count("is-primary") == 1, "is-primary 를 붙이는 곳은 한 곳이어야 합니다."
    # [분석 시작]을 쥐는 곳은 renderBatch 한 곳입니다(그 단추의 글은 TEXT.batchStartButton)
    assert js_text.count("batchBeginButton = button(TEXT.batchStartButton, 'begin', ") == 1
    ids = by_id(page)
    assert ids["empty-open-files-button"]["text"].strip() == "파일 열기"
    assert ids["analyze-button"]["text"].strip() == "분석"
    assert ids["export-button"]["text"].strip() == "내보내기"


def test_sidebar_rules(rules, page):
    # 계획 2.1 사이드바: 회색 바탕(--bg-secondary). 틸블루 작은 글자와 빨강 글자를 쓰지 않고, 버튼은 --bg-tertiary 바탕 +
    # --text 글자입니다(DESIGN 2.3: 회색 면 위 틸블루 글자 4.2:1, 빨강 4.1:1 로 모자람).
    side = {}
    for media, sel, d in rules:
        if sel == ".sidebar":
            side.update(d)
    assert side.get("background") == "var(--bg-secondary)"
    for media, sel, d in rules:
        if re.search(r"\.sidebar|\.file-|\.btn-side", sel):
            assert "--danger" not in " ".join(d.values()), sel
            assert "--accent" not in d.get("color", ""), "사이드바에 틸블루 글자를 쓰지 않습니다: %s" % sel
    btn = [d for media, sel, d in rules if sel == ".btn-side"]
    assert len(btn) == 1 and btn[0].get("background") == "var(--bg-tertiary)"
    side_buttons = [e for e in page.elements if e["tag"] == "button" and "aside" in e["path"]
                    and any(has_class(p, "sidebar") for p in e["parents"])]
    assert len(side_buttons) == 2
    # HTML 의 사이드바 단추는 채워 두지 않습니다. 사이드바에서 채운 단추가 되는 것은 app.js applyPrimary 가 붙이는 둘뿐입니다:
    # 목록에 읽지 못한 파일만 있을 때의 [파일 열기](검증 U-10)와, 모두 분석 확인 상자가 열린 동안의 [분석 시작]
    # (Phase 8 P8-15, 사용자 확인 2026-12-21). 둘 다 btn-side 이므로 주 버튼 규칙이 btn-side 규칙을 이겨야 채워집니다.
    for e in side_buttons:
        assert has_class(e, "btn-side") and not has_class(e, "is-primary"), e["attrs"]

    def weight(selector):      # 클래스·속성·가상 클래스 수(:not 자체는 세지 않음). 이 파일의 선택자에는 id 가 없습니다
        return len(re.findall(r"\.[\w-]+|\[[^\]]+\]|:(?!not\b)[\w-]+", selector))

    def state_rules(prefix):
        out = {}
        for media, sel, d in rules:
            for part in (x.strip() for x in sel.split(",")):
                if part.startswith(prefix) and "background" in d:
                    key = "hover" if (":hover" in part or ":active" in part) else "base"
                    out[key] = max(out.get(key, 0), weight(part))
        return out

    side_w = state_rules(".btn-side")
    primary_w = state_rules(".btn.is-primary")
    assert set(side_w) == set(primary_w) == {"base", "hover"}, (side_w, primary_w)
    assert primary_w["base"] > side_w["base"] and primary_w["hover"] > side_w["hover"], (side_w, primary_w)
    # 지금 보는 사진의 점(●)은 아이콘이라 --accent 를 씁니다(3:1 기준).
    dot = [d for media, sel, d in rules if sel == ".file-item[aria-selected=\"true\"] .file-dot"]
    assert len(dot) == 1 and dot[0].get("background") == "var(--accent)"


def test_danger_is_only_for_error_text(rules):
    # DESIGN 2.2: 빨강은 오류·실패 글자에만. 바탕·테두리로 쓰지 않습니다.
    for media, sel, d in rules:
        for prop, value in d.items():
            if "--danger" in value:
                assert prop == "color", "%s { %s: %s }" % (sel, prop, value)
                assert re.search(r"error", sel), "빨강 글자는 오류 글에만 씁니다: %s" % sel


# ---------------------------------------------------------------------------
# 4) 글자·간격·모양(DESIGN 3·4장)
# ---------------------------------------------------------------------------

def test_font_faces(css_text):
    # DESIGN 3장: Pretendard 400·500·600·700 을 프로젝트 안 파일에서(계획 10장: 서버의 /fonts/ = plantimg/fonts).
    faces = re.findall(r"@font-face\s*\{([^}]*)\}", css_text)
    got = {}
    for face in faces:
        family = re.search(r"font-family\s*:\s*\"([^\"]+)\"", face)
        weight = re.search(r"font-weight\s*:\s*(\d+)", face)
        url = re.search(r"url\(\s*\"([^\"]+)\"\s*\)", face)
        assert family and weight and url, face
        assert family.group(1) == "Pretendard"
        assert re.search(r"font-style\s*:\s*normal", face), "기울임꼴을 쓰지 않습니다(DESIGN 3장)."
        got[int(weight.group(1))] = url.group(1)
    assert got == {
        400: "/fonts/Pretendard-Regular.otf",
        500: "/fonts/Pretendard-Medium.otf",
        600: "/fonts/Pretendard-SemiBold.otf",
        700: "/fonts/Pretendard-Bold.otf",
    }
    for url in got.values():
        assert os.path.isfile(os.path.join(FONTS_DIR, url[len("/fonts/"):])), url


def test_font_stack_sizes_and_weights(rules):
    body = {}
    for media, sel, d in rules:
        if sel == "body":
            body.update(d)
    # DESIGN 3장의 대체 순서 그대로
    assert body.get("font-family") == '"Pretendard", "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", sans-serif'
    assert body.get("font-size") == "14px" and body.get("line-height") == "22px"    # 본문·표 14/22
    assert body.get("word-break") == "keep-all"                                      # 한글 줄바꿈
    # DESIGN 3장 표: 크기/줄 높이의 짝은 22/30, 16/24, 14/22·14/20, 13/20, 12/16, 11/16 뿐이고 11 px 보다 작은 글자는 없습니다.
    pairs = {22: {30}, 16: {24}, 14: {22, 20}, 13: {20}, 12: {16}, 11: {16}}
    for media, sel, d in rules:
        size = d.get("font-size")
        if size and size != "inherit":
            m = re.fullmatch(r"(\d+)px", size)
            assert m and int(m.group(1)) in pairs, "%s { font-size: %s }" % (sel, size)
            line = d.get("line-height")
            assert line and line != "inherit", "%s 에 줄 높이가 없습니다." % sel
            assert int(line[:-2]) in pairs[int(m.group(1))], "%s { %s/%s }" % (sel, size, line)
        weight = d.get("font-weight")
        if weight and weight != "inherit":
            assert weight in ("400", "500", "600", "700"), "%s { font-weight: %s }" % (sel, weight)   # 300 이하 금지
        assert d.get("font-style", "normal") == "normal", "기울임꼴을 쓰지 않습니다: %s" % sel
        if "font-family" in d and not sel.startswith("@font-face") and sel != "body":
            assert d["font-family"] == "inherit", sel
    # 화면 제목 22/30 700, 구역 제목 16/24 600, 작은 머리글 12/16 500 자간 0.06em
    named = {sel: d for media, sel, d in rules if media == ""}
    assert (named[".app-title"]["font-size"], named[".app-title"]["font-weight"]) == ("22px", "700")
    assert named[".app-title"]["letter-spacing"] == "-0.01em"
    assert (named[".section-head"]["font-size"], named[".section-head"]["font-weight"]) == ("16px", "600")
    assert (named[".small-head"]["font-size"], named[".small-head"]["font-weight"],
            named[".small-head"]["letter-spacing"]) == ("12px", "500", "0.06em")


def test_spacing_radius_and_lines(rules):
    # DESIGN 4장: 간격은 4의 배수, 모서리는 버튼·입력 8 px, 묶음 12 px, 알약 999 px, 선은 1 px 한 겹.
    # 예외 둘(이 시험에 적어 둠): '값 몇 개 표시'의 항목 사이 28 px(DESIGN 6장), 경로 입력칸의 위아래 5 px
    # (테두리 1 px 를 더해 한 줄 높이 32 px 를 맞춤: 20 + 5×2 + 1×2).
    for media, sel, d in rules:
        for prop, value in d.items():
            if re.fullmatch(r"(margin|padding)(-(top|right|bottom|left))?|gap|row-gap|column-gap", prop):
                for num in re.findall(r"(-?\d+)px", value):
                    n = abs(int(num))
                    if sel == ".path-input" and prop == "padding" and n == 5:
                        continue
                    if n == 1 and sel == ".visually-hidden":
                        continue
                    assert n % 4 == 0, "%s { %s: %s }" % (sel, prop, value)
            if prop == "border-radius":
                # 4 px 는 구획 버튼 안의 선택 칸(바깥 8 px 에서 안쪽 여백 4 px 를 뺀 값)에만 씁니다.
                assert value in ("8px", "12px", "14px", "999px") or (value == "4px" and re.search(r"\.seg|\.th-button", sel)), \
                    "%s { border-radius: %s }" % (sel, value)
            if re.fullmatch(r"border(-(top|right|bottom|left))?", prop) and value != "0":
                assert re.fullmatch(r"1px solid var\(--(separator|hairline)\)", value), "%s { %s: %s }" % (sel, prop, value)
            if prop == "box-shadow":
                assert value == "var(--shadow-float)", sel                 # 그림자는 떠 있는 것에만
    shadows = sorted(sel for media, sel, d in rules if "box-shadow" in d)
    for sel in shadows:
        assert re.search(r"toast|progress-box|inspector", sel), "그림자는 떠 있는 것(알림, 진행 글, 접힌 인스펙터)에만: %s" % sel
    named = {sel: d for media, sel, d in rules if media == ""}
    assert named[".btn"]["height"] == "32px" and named[".btn"]["border-radius"] == "8px"     # DESIGN 6장 '주 버튼'
    assert named[".btn-main"]["padding"] == "0 16px"
    assert named[".text-input"]["height"] == "32px"
    assert named[".pair, .value-row"]["column-gap"] == "28px"                                 # DESIGN 6장 '값 몇 개 표시'
    assert named[".progress-bar"]["height"] == "4px"                                          # DESIGN 6장 '진행'


def test_three_column_layout_and_narrow_fold(rules):
    # DESIGN 5장: 사이드바 240 px, 인스펙터 320 px. 창이 1100 px 보다 좁으면 인스펙터를 접습니다(1100 은 접지 않음).
    wide = [d for media, sel, d in rules if media == "" and sel == ".layout"]
    assert len(wide) == 1 and wide[0].get("grid-template-columns") == "240px minmax(0, 1fr) 320px"
    # 좁은 창 규칙은 셋입니다: 인스펙터 접힘(1100 px 미만), 도구 막대 줄임(760 px 미만, 검증 U-13),
    # 도구 막대 사이 좁힘(480 px 미만, 검증 V2-05). 넓은 쪽부터 봅니다.
    narrow_media = sorted({media for media, sel, d in rules if "max-width" in media},
                          key=lambda media: -float(re.search(r"max-width:\s*([\d.]+)px", media).group(1)))
    assert len(narrow_media) == 3, narrow_media
    limit = float(re.search(r"max-width:\s*([\d.]+)px", narrow_media[0]).group(1))
    assert 1099 <= limit < 1100, "1100 px 에서는 접지 않고 1099 px 에서는 접습니다: %s" % narrow_media[0]
    slim_limit = float(re.search(r"max-width:\s*([\d.]+)px", narrow_media[1]).group(1))
    assert 759 <= slim_limit < 760, narrow_media[1]
    slim = {sel: d for media, sel, d in rules if media == narrow_media[1]}
    assert slim[".toolbar .recipe-name"]["display"] == "none"
    assert slim[".toolbar .btn-text"]["clip-path"] == "inset(50%)", "버튼 글은 눈에만 숨깁니다(이름은 그대로 읽힙니다)"
    assert ".layout" not in slim and ".inspector" not in slim, "760 px 규칙은 도구 막대만 줄입니다"
    narrow = {sel: d for media, sel, d in rules if media == narrow_media[0]}
    assert narrow[".layout"]["grid-template-columns"] == "240px minmax(0, 1fr)"
    assert narrow[".inspector"]["display"] == "none" and narrow[".inspector"]["width"] == "320px"
    assert narrow["body.inspector-open .inspector"]["display"] == "block"
    assert narrow[".narrow-only"]["display"] == "inline-flex"
    plain = {sel: d for media, sel, d in rules if media == ""}
    assert plain[".narrow-only"]["display"] == "none"
    # 480 px 미만: 글자는 그대로 두고 도구 막대의 사이만 4의 배수로 좁힙니다('설정 · 주의 N'이 붙어도 380 px 까지 넘치지 않게)
    tiny_limit = float(re.search(r"max-width:\s*([\d.]+)px", narrow_media[2]).group(1))
    assert 479 <= tiny_limit < 480, narrow_media[2]
    tiny = {sel: d for media, sel, d in rules if media == narrow_media[2]}
    # 축척 글 칸은 안쪽 여백·글 사이도 4 px 로 줄이고, 넘친 글은 칸 안에서 자릅니다(재확인 RC2-01: 380 px 에서 '축척'이
    # 되돌리기 버튼 밑으로 들어가던 것)
    assert tiny == {".toolbar": {"gap": "4px", "padding": "0 8px"}, ".toolbar-gap": {"width": "4px"},
                    ".scale-chip": {"gap": "4px", "margin-left": "0", "padding": "0 4px", "overflow": "hidden"}}, tiny
    assert plain[".toolbar"]["gap"] == "8px" and plain[".toolbar"]["padding"] == "0 16px"
    assert plain[".toolbar-gap"]["width"] == "8px" and plain[".scale-chip"]["margin-left"] == "8px"


def test_table_rules(rules):
    # DESIGN 6장 '표': 머리글 고정(12 px 500 --text-secondary), 행 사이 1 px --hairline, 숫자 오른쪽 정렬, tabular-nums.
    plain = {sel: d for media, sel, d in rules if media == ""}
    th = plain[".object-table th"]
    assert th["position"] == "sticky" and th["top"] == "0"
    assert (th["font-size"], th["font-weight"], th["color"]) == ("12px", "500", "var(--text-secondary)")
    assert th["text-align"] == "right" and th["white-space"] == "nowrap"          # 표 머리글은 한 줄(DESIGN 3장)
    assert th["background"] == "var(--bg)", "고정한 머리글 뒤로 행이 비치지 않아야 합니다."
    td = plain[".object-table td"]
    assert td["text-align"] == "right" and td["border-bottom"] == "1px solid var(--hairline)"
    assert plain[".object-table"]["font-variant-numeric"] == "tabular-nums"
    assert plain[".object-table tbody tr.is-excluded td"]["color"] == "var(--text-tertiary)"   # 내가 뺀 행은 회색(계획 2.4)


# ---------------------------------------------------------------------------
# 5) 구성 요소의 역할과 이름(계획 2.2 '키보드만으로도', DESIGN 8장 7번)
# ---------------------------------------------------------------------------

# 흐름 시험과 app.js 가 쓰는 id. 이름을 바꾸면 이 목록과 보고서의 interface 를 함께 고칩니다.
REQUIRED_IDS = [
    "recipe-name", "scale-chip", "undo-button", "redo-button", "analyze-button", "export-button", "inspector-toggle",
    "progress-bar", "progress-fill", "progress-text", "open-files-button", "open-folder-button", "path-input",
    "file-list", "photo-view", "empty-state", "empty-open-files-button", "empty-open-folder-button", "empty-path-input",
    "zoom-fit-button", "zoom-actual-button", "zoom-out-button", "zoom-in-button", "show-outlines-button",
    "show-numbers-button", "show-excluded-button", "table-splitter", "definition-control", "exclude-button",
    "include-button", "object-table", "object-table-head", "object-table-body", "table-message", "inspector-panel",
    "scale-section", "dpi-input", "dpi-apply-button", "scale-ruler-button", "scale-none-button", "scale-folder-button",
    "ruler-length-input", "ruler-apply-button", "scale-error", "settings-section", "method-control", "manual-input",
    "split-toggle", "fill-toggle", "edges-toggle", "min-area-input", "settings-reset-button", "threshold-value",
    "summary-line", "notice-list", "selected-box", "export-section", "reveal-button", "toast-box", "connection-alert",
    "live-status",
]


def test_ids_are_unique_and_present(page):
    ids = [e["attrs"]["id"] for e in page.elements if "id" in e["attrs"]]
    assert len(ids) == len(set(ids)), sorted(i for i in set(ids) if ids.count(i) > 1)
    assert [i for i in REQUIRED_IDS if i not in ids] == []
    # 계획 10장: id 는 16진 색처럼 보이지 않게 두 낱말 이상(붙임표로 이음)으로 짓습니다.
    for i in ids:
        assert re.fullmatch(r"[a-z]+(-[a-z]+)+", i), i


def test_every_id_used_by_script_exists(page, js_text):
    # app.js 가 $('…')·on('…')·onEnter('…') 로 찾는 요소는 모두 index.html 에 있어야 합니다(오타면 화면이 멈춥니다).
    ids = set(by_id(page))
    wanted = set(re.findall(r"(?<![A-Za-z0-9_.])\$\('([a-z-]+)'\)", js_text))
    wanted |= set(re.findall(r"(?<![A-Za-z0-9_.])on(?:Enter)?\('([a-z-]+)'\s*,", js_text))
    for group in re.findall(r"for \(const id of \[([^\]]+)\]\)", js_text):
        wanted |= set(re.findall(r"'([a-z-]+)'", group))
    assert len(wanted) > 40
    assert sorted(wanted - ids) == []
    for el in page.elements:
        for attr in ("for", "aria-labelledby", "aria-controls", "aria-describedby"):
            for ref in (el["attrs"].get(attr) or "").split():
                assert ref in ids, "%d줄 %s=%r 이 가리키는 요소가 없습니다." % (el["line"], attr, ref)


def test_buttons_have_type_role_and_name(page):
    buttons = [e for e in page.elements if e["tag"] == "button"]
    assert len(buttons) >= 25
    by = by_id(page)

    def inner_text(el):
        return "".join(x["text"] for x in page.elements if el in x["parents"] or x is el).strip()

    for b in buttons:
        assert b["attrs"].get("type") == "button", (b["line"], b["attrs"].get("id"))
        name = inner_text(b) or b["attrs"].get("aria-label") or ""
        if not name and b["attrs"].get("aria-labelledby"):
            name = by[b["attrs"]["aria-labelledby"]]["text"].strip()
        assert name, "이름 없는 버튼: %d줄 %r" % (b["line"], b["attrs"].get("id"))
    # 토글(DESIGN 6장): role="switch" + aria-checked + 이름. 계획 5장의 설정 열쇠(split, fill, exclude_edges)를 data-key 로 둡니다.
    switches = [e for e in page.elements if e["attrs"].get("role") == "switch"]
    assert sorted(e["attrs"].get("data-key") for e in switches) == ["exclude_edges", "fill", "split"]
    for s in switches:
        assert s["tag"] == "button" and s["attrs"].get("aria-checked") in ("true", "false")
        assert by[s["attrs"]["aria-labelledby"]]["text"].strip()
    assert [by[s["attrs"]["aria-labelledby"]]["text"].strip() for s in switches] == \
        ["붙은 물체 분리", "구멍 메우기", "가장자리 물체 제외"]            # 계획 2.1 인스펙터의 이름 그대로
    # 구획 버튼: role="radiogroup" 안의 role="radio" + aria-checked. 임계값 방법은 Otsu, Triangle, 수동 값(결정 P4-2).
    # SG 화면 단계 B: 까락·지경 제거의 모양 [원형 | 정사각형](thin-kernel-control)을 더했습니다.
    groups = [e for e in page.elements if e["attrs"].get("role") == "radiogroup"]
    assert sorted(g["attrs"]["id"] for g in groups) == ["definition-control", "method-control", "thin-kernel-control"]
    for g in groups:
        assert has_class(g, "segmented") and g["attrs"].get("aria-labelledby") in by
    radios = [e for e in page.elements if e["attrs"].get("role") == "radio"]
    assert [(r["attrs"].get("data-value"), r["text"].strip()) for r in radios] == \
        [("otsu", "Otsu"), ("triangle", "Triangle"), ("manual", "수동 값"), ("disk", "원형"), ("rect", "정사각형")]
    for r in radios:
        assert r["attrs"].get("aria-checked") in ("true", "false") and has_class(r, "seg")
    # 눌린 상태로 남는 버튼은 aria-pressed 를 가집니다.
    for name in ("show-outlines-button", "show-numbers-button", "show-excluded-button", "scale-ruler-button"):
        assert by[name]["attrs"].get("aria-pressed") in ("true", "false"), name
    assert by["inspector-toggle"]["attrs"].get("aria-expanded") == "false"
    assert by["inspector-toggle"]["attrs"].get("aria-controls") == "inspector-panel"
    assert by["inspector-toggle"]["text"].strip() == "설정"                 # 계획 2.1: [설정] 버튼으로 접습니다


def test_keyboard_targets_and_live_regions(page):
    by = by_id(page)
    # 키보드로 갈 수 있어야 하는 묶음: 파일 목록, 사진 보기, 표, 표 높이 조절 띠(계획 2.2 '키보드만으로도').
    for name, role in (("file-list", "listbox"), ("photo-view", "group"), ("object-table", "grid"),
                       ("table-splitter", "separator")):
        assert by[name]["attrs"].get("tabindex") == "0", name
        assert by[name]["attrs"].get("role") == role, name
        assert by[name]["attrs"].get("aria-label") or by[name]["attrs"].get("aria-labelledby"), name
    assert by["object-table"]["attrs"].get("aria-multiselectable") == "true"
    # tabindex 로 초점 순서를 뒤섞지 않습니다(0 과 -1 만).
    for e in page.elements:
        assert e["attrs"].get("tabindex", "0") in ("0", "-1"), (e["line"], e["attrs"].get("tabindex"))
    # 진행·알림은 화면 읽기 프로그램에 알립니다(계획 5장 '오래 걸리는 계산').
    assert by["progress-bar"]["attrs"].get("role") == "progressbar"
    assert by["live-status"]["attrs"].get("aria-live") == "polite"
    assert by["toast-box"]["attrs"].get("role") == "status"
    assert by["connection-alert"]["attrs"].get("role") == "alert"
    assert by["scale-error"]["attrs"].get("role") == "alert"
    # 입력칸마다 이름표가 있습니다.
    labels = {e["attrs"].get("for") for e in page.elements if e["tag"] == "label"}
    for e in page.elements:
        if e["tag"] in ("input", "textarea"):
            assert e["attrs"].get("id") in labels or e["attrs"].get("aria-label"), e["attrs"].get("id")


def test_focus_order_follows_the_work(page):
    # 계획 2.2: 경로 입력 → Enter → Tab 으로 [분석] → 표 → [내보내기]. 문서 순서가 곧 Tab 순서입니다(tabindex 를 올려 쓰지 않음).
    order = [e["attrs"]["id"] for e in page.elements if "id" in e["attrs"]]
    pos = {name: order.index(name) for name in order}
    assert pos["scale-chip"] < pos["undo-button"] < pos["redo-button"] < pos["analyze-button"] < pos["export-button"]
    assert pos["export-button"] < pos["open-files-button"] < pos["path-input"] < pos["file-list"]
    assert pos["file-list"] < pos["photo-view"] < pos["object-table"] < pos["inspector-panel"]
    assert pos["scale-section"] < pos["settings-section"] < pos["summary-section"] < pos["notice-section"] \
        < pos["selected-section"] < pos["export-section"]                    # 계획 2.1 인스펙터의 순서


# ---------------------------------------------------------------------------
# 6) 문구(DESIGN 7장, 계획 2.2)
# ---------------------------------------------------------------------------

# 계획 2.2 의 표와 오류 문구 목록에서 화면 코드가 직접 가진 글(글자 그대로). 나머지 오류 글은 서버가 보냅니다.
FIXED_TEXTS = [
    "사진 파일이나 폴더를 열어 주십시오.",                                       # 빈 화면
    "분석을 눌러 주십시오.",                                                   # 열었고 분석 전
    "물체를 찾지 못했습니다. 설정에서 임계값 방법을 바꿔 보십시오.",                  # 물체 0개
    "내보냈습니다.",                                                          # 내보낸 뒤
    "프로그램과 연결이 끊겼습니다. 실행.bat을 두 번 눌러 다시 열어 주십시오.",         # 서버가 꺼짐
    "끌어다 놓은 파일은 위치를 알 수 없습니다. 파일 열기를 누르거나 경로를 붙여 넣어 주십시오.",   # 끌어다 놓기
]


def screen_strings(page, js):
    """화면에 보일 수 있는 글: HTML 의 글과 이름 속성, app.js 의 한글이 든 문자열."""
    out = []
    for e in page.elements:
        if e["tag"] in ("script", "style"):
            continue
        if e["text"].strip():
            out.append(e["text"].strip())
        for name in ("aria-label", "title", "placeholder", "alt", "aria-valuetext", "content"):
            value = e["attrs"].get(name)
            if value and HANGUL.search(value):
                out.append(value)
    out += [s for s in js["strings"] if HANGUL.search(s)]
    return out


@pytest.mark.parametrize("text", FIXED_TEXTS)
def test_fixed_texts_are_verbatim(text, html_text, js, js_text):
    assert text in read_text(PLAN_MD), "계획 2.2 에 없는 글입니다(시험의 기대값을 계획에 맞춰 주십시오): %s" % text
    in_html = text in html_text
    in_js = any(text == s for s in js["strings"])
    assert in_html or in_js, "화면에 이 글이 글자 그대로 없습니다: %s" % text


def test_scale_chip_texts(js):
    # 계획 2.1 도구 막대: '축척 600 dpi · 0.04233 mm/px' 또는 '주의 축척 없음 · px 단위'
    assert "축척 없음 · px 단위" in js["strings"]
    assert "주의" in js["strings"] and "축척" in js["strings"]
    assert " dpi · " in js["strings"] and " mm/px" in js["strings"]
    assert "축척 없음 · px 단위" in read_text(PLAN_MD)


def test_screen_text_has_no_exclamation_or_emoji(page, js):
    # DESIGN 7장: 이모지와 느낌표를 쓰지 않습니다. 기호 ✓ ● ↑ ↓ 는 글자 기호라 괜찮습니다(DESIGN 1장 '기호').
    emoji = re.compile("[\U0001F000-\U0001FAFF☀-⛿✀-✒✔-➿️‍⭐⭕]")
    texts = screen_strings(page, js)
    assert len(texts) > 60
    for s in texts:
        assert "!" not in s and "！" not in s, s
        assert not emoji.search(s), s
        assert "~요" not in s
    # 주석에도 이모지를 두지 않습니다.
    for s in js["comments"] + page.comments:
        assert not emoji.search(s), s


def test_screen_text_is_polite_korean(page, js):
    # DESIGN 7장: 존댓말. 마침표로 끝나는 문장은 '…니다.'·'…시오.' 꼴이어야 합니다(반말 '…다.'·'…해요.' 금지).
    sentences = []
    for s in screen_strings(page, js):
        for part in re.split(r"(?<=\.)\s+", s):
            part = part.strip()
            if part.endswith(".") and HANGUL.search(part) and not part.endswith("실행.bat."):
                sentences.append(part)
    assert len(sentences) > 15
    for part in sentences:
        assert re.search(r"(니다|시오|니다\)|십시오)\.$", part), part
    # 화면에 영어 기능 이름을 내놓지 않습니다(ImageJ 이름과 임계값 방법 이름은 예외: Otsu, Triangle, Feret, EXIF, dpi 등).
    for e in page.elements:
        if e["tag"] == "button" and e["text"].strip():
            assert HANGUL.search(e["text"]) or e["text"].strip() in ("Otsu", "Triangle", "100 %"), e["text"]


def test_html_labels_match_plan(page):
    by = by_id(page)
    # 계획 2.1: 도구 막대의 되돌리기·다시 하기, 표 위 [빼기], 사진 보기 도구의 글
    assert "되돌리기" in "".join(x["text"] for x in page.elements if by["undo-button"] in x["parents"])
    assert "다시 하기" in "".join(x["text"] for x in page.elements if by["redo-button"] in x["parents"])
    assert by["exclude-button"]["text"].strip() == "빼기" and by["include-button"]["text"].strip() == "되살리기"
    assert by["zoom-fit-button"]["text"].strip() == "맞춤" and by["zoom-actual-button"]["text"].strip() == "100 %"
    assert by["show-outlines-button"]["text"].strip() == "윤곽" and by["show-numbers-button"]["text"].strip() == "번호"
    assert by["show-excluded-button"]["text"].strip() == "뺀 물체 보기"                 # 계획 2.4
    assert by["scale-folder-button"]["text"].strip() == "같은 폴더에 적용"               # 계획 7장
    assert by["scale-ruler-button"]["text"].strip() == "자로 정하기"                    # 계획 7장 '두 점'
    # 버튼은 동사로 적습니다(DESIGN 7장, 검증 D-09): '기본값으로' → '기본값 쓰기', '축척 없음(px)' → '축척 없이 쓰기(px)'
    assert by["settings-reset-button"]["text"].strip() == "기본값 쓰기"
    assert by["scale-none-button"]["text"].strip() == "축척 없이 쓰기(px)"
    assert by["export-button"]["attrs"].get("aria-keyshortcuts") == "Control+S"      # 검증 U-12
    # 계획 2.2 '내보낸 뒤'. 사이드바의 [폴더 열기](사진 폴더 고르기)와 다른 일이라 이름을 달리 씁니다(Phase 8 P8-26)
    assert by["reveal-button"]["text"].strip() == "결과 폴더 열기"
    heads = [e["text"].strip() for e in page.elements if e["tag"] == "h2"]
    assert heads == ["축척", "물체 분리 설정", "결과 요약", "주의·알림", "고른 물체", "마지막 내보내기"]   # 계획 2.1
    assert len([e for e in page.elements if e["tag"] == "h1"]) == 1
    # 결정 S-02(계획 1장): 도움말 한 줄
    assert any("ImageJ의 자동 임계값과 값이 같지 않을 수 있습니다." == e["text"].strip() for e in page.elements)
    # 단축키를 알립니다.
    assert by["undo-button"]["attrs"].get("aria-keyshortcuts") == "Control+Z"
    assert by["exclude-button"]["attrs"].get("aria-keyshortcuts") == "Delete"


# ---------------------------------------------------------------------------
# 7) app.js 가 서버·viewer.js 와 맺은 약속(계획 5장, viewer.js 와의 약속)
# ---------------------------------------------------------------------------

def test_script_reads_token_and_sends_header(js, js_text):
    assert server.TOKEN_HEADER in js["strings"]                        # 'X-Plantimg-Token'
    assert 'meta[name="plantimg-token"]' in js["strings"]
    assert server.TOKEN_PLACEHOLDER not in js_text, "토큰 자리 글자는 index.html 에만 둡니다(서버가 한 곳만 바꿉니다)."
    assert "application/json" in js["strings"]
    # 요청은 한 함수(request)를 거칩니다. 살아 있는지 묻는 /api/ping 만 토큰 없이 따로 부릅니다(계획 5장).
    assert len(re.findall(r"\bfetch\(", js["code"])) == 2
    assert "XMLHttpRequest" not in js["code"] and "WebSocket" not in js["code"] and "sendBeacon" not in js["code"]


def test_script_uses_every_api_route(js):
    # 계획 5장의 경로 표(21장에서 달라진 점 포함: apply-folder 는 base_version 을 보냄).
    text = "\n".join(js["strings"])
    for piece in ("/api/state", "/api/ping", "/api/dialog", "/api/open", "/api/images/", "/load", "/tiles/", "/scale",
                  "/scale/apply-folder", "/analyze", "/result", "/outlines", "/edit", "/undo", "/redo", "/api/export",
                  "/api/reveal", "/api/jobs/"):
        assert piece in text, piece
    for word in ("base_version", "reset_settings", "image_ids", "export_id", "real_length_mm", "labels", "action",
                 "kind", "text", "paths", "method"):
        assert re.search(r"\b%s\b" % word, js["code"]), "요청 본문의 열쇠가 없습니다: %s" % word
    for name in ("files", "folder", "exclude", "include", "dpi", "points", "none", "PUT", "POST", "GET"):
        assert name in js["strings"], name
    # 작업 상태 셋(계획 5장, jobs.py), 오류 번호
    for name in ("done", "error", "superseded", "version_conflict", "no_dialog", "same_name", "not_analyzed"):
        assert name in js["strings"], name


def test_script_timing_constants(js_text):
    # 계획 5장: 0.3초마다 진행 상태를 묻습니다. 계획 4장: 숫자 칸은 0.5초 기다렸다가 보냅니다. DESIGN 6장: 알림은 3초.
    assert re.search(r"const POLL_MS = 300;", js_text)
    assert re.search(r"const NUMBER_WAIT_MS = 500;", js_text)
    assert re.search(r"const TOAST_MS = 3000;", js_text)


VIEWER_METHODS = {"setImage", "setObjects", "setUserExcluded", "setSelection", "setHover", "setOptions", "setMode",
                  "setPoints", "fit", "zoomTo", "zoomBy", "centerOn", "getZoom", "getState", "imageToScreen", "redraw",
                  "destroy"}
# onTileError 는 검증 P-04 에서 더한 선택 사항입니다(타일을 끝내 받지 못했을 때 한 번 부름).
VIEWER_OPTIONS = {"tileUrl", "onSelect", "onHover", "onPoint", "onZoom", "onTileError"}


def test_script_keeps_viewer_contract(js_text, js):
    # viewer.js 와의 약속에 있는 메서드만 부릅니다. 약속 밖의 zoomStep 은 있을 때만 쓰고, 없으면 zoomBy 로 합니다.
    called = set(re.findall(r"viewerCall\('([A-Za-z]+)'", js_text))
    # retryTiles 도 약속 밖입니다(받지 못한 타일을 다시 받기, 검증 P-04). viewerCall 이 있을 때만 부릅니다.
    assert called - VIEWER_METHODS <= {"zoomStep", "retryTiles"}, called - VIEWER_METHODS
    assert re.search(r"typeof viewer\.zoomStep === 'function'", js_text)
    for name in ("setImage", "setObjects", "setUserExcluded", "setSelection", "setHover", "setOptions", "setMode",
                 "setPoints", "fit", "zoomTo", "zoomBy", "centerOn"):
        assert name in called, "쓰지 않는 약속: %s" % name
    m = re.search(r"api\.create\(\$\('photo-view'\), \{(.*?)\}\);", js_text, re.S)
    assert m, "PlantimgViewer.create 를 부르는 자리를 찾지 못했습니다."
    assert set(re.findall(r"(?m)^\s*([A-Za-z]+):", m.group(1))) == VIEWER_OPTIONS
    # viewer.js 가 없어도 화면이 멈추지 않습니다: 전역이 없으면 만들지 않고, 메서드는 viewerCall 로만 부릅니다.
    assert "window.PlantimgViewer" in js["code"]
    direct = re.findall(r"(?<![A-Za-z0-9_$.])viewer\.([A-Za-z]+)\(", js["code"])
    assert direct == [], "viewer 메서드는 viewerCall 로 부릅니다(없을 때 화면이 멈추지 않게): %r" % direct
    # setObjects 에 넘기는 꼴: {rows, autoExcluded, outlines}
    assert re.search(r"viewerCall\('setObjects', \{rows: [^,]+, autoExcluded: [^,]+, outlines: [^}]+\}\)", js_text)


def test_script_guards_text_fields_for_shortcuts(js_text):
    # 계획 2.2: 글자 입력칸에 초점이 있을 때는 Delete·Ctrl+Z 가 글자 편집으로 갑니다.
    m = re.search(r"function onGlobalKey\(e\) \{(.*?)\n  \}\n", js_text, re.S)
    assert m
    body = m.group(1)
    guard = body.find("isTextField(e.target)")
    assert guard >= 0
    for word in ("'Delete'", "undo()", "redo()"):
        assert body.find(word) > guard, "입력칸 검사보다 먼저 단축키를 처리합니다: %s" % word
    assert "'z'" in body and "'y'" in body and "e.shiftKey" in body          # Ctrl+Z, Ctrl+Y, Ctrl+Shift+Z


def test_script_blocks_file_drop(js_text):
    # 계획 6장 '끌어다 놓기': 창 전체에서 놓기를 막습니다(브라우저가 그 파일로 넘어가지 않게).
    assert re.search(r"window\.addEventListener\('dragover', onDragOver\)", js_text)
    assert re.search(r"window\.addEventListener\('drop', onDrop\)", js_text)
    for name in ("onDragOver", "onDrop"):
        m = re.search(r"function %s\(e\) \{(.*?)\n  \}\n" % name, js_text, re.S)
        assert m and "e.preventDefault()" in m.group(1), name


def test_script_syntax_with_node(tmp_path):
    # node 가 있을 때만 문법을 봅니다(사용자 PC 에는 없어도 됩니다, 계획 10장).
    node = shutil.which("node")
    if node is None:
        pytest.skip("node 가 없습니다.")
    out = subprocess.run([node, "--check", APP_JS], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr


# ---------------------------------------------------------------------------
# 8) 아이콘(DESIGN 6장 '아이콘': 선 아이콘 한 세트, 1.5 px 선, 색은 글자색)
# ---------------------------------------------------------------------------

def icon_files():
    return sorted(n for n in os.listdir(ICONS_DIR) if n.lower().endswith(".svg")) if os.path.isdir(ICONS_DIR) else []


def test_icon_set_matches_css(css_text):
    used = sorted(set(re.findall(r"url\(\"/static/icons/([a-z-]+\.svg)\"\)", css_text)))
    assert icon_files() == used, "쓰지 않는 아이콘 파일이나 없는 아이콘이 있습니다."
    assert len(used) >= 3
    assert sorted(os.listdir(ICONS_DIR)) == icon_files(), "icons 폴더에는 SVG 만 둡니다."
    # 파일 목록의 상태 기호(계획 2.1): ✓ 분석함, ↻ 다시 분석 필요, 원 안 느낌표 읽지 못함(검증 V2-04 로 X 에서 바꿈).
    # close.svg(X)는 [목록에서 빼기] 버튼에 씁니다.
    for name in ("check.svg", "refresh.svg", "alert.svg", "close.svg", "undo.svg", "redo.svg"):
        assert name in used, name


@pytest.mark.parametrize("name", icon_files())
def test_icon_uses_current_colour_only(name):
    text = read_text(os.path.join(ICONS_DIR, name))

    class P(HTMLParser):
        def __init__(self):
            super().__init__()
            self.items = []

        def handle_starttag(self, tag, attrs):
            self.items.append((tag, dict(attrs)))

        handle_startendtag = handle_starttag

    p = P()
    p.feed(text)
    tags = [t for t, _ in p.items]
    assert tags[0] == "svg" and set(tags) <= {"svg", "path", "circle", "line", "polyline", "rect", "g"}, tags
    root = p.items[0][1]
    assert root.get("viewbox") == "0 0 16 16"
    assert root.get("stroke") == "currentColor" and root.get("fill") == "none"
    assert root.get("stroke-width") == "1.5"                               # DESIGN 6장: 1.5 px 선
    for tag, attrs in p.items:
        for key in ("stroke", "fill", "color", "stop-color", "flood-color"):
            if key in attrs:
                assert attrs[key] in ("currentColor", "none"), (name, tag, key, attrs[key])
        assert "style" not in attrs and "class" not in attrs, (name, tag)
        if tag != "svg":
            assert "stroke-width" not in attrs, "선 굵기는 한 곳(svg)에서 정합니다."
        for key in attrs:
            assert not key.startswith("on") and key not in ("href", "xlink:href"), (name, tag, key)
    assert "<script" not in text.lower() and "<style" not in text.lower() and "<image" not in text.lower()
    assert "<text" not in text.lower(), "아이콘에 글자를 넣지 않습니다."
