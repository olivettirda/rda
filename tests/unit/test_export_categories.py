"""색 범주·평균색 열의 내보내기(DESIGN_P5 4장, 시험 계획 6.2 ⑤·⑤-ㄴ·⑤-ㄷ).

export_results 를 직접 부릅니다(표지를 붙인 항목, 세션 _export_work 와 같은 키: p5_helpers.color_entry).
열 이름과 공통 줄 차례는 설계 4.2·4.5 를 시험 안에 따로 적어 견줍니다.
"""

import csv
import json
import os
import statistics
import sys

import numpy as np
import pytest
from openpyxl import load_workbook

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from p5_helpers import (MM_600, analyze_samples, color_entry, engine_samples, make_client,  # noqa: E402
                        make_scenes, samples_from_points, samples_req)

from plantimg.api import read_image, write_image  # noqa: E402
from plantimg.export import _banner_lines, export_results  # noqa: E402
from plantimg.pipeline import analyze_image  # noqa: E402
from plantimg.qa import draw_qa  # noqa: E402
from plantimg.recipes import load_recipe  # noqa: E402
from plantimg.segment import classify_by_samples  # noqa: E402

LEAF_ORDER = ["배경", "건전", "황화", "괴사"]
SEED_ORDER = ["배경", "투명부", "백색부"]
SG_NAMES = ["길이_SG_mm", "폭_SG_mm", "장폭비_SG", "면적_SG_mm2", "둘레_SG_mm", "원형도_SG"]
COLOR_NAMES = ["평균색_R", "평균색_G", "평균색_B", "평균색_L*", "평균색_a*", "평균색_b*"]
COLOR_FIELDS = ["R", "G", "B", "L", "a", "b"]


def color_names(cats, color=True):
    out = []
    for n in cats:
        out += [n + "_px", n + "_비율_%"]
    if cats:
        out.append("배경으로분류_px")
    return out + (COLOR_NAMES if color else [])


# 시트 3 공통 줄의 고정 차례(4.5). ★ 줄은 해당할 때만 그 자리에 있습니다.
COMMON = ["프로그램", "파이썬", "운영체제", "라이브러리", "레시피", "레시피별 사진 수", "기본 정의(열 순서)", "열 순서",
          "SG 열(SmartGrain 논문 정의)", "SG 열 빈칸(SG 값이 없는 사진)", "SG 열 빈칸인 사진", "QA 그림의 길이 선·폭 선",
          "색 범주 열", "색 범주 비율의 분모", "색 범주 열 빈칸", "색 범주 열 빈칸인 사진", "평균 색", "평균 색 화소",
          "평균색 열 빈칸", "평균색 열 빈칸인 사진", "내보낸 시각", "사진 수", "개체별 값 행 수", "뺀 물체", "요약 계산",
          "SG 열 요약 계산", "엑셀 자릿수"]
STAR_COMMON = {"레시피별 사진 수", "색 범주 열", "색 범주 비율의 분모", "색 범주 열 빈칸", "색 범주 열 빈칸인 사진",
               "평균 색", "평균 색 화소", "평균색 열 빈칸", "평균색 열 빈칸인 사진"}
CAT_ITEMS = {"색 범주 열", "색 범주 비율의 분모"}
CAT_MIXED_ITEMS = {"색 범주 열 빈칸", "색 범주 열 빈칸인 사진"}
COLOR_ITEMS = {"평균 색", "평균 색 화소"}
COLOR_MIXED_ITEMS = {"평균색 열 빈칸", "평균색 열 빈칸인 사진"}
CAT_PER_IMAGE_NO = "없음(이 사진의 행과 영상별 요약의 색 범주 칸은 빈칸)"
COLOR_PER_IMAGE_NO = "없음(이 사진의 행과 영상별 요약의 평균색 칸은 빈칸)"
COLOR_JSON = {"ratio_denominator": "물체 면적(면적 열을 센 픽셀)", "ratio_kind": "2차원 면적비(무게비 아님)",
              "mean_color": "픽셀별 L*a*b*(D65) 평균, RGB 산술 평균",
              "mean_color_pixels": "면적 열을 센 픽셀과 같음(구멍 메우기를 켜면 메운 구멍 포함)",
              "sample_diameter_px": 9, "sample_statistic": "채널별 중앙값",
              "comparison_note": "평균 색은 같은 장비·같은 설정으로 찍은 사진끼리만 비교합니다.", "corrected": False}


@pytest.fixture(scope="module")
def parts(tmp_path_factory):
    """장면과 분석 결과(같은 결과를 여러 시험이 씀. export_results 는 결과를 고치지 않음)."""
    sc = make_scenes(tmp_path_factory.mktemp("장면 (내보내기)"))
    out = {"scenes": sc}
    leaf = sc["leaf"]["path"]
    rgb = read_image(leaf)
    s = samples_from_points(rgb, sc["leaf"]["points"], LEAF_ORDER, os.path.basename(leaf))
    out["leaf"] = (leaf, analyze_samples(rgb, s, "잎"), s)
    clean = sc["leaf"]["clean_path"]
    crgb = read_image(clean)
    s2 = samples_from_points(crgb, sc["leaf"]["points"], LEAF_ORDER, os.path.basename(clean))
    s2[2]["name"] = "노랑"                                     # (나) 범주 이름 하나를 바꾼 사진
    out["leaf_renamed"] = (clean, analyze_samples(crgb, s2, "잎"), s2)
    s3 = samples_from_points(crgb, sc["leaf"]["points"], LEAF_ORDER, os.path.basename(clean))
    s3[1], s3[2] = s3[2], s3[1]                               # (마) 범주 순서만 바꾼 사진(재수정 V5N-02)
    out["leaf_reordered"] = (clean, analyze_samples(crgb, s3, "잎"), s3)
    out["leaf_shape"] = (clean, analyze_image(crgb, auto=True, mm_per_px=MM_600, recipe="잎", settings={},
                                              with_color=True), None)
    seed = sc["seed"]["path"]
    srgb = read_image(seed)
    ss = samples_from_points(srgb, sc["seed"]["points"], SEED_ORDER, os.path.basename(seed))
    out["seed_color"] = (seed, analyze_samples(srgb, ss, "종자"), ss)
    out["seed_shape"] = (seed, analyze_image(srgb, auto=True, mm_per_px=MM_600, recipe="종자", settings={}), None)
    return out


RECIPE_OF = {"leaf": "leaf_lesion", "leaf_renamed": "leaf_lesion", "leaf_reordered": "leaf_lesion", "leaf_shape": "leaf_shape",
             "seed_color": "seed_color", "seed_shape": "seed_shape"}


def build(parts, keys, excluded=None):
    """keys 의 사진들로 항목과 export_results 의 레시피 인자를 만듭니다(세션 3.5 규칙)."""
    entries = []
    for k in keys:
        path, res, samples = parts[k]
        rid = RECIPE_OF[k]
        r = load_recipe(rid)
        e = color_entry(path, res, samples, excluded=(excluded or {}).get(k, ()),
                        category=r["segmentation"]["kind"] == "samples", color=bool(r.get("with_color")))
        e["recipe_id"] = rid
        entries.append(e)
    ids = []
    for e in entries:
        if e["recipe_id"] not in ids:
            ids.append(e["recipe_id"])
    if len(ids) == 1:
        for e in entries:
            del e["recipe_id"]
        r = load_recipe(ids[0])
        return entries, {"recipe_name": r["name"], "recipe": r}
    recipes = [{"id": i, "name": load_recipe(i)["name"], "count": sum(e["recipe_id"] == i for e in entries),
                "recipe": load_recipe(i)} for i in ids]
    for e in entries:
        e["recipe_name"] = load_recipe(e["recipe_id"])["name"]
    return entries, {"recipe_name": "여러 레시피", "recipe": None, "recipes": recipes}


def run(parts, keys, tmp_path, name, excluded=None, **extra):
    entries, kw = build(parts, keys, excluded)
    kw.update(extra)
    return export_results(entries, str(tmp_path / name), **kw), entries


def read_csv(folder):
    with open(os.path.join(folder, "개체별_결과.csv"), encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


def sheets(folder):
    wb = load_workbook(os.path.join(folder, "개체별_결과.xlsx"))
    return {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}


def json_of(folder):
    with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
        return json.load(f)


def common_items(folder):
    return [(r[1], r[2]) for r in sheets(folder)["분석 조건"][1:] if r[0] == "(공통)"
            and not str(r[1]).startswith("열 정의: ")]


def photo_items(folder):
    out = {}
    for r in sheets(folder)["분석 조건"][1:]:
        if r[0] != "(공통)":
            out.setdefault(r[0], []).append((r[1], r[2]))
    return out


def plain_header(folder_flagged, folder_plain):
    return read_csv(folder_plain)[0], read_csv(folder_flagged)[0]


def rows_by(folder):
    rows = read_csv(folder)
    head = rows[0]
    out = {}
    for r in rows[1:]:
        d = dict(zip(head, r))
        out.setdefault(d["영상 이름"], []).append(d)
    return head, out


def label_of(d):
    return int(d["물체 번호"])


# ---------------------------------------------------------------------------
# ⑤ 열 이름·자리·값
# ---------------------------------------------------------------------------

def test_잎_변색_병반_열_이름과_자리(parts, tmp_path):
    out, _ = run(parts, ["leaf"], tmp_path, "표지")
    path, res, _s = parts["leaf"]
    plain = export_results([color_entry(path, res, None, category=False, color=False)], str(tmp_path / "표지 없음"),
                           recipe_name="잎 변색·병반", recipe=load_recipe("leaf_lesion"))
    old, new = read_csv(plain["folder"])[0], read_csv(out["folder"])[0]
    assert old[-1].startswith("무게중심Y_mm")
    assert new == old + color_names(["건전", "황화", "괴사"])
    assert sheets(out["folder"])["개체별 값"][0] == new


def test_종자_색_비율은_색_열_뒤에_SG_여섯_열(parts, tmp_path):
    out, _ = run(parts, ["seed_color"], tmp_path, "종자 색")
    head = read_csv(out["folder"])[0]
    i = head.index("투명부_px")
    assert head[i - 1].startswith("무게중심Y_mm")
    assert head[i:] == color_names(["투명부", "백색부"]) + SG_NAMES


def test_CSV_값은_엔진_값_그대로(parts, tmp_path):
    for key, cats in (("leaf", ["건전", "황화", "괴사"]), ("seed_color", ["투명부", "백색부"])):
        out, _ = run(parts, [key], tmp_path, "값 " + key)
        _path, res, _s = parts[key]
        head, by = rows_by(out["folder"])
        rows = list(by.values())[0]
        assert len(rows) == len(res["ratios"])
        for d in rows:
            lab = label_of(d)
            r, c = res["ratios"][lab], res["colors"][lab]
            for n in cats:
                assert d[n + "_px"] == str(r["counts"][n])
                assert float(d[n + "_비율_%"]).hex() == float(r["ratios_pct"][n]).hex()
            assert d["배경으로분류_px"] == str(r["excluded_px"])
            for name, f in zip(COLOR_NAMES, COLOR_FIELDS):
                assert float(d[name]).hex() == float(c[f]).hex(), (key, lab, name)


def test_영상별_요약은_빈칸을_건너뛴_평균과_표준편차(parts, tmp_path):
    out, _ = run(parts, ["seed_color"], tmp_path, "요약", excluded={"seed_color": [1]})
    head, by = rows_by(out["folder"])
    rows = list(by.values())[0]
    assert 1 not in [label_of(d) for d in rows] and len(rows) == 2
    s2 = sheets(out["folder"])["영상별 요약"]
    summ = dict(zip(s2[0], s2[1]))
    for col in ["투명부_비율_%", "백색부_비율_%"] + COLOR_NAMES:
        vals = [float(d[col]) for d in rows]
        assert summ["평균_" + col] == pytest.approx(statistics.fmean(vals), rel=1e-15, abs=1e-12)
        assert summ["표준편차_" + col] == pytest.approx(statistics.stdev(vals), rel=1e-12, abs=1e-12)
    for col in ["투명부_px", "백색부_px", "배경으로분류_px"]:
        assert "평균_" + col not in summ and "표준편차_" + col not in summ
    keys = list(summ)
    assert keys.index("평균_투명부_비율_%") < keys.index("평균_평균색_R") < keys.index("평균_길이_SG_mm")


def test_분석조건_json_의_새_키(parts, tmp_path):
    out, _ = run(parts, ["leaf"], tmp_path, "json")
    d = json_of(out["folder"])
    assert d["output"]["category_columns"] == ["건전", "황화", "괴사"] and d["output"]["color_columns"] is True
    assert d["color"] == COLOR_JSON
    assert "category_mixed" not in d and "color_mixed" not in d and "recipes" not in d
    assert d["recipe"]["file"] == load_recipe("leaf_lesion") and d["recipe"]["name"] == "잎 변색·병반"
    (im,) = d["images"]
    assert im["color_output"] == {"category_columns": True, "color_columns": True}
    assert im["samples"] == parts["leaf"][2]
    assert "recipe" not in im
    names = [c["name"] for c in d["columns"]]
    assert names[-len(color_names(["건전", "황화", "괴사"])):] == color_names(["건전", "황화", "괴사"])
    formula = {c["name"]: c.get("formula") for c in d["columns"]}
    assert formula["황화_비율_%"].startswith("황화_px ÷ 물체 면적(px) × 100.")
    assert "무게비가 아닙니다" in formula["황화_비율_%"]
    # 평균색만 있는 레시피는 색 범주 키가 없음
    out2, _ = run(parts, ["leaf_shape"], tmp_path, "json 평균색만")
    d2 = json_of(out2["folder"])
    assert "category_columns" not in d2["output"] and d2["output"]["color_columns"] is True
    assert read_csv(out2["folder"])[0][-6:] == COLOR_NAMES
    assert d2["images"][0]["color_output"] == {"category_columns": False, "color_columns": True}
    assert "samples" not in d2["images"][0]


def test_레시피가_섞이면_폴더_이름은_여러_레시피(parts, tmp_path):
    out, _ = run(parts, ["seed_shape", "leaf"], tmp_path, "섞임")
    assert out["folder_name"].endswith("_여러_레시피")
    d = json_of(out["folder"])
    assert d["recipe"] == {"name": "여러 레시피", "definition": "Feret", "file": None}
    assert d["recipes"] == [{"id": "seed_shape", "name": "종자 형태", "count": 1, "file": load_recipe("seed_shape")},
                            {"id": "leaf_lesion", "name": "잎 변색·병반", "count": 1,
                             "file": load_recipe("leaf_lesion")}]
    assert [im["recipe"] for im in d["images"]] == [{"id": "seed_shape", "name": "종자 형태"},
                                                    {"id": "leaf_lesion", "name": "잎 변색·병반"}]


def test_QA_그림은_다시_센_범주_지도로_부른_draw_qa_와_같다(parts, tmp_path):
    for key, excluded in (("leaf", []), ("seed_color", [2])):
        out, entries = run(parts, [key], tmp_path, "QA " + key, excluded={key: excluded})
        path, res, samples = parts[key]
        rgb = read_image(path)
        cat, names = classify_by_samples(rgb, engine_samples(samples))
        lab = res["labels"].copy()
        extra = []
        for k in excluded:
            ys, xs = np.nonzero(lab == k)
            extra.append({"bbox": [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1),
                                   int(ys.max() - ys.min() + 1)], "tag": "%d 뺌" % k})
            lab[lab == k] = 0
        flags = [o for o in res["objects"] if int(o["label"]) not in set(excluded)]
        want = draw_qa(rgb, lab, flags=flags, excluded=list(res["excluded"]) + extra, banner=_banner_lines(res),
                       notice_area="below", category_labels=cat, category_names=list(names),
                       category_colors={c["name"]: tuple(c["points"][0]["rgb"]) for c in samples},
                       category_background=tuple(c["name"] for c in samples if c["background"]))
        mine = str(tmp_path / ("기대 %s.jpg" % key))
        write_image(mine, want)
        got = os.path.join(out["folder"], *out["images"][0]["qa_file"].split("/"))
        with open(mine, "rb") as f1, open(got, "rb") as f2:
            assert f1.read() == f2.read(), key


# ---------------------------------------------------------------------------
# ⑤-ㄴ 섞임 세 경우 [C-10]
# ---------------------------------------------------------------------------

MIXED = {
    # 이름: (사진 키, 레시피 섞임, 색 범주 빈칸인 사진 키, 평균색 빈칸인 사진 키, 범주 합집합)
    "가 종자 형태 + 잎 변색·병반": (["seed_shape", "leaf"], True, ["seed_shape"], ["seed_shape"],
                               ["건전", "황화", "괴사"]),
    "나 범주 이름 하나 바꿈": (["leaf", "leaf_renamed"], False, ["leaf", "leaf_renamed"], [],
                       ["건전", "황화", "괴사", "노랑"]),
    "다 잎 면적·형태 + 잎 변색·병반": (["leaf_shape", "leaf"], True, ["leaf_shape"], [], ["건전", "황화", "괴사"]),
    # 재수정 V5N-02: 범주가 겹치지 않는 두 표본색 레시피. 두 사진 모두 자기 범주 칸은 값이 있음
    "라 잎 변색·병반 + 종자 색 비율": (["leaf", "seed_color"], True, ["leaf", "seed_color"], [],
                               ["건전", "황화", "괴사", "투명부", "백색부"]),
    # 재수정 V5N-02: 범주 순서만 다른 두 사진. 두 사진 모두 모든 칸에 값이 있으므로 빈칸 줄이 없음
    "마 범주 순서만 다름": (["leaf", "leaf_reordered"], False, [], [], ["건전", "황화", "괴사"]),
}
# 사진마다 '색 범주 열 값' 줄의 기대 글(재수정 V5N-02). 없는 키는 '있음'.
# 범주가 일부만 같은 사진은 '없음'이 아니라 그 사진에 있는 범주를 열 순서(합집합 순서)로 적습니다(그 칸에는 값이 있으므로).
CAT_PER_IMAGE_SOME = "일부: %s(이 사진에 없는 범주의 칸은 빈칸)"
MIXED_PER_IMAGE = {
    "가 종자 형태 + 잎 변색·병반": {"seed_shape": CAT_PER_IMAGE_NO},
    "나 범주 이름 하나 바꿈": {"leaf": CAT_PER_IMAGE_SOME % "건전, 황화, 괴사",
                       "leaf_renamed": CAT_PER_IMAGE_SOME % "건전, 괴사, 노랑"},
    "다 잎 면적·형태 + 잎 변색·병반": {"leaf_shape": CAT_PER_IMAGE_NO},
    "라 잎 변색·병반 + 종자 색 비율": {"leaf": CAT_PER_IMAGE_SOME % "건전, 황화, 괴사",
                               "seed_color": CAT_PER_IMAGE_SOME % "투명부, 백색부"},
    "마 범주 순서만 다름": {},
}


def name_of(parts, key):
    return os.path.basename(parts[key][0])


@pytest.mark.parametrize("case", sorted(MIXED))
def test_섞임_세_경우의_시트3_줄과_json(parts, tmp_path, case):
    keys, recipe_mixed, cat_blank, color_blank, union = MIXED[case]
    out, entries = run(parts, keys, tmp_path, case)
    folder = out["folder"]
    # 시트 1 머리글: 합집합 순서
    head = read_csv(folder)[0]
    i = head.index(union[0] + "_px")
    assert head[i:i + len(color_names(union))] == color_names(union)
    # 공통 줄: 고정 차례에서 해당하는 ★ 만 남긴 것
    items = common_items(folder)
    names = [k for k, _v in items]
    assert set(names) <= set(COMMON), set(names) - set(COMMON)
    assert names == [m for m in COMMON if m in names]
    want_star = set(CAT_ITEMS) | set(COLOR_ITEMS) | (set(CAT_MIXED_ITEMS) if cat_blank else set())
    if recipe_mixed:
        want_star.add("레시피별 사진 수")
    if color_blank:
        want_star |= COLOR_MIXED_ITEMS
    assert {n for n in names if n in STAR_COMMON} == want_star
    vals = dict(items)
    blank_names = [name_of(parts, k) for k in cat_blank]
    if cat_blank:
        assert vals["색 범주 열 빈칸인 사진"] == ", ".join(blank_names)
    assert vals["색 범주 열"] == "넣음: %s(배경 범주는 열로 두지 않음)" % ", ".join(union)
    if color_blank:
        assert vals["평균색 열 빈칸인 사진"] == ", ".join(name_of(parts, k) for k in color_blank)
    if recipe_mixed:
        assert vals["레시피"] == "여러 레시피"
        assert vals["레시피별 사진 수"] == ", ".join("%s 1장" % load_recipe(RECIPE_OF[k])["name"] for k in keys)
    # 사진마다 줄: 엔진 레시피 다음부터 까락·지경 제거 앞까지
    per = photo_items(folder)
    for k in keys:
        rows = per[name_of(parts, k)]
        names_k = [n for n, _v in rows]
        mid = names_k[names_k.index("엔진 레시피") + 1:names_k.index("까락·지경 제거")]
        want = []
        if recipe_mixed:
            want.append("레시피")
        if "SG 열 값" in mid:
            want.append("SG 열 값")
        if cat_blank:
            want.append("색 범주 열 값")
        if color_blank:
            want.append("평균색 열 값")
        samples = parts[k][2]
        if samples is not None:
            want += ["표본색 분류 거리", "표본색 지름"] + ["표본색: %s" % c["name"] for c in samples]
        assert mid == want, (k, mid)
        d = dict(rows)
        if cat_blank:
            assert d["색 범주 열 값"] == MIXED_PER_IMAGE[case].get(k, "있음"), (k, d["색 범주 열 값"])
        if color_blank:
            assert d["평균색 열 값"] == (COLOR_PER_IMAGE_NO if k in color_blank else "있음")
        if recipe_mixed:
            assert d["레시피"] == load_recipe(RECIPE_OF[k])["name"]
        if samples is not None:
            p = samples[1]["points"][0]
            assert d["표본색: %s" % samples[1]["name"]] == "R, G, B = %d, %d, %d ('%s' x %d, y %d)" % (
                tuple(p["rgb"]) + (p["image"], p["x"], p["y"]))
    # json
    j = json_of(folder)
    if cat_blank:
        assert j["category_mixed"]["images"] == blank_names
        assert j["category_mixed"]["note"] == vals["색 범주 열 빈칸"]
    else:
        assert "category_mixed" not in j
    if color_blank:
        assert j["color_mixed"]["images"] == [name_of(parts, k) for k in color_blank]
    else:
        assert "color_mixed" not in j
    for im, k in zip(j["images"], keys):
        r = load_recipe(RECIPE_OF[k])
        assert im["color_output"] == {"category_columns": r["segmentation"]["kind"] == "samples",
                                      "color_columns": bool(r.get("with_color"))}
    assert ("recipes" in j) is recipe_mixed
    # 영상별 요약: 빈칸인 사진의 색 범주 칸(합집합 가운데 그 사진에 없는 범주)은 빈칸
    s2 = sheets(folder)["영상별 요약"]
    summ = {r[0]: dict(zip(s2[0], r)) for r in s2[1:]}
    for k in keys:
        row = summ[name_of(parts, k)]
        res = parts[k][1]
        have = set(res.get("category_names") or []) if entries[keys.index(k)].get("category_columns") else set()
        for n in union:
            assert (row["평균_%s_비율_%%" % n] is None) is (n not in have), (k, n)
        assert (row["평균_평균색_R"] is None) is (k in color_blank)


# ---------------------------------------------------------------------------
# ⑤-ㄷ '=' 로 시작하는 범주 이름은 세션이 막음 [C-13]
# ---------------------------------------------------------------------------

def test_수식처럼_읽히는_범주_이름은_세션_경로에서_막힌다(parts, tmp_path):
    api = make_client(tmp_path)
    try:
        (a,) = api.open(parts["scenes"]["leaf"]["path"])
        assert api.put("/api/recipe", {"recipe": "leaf_lesion"}).status_code == 200
        for bad in ("=x", "+x", "-x", "@x", " =x"):
            r = samples_req(api, a, "add_category", name=bad)
            assert r.status_code == 400 and r.get_json()["error"]["code"] == "category_name_start", bad
            r = samples_req(api, a, "rename_category", category="황화", name=bad)
            assert r.status_code == 400 and r.get_json()["error"]["code"] == "category_name_start", bad
        assert [c["name"] for c in api.info(a)["settings"]["samples"]] == LEAF_ORDER
    finally:
        api.session.close()
