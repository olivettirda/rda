"""plantimg.qa.draw_qa: QA 그림(윤곽·번호·주의 표시·뺀 물체·색 범주 지도). 디자인 기준은 docs/DESIGN.md 2.4.

기대값은 합성 장면의 정의(물체 픽셀, 경계에서의 유클리드 거리)와 손계산(섞기 식, 평균색)에서 가져옵니다.
- 윤곽(선 굵기 2 → 단위 u = 1): 흰 띠 = 물체 안 경계 픽셀(밖 픽셀과 거리 1) + 물체 밖에서 물체와 거리 1 인 픽셀.
  검은 띠 = 물체 밖에서 거리 2 까지 넓힌 띠에서 흰 띠를 뺀 것(바깥에만. DESIGN 2.4 '흰 선 2 px + 바깥 검은 선
  1 px'). 곧은 변을 가로지르면 밖에서부터 검 1 · 흰 2(밖 1 + 안 1) px 이고, 물체 안쪽에는 검은 선이 없습니다.
- 주의 물체는 같은 띠에서 흰 칸과 검은 칸이 번갈아 나옵니다(색으로 구분하지 않음).
"""

import math

import numpy as np
import pytest
from scipy import ndimage

from plantimg.qa import (
    EXCLUDED_TAGS,
    LABEL_BG_ALPHA,
    OUTLINE_COLORS,
    TEXT_COLOR,
    draw_qa,
    qa_style,
)

GRAY = 128
SHAPE = (200, 300)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
PILL_ON_GRAY = int(np.rint(GRAY * (1 - LABEL_BG_ALPHA)))      # 회색 바탕 위 알약 바탕 값(51)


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


def bands(obj, w_in, w_out, black):
    """정의대로의 흰 띠와 검은 띠(유클리드 거리. 영상 밖은 물체 밖으로 봄). 검은 띠는 흰 띠 바깥(물체 밖)에만."""
    padded = np.pad(obj, 1, constant_values=False)
    d_in = ndimage.distance_transform_edt(padded)[1:-1, 1:-1]       # 물체 픽셀 → 가장 가까운 밖 픽셀
    d_out = ndimage.distance_transform_edt(~obj)                   # 밖 픽셀 → 가장 가까운 물체 픽셀
    white = np.where(obj, d_in <= w_in, d_out <= w_out)
    full = np.where(obj, d_in <= w_in, d_out <= w_out + black)
    return white, full & ~white


def colour(img, c):
    return np.all(img == np.asarray(c, dtype=np.uint8), axis=2)


def bright(img):
    """알약 위 흰 글자 픽셀(작은 글자는 획 가장자리가 매끄럽게 섞이므로 200 이상을 글자로 봄)."""
    return np.all(img >= 200, axis=2)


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


def test_outline_is_white_line_with_black_outside_only_exactly():
    rgb, labels = scene()
    areas = [(labels == k).sum() for k in (1, 2)]
    style = qa_style(SHAPE, 2 * np.sqrt(np.median(areas) / np.pi))
    assert style["line"] == 2 and style["outline_white"] == 2 and style["outline_black"] == 1
    out = draw_qa(rgb, labels, numbers=False)
    white = np.zeros(SHAPE, dtype=bool)
    black = np.zeros(SHAPE, dtype=bool)
    for k in (1, 2):
        w, b = bands(labels == k, 1, 1, 1)
        white |= w
        black |= b
    assert colour(out, WHITE)[white].all()
    assert colour(out, BLACK)[black].all()
    # 그 밖의 픽셀은 하나도 바뀌지 않습니다(번호를 쓰지 않았으므로).
    np.testing.assert_array_equal(out[~(white | black)], rgb[~(white | black)])
    # 곧은 변을 가로지르면: (밖) 검 1 px · 흰 2 px(밖 1 + 안 1) · 물체 그대로(안쪽 검은 선 없음)
    np.testing.assert_array_equal(out[37:43, 70, 0], [GRAY, 0, 255, 255, GRAY, GRAY])
    np.testing.assert_array_equal(out[70, 107:113, 0], [GRAY, GRAY, 255, 255, 0, GRAY])   # 오른쪽 변(마지막 열 109)
    # 물체 안에는 검은 픽셀이 하나도 없습니다(검증 QA-3·V-01: 예전에는 안쪽에도 검은 선 1 px).
    assert not colour(out, BLACK)[labels > 0].any()
    # 경계 픽셀은 모두 보통 물체의 윤곽 색(흰색)
    b1 = inner_boundary(labels == 1)
    assert colour(out, OUTLINE_COLORS["normal"])[b1].all()


@pytest.mark.parametrize("line_width, unit", [(1, 1), (2, 1), (3, 1), (5, 2), (8, 4), (9, 4)])
def test_line_width_keeps_white_black_ratio_2_to_1(line_width, unit):
    style = qa_style((600, 900), None, line_width=line_width)
    assert style["line"] == line_width
    assert style["outline_black"] == style["halo"] == unit
    assert style["outline_white"] == 2 * unit
    rgb = np.full((300, 300, 3), GRAY, dtype=np.uint8)
    labels = np.zeros((300, 300), dtype=np.int32)
    labels[100:200, 100:200] = 1
    col = draw_qa(rgb, labels, numbers=False, line_width=line_width)[:, 150, 0]
    # 위 변(물체 첫 행 100)을 가로지르는 열: (밖) 검 u · 흰 2u(밖 u + 안 u) · 물체 그대로(안쪽 검은 선 없음)
    top = col[100 - 2 * unit - 1:100 + 2 * unit + 1]
    want = [GRAY] + [0] * unit + [255] * (2 * unit) + [GRAY] * (unit + 1)
    np.testing.assert_array_equal(top, want)


@pytest.mark.parametrize("marks", [["split"], ["edge"], ["split", "edge"]])
def test_caution_objects_get_white_black_dashed_outline_and_exclamation(marks):
    rgb, labels = scene()
    plain = draw_qa(rgb, labels, numbers=False)
    out = draw_qa(rgb, labels, numbers=False, flags={1: marks})
    as_list = draw_qa(rgb, labels, numbers=False, flags=[{"label": 1, "flags": marks}, {"label": 2, "flags": []}])
    np.testing.assert_array_equal(out, as_list)
    w1, b1 = bands(labels == 1, 1, 1, 1)
    band = w1 | b1
    # 점선도 같은 띠 안에만 그리고, 띠 안은 흰색과 검정뿐입니다(색으로 구분하지 않음).
    assert (colour(out, WHITE) | colour(out, BLACK))[band].all()
    # 흰 띠가 흰 칸과 검은 칸으로 번갈아 나옵니다.
    frac = colour(out, WHITE)[w1].mean()
    assert 0.3 < frac < 0.7, frac
    top = out[40, 30:110, 0]                     # 위 변의 흰 띠(물체 첫 행)
    runs = np.flatnonzero(np.diff(top.astype(int)) != 0)
    assert len(runs) >= 6                         # 여러 번 바뀜(점선 길이 8 px)
    assert set(np.unique(top)) == {0, 255}
    # 2번(보통)은 그대로, 1번 밖 다른 곳도 그대로
    w2, _ = bands(labels == 2, 1, 1, 1)
    assert colour(out, WHITE)[w2].all()
    inside = labels == 1
    rest = ~band & ~inside                        # 1번 안에는 '!' 알약이 있으므로 뺍니다
    np.testing.assert_array_equal(out[rest], plain[rest])
    # 번호를 쓰지 않아도 주의 물체에는 '!' 알약이 있습니다(물체 안 어두운 알약 바탕 + 밝은 글자).
    assert (out[inside][:, 0] == PILL_ON_GRAY).sum() > 20
    assert bright(out)[inside].sum() > 5


def test_exclamation_is_added_next_to_number():
    rgb, labels = scene()
    plain = draw_qa(rgb, labels)
    flagged = draw_qa(rgb, labels, flags={1: ["split"]})
    unknown = draw_qa(rgb, labels, flags={1: ["모르는 표시"]})
    np.testing.assert_array_equal(unknown, plain)
    inside = labels == 1

    def width(img):
        m = (img[..., 0] == PILL_ON_GRAY) & inside
        xs = np.nonzero(m)[1]
        return xs.max() - xs.min() + 1
    assert width(flagged) > width(plain)          # '1!' 알약이 '1' 알약보다 넓음
    for img in (plain, flagged):
        assert bright(img)[inside].sum() > 5


def test_excluded_bbox_is_thin_short_dashed_rectangle_with_korean_reason():
    assert EXCLUDED_TAGS == {"edge": "테두리", "small": "작음"}
    rgb = np.full(SHAPE + (3,), GRAY, dtype=np.uint8)
    labels = np.zeros(SHAPE, dtype=np.int32)
    bbox = [100, 60, 50, 40]                    # x, y, 너비, 높이(뺀 물체라 라벨에는 없음)
    out = draw_qa(rgb, labels, excluded=[{"reason": "small", "bbox": bbox}])
    no_tag = draw_qa(rgb, labels, excluded=[{"reason": "모름", "bbox": bbox}])
    edge = draw_qa(rgb, labels, excluded=[{"reason": "edge", "bbox": bbox}])
    style = qa_style(SHAPE, None)
    assert style["excluded_white"] < style["outline_white"] and style["excluded_dash"] < style["dash"]
    e_in, eb = (style["excluded_white"] + 1) // 2, style["excluded_black"]
    pad = e_in + eb + 1
    x0, y0 = bbox[0] - pad, bbox[1] - pad
    x1, y1 = bbox[0] + bbox[2] - 1 + pad, bbox[1] + bbox[3] - 1 + pad
    rect = np.zeros(SHAPE, dtype=bool)
    rect[y0:y1 + 1, x0:x1 + 1] = True
    w, b = bands(rect, e_in, style["excluded_white"] // 2, eb)
    # 이유 알약이 없는 그림에서: 바뀐 곳은 사각형 띠뿐이고, 띠는 흰색·검정뿐입니다.
    diff = changed(no_tag, rgb)
    assert diff.any() and not diff[~(w | b)].any()
    assert (colour(no_tag, WHITE) | colour(no_tag, BLACK))[w | b].all()
    # 흰 칸은 짧게 끊깁니다(위 변 흰 띠에서 흰 칸이 이어지는 길이 ≤ 뺀 물체 점선 길이 + 1).
    top = colour(no_tag, WHITE)[y0, x0:x1 + 1]
    assert 0.2 < top.mean() < 0.8
    runs = np.diff(np.flatnonzero(np.diff(np.concatenate([[0], top.astype(int), [0]])) != 0))[::2]
    assert runs.max() <= style["excluded_dash"] + 1
    # 이유 알약: 상자 안 왼쪽 위. '테두리' 알약이 '작음' 알약보다 넓습니다.
    def pill_width(img):
        m = (img[..., 0] == PILL_ON_GRAY)
        xs = np.nonzero(m)[1]
        return xs.max() - xs.min() + 1
    assert pill_width(edge) > pill_width(out)
    ys, xs = np.nonzero(out[..., 0] == PILL_ON_GRAY)
    assert ys.min() >= bbox[1] and xs.min() >= bbox[0]
    assert bright(out)[bbox[1]:bbox[1] + 20, bbox[0]:bbox[0] + 40].sum() > 5     # 이유 글자
    # 상자 한가운데 아래쪽은 그대로
    assert not changed(out, rgb)[90, 125]


def test_excluded_label_image_is_thin_dashed_outline():
    rgb, labels = scene()
    ex = np.zeros(SHAPE, dtype=np.int32)
    ex[150:190, 40:120] = 1
    out = draw_qa(rgb, labels, numbers=False, excluded=ex)
    plain = draw_qa(rgb, labels, numbers=False)
    style = qa_style(SHAPE, 2 * np.sqrt(np.median([(labels == k).sum() for k in (1, 2)]) / np.pi))
    ew, eb = style["excluded_white"], style["excluded_black"]
    w, b = bands(ex == 1, (ew + 1) // 2, ew // 2, eb)
    assert (colour(out, WHITE) | colour(out, BLACK))[w | b].all()
    assert 0.2 < colour(out, WHITE)[w].mean() < 0.8                # 점선
    np.testing.assert_array_equal(out[~(w | b)], plain[~(w | b)])  # 띠 밖은 뺀 물체가 없을 때와 같음
    # 보통 윤곽보다 가늘다: 흰 띠 넓이가 같은 물체의 보통 윤곽 흰 띠보다 작습니다.
    w_normal, _ = bands(ex == 1, 1, 1, 1)
    assert w.sum() < w_normal.sum()
    assert not changed(out, rgb)[170, 80]       # 안쪽은 그대로


def category_scene():
    rgb = np.zeros(SHAPE + (3,), dtype=np.uint8)
    rng = np.random.default_rng(5)
    rgb[...] = rng.integers(0, 256, size=SHAPE + (3,), dtype=np.uint8)
    labels = np.zeros(SHAPE, dtype=np.int32)
    cat = np.zeros(SHAPE, dtype=np.uint8)       # 0 = 배경
    cat[100:160, 100:160] = 1                   # 범주 A(색 지정)
    cat[120:190, 200:290] = 2                   # 범주 B(색 없음 → 원본 평균색)
    return rgb, labels, cat, ["배경", "A", "B"]


def test_category_map_paints_sample_colour_as_is_by_default():
    rgb, labels, cat, names = category_scene()
    out = draw_qa(rgb, labels, category_labels=cat, category_names=names, category_colors={"A": (0, 255, 0)},
                  notice_area="overlay")
    assert colour(out, (0, 255, 0))[cat == 1].all()                     # 표본색 그대로(불투명)
    b = cat == 2
    mean_b = [int(np.floor(rgb[b][:, ch].astype(np.int64).sum() / b.sum() + 0.5)) for ch in range(3)]
    assert colour(out, mean_b)[b].all()                                 # 색이 없으면 원본 평균색(새 색 아님)
    # 배경 범주는 칠하지 않습니다(왼쪽 위 안내 상자 자리는 빼고 봅니다).
    keep = (cat == 0)
    keep[:80, :] = False
    np.testing.assert_array_equal(out[keep], rgb[keep])
    # 안내 상자: 왼쪽 위에 범주 이름 줄이 있어 어두워진 곳과 흰 글자가 있습니다.
    assert changed(out, rgb)[:60, :120].any()


def test_category_alpha_blend_and_zero():
    rgb, labels, cat, names = category_scene()
    out = draw_qa(rgb, labels, category_labels=cat, category_names=names,
                  category_colors={"A": (0, 255, 0)}, alpha=0.25, notice_area="overlay")
    sel = cat == 1
    want = np.rint(rgb[sel].astype(np.float64) * 0.75 + np.array([0, 255, 0]) * 0.25).astype(np.uint8)
    np.testing.assert_array_equal(out[sel], want)                       # 손계산: round(원본 × 0.75 + 색 × 0.25)
    b = cat == 2
    mean_b = np.array([np.floor(rgb[b][:, ch].astype(np.int64).sum() / b.sum() + 0.5) for ch in range(3)])
    want_b = np.rint(rgb[b].astype(np.float64) * 0.75 + mean_b * 0.25).astype(np.uint8)
    np.testing.assert_array_equal(out[b], want_b)
    # alpha = 0 이면 그대로(칠하지 않고 안내 상자에도 범주를 쓰지 않음)
    np.testing.assert_array_equal(
        draw_qa(rgb, labels, category_labels=cat, category_names=names, alpha=0.0), rgb)


def test_category_without_pixels_or_colour_is_skipped_and_background_names():
    rgb, labels, cat, _ = category_scene()
    names = ["흙", "A", "B", "빈 범주"]
    out = draw_qa(rgb, labels, category_labels=cat, category_names=names, category_background="흙",
                  notice_area="overlay")
    keep = cat == 0
    keep[:80, :] = False
    np.testing.assert_array_equal(out[keep], rgb[keep])                 # '흙' 을 배경으로 봄
    assert changed(out, rgb)[cat == 1].any()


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
    text = bright(out) & (r2 < 96 ** 2)      # 바깥 윤곽의 흰 선(반지름 100 근처)을 뺀 밝은 픽셀 = 번호 글자
    assert text.sum() > 5
    ys, xs = np.nonzero(text)
    cy, cx = int(round(ys.mean())), int(round(xs.mean()))
    assert ring[cy, cx]                          # 번호의 가운데가 고리 조직 위
    assert not bright(out)[r2 <= 58 ** 2].any()   # 가운데 빈 곳에는 글자도 선도 없음(구멍 둘레는 그리지 않음)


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
    with pytest.raises(ValueError):
        draw_qa(rgb, labels, banner="첫 줄\n둘째 줄")                           # 줄바꿈


def test_style_scales_with_image_size():
    small = qa_style((400, 600), None)
    big = qa_style((14000, 9900), None)
    # 선 굵기 기준(검증 QA-6, 사용자 결정 2026-12-08): 긴 변 1600 px 로 볼 때 흰 선 2 px.
    # 예전 기대값은 round(긴 변 / 1500) 규칙의 2 와 9 였습니다(9900 × 14000 → 9).
    assert small["line"] == 2                    # max(2, 반올림(2 × 600 / 1600))
    assert big["line"] == 18                     # 반올림(2 × 14000 / 1600) = 반올림(17.5)
    assert 10.0 <= small["text_height"] <= 600 / 25.0
    assert big["text_height"] == pytest.approx(14000 / 40.0)
    # 물체가 작으면 선을 가늘게: 지름 30 px → floor(30 / 15) = 2
    assert qa_style((14000, 9900), 30.0)["line"] == 2
    assert qa_style((400, 600), None, line_width=5)["line"] == 5
    # 글자 크기(em, px)는 글자 높이를 반올림한 값이고 11 px 아래로 내려가지 않습니다.
    assert small["font_px"] == max(11, int(np.floor(small["text_height"] + 0.5)))
    assert big["font_px"] == 350
    assert qa_style((50, 60), 4.0)["font_px"] == 11 and qa_style((50, 60), 4.0)["tag_font_px"] == 11
    for s in (small, big):
        assert s["outline_white"] == 2 * s["outline_black"]


def test_explicit_line_width_is_used():
    rgb, labels = scene()
    thin = changed(draw_qa(rgb, labels, numbers=False, line_width=1), rgb).sum()
    thick = changed(draw_qa(rgb, labels, numbers=False, line_width=6), rgb).sum()
    assert thick > thin


# ---------------------------------------------------------------------------
# 검증 QA-3·V-01 회귀: 점선 윤곽과 뺀 물체 점선도 검은 선은 바깥에만 있습니다.
# ---------------------------------------------------------------------------

def test_dashed_and_excluded_outlines_put_black_only_outside(monkeypatch):
    rgb, labels = scene()
    _, out = pills_changed(monkeypatch, rgb, labels, numbers=False, flags={1: ["split"], 2: ["edge"]},
                           bare_only=True)                       # '!' 알약을 뺀 그림(윤곽만)
    for k in (1, 2):
        w, b = bands(labels == k, 1, 1, 1)
        assert not (b & (labels == k)).any()                 # 정의: 검은 띠는 물체 밖
        assert colour(out, BLACK)[b].all()
        deep = (labels == k) & ~w                            # 흰 띠(점선 자리)보다 안쪽은 그대로
        np.testing.assert_array_equal(out[deep], rgb[deep])
    # 뺀 물체(라벨 영상): 점선 띠 안쪽은 그대로이고, 검은 픽셀은 물체 밖에만 있습니다.
    ex = np.zeros(SHAPE, dtype=np.int32)
    ex[150:190, 40:120] = 1
    plain = draw_qa(rgb, labels, numbers=False)
    out = draw_qa(rgb, labels, numbers=False, excluded=ex)
    style = qa_style(SHAPE, 2 * np.sqrt(np.median([(labels == k).sum() for k in (1, 2)]) / np.pi))
    w, b = bands(ex == 1, (style["excluded_white"] + 1) // 2, style["excluded_white"] // 2, style["excluded_black"])
    newly_black = colour(out, BLACK) & ~colour(plain, BLACK)
    assert newly_black.any() and not (newly_black & (ex == 1) & ~w).any()


# ---------------------------------------------------------------------------
# 검증 QA-2 회귀: 번호 알약이 작은 물체(분리 의심 쐐기 조각 포함)를 다 가리지 않습니다.
# ---------------------------------------------------------------------------

def disk(shape, cx, cy, r):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    return (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= r * r


def small_object_scene():
    """400 × 600 회색 바탕: 보통 낟알 크기 원 6개(1~6번), 아주 작은 물체(7번, 16 px), 작은 네모(8번, 400 px),
    세 원 사이의 쐐기 조각 모양 삼각형(9번, 분리 의심)."""
    shape = (400, 600)
    rgb = np.full(shape + (3,), GRAY, dtype=np.uint8)
    labels = np.zeros(shape, dtype=np.int32)
    for k, (cx, cy) in enumerate([(80, 80), (200, 80), (320, 80), (80, 300), (200, 300), (320, 300)], start=1):
        labels[disk(shape, cx, cy, 30)] = k
    labels[200:204, 450:454] = 7
    labels[100:120, 480:500] = 8
    tri = np.zeros(shape, dtype=np.uint8)
    import cv2
    cv2.fillPoly(tri, [np.array([[420, 250], [470, 250], [445, 290]], dtype=np.int32)], 1)
    labels[tri > 0] = 9
    rgb[labels > 0] = (196, 160, 104)
    return rgb, labels


def pills_changed(monkeypatch, rgb, labels, bare_only=False, **kw):
    """알약이 바꾼 픽셀: 알약을 그리지 않은 그림(qa._draw_pill 을 막음)과 다른 곳.

    돌려주는 값: (그림, 알약이 바꾼 픽셀). bare_only 이면 (None, 알약을 그리지 않은 그림)."""
    from plantimg import qa
    with monkeypatch.context() as m:
        m.setattr(qa, "_draw_pill", lambda *a, **k: None)
        bare = draw_qa(rgb, labels, **kw)
    if bare_only:
        return None, bare
    out = draw_qa(rgb, labels, **kw)
    return out, changed(out, bare)


def test_number_pill_does_not_hide_most_of_any_object(monkeypatch):
    from plantimg import qa
    rgb, labels = small_object_scene()
    flags = {9: ["split", qa.SUSPECT_FLAG]}
    out, by_pill = pills_changed(monkeypatch, rgb, labels, flags=flags)
    for k in range(1, 10):
        obj = labels == k
        limit = qa.SUSPECT_MAX_COVER if k == 9 else qa.PILL_MAX_COVER
        assert by_pill[obj].mean() <= limit, (k, by_pill[obj].mean())
    # 아주 작은 7번은 알약이 물체 밖 옆에 있어 물체 픽셀이 하나도 가려지지 않습니다.
    assert not by_pill[labels == 7].any()
    # 보통 크기(1~6번)의 번호는 예전처럼 물체 가운데 qa_style 크기 그대로입니다.
    shapes = qa._object_shapes(labels)
    style = qa_style(labels.shape, 2 * np.sqrt(np.median([a for *_, a in shapes]) / np.pi))
    _, pills = qa._place_labels(labels, shapes, qa._flags_by_label(flags), True, style)
    rects = {t: r for t, r, _ in pills}
    for k in range(1, 7):
        x, y, w, h, f = rects[str(k)]
        assert f == style["font_px"]
        anchor = [a for kk, _, a, _ in shapes if kk == k][0]
        assert abs(x + w / 2.0 - (anchor[0] + 0.5)) <= 1 and abs(y + h / 2.0 - (anchor[1] + 0.5)) <= 1
    # 모든 번호 글자는 다 보입니다(글자가 다 덮은 픽셀은 255). 11 px 아래로 줄이지 않습니다.
    for text, (x, y, w, h, f), _ in pills:
        assert f >= qa.MIN_FONT_PX
        mask, _, _ = qa._text_ink(text, f, 600)
        gh, gw = mask.shape
        gx, gy = x + (w - gw) // 2, y + (h - gh) // 2
        assert np.all(out[gy:gy + gh, gx:gx + gw][mask == 255] == 255), text
    # 7번 알약은 7번 옆(윤곽 띠 바깥, 알약 높이 두 배 안)에 있습니다.
    x, y, w, h, f = rects["7"]
    assert not (labels[y:y + h, x:x + w] == 7).any()
    assert max(450 - (x + w), x - 453, 200 - (y + h), y - 203) <= 2 * h


def test_tiny_object_pill_on_small_image_goes_beside_the_object(monkeypatch):
    """200 × 300 에서 13 px 물체(검증 QA-2 의 11번)는 11 px 알약보다 작으므로 알약을 물체 밖에 둡니다."""
    shape = (200, 300)
    rgb = np.full(shape + (3,), GRAY, dtype=np.uint8)
    labels = np.zeros(shape, dtype=np.int32)
    labels[disk(shape, 80, 120, 14)] = 1
    labels[disk(shape, 160, 120, 14)] = 2
    labels[disk(shape, 240, 120, 2)] = 3
    assert (labels == 3).sum() == 12
    out, by_pill = pills_changed(monkeypatch, rgb, labels)
    assert not by_pill[labels == 3].any()
    near = np.zeros(shape, dtype=bool)
    near[100:140, 220:290] = True
    assert (bright(out) & near & (labels == 0)).sum() > 5         # '3' 글자는 물체 옆에 보입니다


# ---------------------------------------------------------------------------
# 검증 QA-1 회귀: 안내 상자가 번호·'!'·뺀 물체 이유 알약을 덮지 않고, 글자끼리 겹치지 않습니다.
# ---------------------------------------------------------------------------

NO_SCALE = "축척 없음: 길이·면적이 px 단위입니다"


def box_scene():
    """1100 × 1600 밝은 바탕. 1번·2번(분리)과 뺀 물체 하나가 왼쪽 위 안내 상자 자리에 있습니다."""
    import cv2
    shape = (1100, 1600)
    rgb = np.full(shape + (3,), 245, dtype=np.uint8)
    labels = np.zeros(shape, dtype=np.int32)
    cv2.ellipse(labels, (300, 60), (70, 30), 0, 0, 360, 1, -1)
    cv2.ellipse(labels, (700, 60), (70, 30), 0, 0, 360, 2, -1)
    cv2.ellipse(labels, (900, 600), (70, 30), 0, 0, 360, 3, -1)
    rgb[labels > 0] = (196, 160, 104)
    excluded = [{"reason": "edge", "bbox": [100, 20, 60, 40]}]
    return rgb, labels, {2: ["split"]}, excluded


def planned(labels, flags, numbers, excluded, banner):
    """draw_qa(notice_area='overlay') 와 같은 규칙으로 정한 알약 자리 (뺀 물체 이유 알약, 번호 알약)와 안내 상자
    배치. 뺀 물체 이유 알약에는 draw_qa 처럼 뺀 물체 경계 상자(옮길 때의 기준)를 셋째 원소로 넘깁니다."""
    from plantimg import qa
    shapes = qa._object_shapes(labels)
    style = qa_style(labels.shape, 2 * np.sqrt(np.median([a for *_, a in shapes]) / np.pi))
    lay = qa._notice_layout(labels.shape, qa._check_banner(banner), [])
    e_in, eb = (style["excluded_white"] + 1) // 2, style["excluded_black"]
    pad = e_in + eb + 1
    tags = []
    for item in excluded:
        x, y = item["bbox"][:2]
        tag = EXCLUDED_TAGS[item["reason"]]
        tw, th, _ = qa._pill_size(tag, style["tag_font_px"])
        corner = (max(0, x - pad) + pad, max(0, y - pad) + pad)
        w, h = item["bbox"][2:]
        tags.append((tag, qa._pill_rect(labels.shape, tag, (corner[0] + tw / 2.0, corner[1] + th / 2.0),
                                         style["tag_font_px"]), (x, y, x + w - 1, y + h - 1)))
    tags, pills = qa._place_labels(labels, shapes, qa._flags_by_label(flags), numbers, style, tags, lay)
    return lay, tags + [(t, r) for t, r, _ in pills]


@pytest.mark.parametrize("numbers", [True, False])
def test_pills_are_moved_off_the_notice_box_and_inks_do_not_overlap(numbers):
    from plantimg import qa
    rgb, labels, flags, excluded = box_scene()
    lay, items = planned(labels, flags, numbers, excluded, [NO_SCALE])
    x0, y0, x1, y1 = lay["box"]
    assert (labels[y0:y1, x0:x1] == 1).any() and (labels[y0:y1, x0:x1] == 2).any()    # 상자가 물체를 덮는 장면
    texts = [t for t, _ in items]
    assert texts == (["테두리", "1", "2!", "3"] if numbers else ["테두리", "!"])
    out = draw_qa(rgb, labels, numbers=numbers, flags=flags, excluded=excluded, banner=NO_SCALE,
                  notice_area="overlay")
    for text, (x, y, w, h, f) in items:
        assert not qa._rects_overlap((x, y, w, h), (x0, y0, x1 - x0, y1 - y0)), text
        assert 0 <= x and x + w <= labels.shape[1] and 0 <= y and y + h <= labels.shape[0]
        mask, _, _ = qa._text_ink(text, f, 600)
        gh, gw = mask.shape
        gx, gy = x + (w - gw) // 2, y + (h - gh) // 2
        assert np.all(out[gy:gy + gh, gx:gx + gw][mask == 255] == 255), text      # 알약 글자는 다 보임
    # 상자 안에서 255 인 픽셀은 상자 글자뿐입니다(물체가 없는 같은 바탕에 상자만 그린 것과 같음).
    alone = draw_qa(np.full_like(rgb, 245), np.zeros_like(labels), banner=NO_SCALE, notice_area="overlay")
    inside = np.zeros(labels.shape, dtype=bool)
    inside[y0:y1, x0:x1] = True
    np.testing.assert_array_equal(colour(out, WHITE) & inside, colour(alone, WHITE) & inside)
    # 옮긴 알약은 자기 물체 가까이 있습니다: 알약과 물체 경계 상자 사이 빈칸이 상자 바깥까지의 거리 +
    # PILL_UNDER_MOVE_MAX × 알약 높이 이하. 다 가린 1번은 상자 바로 아래 같은 x 자리, 오른쪽 끝이 상자 밖으로
    # 나온 2번은 상자 오른쪽의 보이는 부분 옆(빈칸 0)입니다.
    gap_box = qa._box_gap(lay)
    for text, (x, y, w, h, f) in items:
        if text in ("1", "2!", "!"):
            k = int(text[0]) if numbers else 2
            ys, xs = np.nonzero(labels == k)
            dx = max(0, xs.min() - (x + w), x - (xs.max() + 1))
            dy = max(0, ys.min() - (y + h), y - (ys.max() + 1))
            outside = min(y1 + gap_box - ys.min(), x1 + gap_box - xs.min())     # 상자(와 여유) 바깥까지
            assert math.hypot(dx, dy) <= outside + qa.PILL_UNDER_MOVE_MAX * h, text
            if k == 1:
                assert xs.min() <= x + w / 2.0 <= xs.max() and y1 <= y <= y1 + 3 * lay["margin"]
            else:
                assert x >= x1 + gap_box and math.hypot(dx, dy) == 0
