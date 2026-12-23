"""Phase 6 부분 영역: 화면 서버 시험(DESIGN_P6 7.4).

세션은 p5_helpers.make_client 를 쓰지 않고 이 파일의 part_client 로 Session(part_recipes=True, regions_dir=tmp/영역)
을 만듭니다(기존 helper 는 고치지 않음). 장면은 tools/phase6_scenes.py 의 합성 장면입니다(실제 사진이 아닙니다).
"""

import importlib.util
import json
import math
import os
import shutil
import sys
import threading
import time

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_app_api import COOKIE, PORT, TOKEN, WAIT_S, Api, assert_error  # noqa: E402

from plantimg.app import regions as region_files  # noqa: E402
from plantimg.app.jobs import JobQueue  # noqa: E402
from plantimg.app.server import create_app  # noqa: E402
from plantimg.app.session import Session  # noqa: E402
from plantimg.app.store import unpack_labels  # noqa: E402

EMBRYO_KEYS = ["part:embryo_area", "part:embryo_pct", "part:embryo_rest_pct", "part:embryo_feret",
               "part:embryo_minferet"]
LUMEN_KEYS = ["part:outer_area", "part:lumen_area", "part:lumen_pct", "part:wall_area", "part:wall_thickness"]
SG_KEYS = ["SG_L", "SG_W", "SG_LWR", "SG_AS", "SG_PL", "SG_CS"]

# 설계 4.3 의 글(시험 안에 따로 적어 견줌)
TEXT = {
    "not_part_recipe": (409, "이 사진의 레시피는 부분 영역을 재지 않습니다.", "'배 면적비' 레시피를 고른 뒤 그려 주십시오."),
    "regions_not_for_lumen": (409, "줄기 단면은 강을 자동으로 찾으므로 영역을 그리지 않습니다.",
                              "강이 이상하면 구멍 메우기가 꺼져 있는지 확인하고 다시 분석해 주십시오."),
    "bad_region_action": (400, "영역 요청의 종류를 알 수 없습니다.", "화면을 새로 고친 뒤 다시 해 주십시오."),
    "bad_part_source": (400, "배 재는 법은 '색으로'나 '직접 그리기'여야 합니다.", "화면을 새로 고친 뒤 다시 골라 주십시오."),
    "draw_not_chosen": (409, "지금은 배를 색으로 잽니다.", "[직접 그리기]를 고른 뒤 그려 주십시오."),
    "region_bad_points": (400, "영역의 꼭짓점 목록이 맞지 않습니다.", "다각형을 다시 그려 주십시오."),
    "region_too_few_points": (400, "꼭짓점이 3개보다 적어 영역을 닫을 수 없습니다.", "꼭짓점을 3개 이상 찍은 뒤 닫아 주십시오."),
    "region_too_many_points": (400, "꼭짓점이 1000개보다 많습니다.", "영역을 나눠 그려 주십시오."),
    "region_point_outside": (400, "사진 밖에 찍은 꼭짓점이 있습니다.", "사진 안에서만 꼭짓점을 찍어 주십시오."),
    "region_self_cross": (400, "다각형의 변이 서로 엇갈렸습니다.", "변이 엇갈리지 않게 다시 그려 주십시오."),
    "region_empty": (400, "다각형 안에 든 픽셀이 없습니다.", "조금 더 크게 그려 주십시오."),
    "region_flat": (400, "꼭짓점이 모두 한 직선 위에 있어 다각형에 넓이가 없습니다.", "배 둘레를 따라 꼭짓점을 찍어 주십시오."),
    "region_no_object": (400, "그린 영역이 어느 물체와도 겹치지 않습니다.", "배를 잴 낟알 위에 그려 주십시오."),
    "region_on_excluded": (400, "프로그램이 뺀 물체(사진 테두리에 닿음·작음) 위에는 영역을 그릴 수 없습니다.",
                           "그 낟알을 재려면 가장자리 물체 제외나 최소 면적을 바꿔 다시 분석한 뒤 그려 주십시오."),
    "parts_recipe_stale": (409, "지금 고른 레시피가 이 결과를 낸 레시피와 다릅니다.", "다시 분석한 뒤 영역을 그리거나 지워 주십시오."),
    "too_many_regions": (409, "이 사진의 영역이 2000개입니다. 더 그릴 수 없습니다.", "필요 없는 영역을 지운 뒤 그려 주십시오."),
    "unknown_region": (400, "그 영역을 찾지 못했습니다.", "화면을 새로 고친 뒤 다시 해 주십시오."),
    "part_category_fixed": (400, "'%s' 범주는 배 면적비에 쓰므로 이름을 바꾸거나 지울 수 없습니다.", "다른 범주를 고쳐 주십시오."),
}


def fail(resp, code, arg=None):
    status, message, advice = TEXT[code]
    body = assert_error(resp, status, code)
    if arg is not None:
        message = message % arg
    assert body["error"]["message"] == message and body["error"]["advice"] == advice
    return body


# ---------------------------------------------------------------------------
# 도움 함수
# ---------------------------------------------------------------------------

def load_tool():
    spec = importlib.util.spec_from_file_location("plantimg_phase6_scenes", os.path.join(ROOT, "tools",
                                                                                         "phase6_scenes.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def scenes(tmp_path_factory):
    base = str(tmp_path_factory.mktemp("부분 영역 장면"))
    return load_tool().make(base)


def part_client(tmp_path, jobs=None, regions_dir="영역", name="결과"):
    kw = {"jobs": jobs} if jobs is not None else {}
    rdir = None if regions_dir is None else (regions_dir if os.path.isabs(regions_dir)
                                              else os.path.join(str(tmp_path), regions_dir))
    session = Session(results_dir=os.path.join(str(tmp_path), name), app_info={"program": "plantimg", "version": "시험"},
                      memory_probe=lambda: None, part_recipes=True, regions_dir=rdir, **kw)
    app = create_app(token=TOKEN, cookie=COOKIE, port=PORT, session=session, reveal=None, dialog_runner=None,
                     dialog_platform="linux", run_id="시험")
    return Api(app)


@pytest.fixture
def api(tmp_path):
    a = part_client(tmp_path)
    yield a
    a.session.close()


def put_recipe(api, recipe, image_id):
    return api.put("/api/recipe", {"recipe": recipe, "image_id": image_id, "base_version": api.version(image_id)})


def samples_req(api, image_id, action, **body):
    body = dict(body, action=action, base_version=api.version(image_id))
    return api.post("/api/images/%s/samples" % image_id, body)


def pick(api, image_id, points, order):
    for name in order:
        x, y = points[name]
        r = samples_req(api, image_id, "add_point", category=name, x=x, y=y)
        assert r.status_code == 200, r.get_json()
        body = r.get_json()
    return body


def regions_req(api, image_id, action, base_version=None, **body):
    body = dict(body, action=action)
    body["base_version"] = api.version(image_id) if base_version is None else base_version
    return api.post("/api/images/%s/regions" % image_id, body)


def ok(resp):
    assert resp.status_code == 200, resp.get_json()
    return resp.get_json()


def open_part(api, path, recipe, order, points, analyze=True):
    (pid,) = api.open(path)
    assert put_recipe(api, recipe, pid).status_code == 200
    api.load(pid)
    pick(api, pid, points, order)
    if analyze:
        api.analyze(pid)
    return pid


def embryo_color(api, scenes, analyze=True):
    t = scenes["color"]
    return open_part(api, t["path"], "embryo_area", ["배경", "배유", "배"], t["points"], analyze)


def embryo_draw(api, scenes, analyze=True, source=True):
    """'배 낟알(그리기)': 배경·배유만 찍고 '직접 그리기'로 바꾼 뒤 분석('배' 표본 없음)."""
    t = scenes["draw"]
    pid = open_part(api, t["path"], "embryo_area", ["배경", "배유"], t["points"], analyze=False)
    if source:
        ok(regions_req(api, pid, "set_source", source="draw"))
    if analyze:
        api.analyze(pid)
    return pid


def img_of(api, pid):
    return api.session.images[pid]


def labels_of(api, pid):
    img = img_of(api, pid)
    return unpack_labels(img.archives[img.analysis]["packed"])


def centre_mask(points, shape):
    """기준 함수(무차별): 픽셀 중심 (c+0.5, r+0.5) 이 다각형 안(짝홀, 반열림)인 픽셀."""
    h, w = shape
    yy, xx = np.mgrid[0:h, 0:w]
    px, py = xx + 0.5, yy + 0.5
    inside = np.zeros(shape, bool)
    pts = [(float(x), float(y)) for x, y in points]
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if y1 == y2:
            continue
        cond = (y1 <= py) != (y2 <= py)
        xc = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
        inside ^= cond & (px < xc)
    return inside


def label_at(labels, xy):
    x, y = xy
    return int(labels[int(y), int(x)])


def expected_values(labels, mask, label, mm):
    obj = labels == label
    e = int((mask & obj).sum())
    n = int(obj.sum())
    return {"part:embryo_area": float(e) * mm * mm, "part:embryo_pct": e / n * 100.0,
            "part:embryo_rest_pct": e / (n - e) * 100.0}


# ---------------------------------------------------------------------------
# 상태·배 색으로
# ---------------------------------------------------------------------------

def test_상태의_레시피_순서와_parts_와_영역_폴더(api, tmp_path):
    st = api.get("/api/state").get_json()
    assert [r["id"] for r in st["recipes"]] == ["seed_shape", "seed_color", "leaf_shape", "leaf_lesion",
                                                 "seed_shape_samples", "embryo_area", "stem_section"]   # Phase 11 P11-C
    views = {r["id"]: r for r in st["recipes"]}
    assert views["embryo_area"]["parts"]["kind"] == "embryo" and views["embryo_area"]["parts"]["category"] == "배"
    assert views["stem_section"]["parts"]["kind"] == "lumen"
    for rid in ("seed_shape", "seed_color", "leaf_shape", "leaf_lesion"):
        assert "parts" not in views[rid]
    assert st["regions_dir"] == os.path.join(str(tmp_path), "영역")


def test_배_색으로_열_자리와_값(api, scenes):
    pid = embryo_color(api, scenes)
    res = api.result(pid)
    keys = [c["key"] for c in res["columns"]]
    i = keys.index("Y")
    # R1(2026-12-20): 배·배유 색 범주 열을 내지 않습니다. 범주 열이 없으면 cat_bg_px 도 없습니다(Phase 5 규칙)
    assert keys[i + 1:] == EMBRYO_KEYS + SG_KEYS
    assert "cat_pct:배" not in keys and "cat_px:배" not in keys
    cols = {c["key"]: c for c in res["columns"]}
    assert cols["part:embryo_pct"]["file_name"] == "배면적비_%" and cols["part:embryo_area"]["file_name"] == "배면적_mm2"
    assert cols["part:embryo_pct"]["source"] == "part" and cols["part:embryo_pct"]["unit"] == "%"
    assert res["parts"]["kind"] == "embryo" and res["parts"]["source"] == "color"
    assert res["categories"] and res["category_overlay"]          # Phase 5 범주 칠은 그대로(C-03)
    labels = labels_of(api, pid)
    by_label = {r["label"]: r for r in res["rows"]}
    for g in scenes["color"]["grains"]:
        lab = label_at(labels, g["center"])
        v = by_label[lab]["values"]
        assert v["part:embryo_pct"] == pytest.approx(g["embryo_pct"], abs=1e-9)
        assert v["part:embryo_rest_pct"] == pytest.approx(g["rest_pct"], abs=1e-9)
        assert by_label[lab]["part"]["has_part"] is True
    assert res["parts"]["counts"]["with_part"] == 3


def test_GET_은_상태를_바꾸지_않는다(api, scenes):
    pid = embryo_color(api, scenes, analyze=False)
    v = api.version(pid)
    for _ in range(3):
        api.info(pid)
        api.get("/api/images/%s/result" % pid)
    assert api.version(pid) == v and img_of(api, pid).part_source is None


# ---------------------------------------------------------------------------
# 직접 그리기
# ---------------------------------------------------------------------------

def test_set_source_draw_와_add_와_되돌리기(api, scenes, tmp_path):
    pid = embryo_color(api, scenes)
    v = api.version(pid)
    status = api.info(pid)["status"]
    b = ok(regions_req(api, pid, "set_source", source="draw"))
    assert b["version"] == v + 1 and b["done_text"] == "배 재는 법: 직접 그리기" and b["changed"] == ["part_source"]
    assert b["status"] == status and b.get("job_id") is None
    assert b["missing"] == []
    assert all(val is None for row in b["values"].values() for val in row.values())
    assert "regions_missing" in [w["code"] for w in b["parts"]["warnings"]]
    # 같은 값이면 바뀐 것 없음
    b2 = ok(regions_req(api, pid, "set_source", source="draw"))
    assert b2["changed"] == [] and b2["version"] == b["version"]
    # add: 정수 꼭짓점 직사각형
    rect = scenes["draw"]["rects"][0]
    b = ok(regions_req(api, pid, "add", points=rect["points"]))
    labels = labels_of(api, pid)
    lab = label_at(labels, rect["center"])
    mask = centre_mask(rect["points"], labels.shape)
    assert int(mask.sum()) == rect["area_px"]
    mm = api.result(pid)["scale"]["mm_per_px"]
    want = expected_values(labels, mask, lab, mm)
    got = b["values"][str(lab)]
    for k, val in want.items():
        assert got[k] == pytest.approx(val, rel=1e-12)
    assert b["done_text"] == "%d번 영역 그리기" % lab and b["changed"] == ["regions"]
    assert b["region_clip"] == {"filled_px": rect["area_px"], "kept_px": rect["area_px"], "others_px": 0}
    (reg,) = b["regions"]
    assert reg["id"] == "r1" and reg["object"] == lab
    assert b["region_file"]["state"] == "saved"
    sha = img_of(api, pid).sha256
    path = os.path.join(str(tmp_path), "영역", "배 낟알(색).png_%s.json" % sha[:12])
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert "image_id" not in text
    rec = json.loads(text)
    assert rec["format"] == "plantimg.regions/1" and rec["image"]["sha256"] == sha
    assert rec["recipe"] == {"id": "embryo_area", "name": "배 면적비"} and rec["part"] == "배"
    assert rec["regions"][0]["object"] == lab and rec["regions"][0]["points"] == rect["points"]
    # 되돌리기·다시 하기
    r = api.undo(pid)
    b = ok(r)
    assert b["changed"] == ["regions"] and b["regions"] == [] and not os.path.exists(path)
    assert b["values"][str(lab)]["part:embryo_pct"] is None
    b = ok(api.undo(pid, "redo"))
    assert b["changed"] == ["regions"] and len(b["regions"]) == 1 and os.path.exists(path)
    assert b["values"][str(lab)]["part:embryo_pct"] == pytest.approx(want["part:embryo_pct"], rel=1e-12)
    # set_source 되돌리기
    ok(api.undo(pid))
    b = ok(api.undo(pid))
    assert b["changed"] == ["part_source"] and api.info(pid)["parts"]["source"] == "color"


def test_기록은_바뀐_영역만_담고_같은_객체이고_쓰기_금지(api, scenes):
    pid = embryo_draw(api, scenes)
    for rect in scenes["draw"]["rects"]:
        ok(regions_req(api, pid, "add", points=rect["points"]))
    img = img_of(api, pid)
    entry = img.undo[-1]
    assert entry["kind"] == "regions" and len(entry["items"]) == 1
    assert entry["items"][0][1] is img.regions[-1]
    for r in img.regions:
        assert r["points"].flags.writeable is False
    rid = img.regions[1]["id"]
    ok(regions_req(api, pid, "remove", region_id=rid))
    assert len(img.undo[-1]["items"]) == 1 and img.undo[-1]["items"][0][0] == 1
    b = ok(regions_req(api, pid, "clear_all"))
    assert b["done_text"] == "영역 모두 지우기(2개)" or b["done_text"].endswith("(2개)")
    assert len(img.undo[-1]["items"]) == 2 and b["regions"] == []
    ok(api.undo(pid))
    assert [r["id"] for r in img.regions] == ["r1", "r3"]


def test_오류_글(api, scenes, tmp_path):
    pid = embryo_color(api, scenes)
    fail(regions_req(api, pid, "없는 동작"), "bad_region_action")
    fail(regions_req(api, pid, "set_source", source="붓"), "bad_part_source")
    rect = scenes["draw"]["rects"][0]["points"]
    fail(regions_req(api, pid, "add", points=rect), "draw_not_chosen")
    ok(regions_req(api, pid, "set_source", source="draw"))
    fail(regions_req(api, pid, "add", points="네모"), "region_bad_points")
    fail(regions_req(api, pid, "add", points=[[1, 1], [5, 5]]), "region_too_few_points")
    fail(regions_req(api, pid, "add", points=[[i % 700, 1 + (i // 700)] for i in range(1001)]),
         "region_too_many_points")
    fail(regions_req(api, pid, "add", points=[[1, 1], [5000, 1], [1, 5]]), "region_point_outside")
    fail(regions_req(api, pid, "add", points=[[100, 100], [140, 140], [140, 100], [100, 140]]), "region_self_cross")
    fail(regions_req(api, pid, "add", points=[[100.1, 100.1], [100.3, 100.1], [100.2, 100.3]]), "region_empty")
    fail(regions_req(api, pid, "add", points=[[150, 130], [160, 140], [170, 150]]), "region_flat")    # 검증 F4
    fail(regions_req(api, pid, "add", points=[[2, 2], [20, 2], [20, 20], [2, 20]]), "region_no_object")
    fail(regions_req(api, pid, "remove", region_id="r99"), "unknown_region")
    assert_error(regions_req(api, pid, "add", points=rect, base_version=0), 409, "version_conflict")
    r = api.post("/api/images/%s/regions" % pid, {"action": "add", "points": rect})
    assert_error(r, 400, "no_version")
    # 종자 형태 사진
    (sid,) = api.open(scenes["stem"]["path"])
    assert put_recipe(api, "seed_shape", sid).status_code == 200
    api.load(sid)
    api.analyze(sid)
    fail(regions_req(api, sid, "set_source", source="draw"), "not_part_recipe")
    fail(regions_req(api, sid, "add", points=rect), "not_part_recipe")
    # 분석 전
    (did,) = api.open(scenes["draw"]["path"])
    assert put_recipe(api, "embryo_area", did).status_code == 200
    assert_error(regions_req(api, did, "add", points=rect), 409, "not_analyzed")


def test_범주_배는_바꾸거나_지울_수_없다_그리고_missing(api, scenes):
    pid = embryo_draw(api, scenes, analyze=False, source=False)
    b = api.info(pid)
    assert b["settings"]["samples_missing"] == ["배"]
    fail(samples_req(api, pid, "rename_category", category="배", name="쌀눈"), "part_category_fixed", "배")
    fail(samples_req(api, pid, "remove_category", category="배"), "part_category_fixed", "배")
    b = ok(regions_req(api, pid, "set_source", source="draw"))
    assert b["missing"] == [] and b["settings"]["samples_missing"] == []
    assert api.info(pid)["settings"]["samples_missing"] == []
    b = ok(regions_req(api, pid, "set_source", source="color"))
    assert b["missing"] == ["배"] and b["settings"]["samples_missing"] == ["배"]
    ok(regions_req(api, pid, "set_source", source="draw"))
    api.analyze(pid)                                  # '배' 표본 없이 분석됩니다
    assert api.info(pid)["status"] == "analyzed"


def test_직접_그리기_배_표본_없이_분석하고_내보내기(api, scenes):
    pid = embryo_draw(api, scenes)
    rect = scenes["draw"]["rects"][1]
    b = ok(regions_req(api, pid, "add", points=rect["points"]))
    lab = b["regions"][0]["object"]
    out = api.done(api.post("/api/export", {}))
    assert "영역/배 낟알(그리기).png_%s.json" % img_of(api, pid).sha256[:12] in out["files"]
    import csv
    with open(os.path.join(out["folder"], "개체별_결과.csv"), encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    head = rows[0]
    j = head.index("배면적비_%")
    by = {int(r[1]): r for r in rows[1:]}
    assert float(by[lab][j]) == pytest.approx(b["values"][str(lab)]["part:embryo_pct"], rel=1e-12)
    assert sum(1 for r in rows[1:] if r[j] == "") == 2
    assert "배_px" not in head and "배_비율_%" not in head and "배유_비율_%" not in head      # R1


def test_어느_레시피를_따르는지(api, scenes):
    t = scenes["draw"]
    rect = t["rects"][0]["points"]
    # 종자 형태로 분석 → 배 면적비로 바꿈(다시 분석 못 함)
    (a,) = api.open(scenes["color"]["path"])
    assert put_recipe(api, "seed_shape", a).status_code == 200
    api.load(a)
    api.analyze(a)
    assert put_recipe(api, "embryo_area", a).status_code == 200
    assert not any(c["key"].startswith("part:") for c in api.result(a)["columns"])
    ok(regions_req(api, a, "set_source", source="draw"))
    fail(regions_req(api, a, "add", points=rect), "not_part_recipe")
    # 배 면적비로 분석 → 종자 형태로 바꿈
    b = embryo_draw(api, scenes)
    ok(regions_req(api, b, "add", points=t["rects"][1]["points"]))
    # 종자 형태로 바꾸면 곧바로 다시 분석하므로(202), 표본이 모자라 다시 분석하지 못하는 종자 색 비율로 바꿔 stale 을 만듭니다
    r = put_recipe(api, "seed_color", b)
    assert r.status_code == 200, r.get_json()
    assert api.info(b)["status"] == "stale"
    assert any(c["key"].startswith("part:") for c in api.result(b)["columns"])
    fail(regions_req(api, b, "add", points=rect), "parts_recipe_stale")
    fail(regions_req(api, b, "set_source", source="color"), "not_part_recipe")
    p = api.info(b)["parts"]
    assert p["analysis_kind"] == "embryo" and p["recipe_stale"] is True


def test_판_번호와_busy(tmp_path, scenes):
    jobs = JobQueue()
    api = part_client(tmp_path, jobs=jobs)
    try:
        pid = embryo_draw(api, scenes)
        gate = threading.Event()
        jobs.submit("시험", lambda report: gate.wait(WAIT_S))
        r = api.post("/api/images/%s/analyze" % pid, {"base_version": api.version(pid), "settings": {"fill": True}})
        assert r.status_code == 202
        assert_error(regions_req(api, pid, "add", points=scenes["draw"]["rects"][0]["points"]), 409, "busy")
        gate.set()
        api.job(r.get_json()["job_id"])
    finally:
        api.session.close()


def test_주인_없는_영역과_뺀_물체_위(api, scenes):
    pid = embryo_draw(api, scenes)
    rect = scenes["draw"]["rects"][0]
    ok(regions_req(api, pid, "add", points=rect["points"]))
    # 최소 면적을 크게 해 그 낟알을 빼고 다시 분석 → 주인 없음
    api.analyze(pid, settings={"min_area_px": 40000})
    b = api.info(pid)
    assert b["parts"]["n_orphans"] == 1
    res = api.result(pid)
    assert res["parts"]["counts"]["orphans"] >= 1
    assert "region_orphan" in [w["code"] for w in res["parts"]["warnings"]]
    # 이 장면에서는 낟알이 분리 전 잡티로 지워져 '뺀 물체' 목록에 없으므로 region_no_object 입니다
    fail(regions_req(api, pid, "add", points=scenes["draw"]["rects"][1]["points"]), "region_no_object")
    b = ok(regions_req(api, pid, "clear_orphans"))
    assert b["done_text"] == "주인 없는 영역 지우기(1개)" and b["regions"] == []
    b = ok(api.undo(pid))
    assert len(b["regions"]) == 1


def test_가장자리에_닿아_뺀_물체_위는_region_on_excluded(api, tmp_path):
    import cv2
    from plantimg.api import write_image
    rgb = np.empty((240, 400, 3), np.uint8)
    rgb[:] = (25, 30, 60)
    cv2.ellipse(rgb, (200, 120), (90, 45), 0, 0, 360, (228, 214, 176), -1)
    cv2.ellipse(rgb, (20, 120), (60, 35), 0, 0, 360, (228, 214, 176), -1)     # 왼쪽 테두리에 닿음
    folder = os.path.join(str(tmp_path), "테두리 장면")
    os.makedirs(folder)
    path = os.path.join(folder, "테두리 낟알.png")
    write_image(path, rgb)
    pid = open_part(api, path, "embryo_area", ["배경", "배유"], {"배경": [380.5, 20.5], "배유": [200.5, 120.5]},
                    analyze=False)
    ok(regions_req(api, pid, "set_source", source="draw"))
    api.analyze(pid)
    res = api.result(pid)
    assert len(res["rows"]) == 1 and [e["reason"] for e in res["auto_excluded"]] == ["edge"]
    fail(regions_req(api, pid, "add", points=[[10, 110], [30, 110], [30, 130], [10, 130]]), "region_on_excluded")
    b = ok(regions_req(api, pid, "add", points=[[190, 110], [210, 110], [210, 130], [190, 130]]))
    assert b["regions"][0]["object"] == 1 and b["region_clip"]["kept_px"] == 400


# ---------------------------------------------------------------------------
# 영역 파일
# ---------------------------------------------------------------------------

def test_다시_열면_영역을_읽고_draw_로_시작한다(tmp_path, scenes):
    a1 = part_client(tmp_path)
    try:
        pid = embryo_draw(a1, scenes)
        for rect in scenes["draw"]["rects"]:
            ok(regions_req(a1, pid, "add", points=rect["points"]))
    finally:
        a1.session.close()
    a2 = part_client(tmp_path, name="결과 둘")
    try:
        (pid,) = a2.open(scenes["draw"]["path"])
        assert put_recipe(a2, "embryo_area", pid).status_code == 200
        a2.load(pid)
        p = a2.info(pid)["parts"]
        assert p["region_file"]["state"] == "loaded" and p["n_regions"] == 3 and p["source"] == "draw"
        assert p["region_file"]["message"] == "저장해 둔 영역 3개를 읽었습니다. 배 재는 법을 '직접 그리기'로 두었습니다."
        pick(a2, pid, scenes["draw"]["points"], ["배경", "배유"])
        a2.analyze(pid)
        b = ok(regions_req(a2, pid, "add", points=[[300, 195], [320, 195], [320, 215], [300, 215]]))
        assert b["regions"][-1]["id"] == "r4"
    finally:
        a2.session.close()


def write_record(folder, name, sha, regions, shape=(420, 760)):
    os.makedirs(folder, exist_ok=True)
    rec = {"format": "plantimg.regions/1", "image": {"name": name, "sha256": sha, "width": shape[1],
                                                       "height": shape[0]},
           "regions": regions}
    path = os.path.join(folder, "%s_%s.json" % (name, sha[:12]))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False)
    return path


def sha_of(path):
    import hashlib
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def test_mismatch_blocked_failed(tmp_path, scenes):
    t = scenes["draw"]
    name = os.path.basename(t["path"])
    sha = sha_of(t["path"])
    rdir = os.path.join(str(tmp_path), "영역")
    # 이름만 같은 파일 → mismatch
    write_record(rdir, name, "0" * 64, [])
    api = part_client(tmp_path)
    try:
        (pid,) = api.open(t["path"])
        api.load(pid)
        assert img_of(api, pid).region_file["state"] == "mismatch"
    finally:
        api.session.close()
    # 깨진 파일 → blocked, 바뀌지 않음
    shutil.rmtree(rdir)
    os.makedirs(rdir)
    bad = os.path.join(rdir, "%s_%s.json" % (name, sha[:12]))
    with open(bad, "wb") as f:
        f.write(b"{ broken")
    api = part_client(tmp_path, name="결과 둘")
    try:
        pid = embryo_draw(api, scenes)
        assert img_of(api, pid).region_file["state"] == "blocked"
        b = ok(regions_req(api, pid, "add", points=t["rects"][0]["points"]))
        assert b["region_file"]["state"] == "blocked"
        with open(bad, "rb") as f:
            assert f.read() == b"{ broken"
    finally:
        api.session.close()


def test_쓰기_실패는_failed_이고_영역은_남고_내보내기에는_써진다(tmp_path, scenes, monkeypatch):
    blocker = os.path.join(str(tmp_path), "막힌 자리")
    with open(blocker, "w") as f:
        f.write("파일")
    api = part_client(tmp_path, regions_dir=os.path.join(blocker, "영역"))
    try:
        pid = embryo_draw(api, scenes)
        v = api.version(pid)
        b = ok(regions_req(api, pid, "add", points=scenes["draw"]["rects"][0]["points"]))
        assert b["region_file"]["state"] == "failed" and b["version"] == v + 1
        assert b["region_file"]["message"].startswith("영역을 파일에 저장하지 못했습니다(")
        assert len(api.result(pid)["parts"]["regions"]) == 1
        out = api.done(api.post("/api/export", {}))
        assert any(f.startswith("영역/") for f in out["files"])
    finally:
        api.session.close()
    # (나) monkeypatch
    api = part_client(tmp_path, name="결과 둘", regions_dir="영역 둘")

    def boom(folder, record):
        raise OSError(28, "디스크가 가득 참")
    monkeypatch.setattr(region_files, "write_regions", boom)
    try:
        pid = embryo_draw(api, scenes)
        b = ok(regions_req(api, pid, "add", points=scenes["draw"]["rects"][0]["points"]))
        assert b["region_file"]["state"] == "failed"
        assert b["region_file"]["message"] == ("영역을 파일에 저장하지 못했습니다(디스크가 가득 참). 이번 영역은 프로그램을 "
                                              "닫기 전까지만 남습니다.")
    finally:
        api.session.close()


def test_보지_않은_채_분석한_사진도_영역_파일을_읽는다(tmp_path, scenes):
    t = scenes["draw"]
    name, sha = os.path.basename(t["path"]), sha_of(t["path"])
    rdir = os.path.join(str(tmp_path), "영역")
    regs = [{"id": "r%d" % (i + 1), "points": r["points"], "drawn_at": "2026-12-20T09:00:00+09:00"}
            for i, r in enumerate(t["rects"][:2])]
    path = write_record(rdir, name, sha, regs)
    api = part_client(tmp_path)
    try:
        (pid,) = api.open(t["path"])
        assert put_recipe(api, "embryo_area", pid).status_code == 200
        # 표본은 화면에 준비해야 찍을 수 있으므로, 같은 설정을 세션에 직접 넣지 않고 다른 사진으로 준비하지 않습니다.
        img = img_of(api, pid)
        assert img.sha256 is None
        api.load(pid)                                 # 표본을 찍으려면 준비가 필요합니다(준비 때 붙임)
        assert img.region_file["state"] == "loaded" and len(img.regions) == 2
        pick(api, pid, t["points"], ["배경", "배유"])
        api.analyze(pid)
        ok(regions_req(api, pid, "add", points=t["rects"][2]["points"]))
        with open(path, encoding="utf-8") as f:
            rec = json.load(f)
        assert [r["id"] for r in rec["regions"]] == ["r1", "r2", "r3"]
    finally:
        api.session.close()


def test_붙인_뒤_생긴_파일은_덮어쓰지_않는다(api, scenes, tmp_path):
    pid = embryo_draw(api, scenes)
    assert img_of(api, pid).region_file["state"] == "none"
    t = scenes["draw"]
    path = write_record(os.path.join(str(tmp_path), "영역"), os.path.basename(t["path"]), sha_of(t["path"]), [])
    with open(path, "rb") as f:
        before = f.read()
    b = ok(regions_req(api, pid, "add", points=t["rects"][0]["points"]))
    assert b["region_file"]["state"] == "blocked"
    with open(path, "rb") as f:
        assert f.read() == before


def test_같은_사진_두_폴더는_duplicate(api, scenes, tmp_path):
    t = scenes["draw"]
    other = os.path.join(str(tmp_path), "다른 폴더")
    os.makedirs(other)
    copy_path = os.path.join(other, os.path.basename(t["path"]))
    shutil.copyfile(t["path"], copy_path)
    a = embryo_draw(api, scenes)
    (b,) = api.open(copy_path)
    api.load(b)
    rf = img_of(api, b).region_file
    assert rf["state"] == "duplicate"
    assert rf["message"] == ("같은 사진('%s')을 다른 폴더에서도 열어 그 사진이 이 영역 파일을 씁니다. 이 사진의 영역은 "
                             "파일에 저장하지 않습니다." % os.path.basename(t["path"]))
    assert img_of(api, a).region_file["state"] == "none"


def test_원본_폴더_안이면_in_source(tmp_path, scenes):
    t = scenes["draw"]
    under = os.path.join(os.path.dirname(t["path"]), "영역")
    api = part_client(tmp_path, regions_dir=under)
    try:
        pid = embryo_draw(api, scenes)
        assert img_of(api, pid).region_file["state"] == "in_source"
        ok(regions_req(api, pid, "add", points=t["rects"][0]["points"]))
        assert not os.path.exists(under)
    finally:
        api.session.close()


def test_id_와_상한과_bak(tmp_path, scenes):
    t = scenes["draw"]
    name, sha = os.path.basename(t["path"]), sha_of(t["path"])
    rdir = os.path.join(str(tmp_path), "영역")
    sq = [[300, 195], [302, 195], [302, 197], [300, 197]]
    regs = [{"id": "r%d" % (i + 1), "points": sq, "drawn_at": "x"} for i in range(5)]
    write_record(rdir, name, sha, regs)
    api = part_client(tmp_path)
    try:
        pid = embryo_draw(api, scenes)
        b = ok(regions_req(api, pid, "add", points=t["rects"][0]["points"]))
        assert b["regions"][-1]["id"] == "r6"
    finally:
        api.session.close()
    # id 가 겹침 → r1… 로 새로
    shutil.rmtree(rdir)
    regs = [{"id": "r7", "points": sq, "drawn_at": "x"}, {"id": "r7", "points": sq, "drawn_at": "x"},
            {"id": "가", "points": sq, "drawn_at": "x"}]
    write_record(rdir, name, sha, regs)
    api = part_client(tmp_path, name="결과 둘")
    try:
        (pid,) = api.open(t["path"])
        api.load(pid)
        assert [r["id"] for r in img_of(api, pid).regions] == ["r1", "r2", "r3"]
    finally:
        api.session.close()
    # 2003개 → 2000개만, loaded_some, 첫 쓰기 전에 .bak
    shutil.rmtree(rdir)
    regs = [{"id": "r%d" % (i + 1), "points": sq, "drawn_at": "x"} for i in range(2003)]
    path = write_record(rdir, name, sha, regs)
    api = part_client(tmp_path, name="결과 셋")
    try:
        (pid,) = api.open(t["path"])
        assert put_recipe(api, "embryo_area", pid).status_code == 200
        api.load(pid)
        img = img_of(api, pid)
        assert img.region_file["state"] == "loaded_some" and len(img.regions) == 2000
        assert "읽지 않은 영역이 3개" in img.region_file["message"]
        pick(api, pid, t["points"], ["배경", "배유"])
        api.analyze(pid)
        b = ok(regions_req(api, pid, "remove", region_id="r1"))
        assert os.path.exists(path + ".bak")
        with open(path + ".bak", encoding="utf-8") as f:
            assert len(json.load(f)["regions"]) == 2003
        assert b["region_file"]["state"] == "saved"
    finally:
        api.session.close()


# ---------------------------------------------------------------------------
# 줄기 단면
# ---------------------------------------------------------------------------

def test_줄기_단면_흐름(api, scenes):
    t = scenes["stem"]
    pid = open_part(api, t["path"], "stem_section", ["배경", "조직"], t["points"], analyze=False)
    r = samples_req(api, pid, "add_category", name="염색 조직")
    assert r.status_code == 200, r.get_json()
    pick(api, pid, t["points"], ["염색 조직"])
    api.analyze(pid)
    res = api.result(pid)
    keys = [c["key"] for c in res["columns"]]
    assert keys[-6:] == LUMEN_KEYS + ["part:other_holes_area"]
    (row,) = res["rows"]
    assert row["values"]["part:lumen_pct"] == pytest.approx(t["lumen_pct"], abs=1e-9)
    mm = res["scale"]["mm_per_px"]
    assert row["values"]["part:outer_area"] == pytest.approx(t["outer_px"] * mm * mm, rel=1e-12)
    assert row["values"]["part:lumen_area"] == pytest.approx(t["lumen_px"] * mm * mm, rel=1e-12)
    outer, lumen = t["outer_px"] * mm * mm, t["lumen_px"] * mm * mm
    thick = (math.sqrt(4 * outer / math.pi) - math.sqrt(4 * lumen / math.pi)) / 2
    assert row["values"]["part:wall_thickness"] == pytest.approx(thick, rel=1e-12)
    fail(regions_req(api, pid, "add", points=[[10, 10], [40, 10], [40, 40]]), "regions_not_for_lumen")
    fail(regions_req(api, pid, "set_source", source="draw"), "regions_not_for_lumen")


# ---------------------------------------------------------------------------
# 응답 키·성능
# ---------------------------------------------------------------------------

def test_종자_형태_사진의_응답에는_새_키가_없다(api, scenes):
    from . import test_app_sg_api as SG
    (pid,) = api.open(scenes["draw"]["path"])
    api.load(pid)
    info = api.info(pid)
    assert "parts" not in info
    api.analyze(pid)
    res = api.result(pid)
    assert set(res) == SG.BASE_RESULT_KEYS | {"sg_measured", "thin"}
    for row in res["rows"]:
        assert "part" not in row
    body = api.edit(pid, "exclude", [1]).get_json()
    assert set(body) == SG.BASE_EDIT_KEYS
    body = api.undo(pid).get_json()
    assert set(body) == SG.BASE_EDIT_KEYS


def test_큰_사진에서_add_한_번의_시간(tmp_path, capsys):
    """9900×14000 합성(낟알 많음)에서 add 한 번. 단언은 넉넉히 5 s 미만, 잰 값은 출력합니다."""
    import cv2
    from plantimg.api import write_image
    h, w = 9900, 14000
    rgb = np.empty((h, w, 3), np.uint8)
    rgb[:] = (25, 30, 60)
    centres = []
    for gy in range(30):
        for gx in range(40):
            cx, cy = 200 + gx * 340, 200 + gy * 320
            cv2.ellipse(rgb, (cx, cy), (140, 70), 0, 0, 360, (228, 214, 176), -1)
            centres.append((cx, cy))
    folder = os.path.join(str(tmp_path), "큰 사진")
    os.makedirs(folder)
    path = os.path.join(folder, "큰 낟알.png")
    write_image(path, rgb)
    del rgb
    api = part_client(tmp_path)
    try:
        (pid,) = api.open(path)
        assert put_recipe(api, "embryo_area", pid).status_code == 200
        api.load(pid)
        pick(api, pid, {"배경": [20.5, 20.5], "배유": [200.5, 200.5]}, ["배경", "배유"])
        ok(regions_req(api, pid, "set_source", source="draw"))
        api.analyze(pid)
        cx, cy = centres[600]
        pts = [[cx - 30, cy - 20], [cx + 30, cy - 20], [cx + 30, cy + 20], [cx - 30, cy + 20]]
        t0 = time.perf_counter()
        b = ok(regions_req(api, pid, "add", points=pts))
        dt = time.perf_counter() - t0
        assert b["region_clip"]["kept_px"] == 60 * 40
        t0 = time.perf_counter()
        r = api.get("/api/images/%s/result" % pid)
        dt_res = time.perf_counter() - t0
        size = len(r.data)
        with capsys.disabled():
            print("\n[성능] 9900×14000, 물체 %d개: add %.3f s, /result %.3f s, %d 바이트"
                  % (len(centres), dt, dt_res, size))
        assert dt < 5.0
    finally:
        api.session.close()


def test_영역_더하기는_그_물체의_다른_다각형을_다시_채우지_않음(api, scenes, monkeypatch):
    """검증 F5: 한 낟알에 영역이 많아도 하나 더할 때 다각형 채우기·라벨 풀기 횟수가 늘지 않고, 값은 처음부터 잰 것과
    같습니다."""
    from plantimg import parts as P
    from plantimg.app import session as S
    pid = embryo_draw(api, scenes)
    rect = scenes["draw"]["rects"][0]
    cx, cy = int(rect["center"][0]), int(rect["center"][1])
    for i in range(30):
        x, y = cx - 6 + (i % 6) * 2.0, cy - 4 + (i // 6) * 1.0
        ok(regions_req(api, pid, "add", points=[[x + .1, y + .1], [x + 1.6, y + .1], [x + 1.6, y + .95]]))
    calls = {"raster": 0, "unpack": 0}
    real_raster, real_unpack = P.rasterize_polygon, S.unpack_rows

    def raster(*a, **k):
        calls["raster"] += 1
        return real_raster(*a, **k)

    def unpack(*a, **k):
        calls["unpack"] += 1
        return real_unpack(*a, **k)
    monkeypatch.setattr(P, "rasterize_polygon", raster)
    monkeypatch.setattr(S, "unpack_rows", unpack)
    b = ok(regions_req(api, pid, "add", points=[[cx - 3.9, cy + 4.1], [cx + 2.6, cy + 4.1], [cx + 2.6, cy + 6.95]]))
    assert calls["raster"] <= 4, calls            # 검사·주인 정하기·잘림 세기·배 값 더하기에 하나씩(영역 수와 무관)
    assert calls["unpack"] <= 1, calls            # 새 다각형의 줄을 한 번만 풂
    monkeypatch.undo()
    img = img_of(api, pid)
    lab = b["regions"][-1]["object"]
    arch = img.archives[img.analysis]
    full = labels_of(api, pid)
    again = Session._drawn_compute(img.regions, None, arch["shape"], lambda r0, r1: full[r0:r1], arch["mm_per_px"],
                                   {int(g["label"]): int(g["area_px"]) for g in arch["geometry"]},
                                   sorted(int(r["Label"]) for r in arch["result"]["rows"]),
                                   Session._excluded_boxes(arch["result"]))
    assert img.parts_cache["rows"] == again["rows"]
    assert img.parts_cache["rows"][lab]["part_px"] > 0
    # 지우기·되돌리기 뒤에도 처음부터 잰 값과 같습니다
    ok(regions_req(api, pid, "remove", region_id=b["regions"][3]["id"]))
    ok(api.undo(pid))
    ok(api.undo(pid))
    b2 = ok(regions_req(api, pid, "add", points=[[cx - 5.9, cy - 6.1], [cx - 2.4, cy - 6.1], [cx - 2.4, cy - 4.05]]))
    again = Session._drawn_compute(img.regions, None, arch["shape"], lambda r0, r1: full[r0:r1], arch["mm_per_px"],
                                   {int(g["label"]): int(g["area_px"]) for g in arch["geometry"]},
                                   sorted(int(r["Label"]) for r in arch["result"]["rows"]),
                                   Session._excluded_boxes(arch["result"]))
    assert img.parts_cache["rows"] == again["rows"] and len(b2["regions"]) == 31


def test_두_낟알에_걸친_영역은_잘림_답에_다른_물체_픽셀을_준다(api, scenes):
    """검증 UI-P6-03: region_clip.others_px 로 화면이 '다른 낟알에도 걸침'과 '낟알 밖(배경)'을 가려 알립니다."""
    pid = embryo_draw(api, scenes)
    (ax, ay), (bx, by) = scenes["draw"]["rects"][0]["center"], scenes["draw"]["rects"][1]["center"]
    if ax > bx:
        (ax, ay), (bx, by) = (bx, by), (ax, ay)
    pts = [[ax, ay - 4], [bx, by - 4], [bx, by + 4], [ax, ay + 4]]
    b = ok(regions_req(api, pid, "add", points=pts))
    clip = b["region_clip"]
    assert clip["others_px"] > 0 and clip["kept_px"] + clip["others_px"] <= clip["filled_px"]
    rect = scenes["draw"]["rects"][2]["points"]
    assert ok(regions_req(api, pid, "add", points=rect))["region_clip"]["others_px"] == 0


# ---------------------------------------------------------------------------
# 주 작업자 고침 R1(2026-12-20): 배 면적비 레시피는 '배유' 색 범주 열도 내지 않습니다
#   '직접 그리기'에서 '배' 표본 없이 분석하면 색 분류가 낟알 전체를 배유로 세어 '배유 비율 100 %' 가
#   '배면적비 3.74 %' 옆에 나와 헷갈렸습니다. '색으로' 에서도 배유 비율 = 100 − 배면적비라 겹칩니다.
#   그래서 parts.rest_category('배유')도 숨기고, 사용자가 더한 범주의 열은 그대로 냅니다.
# ---------------------------------------------------------------------------

def _export_head(api):
    import csv
    out = api.done(api.post("/api/export", {}))
    with open(os.path.join(out["folder"], "개체별_결과.csv"), encoding="utf-8-sig") as f:
        return next(csv.reader(f)), out


def test_R1_배_레시피는_배유_색_열을_화면에_내지_않는다(api, scenes):
    pid = embryo_color(api, scenes)
    res = api.result(pid)
    keys = [c["key"] for c in res["columns"]]
    i = keys.index("Y")
    assert keys[i + 1:] == EMBRYO_KEYS + SG_KEYS                  # 범주 열이 없으면 cat_bg_px 도 없음(Phase 5 규칙)
    assert res["categories"] and res["category_overlay"]          # 범주 칠(겹쳐 보기)은 그대로
    head, _ = _export_head(api)
    assert not {"배_px", "배_비율_%", "배유_px", "배유_비율_%"} & set(head)
    assert "배경으로분류_px" not in head and "배면적비_%" in head and "배_배유_면적비_%" in head


def test_R1_직접_그리기도_배유_색_열이_없다(api, scenes):
    pid = embryo_draw(api, scenes)
    ok(regions_req(api, pid, "add", points=scenes["draw"]["rects"][1]["points"]))
    keys = [c["key"] for c in api.result(pid)["columns"]]
    assert "cat_pct:배유" not in keys and "cat_px:배유" not in keys
    head, _ = _export_head(api)
    assert "배유_비율_%" not in head and "배유_px" not in head


def test_R1_더한_범주의_색_열은_낸다(api, scenes):
    """사용자가 더한 범주('착색')는 숨기지 않습니다. 색 장면의 배 색을 '착색'으로 찍고 '직접 그리기'로 분석하면
    착색 비율이 색으로 잰 배면적비와 같습니다('배' 범주는 표본이 없어 엔진에서 빠짐)."""
    t = scenes["color"]
    pid = open_part(api, t["path"], "embryo_area", ["배경", "배유"], t["points"], analyze=False)
    assert samples_req(api, pid, "add_category", name="착색").status_code == 200
    x, y = t["points"]["배"]
    assert samples_req(api, pid, "add_point", category="착색", x=x, y=y).status_code == 200
    ok(regions_req(api, pid, "set_source", source="draw"))
    api.analyze(pid)
    res = api.result(pid)
    keys = [c["key"] for c in res["columns"]]
    assert "cat_pct:착색" in keys and "cat_px:착색" in keys and "cat_pct:배유" not in keys and "cat_bg_px" in keys
    labels = labels_of(api, pid)
    by_label = {r["label"]: r for r in res["rows"]}
    for g in t["grains"]:
        v = by_label[label_at(labels, g["center"])]["values"]
        assert v["cat_pct:착색"] == pytest.approx(g["embryo_pct"], abs=1e-9)
    head, _ = _export_head(api)
    assert "착색_비율_%" in head and "배유_비율_%" not in head


def test_R1_배유_범주도_바꾸거나_지울_수_없다(api, scenes):
    pid = embryo_draw(api, scenes, analyze=False, source=False)
    fail(samples_req(api, pid, "rename_category", category="배유", name="흰 부분"), "part_category_fixed", "배유")
    fail(samples_req(api, pid, "remove_category", category="배유"), "part_category_fixed", "배유")
    assert samples_req(api, pid, "add_category", name="착색").status_code == 200
    assert samples_req(api, pid, "rename_category", category="착색", name="갈변").status_code == 200
