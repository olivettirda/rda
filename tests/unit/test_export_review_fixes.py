"""plantimg.export 독립 검증 지적의 수정(2026-12-09): V4-01, V4-07, V4-10, SEC-03, SEC-04, V-VAL-01, V-TQ-03.

- V4-01  'labels_loader' 를 주면 라벨을 사진마다 QA 그림을 그릴 때만 풀고, 결과 파일은 'labels' 를 준 것과 같습니다.
- V4-07  진행 글에 쌍점·마침표가 없고, 마지막 글은 '내보내기를 마쳤습니다' 입니다.
- V4-10  결과 폴더 만들기 규칙은 make_export_folder 한 곳이고, plantimg.app.paths 의 두 함수는 그것을 부릅니다.
- SEC-03 결과 폴더를 만들지 못하면 'folder_failed'(뜻밖의 오류가 아님).
- SEC-04 QA 그림을 그리려고 원본을 다시 읽다 실패하면 'source_unreadable', OpenCV 메모리 부족이면 MemoryError.
- V-VAL-01 '물체 번호' 열의 ImageJ 대응은 없음(ImageJ 'Label' 열은 영상 제목).
- V-TQ-03 released_kept·absorbed_objects 가 0 이 아닌 장면, 세 결과(분리 켬·레시피 기본·축척 없음)의 값 비교,
          요약 허용 상대 1e-15.

기대값의 출처
- 값: 이 시험 안에서 analyze_image 를 불러 얻은 행(다시 재지 않음). 평균·표준편차는 statistics.fmean·stdev(n−1).
- 겹고리 장면의 개수(풀어 줌 2, 남음 1, 흡수 2): 만든 구성으로 셉니다. 테두리 고리 A ⊃ 고리 B ⊃ 원 C 에서 A 는 B·C 를
  풀어 주고(2) C 는 B 에 흡수(1), 점이 든 고리 D 는 점 E 를 흡수(1). 남는 물체는 B, D 둘입니다.
"""

import csv
import datetime
import hashlib
import importlib.util
import json
import math
import os
import statistics

import numpy as np
import pytest
from openpyxl import load_workbook

import plantimg.export as export
from plantimg.api import analyze_image, read_image, write_image
from plantimg.export import (
    COLUMN_SPECS,
    LABEL_FORMULA,
    ExportError,
    export_folder_name,
    export_results,
    make_export_folder,
)
from plantimg.io import ImageReadError
from plantimg.scale import mm_per_px_from_dpi, read_resolution

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NOW = datetime.datetime(2026, 12, 9, 16, 0, 0)
# 시트 1 열의 값 출처(열 순서, Feret 기본): 엔진 행 키 또는 (분자, 분모)
SOURCE = ["Label", "Area", "Feret", "MinFeret", ("Feret", "MinFeret"), "Major", "Minor", "AR", "RectL", "RectW",
          ("RectL", "RectW"), "Perim.", "Circ.", "Solidity", "Round", "X", "Y"]
N_SUMMARY = 14                                  # 면적 ~ 둥글기(무게중심 제외)
# SG 3단계(2026-12-10, 사용자 결정 질문 B): 종자 레시피의 결과에는 SG 여섯 열이 표 맨 끝(무게중심Y 뒤)에 붙고, 영상별
# 요약에도 그 평균·표준편차가 맨 끝에 붙습니다. 값은 analyze_image 의 'sg_rows' 에서 같은 물체 번호의 행(이 키)입니다.
SG_SOURCE = ["SG_L", "SG_W", "SG_LWR", "SG_AS", "SG_PL", "SG_CS"]


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_for_export_review",
                                                  os.path.join(ROOT, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def entry(path, result, user_excluded=(), scale=None, **extra):
    e = {"path": path, "sha256": sha256(path), "result": result, "user_excluded": list(user_excluded),
         "scale": scale, "read_notes": [], "analyzed_at": "2026-12-09T16:00:00+09:00"}
    e.update(extra)
    return e


def expected_rows(result, excluded=()):
    sg = {x["label"]: x for x in result.get("sg_rows") or []}        # SG 3단계: 종자 레시피의 SG 값
    rows = []
    for r in result["rows"]:
        if r["Label"] in excluded:
            continue
        rows.append([r[s[0]] / r[s[1]] if isinstance(s, tuple) else r[s] for s in SOURCE]
                    + ([sg[r["Label"]][k] for k in SG_SOURCE] if sg else []))     # SG 3단계: 맨 끝 여섯 열
    return rows


def read_sheet(path, title):
    return [list(r) for r in load_workbook(path)[title].iter_rows(values_only=True)]


def ell(shape, cx, cy, a, b, deg=0.0):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x = xx + 0.5 - cx
    y = yy + 0.5 - cy
    t = math.radians(deg)
    u = x * math.cos(t) + y * math.sin(t)
    v = -x * math.sin(t) + y * math.cos(t)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    tool = load_tool()
    base = str(tmp_path_factory.mktemp("내보내기 검증 수정"))
    src = os.path.join(base, "시범 사진 (합성)")
    os.makedirs(src)
    path = os.path.join(src, "현미 600dpi.png")
    rgb0, _ = tool.make_seed_scan()
    write_image(path, rgb0)
    tool._add_png_dpi(path, 600)
    path2 = os.path.join(src, "현미 600dpi 둘째.png")
    write_image(path2, rgb0)
    tool._add_png_dpi(path2, 600)
    info = read_resolution(path)
    mm = mm_per_px_from_dpi(info["dpi"])
    rgb = read_image(path)
    results = {
        "split": analyze_image(rgb, auto=True, mm_per_px=mm, settings={"split": True}),
        "default": analyze_image(rgb, auto=True, mm_per_px=mm),
        "no_scale": analyze_image(rgb, auto=True, mm_per_px=None, settings={"split": True}),
    }
    assert [len(results[k]["rows"]) for k in ("split", "default", "no_scale")] == [40, 36, 40]
    scale = {"mm_per_px": mm, "method": "dpi", "source": info["source"], "dpi": info["dpi"], "raw": info["raw"],
             "raw_unit": info["raw_unit"]}
    return {"base": base, "src": src, "path": path, "path2": path2, "rgb": rgb, "mm": mm, "scale": scale,
            "results": results}


# ---------------------------------------------------------------------------
# V-TQ-03: 세 결과의 값 비교, 요약 허용 상대 1e-15
# ---------------------------------------------------------------------------

CASES = [("split", (5, 12), True), ("default", (), True), ("default", (1, 36), True), ("no_scale", (3,), False),
         ("no_scale", (), False)]


@pytest.mark.parametrize("key, excluded, with_scale", CASES)
def test_세_결과_모두_CSV_는_완전히_같고_xlsx_와_요약은_상대_1e_15(scene, tmp_path, key, excluded, with_scale):
    res = scene["results"][key]
    out = export_results([entry(scene["path"], res, excluded, scene["scale"] if with_scale else None)],
                         str(tmp_path / "결과"), now=NOW)
    want = expected_rows(res, excluded)
    assert out["n_rows"] == len(want) == len(res["rows"]) - len(excluded)
    with open(os.path.join(out["folder"], "개체별_결과.csv"), encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))[1:]
    assert len(rows) == len(want)
    for got, exp in zip(rows, want):
        assert got[0] == "현미 600dpi.png" and int(got[1]) == exp[0]
        assert [float(v) for v in got[2:]] == exp[1:]
    xlsx = os.path.join(out["folder"], "개체별_결과.xlsx")
    sheet = read_sheet(xlsx, "개체별 값")[1:]
    worst = 0.0
    for got, exp in zip(sheet, want):
        assert got[1] == exp[0]
        for g, e in zip(got[2:], exp[1:]):
            rel = abs(g - e) / abs(e)
            worst = max(worst, rel)
            assert rel <= 1e-15, (g, e)
    summary = read_sheet(xlsx, "영상별 요약")[1]
    assert summary[:2] == ["현미 600dpi.png", len(want)]
    worst_sum = 0.0
    for j in range(N_SUMMARY):
        vals = [r[1 + j] for r in want]
        mean, sd = statistics.fmean(vals), statistics.stdev(vals)
        for got, exp in ((summary[2 + 2 * j], mean), (summary[3 + 2 * j], sd)):
            rel = abs(got - exp) / abs(exp)
            worst_sum = max(worst_sum, rel)
            assert rel <= 1e-15, (j, got, exp)
    # SG 3단계: SG 여섯 열(want 행의 자리 17부터. 0부터 셈)의 평균·표준편차는 요약 맨 끝입니다
    for k in range(len(SG_SOURCE)):
        vals = [r[17 + k] for r in want]
        mean, sd = statistics.fmean(vals), statistics.stdev(vals)
        j = N_SUMMARY + k
        for got, exp in ((summary[2 + 2 * j], mean), (summary[3 + 2 * j], sd)):
            rel = abs(got - exp) / abs(exp)
            worst_sum = max(worst_sum, rel)
            assert rel <= 1e-15, (j, got, exp)
    assert len(summary) == 2 + 2 * (N_SUMMARY + len(SG_SOURCE))
    print("\n%s 뺌 %s: xlsx 최대 상대 차이 %.3g, 요약 최대 상대 차이 %.3g" % (key, list(excluded), worst, worst_sum))


# ---------------------------------------------------------------------------
# V-TQ-03: released_kept·absorbed_objects 가 0 이 아닌 장면
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def nested(tmp_path_factory):
    shape = (260, 420)
    a = ell(shape, 70, 130, 85, 80) & ~ell(shape, 70, 130, 60, 60)        # 왼쪽 변에 닿는 테두리 고리
    b = ell(shape, 80, 130, 45, 45) & ~ell(shape, 80, 130, 33, 33)
    c = ell(shape, 80, 130, 12, 12)
    d = ell(shape, 300, 130, 50, 50) & ~ell(shape, 300, 130, 35, 35)
    e = ell(shape, 300, 130, 8, 8)
    assert a[:, 0].any() and not (b | c | d | e)[:, 0].any()
    rgb = np.full(shape + (3,), 10, np.uint8)
    rgb[a | b | c | d | e] = 200
    src = tmp_path_factory.mktemp("겹고리 (원본)")
    p = str(src / "고리.png")
    write_image(p, rgb)
    res = analyze_image(read_image(p), auto={"method": "manual", "value": 10.0})
    return {"path": p, "result": res}


def test_풀려서_남은_수와_흡수한_수를_json_과_분석_조건_시트에_적는다(nested, tmp_path):
    c = nested["result"]["counts"]
    assert (c["released_from_edge"], c["released_kept"], c["absorbed_objects"]) == (2, 1, 2)
    assert len(nested["result"]["rows"]) == 2
    out = export_results([entry(nested["path"], nested["result"])], str(tmp_path / "결과"), now=NOW)
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        im = json.load(f)["images"][0]
    # released_from_edge(2)가 아니라 released_kept(1)를 적습니다(결정 P4-11)
    assert im["released_kept"] == 1 and im["absorbed_objects"] == 2
    assert im["counts"]["released_from_edge"] == 2 and im["counts"]["released_kept"] == 1
    rows = {(r[0], r[1]): r[2] for r in read_sheet(os.path.join(out["folder"], "개체별_결과.xlsx"), "분석 조건")[1:]}
    assert rows[("고리.png", "테두리 물체의 구멍 안에서 풀려 따로 센 물체 수")] == 1
    assert rows[("고리.png", "구멍 안 물체를 바깥 물체에 넣은 수")] == 2
    assert out["n_rows"] == 2


# ---------------------------------------------------------------------------
# V-VAL-01: '물체 번호' 열의 ImageJ 대응
# ---------------------------------------------------------------------------

def test_물체_번호_열은_ImageJ_Label_열이_아니다(scene, tmp_path):
    spec = next(s for s in COLUMN_SPECS if s["id"] == "Label")
    assert spec["imagej"] is None and spec["key"] == "Label"
    out = export_results([entry(scene["path"], scene["results"]["split"], (), scene["scale"])],
                         str(tmp_path / "결과"), now=NOW)
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        cols = json.load(f)["columns"]
    assert cols[1]["name"] == "물체 번호" and cols[1]["imagej"] is None and cols[1]["formula"] == LABEL_FORMULA
    assert "영상 제목" in LABEL_FORMULA and "행 번호" in LABEL_FORMULA
    rows = {(r[0], r[1]): r[2] for r in read_sheet(os.path.join(out["folder"], "개체별_결과.xlsx"), "분석 조건")[1:]}
    assert rows[("(공통)", "열 정의: 물체 번호")] == LABEL_FORMULA
    # 다른 ImageJ 열의 대응은 그대로입니다
    assert cols[2]["imagej"] == "Area" and cols[3]["imagej"] == "Feret"


# ---------------------------------------------------------------------------
# V4-01: labels_loader
# ---------------------------------------------------------------------------

def loader_entries(scene, calls):
    res1, res2 = scene["results"]["split"], scene["results"]["default"]
    out = []
    for path, res, ex in ((scene["path"], res1, (5, 12)), (scene["path2"], res2, (3,))):
        labels = res["labels"]
        result = {k: v for k, v in res.items() if k != "labels"}

        def load(labels=labels, name=os.path.basename(path)):
            calls.append(name)
            return labels.copy()

        out.append(entry(path, result, ex, scene["scale"], labels_loader=load, labels_shape=labels.shape))
    return out


def test_labels_loader_는_QA_그림을_그릴_때_사진마다_한_번만_부른다(scene, tmp_path):
    calls = []
    events = []
    images = loader_entries(scene, calls)

    def progress(done, total, text):
        events.append((text, list(calls)))

    out = export_results(images, str(tmp_path / "결과 (불러오기)"), now=NOW, progress=progress)
    assert calls == ["현미 600dpi.png", "현미 600dpi 둘째.png"]
    # 첫 QA 그림 글 전에는 라벨을 하나도 풀지 않았고, 둘째 QA 그림 글 때는 첫 사진 것만 풀었습니다
    qa_events = [(t, c) for t, c in events if "QA 그림" in t]
    assert [c for _, c in qa_events] == [[], ["현미 600dpi.png"]]
    before = [c for t, c in events if "원본을 확인" in t or "파일을 쓰고" in t and "json" not in t]
    assert all(c == [] for c in before)
    # 'labels' 를 준 내보내기와 결과 파일이 같습니다
    plain = [entry(scene["path"], scene["results"]["split"], (5, 12), scene["scale"]),
             entry(scene["path2"], scene["results"]["default"], (3,), scene["scale"])]
    ref = export_results(plain, str(tmp_path / "결과 (라벨)"), now=NOW)
    for rel in ("개체별_결과.csv", "QA/현미 600dpi_QA.jpg", "QA/현미 600dpi 둘째_QA.jpg"):
        with open(os.path.join(out["folder"], *rel.split("/")), "rb") as f1, \
                open(os.path.join(ref["folder"], *rel.split("/")), "rb") as f2:
            assert f1.read() == f2.read(), rel
    for title in ("개체별 값", "영상별 요약"):
        assert (read_sheet(os.path.join(out["folder"], "개체별_결과.xlsx"), title)
                == read_sheet(os.path.join(ref["folder"], "개체별_결과.xlsx"), title))


def test_labels_loader_입력_확인(scene, tmp_path):
    res = {k: v for k, v in scene["results"]["split"].items() if k != "labels"}
    shape = scene["results"]["split"]["labels"].shape
    with pytest.raises(ValueError, match="labels_shape"):
        export_results([entry(scene["path"], res, labels_loader=lambda: None)], str(tmp_path / "결과"), now=NOW)
    with pytest.raises(ValueError, match="함수"):
        export_results([entry(scene["path"], res, labels_loader=3, labels_shape=shape)], str(tmp_path / "결과"),
                       now=NOW)
    with pytest.raises(ValueError, match="labels"):
        export_results([entry(scene["path"], res)], str(tmp_path / "결과"), now=NOW)
    # 불러온 라벨의 모양이 다르면 ValueError 이고, 이번에 만든 폴더는 남기지 않습니다
    out_root = tmp_path / "결과 (모양)"
    bad = entry(scene["path"], res, labels_loader=lambda: np.zeros((3, 3), np.int32), labels_shape=shape)
    with pytest.raises(ValueError, match="모양"):
        export_results([bad], str(out_root), now=NOW)
    assert os.listdir(str(out_root)) == []


# ---------------------------------------------------------------------------
# V4-07: 진행 글
# ---------------------------------------------------------------------------

def test_진행_글에는_쌍점과_마침표가_없고_마지막은_마쳤습니다(scene, tmp_path):
    steps = []
    export_results([entry(scene["path"], scene["results"]["split"], (), scene["scale"])], str(tmp_path / "결과"),
                   now=NOW, progress=lambda done, total, text: steps.append((done, total, text)))
    total = steps[0][1]
    assert total == 6 and [s[0] for s in steps] == list(range(total + 1))
    texts = [s[2] for s in steps]
    assert texts == ["'현미 600dpi.png' 사진의 원본을 확인하고 있습니다",
                     "'개체별_결과.xlsx' 파일을 쓰고 있습니다",
                     "'개체별_결과_서식.xlsx' 파일을 쓰고 있습니다",
                     "'개체별_결과.csv' 파일을 쓰고 있습니다",
                     "'현미 600dpi.png' 사진의 QA 그림을 그리고 있습니다",
                     "'분석조건.json' 파일을 쓰고 있습니다",
                     "내보내기를 마쳤습니다"]
    for t in texts:
        assert ":" not in t and not t.endswith(".") and "!" not in t


# ---------------------------------------------------------------------------
# V4-10: 결과 폴더 만들기 규칙 한 곳
# ---------------------------------------------------------------------------

def test_결과_폴더_만들기는_make_export_folder_한_곳(tmp_path, monkeypatch):
    from plantimg.app import paths as P
    root = tmp_path / "결과"
    a, an = make_export_folder(str(root), "종자 형태", NOW)
    b, bn = P.make_result_folder(str(root), "종자 형태", NOW)
    assert an == export_folder_name("종자 형태", NOW) == "20261209_160000_종자_형태"
    assert bn == an + "_2" and os.path.isdir(a) and os.path.isdir(b)
    assert P.result_folder_name("종자 형태", NOW) == an
    # paths 쪽 함수는 export 의 규칙을 부릅니다(규칙을 바꾸면 둘이 함께 바뀜)
    monkeypatch.setattr(export, "export_folder_name", lambda name, now: "바뀐_규칙")
    assert P.result_folder_name("종자 형태", NOW) == "바뀐_규칙"
    assert P.make_result_folder(str(root), "종자 형태", NOW)[1] == "바뀐_규칙"


# ---------------------------------------------------------------------------
# SEC-03: 결과 폴더를 만들지 못함
# ---------------------------------------------------------------------------

def test_결과_폴더를_만들지_못하면_folder_failed(scene, tmp_path):
    blocker = tmp_path / "보통 파일"
    blocker.write_text("폴더가 아닙니다", encoding="utf-8")
    out_root = str(blocker / "results")
    with pytest.raises(ExportError) as e:
        export_results([entry(scene["path"], scene["results"]["split"])], out_root, now=NOW)
    err = e.value
    assert err.code == "folder_failed"
    assert err.message == "결과 폴더를 만들지 못했습니다."
    assert err.advice == "'%s'에 쓸 수 있는지와 디스크에 빈 곳이 있는지 확인해 주십시오." % os.path.abspath(out_root)
    assert err.detail and "!" not in err.message + err.advice


# ---------------------------------------------------------------------------
# SEC-04: QA 그림을 그리려고 원본을 다시 읽다 실패
# ---------------------------------------------------------------------------

def test_QA_그림용_원본을_읽지_못하면_source_unreadable_이고_폴더를_지운다(scene, tmp_path, monkeypatch):
    def broken(path):
        raise ImageReadError("영상을 풀지 못했습니다. 파일이 깨졌거나 지원하지 않는 저장 방식입니다: %s" % path)

    monkeypatch.setattr(export, "read_image", broken)
    out_root = tmp_path / "결과"
    with pytest.raises(ExportError) as e:
        export_results([entry(scene["path"], scene["results"]["split"])], str(out_root), now=NOW)
    assert e.value.code == "source_unreadable" and e.value.names == ["현미 600dpi.png"]
    assert e.value.message == "'현미 600dpi.png' 파일을 읽지 못했습니다."
    assert os.listdir(str(out_root)) == []


def test_OpenCV_메모리_부족이면_MemoryError_이고_폴더를_지운다(scene, tmp_path, monkeypatch):
    def oom(path):
        raise ImageReadError("영상을 풀지 못했습니다. 파일이 깨졌거나 지원하지 않는 저장 방식입니다: %s "
                             "(OpenCV(5.1.0) error: (-4:Insufficient memory) Failed to allocate 63360000 bytes)" % path)

    monkeypatch.setattr(export, "read_image", oom)
    out_root = tmp_path / "결과"
    with pytest.raises(MemoryError):
        export_results([entry(scene["path"], scene["results"]["split"])], str(out_root), now=NOW)
    assert os.listdir(str(out_root)) == []
