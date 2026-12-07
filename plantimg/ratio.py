"""색 범주별 면적 비율과 물체 평균 색(docs/SPEC.md 6장의 기초 계산).

값은 잰 그대로 냅니다. 보정·평활을 하지 않습니다.
물체 번호는 물체 라벨 영상의 값(0 = 배경, 1 이상 = 물체)입니다.
"""

import numpy as np

from .color import lab_planes

__all__ = ["category_ratios", "mean_color"]

# 한 번에 세는 픽셀 수입니다. 큰 영상에서 임시 배열이 커지지 않게 줄 묶음으로 나눕니다.
_CHUNK_PIXELS = 1 << 20


def _check_object_labels(object_labels):
    """물체 라벨 영상(2차원, 음수 없는 정수)을 확인하고 가장 큰 번호를 함께 돌려줍니다."""
    arr = np.asarray(object_labels)
    if arr.ndim != 2:
        raise ValueError(
            "물체 라벨 영상은 2차원 배열이어야 합니다. 받은 모양: %s" % (arr.shape,)
        )
    if arr.dtype == np.bool_:
        arr = arr.view(np.uint8)        # 마스크를 주면 물체 1번 하나로 봅니다
    if arr.dtype.kind not in "iu":
        raise TypeError(
            "물체 라벨 영상은 정수 배열이어야 합니다. 받은 자료형: %s" % (arr.dtype,)
        )
    if arr.size == 0:
        return arr, 0
    low, high = int(arr.min()), int(arr.max())
    if low < 0:
        raise ValueError("물체 라벨 영상에 음수(%d)가 있습니다. 0 이 배경, 1 이상이 물체입니다." % (low,))
    return arr, high


def _row_step(width):
    return max(1, _CHUNK_PIXELS // max(1, width))


def category_ratios(category_labels, names, object_labels, exclude=("배경",)):
    """물체마다 색 범주별 픽셀 수와 면적 비율(%)을 구합니다(SPEC 6장).

    category_labels: (H, W) 정수 배열. 값은 names 의 색인(classify_by_samples 의 labels).
    names: 범주 이름 목록(classify_by_samples 의 names).
    object_labels: (H, W) 정수 배열. 0 = 배경, 1 이상 = 물체 번호
        (measure.label_objects 나 split_touching 의 결과). bool 마스크를 주면 물체 1번 하나로 봅니다.
    exclude: 결과에서 뺄 범주 이름들(기본은 '배경'). names 에 없는 이름은 그냥 넘어갑니다.

    비율의 분모는 물체 면적입니다. 물체 면적은 그 물체 번호가 붙은 픽셀 전부의 수이며,
    exclude 로 뺀 범주(배경으로 분류된 픽셀)도 분모에는 들어갑니다. 그래서 물체 안에
    배경으로 분류된 픽셀이 있으면 비율의 합이 100 보다 작습니다. 그 픽셀 수는
    'excluded_px' 로 따로 알려 줍니다. 특정 범주를 분모에서 빼는 비율(예: 배를 뺀 배유 대비)은
    'counts' 로 부르는 쪽에서 계산하고 열 이름에 밝혀야 합니다.

    돌려주는 값: {물체 번호: {'area_px': 물체 픽셀 수,
                             'counts': {범주 이름: 픽셀 수},
                             'ratios_pct': {범주 이름: 픽셀 수 / area_px * 100},
                             'excluded_px': exclude 범주로 분류된 픽셀 수}}
    물체 번호는 작은 것부터이고, 픽셀이 하나도 없는 번호는 넣지 않습니다.
    범주 이름의 순서는 names 의 순서입니다.
    """
    cat = np.asarray(category_labels)
    if cat.ndim != 2:
        raise ValueError(
            "범주 라벨 영상은 2차원 배열이어야 합니다. 받은 모양: %s" % (cat.shape,)
        )
    if cat.dtype.kind not in "iu":
        raise TypeError(
            "범주 라벨 영상은 정수 배열이어야 합니다. 받은 자료형: %s" % (cat.dtype,)
        )
    obj, max_label = _check_object_labels(object_labels)
    if cat.shape != obj.shape:
        raise ValueError(
            "범주 라벨 영상 %s 과 물체 라벨 영상 %s 의 크기가 다릅니다." % (cat.shape, obj.shape)
        )
    names = list(names)
    n_cat = len(names)
    if n_cat == 0:
        raise ValueError("범주 이름 목록이 비어 있습니다.")
    if isinstance(exclude, str):
        exclude = (exclude,)
    excluded = set(exclude)
    if cat.size:
        low, high = int(cat.min()), int(cat.max())
        if low < 0 or high >= n_cat:
            raise ValueError(
                "범주 라벨의 값(%d~%d)이 범주 수(%d)를 벗어납니다." % (low, high, n_cat)
            )

    # (물체 번호, 범주) 쌍을 번호 하나로 합쳐 한 번에 셉니다.
    table = np.zeros((max_label + 1) * n_cat, dtype=np.int64)
    height, width = obj.shape
    step = _row_step(width)
    for a in range(0, height, step):
        o = obj[a:a + step]
        inside = o > 0
        if not inside.any():
            continue
        key = o[inside].astype(np.int64)
        key *= n_cat
        key += cat[a:a + step][inside]
        table += np.bincount(key, minlength=table.size)
    table = table.reshape(max_label + 1, n_cat)
    area = table.sum(axis=1)

    kept = [(j, name) for j, name in enumerate(names) if name not in excluded]
    dropped = [j for j, name in enumerate(names) if name in excluded]
    result = {}
    for label in np.flatnonzero(area):
        label = int(label)
        total = int(area[label])
        counts = {name: int(table[label, j]) for j, name in kept}
        result[label] = {
            "area_px": total,
            "counts": counts,
            "ratios_pct": {name: count / total * 100.0 for name, count in counts.items()},
            "excluded_px": int(sum(table[label, j] for j in dropped)),
        }
    return result


def mean_color(rgb, object_labels):
    """물체마다 평균 색(R, G, B, L*, a*, b*)을 구합니다(SPEC 6장).

    rgb: (H, W, 3) uint8 영상.
    object_labels: (H, W) 정수 배열. 0 = 배경, 1 이상 = 물체 번호. bool 마스크면 물체 1번 하나입니다.

    R, G, B 는 물체 픽셀 값(0~255)의 산술 평균입니다.
    L*, a*, b* 는 '픽셀마다 Lab 으로 바꾼 뒤의 평균'입니다. 평균 RGB 를 Lab 으로 바꾼 값이
    아닙니다. Lab 변환이 직선이 아니어서 두 값은 다르고, 색이 고르지 않은 물체일수록 더
    다릅니다(검정과 흰색이 반반이면 픽셀별 평균은 L* = 50, 평균 RGB 의 Lab 은 L* = 53.4).
    픽셀별 평균으로 정한 까닭: ImageJ 에서 영상을 Lab 스택으로 바꾼 뒤 물체 안의 평균을
    재는 것과 같은 정의이고, 범주 분류(픽셀별 Lab 거리)와도 같은 값 위에서 계산됩니다.
    Lab 변환의 식과 백색점(D65)은 plantimg/color.py 의 rgb_to_lab 에 있습니다.

    값은 잰 그대로입니다. 장비·조명 보정을 하지 않으므로 같은 장비·같은 설정으로 찍은
    사진끼리만 견줄 수 있습니다.

    돌려주는 값: {물체 번호: {'area_px': 픽셀 수, 'R': .., 'G': .., 'B': .., 'L': .., 'a': .., 'b': ..}}
    값은 모두 파이썬 float(area_px 만 int)이고, 물체 번호는 작은 것부터입니다.
    """
    arr = np.asarray(rgb)
    if arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError(
            "영상은 (높이, 너비, 3) 모양의 RGB 배열이어야 합니다. 받은 모양: %s" % (arr.shape,)
        )
    if arr.dtype != np.uint8:
        raise TypeError("영상은 uint8(0~255) 배열이어야 합니다. 받은 자료형: %s" % (arr.dtype,))
    obj, max_label = _check_object_labels(object_labels)
    if arr.shape[:2] != obj.shape:
        raise ValueError(
            "영상 %s 과 물체 라벨 영상 %s 의 크기가 다릅니다." % (arr.shape[:2], obj.shape)
        )
    size = max_label + 1
    area = np.zeros(size, dtype=np.int64)
    sums = np.zeros((6, size), dtype=np.float64)
    height, width = obj.shape
    step = _row_step(width)
    for a in range(0, height, step):
        o = obj[a:a + step]
        inside = o > 0
        if not inside.any():
            continue
        ids = o[inside].astype(np.intp)
        pixels = arr[a:a + step][inside]             # (n, 3) uint8
        area += np.bincount(ids, minlength=size)
        for c in range(3):
            sums[c] += np.bincount(ids, weights=pixels[:, c], minlength=size)
        for c, plane in enumerate(lab_planes(pixels)):
            sums[3 + c] += np.bincount(ids, weights=plane, minlength=size)

    result = {}
    keys = ("R", "G", "B", "L", "a", "b")
    for label in np.flatnonzero(area):
        label = int(label)
        n = int(area[label])
        row = {"area_px": n}
        for c, key in enumerate(keys):
            row[key] = float(sums[c, label] / n)
        result[label] = row
    return result
