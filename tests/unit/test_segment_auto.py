"""간편 방식(배경색 추정, 색 차이, Otsu·Triangle, segment_auto) 시험(SPEC 5.2).

기대값의 출처: 손계산, 분수(정확한 산술)로 푼 무식한 방법, 도형에서 나온 해석값, skimage.
"""

from fractions import Fraction

import numpy as np
import pytest
from skimage.color import deltaE_cie76, rgb2lab
from skimage.filters import threshold_otsu as skimage_otsu

from plantimg import segment
from plantimg.segment import (
    classify_by_samples,
    color_difference,
    estimate_background_color,
    fill_holes,
    histogram_256,
    mask_from_labels,
    segment_auto,
    threshold_otsu,
    threshold_triangle,
)


# ---------------------------------------------------------------------------
# 배경색 추정
# ---------------------------------------------------------------------------

def border_median_brute_force(img, border):
    height, width = img.shape[:2]
    band = np.zeros((height, width), dtype=bool)
    band[:border] = True
    band[height - border:] = True
    band[:, :border] = True
    band[:, width - border:] = True
    if 2 * border >= height or 2 * border >= width:
        band[:] = True
    out = []
    for c in range(3):
        ordered = sorted(int(v) for v in img[..., c][band])
        out.append(ordered[(len(ordered) - 1) // 2])
    return tuple(out)


def test_background_color_of_flat_border():
    img = np.empty((60, 80, 3), dtype=np.uint8)
    img[:] = (20, 30, 40)
    img[20:40, 30:50] = (250, 250, 250)               # 가운데 물체는 띠 밖
    assert estimate_background_color(img) == (20, 30, 40)
    img[0:60, 0:3] = (250, 250, 250)                  # 한쪽 가장자리에 닿은 물체가 조금 있어도 중앙값은 배경
    assert estimate_background_color(img) == (20, 30, 40)
    assert all(isinstance(v, int) for v in estimate_background_color(img))


@pytest.mark.parametrize("border", [1, 3, 10, 14, 15, 40])
def test_background_color_matches_brute_force(border):
    rng = np.random.default_rng(31)
    img = rng.integers(0, 256, size=(30, 41, 3), dtype=np.uint8)
    assert estimate_background_color(img, border=border) == border_median_brute_force(img, border)


def test_background_color_rejects_bad_input():
    with pytest.raises(ValueError):
        estimate_background_color(np.zeros((5, 5, 3), dtype=np.uint8), border=0)
    with pytest.raises(ValueError):
        estimate_background_color(np.zeros((0, 5, 3), dtype=np.uint8))
    with pytest.raises(ValueError):
        estimate_background_color(np.zeros((5, 5), dtype=np.uint8))


# ---------------------------------------------------------------------------
# 색 차이 지도
# ---------------------------------------------------------------------------

def test_color_difference_basic_values():
    img = np.array([[[0, 0, 0], [255, 255, 255], [10, 200, 30]]], dtype=np.uint8)
    d = color_difference(img, (255, 255, 255))
    assert d.dtype == np.float32 and d.shape == (1, 3)
    assert abs(d[0, 0] - 100.0) < 0.01               # 검정과 흰색: L* 차이 100, a*·b* 차이는 0.005 쯤
    assert d[0, 1] == 0.0                            # 같은 색은 정확히 0
    assert color_difference(img, (10, 200, 30))[0, 2] == 0.0


def test_color_difference_matches_skimage_delta_e():
    rng = np.random.default_rng(32)
    img = rng.integers(0, 256, size=(50, 60, 3), dtype=np.uint8)
    for color in [(240, 240, 235), (0, 0, 0), (30, 60, 150)]:
        want = deltaE_cie76(rgb2lab(img), rgb2lab(np.array(color, dtype=np.uint8)))
        got = color_difference(img, color)
        assert np.abs(got - want).max() < 5e-4


def test_color_difference_is_chunk_independent(monkeypatch):
    rng = np.random.default_rng(33)
    img = rng.integers(0, 256, size=(90, 70, 3), dtype=np.uint8)
    whole = color_difference(img, (12, 34, 56), chunk_rows=90, workers=1)
    assert np.array_equal(color_difference(img, (12, 34, 56), chunk_rows=7, workers=3), whole)
    monkeypatch.setattr(segment, "_CHUNK_PIXELS", 500)
    assert np.array_equal(color_difference(img, (12, 34, 56)), whole)


def test_color_difference_rejects_bad_color():
    img = np.zeros((3, 3, 3), dtype=np.uint8)
    for color in [(0, 0), (0, 0, 256), (-1, 0, 0), "red", (float("nan"), 0, 0)]:
        with pytest.raises(ValueError):
            color_difference(img, color)


# ---------------------------------------------------------------------------
# 256칸 히스토그램
# ---------------------------------------------------------------------------

def test_histogram_bins_by_hand():
    # 범위가 0~256 이면 칸 너비가 1 이므로 칸 번호 = floor(값), 최댓값 256 만 255번 칸입니다.
    values = np.array([0.0, 0.5, 1.0, 1.999, 100.0, 255.9, 256.0])
    hist, vmin, vmax = histogram_256(values)
    assert (vmin, vmax) == (0.0, 256.0)
    want = np.zeros(256, dtype=np.int64)
    want[0] = 2
    want[1] = 2
    want[100] = 1
    want[255] = 2
    assert hist.tolist() == want.tolist()


def test_histogram_of_full_range_uint8_is_plain_count():
    rng = np.random.default_rng(34)
    values = rng.integers(0, 256, size=(40, 50), dtype=np.uint8)
    values[0, 0], values[0, 1] = 0, 255
    hist, vmin, vmax = histogram_256(values)
    assert (vmin, vmax) == (0.0, 255.0)
    assert hist.tolist() == np.bincount(values.ravel(), minlength=256).tolist()


def test_histogram_shifted_range_and_chunks(monkeypatch):
    # 범위가 -3 ~ 61 이면 칸 너비가 0.25 입니다(2의 거듭제곱이라 계산이 정확합니다).
    values = np.array([-3.0, -2.76, -2.75, 0.0, 60.9, 61.0], dtype=np.float32)
    hist, vmin, vmax = histogram_256(values)
    assert (vmin, vmax) == (-3.0, 61.0)
    assert hist[0] == 2 and hist[1] == 1 and hist[12] == 1 and hist[255] == 2
    assert hist.sum() == 6

    rng = np.random.default_rng(35)
    big = rng.random(5000).astype(np.float32)
    whole, _, _ = histogram_256(big)
    monkeypatch.setattr(segment, "_CHUNK_PIXELS", 333)
    part, _, _ = histogram_256(big)
    assert part.tolist() == whole.tolist() and whole.sum() == 5000


def test_histogram_degenerate_inputs():
    hist, vmin, vmax = histogram_256(np.full(10, 7.5))
    assert hist[0] == 10 and hist.sum() == 10 and vmin == vmax == 7.5
    with pytest.raises(ValueError):
        histogram_256(np.array([]))
    with pytest.raises(ValueError):
        histogram_256(np.array([1.0, float("nan")]))
    with pytest.raises(ValueError):
        histogram_256(np.array([1.0, float("inf")]))


# ---------------------------------------------------------------------------
# Otsu
# ---------------------------------------------------------------------------

def otsu_exact(hist):
    """정의 그대로: 급간 분산 w1*w2*(m1-m2)^2 가 가장 큰 t(같으면 가장 작은 t). 분수로 계산합니다."""
    hist = [int(v) for v in hist]
    total = sum(hist)
    weighted = sum(i * c for i, c in enumerate(hist))
    best, best_t = None, None
    w = 0
    m = 0
    for t in range(len(hist) - 1):
        w += hist[t]
        m += t * hist[t]
        if w == 0 or w == total:
            continue
        # w1*w2*(m1-m2)^2 = (S*w - m*N)^2 / (N^2 * w * (N-w)) 이고 N^2 은 공통이라 뺍니다.
        value = Fraction((weighted * w - m * total) ** 2, w * (total - w))
        if best is None or value > best:
            best, best_t = value, t
    return best_t


def test_otsu_by_hand():
    # 10번 칸 4개, 20번 칸 4개, 200번 칸 2개.
    # 10 뒤에서 나누면 0.4*0.6*(10-80)^2 = 1176, 20 뒤에서 나누면 0.8*0.2*(15-200)^2 = 5476.
    hist = np.zeros(256, dtype=np.int64)
    hist[10], hist[20], hist[200] = 4, 4, 2
    assert threshold_otsu(hist=hist) == 20
    # 반대로 무리 크기를 바꾸면: 10 뒤 0.2*0.8*(10-155)^2 = 3364, 20 뒤 0.6*0.4*(16.67-200)^2 = 8067.
    hist[10], hist[20], hist[200] = 2, 4, 4
    assert threshold_otsu(hist=hist) == 20
    # 가운데 무리가 위쪽에 붙으면 아래에서 나뉩니다: 10 뒤 0.4*0.6*(10-193.3)^2 = 8067.
    hist[:] = 0
    hist[10], hist[190], hist[200] = 4, 4, 2
    assert threshold_otsu(hist=hist) == 10


@pytest.mark.parametrize("seed", range(12))
def test_otsu_matches_exact_arithmetic(seed):
    rng = np.random.default_rng(100 + seed)
    if seed % 3 == 0:
        hist = rng.integers(0, 1000, size=256)
    elif seed % 3 == 1:
        hist = rng.integers(0, 50, size=256)
        hist[rng.random(256) < 0.6] = 0                # 빈 칸이 많은 히스토그램
    else:
        x = np.arange(256)
        a, b = 40 + 5 * seed, 150 + 6 * seed
        hist = (3000 * np.exp(-0.5 * ((x - a) / 9.0) ** 2) + 800 * np.exp(-0.5 * ((x - b) / 14.0) ** 2)).astype(np.int64)
    assert int((hist > 0).sum()) >= 3
    assert threshold_otsu(hist=hist) == otsu_exact(hist)


def test_otsu_two_valued_histogram_follows_imagej_bilevel():
    # ImageJ 의 getThreshold 는 0 이 아닌 칸이 둘뿐이면 '둘째 칸 번호 - 1' 을 돌려줍니다
    # (AutoThresholder.bilevel). 두 값 사이 어디서 나눠도 결과 마스크는 같습니다.
    hist = np.zeros(256, dtype=np.int64)
    hist[30], hist[180] = 500, 20
    assert threshold_otsu(hist=hist) == 179
    assert threshold_triangle(hist=hist) == 179


def test_otsu_on_values_returns_lower_edge_of_next_bin():
    # 값이 0, 60, 255 뿐(0~255 를 다 덮으므로 칸 번호 = 값).
    # 0 뒤: (100*120/220^2)*(0-92.5)^2 = 2121, 60 뒤: (200*20/220^2)*(30-255)^2 = 4184 → t = 60.
    values = np.array([0] * 100 + [60] * 100 + [255] * 20, dtype=np.float32)
    got = threshold_otsu(values)
    assert got == pytest.approx(61 * 255.0 / 256.0, abs=1e-12)        # (t+1)번 칸의 아래쪽 경계
    assert isinstance(got, float)
    assert int((values >= got).sum()) == 20
    assert threshold_otsu(hist=np.bincount(values.astype(np.int64), minlength=256)) == 60


def test_otsu_agrees_with_skimage_on_8bit_images():
    rng = np.random.default_rng(36)
    for _ in range(20):
        low = rng.normal(rng.uniform(20, 100), rng.uniform(3, 20), 5000)
        high = rng.normal(rng.uniform(120, 230), rng.uniform(3, 20), int(rng.integers(500, 5000)))
        img = np.clip(np.concatenate([low, high]), 0, 255).astype(np.uint8)
        assert threshold_otsu(hist=np.bincount(img, minlength=256)) == skimage_otsu(img)


def test_threshold_argument_errors():
    hist = np.zeros(256, dtype=np.int64)
    hist[3], hist[9], hist[200] = 5, 5, 5
    for func in (threshold_otsu, threshold_triangle):
        with pytest.raises(ValueError):
            func()                                           # 둘 다 없음
        with pytest.raises(ValueError):
            func(np.arange(10.0), hist=hist)                 # 둘 다 있음
        with pytest.raises(ValueError):
            func(np.full(100, 3.0))                          # 값이 모두 같음
        with pytest.raises(ValueError):
            func(hist=np.zeros(256, dtype=np.int64))         # 빈 히스토그램
        with pytest.raises(ValueError):
            func(hist=np.ones(100, dtype=np.int64))          # 길이가 256 이 아님
        bad = hist.copy()
        bad[5] = -1
        with pytest.raises(ValueError):
            func(hist=bad)
        one = np.zeros(256, dtype=np.int64)
        one[77] = 10
        with pytest.raises(ValueError):
            func(hist=one)                                   # 값이 한 가지뿐
        assert isinstance(func(hist=hist), int)
        assert isinstance(func(hist=hist.astype(np.float64)), int)   # 정수 값의 실수 배열도 받습니다


# ---------------------------------------------------------------------------
# Triangle
# ---------------------------------------------------------------------------

def quadratic_tail_histogram(peak, end, height=100_000):
    """peak 에서 가장 높고 end 에서 0 이 되는 볼록한(2차) 꼬리. peak < end."""
    hist = np.zeros(256, dtype=np.int64)
    for i in range(peak, end + 1):
        u = (i - peak) / (end - peak)
        hist[i] = int(round(height * (1.0 - u) ** 2))
    return hist


def test_triangle_on_convex_tail_is_analytic():
    # 봉우리 (20, A) 와 꼬리 끝 (220, 0) 을 잇는 직선에서 곡선 A(1-u)^2 까지의 거리는
    # A*u*(1-u) 에 비례하므로 u = 1/2, 곧 120번 칸에서 가장 멉니다.
    # ImageJ 는 꼬리가 오른쪽이면 히스토그램을 뒤집어 찾은 칸에서 1을 뺀 뒤 되돌리므로 121 이 됩니다.
    hist = quadratic_tail_histogram(20, 220)
    assert hist[219] > 0 and hist[220] == 0 and hist[19] == 0
    assert threshold_triangle(hist=hist) == 121
    # 좌우를 뒤집으면(봉우리 235, 꼬리가 왼쪽) 뒤집지 않고 찾은 칸 135 에서 1을 뺀 134 입니다.
    assert threshold_triangle(hist=hist[::-1].copy()) == 134
    # 받은 히스토그램을 바꾸지 않습니다.
    before = hist.copy()
    threshold_triangle(hist=hist)
    assert np.array_equal(hist, before)


def test_triangle_on_values():
    # 0~255 를 다 덮는 정수 값이면 칸 번호 = 값. 위 해석값 121 → 임계값은 122번 칸의 아래쪽 경계.
    hist = quadratic_tail_histogram(20, 220, height=2000)
    hist[0] += 1
    hist[255] += 1
    values = np.repeat(np.arange(256), hist).astype(np.float32)
    t = threshold_triangle(hist=hist)
    assert threshold_triangle(values) == pytest.approx((t + 1) * 255.0 / 256.0, abs=1e-12)


# ---------------------------------------------------------------------------
# segment_auto
# ---------------------------------------------------------------------------

def two_color_image():
    img = np.empty((60, 80, 3), dtype=np.uint8)
    img[:] = (20, 20, 22)
    truth = np.zeros((60, 80), dtype=bool)
    truth[20:40, 25:60] = True
    img[truth] = (200, 170, 110)
    return img, truth


@pytest.mark.parametrize("method", ["otsu", "triangle"])
def test_segment_auto_two_colors_is_exact(method):
    img, truth = two_color_image()
    mask, info = segment_auto(img, method=method)
    assert mask.dtype == np.bool_ and np.array_equal(mask, truth)
    assert info["method"] == method
    assert info["background_rgb"] == (20, 20, 22)
    assert info["background_source"] == "border" and info["border"] == 10
    assert info["difference_min"] == 0.0
    assert info["threshold_bin"] == 254                  # 값이 두 가지뿐: 둘째 칸(255) - 1
    assert 0.0 < info["threshold"] <= info["difference_max"]
    assert info["note"] == ""


def test_segment_auto_manual_and_given_background():
    img, truth = two_color_image()
    d = float(color_difference(img, (20, 20, 22))[truth][0])
    mask, info = segment_auto(img, method="manual", value=d / 2)
    assert np.array_equal(mask, truth)
    assert info["threshold"] == d / 2 and info["threshold_bin"] is None
    assert segment_auto(img, method="manual", value=0)[0].all()           # 색 차이 >= 0 은 전부
    assert not segment_auto(img, method="manual", value=d + 1.0)[0].any()
    assert np.array_equal(segment_auto(img, method="manual", value=d)[0], truth)   # 같으면 물체(>=)

    # 배경색을 직접 주면(여기서는 물체 색을 배경이라고 하면) 반대쪽이 잡힙니다.
    mask, info = segment_auto(img, background=(200, 170, 110))
    assert np.array_equal(mask, ~truth)
    assert info["background_source"] == "given" and info["border"] is None
    assert info["background_rgb"] == (200, 170, 110)


def test_segment_auto_mask_follows_the_documented_bin_rule():
    rng = np.random.default_rng(37)
    img, truth = two_color_image()
    img = np.clip(img.astype(np.int64) + rng.integers(-25, 26, img.shape), 0, 255).astype(np.uint8)
    for method in ("otsu", "triangle"):
        mask, info = segment_auto(img, method=method)
        # 독스트링의 규칙을 float64 로 다시 계산: 칸 번호 = floor((d - 최소)/(최대 - 최소)*256), 물체 = 칸 번호 > t.
        d = color_difference(img, info["background_rgb"]).astype(np.float64)
        lo, hi = info["difference_min"], info["difference_max"]
        bins = np.minimum(np.floor((d - lo) / (hi - lo) * 256.0), 255)
        assert np.array_equal(mask, bins > info["threshold_bin"])
        assert info["threshold"] == pytest.approx(lo + (info["threshold_bin"] + 1) * (hi - lo) / 256.0)
        hist = np.bincount(bins.astype(np.int64).ravel(), minlength=256)
        want = threshold_otsu(hist=hist) if method == "otsu" else threshold_triangle(hist=hist)
        assert info["threshold_bin"] == want
    # Otsu 는 잡음이 있어도 이 영상의 두 무리를 정확히 나눕니다.
    assert np.array_equal(segment_auto(img, method="otsu")[0], truth)


def test_segment_auto_uniform_image_gives_empty_mask():
    img = np.full((20, 30, 3), 128, dtype=np.uint8)
    mask, info = segment_auto(img)
    assert mask.shape == (20, 30) and not mask.any()
    assert info["threshold"] is None and info["threshold_bin"] is None and info["note"]


def test_segment_auto_rejects_bad_arguments():
    img, _ = two_color_image()
    with pytest.raises(ValueError):
        segment_auto(img, method="li")
    with pytest.raises(ValueError):
        segment_auto(img, method="manual")                   # value 없음
    with pytest.raises(ValueError):
        segment_auto(img, method="manual", value=-1)
    with pytest.raises(ValueError):
        segment_auto(img, method="otsu", value=10)           # value 는 manual 에서만
    with pytest.raises(ValueError):
        segment_auto(img, background=(300, 0, 0))
    with pytest.raises(ValueError):
        segment_auto(np.zeros((0, 4, 3), dtype=np.uint8))


# ---------------------------------------------------------------------------
# SPEC 5.2 의 함정: 밝은 배경 + 옅은 조직 + 진한 조직
# ---------------------------------------------------------------------------

def stained_ring():
    """염색한 줄기 단면 모양. 바깥 반지름 R, 진한 조직 바깥 반지름 r2, 강 반지름 r1.

    r1^2 / R^2 = 0.387(옳은 강 비율), r1^2 / r2^2 = 0.757(옅은 조직을 놓쳤을 때의 강 비율)이 되게
    반지름을 잡았습니다. SPEC 5.2 가 적은 두 숫자와 같은 꼴입니다.
    """
    size, center, outer = 400, 200, 150.0
    lumen = outer * np.sqrt(0.387)
    dark_outer = outer * np.sqrt(0.387 / 0.757)
    yy, xx = np.mgrid[0:size, 0:size]
    rr = np.hypot(yy - center, xx - center)
    pale = (rr <= outer) & (rr > dark_outer)
    dark = (rr <= dark_outer) & (rr > lumen)
    hole = rr <= lumen
    colors = {"배경": (240, 240, 235), "옅은 조직": (225, 205, 220), "진한 조직": (150, 40, 90)}
    img = np.empty((size, size, 3), dtype=np.uint8)
    img[:] = colors["배경"]
    img[pale] = colors["옅은 조직"]
    img[dark] = colors["진한 조직"]
    return img, colors, pale, dark, hole


def lumen_ratio(mask):
    """강 비율 = 구멍 넓이 / 바깥 윤곽 안쪽 전체 넓이(SPEC 7장)."""
    filled = fill_holes(mask)
    return float((filled & ~mask).sum()) / float(filled.sum())


def test_otsu_misses_pale_tissue_but_sample_classification_keeps_it():
    img, colors, pale, dark, hole = stained_ring()
    true_ratio = hole.sum() / (pale | dark | hole).sum()
    assert true_ratio == pytest.approx(0.387, abs=0.002)             # 도형에서 나온 값(픽셀 격자 오차만)
    dark_only_ratio = hole.sum() / (dark | hole).sum()
    assert dark_only_ratio == pytest.approx(0.757, abs=0.003)

    # 간편 방식(Otsu): 진한 조직만 잡고 옅은 조직은 통째로 놓칩니다.
    mask, info = segment_auto(img, method="otsu")
    assert info["background_rgb"] == colors["배경"]
    assert mask[dark].all()
    assert not mask[pale].any()
    assert lumen_ratio(mask) == pytest.approx(dark_only_ratio, abs=1e-12)

    # 기본 방식(표본색 분류): 둘 다 잡고 강 비율이 정답과 같습니다.
    labels, names = classify_by_samples(img, colors)
    sample_mask = mask_from_labels(labels, names)
    assert sample_mask[pale].all() and sample_mask[dark].all() and not sample_mask[hole].any()
    assert np.array_equal(sample_mask, pale | dark)
    assert lumen_ratio(sample_mask) == pytest.approx(true_ratio, abs=1e-12)
