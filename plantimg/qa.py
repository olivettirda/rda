"""QA 그림: 물체 분리 결과를 원본 위에 윤곽과 번호로 그립니다(docs/SPEC.md 3장, 11장).

공개 함수
- draw_qa(rgb, labels, ...)   : 원본 위에 물체마다 바깥 윤곽선과 번호, 주의 표시, 뺀 물체, 색 범주 지도, 왼쪽 위
                                안내 상자(주의 줄·범주 이름)를 그린 (H, W, 3) uint8 RGB 영상을 돌려줍니다.
                                결과 폴더의 QA/<원본 이름>_QA.jpg 용입니다.
- make_preview(rgb, max_side) : 화면에 보여 줄 축소본을 만듭니다.
- qa_style(shape, ...)        : 영상·물체 크기에 맞춘 선 굵기와 글자 크기를 돌려줍니다.

이 파일은 그림만 그립니다. 계측값·라벨·마스크는 읽기만 하고 바꾸지 않습니다. 계측은 언제나 원본 해상도의
라벨 영상에서 합니다(SPEC 3장). 축소본이나 QA 그림으로 계측하지 마십시오.

그림 규칙(docs/DESIGN.md 2.4 '사진 위에 그리는 표시', 1장 원칙, 3장 글자, 6장 '주의')
    사진에는 녹색 잎, 노랑·갈색 낟알, 검정·파랑 배경이 섞이므로 새 색을 들이지 않고 흰·검 2중선으로 구분합니다.
    색 값은 이 파일에 쓰지 않고 plantimg.colors(그림용 색 상수 파일 하나, DESIGN 2.1)에서 가져옵니다.
    - 물체 윤곽: 흰 선 + 그 바깥쪽의 검은 선(굵기 비 2 : 1, DESIGN 2.4 '흰 선 2 px + 바깥 검은 선 1 px').
      원본 해상도 그림에서는 qa_style 의 선 굵기 규칙대로 키웁니다. 흰 선은 물체 경계에 반씩 걸치고(물체 안
      1 단위 + 밖 1 단위), 검은 선은 흰 선 바깥(물체 밖)에만 둡니다. 물체 안쪽에는 검은 선이 없습니다.
      흰 바탕(잎·흰 종이)에서는 바깥 검은 선이 흰 선과 바탕을 가르고, 검정 바탕(스캐너)에서는 흰 선이 보입니다.
    - 주의 물체(flags 의 'split' 붙은 물체를 나눠 생김, 'edge' 영상 테두리에 닿음): 흰 선 자리에 흰·검이 번갈아
      나오는 점선 + 같은 바깥 검은 선, 번호 옆 '!'(CAUTION_MARK). 색으로 구분하지 않습니다.
    - 분리 의심(flags 의 'split_suspect', 사용자 결정 D2): 같은 흰·검 점선 + 번호 옆 '?'(SUSPECT_MARK, '!' 대신).
    - 물체 번호: 흰 글자 Pretendard SemiBold(600) + 검정 60 % 알약 바탕(모서리 반지름 = 알약 높이의 절반).
      흰 사진 위에서도 바탕이 102, 글자가 255 라 대비가 5.7:1 입니다.
      알약은 물체 안(경계에서 가장 먼 픽셀)에 둡니다. 알약이 그 물체 픽셀의 PILL_MAX_COVER(분리 의심은
      SUSPECT_MAX_COVER)보다 많이 덮으면 그 물체의 글자만 11 px(MIN_FONT_PX)까지 줄이고, 그래도 덮으면 알약을
      물체 바깥 옆(윤곽에 닿지 않게)에 둡니다. 작은 물체와 쐐기 조각의 모양이 번호에 가려지지 않게 하려는 것입니다.
    - 뺀 물체: 더 가늘고 짧은 흰·검 점선(바깥 검은 선). 이유는 작은 알약에 한국어로(EXCLUDED_TAGS: '테두리', '작음').
    - 색 범주: 스포이트로 찍은 표본색 그대로 칠한 분류 지도(category_colors 가 없으면 그 범주에 든 원본 픽셀의
      평균색) + 왼쪽 위 안내 상자의 '표본색 네모(흰·검 테두리) + 범주 이름' 줄. 이름을 상자에 쓰지 못한 범주는
      칠하지 않습니다(색만으로 전하지 않음, DESIGN 1장). 그때는 마지막 범주 줄에 CATEGORY_FOLD 를 씁니다.
    - 주의 줄(banner): 왼쪽 위 안내 상자(검정 60 % 둥근 사각형)에 줄마다 '주의'(NOTICE_LABEL, 600) + 이유(400)를
      흰 글자로 씁니다. 노랑·주황을 쓰지 않습니다.
    - 알약(번호, '!', '?', 뺀 물체 이유)은 안내 상자와 겹치지 않게 둡니다. 상자 자리에 걸리는 알약은 상자 바로
      아래나 오른쪽으로 옮기므로, 알약 글자와 상자 글자가 겹치거나 상자에 가려지지 않습니다.
    - 그라데이션·글자 그림자를 쓰지 않습니다. 채움은 모두 단색입니다(글자·알약 가장자리를 매끄럽게 하는 것만 있음).
    - 틸블루(선택한 물체·부분 영역 표시)는 화면용이라 QA 그림에는 쓰지 않습니다. 값은 plantimg.colors 에 있습니다.

글자
    plantimg/fonts 의 Pretendard(Regular 400, SemiBold 600, SIL OFL 1.1)를 Pillow 로 그립니다. 인터넷 없이 됩니다.
    글자 배치 엔진은 BASIC 으로 고정합니다(Windows 의 Pillow 에는 raqm 이 없을 수 있어, 어느 PC 에서나 같은 그림이
    나오게). 글꼴 파일은 이 파일 위치를 기준으로 찾고 바이트로 읽어 넘기므로 한글 경로에서도 됩니다.
    글자는 작은 조각에 그려 numpy 로 합성하고(큰 영상 전체를 Pillow 영상으로 바꾸지 않음), 같은 글·크기는 한 번만
    그립니다. 11 px(MIN_FONT_PX)보다 작은 글자는 쓰지 않습니다(DESIGN 3장).
    Pretendard 에 없는 글자(예: 범주 이름의 한자 '胚')는 빈 네모(.notdef) 대신 MISSING_GLYPH('?')로 바꿔 씁니다.

안내 상자(주의 줄 + 범주 이름)의 크기와 줄 수
    물체 번호를 너무 가리지 않게 상자 높이를 영상 높이의 BANNER_TARGET_HEIGHT_FRACTION 안에 두려고 글자를 줄이고
    (기본 크기의 BANNER_MIN_SCALE 배, 11 px 아래로는 줄이지 않음), 그래도 너비를 넘는 주의 줄은 단어 사이에서
    나눕니다. 상자 전체(위 여백 포함)는 영상 높이의 BANNER_MAX_HEIGHT_FRACTION 안에 둡니다. 그 안에서
    - 범주 이름 줄을 주의 줄보다 먼저 잡습니다(칠한 색마다 이름이 있어야 하므로. 주의 내용은 화면·콘솔에도 있음).
    - 주의 줄은 BANNER_MAX_LINES 줄까지만 쓰고, 넘치면 끝까지 쓴 주의 뒤에 '외 N건' 줄을 둡니다(N = 그림에 쓰지
      못한 주의 수). 첫 주의('축척 없음' 이 오는 자리)는 접어도 언제나 남깁니다.
    - 범주 이름이 다 들어가지 않으면 들어가는 만큼 쓰고, 마지막 줄에 CATEGORY_FOLD('외 N개 범주는 칠하지
      않았습니다')를 쓰고 그 범주들은 칠하지 않습니다.
    영상이 아주 작아 한 줄짜리 상자도 높이 비율을 넘으면 첫 줄 하나만 씁니다. 상자는 언제나 영상 안에 들고, 영상
    안에 한 줄도 들지 않으면(너비·높이가 모자람) 상자를 그리지 않습니다. 글자가 잘린 채 그려지는 일은 없습니다.
"""

import functools
import io
import math
import numbers as _numbers
import os
import re
import unicodedata

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

from . import colors as _colors

__all__ = [
    "OUTLINE_COLORS",
    "EXCLUDED_COLOR",
    "HALO_COLOR",
    "TEXT_COLOR",
    "BANNER_COLOR",
    "SUSPECT_COLOR",
    "LABEL_BG_COLOR",
    "LABEL_BG_ALPHA",
    "SUSPECT_FLAG",
    "SUSPECT_MARK",
    "CAUTION_FLAGS",
    "CAUTION_MARK",
    "NOTICE_LABEL",
    "NOTICE_FOLD",
    "CATEGORY_FOLD",
    "MIN_FONT_PX",
    "FONT_FILES",
    "BANNER_MAX_LINES",
    "BANNER_TARGET_HEIGHT_FRACTION",
    "BANNER_MAX_HEIGHT_FRACTION",
    "BANNER_MIN_SCALE",
    "PILL_MAX_COVER",
    "SUSPECT_MAX_COVER",
    "MISSING_GLYPH",
    "CATEGORY_PALETTE",
    "EXCLUDED_TAGS",
    "qa_style",
    "draw_qa",
    "make_preview",
]

# ---------------------------------------------------------------------------
# 색과 모양 상수. 색 값은 plantimg.colors 에만 있고 여기서는 이름으로 가져옵니다(DESIGN 2.1).
# 예전 이름은 가져다 쓰는 코드(tools/phase3_qa.py 등)가 깨지지 않게 남기고, 값만 디자인에 맞게 바꿨습니다.
# ---------------------------------------------------------------------------

# 윤곽 흰 선의 색(표시 종류별). 예전에는 하늘색·자홍·주황·빨강으로 나눴지만 지금은 모두 흰색이고, 주의 물체는
# 색이 아니라 흰·검 점선 모양으로 구분합니다. 쓰는 곳: 물체 윤곽의 흰 선(주의 물체는 그 점선의 흰 칸).
OUTLINE_COLORS = {
    "normal": _colors.PHOTO_OUTLINE,
    "split": _colors.PHOTO_DASH_LIGHT,
    "edge": _colors.PHOTO_DASH_LIGHT,
    "split+edge": _colors.PHOTO_DASH_LIGHT,
}
EXCLUDED_COLOR = _colors.PHOTO_DASH_LIGHT   # 뺀 물체 점선의 흰 칸(예전 회색). 검은 칸은 HALO_COLOR
HALO_COLOR = _colors.PHOTO_OUTLINE_OUTER    # 윤곽·점선의 검은 선(흰 선 바깥쪽). _draw_text_halo 의 테두리 색
TEXT_COLOR = _colors.PHOTO_LABEL_TEXT       # 알약 안의 글자: 물체 번호, '!', '?', 뺀 물체 이유(흰색)
BANNER_COLOR = _colors.PHOTO_LABEL_TEXT     # 안내 상자의 글자: '주의' 라벨, 이유, 범주 이름(예전 노랑 → 흰색)
SUSPECT_COLOR = _colors.PHOTO_LABEL_TEXT    # 분리 의심 물체의 번호와 '?'(예전 노랑 → 흰색. '?' 글자로 구분)
LABEL_BG_COLOR = _colors.PHOTO_LABEL_BG     # 알약과 안내 상자의 바탕(검정)
LABEL_BG_ALPHA = _colors.PHOTO_LABEL_BG_ALPHA   # 그 불투명도(0.60)

SUSPECT_FLAG = "split_suspect"      # flags 안의 '분리 의심' 표시 이름(pipeline 의 'objects'[i]['flags'])
SUSPECT_MARK = "?"                  # 분리 의심 물체의 번호 옆에 붙이는 글자(번호를 안 쓰면 이것만)
CAUTION_FLAGS = ("split", "edge")   # 주의 물체로 보는 표시 이름(분리로 생긴 물체, 테두리에 닿은 물체)
CAUTION_MARK = "!"                  # 주의 물체의 번호 옆에 붙이는 글자(번호를 안 쓰면 이것만)
NOTICE_LABEL = "주의"               # 안내 상자의 주의 줄마다 앞에 붙이는 라벨(SemiBold 600). draw_qa 가 붙입니다
NOTICE_FOLD = "외 %d건"             # 주의 줄을 접었을 때 마지막 줄(N = 그림에 쓰지 못한 주의 수)
# 범주 이름 줄을 접었을 때 마지막 줄(N = 이름을 쓰지 못한 범주 수). 이름이 없는 색이 생기지 않게 그 범주들은
# 칠하지 않으므로, 그 사실을 함께 적습니다(예전 값 '외 %d개').
CATEGORY_FOLD = "외 %d개 범주는 칠하지 않았습니다"
MIN_FONT_PX = _colors.PHOTO_LABEL_FONT_PX   # 그림 안 글자의 가장 작은 크기(11 px, DESIGN 3장)
FONT_FILES = {400: "Pretendard-Regular.otf", 600: "Pretendard-SemiBold.otf"}   # plantimg/fonts 안의 파일

BANNER_MAX_LINES = 4                # 주의 줄을 이 줄 수까지만 씁니다. 넘치면 마지막 줄을 '외 N건' 으로
BANNER_TARGET_HEIGHT_FRACTION = 0.10  # 안내 상자(위 여백 포함)를 이 높이(영상 높이 비율) 안에 두려고 글자를 줄입니다
BANNER_MAX_HEIGHT_FRACTION = 0.25   # 줄인 하한 크기에서도 상자가 이 높이를 넘으면 줄 수를 줄입니다(주의 줄 최소 2줄)
BANNER_MIN_SCALE = 0.4              # 글자를 줄일 때의 하한(기본 글자 크기에 대한 비율, MIN_FONT_PX 이상)

# 번호 알약이 그 물체를 가리는 정도의 상한. 알약 상자 안에 든 그 물체의 픽셀 수 / 물체 넓이가 이 값을 넘으면
# 그 물체의 글자만 줄이고(MIN_FONT_PX 까지), 그래도 넘으면 알약을 물체 바깥 옆에 둡니다.
PILL_MAX_COVER = 0.5
SUSPECT_MAX_COVER = 0.25            # 분리 의심 물체(쐐기 조각 모양이 보여야 하므로 더 엄격하게)
MISSING_GLYPH = "?"                 # 글꼴(Pretendard)에 없는 글자 대신 쓰는 글자(빈 네모 .notdef 대신)
# 색 범주의 기본 색 목록. 지금은 비어 있습니다: 범주는 새 색을 만들지 않고 표본색 그대로 칠합니다(DESIGN 2.4).
# 색을 주지 않은 범주는 그 범주에 든 원본 픽셀의 평균색으로 칠합니다. 예전 이름을 가져다 쓰는 코드를 위해 남깁니다.
CATEGORY_PALETTE = ()
# 뺀 물체의 이유(pipeline 'excluded' 의 'reason')를 알약에 쓰는 짧은 한국어
EXCLUDED_TAGS = {"edge": "테두리", "small": "작음"}

_FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
_PILL_HEIGHT = 1.25                 # 알약 높이 = 글자 크기 × 이 값
_PILL_PAD_X = 0.4                   # 알약 좌우 여백 = 글자 크기 × 이 값
_TAG_FONT_RATIO = 0.7               # 뺀 물체 이유 글자 = 번호 글자 높이 × 이 값(MIN_FONT_PX 이상)
_TILE = 1024                        # 큰 물체의 윤곽 띠를 나눠 계산하는 칸(px)
_EPS = 1e-3

# 아래 셋은 예전 글자 테두리 도우미(_draw_text_halo)용입니다. 지금 그림의 글자는 알약·상자 바탕을 쓰므로
# 테두리를 칠하지 않지만, 도우미는 지우지 않고 남겨 둡니다.
_FONT = cv2.FONT_HERSHEY_SIMPLEX
_FONT_BASE_HEIGHT = cv2.getTextSize("0", _FONT, 1.0, 1)[0][1]   # cv2 글자 크기 1 일 때 숫자 높이(px)
_HALO_KERNELS = {}                                              # 글자 테두리용 원판(반지름별로 한 번만 만듭니다)
_ROW_CHUNK = 1 << 22                                            # 줄 묶음 하나의 픽셀 수(큰 영상 메모리용)


def _round(value):
    """0.5 를 올리는 반올림(파이썬 round 는 짝수 쪽으로 보내므로 크기 계산에는 이것을 씁니다)."""
    return int(math.floor(float(value) + 0.5))


# ---------------------------------------------------------------------------
# 입력 확인
# ---------------------------------------------------------------------------

def _check_rgb(rgb):
    if not isinstance(rgb, np.ndarray):
        raise ValueError("rgb 는 numpy 배열이어야 합니다. 받은 것: %s" % (type(rgb).__name__,))
    if rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError("rgb 는 (높이, 너비, 3) uint8 배열이어야 합니다. 받은 것: 모양 %s, 자료형 %s"
                         % (rgb.shape, rgb.dtype))
    if rgb.shape[0] == 0 or rgb.shape[1] == 0:
        raise ValueError("크기가 0 인 영상은 그릴 수 없습니다. 받은 모양: %s" % (rgb.shape,))
    return rgb


def _check_labels(labels, shape, name="labels"):
    arr = np.asarray(labels)
    if arr.ndim != 2 or arr.shape != tuple(shape):
        raise ValueError("%s 는 영상과 같은 크기 %s 의 2차원 배열이어야 합니다. 받은 모양: %s"
                         % (name, tuple(shape), arr.shape))
    if arr.dtype == np.bool_:
        return arr.view(np.uint8)
    if arr.dtype.kind not in "iu":
        raise ValueError("%s 는 정수 배열이어야 합니다. 받은 자료형: %s" % (name, arr.dtype))
    if arr.dtype.kind == "i" and arr.size and int(arr.min()) < 0:
        raise ValueError("%s 에 음수가 있습니다. 0 = 배경, 1 부터 물체 번호여야 합니다." % (name,))
    return arr


def _check_color(value, what):
    try:
        c = tuple(int(v) for v in value)
    except (TypeError, ValueError):
        raise ValueError("%s 의 색은 (R, G, B) 정수 세 개여야 합니다. 받은 값: %r" % (what, value)) from None
    if len(c) != 3 or any(v < 0 or v > 255 for v in c):
        raise ValueError("%s 의 색은 0~255 의 (R, G, B) 세 개여야 합니다. 받은 값: %r" % (what, value))
    return c


def _flags_by_label(flags):
    """flags 를 {번호: set(표시)} 로 바꿉니다.

    받는 꼴: {번호: ['split', 'edge']} 또는 pipeline 의 'objects' 목록([{'label': 3, 'flags': [...]}, ...]).
    """
    if flags is None:
        return {}
    out = {}
    if isinstance(flags, dict):
        items = flags.items()
    else:
        items = []
        for obj in flags:
            if not isinstance(obj, dict) or "label" not in obj:
                raise ValueError("flags 목록의 원소는 'label' 과 'flags' 를 가진 dict 여야 합니다(pipeline 의 "
                                 "'objects'). 받은 원소: %r" % (obj,))
            items.append((obj["label"], obj.get("flags", ())))
    for label, marks in items:
        if isinstance(marks, str):
            marks = (marks,)
        out[int(label)] = set(marks)
    return out


_NOTICE_PREFIX = re.compile(r"^\s*" + NOTICE_LABEL + r"\s*[:：]\s*")


def _check_banner(banner):
    """banner 인자를 주의 줄(이유 글) 목록으로 바꿉니다.

    한국어를 포함한 글자를 받습니다(예전의 영문 ASCII banner 도 그대로 받습니다). 줄바꿈·탭 같은 제어 문자와
    줄·문단 구분 문자는 한 줄 안에 그릴 수 없어 거절합니다. 앞뒤 빈칸은 지우고, 빈 줄은 건너뜁니다.
    줄 앞에 '주의:' 가 이미 있으면 지웁니다('주의' 라벨은 draw_qa 가 붙이므로 두 번 쓰지 않게).
    """
    if banner is None:
        return []
    lines = [banner] if isinstance(banner, str) else list(banner)
    out = []
    for line in lines:
        if not isinstance(line, str):
            raise ValueError("주의 줄(banner)은 문자열이나 문자열 목록이어야 합니다. 받은 원소: %r" % (line,))
        if any(unicodedata.category(ch) in ("Cc", "Zl", "Zp") for ch in line):
            raise ValueError("주의 줄에 줄바꿈이나 제어 문자가 있어 그릴 수 없습니다. 줄마다 목록의 원소 하나로 "
                             "나눠 넣어 주십시오. 받은 줄: %r" % (line,))
        text = _NOTICE_PREFIX.sub("", line).strip()
        if text:
            out.append(text)
    return out


# ---------------------------------------------------------------------------
# 선 굵기와 글자 크기
# ---------------------------------------------------------------------------

def qa_style(shape, median_diameter=None, line_width=None):
    """영상 크기와 물체 크기에 맞춘 선 굵기와 글자 크기를 dict 로 돌려줍니다.

    shape           : (높이, 너비[, 3]).
    median_diameter : 물체 넓이 중앙값의 원 지름(px) = 2 × sqrt(중앙값 넓이 / π). 물체가 없으면 None.
    line_width      : 직접 정한 선 굵기(px). None 이면 아래 규칙으로 정합니다.

    규칙(그림을 화면에 맞춰 줄여 볼 때도, 확대해 볼 때도 보이게 하려는 것입니다)
        선 굵기  = round(긴 변 / 1500) 를 2 이상으로, 물체가 있으면 floor(물체 지름 / 15) 이하로(최소 1).
                   600 × 400 이면 2 px, 9900 × 14000 이면 9 px(물체가 작으면 더 가늘게. 지름 83 px 이면 5 px).
        윤곽 단위 u = max(1, floor(선 굵기 / 2)). 흰 선 = 2u px, 그 바깥 검은 선 = u px(굵기 비 2 : 1,
                   DESIGN 2.4 의 '흰 2 px + 바깥 검 1 px' 를 키운 것). 선 굵기 2 이면 흰 2 px + 바깥 검 1 px 입니다.
        점선 길이 = max(4, 선 굵기 × 4) px(주의 물체). 뺀 물체는 흰 u px + 검 ceil(u / 2) px, 점선 길이 max(3, 점선
                   길이 // 3) px 로 더 가늘고 짧습니다.
        글자 높이 = 물체 지름 × 0.35 를 [10 px, 긴 변 / 25] 안으로(물체가 없으면 긴 변 / 40 을 같은 범위로).
        글자 크기(font_px) = 글자 높이를 반올림한 값을 MIN_FONT_PX(11 px) 이상으로. 그림에 쓰는 Pretendard 의
                   크기(em, px)입니다. 뺀 물체 이유 글자(tag_font_px)는 글자 높이 × 0.7 을 같은 하한으로.

    돌려주는 값: {'line': 선 굵기, 'halo': 검은 선 u, 'outline_white': 2u, 'outline_black': u, 'dash',
                 'excluded_white', 'excluded_black', 'excluded_dash', 'text_height', 'font_px', 'tag_font_px',
                 'font_scale', 'text_thickness', 'text_halo'}. 마지막 셋은 예전 cv2 글꼴 기준 값으로, 예전
                 코드를 위해 남깁니다(지금 그림에는 쓰지 않음).
    """
    height, width = int(shape[0]), int(shape[1])
    long_side = max(height, width, 1)
    if line_width is None:
        lw = max(2, int(round(long_side / 1500.0)))
        if median_diameter is not None and median_diameter > 0:
            lw = min(lw, max(1, int(median_diameter // 15)))
    else:
        if isinstance(line_width, bool) or not isinstance(line_width, _numbers.Integral) or line_width < 1:
            raise ValueError("line_width 는 1 이상의 정수(px)여야 합니다. 받은 값: %r" % (line_width,))
        lw = int(line_width)
    unit = max(1, lw // 2)
    upper = max(10.0, long_side / 25.0)
    if median_diameter is not None and median_diameter > 0:
        text_h = 0.35 * float(median_diameter)
    else:
        text_h = long_side / 40.0
    text_h = min(max(text_h, 10.0), upper)
    dash = max(4, lw * 4)
    return {
        "line": lw,
        "halo": unit,
        "outline_white": 2 * unit,
        "outline_black": unit,
        "dash": dash,
        "excluded_white": unit,
        "excluded_black": max(1, (unit + 1) // 2),
        "excluded_dash": max(3, dash // 3),
        "text_height": text_h,
        "font_px": max(MIN_FONT_PX, _round(text_h)),
        "tag_font_px": max(MIN_FONT_PX, _round(text_h * _TAG_FONT_RATIO)),
        "font_scale": text_h / float(_FONT_BASE_HEIGHT),
        "text_thickness": max(1, int(round(text_h / 12.0))),
        "text_halo": max(1, int(round(text_h / 10.0))),
    }


# ---------------------------------------------------------------------------
# 글꼴과 글자 조각(Pillow 로 작은 조각만 그리고, 같은 글·크기는 한 번만 그립니다)
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def _font_bytes(weight):
    """글꼴 파일을 바이트로 읽습니다(FreeType 이 한글 경로를 못 여는 Windows 를 피하려고 파이썬이 엽니다)."""
    path = os.path.join(_FONT_DIR, FONT_FILES[weight])
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError as exc:
        raise FileNotFoundError("QA 그림 글꼴 파일을 읽지 못해 글자를 쓸 수 없습니다: %s. 프로그램 묶음의 "
                                "plantimg/fonts 폴더에 Pretendard 글꼴 파일을 다시 넣어 주십시오." % (path,)) from exc


@functools.lru_cache(maxsize=128)
def _font(size, weight):
    """Pretendard 글꼴(크기 size px = em, 굵기 400 또는 600). 배치 엔진은 BASIC 으로 고정합니다."""
    size = int(size)
    if size < MIN_FONT_PX:
        raise ValueError("그림 안 글자는 %d px 보다 작게 쓰지 않습니다(DESIGN 3장). 받은 크기: %d px"
                         % (MIN_FONT_PX, size))
    return ImageFont.truetype(io.BytesIO(_font_bytes(weight)), size, layout_engine=ImageFont.Layout.BASIC)


_GLYPH_PROBE_PX = 40                # 글꼴에 글자가 있는지 볼 때 쓰는 크기(px)
_NOTDEF_PROBE = "\U0010FFFD"        # 어느 글꼴에도 없는 글자(사용자 영역 끝). 이 글자의 모양이 곧 .notdef


@functools.lru_cache(maxsize=None)
def _notdef_mask(weight):
    """글꼴에 없는 글자를 그릴 때 나오는 빈 네모(.notdef)의 모양((크기, 바이트))."""
    mask = _font(_GLYPH_PROBE_PX, weight).getmask(_NOTDEF_PROBE)
    return mask.size, bytes(mask)


@functools.lru_cache(maxsize=4096)
def _has_glyph(ch, weight):
    """글자 ch 를 Pretendard(굵기 weight)가 그릴 수 있는지. 빈칸처럼 모양이 없는 글자는 있다고 봅니다.

    판정: 그 글자를 그린 모양이 .notdef(빈 네모)와 픽셀까지 같으면 글꼴에 없는 글자입니다.
    """
    if ch.isspace():
        return True
    mask = _font(_GLYPH_PROBE_PX, weight).getmask(ch)
    return (mask.size, bytes(mask)) != _notdef_mask(weight)


def _drawable(text, weight):
    """text 에서 글꼴에 없는 글자를 MISSING_GLYPH('?')로 바꿉니다(빈 네모 대신 읽을 수 있는 글자로)."""
    return "".join(ch if _has_glyph(ch, weight) else MISSING_GLYPH for ch in text)


@functools.lru_cache(maxsize=4096)
def _text_width(text, size, weight):
    """글 text 의 나아감 너비(px, 올림)."""
    return int(math.ceil(_font(size, weight).getlength(text)))


@functools.lru_cache(maxsize=8192)
def _text_ink(text, size, weight):
    """글 text 를 크기 size px·굵기 weight 로 그린 글자 모양과 자리를 돌려줍니다.

    돌려주는 값: (모양, 왼쪽 띄움, 위 띄움). 모양은 잉크 상자로 자른 (h, w) uint8(0~255, 글자가 덮은 정도)이고
    읽기 전용입니다(캐시를 함께 쓰므로). 띄움은 글 원점(Pillow ImageDraw.text 의 xy = 글줄 상자의 왼쪽 위)에서
    잉크 상자 왼쪽 위까지의 거리(px)입니다. 빈칸만 있는 글이면 모양은 (0, 0) 입니다.
    """
    font = _font(size, weight)
    ascent, descent = font.getmetrics()
    pad = 2 + size // 4
    w = int(math.ceil(font.getlength(text))) + 2 * pad
    h = ascent + descent + 2 * pad
    img = Image.new("L", (max(1, w), max(1, h)), 0)
    ImageDraw.Draw(img).text((pad, pad), text, font=font, fill=255)
    a = np.array(img, dtype=np.uint8)
    rows = np.flatnonzero(a.any(axis=1))
    cols = np.flatnonzero(a.any(axis=0))
    if rows.size == 0:
        mask = np.zeros((0, 0), dtype=np.uint8)
        mask.flags.writeable = False
        return mask, 0, 0
    mask = np.ascontiguousarray(a[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1])
    mask.flags.writeable = False
    return mask, int(cols[0]) - pad, int(rows[0]) - pad


# ---------------------------------------------------------------------------
# 합성 도우미(작은 조각만 고칩니다)
# ---------------------------------------------------------------------------

def _clip_box(img, x, y, h, w):
    """(x, y) 에서 시작하는 h × w 조각과 영상이 겹치는 범위: (영상 x0, y0, x1, y1, 조각 x0, y0) 또는 None."""
    H, W = img.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + w), min(H, y + h)
    if x0 >= x1 or y0 >= y1:
        return None
    return x0, y0, x1, y1, x0 - x, y0 - y


def _blend(img, x, y, cover, color, alpha=1.0):
    """img 의 (x, y) 부터 덮임 정도 cover(0~1 float 또는 0~255 uint8 의 (h, w))만큼 단색 color 를 섞습니다.

    새 값 = round(원래 값 × (1 - a) + color × a), a = alpha × 덮임 정도. 영상 밖은 자릅니다. img 를 고칩니다.
    """
    if cover.size == 0:
        return
    box = _clip_box(img, int(x), int(y), cover.shape[0], cover.shape[1])
    if box is None:
        return
    x0, y0, x1, y1, cx, cy = box
    c = cover[cy:cy + (y1 - y0), cx:cx + (x1 - x0)]
    if c.dtype == np.uint8:
        a = c.astype(np.float64) * (float(alpha) / 255.0)
    else:
        a = np.asarray(c, dtype=np.float64) * float(alpha)
    if not a.any():
        return
    part = img[y0:y1, x0:x1]
    a = a[..., None]
    col = np.asarray(color, dtype=np.float64)
    mixed = part * (1.0 - a) + col * a          # 덮임 0 인 픽셀은 원래 값 그대로 나옵니다
    np.rint(mixed, out=mixed)
    np.clip(mixed, 0, 255, out=mixed)
    part[...] = mixed.astype(np.uint8)


def _blend_full(img, x0, y0, x1, y1, color, alpha):
    """영상의 [y0:y1, x0:x1] 전체에 단색 color 를 불투명도 alpha 로 섞습니다(0~255 표로 빠르게. 값은 _blend 와 같음)."""
    H, W = img.shape[:2]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    if x0 >= x1 or y0 >= y1:
        return
    values = np.arange(256, dtype=np.float64)
    region = img[y0:y1, x0:x1]
    for ch in range(3):
        lut = np.clip(np.rint(values * (1.0 - alpha) + float(color[ch]) * alpha), 0, 255).astype(np.uint8)
        region[..., ch] = lut[region[..., ch]]


def _round_rect_cover(w, h, radius, rows=None):
    """w × h 둥근 사각형(모서리 반지름 radius)의 픽셀 덮임 정도(0~1, float64). rows 를 주면 그 행만.

    픽셀 가운데에서 안쪽 사각형 [r, w - r] × [r, h - r] 까지의 거리 d 로 덮임 = clip(r - d + 0.5, 0, 1) 입니다.
    곧은 변의 픽셀은 모두 1 이고, 모서리만 매끄럽게 줄어듭니다(그라데이션 채움이 아닙니다).
    """
    r = min(float(radius), w / 2.0, h / 2.0)
    ys = (np.arange(h, dtype=np.float64) if rows is None else np.asarray(rows, dtype=np.float64)) + 0.5
    xs = np.arange(w, dtype=np.float64) + 0.5
    dx = np.maximum(np.maximum(r - xs, xs - (w - r)), 0.0)
    dy = np.maximum(np.maximum(r - ys, ys - (h - r)), 0.0)
    d = np.sqrt(dy[:, None] ** 2 + dx[None, :] ** 2)
    return np.clip(r - d + 0.5, 0.0, 1.0)


@functools.lru_cache(maxsize=1024)
def _pill_cover(w, h):
    """w × h 알약(모서리 반지름 = 높이의 절반)의 덮임 정도. 읽기 전용."""
    cover = _round_rect_cover(w, h, h / 2.0)
    cover.flags.writeable = False
    return cover


def _shade_round_rect(img, x, y, w, h, radius, color, alpha):
    """(x, y) 에서 시작하는 w × h 둥근 사각형을 단색 color, 불투명도 alpha 로 덮습니다(큰 상자도 빠르게).

    모서리가 있는 위·아래 띠만 덮임 정도를 계산하고, 가운데 행들은 덮임이 1 이므로 _blend_full 로 칠합니다.
    """
    if w <= 0 or h <= 0:
        return
    r = int(math.ceil(min(float(radius), w / 2.0, h / 2.0)))
    top = np.arange(0, min(r, h))
    bottom = np.arange(max(h - r, r), h)
    if top.size:
        _blend(img, x, y, _round_rect_cover(w, h, radius, top), color, alpha)
    if bottom.size:
        _blend(img, x, y + int(bottom[0]), _round_rect_cover(w, h, radius, bottom), color, alpha)
    if h - r > r:
        _blend_full(img, x, y + r, x + w, y + h - r, color, alpha)


def _pill_size(text, font_px):
    """알약 크기 (너비, 높이)와 글자 모양. 높이 = 글자 크기 × 1.25(잉크 + 2 px 이상), 너비 ≥ 높이."""
    mask, _, _ = _text_ink(text, font_px, 600)
    ink_h, ink_w = mask.shape
    h = max(ink_h + 2, _round(font_px * _PILL_HEIGHT))
    w = max(h, ink_w + 2 * _round(font_px * _PILL_PAD_X))
    return w, h, mask


def _pill_box(img_shape, text, centre, font_px):
    """centre(x, y)에 가운데를 맞춘 알약의 왼쪽 위 (x, y)와 크기. 영상 밖으로 나가지 않게 옮깁니다."""
    w, h, _ = _pill_size(text, font_px)
    H, W = img_shape[:2]
    x = _round(centre[0] - w / 2.0)
    y = _round(centre[1] - h / 2.0)
    x = min(max(x, 0), max(0, W - w))
    y = min(max(y, 0), max(0, H - h))
    return x, y, w, h


def _draw_pill(img, text, centre, font_px):
    """흰 글자 + 검정 60 % 알약 바탕을 centre 에 그립니다(DESIGN 2.4 '물체 번호'). 돌려주는 값: 알약 (x, y, w, h)."""
    x, y, w, h = _pill_box(img.shape, text, centre, font_px)
    _, _, mask = _pill_size(text, font_px)
    _blend(img, x, y, _pill_cover(w, h), LABEL_BG_COLOR, LABEL_BG_ALPHA)
    ink_h, ink_w = mask.shape
    _blend(img, x + (w - ink_w) // 2, y + (h - ink_h) // 2, mask, TEXT_COLOR)
    return x, y, w, h


def _draw_pill_at(img, text, x, y, font_px):
    """왼쪽 위를 (x, y)에 둔 알약(영상 밖으로 나가지 않게 옮김). 뺀 물체의 이유 글자에 씁니다."""
    w, h, _ = _pill_size(text, font_px)
    return _draw_pill(img, text, (x + w / 2.0, y + h / 2.0), font_px)


# ---------------------------------------------------------------------------
# 알약 자리 정하기(물체를 다 가리지 않게, 안내 상자와 겹치지 않게)
# ---------------------------------------------------------------------------

def _rects_overlap(a, b):
    """두 사각형 (x, y, 너비, 높이)가 한 픽셀이라도 겹치는지."""
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def _clamp_rect(x, y, w, h, img_shape):
    """(x, y)를 w × h 사각형이 영상 안에 들도록 옮깁니다(영상보다 크면 왼쪽 위에 붙임)."""
    H, W = int(img_shape[0]), int(img_shape[1])
    x = min(max(int(x), 0), max(0, W - w))
    y = min(max(int(y), 0), max(0, H - h))
    return x, y


def _pill_rect(img_shape, text, centre, font_px):
    """centre 에 가운데를 맞춘 알약 사각형 (x, y, w, h, 글자 크기). 영상 밖으로 나가지 않게 옮깁니다."""
    x, y, w, h = _pill_box(img_shape, text, centre, font_px)
    return x, y, w, h, int(font_px)


def _hidden_px(lab, k, rect):
    """사각형 rect 안에 든 물체 k 의 픽셀 수(알약이 가리는 물체 픽셀)."""
    x, y, w, h = rect[:4]
    return int(np.count_nonzero(lab[y:y + h, x:x + w] == k))


def _object_bbox(contours):
    """윤곽 점들의 경계 상자 (x0, y0, x1, y1), 끝 포함."""
    pts = np.concatenate([np.asarray(c).reshape(-1, 2) for c in contours])
    return int(pts[:, 0].min()), int(pts[:, 1].min()), int(pts[:, 0].max()), int(pts[:, 1].max())


def _number_pill_rect(lab, k, area, contours, text, centre, font_px, limit, reach):
    """물체 k 의 번호 알약 자리 (x, y, w, h, 글자 크기)를 정합니다.

    1) 물체 안(centre = 경계에서 가장 먼 픽셀)에 font_px 로 둡니다. 알약 상자 안에 든 물체 k 의 픽셀이 넓이의
       limit 배 이하이면 그 자리입니다.
    2) 넘으면 그 물체의 글자만 줄입니다(MIN_FONT_PX 까지. 넓이 비로 크기를 어림한 뒤 10 % 씩).
    3) MIN_FONT_PX 에서도 넘으면(아주 작은 물체) 알약을 물체 경계 상자의 오른쪽·왼쪽·아래·위 가운데 하나에
       윤곽 띠(reach px) 바깥으로 띄워 둡니다. 그 물체를 가장 적게, 그다음 다른 물체를 가장 적게 덮는 쪽을
       고릅니다(같으면 이 순서).
    """
    shape = lab.shape
    f = int(font_px)
    rect = _pill_rect(shape, text, centre, f)
    hidden = _hidden_px(lab, k, rect)
    if hidden <= limit * area:
        return rect
    f_next = max(MIN_FONT_PX, min(f - 1, int(f * math.sqrt(limit * area / float(hidden)))))
    while f > MIN_FONT_PX:
        f = f_next
        rect = _pill_rect(shape, text, centre, f)
        if _hidden_px(lab, k, rect) <= limit * area:
            return rect
        f_next = max(MIN_FONT_PX, min(f - 1, int(f * 0.9)))
    w, h, _ = _pill_size(text, f)
    bx0, by0, bx1, by1 = _object_bbox(contours)
    gap = int(reach) + 1
    cx, cy = centre
    wants = [(bx1 + 1 + gap, cy - h / 2.0),          # 오른쪽
             (bx0 - gap - w, cy - h / 2.0),          # 왼쪽
             (cx - w / 2.0, by1 + 1 + gap),          # 아래
             (cx - w / 2.0, by0 - gap - h)]          # 위
    best = None
    for wx, wy in wants:
        x, y = _clamp_rect(_round(wx), _round(wy), w, h, shape)
        part = lab[y:y + h, x:x + w]
        own = int(np.count_nonzero(part == k))
        other = int(np.count_nonzero(part)) - own
        score = (own, other)
        if best is None or score < best[0]:
            best = (score, (x, y, w, h, f))
    return best[1]


def _away_from_box(rect, box, img_shape, taken, gap):
    """안내 상자 box(x0, y0, x1, y1, 끝 제외)와 겹치는 알약 rect 를 상자 바로 아래나 오른쪽으로 옮깁니다.

    아래(같은 x)와 오른쪽(같은 y) 가운데 덜 움직이는 쪽부터, 상자 가장자리를 따라 알약 한 칸씩 비켜 가며 상자·
    다른 알약(taken)과 겹치지 않고 영상 안에 드는 첫 자리를 고릅니다. 그런 자리가 없으면 상자와 가장 적게
    겹치는 자리입니다. 돌려주는 값: 새 rect (x, y, w, h, 글자 크기).
    """
    x, y, w, h, f = rect
    bx0, by0, bx1, by1 = box
    guard = (bx0 - gap, by0 - gap, (bx1 - bx0) + 2 * gap, (by1 - by0) + 2 * gap)
    below = [(x + s * (w + gap), by1 + gap) for s in (0, 1, -1, 2, -2, 3, -3, 4, -4)]
    right = [(bx1 + gap, y + s * (h + gap)) for s in (0, 1, -1, 2, -2, 3, -3, 4, -4)]
    order = (below, right) if (by1 + gap - y) <= (bx1 + gap - x) else (right, below)
    fallback = None
    for line in order:
        for wx, wy in line:
            cx, cy = _clamp_rect(wx, wy, w, h, img_shape)
            cand = (cx, cy, w, h)
            if _rects_overlap(cand, guard):
                ox = max(0, min(cx + w, bx1) - max(cx, bx0))
                oy = max(0, min(cy + h, by1) - max(cy, by0))
                if fallback is None or ox * oy < fallback[0]:
                    fallback = (ox * oy, cand)
                continue
            if any(_rects_overlap(cand, t) for t in taken):
                if fallback is None or fallback[0] > 0:
                    fallback = (0, cand)
                continue
            return cx, cy, w, h, f
    return fallback[1] + (f,)


# ---------------------------------------------------------------------------
# 물체 모양과 윤곽 띠
# ---------------------------------------------------------------------------

def _rows_per_chunk(width):
    return max(1, _ROW_CHUNK // max(1, width))


def _object_areas(labels, n):
    counts = np.zeros(n + 1, dtype=np.int64)
    step = _rows_per_chunk(labels.shape[1])
    for a in range(0, labels.shape[0], step):
        counts += np.bincount(labels[a:a + step].ravel(), minlength=n + 1)[: n + 1]
    return counts


def _object_shapes(labels):
    """물체마다 (번호, 바깥 윤곽 목록, 번호를 쓸 점 (x, y), 넓이) 를 번호 순서로 돌려줍니다."""
    n = int(labels.max()) if labels.size else 0
    if n == 0:
        return []
    slices = ndimage.find_objects(labels, max_label=n)
    shapes = []
    for k, sl in enumerate(slices, start=1):
        if sl is None:
            continue
        sy, sx = sl
        crop = labels[sl] == k
        sub = np.zeros((crop.shape[0] + 2, crop.shape[1] + 2), dtype=np.uint8)
        sub[1:-1, 1:-1] = crop
        contours, _ = cv2.findContours(sub, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE,
                                       offset=(int(sx.start) - 1, int(sy.start) - 1))
        dist = cv2.distanceTransform(sub, cv2.DIST_L2, 3)
        py, px = np.unravel_index(int(np.argmax(dist)), dist.shape)
        # 거리 최댓값 자리(물체 안에서 경계와 가장 먼 픽셀)의 중심. 오목하거나 속 빈 물체에서도 물체 안입니다.
        anchor = (int(sx.start) + int(px) - 1, int(sy.start) + int(py) - 1)
        shapes.append((k, list(contours), anchor, int(crop.sum())))
    return shapes


def _rect_points(x0, y0, x1, y1):
    """직사각형 둘레를 1 px 간격 점으로(점선 계산용)."""
    top = [(x, y0) for x in range(x0, x1 + 1)]
    right = [(x1, y) for y in range(y0 + 1, y1 + 1)]
    bottom = [(x, y1) for x in range(x1 - 1, x0 - 1, -1)]
    left = [(x0, y) for y in range(y1 - 1, y0, -1)]
    return np.array(top + right + bottom + left, dtype=np.int64)


def _dash_on(points, dash):
    """닫힌 윤곽의 점마다 점선의 흰 칸(True)인지: 윤곽을 따라 잰 길이 s 에서 floor(s / dash) 가 짝수이면 흰 칸."""
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if len(pts) < 2:
        return np.ones(len(pts), dtype=bool)
    seg = np.hypot(np.diff(pts[:, 0]), np.diff(pts[:, 1]))
    s = np.concatenate([[0.0], np.cumsum(seg)])
    return (np.floor(s / float(dash)).astype(np.int64) % 2) == 0


def _band_windows(points, img_shape, reach):
    """윤곽 점 points((N, 2) 정수 x, y)에서 reach px 안을 덮는 계산 창 목록 [(y0, y1, x0, x1)](영상 안).

    작은 물체는 창 하나(경계 상자 + reach)입니다. 큰 물체(잎 한 장이 영상을 거의 채우는 경우 등)는 _TILE 칸으로
    나눠 윤곽 근처 칸만 계산합니다(물체 안쪽 넓은 곳은 띠가 없으므로 건너뜀).
    """
    H, W = int(img_shape[0]), int(img_shape[1])
    xs, ys = points[:, 0], points[:, 1]
    x0, x1 = max(0, int(xs.min()) - reach), min(W, int(xs.max()) + reach + 1)
    y0, y1 = max(0, int(ys.min()) - reach), min(H, int(ys.max()) + reach + 1)
    if x0 >= x1 or y0 >= y1:
        return []
    if (x1 - x0) * (y1 - y0) <= _TILE * _TILE:
        return [(y0, y1, x0, x1)]
    keys = set()
    for dx in (-reach, reach):
        for dy in (-reach, reach):
            tx = np.clip((xs + dx - x0) // _TILE, 0, (x1 - x0 - 1) // _TILE)
            ty = np.clip((ys + dy - y0) // _TILE, 0, (y1 - y0 - 1) // _TILE)
            keys.update(zip(ty.tolist(), tx.tolist()))
    windows = []
    for ty, tx in sorted(keys):
        wy0, wx0 = y0 + ty * _TILE, x0 + tx * _TILE
        windows.append((wy0, min(y1, wy0 + _TILE), wx0, min(x1, wx0 + _TILE)))
    return windows


def _outline_bands(contours, img_shape, w_in, w_out, black, dash=None, inner_black=0):
    """닫힌 윤곽(들)을 따라 흰 띠와 검은 띠를 픽셀 단위로 정확히 만듭니다.

    contours : cv2 윤곽 목록(물체의 바깥 윤곽. 안의 구멍은 메운 것으로 봅니다).
    흰 띠     : 윤곽 안쪽 w_in px(경계 픽셀부터) + 바깥쪽 w_out px. 거리는 유클리드(cv2 5×5 거리 변환)입니다.
    전체 띠   : 흰 띠의 바깥쪽(물체 밖)으로 black px 를 더한 것. 이 띠를 먼저 검게, 그 위에 흰 띠를 칠하면
               '흰 선 + 바깥 검은 선'(DESIGN 2.4)이 됩니다. 물체 안쪽에는 검은 선이 없습니다.
    inner_black : 안쪽(물체 안)에도 검은 선을 둘 때의 굵기(px). 기본 0(DESIGN 2.4). 예전 그림('흰 선 + 양쪽 검은
               선')을 다시 만들 때만 black 과 같은 값을 줍니다.
    dash     : 주면 흰 띠를 윤곽을 따라 dash px 마다 끊습니다(가장 가까운 윤곽 점의 흰·검 칸을 따름).

    cv2 의 굵은 선은 언제나 홀수 굵기(굵기 2 → 3 px)라 '흰 2 : 검 1' 을 정확히 그릴 수 없어 이렇게 만듭니다.
    돌려주는 값: [(y0, y1, x0, x1, 전체 띠 bool, 흰 띠 bool)] 창마다(영상 안 좌표).
    """
    cs = [np.asarray(c, dtype=np.int32).reshape(-1, 1, 2) for c in contours if len(c)]
    if not cs:
        return []
    pts = np.concatenate([c.reshape(-1, 2) for c in cs]).astype(np.int64)
    reach = max(w_in + inner_black, w_out + black) + 2
    windows = _band_windows(pts, img_shape, reach)
    on = None
    if dash:
        on = np.concatenate([_dash_on(c.reshape(-1, 2), dash) for c in cs])
    out = []
    lim_in, lim_out = w_in + _EPS, w_out + _EPS
    full_in, full_out = w_in + inner_black + _EPS, w_out + black + _EPS
    for y0, y1, x0, x1 in windows:
        ey0, ex0 = y0 - reach, x0 - reach          # 계산 창(띠가 정확하도록 reach 만큼 넓힘. 영상 밖은 0)
        hh, ww = (y1 - y0) + 2 * reach, (x1 - x0) + 2 * reach
        m = np.zeros((hh, ww), dtype=np.uint8)
        cv2.drawContours(m, cs, -1, 1, cv2.FILLED, offset=(-ex0, -ey0))
        inner = (slice(reach, reach + y1 - y0), slice(reach, reach + x1 - x0))
        inside = m[inner].astype(bool)
        d_in = cv2.distanceTransform(m, cv2.DIST_L2, 5)[inner]
        d_out = cv2.distanceTransform(1 - m, cv2.DIST_L2, 5)[inner]
        full = np.where(inside, d_in <= full_in, d_out <= full_out)
        if not full.any():
            continue
        white = np.where(inside, d_in <= lim_in, d_out <= lim_out)
        if on is not None and white.any():
            px, py = pts[:, 0] - ex0, pts[:, 1] - ey0
            keep = (px >= 0) & (px < ww) & (py >= 0) & (py < hh)
            src = np.ones((hh, ww), dtype=np.uint8)
            src[py[keep], px[keep]] = 0
            _, lab = cv2.distanceTransformWithLabels(src, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
            lut = np.zeros(int(lab.max()) + 1, dtype=bool)
            lut[lab[py[keep], px[keep]]] = on[keep]
            white &= lut[lab[inner]]
        out.append((y0, y1, x0, x1, full, white))
    return out


def _paint_bands(img, bands, which, color):
    """_outline_bands 의 띠(which = 4 전체, 5 흰 칸)를 단색으로 칠합니다."""
    for band in bands:
        y0, y1, x0, x1 = band[:4]
        mask = band[which]
        if mask.any():
            img[y0:y1, x0:x1][mask] = color


def _white_points(bands):
    """흰 칸만 좌표로 줄여 둡니다(검은 띠를 모두 칠한 뒤 흰 칸을 칠할 때까지 메모리를 적게 쓰려고)."""
    out = []
    for y0, _, x0, _, _, white in bands:
        ys, xs = np.nonzero(white)
        if ys.size:
            out.append((ys.astype(np.int32) + y0, xs.astype(np.int32) + x0))
    return out


def _paint_points(img, points, color):
    """_white_points 의 좌표를 단색으로 칠합니다."""
    for ys, xs in points:
        img[ys, xs] = color


# ---------------------------------------------------------------------------
# 색 범주 지도
# ---------------------------------------------------------------------------

def _category_means(img, cat, indices):
    """범주 번호 indices 마다 그 범주에 든 픽셀의 원본 평균색(R, G, B 정수, 반올림). 픽셀이 없으면 넣지 않습니다.

    합은 정수로 셉니다(줄 묶음마다 cv2.mean × 픽셀 수를 반올림. 8비트 합이라 정확합니다).
    """
    sums = {i: np.zeros(3, dtype=np.float64) for i in indices}
    counts = {i: 0 for i in indices}
    step = _rows_per_chunk(cat.shape[1])
    for a in range(0, cat.shape[0], step):
        c = cat[a:a + step]
        part = np.ascontiguousarray(img[a:a + step])
        for i in indices:
            mask = np.equal(c, i).view(np.uint8)
            k = int(cv2.countNonZero(mask))
            if k:
                mean = cv2.mean(part, mask=mask)
                sums[i] += np.rint(np.asarray(mean[:3], dtype=np.float64) * k)
                counts[i] += k
    out = {}
    for i in indices:
        if counts[i]:
            out[i] = tuple(int(math.floor(s / counts[i] + 0.5)) for s in sums[i])
    return out


def _category_legend(img, cat, names, colors, background, alpha):
    """칠할 범주와 그 색을 정합니다(칠하지는 않음). 돌려주는 값: [(범주 번호, 이름, (R, G, B))] 번호 순.

    범주 색: category_colors 에 있으면 그 색(스포이트로 찍은 표본색), 없으면 그 범주에 든 원본 픽셀의 평균색
    (새 색을 만들지 않음). 배경 범주, 픽셀도 색도 없는 범주는 넣지 않습니다. alpha = 0 이면 빈 목록입니다.
    평균색은 img(아직 칠하지 않은 원본 복사본)에서 셉니다.
    """
    n = len(names)
    if cat.size and int(cat.max()) >= n:
        raise ValueError("category_labels 의 값(최대 %d)이 범주 수(%d)를 벗어납니다." % (int(cat.max()), n))
    bg = {background} if isinstance(background, str) else set(background or ())
    given = {}
    for i, name in enumerate(names):
        if name not in bg and colors is not None and name in colors:
            given[i] = _check_color(colors[name], "범주 '%s'" % (name,))
    if alpha <= 0.0:
        return []
    need = [i for i, name in enumerate(names) if name not in bg and i not in given]
    means = _category_means(img, cat, need) if need else {}
    legend = []
    for i, name in enumerate(names):
        if name in bg:
            continue
        c = given.get(i, means.get(i))
        if c is None:
            continue
        legend.append((i, name, c))
    return legend


def _overlay_categories(out, cat, names, colors, background, alpha):
    """배경이 아닌 범주 픽셀을 범주 색으로 칠합니다(out 을 고침). 돌려주는 값: 안내 상자에 쓸 [(이름, 색)].

    범주 색은 _category_legend 가 정합니다. 새 값 = round(원래 값 × (1 - alpha) + 범주 색 × alpha).
    alpha = 1 이면 범주 색 그대로(분류 지도). alpha = 0 이면 아무것도 칠하지 않고 안내 상자에도 넣지 않습니다.
    draw_qa 는 이름을 안내 상자에 쓴 범주만 칠하려고 _category_legend 와 _paint_categories 를 따로 부릅니다.
    """
    legend = _category_legend(out, cat, names, colors, background, alpha)
    _paint_categories(out, cat, {i: c for i, _, c in legend}, len(names), alpha)
    return [(name, c) for _, name, c in legend]


def _paint_categories(out, cat, col, n, alpha):
    """범주 번호 → 색 col 의 범주 픽셀을 칠합니다(out 을 고침). n = 범주 수(category_names 의 길이)."""
    if not col or alpha <= 0.0:
        return
    size = max(n, 1)
    paint = np.zeros(size, dtype=bool)
    lut = np.zeros((size, 3), dtype=np.uint8)
    for i, c in col.items():
        paint[i] = True
        lut[i] = c
    blend = None
    if alpha < 1.0:
        values = np.arange(256, dtype=np.float64)
        blend = np.zeros((size, 3, 256), dtype=np.uint8)
        for i, c in col.items():
            for ch in range(3):
                blend[i, ch] = np.clip(np.rint(values * (1.0 - alpha) + c[ch] * alpha), 0, 255).astype(np.uint8)
    small = size <= 256                         # 범주 번호가 8비트에 들면 cv2 표(LUT)로 빠르게 칠합니다
    if small:
        paint8 = np.zeros(256, dtype=np.uint8)
        paint8[:size] = paint * 255
        luts8 = [np.zeros(256, dtype=np.uint8) for _ in range(3)]
        for ch in range(3):
            luts8[ch][:size] = lut[:, ch]
    step = _rows_per_chunk(out.shape[1])
    for a in range(0, out.shape[0], step):
        c = cat[a:a + step]
        part = out[a:a + step]
        if blend is None and small:
            c8 = c if c.dtype == np.uint8 else c.astype(np.uint8)
            mask = cv2.LUT(c8, paint8)
            if not cv2.countNonZero(mask):
                continue
            colour = cv2.merge([cv2.LUT(c8, luts8[ch]) for ch in range(3)])
            cv2.copyTo(colour, mask, part)
            continue
        sel = paint[c]
        if not sel.any():
            continue
        if blend is None:
            np.copyto(part, lut[c], where=sel[..., None])
        else:
            cs = c[sel]
            vals = part[sel]
            for ch in range(3):
                vals[:, ch] = blend[cs, ch, vals[:, ch]]
            part[sel] = vals


# ---------------------------------------------------------------------------
# 왼쪽 위 안내 상자(주의 줄 + 범주 이름)
# ---------------------------------------------------------------------------

def _wrap_banner_line(text, fits):
    """text 를 fits(조각) 가 참인 조각들로 나눕니다. 단어 사이에서 나누고, 한 단어가 너무 길면 글자 사이에서."""
    if fits(text):
        return [text]
    pieces = []
    current = ""
    for word in text.split():
        candidate = word if not current else current + " " + word
        if fits(candidate):
            current = candidate
            continue
        if current:
            pieces.append(current)
            current = ""
        if fits(word):
            current = word
            continue
        for ch in word:                      # 한 단어가 한 줄보다 길 때: 글자 사이에서 나눕니다
            if current and not fits(current + ch):
                pieces.append(current)
                current = ""
            current += ch
    if current:
        pieces.append(current)
    return pieces or [text]


def _shorten_to_fit(text, fits):
    """text 가 fits 에 맞지 않으면 끝을 줄이고 '…' 를 붙입니다(최소 한 글자 + '…')."""
    if fits(text):
        return text
    cut = text
    while len(cut) > 1:
        cut = cut[:-1]
        if fits(cut.rstrip() + "…"):
            return cut.rstrip() + "…"
    return cut + "…"


def _notice_metrics(font_px):
    """안내 상자의 글자 크기(px)에 따른 여백·줄 간격 등(모두 px 정수)."""
    f = int(font_px)
    ascent, descent = _font(f, 400).getmetrics()
    pitch = max(f + 2, _round(1.45 * f))
    return {
        "font_px": f,
        "text_height": float(f),
        "margin": max(4, _round(0.4 * f)),           # 영상 가장자리와 상자 사이
        "pad_x": max(4, _round(0.6 * f)),            # 상자 안 좌우 여백
        "pad_y": max(3, _round(0.4 * f)),            # 상자 안 위아래 여백
        "pitch": pitch,                              # 줄 간격
        "gap": max(3, _round(0.5 * f)),              # '주의' 라벨·표본색 네모와 글 사이
        "section_gap": max(2, _round(0.3 * f)),      # 주의 줄 묶음과 범주 이름 묶음 사이
        "radius": max(2, _round(0.6 * f)),           # 상자 모서리 반지름
        "label_w": _text_width(NOTICE_LABEL, f, 600),
        "swatch": max(7, _round(0.8 * f)),           # 표본색 네모(테두리 포함) 한 변
        "swatch_border": max(1, _round(f / 14.0)),   # 네모의 검은 테두리, 그 안 흰 테두리 굵기
        "pen_dy": (pitch - (ascent + descent)) // 2,  # 줄 위끝에서 글 원점까지
    }


def _fold_cautions(entries, cap, fits):
    """줄 나눔을 마친 주의 줄들을 cap 줄(1 이상) 안으로 접습니다.

    entries : 주의마다 [줄 조각, ...]. 돌려주는 값: ([(조각, 'label' | 'cont' | 'fold')], 쓰지 못한 주의 수).
    - 다 들어가면 모두 씁니다.
    - 넘치면 첫 주의는 언제나 남기고(조각이 cap - 1 줄보다 많으면 cap - 1 줄로 줄이고 끝에 '…'), 그 뒤로 통째로
      들어가는 주의만 차례로 쓴 다음 마지막 줄에 '외 N건' 을 씁니다(주의가 하나뿐이면 cap 줄로 줄임).
    - cap 이 1 이면(아주 작은 영상) 첫 주의의 첫 줄만 씁니다('외 N건' 을 쓸 자리가 없음. N 은 돌려주는 값에 있음).
    """
    cap = max(1, int(cap))
    rows = []

    def add(pieces):
        for j, piece in enumerate(pieces):
            rows.append((piece, "label" if j == 0 else "cont"))

    def cut(pieces, n):
        if len(pieces) <= n:
            return pieces
        last = pieces[n - 1]
        while len(last) > 1 and not fits(last.rstrip() + "…"):
            last = last[:-1]
        return pieces[:n - 1] + [last.rstrip() + "…"]

    total = sum(len(e) for e in entries)
    if total <= cap:
        for e in entries:
            add(e)
        return rows, 0
    if len(entries) == 1:
        add(cut(entries[0], cap))
        return rows, 0
    if cap == 1:
        add(cut(entries[0], 1))
        return rows, len(entries) - 1
    first = cut(entries[0], cap - 1)
    add(first)
    used = len(first)
    k = 1
    while k < len(entries) and used + len(entries[k]) <= cap - 1:
        add(entries[k])
        used += len(entries[k])
        k += 1
    hidden = len(entries) - k
    rows.append((NOTICE_FOLD % hidden, "fold"))
    return rows, hidden


def _notice_layout(shape, cautions, categories=()):
    """안내 상자를 어떤 크기로 어디에 쓸지 정합니다(그리지는 않음).

    cautions   : 주의 줄(이유 글) 목록. 줄마다 앞에 '주의' 라벨이 붙습니다.
    categories : [(범주 이름, (R, G, B))]. 줄마다 '표본색 네모 + 이름'.

    규칙
        0) 글꼴(Pretendard)에 없는 글자는 MISSING_GLYPH('?')로 바꿔 씁니다(빈 네모 대신).
        1) 기본 글자 크기 f0 = qa_style(shape, None) 의 font_px(영상 긴 변 / 40 을 [10, 긴 변 / 25] 로, 11 px 이상).
        2) 주의 줄(라벨 포함)이나 범주 줄이 (영상 너비 - 양쪽 여백)를 넘거나, min(주의 수, BANNER_MAX_LINES) 줄과
           범주 줄을 합친 상자(위 여백 포함)가 영상 높이 × BANNER_TARGET_HEIGHT_FRACTION 을 넘으면 글자를 5 %
           씩(적어도 1 px) 줄입니다. 하한은 max(11 px, f0 × BANNER_MIN_SCALE)(f0 가 그보다 작으면 f0)입니다.
        3) 그 크기에서도 너비를 넘는 주의 줄은 _wrap_banner_line 으로 나눕니다(이어지는 줄은 라벨 없이 들여 씀).
           너비를 넘는 범주 이름은 끝을 '…' 로 줄입니다.
        4) 영상 높이 × BANNER_MAX_HEIGHT_FRACTION 에 들어가는 줄 수를 n 이라 합니다(한 줄도 안 들면 n = 1: 첫 줄
           하나만 씀). 꼭 남기는 것은 첫 주의 한 줄이고, 나머지 자리는 범주 이름이 '외 N건' 줄보다 먼저입니다
           (칠한 색마다 이름이 있어야 하고, 주의 내용은 화면·콘솔에도 있으므로).
           - 1 + 범주 수 ≤ n 이면 범주 줄을 모두 쓰고, 주의 줄은 min(BANNER_MAX_LINES, n - 범주 수) 줄 안으로
             _fold_cautions 로 접습니다('외 N건'. 한 줄뿐이면 첫 주의 한 줄만).
           - 아니면 주의 줄은 첫 주의 한 줄이고, 범주 줄은 남은 줄 수 안에서 앞에서부터 쓰고 마지막 줄을
             CATEGORY_FOLD('외 N개 범주는 칠하지 않았습니다')로 씁니다. 이름을 쓰지 못한 범주는 칠하지 않습니다
             (draw_qa 가 'shown_categories' 만 칠함).
        5) 접은 줄('외 N건', CATEGORY_FOLD)이 너비에 들지 않으면 그 줄은 쓰지 않습니다. 다른 줄이 너비에 들지
           않거나 상자가 영상 높이를 넘으면(아주 작은 영상) 상자를 그리지 않습니다(box = None). 글자가 영상
           밖으로 나가 잘리는 일은 없습니다.

    돌려주는 값: {'rows': [줄 dict], 'box': (x0, y0, x1, y1) 또는 None, 'lines': [(주의 글, x, 글 원점 y)],
                 'hidden': 쓰지 못한 주의 수, 'hidden_categories': 이름을 쓰지 못한(칠하지 않을) 범주 수,
                 'shown_categories': 이름을 쓴 범주의 순번 목록(categories 안의 자리), 그리고 _notice_metrics 값}.
    줄 dict: {'kind': 'label'|'cont'|'fold'|'category'|'category_fold', 'top', 'pen_y', 'text', 'text_x',
              'label_x'(주의 첫 줄만), 'swatch'((x, y, 한 변), 범주 줄만), 'color'(범주 줄만),
              'category_index'(범주 줄만)}.
    """
    height, width = int(shape[0]), int(shape[1])
    cautions = [_drawable(t, 400) for t in cautions]
    cats = [(_drawable(str(name), 400), c) for name, c in categories]
    h0 = qa_style((height, width), None, None)["text_height"]
    f0 = max(MIN_FONT_PX, _round(h0))
    f_min = min(f0, max(MIN_FONT_PX, _round(h0 * BANNER_MIN_SCALE)))
    n_c = min(len(cautions), BANNER_MAX_LINES)
    n_k = len(cats)

    def box_height(m, rows_c, rows_k):
        gap = m["section_gap"] if rows_c and rows_k else 0
        return 2 * m["pad_y"] + (rows_c + rows_k) * m["pitch"] + gap

    def fits(m):
        f = m["font_px"]
        avail = width - 2 * m["margin"] - 2 * m["pad_x"]
        if any(m["label_w"] + m["gap"] + _text_width(t, f, 400) > avail for t in cautions):
            return False
        if any(m["swatch"] + m["gap"] + _text_width(name, f, 400) > avail for name, _ in cats):
            return False
        return m["margin"] + box_height(m, n_c, n_k) <= height * BANNER_TARGET_HEIGHT_FRACTION

    f = f0
    m = _notice_metrics(f)
    while f > f_min and not fits(m):
        f = max(f_min, min(f - 1, int(f * 0.95)))
        m = _notice_metrics(f)

    avail = width - 2 * m["margin"] - 2 * m["pad_x"]
    avail_text = avail - m["label_w"] - m["gap"]
    avail_name = avail - m["swatch"] - m["gap"]

    def fits_text(t):
        return _text_width(t, f, 400) <= avail_text

    def fits_name(t):
        return _text_width(t, f, 400) <= avail_name

    entries = [_wrap_banner_line(t, fits_text) for t in cautions]
    room = height * BANNER_MAX_HEIGHT_FRACTION
    gap = m["section_gap"] if cautions and cats else 0
    n_fit = int((room - m["margin"] - 2 * m["pad_y"] - gap) // m["pitch"])
    n_rows = max(1, n_fit)                       # 높이 비율 안에 한 줄도 안 들면 첫 줄 하나만
    caution_rows, hidden = ([], 0)
    if entries:
        # 첫 주의 한 줄만 꼭 남기고, 나머지 자리는 범주 이름에 먼저 줍니다('외 N건' 줄보다 범주 이름이 먼저).
        cap_c = min(BANNER_MAX_LINES, n_rows - n_k) if 1 + n_k <= n_rows else 1
        caution_rows, hidden = _fold_cautions(entries, cap_c, fits_text)
        # 접은 줄이 너비에 들지 않으면 쓰지 않습니다(쓰지 못한 주의 수는 'hidden' 에 그대로 남음).
        caution_rows = [(t, k) for t, k in caution_rows if k != "fold" or fits_text(t)]
    cat_rows = []                                # (글, 색 또는 None, 범주 순번 또는 None)
    hidden_k = 0
    if n_k:
        left = n_rows - len(caution_rows)
        names = [(_shorten_to_fit(name, fits_name), c) for name, c in cats]
        if n_k <= left:
            cat_rows = [(t, c, j) for j, (t, c) in enumerate(names)]
        else:
            shown = max(0, left - 1)
            fold = CATEGORY_FOLD % (n_k - shown)
            if left >= 1 and not fits_name(fold):
                shown = left                     # 접은 줄을 쓸 수 없으면 그 자리에도 이름을 씁니다
                fold = None
            hidden_k = n_k - shown
            cat_rows = [(t, c, j) for j, (t, c) in enumerate(names[:shown])]
            if fold is not None and left >= 1:
                cat_rows.append((fold, None, None))

    bx0 = by0 = m["margin"]
    x_label = bx0 + m["pad_x"]
    x_text = x_label + m["label_w"] + m["gap"]
    x_name = x_label + m["swatch"] + m["gap"]
    rows = []
    y = by0 + m["pad_y"]
    right = 0
    for text, kind in caution_rows:
        row = {"kind": kind, "top": y, "pen_y": y + m["pen_dy"], "text": text, "text_x": x_text}
        if kind == "label":
            row["label_x"] = x_label
        rows.append(row)
        right = max(right, x_text + _text_width(text, f, 400))
        y += m["pitch"]
    if caution_rows and cat_rows:
        y += m["section_gap"]
    for name, c, j in cat_rows:
        row = {"kind": "category" if c is not None else "category_fold", "top": y, "pen_y": y + m["pen_dy"],
               "text": name, "text_x": x_name}
        if c is not None:
            row["swatch"] = (x_label, y + (m["pitch"] - m["swatch"]) // 2, m["swatch"])
            row["color"] = tuple(int(v) for v in c)
            row["category_index"] = j
        rows.append(row)
        right = max(right, x_name + _text_width(name, f, 400))
        y += m["pitch"]
    box = (bx0, by0, right + m["pad_x"], y + m["pad_y"]) if rows else None
    # 영상 안에 들지 않는 상자(아주 작은 영상)는 그리지 않습니다. 잘린 글자를 그리지 않으려는 것입니다.
    if box is not None and (box[2] > width - m["margin"] or box[3] > height):
        rows, box = [], None
        hidden, hidden_k = len(cautions), n_k
    out = dict(m)
    out["rows"] = rows
    out["box"] = box
    out["lines"] = [(r["text"], r["text_x"], r["pen_y"]) for r in rows if r["kind"] in ("label", "cont", "fold")]
    out["hidden"] = hidden
    out["hidden_categories"] = hidden_k
    out["shown_categories"] = [r["category_index"] for r in rows if r["kind"] == "category"]
    return out


def _banner_layout(shape, lines):
    """주의 줄만 있을 때의 _notice_layout(예전 이름. 시험과 예전 코드가 씁니다)."""
    return _notice_layout(shape, lines, ())


def _place_labels(lab, shapes, marks_by_label, numbers, style, tags=(), lay=None):
    """번호 알약과 뺀 물체 이유 알약의 자리를 정합니다(그리지는 않음).

    lab, shapes     : 라벨 영상과 _object_shapes(lab).
    marks_by_label  : _flags_by_label(flags). numbers : draw_qa 의 numbers.
    style           : qa_style 값. tags : [(이유 글, 사각형)] 뺀 물체 이유 알약(경계 상자 안 왼쪽 위 자리).
    lay             : _notice_layout 값(없으면 None).

    1) 번호 알약: _number_pill_rect(물체를 PILL_MAX_COVER, 분리 의심은 SUSPECT_MAX_COVER 보다 많이 가리지 않게).
    2) 안내 상자(lay['box'])와 상자 둘레 여유(gap) 안에 걸리는 알약은 _away_from_box 로 상자 바로 아래나
       오른쪽으로 옮깁니다. 그래서 알약 글자와 상자 글자는 겹치지 않고, 알약이 상자에 가려지지도 않습니다.
    사각형은 (x, y, 너비, 높이, 글자 크기)입니다.
    돌려주는 값: (tags [(이유 글, 사각형)], pills [(글, 사각형, 분리 의심인가)]).
    """
    pills = []
    reach = style["outline_white"] // 2 + style["outline_black"]     # 윤곽 띠가 물체 밖으로 나온 너비
    for k, contours, anchor, area in shapes:
        marks = marks_by_label.get(k, ())
        suspect = SUSPECT_FLAG in marks
        if suspect:
            mark = SUSPECT_MARK
        else:
            mark = CAUTION_MARK if any(f in marks for f in CAUTION_FLAGS) else ""
        text = (str(k) + mark) if numbers else mark
        if not text:
            continue
        centre = (anchor[0] + 0.5, anchor[1] + 0.5)
        limit = SUSPECT_MAX_COVER if suspect else PILL_MAX_COVER
        rect = _number_pill_rect(lab, k, area, contours, text, centre, style["font_px"], limit, reach)
        pills.append((text, rect, suspect))
    tags = list(tags)
    box = lay["box"] if lay else None
    if box is None:
        return tags, pills
    gap = _box_gap(lay)
    guard = (box[0] - gap, box[1] - gap, box[2] - box[0] + 2 * gap, box[3] - box[1] + 2 * gap)
    items = [(t, r, None) for t, r in tags] + pills
    hit = [i for i, it in enumerate(items) if _rects_overlap(it[1][:4], guard)]
    taken = [it[1][:4] for i, it in enumerate(items) if i not in hit]
    for i in hit:
        t, r, s = items[i]
        r = _away_from_box(r, box, lab.shape, taken, gap)
        taken.append(r[:4])
        items[i] = (t, r, s)
    return [(t, r) for t, r, s in items if s is None], [it for it in items if it[2] is not None]


def _box_gap(lay):
    """안내 상자와 알약 사이에 두는 여유(px)."""
    return max(2, int(lay["margin"]) // 2)


def _draw_text(img, text, x, pen_y, font_px, weight, color):
    """글 원점 (x, pen_y)에 글을 단색으로 씁니다(글자 모양의 덮임 정도로 섞음)."""
    mask, dx, dy = _text_ink(text, font_px, weight)
    _blend(img, x + dx, pen_y + dy, mask, color)


def _draw_notice(img, lay):
    """_notice_layout 대로 왼쪽 위 안내 상자를 그립니다(img 를 고침)."""
    if not lay or lay["box"] is None:
        return
    x0, y0, x1, y1 = lay["box"]
    _shade_round_rect(img, x0, y0, x1 - x0, y1 - y0, lay["radius"], LABEL_BG_COLOR, LABEL_BG_ALPHA)
    f = lay["font_px"]
    for row in lay["rows"]:
        if "label_x" in row:
            _draw_text(img, NOTICE_LABEL, row["label_x"], row["pen_y"], f, 600, BANNER_COLOR)
        if "swatch" in row:
            sx, sy, s = row["swatch"]
            b = lay["swatch_border"]
            ones = np.ones((s, s), dtype=np.uint8) * 255
            _blend(img, sx, sy, ones, HALO_COLOR)                                   # 바깥 검은 테두리
            _blend(img, sx + b, sy + b, ones[:s - 2 * b, :s - 2 * b], BANNER_COLOR)  # 흰 테두리
            _blend(img, sx + 2 * b, sy + 2 * b, ones[:s - 4 * b, :s - 4 * b], row["color"])   # 표본색
        _draw_text(img, row["text"], row["text_x"], row["pen_y"], f, 400, BANNER_COLOR)


# ---------------------------------------------------------------------------
# 예전 글자 테두리 도우미(지금 그림에는 쓰지 않지만 지우지 않고 남겨 둡니다)
# ---------------------------------------------------------------------------

def _halo_kernel(radius):
    """반지름 radius px 의 원판(테두리를 넓힐 때 쓰는 구조 요소)."""
    kernel = _HALO_KERNELS.get(radius)
    if kernel is None:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1, 2 * radius + 1))
        _HALO_KERNELS[radius] = kernel
    return kernel


def _draw_text_halo(img, text, org, scale, thick, halo):
    """cv2.putText 글자 둘레의 어두운 테두리(HALO_COLOR)만 그립니다(글자 자체는 그리지 않음). img 를 고칩니다.

    지금 QA 그림의 글자는 Pretendard 를 알약·안내 상자 바탕 위에 쓰므로 이 도우미를 쓰지 않습니다(DESIGN 1장
    '글자 그림자 금지'와도 겹치지 않게). cv2.putText 글자에 테두리가 꼭 필요한 다른 코드를 위해 남겨 둡니다.

    org 는 cv2.putText 의 기준점(글자 줄의 왼쪽 아래)입니다. 글자와 같은 글꼴·크기·굵기·자리로 작은 판에
    글자 모양을 그리고(LINE_AA 의 0~255 덮임 정도), 이것을 반지름 halo px 의 원판으로 넓힌(cv2.dilate, 이웃
    최댓값) 값을 불투명도로 HALO_COLOR 를 섞습니다. 그래서 테두리는 글자와 같은 자리에서 글자 둘레로
    halo px 씩 넓습니다. 굵기를 키운 cv2.putText 로 그리지 않는 까닭: OpenCV 5.x 의 cv2.putText 는 굵기 2 이상을
    모두 같은 굵은 글꼴로 그려서, 굵기를 키운 테두리는 글자에 덮이거나 어긋난 검정 글자가 되기 때문입니다.
    """
    x, y = int(org[0]), int(org[1])
    (tw, th), base = cv2.getTextSize(text, _FONT, scale, thick)
    pad = 2 * halo + max(2, th // 4) + 2
    while True:
        x0, y0 = x - pad, y - th - pad
        mask = np.zeros((th + base + 2 * pad, tw + 2 * pad), dtype=np.uint8)
        cv2.putText(mask, text, (x - x0, y - y0), _FONT, scale, 255, thick, cv2.LINE_AA)
        # 글자가 판 가장자리(테두리 폭 안)에 닿으면 넓힌 테두리가 판 밖으로 잘리므로 판을 키워 다시 그립니다.
        e = halo + 1
        touches = mask[:e].any() or mask[-e:].any() or mask[:, :e].any() or mask[:, -e:].any()
        if not touches or pad > 4 * (tw + th + base + halo):
            break
        pad *= 2
    ring = cv2.dilate(mask, _halo_kernel(int(halo)))
    height, width = img.shape[:2]
    ix0, iy0 = max(0, x0), max(0, y0)
    ix1, iy1 = min(width, x0 + mask.shape[1]), min(height, y0 + mask.shape[0])
    if ix0 >= ix1 or iy0 >= iy1:
        return
    a = ring[iy0 - y0:iy1 - y0, ix0 - x0:ix1 - x0]
    sel = a > 0
    if not sel.any():
        return
    part = img[iy0:iy1, ix0:ix1]
    alpha = a[sel].astype(np.float32)[:, None] / 255.0
    vals = part[sel].astype(np.float32)
    dark = np.asarray(HALO_COLOR, dtype=np.float32)[None, :]
    part[sel] = np.clip(np.rint(vals * (1.0 - alpha) + dark * alpha), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# 공개 함수
# ---------------------------------------------------------------------------

def draw_qa(rgb, labels, *, numbers=True, flags=None, excluded=None, category_labels=None,
            category_names=None, category_colors=None, category_background=("배경",), alpha=1.0,
            line_width=None, banner=None):
    """원본 위에 물체 분리 결과를 그린 QA 그림을 만듭니다(SPEC 11장 'QA/<원본 이름>_QA.jpg').

    그림 규칙은 docs/DESIGN.md 2.4 를 따릅니다(모듈 설명 참고). 색은 흰·검과 사진에서 찍은 표본색뿐이고,
    노랑·주황 같은 새 색을 쓰지 않습니다.

    매개변수
        rgb      : (H, W, 3) uint8 원본 영상. 바꾸지 않습니다(복사본에 그립니다).
        labels   : (H, W) 물체 라벨 영상(0 = 배경, 1 부터 물체 번호). pipeline.analyze_image 나
                   separate_objects 의 'labels' 를 그대로 넣습니다. 바꾸지 않습니다.
        numbers  : True 이면 물체마다 라벨 번호를 물체 안쪽(경계에서 가장 먼 픽셀)에 알약으로 씁니다
                   (흰 글자 600 + 검정 60 % 알약). False 이면 번호를 쓰지 않고, 주의 물체의 '!' 와 분리 의심의
                   '?' 만 알약에 씁니다. 알약이 그 물체를 PILL_MAX_COVER(분리 의심은 SUSPECT_MAX_COVER)보다 많이
                   가리면 그 물체의 글자만 줄이고(11 px 까지), 그래도 가리면 물체 바깥 옆에 둡니다. 안내 상자와
                   겹치는 알약은 상자 바로 아래나 오른쪽으로 옮깁니다.
        flags    : 주의 표시. pipeline 의 'objects' 목록([{'label': 번호, 'flags': ['split', 'edge']}, ...])
                   또는 {번호: ['split', ...]}. 'split'(분리로 생긴 물체), 'edge'(테두리에 닿음)는 윤곽을
                   흰·검 점선으로 그리고 번호 옆에 '!' 를 붙입니다. 'split_suspect'(분리 의심. 예: 세 알·네 알
                   덩어리 가운데에 따로 남은 쐐기 조각)도 같은 점선이고, 번호 옆에는 '!' 대신 '?' 를 붙입니다.
                   분리 의심 물체의 알약은 다른 번호보다 나중에 써서 가려지지 않게 합니다.
                   다른 표시 이름은 무시합니다.
        excluded : 뺀 물체(측정하지 않은 물체). 보통 윤곽보다 가늘고 점이 짧은 흰·검 점선으로 그립니다.
                   - pipeline 의 'excluded' 목록([{'reason': 'edge'|'small', 'bbox': [x, y, 너비, 높이]}, ...]):
                     물체의 픽셀은 라벨 영상에 남아 있지 않으므로 경계 상자 바깥에 점선 사각형을 그리고,
                     상자 안 왼쪽 위에 이유를 작은 알약으로 적습니다(EXCLUDED_TAGS: '테두리', '작음').
                   - 또는 (H, W) 라벨 영상(뺀 물체만 번호가 있는 영상): 물체마다 바깥 윤곽을 점선으로 그립니다.
        category_labels, category_names : 표본색 분류 결과(classify_by_samples 의 (labels, names)).
                   주면 배경 범주가 아닌 픽셀을 범주 색으로 칠합니다(물체 밖의 픽셀도 범주대로. 분류가 어디를
                   물체로 봤는지 보이도록). 칠한 범주는 왼쪽 위 안내 상자에 '표본색 네모(흰·검 테두리) + 이름'
                   줄로 적습니다. 상자에 이름을 쓰지 못한 범주는 칠하지 않고, 마지막 범주 줄에 CATEGORY_FOLD
                   ('외 N개 범주는 칠하지 않았습니다')를 씁니다. 글꼴에 없는 글자는 '?' 로 바꿔 씁니다.
        category_colors     : {범주 이름: (R, G, B)}. 스포이트로 찍은 표본색을 넣습니다. 없는 범주는 그 범주에
                   든 원본 픽셀의 평균색으로 칠합니다(새 색을 만들지 않음, DESIGN 2.4 '표본색 그대로').
        category_background : 칠하지 않을 범주 이름(하나 또는 여럿). 기본 '배경'.
        alpha    : 범주 색의 불투명도(0~1). 기본 1.0 입니다. 표본색은 그 범주 픽셀의 원래 색과 비슷하므로
                   반투명하게 겹치면 칠한 곳이 원본과 거의 구별되지 않습니다. 그래서 기본은 범주 픽셀을
                   표본색으로 칠한 분류 지도(불투명)입니다. 1 보다 작게 주면 round(원래 값 × (1 - alpha) +
                   범주 색 × alpha) 로 섞고, 0 이면 칠하지 않습니다(안내 상자에도 범주를 쓰지 않음).
        line_width : 선 굵기(px). None 이면 qa_style 의 규칙으로 영상·물체 크기에 맞춥니다. 흰 선은
                   2 × floor(선 굵기 / 2) px(최소 2), 그 바깥 검은 선은 그 절반입니다(물체 안쪽에는 검은 선 없음).
        banner   : 그림 전체에 걸린 주의(SPEC 11장의 '축척 없음' 등). 문자열 하나 또는 여러 줄의 목록.
                   줄마다 이유 한 줄입니다. 왼쪽 위 안내 상자(검정 60 % 둥근 사각형)에 줄마다 '주의'
                   (NOTICE_LABEL, SemiBold 600)를 자동으로 붙이고 그 뒤에 이유(Regular 400)를 흰 글자로 씁니다.
                   한국어를 받습니다(예전 영문 ASCII 줄도 그대로 받습니다). 줄바꿈·제어 문자가 있으면
                   ValueError 입니다. 줄 앞의 '주의:' 는 지웁니다(두 번 쓰지 않게). None 이나 빈 목록이면 주의
                   줄을 쓰지 않습니다. 글자 크기 줄이기·줄 나눔·'외 N건' 접기는 모듈 설명과 _notice_layout 의
                   규칙을 따릅니다. 첫 줄은 접어도 언제나 남습니다.

    그리는 순서: 범주 지도 → 뺀 물체 점선(검은 띠, 흰 칸) → 물체 윤곽(먼저 모든 물체의 검은 띠, 그다음 흰 선·
    흰 칸. 이웃 물체의 검은 띠가 흰 선을 끊지 않게) → 안내 상자 → 뺀 물체 이유 알약 → 번호 알약 → 분리 의심 알약.
    알약 자리는 상자를 그리기 전에 정하고, 상자와 겹치는 알약은 상자 밖으로 옮기므로 알약 글자와 상자 글자가
    겹치지 않습니다. 윤곽은 물체의 바깥 경계에 걸치는 띠이고, 물체 안의 구멍 둘레는 그리지 않습니다.

    계측값은 이 그림이 아니라 원본 해상도의 라벨에서 잽니다. 이 함수는 어떤 계측값도 바꾸지 않습니다.

    돌려주는 값: (H, W, 3) uint8 RGB(새 배열).
    """
    _check_rgb(rgb)
    height, width = rgb.shape[:2]
    lab = _check_labels(labels, (height, width))
    if not isinstance(alpha, _numbers.Real) or isinstance(alpha, bool) or not (0.0 <= float(alpha) <= 1.0):
        raise ValueError("alpha 는 0~1 의 수여야 합니다. 받은 값: %r" % (alpha,))
    marks_by_label = _flags_by_label(flags)
    banner_lines = _check_banner(banner)

    out = np.array(rgb, dtype=np.uint8, copy=True)

    # 0) 범주 색(칠하기 전 원본에서 평균색을 셈)과 안내 상자 배치. 상자 자리는 알약 자리를 정할 때 씁니다.
    legend = []
    cat = None
    if category_labels is not None:
        if category_names is None:
            raise ValueError("category_labels 를 주면 category_names(범주 이름 목록)도 주어야 합니다.")
        cat = _check_labels(category_labels, (height, width), "category_labels")
        cat_names = list(category_names)
        legend = _category_legend(out, cat, cat_names, category_colors, category_background, float(alpha))
    lay = None
    if banner_lines or legend:
        lay = _notice_layout((height, width), banner_lines, [(name, c) for _, name, c in legend])

    # 1) 색 범주 지도(표본색 그대로). 안내 상자에 이름을 쓴 범주만 칠합니다(이름 없는 색을 남기지 않음).
    if legend:
        shown = set(lay["shown_categories"])
        _paint_categories(out, cat, {i: c for j, (i, _, c) in enumerate(legend) if j in shown},
                          len(cat_names), float(alpha))

    shapes = _object_shapes(lab)
    median_d = None
    if shapes:
        median_d = 2.0 * math.sqrt(float(np.median([a for _, _, _, a in shapes])) / math.pi)
    style = qa_style((height, width), median_d, line_width)
    unit = style["halo"]

    # 2) 뺀 물체: 가늘고 짧은 흰·검 점선(바깥 검은 선). 이유 알약은 6 에서 씁니다.
    tags = []                                            # (이유 글, 알약 사각형)
    if excluded is not None:
        ew, eb, edash = style["excluded_white"], style["excluded_black"], style["excluded_dash"]
        e_in, e_out = (ew + 1) // 2, ew // 2
        outlines = []                                    # (윤곽 목록, 이유 글, 알약 왼쪽 위)
        if isinstance(excluded, np.ndarray):
            ex = _check_labels(excluded, (height, width), "excluded")
            for _, contours, _, _ in _object_shapes(ex):
                outlines.append((contours, None, None))
        else:
            pad = e_in + eb + 1                          # 점선 띠가 뺀 물체의 경계 상자를 덮지 않게 띄움
            for item in excluded:
                if not isinstance(item, dict) or "bbox" not in item:
                    raise ValueError("excluded 목록의 원소는 'bbox' 를 가진 dict 여야 합니다(pipeline 의 "
                                     "'excluded'). 받은 원소: %r" % (item,))
                x, y, w, h = (int(v) for v in item["bbox"])
                x0, y0 = max(0, x - pad), max(0, y - pad)
                x1, y1 = min(width - 1, x + w - 1 + pad), min(height - 1, y + h - 1 + pad)
                tag = EXCLUDED_TAGS.get(item.get("reason"))
                corner = (x0 + pad, y0 + pad)
                outlines.append(([_rect_points(x0, y0, x1, y1).reshape(-1, 1, 2)], tag, corner))
        whites = []
        for contours, _, _ in outlines:
            b = _outline_bands(contours, (height, width), e_in, e_out, eb, edash)
            _paint_bands(out, b, 4, HALO_COLOR)
            whites.append(_white_points(b))
        for w in whites:
            _paint_points(out, w, EXCLUDED_COLOR)
        tf = style["tag_font_px"]
        for _, tag, corner in outlines:
            if tag:
                tw, th, _ = _pill_size(tag, tf)
                centre = (corner[0] + tw / 2.0, corner[1] + th / 2.0)
                tags.append((tag, _pill_rect((height, width), tag, centre, tf)))

    # 3) 물체 윤곽: 모든 검은 띠를 먼저 칠하고 그다음 흰 선(주의 물체는 흰 칸만)을 칠합니다.
    #    검은 선은 흰 선 바깥에만 있습니다(DESIGN 2.4 '흰 선 2 px + 바깥 검은 선 1 px').
    whites = []
    for k, contours, _, _ in shapes:
        marks = marks_by_label.get(k, ())
        dashed = SUSPECT_FLAG in marks or any(f in marks for f in CAUTION_FLAGS)
        b = _outline_bands(contours, (height, width), unit, unit, unit, style["dash"] if dashed else None)
        _paint_bands(out, b, 4, HALO_COLOR)
        whites.append(_white_points(b))
    for w in whites:
        _paint_points(out, w, OUTLINE_COLORS["normal"])
    del whites

    # 4) 알약 자리: 물체를 다 가리지 않게, 안내 상자와 겹치지 않게(_place_labels).
    tags, pills = _place_labels(lab, shapes, marks_by_label, numbers, style, tags, lay)

    # 5) 안내 상자(주의 줄 + 범주 이름)
    if lay is not None:
        _draw_notice(out, lay)

    # 6) 알약: 뺀 물체 이유 → 번호 → 분리 의심(맨 나중이라 이웃 번호에 가려지지 않음). 상자와는 겹치지 않습니다.
    for text, (x, y, w, h, f) in tags:
        _draw_pill(out, text, (x + w / 2.0, y + h / 2.0), f)
    for text, (x, y, w, h, f), suspect in pills:
        if not suspect:
            _draw_pill(out, text, (x + w / 2.0, y + h / 2.0), f)
    for text, (x, y, w, h, f), suspect in pills:
        if suspect:
            _draw_pill(out, text, (x + w / 2.0, y + h / 2.0), f)
    return out


def make_preview(rgb, max_side):
    """화면에 보여 줄 축소본을 만듭니다(긴 변이 max_side px 이하가 되게, 가로세로 비율 유지).

    긴 변이 이미 max_side 이하이면 원본과 같은 값의 복사본을 돌려줍니다. 줄일 때는 cv2.INTER_AREA
    (넓이 평균)를 쓰고, 새 크기는 반올림하되 1 px 보다 작아지지 않게 합니다.

    축소본은 보기 위한 것입니다. 계측(형태, 색 범주 비율, 평균 색)은 언제나 원본 해상도의 영상과 라벨에서
    합니다(SPEC 3장). 축소본에서 잰 값은 원본과 다릅니다.

    rgb      : (H, W, 3) uint8. 바꾸지 않습니다.
    max_side : 1 이상의 정수.
    돌려주는 값: (h, w, 3) uint8 새 배열.
    """
    _check_rgb(rgb)
    if isinstance(max_side, bool) or not isinstance(max_side, _numbers.Integral) or max_side < 1:
        raise ValueError("max_side 는 1 이상의 정수(px)여야 합니다. 받은 값: %r" % (max_side,))
    height, width = rgb.shape[:2]
    long_side = max(height, width)
    if long_side <= max_side:
        return np.array(rgb, copy=True)
    factor = max_side / float(long_side)
    new_w = max(1, min(int(max_side), int(round(width * factor))))
    new_h = max(1, min(int(max_side), int(round(height * factor))))
    return cv2.resize(np.ascontiguousarray(rgb), (new_w, new_h), interpolation=cv2.INTER_AREA)
