"""a02: measure_objects 가 docs/SPEC.md 4장의 정의대로 재는지 확인합니다(임시 기준).

기대값의 출처는 셋뿐입니다.
  (가) 합성 영상을 만들 때 아는 정답(픽셀 수)
  (나) 정의에서 직접 계산한 값(이 파일 안의 독립적인 무식한 방법, 손으로 유도한 닫힌 식)
  (다) docs/SPEC.md 에 적힌 숫자
구현의 출력에서 베낀 기대값은 없습니다. 테스트마다 출처를 주석으로 적었습니다.

둘레(Perim.)와 타원(Major, Minor)은 ImageJ 정의가 해석적 참값과 다르므로(SPEC 4.3),
닫힌 식이 있는 경우(축에 나란한 직사각형, 1×1, 2×2)와 SPEC 인용값만 기대값으로 씁니다.
그 밖의 도형에서는 항등 관계(넓이 맞춤, AR, Round, Circ.)만 확인합니다.
"""

from __future__ import annotations

import math
import numbers

import numpy as np
import pytest
from scipy import ndimage

from . import synth

REL = 1e-4  # 상대오차 0.01 % (SPEC 8장 test_02 의 허용오차)

KEYS = ("Area", "Perim.", "Major", "Minor", "Feret", "MinFeret", "Circ.", "AR",
        "Round", "Solidity", "X", "Y", "RectL", "RectW")
LENGTH_KEYS = ("Perim.", "Major", "Minor", "Feret", "MinFeret", "RectL", "RectW")
RATIO_KEYS = ("Circ.", "AR", "Round", "Solidity")

MM_PER_PX_600DPI = 25.4 / 600.0  # SPEC 10장: 평판 스캐너 600 dpi


# ---------------------------------------------------------------------------
# 정의에서 직접 계산하는 독립적인 무식한 방법(plantimg 를 쓰지 않습니다)
# ---------------------------------------------------------------------------

def all_corner_points(mask):
    """물체 픽셀 네 모서리 점 전부입니다(중복 제거). 픽셀 (행 r, 열 c)의 모서리는 (c, r)…(c+1, r+1)."""
    ys, xs = np.nonzero(mask)
    pts = np.concatenate([np.stack([xs + dx, ys + dy], axis=1) for dx in (0, 1) for dy in (0, 1)])
    return np.unique(pts, axis=0).astype(np.float64)


def extreme_corner_points(mask):
    """행마다 가장 왼쪽 픽셀의 왼쪽 두 모서리와 가장 오른쪽 픽셀의 오른쪽 두 모서리만 모읍니다.

    같은 행의 나머지 모서리 점은 이 점들을 잇는 가로 선분 위에 있으므로 볼록껍질의 꼭짓점이
    될 수 없습니다. 그래서 최대 거리·볼록껍질은 all_corner_points 를 쓴 것과 같습니다
    (test_기준계산_자체점검 에서 작은 도형으로 두 방법이 같은지 확인합니다).
    """
    pts = []
    for r in np.nonzero(mask.any(axis=1))[0]:
        cols = np.nonzero(mask[r])[0]
        lo, hi = int(cols[0]), int(cols[-1]) + 1
        pts += [(lo, r), (lo, r + 1), (hi, r), (hi, r + 1)]
    return np.unique(np.array(pts, dtype=np.float64), axis=0)


def max_pair_distance(pts):
    """모든 점 쌍 사이 거리의 최댓값입니다(쌍을 전부 훑습니다)."""
    best = 0.0
    for i in range(0, len(pts), 512):
        d = pts[i:i + 512, None, :] - pts[None, :, :]
        best = max(best, float((d ** 2).sum(axis=2).max()))
    return math.sqrt(best)


def convex_hull(pts):
    """볼록껍질 꼭짓점을 차례대로 돌려드립니다(단조 사슬법. 한 직선 위의 점은 뺍니다)."""
    p = sorted(set((float(x), float(y)) for x, y in pts))
    if len(p) <= 2:
        return np.array(p, dtype=np.float64)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for q in p:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], q) <= 0:
            lower.pop()
        lower.append(q)
    for q in reversed(p):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], q) <= 0:
            upper.pop()
        upper.append(q)
    return np.array(lower[:-1] + upper[:-1], dtype=np.float64)


def polygon_area(poly):
    """다각형 넓이입니다(신발끈 공식)."""
    x, y = poly[:, 0], poly[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def min_caliper_width(hull):
    """최소 캘리퍼 폭: 껍질의 변마다 그 변에서 가장 먼 꼭짓점까지의 거리를 구해 최솟값을 고릅니다."""
    best = math.inf
    n = len(hull)
    for i in range(n):
        p, q = hull[i], hull[(i + 1) % n]
        e = q - p
        e = e / math.hypot(e[0], e[1])
        dist = np.abs((hull[:, 0] - p[0]) * e[1] - (hull[:, 1] - p[1]) * e[0])
        best = min(best, float(dist.max()))
    return best


def min_area_rect(hull):
    """넓이 최소 회전 사각형의 (긴 변, 짧은 변, 넓이)입니다.

    넓이 최소 사각형은 한 변이 껍질의 변과 겹치므로, 껍질의 변 방향마다 감싸는 사각형을 만들어
    넓이가 가장 작은 것을 고릅니다.
    """
    best = None
    n = len(hull)
    for i in range(n):
        e = hull[(i + 1) % n] - hull[i]
        e = e / math.hypot(e[0], e[1])
        u = hull[:, 0] * e[0] + hull[:, 1] * e[1]
        v = -hull[:, 0] * e[1] + hull[:, 1] * e[0]
        s1, s2 = float(u.max() - u.min()), float(v.max() - v.min())
        if best is None or s1 * s2 < best[2]:
            best = (max(s1, s2), min(s1, s2), s1 * s2)
    return best


def width_by_angle_sweep(pts, step_deg):
    """방향을 step_deg 씩 돌려 가며 구한 (최소 폭, 감싸는 사각형의 최소 넓이)입니다(자체 점검용)."""
    ang = np.radians(np.arange(0.0, 180.0, step_deg))
    c, s = np.cos(ang), np.sin(ang)
    u = np.outer(c, pts[:, 0]) + np.outer(s, pts[:, 1])
    v = -np.outer(s, pts[:, 0]) + np.outer(c, pts[:, 1])
    wu = u.max(axis=1) - u.min(axis=1)
    wv = v.max(axis=1) - v.min(axis=1)
    return float(wu.min()), float((wu * wv).min())


_BRUTE_CACHE = {}


def brute_force(mask, cache_key=None):
    """물체 하나짜리 마스크에서 정의대로 직접 계산한 값들입니다."""
    if cache_key is not None and cache_key in _BRUTE_CACHE:
        return _BRUTE_CACHE[cache_key]
    ys, xs = np.nonzero(mask)
    area = int(mask.sum())                                   # (가) 픽셀 수(구멍 제외)
    hull = convex_hull(extreme_corner_points(mask))          # 픽셀 모서리 점들의 볼록껍질
    rect_l, rect_w, rect_area = min_area_rect(hull)
    out = {
        "Area": float(area),
        "X": float(xs.mean()) + 0.5,                         # 픽셀 좌표 평균 + 0.5
        "Y": float(ys.mean()) + 0.5,
        "Feret": max_pair_distance(extreme_corner_points(mask)),
        "MinFeret": min_caliper_width(hull),
        "RectL": rect_l,
        "RectW": rect_w,
        "Solidity": area / polygon_area(hull),               # 면적 / 볼록껍질 넓이
        "_rect_area": rect_area,
    }
    if cache_key is not None:
        _BRUTE_CACHE[cache_key] = out
    return out


def measure_one(api, mask, mm_per_px=None):
    """물체가 하나인 마스크를 재서 그 dict 를 돌려드립니다."""
    if mm_per_px is None:
        out = api.measure_objects(mask)
    else:
        out = api.measure_objects(mask, mm_per_px=mm_per_px)
    assert isinstance(out, list), "measure_objects 는 list 를 돌려줘야 합니다."
    assert len(out) == 1, "물체가 1개인 마스크인데 %d개가 나왔습니다." % len(out)
    return out[0]


def compare(got, expected, keys, rel=REL):
    """여러 키를 한꺼번에 비교하고, 틀린 키를 모두 모아 알려 드립니다."""
    bad = []
    for k in keys:
        if k not in got:
            bad.append("%s: 키가 없습니다" % k)
        elif not got[k] == pytest.approx(expected[k], rel=rel, abs=1e-9):
            bad.append("%s: 나온 값 %.6f, 기대값 %.6f (상대오차 %.4f %%)"
                       % (k, got[k], expected[k], 100.0 * abs(got[k] - expected[k]) / max(abs(expected[k]), 1e-12)))
    assert not bad, "기대값과 다른 항목:\n  " + "\n  ".join(bad)


SHAPES = synth.measure_shapes()


# ---------------------------------------------------------------------------
# 기준 계산 자체의 점검(plantimg 를 부르지 않습니다)
# ---------------------------------------------------------------------------

def test_기준계산_자체점검():
    """무식한 방법들이 서로, 그리고 다른 라이브러리의 볼록껍질과 맞는지 작은 도형으로 확인합니다."""
    from scipy.spatial import ConvexHull

    rng = np.random.default_rng(synth.SEED)
    small = [
        synth.ellipse_mask((40, 60), 30.2, 19.7, 24.0, 9.0, 33.0),
        synth.rotated_rect_mask((50, 50), 25.1, 24.8, 30.0, 12.0, 17.0),
        synth.concave_grain_mask((60, 80), 40.0, 30.0, 33.0, 15.0, 10.0,
                                 notch_at_deg=35.0, notch_radius=9.0, notch_depth=4.0),
        ndimage.binary_dilation(rng.random((30, 30)) > 0.97, iterations=3),
    ]
    for m in small:
        full, reduced = all_corner_points(m), extreme_corner_points(m)
        # 줄인 점 집합과 전체 모서리 점 집합의 결과가 같아야 합니다.
        assert max_pair_distance(full) == pytest.approx(max_pair_distance(reduced), rel=1e-12)
        hull = convex_hull(reduced)
        hull_full = convex_hull(full)
        assert np.array_equal(hull, hull_full)
        # 다른 구현(scipy, Qhull)의 볼록껍질과 넓이·최대 거리가 같아야 합니다.
        ref = ConvexHull(full)
        assert polygon_area(hull) == pytest.approx(ref.volume, rel=1e-9)
        assert max_pair_distance(hull) == pytest.approx(max_pair_distance(full), rel=1e-12)
        # 방향을 0.005도씩 돌려 본 최소 폭·최소 넓이는 정확한 값보다 작을 수 없고, 거의 같아야 합니다.
        sweep_w, sweep_a = width_by_angle_sweep(hull, 0.005)
        exact_w = min_caliper_width(hull)
        _, _, exact_a = min_area_rect(hull)
        assert exact_w <= sweep_w + 1e-9 and sweep_w == pytest.approx(exact_w, rel=2e-4)
        assert exact_a <= sweep_a + 1e-9 and sweep_a == pytest.approx(exact_a, rel=2e-4)
    # 손으로 아는 값: 3 × 2 직사각형.
    m = np.zeros((6, 7), dtype=bool)
    m[2:4, 1:4] = True
    b = brute_force(m)
    assert b["Area"] == 6 and b["X"] == 2.5 and b["Y"] == 3.0
    assert b["Feret"] == pytest.approx(math.sqrt(13.0))
    assert b["MinFeret"] == pytest.approx(2.0)
    assert (b["RectL"], b["RectW"]) == pytest.approx((3.0, 2.0))
    assert b["Solidity"] == pytest.approx(1.0)


def test_넓이최소_사각형이_하나로_정해지는_도형인지():
    """기대값이 모호하지 않은지 확인합니다(plantimg 를 부르지 않습니다).

    넓이가 계산 오차 수준(상대 0.001 % 이내)으로 같은데 변의 길이가 다른 사각형이 둘 있으면
    RectL·RectW 의 기대값이 하나로 정해지지 않습니다(32비트 실수로 계산하는 구현은 다른 쪽을
    고를 수 있습니다). 이 테스트 묶음의 도형에는 그런 경우가 없어야 합니다.
    """
    for name, mask in SHAPES.items():
        hull = convex_hull(extreme_corner_points(mask))
        best_l, best_w, best_a = min_area_rect(hull)
        n = len(hull)
        for i in range(n):
            e = hull[(i + 1) % n] - hull[i]
            e = e / math.hypot(e[0], e[1])
            u = hull[:, 0] * e[0] + hull[:, 1] * e[1]
            v = -hull[:, 0] * e[1] + hull[:, 1] * e[0]
            s1, s2 = float(u.max() - u.min()), float(v.max() - v.min())
            if s1 * s2 <= best_a * (1.0 + 1e-5):
                assert max(s1, s2) == pytest.approx(best_l, rel=REL / 4), name
                assert min(s1, s2) == pytest.approx(best_w, rel=REL / 4), name


# ---------------------------------------------------------------------------
# 반환 형식
# ---------------------------------------------------------------------------

def test_키_14개가_모두_있고_값이_유한한_수(api):
    # 출처 (다): SPEC 4장의 표에 있는 키 14개.
    assert len(KEYS) == 14
    obj = measure_one(api, SHAPES["타원_30도"])
    assert isinstance(obj, dict)
    missing = [k for k in KEYS if k not in obj]
    assert not missing, "빠진 키: %s" % missing
    for k in KEYS:
        assert isinstance(obj[k], numbers.Real), "%s 의 값이 수가 아닙니다: %r" % (k, type(obj[k]))
        assert math.isfinite(obj[k]), "%s 의 값이 유한하지 않습니다." % k


def test_물체가_없으면_빈_목록(api):
    # 출처 (다): 물체마다 dict 하나이므로 물체가 없으면 빈 목록입니다.
    out = api.measure_objects(np.zeros((40, 50), dtype=bool))
    assert isinstance(out, list) and out == []


def test_물체는_8연결로_센다(api):
    # 출처 (다) SPEC 4장 '8-연결', (가) 픽셀 수.
    m = np.zeros((12, 12), dtype=bool)
    m[2:4, 2:4] = True
    m[4:6, 4:6] = True          # 대각선으로만 닿음 → 8-연결에서는 한 물체(8 픽셀)
    m[9:11, 2:5] = True         # 떨어진 물체(6 픽셀)
    out = api.measure_objects(m)
    assert len(out) == 2
    assert sorted(o["Area"] for o in out) == pytest.approx([6.0, 8.0])
    big = max(out, key=lambda o: o["Area"])
    # 픽셀 좌표 평균 + 0.5: 열 평균 (2+3+2+3+4+5+4+5)/8 = 3.5 → 4.0, 행도 같습니다.
    assert (big["X"], big["Y"]) == pytest.approx((4.0, 4.0))


def test_bool_과_uint8_마스크가_같은_결과(api):
    """[가정] 마스크는 bool 이거나 0/255 uint8 일 수 있고, 0 이 아닌 값이 물체입니다(명세에 자료형 없음)."""
    mask = SHAPES["타원_30도"]
    a = measure_one(api, mask)
    b = measure_one(api, mask.astype(np.uint8) * 255)
    compare(b, a, KEYS, rel=1e-12)


# ---------------------------------------------------------------------------
# 무식한 방법과 비교: 면적, 무게중심, Feret, MinFeret, RectL, RectW, Solidity
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", list(SHAPES))
def test_정의에서_직접_계산한_값과_같다(api, name):
    # 출처 (가) 픽셀 수, (나) 이 파일의 무식한 방법.
    #   Area = 픽셀 수(구멍 제외), X·Y = 픽셀 좌표 평균 + 0.5,
    #   Feret = 픽셀 모서리 점 사이 최대 거리, MinFeret = 볼록껍질의 최소 캘리퍼 폭,
    #   RectL·RectW = 넓이 최소 회전 사각형의 두 변, Solidity = 면적 / 볼록껍질 넓이.
    mask = SHAPES[name]
    expected = brute_force(mask, cache_key=name)
    got = measure_one(api, mask)
    compare(got, expected, ("Area", "X", "Y", "Feret", "MinFeret", "RectL", "RectW", "Solidity"))


def test_한_영상의_여러_물체를_따로_잰_것과_같다(api):
    """외접 상자가 겹치는 물체, 고리 구멍 안의 물체가 있어도 물체마다 따로 재야 합니다."""
    # 출처 (가) 픽셀 수, (나) 물체 하나씩 떼어 무식한 방법으로 계산.
    shape = (420, 700)
    parts = [
        synth.ellipse_mask(shape, 110.0, 170.0, 120.0, 30.0, 45.0),      # 비스듬한 타원
        synth.ellipse_mask(shape, 170.0, 110.0, 120.0, 30.0, 45.0),      # 외접 상자가 겹치는 이웃(나란히 놓임)
        synth.ring_mask(shape, 500.0, 210.0, 180.0, 160.0, 120.0, 100.0),  # 고리
        synth.ellipse_mask(shape, 500.0, 210.0, 60.0, 35.0, 20.0),       # 고리 구멍 안의 낟알
    ]
    mask = np.zeros(shape, dtype=bool)
    for p in parts:
        assert not (mask & ndimage.binary_dilation(p, structure=np.ones((3, 3)))).any(), "생성기 오류: 물체가 닿았습니다."
        mask |= p
    out = api.measure_objects(mask)
    assert len(out) == len(parts)
    for p in parts:
        expected = brute_force(p)
        # 반환 순서는 명세에 없으므로 무게중심이 1 px 안에 있는 결과와 짝을 짓습니다. 고리와 그 안의
        # 낟알은 무게중심이 같으므로, 후보가 여럿이면 면적이 가장 가까운 것을 고릅니다.
        near = [o for o in out if math.hypot(o["X"] - expected["X"], o["Y"] - expected["Y"]) < 1.0]
        assert near, "무게중심 (%.1f, %.1f) 근처의 물체가 결과에 없습니다." % (expected["X"], expected["Y"])
        got = min(near, key=lambda o: abs(o["Area"] - expected["Area"]))
        compare(got, expected, ("Area", "X", "Y", "Feret", "MinFeret", "RectL", "RectW", "Solidity"))


# ---------------------------------------------------------------------------
# 닫힌 식이 있는 경우: 축에 나란한 직사각형, 1×1, 2×2
# ---------------------------------------------------------------------------

def rect_closed_form(w, h, x0, y0):
    """축에 나란한 w × h 직사각형(w ≥ h ≥ 2)의 ImageJ 정의값을 손으로 유도한 식입니다.

    - 둘레: 픽셀 모서리를 따라간 길이 2(w + h) 에서 모서리 4개마다 (2 − √2) 를 뺍니다.
    - 타원: 2차 중심모멘트는 (w² − 1)/12 + 1/12 = w²/12, h²/12 이므로 축의 비가 w : h 이고,
      넓이 π·(Major/2)·(Minor/2) = w·h 에서 Major = 2w/√π, Minor = 2h/√π 입니다.
    - Feret: 대각선 √(w² + h²). MinFeret: 짧은 변 h. 넓이 최소 사각형: 자기 자신(w, h).
    """
    area = float(w * h)
    perim = 2.0 * (w + h) - 4.0 * (2.0 - math.sqrt(2.0))
    major = 2.0 * w / math.sqrt(math.pi)
    minor = 2.0 * h / math.sqrt(math.pi)
    return {
        "Area": area,
        "Perim.": perim,
        "Major": major,
        "Minor": minor,
        "Feret": math.hypot(w, h),
        "MinFeret": float(h),
        "Circ.": min(1.0, 4.0 * math.pi * area / perim ** 2),
        "AR": major / minor,
        "Round": 4.0 * area / (math.pi * major ** 2),
        "Solidity": 1.0,
        "X": x0 + w / 2.0,
        "Y": y0 + h / 2.0,
        "RectL": float(w),
        "RectW": float(h),
    }


def test_직사각형_400x150_닫힌_식(api):
    # 출처 (나): rect_closed_form 의 손유도. (다): SPEC 4.1 의 장폭비_타원 2.667, 타원 장축 451.3.
    expected = rect_closed_form(synth.RECT_W, synth.RECT_H, synth.RECT_X0, synth.RECT_Y0)
    # 손계산 확인: 둘레 1100 − 4(2 − √2) = 1097.657, Major = 800/√π = 451.352, Minor = 300/√π = 169.257
    assert expected["Perim."] == pytest.approx(1097.6569, abs=1e-4)
    assert expected["Major"] == pytest.approx(451.3517, abs=1e-4)
    assert expected["Minor"] == pytest.approx(169.2569, abs=1e-4)
    assert expected["Feret"] == pytest.approx(427.2002, abs=1e-4)
    assert expected["AR"] == pytest.approx(2.667, abs=5e-4)          # SPEC 4.1
    assert expected["Major"] == pytest.approx(451.3, abs=0.1)        # SPEC 4.1
    got = measure_one(api, synth.rect_400x150())
    compare(got, expected, KEYS)


@pytest.mark.parametrize("side", [1, 2])
def test_정사각형_1x1_과_2x2_닫힌_식(api, side):
    # 출처 (나) 손유도:
    #   1×1: 둘레 4 − 2(2 − √2) = 2√2 (길이 1인 변이 이어지면 모서리를 하나 걸러 세므로 2개),
    #        Major = Minor = 2/√π, Feret = √2, MinFeret = 1, 원형도 4π/8 > 1 → 1
    #   2×2: 둘레 8 − 4(2 − √2) = 4√2, Major = Minor = 4/√π, Feret = 2√2, MinFeret = 2,
    #        원형도 16π/32 > 1 → 1
    m = np.zeros((7, 8), dtype=bool)
    m[3:3 + side, 4:4 + side] = True
    n_corners = 2 if side == 1 else 4
    d = 2.0 * math.sqrt(side * side / math.pi)
    expected = {
        "Area": float(side * side),
        "Perim.": 4.0 * side - n_corners * (2.0 - math.sqrt(2.0)),
        "Major": d,
        "Minor": d,
        "Feret": side * math.sqrt(2.0),
        "MinFeret": float(side),
        "Circ.": 1.0,
        "AR": 1.0,
        "Round": 1.0,
        "Solidity": 1.0,
        "X": 4.0 + side / 2.0,
        "Y": 3.0 + side / 2.0,
        "RectL": float(side),
        "RectW": float(side),
    }
    assert expected["Perim."] == pytest.approx(side * 2.0 * math.sqrt(2.0))
    got = measure_one(api, m)
    compare(got, expected, KEYS)


# ---------------------------------------------------------------------------
# SPEC 4.1: 정의별 차이
# ---------------------------------------------------------------------------

def test_정의별_차이_직사각형(api):
    # 출처 (나) 손유도, (다) SPEC 4.1 의 장폭비_타원 2.667.
    #   타원 장폭비 = (800/√π)/(300/√π) = 2.667
    #   Feret 장폭비 = √(400² + 150²)/150 = 2.848 (축에 나란할 때. SPEC 의 2.824 는 묶음의
    #   기준 이미지 값이고 그 이미지는 올라오지 않아 쓸 수 없습니다. README 참고)
    #   사각형 장폭비 = 400/150 = 2.667
    got = measure_one(api, synth.rect_400x150())
    ar_ellipse = got["Major"] / got["Minor"]
    ar_feret = got["Feret"] / got["MinFeret"]
    ar_rect = got["RectL"] / got["RectW"]
    assert ar_ellipse == pytest.approx(400.0 / 150.0, rel=REL)
    assert ar_ellipse == pytest.approx(2.667, abs=5e-4)
    assert got["AR"] == pytest.approx(ar_ellipse, rel=REL)
    assert ar_feret == pytest.approx(math.hypot(400.0, 150.0) / 150.0, rel=REL)
    assert ar_rect == pytest.approx(400.0 / 150.0, rel=REL)
    # 정의가 다르면 값이 다릅니다: Feret 장폭비가 타원 장폭비보다 6.8 % 큽니다.
    assert ar_feret > ar_ellipse * 1.05
    # 길이도 정의마다 다릅니다: 타원 장축 451.35 > Feret 427.20 > 사각형 긴 변 400.
    assert got["Major"] > got["Feret"] > got["RectL"]


def test_SPEC_4_1_직사각형_인용값_기울기_20도_가정(api):
    """SPEC 4.1: 400 × 150 직사각형에서 타원 장축 451.3, Feret 427.1, 사각형 긴 변 401.3,
    장폭비는 차례로 2.667, 2.824, 2.652 (ImageJ 1.54u 값).

    [가정] 이 숫자는 축에 나란한 직사각형에서는 나오지 않습니다. 기울기를 바꿔 가며 무식한 방법으로
    계산했을 때 약 20도에서 인용값이 나와서 '20도 기울임, 픽셀 중심 규칙'으로 가정했습니다.
    묶음의 기준 이미지와 래스터가 똑같지는 않을 것이므로 허용오차를 인용값의 마지막 자리보다
    넉넉히(길이 ±0.15, 비 ±0.002) 잡았습니다.
    """
    # 출처 (다): SPEC 4.1 의 숫자.
    mask = synth.rect_400x150_tilted20()
    # 가정이 맞는지 먼저 무식한 방법으로 확인합니다(plantimg 와 무관).
    b = brute_force(mask, cache_key="직사각형_20도")
    assert b["Feret"] == pytest.approx(427.1, abs=0.15)
    assert b["RectL"] == pytest.approx(401.3, abs=0.15)
    assert b["Feret"] / b["MinFeret"] == pytest.approx(2.824, abs=0.002)
    assert b["RectL"] / b["RectW"] == pytest.approx(2.652, abs=0.002)
    got = measure_one(api, mask)
    assert got["Major"] == pytest.approx(451.3, abs=0.15)
    assert got["Feret"] == pytest.approx(427.1, abs=0.15)
    assert got["RectL"] == pytest.approx(401.3, abs=0.15)
    assert got["AR"] == pytest.approx(2.667, abs=0.002)
    assert got["Major"] / got["Minor"] == pytest.approx(2.667, abs=0.002)
    assert got["Feret"] / got["MinFeret"] == pytest.approx(2.824, abs=0.002)
    assert got["RectL"] / got["RectW"] == pytest.approx(2.652, abs=0.002)


def test_정의별_차이_고리(api):
    # 출처 (가) 픽셀 수, (나) 무식한 방법, (다) SPEC 4.1 '타원 장축은 구멍을 뺀 넓이에 맞춰지므로
    # 바깥지름보다 훨씬 작다(F09: 바깥 600 에서 468.3), Feret 은 바깥지름과 같다(600.9)'.
    ring = synth.ring_big()
    n_ring = int(ring.sum())
    outer = 2.0 * synth.RING_OUT[0]                     # 바깥지름 600
    got = measure_one(api, ring)
    expected = brute_force(ring, cache_key="고리")
    # 면적은 구멍을 뺀 픽셀 수입니다.
    assert got["Area"] == pytest.approx(n_ring, rel=1e-9)
    # 타원은 넓이가 '구멍을 뺀' 픽셀 수와 같아야 합니다: π/4 · Major · Minor = Area.
    assert math.pi / 4.0 * got["Major"] * got["Minor"] == pytest.approx(n_ring, rel=REL)
    # 그래서 장축이 바깥지름보다 훨씬 작습니다(이 고리는 넓이가 바깥 타원의 60 % 입니다).
    assert got["Major"] < 0.85 * outer
    # Feret 은 바깥 윤곽으로 정해지므로 바깥지름과 같습니다(픽셀 모서리 때문에 1 px 안쪽으로 큼).
    assert got["Feret"] == pytest.approx(expected["Feret"], rel=REL)
    assert expected["Feret"] == pytest.approx(600.9, abs=0.06)   # 무식한 값 600.85 가 SPEC 의 600.9 와 맞습니다
    assert outer <= got["Feret"] <= outer + 1.5
    assert got["Feret"] > 1.15 * got["Major"]


def test_고리의_윤곽_항목은_구멍을_메운_것과_같다(api):
    # 출처 (다) SPEC 4장: 둘레는 '바깥 윤곽'의 길이, Feret·MinFeret·RectL·RectW 는 바깥 윤곽의
    # 볼록껍질에서 구합니다. 구멍이 있든 없든 바깥 윤곽은 같으므로 이 항목들은 같아야 합니다
    # (SPEC 4.2: 안쪽 구멍의 경계까지 더하면 둘레가 62 % 틀립니다).
    ring = measure_one(api, synth.ring_big())
    filled = measure_one(api, synth.ring_big_filled())
    compare(ring, filled, ("Perim.", "Feret", "MinFeret", "RectL", "RectW"), rel=1e-9)
    # (가) 면적은 구멍만큼 다릅니다.
    n_hole = int(synth.ring_big_filled().sum()) - int(synth.ring_big().sum())
    assert filled["Area"] - ring["Area"] == pytest.approx(n_hole, rel=1e-9)
    # 충실도의 분자는 구멍을 뺀 면적이므로 그 비율만큼 작아집니다.
    assert ring["Solidity"] / filled["Solidity"] == pytest.approx(ring["Area"] / filled["Area"], rel=REL)


# ---------------------------------------------------------------------------
# SPEC 4.3 인용값(별도 테스트)
# ---------------------------------------------------------------------------

def test_SPEC_4_3_타원_600x200_의_둘레와_원형도(api):
    """SPEC 4.3: 장·단축 600 × 200 타원의 ImageJ 둘레 1402.6, 원형도 0.602.

    [가정] 타원의 방향과 래스터 규칙은 명세에 없습니다. '축에 나란함, 중심이 픽셀 모서리(정수 좌표),
    픽셀 중심 규칙'으로 가정했습니다. 그래서 허용오차를 0.3 % 로 넉넉히 잡았습니다.
    """
    # 출처 (다): SPEC 4.3 의 숫자.
    got = measure_one(api, synth.ellipse_600x200())
    assert got["Perim."] == pytest.approx(1402.6, rel=3e-3)
    assert got["Circ."] == pytest.approx(0.602, rel=3e-3)
    # SPEC 4.3: 이론 둘레 1336.5 보다 약 5 % 길고, 원형도는 이론 0.663 보다 낮습니다.
    assert 1.03 < got["Perim."] / 1336.5 < 1.07
    assert got["Circ."] < 0.663 - 0.03


# ---------------------------------------------------------------------------
# 단위 환산(SPEC 4.4, 10장)
# ---------------------------------------------------------------------------

def test_단위_환산_600dpi_직사각형(api):
    # 출처 (다) SPEC 10장: mm/px = 25.4 / dpi, 600 dpi 면 0.04233. SPEC 4.4: 길이 × s, 면적 × s².
    # (나) 직사각형의 닫힌 식.
    s = MM_PER_PX_600DPI
    assert round(s, 5) == 0.04233
    px = rect_closed_form(synth.RECT_W, synth.RECT_H, synth.RECT_X0, synth.RECT_Y0)
    expected = {k: px[k] * s for k in LENGTH_KEYS}
    expected["Area"] = px["Area"] * s * s
    expected.update({k: px[k] for k in RATIO_KEYS})
    # 손계산 확인: 400 px = 16.933 mm, 150 px = 6.35 mm, 60000 px² × (25.4/600)² = 107.527 mm²
    assert expected["RectL"] == pytest.approx(16.9333, abs=1e-4)
    assert expected["MinFeret"] == pytest.approx(6.35, abs=1e-9)
    assert expected["Area"] == pytest.approx(107.5267, abs=1e-4)
    got = measure_one(api, synth.rect_400x150(), mm_per_px=s)
    compare(got, expected, ("Area",) + LENGTH_KEYS + RATIO_KEYS)
    # X, Y 가 px 인지 mm 인지는 명세에 없어서 확인하지 않습니다(README 의 '가정' 참고).


def test_단위_환산은_길이_s배_면적_s제곱배_비율_그대로(api):
    # 출처 (다) SPEC 4.4, (나) 무식한 방법의 px 값 × s.
    s = MM_PER_PX_600DPI
    mask = SHAPES["타원_73도"]
    px = measure_one(api, mask)
    mm = measure_one(api, mask, mm_per_px=s)
    expected = {k: px[k] * s for k in LENGTH_KEYS}
    expected["Area"] = px["Area"] * s * s
    expected.update({k: px[k] for k in RATIO_KEYS})
    compare(mm, expected, ("Area",) + LENGTH_KEYS + RATIO_KEYS, rel=1e-9)
    b = brute_force(mask, cache_key="타원_73도")
    direct = {"Area": b["Area"] * s * s, "Feret": b["Feret"] * s, "MinFeret": b["MinFeret"] * s,
              "RectL": b["RectL"] * s, "RectW": b["RectW"] * s, "Solidity": b["Solidity"]}
    compare(mm, direct, tuple(direct))


def test_축척이_없으면_px_단위(api):
    # 출처 (다) SPEC 10장: 축척이 없으면 px 단위. mm_per_px=1.0 과 같아야 합니다.
    mask = SHAPES["타원_30도"]
    a = measure_one(api, mask)
    b = measure_one(api, mask, mm_per_px=1.0)
    compare(b, a, KEYS, rel=1e-12)


# ---------------------------------------------------------------------------
# 항등 관계(SPEC 4장의 정의식)
# ---------------------------------------------------------------------------

IDENTITY_MASKS = dict(SHAPES)
IDENTITY_MASKS["직사각형_400x150"] = synth.rect_400x150()
IDENTITY_MASKS["타원_600x200"] = synth.ellipse_600x200()


@pytest.mark.parametrize("name", list(IDENTITY_MASKS))
def test_항등_관계(api, name):
    # 출처 (다) SPEC 4장의 정의식:
    #   Circ. = 4π·Area/Perim.² (1 을 넘으면 1), AR = Major/Minor, Round = 4·Area/(π·Major²),
    #   타원의 넓이 = 물체 픽셀 수 → π/4·Major·Minor = Area.
    g = measure_one(api, IDENTITY_MASKS[name])
    n = int(IDENTITY_MASKS[name].sum())
    assert g["Area"] == pytest.approx(n, rel=1e-9)
    expected = {
        "Circ.": min(1.0, 4.0 * math.pi * g["Area"] / g["Perim."] ** 2),
        "AR": g["Major"] / g["Minor"],
        "Round": 4.0 * g["Area"] / (math.pi * g["Major"] ** 2),
    }
    compare(g, expected, tuple(expected))
    assert math.pi / 4.0 * g["Major"] * g["Minor"] == pytest.approx(n, rel=REL)
    assert g["Major"] >= g["Minor"] > 0
    assert g["Feret"] >= g["MinFeret"] > 0
    assert g["RectL"] >= g["RectW"] > 0
    assert 0 < g["Circ."] <= 1.0
    assert 0 < g["Solidity"] <= 1.0 + 1e-12
    assert 0 < g["Round"] <= 1.0 + 1e-9
    # 기하학적으로 늘 성립하는 순서: MinFeret ≤ RectW (사각형의 짧은 변도 캘리퍼 폭의 하나),
    # RectL ≤ Feret (사각형의 긴 변은 어떤 방향의 캘리퍼 폭이므로 최대 폭을 넘지 못함).
    # (32비트 실수로 계산하는 구현을 생각해 허용오차만큼 여유를 둡니다.)
    assert g["MinFeret"] <= g["RectW"] * (1 + REL)
    assert g["RectL"] <= g["Feret"] * (1 + REL)


def test_원형도는_1을_넘지_않는다(api):
    # 출처 (나): 3 × 3 정사각형은 둘레 12 − 4(2 − √2) = 9.657, 4π·9/9.657² = 1.213 → 1 로 자릅니다.
    m = np.zeros((9, 9), dtype=bool)
    m[3:6, 3:6] = True
    g = measure_one(api, m)
    assert g["Perim."] == pytest.approx(12.0 - 4.0 * (2.0 - math.sqrt(2.0)), rel=REL)
    assert g["Circ."] == pytest.approx(1.0, abs=1e-12)
