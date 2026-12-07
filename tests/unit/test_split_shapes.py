"""붙은 물체 분리가 지켜야 할 결과(docs/SPEC.md 5.4)를 합성 모양으로 확인합니다.

- 한 알은 나뉘지 않습니다: 타원, 400×150 직사각형, 콩팥 모양, 속 빈 고리.
- 맞닿은 두 알은 둘로 나뉘고, 넓이는 '잘록한 목을 지나는 선으로 나눈 넓이'와 2 % 안에서 같습니다.

기대값은 구현과 무관하게 기하에서 나옵니다. 대칭인 쌍은 거울선으로, 크기가 다른 쌍은 두 타원
윤곽이 만나는 점을 지나는 선으로 마스크 픽셀을 나눠 센 값이 기대 넓이입니다.
ImageJ 자체의 출력과는 견주지 못했습니다(이 환경에서 ImageJ 를 실행할 수 없었습니다).
"""

import numpy as np
import pytest
from scipy import ndimage as ndi

from plantimg import split as sp

EIGHT = np.ones((3, 3), dtype=int)
TOLERANCE = 0.02            # 넓이 2 %


# ---------------------------------------------------------------------------
# 모양 만들기
# ---------------------------------------------------------------------------
def _uv(shape, cy, cx, deg):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    t = np.deg2rad(deg)
    u = (xx - cx) * np.cos(t) + (yy - cy) * np.sin(t)
    v = -(xx - cx) * np.sin(t) + (yy - cy) * np.cos(t)
    return u, v


def ellipse(shape, cy, cx, a, b, deg):
    u, v = _uv(shape, cy, cx, deg)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def rectangle(shape, cy, cx, length, width, deg):
    u, v = _uv(shape, cy, cx, deg)
    return (np.abs(u) <= length / 2) & (np.abs(v) <= width / 2)


def kidney(a, b, notch_radius, notch_depth, deg):
    """타원(반축 a, b)의 옆구리 한가운데를 원(반지름 notch_radius)으로 notch_depth 만큼 파낸 모양."""
    s = int(2 * a + 20)
    c = s / 2 + 0.3
    t = np.deg2rad(deg)
    reach = b + notch_radius - notch_depth
    bite = ellipse((s, s), c + reach * np.cos(t), c - reach * np.sin(t), notch_radius, notch_radius, 0)
    return ellipse((s, s), c, c, a, b, deg) & ~bite


def bent_capsule(width, radius, span_deg):
    """폭이 일정한 띠를 원호(반지름 radius, 펼친 각 span_deg)를 따라 구부리고 양 끝을 둥글린 모양."""
    s = int(2 * radius + width + 20)
    yy, xx = np.mgrid[0:s, 0:s]
    c = s / 2 + 0.25
    rr = np.hypot(yy - c, xx - c)
    ang = np.degrees(np.arctan2(yy - c, xx - c))
    m = (np.abs(rr - radius) <= width / 2) & (np.abs(ang) <= span_deg / 2)
    for sign in (-1, 1):
        a0 = np.deg2rad(sign * span_deg / 2)
        m |= np.hypot(yy - (c + radius * np.sin(a0)), xx - (c + radius * np.cos(a0))) <= width / 2
    ys, xs = np.nonzero(m)
    return m[ys.min() - 2:ys.max() + 3, xs.min() - 2:xs.max() + 3]


def ring(outer_a, outer_b, inner_a, inner_b, shift=(0.0, 0.0), deg=0.0):
    s = int(2 * outer_a + 40)
    c = s / 2 + 0.2
    return ellipse((s, s), c, c, outer_a, outer_b, deg) & ~ellipse(
        (s, s), c + shift[0], c + shift[1], inner_a, inner_b, deg)


def mirror_pair(a, b, tilt, overlap, line_deg):
    """거울선에 대해 대칭인 두 타원과, 픽셀마다 거울선까지의 부호 거리(side)를 돌려줍니다.

    tilt     : 거울선의 법선과 타원 장축 사이 각. 0 = 끝과 끝, 90 = 옆과 옆, 그 사이 = 비스듬히.
    overlap  : 두 타원이 법선 방향으로 겹친 깊이(픽셀). 작으면 '맞닿음', 크면 '조금 겹침'.
    line_deg : 거울선의 방향(영상 안에서 쌍 전체를 돌립니다).
    """
    t = np.deg2rad(tilt)
    support = np.hypot(a * np.cos(t), b * np.sin(t))       # 법선 방향으로 타원이 뻗는 길이
    dist = support - overlap / 2.0
    s = int(4 * a + 40)
    cy, cx = s / 2 + 0.3, s / 2 + 0.1
    ld = np.deg2rad(line_deg)
    ny, nx = np.cos(ld), -np.sin(ld)
    yy, xx = np.mgrid[0:s, 0:s]
    side = (yy - cy) * ny + (xx - cx) * nx
    normal_deg = np.degrees(np.arctan2(ny, nx))
    m = np.zeros((s, s), bool)
    for sign in (1, -1):
        m |= ellipse((s, s), cy + sign * dist * ny, cx + sign * dist * nx, a, b, normal_deg + sign * tilt)
    return m, side


def _assert_one_object_unchanged(mask):
    labels, info = sp.split_touching_info(mask)
    assert info["n_labels"] == 1, "한 알이 %d개로 나뉘었습니다." % info["n_labels"]
    assert np.array_equal(labels > 0, mask)                # 픽셀 하나도 잃지 않습니다
    assert info["split_labels"] == [] and info["n_line_pixels"] == 0


def _assert_split_matches(labels, mask, expected_masks):
    """라벨이 기대 영역과 하나씩 짝지어지고 넓이가 2 % 안인지, 8-연결로 떨어져 있는지 확인합니다."""
    n = len(expected_masks)
    assert labels.max() == n, "라벨 %d개(기대 %d개)" % (labels.max(), n)
    assert ndi.label(labels > 0, structure=EIGHT)[1] == n          # 조각끼리 8-이웃으로도 닿지 않습니다
    assert not (labels[~mask] > 0).any()
    used = set()
    for region in expected_masks:
        expected_area = int(region.sum())
        inside = labels[region]
        label = int(np.bincount(inside[inside > 0]).argmax())      # 그 영역을 주로 차지한 라벨
        assert label not in used
        used.add(label)
        area = int((labels == label).sum())
        assert abs(area - expected_area) / expected_area <= TOLERANCE, (area, expected_area)
        # 다른 영역으로 넘어간 픽셀도 2 % 안이어야 합니다.
        strayed = int(((labels == label) & ~region).sum())
        assert strayed / expected_area <= TOLERANCE, (strayed, expected_area)
    # 경계선으로 빠진 픽셀도 넓이의 2 % 를 넘지 않습니다.
    assert int((mask & (labels == 0)).sum()) <= TOLERANCE * min(int(r.sum()) for r in expected_masks)


# ---------------------------------------------------------------------------
# 한 알은 나뉘지 않습니다
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("a,b", [(20, 8), (45, 18), (90, 38), (60, 55), (150, 40)])
def test_single_ellipse_is_not_split(a, b):
    for deg in (0, 13, 30, 45, 77, 90, 135, 160):
        for dy, dx in ((0.0, 0.0), (0.37, 0.61)):
            s = int(2 * a + 12)
            _assert_one_object_unchanged(ellipse((s, s), s / 2 + dy, s / 2 + dx, a, b, deg))


@pytest.mark.parametrize("deg", [0, 90, 1, 5, 17.3, 30, 45, 63.4, 89, 120])
def test_rectangle_400x150_is_not_split(deg):
    m = rectangle((460, 460), 230.3, 229.6, 400, 150, deg)
    assert abs(int(m.sum()) - 400 * 150) < 0.02 * 400 * 150        # 모양이 제대로 만들어졌는지
    _assert_one_object_unchanged(m)


@pytest.mark.parametrize("length,width", [(100, 40), (200, 60), (300, 30), (150, 149)])
def test_other_rectangles_are_not_split(length, width):
    for deg in (0, 11.1, 45, 70.3, 90):
        s = int(length * 1.2 + 20)
        _assert_one_object_unchanged(rectangle((s, s), s / 2 + 0.2, s / 2 - 0.3, length, width, deg))


@pytest.mark.parametrize("a,b,notch_radius,notch_depth", [
    (90, 38, 150, 10),      # 넓고 얕게 휜 모양(바나나에 가까움)
    (90, 38, 60, 8),
    (90, 38, 30, 10),
    (90, 38, 15, 6),        # 좁고 또렷한 홈
    (45, 18, 20, 4),
    (200, 75, 60, 20),
    (200, 75, 150, 30),
])
def test_kidney_shape_is_not_split(a, b, notch_radius, notch_depth):
    for deg in (0, 30, 77, 90):
        m = kidney(a, b, notch_radius, notch_depth, deg)
        full = int(ellipse(m.shape, m.shape[0] / 2 + 0.3, m.shape[0] / 2 + 0.3, a, b, deg).sum())
        assert m.sum() < full                                      # 실제로 파였는지
        _assert_one_object_unchanged(m)


@pytest.mark.parametrize("width,radius,span", [(76, 200, 60), (76, 200, 120), (40, 120, 120), (150, 200, 90)])
def test_bent_capsule_is_not_split(width, radius, span):
    m = bent_capsule(width, radius, span)
    _assert_one_object_unchanged(m)
    _assert_one_object_unchanged(m.T.copy())


@pytest.mark.parametrize("inner_a,inner_b,shift,deg", [
    (200, 170, (0, 0), 0),          # 두께가 자리마다 다른 고리(ImageJ 규칙만으로는 여러 조각이 됩니다)
    (186, 168, (0, 0), 25),
    (250, 220, (0, 0), 90),
    (150, 120, (30, 20), 0),        # 구멍이 한쪽으로 치우친 고리
])
def test_ring_600x540_is_not_split(inner_a, inner_b, shift, deg):
    m = ring(300, 270, inner_a, inner_b, shift, deg)
    assert ndi.label(~m)[1] == 2                                   # 바깥 배경과 구멍
    _assert_one_object_unchanged(m)


@pytest.mark.parametrize("scale", [0.2, 0.35, 0.5])
def test_smaller_rings_and_frame_are_not_split(scale):
    for inner in ((200, 170), (250, 220), (280, 250)):
        m = ring(300 * scale, 270 * scale, inner[0] * scale, inner[1] * scale)
        _assert_one_object_unchanged(m)
    side = int(300 * scale)
    frame = np.zeros((side + 20, side + 40), bool)
    frame[10:-10, 10:-10] = True
    border = max(4, side // 6)
    frame[10 + border:-10 - border, 10 + border:-10 - border] = False
    _assert_one_object_unchanged(frame)


def test_where_the_plain_imagej_rule_would_split_single_objects():
    """끊는 선 확인을 끄면(ImageJ 규칙 그대로) 한 알도 나뉘는 모양이 있다는 것을 기록해 둡니다.

    ImageJ 의 규칙은 '더 높은 봉우리로 가려면 0.5 넘게 내려가야 하는 봉우리'마다 조각을 만듭니다.
    허리가 1픽셀쯤만 가늘어도, 고리의 두께가 조금만 달라도 그렇게 됩니다.
    """
    cases = {
        "kidney": kidney(90, 38, 30, 10, 0),
        "ring": ring(300, 270, 200, 170),
        "frame": np.pad(np.pad(np.zeros((60, 80), bool), 20, constant_values=True), 5),
    }
    for name, m in cases.items():
        plain, _ = sp._split(m, check_cuts=False)
        assert plain.max() >= 2, name
        labels, info = sp.split_touching_info(m)
        assert info["n_labels"] == 1 and np.array_equal(labels > 0, m), name
        assert info["n_rejected_cuts"] >= 1, name


# ---------------------------------------------------------------------------
# 맞닿은 두 알은 둘로 나뉩니다
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("tilt", [0, 90, 35, 60], ids=["end_to_end", "side_by_side", "oblique35", "oblique60"])
@pytest.mark.parametrize("overlap", [2, 8], ids=["touching", "overlapping"])
def test_symmetric_pair_is_split_at_the_neck(tilt, overlap):
    for line_deg in (0, 30, 90, 120):
        m, side = mirror_pair(90, 38, tilt, overlap, line_deg)
        assert ndi.label(m, structure=EIGHT)[1] == 1               # 입력은 한 덩어리입니다
        labels, info = sp.split_touching_info(m)
        _assert_split_matches(labels, m, [m & (side > 0), m & (side < 0)])
        assert info["split_labels"] == [1, 2] and info["n_parts"].tolist() == [0, 2, 2]
        # 경계선은 거울선 가까이에 있습니다(겹친 폭의 절반 + 여유 3픽셀 안).
        line = m & (labels == 0)
        assert line.any() and np.abs(side[line]).max() <= overlap / 2 + 3
        # 대칭인 쌍이므로 두 조각의 넓이도 서로 2 % 안에서 같습니다.
        areas = np.bincount(labels.ravel())[1:]
        assert abs(int(areas[0]) - int(areas[1])) <= TOLERANCE * areas.max()


@pytest.mark.parametrize("a,b,tilt,overlap", [
    (45, 18, 0, 2), (45, 18, 0, 8), (45, 18, 35, 4), (45, 18, 90, 2),
    (30, 12, 0, 2), (60, 50, 0, 4), (200, 75, 0, 6), (200, 75, 90, 8),
])
def test_symmetric_pairs_of_other_sizes(a, b, tilt, overlap):
    for line_deg in (0, 45):
        m, side = mirror_pair(a, b, tilt, overlap, line_deg)
        labels = sp.split_touching(m)
        _assert_split_matches(labels, m, [m & (side > 0), m & (side < 0)])


def _crossing_x(c1, a1, b1, c2, a2, b2):
    """가로로 놓인 두 타원(중심 c1 < c2, 같은 높이)의 윤곽이 만나는 x 좌표(이분법)."""
    def gap(x):
        y1 = b1 * np.sqrt(max(0.0, 1 - ((x - c1) / a1) ** 2))
        y2 = b2 * np.sqrt(max(0.0, 1 - ((x - c2) / a2) ** 2))
        return y1 - y2
    lo, hi = c2 - a2, c1 + a1
    assert gap(lo) > 0 > gap(hi)
    for _ in range(100):
        mid = (lo + hi) / 2
        if gap(mid) > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


@pytest.mark.parametrize("a1,b1,a2,b2", [(90, 38, 60, 25), (90, 38, 45, 30), (120, 40, 70, 38), (80, 30, 80, 20)])
@pytest.mark.parametrize("overlap", [2, 8])
def test_pair_of_different_sizes(a1, b1, a2, b2, overlap):
    for dy in (0.0, 0.4):
        c1 = a1 + 10.3
        c2 = c1 + a1 + a2 - overlap
        shape = (int(2 * max(b1, b2) + 20), int(c2 + a2 + 12))
        cy = shape[0] / 2 + dy
        m = ellipse(shape, cy, c1, a1, b1, 0) | ellipse(shape, cy, c2, a2, b2, 0)
        x_cut = _crossing_x(c1, a1, b1, c2, a2, b2)
        xx = np.broadcast_to(np.arange(shape[1]), shape)
        labels, info = sp.split_touching_info(m)
        _assert_split_matches(labels, m, [m & (xx < x_cut), m & (xx > x_cut)])
        # 왼쪽(큰 알)이 번호 1 입니다: 위에서 아래로 훑을 때 먼저 만나는 쪽.
        left_first = np.flatnonzero((m & (xx < x_cut)).ravel())[0] < np.flatnonzero((m & (xx > x_cut)).ravel())[0]
        assert (labels[int(cy), int(c1)] == 1) == left_first


@pytest.mark.parametrize("a,b,overlap,deg", [(90, 38, 2, 0), (90, 38, 8, 0), (60, 25, 4, 0), (60, 25, 6, 40)])
def test_three_in_a_row(a, b, overlap, deg):
    step = 2 * a - overlap
    s = int(2 * step + 2 * a + 30)
    cy, cx = s / 2 + 0.2, s / 2 - 0.3
    u, _ = _uv((s, s), cy, cx, deg)                              # 줄 방향의 좌표
    m = np.zeros((s, s), bool)
    t = np.deg2rad(deg)
    for k in (-1, 0, 1):
        m |= ellipse((s, s), cy + k * step * np.sin(t), cx + k * step * np.cos(t), a, b, deg)
    assert ndi.label(m, structure=EIGHT)[1] == 1
    # 같은 크기이므로 목은 이웃한 두 중심의 한가운데(줄 방향 좌표 ±step/2)에 있습니다.
    expected = [m & (u < -step / 2), m & (u > -step / 2) & (u < step / 2), m & (u > step / 2)]
    labels, info = sp.split_touching_info(m)
    _assert_split_matches(labels, m, expected)
    assert info["n_parents"] == 1 and info["n_parts"].tolist() == [0, 3, 3, 3]


def test_pair_next_to_a_huge_object():
    """아주 큰 물체(반지름 300)가 같은 영상에 있어도 맞닿은 쌍은 2 % 안에서 나뉩니다.

    8비트 단계의 눈금은 ImageJ 처럼 영상 전체의 최대 거리로 정하므로, 큰 물체가 있으면
    단계가 거칠어집니다(최대 거리 253 초과). 그래도 넓이 기준은 지켜야 합니다.
    """
    pair, side = mirror_pair(90, 38, 0, 6, 30)
    h = max(pair.shape[0], 640)
    m = np.zeros((h, pair.shape[1] + 660), bool)
    m[:pair.shape[0], :pair.shape[1]] = pair
    yy, xx = np.mgrid[0:h, 0:m.shape[1]]
    disc = np.hypot(yy - 320, xx - (pair.shape[1] + 330)) <= 300
    m |= disc
    labels, info = sp.split_touching_info(m)
    assert info["n_labels"] == 3 and info["n_parents"] == 2
    disc_label = labels[320, pair.shape[1] + 330]
    assert np.array_equal(labels == disc_label, disc)             # 큰 원은 그대로 한 알입니다
    sub = labels[:pair.shape[0], :pair.shape[1]].copy()
    sub[sub == disc_label] = 0
    _, sub = np.unique(sub, return_inverse=True)
    sub = sub.reshape(pair.shape).astype(np.int32)
    _assert_split_matches(sub, pair, [pair & (side > 0), pair & (side < 0)])


# ---------------------------------------------------------------------------
# 가장자리가 울퉁불퉁한 긴 낟알
# ---------------------------------------------------------------------------
def salt_edge(mask, probability, seed):
    """윤곽 바로 안쪽·바깥쪽 픽셀을 확률 probability 로 뒤집습니다(1픽셀짜리 잡음)."""
    rng = np.random.default_rng(seed)
    inner = mask & ~ndi.binary_erosion(mask)
    outer = ndi.binary_dilation(mask) & ~mask
    out = mask ^ ((inner | outer) & (rng.random(mask.shape) < probability))
    lab, n = ndi.label(out, structure=EIGHT)
    return lab == (np.argmax(np.bincount(lab.ravel())[1:]) + 1)   # 떨어져 나간 부스러기는 버립니다


def rough_edge(mask, amplitude, correlation, seed):
    """윤곽을 법선 방향으로 흔듭니다(변위의 표준편차 amplitude 픽셀, 상관 길이 correlation 픽셀)."""
    rng = np.random.default_rng(seed)
    signed = ndi.distance_transform_edt(mask) - ndi.distance_transform_edt(~mask)
    noise = ndi.gaussian_filter(rng.standard_normal(mask.shape), correlation)
    out = signed + amplitude * noise / noise.std() > 0
    lab, n = ndi.label(out, structure=EIGHT)
    return lab == (np.argmax(np.bincount(lab.ravel())[1:]) + 1)


LONG_GRAINS = {
    "ellipse_240x60": lambda: ellipse((280, 280), 140.2, 139.7, 120, 30, 20),
    "rect_200x60": lambda: rectangle((250, 250), 125.2, 124.7, 200, 60, 20),
    "rect_400x150": lambda: rectangle((460, 460), 230.2, 229.7, 400, 150, 20),
}


@pytest.mark.parametrize("name", sorted(LONG_GRAINS))
def test_long_grain_with_pixel_noise_on_the_edge_is_not_split(name):
    base = LONG_GRAINS[name]()
    for seed in range(3):
        for probability in (0.1, 0.3):
            m = salt_edge(base, probability, seed)
            assert not np.array_equal(m, base)
            labels, info = sp.split_touching_info(m)
            assert info["n_labels"] == 1, (name, seed, probability)
            assert np.array_equal(labels > 0, m)


@pytest.mark.parametrize("name", sorted(LONG_GRAINS))
def test_long_grain_with_slightly_wavy_edge_is_not_split(name):
    base = LONG_GRAINS[name]()
    for seed in range(3):
        m = rough_edge(base, 0.5, 2, seed)
        labels, info = sp.split_touching_info(m)
        assert info["n_labels"] == 1, (name, seed)
        assert np.array_equal(labels > 0, m)


def test_plain_imagej_rule_splits_noisy_rectangle_but_we_do_not():
    """ImageJ 규칙 그대로는 가장자리에 1픽셀 잡음만 있어도 긴 직사각형을 여러 조각으로 나눕니다."""
    base = LONG_GRAINS["rect_400x150"]()
    m = salt_edge(base, 0.1, 0)
    plain, _ = sp._split(m, check_cuts=False)
    assert plain.max() >= 2
    labels, info = sp.split_touching_info(m)
    assert info["n_labels"] == 1 and info["n_rejected_cuts"] >= 1


def test_touching_pair_with_noisy_edges_is_still_split():
    """가장자리에 잡음이 있어도 맞닿은 쌍은 둘로 나뉘고 넓이는 2 % 안입니다."""
    for seed in range(3):
        pair, side = mirror_pair(90, 38, 0, 6, 30)
        m = salt_edge(pair, 0.3, seed)
        labels = sp.split_touching(m)
        _assert_split_matches(labels, m, [m & (side > 0), m & (side < 0)])
