"""흐린 테두리 경고(edge_midtone_category)의 권고 글이 사실에 맞는지 봅니다(독립 검증 CORE-1, docs/DESIGN.md 7장).

지적(CORE-1): 배경 표본색이 이미 파랑 (40, 80, 200) 인데도 권고가 "다른 색(예: 파랑)으로 바꿔 찍으면 줄어듭니다"
였습니다. 권고를 따른 사진에서 같은 권고가 다시 나오는 셈입니다.

약속(plantimg/pipeline.py 의 BACKDROP_EXAMPLES, _backdrop_check)
- 권고의 '예: 색'은 BACKDROP_EXAMPLES(파랑, 검정, 흰색 순서)의 후보 가운데, (1) 배경 범주의 표본색을 모두 그 색
  하나로 바꾸고 같은 판정(_midtone_spans)을 다시 했을 때 흐린 테두리 경고가 하나도 나오지 않고, (2) 지금 배경
  표본색이 그 색 이름으로 불릴 만하지 않은(_color_name) 첫 후보입니다.
- 그런 후보가 없으면 예를 들지 않습니다. 바꿔도 경고가 나오는 후보가 있으면 그 이름을 적은 문장과 QA 그림에서
  테두리를 확인하라는 문장을 따로 씁니다(한 문장에 한 뜻, 독립 검증 CORE-3. f339e01 판은 '~나오므로,' 로 이은
  한 문장이었습니다).
- 끝 문장 '값은 보정하지 않았습니다.'(사용자 결정 D1)는 그대로입니다. 권고는 두세 문장(WARNING_MAX_SENTENCES 이하)
  입니다. 값(rows, labels, ratios, colors)은 권고와 상관없이 그대로입니다.
- 후보 색의 값은 색 상수 파일 plantimg/colors.py 의 BACKDROP_EXAMPLE_COLORS 에 있고(DESIGN 2.1·8장),
  pipeline.BACKDROP_EXAMPLES 는 같은 값입니다.

기대값의 출처
- 섞은 색이 제삼의 범주로 가는지: tests/acceptance/test_a05_color_known_limits.py 의 mixed_colors_going_to
  (plantimg 를 쓰지 않는 독립 계산. sRGB 값을 그대로 섞는 모형만 봅니다)로 후보마다 걸리는지 확인합니다.
  선형광 모형까지 본 판정은 _midtone_spans(같은 파일의 독립 계산과 0.005 안에서 맞는 것을
  tests/unit/test_pipeline_warnings.py 가 봅니다)로 확인합니다.
- 권고 글자는 이 약속(주 세션에 보고하는 글자)을 그대로 적은 것입니다.
이 파일의 시험 가운데 권고 글과 details['backdrop_check'] 를 보는 것은 고치기 전 판(권고가 언제나 '예: 파랑')에서는
실패합니다.
"""

import json

import cv2
import numpy as np
import pytest

import plantimg.pipeline as pipeline
from plantimg.measure import measure_labels
from plantimg.pipeline import _midtone_spans, analyze_image
from plantimg.ratio import category_ratios, mean_color
from tests.acceptance import synth
from tests.acceptance.test_a05_color_known_limits import mixed_colors_going_to
from tests.unit.test_pipeline_split_suspect import disc_scene

S600 = 25.4 / 600
BLUE = (40, 80, 200)                 # 지적의 배경 표본(파랑)
BODY = (205, 180, 120)               # 배유
MID = tuple(int(round(0.5 * a + 0.5 * b)) for a, b in zip(BLUE, BODY))   # 배 = 둘의 중간색 (122, 130, 160)
DONE = " 값은 보정하지 않았습니다."
# 이 사진의 근거(details[EDGE_EVIDENCE_KEY])가 0 인 경고(level 'info')의 권고(독립 확인 VI-06). backdrop 과 상관없이
# 한 가지입니다. 근거가 있을 때의 세 갈래는 같은 판정(details['backdrop_check'])으로 _midtone_advice 를 불러 봅니다.
# 2026-12-08 독립 확인 VE-02 로 첫 문장('이 사진에서는 따로 확인할 것이 없습니다.')을 단정하지 않는 글로 바꿈.
INFO_ADVICE = ("테두리가 흐린 사진이면 QA 그림에서 테두리에 잡힌 '%s' 픽셀을 확인해 주십시오. "
               "두껍게 낀 '%s' 층은 이 판정의 근거로 세지 않습니다." + DONE)
# 후보 배경색(이름, 표본색). 값은 합성 장면의 배경과 같습니다: 파랑 = tests/unit/test_pipeline_warnings.py 의 BLUE
# (검정 배경 현미를 파란 배경으로 바꾼 장면), 검정 = synth.BLACK_BG_COLORS['배경'](검정 천),
# 흰색 = synth.C02_COLORS['배경'](흰 스캐너 덮개).
CANDIDATES = (("파랑", (40, 80, 200)), ("검정", (20, 20, 22)), ("흰색", (245, 245, 240)))


def blurred_scene(bg, body):
    """세 원 덩어리(지적의 재현과 같은 장면)를 bg 위에 body 로 칠하고 흐리게 한 영상."""
    mask, _ = disc_scene(30, 3, 3, True)
    rgb = np.empty(mask.shape + (3,), np.uint8)
    rgb[...] = bg
    rgb[mask] = body
    return cv2.GaussianBlur(rgb, (0, 0), 1.2)


def midtone_warnings(result):
    return [w for w in result["warnings"] if w["code"] == "edge_midtone_category"]


def srgb_hits(samples, bg="배경"):
    """독립 계산(sRGB 그대로 섞음)으로 배경과 A 사이 중간색이 제삼의 범주 B 로 가는 (A, B) 짝."""
    objects = [n for n in samples if n != bg]
    return {(a, b) for a in objects for b in objects
            if a != b and mixed_colors_going_to(samples, bg, a, b) is not None}


def candidate(name):
    return dict(CANDIDATES)[name]


# ---------------------------------------------------------------------------
# 지적 CORE-1 의 재현: 배경이 이미 파랑
# ---------------------------------------------------------------------------

def test_배경이_이미_파랑이면_권고에_파랑을_예로_들지_않고_확인된_다른_색을_든다():
    samples = {"배경": BLUE, "배유": BODY, "배": MID}
    r = analyze_image(blurred_scene(BLUE, BODY), samples, mm_per_px=S600, settings={"split": True})
    (w,) = midtone_warnings(r)
    assert "파랑" not in w["advice"], w["advice"]
    assert w["advice"] == "배경을 '배'·'배유' 모두와 다른 색(예: 흰색)으로 바꿔 찍으면 줄어듭니다." + DONE
    # 독립 계산: 파랑(지금 배경)·검정 배경에서는 배경-배유 중간색이 '배' 로 가고, 흰색 배경에서는 어디로도 가지 않습니다.
    assert srgb_hits(dict(samples, 배경=candidate("파랑"))) == {("배유", "배")}
    assert srgb_hits(dict(samples, 배경=candidate("검정"))) == {("배유", "배")}
    white = dict(samples, 배경=candidate("흰색"))
    assert srgb_hits(white) == set()
    assert _midtone_spans(white, list(white), ["배경"]) == []           # 선형광 모형까지 보아도 없음
    check = w["details"]["backdrop_check"]
    assert check["example"] == "흰색"
    assert [c["name"] for c in check["candidates"]] == ["파랑", "검정", "흰색"]
    by_name = {c["name"]: c for c in check["candidates"]}
    assert by_name["파랑"]["current_background"] is True               # 지금 배경이 파랑
    assert by_name["파랑"]["warning_categories"] == ["배"]
    assert by_name["검정"]["current_background"] is False and by_name["검정"]["warning_categories"] == ["배"]
    assert by_name["흰색"]["current_background"] is False and by_name["흰색"]["warning_categories"] == []
    assert json.loads(json.dumps(check, ensure_ascii=False)) == check
    # 값은 권고와 상관없이 단계 함수를 손으로 이어 부른 것과 같습니다.
    assert r["rows"] == measure_labels(r["labels"], mm_per_px=S600)
    assert r["ratios"] == category_ratios(r["category_labels"], r["category_names"], r["labels"])


def test_검정_배경_현미는_예전처럼_파랑을_예로_든다():
    # 사용자 결정 D1 의 예(파랑)는 검정 배경 현미에서 확인된 색입니다(독립 계산으로 파랑 배경은 걸리지 않음).
    colors = dict(synth.BLACK_BG_COLORS)
    assert srgb_hits(colors) == {("배유", "배")}
    assert srgb_hits(dict(colors, 배경=candidate("파랑"))) == set()
    scene = synth.scene_grains_black_bg(600)
    r = analyze_image(scene["rgb"], scene["colors"], mm_per_px=S600)
    (w,) = midtone_warnings(r)
    assert w["advice"] == "배경을 '배'·'배유' 모두와 다른 색(예: 파랑)으로 바꿔 찍으면 줄어듭니다." + DONE
    check = w["details"]["backdrop_check"]
    assert check["example"] == "파랑"
    assert {c["name"]: c["current_background"] for c in check["candidates"]} == {
        "파랑": False, "검정": True, "흰색": False}
    assert r["colors"] == mean_color(scene["rgb"], r["labels"])


def test_흔한_배경색이_모두_걸리면_예를_들지_않고_걸리는_색과_확인할_곳을_적는다():
    # C01(어두운 남색 배경): 독립 계산으로 파랑·흰색 배경은 배-배유 중간색이 '배유' 로, 검정 배경은 배경-배유
    # 중간색이 '배' 로 갑니다. 지금 남색 배경은 선형광 모형에서만 '배' 로 갑니다(test_pipeline_warnings.py).
    colors = dict(synth.C01_COLORS)
    assert srgb_hits(dict(colors, 배경=candidate("파랑"))) == {("배", "배유")}
    assert srgb_hits(dict(colors, 배경=candidate("검정"))) == {("배유", "배")}
    assert srgb_hits(dict(colors, 배경=candidate("흰색"))) == {("배", "배유")}
    r = analyze_image(blurred_scene(colors["배경"], colors["배유"]), colors, mm_per_px=S600)
    (w,) = midtone_warnings(r)
    # 이 장면은 이 사진의 근거가 0 이라(level 'info') 권고는 근거 0 의 한 갈래입니다(독립 확인 VI-06). 예를 들 수 없는
    # 갈래의 글은 같은 판정으로 근거가 있을 때의 권고를 불러 봅니다.
    assert (w["level"], w["details"][pipeline.EDGE_EVIDENCE_KEY]) == ("info", 0)
    assert w["advice"] == INFO_ADVICE % ("배", "배")
    check = w["details"]["backdrop_check"]
    assert pipeline._midtone_advice("배", ["배유"], check) == (
        "이 표본색 조합은 파랑·검정·흰색 배경에서도 흐린 테두리 경고가 나옵니다. "
        "QA 그림에서 테두리에 잡힌 '배' 픽셀을 확인해 주십시오." + DONE)
    assert check["example"] is None
    assert {c["name"]: c["warning_categories"] for c in check["candidates"]} == {
        "파랑": ["배유"], "검정": ["배"], "흰색": ["배유"]}


def test_배경이_파랑_계열이면_파랑_후보가_통과해도_예로_들지_않는다():
    # 지금 배경 (4, 23, 194) 는 파랑이지만 후보 파랑 (40, 80, 200) 으로 바꾸면 경고가 없어지는 조합(무작위 탐색으로
    # 찾은 것). '예: 파랑' 은 이미 파랑인 사진에 같은 권고를 되풀이하므로 들지 않습니다.
    samples = {"배경": (4, 23, 194), "배유": (38, 131, 230), "배": (15, 58, 206)}
    assert pipeline._color_name(samples["배경"]) == "파랑"
    # 독립 계산: 지금 배경에서는 배경-배유 중간색이 '배' 로 가고, 후보 파랑에서는 어디로도 가지 않으며,
    # 검정·흰색에서는 배경-배 중간색이 '배유' 로 갑니다.
    assert srgb_hits(samples) == {("배유", "배")}
    assert srgb_hits(dict(samples, 배경=candidate("파랑"))) == set()
    assert srgb_hits(dict(samples, 배경=candidate("검정"))) == {("배", "배유")}
    assert srgb_hits(dict(samples, 배경=candidate("흰색"))) == {("배", "배유")}
    blue = dict(samples, 배경=candidate("파랑"))
    assert _midtone_spans(blue, list(blue), ["배경"]) == []             # 선형광 모형까지 보아도 없음
    r = analyze_image(blurred_scene(samples["배경"], samples["배유"]), samples, mm_per_px=S600)
    (w,) = midtone_warnings(r)
    assert "파랑" not in w["advice"], w["advice"]
    assert w["advice"] == ("이 표본색 조합은 검정·흰색 배경에서도 흐린 테두리 경고가 나옵니다. "
                           "QA 그림에서 테두리에 잡힌 '배' 픽셀을 확인해 주십시오." + DONE)
    check = w["details"]["backdrop_check"]
    assert check["example"] is None
    assert [(c["name"], c["current_background"], c["warning_categories"]) for c in check["candidates"]] == [
        ("파랑", True, []), ("검정", False, ["배유"]), ("흰색", False, ["배유"])]


def test_후보를_확인하지_않았거나_모두_지금_배경의_이름이면_예_없이_배경을_바꾸라고만_적는다():
    # 판정 결과(backdrop)를 손으로 만들어 세 갈래 가운데 마지막 갈래를 봅니다(실제 표본에서는 드묾).
    all_current = {"example": None, "definition": "",
                   "candidates": [{"name": n, "sample": list(c), "current_background": True, "warning_categories": []}
                                  for n, c in CANDIDATES]}
    plain = "배경을 '배'·'배유' 모두와 다른 색으로 바꿔 찍으면 줄어듭니다." + DONE
    assert pipeline._midtone_advice("배", ["배유"], all_current) == plain
    assert pipeline._midtone_advice("배", ["배유"], None) == plain
    assert pipeline._midtone_advice("배", ["배유"], dict(all_current, example="흰색")) == (
        "배경을 '배'·'배유' 모두와 다른 색(예: 흰색)으로 바꿔 찍으면 줄어듭니다." + DONE)


# ---------------------------------------------------------------------------
# 후보 판정의 약속
# ---------------------------------------------------------------------------

def test_후보_색은_자기_이름으로_불리고_흔한_배경색의_이름은_사실에_맞다():
    assert pipeline.BACKDROP_EXAMPLES == CANDIDATES
    # 색 값은 색 상수 파일 하나에만 둡니다(DESIGN 2.1·8장). pipeline 의 이름은 그 값을 가리키는 공개 이름입니다.
    from plantimg import colors
    assert pipeline.BACKDROP_EXAMPLES is colors.BACKDROP_EXAMPLE_COLORS == CANDIDATES
    assert "BACKDROP_EXAMPLES" in pipeline.__all__ and "BACKDROP_EXAMPLE_COLORS" in colors.__all__
    for name, color in CANDIDATES:
        assert pipeline._color_name(color) == name
    assert pipeline._color_name(synth.BLACK_BG_COLORS["배경"]) == "검정"         # 검정 천
    assert pipeline._color_name(synth.C02_COLORS["배경"]) == "흰색"              # 흰 스캐너 덮개
    assert pipeline._color_name(synth.C01_COLORS["배경"]) == "검정"              # 아주 어두운 남색은 검정으로 부릅니다
    assert pipeline._color_name((128, 128, 128)) is None                         # 회색
    assert pipeline._color_name((247, 81, 204)) is None                          # 자홍
    assert pipeline._color_name((58, 132, 52)) is None                           # 녹색


def test_예로_든_색으로_바꾸면_어느_범주에도_경고가_나오지_않는다():
    # 범주가 여럿인 조합(검정 배경 + 배유·배·흰점)에서도 예로 든 색은 모든 범주에서 경고가 없어야 합니다.
    samples = {"배경": synth.BLACK_BG_COLORS["배경"], "배유": synth.BLACK_BG_COLORS["배유"],
               "배": synth.BLACK_BG_COLORS["배"], "흰점": (250, 250, 250)}
    r = analyze_image(blurred_scene(samples["배경"], samples["배유"]), samples, mm_per_px=S600)
    mids = midtone_warnings(r)
    assert len(mids) >= 2
    checks = [w["details"]["backdrop_check"] for w in mids]
    assert all(c == checks[0] for c in checks)                         # 경고마다 같은 판정
    example = checks[0]["example"]
    for w in mids:
        if example is None:
            assert "(예:" not in w["advice"]
        else:
            assert "(예: %s)" % example in w["advice"]
    for c in checks[0]["candidates"]:
        s = dict(samples, 배경=c["sample"])
        got = sorted({x["to"] for x in _midtone_spans(s, list(s), ["배경"])}, key=list(samples).index)
        assert c["warning_categories"] == got


def test_배경_범주가_여럿이면_모두_후보_색으로_바꿔_보고_어느_배경이든_그_이름이면_뺀다():
    # '배경'(파랑)과 '그림자'(검정)가 둘 다 배경 범주이면 파랑·검정은 지금 배경의 이름이라 예로 들지 않습니다.
    samples = {"배경": BLUE, "그림자": synth.BLACK_BG_COLORS["배경"], "배유": BODY, "배": MID}
    r = analyze_image(blurred_scene(BLUE, BODY), samples, mm_per_px=S600, background=("배경", "그림자"))
    mids = midtone_warnings(r)
    assert mids
    check = mids[0]["details"]["backdrop_check"]
    assert {c["name"]: c["current_background"] for c in check["candidates"]} == {
        "파랑": True, "검정": True, "흰색": False}
    assert check["example"] in (None, "흰색")
    for w in mids:
        assert "예: 파랑" not in w["advice"] and "예: 검정" not in w["advice"]


@pytest.mark.parametrize("samples", [
    {"배경": BLUE, "배유": BODY, "배": MID},
    dict(synth.C01_COLORS),
    dict(synth.BLACK_BG_COLORS),
], ids=["파랑배경", "C01", "검정배경"])
def test_권고는_두세_문장이고_cp949_로_쓰이며_느낌표가_없다(samples):
    r = analyze_image(blurred_scene(samples["배경"], samples["배유"]), samples, mm_per_px=S600)
    for w in midtone_warnings(r):
        a = w["advice"]
        a.encode("cp949")
        n = a.count(". ") + 1
        assert "!" not in a and a.endswith(DONE) and a.endswith("."), a
        # 예를 들 수 없는 갈래만 세 문장('경고가 나옵니다.' + '확인해 주십시오.' + DONE), 나머지는 두 문장.
        # 이 사진의 근거가 0 이면(level 'info') 예와 상관없이 세 문장입니다(독립 확인 VI-06).
        three = w["details"]["backdrop_check"]["example"] is None or w["level"] == "info"
        assert n == (3 if three else 2) <= pipeline.WARNING_MAX_SENTENCES, a
        assert "므로," not in a and "나오므로" not in a, a
