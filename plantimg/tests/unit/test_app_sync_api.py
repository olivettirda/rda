"""순서와 무관한 설정 맞추기(PHASE4_PLAN 24장) — 서버가 사진 상태에 보태는 '사실'(sync)을 진짜 Session 으로 봅니다.

계획(순서와 무관한 설정 맞추기 2판) 9장 단계 1 의 새 단위 시험 10묶음과, 사용자 결정(2026-12-11) D5 의 서버 쪽
('열기 번호'를 실어 다른 열기의 요청을 409 'stale_request' 로 거절)을 봅니다.

- 작업 줄은 진짜 JobQueue 에 작업마다 문을 단 것(GatedQueue)입니다. 문을 열기 전에는 작업이 시작하지 않으므로, 요청이
  서버에 닿는 차례와 작업이 끝나는 차례를 시험이 정합니다(tools/sync_model/diff_trace.py 와 같은 방식).
- 장면은 합성입니다(실제 사진이 아님): 160 × 200 밝은 바탕에 어두운 타원 셋(큰 것 둘, 작은 것 하나). 작은 타원은
  min_area_px 로 뺄 수 있게 넓이가 큰 것의 1/4 쯤입니다.
- 오류로 끝나는 작업은 지금 흐름 시험처럼 원본 파일을 바꿔 'source_changed' 를 내게 합니다(작업이 끝난 뒤 되돌림).
- 기대값의 출처: 계획 3.1(서버가 보태는 것)과 5장, 그리고 같은 시험 안에서 받은 작업 보기(GET /api/jobs/<id>)·사진 정보의 값.
  'rev' 는 값이 아니라 커지는지만 봅니다(실행 전체에서 하나씩 커지는 수).
"""

import collections
import os
import threading
import time

import numpy as np
import pytest

from plantimg.api import write_image
from plantimg.app import session as S
from plantimg.app.jobs import CV_NO_MEMORY_TEXT, MEMORY_TEXT, JobError, JobQueue, describe_error

from .test_app_api import Api, assert_error, make_app
from .test_app_sg_api import BASE_INFO_KEYS, BASE_SCALE_KEYS

WAIT_S = 120.0
# 바탕 커밋 01b85bf 의 목록 답(GET /api/state)과 목록의 사진 줄 열쇠(session.py 에서 읽음)
BASE_STATE_KEYS = {"app", "recipe", "images", "current", "results_dir", "last_export", "busy"}
BASE_BRIEF_KEYS = {"id", "name", "folder", "status", "version", "busy", "current", "error"}
BASE_ANALYZE_KEYS = {"job_id", "image_id", "version", "warnings"}
# 사진 정보 가운데 rev 없이 바뀌어도 되는 열쇠(계획 3.1)
NO_REV_KEYS = {"loaded", "current", "levels"}


class GatedQueue(JobQueue):
    """진짜 JobQueue 그대로이고, 작업마다 문을 하나 달아 열어 줄 때까지 시작하지 않게 합니다."""

    def __init__(self):
        self.gates = collections.OrderedDict()
        super().__init__()

    def submit(self, kind, work, image_id=None, steps=3):
        gate = threading.Event()

        def gated(report):
            gate.wait(WAIT_S)
            return work(report)

        job_id = super().submit(kind, gated, image_id=image_id, steps=steps)
        self.gates[job_id] = gate
        return job_id

    def finish_next(self):
        job_id, gate = self.gates.popitem(last=False)
        gate.set()
        view = self.wait(job_id, timeout=WAIT_S)
        assert view["status"] in ("done", "error", "superseded"), view
        return view


def make_scene(path, seed=1, small=True):
    """밝은 바탕(245)에 어두운 타원: 큰 것 둘(반지름 22 × 11)과 small 이면 작은 것 하나(11 × 6)."""
    rng = np.random.default_rng(seed)
    img = np.full((160, 200, 3), 245, np.uint8)
    yy, xx = np.mgrid[0:160, 0:200]
    shapes = [(50, 50, 22.0, 11.0), (130, 60, 22.0, 11.0)]
    if small:
        shapes.append((90, 115, 11.0, 6.0))
    for cx, cy, rx, ry in shapes:
        img[((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1.0] = (60, 90, 120)
    img = np.clip(img.astype(int) + rng.integers(-3, 4, img.shape), 0, 255).astype(np.uint8)
    write_image(path, img)


class Rig:
    """진짜 Session + GatedQueue. 사진 두 장(가.png, 나.png)을 같은 폴더에 둡니다."""

    def __init__(self, tmp_path, memory_probe=None):
        folder = os.path.join(str(tmp_path), "사진 (합성)")
        os.makedirs(folder)
        self.paths = {"가": os.path.join(folder, "가.png"), "나": os.path.join(folder, "나.png")}
        make_scene(self.paths["가"], 1)
        make_scene(self.paths["나"], 2)
        self.q = GatedQueue()
        self.sess = S.Session(results_dir=os.path.join(str(tmp_path), "결과"), jobs=self.q,
                              app_info={"program": "plantimg", "version": "시험"},
                              memory_probe=memory_probe or (lambda: None))
        self.ids = {}

    def open(self, name):
        out = self.sess.open_paths(paths=[self.paths[name]])
        pid = out["added"][0]["id"]
        self.ids[name] = pid
        return pid

    def load(self, pid, reload=False):
        self.sess.request_load(pid, reload=reload)
        return self.q.finish_next()

    def ready(self, name="가"):
        pid = self.open(name)
        assert self.load(pid)["status"] == "done"
        return pid

    def info(self, pid):
        return self.sess.info(pid)

    def sync(self, pid):
        return self.sess.info(pid)["sync"]

    def analyze(self, pid, **body):
        body.setdefault("base_version", self.info(pid)["version"])
        return self.sess.request_analysis(pid, body)

    def scale(self, pid, **body):
        body.setdefault("base_version", self.info(pid)["version"])
        return self.sess.set_scale(pid, body)

    def finish(self):
        return self.q.finish_next()

    def finish_broken(self, pid):
        """다음 작업을 원본 파일을 바꾼 채로 끝내고(분석이면 'source_changed' 오류) 파일을 되돌립니다."""
        path = self.sess.images[pid].path
        with open(path, "rb") as f:
            orig = f.read()
        with open(path, "wb") as f:
            f.write(orig + b"\nchanged")
        try:
            return self.q.finish_next()
        finally:
            with open(path, "wb") as f:
                f.write(orig)

    def close(self):
        while self.q.gates:
            self.q.finish_next()
        self.sess.close()


@pytest.fixture
def rig(tmp_path):
    r = Rig(tmp_path)
    yield r
    r.close()


def rejected(call, code):
    with pytest.raises(S.SessionError) as e:
        call()
    assert e.value.code == code, (e.value.code, e.value.message)
    return e.value


# ---------------------------------------------------------------------------
# 1. 번호 없이 보내면(옛 화면·시험 도구) 있던 답과 열쇠가 그대로이고 sync 만 늘어남
# ---------------------------------------------------------------------------

def test_1_번호_없이_보내면_있던_답과_열쇠는_그대로이고_sync_만_늘어난다(rig):
    pid = rig.ready()
    info = rig.info(pid)
    assert set(info) == BASE_INFO_KEYS | {"thin", "sync"}
    assert info["version"] == 2                       # 처음 1, 처음 읽기에서 1 오름(바탕과 같음)
    state = rig.sess.state()
    assert set(state) == BASE_STATE_KEYS | {"rev"}
    assert all(set(b) == BASE_BRIEF_KEYS | {"rev"} for b in state["images"])
    out = rig.analyze(pid, settings={"thin_kernel": "rect"})
    assert set(out) == BASE_ANALYZE_KEYS and out["version"] == 2 and out["warnings"] == []
    sy = rig.sync(pid)
    assert sy["seen"] == {} and sy["pending"]["acks"] == {} and sy["pending"]["by"] == []
    assert rig.finish()["status"] == "done"
    info = rig.info(pid)
    assert info["version"] == 3 and info["analyzed"] is True and info["settings"]["given"] == {"thin_kernel": "rect"}
    assert info["sync"]["applied"] == {} and info["sync"]["done"]["by"] == []
    ans = rig.scale(pid, method="dpi", dpi=300)
    assert set(ans) == BASE_SCALE_KEYS | {"thin"} and ans["job_id"]
    assert rig.sync(pid)["pending"]["by"] == []
    rig.finish()
    # 꼴이 맞지 않는 client·seq 는 없는 것으로 봅니다(seen 에 적지 않고, 옛 번호 거절도 하지 않음)
    for client, seq in (("", 3), ("가" * 65, 3), (7, 3), ("w1", -1), ("w1", True), ("w1", 1.5), ("w1", "3"),
                        ("w1", None)):
        rig.analyze(pid, client=client, seq=seq)
        assert rig.sync(pid)["seen"] == {}, (client, seq)
        rig.finish()
    rig.analyze(pid, client="w1", seq=5)
    rig.finish()
    rig.analyze(pid, client="w1")                     # seq 가 없으면 번호 거절을 하지 않음
    rig.finish()
    rig.analyze(pid, seq=1)                           # client 가 없어도 같음
    rig.finish()
    assert rig.sync(pid)["seen"] == {"w1": 5}


# ---------------------------------------------------------------------------
# 2. rev 는 사진 상태가 바뀔 때마다 커지고, 목록의 rev 는 사진들의 것보다 작지 않음
# ---------------------------------------------------------------------------

def test_2_rev_는_바뀔_때마다_커지고_목록의_rev_는_사진들의_것보다_작지_않다(rig):
    pid = rig.ready("가")
    other = rig.ready("나")                           # 지금 보는 사진은 '나'
    infos = []                                        # 같은 rev 의 두 장을 견주려고 모아 둠

    def look(*ids):
        for i in ids:
            infos.append(rig.info(i))
        state = rig.sess.state()
        assert state["rev"] >= max(b["rev"] for b in state["images"])
        for b in state["images"]:
            assert b["rev"] == rig.info(b["id"])["sync"]["rev"]
        return state["rev"]

    def grows(step, *after):
        before = rig.sync(pid)["rev"]
        list_before = look(pid, other)
        step()
        for f in after:
            f()
        assert rig.sync(pid)["rev"] > before, step
        assert look(pid, other) > list_before
        return rig.sync(pid)["rev"]

    def done():
        assert rig.finish()["status"] == "done"

    grows(lambda: rig.analyze(pid, client="w1", seq=1))                      # 분석 요청
    grows(done)                                                             # 끝남
    grows(lambda: rig.scale(pid, method="dpi", dpi=300))                    # 축척(작업)
    grows(lambda: rig.finish_broken(pid))                                  # 오류
    grows(lambda: rig.analyze(pid))
    grows(done)
    grows(lambda: rig.sess.undo(pid, rig.info(pid)["version"]))             # 되돌리기
    grows(lambda: rig.sess.redo(pid, rig.info(pid)["version"]))             # 다시 하기
    grows(lambda: rig.sess.edit(pid, {"action": "exclude", "labels": [1], "base_version": rig.info(pid)["version"]}))
    # 빼기: 사진 정보는 404 이므로 안쪽 상태와 목록의 rev 로 봅니다
    before = rig.sync(pid)["rev"]
    list_before = look(pid, other)
    rig.sess.remove_image(pid)
    removed_rev = next(iter(rig.sess._removed.values())).rev
    assert removed_rev > before and rig.sess.state()["rev"] > list_before
    # 다시 열기
    list_before = rig.sess.state()["rev"]
    rig.open("가")
    assert rig.sync(pid)["rev"] > removed_rev and rig.sess.state()["rev"] > list_before
    # 파일이 바뀐 다시 읽기
    make_scene(rig.paths["가"], 9)
    rev = grows(lambda: rig.load(pid, reload=True))
    infos.append(rig.info(pid))
    # 다른 사진을 읽으면 이 사진의 loaded·current·levels 만 바뀌고 rev 는 그대로
    rig.load(other)
    assert rig.sync(pid)["rev"] == rev
    look(pid, other)
    rig.load(pid)
    look(pid, other)
    # 같은 rev 의 두 장: 다른 열쇠는 loaded·current·levels 뿐
    pairs = 0
    seen_loaded_change = False
    for a in infos:
        for b in infos:
            if a is b or a["id"] != b["id"] or a["sync"]["rev"] != b["sync"]["rev"]:
                continue
            diff = {k for k in set(a) | set(b) if a.get(k) != b.get(k)}
            assert diff <= NO_REV_KEYS, (a["id"], diff)
            pairs += 1
            seen_loaded_change = seen_loaded_change or "loaded" in diff
    assert pairs > 0 and seen_loaded_change


# ---------------------------------------------------------------------------
# 3. 받아들이면 seen·acks 에 번호. 둘째 요청은 앞 것을 이어받음. 축척 요청은 by 에만
# ---------------------------------------------------------------------------

def test_3_받아들이면_seen_과_acks_에_번호_둘째_요청은_이어받고_축척은_by_에만(rig):
    pid = rig.ready()
    rig.analyze(pid, client="w1", seq=3, method="manual", value=100)
    sy = rig.sync(pid)
    first_rev = sy["rev"]
    assert sy["seen"] == {"w1": 3}
    assert sy["pending"]["acks"] == {"w1": 3} and sy["pending"]["by"] == ["w1"] and sy["pending"]["since"] == first_rev
    rig.analyze(pid, client="w2", seq=5, settings={"thin_kernel": "rect"})
    sy = rig.sync(pid)
    assert sy["seen"] == {"w1": 3, "w2": 5}
    assert sy["pending"]["acks"] == {"w1": 3, "w2": 5} and sy["pending"]["by"] == ["w1", "w2"]
    assert sy["pending"]["since"] == first_rev and sy["rev"] > first_rev
    rig.scale(pid, method="dpi", dpi=300, client="w3", seq=9)       # 축척 요청은 번호를 받지 않음
    sy = rig.sync(pid)
    assert sy["pending"]["kind"] == "scale"
    assert sy["pending"]["acks"] == {"w1": 3, "w2": 5} and sy["pending"]["by"] == ["w1", "w2", "w3"]
    assert sy["seen"] == {"w1": 3, "w2": 5} and sy["pending"]["since"] == first_rev
    for _ in range(3):
        rig.finish()
    sy = rig.sync(pid)
    assert sy["pending"] is None and sy["applied"] == {"w1": 3, "w2": 5}
    assert sy["done"]["by"] == ["w1", "w2", "w3"] and sy["done"]["since"] == first_rev
    # 끝난 뒤의 새 작업 줄은 applied 에서 시작하고 since 는 새로 매김
    rig.analyze(pid, client="w1", seq=7)
    sy = rig.sync(pid)
    assert sy["pending"]["acks"] == {"w1": 7, "w2": 5} and sy["pending"]["by"] == ["w1"]
    assert sy["pending"]["since"] == sy["rev"] > first_rev
    # 분석 전 사진의 축척 요청은 작업을 만들지 않으므로 by 도 없음
    other = rig.ready("나")
    rig.scale(other, method="dpi", dpi=300, client="w3")
    assert rig.sync(other)["pending"] is None and rig.sync(other)["seen"] == {}


# ---------------------------------------------------------------------------
# 4. 끝나면 applied == 그 요청의 acks, done = {job_id, rev, since, by, n_rows, notice}, pending 없음
# ---------------------------------------------------------------------------

def test_4_끝나면_applied_와_done_이고_풀린_물체의_알림은_작업_보기와_같다(rig):
    pid = rig.ready()
    job = rig.analyze(pid, client="w1", seq=1)["job_id"]
    since = rig.sync(pid)["pending"]["since"]
    acks = rig.sync(pid)["pending"]["acks"]
    view = rig.finish()
    assert view["status"] == "done"
    sy = rig.sync(pid)
    assert sy["pending"] is None and sy["applied"] == acks == {"w1": 1}
    assert sy["done"] == {"job_id": job, "rev": sy["rev"], "since": since, "by": ["w1"],
                          "n_rows": view["result"]["n_rows"], "notice": ""}
    assert view["result"]["n_rows"] == 3
    # 물체 하나를 뺀 뒤 작은 물체가 빠지는 설정으로 다시 분석하면 라벨이 달라져 뺀 물체가 풀림(RELEASED_NOTICE)
    rig.sess.edit(pid, {"action": "exclude", "labels": [1], "base_version": rig.info(pid)["version"]})
    job = rig.analyze(pid, client="w2", seq=4, settings={"min_area_px": 400})["job_id"]
    view = rig.finish()
    assert view["status"] == "done" and view["result"]["released"] == [1]
    sy = rig.sync(pid)
    assert sy["done"]["job_id"] == job
    assert sy["done"]["notice"] == view["result"]["notice"] == S.RELEASED_NOTICE % 1
    assert sy["done"]["n_rows"] == view["result"]["n_rows"] == 2
    assert sy["applied"] == {"w1": 1, "w2": 4}


# ---------------------------------------------------------------------------
# 5. 오류면 fails 에 한 줄(lost 는 applied 보다 큰 것만), error 는 작업 보기와 같은 dict, 8개까지
# ---------------------------------------------------------------------------

def test_5_오류면_fails_에_한_줄이고_error_는_작업_보기와_같으며_8개까지(rig):
    pid = rig.ready()
    job = rig.analyze(pid, client="w1", seq=1)["job_id"]
    since = rig.sync(pid)["pending"]["since"]
    view = rig.finish_broken(pid)
    assert view["status"] == "error" and view["error"]["code"] == "source_changed"
    sy = rig.sync(pid)
    assert sy["pending"] is None and sy["applied"] == {} and sy["done"] is None
    assert sy["fails"] == [{"job_id": job, "rev": sy["rev"], "error": view["error"], "lost": {"w1": 1}, "by": ["w1"],
                            "since": since, "analyzed": False, "low": {"w1": 0}}]   # low: 재수정 7차(그때의 applied)
    assert sy["fails"][0]["error"]["image_ids"] == [pid]                  # 화면이 [다시 읽기] 단추를 붙임(F8)
    # 적용된 것 이하의 번호는 lost 에 넣지 않음
    rig.analyze(pid, client="w1", seq=2)
    assert rig.finish()["status"] == "done"
    rig.analyze(pid, client="w2", seq=4)
    rig.analyze(pid, client="w1", seq=2)                                   # 같은 번호는 받음(옛 번호가 아님)
    rig.scale(pid, method="dpi", dpi=300, client="w3")
    jobs = [rig.sync(pid)["pending"]["job_id"]]
    rig.finish()
    rig.finish()
    view = rig.finish_broken(pid)
    sy = rig.sync(pid)
    last = sy["fails"][-1]
    assert last["job_id"] == jobs[0] and last["error"] == view["error"]
    assert last["lost"] == {"w2": 4} and last["by"] == ["w2", "w1", "w3"] and last["analyzed"] is True
    assert last["low"] == {"w2": 0}                                        # 버려진 범위의 아래는 lost 에 든 화면만(재수정 7차)
    assert sy["applied"] == {"w1": 2}
    # 열 번 넘게 오류가 나면 최근 8개만 남음
    jobs = []
    for i in range(10):
        jobs.append(rig.analyze(pid, client="w1", seq=10 + i)["job_id"])
        assert rig.finish_broken(pid)["status"] == "error"
    fails = rig.sync(pid)["fails"]
    assert len(fails) == S.SYNC_FAILS_KEEP == 8
    assert [f["job_id"] for f in fails] == jobs[-8:]
    assert [f["lost"] for f in fails] == [{"w1": 10 + i} for i in range(2, 10)]
    assert [f["low"] for f in fails] == [{"w1": 2}] * 8                    # 그때마다의 applied(재수정 7차)
    assert all(f["rev"] < g["rev"] for f, g in zip(fails, fails[1:]))


def test_5_뜻밖의_오류와_메모리_부족도_작업_보기와_같은_dict(rig, monkeypatch):
    pid = rig.ready()
    calls = []

    def broken(*args, **kw):
        calls.append(1)
        raise MemoryError() if len(calls) == 1 else KeyError("뜻밖")

    monkeypatch.setattr(S.engine, "analyze_image", broken)
    for code in ("memory", "internal"):
        rig.analyze(pid, client="w1", seq=len(calls) + 1)
        view = rig.finish()
        assert view["status"] == "error" and view["error"]["code"] == code
        assert rig.sync(pid)["fails"][-1]["error"] == view["error"]
    assert rig.sync(pid)["fails"][0]["error"] == {"code": "memory", "message": MEMORY_TEXT["analyze"][0],
                                                 "advice": MEMORY_TEXT["analyze"][1]}


def test_describe_error_는_작업_줄의_오류_dict_와_같다():
    jobs = JobQueue()
    try:
        cases = [JobError("source_changed", "바뀌었습니다.", "다시 열어 주십시오.", names=["가"],
                          extra={"image_ids": ["p1"]}),
                 MemoryError(), ValueError("풀지 못했습니다: %s" % CV_NO_MEMORY_TEXT), KeyError("뜻밖")]
        for kind in ("analyze", "load", "export", "모름"):
            for exc in cases:
                def work(report, exc=exc):
                    raise exc
                view = jobs.wait(jobs.submit(kind, work), timeout=WAIT_S)
                assert view["status"] == "error"
                assert view["error"] == describe_error(kind, exc), (kind, exc)
        assert describe_error("load", MemoryError())["message"] == MEMORY_TEXT["load"][0]
        assert "detail" not in describe_error("analyze", MemoryError())
        assert describe_error("analyze", KeyError("뜻밖"))["detail"] == "KeyError: '뜻밖'"
    finally:
        jobs.close()


# ---------------------------------------------------------------------------
# 6. seq < seen[client] 이면 409 stale_request + state. 판 번호가 다르면 그보다 먼저 version_conflict
# ---------------------------------------------------------------------------

def test_6_같은_화면의_옛_번호는_409_stale_request_이고_판_번호를_먼저_본다(rig):
    pid = rig.ready()
    job = rig.analyze(pid, client="w1", seq=5, method="triangle")["job_id"]
    before = rig.info(pid)
    e = rejected(lambda: rig.analyze(pid, client="w1", seq=4, method="manual", value=100), "stale_request")
    assert e.status == 409 and e.extra["state"] == rig.info(pid) == before
    assert (e.message, e.advice) == S.TEXT["stale_request"]
    assert before["sync"]["pending"]["job_id"] == job and before["sync"]["seen"] == {"w1": 5}
    # [재수정 7차] 아는 화면(w1)의 분석 요청은 판 번호를 보지 않으므로(화면이 앞 답을 기다리지 않고 보냄) 옛 판 번호여도 번호로만 판정합니다.
    # 서버가 모르는 화면은 예전처럼 판 번호를 먼저 봅니다(그 화면을 아는 화면으로 적지도 않음)
    e = rejected(lambda: rig.analyze(pid, client="w1", seq=4, base_version=before["version"] - 1), "stale_request")
    assert e.status == 409
    e = rejected(lambda: rig.analyze(pid, client="w9", seq=4, base_version=before["version"] - 1), "version_conflict")
    assert e.status == 409
    job2 = rig.analyze(pid, client="w1", seq=5)["job_id"]                  # 같은 번호는 받음
    job3 = rig.analyze(pid, client="w2", seq=1)["job_id"]                  # 다른 화면의 번호는 따로 셈
    sy = rig.sync(pid)
    assert sy["pending"]["job_id"] == job3 != job2 and sy["seen"] == {"w1": 5, "w2": 1}
    assert rig.analyze(pid, seq=0)["job_id"]                               # 번호 없는 옛 화면은 그대로 받음
    for _ in range(4):
        rig.finish()
    assert rig.info(pid)["settings"]["method"] == "triangle"


def test_6_화면_서버의_답은_409_와_state(tmp_path):
    q = GatedQueue()
    folder = os.path.join(str(tmp_path), "사진")
    os.makedirs(folder)
    path = os.path.join(folder, "가.png")
    make_scene(path)
    client = Api(make_app(tmp_path, jobs=q))
    try:
        (pid,) = client.open(path)
        client.post("/api/images/%s/load" % pid)
        q.finish_next()
        v = client.version(pid)
        r = client.post("/api/images/%s/analyze" % pid, {"base_version": v, "client": "w1", "seq": 3})
        assert r.status_code == 202
        r = client.post("/api/images/%s/analyze" % pid, {"base_version": v, "client": "w1", "seq": 2})
        body = assert_error(r, 409, "stale_request")
        assert body["state"]["sync"]["seen"] == {"w1": 3} and body["state"]["id"] == pid
        assert (body["error"]["message"], body["error"]["advice"]) == S.TEXT["stale_request"]
        listing = client.get("/api/state").get_json()
        assert listing["rev"] >= body["state"]["sync"]["rev"] == listing["images"][0]["rev"]
        q.finish_next()
    finally:
        while q.gates:
            q.finish_next()
        client.session.close()


# ---------------------------------------------------------------------------
# 7. 밀려난 작업은 fails·done·applied 를 건드리지 않음
# ---------------------------------------------------------------------------

def test_7_밀려난_작업은_fails_done_applied_를_건드리지_않는다(rig):
    pid = rig.ready()
    rig.analyze(pid, client="w1", seq=1, method="manual", value=100)
    second = rig.analyze(pid, client="w1", seq=2)["job_id"]
    assert rig.finish()["status"] == "superseded"
    sy = rig.sync(pid)
    assert sy["fails"] == [] and sy["done"] is None and sy["applied"] == {}
    assert sy["pending"]["job_id"] == second and sy["pending"]["acks"] == {"w1": 2}
    # 밀려난 작업이 문 앞에서 기다리는 동안 파일이 바뀌어도(시작하면 곧 밀려남) 오류로 적지 않음
    third = rig.analyze(pid, client="w2", seq=1)["job_id"]
    assert rig.finish_broken(pid)["status"] == "superseded"
    assert rig.sync(pid)["fails"] == []
    assert rig.finish()["status"] == "done"
    sy = rig.sync(pid)
    assert sy["done"]["job_id"] == third and sy["applied"] == {"w1": 2, "w2": 1} and sy["fails"] == []


# ---------------------------------------------------------------------------
# 8. 되돌리기·다시 하기·파일이 바뀐 다시 읽기 뒤에도 applied·seen 그대로
# ---------------------------------------------------------------------------

def test_8_되돌리기_다시하기_파일이_바뀐_다시_읽기는_applied_seen_을_건드리지_않는다(rig):
    pid = rig.ready()
    rig.analyze(pid, client="w1", seq=1)
    rig.finish()
    rig.analyze(pid, client="w2", seq=3, method="triangle")
    rig.finish_broken(pid)
    rig.analyze(pid, client="w1", seq=2, settings={"thin_kernel": "rect"})
    rig.finish()
    keep = {k: rig.sync(pid)[k] for k in ("applied", "seen", "fails", "done")}
    assert keep["applied"] == {"w1": 2} and keep["seen"] == {"w1": 2, "w2": 3}
    rev = rig.sync(pid)["rev"]
    rig.sess.undo(pid, rig.info(pid)["version"])
    assert rig.info(pid)["settings"]["given"] == {}
    rig.sess.redo(pid, rig.info(pid)["version"])
    make_scene(rig.paths["가"], 5)
    view = rig.load(pid, reload=True)
    assert view["status"] == "done" and view["result"]["notice"]           # '연 뒤에 바뀌어 새로 읽었습니다'
    info = rig.info(pid)
    assert info["analyzed"] is False and info["history"]["can_undo"] is False and info["sync"]["rev"] > rev
    assert {k: info["sync"][k] for k in keep} == keep


# ---------------------------------------------------------------------------
# 9. pending 의 표시값은 그 요청이 끝난 뒤의 사진 정보와 같음. scale_changed, warnings
# ---------------------------------------------------------------------------

PENDING_VIEW_KEYS = ("settings", "scale", "scale_warnings", "min_area", "thin")


def test_9_pending_의_표시값은_그_요청이_끝난_뒤의_사진_정보와_같다(rig):
    pid = rig.ready()
    rig.analyze(pid)
    rig.finish()
    # 축척 요청(축척 작업): scale_changed 참, 표시값은 끝난 뒤의 사진 정보와 같음
    ans = rig.scale(pid, method="dpi", dpi=300, client="w1")
    pend = rig.sync(pid)["pending"]
    assert pend["kind"] == "scale" and pend["scale_changed"] is True
    assert (pend["scale"], pend["scale_warnings"], pend["min_area"], pend["thin"]) == \
        (ans["scale"], ans["warnings"], ans["min_area"], ans["thin"])        # 지금 축척 답이 주던 값과 같음
    rig.finish()
    info = rig.info(pid)
    assert {k: info[k] for k in PENDING_VIEW_KEYS} == {k: pend[k] for k in PENDING_VIEW_KEYS}
    # 축척 작업을 이어받은 분석 요청: scale_changed 참(축척은 아직 바뀌는 중)
    rig.scale(pid, method="dpi", dpi=600)
    rig.analyze(pid, client="w1", seq=1, settings={"min_area_mm2": 0.5, "thin_iterations": 2})
    pend = rig.sync(pid)["pending"]
    assert pend["kind"] == "scale" and pend["scale_changed"] is True and pend["scale"]["dpi"] == 600
    assert pend["min_area"]["mm2"] == 0.5 and pend["thin"]["iterations"] == 2
    rig.finish()
    rig.finish()
    info = rig.info(pid)
    assert {k: info[k] for k in PENDING_VIEW_KEYS} == {k: pend[k] for k in PENDING_VIEW_KEYS}
    # 분석만의 요청: scale_changed 거짓
    rig.analyze(pid, method="manual", value=120)
    pend = rig.sync(pid)["pending"]
    assert pend["kind"] == "analysis" and pend["scale_changed"] is False and pend["scale"] == info["scale"]
    rig.finish()
    info = rig.info(pid)
    assert {k: info[k] for k in PENDING_VIEW_KEYS} == {k: pend[k] for k in PENDING_VIEW_KEYS}
    # 기다리는 요청이 없으면 pending 은 None
    assert info["sync"]["pending"] is None


def test_9_메모리가_모자라_보이면_pending_의_warnings_가_202_답의_warnings_와_같다(tmp_path):
    rig = Rig(tmp_path, memory_probe=lambda: 1000)
    try:
        pid = rig.ready()
        out = rig.analyze(pid, client="w1", seq=1)
        assert [w["code"] for w in out["warnings"]] == ["memory_low"]
        assert rig.sync(pid)["pending"]["warnings"] == out["warnings"]
        rig.finish()
        assert rig.sync(pid)["pending"] is None
        ans = rig.scale(pid, method="dpi", dpi=300)                      # 축척 작업도 받을 때의 주의를 적음
        assert rig.sync(pid)["pending"]["warnings"] == out["warnings"] and "warnings" in ans
    finally:
        rig.close()


# ---------------------------------------------------------------------------
# 10. 화면 이름이 17개째면 가장 오래 쓰지 않은 이름이 빠짐
# ---------------------------------------------------------------------------

def test_10_화면_이름이_17개째면_가장_오래_쓰지_않은_이름이_빠진다(rig):
    pid = rig.ready()
    names = ["c%02d" % i for i in range(16)]
    for n in names:
        rig.analyze(pid, client=n, seq=1)
    sy = rig.sync(pid)
    assert set(sy["seen"]) == set(names) == set(sy["pending"]["acks"]) == set(sy["pending"]["by"])
    rig.analyze(pid, client="c00", seq=2)                                  # c00 을 다시 씀: 가장 오래 쓰지 않은 것은 c01
    rig.analyze(pid, client="c16", seq=1)
    sy = rig.sync(pid)
    want = set(names) - {"c01"} | {"c16"}
    assert len(want) == S.SYNC_NAMES_KEEP == 16
    assert set(sy["seen"]) == want == set(sy["pending"]["acks"]) == set(sy["pending"]["by"])
    assert sy["seen"]["c00"] == 2
    for _ in range(18):
        rig.finish()
    sy = rig.sync(pid)
    assert set(sy["applied"]) == want and set(sy["done"]["by"]) == want
    # 빠진 이름이 다시 오면 새 이름처럼 받음(옛 번호로 거절하지 않음). 이번에는 c02 가 빠짐
    rig.analyze(pid, client="c01", seq=1)
    sy = rig.sync(pid)
    assert sy["seen"]["c01"] == 1 and "c02" not in sy["seen"] and "c02" not in sy["pending"]["acks"]
    assert set(sy["applied"]) == want - {"c02"}


# ---------------------------------------------------------------------------
# D5(사용자 결정 2026-12-11): 열기 번호. 빼기 전에 만든 본문을 다시 연 뒤 보내면 거절되고 설정이 바뀌지 않음
# ---------------------------------------------------------------------------

def test_D5_열기_번호는_열_때마다_새로_매기고_빼기와_다시_열기마다_rev_가_오른다(rig):
    pid = rig.ready("가")
    other = rig.ready("나")
    first = rig.sync(pid)["opened"]
    assert rig.sync(other)["opened"] > first
    rev = rig.sync(pid)["rev"]
    rig.sess.remove_image(pid)
    rig.open("가")
    assert rig.sync(pid)["opened"] > rig.sync(other)["opened"] > first
    assert rig.sync(pid)["rev"] > rev
    # 이미 열린 사진을 또 열면(건너뜀) 열기 번호는 그대로
    opened = rig.sync(pid)["opened"]
    out = rig.sess.open_paths(paths=[rig.paths["가"]])
    assert out["added"] == [] and rig.sync(pid)["opened"] == opened


def test_D5_빼기_전에_만든_본문을_다시_연_뒤_보내면_거절되고_설정이_바뀌지_않는다(rig):
    pid = rig.ready()
    rig.analyze(pid, client="w1", seq=1)
    rig.finish()
    info = rig.info(pid)
    old = info["sync"]["opened"]
    # 빼기 전에 만든 본문(화면이 보낸 뒤 목록에서 뺌 → 다시 엶 → 그제야 서버에 닿음)
    analyze_body = {"base_version": info["version"], "client": "w1", "seq": 2, "opened": old,
                    "method": "manual", "value": 100, "settings": {"thin_kernel": "rect"}}
    scale_body = {"base_version": info["version"], "client": "w1", "opened": old, "method": "dpi", "dpi": 300}
    rig.sess.remove_image(pid)
    rig.open("가")
    before = rig.info(pid)
    assert before["version"] == info["version"]                          # 되살린 사진은 판 번호가 같음(판 번호로는 못 가림)
    assert before["sync"]["opened"] != old
    for call in (lambda: rig.sess.request_analysis(pid, dict(analyze_body)),
                 lambda: rig.sess.set_scale(pid, dict(scale_body)),
                 # 판 번호도 다르면 열기 번호를 먼저 봄
                 lambda: rig.sess.request_analysis(pid, dict(analyze_body, base_version=1)),
                 lambda: rig.sess.set_scale(pid, dict(scale_body, base_version=1))):
        e = rejected(call, "stale_request")
        assert e.status == 409 and e.extra["state"] == before
    after = rig.info(pid)
    assert after == before and after["sync"]["pending"] is None and after["sync"]["seen"] == {"w1": 1}
    assert after["settings"]["method"] == "otsu" and after["scale"]["method"] == "none"
    assert not rig.q.gates                                                 # 작업도 만들지 않음
    # 지금 열기 번호를 실으면 받음
    rig.sess.request_analysis(pid, dict(analyze_body, opened=before["sync"]["opened"]))
    rig.finish()
    assert rig.info(pid)["settings"]["method"] == "manual" and rig.sync(pid)["applied"] == {"w1": 2}
    rig.sess.set_scale(pid, dict(scale_body, opened=before["sync"]["opened"], base_version=rig.info(pid)["version"]))
    rig.finish()
    assert rig.info(pid)["scale"]["dpi"] == 300


def test_D5_열기_번호를_싣지_않았거나_꼴이_맞지_않으면_지금과_같다(rig):
    pid = rig.ready()
    old = rig.sync(pid)["opened"]
    rig.sess.remove_image(pid)
    rig.open("가")
    # 싣지 않은 옛 화면의 요청은 다시 연 뒤에도 받음(지금 동작 그대로)
    rig.analyze(pid, method="triangle")
    rig.finish()
    assert rig.info(pid)["settings"]["method"] == "triangle"
    for i, bad in enumerate((True, -1, "%d" % old, 1.5, None)):
        rig.analyze(pid, opened=bad, method="manual", value=90 + i)
        rig.finish()
        assert rig.info(pid)["settings"]["value"] == 90 + i
        rig.scale(pid, opened=bad, method="dpi", dpi=300 + i)
        rig.finish()
        assert rig.info(pid)["scale"]["dpi"] == 300 + i


# ---------------------------------------------------------------------------
# 단계 8 의 전체 확인에서 찾은 흔들림: 작업 번호를 적기 전에 일꾼이 분석 작업을 집는 차례
# ---------------------------------------------------------------------------
class EagerQueue(JobQueue):
    """진짜 JobQueue 그대로이고, submit 이 돌려주기 전에 일꾼이 작업을 집게 합니다(그 작업이 끝나거나 EAGER_S 초가 지날
    때까지 submit 이 기다림). 작업을 넣은 스레드가 돌려받은 작업 번호를 적기 전에 일꾼이 작업을 시작하는 차례입니다."""

    EAGER_S = 0.5

    def submit(self, kind, work, image_id=None, steps=3):
        left = threading.Event()

        def eager(report):
            try:
                return work(report)
            finally:
                left.set()

        job_id = super().submit(kind, eager, image_id=image_id, steps=steps)
        left.wait(self.EAGER_S)
        return job_id


def test_작업_번호를_적기_전에_일꾼이_분석을_집어도_분석은_끝나고_pending_이_남지_않는다(tmp_path):
    """전체 확인(3.13 문서 시험 19파일)에서 test_app_finish_fixes 의 U09 가 한 번 분석 작업 'error' 로 깨졌습니다(다시 돌린
    69번은 통과). 일꾼이 작업 번호(holder['id'])를 적기 전에 작업을 집으면 'internal'(KeyError: 'id')로 끝나고 pending 이
    그 작업 번호를 쥔 채 남았습니다(p16 의 probe 로 같은 꼴을 확인). 이 차례를 EagerQueue 로 늘 만들어 봅니다.
    기대값의 출처: 같은 차례가 아닐 때의 동작(작업이 done, pending 이 비고 fails 가 없음)."""
    folder = os.path.join(str(tmp_path), "사진 (합성)")
    os.makedirs(folder)
    path = os.path.join(folder, "가.png")
    make_scene(path, 1)
    q = EagerQueue()
    sess = S.Session(results_dir=os.path.join(str(tmp_path), "결과"), jobs=q,
                     app_info={"program": "plantimg", "version": "시험"}, memory_probe=lambda: None)
    try:
        pid = sess.open_paths(paths=[path])["added"][0]["id"]
        assert q.wait(sess.request_load(pid)["job_id"], timeout=WAIT_S)["status"] == "done"
        for body in ({}, {"client": "w1", "seq": 1}):
            body["base_version"] = sess.info(pid)["version"]
            out = sess.request_analysis(pid, body)
            view = q.wait(out["job_id"], timeout=WAIT_S)
            assert view["status"] == "done", view
            info = sess.info(pid)
            assert info["sync"]["pending"] is None and info["sync"]["fails"] == [], info["sync"]
            assert info["sync"]["done"]["job_id"] == out["job_id"]
        out = sess.set_scale(pid, {"base_version": sess.info(pid)["version"], "method": "dpi", "dpi": 300})
        view = q.wait(out["job_id"], timeout=WAIT_S)                   # 축척 작업도 같은 길(_submit_analysis)
        assert view["status"] == "done", view
        assert sess.info(pid)["sync"]["pending"] is None and sess.info(pid)["scale"]["dpi"] == 300
    finally:
        sess.close()


# ---------------------------------------------------------------------------
# 재수정 5차 P1: 이름을 실은 줄 명령은 판 번호가 아니라 서버 기록(남이 바꿨는지)으로 정함(R3-06·R4-05)
# 고치기 전(2f0dad0)에는 판 번호만 보아, 화면이 남의 바꿈을 보았는지(답이 화면에 닿은 차례)에 따라 받거나 409 였습니다.
# ---------------------------------------------------------------------------

def _analyzed(rig):
    pid = rig.ready()
    rig.analyze(pid, client="w1", seq=1)
    rig.finish()
    return pid


def test_P1_남이_바꾼_뒤의_되돌리기는_화면이_본_판과_상관없이_409_other_changed(rig):
    pid = _analyzed(rig)
    v0 = rig.info(pid)["version"]
    rig.sess.edit(pid, {"action": "exclude", "labels": [1], "base_version": v0, "client": "w1"})     # 내 빼기
    rig.sess.edit(pid, {"action": "exclude", "labels": [2], "base_version": v0 + 1, "client": "w2"})  # 다른 창이 2 를 뺌
    now = rig.info(pid)["version"]
    # 화면이 다른 창의 바꿈을 보았든(now) 못 보았든(v0 + 1) 같은 답(X9b 의 두 차례)
    for base in (now, v0 + 1):
        with pytest.raises(S.SessionError) as e:
            rig.sess.undo(pid, base, client="w1")
        assert (e.value.status, e.value.code) == (409, "other_changed")
        assert e.value.extra["state"]["version"] == now
        assert (e.value.message, e.value.advice) == S.TEXT["other_changed"]
        rig.sess.edit(pid, {"action": "exclude", "labels": [3], "base_version": now, "client": "w2"})
        rig.sess.undo(pid, rig.info(pid)["version"], client="w2")                                # 다시 남이 바꿈
        now = rig.info(pid)["version"]
    # 거절이 맞닿음이므로 다시 누르면 받습니다(이때 되돌리는 것은 맨 위의 기록)
    with pytest.raises(S.SessionError):
        rig.sess.undo(pid, now, client="w1")
    out = rig.sess.undo(pid, 0, client="w1")                     # 판 번호는 보지 않음
    assert out["version"] == now + 1 and out["done_text"]


def test_P1_내_작업은_바꿈으로_치지_않고_남이_함께_실은_작업은_친다(rig):
    pid = _analyzed(rig)
    rig.sess.edit(pid, {"action": "exclude", "labels": [1], "base_version": 0, "client": "w1"})
    rig.analyze(pid, client="w1", seq=2, settings={"thin_kernel": "rect"})
    rig.finish()
    assert rig.sess.undo(pid, 0, client="w1")["version"] == rig.info(pid)["version"]          # 내 작업 하나: 받음
    # Y10: 다른 창의 분석에 내 축척이 합쳐짐(작업의 by = [w2, w1]) → 끝 → 되돌리기
    rig.analyze(pid, client="w2", seq=1, settings={"fill": False})
    rig.sess.set_scale(pid, {"method": "dpi", "dpi": 300, "base_version": 0, "client": "w1"})
    assert rig.sync(pid)["pending"]["by"] == ["w2", "w1"]
    while rig.q.gates:
        rig.finish()
    with pytest.raises(S.SessionError) as e:
        rig.sess.undo(pid, rig.info(pid)["version"], client="w1")
    assert e.value.code == "other_changed"


def test_P1_축척과_빼기도_같고_이름이_없으면_예전처럼_판_번호(rig):
    pid = _analyzed(rig)
    v = rig.info(pid)["version"]
    rig.sess.edit(pid, {"action": "exclude", "labels": [1], "base_version": v, "client": "w1"})
    rig.sess.edit(pid, {"action": "exclude", "labels": [2], "base_version": v + 1})               # 이름 없는 요청 = 남
    with pytest.raises(S.SessionError) as e:                                                        # X9a: 축척
        rig.sess.set_scale(pid, {"method": "dpi", "dpi": 300, "base_version": v + 2, "client": "w1"})
    assert e.value.code == "other_changed"
    out = rig.sess.set_scale(pid, {"method": "dpi", "dpi": 300, "base_version": 0, "client": "w1"})
    assert out["job_id"]
    while rig.q.gates:
        rig.finish()
    # 이름이 없으면 판 번호가 같아야 받습니다(옛 화면·시험 도구)
    with pytest.raises(S.SessionError) as e:
        rig.sess.undo(pid, 1)
    assert e.value.code == "version_conflict"
    rig.sess.undo(pid, rig.info(pid)["version"])
    # 읽기 요청은 맞닿음: 남이 바꾼 뒤 그 화면이 다시 읽으면 다음 명령을 받습니다
    # [재수정 6차 R5-02] 서버가 모르는 이름의 첫 줄 명령은 판 번호로 판정하므로, 창 w2 를 먼저 엽니다(사진 정보 물음에 이름을 실음)
    rig.sess.info(pid, client="w2")
    rig.sess.edit(pid, {"action": "exclude", "labels": [3], "base_version": 0, "client": "w2"})
    rig.load(pid, reload=False)
    rig.sess.request_load(pid, client="w1")
    rig.finish()
    assert rig.sess.edit(pid, {"action": "include", "labels": [3], "base_version": 0, "client": "w1"})["changed"]


def test_P1_화면_서버도_이름을_넘긴다(tmp_path):
    q = GatedQueue()
    folder = os.path.join(str(tmp_path), "사진")
    os.makedirs(folder)
    path = os.path.join(folder, "가.png")
    make_scene(path)
    client = Api(make_app(tmp_path, jobs=q))
    try:
        (pid,) = client.open(path)
        client.post("/api/images/%s/load" % pid, {"client": "w1"})
        q.finish_next()
        client.post("/api/images/%s/analyze" % pid, {"base_version": client.version(pid), "client": "w1", "seq": 1})
        q.finish_next()
        v = client.version(pid)
        assert client.post("/api/images/%s/edit" % pid, {"action": "exclude", "labels": [1], "base_version": v,
                                                         "client": "w2"}).status_code == 200
        for path_ in ("undo", "redo"):
            body = assert_error(client.post("/api/images/%s/%s" % (pid, path_), {"base_version": v + 1, "client": "w1"}),
                                409, "other_changed")
            assert body["state"]["version"] == v + 1
            client.post("/api/images/%s/edit" % pid, {"action": "exclude", "labels": [2], "base_version": 0, "client": "w2"})
            v = client.version(pid) - 1
        r = client.post("/api/images/%s/undo" % pid, {"base_version": 0, "client": "w1"})
        assert r.status_code == 200
    finally:
        while q.gates:
            q.finish_next()
        client.session.close()


# -- 재수정 6차: 서버가 누른 때를 정함(내보내기 예약·창마다 차례), 처음 연 창 알기(R5-02), 폴더 적용 창마다 판정(R5-03) --------

def _grab(rig):
    """내보내기 작업이 받은 내용(사진마다 번호·뺀 물체·축척 dpi·까락 커널·구멍 메우기)을 적고 파일은 쓰지 않습니다."""
    got = []

    def fake(items, left_out, report, definition=None):
        got.append([(it["id"], tuple(it["user_excluded"]), it["scale"].get("dpi"),
                     it["result"]["conditions"]["objects"]["thin_kernel"],
                     it["result"]["conditions"]["objects"]["fill"]) for it in items])
        return {"n": len(items), "left_out": left_out}
    rig.sess._export_work = fake
    return got


def _reserve(rig, key="k1", client="w1", **kw):
    kw.setdefault("hold", [])
    kw.setdefault("seqs", {})
    return rig.sess.request_export(None, None, client=client, key=key, **kw)


def test_R6_기다릴_것이_없는_내보내기는_닿은_때의_내용이고_뒤에_누른_빼기는_들지_않는다(rig):
    pid = _analyzed(rig)
    got = _grab(rig)
    out = _reserve(rig, cur=pid)
    assert out["waiting"] == [] and out["image_ids"] == [pid]
    rig.sess.edit(pid, {"action": "exclude", "labels": [1], "base_version": 0, "client": "w1"})   # 누른 뒤의 Delete
    rig.finish()
    assert got == [[(pid, (), None, "disk", True)]]


def test_R6_도는_내_분석에_핀하고_누른_뒤의_설정_바꾸기는_내보내기에_들지_않는다(rig):
    pid = _analyzed(rig)
    got = _grab(rig)
    rig.analyze(pid, client="w1", seq=2, settings={"thin_kernel": "rect"})       # 누르기 전의 모양 단추(작업 대기)
    out = _reserve(rig, cur=pid)
    assert out["waiting"] == [pid] and out["job_id"]
    assert rig.q.get(out["job_id"])["status"] == "queued"
    rig.analyze(pid, client="w1", seq=3, settings={"fill": False})               # 누른 뒤의 바꾸기(앞 작업을 밀어냄)
    first = rig.finish()                                                         # 핀한 작업: 밀렸지만 끝까지 계산
    assert first["status"] == "superseded"
    rig.finish()                                                                 # 누른 뒤의 작업은 사진에 적용
    view = rig.q.wait(out["job_id"], timeout=WAIT_S)
    assert view["status"] == "done", view
    assert got == [[(pid, (), None, "rect", True)]]
    assert rig.info(pid)["settings"]["given"]["fill"] is False


def test_R6_줄에_남은_사진은_cap_을_받을_때_정하고_그_뒤_명령은_들지_않는다(rig):
    pid = _analyzed(rig)
    got = _grab(rig)
    out = _reserve(rig, hold=[pid], cur=pid)
    assert out["waiting"] == [pid]
    rig.sess.edit(pid, {"action": "exclude", "labels": [1], "base_version": 0, "client": "w1"})   # 누르기 전에 줄에 선 빼기
    assert rig.sess.capture_export("k1", pid, client="w1")["waiting"] == []
    rig.sess.edit(pid, {"action": "exclude", "labels": [2], "base_version": 0, "client": "w1"})   # 누른 뒤의 빼기
    view = rig.q.wait(out["job_id"], timeout=WAIT_S)
    assert view["status"] == "done", view
    assert got == [[(pid, (1,), None, "disk", True)]]
    assert rig.sess.capture_export("k1", pid, client="w1")["ok"] is False        # 끝난 예약: 아무것도 하지 않음


def test_R6_두_번_누른_내보내기는_늘_두_번_내보낸다(rig):
    pid = _analyzed(rig)
    got = _grab(rig)
    rig.analyze(pid, client="w1", seq=2, settings={"thin_kernel": "rect"})
    a = _reserve(rig, key="k1", cur=pid)
    b = _reserve(rig, key="k2", cur=pid)
    assert a["job_id"] != b["job_id"] and a["waiting"] == b["waiting"] == [pid]
    rig.finish()
    for out in (a, b):
        assert rig.q.wait(out["job_id"], timeout=WAIT_S)["status"] == "done"
    assert got == [[(pid, (), None, "rect", True)]] * 2


def test_R6_핀한_작업이_오류면_예약은_export_chain_으로_끝난다(rig):
    pid = _analyzed(rig)
    _grab(rig)
    rig.analyze(pid, client="w1", seq=2, settings={"thin_kernel": "rect"})
    out = _reserve(rig, cur=pid)
    rig.finish_broken(pid)
    view = rig.q.wait(out["job_id"], timeout=WAIT_S)
    assert view["status"] == "error" and view["error"]["code"] == "export_chain"
    assert (view["error"]["message"], view["error"]["advice"]) == S.TEXT["export_chain"]


def test_R6_보던_사진이_아닌_사진의_핀한_작업이_오류면_지금_분석을_내보낸다(rig):
    """[재수정 6차] 다른 사진(누를 때 보던 사진이 아님)의 핀한 작업이 오류면 그 사진은 오류 앞의 지금 분석을 내보냅니다. 화면이 그 오류를
    받은 뒤 눌렀을 때 서버가 지금 사진을 내보내는 것과 같게(예전 failed_left_out 은 그 둘이 갈렸음. 탐색기 CF)."""
    pid = _analyzed(rig)
    other = rig.ready("나")
    rig.analyze(other, client="w1", seq=1)
    rig.finish()
    got = _grab(rig)
    rig.analyze(other, client="w1", seq=2, settings={"thin_kernel": "rect"})     # 다른 사진에서 누르기 전에 바꿈
    out = _reserve(rig, cur=pid)
    assert out["waiting"] == [other]
    rig.finish_broken(other)
    view = rig.q.wait(out["job_id"], timeout=WAIT_S)
    assert view["status"] == "done", view
    assert got == [[(pid, (), None, "disk", True), (other, (), None, "disk", True)]]   # 오류 앞의(rect 가 아닌) 분석
    assert view["result"]["left_out"] == []
    assert "failed_left_out" not in S.TEXT


def test_R6_누를_때_답을_받지_못한_분석을_실은_작업이_예약보다_먼저_오류로_끝나도_export_chain(rig):
    """[재수정 6차] seqs 사진: 누를 때 답을 받지 못한 내 분석 요청(번호 2)을 실은 작업이, 예약이 서버에 닿기 전에 오류로 끝났어도 핀한 작업의
    오류와 같게 정합니다(보던 사진이면 export_chain, 다른 사진이면 오류 앞의 지금 분석). 한 오류는 내보내기를 한 번만 막습니다(_chained):
    그 오류로 이미 그만둔 뒤에 다시 누른 예약은 지금 분석을 내보냅니다. 예전에는 cap 을 기다렸다가 그때의 옛 분석을 내보내, 작업의 오류가
    예약보다 먼저 끝났는지(서버 쪽 때)와 화면이 그 오류를 cap 앞에 알았는지(답이 닿은 차례)에 따라 끝이 갈렸습니다."""
    pid = _analyzed(rig)
    other = rig.ready("나")
    rig.analyze(other, client="w1", seq=1)
    rig.finish()
    got = _grab(rig)
    rig.analyze(pid, client="w1", seq=2, settings={"thin_kernel": "rect"})
    rig.finish_broken(pid)                                                       # 예약이 닿기 전에 오류로 끝남
    out = _reserve(rig, key="k1", seqs={pid: 2}, cur=pid)
    view = rig.q.wait(out["job_id"], timeout=WAIT_S)
    assert view["status"] == "error" and view["error"]["code"] == "export_chain", view
    assert view["error"]["image_id"] == pid and view["error"]["job_id"]
    # 다른 사진(cur 가 아님)에서는 그 사진의 오류 앞 분석을 내보냄. 보던 사진은 이미 그 오류로 한 번 막았으므로(k1) 지금 분석을 내보냄
    rig.analyze(other, client="w1", seq=2, settings={"thin_kernel": "rect"})
    rig.finish_broken(other)
    out2 = _reserve(rig, key="k2", seqs={other: 2}, cur=pid)
    assert out2["waiting"] == []
    rig.finish()                                                                 # 내보내기 작업
    view2 = rig.q.wait(out2["job_id"], timeout=WAIT_S)
    assert view2["status"] == "done", view2
    assert view2["result"]["left_out"] == []
    rig.analyze(pid, client="w1", seq=3, settings={"fill": False})
    out3 = _reserve(rig, key="k3", hold=[], seqs={pid: 3}, cur=pid)             # 번호 3 을 쥔 작업에 핀
    assert out3["waiting"] == [pid]
    rig.finish_broken(pid)
    assert rig.q.wait(out3["job_id"], timeout=WAIT_S)["error"]["code"] == "export_chain"
    out4 = _reserve(rig, key="k4", hold=[pid], seqs={pid: 3}, cur=pid)          # 같은 오류로 다시: cap 으로 정해도 한 번만 막음
    assert out4["waiting"] == [pid]
    rig.sess.capture_export("k4", pid, client="w1")
    assert rig.q.wait(out4["job_id"], timeout=WAIT_S)["status"] == "done"
    assert got == [[(pid, (), None, "disk", True), (other, (), None, "disk", True)]] * 2


def test_R6_모르는_화면의_첫_줄_명령은_판_충돌이어도_그_화면을_안다(rig):
    """[재수정 6차 R5-02] 서버가 모르는 화면의 첫 줄 명령은 판 번호로 판정하고, 받아들였든 409(최신 상태를 함께 보냄)든 그 화면을 압니다.
    그래서 다음 명령은 화면 이름으로(그 뒤 남이 바꿨는지) 판정합니다."""
    pid = _analyzed(rig)
    v = rig.info(pid)["version"]
    with pytest.raises(S.SessionError) as e:
        rig.sess.undo(pid, v - 1, client="w9")                                   # 모르는 화면, 옛 판
    assert e.value.code == "version_conflict"
    assert "w9" in rig.sess.sync_clients
    rig.sess.undo(pid, v - 1, client="w9")                                       # 이제 아는 화면: 남의 바꿈이 없어 받음
    assert rig.info(pid)["version"] == v + 1


def test_R6_화면이_그만두면_export_stopped(rig):
    pid = _analyzed(rig)
    out = _reserve(rig, hold=[pid], cur=pid)
    rig.sess.capture_export("k1", pid, client="w1", abort=True)
    view = rig.q.wait(out["job_id"], timeout=WAIT_S)
    assert view["status"] == "error" and view["error"]["code"] == "export_stopped"


def test_R6_seqs_받아들인_요청은_핀하고_받아들여지지_않은_요청은_바로_정한다(rig):
    pid = _analyzed(rig)
    got = _grab(rig)
    rig.analyze(pid, client="w1", seq=2, settings={"thin_kernel": "rect"})
    out = _reserve(rig, key="k1", seqs={pid: 2}, cur=pid)
    assert out["waiting"] == [pid]
    rig.finish()
    assert rig.q.wait(out["job_id"], timeout=WAIT_S)["status"] == "done"
    # [재수정 7차 R6-04] 번호 3 은 받아들여지지 않았음: 서버는 창마다 cseq 차례로 받으므로 내보내기가 닿을 때 누르기 전 요청은 이미 다
    # 닿았고(거절·끊김), 화면은 cap 을 보내지 않습니다. 기다리지 않고 지금 내용으로 정하고, 뒤에 닿은 요청은 들지 않습니다
    # (예전: cap 을 기다려, cap 과 그 다시 보냄을 잃으면 예약이 끝나지 않음)
    out2 = _reserve(rig, key="k2", seqs={pid: 3}, cur=pid)
    assert out2["waiting"] == []
    assert (lambda v: (v["id"], v["status"]))(rig.finish()) == (out2["job_id"], "done")   # 바로 넣은 내보내기 작업(문을 엶)
    rig.analyze(pid, client="w1", seq=3, settings={"fill": False})
    rig.finish()
    assert got == [[(pid, (), None, "rect", True)], [(pid, (), None, "rect", True)]]


def test_R6_이름이_없으면_예전처럼_바로_내보낸다(rig):
    pid = _analyzed(rig)
    got = _grab(rig)
    out = rig.sess.request_export(None, None)
    assert "waiting" not in out
    rig.finish()
    assert got == [[(pid, (), None, "disk", True)]]


def test_R6_차례기는_창마다_cseq_차례로_처리한다():
    from plantimg.app.server import Sequencer
    seq = Sequencer(wait_s=2.0)
    done = []

    def go(n, delay):
        time.sleep(delay)
        seq.enter("w1", n)
        done.append(n)
        seq.leave("w1", n)

    ts = [threading.Thread(target=go, args=(2, 0.0)), threading.Thread(target=go, args=(1, 0.2))]
    for t in ts:
        t.start()
    for t in ts:
        t.join(5)
    assert done == [1, 2]
    # 다른 창은 기다리지 않고, 앞 번호가 끝내 오지 않으면 wait_s 뒤에 처리
    t0 = time.monotonic()
    seq2 = Sequencer(wait_s=0.3)
    seq2.enter("w2", 3)
    assert 0.25 <= time.monotonic() - t0 < 2.0
    seq2.leave("w2", 3)
    t0 = time.monotonic()
    seq2.enter("w2", 2)                                  # 이미 지난 번호: 기다리지 않음
    assert time.monotonic() - t0 < 0.2


def test_R5_02_처음_연_창은_서버가_알고_모르는_창은_판_번호로_판정한다(rig):
    pid = _analyzed(rig)
    v = rig.info(pid)["version"]
    rig.sess.state(client="w4")                                       # 창 w4 를 엶(아무것도 누르지 않음)
    rig.sess.edit(pid, {"action": "exclude", "labels": [1], "base_version": v, "client": "w1"})   # w1 이 1 을 뺌
    with pytest.raises(S.SessionError) as e:                          # Z3: 보지 못한 w4 의 Ctrl+Z
        rig.sess.undo(pid, v, client="w4")
    assert e.value.code == "other_changed"
    with pytest.raises(S.SessionError) as e:                          # 서버가 모르는 창(밀려난 이름 등)은 판 번호로
        rig.sess.undo(pid, v, client="w3")
    assert e.value.code == "version_conflict"
    assert rig.info(pid)["version"] == v + 1                          # w1 의 빼기가 지켜짐
    rig.sess.info(pid, client="w5")                                   # 사진 정보 물음도 창을 알림(맞닿음은 아님)
    rig.sess.edit(pid, {"action": "exclude", "labels": [2], "base_version": 0, "client": "w1"})
    with pytest.raises(S.SessionError) as e:
        rig.sess.undo(pid, 0, client="w5")
    assert e.value.code == "other_changed"


def test_R5_02_화면_서버의_state_info_물음이_이름을_넘긴다(tmp_path):
    q = GatedQueue()
    folder = os.path.join(str(tmp_path), "사진")
    os.makedirs(folder)
    path = os.path.join(folder, "가.png")
    make_scene(path)
    client = Api(make_app(tmp_path, jobs=q))
    try:
        (pid,) = client.open(path)
        client.post("/api/images/%s/load" % pid, {"client": "w1"})
        q.finish_next()
        client.post("/api/images/%s/analyze" % pid, {"base_version": client.version(pid), "client": "w1", "seq": 1})
        q.finish_next()
        v = client.version(pid)
        assert client.get("/api/state?client=w2").status_code == 200
        assert client.get("/api/images/%s?client=w3" % pid).status_code == 200
        client.post("/api/images/%s/edit" % pid, {"action": "exclude", "labels": [1], "base_version": v, "client": "w1"})
        for name in ("w2", "w3"):
            assert_error(client.post("/api/images/%s/undo" % pid, {"base_version": v, "client": name}), 409, "other_changed")
    finally:
        while q.gates:
            q.finish_next()
        client.session.close()


def test_R5_03_이름_있는_폴더_적용은_판_번호가_아니라_창마다_판정한다(rig):
    a = rig.ready("가")
    b = rig.ready("나")
    rig.sess.state(client="w1")
    v = rig.info(a)["version"]
    rig.sess.set_scale(a, {"method": "dpi", "dpi": 300, "base_version": v, "client": "w1"})       # 내 축척(답이 늦음)
    out = rig.sess.apply_scale_to_folder(a, base_version=v, client="w1")                            # Z22: 옛 판 번호로도 받음
    assert out["applied"] == 1 and rig.info(b)["scale"]["dpi"] == 300
    rig.sess.set_scale(a, {"method": "dpi", "dpi": 600, "base_version": rig.info(a)["version"]})   # 이름 없는 다른 창
    with pytest.raises(S.SessionError) as e:                                                         # Z4: 남이 바꾼 뒤
        rig.sess.apply_scale_to_folder(a, base_version=rig.info(a)["version"], client="w1")
    assert e.value.code == "other_changed"
    assert rig.sess.apply_scale_to_folder(a, base_version=0, client="w1")["applied"] == 1           # 거절이 맞닿음
    with pytest.raises(S.SessionError) as e:                                                         # 이름이 없으면 예전처럼
        rig.sess.apply_scale_to_folder(a, base_version=0)
    assert e.value.code == "version_conflict"


def test_R6_같은_작업에_핀한_예약_둘은_그_오류로_먼저_누른_것만_그만둔다(rig):
    """[재수정 6차] 한 오류는 내보내기를 한 번만 막습니다. 작업이 도는 동안 두 번 누르면 둘 다 그 작업에 핀하는데, 오류로 끝나면 먼저 누른
    예약만 export_chain 이고 뒤의 것은 지금(오류 앞의) 분석을 내보냅니다(그 오류를 받은 뒤 다시 누른 것과 같게. 탐색기 I6d)."""
    pid = _analyzed(rig)
    got = _grab(rig)
    rig.analyze(pid, client="w1", seq=2, settings={"thin_kernel": "rect"})
    a = _reserve(rig, key="k1", cur=pid)
    b = _reserve(rig, key="k2", cur=pid)
    assert a["waiting"] == b["waiting"] == [pid]
    rig.finish_broken(pid)
    assert rig.q.wait(a["job_id"], timeout=WAIT_S)["error"]["code"] == "export_chain"
    assert rig.q.wait(b["job_id"], timeout=WAIT_S)["status"] == "done"
    assert got == [[(pid, (), None, "disk", True)]]


def test_R6_화면이_보낸_ok_job_의_오류로는_그만두지_않는다(rig):
    """[재수정 6차] 화면이 이미 그 오류로 [내보내기]를 한 번 막았으면(ok_job) 서버는 그 오류로 다시 그만두지 않습니다."""
    pid = _analyzed(rig)
    got = _grab(rig)
    rig.analyze(pid, client="w1", seq=2, settings={"thin_kernel": "rect"})
    rig.finish_broken(pid)
    jid = rig.sess.images[pid].sync_fails[-1]["job_id"]
    out = _reserve(rig, key="k1", cur=pid, ok_job=jid)
    rig.finish()   # 내보내기 작업
    assert rig.q.wait(out["job_id"], timeout=WAIT_S)["status"] == "done"
    assert got == [[(pid, (), None, "disk", True)]]
    with pytest.raises(S.SessionError) as e:
        rig.sess.request_export(None, None, client="w1", key="k2", hold=[], seqs={}, cur=pid, ok_job=3)
    assert e.value.code == "bad_request"


def test_R6_오류_뒤에_성공한_분석이_있으면_그_오류로_막지_않는다(rig):
    """[재수정 6차] 서버는 마지막으로 끝난 분석 뒤의 내 작업 오류만 봅니다(그 뒤에 성공한 분석이 그 오류를 덮음)."""
    pid = _analyzed(rig)
    got = _grab(rig)
    rig.analyze(pid, client="w1", seq=2, settings={"thin_kernel": "rect"})
    rig.finish_broken(pid)
    rig.analyze(pid, client="w1", seq=3, settings={"fill": False})
    rig.finish()
    out = _reserve(rig, key="k1", cur=pid)
    rig.finish()   # 내보내기 작업
    assert rig.q.wait(out["job_id"], timeout=WAIT_S)["status"] == "done"
    assert got == [[(pid, (), None, "disk", False)]]


def test_R6_cap_을_기다리는_사진을_남이_바꾸면_그_바꿈_앞_내용으로_정한다(rig):
    """[재수정 6차 짝 시험] 예약이 서버에 닿은 뒤에 닿은 남의 바꿈은 그 예약의 내보낸 내용에 들지 않습니다. 화면이 그 사진을
    hold 했는지(누를 때 축척 답을 받았는지)와 무관하게: hold 하지 않았으면 예약 때 뜨고, hold 했으면 남의 바꿈 직전에 정합니다
    (session._settle_caps. 고치기 전에는 cap 때 떠서 남이 뺀 물체 1 이 들었음)."""
    pid = _analyzed(rig)
    got = _grab(rig)
    out = _reserve(rig, hold=[pid], cur=pid)
    assert out["waiting"] == [pid]
    rig.sess.edit(pid, {"action": "exclude", "labels": [1], "base_version": rig.info(pid)["version"],
                        "client": "w2"})                                         # 다른 창의 Delete(처음 보는 창: 판 번호로 판정)
    view = rig.q.wait(out["job_id"], timeout=WAIT_S)
    assert view["status"] == "done", view
    assert got == [[(pid, (), None, "disk", True)]]
    assert rig.sess.capture_export("k1", pid, client="w1")["ok"] is False        # 이미 정한 예약: 늦은 cap 은 아무것도 하지 않음
    # hold 하지 않은 같은 누름(예약 때 바로 뜸)과 같음
    got.clear()
    out2 = _reserve(rig, key="k2", cur=pid)
    rig.finish()   # 내보내기 작업
    assert rig.q.wait(out2["job_id"], timeout=WAIT_S)["status"] == "done"
    assert got == [[(pid, (1,), None, "disk", True)]]                            # 그 뒤의 누름에는 듦


def test_R6_cap_을_기다리는_사진을_남이_분석에_넣어도_그_앞_내용으로_정하고_내_명령은_정하지_않는다(rig):
    pid = _analyzed(rig)
    got = _grab(rig)
    out = _reserve(rig, hold=[pid], cur=pid)
    rig.sess.edit(pid, {"action": "exclude", "labels": [2], "base_version": 0, "client": "w1"})   # 내 누르기 전 명령: 정하지 않음
    assert rig.q.get(out["job_id"])["status"] == "queued"
    rig.analyze(pid, client="w2", seq=1, settings={"thin_kernel": "rect"})       # 다른 창의 모양 단추: 그 앞 내용으로 정함
    view = rig.q.wait(out["job_id"], timeout=WAIT_S)
    assert view["status"] == "done", view
    assert got == [[(pid, (2,), None, "disk", True)]]
    rig.finish()                                                                 # 다른 창의 분석


def test_R6_cap_을_기다리는_사진을_남이_목록에서_빼면_빼기_앞_내용으로_넣는다(rig):
    """[재수정 6차 짝 시험 t3-scale-export+otherRemove1] 고치기 전에는 cap 때 사진이 없어 no_images 로 끝났습니다(hold 하지
    않은 같은 누름은 예약 때 떠서 그 사진을 내보냄)."""
    pid = _analyzed(rig)
    got = _grab(rig)
    out = _reserve(rig, hold=[pid], cur=pid)
    rig.sess.remove_image(pid)                                                   # 다른 창의 [목록에서 빼기]
    view = rig.q.wait(out["job_id"], timeout=WAIT_S)
    assert view["status"] == "done", view
    assert got == [[(pid, (), None, "disk", True)]]
    assert rig.sess.capture_export("k1", pid, client="w1")["ok"] is False


# ---- [재수정 7차] 화면이 누를 때 바로 보냄(창마다 cseq 차례가 전역 한 줄)에 맞춘 서버 판정(PHASE4_PLAN 24.8 의 60~64) ----

def test_R7_아는_화면의_분석_요청은_판_번호를_보지_않고_이름이_없거나_모르는_화면은_예전처럼_본다(rig):
    """화면은 앞 편집의 답을 기다리지 않고 분석 요청을 보내므로, 실은 판 번호가 서버보다 옛것일 수 있습니다. 아는 화면(이름·번호가 맞음)
    이면 판 번호로 거절하지 않습니다(다시 보내면 뒤에 누른 요청 뒤로 밀림). 이름이 없거나 서버가 모르는 화면은 예전처럼 판 번호."""
    pid = _analyzed(rig)
    v0 = rig.info(pid)["version"]
    rig.sess.edit(pid, {"action": "exclude", "labels": [1], "base_version": v0, "client": "w1"})       # 답을 받기 전에
    out = rig.sess.request_analysis(pid, {"base_version": v0, "client": "w1", "seq": 2, "settings": {"fill": False}})
    assert out["job_id"] and rig.sync(pid)["pending"]["acks"]["w1"] == 2
    for body in ({"base_version": v0}, {"base_version": v0, "client": "w9", "seq": 1}):
        with pytest.raises(S.SessionError) as e:
            rig.sess.request_analysis(pid, dict(body, settings={"fill": True}))
        assert (e.value.status, e.value.code) == (409, "version_conflict")
    with pytest.raises(S.SessionError) as e:                    # 번호가 더 새 요청보다 작으면 예전처럼 stale_request
        rig.sess.request_analysis(pid, {"base_version": v0, "client": "w1", "seq": 1, "settings": {"fill": True}})
    assert e.value.code == "stale_request"


def test_R7_편집이_실은_분석_보관본_번호가_지금과_다르면_409_edit_stale(rig):
    """편집(물체 빼기·되살리기)은 누를 때 보던 분석의 보관본 번호(sync.aid)를 싣습니다. 서버에서 그 사이 분석이 바뀌었으면(새 분석이
    끝남·되돌리기가 다른 분석으로 돌림) 그 물체 번호는 다른 물체일 수 있으므로 409 edit_stale(최신 상태를 함께)로 받지 않습니다.
    싣지 않으면 예전과 같습니다(옛 화면)."""
    pid = _analyzed(rig)
    aid = rig.sync(pid)["aid"]
    assert aid == rig.sess.images[pid].analysis
    rig.analyze(pid, client="w1", seq=2, settings={"fill": False})
    rig.finish()
    now = rig.sync(pid)["aid"]
    assert now != aid
    with pytest.raises(S.SessionError) as e:
        rig.sess.edit(pid, {"action": "exclude", "labels": [1], "base_version": 0, "client": "w1", "aid": aid})
    assert (e.value.status, e.value.code) == (409, "edit_stale")
    assert e.value.extra["state"]["sync"]["aid"] == now
    assert (e.value.message, e.value.advice) == S.TEXT["edit_stale"]
    out = rig.sess.edit(pid, {"action": "exclude", "labels": [1], "base_version": 0, "client": "w1", "aid": now})
    assert out["changed"] == ["exclusions"]
    out = rig.sess.edit(pid, {"action": "exclude", "labels": [2], "base_version": out["version"], "client": "w1"})
    assert out["changed"] == ["exclusions"]


def test_R7_seqs_의_받아들여지지_않은_요청은_cap_을_기다리지_않고_바로_정한다(rig):
    """R6-04: 화면은 cap 을 보내지 않습니다. 서버는 창마다 차례로 받으므로 내보내기가 닿을 때 누르기 전 요청은 이미 다 닿아 있고,
    seqs 의 번호가 받아들여지지 않았으면(거절·끊김) 기다리지 않고 지금 내용으로 정합니다(예전: cap 을 기다려, cap 을 잃으면 끝나지 않음)."""
    pid = _analyzed(rig)
    got = _grab(rig)
    out = _reserve(rig, key="k1", seqs={pid: 3}, cur=None)
    assert out["waiting"] == []
    assert rig.finish()["status"] == "done"                          # 바로 넣은 내보내기 작업(문을 엶)
    assert got == [[(pid, (), None, "disk", True)]]


def test_R7_보던_사진의_마지막_분석_요청이_거절됐으면_서버가_내보내기를_한_번_막는다(rig):
    """보던 사진(cur)에 이 화면이 보낸 마지막 분석 요청이 거절됐으면(오류 글이 뜨는 거절) 그 거절의 답이 누름 앞에 닿았든 뒤에 닿았든
    서버가 내보내기를 한 번 막습니다(export_chain, job_id 'rej:번호'). 화면이 그 글을 닫았거나 막힌 것을 받았으면(ok_job) 막지 않고,
    한 거절은 한 번만 막습니다. 뒤에 받아들여진 요청이 있으면 막지 않습니다."""
    pid = _analyzed(rig)
    got = _grab(rig)
    with pytest.raises(S.SessionError) as e:
        rig.sess.request_analysis(pid, {"base_version": 0, "client": "w1", "seq": 2, "settings": {"thin_kernel": "zz"}})
    assert e.value.code == "bad_thin_kernel"
    other = _reserve(rig, key="k0", client="w2", cur=pid)            # 다른 화면은 막지 않음
    assert (lambda v: (v["id"], v["status"]))(rig.finish()) == (other["job_id"], "done")
    ok = _reserve(rig, key="k1", cur=pid, ok_job="rej:2")             # 화면이 그 글을 닫음
    assert (lambda v: (v["id"], v["status"]))(rig.finish()) == (ok["job_id"], "done")
    out = _reserve(rig, key="k2", seqs={pid: 2}, cur=pid)
    view = rig.q.wait(out["job_id"], timeout=WAIT_S)
    assert view["status"] == "error" and view["error"]["code"] == "export_chain", view
    assert (view["error"]["image_id"], view["error"]["job_id"]) == (pid, "rej:2")
    again = _reserve(rig, key="k3", cur=pid)                          # 한 번만 막음
    assert (lambda v: (v["id"], v["status"]))(rig.finish()) == (again["job_id"], "done")
    with pytest.raises(S.SessionError):
        rig.sess.request_analysis(pid, {"base_version": 0, "client": "w1", "seq": 3, "settings": {"thin_kernel": "zz"}})
    rig.analyze(pid, client="w1", seq=4, settings={"fill": False})    # 뒤에 받아들여진 요청
    rig.finish()
    last = _reserve(rig, key="k4", cur=pid)
    assert (lambda v: (v["id"], v["status"]))(rig.finish()) == (last["job_id"], "done")
    assert len(got) == 4


def test_R7_떠난_뒤_글이_없는_거절과_뺐다가_다시_연_사진의_옛_거절로는_막지_않는다(rig):
    """[재수정 7차] 화면은 요청을 보낸 뒤 그 사진을 떠났으면 그 거절 글을 띄우지 않습니다(재수정 1차 func-6). 그 요청 번호 이하를 본문
    away 로 실으면 서버는 그 거절로 내보내기를 막지 않습니다(거절 답이 누름 앞에 닿았든 뒤에 닿았든 같게: 화면은 떠날 때 번호를 적음).
    away 보다 새 요청의 거절은 막습니다. 목록에서 뺐다가 다시 연 사진은 빼기 전 요청의 거절로 막지 않습니다(화면이 그 글을 넘기지 않음. R14).
    away 꼴이 맞지 않으면 400 bad_request."""
    pid = _analyzed(rig)
    _grab(rig)
    with pytest.raises(S.SessionError):
        rig.sess.request_analysis(pid, {"base_version": 0, "client": "w1", "seq": 2, "settings": {"thin_kernel": "zz"}})
    gone = _reserve(rig, key="k1", cur=pid, away=2)
    assert (lambda v: (v["id"], v["status"]))(rig.finish()) == (gone["job_id"], "done")
    with pytest.raises(S.SessionError):
        rig.sess.request_analysis(pid, {"base_version": 0, "client": "w1", "seq": 3, "settings": {"thin_kernel": "zz"}})
    out = _reserve(rig, key="k2", cur=pid, away=2)
    view = rig.q.wait(out["job_id"], timeout=WAIT_S)
    assert view["status"] == "error" and (view["error"]["code"], view["error"]["job_id"]) == ("export_chain", "rej:3"), view
    with pytest.raises(S.SessionError):
        rig.sess.request_analysis(pid, {"base_version": 0, "client": "w1", "seq": 4, "settings": {"thin_kernel": "zz"}})
    rig.sess.remove_image(pid)
    rig.sess.open_paths(paths=[rig.paths["가"]])
    back = _reserve(rig, key="k3", cur=pid)
    assert (lambda v: (v["id"], v["status"]))(rig.finish()) == (back["job_id"], "done")
    for bad in (-1, "2", True, 1.5):
        with pytest.raises(S.SessionError) as e:
            _reserve(rig, key="k4", cur=pid, away=bad)
        assert e.value.code == "bad_request"


def test_R7_보던_사진의_마지막_축척_요청이_거절됐으면_한_번_막고_오류마다_한_번씩만_막는다(rig):
    """[재수정 7차] 축척 요청의 거절(글이 뜨는 거절)도 보던 사진의 내보내기를 한 번 막습니다(job_id 'srej:번호'). 예전에는 화면이 그 축척을
    기다리던 예약만 그만둬, 거절 답이 누름 앞에 닿았는지에 따라 막거나 내보냈습니다(func-10). 그 뒤 받아들여진 축척이 있으면 막지 않습니다.
    서로 다른 두 오류(분석 요청 거절·축척 거절)는 각각 한 번씩만 막습니다: 막은 오류를 화면 하나·예약 하나가 아니라 모음으로 적으므로,
    본문 ok_job 이 어느 것이든 두 오류가 번갈아 막지 않습니다."""
    pid = _analyzed(rig)
    got = _grab(rig)
    with pytest.raises(S.SessionError):
        rig.sess.request_analysis(pid, {"base_version": 0, "client": "w1", "seq": 2, "settings": {"thin_kernel": "zz"}})
    with pytest.raises(S.SessionError) as e:
        rig.sess.set_scale(pid, {"method": "dpi", "dpi": -5, "base_version": 0, "client": "w1"})
    assert e.value.status == 400
    tokens = []
    for key, ok in (("k1", None), ("k2", "rej:2"), ("k3", None)):
        out = _reserve(rig, key=key, cur=pid, ok_job=ok if ok else (tokens[-1] if tokens else None))
        view = rig.finish() if out["job_id"] in rig.q.gates else rig.q.wait(out["job_id"], timeout=WAIT_S)
        assert view["id"] == out["job_id"], view
        if view["status"] == "error":
            assert view["error"]["code"] == "export_chain", view
            tokens.append(view["error"]["job_id"])
        else:
            tokens.append("done")
    assert tokens[0] == "rej:2" and tokens[1].startswith("srej:") and tokens[2] == "done", tokens
    for key, ok in (("k4", "rej:2"), ("k5", tokens[1]), ("k6", None)):                  # 어느 ok 로도 다시 막지 않음
        out = _reserve(rig, key=key, cur=pid, ok_job=ok)
        assert (lambda v: (v["id"], v["status"]))(rig.finish()) == (out["job_id"], "done")
    with pytest.raises(S.SessionError):
        rig.sess.set_scale(pid, {"method": "dpi", "dpi": -5, "base_version": 0, "client": "w1"})
    rig.scale(pid, method="dpi", dpi=300, client="w1")               # 뒤에 받아들여진 축척
    rig.finish()
    out = _reserve(rig, key="k7", cur=pid)
    assert (lambda v: (v["id"], v["status"]))(rig.finish()) == (out["job_id"], "done")
    other = _reserve(rig, key="k8", client="w2", cur=pid)            # 다른 화면은 막지 않음
    assert (lambda v: (v["id"], v["status"]))(rig.finish()) == (other["job_id"], "done")
    assert len(got) == 6


# ---------------------------------------------------------------------------
# 재수정 7차(짝 시험 '+prompt' 가 찾은 것): 받아들인 요청이 실어 간 변경을 다시 얹지 않음(session._drop_resent, PLAN 24.8 의 67)
# 화면은 앞 답을 기다리지 않고 보내므로, 받지 않은 변경으로 남은 옛 값을 다음 요청이 다시 싣습니다. 서버가 그것을 다시 얹으면 그 사이
# 다른 창의 바꿈·되돌리기·작업 오류를 덮어써, 답이 화면에 닿은 차례에 따라 끝이 갈렸습니다(탐색기 CF 8 시나리오)
# ---------------------------------------------------------------------------

def test_R7_받아들인_요청이_실어_간_변경은_다시_얹지_않아_다른_창의_뒤_바꿈이_남는다(rig):
    pid = _analyzed(rig)
    rig.analyze(pid, client="w1", seq=3, settings={"fill": False}, marks={"s:fill": 2})
    assert rig.finish()["status"] == "done"
    rig.analyze(pid, client="w2", seq=1, settings={"fill": True})                # 다른 창이 뒤에 바꿈
    assert rig.finish()["status"] == "done"
    # w1 은 다른 창의 바꿈과 자기 요청의 적용을 아직 모른 채, 옛 fill(번호 2)과 새 exclude_edges(번호 4)를 함께 실음
    rig.analyze(pid, client="w1", seq=5, settings={"fill": False, "exclude_edges": False}, marks={"s:fill": 2, "s:exclude_edges": 4})
    assert rig.finish()["status"] == "done"
    given = rig.info(pid)["settings"]["given"]
    assert given["fill"] is True and given["exclude_edges"] is False
    # 다시 고른 값(번호가 seen 보다 큼)은 얹음
    rig.analyze(pid, client="w1", seq=7, settings={"fill": False}, marks={"s:fill": 6})
    assert rig.finish()["status"] == "done"
    assert rig.info(pid)["settings"]["given"]["fill"] is False
    # marks 가 없으면(옛 화면·시험 도구) 예전처럼 실은 것을 다 얹음
    rig.analyze(pid, client="w2", seq=2, settings={"fill": True})
    rig.finish()
    rig.analyze(pid, client="w1", seq=9, settings={"fill": False})
    rig.finish()
    assert rig.info(pid)["settings"]["given"]["fill"] is False


def test_R7_되돌리기가_되돌린_변경과_방법을_옛_값으로_다시_얹지_않는다(rig):
    pid = _analyzed(rig)
    rig.analyze(pid, client="w1", seq=3, method="triangle", marks={"method": 2})
    assert rig.finish()["status"] == "done"
    v = rig.info(pid)["version"]
    rig.sess.undo(pid, v, client="w1")                                             # 그 분석을 되돌림 → otsu
    assert rig.info(pid)["settings"]["method"] == "otsu"
    rig.analyze(pid, client="w1", seq=5, method="triangle", settings={"fill": False}, marks={"method": 2, "s:fill": 4})
    assert rig.finish()["status"] == "done"
    info = rig.info(pid)
    assert info["settings"]["method"] == "otsu" and info["settings"]["given"]["fill"] is False


def test_R7_분석한_사진의_작업_오류로_버려진_변경은_옛_번호로_다시_실어도_얹지_않는다(rig):
    pid = _analyzed(rig)
    rig.analyze(pid, client="w1", seq=3, settings={"fill": False}, marks={"s:fill": 2})
    assert rig.finish_broken(pid)["status"] == "error"
    sy = rig.sync(pid)
    assert sy["fails"][-1]["lost"] == {"w1": 3} and sy["fails"][-1]["analyzed"] is True
    # 화면이 그 오류를 받기 전에 보낸 요청(옛 fill 을 다시 실음): 화면은 오류를 받으면 fill 을 되돌리고 글을 띄우므로 서버도 얹지 않음
    rig.analyze(pid, client="w1", seq=5, settings={"fill": False, "exclude_edges": False}, marks={"s:fill": 2, "s:exclude_edges": 4})
    pend = rig.sync(pid)["pending"]
    assert "fill" not in pend["settings"]["given"] and pend["settings"]["given"]["exclude_edges"] is False
    assert rig.finish()["status"] == "done"
    assert "fill" not in rig.info(pid)["settings"]["given"]


def test_R7_분석_전_사진의_작업_오류로_버려진_변경은_다음에_받아들이는_요청이_다시_실으면_얹는다(rig):
    pid = rig.ready()
    rig.analyze(pid, client="w1", seq=2, settings={"fill": False}, marks={"s:fill": 1})
    assert rig.finish_broken(pid)["status"] == "error"
    assert rig.sync(pid)["fails"][-1]["analyzed"] is False
    # 분석 전 사진: 화면은 버려진 변경을 남겨 다음 [분석]에 다시 실음(오류를 받기 전이든 뒤든) → 얹음
    rig.analyze(pid, client="w1", seq=4, settings={"fill": False}, marks={"s:fill": 1})
    assert rig.sync(pid)["pending"]["settings"]["given"]["fill"] is False
    assert rig.finish()["status"] == "done"
    # 다시 얹은 뒤로는 옛 번호를 다시 실어도 얹지 않음(다른 창의 뒤 바꿈이 남음)
    rig.analyze(pid, client="w2", seq=1, settings={"fill": True})
    rig.finish()
    rig.analyze(pid, client="w1", seq=6, settings={"fill": False}, marks={"s:fill": 1})
    rig.finish()
    assert rig.info(pid)["settings"]["given"]["fill"] is True


def test_R7_거절된_요청이_실은_변경은_예전처럼_다음_요청이_다시_실으면_얹는다(rig):
    """거절(400 등)은 seen 을 올리지 않으므로, 거절된 요청이 실은 변경은 다음 요청이 다시 실으면 얹습니다(화면의 F13·D3 규칙과 같음)."""
    pid = _analyzed(rig)
    rejected(lambda: rig.analyze(pid, client="w1", seq=3, method="manual", settings={"fill": False},
                                 marks={"method": 2, "s:fill": 2}), "bad_manual_value")
    rig.analyze(pid, client="w1", seq=5, method="manual", value=90, settings={"fill": False},
                marks={"method": 2, "s:fill": 2, "value": 4})
    assert rig.finish()["status"] == "done"
    info = rig.info(pid)
    assert info["settings"]["method"] == "manual" and info["settings"]["value"] == 90 and info["settings"]["given"]["fill"] is False
