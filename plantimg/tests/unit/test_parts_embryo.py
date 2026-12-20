"""Phase 6 배(색으로) 엔진 시험(설계 7.2). C01 합성 장면(tests/acceptance/synth.py)의 참 픽셀 수와 견줍니다."""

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
from plantimg.pipeline import BANNER_MAX_CHARS, analyze_image  # noqa: E402

SYNTH = load_synth()


def _analyze(rgb, colors, mm=None):
    return analyze_image(rgb, samples={k: v for k, v in colors.items()}, recipe="종자", mm_per_px=mm)


def _match(res, grains):
    """라벨 번호 → 장면 낟알(center 로 짝지음). 라벨 순서(래스터)와 grains 순서(왼→오)가 다릅니다."""
    out = {}
    for row in res["rows"]:
        k = int(row["Label"])
        out[k] = min(grains, key=lambda g: (g["center"][0] - row["X"]) ** 2 + (g["center"][1] - row["Y"]) ** 2)
    return out


@pytest.fixture(scope="module")
def c01():
    sc = SYNTH.scene_c01_grain_embryo()
    res = _analyze(sc["rgb"], sc["colors"])
    return sc, res


def test_c01_color_matches_truth(c01):
    sc, res = c01
    rows, warns = parts.measure_embryo_color(res["labels"], res["category_labels"], res["category_names"], "배")
    match = _match(res, sc["grains"])
    assert len(rows) == 3
    for k, g in match.items():
        r = rows[k]
        assert r["part_px"] == g["배"] and r["object_px"] == g["낟알"]
        assert r["pct"] == 100.0 * g["배"] / g["낟알"]
        assert r["rest_pct"] == 100.0 * g["배"] / (g["낟알"] - g["배"])
        assert r["area"] == float(g["배"])
        # 같은 분석의 Phase 5 범주 세기와 같음(C-19)
        assert r["part_px"] == res["ratios"][k]["counts"]["배"]
        # 길이·폭 = 장면 배 마스크(가장 큰 조각)를 measure_labels 로 직접 잰 값
        truth = (res["labels"] == k) & (sc["truth"] == sc["names"].index("배"))
        ref = measure_labels(truth.astype(np.uint8))[0]
        assert r["feret"] == ref["Feret"] and r["minferet"] == ref["MinFeret"]
        assert r["pieces"] == 1
    assert warns == []
    # 설계 [돌려 봄] 값(라벨 1 = 가운데 낟알)
    assert (rows[1]["object_px"], rows[1]["part_px"]) == (36198, 5742)
    assert rows[1]["pct"] == pytest.approx(15.8628, abs=1e-4)
    assert rows[1]["feret"] == pytest.approx(88.843, abs=1e-3)
    assert rows[1]["minferet"] == pytest.approx(84.853, abs=1e-3)
    assert 100.0 * sum(g["배"] for g in sc["grains"]) / sum(g["낟알"] for g in sc["grains"]) == pytest.approx(
        14.895, abs=1e-3)


def test_mm_and_px_relation(c01):
    sc, res = c01
    s = 25.4 / 600
    res_mm = _analyze(sc["rgb"], sc["colors"], mm=s)
    px, _ = parts.measure_embryo_color(res["labels"], res["category_labels"], res["category_names"])
    mm, _ = parts.measure_embryo_color(res_mm["labels"], res_mm["category_labels"], res_mm["category_names"],
                                       mm_per_px=s)
    for k in px:
        assert mm[k]["area"] == float(px[k]["part_px"]) * s * s
        assert mm[k]["pct"] == px[k]["pct"] and mm[k]["rest_pct"] == px[k]["rest_pct"]
        assert mm[k]["feret"] == pytest.approx(px[k]["feret"] * s, rel=1e-12)
        assert mm[k]["minferet"] == pytest.approx(px[k]["minferet"] * s, rel=1e-12)


@pytest.mark.parametrize("blur,noise", [(1.0, 3.0), (2.0, 3.0), (3.0, 5.0)])
def test_blurred_pieces_report(c01, blur, noise):
    sc, _ = c01
    rgb = SYNTH.degrade(sc["rgb"], blur, noise)
    res = _analyze(rgb, sc["colors"])
    rows, warns = parts.measure_embryo_color(res["labels"], res["category_labels"], res["category_names"])
    report = []
    for k, r in sorted(rows.items()):
        e = r["part_px"]
        assert r["outside_pct"] == 100.0 * (e - r["largest_px"]) / e
        report.append((k, r["object_px"], e, r["pieces"], round(r["outside_pct"], 3)))
    print("blur", blur, "noise", noise, report)
    multi = [k for k, r in rows.items() if r["pieces"] >= 2]
    codes = [w["code"] for w in warns]
    assert ("embryo_pieces" in codes) == bool(multi)
    if multi:
        w = warns[codes.index("embryo_pieces")]
        assert w["details"]["labels"] == sorted(multi)
        assert w["details"]["max_outside_pct"] == max(rows[k]["outside_pct"] for k in multi)


def test_no_embryo_grain(c01):
    sc, _ = c01
    rgb = sc["rgb"].copy()
    rgb[sc["truth"] == sc["names"].index("배")] = sc["colors"]["배유"]
    res = _analyze(rgb, sc["colors"])
    rows, warns = parts.measure_embryo_color(res["labels"], res["category_labels"], res["category_names"])
    for r in rows.values():
        assert r["area"] == 0.0 and r["pct"] == 0.0 and r["rest_pct"] == 0.0
        assert r["feret"] is None and r["minferet"] is None
    assert [w["code"] for w in warns] == ["embryo_none"]
    assert warns[0]["message"].startswith("배를 찾지 못한 낟알이 3개 있습니다.")
    assert warns[0]["details"]["labels"] == [1, 2, 3]


def test_two_piece_embryo(c01):
    sc, _ = c01
    rgb = sc["rgb"].copy()
    truth = sc["truth"].copy()
    # 가운데 낟알(라벨 1)의 배 가운데를 배유 색 띠로 끊어 두 조각으로
    emb = truth == sc["names"].index("배")
    ys, xs = np.nonzero(emb & (np.abs(np.arange(760)[None, :] - 380) < 120))
    cy = int(np.median(ys))
    band = emb.copy()
    band[:cy - 3] = False
    band[cy + 3:] = False
    band[:, :260] = False
    band[:, 500:] = False
    rgb[band] = sc["colors"]["배유"]
    res = _analyze(rgb, sc["colors"])
    rows, warns = parts.measure_embryo_color(res["labels"], res["category_labels"], res["category_names"])
    assert rows[1]["pieces"] == 2
    assert "embryo_pieces" in [w["code"] for w in warns]
    w = warns[[w["code"] for w in warns].index("embryo_pieces")]
    assert w["level"] == "info"
    assert "%.2f %%" % w["details"]["max_outside_pct"] in w["message"]


def test_no_category(c01):
    sc, res = c01
    rows, warns = parts.measure_embryo_color(res["labels"], res["category_labels"], ["배경", "배유", "씨눈"])
    assert all(r[f] is None for r in rows.values() for f in parts.EMBRYO_FIELDS)
    assert [w["code"] for w in warns] == ["embryo_no_category"]


def test_outline_masks_and_cut(c01):
    sc, res = c01
    masks = {}
    rows, _ = parts.measure_embryo_color(res["labels"], res["category_labels"], res["category_names"], masks=masks)
    out, cut = parts.part_outlines(res["labels"], masks)
    assert sorted(out) == [1, 2, 3] and cut == 0
    for k, polys in out.items():
        # 구멍 없는 배 조각의 윤곽 넓이 = 픽셀 수
        p = np.asarray(polys[0], dtype=float)
        q = np.roll(p, -1, axis=0)
        assert 0.5 * abs(np.sum(p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0])) == rows[k]["part_px"]
    n1 = len(out[1][0])
    out2, cut2 = parts.part_outlines(res["labels"], masks, max_vertices=n1 + 1)
    assert list(out2) == [1] and cut2 == 2


def test_banners_fit():
    for code, banner in parts.PART_BANNERS.items():
        text = banner % 9999 if "%d" in banner else banner
        assert len(text) <= BANNER_MAX_CHARS, code
        text.encode("cp949")
        assert "!" not in text
    for code, (message, advice) in parts.PART_TEXTS.items():
        assert "배 비율" not in message + advice
        assert "!" not in message + advice
        (message + advice).encode("cp949")
        assert parts.PART_LEVELS[code] in ("warning", "info")
    w = parts.part_warning("embryo_pieces", 3, {"labels": [1]}, extra_args=(1.234,))
    assert w["message"].endswith("많아야 1.23 %입니다.") and w["banner"] == "배가 여러 조각인 낟알 3개(길이·폭은 큰 조각)"
    assert math.isfinite(1.0)


def test_whole_grain_embryo_warns():
    """검증 F3: 낟알 전체가 배이면 배_배유_면적비가 빈칸(분모 0)이고, 그 까닭을 주의(embryo_whole)로 알립니다."""
    labels = np.zeros((40, 60), np.int32)
    labels[5:20, 5:25] = 1
    labels[5:20, 35:55] = 2
    cat = np.zeros_like(labels)
    cat[labels == 1] = 2                 # 1번은 전체가 배
    cat[5:10, 35:40] = 2                 # 2번은 일부만 배
    cat[(labels == 2) & (cat != 2)] = 1
    rows, warns = parts.measure_embryo_color(labels, cat, ["배경", "배유", "배"])
    assert rows[1]["pct"] == 100.0 and rows[1]["rest_pct"] is None
    assert rows[2]["rest_pct"] is not None
    codes = [w["code"] for w in warns]
    assert "embryo_whole" in codes
    w = warns[codes.index("embryo_whole")]
    assert w["details"]["labels"] == [1]
    assert "배_배유_면적비" in w["message"] and w["level"] == "warning"
    assert w["banner"] and len(w["banner"]) <= BANNER_MAX_CHARS
    # 직접 그리기 쪽도 같은 주의를 냅니다.
    drawn = {1: parts._embryo_row(1, labels[5:20, 5:25] == 1, 300, None)}
    assert "embryo_whole" in [x["code"] for x in parts.part_warnings("embryo", drawn, "draw", {})]


def test_summary_note_names_whole_grain():
    from plantimg import export as X
    assert "배유가 없는 낟알" in X.PART_SUMMARY_NOTE
