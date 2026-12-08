"""흐린 테두리 경고: 근거 거리 상한의 px 상한(EDGE_BETWEEN_MAX_PX)과 근거 0 일 때의 권고(독립 확인 VR-01, VR-02, VI-06).

VR-01: 근거(details[EDGE_EVIDENCE_KEY], 배경과 A 사이에 낀 B)의 거리 상한이 max(2 px, 0.25 × 안쪽 반지름 R)이라 물체
       크기에 비례했습니다. 같은 두께의 진짜 B 층이 큰 물체(잎)에서는 근거가 되고, 1200 dpi 의 백색부가 큰 심복백도
       'warning' 이 되었습니다. 번짐 고리의 너비는 물체 크기가 아니라 광학(px)에 달려 있습니다.
VR-02: 139 MP 단일 물체 사진에서 최대 메모리와 시간이 늘었습니다. 경계 상자 전체의 실수 거리 변환과 0.25R(≈ 1100 px)
       여유 때문입니다.
VI-06: 근거 0(level 'info', banner '')인 경고의 권고가 '... 경고가 나옵니다. QA 그림에서 테두리에 잡힌 픽셀을 확인해
       주십시오'로, 이 사진에서는 할 일이 없는데 경고 말투이고 QA 그림에도 없는 것을 보라고 했습니다.

약속(plantimg/pipeline.py, 고친 뒤)
- 근거 = 띠(배경에서 2 px 안) 안의 B 픽셀 가운데 같은 물체의 A 픽셀까지 거리 d 가
  max(EDGE_BAND_PX, min(EDGE_BETWEEN_RATIO × R, EDGE_BETWEEN_MAX_PX)) 이하인 수. EDGE_BETWEEN_MAX_PX = 10 px(공개 상수).
  R 은 상한을 넘는지만 알면 되므로(R ≥ 4 × 10 px 이면 상한은 10 px) 줄 묶음으로 나눠 셉니다. 센 값은 나누지 않고 센
  것과 같습니다.
- 근거 0 인 경고의 권고(세 문장): "테두리가 흐린 사진이면 QA 그림에서 테두리에 잡힌 'B' 픽셀을 확인해 주십시오.
  두껍게 낀 'B' 층은 이 판정의 근거로 세지 않습니다. 값은 보정하지 않았습니다." 근거가 있는 경고의 권고는
  그대로입니다. (2026-12-08 독립 확인 VE-02 로 첫 문장 '이 사진에서는 따로 확인할 것이 없습니다.'를 바꿈: 번짐이 상한보다
  넓으면 근거가 0 이어도 거짓 면적이 클 수 있음)
- 근거 0 인 message 의 셋째 문장은 "이 사진에서는 배경과 'A' 사이의 테두리에 얇게 낀 'B' 픽셀이 없습니다."입니다
  (두꺼운 진짜 층은 근거가 아니므로 '얇게'를 넣음). 근거가 있으면 셋째 문장은 그대로입니다.

기대값의 출처
- 10 px: 검증 VI-01 의 번짐 고리 장면(배를 없앤 현미 세 알, 번짐 σ, 잡음 3 단계)에서 상한 후보마다 근거를 센 표
  (작업 기록). 고정 시드에서 지금(상한 없음)처럼 모두 'warning' 으로 남는 가장 작은 정수는 5 px 이지만, 잡음 시드
  20 개로 다시 세면 5 px 에서 600 dpi σ 8 이 11 번, 1200 dpi σ 8 이 3 번 근거 0 이 됩니다. 6 px 부터는 20 번 모두
  'warning' 입니다. 그 위의 가장 작은 둥근 수(5 의 배수)가 10 px 입니다.
- 사각형 띠(손으로 셈): H × W 사각형의 바깥 t px 를 '배'(B), 안을 '배유'(A)로 칠합니다. 띠(배경에서 2 px 안)는 바깥
  두 줄이고, 바깥 줄에서 A 까지 t, 둘째 줄에서 t − 1 px 입니다(A 와 같은 칸·줄 범위일 때. 모서리 쪽은 더 멂).
  R = H / 2 ≥ 40 이면 상한은 10 px 라 t = 11 이면 둘째 줄의 곧은 자리만 근거가 됩니다:
  2 × (W − 2t) + 2 × (H − 2t) = 2 × (W + H) − 8t. t = 12 이면 0 입니다. 고치기 전(상한 0.25R)에는 200 × 300 에서
  t = 11, 12 모두 띠 전체 1984 가 근거였습니다.
- 심복백(1200 dpi, 백색부 반지름 비 f): 투명부 층 두께 ≈ (1 − f) × 짧은 반지름(68.5 px). f = 0.75(≈ 17 px),
  0.8(≈ 13.7 px)은 고치기 전 근거 842, 2075('warning')였고, 10 px 상한에서는 0('info')입니다. 600 dpi f = 0.6
  (≈ 13.7 px)도 'info' 이므로 같은 두께에서 같은 판정입니다.
"""

import json
import math
import re
import tracemalloc

import cv2
import numpy as np
import pytest
from scipy import ndimage

from plantimg import pipeline
from plantimg.measure import measure_labels
from plantimg.ratio import category_ratios, mean_color
from tests.acceptance import synth

COLORS = dict(synth.BLACK_BG_COLORS)
CHALKY = {"배경": (20, 20, 22), "투명부": (196, 160, 104), "백색부": (236, 232, 214)}
BANNER = "흐린 테두리가 '%s' 범주로 잡힐 수 있습니다"
DONE = "값은 보정하지 않았습니다."
INFO_ADVICE = ("테두리가 흐린 사진이면 QA 그림에서 테두리에 잡힌 '%s' 픽셀을 확인해 주십시오. "
               "두껍게 낀 '%s' 층은 이 판정의 근거로 세지 않습니다. 값은 보정하지 않았습니다.")
S600 = 25.4 / 600


def sentences(text):
    return len([p for p in re.split(r"[.?!](?:\s+|$)", text) if p.strip()])


def one_meaning_problems(text):
    bare = re.sub(r"'[^']*'", "''", text)
    return re.findall(r"[가-힣],", bare) + re.findall(r"(?:었|았|였|했|시)고(?=[\s,])", bare)


def midtone(result):
    return [w for w in result["warnings"] if w["code"] == "edge_midtone_category"]


def check_values(result, rgb, mm_per_px):
    assert result["rows"] == measure_labels(result["labels"], mm_per_px=mm_per_px)
    assert result["ratios"] == category_ratios(result["category_labels"], result["category_names"],
                                               result["labels"])
    assert result["colors"] == mean_color(rgb, result["labels"])


def frame_scene(hh, ww, t):
    """검정 바탕(위아래 20 px, 좌우 30 px 여백)에 hh × ww '배' 사각형, 그 안쪽 t px 뒤는 '배유'."""
    rgb = np.empty((hh + 40, ww + 60, 3), dtype=np.uint8)
    rgb[...] = COLORS["배경"]
    rgb[20:20 + hh, 30:30 + ww] = COLORS["배"]
    rgb[20 + t:20 + hh - t, 30 + t:30 + ww - t] = COLORS["배유"]
    return rgb


def chalky_scene(dpi, f):
    """검정 배경 위 투명부 낟알 세 알(현미 크기), 한가운데에 반지름 비 f 의 백색부. 번짐 1 px·잡음 3 단계.
    (tests/unit/test_pipeline_midtone_evidence.py 의 chalky_scene 에서 백색부 크기만 인자로 뺀 것)"""
    a = 5.1 / 25.4 * dpi / 2.0
    b = 2.9 / 25.4 * dpi / 2.0
    gap = 2.25 * a
    shape = (int(2.5 * a), int(3.0 * gap + 0.5 * a))
    truth = np.zeros(shape, dtype=np.int64)
    for k, ang in enumerate((0.0, 35.0, 100.0)):
        cx, cy = 0.75 * a + k * gap + a + 0.31, shape[0] / 2.0 + 0.17
        grain = synth.ellipse_mask(shape, cx, cy, a, b, ang)
        truth[grain] = 1
        core = synth.ellipse_mask(shape, cx, cy, f * a, f * b, ang)
        truth[grain & core] = 2
    rgb = synth._paint(truth, list(CHALKY), CHALKY)
    return synth.degrade(rgb, *synth.BLACK_BG_DEGRADE, synth.SEED + 77)


def ring_scene(dpi, blur):
    """검정 배경 현미 세 알(배 없음)에 번짐 blur px·잡음 3 단계(검증 VI-01 의 재현과 같은 시드)."""
    sc = synth.scene_grains_black_bg(dpi, degraded=False)
    names = sc["names"]
    truth = sc["truth"].copy()
    truth[truth == names.index("배")] = names.index("배유")
    clean = synth._paint(truth, names, synth.BLACK_BG_COLORS)
    return synth.degrade(clean, blur, 3.0, synth.SEED + 9)


def reference_between(cat, labels, bg_values, b, group, cap):
    """나누지 않고 세는 기준: 물체마다 영상 전체에서 거리 변환을 해 근거를 셉니다(작은 시험 장면용)."""
    yy, xx = np.mgrid[-2:3, -2:3]
    kernel = ((yy * yy + xx * xx) <= 4).astype(np.uint8)
    bg = np.isin(cat, bg_values) & (labels == 0)
    band_all = cv2.dilate(bg.astype(np.uint8), kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0) > 0
    total = 0
    for lab_id, sl in enumerate(ndimage.find_objects(labels), start=1):
        if sl is None:
            continue
        own = labels == lab_id
        inner = cv2.distanceTransform(np.pad(own, 1).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        r_sq = float(np.rint(float(inner.max()) ** 2))
        limit_sq = max(4.0, min(0.0625 * r_sq, float(cap) * cap))
        hits = (cat == b) & band_all & own
        near = np.isin(cat, list(group)) & own
        if not hits.any() or not near.any():
            continue
        d = cv2.distanceTransform((~near).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        total += int(np.count_nonzero(np.rint(d[hits].astype(np.float64) ** 2) <= limit_sq))
    return total


def mixed_scene():
    """손으로 만든 범주(0 배경, 1 A, 2 B)와 라벨. 상한에 걸리는 큰 물체, 걸리지 않는 가는 물체, 영상 끝에 닿은 물체,
    좁은 틈 건너 A 가 있는 B 만의 물체, 메우지 않은 구멍을 함께 둡니다."""
    h, w = 420, 360
    cat = np.zeros((h, w), dtype=np.uint8)
    labels = np.zeros((h, w), dtype=np.int32)
    # 1: 큰 사각형(R ≈ 95 > 40). 위 3 px, 왼쪽 11 px, 오른쪽 12 px, 아래 7 px 가 B.
    labels[10:200, 10:220] = 1
    cat[10:200, 10:220] = 2
    cat[13:193, 21:208] = 1
    cat[98:106, 98:106] = 2                        # 메우지 않은 구멍(라벨 0, 배경 범주)과 그 둘레 2 px 의 B
    cat[100:104, 100:104] = 0
    labels[100:104, 100:104] = 0
    cat[60:80, 60:62] = 2                          # 안쪽의 B 줄(띠 밖)
    # 2: 가는 물체(폭 50, R ≈ 25 < 40 → 상한 0.25R). B 5 px.
    labels[210:410, 10:60] = 2
    cat[210:410, 10:60] = 2
    cat[215:405, 15:55] = 1
    # 3: 오른쪽 영상 끝에 닿은 물체(영상 밖은 물체 밖). B 6 px(왼쪽·위·아래).
    labels[5:205, 290:360] = 3
    cat[5:205, 290:360] = 2
    cat[11:199, 296:360] = 1
    # 4·5: B 만의 물체와 3 px 틈 건너 A 만의 물체(이웃의 A 는 근거가 아님).
    labels[220:400, 100:160] = 4
    cat[220:400, 100:160] = 2
    labels[220:400, 163:230] = 5
    cat[220:400, 163:230] = 1
    return cat, labels


# ---------------------------------------------------------------------------
# 공개 상수와 정의 글
# ---------------------------------------------------------------------------

def test_px_상한은_공개_상수_10_px_이고_정의_글에_적힌다():
    assert pipeline.EDGE_BETWEEN_MAX_PX == 10
    assert "EDGE_BETWEEN_MAX_PX" in pipeline.__all__
    assert pipeline.EDGE_BETWEEN_RATIO == 0.25 and pipeline.EDGE_BAND_PX == 2.0
    text = pipeline.EDGE_BETWEEN_DEFINITION
    assert "max(2 px, min(0.25 × 그 물체의 안쪽 반지름, 10 px))" in text, text
    assert "\n" not in text


# ---------------------------------------------------------------------------
# VR-01: 같은 두께의 진짜 층은 물체 크기와 상관없이 같은 판정(R ≥ 4 × 10 px 일 때)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("hh, ww", [(80, 120), (200, 300), (400, 600), (800, 1200)])
def test_큰_물체의_11_px_층은_둘째_줄만_근거이고_12_px_층은_근거가_아니다(hh, ww):
    r11 = pipeline.analyze_image(frame_scene(hh, ww, 11), COLORS, mm_per_px=S600, recipe="잎")
    (w,) = midtone(r11)
    d = w["details"]
    assert d["category_px_in_band"] == 2 * (ww + hh) * 2 - 4 * 4    # 바깥 두 줄(모서리 겹침 4 × 4 를 뺌)
    assert d[pipeline.EDGE_EVIDENCE_KEY] == 2 * (ww + hh) - 8 * 11
    assert (w["level"], w["banner"]) == ("warning", BANNER % "배")
    r12 = pipeline.analyze_image(frame_scene(hh, ww, 12), COLORS, mm_per_px=S600, recipe="잎")
    (w,) = midtone(r12)
    assert w["details"][pipeline.EDGE_EVIDENCE_KEY] == 0 < w["details"]["category_px_in_band"]
    assert (w["level"], w["banner"]) == ("info", "")


@pytest.mark.parametrize("dpi, f", [(1200, 0.75), (1200, 0.8), (600, 0.6)])
def test_심복백_투명부가_10_px_보다_두꺼우면_dpi_와_상관없이_info_이다(dpi, f):
    rgb = chalky_scene(dpi, f)
    r = pipeline.analyze_image(rgb, CHALKY, mm_per_px=25.4 / dpi)
    (w,) = midtone(r)
    d = w["details"]
    assert d["category"] == "투명부" and d["category_px_in_band"] > 0
    assert d[pipeline.EDGE_EVIDENCE_KEY] == 0
    assert (w["level"], w["banner"]) == ("info", "")
    assert len(r["rows"]) == 3
    check_values(r, rgb, 25.4 / dpi)


@pytest.mark.parametrize("dpi, f", [(1200, 0.9), (600, 0.8)])
def test_심복백_투명부가_약_7_px_이면_dpi_와_상관없이_warning_이다(dpi, f):
    rgb = chalky_scene(dpi, f)
    r = pipeline.analyze_image(rgb, CHALKY, mm_per_px=25.4 / dpi)
    (w,) = midtone(r)
    assert w["details"][pipeline.EDGE_EVIDENCE_KEY] > 0
    assert (w["level"], w["banner"]) == ("warning", BANNER % "투명부")


@pytest.mark.parametrize("dpi, blur", [(600, 7), (600, 8), (1200, 7), (1200, 8), (300, 6), (300, 7)])
def test_번짐_고리는_지금처럼_warning_으로_남는다(dpi, blur):
    # 고치기 전에도 'warning'(상한 없음). 600·1200 dpi σ 8, 300 dpi σ 7 까지가 지금의 'warning' 입니다.
    rgb = ring_scene(dpi, blur)
    r = pipeline.analyze_image(rgb, COLORS, mm_per_px=25.4 / dpi)
    (w,) = midtone(r)
    assert w["details"][pipeline.EDGE_EVIDENCE_KEY] > 0
    assert (w["level"], w["banner"]) == ("warning", BANNER % "배")
    assert len(r["rows"]) == 3


# ---------------------------------------------------------------------------
# VR-02: 줄 묶음으로 나눠 세도 값이 같고, 임시 메모리가 경계 상자에 비례하지 않음
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("row_chunk", [None, 360 * 7, 360 * 40])
@pytest.mark.parametrize("cap", [None, 1000])
def test_줄_묶음으로_나눠_세도_나누지_않은_기준과_같다(monkeypatch, row_chunk, cap):
    if row_chunk is not None:
        monkeypatch.setattr(pipeline, "_ROW_CHUNK", row_chunk)
    if cap is not None:
        monkeypatch.setattr(pipeline, "EDGE_BETWEEN_MAX_PX", cap)      # 상한 없음과 같은 정의(R 을 끝까지 셈)
    cat, labels = mixed_scene()
    got = pipeline._edge_band_counts(cat, labels, [0], {2: (1,)})
    want = reference_between(cat, labels, [0], 2, (1,), pipeline.EDGE_BETWEEN_MAX_PX)
    assert got["between_by_category"] == {2: want}
    assert want > 0


def test_큰_물체_하나에서_임시_메모리가_경계_상자보다_작다(monkeypatch):
    # 2000 × 2000 물체(경계 상자 약 4 MB bool, 16 MB float32). 고치기 전에는 경계 상자 전체의 실수 거리 변환을 했습니다.
    monkeypatch.setattr(pipeline, "_ROW_CHUNK", 1 << 16)
    n = 2000
    cat = np.zeros((n + 20, n + 20), dtype=np.uint8)
    labels = np.zeros(cat.shape, dtype=np.int32)
    labels[10:10 + n, 10:10 + n] = 1
    cat[10:10 + n, 10:10 + n] = 2
    cat[14:6 + n, 14:6 + n] = 1
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        before = tracemalloc.get_traced_memory()[0]
        got = pipeline._edge_band_counts(cat, labels, [0], {2: (1,)})
        peak = tracemalloc.get_traced_memory()[1] - before
    finally:
        tracemalloc.stop()
    # 띠 안 B 는 바깥 두 줄(4 × 2n − 16 = 15984 px)이고, A 까지 4 px·3 px(모서리 끝도 √32 px)라 모두 상한 10 px 안.
    assert got["between_by_category"] == {2: 4 * 2 * n - 16} == {2: reference_between(cat, labels, [0], 2, (1,), 10)}
    # 고친 뒤 약 1.3 MB(실행 값), 고치기 전 약 64 MB. 경계 상자 bool 하나(4 MB)보다 작아야 합니다.
    assert peak < n * n, peak


# ---------------------------------------------------------------------------
# VI-06: 근거 0 인 경고의 권고
# ---------------------------------------------------------------------------

def test_근거_0_인_심복백의_권고는_이_사진에서_할_일이_없다고_적는다():
    rgb = chalky_scene(600, 0.45)
    r = pipeline.analyze_image(rgb, CHALKY, mm_per_px=S600)
    (w,) = midtone(r)
    assert w["details"][pipeline.EDGE_EVIDENCE_KEY] == 0 and w["level"] == "info"
    assert w["details"]["backdrop_check"]["example"] is None           # 예를 들 수 없는 갈래(예전: '경고가 나옵니다')
    assert w["advice"] == INFO_ADVICE % ("투명부", "투명부")
    assert w["message"].endswith(" 이 사진에서는 배경과 '백색부' 사이의 테두리에 얇게 낀 '투명부' 픽셀이 없습니다.")
    for text in (w["message"], w["advice"]):
        text.encode("cp949")
        assert sentences(text) <= pipeline.WARNING_MAX_SENTENCES
        assert one_meaning_problems(text) == [] and "!" not in text
    assert w["advice"].endswith(" " + DONE)
    assert "경고" not in w["advice"]
    check_values(r, rgb, S600)


def test_근거_0_이면_예를_들_수_있는_표본색도_같은_권고다():
    # 번짐 없는 '배유' 사각형 하나(물체 안에 '배' 가 없음). 검정 배경 현미 표본색은 '예: 파랑'을 들 수 있는 갈래입니다.
    rgb = np.empty((60, 80, 3), dtype=np.uint8)
    rgb[...] = COLORS["배경"]
    rgb[15:45, 20:60] = COLORS["배유"]
    r = pipeline.analyze_image(rgb, COLORS, mm_per_px=S600, recipe="잎")
    (w,) = midtone(r)
    assert w["details"]["backdrop_check"]["example"] == "파랑"
    assert (w["level"], w["banner"]) == ("info", "")
    assert w["advice"] == INFO_ADVICE % ("배", "배")
    assert w["message"].endswith(" 이 사진의 물체 안에는 '배' 픽셀이 없습니다.")


def test_권고_함수는_근거가_있으면_예전_세_갈래_근거가_없으면_한_갈래다():
    cands = [{"name": n, "sample": list(c), "current_background": n == "검정",
              "warning_categories": [] if n == "파랑" else ["배"]} for n, c in pipeline.BACKDROP_EXAMPLES]
    with_example = {"example": "파랑", "definition": "", "candidates": cands}
    failing = {"example": None, "definition": "", "candidates": cands}
    plain = "배경을 '배'·'배유' 모두와 다른 색으로 바꿔 찍으면 줄어듭니다. " + DONE
    # 근거가 있으면(기본값) 예전 그대로
    assert pipeline._midtone_advice("배", ["배유"], with_example) == (
        "배경을 '배'·'배유' 모두와 다른 색(예: 파랑)으로 바꿔 찍으면 줄어듭니다. " + DONE)
    assert pipeline._midtone_advice("배", ["배유"], failing, has_evidence=True) == (
        "이 표본색 조합은 검정·흰색 배경에서도 흐린 테두리 경고가 나옵니다. QA 그림에서 테두리에 잡힌 '배' 픽셀을 "
        "확인해 주십시오. " + DONE)
    assert pipeline._midtone_advice("배", ["배유"], None) == plain
    # 근거가 없으면 backdrop 과 상관없이 같은 글
    for backdrop in (with_example, failing, None):
        assert pipeline._midtone_advice("배", ["배유"], backdrop, has_evidence=False) == INFO_ADVICE % ("배", "배")
    # 비게 되는 이름은 '범주 N'
    assert pipeline._midtone_advice("!!", ["배유"], None, names=["배경", "배유", "!!"], has_evidence=False) == (
        INFO_ADVICE % ("범주 3", "범주 3"))


def test_근거_0_인_message_의_셋째_문장은_얇게_낀_B_가_없다고_적는다():
    names = ["배경", "배유", "배"]
    spans = [{"background": "배경", "background_sample": 0, "from": "배유", "to": "배", "model": "srgb",
              "t_min": 0.4, "t_max": 0.6, "n_steps": 201}]
    band = {"by_category": {2: (50, 10, 0)}, "between_by_category": {2: 0}, "object_px": 100, "object_band_px": 40}
    (w,) = pipeline._edge_midtone_warnings(spans, band, names)
    assert w["message"] == ("배경과 '배유' 사이의 중간색이 '배'로 분류됩니다. "
                            "테두리가 흐리면 '배' 면적이 실제보다 커질 수 있습니다. "
                            "이 사진에서는 배경과 '배유' 사이의 테두리에 얇게 낀 '배' 픽셀이 없습니다.")
    assert w["advice"] == INFO_ADVICE % ("배", "배")
    assert w["details"]["between_definition"] == pipeline.EDGE_BETWEEN_DEFINITION
    band1 = {"by_category": {2: (50, 10, 1)}, "between_by_category": {2: 1}, "object_px": 100, "object_band_px": 40}
    (w1,) = pipeline._edge_midtone_warnings(spans, band1, names)
    assert w1["message"].endswith(" 이 사진에서는 물체 안 '배' 픽셀 50개 가운데 10개(20.0 %)가 배경에서 2 px 안의 "
                                  "테두리에 있습니다.")
    assert w1["advice"] == "배경을 '배'·'배유' 모두와 다른 색으로 바꿔 찍으면 줄어듭니다. " + DONE
    assert json.loads(json.dumps(w["details"], ensure_ascii=False)) == w["details"]
