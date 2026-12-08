"""plantimg.pipeline 의 구멍 처리 V-D4-01(2026-12-08): ImageJ 'Include holes' 방식 + 테두리 예외 하나.

규칙(plantimg/pipeline.py 첫머리 '기본 순서' 3)): 구멍 메우기를 켜면 물체 A 의 바깥 윤곽 안(자기 구멍 H(A) = A 하나만
벽으로 보고 4-연결로 영상 밖에 닿지 못하는 A 아닌 픽셀)을 모두 A 로 칩니다. H(A) 안의 다른 물체는 크기와 상관없이
A 에 흡수되고 따로 세지 않습니다. 예외 하나: 가장자리 제외가 켜져 있고 A 가 영상 테두리에 닿으면(빠질 물체),
다른 물체가 든 구멍 조각은 메우지 않고 그 물체를 풀어 줍니다(따로 판정).

기대값의 출처
- 합성 마스크를 만들 때 아는 픽셀 수와, 구현과 따로 쓴 정의 scipy.ndimage.binary_fill_holes(벽은 그 물체 하나)로
  센 픽셀 수입니다. ImageJ 1.54p 의 실제 실행과의 대조는 tests/crosscheck/test_imagej_include_holes.py 에 있습니다.
- '고치기 전과 같음'을 지키는 시험(시범 세 장, synth.py 장면)의 값은 고치기 전 판(a3d1889)에서 실행해 센 것입니다.
"""

import importlib.util
import json
import math
import os

import numpy as np
import pytest
from scipy import ndimage

import plantimg.pipeline as pipeline
from plantimg.measure import label_objects, measure_labels, measure_objects
from plantimg.pipeline import ORDER_DESCRIPTION, separate_objects

DPIS = (300, 600, 1200, None)
S8 = np.ones((3, 3), dtype=bool)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def mmpp(dpi):
    return None if dpi is None else 25.4 / dpi


def ell(shape, cx, cy, a, b, deg=0.0):
    """픽셀 중심이 타원 안(경계 포함)이면 True."""
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x = xx + 0.5 - cx
    y = yy + 0.5 - cy
    t = math.radians(deg)
    u = x * math.cos(t) + y * math.sin(t)
    v = -x * math.sin(t) + y * math.cos(t)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def disc(shape, cx, cy, r):
    return ell(shape, cx, cy, r, r)


def blob_n(shape, cx, cy, n):
    """(cx, cy) 에 가장 가까운 픽셀 중심 n 개(동률은 행·열 순서)로 만든 덩어리. 정확히 n px."""
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    d = (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2
    idx = np.argsort(d.ravel(), kind="stable")[:n]
    out = np.zeros(shape, dtype=bool)
    out.ravel()[idx] = True
    return out


def isolated_inside(inner, hole):
    """inner 가 hole 안에 있고, hole 밖 픽셀과 8-이웃으로 맞닿지 않는지."""
    return not (ndimage.binary_dilation(inner, structure=S8) & ~hole).any()


def areas(result):
    return [o["area_px"] for o in result["objects"]]


def filled_area(mask):
    """정의: 마스크를 영상 밖과 4-연결로 이어지지 않은 배경까지 채운 픽셀 수(구현과 따로 계산)."""
    return int(ndimage.binary_fill_holes(mask).sum())


def check_labels(result):
    """지켜야 할 약속: 서로 다른 라벨은 8-이웃으로 맞닿지 않고, 번호는 래스터 순서이며,
    measure_labels(labels) == measure_objects(labels > 0) 입니다."""
    lab = result["labels"]
    assert lab.dtype == np.int32
    for a, b in ((lab[:, :-1], lab[:, 1:]), (lab[:-1, :], lab[1:, :]),
                 (lab[:-1, :-1], lab[1:, 1:]), (lab[:-1, 1:], lab[1:, :-1])):
        assert not ((a > 0) & (b > 0) & (a != b)).any(), "서로 다른 라벨이 8-이웃으로 맞닿았습니다"
    assert np.array_equal(label_objects(lab > 0), lab), "번호가 래스터 순서가 아닙니다"
    assert measure_labels(lab) == measure_objects(lab > 0)


# ---------------------------------------------------------------------------
# V-D4-01 회귀: 반사광 구멍 안의 먼지
# ---------------------------------------------------------------------------

def grain_dust_scene(hole_d, dust_px):
    """낟알(타원 반축 80 × 40) + 반사광 구멍(지름 hole_d) + 구멍 한가운데 먼지 dust_px px."""
    shape = (170, 210)
    grain = ell(shape, 100.3, 80.2, 80, 40, 20)
    hole = disc(shape, 108.2, 78.4, hole_d / 2.0)
    assert not (hole & ~ndimage.binary_erosion(grain, structure=S8, iterations=2)).any()
    dust = blob_n(shape, 108.2, 78.4, dust_px)
    assert int(dust.sum()) == dust_px and isolated_inside(dust, hole)
    return (grain & ~hole) | dust, grain, hole, dust


SCENES_A = [(24, 25), (24, 60), (24, 208), (44, 25), (44, 60), (44, 208)]


@pytest.mark.parametrize("hole_d, dust_px", SCENES_A)
@pytest.mark.parametrize("split", [False, True])
def test_V_D4_01_구멍_안_먼지는_dpi_와_상관없이_낟알_넓이에_들어간다(hole_d, dust_px, split):
    # 고치기 전: 먼지가 그 dpi 의 문턱 이상이면 물체 2개(구멍을 메우지 않은 낟알 + 먼지). 208 px 이면 모든 dpi 에서.
    mask, grain, hole, dust = grain_dust_scene(hole_d, dust_px)
    full = filled_area(mask)
    assert full == int(grain.sum())
    for dpi in DPIS:
        r = separate_objects(mask, "종자", {"split": split}, mm_per_px=mmpp(dpi))
        assert areas(r) == [full], dpi
        assert r["labels"][grain].all() and not r["labels"][~grain].any(), dpi
        assert r["counts"]["absorbed_objects"] == (0 if r["counts"]["specks_removed"] else 1), dpi
        check_labels(r)


@pytest.mark.parametrize("hole_d, dust_px", SCENES_A)
@pytest.mark.parametrize("split", [False, True])
def test_V_D4_01_라벨_영상은_네_dpi_에서_똑같다(hole_d, dust_px, split):
    mask = grain_dust_scene(hole_d, dust_px)[0]
    labels = [separate_objects(mask, "종자", {"split": split}, mm_per_px=mmpp(dpi))["labels"] for dpi in DPIS]
    for dpi, lab in zip(DPIS[1:], labels[1:]):
        assert np.array_equal(lab, labels[0]), dpi


# ---------------------------------------------------------------------------
# 고리 안의 물체, 겹 고리
# ---------------------------------------------------------------------------

def ring_scene():
    shape = (200, 200)
    ring = disc(shape, 100, 100, 60) & ~disc(shape, 100, 100, 45)
    inner = ell(shape, 100, 100, 20, 12, 30)
    return ring, inner


@pytest.mark.parametrize("split", [False, True])
def test_종자_레시피에서_고리_안의_물체는_고리에_흡수된다(split):
    ring, inner = ring_scene()
    mask = ring | inner
    full = ndimage.binary_fill_holes(mask)
    r = separate_objects(mask, "종자", {"split": split})
    assert areas(r) == [int(full.sum())]
    assert r["labels"][full].all() and int((r["labels"] > 0).sum()) == int(full.sum())
    assert r["counts"]["absorbed_objects"] == 1 and r["counts"]["absorbed_px"] == int(inner.sum())
    assert r["excluded"] == []
    check_labels(r)


def test_줄기_단면_레시피에서는_고리와_안쪽_물체를_따로_센다():
    # 지키는 시험(고치기 전후 모두 통과): 구멍 메우기를 끈 레시피는 바뀌지 않습니다.
    ring, inner = ring_scene()
    r = separate_objects(ring | inner, "줄기 단면")
    assert areas(r) == [int(ring.sum()), int(inner.sum())]
    check_labels(r)


def nested_rings():
    shape = (200, 200)
    a = disc(shape, 100, 100, 80) & ~disc(shape, 100, 100, 68)
    b = disc(shape, 100, 100, 50) & ~disc(shape, 100, 100, 38)
    c = disc(shape, 100, 100, 15)
    return a, b, c


def test_겹_고리는_종자_레시피에서_가장_바깥_고리_하나다():
    a, b, c = nested_rings()
    mask = a | b | c
    r = separate_objects(mask, "종자")
    assert areas(r) == [filled_area(a)] and filled_area(a) == filled_area(mask)
    assert r["counts"]["absorbed_objects"] == 2
    assert r["counts"]["absorbed_px"] == int(b.sum()) + int(c.sum())
    check_labels(r)


def test_겹_고리는_줄기_단면_레시피에서_셋이다():
    # 지키는 시험(고치기 전후 모두 통과)
    a, b, c = nested_rings()
    r = separate_objects(a | b | c, "줄기 단면")
    assert areas(r) == [int(a.sum()), int(b.sum()), int(c.sum())]
    check_labels(r)


# ---------------------------------------------------------------------------
# 분리를 끈 세 알의 틈 안 먼지, 잎 병반 안 잔해
# ---------------------------------------------------------------------------

def test_분리를_끈_세_알_틈_안의_먼지는_덩어리에_흡수된다():
    shape = (400, 400)
    grains = [ell(shape, 172, 220, 60, 30, 90), ell(shape, 228, 220, 60, 30, 90), ell(shape, 200, 134, 60, 30, 0)]
    m = grains[0] | grains[1] | grains[2]
    pocket = ndimage.binary_fill_holes(m) & ~m
    lab, n = ndimage.label(pocket)
    big = lab == (1 + int(np.argmax(np.bincount(lab.ravel())[1:])))
    edt = ndimage.distance_transform_edt(big)
    cy, cx = np.unravel_index(int(np.argmax(edt)), edt.shape)
    dust = blob_n(shape, cx + 0.5, cy + 0.5, 60)
    assert isolated_inside(dust, big)
    mask = m | dust
    r = separate_objects(mask, "종자", {"split": False}, mm_per_px=mmpp(600))
    assert areas(r) == [filled_area(mask)]
    assert r["counts"]["absorbed_objects"] == 1 and r["counts"]["absorbed_px"] == 60
    check_labels(r)


def leaf_scene(debris_px=60):
    shape = (140, 460)
    leaf = ell(shape, 230.3, 70.2, 200, 50, 5)
    lesions = [(120.4, 62.3, 6.0), (230.2, 72.1, 10.0), (330.6, 80.4, 14.0)]
    holes = np.zeros(shape, dtype=bool)
    debris = np.zeros(shape, dtype=bool)
    for x, y, r in lesions:
        hole = disc(shape, x, y, r)
        b = blob_n(shape, x, y, debris_px)
        assert isolated_inside(b, hole)
        holes |= hole
        debris |= b
    return (leaf & ~holes) | debris, leaf, holes, debris


def test_잎_레시피에서_메움을_켜면_병반_안_잔해는_잎에_흡수된다():
    mask, leaf, holes, debris = leaf_scene()
    r = separate_objects(mask, "잎", {"fill": True}, mm_per_px=mmpp(600))
    assert areas(r) == [int(leaf.sum())] and filled_area(mask) == int(leaf.sum())
    assert r["counts"]["absorbed_objects"] == 3 and r["counts"]["absorbed_px"] == 180
    check_labels(r)


def test_잎_기본_레시피는_병반_안_잔해를_따로_센다():
    # 지키는 시험(고치기 전후 모두 통과): 잎 기본은 구멍 메우기 끔(Include holes 꺼짐과 같은 뜻)입니다.
    mask, leaf, holes, debris = leaf_scene()
    r = separate_objects(mask, "잎", mm_per_px=mmpp(600))
    assert areas(r) == [int((leaf & ~holes).sum()), 60, 60, 60]
    check_labels(r)


# ---------------------------------------------------------------------------
# 1) 잡티 제거: 구멍까지 친 넓이 |F(c)| 로 판정(가는 고리)
# ---------------------------------------------------------------------------

def thin_ring(r, shape=(40, 40)):
    ring = disc(shape, 20.2, 20.3, r) & ~disc(shape, 20.2, 20.3, r - 1.1)
    assert ndimage.label(ring, structure=S8)[1] == 1
    return ring


@pytest.mark.parametrize("dpi", [600, None])
def test_가는_고리는_구멍까지_친_넓이로_잡티를_판정한다(dpi):
    ring = thin_ring(5.2)
    assert int(ring.sum()) < 50 <= filled_area(ring)                 # 32 px, 구멍까지 84 px
    r = separate_objects(ring, "종자", {"split": False}, mm_per_px=mmpp(dpi))
    assert areas(r) == [filled_area(ring)]
    assert r["counts"]["specks_removed"] == 0
    check_labels(r)


def test_가는_고리_300dpi_와_1200dpi():
    # 300 dpi(문턱 12.5 px): 같은 고리는 예전에도 남았고 지금도 구멍까지 친 넓이로 남습니다.
    ring = thin_ring(5.2)
    r = separate_objects(ring, "종자", mm_per_px=mmpp(300))
    assert areas(r) == [filled_area(ring)]
    # 1200 dpi(문턱 200 px): 픽셀 수 < 200 ≤ 구멍까지 친 넓이인 고리는 남습니다.
    big = thin_ring(9.6)
    assert int(big.sum()) < 200 <= filled_area(big)
    r = separate_objects(big, "종자", mm_per_px=mmpp(1200))
    assert areas(r) == [filled_area(big)]


def test_구멍까지_쳐도_문턱보다_작은_가는_고리는_빠진다():
    ring = thin_ring(3.0)
    assert filled_area(ring) < 50
    r = separate_objects(ring, "종자")
    assert r["n_objects"] == 0
    assert r["counts"]["specks_removed"] == 1 and r["counts"]["speck_px"] == int(ring.sum())


# ---------------------------------------------------------------------------
# 테두리 물체: 가장자리 제외를 끄면 ImageJ 와 같고, 켜면 안쪽 물체를 풀어 줍니다(예외 하나)
# ---------------------------------------------------------------------------

def edge_ring_scene():
    shape = (200, 200)
    ring = ell(shape, 60, 100, 70, 60) & ~ell(shape, 60, 100, 50, 45)   # 왼쪽 변에 닿음
    inner = ell(shape, 60, 100, 20, 12, 30)
    assert ring[:, 0].any() and not inner[:, 0].any()
    return ring, inner


@pytest.mark.parametrize("split", [False, True])
def test_가장자리_제외를_끄면_테두리_고리도_안쪽_물체를_흡수한다(split):
    ring, inner = edge_ring_scene()
    mask = ring | inner
    r = separate_objects(mask, "종자", {"split": split, "exclude_edges": False})
    assert [(o["area_px"], o["flags"]) for o in r["objects"]] == [(filled_area(mask), ["edge"])]
    assert r["counts"]["absorbed_objects"] == 1 and r["counts"]["released_from_edge"] == 0
    check_labels(r)


@pytest.mark.parametrize("split", [False, True])
def test_가장자리_제외를_켜면_테두리_고리는_안쪽_물체를_풀어_준다(split):
    ring, inner = edge_ring_scene()
    r = separate_objects(ring | inner, "종자", {"split": split})
    assert areas(r) == [int(inner.sum())]
    assert [(e["reason"], e["area_px"]) for e in r["excluded"]] == [("edge", int(ring.sum()))]
    assert r["counts"]["released_from_edge"] == 1 and r["counts"]["absorbed_objects"] == 0
    check_labels(r)


def test_풀어_준_고리는_자기_안의_물체를_흡수한다():
    # 테두리 고리 A ⊃ 고리 B ⊃ 원 C: A 는 빠지고 B 는 풀려나 자기 차례에 C 를 흡수합니다.
    shape = (220, 220)
    a = ell(shape, 70, 110, 85, 80) & ~ell(shape, 70, 110, 60, 60)
    b = disc(shape, 80, 110, 45) & ~disc(shape, 80, 110, 33)
    c = disc(shape, 80, 110, 12)
    assert a[:, 0].any() and not (b | c)[:, 0].any()
    assert isolated_inside(b | c, ndimage.binary_fill_holes(a) & ~a)     # B, C 는 A 의 자기 구멍 안
    r = separate_objects(a | b | c, "종자")
    assert areas(r) == [filled_area(b)]
    assert [(e["reason"], e["area_px"]) for e in r["excluded"]] == [("edge", int(a.sum()))]
    # 풀어 준 라벨은 A 의 구멍 조각 안에 든 라벨 전부(B, C)입니다. C 는 그 뒤 B 차례에 B 에 흡수됩니다.
    assert r["counts"]["released_from_edge"] == 2 and r["counts"]["absorbed_objects"] == 1
    assert r["counts"]["absorbed_px"] == int(c.sum())
    check_labels(r)


@pytest.mark.parametrize("split", [False, True])
def test_G01_네_변_띠는_안쪽_낟알을_풀어_준다(split):
    # 지키는 시험(물체 수와 넓이는 tests/unit/test_pipeline_flow.py 의 G-01 과 같음) + 새 기록 키
    from tests.unit.test_pipeline_flow import _frame_scene

    mask, grains, hole = _frame_scene("TLRB")
    r = separate_objects(mask, "종자", {"split": split})
    assert sorted(areas(r)) == sorted(int(g.sum()) for g in grains)
    assert r["labels"][hole].all()
    assert r["counts"]["absorbed_objects"] == 0
    if not split:
        assert r["counts"]["released_from_edge"] == 3
    check_labels(r)


# ---------------------------------------------------------------------------
# 기록: counts 의 새 키와 예전 키, conditions 와 ORDER_DESCRIPTION 의 글
# ---------------------------------------------------------------------------

OLD_KEYS = ("specks_removed", "speck_px", "n_parents", "split_line_px", "split_rejected_cuts",
            "holes_single_label", "holes_single_label_px", "holes_filled", "holes_filled_px",
            "holes_between_objects", "holes_between_objects_px", "excluded_edge", "excluded_small")
NEW_KEYS = ("absorbed_objects", "absorbed_px", "released_from_edge")


def test_counts_에_새_키가_있고_예전_키도_남아_있다():
    ring, inner = ring_scene()
    for recipe in ("종자", "잎", "줄기 단면"):
        r = separate_objects(ring | inner, recipe)
        for key in OLD_KEYS + NEW_KEYS:
            assert isinstance(r["counts"][key], int), (recipe, key)
    r = separate_objects(np.zeros((10, 10), dtype=bool), "종자")
    assert set(OLD_KEYS + NEW_KEYS) <= set(r["counts"])
    # 예전 이름은 새 값과 같습니다(채운 구멍 조각 수와 그 안에서 0 이었던 픽셀 수).
    r = separate_objects(ring | inner, "종자")
    c = r["counts"]
    assert (c["holes_single_label"], c["holes_single_label_px"]) == (c["holes_filled"], c["holes_filled_px"])
    full = ndimage.binary_fill_holes(ring | inner)
    assert c["holes_filled"] == 1 and c["holes_filled_px"] == int((full & ~(ring | inner)).sum())
    assert c["holes_between_objects"] == 0 and c["holes_between_objects_px"] == 0
    # 메움을 끄면 모두 0 입니다.
    c = separate_objects(ring | inner, "줄기 단면")["counts"]
    assert all(c[k] == 0 for k in ("holes_filled", "holes_filled_px", "holes_single_label", "absorbed_objects",
                                    "absorbed_px", "released_from_edge"))


def test_분석_조건과_순서_글은_새_규칙을_말한다():
    rule = separate_objects(np.ones((5, 5), dtype=bool), "종자")["conditions"]["hole_rule"]
    for word in ("흡수", "테두리", "ImageJ"):
        assert word in rule, word
    assert "흡수" in ORDER_DESCRIPTION[2] and "테두리" in ORDER_DESCRIPTION[2]
    assert "|F(c)|" in ORDER_DESCRIPTION[0] or "구멍까지" in ORDER_DESCRIPTION[0]
    doc = pipeline.__doc__
    assert "흡수" in doc and "ImageJ 는 테두리로 빠진 물체 안의 물체도 함께 지우지만" in doc


# ---------------------------------------------------------------------------
# 분리 의심 몫과 번호(지키는 시험)
# ---------------------------------------------------------------------------

def pair_scene(with_dust):
    shape = (180, 240)
    left = ell(shape, 82.0, 90.0, 40.0, 70.0, 0.0)
    right = ell(shape, 158.0, 90.0, 40.0, 70.0, 0.0)
    hole = disc(shape, 82.3, 90.2, 7.0)                # 반지름 9 이면 분리선이 구멍을 지나 왼쪽 알을 자릅니다
    mask = (left | right) & ~hole
    dust = blob_n(shape, 82.3, 90.2, 60)
    assert isolated_inside(dust, hole)
    if with_dust:
        mask |= dust
    return mask, left, right, hole


def test_분리_의심_몫은_흡수_전의_라벨로_센다():
    # 지키는 시험(고치기 전후 모두 통과): 몫은 2) 직후 라벨로 셉니다. 흡수 뒤 라벨로 세면 구멍과 먼지가 그 알로
    # 세어져 몫이 달라집니다.
    base = separate_objects(pair_scene(False)[0], "종자", {"split": True})
    dusty = separate_objects(pair_scene(True)[0], "종자", {"split": True})
    split_of = lambda r: [o for o in r["objects"] if "split" in o["flags"]]     # noqa: E731
    shares = [o["outer_boundary_share"] for o in split_of(base)]
    assert len(shares) == 2 and all(s is not None for s in shares)
    assert [o["outer_boundary_share"] for o in split_of(dusty)] == shares
    assert [o["flags"] for o in split_of(dusty)] == [o["flags"] for o in split_of(base)]


def test_분리한_두_알에서도_구멍_안_먼지는_그_알에_흡수된다():
    mask, left, right, hole = pair_scene(True)
    base = separate_objects(pair_scene(False)[0], "종자", {"split": True})
    dusty = separate_objects(mask, "종자", {"split": True})
    assert dusty["n_objects"] == 2 and areas(dusty) == areas(base)
    assert dusty["labels"][hole].all()
    assert dusty["counts"]["absorbed_objects"] == 1 and dusty["counts"]["absorbed_px"] == 60
    check_labels(dusty)


def test_흡수가_있어도_번호는_래스터_순서이고_첫_픽셀은_그대로다():
    shape = (200, 260)
    ring = disc(shape, 100, 100, 60) & ~disc(shape, 100, 100, 45)
    inner = ell(shape, 100, 100, 20, 12, 30)
    side = ell(shape, 215, 70, 30, 20, 0)          # 고리보다 아래에서 시작하고 안쪽 물체보다 위에서 시작
    mask = ring | inner | side
    ry, rx = np.argwhere(ring)[0]
    sy, sx = np.argwhere(side)[0]
    iy, ix = np.argwhere(inner)[0]
    assert ry < sy < iy
    r = separate_objects(mask, "종자", {"split": False})
    lab = r["labels"]
    assert lab[ry, rx] == 1 and lab[sy, sx] == 2
    assert tuple(np.argwhere(lab == 1)[0]) == (ry, rx)
    check_labels(r)


# ---------------------------------------------------------------------------
# 바뀌지 않아야 할 결과: 시범 세 장(정답 레시피)과 synth.py 장면(고치기 전 a3d1889 에서 센 값)
# ---------------------------------------------------------------------------

def _load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_for_holes", os.path.join(ROOT, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


# (물체 수, 넓이 합). dpi 별로 다른 것만 dict 로 적었습니다.
DEMO_BEFORE = {
    "합성_현미_검정배경_600dpi.png": {300: (50, 221420), 600: (40, 221215), 1200: (40, 221215), None: (40, 221215)},
    "합성_잎_흰배경_300dpi.png": (4, 133326),
    "합성_줄기단면_염색_1200dpi.png": (41, 83387),
}


def test_시범_세_장은_정답_레시피로_돌리면_고치기_전과_같다():
    from plantimg.segment import segment_auto

    tool = _load_tool()
    assert [name for name, _ in tool.DEMO_IMAGES] == list(DEMO_BEFORE)
    for name, maker in tool.DEMO_IMAGES:
        rgb, truth = maker()
        mask, _ = segment_auto(rgb)
        for dpi in DPIS:
            r = separate_objects(mask, truth["recipe"], dict(truth["settings"]), mm_per_px=mmpp(dpi))
            want = DEMO_BEFORE[name][dpi] if isinstance(DEMO_BEFORE[name], dict) else DEMO_BEFORE[name]
            assert (r["n_objects"], sum(areas(r))) == want, (name, dpi)


SYNTH_COLOR_BEFORE = {
    # (장면, 표본색|자동, 레시피, 분리): (물체 수, 넓이 합) — 300·1200·None 에서 같았습니다.
    ("c01", "samp", "종자", False): (3, 97394), ("c01", "samp", "종자", True): (3, 97394),
    ("c01", "auto", "종자", False): (3, 97394), ("c01", "auto", "종자", True): (3, 97394),
    ("c01d", "samp", "종자", False): (3, 97421), ("c01d", "samp", "종자", True): (3, 97421),
    ("c01d", "auto", "종자", False): (3, 97408), ("c01d", "auto", "종자", True): (3, 97408),
    ("c02", "samp", "잎", False): (1, 216168), ("c02", "auto", "잎", False): (1, 216168),
    ("c02d", "samp", "잎", False): (1, 216126), ("c02d", "auto", "잎", False): (1, 216041),
    ("c03", "samp", "줄기 단면", False): (1, 161772), ("c03", "auto", "줄기 단면", False): (13, 53726),
    ("c03d", "samp", "줄기 단면", False): (1, 163366), ("c03d", "auto", "줄기 단면", False): (13, 55954),
    ("bk600", "samp", "종자", False): (3, 19575), ("bk600", "samp", "종자", True): (3, 19575),
    ("bk600", "auto", "종자", False): (3, 19431), ("bk600", "auto", "종자", True): (3, 19431),
    ("bk300", "samp", "종자", False): (3, 4929), ("bk300", "samp", "종자", True): (3, 4929),
    ("bk300", "auto", "종자", False): (3, 4863), ("bk300", "auto", "종자", True): (3, 4863),
}

SYNTH_MASK_BEFORE = {
    # (장면, 레시피): (물체 수, 넓이 합). 종자 레시피는 분리 켬. 300·600·None 에서 같았습니다.
    ("ring_big", "종자"): (1, 254500), ("ring_big", "줄기 단면"): (1, 153972),
    ("ring_f09_구멍_400x320", "종자"): (1, 254477), ("ring_f09_구멍_F09_역산", "종자"): (1, 254477),
    ("ring_f09_구멍_400x340", "종자"): (1, 254477), ("ring_f09_구멍_500x440", "종자"): (1, 254477),
    ("three", "종자"): (3, 26220),
    ("300dpi_타원_0도", "종자"): (1, 1626), ("300dpi_타원_23도", "종자"): (1, 1619),
    ("300dpi_타원_45도", "종자"): (1, 1622), ("300dpi_타원_68도", "종자"): (1, 1618),
    ("300dpi_타원_117도", "종자"): (1, 1623), ("300dpi_오목_깊이5_0도", "종자"): (1, 1566),
    ("300dpi_오목_깊이5_40도", "종자"): (1, 1570), ("300dpi_오목_깊이8_71도", "종자"): (1, 1490),
    ("mirror_옆과옆_1.0_0.0", "종자"): (2, 3222), ("mirror_옆과옆_3.0_0.0", "종자"): (2, 3174),
    ("mirror_끝과끝_1.0_0.0", "종자"): (2, 3244), ("mirror_끝과끝_3.0_0.0", "종자"): (2, 3222),
    ("mirror_옆과옆_2.0_30.0", "종자"): (2, 3183), ("mirror_끝과끝_2.0_30.0", "종자"): (2, 3215),
}


def test_synth_장면은_정답_레시피로_돌리면_고치기_전과_같다():
    from plantimg.segment import classify_by_samples, mask_from_labels, segment_auto
    from tests.acceptance import synth as S

    scenes = {"c01": S.scene_c01_grain_embryo, "c01d": S.scene_c01_degraded, "c02": S.scene_c02_leaf_lesions,
              "c02d": S.scene_c02_degraded, "c03": S.scene_c03_stem_section, "c03d": S.scene_c03_degraded,
              "bk600": lambda: S.scene_grains_black_bg(600, True), "bk300": lambda: S.scene_grains_black_bg(300, True)}
    masks = {}
    for name, make in scenes.items():
        sc = make()
        samples = {k: tuple(int(c) for c in v) for k, v in sc["colors"].items()}
        cat, names = classify_by_samples(sc["rgb"], samples)
        masks[(name, "samp")] = mask_from_labels(cat, names, background="배경")
        masks[(name, "auto")] = segment_auto(sc["rgb"])[0]
    for (name, how, recipe, split), want in SYNTH_COLOR_BEFORE.items():
        for dpi in (300, 1200, None):
            r = separate_objects(masks[(name, how)], recipe, {"split": split} if recipe == "종자" else {},
                                 mm_per_px=mmpp(dpi))
            assert (r["n_objects"], sum(areas(r))) == want, (name, how, recipe, split, dpi)

    shapes = {"ring_big": S.ring_big(), "three": S.three_grains_one_pair()[0]}
    for hole_name in S.F09_HOLES:
        shapes["ring_f09_" + hole_name] = S.ring_f09(hole_name)
    shapes.update(S.small_grains_300dpi())
    for kind, ov, deg in S.PAIRS_300DPI:
        res = S.mirror_pair_300dpi(kind, ov, deg)
        shapes["mirror_%s_%s_%s" % (kind, ov, deg)] = res[0] if isinstance(res, tuple) else res
    assert {name for name, _ in SYNTH_MASK_BEFORE} == set(shapes)
    for (name, recipe), want in SYNTH_MASK_BEFORE.items():
        # 큰 고리(580 × 640)의 분리는 한 번에 0.4 초쯤 걸려 축척 없음 하나만 돌립니다(고리 넓이는 문턱보다 훨씬 큼).
        for dpi in ((None,) if name.startswith("ring") else (300, None)):
            r = separate_objects(shapes[name], recipe, {"split": True} if recipe == "종자" else {}, mm_per_px=mmpp(dpi))
            assert (r["n_objects"], sum(areas(r))) == want, (name, recipe, dpi)


# ---------------------------------------------------------------------------
# D4: 최소 면적 0.0896 mm²
# ---------------------------------------------------------------------------

def rect_scene(sizes):
    """넓이가 sizes 인 직사각형(높이 1 줄)을 3 px 씩 떨어뜨려 가로로 놓은 마스크."""
    mask = np.zeros((7, 4 + sum(a + 3 for a in sizes)), dtype=bool)
    x = 2
    for a in sizes:
        mask[3, x:x + a] = True
        x += a + 3
    return mask


@pytest.mark.parametrize("dpi, first_kept", [(300, 13), (600, 50), (1200, 200)])
def test_D4_0_0896_mm2_를_직접_주어도_기본값과_같은_정수_판정이다(dpi, first_kept):
    mask = rect_scene([first_kept - 1, first_kept, first_kept + 1])
    given = separate_objects(mask, "잎", {"min_area_mm2": 0.0896}, mm_per_px=mmpp(dpi))
    default = separate_objects(mask, "잎", None, mm_per_px=mmpp(dpi))
    assert areas(given) == areas(default) == [first_kept, first_kept + 1]
    px = given["conditions"]["min_area_used"]["px_equivalent"]
    assert first_kept - 1 < px <= first_kept


@pytest.mark.parametrize("dpi, px", [(300, 12.5), (600, 50.0), (1200, 200.0)])
def test_D4_분석_조건에_mm2_와_그_영상의_px_문턱을_함께_남긴다(dpi, px):
    r = separate_objects(rect_scene([60]), "종자", None, mm_per_px=mmpp(dpi))
    used = json.loads(json.dumps(r["conditions"], ensure_ascii=False))["min_area_used"]
    assert used["unit"] == "mm2" and used["px_equivalent"] == px
    assert float("%.3g" % used["value"]) == 0.0896                   # 유효숫자 3자리 이상(0.09 로 줄이지 않음)
    assert abs(used["value"] - 50 * (25.4 / 600) ** 2) < 1e-15
