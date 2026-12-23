"""Phase 11 화면 서버 API 시험(합성 장면만): [표본 자동 찍기](P11-D, POST /api/images/<id>/suggest-samples),
[제안 값으로 다시 분석](P11-E, 분석 요청의 'min_area_suggestion'), 모두 분석의 '사진마다 표본 자동 찍기'(P11-G),
분석 조건 기록(P11-H)과 '큰 물체' 알림의 화면 권고(테두리로 빠진 큰 물체만 있을 때).

새 키는 그 기능을 썼을 때만 생깁니다(쓰지 않은 사진·일괄·내보내기는 예전과 같은 키). 결과 수치는 잰 값 그대로이고,
제안은 입력(표본 점·최소 면적)을 고르는 일입니다.
"""

import json
import os
import time

import numpy as np
import pytest

from plantimg.api import write_image
from plantimg.app import session as SS
from plantimg.pipeline import MIN_AREA_ORIGIN_SUGGESTED
from tests.unit import suggest_scenes as S
from tests.unit.p5_helpers import make_client, put_recipe, samples_req
from tests.unit.test_pipeline_scan_warnings import grains_and_dots_scene

DPI = 100
AUTO = "자동 제안"


@pytest.fixture(scope="module")
def scenes(tmp_path_factory):
    """장면 파일(사진 폴더는 결과 폴더와 따로). 돌려주는 값: {이름: 경로}"""
    base = tmp_path_factory.mktemp("장면 (합성)")
    rgb_gray = S.gray_margin(30)["rgb"]
    g = np.abs(rgb_gray.astype(int) - np.array(S.GRAY_PAPER)).sum(2) < 30
    ys, xs = np.where(g)
    edge = np.ascontiguousarray(rgb_gray[ys.min() + 5:, xs.min() + 5:])      # 회색 종이가 왼쪽·위 가장자리에 닿음
    out = {}
    for name, rgb in (("회색 (1).tif", rgb_gray), ("짙은 (2).tif", S.dark_paper(40)["rgb"]),
                      ("빈 (3).tif", S.blank()["rgb"]), ("점 (4).tif", grains_and_dots_scene(60, 200)),
                      ("회색 (5).tif", S.gray_margin(20)["rgb"]), ("모서리 (6).tif", edge)):
        path = str(base / name)
        write_image(path, rgb, dpi=DPI)
        out[name] = path
    return out


@pytest.fixture
def api(tmp_path):
    return make_client(tmp_path)


def _open(api, scenes, *names):
    return api.open(*[scenes[n] for n in names])


def _suggest(api, pid, base_version=None):
    v = api.version(pid) if base_version is None else base_version
    return api.post("/api/images/%s/suggest-samples" % pid, {"base_version": v})


def _codes(api, pid):
    return [w["code"] for w in api.result(pid)["warnings"]]


def _wait_batch(api, batch_id):
    end = time.monotonic() + 120
    while True:
        view = api.get("/api/jobs/" + batch_id).get_json()
        if view["status"] != "running":
            return view
        assert time.monotonic() < end, view
        time.sleep(0.05)


# ---------------------------------------------------------------------------
# P11-D [표본 자동 찍기]
# ---------------------------------------------------------------------------

def test_자동_찍기는_레시피를_바꾸고_점을_넣어_다시_분석하며_기록은_한_건이다(api, scenes):
    pid, other = _open(api, scenes, "회색 (1).tif", "회색 (5).tif")
    api.load(pid)
    api.analyze(pid)
    assert _codes(api, pid) == ["large_object"] and len(api.result(pid)["rows"]) == 1
    before = api.info(pid)
    resp = _suggest(api, pid)
    assert resp.status_code == 202, resp.get_json()
    body = resp.get_json()
    assert set(body) == {"ok", "image_id", "version", "status", "job_id", "points", "suggestion", "recipe",
                         "recipe_id", "recipes", "changed_images", "image"}
    assert body["ok"] is True and body["recipe_id"] == "seed_shape_samples"
    assert [(p["category"], p["role"]) for p in body["points"]] == [("배경", "배경 1"), ("배경", "배경 2"), ("낟알", "낟알")]
    # 재수정 3차: 규칙 S3, 기록에 낟알 점 수(n_grains)가 더해짐(docs/DECISIONS.md 재수정 3차 H11)
    assert body["suggestion"] == {"rule": "S3", "start_color": body["suggestion"]["start_color"],
                                  "threshold": body["suggestion"]["threshold"], "n_backgrounds": 2, "n_grains": 1}
    assert set(body["changed_images"]) == {pid, other}
    view = api.job(body["job_id"])
    assert view["status"] == "done"
    info = api.info(pid)
    assert info["settings"]["recipe"] == "seed_shape_samples"
    samples = info["settings"]["samples"]
    assert [(c["name"], len(c["points"])) for c in samples] == [("배경", 2), ("낟알", 1)]
    for c in samples:
        for p in c["points"]:
            assert p["origin"] == AUTO and p["rule"] == "S3" and p["image_id"] == pid and p["image"] == "회색 (1).tif"
            assert p["n_backgrounds"] == 2 and p["n_grains"] == 1 and len(p["start_color"]) == 3 and p["role"] in ("배경 1", "배경 2", "낟알")
    # 기록 한 건: 되돌리기 한 번이면 앞 상태(종자 형태, 결과 그대로)
    assert info["history"]["undo_text"] == SS.SUGGEST_HISTORY_TEXT
    n_rows = len(api.result(pid)["rows"])
    assert n_rows > 30 and "large_object" not in _codes(api, pid)
    assert api.get("/api/state").get_json()["recipe_id"] == "seed_shape_samples"
    # 분석 전 다른 사진도 지금 레시피·표본을 따릅니다(표본색 찍기와 같은 규칙)
    assert api.info(other)["settings"]["recipe"] == "seed_shape_samples"
    u = api.undo(pid)
    assert u.status_code == 200, u.get_json()
    back = api.info(pid)
    assert back["settings"]["recipe"] == before["settings"]["recipe"] == "seed_shape" and back["status"] == "analyzed"
    assert back["history"]["redo_text"] == SS.SUGGEST_HISTORY_TEXT
    assert len(api.result(pid)["rows"]) == 1 and _codes(api, pid) == ["large_object"]
    # 세션의 지금 레시피는 되돌리지 않습니다(레시피 바꾸기와 같은 규칙)
    assert api.get("/api/state").get_json()["recipe_id"] == "seed_shape_samples"
    r = api.undo(pid, "redo")
    assert r.status_code == 200, r.get_json()
    assert api.info(pid)["settings"]["samples"] == samples and len(api.result(pid)["rows"]) == n_rows


def test_이미_표본색_종자_형태면_설정은_두고_점만_바꾼다(api, scenes):
    (pid,) = _open(api, scenes, "회색 (1).tif")
    assert put_recipe(api, "seed_shape_samples", pid).status_code == 200
    api.load(pid)
    assert samples_req(api, pid, "add_point", category="배경", x=10, y=10).status_code == 200
    assert samples_req(api, pid, "add_point", category="낟알", x=300, y=300).status_code == 200
    body = api.post("/api/images/%s/analyze" % pid, {"base_version": api.version(pid),
                                                    "settings": {"min_area_mm2": 0.2}})
    api.done(body)
    resp = _suggest(api, pid)
    assert resp.status_code == 202, resp.get_json()
    api.job(resp.get_json()["job_id"])
    info = api.info(pid)
    assert info["settings"]["given"]["min_area_mm2"] == 0.2
    pts = [p for c in info["settings"]["samples"] for p in c["points"]]
    assert all(p["origin"] == AUTO for p in pts) and len(pts) == 3


def test_찍지_못하면_상태를_바꾸지_않고_까닭과_할_일을_돌려준다(api, scenes):
    (pid,) = _open(api, scenes, "빈 (3).tif")
    api.load(pid)
    before = api.info(pid)
    resp = _suggest(api, pid)
    assert resp.status_code == 200
    body = resp.get_json()
    assert body == {"ok": False, "image_id": pid, "version": before["version"], "status": before["status"],
                    "job_id": None, "reason_code": "uniform",
                    "message": "사진 전체가 거의 한 색이라 배경과 물체를 가를 임계값을 정하지 못했습니다.",
                    "advice": "손으로 찍어 주십시오."}
    after = api.info(pid)
    assert after == before
    assert api.get("/api/state").get_json()["recipe_id"] != "seed_shape_samples"


@pytest.mark.parametrize("recipe", ["leaf_shape", "leaf_lesion", "embryo_area", "stem_section"])
def test_종자_레시피가_아니거나_부분_영역_레시피면_받지_않는다(tmp_path, scenes, recipe):
    from tests.unit.batch_scenes import client
    api = client(tmp_path)                    # 부분 영역 레시피(배 면적비·줄기 단면)가 있는 세션
    (pid,) = _open(api, scenes, "회색 (1).tif")
    assert put_recipe(api, recipe, pid).status_code == 200
    api.load(pid)
    resp = _suggest(api, pid)
    assert resp.status_code == 400 and resp.get_json()["error"]["code"] == "suggest_not_seed"
    assert resp.get_json()["error"]["message"] == SS.TEXT["suggest_not_seed"][0]


def test_종자_색_비율_레시피에서는_받지_않는다(api, scenes):
    """재수정 1차(독립 검증 V11UI-05, docs/DECISIONS.md F11-5, S11-1 을 바꿈): 예전에는 202 로 받아 '종자 형태(표본색)'으로 바꿨고
    색 범주·평균색 열이 말없이 사라졌습니다. 계획 '잎·색 레시피에서는 두지 않음'대로 400 suggest_not_seed 입니다."""
    (pid,) = _open(api, scenes, "회색 (1).tif")
    assert put_recipe(api, "seed_color", pid).status_code == 200
    api.load(pid)
    resp = _suggest(api, pid)
    assert resp.status_code == 400 and resp.get_json()["error"]["code"] == "suggest_not_seed"
    assert api.info(pid)["settings"]["recipe"] == "seed_color"


def test_읽지_않은_사진_옛_판_번호는_거절한다(api, scenes):
    a, b = _open(api, scenes, "회색 (1).tif", "회색 (5).tif")
    api.load(a)
    resp = _suggest(api, b, base_version=api.version(b))
    assert resp.status_code == 409 and resp.get_json()["error"]["code"] == "not_loaded"
    resp = _suggest(api, a, base_version=api.version(a) - 1)
    assert resp.status_code == 409 and resp.get_json()["error"]["code"] == "version_conflict"
    resp = api.post("/api/images/nope/suggest-samples", {"base_version": 0})
    assert resp.status_code == 404


def test_모두_분석하는_동안에는_받지_않는다():
    from plantimg.app.server import BATCH_BLOCKED_ROUTES
    assert ("POST", "/api/images/<image_id>/suggest-samples") in BATCH_BLOCKED_ROUTES


def test_큰_물체가_테두리로_빠졌으면_뺀_물체_보기를_권한다(api, scenes):
    (pid,) = _open(api, scenes, "모서리 (6).tif")
    api.load(pid)
    api.analyze(pid)
    r = api.result(pid)
    [w] = [w for w in r["warnings"] if w["code"] == "large_object"]
    assert r["rows"] == [] and w["details"]["labels"] == [] and w["details"]["edge_excluded"]
    assert SS.LARGE_EDGE_ONLY_SENTENCE in w["advice"]
    assert "윤곽선" not in w["advice"]
    # 물체가 남은 사진은 예전 권고 그대로
    (q,) = _open(api, scenes, "회색 (1).tif")
    api.load(q)
    api.analyze(q)
    [w2] = [w for w in api.result(q)["warnings"] if w["code"] == "large_object"]
    assert SS.LARGE_EDGE_ONLY_SENTENCE not in w2["advice"]


# ---------------------------------------------------------------------------
# P11-E [제안 값으로 다시 분석]
# ---------------------------------------------------------------------------

def test_제안_값으로_다시_분석하면_최소_면적만_바뀌고_기록이_남는다(api, scenes):
    (pid,) = _open(api, scenes, "점 (4).tif")
    api.load(pid)
    api.analyze(pid)
    r = api.result(pid)
    [w] = [w for w in r["warnings"] if w["code"] == "many_small_objects"]
    d = w["details"]
    assert len(r["rows"]) == 260 and d["suggested_min_area_mm2"] == 1.5
    api.analyze(pid, min_area_suggestion=True)
    r2 = api.result(pid)
    assert len(r2["rows"]) == 60 and "many_small_objects" not in [x["code"] for x in r2["warnings"]]
    assert api.info(pid)["settings"]["given"] == {"min_area_mm2": 1.5}
    img = api.session.images[pid]
    origin = img.settings["min_area_origin"]
    assert origin == {"min_area_origin": MIN_AREA_ORIGIN_SUGGESTED, "reference_rank": 10, "reference_area_px": 240,
                      "suggested_min_area_px": d["suggested_min_area_px"], "suggested_min_area_mm2": 1.5,
                      "image": "점 (4).tif"}
    # 내보내기: 시트 3 과 json 에 기록
    out = api.done(api.post("/api/export", {}))
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        rec = json.load(f)
    assert rec["images"][0]["min_area_origin"] == origin
    rows = _sheet3(out["folder"])
    assert ("점 (4).tif", "최소 면적 정한 방법",
            "%s · '점 (4).tif'의 10번째로 큰 물체 넓이 240 px 에서 셈" % MIN_AREA_ORIGIN_SUGGESTED) in rows
    # 손으로 최소 면적을 바꾸면 기록이 사라집니다. 다른 설정만 바꾸면 남습니다
    api.analyze(pid, settings={"split": True})
    assert api.session.images[pid].settings["min_area_origin"] == origin
    api.analyze(pid, settings={"min_area_mm2": 2.0})
    assert "min_area_origin" not in api.session.images[pid].settings


def test_제안_값이_없으면_거절한다(api, scenes):
    (pid,) = _open(api, scenes, "짙은 (2).tif")
    api.load(pid)
    resp = api.post("/api/images/%s/analyze" % pid, {"base_version": api.version(pid), "min_area_suggestion": True})
    assert resp.status_code == 400 and resp.get_json()["error"]["code"] == "no_min_area_suggestion"
    api.analyze(pid)
    resp = api.post("/api/images/%s/analyze" % pid, {"base_version": api.version(pid), "min_area_suggestion": True})
    assert resp.status_code == 400 and resp.get_json()["error"]["code"] == "no_min_area_suggestion"
    resp = api.post("/api/images/%s/analyze" % pid, {"base_version": api.version(pid), "min_area_suggestion": 1})
    assert resp.status_code == 400 and resp.get_json()["error"]["code"] == "bad_settings"


def _sheet3(folder):
    import openpyxl
    wb = openpyxl.load_workbook(os.path.join(folder, "개체별_결과.xlsx"), read_only=True)
    try:
        ws = wb.worksheets[2]
        return [tuple(c.value for c in row[:3]) for row in ws.iter_rows(min_row=2)]
    finally:
        wb.close()


# ---------------------------------------------------------------------------
# P11-G 모두 분석의 '사진마다 표본 자동 찍기'
# ---------------------------------------------------------------------------

def _suggested_template(api, scenes):
    ids = _open(api, scenes, "짙은 (2).tif", "회색 (5).tif", "회색 (1).tif", "빈 (3).tif")
    tpl = ids[1]
    api.load(tpl)
    resp = _suggest(api, tpl)
    api.job(resp.get_json()["job_id"])
    return ids, tpl


def test_계획의_선택은_표본색_종자_형태에서만_있고_기본값은_틀의_점이_자동인지로_정한다(api, scenes):
    ids = _open(api, scenes, "짙은 (2).tif", "회색 (5).tif")
    api.load(ids[0])
    api.analyze(ids[0])
    plan = api.get("/api/batch/plan?image_id=%s" % ids[0]).get_json()
    assert "suggest_each" not in plan
    resp = api.post("/api/batch", {"image_id": ids[0], "base_version": api.version(ids[0]),
                                   "image_ids": [ids[1]], "suggest_each": True})
    assert resp.status_code == 400 and resp.get_json()["error"]["code"] == "batch_suggest_unavailable"
    resp = _suggest(api, ids[0])
    api.job(resp.get_json()["job_id"])
    plan = api.get("/api/batch/plan?image_id=%s" % ids[0]).get_json()
    assert plan["suggest_each"]["default"] is True
    assert set(plan["suggest_each"]["plan"]) == {"targets", "already", "cannot", "busy", "recipe_change"}
    # 손으로 점을 하나 더하면(사용자 점) 기본은 끔
    assert samples_req(api, ids[0], "add_point", category="낟알", x=5, y=5).status_code == 200
    plan = api.get("/api/batch/plan?image_id=%s" % ids[0]).get_json()
    assert plan["suggest_each"]["default"] is False
    resp = api.post("/api/batch", {"image_id": ids[0], "base_version": api.version(ids[0]), "image_ids": [ids[1]],
                                   "suggest_each": "예"})
    assert resp.status_code == 400 and resp.get_json()["error"]["code"] == "bad_batch_body"


def test_선택을_끄면_예전처럼_틀의_점을_쓰고_새_키가_없다(api, scenes):
    ids, tpl = _suggested_template(api, scenes)
    plan = api.get("/api/batch/plan?image_id=%s" % tpl).get_json()
    targets = [x["id"] for x in plan["targets"] + plan["cannot"]]
    resp = api.post("/api/batch", {"image_id": tpl, "base_version": api.version(tpl), "image_ids": targets,
                                   "suggest_each": False})
    assert resp.status_code == 202, resp.get_json()
    view = _wait_batch(api, resp.get_json()["batch_id"])
    assert "suggest" not in view["batch"]
    for iid in ids:
        info = api.info(iid)
        assert all(p["image_id"] == tpl for c in info["settings"]["samples"] for p in c["points"])
        assert "suggest_failed" not in [w["code"] for w in api.result(iid)["warnings"]]
    assert all("suggest_failed" not in img for img in api.get("/api/state").get_json()["images"])


def test_선택을_켜면_사진마다_찍고_못_찍은_사진은_틀의_점과_주의(api, scenes):
    ids, tpl = _suggested_template(api, scenes)
    plan = api.get("/api/batch/plan?image_id=%s" % tpl).get_json()
    on = plan["suggest_each"]["plan"]
    targets = [x["id"] for x in on["targets"] + on["cannot"]]
    assert set(targets) == set(ids) - {tpl}
    resp = api.post("/api/batch", {"image_id": tpl, "base_version": api.version(tpl), "image_ids": targets,
                                   "suggest_each": True})
    assert resp.status_code == 202, resp.get_json()
    view = _wait_batch(api, resp.get_json()["batch_id"])
    blank = ids[3]
    assert view["batch"]["suggest"] == {"each": True, "failed": [
        {"id": blank, "name": "빈 (3).tif", "code": "uniform",
         "reason": "사진 전체가 거의 한 색이라 배경과 물체를 가를 임계값을 정하지 못했습니다."}]}
    for iid in ids[:3]:
        pts = [p for c in api.info(iid)["settings"]["samples"] for p in c["points"]]
        assert pts and all(p["image_id"] == iid and p["origin"] == AUTO for p in pts)
    assert len(api.result(ids[0])["rows"]) == 40 and api.result(ids[0])["warnings"] == []
    pts = [p for c in api.info(blank)["settings"]["samples"] for p in c["points"]]
    assert all(p["image_id"] == tpl for p in pts)
    [w] = [w for w in api.result(blank)["warnings"] if w["code"] == "suggest_failed"]
    assert w["kind"] == "주의" and w["banner"] == SS.SUGGEST_BATCH_FAILED_BANNER
    assert w["advice"] == SS.SUGGEST_BATCH_FAILED_ADVICE % "회색 (5).tif"
    briefs = {img["id"]: img for img in api.get("/api/state").get_json()["images"]}
    assert briefs[blank]["suggest_failed"] is True
    assert all("suggest_failed" not in briefs[i] for i in ids[:3])
    # 다시 계획을 받으면 모두 '이미 같은 설정'
    again = api.get("/api/batch/plan?image_id=%s" % tpl).get_json()["suggest_each"]["plan"]
    assert again["targets"] == [] and {x["id"] for x in again["already"]} == set(ids)
    # 내보내기 기록: 사진마다 sample_suggestion, 시트 3 줄
    out = api.done(api.post("/api/export", {}))
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        rec = json.load(f)
    by = {im["name"]: im for im in rec["images"]}
    assert by["짙은 (2).tif"]["sample_suggestion"] == {"mode": "each", "ok": True}
    assert "sample_suggestion" not in by["회색 (5).tif"]
    assert by["빈 (3).tif"]["sample_suggestion"]["template_image"] == "회색 (5).tif"
    rows = _sheet3(out["folder"])
    assert ("짙은 (2).tif", "모두 분석의 사진마다 표본 자동 찍기", "이 사진에서 찍음") in rows
    assert ("빈 (3).tif", "모두 분석의 사진마다 표본 자동 찍기",
            "찍지 못해 '회색 (5).tif' 사진의 표본으로 분석함(사진 전체가 거의 한 색이라 배경과 물체를 가를 임계값을 "
            "정하지 못했습니다.)") in rows
    rule_rows = [r for r in rows if r[1] == "표본 자동 찍기"]
    assert {r[0] for r in rule_rows} == {"짙은 (2).tif", "회색 (5).tif", "회색 (1).tif", "빈 (3).tif"}
    point_rows = [r for r in rows if r[1] == "표본색: 배경"]
    assert all(" · 자동 제안" in r[2] for r in point_rows)


# ---------------------------------------------------------------------------
# P11-H 기록: 쓰지 않으면 예전과 같은 키
# ---------------------------------------------------------------------------

def test_기능을_쓰지_않은_내보내기에는_새_키와_줄이_없다(api, scenes):
    """손으로 찍은 점(엔진이 고른 자리를 손으로 찍듯 넣음)만 쓴 사진: 점에 origin 이 없고, 시트 3 에 새 줄이 없습니다."""
    from plantimg.segment import suggest_samples
    from plantimg.api import read_image
    (pid,) = _open(api, scenes, "짙은 (2).tif")
    assert put_recipe(api, "seed_shape_samples", pid).status_code == 200
    api.load(pid)
    found = suggest_samples(read_image(scenes["짙은 (2).tif"]))
    for p in found["points"]:
        assert samples_req(api, pid, "add_point", category=p["category"], x=p["x"], y=p["y"]).status_code == 200
    api.analyze(pid)
    out = api.done(api.post("/api/export", {}))
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        rec = json.load(f)
    im = rec["images"][0]
    assert "min_area_origin" not in im and "sample_suggestion" not in im
    assert all("origin" not in p for c in im["samples"] for p in c["points"])
    rows = _sheet3(out["folder"])
    labels = {r[1] for r in rows}
    assert not labels & {"표본 자동 찍기", "최소 면적 정한 방법", "모두 분석의 사진마다 표본 자동 찍기"}
    assert all(" · 사용자" not in str(r[2]) and " · 자동 제안" not in str(r[2]) for r in rows)
    brief = api.get("/api/state").get_json()["images"][0]
    assert "suggest_failed" not in brief


def test_자동_점과_손으로_찍은_점이_섞이면_손_점에_사용자를_적는다(api, scenes):
    (pid,) = _open(api, scenes, "회색 (1).tif")
    api.load(pid)
    resp = _suggest(api, pid)
    api.job(resp.get_json()["job_id"])
    assert samples_req(api, pid, "add_point", category="배경", x=3, y=3).status_code == 200
    api.analyze(pid)
    out = api.done(api.post("/api/export", {}))
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        rec = json.load(f)
    origins = [p.get("origin") for c in rec["images"][0]["samples"] for p in c["points"]]
    assert sorted(origins) == sorted([AUTO, AUTO, AUTO, "사용자"])
    rows = _sheet3(out["folder"])
    [bg] = [r for r in rows if r[1] == "표본색: 배경"]
    assert bg[2].count(" · 자동 제안") == 2 and bg[2].count(" · 사용자") == 1
