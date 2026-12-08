"""흐린 테두리 경고: 번짐이 넓어 '배' 고리가 두꺼워도 이 사진의 근거가 0 이 되지 않는지(독립 검증 VI-01).

VI-01: 근거를 '배경에서 2 px 안이면서 A 에서도 2 px 안인 B 픽셀'로 세면, 고리가 4 px 보다 두꺼울 때 근거가 0 이
되어 흐린 테두리 경고가 가장 심할 때(면적이 가장 부풀 때) level 'info', banner '' 가 되고 QA 그림의 주의 줄도
빠졌습니다. 결정 V-D1-01 의 근거는 '배경과 백색부 사이에 낀 투명부 픽셀'이고, 근거 0 은 심복백처럼 표본색
구성만으로 걸린 경우에만 나와야 합니다.

약속(plantimg/pipeline.py, 고친 뒤)
- 근거 = details[EDGE_EVIDENCE_KEY] = details['category_px_between_background_and_from']:
  물체 안 범주 B 픽셀 가운데 배경에서 EDGE_BAND_PX(2 px) 안의 테두리에 있으면서, 같은 물체의 A 범주 픽셀까지의
  거리(픽셀 중심 사이 유클리드 거리)가 max(EDGE_BAND_PX, min(EDGE_BETWEEN_RATIO × 그 물체의 안쪽 반지름,
  EDGE_BETWEEN_MAX_PX)) 이하인 수. 안쪽 반지름 = 물체 픽셀에서 물체 밖(영상 밖 포함)의 가장 가까운 픽셀까지 거리의
  최댓값. EDGE_BETWEEN_RATIO = 0.25. px 상한 EDGE_BETWEEN_MAX_PX = 10 은 독립 확인 VR-01 로 더했습니다. 이 파일의
  600 dpi 현미(안쪽 반지름 약 35 px)와 손으로 만든 띠(20 px)는 0.25 × 안쪽 반지름 < 10 px 라 그대로이고, 1200 dpi 현미
  (약 70 px)는 상한 10 px 에 걸리지만 σ 5·6 의 근거 수는 상한 없음과 같습니다(3386, 3425. 실행 값). 상한의 시험은
  tests/unit/test_pipeline_midtone_between_cap.py 에 있습니다.
- 예전 키 'category_px_in_band_near_from'(A 까지 2 px 안, 라벨과 상관없이)은 값과 뜻을 그대로 둡니다.

기대값의 출처
- 번짐 고리 장면(검증 VI-01 의 재현 그대로): 검정 배경 현미 세 알에서 배를 없애고(정답의 '배'를 '배유'로) 번짐
  blur px·잡음 3 단계를 더합니다. 진짜 배가 없으므로 물체 안 '배' 픽셀은 모두 번짐 착시이고, 고리는 배경과 '배유'
  사이에 있습니다. 그래서 근거가 0 보다 커야 하고 level 'warning' 이어야 합니다. 고치기 전(근거 2 px + 2 px)에는
  600 dpi blur 5·6, 1200 dpi blur 6 에서 근거 0('info')이었습니다(검증 출력).
- 손으로 만든 띠 장면: 40 × 60 '배유' 사각형의 바깥 w px 를 '배'로 칠합니다. 사각형의 안쪽 반지름은 20 px(가운데
  줄에서 사각형 밖 줄까지)이라 거리 상한은 max(2, 0.25 × 20) = 5 px 입니다. w = 4 이면 띠(배경에서 2 px 안) 안의
  '배'는 바깥 두 줄 196 + 188 = 384 px 이고, 그 가운데 네 모서리 끝 픽셀(가장 가까운 '배유'까지 √32 ≈ 5.66 px)만
  5 px 를 넘으므로 근거는 384 − 4 = 380 입니다(손으로 센 값). 고치기 전에는 0 이었습니다.
"""

import numpy as np
import pytest

from plantimg import pipeline
from plantimg.measure import measure_labels
from plantimg.ratio import category_ratios, mean_color
from tests.acceptance import synth

COLORS = dict(synth.BLACK_BG_COLORS)
BANNER = "흐린 테두리가 '배' 범주로 잡힐 수 있습니다"
NEW_KEY = "category_px_between_background_and_from"


def ring_scene(dpi, blur):
    """검정 배경 현미 세 알(배 없음)에 번짐 blur px·잡음 3 단계(검증 VI-01 의 재현과 같은 시드)."""
    sc = synth.scene_grains_black_bg(dpi, degraded=False)
    names = sc["names"]
    truth = sc["truth"].copy()
    truth[truth == names.index("배")] = names.index("배유")
    clean = synth._paint(truth, names, synth.BLACK_BG_COLORS)
    return synth.degrade(clean, blur, 3.0, synth.SEED + 9)


def frame_scene(width):
    """80 × 120 검정 바탕에 40 × 60 '배유' 사각형. 사각형의 바깥 width px 를 '배'로 칠합니다."""
    rgb = np.empty((80, 120, 3), dtype=np.uint8)
    rgb[...] = COLORS["배경"]
    rgb[20:60, 30:90] = COLORS["배"]
    rgb[20 + width:60 - width, 30 + width:90 - width] = COLORS["배유"]
    return rgb


def midtone(result):
    return [w for w in result["warnings"] if w["code"] == "edge_midtone_category"]


def check_values(result, rgb, mm_per_px):
    assert result["rows"] == measure_labels(result["labels"], mm_per_px=mm_per_px)
    assert result["ratios"] == category_ratios(result["category_labels"], result["category_names"],
                                               result["labels"])
    assert result["colors"] == mean_color(rgb, result["labels"])


@pytest.mark.parametrize("dpi, blur", [(600, 1), (600, 2), (600, 3), (600, 4), (600, 5), (600, 6),
                                       (1200, 5), (1200, 6)])
def test_번짐_고리가_두꺼워도_근거가_있어_warning_이다(dpi, blur):
    rgb = ring_scene(dpi, blur)
    mm = 25.4 / dpi
    r = pipeline.analyze_image(rgb, COLORS, mm_per_px=mm)
    (w,) = midtone(r)
    d = w["details"]
    assert d["category"] == "배" and d["category_px_in_objects"] > 0
    assert d[pipeline.EDGE_EVIDENCE_KEY] > 0, (dpi, blur, d[pipeline.EDGE_EVIDENCE_KEY])
    assert (w["level"], w["banner"]) == ("warning", BANNER)
    assert w["message"].endswith(
        "이 사진에서는 물체 안 '배' 픽셀 %d개 가운데 %d개(%.1f %%)가 배경에서 2 px 안의 테두리에 있습니다."
        % (d["category_px_in_objects"], d["category_px_in_band"], d["category_band_share_pct"]))
    assert len(r["rows"]) == 3
    check_values(r, rgb, mm)


def test_근거_키와_예전_키():
    assert pipeline.EDGE_EVIDENCE_KEY == NEW_KEY
    assert pipeline.EDGE_BETWEEN_RATIO == 0.25
    assert "EDGE_BETWEEN_RATIO" in pipeline.__all__


@pytest.mark.parametrize("width", [3, 4, 5])
def test_손으로_만든_띠가_4_px_보다_두꺼워도_근거가_있다(width):
    rgb = frame_scene(width)
    r = pipeline.analyze_image(rgb, COLORS, mm_per_px=25.4 / 600, recipe="잎")
    (w,) = midtone(r)
    assert w["details"][pipeline.EDGE_EVIDENCE_KEY] > 0
    assert (w["level"], w["banner"]) == ("warning", BANNER)


def test_띠_4_px_의_근거는_손으로_센_380():
    rgb = frame_scene(4)
    r = pipeline.analyze_image(rgb, COLORS, mm_per_px=25.4 / 600, recipe="잎")
    (w,) = midtone(r)
    d = w["details"]
    assert d["category_px_in_band"] == 384                      # 바깥 두 줄 196 + 188
    assert d[NEW_KEY] == 380                                     # 네 모서리 끝 픽셀만 5 px 를 넘음
    assert d["category_px_in_band_near_from"] == 0              # 예전 키(A 까지 2 px 안)는 뜻과 값 그대로
    assert d["between_definition"] == pipeline.EDGE_BETWEEN_DEFINITION


def test_물체_안쪽_반지름의_4분의_1_보다_두꺼운_띠는_근거가_아니다():
    # 띠 10 px: 띠 안 '배'에서 '배유'까지 8 px 이상 > 거리 상한 5 px(안쪽 반지름 20 × 0.25). 진짜 층(심복백의
    # 투명부처럼)과 같은 두께라 근거로 세지 않습니다.
    rgb = frame_scene(10)
    r = pipeline.analyze_image(rgb, COLORS, mm_per_px=25.4 / 600, recipe="잎")
    (w,) = midtone(r)
    assert w["details"][pipeline.EDGE_EVIDENCE_KEY] == 0 < w["details"]["category_px_in_band"]
    assert (w["level"], w["banner"]) == ("info", "")


def test_다른_물체의_A_는_근거가_아니다():
    # '배'만으로 된 사각형과 '배유'만으로 된 사각형이 배경 3 px 를 사이에 두고 떨어져 있습니다. '배' 테두리에서
    # 이웃 '배유'까지 4 px(거리 상한 5 px 안)이지만 같은 물체가 아니라 근거로 세지 않습니다.
    rgb = np.empty((80, 130, 3), dtype=np.uint8)
    rgb[...] = COLORS["배경"]
    rgb[20:60, 20:60] = COLORS["배"]
    rgb[20:60, 63:103] = COLORS["배유"]
    r = pipeline.analyze_image(rgb, COLORS, mm_per_px=25.4 / 600, recipe="잎")
    assert len(r["rows"]) == 2
    (w,) = midtone(r)
    assert w["details"][pipeline.EDGE_EVIDENCE_KEY] == 0
    assert (w["level"], w["banner"]) == ("info", "")
