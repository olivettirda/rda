'use strict';
/* '지금 규칙'의 모형: plantimg/app/static/app.js(커밋 01b85bf)의 overlay·sentGen·trackAnalysis 를 상태 기계 꼴로 옮겼습니다.
   await 자리마다 '가는 중인 요청' 하나가 되고, 그 뒤에 이어지는 일(continuation)은 요청의 ctx 에 적습니다.
   옮긴 함수와 app.js 의 줄: changeSetting 3122~3176, adoptManualDraft 3179~3196, touchOverlay 3200~3203,
   analysisBody 3247~3263, startAnalysis 3266~3314, nothingToFollow 3333~3337, settleSuperseded 3351~3365,
   trackAnalysis 3389~3476, putScale 2683~2731, adoptInfo 1422~1439, refreshCurrent 1444~1481, selectImage 1352~1419,
   removeImage 1089~1150, startExport 3808~3850, shownSettings 2888~2902, unsentImages 2257~2260.

   단순화(모형이 실제와 다른 곳)
   - refreshList(GET /api/state)는 그 자리에서 바로 끝나는 것으로 봅니다(ev.list 가 서버의 지금 목록 상태).
   - loadResult(GET result·outlines)는 '가는 중인 일' 하나('cont')로 봅니다. 그 뒤에 이어지는 일이 늦게 돕니다.
   - 진행 글, 알림 글, 초점, 그리기는 없습니다.
   flags: rck(23.14 의 한 줄), func2a(23.13 (가)), func2b(23.13 (나)). 셋 다 참이면 01b85bf 입니다.
   그보다 앞의 규칙 셋은 그때의 코드를 읽지 않고 docs/PHASE4_PLAN.md 23.11·23.12 의 설명대로 흉내 냈습니다:
   rc2 가 거짓이면 설정을 싣지 않은 작업(축척, 찾은 작업)에 '따라가기 시작할 때의 보낼 설정 번호'를 줍니다(23.12 앞).
   rc1 이 거짓이면 그 작업을 번호 없이 따라가고 0.5초 기다림도 보지 않습니다(23.11 앞).
   vfunc 가 거짓이면 어느 작업이든 끝날 때 보낼 설정을 조건 없이 지웁니다(V-FUNC-01 앞). */

function isManual(method) { return typeof method === 'string' && method[0] === 'M'; }

function create(me, recipe, flags) {
  return {
    me: me, recipe: recipe || { default_method: 'otsu', defaults: { k: 'k0', t: 't0' } },
    flags: Object.assign({ rck: true, func2a: true, func2b: true, rc2: true, rc1: true, vfunc: true }, flags || {}),
    current: null, loading: null, loadSeq: 0, infoSeq: 0, info: null, version: 0,
    overlay: {}, overlayGen: 0, sentGen: {}, analysisJobs: {}, pendingScale: {},
    list: {},               // 사진 번호 → 목록이 아는 '분석함'(마지막 refreshList 때의 값)
    wait: null, scaleBusy: false, analyzeBusy: 0, exportAfter: null,
  };
}

function overlayChanged(o) {
  return Boolean(o) && (Boolean(o.reset) || o.method !== undefined || o.value !== undefined || Object.keys(o.settings || {}).length > 0);
}
function overlayGenOf(st, id) { const o = st.overlay[id]; return o && o.gen ? o.gen : 0; }
function sentGenOf(st, id) { return st.sentGen[id] || 0; }

function shown(st) {
  const info = st.info;
  const o = st.overlay[info.id] || null;
  const base = o && o.reset ? { method: st.recipe.default_method, value: null, given: st.recipe.defaults } : info.settings;
  return {
    method: o && o.method !== undefined ? o.method : base.method,
    value: o && o.value !== undefined ? o.value : base.value,
    given: Object.assign({}, base.given, o ? o.settings : {}),
  };
}
function noManualValue(st) { const sh = shown(st); return isManual(sh.method) && (sh.value === null || sh.value === undefined); }

function touch(st, o) { st.overlayGen += 1; o.gen = st.overlayGen; }

function adoptManualDraft(st, draft) {
  const id = st.current;
  if (!id || !st.info || !st.info.settings) { return; }
  if (!noManualValue(st) || draft === null || draft === undefined) { return; }
  const o = st.overlay[id] || { settings: {} };
  o.value = draft;
  touch(st, o);
  st.overlay[id] = o;
}

function analysisBody(st, id) {
  const o = st.overlay[id] || { settings: {} };
  const b = { base_version: st.version };
  if (o.method !== undefined) { b.method = o.method; }
  if (o.value !== undefined) { b.value = o.value; }
  if (o.settings && Object.keys(o.settings).length) { b.settings = Object.assign({}, o.settings); }
  if (o.reset) { b.reset_settings = true; }
  return b;
}

function refreshList(st, ev) { if (ev && ev.list) { st.list = Object.assign({}, ev.list); } }

function dropExportAfter(st, id, failed, out) {
  if (!st.exportAfter || st.exportAfter.id !== id) { return; }
  st.exportAfter = null;
  if (failed) { out.push({ c: 'note', what: 'error', source: 'export-chain', id: id }); }
}

/** 설정을 싣지 않은 작업(축척 바꾸기, 사진 정보에서 찾은 작업)에 주는 번호 */
function carriedNumber(st, id) {
  if (!st.flags.rc1) { return undefined; }
  if (!st.flags.rc2) { return overlayGenOf(st, id); }
  return sentGenOf(st, id);
}

function trackAnalysis(st, id, job, sentGen, out) {
  st.analysisJobs[id] = job;
  out.push({ c: 'poll', id: id, job: job, ctx: { sentGen: sentGen } });
}

function adoptInfo(st, info) {
  if (!info || info.id !== st.current) { return false; }
  if (st.info && st.info.id === info.id && info.version < st.version) { return false; }
  st.info = info;
  st.version = info.version;
  if (!info.busy) { delete st.pendingScale[info.id]; }
  return true;
}

/** refreshCurrent: 사진 정보를 물음. cont 는 답을 다 받은 뒤에 이어질 일({k, id}) */
function refreshCurrent(st, out, cont, ev) {
  const id = st.current;
  if (!id) { runCont(st, cont, false, out, ev); return; }
  st.infoSeq += 1;
  out.push({ c: 'http', kind: 'info', id: id, ctx: { seq: st.infoSeq, cont: cont || null } });
}

function nothingToFollow(st, id) {
  const info = st.info;
  return id === st.current && Boolean(info) && info.id === id && !info.pending_job && !st.analysisJobs[id];
}

function settleSuperseded(st, id, out, ev) {
  delete st.pendingScale[id];
  const left = st.overlay[id];
  if (left && st.info.analyzed && (left.gen || 0) === sentGenOf(st, id) && st.wait !== id) { delete st.overlay[id]; }
  refreshList(st, ev);
  const after = st.exportAfter;
  if (after && after.id === id && !st.analysisJobs[id] && st.analyzeBusy === 0) {
    st.exportAfter = null;
    startExport(st, null, out, ev);
  }
}

function contDone(st, id, out, ev) {
  const after = st.exportAfter;
  if (after && after.id === id && !st.analysisJobs[id]) {
    st.exportAfter = null;
    startExport(st, null, out, ev);
  }
}

function runCont(st, cont, value, out, ev) {
  if (!cont) { return; }
  if (cont.k === 'sup') {
    if (value && nothingToFollow(st, cont.id) && st.flags.func2b) { settleSuperseded(st, cont.id, out, ev); }
  } else if (cont.k === 'done') {
    contDone(st, cont.id, out, ev);
  } else if (cont.k === 'list') {
    refreshList(st, ev);
  }
}

function startAnalysis(st, id, draft, out) {
  if (!id || id !== st.current || !st.info || !st.info.loaded) { return; }
  adoptManualDraft(st, draft);
  st.wait = null;
  out.push({ c: 'note', what: 'clear', source: 'analyze', id: id });
  st.analyzeBusy += 1;
  out.push({ c: 'http', kind: 'analyze', id: id, body: analysisBody(st, id), ctx: { sentGen: overlayGenOf(st, id), attempt: 0 } });
}

function startExport(st, draft, out, ev) {
  const cur = st.current;
  if ((cur && st.analysisJobs[cur]) || st.analyzeBusy > 0) {
    st.exportAfter = { id: cur };
    out.push({ c: 'note', what: 'toast', source: 'export-after-running', id: cur });
    return;
  }
  if (st.wait) {
    st.exportAfter = { id: cur };
    startAnalysis(st, st.wait, draft, out);
    if (st.analyzeBusy > 0 || (cur && st.analysisJobs[cur])) {
      out.push({ c: 'note', what: 'toast', source: 'export-after-analysis', id: cur });
      return;
    }
    st.exportAfter = null;
  }
  const unsent = Object.keys(st.overlay).filter((id) => st.list[id] && !st.analysisJobs[id] && overlayChanged(st.overlay[id]));
  if (unsent.length) {
    out.push({ c: 'note', what: 'error', source: 'export-unsent', ids: unsent });
    return;
  }
  out.push({ c: 'export' });
}

const on = {
  change(st, ev, out) {
    const id = st.current;
    const info = st.info;
    if (!id || !info || !info.loaded) { return; }
    const c = ev.change;
    let o = st.overlay[id] || { settings: {} };
    if (c.reset) { o = { reset: true, method: st.recipe.default_method, settings: {} }; }
    if (c.method !== undefined) {
      o.method = c.method;
      if (!isManual(c.method)) { delete o.value; }
    }
    if (c.value !== undefined) { o.value = c.value; }
    if (c.settings) { Object.assign(o.settings, c.settings); }
    touch(st, o);
    st.overlay[id] = o;
    if (!info.analyzed && !st.analysisJobs[id]) { return; }
    if (noManualValue(st)) {
      const pickedOnly = c.method !== undefined && isManual(c.method) && !c.settings && !c.reset && c.value === undefined;
      if (!pickedOnly) { adoptManualDraft(st, ev.draft); }
      if (noManualValue(st)) { st.wait = null; return; }
    }
    if (ev.wait) {
      st.wait = id;
    } else {
      st.wait = null;
      startAnalysis(st, id, ev.draft, out);
    }
  },

  clearSetting(st, ev) {
    const id = st.current;
    const o = id ? st.overlay[id] : null;
    if (!o) { return; }
    delete o.settings[ev.key];
    if (!overlayChanged(o)) { delete st.overlay[id]; st.wait = null; }
  },

  timer(st, ev, out) {
    const id = st.wait;
    if (!id) { return; }
    st.wait = null;
    startAnalysis(st, id, ev.draft, out);
  },

  analyze(st, ev, out) { startAnalysis(st, st.current, ev.draft, out); },

  scale(st, ev, out) {
    const id = st.current;
    if (!id || !st.info || st.scaleBusy) { return; }
    st.scaleBusy = true;
    out.push({ c: 'http', kind: 'scale', id: id, body: { base_version: st.version, scale: ev.scale },
      ctx: { jobBefore: st.analysisJobs[id] || null } });
  },

  select(st, ev, out) {
    const id = ev.id;
    if (id === st.current && st.info && st.info.loaded && !st.loading) { return; }
    if (st.wait) { startAnalysis(st, st.wait, ev.draft, out); }     // flushDebounce('settings')
    st.loadSeq += 1;
    st.loading = id;
    st.current = id;
    st.info = null;
    st.version = 0;
    out.push({ c: 'http', kind: 'load', id: id, ctx: { loadSeq: st.loadSeq } });
  },

  export(st, ev, out) { startExport(st, ev.draft, out, ev); },

  remove(st, ev, out) {
    if (ev.id === st.current) { st.wait = null; }
    out.push({ c: 'http', kind: 'remove', id: ev.id, ctx: {} });
  },

  undo(st, ev, out) {
    const id = st.current;
    if (!id || !st.info || st.analysisJobs[id]) { return; }
    out.push({ c: 'http', kind: 'undo', id: id, body: { base_version: st.version }, ctx: {} });
  },

  tick() {},      // 지금 화면은 5초 물음으로 사진 상태를 맞추지 않습니다

  /** followJob 이 끝 상태를 받음(trackAnalysis 의 뒤쪽 3406~3476). ev.ctx.sentGen 은 따라가기 시작할 때 받은 번호 */
  jobEnd(st, ev, out) {
    const id = ev.id;
    const job = ev.job;
    const sentGen = ev.ctx.sentGen;
    if (st.analysisJobs[id] !== job) { return; }                    // 3406
    delete st.analysisJobs[id];
    if (ev.view.state === 'superseded') {                           // 3410~3418
      if (id === st.current) { refreshCurrent(st, out, { k: 'sup', id: id }, ev); }
      return;
    }
    delete st.pendingScale[id];                                     // 3419
    if (ev.view.state === 'error') {                                // 3421~3433
      if (st.list[id]) { delete st.overlay[id]; }
      out.push({ c: 'note', what: 'error', source: 'analyze', id: id, job: job });
      dropExportAfter(st, id, true, out);
      refreshList(st, ev);
      if (id === st.current) { refreshCurrent(st, out, null, ev); }
      return;
    }
    const left = st.overlay[id];                                    // 3437~3441
    const noNumber = sentGen === undefined || !st.flags.vfunc;
    const notWaiting = st.flags.rc1 ? st.wait !== id : true;
    if (!left || ((noNumber || (left.gen || 0) === sentGen
                   || (st.flags.rck && (left.gen || 0) === sentGenOf(st, id))) && notWaiting)) {
      delete st.overlay[id];
    }
    out.push({ c: 'note', what: 'done', id: id, job: job, clearError: true });      // 3442
    refreshList(st, ev);                                            // 3452
    if (id === st.current) {
      refreshCurrent(st, out, { k: 'done', id: id }, ev);           // 3453~3454, 이어서 3471~3475
    } else {
      contDone(st, id, out, ev);
    }
  },

  /** loadResult 가 끝난 뒤에 이어지는 일 */
  cont(st, ev, out) { runCont(st, ev.ctx.cont, ev.ctx.value, out, ev); },

  reply(st, ev, out) {
    const req = ev.req;
    const res = ev.res;
    const id = req.id;
    if (req.kind === 'info') {                                      // refreshCurrent 의 뒤쪽 1457~1480
      if (res.status === 200 && req.ctx.seq === st.infoSeq && id === st.current && adoptInfo(st, res)) {
        if (res.pending_job && st.analysisJobs[id] !== res.pending_job) {
          trackAnalysis(st, id, res.pending_job, carriedNumber(st, id), out);
        }
        if (res.analyzed) {
          out.push({ c: 'cont', id: id, ctx: { cont: req.ctx.cont, value: true } });      // await loadResult
        } else {
          runCont(st, req.ctx.cont, true, out, ev);
        }
        return;
      }
      runCont(st, req.ctx.cont, false, out, ev);
    } else if (req.kind === 'analyze') {                            // startAnalysis 의 뒤쪽 3283~3313
      if (res.status === 202) {
        st.analyzeBusy -= 1;
        if (id === st.current) { st.version = Math.max(st.version, res.version); }
        st.sentGen[id] = req.ctx.sentGen;                           // 3311
        trackAnalysis(st, id, res.job_id, req.ctx.sentGen, out);    // 3312
        return;
      }
      const conflict = res.status === 409 && res.error.code === 'version_conflict';
      if (conflict && req.ctx.attempt === 0 && res.state && id === st.current && adoptInfo(st, res.state)) {
        out.push({ c: 'http', kind: 'analyze', id: id, body: analysisBody(st, id), ctx: { sentGen: overlayGenOf(st, id), attempt: 1 } });
        return;
      }
      st.analyzeBusy -= 1;
      if (id === st.current && st.info && st.info.analyzed) { delete st.overlay[id]; }
      out.push({ c: 'note', what: 'error', source: 'analyze-request', id: id, status: res.status });
      dropExportAfter(st, id, res.status !== 0, out);
      if (conflict) { refreshCurrent(st, out, null, ev); }
    } else if (req.kind === 'scale') {                              // putScale 의 뒤쪽 2695~2730
      st.scaleBusy = false;
      if (res.status !== 200) {
        if (res.status === 409 && res.error.code === 'version_conflict') {
          if (!(res.state && res.state.id === st.current && adoptInfo(st, res.state))) { refreshCurrent(st, out, null, ev); }
          refreshList(st, ev);
        }
        out.push({ c: 'note', what: 'error', source: 'scale', id: id, status: res.status });
        return;
      }
      if (id !== st.current) { return; }                            // 2701
      st.version = Math.max(st.version, res.version);
      if (res.job_id) {
        st.pendingScale[id] = true;
        const jobNow = st.analysisJobs[id] || null;
        if (!st.flags.func2a || !jobNow || jobNow === req.ctx.jobBefore) {
          trackAnalysis(st, id, res.job_id, carriedNumber(st, id), out);
        }
      } else {
        delete st.pendingScale[id];
        refreshCurrent(st, out, { k: 'list' }, ev);
      }
    } else if (req.kind === 'load') {                               // selectImage 의 뒤쪽 1392~1412
      if (req.ctx.loadSeq !== st.loadSeq) { return; }
      st.loading = null;
      if (res.status !== 200) { st.current = null; return; }
      refreshCurrent(st, out, { k: 'list' }, ev);
    } else if (req.kind === 'remove') {                             // removeImage 1107~1146
      if (res.status !== 200) { out.push({ c: 'note', what: 'error', source: 'remove', id: id, status: res.status }); return; }
      delete st.overlay[id];
      delete st.sentGen[id];
      delete st.pendingScale[id];
      dropExportAfter(st, id, false, out);
      delete st.list[id];
      if (id === st.current) { st.loadSeq += 1; st.current = null; st.loading = null; st.info = null; st.version = 0; }
    } else if (req.kind === 'undo') {                               // editRequest 3620~3650
      if (res.status === 200) {
        if (id !== st.current) { return; }
        st.version = Math.max(st.version, res.version);
        refreshCurrent(st, out, { k: 'list' }, ev);
      } else {
        if (res.status === 409 && res.error.code === 'version_conflict') {
          if (!(res.state && res.state.id === st.current && adoptInfo(st, res.state))) { refreshCurrent(st, out, null, ev); }
        }
        out.push({ c: 'note', what: 'error', source: 'edit', id: id, status: res.status });
      }
    }
  },
};

function step(st, ev) {
  const out = [];
  on[ev.t](st, ev, out);
  return out;
}

/* 탐색기가 읽는 값 */
function overlayTokens(st, id) {
  const o = st.overlay[id];
  if (!o) { return []; }
  const out = Object.keys(o.settings || {}).map((k) => o.settings[k]);
  if (o.method !== undefined) { out.push(o.method); }
  return out;
}
function overlaySlot(st, id, slot) {
  const o = st.overlay[id];
  if (!o) { return undefined; }
  return slot === 'method' ? o.method : (o.settings || {})[slot];
}
function viewReady(st) { return Boolean(st.current) && !st.loading && Boolean(st.info) && st.info.id === st.current; }
function shownFlat(st, id) {
  if (!st.info || st.info.id !== id) { return null; }
  const sh = shown(st);
  return { method: sh.method, k: sh.given.k, t: sh.given.t };
}
function indicators(st, id) {
  // pendingScale 은 지금 보는 사진에서만 화면에 쓰입니다(pendingScaleOf(state.info), app.js 2465)
  const running = Boolean(st.analysisJobs[id]) || (id === st.current && Boolean(st.info) && st.info.id === id && Boolean(st.pendingScale[id]));
  const waiting = Boolean(st.list[id]) && !st.analysisJobs[id] && overlayChanged(st.overlay[id]);
  return { running: running, waiting: waiting };
}
function knows(st, id) {
  return st.info && st.info.id === id ? { rev: null, version: st.version } : null;
}

module.exports = { name: 'old', create, step, isManual, viewReady, overlayTokens, overlaySlot, shownFlat, indicators, knows };
