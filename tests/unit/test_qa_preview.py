"""plantimg.qa.make_preview: 화면용 축소본의 크기와 값."""

import numpy as np
import pytest

from plantimg.qa import make_preview


def test_downscale_keeps_aspect_and_long_side():
    rgb = np.zeros((1000, 600, 3), dtype=np.uint8)
    out = make_preview(rgb, 250)
    assert out.shape == (250, 150, 3) and out.dtype == np.uint8   # 600 × 250 / 1000 = 150


def test_rounding_and_minimum_one_pixel():
    rgb = np.zeros((3, 1000, 3), dtype=np.uint8)
    out = make_preview(rgb, 100)
    assert out.shape == (1, 100, 3)              # 3 × 0.1 = 0.3 → 0 이지만 1 px 은 남김
    out = make_preview(np.zeros((333, 1000, 3), dtype=np.uint8), 100)
    assert out.shape == (33, 100, 3)             # round(33.3) = 33


def test_small_image_is_copied_unchanged():
    rgb = np.random.default_rng(0).integers(0, 256, size=(40, 60, 3), dtype=np.uint8)
    out = make_preview(rgb, 60)
    np.testing.assert_array_equal(out, rgb)
    assert out is not rgb and not np.shares_memory(out, rgb)


def test_uniform_colour_is_kept_and_input_untouched():
    rgb = np.full((800, 1200, 3), (12, 200, 77), dtype=np.uint8)
    before = rgb.copy()
    out = make_preview(rgb, 300)
    assert out.shape == (200, 300, 3)
    assert np.all(out == (12, 200, 77))           # 넓이 평균이므로 고른 색은 그대로
    np.testing.assert_array_equal(rgb, before)


@pytest.mark.parametrize("bad", [0, -5, 2.5, True, None])
def test_bad_max_side(bad):
    with pytest.raises(ValueError):
        make_preview(np.zeros((10, 10, 3), dtype=np.uint8), bad)
