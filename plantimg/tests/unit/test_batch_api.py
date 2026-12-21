"""Phase 7 모두 분석: 화면 서버 경로 시험(DESIGN_P7 7.2 의 test_batch_api.py, C-18·C-21). Flask 손님으로 부릅니다.
사진은 합성 사진입니다(실제 사진이 아닙니다)."""

import os
import sys
import threading

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import batch_scenes as S  # noqa: E402
from test_app_api import BASE, TOKEN, assert_error  # noqa: E402
from test_batch_session import Gate, plan, start  # noqa: E402

from plantimg.app.server import BATCH_ALLOWED_ROUTES, BATCH_BLOCKED_ROUTES, TOKEN_HEADER  # noqa: E402

BATCH_ROUTES = (("GET", "/api/batch/plan"), ("POST", "/api/batch"), ("POST", "/api/batch/stop"))


@pytest.fixture
def setup(tmp_path):
    info = S.make_folder(tmp_path / "사진", n=3, extras=False)
    api = S.client(tmp_path)
    ids = api.open(info["folder"])
    yield api, ids
    api.session.close()


def _rules(app):
    out = set()
    for rule in app.url_map.iter_rules():
        for m in rule.methods or ():
            if m in ("POST", "PUT", "DELETE"):
                out.add((m, rule.rule))
    return out


def test_모든_바꾸는_경로는_막음_또는_받음_목록에_정확히_하나(setup):
    api, _ids = setup
    rules = _rules(api.app)
    blocked, allowed = set(BATCH_BLOCKED_ROUTES), set(BATCH_ALLOWED_ROUTES)
    assert not blocked & allowed
    assert len(blocked) == len(BATCH_BLOCKED_ROUTES) and len(allowed) == len(BATCH_ALLOWED_ROUTES)
    assert rules == blocked | allowed, (rules - (blocked | allowed), (blocked | allowed) - rules)
    for route in BATCH_ROUTES:
        assert route in rules or route[0] == "GET"


def _request(api, method, rule, pid, v):
    url = rule.replace("<image_id>", pid)
    bodies = {
        "/api/recipe": {"recipe": "leaf_shape"},
        "/api/recipes": {"name": "새 레시피"},
        "/api/export": {},
        "/api/batch": {"image_id": pid, "base_version": v, "image_ids": [pid]},
    }
    body = bodies.get(rule, {"base_version": v, "action": "exclude", "labels": [1], "method": "none",
                             "recipe": "leaf_shape"})
    return api.post(url, body, method=method)


def test_막음_목록의_경로는_일괄_중_409(setup):
    api, ids = setup
    p = ids[2]
    api.load(p)
    api.analyze(p)
    gate = Gate(hold={1})
    api.session.batch_before_photo = gate
    assert start(api, ids[0], ids[:2]).status_code == 202
    gate.wait_at(1)
    v = api.version(p)
    st = api.get("/api/state").get_json()
    for method, rule in BATCH_BLOCKED_ROUTES:
        assert_error(_request(api, method, rule, p, v), 409, "batch_running")
    assert api.version(p) == v
    st2 = api.get("/api/state").get_json()
    assert [(im["id"], im["version"]) for im in st2["images"]] == [(im["id"], im["version"]) for im in st["images"]]
    assert st2["recipe"] == st["recipe"]
    gate.release(1)
    assert api.job("b1")["status"] == "done"


def test_세_경로는_토큰_Host_Origin_검사를_거친다(setup):
    api, ids = setup
    c = api.c
    for method, url, body in (("GET", "/api/batch/plan?image_id=%s" % ids[0], None),
                              ("POST", "/api/batch", {"image_id": ids[0], "base_version": 0, "image_ids": ids}),
                              ("POST", "/api/batch/stop", {"batch_id": "b1"})):
        bad_host = c.open(url, method=method, base_url="http://evil.example:80", json=body,
                          headers={TOKEN_HEADER: TOKEN, "Origin": BASE})
        assert bad_host.status_code in (400, 403), (url, bad_host.status_code)
        if method == "POST":
            no_token = c.open(url, method=method, base_url=BASE, json=body, headers={"Origin": BASE})
            assert no_token.status_code == 403, url
            bad_origin = c.open(url, method=method, base_url=BASE, json=body,
                                headers={TOKEN_HEADER: TOKEN, "Origin": "http://evil.example"})
            assert bad_origin.status_code == 403, url
    assert api.session.batch_active is None and api.session.batches == {}


def test_오류_꼴(setup):
    api, ids = setup
    assert_error(api.get("/api/batch/plan?image_id=p99"), 404, "not_found_image")
    assert_error(api.get("/api/jobs/b7"), 404, "unknown_job")
    assert_error(api.post("/api/batch/stop", {"batch_id": "b7"}), 404, "unknown_job")
    assert_error(api.post("/api/batch", {"image_id": ids[0], "base_version": 99, "image_ids": ids}), 409,
                 "version_conflict")
    assert_error(api.post("/api/batch", {"image_id": ids[0], "base_version": 0, "image_ids": "p1"}), 400,
                 "bad_batch_body")
    assert_error(api.post("/api/batch", {"retry": 1, "image_ids": ids}), 400, "bad_batch_body")
    # 모두 이미 같은 설정으로 분석했으면 400 no_images(skipped 함께)
    for pid in ids:
        api.load(pid)
        api.analyze(pid)
    body = assert_error(api.post("/api/batch", {"image_id": ids[0], "base_version": api.version(ids[0]),
                                                "image_ids": ids}), 400, "no_images")
    assert body["error"]["message"] == "분석할 사진이 없습니다."
    assert body["error"]["advice"] == "모두 지금 설정으로 분석했습니다."
    assert [e["code"] for e in body["skipped"]] == ["already"] * 3
    # 지금 사진 레시피 ≠ 세션 레시피 → 409 batch_recipe_differs
    api.put("/api/recipe", {"recipe": "leaf_shape"})
    assert_error(plan(api, ids[0]), 409, "batch_recipe_differs")


def test_일괄이_돌면_409_batch_running_과_jobs_경로(setup):
    api, ids = setup
    gate = Gate(hold={1})
    api.session.batch_before_photo = gate
    assert start(api, ids[0], ids).status_code == 202
    gate.wait_at(1)
    assert_error(start(api, ids[0], ids), 409, "batch_running")
    assert_error(plan(api, ids[0]), 409, "batch_running")
    r = api.get("/api/jobs/b1")
    assert r.status_code == 200 and r.get_json()["kind"] == "batch"
    gate.release(1)
    assert api.job("b1")["batch"]["analyzed"] == 3
