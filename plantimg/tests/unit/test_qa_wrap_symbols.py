"""QA 그림 안내 줄바꿈에서 기호만으로 된 조각('?)' 등)이 따로 한 줄에 남지 않는지 봅니다(3차 확인 지적 R3C-01).

'(번호 옆 ?)' 는 그림 속 표시 '?' 를 설명하는 한 덩어리입니다. 줄을 바꿀 때 '?)' 만 다음 줄로 떨어지면 읽기 어렵고
DESIGN 3장(keep-all)·8장 6번('한글이 잘리거나 넘치지 않는가')의 취지에 어긋납니다.
"""
import itertools

import pytest

from plantimg import qa
from plantimg.pipeline import NO_SCALE_BANNER

SUSPECT_10 = "분리 조각 10개는 낟알이 아닐 수 있습니다(번호 옆 ?)"
SUSPECT_2 = "분리 조각 2개는 낟알이 아닐 수 있습니다(번호 옆 ?)"


def _has_word_char(text):
    return any(ch.isalnum() for ch in text)


def _text_rows(plan):
    return [text for kind, text in plan["rows"] if text]


@pytest.mark.parametrize("shape", [(7016, 600), (4800, 400), (1000, 50), (3000, 300)])
def test_below_rows_never_end_with_a_symbol_only_piece(shape):
    plan = qa.notice_plan(shape, [NO_SCALE_BANNER, SUSPECT_10], [], "below")
    texts = _text_rows(plan)
    assert texts, plan
    for text in texts:
        assert _has_word_char(text), (shape, plan["rows"])


def test_below_symbol_pieces_sweep():
    """너비·높이·문구를 쓸어 기호만 남는 줄이 하나도 없는지 봅니다(그리지 못한 경우는 건너뜀)."""
    bad = []
    widths = range(100, 2600, 120)
    for w, mult, text in itertools.product(widths, (2, 5, 12), (SUSPECT_2, SUSPECT_10)):
        plan = qa.notice_plan((w * mult, w), [NO_SCALE_BANNER, text], [], "below")
        if not plan["drawn"]:
            continue
        for row in _text_rows(plan):
            if not _has_word_char(row):
                bad.append(((w * mult, w), row))
    assert bad == []


def test_symbol_piece_stays_with_previous_word_in_below_rows():
    plan = qa.notice_plan((7016, 600), [NO_SCALE_BANNER, SUSPECT_10], [], "below")
    joined = [t for t in _text_rows(plan) if "?)" in t]
    assert len(joined) == 1
    assert "옆 ?)" in joined[0]


@pytest.mark.parametrize("limit_chars", range(5, 30))
def test_overlay_wrap_keeps_symbol_piece_with_previous_word(limit_chars):
    """'overlay' 상자의 줄바꿈(_wrap_banner_line)도 기호 조각만 한 줄에 두지 않습니다."""
    def fits(t):
        return len(t) <= limit_chars

    pieces = qa._wrap_banner_line(SUSPECT_10, fits)
    assert "".join(pieces).replace(" ", "") == SUSPECT_10.replace(" ", "")
    for piece in pieces:
        assert _has_word_char(piece), (limit_chars, pieces)


def test_plain_text_wrap_is_unchanged():
    """기호 조각이 없는 글은 예전과 같은 자리에서 나뉩니다."""
    def fits(t):
        return len(t) <= 10

    assert qa._wrap_banner_line("축척 없음: 길이·면적이 px 단위입니다", fits) == [
        "축척 없음:", "길이·면적이 px", "단위입니다"]
