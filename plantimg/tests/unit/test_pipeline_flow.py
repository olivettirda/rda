"""plantimg.pipeline.separate_objects: 검증 보고 I-01, G-01, O-01, O-02 의 회귀 시험과 설정 확인.

기대값은 합성 마스크를 만들 때 아는 정답(낟알 수, 낟알 픽셀 수, 갇힌 틈의 픽셀)에서 가져옵니다.
분리된 낟알의 넓이는 분리선이 어디로 지나는지에 따라 몇 % 달라지므로, 한 알 넓이의 3 % 이내로 봅니다
(통합 시험 tests/integration 과 같은 허용 범위)이거나, 낟알 정답 픽셀로 '자기 낟알만의 픽셀은 분리선만큼만
빼고 모두 갖고, 자기 낟알 밖으로는 나가지 않는다'를 확인합니다. 분리되지 않은 물체는 픽셀 그대로입니다.
"""

import math

import numpy as np
import pytest

from plantimg.measure import measure_labels, measure_objects
from plantimg.pipeline import RECIPE_DEFAULTS, SETTING_KEYS, resolve_settings, separate_objects
from plantimg.segment import POSTPROCESS_DEFAULTS, SPLIT_TOUCHING_DEFAULTS, fill_holes

A, B = 60, 30       # 낟알 타원의 반지름(px)


def ell(shape, cx, cy, a, b, deg=0.0):
    """픽셀 중심이 타원 안(경계 포함)이면 True."""
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x = xx + 0.5 - cx
    y = yy + 0.5 - cy
    t = math.radians(deg)
    u = x * math.cos(t) + y * math.sin(t)
    v = -x * math.sin(t) + y * math.cos(t)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def areas(result):
    return [o["area_px"] for o in result["objects"]]


def assert_pieces_match_grains(labels, grains, line_px):
    """맞닿은 낟알들이 낟알마다 한 물체로 나뉘었는지 정답 픽셀로 확인합니다.

    낟알 i 의 물체는 (가) 낟알 i 만의 픽셀(다른 낟알과 겹치지 않은 곳)을 분리선 픽셀 수만큼만 빼고
    모두 가지며, (나) 낟알 i 의 픽셀 밖으로는 낟알 넓이의 1 % 까지만 나갑니다(분리선은 거리 지도로
    정해지므로 정답 경계를 픽셀 단위로 따르지는 않습니다. 1차 검증 배치에서 가장 많이 나간 것이 11 px, 0.2 %).
    물체 넓이의 합은 낟알 합집합에서 분리선 픽셀을 뺀 것과 같습니다(틈은 메우지 않으므로).
    """
    union = np.zeros(labels.shape, dtype=bool)
    for g in grains:
        union |= g
    used = set()
    for i, g in enumerate(grains):
        others = np.zeros(labels.shape, dtype=bool)
        for j, h in enumerate(grains):
            if j != i:
                others |= h
        own = g & ~others
        values = labels[own]
        values = values[values > 0]
        label = int(np.bincount(values).argmax())
        assert label not in used, "두 낟알이 한 물체로 남았습니다"
        used.add(label)
        piece = labels == label
        assert int((own & ~piece).sum()) <= line_px
        assert int((piece & ~g).sum()) <= 0.01 * int(g.sum()), "물체가 낟알 밖으로 많이 나갔습니다"
    assert int((labels > 0).sum()) == int(union.sum()) - line_px


def assert_measure_consistent(labels):
    """서로 다른 라벨이 맞닿지 않아 measure_labels 와 measure_objects(labels > 0) 가 같아야 합니다."""
    assert labels.dtype == np.int32
    assert measure_labels(labels) == measure_objects(labels > 0)


# ---------------------------------------------------------------------------
# I-01: 맞닿은 세 알 사이에 갇힌 배경
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("ov_flank", [2, 4, 8])
@pytest.mark.parametrize("ov_end", [2, 4, 8, 12])
def test_I01_세_알_묶음은_종자_기본값에_분리를_켜면_셋이고_틈은_메우지_않는다(ov_flank, ov_end):
    shape = (400, 400)
    g1 = ell(shape, 200 - B + ov_flank / 2, 220, A, B, 90)
    g2 = ell(shape, 200 + B - ov_flank / 2, 220, A, B, 90)
    g3 = ell(shape, 200, 220 - A - B + ov_end, A, B, 0)
    mask = g1 | g2 | g3
    gap = fill_holes(mask) & ~mask                  # 세 알 사이에 갇힌 배경(정의로 계산)
    one = int(ell(shape, 200, 200, A, B).sum())
    r = separate_objects(mask, "종자", {"split": True})
    assert r["n_objects"] == 3
    assert_pieces_match_grains(r["labels"], [g1, g2, g3], r["counts"]["split_line_px"])
    for a in areas(r):
        assert a <= one
    assert not r["labels"][gap].any(), "갇힌 틈이 메워졌습니다"
    assert r["counts"]["holes_between_objects_px"] == int(gap.sum())
    # 세 알이 모두 한 덩어리이면 셋 다, 한 알이 떨어져 있으면 나머지 둘만 분리 표시를 답니다.
    flags = [o["flags"] for o in r["objects"]]
    assert all(f in ([], ["split"]) for f in flags) and flags.count(["split"]) >= 2
    assert_measure_consistent(r["labels"])


def test_I01_세_원이_삼각형_테를_이루어도_셋이고_가운데는_비어_있다():
    shape = (260, 260)
    radius = 40
    centres = [(90, 90), (90 + 2 * radius - 3, 90),
               (90 + radius - 1.5, 90 + (2 * radius - 3) * math.sqrt(3) / 2)]
    discs = [ell(shape, cx, cy, radius, radius) for cx, cy in centres]
    mask = discs[0] | discs[1] | discs[2]
    gap = fill_holes(mask) & ~mask
    assert gap.sum() > 0
    r = separate_objects(mask, "종자", {"split": True})
    assert r["n_objects"] == 3
    assert_pieces_match_grains(r["labels"], discs, r["counts"]["split_line_px"])
    assert not r["labels"][gap].any()


# ---------------------------------------------------------------------------
# G-01: 네 변의 밝은 띠
# ---------------------------------------------------------------------------

def _frame_scene(sides):
    shape = (300, 420)
    grains = [ell(shape, 100, 100, A, B, 0), ell(shape, 300, 110, A, B, 40), ell(shape, 200, 220, A, B, 90)]
    hole = ell(shape, 104, 100, 5, 5)                     # 첫 낟알의 반사광 구멍
    mask = grains[0] | grains[1] | grains[2]
    mask &= ~hole
    w = 6
    if "T" in sides:
        mask[:w] = True
    if "B" in sides:
        mask[-w:] = True
    if "L" in sides:
        mask[:, :w] = True
    if "R" in sides:
        mask[:, -w:] = True
    return mask, grains, hole


@pytest.mark.parametrize("sides", ["", "L", "TLR", "TLRB"])
@pytest.mark.parametrize("split", [False, True])
def test_G01_네_변에_띠가_있어도_안쪽_낟알은_남는다(sides, split):
    mask, grains, hole = _frame_scene(sides)
    r = separate_objects(mask, "종자", {"split": split})
    assert r["n_objects"] == 3
    # 낟알은 서로 떨어져 있으므로 분리를 켜도 픽셀 그대로이고, 반사광 구멍은 메워집니다.
    got = sorted(areas(r))
    assert got == sorted(int(g.sum()) for g in grains)
    assert r["labels"][hole].all()
    assert all(e["reason"] == "edge" for e in r["excluded"])
    assert (len(r["excluded"]) > 0) == (sides != "")


# ---------------------------------------------------------------------------
# O-01: 테두리 낟알과 맞닿은 안쪽 낟알
# ---------------------------------------------------------------------------

def _edge_contact_scene():
    shape = (300, 400)
    edge = ell(shape, 40, 150, A, B, 0)               # 왼쪽 변에 닿음(x: -20 ~ 100)
    inner = ell(shape, 40 + 116, 150, A, B, 0)        # 4 px 겹쳐 맞닿음
    lone = ell(shape, 300, 60, 30, 20, 0)
    return edge, inner, lone


def test_O01_분리를_켜면_테두리_낟알만_빠지고_맞닿은_안쪽_낟알은_남는다():
    edge, inner, lone = _edge_contact_scene()
    r = separate_objects(edge | inner | lone, "종자", {"split": True})
    assert r["n_objects"] == 2
    by_area = sorted(areas(r))
    assert by_area[0] == int(lone.sum())                          # 혼자 있는 낟알은 픽셀 그대로
    assert by_area[1] == pytest.approx(int(inner.sum()), rel=0.03)
    assert [e["reason"] for e in r["excluded"]] == ["edge"]
    assert r["excluded"][0]["touches_edge"] and r["excluded"][0]["split"]
    assert r["excluded"][0]["bbox"][0] == 0
    # 안쪽 낟알은 분리로 생긴 물체라는 표시를 답니다. 테두리에는 닿지 않습니다.
    inner_obj = [o for o in r["objects"] if o["area_px"] == by_area[1]][0]
    assert inner_obj["flags"] == ["split"]


def test_O01_분리를_끄면_한_덩어리라_통째로_빠진다():
    edge, inner, lone = _edge_contact_scene()
    r = separate_objects(edge | inner | lone, "종자", {"split": False})
    assert areas(r) == [int(lone.sum())]
    assert [e["reason"] for e in r["excluded"]] == ["edge"]
    assert r["excluded"][0]["area_px"] == int((edge | inner).sum())


def test_O01_가장자리_제외를_끄면_테두리_물체에_edge_표시가_붙는다():
    edge, inner, lone = _edge_contact_scene()
    r = separate_objects(edge | inner | lone, "종자", {"split": True, "exclude_edges": False})
    assert r["n_objects"] == 3
    flags = sorted(tuple(o["flags"]) for o in r["objects"])
    assert flags == [(), ("split",), ("split", "edge")]
    assert r["excluded"] == []


# ---------------------------------------------------------------------------
# O-02: 분리로 생긴 작은 조각
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("radius, overlap", [(3, 0), (4, 0), (4, 1)])
def test_O02_분리로_생긴_최소_면적_미만_조각은_빠진다(radius, overlap):
    shape = (200, 300)
    big = ell(shape, 120, 100, A, B, 0)
    bump = ell(shape, 180 + radius - overlap, 100, radius, radius, 0)
    assert int(bump.sum()) < 2 * POSTPROCESS_DEFAULTS["종자"]["min_area"]
    loose = separate_objects(big | bump, "종자", {"split": True, "min_area_px": 0})
    r = separate_objects(big | bump, "종자", {"split": True})
    if loose["n_objects"] == 1:
        pytest.skip("이 배치에서는 분리가 돌기를 떼지 않았습니다(split.py 의 판단)")
    small = [o["area_px"] for o in loose["objects"] if o["area_px"] < 50]
    assert len(small) == 1
    assert r["n_objects"] == 1
    # 남은 낟알: 원래 낟알 픽셀에서 분리선만큼만 다를 수 있습니다.
    assert int(big.sum()) - loose["counts"]["split_line_px"] <= areas(r)[0] <= int((big | bump).sum())
    assert [(e["reason"], e["area_px"], e["split"]) for e in r["excluded"]] == [("small", small[0], True)]
    # 남은 낟알은 짝이 빠졌어도 분리로 생긴 물체라는 표시를 그대로 답니다(siblings 는 비어 있음).
    assert r["objects"][0]["flags"] == ["split"] and r["objects"][0]["siblings"] == []


def test_O02_넓이가_최소_면적과_같은_물체는_남는다():
    mask = np.zeros((40, 40), dtype=bool)
    mask[5:10, 5:15] = True                           # 50 px
    mask[20:27, 20:27] = True                         # 49 px
    r = separate_objects(mask, "종자")
    assert areas(r) == [50]
    assert r["counts"]["specks_removed"] == 1 and r["counts"]["speck_px"] == 49


# ---------------------------------------------------------------------------
# 레시피와 설정
# ---------------------------------------------------------------------------

def test_레시피_기본값은_segment_의_기본값과_같은_값이다():
    assert set(RECIPE_DEFAULTS) == set(POSTPROCESS_DEFAULTS) == set(SPLIT_TOUCHING_DEFAULTS)
    for name, cfg in RECIPE_DEFAULTS.items():
        assert set(cfg) == set(SETTING_KEYS)
        post = POSTPROCESS_DEFAULTS[name]
        assert cfg["min_area_px"] == post["min_area"] == 50
        assert cfg["fill"] == post["fill"]
        assert cfg["exclude_edges"] == post["exclude_edges"]
        assert cfg["split"] == SPLIT_TOUCHING_DEFAULTS[name]
        assert cfg["min_area_mm2"] is None


def test_레시피_기본값은_SPEC_5_3_표와_같다():
    # SPEC 5.3: 잡티 켬/켬/켬, 구멍 켬/선택/끔, 가장자리 켬/끔/끔, 분리 선택/끔/끔
    seed, leaf, stem = RECIPE_DEFAULTS["종자"], RECIPE_DEFAULTS["잎"], RECIPE_DEFAULTS["줄기 단면"]
    assert (seed["fill"], leaf["fill"], stem["fill"]) == (True, False, False)
    assert (seed["exclude_edges"], leaf["exclude_edges"], stem["exclude_edges"]) == (True, False, False)
    assert (leaf["split"], stem["split"]) == (False, False)
    assert all(c["min_area_px"] > 0 for c in (seed, leaf, stem))


def test_설정_덮어쓰기와_잘못된_설정():
    cfg = resolve_settings("종자", {"split": True})
    assert cfg["split"] is True and cfg["fill"] is True and cfg["min_area_px"] == 50
    cfg = resolve_settings("종자", {"min_area_mm2": 0.1}, mm_per_px=0.04)
    assert cfg["min_area_px"] is None and cfg["min_area_mm2"] == 0.1
    with pytest.raises(ValueError):
        resolve_settings("종자", {"min_area_mm2": 0.1})                 # 축척 없음
    with pytest.raises(ValueError):
        resolve_settings("종자", {"min_area_mm2": 0.1, "min_area_px": 3}, mm_per_px=0.04)
    with pytest.raises(ValueError):
        resolve_settings("종자", {"fil": True})                         # 오타
    with pytest.raises(ValueError):
        resolve_settings("현미", None)
    with pytest.raises(ValueError):
        resolve_settings("종자", {"split": 1})
    with pytest.raises(ValueError):
        resolve_settings("종자", {"min_area_px": -1})
    with pytest.raises(ValueError):
        separate_objects(np.zeros((3, 3, 3)), "종자")
    # 넘긴 settings dict 는 바뀌지 않습니다.
    given = {"min_area_mm2": 0.1}
    resolve_settings("종자", given, mm_per_px=0.04)
    assert given == {"min_area_mm2": 0.1}


def test_mm2_최소_면적은_계측과_같은_산술로_판정한다():
    s = 25.4 / 600
    mask = np.zeros((40, 60), dtype=bool)
    mask[5:10, 5:15] = True                           # 50 px
    mask[20:27, 20:27] = True                         # 49 px
    threshold = (50 * s) * s                          # 50 px 의 면적(mm²)을 measure 와 같은 순서로
    r = separate_objects(mask, "잎", {"min_area_mm2": threshold}, mm_per_px=s)
    assert areas(r) == [50]
    assert r["conditions"]["min_area_mm2"] == threshold and r["conditions"]["min_area_px"] is None
    rows = measure_labels(r["labels"], mm_per_px=s)
    assert rows[0]["Area"] >= threshold


def test_빈_마스크와_전부_물체와_입력_보존():
    r = separate_objects(np.zeros((30, 40), dtype=bool), "종자")
    assert r["n_objects"] == 0 and r["labels"].shape == (30, 40) and r["labels"].dtype == np.int32
    r = separate_objects(np.zeros((0, 5), dtype=bool), "종자")
    assert r["labels"].shape == (0, 5)
    full = np.ones((30, 40), dtype=np.uint8)
    r = separate_objects(full, "종자")
    assert r["n_objects"] == 0 and r["excluded"][0]["reason"] == "edge"
    r = separate_objects(full, "잎")
    assert areas(r) == [1200] and r["objects"][0]["flags"] == ["edge"]
    before = full.copy()
    separate_objects(full, "종자", {"split": True})
    assert np.array_equal(before, full)
    # 잡티만 있는 영상
    specks = np.zeros((30, 40), dtype=bool)
    specks[3:5, 3:5] = True
    r = separate_objects(specks, "종자")
    assert r["n_objects"] == 0 and r["counts"]["specks_removed"] == 1 and r["excluded"] == []


def test_O02_분리가_작은_조각을_내면_최종_물체에서_빠진다_분리_결과를_손으로_정한_경우(monkeypatch):
    # 분리의 판단(split.py)과 상관없이 5) 단계의 정의만 봅니다. 10 × 10 정사각형을 세로 분리선(x = 7)
    # 으로 나눠 70 px 과 20 px 조각을 만든 '분리 결과'를 대신 돌려주게 합니다.
    import plantimg.pipeline as pipeline

    mask = np.zeros((20, 20), dtype=bool)
    mask[5:15, 5:15] = True

    def fake_split(m):
        labels = np.zeros(m.shape, dtype=np.int32)
        labels[5:15, 5:12] = 1
        labels[5:15, 13:15] = 2
        info = {
            "n_labels": 2, "n_parents": 1,
            "parent": np.array([0, 1, 1], dtype=np.int32),
            "n_parts": np.array([0, 2, 2], dtype=np.int32),
            "is_split": np.array([False, True, True]),
            "split_labels": [1, 2], "n_line_pixels": 10, "n_rejected_cuts": 0,
        }
        return labels, info

    monkeypatch.setattr(pipeline, "split_touching_info", fake_split)
    r = pipeline.separate_objects(mask, "종자", {"split": True})
    assert areas(r) == [70]
    assert r["excluded"] == [{
        "reason": "small", "area_px": 20, "area_mm2": None, "bbox": [13, 5, 2, 10],
        "centroid": [14.0, 10.0], "first_pixel": [13, 5], "touches_edge": False, "split": True,
    }]
    assert not r["labels"][:, 12].any(), "분리선은 0 으로 남아야 합니다"
    r = pipeline.separate_objects(mask, "종자", {"split": True, "min_area_px": 20})
    assert areas(r) == [70, 20]
    assert [o["siblings"] for o in r["objects"]] == [[2], [1]]
    assert [o["n_parts"] for o in r["objects"]] == [2, 2]
