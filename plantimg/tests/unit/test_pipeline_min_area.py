"""사용자 결정 D4(2026-12-08): 최소 면적의 기본값은 mm² 기준, 축척이 없을 때만 50 px.

기대값의 출처
- mm² 기본값은 '600 dpi 에서 50 px 와 같은 넓이' = 50 × (25.4 / 600)² mm² 입니다(결정 그대로의 식).
- dpi 마다의 px 문턱은 손으로 계산합니다: 50 × (25.4/600)² ÷ (25.4/dpi)² = 50 × (dpi/600)².
  600 dpi → 50, 300 dpi → 12.5, 1200 dpi → 200, PNG 의 600 dpi(23622 px/m → 599.9988 dpi) → 49.9998.
- 물체는 넓이를 정해 만든 직사각형이고, 넓이가 문턱 이상이면 남습니다(SPEC 5.3, 기존 규칙).
이 파일의 시험은 bd4d3b5 판(mm² 기본값이 없던 판)에서는 실패합니다(DEFAULT_MIN_AREA_MM2 가 없음).
"""

import json

import numpy as np
import pytest

from plantimg.pipeline import (
    DEFAULT_MIN_AREA_MM2,
    DEFAULT_MIN_AREA_PX,
    RECIPE_DEFAULTS,
    analyze_image,
    resolve_settings,
    separate_objects,
)
from plantimg.scale import mm_per_px_from_dpi

RECIPES = list(RECIPE_DEFAULTS)
S600 = 25.4 / 600
PNG_600_DPI = 23622 * 0.0254            # PNG 는 해상도를 정수 px/m 로 적습니다(round(600 / 0.0254) = 23622)


def rect_scene(areas, height=20):
    """넓이가 areas 인 직사각형(높이 1~10 줄)을 3 px 씩 떨어뜨려 가로로 놓은 마스크."""
    sizes = []
    for a in areas:
        h = next(k for k in (10, 7, 5, 3, 1) if a % k == 0)
        sizes.append((h, a // h))
    mask = np.zeros((height, 4 + sum(w + 3 for _, w in sizes)), dtype=bool)
    x = 2
    for h, w in sizes:
        mask[5:5 + h, x:x + w] = True
        x += w + 3
    assert [int(v) for v in np.bincount(__import__("scipy").ndimage.label(mask)[0].ravel())[1:]] == list(areas)
    return mask


def kept_areas(result):
    return sorted(o["area_px"] for o in result["objects"])


def test_기본값_상수는_결정의_식_그대로다():
    assert DEFAULT_MIN_AREA_PX == 50
    assert DEFAULT_MIN_AREA_MM2 == 50 * (25.4 / 600) ** 2
    assert 0.0896 < DEFAULT_MIN_AREA_MM2 < 0.0897
    for name in RECIPES:                                # 세 레시피가 같은 기본값을 씁니다
        cfg = resolve_settings(name, None, mm_per_px=S600)
        assert cfg["min_area_mm2"] == DEFAULT_MIN_AREA_MM2 and cfg["min_area_px"] is None
        cfg = resolve_settings(name, None)
        assert cfg["min_area_px"] == DEFAULT_MIN_AREA_PX and cfg["min_area_mm2"] is None


@pytest.mark.parametrize("recipe", RECIPES)
@pytest.mark.parametrize("scale", [None, S600, mm_per_px_from_dpi(PNG_600_DPI), 25.4 / 600.0],
                         ids=["축척없음", "600dpi", "PNG600dpi", "600dpi_다른식"])
def test_600dpi_와_축척_없음에서는_49_50_51_px_판정이_예전과_같다(recipe, scale):
    # 예전(50 px): 49 는 빠지고 50, 51 은 남습니다. 잡티 단계(조각)와 크기 단계(최종 물체)가 같은 규칙입니다.
    mask = rect_scene([49, 50, 51, 12, 13, 199, 200])
    r = separate_objects(mask, recipe, {"exclude_edges": False}, mm_per_px=scale)
    assert kept_areas(r) == [50, 51, 199, 200]
    assert r["counts"]["specks_removed"] == 3 and r["counts"]["speck_px"] == 49 + 12 + 13


@pytest.mark.parametrize("dpi, kept", [
    (300, [13, 49, 50, 51, 199, 200, 201]),             # 문턱 12.5 px
    (299.9994, [13, 49, 50, 51, 199, 200, 201]),        # PNG 의 300 dpi(11811 px/m): 12.49995 px
    (1200, [200, 201]),                                 # 문턱 200 px
    (1199.9976, [200, 201]),                            # PNG 의 1200 dpi(47244 px/m): 199.9992 px
])
def test_다른_해상도에서는_mm2_기본값을_그_영상의_px_로_바꿔_쓴다(dpi, kept):
    mask = rect_scene([12, 13, 49, 50, 51, 199, 200, 201])
    for recipe in RECIPES:
        r = separate_objects(mask, recipe, {"exclude_edges": False}, mm_per_px=25.4 / dpi)
        assert kept_areas(r) == kept, recipe


@pytest.mark.parametrize("dpi, px", [(600, 50.0), (300, 12.5), (1200, 200.0)])
def test_분석_조건에_실제로_쓴_최소_면적을_남긴다(dpi, px):
    s = 25.4 / dpi
    r = separate_objects(rect_scene([50]), "종자", None, mm_per_px=s)
    used = r["conditions"]["min_area_used"]
    assert used == {"value": DEFAULT_MIN_AREA_MM2, "unit": "mm2", "px_equivalent": px, "source": "기본값(mm²)"}
    assert r["conditions"]["min_area_mm2"] == DEFAULT_MIN_AREA_MM2 and r["conditions"]["min_area_px"] is None
    assert json.loads(json.dumps(r["conditions"], ensure_ascii=False))["min_area_used"]["px_equivalent"] == px


def test_PNG_600dpi_축척의_px_문턱은_49_9998_이다():
    s = mm_per_px_from_dpi(PNG_600_DPI)
    used = separate_objects(rect_scene([50]), "종자", None, mm_per_px=s)["conditions"]["min_area_used"]
    assert used["px_equivalent"] == pytest.approx(50 * (PNG_600_DPI / 600) ** 2, rel=1e-12)
    assert 49.9997 < used["px_equivalent"] < 49.9999


def test_축척이_없으면_px_기본값이고_출처를_적는다():
    used = separate_objects(rect_scene([50]), "잎")["conditions"]["min_area_used"]
    assert used == {"value": 50, "unit": "px", "px_equivalent": 50, "source": "기본값(px, 축척 없음)"}


def test_사용자가_준_최소_면적은_예전_뜻_그대로다():
    mask = rect_scene([12, 13, 49, 50, 199, 200])
    s300 = 25.4 / 300
    # min_area_px 를 주면 축척이 있어도 px 입니다.
    r = separate_objects(mask, "종자", {"min_area_px": 50, "exclude_edges": False}, mm_per_px=s300)
    assert kept_areas(r) == [50, 199, 200]
    assert r["conditions"]["min_area_used"] == {"value": 50, "unit": "px", "px_equivalent": 50,
                                                "source": "사용자 설정"}
    # min_area_mm2 를 주면 mm² 입니다(13 px × (25.4/300)² ≈ 0.0932 mm²).
    r = separate_objects(mask, "종자", {"min_area_mm2": 0.09, "exclude_edges": False}, mm_per_px=s300)
    assert kept_areas(r) == [13, 49, 50, 199, 200]
    assert r["conditions"]["min_area_used"]["source"] == "사용자 설정"
    # 0 과 'None 둘 다'는 끕니다(예전 규칙).
    for given in ({"min_area_px": 0}, {"min_area_px": None}, {"min_area_mm2": 0}):
        r = separate_objects(mask, "종자", dict(given, exclude_edges=False), mm_per_px=s300)
        assert kept_areas(r) == [12, 13, 49, 50, 199, 200], given
    # 오류 규칙도 예전 그대로입니다.
    with pytest.raises(ValueError):
        resolve_settings("종자", {"min_area_mm2": 0.1})
    with pytest.raises(ValueError):
        resolve_settings("종자", {"min_area_mm2": 0.1, "min_area_px": 3}, mm_per_px=s300)
    with pytest.raises(ValueError):
        resolve_settings("종자", None, mm_per_px=-1.0)


def test_mm2_문턱과_넓이가_상대_1e_9_안에서_같으면_남긴다():
    s = S600
    mask = rect_scene([49, 50])
    exact = (50 * s) * s
    for value, kept in [
        (50 * (s * s), [50]),                    # 계산 순서만 다른 같은 값
        (exact * (1 + 5e-10), [50]),             # 상대 5e-10 위: 같은 넓이로 봅니다
        (exact * (1 - 5e-10), [50]),
        (exact * (1 + 1e-6), []),                # 상대 1e-6 위: 50 px 는 빠집니다
        (exact * (1 - 1e-6), [50]),              # 49 px 는 2 % 아래라 빠집니다
    ]:
        r = separate_objects(mask, "잎", {"min_area_mm2": value}, mm_per_px=s)
        assert kept_areas(r) == kept, value


def test_analyze_image_도_같은_기본값을_쓴다():
    mask = rect_scene([12, 13, 49, 50, 199, 200])
    rgb = np.zeros(mask.shape + (3,), dtype=np.uint8)
    rgb[mask] = (200, 180, 120)
    samples = {"배경": (0, 0, 0), "물체": (200, 180, 120)}
    for dpi, n in [(600, 3), (300, 5), (1200, 1)]:
        r = analyze_image(rgb, samples, mm_per_px=25.4 / dpi, recipe="잎")
        assert len(r["rows"]) == n, dpi
        assert r["conditions"]["objects"]["min_area_used"]["source"] == "기본값(mm²)"
    r = analyze_image(rgb, samples, recipe="잎")
    assert len(r["rows"]) == 3 and r["conditions"]["objects"]["min_area_used"]["unit"] == "px"
