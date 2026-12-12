'use strict';
/* F3(설계 2판): 두 번 끊김 + 내보내기. 끊김의 '모르는 상태(unsure)'를, 그 불확실함이 생기기 전에 서버가 만든 사진 상태 답이 풀어
   버리면 서버에 내 축척 작업이 기다리는 중인데 내보냅니다(1판 규칙).
   쓰는 법: [PROBE_RULES=new|v1] node z4_unsure_cleared_by_old_info.js [-v]   마지막 줄: JSON {exportedWhilePending} */
const path = require('path');
const D = require(path.join(__dirname, 'drive.js'));
const W = D.world();
D.open(W, 'w1', 'A');
// 재수정 3차: 분석 요청이 가는 동안 친 축척은 그 사진의 줄에 서므로(사진마다 한 줄) 축척을 먼저 치고 모양 단추를 누릅니다(분석 요청은
// 줄에 들지 않아 바로 감). 서버 쪽 차례(물음 1 의 답 → 축척이 닿음)와 보려는 것은 같습니다
D.user(W, 'w1', { t: 'scale', scale: 's2' }, 'dpi Enter(s2)');
D.user(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '모양 단추 K1');
D.lose(W, { kind: 'analyze' }); D.online(W, 'w1');               // 분석 요청이 서버에 닿지 못함 → 연결이 돌아옴 → 사진 상태 물음 1
D.srv(W, { kind: 'info' });                                       // 서버가 물음 1 의 답을 만듦(기다리는 작업 없음)
D.srv(W, { kind: 'scale' });                                      // 그 뒤 축척 요청이 서버에 닿음 → 축척 작업이 기다림
D.lose(W, { kind: 'scale' }); D.online(W, 'w1');                  // 그 답을 잃음 → unsure → 연결이 돌아옴 → 사진 상태 물음 2
D.user(W, 'w1', { t: 'export', payload: { n: 1 } }, '[내보내기]');
D.rcv(W, { kind: 'info' });                                       // 물음 1 의 옛 답이 먼저 옴
const v = D.view(W, 'w1', 'A');
const exported = W.notes.filter((n) => n.c === 'export').length;
D.say(W, '(옛 답을 받은 뒤) running=' + v.screen.running + ' 서버 pending=' + v.server.pending + ' 내보내기 요청 수=' + exported);
if (process.argv[2] === '-v') { D.print(W, 'z4: 두 번 끊김 + 내보내기'); }
console.log(JSON.stringify({ probe: 'z4', exportedWhilePending: exported > 0 && v.server.pending !== null, exported: exported, pending: v.server.pending }));
