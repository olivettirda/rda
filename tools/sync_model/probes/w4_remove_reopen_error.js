'use strict';
/* F13나·D1: 빼기 → 빼기 전에 보낸 분석이 오류로 끝남 → 다시 열기 → 다른 사진을 고름. 1판·2판 규칙은 B 를 보는 동안 A 의 오류 글이
   뜨지 않고 A 를 다시 고를 때 늦게 떴습니다. 새 규칙(D1)은 다시 연 A 의 상태를 다른 사진을 고른 사이에도 받아 두어, 오류 글이
   B 를 보는 동안 한 번 뜨고 A 를 다시 골라도 더 뜨지 않습니다.
   쓰는 법: [PROBE_RULES=new|v1] node w4_remove_reopen_error.js [-v]   마지막 줄: JSON {whileB, afterA} */
const path = require('path');
const D = require(path.join(__dirname, 'drive.js'));
const W = D.world();
D.open(W, 'w1', 'A');
// 재수정 3차: 분석이 도는 동안의 빼기는 그 끝을 기다리므로(사진마다 한 줄) 빼기를 먼저 보내고 그 답 전에 모양 단추를 누릅니다.
// 서버 쪽 차례(분석이 닿음 → 오류로 끝남 → 빼기가 닿음)는 같습니다
D.user(W, 'w1', { t: 'remove', id: 'A' }, '목록에서 빼기(A)');
D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '모양 단추 K1');
D.srv(W, { kind: 'analyze' });
D.job(W, 'error');
D.srv(W, { kind: 'remove' });
D.rcv(W, { kind: 'remove' });
D.rcv(W, { kind: 'analyze' });
D.Server.openImage(W.S, 'A'); D.say(W, '사용자: A 를 다시 엶(서버가 되살림)');
D.user(W, 'w1', { t: 'select', id: 'A' }, 'A 고름');
D.user(W, 'w1', { t: 'select', id: 'B' }, '사진 B 고름');
D.drain(W);
D.tick(W, 'w1'); D.drain(W);
const errs = () => W.notes.filter((n) => n.what === 'error' && n.source === 'analyze' && n.id === 'A' && !n.again).length;
const whileB = errs();
D.say(W, '(B 를 보는 조용한 상태) A 의 오류 글 수 = ' + whileB + ', 서버 A 의 fails = ' + W.S.images.A.fails.length);
D.user(W, 'w1', { t: 'select', id: 'A' }, 'A 를 다시 고름');
D.drain(W);
const afterA = errs();
const v = D.view(W, 'w1', 'A');
D.say(W, '(A 를 다시 고른 뒤) A 의 오류 글 수 = ' + afterA + ', 보이는 k = ' + v.screen.shown.k);
if (process.argv[2] === '-v') { D.print(W, 'w4: 빼기 → 오류 → 다시 열기 → 다른 사진'); }
console.log(JSON.stringify({ probe: 'w4', whileB: whileB, afterA: afterA, shownK: v.screen.shown.k }));
