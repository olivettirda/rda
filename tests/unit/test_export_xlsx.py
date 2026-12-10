"""plantimg.export.export_results: 결과 폴더(docs/SPEC.md 11장, docs/PHASE4_PLAN.md 8장·13장, 결정 P4-3~P4-6).

장면: 합성 현미 스캔(tools/phase3_qa.make_seed_scan, 1600 × 1100, PNG 에 600 dpi 를 적음 → 파일 값 599.9988 dpi).
settings={'split': True} 이면 물체 40, 레시피 기본(분리 끔)이면 36 입니다(PHASE4_PLAN 0장에서 잰 값).
사진은 한글·공백·괄호가 든 경로에 두고, 결과도 한글·공백·괄호가 든 폴더에 냅니다.

기대값의 출처
- 열 이름: 이 시험 안에 따로 적은 목록(SPEC 11장 순서·4.4 단위·DESIGN 7장 'ImageJ 이름을 괄호로', PHASE4_PLAN 8장 표,
  결정 P4-4). 구현의 상수를 쓰지 않습니다.
- 값: analyze_image 가 돌려준 'rows' 그대로(장폭비_Feret = Feret ÷ MinFeret, 장폭비_사각형 = RectL ÷ RectW 는 이 시험
  안에서 나눔). xlsx 는 상대 10⁻¹⁵(openpyxl 이 유효숫자 16자리로 씀), CSV 는 완전 일치.
- 요약: statistics.fmean·statistics.stdev(n−1)로 이 시험 안에서 계산.
"""

import csv
import datetime
import hashlib
import importlib.util
import json
import os
import shutil
import statistics

import numpy as np
import pytest
from openpyxl import load_workbook

import plantimg
import plantimg.export as export
from plantimg.api import analyze_image, read_image, write_image
from plantimg.export import ExportError, export_results, qa_file_names, sheet1_columns
from plantimg.qa import draw_qa
from plantimg.scale import mm_per_px_from_dpi, read_resolution

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NOW = datetime.datetime(2026, 12, 9, 15, 30, 0)
SHEETS = ["개체별 값", "영상별 요약", "분석 조건"]
USER_EXCLUDED = [5, 12]

# 시트 1 과 CSV 의 열 이름(축척 있음). 이 시험 안에 따로 적은 목록입니다(구현의 상수를 쓰지 않음).
HEADER_MM = [
    "영상 이름", "물체 번호", "면적_mm2(Area)",
    "최대지름_Feret_mm(Feret)", "최소지름_Feret_mm(MinFeret)", "장폭비_Feret",
    "장축_타원_mm(Major)", "단축_타원_mm(Minor)", "장폭비_타원(AR)",
    "긴변_사각형_mm", "짧은변_사각형_mm", "장폭비_사각형",
    "둘레_mm(Perim.)", "원형도(Circ.)", "충실도(Solidity)",
    "둥글기(Round)", "무게중심X_mm(X)", "무게중심Y_mm(Y)",
]
HEADER_PX = [
    "영상 이름", "물체 번호", "면적_px2(Area)",
    "최대지름_Feret_px(Feret)", "최소지름_Feret_px(MinFeret)", "장폭비_Feret",
    "장축_타원_px(Major)", "단축_타원_px(Minor)", "장폭비_타원(AR)",
    "긴변_사각형_px", "짧은변_사각형_px", "장폭비_사각형",
    "둘레_px(Perim.)", "원형도(Circ.)", "충실도(Solidity)",
    "둥글기(Round)", "무게중심X_px(X)", "무게중심Y_px(Y)",
]
# 열마다 값을 어디서 가져오는지(엔진 행의 키, 또는 (분자, 분모))
SOURCE = [None, "Label", "Area", "Feret", "MinFeret", ("Feret", "MinFeret"), "Major", "Minor", "AR",
          "RectL", "RectW", ("RectL", "RectW"), "Perim.", "Circ.", "Solidity", "Round", "X", "Y"]
# 영상별 요약에서 요약하는 열(무게중심 제외, 결정 P4-3)
SUMMARY_SOURCES = [s for s in SOURCE[2:16]]
# SG 3단계(2026-12-10, 사용자 결정 질문 B): 종자 레시피의 결과에는 SmartGrain 논문 정의로 잰 여섯 열이 표 맨 끝
# (무게중심Y 뒤)에 붙습니다. 위의 18열은 자리·이름·값이 그대로입니다. 값은 analyze_image 의 'sg_rows' 에서 같은 물체
# 번호의 행을 가져옵니다(SG_SOURCE 는 그 행의 키). 영상별 요약에도 이 여섯의 평균·표준편차가 맨 끝에 붙습니다.
SG_HEADER_MM = ["길이_SG_mm", "폭_SG_mm", "장폭비_SG", "면적_SG_mm2", "둘레_SG_mm", "원형도_SG"]
SG_HEADER_PX = ["길이_SG_px", "폭_SG_px", "장폭비_SG", "면적_SG_px2", "둘레_SG_px", "원형도_SG"]
SG_SOURCE = ["SG_L", "SG_W", "SG_LWR", "SG_AS", "SG_PL", "SG_CS"]


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_for_export", os.path.join(ROOT, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def snapshot(folder):
    out = []
    for dirpath, dirnames, filenames in os.walk(folder):
        for name in sorted(dirnames + filenames):
            p = os.path.join(dirpath, name)
            st = os.stat(p)
            out.append((os.path.relpath(p, folder), st.st_size if os.path.isfile(p) else -1, st.st_mtime_ns))
    return sorted(out)


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def image_entry(path, result, user_excluded=(), scale=None, **extra):
    entry = {"path": path, "sha256": sha256(path), "result": result, "user_excluded": list(user_excluded),
             "scale": scale, "read_notes": [], "analyzed_at": "2026-12-09T15:00:00+09:00",
             "size_bytes": os.path.getsize(path)}
    entry.update(extra)
    return entry


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    tool = load_tool()
    base = tmp_path_factory.mktemp("내보내기 시험")
    src = os.path.join(str(base), "시범 사진 (합성)")
    os.makedirs(src)
    path = os.path.join(src, "현미 600dpi.png")
    rgb0, _ = tool.make_seed_scan()
    write_image(path, rgb0)
    tool._add_png_dpi(path, 600)
    info = read_resolution(path)
    assert info["raw"] == (23622, 23622) and info["raw_unit"] == "px/m"
    mm = mm_per_px_from_dpi(info["dpi"])
    rgb = read_image(path)
    split = analyze_image(rgb, auto=True, mm_per_px=mm, settings={"split": True})
    default = analyze_image(rgb, auto=True, mm_per_px=mm)
    no_scale = analyze_image(rgb, auto=True, mm_per_px=None, settings={"split": True})
    assert len(split["rows"]) == 40 and len(default["rows"]) == 36 and len(no_scale["rows"]) == 40
    scale = {"mm_per_px": mm, "method": "dpi", "source": info["source"], "dpi": info["dpi"], "raw": info["raw"],
             "raw_unit": info["raw_unit"]}
    return {"base": str(base), "src": src, "path": path, "rgb": rgb, "mm": mm, "scale": scale, "info": info,
            "split": split, "default": default, "no_scale": no_scale}


@pytest.fixture(scope="module")
def exported(scene):
    before = snapshot(scene["src"])
    out_root = os.path.join(scene["base"], "결과 (내보내기)")
    steps = []
    out = export_results([image_entry(scene["path"], scene["split"], USER_EXCLUDED, scene["scale"])], out_root,
                         now=NOW, progress=lambda done, total, text: steps.append((done, total, text)))
    after = snapshot(scene["src"])
    return {"out": out, "out_root": out_root, "before": before, "after": after, "steps": steps}


def path_of(exported, rel):
    return os.path.join(exported["out"]["folder"], *rel.split("/"))


def read_sheet(path, title):
    wb = load_workbook(path)
    return [list(r) for r in wb[title].iter_rows(values_only=True)]


def expected_rows(result, excluded=()):
    sg = {x["label"]: x for x in result.get("sg_rows") or []}        # SG 3단계: 종자 레시피의 SG 값
    rows = []
    for r in result["rows"]:
        if r["Label"] in excluded:
            continue
        vals = []
        for src in SOURCE[1:]:
            if isinstance(src, tuple):
                vals.append(r[src[0]] / r[src[1]])
            else:
                vals.append(r[src])
        if sg:
            vals += [sg[r["Label"]][k] for k in SG_SOURCE]             # SG 3단계: 맨 끝 여섯 열
        rows.append(vals)
    return rows


# ---------------------------------------------------------------------------
# 폴더와 파일
# ---------------------------------------------------------------------------

def test_결과_폴더_이름과_파일_목록(exported):
    out = exported["out"]
    assert out["folder_name"] == "20261209_153000_종자_형태"
    assert os.path.dirname(out["folder"]) == os.path.abspath(exported["out_root"])
    assert out["files"] == ["개체별_결과.xlsx", "개체별_결과_서식.xlsx", "개체별_결과.csv", "QA/현미 600dpi_QA.jpg",
                            "분석조건.json"]
    on_disk = sorted(os.path.relpath(os.path.join(d, f), out["folder"]).replace(os.sep, "/")
                     for d, _, fs in os.walk(out["folder"]) for f in fs)
    assert on_disk == sorted(out["files"])
    assert out["n_rows"] == 38
    assert out["images"] == [{"name": "현미 600dpi.png", "n_rows": 38, "qa_file": "QA/현미 600dpi_QA.jpg"}]
    print("\n결과 폴더: %s\n  %s" % (out["folder"], "\n  ".join(out["files"])))


def test_원본_폴더는_그대로다(exported):
    assert exported["before"] == exported["after"]
    assert [e[0] for e in exported["after"]] == ["현미 600dpi.png"]


def test_진행_알림(exported):
    steps = exported["steps"]
    total = steps[0][1]
    assert total == 2 * 1 + 4
    assert [s[0] for s in steps] == list(range(total + 1))
    assert all(s[1] == total for s in steps)
    assert all(isinstance(s[2], str) and s[2] and "!" not in s[2] for s in steps)


# ---------------------------------------------------------------------------
# 개체별 값(시트 1, CSV)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["개체별_결과.xlsx", "개체별_결과_서식.xlsx"])
def test_시트_이름과_순서(exported, name):
    wb = load_workbook(path_of(exported, name))
    assert wb.sheetnames == SHEETS


def test_열_이름(exported):
    rows = read_sheet(path_of(exported, "개체별_결과.xlsx"), "개체별 값")
    print("\n다시 읽은 열 이름: %s" % rows[0])
    assert rows[0] == HEADER_MM + SG_HEADER_MM                         # SG 3단계: 맨 끝에 SG 여섯 열
    with open(path_of(exported, "개체별_결과.csv"), encoding="utf-8-sig", newline="") as f:
        assert next(csv.reader(f)) == HEADER_MM + SG_HEADER_MM


def test_행_수와_물체_번호(exported, scene):
    rows = read_sheet(path_of(exported, "개체별_결과.xlsx"), "개체별 값")[1:]
    assert len(rows) == 38
    assert [r[1] for r in rows] == [k for k in range(1, 41) if k not in USER_EXCLUDED]
    assert all(r[0] == "현미 600dpi.png" for r in rows)


def test_xlsx_값은_analyze_image_와_상대_1e_15_안에서_같다(exported, scene):
    rows = read_sheet(path_of(exported, "개체별_결과.xlsx"), "개체별 값")[1:]
    want = expected_rows(scene["split"], USER_EXCLUDED)
    assert len(rows) == len(want)
    worst = 0.0
    for got, exp in zip(rows, want):
        assert got[1] == exp[0] and isinstance(got[1], int)
        for g, e in zip(got[2:], exp[1:]):
            assert isinstance(g, (int, float)) and not isinstance(g, bool)
            rel = abs(g - e) / abs(e)
            worst = max(worst, rel)
            assert rel <= 1e-15, (g, e)
    print("\nxlsx 다시 읽은 값의 최대 상대 차이: %.3g" % worst)


def test_CSV_값은_완전히_같다(exported, scene):
    with open(path_of(exported, "개체별_결과.csv"), encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))[1:]
    want = expected_rows(scene["split"], USER_EXCLUDED)
    assert len(rows) == len(want) == 38
    for got, exp in zip(rows, want):
        assert got[0] == "현미 600dpi.png"
        assert int(got[1]) == exp[0]
        assert [float(v) for v in got[2:]] == exp[1:]


def test_CSV_는_BOM_과_CRLF(exported):
    with open(path_of(exported, "개체별_결과.csv"), "rb") as f:
        data = f.read()
    assert data[:3] == b"\xef\xbb\xbf"
    assert data.count(b"\r\n") == 39 and data.count(b"\n") == 39 and data.endswith(b"\r\n")


def test_서식_없는_판은_글꼴_채우기_테두리를_지정하지_않는다(exported):
    wb = load_workbook(path_of(exported, "개체별_결과.xlsx"))
    n = 0
    for ws in wb.worksheets:
        assert ws.freeze_panes is None and ws.auto_filter.ref is None
        for row in ws.iter_rows():
            for c in row:
                n += 1
                assert not c.has_style, (ws.title, c.coordinate)
                assert not c.font.b and c.fill.fill_type is None
                assert c.border.left.style is None and c.border.top.style is None
    assert n > 38 * 18


def test_서식_판은_머리글_굵게_첫_행_고정_자동_필터(exported):
    plain = load_workbook(path_of(exported, "개체별_결과.xlsx"))
    fmt = load_workbook(path_of(exported, "개체별_결과_서식.xlsx"))
    for ws in fmt.worksheets:
        rows = list(ws.iter_rows())
        assert ws.freeze_panes == "A2"
        last = rows[0][-1].column_letter
        assert ws.auto_filter.ref == "A1:%s%d" % (last, len(rows))
        assert all(c.font.b for c in rows[0])
        assert not any(c.font.b for r in rows[1:] for c in r)
        assert not any(c.fill.fill_type for r in rows for c in r)
        assert ([[c.value for c in r] for r in rows]
                == [list(r) for r in plain[ws.title].iter_rows(values_only=True)])
    assert fmt["개체별 값"].auto_filter.ref == "A1:X39"           # SG 3단계: 예전 'A1:R39'(18열)에 SG 여섯 열


# ---------------------------------------------------------------------------
# 영상별 요약(시트 2)
# ---------------------------------------------------------------------------

def test_영상별_요약은_개수와_평균_표준편차_n_1(exported, scene):
    rows = read_sheet(path_of(exported, "개체별_결과.xlsx"), "영상별 요약")
    header = ["영상 이름", "개수"]
    for name in HEADER_MM[2:16]:
        header += ["평균_" + name, "표준편차_" + name]
    for name in SG_HEADER_MM:                                          # SG 3단계: 맨 끝에 SG 여섯 열의 요약
        header += ["평균_" + name, "표준편차_" + name]
    assert rows[0] == header
    assert not any("무게중심" in h for h in rows[0])
    assert len(rows) == 2
    got = rows[1]
    assert got[:2] == ["현미 600dpi.png", 38]
    want = expected_rows(scene["split"], USER_EXCLUDED)
    for j, _ in enumerate(SUMMARY_SOURCES):
        vals = [r[1 + j] for r in want]
        mean, sd = statistics.fmean(vals), statistics.stdev(vals)
        assert got[2 + 2 * j] == pytest.approx(mean, rel=1e-15, abs=0)      # V-TQ-03: 1e-14·1e-12 에서 좁힘
        assert got[3 + 2 * j] == pytest.approx(sd, rel=1e-15, abs=0)
    # SG 3단계: SG 여섯 열(want 행의 자리 17부터. 0부터 셈)의 평균·표준편차는 맨 끝입니다
    n = len(SUMMARY_SOURCES)
    for k in range(len(SG_SOURCE)):
        vals = [r[17 + k] for r in want]
        assert got[2 + 2 * (n + k)] == pytest.approx(statistics.fmean(vals), rel=1e-15, abs=0)
        assert got[3 + 2 * (n + k)] == pytest.approx(statistics.stdev(vals), rel=1e-15, abs=0)
    assert len(got) == 2 + 2 * (n + len(SG_SOURCE))


def test_요약은_물체_1개면_표준편차를_비우고_0개면_개수_0(scene, tmp_path):
    res = dict(scene["split"])
    keep_one = [k for k in range(1, 41) if k != 7]
    out = export_results([image_entry(scene["path"], res, keep_one, scene["scale"])], str(tmp_path / "결과"), now=NOW)
    rows = read_sheet(os.path.join(out["folder"], "개체별_결과.xlsx"), "영상별 요약")
    one = rows[1]
    assert one[1] == 1 and all(v is None for v in one[3::2]) and all(v is not None for v in one[2::2])
    out = export_results([image_entry(scene["path"], res, range(1, 41), scene["scale"])], str(tmp_path / "결과"),
                         now=NOW)
    assert out["folder_name"].endswith("_2")
    rows = read_sheet(os.path.join(out["folder"], "개체별_결과.xlsx"), "영상별 요약")
    assert rows[1][:2] == ["현미 600dpi.png", 0] and all(v is None for v in rows[1][2:])
    assert len(read_sheet(os.path.join(out["folder"], "개체별_결과.xlsx"), "개체별 값")) == 1


# ---------------------------------------------------------------------------
# 분석 조건(시트 3)과 분석조건.json
# ---------------------------------------------------------------------------

def conditions(exported):
    rows = read_sheet(path_of(exported, "개체별_결과.xlsx"), "분석 조건")
    assert rows[0] == ["영상 이름", "항목", "값"]
    return {(r[0], r[1]): r[2] for r in rows[1:]}


def test_분석_조건_시트(exported, scene):
    c = conditions(exported)
    name = "현미 600dpi.png"
    assert c[(name, "내가 뺀 물체 번호")] == "5, 12"
    assert c[(name, "내가 뺀 물체 수")] == 2
    assert c[(name, "프로그램이 뺀 물체 수")] == 3
    assert c[(name, "프로그램이 뺀 물체: 테두리")] == 3 and c[(name, "프로그램이 뺀 물체: 작음")] == 0
    assert c[(name, "개체별 값 행 수")] == 38 and c[(name, "분석에서 잰 물체 수")] == 40
    assert c[(name, "구멍 규칙")] == scene["split"]["conditions"]["objects"]["hole_rule"]
    assert c[(name, "구멍 안 물체를 바깥 물체에 넣은 수")] == 0
    assert c[(name, "테두리 물체의 구멍 안에서 풀려 따로 센 물체 수")] == 0
    assert c[(name, "단위")] == "mm"
    assert c[(name, "축척(mm/px)")] == pytest.approx(scene["mm"], rel=1e-15, abs=0)      # xlsx 는 16자리(완전한 값은 json)
    assert c[(name, "축척 파일 원값")] == "23622 × 23622 px/m"
    assert c[(name, "임계값 방법")] == "Otsu"
    assert c[(name, "배경색 R, G, B(가장자리 띠에서 추정)")] == "10, 10, 12"
    assert c[(name, "임계값(배경과의 색 차이 ΔE*ab)")] == pytest.approx(scene["split"]["auto_info"]["threshold"],
                                                                rel=1e-15, abs=0)
    assert c[(name, "붙은 물체 분리")] == "켬"
    assert c[(name, "SHA-256")] == sha256(scene["path"])
    assert "16자리" in c[("(공통)", "엑셀 자릿수")]
    assert c[("(공통)", "레시피")] == "종자 형태"
    assert c[("(공통)", "열 정의: 장폭비_Feret")].startswith("Feret ÷ MinFeret")
    assert c[("(공통)", "열 정의: 장폭비_사각형")].startswith("RectL ÷ RectW")


def test_분석조건_json(exported, scene):
    with open(path_of(exported, "분석조건.json"), encoding="utf-8") as f:
        d = json.load(f)
    assert d["program"]["version"] == plantimg.__version__
    assert d["recipe"]["name"] == "종자 형태" and d["recipe"]["definition"] == "Feret"
    assert {"numpy", "opencv", "scipy", "openpyxl", "plantimg"} <= set(d["libraries"])
    assert d["python"]["version"] and d["os"]["platform"]
    assert d["output"]["files"] == exported["out"]["files"]
    assert [c["name"] for c in d["columns"]] == HEADER_MM + SG_HEADER_MM   # SG 3단계: 맨 끝에 SG 여섯 열
    assert d["columns"][2]["imagej"] == "Area" and d["columns"][9]["imagej"] is None
    im = d["images"][0]
    assert im["name"] == "현미 600dpi.png" and im["folder"] == scene["src"]
    assert im["sha256"] == sha256(scene["path"]) and im["size_bytes"] == os.path.getsize(scene["path"])
    assert im["scale"]["raw"] == [23622, 23622] and im["scale"]["raw_unit"] == "px/m"
    assert im["scale"]["dpi"] == [599.9988, 599.9988] and im["mm_per_px"] == scene["mm"]
    assert im["user_excluded"] == USER_EXCLUDED
    assert im["auto_excluded"]["count"] == 3 and im["auto_excluded"]["edge"] == 3
    assert im["hole_rule"] == scene["split"]["conditions"]["objects"]["hole_rule"]
    assert im["absorbed_objects"] == 0 and im["released_kept"] == 0
    assert im["counts"]["released_kept"] == 0
    assert im["threshold"]["method"] == "otsu"
    assert im["conditions"]["objects"]["split"] is True
    assert im["analyzed_at"] == "2026-12-09T15:00:00+09:00"
    assert d["exported_at"].startswith("2026-12-09T15:30:00")
    assert "16자리" in d["xlsx_digits"]


# ---------------------------------------------------------------------------
# QA 그림
# ---------------------------------------------------------------------------

def test_QA_그림을_다시_읽을_수_있고_뺀_물체를_N_뺌_으로_그린다(exported, scene, tmp_path):
    qa = read_image(path_of(exported, "QA/현미 600dpi_QA.jpg"))
    assert qa.shape[1] == 1600 and qa.shape[0] >= 1100 and qa.dtype == np.uint8
    # 같은 그림을 이 시험 안에서 따로 만들어(라벨에서 5·12 를 지우고 tag 를 붙임) 같은 JPEG 가 되는지 봅니다.
    res = scene["split"]
    lab = res["labels"].copy()
    items = []
    for k in USER_EXCLUDED:
        ys, xs = np.nonzero(res["labels"] == k)
        lab[lab == k] = 0
        items.append({"bbox": [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1),
                               int(ys.max() - ys.min() + 1)], "tag": "%d 뺌" % k})
    info = {}
    want = draw_qa(scene["rgb"], lab, flags=[o for o in res["objects"] if o["label"] not in USER_EXCLUDED],
                   excluded=res["excluded"] + items, banner=None, notice_area="below", info=info)
    tags = [t for t, _, kind in info["pills"] if kind == "tag"]
    assert tags == ["테두리", "테두리", "테두리", "5 뺌", "12 뺌"]
    p = str(tmp_path / "기대 QA.jpg")
    write_image(p, want)
    assert np.array_equal(read_image(p), qa)


def test_축척_없으면_QA_그림_아래에_주의_줄이_있다(scene, tmp_path):
    out = export_results([image_entry(scene["path"], scene["no_scale"])], str(tmp_path / "결과"), now=NOW)
    qa = read_image(os.path.join(out["folder"], "QA", "현미 600dpi_QA.jpg"))
    assert qa.shape[0] > 1100                      # 사진 아래 흰 여백(주의 줄)


# ---------------------------------------------------------------------------
# 다른 경우
# ---------------------------------------------------------------------------

def test_레시피_기본이면_36행(scene, tmp_path):
    out = export_results([image_entry(scene["path"], scene["default"], (), scene["scale"])], str(tmp_path / "결과"),
                         now=NOW)
    rows = read_sheet(os.path.join(out["folder"], "개체별_결과.xlsx"), "개체별 값")
    assert len(rows) - 1 == 36 and out["n_rows"] == 36
    assert [r[1] for r in rows[1:]] == list(range(1, 37))


def test_축척_없음이면_px_열이고_주의_글은_json_에만(scene, tmp_path):
    res = scene["no_scale"]
    assert [w["code"] for w in res["warnings"]] == ["no_scale"]
    out = export_results([image_entry(scene["path"], res)], str(tmp_path / "결과"), now=NOW)
    xlsx = os.path.join(out["folder"], "개체별_결과.xlsx")
    assert read_sheet(xlsx, "개체별 값")[0] == HEADER_PX + SG_HEADER_PX      # SG 3단계: 맨 끝에 SG 여섯 열
    summary = read_sheet(xlsx, "영상별 요약")[0]
    assert "평균_면적_px2(Area)" in summary and not any("_mm" in h for h in summary)
    with open(os.path.join(out["folder"], "개체별_결과.csv"), encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert rows[0] == HEADER_PX + SG_HEADER_PX
    assert [float(v) for v in rows[1][2:]] == expected_rows(res)[0][1:]
    # 주의·경고 글(message·banner·advice)은 엑셀·CSV 어디에도 없고 json 에만 있습니다(V-07).
    texts = [w[k] for w in res["warnings"] for k in ("message", "banner", "advice") if w[k]]
    cells = [str(v) for title in SHEETS for r in read_sheet(xlsx, title) for v in r if v is not None]
    with open(os.path.join(out["folder"], "개체별_결과.csv"), encoding="utf-8-sig") as f:
        csv_text = f.read()
    for t in texts:
        assert not any(t in c for c in cells), t
        assert t not in csv_text
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        d = json.load(f)
    assert d["images"][0]["warnings"] == [{"code": "no_scale", "message": res["warnings"][0]["message"]}]
    assert d["images"][0]["scale"] is None and d["images"][0]["mm_per_px"] is None
    c = {(r[0], r[1]): r[2] for r in read_sheet(xlsx, "분석 조건")[1:]}
    assert c[("현미 600dpi.png", "축척(mm/px)")] == "없음" and c[("현미 600dpi.png", "단위")] == "px"


def test_정의가_타원이면_타원_묶음이_먼저(scene, tmp_path):
    out = export_results([image_entry(scene["path"], scene["split"], (), scene["scale"])], str(tmp_path / "결과"),
                         definition="타원", now=NOW)
    header = read_sheet(os.path.join(out["folder"], "개체별_결과.xlsx"), "개체별 값")[0]
    # SG 3단계: SG 여섯 열은 기본 정의와 상관없이 맨 끝입니다
    assert header == HEADER_MM[:3] + HEADER_MM[6:9] + HEADER_MM[3:6] + HEADER_MM[9:] + SG_HEADER_MM
    with pytest.raises(ValueError):
        export_results([image_entry(scene["path"], scene["split"])], str(tmp_path / "결과"), definition="최대")


def test_여러_사진은_한_표에_사진_순서대로(scene, tmp_path):
    other = os.path.join(scene["base"], "둘째 폴더 (사본)")
    os.makedirs(other, exist_ok=True)
    p2 = os.path.join(other, "현미 둘째.png")
    shutil.copyfile(scene["path"], p2)
    entries = [image_entry(p2, scene["default"], (3,), dict(scene["scale"])),
               image_entry(scene["path"], scene["split"], USER_EXCLUDED, scene["scale"])]
    out = export_results(entries, str(tmp_path / "결과"), now=NOW)
    rows = read_sheet(os.path.join(out["folder"], "개체별_결과.xlsx"), "개체별 값")[1:]
    assert [r[0] for r in rows] == ["현미 둘째.png"] * 35 + ["현미 600dpi.png"] * 38
    summary = read_sheet(os.path.join(out["folder"], "개체별_결과.xlsx"), "영상별 요약")[1:]
    assert [(r[0], r[1]) for r in summary] == [("현미 둘째.png", 35), ("현미 600dpi.png", 38)]
    assert sorted(f for f in out["files"] if f.startswith("QA/")) == ["QA/현미 600dpi_QA.jpg", "QA/현미 둘째_QA.jpg"]


def test_수식처럼_보이는_이름도_글로_쓴다(scene, tmp_path):
    folder = tmp_path / "원본"
    folder.mkdir()
    p = str(folder / "=1+1.png")
    shutil.copyfile(scene["path"], p)
    out = export_results([image_entry(p, scene["default"])], str(tmp_path / "결과"), now=NOW)
    wb = load_workbook(os.path.join(out["folder"], "개체별_결과.xlsx"))
    cell = wb["개체별 값"]["A2"]
    assert cell.value == "=1+1.png" and cell.data_type == "s"


# ---------------------------------------------------------------------------
# 막는 경우(파일을 하나도 쓰지 않음)
# ---------------------------------------------------------------------------

def blocked(entries, out_root, code):
    before = os.listdir(out_root) if os.path.isdir(out_root) else None
    with pytest.raises(ExportError) as e:
        export_results(entries, out_root, now=NOW)
    err = e.value
    assert err.code == code
    for text in (err.message, err.advice):
        assert text and "!" not in text and text.endswith(("다.", "오."))
    after = os.listdir(out_root) if os.path.isdir(out_root) else None
    assert after == before                       # 결과 폴더를 만들지 않음
    return err


def test_mm_와_px_가_섞이면_막는다(scene, tmp_path):
    other = tmp_path / "다른 사진"
    other.mkdir()
    p2 = str(other / "현미_03.tif.png")
    shutil.copyfile(scene["path"], p2)
    err = blocked([image_entry(scene["path"], scene["split"], (), scene["scale"]), image_entry(p2, scene["no_scale"])],
                  str(tmp_path / "결과"), "unit_mixed")
    assert err.names == ["현미_03.tif.png"]
    assert err.message == "'현미_03.tif.png'에 축척이 없어 mm 표에 넣을 수 없습니다."
    assert err.advice == "이 사진의 축척을 정해 주십시오."


def test_다른_폴더에_같은_이름이면_막는다(scene, tmp_path):
    other = tmp_path / "다른 폴더"
    other.mkdir()
    p2 = str(other / "현미 600DPI.PNG")
    shutil.copyfile(scene["path"], p2)
    err = blocked([image_entry(scene["path"], scene["split"]), image_entry(p2, scene["split"])],
                  str(tmp_path / "결과"), "same_name")
    assert "한 폴더씩" in err.advice


def test_같은_사진이_두_번이면_막는다(scene, tmp_path):
    e = image_entry(scene["path"], scene["split"])
    blocked([e, dict(e)], str(tmp_path / "결과"), "duplicate_image")


def test_원본이_연_뒤에_바뀌면_막는다(scene, tmp_path):
    folder = tmp_path / "바뀐 원본"
    folder.mkdir()
    p = str(folder / "현미.png")
    shutil.copyfile(scene["path"], p)
    entry = image_entry(p, scene["split"])
    with open(p, "ab") as f:
        f.write(b"\0")
    err = blocked([entry], str(tmp_path / "결과"), "source_changed")
    assert err.message == "'현미.png' 파일이 연 뒤에 바뀌었습니다."
    os.remove(p)
    blocked([entry], str(tmp_path / "결과"), "source_missing")


def test_연_뒤에_바뀐_사진이_여럿이면_모두_모아_한_번에_알린다(scene, tmp_path):
    """검증 R1-06: 바뀐 사진을 처음 만난 한 장에서 멈추지 않습니다. names 에는 바뀐 사진이 입력 순서대로 모두 들어 있고
    바뀌지 않은 사진은 들어가지 않습니다. 글은 한 문장이고 사진 이름은 names 로만 알립니다(화면이 사진마다 버튼을 붙임)."""
    folder = tmp_path / "여러 장 (합성)"
    folder.mkdir()
    paths = []
    for name in ("가.png", "나.png", "다.png"):
        paths.append(str(folder / name))
        shutil.copyfile(scene["path"], paths[-1])
    entries = [image_entry(p, scene["split"]) for p in paths]
    for p in (paths[0], paths[2]):
        with open(p, "ab") as f:
            f.write(b"\0")
    out_root = str(tmp_path / "결과")
    steps = []
    with pytest.raises(ExportError) as caught:
        export_results(entries, out_root, now=NOW, progress=lambda done, total, text: steps.append(text))
    err = caught.value
    assert err.code == "source_changed" and err.names == ["가.png", "다.png"]
    assert err.message == "연 뒤에 바뀐 사진이 있습니다." and err.advice == "사진을 다시 열어 분석해 주십시오."
    assert not os.path.exists(out_root), "결과 폴더를 만들지 않습니다"
    # 세 장을 모두 확인한 뒤에 멈췄습니다(첫 장에서 멈추지 않음). 그 뒤의 단계는 시작하지 않았습니다.
    assert steps == ["'%s' 사진의 원본을 확인하고 있습니다" % name for name in ("가.png", "나.png", "다.png")]
    # 한 장만 바뀌었으면 글은 예전과 같습니다(그 사진의 이름을 글에 적음)
    one = blocked([entries[1], entries[2]], out_root, "source_changed")
    assert one.names == ["다.png"] and one.message == "'다.png' 파일이 연 뒤에 바뀌었습니다."
    assert one.advice == err.advice


def test_바뀐_사진과_없는_사진이_함께_있으면_먼저_만난_것부터_알린다(scene, tmp_path):
    """검증 R1-06: 바뀐 사진을 모으는 동안 다른 문제(파일이 없음)를 만나면 거기서 멈추고, 먼저 만난 바뀐 사진부터 알립니다.
    없는 사진을 먼저 만났으면 예전처럼 그것을 바로 알립니다."""
    folder = tmp_path / "여러 장 (합성)"
    folder.mkdir()
    paths = []
    for name in ("가.png", "나.png", "다.png"):
        paths.append(str(folder / name))
        shutil.copyfile(scene["path"], paths[-1])
    entries = [image_entry(p, scene["split"]) for p in paths]
    for p in (paths[0], paths[2]):
        with open(p, "ab") as f:
            f.write(b"\0")
    os.remove(paths[1])
    out_root = str(tmp_path / "결과")
    first = blocked(entries, out_root, "source_changed")
    assert first.names == ["가.png"] and first.message == "'가.png' 파일이 연 뒤에 바뀌었습니다."
    missing = blocked([entries[1], entries[0], entries[2]], out_root, "source_missing")
    assert missing.message == "'나.png' 파일을 찾지 못했습니다."


def test_결과_폴더가_원본_폴더_안이면_막는다(scene):
    before = snapshot(scene["src"])
    for root in (scene["src"], os.path.join(scene["src"], "results"), os.path.join(scene["src"], "a", "b")):
        blocked([image_entry(scene["path"], scene["split"])], root, "out_in_source")
    assert snapshot(scene["src"]) == before


def test_축척이_분석할_때와_다르면_막는다(scene, tmp_path):
    scale = dict(scene["scale"], mm_per_px=25.4 / 300)
    blocked([image_entry(scene["path"], scene["split"], (), scale)], str(tmp_path / "결과"), "scale_changed")


def test_사진이_없으면_막는다(tmp_path):
    blocked([], str(tmp_path / "결과"), "no_images")


def test_입력_구조가_틀리면_ValueError(scene, tmp_path):
    with pytest.raises(ValueError):
        export_results([{"path": scene["path"]}], str(tmp_path / "결과"))
    with pytest.raises(ValueError):
        export_results([image_entry(scene["path"], scene["split"], (41,))], str(tmp_path / "결과"))


def test_쓰다가_실패하면_이번에_만든_것만_지운다(scene, tmp_path, monkeypatch):
    def boom(path, rgb):
        raise OSError("디스크가 가득 찼습니다(시험)")
    monkeypatch.setattr(export, "write_image", boom)
    out_root = tmp_path / "결과"
    out_root.mkdir()
    (out_root / "예전 결과.txt").write_text("그대로", encoding="utf-8")
    with pytest.raises(ExportError) as e:
        export_results([image_entry(scene["path"], scene["split"])], str(out_root), now=NOW)
    assert e.value.code == "write_failed" and "디스크" in e.value.detail
    assert "QA/현미 600dpi_QA.jpg" in e.value.message
    assert os.listdir(str(out_root)) == ["예전 결과.txt"]


# ---------------------------------------------------------------------------
# 도우미
# ---------------------------------------------------------------------------

def test_QA_파일_이름_규칙은_Phase3_도구와_같다():
    tool = load_tool()
    cases = [
        ["a/낟알.png", "b/잎.tif"],
        ["a/낟알.png", "a/낟알.tif", "a/낟알.PNG"],
        ["x/현미 (1).jpg", "x/현미 (1).JPG", "x/현미 (1)_jpg.png"],
    ]
    for paths in cases:
        assert qa_file_names(paths) == tool.qa_file_names(paths)


def test_축척_없음_열_이름_함수():
    assert [c["name"] for c in sheet1_columns("px")] == HEADER_PX
    assert [c["name"] for c in sheet1_columns("mm")] == HEADER_MM
    # SG 3단계: sg=True(종자 레시피의 결과를 내보낼 때)이면 맨 끝에 SG 여섯 열
    assert [c["name"] for c in sheet1_columns("px", sg=True)] == HEADER_PX + SG_HEADER_PX
    assert [c["name"] for c in sheet1_columns("mm", sg=True)] == HEADER_MM + SG_HEADER_MM
    with pytest.raises(ValueError):
        sheet1_columns("cm")
