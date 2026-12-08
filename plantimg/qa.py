"""QA 그림: 물체 분리 결과를 원본 위에 윤곽과 번호로 그립니다(docs/SPEC.md 3장, 11장).

공개 함수
- draw_qa(rgb, labels, ...)   : 원본 위에 물체마다 바깥 윤곽선과 번호, 주의 표시, 뺀 물체, 색 범주(반투명)를
                                그린 (H, W, 3) uint8 RGB 영상을 돌려줍니다. 결과 폴더의 QA/<원본 이름>_QA.jpg 용입니다.
- make_preview(rgb, max_side) : 화면에 보여 줄 축소본을 만듭니다.

이 파일은 그림만 그립니다. 계측값·라벨·마스크는 읽기만 하고 바꾸지 않습니다. 계측은 언제나 원본 해상도의
라벨 영상에서 합니다(SPEC 3장). 축소본이나 QA 그림으로 계측하지 마십시오.

그림 안의 글자
    한글 글꼴 파일이 아직 묶음에 없어서 OpenCV 의 기본 글꼴(cv2.putText, Hershey)로 숫자와 영문만 씁니다.
    물체 번호는 숫자이고, 뺀 물체에는 이유를 영문 한 글자(E = 가장자리, S = 작음)로 붙입니다.
    '분리 의심'(flags 의 'split_suspect') 물체는 번호 뒤에 '?' 를 붙여 노랑(SUSPECT_COLOR)으로 씁니다
    (번호를 쓰지 않을 때는 '?' 만). 윤곽 색의 뜻은 그대로입니다.

그림 전체에 걸린 주의 줄(banner)
    왼쪽 위에 노랑 글자로 씁니다. 줄이 영상 너비를 넘거나 줄 묶음이 영상 높이의 BANNER_TARGET_HEIGHT_FRACTION
    을 넘으면 글자를 줄이고(기본 크기의 BANNER_MIN_SCALE 배까지), 그래도 너비를 넘치면 단어 사이에서 줄을
    나눕니다. 줄이 많으면 BANNER_MAX_LINES 줄까지만 쓰고 마지막 줄을 '...(+N)'(N = 끝까지 보이지 않은 주의 줄
    수)으로 씁니다. 물체 번호를 너무 가리지 않게 하려는 것입니다. 분리 의심 표시는 주의 줄 위에 씁니다.

색
    docs/DESIGN.md 가 아직 없어 아래 상수의 색은 임시 색입니다. 색을 바꿀 때는 이 파일 맨 위 상수만 고치면 됩니다.
    선과 글자에는 어두운 테두리(HALO_COLOR)를 먼저 두껍게 그리고 그 위에 색 선을 그립니다. 그래서 검정 배경
    (스캐너)과 흰 배경(잎) 모두에서 선이 보입니다.
    글자의 테두리는 굵기를 키운 글자로 그리지 않고, 글자와 같은 굵기·자리로 그린 글자 모양을 text_halo px
    넓혀(cv2.dilate) 칠합니다. OpenCV 5.x 의 cv2.putText 는 굵기 2 이상을 모두 같은 굵은 글꼴로 그려서,
    굵기를 키운 테두리는 색 글자에 덮이거나(글자 굵기 2 이상) 어긋난 검정 글자가 되기(글자 굵기 1) 때문입니다
    (_draw_text_halo).
"""

import math
import numbers as _numbers

import cv2
import numpy as np
from scipy import ndimage

__all__ = [
    "OUTLINE_COLORS",
    "EXCLUDED_COLOR",
    "HALO_COLOR",
    "TEXT_COLOR",
    "BANNER_COLOR",
    "SUSPECT_COLOR",
    "SUSPECT_FLAG",
    "SUSPECT_MARK",
    "BANNER_MAX_LINES",
    "BANNER_TARGET_HEIGHT_FRACTION",
    "BANNER_MAX_HEIGHT_FRACTION",
    "BANNER_MIN_SCALE",
    "CATEGORY_PALETTE",
    "EXCLUDED_TAGS",
    "qa_style",
    "draw_qa",
    "make_preview",
]

# ---------------------------------------------------------------------------
# 색과 모양 상수(임시. docs/DESIGN.md 가 생기면 그 토큰으로 바꿉니다). 값은 (R, G, B) 입니다.
# ---------------------------------------------------------------------------

OUTLINE_COLORS = {
    "normal": (0, 230, 255),        # 하늘색: 주의 표시가 없는 물체
    "split": (255, 60, 255),        # 자홍: 붙은 물체 분리로 생긴 물체(SPEC 5.4)
    "edge": (255, 160, 0),          # 주황: 영상 테두리에 닿은 물체(가장자리 제외를 끈 레시피)
    "split+edge": (255, 40, 40),    # 빨강: 둘 다
}
EXCLUDED_COLOR = (190, 190, 190)    # 회색 점선: 뺀 물체(가장자리·최소 면적 미만)
HALO_COLOR = (0, 0, 0)              # 선과 글자 둘레의 어두운 테두리
TEXT_COLOR = (255, 255, 255)        # 물체 번호
BANNER_COLOR = (255, 230, 0)        # 노랑: 그림 전체에 걸린 주의(예: 축척 없음). 왼쪽 위에 씁니다
SUSPECT_COLOR = BANNER_COLOR        # 노랑: '분리 의심' 물체의 번호와 '?' 표시
SUSPECT_FLAG = "split_suspect"      # flags 안의 '분리 의심' 표시 이름(pipeline 의 'objects'[i]['flags'])
SUSPECT_MARK = "?"                  # '분리 의심' 물체의 번호 뒤에 붙이는 글자(번호를 안 쓰면 이것만)
BANNER_MAX_LINES = 4                # 주의 줄을 이 줄 수까지만 씁니다. 넘치면 마지막 줄을 '...(+N)' 으로
BANNER_TARGET_HEIGHT_FRACTION = 0.10  # 주의 줄 묶음(위 여백 포함)을 이 높이(영상 높이 비율) 안에 두려고 글자를 줄입니다
BANNER_MAX_HEIGHT_FRACTION = 0.25   # 줄인 하한 크기에서도 묶음이 이 높이를 넘으면 줄 수를 줄입니다(최소 2줄)
BANNER_MIN_SCALE = 0.4              # 너비·높이에 맞추려 글자를 줄일 때의 하한(기본 글자 높이에 대한 비율, 10 px 이상)
# 색 범주 반투명 겹치기의 기본 색(배경 범주를 뺀 범주에 차례로 씁니다).
CATEGORY_PALETTE = (
    (255, 0, 0),
    (0, 200, 0),
    (0, 90, 255),
    (255, 220, 0),
    (255, 0, 200),
    (0, 220, 220),
    (255, 120, 0),
    (150, 0, 255),
)
# 뺀 물체의 이유를 나타내는 영문 한 글자
EXCLUDED_TAGS = {"edge": "E", "small": "S"}

_FONT = cv2.FONT_HERSHEY_SIMPLEX
_FONT_BASE_HEIGHT = cv2.getTextSize("0", _FONT, 1.0, 1)[0][1]   # 글자 크기 1 일 때 숫자 높이(px)
_ROW_CHUNK = 1 << 22                                            # 줄 묶음 하나의 픽셀 수(큰 영상 메모리용)
_HALO_KERNELS = {}                                              # 글자 테두리용 원판(반지름별로 한 번만 만듭니다)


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
        테두리   = 선 양쪽에 max(1, round(선 굵기 / 2)) px 씩.
        글자 높이 = 물체 지름 × 0.35 를 [10 px, 긴 변 / 25] 안으로(물체가 없으면 긴 변 / 40 을 같은 범위로).
        점선 길이 = max(4, 선 굵기 × 4) px.
        글자 테두리(text_halo) = max(1, round(글자 높이 / 10)) px. 글자 모양을 이만큼 넓혀 어둡게 칠합니다.

    돌려주는 값: {'line': 선 굵기, 'halo': 테두리 두께, 'text_height', 'font_scale', 'text_thickness',
                 'text_halo', 'dash'}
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
    halo = max(1, int(round(lw / 2.0)))
    upper = max(10.0, long_side / 25.0)
    if median_diameter is not None and median_diameter > 0:
        text_h = 0.35 * float(median_diameter)
    else:
        text_h = long_side / 40.0
    text_h = min(max(text_h, 10.0), upper)
    scale = text_h / float(_FONT_BASE_HEIGHT)
    thick = max(1, int(round(text_h / 12.0)))
    return {
        "line": lw,
        "halo": halo,
        "text_height": text_h,
        "font_scale": scale,
        "text_thickness": thick,
        "text_halo": max(1, int(round(text_h / 10.0))),
        "dash": max(4, lw * 4),
    }


# ---------------------------------------------------------------------------
# 그리기 도우미
# ---------------------------------------------------------------------------

def _rows_per_chunk(width):
    return max(1, _ROW_CHUNK // max(1, width))


def _object_areas(labels, n):
    counts = np.zeros(n + 1, dtype=np.int64)
    step = _rows_per_chunk(labels.shape[1])
    for a in range(0, labels.shape[0], step):
        counts += np.bincount(labels[a:a + step].ravel(), minlength=n + 1)[: n + 1]
    return counts


def _overlay_categories(out, cat, names, colors, background, alpha):
    """배경이 아닌 범주 픽셀에 범주 색을 섞습니다(out 을 고침).

    새 값 = round(원래 값 × (1 - alpha) + 범주 색 × alpha). 범주·채널마다 0~255 의 표(LUT)를 미리 만들어
    칠할 픽셀에만 적용합니다(큰 영상에서 빠르게 하려는 것이며 값은 위 식과 같습니다).
    """
    n = len(names)
    if cat.size and int(cat.max()) >= n:
        raise ValueError("category_labels 의 값(최대 %d)이 범주 수(%d)를 벗어납니다." % (int(cat.max()), n))
    bg = {background} if isinstance(background, str) else set(background or ())
    size = max(n, 1)
    paint = np.zeros(size, dtype=bool)
    blend = np.zeros((size, 3, 256), dtype=np.uint8)
    values = np.arange(256, dtype=np.float64)
    palette_i = 0
    for i, name in enumerate(names):
        if name in bg:
            continue
        if colors is not None and name in colors:
            col = _check_color(colors[name], "범주 '%s'" % (name,))
        else:
            col = CATEGORY_PALETTE[palette_i % len(CATEGORY_PALETTE)]
            palette_i += 1
        for ch in range(3):
            blend[i, ch] = np.clip(np.rint(values * (1.0 - alpha) + col[ch] * alpha), 0, 255).astype(np.uint8)
        paint[i] = alpha > 0.0
    if not paint.any():
        return
    step = _rows_per_chunk(out.shape[1])
    for a in range(0, out.shape[0], step):
        c = cat[a:a + step]
        sel = paint[c]
        if not sel.any():
            continue
        part = out[a:a + step]
        cs = c[sel]
        vals = part[sel]
        for ch in range(3):
            vals[:, ch] = blend[cs, ch, vals[:, ch]]
        part[sel] = vals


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


def _dashed_polyline(img, pts, color, thickness, dash, closed=True):
    """점 목록 pts((N, 2) 정수)를 따라 dash px 그리고 dash px 쉬는 점선을 그립니다."""
    pts = np.asarray(pts, dtype=np.int64).reshape(-1, 2)
    if len(pts) == 0:
        return
    if closed:
        pts = np.vstack([pts, pts[:1]])
    if len(pts) == 1:
        cv2.circle(img, (int(pts[0, 0]), int(pts[0, 1])), max(1, thickness // 2), color, -1)
        return
    seg = np.hypot(np.diff(pts[:, 0]), np.diff(pts[:, 1]))
    s = np.concatenate([[0.0], np.cumsum(seg)])
    on = (np.floor(s / dash).astype(np.int64) % 2) == 0
    start = None
    for i in range(len(pts)):
        if on[i] and start is None:
            start = i
        if (not on[i] or i == len(pts) - 1) and start is not None:
            end = i if on[i] else i
            piece = pts[start:end + 1]
            if len(piece) >= 2:
                cv2.polylines(img, [piece.reshape(-1, 1, 2).astype(np.int32)], False, color, thickness,
                              cv2.LINE_8)
            else:
                cv2.circle(img, (int(piece[0, 0]), int(piece[0, 1])), max(1, thickness // 2), color, -1)
            start = None


def _rect_points(x0, y0, x1, y1):
    """직사각형 둘레를 1 px 간격 점으로(점선 계산용)."""
    top = [(x, y0) for x in range(x0, x1 + 1)]
    right = [(x1, y) for y in range(y0 + 1, y1 + 1)]
    bottom = [(x, y1) for x in range(x1 - 1, x0 - 1, -1)]
    left = [(x0, y) for y in range(y1 - 1, y0, -1)]
    return np.array(top + right + bottom + left, dtype=np.int64)


def _halo_kernel(radius):
    """반지름 radius px 의 원판(테두리를 넓힐 때 쓰는 구조 요소)."""
    kernel = _HALO_KERNELS.get(radius)
    if kernel is None:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1, 2 * radius + 1))
        _HALO_KERNELS[radius] = kernel
    return kernel


def _draw_text_halo(img, text, org, scale, thick, halo):
    """글자 둘레의 어두운 테두리(HALO_COLOR)만 그립니다(글자 자체는 그리지 않음). img 를 고칩니다.

    org 는 cv2.putText 의 기준점(글자 줄의 왼쪽 아래)입니다. 글자와 같은 글꼴·크기·굵기·자리로 작은 판에
    글자 모양을 그리고(LINE_AA 의 0~255 덮임 정도), 이것을 반지름 halo px 의 원판으로 넓힌(cv2.dilate, 이웃
    최댓값) 값을 불투명도로 HALO_COLOR 를 섞습니다. 그래서 테두리는 글자와 같은 자리에서 글자 둘레로
    halo px 씩 넓습니다.

    굵기를 키운 cv2.putText 로 테두리를 그리지 않는 까닭: OpenCV 5.x(requirements.txt 의 고정 판 5.1)의
    cv2.putText 는 굵기 2 이상을 모두 같은 굵은 글꼴로 그립니다. 그래서 굵기를 키운 테두리는 글자 굵기가
    2 이상이면 색 글자와 픽셀까지 같아 완전히 덮이고, 글자 굵기가 1 이면 글자 폭이 다른 굵은 글꼴로 그려져
    오른쪽으로 밀린 검정 글자(유령 글자)가 됩니다.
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


def _put_text(img, text, centre, style, color):
    """centre(x, y)에 글자 가운데를 맞춰 테두리 있는 글자를 씁니다. 영상 밖으로 나가지 않게 옮깁니다.

    테두리는 _draw_text_halo 로 글자 모양을 text_halo px 넓혀 먼저 칠하고, 그 위에 같은 자리·굵기로 색 글자를
    씁니다.
    """
    scale = style["font_scale"]
    thick = style["text_thickness"]
    halo = style["text_halo"]
    (tw, th), base = cv2.getTextSize(text, _FONT, scale, thick)
    h, w = img.shape[:2]
    x = int(round(centre[0] - tw / 2.0))
    y = int(round(centre[1] + th / 2.0))
    x = min(max(x, halo), max(halo, w - tw - halo))
    y = min(max(y, th + halo), max(th + halo, h - base - halo))
    _draw_text_halo(img, text, (x, y), scale, thick, halo)
    cv2.putText(img, text, (x, y), _FONT, scale, color, thick, cv2.LINE_AA)


def _outline_key(marks):
    split = "split" in marks
    edge = "edge" in marks
    if split and edge:
        return "split+edge"
    if split:
        return "split"
    if edge:
        return "edge"
    return "normal"


# ---------------------------------------------------------------------------
# 공개 함수
# ---------------------------------------------------------------------------

def draw_qa(rgb, labels, *, numbers=True, flags=None, excluded=None, category_labels=None,
            category_names=None, category_colors=None, category_background=("배경",), alpha=0.35,
            line_width=None, banner=None):
    """원본 위에 물체 분리 결과를 그린 QA 그림을 만듭니다(SPEC 11장 'QA/<원본 이름>_QA.jpg').

    매개변수
        rgb      : (H, W, 3) uint8 원본 영상. 바꾸지 않습니다(복사본에 그립니다).
        labels   : (H, W) 물체 라벨 영상(0 = 배경, 1 부터 물체 번호). pipeline.analyze_image 나
                   separate_objects 의 'labels' 를 그대로 넣습니다. 바꾸지 않습니다.
        numbers  : True 이면 물체마다 라벨 번호를 물체 안쪽(경계에서 가장 먼 픽셀)에 씁니다.
        flags    : 주의 표시. pipeline 의 'objects' 목록([{'label': 번호, 'flags': ['split', 'edge']}, ...])
                   또는 {번호: ['split', ...]}. 'split'(분리로 생긴 물체), 'edge'(테두리에 닿음)는 윤곽 색을
                   OUTLINE_COLORS 의 해당 색으로 바꿉니다. 'split_suspect'(분리 의심. 예: 세 알·네 알 덩어리
                   가운데에 따로 남은 쐐기 조각)는 윤곽 색을 바꾸지 않고, 번호 뒤에 '?' 를 붙여 번호와 함께
                   노랑(SUSPECT_COLOR)으로 씁니다(numbers=False 이면 '?' 만 같은 자리에 씁니다). 의심 물체의
                   표시는 다른 번호와 주의 줄보다 나중에 써서 가려지지 않게 합니다. 다른 표시 이름은 무시합니다.
        excluded : 뺀 물체. 회색 점선(EXCLUDED_COLOR)으로 그립니다.
                   - pipeline 의 'excluded' 목록([{'reason': 'edge'|'small', 'bbox': [x, y, 너비, 높이]}, ...]):
                     물체의 픽셀은 라벨 영상에 남아 있지 않으므로 경계 상자를 점선 사각형으로 그리고,
                     상자 왼쪽 위에 이유를 영문 한 글자(EXCLUDED_TAGS: E 가장자리, S 작음)로 적습니다.
                   - 또는 (H, W) 라벨 영상(뺀 물체만 번호가 있는 영상): 물체마다 바깥 윤곽을 점선으로 그립니다.
        category_labels, category_names : 표본색 분류 결과(classify_by_samples 의 (labels, names)).
                   주면 배경 범주가 아닌 픽셀에 범주 색을 alpha 로 반투명하게 겹칩니다. 물체 밖의 픽셀도
                   범주대로 칠합니다(분류가 어디를 물체로 봤는지 보이도록).
        category_colors     : {범주 이름: (R, G, B)}. 없는 범주는 CATEGORY_PALETTE 를 차례로 씁니다.
        category_background : 칠하지 않을 범주 이름(하나 또는 여럿). 기본 '배경'.
        alpha    : 범주 색의 불투명도(0~1).
        line_width : 선 굵기(px). None 이면 qa_style 의 규칙으로 영상·물체 크기에 맞춥니다.
        banner   : 그림 전체에 걸린 주의 표시(SPEC 11장의 '축척 없음' 등). 문자열 하나 또는 여러 줄의 목록.
                   왼쪽 위부터 한 줄씩 노랑(BANNER_COLOR) 글자로 씁니다. 글자 높이는 물체 크기와 상관없이
                   영상 긴 변에 맞춥니다(qa_style 의 '물체가 없을 때' 규칙). 한글 글꼴이 없어 영문·숫자·기호
                   (ASCII)만 받습니다. 다른 글자가 있으면 ValueError 입니다. None 이나 빈 목록이면 아무것도
                   쓰지 않습니다(예전과 같은 그림).
                   줄이 영상 너비를 넘거나 줄 묶음이 영상 높이의 BANNER_TARGET_HEIGHT_FRACTION 을 넘으면 모든
                   줄의 글자를 함께 줄입니다(기본 높이의 BANNER_MIN_SCALE 배, 10 px 아래로는 줄이지 않음). 그래도
                   너비를 넘는 줄은 단어 사이(단어가 너무 길면 글자 사이)에서 나눕니다. 나눈 줄까지 세어
                   BANNER_MAX_LINES 줄(하한 크기에서도 영상 높이의 BANNER_MAX_HEIGHT_FRACTION 에 다 들어가지
                   않으면 들어가는 줄 수, 최소 2)을 넘으면 앞의 줄들과 마지막 '...(+N)' 줄을 씁니다
                   (N = 끝까지 보이지 않은 주의 줄 수).

    그리는 순서: 범주 겹치기 → 뺀 물체 점선 → 물체 윤곽(먼저 모든 테두리, 그다음 색 선) → 번호 → 주의 줄 →
    분리 의심 표시(번호 + '?'. 주의 줄 글자에도 가려지지 않게 맨 나중).
    윤곽은 물체의 바깥 경계 픽셀을 잇는 선이고, 선 굵기의 절반쯤이 물체 안팎으로 걸칩니다.
    물체 안의 구멍 둘레는 그리지 않습니다.

    그림 안 글자는 숫자와 영문만 씁니다(한글 글꼴 파일이 아직 없어 cv2.putText 의 기본 글꼴을 씁니다).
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

    # 1) 색 범주 겹치기
    if category_labels is not None:
        if category_names is None:
            raise ValueError("category_labels 를 주면 category_names(범주 이름 목록)도 주어야 합니다.")
        cat = _check_labels(category_labels, (height, width), "category_labels")
        _overlay_categories(out, cat, list(category_names), category_colors, category_background,
                            float(alpha))

    shapes = _object_shapes(lab)
    median_d = None
    if shapes:
        median_d = 2.0 * math.sqrt(float(np.median([a for _, _, _, a in shapes])) / math.pi)
    style = qa_style((height, width), median_d, line_width)
    lw, halo = style["line"], style["halo"]

    # 2) 뺀 물체(점선)
    if excluded is not None:
        dashed = []          # (점 목록, 이유 글자, 글자 자리)
        if isinstance(excluded, np.ndarray):
            ex = _check_labels(excluded, (height, width), "excluded")
            for _, contours, anchor, _ in _object_shapes(ex):
                for c in contours:
                    dashed.append((c.reshape(-1, 2), None, None))
        else:
            pad = lw + halo + 1
            for item in excluded:
                if not isinstance(item, dict) or "bbox" not in item:
                    raise ValueError("excluded 목록의 원소는 'bbox' 를 가진 dict 여야 합니다(pipeline 의 "
                                     "'excluded'). 받은 원소: %r" % (item,))
                x, y, w, h = (int(v) for v in item["bbox"])
                x0 = max(0, x - pad)
                y0 = max(0, y - pad)
                x1 = min(width - 1, x + w - 1 + pad)
                y1 = min(height - 1, y + h - 1 + pad)
                tag = EXCLUDED_TAGS.get(item.get("reason"))
                dashed.append((_rect_points(x0, y0, x1, y1), tag, (x0, y0)))
        for pts, _, _ in dashed:
            _dashed_polyline(out, pts, HALO_COLOR, lw + 2 * halo, style["dash"])
        for pts, _, _ in dashed:
            _dashed_polyline(out, pts, EXCLUDED_COLOR, lw, style["dash"])
        small = dict(style)
        small["font_scale"] = style["font_scale"] * 0.7
        small["text_thickness"] = max(1, int(round(style["text_thickness"] * 0.7)))
        for _, tag, corner in dashed:
            if tag:
                (tw, th), _ = cv2.getTextSize(tag, _FONT, small["font_scale"], small["text_thickness"])
                _put_text(out, tag, (corner[0] + tw / 2.0 + lw, corner[1] + th / 2.0 + lw), small,
                          EXCLUDED_COLOR)

    # 3) 물체 윤곽: 모든 테두리를 먼저 그려 이웃 물체의 테두리가 색 선을 덮지 않게 합니다.
    groups = {}
    for k, contours, _, _ in shapes:
        groups.setdefault(_outline_key(marks_by_label.get(k, ())), []).extend(contours)
    for contours in groups.values():
        cv2.drawContours(out, contours, -1, HALO_COLOR, lw + 2 * halo, cv2.LINE_8)
    for key in ("normal", "edge", "split", "split+edge"):
        if key in groups:
            cv2.drawContours(out, groups[key], -1, OUTLINE_COLORS[key], lw, cv2.LINE_8)

    # 4) 번호(분리 의심 물체는 6 에서 따로 씁니다)
    suspects = []
    for k, _, anchor, _ in shapes:
        centre = (anchor[0] + 0.5, anchor[1] + 0.5)
        if SUSPECT_FLAG in marks_by_label.get(k, ()):
            suspects.append((k, centre))
        elif numbers:
            _put_text(out, str(k), centre, style, TEXT_COLOR)

    # 5) 주의 줄(그림 전체에 걸린 주의). 보통 물체 번호보다 나중에 써서 가려지지 않게 합니다.
    if banner_lines:
        _draw_banner(out, banner_lines)

    # 6) 분리 의심 표시: 번호 뒤 '?'(번호를 안 쓰면 '?' 만)를 노랑으로 맨 나중에 씁니다. 이웃 번호나 주의 줄
    #    글자에 가려지지 않게 하려는 것입니다(의심 물체가 주의 줄 자리에 있어도 보입니다).
    for k, centre in suspects:
        text = (str(k) + SUSPECT_MARK) if numbers else SUSPECT_MARK
        _put_text(out, text, centre, style, SUSPECT_COLOR)
    return out


def _check_banner(banner):
    """banner 인자를 줄 목록으로 바꿉니다. ASCII 가 아닌 글자는 cv2.putText 로 쓸 수 없어 거절합니다."""
    if banner is None:
        return []
    lines = [banner] if isinstance(banner, str) else list(banner)
    out = []
    for line in lines:
        if not isinstance(line, str):
            raise ValueError("banner 는 문자열이나 문자열 목록이어야 합니다. 받은 원소: %r" % (line,))
        if any(ord(ch) > 126 or (ord(ch) < 32) for ch in line):
            raise ValueError("banner 에는 영문·숫자·기호(ASCII)만 쓸 수 있습니다(한글 글꼴 파일이 아직 없음). "
                             "받은 줄: %r" % (line,))
        if line.strip():
            out.append(line)
    return out


def _banner_metrics(text_h):
    """주의 줄 글자 높이 text_h(px)에 따른 글자 크기·굵기·테두리·여백·줄 간격."""
    scale = text_h / float(_FONT_BASE_HEIGHT)
    thick = max(1, int(round(text_h / 12.0)))
    halo = max(1, int(round(text_h / 10.0)))
    margin = max(4, int(round(text_h * 0.5)))
    (_, th), _ = cv2.getTextSize("0", _FONT, scale, thick)
    _, base = cv2.getTextSize("gjpqy", _FONT, scale, thick)     # 아래로 내려가는 글자까지의 깊이
    pitch = th + base + 2 * halo + margin // 2
    return {"font_scale": scale, "text_thickness": thick, "text_halo": halo, "margin": margin,
            "cap_height": th, "pitch": pitch, "text_height": text_h}


def _banner_text_width(text, m):
    """테두리까지 넣은 글자 줄의 너비(px)."""
    (tw, _), _ = cv2.getTextSize(text, _FONT, m["font_scale"], m["text_thickness"])
    return tw + 2 * m["text_halo"]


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


def _banner_layout(shape, lines):
    """주의 줄을 어떤 크기로 어디에 쓸지 정합니다(그리지는 않음).

    규칙
        1) 기본 글자 높이 h0 는 qa_style(shape, None) 의 text_height(영상 긴 변 / 40 을 [10, 긴 변 / 25] 로).
        2) 가장 긴 줄이 (영상 너비 - 양쪽 여백)를 넘거나, min(줄 수, BANNER_MAX_LINES) 줄의 묶음(위 여백 포함)이
           영상 높이 × BANNER_TARGET_HEIGHT_FRACTION 을 넘으면 모든 줄의 글자 높이를 5 % 씩 줄입니다.
           하한은 max(10 px, h0 × BANNER_MIN_SCALE)(h0 가 그보다 작으면 h0)입니다.
        3) 그 크기에서도 너비를 넘는 줄은 _wrap_banner_line 으로 나눕니다.
        4) 나눈 줄까지 센 줄 수가 BANNER_MAX_LINES(영상 높이 × BANNER_MAX_HEIGHT_FRACTION 에 그만큼 들어가지
           않으면 들어가는 줄 수, 최소 2)를 넘으면 앞 줄들과 마지막 '...(+N)' 줄만 씁니다. N 은 끝까지 보이지
           않은 주의 줄(입력 줄) 수입니다.

    돌려주는 값: {'lines': [(글자, x, 기준선 y), ...], 'hidden': N, 'font_scale', 'text_thickness',
                 'text_halo', 'text_height', 'margin', 'pitch'}
    """
    height, width = int(shape[0]), int(shape[1])
    h0 = qa_style((height, width), None, None)["text_height"]
    h_min = min(h0, max(10.0, h0 * BANNER_MIN_SCALE))
    n_target = min(len(lines), BANNER_MAX_LINES)
    room_target = height * BANNER_TARGET_HEIGHT_FRACTION
    room_h = height * BANNER_MAX_HEIGHT_FRACTION

    def fits(m):
        avail = width - 2 * m["margin"]
        if any(_banner_text_width(t, m) > avail for t in lines):
            return False
        return m["margin"] + n_target * m["pitch"] <= room_target

    h = h0
    m = _banner_metrics(h)
    while h > h_min and not fits(m):
        h = max(h_min, h * 0.95)
        m = _banner_metrics(h)

    avail = width - 2 * m["margin"]
    display = []                                    # (글자, 입력 줄 번호)
    for i, line in enumerate(lines):
        for piece in _wrap_banner_line(line, lambda t: _banner_text_width(t, m) <= avail):
            display.append((piece, i))

    n_fit = int((room_h - m["margin"]) // m["pitch"]) if m["pitch"] > 0 else BANNER_MAX_LINES
    max_lines = min(BANNER_MAX_LINES, max(2, n_fit))
    hidden = 0
    if len(display) > max_lines:
        kept = display[:max_lines - 1]
        last = kept[-1][1] if kept else -1
        last_complete = sum(1 for _, i in display if i == last) == sum(1 for _, i in kept if i == last)
        shown_entries = last + 1 if last_complete else last
        hidden = len(lines) - shown_entries
        display = kept + [("...(+%d)" % hidden, None)]

    placed = []
    y_top = m["margin"]
    for text, _ in display:
        placed.append((text, m["margin"], y_top + m["cap_height"]))
        y_top += m["pitch"]
    out = dict(m)
    out["lines"] = placed
    out["hidden"] = hidden
    return out


def _draw_banner(img, lines):
    """왼쪽 위부터 한 줄씩 노랑 글자를 씁니다. 크기·줄 나눔·줄 수 상한은 _banner_layout 을 따릅니다."""
    lay = _banner_layout(img.shape, lines)
    scale, thick, halo = lay["font_scale"], lay["text_thickness"], lay["text_halo"]
    # 모든 줄의 테두리를 먼저 칠하고 그다음 색 글자를 씁니다(아래 줄의 테두리가 윗줄 글자를 덮지 않게).
    for text, x, y in lay["lines"]:
        _draw_text_halo(img, text, (int(x), int(y)), scale, thick, halo)
    for text, x, y in lay["lines"]:
        cv2.putText(img, text, (int(x), int(y)), _FONT, scale, BANNER_COLOR, thick, cv2.LINE_AA)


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
