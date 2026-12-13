'use strict';
/* 화면 둘 탐색기(BFS, 같은 상태는 한 번만). 설계 기록의 model2/explore2.js 를 옮겼습니다.
   세계 = 서버(server_rules.js) + 화면 둘(둘 다 plantimg/app/static/sync.js 그대로) + 가는 중인 요청들 + 화면마다 남은 동작 수.
   화면 규칙에는 진짜 서버의 꼴로 답을 넣습니다(rules.js 의 toWire).

   explore.js(화면 하나)와 다른 점
   - 다른 창을 '서버에 바로 넣는 동작'이 아니라 진짜 화면 규칙으로 돌립니다(사진 상태 물음·409·5초 물음을 그 창도 겪음).
   - I2s: 사용자가 마지막으로 고른 값이 조용한 상태에서 서버에도 그 화면의 보낼 설정에도 없는데, 그 값이 화면에서 사라진 때나
     그 뒤에 그 화면에 오류 글이 없었고, 다른 창이 같은 칸을 덮었거나 누가 되돌린 것도 아니면 어김.
   - ACC2: 받아들인 설정에 보낼 때 화면에 보이던 '내가 고른 값'이 있는가.
   - 다시 하기(redo), 화면마다의 5초 물음(tick), 새로 고침(f5), 따로 오는 online(lateOnline), 서버가 한 장만 메모리에 둠(loaded).
   - 검사: I1·I1s·I2s·I3·I3b·I3v·I3L·I4·I5·I5x·I5w·I5c·I6·I8·I9·ACC2. 이름은 PLAN 17장.

   [단계 4 에서 바꾼 것] 화면 규칙을 설계 모형(sync_core.js)에서 진짜 규칙 파일(sync.js)로, 답의 꼴을 진짜 서버의 꼴(http, resolved,
   수동 방법 'manual')로 바꿨습니다. 설계 모형의 스위치(flags)로 만들던 변종 m1~m5 는 규칙 파일의 글자를 바꾼 사본으로 돌립니다
   (mutants.js. 이 파일의 SC 에는 시나리오의 동작 한도만 둡니다). 물은 차례(ctx.ask)는 explore.js 와 같이 맞춰 셉니다(canonAsks).
   쓰는 법: node explore2.js <시나리오|all> [--max N] [--secs S] [--traces N] */
const crypto = require('crypto');
const Rules = require('./rules.js');
const { resentLost } = require('./lost_by_job.js');              // [재수정 7차] ACC·ACC2 의 면제(작업 오류로 버려진 다시 실은 칸)
const Client = Rules.load(process.env.EXPLORE2_CLIENT || 'new');
const Server = Rules.server();
const toWire = Rules.toWire;

const clone = (x) => JSON.parse(JSON.stringify(x));
const SLOTS = ['method', 'k', 't'];
const IDS = ['A', 'B'];
const DRAFT = 'V';
// [재수정 6차] 서버 모형에 내보내기 예약이 있으면 [내보내기]는 예약 요청·cap·작업 끝(화면이 받음)으로 봅니다(explore.js 와 같은 뜻).
// 서버가 창마다 바꾸는 요청을 보낸 차례(cseq)대로 처리하면(inOrder) 한 창의 바꾸는 요청은 보낸 차례로 닿습니다(끊긴 요청은 건너뜀)
const RESERVE = typeof Server.exportReserve === 'function';
const IN_ORDER = Boolean(Server.inOrder);
const ORDERED = { analyze: true, scale: true, folder: true, edit: true, undo: true, redo: true, remove: true, export: true, cap: true, load: true };
/* 설정 한 벌을 칸마다 펼침(서버 모형의 given, 진짜 꼴의 resolved 둘 다 받음) */
const flat = (s) => { const g = s.given || s.resolved || {}; return { method: s.method, k: g.k, t: g.t }; };

function initial(sc) {
  const S = Server.newServer({ sync: true, trackLoaded: Boolean(sc.loaded) });
  Server.addImage(S, 'A', sc.startAnalyzed !== false);
  Server.addImage(S, 'B', false);
  if (sc.withUndo) {       // A 가 이미 한 번 분석된 뒤 되돌린 상태에서 시작(다시 하기 가능)
    const a = S.images.A;
    a.redo.push({ scale: a.scale, settings: clone(Server.DEFAULT_SETTINGS), analyzed: true, aScale: a.scale, aid: 1 });
    a.analyzed = false; a.aScale = null; a.aid = null; a.aidSerial = 1;
  }
  const W = { S: S, C: {}, net: [], B: clone(sc.budget), G: { tok: 0, latest: {}, gone: {}, over: {}, undone: {}, errShown: {}, clicks: {}, outs: {},
    saw: {}, fails: [], gen: {}, netLost: {}, viewRev: {}, errText: {}, doneNoted: {}, watch: {}, errView: {}, cs: {} } };
  for (const who of sc.clients) {
    W.C[who] = Client.create(who);
    W.G.saw[who] = {}; W.G.gen[who] = 0; W.G.viewRev[who] = { A: 0, B: 0 }; W.G.errText[who] = { A: null, B: null };
    W.G.latest[who] = { A: {}, B: {} }; W.G.gone[who] = {}; W.G.over[who] = { A: {}, B: {} }; W.G.undone[who] = { A: {}, B: {} };
    W.G.clicks[who] = 0; W.G.outs[who] = 0;
    // 처음: 사진 A 를 골라 읽고 사진 상태를 받은 뒤
    const q = [];
    const push = (cs) => {
      for (const c of cs) {
        if (c.c === 'http') { q.push(c); } else if (c.c === 'view') {
          W.G.viewRev[who][c.id] = c.snap.sync.rev;
          if (c.id === W.C[who].current && !W.G.watch[who]) { W.G.watch[who] = { id: c.id, rev: c.snap.sync.rev }; }
        }
      }
    };
    push(Client.step(W.C[who], { t: 'select', id: 'A', draft: DRAFT, list: listOf(S) }));
    let guard = 0;
    while (q.length && guard < 20) {
      guard += 1;
      const c = q.shift();
      const m = { who: who, kind: c.kind, id: c.id, body: c.body || null, ctx: c.ctx || {} };
      push(Client.step(W.C[who], { t: 'reply', req: m, res: serve(W, m), list: listOf(S) }));
    }
  }
  canonAsks(W);
  return W;
}

function listOf(S) {
  const out = {};
  for (const id of Object.keys(S.images)) { if (!S.images[id].removed) { out[id] = S.images[id].analyzed; } }
  return out;
}

function serve(W, m, viol) { return toWire(serveModel(W, m, viol)); }

function serveModel(W, m, viol) {
  const S = W.S;
  const G = W.G;
  if (m.kind === 'remove') {
    const r = Server.removeImage(S, m.id);
    if (r.status === 200) { for (const c of Object.keys(W.C)) { G.latest[c][m.id] = {}; for (const t of Object.keys(G.gone[c])) { if (G.gone[c][t] === m.id) { delete G.gone[c][t]; } } } }
    return r;
  }
  if (m.kind === 'analyze') {
    const lostByJob = resentLost(S, m.id, m.body);
    const res = Server.analyze(S, m.id, m.body);
    if (res.status === 202) {
      S.jobs[res.job_id].by = m.who;
      // ACC2: 보낼 때 화면에 보이던 '내가 고른 값'이 받아들인 설정에 있는가(다른 창이 덮었거나 되돌렸거나 연결이 끊긴 적 있으면 뺌)
      if (viol && m.shown && !m.dead && !G.netLost[m.who]) {
        const got = flat(S.images[m.id].pending.settings);
        for (const slot of SLOTS) {
          const mine = G.latest[m.who][m.id][slot];
          // [재수정 7차] 분석한 사진의 작업 오류로 버려진 변경을 다시 실은 칸은 서버가 얹지 않고 화면이 오류 글과 함께 되돌립니다(lost_by_job.js)
          if (lostByJob[slot]) { continue; }
          if (mine !== undefined && m.shown[slot] === mine && got[slot] !== mine && !G.over[m.who][m.id][slot] && !G.undone[m.who][m.id][slot]) {
            viol('ACC2 받아들인 설정에 보낼 때 화면의 내 값이 없음(' + m.who + ', ' + slot + ')'); break;
          }
        }
      }
      // 다른 창이 같은 칸을 덮음: 그 창들의 그 칸 값은 '덮임'으로 면제
      const slots = Object.keys(m.body.settings || {}).concat(m.body.method !== undefined ? ['method'] : []);
      for (const other of Object.keys(W.C)) {
        if (other === m.who) { continue; }
        for (const s of (m.body.reset_settings ? SLOTS : slots)) { G.over[other][m.id][s] = true; }
      }
    }
    return res;
  }
  if (m.kind === 'scale') { const r = Server.setScale(S, m.id, m.body); if (r.status === 200 && r.job_id) { S.jobs[r.job_id].by = m.who; } return r; }
  if (m.kind === 'info') {
    if (Server.register) { Server.register(S, m.who); }           // [재수정 6차 R5-02] GET ?client= 로 서버가 이 창을 앎
    return Server.info(S, m.id);
  }
  if (m.kind === 'export') { return Server.exportReserve(S, m.body); }   // [재수정 6차] 내보내기 예약(닿은 때가 누른 때)
  if (m.kind === 'cap') { return Server.exportCapture(S, m.body); }      // [재수정 6차] 그 사진의 내용을 지금 정함
  if (m.kind === 'load') { return Server.load(S, m.id, m.body); }
  if (m.kind === 'edit') { return Server.edit(S, m.id, m.body.base_version, m.body.client, m.body.aid); }
  if (m.kind === 'undo' || m.kind === 'redo') {
    const r = m.kind === 'undo' ? Server.undo(S, m.id, m.body.base_version, m.body.client) : Server.redo(S, m.id, m.body.base_version, m.body.client);
    if (r.status === 200 && m.kind === 'undo') { for (const c of Object.keys(W.C)) { for (const s of SLOTS) { G.undone[c][m.id][s] = true; } } }
    return r;
  }
  throw new Error('모르는 요청 ' + m.kind);
}

/* 물은 차례(ctx.ask·asks·vask)는 화면마다·사진마다 서로의 크기만 뜻이 있습니다(D6). explore.js 의 canonAsks 와 같은 뜻:
   서버가 '읽혀 있음'을 따라가지 않으면 같은 rev 의 사진 정보가 늘 같아 물은 차례가 보이는 것을 바꾸지 못하므로 모두 0 으로,
   따라가면 같은 크기 차례를 지키며 1, 2, … 로 다시 매깁니다 */
function canonAsks(W) {
  for (const who of Object.keys(W.C)) {
    const C = W.C[who];
    for (const id of Object.keys(C.images || {})) {
      const im = C.images[id];
      if (im.asks === undefined) { continue; }
      const mine = W.net.filter((m) => m.who === who && m.id === id && m.ctx && m.ctx.ask !== undefined);
      if (!W.S.opts.trackLoaded) {
        im.asks = 0; im.vask = 0;
        for (const m of mine) { m.ctx.ask = 0; }
        continue;
      }
      const vals = new Set([im.vask || 0, im.asks]);
      for (const m of mine) { vals.add(m.ctx.ask); }
      const sorted = Array.from(vals).sort((a, b) => a - b);
      const rank = new Map(sorted.map((v, i) => [v, v === 0 ? 0 : (sorted[0] === 0 ? i : i + 1)]));
      im.vask = rank.get(im.vask || 0);
      im.asks = rank.get(im.asks);
      for (const m of mine) { m.ctx.ask = rank.get(m.ctx.ask); }
    }
  }
}

function ovTokens(C, id) { const im = C.images[id]; return im ? Object.keys(im.ov).filter((s) => s !== 'reset' && s !== 'value').map((s) => im.ov[s].v) : []; }

/* 화면의 한 걸음: 명령을 가는 요청으로, 알림을 적고, 사라진 값을 적습니다 */
function clientStep(W, who, ev, viol, userRemoved) {
  const C = W.C[who];
  const before = { A: ovTokens(C, 'A'), B: ovTokens(C, 'B') };
  // 이 걸음 앞에 사용자가 보고 있던 사진(고른 뒤 그 사진 상태가 한 번 보인 때부터 다른 사진을 고르거나 뺄 때까지)과 그때의 rev
  const watch0 = W.G.watch[who] || null;
  const cmds = Client.step(C, Object.assign({ list: listOf(W.S) }, ev));
  const errFor = {};
  for (const cmd of cmds) {
    if (cmd.c === 'http') {
      const m = { who: who, phase: 'req', kind: cmd.kind, id: cmd.id, body: cmd.body || null, ctx: cmd.ctx || {} };
      if (cmd.kind === 'analyze') { m.shown = Client.shownFlat(C, cmd.id); }
      if (IN_ORDER && ORDERED[cmd.kind]) { W.G.cs[who] = (W.G.cs[who] || 0) + 1; m.cs = W.G.cs[who]; }   // [재수정 6차] 보낸 차례
      W.net.push(m);
    }
    else if (cmd.c === 'poll') { W.net.push({ who: who, phase: 'poll', kind: 'poll', id: cmd.id, job: cmd.job, ctx: cmd.ctx || {} }); }
    else if (cmd.c === 'relist') { W.net.push({ who: who, phase: 'list', kind: 'list', id: null, revs: Server.revs(W.S), rev: Server.listRev(W.S), tag: Client.listTag(C), ctx: {} }); }
    else if (cmd.c === 'view') {
      if (cmd.snap.sync.rev < W.G.viewRev[who][cmd.id]) { viol('I3v 옛 사진 상태가 화면에 다시 보임(' + who + ')'); }
      W.G.viewRev[who][cmd.id] = cmd.snap.sync.rev;
      if (cmd.id === C.current && !(W.G.watch[who] && W.G.watch[who].id === cmd.id)) { W.G.watch[who] = { id: cmd.id, rev: cmd.snap.sync.rev }; }
    }
    else if (cmd.c === 'note' && cmd.what === 'done') {
      const k = who + ':' + cmd.job;
      W.G.doneNoted[k] = (W.G.doneNoted[k] || 0) + 1;
      if (W.G.doneNoted[k] > 1) { viol('I8 같은 작업의 끝남 알림을 두 번 냄(' + who + ')'); }
      if (cmd.clearError) { W.G.errText[who][cmd.id] = null; }
    }
    else if (cmd.c === 'note' && cmd.what === 'clear' && cmd.source === 'analyze') { W.G.errText[who][cmd.id] = null; }
    else if (cmd.c === 'note' && cmd.what === 'error') {
      if (cmd.source === 'analyze') { W.G.errText[who][cmd.id] = 'job'; }
      if (cmd.source === 'analyze-request' && cmd.status !== 0) { W.G.errText[who][cmd.id] = 'request'; }
      if (cmd.id) { errFor[cmd.id] = true; }
      // again: 위 글이 지워져 밑에 남아 있던 같은 글을 다시 띄움(새 글이 아니므로 I5w 의 두 번 셈에 넣지 않음)
      if (cmd.source === 'analyze' && cmd.job && !cmd.again) {
        W.G.errShown[who + ':' + cmd.job] = (W.G.errShown[who + ':' + cmd.job] || 0) + 1;
        // D7: 그 작업이 오류로 끝나기 전부터 사용자가 이 사진을 줄곧 보고 있었으면, 화면이 그 작업의 기다림을 못 봤어도 알려도 됨(I5x 아님)
        const f = W.G.fails.find((x) => x.job === cmd.job);
        if (f && watch0 && watch0.id === f.image && f.rev > watch0.rev) { W.G.errView[who + ':' + cmd.job] = true; }
      }
      if (cmd.source === 'export-unsent') { W.G.outs[who] += 1; }
    } else if (cmd.c === 'export' && RESERVE) {
      // [재수정 6차] 누를 때마다 서버에 예약을 보냅니다. 서버가 닿은 때를 누른 때로 삼아 기다리는 분석에 핀하거나 cap 을 기다리므로
      // 예전의 '기다리는 중인데 내보냄'(I6)은 이 모형에서 어김이 아닙니다
      W.G.outs[who] += 1;
      const m = { who: who, phase: 'req', kind: 'export', id: null, ctx: { key: cmd.key || null },
        body: { client: who, key: cmd.key || null, hold: (cmd.hold || []).slice(), seqs: clone(cmd.seqs || {}), cur: cmd.cur || null, ok_job: cmd.ok || null,
          away: cmd.away || 0 } };
      if (IN_ORDER) { W.G.cs[who] = (W.G.cs[who] || 0) + 1; m.cs = W.G.cs[who]; }
      W.net.push(m);
    } else if (cmd.c === 'export') {
      W.G.outs[who] += 1;
      const cur = C.current;
      const pend = cur ? W.S.images[cur].pending : null;
      if (pend && W.S.jobs[pend.job_id].by === who) { viol('I6 이 화면이 보낸 분석이 서버에서 기다리는 중인데 내보냄(' + who + ')'); }
    }
  }
  for (const id of IDS) {
    // 이 화면이 그 사진의 기다리는 작업 줄을 보고 있음(그 줄이 오류로 끝나면 오류 글을 보여야 함)
    const imS = C.images[id];
    const pS = imS && imS.snap && imS.snap.sync ? imS.snap.sync.pending : null;
    if (pS) { W.G.saw[who][id + ':' + pS.since] = true; }
  }
  for (const id of IDS) {
    const after = ovTokens(C, id);
    // 이 걸음에 그 사진의 오류 글이 보였으면, 앞서 말없이 사라진 값들도 '오류 글이 뒤에 옴'으로 풉니다
    if (errFor[id]) { for (const t of Object.keys(W.G.gone[who])) { if (W.G.gone[who][t] === id) { delete W.G.gone[who][t]; } } }
    for (const t of before[id]) {
      if (after.indexOf(t) >= 0) { continue; }
      if (errFor[id]) { continue; }                                   // 오류 글과 함께 사라짐
      if (userRemoved && userRemoved.id === id && userRemoved.toks.indexOf(t) >= 0) { continue; }   // 사용자가 그 칸을 다시 바꿈
      W.G.gone[who][t] = id;                                          // 말없이 사라짐(서버가 쥐고 있으면 괜찮음. 조용할 때 봄)
    }
    // I5c: 화면의 오류 글 자리(명령으로 띄우고 지운 것)와 규칙이 아는 오류 글이 같아야 합니다
    if (Boolean(W.G.errText[who][id]) !== Client.hasError(C, id)) { viol('I5c 화면의 오류 글과 규칙이 아는 오류 글이 다름(' + who + ')'); }
  }
  if (W.G.watch[who] && W.G.watch[who].id !== C.current) { delete W.G.watch[who]; }
  canonAsks(W);
  return cmds;
}

function tickCmds(W, who) { return Client.step(clone(W.C[who]), { t: 'tick', revs: Server.revs(W.S), list: listOf(W.S) }).filter((c) => c.c === 'http' || c.c === 'note'); }

function quiet(W, id, sc) {
  const S = W.S;
  if (S.images[id].pending) { return false; }
  if (S.queue.some((j) => S.jobs[j].image === id)) { return false; }
  if (W.net.some((m) => m.id === id || m.phase === 'list')) { return false; }
  if (W.G.needOnline && Object.keys(W.G.needOnline).length) { return false; }
  for (const who of Object.keys(W.C)) {
    if (W.C[who].wait === id) { return false; }
    if (sc.tick && tickCmds(W, who).some((c) => c.id === id)) { return false; }
  }
  return true;
}

function checkQuiet(W, id, sc, viol) {
  const S = W.S;
  const img = S.images[id];
  const truth = flat(img.settings);
  for (const who of Object.keys(W.C)) {
    const C = W.C[who];
    const im = C.images[id];
    const ind = Client.indicators(C, id);
    if (img.removed) {
      // I9: 서버에서 빠진 사진이 화면에 남아 표시(도는 중·받지 않은 변경)를 내거나 내보내기를 막으면 안 됩니다
      if (im && !im.gone && sc.tick && (ind.running || ind.waiting || C.current === id)) { viol('I9 목록에서 빠진 사진이 화면에 남음(' + who + ')'); }
      continue;
    }
    if (!im || !im.snap) { continue; }
    if (ind.running) { viol('I4 서버에 기다리는 작업이 없는데 도는 표시가 남음(' + who + ')'); }
    if (img.analyzed) {
      for (const slot of SLOTS) {
        const ov = Client.overlaySlot(C, id, slot);
        if (ov !== undefined && truth[slot] === ov) { viol('I1 서버에 이미 적용된 값이 보낼 설정으로 남음(' + who + ')'); break; }
      }
    }
    {
      // I1s: 서버가 '적용했다'고 알린 번호(applied[me]) 이하의 변경이 조용한 상태에 ov 로 남아 있음
      const appliedMe = (img.applied || {})[C.me] || 0;
      for (const slot of Object.keys(im.ov)) { if (im.ov[slot].seq <= appliedMe) { viol('I1s 적용된 번호 이하의 변경이 보낼 설정으로 남음(' + who + ')'); break; } }
    }
    if (C.current === id && Client.viewReady(C)) {
      const sh = Client.shownFlat(C, id);
      for (const slot of SLOTS) {
        const ov = Client.overlaySlot(C, id, slot);
        const want = ov !== undefined ? ov : truth[slot];
        if (sh[slot] !== want) { viol((sc.tick ? 'I3' : 'I3o') + ' 화면의 설정이 서버의 설정 + 받지 않은 변경과 다름(' + who + ')'); break; }
      }
      if (sc.tick && im.snap.version !== img.version) { viol('I3b 화면이 아는 판 번호가 서버와 다름(' + who + ')'); }
      if (W.G.viewRev[who][id] !== im.rev) { viol('I3v 화면에 보이는 사진 상태가 규칙이 든 장과 다름(' + who + ')'); }
      if (!Client.loadedOf(C)) { viol('I3L 읽히지 않은 사진인 줄 알면서 다시 읽지 않음(' + who + ')'); }
    }
    // I2s: 마지막으로 고른 값이 서버에도 보낼 설정에도 없는데, 사라진 때나 그 뒤에 오류 글이 없고 덮임·되돌림도 아님
    for (const slot of Object.keys(W.G.latest[who][id])) {
      const tok = W.G.latest[who][id][slot];
      if (truth[slot] === tok || Client.overlaySlot(C, id, slot) === tok) { continue; }
      if (W.G.over[who][id][slot] || W.G.undone[who][id][slot]) { continue; }
      if (W.G.gone[who][tok] === id) { viol('I2s 고른 값이 말없이 사라졌고 그 뒤로 오류 글도 없음(' + who + ', 서버에도 보낼 설정에도 없음)'); break; }
    }
    for (const f of W.G.fails) {
      if (f.image !== id) { continue; }
      const n = W.G.errShown[who + ':' + f.job] || 0;
      const expected = f.by.indexOf(C.me) >= 0 || Boolean(W.G.saw[who][id + ':' + f.since]);
      if (expected && n === 0) { viol('I5 내 요청이 실렸거나 내 화면이 지켜보던 작업이 오류로 끝났는데 오류 글이 보이지 않음(' + who + ')'); }
      if (!expected && n > 0 && !W.G.errView[who + ':' + f.job]) { viol('I5x 내 요청도 없고 본 적도 없는 작업의 오류 글이 보임(' + who + ')'); }
      if (n > 1) { viol('I5w 같은 작업의 오류 글을 두 번 씀(' + who + ')'); }
    }
    if (C.exportAfter && C.exportAfter.id === id) { viol('I6 조용한데 이어서 내보내기가 남음(' + who + ')'); }
  }
}

function describe(m) {
  const b = m.body || {};
  const parts = [];
  if (b.method !== undefined) { parts.push('method=' + b.method); }
  for (const k of Object.keys(b.settings || {})) { parts.push(k + '=' + b.settings[k]); }
  if (b.value !== undefined) { parts.push('value=' + b.value); }
  if (b.scale !== undefined) { parts.push(typeof b.scale === 'string' ? b.scale : JSON.stringify(b.scale)); }
  if (b.base_version !== undefined) { parts.push('판 ' + b.base_version); }
  if (b.seq !== undefined && m.kind === 'analyze') { parts.push('seq ' + b.seq); }
  return m.who + ':' + m.kind + '(' + m.id + (parts.length ? ', ' + parts.join(' ') : '') + ')';
}

function events(W, sc) {
  const out = [];
  const S = W.S;
  for (const who of Object.keys(W.C)) {
    const C = W.C[who];
    const cur = C.current;
    const bud = W.B[who];
    const can = (name) => bud.acts > 0 && (bud[name] || 0) > 0;
    const user = (label, ev, name, after, removed) => {
      out.push({ label: who + ' 사용자: ' + label, user: true, run: (X, viol) => {
        const c0 = JSON.stringify(X.C[who]);
        const rm = removed ? removed(X) : null;
        const cmds = clientStep(X, who, Object.assign({ draft: DRAFT }, ev), viol, rm);
        if (!cmds.length && JSON.stringify(X.C[who]) === c0) { return false; }
        X.B[who].acts -= 1; X.B[who][name] -= 1;
        if (after) { after(X); }
        return true;
      } });
    };
    const slotToks = (X, id, slot) => { const v = Client.overlaySlot(X.C[who], id, slot); return { id: id, toks: v !== undefined ? [v] : [] }; };
    if (cur) {
      if (can('toggle')) {
        const tok = 'K' + (W.G.tok + 1);
        user('모양 단추(' + cur + ', ' + tok + ')', { t: 'change', change: { settings: { k: tok } } }, 'toggle',
          (X) => { X.G.tok += 1; X.G.latest[who][cur].k = tok; X.G.over[who][cur].k = false; X.G.undone[who][cur].k = false; }, (X) => slotToks(X, cur, 'k'));
      }
      if (can('number')) {
        const tok = 'T' + (W.G.tok + 1);
        user('세기 칸 숫자(' + cur + ', ' + tok + ', 0.5초)', { t: 'change', change: { settings: { t: tok } }, wait: true }, 'number',
          (X) => { X.G.tok += 1; X.G.latest[who][cur].t = tok; X.G.over[who][cur].t = false; X.G.undone[who][cur].t = false; }, (X) => slotToks(X, cur, 't'));
      }
      if (can('pick')) {
        // 진짜 화면의 수동 방법은 이름이 하나('manual')입니다. 값 칸에는 DRAFT 가 채워져 있습니다
        user('[수동 값]만 고름(' + cur + ')', { t: 'change', change: { method: 'manual' } }, 'pick',
          (X) => { X.G.tok += 1; X.G.latest[who][cur].method = 'manual'; X.G.over[who][cur].method = false; X.G.undone[who][cur].method = false; }, (X) => slotToks(X, cur, 'method'));
      }
      if (can('scale')) { const sv = 's' + (W.G.tok + 1); user('dpi Enter(' + cur + ', ' + sv + ')', { t: 'scale', scale: sv }, 'scale', (X) => { X.G.tok += 1; }); }
      if (can('analyze')) { user('[분석](' + cur + ')', { t: 'analyze' }, 'analyze'); }
      if (can('export')) { user('[내보내기]', { t: 'export' }, 'export', (X) => { X.G.clicks[who] += 1; }); }
      if (can('undo')) { user('되돌리기(' + cur + ')', { t: 'undo' }, 'undo'); }
      if (can('redo')) { user('다시 하기(' + cur + ')', { t: 'redo' }, 'redo'); }
    }
    if (can('switch') && cur && !S.images[cur === 'A' ? 'B' : 'A'].removed) { const to = cur === 'A' ? 'B' : 'A'; user('사진 ' + to + ' 고름', { t: 'select', id: to }, 'switch'); }
    if (can('remove') && cur) { user('목록에서 빼기(' + cur + ')', { t: 'remove', id: cur }, 'remove'); }
    if (can('clear') && cur) {
      user('세기 칸을 비움(' + cur + ')', { t: 'clearSetting', key: 't' }, 'clear', (X) => { delete X.G.latest[who][cur].t; }, (X) => slotToks(X, cur, 't'));
    }
    if (can('f5')) {
      // 새로 고침: 화면 규칙의 상태를 모두 잃고 새 이름으로 다시 시작합니다. 이미 떠난 요청은 서버에 닿을 수 있고(답은 버려짐), 받지 않은 변경은 사용자가 버린 것입니다
      out.push({ label: who + ' 사용자: 새로 고침(F5)', user: true, run: (X, viol) => {
        X.B[who].acts -= 1; X.B[who].f5 -= 1;
        X.G.gen[who] += 1;
        X.net = X.net.filter((m) => m.who !== who || m.phase === 'req');
        for (const m of X.net) { if (m.who === who) { m.dead = true; } }
        X.C[who] = Client.create(who + '~' + X.G.gen[who]);
        X.G.latest[who] = { A: {}, B: {} }; X.G.gone[who] = {}; X.G.saw[who] = {};
        X.G.viewRev[who] = { A: 0, B: 0 }; X.G.errText[who] = { A: null, B: null };
        for (const k of Object.keys(X.G.doneNoted)) { if (k.split(':')[0] === who) { delete X.G.doneNoted[k]; } }
        for (const k of Object.keys(X.G.errShown)) { if (k.split(':')[0] === who) { delete X.G.errShown[k]; } }
        for (const k of Object.keys(X.G.errView)) { if (k.split(':')[0] === who) { delete X.G.errView[k]; } }
        delete X.G.watch[who];
        clientStep(X, who, { t: 'select', id: X.S.images.A.removed ? 'B' : 'A', resume: true }, viol);
        return true; } });
    }
    if (W.G.needOnline && W.G.needOnline[who]) { out.push({ label: who + ' 연결이 돌아옴(online)', run: (X, viol) => { delete X.G.needOnline[who]; clientStep(X, who, { t: 'online' }, viol); return true; } }); }
    if (C.wait) { out.push({ label: who + ' 0.5초가 지남', run: (X, viol) => { clientStep(X, who, { t: 'timer', draft: DRAFT }, viol); return true; } }); }
    if (sc.tick && tickCmds(W, who).length) { out.push({ label: who + ' 5초 물음', run: (X, viol) => { clientStep(X, who, { t: 'tick', revs: Server.revs(X.S) }, viol); return true; } }); }
  }
  const seen = new Set();
  W.net.forEach((m, i) => {
    const sig = JSON.stringify(m);
    if (seen.has(sig)) { return; }
    seen.add(sig);
    // [재수정 6차] 같은 창이 앞서 보낸 바꾸는 요청이 아직 닿지 않았으면 이 요청도 닿지 않음(서버의 창마다 차례)
    if (m.phase === 'req' && m.cs !== undefined && W.net.some((x) => x.phase === 'req' && x.who === m.who && x.cs !== undefined && x.cs < m.cs)) { return; }
    if (m.phase === 'ans' && m.kind === 'export') {
      out.push({ label: '화면이 답을 받음: ' + m.who + ':내보내기 → ' + m.res.http, run: (X, viol) => {
        const msg = X.net.splice(i, 1)[0];
        if (msg.res.job_id) { X.net.push({ who: msg.who, phase: 'expoll', kind: 'expoll', id: null, job: msg.res.job_id, ctx: msg.ctx }); }
        clientStep(X, msg.who, { t: 'exported' }, viol); return true; } });
      return;
    }
    if (m.phase === 'expoll') {
      // [재수정 6차] 화면이 내보내기 작업의 끝을 받음(서버가 그 예약을 끝냈을 때만). 그 작업 오류로 그만뒀으면 규칙에 chain 사건
      const rec = (S.exportsDone || []).find((e) => e.client === m.who && e.job === m.job);
      if (rec) {
        out.push({ label: m.who + ' 화면이 작업 ' + m.job + ' 의 끝(' + (rec.error || 'done') + ')을 받음', run: (X, viol) => {
          const msg = X.net.splice(i, 1)[0];
          if (rec.error === 'export_chain') { clientStep(X, msg.who, { t: 'chain', id: rec.id || null, job: rec.aj || null, key: msg.ctx.key }, viol); }
          return true; } });
      }
      return;
    }
    if (m.phase === 'req') {
      out.push({ label: '서버가 받음: ' + describe(m) + (m.dead ? ' [새로 고침 전에 떠난 요청]' : ''), run: (X, viol) => {
        const msg = X.net[i]; msg.res = serve(X, msg, viol); msg.phase = 'ans';
        if (msg.dead) { X.net.splice(i, 1); }
        return true; } });
    } else if (m.phase === 'ans') {
      out.push({ label: '화면이 답을 받음: ' + describe(m) + ' → ' + m.res.http + (m.res.job_id ? ' ' + m.res.job_id : '') + (m.res.error ? ' ' + m.res.error.code : ''), run: (X, viol) => {
        const msg = X.net.splice(i, 1)[0]; clientStep(X, msg.who, { t: 'reply', req: msg, res: msg.res }, viol); return true; } });
    } else if (m.phase === 'list') {
      out.push({ label: m.who + ' 화면이 목록 답을 받음(목록 rev ' + m.rev + ')', run: (X, viol) => {
        const msg = X.net.splice(i, 1)[0]; clientStep(X, msg.who, { t: 'tick', revs: msg.revs, rev: msg.rev, tag: msg.tag }, viol); return true; } });
    } else if (m.phase === 'poll') {
      const job = S.jobs[m.job];
      if (job && job.status !== 'queued') {
        out.push({ label: m.who + ' 화면이 작업 ' + m.job + ' 의 끝(' + job.status + ')을 받음', run: (X, viol) => {
          const msg = X.net.splice(i, 1)[0];
          clientStep(X, msg.who, { t: 'jobEnd', id: msg.id, job: msg.job, view: Server.jobView(X.S, msg.job), ctx: msg.ctx }, viol); return true; } });
      }
    }
    if ((W.B.lose || 0) > 0 && !m.dead && (m.phase === 'req' || m.phase === 'ans') && ['analyze', 'scale', 'info'].indexOf(m.kind) >= 0) {
      out.push({ label: '연결 끊김(' + (m.phase === 'req' ? '서버에 닿지 못함' : '답을 받지 못함') + '): ' + describe(m), run: (X, viol) => {
        X.B.lose -= 1;
        const msg = X.net.splice(i, 1)[0];
        X.G.netLost[msg.who] = true;
        clientStep(X, msg.who, { t: 'reply', req: msg, res: { http: 0, error: { code: 'network' } } }, viol);
        if (sc.lateOnline) { X.G.needOnline = X.G.needOnline || {}; X.G.needOnline[msg.who] = true; }
        else { clientStep(X, msg.who, { t: 'online' }, viol); }
        return true; } });
    }
  });
  if (S.queue.length) {
    const jid = S.queue[0];
    const job = S.jobs[jid];
    const mine = S.images[job.image].pending && S.images[job.image].pending.job_id === jid;
    out.push({ label: '서버: 작업 ' + jid + (mine ? ' 끝남(done)' : ' 밀림(superseded)'), run: (X) => { Server.finishJob(X.S, 'done'); return true; } });
    if (mine && (W.B.err || 0) > 0) {
      out.push({ label: '서버: 작업 ' + jid + ' 오류로 끝남(error)', run: (X) => {
        X.B.err -= 1;
        const pend = X.S.images[X.S.jobs[X.S.queue[0]].image].pending;
        const done = Server.finishJob(X.S, 'error');
        const sf = (X.S.images[done.image].fails || []).find((x) => x.job_id === done.id);
        X.G.fails.push({ job: done.id, image: done.image, since: pend.since, by: pend.by.slice(), rev: sf ? sf.rev : X.S.images[done.image].rev });
        return true; } });
    }
  }
  return out;
}

function keyOf(W) {
  const net = W.net.map((m) => JSON.stringify(m)).sort();
  return '{"S":' + JSON.stringify(W.S) + ',"C":' + JSON.stringify(W.C) + ',"net":[' + net.join(',') + '],"B":' + JSON.stringify(W.B) + ',"G":' + JSON.stringify(W.G) + '}';
}

function run(sc, opts) {
  const o = Object.assign({ max: 1500000, secs: 110, traces: 2 }, opts || {});
  const t0 = Date.now();
  const index = new Map(); const parent = []; const label = []; const queue = [];
  const violations = {};
  const digest = (s) => crypto.createHash('md5').update(s).digest('base64');
  const push = (W, from, lab) => {
    const key = keyOf(W);
    const d = digest(key);
    if (index.has(d)) { return index.get(d); }
    const idx = parent.length; index.set(d, idx); parent.push(from); label.push(lab); queue.push(key); return idx;
  };
  const traceOf = (idx, extra) => { const steps = []; for (let i = idx; i > 0; i = parent[i]) { steps.push(label[i]); } steps.reverse(); if (extra) { steps.push(extra); } return steps; };
  const note = (kind, idx, extra) => {
    if (!violations[kind]) { violations[kind] = { count: 0, traces: [] }; }
    violations[kind].count += 1;
    if (violations[kind].traces.length < o.traces) { violations[kind].traces.push(traceOf(idx, extra)); }
  };
  push(initial(sc), -1, '처음');
  let head = 0; let quietStates = 0; let terminals = 0; let stopped = '';
  while (head < queue.length) {
    if (parent.length > o.max) { stopped = '상태 한도'; break; }
    if ((head & 255) === 0 && Date.now() - t0 > o.secs * 1000) { stopped = '시간 한도'; break; }
    if (o.stopAtFirst && Object.keys(violations).length) { stopped = '어김을 찾음'; break; }
    const idx = head; const Wstr = queue[head]; const W = JSON.parse(Wstr); queue[head] = null; head += 1;
    let allQuiet = true;
    for (const id of IDS) {
      if (quiet(W, id, sc)) { checkQuiet(W, id, sc, (kind) => note(kind, idx)); } else { allQuiet = false; }
    }
    if (allQuiet) { quietStates += 1; }
    let system = 0;
    for (const e of events(W, sc)) {
      const X = JSON.parse(Wstr);
      const pend = [];
      const ok = e.run(X, (kind) => pend.push(kind));
      if (ok === false) { continue; }
      if (!e.user) { system += 1; }
      push(X, idx, e.label);
      for (const kind of pend) { note(kind, idx, e.label + '   ← 이 걸음에서 어김'); }
    }
    if (system === 0) {
      terminals += 1;
      for (const id of IDS) { if (!quiet(W, id, sc)) { note('멈춤: 더 일어날 일이 없는데 조용하지 않음', idx); } }
    }
  }
  return { name: sc.name, states: parent.length, explored: head, quietStates: quietStates, terminals: terminals, violations: violations, stopped: stopped, ms: Date.now() - t0 };
}

/* 시나리오: clients(화면 이름), budget(화면마다 동작 한도 + err·lose), tick(5초 물음), startAnalyzed, withUndo, lateOnline, loaded.
   m1~m5 는 규칙 파일을 바꾼 사본(mutants.js 의 TWO)으로 돌리는 한도입니다. 바꾸지 않은 sync.js 로 돌리면 어김 0 이어야 합니다 */
const SC = {
  // 화면 하나: 분석 전 사진(되돌린 뒤라 다시 하기 가능) + 오류 1
  'x1-redo-after-error': { clients: ['w1'], startAnalyzed: false, withUndo: true, tick: true, budget: { err: 1, w1: { acts: 3, toggle: 1, analyze: 1, redo: 1 } } },
  // 화면 하나: 분석한 사진에서 되돌리기·다시 하기·모양 단추·[분석] + 오류 1
  'x2-undo-redo-error': { clients: ['w1'], tick: true, budget: { err: 1, w1: { acts: 4, toggle: 1, analyze: 1, undo: 1, redo: 1 } } },
  // 화면 둘: 분석 전 사진, w1 모양 단추+[분석], w2 [분석], 오류 1
  'x3-two-windows-unanalyzed': { clients: ['w1', 'w2'], startAnalyzed: false, tick: true, budget: { err: 1, w1: { acts: 2, toggle: 1, analyze: 1 }, w2: { acts: 1, analyze: 1 } } },
  // 화면 둘: 분석한 사진, 둘 다 모양 단추 하나씩 + 오류 1
  'x4-two-windows-toggle': { clients: ['w1', 'w2'], tick: true, budget: { err: 1, w1: { acts: 1, toggle: 1 }, w2: { acts: 1, toggle: 1 } } },
  // 화면 둘: 분석한 사진, w1 모양 단추·숫자·축척 가운데 둘, w2 모양 단추·축척 가운데 하나
  'x5-two-windows-mixed': { clients: ['w1', 'w2'], tick: true, budget: { w1: { acts: 2, toggle: 1, number: 1, scale: 1 }, w2: { acts: 1, toggle: 1, scale: 1 } } },
  // 화면 둘: w1 모양 단추+내보내기, w2 모양 단추, 오류 1
  'x6-two-windows-export': { clients: ['w1', 'w2'], tick: true, budget: { err: 1, w1: { acts: 2, toggle: 1, export: 1 }, w2: { acts: 1, toggle: 1 } } },
  // 화면 둘, 5초 물음 없음(물음이 없으면 다른 창의 변경을 모르는 것이 정상: I3o 가 나와야 함)
  'x7-two-windows-notick': { clients: ['w1', 'w2'], tick: false, budget: { w1: { acts: 1, toggle: 1 }, w2: { acts: 1, toggle: 1 } } },
  // 화면 둘 + 되돌리기
  'x8-two-windows-undo': { clients: ['w1', 'w2'], tick: true, budget: { w1: { acts: 2, toggle: 1, pick: 1 }, w2: { acts: 1, undo: 1, toggle: 1 } } },
  // 화면 하나: 연결 끊김 2번
  'x9-lost-twice': { clients: ['w1'], tick: true, budget: { lose: 2, w1: { acts: 2, toggle: 1, scale: 1, export: 1 } } },
  'x10-pick-number-scale': { clients: ['w1'], tick: true, budget: { err: 1, w1: { acts: 3, pick: 1, number: 1, scale: 1, toggle: 1 } } },
  // C-1 꼴: 화면 하나, 모양 단추·숫자 + 오류 2
  'y1-c1-two-errors': { clients: ['w1'], tick: true, budget: { err: 2, w1: { acts: 3, toggle: 2, number: 1 } } },
  // 새로 고침: 모양 단추 → F5 → 오류(새 화면이 기다리는 작업을 본 뒤의 오류는 오류 글이 보여야 함)
  'y2-f5-error': { clients: ['w1'], tick: true, budget: { err: 1, w1: { acts: 3, toggle: 1, number: 1, f5: 1, scale: 1 } } },
  // 화면 둘: 한쪽이 빼고 다른 쪽은 모양 단추·숫자(뺀 사진이 남지 않아야 함)
  'y3-two-windows-remove': { clients: ['w1', 'w2'], tick: true, budget: { w1: { acts: 2, toggle: 1, number: 1 }, w2: { acts: 1, remove: 1 } } },
  // 화면 둘: 오류 2, 둘 다 모양 단추(남의 오류 글·옛 오류 글이 보이지 않아야 함)
  'y4-two-windows-two-errors': { clients: ['w1', 'w2'], tick: true, budget: { err: 2, w1: { acts: 1, toggle: 1 }, w2: { acts: 1, toggle: 1 } } },
  // 화면 둘: w1 축척+모양 단추, w2 모양 단추, 오류 1
  'y5-two-windows-scale-error': { clients: ['w1', 'w2'], tick: true, budget: { err: 1, w1: { acts: 2, toggle: 1, scale: 1 }, w2: { acts: 1, toggle: 1 } } },
  // 화면 하나: 숫자 칸 비우기 + 오류
  'y6-clear-error': { clients: ['w1'], tick: true, budget: { err: 1, w1: { acts: 3, toggle: 1, number: 1, clear: 1 } } },
  // 화면 하나: 되돌리기 바로 뒤의 변경(답의 판 번호를 씀) + 다시 하기
  'y7-undo-then-change': { clients: ['w1'], tick: true, budget: { w1: { acts: 3, toggle: 1, undo: 1, redo: 1, number: 1 } } },
  // 화면 둘: F5 와 다른 창
  'y8-two-windows-f5': { clients: ['w1', 'w2'], tick: true, budget: { err: 1, w1: { acts: 2, toggle: 1, f5: 1 }, w2: { acts: 1, toggle: 1 } } },
  'z1-2w-unanalyzed-undo': { clients: ['w1', 'w2'], startAnalyzed: false, tick: true, budget: { w1: { acts: 2, toggle: 1, analyze: 1 }, w2: { acts: 1, undo: 1 } } },
  'z2-2w-undo-error': { clients: ['w1', 'w2'], tick: true, budget: { err: 1, w1: { acts: 2, toggle: 1, number: 1 }, w2: { acts: 2, undo: 1, toggle: 1 } } },
  'z3-2w-lose': { clients: ['w1', 'w2'], tick: true, budget: { lose: 1, err: 1, w1: { acts: 2, toggle: 1, scale: 1 }, w2: { acts: 1, toggle: 1 } } },
  'z3b-2w-lose-late': { clients: ['w1', 'w2'], tick: true, lateOnline: true, budget: { lose: 1, err: 1, w1: { acts: 2, toggle: 1, scale: 1 }, w2: { acts: 1, toggle: 1 } } },
  'z4-1w-lose-late': { clients: ['w1'], tick: true, lateOnline: true, budget: { lose: 2, err: 1, w1: { acts: 3, toggle: 1, number: 1, scale: 1, export: 1, analyze: 1 } } },
  'z5-2w-export-number': { clients: ['w1', 'w2'], tick: true, budget: { err: 1, w1: { acts: 3, number: 1, export: 1, toggle: 1 }, w2: { acts: 1, scale: 1 } } },
  'z6-1w-wide': { clients: ['w1'], tick: true, budget: { err: 2, lose: 1, w1: { acts: 4, toggle: 2, number: 1, undo: 1, redo: 1, analyze: 1, scale: 1 } } },
  'z7-2w-unanalyzed-wide': { clients: ['w1', 'w2'], startAnalyzed: false, tick: true, budget: { err: 1, w1: { acts: 3, toggle: 1, analyze: 1, number: 1 }, w2: { acts: 2, analyze: 1, undo: 1 } } },
  'z8-2w-remove-switch': { clients: ['w1', 'w2'], tick: true, budget: { err: 1, w1: { acts: 3, toggle: 1, number: 1, switch: 1 }, w2: { acts: 2, remove: 1, toggle: 1 } } },
  'z9-1w-unanalyzed-lose-late': { clients: ['w1'], startAnalyzed: false, tick: true, lateOnline: true, budget: { lose: 1, err: 1, w1: { acts: 3, toggle: 1, analyze: 2, number: 1 } } },
  'z10-2w-f5-undo': { clients: ['w1', 'w2'], tick: true, budget: { err: 1, w1: { acts: 3, toggle: 1, f5: 1, number: 1 }, w2: { acts: 1, undo: 1 } } },
  // 두 창이 서로 다른 사진을 봄(서버는 한 장만 메모리에 둠: loaded)
  'z11-2w-steal': { clients: ['w1', 'w2'], tick: true, loaded: true, budget: { err: 1, w1: { acts: 2, toggle: 1, number: 1 }, w2: { acts: 2, switch: 2 } } },
  'z12-2w-steal-both': { clients: ['w1', 'w2'], tick: true, loaded: true, budget: { w1: { acts: 2, toggle: 1, switch: 1 }, w2: { acts: 2, toggle: 1, switch: 1 } } },
  // 변종용 한도(mutants.js TWO 가 글자를 바꾼 규칙 사본으로 돌림. m3 은 바꿔도 어김 0 이어야 하는 '괜찮은 변종')
  // m1: w2 가 다른 사진으로 옮길 수 있음(D7: 줄곧 보고 있는 사진의 남의 작업 오류는 알려도 되므로, 보지 않는 창이 있어야 I5x 가 변종을 잡음)
  'm1-noRelevance': { clients: ['w1', 'w2'], startAnalyzed: false, tick: true, budget: { err: 1, w1: { acts: 2, toggle: 1, analyze: 1 }, w2: { acts: 2, analyze: 1, switch: 1 } } },
  'm2-dropOnHeld': { clients: ['w1'], tick: true, budget: { err: 2, w1: { acts: 3, toggle: 2, number: 1 } } },
  'm3-noHint-ok': { clients: ['w1'], tick: true, budget: { w1: { acts: 3, toggle: 1, undo: 1, redo: 1, number: 1 } } },
  'm4-doneClearsAll': { clients: ['w1', 'w2'], tick: true, budget: { err: 1, w1: { acts: 1, toggle: 1 }, w2: { acts: 1, toggle: 1 } } },
  'm5-noReload': { clients: ['w1', 'w2'], tick: true, loaded: true, budget: { w1: { acts: 1, toggle: 1 }, w2: { acts: 1, switch: 1 } } },
};

function summary(r) {
  const total = Object.keys(r.violations).reduce((s, k) => s + r.violations[k].count, 0);
  return [r.name, '상태 ' + r.states, '펼친 상태 ' + r.explored, '조용한 상태 ' + r.quietStates, '끝 상태 ' + r.terminals, '어김 ' + total, r.ms + 'ms', r.stopped ? '멈춤: ' + r.stopped : '끝까지'].join(' | ');
}

module.exports = { run, SC, initial, events, summary, Client };
if (require.main === module) {
  const args = process.argv.slice(2);
  const arg = (n, d) => { const i = args.indexOf(n); return i >= 0 ? Number(args[i + 1]) : d; };
  const names = args[0] === 'all' ? Object.keys(SC) : args[0].split(',');
  const json = args.indexOf('--json') >= 0;
  for (const name of names) {
    if (!SC[name]) { console.error('모르는 시나리오: ' + name); process.exit(2); }
    const sc = Object.assign({ name: name }, SC[name]);
    const r = run(sc, { max: arg('--max', 1500000), secs: arg('--secs', 110), traces: arg('--traces', 2), stopAtFirst: args.indexOf('--stop-at-first') >= 0 });
    if (json) { console.log(JSON.stringify({ name: r.name, states: r.states, explored: r.explored, quiet: r.quietStates, terminals: r.terminals, ms: r.ms, stopped: r.stopped,
      violations: Object.fromEntries(Object.entries(r.violations).map(([k, v]) => [k, v.count])) })); continue; }
    console.log(summary(r));
    const show = arg('--show', 1);
    for (const kind of Object.keys(r.violations)) {
      console.log('   어김 [' + kind + '] ' + r.violations[kind].count + '곳');
      r.violations[kind].traces.slice(0, show).forEach((t, n) => { if (n) { console.log('      ── 다른 예 ──'); } t.forEach((s, i) => console.log('      ' + (i + 1) + '. ' + s)); });
    }
  }
}
