"""counts['released_kept'](2026-12-09, 결정 P4-11): 가장자리 예외로 풀어 준 물체 가운데 마지막 번호까지 남은 수.

'released_from_edge' 는 풀어 준 물체가 뒤에 다른 풀어 준 물체에 흡수되거나 최소 면적으로 빠져도 셉니다(R4-3).
화면의 알림 '테두리 물체의 구멍 안에 있던 물체 M개는 따로 셌습니다'는 남은 수가 필요해 새 키를 더했습니다.
있는 키와 값, 순서는 그대로여야 합니다.

기대값의 출처
- 합성 장면: 만들 때 아는 구성(고리 안 물체 몇 개, 그 가운데 흡수·작음으로 빠질 것)으로 셉니다.
- 무작위 마스크: 이 시험 안에서 scipy.ndimage.binary_fill_holes 로 '테두리 조각 하나를 벽으로 본 자기 구멍'을 따로
  구하고, 최종 물체 가운데 그 안에 든 것을 셉니다(구현의 코드를 쓰지 않음).
- 실제 ImageJ 1.54p 대조 자료(tests/crosscheck/data/imagej_include_holes): 테두리 조각을 지운 영상의 ImageJ 결과에는
  있고 원래 영상의 ImageJ 결과(Include holes 켬 + Exclude on edges 켬)에는 없는 물체 수와 같아야 합니다.
  다만 이 자료 280실행에서는 released_kept 와 released_from_edge 가 늘 같아, 이 대조 시험은 두 정의를 가르지
  않습니다(검증 V-TQ-02). 두 정의를 가르는 것은 아래 합성 장면(겹고리, 최소 면적)과 무작위 마스크 시험입니다.
"""

import math
import os

import numpy as np
import pytest
from scipy import ndimage

from plantimg.api import analyze_image
from plantimg.pipeline import separate_objects

S8 = np.ones((3, 3), dtype=bool)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "tests", "crosscheck", "data", "imagej_include_holes", "imagej_include_holes.npz")

# 2026-12-09 전의 counts 키와 순서(pipeline._counts). 이 순서 뒤에 'released_kept' 하나만 더해져야 합니다.
OLD_ORDER = [
    "specks_removed", "speck_px", "n_parents", "split_line_px", "split_rejected_cuts",
    "holes_single_label", "holes_single_label_px", "holes_filled", "holes_filled_px",
    "holes_between_objects", "holes_between_objects_px", "excluded_edge", "excluded_small",
    "absorbed_objects", "absorbed_px", "released_from_edge",
]
# 2026-12-10 SG 2단계(까락·지경 제거)에서 'released_kept' 뒤, 맨 뒤에 더한 두 키(세기 0 이면 0).
SG_THIN_KEYS = ["thin_removed_px", "thin_removed_pieces"]


def ell(shape, cx, cy, a, b, deg=0.0):
    """픽셀 중심이 타원 안(경계 포함)이면 True."""
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x = xx + 0.5 - cx
    y = yy + 0.5 - cy
    t = math.radians(deg)
    u = x * math.cos(t) + y * math.sin(t)
    v = -x * math.sin(t) + y * math.cos(t)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def edge_ring(shape=(200, 200)):
    """왼쪽 변에 닿은 고리(안쪽 빈 곳이 자기 구멍)."""
    ring = ell(shape, 60, 100, 75, 65) & ~ell(shape, 60, 100, 55, 50)
    assert ring[:, 0].any()
    return ring


def released_region(mask):
    """영상 테두리에 닿은 8-연결 조각마다 그 조각 하나를 벽으로 본 자기 구멍(binary_fill_holes)을 합친 곳."""
    comp, _ = ndimage.label(mask, structure=S8)
    region = np.zeros(mask.shape, dtype=bool)
    for k, sl in enumerate(ndimage.find_objects(comp), start=1):
        sy, sx = sl
        if not (sy.start == 0 or sx.start == 0 or sy.stop == mask.shape[0] or sx.stop == mask.shape[1]):
            continue
        own = comp == k
        region |= ndimage.binary_fill_holes(own) & ~own
    return region


def kept_inside(res, region):
    """최종 물체 가운데 픽셀이 모두 region 안인 것의 수."""
    lab = res["labels"]
    return sum(1 for k in range(1, res["n_objects"] + 1) if region[lab == k].all())


# ---------------------------------------------------------------------------
# 키와 순서
# ---------------------------------------------------------------------------

def test_counts_맨_뒤에_released_kept_만_더했다():
    ring = edge_ring()
    inner = ell(ring.shape, 60, 100, 20, 12, 30)
    for res in (separate_objects(ring | inner, "종자"),
                separate_objects(np.zeros((10, 10), dtype=bool), "종자"),
                separate_objects(np.ones((5, 5), dtype=bool), "잎")):
        assert list(res["counts"]) == OLD_ORDER + ["released_kept"] + SG_THIN_KEYS
        assert isinstance(res["counts"]["released_kept"], int)


def test_analyze_image_의_counts_에도_있다():
    ring = edge_ring()
    inner = ell(ring.shape, 60, 100, 20, 12, 30)
    rgb = np.zeros(ring.shape + (3,), dtype=np.uint8)
    rgb[ring | inner] = 200
    res = analyze_image(rgb, auto={"method": "manual", "value": 10.0})
    assert list(res["counts"]) == OLD_ORDER + ["released_kept"] + SG_THIN_KEYS
    assert res["counts"]["released_from_edge"] == 1
    assert res["counts"]["released_kept"] == 1
    assert len(res["rows"]) == 1


# ---------------------------------------------------------------------------
# 테두리 고리 장면
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("split", [False, True])
def test_테두리_고리_안쪽_물체_하나는_풀려서_남는다(split):
    ring = edge_ring()
    inner = ell(ring.shape, 60, 100, 20, 12, 30)
    res = separate_objects(ring | inner, "종자", {"split": split})
    c = res["counts"]
    assert res["n_objects"] == 1 and res["objects"][0]["area_px"] == int(inner.sum())
    assert (c["released_from_edge"], c["released_kept"], c["absorbed_objects"]) == (1, 1, 0)


@pytest.mark.parametrize("settings", [{"exclude_edges": False}, {"fill": False}, {"fill": False, "exclude_edges": False}])
def test_가장자리_제외나_구멍_메우기를_끄면_0이다(settings):
    ring = edge_ring()
    inner = ell(ring.shape, 60, 100, 20, 12, 30)
    c = separate_objects(ring | inner, "종자", settings)["counts"]
    assert c["released_from_edge"] == 0 and c["released_kept"] == 0


def test_풀어_준_물체가_다른_풀어_준_물체에_흡수되면_세지_않는다():
    # 테두리 고리 A ⊃ 고리 B ⊃ 원 C. A 는 B·C 둘을 풀어 주고(released_from_edge 2), C 는 B 에 흡수됩니다.
    shape = (220, 220)
    a = ell(shape, 70, 110, 85, 80) & ~ell(shape, 70, 110, 60, 60)
    b = ell(shape, 80, 110, 45, 45) & ~ell(shape, 80, 110, 33, 33)
    c = ell(shape, 80, 110, 12, 12)
    assert a[:, 0].any() and not (b | c)[:, 0].any()
    res = separate_objects(a | b | c, "종자")
    cnt = res["counts"]
    assert res["n_objects"] == 1
    assert (cnt["released_from_edge"], cnt["released_kept"], cnt["absorbed_objects"]) == (2, 1, 1)


def test_풀어_준_물체가_최소_면적으로_빠지면_세지_않는다():
    # 테두리 고리 안에 큰 원(지름 32 px)과 작은 원(반지름 4 px, 52 px)이 맞닿아 있습니다. 분리를 켜면 둘로 나뉘고
    # 작은 쪽 조각은 분리선만큼 줄어 최소 면적(50 px)보다 작아져 빠집니다. 둘 다 풀어 준 물체이지만 남는 것은 하나입니다.
    ring = edge_ring()
    big = ell(ring.shape, 55, 100, 16, 16)
    small = ell(ring.shape, 55 + 16 + 4 - 1, 100, 4, 4)
    res = separate_objects(ring | big | small, "종자", {"split": True, "min_area_px": 50})
    c = res["counts"]
    assert sorted(e["reason"] for e in res["excluded"]) == ["edge", "small"]
    assert res["n_objects"] == 1
    assert (c["released_from_edge"], c["released_kept"]) == (2, 1)
    # 분리를 끄면 한 덩어리로 남습니다(풀어 준 1, 남은 1).
    c = separate_objects(ring | big | small, "종자", {"split": False, "min_area_px": 50})["counts"]
    assert (c["released_from_edge"], c["released_kept"]) == (1, 1)


def test_테두리_물체가_없으면_0이다():
    shape = (120, 120)
    ring = ell(shape, 60, 60, 40, 40) & ~ell(shape, 60, 60, 25, 25)
    inner = ell(shape, 60, 60, 8, 8)
    c = separate_objects(ring | inner, "종자")["counts"]
    assert c["absorbed_objects"] == 1
    assert c["released_from_edge"] == 0 and c["released_kept"] == 0


# ---------------------------------------------------------------------------
# 무작위 마스크: 이 시험 안에서 따로 센 값과 같다
# ---------------------------------------------------------------------------

def random_mask(rng, shape=(120, 160)):
    mask = np.zeros(shape, dtype=bool)
    for _ in range(int(rng.integers(3, 7))):                      # 테두리에 걸칠 수 있는 고리
        cx, cy = rng.uniform(-10, shape[1] + 10), rng.uniform(-10, shape[0] + 10)
        r_out = rng.uniform(20, 45)
        r_in = r_out - rng.uniform(3, 8)
        mask |= ell(shape, cx, cy, r_out, r_out) & ~ell(shape, cx, cy, r_in, r_in)
    for _ in range(int(rng.integers(5, 15))):                     # 작은 알
        cx, cy = rng.uniform(0, shape[1]), rng.uniform(0, shape[0])
        a, b = rng.uniform(1.5, 9), rng.uniform(1.5, 6)
        mask |= ell(shape, cx, cy, a, b, rng.uniform(0, 180))
    for _ in range(int(rng.integers(1, 4))):                      # 작은 고리 + 그 안의 점(흡수될 물체)
        cx, cy = rng.uniform(0, shape[1]), rng.uniform(0, shape[0])
        r_out = rng.uniform(7, 14)
        ring = ell(shape, cx, cy, r_out, r_out) & ~ell(shape, cx, cy, r_out - 3, r_out - 3)
        mask = (mask & ~ell(shape, cx, cy, r_out + 1.5, r_out + 1.5)) | ring | ell(shape, cx, cy, 2.5, 2.5)
    return mask


def test_무작위_마스크에서_풀려서_남은_수는_따로_센_값과_같다():
    rng = np.random.default_rng(20261209)
    n_released = 0
    n_less = 0
    for _ in range(60):
        mask = random_mask(rng)
        region = released_region(mask)
        for min_px in (0, 12.5, 50, 200):
            res = separate_objects(mask, "종자", {"split": False, "min_area_px": min_px})
            c = res["counts"]
            assert c["released_kept"] == kept_inside(res, region), min_px
            assert c["released_kept"] <= c["released_from_edge"]
            n_released += c["released_from_edge"] > 0
            n_less += c["released_kept"] < c["released_from_edge"]
    print("\n무작위 마스크 240회 가운데 풀어 준 물체가 있는 실행 %d회, 그 가운데 남은 수가 더 작은 실행 %d회"
          % (n_released, n_less))
    assert n_released >= 10
    assert n_less >= 1


# ---------------------------------------------------------------------------
# 실제 ImageJ 1.54p 대조 자료
# ---------------------------------------------------------------------------

def test_ImageJ_대조_자료에서_풀려서_남은_수는_테두리_조각을_지운_영상에만_있는_물체_수와_같다():
    """이 자료에서는 released_kept 와 released_from_edge 가 늘 같아 두 정의를 가르지 않습니다(정의가 ImageJ 와 맞는지만
    봅니다). 두 정의를 가르는 것은 합성 장면과 무작위 마스크 시험입니다(검증 V-TQ-02)."""
    d = np.load(DATA)
    n, height, width = (int(v) for v in d["shape"])
    masks = np.unpackbits(d["masks_packed"], axis=-1)[..., :width].astype(bool)
    # 원래 영상의 ImageJ 결과(Include holes 켬 + Exclude on edges 켬)
    part_run = d["part_run"]
    starts = np.searchsorted(part_run, np.arange(len(d["run_mask"]) + 1))
    original = {}
    for k in range(len(d["run_mask"])):
        if not (bool(d["run_include_holes"][k]) and bool(d["run_exclude_edges"][k])):
            continue
        a, b = starts[k], starts[k + 1]
        key = (int(d["run_mask"][k]), float(d["run_min_px"][k]))
        original[key] = set(zip(d["part_xstart"][a:b].tolist(), d["part_ystart"][a:b].tolist(),
                                d["part_area"][a:b].tolist()))
    # 테두리 조각을 지운 영상의 ImageJ 결과(같은 조건)
    s_part = d["strip_part_run"]
    n_runs = len(d["strip_run_mask"])
    assert n_runs == 280 and len(original) == 280
    s_starts = np.searchsorted(s_part, np.arange(n_runs + 1))
    released_runs = 0
    released_total = 0
    for k in range(n_runs):
        a, b = s_starts[k], s_starts[k + 1]
        strip = set(zip(d["strip_part_xstart"][a:b].tolist(), d["strip_part_ystart"][a:b].tolist(),
                        d["strip_part_area"][a:b].tolist()))
        m = int(d["strip_run_mask"][k])
        min_px = float(d["strip_run_min_px"][k])
        only_strip = len(strip - original[(m, min_px)])
        settings = {"split": False, "fill": True, "exclude_edges": True,
                    "min_area_px": int(min_px) if min_px == int(min_px) else min_px}
        res = separate_objects(masks[m], "종자", settings=settings, mm_per_px=None)
        c = res["counts"]
        assert c["released_kept"] == only_strip, (k, m, min_px, c["released_kept"], only_strip)
        if c["released_from_edge"] > 0:
            released_runs += 1
            released_total += c["released_kept"]
    print("\nImageJ 대조: 풀어 준 물체가 있는 실행 %d회(남은 물체 %d개), 280회 모두 released_kept 가 같음"
          % (released_runs, released_total))
    assert released_runs == 24
