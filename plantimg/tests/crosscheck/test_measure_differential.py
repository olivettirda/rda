"""plantimg.api.measure_objects 와 두 번째 이식본(ij_port_reference)의 차분 시험입니다.

무작위 마스크를 만들어 두 구현의 물체 수, 순서, ImageJ 키 20개를 모두 비교합니다.
허용오차는 상대오차 1e-9, 각도(Angle, FeretAngle)는 절대 1e-7 도입니다.
여기서는 고정 시드로 300개만 돌립니다(5초 이내). 크게 돌리려면
`python tools/crosscheck_measure.py 3000` 을 쓰십시오.

마스크 생성기(make_mask)와 비교 함수(compare_rows)는 tools/crosscheck_measure.py 도 가져다 씁니다.
"""

import math

import numpy as np
import pytest

from plantimg import api
from tests.crosscheck.ij_port_reference import IJ_KEYS, analyze_particles

REL_TOL = 1e-9
ANGLE_TOL = 1e-7
ANGLE_KEYS = ("Angle", "FeretAngle")

# 마스크 종류입니다. 이름마다 make_mask 안에 만드는 갈래가 있습니다.
KINDS = (
    "noise",       # 밀도가 다양한 무작위 점
    "blobs",       # 뭉친 덩어리(구멍이 저절로 생깁니다)
    "holes",       # 구멍이 있는 물체와 구멍 속 물체(겹겹이)
    "lines",       # 1픽셀 폭 가로·세로·비스듬한 선, 무작위 걸음
    "diag",        # 모서리로만 이어진 대각선 사슬, 계단, 바둑판
    "border",      # 영상 테두리에 닿은 물체
    "tiny",        # 한 픽셀·한 줄 물체, 한 줄짜리 영상
    "big",         # 큰 덩어리 하나(타원, 기울인 직사각형)
    "concave",     # 오목한 모양(L, C, 십자, 초승달, 별)
    "symmetric",   # x·y 를 바꿔도 같은 모양(타원 각도가 45도·135도가 되는 경우)
    "full",        # 전체가 물체이거나 전체가 배경
)

# 축척 후보입니다. None 은 픽셀 단위입니다.
MM_CHOICES = (None, None, 0.1, 0.0423, 25.4 / 600.0, 3.0)


def _disc(shape, cy, cx, ry, rx, angle_deg=0.0):
    """기울인 타원 안쪽이 참인 배열을 돌려줍니다(픽셀 중심 기준)."""
    h, w = shape
    yy, xx = np.mgrid[0:h, 0:w]
    t = math.radians(angle_deg)
    dx = xx + 0.5 - cx
    dy = yy + 0.5 - cy
    u = dx * math.cos(t) + dy * math.sin(t)
    v = -dx * math.sin(t) + dy * math.cos(t)
    return (u / max(rx, 1e-9)) ** 2 + (v / max(ry, 1e-9)) ** 2 <= 1.0


def _rot_rect(shape, cy, cx, half_len, half_wid, angle_deg):
    """기울인 직사각형 안쪽이 참인 배열을 돌려줍니다."""
    h, w = shape
    yy, xx = np.mgrid[0:h, 0:w]
    t = math.radians(angle_deg)
    dx = xx + 0.5 - cx
    dy = yy + 0.5 - cy
    u = dx * math.cos(t) + dy * math.sin(t)
    v = -dx * math.sin(t) + dy * math.cos(t)
    return (np.abs(u) <= half_len) & (np.abs(v) <= half_wid)


def _smooth(field, times):
    """3×3 평균을 여러 번 겁니다(가장자리는 반대편과 이어집니다)."""
    f = field
    for _ in range(times):
        acc = np.zeros_like(f)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                acc += np.roll(np.roll(f, dy, axis=0), dx, axis=1)
        f = acc / 9.0
    return f


def make_mask(rng, kind, max_side):
    """종류(kind)에 맞는 무작위 이진 마스크(bool 2차원 배열)를 만듭니다.

    rng 는 numpy.random.Generator, max_side 는 한 변의 최대 길이입니다.
    """
    lo = 1 if kind in ("noise", "tiny", "full") else min(6, max_side)
    h = int(rng.integers(lo, max_side + 1))
    w = int(rng.integers(lo, max_side + 1))
    m = np.zeros((h, w), dtype=bool)

    if kind == "noise":
        density = float(rng.choice([0.03, 0.1, 0.2, 0.35, 0.5, 0.65, 0.8, 0.95]))
        m = rng.random((h, w)) < density

    elif kind == "blobs":
        f = _smooth(rng.random((h, w)), int(rng.integers(1, 4)))
        q = float(rng.choice([0.3, 0.45, 0.55, 0.7]))
        m = f > np.quantile(f, q)

    elif kind == "holes":
        for _ in range(int(rng.integers(1, 4))):
            cy = rng.uniform(0, h)
            cx = rng.uniform(0, w)
            r = rng.uniform(2, max(3.0, min(h, w) / 2.0))
            ang = rng.uniform(0, 180)
            ratio = rng.uniform(0.5, 1.0)
            level = 0
            # 바깥에서 안쪽으로 물체·구멍을 번갈아 넣어 구멍 속 물체를 만듭니다.
            while r > 0.4 and level < 6:
                m[_disc((h, w), cy, cx, r * ratio, r, ang)] = (level % 2 == 0)
                r -= rng.uniform(0.8, 2.5)
                level += 1
        if rng.random() < 0.5:
            m ^= rng.random((h, w)) < 0.03

    elif kind == "lines":
        for _ in range(int(rng.integers(1, 6))):
            c = int(rng.integers(0, 4))
            if c == 0:      # 가로선
                y = int(rng.integers(0, h))
                x0, x1 = sorted(int(v) for v in rng.integers(0, w, 2))
                m[y, x0:x1 + 1] = True
            elif c == 1:    # 세로선
                x = int(rng.integers(0, w))
                y0, y1 = sorted(int(v) for v in rng.integers(0, h, 2))
                m[y0:y1 + 1, x] = True
            elif c == 2:    # 비스듬한 선(브레젠험과 비슷하게)
                y0, y1 = (int(v) for v in rng.integers(0, h, 2))
                x0, x1 = (int(v) for v in rng.integers(0, w, 2))
                n = max(abs(y1 - y0), abs(x1 - x0)) + 1
                ys = np.rint(np.linspace(y0, y1, n)).astype(int)
                xs = np.rint(np.linspace(x0, x1, n)).astype(int)
                m[ys, xs] = True
            else:           # 8방향 무작위 걸음
                y = int(rng.integers(0, h))
                x = int(rng.integers(0, w))
                for _s in range(int(rng.integers(1, 3 * max_side))):
                    m[y, x] = True
                    y = min(h - 1, max(0, y + int(rng.integers(-1, 2))))
                    x = min(w - 1, max(0, x + int(rng.integers(-1, 2))))

    elif kind == "diag":
        c = int(rng.integers(0, 4))
        if c == 0:          # 바둑판
            yy, xx = np.mgrid[0:h, 0:w]
            m = ((yy + xx) % 2 == int(rng.integers(0, 2)))
            if rng.random() < 0.5:
                m &= rng.random((h, w)) < 0.8
        elif c == 1:        # 대각선 사슬 여러 개
            for _ in range(int(rng.integers(1, 5))):
                y = int(rng.integers(0, h))
                x = int(rng.integers(0, w))
                sy = int(rng.choice([-1, 1]))
                sx = int(rng.choice([-1, 1]))
                for _s in range(int(rng.integers(1, max_side + 1))):
                    if 0 <= y < h and 0 <= x < w:
                        m[y, x] = True
                    y += sy
                    x += sx
        elif c == 2:        # 계단
            step_x = int(rng.integers(1, 4))
            step_y = int(rng.integers(1, 4))
            y = 0
            x = 0
            while y < h and x < w:
                m[y:y + step_y, x:x + step_x] = True
                if rng.random() < 0.5:
                    y += step_y
                    x += step_x
                else:
                    y += step_y
                    x += max(1, step_x - 1)
        else:               # 지그재그
            x = int(rng.integers(0, w))
            for y in range(h):
                m[y, x] = True
                x = min(w - 1, max(0, x + int(rng.choice([-1, 1]))))

    elif kind == "border":
        c = int(rng.integers(0, 4))
        if c == 0:          # 테두리 띠(가운데가 구멍)
            t = int(rng.integers(1, 3))
            m[:t, :] = True
            m[-t:, :] = True
            m[:, :t] = True
            m[:, -t:] = True
            if h > 6 and w > 6 and rng.random() < 0.7:
                m[h // 2 - 1:h // 2 + 1, w // 2 - 1:w // 2 + 1] = True
        elif c == 1:        # 네 모서리와 가장자리의 조각
            for _ in range(int(rng.integers(1, 7))):
                a = int(rng.integers(1, max(2, h // 2)))
                b = int(rng.integers(1, max(2, w // 2)))
                side = int(rng.integers(0, 4))
                if side == 0:
                    m[:a, :b] = True
                elif side == 1:
                    m[:a, -b:] = True
                elif side == 2:
                    m[-a:, :b] = True
                else:
                    m[-a:, -b:] = True
        elif c == 2:        # 영상 밖으로 삐져나간 타원
            for _ in range(int(rng.integers(1, 4))):
                cy = float(rng.choice([0.0, float(h), rng.uniform(0, h)]))
                cx = float(rng.choice([0.0, float(w), rng.uniform(0, w)]))
                m |= _disc((h, w), cy, cx, rng.uniform(1, h), rng.uniform(1, w), rng.uniform(0, 180))
        else:               # 가장자리 한 줄
            if rng.random() < 0.5:
                m[int(rng.choice([0, h - 1])), :] = True
            if rng.random() < 0.5:
                m[:, int(rng.choice([0, w - 1]))] = True
            m |= rng.random((h, w)) < 0.05

    elif kind == "tiny":
        c = int(rng.integers(0, 3))
        if c == 0:          # 따로 떨어진 한 픽셀·한 줄 물체
            for _ in range(int(rng.integers(1, 8))):
                y = int(rng.integers(0, h))
                x = int(rng.integers(0, w))
                n = int(rng.integers(1, max(2, max_side // 2)))
                if rng.random() < 0.5:
                    m[y, x:x + n] = True
                else:
                    m[y:y + n, x] = True
        elif c == 1:        # 한 줄짜리 영상
            if rng.random() < 0.5:
                m = rng.random((1, w)) < rng.uniform(0.2, 1.0)
            else:
                m = rng.random((h, 1)) < rng.uniform(0.2, 1.0)
        else:               # 2×N, N×2 덩어리와 한 픽셀
            for _ in range(int(rng.integers(1, 6))):
                y = int(rng.integers(0, h))
                x = int(rng.integers(0, w))
                a = int(rng.integers(1, 3))
                b = int(rng.integers(1, max(2, max_side // 2)))
                if rng.random() < 0.5:
                    a, b = b, a
                m[y:y + a, x:x + b] = True

    elif kind == "big":
        cy = h / 2.0 + rng.uniform(-1, 1)
        cx = w / 2.0 + rng.uniform(-1, 1)
        a = rng.uniform(1, max(1.5, w / 2.0))
        b = rng.uniform(1, max(1.5, h / 2.0))
        ang = float(rng.choice([0.0, 45.0, 90.0, 135.0, rng.uniform(0, 180)]))
        if rng.random() < 0.5:
            m = _disc((h, w), cy, cx, b, a, ang)
        else:
            m = _rot_rect((h, w), cy, cx, a, b, ang)

    elif kind == "concave":
        c = int(rng.integers(0, 5))
        cy = h / 2.0
        cx = w / 2.0
        r = max(2.0, min(h, w) / 2.0 - 1)
        if c == 0:          # L
            t = int(rng.integers(1, max(2, min(h, w) // 2)))
            m[:, :t] = True
            m[-t:, :] = True
        elif c == 1:        # C (한쪽이 트인 고리)
            m = _disc((h, w), cy, cx, r, r) & ~_disc((h, w), cy, cx, r * 0.55, r * 0.55)
            m[int(cy) - 1:int(cy) + 1, int(cx):] = False
        elif c == 2:        # 십자
            t = int(rng.integers(1, max(2, min(h, w) // 3)))
            m[h // 2 - t:h // 2 + t, :] = True
            m[:, w // 2 - t:w // 2 + t] = True
        elif c == 3:        # 초승달
            m = _disc((h, w), cy, cx, r, r) & ~_disc((h, w), cy, cx + r * 0.5, r * 0.9, r * 0.9)
        else:               # 별(각도마다 반지름이 바뀝니다)
            yy, xx = np.mgrid[0:h, 0:w]
            dy = yy + 0.5 - cy
            dx = xx + 0.5 - cx
            th = np.arctan2(dy, dx)
            k = int(rng.integers(3, 8))
            rad = r * (0.55 + 0.45 * np.cos(k * th + rng.uniform(0, math.pi)))
            m = np.hypot(dx, dy) <= rad
        if rng.random() < 0.3:
            m = np.rot90(m, int(rng.integers(0, 4))).copy()

    elif kind == "symmetric":
        n = min(h, w)
        base = make_mask(rng, str(rng.choice(["noise", "blobs", "big", "concave", "lines"])), n)
        n = min(base.shape)
        base = base[:n, :n]
        c = int(rng.integers(0, 4))
        if c == 0:          # 주대각선 대칭
            m = base | base.T
        elif c == 1:        # 반대각선 대칭
            m = base | np.rot90(base, 2).T
        elif c == 2:        # 90도 회전 대칭(네 방향)
            m = base | np.rot90(base, 1) | np.rot90(base, 2) | np.rot90(base, 3)
        else:               # 좌우·상하 대칭
            m = base | base[::-1, :] | base[:, ::-1] | base[::-1, ::-1]

    elif kind == "full":
        if rng.random() < 0.7:
            m[:] = True
            if rng.random() < 0.3 and h > 2 and w > 2:
                m[int(rng.integers(0, h)), int(rng.integers(0, w))] = False

    else:
        raise ValueError("모르는 마스크 종류입니다: %s" % kind)

    return np.ascontiguousarray(m, dtype=bool)


def _close(a, b, key):
    """두 값이 허용오차 안에서 같은지 봅니다."""
    a = float(a)
    b = float(b)
    if math.isnan(a) or math.isnan(b):
        return math.isnan(a) and math.isnan(b)
    if math.isinf(a) or math.isinf(b):
        return a == b
    if key in ANGLE_KEYS:
        return abs(a - b) <= ANGLE_TOL
    return abs(a - b) <= REL_TOL * max(abs(a), abs(b))


def compare_rows(got, ref, keys=IJ_KEYS):
    """두 결과 목록을 비교해 다른 점을 (물체 번호, 키, plantimg 값, 이식본 값) 목록으로 돌려줍니다.

    물체 수가 다르면 (-1, 'count', len(got), len(ref)) 하나만 돌려줍니다.
    순서가 다르면 BX·BY·X·Y 가 어긋나므로 따로 맞춰 보지 않고 그대로 비교합니다.
    """
    if len(got) != len(ref):
        return [(-1, "count", len(got), len(ref))]
    diffs = []
    for i, (g, r) in enumerate(zip(got, ref)):
        for key in keys:
            if key not in g:
                diffs.append((i, key, None, r[key]))
            elif not _close(g[key], r[key], key):
                diffs.append((i, key, float(g[key]), float(r[key])))
    return diffs


def diff_mask(mask, mm_per_px=None):
    """마스크 하나를 두 구현으로 재고 다른 점 목록을 돌려줍니다."""
    got = api.measure_objects(mask, mm_per_px=mm_per_px)
    ref = analyze_particles(mask.tolist(), pixel_size=1.0 if mm_per_px is None else mm_per_px)
    return compare_rows(got, ref), len(ref)


def mask_to_text(mask):
    """마스크를 '#' 과 '.' 으로 적습니다(재현용)."""
    return "\n".join("".join("#" if v else "." for v in row) for row in np.asarray(mask))


def test_differential_fixed_seed():
    """고정 시드 300개에서 plantimg 와 두 번째 이식본이 모두 같은지 봅니다."""
    rng = np.random.default_rng(20261207)
    n_objects = 0
    failures = []
    for i in range(300):
        kind = KINDS[i % len(KINDS)]
        mask = make_mask(rng, kind, 22)
        mm = MM_CHOICES[int(rng.integers(0, len(MM_CHOICES)))]
        diffs, n = diff_mask(mask, mm)
        n_objects += n
        if diffs:
            failures.append((i, kind, mm, diffs[:4], mask_to_text(mask)))
    assert n_objects > 500, "마스크 생성기가 물체를 너무 적게 만들었습니다"
    assert not failures, "두 구현이 다릅니다(%d건). 첫 사례: %r" % (len(failures), failures[0])


# 아래는 자바 소스를 읽어 손으로 확인한 값입니다(계산 과정은 README.md).
_S2 = math.sqrt(2.0)


@pytest.mark.parametrize(
    "rows, expected",
    [
        # 한 픽셀: 윤곽 길이 4, 모서리 2번 셈 -> 4 - 2(2 - sqrt2)
        (["#"], {"Area": 1.0, "Perim.": 4 - 2 * (2 - _S2), "Major": 2 / 1.772453851, "Minor": 2 / 1.772453851, "Angle": 0.0}),
        # 가로 한 줄 5픽셀: 모서리 3번 셈, 마스크 없음 갈래(Major = 2*5/sqrtPi, Angle 0)
        (["#####"], {"Area": 5.0, "Perim.": 12 - 3 * (2 - _S2), "Major": 10 / 1.772453851, "Minor": 2 / 1.772453851, "Angle": 0.0}),
        # 세로 한 줄 5픽셀: 모서리 2번 셈(가로와 다릅니다), Angle 90
        (["#", "#", "#", "#", "#"], {"Area": 5.0, "Perim.": 12 - 2 * (2 - _S2), "Major": 10 / 1.772453851, "Minor": 2 / 1.772453851, "Angle": 90.0}),
        # 2×2: 윤곽 길이 8, 모서리 4번 셈
        (["##", "##"], {"Area": 4.0, "Perim.": 8 - 4 * (2 - _S2), "Angle": 0.0, "Solidity": 1.0}),
    ],
)
def test_port_hand_checked_values(rows, expected):
    """이식본 자체가 자바 소스에서 손으로 따라간 값과 같은지 봅니다."""
    mask = [[c == "#" for c in row] for row in rows]
    out = analyze_particles(mask)
    assert len(out) == 1
    for key, value in expected.items():
        assert out[0][key] == pytest.approx(value, rel=1e-12, abs=1e-12), key


def test_port_order_and_hole_object():
    """구멍 속 물체는 바깥 물체 다음에, 훑는 순서대로 나오고 넓이에서 구멍은 빠집니다."""
    rows = [
        "#####",
        "#...#",
        "#.#.#",
        "#...#",
        "#####",
    ]
    mask = [[c == "#" for c in row] for row in rows]
    out = analyze_particles(mask)
    assert [o["Area"] for o in out] == [16.0, 1.0]
    assert (out[1]["BX"], out[1]["BY"]) == (2.0, 2.0)
    assert out[0]["Solidity"] == pytest.approx(16.0 / 25.0)


# ---------------------------------------------------------------------------
# ImageJ 소스의 수치 처리 때문에 '정의대로의 값'과 달라지는 경계 사례입니다.
# 여기서는 plantimg 가 두 번째 이식본(자바 소스 직역)과 같은지만 봅니다.
# ---------------------------------------------------------------------------

def _rows_to_mask(rows):
    return np.array([[c == "#" for c in row] for row in rows], dtype=bool)


def _clean_major(mask):
    """정의 그대로(2차 중심모멘트 + 1/12, 넓이 맞춤)의 장축입니다. ImageJ 의 수치 처리는 흉내 내지 않습니다."""
    ys, xs = np.nonzero(mask)
    n = len(xs)
    u20 = xs.var() + 1 / 12
    u02 = ys.var() + 1 / 12
    u11 = float(((xs - xs.mean()) * (ys - ys.mean())).mean())
    small, large = np.linalg.eigvalsh(np.array([[u20, u11], [u11, u02]]))
    return 2 * math.sqrt(n / math.pi) * (large / small) ** 0.25


@pytest.mark.parametrize("sign", [1, -1])
def test_exact_diagonal_symmetry_branch(sign):
    """x 와 y 를 바꿔도 같은 모양(정확히 45도·135도)에서는 EllipseFitter 가 a11 - a22 = 0 을
    0.000001 로 바꿔 넣어 Major 가 정의값보다 작게 나옵니다. plantimg 도 같은 값을 내야 합니다."""
    size, a, b = 250, 120.0, 40.0
    yy, xx = np.mgrid[0:size, 0:size]
    c = math.sqrt(0.5)
    dx = xx + 0.5 - size / 2.0
    dy = yy + 0.5 - size / 2.0
    mask = (((dx + sign * dy) * c) / a) ** 2 + (((-sign * dx + dy) * c) / b) ** 2 <= 1.0
    assert (mask == mask.T).all()
    got = api.measure_objects(mask)[0]
    ref = analyze_particles(mask.tolist())[0]
    assert not compare_rows([got], [ref])
    # 정의대로라면 약 240 이지만 소스대로는 그보다 0.1 % 넘게 작습니다(각도도 45·135 에서 조금 벗어납니다).
    assert ref["Major"] < _clean_major(mask) * 0.999
    assert 0.01 < abs(ref["Angle"] - (135.0 if sign == 1 else 45.0)) < 1.0


def test_mirror_symmetric_noise_branch():
    """좌우 대칭이라 u11 이 수학적으로 0 인 물체에서, 반올림 잡음으로 u11 이 아주 작은 양수가 되면
    theta = HALFPI + HALFPI 가 되어 Angle 이 180.0000000000004 로 나오고 Major, Minor 가 정의값에서
    몇 % 벗어납니다(소스 그대로의 동작). plantimg 가 이식본과 비트까지 같은지 봅니다."""
    mask = _rows_to_mask([".#..#.",
                          "#.##.#"])
    got = api.measure_objects(mask)[0]
    ref = analyze_particles(mask.tolist())[0]
    for key in ("Major", "Minor", "Angle"):
        assert got[key] == ref[key], key
    assert 179.999 < ref["Angle"] < 180.001 and ref["Angle"] != 180.0
    assert abs(ref["Major"] / _clean_major(mask) - 1) > 0.01


@pytest.mark.parametrize("n", [2, 3, 10])
def test_line_perimeter_differs_between_horizontal_and_vertical(n):
    """한 줄 물체의 둘레는 가로가 세로보다 (2 - sqrt2) 만큼 짧습니다(추적 시작점 때문에 모서리를 3번 셉니다)."""
    horizontal = np.ones((1, n), dtype=bool)
    vertical = np.ones((n, 1), dtype=bool)
    for mask, corners in ((horizontal, 3), (vertical, 2)):
        got = api.measure_objects(mask)[0]
        ref = analyze_particles(mask.tolist())[0]
        assert ref["Perim."] == pytest.approx(2 * n + 2 - corners * (2 - _S2), rel=1e-12)
        assert not compare_rows([got], [ref])


def test_feret_tie_with_scale_keeps_feret_value():
    """픽셀로는 거리가 같은 꼭짓점 쌍이 둘(1·7 과 5·5, 둘 다 제곱합 50)인 물체입니다.

    축척을 주면 ImageJ 는 좌표 차에 pixelWidth 를 곱한 뒤 비교하므로 반올림에 따라 다른 쌍을 고를 수
    있습니다. 어느 쌍을 고르든 Feret 값은 같아야 하고, 끝점은 그 두 쌍 가운데 하나여야 합니다."""
    mask = _rows_to_mask(["..#..",
                          "..#.#",
                          "...#.",
                          "....#",
                          ".#.#.",
                          "#.#..",
                          "..#.."])
    allowed = {(2.0, 0.0), (0.0, 6.0)}          # 두 쌍의 왼쪽 끝점(FeretX, FeretY)
    for mm in (None, 0.5, 0.1, 25.4 / 600.0):
        got = api.measure_objects(mask, mm_per_px=mm)[0]
        ref = analyze_particles(mask.tolist(), pixel_size=1.0 if mm is None else mm)[0]
        assert got["Feret"] == pytest.approx(ref["Feret"], rel=1e-12)
        assert got["Feret"] == pytest.approx(math.sqrt(50.0) * (1.0 if mm is None else mm), rel=1e-12)
        assert (got["FeretX"], got["FeretY"]) in allowed
        assert (ref["FeretX"], ref["FeretY"]) in allowed
        if mm is None or mm == 0.5:             # 축척이 없거나 2의 거듭제곱이면 반올림이 끼어들지 않습니다.
            assert not compare_rows([got], [ref])


def test_objects_inside_holes_follow_scan_order():
    """고리, 구멍 속 고리, 그 속의 점: 물체 수·순서·넓이가 이식본과 같아야 합니다."""
    mask = np.zeros((15, 15), dtype=bool)
    mask[0:15, 0:15] = True
    mask[2:13, 2:13] = False
    mask[4:11, 4:11] = True
    mask[6:9, 6:9] = False
    mask[7, 7] = True
    got = api.measure_objects(mask)
    ref = analyze_particles(mask.tolist())
    assert [r["Area"] for r in ref] == [15 * 15 - 11 * 11, 7 * 7 - 3 * 3, 1.0]
    assert not compare_rows(got, ref)
