"""좁고 긴 사진의 QA 그림: 'below' 여백의 크기·줄 넘김과 번호 알약 크기(검증 QA-R3-1, QA-R3-2, VR3-01).

예전(이 시험을 더하기 전)에는
- 'below' 여백 글자 크기를 '사진 + 여백' 의 긴 변으로 정해, 좁은 사진에서 줄이 넘쳐 여백이 커지면 글자가 커지고
  글자가 커지면 또 줄이 넘치는 되먹임이 생겼습니다. 3500 × 120 사진에 주의 2줄이 여백 6147 px(사진의 1.76배),
  글자 97 px, 40행('주의' 라벨만 한 줄, 그다음 '축', '척' 처럼 한 글자씩)이었고, '주의' 라벨 잉크가 오른쪽 끝에
  닿아 잘렸습니다. 5000 × 400 에 주의 3 + 범주 3 은 여백 19095 px, 글자 195 px 였습니다.
- 번호 알약 글자를 영상 긴 변 / 25 까지 키워, 너비 120 px 사진의 너비 80 px 긴 물체에 175 × 175 px 알약이
  사진 밖으로 55 px 잘리고 물체 위끝(y 200)보다 위(y 152)로 나갔습니다.

지금 규칙(plantimg/qa.py)
- 여백 글자 f = max(11, ceil(13 × 사진 긴 변 / 1200))(여백 높이는 넣지 않음). 라벨 옆 줄에 '가' 12 자
  (NOTICE_BELOW_LINE_CHARS)가 들지 않으면 들 때까지 줄입니다(11 px 까지).
- 낱말 사이에서만 줄을 바꿉니다(DESIGN 3장 keep-all). 11 px 에서도 여백 너비에 낱말이 들지 않는 아주 좁은 사진만
  낱말 안에서 고르게 나누고, 줄 너비가 '가' 4 자(NOTICE_BELOW_MIN_LINE_CHARS)도 안 되면 여백을 붙이지 않습니다.
- 번호 알약 높이 ≤ 물체 짧은 축(가운데 픽셀에서 네 방향으로 이어진 길이 가운데 가장 짧은 것 × 2 + 1),
  알약 너비·높이 ≤ 사진 너비·높이 - 2.
"""

import math

import numpy as np
import pytest

from plantimg import qa
from plantimg.pipeline import NO_SCALE_BANNER
from plantimg.qa import draw_qa, make_preview, notice_plan

MIDTONE_LEAF = "흐린 테두리가 '병반' 범주로 잡힐 수 있습니다"
CAUTIONS = [NO_SCALE_BANNER, "흐린 테두리가 '배' 범주로 잡힐 수 있습니다",
            "분리 조각 2개는 낟알이 아닐 수 있습니다(번호 옆 ?)"]
CATEGORY_NAMES = ["배유", "배", "겨"]
CATEGORY_COLORS = {"배유": (230, 220, 180), "배": (200, 170, 60), "겨": (150, 110, 60)}


def caution_pieces(rows):
    """notice rows 에서 주의마다 줄 조각 목록(라벨 줄부터 다음 라벨 줄 앞까지)."""
    out = []
    for kind, text in rows:
        if kind in ("label", "label_only"):
            out.append([text] if text else [])
        elif kind == "cont" and out:
            out[-1].append(text)
    return out


def assert_keep_all(pieces, source):
    """줄 조각을 빈칸으로 이으면 원래 글이고, 어느 조각도 낱말 안에서 끊기지 않았습니다."""
    assert " ".join(pieces) == source
    words = source.split()
    for piece in pieces:
        for word in piece.split():
            assert word in words, (piece, source)


def no_single_syllable_cut(rows, sources):
    """한 글자 줄이 있으면 그 글자는 원래 글에서도 한 글자 낱말이어야 합니다(한 글자씩 끊지 않음)."""
    words = {w for s in sources for w in s.split()}
    return all(len(t) != 1 or t in words for _, t in rows if t)


def leaf_strip(shape, box):
    """회색 바탕에 녹색 긴 물체 하나(box = (y0, y1, x0, x1), 끝 제외)."""
    rgb = np.full(shape + (3,), 235, dtype=np.uint8)
    lab = np.zeros(shape, dtype=np.int32)
    y0, y1, x0, x1 = box
    lab[y0:y1, x0:x1] = 1
    rgb[y0:y1, x0:x1] = (70, 140, 50)
    return rgb, lab


# ---------------------------------------------------------------------------
# QA-R3-1: 3500 × 120 잎 띠
# ---------------------------------------------------------------------------

def test_narrow_leaf_margin_is_small_and_wraps_between_words():
    shape = (3500, 120)
    banner = [NO_SCALE_BANNER, MIDTONE_LEAF]
    p = notice_plan(shape, banner, [], "below")
    assert p["drawn"] is True
    assert p["height"] <= 0.1 * shape[0]                    # 예전 6147 px(사진의 1.76배)
    assert p["font_px"] == qa.MIN_FONT_PX                   # 예전 97 px
    kinds = [k for k, _ in p["rows"]]
    assert "label_only" not in kinds                        # 라벨 옆에 낱말이 들어감
    pieces = caution_pieces(p["rows"])
    assert len(pieces) == 2
    for got, source in zip(pieces, banner):
        assert_keep_all(got, source)
    assert no_single_syllable_cut(p["rows"], banner)        # 예전 '축', '척', '없', '음' …


def test_narrow_leaf_label_ink_is_inside_the_picture():
    shape = (3500, 120)
    rgb = np.full(shape + (3,), 30, dtype=np.uint8)
    lab = np.zeros(shape, dtype=np.int32)
    lab[1000:2500, 40:80] = 1
    banner = [NO_SCALE_BANNER, MIDTONE_LEAF]
    info = {}
    out = draw_qa(rgb, lab, banner=banner, info=info)
    margin = out[shape[0]:]
    assert out.shape[0] == shape[0] + info["notice_height"] and info["notice_height"] <= shape[0]
    dark = margin.astype(int).sum(axis=2) < 300
    cols = np.nonzero(dark.any(axis=0))[0]
    lay = qa._below_layout(shape, banner)
    assert cols.size and cols.min() >= lay["pad_x"] - 1 and cols.max() <= shape[1] - lay["pad_x"]
    # 첫 '주의' 라벨: 라벨 칸 안에 잉크가 있고 오른쪽 끝(W - 1)에 닿지 않습니다(예전 열 13~119 로 잘림).
    row = lay["rows"][0]
    band = dark[row["top"]:row["top"] + lay["pitch"]]
    label_cols = np.nonzero(band[:, :row["text_x"]].any(axis=0))[0]
    assert label_cols.size and label_cols.max() < row["text_x"] and not band[:, -1].any()


# ---------------------------------------------------------------------------
# 지적이 고른 좁은 크기들(가로 W 가 아주 좁은 것 포함): 여백 ≤ 사진 높이, 잉크는 사진 너비 안
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("shape", [(3500, 120), (300, 30), (1000, 50)])
def test_narrow_shapes_margin_bounded_and_ink_inside(shape):
    H, W = shape
    rgb = np.full(shape + (3,), 30, dtype=np.uint8)
    lab = np.zeros(shape, dtype=np.int32)
    cat = np.zeros(shape, dtype=np.int32)
    for j in range(3):
        cat[H * (j + 1) // 5:H * (j + 2) // 5, W // 4:W - W // 4] = j + 1
    info = {}
    out = draw_qa(rgb, lab, banner=CAUTIONS, category_labels=cat, category_names=["배경"] + CATEGORY_NAMES,
                  category_colors=CATEGORY_COLORS, info=info)
    margin_h = out.shape[0] - H
    assert margin_h == info["notice_height"] <= H
    p = notice_plan(shape, CAUTIONS, CATEGORY_NAMES)
    assert p["height"] == margin_h and p["drawn"] == info["notice_drawn"]
    if not info["notice_drawn"]:
        assert margin_h == 0 and np.array_equal(out, rgb)            # 쓰지 못하면 여백도 범주 색도 없음
        return
    margin = out[H:]
    dark = margin.astype(int).sum(axis=2) < 300
    assert not dark[:, 0].any() and not dark[:, W - 1].any()        # 글자·라벨이 양 끝에 닿아 잘리지 않음
    assert no_single_syllable_cut(p["rows"], CAUTIONS + CATEGORY_NAMES)


def test_width_30_is_too_narrow_and_says_so():
    p = notice_plan((300, 30), CAUTIONS, CATEGORY_NAMES)
    assert p["drawn"] is False and p["height"] == 0 and p["rows"] == []


@pytest.mark.parametrize("width", [50, 120, 400, 1200])
def test_margin_never_shrinks_when_the_photo_gets_taller(width):
    """여백 높이는 사진 높이에 대해 줄지 않습니다(예전 W=120: H 3500 → 13511 px, 6000 → 7065 px).
    사진 높이 1000 px 이상에서는 여백이 사진 높이보다 작습니다."""
    prev = 0
    for H in list(range(100, 3000, 173)) + list(range(3000, 20001, 1213)):
        h = notice_plan((H, width), CAUTIONS, CATEGORY_NAMES)["height"]
        assert h >= prev, (H, prev, h)
        if H >= 1000:
            assert h < H, (H, h)
        prev = h


# ---------------------------------------------------------------------------
# VR3-01: (5000, 400), (7016, 600), (14031, 1200)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("shape, n_cautions, n_cats", [((5000, 400), 3, 3), ((7016, 600), 2, 0),
                                                       ((14031, 1200), 2, 0), ((14000, 1500), 3, 3),
                                                       ((3000, 250), 3, 3)])
def test_strip_scans_have_bounded_margin_and_whole_word_lines(shape, n_cautions, n_cats):
    banner, cats = CAUTIONS[:n_cautions], CATEGORY_NAMES[:n_cats]
    p = notice_plan(shape, banner, cats)
    assert p["drawn"] is True
    assert p["height"] <= 0.2 * shape[0]                            # 예전 (5000, 400) 19095 px = 3.8배
    f_photo = max(qa.MIN_FONT_PX, math.ceil(qa.NOTICE_PREVIEW_FONT_PX * max(shape) / qa.NOTICE_PREVIEW_SIDE - 1e-9))
    assert qa.MIN_FONT_PX <= p["font_px"] <= f_photo                 # 예전 (5000, 400) 195 px > 식 55 px
    pieces = caution_pieces(p["rows"])
    assert len(pieces) == len(banner)
    for got, source in zip(pieces, banner):
        assert_keep_all(got, source)
    assert no_single_syllable_cut(p["rows"], banner + cats)


@pytest.mark.parametrize("shape", [(5000, 400), (7016, 600), (14031, 1200), (3000, 250)])
def test_strip_font_is_photo_rule_capped_by_twelve_characters_per_line(shape):
    """f = 사진 긴 변 식의 값을 라벨 옆 줄에 '가' 12 자가 드는 가장 큰 크기로 줄인 것입니다."""
    H, W = shape
    p = notice_plan(shape, CAUTIONS, CATEGORY_NAMES)
    f = p["font_px"]
    f_photo = max(qa.MIN_FONT_PX, math.ceil(qa.NOTICE_PREVIEW_FONT_PX * max(shape) / qa.NOTICE_PREVIEW_SIDE - 1e-9))

    def line(fs):
        m = qa._below_metrics(fs, W)
        return qa._below_text_x(W, m, True, True)[1]

    need = lambda fs: qa.NOTICE_BELOW_LINE_CHARS * qa._text_width("가", fs, 400)
    assert f < f_photo                                              # 이 좁은 크기들은 모두 줄 너비로 묶임
    assert line(f) >= need(f) and line(f + 1) < need(f + 1)


def test_strip_figure_preview_still_shows_the_photo():
    """5000 × 400 그림(주의 3 + 범주 3)을 make_preview(1200)로 줄여도 사진 부분이 보입니다(예전 (1200, 14, 3))."""
    shape = (5000, 400)
    rgb, lab = leaf_strip(shape, (300, 4700, 120, 280))
    cat = np.zeros(shape, dtype=np.int32)
    cat[300:2000, 120:280] = 1
    cat[2000:3500, 120:280] = 2
    cat[3500:4700, 120:280] = 3
    info = {}
    out = draw_qa(rgb, lab, banner=CAUTIONS, category_labels=cat, category_names=["배경"] + CATEGORY_NAMES,
                  category_colors=CATEGORY_COLORS, info=info)
    assert out.shape[0] - shape[0] == info["notice_height"] <= 0.1 * shape[0]
    small = make_preview(out, qa.NOTICE_PREVIEW_SIDE)
    assert small.shape[1] >= 80                                       # 예전 14 px


# ---------------------------------------------------------------------------
# QA-R3-2: 좁은 사진의 번호 알약
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("notice_area", ["below", "overlay"])
def test_number_pill_fits_narrow_photo_and_sits_on_the_object(notice_area):
    shape = (3500, 120)
    rgb, lab = leaf_strip(shape, (200, 3300, 20, 100))
    info = {}
    out = draw_qa(rgb, lab, notice_area=notice_area, info=info)
    (text, (x, y, w, h, f), kind), = info["pills"]
    assert text == "1" and kind == "number" and f >= qa.MIN_FONT_PX
    assert 0 <= x and x + w <= shape[1] and 0 <= y and y + h <= shape[0]    # 사진 밖으로 잘리지 않음(예전 w 175)
    assert 20 <= x and x + w <= 100 and 200 <= y and y + h <= 3300          # 물체 위(예전 y 152)
    glyph, _, _ = qa._text_ink(text, f, 600)
    ink = out[y:y + h, x:x + w].min(axis=2) == 255
    assert ink.sum() >= int((glyph == 255).sum())                           # 글자가 다 보임


def test_number_pill_on_horizontal_strip_is_not_thicker_than_the_strip():
    shape = (120, 3500)
    rgb, lab = leaf_strip(shape, (20, 100, 200, 3300))
    info = {}
    draw_qa(rgb, lab, info=info)
    (_, (x, y, w, h, f), _), = info["pills"]
    assert h <= 81 and 20 <= y and y + h <= 100 and x + w <= shape[1]


def test_round_grain_pills_keep_the_style_size():
    """둥근 물체에서는 알약 글자 크기가 qa_style 그대로입니다(짧은 축 상한이 보통 장면을 바꾸지 않음)."""
    shape = (400, 600)
    rgb = np.full(shape + (3,), 30, dtype=np.uint8)
    lab = np.zeros(shape, dtype=np.int32)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    centres = [(100, 100), (300, 100), (500, 100), (100, 300), (300, 300), (500, 300)]
    for k, (cx, cy) in enumerate(centres, start=1):
        lab[(xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= 45 ** 2] = k
    rgb[lab > 0] = (200, 170, 110)
    info = {}
    draw_qa(rgb, lab, info=info)
    areas = np.bincount(lab.ravel())[1:]
    style = qa.qa_style(shape, 2.0 * math.sqrt(float(np.median(areas)) / math.pi))
    assert [r[4] for _, r, _ in info["pills"]] == [style["font_px"]] * len(centres)
