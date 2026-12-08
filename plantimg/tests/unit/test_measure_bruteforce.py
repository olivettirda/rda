"""무작위 모양 200개에서 계측값을 '무식한 방법'과 비교합니다.

무식한 방법이란 물체 픽셀의 모든 모서리 점을 모아 정의대로 직접 계산하는 것입니다.
- Feret       : 모서리 점 모든 쌍의 거리 중 최댓값
- 볼록껍질 넓이 : scipy.spatial.ConvexHull(Qhull) 의 넓이
- MinFeret    : 껍질 꼭짓점 모든 쌍이 정하는 방향마다 모든 모서리 점을 사영해 잰 폭의 최솟값
- RectL, RectW: 같은 방향마다 만든 외접 사각형 중 넓이가 가장 작은 것
- 윤곽        : 구멍을 메운 물체의 넓이·경계 변 수와 추적한 다각형을 비교
- 타원        : 공분산 행렬의 고유값으로 구한 장축·단축(ImageJ 소스와 다른 길)
구현(plantimg/_measure_imagej.py)과 계산 경로가 겹치지 않게 했습니다.
"""

import math

import numpy as np
import pytest
from scipy import ndimage
from scipy.spatial import ConvexHull
from scipy.spatial.distance import pdist

from plantimg import _measure_imagej as ij
from plantimg.measure import label_objects, measure_objects

N_SHAPES = 200
EIGHT = np.ones((3, 3), dtype=bool)


# ---------------------------------------------------------------------------
# 무작위 모양 만들기
# ---------------------------------------------------------------------------

def _largest_component(mask):
    lab, n = ndimage.label(mask, structure=EIGHT)
    if n == 0:
        return None
    sizes = np.bincount(lab.ravel())[1:]
    return lab == (1 + int(np.argmax(sizes)))


def _random_shape(rng, index):
    """8-연결 한 덩어리만 든 bool 영상을 만듭니다. 세 가지 종류를 돌아가며 씁니다."""
    while True:
        h = int(rng.integers(8, 40))
        w = int(rng.integers(8, 40))
        kind = index % 3
        if kind == 0:       # 매끈한 덩어리(오목부·구멍이 생길 수 있음)
            field = ndimage.gaussian_filter(rng.standard_normal((h, w)), sigma=rng.uniform(1.5, 4))
            mask = field > np.quantile(field, rng.uniform(0.45, 0.75))
        elif kind == 1:     # 성긴 무작위 픽셀(대각선 연결과 구멍이 많음)
            mask = rng.random((h, w)) < rng.uniform(0.45, 0.65)
        else:               # 기울어진 타원(낟알 모양)
            yy, xx = np.mgrid[0:h, 0:w]
            a = rng.uniform(3, 0.5 * max(h, w))
            b = rng.uniform(1.5, a)
            t = rng.uniform(0, math.pi)
            dx = xx + 0.5 - w / 2 - rng.uniform(-1, 1)
            dy = yy + 0.5 - h / 2 - rng.uniform(-1, 1)
            u = dx * math.cos(t) + dy * math.sin(t)
            v = -dx * math.sin(t) + dy * math.cos(t)
            mask = (u / a) ** 2 + (v / b) ** 2 <= 1
        comp = _largest_component(mask)
        if comp is None or comp.sum() < 3:
            continue
        # 영상 테두리에 닿는 경우와 안 닿는 경우를 섞습니다.
        if index % 2 == 0:
            pad = int(rng.integers(1, 4))
            comp = np.pad(comp, pad)
        return comp


@pytest.fixture(scope="module")
def shapes():
    rng = np.random.default_rng(20240611)
    return [_random_shape(rng, i) for i in range(N_SHAPES)]


@pytest.fixture(scope="module")
def measured(shapes):
    out = []
    for mask in shapes:
        rows = measure_objects(mask)
        assert len(rows) == 1
        out.append(rows[0])
    return out


# ---------------------------------------------------------------------------
# 무식한 방법
# ---------------------------------------------------------------------------

def _corner_points(mask):
    ys, xs = np.nonzero(mask)
    pts = np.concatenate([
        np.stack([xs, ys], axis=1),
        np.stack([xs + 1, ys], axis=1),
        np.stack([xs, ys + 1], axis=1),
        np.stack([xs + 1, ys + 1], axis=1),
    ])
    return np.unique(pts, axis=0).astype(np.float64)


def _extent(points, ux, uy):
    p = points[:, 0] * ux + points[:, 1] * uy
    return float(p.max() - p.min())


def _brute_calipers(points):
    """(최소 폭, 최소 넓이 사각형의 긴 변, 짧은 변)을 껍질 꼭짓점 모든 쌍의 방향에서 구합니다."""
    verts = points[ConvexHull(points).vertices]
    best_width = math.inf
    rects = []
    for i in range(len(verts)):
        for j in range(i + 1, len(verts)):
            dx, dy = verts[j] - verts[i]
            length = math.hypot(dx, dy)
            ux, uy = dx / length, dy / length
            along = _extent(points, ux, uy)
            across = _extent(points, -uy, ux)
            best_width = min(best_width, across)
            rects.append((along * across, max(along, across), min(along, across)))
    min_area = min(r[0] for r in rects)
    tied = [r for r in rects if r[0] <= min_area * (1 + 1e-9)]
    long_side, short_side = max((r[1], r[2]) for r in tied)
    return best_width, long_side, short_side, min_area


# ---------------------------------------------------------------------------
# 시험
# ---------------------------------------------------------------------------

def test_shapes_are_varied(shapes):
    """시험 모양에 구멍 있는 것, 테두리에 닿는 것, 대각선 연결이 고루 들어 있는지 확인합니다."""
    with_hole = sum(bool((ndimage.binary_fill_holes(m) & ~m).any()) for m in shapes)
    touching = sum(bool(m[0].any() or m[-1].any() or m[:, 0].any() or m[:, -1].any()) for m in shapes)
    diagonal_only = sum(ndimage.label(m)[1] > 1 for m in shapes)     # 4-연결로는 여러 덩어리
    assert len(shapes) == N_SHAPES
    assert with_hole >= 30 and touching >= 30 and diagonal_only >= 30


def test_area_and_centroid(shapes, measured):
    for mask, row in zip(shapes, measured):
        ys, xs = np.nonzero(mask)
        assert row["Area"] == float(len(xs))
        assert row["X"] == pytest.approx(xs.mean() + 0.5, rel=1e-12)
        assert row["Y"] == pytest.approx(ys.mean() + 0.5, rel=1e-12)
        assert row["BX"] == xs.min() and row["BY"] == ys.min()
        assert row["Width"] == xs.max() - xs.min() + 1
        assert row["Height"] == ys.max() - ys.min() + 1


def test_feret_is_largest_corner_distance(shapes, measured):
    for mask, row in zip(shapes, measured):
        pts = _corner_points(mask)
        assert row["Feret"] == pytest.approx(float(pdist(pts).max()), rel=1e-12)


def test_solidity_uses_convex_hull_of_corner_points(shapes, measured):
    for mask, row in zip(shapes, measured):
        hull_area = ConvexHull(_corner_points(mask)).volume      # 2차원에서는 volume 이 넓이입니다
        assert row["Solidity"] == pytest.approx(mask.sum() / hull_area, rel=1e-9)
        assert 0 < row["Solidity"] <= 1 + 1e-12


def test_min_feret_and_min_area_rect(shapes, measured):
    for mask, row in zip(shapes, measured):
        pts = _corner_points(mask)
        width, long_side, short_side, min_area = _brute_calipers(pts)
        assert row["MinFeret"] == pytest.approx(width, rel=1e-9)
        assert row["RectL"] * row["RectW"] == pytest.approx(min_area, rel=1e-9)
        assert row["RectL"] == pytest.approx(long_side, rel=1e-7)
        assert row["RectW"] == pytest.approx(short_side, rel=1e-7)
        assert row["RectL"] >= row["RectW"]
        assert row["MinFeret"] <= row["RectW"] * (1 + 1e-12)
        assert row["RectL"] <= row["Feret"] * (1 + 1e-12)


def test_no_direction_beats_reported_minimum(shapes, measured):
    """어느 방향으로 재도 폭은 MinFeret 이상, 외접 사각형 넓이는 RectL*RectW 이상이어야 합니다."""
    angles = np.linspace(0, math.pi, 721)
    for mask, row in zip(shapes, measured):
        pts = _corner_points(mask)
        proj_u = np.outer(np.cos(angles), pts[:, 0]) + np.outer(np.sin(angles), pts[:, 1])
        proj_v = np.outer(-np.sin(angles), pts[:, 0]) + np.outer(np.cos(angles), pts[:, 1])
        eu = proj_u.max(axis=1) - proj_u.min(axis=1)
        ev = proj_v.max(axis=1) - proj_v.min(axis=1)
        assert eu.min() >= row["MinFeret"] * (1 - 1e-12)
        assert eu.max() <= row["Feret"] * (1 + 1e-12)
        assert (eu * ev).min() >= row["RectL"] * row["RectW"] * (1 - 1e-12)
        # 촘촘히 훑은 값이 보고값에 가깝기도 해야 합니다(위쪽 경계). 폭은 각도에 대해
        # 기울기가 Feret 이하이므로 0.25도 간격이면 Feret*0.0022 안으로 들어옵니다.
        assert eu.min() <= row["MinFeret"] + row["Feret"] * 0.0025


def test_outline_encloses_object_with_holes_filled(shapes):
    for mask in shapes:
        ys, xs = np.nonzero(mask)
        obj = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        px, py = ij.trace_outline(obj)
        px = [int(v) for v in px]
        py = [int(v) for v in py]
        n = len(px)
        # 4-연결 배경으로 바깥과 이어지지 않은 곳(구멍)을 메운 것이 윤곽 안쪽입니다.
        filled = ndimage.binary_fill_holes(obj)
        shoelace = sum(px[i] * py[(i + 1) % n] - px[(i + 1) % n] * py[i] for i in range(n)) / 2
        # 부호까지 확인합니다. ImageJ 는 바깥을 왼쪽에 두고 돌기 때문에(오른쪽 변을 따라
        # 아래로 먼저) 영상 좌표(y 가 아래로)에서 이 합은 양수입니다.
        assert shoelace == filled.sum()
        # 윤곽 길이 = 메운 물체와 바깥 사이의 픽셀 변 수
        padded = np.pad(filled, 1).astype(np.int8)
        edges = int(np.abs(np.diff(padded, axis=0)).sum() + np.abs(np.diff(padded, axis=1)).sum())
        sumdx, sumdy, n_corners = ij.traced_perimeter_parts(px, py)
        assert sumdx + sumdy == edges
        # 꼭짓점마다 방향이 바뀌고(가로·세로가 번갈아), 길이 0 인 변은 없습니다.
        for i in range(n):
            dx = px[(i + 1) % n] - px[i]
            dy = py[(i + 1) % n] - py[i]
            ex = px[i] - px[i - 1]
            ey = py[i] - py[i - 1]
            assert (dx == 0) != (dy == 0)
            assert (dx == 0) != (ex == 0)
        # 첫 꼭짓점은 맨 윗줄 첫 물체 토막의 오른쪽 끝 세로선 위에 있습니다.
        first_run_end = int(np.argmin(np.append(obj[0, int(np.argmax(obj[0])):], False))) + int(np.argmax(obj[0]))
        assert px[0] == first_run_end and py[0] >= 1
        assert n // 2 <= n_corners <= n


def test_corner_count_matches_run_length_rule(shapes):
    """모서리 수를 반복문이 아닌 규칙으로 다시 세어 비교합니다.

    규칙: 첫 꼭짓점과 '들어오는 변이 1 보다 긴' 꼭짓점은 항상 셉니다. 그런 꼭짓점 뒤로
    들어오는 변이 1 인 꼭짓점이 k 개 이어지면 그중 floor(k/2) 개를 셉니다(건너뛰고, 세고, ...).
    """
    for mask in shapes:
        ys, xs = np.nonzero(mask)
        obj = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        px, py = ij.trace_outline(obj)
        px = np.asarray(px)
        py = np.asarray(py)
        incoming = np.abs(px - np.roll(px, 1)) + np.abs(py - np.roll(py, 1))
        anchors = np.flatnonzero(incoming > 1)
        if anchors.size == 0 or anchors[0] != 0:
            anchors = np.insert(anchors, 0, 0)
        ends = np.append(anchors[1:], len(px))
        expected = int(sum(1 + (e - a - 1) // 2 for a, e in zip(anchors, ends)))
        assert ij.traced_perimeter_parts(px, py)[2] == expected


def test_ellipse_matches_eigenvalue_formula(shapes, measured):
    """Major, Minor, Angle 을 공분산 행렬의 고유값으로 구한 값과 비교합니다.

    ImageJ 소스는 u20 == u02 가 정확히 같을 때(x, y 를 바꿔도 같은 모양) 0.000001 을 대신
    넣는 처리가 있어 값이 달라지므로, 그런 모양과 한 줄짜리 물체는 여기서 뺍니다.
    """
    checked = 0
    for mask, row in zip(shapes, measured):
        ys, xs = np.nonzero(mask)
        n = len(xs)
        if row["Width"] == 1 or row["Height"] == 1:
            continue
        u20 = xs.var() + 1 / 12
        u02 = ys.var() + 1 / 12
        u11 = float(((xs - xs.mean()) * (ys - ys.mean())).mean())
        if abs(u20 - u02) < 1e-6 * (u20 + u02):
            continue
        lam_small, lam_large = np.linalg.eigvalsh(np.array([[u20, u11], [u11, u02]]))
        major = 2 * math.sqrt(n / math.pi) * (lam_large / lam_small) ** 0.25
        minor = 2 * math.sqrt(n / math.pi) * (lam_small / lam_large) ** 0.25
        assert row["Major"] == pytest.approx(major, rel=1e-6)
        assert row["Minor"] == pytest.approx(minor, rel=1e-6)
        assert row["AR"] == pytest.approx(major / minor, rel=1e-6)
        assert row["Round"] == pytest.approx(minor / major, rel=1e-6)
        assert math.pi / 4 * row["Major"] * row["Minor"] == pytest.approx(n, rel=1e-9)
        if major / minor > 1.05:
            # 영상은 y 가 아래로 자라므로, 화면에서 시계 반대 방향 각도는 부호가 뒤집힙니다.
            angle = math.degrees(0.5 * math.atan2(-2 * u11, u20 - u02)) % 180
            diff = abs(row["Angle"] - angle) % 180
            assert min(diff, 180 - diff) < 1e-3
        checked += 1
    assert checked >= 150


def test_circularity_definition(measured):
    for row in measured:
        expected = min(1.0, 4 * math.pi * row["Area"] / row["Perim."] ** 2)
        assert row["Circ."] == pytest.approx(expected, rel=1e-12)


# ---------------------------------------------------------------------------
# 볼록껍질의 순서와 Feret 의 동률 처리: ImageJ 소스 직역과 비교
# ---------------------------------------------------------------------------

def _gift_wrap_literal(xpoints, ypoints):
    """ij/process/FloatPolygon.java 의 getConvexHull 을 줄 단위로 옮긴 것입니다."""
    npoints = len(xpoints)
    xx = []
    yy = []
    smallest_y = min(ypoints)
    smallest_x = math.inf
    p1 = 0
    for i in range(npoints):
        if ypoints[i] == smallest_y and xpoints[i] < smallest_x:
            smallest_x = xpoints[i]
            p1 = i
    pstart = p1
    while True:
        x1 = xpoints[p1]
        y1 = ypoints[p1]
        p2 = p1
        x2 = 0
        y2 = 0
        while True:
            p2 += 1
            if p2 == npoints:
                p2 = 0
            if p2 == p1:
                break
            x2 = xpoints[p2]
            y2 = ypoints[p2]
            if not (x2 == x1 and y2 == y1):
                break
        p3 = p2 + 1
        if p3 == npoints:
            p3 = 0
        if p2 != p1:
            while True:
                x3 = xpoints[p3]
                y3 = ypoints[p3]
                determinate = x1 * (y2 - y3) - y1 * (x2 - x3) + (y3 * x2 - y2 * x3)
                collinear_and_further = False
                if determinate == 0 and p3 != p2:
                    d2sqr = (x2 - x1) ** 2 + (y2 - y1) ** 2
                    d3sqr = (x3 - x1) ** 2 + (y3 - y1) ** 2
                    collinear_and_further = d3sqr > d2sqr
                if determinate > 0 or collinear_and_further:
                    x2 = x3
                    y2 = y3
                    p2 = p3
                p3 += 1
                if p3 == npoints:
                    p3 = 0
                if p3 == p1:
                    break
        xx.append(x1)
        yy.append(y1)
        if p2 == p1:
            break
        p1 = p2
        if len(xx) > 1 and xpoints[p1] == xx[0] and ypoints[p1] == yy[0]:
            break
        if p1 == pstart:
            break
    return xx, yy


def _feret_literal(hx, hy):
    """ij/gui/Roi.java 의 getFeretValues(pw = ph = 1)를 반복문 그대로 옮긴 것입니다."""
    n = len(hx)
    p1 = p2 = 0
    diameter_sqr = 0.0
    for i in range(n):
        for j in range(i + 1, n):
            dx = float(hx[i] - hx[j])
            dy = float(hy[i] - hy[j])
            dsqr = dx * dx + dy * dy
            if dsqr > diameter_sqr:
                diameter_sqr = dsqr
                p1 = i
                p2 = j
    if hx[p1] > hx[p2]:
        p1, p2 = p2, p1
    xf1, yf1, xf2, yf2 = float(hx[p1]), float(hy[p1]), float(hx[p2]), float(hy[p2])
    angle = (180.0 / math.pi) * math.atan2(yf1 - yf2, xf2 - xf1)
    if angle < 0.0:
        angle += 180.0
    x0 = float(hx[n - 1])
    y0 = float(hy[n - 1])
    min_feret = float("inf")
    for i in range(n):
        xprev, yprev = x0, y0
        x0 = float(hx[i])
        y0 = float(hy[i])
        xnorm = y0 - yprev
        ynorm = xprev - x0
        normalization = 1 / math.sqrt(xnorm * xnorm + ynorm * ynorm)
        xnorm *= normalization
        ynorm *= normalization
        max_dist = 0.0
        for j in range(n):
            dist = (hx[j] - x0) * xnorm + (hy[j] - y0) * ynorm
            if dist > max_dist:
                max_dist = dist
        if max_dist < min_feret:
            min_feret = max_dist
    return math.sqrt(diameter_sqr), angle, min_feret, xf1, yf1


def test_hull_order_and_feret_ties_match_source_translation(shapes, measured):
    for mask, row in zip(shapes, measured):
        ys, xs = np.nonzero(mask)
        bx, by = int(xs.min()), int(ys.min())
        obj = mask[by:ys.max() + 1, bx:xs.max() + 1]
        px, py = ij.trace_outline(obj)
        px = [int(v) for v in px]
        py = [int(v) for v in py]
        gx, gy = _gift_wrap_literal(px, py)
        hx, hy = ij.convex_hull(px, py)
        assert (hx, hy) == (gx, gy)
        feret, angle, min_feret, fx, fy = _feret_literal(gx, gy)
        assert row["Feret"] == feret
        assert row["FeretAngle"] == angle
        assert row["MinFeret"] == pytest.approx(min_feret, rel=1e-13)
        assert (row["FeretX"], row["FeretY"]) == (fx + bx, fy + by)


def _wand_literal(obj):
    """ij/gui/Wand.java 의 autoOutline(legacy, 임계값 모드)과 traceEdge 를 좌표 그대로 옮긴 것입니다.

    구현은 속도를 위해 덧댄 배열의 한 줄 번호로 걷습니다. 여기서는 소스처럼 (x, y) 와
    범위 검사로 걸어서 두 결과가 같은지 봅니다.
    """
    height, width = obj.shape

    def inside(x, y):
        if x < 0 or x >= width or y < 0 or y >= height:
            return False
        return bool(obj[y, x])

    def inside_dir(x, y, direction):
        d = direction & 3
        if d == 0:
            return inside(x, y)
        if d == 1:
            return inside(x, y - 1)
        if d == 2:
            return inside(x - 1, y - 1)
        return inside(x - 1, y)

    # ParticleAnalyzer: 위에서 아래로, 왼쪽에서 오른쪽으로 훑어 처음 만난 픽셀
    start_y = 0
    x = int(np.argmax(obj[0]))
    # autoOutline: do {x++;} while (inside(x,y));
    while True:
        x += 1
        if not inside(x, start_y):
            break
    start_x = x
    # traceEdge
    xpoints = []
    ypoints = []
    if inside(start_x, start_y):
        start_direction = 1
    else:
        start_direction = 3
        start_y += 1
    y = start_y
    direction = start_direction
    while True:
        new_direction = direction + 1
        while True:
            if inside_dir(x, y, new_direction):
                break
            new_direction -= 1
            if not new_direction >= direction:
                break
        if new_direction != direction:
            xpoints.append(x)
            ypoints.append(y)
        d = new_direction & 3
        if d == 0:
            x += 1
        elif d == 1:
            y -= 1
        elif d == 2:
            x -= 1
        else:
            y += 1
        direction = new_direction
        if not (x != start_x or y != start_y or (direction & 3) != start_direction):
            break
    if xpoints[0] != x:
        xpoints.append(x)
        ypoints.append(y)
    return xpoints, ypoints, direction


def test_outline_matches_source_translation_of_wand(shapes):
    for mask in shapes:
        ys, xs = np.nonzero(mask)
        obj = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        lx, ly, direction = _wand_literal(obj)
        px, py = ij.trace_outline(obj)
        assert [int(v) for v in px] == lx
        assert [int(v) for v in py] == ly
        # 시계 방향으로 한 바퀴 돌았으면 direction 이 4 줄어 있습니다(소스: 안쪽을 감쌌다는 뜻).
        assert direction <= 0


# ---------------------------------------------------------------------------
# 여러 물체가 섞인 영상: 순서와 물체별 값
# ---------------------------------------------------------------------------

def test_many_objects_order_and_values_match_single_object_runs():
    rng = np.random.default_rng(99)
    mask = rng.random((120, 160)) < 0.42          # 크고 작은 덩어리가 구멍 안팎에 섞입니다
    rows = measure_objects(mask)
    lab, n = ndimage.label(mask, structure=EIGHT)
    assert len(rows) == n and n > 50
    # 기대 순서: 줄 우선으로 훑어 물체를 처음 만나는 순서
    flat = lab.ravel()
    seen = []
    seen_set = set()
    for value in flat[flat > 0].tolist():
        if value not in seen_set:
            seen_set.add(value)
            seen.append(value)
    ours = label_objects(mask)
    assert np.array_equal(ours > 0, mask)
    for new_label, old_label in enumerate(seen, start=1):
        only = lab == old_label
        assert np.array_equal(ours == new_label, only)
        alone = measure_objects(only)             # 그 물체만 남긴 영상에서 잰 값과 같아야 합니다
        assert len(alone) == 1
        expected = dict(alone[0])
        expected["Label"] = new_label             # 혼자 있을 때는 번호가 1 이므로 번호만 맞춥니다
        assert rows[new_label - 1] == expected
