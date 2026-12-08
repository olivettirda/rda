"""사용자 결정 D2(2026-12-08): 세 알·네 알 덩어리의 가운데 조각에 '분리 의심' 표시(값은 그대로).

기대값의 출처
- 바깥 경계 몫의 정의(plantimg.pipeline._outer_boundary_shares 의 독스트링)를 이 파일 안에 픽셀마다 도는
  느린 구현(share_oracle, scipy.ndimage.binary_fill_holes 로 덩어리를 채움)으로 다시 옮겨 견줍니다.
- 분리 결과를 손으로 정한 장면(monkeypatch)에서는 경계 쌍을 손으로 셉니다.
- '가운데 조각'은 합성할 때 놓은 원의 중심을 하나도 품지 않은 조각입니다(중심을 품은 조각이 낟알).
- 문턱(SPLIT_SUSPECT_SHARE = 0.15)은 자료로 정했습니다: 가운데 조각 146개의 몫은 0~0.028,
  맞닿은 쌍·일렬·T 자·물결 잡음 쌍·크기가 다른 쌍·테두리에 잘린 쌍 740개는 0.276~1.0.
  뒤의 독립 검증(장면 3900개)에서 가운데 조각의 몫은 최대 0.0385 였습니다(pipeline 독스트링 '0.04 미만').
이 파일의 시험은 bd4d3b5 판에서는 실패합니다('outer_boundary_share', 'warnings' 키가 없음).
경고 글(banner·message)은 2026-12-08 디자인 기준의 한국어 약속을 따릅니다(a236d4a 판의 영문 banner 에서는 실패).
"""

import json
import math

import numpy as np
import pytest
from scipy import ndimage as ndi

import plantimg.pipeline as pipeline
from plantimg.pipeline import SPLIT_SUSPECT_SHARE, analyze_image, separate_objects

EIGHT = np.ones((3, 3), dtype=bool)
KEEP_ALL = {"split": True, "fill": False, "exclude_edges": False, "min_area_px": 0}


def disc_scene(radius, overlap, n, fill):
    """반지름 radius 인 원 n(3 또는 4)개. 이웃한 두 원은 overlap 픽셀 겹칩니다. (마스크, 중심 [(x, y)])."""
    d = 2 * radius - overlap
    if n == 3:
        size = 6 * radius
        centres = [(2 * radius, 2 * radius), (2 * radius + d, 2 * radius),
                   (2 * radius + d / 2, 2 * radius + d * math.sqrt(3) / 2)]
    else:
        size = 2 * radius + d + 20 + 2 * radius
        centres = [(radius + 10 + i * d, radius + 10 + j * d) for i in (0, 1) for j in (0, 1)]
    yy, xx = np.mgrid[0:size, 0:size]
    mask = np.zeros((size, size), dtype=bool)
    for cx, cy in centres:
        mask |= (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= radius ** 2
    if fill:
        mask = ndi.binary_fill_holes(mask)
    return mask, centres


def ell(shape, cx, cy, a, b, deg):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x = xx + 0.5 - cx
    y = yy + 0.5 - cy
    t = math.radians(deg)
    u = x * math.cos(t) + y * math.sin(t)
    v = -x * math.sin(t) + y * math.cos(t)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def share_oracle(labels, mask, k):
    """정의를 글자 그대로: 라벨 k 의 픽셀과 4-이웃으로 맞닿은 'k 가 아닌' 픽셀 쌍 가운데 덩어리 바깥(구멍까지
    채운 모양의 바깥, 영상 밖 포함)에 닿은 쌍의 비율. labels 는 분리 직후의 라벨(구멍을 채우지 않은 것)."""
    comp, _ = ndi.label(mask, structure=EIGHT)
    blob = comp == comp[labels == k][0]
    filled = ndi.binary_fill_holes(blob)                  # 기본 구조 = 4-연결(구멍의 정의와 같음)
    h, w = labels.shape
    total = outer = 0
    for y, x in zip(*np.nonzero(labels == k)):
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            qy, qx = y + dy, x + dx
            if not (0 <= qy < h and 0 <= qx < w):
                total += 1
                outer += 1
            elif labels[qy, qx] != k:
                total += 1
                outer += int(not filled[qy, qx])
    return outer / total


def centre_labels(labels, centres):
    return {int(labels[int(cy), int(cx)]) for cx, cy in centres} - {0}


def suspects(result):
    return [o["label"] for o in result["objects"] if "split_suspect" in o["flags"]]


# ---------------------------------------------------------------------------
# 정의(손으로 센 값과 느린 구현)
# ---------------------------------------------------------------------------

def _fake_split(labels, n_parts):
    """분리 결과를 손으로 정해 돌려주는 split_touching_info 대신 함수."""
    n = int(labels.max())

    def fake(m):
        info = {
            "n_labels": n, "n_parents": 1,
            "parent": np.array([0] + [1] * n, dtype=np.int32),
            "n_parts": np.array([0] + [n_parts] * n, dtype=np.int32),
            "is_split": np.array([False] + [True] * n),
            "split_labels": list(range(1, n + 1)), "n_line_pixels": int(((labels == 0) & m).sum()),
            "n_rejected_cuts": 0,
        }
        return labels.copy(), info
    return fake


def test_바깥_경계_몫은_손으로_센_경계_쌍의_비율이다(monkeypatch):
    # 10 × 10 정사각형을 세로 분리선(x = 12)으로 7 열과 2 열 조각으로 나눈 결과(test_pipeline_flow 와 같은 배치).
    mask = np.zeros((20, 20), dtype=bool)
    mask[5:15, 5:15] = True
    labels = np.zeros((20, 20), dtype=np.int32)
    labels[5:15, 5:12] = 1
    labels[5:15, 13:15] = 2
    monkeypatch.setattr(pipeline, "split_touching_info", _fake_split(labels, 2))
    r = pipeline.separate_objects(mask, "종자", {"split": True, "min_area_px": 0})
    # 조각 1: 위 7 + 아래 7 + 왼쪽 10 = 24 쌍이 바깥, 오른쪽 10 쌍은 분리선 → 24 / 34
    # 조각 2: 위 2 + 아래 2 + 오른쪽 10 = 14 쌍이 바깥, 왼쪽 10 쌍은 분리선 → 14 / 24
    assert [o["outer_boundary_share"] for o in r["objects"]] == [24 / 34, 14 / 24]
    assert all("split_suspect" not in o["flags"] for o in r["objects"])
    assert r["warnings"] == []


def test_분리선에_둘러싸인_가운데_조각은_몫이_0_이고_구멍과_영상_밖은_정의대로_센다(monkeypatch):
    # 16 × 16 정사각형(영상 왼쪽 변에 닿음). 가운데 4 × 4 조각(라벨 3)을 1 px 분리선 고리가 둘러싸고,
    # 고리에서 위·아래 변까지 세로 분리선이 이어져 왼쪽(1)·오른쪽(2) 조각을 나눕니다.
    # 왼쪽 조각 안에는 1 px 구멍(배경)이 있습니다. 구멍과 맞닿은 쌍은 바깥이 아닙니다.
    mask = np.zeros((20, 22), dtype=bool)
    mask[2:18, 0:16] = True
    mask[9, 2] = False                                       # 왼쪽 조각 안의 구멍
    line = np.zeros_like(mask)
    line[7:13, 5:11] = True
    line[8:12, 6:10] = False                                 # 고리
    line[2:7, 8] = True
    line[13:18, 8] = True                                    # 세로 분리선
    labels = np.zeros(mask.shape, dtype=np.int32)
    labels[8:12, 6:10] = 3
    rest = mask & ~line & (labels == 0)
    xx = np.broadcast_to(np.arange(mask.shape[1]), mask.shape)
    labels[rest & (xx < 8)] = 1
    labels[rest & (xx > 8)] = 2
    sub = ndi.label(labels == 1, structure=EIGHT)[1], ndi.label(labels == 2, structure=EIGHT)[1]
    assert sub == (1, 1)
    monkeypatch.setattr(pipeline, "split_touching_info", _fake_split(labels, 3))
    r = pipeline.separate_objects(mask, "종자", {"split": True, "min_area_px": 0, "exclude_edges": False,
                                                 "fill": False})
    # 번호는 래스터 순서: 왼쪽 조각(2, 0) → 1, 오른쪽 조각(2, 9) → 2, 가운데 조각(8, 6) → 3
    assert [int(r["labels"][y, x]) for y, x in ((3, 1), (3, 12), (9, 7))] == [1, 2, 3]
    shares = [o["outer_boundary_share"] for o in r["objects"]]
    # 손으로 센 값
    # 왼쪽: 바깥 = 위 8 + 아래 8 + 영상 밖 16 = 32. 바깥이 아님 = 세로선 10 + 고리 12(6 줄 아래 3, 13 줄 위 3,
    #       7·12 줄 오른쪽 1 + 1, 8~11 줄 오른쪽 4) + 구멍 4 = 26. → 32 / 58
    # 오른쪽: 바깥 = 위 7 + 아래 7 + 오른쪽 16 = 30. 바깥이 아님 = 세로선 10 + 고리 10 = 20. → 30 / 50
    # 가운데: 네 변 16 쌍이 모두 고리(분리선) → 0
    assert shares == [32 / 58, 30 / 50, 0.0]
    assert shares == [share_oracle(labels, mask, k) for k in (1, 2, 3)]
    assert [("split_suspect" in o["flags"]) for o in r["objects"]] == [False, False, True]
    # 경고: 의심 물체가 하나라도 있으면 'split_suspect' 하나
    assert [w["code"] for w in r["warnings"]] == ["split_suspect"]
    assert r["warnings"][0]["details"]["labels"] == [3]
    assert r["warnings"][0]["details"]["outer_boundary_share"] == [0.0]
    assert r["warnings"][0]["details"]["threshold"] == SPLIT_SUSPECT_SHARE


@pytest.mark.parametrize("case", [
    ("disc", 40, 3, 3, True), ("disc", 30, 12, 3, False), ("disc", 30, 3, 4, True),
    ("pair_side", 59.0, 35.5, 3, None), ("pair_end", 29.5, 17.5, 6, None), ("T", 29.5, 17.5, 4, None),
])
def test_실제_분리_결과의_몫은_느린_구현과_같고_구멍_메우기와_상관없다(case):
    kind = case[0]
    if kind == "disc":
        _, radius, overlap, n, fill = case
        mask, _ = disc_scene(radius, overlap, n, fill)
    else:
        _, a, b, ov, _ = case
        s = (int(5 * a), int(5 * a))
        cy, c = s[0] / 2 + 0.3, s[1] / 2 + 0.2
        if kind == "pair_side":
            mask = ell(s, c - b + ov / 2, cy, a, b, 90) | ell(s, c + b - ov / 2, cy, a, b, 90)
        elif kind == "pair_end":
            mask = ell(s, c - a + ov / 2, cy, a, b, 0) | ell(s, c + a - ov / 2, cy, a, b, 0)
        else:
            mask = (ell(s, c - b + ov / 2, cy, a, b, 90) | ell(s, c + b - ov / 2, cy, a, b, 90)
                    | ell(s, c, cy - a - b + ov, a, b, 0))
    r = separate_objects(mask, "종자", KEEP_ALL)                 # 메우지 않음: labels = 분리 직후 라벨(번호만 다름)
    assert r["n_objects"] >= 2
    for o in r["objects"]:
        assert o["outer_boundary_share"] == share_oracle(r["labels"], mask, o["label"]), o["label"]
    filled = separate_objects(mask, "종자", dict(KEEP_ALL, fill=True))
    assert [o["outer_boundary_share"] for o in filled["objects"]] == [o["outer_boundary_share"] for o in r["objects"]]


# ---------------------------------------------------------------------------
# 반드시 잡을 것과 잡으면 안 되는 것
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("radius, overlap, n, fill", [
    (40, 3, 3, True), (30, 3, 3, True), (25, 2, 3, True), (60, 4, 3, True),    # 틈을 메운 세 원
    (40, 12, 3, False), (40, 18, 3, False), (25, 10, 3, False),               # 겹쳐서 틈이 없는 세 원
    (40, 3, 4, True), (30, 2, 4, True), (20, 2, 4, True), (40, 10, 4, True),   # 틈을 메운 네 원
])
def test_세_원_네_원_덩어리의_가운데_조각만_분리_의심이다(radius, overlap, n, fill):
    mask, centres = disc_scene(radius, overlap, n, fill)
    r = separate_objects(mask, "종자", {"split": True})
    grains = centre_labels(r["labels"], centres)
    assert len(grains) == n
    flagged = suspects(r)
    assert flagged, "가운데 조각이 의심으로 잡히지 않았습니다"
    assert not (set(flagged) & grains), "원(낟알) 조각이 의심으로 잡혔습니다"
    others = [o["label"] for o in r["objects"] if o["label"] not in grains]
    assert sorted(flagged) == sorted(others)
    for o in r["objects"]:
        assert ("split_suspect" in o["flags"]) == (o["outer_boundary_share"] < SPLIT_SUSPECT_SHARE)
        assert "split" in o["flags"]
    (warning,) = r["warnings"]
    assert warning["code"] == "split_suspect" and warning["details"]["labels"] == sorted(flagged)
    assert warning["banner"] == "분리 조각 %d개는 낟알이 아닐 수 있습니다(번호 옆 ?)" % len(flagged)
    assert "(번호 %s)" % ", ".join(str(k) for k in sorted(flagged)) in warning["message"]   # 5개 이하는 모두
    # 몫이 0 에 가까운 조각은 가운데 쐐기일 수도, 둘러싸인 진짜 낟알일 수도 있습니다(V-D2-01). 둘 다 적습니다.
    assert "낟알 아닌 조각" in warning["message"] and "둘러싸인 낟알" in warning["message"]
    assert "보정하지 않고 ImageJ와 같이 한 물체로 두었습니다" in warning["advice"]


GRAIN = {600: (59.0, 35.5), 300: (29.5, 17.5)}


def _pairs():
    """잡으면 안 되는 배치: (이름, 마스크). 600·300 dpi 크기 낟알, 겹침 1·6·12 px."""
    for dpi, (a, b) in GRAIN.items():
        s = (int(5 * a), int(5 * a))
        cy, c = s[0] / 2 + 0.3, s[1] / 2 + 0.2
        for ov in (1, 6, 12):
            side = ell(s, c - b + ov / 2, cy, a, b, 90) | ell(s, c + b - ov / 2, cy, a, b, 90)
            yield "옆 %d ov%d" % (dpi, ov), side
            yield "끝 %d ov%d" % (dpi, ov), ell(s, c - a + ov / 2, cy, a, b, 0) | ell(s, c + a - ov / 2, cy, a, b, 0)
            yield "비스듬 %d ov%d" % (dpi, ov), ell(s, c - 0.8 * a, cy, a, b, 0) | ell(s, c + 0.8 * a - ov, cy + 0.6 * b,
                                                                                     a, b, 50)
            s3 = (int(4 * a), int(8 * a))
            row = np.zeros(s3, dtype=bool)
            for x in (s3[1] / 2 - (2 * b - ov), s3[1] / 2, s3[1] / 2 + (2 * b - ov)):
                row |= ell(s3, x, s3[0] / 2 + 0.3, a, b, 90)
            yield "일렬 %d ov%d" % (dpi, ov), row
            cyv = s[0] / 2 + a / 2
            tee = ell(s, c - b + ov / 2, cyv, a, b, 90) | ell(s, c + b - ov / 2, cyv, a, b, 90)
            yield "T자 %d ov%d" % (dpi, ov), tee | ell(s, c, cyv - a - b + ov, a, b, 0)
        small = ell(s, s[1] / 2 - a / 2 + b + 0.5 * b - 3, cy, 0.5 * a, 0.5 * b, 90)
        yield "크기다름 %d" % dpi, ell(s, s[1] / 2 - a / 2, cy, a, b, 90) | small
        cut = ell(s, s[1] / 2 - b + 1, cy, a, b, 90) | ell(s, s[1] / 2 + b - 1, cy, a, b, 90)
        yield "테두리에 잘린 쌍 %d" % dpi, np.ascontiguousarray(cut[: int(cy) + 10])


@pytest.mark.parametrize("name, mask", list(_pairs()), ids=[n for n, _ in _pairs()])
def test_맞닿은_쌍_일렬_T자_크기다른_쌍_테두리쌍은_의심이_아니다(name, mask):
    r = separate_objects(mask, "종자", {"split": True, "exclude_edges": False})
    split_objects = [o for o in r["objects"] if "split" in o["flags"]]
    assert len(split_objects) >= 2, "전제: 분리가 일어나야 합니다"
    for o in split_objects:
        assert o["outer_boundary_share"] >= SPLIT_SUSPECT_SHARE, (name, o)
        assert "split_suspect" not in o["flags"]
    assert r["warnings"] == []


def test_7알_육각_밀집의_가운데_원은_의심으로_잡힌다():
    # 둘레가 모두 다른 원에 갇힌 가운데 원은 바깥 경계 몫이 0 입니다. '의심' 표시일 뿐 값은 그대로입니다.
    radius, ov = 30, 2
    d = 2 * radius - ov
    size = int(2 * d + 2 * radius + 40)
    centres = [(size / 2 + 0.2, size / 2 + 0.3)] + [
        (size / 2 + 0.2 + d * math.cos(math.radians(60 * k)), size / 2 + 0.3 + d * math.sin(math.radians(60 * k)))
        for k in range(6)]
    yy, xx = np.mgrid[0:size, 0:size]
    mask = np.zeros((size, size), dtype=bool)
    for cx, cy in centres:
        mask |= (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= radius ** 2
    r = separate_objects(mask, "종자", {"split": True})
    assert r["n_objects"] == 7
    middle = int(r["labels"][int(centres[0][1]), int(centres[0][0])])
    assert suspects(r) == [middle]
    assert r["objects"][middle - 1]["outer_boundary_share"] == 0.0


# ---------------------------------------------------------------------------
# 값은 바꾸지 않습니다
# ---------------------------------------------------------------------------

def test_분리가_아닌_물체는_None_이고_분리를_끄면_모두_None():
    mask, _ = disc_scene(40, 3, 3, True)
    lone = np.zeros((mask.shape[0], mask.shape[1] + 100), dtype=bool)
    lone[:, : mask.shape[1]] = mask
    lone[20:40, -60:-20] = True
    r = separate_objects(lone, "종자", {"split": True})
    assert any(o["outer_boundary_share"] is None and o["flags"] == [] for o in r["objects"])
    assert all((o["outer_boundary_share"] is None) == ("split" not in o["flags"]) for o in r["objects"])
    off = separate_objects(lone, "종자")
    assert all(o["outer_boundary_share"] is None for o in off["objects"]) and off["warnings"] == []


def test_문턱을_바꿔도_라벨_뺀_물체_개수는_같다(monkeypatch):
    mask, _ = disc_scene(30, 3, 4, True)
    base = separate_objects(mask, "종자", {"split": True})
    for threshold in (0.0, 1.0):
        monkeypatch.setattr(pipeline, "SPLIT_SUSPECT_SHARE", threshold)
        other = pipeline.separate_objects(mask, "종자", {"split": True})
        assert np.array_equal(other["labels"], base["labels"])
        assert other["excluded"] == base["excluded"] and other["counts"] == base["counts"]
        for a, b in zip(base["objects"], other["objects"]):
            strip = lambda o: dict(o, flags=[f for f in o["flags"] if f != "split_suspect"])   # noqa: E731
            assert strip(a) == strip(b)
        assert (len(suspects(other)) == len(other["objects"])) == (threshold == 1.0)
        assert (suspects(other) == []) == (threshold == 0.0)


def test_analyze_image_는_분리_의심_경고를_옮기고_결과표에는_넣지_않는다():
    mask, centres = disc_scene(30, 3, 3, True)
    rgb = np.zeros(mask.shape + (3,), dtype=np.uint8)
    rgb[...] = (40, 80, 200)
    rgb[mask] = (205, 180, 120)
    r = analyze_image(rgb, {"배경": (40, 80, 200), "낟알": (205, 180, 120)}, mm_per_px=25.4 / 600,
                      settings={"split": True})
    codes = [w["code"] for w in r["warnings"]]
    assert codes == ["split_suspect"]
    assert r["conditions"]["warnings"] == [{"code": "split_suspect", "message": r["warnings"][0]["message"]}]
    flagged = suspects(r)
    assert flagged and len(r["rows"]) == len(r["objects"])
    keys = set(r["rows"][0])
    assert not any("suspect" in k or "warning" in k for k in keys)
    assert json.loads(json.dumps(r["warnings"], ensure_ascii=False)) == r["warnings"]
