"""Phase 6 줄기 단면의 강 엔진 시험(설계 2.7·7.2). C03 합성 장면(강면적비 38.7004 %)과 작은 라벨 장면."""

import math
import os
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from p5_helpers import load_synth  # noqa: E402

from plantimg import parts  # noqa: E402
from plantimg.measure import measure_labels  # noqa: E402
from plantimg.pipeline import analyze_image  # noqa: E402

SYNTH = load_synth()


def _samples(colors):
    return {"배경": colors["배경"], "조직": colors["옅은조직"], "염색 조직": colors["진한조직"]}


def _analyze(rgb, colors, settings=None, mm=None):
    return analyze_image(rgb, samples=_samples(colors), recipe="줄기 단면", settings=settings, mm_per_px=mm)


def _codes(warns):
    return [w["code"] for w in warns]


@pytest.fixture(scope="module")
def c03():
    sc = SYNTH.scene_c03_stem_section()
    return sc, _analyze(sc["rgb"], sc["colors"])


def test_c03_values(c03):
    sc, res = c03
    assert len(res["rows"]) == 1
    rows, warns = parts.measure_lumen(res["labels"])
    r = rows[1]
    assert r["outer_px"] == sc["n_inside"] == 263904
    assert r["lumen_px"] == sc["n_lumen"] == 102132
    assert r["lumen_pct"] == 100.0 * 102132 / 263904
    assert r["lumen_pct"] == 38.700436522371774
    assert r["other_holes_px"] == 0
    assert res["rows"][0]["Area"] == 161772.0
    t = (math.sqrt(4.0 * 263904 / math.pi) - math.sqrt(4.0 * 102132 / math.pi)) / 2.0
    assert r["wall_thickness"] == t == 109.52888788941206
    assert r["outer_px"] == r["object_px"] + r["lumen_px"] + r["other_holes_px"]      # 항등식
    assert r["wall_area"] == res["rows"][0]["Area"] + r["other_holes_area"]
    assert warns == []


def test_c03_with_scale(c03):
    sc, _ = c03
    s = 25.4 / 600
    res = _analyze(sc["rgb"], sc["colors"], mm=s)
    r = parts.measure_lumen(res["labels"], mm_per_px=s)[0][1]
    assert r["outer_area"] == float(263904) * s * s
    assert r["lumen_area"] == float(102132) * s * s
    assert r["wall_area"] == float(263904 - 102132) * s * s
    assert r["wall_thickness"] == 109.52888788941206 * s
    assert r["lumen_pct"] == 38.700436522371774
    # 넓이 식이 measure_labels 의 Area 와 비트까지 같음(C-19)
    for px, key in ((263904, "outer_area"), (102132, "lumen_area")):
        m = np.zeros((600, 600), dtype=np.uint8)
        m.ravel()[:px] = 1
        assert r[key] == measure_labels(m, mm_per_px=s)[0]["Area"]


def test_extra_small_hole(c03):
    sc, _ = c03
    rgb = sc["rgb"].copy()
    yy, xx = np.mgrid[:rgb.shape[0], :rgb.shape[1]]
    # 고리의 옅은 조직(관다발 사이)에 반지름 6 구멍
    hole = (xx - 330) ** 2 + (yy - (310 - 240)) ** 2 <= 36
    assert (sc["truth"][hole] == sc["names"].index("옅은조직")).all()
    rgb[hole] = sc["colors"]["배경"]
    res = _analyze(rgb, sc["colors"])
    r = parts.measure_lumen(res["labels"])[0][1]
    assert r["other_holes_px"] == int(hole.sum())
    assert r["lumen_px"] == 102132 and r["n_holes"] == 2
    assert r["wall_area"] == float(263904 - 102132)


def test_solid_disk_has_no_lumen(c03):
    sc, _ = c03
    rgb = sc["rgb"].copy()
    from scipy import ndimage
    lumen = ndimage.binary_fill_holes(sc["truth"] != 0) & (sc["truth"] == 0)
    assert int(lumen.sum()) == 102132
    rgb[lumen] = sc["colors"]["옅은조직"]
    res = _analyze(rgb, sc["colors"])
    rows, warns = parts.measure_lumen(res["labels"])
    r = rows[1]
    assert r["lumen_area"] is None and r["lumen_pct"] is None and r["wall_thickness"] is None
    assert r["wall_area"] == r["outer_area"] and r["other_holes_area"] == 0.0
    assert _codes(warns) == ["lumen_missing"]


def test_fill_on(c03):
    sc, _ = c03
    res = _analyze(sc["rgb"], sc["colors"], settings={"fill": True})
    rows, warns = parts.measure_lumen(res["labels"], fill_used=res["conditions"]["objects"]["fill"])
    assert rows[1]["lumen_pct"] is None
    assert _codes(warns) == ["lumen_fill_on"]
    # 교차 확인(C-19): 메우기를 켠 면적 열 == 메우기를 끄고 잰 outer_px
    assert res["rows"][0]["Area"] == 263904.0


def test_object_inside_lumen(c03):
    sc, _ = c03
    rgb = sc["rgb"].copy()
    yy, xx = np.mgrid[:rgb.shape[0], :rgb.shape[1]]
    blob = (xx - 330) ** 2 + (yy - 310) ** 2 <= 400
    rgb[blob] = sc["colors"]["진한조직"]
    res = _analyze(rgb, sc["colors"])
    assert len(res["rows"]) == 2
    rows, warns = parts.measure_lumen(res["labels"])
    ring = max(rows, key=lambda k: rows[k]["outer_px"])
    other = [k for k in rows if k != ring][0]
    assert rows[ring]["lumen_px"] == 102132                       # 강에 그 물체 픽셀도 들어감
    assert rows[ring]["enclosed_objects"] == [other]
    w = warns[_codes(warns).index("lumen_objects")]
    assert w["details"]["enclosed"] == {ring: [other]}


def _ring(shape, box, holes):
    lab = np.zeros(shape, dtype=np.int32)
    y0, y1, x0, x1 = box
    lab[y0:y1, x0:x1] = 1
    for hy0, hy1, hx0, hx1 in holes:
        lab[hy0:hy1, hx0:hx1] = 0
    return lab


def test_diagonal_gap_hole_is_lumen():
    lab = np.zeros((14, 14), dtype=np.int32)
    lab[2:12, 2:12] = 1
    lab[5:9, 5:9] = 0                       # 16 px 구멍
    for k in range(3):                      # (2,2)·(3,3)·(4,4): 대각으로만 이어진 틈
        lab[2 + k, 2 + k] = 0
    assert len(measure_labels(lab)) == 1    # 물체는 8-연결 한 덩어리
    r = parts.measure_lumen(lab)[0][1]
    assert r["lumen_px"] == 16
    assert r["n_holes"] == 3                # 16 px 구멍 + 대각 틈의 외딴 픽셀 둘((3,3), (4,4))


def test_two_holes_touching_diagonally():
    lab = _ring((16, 16), (2, 14, 2, 14), [(4, 6, 4, 6), (6, 8, 6, 8)])
    r = parts.measure_lumen(lab)[0][1]
    assert r["n_holes"] == 2
    assert r["lumen_px"] == 4 and r["other_holes_px"] == 4


@pytest.mark.parametrize("second,many", [((10, 20, 30, 40), True), ((10, 20, 30, 35), True),
                                         ((10, 12, 30, 35), False)])
def test_lumen_many(second, many):
    # 가장 큰 구멍 10×10 = 100 px, 둘째: 같은 크기 100, 절반 50, 10 %(2×5)
    lab = _ring((60, 60), (5, 55, 5, 55), [(10, 20, 10, 20), second])
    rows, warns = parts.measure_lumen(lab)
    r = rows[1]
    sy0, sy1, sx0, sx1 = second
    assert r["second_px"] == (sy1 - sy0) * (sx1 - sx0)
    assert ("lumen_many" in _codes(warns)) == many
    if many:
        w = warns[_codes(warns).index("lumen_many")]
        assert w["details"]["second_px"] == {1: r["second_px"]}
        assert w["details"]["lumen_px"] == {1: 100}
        assert w["level"] == "warning"


def test_lumen_edge(c03):
    sc, _ = c03
    rgb = np.ascontiguousarray(sc["rgb"][40:, :])              # 고리 윗부분이 사진 테두리에 닿게 자름
    res = _analyze(rgb, sc["colors"])
    edge = [int(o["label"]) for o in res["objects"] if "edge" in (o.get("flags") or [])]
    assert edge == [1]
    rows, warns = parts.measure_lumen(res["labels"], edge_labels=edge)
    assert rows[1]["edge"] is True
    w = warns[_codes(warns).index("lumen_edge")]
    assert w["level"] == "info" and w["details"]["labels"] == [1]


def test_lumen_outline(c03):
    sc, res = c03
    masks = {}
    parts.measure_lumen(res["labels"], masks=masks)
    out, cut = parts.part_outlines(res["labels"], masks)
    p = np.asarray(out[1][0], dtype=float)
    q = np.roll(p, -1, axis=0)
    assert 0.5 * abs(np.sum(p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0])) == 102132
    assert cut == 0


def test_fill_on_wall_blank(c03):
    """검증 F1: 구멍 메우기를 켜면 강이 단면에 채워져 벽면적도 알 수 없습니다. 벽면적·그밖구멍도 빈칸입니다
    (바깥면적은 강까지 든 단면 전체 넓이라 그대로 냅니다)."""
    sc, _ = c03
    res = _analyze(sc["rgb"], sc["colors"], settings={"fill": True})
    rows, warns = parts.measure_lumen(res["labels"], fill_used=True)
    r = rows[1]
    assert r["outer_px"] == 263904 and r["outer_area"] == 263904.0
    for key in ("lumen_area", "lumen_pct", "wall_area", "wall_thickness", "other_holes_area"):
        assert r[key] is None, key
    msg = parts.PART_TEXTS["lumen_fill_on"][0]
    assert "벽면적" in msg and "그밖구멍" in msg
    # 메우기를 끈 분석은 값이 그대로입니다.
    res0 = _analyze(sc["rgb"], sc["colors"])
    r0 = parts.measure_lumen(res0["labels"], fill_used=False)[0][1]
    assert r0["wall_area"] == 263904.0 - 102132.0 and r0["other_holes_area"] == 0.0
