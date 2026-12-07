"""임시 수용 테스트용 합성 영상 생성기입니다.

- 모든 영상은 정답(픽셀 수)을 알고 만듭니다. 난수는 고정 시드만 쓰므로 결과가 매번 같습니다.
- plantimg 를 전혀 부르지 않습니다(numpy 와 scipy 만 씁니다).
- 좌표 규칙: 픽셀 (행 r, 열 c)는 연속 좌표에서 [c, c+1] × [r, r+1] 칸을 차지하고,
  그 중심은 (x, y) = (c + 0.5, r + 0.5) 입니다. '픽셀 중심이 도형 안(경계 포함)에 있으면
  물체 픽셀'이라는 규칙(픽셀 중심 규칙)으로 칠합니다.
- 각도는 영상 좌표(y 가 아래로 증가)에서 x 축을 기준으로 잰 도(degree)입니다.

생성기만 따로 점검하려면 다음 명령을 쓰십시오.

    python -m tests.acceptance.synth
"""

from __future__ import annotations

import math

import numpy as np
from scipy import ndimage

SEED = 20261207


# ---------------------------------------------------------------------------
# 이진 도형
# ---------------------------------------------------------------------------

def pixel_centers(shape):
    """(H, W) 영상의 픽셀 중심 좌표 (xx, yy) 를 돌려드립니다."""
    h, w = shape
    yy, xx = np.mgrid[0:h, 0:w]
    return xx + 0.5, yy + 0.5


def _rotate(px, py, angle_deg):
    """점 (px, py) 를 도형의 자기 좌표계(장축 = u 축)로 옮깁니다."""
    t = math.radians(angle_deg)
    u = px * math.cos(t) + py * math.sin(t)
    v = -px * math.sin(t) + py * math.cos(t)
    return u, v


def rect_mask(shape, x0, y0, w, h):
    """축에 나란한 직사각형입니다. 정확히 w × h 픽셀을 칠합니다(왼쪽 위 픽셀이 (y0, x0))."""
    mask = np.zeros(shape, dtype=bool)
    mask[y0:y0 + h, x0:x0 + w] = True
    if int(mask.sum()) != w * h:
        raise ValueError("직사각형이 영상 밖으로 나갔습니다. 영상 크기를 확인해 주십시오.")
    return mask


def ellipse_mask(shape, cx, cy, a, b, angle_deg=0.0):
    """중심 (cx, cy), 반장축 a, 반단축 b, 기울기 angle_deg 인 타원입니다(픽셀 중심 규칙)."""
    xx, yy = pixel_centers(shape)
    u, v = _rotate(xx - cx, yy - cy, angle_deg)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def rotated_rect_mask(shape, cx, cy, w, h, angle_deg):
    """중심 (cx, cy), 변 w × h, 기울기 angle_deg 인 직사각형입니다(픽셀 중심 규칙)."""
    xx, yy = pixel_centers(shape)
    u, v = _rotate(xx - cx, yy - cy, angle_deg)
    return (np.abs(u) <= w / 2.0) & (np.abs(v) <= h / 2.0)


def disk_mask(shape, cx, cy, r):
    """중심 (cx, cy), 반지름 r 인 원입니다(픽셀 중심 규칙)."""
    return ellipse_mask(shape, cx, cy, r, r, 0.0)


def ring_mask(shape, cx, cy, a_out, b_out, a_in, b_in, angle_deg=0.0):
    """바깥 타원에서 안쪽 타원을 뺀 고리입니다(가운데가 빈 물체)."""
    outer = ellipse_mask(shape, cx, cy, a_out, b_out, angle_deg)
    inner = ellipse_mask(shape, cx, cy, a_in, b_in, angle_deg)
    return outer & ~inner


def concave_grain_mask(shape, cx, cy, a, b, angle_deg=0.0,
                       notch_at_deg=35.0, notch_radius=40.0, notch_depth=12.0):
    """오목부가 있는 낟알 모양입니다.

    타원에서, 타원 둘레 위의 한 점(매개변수 각 notch_at_deg) 바깥쪽에 중심을 둔 원을 뺍니다.
    원이 타원 안으로 notch_depth 만큼 파고듭니다(현미에서 배가 붙는 쪽의 패인 자리를 본뜬 것입니다).
    """
    grain = ellipse_mask(shape, cx, cy, a, b, angle_deg)
    t = math.radians(notch_at_deg)
    # 타원 자기 좌표계에서 둘레 위의 점과 바깥 방향 법선입니다.
    pu, pv = a * math.cos(t), b * math.sin(t)
    nu, nv = math.cos(t) / a, math.sin(t) / b
    nlen = math.hypot(nu, nv)
    nu, nv = nu / nlen, nv / nlen
    qu = pu + (notch_radius - notch_depth) * nu
    qv = pv + (notch_radius - notch_depth) * nv
    # 영상 좌표계로 되돌립니다.
    r = math.radians(angle_deg)
    qx = cx + qu * math.cos(r) - qv * math.sin(r)
    qy = cy + qu * math.sin(r) + qv * math.cos(r)
    return grain & ~disk_mask(shape, qx, qy, notch_radius)


# ---------------------------------------------------------------------------
# a02(형태 계측)에 쓰는 도형 목록
# ---------------------------------------------------------------------------

def measure_shapes():
    """무식한 방법과 비교할 도형들을 {이름: 마스크} 로 돌려드립니다(물체는 하나씩입니다)."""
    shapes = {}
    for ang in (0, 30, 45, 73, 90):
        shapes["타원_%d도" % ang] = ellipse_mask((340, 340), 170.0, 170.0, 150.0, 60.0, ang)
    shapes["타원_17도_중심어긋남"] = ellipse_mask((340, 340), 170.3, 169.6, 140.0, 55.0, 17.0)
    shapes["기울인_직사각형_25도"] = rotated_rect_mask((300, 300), 150.3, 149.6, 240.0, 90.0, 25.0)
    shapes["오목한_낟알"] = concave_grain_mask((340, 340), 170.0, 170.0, 150.0, 66.0, 20.0)
    shapes["고리"] = ring_big()
    return shapes


# 축에 나란한 직사각형 400 × 150 (SPEC 4.1 의 예와 같은 크기).
RECT_W, RECT_H = 400, 150
RECT_X0, RECT_Y0 = 20, 15


def rect_400x150():
    """축에 나란한 400 × 150 직사각형입니다. 왼쪽 위 픽셀은 (행 15, 열 20)입니다."""
    return rect_mask((180, 440), RECT_X0, RECT_Y0, RECT_W, RECT_H)


# SPEC 4.1 의 '400 × 150 직사각형' 인용값(Feret 427.1, 사각형 긴 변 401.3, 장폭비 2.824·2.652)은
# 축에 나란한 직사각형에서는 나올 수 없습니다(그때는 427.2, 400, 2.848, 2.667). 기울기를 1도씩 바꿔
# 무식한 방법으로 계산해 보니 약 20도 기울인 직사각형에서 인용값이 나와서, 그렇게 가정했습니다.
def rect_400x150_tilted20():
    """SPEC 4.1 인용값과 비교할, 20도 기울인 400 × 150 직사각형입니다(픽셀 중심 규칙)."""
    return rotated_rect_mask((520, 520), 260.0, 260.0, 400.0, 150.0, 20.0)


# SPEC 4.3 의 타원(장·단축 600 × 200). 방향과 래스터 규칙은 명세에 없어서
# '축에 나란함, 중심이 픽셀 모서리(정수 좌표), 픽셀 중심 규칙'으로 가정했습니다.
def ellipse_600x200():
    """SPEC 4.3 인용값(둘레 1402.6, 원형도 0.602)과 비교할 축에 나란한 타원입니다."""
    return ellipse_mask((240, 640), 320.0, 120.0, 300.0, 100.0, 0.0)


# 고리: 바깥 600 × 540(SPEC 4.1 의 F09 와 같은 바깥 크기), 안쪽 400 × 320 은 임의로 정했습니다.
RING_OUT = (300.0, 270.0)
RING_IN = (200.0, 160.0)


def ring_big():
    """바깥 600 × 540, 안쪽 400 × 320 인 속 빈 고리입니다."""
    return ring_mask((580, 640), 320.0, 290.0, RING_OUT[0], RING_OUT[1], RING_IN[0], RING_IN[1])


def ring_big_filled():
    """ring_big 의 구멍을 메운 것(바깥 타원)입니다."""
    return ellipse_mask((580, 640), 320.0, 290.0, RING_OUT[0], RING_OUT[1])


# ---------------------------------------------------------------------------
# a03(붙은 물체 분리)에 쓰는 도형
# ---------------------------------------------------------------------------

def single_shapes():
    """나뉘면 안 되는 한 알 모양들입니다. {이름: 마스크}"""
    return {
        "타원_0도": ellipse_mask((160, 260), 130.0, 80.0, 100.0, 42.0, 0.0),
        "타원_30도": ellipse_mask((240, 260), 130.0, 120.0, 100.0, 42.0, 30.0),
        "직사각형": rect_mask((120, 250), 25, 22, 200, 75),
        "오목한_낟알": concave_grain_mask((170, 270), 135.0, 85.0, 110.0, 48.0, 0.0,
                                     notch_at_deg=35.0, notch_radius=30.0, notch_depth=9.0),
        "고리": ring_mask((300, 330), 165.0, 150.0, 150.0, 135.0, 110.0, 95.0),
    }


def touching_pair_symmetric():
    """좌우 대칭으로 맞닿은 두 타원입니다.

    반장축 70(세로), 반단축 40(가로)인 타원 둘을 중심 간격 76 으로 나란히 놓습니다
    (서로 4 px 겹칩니다). 대칭축은 x = 120 인 세로선입니다.

    돌려드리는 값: (mask, left, right)
    left, right 는 대칭축 왼쪽·오른쪽의 물체 픽셀입니다(나뉘어야 하는 두 쪽의 정답).
    """
    shape = (180, 240)
    e1 = ellipse_mask(shape, 82.0, 90.0, 40.0, 70.0, 0.0)
    e2 = ellipse_mask(shape, 158.0, 90.0, 40.0, 70.0, 0.0)
    mask = e1 | e2
    xx, _ = pixel_centers(shape)
    left = mask & (xx < 120.0)
    right = mask & (xx > 120.0)
    return mask, left, right


def touching_pair_asymmetric():
    """크기가 다른 두 타원이 끝과 옆구리로 맞닿은 모양입니다(3 px 겹침).

    돌려드리는 값: (mask, e1, e2). e1, e2 는 겹치기 전의 타원 각각입니다.
    겹친 부분은 아주 작아서(생성기 점검에서 픽셀 수를 출력합니다) 넓이 2 % 허용오차에 영향이 없습니다.
    """
    shape = (220, 330)
    e1 = ellipse_mask(shape, 100.0, 110.0, 80.0, 45.0, 0.0)      # 가로로 누운 큰 알
    e2 = ellipse_mask(shape, 237.0, 110.0, 60.0, 32.0, 0.0)      # 오른쪽 끝에 닿은 작은 알
    return e1 | e2, e1, e2


def three_grains_one_pair():
    """맞닿은 한 쌍과 떨어진 한 알이 함께 있는 영상입니다. (mask, 기대 라벨 수) 를 돌려드립니다."""
    pair, _, _ = touching_pair_symmetric()
    h, w = pair.shape
    mask = np.zeros((h, w + 140), dtype=bool)
    mask[:, :w] = pair
    mask |= ellipse_mask(mask.shape, w + 70.0, 90.0, 40.0, 70.0, 0.0)
    return mask, 3


# ---------------------------------------------------------------------------
# a03 보강(검증 S-10): SPEC 5.4 '한 알(직사각형·오목한 낟알·고리 포함)은 나뉘지 않는다'를
# 명세에 나온 크기로 더 엄격히 확인하는 모양들입니다.
# 가장자리가 거친 낟알, 긴 변 가운데를 깊게 판 콩팥 모양, 두께가 고르지 않은 고리처럼 명세가
# 직접 요구하지 않는 모양은 넣지 않았습니다(분리 방식은 사용자 결정 사항 S-04).
# ---------------------------------------------------------------------------

# 기울인 400 × 150 직사각형(SPEC 4.1 의 크기)의 각도입니다. 20도는 SPEC 4.1 인용값에 맞춘 각도
# (README 가정 6), 17.3도는 검증 S-10 이 든 각도이고, 나머지는 0~90도를 고르게 덮도록 골랐습니다.
RECT_TILTS = (5.0, 10.0, 17.3, 20.0, 30.0, 45.0, 60.0, 73.0)


def tilted_rect_400x150(angle_deg):
    """angle_deg 만큼 기울인 400 × 150 직사각형입니다(픽셀 중심 규칙).

    중심을 픽셀 격자에서 조금(0.3, -0.2) 비켜 두어 특별히 대칭인 래스터가 되지 않게 했습니다.
    """
    t = math.radians(angle_deg)
    box_w = 400.0 * abs(math.cos(t)) + 150.0 * abs(math.sin(t))
    box_h = 400.0 * abs(math.sin(t)) + 150.0 * abs(math.cos(t))
    shape = (int(math.ceil(box_h)) + 24, int(math.ceil(box_w)) + 24)
    return rotated_rect_mask(shape, shape[1] / 2.0 + 0.3, shape[0] / 2.0 - 0.2, 400.0, 150.0, angle_deg)


# 오목부가 뚜렷한 낟알입니다. 오목부는 낟알 끝 쪽(타원 매개변수 각 30~40도, 현미의 배가 붙는
# 자리)에 두고 깊이는 폭의 25 % 이하로 했습니다.
# 'F06꼴'은 SPEC 4.1 의 F06(오목부가 있는 낟알, 장폭비 타원 2.281, Feret 2.327)과 두 장폭비가
# 비슷해지도록(차이 0.02 이내, 생성기 점검에서 정의대로 계산해 출력) 오목부 깊이를 고른 것입니다.
# 묶음의 F06 과 같은 모양이라는 뜻은 아닙니다.
# (이름: 반장축 a, 반단축 b, 기울기, 오목부 위치 각, 오목부 원 반지름, 깊이)
DISTINCT_CONCAVE = {
    "F06꼴_0도": (116.25, 50.0, 0.0, 35.0, 30.0, 14.5),
    "F06꼴_30도": (116.25, 50.0, 30.0, 35.0, 30.0, 14.5),
    "F06꼴_77도": (116.25, 50.0, 77.0, 35.0, 30.0, 14.5),
    "깊이_폭의_22%_13도": (110.0, 48.0, 13.0, 35.0, 28.0, 21.0),
    "깊이_폭의_25%_58도": (110.0, 48.0, 58.0, 40.0, 48.0, 24.0),
    "깊이_폭의_25%_101도": (110.0, 48.0, 101.0, 30.0, 28.0, 24.0),
}


def distinct_concave_grain(name):
    """DISTINCT_CONCAVE 의 낟알 하나를 만듭니다. 중심은 픽셀 격자에서 조금 비켜 둡니다."""
    a, b, ang, at_deg, radius, depth = DISTINCT_CONCAVE[name]
    s = int(2 * a + 30)
    return concave_grain_mask((s, s), s / 2.0 + 0.37, s / 2.0 + 0.61, a, b, ang,
                              notch_at_deg=at_deg, notch_radius=radius, notch_depth=depth)


# 속 빈 고리: 바깥 600 × 540 은 SPEC 4.1 의 F09 와 같고, 구멍 크기는 명세에 없어 네 가지로 둡니다.
#  - 400 × 320: a02 의 고리와 같은 구멍(README 가정 7).
#  - 375.2 × 337.6: 구멍이 바깥과 닮은꼴이고 중심이 같다고 가정하고, SPEC 4.1 의 F09 타원 장축
#    468.3 이 나오도록 정의식에서 거꾸로 계산한 크기입니다. 닮은꼴 구멍(비 k)이면 넓이 맞춤 타원의
#    장축이 600·sqrt(1 - k²) 이므로 k = sqrt(1 - (468.3 / 600)²) = 0.6252 입니다(생성기 점검에서
#    픽셀로 다시 계산해 468.3 과 비교합니다).
#  - 400 × 340: 가로·세로 축 방향 두께가 모두 100 인 고리.
#  - 500 × 440: 가로·세로 축 방향 두께가 모두 50 인 얇은 고리.
F09_K = math.sqrt(1.0 - (468.3 / 600.0) ** 2)
F09_HOLES = {
    "구멍_400x320": (200.0, 160.0),
    "구멍_F09_역산": (300.0 * F09_K, 270.0 * F09_K),
    "구멍_400x340": (200.0, 170.0),
    "구멍_500x440": (250.0, 220.0),
}


def ring_f09(hole_name, angle_deg=0.0):
    """바깥 600 × 540, 구멍 F09_HOLES[hole_name] 인 동심 고리입니다(바깥과 구멍이 같은 방향)."""
    a_in, b_in = F09_HOLES[hole_name]
    s = 660
    return ring_mask((s, s), s / 2.0 + 0.3, s / 2.0 - 0.2, 300.0, 270.0, a_in, b_in, angle_deg)


# 300 dpi 크기의 낟알입니다. 현미 약 5.0 × 3.0 mm 를 300 dpi 로 스캔하면 약 59 × 35 px 입니다
# (낟알 크기는 명세에 없어 가정했습니다. SPEC 14장: 종자 형태는 300~600 dpi).
GRAIN_300DPI = (29.5, 17.5)      # 반장축, 반단축(px)


def small_grains_300dpi():
    """300 dpi 크기의 한 알 모양들입니다(타원 5개, 오목한 낟알 3개). {이름: 마스크}"""
    a, b = GRAIN_300DPI
    out = {}
    for ang in (0.0, 23.0, 45.0, 68.0, 117.0):
        out["300dpi_타원_%d도" % ang] = ellipse_mask((80, 80), 40.37, 40.61, a, b, ang)
    for ang, at_deg, radius, depth in ((0.0, 35.0, 10.5, 5.0), (40.0, 35.0, 10.5, 5.0), (71.0, 40.0, 17.5, 8.0)):
        out["300dpi_오목_깊이%d_%d도" % (depth, ang)] = concave_grain_mask(
            (89, 89), 44.87, 45.11, a, b, ang, notch_at_deg=at_deg, notch_radius=radius, notch_depth=depth)
    return out


def strict_single_shapes():
    """S-10 보강용 한 알 모양 전부입니다. {이름: 마스크 만드는 함수} (큰 영상이라 필요할 때 만듭니다)."""
    out = {}
    for ang in RECT_TILTS:
        out["직사각형_400x150_%.1f도" % ang] = (lambda a=ang: tilted_rect_400x150(a))
    for name in DISTINCT_CONCAVE:
        out["오목_" + name] = (lambda n=name: distinct_concave_grain(n))
    out["고리_600x540_구멍_400x320"] = lambda: ring_f09("구멍_400x320")
    out["고리_600x540_구멍_F09_역산"] = lambda: ring_f09("구멍_F09_역산")
    out["고리_600x540_구멍_F09_역산_25도"] = lambda: ring_f09("구멍_F09_역산", 25.0)
    out["고리_600x540_구멍_400x340"] = lambda: ring_f09("구멍_400x340")
    out["고리_600x540_구멍_500x440"] = lambda: ring_f09("구멍_500x440")
    for name, m in small_grains_300dpi().items():
        out[name] = (lambda mm=m: mm.copy())
    return out


# 300 dpi 크기의 맞닿은 쌍: (종류, 겹침 깊이 px, 두 중심을 잇는 선의 기울기)
PAIRS_300DPI = (
    ("옆과옆", 1.0, 0.0), ("옆과옆", 3.0, 0.0),
    ("끝과끝", 1.0, 0.0), ("끝과끝", 3.0, 0.0),
    ("옆과옆", 2.0, 30.0), ("끝과끝", 2.0, 30.0),
)


def mirror_pair_300dpi(kind, overlap, line_deg=0.0):
    """300 dpi 크기 낟알 두 알을 거울 대칭으로 맞닿게 놓습니다.

    kind 가 "옆과옆"이면 긴 변끼리, "끝과끝"이면 끝끼리 닿습니다. 두 타원은 중심을 잇는 선을 따라
    overlap(px)만큼 겹칩니다. line_deg 는 그 선의 기울기입니다. line_deg = 0 이면 대칭축이 픽셀
    중심 열(x = 75.5) 위의 세로선이라 영상이 정확히 좌우 대칭입니다.

    돌려드리는 값: (mask, side1, side2). side1, side2 는 대칭축 양쪽의 물체 픽셀입니다(축 위에
    중심이 놓인 픽셀은 어느 쪽에도 넣지 않습니다). 나뉘어야 하는 두 쪽의 정답입니다.
    """
    a, b = GRAIN_300DPI
    s = 151
    cx, cy = s / 2.0, s / 2.0 + 0.2          # cx = 75.5: 픽셀 중심 열 위
    if kind == "옆과옆":
        half_gap, grain_deg = b - overlap / 2.0, line_deg + 90.0
    elif kind == "끝과끝":
        half_gap, grain_deg = a - overlap / 2.0, line_deg
    else:
        raise ValueError("kind 는 '옆과옆' 또는 '끝과끝' 이어야 합니다: %r" % (kind,))
    t = math.radians(line_deg)
    dx, dy = half_gap * math.cos(t), half_gap * math.sin(t)
    e1 = ellipse_mask((s, s), cx - dx, cy - dy, a, b, grain_deg)
    e2 = ellipse_mask((s, s), cx + dx, cy + dy, a, b, grain_deg)
    mask = e1 | e2
    xx, yy = pixel_centers((s, s))
    along = (xx - cx) * math.cos(t) + (yy - cy) * math.sin(t)
    return mask, mask & (along < -1e-9), mask & (along > 1e-9)


# ---------------------------------------------------------------------------
# a04(색 범주 분류)에 쓰는 장면
# ---------------------------------------------------------------------------

def _paint(truth, names, colors):
    """정답 범주 지도 truth(정수)에 범주 색을 칠해 RGB 영상을 만듭니다."""
    rgb = np.zeros(truth.shape + (3,), dtype=np.uint8)
    for i, name in enumerate(names):
        rgb[truth == i] = colors[name]
    return rgb


def degrade(rgb, blur_sigma=1.0, noise_sigma=3.0, seed=SEED):
    """번짐(가우스, 표준편차 blur_sigma px)과 잡음(가우스, 표준편차 noise_sigma 단계)을 더합니다.

    sRGB 값에 그대로 적용하고, 반올림해서 0~255 로 자릅니다. 시드가 같으면 결과가 같습니다.
    """
    out = rgb.astype(np.float64)
    if blur_sigma > 0:
        for ch in range(3):
            out[..., ch] = ndimage.gaussian_filter(out[..., ch], blur_sigma, mode="nearest")
    if noise_sigma > 0:
        rng = np.random.default_rng(seed)
        out = out + rng.normal(0.0, noise_sigma, size=out.shape)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


C01_COLORS = {
    "배경": (25, 30, 60),        # 어두운 남색 배경
    "배유": (228, 214, 176),     # 낟알의 밝은 부분
    "배": (176, 128, 64),        # 배(누런 갈색)
}


def scene_c01_grain_embryo():
    """낟알 안의 배(C01 을 본뜸). 낟알 세 알, 알마다 한쪽 끝에 배가 있습니다.

    돌려드리는 값: dict
      rgb     (H, W, 3) uint8
      truth   (H, W) 정수. names 의 번호
      names   범주 이름 목록
      colors  범주 색
      grains  낟알마다 {"낟알": 픽셀 수, "배": 픽셀 수, "center": (x, y)}
    """
    shape = (420, 760)
    names = list(C01_COLORS)
    truth = np.zeros(shape, dtype=np.int64)
    grains = []
    specs = [
        # (cx, cy, a, b, 각도, 배 중심의 장축 위 위치, 배 반지름들)
        (140.0, 210.0, 150.0, 68.0, 90.0, 118.0, (46.0, 40.0)),
        (380.0, 205.0, 160.0, 72.0, 80.0, 125.0, (52.0, 44.0)),
        (620.0, 212.0, 145.0, 64.0, 97.0, 112.0, (40.0, 36.0)),
    ]
    for cx, cy, a, b, ang, off, (ea, eb) in specs:
        grain = ellipse_mask(shape, cx, cy, a, b, ang)
        t = math.radians(ang)
        ex, ey = cx + off * math.cos(t), cy + off * math.sin(t)
        embryo = grain & ellipse_mask(shape, ex, ey, ea, eb, ang)
        truth[grain] = names.index("배유")
        truth[embryo] = names.index("배")
        grains.append({"낟알": int(grain.sum()), "배": int(embryo.sum()), "center": (cx, cy)})
    return {"rgb": _paint(truth, names, C01_COLORS), "truth": truth, "names": names,
            "colors": dict(C01_COLORS), "grains": grains}


C02_COLORS = {
    "배경": (245, 245, 240),     # 흰 배경(스캐너 덮개)
    "건전": (58, 132, 52),       # 녹색
    "황화": (214, 204, 72),      # 노란색
    "괴사": (112, 70, 40),       # 갈색
}


def scene_c02_leaf_lesions():
    """잎의 황화·괴사 반점(C02 를 본뜸). 잎 한 장에 황화 반점과, 황화 테를 두른 괴사 반점이 있습니다."""
    shape = (420, 940)
    names = list(C02_COLORS)
    truth = np.zeros(shape, dtype=np.int64)
    leaf = ellipse_mask(shape, 470.0, 210.0, 430.0, 160.0, 0.0)
    truth[leaf] = names.index("건전")
    yellow = np.zeros(shape, dtype=bool)
    for cx, cy, a, b, ang in [(250.0, 190.0, 70.0, 45.0, 15.0), (470.0, 250.0, 90.0, 50.0, -10.0),
                              (690.0, 180.0, 75.0, 55.0, 30.0), (560.0, 120.0, 40.0, 28.0, 0.0)]:
        yellow |= ellipse_mask(shape, cx, cy, a, b, ang)
    brown = np.zeros(shape, dtype=bool)
    for cx, cy, a, b, ang in [(250.0, 190.0, 38.0, 22.0, 15.0), (470.0, 250.0, 52.0, 26.0, -10.0),
                              (690.0, 180.0, 40.0, 30.0, 30.0)]:
        brown |= ellipse_mask(shape, cx, cy, a, b, ang)
    truth[leaf & yellow] = names.index("황화")
    truth[leaf & brown] = names.index("괴사")
    return {"rgb": _paint(truth, names, C02_COLORS), "truth": truth, "names": names,
            "colors": dict(C02_COLORS)}


# 번짐·잡음 판의 세기입니다(번짐 표준편차 px, 잡음 표준편차 단계). 묶음의 기준 영상에
# 쓰인 값은 알 수 없어서 임의로 정했습니다(README 의 '가정' 참고).
C01_DEGRADE = (1.0, 3.0)
C02_DEGRADE = (1.5, 5.0)


def scene_c01_degraded():
    """scene_c01_grain_embryo 에 번짐과 잡음을 더한 판입니다. 정답(truth, grains)은 그대로입니다."""
    sc = scene_c01_grain_embryo()
    sc["rgb"] = degrade(sc["rgb"], C01_DEGRADE[0], C01_DEGRADE[1], SEED)
    return sc


def scene_c02_degraded():
    """scene_c02_leaf_lesions 에 번짐과 잡음을 더한 판입니다. 정답(truth)은 그대로입니다."""
    sc = scene_c02_leaf_lesions()
    sc["rgb"] = degrade(sc["rgb"], C02_DEGRADE[0], C02_DEGRADE[1], SEED + 1)
    return sc


C03_COLORS = {
    "배경": (244, 242, 236),     # 밝은 배경(강도 이 색으로 비칩니다)
    "옅은조직": (226, 170, 196), # 옅게 염색된 유조직
    "진한조직": (150, 30, 80),   # 진하게 염색된 조직
}

C03_OUTER = (300.0, 280.0)
C03_LUMEN = (189.0, 172.0)


def scene_c03_stem_section():
    """밝은 배경의 염색한 줄기 단면 고리(C03 을 본뜸). 강 = 가운데 빈 곳(배경색)입니다.

    바깥에서부터 진한 조직 테(두께 26), 옅은 조직, 강 순서이고, 옅은 조직 안에
    진하게 염색된 관다발(작은 원) 12 개가 있습니다.

    돌려드리는 값의 추가 항목:
      n_inside  바깥 윤곽 안쪽 전체 픽셀 수(조직 + 강)
      n_lumen   강 픽셀 수
    """
    shape = (620, 660)
    cx, cy = 330.0, 310.0
    names = list(C03_COLORS)
    truth = np.zeros(shape, dtype=np.int64)
    outer = ellipse_mask(shape, cx, cy, C03_OUTER[0], C03_OUTER[1])
    mid = ellipse_mask(shape, cx, cy, C03_OUTER[0] - 26.0, C03_OUTER[1] - 26.0)
    lumen = ellipse_mask(shape, cx, cy, C03_LUMEN[0], C03_LUMEN[1])
    truth[outer] = names.index("진한조직")
    truth[mid] = names.index("옅은조직")
    for k in range(12):
        t = 2.0 * math.pi * (k + 0.37) / 12.0
        bx = cx + 231.0 * math.cos(t)
        by = cy + 214.0 * math.sin(t)
        truth[disk_mask(shape, bx, by, 15.0)] = names.index("진한조직")
    truth[lumen] = names.index("배경")
    return {"rgb": _paint(truth, names, C03_COLORS), "truth": truth, "names": names,
            "colors": dict(C03_COLORS), "n_inside": int(outer.sum()), "n_lumen": int(lumen.sum())}


# ---------------------------------------------------------------------------
# a05(알려진 한계 기록, 검증 AT-01)에 쓰는 장면
# ---------------------------------------------------------------------------

# 검정 배경 위의 현미와 갈색 배입니다. 색은 검증 AT-01 의 재현 스크립트(t6_blur.py)와 같습니다.
BLACK_BG_COLORS = {
    "배경": (20, 20, 22),        # 검정 천
    "배유": (205, 180, 120),     # 현미의 배유
    "배": (170, 130, 70),        # 배(갈색)
}

# 현미 한 알의 크기(mm). 명세에 없어 검증 AT-01 의 가정(약 5.1 × 2.9 mm)을 따랐습니다.
BROWN_RICE_MM = (5.1, 2.9)

# 번짐·잡음 판의 세기(번짐 표준편차 px, 잡음 표준편차 단계). C01 과 같은 세기입니다.
BLACK_BG_DEGRADE = C01_DEGRADE
C03_DEGRADE = C01_DEGRADE


def scene_grains_black_bg(dpi=600, degraded=True):
    """검정 배경 위 실제 크기의 현미 세 알(알마다 한쪽 끝에 배)입니다.

    600 dpi 이면 낟알이 약 120 × 68 px, 300 dpi 이면 약 60 × 34 px 입니다. 배는 낟알과 그 장축 위
    0.8a 에 중심을 둔 반축 (0.3a, 0.55b) 타원의 겹친 부분입니다(검증 AT-01 의 재현과 같은 구성).
    degraded 이면 BLACK_BG_DEGRADE 의 번짐·잡음을 더합니다. 돌려드리는 dict 는 C01 과 같은 형식입니다.
    """
    a = BROWN_RICE_MM[0] / 25.4 * dpi / 2.0
    b = BROWN_RICE_MM[1] / 25.4 * dpi / 2.0
    gap = 2.0 * a + 0.25 * a
    shape = (int(2.0 * a + 0.5 * a), int(3.0 * gap + 0.5 * a))
    names = list(BLACK_BG_COLORS)
    truth = np.zeros(shape, dtype=np.int64)
    grains = []
    for k, ang in enumerate((0.0, 35.0, 100.0)):
        cx, cy = 0.75 * a + k * gap + a + 0.31, shape[0] / 2.0 + 0.17
        grain = ellipse_mask(shape, cx, cy, a, b, ang)
        t = math.radians(ang)
        ex, ey = cx + 0.8 * a * math.cos(t), cy + 0.8 * a * math.sin(t)
        embryo = grain & ellipse_mask(shape, ex, ey, 0.3 * a, 0.55 * b, ang)
        truth[grain] = names.index("배유")
        truth[embryo] = names.index("배")
        grains.append({"낟알": int(grain.sum()), "배": int(embryo.sum()), "center": (cx, cy)})
    rgb = _paint(truth, names, BLACK_BG_COLORS)
    if degraded:
        rgb = degrade(rgb, BLACK_BG_DEGRADE[0], BLACK_BG_DEGRADE[1], SEED + 10 + dpi)
    return {"rgb": rgb, "truth": truth, "names": names, "colors": dict(BLACK_BG_COLORS),
            "grains": grains, "dpi": dpi}


def scene_c03_degraded():
    """scene_c03_stem_section 에 번짐과 잡음을 더한 판입니다(알려진 한계 기록용). 정답은 그대로입니다."""
    sc = scene_c03_stem_section()
    sc["rgb"] = degrade(sc["rgb"], C03_DEGRADE[0], C03_DEGRADE[1], SEED + 3)
    return sc


# ---------------------------------------------------------------------------
# 생성기 자체 점검(생성기만 따로 돌려 정답을 확인합니다)
# ---------------------------------------------------------------------------

def _count_ellipse_slow(shape, cx, cy, a, b, angle_deg):
    """ellipse_mask 와 다른 길(순수 파이썬 반복문, 음함수 2차식)로 타원 픽셀 수를 셉니다."""
    t = math.radians(angle_deg)
    c, s = math.cos(t), math.sin(t)
    # (u/a)^2 + (v/b)^2 <= 1 을 x, y 의 2차식 A x^2 + 2 B x y + C y^2 <= 1 로 풉니다.
    aa = (c / a) ** 2 + (s / b) ** 2
    bb = c * s * (1.0 / a ** 2 - 1.0 / b ** 2)
    cc = (s / a) ** 2 + (c / b) ** 2
    n = 0
    for r in range(shape[0]):
        y = r + 0.5 - cy
        for col in range(shape[1]):
            x = col + 0.5 - cx
            if aa * x * x + 2.0 * bb * x * y + cc * y * y <= 1.0:
                n += 1
    return n


def _edm_peaks(mask, h):
    """거리 지도에서 높이 h 이상 솟은 봉우리 '영역'의 수를 셉니다(점검용).

    거리 지도에서 h 를 뺀 것을 원래 지도 아래에서 팽창 복원하면, 복원값보다 높이 남는 곳이
    봉우리 덩어리입니다. 높이가 같은 꼭대기가 가까이 여러 개 있어도 한 덩어리로 셉니다.
    """
    from skimage.morphology import reconstruction
    edm = ndimage.distance_transform_edt(mask)
    rec = reconstruction(edm - h, edm, method="dilation")
    residue = edm - rec
    lab, n = ndimage.label(residue > 1e-9, structure=np.ones((3, 3)))
    if n == 0:
        return 0, float(edm.max())
    heights = ndimage.maximum(residue, lab, index=np.arange(1, n + 1))
    return int(np.sum(np.asarray(heights) >= h - 1e-6)), float(edm.max())


def _moment_ellipse(mask):
    """SPEC 4장의 정의대로 넓이 맞춤 타원의 (장축, 단축)을 계산합니다(점검용).

    2차 중심모멘트에 픽셀 크기 보정 1/12 를 더하고, 같은 모멘트의 타원을 넓이가 픽셀 수와
    같아지도록 키우거나 줄입니다.
    """
    ys, xs = np.nonzero(mask)
    x, y = xs + 0.5, ys + 0.5
    cxx = float(((x - x.mean()) ** 2).mean()) + 1.0 / 12.0
    cyy = float(((y - y.mean()) ** 2).mean()) + 1.0 / 12.0
    cxy = float(((x - x.mean()) * (y - y.mean())).mean())
    lo, hi = np.linalg.eigvalsh(np.array([[cxx, cxy], [cxy, cyy]]))
    p, q = 2.0 * math.sqrt(hi), 2.0 * math.sqrt(lo)
    scale = math.sqrt(xs.size / (math.pi * p * q))
    return 2.0 * p * scale, 2.0 * q * scale


def _feret_pair(mask):
    """픽셀 모서리 점의 볼록껍질로 (Feret, MinFeret)을 계산합니다(점검용, 회전 캘리퍼)."""
    from scipy.spatial import ConvexHull
    ys, xs = np.nonzero(mask)
    pts = np.concatenate([np.stack([xs + dx, ys + dy], axis=1) for dx in (0, 1) for dy in (0, 1)])
    hull = pts[ConvexHull(pts.astype(np.float64)).vertices].astype(np.float64)
    diff = hull[:, None, :] - hull[None, :, :]
    feret = math.sqrt(float((diff ** 2).sum(axis=2).max()))
    min_w = math.inf
    for i in range(len(hull)):
        e = hull[(i + 1) % len(hull)] - hull[i]
        n = np.array([-e[1], e[0]]) / math.hypot(e[0], e[1])
        min_w = min(min_w, float(np.abs((hull - hull[i]) @ n).max()))
    return feret, min_w


def self_check():
    """생성기의 정답이 맞는지 여러 방법으로 확인하고 결과를 출력합니다. 틀리면 AssertionError 입니다."""
    eight = np.ones((3, 3), dtype=int)
    print("[1] 이진 도형: 픽셀 수와 해석적 넓이, 물체 수")
    for name, m in measure_shapes().items():
        _, n = ndimage.label(m, structure=eight)
        assert n == 1, name
        print("  %-20s 픽셀 수 %7d, 물체 %d개" % (name, int(m.sum()), n))
    for ang in (0, 30, 45, 73, 90):
        m = ellipse_mask((340, 340), 170.0, 170.0, 150.0, 60.0, ang)
        slow = _count_ellipse_slow((340, 340), 170.0, 170.0, 150.0, 60.0, ang)
        ana = math.pi * 150.0 * 60.0
        print("  타원 %2d도: 벡터 %d, 반복문 %d, 해석 %.1f (차이 %.3f %%)"
              % (ang, int(m.sum()), slow, ana, 100.0 * (m.sum() - ana) / ana))
        assert abs(int(m.sum()) - slow) <= 2, "두 방법의 픽셀 수가 다릅니다(경계 반올림 2개까지 허용)."
        assert abs(m.sum() - ana) / ana < 0.002
    m = rect_400x150()
    assert int(m.sum()) == 60000
    ys, xs = np.nonzero(m)
    assert (xs.min(), xs.max(), ys.min(), ys.max()) == (20, 419, 15, 164)
    print("  직사각형 400×150: 픽셀 수 %d, 열 %d~%d, 행 %d~%d"
          % (int(m.sum()), xs.min(), xs.max(), ys.min(), ys.max()))
    m = rotated_rect_mask((300, 300), 150.3, 149.6, 240.0, 90.0, 25.0)
    print("  기울인 직사각형: 픽셀 수 %d, 해석 %d" % (int(m.sum()), 240 * 90))
    assert abs(int(m.sum()) - 21600) / 21600 < 0.003
    m = rect_400x150_tilted20()
    print("  20도 기울인 직사각형 400×150: 픽셀 수 %d, 해석 %d" % (int(m.sum()), 60000))
    assert abs(int(m.sum()) - 60000) / 60000 < 0.001
    e = ellipse_600x200()
    ana = math.pi * 300 * 100
    ys, xs = np.nonzero(e)
    print("  타원 600×200: 픽셀 수 %d, 해석 %.1f, 가로 %d, 세로 %d"
          % (int(e.sum()), ana, xs.max() - xs.min() + 1, ys.max() - ys.min() + 1))
    assert abs(e.sum() - ana) / ana < 0.001
    assert xs.max() - xs.min() + 1 == 600 and ys.max() - ys.min() + 1 == 200
    r, rf = ring_big(), ring_big_filled()
    ana = math.pi * (300 * 270 - 200 * 160)
    filled = ndimage.binary_fill_holes(r)
    assert np.array_equal(filled, rf), "고리의 구멍을 메우면 바깥 타원과 같아야 합니다."
    print("  고리: 픽셀 수 %d, 해석 %.1f, 구멍 %d, 메운 것 %d"
          % (int(r.sum()), ana, int(rf.sum() - r.sum()), int(rf.sum())))
    assert abs(r.sum() - ana) / ana < 0.001

    print("[2] 한 알 모양: 거리 지도의 봉우리 수(높이 2 이상 솟은 것)")
    for name, m in single_shapes().items():
        _, n = ndimage.label(m, structure=eight)
        assert n == 1, name
        npk, top = _edm_peaks(m, 2.0)
        print("  %-12s 픽셀 수 %6d, 봉우리 %d개, 거리 최댓값 %.1f" % (name, int(m.sum()), npk, top))
        if name != "고리":
            assert npk == 1, name

    print("[3] 맞닿은 두 알")
    mask, left, right = touching_pair_symmetric()
    _, n = ndimage.label(mask, structure=eight)
    assert n == 1
    assert int(left.sum()) == int(right.sum()), "좌우 대칭이어야 합니다."
    assert np.array_equal(mask, mask[:, ::-1]), "영상이 좌우 대칭이어야 합니다."
    assert int(left.sum() + right.sum()) == int(mask.sum())
    npk, top = _edm_peaks(mask, 2.0)
    edm = ndimage.distance_transform_edt(mask)
    print("  대칭: 전체 %d, 왼쪽 %d, 오른쪽 %d, 봉우리 %d개(최댓값 %.1f), 목의 거리값 %.1f"
          % (int(mask.sum()), int(left.sum()), int(right.sum()), npk, top, edm[:, 119:121].max()))
    assert npk == 2
    mask, e1, e2 = touching_pair_asymmetric()
    _, n = ndimage.label(mask, structure=eight)
    assert n == 1
    npk, top = _edm_peaks(mask, 2.0)
    overlap = int((e1 & e2).sum())
    print("  비대칭: 전체 %d, 큰 알 %d, 작은 알 %d, 겹침 %d, 봉우리 %d개"
          % (int(mask.sum()), int(e1.sum()), int(e2.sum()), overlap, npk))
    assert npk == 2 and 0 < overlap < 0.01 * e2.sum()
    mask, n_expected = three_grains_one_pair()
    _, n = ndimage.label(mask, structure=eight)
    print("  한 쌍 + 한 알: 연결 성분 %d개, 기대 라벨 %d개" % (n, n_expected))
    assert n == 2

    print("[4] 색 장면: 범주별 정답 픽셀 수")
    for title, sc in (("C01 낟알의 배", scene_c01_grain_embryo()),
                      ("C02 잎의 반점", scene_c02_leaf_lesions()),
                      ("C03 줄기 단면", scene_c03_stem_section())):
        names, truth, rgb = sc["names"], sc["truth"], sc["rgb"]
        counts = np.bincount(truth.ravel(), minlength=len(names))
        assert counts.sum() == truth.size and counts.min() > 0
        for i, name in enumerate(names):
            # 깨끗한 영상은 범주 색 그대로여야 합니다.
            assert np.all(rgb[truth == i] == np.array(sc["colors"][name], dtype=np.uint8)), name
        print("  %s %s: %s" % (title, truth.shape, ", ".join("%s %d" % (n, c) for n, c in zip(names, counts))))
    sc = scene_c01_grain_embryo()
    lab, n = ndimage.label(sc["truth"] != 0, structure=eight)
    assert n == 3
    for g in sc["grains"]:
        cx, cy = g["center"]
        i = lab[int(cy), int(cx)]
        assert int((lab == i).sum()) == g["낟알"]
        assert int(((lab == i) & (sc["truth"] == sc["names"].index("배"))).sum()) == g["배"]
        print("  C01 낟알: 낟알 %d, 배 %d, 배면적비 %.4f" % (g["낟알"], g["배"], g["배"] / g["낟알"]))
    sc = scene_c02_leaf_lesions()
    leaf = sc["truth"] != 0
    _, n = ndimage.label(leaf, structure=eight)
    assert n == 1 and not leaf[0].any() and not leaf[-1].any() and not leaf[:, 0].any() and not leaf[:, -1].any()
    counts = np.bincount(sc["truth"].ravel(), minlength=4)
    print("  C02 잎 %d: 건전 %.2f %%, 황화 %.2f %%, 괴사 %.2f %%"
          % (int(leaf.sum()), 100 * counts[1] / leaf.sum(), 100 * counts[2] / leaf.sum(), 100 * counts[3] / leaf.sum()))
    sc = scene_c03_stem_section()
    tissue = sc["truth"] != 0
    filled = ndimage.binary_fill_holes(tissue)
    assert int(filled.sum()) == sc["n_inside"]
    assert int((filled & ~tissue).sum()) == sc["n_lumen"]
    ana = (C03_LUMEN[0] * C03_LUMEN[1]) / (C03_OUTER[0] * C03_OUTER[1])
    print("  C03 안쪽 전체 %d, 강 %d, 강면적비 %.4f (해석 %.4f)"
          % (sc["n_inside"], sc["n_lumen"], sc["n_lumen"] / sc["n_inside"], ana))
    assert abs(sc["n_lumen"] / sc["n_inside"] - ana) < 0.001
    for make in (scene_c01_degraded, scene_c02_degraded):
        d1, d2 = make(), make()
        assert np.array_equal(d1["rgb"], d2["rgb"]), "번짐·잡음 영상이 결정적이지 않습니다."
        clean = _paint(d1["truth"], d1["names"], d1["colors"])
        diff = np.abs(d1["rgb"].astype(int) - clean.astype(int))
        assert diff.max() > 0, "번짐·잡음이 들어가지 않았습니다."
        print("  %s: 깨끗한 판과 다른 픽셀 %.1f %%, 평균 절대 차이 %.2f 단계"
              % (make.__name__, 100.0 * (diff.max(axis=2) > 0).mean(), diff.mean()))
    print("  번짐·잡음 영상: 두 번 만들어 완전히 같음을 확인했습니다.")

    print("[5] S-10 보강: 한 알 모양(물체 1개, 고리 말고는 거리 지도 봉우리 1개)")
    for name, make in strict_single_shapes().items():
        m = make()
        _, n = ndimage.label(m, structure=eight)
        assert n == 1, name
        assert not (m[0].any() or m[-1].any() or m[:, 0].any() or m[:, -1].any()), "%s 가 테두리에 닿았습니다." % name
        npk, top = _edm_peaks(m, 2.0)
        print("  %-32s %-11s 픽셀 수 %6d, 봉우리 %d개, 거리 최댓값 %.1f"
              % (name, "%dx%d" % m.shape, int(m.sum()), npk, top))
        if not name.startswith("고리"):
            assert npk == 1, name
    for ang in RECT_TILTS:
        m = tilted_rect_400x150(ang)
        assert abs(int(m.sum()) - 60000) / 60000.0 < 0.003, ang
    for name in DISTINCT_CONCAVE:
        m = distinct_concave_grain(name)
        a, b = DISTINCT_CONCAVE[name][:2]
        ellipse_only = ellipse_mask(m.shape, m.shape[1] / 2.0 + 0.37, m.shape[0] / 2.0 + 0.61, a, b,
                                    DISTINCT_CONCAVE[name][2])
        removed = int(ellipse_only.sum() - m.sum())
        major, minor = _moment_ellipse(m)
        feret, min_feret = _feret_pair(m)
        print("  %-32s 오목부로 뺀 픽셀 %d (%.1f %%), 장폭비 타원 %.3f, Feret %.3f"
              % (name, removed, 100.0 * removed / ellipse_only.sum(), major / minor, feret / min_feret))
        assert removed > 0 and not (m & ~ellipse_only).any()
        if name.startswith("F06"):
            # SPEC 4.1 의 F06 인용값(타원 2.281, Feret 2.327)과 0.02 이내인지(이 모양을 고른 기준).
            assert abs(major / minor - 2.281) < 0.02 and abs(feret / min_feret - 2.327) < 0.02, name
    for hole in F09_HOLES:
        r = ring_f09(hole)
        outer = ellipse_mask(r.shape, r.shape[1] / 2.0 + 0.3, r.shape[0] / 2.0 - 0.2, 300.0, 270.0)
        assert np.array_equal(ndimage.binary_fill_holes(r), outer), hole
        major, minor = _moment_ellipse(r)
        print("  고리 600x540 %-12s 구멍 %.1f x %.1f, 픽셀 수 %d, 넓이 맞춤 타원 장축 %.2f"
              % (hole, 2 * F09_HOLES[hole][0], 2 * F09_HOLES[hole][1], int(r.sum()), major))
        if hole == "구멍_F09_역산":
            # SPEC 4.1 의 F09 타원 장축 468.3 에서 거꾸로 계산한 구멍이므로 픽셀로 다시 재도 가까워야 합니다.
            assert abs(major - 468.3) < 0.5, major

    print("[6] S-10 보강: 300 dpi 크기의 맞닿은 쌍(물체 1개, 봉우리 2개)")
    for kind, overlap, line_deg in PAIRS_300DPI:
        m, s1, s2 = mirror_pair_300dpi(kind, overlap, line_deg)
        _, n = ndimage.label(m, structure=eight)
        assert n == 1, (kind, overlap, line_deg)
        assert not (s1 & s2).any()
        on_axis = int((m & ~s1 & ~s2).sum())
        npk, top = _edm_peaks(m, 2.0)
        print("  %s 겹침 %.0f px 선 %2.0f도: 전체 %d, 한쪽 %d / %d, 축 위 %d, 봉우리 %d개"
              % (kind, overlap, line_deg, int(m.sum()), int(s1.sum()), int(s2.sum()), on_axis, npk))
        assert npk == 2, (kind, overlap, line_deg)
        if line_deg == 0.0:
            assert np.array_equal(m, m[:, ::-1]), "좌우 대칭이어야 합니다."
            assert int(s1.sum()) == int(s2.sum())
            assert np.array_equal(s1, s2[:, ::-1])

    print("[7] 알려진 한계 장면(검증 AT-01): 검정 배경 위 실제 크기 현미, C03 번짐 판")
    for dpi in (600, 300):
        sc = scene_grains_black_bg(dpi, degraded=False)
        lab, n = ndimage.label(sc["truth"] != 0, structure=eight)
        assert n == 3
        t = sc["truth"]
        assert not (t[0].any() or t[-1].any() or t[:, 0].any() or t[:, -1].any())
        for i, name in enumerate(sc["names"]):
            assert np.all(sc["rgb"][t == i] == np.array(sc["colors"][name], dtype=np.uint8)), name
        for g in sc["grains"]:
            cx, cy = g["center"]
            i = lab[int(cy), int(cx)]
            assert int((lab == i).sum()) == g["낟알"]
            assert int(((lab == i) & (t == sc["names"].index("배"))).sum()) == g["배"]
        print("  %d dpi %s: 낟알 %s px, 배면적비 %s"
              % (dpi, t.shape, ", ".join(str(g["낟알"]) for g in sc["grains"]),
                 ", ".join("%.4f" % (g["배"] / g["낟알"]) for g in sc["grains"])))
        d1, d2 = scene_grains_black_bg(dpi), scene_grains_black_bg(dpi)
        assert np.array_equal(d1["rgb"], d2["rgb"]) and np.abs(d1["rgb"].astype(int) - sc["rgb"]).max() > 0
    d1, d2 = scene_c03_degraded(), scene_c03_degraded()
    assert np.array_equal(d1["rgb"], d2["rgb"])
    print("  C03 번짐 판: 두 번 만들어 완전히 같음을 확인했습니다.")
    print("생성기 점검을 모두 통과했습니다.")


if __name__ == "__main__":
    self_check()
