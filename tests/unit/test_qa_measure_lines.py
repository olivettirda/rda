"""QA 그림의 계측 선(SG 4단계, 사용자 결정 2026-12-10 추천 7)과 내보내기 QA 그림의 SG 길이·폭 선.

- draw_qa 의 measure_lines 를 주지 않으면(None, 빈 dict 도) 그림이 바탕 커밋 2471a78 과 같습니다
  (tests/unit/data/qa_lines_base.json. 글자가 없는 그림은 배열 전체, 글자가 있는 그림은 알약을 지운 사진 부분과
  알약 자리로 견줍니다. 까닭은 tests/unit/qa_lines_scenes.py 설명).
- 내보내기 QA 그림은 기본 정의가 'SG' 가 아니면 바탕과 같고, 'SG' 이면 물체마다 SG_draw 의 길이 선과 폭 선을 그립니다.
- 좌표는 SG_draw 그대로(OpenCV 방식, 정수 = 픽셀 중심)이고 반 픽셀을 더하거나 내리지 않습니다.
- 선은 흰 선 + 양쪽 검은 선(윤곽과 같은 흰·검. 새 색 없음)이고, 그 물체 윤곽의 흰 선보다 가늡니다.
모두 합성 장면입니다.
"""

import importlib.util
import json
import math
import os

import numpy as np
import pytest

from plantimg import colors, export, qa
from plantimg.qa import draw_qa
from plantimg.sg import measure_objects_sg

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))


def _load(name):
    spec = importlib.util.spec_from_file_location("test_qa_lines_" + name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


Q = _load("qa_lines_scenes")

with open(os.path.join(HERE, "data", "qa_lines_base.json"), encoding="utf-8") as _f:
    BASE = json.load(_f)["cases"]

WHITE = np.array(colors.PHOTO_OUTLINE, dtype=np.uint8)
BLACK = np.array(colors.PHOTO_OUTLINE_OUTER, dtype=np.uint8)


@pytest.fixture(scope="module")
def scenes():
    cases, (prgb, res) = Q.draw_cases()
    return {"cases": cases, "rgb": prgb, "res": res}


def sg_lines(res, skip=()):
    return {r["label"]: [r["SG_draw"]["L"], r["SG_draw"]["W"]] for r in res["sg_rows"]
            if r["SG_draw"] is not None and r["label"] not in skip}


def rect_scene():
    """회색 사진의 101 × 41 직사각형 하나(x 50~150, y 40~80)."""
    lab = np.zeros((120, 200), np.int32)
    lab[40:81, 50:151] = 1
    return np.full((120, 200, 3), 128, np.uint8), lab


def is_white(img, y, x):
    return bool(np.all(img[y, x] == WHITE))


def is_black(img, y, x):
    return bool(np.all(img[y, x] == BLACK))


# ---------------------------------------------------------------------------
# 1. 선을 주지 않으면 바탕과 같다
# ---------------------------------------------------------------------------

def test_바탕_지문의_사례가_모두_있다(scenes):
    assert set(BASE) == set(scenes["cases"]) | set(Q.EXPORT_CASES)
    assert len(BASE) == 11
    assert sum(1 for v in BASE.values() if not v["text"]) == 2      # 글자 없는 그림 둘은 배열 전체로 견줍니다


@pytest.mark.parametrize("name", sorted(k for k in BASE if not k.startswith("내보내기")))
@pytest.mark.parametrize("how", ["인자 없음", "None", "빈 dict"])
def test_선을_주지_않으면_바탕_커밋과_같다(scenes, name, how):
    rgb, labels, kwargs = scenes["cases"][name]
    kw = dict(kwargs)
    if how == "None":
        kw["measure_lines"] = None
    elif how == "빈 dict":
        kw["measure_lines"] = {}
    img, info = Q.draw_with_info(draw_qa, rgb, labels, kw)
    got = Q.qa_fingerprint(img, info, rgb.shape[0])
    want = BASE[name]
    assert got["shape"] == want["shape"]
    assert got["geom"] == want["geom"]
    assert got["pills"] == want["pills"]
    assert got["text"] == want["text"]
    if not want["text"]:
        assert got["full"] == want["full"]
    assert info["measure_lines"] == []


@pytest.mark.parametrize("name", sorted(Q.EXPORT_CASES))
@pytest.mark.parametrize("definition", [None, "Feret", "타원", "사각형"])
def test_내보내기_QA_는_SG_정의가_아니면_바탕_커밋과_같다(scenes, name, definition):
    img, info = Q.export_qa(export, scenes["res"], scenes["rgb"], Q.EXPORT_CASES[name], definition)
    got = Q.qa_fingerprint(img, info, scenes["rgb"].shape[0])
    want = BASE[name]
    assert (got["shape"], got["geom"], got["pills"]) == (want["shape"], want["geom"], want["pills"])
    assert info["measure_lines"] == []


# ---------------------------------------------------------------------------
# 2. 좌표: SG_draw 그대로(정수 = 픽셀 중심), 반 픽셀
# ---------------------------------------------------------------------------

def test_정수_좌표는_그_픽셀_중심을_지난다():
    rgb, lab = rect_scene()
    img = draw_qa(rgb, lab, numbers=False, measure_lines={1: [((70, 60), (130, 60)), ((100, 45), (100, 75))]})
    # 가로 선: 60 행의 70~130 열이 흰색, 59·61 행이 검정. 끝은 70·130 열(둥근 끝은 반지름 0.5 라 한 픽셀).
    assert all(is_white(img, 60, x) for x in range(70, 131) if x != 100)
    assert not is_white(img, 60, 69) and not is_white(img, 60, 131)
    assert is_black(img, 60, 69) and is_black(img, 60, 131) and not is_black(img, 60, 68)
    assert all(is_black(img, y, x) for y in (59, 61) for x in range(72, 98))
    # 세로 선: 100 열의 45~75 행이 흰색, 99·101 열이 검정(가로 선과 만나는 곳은 흰색이 이어짐)
    assert all(is_white(img, y, 100) for y in range(45, 76))
    assert all(is_black(img, y, x) for x in (99, 101) for y in range(46, 58))
    assert is_white(img, 60, 99) and is_white(img, 60, 101)        # 검은 띠를 먼저 다 칠하고 흰 선을 칠함


@pytest.mark.parametrize("frac", [0.4, 0.6])
def test_소수_좌표는_가장_가까운_픽셀_중심에_칠한다(frac):
    """y = 59.6 은 60 행, y = 59.4 는 59 행(픽셀 중심이 정수). 좌표를 픽셀 모서리 기준(ImageJ 방식)으로 보아 0.5 를
    더하면(59.4 → 59.9 → 60 행) 또는 그냥 내리면(59.6 → 59 행) 한 픽셀 어긋납니다."""
    rgb, lab = rect_scene()
    y = 59.0 + frac
    x = 100.0 + frac
    img = draw_qa(rgb, lab, numbers=False, measure_lines={1: [((70, y), (90, y)), ((x, 45), (x, 55))]})
    row = int(round(y))
    col = int(round(x))
    assert all(is_white(img, row, c) for c in range(71, 90))
    assert not any(is_white(img, r, c) for r in (row - 1, row + 1) for c in range(71, 90))
    assert all(is_white(img, r, col) for r in range(46, 55))
    assert not any(is_white(img, r, c) for c in (col - 1, col + 1) for r in range(46, 55))


def test_SG_draw_좌표를_그대로_쓴다():
    """measure_objects_sg 의 SG_draw 를 그대로 넣으면 길이 선이 직사각형의 대각선(모서리 픽셀 중심 사이)을 지납니다."""
    rgb, lab = rect_scene()
    (row,) = measure_objects_sg(lab > 0)
    d = row["SG_draw"]
    assert d["L"] == [[50.0, 40.0], [150.0, 80.0]]
    img = draw_qa(rgb, lab, numbers=False, measure_lines={1: [d["L"], d["W"]]})
    # 대각선 위 픽셀 중심(정수 좌표)에서 흰색: (50 + 5t, 40 + 2t)
    for t in range(2, 19):
        assert is_white(img, 40 + 2 * t, 50 + 5 * t), t
    # 폭 선(가파른 선): 행마다 그 행 중심 높이에서 선이 지나는 x 에 가장 가까운 픽셀이 흰색
    (p0, p1) = d["W"]
    assert p0[1] < p1[1]
    for y in range(int(p0[1]) + 3, int(p1[1]) - 2):
        x = p0[0] + (y - p0[1]) / (p1[1] - p0[1]) * (p1[0] - p0[0])
        assert is_white(img, y, int(math.floor(x + 0.5))), y


# ---------------------------------------------------------------------------
# 3. 모양: 흰 선 + 양쪽 검은 선, 윤곽보다 가늘게, 새 색 없음, 윤곽 아래
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("ow", list(range(2, 41)))
def test_계측_흰_선은_윤곽_흰_선보다_가늘다(ow):
    mw, mb = qa._measure_line_widths(ow)
    ob = max(1, qa._round(ow / 2.0))                   # 윤곽의 바깥 검은 선(qa_style·_object_line 의 규칙)
    assert mw % 2 == 1 and mw < ow and mb >= 1
    assert mw + 2 * mb <= ow + ob                       # 전체 굵기도 윤곽(흰 + 바깥 검정)보다 굵지 않음
    assert mw / 2.0 + mb <= ow // 2 + ob                # 선 끝의 검은 띠가 윤곽 바깥 띠 안에 듦(물체 밖으로 안 나옴)


def test_굵기_예시():
    assert [qa._measure_line_widths(w) for w in (2, 3, 4, 6, 7, 8, 18)] == [
        (1, 1), (1, 1), (3, 1), (3, 1), (3, 1), (5, 2), (9, 4)]


@pytest.mark.parametrize("line_width, ow", [(None, 2), (4, 4), (8, 8), (14, 14)])
def test_그린_선의_흰_폭과_검은_폭(line_width, ow):
    """가로 선을 가로지르는 한 열에서 흰 픽셀 수 = 계측 흰 선, 그 위아래 검은 픽셀 수 = 검은 선."""
    lab = np.zeros((300, 400), np.int32)
    lab[50:251, 50:351] = 1
    rgb = np.full((300, 400, 3), 128, np.uint8)
    info = {}
    img = draw_qa(rgb, lab, numbers=False, line_width=line_width, info=info,
                  measure_lines={1: [((100, 150), (300, 150))]})
    mw, mb = qa._measure_line_widths(ow)
    assert info["measure_lines"] == [(1, ((100.0, 150.0), (300.0, 150.0)), mw, mb)]
    col = img[:, 200]
    whites = [y for y in range(300) if np.all(col[y] == WHITE) and 60 < y < 240]
    blacks = [y for y in range(300) if np.all(col[y] == BLACK) and 60 < y < 240]
    assert whites == list(range(150 - mw // 2, 150 + mw // 2 + 1))
    assert blacks == [y for y in range(150 - mw // 2 - mb, 150 + mw // 2 + mb + 1) if y not in whites]


def test_물체마다_그_윤곽에_맞춘_굵기(scenes):
    """line_width 를 주지 않으면 물체 윤곽이 물체 지름으로 가늘어지므로(_object_line) 계측 선도 그 물체 것에 맞춥니다."""
    lab = np.zeros((4000, 3000), np.int32)
    lab[_ellipse_mask((4000, 3000), 1500, 2000, 900, 400, 0)] = 1   # 큰 물체: 윤곽 흰 5 px(긴 변 4000 → 5)
    lab[_ellipse_mask((4000, 3000), 300, 300, 20, 10, 0)] = 2       # 작은 물체: 지름 / 15 로 가늘어짐(흰 2 px)
    rgb = np.full(lab.shape + (3,), 128, np.uint8)
    info = {}
    draw_qa(rgb, lab, numbers=False, info=info,
            measure_lines={1: [((700, 2000), (2300, 2000))], 2: [((282, 300), (318, 300))]})
    style = qa.qa_style(lab.shape, None)
    ow1 = sum(qa._object_line(style, int((lab == 1).sum()))[:2])
    ow2 = sum(qa._object_line(style, int((lab == 2).sum()))[:2])
    assert (ow1, ow2) == (5, 2)
    assert [(k, w, b) for k, _, w, b in info["measure_lines"]] == [
        (1,) + qa._measure_line_widths(ow1), (2,) + qa._measure_line_widths(ow2)]
    assert info["measure_lines"][0][2] == 3 and info["measure_lines"][1][2] == 1


def _ellipse_mask(shape, cx, cy, a, b, ang):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]].astype(np.float64)
    th = math.radians(ang)
    dx, dy = xx - cx, yy - cy
    u = dx * math.cos(th) + dy * math.sin(th)
    v = -dx * math.sin(th) + dy * math.cos(th)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


@pytest.mark.parametrize("ang", [0, 17, 30, 45, 73, 90, 120, 163])
@pytest.mark.parametrize("line_width", [None, 6])
def test_볼록한_물체의_선은_물체_밖으로_나오지_않는다(ang, line_width):
    """선을 윤곽 아래에 그리므로, 선 때문에 바뀐 픽셀은 모두 물체 안입니다(선 끝의 둥근 검은 띠는 윤곽이 덮음)."""
    shape = (400, 400)
    lab = _ellipse_mask(shape, 200.3, 199.6, 120, 50, ang).astype(np.int32)
    rgb = np.full(shape + (3,), 128, np.uint8)
    (row,) = measure_objects_sg(lab > 0)
    lines = {1: [row["SG_draw"]["L"], row["SG_draw"]["W"]]}
    plain = draw_qa(rgb, lab, numbers=False, line_width=line_width)
    drawn = draw_qa(rgb, lab, numbers=False, line_width=line_width, measure_lines=lines)
    changed = np.any(plain != drawn, axis=2)
    assert changed.sum() > 300
    assert not np.any(changed & (lab == 0))
    # 바뀐 픽셀은 흰색이나 검정뿐(새 색 없음)
    vals = drawn[changed]
    assert np.all(np.all(vals == WHITE, axis=1) | np.all(vals == BLACK, axis=1))


def test_선_색은_흰색과_검정뿐이고_틸블루가_없다(scenes):
    rgb = np.full(scenes["rgb"].shape, 128, np.uint8)            # 회색 사진에 정조 장면의 라벨
    res = scenes["res"]
    out = draw_qa(rgb, res["labels"], numbers=True, flags=res["objects"], excluded=res["excluded"],
                  measure_lines=sg_lines(res))
    assert np.all(out[..., 0] == out[..., 1]) and np.all(out[..., 1] == out[..., 2])
    accent = np.array(colors.hex_to_rgb(colors.ACCENT), dtype=np.uint8)
    assert not np.all(out == accent, axis=2).any()


def test_알약은_선_위에_그리고_선은_알약_바탕_밑으로_회색으로_비친다():
    """번호 알약(검정 60 %)은 계측 선 위에 그립니다. 흰 선 위의 알약 바탕은 102(흰 사진 위 알약과 같은 밝기)."""
    rgb, lab = rect_scene()
    info = {}
    out = draw_qa(rgb, lab, numbers=True, info=info, measure_lines={1: [((52, 60), (148, 60))]})
    ((text, (x, y, w, h, f), kind),) = info["pills"]
    assert text == "1" and kind == "number" and y < 60 < y + h
    row = out[60, x:x + w, 0]
    assert 102 in row.tolist()                                        # 흰 선 위의 알약 바탕(255 × 0.4)
    assert is_white(out, 60, x - 3) and is_white(out, 60, x + w + 2)   # 알약 밖은 흰 선 그대로


def test_선의_검은_띠가_다른_선의_흰_선을_끊지_않는다():
    rgb, lab = rect_scene()
    out = draw_qa(rgb, lab, numbers=False, measure_lines={1: [((60, 60), (140, 60))], })
    out2 = draw_qa(rgb, lab, numbers=False, measure_lines={1: [((60, 60), (140, 60)), ((100, 45), (100, 75))]})
    assert all(is_white(out2, 60, x) for x in range(60, 141))
    assert all(is_white(out, 60, x) for x in range(60, 141))


def test_사진_밖으로_나간_선은_잘라_그린다():
    rgb, lab = rect_scene()
    out = draw_qa(rgb, lab, numbers=False, measure_lines={1: [((-50, 60), (400, 60)), ((-30, -30), (-10, -10))]})
    assert out.shape == rgb.shape
    assert is_white(out, 60, 100)


# ---------------------------------------------------------------------------
# 4. 잘못된 입력
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad, match", [
    ([((0, 0), (1, 1))], "dict"),
    ({2: [((0, 0), (1, 1))]}, "라벨 영상에 없습니다"),
    ({0: [((0, 0), (1, 1))]}, "1 이상"),
    ({True: [((0, 0), (1, 1))]}, "1 이상"),
    ({"1": [((0, 0), (1, 1))]}, "1 이상"),
    ({1: ((0, 0), (1, 1), (2, 2))}, "유한한 실수"),
    ({1: "선"}, "선분 목록"),
    ({1: [((0, 0),)]}, "두 점"),
    ({1: [((0, float("nan")), (1, 1))]}, "유한한 실수"),
    ({1: [((0, float("inf")), (1, 1))]}, "유한한 실수"),
    ({1: [((0, 1, 2), (1, 1))]}, "유한한 실수"),
    ({1: [(("0", 1), (1, 1))]}, "유한한 실수"),
    ({1: [((True, 1), (1, 1))]}, "유한한 실수"),
    ({1: [None]}, "두 점"),
])
def test_잘못된_계측_선은_거절한다(bad, match):
    rgb, lab = rect_scene()
    with pytest.raises(ValueError, match=match):
        draw_qa(rgb, lab, measure_lines=bad)


def test_길이_0_인_선분은_점_하나로_그린다():
    rgb, lab = rect_scene()
    out = draw_qa(rgb, lab, numbers=False, measure_lines={1: [((100, 60), (100, 60))]})
    assert is_white(out, 60, 100) and is_black(out, 60, 99) and is_black(out, 59, 100)
    assert not is_white(out, 60, 101)


def test_numpy_정수_번호와_좌표도_받는다():
    rgb, lab = rect_scene()
    a = draw_qa(rgb, lab, numbers=False, measure_lines={1: [((70, 60), (130, 60))]})
    b = draw_qa(rgb, lab, numbers=False,
                measure_lines={np.int64(1): [np.array([[70, 60], [130, 60]], dtype=np.int32)]})
    assert np.array_equal(a, b)


# ---------------------------------------------------------------------------
# 5. 내보내기: 기본 정의가 SG 이면 선을 그린다
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", sorted(Q.EXPORT_CASES))
def test_내보내기_QA_는_SG_정의이면_길이_선과_폭_선을_그린다(scenes, name):
    res, rgb = scenes["res"], scenes["rgb"]
    user = Q.EXPORT_CASES[name]
    plain, pinfo = Q.export_qa(export, res, rgb, user, "Feret")
    drawn, info = Q.export_qa(export, res, rgb, user, "SG")
    want = sg_lines(res, skip=set(user))
    assert len(want) == len(res["rows"]) - len(user)
    got = {}
    for k, seg, _, _ in info["measure_lines"]:
        got.setdefault(k, []).append([list(seg[0]), list(seg[1])])
    assert got == want                                             # SG_draw 그대로, 뺀 물체 없음
    # 알약 자리는 같고, 바뀐 픽셀은 선 둘레(둥근 띠) 안에만 있습니다.
    assert info["pills"] == pinfo["pills"]
    changed = np.any(plain != drawn, axis=2)
    assert changed.sum() > 1000
    near = np.zeros(changed.shape, bool)
    for k, (p0, p1), mw, mb in info["measure_lines"]:
        x0, y0 = int(min(p0[0], p1[0]) - 10), int(min(p0[1], p1[1]) - 10)
        x1, y1 = int(max(p0[0], p1[0]) + 11), int(max(p0[1], p1[1]) + 11)
        x0, y0 = max(0, x0), max(0, y0)
        near[y0:y1, x0:x1] |= qa._capsule_mask(p0, p1, mw / 2.0 + mb, x0, y0, x1, y1)
    assert not np.any(changed & ~near)
    for k in user:                                                 # 뺀 물체 자리에는 선이 없습니다
        assert not np.any(changed & (res["labels"] == k))


def test_내보내기_결과_폴더의_QA_그림과_분석_조건(scenes, tmp_path, monkeypatch):
    """export_results(definition='SG') 는 선을 그린 QA 그림을 쓰고, 분석 조건에 'QA 그림의 길이 선·폭 선' 줄을 둡니다.
    다른 정의에서는 그 줄이 없습니다."""
    from openpyxl import load_workbook

    from plantimg.api import read_image, write_image
    from plantimg.export import export_results
    res, rgb = scenes["res"], scenes["rgb"]
    src = tmp_path / "원본 사진"
    path = str(src / "정조 합성.png")
    write_image(path, rgb)
    import hashlib
    with open(path, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    seen = []
    real = export.draw_qa

    def spy(*args, **kwargs):
        seen.append(dict(kwargs))
        return real(*args, **kwargs)

    monkeypatch.setattr(export, "draw_qa", spy)
    rows = {}
    for definition in ("Feret", "SG"):
        item = dict(Q.export_item(res, [3]), path=path, sha256=sha)
        out = export_results([item], str(tmp_path / ("결과 " + definition)), definition=definition)
        qa_path = os.path.join(out["folder"], "QA", "정조 합성_QA.jpg")
        assert read_image(qa_path).shape == rgb.shape
        wb = load_workbook(os.path.join(out["folder"], "개체별_결과.xlsx"), read_only=True)
        rows[definition] = {(r[0], r[1]): r[2] for r in wb["분석 조건"].iter_rows(min_row=2, values_only=True)}
        wb.close()
    assert "measure_lines" not in seen[0]                           # Feret: 예전과 같은 인자로 부름
    assert set(seen[1]["measure_lines"]) == {r["label"] for r in res["sg_rows"]} - {3}
    assert ("(공통)", export.QA_LINES_ROW) not in rows["Feret"]
    assert rows["SG"][("(공통)", export.QA_LINES_ROW)] == export.QA_LINES_NOTE
    assert set(rows["SG"]) - set(rows["Feret"]) == {("(공통)", export.QA_LINES_ROW)}


def test_잴_수_없는_물체는_선이_없다(scenes):
    res = dict(scenes["res"])
    bad = int(res["sg_rows"][0]["label"])
    res["sg_rows"] = [dict(r, SG_draw=None) if r["label"] == bad else r for r in res["sg_rows"]]
    img, info = Q.export_qa(export, res, scenes["rgb"], [], "SG")
    assert bad not in {k for k, _, _, _ in info["measure_lines"]}
    assert len(info["measure_lines"]) == 2 * (len(res["sg_rows"]) - 1)


# ---------------------------------------------------------------------------
# 6. 문서
# ---------------------------------------------------------------------------

def test_DESIGN_2_4_에_계측_선_행이_있다():
    with open(os.path.join(ROOT, "docs", "DESIGN.md"), encoding="utf-8") as f:
        text = f.read()
    part = text.split("### 2.4", 1)[1].split("## 3.", 1)[0]
    (line,) = [ln for ln in part.splitlines() if ln.startswith("| 계측 선(SG 길이·폭) |")]
    assert "흰 선 + 양쪽 검은 선" in line and "윤곽보다 가늘게" in line and "새 색을 쓰지 않는다" in line
    assert qa.MEASURE_LINE_COLOR == colors.PHOTO_OUTLINE and qa.MEASURE_HALO_COLOR == colors.PHOTO_OUTLINE_OUTER


# ---------------------------------------------------------------------------
# 6. 큰 사진의 긴 대각선(SG 재수정 Q-01, 2026-12-10): 선분을 토막으로 나눠 칠해도 그림은 같고, 메모리는 작다
# ---------------------------------------------------------------------------

def _old_draw_measure_lines(img, lines):
    """바탕(SG 4단계 커밋 2bcbb8c)의 _draw_measure_lines 를 이 시험 안에 옮겨 적은 것: 선분마다 그 외접 사각형(+ 굵기)
    하나로 _capsule_mask 를 부릅니다. 고친 코드가 이것과 픽셀까지 같은 그림을 내야 합니다."""
    height, width = img.shape[:2]
    plans = []
    for _, p0, p1, white, black in lines:
        r_white = white / 2.0
        r_full = r_white + black
        x0 = max(0, int(math.floor(min(p0[0], p1[0]) - r_full)))
        y0 = max(0, int(math.floor(min(p0[1], p1[1]) - r_full)))
        x1 = min(width, int(math.floor(max(p0[0], p1[0]) + r_full)) + 1)
        y1 = min(height, int(math.floor(max(p0[1], p1[1]) + r_full)) + 1)
        if x0 >= x1 or y0 >= y1:
            continue
        plans.append((p0, p1, r_white, r_full, x0, y0, x1, y1))
    for p0, p1, _, r_full, x0, y0, x1, y1 in plans:
        img[y0:y1, x0:x1][qa._capsule_mask(p0, p1, r_full, x0, y0, x1, y1)] = qa.MEASURE_HALO_COLOR
    for p0, p1, r_white, _, x0, y0, x1, y1 in plans:
        img[y0:y1, x0:x1][qa._capsule_mask(p0, p1, r_white, x0, y0, x1, y1)] = qa.MEASURE_LINE_COLOR


def _random_lines(rng, h, w):
    lines = []
    for k in range(int(rng.integers(1, 5))):
        kind = int(rng.integers(0, 5))
        if kind == 0:                                   # 정수 좌표(사진 밖 포함)
            p0 = (float(rng.integers(-5, w + 5)), float(rng.integers(-5, h + 5)))
            p1 = (float(rng.integers(-5, w + 5)), float(rng.integers(-5, h + 5)))
        elif kind == 1:                                 # 수평 또는 수직
            p0 = (float(rng.uniform(-20, w + 20)), float(rng.uniform(-20, h + 20)))
            step = float(rng.uniform(-900, 900))
            p1 = (p0[0] + step, p0[1]) if rng.integers(2) else (p0[0], p0[1] + step)
        elif kind == 2:                                 # 길이 0
            p0 = (float(rng.uniform(0, w)), float(rng.uniform(0, h)))
            p1 = p0
        elif kind == 3:                                 # 반 픽셀 좌표(경계에 걸치는 픽셀)
            p0 = (float(rng.integers(0, w)) + 0.5, float(rng.integers(0, h)) + 0.5)
            p1 = (float(rng.integers(0, w)) + 0.5, float(rng.integers(0, h)) + 0.5)
        else:
            p0 = (float(rng.uniform(-20, w + 20)), float(rng.uniform(-20, h + 20)))
            p1 = (float(rng.uniform(-20, w + 20)), float(rng.uniform(-20, h + 20)))
        white = int(rng.choice([1, 3, 5, 7, 9]))
        black = max(1, white // 2) if rng.integers(3) else int(rng.integers(1, 6))
        lines.append((k + 1, p0, p1, white, black))
    return lines


@pytest.mark.parametrize("step", [None, 1, 3, 7, 64])
def test_토막으로_칠한_계측_선은_외접_사각형_하나로_칠한_그림과_같다(monkeypatch, step):
    """무작위 선분(길이 0, 수평·수직, 반 픽셀, 사진 밖, 여러 토막에 걸친 긴 선)을 무작위 사진에 칠해 견줍니다.
    step 은 토막 길이(_MEASURE_LINE_STEP)를 줄여 토막 경계를 많이 만든 것입니다(None 은 그대로)."""
    if step is not None:
        monkeypatch.setattr(qa, "_MEASURE_LINE_STEP", step)
    rng = np.random.default_rng(20261210 + (step or 0))
    for _ in range(120 if step in (None, 64) else 25):
        h, w = int(rng.integers(5, 700)), int(rng.integers(5, 700))
        lines = _random_lines(rng, h, w)
        want = rng.integers(0, 256, (h, w, 3), dtype=np.uint8)
        got = want.copy()
        _old_draw_measure_lines(want, lines)
        qa._draw_measure_lines(got, lines)
        assert np.array_equal(got, want), (h, w, lines)


def test_긴_선은_토막으로_나눠_칠하고_토막_창은_작다(monkeypatch):
    """_capsule_mask 가 받는 창이 (토막 길이 + 굵기 + 여유)² 를 넘지 않습니다(선 길이와 상관없이)."""
    seen = []
    real = qa._capsule_mask

    def spy(p0, p1, radius, x0, y0, x1, y1):
        seen.append((x1 - x0) * (y1 - y0))
        return real(p0, p1, radius, x0, y0, x1, y1)

    monkeypatch.setattr(qa, "_capsule_mask", spy)
    img = np.full((7016, 4960, 3), 128, np.uint8)
    qa._draw_measure_lines(img, [(1, (200.0, 200.0), (4700.0, 6800.0), 5, 2)])
    step = qa._MEASURE_LINE_STEP
    n = math.ceil(math.hypot(4500, 6600) / step)
    assert len(seen) == 2 * n                                    # 검은 띠, 흰 선 각각 n 토막
    assert max(seen) <= (step + 2 * (2.5 + 2) + 4) ** 2
    assert np.any(np.all(img == WHITE, axis=2))


def test_큰_사진의_긴_대각선_하나도_메모리와_시간이_작다():
    """A4 600 dpi(4960 × 7016) 사진을 비스듬히 가로지르는 선 하나. 바탕 코드는 이 선에 +1138 MB·6.8 초였습니다
    (검증 Q-01 재현, 2026-12-10). 사진 배열은 재기 전에 만들고, 그리는 동안의 새 할당만 tracemalloc 으로 잽니다."""
    import time
    import tracemalloc

    img = np.full((7016, 4960, 3), 128, np.uint8)
    tracemalloc.start()
    try:
        t0 = time.perf_counter()
        qa._draw_measure_lines(img, [(1, (200.0, 200.0), (4700.0, 6800.0), 5, 2)])
        dt = time.perf_counter() - t0
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 32 * 1024 * 1024, peak                         # 바탕 코드는 1 GB 넘게 할당함
    assert dt < 3.0, dt
    # 선은 끝에서 끝까지 이어져 있습니다(한가운데와 두 끝 근처의 픽셀이 흰색)
    for t in (0.001, 0.5, 0.999):
        x, y = 200.0 + t * 4500.0, 200.0 + t * 6600.0
        assert is_white(img, int(round(y)), int(round(x))), t


# ---------------------------------------------------------------------------
# 7. 물체마다 윤곽에 맞춘 굵기(SG 재수정 Q-02, 2026-12-10): 윤곽 흰 굵기 2~9 를 모두 그려 봅니다
# ---------------------------------------------------------------------------

def _white_runs(column):
    """한 열(bool)에서 흰 칸이 이어진 (시작, 길이) 목록."""
    out, y, n = [], 0, len(column)
    while y < n:
        if column[y]:
            s = y
            while y < n and column[y]:
                y += 1
            out.append((s, y - s))
        else:
            y += 1
    return out


@pytest.mark.parametrize("ow", list(range(2, 10)))
def test_윤곽_흰_굵기마다_계측_선이_그보다_가늘다(ow):
    """line_width 를 주지 않으면 계측 선 굵기는 그 물체 윤곽의 흰 굵기(k_in + k_out)로 정합니다.

    사진의 긴 변을 흰 굵기 ow 가 나오는 크기(긴 변 ≥ (ow − 0.5) × 800 px)로, 물체를 지름 15 × ow + 7.5 px 원으로
    두면 그 물체의 윤곽 흰 굵기가 정확히 ow 입니다(qa_style·_object_line 의 규칙. 이 시험 안에서 그린 그림으로도
    셉니다). ow 가 3·7 처럼 4 로 나눈 나머지가 3 이면 ow 와 ow + 1 의 계측 굵기가 달라, 굵기를 잘못 정하면 잡힙니다."""
    long_side = max(800, int(math.ceil((ow - 0.5) * 800)) + 1)
    lab = np.zeros((long_side, 400), np.int32)
    r = (15 * ow + 7.5) / 2.0
    yy, xx = np.mgrid[0:long_side, 0:400]
    centres = [(200, 150 + 250 * i) for i in range(3)]
    for i, (cx, cy) in enumerate(centres):
        lab[(yy - cy) ** 2 + (xx - cx) ** 2 <= r * r] = i + 1
    rgb = np.full(lab.shape + (3,), 128, np.uint8)
    info = {}
    lines = {i + 1: [((cx - 0.6 * r, float(cy)), (cx + 0.6 * r, float(cy)))] for i, (cx, cy) in enumerate(centres)}
    img = draw_qa(rgb, lab, numbers=False, info=info, measure_lines=lines)
    style = qa.qa_style(lab.shape, None)
    for k in (1, 2, 3):
        k_in, k_out, _, _ = qa._object_line(style, int((lab == k).sum()))
        assert k_in + k_out == ow
    mw, mb = qa._measure_line_widths(ow)
    assert [(k, w, b) for k, _, w, b in info["measure_lines"]] == [(k, mw, mb) for k in (1, 2, 3)]
    # 그린 그림에서 센 굵기: 가운데 열에서 위쪽 윤곽의 흰 칸 수 = ow, 계측 선의 흰 칸 수 = mw < ow
    for cx, cy in centres:
        runs = _white_runs(np.all(img[:, cx] == WHITE, axis=1)[cy - 150 + 25:cy + 125])
        top, line, bottom = runs
        assert top[1] == ow and bottom[1] == ow, runs
        assert line[1] == mw and mw < ow, runs
