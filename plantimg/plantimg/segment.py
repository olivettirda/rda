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
