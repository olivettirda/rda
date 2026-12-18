"""설정 맞추기 규칙(plantimg/app/static/sync.js)의 표 시험(PHASE4_PLAN 24장, 순서와 무관한 설정 맞추기 4장 규칙 R1~R17).

sync.js 는 DOM·fetch·타이머를 쓰지 않는 순수 함수 묶음이라 node 로 그대로 불러 사건을 넣고 돌려받은 명령과 읽기 함수의 값을 봅니다.
사진 상태(사진 정보 + sync)는 진짜 서버의 꼴(session.py 의 _info·_sync_view)로 손으로 적은 것이고, 흐름이 긴 경우는 서버 모형
(tools/sync_model/server_rules.js)과 걸음 도구(tools/sync_model/probes/drive.js)로 만듭니다.

옛 화면 장치(sentGen·trackAnalysis·settleSuperseded 등)를 떼어 돌리던 시험(tests/unit/test_app_sg_ui.py)의 경우 이름을 그대로 써서
같은 뜻이 새 규칙에 남았는지 한눈에 보이게 했습니다(sent·unsent·waiting·neverDone·pending·…, sentNewFirst·notAnswered·…,
none·sent·unsent·changedAfter·cleared).
node 가 없으면 건너뜁니다. 환경 변수 PLANTIMG_REQUIRE_BROWSER=1 을 주면 건너뛰지 않고 실패합니다.
"""

import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SYNC_PATH = os.path.join(ROOT, "plantimg", "app", "static", "sync.js")
DRIVE_PATH = os.path.join(ROOT, "tools", "sync_model", "probes", "drive.js")
NODE = shutil.which("node")
REQUIRE_BROWSER = "PLANTIMG_REQUIRE_BROWSER"


def _need_node():
    if NODE is None:
        if os.environ.get(REQUIRE_BROWSER) == "1":
            pytest.fail("node 가 없어 sync.js 를 돌릴 수 없습니다. %s=1 이므로 건너뛰지 않습니다." % REQUIRE_BROWSER)
        pytest.skip("node 가 없습니다.")


# 시험마다 앞에 붙는 도움 함수. 사진 상태는 진짜 서버의 꼴(id, status, version, loaded, settings{method, value, resolved},
# analyzed, sync{rev, opened, pending, applied, seen, fails, done})입니다. 이 화면의 이름은 w1 입니다.
PRELUDE = r"""
'use strict';
const S = require(process.env.SYNC_PATH);
const ME = 'w1';
const RECIPE = { default_method: 'otsu', defaults: { k: 'k0', t: 't0', x: 'x0' }, settings: { t: 't5' } };
const BASE = { method: 'otsu', value: null, resolved: { k: 'k0', t: 't0' } };
const clone = (x) => JSON.parse(JSON.stringify(x));
function snap(o) {
  o = o || {};
  const analyzed = o.analyzed !== false;
  return {
    id: o.id || 'p1', status: o.status || (analyzed ? 'analyzed' : 'ready'), version: o.version || 1, analyzed: analyzed,
    loaded: o.loaded === undefined ? true : o.loaded, settings: o.settings || clone(BASE),
    sync: { rev: o.rev || 1, opened: o.opened === undefined ? 1 : o.opened, pending: o.pending || null, applied: o.applied || {},
      seen: o.seen || {}, fails: o.fails || [], done: o.done || null, aid: o.aid === undefined ? null : o.aid },
  };
}
function info(o) { return Object.assign({ http: 200 }, snap(o)); }
function pending(o) {
  o = o || {};
  return Object.assign({ job_id: 'j1', kind: 'analysis', settings: clone(BASE), scale: { dpi: 300 }, scale_warnings: [], min_area: null,
    thin: null, scale_changed: false, warnings: [], acks: {}, since: 1, by: [] }, o);
}
function pick(list, c, kind) { return list.filter((x) => x.c === c && (kind === undefined || x.kind === kind || x.what === kind)); }
function only(list, c, kind) {
  const l = pick(list, c, kind);
  if (l.length !== 1) { throw new Error(c + '/' + kind + ' 명령이 ' + l.length + '개: ' + JSON.stringify(list)); }
  return l[0];
}
function reply(st, req, res) { return S.step(st, { t: 'reply', req: req, res: res }); }
function step(st, ev) { return S.step(st, ev); }
/** 화면 하나가 사진 p1 을 골라 다 읽고 그 사진 상태(o)를 받은 뒤 */
function open(o, id) {
  const st = S.create(ME, RECIPE);
  const load = only(step(st, { t: 'select', id: id || 'p1' }), 'http', 'load');
  const ask = only(reply(st, load, { http: 200, state: 'done' }), 'http', 'info');
  const out = reply(st, ask, info(Object.assign({ id: id || 'p1' }, o || {})));
  return { st: st, out: out };
}
/** 바꾸기(설정 한 칸). wait 면 숫자 칸(0.5초 기다림) */
function change(st, settings, wait) { return step(st, { t: 'change', change: { settings: settings }, wait: Boolean(wait), draft: null }); }
function kinds(list) { return list.map((x) => x.c + (x.kind ? ':' + x.kind : x.what ? ':' + x.what : '')); }
function ovOf(st, id) { const o = S.overlayOf(st, id || 'p1'); return o ? o.settings : null; }
const out = {};
"""


def run_js(tmp_path, body, extra_env=None):
    """PRELUDE + body 를 node 로 돌려 out 을 JSON 으로 받습니다."""
    _need_node()
    script = tmp_path / "case.js"
    script.write_text(PRELUDE + body + "\nconsole.log(JSON.stringify(out));\n", encoding="utf-8")
    env = dict(os.environ, SYNC_PATH=SYNC_PATH, DRIVE_PATH=DRIVE_PATH)
    env.update(extra_env or {})
    res = subprocess.run([NODE, str(script)], capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout.strip().splitlines()[-1])


def test_파일이_있고_node_문법이_맞으며_브라우저와_node_둘다_내보낸다(tmp_path):
    _need_node()
    res = subprocess.run([NODE, "--check", SYNC_PATH], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    text = open(SYNC_PATH, encoding="utf-8").read()
    assert "window.PlantimgSync = api" in text and "module.exports = api" in text
    # 규칙 파일은 DOM·네트워크·타이머·시계를 쓰지 않습니다(순수 함수. 탐색기가 같은 파일을 그대로 씀)
    for word in ("document.", "fetch(", "setTimeout(", "setInterval(", "Date.now(", "XMLHttpRequest", "localStorage"):
        assert word not in text, word
    got = run_js(tmp_path, "out.api = Object.keys(S).sort();")
    for name in ("create", "step", "shown", "running", "waiting", "viewReady", "body", "version", "pendingView", "overlayOf",
                 "errorOf", "unsent", "waitOf", "revOf", "loadedOf", "listTag", "exportAfterOf", "isManual"):
        assert name in got["api"], name


def test_R1_사진_상태는_rev_로만_판정한다(tmp_path):
    """R1: 옛 rev 의 장은 버림(명령 없음), 같은 rev 의 장은 규칙의 상태를 바꾸지 않고 더 나중에 물은 답만 보임(view. D6),
    더 새 rev 의 장은 받아들임. 어느 요청의 답으로 왔든(사진 정보, 409 의 state) 같은 판정입니다."""
    got = run_js(tmp_path, r"""
const a = open({ rev: 5 });
out.first = { cmds: kinds(a.out), rev: S.revOf(a.st, 'p1'), ready: S.viewReady(a.st) };
out.firstLoaded = pick(a.out, 'view').map((v) => v.loaded);
const st = a.st;
// 연결이 돌아와 사진 정보를 두 번 물음(물은 차례 1, 2)
const q1 = only(step(st, { t: 'online' }), 'http', 'info');
const q2 = only(step(st, { t: 'online' }), 'http', 'info');
out.older = kinds(reply(st, q1, info({ rev: 4, version: 9 })));                 // 옛 rev: 버림
out.olderKept = { rev: S.revOf(st, 'p1'), version: S.version(st, 'p1') };
const same2 = reply(st, q2, info({ rev: 5, status: 'stale' }));                 // 같은 rev, 더 나중에 물음: 보이기만
out.sameLater = { cmds: kinds(same2), status: only(same2, 'view').snap.status, kept: st.images.p1.snap.status };
const q3 = only(step(st, { t: 'online' }), 'http', 'info');
const q4 = only(step(st, { t: 'online' }), 'http', 'info');
reply(st, q4, info({ rev: 5 }));
out.sameEarlier = kinds(reply(st, q3, info({ rev: 5 })));                       // 같은 rev, 먼저 물은 답: 보이지 않음(D6)
const q5 = only(step(st, { t: 'online' }), 'http', 'info');
const newer = reply(st, q5, info({ rev: 7, version: 2 }));
out.newer = { cmds: kinds(newer), rev: S.revOf(st, 'p1'), version: S.version(st, 'p1') };
// 409 의 state 도 같은 판정(옛 rev 면 버림)
const c = change(st, { k: 'K1' });
const req = only(c, 'http', 'analyze');
const r409 = reply(st, req, { http: 409, error: { code: 'version_conflict' }, state: snap({ rev: 6, version: 5 }) });
out.conflictOld = { views: pick(r409, 'view').length, version: S.version(st, 'p1') };
""")
    # 읽은 뒤 물은 답의 loaded 를 믿음(R17). 재수정 3차 (ㄴ): 화면이 사진 정보의 필드를 직접 고치지 않게 loaded 는 view 에 실려 옴
    assert got["first"] == {"cmds": ["view"], "rev": 5, "ready": True} and got["firstLoaded"] == [True]
    assert got["older"] == [] and got["olderKept"] == {"rev": 5, "version": 1}
    assert got["sameLater"] == {"cmds": ["view"], "status": "stale", "kept": "analyzed"}
    assert got["sameEarlier"] == []
    assert got["newer"] == {"cmds": ["view"], "rev": 7, "version": 2}
    assert got["conflictOld"]["views"] == 0 and got["conflictOld"]["version"] == 2


def test_R4_적용된_번호까지만_지우고_분석_전_사진에서도_지운다(tmp_path):
    """R4: 사진 상태의 sync.applied[나] 이하 번호의 변경만 지웁니다(더 새 변경은 남김). 분석 전 사진에서도 같고, 서버에 적용되기
    전인 분석 전 사진의 변경([분석]을 누르기 전)은 남깁니다."""
    got = run_js(tmp_path, r"""
const a = open({ rev: 1 });
const st = a.st;
const r1 = only(change(st, { k: 'K1' }), 'http', 'analyze');       // 번호 2(바꿈 1, 요청 2)
const r2 = only(change(st, { t: 'T3' }), 'http', 'analyze');       // 번호 4
out.bodies = [r1.body.seq, r2.body.seq, r1.body.client, r2.body.settings];
reply(st, r1, { http: 202, job_id: 'j1', version: 1 });
const ask = pick(reply(st, r2, { http: 202, job_id: 'j1', version: 1 }), 'http', 'info')[0];
// 서버가 번호 2 까지만 적용함: K1 은 지우고 T3 은 남김
step(st, { t: 'snap', snap: snap({ rev: 2, applied: { w1: 2 }, settings: { method: 'otsu', value: null, resolved: { k: 'K1', t: 't0' } } }) });
out.partly = ovOf(st);
step(st, { t: 'snap', snap: snap({ rev: 3, applied: { w1: 4 }, settings: { method: 'otsu', value: null, resolved: { k: 'K1', t: 'T3' } } }) });
out.all = ovOf(st);
// 다른 화면의 번호는 보지 않음
const b = open({ rev: 1 });
only(change(b.st, { k: 'K9' }), 'http', 'analyze');
step(b.st, { t: 'snap', snap: snap({ rev: 2, applied: { w2: 99 } }) });
out.otherName = ovOf(b.st);
// 분석 전 사진: [분석] 전의 변경은 보내지 않고 남김(R16), 적용된 뒤에는 지움
const u = open({ rev: 1, analyzed: false });
out.unanalyzedChange = kinds(change(u.st, { k: 'K1' }));
step(u.st, { t: 'snap', snap: snap({ rev: 2, analyzed: false, applied: {} }) });
out.unanalyzedKept = ovOf(u.st);
const go = only(step(u.st, { t: 'analyze', draft: null }), 'http', 'analyze');
out.unanalyzedBody = go.body.settings;
reply(u.st, go, { http: 202, job_id: 'j1', version: 1 });
step(u.st, { t: 'snap', snap: snap({ rev: 3, analyzed: false, applied: { w1: go.body.seq }, pending: pending({ job_id: 'j1' }) }) });
out.unanalyzedApplied = ovOf(u.st);
""")
    assert got["bodies"] == [2, 4, "w1", {"k": "K1", "t": "T3"}]      # 본문은 ov 전부(R3)
    assert got["partly"] == {"t": "T3"}
    assert got["all"] is None
    assert got["otherName"] == {"k": "K9"}
    assert got["unanalyzedChange"] == []
    assert got["unanalyzedKept"] == {"k": "K1"}
    assert got["unanalyzedBody"] == {"k": "K1"}
    assert got["unanalyzedApplied"] is None


def test_R5_보이는_설정의_바탕과_바뀌는_중인_축척(tmp_path):
    """R5: 보이는 설정 = 서버의 설정(기다리는 요청이 있으면 그 요청의 설정) 위에 받지 않은 변경. [기본값 쓰기] 뒤의 바탕은
    recipe.defaults 위에 recipe.settings. 바뀌는 중인 축척(pendingView)은 기다리는 요청이 축척을 바꿀 때(scale_changed)만."""
    got = run_js(tmp_path, r"""
const busy = { method: 'manual', value: 120, resolved: { k: 'K7', t: 't0' } };
const a = open({ rev: 2, pending: pending({ settings: busy, scale_changed: false }) });
out.pendingBase = S.shown(a.st, 'p1');
out.noScaleView = S.pendingView(a.st, 'p1');
const b = open({ rev: 2, pending: pending({ kind: 'scale', scale: { dpi: 600 }, scale_changed: true, scale_warnings: [{ code: 'w' }] }) });
out.scaleView = S.pendingView(b.st, 'p1');
const c = open({ rev: 2 });
change(c.st, { t: 'T1' }, true);
out.overlayOnTop = S.shown(c.st, 'p1');
step(c.st, { t: 'change', change: { reset: true }, draft: null });
out.reset = S.shown(c.st, 'p1');
""")
    assert got["pendingBase"] == {"overlay": None, "method": "manual", "value": 120, "resolved": {"k": "K7", "t": "t0"}}
    assert got["noScaleView"] is None
    assert got["scaleView"] == {"scale": {"dpi": 600}, "warnings": [{"code": "w"}], "min_area": None, "thin": None}
    assert got["overlayOnTop"]["resolved"] == {"k": "k0", "t": "T1"} and got["overlayOnTop"]["overlay"] == {"settings": {"t": "T1"}}
    assert got["reset"]["method"] == "otsu" and got["reset"]["value"] is None
    assert got["reset"]["resolved"] == {"k": "k0", "t": "t5", "x": "x0"}


def test_R7_같은_작업은_한_번만_묻고_끝나면_사진_상태를_다시_받는다(tmp_path):
    """R7: 기다리는 요청의 작업은 한 번만 묻습니다(poll). 그 작업이 끝나면(done·error·superseded, 작업 보기 404 도) 사진 상태를
    다시 받습니다. 다른 작업의 끝은 무시합니다."""
    got = run_js(tmp_path, r"""
const a = open({ rev: 2, pending: pending({ job_id: 'j4' }) });
out.firstPoll = pick(a.out, 'poll').map((x) => x.job);
const st = a.st;
const q = only(step(st, { t: 'online' }), 'http', 'info');
out.samePoll = pick(reply(st, q, info({ rev: 3, pending: pending({ job_id: 'j4' }) })), 'poll').length;
out.otherJob = kinds(step(st, { t: 'jobEnd', id: 'p1', job: 'j9', view: { status: 'done' } }));
out.end = kinds(step(st, { t: 'jobEnd', id: 'p1', job: 'j4', view: { status: 'done' } }));
const b = open({ rev: 2, pending: pending({ job_id: 'j5' }) });
out.end404 = kinds(step(b.st, { t: 'jobEnd', id: 'p1', job: 'j5', view: { status: 404 } }));
const c = open({ rev: 2, pending: pending({ job_id: 'j6' }) });
const q2 = only(step(c.st, { t: 'online' }), 'http', 'info');
out.newJob = pick(reply(c.st, q2, info({ rev: 3, pending: pending({ job_id: 'j7' }) })), 'poll').map((x) => x.job);
""")
    assert got["firstPoll"] == ["j4"]
    assert got["samePoll"] == 0
    assert got["otherJob"] == []
    assert got["end"] == ["http:info"]
    assert got["end404"] == ["http:info"]
    assert got["newJob"] == ["j7"]


def test_R8_작업_오류는_내_것이거나_보던_것만_알리고_내_변경을_함께_되돌린다(tmp_path):
    """R8: sync.fails 의 오류는 내 요청이 실렸거나(lost[나] > 0 또는 by 에 나), 이 화면이 그 기다림을 봤거나(prev >= since) 줄곧 보고
    있던 사진(viewing)일 때만 알립니다. 알릴 때 note 에 작업 번호와 error 를 싣습니다. 버려진 내 변경(lost[나] 이하)은 그때 분석한
    사진이면 함께 되돌리고, 내 더 새 요청이 다시 실어 가는 중이면(covered) 되돌리지 않습니다. 분석 전 사진은 다음 [분석]에 다시 싣도록
    남깁니다.
    [재수정 7차] 분석한 사진에서 '다시 실어 감'은 사용자가 그 칸에 새 값을 쳐(번호 > 잃은 번호) 더 새 요청이 실었을 때만입니다. 서버는
    받아들인 요청이 실어 간 변경을 다시 얹지 않으므로(_drop_resent) 옛 값을 그대로 다시 실은 요청(T3 의 요청이 K1 을 함께 실음)은 덮지
    못합니다: 예전 'covered' 경우는 이제 되돌리고(resent), 같은 칸을 다시 고른 경우(rechosen)가 덮습니다."""
    got = run_js(tmp_path, r"""
const ERR = { code: 'engine_error', message: '분석하지 못했습니다.', advice: '다시 해 주십시오.' };
const fail = (o) => Object.assign({ job_id: 'j1', rev: 4, error: ERR, lost: {}, by: [], since: 3, analyzed: true }, o);
function note(list) { const n = pick(list, 'note', 'error'); return n.length ? { job: n[0].job, error: n[0].error, source: n[0].source } : null; }
// mine: 내 변경(번호 2)이 그 작업과 함께 버려짐 → 알림, 되돌림
let a = open({ rev: 2 });
let r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
reply(a.st, r, { http: 202, job_id: 'j1', version: 1 });
let c = step(a.st, { t: 'snap', snap: snap({ rev: 4, fails: [fail({ lost: { w1: r.body.seq }, by: ['w1'] })] }) });
out.mine = { note: note(c), ov: ovOf(a.st), err: S.errorOf(a.st, 'p1').job };
// mineBy: 내 축척 요청이 실렸던 작업(잃은 번호 없음) → 알림만
a = open({ rev: 2 });
c = step(a.st, { t: 'snap', snap: snap({ rev: 4, fails: [fail({ by: ['w1'], since: 9 })] }) });
out.mineBy = note(c) !== null;
// resent: 내 더 새 요청(T3)이 옛 K1 을 그대로 함께 실어 가는 중 → 서버가 다시 얹지 않으므로 덮지 못함: 알리고 K1 을 되돌림(재수정 7차)
a = open({ rev: 2 });
r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
reply(a.st, r, { http: 202, job_id: 'j1', version: 1 });
let r2 = only(change(a.st, { t: 'T3' }), 'http', 'analyze');              // 번호 4, 가는 중. K1 을 옛 번호로 실음
out.resentMarks = r2.body.marks;
c = step(a.st, { t: 'snap', snap: snap({ rev: 4, fails: [fail({ lost: { w1: r.body.seq }, by: ['w1'] })] }) });
out.covered = { note: note(c) !== null, ov: ovOf(a.st), covered: S.errorOf(a.st, 'p1').covered };
// rechosen: 오류를 받기 전에 사용자가 K1 을 다시 골라(새 번호) 더 새 요청이 실어 가는 중 → 덮음: 알리되 되돌리지 않음
a = open({ rev: 2 });
r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
reply(a.st, r, { http: 202, job_id: 'j1', version: 1 });
r2 = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
out.rechosenMarks = r2.body.marks;
c = step(a.st, { t: 'snap', snap: snap({ rev: 4, fails: [fail({ lost: { w1: r.body.seq }, by: ['w1'] })] }) });
out.rechosen = { note: note(c) !== null, ov: ovOf(a.st), covered: S.errorOf(a.st, 'p1').covered };
// notAnalyzed: 그 작업이 분석 전 사진의 것 → 알리되 변경은 남김
a = open({ rev: 2, analyzed: false });
change(a.st, { k: 'K1' });
r = only(step(a.st, { t: 'analyze', draft: null }), 'http', 'analyze');
reply(a.st, r, { http: 202, job_id: 'j1', version: 1 });
c = step(a.st, { t: 'snap', snap: snap({ rev: 4, analyzed: false, fails: [fail({ lost: { w1: r.body.seq }, by: ['w1'], analyzed: false })] }) });
out.notAnalyzed = { note: note(c) !== null, ov: ovOf(a.st) };
// watched: 남의 작업이지만 이 화면이 그 기다림을 봤음(prev 3 >= since 3)
a = open({ rev: 3, pending: pending({ job_id: 'j1', by: ['w2'], since: 3 }) });
c = step(a.st, { t: 'snap', snap: snap({ rev: 5, fails: [fail({ rev: 5, by: ['w2'], lost: { w2: 7 }, since: 3 })] }) });
out.watched = note(c) !== null;
// viewing: 기다림이 든 장은 못 봤지만 사용자가 그 사진을 줄곧 보고 있었음
a = open({ rev: 2 });
c = step(a.st, { t: 'snap', snap: snap({ rev: 5, fails: [fail({ rev: 5, by: ['w2'], since: 3 })] }) });
out.viewing = note(c) !== null;
// neither: 남의 작업이고, 보지 않던 사진(다른 사진을 보는 중)이고, 그 기다림을 본 적 없음 → 알리지 않음
a = open({ rev: 2 });
step(a.st, { t: 'select', id: 'p2' });
c = step(a.st, { t: 'snap', snap: snap({ rev: 5, fails: [fail({ rev: 5, by: ['w2'], since: 3 })] }) });
out.neither = { note: note(c), err: S.errorOf(a.st, 'p1') };
""")
    assert got["mine"] == {"note": {"job": "j1", "error": {"code": "engine_error", "message": "분석하지 못했습니다.",
                                                           "advice": "다시 해 주십시오."}, "source": "analyze"},
                           "ov": None, "err": "j1"}
    assert got["mineBy"] is True
    # [재수정 7차] 예전 기대: {"note": True, "ov": {"k": "K1", "t": "T3"}, "covered": True}(옛 값을 다시 실은 요청이 덮음)
    assert got["resentMarks"] == {"s:k": 1, "s:t": 3}
    assert got["covered"] == {"note": True, "ov": {"t": "T3"}, "covered": False}
    assert got["rechosenMarks"] == {"s:k": 3}
    assert got["rechosen"] == {"note": True, "ov": {"k": "K1"}, "covered": True}
    assert got["notAnalyzed"] == {"note": True, "ov": {"k": "K1"}}
    assert got["watched"] is True
    assert got["viewing"] is True
    assert got["neither"] == {"note": None, "err": None}


def test_R7_작업_오류로_버려진_내_변경은_low_보다_크고_lost_이하인_것만이다(tmp_path):
    """[재수정 7차, 고치는 중 찾은 것] 화면은 사진 상태를 건너뛰어 받을 수 있습니다: 앞 작업(j1, T1)의 끝남을 못 보고, 그 뒤 작업(j2, K2)의
    오류를 먼저 받음. 그 오류의 lost[나] 는 4 이지만 번호 1(T1)은 j1 이 이미 적용했습니다(그때의 applied 2 = sync.fails 의 low).
    버려진 것은 번호 2 초과 4 이하(K2)뿐이고, 사용자가 그 칸을 K3 으로 다시 골라 더 새 요청이 실어 가는 중이므로 덮입니다(covered).
    고치기 전에는 T1 까지 버려진 것으로 쳐 덮지 못했고, 그 요청이 적용된 뒤에도 오류 글이 남았습니다(c12-toggle2-number-error·
    r7-c5-number-toggle2-err 의 합류 어김: 장을 받는 차례에 따라 글이 남거나 지워짐). low 가 없는 옛 기록은 예전처럼 0 으로 봅니다."""
    got = run_js(tmp_path, r"""
const ERR = { code: 'engine_error' };
function run(low) {
  const a = open({ rev: 2 });
  const r1 = only(change(a.st, { t: 'T1' }), 'http', 'analyze');
  reply(a.st, r1, { http: 202, job_id: 'j1', version: 1 });
  const r2 = only(change(a.st, { k: 'K2' }), 'http', 'analyze');
  reply(a.st, r2, { http: 202, job_id: 'j2', version: 1 });
  const r3 = only(change(a.st, { k: 'K3' }), 'http', 'analyze');       // 가는 중
  const f = { job_id: 'j2', rev: 5, error: ERR, lost: { w1: r2.body.seq }, by: ['w1'], since: 4, analyzed: true };
  if (low !== undefined) { f.low = { w1: low }; }
  step(a.st, { t: 'snap', snap: snap({ rev: 5, applied: { w1: r1.body.seq }, seen: { w1: r2.body.seq }, fails: [f] }) });
  const e = S.errorOf(a.st, 'p1');
  const mid = { covered: e ? e.covered : null, ov: ovOf(a.st) };
  reply(a.st, r3, { http: 202, job_id: 'j3', version: 2 });
  step(a.st, { t: 'snap', snap: snap({ rev: 7, applied: { w1: r3.body.seq }, seen: { w1: r3.body.seq }, fails: [f],
    done: { job_id: 'j3', rev: 7, since: 6, by: ['w1'], n_rows: 3, notice: '' } }) });
  return { seqs: [r1.body.seq, r2.body.seq, r3.body.seq], marks: r3.body.marks, mid: mid, end: S.errorOf(a.st, 'p1') };
}
out.withLow = run(2);
out.noLow = run(undefined);
""")
    assert got["withLow"]["seqs"] == [2, 4, 6] and got["withLow"]["marks"] == {"s:t": 1, "s:k": 5}
    assert got["withLow"]["mid"] == {"covered": True, "ov": {"k": "K3"}}
    assert got["withLow"]["end"] is None                                    # K3 이 적용되면 덮였던 오류 글을 지움
    # low 가 없는 옛 기록: 번호 1(T1)까지 버려진 것으로 봐 덮지 못함(예전 그대로)
    assert got["noLow"]["mid"] == {"covered": False, "ov": {"k": "K3"}}
    assert got["noLow"]["end"] is not None


def test_R9_R15_오류_글을_지우는_경우와_지우지_않는_경우(tmp_path):
    """R9: 남의 작업의 오류 글은 뒤에 끝난 작업이 지웁니다. 내 오류 글은 잃은 변경을 다시 실은 내 요청이 적용됐을 때만 끝남이
    지웁니다. 끝남 알림(note done)에는 n_rows·notice 가 실리고 같은 작업은 한 번만 알립니다.
    R15: 사용자가 일으킨 분석([분석]·단추)은 글을 지웁니다. 0.5초 타이머의 보내기는 글이 보이던 때 사용자가 바꾼 칸을 실었을 때만
    지웁니다(글이 뜬 뒤에 사용자가 아무것도 하지 않았으면 지우지 않음)."""
    got = run_js(tmp_path, r"""
const ERR = { code: 'engine_error' };
const fail = (o) => Object.assign({ job_id: 'j1', rev: 4, error: ERR, lost: {}, by: [], since: 3, analyzed: true }, o);
const done = (o) => Object.assign({ job_id: 'j2', rev: 6, since: 5, by: [], n_rows: 12, notice: '' }, o);
const doneNote = (list) => pick(list, 'note', 'done').map((n) => ({ job: n.job, clearError: n.clearError, n_rows: n.n_rows, notice: n.notice }));
// otherCleared: 남의 작업 오류(본 것) → 뒤의 남의 끝남이 지움
let a = open({ rev: 3, pending: pending({ by: ['w2'], since: 3 }) });
step(a.st, { t: 'snap', snap: snap({ rev: 4, fails: [fail({ by: ['w2'] })] }) });
let c = step(a.st, { t: 'snap', snap: snap({ rev: 6, fails: [fail({ by: ['w2'] })], done: done({ by: ['w2'], notice: 'changed' }) }) });
out.otherCleared = { done: doneNote(c), err: S.errorOf(a.st, 'p1') };
// sameDoneOnce: 같은 끝남이 든 장을 또 받음(더 새 rev) → 알리지 않음
c = step(a.st, { t: 'snap', snap: snap({ rev: 7, done: done({ by: ['w2'] }) }) });
out.sameDoneOnce = doneNote(c);
// mineKept: 내 오류(잃은 변경을 아무도 다시 싣지 않음) → 남의 끝남이 지우지 않음
a = open({ rev: 2 });
let r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
reply(a.st, r, { http: 202, job_id: 'j1', version: 1 });
step(a.st, { t: 'snap', snap: snap({ rev: 4, fails: [fail({ lost: { w1: r.body.seq }, by: ['w1'] })] }) });
c = step(a.st, { t: 'snap', snap: snap({ rev: 6, done: done({ by: ['w2'] }) }) });
out.mineKept = { done: doneNote(c), err: S.errorOf(a.st, 'p1') !== null };
// mineCovered: 잃은 변경을 내 더 새 요청이 실어 갔고 그 요청이 적용된 뒤의 끝남 → 지움
// [재수정 7차] '다시 실음'은 사용자가 그 칸(K1)을 다시 골라 새 번호로 실었을 때입니다(예전에는 T3 의 요청이 옛 K1 을 함께 실은 것으로 셈)
a = open({ rev: 2 });
r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
reply(a.st, r, { http: 202, job_id: 'j1', version: 1 });
let r2 = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
step(a.st, { t: 'snap', snap: snap({ rev: 4, fails: [fail({ lost: { w1: r.body.seq }, by: ['w1'] })] }) });
reply(a.st, r2, { http: 202, job_id: 'j2', version: 1 });
c = step(a.st, { t: 'snap', snap: snap({ rev: 6, applied: { w1: r2.body.seq }, done: done({ by: ['w1'] }) }) });
out.mineCovered = { done: doneNote(c), err: S.errorOf(a.st, 'p1') };
// mineResent(재수정 7차): 더 새 요청(T3)이 옛 K1 을 그대로 함께 실음 → 서버가 다시 얹지 않으므로 덮지 못함 → 그 요청이 적용된 뒤의 끝남도
// 글을 지우지 않음(K1 은 오류를 받을 때 되돌림)
a = open({ rev: 2 });
r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
reply(a.st, r, { http: 202, job_id: 'j1', version: 1 });
r2 = only(change(a.st, { t: 'T3' }), 'http', 'analyze');
step(a.st, { t: 'snap', snap: snap({ rev: 4, fails: [fail({ lost: { w1: r.body.seq }, by: ['w1'] })] }) });
reply(a.st, r2, { http: 202, job_id: 'j2', version: 1 });
c = step(a.st, { t: 'snap', snap: snap({ rev: 6, applied: { w1: r2.body.seq }, done: done({ by: ['w1'] }) }) });
out.mineResent = { done: doneNote(c), err: S.errorOf(a.st, 'p1') !== null, ov: ovOf(a.st) };
// byUser: 오류 글이 보이는 동안 사용자가 단추를 누름 → 지움
a = open({ rev: 2 });
step(a.st, { t: 'snap', snap: snap({ rev: 4, fails: [fail({ by: ['w1'] })] }) });
c = change(a.st, { k: 'K5' });
out.byUser = { clear: pick(c, 'note', 'clear').filter((n) => n.source === 'analyze').map((n) => n.byUser), err: S.errorOf(a.st, 'p1') };
// timerAfterSeen(R15 의 나): 글이 보이는 동안 숫자를 침 → 0.5초 뒤 보내기가 지움
a = open({ rev: 2 });
step(a.st, { t: 'snap', snap: snap({ rev: 4, fails: [fail({ by: ['w1'] })] }) });
change(a.st, { t: 'T9' }, true);
c = step(a.st, { t: 'timer', draft: null });
out.timerAfterSeen = { clear: pick(c, 'note', 'clear').filter((n) => n.source === 'analyze').length, err: S.errorOf(a.st, 'p1') };
// timerBeforeSeen: 숫자를 친 뒤에 글이 뜸 → 0.5초 뒤 보내기는 지우지 않음
a = open({ rev: 2 });
change(a.st, { t: 'T9' }, true);
step(a.st, { t: 'snap', snap: snap({ rev: 4, fails: [fail({ by: ['w1'] })] }) });
c = step(a.st, { t: 'timer', draft: null });
out.timerBeforeSeen = { clear: pick(c, 'note', 'clear').filter((n) => n.source === 'analyze').length, err: S.errorOf(a.st, 'p1') !== null,
  sent: pick(c, 'http', 'analyze').length };
""")
    assert got["otherCleared"] == {"done": [{"job": "j2", "clearError": True, "n_rows": 12, "notice": "changed"}], "err": None}
    assert got["sameDoneOnce"] == []
    # 보고 있는 사진의 끝남이라 알리기는 하되(viewing) 내 오류 글은 지우지 않음
    assert got["mineKept"] == {"done": [{"job": "j2", "clearError": False, "n_rows": 12, "notice": ""}], "err": True}
    assert got["mineCovered"] == {"done": [{"job": "j2", "clearError": True, "n_rows": 12, "notice": ""}], "err": None}
    assert got["mineResent"] == {"done": [{"job": "j2", "clearError": False, "n_rows": 12, "notice": ""}], "err": True, "ov": None}
    assert got["byUser"] == {"clear": [True], "err": None}
    assert got["timerAfterSeen"] == {"clear": 1, "err": None}
    assert got["timerBeforeSeen"] == {"clear": 0, "err": True, "sent": 1}


def test_R10_분석_요청의_답(tmp_path):
    """R10: 202 → 사진 상태를 따라 받음. 409 stale_request → 할 일 없음(오류 글·다시 보내기 없음). 판 번호 충돌(409 + state) →
    요청 사슬마다 한 번만 새 판 번호로 다시 보냄, 둘째 충돌은 거절. 400·둘째 충돌 → 그 요청만 실었던 칸을 되돌리고 거절 글
    (source analyze-request, 상태 번호, error). 되돌리는 범위의 아래 끝은 202 를 받았거나 아직 가는 더 옛 내 요청의 번호.
    끊김(http 0) → 글(상태 0)과 '모름'(도는 중으로 셈). 더 새 내 요청이 가는 중이면 거절 글을 그 요청의 결과까지 미룸(D3)."""
    got = run_js(tmp_path, r"""
const ERR400 = { code: 'bad_settings', message: '받을 수 없는 값입니다.' };
const errs = (list) => pick(list, 'note', 'error').map((n) => [n.source, n.status, n.error ? n.error.code : null]);
// accepted
let a = open({ rev: 2 });
let r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
let c = reply(a.st, r, { http: 202, job_id: 'j1', version: 1 });
out.accepted = { cmds: kinds(c), mut: only(c, 'http', 'info').ctx.mut, running: S.running(a.st, 'p1') };
// stale
a = open({ rev: 2 });
r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
c = reply(a.st, r, { http: 409, error: { code: 'stale_request' }, state: snap({ rev: 3, seen: { w1: 9 } }) });
out.stale = { errs: errs(c), resend: pick(c, 'http', 'analyze').length };
// conflictOnce / conflictTwice
a = open({ rev: 2 });
r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
c = reply(a.st, r, { http: 409, error: { code: 'version_conflict' }, state: snap({ rev: 3, version: 4 }) });
const again = only(c, 'http', 'analyze');
out.conflictOnce = { base: again.body.base_version, attempt: again.ctx.attempt, carries: again.body.settings, errs: errs(c) };
c = reply(a.st, again, { http: 409, error: { code: 'version_conflict' }, state: snap({ rev: 4, version: 5 }) });
out.conflictTwice = { errs: errs(c), resend: pick(c, 'http', 'analyze').length, ov: ovOf(a.st) };
// bad400: 그 요청만 실었던 칸(T3)을 되돌리고 거절 글. 앞서 202 를 받은 요청의 칸(K1)은 남김
a = open({ rev: 2 });
r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
reply(a.st, r, { http: 202, job_id: 'j1', version: 1 });
const bad = only(change(a.st, { t: 'X3' }), 'http', 'analyze');
c = reply(a.st, bad, { http: 400, error: ERR400 });
out.bad400 = { errs: errs(c), ov: ovOf(a.st), request: S.errorOf(a.st, 'p1').request };
// revertLow: 더 옛 요청(K1)이 아직 가는 중이면 그 번호가 아래 끝(K1 은 남김)
a = open({ rev: 2 });
only(change(a.st, { k: 'K1' }), 'http', 'analyze');
const bad2 = only(change(a.st, { t: 'X3' }), 'http', 'analyze');
c = reply(a.st, bad2, { http: 400, error: ERR400 });
out.revertLow = { ov: ovOf(a.st), errs: errs(c) };
// newer: 옛 요청의 거절이 더 새 요청(가는 중)보다 먼저 옴 → 미룸. 더 새 요청이 202 → 말없이 버림
a = open({ rev: 2 });
const old = only(change(a.st, { t: 'X1' }), 'http', 'analyze');
const nw = only(change(a.st, { t: 'T2' }), 'http', 'analyze');
c = reply(a.st, old, { http: 400, error: ERR400 });
out.newerDeferred = { errs: errs(c), ov: ovOf(a.st) };
c = reply(a.st, nw, { http: 202, job_id: 'j1', version: 1 });
out.newerAccepted = { errs: errs(c), err: S.errorOf(a.st, 'p1') };
// newerRejected: 더 새 요청도 거절 → 그 거절 글 하나만
a = open({ rev: 2 });
const o2 = only(change(a.st, { t: 'X1' }), 'http', 'analyze');
const n2 = only(change(a.st, { k: 'X2' }), 'http', 'analyze');
const c1 = reply(a.st, o2, { http: 400, error: ERR400 });
const c2 = reply(a.st, n2, { http: 400, error: ERR400 });
out.newerRejected = { first: errs(c1), second: errs(c2), ov: ovOf(a.st) };
// lost: 끊김 → 글(상태 0)과 '모름'
a = open({ rev: 2 });
r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
c = reply(a.st, r, { http: 0, error: { code: 'network' } });
out.lost = { errs: errs(c), running: S.running(a.st, 'p1') };
""")
    assert got["accepted"] == {"cmds": ["http:info"], "mut": True, "running": True}
    assert got["stale"] == {"errs": [], "resend": 0}
    assert got["conflictOnce"] == {"base": 4, "attempt": 1, "carries": {"k": "K1"}, "errs": []}
    assert got["conflictTwice"] == {"errs": [["analyze-request", 409, "version_conflict"]], "resend": 0, "ov": None}
    assert got["bad400"] == {"errs": [["analyze-request", 400, "bad_settings"]], "ov": {"k": "K1"}, "request": True}
    assert got["revertLow"] == {"ov": {"k": "K1"}, "errs": [["analyze-request", 400, "bad_settings"]]}
    assert got["newerDeferred"] == {"errs": [], "ov": {"t": "T2"}}
    assert got["newerAccepted"] == {"errs": [], "err": None}
    assert got["newerRejected"] == {"first": [], "second": [["analyze-request", 400, "bad_settings"]], "ov": None}
    assert got["lost"] == {"errs": [["analyze-request", 0, "network"]], "running": True}


def test_R12_내보내기를_누를_때_바로_예약을_보내고_기다릴_것은_서버에_알린다(tmp_path):
    """R12(재수정 6차): [내보내기]를 누르면 늘 바로 내보내기 예약(명령 export: payload 는 누를 때 받은 것 그대로, key·hold·seqs·cur)을
    보냅니다. (가) 보는 사진의 내 분석 요청이 답을 기다리면 seqs 에 그 번호를 싣고 알림 export-after-running. [재수정 7차] cap 은
    세우지도 보내지도 않습니다(서버가 창마다 차례로 받아 그 요청을 이미 처리했으므로 seqs 로 정함. 예전의 늦은 cap 은 두 번 잃으면 예약이
    끝나지 않음: R6-04), (나) 숫자 칸이 기다리는 중이면 그 숫자를 지금 보내고(seqs) export-after-analysis, (다) 분석한 사진에
    받지 않은 변경이 있으면 내보내지 않고 글(export-unsent, 그 사진들), (라) 아니면 기다릴 것 없이 보냄. 두 번 누르면 두 번 보냄(열쇠가
    다름, R4-04). 기다리던 사진의 분석이 오류로 끝나면 서버가 예약을 그만두고(작업 오류 export_chain) 화면은 chain 사건으로
    글(export-chain)을 띄웁니다. 그 글은 [내보내기]를 한 번 막은 것으로 쳐 다음 누름은 보냅니다."""
    got = run_js(tmp_path, r"""
const PAYLOAD = { images: ['p1', 'p2'], definition: 'feret', nested: { a: [1, 2, { b: null }] } };
const ex = (st, ids) => step(st, { t: 'export', payload: clone(PAYLOAD), ids: ids || null, draft: null });
const shape = (e) => e && { payload: e.payload, key: e.key, hold: e.hold, seqs: e.seqs, cur: e.cur };
let a = open({ rev: 2 });
let c = ex(a.st);
out.plain = { cmds: kinds(c).filter((k) => k !== 'note:clear'), e: shape(only(c, 'export')) };
c = ex(a.st);
out.again = shape(only(c, 'export')).key;
a = open({ rev: 2 });
let r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
c = ex(a.st);
out.running = { toast: pick(c, 'note', 'toast').map((n) => n.source), e: shape(only(c, 'export')), caps: S.capsOf(a.st) };
c = reply(a.st, r, { http: 202, job_id: 'j1', version: 1 });
out.accepted = { cmds: kinds(c), caps: S.capsOf(a.st) };
a = open({ rev: 2 });
change(a.st, { t: 'T1' }, true);
c = ex(a.st);
out.waiting = { toast: pick(c, 'note', 'toast').map((n) => n.source), sent: pick(c, 'http', 'analyze').map((x) => x.body.settings), wait: S.waitOf(a.st), seqs: only(c, 'export').seqs };
a = open({ rev: 2 });
step(a.st, { t: 'change', change: { method: 'manual' }, draft: null });
c = ex(a.st);
out.unsent = { errs: pick(c, 'note', 'error').map((n) => [n.source, n.ids]), exports: pick(c, 'export').length };
c = ex(a.st, ['p2']);
out.idsOther = pick(c, 'export').length;
a = open({ rev: 2 });
r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
ex(a.st);
reply(a.st, r, { http: 202, job_id: 'j1', version: 1 });
c = step(a.st, { t: 'snap', snap: snap({ rev: 4, fails: [{ job_id: 'j1', rev: 4, error: { code: 'x' }, lost: { w1: r.body.seq }, by: ['w1'] , since: 3, analyzed: true }] }) });
out.chainError = { errs: pick(c, 'note', 'error').map((n) => n.source), exports: pick(c, 'export').length };
c = step(a.st, { t: 'chain', id: 'p1', job: 'j1' });
out.chainNote = { errs: pick(c, 'note', 'error').map((n) => [n.source, n.id]) };
c = ex(a.st);
out.afterChain = pick(c, 'export').length;
""")
    payload = {"images": ["p1", "p2"], "definition": "feret", "nested": {"a": [1, 2, {"b": None}]}}
    assert got["plain"] == {"cmds": ["export"], "e": {"payload": payload, "key": "w1-1", "hold": [], "seqs": {}, "cur": "p1"}}
    assert got["again"] == "w1-2"
    assert got["running"] == {"toast": ["export-after-running"],
                              "e": {"payload": payload, "key": "w1-1", "hold": [], "seqs": {"p1": 2}, "cur": "p1"},
                              "caps": []}
    assert got["accepted"] == {"cmds": ["http:info"], "caps": []}
    assert got["waiting"] == {"toast": ["export-after-analysis"], "sent": [{"t": "T1"}], "wait": None, "seqs": {"p1": 2}}
    assert got["unsent"] == {"errs": [["export-unsent", ["p1"]]], "exports": 0}
    assert got["idsOther"] == 1
    assert got["chainError"] == {"errs": ["analyze"], "exports": 0}
    assert got["chainNote"] == {"errs": [["export-chain", "p1"]]}
    assert got["afterChain"] == 1


def test_R13_연결이_돌아옴과_목록_답과_모름의_세대(tmp_path):
    """R13: 연결이 돌아오면 보는 사진과 받지 않은 변경·기다리는 작업·모름·이어 내보내기가 있는 사진의 상태만 다시 받습니다.
    목록 답(5초 물음)은 사진마다의 rev 가 더 새 것이고 그 사진을 신경 쓸 때만 다시 받고, 더 옛 목록 답(rev)은 버리며, 내가 사진을
    열거나 뺀 뒤의 목록이 아니면(tag) 목록을 다시 묻습니다(relist). 연결 끊김으로 생긴 '모름'은 그 뒤에 물은 사진 정보 답만 풉니다(ug)."""
    got = run_js(tmp_path, r"""
let a = open({ rev: 2 });
const st = a.st;
const on = pick(step(st, { t: 'online' }), 'http', 'info');
out.online = on.map((x) => x.id);
reply(st, on[0], info({ rev: 2 }));                                       // 가는 물음이 있는 사진은 목록 답이 다시 묻지 않음
const tag = S.listTag(st);
let c = step(st, { t: 'tick', revs: { p1: 2 }, rev: 10, tag: tag });
out.tickSame = kinds(c);
c = step(st, { t: 'tick', revs: { p1: 5 }, rev: 11, tag: tag });
out.tickNewer = kinds(c);
c = step(st, { t: 'tick', revs: { p1: 9 }, rev: 8, tag: tag });
out.tickOlder = kinds(c);
c = step(st, { t: 'tick', revs: { p1: 9 }, rev: 12, tag: tag - 1 });
out.tickOtherTag = kinds(c);
// 모름의 세대
a = open({ rev: 2 });
const before = only(step(a.st, { t: 'online' }), 'http', 'info');      // 끊기기 전에 물음
const r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
reply(a.st, r, { http: 0, error: { code: 'network' } });
reply(a.st, before, info({ rev: 3 }));
out.oldAnswerKeepsUnsure = S.running(a.st, 'p1');
const after = only(step(a.st, { t: 'online' }), 'http', 'info');
reply(a.st, after, info({ rev: 3, seen: { w1: 0 } }));
out.newAnswerClears = S.running(a.st, 'p1');
""")
    assert got["online"] == ["p1"]
    assert got["tickSame"] == ["list"]
    assert got["tickNewer"] == ["list", "http:info"]
    assert got["tickOlder"] == []
    assert got["tickOtherTag"] == ["relist"]
    assert got["oldAnswerKeepsUnsure"] is True
    assert got["newAnswerClears"] is False


def test_R14_목록에서_뺀_뒤의_옛_답과_열기_세대(tmp_path):
    """R14: 목록에서 빼면 그 사진의 세대(epoch)가 오르고 그 앞에 보낸 요청의 답은 버립니다(거절이어도 글을 띄우지 않음). 받아들여진
    답이면 그 요청이 다시 연 사진을 바꿨을 수 있으므로 사진 상태를 다시 받습니다. 사진을 열거나 뺄 때마다 목록 세대(openGen)가
    올라 그 앞에 물은 목록 답은 쓰지 않습니다.
    [재수정 7차 R6-01] 내 [빼기]는 그 사진의 분석 요청이 답을 기다려도 누를 때 바로 나갑니다(서버가 창마다 차례로 받으므로 앞서 보낸
    분석 요청 뒤에 처리됨. 예전 재수정 3차 (ㄱ)에서는 줄에 섰음). 빼기 전 요청이 떠 있는 채로 사진이 빠지고(사진 정보 물음이 404 로
    먼저 알든 빼기의 답으로 알든), 빼기의 답을 받을 때까지 '빼는 중'이며, 빼기 전 요청의 답은 다시 연 뒤에 닿아도 버립니다."""
    got = run_js(tmp_path, r"""
let a = open({ rev: 2 });
const st = a.st;
const g0 = S.listTag(st);
const r1 = only(change(st, { k: 'K1' }), 'http', 'analyze');
const r2 = only(change(st, { t: 'X2' }), 'http', 'analyze');
const rm = step(st, { t: 'remove', id: 'p1' });
out.sent = { cmds: kinds(rm), removing: S.removingOf(st, 'p1') };
const gone = only(step(st, { t: 'online' }), 'http', 'info');
let c = reply(st, gone, { http: 404, error: { code: 'not_found' } });
out.removed = { cmds: kinds(c), rev: S.revOf(st, 'p1'), tagUp: S.listTag(st) > g0, removing: S.removingOf(st, 'p1') };
c = reply(st, only(rm, 'http', 'remove'), { http: 200 });
out.removeReply = { cmds: kinds(c), removing: S.removingOf(st, 'p1') };
// 다시 엶
const load = only(step(st, { t: 'select', id: 'p1' }), 'http', 'load');
const ask = only(reply(st, load, { http: 200, state: 'done' }), 'http', 'info');
reply(st, ask, info({ rev: 5, opened: 2 }));
out.reopenedTagUp = S.listTag(st) > g0 + 1;
c = reply(st, r2, { http: 400, error: { code: 'bad_settings' } });
out.oldReject = kinds(c);
c = reply(st, r1, { http: 202, job_id: 'j1', version: 1 });
out.oldAccepted = pick(c, 'http', 'info').map((x) => x.ctx.sure);
""")
    assert got["sent"] == {"cmds": ["http:remove"], "removing": True}
    assert got["removed"]["cmds"] == ["note:gone"] and got["removed"]["rev"] == 0 and got["removed"]["tagUp"] is True
    assert got["removed"]["removing"] is True          # 빼기의 답을 받을 때까지 '빼는 중'
    assert got["removeReply"] == {"cmds": [], "removing": False}
    assert got["reopenedTagUp"] is True
    assert got["oldReject"] == []
    assert got["oldAccepted"] == [True]


def test_R16_분석_전_사진의_변경은_분석을_누를_때_보낸다(tmp_path):
    """R16: 분석 전 사진에서 바꾼 것은 기억만 하고 [분석]을 누를 때 보냅니다. 그 사진의 분석이 도는 중이면 바로 보냅니다."""
    got = run_js(tmp_path, r"""
let a = open({ rev: 2, analyzed: false });
out.idle = kinds(change(a.st, { k: 'K1' }));
out.idleOv = ovOf(a.st);
out.waitingRow = S.waiting(a.st, 'p1');
const go = only(step(a.st, { t: 'analyze', draft: null }), 'http', 'analyze');
out.analyze = go.body.settings;
a = open({ rev: 2, analyzed: false, pending: pending({ job_id: 'j1' }) });
out.busy = pick(change(a.st, { k: 'K2' }), 'http', 'analyze').map((x) => x.body.settings);
""")
    assert got["idle"] == [] and got["idleOv"] == {"k": "K1"}
    assert got["waitingRow"] is False          # 분석 전 사진은 표 흐림·[분석] 표시 대상이 아님(R6)
    assert got["analyze"] == {"k": "K1"}
    assert got["busy"] == [{"k": "K2"}]


def test_R17_사진_고르기와_읽혀_있음(tmp_path):
    """R17: 보고 있는 사진을 또 고르면 아무 일도 없고, force 면 다시 읽고(깨진 타일), reload 면 파일도 새로 읽고([다시 읽기]),
    resume 이면 읽기 요청 없이 사진 상태만 받습니다(화면을 처음 열 때). '읽혀 있음'(loaded)은 읽기가 끝난 뒤에 물은 답만 믿고,
    그 답이 loaded: false 면 규칙이 스스로 다시 읽습니다. 그 전에 물은 답의 loaded 는 믿지 않습니다."""
    got = run_js(tmp_path, r"""
let a = open({ rev: 2 });
const st = a.st;
out.same = kinds(step(st, { t: 'select', id: 'p1' }));
const f = step(st, { t: 'select', id: 'p1', force: true });
out.force = pick(f, 'http', 'load').map((x) => x.body);
a = open({ rev: 2 });
out.reload = pick(step(a.st, { t: 'select', id: 'p1', reload: true }), 'http', 'load').map((x) => x.body);
const r = S.create(ME, RECIPE);
const rc = step(r, { t: 'select', id: 'p1', resume: true });
out.resume = kinds(rc);
const rr = reply(r, only(rc, 'http', 'info'), info({ rev: 2 }));
out.resumeReady = kinds(rr);
out.resumeLoaded = pick(rr, 'view').map((v) => v.loaded);
out.resumeViewReady = S.viewReady(r);
// 믿는 loaded
a = open({ rev: 2 });
const q = only(step(a.st, { t: 'online' }), 'http', 'info');
const c = reply(a.st, q, info({ rev: 3, loaded: false }));
out.trusted = { cmds: kinds(c), loaded: S.loadedOf(a.st) };
out.trustedView = pick(c, 'view').map((v) => v.loaded);
// 재수정 3차 (ㄴ): 옛 rev 의 답이 loaded 를 바꿔도(장은 버림) 규칙이 든 가장 새 장의 사본에 그 값을 실어 보임(화면이 필드를 고치지 않게)
a = open({ rev: 4, version: 3 });
const q9 = only(step(a.st, { t: 'online' }), 'http', 'info');
const c9 = reply(a.st, q9, info({ rev: 2, version: 1, loaded: false }));
const v9 = pick(c9, 'view');
out.oldRevLoaded = { cmds: kinds(c9), views: v9.map((v) => [v.loaded, v.snap.sync.rev, v.snap.version]),
  copy: v9.length === 1 && v9[0].snap !== a.st.images.p1.snap, kept: a.st.images.p1.snap.loaded };
// 읽는 중에 물은 답(읽기가 끝나기 전)의 loaded 는 믿지 않음
const bb = open({ rev: 2 });
const b = bb.st;
const ld = only(step(b, { t: 'select', id: 'p1', force: true }), 'http', 'load');
const early = only(step(b, { t: 'online' }), 'http', 'info');            // 다시 읽는 중에 물음
const ask = only(reply(b, ld, { http: 200, state: 'done' }), 'http', 'info');
reply(b, ask, info({ rev: 2 }));
out.untrusted = kinds(reply(b, early, info({ rev: 3, loaded: false })));
out.untrustedLoaded = S.loadedOf(b);
""")
    assert got["same"] == []
    # 재수정 5차 P1: 읽기 요청에 화면 이름을 실음(서버가 '맞닿음'으로 적음)
    assert got["force"] == [{"client": "w1"}]
    assert got["reload"] == [{"reload": True, "client": "w1"}]
    assert got["resume"] == ["http:info"]
    assert got["resumeReady"] == ["view"] and got["resumeLoaded"] == [True] and got["resumeViewReady"] is True
    assert got["trusted"] == {"cmds": ["view", "http:load"], "loaded": False} and got["trustedView"] == [False]
    assert got["oldRevLoaded"] == {"cmds": ["view", "http:load"], "views": [[False, 4, 3]], "copy": True, "kept": True}
    assert got["untrusted"] == ["view"] and got["untrustedLoaded"] is True


def test_D1_D6_메운_순서의_규칙_쪽(tmp_path):
    """D1: 빼기 때 떠 있던 작업 오류 글은 그 사진을 다시 열어 처음 받는 상태에서 다시 띄웁니다(again). 다시 연 사진을 읽는 사이
    다른 사진을 골라도 그 사진의 상태를 한 번 받아 둡니다.
    D2: 거절된 요청의 칸은 '아직 받아들여졌을 수 있는 가장 새 내 값'으로 되돌립니다(바탕 값이 잠깐 보이지 않게).
    D3: 옛 요청의 거절이 0.5초 기다리는 숫자(곧 보낼 더 새 요청)보다 먼저 오면 그 요청의 결과까지 미룹니다.
    D4: 숫자를 친 뒤 0.5초 안에 뺐는데 빼기가 거절되면 그 숫자를 다시 기다립니다(실행기가 0.5초를 새로 잼). 빼기 답이 오기 전에
    다른 사진으로 옮겼으면 옮길 때 기다리던 숫자를 먼저 보내는 것과 같게 그 숫자를 지금 보냅니다(단계 8 의 깊은 묶음이 찾은 순서).
    D5: 분석·축척 본문에 그 사진의 열기 번호(opened)를 싣고, 다른 열기라며 거절된 축척(409 stale_request)은 조용히 넘깁니다.
    D6: 사진 상태를 실어 올 수 있는 요청마다 물은 차례(ctx.ask)를 매깁니다(같은 rev 의 장은 더 나중에 물은 답만 보임. R1 시험)."""
    got = run_js(tmp_path, r"""
const errs = (list) => pick(list, 'note', 'error').map((n) => [n.source, n.status === undefined ? null : n.status, n.job || null, Boolean(n.again)]);
// D1
let a = open({ rev: 2 });
let st = a.st;
let r = only(change(st, { k: 'K1' }), 'http', 'analyze');
const f1 = only(reply(st, r, { http: 202, job_id: 'j1', version: 1 }), 'http', 'info');
const F = { job_id: 'j1', rev: 4, error: { code: 'x' }, lost: { w1: r.body.seq }, by: ['w1'], since: 3, analyzed: true };
// [재수정 3차 (ㄱ)] 받아들여진 분석 뒤의 사진 정보 물음이 답을 기다리는 동안은 빼기가 줄에 서므로, 그 답(작업이 오류로 끝난 장)을 받은 뒤에 뺍니다
reply(st, f1, info({ rev: 4, fails: [F] }));
let rm = only(step(st, { t: 'remove', id: 'p1' }), 'http', 'remove');
let c = reply(st, rm, { http: 200 });
out.d1Removed = pick(c, 'note', 'clear').map((n) => n.gone);
let load = only(step(st, { t: 'select', id: 'p1' }), 'http', 'load');
let ask = only(reply(st, load, { http: 200, state: 'done' }), 'http', 'info');
c = reply(st, ask, info({ rev: 6, opened: 2, fails: [F] }));
out.d1Again = errs(c);
// D1 의 둘째: 다시 연 사진을 읽는 사이 다른 사진을 고름 → 읽기 답이 오면 그 사진 상태를 받아 둠
a = open({ rev: 2 });
st = a.st;
rm = only(step(st, { t: 'remove', id: 'p1' }), 'http', 'remove');
reply(st, rm, { http: 200 });
load = only(step(st, { t: 'select', id: 'p1' }), 'http', 'load');
step(st, { t: 'select', id: 'p2' });
out.d1Background = pick(reply(st, load, { http: 200, state: 'done' }), 'http', 'info').map((x) => x.id);
// D2
a = open({ rev: 2 });
only(change(a.st, { t: 'T1' }), 'http', 'analyze');                       // 가는 중
const bad = only(change(a.st, { t: 'X2' }), 'http', 'analyze');
c = reply(a.st, bad, { http: 400, error: { code: 'bad_settings' } });
out.d2 = { ov: ovOf(a.st), errs: errs(c) };
// D3
a = open({ rev: 2 });
const x = only(change(a.st, { t: 'X1' }), 'http', 'analyze');
change(a.st, { t: 'T2' }, true);                                         // 같은 칸에 새 값, 0.5초 기다림
c = reply(a.st, x, { http: 400, error: { code: 'bad_settings' } });
out.d3Deferred = { errs: errs(c), ov: ovOf(a.st) };
const nw = only(step(a.st, { t: 'timer', draft: null }), 'http', 'analyze');
c = reply(a.st, nw, { http: 202, job_id: 'j1', version: 1 });
out.d3Accepted = { errs: errs(c), err: S.errorOf(a.st, 'p1'), body: nw.body.settings };
// D4
a = open({ rev: 2 });
change(a.st, { t: 'T1' }, true);
rm = only(step(a.st, { t: 'remove', id: 'p1' }), 'http', 'remove');
out.d4During = S.waitOf(a.st);
c = reply(a.st, rm, { http: 409, error: { code: 'busy' } });
out.d4 = { errs: errs(c), wait: S.waitOf(a.st) };
// D4 의 둘째: 빼기 답이 오기 전에 다른 사진으로 옮김 → 빼기가 409 면 옮길 때처럼 그 숫자를 지금 보냄
a = open({ rev: 2 });
change(a.st, { t: 'T1' }, true);
rm = only(step(a.st, { t: 'remove', id: 'p1' }), 'http', 'remove');
out.d4AwaySwitch = pick(step(a.st, { t: 'select', id: 'p2' }), 'http', 'analyze').length;
c = reply(a.st, rm, { http: 409, error: { code: 'busy' } });
out.d4Away = { errs: errs(c), sent: pick(c, 'http', 'analyze').map((x) => [x.id, x.body.settings]), wait: S.waitOf(a.st) };
// D5 ([재수정 3차 (ㄱ)] 축척은 분석 요청이 답을 기다리는 동안 줄에 섬. [재수정 4차 (나)] 분석 요청도 보낸 축척의 답·사진 상태를
// 기다리므로, 분석 본문과 축척 본문은 같은 열기 번호의 두 화면에서 따로 봅니다)
a = open({ rev: 2, opened: 7 });
r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
const a5 = open({ rev: 2, opened: 7 });
const sc = only(step(a5.st, { t: 'scale', scale: { method: 'dpi', dpi: 300 } }), 'http', 'scale');
out.d5 = { analyze: r.body.opened, scale: sc.body.opened };
c = reply(a5.st, sc, { http: 409, error: { code: 'stale_request' }, state: snap({ rev: 9, opened: 8 }) });
out.d5Stale = errs(c);
// D6
a = open({ rev: 2 });
const asks = [];
asks.push(only(step(a.st, { t: 'online' }), 'http', 'info').ctx.ask);
asks.push(only(change(a.st, { k: 'K1' }), 'http', 'analyze').ctx.ask);
asks.push(only(step(a.st, { t: 'online' }), 'http', 'info').ctx.ask);
out.d6 = asks;
""")
    assert got["d1Removed"] == [True]
    assert got["d1Again"] == [["analyze", None, "j1", True]]
    assert got["d1Background"] == ["p1"]
    assert got["d2"] == {"ov": {"t": "T1"}, "errs": [["analyze-request", 400, None, False]]}
    assert got["d3Deferred"] == {"errs": [], "ov": {"t": "T2"}}
    assert got["d3Accepted"] == {"errs": [], "err": None, "body": {"t": "T2"}}
    assert got["d4During"] is None
    assert got["d4"] == {"errs": [["remove", 409, None, False]], "wait": "p1"}
    assert got["d4AwaySwitch"] == 0
    assert got["d4Away"] == {"errs": [["remove", 409, None, False]], "sent": [["p1", {"t": "T1"}]], "wait": None}
    assert got["d5"] == {"analyze": 7, "scale": 7}
    assert got["d5Stale"] == []
    assert got["d6"][1] > got["d6"][0] and got["d6"][2] > got["d6"][1]


def test_보낸_번호는_사진마다_따로이고_보내지_않은_변경의_번호와_겹치지_않는다(tmp_path):
    """옛 시험 test_sent_number_is_kept_per_image_and_never_matches_an_unsent_change 의 경우 이름(none·sent·unsent·changedAfter·cleared)을
    그대로 씁니다. 새 규칙에서 변경의 번호(seq)는 화면 하나에서 커지기만 하고(R2), 사진마다 마지막으로 보낸 요청 번호(lastSent)를
    따로 둡니다. 보낸 변경의 번호는 그 사진의 보낸 번호 이하이고, 보내지 않은 변경의 번호는 어느 사진의 보낸 번호보다도 큽니다
    (그래서 서버가 적용한 번호로 지울 때 보내지 않은 변경은 지워지지 않음. R4). 값은 [변경의 가장 큰 번호, 마지막으로 보낸 번호]."""
    got = run_js(tmp_path, r"""
const st = S.create(ME, RECIPE);
function openIn(id, o) {
  const load = only(step(st, { t: 'select', id: id }), 'http', 'load');
  const ask = only(reply(st, load, { http: 200, state: 'done' }), 'http', 'info');
  reply(st, ask, info(Object.assign({ id: id }, o)));
}
const pair = (id) => {
  const im = st.images[id];
  const ov = im ? im.ov : {};
  return [Math.max(0, ...Object.keys(ov).map((k) => ov[k].seq)), im ? im.lastSent : 0];
};
openIn('p0', { rev: 1 });
out.none = pair('p0');
openIn('p1', { rev: 1 });
change(st, { k: 'K1' });                              // p1: 바꾸고 보냄
out.sent = pair('p1');
openIn('p2', { rev: 1, analyzed: false });
change(st, { k: 'K2' });                              // p2: 바꾸기만 함(분석 전 사진)
out.unsent = pair('p2');
openIn('p1', { rev: 1 });
change(st, { t: 'T3' }, true);                        // p1: 보낸 뒤 또 바꿈(0.5초 기다림)
out.changedAfter = pair('p1');
step(st, { t: 'clearSetting', key: 't' });
step(st, { t: 'clearSetting', key: 'k' });
out.cleared = pair('p1');
""")
    none, sent, unsent, changed, cleared = (got[k] for k in ("none", "sent", "unsent", "changedAfter", "cleared"))
    assert none == [0, 0]
    assert 0 < sent[0] <= sent[1]                     # 보낸 변경: 그 사진의 보낸 번호 이하
    assert unsent[1] == 0 and unsent[0] > sent[1]     # 보내지 않은 변경: 어느 보낸 번호보다 큼
    assert changed[1] == sent[1] and changed[0] > changed[1]
    assert cleared == [0, sent[1]]


# 서버 모형과 걸음 도구로 만드는 흐름. 화면 w1 과 다른 창 w2 가 같은 사진 A(분석한 사진)를 엽니다.
DRIVE = r"""
const D = require(process.env.DRIVE_PATH);
function look(W, who, id) {
  const st = W.clients[who];
  const o = S.overlayOf(st, id);
  const im = st.images[id];
  return { ov: o ? Object.assign({}, o.settings, o.method ? { method: o.method } : {}) : null, running: S.running(st, id),
    poll: im ? im.poll : null, wait: S.waitOf(st), chain: Boolean(S.exportAfterOf(st)),
    exports: W.notes.filter((n) => n.c === 'export' && n.who === who).length, current: st.current };
}
function lastCmds(W, who) { return W.notes.filter((n) => n.who === who); }
const PAY = { images: ['A'], definition: 'feret' };
"""


def test_밀려난_작업을_따라가던_화면이_사진_상태를_다시_받을_때(tmp_path):
    """옛 시험 test_superseded_job_with_nothing_left_to_follow_is_settled 의 경우 이름을 그대로 씁니다(FUNC2-01). w1 이 K1 을 보내
    작업 j1 을 따라가는데 다른 창 w2 의 요청이 j1 을 밀어냅니다(j2). 새 규칙에서는 j1 의 끝(superseded)을 받으면 사진 상태를 다시
    받고, 거기서 서버가 적용한 번호(applied)로 판정합니다.
      sent        서버가 이미 받은 변경 → 지움, 도는 표시 없음
      unsent      아직 보내지 않은 변경([수동 값]만 고름) → 남김(K1 은 지움)
      waiting     숫자 칸이 0.5초를 기다리는 중 → 그 숫자를 남기고 기다림도 그대로
      neverDone   한 번도 분석하지 못한 사진에서 고른 설정(보내지 않음) → 남김(다음 [분석]에 실음)
      pending     서버에 기다리는 작업(j2)이 남음 → 지우지 않고 j2 를 따라감
      pendingOnly 끝을 받기 전에 사진 정보로 j2 를 알게 됨 → 같음(따라가기와 받기가 한 판정)
      trackedOnly 그사이 내가 또 보낸 요청이 가는 중 → 적용된 K1 만 지우고 그 요청의 변경은 남김, 도는 중
      failed      사진 정보를 받지 못함(끊김) → 지우지 않음(전에 받아 둔 장으로 판단하지 않음)
      chained     [내보내기] → [재수정 6차] 누를 때 바로 예약을 보냄(누를 때의 payload). 화면은 기다리지 않음(chain 없음)
      chainedBusy 그런데 [내보내기]를 누른 뒤에 바꿈 → [재수정 6차] 거절도 미룸도 없이 바로 보냄(잠금 글 없음). 예약이 먼저 서버에
                  닿아(창마다 차례) 그때의 내용(K1+T2)을 정하므로 누른 뒤의 X3 은 내보낸 파일에 들지 않음(chainedBusyExported).
                  재수정 5차에는 잠가 받지 않았고(답 시점에 따라 받음·거절이 갈림, R5-01), 4차에는 미뤘다가 답 뒤에 보냈음
      chainedNew  그런데 사진 정보에 새 작업이 들어 있음 → 그 작업을 따라감(화면은 내보내기를 기다리지 않음)
      otherImage  끝을 받기 전에 다른 사진(B)을 고름 → A 는 A 대로 정리하고 B 는 건드리지 않음
      switched    사진 정보를 받는 동안 B 를 고름 → 그 답은 A 에만 씀
      displaced   j2 를 따라가기 시작한 뒤에 j1 의 끝을 받음 → 아무것도 하지 않음"""
    got = run_js(tmp_path, DRIVE + r"""
function base() {
  const W = D.world();
  D.open(W, 'w1', 'A');
  D.open(W, 'w2', 'A');
  D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
  D.both(W, { who: 'w1', kind: 'analyze' });
  D.both(W, { who: 'w1', kind: 'info' });                 // w1 이 j1 을 따라감
  D.user(W, 'w2', { t: 'change', change: { settings: { t: 'T2' } } }, 'T2');
  D.both(W, { who: 'w2', kind: 'analyze' });              // j2 가 j1 을 밀어냄
  return W;
}
function finish(W) { D.job(W, 'done'); D.job(W, 'done'); D.end(W, 'w1', 'j1'); D.both(W, { who: 'w1', kind: 'info' }); }
let W = base(); finish(W); out.sent = look(W, 'w1', 'A');
W = base(); D.user(W, 'w1', { t: 'change', change: { method: 'manual' } }, '[수동 값]만'); finish(W); out.unsent = look(W, 'w1', 'A');
W = base(); D.user(W, 'w1', { t: 'change', change: { settings: { t: 'T7' } }, wait: true }, '숫자'); finish(W); out.waiting = look(W, 'w1', 'A');
// neverDone: 분석 전 사진 B
W = D.world();
D.open(W, 'w1', 'B'); D.open(W, 'w2', 'B');
D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K5' } } }, 'K5');
D.user(W, 'w2', { t: 'analyze' }, '[분석]');
D.both(W, { who: 'w2', kind: 'analyze' });
D.job(W, 'done');
D.tick(W, 'w1');
D.both(W, { who: 'w1', kind: 'info' });
out.neverDone = look(W, 'w1', 'B');
W = base(); D.job(W, 'done'); D.end(W, 'w1', 'j1'); D.both(W, { who: 'w1', kind: 'info' }); out.pending = look(W, 'w1', 'A');
W = base(); D.tick(W, 'w1'); D.both(W, { who: 'w1', kind: 'info' }); out.pendingOnly = look(W, 'w1', 'A');
W = base(); D.job(W, 'done'); D.job(W, 'done');
D.user(W, 'w1', { t: 'change', change: { settings: { x: 'X3' } } }, 'x');
D.end(W, 'w1', 'j1'); D.both(W, { who: 'w1', kind: 'info' }); out.trackedOnly = look(W, 'w1', 'A');
W = base(); D.job(W, 'done'); D.job(W, 'done'); D.end(W, 'w1', 'j1'); D.lose(W, { who: 'w1', kind: 'info' }); out.failed = look(W, 'w1', 'A');
W = base(); D.user(W, 'w1', { t: 'export', payload: PAY }, '[내보내기]'); finish(W);
out.chained = look(W, 'w1', 'A');
out.chainedPayload = W.notes.filter((n) => n.c === 'export').length ? true : false;
W = base(); D.user(W, 'w1', { t: 'export', payload: PAY }, '[내보내기]'); D.job(W, 'done'); D.job(W, 'done');
D.user(W, 'w1', { t: 'change', change: { settings: { x: 'X3' } } }, 'x');
D.end(W, 'w1', 'j1'); D.both(W, { who: 'w1', kind: 'info' }); out.chainedBusy = look(W, 'w1', 'A');
out.chainedBusyLocked = W.notes.filter((n) => n.source === 'export-locked').length;
out.chainedBusySent = W.net.filter((m) => m.who === 'w1' && m.phase === 'req' && m.kind === 'analyze').length;
D.drain(W);                                                  // 예약(먼저 보냄)이 X3 요청보다 먼저 서버에 닿음(창마다 차례)
out.chainedBusyExported = D.exports(W).map((e) => e.items || e.error);
out.chainedAfter = look(W, 'w1', 'A');
W = base(); D.user(W, 'w1', { t: 'export', payload: PAY }, '[내보내기]'); D.job(W, 'done'); D.job(W, 'done');
D.both(W, { who: 'w2', kind: 'info' });
D.user(W, 'w2', { t: 'change', change: { settings: { k: 'K8' } } }, 'K8'); D.both(W, { who: 'w2', kind: 'analyze' });   // j3
D.end(W, 'w1', 'j1'); D.both(W, { who: 'w1', kind: 'info' }); out.chainedNew = look(W, 'w1', 'A');
W = base(); D.user(W, 'w1', { t: 'select', id: 'B' }, 'B 고름'); D.both(W, { who: 'w1', kind: 'load' }); D.both(W, { who: 'w1', kind: 'info', id: 'B' });
D.job(W, 'done'); D.job(W, 'done'); D.end(W, 'w1', 'j1'); D.both(W, { who: 'w1', kind: 'info', id: 'A' });
out.otherImage = { A: look(W, 'w1', 'A'), B: look(W, 'w1', 'B') };
W = base(); D.job(W, 'done'); D.job(W, 'done'); D.end(W, 'w1', 'j1'); D.srv(W, { who: 'w1', kind: 'info', id: 'A' });
D.user(W, 'w1', { t: 'select', id: 'B' }, 'B 고름'); D.rcv(W, { who: 'w1', kind: 'info', id: 'A' });
out.switched = { A: look(W, 'w1', 'A'), B: look(W, 'w1', 'B') };
W = base(); D.tick(W, 'w1'); D.both(W, { who: 'w1', kind: 'info' });     // j2 를 따라가기 시작
D.job(W, 'done');                                                        // j1: 밀려남
const before = W.net.length;
D.end(W, 'w1', 'j1');
out.displaced = { asked: W.net.filter((m) => m.who === 'w1' && m.phase === 'req').length, poll: look(W, 'w1', 'A').poll };
""")
    idle = {"running": False, "poll": None, "wait": None, "chain": False, "exports": 0, "current": "A"}
    assert got["sent"] == dict(idle, ov=None)
    assert got["unsent"] == dict(idle, ov={"method": "manual"})
    assert got["waiting"] == dict(idle, ov={"t": "T7"}, wait="A")
    assert got["neverDone"] == dict(idle, ov={"k": "K5"}, current="B")
    assert got["pending"] == dict(idle, ov={"k": "K1"}, running=True, poll="j2")
    assert got["pendingOnly"] == got["pending"]
    assert got["trackedOnly"] == dict(idle, ov={"x": "X3"}, running=True)
    assert got["failed"]["ov"] == {"k": "K1"}
    assert got["chained"] == dict(idle, ov=None, exports=1) and got["chainedPayload"] is True
    assert got["chainedBusy"] == dict(idle, ov={"x": "X3"}, running=True, exports=1) and got["chainedBusyLocked"] == 0
    assert got["chainedBusySent"] == 1
    assert got["chainedBusyExported"] == [['A:["otsu",null,"K1","T2","s0",0]']]      # 누른 뒤의 X3 은 들지 않음
    assert got["chainedAfter"] == dict(idle, ov=None, exports=1)
    assert got["chainedNew"] == dict(idle, ov=None, running=True, poll="j3", chain=False, exports=1)
    assert got["otherImage"]["A"] == dict(idle, ov=None, current="B")
    assert got["otherImage"]["B"]["ov"] is None and got["otherImage"]["B"]["current"] == "B"
    assert got["switched"]["A"] == dict(idle, ov=None, current="B")
    assert got["displaced"] == {"asked": 0, "poll": "j2"}


def test_끝난_작업은_서버가_적용한_번호로_판정한다(tmp_path):
    """옛 시험 test_finished_job_clears_what_the_server_had_taken_by_the_time_it_ended 의 경우 이름을 그대로 씁니다(RCK-01).
    분석 요청(K1)을 보낸 뒤 축척(s9)을 누릅니다. [재수정 7차] 축척은 누를 때 바로 나갑니다(서버가 창마다 cseq 차례로 받아 분석 요청 뒤에
    처리하고, 도는 분석에 축척을 얹음. 재수정 3차 (ㄱ)~6차에서는 줄에 섰음). 새 규칙에서는 '누가 어느 번호로 따라갔는지'가 없고 끝난 뒤
    받은 사진 상태의 applied 로만 판정하므로, 답이 닿는 차례와 무관하게 끝이 같습니다.
      sent          분석 답이 축척을 누른 뒤에 닿음 → 축척은 바로 나감, 끝나면 지움(도는 표시·따라가는 작업 없음)
      sentNewFirst  분석 답이 축척을 누르기 전에 닿음 → 축척은 바로 나감, sent 와 같음
      notAnswered   축척을 먼저 보내고 K1 을 보냄. 축척 작업이 끝날 때 분석 요청이 아직 서버에 닿지 않음 → 남김(그 요청이 가는 중)
      changedAfter  서버가 받은 뒤 또 바꿈([수동 값]만, 보내지 않음) → 그것만 남김
      waiting       번호는 같지만 숫자 칸이 0.5초를 기다리는 중 → 그 숫자를 남김
      carried       하나만 따라감(그 요청에 실은 변경) → 지움
      carriedNumberOnly 서버가 앞 요청까지만 적용함 → 앞 요청의 변경만 지움
      carriedThenChanged 보낸 뒤에 또 바꿔 보냄(아직 적용 전) → 남김
      neverSent     축척을 바꾸기 앞에 [수동 값]만 고름(보낸 적 없음) → 남김(RC2-01)
      carriedWaiting 실은 변경은 지우고 기다리는 숫자는 남김
      noNumber      규칙 밖에서 받은 사진 상태(물은 차례 없음)도 같은 판정 → 지움
      noOverlay     보낼 설정이 없음 → 그대로 끝남
      chain         위의 순서를 처음부터 끝까지 이음(RCK-01) → 끝나면 보낼 설정도 따라가는 작업도 없음"""
    got = run_js(tmp_path, DRIVE + r"""
const sentScale = [];
function rck(first) {
  const W = D.world();
  D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
  if (first === 'analyze') { D.both(W, { who: 'w1', kind: 'analyze' }); }       // 분석 답이 축척을 누르기 전에 닿음
  D.user(W, 'w1', { t: 'scale', scale: 's9' }, 'dpi');
  sentScale.push(W.net.some((m) => m.kind === 'scale' && m.phase === 'req') && S.queuedOf(W.clients.w1, 'A').length === 0);
  if (first !== 'analyze') { D.both(W, { who: 'w1', kind: 'analyze' }); }
  return W;
}
let W = rck('scale'); D.drain(W); out.sent = look(W, 'w1', 'A');
W = rck('analyze'); D.drain(W); out.sentNewFirst = look(W, 'w1', 'A');
// notAnswered: 축척을 먼저 보내고 K1 을 보냄(설정 분석은 줄 밖이라 바로 나감). 축척 요청만 서버에 닿아 끝남
W = D.world(); D.open(W, 'w1', 'A');
D.user(W, 'w1', { t: 'scale', scale: 's9' }, 'dpi');
D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
D.both(W, { who: 'w1', kind: 'scale' }); D.both(W, { who: 'w1', kind: 'info' }); D.job(W, 'done'); D.end(W, 'w1', 'j1');
D.both(W, { who: 'w1', kind: 'info' });
out.notAnswered = look(W, 'w1', 'A');
W = rck('scale'); D.user(W, 'w1', { t: 'change', change: { method: 'manual' } }, '[수동 값]만'); D.drain(W); out.changedAfter = look(W, 'w1', 'A');
W = rck('scale'); D.user(W, 'w1', { t: 'change', change: { settings: { t: 'T4' } }, wait: true }, '숫자');
// drain 과 같되 0.5초 타이머는 일으키지 않음
for (let guard = 0; guard < 100; guard += 1) {
  const m = W.net.find((x) => x.phase === 'req' || x.phase === 'ans');
  if (m) { if (m.phase === 'req') { D.srv(W, { who: m.who, kind: m.kind, id: m.id }); } else { D.rcv(W, { who: m.who, kind: m.kind, id: m.id }); } continue; }
  if (W.S.queue.length) { D.job(W, 'done'); continue; }
  const p = W.net.find((x) => x.phase === 'poll' && W.S.jobs[x.job].status !== 'queued');
  if (p) { D.end(W, p.who, p.job); continue; }
  break;
}
out.waiting = look(W, 'w1', 'A');
W = D.world(); D.open(W, 'w1', 'A'); D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1'); D.drain(W);
out.carried = look(W, 'w1', 'A');
// carriedNumberOnly: 앞 요청(K1)의 작업만 끝나고 뒤 요청(T3)은 아직 서버에 닿지 않음
W = D.world(); D.open(W, 'w1', 'A');
D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
D.user(W, 'w1', { t: 'change', change: { settings: { t: 'T3' } } }, 'T3');
D.both(W, { who: 'w1', kind: 'analyze', seq: 2 }); D.both(W, { who: 'w1', kind: 'info' }); D.job(W, 'done'); D.end(W, 'w1', 'j1');
D.both(W, { who: 'w1', kind: 'info' });
out.carriedNumberOnly = look(W, 'w1', 'A');
// carriedThenChanged: K1 이 적용된 뒤 또 바꿔 보냄(아직 서버에 닿지 않음)
W = D.world(); D.open(W, 'w1', 'A'); D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
D.both(W, { who: 'w1', kind: 'analyze' }); D.both(W, { who: 'w1', kind: 'info' }); D.job(W, 'done');
D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K5' } } }, 'K5');
D.end(W, 'w1', 'j1'); D.both(W, { who: 'w1', kind: 'info' });
out.carriedThenChanged = look(W, 'w1', 'A');
W = D.world(); D.open(W, 'w1', 'A');
D.user(W, 'w1', { t: 'change', change: { method: 'manual' } }, '[수동 값]만'); D.user(W, 'w1', { t: 'scale', scale: 's9' }, 'dpi'); D.drain(W);
out.neverSent = look(W, 'w1', 'A');
W = D.world(); D.open(W, 'w1', 'A'); D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
D.both(W, { who: 'w1', kind: 'analyze' }); D.both(W, { who: 'w1', kind: 'info' }); D.job(W, 'done');
D.user(W, 'w1', { t: 'change', change: { settings: { t: 'T6' } }, wait: true }, '숫자');
D.end(W, 'w1', 'j1'); D.both(W, { who: 'w1', kind: 'info' });
out.carriedWaiting = look(W, 'w1', 'A');
// noNumber: 규칙 밖에서 받은 장(snap 사건)
W = D.world(); D.open(W, 'w1', 'A'); D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
D.both(W, { who: 'w1', kind: 'analyze' }); D.job(W, 'done');
S.step(W.clients.w1, { t: 'snap', snap: require(process.env.RULES_PATH).toWire(D.Server.info(W.S, 'A')) });
out.noNumber = S.overlayOf(W.clients.w1, 'A');
W = D.world(); D.open(W, 'w1', 'A'); D.user(W, 'w1', { t: 'scale', scale: 's9' }, 'dpi'); D.drain(W);
out.noOverlay = look(W, 'w1', 'A');
// chain(RCK-01 의 순서): 분석 요청과 바로 나간 축척, 분석 답, j1 끝남, j1 의 끝, 사진 정보, 축척, j2 끝남, j2 의 끝
W = D.world(); D.open(W, 'w1', 'A');
D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
D.user(W, 'w1', { t: 'scale', scale: 's9' }, 'dpi');
D.srv(W, { who: 'w1', kind: 'analyze' });
D.rcv(W, { who: 'w1', kind: 'analyze' });
D.job(W, 'done');
D.drain(W);
out.chain = look(W, 'w1', 'A');
out.chainScale = W.S.images.A.scale;                         // 축척이 서버에 닿음
out.sentScale = sentScale;
""", extra_env={"RULES_PATH": os.path.join(ROOT, "tools", "sync_model", "rules.js")})
    idle = {"ov": None, "running": False, "poll": None, "wait": None, "chain": False, "exports": 0, "current": "A"}
    assert got["sent"] == idle
    assert got["sentNewFirst"] == got["sent"]
    assert got["notAnswered"] == dict(idle, ov={"k": "K1"}, running=True)
    assert got["changedAfter"] == dict(idle, ov={"method": "manual"})
    assert got["waiting"] == dict(idle, ov={"t": "T4"}, wait="A")
    assert got["carried"] == idle
    assert got["carriedNumberOnly"] == dict(idle, ov={"t": "T3"}, running=True)
    assert got["carriedThenChanged"] == dict(idle, ov={"k": "K5"}, running=True)
    assert got["neverSent"] == dict(idle, ov={"method": "manual"})
    assert got["carriedWaiting"] == dict(idle, ov={"t": "T6"}, wait="A")
    assert got["noNumber"] is None
    assert got["noOverlay"] == idle
    assert got["chain"] == idle
    assert got["sentScale"] == [True, True, True, True]        # rck 네 번 모두 축척이 누를 때 나가고 줄에 서지 않음(재수정 7차)
    assert got["chainScale"] == "s9"


def test_D7_D8_합류_검사가_찾은_순서의_규칙_쪽(tmp_path):
    """모든 순서 탐색기의 합류 검사(D7)와 새 사건(D8)이 찾아 메운 규칙을 한 걸음씩 봅니다.
      conflictView     409 판 번호 충돌의 state 가 더 새 rev 면 받아들이고 보입니다(view. R1·R10)
      chainCovered     이어 내보내기를 누르기 전에 보낸 내 더 새 요청이 오류로 버려진 변경을 다시 실어 가는 중이면 그 요청의
                       결과를 기다립니다(오류가 누르기 전에 닿든 뒤에 닿든 같게). [재수정 7차] 기다림은 서버가 합니다: 예약의 seqs 에
                       그 요청 번호를 싣고, 화면은 오류를 받아도 예약을 그만두지 않습니다(cap 없음)
      revertApplied    거절된 요청의 칸을 되돌린 값이 서버가 이미 적용한 번호의 것이면 보낼 설정으로 두지 않습니다
      releaseReverts   0.5초 기다림 때문에 미뤄 둔 거절은, 기다리던 숫자를 보내지 않고 그만둘 때 그 칸을 되돌리며 띄웁니다
      brokenLoad       사진 읽기 실패 답(state 'error')을 받으면 그 사진을 보는 사진으로 두지 않습니다(D8)"""
    got = run_js(tmp_path, r"""
const errs = (list) => pick(list, 'note', 'error').map((n) => [n.source, n.status === undefined ? null : n.status]);
// conflictView
let a = open({ rev: 2 });
let r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
let c = reply(a.st, r, { http: 409, error: { code: 'version_conflict' }, state: snap({ rev: 3, version: 4 }) });
out.conflictView = { views: pick(c, 'view').length, rev: S.revOf(a.st, 'p1') };
// chainCovered
a = open({ rev: 2 });
r = only(change(a.st, { k: 'K1' }), 'http', 'analyze');
reply(a.st, r, { http: 202, job_id: 'j1', version: 1 });
const r2 = only(change(a.st, { t: 'T3' }), 'http', 'analyze');
const exc = only(step(a.st, { t: 'export', payload: { images: ['p1'] }, ids: null, draft: null }), 'export');
c = step(a.st, { t: 'snap', snap: snap({ rev: 4, fails: [{ job_id: 'j1', rev: 4, error: { code: 'x' }, lost: { w1: r.body.seq }, by: ['w1'], since: 3, analyzed: true }] }) });
out.chainCovered = { errs: errs(c), seqs: exc.seqs["p1"] === r2.body.seq, stopped: S.stoppedOf(a.st, exc.key), caps: S.capsOf(a.st).length };
// revertApplied
a = open({ rev: 2 });
change(a.st, { t: 'T1' }, true);
only(step(a.st, { t: 'timer', draft: null }), 'http', 'analyze');          // 번호 2: t=T1
only(change(a.st, { k: 'K2' }), 'http', 'analyze');                        // 번호 4: t=T1 k=K2
step(a.st, { t: 'snap', snap: snap({ rev: 3, applied: { w1: 2 }, settings: { method: 'otsu', value: null, resolved: { k: 'k0', t: 'T1' } } }) });
const bad = only(change(a.st, { t: 'X3' }), 'http', 'analyze');            // 번호 6
c = reply(a.st, bad, { http: 400, error: { code: 'bad_settings' } });
out.revertApplied = { ov: ovOf(a.st), errs: errs(c) };
// releaseReverts
a = open({ rev: 2 });
only(change(a.st, { t: 'X1' }), 'http', 'analyze');                        // 번호 2
const k2 = only(change(a.st, { k: 'K2' }), 'http', 'analyze');             // 번호 4: t=X1 k=K2
change(a.st, { t: 'T3' }, true);
c = reply(a.st, k2, { http: 400, error: { code: 'bad_settings' } });
out.deferred = { errs: errs(c), ov: ovOf(a.st) };
c = step(a.st, { t: 'change', change: { method: 'manual' }, draft: null });  // [수동 값]만: 기다리던 숫자를 보내지 않음
out.releaseReverts = { errs: errs(c), ov: S.overlayOf(a.st, 'p1') };
// brokenLoad
a = open({ rev: 2 });
const ld = only(step(a.st, { t: 'select', id: 'p2' }), 'http', 'load');
c = reply(a.st, ld, { http: 200, state: 'error', error: { code: 'unreadable' } });
out.brokenLoad = { cmds: kinds(c), current: a.st.current, ready: S.viewReady(a.st) };
""")
    assert got["conflictView"] == {"views": 1, "rev": 3}
    assert got["chainCovered"] == {"errs": [["analyze", None]], "seqs": True, "stopped": False, "caps": 0}
    assert got["revertApplied"] == {"ov": {"k": "K2"}, "errs": [["analyze-request", 400]]}
    assert got["deferred"] == {"errs": [], "ov": {"t": "T3", "k": "K2"}}
    assert got["releaseReverts"] == {"errs": [["analyze-request", 400]], "ov": {"settings": {"t": "T3"}, "method": "manual"}}
    assert got["brokenLoad"] == {"cmds": [], "current": None, "ready": False}


# 다 처리하되 0.5초 타이머는 일으키지 않음(기다리는 숫자가 남는지 보려고). 명령 poll 로 묻기 시작한 작업을 차례대로 적습니다.
SETTLE = r"""
function settleNoTimer(W) {
  for (let guard = 0; guard < 200; guard += 1) {
    const m = W.net.find((x) => x.phase === 'req' || x.phase === 'ans');
    if (m) { if (m.phase === 'req') { D.srv(W, { who: m.who, kind: m.kind, id: m.id }); } else { D.rcv(W, { who: m.who, kind: m.kind, id: m.id }); } continue; }
    if (W.S.queue.length) { D.job(W, 'done'); continue; }
    const p = W.net.find((x) => x.phase === 'poll' && W.S.jobs[x.job].status !== 'queued');
    if (p) { D.end(W, p.who, p.job); continue; }
    break;
  }
}
function trackPolls(W) {
  const seen = [];
  const push = W.net.push.bind(W.net);
  W.net.push = (...xs) => { for (const x of xs) { if (x.phase === 'poll') { seen.push(x.who + ':' + x.job); } } return push(...xs); };
  return seen;
}
"""


def test_세_길_모두_실어_보낸_변경만_지우고_싣지_않은_변경은_남기며_빼면_지운다(tmp_path):
    """옛 시험 test_every_tracked_analysis_gets_the_overlay_number(test_app_sg_ui.py)는 분석 작업을 따라가는 세 곳(분석 요청,
    축척 작업, 사진 정보에서 찾은 작업)이 저마다 맞는 번호(sentGen·sentGenOf)를 주는지 글자로 봤습니다. 새 구조에는 그 번호가
    없고, 세 길 모두 묻는 작업은 사진 상태의 기다리는 작업 하나이며 끝난 뒤 받은 사진 상태의 applied 로만 판정합니다(R4·R7).
    그래서 같은 뜻을 끝 상태로 봅니다. 세 길마다 K1 을 실어 보내고, 작업이 도는 동안 싣지 않은 변경을 합니다.
      none     싣지 않은 변경이 없음 → 보낼 설정 없음
      picked   [수동 값]만 고름(값을 기다림. 보내지 않음) → 그것만 남음
      waiting  숫자 칸에 쳐서 0.5초를 기다리는 중 → 그 숫자와 기다림이 남음
    세 길: analyze(분석 요청의 답으로 작업을 앎), scale(축척 요청의 답으로 축척 작업을 알고, 그 작업이 도는 동안 보낸 K1 이 그
    작업을 밀어내고 축척을 이어 실음. [재수정 3차 (ㄱ)] 예전에는 K1 을 보낸 뒤 누른 축척이 바로 나가 K1 의 작업을 밀어냈으나, 이제
    축척은 그 사진의 분석 요청·작업이 답을 기다리는 동안 줄에 서므로 축척을 먼저 누르는 차례로 봅니다. 설정 분석은 줄 밖이라 바로 나감),
    info(분석 요청 뒤의 사진 상태 물음을 잃어 작업을 몰랐다가 연결이 돌아와 받은 사진 상태에서 찾음).
    끝으로 남은 변경이 있는 사진을 목록에서 빼면 그 사진의 변경이 지워집니다(R14)."""
    got = run_js(tmp_path, DRIVE + SETTLE + r"""
function unsentChange(W, kind) {
  if (kind === 'picked') { D.user(W, 'w1', { t: 'change', change: { method: 'manual' }, draft: null }, '[수동 값]만'); }
  if (kind === 'waiting') { D.user(W, 'w1', { t: 'change', change: { settings: { t: 'T7' } }, wait: true }, '숫자'); }
}
function run(path, kind) {
  const W = D.world(); D.open(W, 'w1', 'A');
  const polls = trackPolls(W);
  if (path === 'scale') {
    D.user(W, 'w1', { t: 'scale', scale: 's9' }, 'dpi');
    D.both(W, { who: 'w1', kind: 'scale' });
    D.both(W, { who: 'w1', kind: 'info' });
  }
  D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
  if (path === 'analyze') {
    D.both(W, { who: 'w1', kind: 'analyze' });
    D.both(W, { who: 'w1', kind: 'info' });
  } else if (path === 'scale') {
    D.both(W, { who: 'w1', kind: 'analyze' });
    D.both(W, { who: 'w1', kind: 'info' });
  } else {
    D.both(W, { who: 'w1', kind: 'analyze' });
    D.srv(W, { who: 'w1', kind: 'info' });
    D.lose(W, { who: 'w1', kind: 'info' });
    const before = W.clients.w1.images.A.poll;
    D.online(W, 'w1');
    D.both(W, { who: 'w1', kind: 'info' });
    if (before !== null || W.clients.w1.images.A.poll === null) { throw new Error('사진 정보에서 찾은 길이 아닙니다'); }
  }
  const running = S.running(W.clients.w1, 'A');
  unsentChange(W, kind);
  settleNoTimer(W);
  return { W: W, polls: polls, running: running };
}
for (const path of ['analyze', 'scale', 'info']) {
  for (const kind of ['none', 'picked', 'waiting']) {
    const r = run(path, kind);
    out[path + ':' + kind] = Object.assign(look(r.W, 'w1', 'A'), { polls: r.polls, runningWhileChanged: r.running });
  }
}
// 남은 변경이 있는 사진을 뺌
const r = run('analyze', 'picked');
D.user(r.W, 'w1', { t: 'remove', id: 'A' }, '목록에서 빼기');
D.both(r.W, { who: 'w1', kind: 'remove' });
out.removed = { ov: S.overlayOf(r.W.clients.w1, 'A'), unsent: S.unsent(r.W.clients.w1, null) };
""")
    idle = {"ov": None, "running": False, "poll": None, "wait": None, "chain": False, "exports": 0, "current": "A",
            "runningWhileChanged": True}
    left = {"none": {}, "picked": {"ov": {"method": "manual"}}, "waiting": {"ov": {"t": "T7"}, "wait": "A"}}
    # scale: 축척 답의 작업(j1)을 묻다가 K1 이 밀어낸 작업(j2, 축척을 이어 실음)을 묻습니다
    polls = {"analyze": ["w1:j1"], "scale": ["w1:j1", "w1:j2"], "info": ["w1:j1"]}
    for path in ("analyze", "scale", "info"):
        for kind in ("none", "picked", "waiting"):
            assert got[path + ":" + kind] == dict(idle, polls=polls[path], **left[kind]), (path, kind)
    assert got["removed"] == {"ov": None, "unsent": []}


def test_축척_답과_분석_답의_차례가_바뀌어도_묻는_작업은_사진_상태의_기다리는_작업_하나다(tmp_path):
    """옛 시험 test_late_scale_answer_does_not_take_over_a_newer_job(FUNC2-01)은 putScale 의 jobBefore/jobNow 를 떼어 돌렸습니다.
    축척 요청의 답을 기다리는 동안 서버가 뒤에 받은 분석 요청이 축척 작업(j1)을 밀어내면(j2), 늦게 온 축척 답의 작업
    번호로 묻기 시작하면 안 됩니다. 새 규칙은 답에 든 작업 번호로 묻지 않고, 답마다 사진 상태를 받아 그 기다리는 작업 하나만
    묻습니다(R7). 축척 답이 늦게 오든(analyze: 목록 물음으로 j2 를 먼저 앎) 먼저 오든(scale 먼저) 묻기 시작한 작업은 j2 하나이고 끝 상태가 같습니다.
    [재수정 4차 (나)] 내 분석 요청은 보낸 축척의 답·사진 상태를 받은 뒤에 나가므로(사진마다 한 줄), 축척 작업을 밀어내는 분석은
    다른 창(w2)이 보냅니다(예전에는 같은 화면이 축척 답을 받기 전에 분석을 보냈음)."""
    got = run_js(tmp_path, DRIVE + SETTLE + r"""
function run(first) {
  const W = D.world(); D.open(W, 'w1', 'A'); D.open(W, 'w2', 'A');
  const polls = trackPolls(W);
  D.user(W, 'w1', { t: 'scale', scale: 's9' }, 'dpi');
  D.user(W, 'w2', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
  D.srv(W, { who: 'w1', kind: 'scale' });
  const after = [];
  if (first === 'analyze') {                     // 축척 답이 다른 창의 분석이 서버에 닿은 뒤에 화면에 닿음(늦은 축척 답)
    D.srv(W, { who: 'w2', kind: 'analyze' });
    D.rcv(W, { who: 'w1', kind: 'scale' });
  } else {                                       // 축척 답이 먼저 닿고, 뒤따르는 사진 정보 물음보다 다른 창의 분석이 먼저 서버에 닿음
    D.rcv(W, { who: 'w1', kind: 'scale' });
    D.srv(W, { who: 'w2', kind: 'analyze' });
  }
  const pending = W.S.images.A.pending.job_id;
  D.both(W, { who: 'w1', kind: 'info' });
  after.push(W.clients.w1.images.A.poll);
  D.drain(W);
  return { pending: pending, polls: polls.filter((p) => p.indexOf('w1:') === 0), after: after, end: look(W, 'w1', 'A'),
    shown: S.shown(W.clients.w1, 'A') };
}
out.late = run('analyze');
out.early = run('scale');
""")
    idle = {"ov": None, "running": False, "poll": None, "wait": None, "chain": False, "exports": 0, "current": "A"}
    for name in ("late", "early"):
        assert got[name]["pending"] == "j2", name
        assert got[name]["polls"] == ["w1:j2"], name
        assert got[name]["after"] == ["j2"], name
        assert got[name]["end"] == idle, name
    assert got["late"]["shown"] == got["early"]["shown"]


def test_오류_알림_명령에는_늘_사진_번호가_있다(tmp_path):
    """오류 글은 그 사진 번호와 함께 적혀야 그 사진을 빼면 함께 지워집니다(검증 V2-02). 옛 시험(test_app_finish_fixes.py
    test_V2_02)은 startAnalysis·trackAnalysis 안의 reportError 글자를 봤습니다. 새 구조에서 분석·축척·빼기·편집·이어 내보내기의
    오류 글은 규칙의 명령 note 로 나오므로, 그 명령마다 사진 번호(id)가 있는지 봅니다. 보내지 않은 설정 때문에 막힌 내보내기
    (export-unsent)는 사진 여럿의 글이라 번호 목록(ids)을 싣습니다."""
    got = run_js(tmp_path, DRIVE + r"""
const notes = [];
function keep(W) { for (const n of W.notes) { if (n.what === 'error') { notes.push(n); } } }
let W = D.world(); D.open(W, 'w1', 'A');
// 작업 오류 + 이어 내보내기를 그만둠
D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
D.both(W, { who: 'w1', kind: 'analyze' }); D.both(W, { who: 'w1', kind: 'info' });
D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, '내보내기');
D.both(W, { who: 'w1', kind: 'export' });                 // [재수정 6차] 예약이 j1 에 핀
D.job(W, 'error'); D.end(W, 'w1', 'j1'); D.both(W, { who: 'w1', kind: 'info' });
D.ends(W, 'w1');                                          // 예약이 export_chain 으로 끝남 → 화면 밖이 chain 사건을 넣음
keep(W);
// 분석 요청 거절(400)과 끊김(0)
W = D.world(); D.open(W, 'w1', 'A');
D.user(W, 'w1', { t: 'change', change: { settings: { bad: 1 } } }, '받지 않는 값');
D.both(W, { who: 'w1', kind: 'analyze' });
D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K2' } } }, 'K2');
D.lose(W, { who: 'w1', kind: 'analyze' });
keep(W);
// 빼기 거절(기다리는 분석이 있음). [재수정 3차 (ㄱ)] 내 분석이 답을 기다리는 동안 누른 빼기는 줄에 서므로, 다른 창(w2)이 시작한
// 분석을 내 창이 아직 모를 때 뺍니다
W = D.world(); D.open(W, 'w1', 'A'); D.open(W, 'w2', 'A');
D.user(W, 'w2', { t: 'change', change: { settings: { k: 'K1' } } }, 'w2 K1');
D.both(W, { who: 'w2', kind: 'analyze' });
D.user(W, 'w1', { t: 'remove', id: 'A' }, '목록에서 빼기');
D.both(W, { who: 'w1', kind: 'remove' });
keep(W);
// 다른 창이 판 번호를 올린 뒤의 축척·편집(409 version_conflict)
W = D.world(); D.open(W, 'w1', 'A'); D.open(W, 'w2', 'A');
D.user(W, 'w2', { t: 'edit', body: { exclude: [1] } }, 'w2 편집'); D.drain(W);
D.user(W, 'w1', { t: 'scale', scale: 's9' }, 'dpi'); D.both(W, { who: 'w1', kind: 'scale' });
D.user(W, 'w2', { t: 'edit', body: { exclude: [3] } }, 'w2 편집'); D.both(W, { who: 'w2', kind: 'edit' });
D.user(W, 'w1', { t: 'edit', body: { exclude: [2] } }, 'w1 편집'); D.both(W, { who: 'w1', kind: 'edit' });
keep(W);
out.notes = notes.map((n) => ({ source: n.source, id: n.id === undefined ? null : n.id, ids: n.ids || null }));
""")
    sources = {n["source"] for n in got["notes"]}
    assert sources >= {"analyze", "export-chain", "analyze-request", "remove", "scale", "edit"}, sources
    for note in got["notes"]:
        assert note["id"] == "A", note


def test_이어_내보내기는_도는_중을_먼저_보고_두_갈래_모두_누를_때의_payload_로_낸다(tmp_path):
    """옛 시험 test_R2_01·test_R2_03(test_app_finish_fixes.py)과 SG 정의 시험(test_app_sg_lines.py)이 startExport·dropExportAfter
    안의 글자 차례로 보던 뜻을 규칙에서 봅니다. [재수정 6차] 화면은 누를 때 바로 예약을 보내고 서버가 내용을 정합니다.
      both     분석이 도는 중이면서 숫자 칸도 기다리는 중: [재수정 6차] 기다리던 숫자를 누를 때 보냄(누르기 전에 친 값은 내보내기에
               듦. 알림 export-after-analysis). 예전(검증 R2-01)에는 보내지 않았음. [재수정 7차] 그 요청 번호를 예약의 seqs 에 싣고
               cap 은 세우지 않음(after 거짓. 서버가 창마다 차례로 받아 그 번호로 정함. 재수정 6차까지는 늦은 cap 을 보냄)
      running  도는 중 → 누를 때의 payload 로 바로 예약을 보냄
      waiting  숫자 기다림 → 그 숫자를 보내고 누를 때의 payload 로 예약을 보냄
      again    숫자 기다림 → P1 로 누름 → 도는 사이 P2 로 다시 누름 → [재수정 6차] 두 번 내보냄(R4-04: 예전에는 다시 누른 것을 받지
               않았는데, 앞 내보내기의 답이 누름 앞에 닿았는지에 따라 한 번·두 번으로 갈렸음). 둘 다 누를 때의 내용(T2)
      dropped  보던 사진의 기다리던 분석이 오류로 끝남 → 서버가 예약을 그만두고(작업 오류 export_chain) 화면 밖이 chain 사건을 넣어
               알림(export-chain)이 그 사진 번호와 함께 나옴(검증 R2-03)"""
    got = run_js(tmp_path, DRIVE + r"""
const P1 = { imageIds: null, definition: 'sg' };
const P2 = { imageIds: null, definition: 'feret' };
// both
let W = D.world(); D.open(W, 'w1', 'A');
D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
D.both(W, { who: 'w1', kind: 'analyze' }); D.both(W, { who: 'w1', kind: 'info' });
D.user(W, 'w1', { t: 'change', change: { settings: { t: 'T2' } }, wait: true }, '숫자');
const sentBefore = W.net.filter((m) => m.kind === 'analyze').length;
D.user(W, 'w1', { t: 'export', payload: P1, ids: null }, '내보내기');
out.both = { toast: W.notes.filter((n) => n.what === 'toast').map((n) => n.source), wait: S.waitOf(W.clients.w1),
  sent: W.net.filter((m) => m.kind === 'analyze').length - sentBefore, after: Boolean(S.exportAfterOf(W.clients.w1)),
  seqs: W.notes.filter((n) => n.c === 'export').map((n) => [n.hold, n.seqs.A === W.net.filter((m) => m.kind === 'analyze').slice(-1)[0].body.seq]) };
// 규칙이 낸 내보내기 명령의 payload 를 적어 둡니다
let payloads = [];
const realStep = D.Client.step;
D.Client.step = (st, ev) => { const c = realStep(st, ev); for (const x of c) { if (x.c === 'export') { payloads.push(x.payload); } } return c; };
// running: 끝나면 내보냄
W = D.world(); D.open(W, 'w1', 'A');
D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
D.both(W, { who: 'w1', kind: 'analyze' }); D.both(W, { who: 'w1', kind: 'info' });
payloads = [];
D.user(W, 'w1', { t: 'export', payload: P1, ids: null }, '내보내기');
D.drain(W);
out.running = payloads;
// waiting: 숫자를 보내고 그 분석이 끝나면 내보냄(한 번 누름. 다시 누르는 경우는 아래 again)
W = D.world(); D.open(W, 'w1', 'A');
D.user(W, 'w1', { t: 'change', change: { settings: { t: 'T2' } }, wait: true }, '숫자');
payloads = [];
D.user(W, 'w1', { t: 'export', payload: P1, ids: null }, '내보내기');
const toast = W.notes.filter((n) => n.what === 'toast').map((n) => n.source);
const sent = W.net.filter((m) => m.kind === 'analyze').map((m) => m.body.settings);
D.drain(W);
out.waiting = { toast: toast, sent: sent, payloads: payloads, after: S.exportAfterOf(W.clients.w1) };
// again: 숫자를 기다리는 중에 P1 로 누르고, 그 분석이 도는 사이 정의를 바꿔 P2 로 다시 누름 → [재수정 4차] 다시 누른 것은 받지 않고
// 알림(export-again)을 띄움. 앞서 누른 P1 하나만 내보냄(예전 review-02 의 '나중 것이 이김'은 앞 것이 이미 나갔는지에 따라 갈렸음)
W = D.world(); D.open(W, 'w1', 'A');
D.user(W, 'w1', { t: 'change', change: { settings: { t: 'T2' } }, wait: true }, '숫자');
payloads = [];
D.user(W, 'w1', { t: 'export', payload: P1, ids: null }, '내보내기(P1)');
const againFrom = W.notes.length;
D.user(W, 'w1', { t: 'export', payload: P2, ids: null }, '다시 내보내기(P2)');
const againNotes = W.notes.slice(againFrom).map((n) => n.c + ':' + (n.source || ''));
D.drain(W);
out.again = { payloads: payloads.slice(), exports: W.notes.filter((n) => n.c === 'export').length, after: S.exportAfterOf(W.clients.w1),
  notes: againNotes, done: D.exports(W).map((e) => e.items || e.error) };
// dropped
W = D.world(); D.open(W, 'w1', 'A');
D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
D.both(W, { who: 'w1', kind: 'analyze' }); D.both(W, { who: 'w1', kind: 'info' });
D.user(W, 'w1', { t: 'export', payload: P1, ids: null }, '내보내기');
D.both(W, { who: 'w1', kind: 'export' });
D.job(W, 'error'); D.end(W, 'w1', 'j1');
const before = W.notes.length;
D.both(W, { who: 'w1', kind: 'info' });
D.ends(W, 'w1');
out.dropped = { notes: W.notes.slice(before).filter((n) => n.what === 'error').map((n) => [n.source, n.id]),
  after: S.exportAfterOf(W.clients.w1), exports: W.notes.filter((n) => n.c === 'export').length,
  done: D.exports(W).map((e) => e.error || 'ok') };
""", extra_env={"RULES_PATH": os.path.join(ROOT, "tools", "sync_model", "rules.js")})
    assert got["both"] == {"toast": ["export-after-analysis"], "wait": None, "sent": 1, "after": False, "seqs": [[[], True]]}
    assert got["running"] == [{"imageIds": None, "definition": "sg"}]
    assert got["waiting"] == {"toast": ["export-after-analysis"], "sent": [{"t": "T2"}],
                              "payloads": [{"imageIds": None, "definition": "sg"}], "after": None}
    assert got["dropped"] == {"notes": [["analyze", "A"], ["export-chain", "A"]], "after": None, "exports": 1,
                              "done": ["export_chain"]}
    t2 = ['A:["otsu",null,"k0","T2","s0",0]']
    assert got["again"] == {"payloads": [{"imageIds": None, "definition": "sg"}, {"imageIds": None, "definition": "feret"}],
                            "exports": 2, "after": None, "notes": ["export:", "note:export-after-running"],
                            "done": [t2, t2]}, got["again"]


def test_축척_요청의_본문은_서버가_읽는_꼴로_맨_위에_싣는다(tmp_path):
    """진짜 서버의 PUT /scale 은 method·dpi·points·real_length_mm·from 을 본문 맨 위에서 읽습니다(session.build_scale). 규칙은
    화면이 준 축척 본문을 그대로 펼치고 base_version·client·opened 를 보탭니다. 서버 모형의 축척 표(낱말 하나)는 scale 에 둡니다."""
    got = run_js(tmp_path, r"""
let a = open({ rev: 2, opened: 3 });
out.dpi = only(step(a.st, { t: 'scale', scale: { method: 'dpi', dpi: 300 } }), 'http', 'scale').body;
a = open({ rev: 2, opened: 3 });
out.points = only(step(a.st, { t: 'scale', scale: { method: 'points', points: [[0, 0], [3, 4]], real_length_mm: 5 } }), 'http', 'scale').body;
a = open({ rev: 2, opened: 3 });
out.token = only(step(a.st, { t: 'scale', scale: 's9' }), 'http', 'scale').body;
""")
    assert got["dpi"] == {"method": "dpi", "dpi": 300, "base_version": 1, "client": "w1", "opened": 3}
    assert got["points"] == {"method": "points", "points": [[0, 0], [3, 4]], "real_length_mm": 5, "base_version": 1,
                             "client": "w1", "opened": 3}
    assert got["token"] == {"scale": "s9", "base_version": 1, "client": "w1", "opened": 3}


# ---------------------------------------------------------------------------
# 재수정 1차(2026-12-12): 독립 검증이 찾은 순서. 경우마다 고치기 전 sync.js 에서 실패하는 것을 먼저 보았습니다
# (docs/PHASE4_PLAN.md 24.12).
# ---------------------------------------------------------------------------

def test_SUITE01_편집_되돌리기의_409_가_작업_끝보다_먼저_닿아도_이어_내보내기가_끝난다(tmp_path):
    """되돌리기(또는 물체 빼기) → [분석] → [내보내기](도는 중이라 걸어 둠) → 분석 202 → 사진 정보(기다리는 작업 j1) → 서버에서 j1
    이 끝남 → 서버가 옛 판의 되돌리기를 409 로 거절. 서버 쪽 차례는 같고, 화면에 409 가 작업 끝(jobEnd)보다 먼저 닿든(edit) 나중에
    닿든(job) 이어 내보내기가 한 번 나가고 걸어 둔 것이 남지 않아야 합니다. 고치기 전에는 409 갈래가 settle 을 부르지 않아 edit 차례에서
    내보내기 0, 걸어 둔 것이 남았습니다(검증 SUITE-01).
    [재수정 3차 (ㄷ)] 되돌릴(다시 할) 것이 없으면 되돌리기·다시 하기를 보내지 않으므로, 먼저 분석 전 사진의 축척을 바꿔(기록 한 칸)
    되돌릴 것을, 그것을 되돌려 다시 할 것을 만듭니다. 서버는 판 번호가 오른 뒤에 받은 옛 판의 요청을 409(version_conflict)로 거절합니다."""
    got = run_js(tmp_path, DRIVE + r"""
function catchUp(W, who) {
  D.tick(W, who);
  if (W.net.some((m) => m.who === who && m.phase === 'req' && m.kind === 'info')) { D.both(W, { who: who, kind: 'info' }); }
}
function run(kind, first) {
  const W = D.world({ analyzedA: false }); D.open(W, 'w1', 'A'); D.open(W, 'w2', 'A');
  if (kind !== 'edit') { D.user(W, 'w1', { t: 'scale', scale: 's9' }, 'dpi'); D.drain(W); }
  if (kind === 'redo') { D.user(W, 'w1', { t: 'undo' }, 'undo'); D.drain(W); }
  catchUp(W, 'w2');
  D.user(W, 'w1', kind === 'undo' ? { t: 'undo' } : kind === 'redo' ? { t: 'redo' } : { t: 'edit', body: {} }, kind);
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, '내보내기');
  // [재수정 4차 (나)] 내 [분석]은 보낸 되돌리기의 답 뒤에 나가므로, 되돌리기보다 먼저 서버에 닿는 분석은 다른 창(w2)이 보냅니다(j1).
  // busy: 되돌리기가 j1 이 도는 중에 닿아 409 busy(그 장으로 w1 이 j1 을 따라감, 409 가 작업 끝보다 먼저). job: j1 이 끝난 뒤에 닿아
  // 409 version_conflict(작업 끝이 409 보다 먼저)
  D.user(W, 'w2', { t: 'analyze' }, '다른 창 분석');
  D.both(W, { who: 'w2', kind: 'analyze' });
  if (first === 'job') { D.job(W, 'done'); }
  const r = D.srv(W, { who: 'w1', kind: kind });
  D.rcv(W, { who: 'w1', kind: kind });
  if (first !== 'job') { D.job(W, 'done'); }
  D.drain(W);
  const l = look(W, 'w1', 'A');
  return { http: r.http, exports: l.exports, chain: l.chain, running: l.running };
}
for (const kind of ['undo', 'redo', 'edit']) {
  for (const first of ['busy', 'job']) { out[kind + '-' + first] = run(kind, first); }
}
""")
    for key, r in got.items():
        assert r == {"http": 409, "exports": 1, "chain": False, "running": False}, (key, r)


def test_func1_D4_빼기_409_가_A_로_돌아와_읽는_중에_닿아도_친_숫자를_보낸다(tmp_path):
    """숫자(0.5초 기다림) → 빼기(답 붙잡음) → B 고름 → A 고름 → 빼기 409. 409 가 닿는 때가 A 에서(onA)·B 에서(onB)·A 로 돌아와
    다 읽은 뒤(backReady)·A 로 돌아와 읽는 중(backLoading) 어느 것이든 친 숫자를 실은 분석 요청이 나가고, 끝에 보내지 않은 변경·
    기다리는 표시가 없습니다. 고치기 전에는 backLoading 에서 보내지 않았습니다(검증 func-1. D4 의 셋째 순서)."""
    got = run_js(tmp_path, r"""
function openTwo() {
  const st = S.create(ME, RECIPE);
  for (const id of ['p2', 'p1']) {
    const load = only(step(st, { t: 'select', id }), 'http', 'load');
    const ask = only(reply(st, load, { http: 200, state: 'done' }), 'http', 'info');
    reply(st, ask, info({ id, rev: 2 }));
  }
  return st;
}
function run(variant) {
  const st = openTwo();
  const sent = [];
  const keep = (list) => { for (const c of pick(list, 'http', 'analyze')) { sent.push(c.body.settings); } return list; };
  keep(change(st, { thin_iterations: 3 }, true));
  const rm = only(step(st, { t: 'remove', id: 'p1' }), 'http', 'remove');
  const r409 = () => keep(reply(st, rm, { http: 409, error: { code: 'busy' } }));
  if (variant === 'onA') { r409(); }
  const toB = keep(step(st, { t: 'select', id: 'p2' }));
  const ldB = pick(toB, 'http', 'load')[0];
  if (ldB) { const a = only(reply(st, ldB, { http: 200, state: 'done' }), 'http', 'info'); keep(reply(st, a, info({ id: 'p2', rev: 2 }))); }
  if (variant === 'onB') { r409(); }
  const toA = keep(step(st, { t: 'select', id: 'p1' }));
  const ldA = pick(toA, 'http', 'load')[0];
  if (variant === 'backLoading') { r409(); }
  if (ldA) { const a = only(reply(st, ldA, { http: 200, state: 'done' }), 'http', 'info'); keep(reply(st, a, info({ id: 'p1', rev: 2 }))); }
  if (variant === 'backReady') { r409(); }
  if (S.waitOf(st)) { keep(step(st, { t: 'timer', draft: null })); }
  return { sent: sent, unsent: S.unsent(st, null), waiting: S.waiting(st, 'p1'), wait: S.waitOf(st) };
}
for (const v of ['onA', 'onB', 'backReady', 'backLoading']) { out[v] = run(v); }
""")
    for variant, r in got.items():
        assert r == {"sent": [{"thin_iterations": 3}], "unsent": [], "waiting": False, "wait": None}, (variant, r)


def test_func2_답을_잃은_분석_축척_뒤의_이어_내보내기는_다시_물은_뒤에_끝난다(tmp_path):
    """분석(설정 단추) 또는 축척을 보내고 [내보내기](도는 중이라 걸어 둠) → 서버는 받았는데 답을 잃음(http 0) → 연결이 돌아와 다시
    물음. 잃은 답이 [내보내기]보다 먼저 닿든(before) 뒤에 닿든(after) 걸어 둔 것이 다시 물을 때까지 남고, 다시 물은 뒤 한 번
    내보냅니다. 요청이 서버에 닿지 못한 경우(reqLost)도 끝이 같습니다(내보냄 한 번). 고치기 전에는 after 에서 걸어 둔 것을 말없이
    거둬 내보냄 0 이었습니다(검증 func-2. 24.9 #13 을 남은 위험에서 뺌).
    [재수정 7차] 화면은 걸어 두지 않고(cap 없음. chainKept 거짓) 누를 때 예약을 보내며, 서버가 그 예약을 꼭 한 번 끝냅니다(done: 서버에서
    끝난 내보내기 하나, 오류 없음). 재수정 6차까지는 늦은 cap 을 다시 물은 뒤에 보냈습니다."""
    got = run_js(tmp_path, DRIVE + r"""
function run(kind, when, where) {
  const W = D.world(); D.open(W, 'w1', 'A');
  if (kind === 'analyze') { D.user(W, 'w1', { t: 'change', change: { settings: { thin_iterations: 3 } }, wait: false }, '세기 3'); }
  else { D.user(W, 'w1', { t: 'scale', scale: 's9' }, 'dpi'); }
  if (where === 'ans') { D.srv(W, { who: 'w1', kind: kind }); }
  if (when === 'before') { D.lose(W, { who: 'w1', kind: kind }); }
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, '내보내기');
  if (when === 'after') { D.lose(W, { who: 'w1', kind: kind }); }
  const mid = look(W, 'w1', 'A');
  D.online(W, 'w1');
  D.drain(W);
  const l = look(W, 'w1', 'A');
  return { chainKept: mid.chain, exports: l.exports, chain: l.chain, running: l.running,
    chainNotes: W.notes.filter((n) => n.who === 'w1' && n.source === 'export-chain').length,
    done: D.exports(W).map((e) => e.error || 'ok') };
}
for (const kind of ['analyze', 'scale']) {
  for (const when of ['before', 'after']) {
    for (const where of ['ans', 'req']) { out[kind + '-' + when + '-' + where] = run(kind, when, where); }
  }
}
""")
    for key, r in got.items():
        assert r == {"chainKept": False, "exports": 1, "chain": False, "running": False, "chainNotes": 0, "done": ["ok"]}, (key, r)


# 검증 func-8: 보이는 차이가 있는데 상설 시험을 모두 지나던 변종(S05·S10·S15·S19·S24)을 잡는 경우. 경우마다 그 변종을 넣은
# sync.js 사본에서 실패하는 것을 보았습니다(docs/PHASE4_PLAN.md 24.12)
FUNC8 = r"""
const ERR400 = { code: 'bad_settings', message: '받을 수 없는 값입니다.' };
/* R6(S05): 도는 중(요청이 가는 중·서버에서 기다리는 중)에는 받지 않은 변경이 있어도 흐리게 하지 않음 */
{
  const a = open({ rev: 2 });
  const r = only(change(a.st, { k: 'k9' }), 'http', 'analyze');
  const flying = S.waiting(a.st, 'p1');
  const ask = only(reply(a.st, r, { http: 202, job_id: 'j1', version: 1 }), 'http', 'info');
  reply(a.st, ask, info({ rev: 3, pending: pending({ settings: Object.assign(clone(BASE), { resolved: { k: 'k9', t: 't0' } }) }),
    seen: { w1: r.body.seq } }));
  out.R6 = { flying: flying, pendingRunning: S.running(a.st, 'p1'), pendingWaiting: S.waiting(a.st, 'p1'), ov: ovOf(a.st) };
}
/* R11(S10)·func-10: 축척 요청이 가는 중의 [내보내기]는 바로 예약을 보내고('끝나면 내보냅니다' 알림), 축척이 409·400 으로 거절되면
   그 예약을 글과 함께 그만둠(내보내지 않음). [재수정 7차] 그만두는 것은 서버입니다(마지막 축척 요청 거절 'srej:번호' 로 예약을 한 번
   export_chain. hold·cap 없음): 화면은 거절 답으로 스스로 그만두지 않고(backNote 0), 서버의 끝(chain 사건)을 받아 글을 띄움 */
for (const http of [409, 400]) {
  const a = open({ rev: 2 });
  const sc = only(step(a.st, { t: 'scale', scale: { method: 'dpi', dpi: 300 } }), 'http', 'scale');
  const press = step(a.st, { t: 'export', payload: { images: ['p1'] }, draft: null });
  const res = http === 409 ? { http: 409, error: { code: 'version_conflict' }, state: snap({ rev: 3, version: 2 }) } : { http: 400, error: ERR400 };
  const back = reply(a.st, sc, res);
  const backNote = pick(back, 'note', 'error').filter((n) => n.source === 'export-chain').length;
  const ch = step(a.st, { t: 'chain', id: 'p1', job: 'srej:1', key: only(press, 'export').key });
  out['R11_' + http] = { pressExports: pick(press, 'export').length, pressToast: pick(press, 'note', 'toast').map((n) => n.source),
    pressHold: only(press, 'export').hold, exports: pick(back.concat(ch), 'export').length, backNote: backNote,
    chainNote: pick(ch, 'note', 'error').filter((n) => n.source === 'export-chain').map((n) => n.id),
    chain: Boolean(S.exportAfterOf(a.st)), stopped: S.stoppedOf(a.st, only(press, 'export').key),
    capAbort: pick(back.concat(ch), 'http', 'cap').map((c) => c.body.abort), okNext: only(step(a.st, { t: 'export', payload: { images: ['p1'] }, draft: null }), 'export').ok };
}
/* R16(S15): 숫자를 친 뒤(0.5초 기다림) 그 칸을 비우면 보낼 것이 없으므로 기다림이 없어지고, 타이머가 와도 분석 요청이 없음 */
{
  const a = open({ rev: 2 });
  change(a.st, { t: 'T3' }, true);
  const waited = S.waitOf(a.st);
  step(a.st, { t: 'clearSetting', key: 't' });
  const wait = S.waitOf(a.st);
  const t = step(a.st, { t: 'timer', draft: null });
  out.R16 = { waited: waited, wait: wait, timerAnalyze: pick(t, 'http', 'analyze').length, ov: ovOf(a.st) };
}
/* D4(S19): 숫자(0.5초 기다림) → 빼기(답 붙잡음) → [분석](숫자를 보냄) → 빼기 409. 숫자는 이미 나갔으므로 다시 기다리지 않고,
   타이머가 와도 같은 값을 또 보내지 않음 */
{
  const a = open({ rev: 2 });
  change(a.st, { t: 'T3' }, true);
  const rm = only(step(a.st, { t: 'remove', id: 'p1' }), 'http', 'remove');
  const an = pick(step(a.st, { t: 'analyze', draft: null }), 'http', 'analyze');
  if (an[0]) { reply(a.st, an[0], { http: 202, job_id: 'j1', version: 1 }); }
  reply(a.st, rm, { http: 409, error: { code: 'busy' } });
  const wait = S.waitOf(a.st);
  const t = wait ? step(a.st, { t: 'timer', draft: null }) : [];
  out.D4 = { analyzeOnClick: an.length, wait: wait, timerAnalyze: pick(t, 'http', 'analyze').length };
}
/* D2(S24): [수동 값] 120(요청 1, 202) → Otsu(요청 2) → 요청 2 가 400. 요청 1 이 아직 적용되기 전에도 [수동 값]의 값 120 이
   보이고(앞 요청이 실은 값으로 되살림), 적용된 뒤에도 같음 */
{
  const a = open({ rev: 2 });
  const r1 = only(step(a.st, { t: 'change', change: { method: 'manual', value: 120 }, draft: null }), 'http', 'analyze');
  reply(a.st, r1, { http: 202, job_id: 'j1', version: 1 });
  const r2 = only(step(a.st, { t: 'change', change: { method: 'otsu' }, draft: null }), 'http', 'analyze');
  reply(a.st, r2, { http: 400, error: ERR400 });
  const sh = S.shown(a.st, 'p1');
  const before = { method: sh.method, value: sh.value };
  step(a.st, { t: 'snap', snap: snap({ rev: 4, version: 2, settings: { method: 'manual', value: 120, resolved: { k: 'k0', t: 't0' } },
    applied: { w1: r1.body.seq }, seen: { w1: r2.body.seq } }) });
  const sh2 = S.shown(a.st, 'p1');
  out.D2 = { beforeApply: before, afterApply: { method: sh2.method, value: sh2.value }, unsent: S.unsent(a.st, null) };
}
"""


def test_func8_보이는_차이가_있는_변종을_잡는_경우들(tmp_path):
    """R6·R11(func-10 포함)·R16·D4·D2 의 보이는 끝을 단언합니다. 검증 func-8 의 변종 S05·S10·S15·S19·S24 에서 각각 실패합니다."""
    got = run_js(tmp_path, FUNC8)
    assert got["R6"] == {"flying": False, "pendingRunning": True, "pendingWaiting": False, "ov": {"k": "k9"}}, got["R6"]
    # [재수정 3차 (ㅂ) R2-05] 축척 요청의 답만 기다리면 '앞서 누른 작업이 끝나면 이어서 내보냅니다.'(export-after-line)
    for http in (409, 400):
        # [재수정 7차] 예약은 누를 때 hold 없이 나가고, 축척이 거절되면 서버가 그 예약을 그만둠(파일 없음). 화면은 그 끝을 받아 글을
        # 띄우고 그 예약을 그만둔 것으로 적으며, 다음 누름에 그 오류를 실어(ok) 서버가 다시 막지 않게 함. 서버 쪽은
        # test_app_sync_api.py 의 test_R7_보던_사진의_마지막_축척_요청이_거절됐으면_… 이 봅니다
        assert got["R11_%d" % http] == {"pressExports": 1, "pressToast": ["export-after-line"], "pressHold": [],
                                        "exports": 0, "backNote": 0, "chainNote": ["p1"], "chain": False, "stopped": True,
                                        "capAbort": [], "okNext": "srej:1"}, (http, got["R11_%d" % http])
    assert got["R16"] == {"waited": "p1", "wait": None, "timerAnalyze": 0, "ov": None}, got["R16"]
    assert got["D4"] == {"analyzeOnClick": 1, "wait": None, "timerAnalyze": 0}, got["D4"]
    assert got["D2"] == {"beforeApply": {"method": "manual", "value": 120}, "afterApply": {"method": "manual", "value": 120},
                         "unsent": []}, got["D2"]


def test_func5_읽기_답을_끊김에_잃으면_연결이_돌아올_때_그_사진을_다시_읽는다(tmp_path):
    """사진 p2 를 고름 → 읽기 답을 끊김으로 잃음(http 0, 서버는 읽었을 수 있음) → 연결이 돌아옴: 그 사진의 읽기 요청이 하나 다시 나가고
    그 답과 사진 정보를 받으면 p2 를 봅니다(읽기 답이 끊기기 전에 닿은 차례와 같은 끝). 그사이 다른 사진을 골랐거나(picked) 진짜
    읽기 실패(500)면 다시 읽지 않습니다. 고치기 전에는 돌아와도 읽기 요청이 없어 보는 사진이 빈 채 남았습니다(검증 func-5)."""
    got = run_js(tmp_path, r"""
function run(variant) {
  const a = open({ rev: 2 });
  const ld = only(step(a.st, { t: 'select', id: 'p2' }), 'http', 'load');
  reply(a.st, ld, variant === 'failed' ? { http: 500, error: { code: 'internal' } } : { http: 0 });
  const lost = { current: a.st.current, ready: S.viewReady(a.st) };
  if (variant === 'picked') {
    const l1 = only(step(a.st, { t: 'select', id: 'p1' }), 'http', 'load');
    const ask = only(reply(a.st, l1, { http: 200, state: 'done' }), 'http', 'info');
    reply(a.st, ask, info({ id: 'p1', rev: 3 }));
  }
  const back = step(a.st, { t: 'online' });
  const loads = pick(back, 'http', 'load').map((c) => c.id);
  const again = pick(step(a.st, { t: 'online' }), 'http', 'load').length;     // 한 번 더 돌아와도 또 읽지 않음
  if (loads.length === 1) {
    const ask = only(reply(a.st, pick(back, 'http', 'load')[0], { http: 200, state: 'done' }), 'http', 'info');
    reply(a.st, ask, info({ id: 'p2', rev: 2 }));
  }
  return { lost: lost, loads: loads, secondOnlineLoads: again, current: a.st.current, ready: S.viewReady(a.st) };
}
for (const v of ['lost', 'picked', 'failed']) { out[v] = run(v); }
""")
    assert got["lost"] == {"lost": {"current": None, "ready": False}, "loads": ["p2"], "secondOnlineLoads": 0, "current": "p2",
                           "ready": True}, got["lost"]
    assert got["picked"] == {"lost": {"current": None, "ready": False}, "loads": [], "secondOnlineLoads": 0, "current": "p1",
                             "ready": True}, got["picked"]
    assert got["failed"] == {"lost": {"current": None, "ready": False}, "loads": [], "secondOnlineLoads": 0, "current": None,
                             "ready": False}, got["failed"]


def test_func6_보낸_뒤_떠났던_사진의_거절_글은_답이_언제_닿든_띄우지_않는다(tmp_path):
    """사진 p2·p1(p1 을 봄). 최소 면적 칸에 맞지 않는 값(X3)을 쳐서 분석 요청 → 400 이 닿는 때: p1 에서 떠나기 전(onA), p2 를 보는 중(onB),
    p1 로 돌아와 읽는 중(backLoading), 다 읽은 뒤(backReady). 화면의 분석 오류 자리는 사진을 읽기 시작할 때 비웁니다(PLAN 24.9 의 10.
    여기서는 load 명령에서 비움). 어느 차례든 끝에 보이는 거절 글이 없고(onA 는 떠나기 전에 한 번 뜸), 칸은 같은 값으로 되돌아가며,
    p2 를 보는 동안 p1 의 거절 글이 뜨지 않습니다. 고치기 전에는 backLoading·backReady 에서 글이 끝까지 남고 onB 에서 p2 를 보는 동안
    p1 의 글이 떴습니다(검증 func-6, L7)."""
    got = run_js(tmp_path, r"""
function openTwo() {
  const st = S.create(ME, RECIPE);
  for (const id of ['p2', 'p1']) {
    const load = only(step(st, { t: 'select', id }), 'http', 'load');
    const ask = only(reply(st, load, { http: 200, state: 'done' }), 'http', 'info');
    reply(st, ask, info({ id, rev: 2 }));
  }
  return st;
}
function run(variant) {
  const st = openTwo();
  const notes = [];
  let slot = null;                        // 화면의 분석 오류 자리(app.js: 사진을 읽기 시작할 때 비움)
  const see = (list) => {
    for (const c of list) {
      if (c.c === 'http' && c.kind === 'load') { slot = null; }
      if (c.c === 'note' && c.what === 'error' && c.source === 'analyze-request' && c.status) {
        notes.push({ id: c.id, viewing: st.current }); slot = c.id;
      }
    }
    return list;
  };
  const bad = only(see(change(st, { t: 'X3' })), 'http', 'analyze');
  const r400 = () => see(reply(st, bad, { http: 400, error: { code: 'bad_min_area' } }));
  if (variant === 'onA') { r400(); }
  const ldB = only(see(step(st, { t: 'select', id: 'p2' })), 'http', 'load');
  see(reply(st, only(see(reply(st, ldB, { http: 200, state: 'done' })), 'http', 'info'), info({ id: 'p2', rev: 2 })));
  if (variant === 'onB') { r400(); }
  const ldA = only(see(step(st, { t: 'select', id: 'p1' })), 'http', 'load');
  if (variant === 'backLoading') { r400(); }
  see(reply(st, only(see(reply(st, ldA, { http: 200, state: 'done' })), 'http', 'info'), info({ id: 'p1', rev: 2 })));
  if (variant === 'backReady') { r400(); }
  return { notes: notes, slot: slot, ov: ovOf(st, 'p1'), unsent: S.unsent(st, null), running: S.running(st, 'p1') };
}
for (const v of ['onA', 'onB', 'backLoading', 'backReady']) { out[v] = run(v); }
""")
    assert got["onA"]["notes"] == [{"id": "p1", "viewing": "p1"}], got["onA"]
    for v in ("onB", "backLoading", "backReady"):
        assert got[v]["notes"] == [], (v, got[v])
    for v in ("onA", "onB", "backLoading", "backReady"):
        assert got[v]["slot"] is None, (v, got[v])
        assert (got[v]["ov"], got[v]["unsent"], got[v]["running"]) == (got["onA"]["ov"], got["onA"]["unsent"], False), (v, got[v])


def test_func7_오류가_보이는_채로_누른_내보내기는_이어_내보내기가_그만둘_때와_같이_한_번_막는다(tmp_path):
    """내 분석이 오류로 끝나거나(job) 서버가 요청을 거절함(reject). [내보내기]를 화면이 그것을 알기 전에 누름(pressFirst: 이어 내보내기를
    걸었다가 오류로 그만둠) / 안 뒤에 누름(errorFirst). 두 차례 모두 첫 누름은 내보내지 않고 'export-chain' 글을 띄우며, 다시 누르면
    내보냅니다. 오류를 안 뒤 다른 사진에 갔다 와도(away: 화면은 오류 글을 지우지만 규칙의 기록은 남음, PLAN 24.9 의 10) 오류가 사진을
    옮기기 전에 닿든 뒤에 닿든 같게 첫 누름은 막습니다. 고치기 전에는 errorFirst 의 첫 누름이
    곧바로 내보내(서버의 내보내기 오류 글) 두 차례의 끝 글이 달랐습니다(검증 func-7, B2). [재수정 6차] pressFirst 의 첫 누름은 예약을
    바로 보내고, 오류를 알면 그 예약을 그만둡니다(작업 오류면 서버가 export_chain, 거절이면 화면이 cap 을 '그만둠'으로). 파일은 없습니다.
    내 작업의 오류(job)는 오류를 안 뒤에 눌러도 화면이 막지 않고 예약을 보내며 서버가 export_chain 으로 한 번 막습니다(blocksHere,
    서버의 _unseen_fail. 화면이 막으면 앞 예약을 그만둔 답의 차례에 따라 한 번·두 번 막음: 탐색기 I6k·I6d).
    [재수정 7차] 요청 거절(reject)도 같습니다: 화면은 막지 않고 예약을 보내며 서버가 그 거절('rej:번호')로 한 번 막습니다(_unseen_reject.
    화면이 막으면 거절 답이 누름 앞에 닿았는지에 따라 막거나 보냄). 요청을 보낸 뒤 그 사진을 떠났다 돌아오면(away) 그 요청의 거절은
    막지 않습니다: 거절 답이 떠나기 전에 닿았든(away) 돌아온 뒤에 닿았든(awayLate) 같게(예전에는 앞의 것만 한 번 막아 답의 차례에
    따라 갈렸음. 24.9 의 10). 화면은 떠날 때까지 보낸 번호를 예약의 away 에 싣습니다."""
    got = run_js(tmp_path, r"""
function openTwo() {
  const st = S.create(ME, RECIPE);
  for (const id of ['p2', 'p1']) {
    const load = only(step(st, { t: 'select', id }), 'http', 'load');
    const ask = only(reply(st, load, { http: 200, state: 'done' }), 'http', 'info');
    reply(st, ask, info({ id, rev: 2 }));
  }
  return st;
}
function press(st) {
  const c = step(st, { t: 'export', draft: null, payload: { n: 1 } });
  const e = pick(c, 'export');
  return { exports: e.length, chainNotes: pick(c, 'note', 'error').filter((n) => n.source === 'export-chain').length,
           toast: pick(c, 'note', 'toast').length, after: Boolean(S.exportAfterOf(st)), key: e.length ? e[0].key : null,
           away: e.length ? e[0].away : null, ok: e.length ? e[0].ok : null };
}
function goAwayAndBack(st) {
  const l2 = only(step(st, { t: 'select', id: 'p2' }), 'http', 'load');
  reply(st, only(reply(st, l2, { http: 200, state: 'done' }), 'http', 'info'), info({ id: 'p2', rev: 2 }));
  const l1 = only(step(st, { t: 'select', id: 'p1' }), 'http', 'load');
  reply(st, only(reply(st, l1, { http: 200, state: 'done' }), 'http', 'info'), info({ id: 'p1', rev: 4 }));
}
function run(kind, order) {
  const st = openTwo();
  const r = only(change(st, { k: 'K1' }), 'http', 'analyze');
  const errJob = kind === 'job' ? 'j1' : 'rej:' + r.body.seq;          // 서버가 예약을 그만둘 때 싣는 오류(export_chain 의 job_id)
  // 서버가 그 오류로 예약을 그만두는지: 내 작업의 오류는 늘, 요청 거절은 그 요청을 보낸 뒤 떠나지 않았을 때(away 보다 새 번호)
  const blocks = (p) => kind === 'job' || p.away < r.body.seq;
  const notes = [];
  const keep = (list) => { for (const n of pick(list, 'note', 'error')) { notes.push(n.source); } return list; };
  const fail = () => {
    if (kind === 'reject') { keep(reply(st, r, { http: 400, error: { code: 'bad_settings' } })); return; }
    const ask = only(reply(st, r, { http: 202, job_id: 'j1', version: 1 }), 'http', 'info');
    keep(reply(st, ask, info({ rev: 4, fails: [{ job_id: 'j1', rev: 4, error: { code: 'x' }, lost: { w1: r.body.seq },
      by: ['w1'], since: 3, analyzed: true }] })));
  };
  const presses = [];
  if (order === 'pressFirst') {
    presses.push(press(st));
    fail();
    // [재수정 6차·7차] 예약은 이미 나감. 서버가 그 예약을 export_chain 으로 끝내고(작업 오류: _pinned_done, 거절: 예약 때 _unseen_reject.
    // 서버는 창마다 차례로 받으므로 거절된 요청 뒤에 예약을 받음) 화면 밖이 chain 사건을 넣음. 그 예약은 파일을 쓰지 않음(stopped)
    keep(step(st, { t: 'chain', id: 'p1', job: errJob, key: presses[0].key }));
    presses[0].stopped = S.stoppedOf(st, presses[0].key);
  }
  else if (order === 'awayLate') { goAwayAndBack(st); fail(); }       // 거절 답이 떠났다 돌아온 뒤에 닿음
  else { fail(); }
  if (order === 'away') { goAwayAndBack(st); }
  if (order !== 'pressFirst') {
    const p = press(st);
    notes.push(...(p.chainNotes ? ['export-chain'] : []));
    if (p.key && blocks(p)) {
      // [재수정 6차·7차] 내 작업의 오류·요청 거절은 화면이 막지 않고 서버가 예약 때 정함(_unseen_fail·_unseen_reject → export_chain)
      const ch = step(st, { t: 'chain', id: 'p1', job: errJob, key: p.key });
      p.chainNotes += pick(ch, 'note', 'error').filter((n) => n.source === 'export-chain').length;
      p.stopped = S.stoppedOf(st, p.key);
    }
    presses.push(p);
  }
  else { presses[0].chainNotes += notes.filter((n) => n === 'export-chain').length; }
  presses.push(press(st));
  return { first: presses[0], second: presses[1] };
}
for (const kind of ['job', 'reject']) {
  for (const order of ['pressFirst', 'errorFirst', 'away', 'awayLate']) {
    if (kind === 'job' && order === 'awayLate') { continue; }
    out[kind + ':' + order] = run(kind, order);
  }
}
""")
    for kind in ("job", "reject"):
        for order in ("pressFirst", "errorFirst", "away", "awayLate"):
            if kind == "job" and order == "awayLate":
                continue
            s = got[kind + ":" + order]
            if kind == "reject" and order in ("away", "awayLate"):
                # [재수정 7차] 떠나기 전에 보낸 요청의 거절은 막지 않음(예약의 away 가 그 번호 이상). 거절 답이 떠나기 전에 닿았든
                # 돌아온 뒤에 닿았든 같음(예전에는 away 만 한 번 막음: 답의 차례에 따라 갈림)
                assert (s["first"]["exports"], s["first"]["chainNotes"], s["first"]["away"] > 0) == (1, 0, True), (kind, order, s)
            else:
                # [재수정 6차·7차] 예약은 나갔으나 서버가 그만둠(파일 없음). 화면은 막지 않음(blocksHere)
                assert (s["first"]["exports"], s["first"]["chainNotes"], s["first"]["stopped"]) == (1, 1, True), (kind, order, s)
            assert (s["second"]["exports"], s["second"]["chainNotes"], s["second"]["after"]) == (1, 0, False), (kind, order, s)
    assert got["reject:away"]["first"]["away"] == got["reject:awayLate"]["first"]["away"]
    for order in ("pressFirst", "errorFirst"):
        # 다음 누름은 그 거절을 실어(ok) 서버가 다시 막지 않게 함
        assert got["reject:" + order]["second"]["ok"].startswith("rej:"), got["reject:" + order]


def test_func7_오류_글을_닫은_뒤에_누른_내보내기는_막지_않는다(tmp_path):
    """오류를 확인하라고 한 번 막는 것이므로, 사용자가 그 오류 글을 [닫기]로 닫았으면(사건 seen) 다음 누름은 곧바로 내보냅니다.
    이어 내보내기가 그 오류로 그만둔 뒤(pressFirst)에도 같습니다. 닫지 않은 다른 사진의 오류는 그대로 막습니다(seen 은 그 사진만).
    [재수정 7차] 요청 거절은 서버가 막으므로(_unseen_reject) 화면은 닫은 것을 예약의 ok('rej:번호')로 알립니다: 닫았으면 ok 를 싣고
    (서버가 막지 않음), 닫지 않았으면 ok 없이 보내 서버가 막습니다(그 끝을 chain 사건으로 넣으면 글)."""
    got = run_js(tmp_path, r"""
function openTwo() {
  const st = S.create(ME, RECIPE);
  for (const id of ['p2', 'p1']) {
    const load = only(step(st, { t: 'select', id }), 'http', 'load');
    const ask = only(reply(st, load, { http: 200, state: 'done' }), 'http', 'info');
    reply(st, ask, info({ id, rev: 2 }));
  }
  return st;
}
function press(st) {
  const c = step(st, { t: 'export', draft: null, payload: { n: 1 } });
  const e = pick(c, 'export');
  st.lastKey = e.length ? e[0].key : null;
  const res = { exports: e.length, chainNotes: pick(c, 'note', 'error').filter((n) => n.source === 'export-chain').length,
    ok: e.length ? e[0].ok : null };
  // [재수정 7차] 서버는 ok 가 그 거절이 아니면 막음(_unseen_reject): 그 끝을 넣음
  if (e.length && st.rej && res.ok !== st.rej) {
    res.chainNotes += pick(step(st, { t: 'chain', id: 'p1', job: st.rej, key: e[0].key }), 'note', 'error').filter((n) => n.source === 'export-chain').length;
  }
  return res;
}
function failNow(st) {
  const r = only(change(st, { k: 'K1' }), 'http', 'analyze');
  st.rej = 'rej:' + r.body.seq;
  return () => reply(st, r, { http: 400, error: { code: 'bad_settings' } });
}
const res = {};
let st = openTwo();
failNow(st)();
const seenOut = step(st, { t: 'seen', id: 'p1' });
res.seenOut = seenOut.length;
res.closed = press(st);
st = openTwo();
const fail = failNow(st);
res.chainFirst = press(st);
fail();
res.chainFirst.stopped = S.stoppedOf(st, st.lastKey);           // [재수정 7차] 서버가 나간 예약을 거절로 그만둠(press 가 그 끝을 넣음)
step(st, { t: 'seen', id: 'p1' });
res.chainThenClosed = press(st);
st = openTwo();
failNow(st)();
step(st, { t: 'seen', id: 'p2' });
res.otherSeen = press(st);
Object.assign(out, res);
""")
    assert got["seenOut"] == 0, "닫기는 명령을 내지 않습니다"
    assert (got["closed"]["exports"], got["closed"]["chainNotes"], got["closed"]["ok"][:4]) == (1, 0, "rej:"), got["closed"]
    assert (got["chainFirst"]["exports"], got["chainFirst"]["stopped"], got["chainFirst"]["chainNotes"]) == (1, True, 1), got
    assert (got["chainThenClosed"]["exports"], got["chainThenClosed"]["chainNotes"], got["chainThenClosed"]["ok"][:4]) == (1, 0, "rej:"), got
    # 다른 사진의 오류 글을 닫은 것은 이 사진의 오류와 무관합니다: ok 없이 보내 서버가 한 번 막음
    assert (got["otherSeen"]["exports"], got["otherSeen"]["chainNotes"], got["otherSeen"]["ok"]) == (1, 1, None), got["otherSeen"]


FUNC3_JS = r"""
function open1(hist) {
  const st = S.create(ME, RECIPE);
  const load = only(step(st, { t: 'select', id: 'p1' }), 'http', 'load');
  const ask = only(reply(st, load, { http: 200, state: 'done' }), 'http', 'info');
  reply(st, ask, Object.assign(info({ rev: 2 }), { history: hist || { can_undo: true, can_redo: false } }));
  return st;
}
const sentOf = (list) => pick(list, 'http').filter((c) => c.kind !== 'info').map((c) => c.kind + ':' + JSON.stringify(c.body));
const res = {};
// 축척 두 번: 300 의 답이 오기 전에 450
let st = open1();
const s1 = only(step(st, { t: 'scale', scale: { method: 'dpi', dpi: 300 } }), 'http', 'scale');
res.scaleSecondNow = sentOf(step(st, { t: 'scale', scale: { method: 'dpi', dpi: 450 } }));
const afterFirst = reply(st, s1, { http: 200, version: 2, job_id: 'j1' });
res.scaleAfterFirst = sentOf(afterFirst);
// 앞 축척의 작업이 끝나 판 번호가 3 으로 오른 사진 상태를 받은 뒤에 보냄(옛 판 번호로 보내 409 가 되지 않게)
res.scaleAfterJob = sentOf(reply(st, only(afterFirst, 'http', 'info'), info({ rev: 4, version: 3,
  done: { job_id: 'j1', rev: 4, since: 3, by: ['w1'] } })));
// 되돌리기 → 다시 하기: 되돌리기 답이 오기 전에 다시 하기
st = open1();
const u1 = only(step(st, { t: 'undo' }), 'http', 'undo');
res.redoNow = sentOf(step(st, { t: 'redo' }));
const afterUndo = reply(st, u1, { http: 200, version: 2 });
res.redoAfterUndoAnswer = sentOf(afterUndo);
const ask = only(afterUndo, 'http', 'info');
res.redoAfterInfo = sentOf(reply(st, ask, Object.assign(info({ rev: 3, version: 2 }), { history: { can_undo: false, can_redo: true } })));
// 모양 단추 → 되돌리기: 분석 답이 오기 전에 되돌리기. 작업이 끝난 사진 상태를 받은 뒤 보냄
st = open1();
const r = only(change(st, { k: 'K1' }), 'http', 'analyze');
res.undoWhileRunning = sentOf(step(st, { t: 'undo' }));
const follow = only(reply(st, r, { http: 202, job_id: 'j1', version: 2 }), 'http', 'info');
res.undoAfterJobDone = sentOf(reply(st, follow, Object.assign(info({ rev: 4, version: 2, settings: { method: 'otsu', value: null,
  resolved: { k: 'K1', t: 't0' } }, applied: { w1: r.body.seq }, seen: { w1: r.body.seq },
  done: { job_id: 'j1', rev: 4, since: 3, by: ['w1'] } }), { history: { can_undo: true, can_redo: false } })));
// 줄에 둔 되돌리기는 이제 되돌릴 것이 없으면 버림(그때 눌렀을 때 단추가 잠겨 있던 것과 같음)
st = open1();
const r2 = only(change(st, { k: 'K1' }), 'http', 'analyze');
step(st, { t: 'undo' });
const follow2 = only(reply(st, r2, { http: 202, job_id: 'j1', version: 2 }), 'http', 'info');
res.undoNothingLeft = sentOf(reply(st, follow2, Object.assign(info({ rev: 4, version: 2, applied: { w1: r2.body.seq },
  seen: { w1: r2.body.seq }, done: { job_id: 'j1', rev: 4, since: 3, by: ['w1'] } }), { history: { can_undo: false, can_redo: false } })));
// 사진을 옮겨도 앞 축척의 작업이 끝나기 전에는 보내지 않음(끝난 뒤 그 사진에 보내는 것은 아래 FUNC3_SWITCH_JS)
st = open1();
const s2 = only(step(st, { t: 'scale', scale: { method: 'dpi', dpi: 300 } }), 'http', 'scale');
step(st, { t: 'scale', scale: { method: 'dpi', dpi: 450 } });
step(st, { t: 'select', id: 'p2' });
res.scaleAfterSwitch = sentOf(reply(st, s2, { http: 200, version: 2, job_id: 'j1' }));
Object.assign(out, res);
"""


def test_func3_앞_요청이_도는_동안_누른_되돌리기_다시_하기_축척은_버리지_않고_누를_때_보낸다(tmp_path):
    """앞 요청의 답이 닿기 전에 누른 둘째 명령(되돌리기 뒤 다시 하기, 두 번째 dpi, 모양 단추 뒤 되돌리기)을 예전에는 말없이
    버렸습니다(답이 먼저 닿으면 보냄: 답의 차례만으로 끝 설정·축척이 다름. 검증 func-3). 재수정 1차~6차는 규칙이 줄에 두었다가 막던 것이
    풀리면 보냈습니다. [재수정 7차 R6-01~R6-03] 이제 누를 때 바로 보내고(서버가 창마다 cseq 차례로 받아 앞 요청 뒤에 처리), 뒤에 다시
    보내는 것은 없습니다(꼭 한 번). 판 번호는 누를 때 아는 것이고, 서버는 아는 화면의 줄 명령에 판 번호를 보지 않습니다(_check_line).
    도는 분석 뒤의 되돌리기는 서버가 409 busy 로 받지 않으면 글이 뜹니다(test_R7_작업이_도는_동안의_…). 사진을 옮긴 때는 다음 시험."""
    got = run_js(tmp_path, FUNC3_JS)
    once = lambda cmd: [cmd]
    assert got["scaleSecondNow"] == once('scale:{"method":"dpi","dpi":450,"base_version":1,"client":"w1","opened":1}'), got
    assert got["scaleAfterFirst"] == [] and got["scaleAfterJob"] == [], "누를 때 보낸 축척을 다시 보내지 않습니다"
    assert got["redoNow"] == once('redo:{"base_version":1,"client":"w1"}'), got
    assert got["redoAfterUndoAnswer"] == [] and got["redoAfterInfo"] == [], got
    assert got["undoWhileRunning"] == once('undo:{"base_version":1,"client":"w1"}') and got["undoAfterJobDone"] == [], got
    assert got["undoNothingLeft"] == [], got
    assert got["scaleAfterSwitch"] == [], got



FUNC3_SWITCH_JS = r"""
const HIST = { can_undo: true, can_redo: false };
function openTwo() {
  const st = S.create(ME, RECIPE);
  for (const id of ['p2', 'p1']) {
    const load = only(step(st, { t: 'select', id }), 'http', 'load');
    const ask = only(reply(st, load, { http: 200, state: 'done' }), 'http', 'info');
    reply(st, ask, Object.assign(info({ id, rev: 2 }), { history: HIST }));
  }
  return st;
}
const sentOf = (list) => pick(list, 'http').filter((c) => c.kind !== 'info' && c.kind !== 'load').map((c) => c.kind + '@' + c.id + ':' + JSON.stringify(c.body));
function toB(st, log) {
  const load = only(step(st, { t: 'select', id: 'p2' }), 'http', 'load');
  const ask = only(reply(st, load, { http: 200, state: 'done' }), 'http', 'info');
  log.push(...sentOf(reply(st, ask, Object.assign(info({ id: 'p2', rev: 2 }), { history: HIST }))));
}
const doneInfo = (r, extra) => Object.assign(info(Object.assign({ rev: 4, version: 2, settings: { method: 'otsu', value: null,
  resolved: { k: 'K1', t: 't0' } }, applied: { w1: r.body.seq }, seen: { w1: r.body.seq },
  done: { job_id: 'j1', rev: 4, since: 3, by: ['w1'] } }, extra || {})), { history: HIST });
// 모양 단추 → 되돌리기(재수정 7차: 누를 때 나감) → B 로 옮김. 작업 끝이 화면에 옮기기 앞에 닿든(jobFirst) 뒤에 닿든(switchFirst)
function undoSwitch(jobFirst) {
  const st = openTwo();
  const log = [];
  const r = only(change(st, { k: 'K1' }), 'http', 'analyze');
  log.push(...sentOf(step(st, { t: 'undo' })));
  if (!jobFirst) { toB(st, log); }
  const follow = only(reply(st, r, { http: 202, job_id: 'j1', version: 2 }), 'http', 'info');
  log.push(...sentOf(reply(st, follow, doneInfo(r))));
  if (jobFirst) { toB(st, log); }
  return { log: log, current: st.current, queue: st.queue.length };
}
const res = { jobFirst: undoSwitch(true), switchFirst: undoSwitch(false) };
// 축척 두 번(앞 축척 답 전에 450) → B 로 옮김 → 앞 축척의 작업이 끝난 사진 상태(판 3)
let st = openTwo();
const s1 = only(step(st, { t: 'scale', scale: { method: 'dpi', dpi: 300 } }), 'http', 'scale');
const log = [];
log.push(...sentOf(step(st, { t: 'scale', scale: { method: 'dpi', dpi: 450 } })));
toB(st, log);
const afterFirst = reply(st, s1, { http: 200, version: 2, job_id: 'j1' });
log.push(...sentOf(afterFirst));
log.push(...sentOf(reply(st, only(afterFirst, 'http', 'info'), Object.assign(info({ rev: 4, version: 3,
  done: { job_id: 'j1', rev: 4, since: 3, by: ['w1'] } }), { history: HIST }))));
res.scaleSwitch = { log: log, queue: st.queue.length };
// 되돌리기를 누른 사진이 목록에서 빠져도(다른 창이 뺌: 사진 정보 404) 더 보내는 것이 없음
st = openTwo();
const r3 = only(change(st, { k: 'K1' }), 'http', 'analyze');
const log3 = [];
log3.push(...sentOf(step(st, { t: 'undo' })));
toB(st, log3);
const follow3 = only(reply(st, r3, { http: 202, job_id: 'j1', version: 2 }), 'http', 'info');
log3.push(...sentOf(reply(st, follow3, { http: 404, error: { code: 'not_found' } })));
res.gone = { log: log3, queue: st.queue.length };
Object.assign(out, res);
"""


def test_func3_누른_명령은_사진을_옮겨도_버리지_않고_그_사진에_보낸다(tmp_path):
    """도는 동안 누른 되돌리기·축척을 다른 사진으로 옮겨도, 그 명령은 누른 사진에 보냅니다. 예전(func-3 첫 고침)에는
    옮길 때 버려, 앞 작업의 끝이 옮기기 앞에 화면에 닿으면 보내고 뒤에 닿으면 버렸습니다(답이 닿는 차례만으로 그 사진의 끝 설정이
    다름). 재수정 1~6차는 줄에 두었다가 보냈고, [재수정 7차] 이제 누를 때 그 사진에 바로 보냅니다(옮기기·작업 끝과 상관없이 한 번).
    그 사진이 목록에서 빠지면 더 보내는 것이 없습니다."""
    got = run_js(tmp_path, FUNC3_SWITCH_JS)
    want = ['undo@p1:{"base_version":1,"client":"w1"}']
    assert got["jobFirst"]["log"] == want and got["jobFirst"]["current"] == "p2", got["jobFirst"]
    assert got["switchFirst"]["log"] == want, "작업 끝이 옮긴 뒤에 닿아도 되돌리기는 p1 에 한 번 가야 합니다: %s" % got["switchFirst"]
    assert got["jobFirst"]["queue"] == got["switchFirst"]["queue"] == 0
    assert got["scaleSwitch"]["log"] == ['scale@p1:{"method":"dpi","dpi":450,"base_version":1,"client":"w1","opened":1}'], got["scaleSwitch"]
    assert got["scaleSwitch"]["queue"] == 0
    assert got["gone"]["log"] == want and got["gone"]["queue"] == 0, got["gone"]


# ---------------------------------------------------------------------------
# 재수정 2차(2026-12-12): 독립 검증(recheck1)이 찾은 순서 R1-02·R1-04·R1-06(func-3 의 남은 것)
# ---------------------------------------------------------------------------

REFIX2_JS = r"""
function open1(id, o, hist) {
  const st = S.create(ME, RECIPE);
  const load = only(step(st, { t: 'select', id: id || 'p1' }), 'http', 'load');
  const ask = only(reply(st, load, { http: 200, state: 'done' }), 'http', 'info');
  reply(st, ask, Object.assign(info(Object.assign({ id: id || 'p1', rev: 2 }, o || {})), { history: hist || { can_undo: true, can_redo: false } }));
  return st;
}
const sentOf = (list) => pick(list, 'http').filter((c) => c.kind !== 'info').map((c) => c.kind + ':' + JSON.stringify(c.body));
const notes = (list, what) => pick(list, 'note').filter((c) => c.what === what).map((c) => c.source + ':' + c.id);
const res = {};
const DONE9 = { job_id: 'j9', rev: 4, since: 3, by: ['w1'] };
// R1-06: 물체 빼기 두 번. 첫 빼기의 답이 닿기 전에 누른 둘째 빼기. [재수정 7차 R6-01] 누를 때 바로 나가고(판 번호는 누를 때 아는 것),
// 서버가 창마다 cseq 차례로 첫 빼기 뒤에 처리합니다. 뒤에 다시 보내는 것은 없습니다
let st = open1();
const e1 = only(step(st, { t: 'edit', body: { action: 'exclude', labels: [2] } }), 'http', 'edit');
res.editFirst = e1.body;
res.editSecondNow = sentOf(step(st, { t: 'edit', body: { action: 'exclude', labels: [4] } }));
const afterE1 = reply(st, e1, { http: 200, version: 2, changed: ['exclusions'] });
res.editAfterAnswer = sentOf(afterE1);
res.editAfterInfo = sentOf(reply(st, only(afterE1, 'http', 'info'), info({ rev: 3, version: 2 })));
// 빼기는 누를 때 보던 분석의 보관본 번호(aid)를 싣습니다. 서버가 처리할 때 그 사진의 분석이 바뀌었으면(다른 결과의 물체 번호) 409
// edit_stale 로 받지 않고, 화면은 알림(edit-stale)을 띄웁니다(다시 보내지 않음)
st = open1('p1', { aid: 'a1' });
const e2 = only(step(st, { t: 'edit', body: { action: 'exclude', labels: [2] } }), 'http', 'edit');
const e3 = only(step(st, { t: 'edit', body: { action: 'exclude', labels: [4] } }), 'http', 'edit');
res.editAid = [e2.body.aid, e3.body.aid];
reply(st, e2, { http: 200, version: 2, changed: ['exclusions'] });
const staleOut = reply(st, e3, { http: 409, error: { code: 'edit_stale' }, state: info({ rev: 4, version: 3, done: DONE9, aid: 'a9',
  settings: { method: 'otsu', value: null, resolved: { k: 'K9', t: 't0' } } }) });
res.editStale = { sent: sentOf(staleOut), toasts: notes(staleOut, 'toast'), errors: notes(staleOut, 'error'), queue: st.queue.length };
// [재수정 3차 (ㄱ) R3-01 → 재수정 7차] 분석이 도는 동안의 빼기도 누를 때 나갑니다. 분석이 거절되면(결과가 그대로) 서버가 그 빼기를
// 처리하고, 분석이 받아들여져 작업이 돌면 서버가 409 busy 로 받지 않아 오류 글이 뜹니다(답이 닿는 차례와 상관없이 서버 차례로 정함)
st = open1();
const ra = only(change(st, { t: 'X1' }), 'http', 'analyze');                  // 받지 않는 값(400)
const whileRunning = step(st, { t: 'edit', body: { action: 'exclude', labels: [2] } });
res.editWhileRunning = { sent: sentOf(whileRunning), queue: st.queue.length };
const rejOut = reply(st, ra, { http: 400, error: { code: 'bad_settings' } });
res.editAfterReject = { sent: sentOf(rejOut), queue: st.queue.length };
st = open1();
const rb = only(change(st, { k: 'K1' }), 'http', 'analyze');
const eb = only(step(st, { t: 'edit', body: { action: 'exclude', labels: [2] } }), 'http', 'edit');
const folb = only(reply(st, rb, { http: 202, job_id: 'j1', version: 1 }), 'http', 'info');
const busyb = reply(st, eb, { http: 409, error: { code: 'busy' } });
const doneb = reply(st, folb, info({ rev: 4, version: 2, settings: { method: 'otsu', value: null, resolved: { k: 'K1', t: 't0' } },
  applied: { w1: rb.body.seq }, seen: { w1: rb.body.seq }, done: { job_id: 'j1', rev: 4, since: 3, by: ['w1'] } }));
res.editAfterJob = { busy: { sent: sentOf(busyb), errors: notes(busyb, 'error'), toasts: notes(busyb, 'toast') },
  done: { sent: sentOf(doneb), toasts: notes(doneb, 'toast') }, queue: st.queue.length };
// R1-02: A 에서 되돌리기(분석이 도는 중) → B 로 옮겨 [내보내기]. [재수정 7차] 되돌리기는 누를 때 나가 서버가 409 busy 로 받지 않고(글이 뜸),
// 예약도 누를 때 나가 서버가 그 뒤에 A 의 작업 끝을 기다려 정합니다. 화면이 세우는 cap 은 없습니다
st = open1('p1');
const r = only(change(st, { k: 'K1' }), 'http', 'analyze');
const uPress = step(st, { t: 'undo' });
res.undoPress = sentOf(uPress);
const u = only(uPress, 'http', 'undo');
const loadB = only(step(st, { t: 'select', id: 'p2' }), 'http', 'load');
const askB = only(reply(st, loadB, { http: 200, state: 'done' }), 'http', 'info');
reply(st, askB, info({ id: 'p2', rev: 1 }));
const ex = step(st, { t: 'export', payload: { imageIds: null }, ids: null, draft: null });
res.exportPress = { exports: pick(ex, 'export').length, toasts: notes(ex, 'toast'), after: (S.exportAfterOf(st) || {}).id || null,
  hold: only(ex, 'export').hold, seqs: only(ex, 'export').seqs };
const fol = only(reply(st, r, { http: 202, job_id: 'j1', version: 1 }), 'http', 'info');
const undoBusy = reply(st, u, { http: 409, error: { code: 'busy' } });
res.undoBusy = { sent: sentOf(undoBusy), errors: notes(undoBusy, 'error') };
const jobDone = reply(st, fol, Object.assign(info({ id: 'p1', rev: 4, version: 2, settings: { method: 'otsu', value: null,
  resolved: { k: 'K1', t: 't0' } }, applied: { w1: r.body.seq }, seen: { w1: r.body.seq },
  done: { job_id: 'j1', rev: 4, since: 3, by: ['w1'] } }), { history: { can_undo: true, can_redo: false } }));
res.exportAfterJob = { sent: sentOf(jobDone), caps: pick(jobDone, 'http', 'cap').length };
// A 의 작업을 기다리던 내보내기(B 에서 누름): 그사이 A 가 목록에서 빠지면(다른 창이 뺌 등) 화면은 그 사진을 잊고, 예약은 서버가 정합니다
// (재수정 7차: 화면이 세우는 cap 이 없으므로 화면이 보낼 것도 없음)
st = open1('p1');
const r2 = only(change(st, { k: 'K1' }), 'http', 'analyze');
step(st, { t: 'undo' });
const loadB2 = only(step(st, { t: 'select', id: 'p2' }), 'http', 'load');
reply(st, only(reply(st, loadB2, { http: 200, state: 'done' }), 'http', 'info'), info({ id: 'p2', rev: 1 }));
step(st, { t: 'export', payload: { imageIds: null }, ids: null, draft: null });
const fol2 = only(reply(st, r2, { http: 202, job_id: 'j1', version: 1 }), 'http', 'info');
const goneOut = reply(st, fol2, { http: 404, error: { code: 'not_found' } });
res.exportOtherGone = { caps: pick(goneOut, 'http', 'cap').map((c) => c.body.abort), after: Boolean(S.exportAfterOf(st)), queue: st.queue.length,
  gone: pick(goneOut, 'note').filter((c) => c.what === 'gone').map((c) => c.id) };
// A 의 작업을 기다리던 내보내기(B 에서 누름): 그사이 A 의 분석이 오류로 끝나도 화면은 그만두지 않음(A 가 오류로 끝난 뒤 B 에서 누른
// [내보내기]도 내보내므로 끝이 같게). A 의 오류 글은 그대로이고, 막은 것으로 적지 않음(A 에서 다시 누르면 한 번 막힘)
st = open1('p1');
const r3 = only(change(st, { k: 'K1' }), 'http', 'analyze');
step(st, { t: 'undo' });
const loadB3 = only(step(st, { t: 'select', id: 'p2' }), 'http', 'load');
reply(st, only(reply(st, loadB3, { http: 200, state: 'done' }), 'http', 'info'), info({ id: 'p2', rev: 1 }));
step(st, { t: 'export', payload: { imageIds: null }, ids: null, draft: null });
const fol3 = only(reply(st, r3, { http: 202, job_id: 'j1', version: 1 }), 'http', 'info');
const ERR = { code: 'engine_error', message: '분석하지 못했습니다.', advice: '다시 해 주십시오.' };
const errOut = reply(st, fol3, Object.assign(info({ id: 'p1', rev: 4, version: 1, seen: { w1: r3.body.seq },
  fails: [{ job_id: 'j1', rev: 4, error: ERR, lost: { w1: r3.body.seq }, by: ['w1'], since: 3, analyzed: true }] }),
  { history: { can_undo: false, can_redo: false } }));
res.exportOtherError = { caps: pick(errOut, 'http', 'cap').length, chain: pick(errOut, 'note', 'error').map((c) => c.source),
  after: Boolean(S.exportAfterOf(st)), queue: st.queue.length, refused: Boolean((S.errorOf(st, 'p1') || {}).refused) };
// R1-04 → [재수정 3차 (ㄱ) R2-01] → [재수정 7차 R6-01]: 축척 300 의 답을 받고(작업 j1) 그 작업이 끝나 판이 오른 사진 상태를 받기 전에
// 친 450 은 누를 때 나갑니다(판 번호는 누를 때 아는 1). 서버는 아는 화면의 줄 명령에 판 번호를 보지 않고 cseq 차례로 처리합니다
st = open1();
const s1 = only(step(st, { t: 'scale', scale: { method: 'dpi', dpi: 300 } }), 'http', 'scale');
const s1out = reply(st, s1, { http: 200, version: 1, job_id: 'j1' });          // 뒤따르는 사진 정보는 아직 닿지 않음
const s2press = step(st, { t: 'scale', scale: { method: 'dpi', dpi: 450 } });
const s1fol = reply(st, only(s1out, 'http', 'info'), info({ rev: 3, version: 1, pending: pending({ job_id: 'j1', kind: 'scale' }) }));
const s1end = step(st, { t: 'jobEnd', id: 'p1', job: 'j1', view: { status: 'done' } });
const s1last = reply(st, only(s1end, 'http', 'info'), info({ rev: 4, version: 2, done: { job_id: 'j1', rev: 4, since: 3, by: ['w1'] } }));
res.scaleQueued = { press: sentOf(s2press), fol: sentOf(s1fol), end: sentOf(s1end).length, last: sentOf(s1last),
  errors: notes(s1last, 'error') };
// 서버가 그 화면을 모를 때(서버를 다시 켬 등) 판 번호를 봐 409 version_conflict 가 되면: 보낸 뒤 바뀐 것이 이 화면이 넣은 작업 하나가 끝난
// 것뿐이면 받은 판 번호로 한 번만 다시 보내고(R1-04), 또 충돌하면 글을 띄움(끝없이 보내지 않음)
st = open1();
const t1 = only(step(st, { t: 'scale', scale: { method: 'dpi', dpi: 300 } }), 'http', 'scale');
reply(st, t1, { http: 200, version: 1, job_id: 'j1' });
const t2 = only(step(st, { t: 'scale', scale: { method: 'dpi', dpi: 450 } }), 'http', 'scale');
const resend = reply(st, t2, { http: 409, error: { code: 'version_conflict' }, state: info({ rev: 4, version: 2,
  done: { job_id: 'j1', rev: 4, since: 3, by: ['w1'] } }) });
const t3 = pick(resend, 'http', 'scale');
res.scaleResend = { sent: sentOf(resend), errors: notes(resend, 'error') };
if (t3.length) {
  const twice = reply(st, t3[0], { http: 409, error: { code: 'version_conflict' }, state: info({ rev: 6, version: 3 }) });
  res.scaleResendTwice = { sent: sentOf(twice), errors: notes(twice, 'error') };
}
// 다른 창의 편집처럼 끝난 작업 없이 판 번호가 오른 충돌은 예전 그대로 글을 띄우고 다시 보내지 않음(두 창의 서버 차례는 순서 문제가 아님)
st = open1();
const s3 = only(step(st, { t: 'scale', scale: { method: 'dpi', dpi: 450 } }), 'http', 'scale');
const other = reply(st, s3, { http: 409, error: { code: 'version_conflict' }, state: info({ rev: 4, version: 2 }) });
res.scaleOtherWindow = { sent: sentOf(other), errors: notes(other, 'error') };
// 다른 창이 넣은 분석이 끝나 판 번호가 하나 오른 충돌도(끝난 작업의 by 에 이 화면이 없음, 또는 다른 창과 함께 실은 작업) 다시 보내지 않음
for (const by of [['w2'], ['w1', 'w2']]) {
  st = open1();
  const s4 = only(step(st, { t: 'scale', scale: { method: 'dpi', dpi: 450 } }), 'http', 'scale');
  const theirs = reply(st, s4, { http: 409, error: { code: 'version_conflict' }, state: info({ rev: 4, version: 2,
    done: { job_id: 'j9', rev: 4, since: 3, by: by } }) });
  res['scaleOtherJob_' + by.join('_')] = { sent: sentOf(theirs), errors: notes(theirs, 'error') };
}
Object.assign(out, res);
"""


def test_refix2_앞_답을_기다리는_동안_누른_빼기_축척_내보내기는_답이_닿는_때와_상관없이_같은_끝(tmp_path):
    """재수정 2차. R1-06(func-3 의 남은 것): 첫 물체 빼기의 답이 닿기 전에 누른 둘째 빼기를 화면이 말없이 버렸습니다(빼진 물체
    수가 답의 차례에 달림). 재수정 2~6차는 규칙이 줄에 두었다가 첫 빼기 뒤의 사진 상태를 받은 뒤 보냈습니다.
    R1-02: 다른 사진(A)에 둔 되돌리기가 있는데 B 에서 누른 [내보내기]가 되돌리기 전 설정으로 A 를 냈습니다.
    R1-04: 축척 작업이 서버에서 끝났는데 그 사진 상태가 닿기 전에 친 둘째 축척이 판 번호 충돌(409)로 글만 띄웠습니다.
    [재수정 7차 R6-01~R6-04] 이제 누른 명령은 다 누를 때 바로 나가고, 서버가 창마다 cseq 차례로(누른 차례) 처리합니다(아는 화면의 줄
    명령에는 판 번호를 보지 않음). 그래서 답이 닿는 때와 상관없이 같은 끝입니다. 처리할 때 바뀐 것은 서버가 받지 않고 화면이 알립니다:
    누를 때 보던 분석이 바뀐 빼기는 409 edit_stale(알림 edit-stale), 분석이 도는 중의 빼기·되돌리기는 409 busy(오류 글).
    [내보내기]는 누를 때 예약이 나가고(hold 는 비고 화면이 세우는 cap 이 없음) 서버가 앞 명령들 뒤에 정합니다.
    R1-04 의 한 번 다시 보내기는 서버가 화면을 모를 때(판 번호를 볼 때)를 위해 그대로 둡니다."""
    got = run_js(tmp_path, REFIX2_JS)
    edit = lambda labels, base: 'edit:{"action":"exclude","labels":[%d],"base_version":%d,"client":"w1","aid":null}' % (labels, base)
    assert got["editFirst"] == {"action": "exclude", "labels": [2], "base_version": 1, "client": "w1", "aid": None}, got["editFirst"]
    assert got["editSecondNow"] == [edit(4, 1)], "둘째 빼기도 누를 때 나가야 합니다: %s" % got["editSecondNow"]
    assert got["editAfterAnswer"] == [] and got["editAfterInfo"] == [], "누를 때 보낸 빼기를 다시 보내지 않습니다"
    assert got["editAid"] == ["a1", "a1"], got["editAid"]
    assert got["editStale"] == {"sent": [], "toasts": ["edit-stale:p1"], "errors": [], "queue": 0}, got["editStale"]
    assert got["editWhileRunning"] == {"sent": [edit(2, 1)], "queue": 0}, got["editWhileRunning"]
    assert got["editAfterReject"] == {"sent": [], "queue": 0}, got["editAfterReject"]
    assert got["editAfterJob"] == {"busy": {"sent": [], "errors": ["edit:p1"], "toasts": []},
                                   "done": {"sent": [], "toasts": []}, "queue": 0}, got["editAfterJob"]
    assert got["undoPress"] == ['undo:{"base_version":1,"client":"w1"}'], got["undoPress"]
    assert got["exportPress"] == {"exports": 1, "toasts": ["export-after-running:p1"], "after": None, "hold": [],
                                  "seqs": {"p1": 2}}, got["exportPress"]
    assert got["undoBusy"] == {"sent": [], "errors": ["edit:p1"]}, got["undoBusy"]
    assert got["exportAfterJob"] == {"sent": [], "caps": 0}, got["exportAfterJob"]
    assert got["exportOtherGone"] == {"caps": [], "after": False, "queue": 0, "gone": ["p1"]}, got["exportOtherGone"]
    assert got["exportOtherError"] == {"caps": 0, "chain": ["analyze"], "after": False, "queue": 0, "refused": False}, \
        got["exportOtherError"]
    assert got["scaleQueued"] == {"press": ['scale:{"method":"dpi","dpi":450,"base_version":1,"client":"w1","opened":1}'],
                                  "fol": [], "end": 0, "last": [], "errors": []}, got["scaleQueued"]
    assert got["scaleResend"] == {"sent": ['scale:{"method":"dpi","dpi":450,"base_version":2,"client":"w1","opened":1}'],
                                  "errors": []}, got["scaleResend"]
    assert got["scaleResendTwice"] == {"sent": [], "errors": ["scale:p1"]}, got["scaleResendTwice"]
    assert got["scaleOtherWindow"] == {"sent": [], "errors": ["scale:p1"]}, got["scaleOtherWindow"]
    # 다른 창이 넣은(또는 함께 실은) 작업이 끝난 충돌은 다시 보내지 않음(흐름 scale_held_ctrl_s_conflict 와 같은 꼴)
    assert got["scaleOtherJob_w2"] == {"sent": [], "errors": ["scale:p1"]}, got["scaleOtherJob_w2"]
    assert got["scaleOtherJob_w1_w2"] == {"sent": [], "errors": ["scale:p1"]}, got["scaleOtherJob_w1_w2"]


REFIX3_JS = r"""
const sentOf3 = (list) => pick(list, 'http').filter((c) => c.kind !== 'info').map((c) => c.kind + ':' + (c.id || ''));
const toastsOf = (list) => pick(list, 'note').filter((c) => c.what === 'toast').map((c) => c.source);
/** 이미 만든 화면(st)에서 사진 id 를 골라 다 읽음(사진 상태 o, 되돌리기 기록 hist) */
function openOn(st, id, o, hist) {
  const load = only(step(st, { t: 'select', id: id }), 'http', 'load');
  const ask = only(reply(st, load, { http: 200, state: 'done' }), 'http', 'info');
  return reply(st, ask, Object.assign(info(Object.assign({ id: id, rev: 2 }, o || {})), { history: hist || { can_undo: true, can_redo: false } }));
}
const exportsOf = (W) => W.notes.filter((n) => n.c === 'export').length;
// 고치기 전 규칙(읽기 함수가 없음)에도 같은 걸음을 돌려 견줄 수 있게, 없는 읽기 함수는 null 로 봅니다
const read = (f, st, id) => (typeof S[f] === 'function' ? S[f](st, id) : null);
const conflictsOf = (W) => W.log.filter((l) => l.indexOf('version_conflict') >= 0).length;
const res = {};

// R2-01: 편집(또는 되돌리기)의 답 전에 친 dpi 는 그 답과 판이 오른 사진 상태를 받을 때까지 줄에 섰다가 그 판 번호로 나감
for (const kind of ['edit', 'undo']) {
  const st = S.create(ME, RECIPE);
  openOn(st, 'p1');
  const e = only(step(st, kind === 'edit' ? { t: 'edit', body: { action: 'exclude', labels: [2] } } : { t: 'undo' }), 'http', kind);
  const press = step(st, { t: 'scale', scale: { method: 'dpi', dpi: 450 } });
  const afterAnswer = reply(st, e, { http: 200, version: 2, changed: [kind === 'edit' ? 'exclusions' : 'analysis'] });
  const fol = only(afterAnswer, 'http', 'info');
  const last = reply(st, fol, Object.assign(info({ id: 'p1', rev: 3, version: 2 }), { history: { can_undo: true, can_redo: false } }));
  const sc = pick(last, 'http', 'scale');
  res['r201_' + kind] = { press: sentOf3(press), line: read('lineOf', st, 'p1'), afterAnswer: sentOf3(afterAnswer),
    last: sc.map((c) => c.body.base_version) };
}
// R2-01 의 세 때(dpi 를 편집의 답 전 / 답과 뒤따르는 사진 상태 사이 / 그 뒤에 침): 서버에 판 충돌이 없고 끝이 같음
for (const when of ['before', 'mid', 'after']) {
  const W = D.world(); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'edit', body: { exclude: [2] } }, '물체 빼기');
  if (when !== 'before') { D.both(W, { who: 'w1', kind: 'edit' }); }
  if (when === 'after') { D.both(W, { who: 'w1', kind: 'info' }); }
  D.user(W, 'w1', { t: 'scale', scale: 's9' }, 'dpi');
  if (when === 'before') { D.both(W, { who: 'w1', kind: 'edit' }); }
  D.drain(W);
  res['r201_order_' + when] = { conflicts: conflictsOf(W), scale: W.S.images.A.scale, version: W.S.images.A.version,
    errors: W.notes.filter((n) => n.what === 'error').map((n) => n.source) };
}
// R2-02: 내보낼 사진 묶음은 누를 때 정함. [재수정 6차] 누른 뒤의 빼기는 거절도 미룸도 없이 평소대로 나감(재수정 5차에는 잠금 동안이라
// 받지 않았고 3·4차에는 미뤘음). 예약이 먼저 서버에 닿아(창마다 차례) 그때 A 를 정하므로 내보낸 묶음에 A 가 들고, A 는 빠짐.
// 분석의 답이 빼기 앞에 닿든 뒤에 닿든 같음
const exportedIds = (W) => D.exports(W).map((e) => e.items ? e.items.map((x) => x.split(':')[0]).join('+') : e.error);
for (const early of [true, false]) {
  const W = D.world(); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
  if (early) { D.both(W, { who: 'w1', kind: 'analyze' }); }
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S');
  D.user(W, 'w1', { t: 'remove', id: 'A' }, 'A 빼기');
  D.drain(W);
  const locked = W.notes.filter((n) => n.source === 'export-locked').length;
  res['r202_' + early] = { locked: locked, removed: Boolean(W.S.images.A.removed), exports: exportsOf(W), exported: exportedIds(W),
    errors: W.notes.filter((n) => n.what === 'error').map((n) => n.source + ':' + ((n.error || {}).code || '')) };
}
// R2-02 의 다른 쪽: [내보내기]를 누르기 전에 보낸 빼기는 그 답을 받은 뒤에 내보냄(빠진 사진 없이). 빼기 답이 누름 앞이든 뒤든 같음
for (const early of [true, false]) {
  const W = D.world({ analyzedB: true }); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'remove', id: 'A' }, 'A 빼기');
  if (early) { D.both(W, { who: 'w1', kind: 'remove' }); }
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S');
  const atPress = exportsOf(W);
  D.drain(W);
  res['r202pre_' + early] = { atPress: atPress, removed: Boolean(W.S.images.A.removed), exports: exportsOf(W), exported: exportedIds(W) };
}
// R2-03: 규칙이 받아들인 장은 화면에 넘기는 장과 다른 물건(화면이 그 칸을 고쳐도 규칙의 판 번호가 낮아지지 않음)
{
  const a = open({ rev: 2, version: 3 });
  const v = only(a.out, 'view');
  const same = v.snap === a.st.images.p1.snap;
  v.snap.version = 1;
  res.r203 = { same: same, ruleVersion: S.version(a.st, 'p1') };
}
// R2-04: 다른 사진(p1)의 축척이 답을 기다리는 동안에도 p2 의 되돌리기는 p2 의 줄만 봄. 되돌릴 것이 없으면 보내지 않음(줄에도 두지 않음)
{
  const st = S.create(ME, RECIPE);
  openOn(st, 'p1');
  only(step(st, { t: 'scale', scale: { method: 'dpi', dpi: 450 } }), 'http', 'scale');
  openOn(st, 'p2', { analyzed: false }, { can_undo: false, can_redo: false });
  const none = step(st, { t: 'undo' });
  res.r204none = { sent: sentOf3(none), queue: st.queue.length };
  const st2 = S.create(ME, RECIPE);
  openOn(st2, 'p1');
  only(step(st2, { t: 'scale', scale: { method: 'dpi', dpi: 450 } }), 'http', 'scale');
  openOn(st2, 'p2', { analyzed: false }, { can_undo: true, can_redo: false });
  res.r204some = sentOf3(step(st2, { t: 'undo' }));
}
// R2-05: 앞 편집의 답만 기다리면 '앞서 누른 작업이 끝나면…', 분석 요청이 가는 중이면 '분석이 끝나면…'
{
  let st = S.create(ME, RECIPE);
  openOn(st, 'p1');
  step(st, { t: 'edit', body: { action: 'exclude', labels: [2] } });
  res.r205edit = toastsOf(step(st, { t: 'export', payload: { images: ['p1'] }, ids: null, draft: null }));
  st = S.create(ME, RECIPE);
  openOn(st, 'p1');
  change(st, { k: 'K1' });
  res.r205analysis = toastsOf(step(st, { t: 'export', payload: { images: ['p1'] }, ids: null, draft: null }));
}
// R2-07 의 규칙 쪽: 되돌리기의 답 전에 누른 빼기. [재수정 7차] 누를 때 보던 분석의 보관본 번호(a7)를 싣고 바로 나가며, 서버가 되돌리기
// 뒤에 처리할 때 분석이 바뀌었으면 409 edit_stale 로 받지 않고 화면은 알림(edit-stale)을 띄움. 바뀌지 않았으면(기록만) 서버가 처리함
for (const changes of [true, false]) {
  const st = S.create(ME, RECIPE);
  openOn(st, 'p1', { done: { job_id: 'j7', rev: 2, since: 1, by: ['w1'] }, aid: 'a7' });
  const u = only(step(st, { t: 'undo' }), 'http', 'undo');
  const press = step(st, { t: 'edit', body: { action: 'exclude', labels: [2] } });
  const e = only(press, 'http', 'edit');
  const fol = only(reply(st, u, { http: 200, version: 2, changed: [changes ? 'analysis' : 'exclusions'] }), 'http', 'info');
  const last = reply(st, fol, Object.assign(info({ id: 'p1', rev: 3, version: 2, aid: changes ? 'a6' : 'a7',
    settings: changes ? { method: 'otsu', value: null, resolved: { k: 'K0', t: 't0' } } : clone(BASE),
    done: { job_id: 'j7', rev: 2, since: 1, by: ['w1'] } }), { history: { can_undo: false, can_redo: true } }));
  const ans = reply(st, e, changes ? { http: 409, error: { code: 'edit_stale' } } : { http: 200, version: 3, changed: ['exclusions'] });
  res['r207_' + changes] = { press: sentOf3(press), aid: e.body.aid, sent: sentOf3(last).concat(sentOf3(ans)),
    toasts: toastsOf(last).concat(toastsOf(ans)), queue: st.queue.length };
}
// R3-02: A 의 분석 작업 끝을 받고 그 사진 상태를 아직 받지 못한 때 [수동 값]만 고르고 B 로 옮겨 Ctrl+S. A 의 사진 상태가 누름 앞에
// 닿든 뒤에 닿든 같게 막음(보내지 않은 설정. 짝 시험이 고치기 전 규칙에서 찾은 p-running-toggle-pick-switch-export 의 차례)
for (const early of [true, false]) {
  const W = D.world({ analyzedB: true }); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
  D.both(W, { who: 'w1', kind: 'analyze' }); D.both(W, { who: 'w1', kind: 'info' });
  D.job(W, 'done'); D.end(W, 'w1', 'j1'); D.srv(W, { who: 'w1', kind: 'info', id: 'A' });
  if (early) { D.rcv(W, { who: 'w1', kind: 'info', id: 'A' }); }
  D.user(W, 'w1', { t: 'change', change: { method: 'manual' }, draft: null }, '[수동 값]만');
  D.user(W, 'w1', { t: 'select', id: 'B' }, 'B 고름');
  D.both(W, { who: 'w1', kind: 'load', id: 'B' }); D.both(W, { who: 'w1', kind: 'info', id: 'B' });
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S');
  D.drain(W);
  res['r302_' + early] = { exports: exportsOf(W), unsent: W.notes.filter((n) => n.source === 'export-unsent').map((n) => n.ids) };
}
// R3-03: 이어 내보내기를 걸어 둔 채 B 로 옮겨 Ctrl+S 를 또 누르면 걸어 둔 것을 그만두고 새로 누른 것만 냄(누른 [내보내기]마다 끝이
// 한 번. 예전에는 B 에서 바로 내보낸 뒤 걸어 둔 A 의 것도 나가 첫 누름의 끝이 둘). 짝 시험이 고치기 전 규칙에서 찾은
// p-running-toggle-export-switch-export 의 차례. A 의 분석 답이 둘째 누름 앞에 닿으면 첫 내보내기가 이미 나갔으므로 둘(탐색기는 이어
// 내보내기가 걸려 있는지를 사용자가 본 것으로 적어 두 길을 다른 동작으로 봄)
// [재수정 4차] 걸어 둔 것을 바꿔 걸던 것을 없앰: 앞 [내보내기]의 요청의 답을 받기 전에 또 누른 것은 받지 않고 알림(export-again)을 띄움.
// 앞 내보내기가 나가 그 답을 받은 뒤(early)에 누르면 새로 내보냄(둘). 받지 않은 누름의 알림 수도 적습니다
for (const early of [true, false]) {
  const W = D.world({ analyzedB: true }); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S');
  D.user(W, 'w1', { t: 'select', id: 'B' }, 'B 고름');
  if (early) { D.drain(W); }
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S 또');
  D.drain(W);
  res['r303_' + early] = exportsOf(W);
  res['r303again_' + early] = W.notes.filter((n) => n.source === 'export-again').length;
  res['r303done_' + early] = D.exports(W).map((e) => e.items || e.error);
}
Object.assign(out, res);
"""


def test_refix3_사진마다_한_줄_규칙과_내보낼_묶음은_누를_때_정함(tmp_path):
    """재수정 3차(2026-12-12) 규칙 쪽. 사진을 바꾸는 요청(축척·물체 편집·되돌리기·다시 하기·목록에서 빼기)은 그 사진에 답을 기다리는
    요청이 있거나 작업 끝을 받고 판이 오른 사진 상태를 아직 받지 못했으면 그 사진의 줄에 섰다가 나가고, 판 번호는 보낼 때 가장 새로
    받아들인 상태에서 읽습니다. 다른 사진의 요청은 막지 않습니다. 설정 분석 요청은 줄 밖(R16 그대로).
      R2-01  편집·되돌리기의 답 전에 친 dpi: 줄에 섰다가 판 2 로 나감. 세 때(답 전·답과 사진 상태 사이·뒤) 모두 판 충돌 없이 같음
      R2-02  누른 뒤의 빼기는 [재수정 6차] 평소대로 나가고 내보낸 묶음에 A 가 듦(예약이 먼저 서버에 닿아 정함).
             누르기 전에 보낸 빼기는 서버에서 먼저 처리되어 A 가 빠짐
      R2-03  받아들인 장은 화면에 넘기는 장과 다른 물건
      R2-04  다른 사진의 축척이 돌아도 되돌릴 것이 없는 사진의 되돌리기는 보내지 않고, 있으면 바로 보냄
      R2-05  편집의 답만 기다리면 [재수정 6차] 알림 없음(편집이 예약보다 먼저 서버에서 처리됨), 분석이면 export-after-running
      R2-07  되돌리기가 분석을 바꾸면 줄의 빼기를 보내지 않고 알림, 기록만 바꾸면 보냄
      R3-02  작업 끝을 받고 사진 상태를 기다리는 사진에서 [수동 값]만 고르고 다른 사진에서 Ctrl+S: 두 차례 모두 막음
      R3-03  다른 사진에서 또 누른 Ctrl+S 는 [재수정 6차] 늘 따로 내보냄(두 번 누르면 둘. R4-04). 앞 답이 언제 닿든 같은 내용
    [재수정 7차 R6-01~R6-03] 줄은 화면에 두지 않고 서버가 창마다 cseq 차례로 받습니다(누른 명령은 다 누를 때 나감). 그래서
      R2-01  dpi 는 누를 때 나가고(판 번호는 서버가 아는 화면이라 보지 않음) 세 때 모두 판 충돌 없이 같은 끝
      R2-02  분석이 도는 동안 누른 빼기는 서버가 409 busy 로 받지 않고 오류 글이 뜸(답이 언제 닿든 같음). 예약이 먼저 정한 묶음에 A 가 듦
      R2-07  빼기는 누를 때 보던 분석의 보관본 번호(aid)를 싣고, 서버가 처리할 때 분석이 바뀌었으면 409 edit_stale(알림 edit-stale)"""
    got = run_js(tmp_path, DRIVE + REFIX3_JS)
    for kind in ("edit", "undo"):
        assert got["r201_" + kind] == {"press": ["scale:p1"], "line": True, "afterAnswer": [], "last": []}, (kind, got["r201_" + kind])
    for when in ("before", "mid", "after"):
        assert got["r201_order_" + when] == {"conflicts": 0, "scale": "s9", "version": 3, "errors": []}, (when, got["r201_order_" + when])
    for early in ("true", "false"):
        assert got["r202_" + early] == {"locked": 0, "removed": False, "exports": 1, "exported": ["A"], "errors": ["remove:busy"]}, \
            (early, got["r202_" + early])
        assert got["r202pre_" + early] == {"atPress": 1, "removed": True, "exports": 1, "exported": ["B"]}, got["r202pre_" + early]
    assert got["r203"] == {"same": False, "ruleVersion": 3}
    assert got["r204none"] == {"sent": [], "queue": 0}
    assert got["r204some"] == ["undo:p2"]
    assert got["r205edit"] == []          # [재수정 6차] 편집은 예약보다 먼저 서버에 닿아 처리되므로 기다릴 것이 없음
    assert got["r205analysis"] == ["export-after-running"]
    assert got["r207_true"] == {"press": ["edit:p1"], "aid": "a7", "sent": [], "toasts": ["edit-stale"], "queue": 0}, got["r207_true"]
    assert got["r207_false"] == {"press": ["edit:p1"], "aid": "a7", "sent": [], "toasts": [], "queue": 0}, got["r207_false"]
    assert got["r302_true"] == got["r302_false"] == {"exports": 0, "unsent": [["A"]]}, (got["r302_true"], got["r302_false"])
    assert (got["r303_true"], got["r303_false"]) == (2, 2)
    assert (got["r303again_true"], got["r303again_false"]) == (0, 0)
    assert got["r303done_true"] == got["r303done_false"], (got["r303done_true"], got["r303done_false"])


REFIX4_JS = r"""
// [재수정 4차] 지적마다 같은 걸음을 고친 규칙과 고치기 전 규칙(PLANTIMG_SYNC_RULES·SYNC_PATH 로 바꿈)에 돌려 견줍니다
const servedKinds = (W) => W.log.filter((l) => l.indexOf('서버가 받음: ') >= 0).map((l) => l.replace(/^.*서버가 받음: \w+ 의 (\w+)\(.*$/, '$1'));
const errSources = (W) => W.notes.filter((n) => n.what === 'error').map((n) => n.source);
const toastSources = (W) => W.notes.filter((n) => n.what === 'toast').map((n) => n.source);
// [재수정 6차] 내보낸 내용은 서버(모형)가 정합니다: 끝난 내보내기마다 사진별 {id, k, t, 축척, 뺀 물체 횟수}
const itemsOf = (W) => D.exports(W).map((e) => e.items ? e.items.map((x) => { const i = x.indexOf(':'); const v = JSON.parse(x.slice(i + 1));
  return { id: x.slice(0, i), k: v[2], t: v[3], scale: v[4], ex: v[5] }; }) : e.error);
const exportsOf = (W) => W.notes.filter((n) => n.c === 'export').length;
const fresh = (o) => D.world(o);
const r4 = {};

// R3-01(흐름 X1 꼴): A 에서 물체 빼기(2번)의 답을 기다리는 동안 Ctrl+S 뒤 물체 빼기(4번). 내보내기는 누를 때까지 누른 것(2번)만 싣고,
// [재수정 6차] 4번 빼기는 평소대로 나가 사진에 적용됨(재수정 5차에는 잠금 동안이라 받지 않았고, 4차에는 답 뒤로 미룸)
{
  const W = fresh(); D.open(W, 'w1', 'A');
  const v0 = W.S.images.A.version;
  D.user(W, 'w1', { t: 'edit', body: { exclude: [2] } }, 'Delete(2번)');
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S');
  D.user(W, 'w1', { t: 'edit', body: { exclude: [4] } }, 'Delete(4번)');
  D.drain(W);
  const got = itemsOf(W);
  r4.r301 = { exports: got.length, editsAtExport: got.length && got[0].length ? got[0][0].ex : null, editsAtEnd: W.S.images.A.version - v0,
    toasts: toastSources(W).filter((s) => s === 'export-defer' || s === 'export-locked') };
}
// R3-02: A 의 분석이 도는 동안 Ctrl+S 뒤 세기 칸에 T2(바로 보내는 칸). 내보낸 내용에 T2 가 들지 않아야 함(답이 언제 닿든).
// [재수정 6차] T2 는 평소대로 나가 사진에 적용됨(재수정 5차에는 받지 않고 알림)
for (const early of [false, true]) {
  const W = fresh(); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S');
  if (early) { D.both(W, { who: 'w1', kind: 'analyze' }); }
  D.user(W, 'w1', { t: 'change', change: { settings: { t: 'T2' } } }, 'T2');
  D.drain(W);
  const got = itemsOf(W);
  r4['r302_' + early] = { exports: got.length, tAtExport: got.length ? got[0][0].t : null, kAtExport: got.length ? got[0][0].k : null,
    tAtEnd: W.S.images.A.settings.given.t,
    locked: toastSources(W).filter((s) => s === 'export-locked').length, ov: S.overlayOf(W.clients.w1, 'A') };
}
// R3-03: 물체 빼기의 답을 기다리는 동안 Ctrl+Z 를 누르고(줄에 섬) 설정을 바꿈. 설정의 분석 요청은 되돌리기 뒤에 서버에 닿아야 함
{
  const W = fresh(); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'edit', body: { exclude: [5] } }, 'Delete');
  D.user(W, 'w1', { t: 'undo' }, 'Ctrl+Z');
  D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K2' } } }, 'K2');
  D.drain(W);
  r4.r303 = { served: servedKinds(W).filter((k) => k === 'edit' || k === 'undo' || k === 'analyze'), k: W.S.images.A.settings.given.k };
}
// R3-04: 물체 빼기의 답을 기다리는 동안 숫자 칸에 T1(0.5초 기다림)을 치고 목록에서 A 를 뺌(줄에 섬). 빼기를 누를 때 기다림을 지워, 빼기가
// 줄에 있는 동안 0.5초가 지나도 숫자를 보내지 않아야 함(보통 차례처럼 버림)
{
  const W = fresh(); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'edit', body: { exclude: [5] } }, 'Delete');
  D.user(W, 'w1', { t: 'change', change: { settings: { t: 'T1' } }, wait: true }, 'T1(0.5초)');
  D.user(W, 'w1', { t: 'remove', id: 'A' }, '목록에서 빼기');
  const waitAfterRemove = S.waitOf(W.clients.w1);
  if (waitAfterRemove) { D.timer(W, 'w1'); }
  D.drain(W);
  r4.r304 = { waitAfterRemove: waitAfterRemove, analyzeSent: servedKinds(W).indexOf('analyze') >= 0, removed: Boolean(W.S.images.A.removed) };
}
// R3-06(흐름 X9b 꼴): w1 의 물체 빼기(2번)가 서버에 닿고 답을 기다리는 동안 다른 창 w2 가 5번을 뺌. 그 뒤 w1 이 Ctrl+Z(줄에 섬). w1 의
// 되돌리기는 누를 때 보지 못한 w2 의 변경 위에서 받아들여지면 안 됨 → 받지 않고 글이 남음(보통 차례와 같은 끝).
// [재수정 5차 P1] 서버가 '그 창이 맞닿지 않은 남의 바꿈'으로 판정(409 other_changed). w2 도 w1 의 빼기 뒤 처음 누른 빼기는 같은 까닭으로
// 받지 않고(화면이 사진 정보로 w1 의 빼기를 보았어도), 다시 누르면 받음
{
  const W = fresh(); D.open(W, 'w1', 'A'); D.open(W, 'w2', 'A');
  D.user(W, 'w1', { t: 'edit', body: { exclude: [2] } }, 'w1 Delete(2번)');
  D.srv(W, { who: 'w1', kind: 'edit' });
  D.tick(W, 'w2'); D.both(W, { who: 'w2', kind: 'info' });
  D.user(W, 'w2', { t: 'edit', body: { exclude: [5] } }, 'w2 Delete(5번)'); D.both(W, { who: 'w2', kind: 'edit' });
  const w2First = W.log.some((l) => /w2 의 edit.*→ 409/.test(l));
  D.user(W, 'w2', { t: 'edit', body: { exclude: [5] } }, 'w2 Delete(5번) 다시'); D.both(W, { who: 'w2', kind: 'edit' });
  D.both(W, { who: 'w2', kind: 'info' });
  const vOther = W.S.images.A.version;
  D.user(W, 'w1', { t: 'undo' }, 'w1 Ctrl+Z');
  D.drain(W);
  r4.r306 = { w2First: w2First, otherKept: W.S.images.A.version === vOther, undoAccepted: W.log.some((l) => /w1 의 undo.*→ 200/.test(l)),
    errors: W.notes.filter((n) => n.who === 'w1' && n.what === 'error').map((n) => n.source + ':' + n.status + ':' + (n.error ? n.error.code : '')) };
}
// 짝 시험이 찾은 것: A 에 축척을 넣고(분석이 돎) B 로 옮겨 Ctrl+S. A 의 축척 뒤따름 답이 Ctrl+S 앞에 닿든 뒤에 닿든 A 의 분석이 끝난 내용으로
// 내보냄([재수정 6차] 서버가 그 작업에 핀)
for (const early of [false, true]) {
  const W = fresh(); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'scale', scale: 's1' }, 'dpi s1');
  D.both(W, { who: 'w1', kind: 'scale' });
  if (early) { D.both(W, { who: 'w1', kind: 'info', id: 'A' }); }
  D.user(W, 'w1', { t: 'select', id: 'B' }, 'B 고름');
  D.both(W, { who: 'w1', kind: 'load', id: 'B' }); D.both(W, { who: 'w1', kind: 'info', id: 'B' });
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S');
  D.drain(W);
  const got = itemsOf(W);
  r4['pairScale_' + early] = { exports: got.length, A: got.length ? got[0].filter((x) => x.id === 'A').map((x) => x.scale) : null };
}
// [재수정 6차] 또 누른 [내보내기]는 늘 따로 내보냄(R4-04. 재수정 4·5차에는 앞 요청의 답 전이면 받지 않고 알림)
{
  const W = fresh(); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S');
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S 또(이어 내보내기 기다림)');
  D.drain(W);
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S 또(요청이 감)');
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S 또');
  D.drain(W);
  r4.again = { exports: exportsOf(W), done: itemsOf(W).length, again: toastSources(W).filter((s) => s === 'export-again').length };
}
Object.assign(out, r4);
"""


def test_refix4_내보내기_울타리와_줄에_선_분석과_누를_때의_판(tmp_path):
    """재수정 4차(2026-12-12) 규칙 쪽. 지적마다 흐름 걸음(X1·X2·x16·X3·X9b)과 같은 꼴을 걸음 도구로 돌립니다. 고치기 전 규칙(dfa2867 의
    sync.js)으로 같은 걸음을 돌리면 아래 값이 모두 다릅니다(r301 editsAtExport 2, r302 tAtExport 'T2', r303 분석이 되돌리기 앞,
    r304 waitAfterRemove 'A'·analyzeSent, r306 되돌리기가 받아들여짐, pairScale_true 걸지 않고 판 1 로 내보냄, again 세 번 내보냄).
      R3-01  [내보내기]를 누른 뒤의 물체 빼기는 내보낸 판에 들지 않음. [재수정 6차] 평소대로 나가 사진에 적용됨(5차는 받지 않고 알림)
      R3-02  누른 뒤 친 설정은 답이 언제 닿든 내보낸 내용에 들지 않음. [재수정 6차] 평소대로 나가 사진에 적용됨(5차는 받지 않고 알림)
      R3-03  줄에 선 되돌리기 뒤에 바꾼 설정의 분석 요청은 되돌리기 뒤에 서버에 닿음(분석이 되돌리기를 앞지르지 않음)
      R3-04  목록 빼기를 누를 때 0.5초 기다림을 지움(줄에 선 동안 숫자가 나가지 않음)
      R3-06  줄에 선 되돌리기는 그 사이 다른 창의 변경이 있으면 409 로 받지 않음(글이 남음). [재수정 5차 P1] 서버가 판정(other_changed)
      짝 시험  다른 사진에 내가 건 분석이 돌면 Ctrl+S 는 그 분석의 내용으로 내보냄(축척 뒤따름 답이 Ctrl+S 앞에 닿든 뒤에 닿든)
      again  [재수정 6차] 누른 [내보내기]마다 내보냄(R4-04. 4·5차는 앞 요청의 답 전이면 받지 않고 알림)"""
    got = run_js(tmp_path, DRIVE + REFIX4_JS, extra_env={"RULES_PATH": os.path.join(ROOT, "tools", "sync_model", "rules.js")})
    assert got["r301"] == {"exports": 1, "editsAtExport": 1, "editsAtEnd": 2, "toasts": []}, got["r301"]
    for early in ("false", "true"):
        assert got["r302_" + early] == {"exports": 1, "tAtExport": "t0", "kAtExport": "K1", "tAtEnd": "T2", "locked": 0, "ov": None}, \
            (early, got["r302_" + early])
    assert got["r303"] == {"served": ["edit", "undo", "analyze"], "k": "K2"}, got["r303"]
    assert got["r304"] == {"waitAfterRemove": None, "analyzeSent": False, "removed": True}, got["r304"]
    assert got["r306"] == {"w2First": True, "otherKept": True, "undoAccepted": False, "errors": ["edit:409:other_changed"]}, got["r306"]
    for early in ("false", "true"):
        assert got["pairScale_" + early] == {"exports": 1, "A": ["s1"]}, (early, got["pairScale_" + early])
    assert got["again"] == {"exports": 4, "done": 4, "again": 0}, got["again"]


REFIX5_JS = r"""
// [재수정 5차] 지적마다 같은 걸음을 고친 규칙과 고치기 전 규칙(PLANTIMG_SYNC_RULES·PLANTIMG_SYNC_SERVER·SYNC_PATH 로 바꿈)에 돌려 견줍니다
const servedKinds = (W) => W.log.filter((l) => l.indexOf('서버가 받음: ') >= 0).map((l) => l.replace(/^.*서버가 받음: \w+ 의 (\w+)\(.*$/, '$1'));
const errOf = (W, who) => W.notes.filter((n) => n.who === who && n.what === 'error').map((n) => n.source + ':' + n.status + ':' + (n.error ? n.error.code : ''));
const toastsOf = (W, who) => W.notes.filter((n) => n.who === who && n.what === 'toast').map((n) => n.source);
const goneOf = (W, who) => W.notes.filter((n) => n.who === who && n.what === 'gone').map((n) => n.id);
const r5 = {};

// R4-02(흐름 Y2 꼴의 줄 갈래): A 에서 물체 빼기의 답을 기다리는 동안 숫자 칸에 받지 않는 값(X1)을 침(0.5초 뒤 분석이 줄에 섬) → B 로 갔다가
// A 로 돌아옴 → 줄이 풀려 X1 이 나가 400. 떠나기 전에 선 요청의 거절은 이미 보낸 요청의 거절처럼 글을 띄우지 않음(답이 돌아온 뒤에 닿아도).
// 돌아와서 다시 친 X2 는 그 항목에 합치지 않고 새로 서서, 그 거절 글은 띄움
for (const again of [false, true]) {
  const W = D.world(); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'edit', body: { exclude: [2] } }, 'Delete(2번)');
  D.user(W, 'w1', { t: 'change', change: { settings: { t: 'X1' } }, wait: true }, '숫자 X1(받지 않는 값)');
  D.timer(W, 'w1');
  D.user(W, 'w1', { t: 'select', id: 'B' }, 'B 고름');
  D.both(W, { who: 'w1', kind: 'load', id: 'B' }); D.both(W, { who: 'w1', kind: 'info', id: 'B' });
  D.user(W, 'w1', { t: 'select', id: 'A' }, 'A 로 돌아옴');
  for (const k of ['load', 'info']) { if (W.net.some((m) => m.phase === 'req' && m.kind === k && m.id === 'A')) { D.both(W, { who: 'w1', kind: k, id: 'A' }); } }
  if (again) { D.user(W, 'w1', { t: 'change', change: { settings: { t: 'X2' } }, wait: true }, '숫자 X2(받지 않는 값)'); D.timer(W, 'w1'); }
  D.drain(W);
  r5['r402_' + again] = { errors: errOf(W, 'w1'), analyzeSent: servedKinds(W).filter((k) => k === 'analyze').length, t: W.S.images.A.settings.given.t };
}
// R4-06(흐름 Y14 꼴): w1 이 A 에 보낸 바꾸는 요청(분석·물체 빼기·되돌리기)이 서버에 닿기 전에 다른 창 w2 가 A 를 목록에서 뺌 → 404 not_found_image.
// 오류 글 없이 빠짐(gone)으로 봄(목록 묻기로 먼저 알았을 때와 같은 끝)
for (const kind of ['analyze', 'edit', 'undo']) {
  const W = D.world(); D.open(W, 'w1', 'A'); D.open(W, 'w2', 'A');
  if (kind === 'undo') { D.user(W, 'w1', { t: 'edit', body: { exclude: [2] } }, 'Delete(2번)'); D.drain(W); }
  if (kind === 'analyze') { D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1'); }
  if (kind === 'edit') { D.user(W, 'w1', { t: 'edit', body: { exclude: [3] } }, 'Delete(3번)'); }
  if (kind === 'undo') { D.user(W, 'w1', { t: 'undo' }, 'Ctrl+Z'); }
  D.user(W, 'w2', { t: 'remove', id: 'A' }, 'w2 가 A 를 목록에서 뺌'); D.both(W, { who: 'w2', kind: 'remove' });
  D.both(W, { who: 'w1', kind: kind, id: 'A' });
  D.drain(W);
  r5['r406_' + kind] = { errors: errOf(W, 'w1'), gone: goneOf(W, 'w1'), current: W.clients.w1.current };
}
// R4-01(흐름 Y3b 꼴): K1 의 분석 요청이 가는 동안 Ctrl+S → 그 요청이 끊김(오프라인) → Delete(2번) → 연결이 돌아옴. [재수정 6차] 빼기는
// 거절도 미룸도 없이 평소대로 나감(5차에는 잠금 동안이라 받지 않았고 4차에는 미뤘다가 다시 이어진 뒤 보냄). 예약은 끊긴 K1 을 화면이
// 다시 보내고 답을 받은 뒤의 cap 으로 정함
{
  const W = D.world(); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S');
  D.lose(W, { who: 'w1', kind: 'analyze' });
  D.user(W, 'w1', { t: 'edit', body: { exclude: [2] } }, 'Delete(2번, 끊긴 동안)');
  D.online(W, 'w1');
  D.drain(W);
  const exports = W.notes.filter((n) => n.c === 'export').length;
  r5.r401 = { exports: exports, editServed: servedKinds(W).indexOf('edit') >= 0, locked: toastsOf(W, 'w1').filter((s) => s === 'export-locked').length,
    done: D.exports(W).map((e) => e.items || e.error) };
}
// R4-03(흐름 Y4 꼴): 조용한 A 에서 Ctrl+S → Ctrl+Z → 다른 창 w2 가 5번을 뺌. 사용자 차례대로 서버에 닿으면(되돌리기가 w2 앞) 내보내기 요청의
// 답이 Ctrl+Z 앞에 닿든 뒤에 닿든 되돌리기가 받아들여져야 함. [재수정 6차] Ctrl+Z 는 누를 때 바로 나감(4차에는 내보내기 답 뒤로 미뤄 w2 뒤에
// 닿아 409, 5차에는 잠금 동안이라 받지 않음 — 둘 다 답 차례에 따라 갈림)
for (const early of [false, true]) {
  const W = D.world(); D.open(W, 'w1', 'A'); D.open(W, 'w2', 'A');
  D.user(W, 'w1', { t: 'edit', body: { exclude: [3] } }, 'Delete(3번)'); D.drain(W);
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S');
  if (early) { D.both(W, { who: 'w1', kind: 'export' }); }
  D.user(W, 'w1', { t: 'undo' }, 'Ctrl+Z');
  const undoSentAtPress = W.net.some((m) => m.who === 'w1' && m.phase === 'req' && m.kind === 'undo');
  if (undoSentAtPress) { D.srv(W, { who: 'w1', kind: 'undo' }); }          // 사용자 차례: 되돌리기가 w2 의 빼기보다 먼저 서버에 닿음
  D.tick(W, 'w2'); D.both(W, { who: 'w2', kind: 'info' });
  D.user(W, 'w2', { t: 'edit', body: { exclude: [5] } }, 'w2 Delete(5번)'); D.srv(W, { who: 'w2', kind: 'edit' });
  D.drain(W);
  r5['r403_' + early] = { undoSentAtPress: undoSentAtPress, undoAccepted: W.log.some((l) => /w1 의 undo.*→ 200/.test(l)),
    locked: toastsOf(W, 'w1').filter((s) => s === 'export-locked').length, errors: errOf(W, 'w1'), version: W.S.images.A.version };
}
Object.assign(out, r5);
"""


def test_refix5_잠금_동안_누른_입력과_떠난_사진의_줄과_404_빠짐(tmp_path):
    """재수정 5차(2026-12-12) 규칙 쪽. 지적마다 흐름 걸음(Y2·Y14·Y3b·Y4)과 같은 꼴을 걸음 도구로 돌립니다. 고치기 전 규칙(2f0dad0 의
    sync.js·server_rules.js)으로 같은 걸음을 돌리면 아래 값이 다릅니다(r402_false 오류 글 analyze-request:400:bad_settings, r406 셋 모두 오류 글이 남고
    analyze·edit 는 gone 없음, r401 끊긴 동안 누른 빼기가 다시 이어진 뒤 서버에 닿음, r403 되돌리기가 서버에 닿음). 걸음은 24.16 에 적음.
      R4-02  떠나기 전에 줄에 선 분석의 거절은 돌아온 뒤에 닿아도 글을 띄우지 않음(이미 보낸 요청의 거절과 같은 끝). 돌아와서 친 값은 새 항목
      R4-06  다른 창이 뺀 사진에 보낸 분석·물체 빼기·되돌리기의 404 not_found_image 는 오류 글 없이 빠짐(gone)
      R4-01  [재수정 6차] 누른 뒤(끊긴 동안 포함) 누른 물체 빼기는 평소대로 나가고 내보낸 내용에 들지 않음(5차는 받지 않고 알림)
      R4-03  [재수정 6차] 누른 뒤 누른 Ctrl+Z 는 바로 나가 다른 창의 빼기보다 먼저 닿음: 내보내기 답의 차례와 상관없이 받아들여짐
             (4차는 내보내기 답 뒤로 미뤄 409, 5차는 받지 않음)"""
    got = run_js(tmp_path, DRIVE + REFIX5_JS, extra_env={"RULES_PATH": os.path.join(ROOT, "tools", "sync_model", "rules.js")})
    assert got["r402_false"] == {"errors": [], "analyzeSent": 1, "t": "t0"}, got["r402_false"]
    assert got["r402_true"] == {"errors": ["analyze-request:400:bad_settings"], "analyzeSent": 2, "t": "t0"}, got["r402_true"]
    for kind in ("analyze", "edit", "undo"):
        assert got["r406_" + kind] == {"errors": [], "gone": ["A"], "current": None}, (kind, got["r406_" + kind])
    # [재수정 6차] 누른 뒤의 빼기는 평소대로 나가고(잠금 글 없음) 내보낸 내용에는 들지 않음(cap 이 그 빼기보다 먼저 닿음)
    assert got["r401"] == {"exports": 1, "editServed": True, "locked": 0, "done": [['A:["otsu",null,"k0","t0","s0",0]']]}, got["r401"]
    for early in ("false", "true"):
        assert got["r403_" + early] == {"undoSentAtPress": True, "undoAccepted": True, "locked": 0, "errors": [], "version": 3}, \
            (early, got["r403_" + early])


REFIX6_JS = r"""
// [재수정 6차] 지적마다 같은 걸음을 두 답 차례(early: 앞 답이 누름 앞에 닿음)로 돌려 끝이 같은지 봅니다
const servedKinds = (W) => W.log.filter((l) => l.indexOf('서버가 받음: ') >= 0).map((l) => l.replace(/^.*서버가 받음: \w+ 의 (\w+)\(.*$/, '$1'));
const errOf = (W, who) => W.notes.filter((n) => n.who === who && n.what === 'error').map((n) => n.source + ':' + n.status + ':' + (n.error ? n.error.code : ''));
const itemsOf = (W) => D.exports(W).map((e) => e.items ? e.items.map((x) => { const i = x.indexOf(':'); const v = JSON.parse(x.slice(i + 1));
  return { id: x.slice(0, i), k: v[2], t: v[3], scale: v[4], ex: v[5] }; }) : e.error);
const exportsOf = (W, who) => W.notes.filter((n) => n.c === 'export' && n.who === who).length;
const r6 = {};
// R5-01(Z1 꼴): 조용한 A 에서 Ctrl+S → Delete(2번). 내보내기 요청의 답이 Delete 앞에 닿든 뒤에 닿든 Delete 는 바로 나가 받아들여지고
// 내보낸 내용에는 들지 않음(예전 잠금은 답이 앞이면 받고 뒤면 거절)
for (const early of [false, true]) {
  const W = D.world(); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S');
  if (early) { D.both(W, { who: 'w1', kind: 'export' }); }
  D.user(W, 'w1', { t: 'edit', body: { exclude: [2] } }, 'Delete(2번)');
  const sentAtPress = W.net.some((m) => m.who === 'w1' && m.phase === 'req' && m.kind === 'edit');
  D.drain(W);
  r6['z1_' + early] = { sentAtPress: sentAtPress, notes: W.notes.filter((n) => n.who === 'w1' && (n.what === 'error' || n.what === 'toast')).map((n) => n.source),
    done: itemsOf(W), ex: W.S.images.A.ex };
}
// R4-04(Y9 꼴): 모양 단추(K1) → Ctrl+S → Ctrl+S. 분석 요청의 답이 누름 앞에 닿든 뒤에 닿든 두 번 내보내고 둘 다 K1
for (const early of [false, true]) {
  const W = D.world(); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1');
  if (early) { D.both(W, { who: 'w1', kind: 'analyze' }); }
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S');
  D.user(W, 'w1', { t: 'export', payload: PAY, ids: null }, 'Ctrl+S 또');
  D.drain(W);
  r6['y9_' + early] = { exports: exportsOf(W, 'w1'), done: itemsOf(W) };
}
// R5-02(Z3 꼴): F5 로 되살린 창 w3(읽기 요청 없이 사진 정보만 물음) 이 아무것도 누르기 전에 w1 이 A 를 뺌. w3 의 첫 Ctrl+Z 는 w1 의 빼기를 화면이 받았든
// 아니든 409 other_changed(서버가 ?client= 로 w3 를 앎). 고치기 전에는 서버가 모르는 이름이라 받아들여 w1 의 빼기를 되돌림
for (const seen of [false, true]) {
  const W = D.world(); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'edit', body: { exclude: [2] } }, 'w1 Delete(2번)'); D.drain(W);
  D.addClient(W, 'w3'); D.user(W, 'w3', { t: 'select', id: 'A', resume: true }, 'w3 F5 되살림(읽기 요청 없음)'); D.drain(W);
  D.user(W, 'w1', { t: 'edit', body: { exclude: [3] } }, 'w1 Delete(3번)'); D.drain(W);
  if (seen) { D.tick(W, 'w3'); D.drain(W); }
  const v = W.S.images.A.version;
  D.user(W, 'w3', { t: 'undo' }, 'w3 Ctrl+Z');
  D.drain(W);
  r6['z3_' + seen] = { errors: errOf(W, 'w3'), kept: W.S.images.A.version === v };
}
// R5-03(Z22 꼴): 다른 창 w2 가 A 를 뺀 뒤 w1 이 [같은 폴더에 적용]. 그 빼기를 w1 화면이 받았든 아니든 같게 판정(창마다: 첫 줄 명령은
// 409 other_changed). 고치기 전에는 판 번호로 판정해 받았으면 받아들이고 아니면 409 version_conflict
for (const seen of [false, true]) {
  const W = D.world({ analyzedB: true }); D.open(W, 'w1', 'A'); D.open(W, 'w2', 'A');
  D.user(W, 'w1', { t: 'scale', scale: 's2' }, 'w1 dpi s2'); D.drain(W);
  D.tick(W, 'w2'); D.drain(W);
  // w2 의 첫 빼기는 w1 의 축척 뒤라 409 other_changed(재수정 5차 P1), 다시 누른 것이 받아들여짐
  D.user(W, 'w2', { t: 'edit', body: { exclude: [5] } }, 'w2 Delete(5번)'); D.drain(W);
  D.user(W, 'w2', { t: 'edit', body: { exclude: [5] } }, 'w2 Delete(5번) 다시'); D.drain(W);
  if (seen) { D.tick(W, 'w1'); D.drain(W); }
  D.user(W, 'w1', { t: 'folder' }, 'w1 [같은 폴더에 적용]');
  D.drain(W);
  r6['z22_' + seen] = { errors: errOf(W, 'w1'), Bscale: W.S.images.B.scale, served: servedKinds(W).filter((k) => k === 'folder').length };
}
// R5-03(Z4 꼴): A 에서 물체 빼기(답 기다림) 뒤 [같은 폴더에 적용]: 빼기의 답이 누름 앞이든 뒤든 줄을 지켜 그 빼기 뒤에 나가 받아들여짐
for (const early of [false, true]) {
  const W = D.world({ analyzedB: true }); D.open(W, 'w1', 'A');
  D.user(W, 'w1', { t: 'scale', scale: 's2' }, 'w1 dpi s2'); D.drain(W);
  D.user(W, 'w1', { t: 'edit', body: { exclude: [2] } }, 'Delete(2번)');
  if (early) { D.both(W, { who: 'w1', kind: 'edit' }); D.drain(W); }
  D.user(W, 'w1', { t: 'folder' }, '[같은 폴더에 적용]');
  D.drain(W);
  r6['z4_' + early] = { errors: errOf(W, 'w1'), Bscale: W.S.images.B.scale };
}
Object.assign(out, r6);
"""


def test_refix6_누른_때는_서버가_정하고_누른_뒤의_입력은_평소대로(tmp_path):
    """재수정 6차(2026-12-13) 규칙 쪽. 지적마다 재확인 5차의 꼴(Z1·Y9·Z3·Z22·Z4)을 걸음 도구로 두 답 차례에 돌립니다.
    고치기 전(8323582)의 sync.js·server_rules.js 로 돌리면 z1 의 Delete 가 잠금 글로 거절되고, y9 는 다시 누른 것을 받지 않으며(한 번),
    z3 는 w3 의 되돌리기가 받아들여지고, z22 는 seen 에 따라 받아들임/409 version_conflict 로 갈리고, folder 사건을 모릅니다.
      R5-01  누른 뒤의 Delete 는 내보내기 답의 차례와 상관없이 바로 나가 받아들여지고 내보낸 내용에는 들지 않음
      R4-04  두 번 누른 Ctrl+S 는 앞 답의 차례와 상관없이 두 번 내보냄(둘 다 누를 때의 K1)
      R5-02  서버가 사진 정보 물음(?client=)으로 처음 연 창을 알아, 그 창의 첫 줄 명령도 창마다 판정(409 other_changed)
      R5-03  [같은 폴더에 적용]은 그 사진의 줄 명령이고 서버가 창마다 판정(판 번호를 보지 않음)"""
    got = run_js(tmp_path, DRIVE + REFIX6_JS)
    for early in ("false", "true"):
        assert got["z1_" + early] == {"sentAtPress": True, "notes": [], "done": [[{"id": "A", "k": "k0", "t": "t0", "scale": "s0", "ex": 0}]],
                                      "ex": 1}, (early, got["z1_" + early])
        k1 = {"id": "A", "k": "K1", "t": "t0", "scale": "s0", "ex": 0}
        assert got["y9_" + early] == {"exports": 2, "done": [[k1], [k1]]}, (early, got["y9_" + early])
        assert got["z4_" + early] == {"errors": [], "Bscale": "s2@f"}, (early, got["z4_" + early])
    for seen in ("false", "true"):
        assert got["z3_" + seen] == {"errors": ["edit:409:other_changed"], "kept": True}, (seen, got["z3_" + seen])
        assert got["z22_" + seen] == {"errors": ["folder:409:other_changed"], "Bscale": "s0", "served": 1}, (seen, got["z22_" + seen])


# ---- [재수정 7차] 누를 때 바로 보냄: 서버의 창마다 cseq 차례가 전역 한 줄(R6-01~R6-04) ----
# 앞 요청의 답을 기다리는 동안 누른 명령·목록에서 빼기·분석 요청도 누를 때 보내고(줄·hold·cap 없음), 서버가 창마다 보낸 차례로 처리합니다.
# 고치기 전(재수정 6차) 규칙에서는 아래가 모두 줄에 서거나 hold·cap 을 만들어 실패합니다.

R7 = r"""
function goto(st, id, o) {
  const load = only(step(st, { t: 'select', id: id }), 'http', 'load');
  const ask = only(reply(st, load, { http: 200, state: 'done' }), 'http', 'info');
  return reply(st, ask, info(Object.assign({ id: id }, o || {})));
}
const EDIT = (n) => ({ t: 'edit', body: { action: 'exclude', labels: [n] } });
const EXPORT = { t: 'export', draft: null, payload: {} };
"""


def test_R7_W8_다른_사진의_편집_답을_기다려도_목록에서_빼기와_내보내기는_누를_때_보내고_hold_cap_이_없다(tmp_path):
    """R6-01(W8 꼴): p1 의 편집 답을 붙잡은 채 p2 로 옮겨 목록에서 p1 을 빼고 Ctrl+S. 빼기는 누를 때 나가고 내보내기는 hold 없이
    나갑니다(서버가 빼기 뒤에 내보내기를 받으므로 p1 은 내보내지 않음). 고치기 전: 빼기가 p1 의 줄에 서고 예약이 p1 을 hold 해, 빼기가
    서버에 닿을 때 빼기 직전 내용으로 p1 을 내보냄."""
    got = run_js(tmp_path, R7 + r"""
const st = open({ version: 3, rev: 3, aid: 'a1' }).st;
only(step(st, EDIT(2)), 'http', 'edit');                         // 답을 붙잡음
goto(st, 'p2', { version: 2, rev: 2, aid: 'a1' });
out.remove = kinds(step(st, { t: 'remove', id: 'p1' }));
const ex = step(st, EXPORT);
out.exp = pick(ex, 'export').map((c) => ({ hold: c.hold, seqs: c.seqs }));
out.caps = S.capsOf(st);
out.queued = S.queuedOf(st, 'p1');
""")
    assert "http:remove" in got["remove"], got
    assert got["exp"] == [{"hold": [], "seqs": {}}], got
    assert got["caps"] == [] and got["queued"] == [], got


def test_R7_W1_답을_기다리는_편집_뒤의_편집과_폴더_적용은_누를_때_보내고_편집은_보던_분석_번호를_싣는다(tmp_path):
    """R6-02·R6-03(W1·W1b 꼴): p1 에 편집 둘(첫 답 붙잡음) → p2 로 → Ctrl+S → p2 의 [같은 폴더에 적용]. 둘째 편집은 누를 때 보던 분석의
    보관본 번호(aid)를 싣고 바로 나가며, 폴더 적용도 바로 나갑니다(서버가 누른 차례로 처리하므로 폴더 적용이 둘째 편집을 앞지르지 않음).
    고치기 전: 둘째 편집이 줄에 서서 폴더 적용 뒤에 나가 edit-stale 로 버려지고, 내보내기가 p1 을 hold."""
    got = run_js(tmp_path, R7 + r"""
const st = open({ version: 3, rev: 3, aid: 'a7' }).st;
only(step(st, EDIT(2)), 'http', 'edit');
out.e2 = pick(step(st, EDIT(3)), 'http', 'edit').map((c) => ({ labels: c.body.labels, aid: c.body.aid }));
goto(st, 'p2', { version: 2, rev: 2, aid: 'b1' });
const ex = step(st, EXPORT);
out.hold = pick(ex, 'export').map((c) => c.hold);
out.folder = pick(step(st, { t: 'folder' }), 'http', 'folder').length;
out.caps = S.capsOf(st);
""")
    assert got["e2"] == [{"labels": [3], "aid": "a7"}], got
    assert got["hold"] == [[]] and got["folder"] == 1 and got["caps"] == [], got


def test_R7_W12_답을_기다리는_편집_뒤의_축척과_분석_요청도_누를_때_보낸다(tmp_path):
    """R6-03(W12 꼴): 편집 답을 붙잡은 채 dpi 를 바꾸면 축척 요청이 바로 나갑니다(다른 창이 뒤에 누른 바꿈보다 먼저 서버에 닿음). 설정을
    바꾼 분석 요청도 바로 나갑니다(서버는 아는 화면의 분석 요청에 판 번호를 보지 않음). 고치기 전: 둘 다 줄에 섬."""
    got = run_js(tmp_path, R7 + r"""
const st = open({ version: 3, rev: 3 }).st;
only(step(st, EDIT(2)), 'http', 'edit');
out.scale = pick(step(st, { t: 'scale', scale: { method: 'dpi', dpi: 300 } }), 'http', 'scale').length;
out.ana = pick(change(st, { k: 'k9' }), 'http', 'analyze').length;
out.queued = S.queuedOf(st, 'p1');
""")
    assert got == {"scale": 1, "ana": 1, "queued": []}, got


def test_R7_작업이_도는_동안의_되돌리기는_바로_보내고_서버의_거절은_보이며_되돌릴_것_없음은_조용하다(tmp_path):
    """작업이 도는 동안(그 사진의 기다리는 분석) 누른 되돌리기도 바로 나갑니다. 서버가 409 busy 로 받지 않으면 오류 글('edit')이 뜨고,
    409 nothing_to_undo(앞 요청이 아직 가는 동안 눌러 화면이 몰랐음)는 글 없이 지나갑니다(그 답이 먼저 닿았으면 보내지 않았을 것과 같게).
    편집의 409 edit_stale(누를 때 보던 분석이 서버에서 바뀜)은 예전 줄의 edit-stale 과 같은 알림입니다. 고치기 전: 되돌리기가 줄에 섬."""
    got = run_js(tmp_path, R7 + r"""
const st = open({ version: 3, rev: 3, pending: pending({ by: ['w1'] }) }).st;
const u = pick(step(st, { t: 'undo' }), 'http', 'undo');
out.undo = u.length;
out.busy = u.length ? pick(reply(st, u[0], { http: 409, error: { code: 'busy' } }), 'note').map((c) => c.what + ':' + c.source) : null;
const st2 = open({ version: 3, rev: 3 }).st;
only(step(st2, EDIT(2)), 'http', 'edit');
const u2 = pick(step(st2, { t: 'undo' }), 'http', 'undo');
out.undo2 = u2.length;
out.nothing = u2.length ? pick(reply(st2, u2[0], { http: 409, error: { code: 'nothing_to_undo' } }), 'note').map((c) => c.what + ':' + c.source) : null;
const st3 = open({ version: 3, rev: 3, aid: 'a1' }).st;
const e3 = only(step(st3, EDIT(4)), 'http', 'edit');
out.stale = pick(reply(st3, e3, { http: 409, error: { code: 'edit_stale' } }), 'note').map((c) => c.what + ':' + c.source);
""")
    assert got["undo"] == 1 and got["busy"] == ["error:edit"], got
    assert got["undo2"] == 1 and got["nothing"] == [], got
    assert got["stale"] == ["toast:edit-stale"], got


def test_R7_분석_요청_거절은_서버가_내보내기를_한_번_막고_화면은_그_끝을_받아_다음_누름에_ok_를_싣는다(tmp_path):
    """요청 거절 글이 보이는 채로 누른 Ctrl+S 도 화면이 스스로 막지 않고 보냅니다(서버가 그 거절을 알고 한 번 막음: export_chain 의 job
    'rej:번호'). 그 끝을 받으면 그 글은 한 번 막은 것으로 치고, 다음 누름은 ok 'rej:번호' 를 실어 서버가 다시 막지 않게 합니다. 거절 답이
    누름 앞에 닿았든 뒤에 닿았든 서버가 같은 차례로 정합니다. 고치기 전: 화면이 막아 내보내기 요청이 나가지 않음."""
    got = run_js(tmp_path, R7 + r"""
const st = open({ version: 3, rev: 3 }).st;
const a1 = only(change(st, { k: 'X1' }), 'http', 'analyze');
out.err = pick(reply(st, a1, { http: 400, error: { code: 'bad_settings' } }), 'note', 'error').map((c) => c.source);
const ex = step(st, EXPORT);
out.exp1 = pick(ex, 'export').length;
out.note1 = pick(ex, 'note', 'error').map((c) => c.source);
out.seq = a1.body.seq;
if (out.exp1) { step(st, { t: 'chain', id: 'p1', job: 'rej:' + a1.body.seq, key: pick(ex, 'export')[0].key }); }
out.ok2 = pick(step(st, EXPORT), 'export').map((c) => c.ok);
""")
    assert got["err"] == ["analyze-request"], got
    assert got["exp1"] == 1 and got["note1"] == [], got
    assert got["ok2"] == ["rej:%d" % got["seq"]], got


def test_R7_오류_글_자리는_답이_닿은_차례와_무관하게_가장_나중에_보낸_요청이_정한다(tmp_path):
    """[재수정 7차, 2026-12-18] 오류 글 자리(편집·축척·목록에서 빼기)의 규칙 slotStep 을 모든 차례로 돌려 봅니다.
    요청 셋(번호 1·2·3)에 결과(받아들여짐 ok, 거절 err, 조용한 거절·끊김 none)를 모든 조합으로 주고, 누르는 차례는 그대로 둔 채 답이
    닿는 때를 모든 끼움으로 바꿉니다(답은 그 요청을 누른 뒤 어느 때든 닿음). 두 가지 자리를 봅니다.
      - 'ok' 자리(편집): 받아들여진 답이 앞 요청의 글을 지움
      - 'press' 자리(축척·빼기): 누를 때 그 자리를 비우고(wipe), 받아들여진 답은 아무것도 하지 않음
    단언: 끝에 남는 글(어느 요청의 것인지)이 끼움과 무관하게 하나이고, 답이 누른 차례대로 닿은 끼움(예전 줄의 차례)의 끝과 같음.
    또 사용자 동작으로 비우는 wipe 를 둘째 누름 뒤에 한 번 넣은 경우도 같음.
    고치기 전(슬롯 규칙 없음: 나중에 닿은 답이 정함)에는 같은 묶음에서 끝이 갈립니다(naive 로 같은 시험을 돌려 갈리는 수를 셈)."""
    got = run_js(tmp_path, r"""
const N = 3;
const OUT = ['ok', 'err', 'none'];
function interleavings(userEv) {
  // userEv: 사용자 사건의 차례([{t:'press', n}|{t:'wipe'}]). 답 r_n 은 press n 뒤 어느 자리에든 끼움
  const res = [];
  function go(seq, ui, pendingReplies) {
    if (ui === userEv.length && !pendingReplies.length) { res.push(seq); return; }
    if (ui < userEv.length) {
      const ev = userEv[ui];
      go(seq.concat([ev]), ui + 1, ev.t === 'press' ? pendingReplies.concat([ev.n]) : pendingReplies);
    }
    for (const n of pendingReplies) {
      go(seq.concat([{ t: 'reply', n: n }]), ui, pendingReplies.filter((x) => x !== n));
    }
  }
  go([], 0, []);
  return res;
}
function run(seq, outcome, kind, naive) {
  const s = S.slotNew();
  let shown = 0;       // 떠 있는 글의 요청 번호(없으면 0)
  let sent = 0;
  for (const ev of seq) {
    if (ev.t === 'press') {
      sent = ev.n;
      if (kind === 'press') { if (naive) { shown = 0; } else if (S.slotStep(s, 'wipe', ev.n) === 'clear') { shown = 0; } }
    } else if (ev.t === 'wipe') {
      if (naive) { shown = 0; } else if (S.slotStep(s, 'wipe', sent + 1) === 'clear') { shown = 0; }
    } else {
      const o = outcome[ev.n - 1];
      if (o === 'none') { continue; }
      if (o === 'ok' && kind === 'press') { continue; }
      if (naive) { shown = o === 'err' ? ev.n : 0; continue; }
      const act = S.slotStep(s, o, ev.n);
      if (act === 'show') { shown = ev.n; } else if (act === 'clear') { shown = 0; }
    }
  }
  return shown;
}
out.cases = 0; out.orders = 0; out.split = 0; out.naiveSplit = 0; out.notInOrder = 0;
const presses = [1, 2, 3].map((n) => ({ t: 'press', n: n }));
const users = [presses, [presses[0], presses[1], { t: 'wipe' }, presses[2]], [presses[0], { t: 'wipe' }, presses[1], presses[2]],
  presses.concat([{ t: 'wipe' }])];
for (const kind of ['ok', 'press']) {
  for (const userEv of users) {
    const seqs = interleavings(userEv);
    // 누른 차례대로 닿은 끼움: 답이 그 누름 바로 뒤에 닿음
    const inOrder = [];
    for (const ev of userEv) { inOrder.push(ev); if (ev.t === 'press') { inOrder.push({ t: 'reply', n: ev.n }); } }
    for (let c = 0; c < Math.pow(OUT.length, N); c++) {
      const outcome = [0, 1, 2].map((i) => OUT[Math.floor(c / Math.pow(OUT.length, i)) % OUT.length]);
      out.cases += 1;
      const ends = new Set(); const naive = new Set();
      for (const seq of seqs) { ends.add(run(seq, outcome, kind, false)); naive.add(run(seq, outcome, kind, true)); out.orders += 1; }
      if (ends.size !== 1) { out.split += 1; }
      if (naive.size !== 1) { out.naiveSplit += 1; }
      if (!ends.has(run(inOrder, outcome, kind, false)) || run(inOrder, outcome, kind, false) !== run(inOrder, outcome, kind, true)) { out.notInOrder += 1; }
    }
  }
}
""")
    assert got["cases"] == 2 * 4 * 27 and got["orders"] == 5670, got        # 끼움 수(잰 값): 자리 둘 x (15+30+30+30) x 27
    assert got["split"] == 0, ("답이 닿은 차례에 따라 끝에 남는 글이 갈립니다", got)
    assert got["notInOrder"] == 0, ("답이 누른 차례대로 닿을 때의 끝(예전 동작)과 다릅니다", got)
    assert got["naiveSplit"] > 0, ("'나중에 닿은 답이 정함'으로는 갈려야 이 시험이 그 문제를 봅니다", got)
