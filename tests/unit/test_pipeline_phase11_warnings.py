"""Phase 11 엔진 알림 둘의 넓힘 시험(합성 장면만).

- P11-A: large_object 가 '가장자리 물체 제외'로 빠진 물체도 봅니다(문턱 0.20·1000 mm² 그대로, details['edge_excluded']).
- P11-E: many_small_objects 의 details 에 최소 면적 제안 값(0.1 × 10번째 물체 넓이, 유효숫자 두 자리 내림)을 더합니다.
- P11-H: 제안 값으로 최소 면적을 정했을 때 남길 키(min_area_suggestion_record).
"""

import json

import numpy as np
import pytest

from plantimg import pipeline
from plantimg.pipeline import (
    MIN_AREA_ORIGIN_SUGGESTED,
    analyze_image,
    floor_significant,
    min_area_suggestion_record,
    suggested_min_area,
)
from tests.unit.test_pipeline_scan_warnings import (
    BLACK,
    GRAIN,
    check_new_text,
    check_order_and_conditions,
    codes,
    grains_and_dots_scene,
    paper_scene,
    the,
)

S600 = 25.4 / 600
PAPER = (120, 120, 120)


def _grains(rgb, centres, r=20):
    yy, xx = np.mgrid[:rgb.shape[0], :rgb.shape[1]]
    for cy, cx in centres:
        rgb[(yy - cy) ** 2 + (xx - cx) ** 2 < r ** 2] = GRAIN


def edge_paper_scene(paper_cols=400, height=600, width=800):
    """검정 바탕. 왼쪽 테두리에 닿은 회색 종이(행 100~499, 열 0~paper_cols-1)와 그 위 낟알 셋, 종이 밖 검정 바탕 위 낟알 넷.
    자동 임계값은 종이(낟알 포함)를 물체 하나로 보고, 그 물체가 테두리에 닿아 '가장자리 물체 제외'로 빠집니다."""
    rgb = np.empty((height, width, 3), np.uint8)
    rgb[...] = BLACK
    rgb[100:500, :paper_cols] = PAPER
    _grains(rgb, [(200, paper_cols // 2), (300, paper_cols // 2), (400, paper_cols // 2)])
    _grains(rgb, [(150, 650), (250, 650), (350, 650), (450, 650)])
    rgb.setflags(write=False)
    return rgb


def kept_and_edge_scene():
    """남는 큰 종이(행 100~419, 열 100~419, 사진의 21 %)와 오른쪽 테두리에 닿아 빠지는 큰 종이(행 100~499, 열 540~799, 22 %)."""
    rgb = np.empty((600, 800, 3), np.uint8)
    rgb[...] = BLACK
    rgb[100:420, 100:420] = PAPER
    rgb[100:500, 540:800] = PAPER
    _grains(rgb, [(260, 260), (550, 300)])
    rgb.setflags(write=False)
    return rgb


# ---------------------------------------------------------------------------
# P11-A large_object
# ---------------------------------------------------------------------------

def test_가장자리_제외로_빠진_큰_물체만_있어도_알린다():
    r = analyze_image(edge_paper_scene(), auto=True, mm_per_px=0.1, recipe="종자")   # 종이 160000 px = 1600 mm²
    edge = [e for e in r["excluded"] if e["reason"] == "edge"]
    assert len(edge) == 1 and edge[0]["area_px"] == 160000
    assert len(r["rows"]) == 4                                   # 남은 물체는 검정 바탕 위 낟알 넷
    w = the(r, "large_object")
    assert w["message"] == ("가장자리 물체 제외로 빠진 물체 하나가 사진 넓이의 33 %를 차지합니다. "
                            "배경을 물체로 잘못 잡았을 수 있습니다.")
    assert w["advice"] == ("표본색 방법으로 바꿔 배경 표본에 물체 둘레의 종이 한 점을 찍어 보십시오. "
                           "QA 그림에서 큰 물체의 윤곽을 확인해 주십시오. 값은 보정하지 않았습니다.")
    assert w["banner"] == "큰 물체(사진의 33 %): 배경을 잘못 잡았을 수 있습니다"
    d = w["details"]
    assert d["labels"] == [] and d["area_share"] == [] and d["area_px"] == []
    assert d["edge_excluded"] == [{"area_px": 160000, "area_share": pytest.approx(1 / 3),
                                   "bbox": [int(v) for v in edge[0]["bbox"]],
                                   "first_pixel": [int(v) for v in edge[0]["first_pixel"]]}]
    assert "가장자리 물체 제외로 빠진 물체" in d["definition"]
    check_new_text(w)
    check_order_and_conditions(r)


def test_빠진_큰_물체가_둘이면_수를_적는다():
    rgb = np.empty((600, 800, 3), np.uint8)
    rgb[...] = BLACK
    rgb[100:500, :250] = PAPER                       # 왼쪽 테두리, 100000 px(21 %)
    rgb[100:500, 550:800] = PAPER                    # 오른쪽 테두리, 100000 px
    _grains(rgb, [(300, 400)])
    w = the(analyze_image(rgb, auto=True, mm_per_px=0.1, recipe="종자"), "large_object")
    assert w["message"].startswith("가장자리 물체 제외로 빠진 물체 2개가 각각 사진 넓이의 20 % 이상을 차지합니다.")
    assert len(w["details"]["edge_excluded"]) == 2 and w["details"]["labels"] == []
    check_new_text(w)


def test_남은_큰_물체가_있으면_글은_예전_그대로이고_빠진_물체는_details_에만_더한다():
    r = analyze_image(kept_and_edge_scene(), auto=True, mm_per_px=0.1, recipe="종자")
    w = the(r, "large_object")
    big = [row for row in r["rows"] if row["Area"] > 1000]
    assert len(big) == 1
    k = int(big[0]["Label"])
    assert w["message"] == "번호 %d 물체가 사진 넓이의 21 %%를 차지합니다. 배경을 물체로 잘못 잡았을 수 있습니다." % k
    assert w["details"]["labels"] == [k] and len(w["details"]["edge_excluded"]) == 1
    assert w["details"]["edge_excluded"][0]["area_px"] == 104000
    check_new_text(w)
    # 예전 장면(남은 종이만, 빠진 물체 없음): details['edge_excluded'] 는 빈 목록
    old = the(analyze_image(paper_scene(), auto=True, mm_per_px=0.1, recipe="종자"), "large_object")
    assert old["details"]["edge_excluded"] == [] and old["details"]["labels"] == [1]


def test_빠진_물체가_문턱보다_작거나_가장자리_제외를_끄거나_잎이면_예전과_같다():
    # 사진의 15 %(종이 열 300 → 120000 px 은 25 %, 열 180 → 72000 px 은 15 %)
    small = analyze_image(edge_paper_scene(paper_cols=180), auto=True, mm_per_px=0.1, recipe="종자")
    assert [e["reason"] for e in small["excluded"]] == ["edge"] and "large_object" not in codes(small)
    # 넓이 하한(1000 mm²): 600 dpi 로 보면 종이 160000 px ≈ 287 mm²
    assert "large_object" not in codes(analyze_image(edge_paper_scene(), auto=True, mm_per_px=S600, recipe="종자"))
    # 가장자리 제외를 끄면 종이가 남은 물체가 되고 예전 글(번호)로 알림
    kept = analyze_image(edge_paper_scene(), auto=True, mm_per_px=0.1, recipe="종자",
                         settings={"exclude_edges": False})
    w = the(kept, "large_object")
    assert w["message"].startswith("번호 ") and w["details"]["edge_excluded"] == []
    for recipe in ("잎", "줄기 단면"):
        leaf = analyze_image(edge_paper_scene(), auto=True, mm_per_px=0.1, recipe=recipe,
                             settings={"exclude_edges": True})
        assert "large_object" not in codes(leaf)


def test_작은_물체가_빠져도_large_object_는_보지_않는다():
    """'작음'으로 빠진 물체(reason 'small')는 넓이가 최소 면적보다 작아 문턱에 닿을 수 없지만, 글자 그대로 edge 만 봅니다."""
    w = pipeline._large_object_warning([], (100, 100), "종자", False, 0.1,
                                       [{"reason": "small", "area_px": 9000, "bbox": [0, 0, 1, 1],
                                         "first_pixel": [0, 0]}])
    assert w is None
    w = pipeline._large_object_warning([], (100, 100), "종자", False, 1.0,
                                       [{"reason": "edge", "area_px": 2500, "bbox": [0, 0, 50, 50],
                                         "first_pixel": [0, 0]}])
    assert w is not None and w["details"]["edge_excluded"][0]["area_share"] == 0.25


# ---------------------------------------------------------------------------
# P11-E many_small_objects 의 최소 면적 제안 값
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value, want", [
    (1.3456, 1.3), (0.08961, 0.089), (24.7, 24), (24.0, 24), (123, 120), (999.99, 990), (1000, 1000), (2.4, 2.4),
    (0.0024, 0.0024), (9.999999, 9.9), (10.0, 10), (0.043008, 0.043), (0, 0.0), (-1, 0.0),
])
def test_유효숫자_두_자리_내림(value, want):
    got = floor_significant(value)
    assert got == want and repr(got) == repr(want)
    assert got <= max(value, 0)


def test_유효숫자_내림은_유한한_수만_받는다():
    for bad in (float("nan"), float("inf")):
        with pytest.raises(ValueError):
            floor_significant(bad)


def test_작은_물체_알림은_최소_면적_제안_값을_details_에_적는다_축척_없음():
    r = analyze_image(grains_and_dots_scene(12, 120), auto=True, recipe="종자", settings={"min_area_px": 10})
    w = the(r, "many_small_objects")
    d = w["details"]
    assert d["reference_area_px"] == 240                       # 10번째 물체 = 12 × 20 px 낟알
    assert d["suggested_min_area_px"] == 24 and d["suggested_min_area_mm2"] is None
    assert "유효숫자 2자리" in d["suggested_min_area_definition"]
    check_new_text(w)                                          # 글(문장 수·뜻)은 그대로
    json.dumps(d, ensure_ascii=False, allow_nan=False)
    again = analyze_image(grains_and_dots_scene(12, 120), auto=True, recipe="종자",
                          settings={"min_area_px": d["suggested_min_area_px"]})
    assert len(again["rows"]) == 12 and "many_small_objects" not in codes(again)


def test_작은_물체_알림은_최소_면적_제안_값을_details_에_적는다_축척_있음():
    r = analyze_image(grains_and_dots_scene(12, 120), auto=True, recipe="종자", mm_per_px=S600,
                      settings={"min_area_px": 10})
    d = the(r, "many_small_objects")["details"]
    assert d["suggested_min_area_mm2"] == 0.043                # 0.1 × 240 px × (25.4/600)² = 0.04301 mm² → 0.043
    assert d["suggested_min_area_px"] == pytest.approx(0.043 / S600 ** 2)
    assert d["suggested_min_area_px"] <= 0.1 * d["reference_area_px"]
    again = analyze_image(grains_and_dots_scene(12, 120), auto=True, recipe="종자", mm_per_px=S600,
                          settings={"min_area_mm2": d["suggested_min_area_mm2"]})
    assert len(again["rows"]) == 12 and "many_small_objects" not in codes(again)


def test_기본_최소_면적은_바뀌지_않는다():
    assert pipeline.DEFAULT_MIN_AREA_MM2 == pytest.approx(50 * S600 ** 2)
    assert pipeline.DEFAULT_MIN_AREA_PX == 50
    assert (pipeline.MIN_AREA_SUGGEST_RATIO, pipeline.MIN_AREA_SUGGEST_DIGITS) == (0.1, 2)
    assert pipeline.MIN_AREA_SUGGEST_RATIO == pipeline.MANY_SMALL_RATIO


def test_제안_함수와_기록_키():
    assert suggested_min_area(240) == {"px": 24, "mm2": None}
    got = suggested_min_area(240, S600)
    assert got["mm2"] == 0.043 and got["px"] == pytest.approx(0.043 / S600 ** 2)
    with pytest.raises(ValueError):
        suggested_min_area(240, 0)
    r = analyze_image(grains_and_dots_scene(12, 120), auto=True, recipe="종자", mm_per_px=S600,
                      settings={"min_area_px": 10})
    rec = min_area_suggestion_record(the(r, "many_small_objects")["details"])
    assert rec == {"min_area_origin": MIN_AREA_ORIGIN_SUGGESTED, "reference_rank": 10, "reference_area_px": 240,
                   "suggested_min_area_px": pytest.approx(0.043 / S600 ** 2), "suggested_min_area_mm2": 0.043}
    json.dumps(rec, ensure_ascii=False, allow_nan=False)
    with pytest.raises(ValueError):
        min_area_suggestion_record({"reference_rank": 10})
    # 새 키는 분석 조건에 저절로 들지 않습니다(기능을 쓸 때만, 지문 시험 불변).
    assert "min_area_origin" not in json.dumps(r["conditions"], ensure_ascii=False)
