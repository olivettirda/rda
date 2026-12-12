'use strict';
/* 설정 맞추기의 규칙(순수 함수 묶음). DOM·fetch·타이머·시계를 쓰지 않습니다.
   app.js 는 사건을 step(st, ev) 에 넣고 돌려받은 명령(요청 보내기, 작업 묻기, 화면에 보이기, 알림)을 그대로 실행합니다.
   같은 파일을 node 의 모든 순서 탐색기(tools/sync_model/explore.js, explore2.js)와 규칙 시험(tests/unit/test_app_sync_rules.py)이
   그대로 불러 씁니다. 브라우저에서는 window.PlantimgSync, node 에서는 module.exports 입니다(파일 끝).
   규칙 번호(R1~R18)와 메운 구멍(D1~D6)은 docs/PHASE4_PLAN.md 와 설계 기록의 번호입니다.

   화면이 사진마다 들고 있는 것(st.images[id])
     rev    받아들인 사진 상태 가운데 가장 새 것의 번호(서버가 매김). 이보다 옛 답은 버립니다(R1).
     snap   그 사진 상태 한 장(서버의 사진 정보 + sync). 기다리는 요청(sync.pending)·적용된 번호(sync.applied)·받은 번호(sync.seen)·
            오류 목록(sync.fails)·마지막으로 끝난 분석(sync.done)이 함께 들어 있습니다.
     ov     아직 서버에 '적용되지 않은' 변경. 칸(reset, method, value, s:<설정 이름>)마다 {v: 값, seq: 바꾼 차례}.
     hint   답에서 본 가장 큰 판 번호. 다음 요청의 base_version = max(snap.version, hint).
     flying 이 화면이 보내고 아직 답을 받지 못한 분석 요청의 번호들. ok: 202 를 받은 분석 요청 번호 가운데 가장 큰 것.
     sent   [D2] 아직 받아들여졌을 수 있는 내 분석 요청마다 실어 보낸 칸들 {seq, vals, away}. 거절된 요청의 칸을 되돌릴 때 이 값으로 돌립니다.
            away: 보낸 뒤 사용자가 이 사진을 떠났음(또는 이 사진을 보지 않을 때 보냄). 그 요청의 거절 글은 띄우지 않습니다(재수정 1차 func-6).
     err    보이고 있는 분석 오류 글 {job, rev, mine, covered, need, user, analyzed, request, refused}.
            refused: 이 글 때문에 [내보내기]를 한 번 막았음(이어 내보내기를 그만둠 포함. 재수정 1차 func-7).
     rej    [D3] 더 새 요청이 가는 중이라 미뤄 둔 거절 {seq, status, error, analyzed}. rjx: 글을 띄운 거절 가운데 가장 큰 번호.
     vask   [D6] 지금 보이는 장을 물은 차례(같은 rev 의 장은 더 나중에 물은 답만 보입니다).
     epoch  목록에서 뺄 때마다 +1. 빼기 전에 보낸 요청의 답을 가려냅니다(R14).
     unsure·ug  서버가 내 요청을 받았는지 모름과 그 세대(R13).  poll: 묻는 작업 번호(R7).  cover: 오류로 버려진 변경을 더 새 요청이
            다시 실어 감(R8).  gone: 목록에서 빠짐.
     ended  묻던 작업의 끝을 받았는데 판이 오른 사진 상태를 아직 받지 못함(그 작업 번호. 재수정 3차 '사진마다 한 줄')
   snap 은 받은 답을 복사해 둔 것입니다. 화면(app.js)에 넘기는 view 명령의 snap 과 같은 물건이 아니므로, 화면이 받은 장을 고쳐도
   규칙의 판 번호·되돌리기 기록은 바뀌지 않습니다(재수정 3차 R2-03).
   '누가 어떤 답을 먼저 받았는가'는 어디에도 적지 않습니다. 사진 상태의 판정은 adopt 하나가 합니다. */
(function () {
  function isManual(method) { return method === 'manual'; }

  function clone(x) { return x === undefined ? undefined : JSON.parse(JSON.stringify(x)); }

  /** 규칙의 상태를 새로 만듭니다. me: 이 화면의 이름(화면을 열 때마다 새로 만듦). recipe: GET /api/state 의 recipe
      (default_method, defaults, settings 를 읽음) */
  function create(me, recipe) {
    return {
      me: me,
      seq: 0,                 // 변경과 분석 요청에 매기는 번호(화면 전체에서 하나, 커지기만 함. R2)
      ask: 0,                 // 요청마다 매기는 물은 차례(D6)
      recipe: recipe || { default_method: 'otsu', defaults: {}, settings: {} },
      current: null, loading: null, loadSeq: 0, fresh: false,
      loaded: false,          // 지금 보는 사진을 서버가 메모리에 두고 있다고 믿는가(R17)
      images: {},
      mut: {},                // 사진 번호 → 보낸 바꾸는 요청(분석·축척) 가운데 뒤따르는 사진 상태까지 아직 받지 못한 수
      fly: {},                // 사진 번호 → 보내고 아직 답을 받지 못한 요청 수(사진 정보 물음 포함)
      wait: null,             // 숫자 칸의 0.5초 기다림이 걸린 사진 번호
      line: {},               // [재수정 3차] 사진 번호 → 그 사진에 보낸 줄 명령(축척·되돌리기·다시 하기·물체 빼기·되살리기) 가운데 답과 뒤따르는
                              // 사진 상태까지 아직 받지 못한 수. 예전의 scaleBusy(화면 전체에 하나)·edits 를 사진마다 하나로 모음
      fol: {},                // 사진 번호 → 받아들여진 분석 요청 뒤에 묻는, 아직 답을 받지 못한 사진 정보 수(내보내기 알림의 '분석 중' 판단)
      exporting: 0,           // [재수정 3차 (ㄹ)] 보낸 내보내기 요청 가운데 아직 답(exported 사건)을 받지 못한 수
      removing: {},           // [재수정 3차] 사진 번호 → 보내고 아직 답을 받지 못한 빼기 요청 수
      queue: [],              // [{ev, id, epoch, ana}]: 앞 요청이 도는 동안 받지 못한 사용자 명령(되돌리기·다시 하기·축척, 재수정 2차부터 물체 빼기·
                              // 되살리기, 재수정 3차부터 목록에서 빼기). 막던 것이 풀리면 사진마다 차례로 보냄(func-3). ana: 물체 빼기를 누를 때 본 분석(anaKey)
      reloadOnOnline: null,   // 끊김에 답을 잃은 읽기의 사진: 연결이 돌아오면 다시 읽음(재수정 1차 func-5)
      exportAfter: null,      // {id, payload, ids, sent, other}: 그 사진이 조용해지면 이어서 내보냄(R12). other: 보는 사진이 아니라 줄에 명령을 둔
                              // 다른 사진을 기다림(재수정 2차 R1-02)
      view: null,             // {id, rev}: 지금 보는 사진을 고른 뒤 처음 받아들인 장의 rev(그 뒤로 계속 보고 있음. R8 의 watched)
      listRev: 0,             // 받아들인 목록 답 가운데 가장 큰 rev
      openGen: 0,             // 내가 사진을 처음 열거나 빼거나 다시 열 때마다 +1(그 앞에 물은 목록 답은 쓰지 않음)
    };
  }

  function blank() {
    return { rev: 0, epoch: 0, snap: null, ov: {}, poll: null, gone: false, err: null, unsure: false, ug: 0, hint: 0,
      flying: [], ok: 0, cover: null, sent: [], rej: null, rjx: 0, vask: 0, lastSent: 0, under: [], maybe: [] };
  }

  /** 서버가 그 요청을 받았는지 모르게 됨(연결 끊김). 세대를 올려, 그 앞에 물은 사진 정보 답이 이것을 풀지 못하게 합니다 */
  function markUnsure(im) { im.unsure = true; im.ug += 1; }

  function img(st, id) {
    if (!st.images[id]) { st.images[id] = blank(); }
    return st.images[id];
  }

  function pendingOf(im) { return im && im.snap && im.snap.sync ? im.snap.sync.pending : null; }

  function hasOverlay(im) { return Object.keys(im.ov).length > 0; }

  /** 다음 요청에 실을 판 번호: 사진 상태의 것과 답에서 본 것 가운데 큰 것 */
  function version(st, id) {
    const im = st.images[id];
    if (!im || !im.snap) { return null; }
    return Math.max(im.snap.version, im.hint || 0);
  }

  /** 그 사진의 분석이 도는 중인지(R6): 서버에 기다리는 요청이 있거나, 보낸 바꾸는 요청이 아직 가는 중이거나, 연결이 끊겨
      서버가 그 요청을 받았는지 모르는 동안 */
  function running(st, id) {
    const im = st.images[id];
    return Boolean(im && (pendingOf(im) || (st.mut[id] || 0) > 0 || im.unsure));
  }

  /** [재수정 3차 (ㅂ)] 그 사진에 분석이 도는 중인지(서버의 작업, 가는 분석 요청, 받아들여진 분석 뒤의 사진 정보 물음, 끊김으로 모름).
      축척·편집의 답만 기다리는 것은 들지 않습니다(내보내기 알림 문구를 가름) */
  function anaBusy(st, id) {
    const im = st.images[id];
    return Boolean(im && (pendingOf(im) || im.flying.length > 0 || im.unsure || (st.fol[id] || 0) > 0 || im.qana));
  }

  /** 표를 흐리게 하고 주 버튼을 [분석]으로 두는 상태(분석한 사진에 받지 않은 변경이 있고 도는 분석이 없음) */
  function waiting(st, id) {
    const im = st.images[id];
    return Boolean(im && im.snap && im.snap.analyzed && !running(st, id) && !im.qana && hasOverlay(im));
  }

  function viewReady(st) { return Boolean(st.current) && !st.loading && st.fresh; }

  /** 받지 않은 변경을 지금 화면(app.js)의 overlay 꼴로: {reset?, method?, value?, settings: {이름: 값}}. 없으면 null */
  function overlayOf(st, id) {
    const im = st.images[id];
    const ov = viewOv(st, id);
    if (!im || !Object.keys(ov).length) { return null; }
    const out = { settings: {} };
    for (const slot of Object.keys(ov)) {
      if (slot.slice(0, 2) === 's:') { out.settings[slot.slice(2)] = ov[slot].v; } else { out[slot] = ov[slot].v; }
    }
    return out;
  }

  /** 받지 않은 변경 하나(설정 바꾸기 사건)를 칸 표 ov 에 얹습니다(on.change 와 같은 규칙) */
  function putChange(st, ov, c, seq) {
    if (c.reset) {
      for (const slot of Object.keys(ov)) { delete ov[slot]; }
      ov.reset = { v: true, seq: seq };
      ov.method = { v: (st.recipe || {}).default_method, seq: seq };
    }
    if (c.method !== undefined) {
      ov.method = { v: c.method, seq: seq };
      if (!isManual(c.method)) { delete ov.value; }
    }
    if (c.value !== undefined) { ov.value = { v: c.value, seq: seq }; }
    for (const key of Object.keys(c.settings || {})) { ov['s:' + key] = { v: c.settings[key], seq: seq }; }
  }

  /** [재수정 4차 (가)] 화면에 보일 받지 않은 변경: ov 위에 내보내기 울타리 동안 누르고 미뤄 둔 설정 바꾸기·칸 비우기를 누른 차례대로
      얹습니다(사용자가 친 값이 칸에 그대로 보이게. 그 값은 내보낸 뒤에 보냄) */
  function viewOv(st, id) {
    const im = st.images[id];
    if (!im) { return {}; }
    const later = st.queue.filter((q) => q.after && q.id === id && q.epoch === im.epoch);
    if (!later.length) { return im.ov; }
    const ov = clone(im.ov);
    for (const q of later) {
      if (q.ev.t === 'change') { putChange(st, ov, q.ev.change, Infinity); }
      if (q.ev.t === 'clearSetting') { delete ov['s:' + q.ev.key]; }
    }
    return ov;
  }

  /** 화면에 보일 설정(R5) = 서버의 설정(기다리는 요청이 있으면 그 설정) 위에 받지 않은 변경. [기본값 쓰기] 뒤의 바탕은
      엔진 기본값(recipe.defaults) 위에 레시피 파일의 값(recipe.settings)입니다(지금의 shownSettings 와 같음) */
  function shown(st, id) {
    const im = st.images[id];
    if (!im || !im.snap) { return null; }
    const ov = viewOv(st, id);
    const p = pendingOf(im);
    const recipe = st.recipe || {};
    const base = ov.reset
      ? { method: recipe.default_method, value: null, resolved: Object.assign({}, recipe.defaults || {}, recipe.settings || {}) }
      : (p ? p.settings : im.snap.settings) || {};
    const resolved = Object.assign({}, base.resolved || {});
    for (const slot of Object.keys(ov)) {
      if (slot.slice(0, 2) === 's:') { resolved[slot.slice(2)] = ov[slot].v; }
    }
    return {
      overlay: overlayOf(st, id),
      method: ov.method ? ov.method.v : base.method,
      value: ov.value ? ov.value.v : base.value,
      resolved: resolved,
    };
  }

  /** 축척 패널이 읽는 '바뀌는 중인 축척'(R5, 지금의 pendingScaleOf 값): 든 장의 기다리는 요청이 축척을 바꾸는 중일 때만 */
  function pendingView(st, id) {
    const p = pendingOf(st.images[id]);
    if (!p || !p.scale_changed) { return null; }
    return { scale: p.scale, warnings: p.scale_warnings || [], min_area: p.min_area === undefined ? null : p.min_area,
      thin: p.thin === undefined ? null : p.thin };
  }

  function noManualValue(st, id) {
    const sh = shown(st, id);
    return Boolean(sh) && isManual(sh.method) && (sh.value === null || sh.value === undefined);
  }

  /** 수동 값 칸에 채워 둔 값을 보낼 값으로 삼습니다(지금의 adoptManualDraft) */
  function adoptDraft(st, id, draft) {
    if (!noManualValue(st, id) || draft === null || draft === undefined) { return; }
    st.seq += 1;
    st.images[id].ov.value = { v: draft, seq: st.seq };
  }

  /** 분석 요청의 본문(R3): ov 전부(지금 화면의 analysisBody 와 같은 열쇠·값) + 이 화면의 이름(client)·이 요청의 번호(seq)·
      그 사진의 열기 번호(opened. D5: 다른 열기에 보낸 요청이면 서버가 409 stale_request 로 거절) */
  function body(st, id, vals) {
    const im = st.images[id];
    const ov = vals || im.ov;
    const b = { base_version: version(st, id), client: st.me, seq: st.seq };
    const sy = im.snap && im.snap.sync;
    if (sy && typeof sy.opened === 'number') { b.opened = sy.opened; }
    if (ov.method) { b.method = ov.method.v; }
    if (ov.value) { b.value = ov.value.v; }
    const s = {};
    for (const slot of Object.keys(ov)) {
      if (slot.slice(0, 2) === 's:') { s[slot.slice(2)] = ov[slot].v; }
    }
    if (Object.keys(s).length) { b.settings = s; }
    if (ov.reset) { b.reset_settings = true; }
    return b;
  }

  /** 번호가 seq 이하인 변경을 지웁니다(서버에 적용됐거나, 오류로 버려져 되돌릴 때) */
  function dropUpTo(im, seq) {
    for (const slot of Object.keys(im.ov)) {
      if (im.ov[slot].seq <= seq) { delete im.ov[slot]; }
    }
    im.sent = im.sent.filter((e) => e.seq > seq);
  }

  /** 서버가 적용한 이 화면의 가장 새 분석 요청 번호(받은 사진 상태의 sync.applied) */
  function appliedOf(st, im) { return im && im.snap && im.snap.sync ? (im.snap.sync.applied[st.me] || 0) : 0; }

  /** [D2] 번호가 seq 보다 작은, 아직 받아들여졌을 수 있는 내 요청 가운데 그 칸을 실은 가장 새 것 */
  function aliveBefore(im, seq, slot) {
    let best = null;
    for (const e of im.sent) {
      if (e.seq < seq && e.vals[slot] && (!best || e.seq > best.seq)) { best = e; }
    }
    return best;
  }

  /** 받아들여지지 않은 요청(번호 hi)만 실었던 칸(lo < seq <= hi)을 되돌립니다. [D2] 그 칸을 실은, 아직 받아들여졌을 수 있는
      가장 새 내 요청이 있으면 그 값으로 돌리고(서버가 그 값을 쥐고 있을 수 있음), 없으면 지웁니다(서버의 값을 따름).
      돌려놓은 값의 번호가 서버가 이미 적용한 내 번호(applied) 이하이면 그 값은 서버에 있으므로 보낼 설정으로 두지 않습니다(R4) */
  function revert(im, lo, hi, applied) {
    const back = [];
    for (const slot of Object.keys(im.ov)) {
      if (im.ov[slot].seq > lo && im.ov[slot].seq <= hi) {
        const e = aliveBefore(im, hi, slot);
        if (e) { im.ov[slot] = clone(e.vals[slot]); } else { delete im.ov[slot]; }
        if (im.ov[slot]) { back.push(slot); }
      }
    }
    if (im.ov.method && isManual(im.ov.method.v) && !im.ov.value) {
      const e = aliveBefore(im, hi, 'value');
      if (e) { im.ov.value = clone(e.vals.value); back.push('value'); }
    }
    for (const slot of back) { if (im.ov[slot] && im.ov[slot].seq <= (applied || 0)) { delete im.ov[slot]; } }
  }

  /** 오류 글을 띄웁니다. 앞 글이 아직 지워지지 않았으면 그 밑에 둡니다: 위 글이 끝남으로 지워질 때 밑의 글이 아직 남을 것이면
      다시 보입니다(D7: 작업 오류와 요청 거절이 화면에 닿는 차례가 달라도 끝에 남는 글이 같게). 글 자리는 하나입니다 */
  function pushErr(im, e, note, out) {
    if (im.err) {
      im.under.push(im.err);
      if (im.under.length > 8) { im.under.shift(); }
    }
    e.note = note;
    im.err = e;
    out.push(note);
  }

  /** 지금 글과 밑의 글 모두에 fn 을 씁니다 */
  function eachErr(im, fn) {
    if (im.err) { fn(im.err); }
    for (const e of im.under) { fn(e); }
  }

  /** 번호 L 까지를 실었던 요청이 버려졌을 때, 그 변경을 이 화면의 더 새 분석 요청이 다시 실어 갔는지(가는 중이거나 202) */
  function covers(im, L) {
    return im.ok > L || im.flying.some((s) => s > L) || im.maybe.some((s) => s > L) || Boolean(im.qana);
  }

  /** 오류로 버려진 변경을 '더 새 요청이 다시 실어 감'으로 두었는데(cover) 그 요청이 받아들여지지 않았으면 지금 되돌립니다 */
  function recheckCover(im, out) {
    if (!im || im.gone || !im.cover || covers(im, im.cover.need)) { return; }
    const lost = im.cover.analyzed ? Object.keys(im.ov).filter((s) => im.ov[s].seq <= im.cover.need) : [];
    if (im.cover.analyzed) { dropUpTo(im, im.cover.need); }
    const need = im.cover.need;
    const top = im.err;
    eachErr(im, (e) => { if (e.covered && e.need <= need && e.coverSeq === undefined) { e.covered = false; e.lost = lost; } });
    im.cover = null;
    // 덮였던 오류의 칸을 지금 되돌림: 떠 있는 그 오류 글을 다시 띄웁니다(값이 사라지는 걸음에 그 까닭이 함께 보이게)
    if (out && lost.length && top && top === im.err && !top.covered && top.need <= need) { out.push(Object.assign({}, top.note, { again: true })); }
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
    // [재수정 2차] 다른 사진에서 누른 [내보내기]가 이 사진의 줄을 기다리는 중(other): 이 사진의 오류·거절로 그만두지 않고, 이 사진이
    // 조용해지면 냅니다(settle). 그 오류·거절이 닿은 뒤 그 사진에서 누른 [내보내기]는 이 사진의 오류를 보지 않고 내보내므로 끝이 같게
    if (failed && st.exportAfter.other) { return; }
    st.exportAfter = null;
    if (failed) { out.push({ c: 'note', what: 'error', source: 'export-chain', id: id }); }
  }

  /* ---------------------------------------------------------------------------------------------------------------
     R1 하나뿐인 판정: 사진 상태 한 장을 받아 맞춥니다. 어느 요청의 답으로 왔든(사진 정보, 409 의 state, 묻던 작업이 끝난 뒤
     다시 받은 것, 5초 물음 뒤 받은 것) 같은 함수입니다. 한 장에 든 오류·끝남은 rev 차례대로 처리합니다(R8·R9).
     ask: 그 장을 물은 차례(D6). 같은 rev 의 장은 규칙의 상태를 바꾸지 않고, 지금 보이는 장보다 나중에 물은 것만 화면에 보입니다
     (loaded·current·levels 처럼 rev 없이 바뀌는 값이 먼저 물은 답으로 되돌아가지 않게). 규칙 밖에서 받은 장(snap 사건)은 ask 가 없습니다.
     --------------------------------------------------------------------------------------------------------------- */
  function adopt(st, snap, out, ask) {
    const id = snap.id;
    const im = st.images[id];
    if (!im || im.gone || !snap.sync) { return false; }
    const sy = snap.sync;
    if (sy.rev < im.rev) { return false; }                         // 늦게 온 옛 답
    const prev = im.rev;
    // 답을 잃은 요청을 서버가 받았음이 보이면 202 를 받은 것과 같이 둡니다(같은 rev 의 장이어도)
    const seenMe = (sy.seen || {})[st.me] || 0;
    if (im.maybe.some((x) => x <= seenMe)) {
      im.ok = Math.max(im.ok, ...im.maybe.filter((x) => x <= seenMe));
      im.maybe = im.maybe.filter((x) => x > seenMe);
    }
    const same = sy.rev === prev && im.snap !== null;
    if (same) {
      ensurePoll(st, id, out);
      if (ask === undefined || ask <= im.vask) { return true; }    // 같은 rev 의 먼저 물은 답: 보이는 값을 바꾸지 않음(D6)
      im.vask = ask;
    } else {
      const me = st.me;
      im.rev = sy.rev;
      im.snap = clone(snap);                                         // 재수정 3차 R2-03: 화면에 넘기는 장과 다른 물건
      im.vask = ask || 0;
      const p2 = pendingOf(im);
      if (im.ended && !(p2 && p2.job_id === im.ended)) { delete im.ended; }   // 끝난 작업이 빠진 사진 상태를 받음
      // 사용자가 이 사진을 고른 뒤 받아들인 장이 이미 있고 지금도 보고 있음: 그 사이 남의 작업이 시작해 끝났으면 화면이 그 작업의
      // 기다림을 못 봤어도 사용자는 그 사진을 보고 있었으므로 알립니다(D7: 기다림이 든 장이 먼저 닿든 끝남이 든 장이 먼저 닿든 같게)
      const viewing = id === st.current && Boolean(st.view) && st.view.id === id;
      if (im.carry) {                                                // [D1] 빼기 때 떠 있던 작업 오류 글을 다시 띄움
        for (const e of im.carry) { pushErr(im, e, Object.assign({}, e.note, { again: true }), out); }
        delete im.carry;
      }
      const evs = [];
      for (const f of sy.fails || []) { if (f.rev > prev) { evs.push({ t: 'fail', rev: f.rev, f: f }); } }
      if (sy.done && sy.done.rev > prev) { evs.push({ t: 'done', rev: sy.done.rev, d: sy.done }); }
      evs.sort((a, b) => a.rev - b.rev);
      for (const e of evs) {
        if (e.t === 'fail') {
          const f = e.f;
          const L = (f.lost || {})[me] || 0;                       // 그 작업이 쥐고 있다가 버린 내 번호(없으면 0)
          const mine = L > 0 || (f.by || []).indexOf(me) >= 0;     // 내 요청(분석·축척)이 그 작업 줄에 실려 있었음
          const watched = prev > 0 && (prev >= f.since || viewing); // 그 작업 줄이 기다리는 것을 이 화면이 봤거나, 사용자가 줄곧 보고 있음
          if (L > 0) { im.sent = im.sent.filter((x) => x.seq > L); }   // 그 번호까지의 내 요청은 서버가 버렸음
          if (!mine && !watched) { continue; }                      // 남의 작업의, 본 적 없는 오류: 알리지 않음
          const covered = L > 0 && covers(im, L);                   // 버려진 변경을 내 더 새 요청이 다시 실어 감
          // lost: 오류와 함께 되돌려 잃은 내 칸들. 뒤에 보내는 요청이 그 칸들을 다 다시 실으면(사용자가 새 값을 침) 그 요청이 적용될 때
          // 이 글을 지웁니다(sendAnalysis. D7: 오류가 그 요청을 보내기 전에 닿든 뒤에 닿든 같게)
          const lost = L > 0 && !covered && f.analyzed ? Object.keys(im.ov).filter((s) => im.ov[s].seq <= L) : [];
          pushErr(im, { job: f.job_id, rev: f.rev, mine: mine, covered: covered, need: L, user: false, analyzed: f.analyzed, lost: lost },
            { c: 'note', what: 'error', source: 'analyze', id: id, job: f.job_id, error: f.error }, out);
          // 이어 내보내기는 그만둡니다(R12). 다만 [내보내기]를 누르기 전에 보낸 내 더 새 요청(번호 > L)이 버려진 변경을 다시 실어
          // 가는 중이면 그 요청의 결과를 기다립니다(그 요청도 오류·거절이면 그때 그만둠). 오류가 화면에 닿는 때가 누르기 전이든
          // 뒤든 같게 하려는 것입니다(D7)
          const ea = st.exportAfter;
          if (ea && ea.id === id && ea.other) {
            // 다른 사진에서 누른 [내보내기]가 이 사진의 줄을 기다림: 그만두지 않고 막은 것으로도 적지 않음(재수정 2차. dropExportAfter 참고)
          } else if (!(ea && ea.id === id && covered && L < (ea.sent || 0))) {
            if (ea && ea.id === id) { im.err.refused = true; }       // 이 오류로 [내보내기]를 막았음: 다시 누르면 보냄(func-7)
            dropExportAfter(st, id, true, out);
          }
          // 오류로 버려진 내 변경은 오류 글과 함께 되돌립니다(그때 분석한 사진이었을 때. 분석 전 사진은 다음 [분석]에 다시 실음)
          if (L > 0 && !covered && f.analyzed) { dropUpTo(im, L); }
          if (L > 0) { im.cover = covered ? { need: L, analyzed: f.analyzed } : null; }
        } else {
          const d = e.d;
          // (라) 이 화면만 넣은 작업이 끝나 오른 판은 내 것으로 셉니다(줄에 선 명령의 판 번호)
          if (Array.isArray(d.by) && d.by.length > 0 && d.by.every((c) => c === me)) { im.mine = (im.mine || 0) + 1; }
          const rel = (d.by || []).indexOf(me) >= 0 || (prev > 0 && (prev >= d.since || viewing));
          // 남의 작업의 오류 글은 뒤의 끝남이 지웁니다. 내 오류 글은, 잃은 변경을 다시 실은 요청이 적용됐을 때만 지웁니다(R9.
          // D3·D7: 글이 그 요청을 보내기 전에 닿든 뒤에 닿든 끝에 남는 글이 같게). 밑의 글도 같은 규칙으로 지웁니다
          const gone = (x) => d.rev > x.rev && (!x.mine || (x.covered && (sy.applied[me] || 0) > x.need));
          im.under = im.under.filter((x) => !gone(x));
          const clear = Boolean(im.err) && gone(im.err);
          if (clear) { im.err = null; }
          if (rel || clear) {
            out.push({ c: 'note', what: 'done', id: id, job: d.job_id, clearError: clear, notice: d.notice || '', n_rows: d.n_rows });
          }
          if (clear && im.under.length) {
            im.err = im.under.pop();                                 // 밑에 남은 글을 다시 띄웁니다
            out.push(Object.assign({}, im.err.note, { again: true }));
          }
        }
      }
      // R4: 서버에 적용된 변경은 지웁니다. 적용된 뒤 누가 되돌려 '분석 전'이 된 사진에서도 지웁니다
      dropUpTo(im, sy.applied[me] || 0);
      if (im.cover && (sy.applied[me] || 0) > im.cover.need) { im.cover = null; }
      if (id === st.current && !(st.view && st.view.id === id)) { st.view = { id: id, rev: sy.rev }; }
      ensurePoll(st, id, out);
    }
    // 화면은 이 명령으로만 보이는 사진 정보를 바꿉니다. loaded 는 장에 든 값이 아니라 규칙이 믿는 값입니다(R17)
    // ana: 그 장이 가리키는 분석(anaKey). 화면은 이것이 바뀌면 표에서 고른 물체를 비웁니다(재수정 3차 (ㅁ): 물체 번호는 분석마다 매김)
    out.push({ c: 'view', id: id, snap: snap, loaded: id === st.current ? st.loaded : snap.loaded !== false, ana: anaKey(im) });
    return true;
  }

  /** 409 답에 함께 온 사진 상태를 받습니다(R10·R11. 같은 판정) */
  function adoptConflict(st, snap, out, ask) {
    return adopt(st, snap, out, ask);
  }

  /** 사진을 (다시) 읽습니다. reread 면 파일을 새로 읽습니다([다시 읽기]). ov·묻던 작업·epoch 는 그대로 둡니다(R17) */
  function reload(st, id, out, reread) {
    if (st.current && st.current !== id) { leave(st.images[st.current]); }
    st.loadSeq += 1;
    st.loading = id;
    if (st.current !== id) { st.view = null; }
    st.current = id;
    st.fresh = false;
    st.loaded = false;
    const isNew = !st.images[id];
    const im = img(st, id);
    if (im.gone || isNew) { im.gone = false; st.openGen += 1; }
    out.push({ c: 'http', kind: 'load', id: id, body: reread ? { reload: true } : null, ctx: { loadSeq: st.loadSeq } });
  }

  /** 사용자가 그 사진을 떠남: 그때까지 보낸 분석 요청과 미뤄 둔 거절에 '떠났음'을 적습니다. 그 거절은 답이 언제 닿든 글을 띄우지
      않습니다(떠나기 전에 뜬 거절 글은 사진을 옮길 때 지워지므로 끝이 같게. 재수정 1차 func-6) */
  function leave(im) {
    if (!im) { return; }
    for (const e of im.sent) { e.away = true; }
    if (im.rej) { im.rej.away = true; }
  }

  /** 그 사진이 조용해졌으면(도는 분석·가는 요청·0.5초 기다림 없음) 이어서 내보냅니다(R12) */
  /* [재수정 1차 func-3] 앞 요청이 도는 동안 누른 되돌리기·다시 하기·축척은 버리지 않고 줄에 두었다가, 그 명령을 막던 것이 풀리면
     차례대로 보냅니다(예전에는 말없이 버려, 앞 요청의 답이 다음 명령을 누르기 전에 닿았는지에 따라 끝 설정·축척이 달랐음).
     막는 것은 예전 그대로입니다: 축척은 앞 축척 요청의 답을 기다리는 동안, 되돌리기·다시 하기는 그 사진이 도는 동안(분석·축척)과
     앞 되돌리기·다시 하기·편집의 사진 상태를 받기 전(예전에는 화면이 편집 답을 기다리는 동안 받지 않았음). 줄에 무엇이 있으면 뒤에
     누른 것도 줄 뒤에 섭니다(사진마다 누른 차례대로). 다른 사진으로 옮겨도 버리지 않고 누른 사진에 보냅니다(옮기기 앞에 작업 끝이
     화면에 닿았으면 보냈을 것이므로, 닿는 때와 상관없이 같은 끝이 되게. 재수정 1차 func-3 뒤따름). 그 사진이 목록에서 빠지면(epoch 가
     바뀜) 버립니다. 보낼 때 되돌릴(다시 할) 것이 없으면 버립니다(그때 눌렀다면 단추가 잠겨 있었을 것과 같게). 판 번호는 보낼 때의 것입니다 */
  /* [재수정 3차 (ㄱ)] 사진마다 한 줄. 그 사진을 바꾸는 사용자 명령(축척·되돌리기·다시 하기·물체 빼기·되살리기·목록에서 빼기)을 지금 보내면
     안 되는지를 이 함수 하나가 정합니다(예전의 blockedCmd·scaleBusy·edits 와 화면의 historyBusy·전역 isBusy 갈래를 모음). 막는 것은
     명령 종류와 상관없이 같습니다.
     - 그 사진에 답을 기다리는 요청이 있음: 보낸 줄 명령의 답과 뒤따르는 사진 상태(line), 분석 요청과 그 뒤따르는 사진 정보·서버에서
       도는 작업의 물음·끊김으로 받았는지 모름(running). 도는 작업은 끝나면 판 번호가 오르는데 그 끝은 물음의 답으로만 압니다.
     - 그 사진의 작업 끝을 받았는데 판이 오른 사진 상태를 아직 받지 못함(ended).
     그래서 판 번호는 늘 보낼 때 받아들인 가장 새 사진 상태에서 읽고, 답이 늦게 닿아 옛 판으로 가는 일이 없습니다(R2-01·R2-03).
     다른 사진의 요청은 이 사진을 막지 않습니다(R2-04). 분석 요청(설정 바꾸기·[분석])은 이 줄에 들지 않습니다: 도는 동안 바꾼 설정은
     바로 보내고(R16) 판 번호가 어긋나면 한 번 다시 보내는 지금 규칙(R1~R18)이 답의 차례와 상관없이 같은 끝을 줍니다(DECISIONS).
     [재수정 4차 (나)] 분석 요청은 이 함수로 막지 않지만, 줄 명령의 답·사진 상태를 기다리거나 줄에 명령이 서 있으면 그 뒤에 섭니다
     (anaBlocked·queueAnalysis. 도는 분석·작업만 있을 때는 위처럼 바로 보냄).
     빼기(목록에서 빼기)만 하나 더 봅니다((ㄹ) 내보낼 사진 묶음은 [내보내기]를 누를 때 정함): 그 빼기를 누른 뒤에 누른 [내보내기]가 그
     사진을 내보내려 하면(걸어 둔 이어 내보내기) 또는 보낸 내보내기의 답을 받기 전이면 그 뒤에 보냅니다. [내보내기]를 누르기 전에 누른
     빼기(pre)는 내보내기가 기다립니다(holds) */
  function lineBusy(st, id, q) {
    const im = st.images[id];
    if ((st.line[id] || 0) > 0 || Boolean(im && im.ended) || running(st, id)) { return true; }
    if (q.ev.t === 'remove' && !q.pre) {
      const ea = st.exportAfter;
      return Boolean(ea && (!ea.ids || ea.ids.indexOf(id) >= 0)) || st.exporting > 0;
    }
    return false;
  }

  /** 줄에 그 사진의 명령이 있는지. forExport: 이어 내보내기가 기다릴 것만(그 [내보내기]를 누른 뒤에 누른 빼기는 내보내기 뒤로 미룬
      것이므로 셈하지 않음. 세면 서로 기다리게 됨) */
  function queuedFor(st, id, forExport) {
    return st.queue.some((q) => q.id === id && !q.after && !(forExport && q.ev.t === 'remove' && !q.pre));
  }

  /** [재수정 4차 (가)] 내보내기 울타리: [내보내기]를 누른 뒤(이어 내보내기를 걸었거나 요청을 보냄) 그 요청의 답(exported)을 받기 전.
      서버는 내보내기 요청이 닿을 때 내보낼 사진과 내용을 정하므로, 이 동안 누른 바꾸는 입력은 그 답을 받은 뒤로 미룹니다(누른 차례대로).
      그래서 [내보내기]는 답이 닿는 차례와 상관없이 누를 때까지 누른 것만 싣습니다(R3-01·R3-02. 예전에는 앞 답이 늦으면 누른 뒤의 명령이
      먼저 나가 내보낸 파일에 들어감). 화면은 이 동안 칸을 잠그지 않습니다(재수정 4차: 예전 P-03 의 거절은 누른 때가 POST 앞이냐 뒤냐에
      따라 거절·미룸으로 갈렸음. R3-05) */
  function fenced(st) { return Boolean(st.exportAfter) || st.exporting > 0; }

  /** 줄 명령(되돌리기·다시 하기·물체 빼기·축척)을 줄에 둘 때 적는 것: 누를 때 화면이 알던 판 번호(v0)와 그때까지 내 것으로 오른 판의
      수(m0). 보낼 때 판 번호 = v0 + (그 뒤 내 것으로 오른 수). 그 사이 다른 창이 올린 판은 싣지 않으므로 서버가 409 로 받지 않습니다
      (재수정 4차 R3-06: 누를 때 보지 못한 남의 변경을 되돌리지 않음. 앞 답이 먼저 닿아 바로 보냈을 때와 같은 끝) */
  const LINE_T = { scale: true, undo: true, redo: true, edit: true };
  function stamp(st, q) {
    const im = st.images[q.id];
    if (LINE_T[q.ev.t] && im && im.snap) { q.v0 = version(st, q.id); q.m0 = im.mine || 0; }
    if (q.ev.t === 'edit') { q.ana = anaKey(im); }
    return q;
  }

  /** 울타리 동안 누른 바꾸는 입력(설정 바꾸기·칸 비우기·[분석]·축척·되돌리기·다시 하기·물체 빼기·목록에서 빼기)을 줄 끝에
      '뒤(after)' 항목으로 둡니다. 처음 하나에 알림('내보내기를 보낸 뒤에 적용합니다') */
  function defer(st, ev, id, out, extra) {
    const im = st.images[id];
    if (!st.queue.some((q) => q.after)) { out.push({ c: 'note', what: 'toast', source: 'export-defer', id: id }); }
    // R15: 오류 글이 보일 때 누른 것은 누를 때 적습니다(풀 때 보내는 분석은 그 글만 지움. 누른 뒤에 뜬 글은 그 자리에서 보냈을 때처럼
    // 남음). 바로 보내는 설정 바꾸기·[분석]은 그때 보이던 글을 다 지우고, 숫자 칸은 위의 글만 지움(0.5초 타이머와 같음)
    if (im && (ev.t === 'change' || ev.t === 'analyze')) {
      if (im.err) { im.err.user = true; }
      if (ev.t === 'analyze' || !ev.wait) { for (const e of im.under) { e.user = true; } }
    }
    st.queue.push(stamp(st, Object.assign({ ev: clone(ev), id: id, epoch: im ? im.epoch : 0, after: true }, extra || {})));
  }

  /** 울타리가 내려감: 미뤄 둔 입력을 누른 차례대로 처리합니다. 설정 바꾸기는 사진마다 모아 두었다가 한 번에 보냅니다(사용자는 칸에서
      그 값들을 함께 보고 있었음). 다만 뒤의 입력이 그 앞에 보냈어야 할 것에 기대면 그 앞에서 보냅니다:
      - 줄 명령(축척·되돌리기·다시 하기·물체 빼기) 앞: 바로 보내는 칸(단추·Enter)까지 보내고, 그 뒤에 친 숫자(0.5초)는 명령 뒤에 보냄
        (그 자리에서 눌렀다면 숫자는 0.5초 뒤, 명령 뒤에 나갔을 것과 같게)
      - 목록에서 빼기 앞: 바로 보내는 칸까지만 보내고, 그 뒤에 친 숫자는 보내지 않음(R3-04: 빼기를 누를 때 기다리던 숫자. 거절되면 다시 기다림 D4)
      - [분석]: 그때까지 모은 칸을 다 실어 보냄
      - 칸을 지우는 입력([기본값 쓰기]·방법을 바꿔 수동 값이 빠짐·숫자 칸 비우기) 앞: 그 칸을 실어 보냈어야 했으면 먼저 보냄
      0.5초 숫자는 기다리지 않고 끝에 보냅니다(화면의 0.5초는 그 사이 지났음) */
  function release(st, out) {
    const later = st.queue.filter((q) => q.after);
    if (!later.length) { return; }
    st.queue = st.queue.filter((q) => !q.after);
    const pend = {};          // 사진 번호 → {sent: 바로 보낼 칸이 모임, byUser, wait: 숫자가 모임, late: 마지막 '바로' 뒤에 친 숫자 칸}
    const flush = (id, partial) => {
      const p = pend[id];
      const im = st.images[id];
      if (!p || !im || im.gone || !im.snap) { delete pend[id]; return; }
      if (partial) {
        if (p.sent) {
          const vals = clone(im.ov);
          for (const slot of p.late) { delete vals[slot]; }
          pushAnalysis(st, id, undefined, out, false, p.late.length ? vals : undefined);
          p.sent = false;
          p.byUser = false;
        }
        return;
      }
      if (p.sent || p.wait) { pushAnalysis(st, id, undefined, out, false); }   // 지울 오류 글은 누를 때 적어 둠(defer)
      delete pend[id];
    };
    for (const q of later) {
      delete q.after;
      const im = st.images[q.id];
      const t = q.ev.t;
      if (t === 'remove') {
        if (im && (im.gone || im.epoch !== q.epoch)) { delete pend[q.id]; continue; }
        const waited = Boolean(q.hadWait || (pend[q.id] && pend[q.id].wait));
        flush(q.id, true);
        delete pend[q.id];
        q.hadWait = waited;
        if (queuedFor(st, q.id) || lineBusy(st, q.id, q)) { st.queue.push(q); } else { sendRemove(st, q.id, out, waited); }
        continue;
      }
      if (!im || im.gone || im.epoch !== q.epoch || !im.snap) { delete pend[q.id]; continue; }   // 그 사진이 목록에서 빠짐: 버림
      if (!pend[q.id]) { pend[q.id] = { sent: false, byUser: false, wait: false, late: [] }; }
      let p = pend[q.id];
      if (t === 'change') {
        const c = q.ev.change || {};
        if (p.sent && (c.reset || (c.method !== undefined && !isManual(c.method) && im.ov.value))) {
          flush(q.id, false);
          p = pend[q.id] = { sent: false, byUser: false, wait: false, late: [] };
        }
        const how = applyChange(st, q.id, q.ev, out, true);
        if (how === 'sent') {
          p.sent = true; p.byUser = true; p.wait = false; p.late = [];
        } else if (how === 'wait') {
          p.wait = true;
          for (const key of Object.keys(c.settings || {})) { if (p.late.indexOf('s:' + key) < 0) { p.late.push('s:' + key); } }
          if (c.value !== undefined && p.late.indexOf('value') < 0) { p.late.push('value'); }
        } else if (how === 'manual') {
          p.wait = false;                                            // [수동 값]만 고름: 기다리던 숫자도 값을 기다림(그 자리에서와 같음)
        }
      } else if (t === 'clearSetting') {
        const slot = 's:' + q.ev.key;
        if (p.sent && im.ov[slot] && p.late.indexOf(slot) < 0) {
          flush(q.id, false);
          p = pend[q.id] = { sent: false, byUser: false, wait: false, late: [] };
        }
        delete im.ov[slot];
        p.late = p.late.filter((x) => x !== slot);
        if (!hasOverlay(im)) { p.wait = false; p.late = []; }
      } else if (t === 'analyze') {
        delete pend[q.id];
        pushAnalysis(st, q.id, q.ev.draft, out, false);
      } else {
        flush(q.id, true);                                           // 줄 명령: 그 앞에 바로 보냈을 칸을 먼저
        if (queuedFor(st, q.id) || lineBusy(st, q.id, q)) { st.queue.push(q); } else if (!nothingToDo(im, t)) { sendCmd(st, q.id, q.ev, out, true, 0, q); }
      }
    }
    for (const id of Object.keys(pend)) { flush(id, false); }
  }

  /** [재수정 4차 (나)] 분석 요청도 그 사진의 줄을 지킵니다: 보낸 줄 명령의 답·사진 상태를 기다리거나 줄에 명령이 서 있으면 그 뒤에 섭니다
      (R3-03: 예전에는 바로 나가, 줄에 선 되돌리기가 뒤에 누른 설정 분석을 되돌림). 도는 분석·작업만 있을 때는 지금처럼 바로 보냅니다(R16) */
  function anaBlocked(st, id) {
    return (st.line[id] || 0) > 0 || st.queue.some((q) => q.id === id && !q.after);
  }

  /** 줄에 분석 요청 하나를 세웁니다. 실을 칸은 요청한 때의 ov 를 떠 둡니다(뒤에 비운 칸도 그때 보냈을 것이므로 싣고, 뒤에 고르기만 한
      [수동 값] 등은 싣지 않음). 줄 끝이 이미 그 사진의 분석이면 하나로 합칩니다(서버도 기다리는 설정 위에 얹으므로 같은 끝) */
  function queueAnalysis(st, id, byUser, only) {
    const im = st.images[id];
    let tail = null;
    for (const q of st.queue) { if (q.id === id && !q.after) { tail = q; } }
    const vals = clone(only || im.ov);
    if (tail && tail.ev.t === 'ana') {
      tail.vals = Object.assign({}, tail.vals, vals);
      tail.away = tail.away || id !== st.current;
      tail.byUser = tail.byUser || Boolean(byUser);
    } else {
      st.queue.push({ ev: { t: 'ana' }, id: id, epoch: im.epoch, vals: vals, away: id !== st.current, byUser: Boolean(byUser) });
    }
    im.qana = true;
  }

  /** [재수정 3차 (ㄷ)] 되돌릴(다시 할) 것이 있는지는 보낼 때 그 사진의 받아들인 되돌리기 기록으로 봅니다(누를 때가 아님) */
  function nothingToDo(im, t) {
    if (t !== 'undo' && t !== 'redo') { return false; }
    const h = im && im.snap ? im.snap.history : null;
    return Boolean(h) && !h[t === 'undo' ? 'can_undo' : 'can_redo'];
  }

  /** [재수정 2차 R1-06] 물체 빼기·되살리기가 가리키는 분석: 물체 번호는 분석 결과마다 매기므로, 눌렀을 때와 보낼 때 이 값이 다르면
      (새 분석이 끝났거나 되돌리기가 다른 설정·축척의 분석으로 돌림) 그 번호는 다른 물체일 수 있습니다 */
  function anaKey(im) {
    const s = im && im.snap;
    if (!s) { return null; }
    const done = s.sync && s.sync.done ? s.sync.done.job_id : null;
    return JSON.stringify([Boolean(s.analyzed), s.settings || null, s.scale === undefined ? null : s.scale, done]);
  }

  /** 사용자 명령 하나: 지금 보낼 수 있으면 보내고, 막혀 있으면 줄에 둠 */
  function userCmd(st, ev, out) {
    if (!viewReady(st)) { return; }
    const im = st.images[st.current];
    if (fenced(st)) { defer(st, ev, st.current, out); return; }    // (가) 내보낸 뒤로
    const q = { ev: clone(ev), id: st.current, epoch: im.epoch };
    if (queuedFor(st, st.current) || lineBusy(st, st.current, q)) {
      st.queue.push(stamp(st, q));
      return;
    }
    if (nothingToDo(im, ev.t)) { return; }                          // (ㄷ) 되돌릴(다시 할) 것이 없음: 보내지 않음
    sendCmd(st, st.current, ev, out);
  }

  /** [재수정 3차] 목록에서 빼기 요청을 보냅니다. 0.5초 기다리던 숫자는 그만 기다립니다(빼기가 거절되면 다시 기다림. D4).
      줄에 두었다가 보낼 때도 보내는 때의 기다림을 봅니다(줄에 있는 동안 0.5초가 지나 보낸 숫자는 이어 내보내기가 기다림) */
  function sendRemove(st, id, out, waited) {
    const hadWait = st.wait === id || Boolean(waited);
    if (st.wait === id) { st.wait = null; }
    st.removing[id] = (st.removing[id] || 0) + 1;
    out.push({ c: 'http', kind: 'remove', id: id, ctx: { hadWait: hadWait } });
  }

  /** queued: 줄에 두었다가 보내는 명령(실행기가 그 답의 알림을 띄움). attempt: 판 번호 충돌로 다시 보낸 축척(R1-04, 한 번만) */
  function sendCmd(st, id, ev, out, queued, attempt, q) {
    const ctx = queued ? { queued: true } : {};
    st.line[id] = (st.line[id] || 0) + 1;                          // 답과 뒤따르는 사진 상태를 받을 때까지 이 사진의 줄을 막음
    // (라) 줄에 섰던 명령: 누를 때의 판 + 그 뒤 내 것으로 오른 수. 바로 보내는 명령: 지금 아는 가장 새 판
    const im0 = st.images[id];
    const base = q && typeof q.v0 === 'number' ? q.v0 + ((im0.mine || 0) - (q.m0 || 0)) : version(st, id);
    if (ev.t === 'scale') {
      st.mut[id] = (st.mut[id] || 0) + 1;
      // 축척 본문(method·dpi·points 등)은 맨 위에 펼쳐 싣습니다(서버의 build_scale). 낱말 하나(모형의 축척 표)는 scale 에 둡니다
      const given = typeof ev.scale === 'object' && ev.scale !== null ? ev.scale : { scale: ev.scale };
      const b = Object.assign({}, given, { base_version: base, client: st.me });
      const sy = st.images[id].snap.sync;
      if (sy && typeof sy.opened === 'number') { b.opened = sy.opened; }   // D5
      if (attempt) { ctx.attempt = attempt; }
      // 판 번호 충돌 때 다시 보낼지 가르는 값(R1-04): 보낸 축척, 실은 판 번호, 그때 알던 마지막 끝난 작업, 그 사진의 열기 차례
      ctx.scale = clone(ev.scale);
      ctx.base = b.base_version;
      ctx.done = sy && sy.done ? sy.done.job_id : null;
      ctx.epoch = st.images[id].epoch;
      out.push({ c: 'http', kind: 'scale', id: id, body: b, ctx: ctx });
      return;
    }
    // 물체 빼기·되살리기는 누를 때 정한 본문(뺄·되살릴 물체 번호)에 보낼 때의 판 번호를 싣습니다
    const b = Object.assign({}, ev.t === 'edit' ? clone(ev.body || {}) : {}, { base_version: base });
    out.push({ c: 'http', kind: ev.t, id: id, body: b, ctx: ctx });
  }

  /** 줄의 명령을 막던 것이 풀렸으면 보냅니다(사건마다 끝에 부름). 사진마다 누른 차례를 지키고, 막힌 사진의 명령은 다른 사진의
      명령을 막지 않습니다. 보는 사진의 명령은 그 사진을 다 읽은 뒤에, 보지 않는 사진의 명령은 그 사진 상태를 들고 있으면 보냅니다 */
  function drain(st, out) {
    const left = [];
    const stuck = [];
    const keep = [];
    for (const q of st.queue) {
      if (q.after) { keep.push(q); continue; }                       // 울타리 동안 누른 것: release 가 풂
      const im = st.images[q.id];
      const removing = q.ev.t === 'remove';
      // 그 사진이 목록에서 빠짐: 버림. 빼기는 규칙이 아직 보지 않은 사진(목록에만 있음)에도 걸 수 있습니다(그때 epoch 0)
      if (removing ? Boolean(im && (im.gone || im.epoch !== q.epoch)) : (!im || im.gone || im.epoch !== q.epoch)) {
        if (left.indexOf(q.id) < 0) { left.push(q.id); }
        continue;
      }
      const ready = removing || (Boolean(im.snap) && (q.id !== st.current || viewReady(st)));
      // 줄에 선 분석 요청은 보낸 줄 명령의 답·사진 상태만 기다립니다(도는 분석·작업은 기다리지 않음. R16)
      const busy = q.ev.t === 'ana' ? (st.line[q.id] || 0) > 0 : lineBusy(st, q.id, q);
      if (stuck.indexOf(q.id) >= 0 || !ready || busy) {
        stuck.push(q.id);
        keep.push(q);
        continue;
      }
      if (nothingToDo(im, q.ev.t)) {                                 // 이제 되돌릴(다시 할) 것이 없음: 버림
        if (left.indexOf(q.id) < 0) { left.push(q.id); }
        continue;
      }
      if (removing) {
        sendRemove(st, q.id, out, q.hadWait);
        stuck.push(q.id);
        continue;
      }
      if (q.ev.t === 'ana') {
        im.qana = false;
        sendAnalysis(st, q.id, 0, out, q.away, q.vals);
        stuck.push(q.id);
        continue;
      }
      if (q.ev.t === 'edit' && anaKey(im) !== q.ana) {
        // [재수정 2차 R1-06] 누른 뒤 그 사진의 분석이 바뀜(고른 물체 번호가 다른 물체일 수 있음): 보내지 않고 알립니다(말없이 버리지 않음)
        out.push({ c: 'note', what: 'toast', source: 'edit-stale', id: q.id });
        if (left.indexOf(q.id) < 0) { left.push(q.id); }
        continue;
      }
      sendCmd(st, q.id, q.ev, out, true, 0, q);
      // 보낸 뒤로 이 사진은 그 답의 사진 상태를 받을 때까지 막힙니다(lineBusy). 같은 사진의 다음 명령은 다음 사건에서 봅니다
      stuck.push(q.id);
    }
    st.queue = keep;
    for (const id of left) { if (!queuedFor(st, id, true)) { settle(st, id, out); } }   // 줄 때문에 기다리던 이어 내보내기
  }

  /** 줄 명령 하나의 답과 뒤따르는 사진 상태를 받음(또는 받지 못하고 끝남): 그 사진의 줄을 하나 풉니다 */
  function unline(st, id) {
    if ((st.line[id] || 0) > 0) { st.line[id] -= 1; }
  }

  function settle(st, id, out) {
    if (id && st.images[id]) { releaseRej(st, id, st.images[id], out); }   // 기다리던 숫자를 보내지 않고 그만뒀으면 미뤄 둔 거절을 띄움
    const ea = st.exportAfter;
    if (!ea || ea.id !== id || holds(st, id) || st.wait === id) { return; }
    st.exportAfter = null;
    startExport(st, null, out, ea.payload, ea.ids);
  }

  /** 바꾸는 요청이 받아들여진 뒤 사진 상태를 다시 받습니다. line: 축척(줄 명령)의 뒤따름이면 그 답에서 줄을 풂. 아니면 분석의 뒤따름 */
  function follow(st, id, out, line) {
    st.mut[id] = (st.mut[id] || 0) + 1;
    const ctx = { mut: true };
    if (line) { ctx.line = true; } else { st.fol[id] = (st.fol[id] || 0) + 1; ctx.fol = true; }
    out.push({ c: 'http', kind: 'info', id: id, ctx: ctx });
  }

  /** 분석 요청 하나를 보냅니다. 요청마다 새 번호를 매기고, 실어 보낸 칸을 적어 둡니다(D2). away: 판 충돌로 다시 보내는 요청이
      앞 요청의 '떠났음'을 이어받음(재수정 1차 func-6) */
  function sendAnalysis(st, id, attempt, out, away, vals) {
    st.seq += 1;
    const seq = st.seq;
    st.mut[id] = (st.mut[id] || 0) + 1;
    const im = st.images[id];
    // [재수정 4차 (나)] vals: 줄에 섰던 분석이 실을 칸(요청한 때 떠 둔 것). 지금 ov 에서 거기 없거나 값이 다른 칸은 그 뒤에 바꾸고 아직
    // 요청하지 않은 칸이므로 이 요청 뒤의 번호로 옮겨 둡니다(이 요청이 적용돼도 지워지지 않고 다음 요청이 실음).
    // 떠 둔 칸 가운데 그 사이 서버가 적용한 번호 이하의 것은 싣지 않습니다(앞 요청이 이미 적용함. 줄에 선 되돌리기가 그 분석을 되돌렸으면
    // 다시 싣지 않음: 그 요청이 줄에 서지 않고 그때 나갔다면 그 칸은 이미 ov 에서 빠져 싣지 않았을 것과 같게)
    if (vals) {
      const applied = appliedOf(st, im);
      vals = clone(vals);
      for (const slot of Object.keys(vals)) { if (vals[slot].seq <= applied) { delete vals[slot]; } }
      for (const slot of Object.keys(im.ov)) {
        if (!vals[slot] || vals[slot].v !== im.ov[slot].v) { st.seq += 1; im.ov[slot] = { v: im.ov[slot].v, seq: st.seq }; }
      }
    }
    const carry = vals || im.ov;
    im.flying.push(seq);
    im.lastSent = seq;
    im.sent.push({ seq: seq, vals: clone(carry), away: Boolean(away) || id !== st.current });
    // 오류·거절로 잃은 내 칸을 이 요청이 다 다시 실어 가면(분석 전 사진은 그 변경이 ov 에 남아 있음. 분석한 사진은 사용자가 그 칸에
    // 새 값을 쳤을 때) 그 글은 이 요청이 적용될 때 지웁니다(R9 의 covered. D3·D7: 글이 이 요청을 보내기 전에 닿든 뒤에 닿든 같게)
    eachErr(im, (e) => {
      if (!e.mine || e.need <= 0 || e.covered) { return; }
      const left = (e.lost || []).filter((slot) => !carry[slot]);
      if (!left.length) { e.covered = true; e.coverSeq = seq; e.coverLost = e.lost || []; }
      e.lost = left;
    });
    const b = body(st, id, vals ? clone(vals) : undefined);
    b.seq = seq;
    out.push({ c: 'http', kind: 'analyze', id: id, body: b, ctx: { seq: seq, attempt: attempt } });
  }

  /** byUser: 사용자가 그 사진에서 직접 일으킨 분석(단추·[분석]·내보내기)인지. 0.5초 타이머·사진 옮기기의 밀어 보내기는 아닙니다.
      오류 글은 사용자의 동작으로만 지웁니다(R15) */
  function startAnalysis(st, id, draft, out, byUser) {
    if (!id || id !== st.current || !viewReady(st)) { return; }
    pushAnalysis(st, id, draft, out, byUser);
  }

  /** startAnalysis 의 몸통. 지금 보는 사진인지는 부르는 쪽이 봅니다(D4: 빼기가 거절될 때 이미 다른 사진으로 옮겼으면 그 사진의
      숫자를 지금 보냄) */
  function pushAnalysis(st, id, draft, out, byUser, vals) {
    adoptDraft(st, id, draft);
    if (st.wait === id) { st.wait = null; }
    const im = st.images[id];
    out.push({ c: 'note', what: 'clear', source: 'export', id: id });
    // R15: 사용자가 일으킨 분석(가)은 글을 다 지웁니다. 0.5초 타이머·사진 옮기기가 밀어 보낸 분석은, 글이 보이던 때 사용자가 바꾼
    // 칸을 실었으면(나) 그때 보이던 글(user 표시)만 지웁니다. 밑에 남은 글이 있으면 다시 띄웁니다
    if (!byUser) { im.under = im.under.filter((e) => !e.user); }
    if (im.err && (byUser || im.err.user)) {
      im.err = null;
      if (byUser) { im.under = []; }
      out.push({ c: 'note', what: 'clear', source: 'analyze', id: id, byUser: true });
      if (im.under.length) {
        im.err = im.under.pop();
        out.push(Object.assign({}, im.err.note, { again: true }));
      }
    }
    if (anaBlocked(st, id)) { queueAnalysis(st, id, byUser, vals); return; }   // (나) 줄에 선 명령 뒤에
    sendAnalysis(st, id, 0, out, undefined, vals);
  }

  /** 내보내기를 막는 사진(R6): 분석한 사진(사진 정보의 status 'analyzed'. 다시 분석 필요 'stale' 은 지금처럼 뺌)에 받지 않은
      변경이 있고 도는 분석이 없음. ids 를 주면 그 사진만 봅니다(지금의 unsentImages(imageIds)) */
  function unsent(st, ids, forExport) {
    return Object.keys(st.images).filter((id) => {
      const im = st.images[id];
      if (im.gone || !im.snap || (ids && ids.indexOf(id) < 0)) { return false; }
      // [재수정 3차] 내보낼 때는 도는 중인 사진도, 마지막으로 보낸 요청 뒤에 바꾼 칸([수동 값]만 고르고 값을 기다리는 것 등)이 있으면
      // 셉니다. 도는 분석은 그 칸을 싣지 않으므로, 그 작업의 끝이 화면에 닿기 전에 누르든 뒤에 누르든 같게 막습니다
      const fresh = forExport && Object.keys(im.ov).some((slot) => im.ov[slot].seq > im.lastSent);
      return Boolean(im.snap.status === 'analyzed' && (!running(st, id) || fresh) && hasOverlay(im));
    });
  }

  /** [재수정 3차] 이어 내보내기가 지금 사진을 기다려야 하는지: 분석이 돌거나, 줄에 명령이 있거나(그 [내보내기]를 누른 뒤에 누른 빼기
      빼고), 줄 명령의 답과 사진 상태를 아직 받지 못했거나, 보낸 빼기의 답을 받지 못함(사진마다 한 줄) */
  function holds(st, id) {
    const im = st.images[id];
    return running(st, id) || queuedFor(st, id, true) || (st.line[id] || 0) > 0 || Boolean(im && im.ended) || (st.removing[id] || 0) > 0;
  }

  /** [재수정 2차 R1-02, 재수정 3차] 내보낼 사진(ids, 없으면 전부) 가운데 지금 사진 말고 기다릴 사진: 줄에 사용자 명령을 두었거나(그
      [내보내기]를 누르기 전에 누른 빼기 포함), 줄 명령의 답을 기다리거나, 보낸 빼기의 답을 기다리는 사진. 목록에서 빠진 사진의 명령은
      곧 버리므로 뺍니다. [재수정 4차] 이 화면이 건 분석이 도는 사진도 기다립니다(mineRunning). 다른 창이 건 분석만 도는 사진은 예전처럼
      기다리지 않습니다(서버가 빠진 사진으로 적음). 빼기의 답을 기다리는 것은 서버가
      빼기와 내보내기를 받는 차례에 따라 그 사진이 들고 빠지지 않게 하려는 것입니다((ㄹ): 누르기 전에 누른 빼기는 내보내기에서 뺌) */
  function queuedOther(st, ids) {
    const want = (id) => !ids || ids.indexOf(id) >= 0;
    for (const q of st.queue) {
      const im = st.images[q.id];
      if (!want(q.id) || q.after || (q.ev.t === 'remove' && !q.pre)) { continue; }
      if (q.ev.t === 'remove' ? Boolean(im && (im.gone || im.epoch !== q.epoch)) : (!im || im.gone || im.epoch !== q.epoch)) { continue; }
      return q.id;
    }
    for (const id of Object.keys(st.line)) {
      const im = st.images[id];
      if ((st.line[id] || 0) > 0 && im && !im.gone && want(id)) { return id; }
    }
    const removing = Object.keys(st.removing).find((id) => st.removing[id] > 0 && want(id));
    if (removing) { return removing; }
    // [재수정 4차 짝 시험] 이 화면이 건 분석이 도는 다른 사진도 기다립니다. 예전에는 그 사진의 줄 명령(축척 등)의 뒤따르는 사진 정보 답이
    // [내보내기]보다 늦게 닿으면 줄을 기다리다 그 분석까지 기다려 새 결과를 내보내고, 먼저 닿았으면 기다리지 않아 서버가 그 사진을
    // '분석 중이라 빠짐'으로 적었습니다(답 차례에 따라 내보낸 파일이 다름). 다른 창이 건 분석만 도는 사진은 예전처럼 기다리지 않습니다
    // (지금 사진은 holds 가 봅니다: 도는 분석은 누가 걸었든 기다림)
    return Object.keys(st.images).find((id) => id !== st.current && want(id) && mineRunning(st, id)) || null;
  }

  /** 이 화면이 건 분석이 그 사진에 도는 중인지: 보낸 분석 요청의 답을 기다림, 받아들여진 바꾸는 요청 뒤의 사진 정보 물음, 줄에 선 분석,
      답을 잃어 모름, 또는 서버의 기다리는 작업 줄에 이 화면 이름이 있음(sync.pending.by) */
  function mineRunning(st, id) {
    const im = st.images[id];
    if (!im || im.gone) { return false; }
    const p = pendingOf(im);
    return (st.mut[id] || 0) > 0 || im.flying.length > 0 || im.unsure || Boolean(im.qana)
      || Boolean(p && Array.isArray(p.by) && p.by.indexOf(st.me) >= 0);
  }

  /** payload: 내보내기 요청에 그대로 실을 것(규칙은 들여다보지 않음). ids: 내보내려는 사진들(없으면 전부) */
  function startExport(st, draft, out, payload, ids) {
    const cur = st.current;
    // 줄에 둔 명령도 보낸 뒤에 내보냄(func-3). 보는 사진이 아니어도, 내보낼 사진의 줄에 명령이 있으면 그 명령을 보내고 그 사진이
    // 조용해진 뒤에 냅니다(재수정 2차 R1-02: 그 명령을 누르기 전에 앞 답이 닿았으면 이미 보내졌을 것과 같게)
    const hold = cur && holds(st, cur) ? cur : queuedOther(st, ids || null);
    if (hold) {
      // sent: 누를 때까지 이 사진에 보낸 내 가장 새 분석 요청 번호(R8 의 이어 내보내기 참고)
      st.exportAfter = { id: hold, payload: payload, ids: ids || null, sent: st.images[hold].lastSent, other: hold !== cur };
      // [재수정 3차 (ㅂ)] 분석을 기다리면 '분석이 끝나면…', 축척·편집·되돌리기의 답만 기다리면 '앞서 누른 작업이 끝나면…'
      out.push({ c: 'note', what: 'toast', source: anaBusy(st, hold) ? 'export-after-running' : 'export-after-line', id: hold });
      return;
    }
    if (st.wait) {
      st.exportAfter = { id: cur, payload: payload, ids: ids || null, sent: 0 };
      startAnalysis(st, st.wait, draft, out, true);                 // 기다리던 숫자를 지금 보냄(flushDebounce)
      if (cur && st.images[cur]) { st.exportAfter.sent = st.images[cur].lastSent; }
      if (cur && holds(st, cur)) {
        out.push({ c: 'note', what: 'toast', source: 'export-after-analysis', id: cur });
        return;
      }
      st.exportAfter = null;
    }
    // [재수정 1차 func-7] 이 사진의 분석이 오류로 끝났거나 서버가 요청을 거절해 그 글이 보이는 채로 누르면, 처음 한 번은 내보내지 않고
    // 이어 내보내기가 그 오류로 그만둘 때와 같은 글을 띄웁니다('오류를 확인한 뒤 다시 내보내 주십시오'). 다시 누르면 보냅니다(서버가 정함).
    // 화면이 오류를 알기 전에 눌렀든(이어 내보내기가 그만둠) 안 뒤에 눌렀든 끝에 남는 글과 내보낸 것이 같게 하려는 것입니다. 사진을 옮겨
    // 화면의 오류 글이 지워졌어도(PLAN 24.9 의 10) 규칙의 오류 기록이 남아 있으면 같습니다(오류가 사진을 옮기기 전에 닿든 뒤에 닿든 같게)
    const im = cur ? st.images[cur] : null;
    if (im && !im.gone && im.err && !im.err.refused) {
      im.err.refused = true;
      out.push({ c: 'note', what: 'error', source: 'export-chain', id: cur, refused: true });
      return;
    }
    const left = unsent(st, ids || null, true);
    if (left.length) {
      out.push({ c: 'note', what: 'error', source: 'export-unsent', ids: left });
      return;
    }
    st.exporting += 1;                                               // 그 답(exported)을 받을 때까지 빼기를 미룸((ㄹ))
    out.push({ c: 'export', payload: payload });
  }

  /** 그 사진이 목록에서 빠짐(R14: 내가 뺐거나, 사진 정보 물음이 404, 목록에 없음) */
  function forget(st, id, out) {
    const im = st.images[id];
    if (st.reloadOnOnline === id) { st.reloadOnOnline = null; }   // 빠진 사진은 돌아와도 다시 읽지 않음(func-5)
    if (im) {
      if (im.err) { out.push({ c: 'note', what: 'clear', source: 'analyze', id: id, byUser: false, gone: true }); }
      const rev = im.rev;                                            // rev 는 남겨 둡니다(다시 열어도 옛 답을 버리게)
      const epoch = im.epoch + 1;
      // [D1] 떠 있던 작업 오류 글은 다시 열 때 다시 띄웁니다(빼기 전에 그 오류를 받았든, 다시 연 뒤에 받았든 끝에 같은 글이 남게. D7).
      // 받지 않은 변경은 사라졌으므로 잃은 칸·덮개는 비웁니다. 요청 거절 글은 넘기지 않습니다(빼기 전 요청의 답은 버리므로. R14)
      // 이미 잊은 사진을 또 잊을 때(빼기 답과 404 가 둘 다 옴)와 다시 열고 아직 상태를 받기 전에 또 뺄 때는 넘길 글을 그대로 둡니다
      const carry = (im.carry || []).concat(im.under.concat(im.err ? [im.err] : []).filter((e) => e.job)
        .map((e) => ({ job: e.job, rev: e.rev, mine: e.mine, covered: false, need: e.need, user: false, analyzed: e.analyzed, lost: [], note: e.note })));
      st.images[id] = blank();
      if (carry.length) { st.images[id].carry = carry; }
      st.images[id].rev = rev;
      st.images[id].epoch = epoch;
      st.images[id].gone = true;
      st.openGen += 1;
    }
    if (st.wait === id) { st.wait = null; }
    const ea = st.exportAfter;
    if (id === st.current) { st.loadSeq += 1; st.current = null; st.view = null; st.loading = null; st.fresh = false; st.loaded = false; }
    if (ea && ea.id === id) {
      // [재수정 2차 R1-02] 줄에 명령을 둔 다른 사진을 기다리던 내보내기: 그 사진이 빠졌으면 기다릴 것이 없으므로 다시 봅니다(거두지 않음).
      // [재수정 3차 (ㄹ)] 지금 사진을 기다리던 내보내기도 같습니다(누르기 전에 보낸 빼기의 답, 다른 창이 뺌): 남은 사진으로 다시 봅니다.
      // 빼기 답이 누르기 전에 닿았으면 남은 사진을 내보냈을 것과 끝이 같게. 누른 뒤의 내 빼기는 내보내기 뒤로 미루므로 여기 오지 않습니다
      st.exportAfter = null;
      startExport(st, null, out, ea.payload, ea.ids);
    }
  }

  /** 분석 요청 거절의 오류 글을 띄웁니다(R10, F9: 사진의 오류 글로 적어 다음 사용자 분석이 지우게) */
  function showReject(st, id, im, r, out) {
    // lost: 거절된 요청이 실었는데 지금 ov 에 같은 값으로 남지 않은 칸(되돌려 잃은 칸). 서버가 이미 적용한 번호까지의 칸은 잃은 것이
    // 아닙니다(앞 요청이 적용함. D7: 그 적용이 화면에 이 거절보다 먼저 닿든 뒤에 닿든 같게)
    const applied = im.snap && im.snap.sync ? (im.snap.sync.applied[st.me] || 0) : 0;
    const lost = Object.keys(r.vals || {}).filter((slot) => r.vals[slot].seq > applied && (!im.ov[slot] || im.ov[slot].v !== r.vals[slot].v));
    im.rjx = Math.max(im.rjx, r.seq);
    if (r.away || id !== st.current) {
      // 그 요청을 보낸 뒤 사용자가 이 사진을 떠났으면(떠나 있거나 돌아와 있음) 거절 글을 띄우지 않습니다. 떠나기 전에 닿아 뜬 거절 글은
      // 사진을 옮길 때 지워지므로(PLAN 24.9 의 10), 답이 언제 닿든 끝에 남는 글이 같게 맞춥니다. 다른 사진을 보는 동안 이 사진의 거절 글도
      // 띄우지 않습니다. 칸은 부른 쪽이 이미 되돌렸고 걸어 둔 이어 내보내기는 글과 함께 그만둡니다(재수정 1차 func-6)
      dropExportAfter(st, id, true, out);
      return;
    }
    pushErr(im, { job: null, rev: im.rev, mine: true, covered: false, need: r.seq, user: false, analyzed: r.analyzed, request: true, lost: lost },
      { c: 'note', what: 'error', source: 'analyze-request', id: id, status: r.status, error: r.error }, out);
    if (st.exportAfter && st.exportAfter.id === id && !st.exportAfter.other) { im.err.refused = true; }   // 이 거절로 [내보내기]를 막았음(func-7)
    dropExportAfter(st, id, true, out);
  }

  /** [D3] 미뤄 둔 거절: 더 새 요청이 202 를 받았거나 더 새 거절의 글이 떴으면 말없이 버리고, 더 새 요청이 하나도 남지 않았으면
      (끊김) 지금 글을 띄웁니다. 그래서 거절 답이 더 새 요청의 답보다 먼저 오든 나중에 오든 끝에 남는 글과 이어 내보내기가 같습니다 */
  function releaseRej(st, id, im, out) {
    if (!im || im.gone || !im.rej) { return; }
    const r = im.rej;
    if (im.ok > r.seq || im.rjx > r.seq) { im.rej = null; return; }
    if (im.flying.some((s) => s > r.seq) || st.wait === id) { return; }
    im.rej = null;
    // 기다리던 숫자를 보내지 않고 그만뒀으면 그 칸들을 실어 갈 더 새 요청이 없습니다: 거절 답이 그때 닿은 것처럼 되돌립니다(D7)
    if (im.snap && im.snap.analyzed && !covers(im, r.seq)) {
      revert(im, Math.max(im.ok, 0, ...im.flying.filter((s) => s < r.seq)), r.seq, appliedOf(st, im));
    }
    showReject(st, id, im, r, out);
  }

  /** 설정 바꾸기 하나를 그 사진의 ov 에 얹고 보낼지 정합니다(on.change 의 몸통). replay: 내보내기 울타리 동안 미뤄 둔 것을 풂(release).
      그때는 보내지 않고 0.5초도 걸지 않으며, 돌려주는 값으로 release 가 모아 보냅니다.
      돌려주는 값: 'none'(분석 전이라 기억만)·'manual'([수동 값]만 골라 값을 기다림)·'wait'(숫자 칸)·'sent'(바로 보냄) */
  function applyChange(st, id, ev, out, replay) {
    const im = img(st, id);
    const c = ev.change;
    st.seq += 1;
    if (im.err && !replay) { im.err.user = true; }                   // 오류 글이 뜬 뒤의 사용자 변경(미뤄 둔 것은 누를 때 적음: defer)
    putChange(st, im.ov, c, st.seq);
    // 분석 전: 기억만 하고 [분석]을 누를 때 보냄(도는 중이거나 줄에 분석 요청이 서 있으면 바로 보냄. R16)
    if (!im.snap.analyzed && !running(st, id) && !im.qana) { return 'none'; }
    if (noManualValue(st, id)) {
      const pickedOnly = c.method !== undefined && isManual(c.method) && !c.settings && !c.reset && c.value === undefined;
      if (!pickedOnly) { adoptDraft(st, id, ev.draft); }
      if (noManualValue(st, id)) {
        if (st.wait === id) { st.wait = null; }
        if (!replay) { settle(st, id, out); }
        return 'manual';                                             // [수동 값]만 골랐을 때는 값을 기다림
      }
    }
    if (ev.wait) {
      if (!replay) { st.wait = id; }                                 // 숫자 칸: 0.5초 기다렸다가 보냄
      return 'wait';
    }
    if (!replay) { startAnalysis(st, id, ev.draft, out, true); }   // 풀 때(release)는 모아서 보냄
    return 'sent';
  }

  const on = {
    /** 설정을 바꿈. ev: {change: {method, value, settings, reset}, wait, draft}. 내보내기 울타리 동안이면 내보낸 뒤로 미룸(재수정 4차 (가)) */
    change(st, ev, out) {
      const id = st.current;
      if (!viewReady(st)) { return; }
      if (fenced(st)) { defer(st, ev, id, out); return; }
      applyChange(st, id, ev, out, false);
    },

    /** 숫자 칸을 비움: 그 칸의 변경을 ov 에서만 지웁니다(서버 값으로 되돌리는 요청은 보내지 않음. 지금의 dropPendingSetting) */
    clearSetting(st, ev, out) {
      const id = st.current;
      const im = id ? st.images[id] : null;
      if (!im || !viewReady(st)) { return; }
      if (fenced(st)) { defer(st, ev, id, out); return; }            // 앞에 미뤄 둔 그 칸의 값도 화면에서 지움(viewOv)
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

    analyze(st, ev, out) {
      if (fenced(st) && st.current && viewReady(st)) { defer(st, ev, st.current, out); return; }
      startAnalysis(st, st.current, ev.draft, out, true);
    },

    scale(st, ev, out) { userCmd(st, ev, out); },                  // 앞 축척 요청의 답을 기다리는 동안이면 줄에 둠(func-3)

    /** 사진을 고름(R17). ev.force: 지금 보는 사진이어도 다시 읽음(깨진 타일). ev.reload: 파일도 새로 읽음([다시 읽기]).
        ev.resume: 화면을 처음 열 때 서버가 이미 읽어 둔 사진을 읽기 요청 없이 되살림 */
    select(st, ev, out) {
      const id = ev.id;
      if (ev.resume) {
        if (st.current) { return; }
        st.loadSeq += 1; st.view = null; st.current = id; st.loading = null; st.fresh = false; st.loaded = false;
        if (!st.images[id] || st.images[id].gone) { img(st, id).gone = false; st.openGen += 1; }
        out.push({ c: 'http', kind: 'info', id: id, ctx: { view: st.loadSeq } });
        return;
      }
      if (id === st.current && viewReady(st) && !ev.force && !ev.reload) { return; }
      st.reloadOnOnline = null;                                       // 사용자가 고른 사진이 이깁니다(재수정 1차 func-5)
      if (st.wait) { startAnalysis(st, st.wait, ev.draft, out, false); }    // 기다리던 숫자는 사진을 바꾸기 전에 보냄
      reload(st, id, out, Boolean(ev.reload));
    },

    /** [내보내기]·Ctrl+S. [재수정 4차] 앞 [내보내기]가 이어 내보내기를 기다리거나 그 요청의 답을 기다리는 동안(울타리) 다시 누른 것은
        받지 않고 알립니다('export-again'). 재수정 3차에는 새로 누른 것이 걸어 둔 이어 내보내기를 대신했는데, 그러면 두 번 누른 끝이
        앞 내보내기가 누름 앞에 나갔는지(사진 정보 답이 닿은 때)에 따라 내보내기 한 번·두 번으로 갈렸습니다. 받지 않는다는 글이 보이므로
        사용자는 앞 내보내기가 끝난 뒤 다시 누를 수 있습니다(화면은 내보내기 작업이 끝날 때까지 같은 글로 받지 않음. app.js startExport) */
    export(st, ev, out) {
      if (fenced(st)) {
        out.push({ c: 'note', what: 'toast', source: 'export-again', id: st.current });
        return;
      }
      // (ㄹ) 누르기 전에 누른(줄에 선) 빼기는 이 내보내기가 기다립니다(그 사진은 내보내지 않음). 누른 뒤의 빼기는 내보내기 뒤로 미룹니다
      for (const q of st.queue) { if (q.ev.t === 'remove') { q.pre = true; } }
      startExport(st, ev.draft, out, ev.payload, ev.ids || null);
    },

    /** 사용자가 이 사진의 분석 오류 글을 [닫기]로 닫음. ev: {id}. 그 오류를 확인했으므로 다음 [내보내기]를 그 오류로 막지
        않습니다(재수정 1차 func-7: 막는 것은 오류를 확인하라는 뜻이므로, 닫은 뒤에 한 번 더 누르게 하지 않음) */
    seen(st, ev, out) {
      const im = st.images[ev.id];
      if (im && !im.gone && im.err) { im.err.refused = true; }
    },

    /** 규칙 밖에서 받은 사진 상태 한 장(규칙의 요청이 아닌 것의 409 state 등)을 같은 판정에 넣습니다 */
    snap(st, ev, out) {
      if (adopt(st, ev.snap, out)) { settle(st, ev.snap.id, out); }
    },

    /** 목록에서 빼기(R14). [재수정 3차] 그 사진의 줄(보낸 명령의 답을 기다리거나 줄에 명령이 있음)에 서고, 걸어 둔 이어 내보내기가 그
        사진을 내보내려 하거나 보낸 내보내기의 답을 받기 전이면 내보내기 뒤로 미룹니다(내보낼 사진 묶음은 누를 때 정함. 화면은 그동안
        목록에 '빼는 중'을 보임). 보낼 때 0.5초 기다리던 숫자는 그만 기다립니다. 빼기가 거절되면 다시 기다립니다(D4) */
    remove(st, ev, out) {
      const id = ev.id;
      const im = st.images[id];
      if (im && im.gone) { return; }
      // 이미 빼는 중(보낸 빼기의 답을 기다리거나 줄에 둠)이면 또 보내지 않습니다(둘째 빼기가 404 로 거절되어 글이 남지 않게. 앞 답이
      // 먼저 닿았으면 그 사진이 목록에 없어 누를 수 없었을 것과 같게)
      if ((st.removing[id] || 0) > 0 || st.queue.some((q) => q.id === id && q.ev.t === 'remove')) { return; }
      // [재수정 4차 R3-04] 0.5초 기다리던 숫자는 누를 때 그만 기다립니다(줄에 두든 미루든 보내든 같게). 빼기가 거절되면 다시 기다림(D4)
      const hadWait = st.wait === id;
      if (hadWait) { st.wait = null; }
      if (fenced(st)) { defer(st, { t: 'remove', id: id }, id, out, { hadWait: hadWait }); return; }   // (가) 내보낸 뒤로
      const q = { ev: { t: 'remove', id: id }, id: id, epoch: im ? im.epoch : 0, hadWait: hadWait };
      if (queuedFor(st, id) || lineBusy(st, id, q)) {
        st.queue.push(q);
        return;
      }
      sendRemove(st, id, out, hadWait);
    },

    /** [재수정 3차 (ㄹ)] 내보내기 요청의 답을 받음(받아들여졌든 거절됐든 끊겼든): 미뤄 둔 빼기를 보냅니다 */
    exported(st, ev, out) {
      if (st.exporting > 0) { st.exporting -= 1; }
    },

    undo(st, ev, out) { userCmd(st, { t: 'undo' }, out); },        // 도는 중이면 줄에 둠(func-3)

    redo(st, ev, out) { userCmd(st, { t: 'redo' }, out); },

    /** 내 창의 물체 편집(빼기·되살리기). ev.body: 편집 본문(뺄·되살릴 물체). 판 번호는 규칙이 보낼 때 채웁니다.
        [재수정 3차 (ㄱ)(ㅁ)] 다른 줄 명령과 같이, 그 사진에 답을 기다리는 요청(분석·축척·앞 편집·되돌리기·다시 하기)이 있으면 줄에 두었다가
        그 뒤에 보냅니다(예전에는 분석·축척이 도는 동안 받지 않아, 그 분석이 거절·오류로 끝난 답이 누름 앞에 닿았는지에 따라 빠진 물체가
        달랐음). 보낼 때 그 사진의 분석이 누를 때와 다르면 고른 번호가 다른 물체일 수 있으므로 보내지 않고 알립니다(drain 의 edit-stale).
        화면은 분석이 바뀌면 고른 물체를 비우므로, 바뀐 답이 누름 앞에 닿으면 빼기가 아무것도 하지 않아 끝이 같습니다 */
    edit(st, ev, out) {
      if (!viewReady(st)) { return; }
      userCmd(st, { t: 'edit', body: clone(ev.body || {}) }, out);
    },

    /** 목록 답(R13): 사진마다의 rev 가 화면이 아는 것보다 새 것이면 그 사진 상태를 다시 받습니다 */
    tick(st, ev, out) {
      if (ev.tag !== undefined && ev.tag !== st.openGen) { out.push({ c: 'relist' }); return; }
      if (ev.rev !== undefined) {
        if (ev.rev < st.listRev) { return; }
        st.listRev = ev.rev;
      }
      out.push({ c: 'list', rev: ev.rev });
      for (const id of Object.keys(st.images)) {
        const im = st.images[id];
        if (im.gone || im.rev === 0 || (st.fly[id] || 0) > 0) { continue; }
        if (ev.revs[id] === undefined) {                             // 목록에 없음: 다른 창이 뺌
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

    /** 끊긴 연결이 돌아옴(R13) */
    online(st, ev, out) {
      const again = st.reloadOnOnline;                               // 끊김에 답을 잃은 읽기(재수정 1차 func-5)
      st.reloadOnOnline = null;
      if (again && !st.current && !st.loading && st.images[again] && !st.images[again].gone) { reload(st, again, out, false); }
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

    /** 묻던 작업이 끝남(done·error·superseded·404 어느 것이든. R7): 그 사진 상태를 다시 받습니다 */
    jobEnd(st, ev, out) {
      const im = st.images[ev.id];
      if (!im || im.gone) { return; }
      if (im.poll === ev.job) { im.poll = null; }
      const p = pendingOf(im);
      if (p && p.job_id === ev.job) {
        im.ended = ev.job;                                           // 판이 오른 사진 상태를 받을 때까지 이 사진의 줄을 막음(재수정 3차)
        out.push({ c: 'http', kind: 'info', id: ev.id, ctx: { ended: true } });
      }
    },

    /** 요청의 답. ev: {req: 보낸 명령(ctx 를 그대로 돌려줌), res: {http: 상태 번호, …본문}} (http 0 은 연결 끊김) */
    reply(st, ev, out) {
      const req = ev.req;
      const res = ev.res || { http: 0 };
      const http = res.http || 0;
      const ok2 = http >= 200 && http < 300;
      const ctx = req.ctx || {};
      const id = req.id;
      let im = st.images[id];
      st.fly[id] = (st.fly[id] || 0) - 1;
      if (im && req.kind !== 'load' && req.kind !== 'remove' && ctx.epoch !== undefined && ctx.epoch !== im.epoch) {
        // 목록에서 빼기 전에 보낸 요청의 답: 버립니다(R14, 셈만 맞춤). 그 요청이 다시 연 뒤에 서버에 닿아 무엇인가 바꿨을 수
        // 있으므로, 지금 열려 있으면 사진 상태를 다시 받습니다
        if (req.kind === 'info' && ctx.mut) { st.mut[id] -= 1; }
        if (req.kind === 'info' && ctx.fol && (st.fol[id] || 0) > 0) { st.fol[id] -= 1; }
        if (req.kind === 'analyze') { st.mut[id] -= 1; }
        if (req.kind === 'scale') { st.mut[id] -= 1; }
        if ((req.kind === 'info' && ctx.line) || ['undo', 'redo', 'edit', 'scale'].indexOf(req.kind) >= 0) { unline(st, id); }
        if (!im.gone && im.rev > 0 && ok2 && ['analyze', 'scale', 'undo', 'redo', 'edit'].indexOf(req.kind) >= 0) {
          out.push({ c: 'http', kind: 'info', id: id, ctx: { sure: true } });
        }
        settle(st, id, out);
        return;
      }
      if (im && !im.gone && typeof res.version === 'number' && ok2 && !res.sync) {
        im.hint = Math.max(im.hint || 0, res.version);              // 바꾸는 요청의 답에 든 판 번호
      }
      if (req.kind === 'info') {
        if (ctx.mut) { st.mut[id] -= 1; }
        if (ctx.fol && (st.fol[id] || 0) > 0) { st.fol[id] -= 1; }
        if (ctx.line) { unline(st, id); }                            // 축척·되돌리기·다시 하기·편집 뒤의 사진 상태(func-3, 재수정 3차)
        if (ctx.ended && http !== 200 && im && im.ended) { delete im.ended; }   // 끝난 작업의 사진 상태를 받지 못함: 줄을 막아 두지 않음
        if (http === 200) {
          // 이 물음을 보낼 때 이 사진을 보고 있었고 읽기가 끝나 있었으며 그 뒤 다시 고르지 않았을 때만 loaded 를 믿습니다(R17)
          const trusted = id === st.current && !st.loading && ctx.ld !== undefined && ctx.ld === st.loadSeq;
          let shownNow = false;
          if (trusted && st.loaded !== (res.loaded !== false)) {
            st.loaded = res.loaded !== false;
            shownNow = true;
          }
          const took = adopt(st, res, out, ctx.ask);
          if (shownNow && !(took && out.some((c) => c.c === 'view' && c.id === id)) && im && !im.gone && im.snap) {
            // [재수정 3차 (ㄴ)] 규칙이 믿는 '서버가 이 사진을 메모리에 둠'이 바뀜(그 장이 rev 로 버려졌어도): 화면이 보이는 사진 정보의 필드를
            // 직접 고치지 않게, 규칙이 든 가장 새 장(사본)에 그 값을 실어 보입니다
            out.push({ c: 'view', id: id, snap: clone(im.snap), loaded: st.loaded, ana: anaKey(im) });
          }
          if (trusted && !st.loaded) {
            // 서버가 이 사진을 메모리에 두고 있지 않음(다른 창이 다른 사진을 읽음): 기다리던 숫자를 먼저 보내고 다시 읽습니다
            if (st.wait && viewReady(st)) { startAnalysis(st, st.wait, undefined, out, false); }
            reload(st, id, out, false);
          }
          // 모르게 된 뒤에 물은 답만 unsure 를 풉니다(R13). 그때까지 서버가 받지 않은 것으로 나온, 답을 잃은 요청은 받아들여지지 않은
          // 것으로 보고 덮개를 다시 봅니다
          if (im && ctx.ug === im.ug) {
            im.unsure = false;
            if (im.maybe.length) { im.maybe = []; recheckCover(im, out); }
          }
        } else if (http === 404) {
          if (im && !im.gone) { out.push({ c: 'note', what: 'gone', id: id }); forget(st, id, out); }
        } else if (ctx.mut && im && !im.gone) {
          markUnsure(im);                                            // 바꾸는 요청 뒤의 사진 상태를 받지 못함
        }
        if (ctx.view !== undefined && ctx.view === st.loadSeq && id === st.current && http === 200) { st.fresh = true; }
        settle(st, id, out);
      } else if (req.kind === 'analyze') {
        st.mut[id] -= 1;
        const seq = ctx.seq;
        if (im) { im.flying = im.flying.filter((s) => s !== seq); }
        if (http === 202) {
          if (im && !im.gone) { im.ok = Math.max(im.ok, seq); }
          follow(st, id, out, false);                                // 받아들여짐: 사진 상태를 받아 거기서 판정
        } else {
          const entry = im ? im.sent.find((e) => e.seq === seq) : null;
          if (im) { im.sent = im.sent.filter((e) => e.seq !== seq); }   // 이 요청은 받아들여지지 않았음(D2)
          // 이 요청으로 덮었던 글은 덮개를 잃습니다(그 칸들을 다시 잃은 것으로 둠)
          if (im) {
            eachErr(im, (e) => {
              // 덮은 요청이 받아들여지지 않음: 덮기 전에 잃은 칸으로 되돌림(판 충돌로 다시 보내면 그 요청이 다시 덮음)
              if (e.covered && e.coverSeq === seq) { e.covered = false; e.lost = e.coverLost || []; delete e.coverSeq; delete e.coverLost; }
            });
          }
          if (http === 409 && res.state) { adoptConflict(st, res.state, out, ctx.ask); }
          im = st.images[id];
          const known = im && !im.gone ? im.snap : null;
          const acked = known ? (known.sync.seen[st.me] || 0) : 0;
          const code = res.error ? res.error.code : null;
          if (http === 409 && res.state && (code === 'stale_request' || (known && acked > seq))) {
            // 이 화면의 더 새 요청을 서버가 이미 받았거나(그 요청이 다 실어 감) 다른 열기의 사진에 보낸 요청(D5): 할 일이 없습니다
          } else if (http === 409 && code === 'version_conflict' && ctx.attempt === 0 && res.state && known) {
            // 판 번호 충돌: 요청 사슬마다 한 번만 다시 보냅니다. 그 사진의 줄에 명령이 서 있으면 그 요청이 실었던 칸만 다시 싣습니다
            // (그 뒤에 바꾼 칸은 줄에 선 명령 뒤의 분석이 실음. 재수정 4차 (나))
            const lined = st.queue.some((q) => q.id === id && !q.after);
            sendAnalysis(st, id, 1, out, Boolean(entry && entry.away), lined && entry ? entry.vals : undefined);
          } else {
            // 받아들여지지 않음(또는 연결 끊김): 이 요청만 실었던 칸을 되돌립니다(분석한 사진일 때). 더 새 내 분석 요청이 가는
            // 중이거나 202 를 받았으면 되돌리지 않습니다(그 요청이 다시 실어 감. F13)
            // 0.5초 뒤에 보낼 숫자가 기다리는 중이면 그 요청이 지금 ov 를 다 실어 갑니다(더 새 요청으로 칩니다. D3·D7: 거절 답이
            // 타이머보다 먼저 오든 뒤에 오든 같게)
            const newer = Boolean(im) && (covers(im, seq) || st.wait === id);
            if (im && im.snap && im.snap.analyzed && !newer) {
              const lo = Math.max(im.ok, 0, ...im.flying.filter((s) => s < seq));
              revert(im, lo, seq, appliedOf(st, im));
            }
            if (http === 0) {
              // 답을 잃은 요청은 서버가 받았을 수 있습니다: 다시 받은 사진 상태로 알 때까지 '더 새 요청'으로 셉니다(covers. D7: 덮은 요청의
              // 답을 잃었을 때 그 요청이 적용된 것을 보기 전에 덮개를 거두지 않게)
              if (im && !im.gone) { markUnsure(im); im.maybe.push(seq); }
              out.push({ c: 'note', what: 'error', source: 'analyze-request', id: id, status: 0, error: res.error || null });
              // 걸어 둔 이어 내보내기는 거두지 않습니다: 모르는 동안(unsure)은 도는 중이므로, 연결이 돌아와 다시 받은 사진 상태가
              // 정해 줍니다(settle). 답을 [내보내기]보다 먼저 잃었을 때와 같은 길입니다(재수정 1차 func-2)
            } else if (im && !im.gone) {
              const r = { seq: seq, status: http, error: res.error || null, analyzed: Boolean(im.snap && im.snap.analyzed),
                vals: entry ? entry.vals : {}, away: Boolean(entry && entry.away) };
              if (newer) {
                if (!im.rej || im.rej.seq < seq) { im.rej = r; }       // D3: 더 새 요청의 결과를 보고 정함
              } else if (im.rjx < seq) {
                showReject(st, id, im, r, out);
              }                                                      // 더 새 요청의 거절 글이 이미 떴으면 띄우지 않음(D3)
            }
            if (http === 409 && !res.state) { out.push({ c: 'http', kind: 'info', id: id, ctx: {} }); }
          }
        }
        releaseRej(st, id, st.images[id], out);
        recheckCover(st.images[id], out);
        settle(st, id, out);
      } else if (req.kind === 'scale') {
        st.mut[id] -= 1;
        if (http === 200) {
          mineUp(im, req, res);
          follow(st, id, out, true);                                 // 줄은 뒤따르는 사진 상태를 받을 때 풂
        } else {
          unline(st, id);
          if (http === 409 && res.state) { adoptConflict(st, res.state, out, ctx.ask); }
          im = st.images[id];
          const now = res.state;
          const done = now && now.sync && now.sync.done ? now.sync.done : null;
          const ended = done ? done.job_id : null;
          // 그 작업을 이 화면만 넣었는지(다른 창이 넣었거나 함께 실은 작업이면 다른 창이 바꾼 것이 섞임)
          const onlyMine = Boolean(done) && Array.isArray(done.by) && done.by.length > 0 && done.by.every((c) => c === st.me);
          if (http === 409 && res.error && res.error.code === 'version_conflict' && !ctx.attempt && now && ctx.scale !== undefined
              && now.version === ctx.base + 1 && ended !== null && ended !== ctx.done && onlyMine
              && im && !im.gone && im.snap && im.epoch === ctx.epoch) {
            // [재수정 2차 R1-04] 보낸 뒤 서버에서 바뀐 것이 이 화면이 넣은 작업 하나가 끝난 것뿐임(판 번호가 하나 오르고, 새로 끝난 작업을
            // 이 화면만 넣음): 앞 축척 작업이 끝났는데 그 사진 상태가 아직 닿지 않은 채 친 경우 등. 그 사진 상태를 받고 친 차례와 끝이 같게,
            // 받은 판 번호로 한 번만 다시 보냅니다. 다른 창의 편집·분석처럼 그 밖의 것이 바뀌었으면 예전 그대로 '사진 상태가 바뀌어…' 글을
            // 띄웁니다(두 창의 서버 차례가 다른 것은 순서 문제가 아님)
            sendCmd(st, id, { t: 'scale', scale: ctx.scale }, out, false, 1);
            settle(st, id, out);
            return;
          }
          if (!(http === 409 && res.error && res.error.code === 'stale_request')) {   // D5: 다른 열기의 사진에 보낸 축척은 조용히
            if (http === 0 && im && !im.gone) { markUnsure(im); }
            out.push({ c: 'note', what: 'error', source: 'scale', id: id, status: http, error: res.error || null });
            // 거절(409·400 등)이면 축척이 바뀌지 않았으니 이어서 내보내지 않습니다. 답을 잃었으면(http 0) 걸어 둔 채 다시 받은
            // 사진 상태를 기다립니다(분석 갈래와 같음. 재수정 1차 func-2)
            if (http !== 0) { dropExportAfter(st, id, true, out); }
          }
        }
        settle(st, id, out);
      } else if (req.kind === 'load') {
        if (ctx.loadSeq !== st.loadSeq) {
          // 그사이 다른 사진을 골랐음. [D1] 다시 연 사진의 상태를 아직 한 번도 받지 못했으면 지금 받아 둡니다(빼기 전에 보낸
          // 분석의 오류가 그 사진을 다시 고를 때까지 미뤄지지 않고, 받는 차례와 상관없이 한 번 알려지게)
          if (http === 200 && res.state !== 'error' && im && !im.gone && im.snap === null && im.rev > 0) {
            out.push({ c: 'http', kind: 'info', id: id, ctx: {} });
          }
          return;
        }
        st.loading = null;
        // 답을 잃었으면(http 0) 서버가 읽었는지 모릅니다: 연결이 돌아올 때 그 사진을 다시 읽습니다(그사이 다른 사진을 고르면 버림.
        // 답이 끊기기 전에 닿은 차례와 끝이 같게. 재수정 1차 func-5)
        if (http === 0) { st.reloadOnOnline = id; }
        if (http !== 200 || res.state === 'error') { st.current = null; st.view = null; return; }   // 읽기 실패(D8): 글은 실행기가 띄움
        out.push({ c: 'http', kind: 'info', id: id, ctx: { view: st.loadSeq } });
      } else if (req.kind === 'remove') {
        if ((st.removing[id] || 0) > 0) { st.removing[id] -= 1; }
        if (http !== 200) {
          out.push({ c: 'note', what: 'error', source: 'remove', id: id, status: http, error: res.error || null });
          // [D4] 빼기 때문에 그만 기다린 숫자가 아직 보내지지 않았으면 다시 기다립니다(실행기가 0.5초를 새로 잼)
          if (ctx.hadWait && !st.wait && id === st.current && viewReady(st) && im && !im.gone
              && Object.keys(im.ov).some((s) => im.ov[s].seq > im.lastSent)) {
            st.wait = id;
          }
          // [D4] 빼기 답이 오기 전에 다른 사진으로 옮겼으면, 사진을 옮길 때 기다리던 숫자를 먼저 보내는 것(R16)과 같게 지금 보냅니다
          // (빼기 답이 옮기기 앞에 오든 뒤에 오든 끝이 같게). 옮겼다가 돌아와 그 사진을 아직 읽는 중이어도 같습니다(다시 기다리면
          // 0.5초 뒤에도 읽는 중일 수 있어 보내지 못함. 재수정 1차 func-1)
          if (ctx.hadWait && (id !== st.current || !viewReady(st)) && im && !im.gone && im.snap
              && Object.keys(im.ov).some((s) => im.ov[s].seq > im.lastSent)) {
            pushAnalysis(st, id, undefined, out, false);
          }
          settle(st, id, out);                                       // 이 빼기를 기다리던 이어 내보내기(재수정 3차)
          return;
        }
        forget(st, id, out);
      } else if (req.kind === 'undo' || req.kind === 'redo' || req.kind === 'edit') {
        if (http === 200) {
          mineUp(im, req, res);
          out.push({ c: 'http', kind: 'info', id: id, ctx: { line: true } });
        } else {
          unline(st, id);
          if (http === 409 && res.state) { adoptConflict(st, res.state, out, ctx.ask); }
          out.push({ c: 'note', what: 'error', source: 'edit', id: id, status: http, error: res.error || null });
          // 409 의 사진 상태가 걸어 둔 이어 내보내기의 작업 끝을 담고 있을 수 있습니다: 축척 갈래와 같게 조용해졌으면 내보냅니다
          // (이 답이 작업 끝보다 먼저 닿든 나중에 닿든 끝이 같게. 재수정 1차 SUITE-01)
          settle(st, id, out);
        }
      }
    },
  };

  /** (라) 내 줄 명령이 받아들여져 오른 판의 수(답의 version − 실은 base_version)를 셉니다. 축척이 다시 분석을 걸었으면 판은 그 작업이
      끝날 때 오르고, 그것은 adopt 가 셉니다(끝난 작업을 이 화면만 넣었을 때) */
  function mineUp(im, req, res) {
    const b = req.body || {};
    if (im && !im.gone && typeof res.version === 'number' && typeof b.base_version === 'number' && res.version > b.base_version) {
      im.mine = (im.mine || 0) + (res.version - b.base_version);
    }
  }

  const STATEFUL = { info: true, analyze: true, scale: true, undo: true, redo: true, edit: true };

  /** 사건 하나를 넣고 명령 목록을 돌려받습니다. st 를 그 자리에서 고칩니다 */
  function step(st, ev) {
    const out = [];
    const fn = on[ev.t];
    if (!fn) { throw new Error('모르는 사건: ' + ev.t); }
    fn(st, ev, out);
    drain(st, out);                                                  // 줄에 둔 사용자 명령(func-3)
    if (!fenced(st) && st.queue.some((q) => q.after)) {              // (가) 내보내기 울타리가 내려감: 미뤄 둔 입력을 누른 차례대로
      release(st, out);
      drain(st, out);
    }
    for (const cmd of out) {
      if (cmd.c === 'http') {
        const im = st.images[cmd.id];
        st.fly[cmd.id] = (st.fly[cmd.id] || 0) + 1;
        cmd.ctx.epoch = im ? im.epoch : 0;
        // 그 사진의 상태를 답에 실어 올 수 있는 요청만 물은 차례를 셉니다(D6. 읽기·빼기·작업 묻기·목록의 답은 받아들이지 않음)
        if (im && STATEFUL[cmd.kind]) { im.asks = (im.asks || 0) + 1; cmd.ctx.ask = im.asks; }
        if (cmd.kind === 'info') {
          cmd.ctx.ug = im ? im.ug : 0;                                       // 물을 때의 '모름' 세대(R13)
          cmd.ctx.ld = cmd.id === st.current && !st.loading ? st.loadSeq : undefined;   // 읽기가 끝난 뒤에 물었는지(R17)
        }
      }
    }
    return out;
  }

  /* 읽기 함수(상태를 바꾸지 않음) */
  function errorOf(st, id) {
    const im = st.images[id];
    return im && !im.gone && im.err ? clone(im.err) : null;
  }
  function waitOf(st) { return st.wait; }
  function revOf(st, id) { const im = st.images[id]; return im && !im.gone ? im.rev : 0; }
  function loadedOf(st) { return st.loaded; }
  function listTag(st) { return st.openGen; }
  function exportAfterOf(st) { return st.exportAfter ? clone(st.exportAfter) : null; }
  /** [재수정 3차] 줄에 둔 명령의 종류들(사진마다. 목록의 '빼는 중' 표시 등) */
  function queuedOf(st, id) { return st.queue.filter((q) => q.id === id).map((q) => q.ev.t); }
  /** [재수정 3차] 그 사진의 줄이 막혀 있는지(보낸 줄 명령의 답·사진 상태를 기다리거나 줄에 명령이 있음) */
  function lineOf(st, id) { return (st.line[id] || 0) > 0 || Boolean(st.images[id] && st.images[id].ended) || queuedFor(st, id); }
  /** [재수정 3차] 빼는 중인지(빼기 요청이 가는 중이거나 내보내기 뒤로 미뤄 줄에 있음). 목록의 '빼는 중' 표시 */
  function removingOf(st, id) { return (st.removing[id] || 0) > 0 || st.queue.some((q) => q.id === id && q.ev.t === 'remove'); }
  /** [재수정 4차] 내보내기 울타리 동안인지와 미뤄 둔 입력의 수(화면의 '내보낸 뒤에 적용' 표시) */
  function fencedOf(st) { return { on: fenced(st), later: st.queue.filter((q) => q.after).length }; }

  const api = { create, step, shown, running, waiting, viewReady, body, version, pendingView, overlayOf, errorOf, unsent,
    waitOf, revOf, loadedOf, listTag, exportAfterOf, isManual, queuedOf, lineOf, removingOf, fencedOf };
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; }
  if (typeof window !== 'undefined') { window.PlantimgSync = api; }
})();
