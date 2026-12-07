"""붙은 물체 분리(docs/SPEC.md 5.4). 기준은 ImageJ 의 Process > Binary > Watershed 입니다.

공개 함수
- split_touching(mask)      : 정수(int32) 라벨 영상. 0 = 배경. (plantimg.api 가 내보내는 함수)
- split_touching_info(mask) : (labels, info). info 에 '어느 라벨이 분리로 생겼는지'가 들어 있습니다.

ImageJ 가 하는 일(ij/plugin/filter/EDM.java 의 toWatershed,
ij/plugin/filter/MaximumFinder.java 의 findMaxima, ImageJ 1.54p 소스에서 확인)
 1. 물체 픽셀마다 가장 가까운 배경까지의 거리(거리 지도)를 구합니다. 영상 바깥은 배경이 아닙니다.
 2. 거리 지도의 봉우리 높이를 보정합니다(trueEdmHeight. 봉우리가 픽셀 사이에 있을 때를 어림).
 3. 봉우리 가운데 '더 높은 곳으로 가려면 0.5 넘게 내려가야 하는 것'만 남깁니다. 남은 봉우리에서
    0.5 안쪽으로 이어진 영역 전체가 표식(MAX_AREA)이 됩니다. 한 점이 아니라 영역입니다.
 4. 거리 지도를 8비트 단계(1~254)로 바꾸고, 표식 없는 봉우리는 표식과 이어지는 높이까지 깎습니다.
 5. 높은 단계부터 한 단계씩 표식을 넓혀 갑니다. 서로 다른 덩어리를 잇게 되는 픽셀은 채우지 않아서
    1픽셀 폭의 선이 남고, 그 선이 배경(0)이 됩니다.

이 파일은 2~5 를 같은 규칙대로 numpy 로 묶어 계산합니다. 줄 단위로 옮긴 느린 이식본
(tests/unit/test_split_imagej_port.py)과 픽셀 단위로 같은지 단위 시험에서 확인합니다.

ImageJ 와 일부러 다르게 한 곳
 - 거리 지도: ImageJ 는 빠른 근사(소스 주석: 거리 13 미만은 정확, 그 이상은 드물게 -0.09 까지
   작게 나옴)를 쓰고, 여기서는 정확한 유클리드 거리 변환을 씁니다.
 - 선 되돌리기: ImageJ 가 배경으로 바꾼 픽셀 가운데 '한 조각에만 닿아 있는 것'은 그 조각에
   돌려줍니다. 나누는 데 쓰이지 않은 픽셀이기 때문입니다. 그래서 나뉘지 않은 물체는 입력과
   픽셀 하나 다르지 않습니다(분리를 켜도 한 알의 계측값이 바뀌지 않습니다).
 - 끊는 선 확인: ImageJ 의 규칙은 허리가 양쪽 볼록한 곳보다 1픽셀쯤만 가늘어도 나눕니다. 그래서
   옆구리가 파인 낟알(콩팥 모양), 두께가 고르지 않은 고리, 네모 테두리도 나눕니다(이식본으로 확인).
   여기서는 끊는 선의 끝이 물체 바깥 윤곽에 닿는 곳마다 '파인 곳(오목한 곳)'인지 봅니다. 선 양쪽
   두 조각을 합친 모양의 볼록껍질에서 그 끝점까지의 깊이가 기준(_MIN_NOTCH_DEPTH 픽셀과, 두 조각
   가운데 가는 쪽 반폭의 _NOTCH_DEPTH_RATIO 배 중 큰 값)보다 얕으면 그 선은 되돌립니다. 맞닿은
   두 알은 선의 두 끝이 모두 깊게 파인 곳에 있으므로 그대로 나뉩니다. 가장자리의 작은 돌기가
   떨어져 나온 부스러기(반폭 _MIN_PIECE_HALF_WIDTH 픽셀 미만)도 되돌립니다.
 - 처리 단위: 8-연결 덩어리의 경계 상자마다 따로 계산합니다(결과는 영상 전체를 한 번에 한
   것과 같습니다. 8비트 단계의 눈금만은 ImageJ 처럼 영상 전체의 최대 거리로 정합니다).
"""

import warnings

import cv2
import numpy as np
from scipy import ndimage
from skimage.morphology import reconstruction

__all__ = ["split_touching", "split_touching_info"]

# MaximumFinder 의 상수(자바 float 그대로)
_F32 = np.float32
_SQRT2 = _F32(1.4142135624)
_TOLERANCE = _F32(0.5)          # EDM.MAXFINDER_TOLERANCE
# watershedSegment 가 표식을 넓히는 방향 순서(대각선 먼저). 0 = 왼쪽 위로, 1 = 위로, ... 시계 방향.
_DIRECTION_SEQUENCE = (7, 3, 1, 5, 0, 4, 2, 6)
_EIGHT = np.ones((3, 3), dtype=bool)
_ROW_CHUNK = 1 << 22            # 큰 라벨 영상을 훑을 때 한 번에 다루는 픽셀 수
# 끊는 선 확인(ImageJ 에는 없는 단계). 선의 끝이 바깥 윤곽에 닿는 곳은 이만큼은 파여 있어야 합니다.
_MIN_NOTCH_DEPTH = 2.0          # 픽셀. 매끈한 윤곽의 계단 무늬(1픽셀 미만)와 구별하기 위한 바닥값
_NOTCH_DEPTH_RATIO = 0.10       # 두 조각 가운데 가는 쪽의 반폭(내접원 반지름)에 대한 비율
_MIN_PIECE_HALF_WIDTH = 1.5     # 픽셀. 반폭이 이보다 작은 조각(폭 3픽셀 미만의 부스러기)은 따로 떼지 않습니다
_NEIGHBOUR_OFFSETS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


# ---------------------------------------------------------------------------
# 공개 함수
# ---------------------------------------------------------------------------

def split_touching(mask):
    """맞닿은 물체를 나눈 라벨 영상을 돌려줍니다(ImageJ 의 Binary > Watershed 와 같은 규칙).

    매개변수
        mask : 2차원 배열. 0 이 아닌 곳이 물체입니다(bool, uint8 모두 됩니다).

    돌려주는 값
        mask 와 크기가 같은 int32 배열. 0 은 배경, 1 부터가 물체입니다.
        - 나뉜 물체 사이의 경계선(1픽셀 폭)은 0 입니다. 그래서 (labels > 0) 의 8-연결 성분이
          라벨과 일대일이고, measure_objects(labels > 0) 가 같은 물체를 잽니다.
        - 번호는 영상을 위에서 아래로, 왼쪽에서 오른쪽으로 훑을 때 처음 만나는 순서입니다.
        - 나뉘지 않은 물체는 입력과 픽셀이 같습니다.

    어느 라벨이 분리로 생겼는지는 split_touching_info 로 알 수 있습니다.
    """
    return split_touching_info(mask)[0]


def split_touching_info(mask):
    """split_touching 과 같은 라벨 영상에, 라벨별 분리 정보를 함께 돌려줍니다.

    돌려주는 값
        (labels, info)
        labels : split_touching(mask) 와 같습니다.
        info   : dict. 배열은 모두 길이가 (라벨 수 + 1) 이고 라벨 번호로 바로 찾습니다(0 번은 배경).
            'n_labels'      : 라벨 수(나눈 뒤의 물체 수)
            'n_parents'     : 나누기 전의 덩어리(8-연결 성분) 수
            'parent'        : int32 배열. 그 라벨이 나온 원래 덩어리의 번호(1 부터, 훑는 순서)
            'n_parts'       : int32 배열. 그 라벨의 원래 덩어리가 몇 개로 나뉘었는지(1 = 안 나뉨)
            'is_split'      : bool 배열. 분리로 생긴 라벨이면 True (n_parts > 1 과 같습니다)
            'split_labels'  : 분리로 생긴 라벨 번호 목록(화면에서 표시를 달 대상)
            'n_line_pixels' : 경계선으로 바뀌어 배경이 된 픽셀 수
            'n_rejected_cuts': ImageJ 규칙으로는 끊겼지만 끝이 파인 곳이 아니라서 되돌린 선의 수

    예외
        ValueError : mask 가 2차원 배열이 아닐 때.
    """
    return _split(mask, check_cuts=True)


def _split(mask, check_cuts=True):
    """split_touching_info 의 본체입니다. check_cuts=False 이면 끊는 선 확인을 건너뜁니다.

    check_cuts=False 의 결과는 ImageJ Watershed 규칙에 '한 조각에만 닿은 선 픽셀 되돌리기'만
    더한 것입니다(시험에서 줄 단위 이식본과 견줄 때 씁니다).
    """
    binary = _as_binary(mask)
    height, width = binary.shape
    if binary.size == 0:
        return np.zeros(binary.shape, dtype=np.int32), _empty_info()

    n_all, labels, stats, _ = cv2.connectedComponentsWithStats(
        binary, connectivity=8, ltype=cv2.CV_32S
    )
    n_parents = n_all - 1
    if n_parents == 0:
        return labels, _empty_info()

    first = _first_pixel_index(labels, n_parents)        # 덩어리마다 처음 만나는 픽셀의 위치
    parent_first = first.copy()

    # 1단계: 덩어리마다 거리 지도와 표식을 구합니다. 표식이 둘 이상인 것만 남겨 둡니다.
    pending = []
    global_max = 1.0
    for index in range(1, n_parents + 1):
        x, y, box_w, box_h, area = (int(v) for v in stats[index])
        touches_edge = x == 0 or y == 0 or x + box_w == width or y + box_h == height
        if not touches_edge and (area <= 4 or min(box_w, box_h) <= 2):
            # 모든 픽셀이 배경과 변을 맞대고 있어 거리가 1 뿐입니다. 이런 덩어리는 봉우리 높이가
            # 1~1.5 사이라 허용차 0.5 로는 둘로 갈릴 수 없습니다.
            continue
        y0, y1 = max(y - 1, 0), min(y + box_h + 1, height)
        x0, x1 = max(x - 1, 0), min(x + box_w + 1, width)
        window = (slice(y0, y1), slice(x0, x1))
        blob = labels[window] == index
        if blob.all():
            # 배경이 한 픽셀도 없는 영상입니다. ImageJ 도 이때는 아무것도 나누지 않습니다.
            continue
        edm = _exact_edm(blob)
        global_max = max(global_max, float(edm.max()))
        max_area = _max_area(edm, _true_edm_height(edm))
        n_markers = cv2.connectedComponents(max_area.view(np.uint8), connectivity=8)[0] - 1
        if n_markers >= 2:
            pending.append((index, window, edm, max_area))

    # 2단계: 표식이 둘 이상인 덩어리만 실제로 나눕니다.
    parent_of = list(range(n_parents + 1))               # 라벨 번호 -> 원래 덩어리 번호(임시 번호)
    first_list = None
    n_line_pixels = 0
    n_rejected_cuts = 0
    for index, window, edm, max_area in pending:
        blob = edm > 0
        levels = _cleanup_maxima(_make8bit(edm, max_area, global_max))
        segmented = _watershed_levels(levels)
        n_pieces, pieces = cv2.connectedComponents(
            segmented.view(np.uint8), connectivity=8, ltype=cv2.CV_32S
        )
        n_pieces -= 1
        if n_pieces <= 1:
            continue                                     # 선이 생겼더라도 조각이 하나면 그대로 둡니다
        _restore_unneeded_line_pixels(pieces, blob)
        if check_cuts:
            rejected = _reject_cuts_without_notches(pieces, blob, edm, n_pieces)
            if rejected:
                n_rejected_cuts += rejected
                _restore_unneeded_line_pixels(pieces, blob)
                n_pieces, pieces = cv2.connectedComponents(
                    (pieces > 0).view(np.uint8), connectivity=8, ltype=cv2.CV_32S
                )
                n_pieces -= 1
                if n_pieces <= 1:
                    continue
        if first_list is None:
            first_list = first.tolist()
        y0, x0 = window[0].start, window[1].start
        piece_first = _first_pixel_index(pieces, n_pieces)
        ids = np.zeros(n_pieces + 1, dtype=np.int32)
        for piece in range(1, n_pieces + 1):
            row, col = divmod(int(piece_first[piece]), pieces.shape[1])
            position = (y0 + row) * width + (x0 + col)
            if piece == 1:
                ids[piece] = index
                first_list[index] = position
            else:
                ids[piece] = len(parent_of)
                parent_of.append(index)
                first_list.append(position)
        region = labels[window]
        region[blob] = ids[pieces[blob]]
        n_line_pixels += int(np.count_nonzero(blob & (pieces == 0)))

    if first_list is not None:
        first = np.asarray(first_list, dtype=np.int64)
    n_labels = len(parent_of) - 1

    # 번호를 훑는 순서(위에서 아래, 왼쪽에서 오른쪽)로 다시 매깁니다.
    order = np.argsort(first[1:], kind="stable") + 1     # order[k] = (k+1) 번이 될 임시 번호
    lut = np.zeros(n_labels + 1, dtype=np.int32)
    lut[order] = np.arange(1, n_labels + 1, dtype=np.int32)
    if not np.array_equal(lut, np.arange(n_labels + 1)):
        _apply_lut_in_place(labels, lut)

    parent_order = np.argsort(parent_first[1:], kind="stable") + 1
    parent_rank = np.zeros(n_parents + 1, dtype=np.int32)
    parent_rank[parent_order] = np.arange(1, n_parents + 1, dtype=np.int32)

    parent = np.zeros(n_labels + 1, dtype=np.int32)
    parent[lut[1:]] = parent_rank[np.asarray(parent_of[1:], dtype=np.int64)]
    counts = np.bincount(parent[1:], minlength=n_parents + 1)
    n_parts = np.zeros(n_labels + 1, dtype=np.int32)
    n_parts[1:] = counts[parent[1:]]
    is_split = n_parts > 1
    info = {
        "n_labels": int(n_labels),
        "n_parents": int(n_parents),
        "parent": parent,
        "n_parts": n_parts,
        "is_split": is_split,
        "split_labels": [int(v) for v in np.flatnonzero(is_split)],
        "n_line_pixels": int(n_line_pixels),
        "n_rejected_cuts": int(n_rejected_cuts),
    }
    return labels, info


# ---------------------------------------------------------------------------
# 내부 함수: 입력 확인과 번호 매기기
# ---------------------------------------------------------------------------

def _as_binary(mask):
    """mask 를 0/1 의 uint8 2차원 배열로 바꿉니다."""
    arr = np.asarray(mask)
    if arr.ndim != 2:
        raise ValueError(
            "마스크는 2차원 배열이어야 합니다. 받은 배열의 모양: %s" % (arr.shape,)
        )
    if arr.dtype == np.bool_:
        return np.ascontiguousarray(arr).view(np.uint8)
    return np.ascontiguousarray(arr != 0).view(np.uint8)


def _empty_info():
    return {
        "n_labels": 0,
        "n_parents": 0,
        "parent": np.zeros(1, dtype=np.int32),
        "n_parts": np.zeros(1, dtype=np.int32),
        "is_split": np.zeros(1, dtype=bool),
        "split_labels": [],
        "n_line_pixels": 0,
        "n_rejected_cuts": 0,
    }


def _first_pixel_index(labels, n_labels):
    """라벨마다, 영상을 위에서 아래·왼쪽에서 오른쪽으로 훑을 때 처음 만나는 픽셀의 일렬 번호.

    돌려주는 값은 길이 n_labels + 1 의 int64 배열입니다(0 번 칸은 쓰지 않습니다).
    """
    height, width = labels.shape
    sentinel = np.iinfo(np.int64).max
    first = np.full(n_labels + 1, sentinel, dtype=np.int64)
    rows_per_chunk = max(1, _ROW_CHUNK // max(1, width))
    for r0 in range(0, height, rows_per_chunk):
        chunk = labels[r0:r0 + rows_per_chunk].ravel()
        positions = np.flatnonzero(chunk)
        if positions.size == 0:
            continue
        values = chunk[positions]
        found = np.full(n_labels + 1, sentinel, dtype=np.int64)
        # 뒤에서부터 써 넣으면 같은 라벨에는 가장 앞의 위치가 마지막에 남습니다.
        found[values[::-1]] = positions[::-1] + r0 * width
        np.minimum(first, found, out=first)
    return first


def _apply_lut_in_place(labels, lut):
    """labels 의 번호를 lut[번호] 로 바꿉니다(큰 영상에서 임시 배열이 커지지 않게 줄 묶음으로)."""
    height, width = labels.shape
    rows_per_chunk = max(1, _ROW_CHUNK // max(1, width))
    for r0 in range(0, height, rows_per_chunk):
        part = labels[r0:r0 + rows_per_chunk]
        part[...] = lut[part]


# ---------------------------------------------------------------------------
# 내부 함수: ImageJ 의 규칙
# ---------------------------------------------------------------------------

def _reconstruct(seed, cover):
    """8-이웃 형태학적 재구성(팽창). 값의 순위만 쓰므로 float32 값이 그대로 보존됩니다."""
    with warnings.catch_warnings():
        # scikit-image 0.26 이 NumPy 2.5 에서 내는 내부 경고(배열 shape 직접 설정)를 가립니다.
        warnings.simplefilter("ignore", DeprecationWarning)
        return reconstruction(seed, cover, method="dilation", footprint=_EIGHT)


def _exact_edm(blob):
    """정확한 유클리드 거리 지도(float32). 배열 바깥은 배경으로 치지 않습니다.

    ImageJ 의 makeFloatEDM(ip, 0, false) 에 해당합니다(ImageJ 는 근사, 여기는 정확한 값).
    거리의 제곱은 정수라서 정확하고, 그 제곱근을 float32 로 둡니다.
    """
    return ndimage.distance_transform_edt(blob).astype(np.float32)


def _true_edm_height(edm):
    """MaximumFinder.trueEdmHeight 를 영상 전체에 한 번에 적용합니다(float32 연산 그대로).

    거리 지도의 봉우리나 능선은 픽셀 한가운데에 있지 않을 수 있어서, 마주 보는 두 이웃의 값으로
    실제 높이를 어림합니다. 배열 가장자리 픽셀과 배경은 원래 값을 그대로 둡니다.
    """
    edm = np.asarray(edm, dtype=np.float32)
    out = edm.copy()
    if edm.shape[0] < 3 or edm.shape[1] < 3:
        return out
    v = edm[1:-1, 1:-1]
    true_h = v + _F32(0.5) * _SQRT2                      # 실제 높이는 이보다 높을 수 없습니다
    ridge_or_max = np.zeros(v.shape, dtype=bool)
    # 방향 d 와 맞은편: 0 = 위/아래, 1 = 오른쪽 위/왼쪽 아래, 2 = 오른쪽/왼쪽, 3 = 오른쪽 아래/왼쪽 위
    pairs = (
        (edm[:-2, 1:-1], edm[2:, 1:-1], _F32(1)),
        (edm[:-2, 2:], edm[2:, :-2], _SQRT2),
        (edm[1:-1, 2:], edm[1:-1, :-2], _F32(1)),
        (edm[2:, 2:], edm[:-2, :-2], _SQRT2),
    )
    for v1, v2, step in pairs:
        on_ridge = (v >= v1) & (v >= v2)
        h = np.where(on_ridge, (v1 + v2) / _F32(2), np.minimum(v1, v2)) + step
        np.minimum(true_h, h, out=true_h)
        ridge_or_max |= on_ridge
    inner = np.where(ridge_or_max & (v != 0), true_h, v)
    out[1:-1, 1:-1] = inner
    return out


def _max_area(edm, true_height):
    """표식이 되는 봉우리 영역(MaximumFinder 의 MAX_AREA)을 bool 영상으로 돌려줍니다.

    analyzeAndMarkMaxima 의 규칙을 풀어 쓰면 이렇습니다. 물체 픽셀 s 의 보정 높이를 T(s) 라 할 때,
    T >= T(s) - 0.5 인 픽셀만 밟아서(8-이웃) s 에서 갈 수 있는 영역을 C(s) 라 합니다. C(s) 안에
    T(s) 보다 높은 픽셀이 없으면 C(s) 전체가 표식입니다.

    계산은 형태학적 재구성 한 번으로 합니다. 씨앗 = T - 0.5, 덮개 = T 보다 한 눈금(float32) 큰 값으로
    재구성한 결과를 R 이라 하면, 'C(s) 에 더 높은 픽셀이 없다' 는 'R(s) == T(s) - 0.5' 와 같고,
    그때 C(s) 는 {R <= T} 의 8-연결 성분 가운데 s 가 든 것과 같습니다(덮개를 한 눈금 올린 것은
    '>= T(s) - 0.5' 의 등호를 ImageJ 와 똑같이 처리하기 위해서입니다).
    """
    foreground = edm > 0
    out = np.zeros(edm.shape, dtype=bool)
    if not foreground.any():
        return out
    # 표식의 봉우리 s 는 8-이웃에 더 높은 픽셀이 없는 곳에만 있을 수 있습니다. 그런 픽셀 가운데 가장
    # 낮은 높이에서 0.5 를 뺀 값보다 낮은 픽셀은 어느 C(s) 에도 들지 못하므로 계산에서 뺍니다.
    padded = np.pad(true_height, 1)
    highest_neighbour = np.zeros(edm.shape, dtype=np.float32)
    for dy, dx in _NEIGHBOUR_OFFSETS:
        np.maximum(
            highest_neighbour,
            padded[1 + dy:1 + dy + edm.shape[0], 1 + dx:1 + dx + edm.shape[1]],
            out=highest_neighbour,
        )
    candidates = foreground & (true_height >= highest_neighbour)
    floor = true_height[candidates].min() - _TOLERANCE
    relevant = foreground & (true_height >= floor)
    rows = np.flatnonzero(relevant.any(axis=1))
    cols = np.flatnonzero(relevant.any(axis=0))
    window = (slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1))
    relevant = relevant[window]
    height = true_height[window]

    low = _F32(-1)
    seed = np.where(relevant, height - _TOLERANCE, low).astype(np.float32)
    cover = np.where(
        relevant, np.nextafter(height, _F32(np.inf), dtype=np.float32), low
    ).astype(np.float32)
    rec = _reconstruct(seed, cover)
    accepted = relevant & (rec == seed)
    within = relevant & (rec <= height)
    n, comp = cv2.connectedComponents(within.view(np.uint8), connectivity=8, ltype=cv2.CV_32S)
    keep = np.zeros(n, dtype=bool)
    keep[comp[accepted]] = True
    keep[0] = False
    out[window] = keep[comp]
    return out


def _make8bit(edm, max_area, global_max):
    """MaximumFinder.make8bit(EDM 일 때): 거리 지도를 1~254 단계로, 표식은 255, 배경은 0 으로.

    global_max 는 영상 전체의 최대 거리입니다. 253 을 넘으면 단계가 거칠어집니다(ImageJ 와 같음).
    """
    min_value = 1.0
    span = float(global_max) - min_value
    offset = min_value - span * (1.0 / 253 / 2 - 1e-6)
    factor = 253.0 / span if span > 0 else np.inf
    if factor > 1:
        factor = 1.0                                     # 거리 지도에서는 1 보다 촘촘하게 하지 않습니다
    scaled = 1.0 + np.floor((edm.astype(np.float64) - offset) * factor + 0.5)   # Math.round
    out = np.clip(scaled, 1, 254).astype(np.uint8)
    out[max_area] = 255
    out[edm < 0.5] = 0
    return out


def _cleanup_maxima(levels):
    """MaximumFinder.cleanupMaxima: 표식 없는 봉우리를 표식과 이어지는 높이까지 깎습니다.

    ImageJ 는 봉우리마다 아래로 내려가며 표식에 닿는 단계를 찾아 그 위를 평평하게 만듭니다.
    결과는 '표식(255)을 씨앗으로 한 8-이웃 형태학적 재구성'과 같습니다.
    """
    seed = np.where(levels == 255, 255, 0).astype(np.uint8)
    return _reconstruct(seed, levels).astype(np.uint8)


def _make_fate_table():
    """MaximumFinder.makeFateTable: 3×3 이웃의 채워진 모양(0~255)마다 채워도 되는 방향의 비트.

        x-1  x  x+1
    y-1 128   1   2
    y    64   .   4
    y+1  32  16   8
    방향 i 로 넓힐 때는 맞은편 이웃이 채워져 있어야 합니다. 채워진 이웃이 두 무리 이상으로
    떨어져 있으면(둘레를 돌 때 바뀜이 4번 이상) 어느 방향으로도 채우지 않습니다. 그 픽셀이 선이 됩니다.
    """
    table = np.zeros(256, dtype=np.uint8)
    for item in range(256):
        is_set = [bool(item & (1 << i)) for i in range(8)]
        fate = 0
        for i in range(8):
            if is_set[(i + 4) % 8]:
                fate |= 1 << i
        for i in range(0, 8, 2):                         # 변을 맞댄 이웃이 있으면 양옆 모서리도 채운 것으로 봅니다
            if is_set[i]:
                is_set[(i + 1) % 8] = True
                is_set[(i + 7) % 8] = True
        transitions = sum(is_set[i] != is_set[(i + 1) % 8] for i in range(8))
        table[item] = 0 if transitions >= 4 else fate
    return table


_FATE_TABLE = _make_fate_table()


def _watershed_levels(levels):
    """MaximumFinder.watershedSegment: 높은 단계부터 표식(255)을 넓혀 갑니다. bool 영상을 돌려줍니다.

    levels : 0 = 배경, 1~254 = 단계, 255 = 표식. 표식 없는 봉우리는 미리 깎여 있어야 합니다.
    한 번의 넓히기(processLevel)는 그 직전 상태만 보고 한꺼번에 채우므로 순서와 무관하고,
    그래서 배열 연산으로 똑같이 옮길 수 있습니다. 아무것도 채우지 못한 넓히기는 건너뜁니다.
    """
    height, width = levels.shape
    padded = np.zeros((height + 2, width + 2), dtype=np.uint8)
    padded[1:-1, 1:-1] = levels
    stride = width + 2
    flat = padded.ravel()
    filled = (flat == 255).astype(np.uint8)
    # fate 표의 비트 순서(1, 2, 4, ..., 128)에 맞춘 이웃의 위치
    offsets = np.array(
        [-stride, -stride + 1, 1, stride + 1, stride, stride - 1, -1, -stride - 1], dtype=np.int64
    )
    todo = np.flatnonzero((flat > 0) & (flat < 255))
    if todo.size == 0:
        return filled.reshape(padded.shape)[1:-1, 1:-1].astype(bool)
    todo_levels = flat[todo]
    order = np.argsort(todo_levels, kind="stable")
    todo = todo[order]
    bounds = np.searchsorted(todo_levels[order], np.arange(257))
    carried = todo[:0]
    step = 0                                             # _DIRECTION_SEQUENCE 안에서의 위치
    for level in range(int(todo_levels.max()), 0, -1):
        current = todo[bounds[level]:bounds[level + 1]]
        if carried.size:
            current = np.concatenate([current, carried])
            carried = todo[:0]
        if current.size == 0:
            continue
        step = 0                                         # 단계마다 방향 순서는 처음부터입니다
        while current.size:
            neighbours = filled[current[:, None] + offsets[None, :]]
            index = np.packbits(neighbours, axis=1, bitorder="little").ravel()
            fate = _FATE_TABLE[index]
            possible = int(np.bitwise_or.reduce(fate))
            if possible == 0:
                break                                    # 여덟 방향 모두 채울 것이 없습니다
            while not possible & (1 << _DIRECTION_SEQUENCE[step % 8]):
                step += 1
            direction = _DIRECTION_SEQUENCE[step % 8]
            step += 1
            chosen = (fate & (1 << direction)) != 0
            filled[current[chosen]] = 1
            current = current[~chosen]
        if current.size and level > 1:
            # 닿지 못한 픽셀 가운데 영상 가장자리나 배경에 붙은 것만 다음 단계로 넘깁니다.
            beside_background = (flat[current[:, None] + offsets[None, :]] == 0).any(axis=1)
            carried = current[beside_background]
    return filled.reshape(padded.shape)[1:-1, 1:-1].astype(bool)


def _restore_unneeded_line_pixels(pieces, blob):
    """배경으로 바뀐 픽셀 가운데 한 조각에만 닿은 것을 그 조각에 돌려줍니다(pieces 를 고칩니다).

    서로 다른 두 조각에 닿은 픽셀은 그대로 0 으로 둡니다. 그래서 조각끼리는 8-이웃으로도
    닿지 않습니다. 같은 차례에 이웃한 두 픽셀이 서로 다른 조각으로 가려고 하면 번호가 작은
    쪽만 돌려주고, 다른 쪽은 선으로 남깁니다.
    """
    big = np.iinfo(np.int32).max
    removed = blob & (pieces == 0)
    while removed.any():
        padded = np.pad(pieces, 1)
        low = np.full(pieces.shape, big, dtype=np.int32)
        high = np.zeros(pieces.shape, dtype=np.int32)
        for dy in range(3):
            for dx in range(3):
                if dy == 1 and dx == 1:
                    continue
                nb = padded[dy:dy + pieces.shape[0], dx:dx + pieces.shape[1]]
                np.maximum(high, nb, out=high)
                np.minimum(low, np.where(nb > 0, nb, big), out=low)
        candidate = removed & (high > 0) & (low == high)
        if not candidate.any():
            break
        target = np.where(candidate, high, big)
        padded_target = np.pad(target, 1, constant_values=big)
        rival = np.full(pieces.shape, big, dtype=np.int32)
        for dy in range(3):
            for dx in range(3):
                if dy == 1 and dx == 1:
                    continue
                np.minimum(
                    rival, padded_target[dy:dy + pieces.shape[0], dx:dx + pieces.shape[1]], out=rival
                )
        accept = candidate & (rival >= high)
        pieces[accept] = high[accept]
        removed &= ~accept


def _reject_cuts_without_notches(pieces, blob, edm, n_pieces):
    """끝이 파인 곳에 있지 않은 끊는 선의 양쪽 조각에 같은 번호를 줍니다(pieces 를 고칩니다).

    돌려주는 값은 그렇게 물리친 선의 수입니다. 선 픽셀 자체는 여기서 채우지 않습니다.

    선 픽셀을 '어느 두 조각 사이에 있는가'로 묶고, 묶음 안에서 8-연결로 이어진 것을 선 하나로 봅니다.
    선이 물체 밖(배경이나 구멍)에 닿는 곳마다, 두 조각과 그 사이 선을 합친 모양의 볼록껍질 안쪽으로
    얼마나 들어와 있는지(깊이)를 잽니다. 볼록한 윤곽 위의 점은 깊이가 0 에 가깝고, 두 알이 맞닿아
    생긴 파인 곳이나 구멍 쪽 끝은 깊습니다. 닿는 곳 가운데 하나라도 기준보다 얕으면 그 선은
    목을 지나는 선이 아니라고 보고, 두 조각을 다시 합칩니다. 두 조각 가운데 하나가 폭 3픽셀도
    안 되는 부스러기일 때도 합칩니다(ImageJ 의 규칙은 가장자리의 1~5픽셀짜리 돌기도 떼어 냅니다).
    """
    line_y, line_x = np.nonzero(blob & (pieces == 0))
    if line_y.size == 0:
        return 0
    padded = np.pad(pieces, 1)
    # 배열 바깥은 영상 바깥(배경으로 치지 않음)이거나 덧댄 한 줄 바깥이므로 '물체 밖'으로 세지 않습니다.
    inside = np.pad(blob, 1, constant_values=True)
    neighbours = np.stack(
        [padded[line_y + 1 + dy, line_x + 1 + dx] for dy, dx in _NEIGHBOUR_OFFSETS], axis=1
    )
    touches_outside = np.stack(
        [~inside[line_y + 1 + dy, line_x + 1 + dx] for dy, dx in _NEIGHBOUR_OFFSETS], axis=1
    ).any(axis=1)

    by_pair = {}
    for k, row in enumerate(neighbours.tolist()):
        found = sorted(set(v for v in row if v > 0))
        for a in range(len(found)):
            for b in range(a + 1, len(found)):
                by_pair.setdefault((found[a], found[b]), []).append(k)
    if not by_pair:
        return 0

    half_width = ndimage.maximum(edm, labels=pieces, index=np.arange(1, n_pieces + 1))
    boxes = ndimage.find_objects(pieces, max_label=n_pieces)
    root = list(range(n_pieces + 1))

    def find(v):
        while root[v] != v:
            root[v] = root[root[v]]
            v = root[v]
        return v

    rejected = 0
    for (first, second), members in by_pair.items():
        thinner = float(min(half_width[first - 1], half_width[second - 1]))
        need = max(_MIN_NOTCH_DEPTH, _NOTCH_DEPTH_RATIO * thinner)
        hull = None
        for segment in _connected_groups(members, line_y, line_x):
            if thinner < _MIN_PIECE_HALF_WIDTH:
                # 가장자리의 작은 돌기가 떨어져 나온 부스러기입니다. 알이 아니므로 되돌립니다.
                rejected += 1
                root[find(second)] = find(first)
                continue
            ends = _connected_groups(
                [k for k in segment if touches_outside[k]], line_y, line_x
            )
            if not ends:
                continue                                 # 물체 밖에 닿지 않는 선(다른 선과 만나는 선)
            if hull is None:
                hull = _hull_of_pair(pieces, boxes, first, second, members, line_y, line_x)
            shallow = False
            for end in ends:
                depth = min(
                    cv2.pointPolygonTest(hull, (float(line_x[k]), float(line_y[k])), True)
                    for k in end
                )
                if depth < need:
                    shallow = True
                    break
            if shallow:
                rejected += 1
                root[find(second)] = find(first)
    if not rejected:
        return 0
    # 합칠 조각에 같은 번호를 줍니다. 그 사이의 선 픽셀은 이제 한 조각에만 닿으므로, 부른 쪽에서
    # _restore_unneeded_line_pixels 를 다시 돌리면 채워집니다(다른 조각에도 닿은 픽셀은 선으로 남습니다).
    lut = np.array([find(v) for v in range(n_pieces + 1)], dtype=pieces.dtype)
    pieces[...] = lut[pieces]
    return rejected


def _connected_groups(members, ys, xs):
    """members(픽셀 번호 목록)를 8-이웃으로 이어진 묶음들로 나눕니다."""
    if not members:
        return []
    where = {(int(ys[k]), int(xs[k])): k for k in members}
    groups = []
    while where:
        start, k0 = where.popitem()
        group = [k0]
        stack = [start]
        while stack:
            y, x = stack.pop()
            for dy, dx in _NEIGHBOUR_OFFSETS:
                k = where.pop((y + dy, x + dx), None)
                if k is not None:
                    group.append(k)
                    stack.append((y + dy, x + dx))
        groups.append(group)
    return groups


def _hull_of_pair(pieces, boxes, first, second, members, line_y, line_x):
    """두 조각과 그 사이 선 픽셀을 합친 모양의 볼록껍질(픽셀 중심 좌표, OpenCV 의 점 배열)."""
    box_a, box_b = boxes[first - 1], boxes[second - 1]
    idx = np.asarray(members, dtype=np.int64)
    y0 = min(box_a[0].start, box_b[0].start, int(line_y[idx].min()))
    y1 = max(box_a[0].stop, box_b[0].stop, int(line_y[idx].max()) + 1)
    x0 = min(box_a[1].start, box_b[1].start, int(line_x[idx].min()))
    x1 = max(box_a[1].stop, box_b[1].stop, int(line_x[idx].max()) + 1)
    part = pieces[y0:y1, x0:x1]
    union = (part == first) | (part == second)
    union[line_y[idx] - y0, line_x[idx] - x0] = True
    rows = np.flatnonzero(union.any(axis=1))
    sub = union[rows]
    left = sub.argmax(axis=1)
    right = sub.shape[1] - 1 - sub[:, ::-1].argmax(axis=1)
    # 볼록껍질의 꼭짓점은 줄마다의 왼쪽 끝·오른쪽 끝 픽셀 안에 있습니다.
    points = np.concatenate([
        np.stack([left + x0, rows + y0], axis=1),
        np.stack([right + x0, rows + y0], axis=1),
    ]).astype(np.int32)
    return cv2.convexHull(points)


def _imagej_segmented(mask):
    """ImageJ Watershed 규칙 그대로의 결과(bool). 선 되돌리기와 지름길이 없는 확인용 경로입니다.

    영상 전체를 한 번에 계산합니다(작은 영상의 시험·비교용). 거리 지도만 정확한 값을 씁니다.
    """
    binary = _as_binary(mask).view(bool)
    if binary.size == 0 or binary.all() or not binary.any():
        return binary.copy()
    edm = _exact_edm(binary)
    max_area = _max_area(edm, _true_edm_height(edm))
    levels = _cleanup_maxima(_make8bit(edm, max_area, float(edm.max())))
    return _watershed_levels(levels) & binary
