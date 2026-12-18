'use strict';
/* F3(설계 2판): 두 번 끊김 + 내보내기. 끊김의 '모르는 상태(unsure)'를, 그 불확실함이 생기기 전에 서버가 만든 사진 상태 답이 풀어
   버리면 서버에 내 축척 작업이 기다리는 중인데 내보냅니다(1판 규칙).
   쓰는 법: [PROBE_RULES=new|v1] node z4_unsure_cleared_by_old_info.js [-v]   마지막 줄: JSON {exportedWhilePending: 기다리는 작업 앞의 내용을 내보냈는가} */
const path = require('path');
const D = require(path.join(__dirname, 'drive.js'));
const W = D.world();
D.open(W, 'w1', 'A');
// 재수정 3차: 분석 요청이 가는 동안 친 축척은 그 사진의 줄에 서므로(사진마다 한 줄) 축척을 먼저 칩니다.
// 재수정 4차: 분석 요청도 그 사진의 줄 뒤에 서므로(앞 축척의 답 전에는 나가지 않음) 첫 끊김(분석 요청을 잃음)을 쓸 수 없습니다.
// 그래서 모양 단추 없이, 축척 요청이 가는 동안 연결이 돌아온 사건으로 사진 상태 물음 1 을 냅니다(규칙은 연결이 돌아오면 보는 사진을
// 늘 묻습니다). 서버 쪽 차례(물음 1 의 답 → 축척이 닿음 → 그 답을 잃음 → 물음 2 → [내보내기] → 물음 1 의 옛 답)와 보려는 것은 같습니다
D.user(W, 'w1', { t: 'scale', scale: 's2' }, 'dpi Enter(s2)');
D.online(W, 'w1');                                                // 연결이 돌아옴 → 사진 상태 물음 1(아직 모르는 것이 없을 때 물음)
D.srv(W, { kind: 'info' });                                       // 서버가 물음 1 의 답을 만듦(기다리는 작업 없음)
D.srv(W, { kind: 'scale' });                                      // 그 뒤 축척 요청이 서버에 닿음 → 축척 작업이 기다림
D.lose(W, { kind: 'scale' }); D.online(W, 'w1');                  // 그 답을 잃음 → unsure → 연결이 돌아옴 → 사진 상태 물음 2
D.user(W, 'w1', { t: 'export', payload: { n: 1 } }, '[내보내기]');
D.rcv(W, { kind: 'info' });                                       // 물음 1 의 옛 답이 먼저 옴
const v = D.view(W, 'w1', 'A');
const sent = W.notes.filter((n) => n.c === 'export');
const exported = sent.length;
D.say(W, '(옛 답을 받은 뒤) running=' + v.screen.running + ' 서버 pending=' + v.server.pending + ' 내보내기 요청 수=' + exported);
// 보려는 것: 서버에 내 축척 작업이 기다리는 동안 누른 [내보내기]가 그 작업 앞의 내용(축척 s2 없음)을 내보내는가.
// [재수정 6차] 새 규칙은 누를 때 바로 예약을 보내고(key 가 있음) 서버가 기다리는 작업에 핀하므로, 예약을 서버에 닿게 하고 작업을 끝내
// 내보낸 내용에 s2 가 들었는지 봅니다. 예약이 없는 옛 규칙(1판)은 예전처럼 요청이 닿을 때의 내용을 내보내므로 기다리는 중에 요청을
// 냈으면 s2 앞의 내용입니다
let early;
if (sent.length && sent[0].key && D.Server.exportReserve) {
  D.srv(W, { who: 'w1', kind: 'export' });
  while (W.S.queue.length) { D.job(W, 'done'); }
  const done = D.exports(W).filter((e) => e.client === 'w1');
  early = !(done.length === 1 && !done[0].error && done[0].items.some((it) => it.startsWith('A:') && it.indexOf('"s2"') >= 0));
  D.say(W, '내보낸 것: ' + JSON.stringify(done.map((e) => e.items || e.error)));
} else {
  early = exported > 0 && v.server.pending !== null;
}
if (process.argv[2] === '-v') { D.print(W, 'z4: 두 번 끊김 + 내보내기'); }
console.log(JSON.stringify({ probe: 'z4', exportedWhilePending: early, exported: exported, pending: v.server.pending }));
