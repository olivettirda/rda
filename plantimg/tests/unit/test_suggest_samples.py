"""Phase 11 표본 자동 제안(plantimg.segment.suggest_samples, 규칙 S3, docs/SPEC.md 5.7) 시험. 합성 장면만 씁니다.

재수정 3차(규칙 S2 → S3, docs/DECISIONS.md 재수정 3차 H11): 결과 키에 무리·판·다시 찾기 기록이 더해지고 기록 키에 n_grains 가
더해져 RESULT_KEYS·규칙 이름·기록 dict 의 기대값을 고쳤습니다. 이 파일 장면의 점 자리는 S2 와 같습니다.
재수정 3.1(docs/DECISIONS.md 재수정 3.1 H11-13): 결과 키에 점 없이 빠지는 무리 'lost' 가 더해져 RESULT_KEYS 를 고쳤습니다.

장면은 tests/unit/suggest_scenes.py 에 있습니다(크기 A4 200 dpi 의 절반, 번짐 σ 1 px, 잡음 4). 계획 v2 의 약속:
모든 장면에서 '낟알 점이 낟알 안' 또는 '실패를 알림'이고, 점이 종이·여백·낟알 아닌 물체 위에 놓이는 일은 0 입니다.
"""

import json

import numpy as np
import pytest

from plantimg import pipeline, segment
from plantimg.pipeline import analyze_image
from plantimg.recipes import SAMPLE_DIAMETER, load_recipe
from plantimg.segment import (
    SAMPLE_ORIGIN_SUGGESTED,
    SUGGEST_FAIL_TEXT,
    sample_color,
    suggest_samples,
    suggestion_record,
)
from tests.unit import suggest_scenes as S

RESULT_KEYS = {"ok", "rule", "reason_code", "reason", "points", "n_backgrounds", "start_color", "background_colors",
               "threshold", "threshold_bin", "steps", "grain_color", "n_candidates", "n_similar", "image", "definition",
               "boards", "grain_colors", "clusters", "second_threshold", "dropped", "lost"}


def _lab_de(a, b):
    """ΔE76(시험 안의 독립 계산: 구현의 _suggest_delta 를 쓰지 않고 color_difference 로 셈)."""
    one = np.array([[a]], dtype=np.uint8)
    return float(segment.color_difference(one, tuple(int(v) for v in b))[0, 0])


SCENES = {
    "회색 종이 + 흰 여백, 현미 3알": lambda: S.gray_margin(3),
    "회색 종이 + 흰 여백, 현미 12알": lambda: S.gray_margin(12),
    "회색 종이 + 흰 여백, 현미 20알": lambda: S.gray_margin(20),
    "회색 종이 + 흰 여백, 현미 30알": lambda: S.gray_margin(30),
    "회색 종이 + 흰 여백, 현미 80알": lambda: S.gray_margin(80),
    "백미 + 회색 종이 + 흰 여백": S.gray_margin_whiterice,
    "검정 종이 + 흰 여백": S.black_paper_margin,
    "짙은 종이만": S.dark_paper,
    "흰 종이 + 짙은 덮개 테": S.white_paper_darkframe,
    "네 변 그림자 띠": S.gray_margin_shadowband,
    "낟알보다 큰 비낟알 물체 다섯(자·판·봉투 조각)": S.gray_margin_big_objects,
    "좁게 자른 한 알": S.tight_crop_one_grain,
    "한 색 빈 사진": S.blank,
    "흰 바탕 위 잎": S.leaf_on_white,
    "낟알 한 알 + 색이 제각각인 조각 넷": S.one_grain_mixed_patches,
}
FAILS = {"좁게 자른 한 알": "few_objects", "한 색 빈 사진": "uniform", "흰 바탕 위 잎": "few_objects",
         "낟알 한 알 + 색이 제각각인 조각 넷": "few_similar"}


@pytest.fixture(scope="module")
def results():
    return {name: (make(), suggest_samples(make()["rgb"])) for name, make in SCENES.items()}


@pytest.mark.parametrize("name", list(SCENES))
def test_낟알_점은_낟알_안이거나_실패를_알리고_점이_물체_위에_놓이지_않는다(results, name):
    scene, r = results[name]
    assert S.point_problems(scene, r) == [], (name, r["reason_code"], r["points"])
    assert set(r) == RESULT_KEYS
    json.dumps(r, ensure_ascii=False, allow_nan=False)
    assert r["rule"] == "S3" and r["image"] == {"height": scene["rgb"].shape[0], "width": scene["rgb"].shape[1]}


def test_낟알이_있는_장면에서는_모두_점을_고른다(results):
    got = {name: r["ok"] for name, (scene, r) in results.items()}
    assert {n for n, ok in got.items() if not ok} == set(FAILS), got
    assert {n: results[n][1]["reason_code"] for n in FAILS} == FAILS


@pytest.mark.parametrize("name", [n for n in SCENES if n not in FAILS])
def test_점의_표본색은_스포이트와_같고_낟알_점은_모든_배경색과_T_이상_떨어진다(results, name):
    scene, r = results[name]
    rgb = scene["rgb"]
    # 배경 점의 역할은 찾은 차례 번호(재수정 1차 V11c-P11V-03. 예전 '종이'·'여백')
    assert [p["role"] for p in r["points"]] == ["배경 %d" % (i + 1) for i in range(r["n_backgrounds"])] + ["낟알"]
    for p in r["points"]:
        assert p["rgb"] == [int(v) for v in sample_color(rgb, p["x"], p["y"], diameter=SAMPLE_DIAMETER)]
    grain = r["points"][-1]
    t = r["threshold"]
    assert all(_lab_de(grain["rgb"], c) >= t for c in r["background_colors"])       # 지킴 나
    for p, c in zip(r["points"][:-1], r["background_colors"]):
        assert _lab_de(p["rgb"], c) < t                                                # 배경 점은 제 배경색 쪽
    assert r["background_colors"][0] == r["start_color"]
    assert r["n_candidates"] >= r["n_similar"] >= 3 and len(r["steps"]) >= r["n_backgrounds"]
    assert _lab_de(grain["rgb"], r["grain_color"]) < t                                 # 낟알 점은 G 쪽


def test_닫힌_고리와_테를_메워_기준_물체로_세지_않는다(results):
    """지킴 가: 회색 종이와 흰 여백 사이 중간색 고리, 짙은 덮개 테 안쪽 고리는 메우면 종이만 한 덩어리가 됩니다.
    규칙 S(v1)은 그 덩어리 하나를 기준 물체로 보아 낟알 점을 종이에 놓았습니다. S2 는 메우지 않으므로 고리는 속이 없어
    후보가 되지 못하고, 후보는 그린 낟알 수와 같습니다."""
    for name in ("회색 종이 + 흰 여백, 현미 3알", "회색 종이 + 흰 여백, 현미 12알", "흰 종이 + 짙은 덮개 테",
                 "네 변 그림자 띠"):
        scene, r = results[name]
        assert r["n_candidates"] == scene["n_grains"], (name, r["n_candidates"], scene["n_grains"])


def test_큰_비낟알_물체는_후보가_되어도_낟알_점은_낟알에_놓인다(results):
    scene, r = results["낟알보다 큰 비낟알 물체 다섯(자·판·봉투 조각)"]
    assert r["n_candidates"] > scene["n_grains"]           # 판·봉투 조각도 후보(테두리에 닿지 않은 큰 덩어리)
    g = r["points"][-1]
    assert scene["grains"][g["y"], g["x"]] > 0


def test_후보_색이_제각각이면_실패하고_지킴_라가_없으면_점이_낟알_밖에_놓인다(results, monkeypatch):
    """지킴 라(닮은 후보 3개 이상): 낟알 한 알 사진처럼 후보가 셋 이상이어도 색이 제각각이면 G 는 어느 조각의 색일 수
    있습니다. 지킴을 끄면(몫을 아주 크게) 같은 장면에서 낟알 점이 조각 위에 놓이는 것을 보여, 지킴이 필요함을 확인합니다."""
    scene, r = results["낟알 한 알 + 색이 제각각인 조각 넷"]
    assert r["ok"] is False and r["reason_code"] == "few_similar" and r["points"] == []
    assert r["n_candidates"] == 5 and r["n_similar"] < 3 and r["grain_color"] is not None
    assert r["reason"] == SUGGEST_FAIL_TEXT["few_similar"]
    monkeypatch.setattr(segment, "SUGGEST_SIMILAR_FRACTION", 1e9)
    off = suggest_samples(scene["rgb"])
    g = off["points"][-1]
    assert off["ok"] and scene["grains"][g["y"], g["x"]] == 0 and scene["others"][g["y"], g["x"]]


def test_닮은_후보의_경계는_T_의_절반이다(monkeypatch):
    """회색 종이 장면에서 후보 속 색은 G 에서 T 의 절반보다 훨씬 가깝습니다(낟알이 모두 닮은 후보)."""
    scene = S.gray_margin(12)
    r = suggest_samples(scene["rgb"])
    assert r["n_similar"] == r["n_candidates"] == scene["n_grains"]
    monkeypatch.setattr(segment, "SUGGEST_SIMILAR_FRACTION", 1e-9)
    r0 = suggest_samples(scene["rgb"])
    assert r0["reason_code"] == "few_similar" and r0["n_similar"] < 3     # 남는 것은 G 와 색이 꼭 같은 후보뿐


def test_같은_영상이면_같은_점이고_영상을_바꾸지_않는다():
    scene = S.gray_margin(12)
    rgb = np.array(scene["rgb"])
    before = rgb.copy()
    a = suggest_samples(rgb)
    b = suggest_samples(rgb.copy())
    assert a == b and np.array_equal(rgb, before)
    # 쓰기 막은 영상도 받습니다(장면은 모두 쓰기 막음).
    assert suggest_samples(scene["rgb"]) == a


def test_메모리_자리가_달라도_같은_점을_고른다():
    """cv2 거리 변환은 결과 배열의 메모리 정렬에 따라 소수 여섯째 자리쯤 값이 달라집니다. 깊이가 같은 점이 여럿인 장면에서
    그 차이로 낟알 점이 실행마다 바뀌었던 일을 막았는지 봅니다(사이사이 크기가 다른 배열을 잡아 메모리 자리를 흔듦)."""
    scene = S.black_paper_margin()
    seen = set()
    for n in (1, 7, 13, 64, 101, 333):
        junk = np.zeros(n, np.uint8)
        seen.add(json.dumps(suggest_samples(scene["rgb"]), sort_keys=True))
        del junk
    assert len(seen) == 1


def test_실패는_예외가_아니라_까닭을_돌려준다():
    for rgb, code in ((np.zeros((0, 5, 3), np.uint8), "empty"), (np.full((40, 60, 3), 200, np.uint8), "uniform"),
                      (np.full((1, 1, 3), 7, np.uint8), "uniform")):
        r = suggest_samples(rgb)
        assert r["ok"] is False and r["reason_code"] == code and r["reason"] == SUGGEST_FAIL_TEXT[code]
        assert r["points"] == [] and r["threshold"] is None
    # 두 색만(물체 없음): 둘째 색을 배경으로 더하면 남은 물체가 없음
    two = np.zeros((80, 120, 3), np.uint8)
    two[:, 60:] = 230
    r = suggest_samples(two)
    assert r["ok"] is False and r["reason_code"] == "few_objects" and r["points"] == []
    assert r["n_backgrounds"] == 2 and r["n_candidates"] == 0 and r["threshold"] is None
    for text in SUGGEST_FAIL_TEXT.values():
        assert text.endswith("니다.") and "!" not in text
        text.encode("cp949")


def test_영상_꼴과_배경_수가_틀리면_다른_함수처럼_거절한다():
    with pytest.raises((ValueError, TypeError)):
        suggest_samples(np.zeros((10, 10), np.uint8))
    with pytest.raises((ValueError, TypeError)):
        suggest_samples(np.zeros((10, 10, 3), np.float32))
    for bad in (0, 4, True, 2.0, "2"):
        with pytest.raises(ValueError):
            suggest_samples(np.zeros((10, 10, 3), np.uint8), max_backgrounds=bad)


def test_배경_수를_하나로_묶으면_여백을_더하지_않는다():
    r = suggest_samples(S.gray_margin(12)["rgb"], max_backgrounds=1)
    assert r["n_backgrounds"] == 1 and len(r["steps"]) == 1


def _engine_samples(r):
    return {"배경": [tuple(p["rgb"]) for p in r["points"] if p["category"] == "배경"],
            "낟알": [tuple(p["rgb"]) for p in r["points"] if p["category"] == "낟알"]}


def test_제안_점으로_표본색_분석을_하면_그린_낟알을_모두_한_알씩_잰다():
    """제안은 입력(표본 점)을 고르는 일만 합니다. 분석은 지금의 표본색 분류 그대로이고, 고른 점으로 회색 종이 + 흰 여백
    장면(A4 200 dpi 크기, 기본 최소 면적)을 재면 물체가 그린 낟알과 하나씩 짝지어집니다(자동 Otsu 로는 종이 전체가 물체
    하나가 되는 장면)."""
    scene = S.gray_margin(12, k=1.0)
    r = suggest_samples(scene["rgb"])
    samples = _engine_samples(r)
    mm = 25.4 / 200
    res = analyze_image(scene["rgb"], samples=samples, background=["배경"], recipe="종자", mm_per_px=mm)
    assert len(res["rows"]) == scene["n_grains"]
    hit = set()
    for row in res["rows"]:
        k = int(row["Label"])
        ids = np.unique(scene["grains"][res["labels"] == k])
        ids = ids[ids > 0]
        assert len(ids) == 1, (k, ids)
        hit.add(int(ids[0]))
    assert hit == set(range(1, scene["n_grains"] + 1))
    assert "large_object" not in [w["code"] for w in res["warnings"]]
    auto = analyze_image(scene["rgb"], auto=True, recipe="종자", mm_per_px=mm)
    assert "large_object" in [w["code"] for w in auto["warnings"]]          # 같은 장면, 자동 임계값


def test_해상도가_낮으면_종이와_여백_사이_중간색이_작은_물체로_남고_중간색_알림이_그_번호를_든다():
    """알려진 한계(분류는 그대로): 100 dpi 크기에서는 종이·여백 경계의 번짐 픽셀 일부가 낟알 표본에 더 가까워 1~4 px 물체로
    남습니다(기본 최소 면적 0.0896 mm² = 1.4 px). 낟알은 모두 한 알씩 잡히고, 남은 작은 물체는 모두
    background_midtone_category 알림의 근거 번호입니다(사용자가 [빼기]로 뺄 수 있음)."""
    scene = S.gray_margin(12)
    res = analyze_image(scene["rgb"], samples=_engine_samples(suggest_samples(scene["rgb"])), background=["배경"],
                        recipe="종자", mm_per_px=25.4 / 100)
    on, off = set(), set()
    for row in res["rows"]:
        k = int(row["Label"])
        ids = np.unique(scene["grains"][res["labels"] == k])
        ids = ids[ids > 0]
        assert len(ids) <= 1
        (on if len(ids) else off).add(k)
        if not len(ids):
            assert int((res["labels"] == k).sum()) <= 4
    assert len(on) == scene["n_grains"] and off
    mid = [w for w in res["warnings"] if w["code"] == "background_midtone_category"]
    assert len(mid) == 1 and set(mid[0]["details"]["evidence_labels"]) == off


def test_기록_키는_자동_제안일_때만_만든다():
    r = suggest_samples(S.gray_margin(12)["rgb"])
    rec = suggestion_record(r)
    assert rec == {"origin": SAMPLE_ORIGIN_SUGGESTED, "rule": "S3", "start_color": r["start_color"],
                   "threshold": r["threshold"], "n_backgrounds": 2, "n_grains": 1}
    assert SAMPLE_ORIGIN_SUGGESTED == "자동 제안" and segment.SAMPLE_ORIGIN_USER == "사용자"
    json.dumps(rec, ensure_ascii=False, allow_nan=False)
    with pytest.raises(ValueError):
        suggestion_record(suggest_samples(S.blank()["rgb"]))


def test_새_내장_레시피는_제안_점의_범주와_같다():
    rec = load_recipe("seed_shape_samples")
    assert rec["name"] == "종자 형태(표본색)" and rec["engine_recipe"] == "종자" and rec["with_color"] is False
    assert rec["segmentation"] == {"kind": "samples"} and rec["definition"] == load_recipe("seed_shape")["definition"]
    assert [(c["name"], c["background"]) for c in rec["categories"]] == [(segment.SUGGEST_BACKGROUND, True),
                                                                        (segment.SUGGEST_GRAIN, False)]
    assert rec["settings"] == {} and "points" not in json.dumps(rec["categories"])
    from plantimg.recipes import SUGGEST_RECIPE_ID
    assert SUGGEST_RECIPE_ID == "seed_shape_samples"


def test_문턱은_이미_있는_정의를_그대로_쓴다():
    assert (pipeline.LARGE_OBJECT_SHARE, pipeline.MANY_SMALL_RATIO, pipeline.MANY_SMALL_REF_RANK, SAMPLE_DIAMETER) == \
        (0.20, 0.1, 10, 9)
    assert (segment.SUGGEST_MAX_BACKGROUNDS, segment.SUGGEST_INNER_PX, segment.SUGGEST_MIN_CANDIDATES,
            segment.SUGGEST_MODE_SHIFT, segment.SUGGEST_SIMILAR_FRACTION) == (3, 3, 3, 3, 0.5)
    d = segment.SUGGEST_DEFINITION
    assert "규칙 S3" in d and "구멍을 메우지 않음" in d and "ΔE T 이상" in d
