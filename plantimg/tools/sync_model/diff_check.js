'use strict';
/* 서버 모형 차등 시험의 뒤쪽 절반: diff_trace.py 가 진짜 Session 에서 적은 요청 순서를 server_rules.js 에 그대로 넣고
   걸음마다 관찰값을 견줍니다(답의 상태·오류 이름·state 유무, 판 번호, 기다리는 작업, 설정, 축척, 분석 여부, loaded, 목록 상태,
   읽기 오류, 작업 상태, sync 의 rev·opened·pending(acks·since·by·scale_changed 등)·applied·seen·fails·done, 목록 rev).
   rev 는 값이 아니라 차례로 견줍니다: 사진마다 '그 rev 를 처음 본 걸음'(시작은 -1)으로 바꾸고, since·fails[].rev·done.rev 도
   같은 표로 바꿉니다(진짜 서버의 rev 는 실행 전체에 하나, 모형은 사진마다 하나라 값이 다름). 목록 rev 도 같습니다.
   opened 는 사진마다 '몇 번째 열기'(0 부터)로 바꿉니다.
   한 순서에서 한 번 어긋나면 그 순서의 뒤는 견주지 않습니다(뒤는 모두 어긋나므로).

   쓰는 법: node diff_check.js <trace.json> [--json] [--mutants]
     --json     마지막 줄에 요약 JSON(순서·걸음·어긋난 순서·사건 수·지난 길 수·변이 결과)을 씁니다.
     --mutants  server_rules.js 의 규칙 하나씩을 일부러 틀리게 바꾼 변이(MUTANTS)도 같은 순서로 돌려, 변이마다 어긋난 순서
                수를 적습니다(차등 시험이 그 규칙을 실제로 보는지의 증거. 시험은 변이마다 1 이상이어야 통과).
   종료 코드: 진짜 규칙에서 어긋난 순서가 있으면 1, 없으면 0. */
const fs = require('fs');
const path = require('path');
const Module = require('module');

const RULES = path.join(__dirname, 'server_rules.js');
const IDS = ['p1', 'p2', 'p3'];

/* 변이: [이름, 바꿀 글, 바꿀 글]. 바꿀 글은 server_rules.js 에 꼭 한 번 있어야 합니다(없으면 변이를 만들 수 없다고 멈춤). */
const MUTANTS = [
  ['opened 를 보지 않음', 'if (S.opts.sync && validCount(body.opened) && body.opened !== img.opened) {', 'if (false) {'],
  ['옛 seq 를 받음', 'if (sync && body.seq < (img.seen[body.client] || 0)) {', 'if (false) {'],
  // [재수정 7차] 예전 변이 '판 번호보다 seq 를 먼저 봄'은 아는 화면이 판 번호를 보지 않게 되어 모르는 화면(서버가 이름을 잊은 화면,
  // 이름 64개를 넘겨야 생김)에서만 다르므로 이 순서들에서 같은 결과가 됩니다. 그 규칙의 두 쪽을 따로 봅니다
  ['아는 화면의 분석 요청도 판 번호를 봄', 'const bad = knownV ? null : checkVersion(S, img, body.base_version);', 'const bad = checkVersion(S, img, body.base_version);'],
  ['모르는 화면의 분석 요청도 판 번호를 보지 않음', ' && S.clients.indexOf(body.client) >= 0;', ';'],
  ['acks 를 이어받지 않음', 'acks: clone(prev ? prev.acks : img.applied)', 'acks: clone(img.applied)'],
  ['since 를 이어받지 않음', 'since: prev ? prev.since : 0', 'since: 0'],
  ['if (!prev) 없이 since 를 매번 새로', 'if (!prev) { img.pending.since = img.rev; }', 'img.pending.since = img.rev;'],
  ['끝나도 applied 를 바꾸지 않음', 'img.applied = clone(pend.acks);                                  // 끝난', '// 끝난'],
  ['lost 에 모든 acks', 'if (pend.acks[c] > (img.applied[c] || 0))', 'if (true)'],
  ['이름 한도를 지키지 않음', 'if (S.opts.sync && client) { touch(S, img, client); }', ''],
  ['오류 기록 한도를 지키지 않음', 'while (img.fails.length > (S.opts.failsKeep || FAILS_KEEP)) { img.fails.shift(); }', ''],
  ['빼도 rev 를 올리지 않음', '  img.removed = true;\n  bump(S, img);', '  img.removed = true;'],
  ['다시 열어도 열기 번호가 그대로', '    img.opened = S.openClock;\n', ''],
  ['바뀐 파일을 다시 읽어도 축척을 처음 값으로 두지 않음', 'img.scale = img.scale0;', ''],
  ['읽기 실패에 판 번호를 올리지 않음', "    img.error = { code: 'unreadable' };\n    img.version += 1;", "    img.error = { code: 'unreadable' };"],
  ['같은 폴더 적용이 같은 축척도 기록함', '    if (sameScale(next, t.scale)) { continue; }\n', ''],
  ['같은 폴더 적용이 바쁜 사진을 보지 않음', "    if (t.pending) { return err(409, 'busy', { state: info(S, t.id) }); }", ''],
  // [재수정 5차 P1] 서버 기록으로 정하는 줄 명령
  ['P1: 남이 바꿔도 받음', '  if (img.dirty.indexOf(c) >= 0) {', '  if (false) {'],
  ['P1: 분석 작업 끝을 바꿈으로 치지 않음', '  changed(S, img, pend.by);', '  // 없음'],
  ['P1: 읽기를 맞닿음으로 치지 않음', '  if (lc) { known(S, lc); img.dirty = img.dirty.filter((c) => c !== lc); }', '  if (lc) { known(S, lc); }'],
  ['scale_changed 를 계측 값으로 견줌', 'scale_changed: pend.scale !== img.scale', 'scale_changed: !sameScale(pend.scale, img.scale)'],
  // [재수정 7차] 편집이 실은 분석 보관본 번호
  ['편집이 옛 분석 보관본 번호를 받음', "if (aid !== undefined && aid !== null && aid !== img.aid) {", 'if (false) {'],
];

function loadRules(mutant) {
  let src = fs.readFileSync(RULES, 'utf8');
  if (mutant) {
    const [, from, to] = mutant;
    if (src.split(from).length !== 2) { throw new Error('변이를 만들 수 없습니다(글이 한 번 있지 않음): ' + mutant[0]); }
    src = src.replace(from, () => to);
  }
  const m = new Module(RULES, module);
  m.filename = RULES;
  m.paths = Module._nodeModulePaths(__dirname);
  m._compile(src, RULES);
  return m.exports;
}

function sortObj(o) {
  const out = {};
  for (const k of Object.keys(o || {}).sort()) { out[k] = o[k]; }
  return out;
}

/* 차례 표: 사진마다(와 목록 '_list') rev 값 → 처음 본 걸음. opened 값 → 몇 번째 열기 */
function newCtx() { return { revs: {}, opens: {} }; }
function seeRev(ctx, key, value, step) {
  const t = ctx.revs[key] || (ctx.revs[key] = new Map());
  if (!t.has(value)) { t.set(value, step); }
  return t.get(value);
}
function revOf(ctx, key, value) {
  const t = ctx.revs[key];
  return t && t.has(value) ? t.get(value) : 'u' + value;          // 처음 보는 값(차례를 모름): 거의 늘 어긋나게 둠
}
function openOf(ctx, id, value) {
  const t = ctx.opens[id] || (ctx.opens[id] = []);
  if (t.indexOf(value) < 0) { t.push(value); }
  return t.indexOf(value);
}

/* 관찰값(진짜·모형 같은 꼴) → 견줄 꼴 */
function canon(snap, ctx, step) {
  const images = {};
  for (const id of IDS) {
    const x = snap.images[id];
    if (x.removed) {
      images[id] = { removed: true, rev: seeRev(ctx, id, x.rev, step), opened: openOf(ctx, id, x.opened) };
      continue;
    }
    const sy = x.sync;
    const rev = seeRev(ctx, id, sy.rev, step);
    const p = sy.pending;
    images[id] = {
      version: x.version, busy: x.busy, pending: x.pending, method: x.method, value: x.value, k: x.k, t: x.t,
      scale: x.scale, analyzed: x.analyzed, loaded: x.loaded, status: x.status, error: x.error,
      sync: {
        rev: rev, opened: openOf(ctx, id, sy.opened),
        pending: p === null ? null : { job: p.job, kind: p.kind, method: p.method, value: p.value, k: p.k, t: p.t,
          scale: p.scale, scale_changed: p.scale_changed, warnings: p.warnings, acks: sortObj(p.acks),
          since: revOf(ctx, id, p.since), by: p.by },
        applied: sortObj(sy.applied), seen: sortObj(sy.seen),
        fails: sy.fails.map((f) => ({ job: f.job, rev: revOf(ctx, id, f.rev), error: f.error, lost: sortObj(f.lost),
          by: f.by, since: revOf(ctx, id, f.since), analyzed: f.analyzed })),
        done: sy.done === null ? null : { job: sy.done.job, rev: revOf(ctx, id, sy.done.rev),
          since: revOf(ctx, id, sy.done.since), by: sy.done.by },
      },
    };
  }
  return { images: images, jobs: snap.jobs, list_rev: seeRev(ctx, '_list', snap.list_rev, step), brief_ok: snap.brief_ok };
}

/* 모형의 상태 → diff_trace.py 의 관찰값과 같은 꼴 */
function modelSnap(R, S, jobs) {
  const images = {};
  for (const id of IDS) {
    const img = S.images[id];
    if (img.removed) { images[id] = { removed: true, rev: img.rev, opened: img.opened }; continue; }
    const v = R.info(S, id);
    const p = v.sync.pending;
    const tok = (st) => ({ method: st.method, value: st.value, k: st.given.k, t: st.given.t });
    images[id] = Object.assign(tok(v.settings), {
      version: v.version, busy: v.busy, pending: v.pending_job ? jobs.indexOf(v.pending_job) : null, scale: v.scale,
      analyzed: v.analyzed, loaded: v.loaded, status: v.list_status, error: v.error ? v.error.code : null,
      undo: v.history.can_undo, redo: v.history.can_redo,
      sync: {
        rev: v.sync.rev, opened: v.sync.opened,
        pending: p ? Object.assign(tok(p.settings), { job: jobs.indexOf(p.job_id), kind: p.kind, scale: p.scale,
          scale_changed: p.scale_changed, warnings: p.warnings.length, acks: p.acks, since: p.since, by: p.by }) : null,
        applied: v.sync.applied, seen: v.sync.seen,
        fails: v.sync.fails.map((f) => ({ job: jobs.indexOf(f.job_id), rev: f.rev, error: f.error, lost: f.lost, by: f.by,
          since: f.since, analyzed: f.analyzed })),
        done: v.sync.done ? { job: jobs.indexOf(v.sync.done.job_id), rev: v.sync.done.rev, since: v.sync.done.since,
          by: v.sync.done.by } : null,
      },
    });
  }
  const states = jobs.map((j) => {
    const job = S.jobs[j];
    return job.status + (job.status === 'error' ? ':' + job.error.code : '');
  });
  return { images: images, jobs: states, list_rev: R.listRev(S), brief_ok: true };
}

const kTok = (g) => (g.thin_kernel === undefined ? undefined : g.thin_kernel);
const tTok = (g) => (g.thin_iterations === undefined ? undefined : g.thin_iterations);

/* 진짜 요청 본문 → 모형 본문(설정 이름을 모형의 k·t 로, opened 는 그 순서에서 몇 번째 열기였는지로 모형의 값을 찾음) */
function modelBody(op, S, opens) {
  const b = Object.assign({}, op.body);
  delete b.settings;
  if (op.body.settings) {
    b.settings = {};
    if (kTok(op.body.settings) !== undefined) { b.settings.k = op.body.settings.thin_kernel; }
    if (tTok(op.body.settings) !== undefined) { b.settings.t = op.body.settings.thin_iterations; }
  }
  if (op.opened) {
    b.opened = op.opened.gen !== undefined ? opens[op.id][op.opened.gen] : op.opened.raw;
  }
  return b;
}

function failObs(res) { return { status: res.status, code: res.error.code, has_state: Boolean(res.state) }; }

/* 본문의 opened 가 이 사진의 지금 열기 번호와 다른 정수인지(지난 길을 셀 때만 씀) */
function otherOpening(b, img) { return Number.isInteger(b.opened) && b.opened >= 0 && !img.removed && b.opened !== img.opened; }

/* 순서 하나를 모형에 넣어 견줍니다. 돌려주는 값: {bad: 어긋난 걸음 번호 또는 -1, detail, steps, counts, paths} */
function replay(R, run) {
  const S = R.newServer({ sync: true, trackLoaded: true, namesKeep: run.names_keep, failsKeep: run.fails_keep });
  const jobs = [];
  for (const id of IDS) {
    const st = run.start.images[id];
    R.addImage(S, id, false, id === 'p3' ? 'g2' : 'g1');
    const img = S.images[id];
    img.version = st.version;                                     // 읽기 작업이 올린 판 번호에서 시작
    img.scale = st.scale;
    img.scale0 = st.scale;
  }
  S.current = run.current;
  const opens = {};                                               // 모형의 사진마다 열기 번호 차례
  const noteOpens = () => {
    for (const id of IDS) {
      const t = opens[id] || (opens[id] = []);
      if (t.indexOf(S.images[id].opened) < 0) { t.push(S.images[id].opened); }
    }
  };
  noteOpens();
  const ctxReal = newCtx();
  const ctxModel = newCtx();
  const first = [JSON.stringify(canon(run.start, ctxReal, -1)), JSON.stringify(canon(modelSnap(R, S, jobs), ctxModel, -1))];
  const counts = {};
  const paths = {};
  const hit = (k) => { paths[k] = (paths[k] || 0) + 1; };
  if (first[0] !== first[1]) { return { bad: -1, detail: { real: first[0], model: first[1] }, steps: 0, counts, paths }; }
  for (let oi = 0; oi < run.ops.length; oi += 1) {
    const op = run.ops[oi];
    counts[op.op] = (counts[op.op] || 0) + 1;
    let obs = {};
    const img = S.images[op.id];
    if (op.op === 'analyze') {
      const b = modelBody(op, S, opens);
      const openedStale = otherOpening(b, img);
      const oldV = img && typeof b.base_version === 'number' && b.base_version !== img.version;
      const res = R.analyze(S, op.id, b);
      if (res.status === 202 && oldV) { hit('known_old_version'); }   // [재수정 7차] 아는 화면의 옛 판 번호 분석 요청을 받음
      if (res.status === 202) {
        jobs.push(res.job_id);
        obs = { status: 202, job: jobs.length - 1, version: res.version, warnings: 0 };
      } else {
        obs = failObs(res);
        if (res.error.code === 'stale_request') { hit(openedStale ? 'stale_opened_analyze' : 'stale_seq'); }
      }
    } else if (op.op === 'scale') {
      const b = modelBody(op, S, opens);
      const openedStale = otherOpening(b, img);
      b.scale = op.token;
      const res = R.setScale(S, op.id, b);
      if (res.status === 200) {
        if (res.job_id) { jobs.push(res.job_id); }
        obs = { status: 200, job: res.job_id ? jobs.length - 1 : null, version: res.version, scale: res.scale };
      } else {
        obs = failObs(res);
        if (res.error.code === 'stale_request' && openedStale) { hit('stale_opened_scale'); }
        if (res.error.code === 'other_changed') { hit('other_changed'); }
      }
    } else if (op.op === 'finish') {
      const job = R.finishJob(S, op.outcome, { code: op.code });
      obs = { job: jobs.indexOf(job.id), state: job.status, code: job.error ? job.error.code : null };
      hit('job_' + job.status + (job.error ? ':' + job.error.code : ''));
    } else if (op.op === 'undo' || op.op === 'redo') {
      const res = (op.op === 'undo' ? R.undo : R.redo)(S, op.id, op.base_version, op.client);
      obs = res.status === 200 ? { status: 200, version: res.version } : failObs(res);
      if (res.status === 409 && res.error.code === 'other_changed') { hit('other_changed'); }
    } else if (op.op === 'edit') {
      const aid = op.aid === 'cur' ? img.aid : (op.aid === 'stale' ? -1 : undefined);   // [재수정 7차] 보던 분석 보관본 번호
      const res = R.edit(S, op.id, op.base_version, op.client, aid);
      obs = res.status === 200 ? { status: 200, version: res.version, changed: true } : failObs(res);
      if (res.status === 409 && res.error.code === 'other_changed') { hit('other_changed'); }
      if (res.status === 409 && res.error.code === 'edit_stale') { hit('edit_stale'); }
    } else if (op.op === 'select' || op.op === 'reload' || op.op === 'broken') {
      if (op.touched) { img.fileChanged = true; }
      const lb = op.reload || op.client !== undefined ? Object.assign(op.reload ? { reload: true } : {}, op.client !== undefined ? { client: op.client } : {}) : null;
      const res = R.load(S, op.id, lb, op.op === 'broken' ? { broken: true } : null);
      if (res.status === 200) {
        obs = { status: 200, notice: res.notice === 'changed', state: res.state === 'error' ? 'error' : 'done',
          code: res.state === 'error' ? res.error.code : null };
        if (res.state === 'error') { hit('load_error'); }
      } else { obs = failObs(res); }
    } else if (op.op === 'remove') {
      const res = R.removeImage(S, op.id);
      obs = res.status === 200 ? { status: 200 } : failObs(res);
    } else if (op.op === 'open') {
      const res = R.openImage(S, op.id);
      obs = { status: res.status, restored: true };
      hit('reopen');
    } else if (op.op === 'folder') {
      const res = R.applyFolder(S, op.id, Object.assign({ base_version: op.base_version }, op.client !== undefined ? { client: op.client } : {}));
      if (res.status === 200) {
        obs = { status: 200, applied: res.applied, needs: res.needs_reanalysis, skipped: 0 };
        if (res.applied > 0) { hit('folder_applied'); }
        if (res.needs_reanalysis > 0) { hit('folder_stale'); }
      } else {
        obs = failObs(res);
        if (res.error.code === 'busy') { hit('folder_busy'); }
      }
    }
    noteOpens();
    const after = modelSnap(R, S, jobs);
    for (const id of IDS) {
      const x = after.images[id];
      if (x.removed) { continue; }
      if (x.sync.pending && x.sync.pending.scale_changed) { hit('scale_changed'); }
      if (x.sync.fails.length >= run.fails_keep) { hit('fails_full'); }
      if (x.sync.fails.some((f) => Object.keys(f.lost).length)) { hit('fails_lost'); }
      if (Object.keys(x.sync.seen).length >= run.names_keep) { hit('names_full'); }
    }
    const a = JSON.stringify([obs, canon(after, ctxModel, oi)]);
    const b = JSON.stringify([op.obs, canon(op.after, ctxReal, oi)]);
    if (a !== b) {
      return { bad: oi, detail: { op: Object.assign({}, op, { after: undefined }), model: a, real: b }, steps: oi + 1, counts, paths };
    }
  }
  return { bad: null, steps: run.ops.length, counts, paths };
}

function checkAll(R, data) {
  let steps = 0;
  const bad = [];
  const counts = {};
  const paths = {};
  data.runs.forEach((run, ri) => {
    const r = replay(R, run);
    steps += r.steps;
    for (const k of Object.keys(r.counts)) { counts[k] = (counts[k] || 0) + r.counts[k]; }
    for (const k of Object.keys(r.paths)) { paths[k] = (paths[k] || 0) + r.paths[k]; }
    if (r.bad !== null) { bad.push(Object.assign({ run: ri, step: r.bad }, r.detail)); }
  });
  return { runs: data.runs.length, steps, bad, counts: sortObj(counts), paths: sortObj(paths) };
}

function main() {
  const args = process.argv.slice(2);
  const file = args.find((a) => !a.startsWith('--'));
  if (!file) { console.error('쓰는 법: node diff_check.js <trace.json> [--json] [--mutants]'); process.exit(2); }
  const data = JSON.parse(fs.readFileSync(file, 'utf8'));
  const t0 = Date.now();
  const res = checkAll(loadRules(null), data);
  res.bad.slice(0, 4).forEach((x) => {
    console.log('어긋남: 순서 ' + x.run + ' 걸음 ' + x.step + ' ' + JSON.stringify(x.op || {}));
    console.log('   모형 ' + x.model);
    console.log('   실제 ' + x.real);
  });
  console.log('순서 ' + res.runs + '개, 견준 걸음 ' + res.steps + '개(' +
    Object.keys(res.counts).map((k) => k + ' ' + res.counts[k]).join(', ') + '), 어긋난 순서 ' + res.bad.length + '개');
  console.log('지난 길: ' + Object.keys(res.paths).map((k) => k + ' ' + res.paths[k]).join(', '));
  const mutants = {};
  if (args.indexOf('--mutants') >= 0) {
    for (const m of MUTANTS) {
      mutants[m[0]] = checkAll(loadRules(m), data).bad.length;
    }
    console.log('변이(어긋난 순서 수): ' + Object.keys(mutants).map((k) => k + ' ' + mutants[k]).join(', '));
  }
  if (args.indexOf('--json') >= 0) {
    console.log(JSON.stringify({ runs: res.runs, steps: res.steps, bad: res.bad.length, counts: res.counts, paths: res.paths,
      mutants: mutants, ms: Date.now() - t0 }));
  }
  process.exit(res.bad.length ? 1 : 0);
}

if (require.main === module) { main(); }
module.exports = { loadRules, replay, checkAll, canon, MUTANTS };
