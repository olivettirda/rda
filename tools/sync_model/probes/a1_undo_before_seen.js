'use strict';
/* F2(설계 2판): 분석 전 사진. w1 이 K1 을 고르고 [분석] → 끝남. w1 이 '끝난 사진 상태'를 받기 전/후에 w2 가 되돌리기.
   두 차례의 w1 끝 상태(받지 않은 변경·보이는 k)가 같은가? 1판 규칙은 한쪽에 K1 이 받지 않은 변경으로 남았습니다.
   쓰는 법: [PROBE_RULES=new|v1] node a1_undo_before_seen.js [-v]   마지막 줄: JSON {same, a, b} */
const path = require('path');
function run(order) {
  delete require.cache[require.resolve(path.join(__dirname, 'drive.js'))];
  const D = require(path.join(__dirname, 'drive.js'));
  const W = D.world({ analyzedA: false });
  D.open(W, 'w1', 'A');
  D.open(W, 'w2', 'A');
  D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '모양 단추 K1(분석 전: 기억만)');
  D.user(W, 'w1', { t: 'analyze' }, '[분석](A)');
  D.both(W, { who: 'w1', kind: 'analyze' });            // 202
  D.job(W, 'done');                                      // 서버: 끝남(K1 적용)
  D.tick(W, 'w2'); D.both(W, { who: 'w2', kind: 'info' });
  if (order === 'w1-sees-done-first') {
    D.both(W, { who: 'w1', kind: 'info' });              // w1: 202 뒤의 사진 상태(끝난 것)
  }
  D.user(W, 'w2', { t: 'undo' }, '되돌리기(A)');
  D.both(W, { who: 'w2', kind: 'undo' });
  D.drain(W);
  D.tick(W, 'w1'); D.drain(W);
  const v = D.view(W, 'w1', 'A');
  D.say(W, '(끝) 서버 analyzed=' + v.server.analyzed + ' k=' + v.server.settings.given.k + ' | w1 ov=' + JSON.stringify(v.screen.ov) + ' 보이는 k=' + v.screen.shown.k);
  if (process.argv[2] === '-v') { D.print(W, order); }
  return { order: order, ov: Object.keys(v.screen.ov || {}).map((k) => k + '=' + v.screen.ov[k].v), shownK: v.screen.shown.k };
}
const a = run('w1-sees-done-first');
const b = run('undo-before-w1-sees-done');
console.log(JSON.stringify({ probe: 'a1', same: JSON.stringify(a.ov) === JSON.stringify(b.ov) && a.shownK === b.shownK, a: a, b: b }));
