"""plantimg.measure.outline_polygons(2026-12-09 더함, docs/PHASE4_PLAN.md 3장 '윤곽 자료').

약속: outline_polygons(labels) -> {라벨 번호(int): (xs, ys)}. xs, ys 는 int32 1차원 배열, 원본 영상 좌표의 픽셀 모서리
정수 좌표(픽셀 (c, r) 은 [c, c+1) × [r, r+1)), 바깥 윤곽만, 닫힌 다각형(마지막 꼭짓점 다음은 첫 꼭짓점), 라벨 0 없음.

기대값의 출처
- 넓이: 다각형 넓이(신발끈 공식)와 scipy.ndimage.binary_fill_holes 로 채운 픽셀 수. 구멍 없는 물체는 픽셀 수와 같습니다.
- 안팎: 픽셀 중심이 다각형 안인지(짝홀 규칙, 이 시험 안에서 따로 짬) = 그 물체를 구멍까지 채운 모양.
- 둘레: 같은 윤곽으로 ImageJ 둘레를 다시 센 값 = measure_labels 의 Perim.(계측과 같은 윤곽인지).
- 번호 자리(경계에서 가장 먼 점)는 이 함수가 아니라 화면 서버(viewer)가 정하므로 여기서 보지 않습니다.
"""

import math
import os
import importlib.util

import numpy as np
import pytest
from scipy import ndimage

from plantimg._measure_imagej import traced_perimeter_parts
from plantimg.measure import __all__ as measure_all
from plantimg.measure import label_objects, measure_labels, outline_polygons
from plantimg.pipeline import separate_objects

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def shoelace(xs, ys):
    x = xs.astype(np.float64)
    y = ys.astype(np.float64)
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def inside_centres(xs, ys, shape):
    """픽셀 중심 (c + 0.5, r + 0.5) 이 다각형 안인지(짝홀 규칙). 꼭짓점이 정수라 중심은 변 위에 오지 않습니다."""
    h, w = shape
    py = np.arange(h)[:, None] + 0.5
    px = np.arange(w)[None, :] + 0.5
    inside = np.zeros(shape, dtype=bool)
    x0, y0 = xs.astype(np.float64), ys.astype(np.float64)
    x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
    for a, b, c, d in zip(x0, y0, x1, y1):
        if b == d:
            continue                                   # 가로 변은 세로 반직선과 만나지 않음
        lo, hi = min(b, d), max(b, d)
        cross_y = (py > lo) & (py < hi)
        x_at = a + (py - b) * (c - a) / (d - b)
        inside ^= cross_y & (px < x_at)
    return inside


def ell(shape, cx, cy, a, b, deg=0.0):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x = xx + 0.5 - cx
    y = yy + 0.5 - cy
    t = math.radians(deg)
    u = x * math.cos(t) + y * math.sin(t)
    v = -x * math.sin(t) + y * math.cos(t)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def check_contract(labels, polys):
    present = sorted(int(v) for v in np.unique(labels) if v != 0)
    assert list(polys) == present
    for k, (xs, ys) in polys.items():
        assert isinstance(k, int)
        assert xs.dtype == np.int32 and ys.dtype == np.int32
        assert xs.ndim == 1 and ys.ndim == 1 and xs.shape == ys.shape and xs.size >= 4
        # 닫힌 다각형: 첫 꼭짓점을 끝에 다시 넣지 않고, 이웃 꼭짓점(끝 → 처음 포함)은 가로나 세로로만 이어짐
        assert not (xs[0] == xs[-1] and ys[0] == ys[-1])
        dx = np.diff(np.append(xs, xs[0]))
        dy = np.diff(np.append(ys, ys[0]))
        assert np.all((dx == 0) != (dy == 0))


def test_공개_이름에_있다():
    assert "outline_polygons" in measure_all
    for name in ("label_objects", "measure_labels", "measure_objects"):
        assert name in measure_all                    # 있던 이름은 그대로


def test_1픽셀_물체는_한_변_1인_정사각형이다():
    lab = np.zeros((6, 7), dtype=np.int32)
    lab[2, 4] = 3
    polys = outline_polygons(lab)
    check_contract(lab, polys)
    xs, ys = polys[3]
    assert set(zip(xs.tolist(), ys.tolist())) == {(4, 2), (5, 2), (5, 3), (4, 3)}
    assert len(xs) == 4 and shoelace(xs, ys) == 1.0


def test_좌표는_원본_영상_좌표이고_경계_상자와_맞는다():
    shape = (90, 130)
    lab = np.zeros(shape, dtype=np.int32)
    lab[ell(shape, 30, 25, 14, 8, 20)] = 1
    lab[ell(shape, 95, 60, 20, 11, 70)] = 2
    lab[80:90, 120:130] = 3                          # 오른쪽 아래 모서리에 닿은 물체
    polys = outline_polygons(lab)
    check_contract(lab, polys)
    for k, (sy, sx) in enumerate(ndimage.find_objects(lab), start=1):
        xs, ys = polys[k]
        assert (int(xs.min()), int(xs.max())) == (sx.start, sx.stop)
        assert (int(ys.min()), int(ys.max())) == (sy.start, sy.stop)
        # 꼭짓점마다 둘레 네 픽셀 가운데 하나는 그 물체입니다
        padded = np.pad(lab == k, 1)
        for x, y in zip(xs.tolist(), ys.tolist()):
            assert padded[y:y + 2, x:x + 2].any(), (k, x, y)
    assert set(zip(*[a.tolist() for a in polys[3]])) == {(120, 80), (130, 80), (130, 90), (120, 90)}


def test_구멍_없는_물체는_다각형_넓이가_픽셀_수와_같고_안팎이_맞는다():
    rng = np.random.default_rng(1209)
    shape = (160, 200)
    for _ in range(8):
        mask = np.zeros(shape, dtype=bool)
        for _ in range(12):
            mask |= ell(shape, rng.uniform(0, shape[1]), rng.uniform(0, shape[0]), rng.uniform(0.6, 18),
                        rng.uniform(0.6, 10), rng.uniform(0, 180))
        mask = ndimage.binary_fill_holes(mask)
        lab = label_objects(mask)
        polys = outline_polygons(lab)
        check_contract(lab, polys)
        for k, (xs, ys) in polys.items():
            obj = lab == k
            assert shoelace(xs, ys) == float(obj.sum()), k
            assert np.array_equal(inside_centres(xs, ys, shape), obj), k


def test_구멍이_있으면_바깥_윤곽만이다():
    shape = (80, 80)
    ring = ell(shape, 40, 40, 30, 25) & ~ell(shape, 40, 40, 15, 12)
    dot = ell(shape, 40, 40, 4, 4)                      # 구멍 안의 다른 물체
    lab = np.zeros(shape, dtype=np.int32)
    lab[ring] = 1
    lab[dot] = 2
    polys = outline_polygons(lab)
    check_contract(lab, polys)
    xs, ys = polys[1]
    filled = ndimage.binary_fill_holes(ring)
    assert shoelace(xs, ys) == float(filled.sum()) > float(ring.sum())
    assert np.array_equal(inside_centres(xs, ys, shape), filled)
    xs2, ys2 = polys[2]
    assert shoelace(xs2, ys2) == float(dot.sum())


def test_맞닿은_물체는_각자의_윤곽이다():
    shape = (60, 120)
    mask = ell(shape, 40, 30, 22, 14) | ell(shape, 78, 30, 22, 14)
    res = separate_objects(mask, "종자", {"split": True, "min_area_px": 0, "exclude_edges": False})
    assert res["n_objects"] == 2
    lab = res["labels"]
    polys = outline_polygons(lab)
    check_contract(lab, polys)
    for k, (xs, ys) in polys.items():
        assert np.array_equal(inside_centres(xs, ys, shape), ndimage.binary_fill_holes(lab == k))


def test_계측과_같은_윤곽이다_둘레가_measure_labels_와_같다():
    rng = np.random.default_rng(7)
    shape = (120, 160)
    mask = np.zeros(shape, dtype=bool)
    for _ in range(15):
        mask |= ell(shape, rng.uniform(0, shape[1]), rng.uniform(0, shape[0]), rng.uniform(1, 16),
                    rng.uniform(1, 9), rng.uniform(0, 180))
    lab = label_objects(mask)
    polys = outline_polygons(lab)
    rows = measure_labels(lab)
    assert [r["Label"] for r in rows] == list(polys)
    for r in rows:
        xs, ys = polys[r["Label"]]
        sdx, sdy, nc = traced_perimeter_parts(xs, ys)
        assert sdx + sdy - nc * ((1.0 + 1.0) - math.sqrt(2.0)) == r["Perim."], r["Label"]


def test_합성_현미_장면():
    spec = importlib.util.spec_from_file_location("phase3_qa_for_outlines", os.path.join(ROOT, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    rgb, _ = tool.make_seed_scan()
    from plantimg.api import analyze_image
    res = analyze_image(rgb, auto=True, mm_per_px=25.4 / 600, settings={"split": True})
    lab = res["labels"]
    before = lab.copy()
    polys = outline_polygons(lab)
    assert np.array_equal(lab, before)                 # 입력을 바꾸지 않음
    check_contract(lab, polys)
    assert len(polys) == 40
    for k, (xs, ys) in polys.items():
        assert shoelace(xs, ys) == float(res["objects"][k - 1]["area_px"]), k      # 구멍 메움 뒤라 구멍 없음


def test_빈_영상과_배경만():
    assert outline_polygons(np.zeros((0, 5), dtype=np.int32)) == {}
    assert outline_polygons(np.zeros((4, 5), dtype=np.int32)) == {}


def test_bool_과_여러_정수_자료형():
    m = np.zeros((5, 5), dtype=bool)
    m[1:3, 1:4] = True
    for arr in (m, m.astype(np.uint8), m.astype(np.uint16), m.astype(np.int64)):
        polys = outline_polygons(arr)
        assert list(polys) == [1] and shoelace(*polys[1]) == 6.0


def test_아주_큰_번호도_원래_번호로_돌려준다():
    lab = np.zeros((10, 10), dtype=np.int64)
    lab[1:3, 1:3] = 5_000_000
    lab[6, 6] = 7
    polys = outline_polygons(lab)
    assert list(polys) == [7, 5_000_000]
    assert shoelace(*polys[5_000_000]) == 4.0 and shoelace(*polys[7]) == 1.0


@pytest.mark.parametrize("bad, words", [
    (np.zeros((3, 3, 3), dtype=np.int32), "2차원"),
    (np.zeros((3, 3), dtype=np.float32), "정수"),
    (np.array([[0, -1], [0, 0]], dtype=np.int32), "음수"),
])
def test_잘못된_입력은_ValueError(bad, words):
    with pytest.raises(ValueError, match=words):
        outline_polygons(bad)


def test_떨어진_두_덩어리인_번호는_ValueError():
    lab = np.zeros((6, 6), dtype=np.int32)
    lab[0, 0] = 1
    lab[4, 4] = 1
    with pytest.raises(ValueError, match="덩어리"):
        outline_polygons(lab)
