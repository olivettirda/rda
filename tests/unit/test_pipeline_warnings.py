"""사용자 결정 D1(흐린 테두리 중간색 경고), 축척 없음 경고, analyze_image 의 'warnings' 약속.

기대값의 출처
- 섞은 색이 제삼의 범주로 가는 범위: tests/acceptance/test_a05_color_known_limits.py 의 mixed_colors_going_to
  (plantimg 를 쓰지 않는 독립 계산, sRGB 값을 그대로 섞음)와 견줍니다. 허용 차이 0.005 는 이 구현이 섞은 색을
  uint8 로 반올림하는 데서 옵니다(0.5 단계 ÷ 두 색의 차이 약 185 단계 ≈ 0.003, 그리고 t 의 눈금 0.001).
- 테두리 띠의 픽셀 수: 잡음 없는 사각형 장면에서 손으로 셉니다.
- 경고가 나와야 하는 장면(검정 배경 현미, C03 번짐 판)과 나오지 않아야 하는 장면(같은 낟알, 파란 배경)은
  tests/acceptance/synth.py 의 장면과 색입니다.
값(라벨, rows, 범주 비율, 평균 색)은 경고와 상관없이 그대로여야 합니다. 이 파일의 시험은 bd4d3b5 판에서는
실패합니다('warnings' 키와 _midtone_spans 가 없음).

2026-12-08 디자인 기준(docs/DESIGN.md 2.2, 6장 '주의', 7장)에 맞춘 글 약속: banner 는 '주의' 라벨 없이 한국어
이유 한 줄(40자 이하, cp949, 느낌표 없음), 순서는 축척 없음 → 흐린 테두리 중간색 → 분리 의심, message·advice 는
각각 세 문장(WARNING_MAX_SENTENCES) 이하이고 한 문장에 한 뜻(독립 검증 CORE-3). 이 약속은
tests/unit/test_pipeline_warning_text.py 에서 더 자세히 봅니다(a236d4a 판에서는 실패).
흐린 테두리 경고의 details 는 키 전부와 손으로 센 장면의 값을 봅니다(독립 검증 V-09: 예전 시험은 'band_px' 줄을
지운 변이를 놓쳤습니다).
사용자 결정 V-D1-01: 이 사진의 근거(details[EDGE_EVIDENCE_KEY])가 0 인 흐린 테두리 경고는 level 'info', banner '' 입니다
(check_warning_shape 가 이 경우만 빈 banner 를 받습니다. 자세한 시험은 tests/unit/test_pipeline_midtone_evidence.py).
"""

import json
import re

import numpy as np
import pytest

from plantimg import pipeline
from plantimg.measure import measure_labels
from plantimg.pipeline import BANNER_MAX_CHARS, NO_SCALE_BANNER, WARNING_ORDER, _midtone_spans, analyze_image
from plantimg.ratio import category_ratios, mean_color
from tests.acceptance import synth
from tests.acceptance.test_a05_color_known_limits import mixed_colors_going_to

S600 = 25.4 / 600
BLUE = (40, 80, 200)
WARNING_KEYS = {"code", "level", "message", "advice", "banner", "details"}


def codes(result):
    return [w["code"] for w in result["warnings"]]


def sentences(text):
    """마침표·물음표·느낌표 뒤에 빈칸이나 글 끝이 오는 곳으로 나눈 문장 수(82.6 같은 소수점은 나누지 않음)."""
    return len([p for p in re.split(r"[.?!](?:\s+|$)", text) if p.strip()])


def check_warning_shape(result):
    """경고 dict 의 약속: 키, level, 한국어 한 줄 banner(40자 이하, cp949, 느낌표·'주의' 라벨 없음),
    세 문장 이하이고 쉼표로 두 뜻을 잇지 않는 message·advice(cp949), JSON 으로 쓸 수 있는 details,
    WARNING_ORDER 순서."""
    for w in result["warnings"]:
        assert set(w) == WARNING_KEYS
        assert w["level"] in ("warning", "info")
        assert isinstance(w["message"], str) and w["message"]
        assert isinstance(w["advice"], str)
        b = w["banner"]
        assert w["level"] in pipeline.WARNING_LEVELS == ("warning", "info")
        if b == "":
            # 사용자 결정 V-D1-01: banner 가 빈 글인 것은 이 사진의 근거가 0 인 흐린 테두리 경고(level 'info')뿐입니다.
            assert w["code"] == "edge_midtone_category" and w["level"] == "info", w
            assert w["details"][pipeline.EDGE_EVIDENCE_KEY] == 0, w["details"]
        else:
            assert isinstance(b, str) and b and len(b) <= BANNER_MAX_CHARS == 40, b
        assert "\n" not in b and "\r" not in b and "!" not in b and not b.startswith("주의"), b
        b.encode("cp949")
        for text in (w["message"], w["advice"]):
            text.encode("cp949")
            assert "!" not in text and sentences(text) <= pipeline.WARNING_MAX_SENTENCES == 3, text
            assert re.search(r"[가-힣],", re.sub(r"'[^']*'", "''", text)) is None, text     # '~되어,' 꼴 없음
        assert json.loads(json.dumps(w["details"], ensure_ascii=False)) == w["details"]
    order = [WARNING_ORDER.index(w["code"]) for w in result["warnings"]]
    assert order == sorted(order)
    assert result["conditions"]["warnings"] == [{"code": w["code"], "message": w["message"]}
                                                for w in result["warnings"]]
    json.dumps(result["conditions"], ensure_ascii=False)


def blue_background(scene):
    """같은 낟알(정답 지도·번짐·잡음 그대로)에 배경 색만 파랑으로 바꾼 장면."""
    colors = dict(scene["colors"], 배경=BLUE)
    rgb = np.zeros(scene["truth"].shape + (3,), dtype=np.uint8)
    for i, name in enumerate(scene["names"]):
        rgb[scene["truth"] == i] = colors[name]
    return synth.degrade(rgb, *synth.BLACK_BG_DEGRADE, synth.SEED + 10 + scene["dpi"]), colors


# ---------------------------------------------------------------------------
# (가) 표본색만으로 하는 판정
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("colors, a, b", [
    (synth.BLACK_BG_COLORS, "배유", "배"),
    (synth.C03_COLORS, "진한조직", "옅은조직"),
], ids=["검정배경", "C03"])
def test_sRGB_모형의_범위는_a05_의_독립_계산과_같다(colors, a, b):
    ref = mixed_colors_going_to(colors, "배경", a, b)
    assert ref is not None
    spans = [s for s in _midtone_spans(dict(colors), list(colors), ["배경"]) if s["model"] == "srgb"]
    assert [(s["from"], s["to"]) for s in spans] == [(a, b)]
    assert spans[0]["t_min"] == pytest.approx(ref[0], abs=0.005)
    assert spans[0]["t_max"] == pytest.approx(ref[1], abs=0.005)


def test_C01_남색_배경은_sRGB_모형으로는_안_가고_선형광_모형으로만_간다():
    # a05 의 대조: 통과 기준 장면 C01(어두운 남색 배경)은 sRGB 로 섞으면 배로 가지 않습니다.
    assert mixed_colors_going_to(synth.C01_COLORS, "배경", "배유", "배") is None
    spans = _midtone_spans(dict(synth.C01_COLORS), list(synth.C01_COLORS), ["배경"])
    assert {s["model"] for s in spans} == {"linear"}


def test_범주가_하나뿐이거나_배경만_있으면_판정할_것이_없다():
    assert _midtone_spans({"배경": (0, 0, 0)}, ["배경"], ["배경"]) == []
    assert _midtone_spans({"배경": (0, 0, 0), "낟알": (200, 180, 120)}, ["배경", "낟알"], ["배경"]) == []
    rgb = np.zeros((40, 50, 3), dtype=np.uint8)
    rgb[10:30, 10:40] = (200, 180, 120)
    r = analyze_image(rgb, {"배경": (0, 0, 0)}, mm_per_px=S600)
    assert r["rows"] == [] and r["warnings"] == []
    r = analyze_image(rgb, {"배경": (0, 0, 0), "낟알": (200, 180, 120)}, mm_per_px=S600, recipe="잎")
    assert len(r["rows"]) == 1 and r["warnings"] == []


def test_배경_범주가_여럿이면_모든_배경과_짝짓고_배경끼리는_보지_않는다():
    samples = {"배경": synth.BLACK_BG_COLORS["배경"], "배유": synth.BLACK_BG_COLORS["배유"],
               "그림자": BLUE, "배": synth.BLACK_BG_COLORS["배"]}
    names = list(samples)
    spans = _midtone_spans(samples, names, ["배경", "그림자"])
    assert spans and all(s["background"] in ("배경", "그림자") for s in spans)
    assert all(s["from"] not in ("배경", "그림자") and s["to"] not in ("배경", "그림자") for s in spans)
    assert {s["background"] for s in spans} == {"배경"}          # 파란 '그림자'와 낟알 사이는 괜찮음
    # '그림자'만 배경이면 검정 '배경'은 물체 범주이므로, 파랑과 낟알 사이의 어두운 중간색이 '배경'으로 갑니다.
    only = _midtone_spans(samples, names, ["그림자"])
    assert only and {(s["background"], s["to"]) for s in only} == {("그림자", "배경")}
    # 한 범주에 표본이 여럿이면 표본마다 따로 봅니다.
    multi = {"배경": [synth.BLACK_BG_COLORS["배경"], (30, 30, 30)], "배유": synth.BLACK_BG_COLORS["배유"],
             "배": synth.BLACK_BG_COLORS["배"]}
    spans = _midtone_spans(multi, list(multi), ["배경"])
    assert {s["background_sample"] for s in spans} == {0, 1}


# ---------------------------------------------------------------------------
# 장면: 나와야 하는 것과 나오지 않아야 하는 것
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dpi", [600, 300])
def test_검정_배경_현미에서는_배_범주_경고가_나온다(dpi):
    scene = synth.scene_grains_black_bg(dpi)
    r = analyze_image(scene["rgb"], scene["colors"], mm_per_px=25.4 / dpi)
    assert codes(r) == ["edge_midtone_category"]
    w = r["warnings"][0]
    assert w["level"] == "warning" and w["details"]["category"] == "배"
    assert [(p["background"], p["from"]) for p in w["details"]["pairs"]] == [("배경", "배유")]
    assert "'배'" in w["message"] and "'배유'" in w["message"] and "파랑" in w["advice"]
    assert "보정하지 않았습니다" in w["advice"]
    assert w["banner"] == "흐린 테두리가 '배' 범주로 잡힐 수 있습니다"
    d = w["details"]
    assert 0 < d["category_px_in_band_near_from"] <= d["category_px_in_band"] <= d["category_px_in_objects"]
    check_warning_shape(r)
    # 값은 그대로: 결과표·비율·평균 색은 단계 함수를 손으로 이어 부른 것과 같습니다.
    assert r["rows"] == measure_labels(r["labels"], mm_per_px=25.4 / dpi)
    assert r["ratios"] == category_ratios(r["category_labels"], r["category_names"], r["labels"])
    assert r["colors"] == mean_color(scene["rgb"], r["labels"])


def test_C03_번짐_판에서는_옅은조직_경고가_나온다():
    scene = synth.scene_c03_degraded()
    r = analyze_image(scene["rgb"], scene["colors"], mm_per_px=S600, recipe="줄기 단면")
    assert codes(r) == ["edge_midtone_category"]
    assert r["warnings"][0]["details"]["category"] == "옅은조직"
    assert r["warnings"][0]["banner"] == "흐린 테두리가 '옅은조직' 범주로 잡힐 수 있습니다"
    assert r["warnings"][0]["details"]["category_index"] == 1               # 예전 키는 그대로
    check_warning_shape(r)


@pytest.mark.parametrize("dpi", [600, 300])
def test_같은_낟알을_파란_배경으로_찍으면_경고가_없다(dpi):
    rgb, colors = blue_background(synth.scene_grains_black_bg(dpi))
    assert _midtone_spans(colors, list(colors), ["배경"]) == []
    r = analyze_image(rgb, colors, mm_per_px=25.4 / dpi)
    assert len(r["rows"]) == 3
    assert "edge_midtone_category" not in codes(r)


def test_어두운_파랑이나_순수한_파랑은_이_낟알_색에서는_여전히_걸린다():
    # 권고의 '파랑'은 낟알 색과 밝기가 겹치지 않는 중간 밝기의 파랑입니다(결과 보고용 기록).
    grain = {k: v for k, v in synth.BLACK_BG_COLORS.items() if k != "배경"}
    for dark in [(0, 0, 255), (20, 40, 160)]:
        samples = dict({"배경": dark}, **grain)
        assert {(s["from"], s["to"]) for s in _midtone_spans(samples, list(samples), ["배경"])} == {("배유", "배")}


# ---------------------------------------------------------------------------
# (나) 테두리 띠에서 센 근거: 손으로 센 값
# ---------------------------------------------------------------------------

def test_테두리_띠의_픽셀_수는_손으로_센_값과_같다():
    colors = synth.BLACK_BG_COLORS
    rgb = np.empty((60, 100, 3), dtype=np.uint8)
    rgb[...] = colors["배경"]
    rgb[10:30, 10:30] = colors["배"]                 # 20 × 20 사각형: 바깥 한 줄 테두리가 '배'(중간색 흉내)
    rgb[11:29, 11:29] = colors["배유"]
    rgb[10:40, 50:80] = colors["배유"]               # 30 × 30 사각형: 한가운데 4 × 4 가 '배'(진짜 배 흉내)
    rgb[23:27, 63:67] = colors["배"]
    r = analyze_image(rgb, colors, mm_per_px=S600, recipe="잎")
    assert len(r["rows"]) == 2
    (w,) = r["warnings"]
    d = w["details"]
    # 물체 안 '배' = 테두리 76(= 20 × 4 − 4) + 가운데 16 = 92. 띠(배경에서 거리 2 이하) 안 = 테두리 76.
    # 그 76 은 모두 '배유'에서도 2 px 안(모서리 픽셀도 대각선 √2). 가운데 16 은 배경에서 13 px 넘게 떨어짐.
    assert (d["category_px_in_objects"], d["category_px_in_band"], d["category_px_in_band_near_from"]) == (92, 76, 76)
    assert d["category_band_share_pct"] == 100.0 * 76 / 92
    # 물체 픽셀 1300 = 400 + 900. 띠 = 바깥 두 줄: (400 − 16²) + (900 − 26²) = 144 + 224 = 368.
    assert (d["object_px"], d["object_px_in_band"]) == (1300, 368)
    assert "92개 가운데 76개(82.6 %)" in w["message"]


# 흐린 테두리 경고 details 의 키. 예전 키 14개(지우면 안 됨)와 2026-12-08 에 더한 키 6개.
EDGE_DETAIL_KEYS_OLD = ("category", "category_index", "pairs", "mix_steps", "mix_models", "band_px",
                        "category_px_in_objects", "category_px_in_band", "category_band_share_pct",
                        "category_px_in_band_near_from", "object_px", "object_px_in_band", "object_band_share_pct",
                        "band_definition")
EDGE_DETAIL_KEYS_NEW = ("spans", "spans_total", "spans_sample_pairs", "spans_limit", "spans_definition",
                        "backdrop_check")
# 독립 검증 VI-01(2026-12-08)에 더한 키 2개: 이 사진의 근거(EDGE_EVIDENCE_KEY)와 그 정의 글.
EDGE_DETAIL_KEYS_VI01 = ("category_px_between_background_and_from", "between_definition")


def test_흐린_테두리_경고의_details_는_키_전부와_손으로_센_값을_가진다():
    # 독립 검증 V-09: 'band_px' 같은 키 하나를 지워도 예전 시험이 모두 통과했습니다. 키 전부와 값을 봅니다.
    # 장면과 손으로 센 값은 바로 위 시험과 같습니다(20 × 20 의 테두리 '배' 76개 + 30 × 30 의 가운데 '배' 16개).
    colors = synth.BLACK_BG_COLORS
    rgb = np.empty((60, 100, 3), dtype=np.uint8)
    rgb[...] = colors["배경"]
    rgb[10:30, 10:30] = colors["배"]
    rgb[11:29, 11:29] = colors["배유"]
    rgb[10:40, 50:80] = colors["배유"]
    rgb[23:27, 63:67] = colors["배"]
    r = analyze_image(rgb, colors, mm_per_px=S600, recipe="잎")
    (w,) = r["warnings"]
    d = w["details"]
    assert len(EDGE_DETAIL_KEYS_OLD) == 14 and set(d) == (set(EDGE_DETAIL_KEYS_OLD) | set(EDGE_DETAIL_KEYS_NEW)
                                                          | set(EDGE_DETAIL_KEYS_VI01))
    assert d["category"] == "배" and d["category_index"] == 2 == list(colors).index("배")
    # pairs: (배경 범주, A) 짝 하나. 전체 범위 = 두 모형 범위의 합. sRGB 범위는 독립 계산과 0.005 안에서 같음.
    (pair,) = d["pairs"]
    assert set(pair) == {"background", "from", "t_min", "t_max", "by_model"}
    assert (pair["background"], pair["from"]) == ("배경", "배유")
    assert set(pair["by_model"]) == {"srgb", "linear"}
    lo = [v[0] for v in pair["by_model"].values() if v is not None]
    hi = [v[1] for v in pair["by_model"].values() if v is not None]
    assert (pair["t_min"], pair["t_max"]) == (min(lo), max(hi))
    ref = mixed_colors_going_to(colors, "배경", "배유", "배")
    assert pair["by_model"]["srgb"] == pytest.approx(list(ref), abs=0.005)
    assert 0.0 <= pair["t_min"] <= pair["t_max"] <= 1.0
    assert d["mix_steps"] == pipeline.EDGE_MIX_STEPS == 1001
    assert d["mix_models"] == {"srgb": "저장된 sRGB 값을 그대로 섞음",
                               "linear": "선형광(sRGB 감마를 푼 값)으로 섞고 다시 sRGB 로 바꿈"}
    assert d["band_px"] == pipeline.EDGE_BAND_PX == 2.0
    # 손으로 센 값(바로 위 시험의 설명)
    assert d["category_px_in_objects"] == 92
    assert d["category_px_in_band"] == 76
    assert d["category_band_share_pct"] == 100.0 * 76 / 92
    assert d["category_px_in_band_near_from"] == 76
    # 이 사진의 근거(VI-01): 띠 안 '배' 76 개는 모두 같은 물체의 '배유'에서 √2 px 안(거리 상한 max(2, 0.25 × 10) =
    # 2.5 px, 20 × 20 사각형의 안쪽 반지름 10). 가운데 16 개는 띠 밖이라 세지 않음.
    assert d[pipeline.EDGE_EVIDENCE_KEY] == 76 == d["category_px_between_background_and_from"]
    assert d["between_definition"] == pipeline.EDGE_BETWEEN_DEFINITION
    assert d["object_px"] == 1300
    assert d["object_px_in_band"] == 368
    assert d["object_band_share_pct"] == 100.0 * 368 / 1300
    assert d["band_definition"] == (
        "최종 물체의 픽셀 가운데, 라벨이 0 이고 배경 범주로 분류된 픽셀까지의 거리(픽셀 중심 사이 유클리드 거리)가 "
        "2 px 이하인 픽셀. 'near_from' 은 그 가운데 'from' 범주 픽셀까지의 거리도 2 px 이하인 것")
    # spans: 표본이 범주마다 하나라 자르지 않음. (배경 표본, A 표본, 모형) 짝 = 걸린 모형 수.
    n_models = sum(v is not None for v in pair["by_model"].values())
    assert d["spans_sample_pairs"] == n_models == d["spans_total"] == len(d["spans"])
    assert d["spans_limit"] == pipeline.EDGE_SPANS_LIMIT == 64
    for sp in d["spans"]:
        assert set(sp) == {"background", "background_sample", "from", "to", "model", "t_min", "t_max",
                           "n_from_samples", "n_steps_max"}
        assert (sp["background"], sp["background_sample"], sp["from"], sp["to"]) == ("배경", 0, "배유", "배")
        assert [sp["t_min"], sp["t_max"]] == pair["by_model"][sp["model"]] and sp["n_from_samples"] == 1
        assert 0 < sp["n_steps_max"] <= 1001
    assert d["spans_definition"] == (
        "(배경 범주, 배경 표본 번호, from 범주, 모형) 묶음마다 from 범주의 표본들을 합친 섞는 비의 최소·최대. "
        "앞에서부터 spans_limit 개만 남김. spans_sample_pairs 는 합치기 전 (배경 표본, from 표본, 모형) 짝의 수")
    # backdrop_check: 검정 배경이라 '검정'은 지금 배경, 예는 '파랑'(test_pipeline_backdrop_advice.py 와 같음).
    check = d["backdrop_check"]
    assert set(check) == {"example", "candidates", "definition"} and check["example"] == "파랑"
    assert [(c["name"], c["sample"], c["current_background"]) for c in check["candidates"]] == [
        ("파랑", [40, 80, 200], False), ("검정", [20, 20, 22], True), ("흰색", [245, 245, 240], False)]
    assert json.loads(json.dumps(d, ensure_ascii=False)) == d


# ---------------------------------------------------------------------------
# 축척 없음, 자동 임계값, 경고의 순서와 모양
# ---------------------------------------------------------------------------

def test_축척이_없으면_no_scale_경고가_있고_banner_는_정해진_글자다():
    rgb, colors = blue_background(synth.scene_grains_black_bg(300))
    px = analyze_image(rgb, colors)
    assert codes(px) == ["no_scale"]
    w = px["warnings"][0]
    assert w["level"] == "info" and w["banner"] == "축척 없음: 길이·면적이 px 단위입니다" == NO_SCALE_BANNER
    assert w["message"] == "축척이 없어 길이·면적을 px 단위로 냈습니다."
    assert w["advice"] == "mm 단위로 내려면 사진의 dpi를 입력하거나 자로 축척을 정해 주십시오."
    assert w["details"] == {}
    check_warning_shape(px)
    mm = analyze_image(rgb, colors, mm_per_px=25.4 / 300)
    assert mm["warnings"] == [] and mm["conditions"]["warnings"] == []
    auto = analyze_image(rgb, auto=True)
    assert codes(auto) == ["no_scale"]                       # 자동 임계값에는 범주가 없어 D1 을 보지 않습니다
    check_warning_shape(auto)


def test_경고가_여럿이면_축척_색_분리_순서이고_결과표에는_들어가지_않는다():
    scene = synth.scene_grains_black_bg(600)
    r = analyze_image(scene["rgb"], scene["colors"])
    assert codes(r) == ["no_scale", "edge_midtone_category"]
    check_warning_shape(r)
    for row in r["rows"]:
        assert not any("warn" in str(k).lower() or "경고" in str(k) for k in row)
    assert r["rows"] == measure_labels(r["labels"])
