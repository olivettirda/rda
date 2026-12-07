"""a04: classify_by_samples 로 구한 범주별 넓이와 비율이 정답과 같은지 확인합니다(임시 기준).

docs/SPEC.md 8장: classify_by_samples(rgb, samples) -> (labels, names)
    samples: {"범주": (R, G, B)}. 배경도 범주로 넣는다.
docs/SPEC.md 5.1: 픽셀마다 CIELAB 공간에서 가장 가까운 표본색의 범주로 분류한다.

기대값의 출처는 (가) 합성 영상을 만들 때 아는 정답(범주 지도의 픽셀 수)뿐입니다.
허용오차(SPEC 8장 test_04): 깨끗한 영상은 픽셀 수 일치. 번짐·잡음 영상은 넓이 0.5 %, 비율 0.5 %p.

[가정] (README.md 에도 적었습니다)
  - labels 는 (H, W) 정수 배열이고, labels[y, x] = i 는 names[i] 범주라는 뜻입니다.
  - names 는 samples(dict)의 키 순서와 같습니다.
  - '넓이 0.5 %'는 물체(배경이 아닌 픽셀) 넓이의 상대오차, '비율 0.5 %p'는 물체 넓이에 대한
    범주 비율(%)의 차이로 해석했습니다.
"""

from __future__ import annotations

import numpy as np
import pytest
from scipy import ndimage

from . import synth

AREA_TOL = 0.005      # 넓이 0.5 %
RATIO_TOL_PP = 0.5    # 비율 0.5 %p
EIGHT = np.ones((3, 3), dtype=int)


def classify(api, scene, order=None):
    """장면을 분류하고 {범주 이름: bool 마스크} 로 돌려드립니다(names 의 순서에 기대지 않습니다)."""
    samples = scene["colors"] if order is None else {k: scene["colors"][k] for k in order}
    labels, names = api.classify_by_samples(scene["rgb"], samples)
    labels = np.asarray(labels)
    names = list(names)
    assert labels.shape == scene["rgb"].shape[:2], "labels 의 모양이 (H, W) 가 아닙니다: %s" % (labels.shape,)
    assert np.issubdtype(labels.dtype, np.integer), "labels 는 정수 배열이어야 합니다: %s" % labels.dtype
    assert sorted(names) == sorted(samples), "names 가 표본의 범주와 다릅니다: %s" % names
    assert labels.min() >= 0 and labels.max() < len(names), "labels 의 값이 names 의 번호 범위를 벗어났습니다."
    return {name: labels == names.index(name) for name in samples}


def truth_masks(scene):
    return {name: scene["truth"] == i for i, name in enumerate(scene["names"])}


def assert_counts_equal(got, truth):
    bad = ["%s: 나온 값 %d, 정답 %d" % (k, int(got[k].sum()), int(truth[k].sum()))
           for k in truth if int(got[k].sum()) != int(truth[k].sum())]
    assert not bad, "범주별 픽셀 수가 정답과 다릅니다:\n  " + "\n  ".join(bad)


def grain_components(not_background, min_area=1000):
    """배경이 아닌 픽셀을 8-연결로 묶고, 잡티(min_area 미만)는 버립니다. (라벨 영상, 큰 라벨 목록)"""
    lab, n = ndimage.label(not_background, structure=EIGHT)
    sizes = ndimage.sum(not_background, lab, index=np.arange(1, n + 1))
    return lab, [i + 1 for i, s in enumerate(sizes) if s >= min_area]


# ---------------------------------------------------------------------------
# 반환 형식
# ---------------------------------------------------------------------------

def test_반환은_labels_와_names(api):
    scene = synth.scene_c01_grain_embryo()
    out = api.classify_by_samples(scene["rgb"], scene["colors"])
    assert isinstance(out, tuple) and len(out) == 2
    labels, names = out
    assert isinstance(labels, np.ndarray)
    assert labels.shape == scene["rgb"].shape[:2]
    assert np.issubdtype(labels.dtype, np.integer)
    assert all(isinstance(n, str) for n in names)
    assert sorted(names) == sorted(scene["colors"])


def test_names_는_samples_의_키_순서(api):
    """[가정] names 는 samples(dict)의 키 순서 그대로입니다(명세의 서명에서 미루어 정했습니다)."""
    scene = synth.scene_c02_leaf_lesions()
    for order in (["배경", "건전", "황화", "괴사"], ["괴사", "건전", "배경", "황화"]):
        samples = {k: scene["colors"][k] for k in order}
        _, names = api.classify_by_samples(scene["rgb"], samples)
        assert list(names) == order


def test_표본_순서를_바꿔도_범주별_픽셀_수는_같다(api):
    # 출처 (가): 정답은 표본을 주는 순서와 무관합니다(배경이 첫 번째가 아니어도 됩니다).
    scene = synth.scene_c02_leaf_lesions()
    got = classify(api, scene, order=["황화", "괴사", "배경", "건전"])
    assert_counts_equal(got, truth_masks(scene))


# ---------------------------------------------------------------------------
# C01: 낟알 안의 배
# ---------------------------------------------------------------------------

def test_C01_낟알의_배_깨끗한_영상은_픽셀_수_일치(api):
    # 출처 (가): 생성기의 범주 지도와 낟알별 픽셀 수.
    scene = synth.scene_c01_grain_embryo()
    got = classify(api, scene)
    truth = truth_masks(scene)
    assert_counts_equal(got, truth)
    for k in truth:
        assert np.array_equal(got[k], truth[k]), "%s 범주의 위치가 정답과 다릅니다." % k
    # 낟알마다: 낟알 = 배경이 아닌 8-연결 덩어리, 배면적비 = 배 / 낟알(SPEC 7장).
    lab, big = grain_components(~got["배경"])
    assert len(big) == len(scene["grains"])
    for g in scene["grains"]:
        cx, cy = g["center"]
        grain = lab == lab[int(cy), int(cx)]
        n_grain, n_embryo = int(grain.sum()), int((grain & got["배"]).sum())
        assert (n_grain, n_embryo) == (g["낟알"], g["배"])


def test_C01_낟알의_배_번짐_잡음_영상(api):
    # 출처 (가): 번짐·잡음을 넣기 전의 정답. 허용오차: 넓이 0.5 %, 비율 0.5 %p.
    # 이 장면은 배경(남색)과 배유(크림색)가 섞인 테두리 색이 RGB 거리로는 배(갈색)에 가깝습니다.
    # CIELAB 에서 분류해야(SPEC 5.1) 허용오차 안에 들어옵니다.
    scene = synth.scene_c01_degraded()
    got = classify(api, scene)
    lab, big = grain_components(~got["배경"])
    assert len(big) == len(scene["grains"]), "낟알(1000 px 이상 덩어리) 수가 다릅니다: %d" % len(big)
    for g in scene["grains"]:
        cx, cy = g["center"]
        grain = lab == lab[int(cy), int(cx)]
        n_grain, n_embryo = int(grain.sum()), int((grain & got["배"]).sum())
        assert abs(n_grain - g["낟알"]) / g["낟알"] <= AREA_TOL, "낟알 넓이 %d, 정답 %d" % (n_grain, g["낟알"])
        ratio, ratio_true = 100.0 * n_embryo / n_grain, 100.0 * g["배"] / g["낟알"]
        assert abs(ratio - ratio_true) <= RATIO_TOL_PP, "배면적비 %.3f %%, 정답 %.3f %%" % (ratio, ratio_true)
        # 배_배유_면적비 = 배 / (낟알 − 배) 도 함께 봅니다(SPEC 7장). 분모가 작아 같은 오차가 약 1.4배로
        # 커지므로 허용오차도 그만큼(0.7 %p) 잡았습니다.
        r2 = 100.0 * n_embryo / (n_grain - n_embryo)
        r2_true = 100.0 * g["배"] / (g["낟알"] - g["배"])
        assert abs(r2 - r2_true) <= 1.4 * RATIO_TOL_PP


# ---------------------------------------------------------------------------
# C02: 잎의 황화·괴사 반점
# ---------------------------------------------------------------------------

def leaf_ratios(masks):
    """잎(배경이 아닌 픽셀) 넓이와 범주별 비율(%)을 돌려드립니다."""
    leaf = int((~masks["배경"]).sum())
    return leaf, {k: 100.0 * int(masks[k].sum()) / leaf for k in ("건전", "황화", "괴사")}


def test_C02_잎의_반점_깨끗한_영상은_픽셀_수_일치(api):
    # 출처 (가): 생성기의 범주 지도.
    scene = synth.scene_c02_leaf_lesions()
    got = classify(api, scene)
    truth = truth_masks(scene)
    assert_counts_equal(got, truth)
    for k in truth:
        assert np.array_equal(got[k], truth[k]), "%s 범주의 위치가 정답과 다릅니다." % k
    leaf, ratios = leaf_ratios(got)
    leaf_true, ratios_true = leaf_ratios(truth)
    assert leaf == leaf_true
    assert ratios == pytest.approx(ratios_true, abs=1e-12)
    assert sum(ratios.values()) == pytest.approx(100.0)


def test_C02_잎의_반점_번짐_잡음_영상(api):
    # 출처 (가): 번짐·잡음을 넣기 전의 정답. 허용오차: 넓이 0.5 %, 비율 0.5 %p.
    scene = synth.scene_c02_degraded()
    got = classify(api, scene)
    leaf, ratios = leaf_ratios(got)
    leaf_true, ratios_true = leaf_ratios(truth_masks(scene))
    assert abs(leaf - leaf_true) / leaf_true <= AREA_TOL, "잎 넓이 %d, 정답 %d" % (leaf, leaf_true)
    bad = ["%s: %.3f %%, 정답 %.3f %%" % (k, ratios[k], ratios_true[k])
           for k in ratios if abs(ratios[k] - ratios_true[k]) > RATIO_TOL_PP]
    assert not bad, "범주 비율이 0.5 %p 넘게 다릅니다:\n  " + "\n  ".join(bad)


# ---------------------------------------------------------------------------
# C03: 밝은 배경의 염색한 줄기 단면(강 = 가운데 빈 곳)
# ---------------------------------------------------------------------------

def test_C03_줄기_단면_깨끗한_영상은_픽셀_수_일치(api):
    # 출처 (가): 생성기의 범주 지도, 바깥 윤곽 안쪽 전체 픽셀 수, 강 픽셀 수.
    scene = synth.scene_c03_stem_section()
    got = classify(api, scene)
    truth = truth_masks(scene)
    assert_counts_equal(got, truth)
    for k in truth:
        assert np.array_equal(got[k], truth[k]), "%s 범주의 위치가 정답과 다릅니다." % k
    # 강 = 조직(배경이 아닌 픽셀)으로 둘러싸인 배경색 구멍. 옅은 조직과 진한 조직이 모두 물체로
    # 잡혀야 강이 바르게 나옵니다(SPEC 5.2 의 함정: 진한 조직만 잡으면 강면적비가 0.757 이 됩니다).
    tissue = ~got["배경"]
    inside = ndimage.binary_fill_holes(tissue)
    lumen = inside & ~tissue
    assert int(inside.sum()) == scene["n_inside"]
    assert int(lumen.sum()) == scene["n_lumen"]
    # 강면적비 = 강 면적 / 바깥 윤곽 안쪽 전체 면적(SPEC 7장).
    ratio = lumen.sum() / inside.sum()
    assert ratio == pytest.approx(scene["n_lumen"] / scene["n_inside"], abs=1e-12)
    # 이 장면은 SPEC 5.2 의 C03 값(0.387)에 맞춰 만들었습니다.
    assert ratio == pytest.approx(0.387, abs=5e-4)
    # 벽면적 = 안쪽 전체 − 강 = 조직 픽셀 수.
    assert int(tissue.sum()) == scene["n_inside"] - scene["n_lumen"]


def test_C03_줄기_단면_잡음만_있는_영상(api):
    # 출처 (가): 잡음을 넣기 전의 정답. 허용오차: 넓이 0.5 %, 비율 0.5 %p.
    # 번짐은 넣지 않았습니다. 밝은 배경과 진한 조직이 섞인 테두리는 옅은 조직의 색과 비슷해져서,
    # CIELAB 최근접 분류를 정의대로 해도 넓이가 약 1 % 커지기 때문입니다(README 참고).
    scene = synth.scene_c03_stem_section()
    scene["rgb"] = synth.degrade(scene["rgb"], blur_sigma=0.0, noise_sigma=5.0, seed=synth.SEED + 2)
    got = classify(api, scene)
    tissue = ~got["배경"]
    # 잡음으로 생긴 1–2 픽셀짜리 구멍·잡티를 지웁니다(가장 큰 조직 덩어리와 가장 큰 구멍만 봅니다).
    lab, n = ndimage.label(tissue, structure=EIGHT)
    sizes = ndimage.sum(tissue, lab, index=np.arange(1, n + 1))
    main = lab == (int(np.argmax(sizes)) + 1)
    inside = ndimage.binary_fill_holes(main)
    hole_lab, hn = ndimage.label(inside & ~main)
    assert hn >= 1, "강(구멍)이 없습니다."
    hole_sizes = ndimage.sum(inside & ~main, hole_lab, index=np.arange(1, hn + 1))
    n_lumen = int(hole_sizes.max())
    n_inside = int(inside.sum())
    assert abs(n_inside - scene["n_inside"]) / scene["n_inside"] <= AREA_TOL
    ratio, ratio_true = 100.0 * n_lumen / n_inside, 100.0 * scene["n_lumen"] / scene["n_inside"]
    assert abs(ratio - ratio_true) <= RATIO_TOL_PP, "강면적비 %.3f %%, 정답 %.3f %%" % (ratio, ratio_true)
    # 조직 안의 범주 비율.
    truth = truth_masks(scene)
    n_tissue_true = scene["n_inside"] - scene["n_lumen"]
    for k in ("옅은조직", "진한조직"):
        r = 100.0 * int((got[k] & main).sum()) / int(main.sum())
        r_true = 100.0 * int(truth[k].sum()) / n_tissue_true
        assert abs(r - r_true) <= RATIO_TOL_PP, "%s 비율 %.3f %%, 정답 %.3f %%" % (k, r, r_true)
