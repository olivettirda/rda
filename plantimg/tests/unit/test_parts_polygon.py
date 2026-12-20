"""Phase 6 완료 기준(설계 7.1): 넓이를 아는 다각형으로 채우기와 면적비를 확인합니다.

- 채우기 규칙은 '픽셀 중심이 다각형 안(짝홀, 경계 반열림)' 입니다(plantimg.parts.rasterize_polygon).
- 정수 꼭짓점의 직교 다각형은 픽셀 수가 신발끈 넓이와 정확히 같아야 합니다.
- 일반 다각형은 픽셀마다 중심점을 따로 판정하는 무차별 대조 함수(_brute)와 픽셀 단위로 같아야 합니다.
- 면적비는 넓이를 아는 낟알·영역에서 식 그대로(100 × e / n 등) 정확히 같아야 합니다.
"""

import math
import os
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from plantimg import parts  # noqa: E402
from plantimg.measure import measure_labels  # noqa: E402


def _brute(points, shape):
    """픽셀마다 중심 (c + 0.5, r + 0.5) 이 다각형 안인지 따로 판정합니다(시험 대조용, 짝홀·반열림)."""
    h, w = shape
    out = np.zeros(shape, dtype=bool)
    n = len(points)
    for r in range(h):
        py = r + 0.5
        for c in range(w):
            px = c + 0.5
            inside = False
            for i in range(n):
                xa, ya = points[i]
                xb, yb = points[(i + 1) % n]
                if ya > yb:                     # 아래 끝에서 셉니다(엔진과 같은 교차 x)
                    xa, ya, xb, yb = xb, yb, xa, ya
                if ya <= py < yb:
                    xi = xa + (py - ya) * ((xb - xa) / (yb - ya))
                    if px < xi:
                        inside = not inside
            out[r, c] = inside
    return out


def _full(points, shape):
    r0, c0, m = parts.rasterize_polygon(points, shape)
    out = np.zeros(shape, dtype=bool)
    out[r0:r0 + m.shape[0], c0:c0 + m.shape[1]] = m
    return out


def _shoelace(points):
    p = np.asarray(points, dtype=float)
    q = np.roll(p, -1, axis=0)
    return 0.5 * abs(float(np.sum(p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0])))


def _rect(x, y, w, h):
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


# ---------------------------------------------------------------------------
# 1. 채우기
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("x,y,w,h", [(3, 4, 10, 7), (0, 0, 40, 30), (12, 2, 1, 1), (39, 29, 1, 1), (0, 10, 5, 20)])
def test_rectangle_pixels_equal_area_and_place(x, y, w, h):
    m = _full(_rect(x, y, w, h), (30, 40))
    assert int(m.sum()) == w * h
    assert m[y:y + h, x:x + w].all()


@pytest.mark.parametrize("poly", [
    [[2, 2], [12, 2], [12, 5], [6, 5], [6, 14], [2, 14]],                        # ㄱ자
    [[1, 1], [15, 1], [15, 4], [5, 4], [5, 9], [15, 9], [15, 12], [1, 12]],       # ㄷ자
    [[0, 0], [20, 0], [20, 20], [0, 20], [0, 15], [10, 15], [10, 5], [0, 5]],     # 홈이 테두리에 닿음
])
def test_orthogonal_polygon_pixels_equal_shoelace(poly):
    m = _full(poly, (25, 25))
    assert int(m.sum()) == int(_shoelace(poly))
    assert np.array_equal(m, _full(poly[::-1], (25, 25)))           # 방향을 뒤집어도 같음
    assert np.array_equal(m, _brute(poly, (25, 25)))


def test_random_polygons_match_brute_force():
    rng = np.random.default_rng(1)
    bad = 0
    for _ in range(60):
        k = int(rng.integers(3, 9))
        pts = np.c_[rng.uniform(-3, 33, k), rng.uniform(-3, 23, k)].round(2).tolist()
        bad += int((_full(pts, (20, 30)) != _brute(pts, (20, 30))).sum())
    assert bad == 0


def test_circle_64_close_to_shoelace():
    th = np.linspace(0, 2 * np.pi, 64, endpoint=False)
    pts = np.c_[300 + 200 * np.cos(th), 300 + 200 * np.sin(th)]
    px = int(_full(pts, (600, 600)).sum())
    diff = 100.0 * (px - _shoelace(pts)) / _shoelace(pts)
    assert abs(diff) < 0.05


def test_triangle_on_pixel_centres():
    # 빗변이 픽셀 중심을 지나는 다각형은 넓이(50)와 픽셀 수(45)가 다릅니다(설계 2.1). 무차별 대조와는 같습니다.
    pts = [[0, 0], [10, 0], [0, 10]]
    assert int(_full(pts, (12, 12)).sum()) == 45
    assert np.array_equal(_full(pts, (12, 12)), _brute(pts, (12, 12)))


def test_neighbour_polygons_do_not_share_pixels():
    a = _full(_rect(2, 2, 5, 5), (12, 12))
    b = _full(_rect(7, 2, 3, 5), (12, 12))
    assert not (a & b).any()
    assert int((a | b).sum()) == 25 + 15


def test_box_mask_is_not_full_size():
    r0, c0, m = parts.rasterize_polygon(_rect(5000, 7000, 10, 12), (14000, 9900))
    assert (r0, c0, m.shape) == (7000, 5000, (12, 10))


# ---------------------------------------------------------------------------
# 2. 면적비(완료 기준)
# ---------------------------------------------------------------------------

def _scene(shape=(60, 80)):
    labels = np.zeros(shape, dtype=np.int32)
    labels[10:40, 20:60] = 1                           # 낟알 40×30 = 1200 px
    return labels


def _rows_fn(labels):
    return lambda a, b: labels[a:b]


def _drawn(labels, regions, mm=None, wanted=None):
    owned = {}
    for pts in regions:
        owner, _, _, _ = parts.assign_owner(pts, labels.shape, _rows_fn(labels))
        if owner is not None:
            owned.setdefault(owner, []).append(pts)
    px = {int(k): int((labels == k).sum()) for k in np.unique(labels) if k}
    return parts.measure_embryo_regions(owned, labels.shape, _rows_fn(labels), mm_per_px=mm,
                                        labels_wanted=wanted, object_px=px)


def test_area_ratio_known_rectangle():
    labels = _scene()
    rows = _drawn(labels, [_rect(24, 14, 10, 12)])            # 120 px 영역, 낟알 안
    r = rows[1]
    assert r["part_px"] == 120 and r["object_px"] == 1200
    assert r["area"] == 120.0
    assert r["pct"] == 100 * 120 / 1200 == 10.0
    assert r["rest_pct"] == 100 * 120 / 1080
    assert r["feret"] == pytest.approx(math.hypot(10, 12), abs=1e-9)
    assert r["minferet"] == pytest.approx(10.0, abs=1e-9)
    assert r["pieces"] == 1 and r["outside_pct"] == 0.0


def test_area_ratio_with_scale_uses_measure_formula():
    labels = _scene()
    s = 0.05
    r = _drawn(labels, [_rect(24, 14, 10, 12)], mm=s)[1]
    assert r["area"] == float(120) * s * s
    assert r["pct"] == 10.0
    px = _drawn(labels, [_rect(24, 14, 10, 12)])[1]
    assert r["feret"] == pytest.approx(px["feret"] * s, rel=1e-12)
    assert r["minferet"] == pytest.approx(px["minferet"] * s, rel=1e-12)


def test_region_half_outside_is_clipped():
    labels = _scene()
    r = _drawn(labels, [_rect(50, 30, 20, 20)])[1]           # 낟알과 겹친 곳은 [50,60)×[30,40) = 100 px
    assert r["part_px"] == 100
    assert r["pct"] == 100 * 100 / 1200


def test_overlapping_regions_counted_once():
    labels = _scene()
    r = _drawn(labels, [_rect(24, 14, 10, 10), _rect(29, 19, 10, 10)])[1]
    assert r["part_px"] == 100 + 100 - 25


def test_two_pieces_length_from_bigger_piece():
    labels = _scene()
    r = _drawn(labels, [_rect(22, 12, 6, 6), _rect(40, 20, 10, 12)])[1]
    assert r["pieces"] == 2
    assert r["part_px"] == 36 + 120
    assert r["largest_px"] == 120
    assert r["feret"] == pytest.approx(math.hypot(10, 12), abs=1e-9)
    assert r["outside_pct"] == 100 * 36 / 156


def test_owner_is_most_overlap_then_smaller_label():
    labels = np.zeros((40, 60), dtype=np.int32)
    labels[5:30, 5:25] = 1
    labels[5:30, 30:55] = 2
    # 낟알 1 과 6 열, 낟알 2 와 4 열 겹침 → 1
    owner, overlap, others, _ = parts.assign_owner(_rect(19, 10, 15, 5), labels.shape, _rows_fn(labels))
    assert (owner, overlap, others) == (1, 30, {2: 20})
    # 같은 수(5 열씩) → 번호가 작은 1
    owner, overlap, others, _ = parts.assign_owner(_rect(20, 10, 15, 5), labels.shape, _rows_fn(labels))
    assert (owner, overlap, others) == (1, 25, {2: 25})
    # 어느 물체와도 겹치지 않음
    owner, overlap, others, on_ex = parts.assign_owner(_rect(26, 32, 3, 3), labels.shape, _rows_fn(labels),
                                                       excluded_bboxes=[[24, 31, 10, 9]])
    assert owner is None and overlap == 0 and on_ex is True


def test_shared_region_counts_only_owner_pixels():
    labels = np.zeros((40, 60), dtype=np.int32)
    labels[5:30, 5:25] = 1
    labels[5:30, 30:55] = 2
    rows = _drawn(labels, [_rect(19, 10, 15, 5)], wanted=[1, 2])
    assert rows[1]["part_px"] == 30
    assert rows[2]["part_px"] is None and rows[2]["area"] is None     # 영역 없는 낟알은 빈칸


def test_clip_counts():
    labels = _scene()
    assert parts.clip_counts(_rect(50, 30, 20, 20), labels.shape, _rows_fn(labels), 1) == (400, 100)


def test_area_bit_equal_to_measure_labels():
    rng = np.random.default_rng(7)
    labels = _scene((80, 100))
    labels[10:70, 10:90] = 1
    for s in (None, 0.05, 25.4 / 600, 0.123456789):
        for _ in range(5):
            x, y = int(rng.integers(10, 60)), int(rng.integers(10, 40))
            pts = _rect(x, y, int(rng.integers(3, 25)), int(rng.integers(3, 25)))
            r = _drawn(labels, [pts], mm=s)[1]
            m = _full(pts, labels.shape) & (labels == 1)
            ref = measure_labels(m.astype(np.uint8), mm_per_px=s)[0]
            assert r["area"] == ref["Area"]                       # 근사 비교가 아님(C-19)
            assert r["feret"] == ref["Feret"] and r["minferet"] == ref["MinFeret"]


def test_bbox_overlapping_grains_use_own_pixels():
    # ㄱ자 낟알 둘이 서로의 경계 상자 안으로 파고듭니다(C-19). 둘은 8-연결로 닿지 않습니다.
    labels = np.zeros((60, 60), dtype=np.int32)
    labels[5:15, 5:45] = 1
    labels[5:45, 5:15] = 1          # 1: ┌자, 경계 상자 행 5~44·열 5~44
    labels[20:55, 30:40] = 2
    labels[48:55, 10:40] = 2        # 2: ┘자, 경계 상자 행 20~54·열 10~39
    region1 = _rect(6, 30, 8, 10)    # 낟알 1 의 왼쪽 막대(낟알 2 의 상자 안)
    region2 = _rect(31, 25, 8, 10)   # 낟알 2 의 세로 막대(낟알 1 의 상자 안)
    rows = _drawn(labels, [region1, region2])
    assert rows[1]["part_px"] == 80
    assert rows[2]["part_px"] == 80
    # 색으로: '배' 픽셀이 서로의 상자 안에 있는 범주 지도
    cat = np.zeros_like(labels)
    cat[labels > 0] = 1
    cat[_full(region1, labels.shape)] = 2
    cat[_full(region2, labels.shape)] = 2
    crow, _ = parts.measure_embryo_color(labels, cat, ["배경", "배유", "배"])
    sy, sx = slice(5, 45), slice(5, 45)
    assert int((cat[sy, sx] == 2).sum()) == 160          # 상자 안 '배' 픽셀로만 세면 160(틀림)
    assert crow[1]["part_px"] == int(((labels == 1) & (cat == 2)).sum()) == 80
    assert crow[2]["part_px"] == int(((labels == 2) & (cat == 2)).sum()) == 80


# ---------------------------------------------------------------------------
# 3. 다각형 검사
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("points,code", [
    ("abc", "bad_points"),
    ([[1, 2], [3]], "bad_points"),
    ([[1, 2], [True, 3], [4, 5]], "bad_points"),
    ([[1, 2], [float("nan"), 3], [4, 5]], "bad_points"),
    ([[1, 1], [5, 1], [5, 1], [1, 1]], "too_few_points"),
    ([[float(i % 50), float(i // 50)] for i in range(1001)], "too_many_points"),
    ([[1, 1], [50, 1], [1, 5]], "point_outside"),
    ([[1, 1], [10, 1], [-0.5, 5]], "point_outside"),
    ([[0, 0], [10, 10], [10, 0], [0, 10]], "self_cross"),            # 나비꼴
    ([[0, 0], [5, 0], [10, 0]], "flat"),                             # 넓이 0(한 직선 위, 검증 F4)
    ([[15, 3], [16, 4], [17, 5]], "flat"),                           # 검증 F4 재현과 같은 꼴(비스듬한 직선)
    ([[0, 0], [10, 10], [0, 10], [10, 0]], "self_cross"),            # 나비꼴(넓이 합 0 이지만 직선이 아님)
    ([[0, 0], [10, 0], [10, 10], [5, 0], [0, 10]], "self_cross"),    # 꼭짓점이 다른 변 위
    ([[1.1, 1.1], [1.4, 1.1], [1.4, 1.4]], "empty"),
])
def test_polygon_problem_codes(points, code):
    assert parts.polygon_problem(points, (20, 40)) == code


def test_polygon_problem_ok_and_cleaning():
    assert parts.polygon_problem(_rect(0, 0, 40, 20), (20, 40)) is None             # 테두리에 닿아도 됨
    assert parts.clean_points([[1.004, 2], [1.0, 2.0], [5.126, 2], [5, 7], [1, 2]]) == [[1.0, 2.0], [5.13, 2.0],
                                                                                       [5.0, 7.0]]
    big = np.c_[200 + 150 * np.cos(np.linspace(0, 2 * np.pi, 1000, endpoint=False)),
                200 + 150 * np.sin(np.linspace(0, 2 * np.pi, 1000, endpoint=False))]
    assert parts.polygon_problem(big.tolist(), (400, 400)) is None


def test_flat_decimal_points_are_flat_not_self_cross():
    """재확인 N1: 화면은 꼭짓점을 소수 둘째 자리로 보냅니다. 십진으로 정확히 한 직선 위인 점은
    실수 외적이 0 이 아니어도 'flat'(넓이 없음)으로 판정해야 합니다(엇갈림 안내가 아님)."""
    from fractions import Fraction
    assert parts.polygon_problem([[200.7, 182.55], [201.61, 184.28], [202.52, 186.01]], (400, 400)) == "flat"
    rng = np.random.default_rng(1)
    seen = 0
    for _ in range(400):
        x0, y0 = (int(v) for v in rng.integers(30000, 70000, 2))     # 사진 (1000, 1000) 안쪽에서 시작
        dx, dy = (int(v) for v in rng.integers(-300, 300, 2))
        if dx == 0 and dy == 0:
            continue
        ks = sorted({int(k) for k in rng.integers(1, 40, 3)})
        if len(ks) < 2:
            continue
        pts100 = [(x0, y0)] + [(x0 + k * dx, y0 + k * dy) for k in ks]
        pts = [[round(x / 100, 2), round(y / 100, 2)] for x, y in pts100]
        fr = [(Fraction(str(x)), Fraction(str(y))) for x, y in pts]
        ax, ay = fr[0]
        assert all((bx - ax) * (fr[-1][1] - ay) == (by - ay) * (fr[-1][0] - ax) for bx, by in fr)
        assert parts.polygon_problem(pts, (1000, 1000)) == "flat", pts
        seen += 1
    assert seen > 300


def test_add_polygon_matches_full():
    """검증 F5: 다각형을 하나씩 더한 값(embryo_add_polygon)이 처음부터 잰 값(measure_embryo_regions)과 같습니다."""
    rng = np.random.default_rng(6)
    labels = np.zeros((90, 120), np.int32)
    yy, xx = np.mgrid[:90, :120]
    labels[((xx - 40) / 30.0) ** 2 + ((yy - 45) / 18.0) ** 2 <= 1] = 1
    labels[((xx - 95) / 20.0) ** 2 + ((yy - 40) / 30.0) ** 2 <= 1] = 2
    object_px = {k: int((labels == k).sum()) for k in (1, 2)}
    rows_fn = lambda r0, r1: labels[r0:r1]          # noqa: E731
    polys = []
    for _ in range(25):
        cx, cy = rng.uniform(15, 105), rng.uniform(10, 80)
        rx, ry = rng.uniform(2, 9, 2)
        polys.append([[round(cx - rx, 2), round(cy - ry, 2)], [round(cx + rx, 2), round(cy - ry * 0.3, 2)],
                      [round(cx + rx * 0.4, 2), round(cy + ry, 2)]])
    for k in (1, 2):
        mask = None
        mine = []
        for pts in polys:
            row, mask = parts.embryo_add_polygon(k, mask, pts, labels.shape, rows_fn, object_px[k], 0.05)
            mine.append(pts)
            masks = {}
            full = parts.measure_embryo_regions({k: mine}, labels.shape, rows_fn, 0.05, labels_wanted=[k],
                                                object_px=object_px, masks=masks)[k]
            assert row == full
            if mask is None:
                assert k not in masks
            else:
                assert mask[:2] == masks[k][:2] and np.array_equal(mask[2], masks[k][2])
