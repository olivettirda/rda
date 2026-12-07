"""plantimg.color 의 sRGB → CIELAB 변환 시험.

기대값은 구현 출력에서 가져오지 않았습니다. (1) 정의식을 이 파일 안에서 스칼라로 다시
계산한 값, (2) skimage.color.rgb2lab(float64) 의 값과 견줍니다.
"""

import math

import numpy as np
import pytest
from skimage.color import rgb2lab

from plantimg import color
from plantimg.color import lab_planes, rgb_to_lab, rgb_values_to_lab

# float32 계산과 float64 기준의 허용 차이입니다. 2^24 가지 색 전부에서 잰 최대 차이가
# L* 2.0e-5, a* 1.2e-4, b* 4.7e-5 였고(tools/bench_segment.py --check-lab), 2.5배 여유를 뒀습니다.
TOL32 = 3e-4


def lab_by_definition(r, g, b):
    """독스트링에 적은 식을 파이썬 스칼라(float64)로 그대로 계산합니다."""
    def linear(v):
        c = v / 255.0
        if c > 0.04045:
            return math.pow((c + 0.055) / 1.055, 2.4)
        return c / 12.92

    rl, gl, bl = linear(r), linear(g), linear(b)
    x = (0.412453 * rl + 0.357580 * gl + 0.180423 * bl) / 0.95047
    y = (0.212671 * rl + 0.715160 * gl + 0.072169 * bl) / 1.0
    z = (0.019334 * rl + 0.119193 * gl + 0.950227 * bl) / 1.08883

    def f(t):
        if t > 0.008856:
            return math.pow(t, 1.0 / 3.0)
        return 7.787 * t + 16.0 / 116.0

    fx, fy, fz = f(x), f(y), f(z)
    return 116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz)


@pytest.mark.parametrize(
    "rgb",
    [
        (0, 0, 0), (255, 255, 255), (255, 0, 0), (0, 255, 0), (0, 0, 255),
        (1, 1, 1), (10, 10, 10), (11, 11, 11),      # 감마 식이 바뀌는 자리(0.04045*255 = 10.3) 앞뒤
        (2, 0, 0), (0, 0, 9), (30, 3, 0),            # f(t) 의 직선 구간
        (128, 128, 128), (205, 180, 120), (50, 120, 45), (150, 40, 90),
    ],
)
def test_matches_definition(rgb):
    got = rgb_to_lab(np.array(rgb, dtype=np.uint8))
    want = lab_by_definition(*rgb)
    assert got.shape == (3,)
    assert np.allclose(got, want, rtol=0, atol=TOL32)


def test_black_is_exactly_zero_and_white_is_100():
    lab = rgb_to_lab(np.array([[0, 0, 0], [255, 255, 255]], dtype=np.uint8))
    assert lab[0].tolist() == [0.0, 0.0, 0.0]
    # 흰색: Y/Yn = 0.212671 + 0.715160 + 0.072169 = 1 이므로 L* = 116 - 16 = 100.
    assert abs(lab[1, 0] - 100.0) < TOL32
    # 행렬의 줄 합이 백색점과 다섯째 자리에서 달라 a*, b* 는 0 에 아주 가깝지만 0 은 아닙니다.
    assert abs(lab[1, 1]) < 0.01 and abs(lab[1, 2]) < 0.01


def test_gray_axis_is_neutral_and_monotonic():
    gray = np.repeat(np.arange(256, dtype=np.uint8)[:, None], 3, axis=1)
    lab = rgb_to_lab(gray)
    assert np.all(np.abs(lab[:, 1:]) < 0.01)
    assert np.all(np.diff(lab[:, 0]) > 0)


def test_matches_skimage_on_100k_random_colors():
    rng = np.random.default_rng(20261207)
    rgb = rng.integers(0, 256, size=(100_000, 3), dtype=np.uint8)
    got = rgb_to_lab(rgb)
    want = rgb2lab(rgb)                      # float64, D65, 2도 관측자
    diff = np.abs(got.astype(np.float64) - want)
    assert diff.max() < TOL32, diff.max(axis=0)


def test_shape_and_dtype_are_kept():
    rng = np.random.default_rng(1)
    img = rng.integers(0, 256, size=(7, 9, 3), dtype=np.uint8)
    lab = rgb_to_lab(img)
    assert lab.shape == (7, 9, 3) and lab.dtype == np.float32
    planes = lab_planes(img)
    assert all(p.shape == (7, 9) and p.dtype == np.float32 for p in planes)
    assert np.array_equal(np.stack(planes, axis=-1), lab)
    assert rgb_to_lab(np.zeros((0, 5, 3), dtype=np.uint8)).shape == (0, 5, 3)


def test_chunked_result_equals_one_piece(monkeypatch):
    rng = np.random.default_rng(2)
    img = rng.integers(0, 256, size=(63, 71, 3), dtype=np.uint8)
    whole = rgb_to_lab(img)
    # 묶음을 아주 작게(끝이 딱 맞지 않게) 해도 값이 한 비트도 달라지지 않아야 합니다.
    monkeypatch.setattr(color, "_CHUNK_PIXELS", 97)
    assert np.array_equal(rgb_to_lab(img), whole)
    # 잘라서 넣은 것과 통째로 넣은 것도 같아야 합니다.
    assert np.array_equal(rgb_to_lab(img[10:20]), whole[10:20])
    # 연속 메모리가 아닌 입력(건너뛰며 본 것)도 같아야 합니다.
    assert np.array_equal(rgb_to_lab(img[::3, ::2]), whole[::3, ::2])


def test_bad_inputs_are_rejected():
    with pytest.raises(TypeError):
        rgb_to_lab(np.zeros((2, 2, 3), dtype=np.float64))
    with pytest.raises(TypeError):
        rgb_to_lab(np.zeros((2, 2, 3), dtype=np.uint16))
    with pytest.raises(ValueError):
        rgb_to_lab(np.zeros((2, 2, 4), dtype=np.uint8))
    with pytest.raises(ValueError):
        rgb_values_to_lab(np.zeros((2, 2)))


def test_real_valued_colors():
    rng = np.random.default_rng(3)
    values = rng.uniform(0, 255, size=(500, 3))
    got = rgb_values_to_lab(values)
    assert got.dtype == np.float64 and got.shape == (500, 3)
    assert np.abs(got - rgb2lab(values / 255.0)).max() < 1e-9
    # 정수 값에서는 uint8 용 함수와 같은 값(float32 정밀도 안)이어야 합니다.
    whole = np.round(values).astype(np.uint8)
    assert np.abs(rgb_values_to_lab(whole) - rgb_to_lab(whole)).max() < TOL32
    assert rgb_values_to_lab((127.5, 127.5, 127.5)).shape == (3,)
