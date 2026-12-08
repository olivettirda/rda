"""plantimg.qa: 글자(물체 번호, '!', 분리 의심 '?', 안내 상자 글)가 어떤 바탕에서도 읽히는지.

예전 그림은 노란·하늘색 글자 둘레에 어두운 테두리(글자 모양을 넓힌 것)를 칠했습니다. DESIGN 1장은 글자 그림자를
쓰지 않으므로, 지금 그림(DESIGN 2.4 '물체 번호')은 흰 글자(TEXT_COLOR, Pretendard SemiBold) 아래에 검정 60 %
알약(LABEL_BG_COLOR, LABEL_BG_ALPHA, 모서리 반지름 = 알약 높이의 절반)을 깝니다. 안내 상자도 같은 바탕입니다.
테두리 도우미 _draw_text_halo 는 지우지 않고 남겼으므로 마지막 시험에서 따로 확인합니다.

판정은 정의에서 옵니다.
- 알약이 다 덮은 픽셀(덮임 1)의 바탕 = round(원래 값 × 0.4). 글자가 다 덮은 픽셀 = 255. 섞는 식은
  round(원래 × (1 - a) + 색 × a) 이고 반올림은 0.5 를 올립니다.
- 바탕 단색: 덮임 1 이고 글자가 없는 픽셀은 모두 같은 값(그라데이션·그림자 없음).
- 알약 밖에는 어두워진 픽셀이 없습니다(물체 윤곽 띠를 뺀 물체 안쪽에서 확인).
- 대비: WCAG 상대 휘도 비(흰 글자 : 알약 바탕)가 5.7 이상(흰 사진 위에서 바탕 102, 대비 5.74).
"""

import math

import cv2
import numpy as np
import pytest
from scipy import ndimage

from plantimg import qa

LIGHT = 247
GREY = 128
RING_MIN = 0.85


def half_up(v):
    return np.floor(np.asarray(v, dtype=np.float64) + 0.5).astype(np.int64)


def luminance(rgb):
    c = np.asarray(rgb, dtype=np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return float(0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2])


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def square_scene(shape, background, box, label=1):
    rgb = np.full(tuple(shape) + (3,), background, dtype=np.uint8)
    labels = np.zeros(shape, dtype=np.int32)
    y0, y1, x0, x1 = box
    labels[y0:y1, x0:x1] = label
    return rgb, labels


def interior(shape, box, inset):
    """물체 윤곽과 그 검은 띠를 뺀 물체 안쪽(번호 알약만 있는 곳)."""
    y0, y1, x0, x1 = box
    m = np.zeros(shape, dtype=bool)
    m[y0 + inset:y1 - inset, x0 + inset:x1 - inset] = True
    return m


def pill_parts(shape, labels, k, text, font_px):
    """물체 k 의 알약: (알약 상자 마스크, 덮임 1 마스크, 글자가 다 덮은 마스크, 글자가 조금이라도 덮은 마스크)."""
    anchor = [a for kk, _, a, _ in qa._object_shapes(labels) if kk == k][0]
    x, y, w, h = qa._pill_box(shape, text, (anchor[0] + 0.5, anchor[1] + 0.5), font_px)
    cover = np.zeros(shape, dtype=np.float64)
    cover[y:y + h, x:x + w] = qa._pill_cover(w, h)
    glyph, _, _ = qa._text_ink(text, font_px, 600)
    gh, gw = glyph.shape
    gx, gy = x + (w - gw) // 2, y + (h - gh) // 2
    ink = np.zeros(shape, dtype=np.uint8)
    ink[gy:gy + gh, gx:gx + gw] = glyph
    box = np.zeros(shape, dtype=bool)
    box[y:y + h, x:x + w] = True
    return box, cover == 1.0, ink == 255, ink > 0


@pytest.mark.parametrize("background", [LIGHT, GREY, 0])
def test_white_number_has_flat_dark_pill_on_any_background(background):
    # 600 × 400 바탕의 100 × 100 물체: 물체 지름 112.8 px → 글자 크기 39 px.
    shape, box = (400, 600), (150, 250, 250, 350)
    rgb, labels = square_scene(shape, background, box)
    style = qa.qa_style(shape, 2.0 * math.sqrt(100 * 100 / math.pi))
    out = qa.draw_qa(rgb, labels)
    pill, full, glyph, touched = pill_parts(shape, labels, 1, "1", style["font_px"])
    bg = int(half_up(background * (1.0 - qa.LABEL_BG_ALPHA)))
    flat = full & ~touched
    assert flat.sum() > 200
    assert np.all(out[flat] == bg)                       # 단색 바탕(그라데이션·그림자 없음)
    assert glyph.sum() > 20 and np.all(out[glyph] == 255)
    assert tuple(qa.TEXT_COLOR) == (255, 255, 255)
    # 알약 밖 물체 안쪽은 원래 값 그대로입니다(글자 둘레의 어두운 테두리·그림자 없음).
    region = interior(shape, box, 10) & ~pill
    assert np.all(out[region] == background)
    assert contrast(qa.TEXT_COLOR, (bg, bg, bg)) >= 5.7


def test_suspect_pill_on_light_sample_colour_map_is_readable():
    # 밝은 볏짚색 표본(스포이트로 찍은 색)으로 칠한 분류 지도 위의 '1?': 알약 바탕이 글자를 받쳐 줍니다.
    shape, box = (400, 600), (150, 250, 250, 350)
    rgb, labels = square_scene(shape, LIGHT, box)
    sample = (236, 224, 170)
    style = qa.qa_style(shape, 2.0 * math.sqrt(100 * 100 / math.pi))
    out = qa.draw_qa(rgb, labels, flags={1: ["split", qa.SUSPECT_FLAG]}, category_labels=(labels > 0).astype(np.int32),
                     category_names=["배경", "낟알"], category_colors={"낟알": sample})
    assert out.shape[0] > shape[0]                       # 기본 'below': 범주 이름 줄은 사진 아래 여백에 씁니다.
    out = out[:shape[0]]                                 # 위 H 줄은 사진 좌표 그대로입니다.
    text = "1" + qa.SUSPECT_MARK
    pill, full, glyph, touched = pill_parts(shape, labels, 1, text, style["font_px"])
    bg = tuple(int(v) for v in half_up(np.asarray(sample) * (1.0 - qa.LABEL_BG_ALPHA)))
    flat = full & ~touched
    assert np.all(out[flat] == bg)
    assert glyph.sum() > 20 and np.all(out[glyph] == 255)
    region = interior(shape, box, 10) & ~pill
    assert np.all(out[region] == sample)                 # 표본색 그대로(알약 밖)
    assert contrast((255, 255, 255), bg) >= 5.7


def test_small_number_pill_on_grey():
    # 40 × 40 물체(번호 12): 지름 45.1 px → 글자 크기 16 px.
    shape, box = (400, 600), (180, 220, 280, 320)
    rgb, labels = square_scene(shape, GREY, box, label=12)
    style = qa.qa_style(shape, 2.0 * math.sqrt(40 * 40 / math.pi))
    assert style["font_px"] == 16
    out = qa.draw_qa(rgb, labels)
    pill, full, glyph, touched = pill_parts(shape, labels, 12, "12", style["font_px"])
    assert np.all(out[full & ~touched] == 51)
    assert glyph.sum() > 5 and np.all(out[glyph] == 255)
    region = interior(shape, box, 4) & ~pill
    assert region.sum() > 100 and np.all(out[region] == GREY)


def test_notice_box_on_grey_darkens_only_inside_box():
    # 1100 × 1600 회색 바탕에 주의 4줄(예전 검증 F1 의 경우): 상자 밖은 그대로, 상자 안은 51 바탕 + 흰 글자.
    lines = ["흐린 테두리의 중간색이 범주 2 로 들어갔을 수 있습니다", "흐린 테두리의 중간색이 범주 3 으로 들어갔을 수 있습니다",
             "분리 의심 1개(?)", "축척 없음: 길이·면적이 px 단위입니다"]
    shape = (1100, 1600)
    lay = qa._banner_layout(shape, lines)
    out = qa.draw_qa(np.full(shape + (3,), GREY, dtype=np.uint8), np.zeros(shape, dtype=np.int32), banner=lines,
                     notice_area="overlay")
    x0, y0, x1, y1 = lay["box"]
    outside = np.ones(shape, dtype=bool)
    outside[y0:y1, x0:x1] = False
    assert np.all(out[outside] == GREY)
    r = lay["radius"]
    assert np.all(out[y0 + r:y1 - r, x0:x0 + lay["pad_x"] - 1] == 51)       # 왼쪽 여백: 단색 바탕
    assert np.all(out[y0 + r:y1 - r, x1 - lay["pad_x"] + 1:x1] == 51)       # 오른쪽 여백: 글자가 넘지 않음
    bright = out[y0:y1, x0:x1].min(axis=2) >= 200
    assert bright.sum() > 200
    assert contrast((255, 255, 255), (51, 51, 51)) >= 5.7


def test_notice_box_on_white_has_contrast():
    shape = (1500, 2000)
    line = "축척 없음: 길이·면적이 px 단위입니다"
    lay = qa._banner_layout(shape, [line])
    out = qa.draw_qa(np.full(shape + (3,), LIGHT, dtype=np.uint8), np.zeros(shape, dtype=np.int32), banner=line,
                     notice_area="overlay")
    x0, y0, x1, y1 = lay["box"]
    r = lay["radius"]
    assert np.all(out[y0 + r:y1 - r, x0:x0 + lay["pad_x"] - 1] == 99)
    assert (np.all(out[y0:y1, x0:x1] == 255, axis=2)).sum() > 200
    assert contrast((255, 255, 255), (99, 99, 99)) >= 5.7


def test_number_pill_at_image_edge_is_moved_inside_and_fully_visible():
    # 맨 윗줄 6 px 띠 물체: 번호 자리(경계에서 가장 먼 픽셀)가 영상 위끝이라 알약을 영상 안으로 옮겨 씁니다.
    shape = (400, 600)
    rgb = np.full(shape + (3,), LIGHT, dtype=np.uint8)
    labels = np.zeros(shape, dtype=np.int32)
    labels[0:6, :] = 1
    style = qa.qa_style(shape, 2.0 * math.sqrt(6 * 600 / math.pi))
    info = {}
    out = qa.draw_qa(rgb, labels, flags={1: ["edge"]}, info=info)
    text = "1" + qa.CAUTION_MARK
    # 띠가 6 px 로 11 px 알약(높이 14 px)보다도 얇으므로, 알약 높이를 물체 짧은 축 이하로 묶는 규칙(검증 QA-R3-2)에
    # 따라 글자는 하한 11 px 입니다(예전에는 물체 지름 기준 24 px, 알약 높이 30 px 가 6 px 띠를 덮었음).
    (drawn_text, rect, _), = info["pills"]
    font_px = rect[4]
    assert drawn_text == text and style["font_px"] == 24 and font_px == qa.MIN_FONT_PX
    pill, full, glyph, touched = pill_parts(shape, labels, 1, text, font_px)
    ys = np.nonzero(pill)[0]
    assert ys.min() == 0                                  # 위끝에 붙여 영상 안으로 옮김
    assert (int(rect[0]), int(rect[1])) == (int(np.nonzero(pill)[1].min()), 0)
    glyph_mask, _, _ = qa._text_ink(text, font_px, 600)
    assert glyph.sum() == int((glyph_mask == 255).sum())  # 글자 전체가 영상 안
    assert np.all(out[glyph] == 255)
    # 알약이 다 덮은 곳에서 255 인 픽셀은 글자뿐입니다(그 아래 흰 윤곽 띠도 알약이 덮음).
    assert np.array_equal(np.all(out == 255, axis=2) & full, glyph & full)


def test_kept_draw_text_halo_helper_draws_ring_around_glyph():
    """지금 그림에는 쓰지 않지만 남겨 둔 _draw_text_halo: 글자 모양을 halo px 넓힌 어두운 테두리만 칠합니다."""
    shape = (120, 320)
    img = np.full(shape + (3,), LIGHT, dtype=np.uint8)
    text, org, scale, thick, halo = "12?", (20, 80), 1.6, 2, 3
    qa._draw_text_halo(img, text, org, scale, thick, halo)
    glyph = np.zeros(shape, dtype=np.uint8)
    cv2.putText(glyph, text, org, qa._FONT, scale, 255, thick, cv2.LINE_AA)
    core = glyph >= 200
    dist = ndimage.distance_transform_edt(~core)
    dark = img.max(axis=2) < 60
    changed = np.any(img != LIGHT, axis=2)
    assert np.all(dark[core])                                     # 글자 자리도 어둡게(글자는 그 위에 따로 씀)
    ring = (dist > 1.5) & (dist <= halo)
    assert ring.sum() > 20 and dark[ring].mean() >= RING_MIN
    assert not (changed & (dist > halo + 2)).any()                # 어긋난 테두리·유령 글자 없음
    assert tuple(qa.HALO_COLOR) == (0, 0, 0)
