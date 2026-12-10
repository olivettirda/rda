"""종자 결과와 잎·줄기 단면 결과를 한 번에 내보내기(V-NUM-02, 2026-12-10. 사용자 결정 '나머지는 추천안대로'의 (나)).

SG 3단계가 SG 값이 있는 결과와 없는 결과를 섞어 내보내는 것을 ValueError 로 막았던 것을 되돌려, 바탕 커밋 3bf6b07 처럼
한 표로 받습니다. 한 장이라도 SG 값이 있으면 SG 여섯 열을 표 맨 끝에 두고, SG 값이 없는 사진의 행은 그 여섯 칸이
빈칸입니다. 장면은 모두 합성(tests/unit/export_sg_scenes.py)이고 실제 사진이 아닙니다.

기대값의 출처
- 기존 18열·줄·키: 같은 사례를 바탕 커밋 3bf6b07 로 내보낸 결과의 지문(tests/unit/data/export_sg_mixed_base.json 의
  'mixed'. tests/unit/export_sg_mixed_scenes.py 로 git worktree 에서 만들었고, 3.11·3.12·3.13 에서 같았음).
- 섞이지 않은 내보내기: 이 수정 앞 커밋 ff678f4 로 내보낸 결과의 전체 지문(같은 파일의 'single'). CSV 는 파일 바이트,
  엑셀은 세 시트의 모든 칸과 서식, json 은 전체(실행·PC 마다 다른 것만 뺌).
- SG 값: analyze_image 가 돌려준 'sg_rows' 그대로(float.hex 로 마지막 비트까지). 요약은 statistics.fmean·stdev.
- 빈칸의 뜻을 적은 글: 이 파일 안에 따로 적었습니다(구현의 상수를 쓰지 않음).
- QA 그림: 같은 실행에서 사진 하나만 내보낸 QA 그림의 바이트와 견줍니다(JPEG 바이트는 PC 마다 다를 수 있어 고정하지 않음).
"""

import json
import math
import os
import statistics

import pytest
from openpyxl import load_workbook

from plantimg.export import export_results

from . import export_sg_mixed_scenes as M

E = M.E
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "export_sg_mixed_base.json")

OLD_MM = [
    "영상 이름", "물체 번호", "면적_mm2(Area)",
    "최대지름_Feret_mm(Feret)", "최소지름_Feret_mm(MinFeret)", "장폭비_Feret",
    "장축_타원_mm(Major)", "단축_타원_mm(Minor)", "장폭비_타원(AR)",
    "긴변_사각형_mm", "짧은변_사각형_mm", "장폭비_사각형",
    "둘레_mm(Perim.)", "원형도(Circ.)", "충실도(Solidity)",
    "둥글기(Round)", "무게중심X_mm(X)", "무게중심Y_mm(Y)",
]
SG_NAMES = {"mm": ["길이_SG_mm", "폭_SG_mm", "장폭비_SG", "면적_SG_mm2", "둘레_SG_mm", "원형도_SG"],
            "px": ["길이_SG_px", "폭_SG_px", "장폭비_SG", "면적_SG_px2", "둘레_SG_px", "원형도_SG"]}
SG_KEYS = ["SG_L", "SG_W", "SG_LWR", "SG_AS", "SG_PL", "SG_CS"]

# 분석 조건(시트 3)과 분석조건.json 에 적는 빈칸의 뜻(V-NUM-02). 섞인 내보내기에만 있습니다.
SG_COLUMNS_ITEM = "SG 열(SmartGrain 논문 정의)"
MIXED_ITEM = "SG 열 빈칸(SG 값이 없는 사진)"
MIXED_IMAGES_ITEM = "SG 열 빈칸인 사진"
MIXED_TEXT = ("SG 값이 없는 사진(SG 값을 재지 않는 잎·줄기 단면 레시피로 분석한 사진)의 행은 SG 여섯 칸이 빈칸이고, "
              "영상별 요약에서도 그 사진의 SG 평균·표준편차가 빈칸입니다. 잴 수 없어 빈칸인 물체('SG 열 요약 계산' 줄)와는 "
              "까닭이 다릅니다.")
SG_SUMMARY_TEXT = ("잴 수 없어 빈칸인 물체는 SG 열의 평균·표준편차에서 뺍니다. 그래서 SG 열은 개수보다 적은 물체로 "
                   "계산될 수 있고, 값이 하나뿐이면 표준편차가 빕니다.")
QA_LINES_ITEM = "QA 그림의 길이 선·폭 선"
QA_LINES_TEXT = ("기본 정의가 SG 라서 QA 그림에 물체마다 SG 길이 선(윤곽 위 가장 먼 두 점)과 폭 선(길이 선에 수직인 "
                 "가장 긴 단면)을 흰 선 + 양쪽 검은 선으로 그렸습니다(윤곽보다 가는 선). 사용자가 뺀 물체와 SG 값을 "
                 "잴 수 없는 물체에는 선이 없습니다.")
QA_LINES_MIXED_TEXT = QA_LINES_TEXT + " SG 값이 없는 사진의 QA 그림에는 선이 없습니다."

MIXED_NAMES = [c[0] for c in M.MIXED_CASES]
SG_CASE = M.with_definition(M.MIXED_CASES[0], "SG", "|정의 SG")


def solo(case, k, definition=None):
    """섞인 사례의 k 번째 사진 하나만 같은 인자로 내보내는 사례."""
    name, parts, kw = case
    kw = dict(kw)
    if definition:
        kw["definition"] = definition
    return ("%s|%d 만" % (name, k), [parts[k]], kw)


@pytest.fixture(scope="module")
def base():
    with open(BASE_JSON, encoding="utf-8") as f:
        record = json.load(f)
    assert record["mixed"]["commit"] == "3bf6b07" and record["mixed"]["plantimg_version"] == "0.2.0"
    assert record["single"]["commit"] == "ff678f4" and record["single"]["plantimg_version"] == "0.3.0"
    return record


@pytest.fixture(scope="module")
def rgbs():
    return E.scenes(ROOT)


@pytest.fixture(scope="module")
def cache():
    return {}


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    return str(tmp_path_factory.mktemp("섞인 내보내기 (시험)"))


def _run(case, rgbs, work, cache, key):
    out, used = E.run_case(case, rgbs, os.path.join(work, key), cache)
    return out, used, [a for _, a in case[1]]


@pytest.fixture(scope="module")
def mixed(rgbs, work, cache):
    """섞인 사례를 지금 코드로 분석·내보낸 결과: {사례 이름: (export_results 의 결과, [분석 결과], [분석 인자])}."""
    return {case[0]: _run(case, rgbs, work, cache, "섞음 %02d" % k) for k, case in enumerate(M.MIXED_CASES)}


@pytest.fixture(scope="module")
def single(rgbs, work, cache):
    """export_sg_scenes.CASES(종자만, 잎만, 줄기 단면만)를 지금 코드로 내보낸 결과."""
    return {case[0]: _run(case, rgbs, work, cache, "하나 %02d" % k) for k, case in enumerate(E.CASES)}


def unit_of(args):
    return "mm" if args["scale"] else "px"


def is_seed(args):
    return args["recipe"] == "종자"


def sheets(folder, name="개체별_결과.xlsx"):
    wb = load_workbook(os.path.join(folder, name))
    return {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}


def json_of(folder):
    with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
        return json.load(f)


def common_items(folder):
    return [(r[1], r[2]) for r in sheets(folder)["분석 조건"][1:] if r[0] == "(공통)"]


def file_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def qa_bytes(out, k):
    return file_bytes(os.path.join(out["folder"], *out["images"][k]["qa_file"].split("/")))


def by_photo(out, results, args):
    """{사진 이름: (분석 결과, 분석 인자)}"""
    return {im["name"]: (res, a) for im, res, a in zip(out["images"], results, args)}


def expected_rows(results, args):
    """표에 나올 행: [(사진 차례, 번호, SG 값 목록 또는 None)]. SG 값은 analyze_image 의 sg_rows 그대로입니다."""
    want = []
    for i, (res, a) in enumerate(zip(results, args)):
        sg = {r["label"]: r for r in res["sg_rows"]} if res["sg_rows"] is not None else None
        for row in res["rows"]:
            label = row["Label"]
            if label in a["excluded"]:
                continue
            want.append((i, label, [sg[label][k] for k in SG_KEYS] if sg is not None else None))
    return want


# ---------------------------------------------------------------------------
# 섞인 내보내기를 받는다. 기존 18열은 바탕 커밋과 같다
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", MIXED_NAMES)
def test_섞인_내보내기의_기존_열과_값_줄_키는_바탕_커밋과_같다(mixed, base, name):
    out, results, args = mixed[name]
    assert any(r["sg_rows"] is None for r in results) and any(r["sg_rows"] is not None for r in results)
    fp = M.old_fingerprint(out["folder"])
    want = base["mixed"]["cases"][name]
    for key in want:
        if key in ("column_order", "json_column_order"):
            continue
        assert fp[key] == want[key], key
    assert len(want["csv_header"]) == 18 and want["n_rows"] == out["n_rows"] > 0
    # 바탕에서는 SG 열이 없어 세 정의 글이었고, 지금은 SG 열이 있는 표의 글입니다(종자만 내보낸 표와 같음)
    assert want["column_order"] != fp["column_order"] and "네 정의" in fp["column_order"][0]


@pytest.mark.parametrize("name", MIXED_NAMES)
def test_섞인_내보내기는_SG_여섯_열이_맨_끝(mixed, base, name):
    out, results, args = mixed[name]
    folder = out["folder"]
    old = base["mixed"]["cases"][name]["csv_header"]
    sg = SG_NAMES[unit_of(args[0])]
    # 바탕의 18열(정의에 따라 묶음 차례만 다름. mm 이 아니면 _px)
    assert sorted(old) == sorted(OLD_MM if unit_of(args[0]) == "mm" else [h.replace("_mm", "_px") for h in OLD_MM])
    header = E.read_csv(folder)[0]
    assert header == old + sg
    s = sheets(folder)
    assert s["개체별 값"][0] == old + sg
    summary = base["mixed"]["cases"][name]["sheet2_header"] + [p + n for n in sg for p in ("평균_", "표준편차_")]
    assert s["영상별 요약"][0] == summary
    d = json_of(folder)
    assert [c["name"] for c in d["columns"]] == old + sg and d["summary_columns"] == summary
    assert d["output"]["sg_columns"] is True
    assert [im["sg_measured"] for im in d["images"]] == [is_seed(a) for a in args]


# ---------------------------------------------------------------------------
# SG 칸의 값과 빈칸
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", MIXED_NAMES)
def test_CSV_종자_행의_SG_값은_sg_rows_와_비트까지_같고_SG_값이_없는_사진의_행은_빈칸(mixed, name):
    out, results, args = mixed[name]
    table = E.read_csv(out["folder"])[1:]
    want = expected_rows(results, args)
    assert len(table) == len(want) == out["n_rows"]
    names = [im["name"] for im in out["images"]]
    blank_rows = 0
    for line, (i, label, vals) in zip(table, want):
        assert line[0] == names[i] and int(line[1]) == label           # 행 순서: 사진 순서, 그 안에서 번호 순서
        assert len(line) == 24
        if vals is None:
            assert line[18:] == [""] * 6, (name, line[0], label)
            blank_rows += 1
            continue
        for cell, v in zip(line[18:], vals):
            if math.isnan(v):
                assert cell == ""
            else:
                assert cell != "" and float(cell).hex() == float(v).hex(), (name, label, cell, v)
    n_blank = sum(len([r for r in res["rows"] if r["Label"] not in a["excluded"]])
                  for res, a in zip(results, args) if not is_seed(a))
    assert blank_rows == n_blank > 0


@pytest.mark.parametrize("name", MIXED_NAMES)
def test_xlsx_종자_행의_SG_값과_SG_값이_없는_사진의_빈_셀(mixed, name):
    out, results, args = mixed[name]
    want = expected_rows(results, args)
    for book in ("개체별_결과.xlsx", "개체별_결과_서식.xlsx"):
        rows = sheets(out["folder"], book)["개체별 값"][1:]
        assert len(rows) == len(want)
        for got, (i, label, vals) in zip(rows, want):
            assert got[1] == label
            if vals is None:
                assert got[18:] == [None] * 6, (book, label)
                continue
            for g, v in zip(got[18:], vals):
                if math.isnan(v):
                    assert g is None
                else:
                    assert isinstance(g, (int, float)) and not isinstance(g, bool), (g, v)
                    assert abs(g - v) <= 1e-15 * abs(v), (g, v)


def test_SG_값이_없는_사진의_빈칸은_잴_수_없는_물체의_빈칸과_같은_표기(mixed):
    """'잎+정조+선' 사례: 정조 장면의 1 px 선(SG 로 잴 수 없음, NaN)의 SG 칸과 잎 행의 SG 칸이 CSV 에서는 빈 글,
    xlsx 에서는 빈 셀로 같습니다. 기존 18열은 둘 다 값이 있습니다."""
    name = "잎+정조+선(잎 먼저)|mm|타원|3 뺌"
    out, results, args = mixed[name]
    by = by_photo(out, results, args)
    paddy, _ = by["정조 장면+선.png"]
    (nan_label,) = [r["label"] for r in paddy["sg_rows"] if math.isnan(r["SG_L"])]
    table = E.read_csv(out["folder"])
    (nan_row,) = [r for r in table[1:] if r[0] == "정조 장면+선.png" and int(r[1]) == nan_label]
    leaf_rows = [r for r in table[1:] if r[0] == "잎.png"]
    assert leaf_rows and nan_row[18:] == [""] * 6
    assert all(r[18:] == nan_row[18:] for r in leaf_rows)
    assert all(c != "" for r in leaf_rows + [nan_row] for c in r[:18])
    rows = sheets(out["folder"])["개체별 값"][1:]
    (x_nan,) = [r for r in rows if r[0] == "정조 장면+선.png" and r[1] == nan_label]
    assert all(r[18:] == x_nan[18:] == [None] * 6 for r in rows if r[0] == "잎.png")


@pytest.mark.parametrize("name", MIXED_NAMES)
def test_영상별_요약은_SG_값이_없는_사진의_SG_칸이_빈칸이고_종자_사진은_값(mixed, name):
    out, results, args = mixed[name]
    want = expected_rows(results, args)
    for book in ("개체별_결과.xlsx", "개체별_결과_서식.xlsx"):
        summary = sheets(out["folder"], book)["영상별 요약"]
        assert [line[0] for line in summary[1:]] == [im["name"] for im in out["images"]]
        for i, line in enumerate(summary[1:]):
            mine = [vals for j, _, vals in want if j == i]
            assert line[1] == len(mine) > 0
            assert line[2] is not None, "면적 평균(기존 열)은 어느 사진이든 값입니다"
            if not is_seed(args[i]):
                assert line[-12:] == [None] * 12, (book, line[0])
                continue
            for k in range(6):
                vals = [v[k] for v in mine if not math.isnan(v[k])]
                mean, sd = line[-12 + 2 * k], line[-11 + 2 * k]
                assert mean == pytest.approx(statistics.fmean(vals), rel=1e-15, abs=0)
                assert sd == pytest.approx(statistics.stdev(vals), rel=1e-15, abs=0)


# ---------------------------------------------------------------------------
# 빈칸의 뜻(분석 조건, 분석조건.json)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", MIXED_NAMES)
def test_섞인_내보내기는_분석_조건과_json_에_빈칸의_뜻과_사진을_적는다(mixed, name):
    out, results, args = mixed[name]
    no_sg = [im["name"] for im, a in zip(out["images"], args) if not is_seed(a)]
    items = common_items(out["folder"])
    keys = [k for k, _ in items]
    k = keys.index(SG_COLUMNS_ITEM)
    assert items[k + 1] == (MIXED_ITEM, MIXED_TEXT)
    assert items[k + 2] == (MIXED_IMAGES_ITEM, ", ".join(no_sg))
    assert keys.count(MIXED_ITEM) == keys.count(MIXED_IMAGES_ITEM) == 1
    assert dict(items)["SG 열 요약 계산"] == SG_SUMMARY_TEXT                  # 요약 글은 종자만 낸 표와 같습니다
    assert QA_LINES_ITEM not in keys                                          # 기본 정의가 SG 가 아니면 계측 선이 없습니다
    d = json_of(out["folder"])
    assert d["sg_mixed"] == {"note": MIXED_TEXT, "images": no_sg}
    assert d["summary_sg"] == SG_SUMMARY_TEXT
    # 서식 파일의 분석 조건도 같습니다
    assert [(r[1], r[2]) for r in sheets(out["folder"], "개체별_결과_서식.xlsx")["분석 조건"][1:]
            if r[0] == "(공통)"] == items


@pytest.mark.parametrize("name", [c[0] for c in E.CASES])
def test_섞이지_않은_내보내기는_이_수정_앞_ff678f4_와_전체_지문이_같다(single, base, name):
    """종자만, 잎만, 줄기 단면만 내보낸 결과는 CSV 바이트, 엑셀의 모든 칸, json 전체가 ff678f4 와 같습니다."""
    out, results, args = single[name]
    assert M.full_fingerprint(out["folder"]) == base["single"]["cases"][name]
    keys = [k for k, _ in common_items(out["folder"])]
    assert MIXED_ITEM not in keys and MIXED_IMAGES_ITEM not in keys
    assert "sg_mixed" not in json_of(out["folder"])


# ---------------------------------------------------------------------------
# QA 그림과 기본 정의 'SG'
# ---------------------------------------------------------------------------

def test_섞여도_QA_그림은_사진_하나만_내보낸_것과_같다(mixed, rgbs, work, cache):
    case = M.MIXED_CASES[0]
    out, _, _ = mixed[case[0]]
    for k in range(len(case[1])):
        alone, _, _ = _run(solo(case, k), rgbs, work, cache, "QA 하나 %d" % k)
        assert qa_bytes(out, k) == qa_bytes(alone, 0), k


def test_SG_정의를_섞인_내보내기에_주면_받고_계측_선은_SG_값이_있는_사진에만(mixed, rgbs, work, cache):
    """결정: 막지 않고 받습니다. 열 순서는 Feret 과 같아 CSV 가 Feret 으로 내보낸 것과 바이트까지 같고, QA 그림의 계측
    선은 SG 값이 있는 종자 사진에만 그립니다(잎 사진의 QA 그림은 선 없는 그림 그대로)."""
    feret, _, _ = mixed[M.MIXED_CASES[0][0]]
    out, results, args = _run(SG_CASE, rgbs, work, cache, "정의 SG")
    assert [is_seed(a) for a in args] == [True, False]
    assert file_bytes(os.path.join(out["folder"], "개체별_결과.csv")) == \
        file_bytes(os.path.join(feret["folder"], "개체별_결과.csv"))
    seed_sg, _, _ = _run(solo(SG_CASE, 0), rgbs, work, cache, "정의 SG 종자만")
    assert qa_bytes(out, 0) == qa_bytes(seed_sg, 0), "종자 사진: 종자만 SG 로 내보낸 그림(계측 선 있음)과 같습니다"
    assert qa_bytes(out, 0) != qa_bytes(feret, 0), "종자 사진에는 계측 선이 있습니다"
    assert qa_bytes(out, 1) == qa_bytes(feret, 1), "잎 사진: 선 없는 그림 그대로입니다"
    items = dict(common_items(out["folder"]))
    assert items["기본 정의(열 순서)"] == "SG"
    assert items[QA_LINES_ITEM] == QA_LINES_MIXED_TEXT
    assert items[MIXED_ITEM] == MIXED_TEXT and items[MIXED_IMAGES_ITEM] == "잎.png"
    d = json_of(out["folder"])
    assert d["recipe"]["definition"] == "SG" and d["sg_mixed"]["images"] == ["잎.png"]
    # 섞이지 않은 SG 내보내기의 계측 선 글은 예전 그대로입니다
    assert dict(common_items(seed_sg["folder"]))[QA_LINES_ITEM] == QA_LINES_TEXT


def test_SG_정의는_SG_값이_한_장도_없으면_여전히_받지_않는다(rgbs, tmp_path):
    case = ("잎+줄기 단면|정의 SG", [("잎", {"recipe": "잎", "split": False, "scale": True, "excluded": []}),
                                    ("줄기 단면", {"recipe": "줄기 단면", "split": False, "scale": True,
                                                  "excluded": []})],
            {"definition": "SG", "recipe_name": "섞음"})
    target = os.path.join(str(tmp_path), "결과")
    items = []
    for scene, a in case[1]:
        res = E.analyze(rgbs[scene], a)
        path = E.write_scene(str(tmp_path / "원본 사진"), scene, rgbs[scene])
        items.append(E.entry(path, res, [], True))
    with pytest.raises(ValueError, match="SG"):
        export_results(items, target, definition="SG", now=E.NOW)
    assert not os.path.exists(target)                       # 파일을 쓰기 전에 막습니다
    got = export_results(items, target, definition="Feret", now=E.NOW)
    assert E.read_csv(got["folder"])[0] == OLD_MM          # SG 값이 한 장도 없으면 SG 열이 없습니다
    assert "sg_mixed" not in json_of(got["folder"])
