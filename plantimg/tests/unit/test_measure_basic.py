"""measure_objects 의 손계산 값과 경계 사례를 확인합니다.

기대값은 모두 정의나 닫힌 식, 손계산에서 나온 것입니다(구현 출력에서 베끼지 않았습니다).
ImageJ 를 이 환경에서 실행할 수 없어서, ImageJ 소스의 주석에 적힌 값과
소스의 반복문을 손으로 따라가 얻은 값을 기준으로 삼았습니다.
"""

import math

import numpy as np
import pytest

from plantimg.measure import label_objects, measure_labels, measure_objects

CORNER = 2.0 - math.sqrt(2.0)      # 모서리 하나마다 둘레에서 빼는 값
SQRT_PI = math.sqrt(math.pi)

REQUIRED_KEYS = [
    "Area", "Perim.", "Major", "Minor", "Feret", "MinFeret", "Circ.", "AR",
    "Round", "Solidity", "X", "Y", "RectL", "RectW",
]
EXTRA_KEYS = ["Angle", "FeretAngle", "FeretX", "FeretY", "BX", "BY", "Width", "Height"]


def rect_mask(shape, x, y, w, h, dtype=bool):
    m = np.zeros(shape, dtype=dtype)
    m[y:y + h, x:x + w] = 1
    return m


def close(a, b, rel=1e-9):
    return a == pytest.approx(b, rel=rel, abs=1e-12)


# ---------------------------------------------------------------------------
# 물체 없음, 입력 검사
# ---------------------------------------------------------------------------

def test_no_object_returns_empty_list():
    assert measure_objects(np.zeros((7, 9), dtype=bool)) == []
    assert measure_objects(np.zeros((7, 9), dtype=np.uint8)) == []
    assert measure_objects(np.zeros((7, 9), dtype=bool), mm_per_px=0.1) == []


def test_zero_size_mask_returns_empty_list():
    assert measure_objects(np.zeros((0, 5), dtype=bool)) == []
    assert label_objects(np.zeros((0, 5), dtype=bool)).shape == (0, 5)


def test_mask_must_be_two_dimensional():
    with pytest.raises(ValueError):
        measure_objects(np.zeros((4, 4, 3), dtype=np.uint8))
    with pytest.raises(ValueError):
        measure_objects(np.zeros(5, dtype=bool))


def test_keys_and_types():
    rows = measure_objects(rect_mask((10, 12), 2, 3, 5, 4))
    assert len(rows) == 1
    row = rows[0]
    for key in REQUIRED_KEYS + EXTRA_KEYS:
        assert key in row, key
        assert type(row[key]) is float, key
    assert type(row["Label"]) is int
    assert row["Label"] == 1


def test_bool_and_uint8_masks_give_same_result():
    b = rect_mask((20, 30), 4, 5, 11, 7)
    b[5, 4] = False                       # 모서리 하나를 떼어 낸 모양
    u1 = b.astype(np.uint8)
    u255 = u1 * 255
    u7 = u1 * 7                           # 0 이 아닌 값은 모두 물체입니다
    expected = measure_objects(b)
    assert measure_objects(u1) == expected
    assert measure_objects(u255) == expected
    assert measure_objects(u7) == expected
    assert measure_objects(b.astype(np.int32)) == expected


def test_non_contiguous_mask_view():
    big = np.zeros((40, 40), dtype=np.uint8)
    big[4:20:2, 6:30:2] = 1               # 한 칸 걸러 보면 4..(8칸) × 6..(12칸) 직사각형
    view = big[::2, ::2]
    rows = measure_objects(view)
    assert len(rows) == 1
    assert rows[0]["Area"] == 8 * 12


# ---------------------------------------------------------------------------
# ImageJ 소스 주석의 손계산 값 (PolygonRoi.getTracedPerimeter)
# ---------------------------------------------------------------------------

def test_one_pixel_object():
    m = np.zeros((5, 6), dtype=bool)
    m[2, 3] = True
    (row,) = measure_objects(m)
    assert row["Area"] == 1.0
    # 소스 주석: 1x1 은 경계 길이 4, 모서리 2개만 세어 4 - 2*(2 - sqrt(2))
    assert close(row["Perim."], 4 - 2 * CORNER)
    assert close(row["X"], 3.5) and close(row["Y"], 2.5)
    assert close(row["Feret"], math.sqrt(2.0))
    assert close(row["MinFeret"], 1.0)
    # 마스크가 없는 가지: major = width*2/sqrt(pi)
    assert close(row["Major"], 2 / SQRT_PI, rel=1e-8)
    assert close(row["Minor"], 2 / SQRT_PI, rel=1e-8)
    assert close(row["AR"], 1.0)
    assert close(row["Round"], 1.0, rel=1e-8)
    assert close(row["Solidity"], 1.0)
    # 4*pi*1/(2*sqrt(2))^2 = pi/2 > 1 이므로 1 로 자릅니다
    assert row["Circ."] == 1.0
    assert close(row["RectL"], 1.0) and close(row["RectW"], 1.0)
    assert (row["BX"], row["BY"], row["Width"], row["Height"]) == (3.0, 2.0, 1.0, 1.0)


def test_two_by_two_object():
    (row,) = measure_objects(rect_mask((6, 6), 1, 2, 2, 2))
    assert row["Area"] == 4.0
    # 소스 주석: 2x2 는 경계 길이 8, 모서리 4개 → 8 - 4*(2 - sqrt(2))
    assert close(row["Perim."], 8 - 4 * CORNER)
    assert close(row["X"], 2.0) and close(row["Y"], 3.0)
    assert close(row["Feret"], 2 * math.sqrt(2.0))
    assert close(row["MinFeret"], 2.0)
    assert close(row["Major"], 4 / SQRT_PI, rel=1e-7)
    assert close(row["Minor"], 4 / SQRT_PI, rel=1e-7)
    # 4*pi*4/(4*sqrt(2))^2 = pi/2 > 1
    assert row["Circ."] == 1.0


# ---------------------------------------------------------------------------
# 축에 나란한 직사각형의 닫힌 식
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("w,h", [(400, 150), (150, 400), (2, 2), (7, 3), (3, 7), (20, 20), (2, 9)])
def test_axis_aligned_rectangle_closed_form(w, h):
    bx, by = 5, 4
    (row,) = measure_objects(rect_mask((h + 11, w + 13), bx, by, w, h))
    long_side, short_side = max(w, h), min(w, h)
    perim = 2 * (w + h) - 4 * CORNER
    assert row["Area"] == float(w * h)
    assert close(row["Perim."], perim)
    assert close(row["Feret"], math.hypot(w, h))
    assert close(row["MinFeret"], short_side)
    # 타원: 2차 중심모멘트(+1/12) 는 w²/12, h²/12 → 모양이 같은 타원의 축비는 w:h,
    # 넓이를 w*h 에 맞추면 pi/4 * Major * Minor = w*h → Major = 2*긴 변/sqrt(pi)
    # (소스의 1/12 근삿값 0.08333333 때문에 1e-7 까지만 맞춥니다)
    assert close(row["Major"], 2 * long_side / SQRT_PI, rel=1e-7)
    assert close(row["Minor"], 2 * short_side / SQRT_PI, rel=1e-7)
    assert close(row["AR"], long_side / short_side, rel=1e-7)
    assert close(row["Round"], short_side / long_side, rel=1e-7)
    assert close(row["Circ."], min(1.0, 4 * math.pi * w * h / perim ** 2))
    assert close(row["Solidity"], 1.0)
    assert close(row["X"], bx + w / 2) and close(row["Y"], by + h / 2)
    assert close(row["RectL"], long_side) and close(row["RectW"], short_side)
    assert (row["BX"], row["BY"], row["Width"], row["Height"]) == (bx, by, w, h)
    if w != h:
        assert close(row["Angle"], 0.0 if w > h else 90.0)
    # 대각선 둘의 길이가 같으면 ImageJ 는 껍질 꼭짓점 순서에서 먼저 만나는 쌍,
    # 곧 왼쪽 위 → 오른쪽 아래 대각선을 고릅니다. 각도는 180 - atan(h/w).
    assert close(row["FeretAngle"], 180 - math.degrees(math.atan2(h, w)))
    assert (row["FeretX"], row["FeretY"]) == (bx, by)


def test_spec_rectangle_400_by_150():
    """SPEC 4.1 의 숫자: 타원 장축 451.3, 장폭비(타원) 2.667."""
    (row,) = measure_objects(rect_mask((200, 500), 30, 20, 400, 150))
    assert row["Major"] == pytest.approx(451.35, abs=0.005)      # 800/sqrt(pi) = 451.3517
    assert row["AR"] == pytest.approx(2.667, abs=0.0005)
    assert row["Feret"] == pytest.approx(427.2, abs=0.05)         # sqrt(400² + 150²)


# ---------------------------------------------------------------------------
# 한 줄짜리 물체 (ParticleAnalyzer 가 마스크를 만들지 않는 경우)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("n", [2, 3, 7, 30])
def test_horizontal_line_object(n):
    (row,) = measure_objects(rect_mask((5, n + 4), 2, 1, n, 1))
    assert row["Area"] == float(n)
    # 추적은 첫 줄의 오른쪽 끝에서 아래로 시작하므로 꼭짓점 순서는
    # (n,1) → (0,1) → (0,0) → (n,0) 입니다. getTracedPerimeter 를 손으로 따라가면
    #   꼭짓점 0: 처음이므로 셉니다 / 1: 들어오는 변이 n(>1) 이라 셉니다
    #   2: 들어오는 변이 1 이고 바로 앞을 셌으므로 건너뜁니다 / 3: 변이 n 이라 셉니다
    # 그래서 모서리는 3개입니다.
    assert close(row["Perim."], 2 * (n + 1) - 3 * CORNER)
    assert close(row["Major"], 2 * n / SQRT_PI, rel=1e-8)
    assert close(row["Minor"], 2 / SQRT_PI, rel=1e-8)
    assert close(row["Angle"], 0.0)
    assert close(row["AR"], n, rel=1e-8)
    assert close(row["Feret"], math.hypot(n, 1))
    assert close(row["MinFeret"], 1.0)
    assert close(row["X"], 2 + n / 2) and close(row["Y"], 1.5)
    assert close(row["Solidity"], 1.0)
    assert close(row["RectL"], n) and close(row["RectW"], 1.0)


@pytest.mark.parametrize("n", [2, 3, 7, 30])
def test_vertical_line_object(n):
    (row,) = measure_objects(rect_mask((n + 4, 6), 3, 2, 1, n))
    assert row["Area"] == float(n)
    # 아래로 곧게 내려가다 처음 꺾이는 곳이 첫 꼭짓점이라 순서는
    # (1,n) → (0,n) → (0,0) → (1,0) 입니다. 손으로 따라가면
    #   꼭짓점 0: 셉니다 / 1: 변이 1 이고 앞을 셌으므로 건너뜁니다
    #   2: 변이 n 이라 셉니다 / 3: 변이 1 이고 앞을 셌으므로 건너뜁니다
    # 그래서 모서리는 2개입니다(가로 줄과 값이 다릅니다. 소스 주석에도 시작점에 따라
    # 길이가 달라질 수 있다고 적혀 있습니다).
    assert close(row["Perim."], 2 * (n + 1) - 2 * CORNER)
    assert close(row["Major"], 2 * n / SQRT_PI, rel=1e-8)
    assert close(row["Minor"], 2 / SQRT_PI, rel=1e-8)
    assert close(row["Angle"], 90.0)
    assert close(row["Feret"], math.hypot(n, 1))
    assert close(row["MinFeret"], 1.0)
    assert close(row["X"], 3.5) and close(row["Y"], 2 + n / 2)
    assert close(row["RectL"], n) and close(row["RectW"], 1.0)


# ---------------------------------------------------------------------------
# 영상 테두리에 닿은 물체
# ---------------------------------------------------------------------------

def test_object_filling_whole_image():
    (row,) = measure_objects(np.ones((6, 9), dtype=bool))
    assert row["Area"] == 54.0
    assert close(row["Perim."], 2 * 15 - 4 * CORNER)
    assert close(row["Feret"], math.hypot(9, 6))
    assert (row["BX"], row["BY"], row["Width"], row["Height"]) == (0, 0, 9, 6)
    assert close(row["X"], 4.5) and close(row["Y"], 3.0)


def test_objects_touching_each_border():
    m = np.zeros((12, 15), dtype=bool)
    m[0:3, 0:4] = True          # 왼쪽 위 귀퉁이
    m[0:2, 11:15] = True        # 오른쪽 위 귀퉁이
    m[9:12, 0:2] = True         # 왼쪽 아래 귀퉁이
    m[8:12, 12:15] = True       # 오른쪽 아래 귀퉁이
    rows = measure_objects(m)
    assert [r["Area"] for r in rows] == [12.0, 8.0, 12.0, 6.0]
    expected = [(0, 0, 4, 3), (11, 0, 4, 2), (12, 8, 3, 4), (0, 9, 2, 3)]
    # 순서: 맨 윗줄이 같은 둘은 왼쪽부터, 그다음은 윗줄이 8 인 오른쪽 아래, 마지막이 왼쪽 아래
    assert [(r["BX"], r["BY"], r["Width"], r["Height"]) for r in rows] == expected
    for r, (bx, by, w, h) in zip(rows, expected):
        assert close(r["Perim."], 2 * (w + h) - 4 * CORNER)
        assert close(r["Feret"], math.hypot(w, h))
        assert close(r["X"], bx + w / 2) and close(r["Y"], by + h / 2)


# ---------------------------------------------------------------------------
# 구멍, 구멍 안의 물체
# ---------------------------------------------------------------------------

def test_object_with_hole():
    # 30 x 20 직사각형 가운데에 10 x 4 구멍
    m = rect_mask((30, 40), 5, 5, 30, 20)
    m[13:17, 15:25] = False
    rows = measure_objects(m)
    assert len(rows) == 1
    row = rows[0]
    n = 30 * 20 - 10 * 4
    assert row["Area"] == float(n)                       # 면적은 구멍을 뺍니다
    assert close(row["Perim."], 2 * 50 - 4 * CORNER)      # 둘레는 바깥 윤곽만
    assert close(row["Feret"], math.hypot(30, 20))
    assert close(row["MinFeret"], 20.0)
    assert close(row["Solidity"], n / 600.0)              # 볼록껍질 넓이 = 30*20
    assert close(row["X"], 20.0) and close(row["Y"], 15.0)
    assert close(row["RectL"], 30.0) and close(row["RectW"], 20.0)
    # 타원은 물체 픽셀(구멍 제외)의 모멘트로 구합니다. 가운데가 같은 직사각형 둘의 차이이므로
    #   u20 = (600*30²/12 - 40*10²/12)/560,  u02 = (600*20²/12 - 40*4²/12)/560,  u11 = 0
    # 넓이 맞춤: Major*Minor = 4n/pi, Major/Minor = sqrt(u20/u02)
    u20 = (600 * 30 ** 2 / 12 - 40 * 10 ** 2 / 12) / n
    u02 = (600 * 20 ** 2 / 12 - 40 * 4 ** 2 / 12) / n
    major = 2 * math.sqrt(n / math.pi) * (u20 / u02) ** 0.25
    minor = 2 * math.sqrt(n / math.pi) * (u02 / u20) ** 0.25
    assert close(row["Major"], major, rel=1e-7)
    assert close(row["Minor"], minor, rel=1e-7)
    assert close(row["Circ."], 4 * math.pi * n / (100 - 4 * CORNER) ** 2)


def test_object_inside_hole_is_separate():
    m = rect_mask((30, 30), 4, 4, 20, 20)       # 바깥 20 x 20
    m[9:19, 9:19] = False                        # 10 x 10 구멍
    m[12:16, 12:16] = True                       # 구멍 안의 4 x 4 물체(바깥 물체와 닿지 않음)
    rows = measure_objects(m)
    assert len(rows) == 2
    outer, inner = rows                          # 바깥 물체의 윗줄이 더 위라서 먼저입니다
    assert outer["Area"] == 400.0 - 100.0        # 안쪽 물체는 바깥 물체 면적에 들어가지 않습니다
    assert close(outer["Perim."], 80 - 4 * CORNER)
    assert close(outer["Solidity"], 300 / 400)
    assert close(outer["X"], 14.0) and close(outer["Y"], 14.0)
    assert inner["Area"] == 16.0
    assert close(inner["Perim."], 16 - 4 * CORNER)
    assert close(inner["X"], 14.0) and close(inner["Y"], 14.0)
    assert (inner["BX"], inner["BY"], inner["Width"], inner["Height"]) == (12, 12, 4, 4)
    labels = label_objects(m)
    assert labels[4, 4] == 1 and labels[13, 13] == 2 and labels[10, 10] == 0


# ---------------------------------------------------------------------------
# 대각선으로만 이어진 픽셀 (8-연결)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("flip", [False, True])
def test_diagonal_pixels_are_one_object(flip):
    m = np.zeros((7, 7), dtype=bool)
    for k in range(3):
        m[2 + k, 2 + k] = True
    if flip:
        m = m[:, ::-1].copy()
    rows = measure_objects(m)
    assert len(rows) == 1
    row = rows[0]
    assert row["Area"] == 3.0
    # 윤곽은 길이 1 인 변 12개입니다. 변이 모두 1 이면 모서리를 하나 걸러 세므로 6개.
    assert close(row["Perim."], 12 - 6 * CORNER)
    # 볼록껍질은 육각형: 3 x 3 정사각형에서 직각변 2 인 삼각형 둘을 뺀 것 → 넓이 9 - 4 = 5
    assert close(row["Solidity"], 3 / 5)
    assert close(row["Feret"], 3 * math.sqrt(2.0))
    assert close(row["MinFeret"], math.sqrt(2.0))
    assert close(row["RectL"], 3 * math.sqrt(2.0)) and close(row["RectW"], math.sqrt(2.0))
    assert close(row["X"], 3.5) and close(row["Y"], 3.5)
    assert close(row["FeretAngle"], 45.0 if flip else 135.0)


def test_four_connected_neighbours_only_would_split_but_eight_joins():
    m = np.zeros((6, 6), dtype=bool)
    m[1:3, 1:3] = True
    m[3:5, 3:5] = True          # 귀퉁이 한 점에서만 만나는 2 x 2 둘
    rows = measure_objects(m)
    assert len(rows) == 1
    assert rows[0]["Area"] == 8.0
    # 윤곽이 가운데 꼭짓점 (3,3) 을 두 번 지납니다. 변 8개가 모두 길이 2 → 모서리 8개.
    assert close(rows[0]["Perim."], 16 - 8 * CORNER)
    assert close(rows[0]["Solidity"], 8 / 12)    # 껍질: 4 x 4 에서 직각변 2 삼각형 둘을 뺌


# ---------------------------------------------------------------------------
# 물체 순서와 라벨 영상
# ---------------------------------------------------------------------------

def test_object_order_follows_raster_scan_of_first_pixel():
    m = np.zeros((14, 30), dtype=bool)
    m[2:5, 10:13] = True        # A: 윗줄 y=2, 첫 픽셀 x=10
    m[1:3, 20:23] = True        # B: 윗줄 y=1
    m[2:4, 3:5] = True          # C: 윗줄 y=2, 첫 픽셀 x=3
    # D: 윗줄(y=7)에서는 x=10 에만 있고, 아래로 내려간 뒤 왼쪽 x=1 까지 뻗습니다
    m[7:10, 10] = True
    m[10, 1:11] = True
    # E: 윗줄 y=7, 첫 픽셀 x=4. 경계 상자 왼쪽은 D 가 더 왼쪽이지만 첫 픽셀은 E 가 먼저입니다.
    #    (E 는 y=7 한 줄뿐이고 D 의 가로 줄은 y=10 이라 서로 닿지 않습니다)
    m[7, 4:6] = True
    m[6, 28] = True             # F: 윗줄 y=6
    rows = measure_objects(m)
    assert [r["Label"] for r in rows] == [1, 2, 3, 4, 5, 6]
    # 기대 순서: B(y=1), C(y=2,x=3), A(y=2,x=10), F(y=6), E(y=7,x=4), D(y=7,x=10)
    assert [r["Area"] for r in rows] == [6.0, 4.0, 9.0, 1.0, 2.0, 13.0]
    labels = label_objects(m)
    assert labels.dtype == np.int32
    assert labels.shape == m.shape
    assert labels[1, 20] == 1 and labels[2, 3] == 2 and labels[2, 10] == 3
    assert labels[6, 28] == 4 and labels[7, 4] == 5 and labels[7, 10] == 6 and labels[10, 1] == 6
    assert np.array_equal(labels > 0, m)


def test_measure_objects_equals_label_then_measure():
    rng = np.random.default_rng(3)
    m = rng.random((40, 50)) < 0.35
    assert measure_objects(m) == measure_labels(label_objects(m))
    assert measure_objects(m, 0.2) == measure_labels(label_objects(m), 0.2)


# ---------------------------------------------------------------------------
# measure_labels
# ---------------------------------------------------------------------------

def test_measure_labels_touching_labels_measured_separately():
    lab = np.zeros((8, 12), dtype=np.int32)
    lab[2:6, 1:5] = 5           # 4 x 4
    lab[2:6, 5:11] = 2          # 바로 옆에 붙은 6 x 4
    rows = measure_labels(lab)
    assert [r["Label"] for r in rows] == [2, 5]      # 번호가 작은 것부터
    assert rows[0]["Area"] == 24.0 and rows[1]["Area"] == 16.0
    assert close(rows[0]["Perim."], 20 - 4 * CORNER)
    assert close(rows[1]["Perim."], 16 - 4 * CORNER)
    assert close(rows[1]["X"], 3.0) and close(rows[0]["X"], 8.0)


def test_measure_labels_rejects_split_label():
    lab = np.zeros((8, 12), dtype=np.int32)
    lab[1:3, 1:3] = 1
    lab[5:7, 8:10] = 1          # 같은 번호가 떨어진 두 덩어리
    with pytest.raises(ValueError, match="덩어리"):
        measure_labels(lab)


def test_measure_labels_accepts_diagonally_connected_label():
    lab = np.zeros((6, 6), dtype=np.uint8)
    lab[1, 1] = lab[2, 2] = 3
    (row,) = measure_labels(lab)
    assert row["Label"] == 3 and row["Area"] == 2.0


def test_measure_labels_keeps_original_numbers_even_when_huge():
    lab = np.zeros((8, 12), dtype=np.int64)
    lab[1:3, 1:4] = 5_000_000
    lab[5:7, 6:10] = 7
    rows = measure_labels(lab)
    assert [r["Label"] for r in rows] == [7, 5_000_000]
    assert [r["Area"] for r in rows] == [8.0, 6.0]
    full = np.full((3, 4), 2_000_000, dtype=np.int32)      # 배경이 없는 영상
    (row,) = measure_labels(full)
    assert row["Label"] == 2_000_000 and row["Area"] == 12.0
    split = np.zeros((6, 6), dtype=np.int64)
    split[0, 0] = split[5, 5] = 3_000_000
    with pytest.raises(ValueError, match="3000000"):
        measure_labels(split)


def test_measure_labels_input_checks():
    with pytest.raises(ValueError):
        measure_labels(np.zeros((4, 4), dtype=np.float32))
    with pytest.raises(ValueError):
        measure_labels(np.zeros((2, 4, 4), dtype=np.int32))
    neg = np.zeros((4, 4), dtype=np.int32)
    neg[1, 1] = -1
    with pytest.raises(ValueError, match="음수"):
        measure_labels(neg)
    assert measure_labels(np.zeros((4, 4), dtype=np.int32)) == []


# ---------------------------------------------------------------------------
# 단위 환산
# ---------------------------------------------------------------------------

def test_mm_conversion():
    m = np.zeros((40, 60), dtype=bool)
    m[5:25, 8:40] = True
    m[5:9, 8:20] = False        # 비대칭이 되도록 한쪽을 파냄
    m[30:34, 45:55] = True
    px = measure_objects(m)
    s = 0.0423
    mm = measure_objects(m, mm_per_px=s)
    assert len(px) == len(mm) == 2
    for p, q in zip(px, mm):
        assert q["Label"] == p["Label"]
        assert close(q["Area"], p["Area"] * s * s, rel=1e-12)
        for key in ["Perim.", "Major", "Minor", "Feret", "MinFeret", "RectL", "RectW",
                    "X", "Y", "BX", "BY", "Width", "Height"]:
            assert close(q[key], p[key] * s, rel=1e-12), key
        for key in ["Circ.", "AR", "Round", "Solidity", "Angle", "FeretAngle"]:
            assert q[key] == p[key], key
        # FeretX, FeretY 는 ImageJ 처럼 픽셀 좌표 그대로입니다
        assert q["FeretX"] == p["FeretX"] and q["FeretY"] == p["FeretY"]


def test_mm_per_px_accepts_numpy_numbers_and_ints():
    m = rect_mask((8, 8), 1, 1, 4, 3)
    assert measure_objects(m, mm_per_px=np.float32(0.5))[0]["Area"] == pytest.approx(3.0)
    assert measure_objects(m, mm_per_px=2)[0]["Area"] == pytest.approx(48.0)
    assert measure_objects(m, mm_per_px=1.0) == measure_objects(m)


@pytest.mark.parametrize("bad", [0, 0.0, -0.1, float("nan"), float("inf"), "0.1", True])
def test_bad_mm_per_px_raises(bad):
    m = rect_mask((8, 8), 1, 1, 4, 3)
    with pytest.raises(ValueError):
        measure_objects(m, mm_per_px=bad)
    with pytest.raises(ValueError):
        measure_labels(m.astype(np.int32), mm_per_px=bad)
    with pytest.raises(ValueError):
        measure_objects(np.zeros((8, 8), dtype=bool), mm_per_px=bad)   # 물체가 없어도 알립니다
