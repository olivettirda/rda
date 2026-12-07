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
   떨어져 나온 부스러기(반폭 _MIN_PIECE_HALF_WIDTH 픽셀 미만)는 이웃 한 조각에만 되돌려 붙입니다.
   깊이를 잴 때 더 따지는 것(자세한 것은 _reject_cuts_without_notches):
   · 선의 잴 끝이 모두 바깥 배경에 닿고 끝마다 가까이(_END_REACH 픽셀)에 셋째 조각이 있을 때만
     그 조각까지 넣은 볼록껍질로 잽니다(세 알이 서로 겹친 덩어리에서 가운데 조각의 선처럼, 파인
     곳의 벽이 셋째 알인 경우). 두 조각만으로 잴 끝이 하나라도 있거나 구멍에 닿은 끝은 두 조각만의
     볼록껍질로 잽니다.
   · 두 조각이 스스로 둘러싼 구멍 쪽 끝은 재지 않고, 두 조각이 그런 구멍 가에서만 만나면 합칩니다
     (구멍이 여럿 남은 한 알).
   · 영상 테두리 위에 놓인 볼록껍질의 변은 깊이에 넣지 않습니다(테두리 밖의 모양은 알 수 없음).
     끝점 자체가 테두리 위에 있을 때만은 그 변도 넣습니다.
   · 두 굵은 조각 사이에 낀 가는 조각(반폭이 양쪽의 1/_LINK_WIDTH_RATIO 이하)은 한 차례에 한쪽에만
     합치고, 남은 선은 다음 차례에 다시 잽니다(양쪽에 다 붙어 두 알이 하나가 되지 않게).
   · 합친 뒤 더 합칠 것이 없을 때까지 되풀이합니다. 이 단계는 조각을 합치기만 합니다.
 - 처리 단위: 8-연결 덩어리의 경계 상자마다 따로 계산합니다(결과는 영상 전체를 한 번에 한
   것과 같습니다. 8비트 단계의 눈금만은 ImageJ 처럼 영상 전체의 최대 거리로 정합니다).
"""

import warnings

import cv2
import numpy as np
from scipy import ndimage
from skimage.morphology import reconstruction

__all__ = ["split_touching", "split_touching_info"]


def _quiet_known_skimage_warning():
    """scikit-image 0.26 의 reconstruction 이 NumPy 2.5 이상에서 내는 내부 경고 하나만 가립니다.

    경고 문구: 'Setting the shape on a NumPy array has been deprecated ...'(결과 배열의 shape 직접 설정).
    계산 결과와는 관계가 없는 경고입니다. 예전에는 부를 때마다 warnings.catch_warnings 로 가렸는데,
    그 방법은 프로세스 전체가 함께 쓰는 경고 필터를 저장했다가 되돌리므로 여러 스레드에서 동시에
    부르면 필터가 바뀐 채 남거나 경고가 예외로 샐 수 있었습니다(검증 S-02). 그래서 모듈을 불러올
    때 한 번만, 그 문구와 skimage 모듈에 한정한 필터를 겁니다. 다른 경고는 그대로 보입니다.
    고정 판(NumPy 2.4.6)에서는 이 경고가 나지 않습니다.
    """
    warnings.filterwarnings(
        "ignore",
        message=r"Setting the shape on a NumPy array",
        category=DeprecationWarning,
        module=r"skimage(\.|$)",
    )


_quiet_known_skimage_warning()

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
_END_REACH = 3                  # 픽셀. 선의 끝에서 이 거리 안의 다른 조각은 파인 곳의 벽으로 함께 봅니다
_LINK_WIDTH_RATIO = 2.0         # 반폭이 양쪽 조각의 이 비율분의 1 이하인 조각은 두 조각을 잇는 다리로 봅니다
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
                               (이웃 조각에 되돌려 붙인 부스러기 수를 더한 값)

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
            n_pieces, pieces, rejected = _check_cuts(pieces, blob, edm, n_pieces)
            n_rejected_cuts += rejected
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
    """8-이웃 형태학적 재구성(팽창). 값의 순위만 쓰므로 float32 값이 그대로 보존됩니다.

    경고 필터는 여기서 건드리지 않습니다(모듈 머리의 _quiet_known_skimage_warning 참고).
    """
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
    # 배경으로 바뀐 픽셀(선 픽셀)만 골라 그 8-이웃을 봅니다. 창 전체를 차례마다 훑지 않을 뿐,
    # 차례마다 같은 규칙을 모든 선 픽셀에 한꺼번에 적용하는 것은 같습니다. 창 바깥 이웃은 0 입니다.
    big = np.iinfo(np.int32).max
    ys, xs = np.nonzero(blob & (pieces == 0))
    if ys.size == 0:
        return
    height, width = pieces.shape
    ny = ys[:, None] + np.array([dy for dy, _ in _NEIGHBOUR_OFFSETS])[None, :]
    nx = xs[:, None] + np.array([dx for _, dx in _NEIGHBOUR_OFFSETS])[None, :]
    valid = (ny >= 0) & (ny < height) & (nx >= 0) & (nx < width)
    ny[~valid] = 0
    nx[~valid] = 0
    target = None                                        # 이번 차례에 돌아갈 후보의 조각 번호(아니면 big)
    while ys.size:
        nb = np.where(valid, pieces[ny, nx], 0).astype(np.int32)
        high = nb.max(axis=1)
        low = np.where(nb > 0, nb, big).min(axis=1)
        candidate = np.flatnonzero((high > 0) & (low == high))
        if candidate.size == 0:
            break
        if target is None:
            target = np.full(pieces.shape, big, dtype=np.int32)
        cy, cx, ch = ys[candidate], xs[candidate], high[candidate]
        target[cy, cx] = ch
        rival = np.where(
            valid[candidate], target[ny[candidate], nx[candidate]], big
        ).min(axis=1)
        target[cy, cx] = big
        accept = rival >= ch
        pieces[cy[accept], cx[accept]] = ch[accept]
        keep = np.ones(ys.size, dtype=bool)
        keep[candidate[accept]] = False
        ys, xs, ny, nx, valid = ys[keep], xs[keep], ny[keep], nx[keep], valid[keep]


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


# ---------------------------------------------------------------------------
# 내부 함수: 끊는 선 확인(ImageJ 에는 없는 단계)
# ---------------------------------------------------------------------------

def _check_cuts(pieces, blob, edm, n_pieces):
    """끊는 선 확인 전체입니다. (조각 수, 조각 영상, 되돌린 선의 수)를 돌려줍니다.

    pieces 는 덩어리 하나의 창(경계 상자에 배경 한 줄을 덧댄 것) 안의 조각 번호 영상이고, 선 픽셀
    가운데 한 조각에만 닿은 것은 이미 돌려준 상태여야 합니다. 창은 영상 테두리 쪽으로는 덧대지
    않으므로, 창의 맨 바깥 줄에 물체 픽셀이 있으면 그 줄은 영상 테두리입니다.

    1) 부스러기(반폭 _MIN_PIECE_HALF_WIDTH 픽셀 미만의 조각)를 이웃 한 조각에만 붙입니다.
       부스러기 하나가 두 이웃에 다 붙어 굵은 두 조각을 한 물체로 잇는 일은 없습니다.
    2) 남은 조각 사이의 선마다 끝이 파인 곳에 있는지 보고(_reject_cuts_without_notches), 아니면
       양쪽 조각을 합칩니다. 합치고 나면 어느 구멍을 어느 두 조각이 둘러싸는지가 달라지므로,
       더 합칠 것이 없을 때까지 되풀이합니다. 합치기만 하므로 조각 수가 줄어들 때만 되풀이합니다.
    """
    total = 0
    merged = False
    while n_pieces > 1:
        absorbed, n_pieces = _absorb_slivers(pieces, blob, edm, n_pieces)
        if not absorbed:
            break
        _restore_unneeded_line_pixels(pieces, blob)
        total += absorbed
        merged = True
    hole_cache = {}                                      # 덩어리의 구멍은 조각을 합쳐도 그대로이므로 한 번만 구합니다
    while n_pieces > 1:
        rejected, n_pieces = _reject_cuts_without_notches(pieces, blob, edm, n_pieces, hole_cache)
        if not rejected:
            break
        _restore_unneeded_line_pixels(pieces, blob)
        total += rejected
        merged = True
    if merged:
        # 합친 번호는 픽셀이 이어지지 않은 채일 수 있습니다(세 조각이 만나는 선 픽셀은 채우지 않으므로).
        # 서로 다른 조각은 8-이웃으로 닿지 않으므로, 이어진 덩어리마다 번호를 다시 매기면 됩니다.
        n_pieces, pieces = cv2.connectedComponents(
            (pieces > 0).view(np.uint8), connectivity=8, ltype=cv2.CV_32S
        )
        n_pieces -= 1
    return n_pieces, pieces, total


def _merge_labels(pieces, find, n_pieces):
    """find 로 묶인 조각마다 1 부터 이어지는 새 번호를 줍니다(pieces 를 고칩니다). 새 조각 수를 돌려줍니다.

    묶인 조각들의 픽셀이 아직 이어져 있지 않아도 같은 번호를 줍니다. 다음 차례의 판정은 그 조각들을
    한 조각으로 봅니다.
    """
    lut = np.zeros(n_pieces + 1, dtype=pieces.dtype)
    new_id = {}
    for v in range(1, n_pieces + 1):
        lut[v] = new_id.setdefault(find(v), len(new_id) + 1)
    pieces[...] = lut[pieces]
    return len(new_id)


def _line_pixels(pieces, blob):
    """선 픽셀(물체인데 조각 번호가 0 인 곳)의 위치와, 픽셀마다 닿은 조각 번호들(작은 것부터의 튜플)."""
    line_y, line_x = np.nonzero(blob & (pieces == 0))
    if line_y.size == 0:
        return line_y, line_x, []
    padded = np.pad(pieces, 1)
    neighbours = np.stack(
        [padded[line_y + 1 + dy, line_x + 1 + dx] for dy, dx in _NEIGHBOUR_OFFSETS], axis=1
    )
    neighbours.sort(axis=1)
    touching = []
    for row in neighbours.tolist():
        found = []
        for v in row:
            if v > 0 and (not found or found[-1] != v):
                found.append(v)
        touching.append(tuple(found))
    return line_y, line_x, touching


def _absorb_slivers(pieces, blob, edm, n_pieces):
    """부스러기 조각마다 이웃 한 조각의 번호를 줍니다(pieces 를 고칩니다). 번호를 바꾼 조각 수를 돌려줍니다.

    부스러기는 반폭(조각 안의 최대 거리)이 _MIN_PIECE_HALF_WIDTH 픽셀 미만인 조각입니다. ImageJ 의
    규칙은 가장자리의 1~5픽셀짜리 돌기도 떼어 내는데, 그런 것은 알이 아니므로 되돌립니다.

    붙일 이웃은 '그 이웃과 부스러기 둘에만 닿은 선 픽셀'이 가장 많은 조각입니다(같으면 반폭이 큰
    쪽, 그다음은 번호가 작은 쪽). 그런 픽셀이 있어야 선을 채웠을 때 두 조각이 실제로 이어집니다.
    부스러기마다 이웃 하나만 고르므로, 한 무리로 묶이는 조각 가운데 굵은 조각은 많아야 하나입니다.
    두 알 사이에 낀 부스러기는 한쪽 알에만 붙고, 다른 알과의 선은 남아서 다음 단계에서 판정됩니다.
    선 픽셀 자체는 여기서 채우지 않습니다.
    """
    half_width = np.asarray(
        ndimage.maximum(edm, labels=pieces, index=np.arange(1, n_pieces + 1)), dtype=np.float64
    )
    thin = half_width < _MIN_PIECE_HALF_WIDTH
    if not thin.any():
        return 0, n_pieces
    touching = _line_pixels(pieces, blob)[2]
    shared = {}                                          # (작은 번호, 큰 번호) -> 둘에만 닿은 선 픽셀 수
    for found in touching:
        if len(found) == 2:
            shared[found] = shared.get(found, 0) + 1
    choices = {}                                         # 부스러기 -> [(선 픽셀 수, 이웃의 반폭, -이웃 번호)]
    for (first, second), count in shared.items():
        if thin[first - 1]:
            choices.setdefault(first, []).append((count, half_width[second - 1], -second))
        if thin[second - 1]:
            choices.setdefault(second, []).append((count, half_width[first - 1], -first))
    if not choices:
        return 0, n_pieces
    root = list(range(n_pieces + 1))

    def find(v):
        while root[v] != v:
            root[v] = root[root[v]]
            v = root[v]
        return v

    absorbed = 0
    for piece in sorted(choices):
        mine, target = find(piece), find(-max(choices[piece])[2])
        if mine != target:
            root[mine] = target
            absorbed += 1
    if not absorbed:
        return 0, n_pieces
    return absorbed, _merge_labels(pieces, find, n_pieces)


def _reject_cuts_without_notches(pieces, blob, edm, n_pieces, hole_cache=None):
    """끝이 파인 곳에 있지 않은 끊는 선의 양쪽 조각에 같은 번호를 줍니다(pieces 를 고칩니다).

    돌려주는 값은 그렇게 물리친 선의 수입니다. 선 픽셀 자체는 여기서 채우지 않습니다.
    hole_cache 는 덩어리의 구멍(_hole_labels)을 담아 두는 dict 입니다(되풀이할 때 다시 구하지 않으려고).

    선 픽셀을 '어느 두 조각 사이에 있는가'로 묶고, 묶음 안에서 8-연결로 이어진 것을 선 하나로 봅니다.
    선이 물체 밖(배경이나 구멍)에 닿는 곳을 '끝'이라 하고, 끝마다 두 조각과 그 사이 선을 합친 모양의
    볼록껍질 안쪽으로 얼마나 들어와 있는지(깊이)를 잽니다. 볼록한 윤곽 위의 점은 깊이가 0 에 가깝고,
    두 알이 맞닿아 생긴 파인 곳은 깊습니다. 끝 가운데 하나라도 기준보다 얕으면 그 선은 목을 지나는
    선이 아니라고 보고 두 조각을 다시 합칩니다.

    끝을 볼 때 더 따지는 것
     - 두 조각이 스스로 둘러싼 구멍(두 조각과 그 사이 선만으로 닫히는 배경)에 닿은 끝은 깊이를 재지
       않습니다. 볼록껍질 안쪽이라 언제나 깊게 나오기 때문입니다. 두 조각 사이의 끝이 모두 그런
       구멍에만 있으면, 두 조각은 바깥 윤곽에서 한 번도 만나지 않는 것이므로(구멍이 여럿 남은 한 알의
       안쪽 조각) 합칩니다. 다른 조각까지 있어야 닫히는 틈(세 알 사이의 틈 등)은 여느 끝처럼 잽니다.
     - 선(이어진 선 픽셀 묶음 하나)의 잴 끝이 모두 바깥 배경에 닿고, 끝마다 _END_REACH 픽셀 안에 다른
       조각이 있으면, 끝마다 그 조각까지 넣은 볼록껍질로 잽니다. 세 알이 서로 겹친 덩어리에서는 가운데
       조각의 선 끝이 다른 두 알 사이의 파인 곳에 놓이는데, 그 파인 곳의 벽은 셋째 조각이라서 두
       조각만의 볼록껍질로는 깊이가 0 에 가깝게 나오기 때문입니다.
       그 밖의 선은 모든 끝을 두 조각만의 볼록껍질로 잽니다. 셋째 조각까지 넣으면 파인 곳이 그 두
       조각 사이가 아니라 한 조각과 셋째 조각 사이에 있어도 깊게 나와서, 한 알을 길이 방향으로 가른
       선(다른 끝은 윤곽의 얕은 물결)이나 오목한 낟알 안의 작은 구멍에서 세 조각이 만나는 선이
       통과하기 때문입니다(검증 V3-01, V3-02).
     - 볼록껍질의 변 가운데 영상 테두리 위에 놓인 변까지의 거리는 깊이에 넣지 않습니다. 테두리 밖의
       모양은 알 수 없는데, 테두리가 파인 곳을 가로질러 자르면 그 변 때문에 깊이가 얕게 나옵니다.
    """
    line_y, line_x, touching = _line_pixels(pieces, blob)
    by_pair = {}
    for k, found in enumerate(touching):
        for a in range(len(found)):
            for b in range(a + 1, len(found)):
                by_pair.setdefault((found[a], found[b]), []).append(k)
    if not by_pair:
        return 0, n_pieces
    # 배열 바깥은 영상 바깥(배경으로 치지 않음)이거나 덧댄 한 줄 바깥이므로 '물체 밖'으로 세지 않습니다.
    inside = np.pad(blob, 1, constant_values=True)
    touches_outside = np.stack(
        [~inside[line_y + 1 + dy, line_x + 1 + dx] for dy, dx in _NEIGHBOUR_OFFSETS], axis=1
    ).any(axis=1)

    half_width = ndimage.maximum(edm, labels=pieces, index=np.arange(1, n_pieces + 1))
    boxes = ndimage.find_objects(pieces, max_label=n_pieces)
    near = np.pad(pieces, _END_REACH)
    if hole_cache is None:
        hole_cache = {}
    holes = hole_cache.get("holes")                      # 덩어리의 구멍(_hole_labels, 처음 필요할 때 구합니다)
    root = list(range(n_pieces + 1))

    def find(v):
        while root[v] != v:
            root[v] = root[root[v]]
            v = root[v]
        return v

    candidates = []                                      # (얕은 정도, 조각, 조각, 물리칠 선의 수)
    for (first, second), members in by_pair.items():
        thinner = float(min(half_width[first - 1], half_width[second - 1]))
        if thinner < _MIN_PIECE_HALF_WIDTH:
            # 이웃에 붙지 못한 부스러기입니다(그 이웃과만 닿은 선 픽셀이 없음). 붙이면 다른 조각과
            # 닿게 되므로 따로 둡니다.
            continue
        need = max(_MIN_NOTCH_DEPTH, _NOTCH_DEPTH_RATIO * thinner)
        hulls = {}                                       # 함께 넣은 다른 조각들 -> 볼록껍질의 변
        enclosed = None                                  # 두 조각이 스스로 둘러싼 구멍 번호들
        n_open = n_closed = n_shallow = 0
        score = None
        for segment in _connected_groups(members, line_y, line_x):
            ends = _connected_groups([k for k in segment if touches_outside[k]], line_y, line_x)
            shallow = closed_only = False
            measured = []                                # 잴 끝마다 (끝, 가까운 다른 조각들)
            for end in ends:
                if holes is None:
                    holes = hole_cache["holes"] = _hole_labels(blob)
                touched = _background_touched(end, line_y, line_x, blob)
                hole_ids = holes[0][touched[:, 0], touched[:, 1]]
                if (hole_ids > 0).all():
                    if enclosed is None:
                        enclosed = _holes_enclosed_by(
                            pieces, holes, (first, second), members, line_y, line_x, boxes
                        )
                    if np.isin(hole_ids, enclosed).all():
                        closed_only = True
                        continue                         # 두 조각이 둘러싼 구멍에만 닿은 끝
                    n_open += 1
                    measured.append((end, ()))           # 구멍에만 닿은 끝은 두 조각만으로 잽니다
                    continue
                n_open += 1
                others = set(np.unique(np.concatenate([
                    near[line_y[k]:line_y[k] + 2 * _END_REACH + 1,
                         line_x[k]:line_x[k] + 2 * _END_REACH + 1].ravel()
                    for k in end
                ])).tolist()) - {0, first, second}
                measured.append((end, tuple(sorted(others))))
            # 셋째 조각까지 넣어 재는 것은 잴 끝이 모두 '바깥 배경에 닿고 셋째 조각이 가까운 끝'일 때뿐입니다.
            # 두 조각만으로 잴 끝이 하나라도 있으면 이 선은 두 조각 사이의 선으로 보고 모든 끝을 두 조각만의
            # 볼록껍질로 잽니다(검증 V3-01, V3-02).
            if not all(key for _, key in measured):
                measured = [(end, ()) for end, _ in measured]
            for end, key in measured:
                edges = hulls.get(key)
                if edges is None:
                    edges = hulls[key] = _hull_edges(
                        pieces, boxes, (first, second) + key, members, line_y, line_x
                    )
                idx = np.asarray(end, dtype=np.int64)
                points = np.stack([line_x[idx], line_y[idx]], axis=1).astype(np.float64)
                depth = float(_depth_inside(edges, points, blob.shape).min())
                if depth < need:
                    shallow = True
                    score = depth / need if score is None else min(score, depth / need)
                    break
            if shallow:
                n_shallow += 1
            elif closed_only:
                n_closed += 1
        if n_shallow:
            candidates.append((score, first, second, n_shallow))
        elif n_closed and not n_open:
            # 두 조각은 둘이서 둘러싼 구멍 가에서만 만납니다. 바깥 윤곽의 파인 곳이 없으므로 합칩니다.
            candidates.append((-1.0, first, second, n_closed))
    # 두 굵은 조각 사이에 낀 가는 조각(반폭이 양쪽 조각의 1/_LINK_WIDTH_RATIO 이하)은 어느 쪽과 따로
    # 보아도 '돌기'처럼 얕게 나옵니다. 둘 다 합치면 두 알이 하나가 되므로, 이번 차례에는 가장 얕은
    # 쪽에만 합치고, 남은 선은 다음 차례에 커진 조각의 볼록껍질로 다시 잽니다.
    thick_partners = {}                                  # 가는 조각 -> [(얕은 정도, 굵은 상대)]
    for score, first, second, count in candidates:
        if score < 0:
            continue                                     # 구멍 가에서만 만나는 두 조각은 늘 합칩니다
        for piece, partner in ((first, second), (second, first)):
            if half_width[partner - 1] >= _LINK_WIDTH_RATIO * half_width[piece - 1]:
                thick_partners.setdefault(piece, []).append((score, partner))
    postponed = set()
    for piece, options in thick_partners.items():
        if len(options) >= 2:
            best = min(options)[1]
            postponed.update((min(piece, partner), max(piece, partner))
                             for _, partner in options if partner != best)
    rejected = 0
    for score, first, second, count in candidates:
        if (first, second) in postponed:
            continue
        rejected += count
        root[find(second)] = find(first)
    if not rejected:
        return 0, n_pieces
    # 합칠 조각에 같은 번호를 줍니다. 그 사이의 선 픽셀은 이제 한 조각에만 닿으므로, 부른 쪽에서
    # _restore_unneeded_line_pixels 를 다시 돌리면 채워집니다(다른 조각에도 닿은 픽셀은 선으로 남습니다).
    return rejected, _merge_labels(pieces, find, n_pieces)


def _background_touched(end, line_y, line_x, blob):
    """끝(선 픽셀 번호 목록)의 8-이웃 가운데 배경 픽셀의 (y, x) 배열. 배열 바깥은 넣지 않습니다."""
    height, width = blob.shape
    idx = np.asarray(end, dtype=np.int64)
    ys = (line_y[idx][:, None] + np.array([dy for dy, _ in _NEIGHBOUR_OFFSETS])[None, :]).ravel()
    xs = (line_x[idx][:, None] + np.array([dx for _, dx in _NEIGHBOUR_OFFSETS])[None, :]).ravel()
    ok = (ys >= 0) & (ys < height) & (xs >= 0) & (xs < width)
    ys, xs = ys[ok], xs[ok]
    ok = ~blob[ys, xs]
    return np.stack([ys[ok], xs[ok]], axis=1)


def _enclosed_background(solid):
    """solid(bool 영상)가 아닌 곳을 4-이웃으로 묶어, 배열 테두리에 닿지 않는 묶음(구멍)에 1 부터 번호를 줍니다.

    돌려주는 값은 (번호 영상, 묶음 번호 -> 구멍이면 True 인 bool 배열)입니다. 번호 영상의 0 은 solid 입니다.
    창의 테두리는 덧댄 배경 한 줄이거나 영상 테두리이므로, 영상 테두리와 함께라야 닫히는 곳은
    구멍으로 치지 않습니다.
    """
    n, comp = cv2.connectedComponents(
        np.logical_not(solid).view(np.uint8), connectivity=4, ltype=cv2.CV_32S
    )
    is_hole = np.ones(n, dtype=bool)
    for edge in (comp[0], comp[-1], comp[:, 0], comp[:, -1]):
        is_hole[edge] = False
    is_hole[0] = False
    return comp, is_hole


def _hole_labels(blob):
    """덩어리의 구멍마다 번호를 매깁니다. (번호 영상, 구멍 번호들, 구멍마다 픽셀 하나의 y, x)를 돌려줍니다.

    번호 영상은 구멍이 아닌 곳(물체와 바깥 배경)이 0 입니다.
    """
    comp, is_hole = _enclosed_background(blob)
    image = np.where(is_hole, np.arange(is_hole.size), 0).astype(np.int32)[comp]
    ids = np.flatnonzero(is_hole)
    first = _first_pixel_index(comp, is_hole.size - 1)[ids]
    return image, ids, first // blob.shape[1], first % blob.shape[1]


def _holes_enclosed_by(pieces, holes, labels, members, line_y, line_x, boxes):
    """덩어리의 구멍 가운데, labels 의 조각들과 선 픽셀 members 만으로 둘러싸인 것의 번호 배열.

    holes 는 _hole_labels 가 돌려준 값입니다. 둘러싸인 구멍은 그 조각들의 경계 상자 안에 있으므로,
    경계 상자에 한 줄을 덧댄 부분만 봅니다(덧댄 줄에 닿는 배경은 바깥으로 이어진 것입니다).
    """
    _, ids, sample_y, sample_x = holes
    if ids.size == 0:
        return ids
    idx = np.asarray(members, dtype=np.int64)
    y0, y1 = int(line_y[idx].min()), int(line_y[idx].max()) + 1
    x0, x1 = int(line_x[idx].min()), int(line_x[idx].max()) + 1
    for label in labels:
        box = boxes[label - 1]
        y0, y1 = min(y0, box[0].start), max(y1, box[0].stop)
        x0, x1 = min(x0, box[1].start), max(x1, box[1].stop)
    y0, x0 = max(y0 - 1, 0), max(x0 - 1, 0)
    y1, x1 = min(y1 + 1, pieces.shape[0]), min(x1 + 1, pieces.shape[1])
    solid = np.isin(pieces[y0:y1, x0:x1], labels)
    solid[line_y[idx] - y0, line_x[idx] - x0] = True
    comp, is_hole = _enclosed_background(solid)
    inside = (sample_y >= y0) & (sample_y < y1) & (sample_x >= x0) & (sample_x < x1)
    enclosed = np.zeros(ids.size, dtype=bool)
    # 구멍 하나는 한 묶음 안에 있으므로, 구멍의 픽셀 하나가 든 묶음이 닫혀 있는지만 보면 됩니다.
    enclosed[inside] = is_hole[comp[sample_y[inside] - y0, sample_x[inside] - x0]]
    return ids[enclosed]


def _hull_edges(pieces, boxes, labels, members, line_y, line_x):
    """labels 의 조각들과 선 픽셀 members 를 합친 모양의 볼록껍질의 변(픽셀 중심 좌표).

    돌려주는 값은 (시작점, 끝점, 테두리 위의 변인지) 세 배열입니다. 시작점·끝점은 (변의 수, 2) 의
    x·y 좌표(float64)이고, 셋째는 변이 창의 맨 바깥 줄(영상 테두리) 위에 놓였으면 True 인 bool 배열입니다.
    꼭짓점이 셋보다 적으면(선 모양) None 입니다.
    """
    idx = np.asarray(members, dtype=np.int64)
    y0, y1 = int(line_y[idx].min()), int(line_y[idx].max()) + 1
    x0, x1 = int(line_x[idx].min()), int(line_x[idx].max()) + 1
    for label in labels:
        box = boxes[label - 1]
        y0, y1 = min(y0, box[0].start), max(y1, box[0].stop)
        x0, x1 = min(x0, box[1].start), max(x1, box[1].stop)
    part = pieces[y0:y1, x0:x1]
    union = np.isin(part, labels)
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
    hull = cv2.convexHull(points).reshape(-1, 2).astype(np.float64)
    if len(hull) < 3:
        return None
    start, stop = hull, np.roll(hull, -1, axis=0)
    height, width = pieces.shape
    on_border = np.zeros(len(hull), dtype=bool)
    for axis, value in ((0, 0), (0, width - 1), (1, 0), (1, height - 1)):
        on_border |= (start[:, axis] == value) & (stop[:, axis] == value)
    return start, stop, on_border


def _depth_inside(edges, points, shape=None):
    """볼록껍질 안의 점들(x·y)에서 볼록껍질의 변까지의 가장 짧은 거리(점마다). 볼록껍질 안쪽 깊이입니다.

    edges 는 (시작점, 끝점) 또는 _hull_edges 가 돌려준 (시작점, 끝점, 테두리 위의 변인지)입니다.
    셋째가 있으면, 영상 테두리 위에 있지 않은 점에서는 테두리 위의 변까지의 거리를 넣지 않습니다
    (shape = 창의 (높이, 너비)). 테두리 밖의 모양은 알 수 없는데, 테두리가 파인 곳 바로 아래를 지나면
    그 변 때문에 깊이가 얕게 나오기 때문입니다. 점 자체가 테두리 위에 있으면 파인 곳이 통째로 영상
    밖에 있어 보이는 것이 없으므로, 수정 전처럼 모든 변까지의 거리로 잽니다.
    남는 변이 없으면 무한대, edges 가 None(선 모양)이면 0 입니다.
    """
    if edges is None:
        return np.zeros(len(points))
    start, stop = edges[0], edges[1]
    seg = stop - start                                   # (변, 2)
    rel = points[:, None, :] - start[None, :, :]         # (점, 변, 2)
    length2 = (seg ** 2).sum(axis=1)
    t = np.clip((rel * seg[None]).sum(axis=2) / np.where(length2 > 0, length2, 1.0), 0.0, 1.0)
    nearest = rel - t[:, :, None] * seg[None]
    dist = np.sqrt((nearest ** 2).sum(axis=2))
    if len(edges) == 3 and edges[2].any():
        height, width = shape
        x, y = points[:, 0], points[:, 1]
        inner = ~((x == 0) | (x == width - 1) | (y == 0) | (y == height - 1))
        dist[np.ix_(inner, edges[2])] = np.inf
    return dist.min(axis=1)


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
