"""물체 분리: 표본색 분류, 자동 임계값, 후처리(docs/SPEC.md 5.1, 5.2, 5.3).

기본 방식은 classify_by_samples(배경을 포함한 표본색 분류)입니다. segment_auto 는
간편 방식이며, 옅은 조직과 진한 조직이 함께 있는 영상에서는 옅은 조직을 놓칩니다
(SPEC 5.2 의 함정). 그런 영상에는 classify_by_samples 를 써야 합니다.

좌표 약속: 영상은 (높이 H, 너비 W, 3) uint8 RGB 이고, x 는 열(왼쪽이 0), y 는 줄(위가 0)입니다.
"""

import math
import os
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

from .color import lab_planes, rgb_values_to_lab

__all__ = [
    "classify_by_samples",
    "sample_color",
    "mask_from_labels",
    "estimate_background_color",
    "color_difference",
    "histogram_256",
    "threshold_otsu",
    "threshold_triangle",
    "segment_auto",
    "segment_auto_detail",
    "auto_threshold_values",
    "remove_small",
    "fill_holes",
    "exclude_edge_objects",
    "postprocess",
    "POSTPROCESS_DEFAULTS",
    "SPLIT_TOUCHING_DEFAULTS",
    "suggest_samples",
    "suggestion_record",
    "suggest_template_check",
    "suggest_template_reference",
    "SUGGEST_RULE",
    "SUGGEST_MAX_BACKGROUNDS",
    "SUGGEST_INNER_PX",
    "SUGGEST_MIN_CANDIDATES",
    "SUGGEST_MODE_SHIFT",
    "SUGGEST_SIMILAR_FRACTION",
    "SUGGEST_BACKGROUND",
    "SUGGEST_GRAIN",
    "SUGGEST_ROLE_START",
    "SUGGEST_ROLE_ADDED",
    "SUGGEST_ROLE_GRAIN",
    "SUGGEST_ROLE_GRAIN_N",
    "SUGGEST_MAX_GRAIN_COLORS",
    "SUGGEST_FAIL_TEXT",
    "SUGGEST_DEFINITION",
    "SUGGEST_TEMPLATE_DEFINITION",
    "SAMPLE_ORIGIN_SUGGESTED",
    "SAMPLE_ORIGIN_USER",
]

# 한 묶음으로 처리하는 픽셀 수입니다. 묶음마다 float32 임시 배열을 예닐곱 장 쓰므로
# 묶음 하나가 쓰는 메모리는 약 10 MB 입니다(9900 x 14000 영상이면 한 묶음이 26줄).
_CHUNK_PIXELS = 1 << 18

# 동시에 돌리는 작업 수의 상한입니다. numpy 는 계산하는 동안 다른 스레드를 막지 않습니다.
_MAX_WORKERS = 4


# ---------------------------------------------------------------------------
# 공통 도우미
# ---------------------------------------------------------------------------

def _check_rgb_image(rgb):
    """(H, W, 3) uint8 영상인지 확인합니다."""
    arr = np.asarray(rgb)
    if arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError(
            "영상은 (높이, 너비, 3) 모양의 RGB 배열이어야 합니다. 받은 모양: %s"
            % (arr.shape,)
        )
    if arr.dtype != np.uint8:
        raise TypeError(
            "영상은 uint8(0~255) 배열이어야 합니다. 받은 자료형: %s" % (arr.dtype,)
        )
    return arr


def _check_mask(mask):
    """2차원 마스크를 bool 배열로 바꿉니다(0 이 아닌 곳이 물체)."""
    arr = np.asarray(mask)
    if arr.ndim != 2:
        raise ValueError(
            "마스크는 2차원 배열이어야 합니다. 받은 모양: %s" % (arr.shape,)
        )
    if arr.dtype != np.bool_:
        arr = arr != 0
    return arr


def _check_color(color, what):
    """(R, G, B) 한 색을 확인해 길이 3 의 float64 배열로 돌려줍니다."""
    try:
        v = np.asarray(color, dtype=np.float64)
    except (TypeError, ValueError):
        raise ValueError("%s 은(는) (R, G, B) 숫자 세 개여야 합니다. 받은 값: %r" % (what, color))
    if v.shape != (3,):
        raise ValueError("%s 은(는) (R, G, B) 숫자 세 개여야 합니다. 받은 값: %r" % (what, color))
    if not np.all(np.isfinite(v)) or v.min() < 0 or v.max() > 255:
        raise ValueError("%s 의 색 값은 0~255 여야 합니다. 받은 값: %r" % (what, color))
    return v


def _colors_to_lab32(colors):
    """(K, 3) 실수 RGB 를 float32 Lab (K, 3) 으로 바꿉니다.

    정수인 색은 영상 픽셀과 똑같은 계산 길(lab_planes)로 바꿉니다. 그래야 표본색과 값이
    같은 픽셀의 거리가 정확히 0 이 됩니다. 정수가 아닌 색만 식을 바로 계산합니다.
    """
    colors = np.asarray(colors, dtype=np.float64).reshape(-1, 3)
    lab = rgb_values_to_lab(colors).astype(np.float32)
    whole = np.all(colors == np.round(colors), axis=1)
    if whole.any():
        planes = lab_planes(colors[whole].astype(np.uint8))
        lab[whole] = np.stack(planes, axis=1)
    return lab


def _row_spans(height, width, chunk_rows=None):
    """줄 묶음의 (시작 줄, 끝 줄) 목록을 만듭니다."""
    if chunk_rows is None:
        step = max(1, _CHUNK_PIXELS // max(1, width))
    else:
        step = int(chunk_rows)
        if step < 1:
            raise ValueError("chunk_rows 는 1 이상이어야 합니다. 받은 값: %r" % (chunk_rows,))
    return [(a, min(a + step, height)) for a in range(0, height, step)]


def _run_spans(func, spans, workers=None):
    """줄 묶음마다 func(시작 줄, 끝 줄) 을 부릅니다. 묶음이 여럿이면 스레드로 나눕니다.

    묶음끼리 서로의 결과를 쓰지 않으므로, 스레드 수와 묶음 크기는 결과에 영향을 주지 않습니다.
    """
    if workers is None:
        workers = min(_MAX_WORKERS, os.cpu_count() or 1)
    workers = max(1, min(int(workers), len(spans)))
    if workers == 1:
        for a, b in spans:
            func(a, b)
        return
    with ThreadPoolExecutor(max_workers=workers) as pool:
        # list() 로 끝까지 돌려야 작업 안에서 난 예외가 여기서 다시 납니다.
        list(pool.map(lambda span: func(span[0], span[1]), spans))


def _lookup(table, index):
    """table[index] 를 줄 묶음으로 나눠 계산합니다(2차원 정수 배열 index 용).

    numpy 는 색인 배열을 픽셀당 8바이트 정수로 바꿔서 쓰므로, 큰 영상을 한 번에 넣으면
    임시 메모리가 영상의 여덟 배가 됩니다. 나눠 넣으면 그 임시 메모리가 묶음 하나만큼만 듭니다.
    """
    out = np.empty(index.shape, dtype=table.dtype)
    for a, b in _row_spans(index.shape[0], index.shape[1]):
        out[a:b] = table[index[a:b]]
    return out


def _lower_median(values):
    """열마다 아래쪽 중앙값을 구합니다(개수가 짝수면 가운데 두 값 중 작은 쪽).

    평균을 내지 않으므로 결과는 항상 실제로 있는 값이고 정수입니다.
    """
    values = np.asarray(values)
    k = (values.shape[0] - 1) // 2
    return np.partition(values, k, axis=0)[k]


# ---------------------------------------------------------------------------
# 5.1 기본 방식: 배경을 포함한 표본색 분류
# ---------------------------------------------------------------------------

def _prepare_samples(samples):
    """samples 를 확인하고 (범주 이름 목록, 표본 Lab (K, 3), 표본의 범주 번호 (K,)) 로 풉니다."""
    if not isinstance(samples, Mapping):
        raise TypeError(
            "samples 는 {'범주 이름': (R, G, B)} 꼴의 dict 여야 합니다. 받은 자료형: %s"
            % (type(samples).__name__,)
        )
    if len(samples) == 0:
        raise ValueError("samples 가 비어 있습니다. 배경을 포함해 범주를 하나 이상 넣어 주십시오.")
    names = list(samples.keys())
    colors = []
    owner = []
    for index, name in enumerate(names):
        value = samples[name]
        try:
            v = np.asarray(value, dtype=np.float64)
        except (TypeError, ValueError):
            raise ValueError(
                "범주 '%s' 의 표본색을 읽을 수 없습니다. (R, G, B) 또는 그 목록이어야 합니다. 받은 값: %r"
                % (name, value)
            )
        if v.size == 0:
            raise ValueError("범주 '%s' 에 표본색이 없습니다. 하나 이상 찍어 주십시오." % (name,))
        if v.ndim == 1 and v.shape == (3,):
            v = v.reshape(1, 3)
        elif not (v.ndim == 2 and v.shape[1] == 3):
            raise ValueError(
                "범주 '%s' 의 표본색은 (R, G, B) 또는 [(R, G, B), ...] 여야 합니다. 받은 값: %r"
                % (name, value)
            )
        if not np.all(np.isfinite(v)) or v.min() < 0 or v.max() > 255:
            raise ValueError(
                "범주 '%s' 의 표본색 값은 0~255 여야 합니다. 받은 값: %r" % (name, value)
            )
        colors.append(v)
        owner.extend([index] * v.shape[0])
    lab = _colors_to_lab32(np.concatenate(colors, axis=0))
    return names, lab, np.asarray(owner, dtype=np.int64)


def classify_by_samples(rgb, samples, chunk_rows=None, workers=None):
    """픽셀마다 CIELAB 에서 가장 가까운 표본색의 범주로 분류합니다(SPEC 5.1, 8장).

    rgb: (H, W, 3) uint8 영상.
    samples: {'범주 이름': (R, G, B)} 또는 {'범주 이름': [(R, G, B), ...]}.
        배경도 범주 하나로 넣습니다. 그래야 물체와 배경의 경계가 두 색의 중간에서 정해집니다.
        한 범주에 표본이 여러 개면 그중 가장 가까운 표본과의 거리로 판정합니다.
    chunk_rows, workers: 한 묶음의 줄 수와 스레드 수. 정하지 않으면 알아서 고릅니다.
        어떻게 정해도 결과는 같습니다(속도와 메모리만 달라집니다).

    돌려주는 값: (labels, names)
        names: samples 의 키를 넣은 순서 그대로 담은 list.
        labels: (H, W) 정수 배열. 값은 names 의 색인입니다. 범주가 256개 이하이면
            uint8 입니다(9900 x 14000 영상에서 139 MB. int32 였다면 554 MB).
            uint8 은 빼기를 하면 음수가 되지 않고 돌아가므로, 산술에 쓸 때는
            labels.astype(np.int32) 로 바꿔 쓰십시오. 비교(labels == i)와 np.bincount 는 그대로 됩니다
            (다만 np.bincount 와 table[labels] 는 큰 영상에서 픽셀당 8바이트의 임시 메모리를 씁니다).

    거리: CIELAB 의 유클리드 거리(CIE76 색차 ΔE*ab)입니다. 크기 비교만 하면 되므로 제곱한
    값으로 견줍니다. 거리가 똑같으면 먼저 나온 범주(같은 범주 안에서는 먼저 나온 표본)가 이깁니다.
    Lab 값은 float32 로 계산합니다(plantimg/color.py).

    메모리: 영상 전체를 Lab 으로 바꾸지 않고 줄 묶음(약 26만 픽셀)마다 바꿔서 분류합니다.
    잰 값(tools/bench_segment.py, 범주 4개, CPU 4개): 4960 x 7016 에서 0.5초,
    9900 x 14000 에서 1.7초(스레드 하나로는 5.2초). 9900 x 14000 일 때 프로세스의 최대
    메모리는 683 MB 였습니다(그중 영상이 416 MB, labels 가 139 MB).

    빈 dict, 표본이 없는 범주, 0~255 밖의 색 값은 ValueError 입니다.
    """
    arr = _check_rgb_image(rgb)
    names, sample_lab, owner = _prepare_samples(samples)
    height, width = arr.shape[:2]
    if len(names) <= 256:
        dtype = np.uint8
    elif len(names) <= 65536:
        dtype = np.uint16
    else:
        dtype = np.int32
    labels = np.empty((height, width), dtype=dtype)
    if labels.size == 0:
        return labels, names

    count = sample_lab.shape[0]
    s_l = [np.float32(sample_lab[k, 0]) for k in range(count)]
    s_a = [np.float32(sample_lab[k, 1]) for k in range(count)]
    s_b = [np.float32(sample_lab[k, 2]) for k in range(count)]
    owner_values = [dtype(owner[k]) for k in range(count)]

    def work(a, b):
        lightness, pa, pb = lab_planes(arr[a:b])
        dist = np.empty_like(lightness)
        part = np.empty_like(lightness)
        best = None
        out = np.full(lightness.shape, owner_values[0], dtype=dtype)
        for k in range(count):
            np.subtract(lightness, s_l[k], out=dist)
            np.multiply(dist, dist, out=dist)
            np.subtract(pa, s_a[k], out=part)
            np.multiply(part, part, out=part)
            dist += part
            np.subtract(pb, s_b[k], out=part)
            np.multiply(part, part, out=part)
            dist += part
            if best is None:
                best = dist.copy()
                continue
            # '<' 이므로 거리가 같으면 먼저 나온 표본이 그대로 남습니다.
            closer = dist < best
            np.putmask(out, closer, owner_values[k])
            np.minimum(best, dist, out=best)
        labels[a:b] = out

    _run_spans(work, _row_spans(height, width, chunk_rows), workers)
    return labels, names


def sample_color(rgb, x, y, diameter=9):
    """스포이트: 찍은 점 주변 원 안의 채널별 중앙값을 표본색으로 돌려줍니다(SPEC 5.1).

    rgb: (H, W, 3) uint8 영상.
    x, y: 찍은 점. x 는 열, y 는 줄입니다. 실수면 내림합니다(픽셀 i 가 [i, i+1) 을 차지한다고 봅니다).
    diameter: 원의 지름(픽셀). 기본값 9.

    원의 정의: 찍은 픽셀의 중심에서 거리가 diameter / 2 이하인 픽셀(중심 기준)입니다.
    지름 9 면 69 픽셀, 지름 1 이면 찍은 픽셀 하나입니다. 영상 밖으로 나간 부분은 뺍니다.

    중앙값: 채널마다 따로 구합니다. 픽셀 수가 짝수면(영상 가장자리에서 원이 잘렸을 때)
    가운데 두 값 중 작은 쪽을 씁니다. 그래서 결과는 언제나 정수입니다.

    돌려주는 값: (R, G, B) 정수 튜플. 찍은 점이 영상 밖이면 ValueError 입니다.
    """
    arr = _check_rgb_image(rgb)
    height, width = arr.shape[:2]
    if not (math.isfinite(x) and math.isfinite(y)):
        raise ValueError("찍은 점의 좌표가 숫자가 아닙니다. 받은 값: x=%r, y=%r" % (x, y))
    if not (math.isfinite(diameter) and diameter >= 1):
        raise ValueError("diameter 는 1 이상이어야 합니다. 받은 값: %r" % (diameter,))
    cx = int(math.floor(x))
    cy = int(math.floor(y))
    if not (0 <= cx < width and 0 <= cy < height):
        raise ValueError(
            "찍은 점 (x=%r, y=%r) 이 영상(너비 %d, 높이 %d) 밖에 있습니다." % (x, y, width, height)
        )
    radius = diameter / 2.0
    reach = int(math.floor(radius))
    y0, y1 = max(0, cy - reach), min(height, cy + reach + 1)
    x0, x1 = max(0, cx - reach), min(width, cx + reach + 1)
    dy = np.arange(y0, y1, dtype=np.float64)[:, None] - cy
    dx = np.arange(x0, x1, dtype=np.float64)[None, :] - cx
    inside = dx * dx + dy * dy <= radius * radius
    pixels = arr[y0:y1, x0:x1][inside]
    median = _lower_median(pixels)
    return (int(median[0]), int(median[1]), int(median[2]))


def mask_from_labels(labels, names, background=("배경",)):
    """분류 결과에서 물체 마스크를 만듭니다. 배경이 아닌 범주가 물체입니다(SPEC 5.1).

    labels, names: classify_by_samples 의 결과.
    background: 배경으로 볼 범주 이름들. 이름 하나를 문자열로 줘도 됩니다.
        names 에 없는 이름이 있으면 ValueError 입니다(이름을 잘못 적어 영상 전체가
        물체가 되는 일을 막으려는 것입니다).

    돌려주는 값: (H, W) bool 배열. True 가 물체입니다.
    """
    arr = np.asarray(labels)
    if arr.ndim != 2:
        raise ValueError("labels 는 2차원 배열이어야 합니다. 받은 모양: %s" % (arr.shape,))
    if arr.dtype.kind not in "iu":
        raise TypeError("labels 는 정수 배열이어야 합니다. 받은 자료형: %s" % (arr.dtype,))
    names = list(names)
    if isinstance(background, str):
        background = (background,)
    is_object = np.ones(len(names), dtype=np.bool_)
    for name in background:
        if name not in names:
            raise ValueError(
                "배경 범주 '%s' 이(가) 범주 목록 %r 에 없습니다." % (name, names)
            )
        is_object[names.index(name)] = False
    if arr.size == 0:
        return np.zeros(arr.shape, dtype=np.bool_)
    low, high = int(arr.min()), int(arr.max())
    if low < 0 or high >= len(names):
        raise ValueError(
            "labels 의 값(%d~%d)이 범주 수(%d)를 벗어납니다." % (low, high, len(names))
        )
    return _lookup(is_object, arr)


# ---------------------------------------------------------------------------
# 5.2 간편 방식: 배경과의 색 차이에 자동 임계값
# ---------------------------------------------------------------------------

def estimate_background_color(rgb, border=10):
    """영상 가장자리 띠의 채널별 중앙값을 배경색으로 추정합니다(SPEC 5.2).

    border: 띠의 두께(픽셀). 네 변에서 안쪽으로 border 픽셀까지가 띠입니다. 기본값 10.
        영상이 작아 띠가 영상 전체를 덮으면 영상 전체의 중앙값이 됩니다.

    돌려주는 값: (R, G, B) 정수 튜플(채널마다 아래쪽 중앙값).
    물체가 가장자리 띠의 절반 넘게 차지하면 물체 색이 배경색으로 잡힙니다.
    """
    arr = _check_rgb_image(rgb)
    height, width = arr.shape[:2]
    if arr.size == 0:
        raise ValueError("빈 영상에서는 배경색을 추정할 수 없습니다.")
    border = int(border)
    if border < 1:
        raise ValueError("border 는 1 이상이어야 합니다. 받은 값: %r" % (border,))
    if 2 * border >= height or 2 * border >= width:
        pixels = arr.reshape(-1, 3)
    else:
        pixels = np.concatenate(
            [
                arr[:border].reshape(-1, 3),
                arr[height - border:].reshape(-1, 3),
                arr[border:height - border, :border].reshape(-1, 3),
                arr[border:height - border, width - border:].reshape(-1, 3),
            ],
            axis=0,
        )
    median = _lower_median(pixels)
    return (int(median[0]), int(median[1]), int(median[2]))


def color_difference(rgb, color, chunk_rows=None, workers=None):
    """픽셀마다 지정한 색과의 색 차이(CIELAB 유클리드 거리, CIE76 ΔE*ab) 지도를 만듭니다.

    rgb: (H, W, 3) uint8 영상. color: (R, G, B), 0~255.
    돌려주는 값: (H, W) float32 배열. 색이 같으면 0, 흰색과 검정의 차이가 100 입니다.
    줄 묶음으로 계산하므로 큰 영상에서도 임시 메모리는 작습니다(결과 배열은 픽셀당 4바이트).
    """
    arr = _check_rgb_image(rgb)
    ref = _colors_to_lab32(_check_color(color, "기준 색"))[0]
    ref_l, ref_a, ref_b = np.float32(ref[0]), np.float32(ref[1]), np.float32(ref[2])
    height, width = arr.shape[:2]
    out = np.empty((height, width), dtype=np.float32)
    if out.size == 0:
        return out

    def work(a, b):
        lightness, pa, pb = lab_planes(arr[a:b])
        lightness -= ref_l
        np.multiply(lightness, lightness, out=lightness)
        pa -= ref_a
        np.multiply(pa, pa, out=pa)
        lightness += pa
        pb -= ref_b
        np.multiply(pb, pb, out=pb)
        lightness += pb
        np.sqrt(lightness, out=out[a:b])

    _run_spans(work, _row_spans(height, width, chunk_rows), workers)
    return out


def _bin_index(values, vmin, vmax):
    """값을 0~255 칸 번호로 바꿉니다(histogram_256 의 규칙)."""
    scaled = np.subtract(values, vmin, dtype=np.float64)
    scaled *= 256.0 / (vmax - vmin)
    index = scaled.astype(np.intp)          # 값이 0 이상이므로 버림 = 내림
    np.minimum(index, 255, out=index)
    return index


def histogram_256(values):
    """값들을 256칸 히스토그램으로 만듭니다. 자동 임계값(Otsu, Triangle)의 입력입니다.

    나누는 방식: 값의 최솟값 vmin 과 최댓값 vmax 사이를 너비가 같은 256칸으로 나눕니다.
        칸 번호 = floor((값 - vmin) / (vmax - vmin) * 256),  256 이 되는 최댓값은 255번 칸.
    즉 i 번 칸은 [vmin + i*w, vmin + (i+1)*w), w = (vmax - vmin) / 256 이고 마지막 칸만
    오른쪽 끝을 포함합니다. 0~255 의 정수 영상(최소 0, 최대 255)이면 칸 번호가 값과 같습니다.
    계산은 float64 로 합니다.

    이 방식은 직접 정한 것입니다. ImageJ 가 32비트 영상을 256칸으로 나누는 코드
    (FloatProcessor, TypeConverter)는 확인하지 못했으므로, 실수 영상에서 ImageJ 와
    칸 경계가 똑같다고 보장하지 않습니다.

    돌려주는 값: (hist, vmin, vmax). hist 는 길이 256 의 int64 배열입니다.
    값이 모두 같으면 0번 칸에 전부 들어갑니다. 빈 배열이나 NaN·무한대가 있으면 ValueError 입니다.
    """
    arr = np.asarray(values)
    if arr.size == 0:
        raise ValueError("값이 없어 히스토그램을 만들 수 없습니다.")
    if arr.dtype.kind not in "iuf":
        raise TypeError("값은 숫자 배열이어야 합니다. 받은 자료형: %s" % (arr.dtype,))
    vmin = float(arr.min())
    vmax = float(arr.max())
    if not (math.isfinite(vmin) and math.isfinite(vmax)):
        raise ValueError("값에 NaN 이나 무한대가 있어 히스토그램을 만들 수 없습니다.")
    hist = np.zeros(256, dtype=np.int64)
    if vmax == vmin:
        hist[0] = arr.size
        return hist, vmin, vmax
    flat = arr.reshape(-1)
    for start in range(0, flat.size, _CHUNK_PIXELS):
        index = _bin_index(flat[start:start + _CHUNK_PIXELS], vmin, vmax)
        hist += np.bincount(index, minlength=256)
    return hist, vmin, vmax


def _check_histogram(hist):
    """길이 256 의 음수 없는 정수 히스토그램인지 확인하고 파이썬 정수 list 로 돌려줍니다."""
    arr = np.asarray(hist)
    if arr.ndim != 1 or arr.shape[0] != 256:
        raise ValueError(
            "히스토그램은 길이 256 의 1차원 배열이어야 합니다. 받은 모양: %s" % (arr.shape,)
        )
    if arr.dtype.kind not in "iu":
        if not np.all(arr == np.round(arr)):
            raise ValueError("히스토그램의 값은 정수(픽셀 수)여야 합니다.")
    data = [int(v) for v in arr]
    if min(data) < 0:
        raise ValueError("히스토그램에 음수가 있습니다.")
    return data


def _ij_bilevel(data):
    """AutoThresholder.bilevel 을 옮긴 것입니다(bilevelSubractOne = true).

    0 이 아닌 칸이 하나면 그 칸 번호 - 1, 둘이면 둘째 칸 번호 - 1, 셋 이상이면 -1 입니다.
    """
    first_non_zero = -1
    second_non_zero = -1
    non_zero_count = 0
    for i in range(len(data)):
        count = data[i]
        if count > 0:
            non_zero_count += 1
            if non_zero_count > 2:
                return -1
            if first_non_zero == -1:
                first_non_zero = i
            else:
                second_non_zero = i
    if non_zero_count == 1:
        return first_non_zero - 1
    elif non_zero_count == 2:
        return second_non_zero - 1
    else:
        return -1


def _ij_otsu(data):
    """AutoThresholder.Otsu(int[] data) 를 줄 단위로 옮긴 것입니다(ImageJ 1.54p).

    돌려주는 값은 칸 번호 t 이고, t 이하가 한 무리, t 초과가 다른 무리입니다.
    급간 분산이 0 보다 큰 칸이 하나도 없으면 None 입니다(자바는 Integer.MIN_VALUE).
    """
    n = len(data)
    num_pixels = 0
    for ih in range(n):
        num_pixels = num_pixels + data[ih]

    term = 1.0 / float(num_pixels)

    histo = [0.0] * n       # 정규화한 히스토그램
    for ih in range(n):
        histo[ih] = term * data[ih]

    cnh = [0.0] * n         # 누적 정규화 히스토그램
    cnh[0] = histo[0]
    for ih in range(1, n):
        cnh[ih] = cnh[ih - 1] + histo[ih]

    mean = [0.0] * n        # 누적 평균
    mean[0] = 0.0
    for ih in range(1, n):
        mean[ih] = mean[ih - 1] + ih * histo[ih]

    total_mean = mean[n - 1]

    threshold = None
    max_bcv = 0.0
    for ih in range(n):
        bcv = total_mean * cnh[ih] - mean[ih]
        denom = cnh[ih] * (1.0 - cnh[ih])
        # 자바의 'bcv *= bcv / denom' 입니다. 자바에서 0 으로 나누면 예외가 아니라
        # 0/0 = NaN, x/0 = 무한대이므로 그 결과를 그대로 흉내 냅니다.
        if denom == 0.0:
            if bcv == 0.0:
                continue                    # NaN: 'max_bcv < NaN' 은 거짓
            bcv = math.inf                  # bcv * (bcv / +0.0) = +무한대
        else:
            bcv = bcv * (bcv / denom)
        if max_bcv < bcv:
            max_bcv = bcv
            threshold = ih
    return threshold


def _ij_triangle(hist):
    """AutoThresholder.Triangle(int[] data) 를 줄 단위로 옮긴 것입니다(ImageJ 1.54p).

    자바는 받은 배열을 뒤집었다가 되돌려 놓습니다. 여기서는 복사본에서 계산합니다.
    """
    data = list(hist)
    n = len(data)
    # 최솟값 쪽 끝과 최댓값 쪽 끝을 찾습니다.
    min_ = 0
    dmax = 0
    max_ = 0
    min2 = 0
    for i in range(n):
        if data[i] > 0:
            min_ = i
            break
    if min_ > 0:
        min_ -= 1           # data[min] 이 아니라 그 앞의 빈 칸(p == 0)까지 선을 긋습니다

    for i in range(n - 1, 0, -1):
        if data[i] > 0:
            min2 = i
            break
    if min2 < n - 1:
        min2 += 1

    for i in range(n):
        if data[i] > dmax:
            max_ = i
            dmax = data[i]

    # 봉우리에서 더 먼 쪽 끝을 씁니다. 오른쪽이 더 멀면 히스토그램을 뒤집습니다.
    inverted = False
    if (max_ - min_) < (min2 - max_):
        inverted = True
        data.reverse()
        min_ = n - 1 - min2
        max_ = n - 1 - max_

    if min_ == max_:
        return min_

    # 직선을 nx * x + ny * y - d = 0 으로 적습니다.
    nx = float(data[max_])
    ny = float(min_ - max_)
    d = math.sqrt(nx * nx + ny * ny)
    nx /= d
    ny /= d
    d = nx * min_ + ny * data[min_]

    # 직선에서 가장 먼 칸을 찾습니다.
    split = min_
    split_distance = 0.0
    for i in range(min_ + 1, max_ + 1):
        new_distance = nx * i + ny * data[i] - d
        if new_distance > split_distance:
            split = i
            split_distance = new_distance
    split -= 1

    if inverted:
        return n - 1 - split
    return split


def _ij_get_threshold(method, hist):
    """AutoThresholder.getThreshold(Method, int[] histogram) 을 옮긴 것입니다(256칸 전용).

    ImageJ 와 다른 점: 픽셀이 하나도 없거나 0 이 아닌 칸이 하나뿐인 히스토그램은
    ValueError 로 막습니다(ImageJ 는 이때 '칸 번호 - 1' 이나 뜻 없는 값을 돌려줍니다).
    """
    data = _check_histogram(hist)
    non_zero = sum(1 for count in data if count > 0)
    if non_zero == 0:
        raise ValueError("히스토그램이 비어 있어 임계값을 정할 수 없습니다.")
    if non_zero == 1:
        raise ValueError("값이 한 가지뿐이어서 임계값을 정할 수 없습니다.")
    threshold = _ij_bilevel(data)
    if threshold >= 0:
        return threshold
    if method == "otsu":
        threshold = _ij_otsu(data)
    elif method == "triangle":
        threshold = _ij_triangle(data)
    else:
        raise ValueError("모르는 자동 임계값 방법입니다: %r ('otsu' 또는 'triangle')" % (method,))
    if threshold is None or threshold == -1:
        threshold = 0
    return threshold


def _threshold(method, values, hist):
    if (values is None) == (hist is None):
        raise ValueError("values 와 hist 중 하나만 주어야 합니다.")
    if hist is not None:
        return _ij_get_threshold(method, hist)
    counts, vmin, vmax = histogram_256(values)
    if vmax == vmin:
        raise ValueError("값이 모두 같아서(%r) 임계값을 정할 수 없습니다." % (vmin,))
    t = _ij_get_threshold(method, counts)
    return _bin_to_value(t, vmin, vmax)


def _bin_to_value(t, vmin, vmax):
    """칸 번호 t 를 값으로 바꿉니다: (t + 1)번 칸의 아래쪽 경계입니다."""
    return vmin + (t + 1) * (vmax - vmin) / 256.0


def threshold_otsu(values=None, hist=None):
    """Otsu 자동 임계값. ImageJ 1.54p 의 AutoThresholder.Otsu 를 옮긴 것입니다.

    두 가지로 부를 수 있습니다(둘 중 하나만).
    - threshold_otsu(hist=히스토그램): 길이 256 의 픽셀 수 배열을 받아 칸 번호 t(정수)를
      돌려줍니다. ImageJ 와 같이 't 이하가 한 무리, t 초과가 다른 무리'입니다.
      ImageJ 의 getThreshold 처럼, 0 이 아닌 칸이 둘뿐이면 둘째 칸 번호 - 1 을 돌려줍니다.
    - threshold_otsu(values): 실수 배열을 histogram_256 의 방식으로 256칸으로 나눈 뒤
      칸 번호 t 를 구하고, 값으로 바꿔 돌려줍니다(float).
      돌려주는 값 = vmin + (t + 1) * (vmax - vmin) / 256, 곧 (t + 1)번 칸의 아래쪽 경계입니다.
      '값 >= 임계값'인 쪽이 위 무리입니다.

    skimage.filters.threshold_otsu(0.26.0)와의 차이(실행해서 확인한 것)
    - 같은 256칸 히스토그램을 주었을 때(skimage 는 hist=(counts, 칸 번호)):
      무작위 히스토그램 2000개에서는 칸 번호가 모두 같았고, 두 봉우리 히스토그램 2000개에서는
      10개가 달랐습니다(8개는 1칸, 2개는 거의 빈 골짜기에서 5칸과 14칸). skimage 가 픽셀 수를
      float32 로 바꿔 계산하기 때문입니다. 이 함수의 결과는 4000개 모두 분수(정확한 산술)로
      계산한 급간 분산 최대 칸과 같았습니다.
    - 0~255 정수 영상을 skimage 에 바로 주었을 때: 두 봉우리 영상 300장에서 모두 같았습니다.
    - 실수 배열을 주었을 때: skimage 는 t 번 칸의 '가운데' 값을 돌려주고 '값 > 임계값'을
      위 무리로 봅니다. 이 함수는 (t + 1)번 칸의 아래쪽 경계를 돌려줍니다. 그래서 숫자가 보통
      반 칸(범위의 1/512) 크고, t 번 칸의 위쪽 절반에 있는 픽셀은 skimage 에서만 위 무리가
      됩니다. 시험 영상 300장에서 두 마스크가 다른 픽셀은 평균 0.12 %, 최대 0.78 % 였습니다.

    값이 모두 같거나 비어 있으면 ValueError 입니다.
    """
    return _threshold("otsu", values, hist)


def threshold_triangle(values=None, hist=None):
    """Triangle 자동 임계값. ImageJ 1.54p 의 AutoThresholder.Triangle 을 옮긴 것입니다.

    히스토그램의 봉우리와, 값이 있는 범위의 두 끝 중 봉우리에서 더 먼 쪽 끝을 직선으로 잇고,
    그 직선에서 가장 멀리 떨어진 칸을 찾습니다. 배경이 대부분이고 물체가 조금인 영상에 맞습니다.

    부르는 방법과 돌려주는 값은 threshold_otsu 와 같습니다(hist= 이면 칸 번호,
    values 이면 (t + 1)번 칸의 아래쪽 경계 값).

    skimage.filters.threshold_triangle(0.26.0)과는 칸 번호가 다릅니다. 배경 봉우리와 작은 물체
    봉우리가 있는 0~255 정수 영상 300장에서 이 함수가 skimage 보다 1칸(296장) 또는
    2칸(4장) 컸습니다(실행해서 잰 값이며, 차이의 원인은 따져 보지 않았습니다).
    """
    return _threshold("triangle", values, hist)


def segment_auto(rgb, method="otsu", value=None, background=None, border=10):
    """간편 방식: 배경과의 색 차이에 임계값을 걸어 물체 마스크를 만듭니다(SPEC 5.2).

    순서
    1) 배경색: background 를 주지 않으면 영상 가장자리 띠(border 픽셀)의 중앙값으로 추정합니다.
    2) 픽셀마다 배경색과의 색 차이(CIELAB 거리 ΔE*ab)를 구합니다.
    3) method 에 따라 임계값을 정합니다.
       'otsu', 'triangle': 색 차이를 histogram_256 방식으로 256칸으로 나누고 ImageJ 의
           해당 방법으로 칸 번호 t 를 구합니다. 칸 번호가 t 보다 큰 픽셀이 물체입니다.
       'manual': value(색 차이 단위)를 임계값으로 씁니다. 색 차이 >= value 인 픽셀이 물체입니다.

    돌려주는 값: (mask, info)
        mask: (H, W) bool. True 가 물체.
        info: 분석 조건 기록에 남길 dict.
            'method'            쓴 방법
            'background_rgb'    쓴 배경색 (R, G, B)
            'background_source' 'border'(가장자리에서 추정) 또는 'given'(지정)
            'border'            가장자리 띠 두께(추정했을 때만, 아니면 None)
            'threshold'         임계값(색 차이 단위). 자동 방법에서는 (t + 1)번 칸의 아래쪽 경계
            'threshold_bin'     칸 번호 t(자동 방법만, 아니면 None)
            'difference_min', 'difference_max'  색 차이의 최솟값·최댓값(256칸의 범위)
            'note'              알릴 것이 있으면 문장, 없으면 빈 문자열

    주의(SPEC 5.2 의 함정): 밝은 배경 위에 옅은 조직과 진한 조직이 함께 있으면(염색한 줄기
    단면) Otsu 는 진한 조직만 물체로 잡습니다. 그런 영상에는 classify_by_samples 를 쓰십시오.

    영상 전체의 색 차이가 같으면(빈 영상 등) 마스크는 전부 False 이고 'threshold' 는 None 입니다.
    """
    mask, info, _ = segment_auto_detail(rgb, method=method, value=value, background=background, border=border)
    return mask, info


def segment_auto_detail(rgb, method="otsu", value=None, background=None, border=10):
    """segment_auto 와 같은 일을 하고, 임계값을 정한 256칸 히스토그램도 함께 돌려줍니다(Phase 9 갈래 W).

    돌려주는 값: (mask, info, histogram)
        mask, info : segment_auto 와 같습니다(같은 계산이고, segment_auto 는 이 함수를 부릅니다).
        histogram  : 자동 방법('otsu', 'triangle')으로 임계값을 정했으면
                     {'counts': 256칸 픽셀 수(int64 배열), 'difference_min': 색 차이 최솟값, 'difference_max': 최댓값}.
                     수동 값이거나 영상 전체의 색 차이가 같아 임계값을 정하지 못했으면 None.
    다른 자동 방법의 임계값을 같은 히스토그램에서 세려는 것입니다(auto_threshold_values). 계산된 임계값과 마스크는
    바꾸지 않습니다. info 에도 새 키를 넣지 않습니다(분석 조건 기록이 예전과 같게).
    """
    arr = _check_rgb_image(rgb)
    if arr.size == 0:
        raise ValueError("빈 영상은 분리할 수 없습니다.")
    if method not in ("otsu", "triangle", "manual"):
        raise ValueError(
            "method 는 'otsu', 'triangle', 'manual' 중 하나여야 합니다. 받은 값: %r" % (method,)
        )
    if method == "manual":
        if value is None:
            raise ValueError("method='manual' 이면 value(색 차이 임계값)를 주어야 합니다.")
        if not (math.isfinite(value) and value >= 0):
            raise ValueError("value 는 0 이상의 숫자여야 합니다. 받은 값: %r" % (value,))
    elif value is not None:
        raise ValueError("value 는 method='manual' 일 때만 씁니다.")

    if background is None:
        background_rgb = estimate_background_color(arr, border=border)
        source = "border"
        used_border = int(border)
    else:
        checked = _check_color(background, "배경색")
        background_rgb = tuple(float(v) if v != round(v) else int(v) for v in checked)
        source = "given"
        used_border = None

    diff = color_difference(arr, background_rgb)
    dmin = float(diff.min())
    dmax = float(diff.max())
    info = {
        "method": method,
        "background_rgb": background_rgb,
        "background_source": source,
        "border": used_border,
        "threshold": None,
        "threshold_bin": None,
        "difference_min": dmin,
        "difference_max": dmax,
        "note": "",
    }

    if method == "manual":
        info["threshold"] = float(value)
        return diff >= np.float32(value), info, None

    if dmax == dmin:
        info["note"] = "영상 전체가 배경색과 같은 정도로 달라서 임계값을 정하지 못했습니다. 물체가 없는 것으로 처리했습니다."
        return np.zeros(diff.shape, dtype=np.bool_), info, None

    counts, _, _ = histogram_256(diff)
    t = _ij_get_threshold(method, counts)
    info["threshold_bin"] = int(t)
    info["threshold"] = _bin_to_value(t, dmin, dmax)

    mask = np.empty(diff.shape, dtype=np.bool_)

    def work(a, b):
        np.greater(_bin_index(diff[a:b], dmin, dmax), t, out=mask[a:b])

    _run_spans(work, _row_spans(diff.shape[0], diff.shape[1]))
    return mask, info, {"counts": counts, "difference_min": dmin, "difference_max": dmax}


def auto_threshold_values(histogram, methods=("otsu", "triangle")):
    """segment_auto_detail 이 돌려준 histogram 으로 자동 방법마다의 임계값을 셉니다(Phase 9 갈래 W).

    segment_auto 와 같은 규칙입니다: 칸 번호 t = ImageJ 의 그 방법(_ij_get_threshold), 값 = (t + 1)번 칸의 아래쪽
    경계(_bin_to_value). 물체 몫은 칸 번호가 t 보다 큰 칸의 픽셀 수 ÷ 전체 픽셀 수입니다.
    돌려주는 값: {방법: {'threshold': 값, 'threshold_bin': t, 'object_share': 몫}}. 히스토그램이 None 이면 {}.
    """
    if histogram is None:
        return {}
    counts = np.asarray(histogram["counts"], dtype=np.int64)
    dmin, dmax = float(histogram["difference_min"]), float(histogram["difference_max"])
    total = int(counts.sum())
    out = {}
    for m in methods:
        t = int(_ij_get_threshold(m, counts))
        out[m] = {"threshold": _bin_to_value(t, dmin, dmax), "threshold_bin": t,
                  "object_share": float(counts[t + 1:].sum()) / total if total else 0.0}
    return out


# ---------------------------------------------------------------------------
# 5.3 후처리
# ---------------------------------------------------------------------------

# 레시피별 후처리 기본값(SPEC 5.3 의 표). postprocess(mask, **POSTPROCESS_DEFAULTS['종자']) 로 씁니다.
# min_area(픽셀)는 명세에 숫자가 없어 임시로 둔 값입니다. 해상도에 따라 달라져야 하므로
# 레시피를 만들 때(Phase 5) mm² 기준으로 다시 정해야 합니다.
_DEFAULT_MIN_AREA_PX = 50

POSTPROCESS_DEFAULTS = {
    "종자": {
        "min_area": _DEFAULT_MIN_AREA_PX,   # 잡티 제거: 켬
        "fill": True,                       # 구멍 메우기: 켬
        "exclude_edges": True,              # 가장자리 물체 제외: 켬
    },
    "잎": {
        "min_area": _DEFAULT_MIN_AREA_PX,   # 잡티 제거: 켬
        "fill": False,                      # 구멍 메우기: 선택(기본은 끔)
        "exclude_edges": False,             # 가장자리 물체 제외: 끔
    },
    "줄기 단면": {
        "min_area": _DEFAULT_MIN_AREA_PX,   # 잡티 제거: 켬
        "fill": False,                      # 구멍 메우기: 끔(속 빈 부분이 계측 대상입니다)
        "exclude_edges": False,             # 가장자리 물체 제외: 끔
    },
}

# 붙은 물체 분리(SPEC 5.4, plantimg/split.py)의 레시피별 기본값입니다. postprocess 는 이 처리를 하지 않습니다.
SPLIT_TOUCHING_DEFAULTS = {
    "종자": False,          # 선택(기본은 끔)
    "잎": False,            # 끔
    "줄기 단면": False,     # 끔
}


def _components(binary, connectivity):
    """연결 성분의 (개수, 라벨 영상, 통계)를 구합니다. 0번은 binary 가 False 인 곳입니다."""
    view = np.ascontiguousarray(binary).view(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(
        view, connectivity=connectivity, ltype=cv2.CV_32S
    )
    return count, labels, stats


def _touches_border(stats, height, width):
    """성분마다 경계 상자가 영상 테두리에 닿는지 알려 줍니다.

    성분은 이어져 있으므로, 경계 상자가 테두리에 닿으면 테두리 위에 그 성분의 픽셀이 있습니다.
    """
    left = stats[:, cv2.CC_STAT_LEFT]
    top = stats[:, cv2.CC_STAT_TOP]
    right = left + stats[:, cv2.CC_STAT_WIDTH]
    bottom = top + stats[:, cv2.CC_STAT_HEIGHT]
    return (left == 0) | (top == 0) | (right == width) | (bottom == height)


def remove_small(mask, min_area):
    """잡티 제거: 8-연결 조각 중 넓이가 min_area 보다 작은 것을 지웁니다(SPEC 5.3).

    넓이는 조각의 픽셀 수입니다(구멍은 세지 않습니다). 넓이가 min_area 와 같은 조각은 남깁니다.
    min_area 가 1 이하이면 아무것도 지우지 않습니다.
    돌려주는 값: 새 bool 마스크(입력은 바꾸지 않습니다).
    """
    binary = _check_mask(mask)
    if not (math.isfinite(min_area) and min_area >= 0):
        raise ValueError("min_area 는 0 이상의 숫자여야 합니다. 받은 값: %r" % (min_area,))
    if binary.size == 0 or min_area <= 1:
        return binary.copy()
    count, labels, stats = _components(binary, 8)
    keep = stats[:, cv2.CC_STAT_AREA] >= min_area
    keep[0] = False
    if keep[1:].all():
        return binary.copy()
    return _lookup(keep, labels)


def fill_holes(mask):
    """구멍 메우기: 영상 테두리와 이어지지 않은 배경 조각을 물체로 채웁니다(SPEC 5.3).

    배경은 4-연결로 봅니다. 물체를 8-연결로 보기 때문입니다(대각선으로만 이어진 물체
    픽셀 사이로는 배경이 새어 나가지 못합니다). 영상 테두리에 닿은 배경 조각은 구멍이
    아니므로, 테두리 쪽으로 트인 홈은 채우지 않습니다. 구멍 안의 구멍(섬이 있는 구멍)도
    모두 채워집니다.
    돌려주는 값: 새 bool 마스크(입력은 바꾸지 않습니다).
    """
    binary = _check_mask(mask)
    if binary.size == 0:
        return binary.copy()
    height, width = binary.shape
    count, labels, stats = _components(~binary, 4)
    hole = ~_touches_border(stats, height, width)
    hole[0] = False                         # 0번은 물체 자리입니다
    if not hole.any():
        return binary.copy()
    out = _lookup(hole, labels)
    out |= binary
    return out


def exclude_edge_objects(mask):
    """가장자리 물체 제외: 영상 테두리에 닿은 8-연결 물체를 지웁니다(SPEC 5.3).

    ImageJ Analyze Particles 의 'Exclude on edges' 와 같은 기준입니다. ImageJ 1.54p 의
    ParticleAnalyzer.java 는 물체의 경계 상자가 영상의 네 변 중 하나에 닿으면 뺍니다
    (r.x==minX || r.y==minY || r.x+r.width==maxX || r.y+r.height==maxY).
    테두리에 닿은 물체의 구멍 안에 따로 떨어져 있는 물체는 남습니다.
    돌려주는 값: 새 bool 마스크(입력은 바꾸지 않습니다).
    """
    binary = _check_mask(mask)
    if binary.size == 0:
        return binary.copy()
    height, width = binary.shape
    count, labels, stats = _components(binary, 8)
    keep = ~_touches_border(stats, height, width)
    keep[0] = False
    if keep[1:].all():
        return binary.copy()
    return _lookup(keep, labels)


def postprocess(mask, min_area=0, fill=False, exclude_edges=False):
    """후처리를 정해진 순서로 합니다(SPEC 5.3): 구멍 메우기 → 잡티 제거 → 가장자리 물체 제외.

    min_area: 이보다 작은 조각을 지웁니다(픽셀 수). 0 이면 끕니다.
    fill: True 면 구멍을 메웁니다.
    exclude_edges: True 면 영상 테두리에 닿은 물체를 뺍니다.

    순서를 이렇게 정한 까닭: 구멍을 먼저 메워야 반사광 자국이 있는 물체의 넓이가 온전히
    세어진 뒤에 '작은 조각'인지 판정됩니다. 잡티 제거와 가장자리 물체 제외는 둘 다 조각을
    통째로 빼는 처리라서 서로의 순서는 결과에 영향을 주지 않습니다.
    붙은 물체 분리(SPEC 5.4)는 여기서 하지 않습니다(plantimg/split.py).

    레시피별 기본값은 POSTPROCESS_DEFAULTS 에 있습니다.
    돌려주는 값: 새 bool 마스크.
    """
    binary = _check_mask(mask)
    if min_area is None:
        min_area = 0
    if not (math.isfinite(min_area) and min_area >= 0):
        raise ValueError("min_area 는 0 이상의 숫자여야 합니다. 받은 값: %r" % (min_area,))
    out = binary
    if fill:
        out = fill_holes(out)
    if min_area > 1:
        out = remove_small(out, min_area)
    if exclude_edges:
        out = exclude_edge_objects(out)
    if out is binary:
        out = binary.copy()         # 아무 처리도 켜지 않았어도 입력과 메모리를 나누지 않습니다
    return out


# ---------------------------------------------------------------------------
# 표본 자동 제안(Phase 11, docs/SPEC.md 5.7, 규칙 S3)
# ---------------------------------------------------------------------------
# 영상만 보고 표본색 분류(5.1)에 쓸 점(배경 1~3점 + 낟알 1~3점)을 고릅니다. 점을 '찍어 주는' 일만 하고, 분류는 지금처럼
# 가장 가까운 표본색으로 합니다(값을 보정하지 않음). 문턱은 이미 있는 정의를 그대로 씁니다:
# - 큰 덩어리 몫 = plantimg.pipeline.LARGE_OBJECT_SHARE(0.20, large_object 경고의 몫 조건)
# - 기준 물체 = 넓이 >= MANY_SMALL_RATIO(0.1) × MANY_SMALL_REF_RANK(10)번째로 큰 물체 넓이(many_small_objects·Phase 10 과 같음)
# - 표본색 = 지름 SAMPLE_DIAMETER(9) px 원의 채널별 아래쪽 중앙값(sample_color, 화면 스포이트와 같음)
# - 임계값 = ImageJ Otsu(자동 임계값 segment_auto_detail 과 같은 256칸 규칙. 물체 = 칸 번호 > t)
# 새로 정한 수는 아래 다섯입니다: 배경 최대 3개, 속 = 경계에서 3 px 넘게 안쪽, 낟알 후보 최소 3개, 가장 흔한 색의 칸 너비(3비트),
# 닮은 후보 = 속 색이 낟알 색 G 와 ΔE T × 0.5 미만(지킴 라).
# 재수정 3차(규칙 S3, 독립 검증 V11a-P11V-E1·E2)는 무리의 낟알다움에 Phase 10 의 문턱을 그대로 씁니다:
# - 무리가 낟알다움 = 충실도 중앙값 >= OBJECT_MARK_MIN_MEDIAN_SOLIDITY(0.80)
# - 깨끗한 후보 = 충실도 >= ODD_SHAPE_SOLIDITY(0.80), 넓이 <= ODD_SHAPE_AREA_RATIO(3) × 무리 중앙값,
#   Feret >= SHORT_PIECE_FERET_RATIO(0.75) × 무리 중앙값
# - 크기를 견줄 만한 무리 = Feret 중앙값과 평균 폭(넓이 ÷ Feret) 중앙값이 둘 다 작은 쪽 >= 0.75 × 큰 쪽(첫 무리와 서로)
# - 큰 물체가 새로 생기는지 = LARGE_OBJECT_SHARE(0.20)
# 새로 정한 수는 낟알 색(낟알 점) 최대 3개 하나입니다(배경 최대 3개와 같은 수. 근거와 ±25 % 민감도는 docs/DECISIONS.md).
# 재수정 3.1(독립 검증 V3a-R11-3-E1~E6·V3b-F1)은 새 수 없이 판정의 꼴만 바꿨습니다:
# - 판(카드) = 조각을 둘 이상 품은 후보. 조각이 하나면 두 색 물체(반점·병반·눈이 있는 낟알)로 보아 그 조각까지 모양 꼴에 넣음
# - 덧붙일 낟알 점 = 더하면 새로 낟알이 되는 픽셀이 그 무리 덩어리 안에서 모든 후보 덩어리에서 3 px 넘게 떨어진 곳보다
#   많을 때(얻음 > 해침. 덩어리 바로 둘레의 번짐 띠는 낟알 가장자리라 해로 세지 않음)
# - 고른 낟알 덩어리에 닿거나 겹치는(3 px) 무리는 크기를 견주지 않고 덧붙임 판정으로(두 색 낟알의 다른 색 부분)
# 재수정 3.2(독립 재확인 R113-N1~N6)도 새 수 없이 고쳤습니다:
# - 닿는 무리는 한 물체 안(작은 쪽 제 색 꼴의 과반이 큰 쪽 볼록 껍질 안)일 때만 부분. 밖에 붙은 그림자는 'outside'
# - 크기를 견줄 만하지 않아도 지금 표본으로 이미 낟알 마스크에 덮이는 무리(10 의 반대)는 덧붙임 판정으로
# - 제 색 꼴의 구멍 가운데 꼴보다 작고 과반이 물체 픽셀인 것은 꼴에 넣음. 판을 벗긴 뒤 낟알다운 무리가 없으면 되돌림
# - 점 없이 빠지는 낟알다운 무리(후보 과반이 마지막 낟알 마스크에 절반도 덮이지 않음)는 'lost' 로 알려 화면에 주의를 띄움

SUGGEST_RULE = "S3"
SUGGEST_MAX_BACKGROUNDS = 3
SUGGEST_MAX_GRAIN_COLORS = 3
SUGGEST_INNER_PX = 3
SUGGEST_MIN_CANDIDATES = 3
SUGGEST_MODE_SHIFT = 3
SUGGEST_SIMILAR_FRACTION = 0.5
SUGGEST_BACKGROUND = "배경"
SUGGEST_GRAIN = "낟알"
# 점의 역할: 배경 점은 찾은 차례 번호 '배경 1'(시작색 = 가장 흔한 색), '배경 2'·'배경 3'(벗기기로 더한 색), 낟알 점 '낟알'.
# 처음에는 '종이'·'여백'이라 불렀으나, 종이가 사진의 절반이 안 되는 스캔에서는 가장 흔한 색이 여백이라 흰 여백 위 점에
# '종이'가 붙었습니다(Phase 11 재수정 1차, 독립 검증 V11c-P11V-03). 사진에서 무엇이 종이인지 판정하지 않으므로 번호로
# 적습니다. SUGGEST_ROLE_ADDED 는 둘째부터의 꼴('배경 %d')입니다.
SUGGEST_ROLE_START = "배경 1"
SUGGEST_ROLE_ADDED = "배경 %d"
SUGGEST_ROLE_GRAIN = "낟알"
# 낟알 점이 둘 이상이면(색이 다른 낟알, 재수정 3차) 찾은 차례 번호 '낟알 1'·'낟알 2'·'낟알 3'.
SUGGEST_ROLE_GRAIN_N = "낟알 %d"
# 분석 조건에 남길 표본 점의 출처(P11-H). 자동 제안 기능을 쓴 사진에서만 점에 붙입니다.
SAMPLE_ORIGIN_SUGGESTED = "자동 제안"
SAMPLE_ORIGIN_USER = "사용자"
# 실패 까닭(code → 글). 화면은 이 글 뒤에 '손으로 찍어 주십시오'를 붙여 알립니다.
SUGGEST_FAIL_TEXT = {
    "empty": "빈 영상이라 점을 고르지 못했습니다.",
    "uniform": "사진 전체가 거의 한 색이라 배경과 물체를 가를 임계값을 정하지 못했습니다.",
    "few_objects": "낟알로 볼 물체가 %d개보다 적어 낟알 색을 정하지 못했습니다." % SUGGEST_MIN_CANDIDATES,
    "few_similar": "낟알로 볼 물체들의 색이 서로 달라 같은 색 물체가 %d개보다 적어 낟알 색을 정하지 못했습니다."
                   % SUGGEST_MIN_CANDIDATES,
    "grain_point": "낟알 후보의 색이 배경 색과 가까워 낟알 점을 정하지 못했습니다.",
    # 재수정 3차(규칙 S3): 같은 색 물체 무리가 있으나 어느 무리도 모양이 고르지 않음(글자 조각·티끌·잡티만 있는 사진 등)
    "not_grainlike": "같은 색 물체들의 모양이 고르지 않아(글자·티끌·조각 등) 낟알로 볼 물체 무리를 정하지 못했습니다.",
    "background_point": "배경 색 하나의 자리를 찾지 못해 배경 점을 정하지 못했습니다.",
    # 모두 분석의 사진마다 찍기에서만(suggest_template_check, Phase 11 재수정 1차)
    # 재수정 2차(독립 재확인 R11-1-N1): 흰·파란 바탕 틀의 글자·티끌은 틀 배경보다 틀 낟알에 가까워 '…배경 표본색에 더
    # 가까워' 가 맞지 않아 '많이 다르거나 … 가까워' 로 고쳤습니다(SUGGEST_TEMPLATE_DEFINITION 의 세 조건).
    "grain_mismatch": "이 사진에서 고른 낟알 점의 색이 틀 사진의 낟알 표본색과 많이 다르거나 틀 사진의 배경 표본색에 "
                      "가까워, 글자·카드·티끌처럼 낟알이 아닌 물체나 색이 다른 낟알을 골랐을 수 있습니다.",
}
SUGGEST_DEFINITION = (
    "규칙 S3. (1) 시작 배경색 = 가장 흔한 색(RGB 를 채널마다 %d비트 밀어 32³ 칸으로 세어 가장 많은 칸의 픽셀의 채널별 아래쪽 "
    "중앙값). (2) d = 배경색들까지의 CIELAB ΔE76 최솟값, 임계값 T = ImageJ Otsu(256칸), 물체 = 칸 번호 > t. 물체의 가장 큰 "
    "8-연결 덩어리(구멍을 메우지 않음. 넓이가 같으면 첫 픽셀이 앞인 것)가 사진 넓이의 LARGE_OBJECT_SHARE 이상이면 그 덩어리 "
    "픽셀의 채널별 아래쪽 중앙값을 배경색으로 더하고 되풀이(배경 최대 %d개). (3) 마지막 물체 마스크의 덩어리(구멍을 메우지 "
    "않음) 가운데 테두리에 닿지 않고 넓이가 MANY_SMALL_RATIO × MANY_SMALL_REF_RANK번째 덩어리 넓이 이상(10개 미만이면 모두)"
    "이며 속(경계에서 %d px 넘게 안쪽)이 있는 것이 낟알 후보. 후보마다 색 c = 속 픽셀의 채널별 아래쪽 중앙값, 점 = 덩어리의 "
    "가장 깊은 점(경계까지 거리가 가장 먼 점). 제 색 꼴 = 구멍을 메운 덩어리에서 배경색들과 c 가운데 c 가 가장 가까운 픽셀. "
    "품은 조각 = 구멍을 메운 덩어리 안에서 c 와 ΔE T 이상 다른 물체 픽셀이 이루는 8-연결 덩어리 가운데 기준 크기 이상·속 "
    "있는 것. 조각이 둘 이상이면 품은 후보(판), 하나면 두 색 물체로 보아 그 조각을 제 색 꼴에 더함. 그 꼴의 구멍(4-연결) "
    "가운데 넓이가 꼴보다 작고 픽셀 과반이 물체인 것은 꼴에 넣음(작은 반점이 여럿인 낟알). 모양 꼴 = 그 꼴의 속에서 "
    "%d px 안의 픽셀(폭이 좁은 까락·글자 획을 뗌). 넓이 = 모양 꼴 픽셀 수, 충실도 = 넓이 ÷ 픽셀 "
    "모서리 볼록 껍질 넓이, Feret = 껍질의 가장 먼 두 점 거리. 제 색 꼴의 가장 깊은 점이 덩어리의 구멍 안이면 그 점을 후보 "
    "점으로 씀. (4) 색 "
    "무리: 남은 후보 색의 채널별 아래쪽 중앙값 G 와 ΔE T × %.1f 미만인 후보를 한 무리로 떼고 되풀이(무리는 후보 %d개 이상, "
    "최대 %d개). 무리의 낟알다움 = 충실도 중앙값(품은 후보는 0) >= OBJECT_MARK_MIN_MEDIAN_SOLIDITY. 깨끗한 몫 = 충실도 >= "
    "ODD_SHAPE_SOLIDITY, 넓이 <= ODD_SHAPE_AREA_RATIO × 무리 중앙값, Feret >= SHORT_PIECE_FERET_RATIO × 무리 중앙값인 후보의 몫. "
    "(5) 품은 후보가 과반인 무리가 있으면(무리가 없으면 모든 후보가 품은 것일 때) 그 색을 배경색으로 더하고 (2)부터 다시"
    "(배경 최대 수 안에서). 판을 벗긴 뒤 무리가 있으나 모두 낟알답지 않으면, 벗기기 전 후보를 품은 후보도 제 충실도로 다시 "
    "묶어 낟알다운 무리가 있을 때 판 벗기기를 되돌림(큰 반점이 둘인 낟알). 후보가 %d개 미만이면 실패, 무리가 없으면 실패, "
    "낟알다운 무리가 없으면 실패. (6) 첫 낟알 무리 = 무리 "
    "차례로 첫 낟알다운 무리. 다른 낟알다운 무리보다 Feret 중앙값이 SHORT_PIECE_FERET_RATIO 배 미만이고 그 무리의 깨끗한 몫이 "
    "더 크면 그 무리. (7) 낟알 점 = 무리의 후보 점 가운데 지름 SAMPLE_DIAMETER px 표본색이 모든 배경색과 ΔE T 이상 떨어진 것"
    "에서 표본색이 무리 G 와 가장 가까운 점(같으면 (y, x)가 앞인 점). 첫 무리에 없으면 실패. 다른 무리 가운데, 낟알다운 무리로서 "
    "크기를 견줄 만한 것(Feret 중앙값과 평균 폭 = 넓이 ÷ Feret 의 중앙값이 둘 다, 첫 무리와 견줘 작은 쪽이 큰 쪽의 "
    "SHORT_PIECE_FERET_RATIO 배 이상)이나 견줄 만하지 않아도 지금까지 고른 표본으로 분류해 구멍을 메운 낟알 마스크가 후보의 "
    "구멍을 메운 덩어리 넓이의 절반 이상을 덮는 후보가 절반 이상인 것(이미 결과의 물체인 다른 색 낟알)이나, 낟알다움과 "
    "상관없이 모양 꼴 넓이 중앙값이 0 보다 크고 후보 과반이 고른 낟알 무리 후보의 구멍을 메운 덩어리에 %d px 안으로 닿거나 "
    "겹치고 (붙음) 후보 과반이 한 물체 안인 것(두 색 낟알의 다른 색 부분. 한 물체 안 = 닿은 후보의 제 색 꼴과 닿은 고른 덩어리 안의 "
    "고른 제 색 꼴 가운데 작은 쪽의 픽셀 과반이 큰 쪽의 볼록 껍질 안)의 점은, 배경 점·낟알 점 표본으로 분류해 구멍을 메웠을 때 "
    "그 점을 더해 새로 낟알이 되는 "
    "픽셀이 그 무리 후보의 구멍을 메운 덩어리 안에서 모든 후보 덩어리에서 %d px 넘게 떨어진 곳보다 많고(얻음 > 해침), "
    "가장 큰 덩어리가 "
    "LARGE_OBJECT_SHARE 이상으로 새로 커지지 않을 때만 더함(최대 %d점). 붙었으나 한 물체 안이 아닌 무리는, 무리 G 가 그림자 "
    "색이 아니고(그림자 색 = ΔE 로 가장 가까운 배경색보다 L* 가 낮고 그 배경색과의 a*b* 거리가 T × %.1f 미만) 낟알답고 견줄 "
    "만하며 몸통을 감싸는 후보가 닿은 후보의 과반이 아니면(감쌈 = 그 후보 제 색 꼴의 볼록 껍질 안에서 꼴로부터 %d px 넘게 떨어진 "
    "픽셀의 과반이 닿은 고른 제 색 꼴) 나란히 놓인 다른 낟알 무리로 보아 위 조건으로 더하고, 그림자 색이 아니고 후보의 과반이 "
    "몸통의 다른 색 끝이면(끝 = 몸통을 감싸지 않고, 몸통과 합쳐 구멍을 메운 꼴의 충실도가 몸통 홀로보다 크고, 후보 픽셀의 과반이 "
    "몸통 긴 축 투영 범위 밖) 낟알 끝으로 보아 위 조건으로 더하고, 아니면(낟알 밖에 붙은 그림자) "
    "더하지 않고 버린 점에 '낟알 밖에 붙음'(outside)으로 적음. (8) 배경 점 = 배경색마다, "
    "물체가 아니고 그 배경색이 가장 가까운 영역에서 영역 밖·사진 테두리까지 거리가 가장 먼 점. 그 표본색이 그 배경색과 ΔE T "
    "이상 떨어지면 실패. (9) 낟알 점이 %d개보다 적으면 다시 찾기: 배경색·모든 무리 G 까지의 거리로 (2)의 임계값 T2 와 (3)·(4)를 "
    "다시 하고, (7)에서 덧붙임 판정으로 넘기는 무리(견줄 만한 낟알다운 무리, 이미 덮이는 낟알다운 무리, 붙어 한 물체 안인 "
    "무리, 나란히 놓인 다른 낟알 무리, 다른 색 끝)의 점이 배경색과 고른 낟알 G 모두에서 ΔE T2 이상 떨어지고 (7)의 덧붙임 "
    "조건을 채우면 더함(더한 것이 있으면 한 번 더). 낟알 점이 하나면 역할 '낟알', 둘 이상이면 '낟알 1'·'낟알 2'·'낟알 3'. (10) 점이 없는 "
    "낟알다운 무리(첫 임계값과 다시 찾기의 무리. 낟알 밖에 붙은 무리는 뺌)는, 마지막 표본으로 분류해 구멍을 메운 낟알 마스크가 후보의 구멍을 메운 "
    "덩어리 넓이의 절반 이상을 덮는 후보가 무리 후보의 절반 미만이면 '점 없이 빠지는 무리'(lost)로 알림(점은 그대로, 화면에 "
    "주의). 다시 찾기 둘째 번에 앞 번 무리 하나와 색이 ΔE T2 안이고 후보 과반의 점이 그 무리 후보의 구멍을 메운 덩어리 "
    "안인 무리(같은 물체를 다시 찾음)는 무리 목록(clusters)에 다시 적지 않고(점을 더하거나 lost 로 알리면 적음), 앞 번 무리를 알렸으면 다시 "
    "알리지 않음. "
    "같은 영상이면 같은 점(거리가 같으면 래스터 순서로 앞)"
    # 재수정 5차(C1): 예전 인자 차례가 하나 밀려 'ΔE T × 3.0'·'후보 0개 이상' 으로 찍혔습니다(값은 0.5·3. 글만 틀렸음)
    % (SUGGEST_MODE_SHIFT, SUGGEST_MAX_BACKGROUNDS, SUGGEST_INNER_PX, SUGGEST_INNER_PX,
       SUGGEST_SIMILAR_FRACTION, SUGGEST_MIN_CANDIDATES, SUGGEST_MAX_GRAIN_COLORS, SUGGEST_MIN_CANDIDATES, SUGGEST_INNER_PX,
       SUGGEST_INNER_PX, SUGGEST_MAX_GRAIN_COLORS, SUGGEST_SIMILAR_FRACTION, SUGGEST_INNER_PX, SUGGEST_MAX_GRAIN_COLORS))
_SUGGEST_MIN_INNER_AREA = 29        # 경계에서 3 px 넘게 안쪽 픽셀이 있으려면 그 둘레 거리 3 이하의 29 픽셀이 모두 물체여야 함
_SUGGEST_MIN_INNER_SIDE = 2 * SUGGEST_INNER_PX + 1
# 정확 거리는 √(정수)이므로 '3 px 넘게' 는 √10 이상과 같습니다. 계산 잡음(소수 여섯째 자리)에 흔들리지 않게 √9 와 √10 의
# 가운데를 자름선으로 씁니다.
_SUGGEST_INNER_CUT = (SUGGEST_INNER_PX + math.sqrt(SUGGEST_INNER_PX ** 2 + 1)) / 2


def _hist_lower_median(hist):
    """채널 하나의 256칸 히스토그램에서 아래쪽 중앙값(_lower_median 과 같은 값)."""
    total = int(hist.sum())
    k = (total - 1) // 2
    return int(np.searchsorted(np.cumsum(hist), k, side="right"))


def _suggest_mode_color(arr):
    """가장 흔한 색: RGB 를 채널마다 SUGGEST_MODE_SHIFT 비트 밀어 센 칸 가운데 픽셀이 가장 많은 칸(같으면 번호가 작은 칸)의
    픽셀들의 채널별 아래쪽 중앙값."""
    height, width = arr.shape[:2]
    bits = 8 - SUGGEST_MODE_SHIFT
    n_bins = 1 << (3 * bits)
    spans = _row_spans(height, width)

    def code_of(block):
        q = block >> SUGGEST_MODE_SHIFT                       # uint8, 채널마다 5비트
        return (q[..., 0].astype(np.uint16) << (2 * bits)) | (q[..., 1].astype(np.uint16) << bits) | q[..., 2]

    # 묶음마다 센 정수 개수를 묶음 차례로 더하므로 스레드 수와 상관없이 같은 값입니다.
    parts = {}

    def count(a, b):
        parts[a] = np.bincount(code_of(arr[a:b]).ravel(), minlength=n_bins)

    _run_spans(count, spans)
    counts = np.zeros(n_bins, dtype=np.int64)
    for a, _ in spans:
        counts += parts.pop(a)
    top = int(np.argmax(counts))

    def hist(a, b):
        block = arr[a:b]
        px = block[code_of(block) == top]
        parts[a] = np.stack([np.bincount(px[:, c], minlength=256) for c in range(3)])

    _run_spans(hist, spans)
    hists = np.zeros((3, 256), dtype=np.int64)
    for a, _ in spans:
        hists += parts.pop(a)
    return tuple(_hist_lower_median(hists[c]) for c in range(3))


def _suggest_distance(arr, colors):
    """배경색들까지의 ΔE76 최솟값(float32)과 가장 가까운 배경색 번호(uint8, 같으면 앞 번호).
    color_difference 와 같은 계산 길(정수 색은 lab_planes, float32, 같은 연산 차례)이라 배경색 하나면 값이 같습니다."""
    lab = _colors_to_lab32(np.asarray(colors, dtype=np.float64))
    height, width = arr.shape[:2]
    dist = np.empty((height, width), dtype=np.float32)
    index = np.zeros((height, width), dtype=np.uint8)

    def work(a, b):
        planes = lab_planes(arr[a:b])
        best = None
        for i in range(lab.shape[0]):
            lightness = planes[0] - np.float32(lab[i, 0])
            np.multiply(lightness, lightness, out=lightness)
            pa = planes[1] - np.float32(lab[i, 1])
            np.multiply(pa, pa, out=pa)
            lightness += pa
            pb = planes[2] - np.float32(lab[i, 2])
            np.multiply(pb, pb, out=pb)
            lightness += pb
            if best is None:
                best = lightness
            else:
                closer = lightness < best
                np.copyto(best, lightness, where=closer)
                index[a:b][closer] = i
        np.sqrt(best, out=dist[a:b])

    _run_spans(work, _row_spans(height, width))
    return dist, index


def _suggest_bins(dist, vmin, vmax):
    """색 차이 지도를 256칸 번호(uint8, histogram_256 의 규칙)로 바꿉니다."""
    out = np.empty(dist.shape, dtype=np.uint8)

    def work(a, b):
        out[a:b] = _bin_index(dist[a:b], vmin, vmax)

    _run_spans(work, _row_spans(dist.shape[0], dist.shape[1]))
    return out


def _suggest_component_color(arr, labels, stats, k):
    """라벨 k 덩어리 픽셀의 채널별 아래쪽 중앙값(경계 상자 안에서 셉니다)."""
    x, y, w, h = (int(v) for v in stats[k, :4])
    hists = np.zeros((3, 256), dtype=np.int64)
    for a, b in _row_spans(h, w):
        sel = labels[y + a:y + b, x:x + w] == k
        px = arr[y + a:y + b, x:x + w][sel]
        for c in range(3):
            hists[c] += np.bincount(px[:, c], minlength=256)
    return tuple(_hist_lower_median(hists[c]) for c in range(3))


def _suggest_inside_distance(region):
    """bool 영역 안 픽셀마다 영역 밖(사진 밖 포함) 가장 가까운 픽셀까지의 유클리드 거리(float32, cv2 정확 거리 변환).

    cv2 의 거리 변환은 결과 배열의 메모리 정렬에 따라 소수 여섯째 자리쯤 값이 달라집니다(같은 PC 에서 확인). 그러면 깊이가
    같은 점 사이에서 고르는 점이 실행마다 바뀌므로, 결과 배열을 64바이트 정렬로 잡아 넘깁니다.
    """
    h, w = region.shape[0] + 2, region.shape[1] + 2
    pad = np.zeros((h, w), dtype=np.uint8)
    pad[1:-1, 1:-1] = region
    buf = np.empty(h * w * 4 + 64, dtype=np.uint8)
    off = (-buf.ctypes.data) % 64
    dst = buf[off:off + h * w * 4].view(np.float32).reshape(h, w)
    out = cv2.distanceTransform(pad, cv2.DIST_L2, cv2.DIST_MASK_PRECISE, dst=dst)
    return out[1:-1, 1:-1]


def _suggest_delta(colors_a, colors_b):
    """색 목록 둘 사이의 ΔE76 표((len a, len b), float64). 정수 색은 영상 픽셀과 같은 계산 길입니다."""
    la = _colors_to_lab32(np.asarray(colors_a, dtype=np.float64)).astype(np.float64)
    lb = _colors_to_lab32(np.asarray(colors_b, dtype=np.float64)).astype(np.float64)
    return np.sqrt(((la[:, None, :] - lb[None, :, :]) ** 2).sum(axis=2))


def _suggest_first_pixel(labels, stats, k):
    """라벨 k 덩어리의 래스터 순서 첫 픽셀 (y, x). 경계 상자 맨 윗줄에 반드시 있습니다."""
    x, y, w = (int(v) for v in stats[k, :3])
    return y, x + int(np.argmax(labels[y, x:x + w] == k))


def _suggest_largest(labels, stats):
    """가장 큰 덩어리의 라벨. 넓이가 같으면 래스터 순서 첫 픽셀이 앞인 덩어리(라벨 번호 차례에 기대지 않음)."""
    area = stats[1:, cv2.CC_STAT_AREA]
    ties = 1 + np.flatnonzero(area == area.max())
    if ties.size == 1:
        return int(ties[0])
    return int(min(ties, key=lambda k: _suggest_first_pixel(labels, stats, int(k))))


def _suggest_fail(out, code):
    out.update(ok=False, reason_code=code, reason=SUGGEST_FAIL_TEXT[code], points=[])
    return out


def _suggest_hull(mask):
    """bool 마스크의 볼록 껍질 넓이와 그 꼭짓점 사이 가장 먼 거리(최대 Feret). 픽셀을 한 변 1 인 정사각형으로 보아 바깥
    윤곽 픽셀의 네 모서리로 껍질을 만듭니다(ImageJ 의 Convex Hull·Feret 이 쓰는 픽셀 테두리 다각형과 같은 껍질)."""
    view = np.ascontiguousarray(mask).view(np.uint8)
    contours, _ = cv2.findContours(view, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return 0.0, 0.0
    px = np.concatenate([c[:, 0, :] for c in contours]).astype(np.int32)
    corners = np.concatenate([px, px + (1, 0), px + (0, 1), px + (1, 1)])
    hull = cv2.convexHull(corners)[:, 0, :].astype(np.float64)
    if hull.shape[0] < 3:
        return 0.0, 0.0
    x, y = hull[:, 0], hull[:, 1]
    area = 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))
    d = np.sqrt(((hull[:, None, :] - hull[None, :, :]) ** 2).sum(axis=2))
    return area, float(d.max())


def _suggest_distance_to(region):
    """픽셀마다 bool 영역 region 의 가장 가까운 픽셀까지의 유클리드 거리(float32, cv2 정확 거리 변환). 사진 밖은 영역이
    아닌 것으로 봅니다. 결과 배열은 _suggest_inside_distance 처럼 64바이트 정렬로 잡습니다."""
    h, w = region.shape[0] + 2, region.shape[1] + 2
    pad = np.ones((h, w), dtype=np.uint8)
    pad[1:-1, 1:-1] = ~region
    buf = np.empty(h * w * 4 + 64, dtype=np.uint8)
    off = (-buf.ctypes.data) % 64
    dst = buf[off:off + h * w * 4].view(np.float32).reshape(h, w)
    out = cv2.distanceTransform(pad, cv2.DIST_L2, cv2.DIST_MASK_PRECISE, dst=dst)
    return out[1:-1, 1:-1]


def _suggest_peel(arr, colors, max_backgrounds, out, total):
    """규칙 (1)·(2): colors 에서 시작해 물체의 가장 큰 덩어리가 사진의 LARGE_OBJECT_SHARE 이상이면 그 색을 배경으로 더하고
    되풀이합니다. 돌려주는 값: 상태 dict 또는 None(실패. out 에 까닭을 적음)."""
    from .pipeline import LARGE_OBJECT_SHARE

    colors = list(colors)
    while True:
        dist, index = _suggest_distance(arr, colors)
        counts, vmin, vmax = histogram_256(dist)
        if vmax == vmin:
            # 처음부터 한 색이면 임계값을 정할 수 없음. 배경색을 더한 뒤 한 색이 되었으면 배경 말고 남은 물체가 없음.
            out["background_colors"] = [list(c) for c in colors]
            out["n_backgrounds"] = len(colors)
            if len(colors) > 1:
                out["n_candidates"] = 0
                _suggest_fail(out, "few_objects")
                return None
            _suggest_fail(out, "uniform")
            return None
        t = int(_ij_get_threshold("otsu", counts))
        threshold = float(_bin_to_value(t, vmin, vmax))
        bins = _suggest_bins(dist, vmin, vmax)
        del dist
        mask = bins > t
        count, labels, stats = _components(mask, 8)
        del mask
        if count > 1:
            big = _suggest_largest(labels, stats)
            share = float(stats[big, cv2.CC_STAT_AREA]) / total
        else:
            big, share = 0, 0.0
        out["steps"].append({"threshold": threshold, "threshold_bin": t, "largest_share": share})
        if big and share >= LARGE_OBJECT_SHARE and len(colors) < max_backgrounds:
            colors.append(_suggest_component_color(arr, labels, stats, big))
            del labels, bins, index
            continue
        out["background_colors"] = [list(c) for c in colors]
        out["n_backgrounds"] = len(colors)
        out["threshold"] = threshold
        out["threshold_bin"] = t
        return {"colors": colors, "threshold": threshold, "t": t, "bins": bins, "index": index, "labels": labels,
                "stats": stats}


def _suggest_fill_object_holes(form, obj):
    """꼴 form(bool)의 구멍(fill_holes 와 같은 4-연결 배경 조각) 가운데 과반이 물체 픽셀(obj 참)이고 넓이가 꼴보다 작은 것을
    메운 꼴. 메울 구멍이 없으면 form 그대로(같은 배열)를 돌려줍니다(재수정 3.2, 독립 재확인 R113-N3). 꼴보다 큰 구멍은 그
    꼴이 다른 물체를 둘러싼 고리(다시 찾기에서 고른 낟알 둘레의 흐린 띠·그림자)라 메우지 않습니다. 새 수는 없습니다('과반'
    과 넓이 견줌만)."""
    holes = fill_holes(form) & ~form
    if not holes.any():
        return form
    count, labels, stats = _components(holes, 4)
    n_obj = np.bincount(labels[holes & obj], minlength=count)
    area = stats[:, cv2.CC_STAT_AREA]
    keep = (2 * n_obj > area) & (area < int(np.count_nonzero(form)))
    keep[0] = False
    if not keep.any():
        return form
    return form | keep[labels]


def _suggest_hull_mask(mask):
    """bool 마스크의 볼록 껍질을 채운 bool 마스크(같은 크기, 픽셀 자리를 점으로 본 껍질. 껍질 위 픽셀 포함)."""
    pts = cv2.findNonZero(np.ascontiguousarray(mask).view(np.uint8))
    out = np.zeros(mask.shape, np.uint8)
    if pts is not None:
        cv2.fillConvexPoly(out, cv2.convexHull(pts), 1)
    return out.astype(bool)


def _suggest_candidates(arr, labels, stats, bins, t, threshold, known):
    """규칙 (3): 낟알 후보(구멍을 메우지 않은 덩어리 가운데 테두리에 닿지 않고 기준 크기 이상이며 속이 있는 것)마다
    속 색·점 자리·제 색 꼴의 넓이·충실도·Feret·품음을 셉니다. known 은 제 색 꼴을 가를 때 견줄 색(배경색들 등)입니다.
    돌려주는 값: 후보 dict 목록(라벨 번호 차례)."""
    from .pipeline import MANY_SMALL_RATIO, MANY_SMALL_REF_RANK

    height, width = arr.shape[:2]
    border = _touches_border(stats, height, width)
    ids = np.flatnonzero(~border)
    ids = ids[ids > 0]
    areas = stats[ids, cv2.CC_STAT_AREA].astype(np.int64)
    if ids.size >= MANY_SMALL_REF_RANK:
        limit = MANY_SMALL_RATIO * float(np.sort(areas)[::-1][MANY_SMALL_REF_RANK - 1])
        ref = ids[areas >= limit]
    else:
        limit = 0.0
        ref = ids
    known = [tuple(int(v) for v in c) for c in known]
    out = []
    for k in ref:
        x, y, w, h, area = (int(v) for v in stats[k])
        if area < _SUGGEST_MIN_INNER_AREA or w < _SUGGEST_MIN_INNER_SIDE or h < _SUGGEST_MIN_INNER_SIDE:
            continue
        sub = labels[y:y + h, x:x + w] == k
        inside = _suggest_inside_distance(sub)
        inner = inside > _SUGGEST_INNER_CUT
        if not inner.any():
            continue
        box = arr[y:y + h, x:x + w]
        color = tuple(int(v) for v in _lower_median(box[inner]))
        deep = int(np.argmax(inside))
        yy, xx = divmod(deep, w)
        filled = fill_holes(sub)
        delta = _suggest_delta(box.reshape(-1, 3), known + [color]).reshape(h, w, -1)
        # 제 색 꼴: 메운 덩어리 안에서 가장 가까운 색이 이 후보의 속 색인 픽셀(표본색 분류 5.1 과 같은 가장 가까운 색 규칙)
        own = (np.argmin(delta, axis=2) == len(known)) & filled
        # 품은 조각: 속 색과 T 이상 다르면서 물체인 픽셀이 기준 크기 이상·속 있는 덩어리를 이룸
        other = filled & (delta[:, :, -1] >= threshold) & (bins[y:y + h, x:x + w] > t)
        pieces = []
        n_other, other_labels, other_stats = _components(other, 8)
        for j in range(1, n_other):
            if int(other_stats[j, cv2.CC_STAT_AREA]) < max(limit, _SUGGEST_MIN_INNER_AREA):
                continue
            ox, oy, ow, oh = (int(v) for v in other_stats[j, :4])
            if (_suggest_inside_distance(other_labels[oy:oy + oh, ox:ox + ow] == j) > _SUGGEST_INNER_CUT).any():
                pieces.append(j)
        # 판(카드): 조각을 둘 이상 품음(낟알 여럿을 얹은 카드). 조각이 하나면 두 색 물체(반점·병반·눈이 있는 낟알)로 보아
        # 그 조각까지 모양 꼴에 넣습니다(재수정 3.1, 독립 검증 V3a-R11-3-E1)
        container = len(pieces) >= 2
        form = (own | (other_labels == pieces[0])) if len(pieces) == 1 else own
        del delta, other, other_labels
        # 재수정 3.2(독립 재확인 R113-N3): 꼴의 구멍 가운데 과반이 물체 픽셀(배경색들과 T 넘게 다름)인 것은 꼴에 넣습니다.
        # 조각 기준보다 작은 반점·점이 둘 이상인 낟알은 반점마다 구멍이 남아 충실도가 낮아졌습니다. 글자 'O' 의 속처럼
        # 배경색이 보이는 구멍은 물체 픽셀이 과반이 아니라 그대로 둡니다
        form = _suggest_fill_object_holes(form, bins[y:y + h, x:x + w] > t)
        # 모양을 볼 꼴: 제 색 꼴의 속(경계에서 3 px 넘게 안쪽)에서 3 px 안의 픽셀(폭 7 px 아래 가는 부분을 뗌)
        own_inside = _suggest_inside_distance(own)
        form_inside = own_inside if form is own else _suggest_inside_distance(form)
        core = form_inside > _SUGGEST_INNER_CUT
        if core.any():
            shape = form & (_suggest_distance_to(core) <= _SUGGEST_INNER_CUT)
        else:
            shape = np.zeros_like(own)
        n_shape = int(shape.sum())
        hull_area, feret = _suggest_hull(shape) if n_shape else (0.0, 0.0)
        # 점 자리: 덩어리의 가장 깊은 점(S2 와 같음). 제 색 꼴의 가장 깊은 점이 덩어리의 구멍 안이면(가운데가 임계값
        # 아래인 고리 꼴 낟알) 그 점
        d2 = int(np.argmax(own_inside))
        y2, x2 = divmod(d2, w)
        if float(own_inside.flat[d2]) > _SUGGEST_INNER_CUT and not sub[y2, x2]:
            yy, xx = y2, x2
        out.append({"color": color, "x": x + xx, "y": y + yy, "area": n_shape, "feret": feret,
                    "solidity": (n_shape / hull_area) if hull_area > 0 else 0.0, "container": container,
                    "n_pieces": len(pieces), "box": (x, y, w, h), "filled": filled, "own": own})
    return out


def _suggest_clusters(cands, threshold, keep_containers=False):
    """규칙 (4): 후보 색 무리. 남은 후보의 채널별 아래쪽 중앙값 G 와 ΔE T × SUGGEST_SIMILAR_FRACTION 미만인 후보를 한
    무리로 떼고 남은 것에서 되풀이합니다. 무리는 SUGGEST_MIN_CANDIDATES 개 이상, 최대 SUGGEST_MAX_GRAIN_COLORS 개.
    무리마다 낟알다움(Phase 10 규칙)을 셉니다. 돌려주는 값: (무리 목록, 첫 시도의 (G, 닮은 후보 수) 또는 None)."""
    from .pipeline import (OBJECT_MARK_MIN_MEDIAN_SOLIDITY, ODD_SHAPE_AREA_RATIO, ODD_SHAPE_SOLIDITY,
                           SHORT_PIECE_FERET_RATIO)

    rest = list(range(len(cands)))
    out = []
    first_try = None
    while rest and len(out) < SUGGEST_MAX_GRAIN_COLORS:
        cols = np.asarray([cands[i]["color"] for i in rest])
        grain = tuple(int(v) for v in _lower_median(cols))
        similar = _suggest_delta(cols, [grain])[:, 0] < SUGGEST_SIMILAR_FRACTION * threshold
        if first_try is None:
            # 모든 후보의 G 와 닮은 후보 수(규칙 S2 의 낟알 색·지킴 라와 같은 값). 무리가 없을 때 까닭으로 남깁니다
            first_try = (grain, int(similar.sum()))
        if int(similar.sum()) < SUGGEST_MIN_CANDIDATES:
            break
        members = [rest[j] for j in np.flatnonzero(similar)]
        rest = [rest[j] for j in np.flatnonzero(~similar)]
        ms = [cands[i] for i in members]
        # 품은 후보(카드·판)는 충실도 0 으로 셉니다(keep_containers 면 제 충실도. 판 벗기기를 되돌릴 때)
        sol = np.array([0.0 if c["container"] and not keep_containers else c["solidity"] for c in ms])
        area = np.array([c["area"] for c in ms], dtype=np.float64)
        feret = np.array([c["feret"] for c in ms], dtype=np.float64)
        med_area = float(np.median(area))
        med_feret = float(np.median(feret))
        clean = ((sol >= ODD_SHAPE_SOLIDITY) & (area <= ODD_SHAPE_AREA_RATIO * med_area)
                 & (feret >= SHORT_PIECE_FERET_RATIO * med_feret))
        out.append({"color": grain, "members": members, "n": len(members),
                    "solidity_median": float(np.median(sol)), "area_median": med_area, "feret_median": med_feret,
                    "clean_share": float(clean.mean()), "n_container": int(sum(c["container"] for c in ms)),
                    "grainlike": bool(float(np.median(sol)) >= OBJECT_MARK_MIN_MEDIAN_SOLIDITY)})
    return out, first_try


def _suggest_cluster_view(cl, stage):
    return {"color": list(cl["color"]), "n": cl["n"], "solidity_median": cl["solidity_median"],
            "area_median_px": cl["area_median"], "feret_median_px": cl["feret_median"],
            "clean_share": cl["clean_share"], "n_container": cl["n_container"], "grainlike": cl["grainlike"],
            "stage": stage}


def _suggest_grain_point(arr, cands, cl, bg_colors, threshold):
    """무리 cl 의 낟알 점: 무리 후보의 점 가운데 지름 SAMPLE_DIAMETER px 표본색이 모든 배경색과 ΔE threshold 이상 떨어진
    것(지킴 나)에서 표본색이 무리 색 G 와 가장 가까운 점(같으면 (y, x)가 앞). 없으면 None."""
    from .recipes import SAMPLE_DIAMETER

    members = cl["members"]
    samples = np.array([sample_color(arr, cands[i]["x"], cands[i]["y"], diameter=SAMPLE_DIAMETER) for i in members],
                       dtype=np.int64)
    to_bg = _suggest_delta(samples, bg_colors).min(axis=1)
    to_grain = _suggest_delta(samples, [cl["color"]])[:, 0]
    ok = to_bg >= threshold
    if not ok.any():
        return None
    j = int(min(np.flatnonzero(ok), key=lambda j: (float(to_grain[j]), cands[members[j]]["y"],
                                                     cands[members[j]]["x"])))
    i = members[j]
    return {"x": int(cands[i]["x"]), "y": int(cands[i]["y"]), "rgb": [int(v) for v in samples[j]],
            "color": cl["color"]}


def _suggest_grain_mask(arr, bg_rgbs, grain_rgbs):
    """표본(배경 점·낟알 점의 표본색)으로 가장 가까운 색 분류(5.1)를 하고 구멍을 메운 낟알 마스크(bool)."""
    labels, _ = classify_by_samples(arr, {SUGGEST_BACKGROUND: [tuple(c) for c in bg_rgbs],
                                          SUGGEST_GRAIN: [tuple(c) for c in grain_rgbs]})
    mask = fill_holes(labels == 1)
    del labels
    return mask


def _suggest_covered(mask, cands, members):
    """members 후보 가운데 mask(낟알 마스크)가 구멍을 메운 덩어리 넓이의 절반 이상을 덮는 후보 수."""
    covered = 0
    for i in members:
        x, y, w, h = cands[i]["box"]
        f = cands[i]["filled"]
        covered += 2 * int(np.count_nonzero(mask[y:y + h, x:x + w] & f)) >= int(np.count_nonzero(f))
    return covered


def _suggest_new_objects(arr, bg_rgbs, grain_rgbs, mask, min_area):
    """grain_rgbs 로 분류해 구멍을 메운 낟알 마스크의 8-연결 덩어리 가운데 mask(지금 낟알 마스크)와 겹치지 않고 넓이가
    min_area 이상인 것의 수(재수정 3.2, R113-N4. 새 수 없음)."""
    more = _suggest_grain_mask(arr, bg_rgbs, grain_rgbs)
    count, labels, stats = _components(more, 8)
    del more
    if count <= 1:
        return 0
    touched = np.zeros(count, dtype=bool)
    touched[np.unique(labels[mask])] = True
    keep = ~touched & (stats[:, cv2.CC_STAT_AREA] >= int(min_area))
    keep[0] = False
    return int(keep.sum())


def _suggest_largest_share(mask):
    """마스크의 가장 큰 덩어리가 사진에서 차지하는 몫(large_object 알림의 몫과 같은 셈)."""
    count, _, stats = _components(mask, 8)
    if count <= 1:
        return 0.0
    return float(stats[1:, cv2.CC_STAT_AREA].max()) / float(mask.size)


def _suggest_blob_mask(shape, cands, which=None, key="filled"):
    """후보(들)의 구멍을 메운 덩어리(key='own' 이면 제 색 꼴)를 합친 bool 마스크. which 는 후보 번호 목록(없으면 모두)."""
    mask = np.zeros(shape, dtype=bool)
    for i in (range(len(cands)) if which is None else which):
        x, y, w, h = cands[i]["box"]
        mask[y:y + h, x:x + w] |= cands[i][key]
    return mask


def _suggest_near(mask):
    """bool 마스크를 _SUGGEST_INNER_CUT px 안까지 넓힌 마스크(정수 거리 √9 까지의 원판으로 팽창. 거리 변환 대신 써서 큰
    사진에서도 uint8 한 장 크기만 더 씀)."""
    r = SUGGEST_INNER_PX
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    disk = ((yy * yy + xx * xx) <= _SUGGEST_INNER_CUT ** 2).astype(np.uint8)
    return cv2.dilate(mask.astype(np.uint8), disk).astype(bool)


def _suggest_attached(mask, own_mask, cands, members, shape=False, tip=False):
    """무리 후보가 mask(고른 낟알 무리 후보의 메운 덩어리)에 붙었는지 봅니다. own_mask 는 고른 무리 후보의 제 색 꼴을 합친
    마스크입니다. 돌려주는 값: (닿는 후보 수, 한 물체 안인 후보 수, 몸통을 감싸는 후보 수(shape 또는 tip 일 때만 셈, 아니면 0),
    몸통의 다른 색 끝인 후보 수(tip 일 때만 셈, 아니면 0)).

    닿음 = 후보의 메운 덩어리에서 _SUGGEST_INNER_CUT px 안에 고른 덩어리가 있음(두 색 경계의 흐린 띠는 어느 임계값에서도
    물체가 아닐 수 있어 맞닿은 두 부분이 몇 px 떨어져 보임. 다시 찾기의 덩어리가 고른 낟알을 둘러싸 메워진 꼴(눈이 낟알
    가장자리에 있는 콩)은 겹침). 재수정 3.1(독립 검증 V3a-R11-3-E6).
    한 물체 안 = 닿은 후보의 제 색 꼴(_suggest_candidates 의 'own')과 그 후보에 닿은 고른 덩어리(8-연결)들 안의 고른 제 색
    꼴 가운데 넓이가 작은 쪽의 픽셀 과반이 큰 쪽의 볼록 껍질(덩어리마다) 안에 듦. 메운 덩어리·모양 꼴은 쓰지 않습니다:
    첫 임계값에서 그림자까지 한 덩어리가 되거나(덩어리) 그림자가 하나뿐인 품은 조각으로 꼴에 들면(모양 꼴) 그림자도 껍질
    안이 되기 때문입니다. 낟알의 눈·반점·병반·심복백은 낟알 윤곽 안에 있고, 크림색 콩 몸통을 다시 찾기로 찾았으면 고른
    눈이 몸통 껍질 안에 듭니다. 낟알 한쪽에 붙은 그림자는 낟알 껍질 밖에 있어 한 물체가 아닙니다(재수정 3.2, 독립 재확인
    R113-N1). 새 수는 없습니다(_SUGGEST_INNER_CUT 은 속 깊이 기준 3 px, '과반' 견줌).
    몸통을 감쌈(shape, 재수정 5차 C2) = 닿은 후보의 제 색 꼴의 볼록 껍질 안에서 그 꼴로부터 _SUGGEST_INNER_CUT(3 px) 넘게
    떨어진 픽셀(꼴의 깊은 오목한 곳) 가운데 닿은 고른 제 색 꼴(몸통)인 픽셀이 몸통이 아닌 픽셀보다 많음(과반). 낟알 옆에 붙은
    그림자는 몸통 둘레를 따라 휜 초승달 꼴이라 그 오목한 곳을 몸통이 채웁니다. 나란히 놓인 다른 낟알·낟알 끝은 제 꼴이
    볼록해 껍질과 꼴의 틈이 픽셀 계단(3 px 안)뿐입니다. 새 수는 없습니다(3 px, '과반').
    다른 색 끝(tip, 재수정 5차 C3) = 몸통을 감싸지 않고 _suggest_tip_like 가 참."""
    height, width = mask.shape
    _, lab, stats = _components(mask, 8)
    hulls = {}

    def hull_of(k):
        if k not in hulls:
            x, y, w, h = (int(v) for v in stats[k, :4])
            hulls[k] = (x, y, w, h, _suggest_hull_mask((lab[y:y + h, x:x + w] == k) & own_mask[y:y + h, x:x + w]))
        return hulls[k]

    r = SUGGEST_INNER_PX
    touch = inside = wraps = tips = 0
    for i in members:
        x, y, w, h = cands[i]["box"]
        f = cands[i]["filled"]
        y0, y1, x0, x1 = max(0, y - r), min(height, y + h + r), max(0, x - r), min(width, x + w + r)
        blob = np.zeros((y1 - y0, x1 - x0), dtype=bool)
        blob[y - y0:y - y0 + h, x - x0:x - x0 + w] = f
        near = _suggest_distance_to(blob) <= _SUGGEST_INNER_CUT
        ks = np.unique(lab[y0:y1, x0:x1][near & mask[y0:y1, x0:x1]])
        ks = [int(k) for k in ks if k > 0]
        if not ks:
            continue
        touch += 1
        # 후보와 닿은 덩어리들을 함께 담는 창
        jx0, jy0 = min([x] + [int(stats[k, 0]) for k in ks]), min([y] + [int(stats[k, 1]) for k in ks])
        jx1 = max([x + w] + [int(stats[k, 0] + stats[k, 2]) for k in ks])
        jy1 = max([y + h] + [int(stats[k, 1] + stats[k, 3]) for k in ks])
        part = np.zeros((jy1 - jy0, jx1 - jx0), dtype=bool)
        part[y - jy0:y - jy0 + h, x - jx0:x - jx0 + w] = cands[i]["own"]
        chosen = np.isin(lab[jy0:jy1, jx0:jx1], ks) & own_mask[jy0:jy1, jx0:jx1]
        area_p = int(np.count_nonzero(part))
        area_c = int(np.count_nonzero(chosen))
        if area_p <= area_c:
            hull = np.zeros_like(part)
            for k in ks:
                kx, ky, kw, kh, hm = hull_of(k)
                hull[ky - jy0:ky - jy0 + kh, kx - jx0:kx - jx0 + kw] |= hm
            inside += 2 * int(np.count_nonzero(part & hull)) > area_p
        else:
            inside += 2 * int(np.count_nonzero(chosen & _suggest_hull_mask(part))) > area_c
        if shape or tip:
            deep = _suggest_hull_mask(part) & (_suggest_distance_to(part) > _SUGGEST_INNER_CUT)
            wrap = int(np.count_nonzero(deep & chosen)) > int(np.count_nonzero(deep & ~chosen))
            wraps += wrap
            if tip and not wrap:
                tips += _suggest_tip_like(part, chosen)
    return touch, inside, wraps, tips


def _suggest_tip_like(part, body):
    """닿은 후보의 제 색 꼴(part)이 고른 낟알 몸통(body: 닿은 고른 덩어리 안의 고른 제 색 꼴)의 다른 색 끝인지(재수정 5차 C3,
    독립 재확인 R1132-N1·R114-N2). 부르는 쪽(_suggest_attached)이 part 가 몸통을 감싸지 않음을 먼저 봅니다. 모두 맞으면 끝입니다.
    (가) 합친 꼴이 더 낟알다움: part 와 body 를 합쳐 구멍을 메운 꼴의 충실도가 body(구멍을 메움) 홀로의 충실도보다 큼(충실도는
        후보와 같은 셈, _suggest_shape_solidity). 한쪽 끝이 짙은 낟알의 끝은 몸통 껍질 밖에 붙지만 합치면 낟알 꼴이 온전해지고,
        나란히 붙은 다른 낟알은 합치면 사이가 오목해 충실도가 낮아집니다.
    (나) 긴 축 끝 너머: part 픽셀의 과반이 body 의 긴 축(픽셀 좌표의 2차 모멘트로 정한 주축) 위 투영 범위 밖. 끝은 몸통의 긴 축
        끝 너머에 있고, 그림자는 몸통 옆을 따라 붙어 투영이 몸통 범위 안에 듭니다.
    새 수는 없습니다('과반'·견줌만)."""
    if not part.any() or not body.any():
        return False
    if not _suggest_shape_solidity(fill_holes(part | body)) > _suggest_shape_solidity(fill_holes(body)):
        return False
    by, bx = np.nonzero(body)
    my, mx = by.mean(), bx.mean()
    w, v = np.linalg.eigh(np.cov(np.stack([bx - mx, by - my])))
    ax = v[:, int(np.argmax(w))]
    ub = (bx - mx) * ax[0] + (by - my) * ax[1]
    py, px = np.nonzero(part)
    up = (px - mx) * ax[0] + (py - my) * ax[1]
    return 2 * int(np.count_nonzero((up < ub.min()) | (up > ub.max()))) > int(py.size)


def _suggest_shape_solidity(form):
    """꼴의 충실도(_suggest_candidates 의 후보 충실도와 같은 셈): 모양을 볼 꼴(속(경계에서 _SUGGEST_INNER_CUT px 넘게 안쪽)에서
    _SUGGEST_INNER_CUT px 안의 픽셀)의 넓이 ÷ 그 볼록 껍질 넓이. 속이 없으면 0."""
    core = _suggest_inside_distance(form) > _SUGGEST_INNER_CUT
    if not core.any():
        return 0.0
    shape = form & (_suggest_distance_to(core) <= _SUGGEST_INNER_CUT)
    n_shape = int(shape.sum())
    hull_area = _suggest_hull(shape)[0] if n_shape else 0.0
    return (n_shape / hull_area) if hull_area > 0 else 0.0


def _suggest_shadow_like(color, backgrounds, threshold):
    """그림자 색인지(재수정 5차 C2 의 (ㄷ), 독립 재확인 R1132-N1): ΔE76 으로 가장 가까운 배경색(같으면 앞 번호)보다 L* 가 낮고 그
    배경색과의 a*b* 거리가 threshold × SUGGEST_SIMILAR_FRACTION 미만(같은 색조·채도로 더 어두움). threshold 는 첫 임계값입니다.
    흑미(붉은 보라빛)·짙은 갈색 낟알 끝은 회색 종이보다 어두워도 a*b* 가 달라 그림자가 아닙니다. 새 수는 없습니다."""
    lab = _colors_to_lab32(np.asarray([color] + [list(b) for b in backgrounds], dtype=np.float64)).astype(np.float64)
    j = int(np.argmin(_suggest_delta([color], backgrounds)[0]))
    c, b = lab[0], lab[1 + j]
    return bool(c[0] < b[0] and math.hypot(c[1] - b[1], c[2] - b[2]) < SUGGEST_SIMILAR_FRACTION * threshold)


def _suggest_object_components(binary, chunk_rows=None):
    """다시 찾기 단계의 연결 성분(8-연결). _components(binary, 8) 과 견줘 넓이가 _SUGGEST_MIN_INNER_AREA 미만인 성분 일부를
    뺄 뿐, 나머지 성분은 같은 차례·같은 통계·같은 픽셀입니다(재수정 5차 C1: 9900 × 14000 사진에서 잡음 조각 수백만 개를
    세느라 최대 메모리가 약 5 GB 가 됐음). binary 를 그 자리에서 고칩니다(지운 조각이 False 가 됨. 부르는 쪽은 임시 배열을 넘김).
    줄 묶음마다 성분을 세어, 묶음의 위·아래 줄(영상 끝이 아닌 것)에 닿지 않아 묶음 안에서 끝나는 성분 가운데 넓이가
    _SUGGEST_MIN_INNER_AREA 미만인 것을 지웁니다. 묶음 경계에 걸려 남은 조각을 위해 묶음을 반 묶음 옮겨 한 번 더 한 뒤 전체를
    셉니다. 그런 성분은 낟알 후보가 될 수 없고(_suggest_candidates 가 넓이로 건너뜀), 후보의 '기준 크기'(10 번째로 큰 넓이 ×
    MANY_SMALL_RATIO)는 그 10 번째가 이 넓이 이상이면 지우기 앞뒤로 같고, 미만이면 지우기 앞뒤 모두 이 넓이 × MANY_SMALL_RATIO
    아래(또는 0)라 이 넓이 이상 성분을 모두 들이므로 후보·점·결과가 같습니다(공개 전 점검 F12). 성분 번호는 영상을 정해진
    차례(2 × 2 칸 묶음의 줄 차례)로 훑어 성분을 처음 만나는 차례라, 다른 성분을 지워도 남은 성분의 차례는 같습니다.
    새 수는 없습니다(_SUGGEST_MIN_INNER_AREA, 기존 줄 묶음 _row_spans 와 그 절반)."""
    height, width = binary.shape
    clean = binary if binary.dtype == bool and binary.flags.c_contiguous else np.array(binary, dtype=bool, order="C")

    def work(a, b):
        _, lab, st, _ = cv2.connectedComponentsWithStats(clean[a:b].view(np.uint8), connectivity=8, ltype=cv2.CV_32S)
        top = st[:, cv2.CC_STAT_TOP]
        bottom = top + st[:, cv2.CC_STAT_HEIGHT]
        small = st[:, cv2.CC_STAT_AREA] < _SUGGEST_MIN_INNER_AREA
        if a > 0:
            small &= top > 0
        if b < height:
            small &= bottom < b - a
        small[0] = False
        if small.any():
            clean[a:b][small[lab]] = False

    spans = _row_spans(height, width, chunk_rows)
    _run_spans(work, spans)
    half = (spans[0][1] - spans[0][0]) // 2
    if half > 0 and len(spans) > 1:
        _run_spans(work, [(0, half)] + [(a + half, min(b + half, height)) for a, b in spans if a + half < height])
    return _components(clean, 8)


def _suggest_same_objects(cl, cands, earlier, threshold):
    """다시 찾기 둘째 번부터, 무리 cl(후보 목록 cands)이 앞 번 다시 찾기의 무리와 같은 물체를 다시 찾은 것인지(공개 전 점검
    F15). earlier 는 앞 번 무리와 그 후보 목록 [(무리, 후보 목록)], threshold 는 이번 번의 임계값 T2 입니다. 앞 번 무리
    하나와 색(G)이 ΔE T2 안이고(이미 고른 낟알 무리 색과 같은 색으로 보는 기준과 같음) cl 후보의 과반의 점이 그 무리의
    후보 덩어리(구멍을 메움) 안이면 그 앞 번 무리를, 아니면 None 을 돌려줍니다. 새 수는 없습니다(T2, '과반')."""
    for prev, pcs in earlier:
        if not float(_suggest_delta([cl["color"]], [prev["color"]])[0, 0]) < threshold:
            continue
        hit = 0
        for i in cl["members"]:
            x, y = cands[i]["x"], cands[i]["y"]
            for j in prev["members"]:
                bx, by, bw, bh = pcs[j]["box"]
                if bx <= x < bx + bw and by <= y < by + bh and pcs[j]["filled"][y - by, x - bx]:
                    hit += 1
                    break
        if 2 * hit > cl["n"]:
            return prev
    return None


def _suggest_add_ok(arr, point, cl_blob, all_blob, bg_rgbs, grain_points, state):
    """덧붙일 낟알 점이 쓸모 있고 해가 없는지(재수정 3.1, 독립 검증 V3a-R11-3-E4·V3b-F1). 지금까지 고른 표본(배경 점·
    낟알 점의 표본색)으로 분류한 낟알 마스크(구멍을 메움)와 이 점을 더한 마스크를 견줍니다.
    (1) 얻음 = 새로 낟알이 되는 픽셀 가운데 이 무리 후보의 덩어리 안 픽셀 수, 해 = 새로 낟알이 되는 픽셀 가운데 어느 후보
    덩어리에서도 _SUGGEST_INNER_CUT px 넘게 떨어진 픽셀 수(종이·여백 경계의 조각, 배경 잡티. 덩어리 바로 둘레의 번짐 띠는
    낟알 가장자리라 해로 세지 않음: all_blob 은 그만큼 넓힌 마스크). 얻음이 해보다 커야 더합니다. 점이 없어도 무리의
    낟알이 이미 잡히면(테두리 색으로 둘러싸여 구멍 메우기로 채워짐 등) 얻음이 작습니다.
    (2) 이 점을 더해도 큰 물체(가장 큰 덩어리가 사진의 LARGE_OBJECT_SHARE 이상)가 새로 생기지 않아야 합니다.
    state 는 지금 표본의 마스크와 그 가장 큰 덩어리 몫을 담는 dict(처음 볼 때 셈, 더하면 바꿈).
    돌려주는 값: None(더함) 또는 까닭 code('not_needed' | 'large_object')."""
    from .pipeline import LARGE_OBJECT_SHARE

    grains = [g["rgb"] for g in grain_points]
    if state.get("mask") is None:
        state["mask"] = _suggest_grain_mask(arr, bg_rgbs, grains)
        state["share"] = _suggest_largest_share(state["mask"])
    after = _suggest_grain_mask(arr, bg_rgbs, grains + [point["rgb"]])
    new = after & ~state["mask"]
    gain = int(np.count_nonzero(new & cl_blob))
    harm = int(np.count_nonzero(new & ~all_blob))
    del new
    point["gain_px"], point["harm_px"] = gain, harm
    if not gain > harm:
        return "not_needed"
    share = _suggest_largest_share(after)
    if state["share"] < LARGE_OBJECT_SHARE and share >= LARGE_OBJECT_SHARE:
        return "large_object"
    state["mask"], state["share"] = after, share
    return None


def suggest_samples(rgb, max_backgrounds=SUGGEST_MAX_BACKGROUNDS):
    """표본 자동 제안(Phase 11 규칙 S3, docs/SPEC.md 5.7). 영상만 보고 표본색 분류에 쓸 점을 고릅니다.

    rgb: (H, W, 3) uint8 영상(원본 해상도). 바꾸지 않습니다. max_backgrounds: 배경색 최대 수(1~3, 기본 3).
    규칙은 SUGGEST_DEFINITION 에 있습니다. 순수 함수이고 같은 영상이면 같은 점을 냅니다(스레드 수·메모리 자리와
    상관없음. 같은 PC 에서 확인).
    실패해도 예외를 던지지 않고 'ok' 가 거짓인 dict 를 돌려줍니다(영상 꼴이 틀리면 다른 함수처럼 ValueError·TypeError).

    재수정 3차(독립 검증 V11a-P11V-E1·E2): 규칙 S2 는 후보의 다수 색을 낟알 색으로 보아 글자 조각·카드·티끌·겉겨가
    낟알보다 많으면 점을 그 위에 놓았고, 낟알 색이 둘 이상이면 한 색에만 점을 놓았습니다. S3 은 후보를 색 무리로 나눠
    무리마다 낟알다움(Phase 10 의 충실도·크기 규칙)을 보고 낟알 무리를 고르며, 지금까지 고른 표본으로는 배경으로 갈 색의
    낟알 무리마다 점을 더 찍습니다. 배경 점과 한 색 사진의 낟알 점은 S2 와 같은 자리입니다.

    재수정 3.1(독립 검증 V3a-R11-3-E1~E6·V3b-F1): 조각 하나만 품은 후보(반점·병반·눈이 있는 낟알)를 판으로 벗기지 않고,
    크기 견주기를 길이·폭 양쪽으로 하며, 덧붙일 낟알 점은 '지금 표본으로는 배경으로 갈 색'이 아니라 '더하면 그 무리
    덩어리 안에서 얻는 픽셀이 후보 덩어리 밖에서 해치는 픽셀보다 많음'으로 고릅니다. 점 없이 빠지는 낟알다운 무리는
    'lost' 로 알립니다(SUGGEST_DEFINITION (10)).

    돌려주는 값: dict
        'ok'                : 점을 골랐는지(bool)
        'rule'              : 규칙 판 SUGGEST_RULE('S3')
        'reason_code', 'reason' : 실패 까닭 code(SUGGEST_FAIL_TEXT 의 키)와 글. 고르면 None
        'points'            : [{'category': '배경'|'낟알', 'role', 'x', 'y', 'rgb': [R, G, B]}]. 배경 점이 배경색 차례로
                              먼저(역할 '배경 1'·'배경 2'·'배경 3', 찾은 차례 번호), 낟알 점이 끝(하나면 '낟알', 둘
                              이상이면 '낟알 1'·'낟알 2'·'낟알 3'). 실패면 [].
                              rgb 는 sample_color(rgb, x, y, SAMPLE_DIAMETER) 그대로(화면 스포이트와 같은 값)
        'n_backgrounds'     : 배경색 수(정하기 전에 실패하면 0)
        'start_color'       : 시작 배경색(가장 흔한 색) [R, G, B] 또는 None(빈 영상)
        'background_colors' : 배경색 목록 [[R, G, B], ...](벗기기 차례)
        'boards'            : 판(낟알을 얹은 카드 등)으로 보아 배경으로 더한 색 목록(없으면 [])
        'threshold'         : 마지막 임계값 T(ΔE76, 256칸의 (t + 1)번 칸 아래쪽 경계) 또는 None
        'threshold_bin'     : 그 칸 번호 t 또는 None
        'steps'             : 벗기기 단계마다 {'threshold', 'threshold_bin', 'largest_share'}(가장 큰 덩어리 몫)
        'grain_color'       : 첫 낟알 무리의 색 G [R, G, B](무리가 없어 실패하면 모든 후보의 G) 또는 None
        'grain_colors'      : 낟알 점마다 그 무리의 색 G(점 차례) 목록
        'n_candidates'      : 낟알 후보 수(속이 있는 기준 물체) 또는 None
        'n_similar'         : 첫 낟알 무리의 후보 수(무리가 없어 실패하면 모든 후보의 G 와 닮은 후보 수) 또는 None
        'clusters'          : 색 무리마다 {'color', 'n', 'solidity_median', 'area_median_px', 'feret_median_px',
                              'clean_share', 'n_container', 'grainlike', 'stage'(1 = 첫 임계값, 2 = 다시 찾기)}
        'second_threshold'  : 다시 찾기의 임계값 T2(했으면) 또는 None
        'dropped'           : 고르지 않은 낟알 무리 점 [{'rgb', 'why'('not_needed' | 'large_object' | 'grain_point' |
                              'outside'), 'gain_px', 'harm_px'(덧붙임 판정을 한 것만: 얻는·해치는 픽셀 수)}].
                              'outside'(재수정 3.2): 고른 낟알에 붙었으나 한 물체 안이 아닌 무리(그림자 등). rgb 는 무리 색
        'lost'              : 점 없이 빠지는 낟알다운 무리 [{'color', 'n', 'n_covered'(낟알 마스크에 덮인 후보 수),
                              'feret_median_px', 'area_median_px'}](없으면 []). 점은 그대로이고 화면이 주의로 알립니다
        'image'             : {'height', 'width'}
        'definition'        : SUGGEST_DEFINITION
    """
    from .pipeline import SHORT_PIECE_FERET_RATIO
    from .recipes import SAMPLE_DIAMETER

    arr = _check_rgb_image(rgb)
    if isinstance(max_backgrounds, bool) or not isinstance(max_backgrounds, int) \
            or not 1 <= max_backgrounds <= SUGGEST_MAX_BACKGROUNDS:
        raise ValueError("max_backgrounds 는 1~%d 의 정수여야 합니다. 받은 값: %r"
                         % (SUGGEST_MAX_BACKGROUNDS, max_backgrounds))
    height, width = arr.shape[:2]
    out = {"ok": False, "rule": SUGGEST_RULE, "reason_code": None, "reason": None, "points": [],
           "n_backgrounds": 0, "start_color": None, "background_colors": [], "boards": [], "threshold": None,
           "threshold_bin": None, "steps": [], "grain_color": None, "grain_colors": [], "n_candidates": None,
           "n_similar": None, "clusters": [], "second_threshold": None, "dropped": [], "lost": [],
           "image": {"height": int(height), "width": int(width)}, "definition": SUGGEST_DEFINITION}
    if arr.size == 0:
        return _suggest_fail(out, "empty")
    total = float(height) * float(width)

    # (1) 시작 배경색, (2) 벗기기, (3) 후보, (4) 무리. (5) 판 색이면 배경으로 더하고 (2)부터 다시
    start = _suggest_mode_color(arr)
    colors = [start]
    out["start_color"] = list(start)
    before_boards = None
    while True:
        colors_in, n_steps, boards_in = list(colors), len(out["steps"]), list(out["boards"])
        state = _suggest_peel(arr, colors, max_backgrounds, out, total)
        if state is None:
            return out
        colors = state["colors"]
        threshold = state["threshold"]
        cands = _suggest_candidates(arr, state["labels"], state["stats"], state["bins"], state["t"], threshold,
                                    colors)
        del state["labels"]
        out["n_candidates"] = len(cands)
        clusters, first_try = _suggest_clusters(cands, threshold) if len(cands) >= SUGGEST_MIN_CANDIDATES \
            else ([], None)
        out["clusters"] = [_suggest_cluster_view(cl, 1) for cl in clusters]
        if before_boards is not None and clusters and not any(cl["grainlike"] for cl in clusters):
            # 재수정 3.2(독립 재확인 R113-N3): 판을 벗기고 남은 무리가 모두 낟알답지 않으면, 벗기기 전의 후보를 품은 후보도 제
            # 충실도로 다시 묶어 봅니다. 그때 낟알다운 무리가 있으면 판 벗기기를 되돌립니다. 큰 반점·병반이 둘인 낟알(반점
            # 하나하나가 품은 조각)이 판으로 보여 벗겨지고 반점만 남아 'not_grainlike' 가 됐습니다. 판 위의 낟알이면 벗긴 뒤
            # 낟알다운 무리가 남아 되돌리지 않습니다. 새 수는 없습니다
            b_colors, b_boards, b_steps, b_cands, b_threshold = before_boards
            again, again_first = _suggest_clusters(b_cands, b_threshold, keep_containers=True)
            if any(cl["grainlike"] for cl in again):
                del state
                out["boards"] = b_boards
                del out["steps"][b_steps:]
                state = _suggest_peel(arr, b_colors, max_backgrounds, out, total)
                colors, threshold, cands = state["colors"], state["threshold"], b_cands
                clusters, first_try = again, again_first
                out["n_candidates"] = len(cands)
                out["clusters"] = [_suggest_cluster_view(cl, 1) for cl in clusters]
                break
        if len(colors) < max_backgrounds:
            boards = [cl for cl in clusters if 2 * cl["n_container"] > cl["n"]]
            board = None
            if boards:
                board = boards[0]["color"]
            elif not clusters and cands and all(c["container"] for c in cands):
                board = tuple(int(v) for v in _lower_median(np.asarray([c["color"] for c in cands])))
            if board is not None:
                if before_boards is None and boards:
                    before_boards = (colors_in, boards_in, n_steps, cands, threshold)
                out["boards"].append(list(board))
                colors = list(colors) + [board]
                del state
                continue
        break
    if len(cands) < SUGGEST_MIN_CANDIDATES:
        return _suggest_fail(out, "few_objects")
    if not clusters:
        out["grain_color"] = list(first_try[0])
        out["n_similar"] = first_try[1]
        return _suggest_fail(out, "few_similar")
    grainlike = [cl for cl in clusters if cl["grainlike"]]
    if not grainlike:
        return _suggest_fail(out, "not_grainlike")
    # (6) 첫 낟알 무리: 무리 차례(후보가 많은 차례)로 첫 낟알다운 무리. 그 무리가 다른 낟알다운 무리에 견줘 짧은 조각
    # (Feret 중앙값 < SHORT_PIECE_FERET_RATIO × 그 무리 것)이고 그 무리의 깨끗한 몫이 더 크면 그 무리로 바꿉니다.
    first = grainlike[0]
    for cl in grainlike[1:]:
        if first["feret_median"] < SHORT_PIECE_FERET_RATIO * cl["feret_median"] \
                and cl["clean_share"] > first["clean_share"]:
            first = cl
    out["grain_color"] = list(first["color"])
    out["n_similar"] = first["n"]

    def comparable(cl):
        # 크기를 견줄 만함: 길이(Feret 중앙값)와 평균 폭(넓이 중앙값 ÷ Feret 중앙값) 어느 쪽에서도 한 무리가 다른 무리의
        # 짧은 조각(SHORT_PIECE_FERET_RATIO 배 미만)이 아님(재수정 3.1, 독립 검증 V3a-R11-3-E2: 둥근 스티커·바코드 막대)
        long_ = (cl["feret_median"], first["feret_median"])
        wide = (cl["area_median"] / max(cl["feret_median"], 1.0), first["area_median"] / max(first["feret_median"], 1.0))
        return (min(long_) >= SHORT_PIECE_FERET_RATIO * max(long_)
                and min(wide) >= SHORT_PIECE_FERET_RATIO * max(wide))

    # (8) 배경 점(낟알 점보다 먼저 정함. 덧붙일 낟알 점의 판정에 배경 점의 표본색을 씀)
    bins, index, t = state["bins"], state["index"], state["t"]
    points = []
    for i, color in enumerate(colors):
        region = (bins <= t) & (index == i)
        inside = _suggest_inside_distance(region)
        del region
        deep = int(np.argmax(inside))
        depth = float(inside.flat[deep])
        del inside
        if depth <= 0:
            return _suggest_fail(out, "background_point")
        y, x = divmod(deep, width)
        sample = sample_color(arr, x, y, diameter=SAMPLE_DIAMETER)
        if float(_suggest_delta([sample], [color])[0, 0]) >= threshold:
            return _suggest_fail(out, "background_point")
        points.append({"category": SUGGEST_BACKGROUND,
                       "role": SUGGEST_ROLE_START if i == 0 else SUGGEST_ROLE_ADDED % (i + 1),
                       "x": int(x), "y": int(y), "rgb": [int(v) for v in sample]})
    del state, bins, index
    bg_rgbs = [p["rgb"] for p in points]

    # (7) 낟알 점: 첫 무리, 그다음 크기를 견줄 만한 낟알다운 무리(무리 차례)
    grain_points = []
    add_state = {}
    gp = _suggest_grain_point(arr, cands, first, colors, threshold)
    if gp is None:
        return _suggest_fail(out, "grain_point")
    grain_points.append(gp)
    all_blob = None
    chosen = _suggest_blob_mask((height, width), cands, first["members"])
    chosen_own = _suggest_blob_mask((height, width), cands, first["members"], key="own")
    beside = set()

    def attachment(cl, cs):
        """(붙음, 부분): 붙음 = 제 색 꼴에 속(경계에서 3 px 넘게 안쪽)이 있고(까락처럼 가는 것은 아님) 후보 과반이 고른 낟알
        덩어리에 닿거나 겹침. 부분 = 그 가운데 후보 과반이 고른 낟알과 한 물체 안(_suggest_attached). 부분이면 두 색 낟알의
        다른 색 부분이라 크기·제 모양(초승달 꼴 등)을 보지 않고 덧붙임 판정으로 넘깁니다(재수정 3.1). 붙었으나 부분이 아니면
        (낟알 밖에 붙은 그림자 등) 크기를 견줄 만해도 점을 더하지 않고 '빠지는 무리' 로도 알리지 않습니다(재수정 3.2,
        독립 재확인 R113-N1)."""
        if cl["area_median"] <= 0:
            return False, False
        touch, inside, _, _ = _suggest_attached(chosen, chosen_own, cs, cl["members"])
        return 2 * touch > cl["n"], 2 * inside > cl["n"]

    def independent(cl, cs):
        """(ㄹ) 붙었으나 부분이 아닌 무리를 독립 낟알 무리로 볼지(재수정 5차 C2, 독립 재확인 R1132-N1): 무리 색이 그림자 색이
        아니고(_suggest_shadow_like, 첫 임계값), 낟알답고 크기를 견줄 만하고, 몸통을 감싸는 후보가 닿은 후보의 과반이 아님
        (_suggest_attached 의 shape. 딱 절반이면 독립 낟알 무리). 3 px 안으로 나란히 놓인 다른 색 품종 낟알입니다. 그림자 색이 배경과 색조가 조금 달라도
        (흰 바탕의 누런·푸른 그림자) 그림자는 몸통을 감싸는 초승달 꼴이라 들지 않습니다."""
        if not (cl["grainlike"] and comparable(cl)) or _suggest_shadow_like(cl["color"], colors, threshold):
            return False
        touch, _, wraps, _ = _suggest_attached(chosen, chosen_own, cs, cl["members"], shape=True)
        return not 2 * wraps > touch

    def tip_of(cl, cs):
        """(ㅁ) 붙었으나 부분이 아니고 독립 낟알 무리도 아닌 무리를 고른 낟알의 다른 색 끝으로 볼지(재수정 5차 C3, 독립 재확인
        R1132-N1·R114-N2): 무리 색이 그림자 색이 아니고, 무리 후보의 과반이 몸통을 감싸지 않는 다른 색 끝(_suggest_attached 의
        tip, _suggest_tip_like). 한쪽 끝이 짙은 낟알의 끝입니다. 크기는 보지 않습니다(끝은 몸통보다 짧음)."""
        if _suggest_shadow_like(cl["color"], colors, threshold):
            return False
        return 2 * _suggest_attached(chosen, chosen_own, cs, cl["members"], tip=True)[3] > cl["n"]

    def candidate_cluster(cl, cs):
        """덧붙임 판정으로 넘길 무리인지. 붙었으나 부분이 아닌 무리는 (ㄹ) 독립 낟알 무리(independent)거나 (ㅁ) 고른 낟알의
        다른 색 끝(tip_of)이면 넘기고, 아니면 (ㄷ) dropped('outside')에 적고 beside 에 넣습니다(점을 더하지 않고 '빠지는
        무리' 로도 알리지 않음. 3.2 와 같음)."""
        attached, part = attachment(cl, cs)
        if attached and not part:
            if independent(cl, cs) or tip_of(cl, cs):
                return True
            beside.add(id(cl))
            out["dropped"].append({"rgb": list(cl["color"]), "why": "outside"})
            return False
        return part or (cl["grainlike"] and (comparable(cl) or covered_now(cl, cs)))

    def covered_now(cl, cs):
        """지금 표본(배경 점·고른 낟알 점)으로 분류한 낟알 마스크가 무리 후보의 절반 이상에서 덩어리 넓이의 절반 이상을
        덮음(10 의 '빠지는 무리'가 아님). 그런 무리는 크기를 견줄 만하지 않아도 이미 결과의 물체이므로, 점은 그 물체를 더
        온전히 잴 뿐 새 물체를 들이지 않습니다. 덧붙임 판정(얻음 > 해침, 큰 물체)으로 넘깁니다(재수정 3.2, 독립 재확인
        R113-N4: 가는 현미와 둥근 적미가 섞이면 적미 점이 없어 적미 가장자리가 배경으로 갔음)."""
        if add_state.get("mask") is None:
            add_state["mask"] = _suggest_grain_mask(arr, bg_rgbs, [g["rgb"] for g in grain_points])
            add_state["share"] = _suggest_largest_share(add_state["mask"])
        return 2 * _suggest_covered(add_state["mask"], cs, cl["members"]) >= cl["n"]

    for cl in clusters:
        if cl is first or not candidate_cluster(cl, cands):
            continue
        gp = _suggest_grain_point(arr, cands, cl, colors, threshold)
        if gp is None:
            out["dropped"].append({"rgb": list(cl["color"]), "why": "grain_point"})
            continue
        if all_blob is None:
            all_blob = _suggest_near(_suggest_blob_mask((height, width), cands))
        why = _suggest_add_ok(arr, gp, _suggest_blob_mask((height, width), cands, cl["members"]), all_blob, bg_rgbs,
                              grain_points, add_state)
        if why is None:
            grain_points.append(gp)
            chosen |= _suggest_blob_mask((height, width), cands, cl["members"])
            chosen_own |= _suggest_blob_mask((height, width), cands, cl["members"], key="own")
        else:
            out["dropped"].append({"rgb": gp["rgb"], "why": why, "gain_px": gp["gain_px"], "harm_px": gp["harm_px"]})
    # (9) 다시 찾기: 알려진 색(배경색 + 고른 낟알 무리 색 + 첫 임계값의 다른 무리 색)까지의 거리로 임계값 T2 를 다시 정해,
    # 첫 임계값 아래에 들던 낟알 색(종이·여백 색에 가까운 백미 등)을 찾습니다. 더한 것이 있으면 한 번 더(낟알 점은 최대
    # SUGGEST_MAX_GRAIN_COLORS 개이므로 많아야 두 번).
    found = [tuple(g["color"]) for g in grain_points]
    other = [tuple(cl["color"]) for cl in clusters if tuple(cl["color"]) not in found]
    unpicked = [(cl, cands) for cl in grainlike if tuple(cl["color"]) not in found]
    # 공개 전 점검 F15: 다시 찾기가 두 번 돌면, 첫 번에 찾고 점을 더하지 않은 무리는 둘째 번의 거리에 그 색이 없어 같은
    # 물체로 다시 찾아집니다. 그런 무리(_suggest_same_objects)는 'clusters' 에 다시 적지 않고(점을 더하거나 lost 로 알리면 적음), 'lost' 에도
    # 앞 번의 같은 물체 무리를 이미 적었으면 다시 적지 않습니다. 판정(점 더하기)은 예전과 같이 둘째 번에도 합니다
    earlier = []        # 앞 번 다시 찾기의 무리와 그 후보 목록
    again = {}          # id(다시 찾은 무리) → id(앞 번의 같은 물체 무리)
    while len(grain_points) < SUGGEST_MAX_GRAIN_COLORS:
        dist, _ = _suggest_distance(arr, list(colors) + found + other)
        counts, vmin, vmax = histogram_256(dist)
        if vmax == vmin:
            break
        t2 = int(_ij_get_threshold("otsu", counts))
        threshold2 = float(_bin_to_value(t2, vmin, vmax))
        bins2 = _suggest_bins(dist, vmin, vmax)
        del dist
        _, labels2, stats2 = _suggest_object_components(bins2 > t2)
        cands2 = _suggest_candidates(arr, labels2, stats2, bins2, t2, threshold2, list(colors) + found + other)
        del labels2, bins2
        out["second_threshold"] = threshold2
        added = False
        all2 = None
        this = []
        for cl in _suggest_clusters(cands2, threshold2)[0]:
            same = _suggest_same_objects(cl, cands2, earlier, threshold2)
            if same is None:
                out["clusters"].append(_suggest_cluster_view(cl, 2))
            else:
                again[id(cl)] = again.get(id(same), id(same))
            this.append((cl, cands2))
            unpicked.append((cl, cands2))
            if len(grain_points) >= SUGGEST_MAX_GRAIN_COLORS or not candidate_cluster(cl, cands2):
                continue
            gp = _suggest_grain_point(arr, cands2, cl, colors, threshold2)
            # 이미 고른 낟알 무리 색과 T2 안이면 같은 색으로 봅니다
            if gp is None or float(_suggest_delta([gp["rgb"]], found).min()) < threshold2:
                continue
            if all2 is None:
                all2 = _suggest_near(_suggest_blob_mask((height, width), cands) | _suggest_blob_mask((height, width), cands2))
            why = _suggest_add_ok(arr, gp, _suggest_blob_mask((height, width), cands2, cl["members"]), all2, bg_rgbs,
                                  grain_points, add_state)
            if why is None:
                if same is not None:
                    # 점을 더한 무리는 늘 적습니다(틀 대조 기준색이 'grain_colors' 를 'clusters' 의 색과 견줌)
                    out["clusters"].append(_suggest_cluster_view(cl, 2))
                grain_points.append(gp)
                found.append(tuple(cl["color"]))
                chosen |= _suggest_blob_mask((height, width), cands2, cl["members"])
                chosen_own |= _suggest_blob_mask((height, width), cands2, cl["members"], key="own")
                added = True
            else:
                out["dropped"].append({"rgb": gp["rgb"], "why": why, "gain_px": gp["gain_px"], "harm_px": gp["harm_px"]})
        earlier += this
        if not added:
            break
    # (10) 점 없이 빠지는 낟알다운 무리: 고른 표본으로 분류하면 무리 후보의 과반이 낟알 마스크에 절반도 덮이지 않음
    found = [tuple(g["color"]) for g in grain_points]
    lost = []
    told = set()        # 이미 적은 무리(다시 찾은 같은 물체 무리는 앞 번 무리의 id)
    for cl, cs in unpicked:
        if not cl["grainlike"] or tuple(cl["color"]) in found or id(cl) in beside:
            continue
        key = again.get(id(cl), id(cl))
        if key in told:
            continue
        if add_state.get("mask") is None:
            add_state["mask"] = _suggest_grain_mask(arr, bg_rgbs, [g["rgb"] for g in grain_points])
            add_state["share"] = _suggest_largest_share(add_state["mask"])
        mask = add_state["mask"]
        covered = _suggest_covered(mask, cs, cl["members"])
        if 2 * covered < cl["n"]:
            # 재수정 3.2(독립 재확인 R113-N4): 알림의 개수. 무리 후보 수는 임계값 근처에서 조각난 낟알(흑미 등)을 빼고 세어
            # 잃은 낟알보다 작을 수 있었습니다. 그 무리 색을 낟알 표본에 더해 분류했을 때 지금 낟알 마스크와 겹치지 않는 새
            # 덩어리 가운데 넓이가 그 무리 후보 덩어리의 가장 작은 것 이상인 것을 세어, 후보 수보다 크면 그 수를 씁니다
            n_new = _suggest_new_objects(arr, bg_rgbs, [g["rgb"] for g in grain_points] + [list(cl["color"])], mask,
                                         min(int(np.count_nonzero(cs[i]["filled"])) for i in cl["members"]))
            lost.append({"color": list(cl["color"]), "n": max(cl["n"], n_new), "n_covered": covered,
                         "feret_median_px": cl["feret_median"], "area_median_px": cl["area_median"]})
            told.add(key)
            if id(cl) in again:
                # 다시 찾은 같은 물체 무리를 알렸으면 그 무리도 'clusters' 에 적습니다('lost' 의 색이 늘 'clusters' 에 있게.
                # 독립 확인 V5: 앞 번 무리는 알리지 않고 이 무리만 알리는 경우)
                out["clusters"].append(_suggest_cluster_view(cl, 2))
    out["lost"] = lost
    many = len(grain_points) > 1
    for i, gp in enumerate(grain_points):
        points.append({"category": SUGGEST_GRAIN, "role": SUGGEST_ROLE_GRAIN_N % (i + 1) if many else SUGGEST_ROLE_GRAIN,
                       "x": gp["x"], "y": gp["y"], "rgb": gp["rgb"]})
    out["grain_colors"] = [list(gp["color"]) for gp in grain_points]
    out.update(ok=True, points=points)
    return out


SUGGEST_TEMPLATE_DEFINITION = (
    "틀 대조(모두 분석의 사진마다 표본 자동 찍기). 이 사진에서 고른 낟알 점마다 봄. g = 그 점의 표본색, T = 이 사진의 "
    "규칙 임계값(ΔE76, 첫 임계값), T' = 틀 사진의 규칙 임계값(틀 사진에서 [표본 자동 찍기]로 찍은 점에 남은 값. 틀의 점을 "
    "손으로 찍었으면 틀 사진에서 규칙을 돌려 얻은 임계값). a = g 와 틀 사진 낟알 표본색들의 ΔE76 최솟값, b = g 와 틀 사진 "
    "배경 표본색들의 ΔE76 최솟값. 다음 가운데 하나라도 맞으면 그 점은 틀과 맞지 않음: (1) a ≥ T 이고 b < a. (2) a ≥ "
    "max(T, T'): 낟알 색이 두 사진 어느 쪽의 물체·배경 경계보다도 틀 낟알과 멂. (3) b < T': 틀 사진의 규칙이라면 배경으로 "
    "볼 색(지킴 나를 틀 배경에 댄 것). 둘째·셋째 낟알 점(색이 다른 낟알 무리)은 (1) 만 봄: 첫 낟알 점이 틀과 맞으면 "
    "둘째 점은 물체를 더할 뿐이므로, 틀 표본이라면 배경으로 분류할 색(b < a)이 틀 낟알과 T 이상 멀 때만 틀과 맞지 않다고 "
    "봄(틀 표본으로도 낟알 쪽인 녹색빛 낟알 등은 틀과 맞음). 낟알 점 하나라도 맞지 않으면 '찍지 못함'(grain_mismatch): 이 "
    "사진의 점을 쓰지 "
    "않고 틀 표본으로 분석함. 틀 사진에서도 임계값을 얻지 못하면 T' = 0 으로 보아 (2) 는 a ≥ T, (3) 은 보지 않음(더 "
    "엄격한 쪽). 틀에 낟알 또는 배경 표본이 없으면 대조하지 않음.")


def _template_threshold_value(value):
    """틀 임계값 T' 를 확인합니다. None(모름) 또는 0 보다 큰 유한한 수(bool 아님)."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise TypeError("template_threshold 는 수이거나 None 이어야 합니다. 받은 값: %r" % (value,))
    value = float(value)
    if not math.isfinite(value) or value <= 0:
        raise ValueError("template_threshold 는 0 보다 큰 유한한 수여야 합니다. 받은 값: %r" % (value,))
    return value


def suggest_template_check(result, background_colors, grain_colors, template_threshold=None):
    """모두 분석의 '사진마다 표본 자동 찍기'에서 이 사진의 제안 점을 틀 사진의 표본색과 대조합니다(Phase 11 재수정 1차,
    독립 검증 V11a-P11V-E1·E2. 재수정 2차에 틀 임계값 T' 의 두 조건을 더함, 독립 재확인 R11-1-N1·V11c-P11V-04).

    규칙 S2 는 후보 물체의 다수 색을 낟알 색으로 봅니다. 그래서 낟알 아닌 물체(라벨 글자 조각·작은 카드·검은 티끌)가
    낟알보다 많거나 다른 색 낟알이 더 많거나 낟알이 없는 사진에서는 낟알 점이 그 물체 위에 놓이고, 한 사진만 보고는 가를
    수 없습니다. 모두 분석에는 사용자가 확인한 틀 사진의 표본이 있으므로 SUGGEST_TEMPLATE_DEFINITION 의 세 조건으로
    대조합니다.
    - (1) a ≥ T 이고 b < a(재수정 1차): 틀 배경이 그 물체 색에 가까운 틀(회색·검정 종이)에서 가릅니다. a ≥ T 만 보면
      같은 낟알이라도 종이 색이 다른 사진(실제 스캔의 짙은 종이 틀과 회색 종이 사진)을 가르므로 b < a 와 함께 봅니다.
    - (2) a ≥ max(T, T'): 흰 스캐너 바탕·파란 종이 틀에서는 글자·티끌·카드·흑미가 틀 배경보다 틀 낟알에 가까워(b ≥ a)
      (1) 로 가르지 못했습니다. 두 사진 모두의 물체·배경 경계(임계값)보다 틀 낟알과 멀면 같은 낟알로 보지 않습니다.
      T 만이 아니라 T' 도 넘어야 하는 까닭은 (1) 과 같습니다(짙은 종이 틀의 T' 는 커서 회색 종이 사진의 같은 낟알을
      가르지 않음).
    - (3) b < T': 낟알 없이 라벨만 찍힌 짙은 종이 사진은 라벨이 짙은 종이에서 멀어 T 가 커 a < T 입니다. 그 라벨 색이
      틀 사진의 배경색(흰 여백)과 T' 보다 가까우면 틀 사진의 규칙이라면 배경으로 볼 색이므로 낟알로 보지 않습니다
      (규칙 S2 의 지킴 나를 틀 배경에 댄 것. 틀 낟알은 지킴 나로 틀 배경과 T' 이상 떨어져 있음).
    새로 정한 수는 없습니다(T·T' 는 두 사진의 규칙 임계값). 겉겨 조각처럼 낟알과 색이 가까운 물체는 가르지 못합니다.

    재수정 3차(규칙 S3): 규칙이 낟알다운 무리를 고르므로 위 경우의 대부분은 이 사진에서 이미 낟알 위에 점이 놓입니다. 대조는
    낟알 없이 라벨만 있는 사진 등을 위해 남깁니다. 낟알 점이 여럿(색이 다른 낟알)이면 점마다 보고, 하나라도 틀과 맞지
    않으면 '찍지 못함'입니다(틀 낟알 표본색이 여럿이면 a 는 그 가운데 가장 가까운 것).

    result: suggest_samples 의 결과('ok' 참). background_colors·grain_colors: 틀 사진의 배경·낟알 표본색 목록
    ([[R, G, B], ...]). template_threshold: 틀 사진의 규칙 임계값 T'(틀 사진에서 자동으로 찍은 점의 'threshold', 손으로
    찍은 틀이면 화면 쪽이 틀 사진에서 규칙을 돌려 얻은 값). 모르면 None(T' = 0 으로 봄). 순수 함수입니다.
    돌려주는 값: {'ok': bool, 'code': None 또는 'grain_mismatch', 'grain_rgb': [R, G, B], 'threshold': T,
                 'template_threshold': T' 또는 None, 'to_template_grain': a 또는 None, 'to_template_background': b 또는 None,
                 'conditions': {'a_ge_t_and_b_lt_a', 'a_ge_both_thresholds', 'b_lt_template_threshold'}(각 bool) 또는
                 None(대조하지 않음), 'points': 낟알 점마다 {'role', 'ok', 'grain_rgb', 'to_template_grain',
                 'to_template_background', 'conditions'}, 'definition': SUGGEST_TEMPLATE_DEFINITION}.
                 맨 위의 grain_rgb·a·b·conditions 는 틀과 맞지 않는 첫 낟알 점(모두 맞으면 첫 낟알 점)의 값입니다.
    """
    if not isinstance(result, dict) or not result.get("ok"):
        raise ValueError("점을 고른 suggest_samples 결과('ok' 참)만 대조할 수 있습니다.")
    t_tpl = _template_threshold_value(template_threshold)
    grains = [p for p in result["points"] if p.get("category") == SUGGEST_GRAIN]
    if not grains:
        raise ValueError("suggest_samples 결과에 낟알 점이 없습니다.")
    threshold = float(result["threshold"])
    bg = [list(c) for c in background_colors or ()]
    gr = [list(c) for c in grain_colors or ()]
    known = t_tpl if t_tpl is not None else 0.0
    each = []
    for i, p in enumerate(grains):
        g = [int(v) for v in p["rgb"]]
        one = {"role": p.get("role"), "ok": True, "grain_rgb": g, "to_template_grain": None,
               "to_template_background": None, "conditions": None}
        if bg and gr:
            a = float(_suggest_delta([g], gr).min())
            b = float(_suggest_delta([g], bg).min())
            conditions = {"a_ge_t_and_b_lt_a": bool(a >= threshold and b < a),
                          "a_ge_both_thresholds": bool(a >= max(threshold, known)),
                          "b_lt_template_threshold": bool(t_tpl is not None and b < t_tpl)}
            # 재수정 3.2(독립 재확인 R113-N5): 둘째·셋째 낟알 점은 조건 (1) 만 봅니다(SUGGEST_TEMPLATE_DEFINITION)
            mismatch = conditions["a_ge_t_and_b_lt_a"] if i else any(conditions.values())
            one.update(ok=not mismatch, to_template_grain=a, to_template_background=b, conditions=conditions)
        each.append(one)
    # 맨 위 값(재수정 2차까지의 꼴): 틀과 맞지 않는 첫 점, 모두 맞으면 첫 점
    top = next((c for c in each if not c["ok"]), each[0])
    ok = all(c["ok"] for c in each)
    return {"ok": ok, "code": None if ok else "grain_mismatch", "grain_rgb": top["grain_rgb"], "threshold": threshold,
            "template_threshold": t_tpl, "to_template_grain": top["to_template_grain"],
            "to_template_background": top["to_template_background"], "conditions": top["conditions"],
            "points": each, "definition": SUGGEST_TEMPLATE_DEFINITION}


def suggest_template_reference(result, background_colors, grain_colors):
    """손으로 찍은 틀의 대조 기준색(재수정 3.1, 독립 검증 V3b-F2). 모두 분석의 '사진마다 표본 자동 찍기'에서 틀의 점을
    손으로 찍었으면(자동 기록 없음) 틀 사진에서 규칙을 돌린 결과 result 의 점 색 가운데, 손 표본으로 분류했을 때(가장
    가까운 표본색, 명세 5.1 의 표본색 분류와 같은 규칙) 같은 쪽(배경 점은 배경, 낟알 점은 낟알)에 드는 것을 대조 기준색에
    더합니다. 손 점은 낟알 가장자리·무늬 위에 놓여도 틀 분석에는 문제가 없지만, 그 색 하나와만 견주면 같은 낟알의 다른
    사진이 a ≥ max(T, T') 로 '찍지 못함'이 됐습니다(손 점을 낟알 가장자리 쪽으로 몇 px 옮겨 찍은 틀).
    틀 사진의 규칙 점이 손 표본으로 낟알(배경)로 분류되면 틀 분석이 그 색을 낟알(배경)로 재므로, 같은 틀의 색으로 봅니다.
    손 표본과 다른 쪽에 드는 규칙 점(손으로 다른 색 낟알만 찍은 틀 등)은 더하지 않습니다.
    재수정 3.2(독립 재확인 R113-N2): 낟알 점은 그 점의 무리(result['grain_colors'] 의 같은 차례 색)가 손 낟알 표본색마다
    가장 가까운 무리(result['clusters'] 의 색) 가운데 하나일 때만 더합니다. 규칙의 낟알 점이 라벨 막대 위라 손으로 고친
    틀에서는 막대 색도 손 표본으로 낟알 쪽(손 바탕이 흰 종이 하나라 검은 막대가 낟알색에 더 가까움)이라 더해졌고, 같은 꼴
    사진의 막대 위 점이 대조를 넘겨 모든 사진이 낟알 0개로 분석됐습니다. result 에 무리 색이 없으면 낟알 점은 더하지
    않습니다(손 표본색만, 예전 3.0 과 같음). 새로 정한 수는 없습니다.

    result: 틀 사진의 suggest_samples 결과(ok 가 아니면 더하지 않음). background_colors·grain_colors: 틀의 손 표본색.
    돌려주는 값: (배경색 목록, 낟알색 목록) 새 list. 손 표본색이 앞, 더한 색이 뒤입니다. 순수 함수입니다."""
    bg = [[int(v) for v in c] for c in background_colors or ()]
    gr = [[int(v) for v in c] for c in grain_colors or ()]
    if not isinstance(result, dict) or not result.get("ok") or not bg or not gr:
        return bg, gr
    clusters = [[int(v) for v in cl["color"]] for cl in result.get("clusters") or ()
                if isinstance(cl, dict) and cl.get("color") is not None]
    hand = set()
    if clusters:
        for c in gr:
            hand.add(tuple(clusters[int(np.argmin(_suggest_delta([c], clusters)[0]))]))
    grain_cols = [tuple(int(v) for v in c) for c in result.get("grain_colors") or ()]
    add_bg, add_gr = [], []
    n_grain = 0
    for p in result.get("points") or ():
        c = [int(v) for v in p["rgb"]]
        to_bg = float(_suggest_delta([c], bg).min())
        to_gr = float(_suggest_delta([c], gr).min())
        if p.get("category") == SUGGEST_GRAIN:
            own = grain_cols[n_grain] if n_grain < len(grain_cols) else None
            n_grain += 1
            if own in hand and to_gr < to_bg and c not in gr + add_gr:
                add_gr.append(c)
        elif p.get("category") == SUGGEST_BACKGROUND and to_bg < to_gr and c not in bg + add_bg:
            add_bg.append(c)
    return bg + add_bg, gr + add_gr


def suggestion_record(result):
    """자동 제안으로 찍은 표본 점마다 분석 조건에 함께 남길 키(P11-H, docs/SPEC.md 5.7).
    result 는 suggest_samples 의 결과('ok' 참)입니다. 돌려주는 값: 새 dict
    {'origin': SAMPLE_ORIGIN_SUGGESTED, 'rule', 'start_color', 'threshold', 'n_backgrounds', 'n_grains'}.
    threshold 는 첫 임계값 T 입니다(다시 찾기로 더한 낟알 점도 같은 값. 틀 대조의 T' 로 읽음). n_grains 는 낟알 점 수
    (재수정 3차, 색이 다른 낟알이면 2~3).
    재수정 3.2(독립 재확인 R113-N6): 점 없이 빠지는 낟알다운 무리(result['lost'])가 있으면 'lost' 키
    [{'n', 'color', 'length_px'(Feret 중앙값, 소수 한 자리)}] 를 더합니다(없으면 키를 두지 않아 예전 기록과 같음). 표본과
    함께 남으므로 다음 분석 뒤에도 화면 주의와 QA 그림 주의 줄이 그 점을 쓰는 동안 남습니다."""
    if not isinstance(result, dict) or not result.get("ok"):
        raise ValueError("점을 고른 suggest_samples 결과('ok' 참)만 기록할 수 있습니다.")
    out = {"origin": SAMPLE_ORIGIN_SUGGESTED, "rule": result["rule"], "start_color": list(result["start_color"]),
           "threshold": float(result["threshold"]), "n_backgrounds": int(result["n_backgrounds"]),
           "n_grains": sum(1 for p in result["points"] if p.get("category") == SUGGEST_GRAIN)}
    lost = [{"n": int(c["n"]), "color": [int(v) for v in c["color"]],
             "length_px": round(float(c["feret_median_px"]), 1)} for c in result.get("lost") or ()]
    if lost:
        out["lost"] = lost
    return out
