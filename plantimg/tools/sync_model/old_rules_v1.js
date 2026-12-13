'use strict';
/* 최종안의 화면 규칙(순수 함수 묶음). DOM·fetch·타이머·시계를 모릅니다.
   실제 저장소에서는 이 파일이 plantimg/app/static/sync.js 가 되고(브라우저에서는 window.PlantimgSync, node 에서는
   module.exports), app.js 는 사건을 step(st, ev) 에 넣고 돌려받은 명령(요청 보내기, 작업 묻기, 알림)을 그대로 실행합니다.
   탐색기(explore.js, explore2.js)는 같은 step 을 쓰고, 명령을 '가는 중인 요청'으로 바꿔 모든 순서로 돌립니다.

   화면이 사진마다 들고 있는 것
     rev    : 받아들인 사진 상태 가운데 가장 새 것의 번호(서버가 매김). 이보다 옛 답은 버립니다.
     snap   : 그 사진 상태 한 장(서버의 _info + sync). 기다리는 요청(sync.pending)·적용된 번호(sync.applied)·
              받은 번호(sync.seen)·오류 목록(sync.fails)·마지막으로 끝난 분석(sync.done)이 함께 들어 있습니다.
     ov     : 아직 서버에 '적용되지 않은' 변경. 칸(reset, method, value, s:<설정 이름>)마다 {v: 값, seq: 바꾼 차례}.
              (설계 A 와 다른 점: 서버가 받아 쥐고 있어도 적용될 때까지 남기고, 분석 요청에는 늘 ov 전부를 싣습니다.
               그래서 '받았지만 적용 전에 오류로 버려진' 변경이 다음 요청에서 빠지지 않습니다.)
     hint   : 답에서 본 가장 큰 판 번호(되돌리기·축척 답의 version). 다음 요청의 base_version = max(snap.version, hint)
     flying : 이 화면이 보내고 아직 답을 받지 못한 분석 요청의 번호들,  ok : 202 를 받은 분석 요청 번호 가운데 가장 큰 것
     err    : 보이고 있는 분석 오류 글 {job, rev, mine, covered, need, user}
   '누가 어떤 답을 먼저 받았는가'는 어디에도 적지 않습니다. 판정은 adopt(사진 상태 한 장) 하나가 합니다. */

function isManual(method) { return typeof method === 'string' && method[0] === 'M'; }

/* flags 는 시험용 변종·비교용 선택입니다(실제 화면에는 없습니다):
   noRev(옛 사진 상태도 받아들임), dropAllOnDone(끝나면 받지 않은 변경까지 지움), noAckDrop(적용된 변경을 지우지 않음),
   noMut(가는 중인 요청을 '도는 중'으로 치지 않음), dropOnHeld(설계 A 처럼 서버가 쥐면 바로 지움 = C-1 이 다시 생김),
   doneClearsAll(끝남이 오류 글을 늘 지움), noCover(더 새 요청이 실어 갔는지 보지 않고 되돌림), noRelevance(남의·옛 오류 글도 보임),
   noHint(답의 판 번호를 쓰지 않음), keepOnFail(β: 오류로 버려진 변경을 되돌리지 않고 남김), failDropsAll(오류 때 ov 통째로),
   rememberUntilPending, keepOnLost */
function create(me, recipe, flags) {
  return {
    flags: Object.assign({}, flags || {}),
    me: me,                 // 이 화면의 이름(화면을 열 때마다 새로 만듦). 분석·축척 요청에 실어 보냅니다
    seq: 0,                 // 변경과 분석 요청에 매기는 번호(화면 전체에서 하나, 커지기만 함)
    recipe: recipe || { default_method: 'otsu', defaults: { k: 'k0', t: 't0' } },
    current: null, loading: null, loadSeq: 0, fresh: false,
    images: {},
    mut: {},                // 사진 번호 → 이 화면이 보낸 바꾸는 요청(분석·축척) 가운데 뒤따르는 사진 상태까지 아직 받지 못한 수
    fly: {},                // 사진 번호 → 이 화면이 보내고 아직 답을 받지 못한 요청 수(사진 정보 물음 포함)
    wait: null,             // 숫자 칸의 0.5초 기다림이 걸린 사진 번호
    scaleBusy: false,
    exportAfter: null,      // {id}: 그 사진이 조용해지면 이어서 내보냄
  };
}

function blank() { return { rev: 0, epoch: 0, snap: null, ov: {}, poll: null, gone: false, err: null, unsure: false, hint: 0, flying: [], ok: 0, cover: null }; }

function img(st, id) {
  if (!st.images[id]) { st.images[id] = blank(); }
  return st.images[id];
}

function pendingOf(im) { return im && im.snap && im.snap.sync ? im.snap.sync.pending : null; }

/** 다음 요청에 실을 판 번호: 사진 상태의 것과 답에서 본 것 가운데 큰 것 */
function ver(st, im) { return st.flags.noHint ? im.snap.version : Math.max(im.snap.version, im.hint || 0); }

/** 그 사진의 분석이 도는 중인지: 서버에 기다리는 요청이 있거나(사진 상태), 이 화면이 보낸 요청이 아직 가는 중이거나,
    연결이 끊겨 서버가 그 요청을 받았는지 모르는 동안(unsure. 사진 상태를 다시 받으면 풀림) */
function running(st, id) {
  const im = st.images[id];
  if (st.flags.noMut) { return Boolean(im && pendingOf(im)); }
  return Boolean(im && (pendingOf(im) || (st.mut[id] || 0) > 0 || im.unsure));
}

function hasOverlay(im) { return Object.keys(im.ov).length > 0; }

/** 표를 흐리게 하고 주 버튼을 [분석]으로 두는 상태(분석한 사진에 받지 않은 변경이 있고 도는 분석이 없음) */
function waiting(st, id) {
  const im = st.images[id];
  return Boolean(im && im.snap && im.snap.analyzed && !running(st, id) && hasOverlay(im));
}

function viewReady(st) { return Boolean(st.current) && !st.loading && st.fresh; }

/** 화면에 보일 설정 = 서버의 설정(기다리는 요청이 있으면 그 설정) 위에 ov */
function shown(st, id) {
  const im = st.images[id];
  const snap = im.snap;
  const ov = im.ov;
  const p = pendingOf(im);
  const base = ov.reset
    ? { method: st.recipe.default_method, value: null, given: st.recipe.defaults }
    : (p ? p.settings : snap.settings);
  const given = Object.assign({}, base.given);
  for (const slot of Object.keys(ov)) {
    if (slot.slice(0, 2) === 's:') { given[slot.slice(2)] = ov[slot].v; }
  }
  return {
    method: ov.method ? ov.method.v : base.method,
    value: ov.value ? ov.value.v : base.value,
    given: given,
  };
}

function noManualValue(st, id) {
  const sh = shown(st, id);
  return isManual(sh.method) && (sh.value === null || sh.value === undefined);
}

/** 수동 값 칸에 채워 둔 값을 보낼 값으로 삼습니다(지금의 adoptManualDraft) */
function adoptDraft(st, id, draft) {
  if (!noManualValue(st, id) || draft === null || draft === undefined) { return; }
  st.seq += 1;
  st.images[id].ov.value = { v: draft, seq: st.seq };
}

/** 분석 요청의 본문: ov 전부(지금 화면의 analysisBody 와 같은 열쇠·값) + 이 화면의 이름(client)과 이 요청의 번호(seq) */
function body(st, id) {
  const im = st.images[id];
  const ov = im.ov;
  const b = { base_version: ver(st, im), client: st.me, seq: st.seq };
  if (ov.method) { b.method = ov.method.v; }
  if (ov.value) { b.value = ov.value.v; }                        // 값만 바뀌었으면 값만 보냅니다(지금 화면의 analysisBody 와 같음)
  const s = {};
  for (const slot of Object.keys(ov)) {
    if (slot.slice(0, 2) === 's:') { s[slot.slice(2)] = ov[slot].v; }
  }
  if (Object.keys(s).length) { b.settings = s; }
  if (ov.reset) { b.reset_settings = true; }
  return b;
}

/** 번호가 seq 이하인 변경을 지웁니다(서버에 적용됐거나, 그 요청이 거절·오류로 버려져 되돌릴 때) */
function dropUpTo(im, seq) {
  for (const slot of Object.keys(im.ov)) {
    if (im.ov[slot].seq <= seq) { delete im.ov[slot]; }
  }
}

/** 번호가 lo 보다 크고 hi 이하인 변경을 지웁니다(거절된 요청만 실었던 것. lo 이하는 앞서 202 를 받은 요청이 실어 갔습니다) */
function dropRange(im, lo, hi) {
  for (const slot of Object.keys(im.ov)) {
    if (im.ov[slot].seq > lo && im.ov[slot].seq <= hi) { delete im.ov[slot]; }
  }
}

/** 오류로 버려진 변경을 '더 새 요청이 다시 실어 감'으로 두었는데(cover) 그 요청이 받아들여지지 않았으면, 그때 되돌렸어야 할
    변경을 지금 되돌립니다. cover 는 오류 글(err)과 따로 둡니다(오류 글은 사용자의 동작으로 먼저 지워질 수 있습니다) */
function recheckCover(st, im) {
  if (!im || im.gone || !im.cover || covers(st, im, im.cover.need)) { return; }
  if (im.cover.analyzed && !st.flags.keepOnFail) { dropUpTo(im, im.cover.need); }
  if (im.err && im.err.covered && im.err.need <= im.cover.need) { im.err.covered = false; }
  im.cover = null;
}

/** 번호 L 까지를 실었던 요청이 버려졌을 때, 그 변경을 이 화면의 더 새 분석 요청이 다시 실어 갔는지(가는 중이거나 202 를 받음) */
function covers(st, im, L) {
  if (st.flags.noCover) { return false; }
  return im.ok > L || im.flying.some((s) => s > L);
}

function ensurePoll(st, id, out) {
  const im = st.images[id];
  const p = pendingOf(im);
  if (p && im.poll !== p.job_id) {
    im.poll = p.job_id;
    out.push({ c: 'poll', id: id, job: p.job_id });
  } else if (!p) {
    im.poll = null;
  }
}

function dropExportAfter(st, id, failed, out) {
  if (!st.exportAfter || st.exportAfter.id !== id) { return; }
  st.exportAfter = null;
  if (failed) { out.push({ c: 'note', what: 'error', source: 'export-chain', id: id }); }
}

/* ---------------------------------------------------------------------------------------------------------
   하나뿐인 판정: 사진 상태 한 장을 받아 맞춥니다. 어느 요청의 답으로 왔든(사진 정보, 409 의 state, 묻던 작업이 끝난 뒤
   다시 받은 것, 5초 물음 뒤 받은 것) 같은 함수입니다. 한 장에 든 오류·끝남은 rev 차례대로 처리합니다.
   --------------------------------------------------------------------------------------------------------- */
function adopt(st, snap, out) {
  const id = snap.id;
  const im = st.images[id];
  if (!im || im.gone || !snap.sync) { return false; }
  const sy = snap.sync;
  if (sy.rev < im.rev && !st.flags.noRev) { return false; }        // 늦게 온 옛 답
  const prev = im.rev;
  const same = sy.rev === prev && im.snap !== null && !st.flags.noRev;
  if (!same) {
    const me = st.me;
    im.rev = sy.rev;
    im.snap = snap;
    const evs = [];
    for (const f of sy.fails || []) { if (f.rev > prev) { evs.push({ t: 'fail', rev: f.rev, f: f }); } }
    if (sy.done && sy.done.rev > prev) { evs.push({ t: 'done', rev: sy.done.rev, d: sy.done }); }
    evs.sort((a, b) => a.rev - b.rev);
    for (const e of evs) {
      if (e.t === 'fail') {
        const f = e.f;
        const L = f.lost[me] || 0;                                  // 그 작업이 쥐고 있다가 버린 내 번호(없으면 0)
        const mine = L > 0 || f.by.indexOf(me) >= 0;                // 내 요청(분석·축척)이 그 작업 줄에 실려 있었음
        const watched = prev > 0 && prev >= f.since;                // 그 작업 줄이 기다리는 것을 이 화면이 보고 있었음
        if (!mine && !watched && !st.flags.noRelevance) { continue; }   // 남의 작업의, 본 적 없는 오류: 알리지 않음
        const covered = L > 0 && covers(st, im, L);                 // 버려진 변경을 내 더 새 요청이 다시 실어 감
        im.err = { job: f.job_id, rev: f.rev, mine: mine, covered: covered, need: L, user: false, analyzed: f.analyzed };
        out.push({ c: 'note', what: 'error', source: 'analyze', id: id, job: f.job_id });
        dropExportAfter(st, id, true, out);
        // 오류로 버려진 내 변경은 오류 글과 함께 되돌립니다(그때 분석한 사진이었을 때. 분석 전 사진은 다음 [분석]에 다시 실음)
        if (L > 0 && !covered && f.analyzed && !st.flags.keepOnFail) { dropUpTo(im, L); }
        if (L > 0) { im.cover = covered ? { need: L, analyzed: f.analyzed } : null; }
        if (f.analyzed && st.flags.failDropsAll) { im.ov = {}; if (st.wait === id) { st.wait = null; } }
      } else {
        const d = e.d;
        const rel = d.by.indexOf(me) >= 0 || (prev > 0 && prev >= d.since);
        let clear = false;
        if (im.err && d.rev > im.err.rev) {
          // 남의 작업의 오류 글은 뒤의 끝남이 지웁니다. 내 오류 글은, 버려진 변경을 다시 실은 요청이 적용됐을 때만 지웁니다
          if (!im.err.mine) { clear = true; }
          else if (im.err.covered && (sy.applied[me] || 0) > im.err.need) { clear = true; }
        }
        if (st.flags.doneClearsAll && im.err) { clear = true; }
        if (clear) { im.err = null; }
        if (rel || clear || st.flags.noRelevance) { out.push({ c: 'note', what: 'done', id: id, job: d.job_id, clearError: clear }); }
      }
    }
    // 서버에 적용된 변경은 지웁니다. 한 번도 분석하지 못한 사진은 분석될 때까지 둡니다
    if (snap.analyzed && !st.flags.noAckDrop) { dropUpTo(im, sy.applied[me] || 0); }
    if (im.cover && (sy.applied[me] || 0) > im.cover.need) { im.cover = null; }
    if (snap.analyzed && st.flags.dropOnHeld && sy.pending) { dropUpTo(im, (sy.pending.acks || {})[me] || 0); }
    if (snap.analyzed && st.flags.dropAllOnDone && evs.some((e) => e.t === 'done')) { im.ov = {}; }
  }
  ensurePoll(st, id, out);
  return true;
}

/** 그 사진이 조용해졌으면(도는 분석·가는 요청·0.5초 기다림 없음) 이어서 내보냅니다 */
function settle(st, id, out) {
  const ea = st.exportAfter;
  if (!ea || ea.id !== id || running(st, id) || st.wait === id) { return; }
  st.exportAfter = null;
  startExport(st, null, out, ea.payload);
}

function follow(st, id, out, extra) {
  st.mut[id] = (st.mut[id] || 0) + 1;
  out.push({ c: 'http', kind: 'info', id: id, ctx: Object.assign({ mut: true }, extra || {}) });
}

/** 분석 요청 하나를 보냅니다. 요청마다 새 번호를 매깁니다(변경 번호와 같은 줄에서 하나씩 커짐) */
function sendAnalysis(st, id, attempt, out) {
  st.seq += 1;
  st.mut[id] = (st.mut[id] || 0) + 1;
  st.images[id].flying.push(st.seq);
  out.push({ c: 'http', kind: 'analyze', id: id, body: body(st, id), ctx: { seq: st.seq, attempt: attempt } });
}

/** byUser: 사용자가 그 사진에서 직접 일으킨 분석(단추·[분석]·내보내기)인지. 0.5초 타이머·사진 옮기기의 밀어 보내기는 아닙니다.
    오류 글은 사용자의 동작으로만 지웁니다(오류 글이 뜬 뒤에 사용자가 그 사진의 설정을 바꿨으면 그 변경의 분석도 지웁니다) */
function startAnalysis(st, id, draft, out, byUser) {
  if (!id || id !== st.current || !viewReady(st)) { return; }
  adoptDraft(st, id, draft);
  if (st.wait === id) { st.wait = null; }
  const im = st.images[id];
  if (im.err && (byUser || im.err.user || st.flags.timerClears)) {
    const user = Boolean(byUser || im.err.user);
    im.err = null;
    out.push({ c: 'note', what: 'clear', source: 'analyze', id: id, byUser: user });
  }
  sendAnalysis(st, id, 0, out);
}

/** payload: 내보내기 요청에 그대로 실을 것(고른 사진들, 누를 때 보던 정의). 규칙은 들여다보지 않습니다 */
function startExport(st, draft, out, payload) {
  const cur = st.current;
  if (cur && running(st, cur)) {
    st.exportAfter = { id: cur, payload: payload };
    out.push({ c: 'note', what: 'toast', source: 'export-after-running', id: cur });
    return;
  }
  if (st.wait) {
    st.exportAfter = { id: cur, payload: payload };
    startAnalysis(st, st.wait, draft, out, true);                  // 기다리던 숫자를 지금 보냄(flushDebounce)
    if (cur && running(st, cur)) {
      out.push({ c: 'note', what: 'toast', source: 'export-after-analysis', id: cur });
      return;
    }
    st.exportAfter = null;
  }
  const unsent = Object.keys(st.images).filter((id) => !st.images[id].gone && waiting(st, id));
  if (unsent.length) {
    out.push({ c: 'note', what: 'error', source: 'export-unsent', ids: unsent });
    return;
  }
  out.push({ c: 'export', payload: payload });
}

/** 그 사진이 목록에서 빠짐(내가 뺐거나, 사진 정보 물음이 404) */
function forget(st, id, out) {
  const im = st.images[id];
  if (im) {
    const rev = im.rev;                                             // rev 는 남겨 둡니다(다시 열어도 옛 답을 버리게)
    const epoch = im.epoch + 1;                                     // 빼기 전에 보낸 요청의 답(404 포함)을 가려내는 번호
    st.images[id] = blank();
    st.images[id].rev = rev;
    st.images[id].epoch = epoch;
    st.images[id].gone = true;
  }
  if (st.wait === id) { st.wait = null; }
  dropExportAfter(st, id, false, out);
  if (id === st.current) { st.loadSeq += 1; st.current = null; st.loading = null; st.fresh = false; }
}

const on = {
  /** 설정을 바꿈. ev: {change: {method, value, settings, reset}, wait, draft} */
  change(st, ev, out) {
    const id = st.current;
    if (!viewReady(st)) { return; }
    const im = img(st, id);
    const c = ev.change;
    st.seq += 1;
    const seq = st.seq;
    if (im.err) { im.err.user = true; }                             // 오류 글이 뜬 뒤의 사용자 변경
    if (c.reset) {
      im.ov = { reset: { v: true, seq: seq }, method: { v: st.recipe.default_method, seq: seq } };
    }
    if (c.method !== undefined) {
      im.ov.method = { v: c.method, seq: seq };
      if (!isManual(c.method)) { delete im.ov.value; }
    }
    if (c.value !== undefined) { im.ov.value = { v: c.value, seq: seq }; }
    for (const key of Object.keys(c.settings || {})) { im.ov['s:' + key] = { v: c.settings[key], seq: seq }; }
    // 분석 전: 기억만 하고 [분석]을 누를 때 보냄(도는 중이면 바로 보냄. 지금 화면과 같음)
    if (!im.snap.analyzed && !(st.flags.rememberUntilPending ? Boolean(pendingOf(im)) : running(st, id))) { return; }
    if (noManualValue(st, id)) {
      const pickedOnly = c.method !== undefined && isManual(c.method) && !c.settings && !c.reset && c.value === undefined;
      if (!pickedOnly) { adoptDraft(st, id, ev.draft); }
      if (noManualValue(st, id)) {
        if (st.wait === id) { st.wait = null; }
        settle(st, id, out);
        return;                                                     // [수동 값]만 골랐을 때는 값을 기다림
      }
    }
    if (ev.wait) {
      st.wait = id;                                                 // 숫자 칸: 0.5초 기다렸다가 보냄
    } else {
      startAnalysis(st, id, ev.draft, out, true);
    }
  },

  /** 숫자 칸을 비움: 그 칸의 변경을 ov 에서만 지웁니다(서버 값으로 되돌리는 요청은 보내지 않음. 지금의 dropPendingSetting) */
  clearSetting(st, ev, out) {
    const id = st.current;
    const im = id ? st.images[id] : null;
    if (!im || !viewReady(st)) { return; }
    delete im.ov['s:' + ev.key];
    if (!hasOverlay(im) && st.wait === id) { st.wait = null; }
    settle(st, id, out);
  },

  /** 0.5초가 지남 */
  timer(st, ev, out) {
    const id = st.wait;
    if (!id) { return; }
    st.wait = null;
    startAnalysis(st, id, ev.draft, out, false);
    settle(st, id, out);
  },

  analyze(st, ev, out) { startAnalysis(st, st.current, ev.draft, out, true); },

  scale(st, ev, out) {
    const id = st.current;
    if (!viewReady(st) || st.scaleBusy) { return; }
    st.scaleBusy = true;
    st.mut[id] = (st.mut[id] || 0) + 1;
    out.push({ c: 'http', kind: 'scale', id: id, body: { base_version: ver(st, st.images[id]), scale: ev.scale, client: st.me }, ctx: {} });
  },

  select(st, ev, out) {
    const id = ev.id;
    if (id === st.current && viewReady(st)) { return; }
    if (st.wait) { startAnalysis(st, st.wait, ev.draft, out, false); }     // 기다리던 숫자는 사진을 바꾸기 전에 보냄
    st.loadSeq += 1;
    st.loading = id;
    st.current = id;
    st.fresh = false;
    img(st, id).gone = false;
    out.push({ c: 'http', kind: 'load', id: id, ctx: { loadSeq: st.loadSeq } });
  },

  export(st, ev, out) { startExport(st, ev.draft, out, ev.payload); },

  /** 규칙 밖에서 받은 사진 상태 한 장(편집 답 뒤의 사진 정보, 409 의 state 등)을 같은 판정에 넣습니다 */
  snap(st, ev, out) {
    if (adopt(st, ev.snap, out)) { settle(st, ev.snap.id, out); }
  },

  remove(st, ev, out) {
    if (ev.id === st.current && st.wait === ev.id) { st.wait = null; }
    out.push({ c: 'http', kind: 'remove', id: ev.id, ctx: {} });
  },

  undo(st, ev, out) {
    const id = st.current;
    if (!viewReady(st) || running(st, id)) { return; }
    out.push({ c: 'http', kind: 'undo', id: id, body: { base_version: ver(st, st.images[id]) }, ctx: {} });
  },

  redo(st, ev, out) {
    const id = st.current;
    if (!viewReady(st) || running(st, id)) { return; }
    out.push({ c: 'http', kind: 'redo', id: id, body: { base_version: ver(st, st.images[id]) }, ctx: {} });
  },

  /** 5초 물음의 답(목록)에 든 사진마다의 rev: 화면이 아는 것보다 새 것이면 그 사진 상태를 다시 받습니다. 서버의 답을 받지 못해
      모르는 사진(unsure)도 다시 묻습니다. 그 사진의 요청이 가는 중이면 이번에는 묻지 않습니다(다음 물음이 맡습니다) */
  tick(st, ev, out) {
    for (const id of Object.keys(st.images)) {
      const im = st.images[id];
      if (im.gone || im.rev === 0 || (st.fly[id] || 0) > 0) { continue; }
      if (ev.revs[id] === undefined) {                              // 목록에 없음: 다른 창이 뺌
        out.push({ c: 'note', what: 'gone', id: id });
        forget(st, id, out);
        continue;
      }
      const cares = id === st.current || hasOverlay(im) || pendingOf(im) || im.unsure || (st.exportAfter && st.exportAfter.id === id);
      if (cares && (ev.revs[id] > im.rev || im.unsure)) {
        out.push({ c: 'http', kind: 'info', id: id, ctx: { tick: true, sure: true, view: id === st.current && !st.fresh && !st.loading ? st.loadSeq : undefined } });
      }
    }
  },

  /** 끊긴 연결이 돌아옴: 지금 보는 사진, 받지 않은 변경이 있는 사진, 기다리는 작업을 알던 사진의 상태를 다시 받습니다.
      지금 보는 사진의 상태를 아직 한 번도 받지 못했으면(고른 뒤의 물음이 끊김) 그것도 다시 묻습니다 */
  online(st, ev, out) {
    for (const id of Object.keys(st.images)) {
      const im = st.images[id];
      if (im.gone) { continue; }
      const view = id === st.current && !st.fresh && !st.loading;
      if (im.rev === 0 && !view) { continue; }
      if (id === st.current || hasOverlay(im) || pendingOf(im) || im.unsure || (st.exportAfter && st.exportAfter.id === id)) {
        out.push({ c: 'http', kind: 'info', id: id, ctx: { sure: true, view: view ? st.loadSeq : undefined } });
      }
    }
  },

  /** 묻던 작업이 끝남(done·error·superseded·404 어느 것이든): 그 사진 상태를 다시 받습니다. 작업의 끝 상태는 쓰지 않습니다 */
  jobEnd(st, ev, out) {
    const im = st.images[ev.id];
    if (!im || im.gone) { return; }
    if (im.poll === ev.job) { im.poll = null; }
    const p = pendingOf(im);
    if (p && p.job_id === ev.job) { out.push({ c: 'http', kind: 'info', id: ev.id, ctx: {} }); }
  },

  /** 요청의 답. ev: {req: 보낸 명령, res: {status, …}} (status 0 은 연결 끊김) */
  reply(st, ev, out) {
    const req = ev.req;
    const res = ev.res;
    const id = req.id;
    let im = st.images[id];
    st.fly[id] = (st.fly[id] || 0) - 1;
    if (im && req.kind !== 'load' && req.kind !== 'remove' && req.ctx.epoch !== undefined && req.ctx.epoch !== im.epoch) {
      // 이 사진을 목록에서 빼기 전에 보낸 요청의 답: 버립니다(셈만 맞춤). 그 요청이 다시 연 뒤에 서버에 닿아 무엇인가 바꿨을 수
      // 있으므로, 지금 열려 있으면 사진 상태를 다시 받습니다
      if (req.kind === 'info' && req.ctx.mut) { st.mut[id] -= 1; }
      if (req.kind === 'analyze') { st.mut[id] -= 1; }
      if (req.kind === 'scale') { st.scaleBusy = false; st.mut[id] -= 1; }
      if (!im.gone && im.rev > 0 && (req.kind === 'analyze' || req.kind === 'scale') && res.status >= 200 && res.status < 300) {
        out.push({ c: 'http', kind: 'info', id: id, ctx: { sure: true } });
      }
      settle(st, id, out);
      return;
    }
    if (im && !im.gone && res && typeof res.version === 'number' && res.status >= 200 && res.status < 300 && !res.sync) {
      im.hint = Math.max(im.hint || 0, res.version);                // 바꾸는 요청의 답에 든 판 번호
    }
    if (req.kind === 'info') {
      if (req.ctx.mut) { st.mut[id] -= 1; }
      if (res.status === 200) {
        adopt(st, res, out);
        if (req.ctx.sure && im) { im.unsure = false; }              // 서버의 상태를 다시 압니다
      } else if (res.status === 404) {
        if (im && !im.gone) { out.push({ c: 'note', what: 'gone', id: id }); forget(st, id, out); }
      } else if (req.ctx.mut && im && !im.gone) {
        im.unsure = true;                                           // 바꾸는 요청 뒤의 사진 상태를 받지 못함(끊김·서버 오류)
      }
      if (req.ctx.view !== undefined && req.ctx.view === st.loadSeq && id === st.current && res.status === 200) { st.fresh = true; }
      settle(st, id, out);
    } else if (req.kind === 'analyze') {
      st.mut[id] -= 1;
      if (im) { im.flying = im.flying.filter((s) => s !== req.ctx.seq); }
      if (res.status === 202) {
        if (im && !im.gone) { im.ok = Math.max(im.ok, req.ctx.seq); }
        follow(st, id, out);                                        // 받아들여짐: 사진 상태를 받아 거기서 판정
      } else {
        // 409 답에는 사진 상태가 함께 옵니다. 먼저 그것을 받습니다(어느 갈래든)
        if (res.status === 409 && res.state) { adopt(st, res.state, out); }
        im = st.images[id];
        const known = im && !im.gone ? im.snap : null;              // 그사이 빼거나 다시 연 사진이면 없습니다
        const acked = known ? (known.sync.seen[st.me] || 0) : 0;
        if (res.status === 409 && res.state && (res.error.code === 'stale_request' || (known && acked > req.ctx.seq))) {
          // 이 화면의 더 새 요청을 서버가 이미 받았습니다. 이 요청이 실은 것은 그 요청에 다 실려 있으므로 할 일이 없습니다
        } else if (res.status === 409 && res.error.code === 'version_conflict' && req.ctx.attempt === 0 && res.state && known) {
          sendAnalysis(st, id, 1, out);                             // 판 번호 충돌: 요청 사슬마다 한 번만 다시 보냅니다
        } else {
          // 받아들여지지 않음(또는 연결 끊김): 그 요청에 실어 보낸 값을 화면에서 되돌립니다(분석한 사진일 때. 지금 화면과 같음)
          if (im && im.snap && im.snap.analyzed && !(res.status === 0 && st.flags.keepOnLost)) {
            // 이 요청보다 먼저 보낸 내 요청(202 를 받았거나 아직 답을 기다리는 것)이 실어 간 변경은 그 요청의 몫이므로 남깁니다
            const lo = Math.max(im.ok, 0, ...im.flying.filter((s) => s < req.ctx.seq));
            if (st.flags.rejectDropsAll) { dropUpTo(im, req.ctx.seq); } else { dropRange(im, lo, req.ctx.seq); }
          }
          if (res.status === 0 && im && !im.gone) { im.unsure = true; }
          out.push({ c: 'note', what: 'error', source: 'analyze-request', id: id, status: res.status });
          dropExportAfter(st, id, res.status !== 0, out);
          if (res.status === 409 && !res.state) { out.push({ c: 'http', kind: 'info', id: id, ctx: {} }); }
        }
      }
      recheckCover(st, st.images[id]);
      settle(st, id, out);
    } else if (req.kind === 'scale') {
      st.scaleBusy = false;
      st.mut[id] -= 1;
      if (res.status === 200) {
        follow(st, id, out);
      } else {
        if (res.status === 409 && res.state) { adopt(st, res.state, out); }
        if (res.status === 0 && im && !im.gone) { im.unsure = true; }
        out.push({ c: 'note', what: 'error', source: 'scale', id: id, status: res.status });
        dropExportAfter(st, id, res.status !== 0, out);             // 축척이 바뀌지 않았으니 이어서 내보내지 않습니다
      }
      settle(st, id, out);
    } else if (req.kind === 'load') {
      if (req.ctx.loadSeq !== st.loadSeq) { return; }
      st.loading = null;
      if (res.status !== 200) { st.current = null; return; }
      out.push({ c: 'http', kind: 'info', id: id, ctx: { view: st.loadSeq } });
    } else if (req.kind === 'remove') {
      if (res.status !== 200) { out.push({ c: 'note', what: 'error', source: 'remove', id: id, status: res.status }); return; }
      forget(st, id, out);
    } else if (req.kind === 'undo' || req.kind === 'redo') {
      if (res.status === 200) {
        out.push({ c: 'http', kind: 'info', id: id, ctx: {} });
      } else {
        if (res.status === 409 && res.state) { adopt(st, res.state, out); }
        out.push({ c: 'note', what: 'error', source: 'edit', id: id, status: res.status });
      }
    }
  },
};

/** 사건 하나를 넣고 명령 목록을 돌려받습니다. st 를 그 자리에서 고칩니다. */
function step(st, ev) {
  const out = [];
  on[ev.t](st, ev, out);
  for (const cmd of out) {
    if (cmd.c === 'http') {
      st.fly[cmd.id] = (st.fly[cmd.id] || 0) + 1;
      cmd.ctx.epoch = st.images[cmd.id] ? st.images[cmd.id].epoch : 0;
    }
  }
  return out;
}

/* 탐색기와 시험이 읽는 값 */
function overlayTokens(st, id) {
  const im = st.images[id];
  return im ? Object.keys(im.ov).filter((s) => s !== 'reset' && s !== 'value').map((s) => im.ov[s].v) : [];
}
function overlaySlot(st, id, slot) {
  const im = st.images[id];
  const key = slot === 'method' ? 'method' : 's:' + slot;
  return im && im.ov[key] ? im.ov[key].v : undefined;
}
function shownFlat(st, id) {
  const sh = shown(st, id);
  return { method: sh.method, k: sh.given.k, t: sh.given.t };
}
function indicators(st, id) {
  return { running: running(st, id), waiting: waiting(st, id) };
}
function knows(st, id) {
  const im = st.images[id];
  return im && im.snap ? { rev: im.rev, version: im.snap.version } : null;
}
function errorOf(st, id) {
  const im = st.images[id];
  return im && im.err ? im.err.job : null;
}

module.exports = { name: 'new', create, step, adopt, shown, running, waiting, viewReady, body, isManual,
  overlayTokens, overlaySlot, shownFlat, indicators, knows, errorOf };
