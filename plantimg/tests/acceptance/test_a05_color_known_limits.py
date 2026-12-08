"""a05: 색 분류의 알려진 한계를 기록합니다(검증 AT-01). 이 파일의 xfail 은 통과 기준이 아닙니다.

SPEC 5.1 의 기본 방식은 '픽셀마다 CIELAB 에서 가장 가까운 표본색의 범주'입니다. 번진 테두리에서는
배경과 물체가 섞인 중간색이 생기는데, 범주 색의 배치에 따라 그 중간색이 제삼의 범주에 가장 가깝게
됩니다. 검정 배경 위의 현미에서는 배경-배유 중간색이 갈색 배로, 밝은 배경 위의 염색한 줄기
단면에서는 배경-진한 조직 중간색이 옅은 조직으로 갑니다. 물체가 작을수록 테두리의 몫이 커서
오차가 커집니다. 이것은 방식의 성질이고(사용자 결정 사항 S-01), 구현의 결함이 아닙니다.
2026-12-08 사용자 결정 D1(docs/DECISIONS.md): 값은 보정하지 않고, 이런 색 구성이면 화면과 QA 그림에
경고(analyze_image 의 warnings, code 'edge_midtone_category')를 보입니다. 그래서 아래 xfail 은 그대로 둡니다.

그래서 이 파일은 세 종류의 시험을 둡니다.
  1. 원인 확인(plantimg 를 부르지 않음): 정의에서 직접 계산해 중간색이 제삼의 범주로 가는지,
     정의대로 분류해도 SPEC 8장 허용오차를 넘는지 확인합니다. 출처 (나).
  2. 물체 수 확인(통과 기준): 한계가 있어도 낟알 수와 위치, 강의 존재는 맞아야 합니다. 출처 (가).
  3. 알려진 한계 기록: SPEC 8장 test_04 의 허용오차(넓이 0.5 %, 비율 0.5 %p)를 그대로 단언하고
     pytest.mark.xfail(strict=False, raises=AssertionError) 를 붙였습니다. 지금은 xfail 로 나오고,
     방식이 바뀌어 허용오차 안에 들어오면 XPASS 로 드러납니다. 수치는 단언 문구와 표준 출력에
     남깁니다(python -m pytest tests/acceptance -q -s -k 알려진_한계, 또는 --runxfail).

장면과 색은 synth.py 의 scene_grains_black_bg, scene_c03_degraded 에 있습니다. 번짐·잡음 세기는
C01 과 같은 번짐 1.0 px, 잡음 3 단계입니다.
"""

from __future__ import annotations

import numpy as np
import pytest
from scipy import ndimage

from . import synth
from .test_a04_color_ratio import AREA_TOL, EIGHT, RATIO_TOL_PP, classify, grain_components

KNOWN_LIMIT = pytest.mark.xfail(
    strict=False, raises=AssertionError,
    reason=("알려진 한계(검증 AT-01, 사용자 결정 사항 S-01): 가장 가까운 표본색 분류에서는 번진 테두리의 "
            "중간색이 제삼의 범주로 갑니다. 정의대로 분류해도 SPEC 8장의 허용오차를 넘습니다. "
            "사용자 결정 D1(2026-12-08): 보정하지 않고 경고만 보입니다(docs/DECISIONS.md)."))


# ---------------------------------------------------------------------------
# 정의에서 직접 계산하는 CIELAB 최근접 분류(plantimg 를 쓰지 않습니다)
# ---------------------------------------------------------------------------

def srgb_to_lab(rgb):
    """sRGB(0~255) 를 CIELAB(D65) 로 바꿉니다. IEC 61966-2-1 의 sRGB 식과 CIE 1976 L*a*b* 식 그대로입니다."""
    c = np.asarray(rgb, dtype=np.float64) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124564, 0.3575761, 0.1804375],
                  [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = lin @ m.T / np.array([0.95047, 1.0, 1.08883])
    eps, kappa = 216.0 / 24389.0, 24389.0 / 27.0
    f = np.where(xyz > eps, np.cbrt(xyz), (kappa * xyz + 16.0) / 116.0)
    return np.stack([116.0 * f[..., 1] - 16.0,
                     500.0 * (f[..., 0] - f[..., 1]),
                     200.0 * (f[..., 1] - f[..., 2])], axis=-1)


def nearest_category(rgb, colors):
    """픽셀마다 CIELAB 거리가 가장 가까운 범주의 번호(colors 의 키 순서)를 돌려드립니다."""
    names = list(colors)
    lab = srgb_to_lab(rgb)
    ref = srgb_to_lab(np.array([colors[n] for n in names], dtype=np.float64))
    d = ((lab[..., None, :] - ref) ** 2).sum(axis=-1)
    return np.argmin(d, axis=-1)


def reference_masks(scene):
    """정의대로 분류한 결과를 {범주 이름: bool 마스크} 로 돌려드립니다."""
    idx = nearest_category(scene["rgb"], scene["colors"])
    return {name: idx == i for i, name in enumerate(scene["colors"])}


# ---------------------------------------------------------------------------
# 오차 계산(분류 결과 -> 수치). 구현의 결과와 정의대로 분류한 결과에 똑같이 씁니다.
# ---------------------------------------------------------------------------

def grain_errors(scene, got):
    """낟알마다 넓이 오차(%)와 배면적비 오차(%p)를 구해 절댓값이 가장 큰 것을 돌려드립니다."""
    lab, big = grain_components(~got["배경"])
    found, area_err, ratio_err = 0, [], []
    for g in scene["grains"]:
        cx, cy = g["center"]
        i = lab[int(cy), int(cx)]
        if i == 0 or i not in big:
            continue
        found += 1
        grain = lab == i
        n_grain, n_embryo = int(grain.sum()), int((grain & got["배"]).sum())
        area_err.append(100.0 * (n_grain - g["낟알"]) / g["낟알"])
        ratio_err.append(100.0 * n_embryo / n_grain - 100.0 * g["배"] / g["낟알"])
    worst = (lambda v: max(v, key=abs) if v else float("nan"))
    return {"덩어리": len(big), "찾은 낟알": found, "넓이 %": worst(area_err), "배면적비 %p": worst(ratio_err)}


def stem_errors(scene, got):
    """C03: 바깥 윤곽 안쪽 넓이 오차(%), 강면적비 오차(%p), 조직 범주 비율 오차(%p)를 돌려드립니다.

    잡음으로 생긴 작은 구멍·잡티는 test_a04 의 잡음 판과 같은 방법(가장 큰 조직 덩어리와 가장 큰
    구멍)으로 지웁니다.
    """
    tissue = ~got["배경"]
    lab, n = ndimage.label(tissue, structure=EIGHT)
    if n == 0:
        return {"구멍": 0}
    sizes = ndimage.sum(tissue, lab, index=np.arange(1, n + 1))
    main = lab == (int(np.argmax(sizes)) + 1)
    inside = ndimage.binary_fill_holes(main)
    hole_lab, hn = ndimage.label(inside & ~main)
    if hn == 0:
        return {"구멍": 0}
    n_lumen = int(ndimage.sum(inside & ~main, hole_lab, index=np.arange(1, hn + 1)).max())
    n_inside = int(inside.sum())
    out = {"구멍": hn,
           "넓이 %": 100.0 * (n_inside - scene["n_inside"]) / scene["n_inside"],
           "강면적비 %p": 100.0 * n_lumen / n_inside - 100.0 * scene["n_lumen"] / scene["n_inside"]}
    n_tissue_true = scene["n_inside"] - scene["n_lumen"]
    for i, k in enumerate(scene["names"]):
        if k == "배경":
            continue
        r = 100.0 * int((got[k] & main).sum()) / int(main.sum())
        out[k + " %p"] = r - 100.0 * int((scene["truth"] == i).sum()) / n_tissue_true
    return out


def fmt(d):
    return ", ".join("%s %+.3f" % (k, v) if isinstance(v, float) else "%s %s" % (k, v) for k, v in d.items())


def over_tolerance(d):
    """SPEC 8장 test_04 허용오차(넓이 0.5 %, 비율 0.5 %p)를 넘은 항목 이름 목록입니다."""
    bad = []
    for k, v in d.items():
        if not isinstance(v, float):
            continue
        tol = 100.0 * AREA_TOL if k.endswith(" %") else RATIO_TOL_PP
        if not abs(v) <= tol:
            bad.append(k)
    return bad


# ---------------------------------------------------------------------------
# 1. 원인 확인(plantimg 를 부르지 않습니다). 출처 (나)
# ---------------------------------------------------------------------------

def mixed_colors_going_to(colors, a, b, third):
    """sRGB 에서 a 와 b 를 섞은 색(섞는 비 0~1, 1001 단계) 가운데 third 범주로 분류되는 비의 범위입니다."""
    t = np.linspace(0.0, 1.0, 1001)[:, None]
    mix = (1.0 - t) * np.array(colors[a], dtype=np.float64) + t * np.array(colors[b], dtype=np.float64)
    idx = nearest_category(mix, colors)
    hit = t[idx == list(colors).index(third), 0]
    return (float(hit.min()), float(hit.max())) if hit.size else None


def test_srgb_to_lab_이_알려진_값과_같다():
    # 출처 (나): 흰색(255,255,255)은 L* = 100, a* = b* = 0. 검정은 L* = 0. 50 % 회색(119,119,119)은 L* 약 50.
    lab = srgb_to_lab(np.array([[255, 255, 255], [0, 0, 0], [119, 119, 119]]))
    assert lab[0] == pytest.approx([100.0, 0.0, 0.0], abs=0.01)
    assert lab[1] == pytest.approx([0.0, 0.0, 0.0], abs=1e-9)
    assert lab[2][0] == pytest.approx(50.0, abs=0.5)
    assert abs(lab[2][1]) < 0.01 and abs(lab[2][2]) < 0.01


def test_한계의_원인_테두리의_중간색이_제삼의_범주에_가장_가깝다():
    # 출처 (나): 범주 색만으로 정해지는 성질입니다(구현과 무관).
    black = synth.BLACK_BG_COLORS
    span = mixed_colors_going_to(black, "배경", "배유", "배")
    assert span is not None, "검정 배경에서는 배경-배유 중간색 일부가 배로 가야 합니다."
    print("검정 배경: 배경-배유를 섞는 비 %.3f~%.3f 가 배로 분류됩니다." % span)
    span = mixed_colors_going_to(synth.C03_COLORS, "배경", "진한조직", "옅은조직")
    assert span is not None, "C03 에서는 배경-진한 조직 중간색 일부가 옅은 조직으로 가야 합니다."
    print("C03: 배경-진한 조직을 섞는 비 %.3f~%.3f 가 옅은 조직으로 분류됩니다." % span)
    # 대조: 통과 기준으로 쓰는 C01(남색 배경)은 배경-배유 중간색이 배로 가지 않습니다.
    assert mixed_colors_going_to(synth.C01_COLORS, "배경", "배유", "배") is None


@pytest.mark.parametrize("which", ["현미_600dpi", "현미_300dpi", "C03_번짐"])
def test_알려진_한계는_정의대로_분류해도_허용오차를_넘는다(which):
    # 출처 (나): 이 파일 안의 정의대로 분류(CIELAB 최근접)한 결과로 계산합니다. 이 시험이 실패하면
    # 장면이 한계를 보여 주지 못한다는 뜻이므로 아래 xfail 시험의 뜻도 함께 다시 봐야 합니다.
    if which == "C03_번짐":
        scene = synth.scene_c03_degraded()
        err = stem_errors(scene, reference_masks(scene))
        assert err["구멍"] >= 1
    else:
        scene = synth.scene_grains_black_bg(600 if which.endswith("600dpi") else 300)
        err = grain_errors(scene, reference_masks(scene))
        assert err["찾은 낟알"] == 3
    print("%s 정의대로: %s" % (which, fmt(err)))
    assert over_tolerance(err), "정의대로 분류해도 허용오차 안입니다: %s" % fmt(err)


# ---------------------------------------------------------------------------
# 2. 한계가 있어도 맞아야 하는 것(통과 기준). 출처 (가)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dpi", [600, 300])
def test_검정_배경_실제_크기_현미도_낟알_수와_위치는_맞다(api, dpi):
    scene = synth.scene_grains_black_bg(dpi)
    err = grain_errors(scene, classify(api, scene))
    assert err["덩어리"] == 3 and err["찾은 낟알"] == 3, fmt(err)


def test_C03_번짐_판도_조직_덩어리와_강은_찾는다(api):
    scene = synth.scene_c03_degraded()
    err = stem_errors(scene, classify(api, scene))
    assert err["구멍"] >= 1, "강(구멍)이 없습니다."


# ---------------------------------------------------------------------------
# 3. 알려진 한계 기록(xfail, strict=False). 단언은 SPEC 8장 test_04 의 허용오차 그대로입니다.
# ---------------------------------------------------------------------------

@KNOWN_LIMIT
@pytest.mark.parametrize("dpi", [600, 300])
def test_알려진_한계_검정_배경_실제_크기_현미의_넓이와_배면적비(api, dpi):
    # 출처 (가): 번짐·잡음을 넣기 전의 정답. 허용오차(다): 넓이 0.5 %, 비율 0.5 %p.
    # 검증 AT-01 의 관찰(번짐 1.0, 잡음 3): 600 dpi 넓이 +0.72 %, 배면적비 +4.28 %p,
    # 300 dpi 넓이 +1.37 %, 배면적비 +8.50 %p.
    scene = synth.scene_grains_black_bg(dpi)
    err = grain_errors(scene, classify(api, scene))
    ref = grain_errors(scene, reference_masks(scene))
    msg = "%d dpi 구현: %s / 정의대로: %s" % (dpi, fmt(err), fmt(ref))
    print("[알려진 한계] " + msg)
    assert err["찾은 낟알"] == 3, msg
    assert not over_tolerance(err), "허용오차를 넘었습니다(%s). %s" % (", ".join(over_tolerance(err)), msg)


@KNOWN_LIMIT
def test_알려진_한계_C03_번짐_판의_넓이와_비율(api):
    # 출처 (가): 번짐·잡음을 넣기 전의 정답. 허용오차(다): 넓이 0.5 %, 비율 0.5 %p.
    # README 가정 17: 검수자의 CIELAB 최근접 분류로 번짐 1.0 판의 바깥 윤곽 안쪽 넓이 +0.6 %.
    scene = synth.scene_c03_degraded()
    err = stem_errors(scene, classify(api, scene))
    ref = stem_errors(scene, reference_masks(scene))
    msg = "C03 구현: %s / 정의대로: %s" % (fmt(err), fmt(ref))
    print("[알려진 한계] " + msg)
    assert err["구멍"] >= 1, msg
    assert not over_tolerance(err), "허용오차를 넘었습니다(%s). %s" % (", ".join(over_tolerance(err)), msg)
