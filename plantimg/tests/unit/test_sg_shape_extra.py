"""SG 방식 계측(plantimg.sg)의 보탬 시험. 완료 기준인 8장 시험(tests/unit/test_sg_shape.py)은 글자 그대로 두고 따로 더합니다.

근거: docs/SPEC_추가_SG방식_종자형태.md(추가 명세) 3장·7장, SG 명세 검토(2026-12-10)의 보탬 시험 39개, 사용자 결정(2026-12-10).

A 묶음(29개): 추가 명세 7장 코드(tools/reference/sg_reference.py)도 통과하는 것. 8장 시험이 놓치는 것(그림용 좌표 SG_draw,
    동률일 때의 규칙 1·3, 8-연결, 반 픽셀 좌표, 번호, 잴 수 없는 물체, 요소 모양)을 지킵니다.
B 묶음(10개): 7장 코드 그대로면 실패하는 것. plantimg.sg 가 더한 입력 검사와 빠른 폭 계산을 지킵니다.
C 묶음: 이번에 더한 것. 7장 코드와 값이 비트까지 같은지(무작위 물체 수백 개, 폭 계산 함수 직접 대조, 묶음 나누기),
    mask 만 줄 때 번호가 기존 'Label'(ImageJ 순서)과 같은지, 그 밖의 입력 검사, 영상 테두리 동작, 오류 글, 상수,
    7장·8장 코드가 명세 문서와 글자 그대로 같은지.

물체 번호: 7장 코드는 mask 만 주면 cv2.connectedComponents 순서로 번호를 매기지만, plantimg.sg 는 기존 measure_objects 의
'Label' 과 같은 ImageJ 순서(plantimg.measure.label_objects)로 매깁니다(물체는 같고 번호만 다를 수 있습니다). 그래서 7장 코드와
견줄 때는 물체를 픽셀로 맞춰서 봅니다.
"""
import importlib.util
import math
import pathlib

import cv2
import numpy as np
import pytest
from scipy import ndimage

from plantimg import sg
from plantimg.api import measure_objects, measure_objects_sg, remove_thin_parts
from plantimg.measure import label_objects, measure_labels

ROOT = pathlib.Path(__file__).resolve().parents[2]
REF_PATH = ROOT / "tools" / "reference" / "sg_reference.py"
SPEC_PATH = ROOT / "docs" / "SPEC_추가_SG방식_종자형태.md"

KEYS = ("SG_AS", "SG_PL", "SG_L", "SG_W", "SG_LWR", "SG_CS", "SG_DS")


def _uv(h, w, cx, cy, angle_deg):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    th = np.deg2rad(angle_deg)
    dx, dy = xx - cx, yy - cy
    return dx * np.cos(th) + dy * np.sin(th), -dx * np.sin(th) + dy * np.cos(th)


def ellipse(h, w, cx, cy, a, b, angle_deg):
    u, v = _uv(h, w, cx, cy, angle_deg)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def asym_grain(h, w, cx, cy, a, bt, bb, skew, angle_deg):
    u, v = _uv(h, w, cx, cy, angle_deg)
    t = np.clip(u / a, -1.0, 1.0)
    base = np.maximum(1.0 - t ** 2, 0.0) ** 0.6
    return (np.abs(u) <= a) & (v <= bt * base * (1.0 + skew * t)) & (v >= -bb * base * (1.0 - skew * t))


def one(mask, **kw):
    rows = measure_objects_sg(mask, **kw)
    assert len(rows) == 1
    return rows[0]


def _rect():
    m = np.zeros((80, 140), bool)
    m[20:61, 20:121] = True
    return m


def _art(lines):
    return np.array([[c == "#" for c in row] for row in lines], bool)


# ================================================================ A. 참조 구현이 통과하는 것
# ---- 규칙 1: 길이가 같은 쌍이 여럿일 때
def test_a_rule1_rectangle_diagonal_choice():
    """직사각형은 두 대각선의 길이가 같다. (y, x) 가 작은 점을 앞에 두고 사전순으로 앞선 쌍 = 왼쪽 위 -> 오른쪽 아래."""
    r = one(_rect())
    assert r["SG_draw"]["L"] == [[20.0, 20.0], [120.0, 60.0]]        # [x, y] 순서, 픽셀 중심 좌표
    # 좌우로 뒤집어도 물체가 같으므로 같은 쌍이 나온다(추적 시작점이나 윤곽 방향에 기대지 않는다)
    assert one(_rect()[:, ::-1].copy())["SG_draw"]["L"] == [[19.0, 20.0], [119.0, 60.0]]
    assert one(_rect()[::-1].copy())["SG_draw"]["L"] == [[20.0, 19.0], [120.0, 59.0]]


def test_a_rule1_square_and_plus():
    sq = np.zeros((60, 60), bool)
    sq[10:50, 10:50] = True
    assert one(sq)["SG_draw"]["L"] == [[10.0, 10.0], [49.0, 49.0]]
    plus = np.zeros((101, 101), bool)                               # 가로 팔과 세로 팔의 길이가 같다
    plus[49:52, 5:96] = True
    plus[5:96, 49:52] = True
    r = one(plus)
    (x0, y0), (x1, y1) = r["SG_draw"]["L"]
    assert (y0, x0) < (y1, x1)                                      # 앞 점이 (y, x) 로 작다
    assert r["SG_draw"]["L"] == [[49.0, 5.0], [51.0, 95.0]]         # 동률 4쌍 가운데 사전순 첫째


# ---- 규칙 3: 폭이 최대인 곳이 여럿일 때
def test_a_rule3_plateau_centre_rectangle():
    """직사각형: 대각선에 수직인 가장 긴 단면이 한 구간에서 모두 같다. 그 가운데(= 도형의 중심)가 교점이다."""
    r = one(_rect())
    assert r["SG_draw"]["IS"] == pytest.approx([70.0, 40.0], abs=1e-9)
    assert r["SG_draw"]["CG"] == pytest.approx([70.0, 40.0], abs=1e-9)    # ImageJ 방식 X, Y 는 70.5, 40.5
    assert r["SG_DS"] == pytest.approx(0.0, abs=1e-9)


def test_a_rule3_mean_counts_every_contour_point():
    """동률인 위치의 '평균'은 윤곽점마다 센 평균이다(같은 위치에 윤곽점이 둘이면 두 번 센다).

    서로 다른 위치의 평균으로 읽으면 이 도형의 교점은 (5.0, 3.0)이 된다. 참조 구현은 (4.6, 2.8)이다.
    문서 3장 규칙 3 의 글만으로는 어느 쪽인지 정해지지 않는다(검토 보고 참고).
    """
    m = _art([
        "...........",
        ".#..#####..",
        "..#.####...",
        ".####..###.",
        "....#..##..",
        ".#########.",
        "...........",
    ])
    r = one(m)
    assert r["SG_draw"]["L"] == [[1.0, 1.0], [9.0, 5.0]]
    assert r["SG_draw"]["IS"] == pytest.approx([4.6, 2.8], abs=1e-9)
    assert r["SG_W"] == pytest.approx(math.sqrt(20.0), abs=1e-9)


# ---- 규칙 2: 꼭짓점 위치에서만 재도 최댓값을 놓치지 않는가(따로 짠 무차별 계산과 견줌)
def _dense_max_chord(mask, p0, p1, per_gap=25):
    u8 = np.pad(mask.astype(np.uint8), 1)
    cs, _ = cv2.findContours(u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    pts = (max(cs, key=cv2.contourArea).reshape(-1, 2) - 1).astype(np.float64)
    d = np.subtract(p1, p0)
    L = float(np.hypot(*d))
    rel = pts - np.asarray(p0, float)
    u = rel @ d / L
    v = (-rel[:, 0] * d[1] + rel[:, 1] * d[0]) / L
    u2, v2 = np.roll(u, -1), np.roll(v, -1)
    uu = np.unique(u)
    grid = np.unique(np.concatenate([uu] + [uu[:-1] + (uu[1:] - uu[:-1]) * f for f in np.arange(1, per_gap) / per_gap]))
    best = 0.0
    for q in grid:
        hit = (np.minimum(u, u2) <= q + 1e-12) & (q - 1e-12 <= np.maximum(u, u2))
        du = u2 - u
        t = np.where(np.abs(du) > 1e-12, (q - u) / np.where(np.abs(du) > 1e-12, du, 1.0), 0.0)
        va = v + np.clip(t, 0.0, 1.0) * (v2 - v)
        vb = np.where(np.abs(du) > 1e-12, va, v2)
        lo = min(va[hit].min(), vb[hit].min())
        hi = max(va[hit].max(), vb[hit].max())
        best = max(best, hi - lo)
    return best


def _odd_shapes():
    yy, xx = np.mgrid[0:300, 0:300]
    crescent = ((xx - 150) ** 2 + (yy - 150) ** 2 <= 100 ** 2) & ~((xx - 190) ** 2 + (yy - 150) ** 2 <= 90 ** 2)
    th = np.arctan2(yy - 150, xx - 150)
    star = np.hypot(xx - 150, yy - 150) <= 60 + 45 * np.cos(5 * th)
    whisker = ellipse(200, 260, 100.3, 99.6, 60, 28, 25)             # 한 픽셀 폭의 가지: 윤곽이 되돌아온다
    whisker[100, 140:255] = True
    whisker[20:100, 100] = True
    ring = ellipse(200, 200, 100, 100, 70, 50, 20) & ~ellipse(200, 200, 100, 100, 30, 20, 20)
    return {"crescent": crescent, "star": star, "whisker": whisker, "ring": ring}


@pytest.mark.parametrize("name", ["crescent", "star", "whisker", "ring"])
def test_a_rule2_vertex_positions_do_not_miss_the_maximum(name):
    m = _odd_shapes()[name]
    r = one(m)
    p0, p1 = r["SG_draw"]["L"]
    assert r["SG_W"] == pytest.approx(_dense_max_chord(m, p0, p1), abs=1e-7)


# ---- 그림용 좌표(SG_draw)가 값과 맞는가, 좌표 방식이 OpenCV(정수 = 픽셀 중심)인가
@pytest.mark.parametrize("ang", [0, 20, 73, 140])
def test_a_draw_coordinates_agree_with_values(ang):
    m = asym_grain(420, 420, 210.2, 209.7, 86, 44, 34, 0.30, ang)
    r = one(m)
    d = r["SG_draw"]
    (lx0, ly0), (lx1, ly1) = d["L"]
    (wx0, wy0), (wx1, wy1) = d["W"]
    assert math.hypot(lx1 - lx0, ly1 - ly0) == pytest.approx(r["SG_L"], abs=1e-9)
    assert math.hypot(wx1 - wx0, wy1 - wy0) == pytest.approx(r["SG_W"], abs=1e-9)
    assert (lx1 - lx0) * (wx1 - wx0) + (ly1 - ly0) * (wy1 - wy0) == pytest.approx(0.0, abs=1e-6)   # 수직
    ix, iy = d["IS"]
    cross_l = (lx1 - lx0) * (iy - ly0) - (ly1 - ly0) * (ix - lx0)
    cross_w = (wx1 - wx0) * (iy - wy0) - (wy1 - wy0) * (ix - wx0)
    assert cross_l == pytest.approx(0.0, abs=1e-6) and cross_w == pytest.approx(0.0, abs=1e-6)   # 두 선 위의 점
    assert math.hypot(ix - d["CG"][0], iy - d["CG"][1]) == pytest.approx(r["SG_DS"], abs=1e-9)
    # 길이 선의 끝점은 물체 픽셀이다(픽셀 중심 좌표라 정수이고, 반 픽셀 밀리지 않았다)
    for x, y in d["L"]:
        assert x == int(x) and y == int(y) and m[int(y), int(x)]
    # CG 는 윤곽점의 평균이다(넓이 중심이 아니다)
    u8 = np.pad(m.astype(np.uint8), 1)
    cs, _ = cv2.findContours(u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    assert d["CG"] == pytest.approx((max(cs, key=cv2.contourArea).reshape(-1, 2).mean(axis=0) - 1).tolist(), abs=1e-9)


def test_a_draw_coordinates_are_image_coordinates_not_crop():
    a = one(np.pad(ellipse(200, 200, 100.3, 99.6, 70, 30, 40), ((0, 0), (0, 0))))["SG_draw"]
    b = one(np.pad(ellipse(200, 200, 100.3, 99.6, 70, 30, 40), ((37, 5), (11, 90))))["SG_draw"]
    for key in ("L", "W"):
        for p, q in zip(a[key], b[key]):
            assert q == pytest.approx([p[0] + 11, p[1] + 37], abs=1e-9)
    for key in ("CG", "IS"):
        assert b[key] == pytest.approx([a[key][0] + 11, a[key][1] + 37], abs=1e-9)


# ---- 뒤집기·90도 돌리기: 길이·폭·넓이·둘레는 같아야 한다(DS 는 동률 규칙 때문에 달라질 수 있어 보지 않는다)
@pytest.mark.parametrize("ang", [0, 20, 73])
def test_a_flip_and_rot90_keep_size_values(ang):
    m = asym_grain(420, 420, 210.2, 209.7, 86, 44, 34, 0.30, ang)
    ref = one(m)
    for t in (m[::-1].copy(), m[:, ::-1].copy(), np.rot90(m).copy(), m.T.copy()):
        r = one(t)
        for k in ("SG_AS", "SG_L", "SG_W", "SG_LWR"):
            assert r[k] == pytest.approx(ref[k], abs=1e-9), k
        assert r["SG_PL"] == pytest.approx(ref["SG_PL"], abs=2e-3)


# ---- 물체 묶기와 번호
def test_a_mask_path_is_8_connected():
    m = np.zeros((40, 40), bool)
    m[5:20, 5:20] = True
    m[20:35, 20:35] = True                                          # 모서리로만 닿은 두 사각형
    assert len(measure_objects_sg(m)) == 1


def test_a_labels_keep_numbers_of_existing_columns():
    """labels=label_objects(mask) 를 넘기면 기존 열(measure_objects 의 'Label', ImageJ 순서)과 같은 번호로 잽니다.

    이 영상에서는 7장 코드에 mask 만 주면 cv2.connectedComponents 의 번호라 두 물체의 번호가 서로 바뀝니다.
    plantimg.sg 는 mask 만 주어도 ImageJ 순서입니다(C 묶음의 test_c_mask_path_numbers_follow_imagej_order).
    """
    m = np.zeros((12, 20), bool)
    m[1:6, 2:7] = True                                              # 첫 픽셀 (y=1, x=2)
    m[0:5, 10:15] = True                                            # 첫 픽셀 (y=0, x=10): ImageJ 순서로 1번
    old = {r["Label"]: r for r in measure_objects(m)}
    new = {r["label"]: r for r in measure_objects_sg(m, labels=label_objects(m))}
    assert sorted(old) == sorted(new) == [1, 2]
    for k in (1, 2):                                                # ImageJ X, Y 는 픽셀 모서리 기준이라 반 픽셀 크다
        assert new[k]["SG_draw"]["CG"] == pytest.approx([old[k]["X"] - 0.5, old[k]["Y"] - 0.5], abs=1e-9)


@pytest.mark.parametrize("dtype", [np.uint8, np.uint16, np.int32, np.int64])
def test_a_labels_dtype(dtype):
    m = np.zeros((60, 150), bool)
    m[5:55, 5:70] = ellipse(50, 65, 32, 25, 28, 14, 20)
    m[5:55, 80:145] = ellipse(50, 65, 32, 25, 25, 18, 100)
    lab = label_objects(m)
    want = measure_objects_sg(m, labels=lab)
    got = measure_objects_sg(m, labels=lab.astype(dtype))
    assert [r["label"] for r in got] == [1, 2]
    for a, b in zip(want, got):
        assert all(a[k] == b[k] for k in KEYS)


def test_a_adjacent_labels_are_measured_alone():
    """맞닿은 두 라벨(분리선 없이)도 번호마다 혼자 있는 것처럼 잰다."""
    lab = np.zeros((40, 80), np.int32)
    lab[10:30, 10:40] = 1
    lab[10:30, 40:70] = 2
    rows = {r["label"]: r for r in measure_objects_sg(None, labels=lab)}
    alone = np.zeros((40, 80), bool)
    alone[10:30, 10:40] = True
    for k in KEYS:
        assert rows[1][k] == one(alone)[k]


# ---- 잴 수 없는 물체(규칙 4)
@pytest.mark.parametrize("shape", ["h2", "diag2", "line", "diagline"])
def test_a_unmeasurable_rows_are_nan_and_keep_their_label(shape):
    m = np.zeros((30, 40), bool)
    m[3:20, 3:20] = True                                            # 잴 수 있는 물체 하나
    if shape == "h2":
        m[25, 30:32] = True
    elif shape == "diag2":
        m[24, 30] = m[25, 31] = True
    elif shape == "line":
        m[25, 22:38] = True
    else:
        for i in range(6):
            m[22 + i, 30 + i] = True
    rows = measure_objects_sg(m, labels=label_objects(m))
    assert [r["label"] for r in rows] == [1, 2]                     # 행을 빼지 않는다
    assert not math.isnan(rows[0]["SG_L"])
    assert all(math.isnan(rows[1][k]) for k in KEYS) and rows[1]["SG_draw"] is None


# ---- 까락·지경 제거
def test_a_remove_thin_parts_more():
    rng = np.random.default_rng(5)
    for _ in range(40):
        m = rng.random((40, 50)) > 0.45
        for kernel in ("rect", "disk"):
            for n in (1, 2, 5):
                out = remove_thin_parts(m, n, kernel)
                assert not (out & ~m).any()                         # 부분집합
                assert np.array_equal(remove_thin_parts(out, n, kernel), out)    # 두 번 해도 같다
    m = ellipse(120, 120, 60.2, 59.7, 40, 20, 30)
    m[60, 60:118] = True
    for conv in (lambda a: a.astype(np.uint8), lambda a: a.astype(np.uint8) * 255, lambda a: a.astype(np.int32) * 7):
        for kernel in ("rect", "disk"):
            assert np.array_equal(remove_thin_parts(conv(m), 2, kernel), remove_thin_parts(m, 2, kernel))
    assert np.array_equal(remove_thin_parts(m, 1, "disk"), remove_thin_parts(m, 1, "rect"))     # 세기 1 의 원판 = 3x3


def test_a_disk_element_is_radius_n_plus_half():
    """원판 요소는 중심에서 N + 0.5 안의 픽셀(지름 2N + 1). 한 점을 팽창해 요소 모양을 본다(scikit-image 의 disk(N) 보다 크다)."""
    for n, count in ((1, 9), (2, 21), (3, 37), (4, 69), (5, 97), (6, 137), (7, 177), (8, 225)):
        size = 2 * n + 5
        m = np.zeros((size, size), bool)
        yy, xx = np.ogrid[-(n + 2):n + 3, -(n + 2):n + 3]
        disc = xx * xx + yy * yy <= (n + 0.5) ** 2
        big = np.zeros((6 * n + 15, 6 * n + 15), bool)
        c = big.shape[0] // 2
        yy2, xx2 = np.ogrid[-c:c + 1, -c:c + 1]
        big |= xx2 * xx2 + yy2 * yy2 <= (2 * n + 2) ** 2            # 요소보다 넉넉히 큰 원: 열기 뒤에도 그대로여야 한다
        assert int(disc.sum()) == count
        one_px_short = np.zeros((4 * n + 9, 4 * n + 9), bool)
        k = one_px_short.shape[0] // 2
        one_px_short[k - n - 2:k + n + 3, k - n - 2:k + n + 3] = disc
        assert remove_thin_parts(one_px_short, n, "disk").sum() == count     # 요소와 같은 모양은 그대로 남는다
        one_px_short[k, k + n] = False                                       # 가로 끝 픽셀 하나를 빼면
        assert remove_thin_parts(one_px_short, n, "disk").sum() == 0         # 요소가 들어갈 자리가 없어 모두 사라진다


# ================================================================ B. 7장 코드 그대로면 실패(plantimg.sg 가 더한 것)
@pytest.mark.parametrize("bad", [0, -0.04, float("nan"), float("inf"), "0.04", True])
def test_b_mm_per_px_is_checked_like_measure_objects(bad):
    """기존 measure_objects 는 이런 축척에 ValueError 를 낸다. SG 도 같게."""
    m = ellipse(120, 120, 60.2, 59.7, 40, 20, 30)
    with pytest.raises(ValueError):
        measure_objects(m, mm_per_px=bad)
    with pytest.raises(ValueError):
        measure_objects_sg(m, mm_per_px=bad)


def test_b_label_in_two_pieces_raises_like_measure_labels():
    """번호 하나가 두 덩어리면 기존 measure_labels 는 ValueError 를 낸다. 참조 구현은 말없이 큰 덩어리만 잰다."""
    lab = np.zeros((60, 200), np.int32)
    e = ellipse(50, 80, 40, 25, 30, 15, 0)
    lab[5:55, 5:85][e] = 1
    lab[5:55, 110:190][e] = 1
    with pytest.raises(ValueError):
        measure_labels(lab)
    with pytest.raises(ValueError):
        measure_objects_sg(None, labels=lab)


def test_b_bad_shapes_raise_value_error_and_empty_is_empty():
    with pytest.raises(ValueError):
        measure_objects_sg(np.zeros((10, 10, 3), bool))
    assert measure_objects_sg(np.zeros((0, 0), bool)) == []
    with pytest.raises(ValueError):
        measure_objects_sg(None, labels=np.zeros((10, 10), np.float32))


def test_b_iterations_must_be_an_integer():
    m = np.zeros((9, 9), bool)
    with pytest.raises(ValueError):
        remove_thin_parts(m, 2.9)
    with pytest.raises(ValueError):
        remove_thin_parts(m, True)


def test_b_large_contour_is_fast_enough():
    """윤곽점이 약 3만 개인 물체(톱니 모양)가 3초 안에 끝납니다.

    2026-12-10 이 PC(Linux, Python 3.13) 에서 잰 값: 윤곽점 30,324개, 7장 코드 8.2초, plantimg.sg 0.03초.
    """
    import time
    size = 1900
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    th = np.arctan2(yy - size / 2, xx - size / 2)
    m = np.hypot(xx - size / 2, yy - size / 2) <= 800 + 60 * np.sign(np.sin(120 * th))
    cs, _ = cv2.findContours(np.pad(m.astype(np.uint8), 1), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    assert 25_000 <= max(len(c) for c in cs) <= 40_000                  # 윤곽점 약 3만 개
    t = time.perf_counter()
    r = one(m)
    assert time.perf_counter() - t < 3.0
    assert r["SG_L"] == pytest.approx(1720.0, abs=1.0)


# ================================================================ C. 이번에 더한 것
@pytest.fixture(scope="module")
def ref():
    """추가 명세 7장 코드(tools/reference/sg_reference.py)를 경로로 불러옵니다(tools 는 파이썬 패키지가 아닙니다)."""
    spec = importlib.util.spec_from_file_location("sg_reference_spec7", REF_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _same(a, b):
    """두 값이 비트까지 같은지(NaN 끼리는 같다고 봄). SG_draw 는 목록·dict 의 == 로 봅니다."""
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    return type(a) is type(b) and a == b


def _random_scene(rng, h, w):
    """타원, 다각형, 가는 선, 한 점, 얼룩을 영상 안팎에 흩어 놓은 마스크(가장자리에 닿는 물체와 닿지 않는 물체가 섞임)."""
    m = np.zeros((h, w), np.uint8)
    yy, xx = np.mgrid[0:h, 0:w]
    for _ in range(int(rng.integers(6, 18))):
        kind = int(rng.integers(0, 5))
        cx, cy = rng.uniform(-8, w + 8), rng.uniform(-8, h + 8)
        if kind == 0:
            a, b, th = rng.uniform(1.5, 30), rng.uniform(0.7, 15), rng.uniform(0, np.pi)
            u = (xx - cx) * np.cos(th) + (yy - cy) * np.sin(th)
            v = -(xx - cx) * np.sin(th) + (yy - cy) * np.cos(th)
            m[(u / a) ** 2 + (v / b) ** 2 <= 1] = 1
        elif kind == 1:
            k = int(rng.integers(3, 9))
            ang = np.sort(rng.uniform(0, 2 * np.pi, k))
            rad = rng.uniform(3, 22) * rng.uniform(0.3, 1.0, k)
            poly = np.stack([cx + rad * np.cos(ang), cy + rad * np.sin(ang)], 1).round().astype(np.int32)
            cv2.fillPoly(m, [poly], 1)
        elif kind == 2:
            x0, y0 = int(rng.integers(0, w)), int(rng.integers(0, h))
            m[y0:y0 + int(rng.integers(1, 4)), x0:x0 + int(rng.integers(1, 30))] = 1
        elif kind == 3:
            m[int(rng.integers(0, h)), int(rng.integers(0, w))] = 1
        else:
            r = rng.uniform(5, 20)
            m[(rng.random((h, w)) > 0.4) & ((xx - cx) ** 2 + (yy - cy) ** 2 <= r * r)] = 1
    return m.astype(bool)


def test_c_reference_same_values_random_masks(ref):
    """무작위 마스크의 물체 수백 개에서 plantimg.sg 와 7장 코드의 값·SG_draw 가 비트까지 같습니다.

    mask 경로는 번호 순서가 다르므로(7장 = connectedComponents, plantimg.sg = ImageJ) 물체를 픽셀로 맞춰서 봅니다.
    labels 경로는 같은 라벨 영상이면 순서까지 같습니다. 영상 가장자리에 닿지 않는 물체도 100개 넘게 들어 있습니다.
    """
    rng = np.random.default_rng(20261210)
    seen = inside = measurable = 0
    for _ in range(60):
        h, w = int(rng.integers(40, 160)), int(rng.integers(40, 160))
        m = _random_scene(rng, h, w)
        lab = label_objects(m)
        got = measure_objects_sg(m)
        want = ref.measure_objects_sg(m)
        assert len(got) == len(want) == int(lab.max())
        assert [r["label"] for r in got] == list(range(1, len(got) + 1))
        _, cc = cv2.connectedComponents(m.astype(np.uint8), connectivity=8)
        for rw in want:
            ys, xs = np.nonzero(cc == rw["label"])
            rg = got[int(lab[ys[0], xs[0]]) - 1]
            assert np.array_equal(lab == rg["label"], cc == rw["label"])          # 같은 물체
            for k in KEYS + ("SG_draw",):
                assert _same(rg[k], rw[k]), (k, rg[k], rw[k])
            seen += 1
            inside += bool(ys.min() > 0 and xs.min() > 0 and ys.max() < h - 1 and xs.max() < w - 1)
            measurable += not math.isnan(rg["SG_L"])
        got_l = measure_objects_sg(None, labels=lab)
        want_l = ref.measure_objects_sg(None, labels=lab)
        assert [r["label"] for r in got_l] == [r["label"] for r in want_l]
        for rg, rw in zip(got_l, want_l):
            for k in KEYS + ("SG_draw",):
                assert _same(rg[k], rw[k]), (k, rg[k], rw[k])
    assert seen >= 300 and inside >= 100 and measurable >= 150, (seen, inside, measurable)


def _contour_uv(mask, ref):
    """가장 큰 물체의 윤곽점으로 7장과 같은 U, V(길이 L 을 곱한 정수 좌표)를 만듭니다. 잴 수 없으면 None."""
    cs, _ = cv2.findContours(np.pad(mask.astype(np.uint8), 1), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)
    pts = c.reshape(-1, 2).astype(np.int64)
    pair = ref._length_pair(cv2.convexHull(c).reshape(-1, 2)) if len(pts) >= 3 else None
    if pair is None:
        return None
    p0, p1, _ = pair
    d = p1 - p0
    rel = pts - p0
    return rel[:, 0] * d[0] + rel[:, 1] * d[1], -rel[:, 0] * d[1] + rel[:, 1] * d[0]


def _blob_masks():
    """윤곽이 들쭉날쭉한 큰 물체들(흐린 잡음의 문턱값)과 동률이 많은 도형(직사각형, 정사각형, 십자, 빗살)."""
    rng = np.random.default_rng(11)
    out = []
    for i in range(12):
        size = int(rng.integers(60, 200))
        noise = ndimage.gaussian_filter(rng.random((size, size)), rng.uniform(1.5, 6))
        out.append(noise > np.quantile(noise, rng.uniform(0.3, 0.7)))
    out.append(_rect())
    sq = np.zeros((40, 40), bool)
    sq[5:35, 5:35] = True
    out.append(sq)
    plus = np.zeros((61, 61), bool)
    plus[29:32, 3:58] = True
    plus[3:58, 29:32] = True
    out.append(plus)
    comb = np.zeros((70, 90), bool)
    comb[5:65:4, 5:85] = True
    comb[5:65, 5:8] = True
    out.append(comb)
    return out


@pytest.mark.parametrize("chunk", [None, 1, 5, 97])
def test_c_fast_chord_equals_reference_chord(ref, monkeypatch, chunk):
    """폭 계산 함수만 떼어 7장 코드와 견줍니다. 돌려주는 네 값이 형까지 같습니다.

    chunk 를 작게 하면 (변, 위치) 쌍을 여러 묶음으로 나눠 계산하는 길도 지나갑니다(기본 묶음 크기에서는 이 도형들이
    한 묶음에 들어갑니다).
    """
    if chunk is not None:
        monkeypatch.setattr(sg, "_CHORD_CHUNK", chunk)
    checked = 0
    for m in _blob_masks():
        uv = _contour_uv(m, ref)
        if uv is None:
            continue
        got = sg._widest_perpendicular_chord(*uv)
        want = ref._widest_perpendicular_chord(*uv)
        assert got == want and [type(x) for x in got] == [type(x) for x in want]
        if chunk is not None:
            r = one(m) if len(measure_objects_sg(m)) == 1 else None
            if r is not None:
                assert _same(r["SG_W"], ref.measure_objects_sg(m)[0]["SG_W"])
        checked += 1
    assert checked >= 14


def test_c_mask_path_numbers_follow_imagej_order():
    """mask 만 주어도 번호는 measure_objects 의 'Label'(ImageJ 순서)과 같은 물체입니다(사용자 결정 2026-12-10).

    이 영상은 cv2.connectedComponents 순서와 ImageJ 순서가 다릅니다(7장 코드는 위의 두 물체의 번호가 바뀝니다.
    OpenCV 는 두 줄씩 묶어 훑기 때문입니다).
    """
    m = np.zeros((40, 60), bool)
    m[1:16, 4:20] = True                                            # 첫 픽셀 (y=1, x=4)
    m[0:15, 30:50] = True                                           # 첫 픽셀 (y=0, x=30): ImageJ 순서로 1번
    m[22:38, 2:12] = True
    m[25:30, 40:58] = True
    _, cc = cv2.connectedComponents(m.astype(np.uint8), connectivity=8)
    assert not np.array_equal(cc, label_objects(m))                 # 두 순서가 실제로 다른 영상
    old = measure_objects(m)
    new = measure_objects_sg(m)
    by_labels = measure_objects_sg(None, labels=label_objects(m))
    assert [r["Label"] for r in old] == [r["label"] for r in new] == [r["label"] for r in by_labels] == [1, 2, 3, 4]
    for o, a, b in zip(old, new, by_labels):
        assert a["SG_draw"]["CG"] == pytest.approx([o["X"] - 0.5, o["Y"] - 0.5], abs=1e-9)   # 직사각형: 윤곽점 평균 = 중심
        for k in KEYS + ("SG_draw",):
            assert _same(a[k], b[k])


def test_c_labels_input_checks():
    """labels 는 2차원 정수 배열만 받습니다. bool·음수 번호·3차원은 거절하고, 빈 배열은 [] 이며, mask 는 보지 않습니다."""
    lab = np.zeros((20, 30), np.int32)
    lab[2:8, 2:9] = 1
    lab[10:18, 12:25] = 3
    before = lab.copy()
    base = measure_objects_sg(None, labels=lab)
    assert np.array_equal(lab, before)                              # 입력을 바꾸지 않습니다
    assert [r["label"] for r in base] == [1, 3]
    # mask 는 보지 않습니다(모양이 달라도, 내용이 달라도)
    other = measure_objects_sg(np.ones((3, 3), bool), labels=lab)
    for a, b in zip(base, other):
        for k in KEYS + ("SG_draw",):
            assert _same(a[k], b[k])
    for dtype in (np.int8, np.uint32, np.uint64):
        got = measure_objects_sg(None, labels=lab.astype(dtype))
        assert [r["label"] for r in got] == [1, 3] and all(_same(a[k], b[k]) for a, b in zip(base, got) for k in KEYS)
    with pytest.raises(ValueError):
        measure_objects_sg(None, labels=lab > 0)                    # bool 은 정수형이 아닙니다
    neg = lab.copy()
    neg[0, 0] = -2
    with pytest.raises(ValueError):
        measure_objects_sg(None, labels=neg)
    with pytest.raises(ValueError):
        measure_objects_sg(None, labels=np.zeros((4, 5, 2), np.int32))
    with pytest.raises(ValueError):
        measure_objects_sg(None, labels=np.arange(6))
    assert measure_objects_sg(None, labels=np.zeros((0, 5), np.int32)) == []
    assert measure_objects_sg(None, labels=np.zeros((6, 5), np.int32)) == []


def test_c_large_label_numbers_keep_their_number():
    """번호가 아주 커도(500만) 그 번호 그대로 적고 값은 같습니다. 배경(0)이 없는 영상도 됩니다(measure_labels 와 같은 처리)."""
    lab = np.zeros((20, 30), np.int64)
    lab[2:8, 2:9] = 1
    lab[10:18, 12:25] = 3
    base = measure_objects_sg(None, labels=lab)
    big = np.where(lab == 3, 5_000_000, lab)
    before = big.copy()
    got = measure_objects_sg(None, labels=big)
    assert np.array_equal(big, before)
    assert [r["label"] for r in got] == [1, 5_000_000]
    for a, b in zip(base, got):
        for k in KEYS + ("SG_draw",):
            assert _same(a[k], b[k])
    no_bg = np.where(lab == 0, 7_000_000, lab)
    assert [r["label"] for r in measure_objects_sg(None, labels=no_bg)] == [1, 3, 7_000_000]
    split = big.copy()
    split[0:1, 25:30] = 5_000_000                                   # 큰 번호가 두 덩어리
    with pytest.raises(ValueError, match="5000000"):
        measure_objects_sg(None, labels=split)


def test_c_mask_input_checks_and_types():
    """mask 는 2차원만 받습니다. 0 이 아닌 곳이 물체이므로 uint8(255)·정수·실수 마스크도 bool 과 같은 값입니다."""
    m = asym_grain(200, 200, 100.2, 99.7, 60, 30, 24, 0.3, 35)
    want = one(m)
    for conv in (lambda a: a.astype(np.uint8) * 255, lambda a: a.astype(np.int32) * 3, lambda a: a.astype(np.float64)):
        got = one(conv(m))
        for k in KEYS + ("SG_draw",):
            assert _same(got[k], want[k])
    with pytest.raises(ValueError):
        measure_objects_sg(None)
    with pytest.raises(ValueError):
        measure_objects_sg(np.ones(10, bool))
    assert measure_objects_sg(np.zeros((0, 7), bool)) == []
    assert measure_objects_sg(np.zeros((7, 0), np.uint8)) == []


@pytest.mark.parametrize("good", [1, 0.5, np.float64(25.4 / 600), np.float32(0.04), np.int64(2)])
def test_c_mm_per_px_accepts_positive_numbers(good):
    """0 보다 큰 유한한 수는 파이썬·numpy 형 모두 받습니다(measure_objects 와 같은 규칙)."""
    m = ellipse(120, 120, 60.2, 59.7, 40, 20, 30)
    px, mm = one(m), one(m, mm_per_px=good)
    s = float(good)
    for k in ("SG_PL", "SG_L", "SG_W", "SG_DS"):
        assert mm[k] == pytest.approx(px[k] * s, rel=1e-12)
    assert mm["SG_AS"] == pytest.approx(px["SG_AS"] * s * s, rel=1e-12)
    assert mm["SG_LWR"] == px["SG_LWR"] and mm["SG_CS"] == px["SG_CS"]
    measure_objects(m, mm_per_px=good)                              # 기존 함수도 받습니다


def test_c_remove_thin_parts_input_checks():
    """세기는 0 이상의 정수(numpy 정수 포함)만, 요소 모양은 'rect'·'disk' 글자만, mask 는 2차원만 받습니다. 빈 배열은 빈 배열입니다."""
    m = ellipse(60, 60, 30.2, 29.7, 20, 12, 30)
    m[30, 30:59] = True
    assert np.array_equal(remove_thin_parts(m, np.int64(2), "disk"), remove_thin_parts(m, 2, "disk"))
    assert np.array_equal(remove_thin_parts(m, np.uint8(3)), remove_thin_parts(m, 3, "rect"))
    for bad in (2.0, 2.5, "2", None, True, False, np.bool_(True), np.float64(2.0)):
        with pytest.raises(ValueError):
            remove_thin_parts(m, bad)
    for bad in ("cross", "RECT", "Disk", None, b"rect", 3):
        with pytest.raises(ValueError):
            remove_thin_parts(m, 2, bad)
    with pytest.raises(ValueError):
        remove_thin_parts(m, -3, "disk")
    with pytest.raises(ValueError):
        remove_thin_parts(np.zeros((5, 5, 3), bool), 1)
    with pytest.raises(ValueError):
        remove_thin_parts(np.zeros(5, bool), 1)
    for n in (0, 3):
        for kernel in ("rect", "disk"):
            e = remove_thin_parts(np.zeros((0, 4), np.uint8), n, kernel)
            assert e.dtype == bool and e.shape == (0, 4)
    # 세기 0 도 새 배열(입력과 메모리를 같이 쓰지 않음)
    out = remove_thin_parts(m, 0)
    assert not np.shares_memory(out, m)


def test_c_remove_thin_parts_same_as_reference(ref):
    """무작위 마스크, 두 요소 모양, 세기 0~15 에서 7장 코드와 결과가 같습니다(세기 범위는 사용자 결정 2026-12-10)."""
    rng = np.random.default_rng(3)
    masks = [rng.random((40, 50)) > t for t in (0.3, 0.5, 0.7)]
    masks.append(awned(200, 260, 130.2, 99.7, 60, 26, 25, awn_len=50.0))
    for m in masks:
        for kernel in ("rect", "disk"):
            for n in range(0, 16):
                got = remove_thin_parts(m, n, kernel)
                want = ref.remove_thin_parts(m, n, kernel)
                assert got.dtype == bool and np.array_equal(got, want), (kernel, n)


def awned(h, w, cx, cy, a, b, angle_deg, awn_len=60.0, awn_w=3.0, ped_len=10.0, ped_w=7.0):
    """뾰족한 낟알 + 한쪽 끝의 까락 + 반대쪽 끝의 지경 토막(8장 시험의 도형과 같은 식)."""
    u, v = _uv(h, w, cx, cy, angle_deg)
    t = u / a
    body = (np.abs(t) <= 1.0) & (np.abs(v) <= b * (1.0 - t ** 2))
    awn = (u >= a - 6.0) & (u <= a + awn_len) & (np.abs(v) <= awn_w / 2.0)
    ped = (u <= -a + 6.0) & (u >= -a - ped_len) & (np.abs(v) <= ped_w / 2.0)
    return body | awn | ped


def test_c_rect_removes_wider_diagonal_bands():
    """정사각형 요소는 비스듬한 부분을 더 넓은 것까지 지웁니다: 세기 3 에서 45도 폭 8 띠는 'rect' 만 지웁니다(0도 띠는 둘 다 남김)."""
    yy, xx = np.mgrid[0:200, 0:200].astype(np.float64)
    for ang, rect_gone in ((0, False), (45, True)):
        th = np.deg2rad(ang)
        u = (xx - 100) * np.cos(th) + (yy - 100) * np.sin(th)
        v = -(xx - 100) * np.sin(th) + (yy - 100) * np.cos(th)
        band = (np.abs(v) <= 4.0) & (np.abs(u) <= 70)
        assert bool(remove_thin_parts(band, 3, "rect").sum() == 0) is rect_gone
        assert remove_thin_parts(band, 3, "disk").sum() >= 0.95 * band.sum()


@pytest.mark.parametrize("kernel", ["rect", "disk"])
def test_c_remove_thin_parts_image_border_is_spec7_behaviour(kernel):
    """공개 함수의 영상 테두리 동작은 추가 명세 7장 코드 그대로입니다: 침식할 때 영상 밖을 물체로 봅니다.

    그래서 테두리를 따라 붙은 폭 3 띠는 세기 2 에서도 남고, 한 픽셀 안쪽으로 옮긴 같은 띠는 사라집니다.
    테두리에 수직으로 닿은 까락은 지워집니다. 처리 흐름(SG 2단계에서 넣은 plantimg/pipeline.py)은 영상 밖을 배경으로
    보도록 덧대어 부릅니다.
    """
    top = np.zeros((40, 60), bool)
    top[0:3, 5:55] = True
    inner = np.zeros((40, 60), bool)
    inner[1:4, 5:55] = True
    left = np.zeros((60, 40), bool)
    left[5:55, 0:3] = True
    whisker = np.zeros((40, 60), bool)
    whisker[20:23, 0:30] = True
    assert remove_thin_parts(top, 2, kernel).sum() >= 0.95 * top.sum()
    assert remove_thin_parts(left, 2, kernel).sum() >= 0.95 * left.sum()
    assert remove_thin_parts(inner, 2, kernel).sum() == 0
    assert remove_thin_parts(whisker, 2, kernel).sum() == 0
    # 영상 밖에 배경 한 줄을 덧대면 테두리 띠도 지워집니다(처리 흐름이 쓸 방법)
    padded = remove_thin_parts(np.pad(top, 1), 2, kernel)[1:-1, 1:-1]
    assert padded.sum() == 0


def test_c_error_messages_are_polite_korean():
    """오류 글은 존댓말이고(…니다 / …주십시오), 한국어 Windows 콘솔(cp949)로 내보낼 수 있습니다."""
    m = ellipse(40, 40, 20.2, 19.7, 12, 6, 30)
    lab = np.zeros((20, 30), np.int32)
    lab[2:5, 2:5] = 1
    lab[10:14, 20:25] = 1
    neg = np.zeros((5, 5), np.int32)
    neg[1, 1] = -1
    calls = [
        lambda: measure_objects_sg(m, mm_per_px=0),
        lambda: measure_objects_sg(m, mm_per_px="0.04"),
        lambda: measure_objects_sg(np.zeros((4, 4, 3), bool)),
        lambda: measure_objects_sg(None, labels=np.zeros((4, 4), np.float32)),
        lambda: measure_objects_sg(None, labels=np.zeros((4, 4), bool)),
        lambda: measure_objects_sg(None, labels=np.zeros((4, 4, 2), np.int32)),
        lambda: measure_objects_sg(None, labels=neg),
        lambda: measure_objects_sg(None, labels=lab),
        lambda: remove_thin_parts(m, 1.5),
        lambda: remove_thin_parts(m, -1),
        lambda: remove_thin_parts(m, 1, "cross"),
        lambda: remove_thin_parts(np.zeros((3, 3, 3), bool), 1),
    ]
    for call in calls:
        with pytest.raises(ValueError) as info:
            call()
        text = str(info.value)
        assert ("니다" in text or "주십시오" in text) and any("가" <= ch <= "힣" for ch in text), text
        text.encode("cp949")
    with pytest.raises(ValueError, match="2 덩어리"):
        measure_objects_sg(None, labels=lab)


def test_c_constants_follow_spec_and_user_decisions():
    """SG_VALUE_KEYS 는 7장 그대로, 결과표 여섯 열의 순서와 까락·지경 제거 기본값은 사용자 결정(2026-12-10)대로입니다."""
    assert sg.SG_VALUE_KEYS == KEYS
    assert sg.SG_TABLE_KEYS == ("SG_L", "SG_W", "SG_LWR", "SG_AS", "SG_PL", "SG_CS")     # 길이, 폭, 장폭비, 면적, 둘레, 원형도
    assert "SG_DS" not in sg.SG_TABLE_KEYS and set(sg.SG_TABLE_KEYS) < set(sg.SG_VALUE_KEYS)
    assert sg.THIN_KERNELS == ("rect", "disk")
    assert sg.THIN_DEFAULT_KERNEL == "disk" and sg.THIN_MAX_ITERATIONS == 15
    r = one(ellipse(60, 60, 30.2, 29.7, 20, 10, 30))
    assert list(r) == ["label"] + list(KEYS) + ["SG_draw"]          # 반환 행의 키와 순서
    assert sorted(r["SG_draw"]) == ["CG", "IS", "L", "W"]


def _spec_block(text, heading):
    start = text.index(heading)
    begin = text.index("```python\n", start) + len("```python\n")
    end = text.index("\n```\n", begin)
    return text[begin:end + 1]


def test_c_spec_code_blocks_are_kept_literally():
    """추가 명세 7장 코드 = tools/reference/sg_reference.py, 8장 코드 = tests/unit/test_sg_shape.py(글자 그대로, 고치지 않음)."""
    text = SPEC_PATH.read_text(encoding="utf-8")
    assert REF_PATH.read_bytes().decode("utf-8") == _spec_block(text, "\n## 7. 참조 구현\n")
    test_path = ROOT / "tests" / "unit" / "test_sg_shape.py"
    assert test_path.read_bytes().decode("utf-8") == _spec_block(text, "\n## 8. 완료 기준 테스트\n")
