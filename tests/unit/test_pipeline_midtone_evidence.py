"""흐린 테두리 경고(edge_midtone_category)의 level·banner 가 이 사진의 근거에 따르는지(사용자 결정 V-D1-01).

결정(docs/DECISIONS.md V-D1-01, 2026-12-08 '추천안대로'): 표본색 구성만으로 경고 조건이 맞아도 이 사진에 실제
근거가 0 이면 QA 그림의 주의 줄은 빼고, 화면에서만 '알림'으로 보입니다.

약속(plantimg/pipeline.py)
- 근거 = details[EDGE_EVIDENCE_KEY] = details['category_px_between_background_and_from']: 물체 안 범주 B 픽셀 가운데
  배경에서 2 px 안의 테두리에 있으면서 같은 물체의 범주 A 픽셀까지 max(2 px, min(0.25 × 물체 안쪽 반지름, 10 px)) 안인 수
  (배경과 A 사이에 낀 B. 독립 검증 VI-01 로 'A 에서도 2 px 안'에서 바꿈. 번짐 고리가 두꺼운 장면은
  tests/unit/test_pipeline_midtone_thick_ring.py). 예전 근거 'category_px_in_band_near_from' 은 값 그대로 남습니다.
- 근거가 0 이면 level 'info', banner ''(빈 글). QA 그림(plantimg.qa.draw_qa)과 도구(tools/phase3_qa.py)는 빈 banner 를
  주의 줄로 그리지 않습니다. 근거가 1 이상이면 예전 그대로 level 'warning' 과 "흐린 테두리가 'B' 범주로 잡힐 수
  있습니다" banner.
- message 는 근거가 0 이어도 세 문장(분류 사실 → 면적 영향 → 이 사진의 근거)입니다. 근거 문장은 '이 사진에서는 배경과
  'A' 사이의 테두리에 얇게 낀 'B' 픽셀이 없습니다.'(물체 안에 B 픽셀이 하나도 없으면 예전 문장 '이 사진의 물체 안에는 'B'
  픽셀이 없습니다.')입니다. '얇게'는 근거의 거리 상한(독립 확인 VR-01 의 10 px 상한)을 넘는 두꺼운 층을 세지 않는다는
  뜻입니다. advice 는 근거 0 이면 '테두리가 흐린 사진이면 QA 그림에서 …'로 시작하는 세 문장이고(독립 확인 VI-06·VE-02,
  tests/unit/test_pipeline_midtone_between_cap.py), 근거가 있으면 예전 그대로입니다. 어느 쪽이든 '값은 보정하지
  않았습니다.'로 끝납니다. details 는 예전 그대로.
- 'warnings' 의 순서(WARNING_ORDER, 같은 code 안에서는 범주 순서)와 conditions['warnings'] 의 복사({code, message})는
  그대로입니다. 결과표 rows 에는 넣지 않습니다. 값(labels, rows, ratios, colors)은 바뀌지 않습니다.
- 공개 상수 WARNING_LEVELS = ('warning', 'info'), EDGE_EVIDENCE_KEY = 'category_px_between_background_and_from'
  (VI-01 전에는 'category_px_in_band_near_from').

기대값의 출처
- 심복백 장면: 검정 배경 위 투명부 타원 안 한가운데에 백색부 타원을 둡니다. 백색부는 낟알 테두리에서 짧은 반지름의
  55 % 만큼 안쪽(600 dpi 에서 약 19 px, 300 dpi 에서 약 9 px)에 있어 배경에서 2 px 안의 띠와 백색부에서 2 px 안의
  자리가 겹칠 수 없습니다(번짐 1 px 를 더해도). 띠에서 백색부까지의 거리도 안쪽 반지름(짧은 반지름)의 0.25 배보다
  큽니다(약 0.55 배 − 2 px). 그래서 근거는 0 이어야 합니다(장면을 만들 때 아는 사실).
- 백색부가 테두리에 닿는 판(같은 표본색): 백색부 타원이 낟알의 한쪽 끝을 덮어 배경과 맞닿으므로 근거가 0 보다 큽니다.
- 검정 배경 현미(tests/acceptance/synth.py): 번짐으로 배경과 배유 사이 중간색이 '배'로 가므로 근거가 0 보다 큽니다
  (tests/unit/test_pipeline_warnings.py 와 같은 장면).
이 파일의 level·banner·근거 문장을 보는 시험은 고치기 전 판(71f02ef: 근거와 상관없이 언제나 'warning' 과 banner)에서
실패합니다.
"""

import json
import math
import re

import numpy as np
import pytest

from plantimg import pipeline
from plantimg.measure import measure_labels
from plantimg.ratio import category_ratios, mean_color
from tests.acceptance import synth

S600 = 25.4 / 600
EVIDENCE = "category_px_between_background_and_from"
OLD_EVIDENCE = "category_px_in_band_near_from"          # VI-01 전의 근거(값은 그대로 details 에 남음)

# 심복백 표본(검정 배경 + 투명부 + 백색부). 검정과 백색부를 섞은 회색이 투명부(누런색)에 더 가깝습니다.
CHALKY = {"배경": (20, 20, 22), "투명부": (196, 160, 104), "백색부": (236, 232, 214)}
MIDTONE_BANNER = "흐린 테두리가 '%s' 범주로 잡힐 수 있습니다"


def sentences(text):
    """마침표·물음표·느낌표 뒤에 빈칸이나 글 끝이 오는 곳으로 나눈 문장 수(82.6 같은 소수점은 나누지 않음)."""
    return len([p for p in re.split(r"[.?!](?:\s+|$)", text) if p.strip()])


def one_meaning_problems(text):
    """한 문장에 한 뜻을 어기는 자리(test_pipeline_warning_text.py 와 같은 검사)."""
    bare = re.sub(r"'[^']*'", "''", text)
    return re.findall(r"[가-힣],", bare) + re.findall(r"(?:었|았|였|했|시)고(?=[\s,])", bare)


def chalky_scene(dpi=600, touch=False, degraded=True):
    """검정 배경 위 투명부 낟알 세 알(현미 크기 5.1 × 2.9 mm). touch 가 거짓이면 백색부는 낟알 한가운데의 작은
    타원(반지름 0.45 배)이고, 참이면 낟알의 한쪽 끝을 덮어 배경과 맞닿습니다. degraded 면 번짐 1 px·잡음 3 단계."""
    a = 5.1 / 25.4 * dpi / 2.0
    b = 2.9 / 25.4 * dpi / 2.0
    gap = 2.25 * a
    shape = (int(2.5 * a), int(3.0 * gap + 0.5 * a))
    truth = np.zeros(shape, dtype=np.int64)
    for k, ang in enumerate((0.0, 35.0, 100.0)):
        cx, cy = 0.75 * a + k * gap + a + 0.31, shape[0] / 2.0 + 0.17
        grain = synth.ellipse_mask(shape, cx, cy, a, b, ang)
        truth[grain] = 1
        if touch:
            t = math.radians(ang)
            core = synth.ellipse_mask(shape, cx + 0.8 * a * math.cos(t), cy + 0.8 * a * math.sin(t),
                                      0.4 * a, 0.7 * b, ang)
        else:
            core = synth.ellipse_mask(shape, cx, cy, 0.45 * a, 0.45 * b, ang)
        truth[grain & core] = 2
    rgb = synth._paint(truth, list(CHALKY), CHALKY)
    if degraded:
        rgb = synth.degrade(rgb, *synth.BLACK_BG_DEGRADE, synth.SEED + 77)
    return rgb


def midtone(result):
    return [w for w in result["warnings"] if w["code"] == "edge_midtone_category"]


def check_common(result):
    """level 이 WARNING_LEVELS 안, 순서는 WARNING_ORDER, conditions['warnings'] 는 {code, message} 복사,
    message·advice 는 세 문장 이하·한 문장에 한 뜻·cp949, details 는 JSON, 결과표에는 경고가 없음."""
    for w in result["warnings"]:
        assert w["level"] in pipeline.WARNING_LEVELS
        for text in (w["message"], w["advice"]):
            text.encode("cp949")
            assert sentences(text) <= pipeline.WARNING_MAX_SENTENCES == 3, text
            assert one_meaning_problems(text) == [], text
            assert "!" not in text and "''" not in text, text
        assert json.loads(json.dumps(w["details"], ensure_ascii=False)) == w["details"]
    order = [pipeline.WARNING_ORDER.index(w["code"]) for w in result["warnings"]]
    assert order == sorted(order)
    assert result["conditions"]["warnings"] == [{"code": w["code"], "message": w["message"]}
                                                for w in result["warnings"]]
    json.dumps(result["conditions"], ensure_ascii=False)
    for row in result["rows"]:
        assert not any("warn" in str(k).lower() or "경고" in str(k) or "level" in str(k) for k in row)


def check_values(result, rgb, mm_per_px):
    """값은 경고와 상관없이 단계 함수를 손으로 이어 부른 것과 같습니다."""
    assert result["rows"] == measure_labels(result["labels"], mm_per_px=mm_per_px)
    assert result["ratios"] == category_ratios(result["category_labels"], result["category_names"],
                                               result["labels"])
    assert result["colors"] == mean_color(rgb, result["labels"])


# ---------------------------------------------------------------------------
# 공개 상수
# ---------------------------------------------------------------------------

def test_공개_상수_WARNING_LEVELS_와_EDGE_EVIDENCE_KEY():
    assert pipeline.WARNING_LEVELS == ("warning", "info")
    assert pipeline.EDGE_EVIDENCE_KEY == EVIDENCE != OLD_EVIDENCE
    assert "WARNING_LEVELS" in pipeline.__all__ and "EDGE_EVIDENCE_KEY" in pipeline.__all__


# ---------------------------------------------------------------------------
# 근거 0: 심복백 표본(V-D1-01 의 장면)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dpi, degraded", [(600, True), (600, False), (300, True)])
def test_심복백_근거가_0이면_level_info_이고_banner_는_빈_글이다(dpi, degraded):
    rgb = chalky_scene(dpi, touch=False, degraded=degraded)
    r = pipeline.analyze_image(rgb, CHALKY, mm_per_px=25.4 / dpi)
    assert [w["code"] for w in r["warnings"]] == ["edge_midtone_category"]
    (w,) = r["warnings"]
    d = w["details"]
    assert d["category"] == "투명부" and [(p["background"], p["from"]) for p in d["pairs"]] == [("배경", "백색부")]
    assert d[EVIDENCE] == 0 == d[OLD_EVIDENCE]
    assert 0 < d["category_px_in_band"] < d["category_px_in_objects"]       # 투명부는 테두리에 있지만 백색부와 멂
    assert w["level"] == "info"
    assert w["banner"] == ""
    assert len(r["rows"]) == 3
    assert w["message"] == ("배경과 '백색부' 사이의 중간색이 '투명부'로 분류됩니다. "
                            "테두리가 흐리면 '투명부' 면적이 실제보다 커질 수 있습니다. "
                            "이 사진에서는 배경과 '백색부' 사이의 테두리에 얇게 낀 '투명부' 픽셀이 없습니다.")
    assert sentences(w["message"]) == 3
    assert w["advice"].endswith(" 값은 보정하지 않았습니다.") and sentences(w["advice"]) in (2, 3)
    check_common(r)
    check_values(r, rgb, 25.4 / dpi)


def test_심복백_근거_0_은_QA_주의_줄에_들어가지_않고_축척_없음_줄은_그대로다():
    rgb = chalky_scene(600)
    r = pipeline.analyze_image(rgb, CHALKY)                                   # 축척 없음
    assert [w["code"] for w in r["warnings"]] == ["no_scale", "edge_midtone_category"]
    no_scale, mid = r["warnings"]
    assert (no_scale["level"], no_scale["banner"]) == ("info", pipeline.NO_SCALE_BANNER)
    assert (mid["level"], mid["banner"]) == ("info", "")
    # QA 그림에 넘길 주의 줄(빈 banner 는 건너뜀)에는 '축척 없음'만 남습니다.
    assert [w["banner"] for w in r["warnings"] if w["banner"].strip()] == [pipeline.NO_SCALE_BANNER]
    assert [c["code"] for c in r["conditions"]["warnings"]] == ["no_scale", "edge_midtone_category"]
    check_common(r)
    check_values(r, rgb, None)


def test_물체_안에_B_픽셀이_하나도_없으면_근거_0이고_예전_근거_문장을_쓴다():
    # 번짐 없는 사각형 하나(배유만): 검정과 배유 사이 중간색이 '배'로 가는 표본색이지만 이 사진에는 '배' 픽셀이 없음.
    colors = dict(synth.BLACK_BG_COLORS)
    rgb = np.empty((60, 80, 3), dtype=np.uint8)
    rgb[...] = colors["배경"]
    rgb[15:45, 20:60] = colors["배유"]
    r = pipeline.analyze_image(rgb, colors, mm_per_px=S600, recipe="잎")
    (w,) = r["warnings"]
    d = w["details"]
    assert (d["category_px_in_objects"], d["category_px_in_band"], d[EVIDENCE]) == (0, 0, 0)
    assert (w["level"], w["banner"]) == ("info", "")
    assert w["message"] == ("배경과 '배유' 사이의 중간색이 '배'로 분류됩니다. "
                            "테두리가 흐리면 '배' 면적이 실제보다 커질 수 있습니다. "
                            "이 사진의 물체 안에는 '배' 픽셀이 없습니다.")
    # 근거 0 이면 권고는 한 갈래입니다(독립 확인 VI-06. 예전에는 '예: 파랑' 갈래. VE-02 로 첫 문장을 단정하지 않게 바꿈).
    assert w["advice"] == ("테두리가 흐린 사진이면 QA 그림에서 테두리에 잡힌 '배' 픽셀을 확인해 주십시오. "
                           "두껍게 낀 '배' 층은 이 판정의 근거로 세지 않습니다. 값은 보정하지 않았습니다.")
    assert w["details"]["backdrop_check"]["example"] == "파랑"
    check_common(r)
    check_values(r, rgb, S600)


# ---------------------------------------------------------------------------
# 근거 > 0: 예전 그대로 'warning'
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dpi", [600, 300])
def test_검정_배경_현미는_근거가_있어_level_warning_이고_banner_도_그대로다(dpi):
    scene = synth.scene_grains_black_bg(dpi)
    r = pipeline.analyze_image(scene["rgb"], scene["colors"], mm_per_px=25.4 / dpi)
    (w,) = r["warnings"]
    d = w["details"]
    assert d["category"] == "배" and d[EVIDENCE] > 0
    assert (w["level"], w["banner"]) == ("warning", MIDTONE_BANNER % "배")
    assert w["message"].endswith(
        "이 사진에서는 물체 안 '배' 픽셀 %d개 가운데 %d개(%.1f %%)가 배경에서 2 px 안의 테두리에 있습니다."
        % (d["category_px_in_objects"], d["category_px_in_band"], d["category_band_share_pct"]))
    assert w["advice"] == "배경을 '배'·'배유' 모두와 다른 색(예: 파랑)으로 바꿔 찍으면 줄어듭니다. 값은 보정하지 않았습니다."
    check_common(r)
    check_values(r, scene["rgb"], 25.4 / dpi)


@pytest.mark.parametrize("degraded", [True, False])
def test_같은_심복백_표본색이라도_백색부가_테두리에_닿으면_근거가_있어_warning_이다(degraded):
    # level 은 표본색이 아니라 이 사진의 근거로 정해집니다.
    rgb = chalky_scene(600, touch=True, degraded=degraded)
    r = pipeline.analyze_image(rgb, CHALKY, mm_per_px=S600)
    (w,) = r["warnings"]
    assert w["details"]["category"] == "투명부" and w["details"][EVIDENCE] > 0
    assert (w["level"], w["banner"]) == ("warning", MIDTONE_BANNER % "투명부")
    assert "이 사진에서는 물체 안 '투명부' 픽셀" in w["message"]
    check_common(r)
    check_values(r, rgb, S600)


def test_범주마다_따로_판단하고_범주_순서는_그대로다():
    # 표본에 '흰점'을 더하면 ('배유'→'배'), ('흰점'→'배'), ('흰점'→'배유') 가 걸립니다. 이 사진에는 흰점이 없어
    # '배유' 경고(A = 흰점)는 근거 0 → 'info', '배' 경고(A = 배유·흰점)는 근거 > 0 → 'warning'. 순서는 범주 순서.
    scene = synth.scene_grains_black_bg(600)
    samples = dict(scene["colors"], 흰점=(250, 250, 250))
    r = pipeline.analyze_image(scene["rgb"], samples, mm_per_px=S600)
    mids = midtone(r)
    assert [w["details"]["category"] for w in mids] == ["배유", "배"]
    first, second = mids
    assert first["details"][EVIDENCE] == 0 and (first["level"], first["banner"]) == ("info", "")
    assert first["message"].endswith(" 이 사진에서는 배경과 '흰점' 사이의 테두리에 얇게 낀 '배유' 픽셀이 없습니다.")
    assert second["details"][EVIDENCE] > 0
    assert (second["level"], second["banner"]) == ("warning", MIDTONE_BANNER % "배")
    check_common(r)
    check_values(r, scene["rgb"], S600)


# ---------------------------------------------------------------------------
# 근거 문장의 꼴(배경 범주가 여럿, '범주 N')
# ---------------------------------------------------------------------------

def _band(k, n_in, n_near, n_between):
    # _edge_band_counts 의 돌려주는 값 꼴. 근거(VI-01 뒤)는 'between_by_category' 에 있습니다. 예전 근거('A 까지 2 px')는
    # 같은 수로 둡니다.
    return {"by_category": {k: (n_in, n_near, n_between)}, "between_by_category": {k: n_between},
            "object_px": 100, "object_band_px": 40}


def test_근거_0_문장은_분류_사실과_같은_배경_A_짝을_적는다():
    names = ["배경", "배유", "그림자", "배"]
    spans = [{"background": bg, "background_sample": 0, "from": "배유", "to": "배", "model": "srgb",
              "t_min": 0.4, "t_max": 0.6, "n_steps": 201} for bg in ("배경", "그림자")]
    (w,) = pipeline._edge_midtone_warnings(spans, _band(3, 50, 10, 0), names)
    assert (w["level"], w["banner"]) == ("info", "")
    assert w["message"] == ("배경과 '배유', 배경('그림자')과 '배유' 사이의 중간색이 '배'로 분류됩니다. "
                            "테두리가 흐리면 '배' 면적이 실제보다 커질 수 있습니다. "
                            "이 사진에서는 배경과 '배유', 배경('그림자')과 '배유' 사이의 테두리에 얇게 낀 '배' 픽셀이 없습니다.")
    assert one_meaning_problems(w["message"]) == [] and sentences(w["message"]) == 3
    (w1,) = pipeline._edge_midtone_warnings(spans, _band(3, 50, 10, 1), names)
    assert (w1["level"], w1["banner"]) == ("warning", MIDTONE_BANNER % "배")
    # details 는 근거와 상관없이 같은 키입니다.
    assert set(w["details"]) == set(w1["details"])
    assert (w["details"][EVIDENCE], w1["details"][EVIDENCE]) == (0, 1)


def test_근거_0_문장에서도_비게_되는_이름은_범주_번호로_적는다():
    names = ["배경", "!!", ""]
    spans = [{"background": "배경", "background_sample": 0, "from": "!!", "to": "", "model": "srgb",
              "t_min": 0.4, "t_max": 0.6, "n_steps": 201}]
    (w,) = pipeline._edge_midtone_warnings(spans, _band(2, 5, 3, 0), names)
    assert (w["level"], w["banner"]) == ("info", "")
    assert w["message"].endswith(" 이 사진에서는 배경과 '범주 2' 사이의 테두리에 얇게 낀 '범주 3' 픽셀이 없습니다.")
    assert "''" not in w["message"]
