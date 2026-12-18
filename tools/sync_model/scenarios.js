'use strict';
/* 탐색 한도 묶음. per 는 사용자 동작마다의 횟수 한도, maxActs 는 사용자 동작 전체 한도,
   err 는 오류로 끝나는 작업 수, other 는 다른 창의 동작 수, lose 는 연결 끊김 수.
   사진은 둘(A: 분석함, B: 분석 전)이고 화면은 A 를 보고 있는 데서 시작합니다. */
// 옛 규칙 모형(old_rules.js)의 판을 고르는 값입니다. 새 규칙(sync.js)에는 이런 스위치가 없습니다
const OLD = { rck: true, func2a: true, func2b: true };            // 01b85bf
const PRE_RCK = { rck: false, func2a: true, func2b: true };       // ab98a84 (RCK-01 을 고치기 전)
const PRE_FUNC2 = { rck: false, func2a: false, func2b: false };   // 648399c (FUNC2-01 을 고치기 전)
// 아래 셋은 그때의 코드를 읽지 않고 문서(PHASE4_PLAN 23.11·23.12)의 설명대로 흉내 낸 규칙입니다
const PRE_RC2 = Object.assign({ rc2: false }, PRE_FUNC2);         // RC2-01 을 고치기 전(23.11 의 규칙)
const PRE_RC1 = Object.assign({ rc1: false }, PRE_RC2);           // RC-01 을 고치기 전
const PRE_VFUNC = Object.assign({ vfunc: false }, PRE_RC1);       // V-FUNC-01 을 고치기 전

const base = [
  // 알려진 나쁜 순서가 들어 있는 가장 작은 한도들
  { name: 'k1-toggle-scale', maxActs: 2, per: { toggle: 1, scale: 1 } },
  { name: 'k2-toggle-other', maxActs: 1, per: { toggle: 1 }, other: 1 },
  { name: 'k2t-toggle-other-tick', maxActs: 1, per: { toggle: 1 }, other: 1, tick: true },
  { name: 'k3-toggle-scale-error', maxActs: 2, per: { toggle: 1, scale: 1 }, err: 1 },
  { name: 'k4-toggle-scale-away', maxActs: 4, per: { toggle: 1, scale: 1, switch: 2 } },
  { name: 'k5-toggle-toggle', maxActs: 2, per: { toggle: 2 } },
  { name: 'k6-number-scale', maxActs: 2, per: { number: 1, scale: 1 } },
  { name: 'k7-pick-scale', maxActs: 2, per: { pick: 1, scale: 1 } },
  { name: 'k8-toggle-number', maxActs: 2, per: { toggle: 1, number: 1 } },
];

const sweep = [
  // 넓게: 동작 종류를 섞어 2개·3개
  { name: 's1-any2-error', maxActs: 2, per: { toggle: 2, number: 1, pick: 1, scale: 2, analyze: 1, export: 1, switch: 2, undo: 1 }, err: 1 },
  { name: 's2-any3', maxActs: 3, per: { toggle: 2, number: 1, pick: 1, scale: 1, analyze: 1, export: 1, switch: 2 } },
  { name: 's3-any3-error', maxActs: 3, per: { toggle: 2, scale: 1, export: 1, switch: 2 }, err: 1 },
  { name: 's4-other-window', maxActs: 2, per: { toggle: 1, scale: 1, export: 1, switch: 2 }, other: 1, tick: true, checkSync: true },
  { name: 's5-not-analyzed', startAnalyzed: false, maxActs: 3, per: { toggle: 1, number: 1, analyze: 2, scale: 1, export: 1 }, err: 1 },
  { name: 's6-remove-reopen', maxActs: 3, per: { toggle: 1, scale: 1, remove: 1, analyze: 1 } },
  { name: 's7-lost-connection', maxActs: 2, per: { toggle: 2, scale: 1, export: 1 }, lose: 1, err: 1 },
  { name: 's8-away', maxActs: 4, per: { toggle: 1, number: 1, scale: 1, switch: 2 }, err: 1 },
  { name: 's9-other-window-error', maxActs: 2, per: { toggle: 1, scale: 1 }, other: 1, err: 1, tick: true },
];

const out = [];
for (const sc of base) {
  out.push(Object.assign({ group: 'known-new', client: 'new' }, sc));
  out.push(Object.assign({ group: 'known-old', client: 'old', flags: OLD }, sc, { name: sc.name + '@01b85bf' }));
  out.push(Object.assign({ group: 'known-pre-rck', client: 'old', flags: PRE_RCK }, sc, { name: sc.name + '@ab98a84' }));
  out.push(Object.assign({ group: 'known-pre-func2', client: 'old', flags: PRE_FUNC2 }, sc, { name: sc.name + '@648399c' }));
  out.push(Object.assign({ group: 'known-pre-rc2', client: 'old', flags: PRE_RC2 }, sc, { name: sc.name + '@pre-RC2-01' }));
  out.push(Object.assign({ group: 'known-pre-rc1', client: 'old', flags: PRE_RC1 }, sc, { name: sc.name + '@pre-RC-01' }));
  out.push(Object.assign({ group: 'known-pre-vfunc', client: 'old', flags: PRE_VFUNC }, sc, { name: sc.name + '@pre-V-FUNC-01' }));
}
for (const sc of sweep) {
  out.push(Object.assign({ group: 'sweep-new', client: 'new' }, sc));
  out.push(Object.assign({ group: 'sweep-old', client: 'old', flags: OLD }, sc, { name: sc.name + '@01b85bf' }));
}
// 최종안에서 보탠 한도: C-1(받았으나 적용 전에 오류로 버려진 변경이 다음 요청에서 빠지는가), 숫자 칸 비우기, 되돌리기
const final = [
  { name: 'c1-toggle-number-error', maxActs: 2, per: { toggle: 1, number: 1 }, err: 1 },
  { name: 'c1b-toggle2-error', maxActs: 2, per: { toggle: 2 }, err: 1 },
  { name: 'c1c-toggle-number-pick-error2', maxActs: 3, per: { toggle: 2, number: 1, pick: 1 }, err: 2 },
  { name: 'c1d-toggle-number-scale-error2', maxActs: 3, per: { toggle: 1, number: 1, scale: 1 }, err: 2 },
  { name: 'c2-clear', maxActs: 3, per: { toggle: 1, number: 1, clear: 1 }, err: 1 },
  { name: 'c3-undo-error', maxActs: 3, per: { toggle: 1, number: 1, undo: 1 }, err: 1 },
  { name: 'c4-lost-error', maxActs: 2, per: { toggle: 1, number: 1, scale: 1 }, lose: 1, err: 1, tick: true },
  { name: 'c5-export-error', maxActs: 3, per: { toggle: 1, number: 1, export: 1 }, err: 1 },
  { name: 'c6-not-analyzed-error2', startAnalyzed: false, maxActs: 3, per: { toggle: 1, analyze: 2, number: 1 }, err: 2 },
  { name: 'c7a-number-other-error-tick', maxActs: 1, per: { number: 1 }, other: 1, err: 1, tick: true },
  { name: 'c7b-toggle-other2-error-tick', maxActs: 1, per: { toggle: 1 }, other: 2, err: 1, tick: true },
  { name: 'c11-not-analyzed-undo-error', startAnalyzed: false, maxActs: 3, per: { toggle: 1, analyze: 2, undo: 1 }, err: 1 },
  { name: 'c12-toggle2-number-error', maxActs: 3, per: { toggle: 2, number: 1 }, err: 1 },
  { name: 'c10-bad-value-error', maxActs: 3, per: { toggle: 1, bad: 1, number: 1 }, err: 1 },
  { name: 'c8-remove-reopen-tick', maxActs: 3, per: { toggle: 1, number: 1, remove: 1 }, tick: true },
  { name: 'c9-remove-reopen-error', maxActs: 3, per: { toggle: 1, scale: 1, remove: 1 }, err: 1 },
];
for (const sc of final) { out.push(Object.assign({ group: 'final-new', client: 'new' }, sc)); }
// 시간 한도(280초)에 걸린 s8-away 를 나눈 것
const extra = [
  { name: 's8a-away3-error', maxActs: 3, per: { toggle: 1, number: 1, scale: 1, switch: 2 }, err: 1 },
  { name: 's8b-away-number', maxActs: 4, per: { number: 1, scale: 1, switch: 2 } },
  { name: 's8c-away-error', maxActs: 4, per: { toggle: 1, scale: 1, switch: 2 }, err: 1 },
];
for (const sc of extra) { out.push(Object.assign({ group: 'extra-new', client: 'new' }, sc)); }
// [검증자] 넓힌 한도(화면 하나)
const wide = [
  { name: 'w1-any3-error2-lose', maxActs: 3, per: { toggle: 2, number: 1, pick: 1, scale: 1, analyze: 1, export: 1, switch: 2, undo: 1 }, err: 2, lose: 1, tick: true },
  { name: 'w2-other2-undo', maxActs: 2, per: { toggle: 1, number: 1, undo: 1, scale: 1 }, other: 2, err: 1, tick: true },
  { name: 'w3-unanalyzed-wide', startAnalyzed: false, maxActs: 4, per: { toggle: 2, number: 1, analyze: 2, scale: 1, export: 1, undo: 1 }, err: 2 },
  { name: 'w4-remove-wide', maxActs: 4, per: { toggle: 1, number: 1, scale: 1, remove: 1, analyze: 1, switch: 1 }, err: 1, tick: true },
  { name: 'w5-export-wide', maxActs: 4, per: { toggle: 2, number: 1, export: 2, scale: 1 }, err: 1, lose: 1 },
  { name: 'w6-clear-bad-wide', maxActs: 4, per: { toggle: 1, number: 2, clear: 1, bad: 1, pick: 1 }, err: 1 },
  { name: 'w7-other-lose', maxActs: 2, per: { toggle: 1, number: 1, scale: 1, export: 1 }, other: 1, lose: 1, err: 1, tick: true },
];
for (const sc of wide) { out.push(Object.assign({ group: 'wide', client: 'new' }, sc)); }
// [v2] 최종안 깨뜨리기(F1~F13) 뒤에 보탠 한도. otherUndo: 다른 창의 되돌리기, steal: 다른 창이 다른 사진을 읽음,
// changed: 사진 파일이 바뀜, lateOnline: 끊긴 뒤 online 이 따로 옴, listLate: 목록 답이 늦게·뒤바뀌어 옴
const v2 = [
  { name: 'f2-unanalyzed-other-undo', startAnalyzed: false, maxActs: 2, per: { toggle: 1, analyze: 1 }, otherUndo: 1, tick: true },
  { name: 'f2b-other-undo-error', maxActs: 2, per: { toggle: 1, number: 1 }, otherUndo: 1, err: 1, tick: true },
  { name: 'f3-lose-late-export', maxActs: 3, per: { toggle: 1, scale: 1, export: 1 }, lose: 2, lateOnline: true, tick: true },
  { name: 'f3b-other-lose-late', maxActs: 2, per: { toggle: 1, export: 1 }, other: 1, lose: 1, err: 1, lateOnline: true, tick: true },
  { name: 'f5-reread-error', maxActs: 3, per: { toggle: 1, number: 1, reread: 1 }, err: 1, changed: 1, tick: true },
  { name: 'f5b-reread-unanalyzed', startAnalyzed: false, maxActs: 3, per: { toggle: 1, analyze: 1, reread: 1, reselect: 1 }, err: 1 },
  { name: 'f5c-steal', maxActs: 2, per: { toggle: 1, number: 1 }, steal: 1, tick: true },
  { name: 'f13-bad-toggle-number2', maxActs: 4, per: { bad: 1, toggle: 1, number: 2 } },
  { name: 'e1-edit-undo-redo', maxActs: 3, per: { toggle: 1, edit: 1, undo: 1, redo: 1 }, err: 1, tick: true },
  { name: 'v1-undo-other', maxActs: 1, per: { undo: 1, edit: 1 }, other: 1, tick: true },
  { name: 'l1-list-late-other', maxActs: 1, per: { toggle: 1 }, other: 1, otherUndo: 1, tick: true, listLate: true, lists: 1 },
  { name: 'l2-list-late-remove', maxActs: 3, per: { toggle: 1, number: 1, remove: 1 }, tick: true, listLate: true, lists: 1 },
  { name: 'l3-list-late-reopen', maxActs: 2, per: { number: 1, remove: 1 }, tick: true, listLate: true, lists: 1 },
  { name: 'f3q-lose-late-export-notick', maxActs: 3, per: { toggle: 1, scale: 1, export: 1 }, lose: 2, lateOnline: true },
  { name: 'f5d-away-loaded', maxActs: 3, per: { toggle: 1, number: 1, switch: 2 }, loaded: true, tick: true },
  { name: 'f5e-steal-away', maxActs: 3, per: { toggle: 1, switch: 2 }, steal: 1, err: 1, tick: true },
];
for (const sc of v2) { out.push(Object.assign({ group: 'v2', client: 'new' }, sc)); }
// [단계 4] 이번에 메운 구멍(D1~D8)의 순서를 담은 한도. 이 시나리오들은 바꾸지 않은 규칙에서 어김 0 이고, 그 구멍을 되돌린 변종
// (mutants.js 의 D*)을 잡습니다
const dset = [
  // D1: 빼기 전에 보낸 분석이 오류로 끝나고, 다시 연 사진을 읽는 사이 다른 사진을 고름(다시 고를 때까지 오류가 미뤄지면 안 됨)
  { name: 'd1-remove-reopen-switch-error', maxActs: 3, per: { toggle: 1, remove: 1, switch: 2 }, err: 1 },
  // D3: 서버가 받지 않는 값 → 숫자 → 내보내기(옛 요청의 400 이 더 새 요청의 202 앞에 오든 뒤에 오든 끝이 같아야 함)
  { name: 'd3-bad-number-export', maxActs: 3, per: { bad: 1, number: 1, export: 1 } },
  // D4: 숫자를 치고 0.5초 안에 빼기, 빼기가 409(서버가 작업을 쥐고 있음) → 숫자를 다시 기다렸다가 보냄
  { name: 'd4-toggle-number-remove', maxActs: 3, per: { toggle: 1, number: 1, remove: 1 } },
  // D4 의 둘째: 빼기 답이 오기 전에 다른 사진으로 옮김(빼기가 409 면 옮길 때와 같게 그 숫자를 보냄. 단계 8 의 깊은 묶음이 w4 에서 찾음)
  { name: 'd4b-toggle-number-remove-switch', maxActs: 4, per: { toggle: 1, number: 1, remove: 1, switch: 1 }, order: ['toggle', 'number', 'remove', 'switch'] },
  // D5: 빼기 전에 보낸 분석이 다시 연 뒤에 서버에 닿음(409 stale_request 로 조용히)
  { name: 'd5-toggle-remove-reopen', maxActs: 2, per: { toggle: 1, remove: 1 }, err: 1 },
  // D6: 다른 창이 다른 사진을 읽어 서버가 이 사진을 내려놓음(같은 rev 에서 loaded 만 바뀜)
  { name: 'd6-steal-number', maxActs: 2, per: { toggle: 1, number: 1 }, steal: 1, tick: true },
  // D8: 수동 값만 고침 + 작업 보기 404(5초 물음 없음: 404 뒤 다시 받지 않으면 도는 표시가 남음)
  { name: 'd8a-pick-value-poll404', maxActs: 3, per: { pick: 1, value: 1, toggle: 1 }, poll404: 1 },
  // D8: 사진을 옮길 때 서버가 그 사진을 읽지 못함
  { name: 'd8b-switch-broken', maxActs: 3, per: { toggle: 1, switch: 2 }, broken: 1 },
  // D8: 같은 폴더에 축척 적용(다른 사진의 판 번호가 오름) 뒤 그 사진으로 옮김
  { name: 'd8c-folder-switch', maxActs: 3, per: { toggle: 1, folder: 1, switch: 1 }, tick: true },
  // D7: 서버가 받지 않는 값 → 모양 단추 → 숫자(0.5초 기다림) → [수동 값]만 고름(기다리던 숫자를 보내지 않음). 거절 답이 [수동 값]
  // 앞에 오든 뒤에 오든 거절된 요청이 실은 칸(모양 단추)이 같게 되돌아가야 함
  { name: 'd7-bad-toggle-number-pick', maxActs: 4, per: { bad: 1, toggle: 1, number: 1, pick: 1 } },
  // 위와 같은 동작을 차례를 정해 둔 것(변종을 빨리 잡음). a: 미뤄 둔 거절을 [수동 값]이 풀 때 되돌림. b: 되돌린 값이 서버가 이미
  // 적용한 번호의 것이면 보낼 설정으로 두지 않음
  { name: 'd7a-bad-toggle-number-pick', maxActs: 4, per: { bad: 1, toggle: 1, number: 1, pick: 1 }, order: ['bad', 'toggle', 'number', 'pick'] },
  { name: 'd7b-number-toggle-bad-pick', maxActs: 4, per: { bad: 1, toggle: 1, number: 1, pick: 1 }, order: ['number', 'toggle', 'bad', 'pick'] },
];
for (const sc of dset) { out.push(Object.assign({ group: 'd-new', client: 'new' }, sc)); }
// [재수정 1차] 독립 검증이 찾은 순서를 담은 작은 한도(빠른 묶음에 넣어 늘 돎).
// SUITE-01/02: 편집·되돌리기와 분석을 부르는 변경과 내보내기를 함께 가진 3동작(483~974 상태). 깊은 묶음의 w1·w3 는 150만 상태
// 한도 안에서 이 순서에 닿지 못했습니다
const refix = [
  { name: 'r1-undo-toggle-export', maxActs: 3, per: { undo: 1, toggle: 1, export: 1 } },
  { name: 'r2-edit-toggle-export', maxActs: 3, per: { edit: 1, toggle: 1, export: 1 } },
  { name: 'r3-undo-analyze-export-unanalyzed', startAnalyzed: false, maxActs: 3, per: { undo: 1, analyze: 1, export: 1 } },
];
// func-1: D4 의 셋째 순서. 빼기 답 전에 B 로 갔다가 A 로 돌아와 A 를 아직 읽는 중에 빼기 409 가 닿음(차례를 정해 둠. 탐색이 넓어
// 깊은 묶음에서 돌고, 그 순서는 이름 붙은 순서 R_ORDERS 가 늘 밟음)
refix.push({ name: 'd4c-toggle-number-remove-switch-back', maxActs: 5, per: { toggle: 1, number: 1, remove: 1, switch: 2 },
  order: ['toggle', 'number', 'remove', 'switch', 'switch'] });
// func-5: 사진 B 를 고른 뒤 그 읽기 답(또는 요청)을 끊김에 잃음. loseLoad 는 이 시나리오에서만 읽기 요청도 끊을 수 있게 하고 I3n 을 봅니다
refix.push({ name: 'r5-switch-lose-load', maxActs: 2, per: { toggle: 1, switch: 2 }, lose: 1, loseLoad: true });
refix.push({ name: 'r5b-switch-lose-load-late', maxActs: 1, per: { switch: 1 }, lose: 1, loseLoad: true, lateOnline: true, tick: true });
// func-6: 맞지 않는 값의 거절이 사진을 떠나기 전·떠난 동안·돌아온 뒤에 닿음(I5a, I2 의 면제)
refix.push({ name: 'r6-bad-switch-back', maxActs: 3, per: { bad: 1, switch: 2 } });
refix.push({ name: 'r6b-bad-number-switch-back', maxActs: 4, per: { bad: 1, number: 1, switch: 2 } });
// func-7: 내 분석 오류·요청 거절을 화면이 알기 전·안 뒤에 [내보내기]를 누름(두 번까지). I6e·I6
refix.push({ name: 'r7-error-export-twice', maxActs: 3, per: { toggle: 1, export: 2 }, err: 1 });
refix.push({ name: 'r7b-bad-export-twice', maxActs: 3, per: { bad: 1, export: 2 } });
refix.push({ name: 'r7c-error-switch-export', maxActs: 4, per: { toggle: 1, switch: 2, export: 1 }, err: 1 });
// func-3: 앞 요청(축척·분석·되돌리기)의 답이 닿기 전에 누른 둘째 명령(축척·되돌리기·다시 하기)을 버리지 않고 줄에 둠. I3q·CF
refix.push({ name: 'q3a-scale-twice', maxActs: 2, per: { scale: 2 } });
refix.push({ name: 'q3b-toggle-undo-redo', maxActs: 3, per: { toggle: 1, undo: 1, redo: 1 } });
refix.push({ name: 'q3c-scale-undo-redo-export', maxActs: 4, per: { scale: 1, undo: 1, redo: 1, export: 1 } });
// func-3 뒤따름: 줄에 둔 명령을 둔 채 다른 사진으로 옮김(앞 작업의 끝이 옮기기 앞에 닿든 뒤에 닿든 그 사진에 보냄). I3q(줄에서 말없이 버림)
refix.push({ name: 'q3d-toggle-undo-switch', maxActs: 3, per: { toggle: 1, undo: 1, switch: 1 } });
refix.push({ name: 'q3e-scale-twice-switch', maxActs: 3, per: { scale: 2, switch: 1 } });
// [재수정 2차] recheck1 이 찾은 순서. R1-06: 첫 물체 빼기의 답 전에 누른 둘째 빼기(I3q·I3k), 그 사이 분석이 바뀜(줄의 빼기를 알림과 함께
// 버림). R1-02: A 에 되돌리기를 줄에 둔 채 B 로 옮겨 [내보내기](I6u). R1-04 는 q3a(앞 축척 작업 끝의 사진 상태 전에 친 둘째 축척, I3k)
refix.push({ name: 'q4a-edit-twice', maxActs: 2, per: { edit: 2 } });
refix.push({ name: 'q4b-edit-twice-toggle', maxActs: 3, per: { edit: 2, toggle: 1 } });
refix.push({ name: 'q4c-toggle-undo-switch-export', maxActs: 4, per: { toggle: 1, undo: 1, switch: 1, export: 1 } });
// q4d: q4c 에 작업 오류 하나(A 의 분석이 오류로 끝남). 다른 사진(A)의 줄을 기다리는 내보내기가 A 의 오류로 그만두면, A 가 조용해진 뒤 B 에서
// 누른 [내보내기](내보냄)와 끝이 달라짐(재수정 2차 R1-02 를 고치며 함께 봄)
refix.push({ name: 'q4d-toggle-undo-switch-export-error', maxActs: 4, per: { toggle: 1, undo: 1, switch: 1, export: 1 }, err: 1 });
for (const sc of refix) { out.push(Object.assign({ group: 'refix-new', client: 'new' }, sc)); }
// [재수정 3차] 짝 생성기(pairs.js)가 고치기 전 규칙(163a0ad)에서 찾은 순서. 짝 시험의 시나리오와 같은 한도(이름만 다름. 시작이 '분석 중'인
// 짝은 앞에 설정 바꾸기 하나)이고, 고친 줄을 되돌린 변종(mutants.js 의 R3-…)이 이 한도에서 잡힙니다. 빠른 묶음에 넣어 늘 돕니다
const refix3 = [
  { name: 't1-edit-scale', maxActs: 2, per: { edit: 1, scale: 1 }, order: ['edit', 'scale'] },                                  // R2-01(Delete 뒤 dpi)
  { name: 't1b-toggle-undo-scale', maxActs: 3, per: { toggle: 1, undo: 1, scale: 1 }, order: ['toggle', 'undo', 'scale'] },     // R2-01(Ctrl+Z 뒤 dpi)
  { name: 't2-toggle-export-remove', maxActs: 3, per: { toggle: 1, export: 1, remove: 1 }, order: ['toggle', 'export', 'remove'] }, // R2-02
  { name: 't2b-toggle-export-switch-remove', maxActs: 4, per: { toggle: 1, export: 1, switch: 1, remove: 1 },
    order: ['toggle', 'export', 'switch', 'remove'], removeAny: true },                                                           // R2-02(B 를 보며 A 빼기)
  { name: 't2c-toggle-remove-export', maxActs: 3, per: { toggle: 1, remove: 1, export: 1 }, order: ['toggle', 'remove', 'export'] }, // R2-02(누르기 전 빼기)
  { name: 't2d-switch-analyze-export-remove', maxActs: 4, per: { switch: 1, analyze: 1, export: 1, remove: 1 },
    order: ['switch', 'analyze', 'export', 'remove'], removeAny: true },                                                          // R2-02(B 를 기다리는 내보내기, A 빼기)
  { name: 't3-edit-undo', maxActs: 2, per: { edit: 1, undo: 1 }, order: ['edit', 'undo'] },                                     // R2-03
  { name: 't4-scale-switch-undo', maxActs: 3, per: { scale: 1, switch: 1, undo: 1 }, order: ['scale', 'switch', 'undo'] },     // R2-04
  { name: 't4b-undo-alone', maxActs: 1, per: { undo: 1 } },                                                                     // R2-04(되돌릴 것 없음)
  { name: 't5-scale-export', maxActs: 2, per: { scale: 1, export: 1 }, order: ['scale', 'export'] },                            // R2-05
  { name: 't6-toggle-edit', maxActs: 2, per: { toggle: 1, edit: 1 }, order: ['toggle', 'edit'] },                               // R3-01
  { name: 't7-toggle-pick-switch-export', maxActs: 4, per: { toggle: 1, pick: 1, switch: 1, export: 1 },
    order: ['toggle', 'pick', 'switch', 'export'] },                                                                              // R3-02
  { name: 't8-toggle-export-switch-export', maxActs: 4, per: { toggle: 1, export: 2, switch: 1 },
    order: ['toggle', 'export', 'switch', 'export'] },                                                                            // R3-03
];
for (const sc of refix3) { out.push(Object.assign({ group: 'refix3-new', client: 'new' }, sc)); }
// 재수정 3차: 빼기는 이제 그 사진의 분석·줄이 끝나기를 기다리므로(사진마다 한 줄), 이 화면의 요청만으로는 빼기가 409(busy)를 받지
// 않습니다. D4·func-1(빼기 409 뒤 그만둔 숫자를 다시 기다리거나 보냄)의 갈래는 이 화면이 모르는 다른 창의 작업이 서버에서 기다릴 때만
// 닿으므로, 다른 창의 축척 바꿈(5초 물음 포함)과 함께 둡니다
const d4other = [
  { name: 'd4x-number-remove-other', maxActs: 2, per: { number: 1, remove: 1 }, order: ['number', 'remove'], other: 1, tick: true },
  { name: 'd4y-number-remove-switch-other', maxActs: 3, per: { number: 1, remove: 1, switch: 1 }, order: ['number', 'remove', 'switch'], other: 1, tick: true },
  { name: 'd4z-number-remove-switch-back-other', maxActs: 4, per: { number: 1, remove: 1, switch: 2 }, order: ['number', 'remove', 'switch', 'switch'],
    other: 1, tick: true },
];
// SUITE-01(편집·되돌리기의 409 갈래도 settle): 편집이 409(busy)를 받는 것도 이 화면이 모르는 다른 창의 작업이 기다릴 때뿐입니다
d4other.push({ name: 'r1x-edit-export-other', maxActs: 2, per: { edit: 1, export: 1 }, order: ['edit', 'export'], other: 1, tick: true });
for (const sc of d4other) { out.push(Object.assign({ group: 'refix3-new', client: 'new' }, sc)); }
// [재수정 4차] 재확인 3차가 브라우저에서 찾은 꼴(R3-01~R3-06)을 이름 붙은 차례로 둡니다. 탐색기는 내보내기를 POST·서버 도착·답으로
// 나누고, 요청이 서버에 닿는 차례를 누른 차례와 견줍니다(I9e·I9s·I3f·I4r)
const refix4 = [
  { name: 'u1-edit-export-edit', maxActs: 3, per: { edit: 2, export: 1 }, order: ['edit', 'export', 'edit'] },                  // R3-01(X1)
  { name: 'u2-toggle-export-toggle', maxActs: 3, per: { toggle: 2, export: 1 }, order: ['toggle', 'export', 'toggle'] },        // R3-02(X2, Enter)
  { name: 'u2b-toggle-export-number', maxActs: 3, per: { toggle: 1, number: 1, export: 1 }, order: ['toggle', 'export', 'number'] }, // R3-02(0.5초)
  { name: 'u3-toggle-number-remove', maxActs: 3, per: { toggle: 1, number: 1, remove: 1 }, order: ['toggle', 'number', 'remove'] }, // R3-04(X3)
  { name: 'u4-edit-number-undo', maxActs: 3, per: { edit: 1, number: 1, undo: 1 }, order: ['edit', 'number', 'undo'] },         // R3-03(X15)
  { name: 'u5-edit-undo-toggle', maxActs: 3, per: { edit: 1, undo: 1, toggle: 1 }, order: ['edit', 'undo', 'toggle'] },         // R3-03(X16)
  { name: 'u6-edit-undo-other', maxActs: 2, per: { edit: 1, undo: 1 }, order: ['edit', 'undo'], other: 1, tick: true },                    // R3-06(X9b)
  { name: 'u7-toggle-export-remove-b', maxActs: 4, per: { toggle: 1, export: 1, switch: 1, remove: 1 },
    order: ['toggle', 'export', 'switch', 'remove'], removeAny: true },                                                           // R3-05·R2-02
  { name: 'u8-edit-export-undo', maxActs: 3, per: { edit: 1, export: 1, undo: 1 }, order: ['edit', 'export', 'undo'] },         // R3-01(되돌리기)
  // 넓힌 짝 시험이 고친 규칙에서 찾은 꼴. u9: A 에 축척(내가 건 분석이 돎) → B 로 옮김 → Ctrl+S. 내보내기가 나가는 걸음에 서버에 닿아야
  // 합류(CF)가 '기다려 새 결과를 냄'과 '바로 냄' 길을 견줌(exportFlight 아님). u10: 물체 빼기의 답을 기다리는 동안 [분석](줄에 섬)과 숫자 칸
  // (0.5초): 줄에 선 분석은 누를 때의 칸만 실음(ACC 는 줄에 설 때의 화면과 견줌)
  { name: 'u9-scale-switch-export', maxActs: 3, per: { scale: 1, switch: 1, export: 1 }, order: ['scale', 'switch', 'export'], exportFlight: false },
  { name: 'u10-edit-analyze-number', maxActs: 3, per: { edit: 1, analyze: 1, number: 1 }, order: ['edit', 'analyze', 'number'] },
  // [재수정 4차] 다른 창이 건 분석이 도는 사진에서 [수동 값]만 고르고 다른 사진으로 가 Ctrl+S: 내 분석이 아니라 기다리지 않으므로
  // 보내지 않은 칸(R3-02 의 fresh)을 세어 막아야 다른 창 작업 끝이 닿은 차례와 상관없이 같음(t7 은 이제 내 분석을 기다려 이 갈래를 못 봄)
  { name: 'u11-other-pick-switch-export', maxActs: 3, per: { pick: 1, switch: 1, export: 1 }, order: ['pick', 'switch', 'export'],
    other: 1, tick: true, exportFlight: false },
];
// exportFlight: 내보내기 요청이 가는 동안(서버에 닿기 전·답을 받기 전)의 차례도 봄(explore.js FLIGHT). 다른 시나리오는 예전처럼 내보내기가
// 나가는 걸음에 서버에 닿고 답합니다(합류 CF 가 내보내기가 나간 길과 그만둔 길을 견줌)
for (const sc of refix4) { out.push(Object.assign({ group: 'refix4-new', client: 'new', exportFlight: true }, sc)); }

// [재수정 5차] 재확인 4차가 브라우저에서 찾은 꼴(Y2·Y3b·Y4·Y9·Y10·Y14, X9a·X9b 의 o2)과 넓힌 짝 생성기의 꼴을 이름 붙은 차례로 둡니다.
// 내보내기는 POST·서버 도착·답 세 걸음(exportFlight). 잠금 동안 누른 것은 이름에 ' (잠김)' 이 붙고 I-lock 이 봅니다
const refix5 = [
  // n1: 내보내기가 나가는 걸음에 서버에 닿아야(exportFlight 아님) 합류가 '앞 내보내기가 누름 앞에 나간 길'과 '뒤에 나간 길'을 견줌
  { name: 'n1-toggle-export-export', maxActs: 3, per: { toggle: 1, export: 2 }, order: ['toggle', 'export', 'export'], exportFlight: false }, // R4-04(Y9)
  { name: 'n1b-toggle-export-export-flight', maxActs: 3, per: { toggle: 1, export: 2 }, order: ['toggle', 'export', 'export'] },  // R4-04(Y9, 가는 동안)
  { name: 'n2-export-bad-switch-switch', maxActs: 4, per: { export: 1, bad: 1, switch: 2 }, order: ['export', 'bad', 'switch', 'switch'] }, // R4-02(Y2)
  { name: 'n2b-edit-bad-switch-switch', maxActs: 4, per: { edit: 1, bad: 1, switch: 2 }, order: ['edit', 'bad', 'switch', 'switch'],
    exportFlight: false },                                                                                                          // R4-02(줄 갈래)
  { name: 'n3-edit-export-edit-lose', maxActs: 3, per: { edit: 2, export: 1 }, order: ['edit', 'export', 'edit'], lose: 1, loseAll: true,
    lateOnline: true },                                                                                                             // R4-01(Y3b)
  { name: 'n4-edit-export-undo-other', maxActs: 3, per: { edit: 1, export: 1, undo: 1 }, order: ['edit', 'export', 'undo'], other: 1, tick: true }, // R4-03(Y4)
  { name: 'n5-toggle-undo-other', maxActs: 2, per: { toggle: 1, undo: 1 }, order: ['toggle', 'undo'], other: 1, tick: true,
    exportFlight: false },                                                                                                          // R4-05(Y10)
  { name: 'n6-export-toggle-otherremove', maxActs: 2, per: { export: 1, toggle: 1 }, order: ['export', 'toggle'], otherRemove: 1, tick: true }, // R4-06(Y14)
  { name: 'n6b-toggle-analyze-otherremove', maxActs: 2, per: { toggle: 1, analyze: 1 }, order: ['toggle', 'analyze'], otherRemove: 1, tick: true,
    exportFlight: false },                                                                                                          // R4-06(분석 404)
  { name: 'n7-edit-scale-other', maxActs: 2, per: { edit: 1, scale: 1 }, order: ['edit', 'scale'], other: 1, tick: true, exportFlight: false }, // R4-05(X9a)
  { name: 'n8-edit-undo-other-lose', maxActs: 2, per: { edit: 1, undo: 1 }, order: ['edit', 'undo'], other: 1, tick: true, lose: 1, loseAll: true,
    exportFlight: false },                                                                                                          // R3-06(X9b)+끊김
];
for (const sc of refix5) { out.push(Object.assign({ group: 'refix5-new', client: 'new', exportFlight: true }, sc)); }

// [재수정 6차] 재확인 5차의 꼴(Z1·Z3·Z22·Z4)을 이름 붙은 차례로 둡니다. 내보내기는 예약 요청·서버 도착(누른 때)·답·작업 끝 네 걸음이고
// (고치기 전 모형으로 돌릴 때도 세 걸음: exportFlight), 이 화면의 바꾸는 요청은 보낸 차례대로 서버에 닿습니다(서버 Sequencer).
// 고치기 전(8323582) 규칙·서버 모형으로 돌리면 z1·z1b 는 잠금이 답 차례에 따라 받거나 거절해 CF, z3 는 모르는 창의 첫 줄 명령이
// 다른 창의 변경 위에서 받아들여져 I3u, z22·z4 는 [같은 폴더에 적용]이 판 번호로 판정돼 CF 입니다
const refix6 = [
  { name: 'z1-export-edit', maxActs: 2, per: { export: 1, edit: 1 }, order: ['export', 'edit'] },                         // R5-01(Z1)
  { name: 'z1b-export-toggle', maxActs: 2, per: { export: 1, toggle: 1 }, order: ['export', 'toggle'] },                 // R5-01(Z2 꼴)
  { name: 'z1c-toggle-export-undo', maxActs: 3, per: { toggle: 1, export: 1, undo: 1 }, order: ['toggle', 'export', 'undo'] },   // R5-01(Y3 꼴)
  { name: 'z3-other-edit', maxActs: 1, per: { edit: 1 }, order: ['edit'], other: 1, tick: true, resume: true },                          // R5-02(Z3)
  { name: 'z22-other-folder', maxActs: 1, per: {}, folder: 1, order: ['folder'], other: 1, tick: true },                 // R5-03(Z22)
  { name: 'z4-edit-folder', maxActs: 2, per: { edit: 1 }, folder: 1, order: ['edit', 'folder'] },                         // R5-03(Z4)
  // 누를 때 줄을 기다린 사진의 cap 이 끊김(서버에 닿지 못함·답을 잃음): 한 번 다시 보내 예약이 끝나야 함
  { name: 'z5-edit-edit-export-lose', maxActs: 3, per: { edit: 2, export: 1 }, order: ['edit', 'edit', 'export'], lose: 1, loseAll: true },
  // 축척 답 앞에 누름(그 사진은 cap 을 기다림) → 예약 뒤 다른 창이 그 사진의 물체를 뺌·사진을 뺌: 축척 답 뒤에 누른 길(예약 때 바로 뜸)과
  // 내보낸 내용이 같아야 함(짝 시험 t3-scale-export+other1·+otherRemove1 이 찾음. 고침: 서버의 _settle_caps)
  { name: 'z6-scale-export-other', maxActs: 2, per: { scale: 1, export: 1 }, order: ['scale', 'export'], other: 1, tick: true, removeAny: true },
  { name: 'z6b-scale-export-otherremove', maxActs: 2, per: { scale: 1, export: 1 }, order: ['scale', 'export'], otherRemove: 1, tick: true,
    removeAny: true },
];
for (const sc of refix6) { out.push(Object.assign({ group: 'refix6-new', client: 'new', exportFlight: true }, sc)); }

/* [재수정 7차] 재확인 6차가 찾은 꼴(W8·W1·W1b·W12·W5). 사진 A·B 를 바꿔 둔 꼴입니다(탐색기의 '목록에서 빼기'는 A 만 빼고, 다른 창은 A 를
   바꿈). prompt: 곧바로 닿음 판(보낸 요청은 그 걸음에 서버에 닿음. 합류 검사가 서버 차례가 아니라 사용자 동작·다른 창·작업 끝의 차례로 견줌)
   - r7-w8: A 의 편집(답 붙잡음) → B 로 → 목록에서 A 빼기 → Ctrl+S. 고치기 전: 빼기가 A 의 줄에 서고 예약이 A 를 hold, 빼기가 서버에 닿을 때
     _settle_caps 가 빼기 직전 내용으로 A 를 넣어 내보냄(답이 먼저 닿은 차례에서는 A 를 내보내지 않음. R6-01)
   - r7-w1 / r7-w1b: A 에 편집 둘(둘째는 줄) → B 로 → (Ctrl+S) → B 의 [같은 폴더에 적용]. 고치기 전: 폴더 적용이 A 의 줄보다 먼저 서버에 닿아
     A 의 둘째 편집이 낡음(edit-stale)·A 가 낡아 내보내지 않음(R6-02·R6-03 W1b)
   - r7-w12: A 의 편집(답 붙잡음) → A 축척(줄) → Ctrl+S, 다른 창이 A 를 바꿈(w12b 는 Ctrl+S 없이. 보이는 끝 상태에 서버 축척을 넣어 봄). 고치기 전: 줄에 선 축척이 뒤에 누른 다른 창의 바꿈 뒤에
     닿아 409 other_changed(R6-03 W12)
   - r7-w5: 편집 둘 → Ctrl+S, 끊김 둘(cap 과 그 다시 보냄을 둘 다 잃음). 고치기 전: 예약이 끝나지 않음(I6w. R6-04) */
const refix7 = [
  { name: 'r7-w8-edit-switch-remove-export', maxActs: 4, per: { edit: 1, switch: 1, remove: 1, export: 1 },
    order: ['edit', 'switch', 'remove', 'export'], removeAny: true, prompt: true },
  { name: 'r7-w1-edit-edit-switch-export-folder', maxActs: 5, per: { edit: 2, switch: 1, export: 1, folder: 1 },
    order: ['edit', 'edit', 'switch', 'export', 'folder'], bAnalyzed: true, bScale: 'sB', prompt: true },
  { name: 'r7-w1b-edit-edit-switch-folder', maxActs: 4, per: { edit: 2, switch: 1, folder: 1 },
    order: ['edit', 'edit', 'switch', 'folder'], bAnalyzed: true, bScale: 'sB', prompt: true },
  { name: 'r7-w12-edit-scale-export-other', maxActs: 3, per: { edit: 1, scale: 1, export: 1 },
    order: ['edit', 'scale', 'export'], other: 1, tick: true, prompt: true },
  { name: 'r7-w12b-edit-scale-other', maxActs: 2, per: { edit: 1, scale: 1 }, order: ['edit', 'scale'], other: 1, tick: true, prompt: true },
  { name: 'r7-w5-edit-edit-export-lose2', maxActs: 3, per: { edit: 2, export: 1 }, order: ['edit', 'edit', 'export'], lose: 2, loseAll: true },
  // r7-w5b: 축척(답 붙잡음) → Ctrl+S, 끊김 둘. 고치기 전: 답을 기다리는 축척이 있는 사진도 예약이 cap 을 기다려(hold) 그 cap 과 다시 보냄을
  // 잃으면 예약이 끝나지 않음(I6w. R6-04 의 축척 갈래)
  { name: 'r7-w5b-scale-export-lose2', maxActs: 2, per: { scale: 1, export: 1 }, order: ['scale', 'export'], lose: 2, loseAll: true },
  // [재수정 7차] 넓힌 짝 시험(+prompt)이 찾은 꼴(PLAN 24.8 의 67). 화면은 받지 않은 변경(ov)을 요청마다 다시 싣는데, 앞 요청의 적용을 받기
  // 전에 보낸 요청이 옛 값(K1)을 다시 실어 서버가 그 사이의 되돌리기·작업 오류·다른 창의 바꿈을 덮었습니다(답이 닿은 차례에 따라 끝이 다름)
  // - r7-c1: K1(분석 중) → 되돌리기 → 숫자(T). 고치기 전: T 의 요청이 옛 K1 을 실어 되돌린 K1 을 다시 얹음(CF)
  // - r7-c2: K1(분석 중) → 숫자, 작업 오류. 고치기 전: 오류를 받기 전에 보낸 요청이 K1 을 다시 얹어 오류 글이 덮임(받은 뒤면 K1 을 되돌리고 글)
  // - r7-c3: K1(분석 중) → [분석], 다른 창이 A 를 바꿈. 고치기 전: [분석]의 요청이 옛 K1 을 실어 다른 창의 뒤 바꿈을 덮음
  // - r7-c4: 분석 전 사진에서 K1 → [분석] 두 번, 작업 오류: 버려진 K1 을 다음 [분석]이 다시 실어 얹음(sync_retry. 오류를 받기 전이든 뒤든)
  { name: 'r7-c1-toggle-undo-number', maxActs: 3, per: { toggle: 1, undo: 1, number: 1 }, order: ['toggle', 'undo', 'number'],
    removeAny: true, prompt: true },
  { name: 'r7-c2-toggle-number-err', maxActs: 2, per: { toggle: 1, number: 1 }, order: ['toggle', 'number'], removeAny: true, err: 1,
    prompt: true },
  { name: 'r7-c3-toggle-analyze-other', maxActs: 2, per: { toggle: 1, analyze: 1 }, order: ['toggle', 'analyze'], other: 1, tick: true,
    prompt: true },
  { name: 'r7-c4-unanalyzed-toggle-analyze-err', startAnalyzed: false, maxActs: 3, per: { toggle: 1, analyze: 2 },
    order: ['toggle', 'analyze', 'analyze'], err: 1, prompt: true },
  // [재수정 7차] 고치는 중 찾은 것(c12-toggle2-number-error 의 합류 어김): 화면이 앞 작업의 끝남을 못 보고 오류와 그 뒤 끝남을 한 장에서
  // 받으면, 앞 작업이 적용한 칸(T1)까지 그 오류로 버려진 것으로 쳐 오류 글이 남았음(sync.fails 의 low 로 고침. 곧바로 닿음 판이 더 작음)
  { name: 'r7-c5-number-toggle2-err', maxActs: 3, per: { number: 1, toggle: 2 }, order: ['number', 'toggle', 'toggle'], err: 1, prompt: true },
  // [재수정 7차] 변종 noCover(작업 오류로 버려진 변경을 더 새 요청이 실어 갔는지 보지 않음)가 걸리는 좁은 꼴: K1(작업 오류) → K2 → 숫자.
  // 서버가 다시 실린 옛 값을 얹지 않게 된 뒤로(24.8 의 67) 이 변종은 받아들인 설정(ACC)·되돌림(I2n)으로는 걸리지 않고, 오류를 받기 전에 다시
  // 고른 길과 받은 뒤에 다시 고른 길의 끝에 남는 오류 글이 다른 것(CF)으로만 걸립니다. 넓은 c12-toggle2-number-error 는 끝까지 도는 데 약 71초
  // (상태 285,026)가 걸려 20초 한도의 변종 시험에 쓸 수 없으므로 누른 차례를 정한 이 꼴을 둡니다(c12 는 깊은 묶음에 그대로 있음)
  { name: 'r7-c6-toggle2-number-err', maxActs: 3, per: { toggle: 2, number: 1 }, order: ['toggle', 'toggle', 'number'], err: 1, prompt: true },
  // [재수정 7차] K1(분석 중) → K2(그 요청을 끊김으로 잃음), 작업 오류. 답을 잃은 요청이 다시 고른 값을 실었고 되돌림이 옛 값 K1 을 되살린 뒤
  // 오류가 닿으면 그 요청이 덮은 것으로 두었다가 사진 상태로 받지 않았음을 알 때 거둡니다(covers 의 carried·recheckCover). 변종 D7-noAgain 의 자리
  { name: 'r7-c7-toggle2-lose-err', maxActs: 2, per: { toggle: 2 }, order: ['toggle', 'toggle'], lose: 1, err: 1, tick: true },
];
for (const sc of refix7) { out.push(Object.assign({ group: 'refix7-new', client: 'new', exportFlight: !sc.prompt }, sc)); }

/* 상설 시험(tests/unit/test_app_sync_orders.py)이 돌리는 묶음. PLAN 10장 */
const QUICK = ['k1-toggle-scale', 'k2t-toggle-other-tick', 'k3-toggle-scale-error', 'k5-toggle-toggle', 'k6-number-scale', 'k7-pick-scale',
  'k8-toggle-number', 'c1-toggle-number-error', 'c1b-toggle2-error', 'c2-clear', 'c3-undo-error', 'c5-export-error', 'c7a-number-other-error-tick',
  'c10-bad-value-error', 's1-any2-error', 's7-lost-connection', 'f2-unanalyzed-other-undo', 'f2b-other-undo-error', 'e1-edit-undo-redo',
  'v1-undo-other', 'l3-list-late-reopen', 'r1-undo-toggle-export', 'r2-edit-toggle-export', 'r3-undo-analyze-export-unanalyzed', 'r5-switch-lose-load', 'r5b-switch-lose-load-late',
  'r6-bad-switch-back', 'r7-error-export-twice', 'r7b-bad-export-twice', 'q3a-scale-twice', 'q3b-toggle-undo-redo',
  'q3c-scale-undo-redo-export', 'q3d-toggle-undo-switch', 'q3e-scale-twice-switch', 'q4a-edit-twice', 'q4b-edit-twice-toggle',
  'q4c-toggle-undo-switch-export', 'q4d-toggle-undo-switch-export-error',
  't1-edit-scale', 't1b-toggle-undo-scale', 't2-toggle-export-remove', 't2b-toggle-export-switch-remove', 't2c-toggle-remove-export',
  't2d-switch-analyze-export-remove', 't3-edit-undo', 't4-scale-switch-undo', 't4b-undo-alone', 't5-scale-export', 't6-toggle-edit', 't7-toggle-pick-switch-export',
  't8-toggle-export-switch-export',
  'u1-edit-export-edit', 'u2-toggle-export-toggle', 'u2b-toggle-export-number', 'u3-toggle-number-remove', 'u4-edit-number-undo',
  'u5-edit-undo-toggle', 'u6-edit-undo-other', 'u7-toggle-export-remove-b', 'u8-edit-export-undo', 'u9-scale-switch-export',
  'u10-edit-analyze-number', 'u11-other-pick-switch-export',
  // [재수정 5차] 재확인 4차가 찾은 꼴(Y2·Y3b·Y4·Y9·Y10·Y14·X9a·X9b)
  'n1-toggle-export-export', 'n1b-toggle-export-export-flight', 'n2-export-bad-switch-switch', 'n2b-edit-bad-switch-switch',
  'n3-edit-export-edit-lose', 'n4-edit-export-undo-other', 'n5-toggle-undo-other', 'n6-export-toggle-otherremove',
  'n6b-toggle-analyze-otherremove', 'n7-edit-scale-other', 'n8-edit-undo-other-lose',
  // [재수정 6차] 재확인 5차가 찾은 꼴(Z1·Z3·Z22·Z4)
  'z1-export-edit', 'z1b-export-toggle', 'z1c-toggle-export-undo', 'z3-other-edit', 'z22-other-folder', 'z4-edit-folder',
  'z5-edit-edit-export-lose', 'z6-scale-export-other', 'z6b-scale-export-otherremove',
  // [재수정 7차] 재확인 6차가 찾은 꼴(W8·W1·W1b·W12·W5)과 W5 의 축척 갈래
  'r7-w8-edit-switch-remove-export', 'r7-w1-edit-edit-switch-export-folder', 'r7-w1b-edit-edit-switch-folder', 'r7-w12-edit-scale-export-other',
  'r7-w12b-edit-scale-other', 'r7-w5-edit-edit-export-lose2', 'r7-w5b-scale-export-lose2',
  'r7-c1-toggle-undo-number', 'r7-c2-toggle-number-err', 'r7-c3-toggle-analyze-other', 'r7-c4-unanalyzed-toggle-analyze-err',
  'r7-c5-number-toggle2-err', 'r7-c6-toggle2-number-err', 'r7-c7-toggle2-lose-err'];
const QUICK2 = ['m3-noHint-ok', 'x9-lost-twice', 'y6-clear-error', 'y7-undo-then-change'];
// 5초 물음이 없으면 다른 창의 변경을 모르는 것이 정상인 한도(어김이 나와야 함. PLAN 18.3 첫 줄)
// [재수정 5차] k2 는 CF 도 나옵니다. 사진 정보 물음이 서버에 닿는 걸음을 자유로운 걸음으로 바꾸어(explore.js 의 FREE), 그 물음이 다른 창의
// 변경 앞에 닿은 길과 뒤에 닿은 길을 합류 검사가 견주게 되었고, 5초 물음이 없으면 앞에 닿은 길의 화면은 끝까지 그 변경을 모르기 때문입니다
// (I3o 와 같은 한계. 고치기 전 규칙 2f0dad0 으로 돌려도 같은 CF·I3o 가 나옴)
const MUST_VIOLATE = { 'k2-toggle-other': ['CF', 'I3o'] };
// 깊은 묶음: 빠른 묶음에 없는 화면 하나 시나리오 전부(D 시나리오 포함), 화면 둘 x·y·z
const DEEP = out.filter((s) => s.client === 'new' && QUICK.indexOf(s.name) < 0 && !MUST_VIOLATE[s.name]).map((s) => s.name);
const DEEP2 = ['x1-redo-after-error', 'x2-undo-redo-error', 'x3-two-windows-unanalyzed', 'x4-two-windows-toggle', 'x5-two-windows-mixed',
  'x6-two-windows-export', 'x8-two-windows-undo', 'x10-pick-number-scale', 'y1-c1-two-errors', 'y2-f5-error', 'y3-two-windows-remove',
  'y4-two-windows-two-errors', 'y5-two-windows-scale-error', 'y8-two-windows-f5', 'z1-2w-unanalyzed-undo', 'z2-2w-undo-error', 'z3-2w-lose',
  'z3b-2w-lose-late', 'z4-1w-lose-late', 'z5-2w-export-number', 'z6-1w-wide', 'z7-2w-unanalyzed-wide', 'z8-2w-remove-switch',
  'z9-1w-unanalyzed-lose-late', 'z10-2w-f5-undo', 'z11-2w-steal', 'z12-2w-steal-both'];
const MUST_VIOLATE2 = { 'x7-two-windows-notick': ['I3o'] };

module.exports = out;
module.exports.FLAGS = { OLD, PRE_RCK, PRE_FUNC2, PRE_RC2, PRE_RC1, PRE_VFUNC };
module.exports.QUICK = QUICK;
module.exports.QUICK2 = QUICK2;
module.exports.DEEP = DEEP;
module.exports.DEEP2 = DEEP2;
module.exports.MUST_VIOLATE = MUST_VIOLATE;
module.exports.MUST_VIOLATE2 = MUST_VIOLATE2;
