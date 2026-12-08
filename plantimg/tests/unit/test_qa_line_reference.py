"""QA 그림 선 굵기의 기준 보기 크기(검증 QA-6, 사용자 결정 '추천안대로').

결정: 선 굵기는 '사진을 긴 변 1600 px 로 줄여 볼 때 흰 선 2 px'(DESIGN 2.4 '흰 선 2 px + 바깥 검은 선 1 px', '선 굵기는
화면 기준')에 맞춰 사진 크기에 비례시킵니다.
    흰 윤곽 = max(2, 반올림(LINE_REFERENCE_WHITE × 긴 변 / LINE_REFERENCE_SIDE)) = max(2, 반올림(2 × 긴 변 / 1600))
    물체가 있으면 예전처럼 물체 넓이 중앙값 지름 / 15 를 넘지 않게(최소 2) 가늘게 합니다.
지금 비율 관계(코드에서 확인한 것)를 그대로 둡니다.
    - 바깥 검은 선 = 흰 선의 절반(DESIGN 2.4 의 2 : 1). 흰 선이 홀수이면 반올림(0.5 올림)합니다.
    - 흰 선은 물체 경계에 반씩 걸칩니다: 물체 안 ceil(흰 / 2), 밖 floor(흰 / 2). 검은 선은 흰 선 바깥에만.
    - 점선 길이 = max(4, 4 × 선 굵기). 뺀 물체: 흰 = 흰 윤곽의 절반(반올림), 검 = 그 절반(반올림), 점선 = max(3, 점선 // 3).
line_width 를 주면 예전 계약 그대로입니다(흰 2 × floor(line_width / 2), 최소 2. test_qa_draw.py 의 매개변수 시험).
아래 값은 정의에서 손으로 셈한 것입니다(반올림은 0.5 올림). 고치기 전 판(긴 변 / 1500 규칙)에서는 상수가 없고 값이
달라 실패합니다(예: 4960 × 7016 은 예전 흰 4 px, 9900 × 14000 은 예전 흰 8 px).
"""

import numpy as np
import pytest

from plantimg import qa
from plantimg.qa import draw_qa, qa_style

GRAY = 128

# (모양, 물체 지름) → (line, 흰, 검, 점선, 뺀 흰, 뺀 검, 뺀 점선)
CASES = [
    ((400, 600), None, (2, 2, 1, 8, 1, 1, 3)),              # 2 × 600/1600 = 0.75 → 최소 2
    ((1100, 1600), None, (2, 2, 1, 8, 1, 1, 3)),            # 2.0
    ((1200, 1999), None, (2, 2, 1, 8, 1, 1, 3)),            # 2.49 → 2
    ((1200, 2000), None, (3, 3, 2, 12, 2, 1, 4)),           # 2.5 → 3(0.5 올림), 검 1.5 → 2
    ((2480, 3508), None, (4, 4, 2, 16, 2, 1, 5)),           # 4.385 → 4
    ((6000, 4000), None, (8, 8, 4, 32, 4, 2, 10)),          # 7.5 → 8
    ((4960, 7016), None, (9, 9, 5, 36, 5, 3, 12)),          # 8.77 → 9, 검 4.5 → 5
    ((14000, 9900), None, (18, 18, 9, 72, 9, 5, 24)),       # 17.5 → 18
    # 물체가 작으면 지름 / 15 를 넘지 않게(예전 규칙 그대로)
    ((4960, 7016), 107.0, (7, 7, 4, 28, 4, 2, 9)),          # floor(107 / 15) = 7
    ((14000, 9900), 30.0, (2, 2, 1, 8, 1, 1, 3)),           # floor(30 / 15) = 2
    ((14000, 9900), 20.0, (1, 2, 1, 4, 1, 1, 3)),           # floor(20 / 15) = 1 → 선 1, 흰은 최소 2(예전과 같음)
]


def test_기준_상수():
    assert qa.LINE_REFERENCE_SIDE == 1600 and qa.LINE_REFERENCE_WHITE == 2
    assert "LINE_REFERENCE_SIDE" in qa.__all__ and "LINE_REFERENCE_WHITE" in qa.__all__
    assert "긴 변 1600 px 로 볼 때 흰 선 2 px" in qa.__doc__


@pytest.mark.parametrize("shape, diameter, want", CASES)
def test_선_굵기_값(shape, diameter, want):
    s = qa_style(shape, diameter)
    got = (s["line"], s["outline_white"], s["outline_black"], s["dash"], s["excluded_white"], s["excluded_black"],
           s["excluded_dash"])
    assert got == want
    assert s["halo"] == s["outline_black"]
    assert s["excluded_white"] < s["outline_white"] or s["outline_white"] == 2
    assert s["excluded_dash"] < s["dash"]


@pytest.mark.parametrize("long_side", [1600, 1999, 2000, 2400, 3508, 5000, 7016, 9000, 14000, 20000])
def test_긴_변_1600_축소본에서_흰_선이_2px_가까이(long_side):
    """물체 크기 제한이 없을 때 흰 선을 긴 변 1600 px 로 줄여 보면 2 px ± 반올림 몫(0.5 × 1600 / 긴 변)."""
    s = qa_style((long_side // 2, long_side), None)
    white = s["outline_white"]
    assert abs(white - 2.0 * long_side / 1600.0) <= 0.5
    preview = white * 1600.0 / long_side
    assert abs(preview - 2.0) <= 0.5 * 1600.0 / long_side + 1e-9
    assert abs(s["outline_black"] - white / 2.0) <= 0.5


def test_홀수_흰_선은_안쪽이_1px_더_많고_검은_선은_바깥에만():
    """2000 px 사진: 흰 3 px(안 2 + 밖 1), 바깥 검 2 px. 물체 안쪽에는 검은 선이 없습니다."""
    shape = (1200, 2000)
    rgb = np.full(shape + (3,), GRAY, dtype=np.uint8)
    labels = np.zeros(shape, dtype=np.int32)
    labels[400:800, 600:1000] = 1
    out = draw_qa(rgb, labels, numbers=False)
    col = out[:, 800, 0]
    # 위 변(물체 첫 행 400)을 가로지르는 열: 회색 · 검 2 · 흰 1(밖) · 흰 2(안) · 회색
    np.testing.assert_array_equal(col[395:404], [GRAY, GRAY, 0, 0, 255, 255, 255, GRAY, GRAY])
    row = out[600, :, 0]
    # 오른쪽 변(물체 마지막 열 999): 회색 · 흰 2(안) · 흰 1(밖) · 검 2 · 회색
    np.testing.assert_array_equal(row[996:1005], [GRAY, GRAY, 255, 255, 255, 0, 0, GRAY, GRAY])
    assert not np.any(out[labels > 0][:, 0] == 0)


def test_line_width_를_주면_예전_계약_그대로():
    for lw, white, black in [(1, 2, 1), (3, 2, 1), (9, 8, 4), (18, 18, 9)]:
        s = qa_style((14000, 9900), None, line_width=lw)
        assert (s["line"], s["outline_white"], s["outline_black"]) == (lw, white, black)
        assert s["dash"] == max(4, 4 * lw)


# ---------------------------------------------------------------------------
# 작은 물체는 그 물체의 지름으로 선을 가늘게(QA-6 확인에서 나온 보완)
# ---------------------------------------------------------------------------
# 기준 보기 크기로 큰 사진의 선이 굵어지면(7016 px 에서 흰 9 px) 넓이 중앙값으로 정한 굵기가 같은 사진의 작은 물체
# (잡티·깨진 낟알)를 덮었습니다(7016 × 4960 합성 장면의 넓이 약 76 px 잡티 153개가 모두 흰 선에 덮임). 그래서 qa_style 의
# '지름 / 15' 규칙을 물체마다 그 물체의 지름에도 적용합니다(그림 전체 값보다 굵어지지는 않음. line_width 를 주면 쓰지 않음).

BIG_SHAPE = (4960, 7016)
FG = 200


def big_scene():
    """큰 네모 셋(200 × 200, 지름 225.7 → 15 ≥ 9 라 그림 전체 굵기) + 작은 네모 하나(10 × 10, 지름 11.3 → 선 1, 흰 2)."""
    rgb = np.full(BIG_SHAPE + (3,), GRAY, dtype=np.uint8)
    labels = np.zeros(BIG_SHAPE, dtype=np.int32)
    for k, (y, x) in enumerate([(1000, 1000), (1000, 3000), (3000, 1000)], start=1):
        labels[y:y + 200, x:x + 200] = k
    labels[3000:3010, 3000:3010] = 4
    rgb[labels > 0] = FG
    return rgb, labels


def test_작은_물체의_선은_그_물체_지름으로_가늘다():
    rgb, labels = big_scene()
    out = draw_qa(rgb, labels, numbers=False)
    # 큰 물체(1번 위 변, 첫 행 1000): 회색 · 검 5 · 흰 4(밖) · 흰 5(안) · 물체 색
    col = out[985:1011, 1100, 0]
    np.testing.assert_array_equal(col, [GRAY] * 6 + [0] * 5 + [255] * 9 + [FG] * 6)
    # 작은 물체(4번 위 변, 첫 행 3000): 회색 · 검 1 · 흰 1(밖) · 흰 1(안) · 물체 색. 안쪽이 보입니다.
    col = out[2996:3006, 3005, 0]
    np.testing.assert_array_equal(col, [GRAY, GRAY, 0, 255, 255, FG, FG, FG, FG, FG])
    tiny = out[3000:3010, 3000:3010, 0]
    assert (tiny == FG).sum() == 8 * 8                     # 안쪽 1 px 띠만 흰 선
    # 물체마다의 굵기 계산(_object_line): (안, 밖, 검, 점선)
    style = qa_style(BIG_SHAPE, 2.0 * np.sqrt(40000 / np.pi))
    assert qa._object_line(style, 40000) == (5, 4, 5, 36)
    assert qa._object_line(style, 100) == (1, 1, 1, 8)
    assert qa._object_line(style, 2.0) == (1, 1, 1, 8)
    # 지름 45~59 px → 선 3(흰 3, 검 2), 점선 12
    assert qa._object_line(style, np.pi * (50 / 2.0) ** 2) == (2, 1, 2, 12)


def test_작은_물체의_점선도_그_물체_굵기로_짧다():
    """'split' 표시 작은 물체의 점선 길이는 max(4, 4 × 그 물체의 흰 선) = 8 px 이라 둘레(약 36 px)에서 끊겨 보입니다."""
    rgb, labels = big_scene()
    out = draw_qa(rgb, labels, numbers=False, flags={4: ["split"]})
    ring = out[2999, 2999:3011, 0]                         # 위 변 바로 밖(흰 선 밖 1 px 줄)
    assert (ring == 255).any() and (ring == 0).any()


def test_line_width_를_주면_물체마다_가늘게_하지_않는다():
    rgb, labels = big_scene()
    out = draw_qa(rgb, labels, numbers=False, line_width=9)
    # 작은 물체도 흰 8(안 4 + 밖 4) + 검 4: 위 변(첫 행 3000) 위로 검 4 · 흰 4
    col = out[2991:3004, 3005, 0]
    np.testing.assert_array_equal(col, [GRAY] + [0] * 4 + [255] * 8)


def test_2000px_아래_사진은_물체마다_굵기를_바꿔도_예전과_같다():
    """긴 변 2000 px 아래(흰 2 px)에서는 물체 크기와 상관없이 흰 2 + 검 1, 점선은 그림 전체 값(예전과 같음)."""
    for diameter in (None, 20.0, 40.0, 300.0):
        style = qa_style((1100, 1600), diameter)
        for area in (2.0, 100.0, 700.0, 5000.0, 90000.0):
            w_in, w_out, black, dash = qa._object_line(style, area)
            assert (w_in, w_out, black) == (1, 1, 1)
            assert dash == style["dash"]
