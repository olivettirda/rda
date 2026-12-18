'use strict';
/* F9가(설계 2판): 요청 거절(400)의 오류 글 뒤에 사용자가 값을 고쳐 다시 분석해 끝나도, 1판 규칙은 그 글을 지우라는 명령을 내지
   않았습니다. 서버 모형은 'X' 로 시작하는 설정 값을 400 bad_settings 로 거절합니다.
   쓰는 법: [PROBE_RULES=new|v1] node c8_reject_error_not_cleared.js [-v]   마지막 줄: JSON {clearedLater} */
const path = require('path');
const D = require(path.join(__dirname, 'drive.js'));
const W = D.world();
D.open(W, 'w1', 'A');
D.user(W, 'w1', { t: 'change', change: { settings: { t: 'X1' } } }, '서버가 거절할 값을 넣음(바로 보냄)');
D.drain(W);
const tag = (n) => (n.what || n.c) + '/' + (n.source || '') + (n.clearError !== undefined ? ' clearError=' + n.clearError : '');
const afterReject = W.notes.map(tag);
D.user(W, 'w1', { t: 'change', change: { settings: { t: 'T2' } } }, '값을 고쳐 다시(T2)');
D.drain(W);
const all = W.notes.map(tag);
if (process.argv[2] === '-v') { D.print(W, 'c8: 거절 오류 글 뒤 더 새 요청이 적용됨'); }
const v = D.view(W, 'w1', 'A');
console.log(JSON.stringify({ probe: 'c8', rejected: afterReject.some((s) => s.startsWith('error/analyze-request')),
  clearedLater: all.slice(afterReject.length).some((s) => s.startsWith('clear/') || s.includes('clearError=true')), serverT: v.server.settings.given.t }));
