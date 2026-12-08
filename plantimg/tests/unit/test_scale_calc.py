"""축척 계산(docs/SPEC.md 10장): dpi, 두 점과 실제 길이, 기준 물체의 넓이.

기대값은 손으로 계산한 값과 정의식입니다.
    mm/px = 25.4 / dpi
    mm/px = 실제 길이 / 두 점 사이의 픽셀 거리
    mm/px = sqrt(실제 넓이 / 픽셀 수)
"""

import math
from fractions import Fraction

import numpy as np
import pytest

from plantimg.scale import (
    MM_PER_INCH,
    NonSquarePixelError,
    ScaleError,
    mm_per_px_from_dpi,
    mm_per_px_from_points,
    mm_per_px_from_reference_area,
)


# ---------------------------------------------------------------------------
# dpi
# ---------------------------------------------------------------------------

def test_inch_is_25_4_mm():
    assert MM_PER_INCH == 25.4


def test_600_dpi_is_0_04233_mm_per_px():
    """SPEC 10장: 600 dpi 면 0.04233 mm/px."""
    value = mm_per_px_from_dpi(600)
    assert round(value, 5) == 0.04233
    # 25.4 / 600 = 127 / 3000 (분수로 계산한 값)
    assert value == pytest.approx(float(Fraction(127, 3000)), rel=1e-15)


@pytest.mark.parametrize("dpi, expected", [
    (25.4, 1.0),            # 인치당 25.4 px 이면 1 px = 1 mm
    (254, 0.1),
    (300, 0.0846666666666667),
    (1200, 0.0211666666666667),
    (2540, 0.01),
    (72, 0.352777777777778),
])
def test_mm_per_px_from_dpi_values(dpi, expected):
    assert mm_per_px_from_dpi(dpi) == pytest.approx(expected, rel=1e-12)


def test_dpi_accepts_pair_with_equal_values():
    assert mm_per_px_from_dpi((600, 600)) == pytest.approx(25.4 / 600, rel=1e-15)
    assert mm_per_px_from_dpi([300.0, 300.0]) == pytest.approx(25.4 / 300, rel=1e-15)
    assert mm_per_px_from_dpi(np.array([254.0, 254.0])) == pytest.approx(0.1, rel=1e-15)
    assert mm_per_px_from_dpi(np.float64(254.0)) == pytest.approx(0.1, rel=1e-15)
    assert isinstance(mm_per_px_from_dpi(600), float)


@pytest.mark.parametrize("pair", [(300, 600), (600, 300), (600, 599), (599.9988, 600.0), (200, 100)])
def test_different_x_and_y_dpi_is_not_averaged(pair):
    """가로·세로가 다르면 평균을 내지 않고 예외를 냅니다."""
    with pytest.raises(NonSquarePixelError) as excinfo:
        mm_per_px_from_dpi(pair)
    assert isinstance(excinfo.value, ScaleError)
    assert isinstance(excinfo.value, ValueError)
    # 문구에 두 값이 모두 나와 사용자가 무엇이 다른지 알 수 있어야 합니다.
    assert f"{pair[0]:g}" in str(excinfo.value) and f"{pair[1]:g}" in str(excinfo.value)


def test_pair_with_only_rounding_noise_is_accepted():
    """분수·실수 표현에서 생기는 끝자리 차이(상대 1e-6 이하)는 같은 값으로 봅니다."""
    x = 600.0
    y = 600.0 * (1 + 1e-9)
    assert mm_per_px_from_dpi((x, y)) == pytest.approx(25.4 / 600, rel=1e-8)


@pytest.mark.parametrize("bad", [
    0, 0.0, -1, -600, float("nan"), float("inf"), -float("inf"),
    None, "600", "abc", b"600", True, False,
    (), (600,), (600, 600, 600), (0, 600), (600, 0), (-600, -600), (600, None), (float("nan"), 600),
    [600, "600"], {"dpi": 600},
])
def test_invalid_dpi_raises(bad):
    with pytest.raises(ValueError) as excinfo:
        mm_per_px_from_dpi(bad)
    assert isinstance(excinfo.value, ScaleError)


# ---------------------------------------------------------------------------
# 두 점과 실제 길이 (ImageJ 의 Set Scale: known / measured)
# ---------------------------------------------------------------------------

def test_points_3_4_5_triangle():
    # (0,0)-(3,4) 의 거리는 5 px. 실제 길이 5 mm 이면 1 mm/px, 10 mm 이면 2 mm/px.
    assert mm_per_px_from_points((0, 0), (3, 4), 5) == pytest.approx(1.0, rel=1e-15)
    assert mm_per_px_from_points((0, 0), (3, 4), 10) == pytest.approx(2.0, rel=1e-15)
    assert mm_per_px_from_points((0, 0), (3, 4), 0.5) == pytest.approx(0.1, rel=1e-15)


def test_points_horizontal_ruler_at_600_dpi():
    # 600 dpi 스캔에서 자의 1 인치(25.4 mm)는 600 px 입니다.
    assert mm_per_px_from_points((10, 10), (610, 10), 25.4) == pytest.approx(25.4 / 600, rel=1e-15)
    # 10 mm 눈금 사이가 236.22 px 이면 0.042333 mm/px.
    assert mm_per_px_from_points((100.0, 50.0), (336.22, 50.0), 10.0) == pytest.approx(10 / 236.22, rel=1e-12)


def test_points_order_translation_and_direction_do_not_matter():
    a, b = (12.5, 40.25), (512.5, 415.25)       # 차이 (500, 375) → 거리 625 px
    expected = 50.0 / 625.0
    assert mm_per_px_from_points(a, b, 50) == pytest.approx(expected, rel=1e-15)
    assert mm_per_px_from_points(b, a, 50) == pytest.approx(expected, rel=1e-15)
    shifted_a, shifted_b = (a[0] + 1000, a[1] - 300), (b[0] + 1000, b[1] - 300)
    assert mm_per_px_from_points(shifted_a, shifted_b, 50) == pytest.approx(expected, rel=1e-12)
    assert mm_per_px_from_points((0, 0), (0, 625), 50) == pytest.approx(expected, rel=1e-15)
    assert mm_per_px_from_points((0, 0), (-625, 0), 50) == pytest.approx(expected, rel=1e-15)


def test_points_accept_lists_and_numpy():
    assert mm_per_px_from_points([0, 0], [0, 100], 10) == pytest.approx(0.1, rel=1e-15)
    assert mm_per_px_from_points(np.array([0.0, 0.0]), np.array([100.0, 0.0]), np.float64(10)) == pytest.approx(0.1, rel=1e-15)
    assert isinstance(mm_per_px_from_points((0, 0), (0, 100), 10), float)


def test_points_agree_with_dpi_formula():
    """dpi 로 구한 축척과 두 점으로 구한 축척이 같은 영상에서는 같아야 합니다."""
    for dpi in (300, 600, 1200):
        n_px = 1234.5
        real_mm = n_px * 25.4 / dpi
        assert mm_per_px_from_points((7, 3), (7 + n_px, 3), real_mm) == pytest.approx(mm_per_px_from_dpi(dpi), rel=1e-12)


@pytest.mark.parametrize("p1, p2, length", [
    ((1, 1), (1, 1), 5),                    # 같은 두 점
    ((2.5, 3.5), (2.5, 3.5), 5),
    ((0, 0), (3, 4), 0),                    # 길이 0
    ((0, 0), (3, 4), -5),                   # 음수 길이
    ((0, 0), (3, 4), float("nan")),
    ((0, 0), (3, 4), float("inf")),
    ((0, 0), (3, 4), None),
    ((0, 0), (3, 4), "5"),
    ((0, 0), (3, 4), True),
    ((0, 0), (3,), 5),                      # 좌표가 하나뿐
    ((0, 0, 0), (3, 4, 0), 5),              # 좌표가 셋
    (5, (3, 4), 5),                         # 점이 아님
    (None, (3, 4), 5),
    ((0, float("nan")), (3, 4), 5),
    ((0, 0), (float("inf"), 4), 5),
    (("0", "0"), (3, 4), 5),
    ((0, None), (3, 4), 5),
])
def test_invalid_points_or_length_raise(p1, p2, length):
    with pytest.raises(ValueError) as excinfo:
        mm_per_px_from_points(p1, p2, length)
    assert isinstance(excinfo.value, ScaleError)


# ---------------------------------------------------------------------------
# 기준 물체의 넓이
# ---------------------------------------------------------------------------

def test_reference_area_simple():
    # 100 mm² 가 10000 px 이면 픽셀 하나는 0.01 mm², 한 변 0.1 mm.
    assert mm_per_px_from_reference_area(10000, 100) == pytest.approx(0.1, rel=1e-15)
    # 4 mm² 가 1 px 이면 한 변 2 mm.
    assert mm_per_px_from_reference_area(1, 4) == pytest.approx(2.0, rel=1e-15)


def test_reference_area_square_at_600_dpi():
    # 600 dpi 에서 1 인치 정사각형(25.4 mm x 25.4 mm = 645.16 mm²)은 600 x 600 = 360000 px.
    assert mm_per_px_from_reference_area(360000, 645.16) == pytest.approx(25.4 / 600, rel=1e-12)
    # 20 mm x 20 mm 기준 사각형이 472 x 473 px 로 잡혔을 때
    assert mm_per_px_from_reference_area(472 * 473, 400.0) == pytest.approx(math.sqrt(400.0 / 223256), rel=1e-15)


def test_reference_area_is_consistent_with_area_conversion():
    """구한 축척으로 넓이를 되돌리면 기준 넓이가 나와야 합니다(면적 = px x (mm/px)²)."""
    count, area = 123456, 78.9
    s = mm_per_px_from_reference_area(count, area)
    assert count * s * s == pytest.approx(area, rel=1e-12)
    assert mm_per_px_from_reference_area(np.int64(count), np.float64(area)) == pytest.approx(s, rel=1e-15)
    assert isinstance(s, float)


@pytest.mark.parametrize("count, area", [
    (0, 100), (-10, 100), (100, 0), (100, -5),
    (float("nan"), 100), (100, float("nan")), (float("inf"), 100), (100, float("inf")),
    (None, 100), (100, None), ("100", 100), (100, "100"), (True, 100), ((100,), 100),
])
def test_invalid_reference_area_raises(count, area):
    with pytest.raises(ValueError) as excinfo:
        mm_per_px_from_reference_area(count, area)
    assert isinstance(excinfo.value, ScaleError)
