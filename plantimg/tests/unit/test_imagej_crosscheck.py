"""tools/imagej_crosscheck.py(ImageJ 대조 도구, docs/PROMPTS.md Phase 9 의 1·2)의 시험입니다.

'ImageJ 꼴 CSV' 는 tests/crosscheck/ij_port_reference.py 로 만듭니다. 그 파일은 ImageJ 1.54p 의 Analyze Particles 를
plantimg 코드를 보지 않고 자바 소스 그대로 옮긴 두 번째 이식본이고(tests/crosscheck/README.md), 실제 ImageJ 결과와도
맞춰 본 것입니다. (설명서가 말한 tools/reference/reference_impl.py 는 이 저장소에 없어 이 이식본을 씁니다.)
이식본의 값은 전체 자릿수(repr)로 적으므로, 같은 마스크면 도구의 차이가 0 이어야 합니다.

합성 사진: 어두운 바탕에 밝은 타원(경계에 섞인 색 없음). 그래서 이 프로그램이 찾는 물체 픽셀이 그린 마스크와 같습니다.
사진은 시험 임시 폴더에 쓰고, 결과는 그 밖의 임시 폴더에 씁니다.
"""

import csv
import hashlib
import importlib.util
import json
import math
import os
import sys

import cv2
import numpy as np
import pytest

from plantimg.api import read_image, write_image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOL = os.path.join(ROOT, "tools", "imagej_crosscheck.py")
PORT = os.path.join(ROOT, "tests", "crosscheck", "ij_port_reference.py")

BACKGROUND = (20, 22, 30)
GRAIN = (205, 185, 120)
H, W = 240, 320
# (중심 x, 중심 y, 반장축, 반단축, 각도): 테두리에 닿지 않는 낟알 여섯
ELLIPSES = [(60, 50, 28, 12, 20), (150, 60, 30, 10, -35), (250, 55, 25, 14, 80),
            (70, 150, 22, 22, 0), (160, 170, 35, 12, 110), (260, 170, 26, 9, 150)]
EDGE = (318, 120, 15, 8, 0)          # 오른쪽 테두리에 닿는 물체(종자 레시피는 뺌, ImageJ 는 Exclude on edges 끔으로 셈)
DPI = 600.0


def _load(path, name):
    if not os.path.isfile(path):
        pytest.fail("%s 가 없습니다." % os.path.relpath(path, ROOT))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def tool():
    return _load(TOOL, "plantimg_tool_imagej_crosscheck")


@pytest.fixture(scope="module")
def port():
    return _load(PORT, "plantimg_test_ij_port_reference")


def _mask(ellipses, ring=None):
    m = np.zeros((H, W), np.uint8)
    for x, y, a, b, ang in ellipses:
        cv2.ellipse(m, (x, y), (a, b), ang, 0, 360, 255, -1)
    if ring is not None:
        x, y, r_out, r_in = ring
        cv2.circle(m, (x, y), r_out, 255, -1)
        cv2.circle(m, (x, y), r_in, 0, -1)
    return m > 0


def _photo(folder, mask, name="합성 낟알 (1).png"):
    rgb = np.empty((H, W, 3), np.uint8)
    rgb[:] = BACKGROUND
    rgb[mask] = GRAIN
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    write_image(path, rgb)
    return path


def _ij_csv(port, path, mask, pixel_size=1.0, delimiter=",", index=True, keys=None, extra=None, edit=None):
    """이식본 값으로 ImageJ Results 꼴 파일을 씁니다. 돌려주는 값: 이식본의 행 목록."""
    rows = port.analyze_particles(mask, pixel_size=pixel_size)
    keys = list(keys or port.IJ_KEYS)
    header = ([" "] if index else []) + keys + list(extra or [])
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=delimiter, lineterminator="\n")
        w.writerow(header)
        for k, r in enumerate(rows, start=1):
            r = dict(r)
            if edit is not None:
                edit(k, r)
            line = ([k] if index else []) + [repr(r[c]) for c in keys]
            line += ["라벨%d" % k for _ in (extra or [])]
            w.writerow(line)
    return rows


def _run(tool, photo, csv_path, out, *more):
    code = tool.main([photo, csv_path, "--out", out] + list(more))
    folders = sorted(os.listdir(out)) if os.path.isdir(out) else []
    return code, [os.path.join(out, f) for f in folders]


def _record(folder):
    with open(os.path.join(folder, "대조조건.json"), encoding="utf-8") as f:
        return json.load(f)


def _item_csv(folder):
    path = os.path.join(folder, "항목별_차이.csv")
    with open(path, "rb") as f:
        assert f.read(3) == b"\xef\xbb\xbf", "항목별_차이.csv 는 utf-8-sig 여야 합니다."
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


def _assert_zero(stats, n, scale_hint=1.0):
    for s in stats:
        assert s["n"] == n, s
        tol = 1e-9 * max(1.0, abs(s["mean_imagej"]))
        assert abs(s["mean_diff"]) <= tol, s
        assert s["max_abs_diff"] <= tol, s
        assert s["sd_diff"] is not None and s["sd_diff"] <= tol, s
        if s["r"] is not None:
            assert s["r"] > 1 - 1e-9, s


# ---------------------------------------------------------------------------
# 합성 사진 + 이식본 CSV → 차이 0
# ---------------------------------------------------------------------------

def test_합성_종자_px_차이0_과_결과_폴더(tool, port, tmp_path):
    mask = _mask(ELLIPSES + [EDGE])
    photo = _photo(str(tmp_path / "사진 (원본)"), mask)
    csv_path = str(tmp_path / "Results.csv")
    ij_rows = _ij_csv(port, csv_path, mask)
    assert len(ij_rows) == 7
    before = {n: hashlib.sha256(open(os.path.join(os.path.dirname(photo), n), "rb").read()).hexdigest()
              for n in os.listdir(os.path.dirname(photo))}

    code, folders = _run(tool, photo, csv_path, str(tmp_path / "결과"), "--recipe", "종자 형태")
    assert code == tool.EXIT_OK
    assert len(folders) == 1 and "_ImageJ대조_합성_낟알_(1)" in os.path.basename(folders[0])
    folder = folders[0]
    rec = _record(folder)
    assert rec["counts"] == {"ours": 6, "imagej": 7, "pairs": 6, "only_ours": 0, "only_imagej": 1}
    # 테두리 물체가 ImageJ 의 몇 번째 행인지는 이식본의 순서로 찾습니다(무게중심 x 가 가장 큰 것)
    edge_row = 1 + max(range(7), key=lambda k: ij_rows[k]["X"])
    assert rec["only_imagej"] == [edge_row]
    rows_left = [k for k in range(1, 8) if k != edge_row]
    assert [p["imagej_row"] for p in rec["pairs"]] == rows_left
    assert [p["label"] for p in rec["pairs"]] == [1, 2, 3, 4, 5, 6]
    assert all(p["distance_px"] < 1e-9 for p in rec["pairs"])
    assert [s["item"] for s in rec["items"]] == list(tool.ITEMS)
    _assert_zero(rec["items"], 6)
    assert rec["scale"]["unit"] == "px" and rec["scale"]["mm_per_px"] is None

    # 항목별_차이.csv: 머리글, 항목마다 한 줄, json 과 같은 값
    table = _item_csv(folder)
    assert table[0] == tool.ITEM_CSV_HEADER
    assert [r[0] for r in table[1:]] == list(tool.ITEMS)
    by_item = {s["item"]: s for s in rec["items"]}
    for r in table[1:]:
        s = by_item[r[0]]
        assert int(r[3]) == s["n"] == 6
        assert float(r[6]) == s["mean_diff"]
        assert float(r[7]) == s["sd_diff"]
    area = table[1 + list(tool.ITEMS).index("Area")]
    assert area[2] == "px2"

    # 짝_목록.csv: 짝 여섯 + ImageJ 에만 하나
    with open(os.path.join(folder, "짝_목록.csv"), encoding="utf-8-sig", newline="") as f:
        pairs = list(csv.DictReader(f))
    assert [p["상태"] for p in pairs] == ["짝"] * 6 + ["ImageJ 에만"]
    assert pairs[-1]["ImageJ 행"] == str(edge_row)
    assert all(float(p["Area_차이"]) == 0.0 for p in pairs[:6])

    # 그림: 차이 큰 짝 다섯, ImageJ 에만 하나. 읽을 수 있는 그림이고 긴 변이 CROP_MIN_SIDE 이상
    figs = sorted(os.listdir(os.path.join(folder, "그림")))
    assert len([f for f in figs if f.startswith("차이_")]) == 5
    assert figs.count("ImageJ에만_1_행%d.png" % edge_row) == 1
    for name in figs:
        img = read_image(os.path.join(folder, "그림", name))
        assert img.ndim == 3 and max(img.shape[:2]) >= tool.CROP_MIN_SIDE
    md = open(os.path.join(folder, "항목별_차이.md"), encoding="utf-8").read()
    assert "| 짝 | 6 |" in md and "| ImageJ 에만 | 1 |" in md
    assert "모든 짝의 상대 차이가 0 입니다" in md
    # 사진 폴더는 그대로(읽기만 함)
    after = {n: hashlib.sha256(open(os.path.join(os.path.dirname(photo), n), "rb").read()).hexdigest()
             for n in os.listdir(os.path.dirname(photo))}
    assert after == before


@pytest.mark.parametrize("scale_args", [["--dpi", "600"], ["--mm-per-px", repr(25.4 / DPI)]])
def test_합성_종자_mm_차이0(tool, port, tmp_path, scale_args):
    mask = _mask(ELLIPSES + [EDGE])
    photo = _photo(str(tmp_path / "사진"), mask)
    csv_path = str(tmp_path / "Results.csv")
    _ij_csv(port, csv_path, mask, pixel_size=25.4 / DPI)
    code, folders = _run(tool, photo, csv_path, str(tmp_path / "결과"), "--recipe", "seed_shape", *scale_args)
    assert code == tool.EXIT_OK
    rec = _record(folders[0])
    assert rec["counts"]["pairs"] == 6 and rec["counts"]["only_imagej"] == 1
    assert rec["scale"]["unit"] == "mm" and abs(rec["scale"]["mm_per_px"] - 25.4 / DPI) < 1e-15
    _assert_zero(rec["items"], 6)
    table = _item_csv(folders[0])
    units = {r[0]: r[2] for r in table[1:]}
    assert units["Area"] == "mm2" and units["Feret"] == "mm" and units["FeretX"] == "px" and units["AR"] == ""


def test_잎_레시피_고리와_테두리_물체도_짝(tool, port, tmp_path):
    """잎 레시피는 구멍 메우기·가장자리 제외가 꺼져 있어 이식본(Include holes 끔, Exclude on edges 끔)과 같은 물체를 셉니다."""
    mask = _mask(ELLIPSES[:4] + [EDGE], ring=(200, 170, 40, 22))
    photo = _photo(str(tmp_path / "사진"), mask, "잎 고리.png")
    csv_path = str(tmp_path / "Results.csv")
    ij_rows = _ij_csv(port, csv_path, mask)
    code, folders = _run(tool, photo, csv_path, str(tmp_path / "결과"), "--recipe", "leaf_shape")
    assert code == tool.EXIT_OK
    rec = _record(folders[0])
    n = len(ij_rows)
    assert n == 6
    assert rec["counts"] == {"ours": n, "imagej": n, "pairs": n, "only_ours": 0, "only_imagej": 0}
    assert [p["imagej_row"] for p in rec["pairs"]] == list(range(1, n + 1))
    _assert_zero(rec["items"], n)


def test_표본색_내_레시피도_차이0(tool, port, tmp_path):
    """표본색을 찍어 저장한 내 레시피 .json 으로 분석해도 같은 마스크라 차이가 0 입니다."""
    mask = _mask(ELLIPSES + [EDGE])
    photo = _photo(str(tmp_path / "사진"), mask)
    csv_path = str(tmp_path / "Results.csv")
    _ij_csv(port, csv_path, mask)
    recipe = json.load(open(os.path.join(ROOT, "plantimg", "recipes", "seed_color.json"), encoding="utf-8"))
    recipe["name"] = "시험 표본색"
    point = {"x": 1, "y": 1, "image": "합성 낟알 (1).png"}
    recipe["categories"] = [dict(c) for c in recipe["categories"]]
    recipe["categories"][0]["points"] = [dict(point, rgb=list(BACKGROUND))]
    recipe["categories"][1]["points"] = [dict(point, rgb=list(GRAIN))]
    recipe["categories"][2]["points"] = [dict(point, rgb=[250, 250, 250])]
    path = str(tmp_path / "내 레시피" / "시험 표본색.json")
    os.makedirs(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(recipe, f, ensure_ascii=False)
    code, folders = _run(tool, photo, csv_path, str(tmp_path / "결과"), "--recipe", path)
    assert code == tool.EXIT_OK
    rec = _record(folders[0])
    assert rec["recipe"]["name"] == "시험 표본색"
    assert rec["counts"]["pairs"] == 6
    _assert_zero(rec["items"], 6)


def test_값이_다른_짝이_1위이고_통계가_맞음(tool, port, tmp_path):
    """ImageJ 쪽 한 물체의 Area 를 10 % 키워 적으면 그 짝이 1위(Area, 상대 차이 1/11)이고 Area 통계가 손 계산과 같습니다."""
    mask = _mask(ELLIPSES)
    photo = _photo(str(tmp_path / "사진"), mask)
    csv_path = str(tmp_path / "Results.csv")
    target = 3

    def edit(k, r):
        if k == target:
            r["Area"] = r["Area"] * 1.1

    rows = _ij_csv(port, csv_path, mask, edit=edit)
    code, folders = _run(tool, photo, csv_path, str(tmp_path / "결과"), "--recipe", "seed_shape")
    assert code == tool.EXIT_OK
    rec = _record(folders[0])
    worst = rec["worst"][0]
    assert (worst["rank"], worst["label"], worst["row"], worst["item"]) == (1, target, target, "Area")
    assert abs(worst["score"] - (0.1 / 1.1)) < 1e-12
    assert all(w["score"] == 0 for w in rec["worst"][1:])
    diffs = np.zeros(6)
    diffs[target - 1] = rows[target - 1]["Area"] - rows[target - 1]["Area"] * 1.1
    area = {s["item"]: s for s in rec["items"]}["Area"]
    assert abs(area["mean_diff"] - diffs.mean()) < 1e-9
    assert abs(area["sd_diff"] - diffs.std(ddof=1)) < 1e-9
    assert abs(area["max_abs_diff"] - abs(diffs).max()) < 1e-9
    ours = np.array([r["Area"] for r in rows])
    theirs = ours.copy()
    theirs[target - 1] *= 1.1
    assert abs(area["r"] - np.corrcoef(ours, theirs)[0, 1]) < 1e-12
    others = [s for s in rec["items"] if s["item"] != "Area"]
    _assert_zero(others, 6)
    figs = os.listdir(os.path.join(folders[0], "그림"))
    assert "차이_1위_이프로그램%d_ImageJ%d.png" % (target, target) in figs


# ---------------------------------------------------------------------------
# 짝짓기·각도·CSV 꼴(함수 단위)
# ---------------------------------------------------------------------------

def test_짝짓기_일대일_가까운_것부터(tool):
    pairs, only_a, only_b = tool.pair_objects([(0, 0), (10, 0)], [(0.5, 0), (9, 0), (100, 100)], [2, 2])
    assert pairs == [(0, 0, 0.5), (1, 1, 1.0)] and only_a == [] and only_b == [2]
    # 한 ImageJ 물체를 두 물체가 다투면 더 가까운 쪽이 가짐
    pairs, only_a, only_b = tool.pair_objects([(0, 0), (1, 0)], [(0.6, 0)], [2, 2])
    assert [(i, j) for i, j, _d in pairs] == [(1, 0)] and only_a == [0] and only_b == []
    # 거리가 같으면 이 프로그램 번호가 앞인 쪽
    pairs, only_a, _ = tool.pair_objects([(0, 0), (2, 0)], [(1, 0)], [2, 2])
    assert [(i, j) for i, j, _d in pairs] == [(0, 0)] and only_a == [1]
    # 상한 밖은 짝이 아님(상한은 이 프로그램 물체마다)
    pairs, only_a, only_b = tool.pair_objects([(0, 0), (50, 0)], [(3, 0), (53, 0)], [2, 4])
    assert [(i, j) for i, j, _d in pairs] == [(1, 1)] and only_a == [0] and only_b == [0]
    # 빈 목록
    assert tool.pair_objects([], [(1, 1)], []) == ([], [], [0])


def test_각도는_180도_주기로_견줌(tool):
    ours = [{"Angle": 0.5, "FeretAngle": 179.0}, {"Angle": 90.0, "FeretAngle": 45.0}]
    ij = [{"Angle": 179.5, "FeretAngle": 1.0}, {"Angle": 90.0, "FeretAngle": 45.0}]
    stats = {s["item"]: s for s in tool.compare_items([(0, 0, 0.0), (1, 1, 0.0)], ours, ij, ["Angle", "FeretAngle"])}
    assert abs(stats["Angle"]["max_abs_diff"] - 1.0) < 1e-12 and abs(stats["Angle"]["mean_diff"] - 0.5) < 1e-12
    assert abs(stats["FeretAngle"]["mean_diff"] - (-1.0)) < 1e-12


def test_짝이_하나면_표준편차와_상관계수는_빈칸(tool):
    stats = tool.compare_items([(0, 0, 0.0)], [{"Area": 10.0}], [{"Area": 9.0}], ["Area"])
    assert stats[0]["n"] == 1 and stats[0]["mean_diff"] == 1.0
    assert stats[0]["sd_diff"] is None and stats[0]["r"] is None


def test_ImageJ_파일_꼴(tool, tmp_path):
    # 탭 구분(.xls), 번호 열, Label 글 열, XM·YM 만 있는 파일
    p = tmp_path / "Results.xls"
    p.write_text(" \tLabel\tArea\tXM\tYM\n1\t낟알.png\t100\t10.5\t20.5\n2\t낟알.png\tNaN\t30\t40\n", encoding="utf-8")
    t = tool.read_imagej_csv(str(p))
    assert t["columns"] == ["Label", "Area", "XM", "YM"] and t["center"] == ("XM", "YM")
    assert [r["row"] for r in t["rows"]] == [1, 2] and t["rows"][0]["Label"] == "낟알.png"
    assert t["rows"][0]["Area"] == 100.0 and math.isnan(t["rows"][1]["Area"])
    # 번호 열 없는 쉼표 파일(BOM, CRLF), X·Y 가 있으면 X·Y 로 짝지음
    p = tmp_path / "r.csv"
    p.write_bytes("\ufeffArea,X,Y,XM,YM\r\n5,1,2,1,2\r\n6,3,4,3,4\r\n".encode("utf-8"))
    t = tool.read_imagej_csv(str(p))
    assert t["center"] == ("X", "Y") and [r["row"] for r in t["rows"]] == [1, 2]
    # 수가 아닌 값, 무게중심 열 없음, 빈 파일, 없는 파일
    for text in ("Area,X,Y\n1,가,2\n", "Area,Perim.\n1,2\n", "", None):
        q = tmp_path / "bad.csv"
        if q.exists():
            q.unlink()
        if text is not None:
            q.write_text(text, encoding="utf-8")
        with pytest.raises(tool.CrosscheckError) as e:
            tool.read_imagej_csv(str(q))
        assert e.value.code == tool.EXIT_BAD_INPUT and e.value.message


def test_XM_YM_만_있어도_짝짓고_견주지_않은_열을_알림(tool, port, tmp_path):
    mask = _mask(ELLIPSES)
    photo = _photo(str(tmp_path / "사진"), mask)
    rows = port.analyze_particles(mask)
    p = tmp_path / "Results.csv"
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow([" ", "Area", "Mean", "XM", "YM"])
        for k, r in enumerate(rows, start=1):
            w.writerow([k, repr(r["Area"]), "200", repr(r["X"]), repr(r["Y"])])
    code, folders = _run(tool, photo, str(p), str(tmp_path / "결과"), "--recipe", "seed_shape")
    assert code == tool.EXIT_OK
    rec = _record(folders[0])
    assert rec["imagej_csv"]["center_columns"] == ["XM", "YM"]
    assert [s["item"] for s in rec["items"]] == ["Area"] and rec["counts"]["pairs"] == 6
    _assert_zero(rec["items"], 6)
    assert rec["not_compared"] == ["Mean", "XM", "YM"]
    md = open(os.path.join(folders[0], "항목별_차이.md"), encoding="utf-8").read()
    assert "견주지 않은 ImageJ 열: Mean, XM(질량 중심" in md


# ---------------------------------------------------------------------------
# 종료 코드
# ---------------------------------------------------------------------------

@pytest.fixture()
def scene(port, tmp_path):
    mask = _mask(ELLIPSES)
    photo = _photo(str(tmp_path / "사진"), mask)
    csv_path = str(tmp_path / "Results.csv")
    _ij_csv(port, csv_path, mask)
    return {"photo": photo, "csv": csv_path, "out": str(tmp_path / "결과"), "mask": mask, "tmp": tmp_path}


@pytest.mark.parametrize("case", [
    "csv_missing", "photo_missing", "dpi_and_mm", "dpi_zero", "mm_text", "recipe_unknown", "recipe_needs_samples",
    "threshold_bad", "threshold_on_samples", "set_bad_name", "set_bad_value", "settings_rejected", "no_recipe",
    "max_dist_zero", "out_is_photo_folder", "scale_mismatch",
])
def test_입력_문제는_종료코드_3_이고_결과_폴더를_만들지_않음(tool, scene, case, capsys):
    photo, csv_path, out = scene["photo"], scene["csv"], scene["out"]
    args = {
        "csv_missing": [photo, csv_path + ".없음", "--recipe", "seed_shape"],
        "photo_missing": [photo + ".없음", csv_path, "--recipe", "seed_shape"],
        "dpi_and_mm": [photo, csv_path, "--recipe", "seed_shape", "--dpi", "600", "--mm-per-px", "0.04"],
        "dpi_zero": [photo, csv_path, "--recipe", "seed_shape", "--dpi", "0"],
        "mm_text": [photo, csv_path, "--recipe", "seed_shape", "--mm-per-px", "가"],
        "recipe_unknown": [photo, csv_path, "--recipe", "없는 레시피"],
        "recipe_needs_samples": [photo, csv_path, "--recipe", "잎 변색·병반"],
        "threshold_bad": [photo, csv_path, "--recipe", "seed_shape", "--threshold", "huang"],
        "threshold_on_samples": [photo, csv_path, "--recipe", "seed_color", "--threshold", "otsu"],
        "set_bad_name": [photo, csv_path, "--recipe", "seed_shape", "--set", "watershed=1"],
        "set_bad_value": [photo, csv_path, "--recipe", "seed_shape", "--set", "split=가끔"],
        "settings_rejected": [photo, csv_path, "--recipe", "seed_shape", "--set", "thin_iterations=99"],
        "no_recipe": [photo, csv_path],
        "max_dist_zero": [photo, csv_path, "--recipe", "seed_shape", "--max-dist", "0"],
        "out_is_photo_folder": [photo, csv_path, "--recipe", "seed_shape"],
        # ImageJ 결과는 px 인데 --dpi 를 주면 무게중심이 사진 밖으로 나갑니다
        "scale_mismatch": [photo, csv_path, "--recipe", "seed_shape", "--dpi", "600"],
    }[case]
    out_dir = os.path.dirname(photo) if case == "out_is_photo_folder" else out
    before = sorted(os.listdir(os.path.dirname(photo)))
    code = tool.main(args + ["--out", out_dir])
    assert code == tool.EXIT_BAD_INPUT
    printed = capsys.readouterr().out.strip().splitlines()
    assert len(printed) >= 1 and all(line.strip() for line in printed)
    assert not os.path.exists(out)
    assert sorted(os.listdir(os.path.dirname(photo))) == before


def test_짝이_없으면_종료코드_4_이고_결과는_씀(tool, port, scene, tmp_path):
    # 같은 크기의 다른 사진(물체 자리가 다름)의 ImageJ 결과
    other = _mask([(40, 200, 15, 10, 0), (290, 20, 12, 8, 0)])
    csv_path = str(tmp_path / "다른 사진 Results.csv")
    _ij_csv(port, csv_path, other)
    code, folders = _run(tool, scene["photo"], csv_path, scene["out"], "--recipe", "seed_shape")
    assert code == tool.EXIT_NO_PAIRS
    rec = _record(folders[0])
    assert rec["counts"] == {"ours": 6, "imagej": 2, "pairs": 0, "only_ours": 6, "only_imagej": 2}
    assert all(s["n"] == 0 and s["mean_diff"] is None for s in rec["items"])
    figs = os.listdir(os.path.join(folders[0], "그림"))
    assert len([f for f in figs if f.startswith("이프로그램에만_")]) == 5
    assert len([f for f in figs if f.startswith("ImageJ에만_")]) == 2


def test_max_dist_를_주면_그_상한으로_짝지음(tool, port, scene, tmp_path):
    def shift(_k, r):
        r["X"] = r["X"] + 3.0

    csv_path = str(tmp_path / "밀린 Results.csv")
    _ij_csv(port, csv_path, scene["mask"], edit=shift)
    code, folders = _run(tool, scene["photo"], csv_path, scene["out"], "--recipe", "seed_shape", "--max-dist", "2.5")
    assert code == tool.EXIT_NO_PAIRS
    code, folders = _run(tool, scene["photo"], csv_path, scene["out"], "--recipe", "seed_shape", "--max-dist", "3.5")
    assert code == tool.EXIT_OK
    rec = _record(folders[-1])
    assert rec["counts"]["pairs"] == 6 and rec["pairing"]["max_dist_px"] == 3.5
    assert all(abs(p["distance_px"] - 3.0) < 1e-9 for p in rec["pairs"])
    x = {s["item"]: s for s in rec["items"]}["X"]
    assert abs(x["mean_diff"] + 3.0) < 1e-9


def test_설정_덮어쓰기와_수동_임계값이_기록됨(tool, scene):
    code, folders = _run(tool, scene["photo"], scene["csv"], scene["out"], "--recipe", "seed_shape",
                         "--set", "min_area_px=50", "--set", "exclude_edges=false", "--threshold", "40")
    assert code == tool.EXIT_OK
    rec = _record(folders[0])
    args = rec["recipe"]["arguments"]
    assert args["settings"] == {"min_area_px": 50.0, "exclude_edges": False}
    assert args["auto"] == {"method": "manual", "value": 40.0}
    objects = rec["analysis_conditions"]["objects"]
    assert objects["exclude_edges"] is False and objects["min_area_used"]["value"] == 50.0
    _assert_zero(rec["items"], 6)


def test_명령줄로_돌리면_종료코드와_cp949_콘솔(tool, scene):
    """python tools/imagej_crosscheck.py 로 돌려도 같습니다. 한국어 Windows 콘솔(cp949)에서도 글이 깨져 멈추지 않습니다."""
    import subprocess
    env = dict(os.environ, PYTHONIOENCODING="cp949", PYTHONDONTWRITEBYTECODE="1")
    run = subprocess.run([sys.executable, TOOL, scene["photo"], scene["csv"], "--recipe", "종자 형태", "--out",
                          scene["out"]], cwd=str(scene["tmp"]), env=env, capture_output=True, timeout=300)
    assert run.returncode == 0, run.stderr.decode("cp949", errors="replace")
    text = run.stdout.decode("cp949")
    assert "결과 폴더:" in text and "짝 6 개" in text
    run = subprocess.run([sys.executable, TOOL, scene["photo"], scene["csv"]], cwd=str(scene["tmp"]), env=env,
                         capture_output=True, timeout=300)
    assert run.returncode == 3
    assert "--recipe" in run.stdout.decode("cp949")
    run = subprocess.run([sys.executable, TOOL, "--help"], env=env, capture_output=True, timeout=300)
    assert run.returncode == 0 and "--max-dist" in run.stdout.decode("cp949")


def test_V2_02_ImageJ_무게중심_표시는_번호_알약을_가리지_않음(tool, monkeypatch):
    """재수정 V2-02(독립 검증 V2): 짝이 맞으면 ImageJ 무게중심이 이 프로그램의 무게중심과 거의 같아, '+' 가 번호 알약
    자리를 지납니다. 알약 바탕은 반투명이라 먼저 그린 '+' 가 비쳐 번호를 가렸습니다. 고친 뒤에는 알약 자리에 '+' 를 그리지
    않으므로, 알약 안 픽셀이 '+' 없이 그린 그림과 같아야 합니다('+' 자체는 그림에 남습니다)."""
    from plantimg.api import analyze_image
    rgb = np.empty((H, W, 3), np.uint8)
    rgb[:] = BACKGROUND
    rgb[_mask(ELLIPSES)] = GRAIN
    res = analyze_image(rgb, auto=True, recipe="종자")
    labels = res["labels"]
    pills = []
    real = tool.draw_qa

    def spy(*args, **kwargs):
        info = kwargs.setdefault("info", {})
        out = real(*args, **kwargs)
        pills.append([p for p in info.get("pills") or [] if p[2] == "number"])
        return out

    monkeypatch.setattr(tool, "draw_qa", spy)
    checked = 0
    for row in res["rows"]:
        centre = (float(row["X"]), float(row["Y"]))                      # 축척 없음: px
        box = [float(row["BX"]), float(row["BY"]), float(row["Width"]), float(row["Height"])]
        window = tool._crop_window([box], [centre], labels.shape)
        del pills[:]
        plain = tool._crop_figure(rgb, labels, res, window, [])
        rects = [p[1][:4] for p in pills[-1]]
        crossed = tool._crop_figure(rgb, labels, res, window, [centre])
        assert plain.shape == crossed.shape
        assert not np.array_equal(plain, crossed)                         # '+' 는 그려집니다
        for x, y, w, h in rects:
            assert np.array_equal(crossed[y:y + h, x:x + w], plain[y:y + h, x:x + w]), (row["Label"], (x, y, w, h))
            checked += 1
    assert checked >= len(ELLIPSES)
