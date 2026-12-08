"""docs/DESIGN.md 8장 '자동 점검'과 2.1 '토큰': 색 값은 토큰 파일과 그림용 색 상수 파일에만 둡니다.

검사 대상
    plantimg/ 와 tools/ 아래의 SCAN_EXT 파일(하위 폴더 포함): .py, 화면·그림 글(.css .qss .scss .sass .less .html .htm
    .svg .js .mjs .cjs .ts .jsx .tsx .vue .ui), .json.
    제외: plantimg/colors.py(그림·QA 그림 코드용 색 상수 파일 하나)와 이름이 tokens.css 인 파일 하나(화면용 토큰 파일.
    화면을 만들 때 생깁니다. 둘 이상이면 그것도 실패입니다).

실패 조건
    1) 색 값(모든 파일, 줄 전체): '#' 뒤 16진 6자리(#RRGGBB. 8자리 #RRGGBBAA 도 앞 6자리에서 걸림, 대소문자 무관),
       CSS 색 함수 rgb( rgba( hsl( hsla((소문자). 파이썬 이름 안의 'rgb(' (예: _check_rgb(, _linear_to_srgb()는 색 값이
       아니므로, 앞에 영문자·숫자·밑줄이 붙지 않은 것만 셉니다.
    1-1) 화면·그림 글(STYLE_EXT: CSS·QSS·HTML·SVG·JS 등): 위에 더해 대문자·섞인 꼴 RGB( RGBA( HSL( HSLA(,
       '#RGB'·'#RGBA'(3·4자리), '#RRGGBBAA'(8자리). HTML 의 숫자 문자 참조('&#123;')와 단어에 붙은 '#' 은 세지 않습니다.
    1-2) 파이썬(.py)은 주석과 헷갈리지 않게 tokenize 로 나눠 봅니다.
       - 문자열 리터럴(f-문자열의 글 조각 포함) 안의 '#RGB'·'#RGBA'·'#RRGGBBAA', 그리고 대소문자와 상관없이 숫자 인자가
         붙은 RGB( RGBA( HSL( HSLA((예: Qt 스타일 글 "color: RGB(255, 0, 0)"). 설명 글의 'uint8 RGB(새 배열)' 처럼 뒤에
         숫자가 오지 않는 것은 세지 않습니다. 주석의 '#12' 같은 것은 문자열이 아니라 보지 않습니다.
       - 정수 리터럴 가운데 16진 6자리(0xRRGGBB, 밑줄은 빼고 셈). 0xFFFFFFFF(8자리)·0xAC00(4자리)은 색이 아닙니다.
    2) linear-gradient, radial-gradient, conic-gradient(repeating- 포함), text-shadow, QSS 의 qlineargradient(
       qradialgradient( qconicalgradient(, -webkit-gradient(, SVG 의 <linearGradient> <radialGradient>(그라데이션·글자
       그림자 금지, DESIGN 1장).
    3) plantimg/qa.py 에 0~255 정수 세 개로 된 튜플·목록 리터럴(예: (255, 230, 0))이 있으면 실패(rgb_number_literals,
       예외 없음). 색을 숫자 튜플로 직접 써서 1) 의 글자 검사를 피하는 것을 막습니다.
    4) plantimg/ 의 모든 .py(하위 폴더 포함, colors.py 제외)에 숫자로 쓴 색이 있으면 실패(colour_number_literals).
       색 후보: 0~255 정수 상수(True·False 제외)만 3개나 4개 든 튜플·목록 리터럴, 그리고 이름에 color·colour·rgb 가
       든 함수에 0~255 정수 상수만 3·4개 넘긴 호출(예: QColor(255, 200, 0)).
       색이 아닌 것으로 보는 자리(모양·커널·값 모음 등. 아래 말고는 모두 색으로 봅니다):
         가) in·not in 의 오른쪽(값 모음 검사. 예: if t in (1, 3, 4))
         나) for 문·컴프리헨션이 도는 대상(예: for i in (1, 3, 5))
         다) 첨자 안(예: a[(0, 1, 2)])
         라) 배열 모양·축 자리: 이름이 SHAPE_FUNCS(zeros, ones, empty, full, reshape, resize, broadcast_to, tile,
             transpose, ndarray, getStructuringElement)인 함수의 위치 인자, 또는 SHAPE_KEYWORDS(shape, size, dsize, ksize,
             newshape, axes, axis, reps) 키워드의 값(예: np.zeros((3, 3, 3)))
         마) 값이 모두 0 인 것(개수의 처음 값 [0, 0, 0], dict.get 의 기본값, return 0, 0, 0)은 색이 아닌 것으로 봅니다.
             다만 이름·속성에 바로 넣을 때(BLACK = (0, 0, 0)), 이름에 COLOUR_HINTS(color·colour·fill·outline·stroke·bg·fg
             ·background·foreground) 가 든 키워드의 값일 때, 이름에 DRAW_HINTS(draw·line·rect·circle·ellipse·poly·text·
             fill·paint·color·colour·rgb)가 든 함수의 인자일 때는 검정으로 보고 셉니다.
         바) 리터럴이 걸친 줄 끝에 '# 색 아님' 주석을 단 것(위 규칙으로 가릴 수 없는 커널 행 등에 쓰는 명시적 예외.
             2026-12-08 저장소에는 하나도 없습니다. 남용하지 마십시오. test_no_colour_exemption_markers_now 가 셉니다).

대상 밖
    tools/ 의 합성 시범 영상 장면을 칠하는 물감 색(예: 낟알 (196, 160, 104), 배경 (10, 10, 12) 튜플)은 그림 위에 그리는
    표시 색이 아니라 '사진'(그림의 재료)입니다(DESIGN 8장 2번 '사진 ... 제외'). 그래서 숫자 튜플 검사 3)·4) 는
    plantimg/ 에만 합니다. tests/ 아래 파일도 대상 밖입니다(기대값으로 색을 적어야 하므로).
    알려진 빈틈: 변수와 섞은 튜플((255, 200, v)), 0~1 실수 색((1.0, 0.8, 0.0)), CSS 색 이름(red, yellow)은 보지 않습니다.
"""

import ast
import io
import os
import re
import tokenize

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCAN_DIRS = ("plantimg", "tools")
STYLE_EXT = (".css", ".qss", ".scss", ".sass", ".less", ".html", ".htm", ".svg", ".js", ".mjs", ".cjs", ".ts",
             ".jsx", ".tsx", ".vue", ".ui")
SCAN_EXT = (".py", ".json") + STYLE_EXT
COLOR_FILE = os.path.join("plantimg", "colors.py")
TOKEN_CSS = "tokens.css"

COLOR_PATTERNS = [
    ("#RRGGBB", re.compile(r"#[0-9A-Fa-f]{6}")),
    ("rgb(", re.compile(r"(?<![A-Za-z0-9_])rgb\(")),
    ("rgba(", re.compile(r"(?<![A-Za-z0-9_])rgba\(")),
    ("hsl(", re.compile(r"(?<![A-Za-z0-9_])hsla?\(")),
]
STYLE_PATTERNS = [
    ("linear-gradient", re.compile(r"linear-gradient", re.IGNORECASE)),
    ("radial-gradient", re.compile(r"radial-gradient", re.IGNORECASE)),
    ("text-shadow", re.compile(r"text-shadow", re.IGNORECASE)),
    ("conic-gradient", re.compile(r"conic-gradient", re.IGNORECASE)),
    ("qgradient(", re.compile(r"q(?:linear|radial|conical)gradient\(", re.IGNORECASE)),
    ("-webkit-gradient(", re.compile(r"-webkit-gradient\(", re.IGNORECASE)),
    ("<svgGradient", re.compile(r"<(?:linear|radial)Gradient\b", re.IGNORECASE)),
]

# 1-1) 화면·그림 글(STYLE_EXT)에만 더 보는 꼴
SHORT_HEX = re.compile(r"(?<![&\w])#(?:[0-9A-Fa-f]{3,4}|[0-9A-Fa-f]{8})(?![0-9A-Za-z_-])")
STYLE_COLOR_PATTERNS = [
    ("#RGB/#RGBA/#RRGGBBAA", SHORT_HEX),
    ("RGB(/HSL( 대소문자", re.compile(r"(?<![A-Za-z0-9_-])(?:rgba?|hsla?)\(", re.IGNORECASE)),
]
# 1-2) 파이썬 문자열 리터럴 안과 정수 리터럴
PY_STRING_PATTERNS = [
    ("#RGB/#RGBA/#RRGGBBAA(문자열)", SHORT_HEX),
    ("RGB(/HSL( 숫자 인자(문자열)", re.compile(r"(?<![A-Za-z0-9_])(?:rgba?|hsla?)\(\s*[-+.\d%]", re.IGNORECASE)),
]
PY_HEX_INT = re.compile(r"0[xX](?:_?[0-9A-Fa-f]){6}")
NOT_COLOUR_MARK = "색 아님"

# 4) 숫자 튜플 검사의 예외 규칙에 쓰는 이름
SHAPE_FUNCS = {"zeros", "ones", "empty", "full", "reshape", "resize", "broadcast_to", "tile", "transpose", "ndarray",
               "getStructuringElement"}
SHAPE_KEYWORDS = {"shape", "size", "dsize", "ksize", "newshape", "axes", "axis", "reps"}
COLOUR_HINTS = ("color", "colour", "fill", "outline", "stroke", "bg", "fg", "background", "foreground")
DRAW_HINTS = ("draw", "line", "rect", "circle", "ellipse", "poly", "text", "fill", "paint", "color", "colour", "rgb")


def scanned_files(root=ROOT):
    """검사할 파일의 저장소 기준 경로(정렬)와 tokens.css 경로 목록."""
    files, tokens = [], []
    for d in SCAN_DIRS:
        base = os.path.join(root, d)
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [n for n in dirnames if n != "__pycache__"]
            for name in filenames:
                rel = os.path.relpath(os.path.join(dirpath, name), root)
                if name == TOKEN_CSS:
                    tokens.append(rel)
                    continue
                if rel == COLOR_FILE or not name.lower().endswith(SCAN_EXT):
                    continue
                files.append(rel)
    return sorted(files), sorted(tokens)


def find(patterns, root=ROOT):
    """[(경로:줄, 무엇, 줄 글)] 걸린 곳 목록."""
    hits = []
    for rel in scanned_files(root)[0]:
        with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as f:
            for no, line in enumerate(f, start=1):
                for what, pat in patterns:
                    if pat.search(line):
                        hits.append(("%s:%d" % (rel, no), what, line.strip()[:120]))
    return hits


def rgb_number_literals(path):
    """파이썬 파일에서 0~255 정수 세 개로 된 튜플·목록 리터럴: [(줄, 값)]."""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=path)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Tuple, ast.List)) and len(node.elts) == 3:
            vals = []
            for e in node.elts:
                if isinstance(e, ast.Constant) and type(e.value) is int and 0 <= e.value <= 255:
                    vals.append(e.value)
            if len(vals) == 3:
                found.append((node.lineno, tuple(vals)))
    return found


# ---------------------------------------------------------------------------
# 넓힌 점검(독립 검증 QA-7): 화면·그림 글의 대소문자·짧은 16진, 파이썬 문자열·정수, plantimg 전체의 숫자 색
# ---------------------------------------------------------------------------

_TEXT_TOKENS = {tokenize.STRING} | {getattr(tokenize, n) for n in ("FSTRING_MIDDLE", "TSTRING_MIDDLE")
                                    if hasattr(tokenize, n)}


def _tokens(src):
    return list(tokenize.tokenize(io.BytesIO(src.encode("utf-8")).readline))


def _marked_lines(tokens):
    """'# 색 아님' 주석이 달린 줄 번호."""
    return {t.start[0] for t in tokens if t.type == tokenize.COMMENT and NOT_COLOUR_MARK in t.string}


def style_hits(root=ROOT):
    """1-1) 화면·그림 글(STYLE_EXT)의 대소문자 색 함수와 3·4·8자리 16진: [(경로:줄, 무엇, 줄 글)]."""
    hits = []
    for rel in scanned_files(root)[0]:
        if not rel.lower().endswith(STYLE_EXT):
            continue
        with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as f:
            for no, line in enumerate(f, start=1):
                for what, pat in STYLE_COLOR_PATTERNS:
                    if pat.search(line):
                        hits.append(("%s:%d" % (rel, no), what, line.strip()[:120]))
    return hits


def python_token_hits(path):
    """1-2) 파이썬 파일의 문자열 리터럴 안 색 글자와 16진 6자리 정수: [(줄, 무엇, 걸린 글)].

    16진 6자리 정수는 그 줄에 '# 색 아님' 주석이 있으면 세지 않습니다(24비트 마스크 등). 문자열은 예외가 없습니다.
    """
    with open(path, encoding="utf-8") as f:
        toks = _tokens(f.read())
    marked = _marked_lines(toks)
    hits = []
    for t in toks:
        if t.type in _TEXT_TOKENS:
            for what, pat in PY_STRING_PATTERNS:
                m = pat.search(t.string)
                if m:
                    hits.append((t.start[0] + t.string[:m.start()].count("\n"), what, m.group(0)))
        elif t.type == tokenize.NUMBER and PY_HEX_INT.fullmatch(t.string) and t.start[0] not in marked:
            hits.append((t.start[0], "0xRRGGBB", t.string))
    return hits


def _call_name(func):
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def _byte_ints(nodes):
    """모두 0~255 정수 상수(True·False 제외)이면 그 값 튜플, 아니면 None."""
    vals = []
    for e in nodes:
        if not (isinstance(e, ast.Constant) and type(e.value) is int and 0 <= e.value <= 255):
            return None
        vals.append(e.value)
    return tuple(vals)


def _not_colour_place(node, vals, parent):
    """색이 아닌 자리(이 파일 첫머리 4) 의 가~마)이면 True."""
    p = parent.get(node)
    if isinstance(p, ast.Compare) and any(c is node and isinstance(op, (ast.In, ast.NotIn))
                                          for op, c in zip(p.ops, p.comparators)):
        return True                                                     # 가) 값 모음 검사
    if isinstance(p, (ast.For, ast.AsyncFor, ast.comprehension)) and p.iter is node:
        return True                                                     # 나) 도는 대상
    if isinstance(p, ast.Subscript) and p.slice is node:
        return True                                                     # 다) 첨자
    if isinstance(p, ast.Call) and any(a is node for a in p.args) and _call_name(p.func) in SHAPE_FUNCS:
        return True                                                     # 라) 모양 인자
    if isinstance(p, ast.keyword) and p.arg in SHAPE_KEYWORDS:
        return True
    if all(v == 0 for v in vals):                                       # 마) 모두 0
        top, up = node, p
        while isinstance(up, (ast.Tuple, ast.List, ast.Set, ast.Dict)):  # 색 목록·dict 안의 (0, 0, 0) 도 봅니다
            top, up = up, parent.get(up)
        if isinstance(up, (ast.Assign, ast.AnnAssign)) and up.value is top:
            return False
        if isinstance(up, ast.keyword):
            if up.arg and any(h in up.arg.lower() for h in COLOUR_HINTS):
                return False
            up = parent.get(up)
        if isinstance(up, ast.Call) and any(h in _call_name(up.func).lower() for h in DRAW_HINTS):
            return False
        return True
    return False


def colour_number_literals(path):
    """4) 파이썬 파일에서 숫자로 쓴 색: [(줄, 값)]. 규칙은 이 파일 첫머리 4) 에 있습니다."""
    with open(path, encoding="utf-8") as f:
        src = f.read()
    tree = ast.parse(src, filename=path)
    marked = _marked_lines(_tokens(src))
    parent = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parent[child] = node
    found = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Tuple, ast.List)) and len(node.elts) in (3, 4):
            vals = _byte_ints(node.elts)
            if vals is None or _not_colour_place(node, vals, parent):
                continue
        elif (isinstance(node, ast.Call) and len(node.args) in (3, 4)
              and any(h in _call_name(node.func).lower() for h in ("color", "colour", "rgb"))):
            vals = _byte_ints(node.args)
            if vals is None:
                continue
        else:
            continue
        if any(n in marked for n in range(node.lineno, (node.end_lineno or node.lineno) + 1)):
            continue                                                    # 바) '# 색 아님'
        found.append((node.lineno, vals))
    return sorted(found)


def plantimg_modules(root=ROOT):
    """숫자 색 검사 4) 의 대상: plantimg/ 아래 모든 .py(하위 폴더 포함, colors.py 제외)."""
    out = []
    for dirpath, dirnames, filenames in os.walk(os.path.join(root, "plantimg")):
        dirnames[:] = [n for n in dirnames if n != "__pycache__"]
        for name in filenames:
            rel = os.path.relpath(os.path.join(dirpath, name), root)
            if name.endswith(".py") and rel != COLOR_FILE:
                out.append(rel)
    return sorted(out)


def all_widened_hits(root=ROOT):
    """1-1)·1-2)·4) 를 모두 본 결과: [(경로:줄, 무엇, 글)]."""
    hits = list(style_hits(root))
    for rel in scanned_files(root)[0]:
        if rel.endswith(".py"):
            hits += [("%s:%d" % (rel, no), what, text) for no, what, text in python_token_hits(os.path.join(root, rel))]
    for rel in plantimg_modules(root):
        hits += [("%s:%d" % (rel, no), "숫자 색", str(v)) for no, v in colour_number_literals(os.path.join(root, rel))]
    return hits


def test_scan_covers_the_code():
    files, _ = scanned_files()
    assert os.path.join("plantimg", "qa.py") in files
    assert os.path.join("tools", "phase3_qa.py") in files
    assert COLOR_FILE not in files
    assert os.path.isfile(os.path.join(ROOT, COLOR_FILE))
    # 화면·그림 글은 CSS·HTML·JS 말고도 QSS(Qt)·SVG 등을 봅니다(독립 검증 QA-7).
    assert {".css", ".qss", ".html", ".svg", ".js", ".json", ".py"} <= set(SCAN_EXT)
    mods = plantimg_modules()
    assert os.path.join("plantimg", "pipeline.py") in mods and os.path.join("plantimg", "qa.py") in mods
    assert COLOR_FILE not in mods


def test_at_most_one_token_css():
    _, tokens = scanned_files()
    assert len(tokens) <= 1, tokens


def test_no_color_values_outside_token_files():
    hits = find(COLOR_PATTERNS)
    assert hits == [], "색 값은 plantimg/colors.py 나 tokens.css 에만 둡니다:\n" + "\n".join(
        "%s [%s] %s" % h for h in hits)


def test_no_gradient_or_text_shadow():
    hits = find(STYLE_PATTERNS)
    assert hits == [], "\n".join("%s [%s] %s" % h for h in hits)


def test_patterns_catch_what_they_should_and_skip_python_names():
    def hit(text):
        return [what for what, pat in COLOR_PATTERNS + STYLE_PATTERNS if pat.search(text)]
    assert hit("color: #1E6EF4;") == ["#RRGGBB"]
    assert hit("fill: rgba(0, 0, 0, 0.6)") == ["rgba("]
    assert hit("x = rgb(1, 2, 3)") == ["rgb("] and hit("uint8 RGB(새 배열)") == []
    assert hit("hsl(10, 20%, 30%)") == ["hsl("]
    assert hit("background: linear-gradient(red, blue)") == ["linear-gradient"]
    assert hit("text-shadow: 0 1px 0 black") == ["text-shadow"]
    assert hit("_check_rgb(rgb)") == [] and hit("_linear_to_srgb(lin)") == [] and hit("# 주석 #12") == []


def test_qa_has_no_rgb_number_tuples():
    found = rgb_number_literals(os.path.join(ROOT, "plantimg", "qa.py"))
    assert found == [], "plantimg/qa.py 에 숫자로 쓴 (R, G, B) 가 있습니다. plantimg.colors 의 이름을 쓰십시오: %r" % (
        found,)


def test_literal_check_finds_colour_tuples(tmp_path):
    src = "A = (255, 230, 0)\nB = [0, 0, 0]\nC = (1, 2)\nD = (True, 0, 0)\nE = (0, 300, 0)\nF = (-1, 0, 0)\n"
    path = tmp_path / "sample.py"
    path.write_text(src, encoding="utf-8")
    assert rgb_number_literals(str(path)) == [(1, (255, 230, 0)), (2, (0, 0, 0))]


def test_qa_colours_come_from_colors_module():
    from plantimg import colors, qa
    assert qa.HALO_COLOR == colors.PHOTO_OUTLINE_OUTER == (0, 0, 0)
    assert qa.TEXT_COLOR == qa.BANNER_COLOR == qa.SUSPECT_COLOR == colors.PHOTO_LABEL_TEXT == (255, 255, 255)
    assert set(qa.OUTLINE_COLORS.values()) == {colors.PHOTO_OUTLINE}
    assert qa.EXCLUDED_COLOR == colors.PHOTO_DASH_LIGHT
    assert qa.LABEL_BG_COLOR == colors.PHOTO_LABEL_BG and qa.LABEL_BG_ALPHA == colors.PHOTO_LABEL_BG_ALPHA == 0.60
    assert qa.CATEGORY_PALETTE == ()
    assert qa.MIN_FONT_PX == colors.PHOTO_LABEL_FONT_PX == 11


def design_tokens():
    """docs/DESIGN.md 2.1 의 CSS 블록에서 밝은·어두운 화면 토큰(#RRGGBB 만)을 읽습니다."""
    with open(os.path.join(ROOT, "docs", "DESIGN.md"), encoding="utf-8") as f:
        text = f.read()
    block = re.search(r"```css\n(.*?)```", text, re.S).group(1)
    light, dark = block.split("@media", 1)
    pat = re.compile(r"--([a-z-]+):\s*(#[0-9A-Fa-f]{6})")
    return ({k.replace("-", "_"): v.upper() for k, v in pat.findall(light)},
            {k.replace("-", "_"): v.upper() for k, v in pat.findall(dark)}), text


def test_colors_module_matches_design_md():
    from plantimg import colors
    (light, dark), text = design_tokens()
    assert len(light) == 17 and len(dark) == 17
    for name, value in light.items():
        assert colors.LIGHT[name].upper() == value, name
    for name, value in dark.items():
        assert colors.DARK[name].upper() == value, name
    assert colors.ACCENT == "#017F97" and colors.hex_to_rgb(colors.ACCENT) == (1, 127, 151)
    assert colors.SHADOW_FLOAT == "0 8px 30px rgba(0, 0, 0, 0.12)" and colors.SHADOW_FLOAT in text
    # 9장 계열 색: 틸블루 단계 순서와 회색
    assert colors.CHART_SERIES == ("#017F97", "#00A1B8", "#54B7C6", "#8DCCD3")
    assert " → ".join("`%s`" % c for c in colors.CHART_SERIES) in text
    assert colors.CHART_GRAY == "#8E8E93"
    # 2.4 사진 위 표시
    assert colors.PHOTO_OUTLINE_PX == 2 * colors.PHOTO_OUTLINE_OUTER_PX
    assert colors.PHOTO_SELECTED == (1, 127, 151) and colors.PHOTO_SELECTED_PX == 3
    assert colors.PHOTO_REGION_FILL_ALPHA == 0.35 and colors.PHOTO_LABEL_BG_ALPHA == 0.60


# ---------------------------------------------------------------------------
# 넓힌 점검의 시험(독립 검증 QA-7)
# ---------------------------------------------------------------------------

def test_no_widened_colour_hits_in_repository():
    hits = all_widened_hits()
    assert hits == [], "색 값은 plantimg/colors.py 나 tokens.css 에만 둡니다:\n" + "\n".join("%s [%s] %s" % h for h in hits)


def test_no_colour_exemption_markers_now():
    # '# 색 아님' 은 규칙으로 가릴 수 없는 것에만 씁니다. 2026-12-08 저장소에는 하나도 없습니다. 하나를 더할 때는
    # 이 목록에 그 자리와 까닭을 적어 검토받으십시오.
    allowed = []
    marks = []
    for rel in scanned_files()[0]:
        if rel.endswith(".py"):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                marks += ["%s:%d" % (rel, n) for n in sorted(_marked_lines(_tokens(f.read())))]
    assert marks == allowed


def _fake_root(tmp_path, files):
    for rel, text in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (tmp_path / "plantimg").mkdir(exist_ok=True)
    (tmp_path / "tools").mkdir(exist_ok=True)
    return str(tmp_path)


def _all_hits(root):
    return (find(COLOR_PATTERNS, root) + find(STYLE_PATTERNS, root) + all_widened_hits(root))


# (파일, 글, 걸려야 하는 '무엇') — 지난 검증(QA-7)에서 놓친 것과 같은 꼴의 위반
VIOLATIONS = [
    ("plantimg/ui.css", "a{color:RGB(255,0,0)}", "RGB(/HSL( 대소문자"),
    ("plantimg/ui.css", "a{color:RGBA(0,0,0,.5)}", "RGB(/HSL( 대소문자"),
    ("plantimg/ui.css", "a{color:HSL(10,20%,30%)}", "RGB(/HSL( 대소문자"),
    ("plantimg/ui.css", "a{color:HSLA(10,20%,30%,.5)}", "RGB(/HSL( 대소문자"),
    ("plantimg/ui.html", "<p style='color:Rgb(1,2,3)'>x</p>", "RGB(/HSL( 대소문자"),
    ("plantimg/ui.js", "ctx.fillStyle = 'RGBA(255, 200, 0, 0.5)';", "RGB(/HSL( 대소문자"),
    ("plantimg/ui.css", "a{color:#FC0}", "#RGB/#RGBA/#RRGGBBAA"),
    ("plantimg/ui.css", "a{color:#fc08}", "#RGB/#RGBA/#RRGGBBAA"),
    ("plantimg/ui.css", "a{color:#FFCC0080}", "#RRGGBB"),
    ("plantimg/ui.css", "a{color:#FFCC0080}", "#RGB/#RGBA/#RRGGBBAA"),
    ("plantimg/app.qss", "QLabel{color:#FFCC00}", "#RRGGBB"),
    ("plantimg/app.qss", "QLabel{color:#FC0}", "#RGB/#RGBA/#RRGGBBAA"),
    ("plantimg/app.qss", "QWidget{background: qlineargradient(x1:0, y1:0, x2:1, y2:1)}", "qgradient("),
    ("plantimg/x.svg", '<svg><rect fill="#FFCC00"/></svg>', "#RRGGBB"),
    ("plantimg/x.svg", '<svg><rect fill="#FC0"/></svg>', "#RGB/#RGBA/#RRGGBBAA"),
    ("plantimg/x.svg", "<svg><linearGradient id='g'/></svg>", "<svgGradient"),
    ("plantimg/ui.html", "<div style='background:conic-gradient(red, blue)'></div>", "conic-gradient"),
    ("plantimg/qa_extra.py", 'S = "conic-gradient(red, blue)"\n', "conic-gradient"),
    ("plantimg/qa_extra.py", 'S = "repeating-conic-gradient(red, blue)"\n', "conic-gradient"),
    ("plantimg/qa_extra.py", 'WARN = "#FC0"\n', "#RGB/#RGBA/#RRGGBBAA(문자열)"),
    ("plantimg/qa_extra.py", 'WARN = "#FFCC0080"\n', "#RRGGBB"),
    ("plantimg/qa_extra.py", 'x = 1\nWARN = f"color: #FC0 {x}"\n', "#RGB/#RGBA/#RRGGBBAA(문자열)"),
    ("plantimg/qa_extra.py", 'S = "QLabel { color: RGB(255, 0, 0) }"\n', "RGB(/HSL( 숫자 인자(문자열)"),
    ("tools/x.py", 'S = """\n설명\nfill: HSLA(10, 20%, 30%, 0.5)\n"""\n', "RGB(/HSL( 숫자 인자(문자열)"),
    ("plantimg/qa_extra.py", "WARN = 0xFFC800\n", "0xRRGGBB"),
    ("tools/x.py", "WARN = 0xff_c8_00\n", "0xRRGGBB"),
    ("plantimg/overlay.py", "WARN = (255, 200, 0)\n", "숫자 색"),
    ("plantimg/overlay.py", "WARN = [255, 200, 0, 128]\n", "숫자 색"),
    ("plantimg/overlay.py", "import numpy as np\nWARN = np.array([255, 200, 0])\n", "숫자 색"),
    ("plantimg/overlay.py", "PALETTE = ((0, 0, 0), (255, 255, 255))\n", "숫자 색"),
    ("plantimg/overlay.py", "BLACK = (0, 0, 0)\n", "숫자 색"),
    ("plantimg/overlay.py", "import cv2\ncv2.putText(None, 'x', (5, 5), 0, 1, (0, 0, 0))\n", "숫자 색"),
    ("plantimg/overlay.py", "def f(draw):\n    draw.rectangle([0, 0, 9, 9], outline=(0, 0, 0))\n", "숫자 색"),
    ("plantimg/overlay.py", "def f(QColor):\n    return QColor(255, 200, 0)\n", "숫자 색"),
    ("plantimg/overlay.py", "def warn_colour():\n    return (255, 200, 0)\n", "숫자 색"),
    ("plantimg/sub/draw.py", "WARN = (255, 200, 0)\n", "숫자 색"),
]


@pytest.mark.parametrize("rel, text, what", VIOLATIONS)
def test_widened_checks_catch_each_violation(tmp_path, rel, text, what):
    root = _fake_root(tmp_path, {rel: text})
    got = [h for h in _all_hits(root) if h[0].startswith(os.path.normpath(rel))]
    assert what in [h[1] for h in got], got


# 색이 아닌 것(걸리면 안 됨): 지금 저장소에 있는 꼴과 흔한 모양·커널·값 모음
NOT_COLOURS = {
    "plantimg/ok.py": (
        '"""설명: uint8 RGB(새 배열), 번호 #12, 범주 이름 \'#1\'."""\n'
        "import numpy as np\n"
        "import cv2\n"
        "# 주석 #FC0 은 주석이라 보지 않습니다\n"
        "def f(t, marker, entry, d, k, targets, a):\n"
        "    if t in (1, 3, 4) or marker not in (0x00, 0x01, 0xD8):\n"
        "        pass\n"
        "    for i in (1, 3, 5):\n"
        "        pass\n"
        "    x = [v for v in (2, 4, 6)]\n"
        "    z = np.zeros((3, 3, 3), np.uint8)\n"
        "    o = np.ones(shape=(5, 5, 3))\n"
        "    w = np.transpose(a, (2, 0, 1))\n"
        "    s = a[(0, 1, 2)]\n"
        "    by_cat = {k: [0, 0, 0] for k in targets}\n"
        "    n = d.get(k, (0, 0, 0))\n"
        "    K = np.array([[1, 2, 1], [2, 4, 2], [1, 2, 1]])  # 색 아님\n"
        "    m = 0xFFFFFFFF & 0xAC00\n"
        "    mask = 0xFFFFFF  # 색 아님\n"
        "    return 0, 0, 0\n"
    ),
    "plantimg/ok.html": "<p>&#123; &#160;</p><a href='#top'>위로</a>\n",
    "plantimg/ok.css": "a{color:var(--accent)} .x{margin:0 0 0 0}\n",
}


def test_widened_checks_skip_non_colours(tmp_path):
    root = _fake_root(tmp_path, NOT_COLOURS)
    assert _all_hits(root) == []
