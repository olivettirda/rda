"""plantimg.qa.draw_qa: '분리 의심'(flags 의 'split_suspect') 물체 표시(사용자 결정 D2, docs/DESIGN.md 2.4).

D2: 세 알·네 알 덩어리 가운데의 쐐기 조각은 ImageJ 와 같이 따로 한 물체로 두고(값 변경 없음), 화면·QA 그림에
'분리 의심' 표시를 단다. QA 그림에서는 주의 물체와 같은 흰·검 점선 윤곽을 그리고, 번호 옆에 '!' 대신 '?' 를
붙여 흰 글자 + 검정 60 % 알약에 씁니다(번호를 쓰지 않을 때는 '?' 만). 색으로 구분하지 않습니다(노랑 없음).
'?' 를 쓰는 것은 주 세션의 해석이며 사용자 확인을 기다립니다(docs/DECISIONS.md 해석-1).

기대 위치는 draw_qa 독스트링의 정의(번호는 물체 안에서 경계와 가장 먼 픽셀에 알약 가운데를 맞춤)와 qa_style 의
글자 크기 규칙(font_px)에서 옵니다. 글자 모양은 같은 글꼴 파일을 Pillow 로 따로 그려 비교합니다. 원의 중심을 픽셀
경계에 두었으므로 경계에서 가장 먼 픽셀은 중심에서 1 px 안입니다.
"""

import os

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

from plantimg import qa
from plantimg.qa import (
    CAUTION_MARK,
    LABEL_BG_ALPHA,
    SUSPECT_COLOR,
    SUSPECT_FLAG,
    SUSPECT_MARK,
    TEXT_COLOR,
    draw_qa,
    qa_style,
)

GRAY = 128
SHAPE = (400, 600)
R = 80
CENTRES = {1: (150.0, 200.0), 2: (430.0, 200.0)}     # (x, y). 2번을 의심 물체로 씁니다.
FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                        "plantimg", "fonts")


def scene():
    rgb = np.full(SHAPE + (3,), GRAY, dtype=np.uint8)
    yy, xx = np.mgrid[0:SHAPE[0], 0:SHAPE[1]]
    labels = np.zeros(SHAPE, dtype=np.int32)
    for k, (cx, cy) in CENTRES.items():
        labels[(xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= R ** 2] = k
    return rgb, labels


def used_style(labels):
    """qa_style 의 정의대로: 물체 넓이 중앙값의 원 지름(손으로 센 넓이에서)."""
    areas = [int((labels == k).sum()) for k in CENTRES]
    return qa_style(SHAPE, 2.0 * np.sqrt(np.median(areas) / np.pi))


def glyph_full(text, size):
    """Pretendard SemiBold 로 따로 그린 글자에서 덮임 255 인 픽셀의 잉크 상자 (너비, 높이)."""
    font = ImageFont.truetype(os.path.join(FONT_DIR, "Pretendard-SemiBold.otf"), size,
                              layout_engine=ImageFont.Layout.BASIC)
    img = Image.new("L", (size * 6, size * 3), 0)
    ImageDraw.Draw(img).text((size, size // 2), text, font=font, fill=255)
    ys, xs = np.nonzero(np.asarray(img) == 255)
    return xs.max() - xs.min() + 1, ys.max() - ys.min() + 1


def white_box(img, region):
    """region 안에서 흰 글자(255)의 잉크 상자 (너비, 높이, 가운데 x)."""
    ys, xs = np.nonzero(np.all(img == 255, axis=2) & region)
    return xs.max() - xs.min() + 1, ys.max() - ys.min() + 1, (xs.max() + xs.min() + 1) / 2.0


def inner_boundary(obj):
    padded = np.pad(obj, 1, constant_values=False)
    eroded = ndimage.binary_erosion(padded, structure=ndimage.generate_binary_structure(2, 1))[1:-1, 1:-1]
    return obj & ~eroded


def deep_inside(k, margin=8):
    """k 번 물체의 윤곽 띠를 뺀 안쪽(번호 알약만 있는 곳)."""
    yy, xx = np.mgrid[0:SHAPE[0], 0:SHAPE[1]]
    cx, cy = CENTRES[k]
    return (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= (R - margin) ** 2


def test_suspect_constants_use_no_new_colour():
    assert SUSPECT_FLAG == "split_suspect" and SUSPECT_MARK == "?" and CAUTION_MARK == "!"
    assert SUSPECT_COLOR == TEXT_COLOR == (255, 255, 255)        # 노랑이 아니라 흰 글자. '?' 글자로 구분


def test_suspect_number_gets_question_mark_instead_of_exclamation():
    rgb, labels = scene()
    style = used_style(labels)
    f = style["font_px"]
    split_only = draw_qa(rgb, labels, flags={2: ["split"]})
    out = draw_qa(rgb, labels, flags={2: ["split", SUSPECT_FLAG]})
    region = deep_inside(2)
    # 바뀐 곳은 2번 번호 알약 자리뿐입니다(윤곽·1번은 같음: 'split' 과 '분리 의심'은 같은 점선).
    diff = np.any(out != split_only, axis=2)
    assert diff.any() and not diff[~region].any()
    # 알약 안 흰 글자는 '2?' 이고 '2!' 가 아닙니다(같은 글꼴로 따로 그린 잉크 상자와 너비·높이가 같음).
    w_q, h_q, cx_q = white_box(out, region)
    w_e, h_e, _ = white_box(split_only, region)
    assert (w_q, h_q) == glyph_full("2" + SUSPECT_MARK, f)
    assert (w_e, h_e) == glyph_full("2" + CAUTION_MARK, f)
    assert w_q > w_e
    assert abs(cx_q - CENTRES[2][0]) <= 2.0                  # 알약·글자 가운데가 물체 가운데(경계에서 가장 먼 픽셀)
    # 알약 바탕: 회색 위 검정 60 % = 51
    assert (out[region][:, 0] == int(np.rint(GRAY * (1 - LABEL_BG_ALPHA)))).sum() > 100
    # 1번 번호는 그대로 '1' 입니다.
    assert white_box(out, deep_inside(1))[:2] == glyph_full("1", f)


def test_numbers_off_shows_only_question_mark_for_suspect():
    rgb, labels = scene()
    f = used_style(labels)["font_px"]
    out = draw_qa(rgb, labels, numbers=False, flags={1: ["split"], 2: ["split", SUSPECT_FLAG]})
    assert white_box(out, deep_inside(2))[:2] == glyph_full(SUSPECT_MARK, f)
    assert white_box(out, deep_inside(1))[:2] == glyph_full(CAUTION_MARK, f)
    # 표시가 없는 물체는 번호도 알약도 없습니다.
    plain = draw_qa(rgb, labels, numbers=False)
    np.testing.assert_array_equal(plain[deep_inside(1)], rgb[deep_inside(1)])


def test_suspect_without_number_flag_on_list_input_and_unknown_label():
    """pipeline 의 'objects' 목록(새 키 'outer_boundary_share' 포함)도 dict 형식과 같은 그림입니다.
    라벨 영상에 없는 번호의 의심 표시는 무시합니다."""
    rgb, labels = scene()
    objects = [
        {"label": 1, "flags": [], "outer_boundary_share": None},
        {"label": 2, "flags": ["split", SUSPECT_FLAG], "outer_boundary_share": 0.0},
        {"label": 9, "flags": ["split", SUSPECT_FLAG], "outer_boundary_share": 0.1},
    ]
    as_list = draw_qa(rgb, labels, flags=objects)
    as_dict = draw_qa(rgb, labels, flags={2: ["split", SUSPECT_FLAG]})
    np.testing.assert_array_equal(as_list, as_dict)


@pytest.mark.parametrize("marks", [["split", SUSPECT_FLAG], ["split", "edge", SUSPECT_FLAG], [SUSPECT_FLAG]])
def test_suspect_outline_is_the_same_white_black_dash(marks):
    rgb, labels = scene()
    out = draw_qa(rgb, labels, numbers=False, flags={2: marks})
    caution = draw_qa(rgb, labels, numbers=False, flags={2: ["split"]})
    ring = ~deep_inside(2)
    np.testing.assert_array_equal(out[ring], caution[ring])     # 윤곽은 주의 물체와 똑같은 점선
    b2 = inner_boundary(labels == 2)
    white = np.all(out[b2] == 255, axis=1)
    black = np.all(out[b2] == 0, axis=1)
    assert (white | black).all() and 0.3 < white.mean() < 0.7
    assert np.all(out[inner_boundary(labels == 1)] == 255)        # 1번은 흰 실선


def test_suspect_drawing_does_not_touch_inputs():
    rgb, labels = scene()
    rgb0, labels0 = rgb.copy(), labels.copy()
    flags = {2: ["split", SUSPECT_FLAG]}
    draw_qa(rgb, labels, flags=flags)
    np.testing.assert_array_equal(rgb, rgb0)
    np.testing.assert_array_equal(labels, labels0)
    assert flags == {2: ["split", SUSPECT_FLAG]}


def test_suspect_label_is_not_hidden_by_notice_box():
    """분리 의심 알약이 안내 상자 자리에 걸리면 상자 바로 아래로 옮겨 씁니다(검증 QA-1).

    예전에는 의심 알약을 상자 위에 덧그려 상자 글자와 알약 글자가 겹쳤습니다. 지금은
    - 알약 사각형이 상자 사각형과 겹치지 않고, 알약 글자가 다 덮은 픽셀은 255 입니다(가려지지 않음).
    - 상자 안의 255 픽셀은 상자 글자뿐입니다(물체 없이 상자만 그린 것과 같음 → 글자끼리 겹치지 않음).
    """
    shape = (1200, 1200)
    rgb = np.full(shape + (3,), GRAY, dtype=np.uint8)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    labels = np.zeros(shape, dtype=np.int32)
    labels[(xx + 0.5 - 200) ** 2 + (yy + 0.5 - 40) ** 2 <= 30 ** 2] = 1     # 안내 상자 자리
    labels[(xx + 0.5 - 900) ** 2 + (yy + 0.5 - 900) ** 2 <= 30 ** 2] = 2
    flags = {1: ["split", SUSPECT_FLAG]}
    banner = "축척 없음: 길이·면적이 px 단위입니다"
    lay = qa._notice_layout(shape, [banner])
    x0, y0, x1, y1 = lay["box"]
    assert x0 < 200 < x1 and y0 < 40 < y1                      # 이 장면에서는 상자가 실제로 의심 물체를 덮습니다
    both = draw_qa(rgb, labels, flags=flags, banner=banner, notice_area="overlay")
    shapes = qa._object_shapes(labels)
    style = qa_style(shape, 2.0 * np.sqrt(np.median([a for *_, a in shapes]) / np.pi))
    _, pills = qa._place_labels(labels, shapes, qa._flags_by_label(flags), True, style, (), lay)
    text, (x, y, w, h, f), suspect = pills[0]
    assert text == "1" + SUSPECT_MARK and suspect
    assert not qa._rects_overlap((x, y, w, h), (x0, y0, x1 - x0, y1 - y0))
    assert y1 <= y and x <= 200 <= x + w                       # 상자 바로 아래, 물체와 같은 x 자리
    mask, _, _ = qa._text_ink(text, f, 600)
    gh, gw = mask.shape
    gx, gy = x + (w - gw) // 2, y + (h - gh) // 2
    assert (mask == 255).sum() > 10
    assert np.all(both[gy:gy + gh, gx:gx + gw][mask == 255] == 255)
    alone = draw_qa(rgb, np.zeros_like(labels), banner=banner, notice_area="overlay")
    inside = np.zeros(shape, dtype=bool)
    inside[y0:y1, x0:x1] = True
    white = lambda img: np.all(img == 255, axis=2) & inside
    np.testing.assert_array_equal(white(both), white(alone))
    # 상자는 의심 물체를 덮었습니다(물체 둘레가 어두워짐).
    assert both[70, 230, 0] < GRAY


def test_suspect_wedge_shape_stays_visible(monkeypatch):
    """세 원 사이의 쐐기 조각(분리 의심)은 알약이 그 픽셀의 SUSPECT_MAX_COVER 이하만 가립니다(검증 QA-2).

    예전에는 보통 낟알 크기로 정한 알약('6?')이 쐐기 조각의 77 % 를 덮어 조각 모양이 보이지 않았습니다."""
    import cv2
    shape = (300, 400)
    rgb = np.full(shape + (3,), 10, dtype=np.uint8)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    labels = np.zeros(shape, dtype=np.int32)
    centres = [(160, 120), (240, 120), (200, 190)]
    for k, (cx, cy) in enumerate(centres, start=1):
        labels[(xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= 38 ** 2] = k
    tri = np.zeros(shape, dtype=np.uint8)
    cv2.fillPoly(tri, [np.array([[185, 138], [215, 138], [200, 160]], dtype=np.int32)], 1)
    labels[(tri > 0) & (labels == 0)] = 4
    area = int((labels == 4).sum())
    assert 200 < area < 600
    rgb[labels > 0] = (196, 160, 104)
    flags = {1: ["split"], 2: ["split"], 3: ["split"], 4: ["split", SUSPECT_FLAG]}
    out = draw_qa(rgb, labels, flags=flags)
    with monkeypatch.context() as m:
        m.setattr(qa, "_draw_pill", lambda *a, **k: None)
        bare = draw_qa(rgb, labels, flags=flags)
    by_pill = np.any(out != bare, axis=2)
    assert by_pill[labels == 4].mean() <= qa.SUSPECT_MAX_COVER
    for k in (1, 2, 3):
        assert by_pill[labels == k].mean() <= qa.PILL_MAX_COVER
    # '4?' 글자는 다 보입니다(11 px 이상).
    shapes = qa._object_shapes(labels)
    style = qa_style(shape, 2.0 * np.sqrt(np.median([a for *_, a in shapes]) / np.pi))
    _, pills = qa._place_labels(labels, shapes, qa._flags_by_label(flags), True, style)
    text, (x, y, w, h, f), _ = [p for p in pills if p[2]][0]
    assert text == "4" + SUSPECT_MARK and f >= qa.MIN_FONT_PX
    mask, _, _ = qa._text_ink(text, f, 600)
    gh, gw = mask.shape
    gx, gy = x + (w - gw) // 2, y + (h - gh) // 2
    assert np.all(out[gy:gy + gh, gx:gx + gw][mask == 255] == 255)
