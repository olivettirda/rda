"""화면 정적 파일(plantimg/app/static)과 글꼴 폴더(plantimg/fonts)의 약속을 점검합니다(docs/PHASE4_PLAN.md 10·12·13장).

점검하는 것
    1) tokens.css 에 docs/DESIGN.md 2.1 의 CSS 블록이 글자 하나 다르지 않게 한 번 들어 있는지. 블록은 DESIGN.md 에서 읽습니다.
    2) tokens.css 의 값이 plantimg/colors.py 의 LIGHT·DARK·PHOTO_* 와 같은지. 이름 대응표는 이 파일의 TOKEN_KEYS 와
       PHOTO_TOKENS 입니다. 사진 위 표시 토큰(--photo-…)은 어두운 화면에서 덮어쓰지 않아야 합니다(계획 2.4).
    3) plantimg/app/static 아래 모든 파일에 바깥 주소(http:// https:// 같은 주소, //로 시작하는 주소, 알려진 CDN 이름)가
       없는지(계획 12장 오프라인). SVG 이름공간 주소(W3C)는 내려받지 않는 이름표라서 바깥 주소로 세지 않습니다.
    4) plantimg/fonts 에 Pretendard 400·500·600·700 OTF 가 있고, 굵기 값과 SHA-256 이 README 와 같은지. 글꼴은 이 한 곳에만
       두므로 정적 폴더에는 글꼴 파일이 없어야 합니다(계획 10장).

'있으면 검사'
    정적 폴더의 .css·.html·.js 를 훑는 검사(바깥 주소, @font-face 경로)는 그런 파일이 아직 없으면 그냥 통과합니다.
    app.css·index.html 을 맡은 사람은 static_files() 로 파일을 모아 같은 꼴의 검사를 더하면 됩니다.

색 값은 tests/ 아래라 tests/unit/test_design_rules.py 의 검사 대상이 아닙니다.
"""

import hashlib
import os
import re
import struct

import pytest

from plantimg import colors

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATIC_DIR = os.path.join(ROOT, "plantimg", "app", "static")
TOKENS_CSS = os.path.join(STATIC_DIR, "tokens.css")
FONTS_DIR = os.path.join(ROOT, "plantimg", "fonts")
FONTS_README = os.path.join(FONTS_DIR, "README.md")
DESIGN_MD = os.path.join(ROOT, "docs", "DESIGN.md")

# DESIGN.md 2.1 토큰 이름(CSS) → plantimg/colors.py 의 LIGHT·DARK 열쇠
TOKEN_KEYS = {
    "--bg": "bg",
    "--bg-secondary": "bg_secondary",
    "--bg-tertiary": "bg_tertiary",
    "--bg-raised": "bg_raised",
    "--separator": "separator",
    "--hairline": "hairline",
    "--band": "band",
    "--on-band": "on_band",
    "--text": "text",
    "--text-secondary": "text_secondary",
    "--text-tertiary": "text_tertiary",
    "--accent": "accent",
    "--accent-fill": "accent_fill",
    "--accent-pressed": "accent_pressed",
    "--accent-tint": "accent_tint",
    "--on-accent": "on_accent",
    "--danger": "danger",
    "--shadow-float": "shadow_float",
}

# 사진 위 표시 토큰(CSS) → plantimg/colors.py 의 이름, 값의 꼴
#   color: '#RRGGBB' ↔ (R, G, B) 튜플, px: '2px' ↔ 2, number: '0.35' ↔ 0.35
PHOTO_TOKENS = [
    ("--photo-white", "PHOTO_WHITE", "color"),
    ("--photo-black", "PHOTO_BLACK", "color"),
    ("--photo-outline", "PHOTO_OUTLINE", "color"),
    ("--photo-outline-outer", "PHOTO_OUTLINE_OUTER", "color"),
    ("--photo-outline-px", "PHOTO_OUTLINE_PX", "px"),
    ("--photo-outline-outer-px", "PHOTO_OUTLINE_OUTER_PX", "px"),
    ("--photo-selected", "PHOTO_SELECTED", "color"),
    ("--photo-selected-px", "PHOTO_SELECTED_PX", "px"),
    ("--photo-selected-outer", "PHOTO_SELECTED_OUTER", "color"),
    ("--photo-selected-outer-px", "PHOTO_SELECTED_OUTER_PX", "px"),
    ("--photo-region-fill", "PHOTO_REGION_FILL", "color"),
    ("--photo-region-fill-alpha", "PHOTO_REGION_FILL_ALPHA", "number"),
    ("--photo-region-line", "PHOTO_REGION_LINE", "color"),
    ("--photo-region-line-px", "PHOTO_REGION_LINE_PX", "px"),
    ("--photo-dash-light", "PHOTO_DASH_LIGHT", "color"),
    ("--photo-dash-dark", "PHOTO_DASH_DARK", "color"),
    ("--photo-label-text", "PHOTO_LABEL_TEXT", "color"),
    ("--photo-label-bg", "PHOTO_LABEL_BG", "color"),
    ("--photo-label-bg-alpha", "PHOTO_LABEL_BG_ALPHA", "number"),
    ("--photo-label-font-px", "PHOTO_LABEL_FONT_PX", "px"),
    ("--photo-label-font-weight", "PHOTO_LABEL_FONT_WEIGHT", "number"),
]

# 글꼴 파일 → OS/2 표의 usWeightClass(DESIGN 3장: 본문 400, 버튼·값 500, 구역 제목 600, 화면 제목 700)
FONT_WEIGHTS = {
    "Pretendard-Regular.otf": 400,
    "Pretendard-Medium.otf": 500,
    "Pretendard-SemiBold.otf": 600,
    "Pretendard-Bold.otf": 700,
}
FONT_EXT = (".otf", ".ttf", ".woff", ".woff2", ".eot")


# ---------------------------------------------------------------------------
# 도움 함수
# ---------------------------------------------------------------------------

def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def design_css_block():
    """docs/DESIGN.md 의 ```css 블록(2.1 토큰) 글 그대로. 블록은 하나여야 합니다."""
    blocks = re.findall(r"```css\n(.*?)```", read_text(DESIGN_MD), re.S)
    assert len(blocks) == 1, "DESIGN.md 의 css 블록이 하나가 아닙니다: %d개" % len(blocks)
    return blocks[0]


def strip_css_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def css_blocks(css):
    """주석을 뺀 CSS 의 맨 위 단계 블록: [(앞머리, 안쪽 글)]. 중괄호 짝을 셉니다."""
    out, pos = [], 0
    while True:
        start = css.find("{", pos)
        if start < 0:
            assert css[pos:].strip() == "", "닫히지 않은 글이 남았습니다: %r" % css[pos:][:80]
            return out
        depth = 0
        for end in range(start, len(css)):
            if css[end] == "{":
                depth += 1
            elif css[end] == "}":
                depth -= 1
                if depth == 0:
                    break
        else:
            raise AssertionError("중괄호 짝이 맞지 않습니다: %r" % css[start:][:80])
        out.append((css[pos:start].strip(), css[start + 1:end]))
        pos = end + 1


def declarations(body):
    """블록 안의 사용자 속성 선언: [(이름, 값)]."""
    return [(n, v.strip()) for n, v in re.findall(r"(--[A-Za-z0-9-]+)\s*:\s*([^;{}]+);", body)]


def token_layers(path=TOKENS_CSS):
    """tokens.css 를 (밝은 화면 값, 어두운 화면에서 덮어쓰는 값, 모든 @media 안의 선언 이름) 으로 나눕니다."""
    light, dark, in_media = {}, {}, []
    for prelude, body in css_blocks(strip_css_comments(read_text(path))):
        if prelude == ":root":
            for name, value in declarations(body):
                light[name] = value
        elif prelude.startswith("@media"):
            inner = css_blocks(body)
            names = [n for _, b in inner for n, _ in declarations(b)]
            in_media += names
            if re.fullmatch(r"@media\s*\(\s*prefers-color-scheme\s*:\s*dark\s*\)", prelude):
                for sel, b in inner:
                    assert sel == ":root", sel
                    for name, value in declarations(b):
                        dark[name] = value
        else:
            raise AssertionError("tokens.css 에는 :root 와 @media 블록만 둡니다: %r" % prelude)
    return light, dark, in_media


def same_css_value(css_value, py_value):
    """'#RRGGBB' 은 대소문자를 가리지 않고, 그 밖의 글은 빈칸 수만 가리지 않고 비교합니다."""
    if re.fullmatch(r"#[0-9A-Fa-f]{6}", css_value):
        return css_value.upper() == py_value.upper()
    return " ".join(css_value.split()) == " ".join(py_value.split())


def static_files(exts=None):
    """plantimg/app/static 아래 파일의 절대 경로(정렬). exts 를 주면 그 확장자만. 폴더가 없으면 빈 목록."""
    out = []
    for dirpath, dirnames, filenames in os.walk(STATIC_DIR):
        dirnames[:] = [n for n in dirnames if n != "__pycache__"]
        for name in filenames:
            if exts is None or name.lower().endswith(tuple(exts)):
                out.append(os.path.join(dirpath, name))
    return sorted(out)


# 내려받지 않는 이름표 주소(XML 이름공간). SVG 파일과 createElementNS 에 꼭 필요하므로 바깥 주소로 세지 않습니다.
NAMESPACE_URIS = (
    "http://www.w3.org/2000/svg",
    "http://www.w3.org/1999/xlink",
    "http://www.w3.org/1999/xhtml",
    "http://www.w3.org/XML/1998/namespace",
)
EXTERNAL_PATTERNS = [
    ("주소 체계(http:// 등)", re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://", re.IGNORECASE)),
    ("//로 시작하는 주소", re.compile(r"""(?:["'(=]|url\()\s*//[A-Za-z0-9][A-Za-z0-9-]*\.[A-Za-z]""", re.IGNORECASE)),
    ("CDN 이름", re.compile(r"jsdelivr|unpkg|cdnjs|bootstrapcdn|googleapis|gstatic|cloudflare|jquery\.com|"
                            r"fontawesome|typekit|\bcdn\.", re.IGNORECASE)),
]


def external_refs(text):
    """글 안의 바깥 주소: [(무엇, 걸린 글)]. 이름공간 주소는 지운 뒤 봅니다."""
    for uri in NAMESPACE_URIS:
        text = text.replace(uri, "")
    hits = []
    for what, pat in EXTERNAL_PATTERNS:
        for m in pat.finditer(text):
            hits.append((what, text[max(0, m.start() - 20):m.end() + 20].strip()))
    return hits


def os2_weight_class(path):
    """OpenType 파일의 OS/2 표에서 usWeightClass 를 읽습니다."""
    with open(path, "rb") as f:
        data = f.read()
    num_tables = struct.unpack(">H", data[4:6])[0]
    for i in range(num_tables):
        tag, _checksum, offset, _length = struct.unpack(">4sIII", data[12 + 16 * i:28 + 16 * i])
        if tag == b"OS/2":
            return struct.unpack(">H", data[offset + 4:offset + 6])[0]
    raise AssertionError("OS/2 표가 없습니다: %s" % path)


def readme_hashes():
    """글꼴 README 의 SHA-256 목록: {파일 이름: 16진 64자리}."""
    return dict(re.findall(r"`([^`\s]+)`\s+([0-9a-f]{64})\b", read_text(FONTS_README)))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# 1) DESIGN.md 2.1 블록이 글자까지 같음
# ---------------------------------------------------------------------------

def test_tokens_css_exists_once():
    assert os.path.isfile(TOKENS_CSS)
    found = [p for p in static_files() if os.path.basename(p) == "tokens.css"]
    assert found == [TOKENS_CSS]


def test_tokens_css_holds_design_block_verbatim():
    block = design_css_block()
    text = read_text(TOKENS_CSS)
    assert text.count(block) == 1, "tokens.css 에 DESIGN.md 2.1 의 CSS 블록이 글자 그대로 한 번 들어 있어야 합니다."
    assert "@media (prefers-color-scheme: dark)" in block


# ---------------------------------------------------------------------------
# 2) tokens.css 값 = colors.py
# ---------------------------------------------------------------------------

def test_token_name_table_covers_colors_module():
    assert set(TOKEN_KEYS.values()) == set(colors.LIGHT) == set(colors.DARK)
    photo_names = {n for n in colors.__all__ if n.startswith("PHOTO_")}
    assert {py for _, py, _ in PHOTO_TOKENS} == photo_names
    assert len({css for css, _, _ in PHOTO_TOKENS}) == len(PHOTO_TOKENS)


def test_light_tokens_match_colors_module():
    light, _, _ = token_layers()
    for css_name, key in TOKEN_KEYS.items():
        assert css_name in light, css_name
        assert same_css_value(light[css_name], colors.LIGHT[key]), (css_name, light[css_name], colors.LIGHT[key])


def test_dark_tokens_match_colors_module():
    light, dark, _ = token_layers()
    effective = dict(light)
    effective.update(dark)
    for css_name, key in TOKEN_KEYS.items():
        assert same_css_value(effective[css_name], colors.DARK[key]), (css_name, effective[css_name], colors.DARK[key])
    # 어두운 화면에서 실제로 바뀌는 값은 덮어쓰는 블록에 있어야 합니다.
    for css_name, key in TOKEN_KEYS.items():
        if not same_css_value(colors.LIGHT[key], colors.DARK[key]):
            assert css_name in dark, css_name


@pytest.mark.parametrize("css_name, py_name, kind", PHOTO_TOKENS)
def test_photo_tokens_match_colors_module(css_name, py_name, kind):
    light, _, _ = token_layers()
    assert css_name in light, css_name
    value = light[css_name]
    expected = getattr(colors, py_name)
    if kind == "color":
        assert re.fullmatch(r"#[0-9A-F]{6}", value), value
        assert colors.hex_to_rgb(value) == tuple(expected)
    elif kind == "px":
        m = re.fullmatch(r"(\d+(?:\.\d+)?)px", value)
        assert m, value
        assert float(m.group(1)) == float(expected)
    else:
        assert re.fullmatch(r"\d+(?:\.\d+)?", value), value
        assert float(value) == float(expected)


def test_photo_tokens_are_not_overridden_in_dark_mode():
    _, dark, in_media = token_layers()
    assert [n for n in in_media if n.startswith("--photo-")] == []
    assert [n for n in dark if n.startswith("--photo-")] == []
    light, _, _ = token_layers()
    # 고른 물체는 어두운 화면에서도 #017F97 그대로입니다(계획 2.4). --accent 는 어두운 화면에서 바뀌지만 이것은 바뀌지 않습니다.
    assert light["--photo-selected"].upper() == colors.ACCENT.upper() == "#017F97"
    assert dark["--accent"].upper() != light["--photo-selected"].upper()


def test_every_colour_token_has_a_python_twin():
    # tokens.css 에 색 값을 가진 토큰을 새로 더하면 colors.py 에도 같은 값을 두고 이 파일의 대응표에 적어야 합니다.
    light, dark, _ = token_layers()
    known = set(TOKEN_KEYS) | {css for css, _, _ in PHOTO_TOKENS}
    colourish = re.compile(r"#[0-9A-Fa-f]{3,8}\b|\b(?:rgba?|hsla?)\(", re.IGNORECASE)
    stray = sorted(n for layer in (light, dark) for n, v in layer.items() if colourish.search(v) and n not in known)
    assert stray == [], stray


def test_tokens_css_has_no_gradient_or_text_shadow():
    text = read_text(TOKENS_CSS).lower()
    for word in ("gradient", "text-shadow"):
        assert word not in text, word


# ---------------------------------------------------------------------------
# 3) 바깥 주소 없음(오프라인)
# ---------------------------------------------------------------------------

def test_static_files_have_no_external_addresses():
    hits = []
    for path in static_files():
        with open(path, "rb") as f:
            text = f.read().decode("utf-8", errors="replace")
        hits += ["%s: [%s] %s" % (os.path.relpath(path, ROOT), what, s) for what, s in external_refs(text)]
    assert hits == [], "화면 파일은 인터넷 없이 열려야 합니다. 바깥 주소를 빼 주십시오:\n" + "\n".join(hits)


@pytest.mark.parametrize("text", [
    "<script src='https://cdn.example.com/x.js'></script>",
    '<link href="http://example.com/a.css">',
    "@import url(//fonts.example.com/css);",
    "<img src=//img.example.com/a.png>",
    "fetch('//api.example.org/v1')",
    "<script src='/x/unpkg/y.js'></script>",
    "@font-face { src: url(\"https://cdn.jsdelivr.net/x.woff2\"); }",
    "new WebSocket('ws://example.com')",
])
def test_external_check_catches(text):
    assert external_refs(text) != []


@pytest.mark.parametrize("text", [
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"></svg>',
    "document.createElementNS('http://www.w3.org/2000/svg', 'path');",
    "// 설명 주석입니다\nconst url = '/api/ping';",
    "/* 주석 */ @font-face { src: url('/fonts/Pretendard-Regular.otf'); }",
    "const u = location.origin + '/tiles/' + z;",
    "<a href='#file-list'>목록</a>",
])
def test_external_check_skips(text):
    assert external_refs(text) == []


def test_font_faces_point_to_font_folder_when_present():
    # '있으면 검사': @font-face 가 있으면 src 의 url 은 모두 서버가 내주는 /fonts/ 아래 plantimg/fonts 의 파일이어야 합니다.
    problems = []
    for path in static_files((".css", ".html", ".htm")):
        text = strip_css_comments(read_text(path))
        for face in re.findall(r"@font-face\s*\{([^}]*)\}", text, re.IGNORECASE):
            urls = re.findall(r"""url\(\s*["']?([^"')]+)["']?\s*\)""", face)
            if not urls:
                problems.append("%s: url 이 없는 @font-face" % os.path.relpath(path, ROOT))
            for url in urls:
                name = url[len("/fonts/"):] if url.startswith("/fonts/") else None
                if not name or "/" in name or not os.path.isfile(os.path.join(FONTS_DIR, name)):
                    problems.append("%s: %s" % (os.path.relpath(path, ROOT), url))
    assert problems == [], problems


# ---------------------------------------------------------------------------
# 4) 글꼴 400·500·600·700, README 의 SHA-256
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name, weight", sorted(FONT_WEIGHTS.items()))
def test_font_files_are_opentype_with_expected_weight(name, weight):
    path = os.path.join(FONTS_DIR, name)
    assert os.path.isfile(path), name
    with open(path, "rb") as f:
        assert f.read(4) == b"OTTO", name
    assert os2_weight_class(path) == weight


def test_font_hashes_match_readme():
    listed = readme_hashes()
    for name in FONT_WEIGHTS:
        assert name in listed, "README 에 %s 의 SHA-256 이 없습니다." % name
    for name, digest in listed.items():
        path = os.path.join(FONTS_DIR, name)
        assert os.path.isfile(path), name
        assert sha256(path) == digest, name


def test_every_font_file_is_listed_in_readme():
    listed = readme_hashes()
    fonts = sorted(n for n in os.listdir(FONTS_DIR) if n.lower().endswith(FONT_EXT))
    assert fonts == sorted(FONT_WEIGHTS)
    assert set(fonts) <= set(listed)


def test_readme_says_screen_uses_this_folder():
    text = read_text(FONTS_README)
    assert "/fonts/" in text
    assert "woff2를 화면 정적 파일 폴더에 따로 넣습니다" not in text


def test_fonts_live_in_one_place_only():
    stray = [os.path.relpath(p, ROOT) for p in static_files(FONT_EXT)]
    assert stray == [], "글꼴은 plantimg/fonts 한 곳에만 둡니다: %r" % stray
