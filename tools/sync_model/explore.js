'use strict';
/* 모든 순서를 다 돌려 보는 탐색기(BFS, 같은 상태는 한 번만). 설계 기록의 model2/explore.js 를 옮겼습니다.
   세계 = 서버(server_rules.js) + 화면 하나(plantimg/app/static/sync.js 그대로, 또는 옛 규칙 old_rules.js) + 가는 중인 요청들
   + 남은 사용자 동작 수. 화면 규칙에는 진짜 서버의 꼴로 답을 넣습니다(rules.js 의 toWire).
   [단계 4 에서 보탠 것] 검사 I3d(같은 rev 의 더 나중에 물은 답이 보임, D6), I4w(친 숫자가 보내지지 않고 남음, D4),
   I5r(다시 연 사진의 상태를 받지 않아 빼기 전 오류가 늦게 뜸, D1), I7(다른 열기에 보낸 요청이 다시 연 사진에 받아들여짐, D5),
   CF(합류 검사: 같은 사용자 동작·같은 서버 쪽 사건 차례에서 답이 닿는 차례만 다른 길들의 조용한 끝 상태가 같음, D7).
   사건: 수동 값만 고침(value), 작업 보기 404, 사진 읽기 실패, 같은 폴더에 축척 적용(D8). ACC 의 '거절이 있었던 사진의 앞서 보낸
   내 값' 면제는 뺐습니다(D2).
   사건: 사용자 동작, 다른 창의 요청, 요청이 서버에 닿음(srv), 답이 화면에 닿음(rcv), 작업이 끝남(job: done/error),
         묻던 작업의 끝을 화면이 받음(end), 숫자 칸의 0.5초가 지남(timer), 5초 물음(tick), 이어지는 일(cont. 옛 화면만).
   요청은 서로 다른 연결로 가므로 닿는 차례와 답이 오는 차례를 모두 자유롭게 둡니다.
   조용한 상태(그 사진에 서버의 기다리는 작업·줄에 든 작업·가는 중인 요청·0.5초 기다림이 없음)마다 불변식을 봅니다.

   [v2 에서 보탠 것] 검사 I1s(적용된 번호 이하의 칸이 남음), I3v(화면에 보이는 장 = 규칙이 든 장. 명령 view 로 봄),
   I5c(화면의 오류 글 자리 = 규칙이 아는 오류 글), I8(끝남 알림은 작업마다 한 번). 사건: 다시 읽기(reread), 파일이 바뀜,
   내 창의 물체 편집(edit), 다른 창의 되돌리기(otherUndo), 다른 창이 다른 사진을 읽음(steal), 끊김 뒤 따로 오는 online
   (lateOnline), 목록 답이 늦게·뒤바뀌어 옴(listLate). ACC 의 '비운 칸' 면제는 요청을 보낼 때의 것도 봅니다.
   쓰는 법: node explore.js <시나리오 이름|all> [--client new|old] [--max 상태수] [--secs 초] [--json 파일]
   모듈로: require('./explore.js').run(scenario) → {states, edges, terminals, paths, violations: {종류: {count, traces}}} */

const crypto = require('crypto');
const Rules = require('./rules.js');
const Server = Rules.server();
const toWire = Rules.toWire;

const clone = (x) => JSON.parse(JSON.stringify(x));
const DRAFT = 'V';                    // 수동 값 칸에 채워져 있는 값
const SLOTS = ['method', 'value', 'k', 't'];
function slotsOf(Client) { return Client.kind === 'old' ? ['method', 'k', 't'] : SLOTS; }

/* 설정 한 벌을 칸마다 펼침(서버 모형의 given, 화면이 받은 진짜 꼴의 resolved 둘 다 받음) */
function flatSettings(s) { const g = s.given || s.resolved || {}; return { method: s.method, value: s.value === undefined ? null : s.value, k: g.k, t: g.t }; }
function isNew(Client) { return Boolean(Client) && Client.kind === 'new'; }

// 앞 요청이 도는 동안 눌러도 규칙이 줄에 두는 사용자 명령(재수정 1차 func-3. 검사 I3q). 물체 빼기(edit)는 재수정 2차 R1-06 에서
// 보탬: 앞 빼기·되돌리기·다시 하기의 답을 기다리는 동안 누른 것은 줄에 둠(분석·축척이 도는 동안은 예전 그대로 받지 않음)
const QUEUED_T = { undo: '되돌리기', redo: '다시 하기', scale: '축척', edit: '물체 빼기', remove: '목록에서 빼기' };
// I3q 가 보는 줄 항목: 위의 명령과 [재수정 4차] 줄에 선 분석 요청
const QLABEL = Object.assign({ ana: '분석 요청' }, QUEUED_T);
// [재수정 3차] 규칙이 '내보내기 요청의 답을 받음'(exported) 사건을 아는지(고치기 전 규칙은 모르는 사건이면 던짐)
function knowsExported(Client) {
  if (!isNew(Client)) { return false; }
  if (Client.exportedKnown === undefined) {
    try { Client.raw.step(Client.raw.create('probe', null), { t: 'exported' }); Client.exportedKnown = true; } catch (e) { Client.exportedKnown = false; }
  }
  return Client.exportedKnown;
}
// [재수정 3차] 내보내기 요청이 서버에 닿을 때 들어가는 사진(목록에서 빠지지 않은 사진). 진짜 서버는 분석한 사진을 내보내고 나머지는
// 빠진 사진(left_out)으로 적으므로, 사진 묶음이 같으면 그 둘도 같습니다
function exportSet(S) { return Object.keys(S.images).filter((id) => !S.images[id].removed).sort(); }
// [재수정 3차 (ㄹ)] [내보내기]를 누를 때 이미 빼는 중인 사진: 빼기 요청이 가는 중이거나, 규칙이 줄에 둔 빼기(누르기 전에 누른 빼기). 그 빼기가
// 받아들여지면 내보낸 묶음에서 빠지는 것이 맞습니다(화면은 그 사진을 목록에 '빼는 중'으로 보임)
function beingRemoved(W) {
  return W.net.filter((m) => m.kind === 'remove').map((m) => m.id)
    .concat(((W.C && W.C.queue) || []).filter((q) => q.ev.t === 'remove').map((q) => q.id));
}

function initialWorld(sc, Client) {
  const S = Server.newServer({ sync: true, trackLoaded: Boolean(sc.loaded || sc.steal || sc.broken) });
  Server.addImage(S, 'A', sc.startAnalyzed !== false);
  Server.addImage(S, 'B', false);
  const C = Client.create('w1', null, sc.flags);
  const W = {
    S: S, C: C, net: [],
    B: Object.assign({ acts: sc.maxActs }, clone(sc.per || {}), { err: sc.err || 0, other: sc.other || 0, lose: sc.lose || 0,
      otherUndo: sc.otherUndo || 0, steal: sc.steal || 0, changed: sc.changed || 0, lists: sc.lists || 0,
      broken: sc.broken || 0, folder: sc.folder || 0, poll404: sc.poll404 || 0, otherRemove: sc.otherRemove || 0 }),
    G: { tok: 0, received: { A: [], B: [] }, latest: { A: {}, B: {} }, rejected: { A: false, B: false },
      errShown: {}, errVisible: { A: null, B: null }, errSeen: {}, failedMine: [], clicks: 0, outcomes: 0, failSinceClick: false, sentMax: { A: 0, B: 0 }, clickSent: 0,
      removedByMe: {}, touchedByOther: { A: false, B: false },
      appliedToks: { A: [], B: [] }, lostToks: { A: [], B: [] }, cleared: { A: {}, B: {} },
      viewRev: { A: 0, B: 0 }, errText: { A: null, B: null }, doneNoted: {}, jobEpoch: {}, needOnline: false,
      sentToks: { A: [], B: [] }, recvAsk: { A: null, B: null }, rejSeqs: { A: [], B: [] },
      // [재수정 4차] 걸음 도장(I9e·I9s·I3f): 사용자 동작·다른 창 동작마다 1 씩. tokStamp: 설정 값(토큰)을 친 차례. pressVer: 그 차례에
      // 누를 때 화면이 알던 판 번호. otherVers: 다른 창(또는 남의 작업 끝)이 올린 판 번호들
      stamp: 0, tokStamp: {}, pressVer: {}, otherVers: { A: [], B: [] } },
  };
  // 재수정 1차 func-6: '떠난 뒤 거절된 요청'을 적는 것은 사진을 옮기고 분석 요청이 거절될 수 있는(맞지 않는 값, 다른 창이나 내 다른
  // 동작이 판 번호를 올림) 시나리오에서만 합니다. 적으면 상태 수가 늘어 넓은 시나리오의 변종이 한도 안에 잡히지 않습니다(d4c 에서
  // 12.8만 → 16.9만 상태). 적지 않는 시나리오에서 거절 글을 띄우지 않은 되돌림이 생기면 I2 로 드러납니다(말없이 지나가지 않음)
  const per = sc.per || {};
  W.G.trackAway = Boolean(per.switch && (per.bad || per.scale || per.undo || per.redo || per.edit || sc.other || sc.otherUndo || sc.steal));
  // I3k(재수정 2차 R1-04·R1-06): 다른 창이 없는 시나리오에서는 이 화면의 축척·편집·되돌리기·다시 하기가 판 번호 충돌(409
  // version_conflict)로 거절되어 글이 뜨면 안 됩니다(판 번호를 바꾼 것은 이 화면의 앞 요청뿐이므로, 그 답이 늦게 닿은 탓)
  W.G.solo = !(sc.other || sc.otherUndo || sc.steal || sc.otherRemove);
  ACTIVE = Client;
  FLIGHT = Boolean(sc.exportFlight);
  // 처음 상태: 화면이 A 를 골라 읽고 사진 상태를 받은 뒤(가는 요청 없음)
  deliverAll(W, Client, Client.step(W.C, { t: 'select', id: 'A', draft: DRAFT, list: listOf(W.S) }));
  return W;
}

let ACTIVE = null;      // 지금 돌리는 화면 규칙(보낼 때의 화면 설정을 적어 두는 데 씁니다)
let FLIGHT = false;     // [재수정 4차] 이 시나리오에서 내보내기 요청을 가는 중·서버에 닿음·답 세 걸음으로 나누는가(sc.exportFlight)

function listOf(S) {
  const out = {};
  for (const id of Object.keys(S.images)) { if (!S.images[id].removed) { out[id] = S.images[id].analyzed; } }
  return out;
}

/* 명령을 '가는 중인 요청'으로 바꾸고, 알림은 적어 둡니다. 돌려주는 값: 이 걸음에서 오류 글이 보였는지 */
function enqueue(W, cmds, viol) {
  const qBefore = W.G.qPrev || [];                                // 이 걸음 앞의 줄(줄에 섰던 분석이 이 걸음에 나갔는지 봄)
  if (isNew(ACTIVE) && W.C.queue) { checkQueue(W, cmds, viol); }
  let errorShown = false;
  let exportedNow = false;
  for (const cmd of cmds) {
    if (cmd.c === 'http') {
      const m = { phase: 'req', kind: cmd.kind, id: cmd.id, body: cmd.body || null, ctx: cmd.ctx || {} };
      if (cmd._o !== undefined) { m._o = cmd._o; }                 // [재수정 4차] 이 요청을 부른 사용자 동작의 차례(rules.js)
      if ((cmd.kind === 'analyze' || cmd.kind === 'scale') && W.S.images[cmd.id]) { m.openedAtSend = W.S.images[cmd.id].opened; }
      // I3k(재수정 2차): 보낼 때 이미 서버의 판 번호가 앞서 있었음(화면이 앞 요청의 결과를 아직 받지 못함). 보낸 뒤 서버에 닿기 전에
      // 다른 요청이 먼저 닿아 판 번호가 오른 것(서버 쪽 차례가 다름)은 여기에 들지 않습니다
      if (QUEUED_T[cmd.kind] && W.S.images[cmd.id] && m.body && typeof m.body.base_version === 'number'
          && m.body.base_version < W.S.images[cmd.id].version) { m.staleAtSend = true; }
      if (cmd.kind === 'analyze' && m.body && typeof m.body.seq === 'number') { W.G.sentMax[cmd.id] = Math.max(W.G.sentMax[cmd.id] || 0, m.body.seq); }
      // I3h(재수정 3차 R2-04): 받아들인 사진 상태의 되돌리기 기록이 '되돌릴(다시 할) 것 없음'인데 보냄(서버가 409 로 거절해 글이 남음)
      if (isNew(ACTIVE) && (cmd.kind === 'undo' || cmd.kind === 'redo')) {
        const imh = W.C.images[cmd.id];
        const h = imh && imh.snap ? imh.snap.history : null;
        if (h && !h[cmd.kind === 'undo' ? 'can_undo' : 'can_redo']) { viol('I3h 되돌릴(다시 할) 것이 없다고 받은 사진에 ' + QUEUED_T[cmd.kind] + '을(를) 보냄'); }
      }
      if (W.G.trackAway && cmd.kind === 'analyze' && W.C.current !== cmd.id) { m.awaySent = true; }   // 그 사진을 보지 않을 때 보냄(I5a, 재수정 1차 func-6)
      // [재수정 5차 R4-02] 떠나기 전에 친 값만 실은 요청(줄에 서 있다가 돌아온 뒤에 나감)도 떠나기 전에 보낸 요청과 같습니다: 앞 답이
      // 떠나기 앞에 닿았으면 떠나기 전에 나갔을 것이므로, 그 거절 글은 띄우지 않습니다(I5a). 돌아와 친 값이 하나라도 실렸으면 아님
      if (W.G.trackAway && cmd.kind === 'analyze' && W.G.awayToks && W.G.awayToks[cmd.id]) {
        const bt = bodyToks(cmd.body).filter((t) => t !== DRAFT);
        if (bt.length && bt.every((t) => W.G.awayToks[cmd.id].indexOf(t) >= 0)) { m.awaySent = true; }
      }
      if (cmd.kind === 'analyze' && isNew(ACTIVE)) {
        m.shownAtSend = ACTIVE.shownFlat(W.C, cmd.id);
        // [재수정 4차 (나)] 줄에 섰다가 이 걸음에 나간 분석 요청은 줄에 설 때(누를 때) 떠 둔 칸을 싣습니다. 그 뒤에 고른 것(0.5초를 기다리는
        // 숫자, [수동 값]만 고름 등)은 다음 요청이 싣습니다(줄에 서지 않고 그때 나갔을 때와 같게). 그래서 ACC 는 줄에 설 때의 화면과 견줍니다
        if (W.G.anaShown && W.G.anaShown[cmd.id] && qBefore.some((q) => q.id === cmd.id && q.t === 'ana')) {
          m.shownAtSend = clone(W.G.anaShown[cmd.id].shown);
        }
        m.clearedAtSend = clone(W.G.cleared[cmd.id]);          // 보낼 때 사용자가 비워 둔 칸(그 칸은 서버 값을 따름)
        // 보낼 때 서버가 쥐고 있던 작업과, 화면이 든 장에서 기다리던 작업(화면은 이 작업의 설정 위에 보임. 08:50 w6 다시 돌림에서 서버 쪽만으로는 2곳이 남음)
        const pendS = W.S.images[cmd.id].pending;
        const imC = W.C.images[cmd.id];
        const pendC = imC && imC.snap && imC.snap.sync ? imC.snap.sync.pending : null;
        m.pendAtSend = [];
        if (pendS) { m.pendAtSend.push({ job: pendS.job_id, flat: flatSettings(pendS.settings) }); }
        if (pendC && (!pendS || pendC.job_id !== pendS.job_id)) { m.pendAtSend.push({ job: pendC.job_id, flat: flatSettings(pendC.settings) }); }
        if (!m.pendAtSend.length) { delete m.pendAtSend; } else { m.latestAtSend = clone(W.G.latest[cmd.id]); }   // 08:53 보낼 때 사용자가 마지막으로 고른 값
        for (const t of bodyToks(m.body)) { if (W.G.sentToks[cmd.id].indexOf(t) < 0) { W.G.sentToks[cmd.id].push(t); } }
        W.G.sentToks[cmd.id].sort();
      }
      W.net.push(m);
    } else if (cmd.c === 'view') {
      // 화면(app.js)은 이 명령으로만 보이는 사진 정보를 바꿉니다. 옛 장이 다시 보이면 어김
      if (cmd.snap.sync.rev < W.G.viewRev[cmd.id]) { viol('I3v 옛 사진 상태가 화면에 다시 보임'); }
      // I3a(재수정 3차 R2-03): 화면에 넘긴 사진 상태가 규칙이 든 장과 같은 물건이면, 화면이 그 장을 고칠 때(편집 답의 판 번호 등)
      // 규칙의 판 번호·되돌리기 기록이 함께 바뀝니다(늦게 온 답이 규칙을 옛 판으로 되돌림)
      if (isNew(ACTIVE) && W.C.images[cmd.id] && W.C.images[cmd.id].snap === cmd.snap) { viol('I3a 화면에 넘긴 사진 상태가 규칙이 든 장과 같은 물건'); }
      W.G.viewRev[cmd.id] = cmd.snap.sync.rev;
    } else if (cmd.c === 'relist') {
      W.net.push(listMsg(W));                                   // 목록을 다시 물음(서버가 지금 답을 만듦)
    } else if (cmd.c === 'list') {
      // 목록을 그려도 된다는 알림: 모형에서는 할 일이 없습니다
    } else if (cmd.c === 'poll') {
      W.net.push({ phase: 'poll', kind: 'poll', id: cmd.id, job: cmd.job, ctx: cmd.ctx || {} });
    } else if (cmd.c === 'cont') {
      W.net.push({ phase: 'cont', kind: 'cont', id: cmd.id, ctx: cmd.ctx || {} });
    } else if (cmd.c === 'note') {
      if (isNew(ACTIVE) && cmd.what === 'toast' && (cmd.source === 'export-after-running' || cmd.source === 'export-after-line')) {
        // I6t(재수정 3차 R2-05): '분석이 끝나면 이어서 내보냅니다'는 기다리는 사진에 분석(서버의 작업, 가는 분석 요청이나 그 뒤의
        // 사진 정보 물음)이 있을 때만, '앞서 누른 작업이 끝나면…'은 화면이 아는 분석이 없을 때만 맞습니다
        const imt = W.C.images[cmd.id];
        // [재수정 4차 (나)] 그 사진의 줄 뒤에 선 분석 요청(qana)도 곧 나갈 분석입니다
        const known = Boolean(imt && (imt.unsure || (imt.flying || []).length || imt.qana || (imt.snap && imt.snap.sync && imt.snap.sync.pending)));
        const ana = known || Boolean(W.S.images[cmd.id] && W.S.images[cmd.id].pending)
          || W.net.some((m) => m.id === cmd.id && (m.kind === 'analyze' || (m.kind === 'info' && m.ctx && m.ctx.mut)));
        if (cmd.source === 'export-after-running' && !ana) { viol('I6t 분석이 돌지 않는데 분석이 끝나면 내보낸다고 알림'); }
        if (cmd.source === 'export-after-line' && known) { viol('I6t 분석이 도는데 앞서 누른 작업이 끝나면 내보낸다고 알림'); }
      }
      if (cmd.what === 'error') {
        errorShown = true;
        // again: 위 글이 지워져 밑에 남아 있던 같은 글을 다시 띄움(새 글이 아니므로 I5w 의 두 번 셈에 넣지 않음)
        if (cmd.source === 'analyze' && cmd.job) {
          if (!cmd.again) { W.G.errShown[cmd.job] = (W.G.errShown[cmd.job] || 0) + 1; }
          W.G.errVisible[cmd.id] = cmd.job;
        }
        if (cmd.source === 'analyze-request') { W.G.rejected[cmd.id] = true; }
        // I5a(재수정 1차 func-6): 다른 사진을 보는 동안 이 사진의 요청 거절 글을 띄우지 않습니다
        if (isNew(ACTIVE) && cmd.source === 'analyze-request' && cmd.status && W.C.current !== cmd.id) { viol('I5a 다른 사진을 보는 동안 요청 거절 글을 띄움'); }
        if (cmd.source === 'scale' && cmd.id) { W.G.scaleErr = Object.assign({}, W.G.scaleErr, { [cmd.id]: true }); }
        // I3k(재수정 2차 R1-04·R1-06): 이 화면만 바꾸는 사진에서 내 축척·편집 요청이 판 번호 충돌로 거절됨(앞 요청의 답이 늦게 닿아 옛 판 번호를 실음)
        if (isNew(ACTIVE) && W.G.solo && W.G.replyStale && (cmd.source === 'scale' || cmd.source === 'edit') && cmd.status === 409 && cmd.error
            && cmd.error.code === 'version_conflict' && !W.G.touchedByOther[cmd.id]) {
          viol('I3k 이 화면만 바꾸는 사진에서 ' + (cmd.source === 'scale' ? '축척' : '편집') + ' 요청이 판 번호 충돌로 거절됨(앞 답이 늦게 닿은 탓)');
        }
        if (cmd.source === 'export-unsent') { W.G.outcomes += 1; }
        if (cmd.source === 'export-chain') { W.G.chainNoted = true; }   // I6q: 이 걸음에서 이어 내보내기를 글과 함께 그만둠(applyEvent 가 지움)
        if (cmd.source === 'export-chain' && cmd.refused) { W.G.outcomes += 1; }   // 누른 [내보내기]를 오류 때문에 한 번 막음(func-7)
        // I6e(재수정 1차 func-7): 이 오류 글 때문에 [내보내기]를 한 번 막았음(이어 내보내기를 그만둠 포함)
        if (cmd.source === 'export-chain' && cmd.id && W.G.errText[cmd.id]) { W.G.refusedFor = Object.assign({}, W.G.refusedFor, { [cmd.id]: W.G.errText[cmd.id] }); }
        if (isNew(ACTIVE)) {
          if (cmd.source === 'analyze') { W.G.errText[cmd.id] = 'job:' + cmd.job; }
          if (cmd.source === 'analyze-request' && cmd.status !== 0) { W.G.errText[cmd.id] = 'request:' + cmd.status + ':' + (cmd.error ? cmd.error.code : ''); }
          // I5k: 그 글이 처음 뜰 때까지 사용자가 한 동작 수(다시 띄운 글은 처음 뜬 때의 것을 그대로 둠). 분석 오류 글만 적습니다
          // (축척·빼기 오류 글은 다른 자리에 뜨므로, 떠 있는 분석 오류 글의 때를 바꾸지 않음)
          const analysisErr = (cmd.source === 'analyze' && cmd.job) || (cmd.source === 'analyze-request' && cmd.status !== 0);
          if (!cmd.again && analysisErr && W.G.errText[cmd.id]) { if (!W.G.errAct) { W.G.errAct = {}; } W.G.errAct[W.G.errText[cmd.id]] = W.G.userActs || 0; }
        }
      } else if (cmd.what === 'done' && !cmd.clearError) {
        if (cmd.job) { W.G.doneNoted[cmd.job] = (W.G.doneNoted[cmd.job] || 0) + 1; if (W.G.doneNoted[cmd.job] > 1) { viol('I8 같은 작업의 끝남 알림을 두 번 냄'); } }
      } else if (cmd.what === 'done' && cmd.clearError) {
        if (cmd.job) { W.G.doneNoted[cmd.job] = (W.G.doneNoted[cmd.job] || 0) + 1; if (W.G.doneNoted[cmd.job] > 1) { viol('I8 같은 작업의 끝남 알림을 두 번 냄'); } }
        if (isNew(ACTIVE)) { W.G.errText[cmd.id] = null; forgetShown(W, cmd.id); }
        // '끝남'이 분석 오류 글을 지움. 그 사진의 글만 지웁니다. 볼 틈 없이 지워진 것은 '본 것'으로 치지 않으므로,
        // 그 오류로 잃은 값이 있으면 조용한 상태의 I2(말없이 잃음)에서 잡힙니다
        const ids = isNew(ACTIVE) ? [cmd.id] : ['A', 'B'];
        for (const id of ids) {
          const job = W.G.errVisible[id];
          if (!isNew(ACTIVE) && job && !W.G.errSeen[job] && W.G.failedMine.indexOf(job) >= 0) {
            viol('I5 오류 글이 조용해지기 전에 다른 작업의 끝남에 지워짐(사용자가 볼 틈이 없음)');
            W.G.errSeen[job] = true;        // 한 번만 셉니다
          }
          W.G.errVisible[id] = null;
        }
      } else if (cmd.what === 'clear' && cmd.source === 'analyze') {
        // I5k(R15): 분석 오류 글은 그 글이 뜬 뒤의 사용자 동작으로만 지웁니다(0.5초 타이머·사진 옮기기의 밀어 보내기는 그 글이 뜨기 전의
        // 동작이면 지우지 않음). 사진을 목록에서 빼서 지우는 것(gone)은 뺍니다
        if (isNew(ACTIVE) && !cmd.gone && W.G.errText[cmd.id] && W.G.errAct && W.G.errAct[W.G.errText[cmd.id]] === (W.G.userActs || 0)) {
          viol('I5k 오류 글이 뜬 뒤 사용자 동작 없이 지워짐');
        }
        // 사용자가 새 분석을 시작해 오류 글을 지움(사용자의 동작이므로 '본 것'으로 칩니다)
        const ids = isNew(ACTIVE) ? [cmd.id] : ['A', 'B'];
        for (const id of ids) {
          if (W.G.errVisible[id] && cmd.byUser !== false) { W.G.errSeen[W.G.errVisible[id]] = true; }
          W.G.errVisible[id] = null;
        }
        if (isNew(ACTIVE)) { W.G.errText[cmd.id] = null; forgetShown(W, cmd.id); }
      }
    } else if (cmd.c === 'export') {
      // I6e(재수정 1차 func-7): 오류 글이 보이는 채로 누른 [내보내기]는 처음 한 번 막혀야 합니다(이어 내보내기가 그 오류로 그만둘 때와 같게)
      const ec = W.C.current;
      if (isNew(ACTIVE) && W.G.pressing && ec && W.G.errText[ec] && (W.G.refusedFor || {})[ec] !== W.G.errText[ec]) {
        viol('I6e 오류 글이 보이는 채로 처음 누른 내보내기가 나감(이어 내보내기가 그 오류로 그만둘 때와 끝이 다름)');
      }
      // I6u(재수정 2차 R1-02): 줄에 둔 사용자 명령(되돌리기 등)이 남았는데 내보내면, 그 명령이 누르기 전에 보내졌을 때와 내보낸 설정이 다름
      // 빼기는 셈하지 않습니다(누르기 전에 선 빼기는 내보내기가 기다리고, 누른 뒤의 빼기는 잠금이 받지 않음. 재수정 3차 (ㄹ)·5차)
      if (isNew(ACTIVE) && W.C.queue && W.C.queue.some((q) => q.ev.t !== 'remove')) { viol('I6u 줄에 둔 사용자 명령이 남았는데 내보냄'); }
      W.G.outcomes += 1;
      W.G.exports = (W.G.exports || 0) + 1;
      // I6: 보낼 때 이 화면이 보낸 분석이 서버에서 기다리거나, 누른 뒤 내 작업이 오류로 끝났는데 냄(보내는 걸음에서 봅니다)
      {
        const cur = W.C.current;
        const pend = cur ? W.S.images[cur].pending : null;
        if (pend && W.S.jobs[pend.job_id].by === 'w1') { viol('I6 이 화면이 보낸 분석이 서버에서 기다리는 중인데 내보냄'); }
        if (W.G.failSinceClick) { viol('I6 분석이 오류로 끝났는데 이어서 내보냄'); }
      }
      if (knowsExported(ACTIVE) && FLIGHT) {
        // [재수정 4차 R3-08] exportFlight 시나리오: 내보내기 요청도 가는 중 → 서버에 닿음(내보낼 사진·내용을 정함) → 화면이 답을 받음
        // (exported) 세 걸음입니다. 그 사이에 누른 것·닿은 다른 답의 차례를 모두 봅니다(R3-05: POST 가 가는 동안 누른 빼기). 서버에 닿는
        // 걸음은 '정해진' 걸음이라(서버의 작업 끝·다른 창과의 차례는 답의 차례가 아님) 합류(CF)는 내보내기가 나간 길과 나가지 않은 길을
        // 견주지 못합니다. 그래서 다른 시나리오는 예전처럼 내보내기가 나가는 걸음에 서버에 닿고 답합니다(D7-chainDrop 같은 '그만둠'을 CF 로 봄)
        W.net.push({ phase: 'req', kind: 'export', id: null, body: null, ctx: {} });
        continue;
      }
      // [재수정 3차 R2-02] 내보내기 요청은 이 걸음에 서버에 닿아 사진 묶음을 정하고 답합니다(예전처럼 끝 걸음. 그 사이 다른 답이 닿는
      // 차례는 보지 않음). 내보낸 사진 묶음은 보이는 끝 상태(visKey)에 듭니다
      exportArrive(W, viol);
      if (knowsExported(ACTIVE)) { exportedNow = true; }
    }
  }
  if (isNew(ACTIVE) && W.C.queue) { noteAnaShown(W); }
  if (exportedNow) {
    // 내보내기 요청의 답(서버가 사진 묶음을 정함): 규칙이 그 답을 기다리던 빼기를 보냅니다
    const more = ACTIVE.step(W.C, { t: 'exported', list: listOf(W.S) });
    if (enqueue(W, more, viol)) { errorShown = true; }
  }
  return errorShown;
}

/* [재수정 4차 (나)] 줄에 선 분석('ana')이 실을 칸(vals)이 생기거나 바뀐 걸음의 화면(설정)을 적어 둡니다(ACC 가 그 요청이 나갈 때 견줌) */
function noteAnaShown(W) {
  const seen = {};
  for (const q of W.C.queue) {
    if (q.ev.t !== 'ana') { continue; }
    seen[q.id] = true;
    const vals = JSON.stringify(q.vals || {});
    const cur = W.G.anaShown && W.G.anaShown[q.id];
    if (!cur || cur.vals !== vals) {
      W.G.anaShown = Object.assign({}, W.G.anaShown || {});
      W.G.anaShown[q.id] = { vals: vals, shown: ACTIVE.shownFlat(W.C, q.id) };
    }
  }
  for (const id of Object.keys(W.G.anaShown || {})) {
    if (!seen[id]) { W.G.anaShown = Object.assign({}, W.G.anaShown); delete W.G.anaShown[id]; }
  }
}

/* 내보내기 요청이 서버에 닿음: 내보낼 사진 묶음과 그 내용(설정·축척·판 번호)을 정합니다. 보이는 끝 상태(visKey)에 듭니다 */
function exportArrive(W, viol) {
  {
    {
      const got = exportSet(W.S);
      // [재수정 4차 R3-08] 내보낸 내용(사진마다 설정·축척·판 번호)도 적습니다: 같은 사용자 동작 차례면 같아야 합니다
      const what = isNew(ACTIVE) ? got.map((id) => { const i = W.S.images[id]; return id + ':' + JSON.stringify([flatSettings(i.settings), i.scale, i.version, i.analyzed]); }) : got;
      W.G.exported = (W.G.exported || []).concat([what.join('+')]);
      // I6s: 내보낸 사진 묶음이 [내보내기]를 누를 때 목록에 있던 사진과 다름(누른 뒤 뺀 사진이 빠짐). 누를 때 이미 빼는 요청이 가던
      // 사진은 그 빼기가 받아들여졌으면 빠지는 것이 맞습니다
      if (isNew(ACTIVE) && W.G.pressSet) {
        // 다른 창이 뺀 사진은 견주지 않습니다(두 창의 요청이 서버에 닿는 차례는 순서 문제가 아님. 사용자 결정 2026-12-11)
        const want = W.G.pressSet.all.filter((id) => !(W.G.pressSet.going.indexOf(id) >= 0 && W.S.images[id].removed)
          && !(W.G.removedByOther && W.G.removedByOther[id] && W.S.images[id].removed));
        if (want.join('+') !== got.join('+')) { viol('I6s 내보낸 사진 묶음이 누를 때 정한 것과 다름(누른 뒤 뺀 사진)'); }
      }
      delete W.G.pressSet;
      delete W.G.exportPress;
    }
  }
}

function bodyToks(b) {
  const toks = Object.keys((b && b.settings) || {}).map((k) => b.settings[k]);
  if (b && b.method !== undefined) { toks.push(b.method); }
  if (b && b.value !== undefined && b.value !== null) { toks.push(b.value); }
  return toks;
}

/* 목록 물음 하나: 서버가 지금 만든 답(사진마다의 rev, 목록 전체의 rev)과 물을 때의 표(tag) */
function listMsg(W) {
  return { phase: 'list', kind: 'list', id: null, revs: Server.revs(W.S), rev: Server.listRev(W.S), tag: ACTIVE.listTag(W.C), ctx: {} };
}

function deliverAll(W, Client, cmds) {
  // 처음 상태를 만들 때만 씁니다: 가는 요청을 차례대로 다 처리
  enqueue(W, cmds, () => {});
  let guard = 0;
  while (W.net.length && guard < 50) {
    guard += 1;
    const m = W.net.shift();
    if (m.phase === 'req') {
      const res = serve(W, m);
      enqueue(W, Client.step(W.C, { t: 'reply', req: m, res: res, list: listOf(W.S) }), () => {});
      noteAnswer(W, m, res);
    } else if (m.phase === 'cont') {
      enqueue(W, Client.step(W.C, { t: 'cont', ctx: m.ctx, list: listOf(W.S) }), () => {});
    }
  }
}

/* 답 하나를 화면이 받았을 때 적어 둡니다(I3d): 그 사진의 rev 가운데 가장 큰 것과, 그 rev 의 장을 물은 차례 가운데 가장 나중 것 */
function noteAnswer(W, m, res) {
  if (!isNew(ACTIVE) || !m || !m.ctx || m.ctx.ask === undefined || !res) { return; }
  const snap = m.kind === 'info' && res.http === 200 ? res : (res.state && typeof res.state === 'object' ? res.state : null);
  if (!snap || !snap.sync) { return; }
  const im = W.C.images[m.id];
  if (!im || im.gone || m.ctx.epoch !== im.epoch) { return; }
  const r = W.G.recvAsk[m.id];
  const rev = snap.sync.rev;
  // 모형의 가정 지킴: '읽혀 있음'을 따라가지 않으면 서버의 사진 상태는 rev 가 늘 때만 바뀝니다(canonAsks 가 기대는 것). 답이 든 rev 가
  // 지금 서버의 rev 와 같으면 지금 서버가 줄 답과도 같아야 합니다
  if (!W.S.opts.trackLoaded && W.S.images[m.id] && W.S.images[m.id].rev === rev && W.S.images[m.id].opened === snap.sync.opened) {
    const now = toWire(Server.info(W.S, m.id));
    const strip = (x) => JSON.stringify(Object.assign({}, x, { http: undefined }));
    if (strip(now) !== strip(snap)) { throw new Error('rev 가 같은데 서버의 사진 정보가 바뀜: ' + m.id + '/' + rev); }
  }
  if (!r || r.epoch !== im.epoch || rev > r.rev) { W.G.recvAsk[m.id] = { epoch: im.epoch, rev: rev, ask: m.ctx.ask }; }
  else if (rev === r.rev && m.ctx.ask > r.ask) { r.ask = m.ctx.ask; }
}

/* 요청 하나를 서버가 처리합니다. 화면에는 진짜 서버의 꼴로 돌려줍니다 */
function serve(W, m, viol) { return toWire(serveModel(W, m, viol)); }

function serveModel(W, m, viol) {
  const S = W.S;
  if (m.kind === 'analyze') {
    // 옛 규칙은 수동 방법을 'M' 으로 적습니다. 서버에는 진짜 이름으로 넣습니다
    if (m.body && typeof m.body.method === 'string' && m.body.method[0] === 'M') { m.body = Object.assign({}, m.body, { method: 'manual' }); }
    const res = Server.analyze(S, m.id, m.body);
    if (res.status === 202 && viol && m.openedAtSend !== undefined && S.images[m.id].opened !== m.openedAtSend) {
      viol('I7 다른 열기(빼기 전)에 보낸 분석 요청이 다시 연 사진에 받아들여짐');
    }
    if (res.status === 202) {
      S.jobs[res.job_id].by = 'w1';
      if (m.ctx && m.ctx.epoch !== undefined) { W.G.jobEpoch[res.job_id] = m.ctx.epoch; }
      // ACC: 받아들인 요청의 설정이, 그 요청을 보낼 때 화면에 보이던 설정과 같은가(다른 창·되돌리기·사용자가 비운 칸은 뺌)
      if (viol && m.shownAtSend && !W.G.touchedByOther[m.id] && !W.G.undone && !W.G.netLost && !W.G.removedEver) {
        const got = flatSettings(S.images[m.id].pending.settings);
        for (const slot of SLOTS) {
          // 면제는 '보이던 값이 사용자가 마지막으로 고른 값이 아닐 때'만(그 값은 뒤에 고른 값이 거절돼 드러난 옛 값). 마지막으로 고른 값이면 변종
          // rejectDropsAll 처럼 말없이 잃는 것이므로 잡아야 합니다(08:52 explore_fix2 로 그 변종의 어김이 0 이 된 것을 보고 좁힘)
          if (m.pendAtSend && m.pendAtSend.some((p) => S.jobs[p.job] && S.jobs[p.job].status === 'error' && m.shownAtSend[slot] === p.flat[slot]
                && m.latestAtSend && m.latestAtSend[slot] !== m.shownAtSend[slot])) { continue; }
          if (got[slot] !== m.shownAtSend[slot] && !W.G.cleared[m.id][slot] && !(m.clearedAtSend && m.clearedAtSend[slot])) {
            viol('ACC 받아들인 설정이 보낼 때의 화면과 다름(' + slot + ')'); break;
          }
        }
      }
      const toks = bodyToks(m.body);
      for (const t of toks) { if (W.G.received[m.id].indexOf(t) < 0) { W.G.received[m.id].push(t); } }
      W.G.received[m.id].sort();
    }
    return res;
  }
  if (m.kind === 'scale') {
    const res = Server.setScale(S, m.id, m.body);
    if (res.status === 200 && res.job_id && viol && m.openedAtSend !== undefined && S.images[m.id].opened !== m.openedAtSend) {
      viol('I7 다른 열기(빼기 전)에 보낸 축척 요청이 다시 연 사진에 받아들여짐');
    }
    if (res.status === 200 && res.job_id) { S.jobs[res.job_id].by = 'w1'; }
    return res;
  }
  if (m.kind === 'info') { return Server.info(S, m.id); }
  if (m.kind === 'load') {
    const res = Server.load(S, m.id, m.body, m.broken ? { broken: true } : undefined);
    if (res.status === 200 && res.notice === 'changed') { W.G.undone = true; }      // 파일이 바뀌어 앞 분석을 지움(적용됐던 값은 되돌린 것과 같음)
    return res;
  }
  if (m.kind === 'remove') { return Server.removeImage(S, m.id); }
  if (m.kind === 'undo') { return Server.undo(S, m.id, m.body.base_version, m.body.client); }
  if (m.kind === 'redo') { return Server.redo(S, m.id, m.body.base_version, m.body.client); }
  if (m.kind === 'edit') { return Server.edit(S, m.id, m.body.base_version, m.body.client); }
  throw new Error('모르는 요청 ' + m.kind);
}

/* 물은 차례(ctx.ask, vask, asks)는 사진마다 서로의 크기만 뜻이 있습니다(D6: 더 나중에 물은 답만 보임). 같은 크기 차례를 지키며
   1, 2, … 로 다시 매겨, 요청을 낸 차례만 다르고 뜻이 같은 상태를 한 번만 펼칩니다(규칙의 판정은 크기 비교뿐이라 바뀌지 않음) */
function canonAsks(W) {
  // 서버가 사진의 '읽혀 있음'을 따라가지 않는 시나리오에서는 같은 rev 의 사진 정보가 늘 같으므로(noteAnswer 가 지킴) 물은
  // 차례가 보이는 것을 바꿀 수 없습니다. 그때는 차례를 모두 0 으로 두어 상태 수를 늘리지 않습니다
  if (!W.S.opts.trackLoaded) {
    for (const id of Object.keys(W.C.images || {})) {
      const im = W.C.images[id];
      if (im.asks !== undefined) { im.asks = 0; im.vask = 0; }
    }
    for (const m of W.net) { if (m.ctx && m.ctx.ask !== undefined) { m.ctx.ask = 0; } }
    if (W.G.recvAsk) { for (const id of Object.keys(W.G.recvAsk)) { if (W.G.recvAsk[id]) { W.G.recvAsk[id].ask = 0; } } }
    return;
  }
  for (const id of Object.keys(W.C.images || {})) {
    const im = W.C.images[id];
    if (im.asks === undefined) { continue; }
    const vals = new Set([im.vask || 0, im.asks]);
    for (const m of W.net) { if (m.id === id && m.ctx && m.ctx.ask !== undefined) { vals.add(m.ctx.ask); } }
    const r = W.G.recvAsk && W.G.recvAsk[id];
    if (r) { vals.add(r.ask); }
    const sorted = Array.from(vals).sort((a, b) => a - b);
    const rank = new Map(sorted.map((v, i) => [v, v === 0 ? 0 : (sorted[0] === 0 ? i : i + 1)]));
    im.vask = rank.get(im.vask || 0);
    im.asks = rank.get(im.asks);
    for (const m of W.net) { if (m.id === id && m.ctx && m.ctx.ask !== undefined) { m.ctx.ask = rank.get(m.ctx.ask); } }
    if (r) { r.ask = rank.get(r.ask); }
  }
}

/* [재수정 4차] 걸음 도장은 서로의 크기만 뜻이 있습니다(I9e·I9s·I3f 는 크기 비교뿐). 아직 쓰일 도장(줄 항목·가는 요청·걸린 내보내기·
   남은 설정 값)만 남기고 1, 2, … 로 다시 매겨, 누른 차례만 다르고 뜻이 같은 상태를 한 번만 펼칩니다 */
function canonStamps(W) {
  const G = W.G;
  if (G.stamp === undefined) { return; }
  const text = JSON.stringify(W.C) + JSON.stringify(W.net);
  const tok = {};
  for (const t of Object.keys(G.tokStamp)) { if (text.indexOf('"' + t + '"') >= 0) { tok[t] = G.tokStamp[t]; } }
  const used = new Set();
  for (const q of W.C.queue || []) { if (q._s !== undefined) { used.add(q._s); } }
  for (const m of W.net) { if (m._o !== undefined) { used.add(m._o); } }
  if (G.exportPress !== undefined) { used.add(G.exportPress); }
  for (const t of Object.keys(tok)) { used.add(tok[t]); }
  const pv = {};
  for (const k of Object.keys(G.pressVer)) { if (used.has(Number(k))) { pv[k] = G.pressVer[k]; } }
  const sorted = Array.from(used).sort((a, b) => a - b);
  const rank = new Map(sorted.map((v, i) => [v, i + 1]));
  for (const q of W.C.queue || []) { if (q._s !== undefined) { q._s = rank.get(q._s); } }
  for (const m of W.net) { if (m._o !== undefined) { m._o = rank.get(m._o); } }
  if (G.exportPress !== undefined) { G.exportPress = rank.get(G.exportPress); }
  G.tokStamp = {};
  for (const t of Object.keys(tok).sort()) { G.tokStamp[t] = rank.get(tok[t]); }
  G.pressVer = {};
  for (const k of Object.keys(pv).sort((a, b) => a - b)) { G.pressVer[rank.get(Number(k))] = pv[k]; }
  // 다른 창이 올린 판은 남은 '누를 때의 판' 가운데 가장 작은 것보다 큰 것만 쓰입니다
  const lo = Math.min(Infinity, ...Object.keys(G.pressVer).map((k) => G.pressVer[k].v));
  for (const id of Object.keys(G.otherVers)) { G.otherVers[id] = G.otherVers[id].filter((v) => v > lo); }
  G.stamp = sorted.length;
}

/* 상태의 열쇠: 가는 중인 요청은 차례가 뜻이 없으므로 정렬합니다. 돌려주는 글은 그대로 JSON.parse 하면 같은 세계가 됩니다 */
function keyOf(W) {
  const net = W.net.map((m) => JSON.stringify(m)).sort();
  return '{"S":' + JSON.stringify(W.S) + ',"C":' + JSON.stringify(W.C) + ',"net":[' + net.join(',') + '],"B":' +
    JSON.stringify(W.B) + ',"G":' + JSON.stringify(W.G) + '}';
}

function quiet(W, id, Client, sc) {
  const S = W.S;
  const img = S.images[id];
  if (img.pending) { return false; }
  if (S.queue.some((j) => S.jobs[j].image === id)) { return false; }
  if (W.net.some((m) => m.id === id || m.phase === 'list')) { return false; }
  if (W.C.wait === id) { return false; }
  if (W.G.needOnline) { return false; }
  if (sc.tick && tickCmds(W, Client).some((c) => c.id === id)) { return false; }
  return true;
}

/* 화면만 보고 아는 조용함: 그 사진의 도는 표시가 없고, 이 화면이 보낸 요청(끝난 작업을 묻는 것은 빼고)이 가는 중이
   아니며, 0.5초 기다림이 없음. 오류 글이 이 상태에서 한 번이라도 보였으면 '사용자가 볼 수 있었다'고 칩니다. */
function uiQuiet(W, id, Client) {
  if (Client.indicators(W.C, id).running || W.C.wait === id) { return false; }
  return !W.net.some((m) => m.id === id && m.phase !== 'poll');
}

/* 지금 5초 물음을 넣으면 할 일(요청·알림)이 있는지. 목록을 그리라는 명령(list)은 일로 치지 않습니다 */
function tickCmds(W, Client) {
  return Client.step(clone(W.C), { t: 'tick', revs: Server.revs(W.S) }).filter((c) => c.c === 'http' || c.c === 'note');
}

/* 조용한 상태에서 보는 불변식 */
function checkQuiet(W, id, Client, sc, viol) {
  const S = W.S;
  const img = S.images[id];
  const C = W.C;
  if (img.removed) { return; }
  const toks = Client.overlayTokens(C, id);
  if (img.analyzed) {
    for (const t of toks) {
      if (W.G.appliedToks[id].indexOf(t) >= 0) { viol('I1 서버에 적용된 변경이 overlay 로 남음(표 흐림·[분석]·목록 ↻)'); break; }
      if (sc.oldI1 && W.G.received[id].indexOf(t) >= 0) { viol('I1r 서버가 받은 적 있는 변경이 overlay 로 남음'); break; }
      if (!(sc.flags && sc.flags.keepOnFail) && W.G.lostToks[id].indexOf(t) >= 0 && W.G.received[id].indexOf(t) >= 0) {
        viol('I1f 분석한 사진에서 오류로 버려진 변경이 되돌려지지 않고 남음'); break;
      }
    }
  }
  if (isNew(Client)) {
    // I1s: 서버가 '적용했다'고 알린 번호(applied[me]) 이하의 변경이 조용한 상태에 ov 로 남아 있음
    const im0 = C.images[id];
    const appliedMe = (img.applied || {})[C.me] || 0;
    if (im0 && !im0.gone) {
      for (const slot of Object.keys(im0.ov)) { if (im0.ov[slot].seq <= appliedMe) { viol('I1s 적용된 번호 이하의 변경이 보낼 설정으로 남음'); break; } }
      // I8: 내 요청이 실린 분석이 끝났고 그 장을 받았는데 끝남 알림이 없었음
      if (img.done && img.done.by.indexOf(C.me) >= 0 && im0.snap && im0.rev >= img.done.rev && !W.G.doneNoted[img.done.job_id]) {
        viol('I8 내 분석이 끝났는데 끝남 알림이 없음');
      }
    }
  }
  const ind = Client.indicators(C, id);
  if (ind.running) { viol('I4 서버에 기다리는 작업이 없는데 따라가는 표시가 남음'); }
  if (C.current === id && Client.viewReady(C)) {
    const sh = Client.shownFlat(C, id);
    const truth = flatSettings(img.settings);
    for (const slot of slotsOf(Client)) {
      const ov = Client.overlaySlot(C, id, slot);
      const want = ov !== undefined ? ov : truth[slot];
      if (!sh || sh[slot] !== want) {
        viol(W.G.touchedByOther[id] ? 'I3o 다른 창이 바꾼 설정을 가만히 있던 화면이 모름' : 'I3 화면의 설정이 서버의 설정 + 받지 않은 변경과 다름');
        break;
      }
    }
    if (isNew(Client) && W.G.viewRev[id] !== Client.revOf(C, id)) { viol('I3v 화면에 보이는 사진 상태가 규칙이 든 장과 다름'); }
    // I3d(D6): 받은 장 가운데 가장 새 rev 의 것을 보이는데, 그 rev 의 더 나중에 물은 답이 아니라 먼저 물은 답이 보임
    if (isNew(Client)) {
      const r = W.G.recvAsk[id];
      const imd = C.images[id];
      if (r && imd && r.epoch === imd.epoch && r.rev === imd.rev && imd.vask < r.ask) { viol('I3d 같은 rev 의 더 나중에 물은 답이 아니라 먼저 물은 답이 보임'); }
    }
    // I3L: 서버가 이 사진을 메모리에 두고 있지 않다는 답을 믿고도 다시 읽지 않은 채 조용해지면 어김
    if (isNew(Client) && id === C.current && Client.viewReady(C) && !Client.loadedOf(C)) { viol('I3L 읽히지 않은 사진인 줄 알면서 다시 읽지 않음'); }
    if (sc.checkSync !== false) {
      const k = Client.knows(C, id);
      if (!k || k.version !== img.version) { viol(W.G.touchedByOther[id] ? 'I3o 다른 창이 올린 판 번호를 가만히 있던 화면이 모름' : 'I3b 화면이 아는 판 번호가 서버와 다름'); }
    }
  }
  for (const job of W.G.failedMine) {
    if (S.jobs[job].image !== id) { continue; }
    // 그 요청을 보낸 뒤 사용자가 그 사진을 목록에서 뺐으면(받지 않은 변경을 스스로 버림) 오류 글을 요구하지 않습니다(계획 14장)
    // 다시 연 사진의 상태를 받은 뒤에는 빼기 전에 보낸 작업의 오류도 한 번 알려야 합니다(D1. 받기 전은 I5r 이 봄)
    if (isNew(Client) && W.G.jobEpoch[job] !== undefined && W.G.jobEpoch[job] !== Client.epochOf(C, id)) {
      const im5 = C.images[id];
      if (!im5 || im5.gone || !im5.snap) { continue; }
    }
    const n = W.G.errShown[job] || 0;
    if (n === 0) { viol('I5 화면이 보낸 작업이 오류로 끝났는데 오류 글이 보이지 않음'); }
    if (n > 1) { viol('I5w 같은 작업의 오류 글을 두 번 씀(약한 어김)'); }
  }
  // 끝 상태로 보는 I2: 사용자가 마지막으로 고른 값이 서버에도, 보낼 설정에도 없는데 오류 글을 볼 틈이 없었음
  if (img.analyzed && !W.G.touchedByOther[id] && !W.G.undone) {
    const truth = flatSettings(img.settings);
    for (const slot of Object.keys(W.G.latest[id])) {
      const tok = W.G.latest[id][slot];
      if (truth[slot] === tok || Client.overlaySlot(C, id, slot) === tok) { continue; }
      const explained = W.G.rejected[id] || awayRejected(W, id) || W.G.failedMine.some((job) => S.jobs[job].image === id && W.G.errSeen[job]);
      if (!explained) { viol('I2 고른 값이 서버에도 보낼 설정에도 없는데 오류 글이 없음(말없이 잃음)'); break; }
    }
  }
  if (!img.analyzed && !W.G.rejected[id] && !W.G.undone) {      // 되돌려서 분석 전이 된 사진은 뺍니다(적용됐다가 사용자가 되돌린 값)
    for (const slot of Object.keys(W.G.latest[id])) {
      if (Client.overlaySlot(C, id, slot) !== W.G.latest[id][slot]) { viol('I5b 분석하지 못한 사진의 고른 설정이 사라짐'); break; }
    }
  }
  if (C.exportAfter && C.exportAfter.id === id) { viol('I6 조용한데 이어서 내보내기가 남음'); }
  if (isNew(Client)) {
    // I5r(D1): 다시 연 사진(화면이 다시 고름)의 상태를 한 번도 받지 않은 채 조용해져, 빼기 전에 보낸 분석의 오류가 알려지지 않음
    const imr = C.images[id];
    if (imr && !imr.gone && !imr.snap && imr.rev > 0 && W.G.failedMine.some((job) => S.jobs[job].image === id && !W.G.errShown[job])) {
      viol('I5r 다시 연 사진의 상태를 받지 않아 빼기 전에 보낸 분석의 오류가 알려지지 않음');
    }
    // I4w(D4): 규칙이 0.5초 뒤 보내기로 한 숫자·수동 값이 한 번도 보내지지 않고 받지 않은 변경으로 남음
    // 다만 사용자가 그 뒤에 [수동 값]만 골라 규칙이 값을 기다리는 중이면(R16: 값 없는 수동은 보낼 수 없음) 받지 않은 변경으로 보이며
    // 기다리는 것이므로 어김이 아닙니다
    const waitsValue = Client.overlaySlot(C, id, 'method') === 'manual' && Client.overlaySlot(C, id, 'value') === undefined;
    for (const tok of waitsValue ? [] : (W.G.mustSend || {})[id] || []) {
      const slot = tok[0] === 'V' ? 'value' : 't';
      if (Client.overlaySlot(C, id, slot) === tok && W.G.sentToks[id].indexOf(tok) < 0 && C.wait !== id) {
        viol('I4w 0.5초 뒤 보내기로 한 값이 보내지지 않고 남음'); break;
      }
    }
  }
}

/* 합류 검사(D7)가 견주는 '보이는 끝 상태': 지금 사진, 사진마다 보이는 설정(지금 사진만)·받지 않은 변경·도는 표시·표 흐림·목록 상태·
   떠 있는 오류 글이 어느 작업(또는 어느 거절)의 것인지, 내보내기가 몇 번 나갔는지 */
function visKey(W, Client) {
  const C = W.C;
  // [재수정 4차 짝 시험] 다른 창이 바꾼 사진의 내보낸 내용은 견주지 않습니다(사진 묶음은 견줌): 그 내용은 다른 창의 변경(또는 그 작업의
  // 끝)과 이 화면의 내보내기 요청이 서버에 닿는 차례로 정해지며, 두 창의 서버 차례가 다른 것은 순서 문제가 아닙니다(사용자 결정 2026-12-11)
  // [재수정 5차 R3-08] 다른 창이 목록에서 뺀 사진은 묶음에 들었는지도 견주지 않습니다: 그 빼기와 이 화면의 내보내기 요청 가운데 어느 것이
  // 서버에 먼저 닿았는지로 정해집니다(I6s 와 같은 까닭. 짝 시험 p-running-toggle-export+otherRemove1 이 찾음)
  const touched = W.G.touchedByOther || {};
  const goneByOther = W.G.removedByOther || {};
  const exported = (W.G.exported || []).map((s) => s.split('+').filter((p) => {
    const id = p.indexOf(':') > 0 ? p.slice(0, p.indexOf(':')) : p;
    return !goneByOther[id];
  }).map((p) => {
    const id = p.indexOf(':') > 0 ? p.slice(0, p.indexOf(':')) : p;
    return touched[id] ? id + ':(다른 창이 바꾼 사진)' : p;
  }).join('+'));
  const o = { cur: C.current, ready: Client.viewReady(C), exports: W.G.exports || 0, exported: exported, img: {} };
  for (const id of ['A', 'B']) {
    if (W.S.images[id].removed) { o.img[id] = 'removed'; continue; }
    const im = C.images[id];
    const si = W.S.images[id];
    o.img[id] = {
      // [재수정 5차 R3-06·R4-05] 서버가 받아들인 편집·되돌리기의 끝(되돌리기·다시 하기 기록의 깊이). 모형의 물체 빼기는 뺀 물체를 들지
      // 않으므로, 표에 보이는 '뺀 물체'와 되돌리기 결과는 이것으로 견줍니다. 다른 창이 바꾼 사진도 견줍니다: 줄 명령이 서버에 닿는 걸음과
      // 다른 창의 걸음은 정해진 걸음이라(합류는 그 차례가 같은 길만 견줌) 달라지는 것은 이 화면이 답을 받은 차례뿐입니다
      hist: [si.undo.length, si.redo.length],
      shown: C.current === id && Client.viewReady(C) ? Client.shownFlat(C, id) : null,
      ov: Client.overlayTokens(C, id).slice().sort(),
      ind: Client.indicators(C, id),
      // [재수정 5차] 사진 상태의 status 는 지금 보는 사진만 보입니다(정보 칸). 목록의 표시는 목록 답(/api/state)으로 그리므로(app.js
      // applyState) 다른 사진의 사진 상태를 받았는지는 보이지 않습니다. 읽기만 하는 요청이 서버에 닿는 걸음을 자유롭게 둔 뒤, 다른 사진의
      // 읽기 답이 옮기기 앞에 닿아 그 사진 정보를 물었는지만 다른 길이 이것으로 갈렸습니다(r6: B 의 status null 대 'ready')
      list: C.current === id && im && im.snap && !im.gone ? im.snap.status : null,
      err: W.G.errText[id] || null,
    };
  }
  return JSON.stringify(o);
}
function mustSend(X, id, tok) {
  if (!X.G.mustSend) { X.G.mustSend = { A: [], B: [] }; }
  X.G.mustSend[id].push(tok);
}

/* 화면의 한 걸음 앞뒤로 보는 것: 받지 않은 변경을 말없이 버렸는지(I2) */
function checkSilentDrop(W, before, Client, exemptSlots, errorShown, viol) {
  for (const id of ['A', 'B']) {
    const after = Client.overlayTokens(W.C, id);
    for (const t of before[id]) {
      if (after.indexOf(t) >= 0) { continue; }
      if (!isNew(ACTIVE) && W.G.received[id].indexOf(t) >= 0) { continue; }
      // 최종안: '받은 적 있음'으로는 면제하지 않습니다. 서버에 적용된 적이 있거나, 지금 서버가 쥐고 있거나(기다리는 요청),
      // 다른 창이 그 사진을 건드렸을 때만(덮임) 말없이 지워도 됩니다
      if (W.G.appliedToks[id].indexOf(t) >= 0) { continue; }
      if (W.S.images[id].pending && Object.values(flatSettings(W.S.images[id].pending.settings)).indexOf(t) >= 0) { continue; }
      if (W.G.touchedByOther[id]) { continue; }
      if (W.G.removedByMe[id]) { continue; }                 // 사용자가 그 사진을 목록에서 뺌
      if (exemptSlots && exemptSlots.id === id && exemptSlots.toks.indexOf(t) >= 0) { continue; }
      if (errorShown) { continue; }
      // [D2] 새 규칙은 받아들여지지 않은 요청의 칸을 '아직 받아들여질 수 있는 내 더 옛 값'으로 되돌립니다. 그 옛 값을 사용자가 이미 더 새
      // 값으로 바꿨으면(그 칸의 마지막 값이 아님) 그 옛 값이 나중에 ov 에서 빠지는 것은 잃음이 아닙니다. 마지막 값은 끝 상태의 I2 가 봄
      if (isNew(ACTIVE) && W.G.latest[id][tokSlot(t)] !== undefined && W.G.latest[id][tokSlot(t)] !== t) { continue; }
      // 거절 오류 글을 본 사진에서, 거절된 요청이 실었던 값을 되돌림(D3: 더 새 거절의 글이 먼저 떴으면 옛 거절은 글 없이 되돌림)
      if (isNew(ACTIVE) && (W.G.rejected[id] || awayRejected(W, id)) && W.G.rejToks && (W.G.rejToks[id] || []).indexOf(t) >= 0) { continue; }
      viol('I2 서버가 받지 않은 변경을 말없이 버림');
      return;
    }
  }
}

/* 재수정 1차 func-6: 그 사진에 보낸 뒤 사용자가 그 사진을 떠난(또는 보지 않을 때 보낸) 요청이 거절됨. 규칙은 그 거절 글을 띄우지 않고
   (떠나기 전에 뜬 거절 글은 사진을 옮길 때 지워지므로 끝이 같게) 칸만 되돌립니다. 그래서 거절 글이 뜬 사진처럼 그 요청이 실었던 값의
   되돌림을 '말없이 잃음(I2)'으로 치지 않습니다 */
function awayRejected(W, id) {
  return ((W.G.rejSeqs || {})[id] || []).some((r) => r.away);
}

/* 사용자가 그 사진을 떠남: 가는 중인(답을 아직 받지 않은) 그 사진의 분석 요청과 이미 받은 거절에 '떠났음'을 적습니다(I5a·I2) */
function markLeft(X, id) {
  if (!X.G.trackAway) { return; }
  for (const m of X.net) {
    if (m.kind === 'analyze' && m.id === id && !m.awaySent) { m.awaySent = true; }
  }
  // [재수정 5차 R4-02] 떠날 때 아직 보내지 않은(줄에 섰거나 기다리는) 값: 그 값만 실어 나중에 나가는 요청도 떠나기 전의 것입니다
  const pend = ACTIVE.overlayTokens(X.C, id);
  if (pend.length) {
    const was = (X.G.awayToks && X.G.awayToks[id]) || [];
    const merged = Array.from(new Set(was.concat(pend))).sort();
    X.G.awayToks = Object.assign({}, X.G.awayToks || {}, { [id]: merged });
  }
  if (X.G.rejSeqs[id].some((r) => !r.away)) { X.G.rejSeqs[id] = X.G.rejSeqs[id].map((r) => ({ seq: r.seq, away: true })); }
}

/* 오류 글이 지워짐: 그 글에 딸린 '한 번 막음' 기록도 지웁니다(func-7. 같은 글자의 새 거절이 오면 다시 한 번 막아야 함) */
function forgetShown(W, id) {
  if (W.G.refusedFor && W.G.refusedFor[id]) { const r = Object.assign({}, W.G.refusedFor); delete r[id]; W.G.refusedFor = r; }
}

/* 토큰의 칸(K: 모양 단추 k, T·X: 숫자 칸 t, V: 수동 값 value, 그 밖: method) */
function tokSlot(t) {
  const c = String(t)[0];
  return c === 'K' ? 'k' : (c === 'T' || c === 'X') ? 't' : c === 'V' ? 'value' : 'method';
}

function overlaySnapshot(W, Client) { return { A: Client.overlayTokens(W.C, 'A'), B: Client.overlayTokens(W.C, 'B') }; }

/* 받은 변경이 도는 동안 그 값이 보이는지(깜박임. 어김으로 세지 않고 수만 셉니다) */
function flickers(W, Client) {
  const C = W.C;
  const id = C.current;
  if (!id || !Client.viewReady(C)) { return false; }
  const img = W.S.images[id];
  const sh = Client.shownFlat(C, id);
  if (!sh) { return false; }
  const held = flatSettings(img.pending ? img.pending.settings : img.settings);
  for (const slot of Object.keys(W.G.latest[id])) {
    const tok = W.G.latest[id][slot];
    if (held[slot] === tok && sh[slot] !== tok) { return true; }
  }
  return false;
}

/* I3q(재수정 1차 func-3 뒤따름): 규칙의 줄(C.queue)에서 빠진 사용자 명령은 이 걸음에 보냈거나, 그 사진이 목록에서 빠졌거나,
   막힘이 풀렸는데 되돌릴(다시 할) 것이 없어 버린 것이어야 합니다. 다른 사진으로 옮겼다고 버리면, 앞 작업의 끝이 옮기기 앞에 화면에
   닿았는지에 따라 보내기도 하고 버리기도 해 끝이 달라집니다(서버 쪽 사건이 달라지므로 합류 검사 CF 로는 묶이지 않아 따로 봅니다) */
function checkQueue(W, cmds, viol) {
  const prev = W.G.qPrev || [];                         // 지난 걸음 끝의 줄: [{id, t, epoch(그때 그 사진의 빼기 세대)}]
  // [재수정 4차] 줄에 선 분석 요청('ana')도 봅니다(보내면 분석 요청). [재수정 5차] 내보내기 울타리 동안 누른 것은 줄에 두지 않고 받지
  // 않으므로(잠금) 미뤄 둔 항목은 없습니다
  const now = W.C.queue.filter((q) => QLABEL[q.ev.t]).map((q) => ({ id: q.id, t: q.ev.t, epoch: W.C.images[q.id] ? W.C.images[q.id].epoch : null }));
  const count = (list) => { const m = {}; for (const q of list) { const k = q.id + '|' + q.t; m[k] = (m[k] || 0) + 1; } return m; };
  const before = count(prev);
  const after = count(now);
  const sent = {};
  const sentFor = {};
  for (const c of cmds) {
    if (c.c === 'http' && QUEUED_T[c.kind]) { const k = c.id + '|' + c.kind; sent[k] = (sent[k] || 0) + 1; sentFor[c.id] = true; }
    if (c.c === 'http' && c.kind === 'analyze') { const k = c.id + '|ana'; sent[k] = (sent[k] || 0) + 1; if (c._q) { sentFor[c.id] = true; } }
  }
  for (const k of Object.keys(before)) {
    const left = before[k] - (after[k] || 0) - (sent[k] || 0);
    if (left <= 0) { continue; }
    const id = k.slice(0, k.indexOf('|'));
    const t = k.slice(k.indexOf('|') + 1);
    const im = W.C.images[id];
    const was = prev.find((q) => q.id === id);
    const removed = !im || im.gone || !im.snap || (was && was.epoch !== im.epoch);
    // 되돌릴(다시 할) 것이 없어 버림: 막힘이 풀린 때여야 합니다. 같은 걸음에 그 사진의 줄 명령을 보냈으면 버림은 그 앞(막힘이 풀린 때)입니다
    const free = sentFor[id] || (!ACTIVE.indicators(W.C, id).running && !((W.C.edits || {})[id] > 0) && !((W.C.line || {})[id] > 0));
    const nothing = (t === 'undo' || t === 'redo') && !removed && free && im.snap.history && !im.snap.history[t === 'undo' ? 'can_undo' : 'can_redo'];
    // 물체 빼기는 보내기 전에 그 사진의 분석이 바뀌었으면 버리되 알림을 띄웁니다(재수정 2차 R1-06: 물체 번호가 다른 결과)
    const told = t === 'edit' && !removed && cmds.some((c) => c.c === 'note' && c.source === 'edit-stale' && c.id === id);
    if (!removed && !nothing && !told) { viol('I3q 줄에 둔 ' + QLABEL[t] + '을(를) 말없이 버림'); }
  }
  W.G.qPrev = now;
}

/* [재수정 4차 R3-08] 요청이 서버에 닿을 때의 차례 검사. 요청의 '누른 차례'(origin): 줄 명령은 그 명령을 누른 사용자 동작의 도장(_o),
   분석 요청은 실은 설정 값 가운데 가장 나중에 친 값의 도장입니다 */
const LINE_KINDS = { undo: true, redo: true, edit: true, scale: true };
const MUT_KINDS = { analyze: true, scale: true, undo: true, redo: true, edit: true, remove: true };
function originOf(X, m) {
  if (m.kind === 'analyze') { return Math.max(0, ...bodyToks(m.body).map((t) => X.G.tokStamp[t] || 0)); }
  return m._o || 0;
}
function arriveChecks(X, m, viol) {
  if (!MUT_KINDS[m.kind]) { return; }
  const o = originOf(X, m);
  // I9e: [내보내기]를 누른 뒤에 누른 변경이 그 내보내기 요청보다 먼저 서버에 닿음(내보낸 내용에 들어감. 누른 때까지의 것만 실어야 함)
  const exporting = Boolean(X.C.exportAfter) || X.net.some((x) => x.kind === 'export' && x.phase === 'req');
  if (o > 0 && X.G.exportPress !== undefined && exporting && o > X.G.exportPress) {
    viol('I9e 내보내기를 누른 뒤에 누른 변경이 그 내보내기보다 먼저 서버에 닿음');
  }
  // I9s: 같은 사진에 앞서 누른 줄 명령(되돌리기·다시 하기·물체 빼기·축척)이 아직 서버에 닿지 않았는데 뒤에 누른 변경이 먼저 닿음
  if (o > 0) {
    let first = Infinity;
    for (const q of X.C.queue || []) { if (q.id === m.id && LINE_KINDS[q.ev.t] && q._s !== undefined) { first = Math.min(first, q._s); } }
    for (const x of X.net) { if (x !== m && x.phase === 'req' && x.id === m.id && LINE_KINDS[x.kind] && x._o !== undefined) { first = Math.min(first, x._o); } }
    if (o > first) { viol('I9s 앞서 누른 줄 명령보다 뒤에 누른 변경이 먼저 서버에 닿음(' + m.kind + ')'); }
  }
}
function acceptChecks(X, m, v0, viol) {
  // I3f: 줄에 섰던 명령이, 누를 때 화면이 보지 못한 다른 창의 변경 위에서 받아들여짐(누를 때의 판 뒤에 다른 창이 올린 판까지 실어 보냄)
  if (!LINE_KINDS[m.kind] || !m.res || m.res.http !== 200 || m._o === undefined) { return; }
  const pv = X.G.pressVer[m._o];
  const base = m.body ? m.body.base_version : undefined;
  if (!pv || pv.id !== m.id || typeof base !== 'number') { return; }
  if ((X.G.otherVers[m.id] || []).some((v) => v > pv.v && v <= base)) {
    viol('I3f 줄에 섰던 ' + QUEUED_T[m.kind] + '이(가) 누를 때 보지 못한 다른 창의 변경 위에서 받아들여짐');
  }
}
/* 다른 창이 판 번호를 올렸으면 적습니다(I3f) */
function noteOther(X, id, v0) {
  const v = X.S.images[id].version;
  if (v > v0) { X.G.otherVers[id] = (X.G.otherVers[id] || []).concat([v]); }
  X.G.stamp += 1;
}

/* [재수정 5차] 규칙 파일이 내보내기 잠금을 보이는지(잠금 동안 누른 것에 'export-locked' 알림을 냄. 같은 판의 화면은 그동안 '내보낼 내용을
   정하는 중'과 잠긴 칸을 보임). 고치기 전 규칙(PLANTIMG_SYNC_RULES 로 준 재수정 4차 sync.js)에는 없어, 잠금 꼬리표와 I-lock 을 두지 않고
   (그때 화면은 울타리를 보이지 않았음) 다른 검사로만 봅니다 */
const LOCK_SHOWN = require('fs').readFileSync(Rules.rulesPath(), 'utf8').indexOf("'export-locked'") >= 0;
/* [재수정 5차] 내보내기 잠금 동안 규칙이 받지 않는 사용자 입력(규칙 사건 이름) */
const LOCK_T = { change: true, clearSetting: true, analyze: true, scale: true, undo: true, redo: true, edit: true, remove: true };
/* [재수정 5차 R4-06] 404 not_found_image 답을 빠짐으로 보는 요청 */
const GONE_KINDS = { analyze: true, scale: true, undo: true, redo: true, edit: true };
/* 연결 끊김을 둘 수 있는 요청. 예전부터 분석·축척·사진 정보(+ sc.loseLoad 면 읽기). [재수정 5차 R3-08] sc.loseAll 이면 편집·되돌리기·
   다시 하기·목록에서 빼기도(내보내기는 따로) */
const LOSE_ALL = { edit: true, undo: true, redo: true, remove: true };
function losable(sc, m) {
  return m.kind === 'analyze' || m.kind === 'scale' || m.kind === 'info' || (sc.loseLoad && m.kind === 'load') || (Boolean(sc.loseAll) && Boolean(LOSE_ALL[m.kind]));
}

/* 지금 상태에서 일어날 수 있는 사건들. 돌려주는 값: [{label, run(W, viol)}] (run 은 W 를 그 자리에서 고침) */
function events(W, Client, sc) {
  const out = [];
  const C = W.C;
  const S = W.S;
  // 사용자가 동작할 때 그 사진의 오류 글이 보이고 있었는지를 동작 이름에 적습니다(합류 검사: 오류 글을 보고 누른 것과 보기 전에
  // 누른 것은 다른 동작입니다. R15 는 사용자가 일으킨 분석이 그때 보이던 오류 글을 지움)
  // 이어 내보내기가 걸려 있는지('분석이 끝나면 내보냅니다' 알림이 떠 있음)도 같습니다: 걸린 동안 바꾼 것은 그 내보내기를 기다리게
  // 하고(R12), 이미 내보낸 뒤에 바꾼 것은 그렇지 않습니다. 걸림이 풀리는 때는 답이 닿는 때에 달려 있고 화면에 보입니다
  // 어떤 글이 보이는지까지 적습니다(작업 오류와 요청 거절은 다른 글이고, 사용자가 본 글만 다음 0.5초 보내기가 지움. R15 의 나)
  const seesErr = (isNew(Client) && C.current && W.G.errText[C.current] ? ' [오류 글 보임: ' + W.G.errText[C.current] + ']' : '') +
    // [재수정 4차] '[이어 내보내기 기다림]' 꼬리표는 뺐습니다: 내보내기를 누른 뒤 그 요청의 답을 받기 전에 누른 것은 규칙이 모두 내보낸 뒤로
    // 미루므로(울타리), 기다림이 보이든 이미 내보냈든 같은 동작입니다. 꼬리표가 있으면 합류 검사가 그 둘을 견주지 않아 R3-01·R3-02 를
    // 놓쳤습니다(R3-08)
    // 축척 오류 글(dpi 칸 옆)도 같습니다: 축척이 받아들여지지 않은 것을 보고 [내보내기]를 누르면 옛 축척으로 내보내고, 보기 전에 눌렀으면
    // 그 내보내기를 그만둡니다(R12). 글은 다음 축척 요청을 보낼 때 지워집니다(putScale 의 setScaleError(null))
    (isNew(Client) && C.current && W.G.scaleErr && W.G.scaleErr[C.current] ? ' [축척 오류 글 보임]' : '');
  // [재수정 5차] 내보내기 잠금: [내보내기]를 누른 뒤 그 요청의 답을 받기 전(울타리)에는 화면이 '내보낼 내용을 정하는 중'을 보이고 바꾸는
  // 입력을 받지 않습니다(규칙의 refuse, 알림 'export-locked'). 잠김이 보이는 때 누른 것은 사용자에게 다른 동작이므로 이름에 ' (잠김)'을
  // 붙입니다(오류 글이 보일 때 누른 것과 같음: 합류 검사 CF 가 잠김이 풀린 뒤 누른 길과 견주지 않음)
  const fencedNow = LOCK_SHOWN && isNew(Client) && Client.raw.fencedOf ? Client.raw.fencedOf(W.C).on : false;
  const userStep = (label0, ev, after, exempt, pre) => {
    const lockedHere = fencedNow && Boolean(LOCK_T[ev.t]);
    const label = label0 + seesErr + (lockedHere ? ' (잠김)' : '');
    out.push({ label: label, user: true, run: (X, viol) => {
      if (pre) { pre(X); }
      X.G.userActs = (X.G.userActs || 0) + 1;                                // I5k: 이 화면의 사용자 동작 수
      // [재수정 4차] 누른 차례(도장)와 그때 화면이 알던 판 번호, 친 설정 값의 차례
      X.G.stamp += 1;
      ev._s = X.G.stamp;
      if (isNew(Client) && X.C.current && X.C.images[X.C.current] && X.C.images[X.C.current].snap) {
        X.G.pressVer[ev._s] = { id: X.C.current, v: Client.raw.version(X.C, X.C.current) };
      }
      if (ev.t === 'change' && ev.change) {
        const c = ev.change;
        for (const k of Object.keys(c.settings || {})) { X.G.tokStamp[c.settings[k]] = ev._s; }
        if (c.value !== undefined) { X.G.tokStamp[c.value] = ev._s; }
      }
      const before = overlaySnapshot(X, Client);
      const c0 = JSON.stringify(X.C);
      ev.list = listOf(X.S);
      const cmds = Client.step(X.C, ev);
      if (!cmds.length && JSON.stringify(X.C) === c0) {
        // I3q(재수정 1차 func-3): 사진을 다 읽은 뒤 누른 되돌리기·다시 하기·축척은 앞 요청이 도는 중이어도 말없이 버리지 않습니다(보내거나
        // 줄에 둠). 화면은 도는 동안에도 이 셋을 규칙에 넣습니다(app.js undo·redo·putScale)
        // 물체 빼기도 분석·축척이 도는 동안 줄에 둡니다(재수정 3차 (ㄱ)(ㅁ). 재수정 2차까지는 받지 않았는데, 그 분석이 거절·오류로 끝난 답이
        // 누름 앞에 닿았는지에 따라 빠진 물체가 달랐음). 그래서 말없이 버리면 어김입니다
        // 되돌릴(다시 할) 것이 없다고 받은 사진에서 앞 요청 없이 누른 되돌리기·다시 하기는 보내지 않는 것이 맞습니다(재수정 3차 (ㄷ): 보낼
        // 때 확인. 단추도 잠겨 있음). 앞 요청이 있으면 줄에 두므로 여기 오지 않습니다. 이미 빼는 중인 사진의 빼기도 같습니다
        const imq = X.C.current ? X.C.images[X.C.current] : null;
        const hq = imq && imq.snap ? imq.snap.history : null;
        const nothing = (ev.t === 'undo' || ev.t === 'redo') && hq && !hq[ev.t === 'undo' ? 'can_undo' : 'can_redo'];
        const again = ev.t === 'remove' && (X.net.some((m) => m.kind === 'remove' && m.id === ev.id)
          || (X.C.queue || []).some((q) => q.id === ev.id && q.ev.t === 'remove'));
        if (isNew(Client) && QUEUED_T[ev.t] && Client.viewReady(X.C) && !nothing && !again && !lockedHere) {
          if (after) { after(X); }
          viol('I3q 앞 요청이 도는 동안 누른 ' + QUEUED_T[ev.t] + '을(를) 말없이 버림');
          return true;
        }
        // I-lock(재수정 5차): 잠긴 동안 누른 바꾸는 입력은 말없이 버리지 않고 받지 않는다는 글을 띄웁니다(빼는 중인 사진을 또 뺌은 아님)
        if (lockedHere && Client.viewReady(X.C) && !again) {
          if (after) { after(X); }
          viol('I-lock 내보내기 잠금 동안 누른 바꾸는 입력을 말없이 버림');
          return true;
        }
        return false;                                                      // 화면이 받지 않는 동작(잠긴 단추 등)
      }
      // I-lock(재수정 5차 R4-01·R4-03·R4-04): 잠긴 동안 누른 바꾸는 입력은 받지 않는다는 글('export-locked')만 띄우고, 요청을 보내지도
      // 줄에 두지도 않고, 규칙의 상태를 바꾸지 않습니다(재수정 4차처럼 미뤄 두면 미룬 동안의 끊김·떠남·다른 창 변경에 따라 끝이 갈림).
      // 잠기지 않았는데 그 글을 띄워도 어김입니다(누른 것을 까닭 없이 받지 않음)
      const refused = isNew(Client) && cmds.some((c) => c.c === 'note' && c.source === 'export-locked');
      if (lockedHere && (!refused || cmds.some((c) => c.c === 'http' && MUT_KINDS[c.kind]) || JSON.stringify(X.C) !== c0)) {
        viol('I-lock 내보내기 잠금 동안 누른 바꾸는 입력을 받지 않는다는 글 없이 처리함');
      }
      if (refused && !lockedHere) { viol('I-lock 잠기지 않았는데 누른 입력을 받지 않음'); }
      // I6r(재수정 4차): 앞 [내보내기]가 이어 내보내기를 기다리는 동안 다시 누른 것은 받지 않는다는 글만 띄우고 아무것도 바꾸지 않습니다
      // (재수정 3차처럼 대신하면, 앞 내보내기가 누름 앞에 나갔는지에 따라 두 번 누른 끝이 한 번·두 번으로 갈림)
      if (isNew(Client) && ev._busy && (!cmds.some((c) => c.c === 'note' && c.source === 'export-again') || cmds.some((c) => c.c === 'export')
        || JSON.stringify(X.C) !== c0)) {
        viol('I6r 앞 내보내기를 기다리는 동안 다시 누른 [내보내기]를 받지 않는다는 글 없이 처리함');
      }
      const shownErr = enqueue(X, cmds, viol);
      // 받지 않은 입력은 탐색기가 따라가는 '사용자가 고른 값' 등(X.G)도 바꾸지 않습니다(남은 동작 수와 토큰 번호만 씀)
      const g0 = refused ? clone(X.G) : null;
      if (after) { after(X); }
      if (g0) { g0.tok = X.G.tok; X.G = g0; }
      // I4r(재수정 4차 R3-04): 목록에서 빼기를 누르면(바로 보내든 줄에 두든) 그 사진의 0.5초 기다림은 그만둡니다. 남으면 빼기가 줄에 선
      // 동안 그 숫자가 나가, 앞 답이 먼저 닿아 빼기를 바로 보낸 차례(기다림을 지움)와 끝이 다름
      if (isNew(Client) && ev.t === 'remove' && X.C.wait === ev.id) { viol('I4r 목록에서 빼기를 누른 뒤에도 그 사진의 0.5초 기다림이 남음'); }
      if (isNew(Client) && ev.t === 'export') {
        if (X.C.exportAfter || X.net.some((m) => m.kind === 'export' && m.phase === 'req')) { X.G.exportPress = ev._s; } else { delete X.G.exportPress; }
      }
      checkSilentDrop(X, before, Client, exempt ? exempt(before) : null, shownErr, viol);
      return true;
    } });
  };
  const cur = C.current;
  // sc.order: 사용자 동작의 차례를 정해 둠(그 차례대로만 일어남. 답·서버 쪽 사건의 차례는 그대로 모두 봄)
  const can = (name) => W.B.acts > 0 && (W.B[name] || 0) > 0 && (!sc.order || sc.order[sc.order.length - W.B.acts] === name);
  const spend = (X, name) => { X.B.acts -= 1; X.B[name] -= 1; };
  const tokenFor = (X, prefix) => { X.G.tok += 1; return prefix + X.G.tok; };
  if (cur) {
    if (can('toggle')) {
      const tok = 'K' + (W.G.tok + 1);
      userStep('사용자: 모양 단추(' + cur + ', ' + tok + ')', { t: 'change', change: { settings: { k: tok } }, draft: DRAFT },
        (X) => { spend(X, 'toggle'); tokenFor(X, 'K'); X.G.latest[cur].k = tok; },
        (before) => ({ id: cur, toks: before[cur].filter((t) => t[0] === 'K') }));
    }
    if (can('number')) {
      const tok = 'T' + (W.G.tok + 1);
      userStep('사용자: 세기 칸에 숫자(' + cur + ', ' + tok + ', 0.5초 기다림)', { t: 'change', change: { settings: { t: tok } }, wait: true, draft: DRAFT },
        (X) => { spend(X, 'number'); tokenFor(X, 'T'); X.G.latest[cur].t = tok; delete X.G.cleared[cur].t; if (X.C.wait === cur) { mustSend(X, cur, tok); } },
        (before) => ({ id: cur, toks: before[cur].filter((t) => t[0] === 'T' || t[0] === 'X') }));
    }
    if (can('clear')) {
      userStep('사용자: 세기 칸을 비움(' + cur + ')', { t: 'clearSetting', key: 't' },
        (X) => { spend(X, 'clear'); delete X.G.latest[cur].t; X.G.cleared[cur].t = true; },
        (before) => ({ id: cur, toks: before[cur].filter((t) => t[0] === 'T' || t[0] === 'X') }));
    }
    if (can('bad')) {
      // 서버가 받지 않는 값(400 bad_settings. 모형에서는 'X' 로 시작하는 설정 값): 연결 끊김 없이 요청이 거절되는 길.
      // 세기 칸(t)에 넣으므로, 뒤에 숫자를 다시 치면 더 새 요청은 받아들여집니다(D3 의 순서)
      const tok = 'X' + (W.G.tok + 1);
      userStep('사용자: 서버가 받지 않는 값을 넣음(' + cur + ', ' + tok + ')', { t: 'change', change: { settings: { t: tok } }, draft: DRAFT },
        (X) => { spend(X, 'bad'); tokenFor(X, 'X'); X.G.latest[cur].t = tok; delete X.G.cleared[cur].t; },
        (before) => ({ id: cur, toks: before[cur].filter((t) => t[0] === 'T' || t[0] === 'X') }));
    }
    if (can('pick')) {
      userStep('사용자: [수동 값]만 고름(' + cur + ')', { t: 'change', change: { method: 'manual' }, draft: DRAFT },
        (X) => { spend(X, 'pick'); tokenFor(X, 'M'); X.G.latest[cur].method = 'manual'; },
        (before) => ({ id: cur, toks: before[cur].filter((t) => t === 'manual') }));
    }
    if (can('value')) {
      // 수동 값 칸만 고침(D8: 값만 실린 본문). 지금 화면의 changeSetting({value}, {wait: true})
      const sh = Client.shownFlat(C, cur);
      if (sh && sh.method === 'manual' && Client.viewReady(C)) {
        const tok = 'V' + (W.G.tok + 1);
        userStep('사용자: 수동 값 칸에 값(' + cur + ', ' + tok + ', 0.5초 기다림)', { t: 'change', change: { value: tok }, wait: true, draft: tok },
          (X) => { spend(X, 'value'); tokenFor(X, 'V'); X.G.latest[cur].value = tok; if (X.C.wait === cur) { mustSend(X, cur, tok); } },
          (before) => ({ id: cur, toks: before[cur].filter((t) => t[0] === 'V') }));
      }
    }
    if (can('folder') && !fencedNow) {
      // 같은 폴더에 축척 적용(D8): 지금 화면은 규칙 밖에서 보내고 목록을 다시 물음. 서버에 바로 넣습니다(다른 사진의 판 번호가 오름)
      out.push({ label: '사용자: 같은 폴더에 축척 적용(' + cur + ')', user: true, run: (X) => {
        spend(X, 'folder');
        const res = Server.applyFolder(X.S, cur, { base_version: X.S.images[cur].version });
        if (res.status === 200 && res.applied > 0) {
          for (const t of Object.keys(X.S.images)) { if (t !== cur) { X.G.touchedByOther[t] = true; } }
        }
        return true;
      } });
    }
    if (can('scale')) {
      const sv = 's' + (W.G.tok + 1);
      userStep('사용자: dpi 칸 Enter(' + cur + ', ' + sv + ')', { t: 'scale', scale: sv }, (X) => {
        spend(X, 'scale'); tokenFor(X, 's');
        if (X.G.scaleErr && X.G.scaleErr[cur]) { X.G.scaleErr = Object.assign({}, X.G.scaleErr, { [cur]: false }); }
      });
    }
    if (can('analyze')) {
      userStep('사용자: [분석](' + cur + ')', { t: 'analyze', draft: DRAFT }, (X) => { spend(X, 'analyze'); });
    }
    // 화면은 내보내기 요청이 가는 동안(그 답을 받기 전) [내보내기]를 다시 받지 않습니다(app.js startExport 의 isBusy('export'))
    // [재수정 4차] 앞 [내보내기]가 이어 내보내기를 기다리는 동안 다시 누른 것은 규칙이 받지 않고 글('export-again')을 띄웁니다. 사용자에게
    // 보이는 다른 동작이므로 다른 이름의 걸음입니다(합류 CF 가 앞 내보내기가 나간 뒤 누른 길과 견주지 않음)
    // 앞 누름이 아직 끝(내보냄·막힘·그만둠)을 얻지 못했으면 기다리는 중입니다(규칙의 상태가 아니라 탐색기가 센 누름과 끝으로 가름)
    const exportBusy = isNew(Client) && W.G.clicks > W.G.outcomes;
    if (can('export') && exportBusy && !W.net.some((m) => m.kind === 'export')) {
      // [재수정 5차 R4-04] 화면은 규칙의 fencedOf(st).on 일 때 '내보내는 중'을 보입니다(app.js syncExportFence). 보일 때 누른 것만 다른
      // 이름이고, 고치기 전 규칙(잠금을 보이지 않음)이나 이어 내보내기를 기다리는 동안 잠김을 보이지 않는 규칙(변종 R5-chainHidden)에서는
      // 기다리는 중이 화면에 보이지 않으므로 같은 이름입니다(CF 가 앞 내보내기가 끝난 뒤 누른 길과 견줌)
      userStep(fencedNow ? '사용자: [내보내기](앞 내보내기를 기다리는 중이라 받지 않음)' : '사용자: [내보내기]', { t: 'export', draft: DRAFT, _busy: true },
        (X) => { spend(X, 'export'); X.G.clicks += 1; X.G.outcomes += 1; });
    } else if (can('export') && !W.net.some((m) => m.kind === 'export')) {
      // clickSent: 누른 걸음(기다리던 숫자를 밀어 보냄 포함)까지 내가 이 사진에 보낸 가장 새 분석 요청 번호(I6)
      userStep('사용자: [내보내기]', { t: 'export', draft: DRAFT },
        (X) => { spend(X, 'export'); X.G.clicks += 1; X.G.clickSent = X.C.exportAfter ? (X.G.sentMax[cur] || 0) : 0; delete X.G.pressing; }, null,
        (X) => {
          X.G.failSinceClick = false; if (X.C.exportAfter) { X.G.outcomes += 1; } X.G.pressing = true;
          // I6s(재수정 3차): 누를 때 목록에 있는 사진(빼는 요청이 이미 가는 사진은 뺌)
          X.G.pressSet = { all: exportSet(X.S), going: beingRemoved(X) };
        });
    }
    if (can('undo')) {
      userStep('사용자: 되돌리기(' + cur + ')', { t: 'undo' }, (X) => { spend(X, 'undo'); X.G.undone = true; });
    }
    if (can('redo')) {
      userStep('사용자: 다시 하기(' + cur + ')', { t: 'redo' }, (X) => { spend(X, 'redo'); });
    }
    if (can('edit')) {
      userStep('사용자: 물체 빼기(' + cur + ', 판 번호만 오름)', { t: 'edit' }, (X) => { spend(X, 'edit'); });
    }
    if (can('reread')) {
      // 지금 보는 사진을 다시 읽음([다시 읽기]). 받지 않은 변경·묻던 작업은 그대로여야 합니다
      userStep('사용자: [다시 읽기](' + cur + ')', { t: 'select', id: cur, reload: true, draft: DRAFT }, (X) => { spend(X, 'reread'); });
    }
    if (can('reselect')) {
      // 지금 보는 사진을 다시 고름(타일이 깨졌을 때): 파일은 다시 읽지 않습니다
      userStep('사용자: 지금 사진을 다시 고름(' + cur + ')', { t: 'select', id: cur, force: true, draft: DRAFT }, (X) => { spend(X, 'reselect'); });
    }
    if (can('remove') && cur === 'A') {
      userStep('사용자: 목록에서 빼기(A)', { t: 'remove', id: 'A' }, (X) => { spend(X, 'remove'); X.G.removedByMe.A = true; X.G.removedEver = true; },
        (before) => ({ id: 'A', toks: before.A }));
    } else if (can('remove') && sc.removeAny && cur === 'B' && !S.images.A.removed && C.images.A && !C.images.A.gone) {
      // [재수정 3차] 다른 사진(B)을 보면서 목록의 A 를 뺌(목록의 [목록에서 빼기] 단추는 사진마다 있음. 짝 시험에서만 켭니다)
      userStep('사용자: 목록에서 빼기(A, B 를 보는 중)', { t: 'remove', id: 'A' }, (X) => { spend(X, 'remove'); X.G.removedByMe.A = true; X.G.removedEver = true; },
        (before) => ({ id: 'A', toks: before.A }));
    }
  }
  if (can('switch')) {
    const to = cur === 'A' ? 'B' : 'A';
    if (!S.images[to].removed && cur) {
      userStep('사용자: 사진 ' + to + ' 고름', { t: 'select', id: to, draft: DRAFT }, (X) => {
        spend(X, 'switch');
        if (sc.loseLoad) { X.G.chosen = to; }
        markLeft(X, cur);                                // 떠날 때까지(기다리던 숫자를 밀어 보낸 것 포함) 보낸 요청(I5a·I2, 재수정 1차 func-6)
      });
    } else if (!cur && (W.G.loadFailed || (sc.removeAny && W.G.removedEver)) && !C.loading) {
      // 사진 읽기가 실패해 보는 사진이 없음(D8): 사용자가 사진을 다시 고름
      // [재수정 5차 R3-08] 보던 사진을 목록에서 빼(또는 다른 창이 빼) 보는 사진이 없을 때도 목록의 다른 사진을 고릅니다(짝 시험·removeAny 만)
      for (const id of ['A', 'B']) {
        if (!S.images[id].removed) {
          userStep('사용자: 사진 ' + id + ' 고름(보는 사진 없음)', { t: 'select', id: id, draft: DRAFT }, (X) => { spend(X, 'switch'); });
        }
      }
    }
  }
  // [재수정 5차] 화면은 내보내기 잠금 동안 파일 열기를 받지 않고 알립니다(app.js openLocked. 재수정 4차는 답 뒤로 미뤘음):
  // 모형에서는 잠금이 풀린 뒤에만 다시 엶을 둡니다(같은 폴더에 축척 적용 단추도 잠김)
  if (W.G.removedByMe.A && S.images.A.removed && !cur && !W.net.some((m) => m.kind === 'remove') && !fencedNow) {
    // 뺀 사진을 다시 엶(같은 경로를 붙여 넣음): 서버가 되살리고 화면이 그 사진을 고름
    userStep('사용자: A 를 다시 엶', { t: 'select', id: 'A', draft: DRAFT }, (X) => { delete X.G.removedByMe.A; X.G.latest.A = {}; },
      null);
    out[out.length - 1].pre = (X) => { Server.openImage(X.S, 'A'); };
  }
  // 다른 창(둘째 화면): 서버에 바로 넣습니다(자기 판 번호는 늘 맞음)
  // [재수정 5차 R3-08] 다른 창이 바꾸는 사진: 예전에는 늘 A 였습니다. sc.otherImgs(예: ['A', 'B'])를 주면 그 사진들 가운데 어느 것에든
  // 일어납니다(짝 시험의 '다른 사진' 갈래: 사용자가 옮겨 간 B 에도 다른 창이 바꿈). 몫(other·otherUndo·otherRemove)은 사진들이 나눠 씁니다
  for (const oi of (sc.otherImgs || ['A'])) {
    if (W.B.other > 0 && !S.images[oi].removed) {
      out.push({ label: '다른 창: ' + oi + ' 의 축척 바꿈', user: true, run: (X) => {
        X.G.tok += 1; X.B.other -= 1;
        const v0 = X.S.images[oi].version;
        // [재수정 4차 짝 시험] 진짜 화면처럼 화면 이름(client)을 싣습니다(sync.js 의 축척 요청 본문). 예전 모형은 싣지 않아 그 작업 줄의 by 에
        // 이 화면만 남았고, 규칙이 그 작업이 끝나 오른 판을 '이 화면만 넣은 작업'으로 셌습니다(진짜 두 창에서는 생기지 않는 일)
        const res = Server.setScale(X.S, oi, { base_version: X.S.images[oi].version, scale: 'o' + X.G.tok, client: 'w2' });
        noteOther(X, oi, v0);
        if (res.job_id) { X.S.jobs[res.job_id].by = 'w2'; }
        X.G.touchedByOther[oi] = true;
        return true;
      } });
      out.push({ label: '다른 창: ' + oi + ' 의 모양 단추', user: true, run: (X) => {
        X.G.tok += 1; X.B.other -= 1;
        const v0 = X.S.images[oi].version;
        const res = Server.analyze(X.S, oi, { base_version: X.S.images[oi].version, settings: { k: 'O' + X.G.tok }, client: 'w2', seq: X.G.tok });
        noteOther(X, oi, v0);
        if (res.job_id) { X.S.jobs[res.job_id].by = 'w2'; }
        X.G.touchedByOther[oi] = true;
        return true;
      } });
      if (S.images[oi].analyzed && !S.images[oi].pending) {
        out.push({ label: '다른 창: ' + oi + ' 의 물체 빼기(판 번호만 오름)', user: true, run: (X) => {
          X.B.other -= 1;
          const v0 = X.S.images[oi].version;
          Server.edit(X.S, oi, X.S.images[oi].version);
          noteOther(X, oi, v0);
          X.G.touchedByOther[oi] = true;
          return true;
        } });
      }
    }
    if (W.B.otherUndo > 0 && !S.images[oi].removed && S.images[oi].undo.length && !S.images[oi].pending) {
      out.push({ label: '다른 창: ' + oi + ' 되돌리기', user: true, run: (X) => {
        X.B.otherUndo -= 1;
        const v0 = X.S.images[oi].version;
        Server.undo(X.S, oi, X.S.images[oi].version);
        noteOther(X, oi, v0);
        X.G.touchedByOther[oi] = true; X.G.undone = true;
        return true;
      } });
    }
    // [재수정 5차 R4-06·R3-08] 다른 창이 사진을 목록에서 뺌(서버가 받아들일 수 있을 때만: 기다리는 분석·작업이 없음). 이 화면은 5초 물음의
    // 목록 답이나, 그 사진에 보낸 요청의 404 not_found_image 답으로 알게 됩니다(어느 쪽이 먼저든 오류 글 없이 같게. I4g)
    if (W.B.otherRemove > 0 && !S.images[oi].removed && !S.images[oi].pending && !S.queue.some((j) => S.jobs[j].image === oi)) {
      out.push({ label: '다른 창: ' + oi + ' 를 목록에서 뺌', user: true, run: (X) => {
        X.B.otherRemove -= 1;
        const v0 = X.S.images[oi].version;
        Server.removeImage(X.S, oi);
        noteOther(X, oi, v0);
        X.G.touchedByOther[oi] = true; X.G.removedEver = true;
        X.G.removedByOther = Object.assign({}, X.G.removedByOther || {}, { [oi]: true });
        return true;
      } });
    }
  }
  if (W.B.steal > 0 && S.current === 'A') {
    out.push({ label: '다른 창: 사진 B 를 읽음(서버가 A 를 내려놓음)', user: true, run: (X) => { X.B.steal -= 1; X.S.current = 'B'; return true; } });
  }
  if (W.B.changed > 0 && !S.images.A.removed && !S.images.A.fileChanged) {
    out.push({ label: '사진 파일이 바뀜(A)', user: true, run: (X) => { X.B.changed -= 1; X.S.images.A.fileChanged = true; return true; } });
  }
  if (W.G.needOnline) {
    out.push({ label: '연결이 돌아옴(online)', run: (X, viol) => { X.G.needOnline = false; enqueue(X, Client.step(X.C, { t: 'online' }), viol); return true; } });
  }
  // 가는 중인 요청들
  const seen = new Set();
  W.net.forEach((m, i) => {
    const sig = JSON.stringify(m);
    if (seen.has(sig)) { return; }           // 똑같은 요청 둘은 어느 것을 먼저 처리해도 같습니다
    seen.add(sig);
    if (m.phase === 'req' && m.kind === 'export') {
      out.push({ label: '서버가 받음: 내보내기', run: (X, viol) => {
        const msg = X.net[i];
        exportArrive(X, viol);
        msg.res = { http: 200 };
        msg.phase = 'ans';
        return true;
      } });
      if (W.B.lose > 0 && sc.loseAll) {
        // [재수정 5차 R3-08] 내보내기 요청이 끊김(서버에 닿지 못함): 화면은 답(실패)을 받아 잠금을 풉니다
        out.push({ label: '연결 끊김(서버에 닿지 못함): 내보내기', run: (X, viol) => {
          X.B.lose -= 1; X.G.netLost = true;
          X.net.splice(i, 1);
          delete X.G.pressSet; delete X.G.exportPress;
          return clientStep(X, Client, { t: 'exported' }, viol, true, sc.lateOnline);
        } });
      }
    } else if (m.phase === 'ans' && m.kind === 'export') {
      out.push({ label: '화면이 답을 받음: 내보내기 → 200', run: (X, viol) => {
        X.net.splice(i, 1);
        return clientStep(X, Client, { t: 'exported' }, viol);
      } });
      if (W.B.lose > 0 && sc.loseAll) {
        out.push({ label: '연결 끊김(답을 받지 못함): 내보내기', run: (X, viol) => {
          X.B.lose -= 1; X.G.netLost = true;
          X.net.splice(i, 1);
          return clientStep(X, Client, { t: 'exported' }, viol, true, sc.lateOnline);
        } });
      }
    } else if (m.phase === 'req') {
      out.push({ label: '서버가 받음: ' + describe(m), run: (X, viol) => {
        const msg = X.net[i];
        if (isNew(Client)) { arriveChecks(X, msg, viol); }
        const v0 = msg.id && X.S.images[msg.id] ? X.S.images[msg.id].version : null;
        msg.res = serve(X, msg, viol);
        if (isNew(Client)) { acceptChecks(X, msg, v0, viol); }
        msg.phase = 'ans';
        return true;
      } });
      if (m.kind === 'load' && W.B.broken > 0) {
        // 사진 읽기 실패(D8): 서버가 그 사진을 읽지 못함(작업 상태 'error'. 판 번호가 오르고 메모리의 사진을 버림)
        out.push({ label: '서버가 받음(사진 읽기 실패): ' + describe(m), run: (X, viol) => {
          X.B.broken -= 1; X.G.loadFailed = true;
          const msg = X.net[i];
          msg.broken = true;
          msg.res = serve(X, msg, viol);
          delete msg.broken;
          msg.phase = 'ans';
          return true;
        } });
      }
      if (W.B.lose > 0 && losable(sc, m)) {
        // 연결 끊김: 요청이 서버에 닿지 못함. 화면은 실패를 알고, 연결이 돌아오면 사진 상태를 다시 받습니다(resync)
        out.push({ label: '연결 끊김(서버에 닿지 못함): ' + describe(m), run: (X, viol) => {
          X.B.lose -= 1; X.G.netLost = true;
          const msg = X.net.splice(i, 1)[0];
          return clientStep(X, Client, { t: 'reply', req: msg, res: { http: 0, error: { code: 'network' } } }, viol, true, sc.lateOnline);
        } });
      }
    } else if (m.phase === 'list') {
      out.push({ label: '화면이 목록 답을 받음(목록 rev ' + m.rev + ')', run: (X, viol) => {
        const msg = X.net.splice(i, 1)[0];
        return clientStep(X, Client, { t: 'tick', revs: msg.revs, rev: msg.rev, tag: msg.tag }, viol);
      } });
    } else if (m.phase === 'ans') {
      out.push({ label: '화면이 답을 받음: ' + describe(m) + ' → ' + m.res.http + (m.res.job_id ? ' ' + m.res.job_id : '') + (m.res.state === 'error' ? ' 읽기 실패' : ''), run: (X, viol) => {
        const msg = X.net.splice(i, 1)[0];
        const done = clientStep(X, Client, { t: 'reply', req: msg, res: msg.res }, viol);
        if (msg.kind === 'remove' && msg.res.http !== 200) { delete X.G.removedByMe[msg.id]; }
        return done;
      } });
      if (W.B.lose > 0 && losable(sc, m)) {
        out.push({ label: '연결 끊김(답을 받지 못함): ' + describe(m), run: (X, viol) => {
          X.B.lose -= 1; X.G.netLost = true;
          const msg = X.net.splice(i, 1)[0];
          return clientStep(X, Client, { t: 'reply', req: msg, res: { http: 0, error: { code: 'network' } } }, viol, true, sc.lateOnline);
        } });
      }
    } else if (m.phase === 'poll') {
      const job = S.jobs[m.job];
      if (job && job.status !== 'queued') {
        const numbered = m.ctx && m.ctx.sentGen !== undefined ? ' [따라가기 시작할 때 받은 번호 ' + m.ctx.sentGen + ']' : '';
        out.push({ label: '화면이 작업 ' + m.job + ' 의 끝(' + job.status + ')을 받음' + numbered, run: (X, viol) => {
          const msg = X.net.splice(i, 1)[0];
          const view = Server.jobView(X.S, msg.job);
          return clientStep(X, Client, { t: 'jobEnd', id: msg.id, job: msg.job, view: view, ctx: msg.ctx }, viol);
        } });
        if (W.B.poll404 > 0) {
          // 작업 보기가 404(서버가 그 작업을 잊음, D8): 화면은 끝난 것과 같이 그 사진 상태를 다시 받습니다
          out.push({ label: '화면이 작업 ' + m.job + ' 을 물었으나 404(작업을 모름)', run: (X, viol) => {
            X.B.poll404 -= 1;
            const msg = X.net.splice(i, 1)[0];
            return clientStep(X, Client, { t: 'jobEnd', id: msg.id, job: msg.job, view: { status: 404, error: { code: 'unknown_job' } }, ctx: msg.ctx }, viol);
          } });
        }
      }
    } else if (m.phase === 'cont') {
      out.push({ label: '화면: 결과를 받은 뒤 이어지는 일(' + (m.ctx.cont ? m.ctx.cont.k : '-') + ')', run: (X, viol) => {
        const msg = X.net.splice(i, 1)[0];
        return clientStep(X, Client, { t: 'cont', ctx: msg.ctx }, viol);
      } });
    }
  });
  // 작업 줄의 맨 앞 작업이 끝남
  if (S.queue.length) {
    const jid = S.queue[0];
    const job = S.jobs[jid];
    const mine = S.images[job.image].pending && S.images[job.image].pending.job_id === jid;
    out.push({ label: '서버: 작업 ' + jid + (mine ? ' 끝남(done)' : ' 밀림(superseded)'), run: (X) => {
      const jimg = X.S.jobs[X.S.queue[0]].image;
      const jby = X.S.jobs[X.S.queue[0]].by;
      const jv0 = X.S.images[jimg].version;
      const done = Server.finishJob(X.S, 'done');
      // 남(다른 창)이 넣은 작업이 끝나 판이 오름(I3f). 도장은 올리지 않습니다(서버 쪽 사건)
      if (jby !== 'w1' && X.S.images[jimg].version > jv0) { X.G.otherVers[jimg] = (X.G.otherVers[jimg] || []).concat([X.S.images[jimg].version]); }
      if (done.status === 'done') {
        const img = X.S.images[done.image];
        for (const t of Object.values(flatSettings(img.settings))) { if (X.G.appliedToks[done.image].indexOf(t) < 0) { X.G.appliedToks[done.image].push(t); } }
        X.G.appliedToks[done.image].sort();
      }
      return true;
    } });
    if (mine && W.B.err > 0) {
      out.push({ label: '서버: 작업 ' + jid + ' 오류로 끝남(error)', run: (X) => {
        X.B.err -= 1;
        const imgB = X.S.images[X.S.jobs[X.S.queue[0]].image];
        const held = flatSettings(imgB.pending.settings);
        const base = flatSettings(imgB.settings);
        if (imgB.analyzed) {
          for (const slot of SLOTS) { if (held[slot] !== base[slot] && X.G.lostToks[imgB.id].indexOf(held[slot]) < 0) { X.G.lostToks[imgB.id].push(held[slot]); } }
          X.G.lostToks[imgB.id].sort();
        }
        const L = (imgB.pending.acks || {}).w1 || 0;              // 그 작업이 실은 내 가장 새 요청 번호(번호 없는 요청이면 0)
        const done = Server.finishJob(X.S, 'error');
        if (done.by === 'w1') { X.G.failedMine.push(done.id); }
        // I6: [내보내기]를 누른 뒤 내 작업이 오류로 끝났으면 이어 내보내면 안 됩니다. 다만 누르기 전에 보낸 내 더 새 요청(번호 > L)이
        // 그 작업의 변경을 다시 실어 가는 중이면(그 작업은 그 요청이 서버에 닿기 전에 끝났을 뿐) 그 요청의 결과를 기다립니다(D7)
        // 다른 사진(B)에서 누른 [내보내기]가 이 사진(A)의 줄에 둔 명령을 기다리는 것(other. 재수정 2차 R1-02)은 A 의 분석을 기다린
        // 이어 내보내기가 아닙니다: A 가 오류로 끝난 뒤 B 에서 누르면 내보내므로, 그와 끝이 같게 내보내야 맞습니다(합류 CF 가 봄. q4d)
        if (X.C.exportAfter && X.C.exportAfter.id === done.image && !X.C.exportAfter.other && done.by === 'w1' && (L === 0 || L >= X.G.clickSent)) { X.G.failSinceClick = true; }
        return true;
      } });
    }
  }
  if (C.wait) {
    out.push({ label: '0.5초가 지남(' + C.wait + ' 의 숫자를 보냄)', run: (X, viol) => clientStep(X, Client, { t: 'timer', draft: DRAFT }, viol) });
  }
  if (sc.tick && !sc.listLate && tickCmds(W, Client).length) {
    out.push({ label: '5초 물음: 서버의 rev 가 화면이 아는 것보다 새 것', run: (X, viol) => {
      enqueue(X, Client.step(X.C, { t: 'tick', revs: Server.revs(X.S) }), viol);
      return true;
    } });
  }
  if (sc.tick && sc.listLate) {
    // 목록 답이 늦게·뒤바뀌어 오는 길: 물을 때 서버가 답을 만들고(둘까지 가는 중일 수 있음) 화면에는 아무 차례로나 닿습니다
    const lists = W.net.filter((m) => m.phase === 'list');
    const now = Server.listRev(S);
    const dup = lists.some((l) => l.rev === now && l.tag === Client.listTag(C));
    if (lists.length < 2 && tickCmds(W, Client).length && !dup) {
      out.push({ label: '5초 물음: 목록을 물음(서버가 답을 만듦, 목록 rev ' + now + ')', run: (X) => { X.net.push(listMsg(X)); return true; } });
    } else if (lists.length < 2 && (W.B.lists || 0) > 0 && !dup) {
      // 할 일이 없어 보일 때의 5초 물음(횟수 한도 sc.lists): 내 빼기 요청이 가는 동안 물은 목록 같은 것을 만듭니다
      out.push({ label: '5초 물음: 목록을 물음(할 일 없어 보일 때, 목록 rev ' + now + ')', user: true, run: (X) => { X.B.lists -= 1; X.net.push(listMsg(X)); return true; } });
    }
  }
  return out;
}

function clientStep(X, Client, ev, viol, lost, late) {
  const before = overlaySnapshot(X, Client);
  const ovBefore = (ev.t === 'reply' && ev.req && ev.req.kind === 'analyze' && X.C.images && X.C.images[ev.req.id]) ? clone(X.C.images[ev.req.id].ov) : null;
  ev.list = listOf(X.S);
  if (ev.t === 'reply' && ev.req.kind === 'analyze' && ev.res.http >= 400) {
    // 거절된 요청이 실었던 값(그 사진의 거절 오류 글이 떠 있으면 말없이 되돌려도 됨. checkSilentDrop)
    if (!X.G.rejToks) { X.G.rejToks = { A: [], B: [] }; }
    for (const t of bodyToks(ev.req.body)) { if (X.G.rejToks[ev.req.id].indexOf(t) < 0) { X.G.rejToks[ev.req.id].push(t); } }
    X.G.rejToks[ev.req.id].sort();
    // 떠난 요청을 적는 시나리오에서만 적습니다(initialWorld 의 trackAway)
    if (X.G.trackAway && ev.req.body && typeof ev.req.body.seq === 'number') {
      X.G.rejSeqs[ev.req.id] = X.G.rejSeqs[ev.req.id].concat([{ seq: ev.req.body.seq, away: Boolean(ev.req.awaySent) }]);
    }
  }
  // I5a(재수정 1차 func-6): 보낸 뒤 사용자가 그 사진을 떠났던 요청의 거절 글은 띄우지 않습니다(돌아와 있어도)
  const awayReply = isNew(Client) && ev.t === 'reply' && ev.req.kind === 'analyze' && ev.res.http >= 400 && Boolean(ev.req.awaySent);
  // I3e(D8): 지금 읽던 사진의 읽기 실패 답(작업 상태 'error')을 받으면 그 사진을 보는 사진으로 두지 않습니다(실행기가 글을 띄움)
  const failedLoad = isNew(Client) && ev.t === 'reply' && ev.req.kind === 'load' && ev.res.http === 200 && ev.res.state === 'error'
    && ev.req.ctx && ev.req.ctx.loadSeq === X.C.loadSeq;
  const cmds = Client.step(X.C, ev);
  if (failedLoad && X.C.current === ev.req.id) { viol('I3e 사진 읽기 실패 답을 받고도 그 사진을 보는 사진으로 둠'); }
  // I4g(재수정 5차 R4-06): 바꾸는 요청의 답이 '그 사진이 없음'(404 not_found_image. 다른 창이 뺌)이면 오류 글 없이 빠짐으로 봅니다.
  // 목록 답으로 먼저 알았으면 글이 없으므로, 글을 띄우면 어느 답이 먼저 닿았는지에 따라 보이는 것이 다름
  if (isNew(Client) && ev.t === 'reply' && GONE_KINDS[ev.req.kind] && ev.res.http === 404 && ev.res.error && ev.res.error.code === 'not_found_image'
    && cmds.some((c) => c.c === 'note' && c.what === 'error' && c.id === ev.req.id)) {
    viol('I4g 빠진 사진에 보낸 요청의 404 답으로 오류 글을 띄움');
  }
  if (awayReply && cmds.some((c) => c.c === 'note' && c.what === 'error' && c.source === 'analyze-request' && c.id === ev.req.id && c.status)) {
    viol('I5a 보낸 뒤 떠났던 사진의 요청 거절 글을 띄움');
  }
  if (ev.t === 'reply') { noteAnswer(X, ev.req, ev.res); }
  if (ev.t === 'reply' && ev.req.staleAtSend) { X.G.replyStale = true; }     // I3k: 이 답의 요청은 보낼 때 이미 옛 판 번호였음
  const shownErr = enqueue(X, cmds, viol);
  delete X.G.replyStale;
  checkSilentDrop(X, before, Client, null, shownErr, viol);
  // (빠진 사진의 404 답은 그 사진을 잊는 것이라 견주지 않습니다. 재수정 5차 R4-06)
  const goneNow = Boolean(X.C.images && ev.req && X.C.images[ev.req.id] && X.C.images[ev.req.id].gone);   // 옛 규칙 모형에는 images 가 없음
  if (isNew(Client) && ev.t === 'reply' && ev.req.kind === 'analyze' && ev.res.http >= 400 && !goneNow) {
    const after = Client.overlayTokens(X.C, ev.req.id);
    // (08:35) 409 의 state 를 받아들여 그 장의 applied[w1] 이 칸의 번호 이상이면 R4 가 지운 것입니다(되돌림이 아님).
    // 다른 창이 그 칸을 덮어 값이 appliedToks 에 없어도 마찬가지입니다(w2-other2-undo 의 I2n 39곳이 이 헛어김. probes/w2_i2n_check.js)
    const imNow = X.C.images[ev.req.id];
    const apNow = (imNow && imNow.snap && imNow.snap.sync && imNow.snap.sync.applied && imNow.snap.sync.applied.w1) || 0;
    const ovWas = ovBefore || {};
    for (const t of before[ev.req.id]) {
      if (after.indexOf(t) >= 0 || X.G.appliedToks[ev.req.id].indexOf(t) >= 0) { continue; }      // 적용돼서 지운 것(R4)은 뺍니다
      if (Object.keys(ovWas).some((k) => ovWas[k].v === t && ovWas[k].seq <= apNow)) { continue; }
      // 더 새 요청이 가는 중이거나 202 를 받아 오는 중. 그 요청을 쥔 작업이 이미 오류로 버려졌으면(409 의 state 에 든 fails 로
      // R8 이 오류 글과 함께 되돌린 것) 빼고 봅니다
      const lostAt = (m) => X.S.images[ev.req.id].fails.some((f) => (f.lost.w1 || 0) >= m.body.seq);
      const carried = X.net.some((m) => m.kind === 'analyze' && m.id === ev.req.id && m.body.seq > ev.req.body.seq && bodyToks(m.body).indexOf(t) >= 0
        && !lostAt(m) && (m.phase === 'req' || (m.phase === 'ans' && m.res.http === 202)));
      if (carried) { viol('I2n 더 새 요청이 실어 간 변경을 거절 때 화면에서 되돌림'); break; }
    }
  }
  if (lost) {
    // 연결이 돌아옴(resync): 지금 보는 사진과 받지 않은 변경이 있는 사진의 상태를 다시 받습니다
    const ids = ['A', 'B'].filter((id) => !X.S.images[id].removed && (X.C.current === id || Client.overlayTokens(X.C, id).length));
    // 실제 화면은 끊긴 뒤 '다음에 성공한 답'을 받을 때 online 을 압니다. late 면 따로 오는 사건으로 둡니다
    if (isNew(Client)) { if (late) { X.G.needOnline = true; } else { enqueue(X, Client.step(X.C, { t: 'online' }), viol); } }
    for (const id of ids) {
      if (isNew(Client)) {
        continue;
      } else if (id === X.C.current) {
        X.C.infoSeq += 1;
        X.net.push({ phase: 'req', kind: 'info', id: id, body: null, ctx: { seq: X.C.infoSeq, cont: null } });
      }
    }
  }
  return true;
}

function describe(m) {
  if (m.kind === 'analyze') {
    const b = m.body;
    const parts = [];
    if (b.method !== undefined) { parts.push('method=' + b.method); }
    if (b.value !== undefined) { parts.push('value=' + b.value); }
    for (const k of Object.keys(b.settings || {})) { parts.push(k + '=' + b.settings[k]); }
    return '분석 요청(' + m.id + (parts.length ? ', ' + parts.join(' ') : '') + ', 판 ' + b.base_version + (b.seq !== undefined ? ', seq ' + b.seq : '') + ')';
  }
  // [재수정 5차 R3-08] 줄 명령(축척·되돌리기·다시 하기·물체 빼기)이 서버에 닿는 걸음의 이름에는 판 번호를 적지 않습니다. 판 번호는 보낼 때
  // 화면이 받은 답에서 읽으므로 답이 닿은 차례에 따라 다르고, 이름에 있으면 합류 검사가 그 길들을 '다른 정해진 차례'로 보아 견주지
  // 않았습니다(X9b o2·Y10·X9a o2: 판 2 로 가 409 인 길과 판 3 으로 가 받아들여진 길). 이름은 누른 동작(종류·사진·축척 값)만 가립니다
  if (m.kind === 'scale') { return '축척 요청(' + m.id + ', ' + m.body.scale + ')'; }
  if (m.kind === 'info') { return '사진 정보 물음(' + m.id + ')'; }
  if (m.kind === 'load') { return '사진 읽기(' + m.id + (m.body && m.body.reload ? ', 다시 읽기' : '') + ')'; }
  if (m.kind === 'remove') { return '목록에서 빼기(' + m.id + ')'; }
  // (재수정 5차 앞에는 되돌리기·다시 하기·물체 빼기에도 판을 적어, 앞 동작의 답이 닿기 전에 누른 것과 닿은 뒤에 누른 것을 다른 요청으로
  // 보았습니다. 누른 때가 다르면 사용자 동작의 차례가 이미 다르므로 판이 없어도 견주지 않습니다)
  if (m.kind === 'undo') { return '되돌리기(' + m.id + ')'; }
  if (m.kind === 'redo') { return '다시 하기(' + m.id + ')'; }
  if (m.kind === 'edit') { return '물체 빼기(' + m.id + ')'; }
  if (m.kind === 'list') { return '목록(rev ' + m.rev + ')'; }
  if (m.kind === 'export') { return '내보내기'; }
  return m.kind;
}

function clientOf(sc) { return Rules.load(sc.client === 'old' ? 'old' : 'new'); }

/* 사건 하나를 적용한 다음 세계를 돌려줍니다(화면이 받지 않는 동작이면 null). 걸음에서 어긴 것은 viol 로 알립니다. */
function applyEvent(W, e, Client, sc, viol, Wstr) {
  const X = JSON.parse(Wstr || JSON.stringify(W));
  if (e.pre) { e.pre(X); }
  const hadExportAfter = Boolean(W.C.exportAfter);
  const ok = e.run(X, viol);
  if (ok === false) { return null; }
  // 이어서 내보내기가 내보냄·막힘 없이 사라졌으면 '그만둠'으로 한 번 셉니다
  if (hadExportAfter && !X.C.exportAfter && X.G.outcomes === W.G.outcomes) {
    X.G.outcomes += 1;
    // I6q(재수정 1차 func-2): 그만둘 때는 글('export-chain')이 남아야 합니다. 말없이 거둬도 되는 것은 그 사진이 목록에서 빠졌을 때뿐입니다
    // (화면의 알림은 3초 뒤 사라지므로, 글 없이 거두면 사용자는 내보내지 않은 것을 모름)
    const cid = W.C.exportAfter.id;
    const gone = cid && X.C.images[cid] && X.C.images[cid].gone;
    if (isNew(Client) && !X.G.chainNoted && !gone) { viol('I6q 걸어 둔 이어 내보내기를 글 없이 거둠'); }
    // I6s(재수정 3차 R2-02): 내가 뺀 사진 때문에 누른 내보내기가 내보내지도 알리지도 않고 사라짐(그 빼기의 답이 이어 내보내기보다 늦게
    // 닿으면 내보내므로 끝이 다름)
    if (isNew(Client) && !X.G.chainNoted && gone && X.G.removedByMe[cid]) { viol('I6s 뺀 사진 때문에 누른 내보내기가 사라짐'); }
  }
  delete X.G.chainNoted;
  // 화면이 조용해 보이는 동안 오류 글이 보이면 '사용자가 볼 수 있었음'으로 적습니다
  for (const id of ['A', 'B']) {
    if (X.G.errVisible[id] && !X.G.errSeen[X.G.errVisible[id]] && uiQuiet(X, id, Client)) { X.G.errSeen[X.G.errVisible[id]] = true; }
    // I5c: 화면의 오류 글 자리(명령으로 띄우고 지운 것)와 규칙이 아는 오류 글이 같아야 합니다(다르면 다음 분석이 그 글을 못 지움)
    if (isNew(Client) && Boolean(X.G.errText[id]) !== Client.hasError(X.C, id)) { viol('I5c 화면의 오류 글과 규칙이 아는 오류 글이 다름'); }
  }
  return X;
}

/* 정해 준 순서를 한 걸음씩 따라가는 걸음꾼(알려진 순서를 그대로 다시 만들 때 씁니다) */
function walker(sc) {
  const Client = clientOf(sc);
  let W = initialWorld(sc, Client);
  const found = [];
  const taken = [];
  return {
    world: () => W,
    labels: () => events(W, Client, sc).map((e) => e.label),
    /** 정규식에 맞는 사건이 정확히 하나일 때 그 사건을 일으킵니다. 없으면 null, 둘 이상이면 오류 */
    take(re) {
      const evs = events(W, Client, sc).filter((e) => re.test(e.label));
      const distinct = evs.filter((e, i) => evs.findIndex((x) => x.label === e.label) === i);
      if (distinct.length === 0) { return null; }
      if (distinct.length > 1) { throw new Error('사건이 둘 이상 맞음: ' + re + ' → ' + distinct.map((e) => e.label).join(' | ')); }
      const X = applyEvent(W, distinct[0], Client, sc, (kind) => found.push(kind));
      if (!X) { return null; }
      W = X;
      taken.push(distinct[0].label);
      return distinct[0].label;
    },
    /** 지금 상태의 보이는 것(합류 검사의 끝 상태와 같은 꼴) */
    vis: () => visKey(W, Client),
    found: found, taken: taken,
  };
}

function run(sc, options) {
  const opts = Object.assign({ max: 3000000, traces: 2, secs: 0, cf: true, cfMax: 400000, cfSamples: 300, cfSecs: 0, seed: 20261211 }, options || {});
  const Client = clientOf(sc);
  const t0 = Date.now();
  const root = opts.root || initialWorld(sc, Client);
  let terminalBad = 0;
  const index = new Map();
  const parent = [];
  const label = [];
  const edgeFrom = [];
  const edgeTo = [];
  const edgeLab = [];                 // 걸음의 이름 번호(합류 검사)
  const labIds = new Map();
  const labNames = [];
  const terminalVis = new Map();      // 끝 상태 번호 → 보이는 끝 상태
  const queue = [];
  const violations = {};
  let quietStates = 0;
  let quietChecks = 0;
  let terminals = 0;
  let flickerStates = 0;
  const flickerTraces = [];
  let capped = false;
  let found = false;
  // 상태 열쇠의 지문(같은 상태를 한 번만 펼치려고). 한 번에 재는 crypto.hash 가 있으면 그것을 씀(node 21.7 이상. 값은 같음)
  const digest = crypto.hash ? (s) => crypto.hash('md5', s, 'base64') : (s) => crypto.createHash('md5').update(s).digest('base64');
  const push = (W, from, lab) => {
    if (isNew(Client)) { canonAsks(W); canonStamps(W); }
    const key = keyOf(W);
    const d = digest(key);
    let idx = index.get(d);
    if (idx === undefined) {
      idx = parent.length;
      index.set(d, idx);
      parent.push(from);
      label.push(lab);
      queue.push(key);
    }
    if (from >= 0) {
      let l = labIds.get(lab);
      if (l === undefined) { l = labNames.length; labIds.set(lab, l); labNames.push(lab); }
      edgeFrom.push(from); edgeTo.push(idx); edgeLab.push(l);
    }
    return idx;
  };
  const traceOf = (idx, extra) => {
    const steps = [];
    for (let i = idx; i > 0; i = parent[i]) { steps.push(label[i]); }
    steps.reverse();
    if (extra) { steps.push(extra); }
    return steps;
  };
  const note = (kind, idx, extra) => {
    if (!violations[kind]) { violations[kind] = { count: 0, traces: [] }; }
    violations[kind].count += 1;
    if (violations[kind].traces.length < opts.traces) { violations[kind].traces.push(traceOf(idx, extra)); }
  };
  push(root, -1, '처음');
  let head = 0;
  const terminalIdx = [];
  while (head < queue.length) {
    if (parent.length > opts.max) { capped = true; break; }
    if (opts.secs && (head & 1023) === 0 && Date.now() - t0 > opts.secs * 1000) { capped = true; break; }
    // 변종 시험: 어김을 하나라도 찾았으면 더 볼 까닭이 없습니다(합류 검사도 건너뜀)
    if (opts.stopAtFirst && Object.keys(violations).length) { found = true; capped = true; break; }
    const idx = head;
    const Wstr = queue[head];
    const W = JSON.parse(Wstr);
    queue[head] = null;
    head += 1;
    // 조용한 상태마다 불변식
    let allQuiet = true;
    let badHere = false;
    for (const id of ['A', 'B']) {
      if (quiet(W, id, Client, sc)) {
        quietChecks += 1;
        checkQuiet(W, id, Client, sc, (kind) => { badHere = true; note(kind, idx); });
      } else {
        allQuiet = false;
      }
    }
    if (allQuiet) { quietStates += 1; }
    if (flickers(W, Client)) {
      flickerStates += 1;
      if (flickerTraces.length < 1) { flickerTraces.push(traceOf(idx)); }
    }
    const evs = events(W, Client, sc);
    let system = 0;
    for (const e of evs) {
      const pending = [];
      const X = applyEvent(W, e, Client, sc, (kind) => pending.push(kind), Wstr);
      if (!X) { continue; }
      if (!e.user) { system += 1; }
      push(X, idx, e.label);
      for (const kind of pending) { note(kind, idx, e.label + '   ← 이 걸음에서 어김'); }
    }
    if (system === 0) {
      // 쉬는 상태: 사용자가 더 움직이지 않으면 아무 일도 일어나지 않습니다
      terminals += 1;
      terminalIdx.push(idx);
      if (isNew(Client)) { terminalVis.set(idx, visKey(W, Client)); }
      if (badHere) { terminalBad += 1; }
      if (W.G.clicks !== W.G.outcomes) { note('I6 누른 내보내기의 끝(내보냄·막힘·그만둠)이 한 번이 아님', idx); }
      // I3q(재수정 1차 func-3): 쉬는 상태에서는 줄에 둔 사용자 명령이 남아 있지 않습니다(보냈거나, 사진을 옮겨·되돌릴 것이 없어 버림)
      if (isNew(Client) && W.C.queue && W.C.queue.length) { note('I3q 줄에 둔 사용자 명령이 쉬는 상태에도 남음', idx); }
      // I3n(재수정 1차 func-5, loseLoad 시나리오만): 사용자가 고른 사진의 읽기 답을 끊김에 잃었어도, 연결이 돌아온 뒤 쉬는 상태에서는
      // 그 사진을 보고 있어야 합니다(읽기 답이 끊기기 전에 닿은 차례와 같은 끝)
      if (isNew(Client) && sc.loseLoad && W.G.chosen && !W.C.current && !W.C.loading && !W.S.images[W.G.chosen].removed) {
        note('I3n 고른 사진의 읽기 답을 끊김에 잃은 뒤 연결이 돌아와도 보는 사진이 빈 채 남음', idx);
      }
      for (const id of ['A', 'B']) {
        if (!quiet(W, id, Client, sc)) { note('멈춤: 더 일어날 일이 없는데 조용하지 않음', idx); }
      }
    }
  }
  // 순서 수: 처음 상태에서 끝 상태(더 일어날 시스템 사건이 없음)까지의 서로 다른 길의 수
  let paths = null;
  if (!capped) {
    const n = parent.length;
    const outDeg = new Int32Array(n);
    const adjStart = new Int32Array(n + 1);
    for (let i = 0; i < edgeFrom.length; i += 1) { adjStart[edgeFrom[i] + 1] += 1; }
    for (let i = 0; i < n; i += 1) { adjStart[i + 1] += adjStart[i]; }
    const fill = adjStart.slice(0, n);
    const adj = new Int32Array(edgeFrom.length);
    for (let i = 0; i < edgeFrom.length; i += 1) { adj[fill[edgeFrom[i]]] = edgeTo[i]; fill[edgeFrom[i]] += 1; outDeg[edgeFrom[i]] += 1; }
    // 끝에서부터 길의 수를 셉니다(그래프에 되돌아오는 길이 없음: 사건마다 무엇인가가 줄거나 번호가 오름)
    const count = new Array(n).fill(null);
    const order = [];
    const state = new Uint8Array(n);
    const stack = [0];
    while (stack.length) {
      const v = stack[stack.length - 1];
      if (state[v] === 0) {
        state[v] = 1;
        for (let j = adjStart[v]; j < adjStart[v + 1]; j += 1) { if (state[adj[j]] === 0) { stack.push(adj[j]); } }
      } else {
        stack.pop();
        if (state[v] === 1) { state[v] = 2; order.push(v); }
      }
    }
    for (const v of order) {
      if (adjStart[v] === adjStart[v + 1]) { count[v] = 1n; continue; }
      let c = 0n;
      for (let j = adjStart[v]; j < adjStart[v + 1]; j += 1) { c += count[adj[j]]; }
      count[v] = c;
    }
    paths = count[0].toString();
  }
  // 합류 검사(D7)
  let cf = null;
  if (opts.cf && isNew(Client) && !sc.noCf && !found) {
    const kind = 'CF 합류: 같은 사용자 동작·서버 쪽 사건 차례인데 답이 닿는 차례에 따라 끝 상태가 다름';
    cf = confluence({ n: parent.length, expanded: head, edgeFrom, edgeTo, edgeLab, labNames, terminalVis, capped, opts },
      (ta, tb, va, vb) => {
        if (!violations[kind]) { violations[kind] = { count: 0, traces: [] }; }
        violations[kind].count += 1;
        if (violations[kind].traces.length < opts.traces) {
          violations[kind].traces.push(ta.concat(['(끝 상태) ' + va, '── 같은 정해진 차례의 다른 길 ──'], tb, ['(끝 상태) ' + vb]));
        }
      });
  }
  const total = Object.keys(violations).reduce((s, k) => s + violations[k].count, 0);
  return { name: sc.name, client: Client.name, rules: Client.file, cf: cf, flags: sc.flags || null, states: parent.length, edges: edgeFrom.length,
    quietStates: quietStates, quietChecks: quietChecks, terminals: terminals, terminalBad: terminalBad, paths: paths, flickerStates: flickerStates, flickerTraces: flickerTraces,
    violationStates: total, violations: violations, capped: capped, stoppedAtFirst: found, ms: Date.now() - t0 };
}

/* 구조상 어쩔 수 없는 다름: 같은 사진에 작업 오류(사진 상태로 옴)와 요청 거절(그 요청의 400 답으로 옴)이 둘 다 떴고, 글 자리가
   하나라 나중에 화면에 닿은 글이 보이는 것. 400 답에는 rev 가 없어 서버가 어느 것을 먼저 만들었는지 화면이 알 수 없습니다.
   그 밖(보이는 설정·받지 않은 변경·표시·목록·내보내기, 글이 있고 없음)은 같아야 합니다 */
function structural(a, b) {
  const x = JSON.parse(a);
  const y = JSON.parse(b);
  let differs = false;
  for (const id of Object.keys(x.img)) {
    const ex = x.img[id] && x.img[id].err;
    const ey = y.img[id] && y.img[id].err;
    if (ex === ey) { continue; }
    if (!ex || !ey || ex.split(':')[0] === ey.split(':')[0]) { return false; }
    x.img[id].err = y.img[id].err = 'two-errors';
    differs = true;
  }
  return differs && JSON.stringify(x) === JSON.stringify(y);
}

/* 답이 화면에 닿는 걸음(묻던 작업의 끝을 받음 포함)만 '자유로운' 걸음입니다. 사용자 동작·요청이 서버에 닿음·작업이 끝남·다른 창·
   0.5초·5초 물음·연결 끊김은 '정해진' 걸음입니다.
   [재수정 5차 R3-08] 읽기만 하는 요청(사진 정보 물음)이 서버에 닿는 걸음도 자유로운 걸음입니다: 서버 상태를 바꾸지 않고 답의 내용만
   닿은 때에 달려 있으므로, 사용자에게는 답이 늦게 닿은 것과 같습니다(예전에는 정해진 걸음이라 그 차례만 다른 길을 견주지 않았음) */
const FREE = /^(화면이 (답을 받음|목록 답을 받음|작업 )|서버가 받음: 사진 정보 물음)/;

/* 합류 검사(D7). 정해진 걸음의 차례가 같은 길들의 끝 상태(조용한 끝 상태)는 보이는 것이 같아야 합니다.
   부분집합 구성: 처음 상태에서 자유로운 걸음으로 닿는 상태들의 모임에서 시작해, 정해진 걸음 하나마다 다음 모임을 만듭니다.
   한 모임 안의 끝 상태들은 같은 정해진 차례로 닿은 것이므로 visKey 가 같아야 합니다.
   그래프가 작으면(상태 cfMax 개 이하이고 끝까지 돎) 모든 모임을 보고, 크거나 한도에서 멈췄으면 씨앗을 정한 무작위 길 cfSamples 개의
   정해진 차례를 따라 모임을 만들어 봅니다(그때 아직 펼치지 않은 상태는 끝 상태가 아니므로 견주지 않음). */
function confluence(g, report) {
  const t0 = Date.now();
  const n = g.n;
  const free = g.labNames.map((l) => FREE.test(l));
  const start = new Int32Array(n + 1);
  for (let i = 0; i < g.edgeFrom.length; i += 1) { start[g.edgeFrom[i] + 1] += 1; }
  for (let i = 0; i < n; i += 1) { start[i + 1] += start[i]; }
  const fill = start.slice(0, n);
  const to = new Int32Array(g.edgeFrom.length);
  const lab = new Int32Array(g.edgeFrom.length);
  for (let i = 0; i < g.edgeFrom.length; i += 1) { const f = g.edgeFrom[i]; to[fill[f]] = g.edgeTo[i]; lab[fill[f]] = g.edgeLab[i]; fill[f] += 1; }
  const mark = new Int32Array(n);
  let gen = 0;
  const closure = (seeds) => {
    gen += 1;
    const out = [];
    const stack = [];
    for (const s of seeds) { if (mark[s] !== gen) { mark[s] = gen; out.push(s); stack.push(s); } }
    while (stack.length) {
      const v = stack.pop();
      for (let j = start[v]; j < start[v + 1]; j += 1) {
        if (free[lab[j]] && mark[to[j]] !== gen) { mark[to[j]] = gen; out.push(to[j]); stack.push(to[j]); }
      }
    }
    out.sort((a, b) => a - b);
    return out;
  };
  let bad = 0;
  let skipped = 0;
  const seenBad = new Set();
  // 정해진 차례 sigma 를 따라 처음 상태에서 target 까지 가는 길 하나(보고용)
  const witness = (sigma, target) => {
    const key = (v, k) => v * (sigma.length + 1) + k;
    const prev = new Map();
    prev.set(key(0, 0), null);
    const q = [[0, 0]];
    while (q.length) {
      const [v, k] = q.shift();
      if (v === target && k === sigma.length) {
        const steps = [];
        let cur = key(v, k);
        while (prev.get(cur)) { const p = prev.get(cur); steps.push(g.labNames[p.l]); cur = p.from; }
        return steps.reverse();
      }
      for (let j = start[v]; j < start[v + 1]; j += 1) {
        let k2 = -1;
        if (free[lab[j]]) { k2 = k; } else if (k < sigma.length && lab[j] === sigma[k]) { k2 = k + 1; }
        if (k2 < 0) { continue; }
        const kk = key(to[j], k2);
        if (!prev.has(kk)) { prev.set(kk, { from: key(v, k), l: lab[j] }); q.push([to[j], k2]); }
      }
    }
    return ['(길을 다시 찾지 못함)'];
  };
  const compare = (set, sigmaOf) => {
    let first = -1;
    let firstVis = null;
    for (const v of set) {
      const vis = g.terminalVis.get(v);
      if (vis === undefined) { continue; }
      if (first < 0) { first = v; firstVis = vis; continue; }
      if (vis !== firstVis) {
        if (structural(firstVis, vis)) { skipped += 1; continue; }
        const key = firstVis + '|' + vis;
        if (!seenBad.has(key)) {
          seenBad.add(key);
          bad += 1;
          const sigma = sigmaOf();
          report(witness(sigma, first), witness(sigma, v), firstVis, vis);
        }
        return;
      }
    }
  };
  const next = (set) => {
    const by = new Map();
    for (const v of set) {
      for (let j = start[v]; j < start[v + 1]; j += 1) {
        if (free[lab[j]]) { continue; }
        let arr = by.get(lab[j]);
        if (!arr) { arr = []; by.set(lab[j], arr); }
        arr.push(to[j]);
      }
    }
    return by;
  };
  const secs = g.opts.cfSecs || 0;
  if (!g.capped && n <= g.opts.cfMax) {
    const seen = new Set();
    const par = [-1];
    const parLab = [-1];
    const work = [[closure([0]), 0]];
    seen.add(work[0][0].join(','));
    let sets = 0;
    let stopped = false;
    while (work.length) {
      if (secs && (sets & 255) === 0 && Date.now() - t0 > secs * 1000) { stopped = true; break; }
      const [set, si] = work.pop();
      sets += 1;
      compare(set, () => { const sg = []; for (let i = si; i > 0; i = par[i]) { sg.push(parLab[i]); } return sg.reverse(); });
      for (const [l, targets] of next(set)) {
        const s2 = closure(targets);
        const k = s2.join(',');
        if (!seen.has(k)) { seen.add(k); par.push(si); parLab.push(l); work.push([s2, par.length - 1]); }
      }
    }
    return { mode: 'full', sets: sets, stopped: stopped, differing: bad, structural: skipped, ms: Date.now() - t0 };
  }
  // 표본: 씨앗을 정한 무작위 길
  let seed = g.opts.seed >>> 0;
  const rand = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
  let walks = 0;
  for (let k = 0; k < g.opts.cfSamples; k += 1) {
    if (secs && Date.now() - t0 > secs * 1000) { break; }
    // 무작위 길 하나: 정해진 걸음의 차례를 모읍니다
    const sigma = [];
    let v = 0;
    for (let guard = 0; guard < 400 && start[v + 1] > start[v]; guard += 1) {
      const j = start[v] + Math.floor(rand() * (start[v + 1] - start[v]));
      if (!free[lab[j]]) { sigma.push(lab[j]); }
      v = to[j];
    }
    let set = closure([0]);
    compare(set, () => []);
    for (let i = 0; i < sigma.length; i += 1) {
      const l = sigma[i];
      const targets = [];
      for (const u of set) { for (let j = start[u]; j < start[u + 1]; j += 1) { if (lab[j] === l) { targets.push(to[j]); } } }
      if (!targets.length) { break; }
      set = closure(targets);
      compare(set, () => sigma.slice(0, i + 1));
    }
    walks += 1;
  }
  return { mode: 'sample', walks: walks, differing: bad, structural: skipped, ms: Date.now() - t0 };
}

module.exports = { run, walker, initialWorld, events, quiet, keyOf, confluence, visKey };

if (require.main === module) {
  const scenarios = require('./scenarios.js');
  const args = process.argv.slice(2);
  const want = args[0] || 'all';
  const arg = (name) => { const i = args.indexOf(name); return i >= 0 ? (args[i + 1] || '') : null; };
  const list = scenarios.filter((s) => want === 'all' || s.name === want || s.group === want);
  const results = [];
  for (const sc0 of list) {
    const sc = Object.assign({}, sc0);
    if (arg('--client')) { sc.client = arg('--client'); }
    const r = run(sc, { max: Number(arg('--max') || 3000000), secs: Number(arg('--secs') || 0), cf: arg('--no-cf') === null,
      cfSecs: Number(arg('--cf-secs') || 0), traces: Number(arg('--traces') || 2) });
    results.push(r);
    console.log([r.client, r.name, '상태 ' + r.states, '걸음 ' + r.edges, '조용한 상태 ' + r.quietStates, '끝 상태 ' + r.terminals,
      '순서 ' + (r.paths || '(한도에서 멈춤)'), '어김 ' + r.violationStates, '깜박임 ' + r.flickerStates, r.ms + 'ms' + (r.capped ? ' 한도에서 멈춤' : ''),
      r.cf ? '합류 ' + r.cf.mode + ' ' + (r.cf.sets || r.cf.walks) + ' ' + r.cf.ms + 'ms' : '합류 -'].join(' | '));
    if (arg('--flicker') !== null && r.flickerTraces.length) {
      console.log('   깜박임의 한 예(서버가 받아 쥐고 있는 값이 화면에 보이지 않는 상태)');
      r.flickerTraces[0].forEach((t, i) => console.log('      ' + (i + 1) + '. ' + t));
    }
    for (const kind of Object.keys(r.violations)) {
      console.log('   어김 [' + kind + '] ' + r.violations[kind].count + '곳');
      r.violations[kind].traces.slice(0, Number(arg('--show') || 1)).forEach((t, n) => {
        if (n > 0) { console.log('      ── 다른 예 ──'); }
        t.forEach((s, i) => console.log('      ' + (i + 1) + '. ' + s));
      });
    }
  }
  if (arg('--json')) { require('fs').writeFileSync(arg('--json'), JSON.stringify(results, null, 1)); }
}
