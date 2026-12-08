"""표본색 분류(classify_by_samples), 스포이트(sample_color), mask_from_labels 시험(SPEC 5.1).

정답은 영상을 만들 때 쓴 도형(truth)에서 나옵니다. 구현 출력에서 베낀 숫자는 없습니다.
"""

import numpy as np
import pytest
from scipy import ndimage as ndi
from skimage.color import rgb2lab

from plantimg import segment
from plantimg.segment import classify_by_samples, mask_from_labels, sample_color


# ---------------------------------------------------------------------------
# 정답을 아는 합성 영상
# ---------------------------------------------------------------------------

def ellipse_mask(height, width, cy, cx, a, b, theta=0.0):
    """중심 (cx, cy), 반지름 a(긴 쪽)·b, 기울기 theta 인 타원 안쪽."""
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float64)
    c, s = np.cos(theta), np.sin(theta)
    u = (xx - cx) * c + (yy - cy) * s
    v = -(xx - cx) * s + (yy - cy) * c
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def paint(truth, names, colors):
    """범주 번호 영상(truth)을 범주 색으로 칠한 RGB 영상으로 만듭니다."""
    img = np.zeros(truth.shape + (3,), dtype=np.uint8)
    for index, name in enumerate(names):
        img[truth == index] = colors[name]
    return img


def degrade(img, sigma, noise, seed):
    """번짐(가우시안 sigma 픽셀)과 잡음(표준편차 noise, 고정 시드)을 넣습니다."""
    out = img.astype(np.float64)
    if sigma > 0:
        out = np.stack([ndi.gaussian_filter(out[..., c], sigma) for c in range(3)], axis=-1)
    if noise > 0:
        out = out + np.random.default_rng(seed).normal(0.0, noise, out.shape)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def grain_scene():
    """검정 배경 위의 낟알(타원) 하나. 한쪽 끝에 배(작은 타원과 겹치는 부분)."""
    height, width = 300, 420
    grain = ellipse_mask(height, width, 150, 210, 150, 75, 0.2)
    embryo = grain & ellipse_mask(height, width, 150, 90, 45, 40, 0.2)
    truth = np.zeros((height, width), dtype=np.int64)
    truth[grain] = 1
    truth[embryo] = 2
    names = ["배경", "배유", "배"]
    colors = {"배경": (20, 20, 22), "배유": (190, 150, 90), "배": (235, 225, 200)}
    points = {"배경": (10, 10), "배유": (260, 150), "배": (95, 140)}      # (x, y), 각 영역의 안쪽
    return truth, names, colors, points


def leaf_scene():
    """밝은 배경 위의 잎(긴 타원) 하나. 황화 반점과 괴사 반점이 하나씩."""
    height, width = 300, 500
    leaf = ellipse_mask(height, width, 150, 250, 220, 90, 0.0)
    truth = np.zeros((height, width), dtype=np.int64)
    truth[leaf] = 1
    truth[leaf & ellipse_mask(height, width, 120, 180, 40, 25, 0.5)] = 2
    truth[leaf & ellipse_mask(height, width, 180, 330, 30, 22, -0.3)] = 3
    names = ["배경", "건전", "황화", "괴사"]
    colors = {"배경": (245, 245, 240), "건전": (50, 120, 45), "황화": (200, 190, 60), "괴사": (110, 70, 40)}
    points = {"배경": (5, 5), "건전": (250, 90), "황화": (180, 120), "괴사": (330, 180)}
    return truth, names, colors, points


def ring_scene():
    """밝은 배경 위의 염색한 줄기 단면: 바깥은 옅은 조직, 안쪽은 진한 조직, 가운데는 빈 강."""
    size, center, outer = 400, 200, 150.0
    lumen = outer * np.sqrt(0.387)              # 강 넓이 / 바깥 윤곽 안쪽 넓이 = 0.387
    dark_outer = outer * np.sqrt(0.387 / 0.757)
    yy, xx = np.mgrid[0:size, 0:size]
    rr = np.hypot(yy - center, xx - center)
    truth = np.zeros((size, size), dtype=np.int64)
    truth[rr <= outer] = 1
    truth[rr <= dark_outer] = 2
    truth[rr <= lumen] = 0
    names = ["배경", "옅은 조직", "진한 조직"]
    colors = {"배경": (240, 240, 235), "옅은 조직": (225, 205, 220), "진한 조직": (150, 40, 90)}
    points = {
        "배경": (5, 5),
        "옅은 조직": (center + int((outer + dark_outer) / 2), center),
        "진한 조직": (center + int((lumen + dark_outer) / 2), center),
    }
    return truth, names, colors, points


SCENES = {"낟알": grain_scene, "잎": leaf_scene, "줄기 단면": ring_scene}


# ---------------------------------------------------------------------------
# 깨끗한 영상: 픽셀 수가 정답과 완전히 일치
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("scene", list(SCENES))
def test_clean_image_counts_are_exact(scene):
    truth, names, colors, _ = SCENES[scene]()
    img = paint(truth, names, colors)
    labels, got_names = classify_by_samples(img, colors)
    assert got_names == names
    assert labels.shape == truth.shape
    assert labels.dtype.kind in "iu"
    assert np.array_equal(labels, truth)
    assert np.bincount(labels.ravel(), minlength=len(names)).tolist() == \
        np.bincount(truth.ravel(), minlength=len(names)).tolist()
    assert np.array_equal(mask_from_labels(labels, got_names), truth > 0)


def test_names_keep_insertion_order_and_labels_follow_it():
    truth, names, colors, _ = grain_scene()
    img = paint(truth, names, colors)
    reordered = {"배": colors["배"], "배경": colors["배경"], "배유": colors["배유"]}
    labels, got_names = classify_by_samples(img, reordered)
    assert got_names == ["배", "배경", "배유"]
    assert np.array_equal(labels == 0, truth == 2)
    assert np.array_equal(labels == 1, truth == 0)
    assert np.array_equal(labels == 2, truth == 1)
    assert np.array_equal(mask_from_labels(labels, got_names), truth > 0)


# ---------------------------------------------------------------------------
# 번짐·잡음 영상: 넓이 0.5 %, 비율 0.5 %p 안(SPEC 8장의 허용오차)
# ---------------------------------------------------------------------------

def area_and_ratios(labels, n_categories):
    counts = np.bincount(labels.ravel(), minlength=n_categories)
    area = counts[1:].sum()                    # 0번(배경)이 아닌 픽셀 = 물체
    return area, counts[1:] / area * 100.0


@pytest.mark.parametrize(
    "scene,sigma,noise",
    [
        ("낟알", 1.0, 0.0), ("낟알", 0.0, 3.0), ("낟알", 1.0, 3.0),
        ("잎", 1.0, 0.0), ("잎", 0.0, 3.0), ("잎", 1.0, 3.0),
        # 줄기 단면은 잡음만 넣습니다. 번짐을 넣으면 허용오차를 넘습니다
        # (아래 test_known_limit_blurred_lumen_edge_becomes_pale_tissue).
        ("줄기 단면", 0.0, 3.0),
    ],
)
def test_blurred_noisy_image_within_tolerance(scene, sigma, noise):
    truth, names, colors, points = SCENES[scene]()
    img = degrade(paint(truth, names, colors), sigma, noise, seed=7)
    # 실제 쓰임새대로, 열화된 영상에서 스포이트(지름 9)로 표본색을 찍습니다.
    samples = {name: sample_color(img, *points[name]) for name in names}
    labels, _ = classify_by_samples(img, samples)
    true_area, true_ratios = area_and_ratios(truth, len(names))
    area, ratios = area_and_ratios(labels, len(names))
    assert abs(area - true_area) / true_area * 100.0 <= 0.5
    assert np.all(np.abs(ratios - true_ratios) <= 0.5), ratios - true_ratios


def test_known_limit_blurred_edge_takes_the_in_between_category():
    """알려 둘 한계: 배경과 물체의 '중간색'에 가까운 범주가 있으면 번진 테두리가 그 범주로 갑니다.

    검정 배경(20, 20, 22)과 밝은 배유(205, 180, 120) 사이의 번진 테두리는 갈색을 거치는데,
    그 색이 갈색 배(170, 130, 70)에 가깝습니다. 그래서 낟알 테두리를 따라 한 픽셀쯤 되는
    띠가 '배'로 분류되어 배 비율이 커집니다. 가장 가까운 표본색으로 분류하는 방식 자체의
    성질이고, 여기서 값을 고치지 않습니다(SPEC: 잰 값 그대로).
    이 시험은 그 현상이 있다는 것과, 틀린 픽셀이 테두리에만 있다는 것을 확인합니다.
    """
    truth, names, _, _ = grain_scene()
    colors = {"배경": (20, 20, 22), "배유": (205, 180, 120), "배": (170, 130, 70)}
    img = degrade(paint(truth, names, colors), sigma=1.0, noise=0.0, seed=0)
    labels, _ = classify_by_samples(img, colors)
    _, true_ratios = area_and_ratios(truth, 3)
    _, ratios = area_and_ratios(labels, 3)
    assert ratios[1] - true_ratios[1] > 0.5            # 배 비율이 허용오차(0.5 %p)보다 크게 부풉니다

    grain = truth > 0
    false_embryo = (labels == 2) & (truth != 2)
    near_outline = (ndi.distance_transform_edt(grain) <= 3) | (ndi.distance_transform_edt(~grain) <= 3)
    assert false_embryo.sum() > 0
    assert (false_embryo & near_outline).sum() == false_embryo.sum()


def test_known_limit_blurred_lumen_edge_becomes_pale_tissue():
    """알려 둘 한계(위와 같은 현상): 밝은 배경의 염색 단면에서 번진 강 테두리가 옅은 조직으로 갑니다.

    진한 조직(150, 40, 90)과 밝은 배경(240, 240, 235) 사이의 번진 테두리는 옅은 분홍을 거치고,
    그 색이 옅은 조직(225, 205, 220)에 가깝습니다. 그래서 강 안쪽 가장자리를 따라 한 픽셀쯤 되는
    띠가 '옅은 조직'으로 분류되어 물체 넓이가 0.5 % 넘게 커집니다.
    """
    truth, names, colors, _ = ring_scene()
    img = degrade(paint(truth, names, colors), sigma=1.0, noise=0.0, seed=0)
    labels, _ = classify_by_samples(img, colors)
    tissue = truth > 0
    found = labels > 0
    assert (found.sum() - tissue.sum()) / tissue.sum() * 100.0 > 0.5

    extra = found & ~tissue
    yy, xx = np.mgrid[0:400, 0:400]
    rr = np.hypot(yy - 200, xx - 200)
    lumen_radius = 150.0 * np.sqrt(0.387)
    just_inside_lumen = (rr < lumen_radius) & (rr > lumen_radius - 3.0)
    assert extra.sum() > 0
    assert (extra & just_inside_lumen).sum() == extra.sum()        # 더 잡힌 픽셀은 모두 강 안쪽 가장자리
    assert (labels[extra] == names.index("옅은 조직")).all()         # 그리고 모두 '옅은 조직'으로 분류됨


# ---------------------------------------------------------------------------
# 가장 가까운 표본, 표본 여러 개, 같은 거리
# ---------------------------------------------------------------------------

def test_nearest_sample_matches_float64_brute_force():
    rng = np.random.default_rng(11)
    img = rng.integers(0, 256, size=(40, 50, 3), dtype=np.uint8)
    samples = {
        "가": (30, 30, 30),
        "나": [(200, 40, 40), (40, 200, 40), (250, 250, 250)],
        "다": [(128, 128, 128), (60, 60, 200)],
    }
    labels, names = classify_by_samples(img, samples)

    # 무식한 방법: 표본마다 skimage(float64) Lab 거리를 구하고, 범주별 최소 거리 중 가장 작은 범주.
    lab = rgb2lab(img)
    per_category = []
    for name in names:
        pts = np.atleast_2d(np.array(samples[name], dtype=np.uint8))
        dist = [np.sqrt(((lab - rgb2lab(p)) ** 2).sum(axis=-1)) for p in pts]
        per_category.append(np.min(dist, axis=0))
    per_category = np.stack(per_category, axis=0)
    want = np.argmin(per_category, axis=0)
    ordered = np.sort(per_category, axis=0)
    clear = (ordered[1] - ordered[0]) > 1e-3        # float32 계산으로 뒤집힐 수 있는 거의 같은 거리는 뺍니다
    assert clear.mean() > 0.99
    assert np.array_equal(labels[clear], want[clear])


def test_category_with_several_samples_uses_its_nearest_one():
    samples = {"흑백": [(0, 0, 0), (255, 255, 255)], "회색": (128, 128, 128)}
    img = np.array([[[250, 250, 250], [120, 120, 120], [5, 5, 5], [255, 255, 255]]], dtype=np.uint8)
    labels, names = classify_by_samples(img, samples)
    assert names == ["흑백", "회색"]
    assert labels.tolist() == [[0, 1, 0, 0]]


def test_equal_distance_goes_to_the_first_category():
    rng = np.random.default_rng(5)
    img = rng.integers(0, 256, size=(20, 30, 3), dtype=np.uint8)
    labels, names = classify_by_samples(img, {"먼저": (100, 150, 200), "나중": (100, 150, 200)})
    assert names == ["먼저", "나중"]
    assert not labels.any()                          # 모두 0번(먼저 나온 범주)
    labels, names = classify_by_samples(img, {"나중": (100, 150, 200), "먼저": (100, 150, 200)})
    assert names == ["나중", "먼저"] and not labels.any()
    # 한 범주 안의 표본 순서와 상관없이, 범주 사이에서는 먼저 나온 범주가 이깁니다.
    labels, _ = classify_by_samples(
        img, {"가": [(0, 0, 0), (100, 150, 200)], "나": [(100, 150, 200), (0, 0, 0)]}
    )
    assert not labels.any()


def test_non_integer_sample_values_are_accepted():
    img = np.array([[[127, 127, 127], [10, 10, 10], [128, 128, 128]]], dtype=np.uint8)
    labels, _ = classify_by_samples(img, {"어두움": (9.5, 9.5, 9.5), "중간": (127.5, 127.5, 127.5)})
    assert labels.tolist() == [[1, 0, 1]]
    # numpy 배열로 준 표본도 됩니다.
    labels, _ = classify_by_samples(
        img, {"어두움": np.array([10, 10, 10], dtype=np.uint8), "중간": np.array([[127, 127, 127]])}
    )
    assert labels.tolist() == [[1, 0, 1]]


# ---------------------------------------------------------------------------
# 줄 묶음 처리 = 한 번에 처리
# ---------------------------------------------------------------------------

def test_chunked_result_is_identical_to_one_piece(monkeypatch):
    rng = np.random.default_rng(3)
    img = rng.integers(0, 256, size=(257, 301, 3), dtype=np.uint8)
    samples = {
        "배경": (10, 10, 10),
        "가": [(200, 50, 50), (50, 200, 50)],
        "나": (128, 128, 128),
        "다": (240, 240, 200),
    }
    whole, names = classify_by_samples(img, samples, chunk_rows=257, workers=1)   # 묶음 하나
    for chunk_rows, workers in [(1, 1), (7, 3), (64, 4), (100, 2), (1000, 1), (None, None)]:
        part, _ = classify_by_samples(img, samples, chunk_rows=chunk_rows, workers=workers)
        assert np.array_equal(part, whole), (chunk_rows, workers)
    # 기본 묶음 크기를 아주 작게 해서(끝이 딱 맞지 않게) 여러 묶음·여러 스레드 길도 지나가게 합니다.
    monkeypatch.setattr(segment, "_CHUNK_PIXELS", 1000)
    part, _ = classify_by_samples(img, samples)
    assert np.array_equal(part, whole)
    # 영상을 직접 잘라 넣어도 같은 픽셀은 같은 결과여야 합니다.
    part, _ = classify_by_samples(np.ascontiguousarray(img[50:90, 20:200]), samples)
    assert np.array_equal(part, whole[50:90, 20:200])


def test_labels_are_compact_and_empty_image_is_ok():
    labels, names = classify_by_samples(np.zeros((4, 5, 3), dtype=np.uint8), {"배경": (0, 0, 0), "물체": (255, 255, 255)})
    assert labels.dtype == np.uint8 and labels.shape == (4, 5) and not labels.any()
    labels, names = classify_by_samples(np.zeros((0, 5, 3), dtype=np.uint8), {"배경": (0, 0, 0)})
    assert labels.shape == (0, 5) and names == ["배경"]


# ---------------------------------------------------------------------------
# 잘못된 입력
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "samples",
    [
        {},                                             # 빈 dict
        {"배경": (0, 0, 0), "물체": []},                 # 표본 없는 범주
        {"배경": (0, 0, 0), "물체": (256, 0, 0)},        # 범위 밖
        {"배경": (0, 0, 0), "물체": (-1, 0, 0)},
        {"배경": (0, 0, 0), "물체": [(10, 10, 10), (0, 300, 0)]},
        {"배경": (0, 0, 0), "물체": (float("nan"), 0, 0)},
        {"배경": (0, 0, 0), "물체": (10, 20)},           # 숫자 두 개
        {"배경": (0, 0, 0), "물체": [(10, 20, 30, 40)]},
        {"배경": (0, 0, 0), "물체": "빨강"},
    ],
)
def test_bad_samples_raise_value_error(samples):
    img = np.zeros((3, 3, 3), dtype=np.uint8)
    with pytest.raises(ValueError):
        classify_by_samples(img, samples)


def test_bad_image_or_sample_container_raises():
    good = {"배경": (0, 0, 0)}
    with pytest.raises(TypeError):
        classify_by_samples(np.zeros((3, 3, 3), dtype=np.uint8), [("배경", (0, 0, 0))])
    with pytest.raises(ValueError):
        classify_by_samples(np.zeros((3, 3), dtype=np.uint8), good)
    with pytest.raises(ValueError):
        classify_by_samples(np.zeros((3, 3, 4), dtype=np.uint8), good)
    with pytest.raises(TypeError):
        classify_by_samples(np.zeros((3, 3, 3), dtype=np.float32), good)


# ---------------------------------------------------------------------------
# 스포이트
# ---------------------------------------------------------------------------

def brute_force_sample(img, x, y, diameter):
    """정의대로: 찍은 픽셀 중심에서 거리 diameter/2 이하인 픽셀의 채널별 (아래쪽) 중앙값."""
    height, width = img.shape[:2]
    chosen = []
    for yy in range(height):
        for xx in range(width):
            if (xx - x) ** 2 + (yy - y) ** 2 <= (diameter / 2.0) ** 2:
                chosen.append(img[yy, xx])
    chosen = np.array(chosen)
    out = []
    for c in range(3):
        ordered = sorted(int(v) for v in chosen[:, c])
        out.append(ordered[(len(ordered) - 1) // 2])
    return tuple(out), len(chosen)


@pytest.mark.parametrize("diameter", [1, 2, 3, 5, 9, 15])
@pytest.mark.parametrize("point", [(12, 9), (0, 0), (24, 19), (3, 18), (24, 2), (11, 0)])
def test_sample_color_matches_brute_force(point, diameter):
    rng = np.random.default_rng(21)
    img = rng.integers(0, 256, size=(20, 25, 3), dtype=np.uint8)
    want, _ = brute_force_sample(img, point[0], point[1], diameter)
    got = sample_color(img, point[0], point[1], diameter=diameter)
    assert got == want
    assert all(isinstance(v, int) for v in got)


def test_sample_color_disc_size_and_default():
    rng = np.random.default_rng(22)
    img = rng.integers(0, 256, size=(30, 30, 3), dtype=np.uint8)
    # 지름 9 인 원 안의 픽셀 수: dx^2 + dy^2 <= 20.25 인 정수 쌍을 세면 69개입니다.
    count = sum(1 for dx in range(-4, 5) for dy in range(-4, 5) if dx * dx + dy * dy <= 20.25)
    assert count == 69
    want, used = brute_force_sample(img, 15, 15, 9)
    assert used == 69
    assert sample_color(img, 15, 15) == want                    # 기본 지름은 9
    assert sample_color(img, 15, 15, diameter=1) == tuple(int(v) for v in img[15, 15])
    # 실수 좌표는 내림합니다(픽셀 i 가 [i, i+1) 을 차지).
    assert sample_color(img, 15.99, 15.01) == want


def test_sample_color_median_resists_noise_and_outliers():
    base = np.empty((40, 40, 3), dtype=np.uint8)
    base[:] = (180, 140, 60)
    noisy = degrade(base, sigma=0.0, noise=3.0, seed=9)
    noisy[20, 20] = (255, 0, 255)                     # 찍은 픽셀이 튀는 값이어도
    got = sample_color(noisy, 20, 20)
    assert max(abs(g - t) for g, t in zip(got, (180, 140, 60))) <= 2
    assert sample_color(noisy, 20, 20, diameter=1) == (255, 0, 255)


def test_sample_color_rejects_bad_input():
    img = np.zeros((10, 12, 3), dtype=np.uint8)
    for x, y in [(-1, 5), (12, 5), (5, 10), (5, -0.5), (float("nan"), 2)]:
        with pytest.raises(ValueError):
            sample_color(img, x, y)
    with pytest.raises(ValueError):
        sample_color(img, 5, 5, diameter=0)
    with pytest.raises(ValueError):
        sample_color(np.zeros((10, 12), dtype=np.uint8), 5, 5)


# ---------------------------------------------------------------------------
# mask_from_labels
# ---------------------------------------------------------------------------

def test_mask_from_labels():
    labels = np.array([[0, 1, 2], [2, 0, 3]], dtype=np.uint8)
    names = ["배경", "배유", "배", "그림자"]
    assert mask_from_labels(labels, names).tolist() == [[False, True, True], [True, False, True]]
    assert mask_from_labels(labels, names, background="배경").tolist() == \
        [[False, True, True], [True, False, True]]
    got = mask_from_labels(labels, names, background=("배경", "그림자"))
    assert got.tolist() == [[False, True, True], [True, False, False]]
    assert got.dtype == np.bool_
    assert mask_from_labels(labels.astype(np.int32), names, background=["배"]).sum() == 4


def test_mask_from_labels_rejects_bad_input():
    labels = np.array([[0, 1], [1, 0]], dtype=np.uint8)
    with pytest.raises(ValueError):
        mask_from_labels(labels, ["바탕", "물체"])                   # '배경' 이 없음
    with pytest.raises(ValueError):
        mask_from_labels(labels, ["배경", "물체"], background=("배경", "그림자"))
    with pytest.raises(ValueError):
        mask_from_labels(np.array([[0, 2]]), ["배경", "물체"])       # 범주 수를 넘는 값
    with pytest.raises(ValueError):
        mask_from_labels(np.array([[0, -1]]), ["배경", "물체"])
    with pytest.raises(TypeError):
        mask_from_labels(np.array([[0.0, 1.0]]), ["배경", "물체"])
    with pytest.raises(ValueError):
        mask_from_labels(np.zeros((2, 2, 2), dtype=np.uint8), ["배경", "물체"])
