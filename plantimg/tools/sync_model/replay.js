'use strict';
/* 알려진 나쁜 순서를 이름대로 한 걸음씩 다시 만들어 봅니다.
   적어 둔 걸음까지는 그대로 따라가고(사건이 하나로 정해지지 않으면 멈춤), 그 뒤에는 사용자가 더 움직이지 않는다고 보고
   남은 일의 모든 순서를 다 돌려 끝 상태마다 불변식을 봅니다.
   D 항목(이번에 메운 순서)은 D_ORDERS 에 있습니다. 새 규칙에서 어김 0 이어야 하고, 고친 줄을 되돌린 변종(mutants.js 의 이름)에서는
   어김이 나와야 합니다(tests/unit/test_app_sync_orders.py 가 봄).
   재수정 1차에서 찾은 순서는 R_ORDERS 에 있고 판정은 D_ORDERS 와 같습니다.
   쓰는 법: node replay.js [이름 일부] [--steps] [--json]  */
const { run, walker } = require('./explore.js');
const SCENARIOS = require('./scenarios.js');
const { FLAGS } = SCENARIOS;

const U = { toggle: /^사용자: 모양 단추/, dpi: /^사용자: dpi/, number: /^사용자: 세기 칸/, pick: /^사용자: \[수동 값\]/,
  toB: /^사용자: 사진 B 고름/, toA: /^사용자: 사진 A 고름/ };
const srv = (what) => new RegExp('^서버가 받음: ' + what);
const rcv = (what) => new RegExp('^화면이 답을 받음: ' + what);
const job = (id, how) => new RegExp('^서버: 작업 ' + id + ' ' + how);
const end = (id, n) => new RegExp('^화면이 작업 ' + id + ' 의 끝\\([a-z]+\\)을 받음' + (n === undefined ? '' : ' \\[따라가기 시작할 때 받은 번호 ' + n + '\\]'));
const cont = /^화면: 결과를 받은 뒤 이어지는 일/;
const opt = (re) => ({ re: re, optional: true });
// B 로 가서 화면이 B 를 다 읽을 때까지(옛 화면·새 화면의 걸음 수가 달라 있는 것만 밟습니다)
const settleB = [U.toB, srv('사진 읽기\\(B\\)'), rcv('사진 읽기\\(B\\)'), srv('사진 정보 물음\\(B\\)'), rcv('사진 정보 물음\\(B\\)'), opt(cont)];
const backA = [U.toA, srv('사진 읽기\\(A\\)'), rcv('사진 읽기\\(A\\)'), srv('사진 정보 물음\\(A\\)'), rcv('사진 정보 물음\\(A\\)'), opt(cont)];

const TS = { maxActs: 2, per: { toggle: 1, scale: 1 } };
const ORDERS = [
  { name: 'V-FUNC-01(분석이 도는 동안 친 숫자가 끝날 때 지워짐)', flags: 'PRE_VFUNC', sc: { maxActs: 2, per: { toggle: 1, number: 1 } },
    steps: [U.toggle, srv('분석 요청'), rcv('분석 요청'), U.number, job('j1', '끝남'), end('j1')] },
  { name: 'RC-01(축척을 바꾼 바로 뒤에 친 숫자가 축척 작업이 끝날 때 지워짐)', flags: 'PRE_RC1', sc: { maxActs: 2, per: { number: 1, scale: 1 } },
    steps: [U.dpi, srv('축척 요청'), rcv('축척 요청'), U.number, job('j1', '끝남'), end('j1')] },
  { name: 'RC2-01(축척을 바꾸기 앞에 고른 [수동 값]이 축척 작업이 끝날 때 지워짐)', flags: 'PRE_RC2', sc: { maxActs: 2, per: { pick: 1, scale: 1 } },
    steps: [U.pick, U.dpi, srv('축척 요청'), rcv('축척 요청'), job('j1', '끝남'), end('j1')] },
  { name: 'FUNC2-01 가(늦게 온 축척 답이 새 작업의 자리를 빼앗음)', flags: 'PRE_FUNC2', sc: TS,
    steps: [U.dpi, U.toggle, srv('축척 요청'), srv('분석 요청'), rcv('분석 요청'), job('j1', '밀림'), job('j2', '끝남'), rcv('축척 요청')] },
  { name: 'FUNC2-01 나(다른 창의 작업이 보낸 작업을 밀어내고 화면이 알기 전에 끝남)', flags: 'PRE_FUNC2', sc: { maxActs: 1, per: { toggle: 1 }, other: 1 },
    steps: [U.toggle, srv('분석 요청'), rcv('분석 요청'), /^다른 창: A 의 축척/, job('j1', '밀림'), job('j2', '끝남'), end('j1')] },
  { name: 'RCK-01(분석 요청이 서버에 먼저, 축척 답이 화면에 먼저, 옛 번호를 받은 쪽이 끝남을 먼저 받음)', flags: 'PRE_RCK', sc: TS,
    steps: [U.toggle, U.dpi, srv('분석 요청'), srv('축척 요청'), rcv('축척 요청'), rcv('분석 요청'), job('j1', '밀림'), end('j1'),
      srv('사진 정보 물음'), rcv('사진 정보 물음'), opt(cont), job('j2', '끝남'), opt(end('j2', 0))] },
  { name: 'D:error:tracked-then-put', flags: 'OLD', sc: Object.assign({ err: 1 }, TS),
    steps: [U.toggle, srv('분석 요청'), rcv('분석 요청'), job('j1', '오류'), U.dpi, srv('축척 요청'), rcv('축척 요청'), job('j2', '끝남'), opt(end('j2')), opt(end('j1'))] },
  { name: 'D:error:rck:put,post:hold-none', flags: 'OLD', sc: Object.assign({ err: 1 }, TS),
    steps: [U.toggle, srv('분석 요청'), job('j1', '오류'), U.dpi, srv('축척 요청'), rcv('축척 요청'), rcv('분석 요청'), opt(end('j1')),
      opt(srv('사진 정보 물음')), opt(rcv('사진 정보 물음')), opt(cont), job('j2', '끝남')] },
  { name: 'F:two:answers-while-away:put,post', flags: 'OLD', sc: { maxActs: 4, per: { toggle: 1, scale: 1, switch: 2 } },
    steps: [U.toggle, srv('분석 요청'), U.dpi, srv('축척 요청')].concat(settleB, [rcv('축척 요청'), rcv('분석 요청'), job('j1', '밀림'), job('j2', '끝남'), opt(end('j1')), opt(end('j2'))], backA) },
  { name: 'F:two:answers-while-away:post,put', flags: 'OLD', sc: { maxActs: 4, per: { toggle: 1, scale: 1, switch: 2 } },
    steps: [U.toggle, srv('분석 요청'), U.dpi, srv('축척 요청')].concat(settleB, [rcv('분석 요청'), rcv('축척 요청'), job('j1', '밀림'), job('j2', '끝남'), opt(end('j1')), opt(end('j2'))], backA) },
  { name: 'F:two:followers-finish-while-away', flags: 'OLD', sc: { maxActs: 4, per: { toggle: 1, scale: 1, switch: 2 } },
    steps: [U.toggle, srv('분석 요청'), U.dpi, srv('축척 요청'), rcv('축척 요청'), rcv('분석 요청'), job('j1', '밀림'), opt(end('j1')),
      opt(srv('사진 정보 물음\\(A\\)')), opt(rcv('사진 정보 물음\\(A\\)')), opt(cont), job('j2', '끝남')].concat(settleB, [opt(end('j2', 0)), opt(end('j2', 1))], backA) },
  { name: 'F:two:followers-finish-while-away (RCK-01 을 고치기 전 ab98a84 에서)', flags: 'PRE_RCK', sc: { maxActs: 4, per: { toggle: 1, scale: 1, switch: 2 } },
    steps: [U.toggle, srv('분석 요청'), U.dpi, srv('축척 요청'), rcv('축척 요청'), rcv('분석 요청'), job('j1', '밀림'), opt(end('j1')),
      opt(srv('사진 정보 물음\\(A\\)')), opt(rcv('사진 정보 물음\\(A\\)')), opt(cont), job('j2', '끝남')].concat(settleB, [opt(end('j2', 0)), opt(end('j2', 1))], backA) },
  { name: '코드로만 읽은 순서 1(분석 요청 둘의 답이 뒤바뀌어 마지막으로 보낸 번호가 옛 번호로 덮임)', flags: 'OLD', sc: { maxActs: 2, per: { toggle: 2 } },
    steps: [U.toggle, U.toggle, srv('분석 요청\\(A, k=K1'), srv('분석 요청\\(A, k=K2'), rcv('분석 요청\\(A, k=K2'), rcv('분석 요청\\(A, k=K1')] },
  { name: '코드로만 읽은 순서 2(보낸 분석이 오류로 끝난 것을 화면이 알기 전에 축척을 바꿈)', flags: 'OLD', sc: Object.assign({ err: 1 }, TS),
    steps: [U.toggle, srv('분석 요청'), rcv('분석 요청'), job('j1', '오류'), U.dpi, srv('축척 요청'), rcv('축척 요청')] },
  { name: '새로 찾은 순서(한 화면의 분석 요청 둘이 서버에 뒤바뀌어 닿음)', flags: 'OLD', sc: { maxActs: 2, per: { toggle: 2 } },
    steps: [U.toggle, U.toggle, srv('분석 요청\\(A, k=K2'), srv('분석 요청\\(A, k=K1')] },
];

function follow(order, client, flags) {
  const sc = Object.assign({ name: order.name, client: client, flags: flags }, order.sc);
  const w = walker(sc);
  const skipped = [];
  let stopped = null;
  for (const st of order.steps) {
    const re = st.re || st;
    let got = null;
    try { got = w.take(re); } catch (e) { stopped = String(e.message); break; }
    if (!got) {
      if (st.optional || client === 'new') { skipped.push(String(re)); continue; }
      stopped = '이 걸음을 밟을 수 없음: ' + re;
      break;
    }
  }
  const W = w.world();
  W.B.acts = 0; W.B.other = 0; W.B.err = 0; W.B.lose = 0;
  const rest = run(sc, { root: W, traces: 1 });
  const kinds = {};
  for (const k of w.found) { kinds[k] = (kinds[k] || 0) + 1; }
  for (const k of Object.keys(rest.violations)) { kinds[k] = (kinds[k] || 0) + rest.violations[k].count; }
  return { taken: w.taken, skipped: skipped, stopped: stopped, onPath: w.found, rest: rest, kinds: kinds };
}

/* ── D 항목의 이름 붙은 순서 ──
   steps 는 탐색기가 찍은 걸음 이름 그대로입니다(앞부분이 같으면 맞음. 오류 글 보임 같은 꼬리는 붙어도 됨).
   steps 만 있으면: 그 걸음을 밟은 뒤 사용자는 더 움직이지 않고(다른 창도), 서버 쪽 남은 사건(오류·끊김 등의 몫)은 그대로 두고
   남은 일의 모든 순서를 돌립니다(그 안의 합류 검사도 함께). pair 가 있으면: 사용자 동작·서버 쪽 사건 차례가 같고 답이 닿는
   차례만 다른 두 길을 끝까지 밟아 끝 상태의 보이는 것이 같은지 봅니다(D7) */
const lit = (t) => new RegExp('^' + t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
const D_ORDERS = [
  { name: 'D1 빼기 전에 보낸 분석의 오류를 다시 연 사진을 읽는 사이에 알게 됨', mutant: 'D1-noReopenInfo', sc: 'd1-remove-reopen-switch-error',
    // 재수정 3차: 분석이 도는 동안의 빼기는 그 끝을 기다리므로, 빼기를 보낸 뒤 그 답 전에 모양 단추를 누른 차례로 밟음
    steps: ['사용자: 목록에서 빼기(A)', '사용자: 모양 단추(A, K1)', '서버가 받음: 분석 요청(A, k=K1, 판 1, seq 2)', '서버: 작업 j1 오류로 끝남(error)',
      '서버가 받음: 목록에서 빼기(A)', '화면이 답을 받음: 목록에서 빼기(A) → 200', '화면이 답을 받음: 분석 요청(A, k=K1, 판 1, seq 2) → 202 j1',
      '사용자: A 를 다시 엶', '사용자: 사진 B 고름', '서버가 받음: 사진 읽기(A)', '화면이 답을 받음: 사진 읽기(A) → 200'] },
  { name: 'D2 거절된 요청의 칸을 아직 받아들여졌을 수 있는 가장 새 내 값으로 되돌림', mutant: 'D2-dropOnReject', sc: 'f13-bad-toggle-number2',
    steps: ['사용자: 세기 칸에 숫자(A, T1, 0.5초 기다림)', '0.5초가 지남(A 의 숫자를 보냄)', '사용자: 서버가 받지 않는 값을 넣음(A, X2)',
      '서버가 받음: 분석 요청(A, t=T1, 판 1, seq 2)', '서버가 받음: 분석 요청(A, t=X2, 판 1, seq 4)', '화면이 답을 받음: 분석 요청(A, t=X2, 판 1, seq 4) → 400',
      '사용자: 모양 단추(A, K3)'] },
  { name: 'D3 옛 요청의 400 이 0.5초 타이머(더 새 요청)보다 먼저 오든 뒤에 오든 끝이 같음', mutant: 'D3-rejectNow', sc: 'd3-bad-number-export',
    steps: ['사용자: [내보내기]', '사용자: 서버가 받지 않는 값을 넣음(A, X1)', '서버가 받음: 분석 요청(A, t=X1, 판 1, seq 2)', '사용자: 세기 칸에 숫자(A, T2, 0.5초 기다림)'] },
  // D4·func-1(재수정 3차): 빼기가 409 를 받는 것은 이 화면이 모르는 다른 창의 작업이 서버에서 기다릴 때뿐이라(내 분석이 도는 동안의
  // 빼기는 그 끝을 기다림) 다른 창의 축척 바꿈으로 밟음
  { name: 'D4 숫자를 치고 0.5초 안에 뺐는데 빼기가 409 면 그 숫자를 다시 기다렸다 보냄', mutant: 'D4-noRewait', sc: 'd4x-number-remove-other',
    steps: ['사용자: 세기 칸에 숫자(A, T1, 0.5초 기다림)', '사용자: 목록에서 빼기(A)', '다른 창: A 의 축척 바꿈', '서버가 받음: 목록에서 빼기(A)',
      '화면이 답을 받음: 목록에서 빼기(A) → 409'] },
  { name: 'D4 빼기 답이 오기 전에 다른 사진으로 옮겼으면 빼기가 409 일 때 그 숫자를 보냄(옮길 때와 같게)', mutant: 'D4-noAwaySend', sc: 'd4y-number-remove-switch-other',
    steps: ['사용자: 세기 칸에 숫자(A, T1, 0.5초 기다림)', '사용자: 목록에서 빼기(A)', '사용자: 사진 B 고름', '다른 창: A 의 축척 바꿈',
      '서버가 받음: 목록에서 빼기(A)', '화면이 답을 받음: 목록에서 빼기(A) → 409'] },
  { name: 'D5 빼기 전에 떠난 분석 요청이 다시 연 사진에 닿으면 409 stale_request', mutant: 'D5-noOpened', sc: 'c9-remove-reopen-error',
    steps: ['사용자: 목록에서 빼기(A)', '사용자: 모양 단추(A, K1)', '서버가 받음: 목록에서 빼기(A)', '화면이 답을 받음: 목록에서 빼기(A) → 200',
      '사용자: A 를 다시 엶', '서버가 받음: 분석 요청(A, k=K1, 판 1, seq 2)'] },
  { name: 'D6 같은 rev 의 늦게 온 옛 장을 보이지 않음(더 나중에 물은 답만)', mutant: 'D6-anyAsk', sc: 'f5c-steal',
    steps: ['사용자: 모양 단추(A, K1)', '사용자: 세기 칸에 숫자(A, T2, 0.5초 기다림)', '0.5초가 지남(A 의 숫자를 보냄)',
      '서버가 받음: 분석 요청(A, k=K1 t=T2, 판 1, seq 4)', '화면이 답을 받음: 분석 요청(A, k=K1 t=T2, 판 1, seq 4) → 202 j1', '서버: 작업 j1 끝남(done)',
      '서버가 받음: 분석 요청(A, k=K1, 판 1, seq 2)', '서버가 받음: 사진 정보 물음(A)', '화면이 답을 받음: 사진 정보 물음(A) → 200',
      '화면이 답을 받음: 분석 요청(A, k=K1, 판 1, seq 2) → 409'] },
  { name: 'D7 보고 있는 사진의 다른 창 작업 오류는 끝남을 받기 전에 사진 정보로 알아도 같게 뜸', mutant: 'D7-noViewing', sc: 'c7a-number-other-error-tick',
    steps: ['사용자: 세기 칸에 숫자(A, T1, 0.5초 기다림)', '0.5초가 지남(A 의 숫자를 보냄)', '서버가 받음: 분석 요청(A, t=T1, 판 1, seq 2)',
      '화면이 답을 받음: 분석 요청(A, t=T1, 판 1, seq 2) → 202 j1', '서버가 받음: 사진 정보 물음(A)', '화면이 답을 받음: 사진 정보 물음(A) → 200',
      '서버: 작업 j1 끝남(done)', '5초 물음: 서버의 rev 가 화면이 아는 것보다 새 것', '다른 창: A 의 모양 단추', '화면이 작업 j1 의 끝(done)을 받음',
      '서버가 받음: 사진 정보 물음(A)'] },
  { name: 'D7 이어 내보내기: 사진 정보 답이 [내보내기]보다 먼저 오든 뒤에 오든 끝이 같음', mutant: 'D7-chainDrop', sc: 'c5-export-error',
    pair: [
      ['사용자: 세기 칸에 숫자(A, T1, 0.5초 기다림)', '0.5초가 지남(A 의 숫자를 보냄)', '서버가 받음: 분석 요청(A, t=T1, 판 1, seq 2)',
        '화면이 답을 받음: 분석 요청(A, t=T1, 판 1, seq 2) → 202 j1', '서버가 받음: 사진 정보 물음(A)', '화면이 답을 받음: 사진 정보 물음(A) → 200',
        '서버: 작업 j1 오류로 끝남(error)', '화면이 작업 j1 의 끝(error)을 받음', '서버가 받음: 사진 정보 물음(A)', '사용자: 모양 단추(A, K2)',
        '서버가 받음: 분석 요청(A, t=T1 k=K2, 판 1, seq 4)', '화면이 답을 받음: 분석 요청(A, t=T1 k=K2, 판 1, seq 4) → 202 j2', '서버: 작업 j2 끝남(done)',
        '서버가 받음: 사진 정보 물음(A)', '사용자: [내보내기]', '화면이 답을 받음: 사진 정보 물음(A) → 200', '화면이 답을 받음: 사진 정보 물음(A) → 200'],
      ['사용자: 세기 칸에 숫자(A, T1, 0.5초 기다림)', '0.5초가 지남(A 의 숫자를 보냄)', '서버가 받음: 분석 요청(A, t=T1, 판 1, seq 2)',
        '화면이 답을 받음: 분석 요청(A, t=T1, 판 1, seq 2) → 202 j1', '서버가 받음: 사진 정보 물음(A)', '화면이 답을 받음: 사진 정보 물음(A) → 200',
        '서버: 작업 j1 오류로 끝남(error)', '화면이 작업 j1 의 끝(error)을 받음', '서버가 받음: 사진 정보 물음(A)', '사용자: 모양 단추(A, K2)',
        '화면이 답을 받음: 사진 정보 물음(A) → 200', '서버가 받음: 분석 요청(A, t=T1 k=K2, 판 1, seq 4)',
        '화면이 답을 받음: 분석 요청(A, t=T1 k=K2, 판 1, seq 4) → 202 j2', '서버: 작업 j2 끝남(done)', '서버가 받음: 사진 정보 물음(A)',
        '화면이 답을 받음: 사진 정보 물음(A) → 200', '사용자: [내보내기]']] },
  { name: 'D7 덮였던 오류의 칸을 되돌릴 때 그 오류 글을 다시 띄움(답을 잃은 요청)', mutant: 'D7-noAgain', sc: 'c4-lost-error',
    steps: ['사용자: 모양 단추(A, K1)', '사용자: 세기 칸에 숫자(A, T2, 0.5초 기다림)', '서버가 받음: 분석 요청(A, k=K1, 판 1, seq 2)',
      '화면이 답을 받음: 분석 요청(A, k=K1, 판 1, seq 2) → 202 j1', '서버: 작업 j1 오류로 끝남(error)', '서버가 받음: 사진 정보 물음(A)',
      '0.5초가 지남(A 의 숫자를 보냄)', '화면이 답을 받음: 사진 정보 물음(A) → 200', '연결 끊김(서버에 닿지 못함): 분석 요청(A, k=K1 t=T2, 판 1, seq 4)',
      '서버가 받음: 사진 정보 물음(A)'] },
  { name: 'D7 미뤄 둔 거절을 [수동 값]이 풀 때도 그 칸을 되돌림', mutant: 'D7-relNoRevert', sc: 'd7a-bad-toggle-number-pick',
    pair: [
      ['사용자: 서버가 받지 않는 값을 넣음(A, X1)', '서버가 받음: 분석 요청(A, t=X1, 판 1, seq 2)', '사용자: 모양 단추(A, K2)',
        '서버가 받음: 분석 요청(A, t=X1 k=K2, 판 1, seq 4)', '사용자: 세기 칸에 숫자(A, T3, 0.5초 기다림)', '사용자: [수동 값]만 고름(A)',
        '화면이 답을 받음: 분석 요청(A, t=X1, 판 1, seq 2) → 400', '화면이 답을 받음: 분석 요청(A, t=X1 k=K2, 판 1, seq 4) → 400'],
      ['사용자: 서버가 받지 않는 값을 넣음(A, X1)', '서버가 받음: 분석 요청(A, t=X1, 판 1, seq 2)', '사용자: 모양 단추(A, K2)',
        '서버가 받음: 분석 요청(A, t=X1 k=K2, 판 1, seq 4)', '사용자: 세기 칸에 숫자(A, T3, 0.5초 기다림)',
        '화면이 답을 받음: 분석 요청(A, t=X1, 판 1, seq 2) → 400', '화면이 답을 받음: 분석 요청(A, t=X1 k=K2, 판 1, seq 4) → 400',
        '사용자: [수동 값]만 고름(A)']] },
  { name: 'D7 되돌린 값이 서버가 이미 적용한 번호의 것이면 보낼 설정으로 두지 않음', mutant: 'D7-revertApplied', sc: 'd7b-number-toggle-bad-pick',
    steps: ['사용자: 세기 칸에 숫자(A, T1, 0.5초 기다림)', '0.5초가 지남(A 의 숫자를 보냄)', '사용자: 모양 단추(A, K2)', '사용자: 서버가 받지 않는 값을 넣음(A, X3)',
      '사용자: [수동 값]만 고름(A)', '서버가 받음: 분석 요청(A, t=T1, 판 1, seq 2)', '화면이 답을 받음: 분석 요청(A, t=T1, 판 1, seq 2) → 202 j1',
      '서버가 받음: 분석 요청(A, t=X3 k=K2, 판 1, seq 6)', '서버: 작업 j1 끝남(done)', '서버가 받음: 분석 요청(A, t=T1 k=K2, 판 1, seq 4)',
      '서버가 받음: 사진 정보 물음(A)', '화면이 답을 받음: 사진 정보 물음(A) → 200'] },
  { name: 'D8 작업 보기가 404 이면 사진 상태를 다시 받음', mutant: 'D8-poll404', sc: 'd8a-pick-value-poll404',
    steps: ['사용자: 모양 단추(A, K1)', '서버가 받음: 분석 요청(A, k=K1, 판 1, seq 2)', '화면이 답을 받음: 분석 요청(A, k=K1, 판 1, seq 2) → 202 j1',
      '서버가 받음: 사진 정보 물음(A)', '화면이 답을 받음: 사진 정보 물음(A) → 200', '서버: 작업 j1 끝남(done)', '화면이 작업 j1 을 물었으나 404(작업을 모름)'] },
  { name: 'D8 사진 읽기 실패를 읽힌 것으로 보지 않음', mutant: 'D8-broken', sc: 'd8b-switch-broken',
    steps: ['사용자: 사진 B 고름', '서버가 받음(사진 읽기 실패): 사진 읽기(B)', '화면이 답을 받음: 사진 읽기(B) → 200 읽기 실패'] },
];

/* ── 재수정 1차(2026-12-12)의 이름 붙은 순서 ──
   독립 검증이 찾은 순서. 꼴과 판정은 D_ORDERS 와 같고(새 규칙에서 어김 0, 고친 줄을 되돌린 변종 mutant 에서는 어김), 시험은
   tests/unit/test_app_sync_orders.py 의 '이름 붙은 순서'와 '재수정 1차' 변종 시험이 봅니다 */
const R_ORDERS = [
  // 재수정 3차: 빼기 409 는 다른 창의 작업으로만 닿으므로(D4 와 같음) 다른 창의 축척 바꿈으로 밟음
  { name: 'R func-1 D4 셋째: 빼기 409 가 A 로 돌아와 읽는 중에 닿아도 친 숫자를 보냄', mutant: 'R-d4BackNoSend', sc: 'd4z-number-remove-switch-back-other',
    steps: ['사용자: 세기 칸에 숫자(A, T1, 0.5초 기다림)', '사용자: 목록에서 빼기(A)', '사용자: 사진 B 고름', '사용자: 사진 A 고름',
      '다른 창: A 의 축척 바꿈', '서버가 받음: 사진 읽기(A)', '화면이 답을 받음: 사진 읽기(A) → 200', '서버가 받음: 목록에서 빼기(A)',
      '화면이 답을 받음: 목록에서 빼기(A) → 409'] },
  { name: 'R func-2 분석 답을 [내보내기] 뒤에 잃어도 이어 내보내기를 걸어 둔 채 다시 물음', mutant: 'R-lostAnalyzeDrops', sc: 's7-lost-connection',
    steps: ['사용자: 모양 단추(A, K1)', '서버가 받음: 분석 요청(A, k=K1, 판 1, seq 2)', '사용자: [내보내기]',
      '연결 끊김(답을 받지 못함): 분석 요청(A, k=K1, 판 1, seq 2)'] },
  { name: 'R func-2 축척 답을 [내보내기] 뒤에 잃어도 이어 내보내기를 걸어 둔 채 다시 물음', mutant: 'R-lostScaleDrops', sc: 's7-lost-connection',
    steps: ['사용자: dpi 칸 Enter(A, s1)', '서버가 받음: 축척 요청(A, s1)', '사용자: [내보내기]', '연결 끊김(답을 받지 못함): 축척 요청(A, s1)'] },
  { name: 'R func-5 고른 사진의 읽기 답을 끊김에 잃어도 연결이 돌아오면 다시 읽음', mutant: 'R-lostLoadNoReload', sc: 'r5-switch-lose-load',
    steps: ['사용자: 사진 B 고름', '서버가 받음: 사진 읽기(B)', '연결 끊김(답을 받지 못함): 사진 읽기(B)'] },
  { name: 'R func-6 맞지 않는 값의 거절이 A 로 돌아와 읽는 중에 닿아도 글을 띄우지 않음(떠나기 전에 닿은 때와 같은 끝)', mutant: 'R-awayRejectShown',
    sc: 'r6-bad-switch-back',
    steps: ['사용자: 서버가 받지 않는 값을 넣음(A, X1)', '서버가 받음: 분석 요청(A, t=X1, 판 1, seq 2)', '사용자: 사진 B 고름', '서버가 받음: 사진 읽기(B)',
      '화면이 답을 받음: 사진 읽기(B)', '서버가 받음: 사진 정보 물음(B)', '화면이 답을 받음: 사진 정보 물음(B)', '사용자: 사진 A 고름',
      '화면이 답을 받음: 분석 요청(A, t=X1, 판 1, seq 2) → 400'] },
  { name: 'R func-7 분석 오류를 안 뒤에 누른 [내보내기]도 이어 내보내기가 그 오류로 그만둘 때처럼 한 번 막음', mutant: 'R-errorExportFirst',
    sc: 'r7-error-export-twice',
    steps: ['사용자: 모양 단추(A, K1)', '서버가 받음: 분석 요청(A, k=K1, 판 1, seq 2)', '화면이 답을 받음: 분석 요청(A, k=K1, 판 1, seq 2) → 202 j1',
      '서버가 받음: 사진 정보 물음(A)', '화면이 답을 받음: 사진 정보 물음(A) → 200', '서버: 작업 j1 오류로 끝남(error)', '화면이 작업 j1 의 끝(error)을 받음',
      '서버가 받음: 사진 정보 물음(A)', '화면이 답을 받음: 사진 정보 물음(A)', '사용자: [내보내기] [오류 글 보임: job:j1]'] },
  // func-3: 앞 축척 요청이 서버에 닿고 그 답이 화면에 닿기 전에 둘째 dpi 를 침. 둘째 dpi 를 줄에 두었다가 보내야 함(버리면 I3q, 줄에서
  // 꺼내지 않으면 쉬는 상태의 I3q)
  { name: 'R func-3 앞 축척 답이 오기 전에 친 둘째 dpi 를 버리지 않고 줄에 두었다가 보냄', mutant: 'R-queueDrop', sc: 'q3a-scale-twice',
    steps: ['사용자: dpi 칸 Enter(A, s1)', '서버가 받음: 축척 요청(A, s1)', '사용자: dpi 칸 Enter(A, s2)'] },
  { name: 'R func-3 줄에 둔 둘째 dpi 를 앞 축척이 끝난 뒤 보냄', mutant: 'R-queueNoDrain', sc: 'q3a-scale-twice',
    steps: ['사용자: dpi 칸 Enter(A, s1)', '서버가 받음: 축척 요청(A, s1)', '사용자: dpi 칸 Enter(A, s2)'] },
  // func-3 뒤따름: 모양 단추 → 되돌리기(도는 중이라 줄에 둠) → 사진 B 로 옮김. 그 뒤 어느 차례로 와도 A 에 되돌리기를 보내야 함(옮길 때
  // 버리면 I3q)
  { name: 'R func-3 줄에 둔 되돌리기를 다른 사진으로 옮겨도 버리지 않음', mutant: 'R-queueSwitchDrop', sc: 'q3d-toggle-undo-switch',
    steps: ['사용자: 모양 단추(A, K1)', '사용자: 되돌리기(A)', '사용자: 사진 B 고름'] },
  // 재수정 2차(2026-12-12). R1-06: 첫 빼기가 서버에 닿고 그 답이 화면에 닿기 전에 둘째 빼기를 누름. 둘째 빼기를 그때의 판 번호로 바로
  // 보내면 첫 빼기의 답이 늦을 때 409(I3k). 줄에 두었다가 첫 빼기 뒤의 사진 상태를 받은 뒤 보내야 함.
  // [재수정 5차] P1 서버는 이름을 실은 줄 명령의 판 번호를 보지 않아 그 409 가 생기지 않으므로, 첫 빼기가 서버에 닿기 전에 둘째를 눌러
  // 둘째가 먼저 닿는 차례(I9s)를 봅니다
  { name: 'R R1-06 첫 빼기의 답이 오기 전에 누른 둘째 빼기를 줄에 두었다가 그 뒤에 보냄', mutant: 'R-editNoQueue', sc: 'q4a-edit-twice',
    steps: ['사용자: 물체 빼기(A, 판 번호만 오름)', '사용자: 물체 빼기(A, 판 번호만 오름)'] },
  // R1-02: A 에 모양 단추 → 되돌리기(도는 중이라 줄에 둠) → B 로 옮겨 [내보내기]. A 의 되돌리기를 보내고 그 사진 상태를 받은 뒤에 내보내야 함
  // (바로 내보내면 I6u)
  { name: 'R R1-02 다른 사진의 줄에 둔 되돌리기를 보내고 조용해진 뒤에 내보냄', mutant: 'R-exportIgnoresQueue', sc: 'q4c-toggle-undo-switch-export',
    steps: ['사용자: 모양 단추(A, K1)', '사용자: 되돌리기(A)', '사용자: 사진 B 고름', '사용자: [내보내기]'] },
  // R1-02 뒤따름: 다른 사진(A)의 줄을 기다리는 내보내기가 A 의 분석 오류로 그만두면, A 의 오류 뒤 B 에서 누른 [내보내기](내보냄)와 끝이 다름.
  // 두 길은 사용자 동작·서버 쪽 차례가 같고 A 의 마지막 사진 정보가 [내보내기] 앞에 닿는지만 다름(그만두는 변종은 합류 CF)
  { name: 'R R1-02 뒤따름 다른 사진의 줄을 기다리는 내보내기는 그 사진의 오류로 그만두지 않음', mutant: 'R-otherDropsOnError',
    sc: 'q4d-toggle-undo-switch-export-error',
    pair: [
      ['사용자: 모양 단추(A, K1)', '서버가 받음: 분석 요청(A, k=K1, 판 1, seq 2)', '화면이 답을 받음: 분석 요청(A, k=K1, 판 1, seq 2) → 202 j1',
        '서버가 받음: 사진 정보 물음(A)', '화면이 답을 받음: 사진 정보 물음(A) → 200', '서버: 작업 j1 오류로 끝남(error)', '화면이 작업 j1 의 끝(error)을 받음',
        '서버가 받음: 사진 정보 물음(A)', '사용자: 되돌리기(A)', '사용자: 사진 B 고름', '서버가 받음: 사진 읽기(B)', '화면이 답을 받음: 사진 읽기(B) → 200',
        '서버가 받음: 사진 정보 물음(B)', '사용자: [내보내기]', '화면이 답을 받음: 사진 정보 물음(A) → 200', '화면이 답을 받음: 사진 정보 물음(B) → 200'],
      ['사용자: 모양 단추(A, K1)', '서버가 받음: 분석 요청(A, k=K1, 판 1, seq 2)', '화면이 답을 받음: 분석 요청(A, k=K1, 판 1, seq 2) → 202 j1',
        '서버가 받음: 사진 정보 물음(A)', '화면이 답을 받음: 사진 정보 물음(A) → 200', '서버: 작업 j1 오류로 끝남(error)', '화면이 작업 j1 의 끝(error)을 받음',
        '서버가 받음: 사진 정보 물음(A)', '사용자: 되돌리기(A)', '사용자: 사진 B 고름', '화면이 답을 받음: 사진 정보 물음(A) → 200',
        '서버가 받음: 사진 읽기(B)', '화면이 답을 받음: 사진 읽기(B) → 200', '서버가 받음: 사진 정보 물음(B)', '사용자: [내보내기]',
        '화면이 답을 받음: 사진 정보 물음(B) → 200']] },
  // R1-04: 축척 s1 의 답(200 j1)과 뒤따른 사진 상태(j1 이 기다리는 중)를 받고, 서버에서 j1 이 끝났는데 그 끝을 화면이 알기 전에 s2 를 침.
  // 재수정 3차 뒤로 s2 는 j1 의 끝과 판이 오른 사진 상태를 기다렸다가 판 2 로 갑니다(사진마다 한 줄). 그 기다림과 409 뒤 다시 보내기를 함께
  // 되돌리면 s2 가 판 1 로 가서 409 를 받아 I3k(재수정 2차에는 s1 의 답 바로 뒤에 s2 를 쳤으나, 이제 그때는 뒤따르는 사진 상태를 기다리는
  // 줄이 막으므로 사진 상태를 받은 뒤로 옮김)
  { name: 'R R1-04 앞 축척 작업이 끝난 줄 모른 채 친 축척의 판 번호 충돌은 한 번 다시 보냄', mutant: 'R-scaleNoResend', sc: 'q3a-scale-twice',
    steps: ['사용자: dpi 칸 Enter(A, s1)', '서버가 받음: 축척 요청(A, s1)', '화면이 답을 받음: 축척 요청(A, s1) → 200 j1',
      '서버가 받음: 사진 정보 물음(A)', '화면이 답을 받음: 사진 정보 물음(A) → 200', '서버: 작업 j1 끝남(done)', '사용자: dpi 칸 Enter(A, s2)'] },
];

function scenarioOf(name) {
  const sc = SCENARIOS.find((s) => s.name === name && s.client === 'new');
  if (!sc) { throw new Error('모르는 시나리오: ' + name); }
  return Object.assign({}, sc);
}

const HELD = '창마다 차례(cseq)라 생기지 않는 걸음: ';
/** 걸음을 차례로 밟습니다. 돌려주는 값: { w, taken, stopped } */
function walk(sc, steps) {
  const w = walker(sc);
  let stopped = null;
  for (const t of steps) {
    let got = null;
    try { got = w.take(lit(t)); } catch (e) { stopped = String(e.message); break; }
    if (!got) {
      // [재수정 6차] 서버가 창마다 cseq 차례로 받아(Sequencer) 앞서 보낸 요청보다 먼저 닿을 수 없는 걸음: 그 뒤바뀜이 이제 생기지 않음
      stopped = (w.heldByOrder && w.heldByOrder(lit(t)) ? HELD : '이 걸음을 밟을 수 없음: ') + t;
      break;
    }
  }
  return { w: w, taken: w.taken, stopped: stopped };
}

/** D 순서 하나를 지금 규칙 파일(PLANTIMG_SYNC_RULES 로 바꿀 수 있음)로 돌립니다 */
function followD(order) {
  const sc = scenarioOf(order.sc);
  const kinds = {};
  const add = (k, n) => { kinds[k] = (kinds[k] || 0) + n; };
  if (order.pair) {
    const ends = [];
    let stopped = null;
    let taken = 0;
    for (const steps of order.pair) {
      const r = walk(sc, steps);
      taken += r.taken.length;
      for (const k of r.w.found) { add(k, 1); }
      if (r.stopped) { stopped = r.stopped; break; }
      // [재수정 6차] 내보내기는 예약 요청이 서버에 닿고 그 답·작업 끝을 받는 걸음으로 나뉘었습니다. 적어 둔 걸음 뒤에 남은 것이 서버 쪽
      // 사건뿐이면 두 길 모두 같은 차례(첫 사건부터)로 끝까지 밟습니다(사용자는 더 움직이지 않음)
      for (let g = 0; g < 200 && r.w.labels().length && r.w.labels().every((l) => !/^사용자|^다른 창/.test(l)); g += 1) {
        const first = r.w.labels()[0];
        r.w.take(new RegExp('^' + first.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '$'));
      }
      if (r.w.labels().length) { stopped = '끝 상태가 아님: ' + r.w.labels().join(' | '); break; }
      const v = r.w.vis();
      ends.push(typeof v === 'string' ? v : JSON.stringify(v));
    }
    if (!stopped && ends[0] !== ends[1]) { add('CF 이름 붙은 두 길의 끝 상태가 다름', 1); }
    return { name: order.name, taken: taken, stopped: stopped, kinds: kinds, ends: ends };
  }
  const r = walk(sc, order.steps);
  for (const k of r.w.found) { add(k, 1); }
  let rest = null;
  if (!r.stopped) {
    const W = r.w.world();
    W.B.acts = 0; W.B.other = 0;                     // 사용자(와 다른 창)는 더 움직이지 않음. 서버 쪽 사건의 몫은 그대로
    rest = run(Object.assign({}, sc, { name: order.name }), { root: W, traces: 1 });
    for (const k of Object.keys(rest.violations)) { add(k, rest.violations[k].count); }
  }
  return { name: order.name, taken: r.taken.length, stopped: r.stopped, kinds: kinds,
    rest: rest ? { states: rest.states, terminals: rest.terminals, capped: rest.capped } : null };
}

module.exports = { ORDERS, D_ORDERS, R_ORDERS, follow, followD, HELD };

if (require.main === module) {
  const args = process.argv.slice(2);
  const want = args[0] && args[0][0] !== '-' ? args[0] : '';
  const verbose = args.indexOf('--steps') >= 0;
  const json = args.indexOf('--json') >= 0;
  for (const order of ORDERS) {
    if (want && order.name.indexOf(want) < 0) { continue; }
    if (!json) { console.log('■ ' + order.name); }
    let printedOld = false;
    for (const [client, flagName] of [['old', order.flags], ['old', 'OLD'], ['new', null]]) {
      if (client === 'old' && flagName === 'OLD' && order.flags === 'OLD' && printedOld) { continue; }
      if (client === 'old' && flagName === 'OLD') { printedOld = true; }
      const r = follow(order, client, flagName ? FLAGS[flagName] : undefined);
      if (json) {
        console.log(JSON.stringify({ order: order.name, client: client, flags: flagName || null, taken: r.taken.length, skipped: r.skipped.length,
          stopped: r.stopped, states: r.rest.states, terminals: r.rest.terminals, terminalBad: r.rest.terminalBad, kinds: r.kinds }));
        continue;
      }
      const who = client === 'new' ? '새 설계        ' : '지금 규칙 ' + (flagName === 'OLD' ? '01b85bf' : flagName).padEnd(10);
      const list = Object.keys(r.kinds).map((k) => k.split(' ')[0] + '×' + r.kinds[k]).join(', ');
      console.log('   ' + who + ' 밟은 걸음 ' + r.taken.length + (r.skipped.length ? '(건너뜀 ' + r.skipped.length + ')' : '')
        + (r.stopped ? ' [멈춤: ' + r.stopped + ']' : '')
        + ' | 그 뒤의 모든 순서: 상태 ' + r.rest.states + ', 끝 상태 ' + r.rest.terminals + ', 어긴 끝 상태 ' + r.rest.terminalBad
        + ' | 어김 ' + (list || '없음'));
      if (verbose) { r.taken.forEach((t, i) => console.log('        ' + (i + 1) + '. ' + t)); }
      for (const k of Object.keys(r.kinds)) { console.log('        - ' + k + ' ' + r.kinds[k] + '곳'); }
    }
  }
  for (const order of D_ORDERS.concat(R_ORDERS)) {
    if (want && order.name.indexOf(want) < 0) { continue; }
    const r = followD(order);
    const refix = R_ORDERS.indexOf(order) >= 0;
    if (json) { console.log(JSON.stringify(Object.assign({ order: order.name, client: 'new', mutant: order.mutant, refix: refix }, r))); continue; }
    const list = Object.keys(r.kinds).map((k) => k.split(' ')[0] + '×' + r.kinds[k]).join(', ');
    console.log('■ ' + order.name + '\n   새 설계 밟은 걸음 ' + r.taken + (r.stopped ? ' [멈춤: ' + r.stopped + ']' : '')
      + (r.rest ? ' | 그 뒤의 모든 순서: 상태 ' + r.rest.states + ', 끝 상태 ' + r.rest.terminals : '') + ' | 어김 ' + (list || '없음'));
    for (const k of Object.keys(r.kinds)) { console.log('        - ' + k + ' ' + r.kinds[k] + '곳'); }
  }
}
