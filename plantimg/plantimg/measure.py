"""형태 계측(docs/SPEC.md 4장). 기준은 ImageJ 1.x 의 Analyze Particles 입니다.

공개 함수
- label_objects(mask)                    : 물체(8-연결)에 ImageJ 와 같은 순서로 번호를 붙인 라벨 영상
- measure_labels(labels, mm_per_px=None) : 이미 번호가 붙은 라벨 영상을 잽니다
- measure_objects(mask, mm_per_px=None)  : 위 둘을 이어 붙인 것(plantimg.api 가 내보내는 함수)
- outline_polygons(labels)               : 물체마다 바깥 윤곽 다각형(화면에 윤곽을 그릴 때. 2026-12-09 더함)

ImageJ 설정으로 말하면 'Analyze Particles, 8-연결, Include holes 꺼짐' 입니다.
- 면적(Area)은 물체 픽셀 수입니다. 물체 안의 구멍과, 구멍 안에 든 다른 물체는 들어가지 않습니다.
- 둘레(Perim.), Feret, MinFeret, Solidity 의 볼록껍질, RectL, RectW 는 바깥 윤곽으로 구합니다.
- 타원(Major, Minor, Angle)과 무게중심(X, Y)은 물체 픽셀(구멍 제외)로 구합니다.

값을 내는 계산은 plantimg/_measure_imagej.py 에 ImageJ 소스를 따라 옮겨 두었습니다.
OpenCV 의 contourArea·fitEllipse·minAreaRect, scikit-image 의 axis_major_length·perimeter 는
ImageJ 와 값이 달라서 쓰지 않습니다(SPEC 4.2). OpenCV 는 번호 붙이기에만 씁니다.
"""

import math
import numbers

import cv2
import numpy as np
from scipy import ndimage

from ._measure_imagej import measure_one, trace_outline

__all__ = ["label_objects", "measure_labels", "measure_objects", "outline_polygons"]

# 단위 환산: 길이 × mm_per_px, 면적 × mm_per_px². 나머지(비율, 각도)는 그대로 둡니다.
_LENGTH_KEYS = (
    "Perim.", "Major", "Minor", "Feret", "MinFeret", "RectL", "RectW",
    "X", "Y", "BX", "BY", "Width", "Height",
)
_AREA_KEYS = ("Area",)
# FeretX, FeretY 는 환산하지 않습니다. ImageJ 1.54p 의 Roi.getFeretValues 가 이 둘을
# 보정하지 않은 픽셀 좌표로 내기 때문입니다(최대 지름의 시작점을 영상 위에 그릴 때 씁니다).

_ROW_CHUNK = 1 << 22    # 큰 라벨 영상의 번호를 바꿀 때 한 번에 다루는 픽셀 수
_MAX_DIRECT_LABEL = 1_000_000   # 이보다 큰 번호가 있으면 번호를 줄여서 잽니다


def measure_objects(mask, mm_per_px=None):
    """이진 마스크의 물체(8-연결 성분)마다 형태 계측값을 잽니다.

    매개변수
        mask      : 2차원 배열. 0 이 아닌 곳이 물체입니다(bool, uint8 모두 됩니다).
        mm_per_px : 한 픽셀의 길이(mm). None 이면 픽셀 단위로 돌려줍니다.

    돌려주는 값
        물체마다 dict 하나인 목록. 순서는 ImageJ 와 같습니다(영상을 위에서 아래로,
        왼쪽에서 오른쪽으로 훑을 때 물체를 처음 만나는 순서). 물체가 없으면 빈 목록입니다.

        키: 'Label'(1 부터, 정수), 'Area', 'X', 'Y', 'Perim.', 'BX', 'BY', 'Width', 'Height',
            'Major', 'Minor', 'Angle', 'Circ.', 'Feret', 'FeretX', 'FeretY', 'FeretAngle',
            'MinFeret', 'AR', 'Round', 'Solidity', 'RectL', 'RectW'
        'Label' 말고는 모두 float 입니다. mm_per_px 를 주면 길이와 좌표는 mm, 면적은 mm² 가
        되고, 비율(Circ., AR, Round, Solidity)과 각도는 그대로입니다. 다만 FeretX, FeretY 는
        ImageJ 처럼 항상 픽셀 좌표입니다.
    """
    scale = _check_mm_per_px(mm_per_px)
    binary = _as_binary(mask)
    labels, boxes = _label_with_boxes(binary)
    rows = _measure_boxes(labels, boxes, check_connected=False)
    return _apply_scale(rows, scale)


def label_objects(mask):
    """물체(8-연결 성분)에 ImageJ Analyze Particles 와 같은 순서로 번호를 붙입니다.

    돌려주는 값은 mask 와 크기가 같은 int32 배열입니다. 0 은 배경, 1 부터가 물체이고,
    번호는 영상을 위에서 아래로, 왼쪽에서 오른쪽으로 훑을 때 물체를 처음 만나는
    순서입니다. measure_objects(mask) 의 i 번째 결과('Label' = i+1)와 같은 물체입니다.
    """
    binary = _as_binary(mask)
    labels, _ = _label_with_boxes(binary)
    return labels


def measure_labels(labels, mm_per_px=None):
    """이미 번호가 붙은 라벨 영상을 잽니다(붙은 물체를 나눈 결과 등).

    매개변수
        labels    : 2차원 정수 배열. 0 은 배경, 양의 정수가 물체 번호입니다.
                    번호 하나는 8-연결 한 덩어리여야 합니다.
        mm_per_px : measure_objects 와 같습니다.

    돌려주는 값
        번호가 작은 것부터 물체마다 dict 하나인 목록. 'Label' 은 그 물체의 번호입니다.
        서로 맞닿은 물체도 번호가 다르면 따로 잽니다(각각 혼자 있는 것처럼).

    예외
        ValueError : 2차원이 아니거나, 정수 배열이 아니거나, 음수 번호가 있거나,
                     한 번호가 두 덩어리 이상으로 떨어져 있을 때.
    """
    scale = _check_mm_per_px(mm_per_px)
    arr = np.asarray(labels)
    if arr.ndim != 2:
        raise ValueError(
            "라벨 영상은 2차원 배열이어야 합니다. 받은 배열의 모양: %s" % (arr.shape,)
        )
    if arr.dtype == np.bool_:
        arr = arr.view(np.uint8)
    elif not np.issubdtype(arr.dtype, np.integer):
        raise ValueError(
            "라벨 영상은 정수 배열이어야 합니다. 받은 자료형: %s" % arr.dtype
        )
    if arr.size == 0:
        return []
    if np.issubdtype(arr.dtype, np.signedinteger) and int(arr.min()) < 0:
        raise ValueError(
            "라벨 영상에 음수 번호가 있습니다. 배경은 0, 물체는 양의 정수로 주십시오."
        )
    names = None
    if int(arr.max()) > _MAX_DIRECT_LABEL:
        # 번호가 아주 크면(예: 5000000) 번호마다 칸을 만드는 find_objects 가 메모리를 많이
        # 쓰므로, 있는 번호만 1, 2, 3, ... 으로 줄여서 재고 결과의 'Label' 은 원래 번호로 적습니다.
        values, inverse = np.unique(arr, return_inverse=True)
        arr = inverse.reshape(arr.shape).astype(np.int32)
        if values[0] != 0:
            arr += 1                                 # 배경(0)이 없는 영상
            names = [None] + [int(v) for v in values]
        else:
            names = [int(v) for v in values]         # names[줄인 번호] = 원래 번호
    boxes = []
    for index, found in enumerate(ndimage.find_objects(arr)):
        if found is None:
            continue
        sy, sx = found
        boxes.append((index + 1, sx.start, sy.start, sx.stop - sx.start, sy.stop - sy.start))
    rows = _measure_boxes(arr, boxes, check_connected=True, names=names)
    return _apply_scale(rows, scale)


def outline_polygons(labels):
    """라벨 영상의 물체마다 바깥 윤곽 다각형을 돌려줍니다(화면의 윤곽 그리기·누른 자리 판정용).

    윤곽은 둘레·Feret 를 잴 때와 같은 ImageJ Wand 추적(_measure_imagej.trace_outline)입니다. 새로 짜지 않았습니다.
    물체마다 경계 상자로 잘라 추적하고 좌표를 원본 영상 좌표로 되돌립니다.

    매개변수
        labels : 2차원 정수 배열(bool 도 됨). 0 은 배경, 양의 정수가 물체 번호입니다. 번호 하나는 8-연결 한
                 덩어리여야 합니다(measure_labels 와 같은 약속). 바꾸지 않습니다.

    돌려주는 값: dict {라벨 번호(int): (xs, ys)}. 번호가 작은 것부터 들어 있고 라벨 0 은 넣지 않습니다.
        xs, ys : int32 1차원 배열(길이가 같음). 원본 영상 좌표의 꼭짓점이고, 꼭짓점은 픽셀 모서리의 정수 좌표입니다.
                 픽셀 (열 c, 행 r) 은 [c, c+1) × [r, r+1) 입니다(ImageJ 와 같은 약속).
                 바깥 윤곽만 있고 구멍 둘레는 없습니다. 닫힌 다각형이며 마지막 꼭짓점 다음은 첫 꼭짓점입니다
                 (첫 꼭짓점을 끝에 다시 넣지 않음). 꼭짓점은 방향이 바뀌는 곳에만 있습니다.
        예: 1픽셀 물체 (c, r) 는 한 변 1 인 정사각형의 네 꼭짓점입니다. 구멍 없는 물체의 다각형 넓이는 픽셀 수와
        같습니다.

    예외
        ValueError : 2차원이 아니거나, 정수 배열이 아니거나, 음수 번호가 있거나, 한 번호가 두 덩어리 이상으로
                     떨어져 있을 때(measure_labels 와 같은 문구).
    """
    arr = np.asarray(labels)
    if arr.ndim != 2:
        raise ValueError(
            "라벨 영상은 2차원 배열이어야 합니다. 받은 배열의 모양: %s" % (arr.shape,)
        )
    if arr.dtype == np.bool_:
        arr = arr.view(np.uint8)
    elif not np.issubdtype(arr.dtype, np.integer):
        raise ValueError(
            "라벨 영상은 정수 배열이어야 합니다. 받은 자료형: %s" % arr.dtype
        )
    out = {}
    if arr.size == 0:
        return out
    if np.issubdtype(arr.dtype, np.signedinteger) and int(arr.min()) < 0:
        raise ValueError(
            "라벨 영상에 음수 번호가 있습니다. 배경은 0, 물체는 양의 정수로 주십시오."
        )
    names = None
    if int(arr.max()) > _MAX_DIRECT_LABEL:
        # measure_labels 와 같이, 아주 큰 번호는 있는 번호만 1, 2, 3, ... 으로 줄여서 찾고 원래 번호로 적습니다.
        values, inverse = np.unique(arr, return_inverse=True)
        arr = inverse.reshape(arr.shape).astype(np.int32)
        if values[0] != 0:
            arr += 1
            names = [None] + [int(v) for v in values]
        else:
            names = [int(v) for v in values]
    for index, found in enumerate(ndimage.find_objects(arr)):
        if found is None:
            continue
        sy, sx = found
        label = index + 1
        obj = arr[sy, sx] == label
        name = names[label] if names is not None else label
        pieces, _ = cv2.connectedComponents(
            np.ascontiguousarray(obj).view(np.uint8), connectivity=8, ltype=cv2.CV_32S
        )
        if pieces - 1 != 1:
            raise ValueError(
                "라벨 %d 번이 %d 덩어리로 떨어져 있습니다. 번호 하나는 8-연결 한 덩어리여야 "
                "합니다. 떨어진 덩어리에는 다른 번호를 붙여 주십시오." % (name, pieces - 1)
            )
        xs, ys = trace_outline(obj)
        out[int(name)] = ((xs + sx.start).astype(np.int32), (ys + sy.start).astype(np.int32))
    return out


# ---------------------------------------------------------------------------
# 내부 함수
# ---------------------------------------------------------------------------

def _check_mm_per_px(mm_per_px):
    """mm_per_px 를 확인해 곱할 값(float)이나 None 을 돌려줍니다."""
    if mm_per_px is None:
        return None
    if isinstance(mm_per_px, bool) or not isinstance(mm_per_px, numbers.Real):
        raise ValueError(
            "mm_per_px 는 0 보다 큰 수이거나 None 이어야 합니다. 받은 값: %r" % (mm_per_px,)
        )
    value = float(mm_per_px)
    if math.isnan(value) or math.isinf(value) or value <= 0.0:
        raise ValueError(
            "mm_per_px 는 0 보다 큰 유한한 수여야 합니다. 받은 값: %r" % (mm_per_px,)
        )
    return value


def _as_binary(mask):
    """마스크를 '0 이 아닌 곳 = 1' 인 연속 메모리 uint8 배열로 바꿉니다."""
    arr = np.asarray(mask)
    if arr.ndim != 2:
        raise ValueError(
            "마스크는 2차원 배열이어야 합니다. 받은 배열의 모양: %s" % (arr.shape,)
        )
    if arr.dtype != np.bool_:
        arr = arr != 0
    return np.ascontiguousarray(arr).view(np.uint8)


def _label_with_boxes(binary):
    """8-연결 성분에 ImageJ 순서로 번호를 붙이고 경계 상자도 함께 돌려줍니다.

    돌려주는 값: (int32 라벨 영상, [(번호, 왼쪽, 위, 폭, 높이), ...] 번호 순서)
    """
    if binary.size == 0:
        return np.zeros(binary.shape, dtype=np.int32), []
    count, labels, stats, _ = cv2.connectedComponentsWithStats(
        binary, connectivity=8, ltype=cv2.CV_32S
    )
    n = count - 1
    if n == 0:
        return labels, []
    left = stats[1:, cv2.CC_STAT_LEFT].astype(np.int64)
    top = stats[1:, cv2.CC_STAT_TOP].astype(np.int64)
    width = stats[1:, cv2.CC_STAT_WIDTH].astype(np.int64)
    height = stats[1:, cv2.CC_STAT_HEIGHT].astype(np.int64)

    # ImageJ 는 줄을 위에서부터, 줄 안에서는 왼쪽부터 훑다가 처음 만난 픽셀에서 물체를
    # 잽니다. 그러므로 순서는 (맨 윗줄의 y, 그 줄에서 가장 왼쪽 픽셀의 x) 순입니다.
    first_x = np.empty(n, dtype=np.int64)
    for k in range(n):
        row = labels[top[k], left[k]:left[k] + width[k]]
        first_x[k] = left[k] + int(np.argmax(row == k + 1))
    order = np.lexsort((first_x, top))          # order[새 번호 - 1] = 옛 번호 - 1
    if not np.array_equal(order, np.arange(n)):
        lut = np.zeros(n + 1, dtype=np.int32)
        lut[order + 1] = np.arange(1, n + 1, dtype=np.int32)
        step = max(1, _ROW_CHUNK // max(1, labels.shape[1]))
        for a in range(0, labels.shape[0], step):
            labels[a:a + step] = lut[labels[a:a + step]]
    boxes = [
        (new + 1, int(left[old]), int(top[old]), int(width[old]), int(height[old]))
        for new, old in enumerate(order)
    ]
    return labels, boxes


def _measure_boxes(labels, boxes, check_connected, names=None):
    """경계 상자마다 물체를 잘라 내어 잽니다(픽셀 단위).

    names 가 있으면 결과와 오류 문구의 번호를 names[번호] 로 바꿔 적습니다.
    """
    rows = []
    for label, bx, by, w, h in boxes:
        obj = labels[by:by + h, bx:bx + w] == label
        if names is not None:
            label = names[label]
        if check_connected:
            pieces, _ = cv2.connectedComponents(
                np.ascontiguousarray(obj).view(np.uint8), connectivity=8, ltype=cv2.CV_32S
            )
            if pieces - 1 != 1:
                raise ValueError(
                    "라벨 %d 번이 %d 덩어리로 떨어져 있습니다. 번호 하나는 8-연결 한 덩어리여야 "
                    "합니다. 떨어진 덩어리에는 다른 번호를 붙여 주십시오." % (label, pieces - 1)
                )
        row = {"Label": int(label)}
        row.update(measure_one(obj, bx, by))
        rows.append(row)
    return rows


def _apply_scale(rows, scale):
    """픽셀 단위 결과를 mm 단위로 바꿉니다. scale 이 None 이면 그대로 둡니다."""
    if scale is None:
        return rows
    for row in rows:
        for key in _LENGTH_KEYS:
            row[key] = row[key] * scale
        for key in _AREA_KEYS:
            row[key] = row[key] * scale * scale
    return rows
