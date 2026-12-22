"""Phase 9b(갈래 G2)에서 더하거나 고친 경고(plantimg/pipeline.py, docs/SPEC.md 5.5).

- thin_fragments       : 까락·지경 제거로 한 조각이 갈려, 몸통(가장 큰 부분)의 THIN_FRAGMENT_RATIO 배보다 작은 부분이
                         따로 결과 물체로 남음(GrainShape 대조 F5).
- edge_removed_largest : 가장자리 물체 제외로, 남은 물체 어느 것보다 크고 띠 모양이 아닌 물체가 빠짐(GrainShape 대조 F3).
- thin_removed_objects : 제거하지 않았어도 결과 물체가 아니었을 조각(테두리에 닿은 조각, 다른 조각의 자기 구멍 안 조각)은
                         세지 않음(재확인 R-01). 먼지(넓이가 10번째 조각의 0.1배 미만)도 세지 않음(W(5)).
- background_midtone_category 의 근거 물체는 결과 물체만으로 셈(W(4). 이미 그렇게 세고 있어 고칠 것이 없었고, 그것을
  지키는 시험입니다).

모든 장면은 이 파일 안에서 만든 합성 장면입니다(사용자 사진이 아닙니다). 기대값의 출처는 장면을 만든 방식(칠한 도형의
픽셀 수), 또는 같은 마스크를 까락·지경 제거 없이 분석한 결과(R-01·W(5) 의 '제거하지 않았으면 결과 물체였을 조각')입니다.
경고는 결과 값을 바꾸지 않습니다.

이 파일의 시험은 고치기 전 판(8cd60db)에서 실패하고 고친 뒤 통과합니다(작업 보고에 실행 출력). W(4) 를 지키는 시험만
고치기 전 판에서도 통과합니다(고칠 것이 없었음). 상수는 고치기 전 판에서도 모듈을 읽을 수 있게 시험 안에서 꺼냅니다.
"""

import functools
import json

import cv2
import numpy as np
import pytest
from scipy import ndimage as ndi

from plantimg import pipeline
from plantimg.pipeline import analyze_image, separate_objects
from tests.unit.test_pipeline_warning_text import one_meaning_problems, sentences

GRAIN = (200, 180, 120)
BLACK = (20, 20, 20)
WHITE = (240, 240, 240)
EMBRYO = (122, 130, 160)
TWO_BG = {"배경": [BLACK, WHITE], "배유": GRAIN, "배": EMBRYO}
CODES_9B = ("thin_fragments", "edge_removed_largest")
# code 마다 (message 문장 수, advice 문장 수)
SENTENCES = {"thin_fragments": (2, 3), "edge_removed_largest": (3, 3)}
THIN4 = {"thin_iterations": 4, "thin_kernel": "disk"}


def codes(result):
    return [w["code"] for w in result["warnings"]]


def the(result, code):
    found = [w for w in result["warnings"] if w["code"] == code]
    assert len(found) == 1, (code, codes(result))
    return found[0]


def check_text(w):
    """새 경고의 글 약속(DESIGN 7장, test_pipeline_scan_warnings.check_new_text 와 같은 검사)."""
    assert w["code"] in CODES_9B and w["level"] == "warning"
    b = w["banner"]
    assert 0 < len(b) <= pipeline.BANNER_MAX_CHARS == 40, (len(b), b)
    assert "\n" not in b and "!" not in b and "\uff01" not in b and not b.startswith("주의")
    b.encode("cp949")
    for text in (w["message"], w["advice"]):
        text.encode("cp949")
        assert "!" not in text and sentences(text) <= pipeline.WARNING_MAX_SENTENCES == 3, text
        assert one_meaning_problems(text) == [], text
    n_msg, n_adv = SENTENCES[w["code"]]
    assert sentences(w["message"]) == n_msg, w["message"]
    assert sentences(w["advice"]) == n_adv, w["advice"]
    assert w["advice"].endswith("값은 보정하지 않았습니다.")
    json.dumps(w["details"], ensure_ascii=False, allow_nan=False)


def check_order_and_conditions(result):
    order = [pipeline.WARNING_ORDER.index(c) for c in codes(result)]
    assert order == sorted(order)
    assert result["conditions"]["warnings"] == [{"code": w["code"], "message": w["message"]}
                                                for w in result["warnings"]]
    assert all("warnings" not in row for row in result["rows"])


def grain_mask(rgb):
    return (rgb == np.array(GRAIN, np.uint8)).all(axis=-1)


def piece_area(mask, y, x):
    """mask 의 (y, x) 픽셀이 든 8-연결 조각의 픽셀 수(장면을 만든 방식에서 센 넓이)."""
    _, cc = cv2.connectedComponents(mask.view(np.uint8), connectivity=8)
    return int((cc == cc[y, x]).sum())


# ---------------------------------------------------------------------------
# 순서와 이름
# ---------------------------------------------------------------------------

def test_새_code_둘은_처리_단계_순서의_자리에_있고_도구의_짧은_이름이_있다():
    order = pipeline.WARNING_ORDER
    assert order.index("thin_fragments") == order.index("thin_removed_objects") + 1
    # Phase 10 에서 맨 끝에 둘(odd_shape_objects, short_pieces)이 더해졌습니다. 그 둘을 빼고 보면 Phase 9b 의 순서
    # 그대로입니다(docs/DECISIONS.md 2026-12-22 Phase 10).
    old = tuple(c for c in order if c not in ("odd_shape_objects", "short_pieces"))
    assert old[-1] == "edge_removed_largest" and old.index("split_suspect") == len(old) - 2
    import importlib.util
    import os
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    spec = importlib.util.spec_from_file_location("phase3_qa_9b", os.path.join(root, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    assert tool.warning_name("thin_fragments") == "까락 제거로 잘린 조각"
    assert tool.warning_name("edge_removed_largest") == "가장자리로 빠진 큰 물체"


# ---------------------------------------------------------------------------
# F3 edge_removed_largest
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def awn_edge_scene(n_small=3, big=True):
    """검정 바탕 300 × 400 에 큰 낟알(타원 반지름 70 × 30)과 그 까락(폭 3 px)이 위 테두리까지, 작은 낟알 n_small 개
    (반지름 28 × 12, 테두리에 닿지 않음). 가장자리 제외를 켜면 큰 낟알이 통째로 빠집니다."""
    rgb = np.empty((300, 400, 3), np.uint8)
    rgb[...] = BLACK
    yy, xx = np.mgrid[:300, :400]
    if big:
        rgb[((yy - 150) / 30.0) ** 2 + ((xx - 200) / 70.0) ** 2 < 1] = GRAIN
        rgb[0:150, 199:202] = GRAIN
    for i in range(n_small):
        rgb[((yy - 260) / 12.0) ** 2 + ((xx - (60 + i * 140)) / 28.0) ** 2 < 1] = GRAIN
    rgb.setflags(write=False)
    return rgb


def test_F3_까락이_테두리에_닿아_가장_큰_낟알이_빠지면_알린다():
    rgb = awn_edge_scene()
    r = analyze_image(rgb, auto=True, mm_per_px=0.1, recipe="종자")
    big = piece_area(grain_mask(rgb), 150, 200)
    small = piece_area(grain_mask(rgb), 260, 60)
    assert len(r["rows"]) == 3 and max(row["Area"] for row in r["rows"]) == pytest.approx(small * 0.01)
    w = the(r, "edge_removed_largest")
    d = w["details"]
    assert d["n_removed"] == 1 and d["removed_max_area_px"] == big and d["kept_max_area_px"] == small
    (rem,) = d["removed"]
    assert rem["area_px"] == big and rem["border_contact_px"] == 3 and rem["first_pixel"] == [199, 0]
    _, cc = cv2.connectedComponents(grain_mask(rgb).view(np.uint8), connectivity=8)
    ys, xs = np.nonzero(cc == cc[150, 200])
    assert rem["bbox"] == [int(xs.min()), 0, int(xs.max() - xs.min() + 1), int(ys.max() + 1)]
    assert rem["area_px"] == r["excluded"][0]["area_px"] and r["excluded"][0]["reason"] == "edge"
    assert d["contact_ratio_limit"] == pipeline.EDGE_REMOVED_CONTACT_RATIO == 1.0
    assert w["message"] == ("가장자리 물체 제외로 남은 물체보다 큰 물체 1개가 결과에서 빠졌습니다. "
                            "빠진 가장 큰 물체의 넓이는 %s mm²(%d px)입니다. "
                            "남은 가장 큰 물체의 넓이는 %s mm²(%d px)입니다."
                            % (pipeline._num(big * 0.01), big, pipeline._num(small * 0.01), small))
    assert w["advice"] == ("QA 그림에서 '테두리' 표시가 붙은 물체를 확인해 주십시오. "
                           "낟알의 까락·지경이 사진 테두리에 닿았다면 '가장자리 물체 제외'를 꺼 주십시오. "
                           "값은 보정하지 않았습니다.")
    assert w["banner"] == "가장자리 제외로 남은 물체보다 큰 물체가 빠졌습니다"
    check_text(w)
    check_order_and_conditions(r)
    # 축척이 없으면 px 로만 적습니다
    px = analyze_image(rgb, auto=True, recipe="종자")
    assert "빠진 가장 큰 물체의 넓이는 %d px입니다." % big in the(px, "edge_removed_largest")["message"]
    # 모든 레시피에서 냅니다(가장자리 제외를 켰을 때)
    leaf = analyze_image(rgb, auto=True, mm_per_px=0.1, recipe="잎", settings={"exclude_edges": True})
    assert "edge_removed_largest" in codes(leaf)


def test_F3_남은_물체가_없으면_없다고_적는다():
    r = analyze_image(awn_edge_scene(0), auto=True, mm_per_px=0.1, recipe="종자")
    assert r["rows"] == []
    w = the(r, "edge_removed_largest")
    assert w["details"]["kept_max_area_px"] is None and w["message"].endswith(" 남은 물체가 없습니다.")
    check_text(w)


def _band_scene(kind):
    rgb = np.empty((300, 400, 3), np.uint8)
    rgb[...] = BLACK
    yy, xx = np.mgrid[:300, :400]
    if kind == "band":                       # 위 테두리를 따라 붙은 띠(스캐너 여백 꼴, 20 × 400)
        rgb[0:20, :] = GRAIN
    elif kind == "half":                     # 위 테두리에 긴 축을 따라 반이 잘린 큰 낟알
        rgb[(yy / 30.0) ** 2 + ((xx - 200) / 70.0) ** 2 < 1] = GRAIN
    elif kind == "corner":                   # 모서리를 덮은 넓은 삼각형(종이 모서리 꼴)
        rgb[yy + xx < 120] = GRAIN
    for i in range(3):
        rgb[((yy - 200) / 8.0) ** 2 + ((xx - (60 + i * 140)) / 20.0) ** 2 < 1] = GRAIN
    return rgb


@pytest.mark.parametrize("kind", ["band", "half", "corner"])
def test_F3_테두리를_따라_길게_닿은_띠_모양은_남은_물체보다_커도_알리지_않는다(kind):
    rgb = _band_scene(kind)
    r = analyze_image(rgb, auto=True, mm_per_px=0.1, recipe="종자")
    (ex,) = r["excluded"]
    assert ex["reason"] == "edge" and ex["area_px"] > max(o["area_px"] for o in r["objects"])
    assert "edge_removed_largest" not in codes(r)


@functools.lru_cache(maxsize=None)
def frame_scene(kind="closed"):
    """사진을 두른 틀(폭 30 px, 테두리에서 12 px 안쪽)과 그 안의 낟알 셋. 까락·지경 제거로 스캐너 여백 틀의 테두리 쪽이
    깎인 꼴입니다(테두리 위 픽셀이 적어 띠 모양 판정을 빠져나감). 배경색은 테두리 10 px 띠에서 추정하므로 틀을 그 띠
    밖에 둡니다.
    closed: 사진 왼쪽 3/4 쯤을 두른 닫힌 틀이 아래쪽 혀(폭 20 px)로만 테두리에 닿음(자기 구멍 안에 낟알. 경계 상자가
            사진 너비를 다 덮지 않으므로 '틀 모양 (가)' 만으로 거름).
    open  : 위·왼쪽 두 변만 두른 ㄱ 자 틀이 오른쪽·아래쪽 끝(각 30 px)으로만 테두리에 닿음(구멍 없음. 경계 상자가 사진
            거의 전체라 '틀 모양 (나)' 로 거름)."""
    rgb = np.empty((300, 400, 3), np.uint8)
    rgb[...] = BLACK
    yy, xx = np.mgrid[:300, :400]
    if kind == "closed":
        rgb[12:250, 12:300] = GRAIN
        rgb[42:220, 42:270] = BLACK
        rgb[250:300, 150:170] = GRAIN
        centers = [(130, 100), (130, 160), (130, 220)]
    else:
        rgb[12:42, 12:400] = GRAIN
        rgb[12:300, 12:42] = GRAIN
        centers = [(150, 100), (150, 200), (150, 300)]
    for cy, cx in centers:
        rgb[((yy - cy) / 12.0) ** 2 + ((xx - cx) / 28.0) ** 2 < 1] = GRAIN
    rgb.setflags(write=False)
    return rgb


@pytest.mark.parametrize("kind", ["closed", "open"])
@pytest.mark.parametrize("fill", [True, False])
def test_F3_결과_물체를_둘러싼_틀_모양은_테두리에_조금만_닿아도_알리지_않는다(kind, fill):
    rgb = frame_scene(kind)
    r = analyze_image(rgb, auto=True, mm_per_px=0.1, recipe="종자", settings={"fill": fill})
    (ex,) = r["excluded"]
    assert len(r["rows"]) == 3 and ex["reason"] == "edge"
    contact = 20 if kind == "closed" else 60
    lab = cv2.connectedComponents(grain_mask(rgb).astype(np.uint8), connectivity=8)[1]
    frame = lab == lab[20, 20]
    assert int(frame[0].sum() + frame[-1].sum() + frame[:, 0].sum() + frame[:, -1].sum()) == contact
    assert contact <= pipeline.EDGE_REMOVED_CONTACT_RATIO * ex["area_px"] ** 0.5        # 띠 모양 판정만으로는 못 거름
    x, y, w, h = ex["bbox"]
    spans = w >= pipeline.EDGE_REMOVED_SPAN_RATIO * 400 and h >= pipeline.EDGE_REMOVED_SPAN_RATIO * 300
    assert spans == (kind == "open")
    assert "edge_removed_largest" not in codes(r)
    # 틀 안에 결과 물체가 없으면(낟알이 최소 면적 미만) 틀이 가장 큰 물체로 빠진 것을 알립니다
    empty = analyze_image(rgb, auto=True, mm_per_px=0.1, recipe="종자", settings={"fill": fill, "min_area_mm2": 20})
    assert empty["rows"] == [] and "edge_removed_largest" in codes(empty)


def test_F3_사진_너비만_걸친_낟알은_틀이_아니므로_알린다():
    """양쪽 까락이 왼쪽·오른쪽 테두리에 닿아 사진 너비를 다 걸친 낟알(높이는 일부). 너비와 높이를 함께 덮지 않으므로 틀이 아닙니다."""
    rgb = np.empty((300, 400, 3), np.uint8)
    rgb[...] = BLACK
    yy, xx = np.mgrid[:300, :400]
    rgb[((yy - 150) / 30.0) ** 2 + ((xx - 200) / 70.0) ** 2 < 1] = GRAIN
    rgb[149:152, 0:400] = GRAIN
    for i in range(3):
        rgb[((yy - 260) / 12.0) ** 2 + ((xx - (60 + i * 140)) / 28.0) ** 2 < 1] = GRAIN
    r = analyze_image(rgb, auto=True, mm_per_px=0.1, recipe="종자")
    w = the(r, "edge_removed_largest")
    (rem,) = w["details"]["removed"]
    assert rem["bbox"][2] == 400 and rem["bbox"][3] < pipeline.EDGE_REMOVED_SPAN_RATIO * 300
    assert rem["border_contact_px"] == 6


def test_F3_가장자리_제외를_끄거나_빠진_물체가_작거나_최소_면적_미만이면_알리지_않는다():
    rgb = awn_edge_scene()
    off = analyze_image(rgb, auto=True, mm_per_px=0.1, recipe="종자", settings={"exclude_edges": False})
    assert len(off["rows"]) == 4 and "edge_removed_largest" not in codes(off)
    # 테두리에 닿은 것이 작은 낟알 쪽(큰 낟알은 안쪽)이면 알리지 않습니다
    flip = np.ascontiguousarray(awn_edge_scene(3, False)).copy()
    yy, xx = np.mgrid[:300, :400]
    flip[((yy - 150) / 30.0) ** 2 + ((xx - 200) / 70.0) ** 2 < 1] = GRAIN
    flip[250:300, 59:62] = GRAIN                         # 작은 낟알 하나의 꼬리가 아래 테두리에 닿음
    small_edge = analyze_image(flip, auto=True, mm_per_px=0.1, recipe="종자")
    assert len(small_edge["excluded"]) == 1 and "edge_removed_largest" not in codes(small_edge)
    # 최소 면적이 빠진 낟알보다 크면(결과 물체가 될 수 없었음) 알리지 않습니다
    big = piece_area(grain_mask(rgb), 150, 200)
    high = analyze_image(awn_edge_scene(0), auto=True, recipe="종자", settings={"min_area_px": big + 1})
    assert high["rows"] == [] and "edge_removed_largest" not in codes(high)


def test_F3_경고는_결과를_바꾸지_않는다():
    rgb = awn_edge_scene()
    r = analyze_image(rgb, auto=True, mm_per_px=0.1, recipe="종자")
    seg = separate_objects(grain_mask(rgb), recipe="종자", mm_per_px=0.1)
    assert np.array_equal(r["labels"], seg["labels"]) and seg["excluded"] == r["excluded"]
    assert [w["code"] for w in seg["warnings"]] == ["edge_removed_largest"]
    assert set(r["excluded"][0]) == {"reason", "area_px", "area_mm2", "bbox", "centroid", "first_pixel",
                                     "touches_edge", "split"}                       # 뺀 물체 기록의 키는 그대로


# ---------------------------------------------------------------------------
# F5 thin_fragments
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def pedicel_scene(blob_at_edge=False, equal_pair=False, n_grains=3):
    """검정 바탕 300 × 700 에 낟알 n_grains 개(반지름 70 × 30). 첫 낟알 오른쪽 끝에 폭 4 px 의 목(길이 14 px)으로
    작은 덩이(반지름 16 × 10, 지경 마디 꼴)가 붙어 있습니다. 원형 세기 4(지우는 폭 9 px)면 목이 끊겨 덩이가 따로 남습니다.
    equal_pair 면 아래에 같은 크기 두 알이 폭 3 px 까락으로만 이어진 것을 더합니다(갈리는 것이 바라는 동작).
    blob_at_edge 면 첫 낟알과 덩이를 왼쪽 테두리 쪽으로 옮겨 덩이가 테두리에 닿게 합니다(덩이를 낟알 왼쪽에 붙임)."""
    rgb = np.empty((300, 700, 3), np.uint8)
    rgb[...] = BLACK
    yy, xx = np.mgrid[:300, :700]
    for i in range(n_grains):
        cx, cy = 90 + i * 220, 110
        if i == 0 and blob_at_edge:
            cx = 110
        rgb[((yy - cy) / 30.0) ** 2 + ((xx - cx) / 70.0) ** 2 < 1] = GRAIN
        if i == 0:
            if blob_at_edge:
                rgb[cy - 2:cy + 2, cx - 82:cx - 68] = GRAIN
                rgb[((yy - cy) / 10.0) ** 2 + ((xx - (cx - 82 - 14)) / 16.0) ** 2 < 1] = GRAIN
            else:
                rgb[cy - 2:cy + 2, cx + 68:cx + 82] = GRAIN
                rgb[((yy - cy) / 10.0) ** 2 + ((xx - (cx + 82 + 14)) / 16.0) ** 2 < 1] = GRAIN
    if equal_pair:
        for cx in (120, 330):
            rgb[((yy - 230) / 30.0) ** 2 + ((xx - cx) / 70.0) ** 2 < 1] = GRAIN
        rgb[229:232, 185:265] = GRAIN
    rgb.setflags(write=False)
    return rgb


def test_F5_까락_제거로_잘려_나온_조각이_따로_물체로_남으면_번호와_함께_알린다():
    rgb = pedicel_scene()
    base = analyze_image(rgb, auto=True, mm_per_px=0.1, recipe="종자")
    assert len(base["rows"]) == 3 and "thin_fragments" not in codes(base)          # 제거를 끄면 뜨지 않음
    r = analyze_image(rgb, auto=True, mm_per_px=0.1, recipe="종자", settings=THIN4)
    assert len(r["rows"]) == 4                                                       # 덩이가 따로 물체가 됨
    w = the(r, "thin_fragments")
    d = w["details"]
    # 번호는 래스터 순서: 낟알 셋(윗줄 y = 81)이 1~3, 덩이(윗줄 y = 101)가 4
    assert d["labels"] == [4] and d["n_fragments"] == 1 and d["n_cut_objects"] == 1
    assert d["fragment_area_px"] == [r["objects"][3]["area_px"]]
    assert d["body_area_px"] == [r["objects"][0]["area_px"]]                       # 몸통은 구멍 없는 낟알
    assert d["fragment_area_px"][0] < pipeline.THIN_FRAGMENT_RATIO * d["body_area_px"][0]
    assert d["ratio_limit"] == pipeline.THIN_FRAGMENT_RATIO == 0.5
    assert (d["removed_width_px"], d["removed_width_mm"]) == (9, pytest.approx(0.9))
    assert w["message"] == ("까락·지경 제거로 물체 1개에서 잘려 나온 조각 1개(번호 4)가 따로 물체로 남았습니다. "
                            "이 세기는 폭이 9 px(0.90 mm)보다 좁은 부분을 지웁니다.")
    assert w["advice"] == ("QA 그림에서 그 번호의 물체를 확인해 주십시오. "
                           "낟알이 아닌 조각(지경·까락 끝이나 비닐 조각)이면 화면에서 그 번호를 빼 주십시오. "
                           "값은 보정하지 않았습니다.")
    assert w["banner"] == "까락·지경 제거로 잘린 조각 1개가 따로 남았습니다"
    assert "thin_removed_objects" not in codes(r)            # 사라진 것이 아니라 남은 것(두 경고의 글이 다름)
    check_text(w)
    check_order_and_conditions(r)
    # 분리를 켜도 같습니다(덩이는 분리로 생긴 물체가 아님)
    split = analyze_image(rgb, auto=True, mm_per_px=0.1, recipe="종자", settings=dict(THIN4, split=True))
    assert the(split, "thin_fragments")["details"]["labels"] == [4]


def test_F5_비슷한_크기의_두_알이_까락으로_갈리거나_조각이_결과에_남지_않으면_알리지_않는다():
    pair = analyze_image(pedicel_scene(equal_pair=True, n_grains=0), auto=True, mm_per_px=0.1, recipe="종자",
                         settings=THIN4)
    assert len(pair["rows"]) == 2 and "thin_fragments" not in codes(pair)
    # 덩이가 최소 면적보다 작으면(잡티로 빠짐) 뜨지 않습니다
    blob = analyze_image(pedicel_scene(), auto=True, mm_per_px=0.1, recipe="종자", settings=THIN4)
    blob_px = the(blob, "thin_fragments")["details"]["fragment_area_px"][0]
    high = analyze_image(pedicel_scene(), auto=True, recipe="종자", settings=dict(THIN4, min_area_px=blob_px + 1))
    assert len(high["rows"]) == 3 and "thin_fragments" not in codes(high)
    # 덩이가 테두리에 닿아 가장자리 제외로 빠지면 뜨지 않습니다
    edge = analyze_image(pedicel_scene(blob_at_edge=True), auto=True, mm_per_px=0.1, recipe="종자", settings=THIN4)
    assert len(edge["rows"]) == 3 and "thin_fragments" not in codes(edge)
    assert [e["reason"] for e in edge["excluded"]] == ["edge"]


def test_F5_잘린_조각이_여럿이면_모두_센다():
    rgb = np.ascontiguousarray(pedicel_scene()).copy()
    yy, xx = np.mgrid[:300, :700]
    cx, cy = 530, 110                                         # 셋째 낟알의 오른쪽 끝에도 같은 덩이
    rgb[cy - 2:cy + 2, cx + 68:cx + 82] = GRAIN
    rgb[((yy - cy) / 10.0) ** 2 + ((xx - (cx + 82 + 14)) / 16.0) ** 2 < 1] = GRAIN
    r = analyze_image(rgb, auto=True, mm_per_px=0.1, recipe="종자", settings=THIN4)
    d = the(r, "thin_fragments")["details"]
    assert d["n_fragments"] == 2 and d["n_cut_objects"] == 2 and len(r["rows"]) == 5
    assert "물체 2개에서 잘려 나온 조각 2개(번호 %d, %d)" % tuple(d["labels"]) in the(r, "thin_fragments")["message"]


# ---------------------------------------------------------------------------
# R-01: 제거하지 않았어도 결과 물체가 아니었을 조각은 세지 않음
# ---------------------------------------------------------------------------

def edge_band_scene(bumps=True, stick=False):
    """재확인 R-01 의 재현 장면: 위 테두리의 3 px 띠(넓이 1200 px)와 띠에 붙은 14 × 14 혹 셋, 안쪽 낟알 셋.
    stick 이면 안쪽에 폭 6 px 막대(6 × 80 = 480 px)를 더합니다(제거로 사라지는 결과 물체)."""
    H, W = 300, 400
    yy, xx = np.mgrid[:H, :W]
    rgb = np.full((H, W, 3), 20, np.uint8)
    for cy, cx in ((120, 100), (120, 300), (220, 200)):
        rgb[((yy - cy) / 25.0) ** 2 + ((xx - cx) / 50.0) ** 2 < 1] = GRAIN
    rgb[0:3, :] = GRAIN
    if bumps:
        for x0 in (60, 190, 320):
            rgb[0:14, x0:x0 + 14] = GRAIN
    if stick:
        rgb[270:276, 40:120] = GRAIN
    return rgb


@pytest.mark.parametrize("bumps", [True, False])
def test_R01_가장자리_제외로_어차피_빠질_띠는_기본_설정에서_세지_않는다(bumps):
    rgb = edge_band_scene(bumps)
    settings = {"min_area_px": 223, "thin_iterations": 4, "thin_kernel": "disk"}
    r = analyze_image(rgb, auto=True, settings=settings)                         # 종자 기본: 구멍 메우기·가장자리 제외 켬
    plain = analyze_image(rgb, auto=True, settings={"min_area_px": 223})
    assert len(r["rows"]) == len(plain["rows"]) == 3                              # 결과에서 사라진 물체 없음
    assert "thin_removed_objects" not in codes(r)
    off = analyze_image(rgb, auto=True, settings=dict(settings, exclude_edges=False))
    assert len(off["rows"]) == 3 and the(off, "thin_removed_objects")["details"]["lost_objects"] == 1
    # 다른 까닭으로 경고가 뜨면 뺀 수를 details 에 남깁니다
    both = analyze_image(edge_band_scene(bumps, stick=True), auto=True, settings=settings)
    d = the(both, "thin_removed_objects")["details"]
    assert (d["lost_objects"], d["not_result_edge"], d["not_result_in_hole"]) == (1, 1, 0)


def ring_scene(touch_edge=False, stick=False):
    """재확인 R-01 의 재현 장면: 고리(바깥 반지름 120 × 80, 안 95 × 60)의 구멍 안에 3 × 140 px 가는 조각(420 px).
    touch_edge 면 고리를 왼쪽 테두리에 닿게 옮깁니다. stick 이면 고리 밖에 6 × 80 막대를 더합니다."""
    H, W = 260, 420
    yy, xx = np.mgrid[:H, :W]
    cx = 115 if touch_edge else 180
    rgb = np.full((H, W, 3), 20, np.uint8)
    rgb[(((yy - 130) / 80.0) ** 2 + ((xx - cx) / 120.0) ** 2 < 1)
        & (((yy - 130) / 60.0) ** 2 + ((xx - cx) / 95.0) ** 2 >= 1)] = GRAIN
    rgb[129:132, cx - 70:cx + 70] = GRAIN
    if stick:
        rgb[20:26, 320:400] = GRAIN
    return rgb


def test_R01_구멍_메우기로_어차피_흡수될_구멍_안_조각은_세지_않는다():
    settings = {"min_area_px": 223, "thin_iterations": 4, "thin_kernel": "disk"}
    fill = analyze_image(ring_scene(), auto=True, settings=settings)
    assert len(fill["rows"]) == 1 and "thin_removed_objects" not in codes(fill)
    nofill = analyze_image(ring_scene(), auto=True, settings=dict(settings, fill=False))
    assert len(nofill["rows"]) == 1 and the(nofill, "thin_removed_objects")["details"]["lost_objects"] == 1
    both = analyze_image(ring_scene(stick=True), auto=True, settings=settings)
    d = the(both, "thin_removed_objects")["details"]
    assert (d["lost_objects"], d["not_result_edge"], d["not_result_in_hole"]) == (1, 0, 1)


def test_R01_가장자리_제외로_풀려나는_구멍_안_조각은_결과_물체였으므로_센다():
    """테두리에 닿은 고리는 가장자리 제외를 켜면 안쪽 물체를 흡수하지 않고 풀어 줍니다(3) 의 예외). 그래서 제거하지 않은
    분석에서는 안쪽 조각이 결과 물체이고, 제거로 사라지면 셉니다."""
    rgb = ring_scene(touch_edge=True)
    plain = analyze_image(rgb, auto=True, settings={"min_area_px": 223})
    assert len(plain["rows"]) == 1 and plain["counts"]["released_kept"] == 1
    r = analyze_image(rgb, auto=True, settings={"min_area_px": 223, "thin_iterations": 4, "thin_kernel": "disk"})
    assert r["rows"] == []
    d = the(r, "thin_removed_objects")["details"]
    assert (d["lost_objects"], d["not_result_edge"], d["not_result_in_hole"]) == (1, 0, 0)


def _random_mask(seed):
    """고리(안에 조각), 막대(일부는 테두리에 닿음), 낟알(타원), 가는 먼지를 섞은 무작위 마스크."""
    rng = np.random.default_rng(seed)
    H, W = int(rng.integers(180, 260)), int(rng.integers(260, 360))
    m = np.zeros((H, W), np.uint8)
    for _ in range(int(rng.integers(8, 16))):
        cv2.ellipse(m, (int(rng.integers(0, W)), int(rng.integers(0, H))),
                    (int(rng.integers(8, 30)), int(rng.integers(5, 14))), float(rng.integers(0, 180)), 0, 360, 1, -1)
    for _ in range(int(rng.integers(1, 4))):
        cx, cy = int(rng.integers(30, W - 30)), int(rng.integers(30, H - 30))
        a, b = int(rng.integers(30, 60)), int(rng.integers(22, 40))
        cv2.ellipse(m, (cx, cy), (a, b), 0, 0, 360, 1, int(rng.integers(5, 10)))
        cv2.line(m, (cx - a // 2, cy), (cx + a // 2, cy), 1, int(rng.integers(1, 6)))
    for _ in range(int(rng.integers(3, 8))):
        x, y = int(rng.integers(0, W)), int(rng.integers(0, H))
        cv2.line(m, (x, y), (x + int(rng.integers(-60, 60)), y + int(rng.integers(-60, 60))), 1,
                 int(rng.integers(2, 9)))
    for _ in range(int(rng.integers(0, 30))):
        x, y = int(rng.integers(0, W - 20)), int(rng.integers(0, H - 3))
        m[y:y + 2, x:x + int(rng.integers(10, 20))] = 1
    return m > 0


def _survives_specks(part, settings):
    """1) 잡티 제거를 따로 구현: 픽셀 수가 최소 면적 이상이거나, 구멍 메우기를 켰으면 scipy 로 구멍을 메운 넓이가 이상."""
    thr = settings["min_area_px"]
    if int(part.sum()) >= thr:
        return True
    return bool(settings["fill"]) and int(ndi.binary_fill_holes(part).sum()) >= thr


def _expected_lost(mask, settings):
    """정의를 따로 셉니다: 제거하지 않은 분석의 결과 물체(분리 끔이면 물체 하나 = 제거 전 조각 하나) 가운데, 제거 뒤 그
    조각에 픽셀이 하나도 남지 않았거나(통째로) 남은 8-연결 부분이 모두 잡티 제거에서 빠지는(남은 부분이 최소 면적에
    걸림) 것. 먼지: 제거하지 않은 분석의 결과 물체가 10개 이상이면 넓이가 10번째의 0.1배보다 작은 것.
    가장자리 제외·구멍 흡수(R-01)는 제거하지 않은 분석의 결과로만 봅니다(pipeline 의 R-01 판정을 쓰지 않음)."""
    plain = separate_objects(mask, recipe="종자", settings=dict(settings, thin_iterations=0))
    thin = separate_objects(mask, recipe="종자", settings=settings)
    thinned, _ = pipeline._remove_thin_by_piece(mask, settings["thin_iterations"], settings["thin_kernel"])
    n0, cc0 = cv2.connectedComponents(mask.view(np.uint8), connectivity=8)
    lab0 = plain["labels"]
    n_obj = int(lab0.max())
    area0 = np.bincount(lab0.ravel(), minlength=n_obj + 1)
    ref = np.sort(area0[1:])[::-1][9] if n_obj >= 10 else None
    whole = faded = dust = 0
    for k in range(1, n_obj + 1):
        ys, xs = np.nonzero(lab0 == k)
        first = np.lexsort((xs, ys))[0]
        piece = cc0 == cc0[ys[first], xs[first]]
        rem = thinned & piece
        if rem.any():
            parts, n_parts = ndi.label(rem, structure=np.ones((3, 3), bool))
            if any(_survives_specks(parts == j, settings) for j in range(1, n_parts + 1)):
                continue
        if ref is not None and area0[k] < ref * 0.1:
            dust += 1
        elif rem.any():
            faded += 1
        else:
            whole += 1
    return thin, whole, faded, dust


@pytest.mark.parametrize("seed", range(24))
def test_R01_W5_사라진_수는_제거하지_않은_분석의_결과_물체와_견준_수와_같다(seed):
    """분리를 끄면 R-01·W(5) 판정이 '제거하지 않은 분석의 결과 물체' 와 똑같아야 합니다(구멍 메우기·가장자리 제외·최소
    면적·세기·요소를 바꿔 가며)."""
    rng = np.random.default_rng(1000 + seed)
    mask = _random_mask(seed)
    settings = {"split": False, "fill": bool(seed % 2), "exclude_edges": bool((seed // 2) % 2),
                "min_area_px": int(rng.choice([20, 60, 150])), "thin_iterations": int(rng.integers(2, 6)),
                "thin_kernel": ("disk", "rect")[(seed // 4) % 2]}
    thin, whole, faded, dust = _expected_lost(mask, settings)
    got = [w for w in thin["warnings"] if w["code"] == "thin_removed_objects"]
    if whole + faded:
        (w,) = got
        d = w["details"]
        assert (d["lost_objects"], d["lost_whole"], d["lost_below_min_area"]) == (whole + faded, whole, faded), seed
        assert d["lost_small_excluded"] == dust, seed
    else:
        assert got == [], (seed, got[0]["details"] if got else None)


def test_R01_W5_무작위_장면이_빼는_경우를_실제로_다룬다():
    """위 무작위 시험이 테두리 조각·구멍 안 조각·먼지를 빼는 경우를 실제로 다루는지 봅니다(장면이 너무 쉬우면 실패)."""
    seen = {"edge": 0, "hole": 0, "dust": 0, "fired": 0}
    for seed in range(24):
        rng = np.random.default_rng(1000 + seed)
        settings = {"split": False, "fill": bool(seed % 2), "exclude_edges": bool((seed // 2) % 2),
                    "min_area_px": int(rng.choice([20, 60, 150])), "thin_iterations": int(rng.integers(2, 6)),
                    "thin_kernel": ("disk", "rect")[(seed // 4) % 2]}
        seg = separate_objects(_random_mask(seed), recipe="종자", settings=settings)
        for w in seg["warnings"]:
            if w["code"] == "thin_removed_objects":
                d = w["details"]
                seen["fired"] += 1
                seen["edge"] += d["not_result_edge"]
                seen["hole"] += d["not_result_in_hole"]
                seen["dust"] += d["lost_small_excluded"]
    assert all(v > 0 for v in seen.values()), seen


# ---------------------------------------------------------------------------
# W(5): 먼지는 세지 않음
# ---------------------------------------------------------------------------

def dust_scene(n_grains=12, n_dust=40, stick=True):
    """검정 바탕 400 × 800 에 낟알 n_grains 개(반지름 45 × 20, 약 2800 px), 2 × 30 px 먼지 n_dust 개(60 px, 최소 면적
    50 px 이상), stick 이면 8 × 120 막대(960 px). 원형 세기 4 면 먼지와 막대가 통째로 사라집니다."""
    rgb = np.full((400, 800, 3), 20, np.uint8)
    yy, xx = np.mgrid[:400, :800]
    for i in range(n_grains):
        cy, cx = 50 + (i // 6) * 100, 60 + (i % 6) * 125
        rgb[((yy - cy) / 20.0) ** 2 + ((xx - cx) / 45.0) ** 2 < 1] = GRAIN
    for k in range(n_dust):
        y, x = 250 + (k // 20) * 40, 20 + (k % 20) * 38
        rgb[y:y + 2, x:x + 30] = GRAIN
    if stick:
        rgb[360:368, 300:420] = GRAIN
    return rgb


def test_W5_먼지는_사라져도_세지_않고_수만_남긴다():
    plain = analyze_image(dust_scene(), auto=True, recipe="종자")
    areas = sorted((row["Area"] for row in plain["rows"]), reverse=True)
    assert len(areas) == 53 and areas[9] > 2000                          # 낟알 12 + 막대 + 먼지 40
    r = analyze_image(dust_scene(), auto=True, recipe="종자", settings=THIN4)
    assert len(r["rows"]) == 12
    w = the(r, "thin_removed_objects")
    d = w["details"]
    assert (d["lost_objects"], d["lost_whole"], d["lost_small_excluded"]) == (1, 1, 40)
    assert d["reference_area_px"] == areas[9] and d["small_limit_px"] == pytest.approx(areas[9] * 0.1)
    assert (d["reference_rank"], d["small_ratio"]) == (10, 0.1) == (pipeline.THIN_LOST_REF_RANK,
                                                                    pipeline.THIN_LOST_SMALL_RATIO)
    assert w["banner"] == "까락·지경 제거로 물체 1개가 결과에서 사라졌습니다"
    assert "lost_small_excluded" in d["definition"] and "not_result_edge" in d["definition"]
    # 막대가 없으면 먼지만 사라지므로 뜨지 않습니다
    assert "thin_removed_objects" not in codes(analyze_image(dust_scene(stick=False), auto=True, recipe="종자",
                                                             settings=THIN4))


def test_W5_제거하지_않았으면_결과_물체였을_조각이_10개보다_적으면_먼지를_빼지_않는다():
    # 낟알 5 + 먼지 4 = 9개: 기준 넓이가 없어 먼지도 셉니다
    r9 = analyze_image(dust_scene(5, 4, stick=False), auto=True, recipe="종자", settings=THIN4)
    d9 = the(r9, "thin_removed_objects")["details"]
    assert (d9["lost_objects"], d9["lost_small_excluded"], d9["reference_area_px"]) == (4, 0, None)
    # 낟알 6 + 먼지 4 = 10개: 기준 넓이(10번째 = 먼지 60 px)가 있어도 먼지는 그 0.1배보다 작지 않으므로 셉니다
    r10 = analyze_image(dust_scene(6, 4, stick=False), auto=True, recipe="종자", settings=THIN4)
    d10 = the(r10, "thin_removed_objects")["details"]
    assert (d10["lost_objects"], d10["lost_small_excluded"], d10["reference_area_px"]) == (4, 0, 60.0)


def clump_dust_scene():
    """낟알 12개를 셋씩 맞닿게(덩어리 넷) 놓고, 먼지 40개(2 × 30 px)와 막대 하나(8 × 120 px)를 더한 장면."""
    rgb = np.full((400, 800, 3), 20, np.uint8)
    yy, xx = np.mgrid[:400, :800]
    for c in range(4):
        cy, cx0 = 60 + (c // 2) * 110, 60 + (c % 2) * 360
        for j in range(3):
            rgb[((yy - cy) / 20.0) ** 2 + ((xx - (cx0 + j * 86)) / 45.0) ** 2 < 1] = GRAIN
    for k in range(40):
        y, x = 270 + (k // 20) * 40, 20 + (k % 20) * 38
        rgb[y:y + 2, x:x + 30] = GRAIN
    rgb[370:378, 300:420] = GRAIN
    return rgb


def test_W5_분리를_켜면_기준_넓이를_제거하지_않은_분석의_결과_물체_넓이로_센다():
    """분리를 켜면 제거 전 조각(맞닿은 낟알 덩어리) 하나가 여러 물체가 되므로, 기준 넓이는 같은 설정에서 세기만 0 으로
    분석한 결과 물체(낟알 12, 먼지 40, 막대 1) 넓이의 10번째입니다(2026-12-21 재수정, 독립 검증 V2-9b-01. 처음 9b 판은
    '이 결과의 물체 넓이 + 사라진 조각의 넓이' 목록으로 근사했습니다). 분리를 끄면 덩어리가 물체 하나라 낟알 물체가
    넷뿐이고 먼지도 셉니다."""
    plain = analyze_image(clump_dust_scene(), auto=True, recipe="종자", settings={"split": True})
    assert len(plain["rows"]) == 53
    on = analyze_image(clump_dust_scene(), auto=True, recipe="종자", settings=dict(THIN4, split=True))
    assert len(on["rows"]) == 12
    d = the(on, "thin_removed_objects")["details"]
    ref = sorted([int(o["area_px"]) for o in plain["objects"]], reverse=True)[9]
    assert (d["lost_objects"], d["lost_small_excluded"], d["reference_area_px"]) == (1, 40, float(ref))
    assert d["plain_objects"] == 53 and d["small_limit_px"] == ref * 0.1
    off = analyze_image(clump_dust_scene(), auto=True, recipe="종자", settings=THIN4)
    assert len(off["rows"]) == 4
    d_off = the(off, "thin_removed_objects")["details"]
    assert (d_off["lost_objects"], d_off["lost_small_excluded"], d_off["reference_area_px"]) == (41, 0, 60.0)


# ---------------------------------------------------------------------------
# W(4): 배경 두 색 사이 근거 물체는 결과 물체만
# ---------------------------------------------------------------------------

def paper_corner_scene():
    """검정 천 위에 흰 종이가 아래·오른쪽 테두리에 닿게 놓이고 낟알 여섯(σ 1.5 px 번짐). 종이 둘레의 회색 고리(두 배경 색
    사이에 낀 물체)는 테두리에 닿으므로 가장자리 제외를 켜면 결과에서 빠집니다."""
    rgb = np.empty((300, 400, 3), np.uint8)
    rgb[...] = BLACK
    rgb[60:300, 200:400] = WHITE
    yy, xx = np.mgrid[:300, :400]
    for i in range(3):
        for side in (60, 240):
            rgb[((yy - (90 + i * 60)) / 12.0) ** 2 + ((xx - (side + 40)) / 25.0) ** 2 < 1] = GRAIN
    return cv2.GaussianBlur(rgb, (0, 0), 1.5)


def test_W4_배경_두_색_사이의_근거는_결과에_남은_물체만_센다():
    """고칠 것 없음을 지키는 시험(고치기 전 판에서도 통과). 결과에서 빠진 고리는 근거가 아닙니다."""
    rgb = paper_corner_scene()
    on = analyze_image(rgb, samples=TWO_BG, mm_per_px=0.1, recipe="잎", settings={"exclude_edges": True})
    w_on = the(on, "background_midtone_category")
    assert [e["reason"] for e in on["excluded"]] == ["edge"]
    assert w_on["level"] == "info" and w_on["banner"] == "" and w_on["details"]["evidence_objects"] == 0
    off = analyze_image(rgb, samples=TWO_BG, mm_per_px=0.1, recipe="잎", settings={"exclude_edges": False})
    w_off = the(off, "background_midtone_category")
    assert w_off["level"] == "warning" and w_off["details"]["evidence_objects"] == 1
    (k,) = w_off["details"]["evidence_labels"]
    assert 1 <= k <= len(off["rows"]) and "edge" in off["objects"][k - 1]["flags"]


# ---------------------------------------------------------------------------
# QA 그림의 주의 줄
# ---------------------------------------------------------------------------

def test_새_경고의_banner_는_QA_그림_주의_줄에_나온다():
    import importlib.util
    import os
    from plantimg import export
    from plantimg.qa import draw_qa
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    spec = importlib.util.spec_from_file_location("phase3_qa_9b_banner", os.path.join(root, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    seen = set()
    for res in (analyze_image(awn_edge_scene(), auto=True, mm_per_px=0.1, recipe="종자"),
                analyze_image(pedicel_scene(), auto=True, mm_per_px=0.1, recipe="종자", settings=THIN4)):
        lines = export._banner_lines(res)
        assert lines == tool.banner_lines(res)
        info = {}
        draw_qa(np.zeros(res["labels"].shape + (3,), np.uint8), res["labels"], banner=lines, info=info,
                excluded=res["excluded"])
        drawn = [text for _, text in info["notice_rows"]]
        for w in res["warnings"]:
            if w["code"] in CODES_9B:
                seen.add(w["code"])
                assert any(w["banner"] in text for text in drawn), (w["banner"], drawn)
    assert seen == set(CODES_9B)


def test_화면_서버의_분석_결과에_새_경고가_주의로_나온다(tmp_path):
    """화면은 결과의 warnings 를 code 로 거르지 않고 그립니다(test_pipeline_scan_warnings 의 정적 확인). 서버를 거쳐도
    새 경고가 '주의'로 오는지 봅니다."""
    import os
    from plantimg.api import write_image
    from tests.unit.test_app_api import Api, make_app
    folder = os.path.join(str(tmp_path), "낟알 (합성)")
    os.makedirs(folder)
    edge = os.path.join(folder, "테두리에 닿은 까락.png")
    write_image(edge, np.ascontiguousarray(awn_edge_scene()))
    cut = os.path.join(folder, "잘린 지경.png")
    write_image(cut, np.ascontiguousarray(pedicel_scene()))
    api = Api(make_app(tmp_path))
    try:
        a, b = api.open(edge, cut)
        api.analyze(a)
        (w,) = [x for x in api.result(a)["warnings"] if x["code"] == "edge_removed_largest"]
        assert w["kind"] == "주의" and w["banner"] == "가장자리 제외로 남은 물체보다 큰 물체가 빠졌습니다"
        assert w["message"].startswith("가장자리 물체 제외로 ") and w["advice"].endswith("값은 보정하지 않았습니다.")
        api.analyze(b, settings=dict(THIN4))
        (w,) = [x for x in api.result(b)["warnings"] if x["code"] == "thin_fragments"]
        assert w["kind"] == "주의" and w["banner"] == "까락·지경 제거로 잘린 조각 1개가 따로 남았습니다"
        assert w["details"]["labels"] == [4]
    finally:
        api.session.close()
