"""plantimg.qa.draw_qa: QA 그림(윤곽·번호·주의 표시·뺀 물체·색 범주 겹치기).

기대값은 합성 장면의 정의(물체 픽셀, 경계 픽셀)와 손계산(반투명 섞기 식)에서 가져옵니다.
"""

import numpy as np
import pytest
from scipy import ndimage

from plantimg.qa import (
    CATEGORY_PALETTE,
    EXCLUDED_COLOR,
    OUTLINE_COLORS,
    TEXT_COLOR,
    draw_qa,
    qa_style,
)

GRAY = 128
SHAPE = (200, 300)


def scene():
    """회색 바탕에 물체 둘: 직사각형(1번), 원(2번)."""
    rgb = np.full(SHAPE + (3,), GRAY, dtype=np.uint8)
    labels = np.zeros(SHAPE, dtype=np.int32)
    labels[40:100, 30:110] = 1
    yy, xx = np.mgrid[0:SHAPE[0], 0:SHAPE[1]]
    labels[(xx + 0.5 - 210) ** 2 + (yy + 0.5 - 120) ** 2 <= 45 ** 2] = 2
    return rgb, labels


def inner_boundary(obj):
    """물체 픽셀 가운데 4-이웃에 물체 아닌 픽셀(영상 밖 포함)이 있는 픽셀."""
    padded = np.pad(obj, 1, constant_values=False)
    eroded = ndimage.binary_erosion(padded, structure=ndimage.generate_binary_structure(2, 1))[1:-1, 1:-1]
    return obj & ~eroded


def changed(a, b):
    return np.any(a != b, axis=2)


def test_returns_new_uint8_and_does_not_touch_inputs():
    rgb, labels = scene()
    rgb_before = rgb.copy()
    labels_before = labels.copy()
    out = draw_qa(rgb, labels, flags={1: ["split"]}, excluded=[{"reason": "edge", "bbox": [5, 5, 10, 10]}])
    assert out.shape == rgb.shape and out.dtype == np.uint8
    assert out is not rgb and not np.shares_memory(out, rgb)
    np.testing.assert_array_equal(rgb, rgb_before)
    np.testing.assert_array_equal(labels, labels_before)
    assert changed(out, rgb).any()


def test_outline_only_near_object_boundary():
    rgb, labels = scene()
    out = draw_qa(rgb, labels, numbers=False)
    style = qa_style(SHAPE, None)       # 물체 크기에 따라 줄 수 있으므로 실제로 쓴 굵기는 아래에서 다시 구합니다
    assert style["line"] >= 1
    boundary = np.zeros(SHAPE, dtype=bool)
    for k in (1, 2):
        boundary |= inner_boundary(labels == k)
    dist = ndimage.distance_transform_edt(~boundary)
    diff = changed(out, rgb)
    areas = [(labels == k).sum() for k in (1, 2)]
    median_d = 2 * np.sqrt(np.median(areas) / np.pi)
    used = qa_style(SHAPE, median_d)
    total = used["line"] + 2 * used["halo"]
    # 바뀐 픽셀은 모두 경계에서 (선 + 테두리 두께)/2 + 1 px 안
    assert diff.any()
    assert dist[diff].max() <= total / 2.0 + 1.0
    # 경계 픽셀은 모두 보통 물체의 윤곽 색
    np.testing.assert_array_equal(out[boundary], np.tile(OUTLINE_COLORS["normal"], (int(boundary.sum()), 1)))
    # 물체 한가운데와 먼 배경은 그대로
    assert not diff[70, 70] and not diff[120, 210] and not diff[5, 5] and not diff[190, 150]


@pytest.mark.parametrize("marks, key", [
    (["split"], "split"),
    (["edge"], "edge"),
    (["split", "edge"], "split+edge"),
    ([], "normal"),
    (["모르는 표시"], "normal"),
])
def test_flag_colours(marks, key):
    rgb, labels = scene()
    b1 = inner_boundary(labels == 1)
    b2 = inner_boundary(labels == 2)
    as_dict = draw_qa(rgb, labels, numbers=False, flags={1: marks})
    as_list = draw_qa(rgb, labels, numbers=False,
                      flags=[{"label": 1, "flags": marks}, {"label": 2, "flags": []}])
    np.testing.assert_array_equal(as_dict, as_list)
    assert np.all(as_dict[b1] == OUTLINE_COLORS[key])
    assert np.all(as_dict[b2] == OUTLINE_COLORS["normal"])


def test_excluded_bbox_is_dashed_grey_rectangle():
    rgb = np.full(SHAPE + (3,), GRAY, dtype=np.uint8)
    labels = np.zeros(SHAPE, dtype=np.int32)
    bbox = [100, 60, 50, 40]                    # x, y, 너비, 높이(뺀 물체라 라벨에는 없음)
    out = draw_qa(rgb, labels, excluded=[{"reason": "small", "bbox": bbox}])
    grey = np.all(out == EXCLUDED_COLOR, axis=2)
    assert grey.any()
    ys, xs = np.nonzero(grey)
    style = qa_style(SHAPE, None)
    pad = style["line"] + style["halo"] + 1
    reach = pad + style["line"]
    # 회색 픽셀은 (늘린) 상자 둘레 근처에만 있습니다(이유 글자 'S' 는 상자 안 왼쪽 위 모서리).
    assert xs.min() >= bbox[0] - reach and xs.max() <= bbox[0] + bbox[2] - 1 + reach
    assert ys.min() >= bbox[1] - reach and ys.max() <= bbox[1] + bbox[3] - 1 + reach
    # 점선: 위쪽 변을 따라 회색과 아닌 곳이 번갈아 나옵니다.
    top_row = grey[bbox[1] - pad, bbox[0]:bbox[0] + bbox[2]]
    assert 0.2 < top_row.mean() < 0.8
    # 상자 한가운데는 그대로
    assert not changed(out, rgb)[80, 125]


def test_excluded_label_image_is_dashed_outline():
    rgb, labels = scene()
    ex = np.zeros(SHAPE, dtype=np.int32)
    ex[150:190, 40:120] = 1
    out = draw_qa(rgb, labels, numbers=False, excluded=ex)
    b = inner_boundary(ex == 1)
    on = np.all(out[b] == EXCLUDED_COLOR, axis=1)
    assert 0.2 < on.mean() < 0.8                 # 점선
    assert not changed(out, rgb)[170, 80]       # 안쪽은 그대로


def test_category_overlay_matches_hand_blend_and_skips_background():
    rgb = np.zeros(SHAPE + (3,), dtype=np.uint8)
    rgb[..., 0] = 100
    rgb[..., 1] = 50
    rgb[..., 2] = 200
    labels = np.zeros(SHAPE, dtype=np.int32)
    cat = np.zeros(SHAPE, dtype=np.uint8)       # 0 = 배경
    cat[20:80, 20:80] = 1                       # 범주 A(색 지정)
    cat[120:180, 150:250] = 2                   # 범주 B(기본 팔레트 첫 색)
    names = ["배경", "A", "B"]
    out = draw_qa(rgb, labels, category_labels=cat, category_names=names,
                  category_colors={"A": (0, 255, 0)}, alpha=0.25)
    # 손계산: round(원본 × 0.75 + 색 × 0.25)
    np.testing.assert_array_equal(out[50, 50], [75, 101, 150])
    pal = CATEGORY_PALETTE[0]
    want = [int(np.rint(v * 0.75 + c * 0.25)) for v, c in zip((100, 50, 200), pal)]
    np.testing.assert_array_equal(out[150, 200], want)
    # 배경 범주는 칠하지 않습니다
    np.testing.assert_array_equal(out[cat == 0], rgb[cat == 0])
    # alpha = 0 이면 그대로
    np.testing.assert_array_equal(
        draw_qa(rgb, labels, category_labels=cat, category_names=names, alpha=0.0), rgb)


def test_no_objects_returns_equal_copy():
    rgb = np.random.default_rng(1).integers(0, 256, size=SHAPE + (3,), dtype=np.uint8)
    out = draw_qa(rgb, np.zeros(SHAPE, dtype=np.int32), flags=[], excluded=[])
    np.testing.assert_array_equal(out, rgb)
    assert out is not rgb


def test_number_is_written_inside_ring_not_in_hole():
    shape = (240, 240)
    rgb = np.full(shape + (3,), GRAY, dtype=np.uint8)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    r2 = (xx + 0.5 - 120) ** 2 + (yy + 0.5 - 120) ** 2
    ring = (r2 <= 100 ** 2) & (r2 > 60 ** 2)
    labels = ring.astype(np.int32)
    out = draw_qa(rgb, labels, numbers=True)
    white = np.all(out == TEXT_COLOR, axis=2)
    assert white.any()
    ys, xs = np.nonzero(white)
    cy, cx = int(round(ys.mean())), int(round(xs.mean()))
    assert ring[cy, cx]                          # 번호의 가운데가 고리 조직 위
    assert not white[r2 <= 50 ** 2].any()        # 가운데 빈 곳에는 글자가 없음


def test_input_errors():
    rgb, labels = scene()
    with pytest.raises(ValueError):
        draw_qa(rgb, labels[:-1])
    with pytest.raises(ValueError):
        draw_qa(rgb.astype(np.float32), labels)
    with pytest.raises(ValueError):
        draw_qa(rgb, labels.astype(np.float64))
    with pytest.raises(ValueError):
        draw_qa(rgb, labels, alpha=1.5)
    with pytest.raises(ValueError):
        draw_qa(rgb, labels, category_labels=np.zeros(SHAPE, dtype=np.uint8))   # 이름 없음
    with pytest.raises(ValueError):
        draw_qa(rgb, labels, line_width=0)
    with pytest.raises(ValueError):
        draw_qa(rgb, labels, excluded=[{"reason": "edge"}])                     # bbox 없음


def test_style_scales_with_image_size():
    small = qa_style((400, 600), None)
    big = qa_style((14000, 9900), None)
    assert small["line"] == 2                    # max(2, round(600 / 1500))
    assert big["line"] == 9                      # round(14000 / 1500)
    assert 10.0 <= small["text_height"] <= 600 / 25.0
    assert big["text_height"] == pytest.approx(14000 / 40.0)
    # 물체가 작으면 선을 가늘게: 지름 30 px → floor(30 / 15) = 2
    assert qa_style((14000, 9900), 30.0)["line"] == 2
    assert qa_style((400, 600), None, line_width=5)["line"] == 5


def test_explicit_line_width_is_used():
    rgb, labels = scene()
    thin = changed(draw_qa(rgb, labels, numbers=False, line_width=1), rgb).sum()
    thick = changed(draw_qa(rgb, labels, numbers=False, line_width=6), rgb).sum()
    assert thick > thin
