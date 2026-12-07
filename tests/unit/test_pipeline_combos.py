"""plantimg.pipeline.separate_objects: 켜고 끄는 설정 16가지(분리·메우기·가장자리·최소 면적)의 조합.

한 장면에 검증 보고의 장면을 모두 넣고(서로 떨어뜨려 둠), 조합마다 두 가지로 확인합니다.
(가) 물체 수: 장면을 만들 때 아는 정답에서 손으로 센 값(아래 expected_count).
(나) 라벨 영상: 이 파일 안에 정의를 글자 그대로 옮긴 느린 구현(oracle, scipy.ndimage 로 번호를 붙이고
     구멍마다 따로 판정)과 한 픽셀도 다르지 않아야 합니다. 분리 자체(split_touching)는 두 쪽이 같은
     함수를 부릅니다(분리의 정확성은 tests/unit/test_split_*.py 가 봅니다).
또 mm 결과 = px 결과 × 축척(면적은 제곱), 같은 입력 두 번 → 같은 결과를 봅니다.
"""

import itertools
import math

import numpy as np
import pytest
from scipy import ndimage

from plantimg.measure import measure_labels, measure_objects
from plantimg.pipeline import separate_objects
from plantimg.split import split_touching

A, B = 60, 30
SHAPE = (420, 960)
MIN_AREA = 50
EIGHT = np.ones((3, 3), dtype=bool)
FOUR = ndimage.generate_binary_structure(2, 1)


def ell(cx, cy, a, b, deg=0.0, shape=SHAPE):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x = xx + 0.5 - cx
    y = yy + 0.5 - cy
    t = math.radians(deg)
    u = x * math.cos(t) + y * math.sin(t)
    v = -x * math.sin(t) + y * math.cos(t)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def build_scene():
    parts = {
        # (a) 반사광 구멍이 있는 한 알
        "hole_grain": ell(100, 100, A, B, 30),
        "hole": ell(100, 100, 5, 5),
        # (b) 옆구리로 3 px 겹친 쌍
        "pair_l": ell(280, 150, A, B, 90),
        "pair_r": ell(280 + 2 * B - 3, 150, A, B, 90),
        # (c) 세 알 묶음(가운데에 배경이 갇힘, I-01)
        "tri_1": ell(560 - B + 2, 220, A, B, 90),
        "tri_2": ell(560 + B - 2, 220, A, B, 90),
        "tri_3": ell(560, 220 - A - B + 4, A, B, 0),
        # (d) 왼쪽 변에 닿은 낟알과 맞닿은 안쪽 낟알(O-01)
        "edge_l": ell(40, 330, A, B, 0),
        "edge_in": ell(156, 330, A, B, 0),
        # (e) 낟알 + 반지름 3 px 돌기(O-02)
        "bump_big": ell(800, 100, A, B, 0),
        "bump": ell(863, 100, 3, 3),
        # (h) 아래 변에 닿은 낟알
        "edge_b": ell(800, 400, A, B, 90),
    }
    speck = np.zeros(SHAPE, dtype=bool)
    speck[380:385, 420:425] = True                     # (f) 잡티 25 px
    parts["speck"] = speck
    mask = np.zeros(SHAPE, dtype=bool)
    for name, m in parts.items():
        if name != "hole":
            mask |= m
    mask &= ~parts["hole"]
    return mask, parts


MASK, PARTS = build_scene()
COMBOS = list(itertools.product([False, True], repeat=4))     # split, fill, exclude_edges, min_area


def settings_of(split, fill, edges, min_on):
    return {"split": split, "fill": fill, "exclude_edges": edges, "min_area_px": MIN_AREA if min_on else 0}


def expected_count(split, fill, edges, min_on):
    """장면의 정답에서 센 물체 수. fill 은 물체 수를 바꾸지 않습니다(넓이만 바꿈)."""
    n = 1                                              # (a)
    n += 2 if split else 1                             # (b)
    n += 3 if split else 1                             # (c)
    if split:
        n += 1 if edges else 2                         # (d) 안쪽 낟알은 늘 남음
    else:
        n += 0 if edges else 1                         # (d) 한 덩어리라 테두리와 함께 빠짐
    n += 2 if (split and not min_on) else 1            # (e) 돌기 조각(28 px)은 최소 면적으로 빠짐
    n += 0 if min_on else 1                            # (f)
    n += 0 if edges else 1                             # (h)
    return n


def oracle(mask, split, fill, edges, min_on):
    """정의를 글자 그대로 옮긴 느린 구현(plantimg.pipeline 을 쓰지 않습니다)."""
    work = mask.copy()
    if min_on:
        comp, n = ndimage.label(work, structure=EIGHT)
        sizes = np.bincount(comp.ravel(), minlength=n + 1)
        work = (sizes >= MIN_AREA)[comp] & work
    if split:
        labels = split_touching(work).astype(np.int64)
    else:
        labels, _ = ndimage.label(work, structure=EIGHT)
        labels = labels.astype(np.int64)
    if fill:
        bg, nb = ndimage.label(~work, structure=FOUR)
        border = set(np.unique(np.concatenate([bg[0], bg[-1], bg[:, 0], bg[:, -1]]))) - {0}
        decided = labels.copy()
        for k in range(1, nb + 1):
            if k in border:
                continue
            hole = bg == k
            around = ndimage.binary_dilation(hole, structure=EIGHT) & ~hole & work
            touching = set(np.unique(labels[around])) - {0}
            if len(touching) == 1:
                decided[hole] = touching.pop()
        labels = decided
    keep = {}
    for k in np.unique(labels):
        if k == 0:
            continue
        ys, xs = np.nonzero(labels == k)
        on_edge = ys.min() == 0 or xs.min() == 0 or ys.max() == mask.shape[0] - 1 or xs.max() == mask.shape[1] - 1
        if edges and on_edge:
            continue
        if min_on and ys.size < MIN_AREA:
            continue
        first = int(np.min(ys * mask.shape[1] + xs))   # 래스터 순서로 처음 만나는 픽셀
        keep[int(k)] = first
    out = np.zeros(mask.shape, dtype=np.int32)
    for new, (k, _) in enumerate(sorted(keep.items(), key=lambda kv: kv[1]), start=1):
        out[labels == k] = new
    return out


@pytest.fixture(scope="module")
def results():
    return {c: separate_objects(MASK, "종자", settings_of(*c)) for c in COMBOS}


@pytest.mark.parametrize("combo", COMBOS, ids=lambda c: "split%d-fill%d-edge%d-min%d" % c)
def test_조합마다_물체_수가_정답이고_정의를_옮긴_구현과_한_픽셀도_다르지_않다(results, combo):
    split, fill, edges, min_on = combo
    r = results[combo]
    assert r["n_objects"] == expected_count(*combo)
    assert np.array_equal(r["labels"], oracle(MASK, *combo))
    labels = r["labels"]
    assert labels.dtype == np.int32 and int(labels.max()) == r["n_objects"]
    # 번호 규칙: measure_labels 와 measure_objects(labels > 0) 의 순서·값이 같음(구멍을 채운 뒤에도)
    assert measure_labels(labels) == measure_objects(labels > 0)
    assert [o["area_px"] for o in r["objects"]] == [int((labels == k).sum()) for k in range(1, r["n_objects"] + 1)]
    cond = r["conditions"]
    assert (cond["split"], cond["fill"], cond["exclude_edges"]) == (split, fill, edges)
    assert cond["min_area_px"] == (MIN_AREA if min_on else 0)


@pytest.mark.parametrize("combo", COMBOS, ids=lambda c: "split%d-fill%d-edge%d-min%d" % c)
def test_조합마다_정답_넓이와_표시(results, combo):
    split, fill, edges, min_on = combo
    r = results[combo]
    labels = r["labels"]
    p = PARTS

    def area_at(part):
        values = labels[part & (labels > 0)]
        return int((labels == np.bincount(values).argmax()).sum()) if values.size else 0

    # (a) 구멍 난 낟알: 메우면 낟알 전체, 아니면 구멍을 뺀 넓이(분리를 켜도 나뉘지 않음)
    grain = p["hole_grain"]
    assert area_at(grain) == (int(grain.sum()) if fill else int((grain & ~p["hole"]).sum()))
    # (c) 세 알 묶음: 분리를 끄고 메우면 틈까지 한 물체
    tri = p["tri_1"] | p["tri_2"] | p["tri_3"]
    gap = ndimage.binary_fill_holes(tri) & ~tri
    if split:
        assert not labels[gap].any()
    else:
        assert labels[gap].all() == fill and area_at(tri) == int(tri.sum()) + (int(gap.sum()) if fill else 0)
    # (h) 아래 변 낟알: 가장자리 제외를 끄면 'edge' 표시
    edge_b = p["edge_b"]
    if edges:
        assert not labels[edge_b].any()
    else:
        k = int(np.bincount(labels[edge_b]).argmax())
        assert r["objects"][k - 1]["flags"] == ["edge"] and area_at(edge_b) == int(edge_b.sum())
    # (f) 잡티
    assert labels[p["speck"]].any() == (not min_on)
    assert r["counts"]["specks_removed"] == (1 if min_on else 0)
    # 뺀 목록: 가장자리로 뺀 것의 수
    n_edge = sum(1 for e in r["excluded"] if e["reason"] == "edge")
    assert n_edge == (2 if edges else 0)                       # (d) 테두리 낟알(분리를 끄면 덩어리)과 (h)
    n_small = sum(1 for e in r["excluded"] if e["reason"] == "small")
    assert n_small == (1 if (split and min_on) else 0)         # (e) 돌기 조각
    # 'split' 표시는 분리로 생긴 물체에만: (b) 2 + (c) 3 + (d) 1~2 + (e) 1~2
    n_split = sum(1 for o in r["objects"] if "split" in o["flags"])
    if not split:
        assert n_split == 0
    else:
        assert n_split == 2 + 3 + (1 if edges else 2) + (1 if min_on else 2)


def test_mm_결과는_px_결과에_축척을_곱한_것이다(results):
    s = 25.4 / 1200
    for combo in [(True, True, True, True), (True, True, False, False), (False, False, True, True)]:
        px = results[combo]
        mm = separate_objects(MASK, "종자", settings_of(*combo), mm_per_px=s)
        assert np.array_equal(px["labels"], mm["labels"])
        assert px["objects"] == mm["objects"]
        rows_px = measure_labels(px["labels"])
        rows_mm = measure_labels(mm["labels"], mm_per_px=s)
        for a, b in zip(rows_px, rows_mm):
            for key in ("Perim.", "Major", "Minor", "Feret", "MinFeret", "RectL", "RectW", "X", "Y"):
                assert b[key] == a[key] * s
            assert b["Area"] == (a["Area"] * s) * s
            for key in ("Circ.", "AR", "Round", "Solidity", "Angle", "FeretAngle", "FeretX", "FeretY"):
                assert b[key] == a[key]
        for e_px, e_mm in zip(px["excluded"], mm["excluded"]):
            assert e_px["area_mm2"] is None
            assert e_mm["area_mm2"] == (e_px["area_px"] * s) * s
        assert mm["conditions"]["unit"] == "mm" and px["conditions"]["unit"] == "px"


def test_mm2_최소_면적과_같은_px_최소_면적은_같은_결과다(results):
    s = 25.4 / 1200
    combo = (True, True, True, True)
    by_mm = separate_objects(MASK, "종자", {"split": True, "min_area_mm2": (MIN_AREA * s) * s}, mm_per_px=s)
    assert np.array_equal(by_mm["labels"], results[combo]["labels"])
    assert by_mm["excluded"] == [dict(e, area_mm2=(e["area_px"] * s) * s) for e in results[combo]["excluded"]]


def test_같은_입력을_두_번_돌리면_같은_결과다(results):
    combo = (True, True, True, True)
    again = separate_objects(MASK.copy(), "종자", settings_of(*combo))
    first = results[combo]
    assert again["labels"].tobytes() == first["labels"].tobytes()
    for key in ("objects", "excluded", "counts", "conditions", "n_objects"):
        assert again[key] == first[key]
    # uint8, 포트란 순서, 읽기 전용 입력도 같은 결과
    frozen = np.asfortranarray(MASK.astype(np.uint8))
    frozen.setflags(write=False)
    other = separate_objects(frozen, "종자", settings_of(*combo))
    assert other["labels"].tobytes() == first["labels"].tobytes()
