"""Phase 5 화면 서버의 레시피·표본색 요청(DESIGN_P5 2·3장, 시험 계획 6.2 ③).

장면 ㄱ(잎 두 장, 잎 변색·병반)·ㄴ(낟알 셋, 종자 색 비율)은 tools/phase5_scenes.py 로 만들고
정답(scene_truth.json)과 견줍니다. 엔진 값과의 비교는 같은 표본으로 시험 안에서 analyze_image 를 불러 합니다.
"""

import copy
import math
import os
import sys
import threading

import cv2
import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from p5_helpers import make_client, make_scenes, match_objects, pick_all, put_recipe, samples_req  # noqa: E402
from test_app_api import WAIT_S, assert_error  # noqa: E402

from plantimg.api import read_image  # noqa: E402
from plantimg.app import engine  # noqa: E402
from plantimg.app.jobs import JobQueue  # noqa: E402
from plantimg.app.viewer import pyramid_shapes  # noqa: E402
from plantimg.recipes import load_recipe  # noqa: E402
from plantimg.segment import sample_color  # noqa: E402

LEAF_ORDER = ["배경", "건전", "황화", "괴사"]
SEED_ORDER = ["배경", "투명부", "백색부"]

# DESIGN_P5 3.8 의 글(시험 안에 따로 적어 견줌). %s 는 채운 글로 견줍니다.
TEXT = {
    "unknown_recipe": ("모르는 레시피입니다.", "화면을 새로 고쳐 주십시오."),
    "not_samples_recipe": ("이 사진의 레시피는 표본색을 쓰지 않습니다.",
                           "표본색 레시피(종자 색 비율, 잎 변색·병반)를 골라 주십시오."),
    "bad_samples_action": ("모르는 표본색 동작입니다.", "화면을 새로 고쳐 주십시오."),
    "bad_point": ("찍은 점의 좌표를 읽지 못했습니다.", "화면을 새로 고쳐 주십시오."),
    "point_outside": ("찍은 점이 사진 밖입니다.", "사진 안을 눌러 주십시오."),
    "unknown_category": ("'%s' 범주를 찾지 못했습니다.", "화면을 새로 고쳐 주십시오."),
    "unknown_sample": ("지울 표본을 찾지 못했습니다.", "화면을 새로 고쳐 주십시오."),
    "background_fixed": ("'배경' 범주는 이름을 바꾸거나 지울 수 없습니다.", "다른 범주를 골라 주십시오."),
    "category_name_empty": ("범주 이름이 비어 있습니다.", "이름을 넣어 주십시오."),
    "category_name_long": ("범주 이름은 20자까지 쓸 수 있습니다.", "더 짧은 이름을 넣어 주십시오."),
    "category_name_chars": ("범주 이름에 쉼표, 큰따옴표, 줄바꿈은 쓸 수 없습니다.", "다른 글자로 바꿔 주십시오."),
    "category_name_start": ("범주 이름은 =, +, -, @ 로 시작할 수 없습니다.",
                            "엑셀이 수식으로 읽지 않게 다른 글자로 시작해 주십시오."),
    "category_name_reserved": ("'%s'은(는) 범주 이름으로 쓸 수 없습니다.", "다른 이름을 넣어 주십시오."),
    "category_name_taken": ("'%s' 범주가 이미 있습니다.", "다른 이름을 넣어 주십시오."),
    "too_many_categories": ("범주는 배경을 빼고 11개까지 만들 수 있습니다.", "쓰지 않는 범주를 지운 뒤 더해 주십시오."),
    "too_many_samples": ("한 범주에 표본은 50개까지 찍을 수 있습니다.", "필요 없는 표본을 지운 뒤 찍어 주십시오."),
    "samples_missing": ("표본이 없는 범주가 있어 분석하지 않았습니다: %s.", "사진에서 그 범주의 부분을 찍어 주십시오."),
    "no_overlay": ("이 분석에는 색 범주 그림이 없습니다.", "다시 분석해 주십시오."),
    "no_category": ("배경이 아닌 범주가 없어 분석하지 않았습니다.", "[범주 더하기]로 잴 범주를 하나 이상 더해 주십시오."),
    # 지금 있는 글(바꾸지 않고 다시 씀)
    "not_loaded": ("이 사진은 아직 화면에 준비되지 않았습니다.", "목록에서 사진을 다시 눌러 주십시오."),
    "busy": ("분석이 끝나지 않아 받지 않았습니다.", "분석이 끝난 뒤 다시 해 주십시오."),
    "bad_threshold": ("임계값 방법이나 값이 맞지 않습니다.", "Otsu, Triangle, 수동 값 가운데 하나를 골라 주십시오."),
}


def fail(resp, status, code, arg=None):
    """오류 code·HTTP 상태와 3.8 의 글을 견줍니다. 돌려주는 값: 응답 본문."""
    assert_error(resp, status, code)
    body = resp.get_json()
    message, advice = TEXT[code]
    if arg is not None:
        message = message % arg
    assert (body["error"]["message"], body["error"]["advice"]) == (message, advice)
    return body


@pytest.fixture(scope="module")
def scenes(tmp_path_factory):
    return make_scenes(tmp_path_factory.mktemp("장면 (p5)"))


@pytest.fixture
def api(tmp_path):
    client = make_client(tmp_path)
    yield client
    client.session.close()


def held(tmp_path):
    """작업 줄을 막을 수 있는 손님: (api, jobs, gate). gate.set() 전까지 막는 작업 하나를 넣어 둡니다."""
    jobs = JobQueue()
    client = make_client(tmp_path, jobs=jobs)
    return client, jobs


def block(jobs):
    gate = threading.Event()
    jid = jobs.submit("시험", lambda report: gate.wait(WAIT_S))
    return gate, jid


def open_leaf(api, scenes, recipe="leaf_lesion", load=True):
    (pid,) = api.open(scenes["leaf"]["path"])
    if recipe is not None:
        r = put_recipe(api, recipe)
        assert r.status_code == 200, r.get_json()
    if load:
        api.load(pid)
    return pid


def pts(scene):
    return scene["points"]


def img_of(api, pid):
    return api.session.images[pid]


def plain(samples):
    """비교용: samples 에서 image_id 를 뺀 꼴."""
    return [{"name": c["name"], "background": c["background"],
             "points": [{k: v for k, v in p.items() if k != "image_id"} for p in c["points"]]} for c in samples]


# ---------------------------------------------------------------------------
# /api/state 의 레시피 목록 [C-08]
# ---------------------------------------------------------------------------

RECIPE_VIEW_KEYS = {"id", "name", "engine_recipe", "definition", "definitions", "methods", "default_method",
                    "settings", "setting_keys", "defaults", "default_min_area_mm2", "sg", "thin_limits"}


def test_state_의_레시피_목록과_꼴(api):
    st = api.get("/api/state").get_json()
    assert st["recipe_id"] == "seed_shape"
    assert [r["id"] for r in st["recipes"]] == ["seed_shape", "seed_color", "leaf_shape", "leaf_lesion",
                                                "seed_shape_samples"]         # Phase 11(결정 P11-C)에 다섯째
    assert st["my_recipes_dir"] == api.session.my_recipes_dir and os.path.isabs(st["my_recipes_dir"])
    assert st["recipes_skipped"] == []
    for r in st["recipes"]:
        kind = load_recipe(r["id"])["segmentation"]["kind"]
        extra = {"group", "kind", "with_color"} | ({"categories", "samples"} if kind == "samples" else set())
        assert set(r) == RECIPE_VIEW_KEYS | extra, r["id"]
        assert r["group"] == "기본" and r["kind"] == kind
        assert r["with_color"] is bool(load_recipe(r["id"]).get("with_color"))
        if kind == "samples":
            assert r["methods"] == [] and r["default_method"] == "samples"
            assert r["categories"] == [{"name": c["name"], "background": c["background"]}
                                       for c in load_recipe(r["id"])["categories"]]
            assert r["samples"] == [dict(c, points=[]) for c in r["categories"]]
        # 세션이 든 레시피 dict 에는 화면용 키를 붙이지 않음
        held_recipe = api.session.recipes[r["id"]]
        assert "group" not in held_recipe and "file" not in held_recipe and "kind" not in held_recipe
        assert held_recipe == load_recipe(r["id"])
    # 지금 레시피 보기의 키 집합은 그대로
    assert set(st["recipe"]) == RECIPE_VIEW_KEYS


# ---------------------------------------------------------------------------
# PUT /api/recipe (3.1) [C-15]
# ---------------------------------------------------------------------------

def test_레시피_바꾸기는_분석_전_사진의_설정을_바꾼다(api, scenes):
    a, b = api.open(scenes["leaf"]["path"], scenes["seed"]["path"])
    va, vb = api.version(a), api.version(b)
    fail(put_recipe(api, "없는 레시피"), 400, "unknown_recipe")
    fail(api.put("/api/recipe", {}), 400, "unknown_recipe")
    assert api.get("/api/state").get_json()["recipe_id"] == "seed_shape"
    # image_id 를 주고 판 번호가 다르면 409, 아무것도 바뀌지 않음
    r = put_recipe(api, "leaf_lesion", image_id=a, base_version=va + 5)
    fail_body = r.get_json()
    assert r.status_code == 409 and fail_body["error"]["code"] == "version_conflict"
    assert api.get("/api/state").get_json()["recipe_id"] == "seed_shape"
    assert api.version(a) == va and api.info(a)["settings"]["recipe"] == "seed_shape"
    r = api.put("/api/recipe", {"recipe": "leaf_lesion", "image_id": a})
    assert_error(r, 400, "no_version")
    r = put_recipe(api, "leaf_lesion")
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert set(body) == {"recipe", "recipe_id", "recipes", "changed_images", "image"}
    assert body["recipe_id"] == "leaf_lesion" and sorted(body["changed_images"]) == sorted([a, b])
    assert body["image"] is None and body["recipe"]["default_method"] == "samples"
    assert api.session.recipe is api.session.recipes["leaf_lesion"]
    assert api.session.engine_recipe == "잎"
    for pid, v in ((a, va), (b, vb)):
        info = api.info(pid)
        s = info["settings"]
        assert info["version"] == v + 1
        assert s["recipe"] == "leaf_lesion" and s["recipe_name"] == "잎 변색·병반" and s["recipe_kind"] == "samples"
        assert s["method"] == "samples" and s["value"] is None and s["given"] == {}
        assert [c["name"] for c in s["samples"]] == LEAF_ORDER and all(c["points"] == [] for c in s["samples"])
        assert s["samples_missing"] == LEAF_ORDER and s["samples_pending"] is None
        assert s["samples_current"] is True and s["recipe_pending"] is None
    # 같은 레시피를 다시 고르면 사진은 그대로
    r = put_recipe(api, "leaf_lesion")
    assert r.status_code == 200 and r.get_json()["changed_images"] == []
    assert api.version(a) == va + 1


def test_레시피_바꾸기는_두_기록의_표본색_항목을_지우고_분석_전_스냅숏만_새_설정(api, scenes):
    a = open_leaf(api, scenes)
    scale = api.put("/api/images/%s/scale" % a, {"method": "dpi", "dpi": 1200, "base_version": api.version(a)})
    assert scale.status_code == 200
    x, y = pts(scenes["leaf"])["건전"]
    assert samples_req(api, a, "add_point", category="건전", x=x, y=y).status_code == 200
    assert samples_req(api, a, "add_point", category="건전", x=x + 3, y=y).status_code == 200
    assert api.undo(a).status_code == 200          # 다시 하기 쪽에 표본색 항목 하나
    img = img_of(api, a)
    assert [e["kind"] for e in img.undo] == ["scale", "samples"] and [e["kind"] for e in img.redo] == ["samples"]
    r = put_recipe(api, "seed_color", image_id=a)
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert a in body["changed_images"] and body["image"]["image_id"] == a
    assert [e["kind"] for e in img.undo] == ["scale"] and img.redo == []
    new = img.settings
    assert new["recipe"] == "seed_color" and [c["name"] for c in new["samples"]] == SEED_ORDER
    for e in img.undo:
        for side in ("before", "after"):
            assert e[side]["analysis"] is None
            assert e[side]["settings"] == new
    # 축척 되돌리기는 그대로 되고, 옛 레시피 설정으로 돌아가지 않음
    assert api.undo(a).status_code == 200
    assert img.scale["mm_per_px"] != 25.4 / 1200
    assert api.info(a)["settings"]["recipe"] == "seed_color"
    assert api.undo(a, "redo").status_code == 200
    assert img.scale["mm_per_px"] == pytest.approx(25.4 / 1200)
    assert api.info(a)["settings"]["recipe"] == "seed_color"


def test_분석한_상태의_스냅숏은_고치지_않고_다시_하면_옛_레시피_사진이_된다(api, scenes):
    (a,) = api.open(scenes["leaf"]["path"])
    api.load(a)
    api.analyze(a)                                   # 종자 형태로 분석
    assert api.undo(a).status_code == 200           # 분석 전으로. 다시 하기 쪽은 분석한 상태
    img = img_of(api, a)
    after = copy.deepcopy(img.redo[-1]["after"])
    assert after["analysis"] is not None
    assert put_recipe(api, "leaf_lesion").status_code == 200
    assert img.settings["recipe"] == "leaf_lesion"
    assert img.redo[-1]["after"] == after           # 분석한 상태 스냅숏은 그대로
    assert img.redo[-1]["before"]["settings"]["recipe"] == "leaf_lesion"
    assert api.undo(a, "redo").status_code == 200
    assert api.info(a)["settings"]["recipe"] == "seed_shape" and api.info(a)["status"] == "analyzed"


def test_기다리는_분석이_있고_새_레시피로_분석할_수_없으면_409_busy(tmp_path, scenes):
    api, jobs = held(tmp_path)
    try:
        (a,) = api.open(scenes["leaf"]["path"])
        api.load(a)
        gate, blocker = block(jobs)
        r = api.post("/api/images/%s/analyze" % a, {"base_version": api.version(a)})
        assert r.status_code == 202
        v = api.version(a)
        fail(put_recipe(api, "leaf_lesion", image_id=a), 409, "busy")
        assert api.get("/api/state").get_json()["recipe_id"] == "seed_shape"
        assert api.version(a) == v and img_of(api, a).settings["recipe"] == "seed_shape"
        gate.set()
        assert api.job(r.get_json()["job_id"])["status"] == "done"
    finally:
        api.session.close()


# ---------------------------------------------------------------------------
# 표본색 여섯 동작과 오류(3.3, 3.8)
# ---------------------------------------------------------------------------

def test_표본색_요청의_확인_순서와_오류_글(api, scenes):
    (a,) = api.open(scenes["leaf"]["path"])
    api.load(a)
    x, y = pts(scenes["leaf"])["건전"]
    r = api.post("/api/images/없음/samples", {"base_version": 1, "action": "add_point"})
    assert_error(r, 404, "not_found_image")
    assert_error(api.post("/api/images/%s/samples" % a, {"action": "add_point"}), 400, "no_version")
    assert_error(samples_req(api, a, "add_point", base_version=api.version(a) + 1), 409, "version_conflict")
    # 종자 형태 사진: 동작이 틀려도 레시피 확인이 먼저
    fail(samples_req(api, a, "add_point", category="건전", x=x, y=y), 400, "not_samples_recipe")
    fail(samples_req(api, a, "춤추기"), 400, "not_samples_recipe")
    assert put_recipe(api, "leaf_lesion").status_code == 200
    v0 = api.version(a)
    fail(samples_req(api, a, "춤추기"), 400, "bad_samples_action")
    fail(samples_req(api, a, None), 400, "bad_samples_action")
    for bad in ("12", None, True, [1], {"x": 1}):
        fail(samples_req(api, a, "add_point", category="건전", x=bad, y=y), 400, "bad_point")
        fail(samples_req(api, a, "add_point", category="건전", x=x, y=bad), 400, "bad_point")
    for bx, by in ((-0.01, 10), (940, 10), (10, 860), (10, -1), (939.999, 859.999 + 1)):
        fail(samples_req(api, a, "add_point", category="건전", x=bx, y=by), 400, "point_outside")
    fail(samples_req(api, a, "add_point", category="없는 범주", x=x, y=y), 400, "unknown_category", "없는 범주")
    fail(samples_req(api, a, "remove_point", category="건전", index=0), 400, "unknown_sample")
    fail(samples_req(api, a, "remove_point", category="없음", index=0), 400, "unknown_category", "없음")
    fail(samples_req(api, a, "rename_category", category="배경", name="바탕"), 400, "background_fixed")
    fail(samples_req(api, a, "remove_category", category="배경"), 400, "background_fixed")
    fail(samples_req(api, a, "add_category", name=""), 400, "category_name_empty")
    fail(samples_req(api, a, "add_category", name="   "), 400, "category_name_empty")
    fail(samples_req(api, a, "add_category", name="가" * 21), 400, "category_name_long")
    fail(samples_req(api, a, "add_category", name="a,b"), 400, "category_name_chars")
    fail(samples_req(api, a, "add_category", name="=x"), 400, "category_name_start")   # ⑤-ㄷ [C-13]
    fail(samples_req(api, a, "add_category", name=" 배경 "), 400, "category_name_reserved", "배경")
    fail(samples_req(api, a, "add_category", name="건전"), 400, "category_name_taken", "건전")
    fail(samples_req(api, a, "rename_category", category="황화", name="괴사"), 400, "category_name_taken", "괴사")
    assert api.version(a) == v0 and all(e["kind"] != "samples" for e in img_of(api, a).undo)
    assert api.session.current_samples["leaf_lesion"] == [dict(c, points=[]) for c in
                                                          load_recipe("leaf_lesion")["categories"]]


def test_add_point_는_원본에서_sample_color_로_세고_좌표를_내린다(api, scenes):
    a = open_leaf(api, scenes)
    rgb = read_image(scenes["leaf"]["path"])
    for name, (x, y) in pts(scenes["leaf"]).items():
        for dx, dy in ((0.0, 0.0), (0.49, 0.99), (-0.5, -0.01)):
            px, py = x + dx, y + dy
            r = samples_req(api, a, "add_point", category=name, x=px, y=py)
            assert r.status_code == 200, r.get_json()
            point = r.get_json()["point"]
            fx, fy = math.floor(px), math.floor(py)
            want = [int(v) for v in sample_color(rgb, fx, fy, diameter=9)]
            assert point["category"] == name and point["x"] == fx and point["y"] == fy
            assert point["rgb"] == want
            cat = [c for c in r.get_json()["samples"] if c["name"] == name][0]
            assert point["index"] == len(cat["points"]) - 1
            assert cat["points"][-1] == {"rgb": want, "x": fx, "y": fy, "image": "잎두장_번짐.png", "image_id": a}
    # 정수 좌표·영상 끝 픽셀도 받음
    r = samples_req(api, a, "add_point", category="배경", x=939, y=859.99)
    assert r.status_code == 200 and r.get_json()["point"]["x"] == 939 and r.get_json()["point"]["y"] == 859


def test_여섯_동작과_기록(api, scenes):
    a = open_leaf(api, scenes)
    img = img_of(api, a)
    n0 = len(img.undo)
    x, y = pts(scenes["leaf"])["황화"]
    body = samples_req(api, a, "add_point", category="황화", x=x, y=y).get_json()
    assert body["job_id"] is None and body["missing"] == ["배경", "건전", "괴사"] and body["warnings"] == []
    assert body["history"]["undo_text"] == "표본색 바꾸기" and body["status"] == "ready"
    assert set(body) == {"image_id", "version", "status", "history", "job_id", "samples", "missing", "point",
                         "settings", "warnings"}
    assert body["settings"]["samples"] == body["samples"]
    body = samples_req(api, a, "add_category", name=" 갈변 ").get_json()
    assert [c["name"] for c in body["samples"]] == LEAF_ORDER + ["갈변"] and body["point"] is None
    assert body["samples"][-1] == {"name": "갈변", "background": False, "points": []}
    body = samples_req(api, a, "rename_category", category="갈변", name="갈색").get_json()
    assert body["samples"][-1]["name"] == "갈색"
    body = samples_req(api, a, "rename_category", category="황화", name=" 노랑 ").get_json()
    assert body["samples"][2]["name"] == "노랑" and len(body["samples"][2]["points"]) == 1
    body = samples_req(api, a, "remove_point", category="노랑", index=0).get_json()
    assert body["samples"][2]["points"] == []
    body = samples_req(api, a, "remove_category", category="갈색").get_json()
    assert [c["name"] for c in body["samples"]] == ["배경", "건전", "노랑", "괴사"]
    assert len(img.undo) == n0 + 6 and all(e["kind"] == "samples" and e["text"] == "표본색 바꾸기"
                                           for e in img.undo[n0:])
    assert api.session.current_samples["leaf_lesion"] == img.settings["samples"]
    # 범주 수 상한: 배경을 빼고 11개
    for i in range(8):
        assert samples_req(api, a, "add_category", name="c%d" % i).status_code == 200
    assert len(img.settings["samples"]) == 12
    fail(samples_req(api, a, "add_category", name="하나더"), 400, "too_many_categories")
    # 점 수 상한 50
    for i in range(50):
        assert samples_req(api, a, "add_point", category="c0", x=10 + i, y=10).status_code == 200
    fail(samples_req(api, a, "add_point", category="c0", x=5, y=5), 400, "too_many_samples")
    fail(samples_req(api, a, "remove_point", category="c0", index=50), 400, "unknown_sample")
    for bad in ("0", True, -1, 1.0, None):
        fail(samples_req(api, a, "remove_point", category="c0", index=bad), 400, "unknown_sample")
    # 변화가 없는 요청(같은 이름으로 바꾸기)은 기록을 늘리지 않음(구현 중 바꾼 것)
    n = len(img.undo)
    v = api.version(a)
    r = samples_req(api, a, "rename_category", category="c1", name="c1")
    assert r.status_code == 200 and len(img.undo) == n and r.get_json()["version"] == v


def test_지금_보는_사진이_아니면_add_point_는_409_not_loaded(api, scenes):
    a, b = api.open(scenes["leaf"]["path"], scenes["leaf"]["clean_path"])
    assert put_recipe(api, "leaf_lesion").status_code == 200
    api.load(a)
    x, y = pts(scenes["leaf"])["건전"]
    v = api.version(b)
    fail(samples_req(api, b, "add_point", category="건전", x=x, y=y), 409, "not_loaded")
    assert api.version(b) == v
    # 점을 찍지 않는 동작은 지금 보는 사진이 아니어도 받음
    r = samples_req(api, b, "add_category", name="갈변")
    assert r.status_code == 200


def test_use_current_와_samples_current(api, scenes):
    a, b = api.open(scenes["leaf"]["path"], scenes["leaf"]["clean_path"])
    assert put_recipe(api, "leaf_lesion").status_code == 200
    api.load(a)
    pick_all(api, a, pts(scenes["leaf"]), LEAF_ORDER)
    api.analyze(a)
    # 분석한 a 는 자기 값, 분석 전 b 는 맞춰짐
    assert img_of(api, b).settings["samples"] == api.session.current_samples["leaf_lesion"]
    x, y = pts(scenes["leaf"])["황화"]
    api.load(b)
    assert samples_req(api, b, "add_point", category="황화", x=x + 2, y=y).status_code == 200
    assert api.info(a)["settings"]["samples_current"] is False
    assert api.info(b)["settings"]["samples_current"] is True
    r = samples_req(api, a, "use_current")
    assert r.status_code == 200 and r.get_json()["point"] is None
    assert img_of(api, a).settings["samples"] == api.session.current_samples["leaf_lesion"]
    assert api.info(a)["settings"]["samples_current"] is True and api.info(a)["status"] == "stale"


def test_samples_pending_은_기다리는_분석의_다른_표본(tmp_path, scenes):
    api, jobs = held(tmp_path)
    try:
        a = open_leaf(api, scenes)
        pick_all(api, a, pts(scenes["leaf"]), LEAF_ORDER)
        api.analyze(a)
        x, y = pts(scenes["leaf"])["황화"]
        assert samples_req(api, a, "add_point", category="황화", x=x + 1, y=y).status_code == 200
        before = copy.deepcopy(img_of(api, a).settings["samples"])
        gate, blocker = block(jobs)
        r = api.post("/api/images/%s/analyze" % a, {"base_version": api.version(a)})
        assert r.status_code == 202
        s = api.info(a)["settings"]
        assert s["samples_pending"] is None                 # 기다리는 분석과 지금 설정이 같음
        v = api.version(a)
        fail(samples_req(api, a, "add_point", category="황화", x=x, y=y), 409, "busy")
        fail(samples_req(api, a, "use_current"), 409, "busy")
        assert api.version(a) == v and img_of(api, a).settings["samples"] == before
        # 기다리는 분석의 설정을 직접 바꿔 다른 표본을 만듭니다(화면 경로로는 busy 가 막음)
        pend = img_of(api, a).pending
        pend["settings"]["samples"][1]["points"] = []
        s = api.info(a)["settings"]
        assert s["samples_pending"] == pend["settings"]["samples"]
        gate.set()
        api.job(r.get_json()["job_id"])
    finally:
        api.session.close()


# ---------------------------------------------------------------------------
# 분석 요청(3.4)·결과 열(4.3)·겹쳐 보기(2.4.2)
# ---------------------------------------------------------------------------

def test_분석_요청의_samples_missing_과_bad_threshold(api, scenes):
    a = open_leaf(api, scenes)
    x, y = pts(scenes["leaf"])["건전"]
    samples_req(api, a, "add_point", category="건전", x=x, y=y)
    body = fail(api.post("/api/images/%s/analyze" % a, {"base_version": api.version(a)}), 400, "samples_missing",
                "배경, 황화, 괴사")
    assert body["missing"] == ["배경", "황화", "괴사"]
    pick_all(api, a, pts(scenes["leaf"]), ["배경", "황화", "괴사"])
    for bad in ({"method": "otsu"}, {"method": "manual", "value": 100}, {"method": "samples", "value": 3}):
        fail(api.post("/api/images/%s/analyze" % a, dict(bad, base_version=api.version(a))), 400, "bad_threshold")
    res = api.analyze(a, method="samples", value=None)
    assert res["n_rows"] == 2


def test_배경_범주만_남으면_분석하지_않는다(api, scenes):
    """재수정 V5N-01: BRIEF P5-3 의 분석 조건 '배경이 아닌 범주 1개 이상'. 배경에 표본이 있어도 400 no_category,
    작업을 넣지 않고 판 번호도 그대로입니다. 다른 사진을 이 레시피로 바꿀 때도 분석을 넣지 않습니다."""
    a, b = api.open(scenes["leaf"]["path"], scenes["leaf"]["clean_path"])
    assert put_recipe(api, "leaf_lesion").status_code == 200
    api.load(a)
    x, y = pts(scenes["leaf"])["배경"]
    assert samples_req(api, a, "add_point", category="배경", x=x, y=y).status_code == 200
    for n in ("건전", "황화", "괴사"):
        r = samples_req(api, a, "remove_category", category=n)
        assert r.status_code == 200, r.get_json()
    assert r.get_json()["missing"] == []
    assert [(c["name"], len(c["points"])) for c in api.info(a)["settings"]["samples"]] == [("배경", 1)]
    v = api.version(a)
    body = fail(api.post("/api/images/%s/analyze" % a, {"base_version": v}), 400, "no_category")
    assert body["missing"] == []
    assert api.version(a) == v and img_of(api, a).pending is None and api.info(a)["analyzed"] is False
    # b 를 종자 형태로 분석한 뒤 잎 변색·병반으로 바꾸면 지금 표본색(배경만)을 이어받지만 분석은 넣지 않음
    api.load(b)
    assert api.info(b)["settings"]["recipe"] == "leaf_lesion"            # 분석 전 사진은 지금 레시피를 따름
    fail(api.post("/api/images/%s/analyze" % b, {"base_version": api.version(b)}), 400, "no_category")
    r = api.post("/api/images/%s/recipe" % b, {"recipe": "seed_shape", "base_version": api.version(b)})
    assert r.status_code == 200, r.get_json()
    api.analyze(b)
    r = api.post("/api/images/%s/recipe" % b, {"recipe": "leaf_lesion", "base_version": api.version(b)})
    assert r.status_code == 200 and r.get_json()["job_id"] is None, r.get_json()
    assert api.info(b)["status"] == "stale" and img_of(api, b).pending is None


def direct(rgb, samples, mm, recipe, with_color=True):
    eng = {c["name"]: [tuple(p["rgb"]) for p in c["points"]] for c in samples}
    bg = [c["name"] for c in samples if c["background"]]
    return engine.analyze_image(rgb, samples=eng, mm_per_px=mm, recipe=recipe, settings={}, background=bg,
                                with_color=with_color)


COLOR_KEYS = [("color_R", "평균 R", "R", 1), ("color_G", "평균 G", "G", 1), ("color_B", "평균 B", "B", 1),
              ("color_L", "평균 L*", "L", 2), ("color_a", "평균 a*", "a", 2), ("color_b", "평균 b*", "b", 2)]
COLOR_FILE = {"R": "평균색_R", "G": "평균색_G", "B": "평균색_B", "L": "평균색_L*", "a": "평균색_a*", "b": "평균색_b*"}


def expected_color_columns(names):
    cols = []
    for n in names:
        cols.append(("cat_px:" + n, n + " 픽셀", "px", 0, "count", n + "_px", n, "px"))
        cols.append(("cat_pct:" + n, n + " 비율", "%", 2, "percent", n + "_비율_%", n, "pct"))
    cols.append(("cat_bg_px", "배경으로 분류", "px", 0, "count", "배경으로분류_px", None, "bg_px"))
    for key, name, field, digits in COLOR_KEYS:
        cols.append((key, name, "", digits, "color", COLOR_FILE[field], None, field))
    return cols


def check_result(api, pid, scene, recipe, order, sg):
    res = api.result(pid)
    rgb = read_image(scene["path"])
    img = img_of(api, pid)
    mm = res["scale"]["mm_per_px"]
    want = direct(rgb, img.settings["samples"], mm, recipe)
    names = order[1:]
    cols = res["columns"]
    keys = [c["key"] for c in cols]
    start = keys.index("cat_px:" + names[0])
    color_cols = cols[start:start + len(expected_color_columns(names))]
    got = [(c["key"], c["name"], c["unit"], c["digits"], c["kind"], c["file_name"], c["category"], c["field"])
           for c in color_cols]
    assert got == expected_color_columns(names)
    for c in color_cols:
        assert c["source"] == "color" and c["group"] is None and c["role"] is None
        assert c["engine_key"] is None and c["imagej"] is None and c["ratio_of"] is None
    tail = keys[start + len(color_cols):]
    assert tail == (["SG_L", "SG_W", "SG_LWR", "SG_AS", "SG_PL", "SG_CS"] if sg else [])
    assert cols[start - 1]["file_name"].startswith("무게중심Y_")
    assert res["categories"] == [{"name": c["name"], "background": c["background"],
                                  "rgb": c["points"][0]["rgb"], "n_points": len(c["points"])}
                                 for c in img.settings["samples"]]
    assert res["colors_measured"] is True
    assert set(res["category_overlay"]) == {"analysis_id", "level", "width", "height"}
    assert res["settings"]["recipe"] == scene["recipe"] and res["settings"]["samples"] == img.settings["samples"]
    assert len(res["rows"]) == len(scene["objects"])
    for row in res["rows"]:
        lab = row["label"]
        ratios, colors = want["ratios"][lab], want["colors"][lab]
        v = row["values"]
        for n in names:
            assert v["cat_px:" + n] == ratios["counts"][n]
            assert v["cat_pct:" + n] == ratios["ratios_pct"][n]
        assert v["cat_bg_px"] == ratios["excluded_px"]
        for key, _name, field, _d in COLOR_KEYS:
            assert v[key] == colors[field]
    for row, t in match_objects(res["rows"], scene["objects"]):
        for n in names:
            assert abs(row["values"]["cat_pct:" + n] - t["pct"][n]) <= 0.5
    for key in ["cat_pct:" + n for n in names] + [k for k, *_ in COLOR_KEYS]:
        assert key in res["summary"]["means"]
    return res, want


def test_잎_변색_병반_결과_열과_값은_엔진_그대로(api, scenes):
    a = open_leaf(api, scenes)
    pick_all(api, a, pts(scenes["leaf"]), LEAF_ORDER)
    api.analyze(a)
    check_result(api, a, scenes["leaf"], "잎", LEAF_ORDER, sg=False)


def test_종자_색_비율은_색_열_뒤에_SG_여섯_열(api, scenes):
    (b,) = api.open(scenes["seed"]["path"])
    assert put_recipe(api, "seed_color").status_code == 200
    api.load(b)
    pick_all(api, b, pts(scenes["seed"]), SEED_ORDER)
    api.analyze(b)
    res, _ = check_result(api, b, scenes["seed"], "종자", SEED_ORDER, sg=True)
    assert res["sg_measured"] is True


def expected_overlay(cat, labels, samples, level):
    h, w = labels.shape
    sh, sw = pyramid_shapes(h, w)[level]
    ys = np.minimum(((2 * np.arange(sh) + 1) * h) // (2 * sh), h - 1)
    xs = np.minimum(((2 * np.arange(sw) + 1) * w) // (2 * sw), w - 1)
    out = np.zeros((sh, sw, 4), np.uint8)
    for i, y in enumerate(ys):
        for j, x in enumerate(xs):
            k = int(cat[y, x])
            if labels[y, x] > 0 and not samples[k]["background"]:
                out[i, j, :3] = samples[k]["points"][0]["rgb"]
                out[i, j, 3] = 255
    return out


def test_겹쳐_보기_PNG_는_규칙대로_만든_배열과_같다(api, scenes):
    a = open_leaf(api, scenes)
    pick_all(api, a, pts(scenes["leaf"]), LEAF_ORDER)
    api.analyze(a)
    res = api.result(a)
    ov = res["category_overlay"]
    assert ov["analysis_id"] == res["analysis_id"] and ov["level"] == 0
    assert (ov["width"], ov["height"]) == (940, 860)
    r = api.get("/api/images/%s/category-overlay?analysis=%s" % (a, ov["analysis_id"]))
    assert r.status_code == 200 and r.mimetype == "image/png"
    assert r.headers["X-Plantimg-Analysis"] == ov["analysis_id"]
    assert r.headers["X-Plantimg-Version"] == str(api.version(a)) and r.headers["Cache-Control"] == "no-store"
    bgra = cv2.imdecode(np.frombuffer(r.data, np.uint8), cv2.IMREAD_UNCHANGED)
    assert bgra.shape == (860, 940, 4)
    rgba = cv2.cvtColor(bgra, cv2.COLOR_BGRA2RGBA)
    samples = img_of(api, a).settings["samples"]
    want = direct(read_image(scenes["leaf"]["path"]), samples, res["scale"]["mm_per_px"], "잎")
    exp = expected_overlay(want["category_labels"], want["labels"], samples, 0)
    assert np.array_equal(rgba, exp)
    assert (rgba[..., 3][want["labels"] == 0] == 0).all()
    # 없는 보관본·범주 없는 보관본·없는 사진
    fail(api.get("/api/images/%s/category-overlay?analysis=없음" % a), 404, "no_overlay")
    fail(api.get("/api/images/%s/category-overlay" % a), 404, "no_overlay")
    assert_error(api.get("/api/images/없음/category-overlay?analysis=a1"), 404, "not_found_image")
    (s,) = api.open(scenes["seed"]["path"])
    assert put_recipe(api, "seed_shape").status_code == 200
    api.load(s)
    api.analyze(s)
    aid = api.result(s)["analysis_id"]
    fail(api.get("/api/images/%s/category-overlay?analysis=%s" % (s, aid)), 404, "no_overlay")


def test_겹쳐_보기_표본_자리는_큰_사진에서_가장_가까운_픽셀(scenes):
    """단계 L>0 에서 표본 자리 공식(2.4.2)을 viewer 함수와 따로 견줍니다(작은 합성 배열)."""
    from plantimg.app.viewer import category_overlay, overlay_level
    h, w = 5000, 4100
    assert overlay_level(h, w)[0] == 2
    rng = np.random.default_rng(5)
    cat = rng.integers(0, 3, size=(h, w)).astype(np.uint8)
    labels = (rng.random((h, w)) > 0.3).astype(np.int32)
    samples = [{"name": "배경", "background": True, "points": [{"rgb": [1, 2, 3]}]},
               {"name": "가", "background": False, "points": [{"rgb": [10, 20, 30]}]},
               {"name": "나", "background": False, "points": [{"rgb": [200, 100, 50]}]}]
    rgba, meta = category_overlay(cat, labels, [c["points"][0]["rgb"] for c in samples],
                                  [c["background"] for c in samples])
    level = meta["level"]
    sh, sw = pyramid_shapes(h, w)[level]
    assert (meta["height"], meta["width"]) == (sh, sw) == rgba.shape[:2]
    ys = np.minimum(np.floor((np.arange(sh) + 0.5) * h / sh).astype(int), h - 1)
    xs = np.minimum(np.floor((np.arange(sw) + 0.5) * w / sw).astype(int), w - 1)
    small_cat = cat[np.ix_(ys, xs)]
    small_lab = labels[np.ix_(ys, xs)]
    pal = np.zeros((3, 4), np.uint8)
    for i, c in enumerate(samples):
        if not c["background"]:
            pal[i, :3] = c["points"][0]["rgb"]
            pal[i, 3] = 255
    exp = pal[small_cat]
    exp[small_lab == 0] = 0
    assert np.array_equal(rgba, exp)


# ---------------------------------------------------------------------------
# POST /api/images/<id>/recipe (3.2)
# ---------------------------------------------------------------------------

def test_사진_레시피_바꾸기_갈래(api, scenes):
    a, b = api.open(scenes["leaf"]["path"], scenes["leaf"]["clean_path"])
    api.load(a)
    url = "/api/images/%s/recipe"
    fail(api.post(url % a, {"recipe": "없음", "base_version": api.version(a)}), 400, "unknown_recipe")
    assert_error(api.post(url % a, {"recipe": "leaf_lesion"}), 400, "no_version")
    # 분석하지 않은 사진: 바로 바꾸고 기록 한 줄
    v = api.version(a)
    r = api.post(url % a, {"recipe": "leaf_lesion", "base_version": v})
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert set(body) == {"image_id", "version", "status", "history", "job_id", "settings", "missing", "warnings"}
    assert body["job_id"] is None and body["version"] == v + 1 and body["missing"] == LEAF_ORDER
    assert body["history"]["undo_text"] == "레시피 바꾸기" and body["settings"]["recipe"] == "leaf_lesion"
    assert api.get("/api/state").get_json()["recipe_id"] == "seed_shape"      # 세션 지금 레시피는 그대로
    # 같은 레시피면 아무것도 하지 않음
    r = api.post(url % a, {"recipe": "leaf_lesion", "base_version": body["version"]})
    assert r.status_code == 200 and r.get_json()["version"] == body["version"] and r.get_json()["job_id"] is None
    # 되돌리기는 종자 형태로
    assert api.undo(a).status_code == 200 and api.info(a)["settings"]["recipe"] == "seed_shape"
    # 분석한 사진 + 표본 모자람: 바로 바꾸고 지난 결과는 그대로, 상태는 stale
    api.analyze(a)
    aid = api.result(a)["analysis_id"]
    r = api.post(url % a, {"recipe": "leaf_lesion", "base_version": api.version(a)})
    assert r.status_code == 200 and r.get_json()["job_id"] is None and r.get_json()["status"] == "stale"
    assert api.result(a)["analysis_id"] == aid
    assert api.info(a)["settings"]["recipe"] == "leaf_lesion"
    # 표본을 다 찍은 뒤, 종자 형태로 분석한 다른 사진 b 를 leaf_lesion 으로: 작업(202) 하나로 다시 분석
    pick_all(api, a, pts(scenes["leaf"]), LEAF_ORDER)
    api.load(b)
    api.analyze(b)
    r = api.post(url % b, {"recipe": "leaf_lesion", "base_version": api.version(b)})
    assert r.status_code == 202, r.get_json()
    api.done(r)
    res = api.result(b)
    assert res["settings"]["recipe"] == "leaf_lesion" and res["history"]["undo_text"] == "레시피 바꾸기"
    assert api.info(b)["status"] == "analyzed" and "categories" in res
    assert plain(res["settings"]["samples"]) == plain(api.session.current_samples["leaf_lesion"])


def test_기다리는_분석이_있는데_분석할_수_없으면_사진_레시피_바꾸기는_409(tmp_path, scenes):
    api, jobs = held(tmp_path)
    try:
        (a,) = api.open(scenes["leaf"]["path"])
        api.load(a)
        gate, _ = block(jobs)
        r = api.post("/api/images/%s/analyze" % a, {"base_version": api.version(a)})
        v = api.version(a)
        fail(api.post("/api/images/%s/recipe" % a, {"recipe": "leaf_lesion", "base_version": v}), 409, "busy")
        assert api.version(a) == v
        # 분석할 수 있는 자동 임계값 레시피면 받음(기다리는 분석을 새 작업이 대신함)
        r2 = api.post("/api/images/%s/recipe" % a, {"recipe": "leaf_shape", "base_version": v})
        assert r2.status_code == 202, r2.get_json()
        gate.set()
        assert api.job(r.get_json()["job_id"])["status"] == "superseded"
        assert api.job(r2.get_json()["job_id"])["status"] == "done"
        assert api.info(a)["settings"]["recipe"] == "leaf_shape"
    finally:
        api.session.close()


def test_PUT_recipe_의_image_id_가_분석한_사진이면_사진_레시피도_바꾼다(api, scenes):
    (a,) = api.open(scenes["leaf"]["path"])
    api.load(a)
    api.analyze(a)
    r = put_recipe(api, "leaf_shape", image_id=a)
    assert r.status_code == 202, r.get_json()
    body = r.get_json()
    assert body["image"]["image_id"] == a and body["image"]["job_id"]
    api.job(body["image"]["job_id"])
    res = api.result(a)
    assert res["settings"]["recipe"] == "leaf_shape" and res["colors_measured"] is True
    assert "categories" not in res and "category_overlay" not in res


# ---------------------------------------------------------------------------
# ③-ㄱ 설정 이어받기 ⓐ~ⓔ (2.2.1) [C-03]
# ---------------------------------------------------------------------------

def keep(img):
    return img.settings["recipe"], copy.deepcopy(img.settings.get("samples"))


def test_ㄱ_설정_이어받기(api, scenes):
    a = open_leaf(api, scenes)
    pick_all(api, a, pts(scenes["leaf"]), LEAF_ORDER)
    img = img_of(api, a)
    before = keep(img)
    api.analyze(a)                                                  # ⓐ
    assert keep(img) == before
    arch = img.archives[img.analysis]
    assert (arch["settings"]["recipe"], arch["settings"]["samples"]) == before
    assert arch["recipe"] == load_recipe("leaf_lesion") and arch["recipe"] is not api.session.recipes["leaf_lesion"]
    assert api.undo(a).status_code == 200 and keep(img) == before   # ⓑ
    assert api.undo(a, "redo").status_code == 200 and keep(img) == before
    r = api.put("/api/images/%s/scale" % a, {"method": "dpi", "dpi": 1200, "base_version": api.version(a)})
    assert r.get_json()["job_id"] and api.job(r.get_json()["job_id"])["status"] == "done"   # ⓒ
    assert keep(img) == before and img.archives[img.analysis]["settings"]["samples"] == before[1]
    assert api.undo(a).status_code == 200 and keep(img) == before
    api.analyze(a, reset_settings=True, settings={"fill": True})    # ⓓ
    assert keep(img) == before
    # ⓔ 종자 형태
    (s,) = api.open(scenes["seed"]["path"])
    assert put_recipe(api, "seed_shape").status_code == 200
    api.load(s)
    api.analyze(s, settings={"split": True})
    assert img_of(api, s).settings["recipe"] == "seed_shape" and "samples" not in img_of(api, s).settings
    assert api.undo(s).status_code == 200 and api.info(s)["settings"]["recipe"] == "seed_shape"
    assert api.undo(s, "redo").status_code == 200 and api.result(s)["settings"]["recipe"] == "seed_shape"


# ---------------------------------------------------------------------------
# ③-ㄴ 지금 표본색과 되돌리기 ⓕ~ⓘ (2.3) [C-04, C-05]
# ---------------------------------------------------------------------------

def two_leaves(api, scenes):
    a, b = api.open(scenes["leaf"]["path"], scenes["leaf"]["clean_path"])
    assert put_recipe(api, "leaf_lesion").status_code == 200
    return a, b


def cur(api):
    return copy.deepcopy(api.session.current_samples["leaf_lesion"])


def test_ㄴ_f_다른_사진의_축척_되돌리기는_지금_표본색을_바꾸지_않는다(api, scenes):
    a, b = two_leaves(api, scenes)
    api.load(a)
    x, y = pts(scenes["leaf"])["건전"]
    assert samples_req(api, a, "add_point", category="건전", x=x, y=y).status_code == 200
    made = cur(api)
    assert any(c["points"] for c in made)
    assert api.put("/api/images/%s/scale" % b, {"method": "dpi", "dpi": 1200,
                                                 "base_version": api.version(b)}).status_code == 200
    assert api.undo(b).status_code == 200
    assert cur(api) == made
    assert img_of(api, a).settings["samples"] == made and img_of(api, b).settings["samples"] == made


def test_ㄴ_g_분석_전_사진의_축척_되돌리기는_옛_표본색을_살리지_않는다(api, scenes):
    a, b = two_leaves(api, scenes)
    old = cur(api)
    assert api.put("/api/images/%s/scale" % a, {"method": "dpi", "dpi": 1200,
                                                 "base_version": api.version(a)}).status_code == 200
    api.load(b)
    x, y = pts(scenes["leaf"])["황화"]
    assert samples_req(api, b, "add_point", category="황화", x=x, y=y).status_code == 200
    made = cur(api)
    assert made != old and img_of(api, a).settings["samples"] == made
    assert api.undo(a).status_code == 200
    assert img_of(api, a).settings["samples"] == made and cur(api) == made
    assert api.undo(a, "redo").status_code == 200
    assert img_of(api, a).settings["samples"] == made and cur(api) == made


def test_ㄴ_h_분석한_사진의_표본색_되돌리기는_지금_표본색이_된다(api, scenes):
    a, b = two_leaves(api, scenes)
    api.load(a)
    pick_all(api, a, pts(scenes["leaf"]), LEAF_ORDER)
    api.analyze(a)
    restored = cur(api)
    x, y = pts(scenes["leaf"])["괴사"]
    assert samples_req(api, a, "add_point", category="괴사", x=x + 1, y=y).status_code == 200
    made = cur(api)
    assert img_of(api, b).settings["samples"] == made
    r = api.undo(a)
    assert r.status_code == 200 and "samples" in r.get_json()["changed"]
    assert cur(api) == restored and img_of(api, b).settings["samples"] == restored
    assert api.info(a)["status"] == "analyzed"
    assert api.undo(a, "redo").status_code == 200
    assert cur(api) == made and img_of(api, b).settings["samples"] == made


def test_ㄴ_i_물체_빼기와_축척_되돌리기는_지금_표본색과_다른_사진을_바꾸지_않는다(api, scenes):
    a, b = two_leaves(api, scenes)
    api.load(a)
    pick_all(api, a, pts(scenes["leaf"]), LEAF_ORDER)
    api.analyze(a)
    x, y = pts(scenes["leaf"])["황화"]
    assert samples_req(api, a, "add_point", category="황화", x=x + 2, y=y).status_code == 200
    made = cur(api)
    api.analyze(a)
    b_before = copy.deepcopy(img_of(api, b).settings)
    assert api.edit(a, "exclude", [1]).status_code == 200
    assert api.undo(a).status_code == 200
    r = api.put("/api/images/%s/scale" % a, {"method": "dpi", "dpi": 1200, "base_version": api.version(a)})
    assert r.get_json()["job_id"] and api.job(r.get_json()["job_id"])["status"] == "done"
    assert api.undo(a).status_code == 200
    assert api.undo(a, "redo").status_code == 200
    assert cur(api) == made and img_of(api, b).settings == b_before


# ---------------------------------------------------------------------------
# ③-ㄷ 표본 찍기는 작업·보관본을 만들지 않음 (3.3) [C-07]
# ---------------------------------------------------------------------------

def test_ㄷ_분석한_사진에서_다섯_번_찍어도_작업이_없다(tmp_path, scenes):
    api, jobs = held(tmp_path)
    try:
        a = open_leaf(api, scenes)
        pick_all(api, a, pts(scenes["leaf"]), LEAF_ORDER)
        api.analyze(a)
        img = img_of(api, a)
        calls = []
        real = jobs.submit

        def counted(*args, **kw):
            calls.append(args[0] if args else kw.get("kind"))
            return real(*args, **kw)

        jobs.submit = counted
        n_arch, n_undo = len(img.archives), len(img.undo)
        x, y = pts(scenes["leaf"])["건전"]
        for i in range(5):
            r = samples_req(api, a, "add_point", category="건전", x=x + i, y=y)
            assert r.status_code == 200 and r.get_json()["job_id"] is None
        assert calls == [] and len(img.archives) == n_arch and len(img.undo) == n_undo + 5
        assert api.info(a)["status"] == "stale"
        api.analyze(a)
        assert len(calls) == 1 and len(img.archives) == n_arch + 1
        # 기다리는 분석 중에는 409 busy, 아무것도 바뀌지 않음
        gate, _ = block(jobs)
        r = api.post("/api/images/%s/analyze" % a, {"base_version": api.version(a), "settings": {"fill": True}})
        assert r.status_code == 202
        v, s, h = api.version(a), copy.deepcopy(img.settings), [e["kind"] for e in img.undo]
        fail(samples_req(api, a, "add_point", category="건전", x=x, y=y), 409, "busy")
        assert api.version(a) == v and img.settings == s and [e["kind"] for e in img.undo] == h
        gate.set()
        api.job(r.get_json()["job_id"])
    finally:
        api.session.close()


# ---------------------------------------------------------------------------
# ③-ㄹ 내보내기 표지 [C-01], ③-ㅁ 분석조건.json 의 recipe.file [C-08]
# ---------------------------------------------------------------------------

def export_capture(api, monkeypatch):
    seen = []
    real = engine.export_results

    def wrapped(images, *args, **kw):
        seen.append({"images": images, "kw": kw})
        return real(images, *args, **kw)

    monkeypatch.setattr(engine, "export_results", wrapped)
    return seen


def test_ㄹ_내보내기_항목의_색_표지(api, scenes, monkeypatch):
    seen = export_capture(api, monkeypatch)
    a = open_leaf(api, scenes)
    pick_all(api, a, pts(scenes["leaf"]), LEAF_ORDER)
    api.analyze(a)
    (s,) = api.open(scenes["seed"]["path"])
    assert put_recipe(api, "seed_shape").status_code == 200
    api.load(s)
    api.analyze(s)
    out = api.done(api.post("/api/export", {}))
    entries = {e["name"]: e for e in seen[-1]["images"]}
    leaf, seed = entries["잎두장_번짐.png"], entries["낟알색_번짐.png"]
    assert leaf["category_columns"] is True and leaf["color_columns"] is True
    assert "category_columns" not in seed and "color_columns" not in seed
    assert leaf["category_names"] == LEAF_ORDER and leaf["category_background"] == ["배경"]
    assert list(leaf["category_samples"]) == LEAF_ORDER
    assert leaf["samples"] == plain(img_of(api, a).settings["samples"])
    assert leaf["recipe_id"] == "leaf_lesion" and seed["recipe_id"] == "seed_shape"
    assert seen[-1]["kw"]["recipe_name"] == "여러 레시피" and seen[-1]["kw"]["recipe"] is None
    assert [(r["id"], r["count"]) for r in seen[-1]["kw"]["recipes"]] == [("leaf_lesion", 1), ("seed_shape", 1)]
    assert out["recipes"] == [{"id": "leaf_lesion", "name": "잎 변색·병반", "count": 1},
                              {"id": "seed_shape", "name": "종자 형태", "count": 1}]
    assert "여러_레시피" in out["folder_name"]


def test_ㅁ_분석조건_json_의_recipe_file_은_보관본_사본(api, scenes):
    import json
    a = open_leaf(api, scenes)
    pick_all(api, a, pts(scenes["leaf"]), LEAF_ORDER)
    api.analyze(a)
    held_recipe = api.session.recipes["leaf_lesion"]
    held_recipe["note"] = "분석 뒤에 바뀐 설명"          # 레시피를 덮어쓴 것과 같은 효과
    held_recipe["name"] = "바뀐 이름"
    out = api.done(api.post("/api/export", {}))
    assert "recipes" not in out
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        rec = json.load(f)
    assert rec["recipe"]["file"] == load_recipe("leaf_lesion")
    assert rec["recipe"]["name"] == "잎 변색·병반"
    assert "recipes" not in rec


# ---------------------------------------------------------------------------
# ③-ㅂ 목록에 없는 id 의 생성자 레시피 [C-09], ③-ㅅ 정의 문구의 출처 [C-12]
# ---------------------------------------------------------------------------

def test_ㅂ_목록에_없는_id_의_생성자_레시피(tmp_path, scenes):
    r = dict(load_recipe(), id="분리 켬", settings={"split": True})
    api = make_client(tmp_path, recipe=r)
    try:
        st = api.get("/api/state").get_json()
        assert st["recipe_id"] == "분리 켬"
        assert [x["id"] for x in st["recipes"]] == ["분리 켬", "seed_shape", "seed_color", "leaf_shape",
                                                   "leaf_lesion", "seed_shape_samples"]   # Phase 11(P11-C) 다섯째
        assert st["recipes"][0]["group"] == "기본" and st["recipes"][0]["settings"] == {"split": True}
        (a,) = api.open(scenes["seed"]["path"])
        assert api.info(a)["settings"]["recipe"] == "분리 켬"
        assert put_recipe(api, "seed_shape").status_code == 200
        assert api.info(a)["settings"]["recipe"] == "seed_shape"
        assert put_recipe(api, "분리 켬").status_code == 200
        assert api.info(a)["settings"]["recipe"] == "분리 켬"
        assert api.get("/api/state").get_json()["recipe"]["settings"] == {"split": True}
    finally:
        api.session.close()
    with pytest.raises(ValueError):
        make_client(tmp_path, recipe=dict(load_recipe(), id="user:x"), name="결과2")


def test_ㅅ_정의_문구는_보관본_레시피에서(api, scenes):
    a = open_leaf(api, scenes)
    pick_all(api, a, pts(scenes["leaf"]), LEAF_ORDER)
    api.analyze(a)
    (s,) = api.open(scenes["seed"]["path"])
    assert put_recipe(api, "seed_color").status_code == 200
    api.load(s)
    pick_all(api, s, pts(scenes["seed"]), SEED_ORDER)
    api.analyze(s)
    # 세션 레시피를 바꾸고, 세션이 든 dict 의 정의도 바꿔 봄(보관본 사본은 그대로여야 함)
    for rid in ("leaf_lesion", "seed_color", "leaf_shape"):
        api.session.recipes[rid]["definition"] = "타원"
    assert put_recipe(api, "leaf_shape").status_code == 200
    leaf, seed = api.result(a), api.result(s)
    assert leaf["definition"] == "Feret" and seed["definition"] == "Feret"
    assert "SG" not in leaf["definitions"] and "SG" in seed["definitions"]
    assert seed["sg_measured"] is True and leaf["sg_measured"] is False
