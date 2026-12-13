"""서버 모형(server_rules.js)이 진짜 서버 규칙과 같은지 보는 차등 시험의 앞쪽 절반.

이 저장소의 진짜 Session·JobQueue 를 한 걸음씩 돌려(작업마다 문을 달아 끝나는 때를 정함) 씨앗으로 고른 아무 요청 순서와
걸음마다의 관찰값을 JSON 으로 적습니다. 뒤쪽 절반(diff_check.js)이 같은 순서를 server_rules.js 에 넣어 견줍니다.
앱 서버·브라우저는 띄우지 않습니다. 사진은 work 폴더 안에 만들고, 사용자의 파일은 건드리지 않습니다.

쓰는 법:  python tools/sync_model/diff_trace.py <work 폴더> [--runs 200] [--steps 30] [--seed 1]
          → <work 폴더>/trace.json 을 쓰고, node tools/sync_model/diff_check.js <work 폴더>/trace.json 으로 견줍니다.
시험(tests/unit/test_app_sync_server_model.py)은 make_traces 를 바로 부릅니다.

사건(걸음 하나에 하나): 분석 요청(analyze), 축척 바꾸기(scale), 작업 끝남(finish: 끝남 또는 오류. 오류는 그 사이 원본 파일을
바꿔서 냄: 'source_changed' 또는 'unreadable'), 되돌리기(undo), 다시 하기(redo), 물체 빼기·되살리기(edit), 목록에서 빼기(remove),
다시 열기(open), 사진 고르기(select = 읽기), 다시 읽기(reload. 절반은 그 앞에 파일 내용을 바꿈), 사진 읽기 실패(broken. D8:
파일을 망가뜨린 채 읽고 되돌려 놓음), 같은 폴더에 축척 적용(folder. D8).
분석·축척 요청 본문에는 순서와 무관한 설정 맞추기의 선택 값을 섞습니다(PHASE4_PLAN 24장): client·seq(옛 번호·같은 번호·꼴이
틀린 값 포함), opened(지금 열기·앞 열기·꼴이 틀린 값. 사용자 결정 D5). 선택 값을 싣지 않은 요청(옛 화면)도 섞습니다.
순서의 절반은 화면 이름 한도를 3, 오류 기록 한도를 1 로 줄여(session.SYNC_NAMES_KEEP·SYNC_FAILS_KEEP) 지우는 길도 지나게
합니다(그 순서가 끝나면 되돌려 놓음).

관찰값(걸음마다): 답(상태·오류 이름·state 유무, 작업 번호, 판 번호 등), 사진마다 판 번호·바쁨·기다리는 작업·설정·축척·분석 여부·
loaded·목록 상태·읽기 오류 이름, sync(rev, opened, pending, applied, seen, fails, done), 작업마다의 상태, 목록 rev, 사진 요약의
rev·상태가 사진 정보와 같은지. rev·opened 는 진짜 값을 그대로 적고, 견주는 쪽(diff_check.js)이 차례로 바꿔 견줍니다.
"""

import argparse
import collections
import json
import os
import random
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

from plantimg import api  # noqa: E402
from plantimg.app import session as S  # noqa: E402
from plantimg.app.jobs import JobQueue  # noqa: E402

IDS = ("p1", "p2", "p3")                 # p1·p2 는 같은 폴더, p3 은 다른 폴더
FILES = (("가", "a.png"), ("가", "b.png"), ("나", "c.png"))
CLIENTS = ("w1", "w2", "w3", "w4", "w5")
KINDS = ("analyze", "scale", "finish", "undo", "redo", "edit", "remove", "open", "select", "reload", "broken", "folder")
WEIGHTS = (26, 14, 30, 6, 5, 4, 4, 5, 6, 7, 3, 7)
BAD_SEQ = (-1, True, 1.5, "3")
BAD_CLIENT = ("", "x" * 65, 7)
BAD_OPENED = (True, -1, 1.5, "1", 10 ** 9)


class GatedQueue(JobQueue):
    """진짜 JobQueue 그대로이고, 작업마다 문을 하나 달아 열어 줄 때까지 시작하지 않게 합니다(끝나는 차례를 시험이 정함)."""

    def __init__(self):
        self.gates = collections.OrderedDict()
        super().__init__(keep=100000)

    def submit(self, kind, work, image_id=None, steps=3):
        gate = threading.Event()

        def gated(report):
            gate.wait()
            return work(report)

        job_id = super().submit(kind, gated, image_id=image_id, steps=steps)
        self.gates[job_id] = gate
        return job_id

    def finish_next(self):
        job_id, gate = self.gates.popitem(last=False)
        gate.set()
        return self.wait(job_id, timeout=120)


def make_image(path, seed):
    """흰 바탕에 타원 셋(160×200). 씨앗마다 잡음이 달라 파일 내용이 다릅니다."""
    rng = np.random.default_rng(seed)
    img = np.full((160, 200, 3), 245, np.uint8)
    yy, xx = np.mgrid[0:160, 0:200]
    for cx, cy in ((50, 50), (130, 60), (90, 115)):
        img[((xx - cx) / 22.0) ** 2 + ((yy - cy) / 11.0) ** 2 <= 1.0] = (60, 90, 120)
    img = np.clip(img.astype(int) + rng.integers(-3, 4, img.shape), 0, 255).astype(np.uint8)
    api.write_image(path, img)


def scale_token(scale):
    """축척 dict → 모형의 글자. 계측 값(방법·dpi)과, 같은 폴더에서 가져온 것이면 '@f'."""
    base = "none" if scale.get("method") == "none" else "%s:%s" % (scale.get("method"), float(scale.get("dpi")))
    return base + ("@f" if scale.get("applied_from") else "")


def settings_tokens(view):
    given = view["given"]
    return {"method": view["method"], "value": view["value"],
            "k": given.get("thin_kernel", "k0"), "t": given.get("thin_iterations", "t0")}


def error_view(error):
    if not error:
        return None
    out = {"code": error.get("code")}
    if "image_ids" in error:
        out["image_ids"] = list(error["image_ids"])
    return out


class Run:
    """순서 하나: 진짜 Session 과 관찰값 기록."""

    def __init__(self, rng, paths, keep_small):
        self.rng = rng
        self.paths = paths
        self.keep_small = keep_small
        self.q = GatedQueue()
        self.sess = S.Session(results_dir=os.path.join(os.path.dirname(os.path.dirname(paths[0])), "results"),
                              jobs=self.q, memory_probe=lambda: None)
        self.sess.open_paths(paths=list(paths))
        names = [self.sess.images[iid].name for iid in IDS]
        assert names == [name for _, name in FILES], names
        for iid in IDS:
            self.sess.request_load(iid)
            self.q.finish_next()
        self.objs = {iid: self.sess.images[iid] for iid in IDS}   # 빼도 같은 ImageState(다시 열면 되살아남)
        self.jobs = []                                           # 분석 작업 번호(넣은 차례)
        self.seq = {c: 0 for c in CLIENTS}
        self.opened = {iid: [self.objs[iid].opened] for iid in IDS}   # 사진마다 열기 번호의 차례
        self.tick = 0

    # -- 관찰 ----------------------------------------------------------------

    def job_index(self, job_id):
        return self.jobs.index(job_id) if job_id in self.jobs else None

    def snapshot(self):
        sess = self.sess
        st = sess.state()
        briefs = {b["id"]: b for b in st["images"]}
        images = {}
        brief_ok = True
        for iid in IDS:
            obj = self.objs[iid]
            if obj.opened != self.opened[iid][-1]:
                self.opened[iid].append(obj.opened)
            if iid not in sess.images:
                images[iid] = {"removed": True, "rev": obj.rev, "opened": obj.opened}
                brief_ok = brief_ok and iid not in briefs
                continue
            info = sess.info(iid)
            sy = info["sync"]
            brief = briefs.get(iid)
            brief_ok = brief_ok and brief is not None and brief["rev"] == sy["rev"] and brief["status"] == info["status"]
            pend = sy["pending"]
            if pend is not None:
                pend = dict(settings_tokens(pend["settings"]), job=self.job_index(pend["job_id"]), kind=pend["kind"],
                            scale=scale_token(pend["scale"]), scale_changed=pend["scale_changed"],
                            warnings=len(pend["warnings"]), acks=pend["acks"], since=pend["since"], by=pend["by"])
            fails = [{"job": self.job_index(f["job_id"]), "rev": f["rev"], "error": error_view(f["error"]),
                      "lost": f["lost"], "by": f["by"], "since": f["since"], "analyzed": f["analyzed"]}
                     for f in sy["fails"]]
            done = sy["done"]
            if done is not None:
                done = {"job": self.job_index(done["job_id"]), "rev": done["rev"], "since": done["since"],
                        "by": done["by"]}
            images[iid] = dict(settings_tokens(info["settings"]), version=info["version"], busy=info["busy"],
                               pending=self.job_index(info["pending_job"]) if info["pending_job"] else None,
                               scale=scale_token(info["scale"]), analyzed=info["analyzed"], loaded=info["loaded"],
                               status=info["status"], error=(info["error"] or {}).get("code"),
                               undo=info["history"]["can_undo"], redo=info["history"]["can_redo"],
                               sync={"rev": sy["rev"], "opened": sy["opened"], "pending": pend,
                                     "applied": sy["applied"], "seen": sy["seen"], "fails": fails, "done": done})
        jobs = []
        for j in self.jobs:
            view = sess.jobs.get(j)
            state = "queued" if view["status"] in ("queued", "running") else view["status"]
            jobs.append(state + (":" + view["error"]["code"] if state == "error" else ""))
        return {"images": images, "jobs": jobs, "list_rev": st["rev"], "brief_ok": brief_ok}

    # -- 요청 본문 -------------------------------------------------------------

    def version(self, iid):
        return self.objs[iid].version - (1 if self.rng.random() < 0.1 else 0)

    def sync_fields(self, op, body, analysis):
        """선택 값 client·seq·opened 를 섞습니다. opened 는 본문에 진짜 값을 넣고, op 에는 '몇 번째 열기'로 적습니다."""
        rng = self.rng
        if rng.random() >= 0.25:
            c = rng.choice(CLIENTS)
            seen = self.objs[op["id"]].sync_seen
            r = rng.random()
            if analysis and seen and r < 0.2:
                c = rng.choice(sorted(seen))                         # 이 사진에 보낸 적이 있는 화면
            body["client"] = c
            if analysis:
                if seen.get(c, 0) > 0 and r < 0.2:
                    n = max(0, seen[c] - rng.choice((0, 1, 2)))      # 같은 화면의 옛 요청이 늦게 닿음(같은 번호는 받음)
                elif r < 0.25:
                    n = self.seq[c]
                else:
                    self.seq[c] += 1
                    n = self.seq[c]
                body["seq"] = n
                if rng.random() < 0.05:
                    body["seq"] = rng.choice(BAD_SEQ)
            if rng.random() < 0.03:
                body["client"] = rng.choice(BAD_CLIENT)
        r = rng.random()
        hist = self.opened[op["id"]]
        if r < 0.45:
            return
        if r < 0.8:
            op["opened"] = {"gen": len(hist) - 1}
        elif r < 0.93 and len(hist) > 1:
            op["opened"] = {"gen": rng.randrange(len(hist) - 1)}
        else:
            op["opened"] = {"raw": rng.choice(BAD_OPENED)}
        ref = op["opened"]
        body["opened"] = hist[ref["gen"]] if "gen" in ref else ref["raw"]

    def line_client(self, op):
        """[재수정 5차 P1] 줄 명령·읽기·같은 폴더 적용에 화면 이름을 섞습니다(60 %, 가끔 꼴이 맞지 않는 이름). 없으면 None."""
        rng = self.rng
        if rng.random() >= 0.6:
            return None
        c = rng.choice(CLIENTS) if rng.random() >= 0.03 else rng.choice(BAD_CLIENT)
        op["client"] = c
        return c

    # -- 걸음 ----------------------------------------------------------------

    def step(self):
        """걸음 하나. 고른 사건을 지금 할 수 없으면(예: 끝낼 작업이 없음) None."""
        rng, sess, q = self.rng, self.sess, self.q
        kind = rng.choices(KINDS, WEIGHTS)[0]
        iid = rng.choice(("p1", "p1", "p2", "p2", "p3") if kind != "folder" else ("p1", "p1", "p2", "p2", "p3", "p1", "p2"))
        op = {"op": kind, "id": iid}
        try:
            if kind == "analyze":
                body = {"base_version": self.version(iid)}
                r = rng.random()
                if r < 0.25:
                    body["method"] = "manual"
                elif r < 0.45:
                    body["method"] = rng.choice(("otsu", "triangle"))
                if rng.random() < 0.3:
                    body["value"] = rng.choice((90, 120))
                st = {}
                if rng.random() < 0.5:
                    st["thin_kernel"] = rng.choice(("disk", "rect"))
                if rng.random() < 0.4:
                    st["thin_iterations"] = rng.choice((0, 1, 2))
                if st:
                    body["settings"] = st
                if rng.random() < 0.1:
                    body["reset_settings"] = True
                self.sync_fields(op, body, True)
                op["body"] = {k: v for k, v in body.items() if k != "opened"}
                res = sess.request_analysis(iid, dict(body))
                self.jobs.append(res["job_id"])
                obs = {"status": 202, "job": len(self.jobs) - 1, "version": res["version"],
                       "warnings": len(res["warnings"])}
            elif kind == "scale":
                body = {"base_version": self.version(iid)}
                now = self.objs[iid].scale
                # 지금과 계측 값이 같은 축척(기다리는 분석이 있으면 '분석' 작업이 됨. 같은 폴더에서 가져온 축척이면 더 자주:
                # 출처만 다른 축척이 기다리는 요청에 들어가 scale_changed 가 참이 되는 길)
                if rng.random() < (0.6 if now.get("applied_from") else 0.3):
                    body.update({"method": "none"} if now["method"] == "none" else {"method": "dpi", "dpi": now["dpi"]})
                else:
                    body.update(rng.choice(({"method": "dpi", "dpi": 300}, {"method": "dpi", "dpi": 600},
                                            {"method": "none"})))
                self.sync_fields(op, body, False)
                op["body"] = {k: v for k, v in body.items() if k != "opened"}
                op["token"] = scale_token(S.build_scale(body, self.objs[iid].file_info))
                res = sess.set_scale(iid, dict(body))
                if res["job_id"]:
                    self.jobs.append(res["job_id"])
                obs = {"status": 200, "job": len(self.jobs) - 1 if res["job_id"] else None, "version": res["version"],
                       "scale": scale_token(res["scale"])}
            elif kind == "finish":
                if not q.gates:
                    return None
                head = next(iter(q.gates))
                view = sess.jobs.get(head)
                img = sess.images.get(view["image_id"])
                mine = bool(img and img.pending and img.pending["job_id"] == head)
                fail = mine and rng.random() < 0.35
                op["outcome"] = "error" if fail else "done"
                orig = None
                if fail:
                    with open(img.path, "rb") as f:
                        orig = f.read()
                    with open(img.path, "wb") as f:
                        # 뒤에 글을 붙이면 읽을 수는 있으나 내용이 바뀜(source_changed), 통째로 바꾸면 읽지 못함
                        f.write(orig + b"\nchanged" if rng.random() < 0.5 else b"not an image")
                try:
                    done = q.finish_next()
                finally:
                    if orig is not None:
                        with open(img.path, "wb") as f:
                            f.write(orig)
                code = (done.get("error") or {}).get("code")
                if code is not None:
                    op["code"] = code
                obs = {"job": self.jobs.index(head), "state": done["status"], "code": code}
            elif kind in ("undo", "redo"):
                base = self.version(iid)
                op["base_version"] = base
                client = self.line_client(op)
                res = (sess.undo if kind == "undo" else sess.redo)(iid, base, client=client)
                obs = {"status": 200, "version": res["version"]}
            elif kind == "edit":
                img = sess.images.get(iid)
                action, labels = "exclude", [1]
                if img is not None and img.analysis is not None:
                    rows = img.archives[img.analysis]["result"]["rows"]
                    if not rows:
                        return None
                    lab = int(rows[0]["Label"])
                    action = "include" if lab in img.user_excluded else "exclude"
                    labels = [lab]
                base = self.version(iid)
                op["base_version"] = base
                body = {"action": action, "labels": labels, "base_version": base}
                client = self.line_client(op)
                if client is not None:
                    body["client"] = client
                if img is not None and img.analysis is not None and rng.random() < 0.3:
                    # [재수정 7차] 누를 때 보던 분석 보관본 번호(aid). 반은 지금 것, 반은 옛것(409 edit_stale)
                    stale = rng.random() < 0.5
                    op["aid"] = "stale" if stale else "cur"
                    body["aid"] = ("old-" + img.analysis) if stale else img.analysis
                res = sess.edit(iid, body)
                obs = {"status": 200, "version": res["version"], "changed": bool(res["changed"])}
            elif kind in ("select", "reload", "broken"):
                img = sess.images.get(iid)
                reload = kind == "reload" or (kind == "broken" and sess.current_id == iid)
                busy = bool(img and img.pending)
                if q.gates and not (reload and busy) and img is not None:
                    return None          # 읽기 작업은 줄의 맨 뒤에 서므로 줄이 비었을 때만 봅니다(모형은 받는 때 한 번에 끝냄)
                if kind == "broken" and (img is None or busy):
                    return None
                touched = bool(kind == "reload" and img is not None and not busy and rng.random() < 0.5)
                op["touched"] = touched
                op["reload"] = reload
                orig = None
                if touched:
                    self.tick += 1
                    make_image(img.path, 1000 + self.tick)          # 파일 내용이 바뀜(그대로 둠)
                if kind == "broken":
                    with open(img.path, "rb") as f:
                        orig = f.read()
                    with open(img.path, "wb") as f:
                        f.write(b"not an image")
                try:
                    sess.request_load(iid, reload=reload, client=self.line_client(op))
                    done = q.finish_next()
                finally:
                    if orig is not None:
                        with open(img.path, "wb") as f:
                            f.write(orig)
                obs = {"status": 200, "notice": bool((done.get("result") or {}).get("notice")), "state": done["status"],
                       "code": (done.get("error") or {}).get("code")}
            elif kind == "remove":
                sess.remove_image(iid)
                obs = {"status": 200}
            elif kind == "open":
                if iid in sess.images:
                    return None
                res = sess.open_paths(paths=[self.paths[IDS.index(iid)]])
                obs = {"status": 200, "restored": res.get("restored") == [iid]}
            elif kind == "folder":
                base = self.version(iid)
                op["base_version"] = base
                res = sess.apply_scale_to_folder(iid, base, client=self.line_client(op))
                obs = {"status": 200, "applied": res["applied"], "needs": res["needs_reanalysis"],
                       "skipped": len(res["skipped"])}
        except S.SessionError as e:
            obs = {"status": e.status, "code": e.code, "has_state": "state" in e.extra}
        op["obs"] = obs
        op["after"] = self.snapshot()
        return op

    def close(self):
        while self.q.gates:            # 남은 작업을 끝내고 닫습니다
            self.q.finish_next()
        self.sess.close()


def make_traces(workdir, runs=200, steps=30, seed=1):
    """순서 runs 개(각 걸음 steps 개)를 돌려 {'seed', 'runs': [...]} 를 돌려줍니다. 사진·결과 폴더는 workdir 안에 만듭니다."""
    rng = random.Random(seed)
    keep = (S.SYNC_NAMES_KEEP, S.SYNC_FAILS_KEEP)
    out = []
    try:
        for i in range(runs):
            base = os.path.join(workdir, "run%03d" % i)
            paths = []
            for n, (folder, name) in enumerate(FILES):
                os.makedirs(os.path.join(base, folder), exist_ok=True)
                path = os.path.join(base, folder, name)
                make_image(path, n + 1)
                paths.append(path)
            keep_small = i % 2 == 1
            S.SYNC_NAMES_KEEP, S.SYNC_FAILS_KEEP = (3, 1) if keep_small else keep
            run = Run(rng, paths, keep_small)
            trace = {"names_keep": S.SYNC_NAMES_KEEP, "fails_keep": S.SYNC_FAILS_KEEP,
                     "current": run.sess.current_id, "start": run.snapshot(), "ops": []}
            try:
                while len(trace["ops"]) < steps:
                    op = run.step()
                    if op is not None:
                        trace["ops"].append(op)
            finally:
                run.close()
            out.append(trace)
    finally:
        S.SYNC_NAMES_KEEP, S.SYNC_FAILS_KEEP = keep
    return {"seed": seed, "steps": steps, "runs": out}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("workdir")
    ap.add_argument("--runs", type=int, default=200)
    ap.add_argument("--steps", type=int, default=30)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args(argv)
    os.makedirs(args.workdir, exist_ok=True)
    data = make_traces(args.workdir, args.runs, args.steps, args.seed)
    path = os.path.join(args.workdir, "trace.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    print("순서 %d개, 걸음 %d개를 %s 에 적었습니다" % (len(data["runs"]), sum(len(r["ops"]) for r in data["runs"]), path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
