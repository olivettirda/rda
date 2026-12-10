"""종자 결과와 잎·줄기 단면 결과를 한 번에 내보내기(V-NUM-02, 2026-12-10. 사용자 결정 '나머지는 추천안대로'의 (나)).

SG 3단계가 SG 값이 있는 결과와 없는 결과를 섞어 내보내는 것을 ValueError 로 막았던 것을 되돌려, 바탕 커밋 3bf6b07 처럼
한 표로 받습니다. 한 장이라도 SG 값이 있으면 SG 여섯 열을 표 맨 끝에 두고, SG 값이 없는 사진의 행은 그 여섯 칸이
빈칸입니다. 장면은 모두 합성(tests/unit/export_sg_scenes.py)이고 실제 사진이 아닙니다.

바로잡음(합치기 검증 재수정 R-03, 2026-12-10): 첫 줄의 '사용자 결정'은 맞지 않습니다. 사용자의 '나머지는 추천안대로'는
SG 명세 검토의 추천 1~15 에 대한 답이고, (나)안은 그 뒤 검증 지적(V-NUM-02)을 보고 작업자가 정한 것입니다(근거는
CLAUDE.md '기존 기능은 지우지 않는다'). 사용자 확인 전입니다(docs/DECISIONS.md '합치기 검증 재수정').

기대값의 출처
- 기존 18열·줄·키: 같은 사례를 바탕 커밋 3bf6b07 로 내보낸 결과의 지문(tests/unit/data/export_sg_mixed_base.json 의
  'mixed'. tests/unit/export_sg_mixed_scenes.py 로 git worktree 에서 만들었고, 3.11·3.12·3.13 에서 같았음).
- 섞이지 않은 내보내기: 이 수정 앞 커밋 ff678f4 로 내보낸 결과의 전체 지문(같은 파일의 'single'). CSV 는 파일 바이트,
  엑셀은 세 시트의 모든 칸과 서식, json 은 전체(실행·PC 마다 다른 것만 뺌).
- SG 값: analyze_image 가 돌려준 'sg_rows' 그대로(float.hex 로 마지막 비트까지). 요약은 statistics.fmean·stdev.
- 빈칸의 뜻을 적은 글: 이 파일 안에 따로 적었습니다(구현의 상수를 쓰지 않음).
- QA 그림: 같은 실행에서 사진 하나만 내보낸 QA 그림의 바이트와 견줍니다(JPEG 바이트는 PC 마다 다를 수 있어 고정하지 않음).
- 엑셀의 빈칸: values_only 의 None 과 함께, 파일의 XML 에 그 칸이 아예 없는지(빈 글 칸이 아닌지) 봅니다(검증 V2-02).
- 엑셀 한 칸의 한도 32,767자(UTF-16 단위): 엑셀의 사양 값을 이 파일에 따로 적었습니다(검증 V2-01).
"""

import json
import math
import os
import statistics
import zipfile
from xml.etree import ElementTree

import numpy as np
import pytest
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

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
# SG 값이 없는 까닭은 잎·줄기 단면 레시피만이 아닙니다. SG 값을 재기 전 판에서 분석한 종자 결과도 있습니다(검증 V2-03).
MIXED_TEXT = ("SG 값이 없는 사진(SG 값을 재지 않는 잎·줄기 단면 레시피로 분석했거나, SG 값을 재기 전 판에서 분석한 결과)의 "
              "행은 SG 여섯 칸이 빈칸이고, 영상별 요약에서도 그 사진의 SG 평균·표준편차가 빈칸입니다. 잴 수 없어 빈칸인 "
              "물체('SG 열 요약 계산' 줄)와는 까닭이 다릅니다.")
# 섞인 내보내기에서 사진마다 두는 줄(시트 3 의 사진 블록, '엔진 레시피' 줄 바로 뒤. 검증 V2-01)
PER_IMAGE_ITEM = "SG 열 값"
PER_IMAGE_YES = "있음"
PER_IMAGE_NO = "없음(이 사진의 행과 영상별 요약의 SG 칸은 빈칸)"
# 이름을 이으면 엑셀 한 칸(32,767자)을 넘을 때 'SG 열 빈칸인 사진' 줄에 이름 대신 적는 글
XLSX_CELL_MAX = 32767
MIXED_IMAGES_LONG = ("%d장(이름을 이으면 엑셀 한 칸에 들어가지 않아 여기에 적지 않았습니다. 사진마다의 'SG 열 값' 줄과 "
                     "분석조건.json 의 sg_mixed.images 에 있습니다)")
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


def photo_items(folder, book="개체별_결과.xlsx"):
    """시트 3 의 사진 블록: {사진 이름: [(항목, 값)]}(파일의 차례 그대로)."""
    out = {}
    for r in sheets(folder, book)["분석 조건"][1:]:
        if r[0] != "(공통)":
            out.setdefault(r[0], []).append((r[1], r[2]))
    return out


_XML_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_XML_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def xml_cells(path, title):
    """엑셀 파일에서 그 시트의 XML 에 실제로 있는 칸: {칸 주소: (형식 t, 값이 든 자식이 있는지)}.

    openpyxl 은 값이 None 인 칸을 아예 쓰지 않고, 빈 글('')은 <c t="inlineStr"/> 같은 칸으로 씁니다. values_only 로
    읽으면 둘 다 None 이라 가를 수 없으므로 XML 을 직접 봅니다(검증 V2-02)."""
    with zipfile.ZipFile(path) as z:
        book = ElementTree.fromstring(z.read("xl/workbook.xml"))
        rels = ElementTree.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        rid = next(s.get(_XML_REL + "id") for s in book.iter(_XML_MAIN + "sheet") if s.get("name") == title)
        target = next(r.get("Target") for r in rels if r.get("Id") == rid).lstrip("/")
        if not target.startswith("xl/"):
            target = "xl/" + target
        sheet = ElementTree.fromstring(z.read(target))
    return {c.get("r"): (c.get("t"), len(c) > 0) for c in sheet.iter(_XML_MAIN + "c")}


def tiny_scene():
    """64×64 합성 사진: 어두운 바탕에 밝은 타원 하나(실제 사진이 아님)."""
    rgb = np.full((64, 64, 3), 20, np.uint8)
    yy, xx = np.mgrid[:64, :64]
    rgb[((yy - 32) ** 2 / 15.0 ** 2 + (xx - 32) ** 2 / 9.0 ** 2) <= 1] = (220, 200, 150)
    return rgb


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


@pytest.mark.parametrize("name", MIXED_NAMES)
def test_xlsx_SG_값이_없는_사진의_SG_칸은_파일에_칸이_없고_잴_수_없는_물체의_칸과_같다(mixed, name):
    """검증 V2-02: values_only 로 읽은 None 은 '칸 없음'과 '빈 글 칸'을 가르지 못합니다. 파일의 XML 에서 SG 값이 없는
    사진의 SG 칸(시트 1 의 여섯 칸, 영상별 요약의 열두 칸)이 잴 수 없는 물체(NaN)의 칸처럼 아예 없는지 봅니다.
    값이 있는 칸은 숫자 칸(t="n")입니다."""
    out, results, args = mixed[name]
    want = expected_rows(results, args)
    sg_cols = [get_column_letter(c) for c in range(19, 25)]
    for book in ("개체별_결과.xlsx", "개체별_결과_서식.xlsx"):
        path = os.path.join(out["folder"], book)
        cells = xml_cells(path, "개체별 값")
        blank_refs = []
        for r, (i, label, vals) in enumerate(want, start=2):
            assert cells["A%d" % r][0] == "inlineStr" and cells["R%d" % r] == ("n", True), "기존 열은 값이 있습니다"
            for k, col in enumerate(sg_cols):
                ref = "%s%d" % (col, r)
                if vals is None or math.isnan(vals[k]):
                    assert ref not in cells, (book, ref, cells.get(ref))
                    blank_refs.append(ref)
                else:
                    assert cells[ref] == ("n", True), (book, ref, cells.get(ref))
        assert blank_refs
        cells = xml_cells(path, "영상별 요약")
        n_cols = len(sheets(out["folder"], book)["영상별 요약"][0])
        sg_summary = [get_column_letter(c) for c in range(n_cols - 11, n_cols + 1)]
        for r, a in enumerate(args, start=2):
            assert cells["C%d" % r] == ("n", True), "면적 평균(기존 열)은 어느 사진이든 값입니다"
            mine = [vals for j, _, vals in want if j == r - 2]
            for k, col in enumerate(sg_summary):
                ref = "%s%d" % (col, r)
                if not is_seed(a):
                    assert ref not in cells, (book, ref, cells.get(ref))
                    continue
                n_vals = sum(1 for v in mine if not math.isnan(v[k // 2]))
                has_value = n_vals >= (1 if k % 2 == 0 else 2)          # 평균은 값 하나, 표준편차는 둘부터
                assert (ref in cells) == has_value, (book, ref, cells.get(ref))
                if has_value:
                    assert cells[ref] == ("n", True), (book, ref, cells.get(ref))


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
    # 파일의 XML 에서도 같은 표기입니다: 두 행 모두 SG 여섯 칸이 아예 없습니다(검증 V2-02. 빈 글 칸이 아님)
    for book in ("개체별_결과.xlsx", "개체별_결과_서식.xlsx"):
        cells = xml_cells(os.path.join(out["folder"], book), "개체별 값")
        row_of = {(r[0], r[1]): k for k, r in enumerate(rows, start=2)}
        leaf_numbers = [row_of[(r[0], r[1])] for r in rows if r[0] == "잎.png"]
        nan_number = row_of[("정조 장면+선.png", nan_label)]

        def sg_cells(n):
            return [cells.get("%s%d" % (get_column_letter(c), n)) for c in range(19, 25)]
        assert sg_cells(nan_number) == [None] * 6
        assert all(sg_cells(n) == sg_cells(nan_number) for n in leaf_numbers)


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
    assert all(r[1] != PER_IMAGE_ITEM for r in sheets(out["folder"])["분석 조건"]), "사진마다의 줄도 섞일 때만입니다"


@pytest.mark.parametrize("name", MIXED_NAMES)
def test_섞인_내보내기는_사진마다_엔진_레시피_뒤에_SG_열_값_줄을_둔다(mixed, name):
    """검증 V2-01: 사진 이름을 한 칸에 잇는 'SG 열 빈칸인 사진' 줄은 사진이 많으면 엑셀 한 칸을 넘을 수 있으므로, 사진
    수와 상관없이 잘리지 않게 사진 블록마다 SG 값이 있는지 한 줄 적습니다(분석조건.json 에는 사진마다 sg_measured)."""
    out, results, args = mixed[name]
    for book in ("개체별_결과.xlsx", "개체별_결과_서식.xlsx"):
        blocks = photo_items(out["folder"], book)
        assert list(blocks) == [im["name"] for im in out["images"]]
        for im, a in zip(out["images"], args):
            lines = blocks[im["name"]]
            keys = [k for k, _ in lines]
            assert keys.count(PER_IMAGE_ITEM) == 1
            k = keys.index("엔진 레시피")
            assert lines[k + 1] == (PER_IMAGE_ITEM, PER_IMAGE_YES if is_seed(a) else PER_IMAGE_NO), im["name"]
    assert [im["sg_measured"] for im in json_of(out["folder"])["images"]] == [is_seed(a) for a in args]


def test_SG_값을_재기_전_판의_종자_결과도_함께_받고_빈칸의_뜻에_그_까닭을_적는다(rgbs, tmp_path):
    """검증 V2-03: 엔진 레시피가 '종자'인데 'sg_rows' 가 없는 결과(SG 값을 재기 전 판에서 분석한 결과를 API·일괄 처리로
    넘긴 때)를 새 종자 결과와 함께 내보냅니다. 받고, 그 사진의 SG 칸은 빈칸이며, 빈칸의 뜻 글은 잎·줄기 단면 레시피만이
    아니라 이 까닭도 적습니다(잎·줄기 단면 레시피로 분석한 사진이라고 단정하지 않음)."""
    args = {"recipe": "종자", "split": False, "scale": True, "excluded": []}
    new = E.analyze(rgbs["현미 스캔"], args)
    old = {k: v for k, v in new.items() if k != "sg_rows"}          # SG 앞 판의 결과처럼 'sg_rows' 키가 없음
    src = str(tmp_path / "원본 사진")
    items = [E.entry(E.write_scene(src, "현미 새 판", rgbs["현미 스캔"]), new, [], True),
             E.entry(E.write_scene(src, "현미 예전 판", rgbs["현미 스캔"]), old, [], True)]
    out = export_results(items, str(tmp_path / "결과"), recipe_name="섞음", now=E.NOW)
    table = E.read_csv(out["folder"])
    assert table[0] == OLD_MM + SG_NAMES["mm"]
    new_rows = [r for r in table[1:] if r[0] == "현미 새 판.png"]
    old_rows = [r for r in table[1:] if r[0] == "현미 예전 판.png"]
    assert len(new_rows) == len(old_rows) == len(new["rows"]) > 0
    assert [r[1:18] for r in old_rows] == [r[1:18] for r in new_rows], "기존 열은 같은 결과라 같습니다"
    assert all(r[18:] == [""] * 6 for r in old_rows)
    assert all(c != "" for r in new_rows for c in r[18:])
    items3 = dict(common_items(out["folder"]))
    assert items3[MIXED_ITEM] == MIXED_TEXT
    assert items3[MIXED_IMAGES_ITEM] == "현미 예전 판.png"
    blocks = {k: dict(v) for k, v in photo_items(out["folder"]).items()}
    assert blocks["현미 예전 판.png"]["엔진 레시피"] == blocks["현미 새 판.png"]["엔진 레시피"] == "종자"
    assert blocks["현미 예전 판.png"][PER_IMAGE_ITEM] == PER_IMAGE_NO
    assert blocks["현미 새 판.png"][PER_IMAGE_ITEM] == PER_IMAGE_YES
    d = json_of(out["folder"])
    assert d["sg_mixed"] == {"note": MIXED_TEXT, "images": ["현미 예전 판.png"]}
    assert [im["sg_measured"] for im in d["images"]] == [True, False]


def _long_names(count, length, prefix):
    """길이가 length 인 서로 다른 사진 이름 count 개(확장자 '.png' 포함)."""
    names = []
    for k in range(count):
        stem = "%s_%04d_" % (prefix, k)
        names.append(stem + "x" * (length - len(stem) - 4) + ".png")
    return names


def test_SG_값이_없는_사진이_많아_이름이_엑셀_한_칸을_넘으면_장수와_있는_곳을_적고_이름은_사진마다_남긴다(tmp_path):
    """검증 V2-01: 'SG 열 빈칸인 사진' 줄은 사진 이름을 ', ' 로 이어 한 칸에 씁니다. 이은 글이 엑셀 한 칸(32,767자)을
    넘으면 예전에는 openpyxl 이 알리지 않고 잘라 써서 뒤쪽 이름이 빠졌습니다. 이제는 이름 대신 장수와 이름이 있는 곳을
    적고, 이름은 사진마다의 'SG 열 값' 줄과 분석조건.json 의 sg_mixed.images 에 온전히 남습니다.
    합성 사진 한 장(64×64)을 이름만 바꿔 301장으로 씁니다: 종자 결과 1장 + SG 값이 없는 잎 결과 300장(이름 120자,
    이으면 300 × 120 + 299 × 2 = 36,598자)."""
    rgb = tiny_scene()
    seed = E.analyze(rgb, {"recipe": "종자", "split": False, "scale": True})
    leaf = E.analyze(rgb, {"recipe": "잎", "split": False, "scale": True})
    assert seed["sg_rows"] is not None and leaf.get("sg_rows") is None
    src = str(tmp_path / "원본")
    names = ["종자 한 장.png"] + _long_names(300, 120, "잎")
    items = []
    for k, name in enumerate(names):
        path = E.write_scene(src, name[:-4], rgb)
        items.append(E.entry(path, seed if k == 0 else leaf, [], True))
    no_sg = names[1:]
    assert len(", ".join(no_sg)) == 36598 > XLSX_CELL_MAX
    out = export_results(items, str(tmp_path / "결과"), recipe_name="섞음", now=E.NOW)
    for book in ("개체별_결과.xlsx", "개체별_결과_서식.xlsx"):
        rows3 = sheets(out["folder"], book)["분석 조건"][1:]
        for r in rows3:
            assert not isinstance(r[2], str) or len(r[2].encode("utf-16-le")) // 2 <= XLSX_CELL_MAX, r[:2]
        common = {r[1]: r[2] for r in rows3 if r[0] == "(공통)"}
        assert common[MIXED_IMAGES_ITEM] == MIXED_IMAGES_LONG % 300
        assert common[MIXED_ITEM] == MIXED_TEXT
        per = {r[0]: r[2] for r in rows3 if r[1] == PER_IMAGE_ITEM}
        assert list(per) == names, "사진마다 한 줄씩, 이름이 온전합니다"
        assert per[names[0]] == PER_IMAGE_YES and all(per[n] == PER_IMAGE_NO for n in no_sg)
    assert json_of(out["folder"])["sg_mixed"]["images"] == no_sg


def test_SG_열_빈칸인_사진_줄은_엑셀_한_칸에_꼭_맞으면_이름을_넘으면_장수를_적는다():
    """검증 V2-01 의 경계: 이은 글이 32,767자이면 이름 그대로, 한 자라도 넘으면 장수입니다. 엑셀은 BMP 밖의 글자를 두
    자로 세므로(UTF-16) 그런 글자가 든 이름은 파이썬 글자 수가 같아도 넘을 수 있습니다."""
    from plantimg.export import _no_sg_images_text
    names = _long_names(321, 100, "잎")                       # 321 × 100 + 320 × 2 = 32,740자
    names[-1] = names[-1][:-4] + "x" * 27 + ".png"             # 32,767자
    joined = ", ".join(names)
    assert len(joined) == XLSX_CELL_MAX
    assert _no_sg_images_text(names) == joined
    over = names[:-1] + [names[-1][:-4] + "y.png"]
    assert len(", ".join(over)) == XLSX_CELL_MAX + 1
    assert _no_sg_images_text(over) == MIXED_IMAGES_LONG % 321
    wide = names[:-1] + ["\U0001D538" + names[-1][1:]]       # 글자 수는 같고 UTF-16 으로는 한 자 더
    assert len(", ".join(wide)) == XLSX_CELL_MAX
    assert _no_sg_images_text(wide) == MIXED_IMAGES_LONG % 321
    assert _no_sg_images_text(["잎.png", "줄기 단면.png"]) == "잎.png, 줄기 단면.png"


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
