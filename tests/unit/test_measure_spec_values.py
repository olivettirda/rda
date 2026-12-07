"""docs/SPEC.md 4장에 인용된 숫자를 되짚어 봅니다.

이 환경에서는 ImageJ 를 실행할 수 없고 기준 영상(tests/fixtures)도 없어서, 명세에 적힌
모양을 직접 그려 비교합니다. 그리는 규칙(픽셀 중심이 도형 안이면 물체)과 놓는 방향은
명세에 없으므로 여기서 정한 것입니다. 그래서 이 시험이 통과한다고 기준 영상의 값과
같다는 뜻은 아닙니다. 기준 영상이 들어오면 tests/golden 이 그 일을 합니다.
"""

import math

import numpy as np
import pytest

from plantimg.measure import measure_objects


def _ellipse_mask(semi_a, semi_b, shape, cx, cy, theta=0.0):
    """픽셀 중심 (x+0.5, y+0.5) 이 타원 안(경계 포함)이면 물체로 칩니다."""
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    dx = xx + 0.5 - cx
    dy = yy + 0.5 - cy
    u = dx * math.cos(theta) + dy * math.sin(theta)
    v = -dx * math.sin(theta) + dy * math.cos(theta)
    return (u / semi_a) ** 2 + (v / semi_b) ** 2 <= 1.0


def _ramanujan_perimeter(a, b):
    h = ((a - b) / (a + b)) ** 2
    return math.pi * (a + b) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))


def test_spec_4_3_ellipse_600_by_200_perimeter_and_circularity():
    """SPEC 4.3: 장·단축 600 x 200 타원에서 ImageJ 둘레 1402.6, 원형도 0.602.

    축에 나란하고 중심이 픽셀 모서리(정수 좌표)에 놓인 타원으로 그렸습니다.
    """
    mask = _ellipse_mask(300, 100, (260, 660), 330, 130)
    (row,) = measure_objects(mask)
    assert row["Perim."] == pytest.approx(1402.6, abs=0.05)
    assert row["Circ."] == pytest.approx(0.602, abs=0.0005)
    # 명세의 '이론 둘레 약 1336.5, 이론 원형도 0.663' 도 식으로 확인합니다.
    theory = _ramanujan_perimeter(300, 100)
    assert theory == pytest.approx(1336.5, abs=0.05)
    assert 4 * math.pi * (math.pi * 300 * 100) / theory ** 2 == pytest.approx(0.663, abs=0.0005)
    # ImageJ 방식 둘레가 이론값보다 약 5 % 큽니다.
    assert row["Perim."] / theory == pytest.approx(1.05, abs=0.005)
    # 타원 지표는 도형의 값에 가깝게 나와야 합니다.
    assert row["Major"] == pytest.approx(600, rel=2e-3)
    assert row["Minor"] == pytest.approx(200, rel=2e-3)
    assert row["Feret"] == pytest.approx(600, rel=2e-3)
    assert row["MinFeret"] == pytest.approx(200, rel=2e-3)
    assert row["Area"] == pytest.approx(math.pi * 300 * 100, rel=1e-3)


def test_spec_4_1_rectangle_three_definitions_differ():
    """SPEC 4.1: 400 x 150 직사각형에서 세 정의의 길이가 다릅니다.

    축에 나란한 직사각형이라 닫힌 식으로 확인합니다:
    타원 장축 800/sqrt(pi) = 451.35, Feret 는 대각선, 사각형 긴 변은 400.
    """
    mask = np.zeros((200, 460), dtype=np.uint8)
    mask[25:175, 30:430] = 255
    (row,) = measure_objects(mask)
    assert row["Major"] == pytest.approx(800 / math.sqrt(math.pi), rel=1e-7)
    assert round(row["Major"], 2) == 451.35
    assert row["AR"] == pytest.approx(400 / 150, rel=1e-7)
    assert row["Feret"] == pytest.approx(math.hypot(400, 150), rel=1e-12)
    assert row["RectL"] == pytest.approx(400.0, rel=1e-12)
    assert row["RectW"] == pytest.approx(150.0, rel=1e-12)
    assert row["Major"] > row["Feret"] > row["RectL"]


def test_spec_4_2_skimage_major_axis_is_2_33_percent_larger_on_rectangle():
    """SPEC 4.2 의 표: 직사각형에서 scikit-image 의 장축이 ImageJ 방식보다 2.33 % 큽니다.

    scikit-image 는 넓이 맞춤을 하지 않아 4*sqrt((w² - 1)/12) 을 냅니다. 비교용으로만 부릅니다.
    """
    regionprops = pytest.importorskip("skimage.measure").regionprops
    mask = np.zeros((200, 460), dtype=np.uint8)
    mask[25:175, 30:430] = 1
    (row,) = measure_objects(mask)
    props = regionprops(mask)[0]
    assert props.axis_major_length == pytest.approx(4 * math.sqrt((400 ** 2 - 1) / 12), rel=1e-9)
    percent = (props.axis_major_length / row["Major"] - 1) * 100
    assert percent == pytest.approx(2.33, abs=0.005)
    # 장폭비(타원)는 거의 같습니다(표의 0.002 %).
    ar_percent = abs(props.axis_major_length / props.axis_minor_length / row["AR"] - 1) * 100
    assert ar_percent == pytest.approx(0.002, abs=0.0005)


def test_hollow_ring_ellipse_follows_area_not_outline():
    """SPEC 4.1: 속 빈 고리에서 타원 장축은 구멍을 뺀 넓이에 맞춰져 바깥지름보다 훨씬 작습니다.

    바깥 반지름 60, 안 반지름 45 인 고리로 정의대로 확인합니다(모멘트가 원대칭이므로
    Major = Minor = 2*sqrt(Area/pi)).
    """
    outer = _ellipse_mask(60, 60, (130, 131), 65, 65)
    inner = _ellipse_mask(45, 45, (130, 131), 65, 65)
    ring = outer & ~inner
    (row,) = measure_objects(ring)
    (disc,) = measure_objects(outer)
    assert row["Area"] == float(ring.sum()) < disc["Area"]
    # 둘레, Feret, 볼록껍질은 바깥 윤곽이므로 꽉 찬 원반과 같습니다.
    for key in ["Perim.", "Feret", "MinFeret", "RectL", "RectW", "FeretAngle"]:
        assert row[key] == disc[key], key
    assert row["Solidity"] == pytest.approx(disc["Solidity"] * ring.sum() / outer.sum(), rel=1e-12)
    expected_axis = 2 * math.sqrt(ring.sum() / math.pi)
    assert row["Major"] == pytest.approx(expected_axis, rel=1e-6)
    assert row["Minor"] == pytest.approx(expected_axis, rel=1e-6)
    assert row["Major"] < 0.7 * row["Feret"]
