"""plantimg.pipeline.analyze_image: 사진 한 장을 분류부터 계측·색 비율까지 한 번에.

합성 영상(잡음 없음)을 만들 때 아는 정답: 낟알 픽셀, 백색부 픽셀, 반사광 구멍. 단계 사이의 약속은
'analyze_image 의 결과 = 같은 함수들을 손으로 이어 부른 결과'로 봅니다.
"""

import json
import math

import numpy as np
import pytest

from plantimg.measure import measure_labels
from plantimg.pipeline import analyze_image, separate_objects
from plantimg.ratio import category_ratios, mean_color
from plantimg.segment import classify_by_samples, mask_from_labels, segment_auto

BG = (10, 10, 12)
GRAIN = (196, 160, 104)
CHALK = (236, 232, 214)
SAMPLES = {"배경": BG, "투명부": GRAIN, "백색부": [CHALK, (230, 228, 210)]}
SHAPE = (240, 420)


def ell(cx, cy, a, b, deg=0.0, shape=SHAPE):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x = xx + 0.5 - cx
    y = yy + 0.5 - cy
    t = math.radians(deg)
    u = x * math.cos(t) + y * math.sin(t)
    v = -x * math.sin(t) + y * math.cos(t)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def build():
    grains = {
        "lone": ell(70, 60, 50, 25, 20),
        "chalky": ell(200, 60, 50, 25, 0),
        "pair_l": ell(330, 120, 50, 25, 90),
        "pair_r": ell(330 + 47, 120, 50, 25, 90),
        "edge": ell(120, 230, 50, 25, 0),             # 아래 변에 닿음
    }
    chalk = ell(200, 60, 20, 10, 0)
    hole = ell(72, 60, 4, 4)
    rgb = np.empty(SHAPE + (3,), dtype=np.uint8)
    rgb[...] = BG
    for m in grains.values():
        rgb[m] = GRAIN
    rgb[chalk] = CHALK
    rgb[hole] = BG
    rgb[200:204, 300:304] = GRAIN                      # 잡티 16 px
    return rgb, grains, chalk, hole


RGB, GRAINS, CHALK_SPOT, HOLE = build()
S = 25.4 / 600


def test_표본색_흐름은_단계를_손으로_이어_부른_것과_같다():
    r = analyze_image(RGB, SAMPLES, mm_per_px=S, settings={"split": True})
    cat, names = classify_by_samples(RGB, SAMPLES)
    seg = separate_objects(mask_from_labels(cat, names), "종자", {"split": True}, mm_per_px=S)
    assert np.array_equal(r["labels"], seg["labels"])
    assert r["objects"] == seg["objects"] and r["excluded"] == seg["excluded"] and r["counts"] == seg["counts"]
    assert r["rows"] == measure_labels(seg["labels"], mm_per_px=S)
    assert r["ratios"] == category_ratios(cat, names, seg["labels"])
    assert r["colors"] == mean_color(RGB, seg["labels"])
    assert np.array_equal(r["category_labels"], cat) and r["category_names"] == names
    assert r["unit"] == "mm" and r["auto_info"] is None


def test_표본색_흐름의_정답():
    r = analyze_image(RGB, SAMPLES, mm_per_px=S, settings={"split": True})
    labels = r["labels"]
    # 낟알 4개(혼자 2, 맞닿은 쌍 2). 아래 변 낟알은 빠지고 잡티는 빠집니다.
    assert len(r["rows"]) == 4
    lone = int(labels[GRAINS["lone"]].max())
    assert r["objects"][lone - 1]["area_px"] == int(GRAINS["lone"].sum())     # 구멍을 메움
    assert r["rows"][lone - 1]["Area"] == (int(GRAINS["lone"].sum()) * S) * S
    chalky = int(labels[GRAINS["chalky"]].max())
    ratio = r["ratios"][chalky]
    assert ratio["counts"]["백색부"] == int(CHALK_SPOT.sum())
    assert ratio["area_px"] == int(GRAINS["chalky"].sum())
    assert ratio["ratios_pct"]["백색부"] == int(CHALK_SPOT.sum()) / int(GRAINS["chalky"].sum()) * 100.0
    # 메운 구멍은 '배경' 범주로 남아 분모에만 들어갑니다.
    assert r["ratios"][lone]["excluded_px"] == int(HOLE.sum())
    assert r["colors"][chalky]["area_px"] == int(GRAINS["chalky"].sum())
    assert [e["reason"] for e in r["excluded"]] == ["edge"]
    assert sorted(tuple(o["flags"]) for o in r["objects"]) == [(), (), ("split",), ("split",)]


def test_축척이_없으면_px_로_내고_축척_없음을_남긴다():
    px = analyze_image(RGB, SAMPLES, settings={"split": True})
    mm = analyze_image(RGB, SAMPLES, mm_per_px=S, settings={"split": True})
    assert px["unit"] == "px"
    assert px["conditions"]["scale"] == {"mm_per_px": None, "unit": "px", "status": "축척 없음"}
    assert any("축척 없음" in note for note in px["conditions"]["notes"])
    assert not any("축척 없음" in note for note in mm["conditions"]["notes"])
    assert np.array_equal(px["labels"], mm["labels"])
    for a, b in zip(px["rows"], mm["rows"]):
        assert b["Feret"] == a["Feret"] * S and b["Major"] == a["Major"] * S
        assert b["Area"] == (a["Area"] * S) * S
        assert b["Circ."] == a["Circ."]
    assert px["ratios"] == mm["ratios"]
    with pytest.raises(ValueError):
        analyze_image(RGB, SAMPLES, settings={"min_area_mm2": 0.1})


def test_자동_임계값_흐름():
    r = analyze_image(RGB, auto=True, mm_per_px=S, settings={"split": True})
    mask, info = segment_auto(RGB)
    seg = separate_objects(mask, "종자", {"split": True}, mm_per_px=S)
    assert np.array_equal(r["labels"], seg["labels"])
    assert r["rows"] == measure_labels(seg["labels"], mm_per_px=S)
    assert r["ratios"] is None and r["colors"] is None and r["category_labels"] is None
    assert r["auto_info"] == info
    assert r["conditions"]["segmentation"]["method"].startswith("자동 임계값")
    # 잡음 없는 영상에서는 배경과 물체가 뚜렷해 표본색 흐름과 같은 물체가 나옵니다.
    by_samples = analyze_image(RGB, SAMPLES, mm_per_px=S, settings={"split": True})
    assert np.array_equal(r["labels"], by_samples["labels"])
    colored = analyze_image(RGB, auto={"method": "triangle"}, settings={"split": True}, with_color=True)
    assert colored["ratios"] is None and colored["colors"] == mean_color(RGB, colored["labels"])
    assert colored["conditions"]["segmentation"]["arguments"] == {"method": "triangle"}


def test_분석_조건은_JSON_으로_쓸_수_있고_쓴_설정을_모두_담는다():
    r = analyze_image(RGB, SAMPLES, mm_per_px=S, recipe="종자", settings={"split": True})
    cond = r["conditions"]
    text = json.dumps(cond, ensure_ascii=False)
    assert json.loads(text) == json.loads(json.dumps(cond, ensure_ascii=False))
    obj = cond["objects"]
    assert (obj["recipe"], obj["split"], obj["fill"], obj["exclude_edges"]) == ("종자", True, True, True)
    # 사용자 결정 D4(2026-12-08): 축척이 있고 최소 면적을 주지 않으면 mm² 기본값을 씁니다. 예전 단언은
    # min_area_px == 50, min_area_mm2 is None 이었습니다. 600 dpi 이므로 px 로 바꾸면 예전과 같은 50 px 입니다.
    assert obj["min_area_px"] is None and obj["mm_per_px"] == S
    assert obj["min_area_mm2"] == 50 * (25.4 / 600) ** 2
    assert obj["min_area_used"] == {"value": 50 * (25.4 / 600) ** 2, "unit": "mm2", "px_equivalent": 50.0,
                                    "source": "기본값(mm²)"}
    assert cond["segmentation"]["samples"] == {
        "배경": [list(BG)], "투명부": [list(GRAIN)], "백색부": [list(CHALK), [230, 228, 210]],
    }
    assert cond["segmentation"]["background"] == ["배경"]
    assert cond["image"] == {"height": SHAPE[0], "width": SHAPE[1]}
    assert set(cond["versions"]) >= {"plantimg", "numpy", "opencv", "scipy", "scikit-image"}
    assert json.dumps(analyze_image(RGB, auto=True)["conditions"], ensure_ascii=False)


def test_자동_임계값_인자에_numpy_배열을_주어도_분석_조건은_JSON_으로_쓸_수_있다():
    # 배경색을 numpy 배열로 주어도 분석조건.json 에 쓸 수 있어야 합니다(SPEC 11장). 기록 값은 준 값 그대로입니다.
    bg = np.array(BG, dtype=np.uint8)
    r = analyze_image(RGB, auto={"background": bg, "method": np.str_("otsu"), "border": np.int64(5)})
    cond = json.loads(json.dumps(r["conditions"], ensure_ascii=False))
    assert cond["segmentation"]["arguments"] == {"background": list(BG), "method": "otsu", "border": 5}
    # 같은 배경을 튜플로 준 것과 계측 결과가 같습니다.
    t = analyze_image(RGB, auto={"background": BG, "method": "otsu", "border": 5})
    assert np.array_equal(r["labels"], t["labels"]) and r["rows"] == t["rows"]
    assert cond["segmentation"]["arguments"] == t["conditions"]["segmentation"]["arguments"]
    # 실수 배열도 그대로의 값으로 남습니다.
    f = analyze_image(RGB, auto={"background": np.array([10.0, 10.0, 12.0])})
    assert json.loads(json.dumps(f["conditions"]))["segmentation"]["arguments"] == {"background": [10.0, 10.0, 12.0]}


def test_같은_입력을_두_번_돌리면_같고_입력_영상은_바뀌지_않는다():
    before = RGB.copy()
    a = analyze_image(RGB, SAMPLES, mm_per_px=S, settings={"split": True})
    b = analyze_image(RGB, SAMPLES, mm_per_px=S, settings={"split": True})
    assert np.array_equal(RGB, before)
    assert a["labels"].tobytes() == b["labels"].tobytes()
    for key in ("rows", "objects", "excluded", "counts", "ratios", "colors", "conditions", "category_names"):
        assert a[key] == b[key], key
    assert set(a["timings_s"]) >= {"classify", "separate_objects", "measure", "total"}


def test_잘못된_인자():
    with pytest.raises(ValueError):
        analyze_image(RGB)                                       # 둘 다 없음
    with pytest.raises(ValueError):
        analyze_image(RGB, SAMPLES, auto=True)                   # 둘 다 줌
    with pytest.raises(ValueError):
        analyze_image(RGB, SAMPLES, recipe="현미")
    with pytest.raises(ValueError):
        analyze_image(RGB, {"background": BG, "투명부": GRAIN})  # 배경 범주 이름이 없음
    r = analyze_image(RGB, {"background": BG, "투명부": GRAIN, "백색부": CHALK}, background="background")
    assert len(r["rows"]) == 3                                   # 쌍은 분리하지 않아 한 물체(종자 기본: 분리 끔)
