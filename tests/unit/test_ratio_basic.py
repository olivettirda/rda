"""범주별 면적 비율(category_ratios)과 평균 색(mean_color) 시험(SPEC 6장).

기대값은 영상을 만들 때 쓴 도형, 손계산, 물체마다 따로 도는 무식한 방법에서 나옵니다.
"""

import time

import numpy as np
import pytest
from scipy import ndimage as ndi
from skimage.color import rgb2lab

from plantimg import ratio
from plantimg.ratio import category_ratios, mean_color
from plantimg.segment import classify_by_samples, mask_from_labels, sample_color


def ellipse_mask(height, width, cy, cx, a, b, theta=0.0):
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float64)
    c, s = np.cos(theta), np.sin(theta)
    u = (xx - cx) * c + (yy - cy) * s
    v = -(xx - cx) * s + (yy - cy) * c
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def two_grain_scene():
    """검정 배경 위의 낟알 두 개. 낟알마다 한쪽 끝에 배가 있습니다.

    돌려주는 값: (범주 번호 영상, 물체 번호 영상, 범주 이름, 범주 색, 표본을 찍을 점)
    """
    height, width = 300, 640
    truth = np.zeros((height, width), dtype=np.int64)
    objects = np.zeros((height, width), dtype=np.int32)
    for number, (cx, theta, embryo_dx) in enumerate([(170, 0.2, -120), (470, -0.3, 115)], start=1):
        grain = ellipse_mask(height, width, 150, cx, 140, 70, theta)
        embryo = grain & ellipse_mask(height, width, 150, cx + embryo_dx, 45, 40 + 8 * number, theta)
        truth[grain] = 1
        truth[embryo] = 2
        objects[grain] = number
    names = ["배경", "배유", "배"]
    colors = {"배경": (20, 20, 22), "배유": (190, 150, 90), "배": (235, 225, 200)}
    points = {"배경": (10, 10), "배유": (200, 150), "배": (70, 150)}
    return truth, objects, names, colors, points


def paint(truth, names, colors):
    img = np.zeros(truth.shape + (3,), dtype=np.uint8)
    for index, name in enumerate(names):
        img[truth == index] = colors[name]
    return img


# ---------------------------------------------------------------------------
# category_ratios
# ---------------------------------------------------------------------------

def test_clean_grains_counts_are_exact():
    truth, objects, names, colors, _ = two_grain_scene()
    labels, got_names = classify_by_samples(paint(truth, names, colors), colors)
    result = category_ratios(labels, got_names, objects)
    assert list(result) == [1, 2]
    for number in (1, 2):
        inside = objects == number
        area = int(inside.sum())
        embryo = int((inside & (truth == 2)).sum())
        endosperm = int((inside & (truth == 1)).sum())
        row = result[number]
        assert row["area_px"] == area
        assert row["counts"] == {"배유": endosperm, "배": embryo}
        assert list(row["counts"]) == ["배유", "배"]                       # names 의 순서
        assert row["ratios_pct"]["배"] == pytest.approx(embryo / area * 100.0, rel=1e-12)
        assert row["ratios_pct"]["배유"] == pytest.approx(endosperm / area * 100.0, rel=1e-12)
        assert row["excluded_px"] == 0
        assert sum(row["ratios_pct"].values()) == pytest.approx(100.0)
    assert result[1]["ratios_pct"]["배"] != result[2]["ratios_pct"]["배"]   # 두 낟알의 배 크기를 다르게 그렸습니다


def test_denominator_is_object_area_by_hand():
    # 물체 1: 10픽셀(범주 가 6, 나 3, 배경으로 분류된 것 1). 물체 2: 4픽셀(모두 나).
    names = ["배경", "가", "나"]
    objects = np.array([[1, 1, 1, 1, 1, 0, 2, 2],
                        [1, 1, 1, 1, 1, 0, 2, 2]], dtype=np.int32)
    categories = np.array([[1, 1, 1, 2, 0, 0, 2, 2],
                           [1, 1, 1, 2, 2, 1, 2, 2]], dtype=np.uint8)
    result = category_ratios(categories, names, objects)
    assert result[1] == {
        "area_px": 10,
        "counts": {"가": 6, "나": 3},
        "ratios_pct": {"가": 60.0, "나": 30.0},      # 분모는 물체 면적 10(배경으로 분류된 1픽셀 포함)
        "excluded_px": 1,
    }
    assert result[2] == {
        "area_px": 4,
        "counts": {"가": 0, "나": 4},
        "ratios_pct": {"가": 0.0, "나": 100.0},
        "excluded_px": 0,
    }
    # 물체 밖(0번)의 범주 픽셀(오른쪽 아래의 '가' 하나)은 어디에도 세지 않습니다.
    assert sum(r["counts"]["가"] for r in result.values()) == 6

    # exclude 를 비우면 배경도 범주로 나옵니다. 문자열 하나도 받습니다.
    everything = category_ratios(categories, names, objects, exclude=())
    assert everything[1]["counts"] == {"배경": 1, "가": 6, "나": 3}
    assert everything[1]["ratios_pct"] == {"배경": 10.0, "가": 60.0, "나": 30.0}
    assert everything[1]["excluded_px"] == 0
    only_a = category_ratios(categories, names, objects, exclude="나")
    assert only_a[1]["counts"] == {"배경": 1, "가": 6} and only_a[1]["excluded_px"] == 3
    # names 에 '배경' 이 없어도(물체 안만 분류한 경우) 기본값으로 그냥 돕니다.
    no_background = category_ratios(categories, ["그림자", "가", "나"], objects)
    assert no_background[1]["counts"] == {"그림자": 1, "가": 6, "나": 3}


def test_label_numbers_need_not_be_consecutive_and_mask_is_object_one():
    names = ["배경", "가"]
    objects = np.array([[0, 5, 5, 0, 9]], dtype=np.int64)
    categories = np.array([[1, 1, 0, 1, 1]], dtype=np.uint8)
    result = category_ratios(categories, names, objects)
    assert list(result) == [5, 9]
    assert result[5]["ratios_pct"] == {"가": 50.0} and result[9]["ratios_pct"] == {"가": 100.0}
    assert category_ratios(categories, names, np.zeros((1, 5), dtype=np.int32)) == {}
    as_mask = category_ratios(categories, names, objects > 0)
    assert list(as_mask) == [1] and as_mask[1]["area_px"] == 3 and as_mask[1]["counts"] == {"가": 2}


def test_category_ratios_rejects_bad_input():
    names = ["배경", "가"]
    categories = np.zeros((2, 3), dtype=np.uint8)
    objects = np.ones((2, 3), dtype=np.int32)
    with pytest.raises(ValueError):
        category_ratios(categories, names, np.ones((3, 2), dtype=np.int32))       # 크기가 다름
    with pytest.raises(ValueError):
        category_ratios(categories, names, objects - 2)                           # 음수 번호
    with pytest.raises(TypeError):
        category_ratios(categories, names, objects.astype(np.float64))
    with pytest.raises(TypeError):
        category_ratios(categories.astype(np.float32), names, objects)
    with pytest.raises(ValueError):
        category_ratios(categories + 2, names, objects)                           # 범주 수를 넘는 값
    with pytest.raises(ValueError):
        category_ratios(categories, [], objects)


def many_objects_scene(seed=0):
    """물체 300개(15 x 20 격자의 사각형, 크기 제각각)와 무작위 범주·색."""
    rng = np.random.default_rng(seed)
    height, width = 15 * 40, 20 * 40
    objects = np.zeros((height, width), dtype=np.int32)
    number = 0
    for gy in range(15):
        for gx in range(20):
            number += 1
            h, w = rng.integers(8, 36, size=2)
            y0, x0 = gy * 40 + 2, gx * 40 + 2
            objects[y0:y0 + h, x0:x0 + w] = number
    categories = rng.integers(0, 4, size=(height, width), dtype=np.uint8)
    rgb = rng.integers(0, 256, size=(height, width, 3), dtype=np.uint8)
    return objects, categories, rgb


def test_300_objects_match_per_object_brute_force():
    objects, categories, _ = many_objects_scene()
    names = ["배경", "가", "나", "다"]
    result = category_ratios(categories, names, objects)
    assert list(result) == list(range(1, 301))
    for number in range(1, 301):
        inside = objects == number
        area = int(inside.sum())
        row = result[number]
        assert row["area_px"] == area
        for index, name in enumerate(names):
            count = int((categories[inside] == index).sum())
            if name == "배경":
                assert row["excluded_px"] == count
            else:
                assert row["counts"][name] == count
                assert row["ratios_pct"][name] == pytest.approx(count / area * 100.0, rel=1e-12)


def test_chunked_counting_is_identical(monkeypatch):
    objects, categories, rgb = many_objects_scene(seed=1)
    names = ["배경", "가", "나", "다"]
    whole = category_ratios(categories, names, objects)
    whole_color = mean_color(rgb, objects)
    monkeypatch.setattr(ratio, "_CHUNK_PIXELS", 5000)          # 여러 묶음으로 나뉘게
    assert category_ratios(categories, names, objects) == whole
    part_color = mean_color(rgb, objects)
    for number in whole_color:
        assert part_color[number]["area_px"] == whole_color[number]["area_px"]
        for key in "RGBLab":
            assert part_color[number][key] == pytest.approx(whole_color[number][key], rel=1e-12, abs=1e-12)


# ---------------------------------------------------------------------------
# mean_color
# ---------------------------------------------------------------------------

def test_mean_color_of_flat_objects():
    rgb = np.zeros((6, 8, 3), dtype=np.uint8)
    objects = np.zeros((6, 8), dtype=np.int32)
    rgb[1:3, 1:4] = (200, 150, 90)
    objects[1:3, 1:4] = 1
    rgb[4:6, 5:8] = (50, 120, 45)
    objects[4:6, 5:8] = 2
    result = mean_color(rgb, objects)
    assert list(result) == [1, 2]
    for number, color in [(1, (200, 150, 90)), (2, (50, 120, 45))]:
        row = result[number]
        assert set(row) == {"area_px", "R", "G", "B", "L", "a", "b"}
        assert row["area_px"] == 6
        assert (row["R"], row["G"], row["B"]) == tuple(float(v) for v in color)
        want = rgb2lab(np.array(color, dtype=np.uint8))
        assert [row["L"], row["a"], row["b"]] == pytest.approx(list(want), abs=3e-4)
        assert all(isinstance(row[k], float) for k in "RGBLab") and isinstance(row["area_px"], int)


def test_lab_mean_is_per_pixel_mean_not_lab_of_mean_rgb():
    # 검정 2픽셀 + 흰색 2픽셀. 평균 RGB 는 127.5.
    rgb = np.array([[[0, 0, 0], [0, 0, 0], [255, 255, 255], [255, 255, 255]]], dtype=np.uint8)
    row = mean_color(rgb, np.ones((1, 4), dtype=np.int32))[1]
    assert (row["R"], row["G"], row["B"]) == (127.5, 127.5, 127.5)
    assert row["L"] == pytest.approx(50.0, abs=3e-4)          # (0 + 100) / 2: 픽셀별 Lab 의 평균
    lab_of_mean = rgb2lab(np.array([127.5, 127.5, 127.5]) / 255.0)
    assert lab_of_mean[0] == pytest.approx(53.39, abs=0.01)   # 평균 RGB 의 Lab 은 이 값이고,
    assert abs(row["L"] - lab_of_mean[0]) > 3.0               # 이 함수는 그 값을 내지 않습니다


def test_mean_color_of_300_objects_matches_brute_force():
    objects, _, rgb = many_objects_scene(seed=2)
    result = mean_color(rgb, objects)
    assert list(result) == list(range(1, 301))
    lab = rgb2lab(rgb)                                        # float64 기준
    for number in range(1, 301, 7):                           # 43개를 골라 물체마다 따로 계산
        inside = objects == number
        row = result[number]
        assert row["area_px"] == int(inside.sum())
        assert [row["R"], row["G"], row["B"]] == pytest.approx(list(rgb[inside].mean(axis=0)), rel=1e-12)
        assert [row["L"], row["a"], row["b"]] == pytest.approx(list(lab[inside].mean(axis=0)), abs=3e-4)


def test_mean_color_input_handling():
    rgb = np.full((3, 4, 3), 100, dtype=np.uint8)
    assert mean_color(rgb, np.zeros((3, 4), dtype=np.int32)) == {}
    by_mask = mean_color(rgb, np.ones((3, 4), dtype=bool))
    assert list(by_mask) == [1] and by_mask[1]["area_px"] == 12 and by_mask[1]["R"] == 100.0
    sparse = np.zeros((3, 4), dtype=np.int64)
    sparse[0, 0] = 7
    assert list(mean_color(rgb, sparse)) == [7]
    with pytest.raises(ValueError):
        mean_color(rgb, np.ones((4, 3), dtype=np.int32))
    with pytest.raises(TypeError):
        mean_color(rgb.astype(np.float32), np.ones((3, 4), dtype=np.int32))
    with pytest.raises(ValueError):
        mean_color(rgb[..., :2], np.ones((3, 4), dtype=np.int32))
    with pytest.raises(ValueError):
        mean_color(rgb, -np.ones((3, 4), dtype=np.int32))


def test_300_objects_are_fast():
    objects, categories, rgb = many_objects_scene(seed=3)
    names = ["배경", "가", "나", "다"]
    category_ratios(categories, names, objects)               # 처음 한 번은 준비 운동
    start = time.perf_counter()
    category_ratios(categories, names, objects)
    mean_color(rgb, objects)
    elapsed = time.perf_counter() - start
    # 600 x 800 영상, 물체 300개. 이 PC 에서 0.02초쯤 걸렸습니다. 물체마다 영상 전체를 훑는
    # 방식이면 수 초가 걸리므로, 넉넉한 1초를 상한으로 둡니다.
    assert elapsed < 1.0, elapsed


# ---------------------------------------------------------------------------
# 번짐·잡음 영상: 비율 0.5 %p, 넓이 0.5 % 안
# ---------------------------------------------------------------------------

def degrade(img, sigma, noise, seed):
    out = img.astype(np.float64)
    if sigma > 0:
        out = np.stack([ndi.gaussian_filter(out[..., c], sigma) for c in range(3)], axis=-1)
    if noise > 0:
        out = out + np.random.default_rng(seed).normal(0.0, noise, out.shape)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


@pytest.mark.parametrize("sigma,noise", [(1.0, 0.0), (0.0, 3.0), (1.0, 3.0)])
def test_blurred_noisy_grains_within_tolerance(sigma, noise):
    truth, objects, names, colors, points = two_grain_scene()
    img = degrade(paint(truth, names, colors), sigma, noise, seed=13)
    samples = {name: sample_color(img, *points[name]) for name in names}
    labels, got_names = classify_by_samples(img, samples)
    found = mask_from_labels(labels, got_names)
    # 물체 번호는 분류 결과에서 다시 붙입니다(두 낟알은 떨어져 있으므로 왼쪽이 1, 오른쪽이 2).
    numbered, count = ndi.label(found, structure=np.ones((3, 3)))
    assert count == 2
    left_first = numbered[150, 170]
    found_objects = np.where(numbered == left_first, 1, np.where(numbered > 0, 2, 0)).astype(np.int32)
    result = category_ratios(labels, got_names, found_objects)
    for number in (1, 2):
        inside = objects == number
        true_area = int(inside.sum())
        true_embryo_pct = (inside & (truth == 2)).sum() / true_area * 100.0
        row = result[number]
        assert abs(row["area_px"] - true_area) / true_area * 100.0 <= 0.5
        assert abs(row["ratios_pct"]["배"] - true_embryo_pct) <= 0.5
        assert abs(row["ratios_pct"]["배유"] - (100.0 - true_embryo_pct)) <= 0.5
