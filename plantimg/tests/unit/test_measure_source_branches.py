"""ImageJ 소스의 수치 처리 때문에 '정의대로의 값'과 달라지는 갈래의 값을 고정합니다.

plantimg/_measure_imagej.py 는 ImageJ 1.54p 소스를 줄 단위로 옮긴 것이라 '정리하지 않는 것'이
원칙입니다. 아래 갈래는 정의값과 소스대로의 값이 서로 다르므로, 나중에 식을 정리하다가 값이
바뀌면 바로 드러나도록 소스대로의 값을 적어 둡니다.

1. x 와 y 를 바꿔도 같은 모양(정확히 45도·135도): EllipseFitter.getEllipseParam 이
   a11 - a22 == 0 을 0.000001 로 바꿔 넣습니다(ij/process/EllipseFitter.java 155-157줄).
2. 좌우 대칭이라 u11 이 수학적으로 0 인데 반올림으로 아주 작은 양수가 되는 물체:
   theta = HALFPI + HALFPI 가 되어 Angle 이 180.0000000000004 로 나옵니다(같은 파일 158-161줄).
3. 최대 지름이 같은 꼭짓점 쌍이 여럿인 물체에 축척을 준 경우(ij/gui/Roi.java 396-404줄).
4. 구멍 속의 고리, 그 속의 점: 물체 순서와 물체별 값.

기대값은 구현 출력에서 베끼지 않았습니다. 2차 모멘트는 분수(Fraction)로 정확히 구하고,
소스의 갈래를 손으로 풀어 얻은 닫힌 식에 넣었습니다(식의 유도는 각 함수의 주석에 있습니다).
구현은 소스처럼 atan → sin·cos → 나눗셈 순서로 계산하므로 계산 경로가 겹치지 않습니다.

한 줄 물체의 둘레가 가로와 세로에서 다른 것(모서리 3번·2번)은 test_measure_basic.py 의
test_horizontal_line_object, test_vertical_line_object 가 이미 손계산 값으로 고정하고 있습니다.
"""

import math
from fractions import Fraction

import numpy as np
import pytest

from plantimg.measure import label_objects, measure_objects

CORNER = 2.0 - math.sqrt(2.0)                  # 모서리 하나마다 둘레에서 빼는 값
EPSILON = 0.000001                             # 소스가 0 대신 넣는 값
TWELFTH = Fraction("0.08333333")               # 소스의 픽셀 크기 보정(1/12 의 근삿값)
PI = Fraction("3.14159265358979323846264338327950288419716939937510")
HALFPI = Fraction(1.5707963267949)             # 소스의 HALFPI 가 double 로 저장된 값(정확한 유리수)
HALFPI_EXCESS = float(HALFPI - PI / 2)         # 약 3.49e-15. 소스의 HALFPI 는 π/2 보다 조금 큽니다


def _mask(rows):
    return np.array([[c == "#" for c in row] for row in rows], dtype=bool)


def _exact_moments(mask):
    """물체 픽셀의 (픽셀 수, u20, u02, u11)을 분수로 정확히 구합니다(u20, u02 에는 0.08333333 을 더합니다)."""
    ys, xs = np.nonzero(mask)
    xs = [int(v) for v in xs]
    ys = [int(v) for v in ys]
    n = len(xs)
    sx = sum(xs)
    sy = sum(ys)
    u20 = Fraction(sum(x * x for x in xs), n) + TWELFTH - Fraction(sx, n) ** 2
    u02 = Fraction(sum(y * y for y in ys), n) + TWELFTH - Fraction(sy, n) ** 2
    u11 = Fraction(sum(x * y for x, y in zip(xs, ys)), n) - Fraction(sx * sy, n * n)
    return n, u20, u02, u11


# ---------------------------------------------------------------------------
# 1. 정확한 대각선 대칭 갈래
# ---------------------------------------------------------------------------

def _diagonal_branch_expectation(mask):
    """x·y 를 바꿔도 같은 모양에서 소스가 내는 (Major, Minor, Angle)과 정의대로의 (Major, Minor)입니다.

    소스의 식을 손으로 푼 것입니다. a = a11 = a22, b = |a12|, ε = 0.000001 이라 하면
      u11 > 0:  theta = 0.5·atan(2b/ε) + HALFPI
                atan(2b/ε) = π/2 − δ,  δ = atan(ε/(2b))  이므로
                theta = 3π/4 − φ,  φ = δ/2 − (HALFPI − π/2)
                cos/sin = cot(3π/4 − φ) = −tan(π/4 − φ)
      u11 < 0:  theta = −0.5·atan(2b/ε) + HALFPI = π/4 + φ,  φ = δ/2 + (HALFPI − π/2)
                cos/sin = cot(π/4 + φ) = tan(π/4 − φ)
    어느 쪽이든 z = a12·cos/sin = −k,  k = b·tan(π/4 − φ) 이고
      major = 1/sqrt(a − k), minor = 1/sqrt(a + k), 넓이를 픽셀 수 n 에 맞추면
      Major = 2·sqrt(n/π)·((a + k)/(a − k))^(1/4),  Minor = 2·sqrt(n/π)·((a − k)/(a + k))^(1/4)
    정의대로라면(ε → 0, HALFPI = π/2) φ = 0, k = b 이고 각도는 정확히 135도·45도입니다.
    """
    n, u20, u02, u11 = _exact_moments(mask)
    assert u20 == u02 and u11 != 0, "x·y 를 바꿔도 같은 모양이 아닙니다"
    m4 = 4 * abs(u02 * u20 - u11 * u11)
    a = float(u20 / m4)
    b = float(abs(u11) / m4)
    delta = math.atan(EPSILON / (2.0 * b))
    if u11 > 0:
        phi = delta / 2.0 - HALFPI_EXCESS
        angle = 135.0 - math.degrees(phi)
    else:
        phi = delta / 2.0 + HALFPI_EXCESS
        angle = 45.0 + math.degrees(phi)
    k = b * math.tan(math.pi / 4.0 - phi)
    base = 2.0 * math.sqrt(n / math.pi)
    ratio = ((a + k) / (a - k)) ** 0.25
    clean_ratio = float((u20 + abs(u11)) / (u20 - abs(u11))) ** 0.25
    return (base * ratio, base / ratio, angle), (base * clean_ratio, base / clean_ratio)


def _tilted_ellipse(sign, size=250, semi_major=120.0, semi_minor=40.0):
    """정확히 135도(sign = 1)나 45도(sign = -1)로 놓인 타원입니다. 주대각선에 대해 대칭입니다."""
    yy, xx = np.mgrid[0:size, 0:size]
    c = math.sqrt(0.5)
    dx = xx + 0.5 - size / 2.0
    dy = yy + 0.5 - size / 2.0
    mask = (((dx + sign * dy) * c) / semi_major) ** 2 + (((-sign * dx + dy) * c) / semi_minor) ** 2 <= 1.0
    assert (mask == mask.T).all()
    return mask


_DIAGONAL_CASES = {
    "점 셋, 오른쪽 아래로": _mask(["#..", ".#.", "..#"]),
    "점 셋, 왼쪽 아래로": _mask(["..#", ".#.", "#.."]),
    "작은 덩어리, 오른쪽 아래로": _mask(["##.", "###", ".##"]),
    "작은 덩어리, 왼쪽 아래로": _mask([".##", "###", "##."]),
    "타원 240x80, 135도": _tilted_ellipse(1),
    "타원 240x80, 45도": _tilted_ellipse(-1),
}


@pytest.mark.parametrize("name", list(_DIAGONAL_CASES))
def test_exact_diagonal_symmetry_branch_follows_source(name):
    mask = _DIAGONAL_CASES[name]
    (row,) = measure_objects(mask)
    (major, minor, angle), (clean_major, clean_minor) = _diagonal_branch_expectation(mask)
    assert row["Major"] == pytest.approx(major, rel=1e-9)
    assert row["Minor"] == pytest.approx(minor, rel=1e-9)
    assert row["Angle"] == pytest.approx(angle, abs=1e-9)
    assert row["AR"] == pytest.approx(major / minor, rel=1e-9)
    assert row["Round"] == pytest.approx(minor / major, rel=1e-9)
    # 넓이 맞춤은 이 갈래에서도 그대로입니다.
    assert math.pi / 4.0 * row["Major"] * row["Minor"] == pytest.approx(row["Area"], rel=1e-12)
    # 소스대로의 값은 정의값과 다릅니다. 장축은 작게, 단축은 크게, 각도는 45·135 에서 벗어납니다.
    assert row["Major"] < clean_major and row["Minor"] > clean_minor
    assert row["Angle"] not in (45.0, 135.0)
    assert 44.0 < row["Angle"] < 46.0 or 134.0 < row["Angle"] < 136.0


@pytest.mark.parametrize("flip", [False, True])
def test_three_diagonal_pixels_hand_values(flip):
    """점 셋짜리 대각선은 숫자까지 손으로 풉니다(test_measure_basic 의 같은 물체는 타원 값을 보지 않습니다).

    n = 3, xsum = ysum = 3, x2sum = y2sum = 5, xysum = 5(뒤집으면 1)
      u20 = u02 = 5/3 + 0.08333333 − 1 = 0.74999999667,  u11 = ±2/3
      m4 = 4·(u20² − u11²) = 0.4722222,  δ = atan(ε·m4/(2·|u11|)) = 3.5417e-7 rad
      각도가 45·135 에서 벗어나는 양 = δ/2 = 1.7708e-7 rad = 1.0146e-5 도
    정의대로의 장축은 고유값 u20 ± |u11| 의 비(17.0000006)의 네제곱근에서 3.968514 이고,
    소스대로는 그보다 약 7.5e-7 배만큼(절대값으로 약 3.0e-6) 작습니다.
    """
    mask = _mask(["#..", ".#.", "..#"])
    if flip:
        mask = mask[:, ::-1].copy()
    (row,) = measure_objects(mask)
    shift = 1.0146e-5
    assert row["Angle"] == pytest.approx(45.0 + shift if flip else 135.0 - shift, abs=1e-9)
    clean_major = 2.0 * math.sqrt(3.0 / math.pi) * 17.0 ** 0.25           # 3.96851...
    assert row["Major"] == pytest.approx(clean_major, rel=2e-6)
    assert 2.5e-6 < clean_major - row["Major"] < 3.5e-6
    assert row["Minor"] == pytest.approx(12.0 / (math.pi * row["Major"]), rel=1e-12)


def test_tilted_ellipse_major_is_shorter_than_definition_by_more_than_tenth_percent():
    """큰 물체에서는 차이가 눈에 띕니다. 반지름 120·40 타원을 135도로 놓으면 장축이 0.1 % 넘게 작습니다."""
    mask = _tilted_ellipse(1)
    (row,) = measure_objects(mask)
    _, (clean_major, _) = _diagonal_branch_expectation(mask)
    assert clean_major == pytest.approx(240.0, rel=0.005)                 # 정의대로는 약 240
    assert row["Major"] < clean_major * 0.999
    assert 0.01 < abs(row["Angle"] - 135.0) < 1.0


# ---------------------------------------------------------------------------
# 2. 좌우 대칭 물체의 반올림 잡음 갈래
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "rows, u11_noise",
    [
        # n = 6, xsum = 15, ysum = 4, xysum = 10.
        #   xy = 10/6 → 7505999378950827·2^-52 (올림),  y1 = 4/6 → 6004799503160661·2^-53 (내림)
        #   x1·y1 = 2.5·y1 = 7505999378950826.25·2^-52 → 7505999378950826·2^-52
        #   u11 = xy − x1·y1 = 2^-52 (수학적으로는 0)
        ([".#..#.", "#.##.#"], 2.0 ** -52),
        # 위아래로 뒤집으면 ysum = 2, xysum = 5 이고 모든 값이 절반이라 u11 = 2^-53 입니다.
        (["#.##.#", ".#..#."], 2.0 ** -53),
    ],
)
def test_mirror_symmetric_rounding_noise_branch(rows, u11_noise):
    """u11 이 수학적으로 0 인데 반올림으로 양수가 되면 소스는 theta = HALFPI + HALFPI 로 갑니다.

    손으로 푼 식: u02 < u20 이므로 tmp = a11 − a22 < 0, atan(2·a12/tmp) 는 −1e-16 쯤의 음수라
      theta < 0 → theta += HALFPI (작은 음수는 반올림으로 사라져 정확히 HALFPI)
      a12 > 0  → theta += HALFPI (정확히 2·HALFPI = π + x,  x = 2·HALFPI − π = 6.98e-15)
      cos/sin = cot(π + x) = 1/tan(x) = 1/x (x² 은 1e-29 이라 버립니다),  z = a12/x
      major = 1/sqrt(a22 + z), minor = 1/sqrt(a11 − z) 에서 major < minor 라 서로 바뀌고
      Major = 2·sqrt(n/π)·((a22 + z)/(a11 − z))^(1/4),  Minor = 2·sqrt(n/π)·((a11 − z)/(a22 + z))^(1/4)
      Angle = 180·(2·HALFPI)/π = 180.0000000000004 (정확히 180.0 이 아니라서 0 으로 바뀌지 않습니다)
    """
    mask = _mask(rows)
    assert (mask == mask[:, ::-1]).all()
    n, u20, u02, u11 = _exact_moments(mask)
    assert u11 == 0 and u02 < u20
    m4 = 4.0 * float(u02 * u20)
    a11 = float(u02) / m4
    a22 = float(u20) / m4
    x = float(2 * HALFPI - PI)
    z = (u11_noise / m4) / x
    base = 2.0 * math.sqrt(n / math.pi)
    ratio = ((a22 + z) / (a11 - z)) ** 0.25

    (row,) = measure_objects(mask)
    assert row["Major"] == pytest.approx(base * ratio, rel=1e-9)
    assert row["Minor"] == pytest.approx(base / ratio, rel=1e-9)
    assert row["Angle"] == pytest.approx(float(180 * 2 * HALFPI / PI), abs=1e-12)
    assert 180.0 < row["Angle"] < 180.000000001          # 180.0000000000004. 0 도, 180 도 아닙니다
    # 정의대로라면 Major = 2·sqrt(n/π)·(u20/u02)^(1/4) 이고 각도는 0 입니다. 소스대로는 1 % 넘게 큽니다.
    clean_major = base * float(u20 / u02) ** 0.25
    assert row["Major"] > clean_major * 1.01
    # 무게중심과 넓이는 이 갈래와 무관합니다.
    assert row["Area"] == 6.0
    assert row["X"] == pytest.approx(3.0, rel=1e-12)


def test_mirror_symmetric_noise_branch_differs_when_flipped_upside_down():
    """같은 물체를 위아래로 뒤집으면 잡음의 크기(2^-52 와 2^-53)가 달라 Major 가 달라집니다.

    정의대로라면 두 값은 같아야 합니다. 소스 그대로의 동작이므로 '고치지' 않습니다.
    """
    (up,) = measure_objects(_mask([".#..#.", "#.##.#"]))
    (down,) = measure_objects(_mask(["#.##.#", ".#..#."]))
    assert up["Area"] == down["Area"] == 6.0
    assert up["Major"] > down["Major"] * 1.01
    assert up["Angle"] == down["Angle"]


# ---------------------------------------------------------------------------
# 3. 최대 지름이 같은 꼭짓점 쌍이 여럿일 때(축척 포함)
# ---------------------------------------------------------------------------

_TIE_ROWS = [
    "..#..",
    "..#.#",
    "...#.",
    "....#",
    ".#.#.",
    "#.#..",
    "..#..",
]


def _tie_mask(left, top):
    obj = _mask(_TIE_ROWS)
    mask = np.zeros((obj.shape[0] + top + 2, obj.shape[1] + left + 3), dtype=bool)
    mask[top:top + obj.shape[0], left:left + obj.shape[1]] = obj
    return mask


@pytest.mark.parametrize("mm", [None, 0.5, 2.0, 3.0, 0.1, 0.0423, 25.4 / 600.0])
def test_feret_tie_with_scale(mm):
    """거리 제곱이 50 으로 같은 꼭짓점 쌍이 셋인 물체입니다(1² + 7² 이 둘, 5² + 5² 이 하나).

    손으로 구한 볼록껍질(ImageJ 순서: 맨 위·맨 왼쪽에서 시작해 왼쪽 변을 따라 아래로)
      (2,0) (0,5) (0,6) (2,7) (3,7) (5,4) (5,1) (3,0)        넓이 25(신발끈 공식)
    거리 제곱 50 인 쌍: A = (2,0)-(3,7),  C = (0,6)-(5,1),  B = (2,7)-(3,0)  (소스가 만나는 순서)
    픽셀 단위에서는 '>' 비교라 먼저 만난 A 가 남습니다. FeretAngle = 180 − atan(7) 도.
    축척을 곱해도 반올림이 생기지 않는 값(2의 거듭제곱, 정수)에서는 동률이 그대로라 A 입니다.
    그 밖의 축척에서는 곱한 뒤의 반올림에 따라 A 나 C 가 뽑힐 수 있습니다(B 는 A 와 값이 비트까지
    같아서 뽑히지 않습니다). 어느 쪽이든 Feret 값은 sqrt(50)·mm 이고, 끝점과 각도는 같은 쌍의
    것이어야 합니다. FeretX, FeretY 는 축척을 주어도 픽셀 좌표입니다.
    """
    left, top = 3, 2
    (row,) = measure_objects(_tie_mask(left, top), mm_per_px=mm)
    scale = 1.0 if mm is None else mm
    assert row["Feret"] == pytest.approx(math.sqrt(50.0) * scale, rel=1e-12)
    pair_a = ((2.0 + left, 0.0 + top), 180.0 - math.degrees(math.atan(7.0)))
    pair_c = ((0.0 + left, 6.0 + top), 45.0)
    start = (row["FeretX"], row["FeretY"])
    if mm is None or mm in (0.5, 2.0, 3.0):
        assert start == pair_a[0]
    else:
        assert start in (pair_a[0], pair_c[0])
    expected_angle = pair_a[1] if start == pair_a[0] else pair_c[1]
    assert row["FeretAngle"] == pytest.approx(expected_angle, abs=1e-9)
    # 최소 지름: 변 (2,0)-(0,5) 에 캘리퍼스를 대면 맞은편 (5,4) 까지 23/sqrt(29) 로 가장 좁습니다
    # (다른 변: 7, 5, 15/sqrt(5), 17/sqrt(13)).
    assert row["MinFeret"] == pytest.approx(23.0 / math.sqrt(29.0) * scale, rel=1e-12)
    assert row["Area"] == pytest.approx(10.0 * scale * scale, rel=1e-12)
    assert row["Solidity"] == pytest.approx(10.0 / 25.0, rel=1e-12)


# ---------------------------------------------------------------------------
# 4. 구멍 속의 고리, 그 속의 점
# ---------------------------------------------------------------------------

def test_nested_rings_and_dot_follow_scan_order():
    """15×15 고리(두께 2) 안에 7×7 고리(두께 2), 그 안에 점 하나입니다.

    서로 닿지 않으므로 물체는 셋이고, 맨 윗줄이 위에 있는 것부터(바깥 고리, 안쪽 고리, 점) 나옵니다.
    넓이는 구멍과 구멍 속 물체를 빼고, 둘레·볼록껍질은 바깥 윤곽만 봅니다.
    """
    mask = np.zeros((15, 15), dtype=bool)
    mask[0:15, 0:15] = True
    mask[2:13, 2:13] = False
    mask[4:11, 4:11] = True
    mask[6:9, 6:9] = False
    mask[7, 7] = True
    rows = measure_objects(mask)
    assert [r["Label"] for r in rows] == [1, 2, 3]
    assert [r["Area"] for r in rows] == [15 * 15 - 11 * 11, 7 * 7 - 3 * 3, 1.0]
    boxes = [(r["BX"], r["BY"], r["Width"], r["Height"]) for r in rows]
    assert boxes == [(0, 0, 15, 15), (4, 4, 7, 7), (7, 7, 1, 1)]
    expected_perimeters = [60 - 4 * CORNER, 28 - 4 * CORNER, 4 - 2 * CORNER]
    expected_solidity = [104 / 225, 40 / 49, 1.0]
    expected_feret = [15 * math.sqrt(2.0), 7 * math.sqrt(2.0), math.sqrt(2.0)]
    for r, perimeter, solidity, feret in zip(rows, expected_perimeters, expected_solidity, expected_feret):
        assert r["Perim."] == pytest.approx(perimeter, rel=1e-12)
        assert r["Solidity"] == pytest.approx(solidity, rel=1e-12)
        assert r["Feret"] == pytest.approx(feret, rel=1e-12)
        assert r["X"] == pytest.approx(7.5, rel=1e-12) and r["Y"] == pytest.approx(7.5, rel=1e-12)
    labels = label_objects(mask)
    assert labels[0, 0] == 1 and labels[4, 4] == 2 and labels[7, 7] == 3
    assert labels[2, 2] == 0 and labels[6, 6] == 0
