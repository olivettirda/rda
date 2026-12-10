"""SG 열(SG 3단계): 결과표·영상별 요약·분석 조건·분석조건.json(사용자 결정 2026-12-10 질문 B, 추천 2·4·5).

장면: 합성(tests/unit/export_sg_scenes.py. 현미 스캔, 정조 장면, 1 px 굵기 선을 더한 정조 장면, 잎, 줄기 단면).
실제 사진이 아닙니다.

기대값의 출처
- SG 열 이름과 순서: 사용자 결정 2026-12-10 질문 B(길이_SG, 폭_SG, 장폭비_SG, 면적_SG, 둘레_SG, 원형도_SG, 표 맨 끝).
  이 시험 안과 export_sg_scenes.SG_NAMES 에 따로 적은 목록입니다(구현의 상수를 쓰지 않음).
- SG 값: plantimg.sg.measure_objects_sg 를 같은 최종 라벨·같은 축척으로 이 시험 안에서 다시 불러 낸 값. CSV 는
  float.hex() 로 마지막 비트까지, xlsx 는 상대 1e-15(openpyxl 이 유효숫자 16자리로 씀) 안에서 견줍니다.
- 기존 열·줄·키: 바탕 커밋 3bf6b07 로 같은 사례를 내보낸 결과의 지문(tests/unit/data/export_sg_base.json,
  export_sg_scenes.py 로 git worktree 에서 만들었고, 3.11·3.12·3.13 에서 같았음).
- 요약: statistics.fmean·statistics.stdev(n−1)로 이 시험 안에서 계산.
"""

import csv
import json
import math
import os
import statistics

import numpy as np
import pytest
from openpyxl import load_workbook

import plantimg.export as export
import plantimg.sg as sgmod
from plantimg.export import export_results, sheet1_columns
from plantimg.pipeline import analyze_image
from plantimg.recipes import DEFINITIONS, RecipeError, load_recipe
from plantimg.sg import measure_objects_sg

from . import export_sg_scenes as E

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "export_sg_base.json")

# 기존 18열(축척 있음). test_export_xlsx.HEADER_MM 과 같은 목록을 이 시험 안에 따로 적었습니다.
OLD_MM = [
    "영상 이름", "물체 번호", "면적_mm2(Area)",
    "최대지름_Feret_mm(Feret)", "최소지름_Feret_mm(MinFeret)", "장폭비_Feret",
    "장축_타원_mm(Major)", "단축_타원_mm(Minor)", "장폭비_타원(AR)",
    "긴변_사각형_mm", "짧은변_사각형_mm", "장폭비_사각형",
    "둘레_mm(Perim.)", "원형도(Circ.)", "충실도(Solidity)",
    "둥글기(Round)", "무게중심X_mm(X)", "무게중심Y_mm(Y)",
]
SG_MM = ["길이_SG_mm", "폭_SG_mm", "장폭비_SG", "면적_SG_mm2", "둘레_SG_mm", "원형도_SG"]
SG_PX = ["길이_SG_px", "폭_SG_px", "장폭비_SG", "면적_SG_px2", "둘레_SG_px", "원형도_SG"]
SG_KEYS = ["SG_L", "SG_W", "SG_LWR", "SG_AS", "SG_PL", "SG_CS"]
SEED_CASES = [c for c in E.CASES if all(a["recipe"] == "종자" for _, a in c[1])]
OTHER_CASES = [c for c in E.CASES if c not in SEED_CASES]


def case_ids(cases):
    return [c[0] for c in cases]


@pytest.fixture(scope="module")
def rgbs():
    return E.scenes(ROOT)


@pytest.fixture(scope="module")
def base():
    with open(BASE_JSON, encoding="utf-8") as f:
        record = json.load(f)
    assert record["commit"] == "3bf6b07" and record["plantimg_version"] == "0.2.0"
    return record["cases"]


@pytest.fixture(scope="module")
def runs(rgbs, tmp_path_factory):
    """E.CASES 를 지금 코드로 분석·내보낸 결과: {사례 이름: (export_results 의 결과, [분석 결과], [분석 인자])}."""
    work = str(tmp_path_factory.mktemp("SG 내보내기 (시험)"))
    cache = {}
    out = {}
    for k, case in enumerate(E.CASES):
        res, used = E.run_case(case, rgbs, os.path.join(work, "사례 %02d" % k), cache)
        out[case[0]] = (res, used, [a for _, a in case[1]])
    return out


def unit_of(args):
    return "mm" if args["scale"] else "px"


def read_csv(folder):
    return E.read_csv(folder)


def sheets(folder, name="개체별_결과.xlsx"):
    wb = load_workbook(os.path.join(folder, name))
    return {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}


def json_of(folder):
    with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
        return json.load(f)


def expected_sg(result, args):
    """같은 최종 라벨·축척으로 다시 잰 SG 값: [(번호, [SG_KEYS 순서의 값])] (사용자가 뺀 물체 제외, 번호 순서)."""
    scale = E.S600 if args["scale"] else None
    rows = measure_objects_sg(None, mm_per_px=scale, labels=result["labels"])
    return [(r["label"], [r[k] for k in SG_KEYS]) for r in rows if r["label"] not in args["excluded"]]


def same_bits(cell, value):
    """CSV 칸(글)이 값과 마지막 비트까지 같은지. NaN 은 빈 칸이어야 합니다."""
    if math.isnan(value):
        return cell == ""
    return cell != "" and float(cell).hex() == float(value).hex()


# ---------------------------------------------------------------------------
# 기존 열·줄·키는 바탕 커밋과 같다
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", case_ids(E.CASES))
def test_기존_열과_값_줄_키는_바탕_커밋과_같다(runs, base, name):
    fp = E.export_fingerprint(runs[name][0]["folder"])
    want = base[name]
    for key in want:
        if key in ("column_order", "json_column_order"):
            continue
        assert fp[key] == want[key], key
    assert len(want["csv_header"]) == 18 and want["n_rows"] > 0


@pytest.mark.parametrize("name", case_ids(OTHER_CASES))
def test_잎_줄기_단면은_열_순서_글까지_바탕과_같다(runs, base, name):
    fp = E.export_fingerprint(runs[name][0]["folder"])
    assert fp["column_order"] == base[name]["column_order"] == [export.COLUMN_ORDER_NOTE_NO_SG]
    assert fp["json_column_order"] == base[name]["json_column_order"]


@pytest.mark.parametrize("name", case_ids(SEED_CASES))
def test_종자는_열_순서_글이_네_정의와_맨_끝_SG_를_적는다(runs, name):
    folder = runs[name][0]["folder"]
    fp = E.export_fingerprint(folder)
    (text,) = fp["column_order"]
    assert text == fp["json_column_order"] == export.COLUMN_ORDER_NOTE
    for phrase in ("네 정의", "SmartGrain 논문 정의로 잰 값", "정의 선택과 상관없이 언제나 표 맨 끝",
                   "ImageJ 정의 열과 값이 다른 것이 정상"):
        assert phrase in text, phrase


# ---------------------------------------------------------------------------
# 열 이름과 자리
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", case_ids(E.CASES))
def test_SG_여섯_열은_종자에서만_표_맨_끝(runs, base, name):
    out, results, args = runs[name]
    folder = out["folder"]
    old = base[name]["csv_header"]
    seed = all(a["recipe"] == "종자" for a in args)
    sg = (SG_MM if unit_of(args[0]) == "mm" else SG_PX) if seed else []
    header = read_csv(folder)[0]
    assert header == old + sg
    s = sheets(folder)
    assert s["개체별 값"][0] == old + sg
    summary = base[name]["sheet2_header"] + [p + n for n in sg for p in ("평균_", "표준편차_")]
    assert s["영상별 요약"][0] == summary
    d = json_of(folder)
    assert [c["name"] for c in d["columns"]] == old + sg
    assert d["summary_columns"] == summary
    assert d["output"]["sg_columns"] is seed
    assert all(im["sg_measured"] is seed for im in d["images"])
    for r in results:
        assert (r["sg_rows"] is not None) is seed


def test_mm_와_px_열_이름():
    assert [c["name"] for c in sheet1_columns("mm", "Feret", sg=True)] == OLD_MM + SG_MM
    px = [c["name"] for c in sheet1_columns("px", "Feret", sg=True)]
    assert px[18:] == SG_PX and len(px) == 24
    # 기본(sg=False)은 예전과 같은 18열입니다(화면 표가 씁니다)
    assert [c["name"] for c in sheet1_columns("mm")] == OLD_MM
    assert [c["name"] for c in sheet1_columns("mm", "Feret", sg=False)] == OLD_MM
    assert export.summary_columns("mm", "Feret", sg=True)[-12:] == [p + n for n in SG_MM for p in ("평균_", "표준편차_")]
    assert export.summary_columns("mm") == export.summary_columns("mm", "Feret", sg=False)
    units = {c["name"]: c["unit"] for c in sheet1_columns("mm", "Feret", sg=True)}
    assert [units[n] for n in SG_MM] == ["mm", "mm", None, "mm²", "mm", None]


@pytest.mark.parametrize("definition", ["Feret", "타원", "사각형", "SG"])
def test_기본_정의를_바꿔도_SG_묶음은_맨_끝(runs, rgbs, tmp_path, definition):
    name = SEED_CASES[0][0]
    out, results, args = runs[name]
    case = (name, SEED_CASES[0][1], dict(SEED_CASES[0][2], definition=definition))
    res, _ = E.run_case(case, rgbs, str(tmp_path / "정의"), {})
    table = read_csv(res["folder"])
    header = table[0]
    assert header[-6:] == SG_MM and len(header) == 24
    order = {"Feret": [3, 4, 5, 6, 7, 8, 9, 10, 11], "SG": [3, 4, 5, 6, 7, 8, 9, 10, 11],
             "타원": [6, 7, 8, 3, 4, 5, 9, 10, 11], "사각형": [9, 10, 11, 3, 4, 5, 6, 7, 8]}[definition]
    assert header[:18] == OLD_MM[:3] + [OLD_MM[j] for j in order] + OLD_MM[12:]
    # SG 칸의 값은 정의와 상관없이 같습니다(Feret 으로 내보낸 표와 견줌)
    first = read_csv(out["folder"])
    assert [r[-6:] for r in table[1:]] == [r[-6:] for r in first[1:]]
    d = json_of(res["folder"])
    assert d["recipe"]["definition"] == definition
    rows = {(r[0], r[1]): r[2] for r in sheets(res["folder"])["분석 조건"][1:]}
    assert rows[("(공통)", "기본 정의(열 순서)")] == definition


def test_SG_정의는_SG_값이_없는_결과에_쓰지_않는다(runs, tmp_path):
    out, results, args = runs[OTHER_CASES[0][0]]
    with pytest.raises(ValueError, match="SG"):
        sheet1_columns("mm", "SG")
    with pytest.raises(ValueError, match="SG"):
        export.column_definitions("mm", "SG")
    assert [c["name"] for c in sheet1_columns("mm", "SG", sg=True)] == OLD_MM + SG_MM
    path = os.path.join(os.path.dirname(os.path.dirname(out["folder"])), "원본 사진", "잎.png")
    item = E.entry(path, results[0], [], True)
    target = str(tmp_path / "결과")
    with pytest.raises(ValueError, match="SG"):
        export_results([item], target, definition="SG", now=E.NOW)
    assert not os.path.exists(target)                       # 파일을 쓰기 전에 막습니다
    with pytest.raises(ValueError):
        sheet1_columns("mm", "Feret", sg=1)


def test_SG_값이_있는_결과와_없는_결과도_한_표로_내보낸다(runs, tmp_path):
    """V-NUM-02(2026-12-10): SG 3단계는 이 경우를 ValueError 로 막았으나, 바탕 커밋 3bf6b07 처럼 받도록 되돌렸습니다.
    SG 여섯 열은 맨 끝이고 SG 값이 없는 잎 사진의 행은 그 여섯 칸이 빈칸입니다. 자세한 시험은 test_export_sg_mixed.py."""
    seed_out, seed_res, seed_args = runs[SEED_CASES[0][0]]
    leaf_out, leaf_res, _ = runs[OTHER_CASES[0][0]]
    seed_path = os.path.join(os.path.dirname(os.path.dirname(seed_out["folder"])), "원본 사진", "현미 스캔.png")
    leaf_path = os.path.join(os.path.dirname(os.path.dirname(leaf_out["folder"])), "원본 사진", "잎.png")
    target = str(tmp_path / "결과")
    items = [E.entry(seed_path, seed_res[0], [], True), E.entry(leaf_path, leaf_res[0], [], True)]
    got = export_results(items, target, now=E.NOW)
    table = read_csv(got["folder"])
    assert table[0] == OLD_MM + SG_MM
    leaf_rows = [r for r in table[1:] if r[0] == "잎.png"]
    assert leaf_rows and all(r[18:] == [""] * 6 and all(c != "" for c in r[:18]) for r in leaf_rows)
    assert all(r[18] != "" for r in table[1:] if r[0] == "현미 스캔.png")


def test_sg_rows_번호가_rows_와_다르면_막는다(runs, tmp_path):
    out, results, args = runs[SEED_CASES[0][0]]
    path = os.path.join(os.path.dirname(os.path.dirname(out["folder"])), "원본 사진", "현미 스캔.png")
    target = str(tmp_path / "결과")
    for bad in (results[0]["sg_rows"][1:], results[0]["sg_rows"] + results[0]["sg_rows"][:1],
                [dict(r, label=r["label"] + 1000) for r in results[0]["sg_rows"]], "SG", [1, 2]):
        res = dict(results[0], sg_rows=bad)
        with pytest.raises(ValueError, match="sg_rows"):
            export_results([E.entry(path, res, [], True)], target, now=E.NOW)
    assert not os.path.exists(target)
    # sg_rows 가 None 이거나 없으면(예전 결과) SG 열 없이 예전 표입니다
    for res in (dict(results[0], sg_rows=None), {k: v for k, v in results[0].items() if k != "sg_rows"}):
        got = export_results([E.entry(path, res, [], True)], target, now=E.NOW)
        assert read_csv(got["folder"])[0] == OLD_MM


# ---------------------------------------------------------------------------
# SG 값
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", case_ids(SEED_CASES))
def test_CSV_의_SG_값은_measure_objects_sg_와_비트까지_같다(runs, name):
    out, results, args = runs[name]
    table = read_csv(out["folder"])[1:]
    want = [(i, label, vals) for i, (res, a) in enumerate(zip(results, args)) for label, vals in expected_sg(res, a)]
    assert len(table) == len(want) == out["n_rows"]
    names = [im["name"] for im in out["images"]]
    nan_rows = 0
    for line, (i, label, vals) in zip(table, want):
        assert line[0] == names[i] and int(line[1]) == label
        assert len(line) == 24
        for cell, v in zip(line[18:], vals):
            assert same_bits(cell, v), (name, label, cell, v)
        nan_rows += all(math.isnan(v) for v in vals)
        assert all(c != "" for c in line[:18])                # ImageJ 정의 열은 그대로 다 찼습니다
    if "선" in name:
        assert nan_rows == 1                                   # 1 px 굵기 선은 SG 로 잴 수 없습니다


@pytest.mark.parametrize("name", case_ids(SEED_CASES))
def test_xlsx_의_SG_값과_요약(runs, name):
    out, results, args = runs[name]
    want = [(i, label, vals) for i, (res, a) in enumerate(zip(results, args)) for label, vals in expected_sg(res, a)]
    for book in ("개체별_결과.xlsx", "개체별_결과_서식.xlsx"):
        s = sheets(out["folder"], book)
        rows = s["개체별 값"][1:]
        assert len(rows) == len(want)
        for got, (i, label, vals) in zip(rows, want):
            assert got[1] == label
            for g, v in zip(got[18:], vals):
                if math.isnan(v):
                    assert g is None
                else:
                    # px 넓이처럼 정수인 실수는 openpyxl 이 정수로 읽습니다(기존 열과 같음)
                    assert isinstance(g, (int, float)) and not isinstance(g, bool), (g, v)
                    assert abs(g - v) <= 1e-15 * abs(v), (g, v)
        summary = s["영상별 요약"]
        for i, line in enumerate(summary[1:]):
            mine = [vals for j, _, vals in want if j == i]
            assert line[1] == len(mine)
            for k in range(6):
                vals = [v[k] for v in mine if not math.isnan(v[k])]
                mean, sd = line[-12 + 2 * k], line[-11 + 2 * k]
                if not vals:
                    assert mean is None and sd is None
                    continue
                assert mean == pytest.approx(statistics.fmean(vals), rel=1e-15, abs=0)
                if len(vals) > 1:
                    assert sd == pytest.approx(statistics.stdev(vals), rel=1e-15, abs=0)
                else:
                    assert sd is None


def test_잴_수_없는_물체는_CSV_와_xlsx_에서_빈칸(runs):
    name = "정조+선|종자|분리 끔|mm|사각형|3 뺌"
    out, results, args = runs[name]
    res = results[0]
    (line_label,) = [r["label"] for r in res["sg_rows"] if math.isnan(r["SG_L"])]
    assert all(math.isnan(next(r for r in res["sg_rows"] if r["label"] == line_label)[k]) for k in SG_KEYS)
    imagej = next(r for r in res["rows"] if r["Label"] == line_label)
    assert imagej["Area"] > 0 and math.isfinite(imagej["Feret"])
    table = read_csv(out["folder"])
    (row,) = [r for r in table[1:] if int(r[1]) == line_label]
    assert row[18:] == [""] * 6 and all(c != "" for c in row[:18])
    s = sheets(out["folder"])
    (xrow,) = [r for r in s["개체별 값"][1:] if r[1] == line_label]
    assert xrow[18:] == [None] * 6
    # 개수에는 들고(행이 있음), SG 평균에는 들지 않습니다(빈칸은 건너뜀. 기존 NaN 규칙과 같음)
    assert s["영상별 요약"][1][1] == len(table) - 1


@pytest.mark.parametrize("name", case_ids(SEED_CASES))
def test_뺀_물체는_SG_열에서도_빠진다(runs, name):
    out, results, args = runs[name]
    table = read_csv(out["folder"])[1:]
    for i, (res, a) in enumerate(zip(results, args)):
        got = [int(r[1]) for r in table if r[0] == out["images"][i]["name"]]
        kept = [r["Label"] for r in res["rows"] if r["Label"] not in a["excluded"]]
        assert got == kept
        assert not set(got) & set(a["excluded"])
        # 프로그램이 뺀 물체(테두리·작음)는 rows 에도 sg_rows 에도 없습니다
        assert [r["label"] for r in res["sg_rows"]] == [r["Label"] for r in res["rows"]]


# ---------------------------------------------------------------------------
# 잎 레시피
# ---------------------------------------------------------------------------

def test_잎_줄기_단면_레시피에는_SG_열과_SG_값이_없다(runs):
    for case in OTHER_CASES:
        out, results, args = runs[case[0]]
        assert all(r["sg_rows"] is None for r in results)
        header = read_csv(out["folder"])[0]
        assert len(header) == 18 and not any("SG" in h for h in header)
        s = sheets(out["folder"])
        assert not any("SG" in str(h) for h in s["영상별 요약"][0])
        rows = {(r[0], r[1]): r[2] for r in s["분석 조건"][1:]}
        assert rows[("(공통)", export.SG_COLUMNS_ROW)] == export.SG_COLUMNS_NO
        assert not any(str(k[1]).startswith("열 정의: ") and "SG" in str(k[1]) for k in rows)


# ---------------------------------------------------------------------------
# 분석 조건(시트 3)과 분석조건.json
# ---------------------------------------------------------------------------

def thin_export(rgbs, tmp_path, settings, scale=True):
    case = ("까락", [("정조 장면", {"recipe": "종자", "split": False, "scale": scale, "excluded": [],
                                  "settings": settings})], {"definition": "Feret", "recipe_name": "종자 형태"})
    out, (res,) = E.run_case(case, rgbs, str(tmp_path / "까락"), {})
    s = sheets(out["folder"])
    rows = {(r[0], r[1]): r[2] for r in s["분석 조건"][1:]}
    items = [r[1] for r in s["분석 조건"][1:] if r[0] == "정조 장면.png"]
    return out, res, rows, items, json_of(out["folder"])


def test_분석_조건에_까락_지경_제거_설정이_남는다_켬(rgbs, tmp_path):
    out, res, rows, items, d = thin_export(rgbs, tmp_path, {"thin_iterations": 4, "thin_kernel": "disk"})
    name = "정조 장면.png"
    counts = res["counts"]
    assert counts["thin_removed_px"] > 0
    assert rows[(name, "까락·지경 제거")] == "세기 4"
    assert rows[(name, "까락·지경 제거 요소 모양")] == "원형"
    assert rows[(name, export.THIN_WIDTH_PX_ROW)] == 9
    assert rows[(name, export.THIN_WIDTH_MM_ROW)] == pytest.approx(9 * E.S600, rel=1e-15, abs=0)
    assert rows[(name, "까락·지경 제거로 지운 픽셀 수")] == counts["thin_removed_px"]
    assert rows[(name, "까락·지경 제거로 통째로 사라진 조각 수")] == counts["thin_removed_pieces"]
    # 처리 순서대로 엔진 레시피 다음, 붙은 물체 분리 앞에 한 묶음으로 둡니다
    k = items.index("엔진 레시피")
    assert items[k + 1:k + 7] == ["까락·지경 제거", "까락·지경 제거 요소 모양", export.THIN_WIDTH_PX_ROW,
                                  export.THIN_WIDTH_MM_ROW, "까락·지경 제거로 지운 픽셀 수",
                                  "까락·지경 제거로 통째로 사라진 조각 수"]
    assert items[k + 7] == "붙은 물체 분리"
    (im,) = d["images"]
    assert {k: im["settings"][k] for k in ("thin_iterations", "thin_kernel", "thin_removed_width_px",
                                            "thin_removed_width_mm")} == {
        "thin_iterations": 4, "thin_kernel": "disk", "thin_removed_width_px": 9,
        "thin_removed_width_mm": res["conditions"]["objects"]["thin_removed_width_mm"]}
    assert im["settings"]["thin_removed_width_mm"] == 9 * E.S600
    assert im["thin_removed_px"] == counts["thin_removed_px"] and im["thin_removed_pieces"] == counts["thin_removed_pieces"]
    assert im["counts"]["thin_removed_px"] == counts["thin_removed_px"]
    assert im["conditions"]["objects"]["order"][0].startswith("까락·지경 제거")
    # 까락을 지운 마스크로 잰 SG 값이 표에 들어갑니다(같은 최종 라벨)
    table = read_csv(out["folder"])[1:]
    want = measure_objects_sg(None, mm_per_px=E.S600, labels=res["labels"])
    assert len(table) == len(want)
    for line, r in zip(table, want):
        assert int(line[1]) == r["label"]
        assert all(same_bits(c, r[k]) for c, k in zip(line[18:], SG_KEYS))


def test_분석_조건에_까락_지경_제거_설정이_남는다_끔과_정사각형_축척_없음(rgbs, tmp_path):
    out, res, rows, items, d = thin_export(rgbs, tmp_path, {})
    name = "정조 장면.png"
    assert rows[(name, "까락·지경 제거")] == "끔"
    assert rows[(name, "까락·지경 제거 요소 모양")] == "원형"                  # 레시피 기본값(사용자 결정 질문 A)
    assert rows[(name, export.THIN_WIDTH_PX_ROW)] == "끔" and rows[(name, export.THIN_WIDTH_MM_ROW)] == "끔"
    assert rows[(name, "까락·지경 제거로 지운 픽셀 수")] == 0
    assert rows[(name, "까락·지경 제거로 통째로 사라진 조각 수")] == 0
    (im,) = d["images"]
    assert im["settings"]["thin_iterations"] == 0 and im["settings"]["thin_kernel"] == "disk"
    assert im["settings"]["thin_removed_width_px"] is None and im["settings"]["thin_removed_width_mm"] is None
    assert im["thin_removed_px"] == 0 and im["thin_removed_pieces"] == 0
    out, res, rows, items, d = thin_export(rgbs, tmp_path, {"thin_iterations": 2, "thin_kernel": "rect"}, scale=False)
    assert rows[(name, "까락·지경 제거")] == "세기 2"
    assert rows[(name, "까락·지경 제거 요소 모양")] == "정사각형"
    assert rows[(name, export.THIN_WIDTH_PX_ROW)] == 5
    assert rows[(name, export.THIN_WIDTH_MM_ROW)] == "축척 없음"
    assert read_csv(out["folder"])[0][-6:] == SG_PX


def test_예전_결과처럼_까락_기록이_없으면_기록_없음(runs, tmp_path):
    out, results, args = runs[SEED_CASES[0][0]]
    res = dict(results[0])
    cond = dict(res["conditions"])
    cond["objects"] = {k: v for k, v in cond["objects"].items() if not k.startswith("thin_")}
    res["conditions"] = cond
    path = os.path.join(os.path.dirname(os.path.dirname(out["folder"])), "원본 사진", "현미 스캔.png")
    got = export_results([E.entry(path, res, [], True)], str(tmp_path / "결과"), now=E.NOW)
    rows = {(r[0], r[1]): r[2] for r in sheets(got["folder"])["분석 조건"][1:]}
    assert rows[("현미 스캔.png", "까락·지경 제거")] == "기록 없음"
    assert not any(str(k[1]).startswith("까락·지경 제거 요소") for k in rows)


def test_열_정의_글(runs):
    out, _, _ = runs[SEED_CASES[0][0]]
    rows = {(r[0], r[1]): r[2] for r in sheets(out["folder"])["분석 조건"][1:]}
    for name in SG_MM:
        text = rows[("(공통)", "열 정의: %s" % name)]
        for phrase in ("SmartGrain 논문 정의(Tanabata 등 2012)", "OpenCV 윤곽(픽셀 중심을 이은 다각형)",
                       "ImageJ 정의 열과 값이 다른 것이 정상", "맨 끝 여섯 열"):
            assert phrase in text, (name, phrase)
    assert "구멍은 채워서" in rows[("(공통)", "열 정의: 면적_SG_mm2")]
    assert rows[("(공통)", export.SG_COLUMNS_ROW)] == export.SG_COLUMNS_YES
    d = json_of(out["folder"])
    defs = {c["name"]: c for c in d["columns"]}
    assert [defs[n]["engine_key"] for n in SG_MM] == SG_KEYS
    assert all(defs[n]["imagej"] is None for n in SG_MM)
    assert defs["면적_SG_mm2"]["formula"] == rows[("(공통)", "열 정의: 면적_SG_mm2")]


def test_SG_DS_와_SG_draw_는_결과표에_없다(runs):
    out, _, _ = runs[SEED_CASES[0][0]]
    header = read_csv(out["folder"])[0]
    assert not any("SG_DS" in h or "교점" in h for h in header)
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        text = f.read()
    assert "SG_DS" not in text and "SG_draw" not in text


def test_CSV_는_utf_8_sig_와_CRLF(runs):
    out, _, _ = runs[SEED_CASES[0][0]]
    with open(os.path.join(out["folder"], "개체별_결과.csv"), "rb") as f:
        raw = f.read()
    assert raw[:3] == b"\xef\xbb\xbf"
    assert raw.count(b"\r\n") == out["n_rows"] + 1 and raw.count(b"\n") == out["n_rows"] + 1
    assert "길이_SG_mm".encode("utf-8") in raw


def test_형식_이름은_그대로이고_키만_더했다(runs):
    out, _, _ = runs[SEED_CASES[0][0]]
    d = json_of(out["folder"])
    assert d["format"] == "plantimg.export/1"


def test_SG_열_id_는_sg_모듈의_순서와_같다():
    assert export.SG_COLUMN_IDS == sgmod.SG_TABLE_KEYS == tuple(SG_KEYS)
    assert "SG_DS" not in export.SG_COLUMN_IDS
    assert [s["id"] for s in export.COLUMN_SPECS[:18]] == [
        "image", "Label", "Area", "Feret", "MinFeret", "AR_Feret", "Major", "Minor", "AR", "RectL", "RectW",
        "AR_Rect", "Perim.", "Circ.", "Solidity", "Round", "X", "Y"]


# ---------------------------------------------------------------------------
# analyze_image 의 sg_rows
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("scene, recipe, settings", [
    ("정조 장면+선", "종자", {"split": True}),
    ("정조 장면", "종자", {"thin_iterations": 3, "thin_kernel": "rect"}),
    ("현미 스캔", "종자", {}),
    ("잎", "잎", {}),
    ("줄기 단면", "줄기 단면", {}),
])
@pytest.mark.parametrize("scale", [E.S600, None])
def test_analyze_image_의_sg_rows_는_최종_라벨로_잰_값(rgbs, scene, recipe, settings, scale):
    res = analyze_image(rgbs[scene], auto=True, mm_per_px=scale, recipe=recipe, settings=settings)
    if recipe != "종자":
        assert res["sg_rows"] is None and "measure_sg" not in res["timings_s"]
        return
    want = measure_objects_sg(None, mm_per_px=scale, labels=res["labels"])
    got = res["sg_rows"]
    assert [r["label"] for r in got] == [r["Label"] for r in res["rows"]] == [r["label"] for r in want]
    for g, w in zip(got, want):
        assert list(g) == list(w)
        for k in sgmod.SG_VALUE_KEYS:
            assert float(g[k]).hex() == float(w[k]).hex()
        assert g["SG_draw"] == w["SG_draw"]
    assert res["timings_s"]["measure_sg"] >= 0
    # mask 로 다시 재도 같은 물체·같은 번호입니다(최종 라벨의 번호가 ImageJ 순서이므로)
    again = measure_objects_sg(res["labels"] > 0, mm_per_px=scale)
    if not settings.get("split"):
        assert [r["label"] for r in again] == [r["label"] for r in got]


# ---------------------------------------------------------------------------
# 레시피와 화면
# ---------------------------------------------------------------------------

def _recipe_file(tmp_path, name, **changes):
    with open(os.path.join(ROOT, "plantimg", "recipes", "seed_shape.json"), encoding="utf-8") as f:
        data = json.load(f)
    data.update(changes)
    path = tmp_path / (name + ".json")
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return str(path)


def test_레시피는_SG_정의를_종자에서만_받는다(tmp_path):
    assert DEFINITIONS[:3] == ("Feret", "타원", "사각형") and DEFINITIONS[3] == "SG" and len(DEFINITIONS) == 4
    assert load_recipe()["definition"] == "Feret"                     # 기본 정의는 Feret 그대로(추천 13)
    r = load_recipe(_recipe_file(tmp_path, "SG 기본", definition="SG"))
    assert r["definition"] == "SG" and r["engine_recipe"] == "종자"
    for engine_recipe in ("잎", "줄기 단면"):
        with pytest.raises(RecipeError, match="종자"):
            load_recipe(_recipe_file(tmp_path, "잎 SG", definition="SG", engine_recipe=engine_recipe))
        r = load_recipe(_recipe_file(tmp_path, "잎 Feret", definition="Feret", engine_recipe=engine_recipe))
        assert r["definition"] == "Feret"


def test_화면_API_는_SG_를_맨_뒤에_더해_보내고_내보낸_파일에는_SG_열이_있다(tmp_path, rgbs):
    """SG 3단계에서는 화면 API(/api/state, /result)가 세 정의와 16열만 보냈습니다. SG 화면 단계 A(2026-12-10)부터는
    SG 값이 있는 결과(종자 레시피)에 정의 'SG' 와 SG 여섯 열을 맨 뒤에 더해 보냅니다(앞의 세 정의와 16열은 그대로).
    먼저 보이는 정의는 레시피의 기본 정의입니다(seed_shape 의 Feret 은 그대로. 레시피의 기본 정의가 'SG' 이면 SG 3단계
    에는 화면에 SG 가 없어 Feret 으로 보였지만, 이제는 SG 입니다). 내보낸 결과 파일에는 SG 열이 맨 끝에 있습니다.
    SG 값과 선의 자세한 시험은 tests/unit/test_app_sg_api.py 에 있습니다."""
    from plantimg.api import write_image
    from plantimg.app.server import create_app
    from plantimg.app.session import IMAGEJ_DEFINITIONS, SCREEN_DEFINITIONS, Session
    from tests.unit.test_app_api import COOKIE, PORT, TOKEN, Api

    src = tmp_path / "원본 사진"
    src.mkdir()
    path = str(src / "현미 스캔.png")
    write_image(path, rgbs["현미 스캔"])
    assert SCREEN_DEFINITIONS == ("Feret", "타원", "사각형", "SG")
    assert IMAGEJ_DEFINITIONS == ("Feret", "타원", "사각형")
    for definition in ("Feret", "SG"):
        recipe = dict(load_recipe(), definition=definition)
        session = Session(recipe=recipe, results_dir=str(tmp_path / ("결과 " + definition)),
                          app_info={"program": "plantimg", "version": "시험"}, memory_probe=lambda: None)
        app = create_app(token=TOKEN, cookie=COOKIE, port=PORT, session=session, reveal=None, dialog_runner=None,
                         dialog_platform="linux", run_id="시험")
        client = Api(app)
        try:
            state = client.get("/api/state").get_json()
            assert state["recipe"]["definitions"] == ["Feret", "타원", "사각형", "SG"]
            assert state["recipe"]["definition"] == definition
            (pid,) = client.open(path)
            client.load(pid)
            client.analyze(pid)
            res = client.result(pid)
            assert res["definitions"] == ["Feret", "타원", "사각형", "SG"] and res["definition"] == definition
            assert len(res["columns"]) == 16 + 6 and not any(c["group"] == "SG" for c in res["columns"][:16])
            assert [c["key"] for c in res["columns"][16:]] == SG_KEYS
            assert all(c["group"] == "SG" for c in res["columns"][16:])
            assert all(list(row["values"])[16:] == SG_KEYS for row in res["rows"])
            assert not any(k.startswith("SG_") for row in res["rows"] for k in list(row["values"])[:16])
            assert res["summary"]["definition"] == definition and list(res["summary"]["means"])[16:] == SG_KEYS
            assert not any(k.startswith("SG_") for k in list(res["summary"]["means"])[:16])
            direct_px = analyze_image(rgbs["현미 스캔"], auto=True, mm_per_px=None, recipe="종자")
            for row, r in zip(res["rows"], direct_px["sg_rows"], strict=True):
                assert row["label"] == r["label"]
                for k in SG_KEYS:
                    assert row["values"][k] == r[k] if math.isfinite(r[k]) else row["values"][k] is None
            out = client.done(client.post("/api/export"))
            table = read_csv(out["folder"])
            assert table[0] == [h.replace("_mm", "_px") for h in OLD_MM] + SG_PX
            d = json_of(out["folder"])
            assert d["recipe"]["definition"] == definition and d["output"]["sg_columns"] is True
            direct = analyze_image(rgbs["현미 스캔"], auto=True, mm_per_px=None, recipe="종자")
            want = [r for r in direct["sg_rows"]]
            assert len(table) - 1 == len(want)
            for line, r in zip(table[1:], want):
                assert int(line[1]) == r["label"] and all(same_bits(c, r[k]) for c, k in zip(line[18:], SG_KEYS))
        finally:
            client.session.close()


# ---------------------------------------------------------------------------
# SG 열 요약 계산 글(SG 재수정 V-NUM-01·SV-01, 2026-12-10)
# 기대 문장은 검증 지적의 '넣을 문장' 그대로를 이 시험 안에 따로 적었습니다(구현의 상수를 쓰지 않음).
# ---------------------------------------------------------------------------

SG_SUMMARY_ITEM = "SG 열 요약 계산"
SG_SUMMARY_TEXT = ("잴 수 없어 빈칸인 물체는 SG 열의 평균·표준편차에서 뺍니다. 그래서 SG 열은 개수보다 적은 물체로 "
                   "계산될 수 있고, 값이 하나뿐이면 표준편차가 빕니다.")
OLD_SUMMARY_TEXT = ("평균과 표준편차는 개체별 값에서 그대로 계산했습니다. 표준편차는 n−1로 나눈 값입니다(엑셀 STDEV.S와 "
                    "같음). 물체가 1개이면 표준편차를 비웠습니다. 무게중심은 요약하지 않았습니다.")


def common_items(folder):
    """시트 3 의 (공통) 줄: [(항목, 값)] 순서대로."""
    return [(r[1], r[2]) for r in sheets(folder)["분석 조건"][1:] if r[0] == "(공통)"]


def test_빈칸이_있는_장면에서_SG_요약_글이_요약_계산_바로_뒤에_있다(runs):
    """1 px 선(잴 수 없음)이 섞인 정조 장면: 개수는 모든 행을 세고, SG 평균은 빈칸을 뺀 값입니다. 그 사실을 적은
    줄이 '요약 계산' 바로 뒤에 있고, 기존 '요약 계산' 글은 바뀌지 않았습니다."""
    name = "정조+선|종자|분리 끔|mm|사각형|3 뺌"
    out, results, args = runs[name]
    table = read_csv(out["folder"])
    header = table[0]
    j = header.index("길이_SG_mm")
    blanks = [r for r in table[1:] if r[j] == ""]
    vals = [float(r[j]) for r in table[1:] if r[j] != ""]
    assert len(blanks) == 1 and len(vals) == len(table) - 2          # 빈칸이 실제로 있는 장면
    s2 = sheets(out["folder"])["영상별 요약"]
    summary = dict(zip(s2[0], s2[1]))
    assert summary["개수"] == len(table) - 1                         # 개수는 빈칸 행도 셉니다
    assert summary["평균_길이_SG_mm"] == pytest.approx(statistics.fmean(vals), rel=1e-15, abs=0)
    assert summary["평균_길이_SG_mm"] != pytest.approx(math.fsum(vals) / summary["개수"], rel=1e-9)
    items = common_items(out["folder"])
    names = [k for k, _ in items]
    k = names.index("요약 계산")
    assert items[k] == ("요약 계산", OLD_SUMMARY_TEXT)
    assert items[k + 1] == (SG_SUMMARY_ITEM, SG_SUMMARY_TEXT)
    assert names.count(SG_SUMMARY_ITEM) == 1
    d = json_of(out["folder"])
    assert d["summary"] == OLD_SUMMARY_TEXT and d["summary_sg"] == SG_SUMMARY_TEXT
    # 열 정의 글에도 요약에서 뺀다는 것과 그 줄 이름이 있습니다(시트 3 과 json 이 같은 글)
    defs = {c["name"]: c["formula"] for c in d["columns"]}
    for col in SG_MM:
        assert "요약의 SG 평균·표준편차에서 뺍니다('%s' 줄)" % SG_SUMMARY_ITEM in defs[col], col
        assert dict(items)["열 정의: %s" % col] == defs[col]


@pytest.mark.parametrize("name", case_ids(SEED_CASES))
def test_종자_결과에는_언제나_SG_요약_글이_있다(runs, name):
    out, _, _ = runs[name]
    items = dict(common_items(out["folder"]))
    assert items[SG_SUMMARY_ITEM] == SG_SUMMARY_TEXT and items["요약 계산"] == OLD_SUMMARY_TEXT
    assert json_of(out["folder"])["summary_sg"] == SG_SUMMARY_TEXT


@pytest.mark.parametrize("name", case_ids(OTHER_CASES))
def test_잎_줄기_단면에는_SG_요약_글이_없고_요약_계산은_그대로(runs, name):
    out, _, _ = runs[name]
    items = common_items(out["folder"])
    assert SG_SUMMARY_ITEM not in [k for k, _ in items]
    assert dict(items)["요약 계산"] == OLD_SUMMARY_TEXT
    d = json_of(out["folder"])
    assert d["summary"] == OLD_SUMMARY_TEXT and d["summary_sg"] is None


def test_물체가_둘이어도_SG_값이_하나뿐이면_SG_표준편차만_빈다(tmp_path):
    """타원 하나와 1 px 선 하나(합성): 개수 2, 면적 표준편차는 있고, SG 표준편차는 비고, SG 평균은 타원 값입니다."""
    import cv2
    from plantimg.api import write_image

    rgb = np.full((160, 240, 3), 10, np.uint8)
    cv2.ellipse(rgb, (80, 80), (40, 20), 0, 0, 360, (220, 200, 150), -1)
    rgb[130, 150:230] = (220, 200, 150)                     # 한 줄짜리 물체(80 px): SG 를 잴 수 없음
    src = tmp_path / "원본 사진"
    src.mkdir()
    path = str(src / "타원과 선.png")
    write_image(path, rgb)
    res = analyze_image(rgb, auto=True, mm_per_px=E.S600, recipe="종자")
    assert len(res["rows"]) == 2
    good = [r for r in res["sg_rows"] if not math.isnan(r["SG_L"])]
    assert len(good) == 1 and all(math.isnan(r["SG_L"]) for r in res["sg_rows"] if r not in good)
    out = export_results([E.entry(path, res, [], True)], str(tmp_path / "결과"), now=E.NOW)
    s2 = sheets(out["folder"])["영상별 요약"]
    summary = dict(zip(s2[0], s2[1]))
    assert summary["개수"] == 2
    assert summary["표준편차_면적_mm2(Area)"] is not None
    for col, key in zip(SG_MM, SG_KEYS):
        assert summary["평균_" + col] == pytest.approx(good[0][key], rel=1e-15, abs=0), col
        assert summary["표준편차_" + col] is None, col
    assert dict(common_items(out["folder"]))[SG_SUMMARY_ITEM] == SG_SUMMARY_TEXT
