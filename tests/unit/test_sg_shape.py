"""SG 방식 계측(measure_objects_sg)과 까락·지경 제거(remove_thin_parts)의 완료 기준 테스트.

도형은 이 파일 안에서 numpy 만으로 만든다(tests/fixtures 는 쓰지 않는다).
'회귀값'은 2026-12-09 참조 구현의 출력이다(Python 3.13.18, NumPy 2.5.3, OpenCV 5.0.0).
정의가 같으면 구현 언어가 달라도 같은 값이 나와야 한다.
"""
import math

import numpy as np
import pytest

from plantimg.api import measure_objects_sg, remove_thin_parts

KEYS = ("SG_AS", "SG_PL", "SG_L", "SG_W", "SG_LWR", "SG_CS", "SG_DS")
TOL = {"SG_AS": 1e-6, "SG_PL": 2e-3, "SG_L": 1e-6, "SG_W": 1e-6, "SG_LWR": 1e-6, "SG_CS": 2e-5, "SG_DS": 1e-6}


# ---------------------------------------------------------------- 도형
def _uv(h, w, cx, cy, angle_deg):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    th = np.deg2rad(angle_deg)
    dx, dy = xx - cx, yy - cy
    return dx * np.cos(th) + dy * np.sin(th), -dx * np.sin(th) + dy * np.cos(th)


def ellipse(h, w, cx, cy, a, b, angle_deg):
    u, v = _uv(h, w, cx, cy, angle_deg)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def lens(h, w, cx, cy, a, b, angle_deg):
    """양 끝이 뾰족한 낟알 모양. 길이 2a, 폭 2b."""
    u, v = _uv(h, w, cx, cy, angle_deg)
    t = u / a
    return (np.abs(t) <= 1.0) & (np.abs(v) <= b * (1.0 - t ** 2))


def asym_grain(h, w, cx, cy, a, bt, bb, skew, angle_deg):
    """등쪽과 배쪽의 가장 볼록한 곳이 길이 방향으로 어긋난 낟알 모양."""
    u, v = _uv(h, w, cx, cy, angle_deg)
    t = np.clip(u / a, -1.0, 1.0)
    base = np.maximum(1.0 - t ** 2, 0.0) ** 0.6
    return (np.abs(u) <= a) & (v <= bt * base * (1.0 + skew * t)) & (v >= -bb * base * (1.0 - skew * t))


def awned(h, w, cx, cy, a, b, angle_deg, awn_len=60.0, awn_w=3.0, ped_len=10.0, ped_w=7.0):
    """뾰족한 낟알 + 한쪽 끝의 까락(폭 3, 길이 60) + 반대쪽 끝의 지경 토막(폭 7, 길이 10)."""
    u, v = _uv(h, w, cx, cy, angle_deg)
    t = u / a
    body = (np.abs(t) <= 1.0) & (np.abs(v) <= b * (1.0 - t ** 2))
    awn = (u >= a - 6.0) & (u <= a + awn_len) & (np.abs(v) <= awn_w / 2.0)
    ped = (u <= -a + 6.0) & (u >= -a - ped_len) & (np.abs(v) <= ped_w / 2.0)
    return body | awn | ped


def one(mask, **kw):
    rows = measure_objects_sg(mask, **kw)
    assert len(rows) == 1
    return rows[0]


# ---------------------------------------------------------------- 1. 정의가 기하와 맞는가
@pytest.mark.parametrize("ang", [0, 17, 30, 45, 73, 90, 120, 163])
def test_ellipse_geometry(ang):
    """반장축 80, 반단축 40 타원: 길이 160, 폭 80, 넓이 pi*80*40."""
    r = one(ellipse(260, 260, 130.3, 129.6, 80, 40, ang))
    assert 158.5 <= r["SG_L"] <= 160.0          # 픽셀 중심 사이 거리라 참값보다 조금 짧다
    assert 78.5 <= r["SG_W"] <= 80.0
    assert abs(r["SG_LWR"] - 2.0) < 0.03
    assert 0.975 < r["SG_AS"] / (math.pi * 80 * 40) < 0.990   # 픽셀 중심 다각형이라 참값보다 작다
    assert r["SG_LWR"] == pytest.approx(r["SG_L"] / r["SG_W"], rel=1e-12)
    assert r["SG_CS"] == pytest.approx(4 * math.pi * r["SG_AS"] / r["SG_PL"] ** 2, rel=1e-12)
    assert 0.0 <= r["SG_DS"] < 6.0              # 대칭 도형의 참값은 0. 폭이 평평한 구간에서 교점이 흔들린다


def test_axis_aligned_rectangle():
    """가로 101, 세로 41 픽셀 직사각형: 길이는 대각선(픽셀 중심), 폭은 그 대각선에 수직인 가장 긴 단면."""
    m = np.zeros((80, 140), bool)
    m[20:61, 20:121] = True
    r = one(m)
    assert r["SG_L"] == pytest.approx(math.hypot(100, 40), abs=1e-9)
    assert r["SG_AS"] == pytest.approx(100 * 40, abs=1e-9)
    assert r["SG_PL"] == pytest.approx(2 * (100 + 40), abs=1e-3)
    # 대각선에 수직인 단면은 직사각형의 두 긴 변 사이를 잇는다: 40 / cos(대각선과 긴 변 사이 각)
    assert r["SG_W"] == pytest.approx(40 * math.hypot(100, 40) / 100, abs=1e-9)


# ---------------------------------------------------------------- 2. 회귀값(정의를 그대로 옮겼는지)
REGRESSION = {
    "E30": {"SG_AS": 9883.500000, "SG_PL": 406.374671, "SG_L": 159.511755, "SG_W": 79.755878, "SG_LWR": 2.000000, "SG_CS": 0.752086, "SG_DS": 0.547451},
    "E0": {"SG_AS": 9877.000000, "SG_PL": 405.705625, "SG_L": 159.201131, "SG_W": 79.099933, "SG_LWR": 2.012658, "SG_CS": 0.754072, "SG_DS": 1.588040},
    "LENS73": {"SG_AS": 8769.000000, "SG_PL": 403.303604, "SG_L": 170.496334, "SG_W": 77.403244, "SG_LWR": 2.202703, "SG_CS": 0.677479, "SG_DS": 0.154258},
    "ASYM20": {"SG_AS": 9967.000000, "SG_PL": 420.073156, "SG_L": 171.470114, "SG_W": 77.747319, "SG_LWR": 2.205479, "SG_CS": 0.709781, "SG_DS": 4.599897},
    "AWN45_rect4": {"SG_AS": 8753.500000, "SG_PL": 400.433546, "SG_L": 168.291414, "SG_W": 77.074639, "SG_LWR": 2.183486, "SG_CS": 0.686010, "SG_DS": 0.334499},
    "AWN45_disk4": {"SG_AS": 8763.500000, "SG_PL": 400.918828, "SG_L": 166.901168, "SG_W": 77.085709, "SG_LWR": 2.165138, "SG_CS": 0.685132, "SG_DS": 0.355116},
}


def _case(name):
    if name == "E30":
        return ellipse(260, 260, 130.3, 129.6, 80, 40, 30)
    if name == "E0":
        return ellipse(260, 260, 130.3, 129.6, 80, 40, 0)
    if name == "LENS73":
        return lens(420, 420, 210.2, 209.7, 86, 39, 73)
    if name == "ASYM20":
        return asym_grain(420, 420, 210.2, 209.7, 86, 44, 34, 0.30, 20)
    if name == "AWN45_rect4":
        return remove_thin_parts(awned(420, 420, 210.2, 209.7, 86, 39, 45), 4, "rect")
    if name == "AWN45_disk4":
        return remove_thin_parts(awned(420, 420, 210.2, 209.7, 86, 39, 45), 4, "disk")
    raise KeyError(name)


@pytest.mark.parametrize("name", sorted(REGRESSION))
def test_regression_values(name):
    r = one(_case(name))
    for k in KEYS:
        assert r[k] == pytest.approx(REGRESSION[name][k], abs=TOL[k]), (name, k)


# ---------------------------------------------------------------- 3. 낟알이 놓인 방향에 따라 값이 흔들리지 않는가
@pytest.mark.parametrize("maker,args", [(ellipse, (80, 40)), (lens, (86, 39))])
def test_orientation_consistency(maker, args):
    rows = [one(maker(420, 420, 210.2, 209.7, *args, ang)) for ang in range(0, 180, 15)]
    assert np.ptp([r["SG_L"] for r in rows]) < 1.5
    assert np.ptp([r["SG_W"] for r in rows]) < 1.5


# ---------------------------------------------------------------- 4. 단위 환산
def test_units():
    m = lens(420, 420, 210.2, 209.7, 86, 39, 73)
    px, mm = one(m), one(m, mm_per_px=25.4 / 600)
    s = 25.4 / 600
    for k in ("SG_PL", "SG_L", "SG_W", "SG_DS"):
        assert mm[k] == pytest.approx(px[k] * s, rel=1e-12)
    assert mm["SG_AS"] == pytest.approx(px["SG_AS"] * s * s, rel=1e-12)
    for k in ("SG_LWR", "SG_CS"):
        assert mm[k] == pytest.approx(px[k], rel=1e-12)
    assert mm["SG_draw"] == px["SG_draw"]       # 그림용 좌표는 항상 픽셀


# ---------------------------------------------------------------- 5. 물체 번호와 라벨 입력
def _three():
    m = np.zeros((300, 700), bool)
    m[20:280, 20:240] |= ellipse(260, 220, 110, 130, 60, 30, 20)
    m[20:280, 240:460] |= ellipse(260, 220, 110, 130, 70, 28, 100)
    m[20:280, 460:680] |= lens(260, 220, 110, 130, 80, 35, 160)
    return m


def test_rows_follow_label_numbers():
    m = _three()
    rows = measure_objects_sg(m)
    assert [r["label"] for r in rows] == [1, 2, 3]
    lab = np.zeros(m.shape, np.int32)
    lab[:, :240][m[:, :240]] = 9
    lab[:, 240:460][m[:, 240:460]] = 2
    lab[:, 460:][m[:, 460:]] = 5
    by_label = {r["label"]: r for r in measure_objects_sg(m, labels=lab)}
    assert sorted(by_label) == [2, 5, 9]        # 빈 번호는 건너뛰고, 번호는 준 그대로
    left = one(m[:, :240])
    for k in KEYS:
        assert by_label[9][k] == pytest.approx(left[k], abs=1e-9)


def test_position_does_not_change_values():
    a = one(np.pad(ellipse(200, 200, 100.3, 99.6, 70, 30, 40), ((0, 0), (0, 0))))
    b = one(np.pad(ellipse(200, 200, 100.3, 99.6, 70, 30, 40), ((37, 5), (11, 90))))
    for k in KEYS:
        assert a[k] == pytest.approx(b[k], abs=1e-9)


def test_object_touching_image_border():
    m = ellipse(200, 200, 100.3, 99.6, 70, 30, 40)[40:, :150]     # 위쪽과 오른쪽이 잘린 물체
    r = one(m)
    assert not math.isnan(r["SG_L"]) and r["SG_W"] > 0


# ---------------------------------------------------------------- 6. 잴 수 없는 입력
def test_degenerate_inputs():
    assert measure_objects_sg(np.zeros((10, 10), bool)) == []
    dot = np.zeros((7, 7), bool)
    dot[3, 3] = True
    r = one(dot)
    assert all(math.isnan(r[k]) for k in KEYS) and r["SG_draw"] is None
    line = np.zeros((9, 30), bool)
    line[4, 3:27] = True
    r = one(line)
    assert all(math.isnan(r[k]) for k in KEYS)


def test_input_is_not_modified_and_holes_are_filled():
    ring = ellipse(200, 200, 100, 100, 70, 50, 20) & ~ellipse(200, 200, 100, 100, 30, 20, 20)
    before = ring.copy()
    r = one(ring)
    assert np.array_equal(ring, before)
    assert r["SG_AS"] == pytest.approx(one(ellipse(200, 200, 100, 100, 70, 50, 20))["SG_AS"], abs=1e-9)


# ---------------------------------------------------------------- 7. 까락·지경 제거
@pytest.mark.parametrize("kernel", ["rect", "disk"])
def test_remove_thin_parts_basics(kernel):
    m = awned(420, 420, 210.2, 209.7, 86, 39, 30)
    before = m.copy()
    out0 = remove_thin_parts(m, 0, kernel)
    assert out0.dtype == bool and out0 is not m and np.array_equal(out0, m)
    for n in (1, 2, 4):
        out = remove_thin_parts(m, n, kernel)
        assert out.dtype == bool and out.shape == m.shape
        assert not (out & ~m).any()             # 원래 없던 픽셀이 생기지 않는다
    assert np.array_equal(m, before)            # 입력을 바꾸지 않는다
    line = np.zeros((60, 60), bool)
    line[28:31, 5:55] = True                    # 폭 3 픽셀의 선
    assert remove_thin_parts(line, 2, kernel).sum() == 0
    disc = ellipse(60, 60, 30, 30, 20, 20, 0)
    assert remove_thin_parts(disc, 3, kernel).sum() >= 0.99 * disc.sum()


def test_remove_thin_parts_rejects_bad_arguments():
    m = np.zeros((5, 5), bool)
    with pytest.raises(ValueError):
        remove_thin_parts(m, -1)
    with pytest.raises(ValueError):
        remove_thin_parts(m, 2, "cross")


@pytest.mark.parametrize("kernel", ["rect", "disk"])
def test_awn_and_pedicel_are_removed(kernel):
    """세기 4: 까락(폭 3)과 지경 토막(폭 7)이 모든 방향에서 사라지고, 길이가 까락 없는 낟알과 같아진다."""
    for ang in range(0, 180, 15):
        with_awn = awned(420, 420, 210.2, 209.7, 86, 39, ang)
        body = lens(420, 420, 210.2, 209.7, 86, 39, ang)
        assert one(with_awn)["SG_L"] > 230                      # 제거 전: 까락까지 길이에 들어간다
        rows = measure_objects_sg(remove_thin_parts(with_awn, 4, kernel))
        assert len(rows) == 1                                   # 조각이 남지 않는다
        ref = one(remove_thin_parts(body, 4, kernel))
        assert abs(rows[0]["SG_L"] - ref["SG_L"]) < 2.0
        assert abs(rows[0]["SG_W"] - ref["SG_W"]) < 1.0


def test_disk_kernel_depends_less_on_orientation():
    """뾰족한 낟알을 세기 4로 처리했을 때 방향에 따른 길이 차이: 원형 요소가 정사각형 요소보다 작다."""
    spread = {}
    for kernel in ("rect", "disk"):
        ls = [one(remove_thin_parts(lens(420, 420, 210.2, 209.7, 86, 39, ang), 4, kernel))["SG_L"] for ang in range(0, 180, 15)]
        spread[kernel] = float(np.ptp(ls))
    assert spread["disk"] < 2.5 < spread["rect"]
