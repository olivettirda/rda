"""실제 스캔 대조(Phase 9, 갈래 W)에서 더한 경고 다섯 가지(plantimg/pipeline.py, docs/SPEC.md 5.5).

code 와 뜨는 조건(문턱은 pipeline 의 상수):
- many_small_objects          : 물체가 많고 대부분이 넓이 10번째 물체의 10분의 1보다 작음 → 최소 면적을 올려 보라는 권고.
- large_object                : 종자 레시피에서 물체 하나가 사진 넓이의 20 % 이상이고 1000 mm² 이상(축척 없으면 600 dpi 로 본 px).
- auto_threshold_disagree     : 자동 임계값 Triangle 이 같은 히스토그램의 Otsu 의 1.5배 이상이고 Otsu 물체 픽셀의 5 % 이상을 잃음.
- background_midtone_category : 배경 표본 두 색을 섞은 색이 물체 범주로 감(근거가 없으면 'info', banner '').
- thin_removed_objects        : 까락·지경 제거로 최소 면적 이상이던 조각이 결과에서 사라짐(통째로, 또는 남은 부분이
                                최소 면적에 걸림. 재수정 V2-01).

모든 장면은 이 파일 안에서 만든 합성 장면입니다(사용자 사진이 아닙니다). 기대값의 출처는 각 장면의 만든 방식입니다:
물체 수·넓이는 칠한 도형의 픽셀 수, 지우는 폭은 2N + 1 px, mm 는 축척을 곱한 값입니다.
경고는 결과 값을 바꾸지 않습니다(라벨·rows 가 경고 없는 계산과 같음을 함께 봅니다).

이 파일의 시험은 고치기 전 판(8fc96e5, 새 code 없음)에서 실패하고 고친 뒤 통과합니다(작업 보고에 실행 출력).
"""

import functools
import json

import cv2
import numpy as np
import pytest

from plantimg import pipeline
from plantimg.measure import measure_labels
from plantimg.pipeline import analyze_image, separate_objects
from plantimg.segment import segment_auto
from tests.unit.test_pipeline_warning_text import one_meaning_problems, sentences

S600 = 25.4 / 600
NEW_CODES = ("auto_threshold_disagree", "large_object", "background_midtone_category", "thin_removed_objects",
             "many_small_objects")
GRAIN = (200, 180, 120)
BLACK = (20, 20, 20)
WHITE = (240, 240, 240)
EMBRYO = (122, 130, 160)
TWO_BG = {"배경": [BLACK, WHITE], "배유": GRAIN, "배": EMBRYO}
ONE_BG = {"배경": BLACK, "배유": GRAIN, "배": EMBRYO}
# code 마다 (message 문장 수, advice 문장 수). analyze_image 가 낸 글입니다.
SENTENCES = {
    "many_small_objects": (2, 3),
    "large_object": (2, 3),
    "auto_threshold_disagree": (3, 3),
    "background_midtone_category": (3, (2, 3)),
    "thin_removed_objects": (3, 3),
}


def codes(result):
    return [w["code"] for w in result["warnings"]]


def the(result, code):
    found = [w for w in result["warnings"] if w["code"] == code]
    assert len(found) == 1, (code, codes(result))
    return found[0]


# ---------------------------------------------------------------------------
# 장면(합성)
# ---------------------------------------------------------------------------

def _grid():
    return np.mgrid[:600, :800]


@functools.lru_cache(maxsize=None)
def many_small_scene(n_dots=150):
    """검정 바탕에 반지름 30 px 원 12개(넓이 약 2800 px)와 8 × 8 px 네모 n_dots 개(64 px). 네모는 원의 10분의 1보다 작음."""
    rgb = np.empty((600, 800, 3), np.uint8)
    rgb[...] = BLACK
    yy, xx = _grid()
    for i in range(12):
        cy, cx = 60 + (i // 4) * 120, 80 + (i % 4) * 150
        rgb[(yy - cy) ** 2 + (xx - cx) ** 2 < 30 ** 2] = GRAIN
    for k in range(n_dots):
        y, x = 400 + (k // 30) * 35, 15 + (k % 30) * 26
        rgb[y:y + 8, x:x + 8] = GRAIN
    rgb.setflags(write=False)
    return rgb


@functools.lru_cache(maxsize=None)
def grains_and_dots_scene(n_grains, n_dots):
    """12 × 20 px 낟알(240 px) n_grains 개와 4 × 4 px 점(16 px) n_dots 개. 점은 낟알의 10분의 1보다 작습니다."""
    rgb = np.empty((700, 900, 3), np.uint8)
    rgb[...] = BLACK
    for k in range(n_grains):
        y, x = 10 + (k // 30) * 30, 10 + (k % 30) * 29
        rgb[y:y + 12, x:x + 20] = GRAIN
    for k in range(n_dots):
        y, x = 400 + (k // 40) * 14, 10 + (k % 40) * 21
        rgb[y:y + 4, x:x + 4] = GRAIN
    rgb.setflags(write=False)
    return rgb


@functools.lru_cache(maxsize=None)
def paper_scene(height=600, width=800):
    """검정 바탕(가장자리) 가운데에 회색 종이(사진의 50 %)와 그 위 낟알 다섯. 자동 임계값은 종이를 물체로 봅니다."""
    rgb = np.empty((height, width, 3), np.uint8)
    rgb[...] = BLACK
    h4, w8 = height // 6, width // 8
    rgb[h4:height - h4, w8:width - w8] = (120, 120, 120)
    yy, xx = np.mgrid[:height, :width]
    for i in range(5):
        cx = w8 + (i + 1) * (width - 2 * w8) // 6
        rgb[(yy - height // 2) ** 2 + (xx - cx) ** 2 < 25 ** 2] = (220, 200, 140)
    rgb.setflags(write=False)
    return rgb


@functools.lru_cache(maxsize=None)
def triangle_loss_scene(white_rows=24, noise=8, seed=0):
    """잡음 있는 검정 바탕에 어두운 낟알 20개(밝기 120)와, 아래 가장자리에 흰 띠(밝기 250, 가장자리 제외로 빠짐).

    흰 띠가 있으면 Triangle 임계값이 낟알보다 높게 잡혀 낟알을 모두 잃습니다(Otsu 는 모두 찾음).
    white_rows=0 이면 흰 띠가 없는 보통 사진입니다(Triangle 이 Otsu 보다 낮음)."""
    rng = np.random.default_rng(seed)
    h, w = 400, 600
    rgb = np.clip(20 + rng.normal(0, noise, (h, w, 3)), 0, 255).astype(np.uint8)
    yy, xx = np.mgrid[:h, :w]
    for i in range(20):
        cy, cx = 50 + (i // 5) * 90, 60 + (i % 5) * 110
        m = ((yy - cy) / 14.0) ** 2 + ((xx - cx) / 30.0) ** 2 < 1
        rgb[m] = np.clip(120 + rng.normal(0, noise, (int(m.sum()), 3)), 0, 255).astype(np.uint8)
    if white_rows:
        rgb[h - white_rows:, :] = 250
    rgb.setflags(write=False)
    return rgb


@functools.lru_cache(maxsize=None)
def clean_two_colour_scene():
    """잡음 없는 검정 바탕에 두 색 네모. 두 임계값이 모두 0 가까이여서 Triangle 이 Otsu 의 몇 배여도 같은 픽셀을 찾습니다."""
    rgb = np.empty((200, 300, 3), np.uint8)
    rgb[...] = BLACK
    rgb[40:160, 30:130] = GRAIN
    rgb[40:160, 150:250] = EMBRYO
    rgb.setflags(write=False)
    return rgb


@functools.lru_cache(maxsize=None)
def paper_edge_scene(blur=1.5):
    """검정 천 위에 흰 종이(사진 안쪽), 천과 종이 위에 낟알 셋씩. blur 가 0 이 아니면 가우스 번짐(σ = blur px).

    번지면 천(검정)과 종이(흰색)가 맞닿은 곳의 회색이 '배'(EMBRYO)로 분류되어 종이 둘레에 고리 물체가 생깁니다."""
    rgb = np.empty((300, 400, 3), np.uint8)
    rgb[...] = BLACK
    rgb[60:240, 200:360] = WHITE
    yy, xx = np.mgrid[:300, :400]
    for i in range(3):
        for side in (60, 240):
            rgb[((yy - (90 + i * 60)) / 12.0) ** 2 + ((xx - (side + 40)) / 25.0) ** 2 < 1] = GRAIN
    if blur:
        rgb = cv2.GaussianBlur(rgb, (0, 0), blur)
    rgb.setflags(write=False)
    return rgb


GLARE_GRAIN = (150, 140, 110)
GLARE_SAMPLES = {"배경": [BLACK, WHITE], "낟알": GLARE_GRAIN}


@functools.lru_cache(maxsize=None)
def glare_scene():
    """검정 천 위에 흰 종이(오른쪽)와, 천 위에 윗 가장자리 가까이 흰 반사광(4 × 20 px)이 있는 낟알 여섯. σ 1.5 px 번짐.

    검정과 흰색을 섞은 회색이 '낟알'로 분류되어 종이 둘레에 고리 물체가 생깁니다(두 배경 색 사이에 얇게 낀 물체).
    낟알 둘레에도 검정(천)과 흰색(반사광)이 함께 닿지만, 두 색 사이에 끼는 것은 반사광 둘레의 일부 픽셀뿐입니다."""
    rgb = np.empty((300, 400, 3), np.uint8)
    rgb[...] = BLACK
    rgb[60:240, 260:380] = WHITE
    yy, xx = np.mgrid[:300, :400]
    for i in range(3):
        for j in range(2):
            cy, cx = 70 + i * 80, 50 + j * 100
            rgb[((yy - cy) / 14.0) ** 2 + ((xx - cx) / 30.0) ** 2 < 1] = GLARE_GRAIN
            rgb[cy - 9:cy - 5, cx - 10:cx + 10] = WHITE
    rgb = cv2.GaussianBlur(rgb, (0, 0), 1.5)
    rgb.setflags(write=False)
    return rgb


@functools.lru_cache(maxsize=None)
def stick_scene():
    """검정 바탕에 타원 낟알 넷(반지름 40 × 20 px), 폭 10 px 막대(10 × 70 = 700 px), 9 × 6 px 조각(54 px).

    까락·지경 제거 세기 6(지우는 폭 13 px)이면 막대와 조각이 통째로 사라집니다. 세기 3(7 px)이면 조각만 사라집니다."""
    rgb = np.empty((300, 400, 3), np.uint8)
    rgb[...] = BLACK
    yy, xx = np.mgrid[:300, :400]
    for i in range(4):
        rgb[((yy - 80) / 20.0) ** 2 + ((xx - (60 + i * 90)) / 40.0) ** 2 < 1] = GRAIN
    rgb[200:210, 50:120] = GRAIN
    rgb[200:209, 200:206] = GRAIN
    rgb.setflags(write=False)
    return rgb


def check_new_text(w):
    """새 경고의 글 약속(DESIGN 7장, pipeline 의 BANNER_MAX_CHARS·WARNING_MAX_SENTENCES): test_pipeline_warning_text 와 같은 검사."""
    assert w["code"] in NEW_CODES and w["level"] in pipeline.WARNING_LEVELS
    b = w["banner"]
    if b == "":
        assert w["code"] == "background_midtone_category" and w["level"] == "info", w
    else:
        assert 0 < len(b) <= pipeline.BANNER_MAX_CHARS == 40, (len(b), b)
        assert w["level"] == "warning"
    assert "\n" not in b and "!" not in b and "\uff01" not in b and not b.startswith("주의")
    b.encode("cp949")
    for text in (w["message"], w["advice"]):
        text.encode("cp949")
        assert "!" not in text and sentences(text) <= pipeline.WARNING_MAX_SENTENCES == 3, text
        assert one_meaning_problems(text) == [], text
    n_msg, n_adv = SENTENCES[w["code"]]
    assert sentences(w["message"]) == n_msg, w["message"]
    assert sentences(w["advice"]) in (n_adv if isinstance(n_adv, tuple) else (n_adv,)), w["advice"]
    json.dumps(w["details"], ensure_ascii=False, allow_nan=False)


def check_order_and_conditions(result):
    order = [pipeline.WARNING_ORDER.index(c) for c in codes(result)]
    assert order == sorted(order)
    assert result["conditions"]["warnings"] == [{"code": w["code"], "message": w["message"]}
                                                for w in result["warnings"]]
    assert "warnings" not in result["rows"][0] if result["rows"] else True


# ---------------------------------------------------------------------------
# 순서와 글 약속
# ---------------------------------------------------------------------------

# Phase 9b 에서 더한 code 둘(GrainShape 대조 F5·F3). 자리와 글은 tests/unit/test_pipeline_scan_warnings_9b.py 가 봅니다.
# Phase 10 에서 맨 끝에 더한 code 둘(뺄 물체 후보 알림)도 같이 뺍니다. 자리와 글은 tests/unit/test_pipeline_object_marks.py
# 가 봅니다(docs/DECISIONS.md 2026-12-22 Phase 10).
CODES_9B = ("thin_fragments", "edge_removed_largest", "odd_shape_objects", "short_pieces")


def test_새_code_다섯은_WARNING_ORDER_에_정한_자리에_있고_예전_세_code_의_순서는_그대로다():
    order = pipeline.WARNING_ORDER
    # Phase 9b 에서 둘이 더해졌습니다(그 둘을 빼고 보면 Phase 9 의 순서 그대로입니다).
    assert tuple(c for c in order if c not in CODES_9B) == (
        "no_scale", "auto_threshold_disagree", "large_object", "edge_midtone_category",
        "background_midtone_category", "thin_removed_objects", "many_small_objects", "split_suspect")
    assert tuple(c for c in order if c not in NEW_CODES + CODES_9B) == ("no_scale", "edge_midtone_category",
                                                                      "split_suspect")


# ---------------------------------------------------------------------------
# (1) many_small_objects
# ---------------------------------------------------------------------------

def test_작은_물체가_많으면_최소_면적을_올려_보라고_하고_축척이_없으면_px_로_적는다():
    r = analyze_image(many_small_scene(), auto=True, recipe="종자")             # 축척 없음: 최소 면적 50 px
    w = the(r, "many_small_objects")
    assert w["level"] == "warning" and w["banner"] == "작은 물체가 많습니다: 최소 면적을 올려 보십시오"
    assert w["details"]["n_objects"] == 162 and w["details"]["n_small"] == 150
    assert "물체 162개 가운데 150개(93 %)" in w["message"]
    assert "지금 최소 면적은 50 px입니다." in w["advice"] and "최소 면적을 올려 보십시오." in w["advice"]
    check_new_text(w)
    check_order_and_conditions(r)
    mm = analyze_image(many_small_scene(), auto=True, mm_per_px=S600, recipe="종자")
    assert "지금 최소 면적은 0.08961 mm²(50 px)입니다." in the(mm, "many_small_objects")["advice"]
    leaf = analyze_image(many_small_scene(), auto=True, mm_per_px=S600, recipe="잎")
    assert "many_small_objects" in codes(leaf)                                   # 모든 레시피에서 냅니다


def test_최소_면적을_올리면_뜨지_않고_값은_경고와_상관없다():
    r = analyze_image(many_small_scene(), auto=True, recipe="종자", settings={"min_area_px": 100})
    assert "many_small_objects" not in codes(r) and len(r["rows"]) == 12
    base = analyze_image(many_small_scene(), auto=True, recipe="종자")
    assert "many_small_objects" in codes(base)                       # 같은 사진, 기본 최소 면적에서는 뜸
    seg = separate_objects(segment_auto(many_small_scene())[0], recipe="종자")
    assert np.array_equal(base["labels"], seg["labels"])
    assert base["rows"] == measure_labels(seg["labels"])


@pytest.mark.parametrize("n_grains, n_dots, fires", [
    (12, 120, True),           # 작은 물체 120개(≥ 100), 몫 91 %
    (12, 99, False),           # 작은 물체 99개(< MANY_SMALL_MIN_COUNT)
    (130, 120, False),         # 작은 물체 120개지만 몫 48 %(< MANY_SMALL_SHARE)
    (9, 200, False),           # 기준 넓이(10번째 물체)가 점이라 점은 '작은 물체'가 아님
])
def test_작은_물체의_수와_몫이_모두_문턱을_넘어야_뜬다(n_grains, n_dots, fires):
    r = analyze_image(grains_and_dots_scene(n_grains, n_dots), auto=True, recipe="종자",
                      settings={"min_area_px": 10})
    assert len(r["rows"]) == n_grains + n_dots
    assert ("many_small_objects" in codes(r)) is fires
    assert (pipeline.MANY_SMALL_REF_RANK, pipeline.MANY_SMALL_RATIO, pipeline.MANY_SMALL_MIN_COUNT,
            pipeline.MANY_SMALL_SHARE) == (10, 0.1, 100, 0.5)


# ---------------------------------------------------------------------------
# (2) large_object
# ---------------------------------------------------------------------------

def test_종자_레시피에서_사진의_큰_몫인_물체는_배경을_잘못_잡았을_수_있다고_한다():
    r = analyze_image(paper_scene(), auto=True, mm_per_px=0.1, recipe="종자")    # 종이 240000 px = 2400 mm²
    w = the(r, "large_object")
    assert w["details"]["labels"] == [1] and w["details"]["area_share"] == [pytest.approx(0.5, abs=0.01)]
    assert w["message"] == "번호 1 물체가 사진 넓이의 50 %를 차지합니다. 배경을 물체로 잘못 잡았을 수 있습니다."
    assert w["advice"].startswith("표본색 방법으로 바꿔 배경 표본에 물체 둘레의 종이 한 점을 찍어 보십시오.")
    assert w["banner"] == "큰 물체(사진의 50 %): 배경을 잘못 잡았을 수 있습니다"
    check_new_text(w)
    check_order_and_conditions(r)
    samples = {"배경": BLACK, "종이": (120, 120, 120), "낟알": (220, 200, 140)}
    s = analyze_image(paper_scene(), samples=samples, mm_per_px=0.1, recipe="종자")
    assert the(s, "large_object")["advice"].startswith("배경 표본에 물체 둘레의 종이 색을 찍었는지 확인해 주십시오.")
    check_new_text(the(s, "large_object"))


@pytest.mark.parametrize("recipe", ["잎", "줄기 단면"])
def test_잎과_줄기_단면_레시피에서는_큰_물체를_알리지_않는다(recipe):
    r = analyze_image(paper_scene(), auto=True, mm_per_px=0.1, recipe=recipe)
    assert "large_object" not in codes(r)
    assert recipe not in pipeline.LARGE_OBJECT_RECIPES == ("종자",)


def test_넓이가_10_cm2_보다_작으면_사진의_큰_몫이어도_알리지_않는다():
    # 같은 장면을 600 dpi 로 보면 종이가 약 430 mm² 이고, 축척이 없으면 240000 px(< LARGE_OBJECT_MIN_PX 약 558000 px)입니다.
    assert pipeline.LARGE_OBJECT_MIN_MM2 == 1000.0
    assert pipeline.LARGE_OBJECT_MIN_PX == pytest.approx(1000.0 / S600 ** 2)
    for scale in (S600, None):
        assert "large_object" not in codes(analyze_image(paper_scene(), auto=True, mm_per_px=scale, recipe="종자"))
    # 사진이 크면(종이 700 × 1050 = 735000 px) 축척이 없어도 뜹니다.
    big = analyze_image(paper_scene(1050, 1400), auto=True, recipe="종자")
    assert the(big, "large_object")["details"]["min_area_px"] == pytest.approx(pipeline.LARGE_OBJECT_MIN_PX)


def test_검정_바탕의_낟알_사진에서는_큰_물체를_알리지_않는다():
    assert pipeline.LARGE_OBJECT_SHARE == 0.20
    for scene in (many_small_scene(), stick_scene(), triangle_loss_scene(0)):
        for scale in (0.1, None):
            assert "large_object" not in codes(analyze_image(scene, auto=True, mm_per_px=scale, recipe="종자"))


# ---------------------------------------------------------------------------
# (3) auto_threshold_disagree
# ---------------------------------------------------------------------------

def test_Triangle_이_Otsu_보다_크게_높아_물체를_잃으면_알리고_임계값과_결과는_그대로다():
    rgb = triangle_loss_scene()
    r = analyze_image(rgb, auto={"method": "triangle"}, mm_per_px=0.1, recipe="종자")
    w = the(r, "auto_threshold_disagree")
    d = w["details"]
    assert d["ratio"] >= pipeline.AUTO_DISAGREE_RATIO == 1.5
    assert d["lost_share_of_otsu_objects"] >= pipeline.AUTO_DISAGREE_MIN_LOST == 0.05
    assert d["threshold"] == r["auto_info"]["threshold"]
    assert w["banner"].startswith("Triangle 임계값이 Otsu의 ") and w["banner"].endswith("배: 물체를 놓칠 수 있습니다")
    assert w["advice"] == ("Otsu로 바꿔 분석해 보십시오. QA 그림에서 놓친 물체가 없는지 확인해 주십시오. "
                           "임계값과 결과는 바꾸지 않았습니다.")
    check_new_text(w)
    check_order_and_conditions(r)
    # 임계값·분리 결과·분석 조건 기록은 segment_auto 그대로입니다(Otsu 값은 경고의 details 에만).
    mask, info = segment_auto(rgb, method="triangle")
    assert r["auto_info"] == info
    assert r["conditions"]["segmentation"]["result"] == pipeline._plain(info)
    seg = separate_objects(mask, recipe="종자", mm_per_px=0.1)
    assert np.array_equal(r["labels"], seg["labels"]) and r["rows"] == measure_labels(seg["labels"], mm_per_px=0.1)
    otsu = analyze_image(rgb, auto=True, mm_per_px=0.1, recipe="종자")
    assert "auto_threshold_disagree" not in codes(otsu) and len(otsu["rows"]) == 20 and len(r["rows"]) < 20
    assert d["otsu_threshold"] == pytest.approx(otsu["auto_info"]["threshold"])


def test_보통_사진과_잡음_없는_장면에서는_Triangle_경고가_뜨지_않는다():
    normal = analyze_image(triangle_loss_scene(0), auto={"method": "triangle"}, mm_per_px=0.1, recipe="종자")
    assert "auto_threshold_disagree" not in codes(normal) and len(normal["rows"]) == 20
    # 잡음 없는 두 색 장면: 비는 1.5 를 넘지만 두 방법이 같은 픽셀을 찾습니다(잃은 몫 0).
    from plantimg.segment import auto_threshold_values, segment_auto_detail
    _, _, hist = segment_auto_detail(clean_two_colour_scene(), method="triangle")
    v = auto_threshold_values(hist)
    assert v["triangle"]["threshold"] >= 1.5 * v["otsu"]["threshold"]
    assert v["triangle"]["object_share"] == v["otsu"]["object_share"]
    clean = analyze_image(clean_two_colour_scene(), auto={"method": "triangle"}, recipe="종자")
    assert "auto_threshold_disagree" not in codes(clean)


def test_segment_auto_detail_은_segment_auto_와_같고_두_방법의_임계값을_같은_규칙으로_센다():
    from plantimg.segment import auto_threshold_values, segment_auto_detail
    rgb = triangle_loss_scene()
    for method in ("otsu", "triangle"):
        mask, info = segment_auto(rgb, method=method)
        mask2, info2, hist = segment_auto_detail(rgb, method=method)
        assert np.array_equal(mask, mask2) and info == info2
        v = auto_threshold_values(hist)
        assert v[method]["threshold"] == info["threshold"] and v[method]["threshold_bin"] == info["threshold_bin"]
        assert v[method]["object_share"] == pytest.approx(mask.mean(), abs=1e-12)
    assert segment_auto_detail(rgb, method="manual", value=30.0)[2] is None
    assert auto_threshold_values(None) == {}


# ---------------------------------------------------------------------------
# (4) background_midtone_category
# ---------------------------------------------------------------------------

def test_배경_표본_두_색_사이에_낀_물체가_있으면_주의를_낸다():
    r = analyze_image(paper_edge_scene(), samples=TWO_BG, mm_per_px=0.1, recipe="잎")
    w = the(r, "background_midtone_category")
    assert w["level"] == "warning" and w["banner"] == "배경 두 색 사이의 물체 1개는 배경일 수 있습니다"
    assert w["details"]["to_categories"] == ["배"] and w["details"]["evidence_objects"] == 1
    assert w["message"].startswith("배경 표본 두 색 사이의 중간색이 '배' 범주로 분류됩니다.")
    assert "두 배경 색 사이에 낀 물체가 1개(번호 %d) 있습니다." % w["details"]["evidence_labels"][0] in w["message"]
    # 근거 물체는 종이 둘레의 고리입니다(검정 천과 흰 종이 사이). 천 위·종이 위의 낟알은 근거가 아닙니다.
    ring = w["details"]["evidence_labels"][0]
    obj = r["labels"] == ring
    assert obj[57:64, 200:360].any() and obj[100:200, 197:204].any()
    check_new_text(w)
    check_order_and_conditions(r)


@pytest.mark.parametrize("recipe", ["종자", "잎"])
def test_낟알의_반사광은_두_배경_색_사이의_근거로_세지_않는다(recipe):
    # 실제 스캔(검은 종이 + 흰 여백 표본)에서 처음 규칙(둘레 배경의 두 색이 각각 5 % 이상)은 반사광이 있는 낟알을
    # 근거로 셌습니다. 근거는 물체 픽셀 가운데 두 색 사이에 낀 몫으로 셉니다(pipeline.BG_MIX_BETWEEN_SHARE).
    r = analyze_image(glare_scene(), samples=GLARE_SAMPLES, mm_per_px=0.1, recipe=recipe)
    w = the(r, "background_midtone_category")
    assert w["level"] == "warning" and w["details"]["to_categories"] == ["낟알"]
    assert r["labels"].max() == 7
    ring = int(r["labels"][60, 300])                  # 종이 윗 가장자리의 고리
    assert ring > 0 and w["details"]["evidence_labels"] == [ring] and w["details"]["evidence_objects"] == 1
    for i in range(3):
        for j in range(2):
            grain = int(r["labels"][70 + i * 80, 50 + j * 100])
            assert grain > 0 and grain != ring
    assert w["details"]["between_share"] == pipeline.BG_MIX_BETWEEN_SHARE == 0.5
    assert w["banner"] == "배경 두 색 사이의 물체 1개는 배경일 수 있습니다"
    check_new_text(w)


def test_두_배경_색이_맞닿은_곳이_없으면_알림만이고_배경_표본이_하나면_계산하지_않는다(monkeypatch):
    from plantimg.app.session import notice_kind
    sharp = analyze_image(paper_edge_scene(0), samples=TWO_BG, mm_per_px=0.1, recipe="종자")
    w = the(sharp, "background_midtone_category")
    assert w["level"] == "info" and w["banner"] == "" and w["details"]["evidence_objects"] == 0
    assert notice_kind(w) == "알림"
    assert "이 사진에서는 두 배경 색 사이에 낀 물체가 없습니다." in w["message"]
    check_new_text(w)
    calls = []
    real = pipeline._background_pair_spans_compute
    monkeypatch.setattr(pipeline, "_background_pair_spans_compute", lambda *a: calls.append(1) or real(*a))
    one = analyze_image(paper_edge_scene(), samples=ONE_BG, mm_per_px=0.1, recipe="종자")
    assert "background_midtone_category" not in codes(one) and calls == []
    # 같은 표본으로 두 번째 사진을 처리하면 다시 계산하지 않고, 흐린 테두리 판정의 캐시(크기·적중)는 예전 그대로입니다.
    pipeline._midtone_cache_clear()
    pipeline._BG_PAIR_CACHE.clear()
    analyze_image(paper_edge_scene(), samples=TWO_BG, mm_per_px=0.1, recipe="종자")
    analyze_image(paper_edge_scene(0), samples=TWO_BG, mm_per_px=0.1, recipe="종자")
    assert len(calls) == 1
    info = pipeline._midtone_cache_info()
    assert (info["size"], info["misses"], info["hits"]) == (2, 2, 2)


# ---------------------------------------------------------------------------
# (5) thin_removed_objects
# ---------------------------------------------------------------------------

def test_까락_제거로_최소_면적_이상이던_물체가_사라지면_수와_지우는_폭과_남은_물체_폭을_적는다():
    r = analyze_image(stick_scene(), auto=True, mm_per_px=0.1, recipe="종자", settings={"thin_iterations": 6})
    w = the(r, "thin_removed_objects")
    d = w["details"]
    assert d["lost_objects"] == 2 and d["removed_width_px"] == 13 and d["removed_width_mm"] == pytest.approx(1.3)
    widths = sorted(row["MinFeret"] for row in r["rows"])
    assert d["remaining_objects"] == 4 and d["remaining_minferet_median"] == pytest.approx(float(np.median(widths)))
    # 재수정 V2-01: '통째로' → '결과에서'(남은 부분이 최소 면적에 걸려 빠진 것도 세므로). 이 장면은 둘 다 통째로 사라짐
    assert (d["lost_whole"], d["lost_below_min_area"]) == (2, 0)
    assert w["message"].startswith("까락·지경 제거로 최소 면적 이상이던 조각 2개가 결과에서 사라졌습니다. "
                                   "이 세기는 폭이 13 px(1.30 mm)보다 좁은 부분을 지웁니다. "
                                   "남은 물체 폭(MinFeret)의 중앙값은 ")
    assert w["banner"] == "까락·지경 제거로 물체 2개가 결과에서 사라졌습니다"
    assert r["counts"]["thin_removed_pieces"] == 2                    # 기존 '지운 조각 수'는 그대로
    check_new_text(w)
    check_order_and_conditions(r)
    px = analyze_image(stick_scene(), auto=True, recipe="종자", settings={"thin_iterations": 6})
    assert "이 세기는 폭이 13 px보다 좁은 부분을 지웁니다." in the(px, "thin_removed_objects")["message"]
    # separate_objects 만 부르면 남은 물체 폭 문장 없이 두 문장입니다.
    seg = separate_objects(segment_auto(stick_scene())[0], recipe="종자", settings={"thin_iterations": 6},
                           mm_per_px=0.1)
    (ws,) = [x for x in seg["warnings"] if x["code"] == "thin_removed_objects"]
    assert sentences(ws["message"]) == 2 and ws["details"]["remaining_minferet_median"] is None


def test_최소_면적보다_작은_조각만_사라지거나_까락_제거를_끄면_뜨지_않는다():
    r3 = analyze_image(stick_scene(), auto=True, mm_per_px=0.1, recipe="종자", settings={"thin_iterations": 3})
    assert the(r3, "thin_removed_objects")["details"]["lost_objects"] == 1       # 54 px 조각(≥ 최소 면적 4.5 px)
    big_min = analyze_image(stick_scene(), auto=True, mm_per_px=0.1, recipe="종자",
                            settings={"thin_iterations": 6, "min_area_px": 1000})
    assert "thin_removed_objects" not in codes(big_min) and big_min["counts"]["thin_removed_pieces"] == 2
    off = analyze_image(stick_scene(), auto=True, mm_per_px=0.1, recipe="종자")
    assert "thin_removed_objects" not in codes(off)


def test_구멍_메우기를_켜면_잡티_제거처럼_구멍까지_친_넓이로_판정한다():
    # 7 × 7 네모의 가운데 한 픽셀이 빈 조각: 픽셀 48개, 구멍까지 49개. 최소 면적 49 px, 세기 6 이면 통째로 사라집니다.
    # 구멍 메우기를 켜면 49 px(최소 면적 이상)로 세고, 끄면 48 px(미만)라 세지 않습니다.
    mask = np.zeros((60, 60), bool)
    mask[20:27, 20:27] = True
    mask[23, 23] = False
    for fill, want in ((True, [1]), (False, [])):
        seg = separate_objects(mask, recipe="종자", settings={"thin_iterations": 6, "min_area_px": 49, "fill": fill})
        got = [x["details"]["lost_objects"] for x in seg["warnings"] if x["code"] == "thin_removed_objects"]
        assert got == want, fill
        assert seg["counts"]["thin_removed_pieces"] == 1


@functools.lru_cache(maxsize=None)
def remnant_scene():
    """재수정 V2-01(독립 검증 V2 의 합성 장면): 검정 바탕 360 × 240 에 큰 타원 둘(반지름 60 × 40 px)과 작은 타원
    하나(반지름 30 × 12 px). 원형 세기 11(지우는 폭 23 px)이면 작은 타원은 통째로 지워지지 않고 가운데가 조금 남습니다.
    남은 부분이 최소 면적(800 px)보다 작으면 1) 잡티 제거에서 빠져 결과에서 사라집니다."""
    rgb = np.empty((240, 360, 3), np.uint8)
    rgb[...] = BLACK
    yy, xx = np.mgrid[:240, :360]
    rgb[((yy - 70) / 40.0) ** 2 + ((xx - 90) / 60.0) ** 2 < 1] = GRAIN
    rgb[((yy - 70) / 40.0) ** 2 + ((xx - 260) / 60.0) ** 2 < 1] = GRAIN
    rgb[((yy - 180) / 12.0) ** 2 + ((xx - 180) / 30.0) ** 2 < 1] = GRAIN
    rgb.setflags(write=False)
    return rgb


THIN11 = {"thin_iterations": 11, "thin_kernel": "disk"}


def test_V2_01_까락_제거_뒤_남은_부분이_최소_면적에_걸려_결과에서_사라진_물체도_센다():
    rgb = remnant_scene()
    small = (slice(150, 211), slice(130, 231))              # 작은 타원 둘레
    base = analyze_image(rgb, auto=True, recipe="종자", settings={"min_area_px": 800})
    kept_all = analyze_image(rgb, auto=True, recipe="종자", settings=dict(THIN11, min_area_px=1))
    area = int((base["labels"][small] > 0).sum())
    left = int((kept_all["labels"][small] > 0).sum())
    assert len(base["rows"]) == 3 and area >= 800             # 제거 전에는 최소 면적 이상인 물체 셋
    assert 0 < left < 800                                    # 제거 뒤 남은 부분은 있지만 최소 면적보다 작음
    r = analyze_image(rgb, auto=True, recipe="종자", settings=dict(THIN11, min_area_px=800))
    assert len(r["rows"]) == 2                               # 결과에서 하나가 사라짐
    assert r["counts"]["thin_removed_pieces"] == 0           # 통째로 사라진 조각은 없음(기존 수는 그대로)
    w = the(r, "thin_removed_objects")
    d = w["details"]
    assert (d["lost_objects"], d["lost_whole"], d["lost_below_min_area"]) == (1, 0, 1)
    assert w["message"].startswith("까락·지경 제거로 최소 면적 이상이던 조각 1개가 결과에서 사라졌습니다"
                                   "(남은 부분이 최소 면적보다 작아 빠진 1개 포함). "
                                   "이 세기는 폭이 23 px보다 좁은 부분을 지웁니다. ")
    assert w["banner"] == "까락·지경 제거로 물체 1개가 결과에서 사라졌습니다"
    check_new_text(w)
    check_order_and_conditions(r)
    # 경고는 값을 바꾸지 않습니다(같은 설정의 라벨은 경고와 상관없음)
    assert np.array_equal(r["labels"], analyze_image(rgb, auto=True, recipe="종자",
                                                     settings=dict(THIN11, min_area_px=800))["labels"])
    # 최소 면적이 남은 부분 이하이면 결과에 남으므로 뜨지 않습니다
    low = analyze_image(rgb, auto=True, recipe="종자", settings=dict(THIN11, min_area_px=left))
    assert len(low["rows"]) == 3 and "thin_removed_objects" not in codes(low)


RANDOM_MIN_PX = 120
RANDOM_SETTINGS = {"thin_iterations": 4, "thin_kernel": "disk", "min_area_px": RANDOM_MIN_PX, "split": False,
                   "fill": False, "exclude_edges": False}


@functools.lru_cache(maxsize=None)
def random_thin_case(seed):
    """무작위 타원 30개와 굵기 1~4 px 선 6개(마스크). 분리·구멍 메우기·가장자리 제외를 끄면 결과 물체 = 제거 뒤 조각 가운데
    최소 면적 이상입니다. 그래서 '결과에서 사라진 조각' = 제거 전 최소 면적 이상이던 8-연결 조각 가운데 결과 물체와 한
    픽셀도 겹치지 않는 것입니다. 이 수를 시험 안에서 따로 셉니다. '통째로'는 제거 뒤 픽셀이 하나도 남지 않은 것입니다
    (제거 뒤 마스크는 pipeline 의 제거 함수로 얻고, 세는 것은 이 시험이 합니다).
    돌려주는 값: (separate_objects 결과, 사라진 수, 통째로 사라진 수, 남은 부분이 최소 면적에 걸린 수)."""
    rng = np.random.default_rng(seed)
    mask = np.zeros((220, 320), np.uint8)
    for _ in range(30):
        cv2.ellipse(mask, (int(rng.integers(15, 305)), int(rng.integers(15, 205))),
                    (int(rng.integers(4, 26)), int(rng.integers(3, 12))), float(rng.integers(0, 180)), 0, 360, 1, -1)
    for _ in range(6):
        x, y = int(rng.integers(10, 300)), int(rng.integers(10, 200))
        cv2.line(mask, (x, y), (x + int(rng.integers(-40, 40)), y + int(rng.integers(-40, 40))), 1,
                 int(rng.integers(1, 5)))
    mask = mask > 0
    seg = separate_objects(mask, recipe="종자", settings=RANDOM_SETTINGS)
    n0, cc0 = cv2.connectedComponents(mask.view(np.uint8), connectivity=8)
    area0 = np.bincount(cc0.ravel(), minlength=n0)
    in_result = np.zeros(n0, bool)
    in_result[np.unique(cc0[seg["labels"] > 0])] = True
    thinned, _ = pipeline._remove_thin_by_piece(mask, RANDOM_SETTINGS["thin_iterations"], RANDOM_SETTINGS["thin_kernel"])
    left = np.zeros(n0, bool)
    left[np.unique(cc0[thinned])] = True
    big = area0 >= RANDOM_MIN_PX
    big[0] = False
    lost = big & ~in_result
    return seg, int(lost.sum()), int((lost & ~left).sum()), int((lost & left).sum())


@pytest.mark.parametrize("seed", range(4))
def test_V2_01_사라진_수는_제거_전_조각과_결과_물체를_견준_수와_같다(seed):
    seg, lost, whole, faded = random_thin_case(seed)
    got = [w for w in seg["warnings"] if w["code"] == "thin_removed_objects"]
    if lost:
        (w,) = got
        d = w["details"]
        assert (d["lost_objects"], d["lost_whole"], d["lost_below_min_area"]) == (lost, whole, faded), seed
    else:
        assert got == [], seed


def test_V2_01_무작위_장면에_남은_부분이_최소_면적에_걸린_조각이_있다():
    """위 무작위 시험이 '남은 부분이 최소 면적에 걸린' 경우를 실제로 다루는지 봅니다(장면이 너무 쉬우면 실패)."""
    assert sum(random_thin_case(seed)[3] for seed in range(4)) > 0
    assert sum(random_thin_case(seed)[2] for seed in range(4)) > 0


# ---------------------------------------------------------------------------
# QA 그림의 주의 줄과 화면(인스펙터 주의 목록)
# ---------------------------------------------------------------------------

def _fired_results():
    """새 code 다섯이 모두 한 번씩 나오는 결과들(위 장면)."""
    return [
        analyze_image(many_small_scene(), auto=True, recipe="종자"),
        analyze_image(paper_scene(), auto=True, mm_per_px=0.1, recipe="종자"),
        analyze_image(triangle_loss_scene(), auto={"method": "triangle"}, mm_per_px=0.1, recipe="종자"),
        analyze_image(paper_edge_scene(), samples=TWO_BG, mm_per_px=0.1, recipe="잎"),
        analyze_image(paper_edge_scene(0), samples=TWO_BG, mm_per_px=0.1, recipe="잎"),
        analyze_image(stick_scene(), auto=True, mm_per_px=0.1, recipe="종자", settings={"thin_iterations": 6}),
    ]


def test_새_경고의_banner_는_QA_그림_주의_줄에_나오고_banner_가_빈_알림은_나오지_않는다():
    import importlib.util
    import os
    from plantimg import export
    from plantimg.qa import draw_qa
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    spec = importlib.util.spec_from_file_location("phase3_qa_scan_warnings", os.path.join(root, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    seen = set()
    for res in _fired_results():
        rgb = np.zeros(res["labels"].shape + (3,), np.uint8)
        lines = export._banner_lines(res)                       # 내보내기의 QA 그림이 쓰는 주의 줄
        assert lines == tool.banner_lines(res)                  # tools/phase3_qa 도 같은 줄
        info = {}
        draw_qa(rgb, res["labels"], banner=lines, info=info)
        drawn = [text for kind, text in info["notice_rows"]]
        for w in res["warnings"]:
            if w["code"] not in NEW_CODES:
                continue
            seen.add((w["code"], w["level"]))
            if w["banner"]:
                assert any(w["banner"] in text for text in drawn), (w["banner"], info["notice_rows"])
            else:
                assert not any("배경 두 색" in text for text in drawn)
            assert tool.warning_name(w["code"]) != w["code"]          # 도구 표의 한국어 짧은 이름
    assert {c for c, _ in seen} == set(NEW_CODES)
    assert ("background_midtone_category", "info") in seen and ("background_midtone_category", "warning") in seen


def test_화면_서버의_분석_결과에_새_경고가_주의로_나온다(tmp_path):
    import os
    from plantimg.api import write_image
    from tests.unit.test_app_api import Api, make_app
    folder = os.path.join(str(tmp_path), "스캔 (합성)")
    os.makedirs(folder)
    small = os.path.join(folder, "작은 물체 많음.png")
    write_image(small, np.ascontiguousarray(many_small_scene()))
    tri = os.path.join(folder, "흰 띠.png")
    write_image(tri, np.ascontiguousarray(triangle_loss_scene()))
    api = Api(make_app(tmp_path))
    try:
        a, b = api.open(small, tri)
        api.analyze(a)
        (w,) = [x for x in api.result(a)["warnings"] if x["code"] == "many_small_objects"]
        assert w["kind"] == "주의" and w["banner"] == "작은 물체가 많습니다: 최소 면적을 올려 보십시오"
        assert w["message"] and w["advice"].startswith("지금 최소 면적은 ")
        api.analyze(b, method="triangle")
        (w,) = [x for x in api.result(b)["warnings"] if x["code"] == "auto_threshold_disagree"]
        assert w["kind"] == "주의" and w["details"]["ratio"] >= 1.5
    finally:
        api.session.close()


def test_화면은_결과의_경고를_code_로_거르지_않고_주의_목록에_그린다():
    """정적 확인: 인스펙터의 주의 목록(renderNotices)은 결과의 warnings 를 모두 넣고(축척 칸에 보이는 축척 경고만 뺌),
    경고마다 banner·message·advice 와 kind('주의'·'알림')로 그립니다. 그래서 새 code 도 따로 고치지 않고 나옵니다."""
    import os
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    with open(os.path.join(root, "plantimg", "app", "static", "app.js"), encoding="utf-8") as f:
        js = f.read()
    start = js.index("function currentWarnings()")
    body = js[start:js.index("function renderNotices()", start)]
    assert "(state.result.warnings || []).forEach(push)" in body
    assert "scaleCodes.add('no_scale')" in body
    # pipeline 의 code 가운데 축척 칸에 따로 보이는 no_scale 밖에는 화면이 이름으로 거르지 않습니다.
    assert set(NEW_CODES) <= set(pipeline.WARNING_ORDER)
    for code in pipeline.WARNING_ORDER:
        assert (code in body) is (code == "no_scale"), code
    node = js[js.index("function warningNode("):]
    node = node[:node.index("\n  }\n") + 4]
    assert "w.message" in node and "w.advice" in node and "kind" in node
