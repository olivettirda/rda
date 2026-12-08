"""plantimg.qa.draw_qa: '분리 의심'(flags 의 'split_suspect') 물체 표시(사용자 결정 D2).

D2: 세 알·네 알 덩어리 가운데의 쐐기 조각은 ImageJ 와 같이 따로 한 물체로 두고(값 변경 없음), 화면·QA 그림에
'분리 의심' 표시를 단다. QA 그림에서는 번호 뒤에 '?' 를 붙여 노랑(SUSPECT_COLOR)으로 쓰고, 번호를 쓰지 않을
때는 '?' 만 씁니다. 윤곽 색의 뜻(하늘색 보통, 자홍 분리, 주황 테두리, 빨강 둘 다)은 바꾸지 않습니다.

기대 위치는 draw_qa 독스트링의 정의(번호는 물체 안에서 경계와 가장 먼 픽셀에 글자 가운데를 맞춤)와 qa_style 의
글자 크기 규칙(글자 높이 = 물체 넓이 중앙값의 원 지름 × 0.35)에서, 글자 상자 크기는 cv2.getTextSize 에서
가져옵니다. 원의 중심을 픽셀 경계에 두었으므로 경계에서 가장 먼 픽셀은 중심에서 1 px 안입니다.
"""

import cv2
import numpy as np
import pytest
from scipy import ndimage

from plantimg.qa import (
    BANNER_COLOR,
    OUTLINE_COLORS,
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


def text_box(text, centre, style):
    """글자 가운데를 centre 에 맞춘 글자 상자(테두리·여유 2 px 포함): (x0, x1, y0, y1)."""
    (tw, th), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, style["font_scale"], style["text_thickness"])
    pad = style["text_halo"] + 2
    cx, cy = centre
    return (cx - tw / 2.0 - pad, cx + tw / 2.0 + pad, cy - th / 2.0 - pad, cy + th / 2.0 + base + pad), tw


def inside(mask, box):
    x0, x1, y0, y1 = box
    ys, xs = np.nonzero(mask)
    return bool(ys.size) and xs.min() >= x0 and xs.max() <= x1 and ys.min() >= y0 and ys.max() <= y1


def colour(img, c):
    return np.all(img == c, axis=2)


def inner_boundary(obj):
    padded = np.pad(obj, 1, constant_values=False)
    eroded = ndimage.binary_erosion(padded, structure=ndimage.generate_binary_structure(2, 1))[1:-1, 1:-1]
    return obj & ~eroded


def test_suspect_colour_is_distinct_and_yellow():
    assert SUSPECT_FLAG == "split_suspect" and SUSPECT_MARK == "?"
    assert SUSPECT_COLOR == BANNER_COLOR                    # 권하는 모양: 노랑
    assert SUSPECT_COLOR != TEXT_COLOR
    assert SUSPECT_COLOR not in OUTLINE_COLORS.values()


def test_suspect_number_gets_question_mark_in_yellow_at_anchor():
    rgb, labels = scene()
    style = used_style(labels)
    ref = draw_qa(rgb, labels, flags={2: ["split"]})
    out = draw_qa(rgb, labels, flags={2: ["split", SUSPECT_FLAG]})
    box_q, tw_q = text_box("2" + SUSPECT_MARK, CENTRES[2], style)
    box_n, tw_n = text_box("2", CENTRES[2], style)
    diff = np.any(out != ref, axis=2)
    # 바뀐 곳은 2번의 번호 자리('2?' 글자 상자) 안뿐입니다. 윤곽과 1번은 그대로입니다.
    assert inside(diff, box_q)
    yellow = colour(out, SUSPECT_COLOR)
    assert yellow.sum() > 50 and inside(yellow, box_q)
    # 2번 번호는 흰색으로 쓰지 않습니다. 1번 번호는 그대로 흰색이고 노랑이 없습니다.
    white = colour(out, TEXT_COLOR)
    assert not (white & (labels == 2)).any()
    assert (white & (labels == 1)).any() and not (yellow & (labels == 1)).any()
    # '?' 가 붙었으므로 노란 글자는 번호 '2' 하나의 글자 폭보다 '?' 반 개 이상 넓고, 가운데가 물체 가운데입니다.
    ys, xs = np.nonzero(yellow)
    ink_w = xs.max() - xs.min() + 1
    assert ink_w > tw_n + 0.5 * (tw_q - tw_n)
    assert abs((xs.max() + xs.min() + 1) / 2.0 - CENTRES[2][0]) <= 0.25 * tw_q
    # 흰 번호 '2'(의심 표시가 없을 때)는 '2?' 보다 좁습니다.
    ws = np.nonzero(colour(ref, TEXT_COLOR) & (labels == 2))[1]
    assert ws.max() - ws.min() + 1 < ink_w


def test_numbers_off_shows_only_question_mark_for_suspect():
    rgb, labels = scene()
    style = used_style(labels)
    ref = draw_qa(rgb, labels, numbers=False, flags={2: ["split"]})
    out = draw_qa(rgb, labels, numbers=False, flags={2: ["split", SUSPECT_FLAG]})
    box, tw = text_box(SUSPECT_MARK, CENTRES[2], style)
    diff = np.any(out != ref, axis=2)
    assert diff.any() and inside(diff, box)           # '?' 하나 자리만 바뀜(1번·윤곽 그대로)
    yellow = colour(out, SUSPECT_COLOR)
    assert yellow.sum() > 20 and inside(yellow, box)
    assert not colour(out, TEXT_COLOR).any()          # 번호는 쓰지 않음
    xs = np.nonzero(yellow)[1]
    assert xs.max() - xs.min() + 1 <= tw + 2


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


@pytest.mark.parametrize("marks, key", [
    (["split", SUSPECT_FLAG], "split"),
    (["split", "edge", SUSPECT_FLAG], "split+edge"),
    ([SUSPECT_FLAG], "normal"),
])
def test_suspect_does_not_change_outline_colour_meaning(marks, key):
    rgb, labels = scene()
    out = draw_qa(rgb, labels, numbers=False, flags={2: marks})
    assert np.all(out[inner_boundary(labels == 2)] == OUTLINE_COLORS[key])
    assert np.all(out[inner_boundary(labels == 1)] == OUTLINE_COLORS["normal"])


def test_suspect_drawing_does_not_touch_inputs():
    rgb, labels = scene()
    rgb0, labels0 = rgb.copy(), labels.copy()
    flags = {2: ["split", SUSPECT_FLAG]}
    draw_qa(rgb, labels, flags=flags)
    np.testing.assert_array_equal(rgb, rgb0)
    np.testing.assert_array_equal(labels, labels0)
    assert flags == {2: ["split", SUSPECT_FLAG]}


def test_suspect_label_is_not_hidden_by_banner():
    """분리 의심 표시는 주의 줄(banner)보다 나중에 씁니다. 주의 줄 글자 위에 놓인 의심 물체의 번호도 보여야 합니다.

    판정: 주의 줄이 없을 때 의심 번호가 칠한 '꽉 찬' 픽셀(글자색 SUSPECT_COLOR 또는 테두리색 검정 그대로인 픽셀)은
    주의 줄이 있어도 같은 값이어야 합니다(주의 줄을 나중에 쓰면 그 글자 획이 덮습니다).
    """
    shape = (1200, 1200)                       # 주의 줄 한 줄: 글자 높이 1200 / 40 = 30 px, 위 여백 15 px
    rgb = np.full(shape + (3,), GRAY, dtype=np.uint8)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    labels = np.zeros(shape, dtype=np.int32)
    labels[(xx + 0.5 - 200) ** 2 + (yy + 0.5 - 32) ** 2 <= 30 ** 2] = 1     # 주의 줄 첫 줄 자리
    labels[(xx + 0.5 - 900) ** 2 + (yy + 0.5 - 900) ** 2 <= 30 ** 2] = 2
    flags = {1: ["split", SUSPECT_FLAG]}
    banner = "MMMMMMMMMMMMMMMMMMMMMMMMMMMMMM"
    base = draw_qa(rgb, labels, flags={1: ["split"]})
    alone = draw_qa(rgb, labels, flags=flags)
    both = draw_qa(rgb, labels, flags=flags, banner=banner)
    with_banner_only = draw_qa(rgb, labels, flags={1: ["split"]}, banner=banner)
    label_px = np.any(alone != base, axis=2) & (colour(alone, SUSPECT_COLOR) | colour(alone, (0, 0, 0)))
    assert label_px.sum() > 30
    # 이 장면에서는 주의 줄이 실제로 의심 번호 자리를 지나갑니다(시험이 뜻이 있으려면).
    assert np.any(with_banner_only[label_px] != base[label_px])
    np.testing.assert_array_equal(both[label_px], alone[label_px])
