"""Phase 6 부분 영역 내보내기 시험(DESIGN_P6 7.5).

사진 항목은 화면 세션(Session(part_recipes=True))이 만드는 것을 그대로 씁니다(세션 → export_results). 열 정의 함수는
엔진(export)을 직접 부릅니다. 장면은 tools/phase6_scenes.py 의 합성 장면입니다(실제 사진이 아닙니다).
"""

import csv
import json
import os
import statistics
import sys

import openpyxl
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import test_app_regions_api as R  # noqa: E402

from plantimg import export as X  # noqa: E402

EMBRYO_NAMES = ["배면적_mm2", "배면적비_%", "배_배유_면적비_%", "배길이_Feret_mm", "배폭_MinFeret_mm"]
LUMEN_NAMES = ["바깥면적_mm2", "강면적_mm2", "강면적비_%", "벽면적_mm2", "등가벽두께_mm", "그밖구멍_mm2"]
SG_NAMES = ["길이_SG_mm", "폭_SG_mm", "장폭비_SG", "면적_SG_mm2", "둘레_SG_mm", "원형도_SG"]

scenes = R.scenes


def read_csv(folder):
    with open(os.path.join(folder, "개체별_결과.csv"), "rb") as f:
        data = f.read()
    assert data.startswith(b"\xef\xbb\xbf")                  # utf-8-sig
    return list(csv.reader(data.decode("utf-8-sig").splitlines()))


def read_book(folder):
    wb = openpyxl.load_workbook(os.path.join(folder, "개체별_결과.xlsx"), read_only=True)
    out = {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
    wb.close()
    return out


def read_json(folder):
    with open(os.path.join(folder, "분석조건.json"), encoding="utf-8") as f:
        return json.load(f)


def num(v):
    return None if v in ("", None) else float(v)


# ---------------------------------------------------------------------------
# 열 정의(엔진 직접)
# ---------------------------------------------------------------------------

def test_열_이름과_자리_mm_px():
    for unit, L, A in (("mm", "mm", "mm2"), ("px", "px", "px2")):
        cols = X.sheet1_columns(unit, "Feret", True, ("배유",), False, ("embryo",))
        names = [c["name"] for c in cols]
        i = names.index("배유_비율_%")
        assert names[i + 1:i + 2] == ["배경으로분류_px"]
        assert names[i + 2:i + 7] == ["배면적_%s" % A, "배면적비_%", "배_배유_면적비_%", "배길이_Feret_%s" % L,
                                      "배폭_MinFeret_%s" % L]
        assert names[-6:][0].startswith("길이_SG")
        cols = X.sheet1_columns(unit, "Feret", False, (), False, ("lumen",))
        names = [c["name"] for c in cols]
        assert names[-6:] == ["바깥면적_%s" % A, "강면적_%s" % A, "강면적비_%", "벽면적_%s" % A, "등가벽두께_%s" % L,
                              "그밖구멍_%s" % A]
    # 부분 영역이 없으면 열이 하나도 늘지 않습니다
    assert X.sheet1_columns("mm", "Feret", True, (), False) == X.sheet1_columns("mm", "Feret", True, (), False, ())


# ---------------------------------------------------------------------------
# 배 직접 그리기 내보내기
# ---------------------------------------------------------------------------

@pytest.fixture
def api(tmp_path):
    a = R.part_client(tmp_path)
    yield a
    a.session.close()


def drawn_export(api, scenes, exclude=None):
    pid = R.embryo_draw(api, scenes)
    for rect in scenes["draw"]["rects"][:2]:
        R.ok(R.regions_req(api, pid, "add", points=rect["points"]))
    if exclude is not None:
        assert api.edit(pid, "exclude", [exclude]).status_code == 200
    res = api.result(pid)
    out = api.done(api.post("/api/export", {}))
    return pid, res, out


def test_시트1_CSV_값은_화면_값_그대로이고_요약은_빈칸과_뺀_물체를_뺀다(api, scenes):
    pid, res, out = drawn_export(api, scenes)
    rows = read_csv(out["folder"])
    head = rows[0]
    # R1(2026-12-20): 배·배유 색 범주 열을 내지 않아 범주 열이 없으면 배경으로분류_px 도 없습니다(Phase 5 규칙)
    i = head.index("무게중심Y_mm(Y)")
    assert head[i + 1:i + 6] == EMBRYO_NAMES and head[-6:] == SG_NAMES
    keys = ["part:embryo_area", "part:embryo_pct", "part:embryo_rest_pct", "part:embryo_feret",
            "part:embryo_minferet"]
    by = {r["label"]: r["values"] for r in res["rows"]}
    for row in rows[1:]:
        lab = int(row[1])
        for k, name in zip(keys, EMBRYO_NAMES):
            want = by[lab][k]
            got = num(row[head.index(name)])
            assert (got is None) if want is None else (got == want), (lab, name)
    # 영역 둘 → 두 낟알만 값, 하나는 빈칸
    j = head.index("배면적비_%")
    vals = [num(r[j]) for r in rows[1:]]
    assert sum(v is None for v in vals) == 1
    book = read_book(out["folder"])
    s2 = book["영상별 요약"]
    h2 = s2[0]
    mean = s2[1][h2.index("평균_배면적비_%")]
    sd = s2[1][h2.index("표준편차_배면적비_%")]
    have = [v for v in vals if v is not None]
    assert mean == pytest.approx(statistics.mean(have), rel=1e-12)
    assert sd == pytest.approx(statistics.stdev(have), rel=1e-12)


def test_내가_뺀_물체는_요약에_들어가지_않는다(api, scenes):
    pid = R.embryo_draw(api, scenes)
    labs = []
    for rect in scenes["draw"]["rects"]:
        b = R.ok(R.regions_req(api, pid, "add", points=rect["points"]))
        labs.append(b["regions"][-1]["object"])
    values = R.ok(R.regions_req(api, pid, "set_source", source="draw"))["values"]
    gone = labs[0]
    assert api.edit(pid, "exclude", [gone]).status_code == 200
    out = api.done(api.post("/api/export", {}))
    book = read_book(out["folder"])
    s2 = book["영상별 요약"]
    mean = s2[1][s2[0].index("평균_배면적비_%")]
    keep = [values[str(k)]["part:embryo_pct"] for k in labs if k != gone]
    assert mean == pytest.approx(statistics.mean(keep), rel=1e-12)
    rows = read_csv(out["folder"])
    assert gone not in [int(r[1]) for r in rows[1:]]


def test_시트3_줄과_json_키와_영역_파일(api, scenes):
    pid, res, out = drawn_export(api, scenes)
    folder = out["folder"]
    book = read_book(folder)
    s3 = book["분석 조건"]
    items = [r[1] for r in s3[1:]]
    common = {r[1]: r[2] for r in s3[1:] if r[0] == "(공통)"}
    assert common["부분 영역 열"].startswith("넣음: 배(")
    assert common["열 순서"].endswith(X.PART_COLUMN_ORDER_NOTE)
    for k, v in X.PART_EMBRYO_ROWS + (X.PART_DRAWN_ROW,):
        assert common[k] == v
    assert X.PART_LUMEN_ROW[0] not in common
    i_sum = items.index("요약 계산")
    i_sg = items.index("SG 열 요약 계산")
    i_part = items.index(X.PART_SUMMARY_ROW)
    assert i_sum < i_sg < i_part and common[X.PART_SUMMARY_ROW] == X.PART_SUMMARY_NOTE
    assert items.index(X.PART_SUMMARY_ROW) < items.index("엑셀 자릿수")
    name = os.path.basename(scenes["draw"]["path"])
    mine = {r[1]: r[2] for r in s3[1:] if r[0] == name}
    assert mine["배 재는 법"] == "직접 그림(영역 2개)"
    sha = R.img_of(api, pid).sha256
    rel = "영역/%s_%s.json" % (name, sha[:12])
    assert mine["영역 파일"] == rel
    assert mine["영역을 그리지 않은 물체"].startswith("1개(그 행의 배 칸은 빈칸): 번호 ")
    order = [r[1] for r in s3[1:] if r[0] == name]
    assert order.index("배 재는 법") == order.index("QA 그림") + 1
    d = read_json(folder)
    assert d["parts"]["kinds"] == ["embryo"] and d["parts"]["region_files"] == [rel]
    assert d["parts"]["ratio_kind"] == "2차원 면적비(무게비 아님)"
    assert d["output"]["part_columns"] == EMBRYO_NAMES
    assert d["summary_parts"] == X.PART_SUMMARY_NOTE
    assert d["column_order"].endswith(X.PART_COLUMN_ORDER_NOTE)
    (im,) = d["images"]
    assert im["parts"]["kind"] == "embryo" and im["parts"]["source"] == "draw" and im["parts"]["n_regions"] == 2
    assert im["parts"]["region_file"] == rel and len(im["parts"]["objects_without_region"]) == 1
    assert "part_output" not in im
    # 결과 폴더의 영역 파일(4.4 꼴)
    path = os.path.join(folder, *rel.split("/"))
    with open(path, encoding="utf-8") as f:
        text = f.read()
    rec = json.loads(text)
    assert text.endswith("\n") and "image_id" not in text
    assert rec["format"] == "plantimg.regions/1" and rec["image"]["sha256"] == sha
    assert [r["points"] for r in rec["regions"]] == [r["points"] for r in scenes["draw"]["rects"][:2]]
    assert all(r["object"] is not None for r in rec["regions"])
    assert rel in out["files"]


def test_색으로_배_사진은_배_범주_열이_없다(api, scenes):
    pid = R.embryo_color(api, scenes)
    out = api.done(api.post("/api/export", {}))
    head = read_csv(out["folder"])[0]
    # R1(2026-12-20): 배유 색 범주 열도 내지 않습니다
    assert "배유_비율_%" not in head and "배_비율_%" not in head and "배_px" not in head
    assert not os.path.exists(os.path.join(out["folder"], "영역"))
    s3 = read_book(out["folder"])["분석 조건"]
    mine = {r[1]: r[2] for r in s3[1:] if r[0] == os.path.basename(scenes["color"]["path"])}
    assert mine["배 재는 법"] == "색으로(표본색 '배' 범주)"
    assert read_json(out["folder"])["parts"]["region_files"] == []


def test_섞임_배_줄기_종자_형태(api, scenes):
    a = R.embryo_color(api, scenes)
    t = scenes["stem"]
    b = R.open_part(api, t["path"], "stem_section", ["배경", "조직"], t["points"], analyze=False)
    r = R.samples_req(api, b, "add_category", name="염색 조직")
    assert r.status_code == 200
    R.pick(api, b, t["points"], ["염색 조직"])
    api.analyze(b)
    (c,) = api.open(scenes["draw"]["path"])
    assert R.put_recipe(api, "seed_shape", c).status_code == 200
    api.load(c)
    api.analyze(c)
    out = api.done(api.post("/api/export", {}))
    rows = read_csv(out["folder"])
    head = rows[0]
    for n in EMBRYO_NAMES + LUMEN_NAMES:
        assert n in head
    assert head.index(LUMEN_NAMES[-1]) < head.index(SG_NAMES[0])
    names = {os.path.basename(scenes[k]["path"]): k for k in ("color", "stem", "draw")}
    for row in rows[1:]:
        kind = names[row[0]]
        e = [row[head.index(n)] for n in EMBRYO_NAMES]
        lu = [row[head.index(n)] for n in LUMEN_NAMES]
        if kind == "color":
            assert all(v != "" for v in e[:3]) and all(v == "" for v in lu)
        elif kind == "stem":
            assert all(v == "" for v in e) and lu[2] != ""
        else:
            assert all(v == "" for v in e + lu)
    s3 = read_book(out["folder"])["분석 조건"]
    common = {r[1]: r[2] for r in s3[1:] if r[0] == "(공통)"}
    assert common[X.PART_MIXED_ROW] == X.PART_MIXED_NOTE
    assert os.path.basename(scenes["draw"]["path"]) in common[X.PART_MIXED_IMAGES_ROW]
    per = {(r[0], r[1]): r[2] for r in s3[1:]}
    assert per[(os.path.basename(scenes["draw"]["path"]), X.PART_PER_IMAGE_ROW)] == X.PART_PER_IMAGE_NO
    assert per[(os.path.basename(scenes["stem"]["path"]), X.PART_PER_IMAGE_ROW)] == X.PER_IMAGE_YES
    d = read_json(out["folder"])
    assert d["parts"]["kinds"] == ["embryo", "lumen"]
    outs = {im["name"]: im.get("part_output") for im in d["images"]}
    assert outs[os.path.basename(scenes["draw"]["path"])] == {"part_columns": False}
    assert outs[os.path.basename(scenes["stem"]["path"])] == {"part_columns": True}


def test_QA_주의_줄은_결과_경고_다음에_부분_영역_경고(api, scenes, monkeypatch):
    seen = []
    real = X.draw_qa

    def spy(*args, **kw):
        seen.append(kw.get("banner"))
        return real(*args, **kw)
    monkeypatch.setattr(X, "draw_qa", spy)
    pid = R.embryo_draw(api, scenes)
    R.ok(R.regions_req(api, pid, "add", points=scenes["draw"]["rects"][0]["points"]))
    res = api.result(pid)
    api.done(api.post("/api/export", {}))
    (banner,) = seen
    pw = [w for w in res["parts"]["warnings"] if w.get("banner")]
    assert pw, res["parts"]["warnings"]
    assert banner[-len(pw):] == [w["banner"] for w in pw]
    # 부분 영역이 없는 사진은 _banner_lines(result) 그대로
    seen.clear()
    (c,) = api.open(scenes["color"]["path"])
    assert R.put_recipe(api, "seed_shape", c).status_code == 200
    api.load(c)
    api.analyze(c)
    out = api.done(api.post("/api/export", {"image_ids": [c]}))
    assert len(seen) == 1
    item = R.img_of(api, c)
    arch = item.archives[item.analysis]
    assert seen[0] == X._banner_lines(arch["result"])
    assert out["files"] and not any(f.startswith("영역/") for f in out["files"])


def test_json_쓰기_실패면_영역_폴더까지_남지_않는다(api, scenes, monkeypatch, tmp_path):
    pid = R.embryo_draw(api, scenes)
    R.ok(R.regions_req(api, pid, "add", points=scenes["draw"]["rects"][0]["points"]))

    def boom(*a, **k):
        raise OSError(28, "디스크가 가득 참")
    monkeypatch.setattr(X, "_json_record", boom)
    r = api.post("/api/export", {})
    assert r.status_code == 202
    view = api.job(r.get_json()["job_id"])
    assert view["status"] == "error"
    results = os.path.join(str(tmp_path), "결과")
    left = os.listdir(results) if os.path.isdir(results) else []
    assert left == []


def test_QA_그림에_부분_영역_경계를_그린다(api, scenes, monkeypatch):
    """검증 F2: 직접 그린 배와 강을 QA 그림에 흰 선 + 양쪽 검은 선(계측 선과 같은 어휘, 새 색 없음)으로 그립니다.
    부분 영역 사진이 아니면 part_masks 를 넘기지 않아 그림이 예전과 같습니다."""
    seen = []
    real = X.draw_qa

    def spy(*args, **kw):
        info = {}
        img = real(*args, info=info, **kw)
        seen.append((kw.get("part_masks"), info.get("part_outlines")))
        return img
    monkeypatch.setattr(X, "draw_qa", spy)
    # 직접 그린 배: 그린 영역 ∩ 주인 물체가 그 조각입니다(값과 같은 픽셀 수)
    pid = R.embryo_draw(api, scenes)
    rect = scenes["draw"]["rects"][0]
    b = R.ok(R.regions_req(api, pid, "add", points=rect["points"]))
    lab = b["regions"][0]["object"]
    api.done(api.post("/api/export", {"image_ids": [pid]}))
    (masks, n), = seen
    assert list(masks) == [lab] and n == 1
    (r0, c0, m), = masks[lab]
    assert int(m.sum()) == R.img_of(api, pid).parts_cache["rows"][lab]["part_px"] == rect["area_px"]
    # 줄기 단면: 강 조각이 단면마다 하나
    seen.clear()
    st = scenes["stem"]
    sid = R.open_part(api, st["path"], "stem_section", ["배경", "조직"], st["points"], analyze=False)
    assert R.samples_req(api, sid, "add_category", name="염색 조직").status_code == 200
    R.pick(api, sid, st["points"], ["염색 조직"])
    api.analyze(sid)
    res = api.result(sid)
    api.done(api.post("/api/export", {"image_ids": [sid]}))
    (masks, n), = seen
    found = [r for r in res["rows"] if r["values"].get("part:lumen_area") is not None]
    assert found and n == len(found) == len(masks)
    # 부분 영역이 아닌 사진은 넘기지 않음
    seen.clear()
    (c,) = api.open(scenes["color"]["path"])
    assert R.put_recipe(api, "seed_shape", c).status_code == 200
    api.load(c)
    api.analyze(c)
    api.done(api.post("/api/export", {"image_ids": [c]}))
    assert seen == [(None, None)]


def test_draw_qa_part_masks_흰_검만_칠하고_없으면_같다():
    import numpy as np
    from plantimg import colors
    from plantimg.qa import draw_qa
    rgb = np.full((120, 160, 3), 128, np.uint8)
    labels = np.zeros((120, 160), np.int32)
    yy, xx = np.mgrid[:120, :160]
    labels[((xx - 80) / 50.0) ** 2 + ((yy - 60) / 30.0) ** 2 <= 1] = 1
    base = draw_qa(rgb, labels)
    assert np.array_equal(draw_qa(rgb, labels, part_masks=None), base)
    emb = (labels == 1) & (xx < 60)
    info = {}
    img = draw_qa(rgb, labels, part_masks={1: [(0, 0, emb)]}, info=info)
    assert info["part_outlines"] == 1
    diff = np.any(img != base, axis=2)
    assert diff.any()
    allowed = {tuple(colors.PHOTO_OUTLINE), tuple(colors.PHOTO_OUTLINE_OUTER)}
    assert {tuple(int(v) for v in p) for p in img[diff]} <= allowed
    with pytest.raises(ValueError):
        draw_qa(rgb, labels, part_masks={2: [(0, 0, emb)]})


def test_열_순서_글은_실제로_둔_색_열만_말한다(api, scenes, tmp_path):
    """검증 UI-P6-06: 배 면적비(색으로) 결과에는 평균색 열이 없으므로 column_order 와 시트 3 의 '열 순서' 글이
    평균색 여섯 열을 말하지 않습니다. 범주 열과 평균색 열이 모두 있으면 Phase 5 의 글 그대로입니다."""
    assert X._color_order_note(("배",), True) == X.COLOR_COLUMN_ORDER_NOTE
    assert "평균색" not in X._color_order_note(("배",), False)
    assert "색 범주 열" not in X._color_order_note((), True)
    pid = R.embryo_color(api, scenes)
    out = api.done(api.post("/api/export", {"image_ids": [pid]}))
    folder = out["folder"]
    head = read_csv(folder)[0]
    assert not any(h.startswith("평균색") for h in head)
    data = read_json(folder)
    assert "평균색" not in data["column_order"] and "색 범주 열" in data["column_order"]
    book = read_book(folder)
    text = " ".join(str(c) for row in book[X.SHEET_NAMES[2]] for c in row if c is not None)
    assert "평균색 여섯 열" not in text
