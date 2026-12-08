"""plantimg.pipeline 의 구멍 처리(3단계).

2026-12-08 V-D4-01 부터 separate_objects 의 3) 은 ImageJ 'Include holes' 방식(자기 구멍 흡수 + 테두리 예외 하나,
plantimg/pipeline.py 첫머리)입니다. 그 규칙으로 기대값을 바꾼 시험에는 위에 한 줄 주석을 달았습니다. 새 규칙만의
시험은 tests/unit/test_pipeline_holes_imagej.py 에 있습니다.

예전 함수 _process_holes(지우지 않고 둡니다)의 정의: 구멍 = 잡티를 뺀 마스크에서 영상 테두리와 4-연결로 이어지지
않은 배경 조각. 구멍에 8-이웃으로 맞닿은 물체 픽셀의 라벨(분리선 0 은 빼고)이 하나뿐이면 그 라벨로 채우고,
둘 이상이거나 없으면 채우지 않습니다. 이 파일의 _process_holes 를 직접 부르는 시험은 그 함수를 봅니다.
기대값은 합성 마스크의 정답 픽셀 수와 손으로 그린 라벨에서 옵니다.
"""

import math

import numpy as np
import pytest

from plantimg.measure import measure_labels, measure_objects
from plantimg.pipeline import _process_holes, separate_objects


def ell(shape, cx, cy, a, b, deg=0.0):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x = xx + 0.5 - cx
    y = yy + 0.5 - cy
    t = math.radians(deg)
    u = x * math.cos(t) + y * math.sin(t)
    v = -x * math.sin(t) + y * math.cos(t)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def areas(result):
    return [o["area_px"] for o in result["objects"]]


# ---------------------------------------------------------------------------
# 한 물체의 구멍
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("split", [False, True])
def test_반사광_구멍이_있는_한_알은_구멍을_채운다(split):
    shape = (160, 200)
    grain = ell(shape, 100, 80, 60, 30, 20)
    hole = ell(shape, 104, 78, 5, 5)
    r = separate_objects(grain & ~hole, "종자", {"split": split})
    assert areas(r) == [int(grain.sum())]
    assert r["labels"][hole].all()
    assert r["counts"]["holes_filled"] == 1 and r["counts"]["holes_filled_px"] == int(hole.sum())
    assert r["objects"][0]["flags"] == []
    assert measure_labels(r["labels"]) == measure_objects(r["labels"] > 0)
    # 구멍 메우기를 끄면 구멍은 그대로이고 넓이는 구멍을 뺀 것입니다.
    r = separate_objects(grain & ~hole, "종자", {"split": split, "fill": False})
    assert areas(r) == [int((grain & ~hole).sum())]
    assert r["counts"]["holes_filled"] == 0


# V-D4-01(ImageJ Include holes 방식, 2026-12-08)로 기대값을 바꿈
def test_구멍_안의_잡티는_먼저_빠지고_구멍은_채워진다():
    shape = (160, 200)
    grain = ell(shape, 100, 80, 60, 30, 0)
    hole = ell(shape, 100, 80, 8, 8)
    speck = np.zeros(shape, dtype=bool)
    speck[79:81, 99:101] = True                       # 구멍 한가운데 4 px(최소 면적 50 미만)
    r = separate_objects((grain & ~hole) | speck, "종자")
    assert areas(r) == [int(grain.sum())]
    assert r["counts"]["specks_removed"] == 1
    # 최소 면적을 꺼도 잡티는 낟알의 자기 구멍(바깥 윤곽 안)에 있으므로 크기와 상관없이 낟알에 흡수됩니다
    # (예전 규칙: 잡티가 물체로 남고 구멍은 두 물체에 맞닿아 채우지 않음, [4, 5464]).
    r = separate_objects((grain & ~hole) | speck, "종자", {"min_area_px": 0})
    assert areas(r) == [int(grain.sum())]
    assert r["counts"]["absorbed_objects"] == 1 and r["counts"]["absorbed_px"] == 4
    assert r["counts"]["holes_between_objects"] == 0
    assert r["counts"]["holes_between_objects_px"] == 0
    assert r["counts"]["holes_filled"] == 1 and r["counts"]["holes_filled_px"] == int(hole.sum()) - 4


def test_분리를_끄면_세_알_사이의_틈은_한_덩어리의_구멍이라_채워진다():
    # 분리하지 않으면 세 알은 한 물체이고 틈에 맞닿은 라벨은 하나뿐입니다(정의대로 채움).
    shape = (400, 400)
    g1 = ell(shape, 172, 220, 60, 30, 90)
    g2 = ell(shape, 228, 220, 60, 30, 90)
    g3 = ell(shape, 200, 134, 60, 30, 0)
    mask = g1 | g2 | g3
    from plantimg.segment import fill_holes
    filled = fill_holes(mask)
    r = separate_objects(mask, "종자", {"split": False})
    assert areas(r) == [int(filled.sum())]
    assert int(filled.sum()) > int(mask.sum())


# ---------------------------------------------------------------------------
# 고리 안에 든 다른 물체
# ---------------------------------------------------------------------------

# V-D4-01(ImageJ Include holes 방식, 2026-12-08)로 기대값을 바꿈
@pytest.mark.parametrize("split", [False, True])
def test_고리_안의_물체는_바깥_물체에_넣지_않고_따로_센다(split):
    """이름은 예전 규칙입니다. 지금은 '고리 안의 물체는 고리에 흡수되어 1개'를 확인합니다(V-D4-01, 검증 NOTE-03)."""
    # 시험 이름은 예전 규칙 그대로 둡니다. 새 규칙(종자 레시피, 구멍 메우기 켬)에서는 고리 안의 물체가 고리의
    # 자기 구멍에 있으므로 고리에 흡수되고, 고리의 넓이는 바깥 윤곽 안 전체입니다(ImageJ Include holes 와 같음).
    # 예전 기대값: 물체 2개 [고리 픽셀, 안쪽 물체 픽셀], 고리와 안쪽 물체 사이의 공간은 0.
    shape = (200, 200)
    ring = ell(shape, 100, 100, 60, 60) & ~ell(shape, 100, 100, 45, 45)
    inner = ell(shape, 100, 100, 20, 12, 30)
    inner_hole = ell(shape, 104, 100, 3, 3)           # 안쪽 물체 자신의 구멍(채워져야 함)
    space = ell(shape, 100, 100, 45, 45) & ~inner      # 고리와 안쪽 물체 사이의 공간
    r = separate_objects(ring | (inner & ~inner_hole), "종자", {"split": split})
    assert r["n_objects"] == 1
    assert areas(r) == [int(ell(shape, 100, 100, 60, 60).sum())]   # 바깥 윤곽 안 전체
    assert r["labels"][space].all()
    assert r["labels"][inner_hole].all()
    assert r["counts"]["holes_between_objects_px"] == 0
    assert r["counts"]["absorbed_objects"] == 1 and r["counts"]["absorbed_px"] == int((inner & ~inner_hole).sum())
    assert measure_labels(r["labels"]) == measure_objects(r["labels"] > 0)


# V-D4-01(ImageJ Include holes 방식, 2026-12-08)로 기대값을 바꿈
@pytest.mark.parametrize("split", [False, True])
def test_테두리에_닿은_고리_안의_물체는_가장자리_제외_뒤에도_남는다(split):
    shape = (200, 200)
    ring = ell(shape, 60, 100, 70, 60) & ~ell(shape, 60, 100, 50, 45)   # 왼쪽 변에 닿음
    inner = ell(shape, 60, 100, 20, 12, 30)
    assert ring[:, 0].any() and not inner[:, 0].any()
    r = separate_objects(ring | inner, "종자", {"split": split})
    assert areas(r) == [int(inner.sum())]
    assert [(e["reason"], e["area_px"]) for e in r["excluded"]] == [("edge", int(ring.sum()))]
    # 가장자리 제외를 끄면 ImageJ 와 같이 고리가 안쪽 물체를 흡수해 1개가 되고, 고리에는 'edge' 표시가 붙고,
    # 넓이는 바깥 윤곽 안 전체입니다(예전 기대값: [(고리 픽셀, ['edge']), (안쪽 물체 픽셀, [])]).
    r = separate_objects(ring | inner, "종자", {"split": split, "exclude_edges": False})
    outline = ell(shape, 60, 100, 70, 60)
    assert [(o["area_px"], o["flags"]) for o in r["objects"]] == [(int(outline.sum()), ["edge"])]


def test_테두리에_닿은_물체의_자기_구멍은_채운_넓이로_뺀_목록에_적힌다():
    shape = (120, 160)
    grain = ell(shape, 30, 60, 50, 25, 0)             # 왼쪽 변에 닿음
    hole = ell(shape, 40, 60, 4, 4)
    r = separate_objects(grain & ~hole, "종자")
    assert r["n_objects"] == 0
    assert [(e["reason"], e["area_px"]) for e in r["excluded"]] == [("edge", int(grain.sum()))]
    r = separate_objects(grain & ~hole, "종자", {"exclude_edges": False})
    assert areas(r) == [int(grain.sum())]


# ---------------------------------------------------------------------------
# 구멍이 분리선과 맞닿은 경우(라벨을 손으로 그려 _process_holes 를 직접 봅니다)
# ---------------------------------------------------------------------------

def _two_parts_with_line():
    """14 × 20 판. 물체는 줄 2~11, 칸 2~17. 칸 10 이 분리선(물체였지만 라벨 0)입니다."""
    mask = np.zeros((14, 20), dtype=bool)
    mask[2:12, 2:18] = True
    labels = np.zeros(mask.shape, dtype=np.int32)
    labels[2:12, 2:10] = 1
    labels[2:12, 11:18] = 2
    return mask, labels


def _window(mask):
    ys, xs = np.nonzero(mask)
    return [(int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1))]


def test_분리선과_한_조각에만_맞닿은_구멍은_그_조각으로_채운다():
    mask, labels = _two_parts_with_line()
    mask[5:7, 8:10] = False                            # 칸 8~9: 왼쪽 조각 안, 오른쪽 이웃이 분리선(칸 10)
    labels[5:7, 8:10] = 0
    holes = _process_holes(labels, mask, _window(mask), fill=True)
    assert [(a, lab) for _, a, lab in holes["filled"]] == [(4, 1)]
    assert holes["kept"] == []
    assert (labels[5:7, 8:10] == 1).all()
    assert (labels[2:12, 10] == 0).all(), "분리선은 그대로 0 이어야 합니다"
    assert measure_labels(labels) == measure_objects(labels > 0)


def test_분리선을_끊고_두_조각에_맞닿은_구멍은_채우지_않는다():
    mask, labels = _two_parts_with_line()
    mask[5:7, 10] = False                              # 분리선 자리의 구멍: 왼쪽 1, 오른쪽 2 에 맞닿음
    before = labels.copy()
    holes = _process_holes(labels, mask, _window(mask), fill=True)
    assert holes["filled"] == []
    assert [(a, n) for _, a, n in holes["kept"]] == [(2, 2)]
    assert np.array_equal(labels, before)


def test_분리선_픽셀에만_둘러싸인_구멍은_채우지_않는다():
    mask, labels = _two_parts_with_line()
    labels[4:9, 5:10] = 0                              # 분리선이 둘러싼 0 라벨 구역(물체 픽셀)
    mask[6, 7] = False                                 # 그 한가운데 구멍 1 px: 맞닿은 라벨이 없음
    before = labels.copy()
    holes = _process_holes(labels, mask, _window(mask), fill=True)
    assert holes["filled"] == [] and [(a, n) for _, a, n in holes["kept"]] == [(1, 0)]
    assert np.array_equal(labels, before)


def test_fill_이_거짓이면_판정만_하고_라벨은_바꾸지_않는다():
    mask, labels = _two_parts_with_line()
    mask[5:7, 8:10] = False
    labels[5:7, 8:10] = 0
    before = labels.copy()
    holes = _process_holes(labels, mask, _window(mask), fill=False)
    assert [(a, lab) for _, a, lab in holes["filled"]] == [(4, 1)]
    assert np.array_equal(labels, before)


# V-D4-01(ImageJ Include holes 방식, 2026-12-08)로 기대값을 바꿈
def test_분리선과_맞닿은_구멍_흐름_전체(monkeypatch):
    # 분리 결과를 손으로 정해 흐름 전체(구멍 → 번호)를 봅니다.
    # 새 규칙: 왼쪽 조각의 구멍은 분리선(칸 10)을 거쳐 4-연결로 영상 바깥과 이어지므로 왼쪽 조각의 자기 구멍이
    # 아닙니다(ImageJ 의 Watershed 뒤 Include holes 와 같음). 그래서 메우지 않습니다. 오른쪽 조각 안의 구멍만
    # 메웁니다. 예전 기대값: [80, 70], holes_filled 2, holes_filled_px 5.
    import plantimg.pipeline as pipeline

    mask, drawn = _two_parts_with_line()
    mask[5:7, 8:10] = False                            # 왼쪽 조각의 구멍(분리선과 맞닿음)
    mask[8, 13] = False                                # 오른쪽 조각 안의 구멍(분리선과 떨어짐)
    drawn[~mask] = 0

    def fake_split(m):
        assert np.array_equal(m, mask), "분리에는 구멍을 메우지 않은 마스크가 들어가야 합니다"
        info = {
            "n_labels": 2, "n_parents": 1,
            "parent": np.array([0, 1, 1], dtype=np.int32),
            "n_parts": np.array([0, 2, 2], dtype=np.int32),
            "is_split": np.array([False, True, True]),
            "split_labels": [1, 2], "n_line_pixels": 10, "n_rejected_cuts": 0,
        }
        return drawn.copy(), info

    monkeypatch.setattr(pipeline, "split_touching_info", fake_split)
    r = pipeline.separate_objects(mask, "잎", {"split": True, "fill": True, "min_area_px": 0})
    assert areas(r) == [76, 70]                        # 8 × 10 − 열린 구멍 4, 7 × 10(닫힌 구멍 1 을 채운 넓이)
    assert r["counts"]["holes_filled"] == 1 and r["counts"]["holes_filled_px"] == 1
    assert not r["labels"][5:7, 8:10].any()
    assert not r["labels"][2:12, 10].any()
    assert [o["flags"] for o in r["objects"]] == [["split"], ["split"]]
    assert measure_labels(r["labels"]) == measure_objects(r["labels"] > 0)


# V-D4-01(ImageJ Include holes 방식, 2026-12-08)로 기대값을 바꿈
def test_구멍을_채워_첫_픽셀이_앞당겨지면_번호도_래스터_순서로_다시_매긴다(monkeypatch):
    """이름은 예전 규칙입니다. 지금은 '구멍을 메워도 첫 픽셀이 앞당겨지지 않아 번호가 분리 직후 순서 그대로'를
    확인합니다(V-D4-01, 검증 NOTE-03)."""
    # 손으로 그린 분리 결과: 오른쪽 조각 B(첫 픽셀 (y1, x7))가 1번, 왼쪽 조각 A(첫 픽셀 (y2, x1))가 2번.
    # 예전 규칙: A 의 구멍 (y1, x3) 은 위·옆이 분리선, 아래가 A 뿐이므로 A 로 채워지고, A 의 첫 픽셀이 (y1, x3) 이
    # 되어 최종 번호가 A = 1, B = 2 였습니다.
    # 새 규칙: 그 구멍은 맨 윗줄 분리선을 거쳐 영상 바깥과 이어지므로(A 의 경계 상자 밖이기도 함) A 의 자기 구멍이
    # 아니라 메우지 않습니다. 흡수는 첫 픽셀을 앞당기지 않으므로 번호는 분리 직후의 래스터 순서 B = 1, A = 2 입니다.
    import plantimg.pipeline as pipeline

    mask = np.zeros((8, 12), dtype=bool)
    mask[0:7, 1:11] = True
    mask[1, 3] = False
    drawn = np.zeros(mask.shape, dtype=np.int32)
    drawn[1:7, 7:11] = 1                               # B
    drawn[2:7, 1:6] = 2                                # A (줄 0, 줄 1 의 칸 1~5, 칸 6 은 분리선)

    def fake_split(m):
        info = {
            "n_labels": 2, "n_parents": 1,
            "parent": np.array([0, 1, 1], dtype=np.int32),
            "n_parts": np.array([0, 2, 2], dtype=np.int32),
            "is_split": np.array([False, True, True]),
            "split_labels": [1, 2], "n_line_pixels": 22, "n_rejected_cuts": 0,
        }
        return drawn.copy(), info

    monkeypatch.setattr(pipeline, "split_touching_info", fake_split)
    r = pipeline.separate_objects(mask, "잎", {"split": True, "fill": True, "min_area_px": 0})
    labels = r["labels"]
    assert labels[1, 3] == 0 and labels[2, 1] == 2 and labels[1, 7] == 1
    assert [o["area_px"] for o in r["objects"]] == [24, 25]
    assert r["counts"]["holes_filled"] == 0
    assert [o["siblings"] for o in r["objects"]] == [[2], [1]]
    assert measure_labels(labels) == measure_objects(labels > 0)
