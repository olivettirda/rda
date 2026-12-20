"""부분 영역(docs/SPEC.md 7장, Phase 6 설계 2장): 배 면적비와 줄기 단면의 강.

이 모듈은 분석(plantimg.pipeline.analyze_image)이 끝난 라벨 영상 위에서 부분 영역을 잽니다. analyze_image·measure_labels
같은 기존 함수는 고치지 않고, 화면 서버(plantimg.app.session)가 분석 뒤에 따로 부릅니다. plantimg.api 의 공개 함수 목록은
바꾸지 않습니다(화면 서버는 plantimg.app.engine 의 다시 내보내기로 씁니다).

좌표와 다각형(설계 2.1)
    좌표는 원본 픽셀 좌표입니다. 픽셀 (열 c, 행 r) 은 [c, c+1) × [r, r+1) 입니다(ImageJ·outline_polygons 와 같은 약속).
    다각형 영역은 '픽셀 중심 (c + 0.5, r + 0.5) 이 다각형 안' 인 픽셀입니다. 안·밖은 짝홀 규칙이고 경계는 반열림으로
    셉니다(행 y = r + 0.5 에서 변은 min(y0, y1) <= y < max(y0, y1) 일 때만 교차, 교차 x 를 정렬해 짝지은 [xa, xb)
    에서 ceil(xa − 0.5) <= c < ceil(xb − 0.5) 인 열). 이 규칙이면 정수 꼭짓점의 축 나란한 다각형은 픽셀 수가 넓이와
    정확히 같고, 맞붙은 두 다각형이 같은 픽셀을 두 번 세지 않습니다. OpenCV fillPoly·scikit-image draw.polygon 은
    경계 위 픽셀을 넣으므로 쓰지 않습니다.

배(설계 2.4~2.6)
    색으로     : 물체 k 안의 '배' 범주 픽셀((labels == k) ∧ (category_labels == '배' 번호)).
    직접 그리기: k 가 주인인 다각형들을 채운 합집합 ∧ (labels == k). 주인 = 채운 픽셀 가운데 라벨 k 픽셀이 가장 많은
                 물체(같으면 번호가 작은 물체).
    넓이·면적비는 배의 모든 조각으로, 길이·폭은 가장 큰 8-연결 조각 하나의 ImageJ Feret·MinFeret 으로 잽니다
    (measure_labels 를 그대로 부름). 넓이 식은 measure_labels 가 Area 를 바꾸는 식과 글자까지 같습니다
    (float(px) * s * s). 이것은 열의 정의이며 값을 보정하지 않습니다.

줄기 단면의 강(설계 2.7)
    F = binary_fill_holes(labels == k)(바깥 윤곽 안), 구멍 H = F ∧ (labels ≠ k). 구멍 덩어리는 4-연결(기본 십자)로
    나누고 가장 큰 덩어리가 강입니다(같으면 래스터 순서로 먼저 만난 덩어리). 강이 없으면 강면적·강면적비·등가벽두께는
    None(빈칸)입니다.

경고(설계 2.8): 화면과 QA 그림의 주의 줄에만 씁니다. 결과표에는 넣지 않습니다. 값은 바꾸지 않습니다.
"""

import math

import numpy as np
from scipy import ndimage

from .measure import measure_labels, outline_polygons
from .pipeline import BANNER_MAX_CHARS

__all__ = [
    "PART_KINDS",
    "MAX_REGION_POINTS",
    "LUMEN_MANY_RATIO",
    "MAX_PART_OUTLINE_VERTICES",
    "PART_BANNERS",
    "PART_TEXTS",
    "PART_LEVELS",
    "EMBRYO_FIELDS",
    "LUMEN_FIELDS",
    "POLYGON_PROBLEMS",
    "clean_points",
    "polygon_problem",
    "embryo_add_polygon",
    "rasterize_polygon",
    "assign_owner",
    "clip_counts",
    "measure_embryo_color",
    "measure_embryo_regions",
    "measure_lumen",
    "part_outlines",
    "part_warnings",
    "part_warning",
    "embryo_none_row",
    "part_area",
]

PART_KINDS = ("embryo", "lumen")
MAX_REGION_POINTS = 1000
LUMEN_MANY_RATIO = 0.25                 # [어림] 근거 사진 없음(설계 C-10)
MAX_PART_OUTLINE_VERTICES = 300000      # 화면에 보내는 색으로 배·강 윤곽 꼭짓점 상한(설계 C-12)
EMBRYO_FIELDS = ("area", "pct", "rest_pct", "feret", "minferet")
LUMEN_FIELDS = ("outer_area", "lumen_area", "lumen_pct", "wall_area", "wall_thickness", "other_holes_area")
# polygon_problem 이 돌려주는 코드(이 순서로 봅니다. 서버 오류 코드는 앞에 'region_' 을 붙인 것)
POLYGON_PROBLEMS = ("bad_points", "too_few_points", "too_many_points", "point_outside", "flat", "self_cross", "empty")

# 경고 글(설계 2.8 [약속]): code → (message, advice). %d·%.2f 등은 part_warning 이 채웁니다.
PART_TEXTS = {
    "embryo_none": ("배를 찾지 못한 낟알이 %d개 있습니다. 이 낟알의 배면적과 배면적비는 0 입니다.",
                    "'배' 범주의 표본을 더 찍고 다시 분석하거나 [직접 그리기]로 그려 주십시오."),
    "embryo_no_category": ("이 분석에는 '배' 범주의 표본이 없어 색으로 배를 잴 수 없습니다.",
                           "'배' 범주에 표본을 찍고 다시 분석하거나 [직접 그리기]를 골라 주십시오."),
    "regions_missing": ("영역을 그리지 않은 낟알이 %d개 있습니다. 이 낟알의 배 값은 빈칸입니다.",
                        "배를 잴 낟알마다 영역을 그려 주십시오."),
    "embryo_whole": ("낟알 전체가 배로 잡힌 낟알이 %d개 있습니다. 배유가 없어 이 낟알의 배_배유_면적비는 빈칸입니다.",
                     "사진에서 배가 낟알 전체로 잡혔는지 확인하고, '배유' 범주 표본을 더 찍거나 영역을 다시 그려 주십시오."),
    "embryo_pieces": ("배가 여러 조각인 낟알이 %d개 있습니다. 배 길이·폭은 가장 큰 조각으로 쟀고, 가장 큰 조각 밖의 "
                      "배 픽셀은 낟알마다 많아야 %.2f %%입니다.",
                      "이 비율이 작으면 가장자리 번짐입니다. 크면 배가 실제로 갈라졌는지 사진을 확인해 주십시오."),
    "region_orphan": ("어느 물체와도 겹치지 않는 영역이 %d개 있어 값에 넣지 않았습니다. 다시 분석해 물체가 바뀌었을 수 "
                      "있습니다.", "[주인 없는 영역 지우기]를 누른 뒤 낟알 위에 다시 그려 주십시오."),
    "region_shared": ("두 물체에 걸친 영역이 %d개 있습니다. 더 많이 겹친 물체에만 넣었습니다.", ""),
    "lumen_missing": ("강(가운데 빈 곳)을 찾지 못한 단면이 %d개 있습니다. 이 단면의 강면적·강면적비·등가벽두께는 "
                      "빈칸입니다.", "단면이 갈라져 강이 바깥과 이어졌는지 확인해 주십시오."),
    "lumen_fill_on": ("구멍 메우기를 켜서 강이 단면에 채워졌습니다. 강면적·강면적비·벽면적·등가벽두께·그밖구멍이 모두 "
                      "빈칸입니다. 바깥면적은 강까지 든 단면 전체 넓이입니다.",
                      "구멍 메우기를 끄고 다시 분석해 주십시오."),
    "lumen_objects": ("강 안에 따로 센 물체가 있는 단면이 %d개 있습니다. 강면적에는 그 물체의 픽셀도 들어 있습니다.",
                      "강 안의 물체는 결과에서 빼 주십시오."),
    "lumen_many": ("큰 구멍이 둘 이상인 단면이 %d개 있습니다. 가장 큰 구멍만 강으로 쟀고 나머지 구멍은 벽면적에 "
                   "넣었습니다. 둘째 구멍은 가장 큰 구멍의 많아야 %.0f %%입니다.",
                   "두 단면이 붙어 한 물체가 되었거나 강이 둘인 단면인지 사진에서 확인해 주십시오."),
    "lumen_edge": ("사진 테두리에 닿은 단면이 %d개 있습니다. 잘린 단면의 값은 실제 단면과 다를 수 있습니다.",
                   "가장자리 물체 제외를 켜거나 단면이 사진 안에 다 들어오게 찍어 주십시오."),
    "part_outlines_cut": ("윤곽 꼭짓점이 많아 조각 %d개는 사진 위에 그리지 않았습니다. 값에는 모두 들어 있습니다.", ""),
}
# QA 그림 아래 주의 줄(설계 2.8 banner 표, C-04). BANNER_MAX_CHARS(40)자 이하, cp949, 느낌표 없음.
PART_BANNERS = {
    "embryo_none": "배를 찾지 못한 낟알 %d개(배면적 0)",
    "embryo_no_category": "'배' 표본이 없어 색으로 배를 재지 못함",
    "regions_missing": "영역을 그리지 않은 낟알 %d개(배 값 빈칸)",
    "embryo_whole": "낟알 전체가 배인 낟알 %d개(배_배유 면적비 빈칸)",
    "embryo_pieces": "배가 여러 조각인 낟알 %d개(길이·폭은 큰 조각)",
    "region_orphan": "물체와 겹치지 않는 영역 %d개(값에 안 넣음)",
    "region_shared": "두 물체에 걸친 영역 %d개",
    "lumen_missing": "강을 찾지 못한 단면 %d개(강 값 빈칸)",
    "lumen_fill_on": "구멍 메우기를 켜서 강을 재지 못함",
    "lumen_objects": "강 안에 물체가 있는 단면 %d개",
    "lumen_many": "큰 구멍이 둘 이상인 단면 %d개(작은 쪽은 벽)",
    "lumen_edge": "사진 테두리에 닿은 단면 %d개",
    "part_outlines_cut": "",
}
PART_LEVELS = {code: ("info" if code in ("embryo_pieces", "region_shared", "lumen_edge", "part_outlines_cut")
                      else "warning") for code in PART_TEXTS}

_BLOCK_CELLS = 1 << 22                  # 다각형 채우기에서 한 번에 다루는 (행 × 변) 칸 수
_EIGHT = np.ones((3, 3), dtype=bool)     # 8-연결 구조(배 조각)


# ---------------------------------------------------------------------------
# 다각형
# ---------------------------------------------------------------------------

def _is_number(v):
    return isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, (bool, np.bool_)) \
        and math.isfinite(float(v))


def clean_points(points):
    """꼭짓점 목록을 저장할 꼴로 바꿉니다: 소수 둘째 자리 반올림, 연달아 같은 점과 끝=처음인 점을 지움.

    points : [[x, y], ...] (길이 2 의 유한한 수 목록. bool 은 받지 않음) 또는 (n, 2) 배열.
    돌려주는 값: [[x, y], ...] float 목록(새 목록).
    예외: ValueError(꼴이 맞지 않을 때).
    """
    if isinstance(points, np.ndarray):
        if points.ndim != 2 or points.shape[1:] != (2,):
            raise ValueError("꼭짓점 배열은 (n, 2) 꼴이어야 합니다. 받은 모양: %s" % (points.shape,))
        points = points.tolist()
    if not isinstance(points, (list, tuple)):
        raise ValueError("꼭짓점은 [[x, y], ...] 목록이어야 합니다.")
    out = []
    for p in points:
        if not isinstance(p, (list, tuple)) or len(p) != 2 or not all(_is_number(v) for v in p):
            raise ValueError("꼭짓점마다 유한한 수 둘 [x, y] 이어야 합니다. 받은 값: %r" % (p,))
        q = [round(float(p[0]), 2), round(float(p[1]), 2)]
        q = [v + 0.0 for v in q]                  # -0.0 을 0.0 으로
        if out and out[-1] == q:
            continue
        out.append(q)
    while len(out) > 1 and out[-1] == out[0]:
        out.pop()
    return out


def _as_xy(points):
    pts = np.asarray(points, dtype=np.float64)
    if pts.ndim != 2 or pts.shape[1] != 2:
        raise ValueError("꼭짓점 배열은 (n, 2) 꼴이어야 합니다.")
    return pts


def _segments_cross(pts):
    """다각형의 변이 서로 엇갈리거나 겹치는지(이웃하지 않은 두 변이 만남, 이웃한 두 변이 되접혀 겹침).
    좌표를 100 배 한 정수로 셈합니다(소수 둘째 자리까지라 정확합니다)."""
    q = np.rint(np.asarray(pts, dtype=np.float64) * 100.0).astype(np.int64)
    n = len(q)
    a = q
    b = np.roll(q, -1, axis=0)
    d = b - a
    # 이웃한 두 변(i, i+1)이 한 직선 위에서 되접힘: 외적 0, 내적 < 0
    dn = np.roll(d, -1, axis=0)
    cross_adj = d[:, 0] * dn[:, 1] - d[:, 1] * dn[:, 0]
    dot_adj = d[:, 0] * dn[:, 0] + d[:, 1] * dn[:, 1]
    if np.any((cross_adj == 0) & (dot_adj < 0)):
        return True
    if n < 4:
        return False
    ii, jj = np.triu_indices(n, 2)
    keep = ~((ii == 0) & (jj == n - 1))           # 첫 변과 끝 변은 이웃
    ii, jj = ii[keep], jj[keep]
    step = max(1, _BLOCK_CELLS // 8)
    for s in range(0, len(ii), step):
        i, j = ii[s:s + step], jj[s:s + step]
        p1, q1, p2, q2 = a[i], b[i], a[j], b[j]

        def orient(p, q, r):
            v = (q[:, 0] - p[:, 0]) * (r[:, 1] - p[:, 1]) - (q[:, 1] - p[:, 1]) * (r[:, 0] - p[:, 0])
            return np.sign(v)

        def on_seg(p, q, r):
            return ((np.minimum(p[:, 0], q[:, 0]) <= r[:, 0]) & (r[:, 0] <= np.maximum(p[:, 0], q[:, 0]))
                    & (np.minimum(p[:, 1], q[:, 1]) <= r[:, 1]) & (r[:, 1] <= np.maximum(p[:, 1], q[:, 1])))

        o1, o2, o3, o4 = orient(p1, q1, p2), orient(p1, q1, q2), orient(p2, q2, p1), orient(p2, q2, q1)
        hit = (o1 * o2 < 0) & (o3 * o4 < 0)
        hit |= (o1 == 0) & on_seg(p1, q1, p2)
        hit |= (o2 == 0) & on_seg(p1, q1, q2)
        hit |= (o3 == 0) & on_seg(p2, q2, p1)
        hit |= (o4 == 0) & on_seg(p2, q2, q1)
        if hit.any():
            return True
    return False


def _shoelace2(pts):
    q = np.rint(np.asarray(pts, dtype=np.float64) * 100.0).astype(np.int64)
    r = np.roll(q, -1, axis=0)
    return int(np.sum(q[:, 0] * r[:, 1] - q[:, 1] * r[:, 0]))


def _collinear(arr):
    """꼭짓점이 모두 한 직선 위에 있는지(정확한 외적 0). 받은 좌표는 소수 둘째 자리로 다듬은 값입니다.
    _segments_cross·_shoelace2 와 같이 좌표를 100 배 한 정수로 셈합니다(실수로 세면 십진으로 정확히
    한 직선 위인 점도 외적이 0 이 아니게 나올 수 있습니다. 재확인 N1)."""
    q = np.rint(np.asarray(arr, dtype=np.float64) * 100.0).astype(np.int64)
    d = q - q[0]
    far = d[np.argmax(np.abs(d).sum(axis=1))]
    return bool(np.all(d[:, 0] * far[1] - d[:, 1] * far[0] == 0))


def polygon_problem(points, shape):
    """다각형 검사(설계 2.2). 문제 코드 하나(POLYGON_PROBLEMS 의 하나) 또는 None.

    points : 꼭짓점 목록(clean_points 를 거치지 않은 받은 값도 됨. 여기서 clean_points 로 바꾼 값을 봅니다)
    shape  : 원본 영상의 (세로, 가로)
    순서: bad_points → too_few_points(서로 다른 꼭짓점 3개 미만) → too_many_points(MAX_REGION_POINTS 초과)
          → point_outside(0 <= x <= 가로, 0 <= y <= 세로 밖) → flat(꼭짓점이 모두 한 직선 위라 넓이가 없음, 검증 F4)
          → self_cross(변이 엇갈림·겹침, 넓이 합 0 인 나비꼴 포함) → empty
    """
    try:
        pts = clean_points(points)
    except ValueError:
        return "bad_points"
    if len(pts) < 3:
        return "too_few_points"
    if len(pts) > MAX_REGION_POINTS:
        return "too_many_points"
    h, w = int(shape[0]), int(shape[1])
    arr = _as_xy(pts)
    if (arr[:, 0] < 0).any() or (arr[:, 0] > w).any() or (arr[:, 1] < 0).any() or (arr[:, 1] > h).any():
        return "point_outside"
    if _collinear(arr):
        return "flat"
    if _shoelace2(arr) == 0 or _segments_cross(arr):
        return "self_cross"
    _, _, mask = rasterize_polygon(arr, shape)
    if not mask.any():
        return "empty"
    return None


def rasterize_polygon(points, shape):
    """다각형을 픽셀 중심 규칙(설계 2.1)으로 채웁니다. 전체 크기 마스크를 만들지 않습니다.

    돌려주는 값: (r0, c0, mask). mask 는 경계 상자 안 bool 배열이고 mask[i, j] 는 픽셀 (열 c0 + j, 행 r0 + i) 입니다.
    영상 밖은 자릅니다. 채울 픽셀이 없으면 모양이 (0, 0) 일 수 있습니다.
    """
    pts = _as_xy(points)
    h, w = int(shape[0]), int(shape[1])
    if len(pts) < 3:
        return 0, 0, np.zeros((0, 0), dtype=bool)
    xa, ya = pts[:, 0], pts[:, 1]
    xb, yb = np.roll(xa, -1), np.roll(ya, -1)
    # 변의 방향과 상관없이 같은 교차 x 가 나오게 아래 끝(작은 y)에서 셉니다
    swap = ya > yb
    lx, ly = np.where(swap, xb, xa), np.where(swap, yb, ya)
    hx, hy = np.where(swap, xa, xb), np.where(swap, ya, yb)
    keep = ly < hy                               # 가로 변은 교차하지 않습니다
    lx, ly, hx, hy = lx[keep], ly[keep], hx[keep], hy[keep]
    r0 = max(0, int(math.ceil(float(ya.min()) - 0.5)))
    r1 = min(h, int(math.ceil(float(ya.max()) - 0.5)))
    c0 = max(0, int(math.ceil(float(xa.min()) - 0.5)))
    c1 = min(w, int(math.ceil(float(xa.max()) - 0.5)))
    if r1 <= r0 or c1 <= c0 or len(lx) == 0:
        return r0, c0, np.zeros((max(0, r1 - r0), max(0, c1 - c0)), dtype=bool)
    width = c1 - c0
    mask = np.zeros((r1 - r0, width), dtype=bool)
    slope = (hx - lx) / (hy - ly)
    n = len(lx)
    block = max(1, _BLOCK_CELLS // max(1, n))
    for s in range(r0, r1, block):
        e = min(r1, s + block)
        y = np.arange(s, e, dtype=np.float64) + 0.5
        act = (ly[None, :] <= y[:, None]) & (y[:, None] < hy[None, :])
        xc = lx[None, :] + (y[:, None] - ly[None, :]) * slope[None, :]
        xc = np.where(act, xc, np.inf)
        xc.sort(axis=1)
        cnt = act.sum(axis=1)
        kmax = int(cnt.max()) if len(cnt) else 0
        if kmax == 0:
            continue
        xc = xc[:, :kmax]
        cols = np.where(np.isfinite(xc), np.ceil(xc - 0.5), c1)
        cols = (np.clip(cols, c0, c1) - c0).astype(np.int64)
        idx = np.arange(kmax)[None, :]
        valid = idx < cnt[:, None]
        rows = np.broadcast_to(np.arange(e - s)[:, None], cols.shape)
        start = valid & (idx % 2 == 0)
        end = valid & (idx % 2 == 1)
        flat = rows * (width + 1) + cols
        size = (e - s) * (width + 1)
        diff = (np.bincount(flat[start], minlength=size) - np.bincount(flat[end], minlength=size))
        diff = diff.reshape(e - s, width + 1)
        mask[s - r0:e - r0] = np.cumsum(diff, axis=1, dtype=np.int32)[:, :width] > 0
    return r0, c0, mask


def _labels_box(labels_rows, r0, c0, h, w):
    sub = labels_rows(r0, r0 + h)
    return np.asarray(sub)[:, c0:c0 + w]


def _bbox_hits(mask, r0, c0, bboxes):
    """마스크의 채운 픽셀이 [x, y, 너비, 높이] 상자 가운데 하나라도 안에 있는지."""
    h, w = mask.shape
    for b in bboxes or ():
        try:
            bx, by, bw, bh = (int(v) for v in b)
        except (TypeError, ValueError):
            continue
        y0, y1 = max(by - r0, 0), min(by + bh - r0, h)
        x0, x1 = max(bx - c0, 0), min(bx + bw - c0, w)
        if y1 > y0 and x1 > x0 and mask[y0:y1, x0:x1].any():
            return True
    return False


def assign_owner(points, shape, labels_rows, excluded_bboxes=()):
    """다각형의 주인 물체(설계 2.3).

    labels_rows(r0, r1) : 라벨 영상의 r0..r1-1 줄(전체 가로, 정수)을 돌려주는 함수.
    돌려주는 값: (주인 번호 또는 None, 주인과 겹친 픽셀 수, {다른 물체 번호: 겹친 픽셀 수},
                 주인이 없을 때 채운 픽셀이 excluded_bboxes 안에 있는지(region_on_excluded 판정))
    주인 = 채운 픽셀 가운데 그 라벨 픽셀이 가장 많은 물체, 같으면 번호가 작은 물체.
    """
    r0, c0, mask = rasterize_polygon(points, shape)
    if not mask.any():
        return None, 0, {}, False
    lab = _labels_box(labels_rows, r0, c0, mask.shape[0], mask.shape[1])
    vals = lab[mask]
    vals = vals[vals != 0]
    if vals.size == 0:
        return None, 0, {}, _bbox_hits(mask, r0, c0, excluded_bboxes)
    uniq, counts = np.unique(vals, return_counts=True)
    best = int(np.argmax(counts))               # 같은 수면 앞(번호가 작은) 것
    owner = int(uniq[best])
    others = {int(u): int(c) for u, c in zip(uniq, counts) if int(u) != owner}
    return owner, int(counts[best]), others, False


def clip_counts(points, shape, labels_rows, owner):
    """(다각형을 채운 픽셀 수, 그 가운데 주인 물체 픽셀 수). 영역 추가 답의 region_clip(설계 4.2, C-09)."""
    r0, c0, mask = rasterize_polygon(points, shape)
    filled = int(mask.sum())
    if owner is None or filled == 0:
        return filled, 0
    lab = _labels_box(labels_rows, r0, c0, mask.shape[0], mask.shape[1])
    return filled, int(np.count_nonzero(mask & (lab == owner)))


# ---------------------------------------------------------------------------
# 값
# ---------------------------------------------------------------------------

def _scale(mm_per_px):
    if mm_per_px is None:
        return None
    s = float(mm_per_px)
    if not math.isfinite(s) or s <= 0:
        raise ValueError("mm_per_px 는 0 보다 큰 유한한 수이거나 None 이어야 합니다. 받은 값: %r" % (mm_per_px,))
    return s


def part_area(px, mm_per_px=None):
    """픽셀 수 → 넓이. measure_labels 가 Area 를 바꾸는 식(row['Area'] * scale * scale)과 글자까지 같습니다."""
    s = _scale(mm_per_px)
    v = float(px)
    if s is None:
        return v
    return v * s * s


def _finite_or_none(v):
    if v is None:
        return None
    v = float(v)
    return v if math.isfinite(v) else None


def embryo_none_row(label, object_px):
    """'값 없음' 배 행(직접 그리기에서 영역 없음, '배' 범주 없음)."""
    return {"Label": int(label), "area": None, "pct": None, "rest_pct": None, "feret": None, "minferet": None,
            "part_px": None, "object_px": int(object_px), "pieces": None, "largest_px": None, "outside_pct": None}


def _largest_piece(mask):
    """8-연결 조각 수, 가장 큰 조각 마스크(같으면 래스터 순서로 먼저 만난 조각), 그 픽셀 수."""
    lab, n = ndimage.label(mask, structure=_EIGHT)
    if n == 0:
        return 0, None, 0
    sizes = np.bincount(lab.ravel())[1:]
    best = int(np.argmax(sizes)) + 1
    return int(n), lab == best, int(sizes[best - 1])


def _embryo_row(label, mask, n, s):
    """배 마스크(경계 상자로 잘라도 됨)와 물체 픽셀 수 n 으로 설계 2.6 의 행을 만듭니다."""
    e = int(np.count_nonzero(mask))
    row = {"Label": int(label), "area": part_area(e, s), "pct": _finite_or_none(100.0 * e / n) if n else None,
           "rest_pct": _finite_or_none(100.0 * e / (n - e)) if n != e else None,
           "feret": None, "minferet": None, "part_px": e, "object_px": int(n),
           "pieces": 0, "largest_px": 0, "outside_pct": None}
    if e == 0:
        return row
    pieces, big, largest = _largest_piece(mask)
    m = measure_labels(big.astype(np.uint8), mm_per_px=s)[0]
    row.update({"feret": _finite_or_none(m["Feret"]), "minferet": _finite_or_none(m["MinFeret"]),
                "pieces": pieces, "largest_px": largest,
                "outside_pct": _finite_or_none(100.0 * (e - largest) / e)})
    return row


def _object_slices(labels):
    """{번호: (행 slice, 열 slice)}(라벨 0 제외)."""
    out = {}
    for index, found in enumerate(ndimage.find_objects(labels)):
        if found is not None:
            out[index + 1] = found
    return out


def measure_embryo_color(labels, category_labels, category_names, category="배", mm_per_px=None, masks=None):
    """색으로 배(설계 2.4). 돌려주는 값: ({번호: 2.6 행}, 경고 목록(색으로 쪽: embryo_no_category·embryo_none·
    embryo_pieces)).

    labels          : 최종 물체 라벨 영상(정수, 0 = 배경). 바꾸지 않습니다.
    category_labels : 범주 지도(category_names 의 번호). 바꾸지 않습니다.
    masks           : (선택) dict 를 주면 {번호: (r0, c0, 배 마스크)} 를 채웁니다(화면 윤곽용, part_outlines).
    """
    s = _scale(mm_per_px)
    labels = np.asarray(labels)
    names = list(category_names or [])
    slices = _object_slices(labels)
    rows = {}
    present = category in names and category_labels is not None
    if not present:
        for k, (sy, sx) in slices.items():
            rows[k] = embryo_none_row(k, int(np.count_nonzero(labels[sy, sx] == k)))
        return rows, part_warnings("embryo", rows, "color", {"category_present": False})
    cat = np.asarray(category_labels)
    idx = names.index(category)
    for k, (sy, sx) in slices.items():
        obj = labels[sy, sx] == k                    # labels == k 로 자릅니다(이웃 낟알의 배가 섞이지 않게, C-19)
        emb = obj & (cat[sy, sx] == idx)
        rows[k] = _embryo_row(k, emb, int(np.count_nonzero(obj)), s)
        if masks is not None and rows[k]["part_px"]:
            masks[k] = (int(sy.start), int(sx.start), emb)
    return rows, part_warnings("embryo", rows, "color", {"category_present": True})


def measure_embryo_regions(owned, shape, labels_rows, mm_per_px=None, labels_wanted=None, object_px=None,
                           masks=None):
    """직접 그린 배(설계 2.5). 돌려주는 값: {번호: 2.6 행}.

    owned        : {물체 번호: [다각형 points, ...]}(그 물체가 주인인 영역들)
    labels_rows  : assign_owner 와 같은 함수. 필요한 줄 범위를 하나로 묶어 한 번만 부릅니다.
    labels_wanted: (선택) 이 번호들만 셉니다(나머지 키 없음). 없으면 owned 의 번호.
                   영역이 없는 번호는 '값 없음' 행입니다(embryo_none_row).
    object_px    : {번호: 물체 픽셀 수}(면적 열을 센 픽셀, 보관본 geometry 의 area_px). 영역이 없는 물체에도 씁니다.
                   없으면 라벨 영상 전체를 읽어 셉니다(구현 중 더한 인자, 설계 '구현 중 바꾼 것' E1).
    masks        : (선택) dict 를 주면 잰 번호마다 {번호: (r0, c0, 배 마스크)}(배 픽셀에 딱 맞게 자른 것, 배가 없으면
                   넣지 않음)를 채웁니다. 영역 하나를 더할 때 embryo_add_polygon 이 이어 씁니다(검증 F5).
    """
    s = _scale(mm_per_px)
    h, w = int(shape[0]), int(shape[1])
    wanted = sorted(int(k) for k in (labels_wanted if labels_wanted is not None else owned))
    if object_px is None:
        full = np.asarray(labels_rows(0, h))
        uniq, cnt = np.unique(full[full != 0], return_counts=True)
        object_px = {int(u): int(c) for u, c in zip(uniq, cnt)}
        del full
    boxes = {}
    for k in wanted:
        for pts in owned.get(k) or []:
            r0, c0, m = rasterize_polygon(pts, (h, w))
            if m.size and m.any():
                boxes.setdefault(k, []).append((r0, c0, m))
    rows = {}
    if boxes:
        lo = min(r0 for v in boxes.values() for r0, _, _ in v)
        hi = max(r0 + m.shape[0] for v in boxes.values() for r0, _, m in v)
        band = np.asarray(labels_rows(lo, hi))
    for k in wanted:
        n = int(object_px.get(k, 0))
        if k not in boxes:
            rows[k] = embryo_none_row(k, n)
            continue
        items = boxes[k]
        y0 = min(r0 for r0, _, _ in items)
        y1 = max(r0 + m.shape[0] for r0, _, m in items)
        x0 = min(c0 for _, c0, _ in items)
        x1 = max(c0 + m.shape[1] for _, c0, m in items)
        union = np.zeros((y1 - y0, x1 - x0), dtype=bool)
        for r0, c0, m in items:
            union[r0 - y0:r0 - y0 + m.shape[0], c0 - x0:c0 - x0 + m.shape[1]] |= m
        emb = union & (band[y0 - lo:y1 - lo, x0:x1] == k)
        rows[k] = _embryo_row(k, emb, n, s)
        if masks is not None:
            tight = _tight(y0, x0, emb)
            if tight is not None:
                masks[k] = tight
    return rows


def _tight(r0, c0, mask):
    """bool 마스크를 참 픽셀에 딱 맞게 자릅니다. 돌려주는 값: (r0, c0, 마스크) 또는 참 픽셀이 없으면 None."""
    ys = np.flatnonzero(mask.any(axis=1))
    if ys.size == 0:
        return None
    xs = np.flatnonzero(mask.any(axis=0))
    return (int(r0 + ys[0]), int(c0 + xs[0]), mask[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1].copy())


def embryo_add_polygon(label, prev_mask, points, shape, labels_rows, object_px, mm_per_px=None):
    """직접 그린 배에 다각형 하나를 더한 값(검증 F5: 영역을 더할 때 그 물체의 모든 다각형을 다시 채우지 않게).

    prev_mask : 앞서 잰 그 물체의 배 마스크 (r0, c0, 마스크)(measure_embryo_regions 의 masks 값) 또는 None(배 픽셀 없음)
    돌려주는 값: (설계 2.6 행, 새 배 마스크 (r0, c0, 마스크) 또는 None).
    (앞 다각형들의 합 ∩ 물체) ∪ (새 다각형 ∩ 물체) = (모든 다각형의 합) ∩ 물체 이므로 measure_embryo_regions 로 처음부터 잰
    값과 같습니다(시험 test_add_polygon_matches_full).
    """
    k = int(label)
    s = _scale(mm_per_px)
    h, w = int(shape[0]), int(shape[1])
    r0, c0, m = rasterize_polygon(points, (h, w))
    parts_now = []
    if prev_mask is not None:
        parts_now.append(prev_mask)
    if m.size and m.any():
        lab = _labels_box(labels_rows, r0, c0, m.shape[0], m.shape[1])
        add = m & (lab == k)
        if add.any():
            parts_now.append((r0, c0, add))
    n = int(object_px)
    if not parts_now:
        return _embryo_row(k, np.zeros((0, 0), dtype=bool), n, s), None
    y0 = min(a for a, _, _ in parts_now)
    x0 = min(b for _, b, _ in parts_now)
    y1 = max(a + q.shape[0] for a, _, q in parts_now)
    x1 = max(b + q.shape[1] for _, b, q in parts_now)
    emb = np.zeros((y1 - y0, x1 - x0), dtype=bool)
    for a, b, q in parts_now:
        emb[a - y0:a - y0 + q.shape[0], b - x0:b - x0 + q.shape[1]] |= q
    return _embryo_row(k, emb, n, s), _tight(y0, x0, emb)


def measure_lumen(labels, mm_per_px=None, fill_used=False, edge_labels=(), masks=None):
    """줄기 단면의 강(설계 2.7). 돌려주는 값: ({번호: 2.7 행}, 경고 목록(줄기 쪽 다섯 가운데 해당하는 것)).

    labels      : 최종 물체 라벨 영상. 바꾸지 않습니다.
    fill_used   : 분석에서 구멍 메우기를 켰는지(lumen_fill_on)
    edge_labels : flags 에 'edge'(사진 테두리에 닿음)가 있는 물체 번호(lumen_edge)
    masks       : (선택) dict 를 주면 {번호: (r0, c0, 강 마스크)} 를 채웁니다(화면 윤곽용).
    """
    s = _scale(mm_per_px)
    labels = np.asarray(labels)
    edge = {int(k) for k in edge_labels or ()}
    rows = {}
    for k, (sy, sx) in _object_slices(labels).items():
        crop = np.pad(labels[sy, sx], 1, mode="constant", constant_values=0)
        obj = crop == k
        filled = ndimage.binary_fill_holes(obj)          # 기본 십자 구조(바깥과 4-연결로 이어지지 않은 곳을 채움)
        holes = filled & ~obj
        outer_px = int(np.count_nonzero(filled))
        hole_lab, n_holes = ndimage.label(holes)         # 기본 십자 = 4-연결
        lumen_px = second_px = 0
        lumen_mask = None
        if n_holes:
            sizes = np.bincount(hole_lab.ravel())[1:]
            best = int(np.argmax(sizes)) + 1
            lumen_px = int(sizes[best - 1])
            if n_holes > 1:
                second_px = int(np.sort(sizes)[-2])
            lumen_mask = hole_lab == best
        holes_px = int(np.count_nonzero(holes))
        enclosed = sorted({int(v) for v in np.unique(crop[holes]) if int(v) not in (0, k)})
        found = lumen_px > 0
        if found:
            t = (math.sqrt(4.0 * outer_px / math.pi) - math.sqrt(4.0 * lumen_px / math.pi)) / 2.0
            thickness = t * s if s is not None else t
        # 구멍 메우기를 켠 분석은 강·작은 구멍이 단면에 채워져 있어 벽과 강을 가를 수 없습니다(검증 F1).
        # 그래서 벽면적·그밖구멍도 강 값처럼 빈칸입니다. 바깥면적(바깥 윤곽 안 전체)만 잰 값 그대로 냅니다.
        known = not fill_used
        rows[k] = {
            "Label": int(k),
            "outer_px": outer_px, "outer_area": part_area(outer_px, s),
            "lumen_px": lumen_px if found else None, "lumen_area": part_area(lumen_px, s) if found else None,
            "lumen_pct": _finite_or_none(100.0 * lumen_px / outer_px) if found else None,
            "wall_area": part_area(outer_px - lumen_px, s) if known else None,
            "wall_thickness": _finite_or_none(thickness) if found else None,
            "other_holes_px": holes_px - lumen_px,
            "other_holes_area": part_area(holes_px - lumen_px, s) if known else None,
            "n_holes": int(n_holes), "second_px": int(second_px), "enclosed_objects": enclosed,
            "edge": k in edge, "object_px": int(np.count_nonzero(obj)),
        }
        if masks is not None and found:
            masks[k] = (int(sy.start) - 1, int(sx.start) - 1, lumen_mask)
    return rows, part_warnings("lumen", rows, None, {"fill_used": bool(fill_used)})


# ---------------------------------------------------------------------------
# 윤곽·경고
# ---------------------------------------------------------------------------

def part_outlines(labels, part_masks, max_vertices=MAX_PART_OUTLINE_VERTICES):
    """부분 영역 조각의 바깥 윤곽(화면 표시용, 설계 2.9·C-12).

    part_masks : {물체 번호: (r0, c0, bool 마스크)} (measure_embryo_color·measure_lumen 의 masks)
    돌려주는 값: ({번호: [다각형, ...]}, 상한 때문에 넣지 않은 조각 수). 다각형 = [[x, y], ...] 픽셀 모서리 정수 좌표
    (outline_polygons 와 같은 약속). 조각마다 바깥 윤곽만. 번호가 작은 물체부터 넣고, 다음 조각을 넣으면 꼭짓점 합이
    max_vertices 를 넘을 때 거기서 멈춥니다(조각을 자르지 않음). labels 는 꼴을 맞추려고 받으며 읽지 않습니다.
    """
    del labels
    out = {}
    total = 0
    cut = 0
    stopped = False
    for k in sorted(part_masks):
        r0, c0, m = part_masks[k]
        m = np.asarray(m, dtype=bool)
        if not m.any():
            continue
        pieces, n = ndimage.label(m, structure=_EIGHT)
        if stopped:
            cut += int(n)
            continue
        polys = outline_polygons(pieces)
        for j in range(1, n + 1):
            xs, ys = polys[j]
            if total + len(xs) > max_vertices:
                stopped = True
                cut += n - j + 1
                break
            total += len(xs)
            out.setdefault(int(k), []).append([[int(x) + int(c0), int(y) + int(r0)] for x, y in zip(xs, ys)])
    return out, int(cut)


def part_warning(code, count=None, details=None, extra_args=()):
    """경고 dict 하나(pipeline 경고와 같은 꼴: code, level, message, advice, banner, details)."""
    message, advice = PART_TEXTS[code]
    banner = PART_BANNERS[code]
    if "%" in message:
        message = message % ((count,) + tuple(extra_args))
    if banner and "%d" in banner:
        banner = banner % count
    banner = banner[:BANNER_MAX_CHARS]
    return {"code": code, "level": PART_LEVELS[code], "message": message, "advice": advice, "banner": banner,
            "details": dict(details or {})}


def part_warnings(kind, rows, source, extra):
    """설계 2.8 의 경고를 모읍니다(source 에 맞는 것만).

    kind   : 'embryo' 또는 'lumen'
    rows   : {번호: 행}(지금 보이는 값)
    source : embryo 의 'color'·'draw'(lumen 은 None)
    extra  : embryo 색으로 {'category_present': bool}, embryo 직접 그림 {'orphans': N, 'shared': N},
             lumen {'fill_used': bool}
    """
    extra = dict(extra or {})
    out = []
    labels = sorted(rows)
    if kind == "embryo":
        if source == "color":
            if not extra.get("category_present", True):
                return [part_warning("embryo_no_category", details={"labels": []})]
            none = [k for k in labels if rows[k].get("part_px") == 0]
            if none:
                out.append(part_warning("embryo_none", len(none), {"labels": none}))
        else:
            missing = [k for k in labels if rows[k].get("part_px") is None]
            if missing:
                out.append(part_warning("regions_missing", len(missing), {"labels": missing}))
        # 낟알 전체가 배면 배_배유_면적비의 분모(낟알 − 배)가 0 이라 빈칸입니다. 그 까닭을 알립니다(검증 F3).
        whole = [k for k in labels if rows[k].get("part_px") and rows[k].get("part_px") == rows[k].get("object_px")]
        if whole:
            out.append(part_warning("embryo_whole", len(whole), {"labels": whole}))
        multi = [k for k in labels if (rows[k].get("pieces") or 0) >= 2]
        if multi:
            outside = {k: rows[k].get("outside_pct") for k in multi}
            mx = max((v for v in outside.values() if v is not None), default=0.0)
            out.append(part_warning("embryo_pieces", len(multi),
                                    {"labels": multi, "outside_pct": outside, "max_outside_pct": mx},
                                    extra_args=(mx,)))
        if source == "draw":
            if extra.get("orphans"):
                out.append(part_warning("region_orphan", int(extra["orphans"]),
                                        {"labels": [], "regions": list(extra.get("orphan_ids") or [])}))
            if extra.get("shared"):
                out.append(part_warning("region_shared", int(extra["shared"]),
                                        {"labels": list(extra.get("shared_labels") or []),
                                         "regions": list(extra.get("shared_ids") or [])}))
        return out
    if extra.get("fill_used"):
        out.append(part_warning("lumen_fill_on", details={"labels": []}))
    else:
        missing = [k for k in labels if rows[k].get("lumen_px") is None]
        if missing:
            out.append(part_warning("lumen_missing", len(missing), {"labels": missing}))
    enclosed = {k: list(rows[k].get("enclosed_objects") or []) for k in labels if rows[k].get("enclosed_objects")}
    if enclosed:
        out.append(part_warning("lumen_objects", len(enclosed), {"labels": sorted(enclosed), "enclosed": enclosed}))
    many = [k for k in labels if rows[k].get("lumen_px")
            and rows[k].get("second_px", 0) >= LUMEN_MANY_RATIO * rows[k]["lumen_px"]]
    if many:
        ratio = max(100.0 * rows[k]["second_px"] / rows[k]["lumen_px"] for k in many)
        out.append(part_warning("lumen_many", len(many),
                                {"labels": many, "second_px": {k: rows[k]["second_px"] for k in many},
                                 "lumen_px": {k: rows[k]["lumen_px"] for k in many}, "max_ratio_pct": ratio},
                                extra_args=(ratio,)))
    edge = [k for k in labels if rows[k].get("edge")]
    if edge:
        out.append(part_warning("lumen_edge", len(edge), {"labels": edge}))
    return out
