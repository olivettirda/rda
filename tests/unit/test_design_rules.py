"""docs/DESIGN.md 8장 '자동 점검'과 2.1 '토큰': 색 값은 토큰 파일과 그림용 색 상수 파일에만 둡니다.

검사 대상
    plantimg/ 와 tools/ 아래의 .py .css .html .js .json 파일(하위 폴더 포함).
    제외: plantimg/colors.py(그림·QA 그림 코드용 색 상수 파일 하나)와 이름이 tokens.css 인 파일 하나(화면용 토큰 파일.
    화면을 만들 때 생깁니다. 둘 이상이면 그것도 실패입니다).

실패 조건
    1) 색 값: '#' 뒤 16진 6자리(#RRGGBB, 대소문자 무관), CSS 색 함수 rgb( rgba( hsl( hsla((DESIGN 8장에 적힌 대로
       소문자). 파이썬 이름 안의 'rgb(' (예: _check_rgb(, _linear_to_srgb()는 색 값이 아니므로, 앞에 영문자·숫자·밑줄이
       붙지 않은 것만 셉니다. 설명 글의 'RGB(' (예: 'uint8 RGB(새 배열)')는 대문자라 세지 않습니다.
    2) linear-gradient, radial-gradient, text-shadow(그라데이션·글자 그림자 금지, DESIGN 1장).
    3) plantimg/qa.py 에 0~255 정수 세 개로 된 튜플·목록 리터럴(예: (255, 230, 0))이 있으면 실패. 색을 숫자 튜플로
       직접 써서 1) 의 글자 검사를 피하는 것을 막습니다. QA 그림의 색은 plantimg.colors 에서 가져와야 합니다.

대상 밖
    tools/ 의 합성 시범 영상 장면을 칠하는 물감 색(예: 낟알 (196, 160, 104), 배경 (10, 10, 12) 튜플)은 그림 위에 그리는
    표시 색이 아니라 '사진'(그림의 재료)입니다(DESIGN 8장 2번 '사진 ... 제외'). 그래서 튜플 검사 3) 은 plantimg/qa.py
    에만 합니다. tests/ 아래 파일도 대상 밖입니다(기대값으로 색을 적어야 하므로).
"""

import ast
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCAN_DIRS = ("plantimg", "tools")
SCAN_EXT = (".py", ".css", ".html", ".js", ".json")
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
]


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


def test_scan_covers_the_code():
    files, _ = scanned_files()
    assert os.path.join("plantimg", "qa.py") in files
    assert os.path.join("tools", "phase3_qa.py") in files
    assert COLOR_FILE not in files
    assert os.path.isfile(os.path.join(ROOT, COLOR_FILE))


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
