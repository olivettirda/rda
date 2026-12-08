"""plantimg.qa.draw_qa 의 주의 줄(banner)이 길거나 많을 때.

- 영상 너비를 넘는 줄은 잘리지 않아야 합니다(글자를 줄이고, 그래도 넘치면 단어 사이에서 줄을 나눔).
- 줄이 많으면 BANNER_MAX_LINES 줄까지만 쓰고 마지막 줄을 '...(+N)' 으로 써서 물체 번호를 너무 가리지 않습니다.

'잘리지 않음'의 판정은 정의에서 옵니다. 글자 'I' 는 획 하나짜리 글자이므로, 검정 바탕에 'I' 를 n 개 쓰면
노란 글자 픽셀의 8-연결 덩어리가 n 개여야 합니다(영상 밖으로 나간 글자는 세어지지 않음). 줄 수는 노란 픽셀이
있는 행이 끊기지 않고 이어진 띠의 수입니다.
"""

import numpy as np
import pytest
from scipy import ndimage

from plantimg import qa
from plantimg.qa import BANNER_MAX_HEIGHT_FRACTION, BANNER_MAX_LINES, draw_qa, qa_style


def ink(img):
    """검정 바탕에서 노란 글자가 칠한 픽셀(테두리는 검정이라 바탕과 같음)."""
    return img[..., 0] > 64


def glyph_count(mask):
    return ndimage.label(mask, structure=np.ones((3, 3), dtype=bool))[1]


def bands(mask):
    """노란 픽셀이 있는 행의 이어진 띠: [(첫 행, 끝 행), ...]."""
    rows = np.nonzero(mask.any(axis=1))[0]
    if rows.size == 0:
        return []
    out = [[rows[0], rows[0]]]
    for r in rows[1:]:
        if r == out[-1][1] + 1:
            out[-1][1] = r
        else:
            out.append([r, r])
    return [tuple(b) for b in out]


def draw(shape, banner):
    rgb = np.zeros(shape + (3,), dtype=np.uint8)
    return draw_qa(rgb, np.zeros(shape, dtype=np.int32), banner=banner)


def test_long_line_is_shrunk_to_fit_width_not_cut():
    # 2000 × 500: 기본 글자 높이 50 px 에서 'I' 60 개는 약 1000 px 로 너비 500 을 넘습니다.
    shape = (2000, 500)
    line = "I" * 60
    m = ink(draw(shape, line))
    assert glyph_count(m) == 60                    # 글자가 하나도 잘리지 않음
    assert len(bands(m)) == 1                      # 줄이 들어가면 나누지 않고 글자만 줄임
    xs = np.nonzero(m)[1]
    assert xs.max() < shape[1] - 1
    # 줄인 크기는 하한(기본 높이 × BANNER_MIN_SCALE, 10 px 이상) 이상: 글자 띠 높이로 확인
    h0 = qa_style(shape, None)["text_height"]
    top, bottom = bands(m)[0]
    assert bottom - top + 1 >= max(10.0, h0 * qa.BANNER_MIN_SCALE) * 0.8
    assert bottom - top + 1 < h0                   # 기본 크기보다 작아졌음


def test_line_too_long_even_at_minimum_size_is_wrapped_between_words():
    # 3000 × 300: 하한 크기(30 px)에서도 59 글자는 너비를 넘으므로 단어 사이에서 나눕니다.
    shape = (3000, 300)
    words = ["IIIII"] * 10
    m = ink(draw(shape, " ".join(words)))
    assert glyph_count(m) == 50                    # 모든 글자가 보임
    b = bands(m)
    assert 2 <= len(b) <= BANNER_MAX_LINES
    lay = qa._banner_layout(shape, [" ".join(words)])
    texts = [t for t, _, _ in lay["lines"]]
    assert " ".join(texts).split() == words        # 단어를 쪼개지 않고 순서대로
    assert lay["hidden"] == 0


def test_single_word_longer_than_width_is_split_between_characters():
    shape = (3000, 300)
    m = ink(draw(shape, "I" * 60))
    assert glyph_count(m) == 60
    assert len(bands(m)) >= 2


@pytest.mark.parametrize("n_lines", [5, 7, 12])
def test_many_lines_are_capped_with_hidden_count(n_lines):
    shape = (1100, 1600)
    lines = ["LINE %d" % (i + 1) for i in range(n_lines)]
    m = ink(draw(shape, lines))
    b = bands(m)
    assert len(b) == BANNER_MAX_LINES
    lay = qa._banner_layout(shape, lines)
    texts = [t for t, _, _ in lay["lines"]]
    keep = BANNER_MAX_LINES - 1
    assert texts == lines[:keep] + ["...(+%d)" % (n_lines - keep)]
    assert lay["hidden"] == n_lines - keep
    # 주의 줄 묶음은 영상 높이의 BANNER_MAX_HEIGHT_FRACTION 안(물체 번호를 너무 가리지 않게)
    assert b[-1][1] < BANNER_MAX_HEIGHT_FRACTION * shape[0]


def test_up_to_max_lines_are_all_written():
    shape = (1100, 1600)
    lines = ["LINE %d" % (i + 1) for i in range(BANNER_MAX_LINES)]
    assert len(bands(ink(draw(shape, lines)))) == BANNER_MAX_LINES
    assert qa._banner_layout(shape, lines)["hidden"] == 0


def test_wrapped_and_capped_counts_hidden_entries():
    # 3000 × 300 의 하한 크기(30 px)에서 'IIIII' 단어는 한 줄에 4 개까지 들어갑니다(아래에서 확인).
    shape = (3000, 300)
    per_line = len(qa._banner_layout(shape, [" ".join(["IIIII"] * 10)])["lines"][0][0].split())
    assert per_line >= 2
    # 첫 줄이 (상한 - 1) 줄 안에 다 들어가면: 첫 줄은 다 보이고 뒤의 두 줄이 숨습니다.
    n_words = per_line * (BANNER_MAX_LINES - 1)
    lines = [" ".join(["IIIII"] * n_words), "SECOND", "THIRD"]
    lay = qa._banner_layout(shape, lines)
    texts = [t for t, _, _ in lay["lines"]]
    assert len(texts) == BANNER_MAX_LINES
    assert " ".join(texts[:-1]).split() == ["IIIII"] * n_words
    assert texts[-1] == "...(+2)" and lay["hidden"] == 2
    # 첫 줄이 (상한 - 1) 줄을 넘으면: 끝까지 못 보인 첫 줄도 N 에 셉니다(세 줄 모두 숨음).
    lines = [" ".join(["IIIII"] * (n_words + 1)), "SECOND", "THIRD"]
    lay = qa._banner_layout(shape, lines)
    texts = [t for t, _, _ in lay["lines"]]
    assert len(texts) == BANNER_MAX_LINES
    assert " ".join(texts[:-1]).split() == ["IIIII"] * n_words
    assert texts[-1] == "...(+3)" and lay["hidden"] == 3


def test_typical_scan_keeps_no_scale_banner_unchanged_in_size():
    """흔한 경우(짧은 한 줄, 넓은 영상)는 예전처럼 기본 크기 그대로 한 줄입니다."""
    shape = (1100, 1600)
    lay = qa._banner_layout(shape, ["NO SCALE - values in px"])
    assert lay["text_height"] == pytest.approx(qa_style(shape, None)["text_height"])
    assert [t for t, _, _ in lay["lines"]] == ["NO SCALE - values in px"]


def test_several_lines_shrink_to_target_height_fraction():
    """줄이 여러 개이면 묶음이 영상 높이의 BANNER_TARGET_HEIGHT_FRACTION 안에 들도록 글자를 줄입니다(하한까지)."""
    target = qa.BANNER_TARGET_HEIGHT_FRACTION
    assert 0 < target < BANNER_MAX_HEIGHT_FRACTION
    shape = (1100, 1600)
    lines = ["EDGE MIDTONE -> CATEGORY B", "SPLIT SUSPECT: 2 objects (?)", "NO SCALE - values in px"]
    b = bands(ink(draw(shape, lines)))
    assert len(b) == 3
    assert b[-1][1] < target * shape[0]                 # 그린 픽셀로 확인
    # 9900 × 14000(1200 dpi A4)은 그리지 않고 배치 규칙으로 확인합니다(위 여백 + 줄 수 × 줄 간격).
    for big_shape, n in (((14000, 9900), 3), ((14000, 9900), 4)):
        lay = qa._banner_layout(big_shape, lines[:n] + ["EXTRA"] * (n - 3))
        assert len(lay["lines"]) == n and lay["hidden"] == 0
        assert lay["margin"] + n * lay["pitch"] <= target * big_shape[0]
        assert lay["text_height"] >= qa_style(big_shape, None)["text_height"] * qa.BANNER_MIN_SCALE
