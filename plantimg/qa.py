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

색
    docs/DESIGN.md 가 아직 없어 아래 상수의 색은 임시 색입니다. 색을 바꿀 때는 이 파일 맨 위 상수만 고치면 됩니다.
    선과 글자에는 어두운 테두리(HALO_COLOR)를 먼저 두껍게 그리고 그 위에 색 선을 그립니다. 그래서 검정 배경
    (스캐너)과 흰 배경(잎) 모두에서 선이 보입니다.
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


def _put_text(img, text, centre, style, color):
    """centre(x, y)에 글자 가운데를 맞춰 테두리 있는 글자를 씁니다. 영상 밖으로 나가지 않게 옮깁니다."""
    scale = style["font_scale"]
    thick = style["text_thickness"]
    halo = style["text_halo"]
    (tw, th), base = cv2.getTextSize(text, _FONT, scale, thick)
    h, w = img.shape[:2]
    x = int(round(centre[0] - tw / 2.0))
    y = int(round(centre[1] + th / 2.0))
    x = min(max(x, halo), max(halo, w - tw - halo))
    y = min(max(y, th + halo), max(th + halo, h - base - halo))
    cv2.putText(img, text, (x, y), _FONT, scale, HALO_COLOR, thick + 2 * halo, cv2.LINE_AA)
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
                   OUTLINE_COLORS 의 해당 색으로 바꿉니다. 다른 표시 이름은 무시합니다.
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

    그리는 순서: 범주 겹치기 → 뺀 물체 점선 → 물체 윤곽(먼저 모든 테두리, 그다음 색 선) → 번호 → 주의 줄.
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

    # 4) 번호
    if numbers:
        for k, _, anchor, _ in shapes:
            _put_text(out, str(k), (anchor[0] + 0.5, anchor[1] + 0.5), style, TEXT_COLOR)

    # 5) 주의 줄(그림 전체에 걸린 주의). 물체 번호보다 나중에 써서 가려지지 않게 합니다.
    if banner_lines:
        _draw_banner(out, banner_lines)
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


def _draw_banner(img, lines):
    """왼쪽 위부터 한 줄씩 노랑 글자를 씁니다. 글자 크기는 영상 긴 변에 맞춥니다."""
    style = qa_style(img.shape, None, None)
    halo = style["text_halo"]
    margin = max(4, int(round(style["text_height"] * 0.5)))
    y = margin
    for line in lines:
        (tw, th), base = cv2.getTextSize(line, _FONT, style["font_scale"], style["text_thickness"])
        _put_text(img, line, (margin + tw / 2.0, y + th / 2.0), style, BANNER_COLOR)
        y += th + base + 2 * halo + margin // 2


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
