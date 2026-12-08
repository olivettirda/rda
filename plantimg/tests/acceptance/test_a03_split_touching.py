"""a03: split_touching 이 맞닿은 두 알은 둘로, 한 알은 그대로 두는지 확인합니다(임시 기준).

docs/SPEC.md 8장: split_touching(mask) -> 정수 라벨 영상. 0 = 배경.
docs/SPEC.md 5.4: 한 알(직사각형·오목한 낟알·고리 포함)은 나뉘지 않고, 맞닿은 두 알은 나뉩니다.

기대값의 출처는 (가) 합성 영상을 만들 때 아는 정답(픽셀 수, 대칭)뿐입니다.
묶음의 기준 테스트는 ImageJ Watershed 결과와 넓이 2 % 이내인지 보는데, ImageJ 결과가 이 세션에는
없으므로 '겹치기 전 두 알의 넓이'와 '대칭축으로 가른 두 쪽'을 정답으로 삼고 같은 2 % 를 씁니다.
"""

from __future__ import annotations

import numpy as np
import pytest
from scipy import ndimage

from . import synth

AREA_TOL = 0.02       # SPEC 8장 test_03 의 허용오차(넓이 2 %)
SINGLES = synth.single_shapes()


def label_areas(labels):
    """0 이 아닌 라벨마다의 픽셀 수를 {라벨: 픽셀 수} 로 돌려드립니다."""
    ids, counts = np.unique(labels[labels != 0], return_counts=True)
    return {int(i): int(c) for i, c in zip(ids, counts)}


def check_label_image(labels, mask):
    """반환 형식: 정수 배열, 마스크와 같은 모양, 배경은 0, 음수 없음."""
    assert isinstance(labels, np.ndarray)
    assert labels.shape == mask.shape, "모양이 마스크와 달라졌습니다: %s" % (labels.shape,)
    assert np.issubdtype(labels.dtype, np.integer), "정수 배열이어야 합니다: %s" % labels.dtype
    assert labels.min() >= 0
    assert not labels[~mask].any(), "배경 픽셀에 라벨이 붙었습니다(0 = 배경이어야 합니다)."


def test_반환은_정수_라벨_영상이고_배경은_0(api):
    mask, _, _ = synth.touching_pair_symmetric()
    labels = api.split_touching(mask)
    check_label_image(labels, mask)


def test_빈_마스크는_전부_0(api):
    mask = np.zeros((30, 40), dtype=bool)
    labels = api.split_touching(mask)
    check_label_image(labels, mask)
    assert not labels.any()


@pytest.mark.parametrize("name", list(SINGLES))
def test_한_알은_나뉘지_않고_픽셀이_그대로다(api, name):
    # 출처 (가): 생성기가 만든 한 알(8-연결 성분 1개). SPEC 5.4.
    mask = SINGLES[name]
    labels = api.split_touching(mask)
    check_label_image(labels, mask)
    areas = label_areas(labels)
    assert len(areas) == 1, "한 알이 %d개로 나뉘었습니다: %s" % (len(areas), areas)
    assert np.array_equal(labels != 0, mask), "한 알의 픽셀이 원래와 달라졌습니다."


def test_좌우_대칭으로_맞닿은_두_알은_둘로_나뉜다(api):
    # 출처 (가): 좌우 대칭 영상이므로 정답은 대칭축(x = 120)으로 가른 두 쪽입니다.
    mask, left, right = synth.touching_pair_symmetric()
    total = int(mask.sum())
    labels = api.split_touching(mask)
    check_label_image(labels, mask)
    areas = label_areas(labels)
    assert len(areas) == 2, "라벨이 2개여야 하는데 %d개입니다: %s" % (len(areas), areas)
    a1, a2 = sorted(areas.values())
    # 두 넓이가 서로 2 % 이내.
    assert abs(a1 - a2) / ((a1 + a2) / 2.0) <= AREA_TOL, "두 쪽의 넓이가 다릅니다: %d, %d" % (a1, a2)
    # 합이 원래 넓이의 98 % 이상(가르는 선으로 잃는 픽셀은 조금뿐이어야 합니다).
    assert a1 + a2 >= 0.98 * total
    # 각 쪽이 대칭축으로 가른 정답과 넓이 2 % 이내이고, 실제로 왼쪽·오른쪽에 놓여 있어야 합니다.
    half = int(left.sum())
    sides = []
    for lab, area in areas.items():
        assert abs(area - half) / half <= AREA_TOL
        on_left = int(((labels == lab) & left).sum())
        on_right = int(((labels == lab) & right).sum())
        sides.append("L" if on_left > on_right else "R")
        assert max(on_left, on_right) >= 0.98 * area, "한 라벨이 대칭축 양쪽에 걸쳐 있습니다."
    assert sorted(sides) == ["L", "R"]


def test_크기가_다른_맞닿은_두_알은_둘로_나뉜다(api):
    # 출처 (가): 겹치기 전 타원 각각의 픽셀 수(겹친 부분은 작은 알의 0.5 % 로 허용오차보다 작습니다).
    mask, e1, e2 = synth.touching_pair_asymmetric()
    labels = api.split_touching(mask)
    check_label_image(labels, mask)
    areas = label_areas(labels)
    assert len(areas) == 2, "라벨이 2개여야 하는데 %d개입니다: %s" % (len(areas), areas)
    small, big = sorted(areas.values())
    assert abs(big - int(e1.sum())) / e1.sum() <= AREA_TOL
    assert abs(small - int(e2.sum())) / e2.sum() <= AREA_TOL
    assert small + big >= 0.98 * int(mask.sum())
    # 큰 라벨은 큰 알 위에, 작은 라벨은 작은 알 위에 있어야 합니다.
    big_lab = max(areas, key=areas.get)
    small_lab = min(areas, key=areas.get)
    assert ((labels == big_lab) & e1).sum() >= 0.98 * areas[big_lab]
    assert ((labels == small_lab) & e2).sum() >= 0.98 * areas[small_lab]


def test_맞닿은_한_쌍과_떨어진_한_알은_라벨_3개(api):
    # 출처 (가): 생성기가 아는 알의 수.
    mask, n_expected = synth.three_grains_one_pair()
    labels = api.split_touching(mask)
    check_label_image(labels, mask)
    areas = label_areas(labels)
    assert len(areas) == n_expected, "라벨이 %d개여야 하는데 %d개입니다." % (n_expected, len(areas))
    # 세 알은 같은 크기의 타원이므로 넓이가 서로 비슷해야 합니다(가장 큰 것과 작은 것의 차이 3 % 이내:
    # 맞닿은 쌍은 4 px 겹쳐 있어 한 알의 넓이가 떨어진 알(8796 px)보다 약 0.7 % 작습니다(8736 px)).
    vals = sorted(areas.values())
    assert (vals[-1] - vals[0]) / vals[-1] <= 0.03
    assert sum(vals) >= 0.98 * int(mask.sum())


def test_떨어진_두_알은_각자_라벨을_받고_픽셀이_그대로다(api):
    # 출처 (가): 8-연결 성분 2개. 닿지 않았으므로 잃는 픽셀이 없어야 합니다.
    shape = (150, 330)
    e1 = synth.ellipse_mask(shape, 85.0, 75.0, 70.0, 40.0, 0.0)
    e2 = synth.ellipse_mask(shape, 245.0, 75.0, 70.0, 40.0, 25.0)
    mask = e1 | e2
    _, n = ndimage.label(mask, structure=np.ones((3, 3)))
    assert n == 2, "생성기 오류: 두 알이 닿았습니다."
    labels = api.split_touching(mask)
    check_label_image(labels, mask)
    assert np.array_equal(labels != 0, mask)
    areas = label_areas(labels)
    assert len(areas) == 2
    assert len(np.unique(labels[e1])) == 1 and len(np.unique(labels[e2])) == 1
    assert labels[e1][0] != labels[e2][0]


# ---------------------------------------------------------------------------
# 보강(검증 S-10): SPEC 5.4 의 '한 알(직사각형·오목한 낟알·고리 포함)은 나뉘지 않는다'를
# 명세에 나온 크기로 더 엄격히 봅니다. 모양과 크기를 고른 까닭은 synth.py 와 README 에 적었습니다.
#   - 기울인 400 × 150 직사각형 8가지 각도(SPEC 4.1 의 크기)
#   - 오목부가 뚜렷한 낟알 6개(SPEC 4.1 의 F06 과 두 장폭비가 비슷한 것 3개, 폭의 22~25 % 깊이 3개)
#   - 바깥 600 × 540 고리(SPEC 4.1 의 F09) 구멍 네 가지, 그중 하나는 기울여 한 번 더
#   - 300 dpi 크기(약 59 × 35 px)의 한 알 8개와 맞닿은 쌍 6개
# 가장자리가 거친 낟알과 깊게 파인 콩팥 모양은 명세가 직접 요구하지 않아 넣지 않았습니다(S-04).
# ---------------------------------------------------------------------------

STRICT_SINGLES = synth.strict_single_shapes()


@pytest.mark.parametrize("name", list(STRICT_SINGLES))
def test_명세_크기의_한_알은_나뉘지_않고_픽셀이_그대로다(api, name):
    # 출처 (가): 생성기가 만든 한 알(8-연결 성분 1개, 생성기 점검에서 확인). SPEC 5.4.
    mask = STRICT_SINGLES[name]()
    labels = api.split_touching(mask)
    check_label_image(labels, mask)
    areas = label_areas(labels)
    assert len(areas) == 1, "한 알(%s)이 %d개로 나뉘었습니다: %s" % (name, len(areas), sorted(areas.values()))
    assert np.array_equal(labels != 0, mask), "한 알(%s)의 픽셀이 원래와 달라졌습니다." % name


@pytest.mark.parametrize("kind,overlap,line_deg", synth.PAIRS_300DPI,
                         ids=["%s_겹침%d_선%d도" % (k, o, d) for k, o, d in synth.PAIRS_300DPI])
def test_300dpi_크기의_맞닿은_두_알은_둘로_나뉜다(api, kind, overlap, line_deg):
    # 출처 (가): 거울 대칭으로 놓은 두 알이므로 정답은 대칭축으로 가른 두 쪽입니다(축 위에 중심이
    # 놓인 픽셀은 어느 쪽에도 넣지 않았습니다). 허용오차는 SPEC 8장 test_03 의 넓이 2 %.
    mask, side1, side2 = synth.mirror_pair_300dpi(kind, overlap, line_deg)
    labels = api.split_touching(mask)
    check_label_image(labels, mask)
    areas = label_areas(labels)
    assert len(areas) == 2, "라벨이 2개여야 하는데 %d개입니다: %s" % (len(areas), sorted(areas.values()))
    sides = []
    for lab, area in areas.items():
        on1 = int(((labels == lab) & side1).sum())
        on2 = int(((labels == lab) & side2).sum())
        assert max(on1, on2) >= 0.98 * area, "한 라벨이 대칭축 양쪽에 걸쳐 있습니다: %d, %d" % (on1, on2)
        truth = int(side1.sum()) if on1 > on2 else int(side2.sum())
        assert abs(area - truth) / truth <= AREA_TOL, "넓이 %d, 정답 %d" % (area, truth)
        sides.append(1 if on1 > on2 else 2)
    assert sorted(sides) == [1, 2]
    assert sum(areas.values()) >= 0.98 * int(mask.sum())


def test_bool_과_uint8_마스크가_같은_결과(api):
    """[가정] 마스크는 bool 이거나 0/255 uint8 일 수 있습니다(명세에 자료형 없음)."""
    mask, _, _ = synth.touching_pair_symmetric()
    a = api.split_touching(mask)
    b = api.split_touching(mask.astype(np.uint8) * 255)
    assert sorted(label_areas(a).values()) == sorted(label_areas(b).values())
    assert np.array_equal(a != 0, b != 0)
