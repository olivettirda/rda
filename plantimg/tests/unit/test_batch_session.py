"""Phase 7 모두 분석: 서버 단위 시험(DESIGN_P7 7.2). 세션은 Flask 손님(batch_scenes.client)으로 부르고, 필요한 곳은
Session 을 바로 봅니다. 사진은 모두 합성 사진입니다(실제 사진이 아닙니다)."""

import copy
import os
import shutil
import struct
import sys
import threading
import time

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import batch_scenes as S  # noqa: E402
from test_app_api import assert_error  # noqa: E402

from plantimg import io as image_io  # noqa: E402
from plantimg.api import read_image, write_image  # noqa: E402
from plantimg.app import jobs as jobs_mod  # noqa: E402
from plantimg.app.jobs import JobError, JobQueue, describe_error  # noqa: E402
from plantimg.app.session import BATCH_HISTORY_TEXT, TEXT  # noqa: E402

UNREADABLE = "이 파일을 사진으로 읽지 못했습니다."
JOB_KEYS = {"id", "kind", "image_id", "status", "step", "steps", "text", "progress_text", "elapsed_s", "batch"}
BATCH_KEYS = {"total", "analyzed", "failed", "skipped", "done", "current", "analyzed_ids", "failures", "not_done",
              "stop_requested", "stopped", "warnings", "retry_from"}


class Gate:
    """k번째 사진을 분석하기 직전에 붙잡는 관문(session.batch_before_photo)."""

    def __init__(self, hold=()):
        self.hold = set(hold)
        self.at = {}
        self.go = {}
        self.seen = []
        self.lock = threading.Lock()

    def __call__(self, k):
        with self.lock:
            self.seen.append(k)
            at = self.at.setdefault(k, threading.Event())
            go = self.go.setdefault(k, threading.Event())
        at.set()
        if k in self.hold:
            go.wait(60)

    def wait_at(self, k):
        with self.lock:
            at = self.at.setdefault(k, threading.Event())
        assert at.wait(60), k

    def release(self, k):
        with self.lock:
            self.go.setdefault(k, threading.Event())
        self.go[k].set()


def folder_api(tmp_path, n=4, extras=False, no_dpi=(), **kw):
    info = S.make_folder(tmp_path / "사진", n=n, extras=extras, no_dpi=no_dpi)
    api = S.client(tmp_path, **kw)
    ids = api.open(info["folder"])
    names = {pid: api.session.images[pid].name for pid in ids}
    return api, ids, names, info


@pytest.fixture
def made(tmp_path):
    out = []

    def make(*a, **kw):
        r = folder_api(tmp_path, *a, **kw)
        out.append(r[0])
        return r
    yield make
    for api in out:
        api.session.close()


def plan(api, pid):
    return api.get("/api/batch/plan?image_id=%s" % pid)


def start(api, pid, ids=None):
    body = {"image_id": pid, "base_version": api.version(pid), "image_ids": list(ids if ids is not None else [])}
    if ids is None:
        p = S.ok(plan(api, pid))
        body["image_ids"] = [e["id"] for e in p["targets"] + p["cannot"]]
    return api.post("/api/batch", body)


def run(api, pid, ids=None):
    r = start(api, pid, ids)
    assert r.status_code == 202, r.get_json()
    view = api.job(r.get_json()["job_id"])
    assert view["status"] == "done", view
    return view


def by_name(names, name):
    return [pid for pid, n in names.items() if n == name][0]


# ---------------------------------------------------------------------------

def test_계획_대상_건너뜀_못함(made):
    api, ids, names, info = made(n=3, extras=True, no_dpi=(3,))
    s = api.session
    first = by_name(names, "현미 (001).png")
    broken = by_name(names, "깨진 사진.png")
    # 이미 읽기에 실패한 사진은 no_scale 에 세지 않음(C-05)
    r = api.post("/api/images/%s/load" % broken)
    assert api.job(r.get_json()["job_id"])["status"] == "error"
    api.load(first)
    api.analyze(first)
    p = S.ok(plan(api, first))
    assert p["image_id"] == first and p["recipe_id"] == "seed_shape" and p["recipe_name"] == "종자 형태"
    assert p["method_text"] == "Otsu 자동" and p["part_source"] is None
    assert [e["id"] for e in p["already"]] == [first]
    assert first not in [e["id"] for e in p["targets"]]
    assert p["no_scale"] == 1 and p["unit_mixed"] is True                  # 현미 (003) 만(깨진 PNG 는 셈하지 않음)
    assert p["cannot"] == [] and p["busy"] == [] and p["recipe_change"] == []
    # 축척 없는 사진 + 최소 면적(mm²) → 못 함 min_area_needs_scale
    api.analyze(first, settings={"min_area_mm2": 0.05})
    p = S.ok(plan(api, first))
    cannot = {e["name"]: e for e in p["cannot"]}
    assert cannot["현미 (003).png"]["code"] == "min_area_needs_scale"
    assert cannot["현미 (003).png"]["reason"] and cannot["현미 (003).png"]["advice"]
    assert s.batch_active is None
    assert_error(api.get("/api/batch/plan?image_id=p999"), 404, "not_found_image")


def test_계획의_레시피가_바뀌는_사진(made):
    api, ids, names, _ = made(n=3)
    a, b = ids[0], ids[1]
    S.put_recipe(api, "leaf_shape", a)
    api.load(a)
    api.analyze(a)
    S.put_recipe(api, "seed_shape", b)
    p = S.ok(plan(api, b))
    assert p["recipe_change"] == [{"id": a, "name": names[a], "recipe_name": "잎 면적·형태"}]
    assert a in [e["id"] for e in p["targets"]]                              # 대상에서 빠지지 않음(Q15)


def test_지금_사진_레시피가_다르면_막는다(made):
    api, ids, names, _ = made(n=2)
    a = ids[0]
    S.put_recipe(api, "leaf_shape", a)
    api.load(a)
    api.analyze(a)
    api.put("/api/recipe", {"recipe": "seed_shape"})                          # 세션 레시피만 바꿈
    before = api.get("/api/state").get_json()
    assert_error(plan(api, a), 409, "batch_recipe_differs")
    assert_error(start(api, a, ids), 409, "batch_recipe_differs")
    assert api.get("/api/state").get_json() == before


def test_계획은_상태를_바꾸지_않는다(made):
    api, ids, names, _ = made(n=3)
    api.load(ids[0])
    st = api.get("/api/state").get_json()
    infos = [api.info(i) for i in ids]
    S.ok(plan(api, ids[0]))
    assert api.get("/api/state").get_json() == st
    assert [api.info(i) for i in ids] == infos


def test_시작_응답과_진행_꼴(made):
    api, ids, names, _ = made(n=3)
    gate = Gate(hold={2})
    api.session.batch_before_photo = gate
    r = start(api, ids[0])
    assert r.status_code == 202
    body = r.get_json()
    assert set(body) == {"job_id", "batch_id", "total", "targets", "skipped", "failed_now", "warnings"}
    assert body["job_id"] == body["batch_id"] == "b1" and body["total"] == 3
    gate.wait_at(2)
    view = api.get("/api/jobs/b1").get_json()
    assert set(view) == JOB_KEYS and set(view["batch"]) == BATCH_KEYS
    assert view["status"] == "running" and view["kind"] == "batch" and view["image_id"] is None
    assert view["progress_text"] == "3장 중 1장 분석함"
    assert view["text"] == "%s 를 분석하고 있습니다" % names[ids[1]]
    assert view["batch"]["current"] == {"id": ids[1], "name": names[ids[1]]}
    gate.release(2)
    view = api.job("b1")
    assert set(view) == JOB_KEYS | {"result"} and view["result"] == view["batch"]
    assert view["progress_text"] == "3장 중 3장 분석함 · 마쳤습니다"
    assert view["step"] == view["steps"] == 3
    assert api.get("/api/state").get_json()["batch"]["id"] == "b1"


def test_한_장이_실패해도_계속한다(made):
    api, ids, names, _ = made(n=2, extras=True)
    view = run(api, ids[0])
    b = view["batch"]
    assert b["failed"] == 2 and b["analyzed"] == 3
    assert [f["code"] for f in b["failures"]] == ["unreadable", "unreadable"]
    assert all(f["message"] == UNREADABLE and f["advice"] for f in b["failures"])
    assert view["progress_text"] == "5장 중 3장 분석함 · 실패 2장 · 마쳤습니다"
    broken = by_name(names, "깨진 사진.png")
    info = api.info(broken)
    assert info["batch_error"]["code"] == "unreadable" and info["batch_error"]["batch_id"] == "b1"
    brief = [im for im in api.get("/api/state").get_json()["images"] if im["id"] == broken][0]
    assert brief["batch_error"] == info["batch_error"]
    ok = [im for im in api.get("/api/state").get_json()["images"] if im["id"] == by_name(names, "현미 (001).png")][0]
    assert "batch_error" not in ok


def test_읽지_못한_사진은_설정_때문에_못_함이어도_읽지_못한_까닭을_보인다(made):
    """검증 재수정 U2: 앞 일괄에서 읽지 못해 실패한 사진(0바이트 등)은 최소 면적을 mm² 로 바꾼 뒤의 계획·시작에서도
    '축척이 없어 …' 가 아니라 '이 파일을 사진으로 읽지 못했습니다.' 로 보입니다(축척을 넣어도 분석할 수 없는 파일)."""
    api, ids, names, _ = made(n=2, extras=True)
    first = by_name(names, "현미 (001).png")
    api.load(first)
    view = run(api, first)
    zero = by_name(names, "빈 사진 (0바이트).png")
    assert {f["id"]: f["code"] for f in view["batch"]["failures"]}[zero] == "unreadable"
    api.analyze(first, settings={"min_area_mm2": 0.05})
    p = S.ok(plan(api, first))
    cannot = {e["id"]: e for e in p["cannot"]}
    assert cannot[zero]["code"] == "unreadable" and cannot[zero]["reason"] == UNREADABLE, cannot[zero]
    assert cannot[zero]["advice"] == TEXT["unreadable"][1]
    view = run(api, first)
    fails = {f["id"]: f for f in view["batch"]["failures"]}
    assert fails[zero]["code"] == "unreadable" and fails[zero]["message"] == UNREADABLE
    assert api.info(zero)["batch_error"]["message"] == UNREADABLE


def test_빈_사진은_실패가_아니다(made):
    api, ids, names, _ = made(n=1, extras=True)
    view = run(api, ids[0])
    empty = by_name(names, "빈 사진 (물체 없음).png")
    assert empty in view["batch"]["analyzed_ids"]
    assert api.result(empty)["rows"] == []


def test_멈추기는_지금_사진까지(made):
    api, ids, names, _ = made(n=4)
    gate = Gate(hold={2})
    api.session.batch_before_photo = gate
    assert start(api, ids[0]).status_code == 202
    gate.wait_at(2)
    assert S.ok(api.post("/api/batch/stop", {"batch_id": "b1"})) == {"batch_id": "b1", "stopping": True}
    assert api.get("/api/jobs/b1").get_json()["progress_text"] == "4장 중 1장 분석함 · 멈추는 중"
    gate.release(2)
    view = api.job("b1")
    b = view["batch"]
    assert b["stopped"] is True and b["analyzed_ids"] == ids[:2]
    assert b["not_done"] == [{"id": i, "name": names[i]} for i in ids[2:]]
    assert view["progress_text"] == "4장 중 2장 분석함 · 멈췄습니다"
    assert [api.info(i)["status"] for i in ids[2:]] == ["new", "new"]
    assert S.ok(api.post("/api/batch/stop", {"batch_id": "b1"})) == {"batch_id": "b1", "stopping": False}
    assert_error(api.post("/api/batch/stop", {"batch_id": "b9"}), 404, "unknown_job")


def test_일괄_중_바꾸는_요청은_409(made):
    api, ids, names, info = made(n=3)
    s = api.session
    api.load(ids[2])
    api.analyze(ids[2])
    gate = Gate(hold={1})
    s.batch_before_photo = gate
    assert start(api, ids[0], ids[:2]).status_code == 202
    gate.wait_at(1)
    v = api.version(ids[2])
    st = api.get("/api/state").get_json()
    p = ids[2]
    calls = [
        lambda: api.post("/api/images/%s/analyze" % p, {"base_version": v}),
        lambda: api.put("/api/images/%s/scale" % p, {"method": "none", "base_version": v}),
        lambda: api.post("/api/images/%s/scale/apply-folder" % p, {"base_version": v}),
        lambda: api.put("/api/recipe", {"recipe": "leaf_shape"}),
        lambda: api.post("/api/images/%s/recipe" % p, {"recipe": "leaf_shape", "base_version": v}),
        lambda: api.post("/api/images/%s/samples" % p, {"action": "add_point", "base_version": v}),
        lambda: api.post("/api/images/%s/regions" % p, {"action": "set_source", "source": "draw", "base_version": v}),
        lambda: api.post("/api/images/%s/edit" % p, {"action": "exclude", "labels": [1], "base_version": v}),
        lambda: api.post("/api/images/%s/undo" % p, {"base_version": v}),
        lambda: api.post("/api/images/%s/redo" % p, {"base_version": v}),
        lambda: api.post("/api/images/%s/remove" % p, {"base_version": v}),
        lambda: api.post("/api/export", {}),
        lambda: api.post("/api/recipes", {"name": "새 레시피"}),
        lambda: api.post("/api/batch", {"image_id": p, "base_version": v, "image_ids": [p]}),
        lambda: api.post("/api/images/%s/load" % p, {"reload": True}),
    ]
    for call in calls:
        body = assert_error(call(), 409, "batch_running")
        assert body["error"]["message"] == TEXT["batch_running"][0]
    assert api.version(p) == v
    # 받는 요청: 사진 바꾸기(load), 열기, GET
    assert api.post("/api/images/%s/load" % ids[1]).status_code == 202
    assert api.get("/api/state").status_code == 200 and api.info(p)["version"] == v
    gate.release(1)
    api.job("b1")
    st2 = api.get("/api/state").get_json()
    assert [im["id"] for im in st2["images"]] == [im["id"] for im in st["images"]]


def test_일괄_사진의_info_에_pending_batch(made):
    api, ids, names, _ = made(n=3)
    api.load(ids[2])
    gate = Gate(hold={1})
    api.session.batch_before_photo = gate
    assert start(api, ids[0], ids[:2]).status_code == 202
    gate.wait_at(1)
    info = api.info(ids[0])
    assert info["pending_batch"] == "b1" and info["pending_job"] and info["busy"] is True
    gate.release(1)
    api.job("b1")
    assert "pending_batch" not in api.info(ids[0])
    # 한 장 분석 중인 사진에는 pending_batch 키가 없음
    slow = threading.Event()
    orig = api.session._analysis_work

    def held(*a, **kw):
        slow.wait(30)
        return orig(*a, **kw)
    api.session._analysis_work = held
    try:
        r = api.post("/api/images/%s/analyze" % ids[2], {"base_version": api.version(ids[2])})
        info = api.info(ids[2])
        assert info["busy"] is True and "pending_batch" not in info
    finally:
        slow.set()
        api.job(r.get_json()["job_id"])
        api.session._analysis_work = orig


def test_일괄_중_사진_바꾸기가_장_사이에_돈다(made):
    api, ids, names, _ = made(n=3)
    gate = Gate(hold={1})
    api.session.batch_before_photo = gate
    assert start(api, ids[0], ids[:2]).status_code == 202
    gate.wait_at(1)
    load_id = api.post("/api/images/%s/load" % ids[2]).get_json()["job_id"]
    seen = {}
    orig = gate.__call__

    def watch(k):
        if k == 2:
            seen["load"] = api.session.jobs.get(load_id)["status"]
        orig(k)
    api.session.batches["b1"].before_photo = watch
    gate.release(1)
    api.job("b1")
    assert seen["load"] == "done"


def test_다시_시도는_처음_일괄의_틀(made, tmp_path):
    api, ids, names, info = made(n=2, extras=True)
    view = run(api, ids[0])
    broken = by_name(names, "깨진 사진.png")
    template = copy.deepcopy(api.session.batches["b1"].templates[broken])
    first = by_name(names, "현미 (001).png")
    api.analyze(first, settings={"split": True})                            # 지금 사진 설정을 바꿈
    shutil.copy2(os.path.join(info["folder"], "현미 (002).png"), os.path.join(info["folder"], "깨진 사진.png"))
    r = api.post("/api/batch", {"retry": True, "image_ids": [broken]})
    assert r.status_code == 202, r.get_json()
    v2 = api.job(r.get_json()["job_id"])
    assert v2["batch"]["analyzed_ids"] == [broken] and v2["batch"]["retry_from"] == ["b1"]
    img = api.session.images[broken]
    assert img.archives[img.analysis]["settings"] == template["settings"]
    assert "batch_error" not in api.info(broken)                             # test_성공하면_batch_error_가_지워진다
    assert_error(api.post("/api/batch", {"retry": "yes", "image_ids": [broken]}), 400, "bad_batch_body")
    assert_error(api.post("/api/batch", {"retry": True, "image_ids": "p1"}), 400, "bad_batch_body")


def test_모두_다시_시도는_사진마다_자기_틀(tmp_path):
    def scene(sub):
        info = S.make_folder(tmp_path / sub, n=2, extras=False)
        bad = {}
        for name in ("가.png", "나.png"):
            bad[name] = os.path.join(info["folder"], name)
            with open(bad[name], "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
        api = S.client(tmp_path / sub)
        ids = api.open(info["folder"])
        names = {pid: api.session.images[pid].name for pid in ids}
        x, y = by_name(names, "가.png"), by_name(names, "나.png")
        p1 = by_name(names, "현미 (001).png")
        run(api, p1, [p1, x])                                                  # b1: 기본 틀
        api.analyze(p1, settings={"split": True, "fill": False})
        run(api, p1, [p1, y])                                                  # b2: 다른 틀
        for name in ("가.png", "나.png"):
            shutil.copy2(os.path.join(info["folder"], "현미 (002).png"), bad[name])
        return api, x, y
    api, x, y = scene("한 번에")
    try:
        t1 = copy.deepcopy(api.session.batches["b1"].templates[x]["settings"])
        t2 = copy.deepcopy(api.session.batches["b2"].templates[y]["settings"])
        assert t1 != t2
        r = api.post("/api/batch", {"retry": True, "image_ids": [x, y]})
        v = api.job(r.get_json()["job_id"])
        assert v["batch"]["retry_from"] == ["b1", "b2"]
        s = api.session
        assert s.images[x].archives[s.images[x].analysis]["settings"] == t1
        assert s.images[y].archives[s.images[y].analysis]["settings"] == t2
        rows_all = (api.result(x)["rows"], api.result(y)["rows"])
    finally:
        api.session.close()
    api, x, y = scene("한 장씩")
    try:
        for pid in (x, y):
            api.job(api.post("/api/batch", {"retry": True, "image_ids": [pid]}).get_json()["job_id"])
        assert (api.result(x)["rows"], api.result(y)["rows"]) == rows_all
    finally:
        api.session.close()


def test_기록_글은_모두_분석이고_되돌릴_수_있다(made):
    api, ids, names, _ = made(n=2)
    run(api, ids[0])
    img = api.session.images[ids[1]]
    assert img.history()["undo_text"] == BATCH_HISTORY_TEXT == "모두 분석"
    S.ok(api.undo(ids[1]))
    assert api.session.images[ids[1]].analysis is None and api.info(ids[1])["status"] in ("new", "ready")


def test_일괄과_한_장_분석의_결과가_같다(tmp_path):
    info = S.make_folder(tmp_path / "사진", n=3, extras=False)
    a = S.client(tmp_path, name="가")
    b = S.client(tmp_path, name="나")
    try:
        ids = a.open(info["folder"])
        run(a, ids[0])
        ids_b = b.open(info["folder"])
        for pid in ids_b:
            b.load(pid)
            b.analyze(pid)
        assert [a.result(i)["rows"] for i in ids] == [b.result(i)["rows"] for i in ids_b]
        fa, fb = S.export(a)["folder"], S.export(b)["folder"]
        with open(os.path.join(fa, "개체별_결과.csv"), "rb") as f1, open(os.path.join(fb, "개체별_결과.csv"), "rb") as f2:
            assert f1.read() == f2.read()
    finally:
        a.session.close()
        b.session.close()


def test_내보내기는_실패_사진을_뺀다(made):
    api, ids, names, _ = made(n=2, extras=True)
    run(api, ids[0])
    res = S.export(api)
    left = {e["name"]: e["code"] for e in res["left_out"]}
    assert left == {"깨진 사진.png": "batch_failed_left_out", "빈 사진 (0바이트).png": "batch_failed_left_out"}
    assert TEXT["batch_failed_left_out"][0] in [e["reason"] for e in res["left_out"]]


def test_실패_사진은_예전_보관본이_있어도_뺀다(made):
    api, ids, names, info = made(n=2)
    target = by_name(names, "현미 (002).png")
    api.load(target)
    api.analyze(target)
    with open(os.path.join(info["folder"], "현미 (002).png"), "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + b"\x01" * 64)
    api.load(ids[0])
    api.analyze(ids[0], settings={"split": True})
    view = run(api, ids[0])
    assert [f["id"] for f in view["batch"]["failures"]] == [target]
    res = S.export(api)
    assert [e["id"] for e in res["left_out"]] == [target]
    assert [im["name"] for im in res["images"]] == ["현미 (001).png"]


def _p6_folder(tmp_path, p6, which):
    folder = tmp_path / ("사진 " + which)
    folder.mkdir()
    path = str(folder / os.path.basename(p6[which]["path"]))
    shutil.copy2(p6[which]["path"], path)
    return path


@pytest.fixture(scope="module")
def p6(tmp_path_factory):
    return S.phase6_scenes(tmp_path_factory.mktemp("부분 영역"))


def _embryo_cells(api, pid):
    res = api.result(pid)
    return [r.get("part:embryo_area") for r in res["rows"]]


def test_직접_그리기_영역은_처음_보는_사진에도_붙는다(tmp_path, p6):
    t = p6["draw"]
    path = _p6_folder(tmp_path, p6, "draw")
    other = str(tmp_path / "사진 draw" / "영역 없는 사진.png")
    shutil.copy2(p6["color"]["path"], other)
    # 먼저 한 세션에서 영역을 그려 영역 폴더에 파일을 남김
    first = S.client(tmp_path, name="먼저")
    try:
        (pid,) = first.open(path)
        S.put_recipe(first, "embryo_area", pid)
        first.load(pid)
        S.pick(first, pid, t["points"], ["배경", "배유"])
        S.ok(S.regions_req(first, pid, "set_source", source="draw"))
        first.analyze(pid)
        for rect in t["rects"][:2]:
            S.ok(S.regions_req(first, pid, "add", points=rect["points"]))
        want = _embryo_cells(first, pid)
        samples = copy.deepcopy(first.session.images[pid].settings["samples"])
    finally:
        first.session.close()
    api = S.client(tmp_path, name="일괄")
    try:
        a, b = api.open(path, other)
        S.put_recipe(api, "embryo_area", b)
        api.load(b)
        S.pick(api, b, t["points"], ["배경", "배유"])
        S.ok(S.regions_req(api, b, "set_source", source="draw"))
        view = run(api, b, [a, b])
        assert view["batch"]["failed"] == 0
        assert _embryo_cells(api, a) == want                                 # 열기만 한 사진에도 영역이 붙음
        assert all(v is None for v in _embryo_cells(api, b))
        assert "regions_missing" in [w.get("code") for w in api.result(b)["warnings"]]
    finally:
        api.session.close()
    assert samples


def test_색으로_틀은_영역_파일이_있어도_색으로(tmp_path, p6):
    t = p6["draw"]
    tc = p6["color"]
    path = _p6_folder(tmp_path, p6, "draw")
    color_path = str(tmp_path / "사진 draw" / "색 사진.png")
    shutil.copy2(tc["path"], color_path)
    first = S.client(tmp_path, name="먼저")
    try:
        (pid,) = first.open(path)
        S.put_recipe(first, "embryo_area", pid)
        first.load(pid)
        S.pick(first, pid, t["points"], ["배경", "배유"])
        S.ok(S.regions_req(first, pid, "set_source", source="draw"))
        first.analyze(pid)
        for rect in t["rects"][:2]:
            S.ok(S.regions_req(first, pid, "add", points=rect["points"]))
    finally:
        first.session.close()
    api = S.client(tmp_path, name="일괄")
    try:
        a, c = api.open(path, color_path)
        S.put_recipe(api, "embryo_area", c)
        api.load(c)
        S.pick(api, c, tc["points"], ["배경", "배유", "배"])
        run(api, c, [a, c])
        s = api.session
        img = s.images[a]
        assert s._img_source(img) == "color"
        assert img.history()["undo_text"] == "배 재는 법: 색으로"                # 기록 끝: '모두 분석' → 배 재는 법
        S.ok(api.undo(a))
        assert img.history()["undo_text"] == "모두 분석"
        S.ok(api.undo(a, "redo"))
        res = S.export(api)
        d = S.read_json(res["folder"])
        assert [im["parts"]["source"] for im in d["images"]] == ["color", "color"]
    finally:
        api.session.close()


def test_배_재는_법도_틀을_따른다(tmp_path, p6):
    t = p6["draw"]
    path = _p6_folder(tmp_path, p6, "draw")
    other = str(tmp_path / "사진 draw" / "둘째.png")
    shutil.copy2(path, other)
    api = S.client(tmp_path, name="일괄")
    try:
        a, b = api.open(path, other)
        S.put_recipe(api, "embryo_area", b)
        api.load(b)
        S.pick(api, b, t["points"], ["배경", "배유"])
        S.ok(S.regions_req(api, b, "set_source", source="draw"))
        run(api, b, [a, b])
        s = api.session
        assert s._img_source(s.images[a]) == "draw"
        assert s.images[a].history()["undo_text"] == "배 재는 법: 직접 그리기"
        p = S.ok(plan(api, b))
        assert sorted(e["id"] for e in p["already"]) == sorted([a, b]) and p["targets"] == []
    finally:
        api.session.close()


def test_메모리_주의는_한_번(made, monkeypatch):
    calls = []
    orig = image_io.read_image_size

    def counted(path):
        calls.append(path)
        return orig(path)
    monkeypatch.setattr(image_io, "read_image_size", counted)
    api, ids, names, _ = made(n=3, memory_probe=lambda: 1)
    p = S.ok(plan(api, ids[0]))
    assert len(p["warnings"]) == 1 and "남은 메모리" in p["warnings"][0]
    assert len(calls) >= 1                                                  # 열지 않은 사진은 파일 머리에서 크기를 읽음
    calls.clear()
    view = run(api, ids[0], ids)
    assert len(view["batch"]["warnings"]) == 1 and view["batch"]["analyzed"] == 3
    assert len(calls) >= 1


def test_read_image_size(tmp_path, monkeypatch):
    rgb = (np.arange(37 * 53 * 3) % 251).astype(np.uint8).reshape(37, 53, 3)
    paths = {}
    for ext in ("png", "tif", "jpg", "bmp"):
        p = str(tmp_path / ("그림.%s" % ext))
        write_image(p, rgb)
        paths[ext] = p
    want = {ext: read_image(p).shape[:2] for ext, p in paths.items()}
    called = []
    monkeypatch.setattr(image_io, "_decode", lambda *a, **k: called.append(1), raising=False)
    for ext, p in paths.items():
        assert image_io.read_image_size(p) == want[ext] == (37, 53), ext
    broken = tmp_path / "깨짐.png"
    broken.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x07" * 30)
    zero = tmp_path / "빈.png"
    zero.write_bytes(b"")
    assert image_io.read_image_size(str(broken)) is None
    assert image_io.read_image_size(str(zero)) is None
    assert image_io.read_image_size(str(tmp_path / "없음.png")) is None
    assert called == []


def test_일괄을_안_한_세션의_키는_그대로(made):
    api, ids, names, _ = made(n=2, extras=True)
    st = api.get("/api/state").get_json()
    assert "batch" not in st
    assert all("batch_error" not in im for im in st["images"])
    for pid in ids:
        info = api.info(pid)
        assert "batch_error" not in info and "pending_batch" not in info
    assert_error(api.get("/api/jobs/b1"), 404, "unknown_job")


def test_describe_error_는_작업_줄과_같은_꼴():
    import cv2
    q = JobQueue()
    try:
        cases = [MemoryError(), cv2.error("OpenCV(4) x.cpp:1: error: (-4:Insufficient memory) Failed to allocate"),
                 JobError("file_locked", "글", "권고", names=["가.png"], detail="d"), ValueError("뜻밖")]
        for exc in cases:
            def work(report, exc=exc):
                raise exc
            jid = q.submit("analyze", work)
            view = q.wait(jid, timeout=30)
            assert view["status"] == "error"
            assert view["error"] == describe_error("analyze", exc), exc
    finally:
        q.close()
    assert describe_error("analyze", jobs_mod.Superseded())["code"] == "superseded"


def test_세션을_닫으면_일괄이_끝난다(made):
    api, ids, names, _ = made(n=3)
    gate = Gate(hold={1})
    api.session.batch_before_photo = gate
    assert start(api, ids[0]).status_code == 202
    gate.wait_at(1)
    done = {}

    def waiter():
        done["view"] = api.session.wait_batch("b1", timeout=60)
    t = threading.Thread(target=waiter)
    t.start()
    api.session.close()
    gate.release(1)
    t.join(60)
    assert not t.is_alive()
    assert done["view"]["status"] == "done"
