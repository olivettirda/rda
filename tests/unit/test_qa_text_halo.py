"""plantimg.qa: 글자(물체 번호, 분리 의심 '?', 주의 줄)의 어두운 테두리.

draw_qa 의 약속(모듈 독스트링 '색'): 글자에는 어두운 테두리(HALO_COLOR)를 먼저 칠하고 그 위에 색 글자를 써서
검정 바탕과 흰 바탕 모두에서 보이게 합니다. 테두리는 글자 둘레로 text_halo px 넓이입니다.

OpenCV 5.1(requirements.txt 의 고정 판)의 cv2.putText 는 굵기 2 이상을 모두 같은 굵은 글꼴로 그립니다. 굵기를
키운 글자로 테두리를 그리면 (1) 글자 굵기가 2 이상일 때 테두리가 색 글자에 완전히 덮여 보이지 않고,
(2) 글자 굵기가 1 일 때 글자 폭이 다른 굵은 글꼴의 검정 글자가 오른쪽으로 밀려 '유령 글자'가 됩니다
(독립 검증 F1. 1100 × 1600 회색 바탕에 주의 줄 4줄이면 26 px 밀림).

판정은 정의에서 옵니다.
- 글자 픽셀(ink): 색 글자가 (거의) 다 덮은 픽셀. 밝은 바탕에서는 글자 색과 똑같은 픽셀, 회색 바탕에서는
  채널마다 글자 색과 55 이내인 픽셀(덮임 정도 약 0.78 이상).
- 테두리 띠: 글자 픽셀에서 유클리드 거리 (1.5, text_halo] 인 픽셀. 테두리는 글자 모양을 text_halo px 넓힌
  것이므로, 덮임 정도가 높은 글자 픽셀에서 text_halo 안의 픽셀은 거의 HALO_COLOR(검정)여야 합니다. 거리 1 안쪽은
  색 글자의 매끄러운 가장자리(LINE_AA)가 섞일 수 있어 뺍니다. 기준: 띠의 85 % 이상이 어두움.
- 어긋난 테두리 없음: 글자 픽셀에서 text_halo + 2 px 보다 먼 곳에는 어두운 픽셀이 없어야 합니다(+2 는 덮임
  정도가 낮은 글자 가장자리 픽셀에서 넓힌 몫의 여유).
"""

import numpy as np
from scipy import ndimage

from plantimg import qa

LIGHT = 247
GREY = 128
RING_MIN = 0.85


def ring_and_stray(out, ink, region, halo, dark_max):
    """(테두리 띠 가운데 어두운 픽셀의 비율, 글자에서 halo + 2 px 보다 먼 어두운 픽셀 수)."""
    assert ink.any(), "글자 픽셀이 없습니다"
    dist = ndimage.distance_transform_edt(~ink)
    dark = (out.max(axis=2) < dark_max) & region
    ring = (dist > 1.5) & (dist <= halo) & region
    assert ring.sum() > 20, "테두리 띠가 너무 작습니다"
    return float(dark[ring].mean()), int((dark & (dist > halo + 2)).sum())


def exact(out, colour):
    return np.all(out == np.asarray(colour, dtype=np.uint8), axis=2)


def near(out, colour, tol=55):
    return np.all(np.abs(out.astype(np.int16) - np.asarray(colour, dtype=np.int16)) <= tol, axis=2)


def square_scene(shape, background, box, label=1):
    rgb = np.full(tuple(shape) + (3,), background, dtype=np.uint8)
    labels = np.zeros(shape, dtype=np.int32)
    y0, y1, x0, x1 = box
    labels[y0:y1, x0:x1] = label
    return rgb, labels


def interior(shape, box, inset):
    """물체 윤곽과 그 테두리를 뺀 물체 안쪽(번호만 있는 곳)."""
    y0, y1, x0, x1 = box
    m = np.zeros(shape, dtype=bool)
    m[y0 + inset:y1 - inset, x0 + inset:x1 - inset] = True
    return m


def test_white_number_on_light_background_has_dark_outline():
    # 600 × 400 흰 바탕(247)의 100 × 100 물체: 물체 지름 112.8 px → 글자 높이 39.5 px, 굵기 3(2 이상).
    shape, box = (400, 600), (150, 250, 250, 350)
    rgb, labels = square_scene(shape, LIGHT, box)
    style = qa.qa_style(shape, 2.0 * np.sqrt(100 * 100 / np.pi))
    assert style["text_thickness"] >= 2
    out = qa.draw_qa(rgb, labels)
    region = interior(shape, box, 10)
    frac, stray = ring_and_stray(out, exact(out, qa.TEXT_COLOR) & region, region, style["text_halo"], 60)
    assert frac >= RING_MIN, frac
    assert stray == 0, stray


def test_suspect_mark_on_same_yellow_overlay_has_dark_outline():
    # 노란 범주 겹치기(불투명도 0.9) 위의 노란 '1?': 검정 테두리가 없으면 글자가 바탕에 묻힙니다.
    shape, box = (400, 600), (150, 250, 250, 350)
    rgb, labels = square_scene(shape, LIGHT, box)
    style = qa.qa_style(shape, 2.0 * np.sqrt(100 * 100 / np.pi))
    out = qa.draw_qa(rgb, labels, flags={1: ["split", qa.SUSPECT_FLAG]}, category_labels=(labels > 0).astype(np.int32),
                     category_names=["배경", "노랑"], category_colors={"노랑": (255, 220, 0)}, alpha=0.9)
    region = interior(shape, box, 10)
    frac, stray = ring_and_stray(out, exact(out, qa.SUSPECT_COLOR) & region, region, style["text_halo"], 60)
    assert frac >= RING_MIN, frac
    assert stray == 0, stray


def test_thin_number_outline_is_around_the_glyph_on_grey():
    # 40 × 40 물체(번호 12): 지름 45.1 px → 글자 높이 15.8 px, 굵기 1(OpenCV 5.1 에서 보통 굵기 글꼴).
    shape, box = (400, 600), (180, 220, 280, 320)
    rgb, labels = square_scene(shape, GREY, box, label=12)
    style = qa.qa_style(shape, 2.0 * np.sqrt(40 * 40 / np.pi))
    assert style["text_thickness"] == 1
    out = qa.draw_qa(rgb, labels)
    region = interior(shape, box, 4)
    frac, stray = ring_and_stray(out, near(out, qa.TEXT_COLOR) & region, region, style["text_halo"], 30)
    assert frac >= RING_MIN, frac
    assert stray == 0, stray


def test_banner_thin_text_has_outline_and_no_shifted_ghost():
    # 검증 F1 의 경우: 회색 바탕 1100 × 1600 에 주의 줄 4줄 → 글자 높이 16 px, 굵기 1.
    lines = ["WARN: blurred edges may inflate category #2", "WARN: blurred edges may inflate category #3",
             "CHECK: 1 split piece(s) may not be grains (?)", "NO SCALE - values in px"]
    shape = (1100, 1600)
    lay = qa._banner_layout(shape, lines)
    assert lay["text_thickness"] == 1
    halo = lay["text_halo"]
    out = qa.draw_qa(np.full(shape + (3,), GREY, dtype=np.uint8), np.zeros(shape, dtype=np.int32), banner=lines)
    top = out[:200]
    ink = near(top, qa.BANNER_COLOR)
    frac, stray = ring_and_stray(top, ink, np.ones(ink.shape, dtype=bool), halo, 30)
    assert frac >= RING_MIN, frac
    assert stray == 0, stray
    # 노란 글자 오른쪽 끝 너머 halo + 2 px 보다 먼 곳에 어두운 픽셀이 없습니다(밀린 유령 글자 없음).
    dark_cols = np.flatnonzero((top.max(axis=2) < 30).any(axis=0))
    ink_cols = np.flatnonzero(ink.any(axis=0))
    assert dark_cols.max() - ink_cols.max() <= halo + 2
    assert ink_cols.min() - dark_cols.min() <= halo + 2


def test_banner_bold_text_on_white_has_dark_outline():
    # 2000 × 1500 흰 바탕: 기본 글자 높이 50 px(굵기 4) 한 줄. 노란 글자가 흰 바탕에서 보이려면 테두리가 필요합니다.
    shape = (1500, 2000)
    line = "NO SCALE - values in px"
    lay = qa._banner_layout(shape, [line])
    assert lay["text_thickness"] >= 2
    out = qa.draw_qa(np.full(shape + (3,), LIGHT, dtype=np.uint8), np.zeros(shape, dtype=np.int32), banner=line)
    top = out[:150, :1200]
    frac, stray = ring_and_stray(top, exact(top, qa.BANNER_COLOR), np.ones(top.shape[:2], dtype=bool),
                                 lay["text_halo"], 60)
    assert frac >= RING_MIN, frac
    assert stray == 0, stray


def test_number_pushed_inside_at_image_edge_keeps_outline():
    # 맨 윗줄 6 px 띠 물체: 번호 자리(경계에서 가장 먼 픽셀)가 영상 위끝이라 글자를 영상 안으로 옮겨 씁니다.
    # 테두리를 칠할 작은 판이 영상 밖으로 나가도 영상 안 부분은 제대로 칠해야 합니다.
    shape = (400, 600)
    rgb = np.full(shape + (3,), LIGHT, dtype=np.uint8)
    labels = np.zeros(shape, dtype=np.int32)
    labels[0:6, :] = 1
    style = qa.qa_style(shape, 2.0 * np.sqrt(6 * 600 / np.pi))
    out = qa.draw_qa(rgb, labels)
    assert out.shape == rgb.shape
    region = np.zeros(shape, dtype=bool)
    region[10:, :] = True                      # 물체 윤곽(맨 윗줄 띠)과 그 테두리 아래쪽만 봅니다
    ink = exact(out, qa.TEXT_COLOR) & region
    frac, stray = ring_and_stray(out, ink, region, style["text_halo"], 60)
    assert frac >= RING_MIN, frac
    assert stray == 0, stray
