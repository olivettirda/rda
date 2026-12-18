'use strict';
/* 변종: 규칙 파일(plantimg/app/static/sync.js) 또는 서버 모형(server_rules.js)의 글자 한 군데를 바꾼 사본으로 탐색기를 돌려,
   탐색기가 그 잘못을 어김으로 잡는지 봅니다(탐색기 자신의 시험). 설계 모형은 스위치(flags)로 변종을 만들었으나 진짜 규칙 파일에는
   스위치가 없으므로 글자를 바꿉니다. 바꿀 글자(find)는 파일에 꼭 한 번 있어야 합니다(규칙 파일이 바뀌어 글자가 없어지거나 둘이
   되면 변종을 만들지 않고 실패합니다. tests/unit/test_app_sync_orders.py 가 봄).

   ONE: 화면 하나 탐색기(explore.js)로 돌리는 것. 앞 17개는 PLAN 18.3 의 표(1판 10개 + 2판 7개), 뒤의 D 는 이번에 메운 구멍을
        되돌린 것입니다.
        expect: 어김을 찾아도 멈추지 않고 20초 한도로 돌려 잰 '걸린 검사' 이름(이름의 앞 낱말).
        slow: 그렇게 돌리면 20초 한도에 걸리는 변종. 시험은 이것만 어김을 하나 찾으면 멈추게 돌리고(--first), 걸린 검사가 expect
              안에 있는지 봅니다. slow 가 아닌 변종은 끝까지 돌려 걸린 검사가 expect 와 같은지 봅니다.
        expectOrder: D 항목의 이름 붙은 순서(replay.js 의 D_ORDERS)를 같은 사본으로 밟았을 때 걸린 검사.
        secs: 이 변종만의 시간 한도(--secs 보다 길 때만 씀). 넓은 시나리오에서 어김을 찾는 데 20초 가까이 걸려, 다른 일과 함께 돌면
              한도를 넘는 변종(R-d4BackNoSend: 혼자 약 19초)에 줍니다(재수정 1차).
   TWO: 화면 둘 탐색기(explore2.js)로 돌리는 것(m1~m5). ok: true 는 바꿔도 어김이 없어야 하는 변종(m3: 판 번호 힌트는 409 를 줄이는
        것일 뿐 끝 상태는 같음).
   쓰는 법: node mutants.js [이름,이름…|all|one|two] [--secs 20] [--first | --auto] [--json]
     --first: 어김을 하나 찾으면 멈춤. --auto: slow 인 변종만 --first 로 돌림(시험이 쓰는 꼴)
   모듈로: apply(m) → {rules, server} (임시 파일 경로), list() */
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const Rules = require('./rules.js');

const ONE = [
  // ---- PLAN 18.3 의 17개 ----
  { name: 'noRev', expect: ['CF', 'I1', 'I1s', 'I3', 'I3b', 'I3v', 'I8'], scenario: 'k1-toggle-scale', why: '옛 사진 상태도 받아들임',
    edits: [{ find: '    if (sy.rev < im.rev) { return false; }                         // 늦게 온 옛 답\n', replace: '' },
      { find: '    const same = sy.rev === prev && im.snap !== null;\n', replace: '    const same = false;\n' }] },
  { name: 'noAckDrop', expect: ['I1', 'I1s'], scenario: 'k1-toggle-scale', why: '적용된 변경을 지우지 않음',
    edits: [{ find: '      dropUpTo(im, sy.applied[me] || 0);\n', replace: '' }] },
  { name: 'dropAllOnDone', expect: ['I2'], scenario: 'k8-toggle-number', why: '끝나면 받지 않은 변경까지 지움',
    edits: [{ find: '      dropUpTo(im, sy.applied[me] || 0);\n',
      replace: '      dropUpTo(im, sy.applied[me] || 0);\n      if (snap.analyzed && evs.some((x) => x.t === \'done\')) { im.ov = {}; }\n' }] },
  // noMut: 재수정 2차에서 더한 검사 I3k(이 화면만 바꾸는 사진의 요청이 앞 답이 늦은 탓에 판 충돌)도 이 변종을 잡았습니다(가는 중인 분석
  // 요청을 도는 중으로 치지 않아, 그동안 누른 편집이 줄에 서지 않고 옛 판 번호로 나감). 재수정 3차(사진마다 한 줄)부터는 줄 명령이 앞
  // 답과 판이 오른 사진 상태도 기다리므로 s1 에서 I3k 는 더 나오지 않고 CF·I6 으로 잡힙니다(잰 값. 2차 앞의 적어 둔 것과 같음)
  // [재수정 6차] 화면이 [내보내기]를 막는 때가 답이 닿는 차례에 따라 갈림(I6k). 예전의 CF·I6(이어 내보내기)는 그 갈래가 없어짐
  { name: 'noMut', expect: ['I6k'], scenario: 's1-any2-error', why: '가는 중인 요청을 도는 중으로 치지 않음',
    edits: [{ find: 'return Boolean(im && (pendingOf(im) || (st.mut[id] || 0) > 0 || im.unsure));', replace: 'return Boolean(im && pendingOf(im));' }] },
  // [재수정 6차] 같은 뜻: 서버가 창마다 보낸 차례(cseq)로 처리해 같은 창의 옛 번호 요청이 더 새 요청 뒤에 닿지 않음(k5 어김 0)
  { name: 'noStale', expect: [], ok: true, scenario: 'k5-toggle-toggle', file: 'server', why: '서버가 옛 번호의 요청을 409 stale_request 로 거절하지 않음',
    edits: [{ find: '  if (sync && body.seq < (img.seen[body.client] || 0)) {', replace: '  if (false) {' }] },
  // [재수정 6차] I2n 은 더 나오지 않음(줄 명령이 cseq 차례로 닿아 그 갈래가 없음). ACC·CF·I2 로 잡힘
  { name: 'dropOnHeld', expect: ['ACC', 'CF', 'I2'], scenario: 'c1-toggle-number-error', why: '서버가 쥐면 바로 지움(C-1 이 다시 생김)',
    edits: [{ find: '      dropUpTo(im, sy.applied[me] || 0);\n',
      replace: '      dropUpTo(im, sy.applied[me] || 0);\n      if (snap.analyzed && sy.pending) { dropUpTo(im, (sy.pending.acks || {})[me] || 0); }\n' }] },
  { name: 'doneClearsAll', expect: ['I2'], scenario: 'k3-toggle-scale-error', why: '끝남이 오류 글을 늘 지움',
    edits: [{ find: '          const clear = Boolean(im.err) && gone(im.err);', replace: '          const clear = Boolean(im.err);' }] },
  // [재수정 7차] 서버가 다시 실린 옛 값을 얹지 않게 된 뒤로(24.8 의 67) 받아들인 설정(ACC)·거절 때 되돌림(I2n)으로는 걸리지 않고, 작업 오류를
  // 받기 전에 다시 고른 길과 받은 뒤에 다시 고른 길의 끝에 남는 오류 글이 다른 것(CF)으로 걸립니다. 예전 시나리오 c12-toggle2-number-error
  // 에서도 CF 로 잡히지만 끝까지 도는 데 약 71초(상태 285,026)가 걸려, 누른 차례를 정한 r7-c6(상태 32,422, 약 9초)으로 옮겼습니다
  { name: 'noCover', expect: ['CF'], scenario: 'r7-c6-toggle2-number-err', why: '더 새 요청이 실어 갔는지 보지 않고 되돌림',
    edits: [{ find: '    return im.ok > L || im.flying.some((s) => s > L) || im.maybe.some((s) => s > L) || Boolean(im.qana);', replace: '    return false;' }] },
  { name: 'timerClears', expect: ['I5k'], scenario: 'c1-toggle-number-error', why: '0.5초 타이머의 보내기도 오류 글을 지움',
    edits: [{ find: '    if (im.err && (byUser || im.err.user)) {', replace: '    if (im.err) {' }] },
  { name: 'rejectDropsAll', expect: ['ACC', 'CF'], slow: true, scenario: 'c10-bad-value-error', why: '거절 때 그 번호까지의 칸을 모두 지움',
    edits: [{ find: '              revert(im, lo, seq, appliedOf(st, im));', replace: '              dropUpTo(im, seq);' }] },
  { name: 'analyzedGate', expect: ['CF', 'I1s'], scenario: 'f2-unanalyzed-other-undo', why: '분석한 사진일 때만 적용된 변경을 지움(F2 를 되돌림)',
    edits: [{ find: '      dropUpTo(im, sy.applied[me] || 0);\n', replace: '      if (snap.analyzed) { dropUpTo(im, sy.applied[me] || 0); }\n' }] },
  // [재수정 6차] 이어 내보내기가 없어져 I6 대신 화면이 [내보내기]를 막는 때가 차례에 따라 갈리는 것(I6k)으로 잡힘
  { name: 'unsureAny', expect: ['I6k'], slow: true, scenario: 'f3-lose-late-export', why: '아무 사진 정보 답이나 끊김의 모름을 풂(F3 를 되돌림)',
    edits: [{ find: '          if (im && ctx.ug === im.ug) {', replace: '          if (im && ctx.sure) {' }] },
  { name: 'noView', expect: ['I3v'], scenario: 'v1-undo-other', why: '409 의 사진 상태를 받아들일 때 화면에 알리지 않음',
    edits: [{ find: '  function adoptConflict(st, snap, out, ask) {\n    return adopt(st, snap, out, ask);',
      replace: '  function adoptConflict(st, snap, out, ask) {\n    const o2 = []; const r = adopt(st, snap, o2, ask); for (const c of o2) { if (c.c !== \'view\') { out.push(c); } } return r;' }] },
  { name: 'rejectNoCover', expect: ['ACC', 'I2n'], slow: true, scenario: 'f13-bad-toggle-number2', why: '거절된 요청의 칸을 더 새 요청이 실어 가도 되돌림(F13 을 되돌림)',
    edits: [{ find: '            const newer = Boolean(im) && (covers(im, seq) || st.wait === id);', replace: '            const newer = false;' }] },
  { name: 'noListGuard', expect: ['CF', 'I2'], scenario: 'l3-list-late-reopen', why: '옛 목록 답도 씀',
    edits: [{ find: "      if (ev.tag !== undefined && ev.tag !== st.openGen) { out.push({ c: 'relist' }); return; }\n", replace: '' },
      { find: '        if (ev.rev < st.listRev) { return; }\n', replace: '' }] },
  { name: 'noRejectErr', expect: ['I2'], slow: true, scenario: 'c10-bad-value-error', why: '거절의 오류 글을 띄우지 않음',
    edits: [{ find: '            } else if (im && !im.gone) {\n              const r = { seq: seq,', replace: '            } else if (false) {\n              const r = { seq: seq,' }] },
  { name: 'noReload', expect: ['I3L'], scenario: 'f5c-steal', why: '읽혀 있지 않은 줄 알아도 다시 읽지 않음',
    edits: [{ find: '          if (trusted && !st.loaded) {', replace: '          if (false) {' }] },
  // ---- 이번에 메운 구멍(D1~D8)을 되돌린 것 ----
  // 재수정 3차: 빼기·편집·되돌리기가 그 사진의 분석과 줄을 기다리게 되어(사진마다 한 줄), 빼기·편집의 409 갈래(D4·func-1·SUITE-01)는 이 화면이
  // 모르는 다른 창의 작업이 있을 때만 닿습니다. 그 변종의 시나리오를 다른 창이 든 d4x·d4y·d4z·r1x 로 옮겼습니다(scenarios.js)
  // [재수정 6차] I5r 갈래는 cseq 차례로 생기지 않음(이름 붙은 순서도 HELD). 시나리오에서 CF 로 잡힘
  // [재수정 7차] 시나리오에서 I5r 로도 잡힘(더 잡음. 이름 붙은 순서는 예전처럼 I5r)
  { name: 'D1-noReopenInfo', expect: ['CF', 'I5r'], expectOrder: ['I5r'], scenario: 'd1-remove-reopen-switch-error', d: 'D1', why: '다시 연 사진의 상태를 다른 사진을 고른 사이에 받아 두지 않음',
    edits: [{ find: "          if (http === 200 && res.state !== 'error' && im && !im.gone && im.snap === null && im.rev > 0) {\n            out.push({ c: 'http', kind: 'info', id: id, ctx: {} });\n          }\n", replace: '' }] },
  { name: 'D2-dropOnReject', expect: ['ACC'], slow: true, expectOrder: ['ACC'], scenario: 'f13-bad-toggle-number2', d: 'D2', why: '거절 때 앞 요청이 실은 내 값으로 돌리지 않고 지움',
    edits: [{ find: '        if (e) { im.ov[slot] = clone(e.vals[slot]); } else { delete im.ov[slot]; }', replace: '        delete im.ov[slot];' }] },
  // [재수정 7차] 바로 띄운 옛 거절 글이 보이는 채로 누른 내보내기를 서버가 막지 않으므로(마지막 요청은 받아들여짐) I6e 로도 잡힘(더 잡음)
  { name: 'D3-rejectNow', expect: ['CF', 'I6e'], expectOrder: ['CF'], scenario: 'd3-bad-number-export', d: 'D3', why: '더 새 요청이 가는 중이어도 옛 요청의 거절 글을 바로 띄움',
    edits: [{ find: '              if (newer) {\n', replace: '              if (false) {\n' }] },
  { name: 'D4-noRewait', expect: ['I4w'], expectOrder: ['I4w'], scenario: 'd4x-number-remove-other', d: 'D4', why: '빼기가 거절돼도 그만둔 숫자를 다시 기다리지 않음',
    edits: [{ find: '          if (ctx.hadWait && !st.wait', replace: '          if (false && ctx.hadWait && !st.wait' }] },
  { name: 'D4-noAwaySend', expect: ['I4w'], slow: true, expectOrder: ['I4w'], scenario: 'd4y-number-remove-switch-other', d: 'D4', why: '빼기 답이 오기 전에 다른 사진으로 옮겼으면 빼기가 거절돼도 그 숫자를 보내지 않음',
    edits: [{ find: '          if (ctx.hadWait && (id !== st.current', replace: '          if (false && ctx.hadWait && (id !== st.current' }] },
  // [재수정 6차] 같은 뜻(이 시나리오에서): 빼기·다시 열기·분석 요청이 한 창의 cseq 차례로 닿아 빼기 전에 보낸 요청이 다시 연 뒤에 닿지
  // 않음(c9 어김 0, 이름 붙은 순서는 HELD). 다른 창이 빼고 다시 연 때의 열기 번호 검사는 서버 시험(test_app_sync_api 의 opened)이 봄
  { name: 'D5-noOpened', expect: [], ok: true, slow: true, expectOrder: ['I7'], scenario: 'c9-remove-reopen-error', d: 'D5', why: '분석 요청에 열기 번호를 싣지 않음',
    edits: [{ find: "    if (sy && typeof sy.opened === 'number') { b.opened = sy.opened; }\n", replace: '' }] },
  { name: 'D6-anyAsk', expect: ['I3d'], slow: true, expectOrder: ['I3d'], scenario: 'f5c-steal', d: 'D6', why: '같은 rev 의 먼저 물은 답도 화면에 보임',
    edits: [{ find: '      if (ask === undefined || ask <= im.vask) { return true; }    // 같은 rev 의 먼저 물은 답: 보이는 값을 바꾸지 않음(D6)\n      im.vask = ask;',
      replace: '      im.vask = ask || 0;' }] },
  { name: 'D7-noViewing', expect: ['CF'], expectOrder: ['CF'], scenario: 'c7a-number-other-error-tick', d: 'D7', why: '줄곧 보고 있던 사진의 남의 작업 오류를 기다림을 본 때만 알림',
    edits: [{ find: '          const watched = prev > 0 && (prev >= f.since || viewing);', replace: '          const watched = prev > 0 && prev >= f.since;' }] },
  // [재수정 7차] 같은 뜻(ok)이 됨. 예전에는 옛 값을 다시 실은 더 새 요청이 작업 오류를 덮었다가(글이 뜸) 그 요청의 답을 잃으면 끊김 글이
  // 그 위에 뜨고, 덮개를 거둘 때 오류 글을 다시 띄워야 했습니다. 이제 분석한 사진의 작업 오류는 다시 고른 칸만 덮으므로(covers 의 byJob),
  // 덮개를 거둘 때 되돌릴 칸이 남는 길은 '답을 잃음(옛 값으로 되돌림) → 오류 글 → 덮개 거둠' 하나이고 그때 오류 글은 이미 맨 위에 떠
  // 있습니다. 이 변종으로 c4-lost-error 를 끝까지(상태 241,078) 돌려도, 다시 고르는 꼴 r7-c7(상태 25,768)과 끊김 둘(상태 91,288)을 돌려도
  // 어김 0 입니다(PLAN 24.18). 그 줄은 지우지 않고 두며, 이름 붙은 순서는 새 규칙과 이 변종 모두에서 어김 0 인지 봅니다
  { name: 'D7-noAgain', expect: [], ok: true, expectOrder: [], scenario: 'r7-c7-toggle2-lose-err', d: 'D7', why: '덮였던 오류의 칸을 되돌릴 때 그 글을 다시 띄우지 않음',
    edits: [{ find: '    if (out && lost.length && top && top === im.err', replace: '    if (false && out && lost.length && top && top === im.err' }] },
  { name: 'D7-relNoRevert', expect: ['CF'], expectOrder: ['CF'], scenario: 'd7a-bad-toggle-number-pick', d: 'D7', why: '미뤄 둔 거절을 기다리던 숫자를 그만둘 때 띄우면서 그 칸을 되돌리지 않음',
    edits: [{ find: '    if (im.snap && im.snap.analyzed && !covers(im, r.seq)) {', replace: '    if (false) {' }] },
  { name: 'D7-revertApplied', expect: ['I1', 'I1s'], expectOrder: ['I1', 'I1s'], scenario: 'd7b-number-toggle-bad-pick', d: 'D7', why: '되돌린 값이 서버가 이미 적용한 번호의 것이어도 보낼 설정으로 둠',
    edits: [{ find: '    for (const slot of back) { if (im.ov[slot] && im.ov[slot].seq <= (applied || 0)) { delete im.ov[slot]; } }', replace: '' }],
    // [재수정 7차] 서버가 아는 화면의 분석 요청은 판 번호를 보지 않아(knownV) 이 시나리오의 판 충돌 409 가 생기지 않으므로, 그 409 뒤에 되돌린
    // 값이 남는 갈래에 닿지 않습니다(이 줄만 되돌리면 bad 가 든 시나리오 12 개 모두 어김 0: logs/refix7_d7_probe.log). 그래서 서버 모형의
    // knownV 도 함께 끕니다(겹 막음. knownV 만 끄면 d7b 어김 0, 둘 다 끄면 I1·I1s)
    serverEdits: [{ find: '  const knownV = S.opts.sync && validName(body.client) && validCount(body.seq) && S.clients.indexOf(body.client) >= 0;',
      replace: '  const knownV = false;' }] },
  { name: 'D8-poll404', expect: ['CF', 'I1', 'I1s', 'I3b', 'I4'], expectOrder: ['I1', 'I1s', 'I3b', 'I4'], scenario: 'd8a-pick-value-poll404', d: 'D8', why: '작업 보기가 404 이면 사진 상태를 다시 받지 않음',
    edits: [{ find: '      if (p && p.job_id === ev.job) {', replace: '      if (p && p.job_id === ev.job && !(ev.view && ev.view.status === 404)) {' }] },
  { name: 'D8-broken', expect: ['I3e'], slow: true, expectOrder: ['I3e'], scenario: 'd8b-switch-broken', d: 'D8', why: '사진 읽기 실패(state error)를 읽힌 것으로 봄',
    edits: [{ find: "        if (http !== 200 || res.state === 'error') { st.current = null; st.view = null; return; }", replace: "        if (http !== 200) { st.current = null; st.view = null; return; }" }] },
  // ---- 재수정 1차(2026-12-12): 독립 검증이 찾은 순서를 고친 줄을 되돌린 것. r: 지적 번호 ----
  // [재수정 6차] 같은 뜻: 화면의 이어 내보내기가 없어져 편집 409 뒤의 settle 은 미룬 거절 글만 풂. r1x 와 u4·u10·n2b·u3·d4x 에서도
  // 어김 0(재수정 6차에 돌려 봄)
  { name: 'R-editNoSettle', expect: [], ok: true, scenario: 'r1x-edit-export-other', r: 'SUITE-01', why: '편집·되돌리기의 409 갈래가 settle 을 부르지 않음(409 가 작업 끝보다 먼저 닿으면 이어 내보내기가 남음)',
    edits: [{ find: '          // (이 답이 작업 끝보다 먼저 닿든 나중에 닿든 끝이 같게. 재수정 1차 SUITE-01)\n          settle(st, id, out);\n', replace: '' }] },
  { name: 'R-d4BackNoSend', expect: ['I4w'], slow: true, secs: 60, expectOrder: ['I4w'], scenario: 'd4z-number-remove-switch-back-other', r: 'func-1', why: '빼기 409 가 A 로 돌아와 읽는 중에 닿으면 그만둔 숫자를 보내지도 다시 기다리지도 않음',
    edits: [{ find: '          if (ctx.hadWait && (id !== st.current || !viewReady(st))', replace: '          if (ctx.hadWait && id !== st.current' }] },
  { name: 'R-lostAnalyzeDrops', expect: ['CF'], scenario: 's7-lost-connection', r: 'func-2', why: '분석 답을 잃으면(http 0) 그 요청을 도는 중으로 세지 않음(같은 차례인데 오류 글이 남기도 하고 지워지기도 함)',
    // [재수정 6차] 화면의 이어 내보내기가 없어져(서버 예약) 거둘 것이 없음. 답을 잃은 요청을 '모름'으로 두지 않게 되돌림
    edits: [{ find: '              if (im && !im.gone) { markUnsure(im); im.maybe.push(seq); }\n', replace: '' }] },
  // [재수정 7차] 이 화면은 cap 을 보내지 않으므로(서버가 받아들이지 않은 요청의 사진을 예약 때 바로 정함) 그 다시 보내기 줄은 돌지 않아
  // 같은 뜻(ok). 답을 잃어도 예약이 끝나는지는 I6w 가 보고, cap 을 되살린 R7-capsBack 이 r7-w5b 에서 I6·I6w 로 잡힘
  { name: 'R-lostScaleDrops', expect: [], ok: true, scenario: 'z5-edit-edit-export-lose', r: 'func-2', why: '축척 답을 잃으면(http 0) 걸어 둔 이어 내보내기를 말없이 거둠',
    // [재수정 6차] 이어 내보내기를 거두던 것은 없어짐. 끊긴 cap 을 다시 보내지 않게 되돌림(예약이 끝나지 않고 남음)
    edits: [{ find: '        if (http === 0 && !ctx.again) {', replace: '        if (false) {' }] },
  { name: 'R-lostLoadNoReload', expect: ['I3n'], expectOrder: ['I3n'], scenario: 'r5-switch-lose-load', r: 'func-5', why: '읽기 답을 끊김에 잃어도 연결이 돌아올 때 다시 읽지 않음',
    edits: [{ find: '        if (http === 0) { st.reloadOnOnline = id; }\n', replace: '' }] },
  { name: 'R-awayRejectShown', expect: ['I5a'], expectOrder: ['I5a'], scenario: 'r6-bad-switch-back', r: 'func-6',
    why: '보낸 뒤 떠났던 사진(또는 보지 않는 사진)의 요청 거절 글을 띄움',
    edits: [{ find: '    if (r.away || id !== st.current) {', replace: '    if (false) {' }] },
  // [재수정 7차] 요청 거절 글(r7b)은 서버가 막게 되어(R7-srvNoReject 가 r7b 에서 봄) 화면이 막는 남은 글인 다른 창 작업의 오류 글 시나리오
  // (f3b, 다른 창·끊김·오류)로 옮김. 넓어 한도에 걸리므로 어김을 하나 찾으면 멈춤(slow)
  { name: 'R-errorExportFirst', expect: ['I6e'], scenario: 'f3b-other-lose-late', slow: true, r: 'func-7',
    why: '오류 글이 보이는 채로 처음 누른 [내보내기]를 막지 않고 보냄(이어 내보내기는 그 오류로 그만둠)',
    // [재수정 6차] 지금 사진이 줄을 기다리면(hold) 그 cap 을 보낼 때 보므로 바꿀 글자에 그 조건이 붙음(뜻은 같음)
    // 내 작업의 오류는 서버가 막으므로(blocksHere) 화면이 막는 요청 거절 글의 시나리오(r7b)에서 봄
    // [재수정 7차] hold 가 없어져 그 조건이 빠짐(뜻은 같음). 서버가 적는 요청 거절은 서버가 막으므로(R7-srvNoReject) 화면이 막는 남은 글
    // (남의 작업 오류·서버가 적지 않는 거절)의 시나리오에서 봄
    edits: [{ find: '    if (im && !im.gone && blocksHere(im)) {', replace: '    if (false) {' }] },
  { name: 'R-queueDrop', expect: ['I3q'], expectOrder: ['I3q'], scenario: 'q3a-scale-twice', r: 'func-3',
    why: '앞 요청이 도는 동안 누른 되돌리기·다시 하기·축척을 줄에 두지 않고 버림(고치기 전과 같음)',
    // 재수정 4차: 줄에 둘 때 누른 때의 판(도장)을 함께 적게 바뀌어 바꿀 글자를 그 줄로 옮김(뜻은 같음: 줄에 두지 않고 버림)
    // [재수정 7차] 줄이 없어져(누를 때 보냄) 바꿀 글자를 userCmd 로 옮김(뜻은 같음: 앞 요청이 도는 동안 누른 것을 보내지 않고 버림)
    edits: [{ find: '    if (!lineBusy(st, st.current) && nothingToDo(im, ev.t)) { return; }', replace: '    if (lineBusy(st, st.current) || nothingToDo(im, ev.t)) { return; }' }] },
  // [재수정 7차] 누른 명령은 누를 때 나가 줄이 늘 비므로 같은 뜻의 변종이 되었습니다(ok: 시나리오와 이름 붙은 순서 모두 어김 0 이어야 함).
  // 도는 동안 누른 것을 보내지 않는 걱정은 R-queueDrop 이 봄
  { name: 'R-queueNoDrain', expect: [], expectOrder: [], ok: true, scenario: 'q3a-scale-twice', r: 'func-3',
    why: '줄에 둔 명령을 막던 것이 풀려도 보내지 않음. [재수정 7차] 줄이 늘 비어 같은 뜻',
    edits: [{ find: '    drain(st, out);                                                  // 줄에 둔 사용자 명령(func-3)\n', replace: '' }] },
  // [재수정 7차] 줄이 늘 비어(누를 때 그 사진에 보냄) 같은 뜻(ok). 누른 명령을 사진을 옮겨도 그 사진에 보내는지는 규칙 시험
  // test_func3_누른_명령은_사진을_옮겨도_버리지_않고_그_사진에_보낸다 가 봄
  { name: 'R-queueSwitchDrop', expect: [], expectOrder: [], ok: true, scenario: 'q3d-toggle-undo-switch', r: 'func-3',
    why: '줄에 둔 명령을 다른 사진으로 옮길 때 버림(func-3 첫 고침과 같음: 앞 작업의 끝이 옮기기 뒤에 닿으면 보내지 않음)',
    edits: [{ find: '(!im || im.gone || im.epoch !== q.epoch)) {\n        if (left', replace: '(!im || im.gone || im.epoch !== q.epoch || q.id !== st.current)) {\n        if (left' }] },
  // 재수정 2차(2026-12-12): 독립 검증(recheck1)이 찾은 순서를 고친 줄을 되돌린 변종
  // 재수정 4차: 넓힌 탐색기의 I9s(앞서 누른 줄 명령보다 뒤에 누른 변경이 먼저 서버에 닿음)도 함께 잡습니다
  // [재수정 6차] 같은 뜻: 둘째 빼기를 줄에 두지 않아도 서버가 창마다 보낸 차례로 처리하고(cseq) P1 이 이 창의 판 번호를 보지 않아
  // 둘 다 적용됨(q4a 시나리오·이름 붙은 순서 어김 0)
  { name: 'R-editNoQueue', expect: [], ok: true, expectOrder: ['I9s'], scenario: 'q4a-edit-twice', r: 'R1-06',
    why: '앞 빼기의 사진 상태를 받기 전에 누른 둘째 빼기를 줄에 두지 않고 그때의 판 번호로 바로 보냄(고치기 전과 같음: 앞 답이 늦으면 409)',
    edits: [{ find: "      userCmd(st, { t: 'edit', body: clone(ev.body || {}) }, out);\n",
      replace: "      sendCmd(st, st.current, { t: 'edit', body: clone(ev.body || {}) }, out);\n" }] },
  // [재수정 7차] 은퇴: R-exportIgnoresQueue(예약의 hold 를 보는 사진만 셈). 누른 명령은 다 누를 때 나가 줄·hold 가 없어졌고(바꿀 글자가
  // 없어짐), 다른 사진(A)에 앞서 누른 되돌리기가 [내보내기] 앞에 처리되는 것은 서버의 cseq 차례가 지킵니다(R6-noInOrder 가 봄). 줄을 되살린
  // R7-cmdQueue 가 같은 걱정(줄에 선 명령을 두고 내보냄: I6u)을 봅니다
  // 재수정 3차 뒤로 축척은 그 사진에서 도는 작업의 끝과 판이 오른 사진 상태를 기다리므로(사진마다 한 줄) 다시 보내기만 되돌리면 이 화면의
  // 차례에서는 그 갈래에 닿지 않습니다(짝 묶음 540 시나리오 모두 어김 0, 서버에 닿는 차례만 다른 8 시나리오에서 상태 수만 다름). 그래서
  // 축척이 도는 작업을 기다리지 않게 한 줄도 함께 되돌립니다(둘 중 하나만 있어도 R1-04 의 순서를 막음. 하나씩 되돌리면 어김 0)
  { name: 'R-scaleNoResend', expect: [], expectOrder: [], ok: true, scenario: 'q3a-scale-twice', r: 'R1-04',
    why: '앞 축척 작업이 서버에서 끝났는데 그 사진 상태가 닿기 전에 친 축척이 판 번호 충돌(409)이면 다시 보내지 않고 글을 띄움(고치기 전과 같음). '
      + '[재수정 5차] P1 서버는 이름을 실은 축척 요청의 판 번호를 보지 않아 그 409 가 생기지 않으므로 같은 뜻의 변종(ok: 어김 0 이어야 함)',
    edits: [{ find: '    return (st.line[id] || 0) > 0 || Boolean(im && im.ended) || running(st, id);',
      replace: "    return (st.line[id] || 0) > 0 || Boolean(im && im.ended) || (!(q && q.ev.t === 'scale') && running(st, id));" },
      { find: "          if (http === 409 && res.error && res.error.code === 'version_conflict' && !ctx.attempt && now && ctx.scale !== undefined",
      replace: "          if (false && http === 409 && res.error && res.error.code === 'version_conflict' && !ctx.attempt && now && ctx.scale !== undefined" }] },
  // 재수정 3차(2026-12-12): 짝 생성기가 고치기 전 규칙에서 찾은 순서(R2-01~R2-05, R3-01~R3-03)를 고친 줄을 되돌린 변종.
  // 시나리오는 scenarios.js 의 refix3(짝 시험의 같은 한도)
  // 재수정 4차: 넓힌 탐색기의 I9s(앞서 누른 줄 명령보다 뒤에 누른 변경이 먼저 서버에 닿음)도 함께 잡습니다
  { name: 'R3-lineIgnored', expect: ['I9s'], scenario: 't1-edit-scale', r: 'R2-01',
    why: '앞 편집(Delete)·되돌리기의 답과 사진 상태를 받기 전에 친 축척을 줄에 세우지 않고 그때 판 번호로 바로 보냄(고치기 전과 같음: 앞 답이 늦으면 409. t1b 에서도 잡힘)',
    edits: [{ find: '    return (st.line[id] || 0) > 0 || Boolean(im && im.ended) || running(st, id);',
      replace: '    return Boolean(im && im.ended) || running(st, id);' }],
    // [재수정 6차] 서버가 창마다 cseq 차례로 받으므로(Sequencer) 줄만 되돌리면 앞 명령보다 먼저 닿는 일이 없음(겹 막음). 둘 다 되돌림
    serverEdits: [{ find: 'module.exports.inOrder = true;', replace: 'module.exports.inOrder = false;' }] },
  // (im.ended 를 보지 않게 한 변종은 넣지 않습니다: 작업 끝을 받은 뒤 판이 오른 사진 상태가 닿기 전에는 받아들인 사진 상태에 그 작업이
  // 기다리는 중으로 남아 있어 running 이 같은 때를 막습니다. 짝 묶음 540 시나리오를 그 변종으로 돌려 상태 수 1,430,340·차례 수까지 같고
  // 어김 0 이었습니다(같은 뜻의 변종). im.ended 는 규칙 (ㄱ)을 글로 드러내려고 둡니다)
  // 재수정 4차: [내보내기]를 누른 뒤의 빼기는 이제 울타리(fenced)가 먼저 내보내기 요청의 답 뒤로 미룹니다(재수정 3차의 줄 막음 lineBusy 의
  // '!q.pre' 갈래는 그 뒤에 남은 겹 막음). 그래서 두 줄을 함께 되돌립니다(뜻은 같음: 누른 뒤의 빼기를 미루지 않음. 하나만 되돌리면 다른
  // 하나가 막아 어김 0)
  // [재수정 6차] 줄에 누르기 전 명령이 남은 사진을 기다리지 않는 것을 바로 보는 I6u 로 잡힘
  // [재수정 7차] 은퇴: R3-noPre(hold 가 누르기 전 빼기를 세지 않음). 빼기도 누를 때 나가 hold 가 없어졌습니다(바꿀 글자가 없어짐).
  // 누르기 전 빼기가 예약 앞에 처리되는 것은 cseq 차례가 지키고, 빼기를 줄에 되살린 R7-removeQueue 가 같은 걱정을 봅니다
  { name: 'R3-noClone', expect: ['I3a'], scenario: 't3-edit-undo', r: 'R2-03',
    why: '받아들인 사진 상태를 화면에 넘기는 장과 같은 물건으로 둠(화면이 그 장을 고치면 규칙의 판 번호가 내려감)',
    edits: [{ find: '      im.snap = clone(snap);', replace: '      im.snap = snap;' }] },
  { name: 'R3-noNothingCheck', expect: ['I3h'], scenario: 't4-scale-switch-undo', r: 'R2-04',
    why: '되돌릴 것이 없다고 받은 사진에도 되돌리기를 보냄(서버가 409 nothing_to_undo 로 거절해 오류 글이 남음)',
    // [재수정 7차] 앞 요청이 도는 동안에는 기록이 옛 것일 수 있어 보내므로(서버가 정함) 조건이 붙음. 바꿀 글자를 그 줄로 옮김(뜻은 같음)
    edits: [{ find: '    if (!lineBusy(st, st.current) && nothingToDo(im, ev.t)) { return; }', replace: '' }] },
  { name: 'R3-toastRunning', expect: ['I6t'], scenario: 't5-scale-export', r: 'R2-05',
    why: '축척·편집·되돌리기의 답만 기다릴 때도 분석이 끝나면 내보낸다고 알림',
    edits: [{ find: "source: anaBusy(st, first) ? 'export-after-running' : 'export-after-line'", replace: "source: 'export-after-running'" }] },
  { name: 'R3-editIgnored', expect: ['I3q'], scenario: 't6-toggle-edit', r: 'R3-01',
    why: '분석이 도는 동안 누른 물체 빼기를 말없이 버림(고치기 전과 같음)',
    edits: [{ find: "      if (!viewReady(st)) { return; }\n      userCmd(st, { t: 'edit'", replace: "      if (!viewReady(st) || running(st, st.current)) { return; }\n      userCmd(st, { t: 'edit'" }] },
  // [재수정 4차] 시나리오를 t7 에서 u11 로 옮김: 내보내기가 내가 건 분석이 도는 다른 사진을 기다리게 되어(mineRunning) t7 에서는 그 분석
  // 끝 뒤에 다시 막혀 갈래가 같아짐. 다른 창이 건 분석이 도는 사진(기다리지 않음)에서는 fresh 가 여전히 차례를 가름
  { name: 'R3-unsentNoFresh', expect: [], ok: true, scenario: 'u11-other-pick-switch-export', r: 'R3-02',
    why: '내보낼 때 도는 사진의 보내지 않은 칸([수동 값]만 고름)을 세지 않음(그 작업 끝이 화면에 닿은 뒤에 누르면 막히고 앞이면 내보냄). '
      + '[재수정 6차] 그 칸의 분석은 줄에 서므로 예약이 그 사진을 기다리고(hold) cap 때 보내지 않은 칸을 봄(겹 막음). 같은 뜻의 변종(ok: 어김 0 이어야 함)',
    edits: [{ find: '      const fresh = forExport && slots.some((slot) => im.ov[slot].seq > im.lastSent);', replace: '      const fresh = false;' }] },
  // 재수정 4차: 다시 누른 [내보내기]는 바꾸지 않고 받지 않습니다(글 'export-again'). 이 변종은 그 막음을 빼서 둘째를 따로 처리하게 합니다
  // (재수정 3차 고치기 전과 같음: 둘째가 바로 나가면 첫째도 나중에 나가 한 번 누른 끝이 둘)
  // [재수정 4차 짝 시험 뒤] 내보내기가 내가 건 분석이 도는 다른 사진도 기다리게 되어(mineRunning) 둘째 [내보내기]도 A 를 기다리므로
  // 서버에서 기다리는 분석을 두고 내보내는 I6 갈래는 없어지고 I6r 로만 잡힙니다(고치기 전 기대 ['I6', 'I6r'])
  // ---- 재수정 4차(2026-12-12): R3-01~R3-06·R2-02 를 고친 줄을 되돌린 것. 시나리오는 scenarios.js 의 refix4-new(u1~u8, 내보내기 요청이
  // 가는 동안의 차례도 봄)와 r7. 고치기 전 규칙(PLANTIMG_SYNC_RULES)으로 돌린 것과 같은 검사로 잡혀야 합니다 ----
  // [재수정 7차] 누른 명령은 누를 때 나가므로 분석 요청이 기다릴 줄 명령이 없어(서버가 cseq 차례로 그 명령 뒤에 처리) 같은 뜻의 변종이
  // 되었습니다(ok: 어김 0 이어야 함). 앞서 누른 되돌리기를 분석 요청이 앞지르는 것은 R6-noInOrder 와 R7-cmdQueue 가 봄
  { name: 'R4-anaNoLine', expect: [], ok: true, scenario: 'u5-edit-undo-toggle', r: 'R3-03',
    why: '분석 요청이 그 사진의 줄을 보지 않고 바로 나감(줄에 선 되돌리기보다 먼저 서버에 닿아 되돌리기가 그 설정을 되돌림). [재수정 7차] 줄이 늘 비어 같은 뜻',
    edits: [{ find: "    return st.queue.some((q) => q.id === id && q.ev.t !== 'cap');", replace: '    return false;' }] },
  { name: 'R4-removeKeepsWait', expect: ['I4r'], scenario: 'u3-toggle-number-remove', r: 'R3-04',
    why: '목록 빼기를 누를 때 기다리던 숫자를 그만 기다리지 않음(빼기가 줄에 선 동안 0.5초가 지나 그 숫자가 나감)',
    // [재수정 7차] 빼기는 누를 때 나가고 sendRemove 도 기다림을 그만두므로 두 곳을 함께 되돌림(하나만 되돌리면 다른 하나가 막음)
    edits: [{ find: "      if (hadWait) { st.wait = null; }\n      // [재수정 7차 R6-01]", replace: "      // [재수정 7차 R6-01]" },
      { find: "    if (st.wait === id) { st.wait = null; }\n    st.removing[id] = (st.removing[id] || 0) + 1;", replace: "    st.removing[id] = (st.removing[id] || 0) + 1;" }] },
  // [재수정 5차] 재수정 4차의 R4-baseNow(줄에 섰던 명령을 보내는 때의 판으로 보냄)는 P1 뒤 같은 뜻의 변종이 되어(이름을 실은 줄 명령은
  // 서버가 판 번호를 보지 않음) 서버 쪽 P1 판정을 끈 변종으로 바꿨습니다(R5-P1off). 끄면 판 번호도 보지 않으므로 누를 때 보지 못한
  // 다른 창의 변경을 되돌리는 갈래가 다시 생깁니다(R3-06·R4-05)
  // [재수정 6차] 줄 명령이 거절된 판의 다른 창 변경을 화면이 받지 못하는 I3u 도 함께 나옴
  // [재수정 7차] I3f(줄에 섰다가 보낼 때 더 새 판 번호를 실음)는 줄이 없어져 생기지 않습니다(누를 때 본 판 번호로 바로 보냄). I3u 로 잡힘
  { name: 'R5-P1off', expect: ['I3u'], scenario: 'u6-edit-undo-other', r: 'R3-06·R4-05', file: 'server',
    why: '서버가 이름을 실은 줄 명령을 받을 때 다른 창이 그 사진을 바꿨는지(dirty) 보지 않음(누를 때 보지 못한 다른 창의 변경을 되돌림)',
    edits: [{ find: '  if (img.dirty.indexOf(c) >= 0) {', replace: '  if (false) {' }] },
  // [재수정 5차에서 기대를 바꾼 변종] 넓힌 탐색기(사진 정보 물음이 서버에 닿는 걸음을 자유 걸음으로, 줄 명령의 이름에서 판 번호를 뺌,
  // 끝 상태에 서버의 되돌리기 기록 깊이, 잠금 꼬리표·I-lock)와 P1(이름을 실은 줄 명령은 판 번호를 보지 않음)로:
  //   dropOnHeld·D8-poll404·R5-leaveNotAway 는 CF 로도 잡힘(더 잡음). R3-removeNoDefer 의 CF 는 I-lock 이 먼저 가름(잠김이 보이는 누름은
  //   다른 동작). R4-noFenceChange 는 I-lock 도. I3k(판 번호 충돌 409)는 P1 서버에서 줄 명령에 생기지 않으므로 R-editNoQueue·
  //   R3-lineIgnored 는 I9s 로만 잡히고, R-scaleNoResend(축척 409 뒤 다시 보내기를 끔)는 그 409 가 생기지 않아 같은 뜻의 변종(ok)입니다
  // ---- 재수정 5차(2026-12-12): R4-01~R4-06·R3-06 을 고친 줄을 되돌린 것. 시나리오는 scenarios.js 의 refix5(n1~n8)와 u2·u6 ----
  { name: 'R5-goneErr', expect: ['I4g'], scenario: 'n6b-toggle-analyze-otherremove', r: 'R4-06',
    why: '다른 창이 뺀 사진에 보낸 분석 요청의 404 not_found_image 답을 빠짐으로 보지 않고 오류 글을 띄움(목록 답이 먼저 닿으면 글 없음)',
    edits: [{ find: "    if ((res.http || 0) !== 404 || !res.error || res.error.code !== 'not_found_image') { return false; }",
      replace: '    if (true) { return false; }' }] },
  // [재수정 6차] 끝 상태 갈림(CF)은 cseq 차례로 없어지고 떠난 사진의 거절 글(I5a)로 잡힘
  // [재수정 7차] 줄이 늘 비어(분석 요청도 누를 때 보냄) 이 줄은 돌지 않으므로 같은 뜻(ok, 어김 0 이어야 함). 떠난 뒤의 거절이 내보내기를
  // 막지 않게 하는 새 줄(awayUpto)은 규칙 시험 func7 의 away·awayLate 가 봄(그 줄을 지우면 실패: logs/refix7_away_probe.log)
  { name: 'R5-leaveNotAway', expect: [], ok: true, scenario: 'n2b-edit-bad-switch-switch', r: 'R4-02',
    why: '사진을 떠날 때 줄에 선 분석 요청에 떠났음을 적지 않음(앞 답이 떠나기 앞에 닿았으면 떠나기 전에 나가 그 거절 글이 뜨지 않음)',
    edits: [{ find: "    for (const q of st.queue) { if (q.id === id && q.ev.t === 'ana') { q.away = true; } }\n", replace: '' }] },

  // ---- 재수정 6차(2026-12-13): 내보내기 잠금·울타리(재수정 4·5차)를 없애고 누를 때마다 서버에 예약(창마다 cseq 차례)으로 바꿈 ----
  // 은퇴한 변종(바꿀 글자가 없어짐. 같은 걱정은 아래 R6 변종이 봄): D7-chainDrop(이어 내보내기의 그만둠 → 서버 예약. 성공 뒤의 옛 오류로
  // 막지 않는 규칙은 순서와 무관해 API 시험 test_R6_오류_뒤에_성공한_분석이_있으면_그_오류로_막지_않는다 가 봄), R-otherDropsOnError·
  // R4-otherMine(다른 사진의 기다림 → 서버가 그 작업에 핀. 되돌리면 순서와 무관하게 늘 빠지거나 그만둬 탐색기의 합류 검사로는 갈리지 않음.
  // API 시험 test_R6_도는_내_분석에_핀하고…·test_R6_보던_사진이_아닌_사진의_핀한_작업이_오류면_지금_분석을_내보낸다 가 봄), R3-removeNoDefer·R4-noFence·R4-noFenceChange·R5-cmdNoLock·
  // R5-cmdNoLockU(누른 뒤의 입력을 미루거나 받지 않음 → R6-noInOrder: 서버 차례기를 끔), R3-exportNoReplace·R4-exportReplace·
  // R5-chainHidden(다시 누른 내보내기 → R6-noLatestKey·R6-pinTwice·R6-noChained), R5-lockSilent(잠금 글. 잠금이 없어짐)
  // [재수정 7차] 누를 때 보내므로 같은 사진의 줄 명령도 차례 없이 뒤바뀌어 닿아 I9s 로도 잡힘(더 잡음)
  { name: 'R6-noInOrder', expect: ['I9e', 'I9s'], scenario: 'u1-edit-export-edit', r: 'R5-01·R4-03', file: 'server',
    why: '서버가 창마다 cseq 차례로 받지 않음(누른 뒤의 빼기가 앞 예약보다 먼저 닿아 내보낸 파일에 들어감)',
    edits: [{ find: 'module.exports.inOrder = true;', replace: 'module.exports.inOrder = false;' }] },
  { name: 'R6-noLatestKey', expect: ['CF'], scenario: 'r7-error-export-twice', r: 'R4-04',
    why: '앞 예약을 그만둔 글을 뒤에 다시 눌렀어도 띄움(다시 누를 때 화면이 내보내기 글을 지우므로 그 답이 누름 앞이면 글이 없고 뒤면 남음)',
    edits: [{ find: "    return key === st.me + '-' + st.ekey;", replace: '    return true;' }] },
  { name: 'R6-clientBlocksMine', expect: ['I6d', 'I6k'], scenario: 'r7-error-export-twice', r: 'func-7·R4-04',
    why: '내 작업의 오류 글도 화면이 스스로 [내보내기]를 막음(앞 예약을 그 오류로 그만둔 서버 답이 다시 누름 앞에 닿았는지에 따라 한 번·두 번 막음)',
    edits: [{ find: '    return Boolean(im.err && !im.err.refused && !(im.err.job && im.err.mine));', replace: '    return Boolean(im.err && !im.err.refused);' }] },
  { name: 'R6-pinTwice', expect: ['I6d'], scenario: 'r7-error-export-twice', r: 'func-7·R4-04', file: 'server',
    why: '같은 작업에 핀한 예약 둘을 그 작업 오류로 둘 다 그만둠(한 오류가 내보내기를 두 번 막음)',
    edits: [{ find: '    if (failed && img.id === r.cur && jid !== r.okJob && !chainedHas(S, r.client, img.id, jid)) {', replace: '    if (failed && img.id === r.cur) {' }] },
  { name: 'R6-noChained', expect: ['CF', 'I6d'], scenario: 'r7-error-export-twice', r: 'func-7', file: 'server',
    why: '서버가 그 오류로 앞 예약을 그만둔 것을 적지 않음(그 답을 화면이 받기 전에 다시 누르면 같은 오류로 또 그만둠)',
    // [재수정 7차] 오류마다 모으게 바뀌어 바꿀 글자를 그 줄로 옮김(뜻은 같음: 적지 않음)
    edits: [{ find: "    S.chained[k] = (S.chained[k] || []).filter((x) => x !== extra.aj).concat([extra.aj]).sort();", replace: '' }] },
  { name: 'R6-srvUnknown', expect: ['I3u'], scenario: 'z3-other-edit', r: 'R5-02', file: 'server',
    why: '사진 정보 물음(?client=)으로 창을 알지 않고, 모르는 창의 첫 줄 명령도 판 번호로 보지 않음(새 탭·F5 의 Ctrl+Z 가 다른 창 변경을 되돌림). '
      + '둘 중 하나만 있어도 막으므로(겹 막음) 둘 다 되돌림',
    edits: [{ find: 'function register(S, client) { if (S.opts.sync && validName(client)) { known(S, client); } }', replace: 'function register(S, client) { }' },
      { find: '  if (S.clients.indexOf(c) < 0) {', replace: '  if (false) {' }] },
  { name: 'R6-srvFolderVersion', expect: ['CF'], scenario: 'z22-other-folder', r: 'R5-03', file: 'server',
    why: '[같은 폴더에 적용]을 창마다 판정하지 않고 화면이 실은 판 번호로 판정(다른 창 변경을 답으로 먼저 보았는지에 따라 적용·409 가 갈림)',
    edits: [{ find: '  const bad = checkLine(S, src, (body || {}).base_version, fc);', replace: '  const bad = checkVersion(S, src, (body || {}).base_version);' }] },
  // [재수정 7차] 이 화면은 hold·cap 을 보내지 않아(서버는 cap 을 기다리지 않고 바로 정함) 탐색기에서 cap 을 기다리는 예약이 생기지 않으므로
  // 같은 뜻(ok). 서버의 _settle_caps 는 hold 를 싣는 옛 화면을 위해 남았고 test_app_sync_api.py 의 test_R6_cap_을_기다리는_사진을_남이_… 셋이 봅니다
  { name: 'R6-noSettleCaps', expect: [], ok: true, scenario: 'z6b-scale-export-otherremove', r: '재수정 6차 짝 시험', file: 'server',
    why: '예약 뒤 다른 창의 바꿈·빼기가 그 사진의 cap 을 먼저 정하지 않음(누를 때 축척 답을 받았는지에 따라 그 사진이 내보낸 묶음에 들거나 '
      + 'no_images 로 그만둠)',
    edits: [{ find: 'function settleCaps(S, img, client) {', replace: 'function settleCaps(S, img, client) { return;' }] },

  // ---- 재수정 7차(2026-12-13): 화면의 줄(사진마다 한 줄)·예약의 hold/cap 을 없애고 누른 명령을 누를 때 보냄(서버가 창마다 cseq 차례로 처리,
  // 분석이 도는 동안의 명령은 409 busy 로 보이게 거절), 빼기의 aid(edit_stale), 요청·축척 거절의 내보내기 막음을 서버로(rej:·srej:)
  // 옮긴 것을 되돌린 변종. 시나리오는 scenarios.js 의 refix7(r7-w8·w1·w1b·w12·w12b·w5·w5b)과 r7b·t6 ----
  { name: 'R7-cmdQueue', expect: ['CF', 'I6u'], scenario: 'r7-w12-edit-scale-export-other', r: 'R6-03(W12)·R6-01',
    why: '앞 요청이 도는 동안 누른 줄 명령(축척·편집·되돌리기)을 화면의 줄에 두었다가 앞 답을 받은 뒤 보냄(고치기 전과 같음: 줄에 선 축척이 '
      + '뒤에 누른 다른 창의 바꿈 뒤에 닿아 409, 예약은 그 명령을 기다리지 않음)',
    edits: [{ find: '    if (!lineBusy(st, st.current) && nothingToDo(im, ev.t)) { return; }   // (ㄷ) 되돌릴(다시 할) 것이 없음: 보내지 않음\n    sendCmd(st, st.current, ev, out);',
      replace: '    const q = { ev: clone(ev), id: st.current, epoch: im.epoch };\n    if (queuedFor(st, st.current) || lineBusy(st, st.current, q)) {\n'
        + '      st.queue.push(stamp(st, q));\n      return;\n    }\n    if (nothingToDo(im, ev.t)) { return; }\n    sendCmd(st, st.current, ev, out);' }] },
  { name: 'R7-removeQueue', expect: ['CF', 'I6u'], scenario: 'r7-w8-edit-switch-remove-export', r: 'R6-01(W8)',
    why: '목록에서 빼기를 그 사진의 줄에 두었다가 앞 답을 받은 뒤 보냄(고치기 전과 같음: 뒤에 누른 [내보내기]가 빼기보다 먼저 서버에 닿음)',
    edits: [{ find: '      sendRemove(st, id, out, hadWait);\n    },',
      replace: "      const q = { ev: { t: 'remove', id: id }, id: id, epoch: im ? im.epoch : 0, hadWait: hadWait };\n"
        + '      if (queuedFor(st, id) || lineBusy(st, id, q)) { st.queue.push(q); return; }\n      sendRemove(st, id, out, hadWait);\n    },' }] },
  { name: 'R7-capsBack', expect: ['I6', 'I6w'], scenario: 'r7-w5b-scale-export-lose2', r: 'R6-04(W5)',
    why: '답을 기다리는 축척이 있는 사진을 예약이 기다리고(hold) 그 cap 을 화면이 뒤에 보냄(고치기 전과 같음: cap 과 그 다시 보냄을 잃으면 '
      + '예약이 끝나지 않음)',
    edits: [{ find: '      if (mineRunning(st, id)) { seqs[id] = im.lastSent; }\n    }',
      replace: '      if ((im.scaling || 0) > 0) { hold.push(id); }\n      if (mineRunning(st, id)) { seqs[id] = im.lastSent; }\n    }' },
    { find: '    st.exporting += 1;\n    const away',
      replace: "    for (const id of hold) { const imh = st.images[id]; st.queue.push({ ev: { t: 'cap' }, id: id, epoch: imh.epoch, key: key, cur: cur, "
        + 'upto: imh.lastSent, mark: st.seq }); }\n    st.exporting += 1;\n    const away' }] },
  { name: 'R7-noAid', expect: ['I9a'], scenario: 't6-toggle-edit', r: 'R6-02·R6-03 의 빼기 갈래',
    why: '물체 빼기에 누를 때 보던 분석의 보관본 번호(aid)를 싣지 않음(그사이 분석이 바뀌어도 서버가 고른 번호를 다른 물체에 적용)',
    edits: [{ find: "    if (ev.t === 'edit' && sy0 && sy0.aid !== undefined) { b.aid = sy0.aid; }", replace: '' }] },
  { name: 'R7-srvNoAid', expect: ['I9a'], scenario: 't6-toggle-edit', r: 'R6-02·R6-03 의 빼기 갈래', file: 'server',
    why: '서버가 빼기에 실린 aid 를 지금 분석과 견주지 않음(edit_stale 없이 받아들임)',
    edits: [{ find: "  if (aid !== undefined && aid !== null && aid !== img.aid) { return err(409, 'edit_stale', { state: info(S, id) }); }", replace: '' }] },
  { name: 'R7-srvNoReject', expect: ['I6e'], scenario: 'r7b-bad-export-twice', r: 'func-7(재수정 7차에 서버로 옮김)', file: 'server',
    why: '보던 사진에 이 화면이 보낸 마지막 분석 요청이 거절됐어도 서버가 [내보내기]를 막지 않음(화면도 그 거절은 막지 않으므로 글이 보이는 채 내보냄)',
    edits: [{ find: '  if (last && last.rejected && last.seq > (r.away || 0)) {', replace: '  if (false) {' }] },
  // [재수정 7차] 넓힌 짝 시험(+prompt)이 찾은 것(PLAN 24.8 의 67): 받아들인 요청이 실어 간 변경을 서버가 다시 얹지 않음(marks·_drop_resent),
  // 분석 전 사진의 작업 오류는 다시 얹음(sync_retry), 화면은 분석한 사진의 작업 오류를 옛 값을 다시 실은 요청으로 덮지 않음(covers byJob)
  { name: 'R7-srvResend', expect: ['CF'], scenario: 'r7-c1-toggle-undo-number', r: '+prompt(되돌리기·다른 창·작업 오류)', file: 'server',
    why: '서버가 화면이 다시 실은 옛 값(이미 받아들인 요청이 실어 간 변경)을 다시 얹음(되돌리기가 되돌린 값이 답 차례에 따라 되살아남)',
    edits: [{ find: '  if (sync) { body = dropResent(img, body); }', replace: '' }] },
  { name: 'R7-srvNoRetry', expect: ['ACC', 'I2'], scenario: 'r7-c4-unanalyzed-toggle-analyze-err', r: '+prompt(분석 전 사진의 작업 오류)', file: 'server',
    why: '분석 전 사진의 작업 오류로 버려진 변경을 다음 요청이 다시 실어도 서버가 얹지 않음(화면에는 남아 있는데 분석은 옛 설정으로 돎)',
    edits: [{ find: '      if (!img.analyzed) {                                         // [재수정 7차]', replace: '      if (false) {                                         // [재수정 7차]' }] },
  { name: 'R7-coversResent', expect: ['CF', 'I2'], scenario: 'r7-c2-toggle-number-err', r: '+prompt(작업 오류)',
    why: '분석한 사진의 작업 오류로 버려진 변경을, 옛 값을 그대로 다시 실은 더 새 요청이 덮은 것으로 침(서버는 얹지 않으므로 말없이 잃음)',
    edits: [{ find: '      if (!left.every((slot) => newer.some((m) => (m[slot] || 0) > L))) { return false; }\n', replace: '' }] },
  { name: 'R7-noLow', expect: ['CF'], scenario: 'r7-c5-number-toggle2-err', r: '(작업 오류의 버려진 범위)',
    why: '작업 오류의 버려진 범위를 low 없이 L 이하 전부로 봄(앞 작업이 적용한 칸까지 잃은 것으로 쳐, 사진 상태를 받는 차례에 따라 오류 글이 다름)',
    edits: [{ find: "          const low = (f.low || {})[me] || 0;", replace: '          const low = 0;' }] },
];

const TWO = [
  { name: 'm1-noRelevance', expect: ['I5x'], slow: true, scenario: 'm1-noRelevance', why: '남의·옛 오류 글도 보임',
    edits: [{ find: '          if (!mine && !watched) { continue; }', replace: '' },
      { find: '          if (rel || clear) {', replace: '          if (true) {' }] },
  { name: 'm2-dropOnHeld', expect: ['ACC2'], slow: true, scenario: 'm2-dropOnHeld', why: '서버가 쥐면 바로 지움',
    edits: ONE.find((m) => m.name === 'dropOnHeld').edits },
  { name: 'm3-noHint-ok', expect: [], scenario: 'm3-noHint-ok', ok: true, why: '답의 판 번호를 쓰지 않음(409 뒤 다시 보내기로 풀려 끝 상태는 같음)',
    edits: [{ find: '    return Math.max(im.snap.version, im.hint || 0);', replace: '    return im.snap.version;' }] },
  // m4: 화면 둘 탐색기에는 '오류 글이 사용자 동작 없이 지워짐'(I5k) 검사가 없어 잡히지 않습니다(설계 모형도 PLAN 18.7 에서 어김 0).
  // 같은 글자 바꿈은 화면 하나 변종 doneClearsAll 이 k3 에서 I2 로 잡습니다(늘 도는 시험). miss: 잡히지 않는 것이 알려진 변종
  { name: 'm4-doneClearsAll', expect: [], miss: true, slow: true, scenario: 'm4-doneClearsAll', why: '끝남이 오류 글을 늘 지움',
    edits: ONE.find((m) => m.name === 'doneClearsAll').edits },
  { name: 'm5-noReload', expect: ['I3L'], scenario: 'm5-noReload', why: '읽혀 있지 않은 줄 알아도 다시 읽지 않음',
    edits: ONE.find((m) => m.name === 'noReload').edits },
];

function list() { return ONE.map((m) => Object.assign({ explorer: 'one' }, m)).concat(TWO.map((m) => Object.assign({ explorer: 'two' }, m))); }

/** 바꾼 사본을 임시 폴더에 씁니다. find 가 꼭 한 번 있지 않으면 던집니다 */
function apply(m, dir) {
  const edit = (target, edits) => {
    let text = fs.readFileSync(target, 'utf8');
    for (const e of edits) {
      const n = text.split(e.find).length - 1;
      if (n !== 1) { throw new Error('변종 ' + m.name + ': 바꿀 글자가 ' + n + '번 있음(1번이어야 함): ' + JSON.stringify(e.find.slice(0, 80))); }
      text = text.replace(e.find, () => e.replace);
    }
    return text;
  };
  const d = dir || fs.mkdtempSync(path.join(os.tmpdir(), 'plantimg-mutant-'));
  const res = { dir: d };
  const main = m.file === 'server' ? 'server' : 'rules';
  res[main] = path.join(d, main === 'server' ? 'server_rules.js' : 'sync.js');
  fs.writeFileSync(res[main], edit(main === 'server' ? Rules.SERVER_PATH : Rules.SYNC_PATH, m.edits));
  // [재수정 6차] serverEdits: 규칙 파일과 서버 모형을 함께 되돌리는 변종(둘 중 하나만 있어도 막는 겹 막음)
  if (m.serverEdits) {
    res.server = path.join(d, 'server_rules.js');
    fs.writeFileSync(res.server, edit(Rules.SERVER_PATH, m.serverEdits));
  }
  return res;
}

/** 변종 하나를 새 node 로 돌립니다(규칙 파일은 불러올 때 정해지므로).
    first: 어김을 하나 찾으면 멈춤(시간 한도에 걸리는 변종을 빨리 끝내려고. 이때 걸린 검사는 expect 의 일부만 나올 수 있음) */
function runOne(m, secs, first) {
  const files = apply(m);
  const env = Object.assign({}, process.env);
  if (files.rules) { env.PLANTIMG_SYNC_RULES = files.rules; }
  if (files.server) { env.PLANTIMG_SYNC_SERVER = files.server; }
  const t0 = Date.now();
  const r = spawnSync(process.execPath, [__filename, '--worker', m.explorer || (TWO.indexOf(m) >= 0 ? 'two' : 'one'), m.scenario, String(secs), first ? 'first' : ''],
    { env: env, encoding: 'utf8', timeout: (secs + 60) * 1000, maxBuffer: 64 * 1024 * 1024 });
  // D 항목의 변종은 이름 붙은 순서(replay.js 의 D_ORDERS)도 같은 사본으로 돌립니다
  const RP = require('./replay.js');
  const order = RP.D_ORDERS.concat(RP.R_ORDERS).find((o) => o.mutant === m.name);
  const r2 = order ? spawnSync(process.execPath, [__filename, '--worker', 'replay', order.name, '0'],
    { env: env, encoding: 'utf8', timeout: 120 * 1000, maxBuffer: 64 * 1024 * 1024 }) : null;
  fs.rmSync(files.dir, { recursive: true, force: true });
  if (r.status !== 0) { throw new Error('변종 ' + m.name + ' 실행 실패: ' + (r.stderr || r.error)); }
  if (r2 && r2.status !== 0) { throw new Error('변종 ' + m.name + ' 의 이름 붙은 순서 실행 실패: ' + (r2.stderr || r2.error)); }
  const res = JSON.parse(r.stdout.trim().split('\n').pop());
  if (r2) { res.order = JSON.parse(r2.stdout.trim().split('\n').pop()); }
  res.mutant = m.name;
  res.wallMs = Date.now() - t0;
  return res;
}

/* 일꾼: 환경 변수로 받은 사본으로 시나리오 하나를 돌려 JSON 한 줄을 냅니다 */
function worker(kind, name, secs, first) {
  if (kind === 'replay') {
    const R = require('./replay.js');
    const r = R.followD(R.D_ORDERS.concat(R.R_ORDERS).find((o) => o.name === name));
    const total = Object.values(r.kinds).reduce((a, b) => a + b, 0);
    return { name: name, stopped: r.stopped, violations: r.kinds, codes: codes(r.kinds), total: total };
  }
  if (kind === 'two') {
    const E2 = require('./explore2.js');
    const sc = Object.assign({ name: name }, E2.SC[name]);
    const r = E2.run(sc, { secs: secs, max: 1500000, traces: 1, stopAtFirst: first });
    const v = {};
    for (const k of Object.keys(r.violations)) { v[k] = r.violations[k].count; }
    const one = Object.keys(r.violations).map((k) => r.violations[k].traces[0]).filter(Boolean)[0] || null;
    return { name: name, states: r.states, ms: r.ms, stopped: r.stopped || '', violations: v, codes: codes(v), trace: one };
  }
  const E = require('./explore.js');
  const sc = Object.assign({}, require('./scenarios.js').find((s) => s.name === name && s.client === 'new'));
  if (!sc.name) { throw new Error('모르는 시나리오: ' + name); }
  const r = E.run(sc, { secs: secs, max: 3000000, traces: 1, cfSecs: Math.max(2, Math.floor(secs / 4)), stopAtFirst: first });
  const v = {};
  for (const k of Object.keys(r.violations)) { v[k] = r.violations[k].count; }
  const one = Object.keys(r.violations).map((k) => r.violations[k].traces[0]).filter(Boolean)[0] || null;
  return { name: name, states: r.states, ms: r.ms, stopped: r.stoppedAtFirst ? '어김을 찾음' : r.capped ? '한도' : '', violations: v, codes: codes(v), trace: one };
}

/** 검사 이름의 앞 낱말(I3v, ACC, CF …)만 모음 */
function codes(v) { return Array.from(new Set(Object.keys(v).map((k) => k.split(' ')[0]))).sort(); }

module.exports = { ONE, TWO, list, apply, runOne, codes };

if (require.main === module) {
  const args = process.argv.slice(2);
  if (args[0] === '--worker') {
    console.log(JSON.stringify(worker(args[1], args[2], Number(args[3]), args[4] === 'first')));
    process.exit(0);
  }
  const arg = (n, d) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : d; };
  const want = args[0] && args[0][0] !== '-' ? args[0] : 'all';
  const secs = Number(arg('--secs', 20));
  const first = args.indexOf('--first') >= 0;
  const auto = args.indexOf('--auto') >= 0;
  const all = list();
  const picked = want === 'all' ? all : want === 'one' ? all.filter((m) => m.explorer === 'one') : want === 'two' ? all.filter((m) => m.explorer === 'two')
    : all.filter((m) => want.split(',').indexOf(m.name) >= 0);
  for (const m of picked) {
    const r = runOne(m, Math.max(secs, m.secs || 0), first || (auto && Boolean(m.slow)));
    if (args.indexOf('--json') >= 0) { console.log(JSON.stringify(r)); continue; }
    const total = Object.values(r.violations).reduce((a, b) => a + b, 0);
    console.log([m.name, m.scenario, '상태 ' + r.states, '어김 ' + total, '검사 ' + (r.codes.join(',') || '-'), r.ms + 'ms', r.stopped ? '멈춤: ' + r.stopped : '끝까지',
      m.ok ? (total === 0 ? '괜찮은 변종: 맞음' : '괜찮은 변종인데 어김') : (total > 0 ? '잡힘' : '안 잡힘')].join(' | ')
      + (r.order ? ' | 이름 붙은 순서: 어김 ' + r.order.total + ' 검사 ' + (r.order.codes.join(',') || '-') + (r.order.stopped ? ' [멈춤: ' + r.order.stopped + ']' : '') : ''));
    if (args.indexOf('--trace') >= 0 && r.trace) { r.trace.forEach((s, i) => console.log('      ' + (i + 1) + '. ' + s)); }
  }
}
