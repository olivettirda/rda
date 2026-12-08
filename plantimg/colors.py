"""그림·QA 그림을 그리는 코드용 색 상수 파일(docs/DESIGN.md 2.1 '토큰').

docs/DESIGN.md 2.1 에 따라 저장소에서 색 값은 두 곳에만 둡니다.
- 화면용 토큰 파일 하나(CSS, 이름 tokens.css. 화면을 만들 때 생깁니다)
- 그림·QA 그림을 그리는 코드용 색 상수 파일 하나(이 파일)
다른 파일에는 색 값(#RRGGBB, rgb(), rgba(), hsl())을 직접 쓰지 않고 이 파일의 이름을 가져다 씁니다.
tests/unit/test_design_rules.py 가 이 약속을 자동으로 점검합니다(DESIGN.md 8장 '자동 점검').

담은 것
- DESIGN.md 2.1 토큰: 밝은 화면(LIGHT)과 어두운 화면(DARK)의 값. 이름은 CSS 토큰 이름을 파이썬식으로 바꾼 것입니다
  (--bg-secondary → bg_secondary). 밝은 화면 값은 대문자 이름(BG_SECONDARY 등)으로도 둡니다.
- DESIGN.md 9장 그림·차트의 계열 색: 틸블루 단계(CHART_SERIES), 회색(CHART_GRAY) 등.
- DESIGN.md 2.4 사진 위에 그리는 표시(영상 분석 화면·QA 그림 공통): 흰·검 2중 윤곽, 틸블루 선택선, 부분 영역
  35 % 채움, 번호 알약(검정 60 %). 그리는 코드가 쓰기 쉽게 (R, G, B) 정수 튜플로 둡니다.
- 그리는 색이 아닌 판정용 색: BACKDROP_EXAMPLE_COLORS(흐린 테두리 경고의 권고에 '예: 색'으로 들 배경 후보의
  가상 표본색. plantimg.pipeline.BACKDROP_EXAMPLES 가 이 값을 씁니다). 그림·화면에 칠하지 않습니다. 색 값을 이 파일
  하나에 모으는 약속(DESIGN.md 2.1, 8장 자동 점검)에 따라 여기에 둡니다.

값은 '#RRGGBB' 문자열(토큰·차트)과 (R, G, B) 튜플(사진 위 표시)로 둡니다. 서로 바꿀 때는 hex_to_rgb 를 씁니다.
색을 바꿀 때는 DESIGN.md 를 먼저 고치고, 이 파일과 tokens.css 를 함께 고칩니다.
"""

__all__ = [
    "LIGHT",
    "DARK",
    "TOKENS",
    "hex_to_rgb",
    "BG",
    "BG_SECONDARY",
    "BG_TERTIARY",
    "BG_RAISED",
    "SEPARATOR",
    "HAIRLINE",
    "BAND",
    "ON_BAND",
    "TEXT",
    "TEXT_SECONDARY",
    "TEXT_TERTIARY",
    "ACCENT",
    "ACCENT_FILL",
    "ACCENT_PRESSED",
    "ACCENT_TINT",
    "ON_ACCENT",
    "DANGER",
    "SHADOW_FLOAT",
    "CHART_SERIES",
    "CHART_GRAY",
    "CHART_GRID",
    "CHART_AXIS",
    "CHART_BLACK",
    "CHART_WHITE",
    "CHART_NEEDS_OUTLINE",
    "PHOTO_WHITE",
    "PHOTO_BLACK",
    "PHOTO_OUTLINE",
    "PHOTO_OUTLINE_OUTER",
    "PHOTO_OUTLINE_PX",
    "PHOTO_OUTLINE_OUTER_PX",
    "PHOTO_SELECTED",
    "PHOTO_SELECTED_PX",
    "PHOTO_SELECTED_OUTER",
    "PHOTO_SELECTED_OUTER_PX",
    "PHOTO_REGION_FILL",
    "PHOTO_REGION_FILL_ALPHA",
    "PHOTO_REGION_LINE",
    "PHOTO_REGION_LINE_PX",
    "PHOTO_DASH_LIGHT",
    "PHOTO_DASH_DARK",
    "PHOTO_LABEL_TEXT",
    "PHOTO_LABEL_BG",
    "PHOTO_LABEL_BG_ALPHA",
    "PHOTO_LABEL_FONT_PX",
    "PHOTO_LABEL_FONT_WEIGHT",
    "BACKDROP_EXAMPLE_COLORS",
]


def hex_to_rgb(value):
    """'#RRGGBB' 문자열을 (R, G, B) 정수 튜플로 바꿉니다. 다른 꼴이면 ValueError 입니다."""
    if not isinstance(value, str) or len(value) != 7 or value[0] != "#":
        raise ValueError("색 값은 '#RRGGBB' 꼴의 문자열이어야 합니다. 받은 값: %r" % (value,))
    try:
        return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))
    except ValueError:
        raise ValueError("색 값의 16진 숫자를 읽지 못했습니다. '#RRGGBB' 꼴로 넣어 주십시오. 받은 값: %r"
                         % (value,)) from None


# ---------------------------------------------------------------------------
# DESIGN.md 2.1 토큰(밝은 화면 / 어두운 화면)
# ---------------------------------------------------------------------------

LIGHT = {
    # 바탕
    "bg": "#FFFFFF",
    "bg_secondary": "#F2F2F7",      # 사이드바, 표 줄무늬, 보조 버튼
    "bg_tertiary": "#E5E5EA",       # 구획 버튼 바탕
    "bg_raised": "#FFFFFF",         # 구획 버튼의 선택 칸
    "separator": "#D1D1D6",         # 구분선, 입력 테두리
    "hairline": "#E5E5EA",          # 목록 행 사이
    "band": "#1C1C1E",              # 제목 띠(쓸 때만, DESIGN 5장)
    "on_band": "#FFFFFF",
    # 글자
    "text": "#1C1C1E",
    "text_secondary": "#6C6C70",
    "text_tertiary": "#8E8E93",     # 자리표시, 비활성
    # 강조: 틸블루 하나
    "accent": "#017F97",            # 글자, 아이콘, 선, 초점 링
    "accent_fill": "#017F97",       # 채운 버튼, 켜진 토글, 진행 막대
    "accent_pressed": "#01697D",    # 채운 버튼의 호버·눌림
    "accent_tint": "#E1F0F3",       # 틸블루 12 %: 선택한 행, 파일을 끌어 올린 영역
    "on_accent": "#FFFFFF",
    # 오류
    "danger": "#DC3545",
    # 그림자(떠 있는 것에만. DESIGN 4장)
    "shadow_float": "0 8px 30px rgba(0, 0, 0, 0.12)",
}

DARK = {
    "bg": "#1C1C1E",
    "bg_secondary": "#2C2C2E",
    "bg_tertiary": "#3A3A3C",
    "bg_raised": "#636366",
    "separator": "#48484A",
    "hairline": "#3A3A3C",
    "band": "#2C2C2E",
    "on_band": "#FFFFFF",
    "text": "#FFFFFF",
    "text_secondary": "#AEAEB2",
    "text_tertiary": "#8E8E93",
    "accent": "#00A1B8",            # #017F97 은 어두운 바탕에서 글자로 쓰기에 대비가 모자람
    "accent_fill": "#017F97",       # 채운 버튼은 밝은 화면과 같은 색 + 흰 글자
    "accent_pressed": "#01697D",
    "accent_tint": "#16373D",       # #00A1B8 20 %
    "on_accent": "#FFFFFF",
    "danger": "#FF6165",
    "shadow_float": LIGHT["shadow_float"],
}

TOKENS = {"light": LIGHT, "dark": DARK}

# 밝은 화면 값(그림·차트·QA 그림은 흰 바탕이 기본이라 밝은 화면 값을 씁니다. DESIGN 9장)
BG = LIGHT["bg"]
BG_SECONDARY = LIGHT["bg_secondary"]
BG_TERTIARY = LIGHT["bg_tertiary"]
BG_RAISED = LIGHT["bg_raised"]
SEPARATOR = LIGHT["separator"]
HAIRLINE = LIGHT["hairline"]
BAND = LIGHT["band"]
ON_BAND = LIGHT["on_band"]
TEXT = LIGHT["text"]
TEXT_SECONDARY = LIGHT["text_secondary"]
TEXT_TERTIARY = LIGHT["text_tertiary"]
ACCENT = LIGHT["accent"]
ACCENT_FILL = LIGHT["accent_fill"]
ACCENT_PRESSED = LIGHT["accent_pressed"]
ACCENT_TINT = LIGHT["accent_tint"]
ON_ACCENT = LIGHT["on_accent"]
DANGER = LIGHT["danger"]
SHADOW_FLOAT = LIGHT["shadow_float"]


# ---------------------------------------------------------------------------
# DESIGN.md 9장 그림·차트
# ---------------------------------------------------------------------------

# 계열이 4개 이상이거나 순서가 있는 묶음: 틸블루 단계를 이 순서로만 씁니다(무지개·tab10 을 쓰지 않음).
# 계열 1개는 CHART_SERIES[0], 2개는 틸블루 채움 / 흰 채움 + 검은 테두리, 3개는 거기에 회색 채움.
CHART_SERIES = ("#017F97", "#00A1B8", "#54B7C6", "#8DCCD3")
CHART_GRAY = "#8E8E93"              # 흰 바탕 3.3:1(이전 그림의 #9A9FA5 는 2.7:1 이라 쓰지 않음)
CHART_GRID = "#E5E5EA"              # 격자를 쓸 때의 가는 선
CHART_AXIS = LIGHT["text_secondary"]  # 축선·눈금·축 글자
CHART_BLACK = "#000000"             # 오차 막대, 유의성 표시(ns, *, **), 그룹 문자, 흑백 모드
CHART_WHITE = "#FFFFFF"             # 흰 채움(검은 테두리와 함께)
# 흰 바탕 대비가 3:1 에 못 미쳐 0.5 pt 검은 테두리를 함께 두어야 하는 연한 단계
CHART_NEEDS_OUTLINE = ("#54B7C6", "#8DCCD3")


# ---------------------------------------------------------------------------
# DESIGN.md 2.4 사진 위에 그리는 표시(영상 분석 화면·QA 그림 공통). 값은 (R, G, B).
# 선 굵기는 화면 기준(px)입니다. 원본 해상도로 저장하는 QA 그림에서는 사진 크기에 비례해 키웁니다.
# ---------------------------------------------------------------------------

PHOTO_WHITE = hex_to_rgb("#FFFFFF")
PHOTO_BLACK = hex_to_rgb("#000000")

# 물체 윤곽: 흰 선 2 px + 바깥 검은 선 1 px(굵기 비 2 : 1)
PHOTO_OUTLINE = PHOTO_WHITE
PHOTO_OUTLINE_OUTER = PHOTO_BLACK
PHOTO_OUTLINE_PX = 2
PHOTO_OUTLINE_OUTER_PX = 1

# 선택한 물체(화면용): 틸블루 3 px + 바깥 흰 선 1 px
PHOTO_SELECTED = hex_to_rgb(LIGHT["accent"])
PHOTO_SELECTED_PX = 3
PHOTO_SELECTED_OUTER = PHOTO_WHITE
PHOTO_SELECTED_OUTER_PX = 1

# 부분 영역(배 등, 화면용): 틸블루 35 % 채움 + 틸블루 실선 1.5 px
PHOTO_REGION_FILL = hex_to_rgb(LIGHT["accent"])
PHOTO_REGION_FILL_ALPHA = 0.35
PHOTO_REGION_LINE = hex_to_rgb(LIGHT["accent"])
PHOTO_REGION_LINE_PX = 1.5

# 주의 물체(가장자리에 닿음, 붙은 물체): 흰·검 점선 윤곽(색으로 구분하지 않음)
PHOTO_DASH_LIGHT = PHOTO_WHITE
PHOTO_DASH_DARK = PHOTO_BLACK

# 물체 번호: 흰 글자 11 px 600 + 검정 60 % 알약 바탕(흰 사진 위에서도 5.7:1)
PHOTO_LABEL_TEXT = PHOTO_WHITE
PHOTO_LABEL_BG = PHOTO_BLACK
PHOTO_LABEL_BG_ALPHA = 0.60
PHOTO_LABEL_FONT_PX = 11
PHOTO_LABEL_FONT_WEIGHT = 600


# ---------------------------------------------------------------------------
# 그리는 색이 아닌 판정용 색
# ---------------------------------------------------------------------------

# 흐린 테두리 경고(plantimg.pipeline 의 edge_midtone_category, 사용자 결정 D1)의 권고에 '예: 색'으로 들 수 있는
# 흔한 배경색 후보입니다. (이름, (R, G, B)) 를 이 순서로 봅니다(plantimg.pipeline._backdrop_check, 독립 검증 CORE-1).
# 판정용 가상 배경 표본색이고 그리는 색이 아닙니다. 그림·화면에 칠하지 마십시오.
# 값은 합성 장면의 배경과 같습니다: 파랑 = 검정 배경 현미를 파란 배경으로 바꾼 시험 장면의 배경(사용자 결정 D1 의
# '예: 파랑'이 확인된 색), 검정 = 검정 천, 흰색 = 흰 스캐너 덮개(tests/acceptance/synth.py).
# 값을 바꾸면 권고 글과 details['backdrop_check'] 가 바뀝니다(계측값은 바뀌지 않음).
BACKDROP_EXAMPLE_COLORS = (("파랑", (40, 80, 200)), ("검정", (20, 20, 22)), ("흰색", (245, 245, 240)))
