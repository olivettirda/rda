"""Phase 10(2026-12-22) 뺄 물체 후보 표시: 엔진(plantimg.pipeline)의 물체 표시 'odd_shape'·'short_piece' 와 알림 둘.

계획 P10-1·P10-2(주 작업자 PLAN_phase10, docs/SPEC.md 5.6, docs/DECISIONS.md 2026-12-22 Phase 10)를 봅니다.
- 종자 레시피에서 결과 물체가 10개 이상이면 계측 뒤 'objects'[i]['flags'] 끝에 표시를 더합니다.
  'odd_shape': 충실도 < 0.80 또는 넓이 > 3 × 기준 물체 넓이 중앙값. 'short_piece': Feret < 0.75 × 기준 물체 Feret 중앙값.
- 기준 물체는 many_small_objects 의 '작은 물체'(넓이 10번째 물체의 0.1배 미만)가 아닌 물체이고, 표시도 기준 물체에만
  붙습니다. 기준 물체의 충실도 중앙값이 0.80 미만이면 표시하지 않습니다.
- 9개 이하, 잎·줄기 단면 레시피에서는 표시·알림이 없습니다.
- 알림 'odd_shape_objects'·'short_pieces' 는 level 'info', WARNING_ORDER 맨 끝, 글 약속(BANNER_MAX_CHARS, cp949, 느낌표
  없음, 세 문장 이하, 번호 다섯 개 + '외 n개')을 지킵니다. 분석 조건(conditions['warnings'])에 code·message 가 남습니다.
- 결과 값(rows·sg_rows·labels)과 결과표(CSV·엑셀)는 표시가 있든 없든 같고, 결과표에는 표시·알림 글이 없습니다.
장면은 tests/unit/object_mark_scenes.py 의 합성 장면입니다(실제 사진이 아님). 기대값은 그린 모양(L 자, 큰 타원, 짧은
타원, 먼지)에서 나온 것이고, 수는 이 시험이 analyze_image 로 잰 값으로 확인합니다.
고치기 전 판(5fafaa3)에서는 표시와 알림이 없어(WARNING_ORDER 에 code 도 없음) 이 파일의 시험 대부분이 실패합니다.
"""

import datetime
import hashlib
import json
import os
import re

import numpy as np
import openpyxl
import pytest

from plantimg import pipeline
from plantimg.api import analyze_image, write_image
from plantimg.export import export_results

from . import object_mark_scenes as S

SETTINGS = {"min_area_px": 50}
NOW = datetime.datetime(2026, 12, 22, 9, 0, 0)
CODES = ("odd_shape_objects", "short_pieces")


def run(kinds, recipe="종자", mm_per_px=None, settings=SETTINGS):
    rgb = S.scene(kinds)
    return rgb, analyze_image(rgb, auto=True, mm_per_px=mm_per_px, recipe=recipe, settings=dict(settings))


def marked(res):
    return {int(o["label"]): [f for f in o["flags"] if f in ("odd_shape", "short_piece")] for o in res["objects"]}


def sentences(text):
    return [s for s in re.split(r"(?<=다\.)\s*", text) if s.strip()]


# ---------------------------------------------------------------------------
# 상수와 순서
# ---------------------------------------------------------------------------

def test_상수는_계획의_출발점과_같고_표시_이름은_QA_그림과_같다():
    from plantimg import qa
    assert pipeline.ODD_SHAPE_SOLIDITY == 0.80 and pipeline.ODD_SHAPE_AREA_RATIO == 3.0
    assert pipeline.SHORT_PIECE_FERET_RATIO == 0.75
    assert pipeline.OBJECT_MARK_MIN_COUNT == 10 == pipeline.MANY_SMALL_REF_RANK
    assert pipeline.OBJECT_MARK_RECIPES == ("종자",)
    assert pipeline.OBJECT_MARK_MIN_MEDIAN_SOLIDITY == pipeline.ODD_SHAPE_SOLIDITY
    assert (pipeline.ODD_SHAPE_FLAG, pipeline.SHORT_PIECE_FLAG) == ("odd_shape", "short_piece")
    assert (qa.ODD_FLAG, qa.SHORT_FLAG) == (pipeline.ODD_SHAPE_FLAG, pipeline.SHORT_PIECE_FLAG)
    for name in ("ODD_SHAPE_SOLIDITY", "ODD_SHAPE_AREA_RATIO", "SHORT_PIECE_FERET_RATIO", "OBJECT_MARK_MIN_COUNT",
                 "OBJECT_MARK_RECIPES", "ODD_SHAPE_FLAG", "SHORT_PIECE_FLAG", "OBJECT_MARK_MIN_MEDIAN_SOLIDITY"):
        assert name in pipeline.__all__, name


def test_알림_둘은_WARNING_ORDER_맨_끝이고_앞의_순서는_그대로다():
    order = pipeline.WARNING_ORDER
    assert order[-2:] == CODES
    assert order[:-2] == ("no_scale", "auto_threshold_disagree", "large_object", "edge_midtone_category",
                          "background_midtone_category", "thin_removed_objects", "thin_fragments",
                          "many_small_objects", "split_suspect", "edge_removed_largest")


# ---------------------------------------------------------------------------
# 표시
# ---------------------------------------------------------------------------

def test_모양이_다른_물체와_짧은_물체에만_표시가_붙는다():
    _, res = run(S.MAIN_KINDS)
    kinds = S.kinds_by_label(res, S.MAIN_KINDS)
    assert sorted(kinds.values()) == sorted(S.MAIN_KINDS)          # 18개가 모두 따로 잡힘
    got = marked(res)
    for k, kind in kinds.items():
        want = {"grain": [], "L": ["odd_shape"], "big": ["odd_shape"], "short": ["short_piece"], "dust": []}[kind]
        assert got[k] == want, (k, kind, got[k])
    # 근거 값: L 은 충실도, big 은 넓이로 걸렸습니다(잰 값으로 확인)
    rows = {int(r["Label"]): r for r in res["rows"]}
    area = {int(o["label"]): o["area_px"] for o in res["objects"]}
    grains = [k for k, v in kinds.items() if v == "grain"]
    med_area = float(np.median([area[k] for k, v in kinds.items() if v != "dust"]))
    (L,) = [k for k, v in kinds.items() if v == "L"]
    (big,) = [k for k, v in kinds.items() if v == "big"]
    (short,) = [k for k, v in kinds.items() if v == "short"]
    (dust,) = [k for k, v in kinds.items() if v == "dust"]
    assert rows[L]["Solidity"] < 0.80 and area[L] < 3 * med_area
    assert rows[big]["Solidity"] >= 0.80 and area[big] > 3 * med_area
    med_feret = float(np.median([rows[k]["Feret"] for k, v in kinds.items() if v != "dust"]))
    assert rows[short]["Feret"] < 0.75 * med_feret
    assert all(rows[k]["Solidity"] >= 0.80 and rows[k]["Feret"] >= 0.75 * med_feret for k in grains)
    # 먼지는 짧지만 기준 물체(10번째로 큰 물체 넓이의 0.1배 이상)가 아니라 표시하지 않습니다
    tenth = sorted(area.values(), reverse=True)[9]
    assert area[dust] < 0.1 * tenth and rows[dust]["Feret"] < 0.75 * med_feret


def test_표시는_기존_표시_뒤에_더하고_다른_키는_바꾸지_않는다():
    _, res = run(S.MAIN_KINDS)
    seg = pipeline.separate_objects(res["labels"] > 0, recipe="종자", settings=dict(SETTINGS))
    assert len(seg["objects"]) == len(res["objects"])
    for a, b in zip(seg["objects"], res["objects"]):
        extra = b["flags"][len(a["flags"]):]
        assert b["flags"][:len(a["flags"])] == a["flags"]
        assert set(extra) <= {"odd_shape", "short_piece"}
        assert {k: v for k, v in a.items() if k != "flags"} == {k: v for k, v in b.items() if k != "flags"}


@pytest.mark.parametrize("kinds, expect", [(S.NINE_KINDS, False), (S.TEN_KINDS, True)])
def test_물체가_9개_이하이면_표시도_알림도_없다(kinds, expect):
    _, res = run(kinds)
    assert len(res["rows"]) == len(kinds)
    codes = [w["code"] for w in res["warnings"]]
    flagged = any(marked(res).values())
    assert flagged is expect
    assert all(c in codes for c in CODES) is expect and any(c in codes for c in CODES) is expect


@pytest.mark.parametrize("recipe", ["잎", "줄기 단면"])
def test_종자가_아닌_레시피에는_표시도_알림도_없다(recipe):
    _, res = run(S.MAIN_KINDS, recipe=recipe)
    assert len(res["rows"]) >= 10
    assert not any(marked(res).values())
    assert not any(w["code"] in CODES for w in res["warnings"])


def test_물체_대부분이_볼록하지_않으면_표시하지_않는다():
    _, res = run(S.MOSTLY_ODD_KINDS)
    rows = res["rows"]
    assert len(rows) == len(S.MOSTLY_ODD_KINDS)
    assert float(np.median([r["Solidity"] for r in rows])) < pipeline.OBJECT_MARK_MIN_MEDIAN_SOLIDITY
    assert not any(marked(res).values())
    assert not any(w["code"] in CODES for w in res["warnings"])


def test_축척이_있어도_표시는_같다():
    _, a = run(S.MAIN_KINDS)
    _, b = run(S.MAIN_KINDS, mm_per_px=25.4 / 600)
    assert marked(a) == marked(b)
    wa = {w["code"]: w for w in a["warnings"]}
    wb = {w["code"]: w for w in b["warnings"]}
    for code in CODES:
        assert wa[code]["details"]["labels"] == wb[code]["details"]["labels"]
    assert wa["short_pieces"]["details"]["unit"] == "px" and wb["short_pieces"]["details"]["unit"] == "mm"


# ---------------------------------------------------------------------------
# 알림 글
# ---------------------------------------------------------------------------

def test_알림_둘의_글은_경고_약속을_지킨다():
    _, res = run(S.MAIN_KINDS)
    by = {w["code"]: w for w in res["warnings"]}
    got = marked(res)
    odd = [k for k, f in got.items() if "odd_shape" in f]
    short = [k for k, f in got.items() if "short_piece" in f]
    for code, labels, mark in (("odd_shape_objects", odd, "△"), ("short_pieces", short, "싸")):
        w = by[code]
        assert set(w) == {"code", "level", "message", "advice", "banner", "details"}
        assert w["level"] == "info"
        assert w["details"]["labels"] == labels
        assert w["banner"] and len(w["banner"]) <= pipeline.BANNER_MAX_CHARS and "\n" not in w["banner"]
        assert w["banner"].endswith("(번호 옆 %s)" % mark)
        for text in (w["banner"], w["message"], w["advice"]):
            text.encode("cp949")
            assert "!" not in text and "！" not in text
        assert 1 <= len(sentences(w["message"])) <= pipeline.WARNING_MAX_SENTENCES
        assert 1 <= len(sentences(w["advice"])) <= pipeline.WARNING_MAX_SENTENCES
        assert ("번호 옆 '%s' 물체 %d개(번호 %s)" % (mark, len(labels), ", ".join(map(str, labels)))) in w["message"]
        assert w["advice"].startswith("QA 그림에서 확인해 주십시오.")
        assert w["advice"].endswith("값은 보정하지 않았습니다.")
        json.dumps(w["details"], allow_nan=False)
    assert "0.8 미만" in by["odd_shape_objects"]["message"] and "3배" in by["odd_shape_objects"]["message"]
    assert "0.75배" in by["short_pieces"]["message"]
    assert "CXS 198-1995" in by["short_pieces"]["details"]["definition"]
    # 분석 조건(분석조건.json 용)에는 code·message 만 같은 순서로 남습니다
    assert [c for c in res["conditions"]["warnings"] if c["code"] in CODES] == [
        {"code": c, "message": by[c]["message"]} for c in CODES]
    # 순서: 맨 끝 둘
    assert [w["code"] for w in res["warnings"]][-2:] == list(CODES)


def test_번호가_여섯_개_이상이면_다섯_개와_외_n개로_줄인다():
    kinds = ["grain"] * 10 + ["L"] * 7 + ["short"] * 2
    _, res = run(kinds)
    w = {x["code"]: x for x in res["warnings"]}["odd_shape_objects"]
    labels = w["details"]["labels"]
    assert len(labels) == 7
    assert "번호 %s 외 2개" % ", ".join(map(str, labels[:5])) in w["message"]


# ---------------------------------------------------------------------------
# 결과 값과 결과표는 그대로
# ---------------------------------------------------------------------------

def _no_marks(monkeypatch):
    monkeypatch.setattr(pipeline, "_object_marks", lambda objects, rows, recipe: None)


def test_결과_값은_표시가_있든_없든_같다(monkeypatch):
    rgb, with_marks = run(S.MAIN_KINDS, mm_per_px=25.4 / 600)
    _no_marks(monkeypatch)
    without = analyze_image(rgb, auto=True, mm_per_px=25.4 / 600, recipe="종자", settings=dict(SETTINGS))
    assert not any(marked(without).values()) and any(marked(with_marks).values())
    assert np.array_equal(with_marks["labels"], without["labels"])
    assert with_marks["rows"] == without["rows"]
    assert repr(with_marks["sg_rows"]) == repr(without["sg_rows"])
    assert with_marks["counts"] == without["counts"] and with_marks["excluded"] == without["excluded"]
    assert [w for w in with_marks["warnings"] if w["code"] not in CODES] == without["warnings"]


def _export(tmp_path, name, rgb, res):
    """같은 원본(tmp_path/원본/장면.png)과 같은 시각으로 결과 폴더 하나를 만듭니다. 돌려주는 값: (폴더, 파일 목록)."""
    src = tmp_path / "원본"
    src.mkdir(exist_ok=True)
    path = str(src / "장면.png")
    if not os.path.exists(path):
        write_image(path, rgb)
    with open(path, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    out = export_results([{"path": path, "sha256": digest, "result": res,
                           "scale": {"mm_per_px": 25.4 / 600, "source": "시험", "method": "dpi", "dpi": 600}}],
                         str(tmp_path / ("결과 " + name)), recipe_name="종자 형태", now=NOW)
    return out["folder"], out["files"]


def _xlsx_values(path):
    wb = openpyxl.load_workbook(path, read_only=True)
    vals = []
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            vals.extend("" if v is None else str(v) for v in row)
    return vals


MARK_WORDS = ("odd_shape", "short_piece", "odd_shape_objects", "short_pieces", "△", "싸라기", "모양이 다른", "모양 다름",
              "번호 옆")


def test_결과표에는_표시와_알림이_없고_분석조건_json_에는_알림이_남는다(tmp_path, monkeypatch):
    rgb, res = run(S.MAIN_KINDS, mm_per_px=25.4 / 600)
    folder, files = _export(tmp_path, "표시", rgb, res)
    tables = [f for f in files if f.endswith(".csv")]
    xlsx = [f for f in files if f.endswith(".xlsx")]
    assert tables and xlsx
    for f in tables:
        raw = open(os.path.join(folder, f), "rb").read().decode("utf-8-sig")
        for word in MARK_WORDS:
            assert word not in raw, (f, word)
    for f in xlsx:
        text = "\n".join(_xlsx_values(os.path.join(folder, f)))
        for word in MARK_WORDS:
            assert word not in text, (f, word)
    with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as fh:
        record = json.load(fh)
    blob = json.dumps(record, ensure_ascii=False)
    for code in CODES:
        assert code in blob
    # 표시를 끈 엔진으로 같은 장면을 내보내도 결과표(CSV)는 바이트까지 같습니다
    _no_marks(monkeypatch)
    without = analyze_image(rgb, auto=True, mm_per_px=25.4 / 600, recipe="종자", settings=dict(SETTINGS))
    folder2, files2 = _export(tmp_path, "표시 없음", rgb, without)
    assert [f for f in files2 if f.endswith(".csv")] == tables
    for f in tables:
        assert open(os.path.join(folder, f), "rb").read() == open(os.path.join(folder2, f), "rb").read(), f
    for f in xlsx:
        assert _xlsx_values(os.path.join(folder, f)) == _xlsx_values(os.path.join(folder2, f)), f
