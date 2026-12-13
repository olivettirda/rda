'use strict';
/* 걸음 도구: 화면 규칙과 서버 모형을 그대로 불러, 사건을 정한 차례로 넣습니다(설계 기록 model2/drive.js 를 옮김).
   화면은 여럿 둘 수 있습니다(진짜 화면 규칙 둘 = 창 둘). 탐색기의 검사에 기대지 않고 끝 상태를 직접 찍습니다.
   규칙: 환경 변수 PROBE_RULES = 'new'(기본, plantimg/app/static/sync.js) | 'v1'(old_rules_v1.js: 설계 1판의 규칙) | 'old'(01b85bf).
   서버: ../server_rules.js. 화면에는 진짜 서버의 꼴(http, resolved, 'manual')로 답을 넣습니다(옛 규칙은 rules.js 가 되돌려 넣음). */
const Rules = require('../rules.js');
const Client = Rules.load(process.env.PROBE_RULES || 'new');
const Server = Rules.server();
const toWire = Rules.toWire;
const clone = (x) => JSON.parse(JSON.stringify(x));

function world(opts) {
  const o = Object.assign({ analyzedA: true, analyzedB: false }, opts || {});
  const S = Server.newServer({ sync: true, trackLoaded: true });
  Server.addImage(S, 'A', o.analyzedA);
  Server.addImage(S, 'B', o.analyzedB);
  return { S: S, clients: {}, net: [], log: [], notes: [], n: 0 };
}
function say(W, s) { W.n += 1; W.log.push(W.n + '. ' + s); }
function addClient(W, name) { W.clients[name] = Client.create(name); return W.clients[name]; }
function listOf(S) {
  const out = {};
  for (const id of Object.keys(S.images)) { if (!S.images[id].removed) { out[id] = S.images[id].analyzed; } }
  return out;
}
function step(W, who, ev) { return Client.step(W.clients[who], Object.assign({ list: listOf(W.S) }, ev)); }
function enqueue(W, who, cmds) {
  for (const cmd of cmds) {
    if (cmd.c === 'http') { W.net.push({ who: who, phase: 'req', kind: cmd.kind, id: cmd.id, body: cmd.body || null, ctx: cmd.ctx || {} }); }
    else if (cmd.c === 'poll') { W.net.push({ who: who, phase: 'poll', kind: 'poll', id: cmd.id, job: cmd.job, ctx: cmd.ctx || {} }); }
    else if (cmd.c === 'note') {
      W.notes.push(Object.assign({ who: who, at: W.n }, cmd));
      say(W, '   [' + who + ' 화면 글] ' + cmd.what + '/' + (cmd.source || '') + (cmd.id ? ' ' + cmd.id : '') + (cmd.job ? ' ' + cmd.job : '')
        + (cmd.status !== undefined ? ' status ' + cmd.status : '') + (cmd.clearError !== undefined ? ' clearError=' + cmd.clearError : '') + (cmd.again ? ' (다시 띄움)' : ''));
    } else if (cmd.c === 'export') {
      // [재수정 6차] 누를 때 바로 내보내기 예약을 보냄(key·hold·seqs·cur). 서버가 닿은 때를 누른 때로 삼음
      W.notes.push({ who: who, at: W.n, c: 'export', key: cmd.key, hold: cmd.hold, seqs: cmd.seqs, cur: cmd.cur });
      W.net.push({ who: who, phase: 'req', kind: 'export', id: null, body: { client: who, key: cmd.key, hold: cmd.hold || [], seqs: cmd.seqs || {}, cur: cmd.cur || null, ok_job: cmd.ok || null }, ctx: { key: cmd.key } });
      say(W, '   [' + who + '] 내보내기 요청이 나감(' + cmd.key + (cmd.hold && cmd.hold.length ? ' hold ' + cmd.hold.join(',') : '')
        + (cmd.seqs && Object.keys(cmd.seqs).length ? ' seqs ' + JSON.stringify(cmd.seqs) : '') + ')');
    }
  }
}
function user(W, who, ev, label) {
  say(W, who + ' 사용자: ' + label);
  enqueue(W, who, step(W, who, Object.assign({ draft: 'V' }, ev)));
}
function find(W, pred, what) {
  const i = W.net.findIndex(pred);
  if (i < 0) { throw new Error('가는 중인 것 가운데 없음: ' + what + ' / 지금: ' + JSON.stringify(W.net.map((m) => [m.who, m.phase, m.kind, m.id, m.job || (m.body && m.body.seq) || '']))); }
  return i;
}
function serveModel(W, m) {
  const S = W.S;
  if (m.kind === 'analyze') {
    const body = m.body && typeof m.body.method === 'string' && m.body.method[0] === 'M' ? Object.assign({}, m.body, { method: 'manual' }) : m.body;
    const r = Server.analyze(S, m.id, body);
    if (r.status === 202) { S.jobs[r.job_id].by = m.who; }
    return r;
  }
  if (m.kind === 'scale') { const r = Server.setScale(S, m.id, m.body); if (r.status === 200 && r.job_id) { S.jobs[r.job_id].by = m.who; } return r; }
  if (m.kind === 'info') { if (Server.register) { Server.register(S, m.who); } return Server.info(S, m.id); }       // ?client= (R5-02)
  if (m.kind === 'export') { return Server.exportReserve ? Server.exportReserve(S, m.body) : { status: 200 }; }   // 고치기 전 모형에는 예약이 없음
  if (m.kind === 'cap') { return Server.exportCapture(S, m.body); }
  if (m.kind === 'folder') { return Server.applyFolder(S, m.id, m.body); }
  if (m.kind === 'load') { return Server.load(S, m.id, m.body); }
  if (m.kind === 'edit') { return Server.edit(S, m.id, m.body.base_version, m.body.client); }
  if (m.kind === 'remove') { return Server.removeImage(S, m.id); }
  if (m.kind === 'undo') { return Server.undo(S, m.id, m.body.base_version, m.body.client); }
  if (m.kind === 'redo') { return Server.redo(S, m.id, m.body.base_version, m.body.client); }
  throw new Error('모르는 요청 ' + m.kind);
}
function desc(m) {
  const b = m.body || {};
  const parts = [];
  if (b.method !== undefined) { parts.push('method=' + b.method); }
  for (const k of Object.keys(b.settings || {})) { parts.push(k + '=' + b.settings[k]); }
  if (b.scale !== undefined) { parts.push('scale=' + (typeof b.scale === 'string' ? b.scale : JSON.stringify(b.scale))); }
  if (b.base_version !== undefined) { parts.push('판 ' + b.base_version); }
  if (b.seq !== undefined && m.kind === 'analyze') { parts.push('seq ' + b.seq); }
  if (b.key !== undefined) { parts.push('key ' + b.key + (b.abort ? ' 그만둠' : '')); }
  return m.who + ' 의 ' + m.kind + '(' + m.id + (parts.length ? ', ' + parts.join(' ') : '') + ')';
}
function match(m, sel) {
  if (sel.who && m.who !== sel.who) { return false; }
  if (sel.kind && m.kind !== sel.kind) { return false; }
  if (sel.id && m.id !== sel.id) { return false; }
  if (sel.seq !== undefined && !(m.body && m.body.seq === sel.seq)) { return false; }
  if (sel.ctx && !Object.keys(sel.ctx).every((k) => m.ctx && m.ctx[k] === sel.ctx[k])) { return false; }
  return true;
}
/** 요청 하나가 서버에 닿음. sel: {who, kind, id, seq, ctx} */
function srv(W, sel) {
  const i = find(W, (m) => m.phase === 'req' && match(m, sel), 'req ' + JSON.stringify(sel));
  const m = W.net[i];
  m.res = toWire(serveModel(W, m));
  m.phase = 'ans';
  say(W, '서버가 받음: ' + desc(m) + ' → ' + m.res.http + (m.res.job_id ? ' ' + m.res.job_id : '') + (m.res.error ? ' ' + m.res.error.code : ''));
  return m.res;
}
/** 답 하나가 화면에 닿음 */
function rcv(W, sel) {
  const i = find(W, (m) => m.phase === 'ans' && match(m, sel), 'ans ' + JSON.stringify(sel));
  const m = W.net.splice(i, 1)[0];
  say(W, '화면이 답을 받음: ' + desc(m) + ' → ' + m.res.http + (m.res.error ? ' ' + m.res.error.code : ''));
  if (m.kind === 'export') { enqueue(W, m.who, step(W, m.who, { t: 'exported' })); return; }     // 예약의 답(작업 번호)은 화면 밖(app.js)
  enqueue(W, m.who, step(W, m.who, { t: 'reply', req: m, res: m.res }));
}
/** 끝난 내보내기들(서버 모형 S.exportsDone): [{client, key, job, items | error}] */
function exports_(W) { return W.S.exportsDone || []; }
/** 화면 밖(app.js)이 내보내기 작업의 끝을 받음: 'export_chain' 오류면 규칙에 chain 사건({id, job})을 넣습니다(아직 넣지 않은 것만) */
function ends(W, who) {
  W.endsSeen = W.endsSeen || {};
  for (const e of W.S.exportsDone || []) {
    const k = e.client + '|' + e.key;
    if (e.client !== who || W.endsSeen[k]) { continue; }
    W.endsSeen[k] = true;
    say(W, who + ' 화면이 내보내기 ' + e.key + ' 의 끝(' + (e.error || '완료') + ')을 받음');
    if (e.error === 'export_chain') { enqueue(W, who, step(W, who, { t: 'chain', id: e.id, job: e.aj, key: e.key })); }
  }
}
/** 요청 또는 답이 끊김 */
function lose(W, sel) {
  const i = find(W, (m) => (m.phase === 'req' || m.phase === 'ans') && match(m, sel), 'lose ' + JSON.stringify(sel));
  const m = W.net.splice(i, 1)[0];
  say(W, '연결 끊김(' + (m.phase === 'req' ? '서버에 닿지 못함' : '답을 받지 못함') + '): ' + desc(m));
  enqueue(W, m.who, step(W, m.who, { t: 'reply', req: m, res: { http: 0, error: { code: 'network' } } }));
}
function both(W, sel) { srv(W, sel); rcv(W, sel); }
function online(W, who) { say(W, who + ' 연결이 돌아옴'); enqueue(W, who, step(W, who, { t: 'online' })); }
function tick(W, who) { say(W, who + ' 5초 물음'); enqueue(W, who, step(W, who, { t: 'tick', revs: Server.revs(W.S) })); }
function timer(W, who) { say(W, who + ' 0.5초가 지남'); enqueue(W, who, step(W, who, { t: 'timer', draft: 'V' })); }
function job(W, outcome) {
  const j = Server.finishJob(W.S, outcome);
  say(W, '서버: 작업 ' + j.id + ' → ' + j.status);
  return j;
}
/** 묻던 작업의 끝이 화면에 닿음 */
function end(W, who, jobId) {
  const i = find(W, (m) => m.phase === 'poll' && m.who === who && m.job === jobId, 'poll ' + who + ' ' + jobId);
  const m = W.net.splice(i, 1)[0];
  say(W, who + ' 화면이 작업 ' + jobId + ' 의 끝(' + W.S.jobs[jobId].status + ')을 받음');
  enqueue(W, who, step(W, who, { t: 'jobEnd', id: m.id, job: jobId, view: Server.jobView(W.S, jobId), ctx: m.ctx }));
}
/** 가는 것(작업 줄 포함)을 차례대로 다 처리해 조용하게 만듦 */
function drain(W, max) {
  let guard = 0;
  while (guard < (max || 200)) {
    guard += 1;
    const i = W.net.findIndex((m) => m.phase === 'req' || m.phase === 'ans' || (m.phase === 'poll' && W.S.jobs[m.job] && W.S.jobs[m.job].status !== 'queued'));
    if (i >= 0) {
      const m = W.net[i];
      if (m.phase === 'req') { W.net.splice(i, 1); W.net.unshift(m); srv(W, { who: m.who, kind: m.kind, id: m.id }); }
      else if (m.phase === 'ans') { W.net.splice(i, 1); W.net.unshift(m); rcv(W, { who: m.who, kind: m.kind, id: m.id }); }
      else { end(W, m.who, m.job); }
      continue;
    }
    if (W.S.queue.length) { job(W, 'done'); continue; }
    let waited = false;
    for (const who of Object.keys(W.clients)) { if (W.clients[who].wait) { timer(W, who); waited = true; } }
    if (!waited) { break; }
  }
}
function view(W, who, id) {
  const C = W.clients[who];
  const im = C.images[id];
  const S = W.S.images[id];
  const ind = Client.indicators(C, id);
  return {
    server: { version: S.version, rev: S.rev, analyzed: S.analyzed, settings: S.settings, scale: S.scale, pending: S.pending ? S.pending.job_id : null, fails: S.fails, done: S.done },
    screen: im && im.snap ? { rev: im.rev, version: im.snap.version, ov: im.ov, shown: Client.shownFlat(C, id), running: ind.running, waiting: ind.waiting,
      err: im.err || null, unsure: im.unsure } : { rev: im ? im.rev : null, snap: null, gone: im ? im.gone : null },
    client: { current: C.current, fresh: C.fresh, loading: C.loading, wait: C.wait, caps: (C.queue || []).filter((q) => q.ev.t === 'cap').map((q) => q.id + '/' + q.key).concat((C.caps || []).map((c) => c.id + '/' + c.key + '(늦은)')), viewReady: Client.viewReady(C) },
  };
}
/** 화면을 처음 열고 사진을 골라 조용해질 때까지 */
function open(W, who, id) {
  if (!W.clients[who]) { addClient(W, who); }
  user(W, who, { t: 'select', id: id }, '사진 ' + id + ' 고름');
  drain(W);
}
function print(W, title) {
  console.log('=== ' + title + ' (규칙: ' + (process.env.PROBE_RULES || 'new') + ') ===');
  for (const l of W.log) { console.log(l); }
}
module.exports = { Client, Server, world, addClient, user, srv, rcv, lose, both, online, tick, timer, job, end, drain, view, open, print, say, clone,
  exports: exports_, ends };
