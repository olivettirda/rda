'use strict';
// 쓰는 법: node run.js base <묶음> [방식들] | node run.js eye | node run.js evict [대본들] | node run.js mut | node run.js one <대본> <방식> [변종] [--show]
// 사진 셋이 필요한 대본(x_nb*, v_nb*, e2_empty)은 IDS3=1 로 돌립니다(g10).
const { explore } = require('./model.js');
const SC = require('./scenarios.js');
const MODES = { R0: { F: false, loss: 0 }, R1: { F: false, loss: 1 }, R2: { F: false, loss: 2 }, F0: { F: true, loss: 0 }, F1: { F: true, loss: 1 }, F2: { F: true, loss: 2 },
  R0p: { F: false, loss: 0, fp: 2 }, F0p: { F: true, loss: 0, fp: 1 }, R1p: { F: false, loss: 1, fp: 1 },
  R0e: { F: false, loss: 0, ev: 1 }, R0e2: { F: false, loss: 0, ev: 2 }, R1e: { F: false, loss: 1, ev: 1 }, F0e: { F: true, loss: 0, ev: 1 } };
const CAP = 600000;
const EYE = ['e_point', 'e_point2', 'e_unit', 'e_prefill', 'e_folder', 'e_retry', 'e_list', 'e_touch_sel',
  'x_selonly', 'x_selonly2', 'x_tab', 'x_bump', 'e2_incl', 'e2_dimdel', 'e2_down', 'e2_empty', 'e2_prefill', 'v_nb_last'];
// 판정: 창 하나·눈 입력 없는 대본은 끝이 하나여야 함. 눈 입력 대본은 끝이 여럿이어도 되지만
// '서버에 간 줄 + 화면 안 눈 입력의 기록(K)'이 같으면 끝이 같아야 하고(fnOfK) 잘못 적용이 0 이어야 함.
function verdict(name, r) {
  const two = SC[name].some((a) => a[0] === '@W2'), eye = EYE.includes(name);
  if (r.capped) return 'CAPPED';
  if (r.ends === 0) return 'LIVELOCK';
  if (r.stuck || r.badLog) return 'BROKEN';
  if (r.misapply) return 'MISAPPLY';
  if (!r.fnOfK) return 'DIVERGE(K 가 같은데 끝이 다름)';
  if (eye) return r.finals === 1 ? 'OK' : 'OK-E(끝 ' + r.finals + ')';
  return (two ? r.fnOfLog : r.finals === 1) ? 'OK' : 'DIVERGE';
}
function line(name, mode, v, r) {
  return [name, mode, v || '-', 'states=' + r.states, 'ends=' + r.ends, 'finals=' + r.finals, 'logs=' + r.logs, 'ks=' + r.ks, 'fnOfLog=' + r.fnOfLog, 'fnOfK=' + r.fnOfK,
    'stuck=' + r.stuck, 'badLog=' + r.badLog, 'misapply=' + r.misapply, r.ms + 'ms', verdict(name, r)].join('\t');
}
const GROUPS = {
  g1: ['k1a', 'k1b', 'k1c', 'k1d', 'k2a', 'k2b', 'k2c', 'k3a', 'k3b', 'k3c'],
  g2: ['k4a', 'k4b', 'k4c', 'k4d', 'k5a', 'k7a', 'k7b', 'k7c'],
  g3: ['k8a', 'k8b', 'k8c', 'k9a', 'k9b', 'k10a', 'k10b', 'k11a', 'k11b', 'k11c'],
  g4: ['r601', 'r602', 'r603', 'r604', 'r7a1', 'r7a2', 'r7a3', 'r7c'],
  g5: ['r7b', 'k6a', 'k6b', 'k6c', 'k11d', 'n_take_retry', 'n_take_undo'],
  g6: ['n_an_fail', 'n_flaky', 'n_retry2', 'n_retry3', 'n_touch', 'n_touch_reload', 'n_reload_same'],
  g7: ['n_open_nav', 'n_rmcur', 'n_rmall', 'n_focus', 'n_focus2', 'n_crash', 'n_crash2', 'n_sort', 'n_sort2'],
  g9: ['n_folder_stale', 'n_folder_an'],
  g8: ['m_toggle', 'm_gate', 'm_selreply', 'm_fail', 'm_late', 'm_export', 'm_take', 'k12a', 'k12b'],
  // v2 가 더한 것(창 하나, 끝이 하나여야 함)
  g11: ['x_order', 'x_order2', 'x_dpi', 'x_draft_exp', 'x_draft_undo', 'v_draft_view', 'v_draft_sel', 'v_draft_two', 'v_incl', 'v_incl2', 'v_drop_export', 'v_sort_undo'],
  g10: ['x_nb', 'x_nb_dlg', 'v_nb_first', 'v_nb_last', 'n_open_nav', 'n_rmcur', 'k8a', 'e2_empty'], // IDS3=1
};
const args = process.argv.slice(2); const show = args.includes('--show');
const [cmd, a1, a2, a3] = args.filter((x) => x !== '--show');
const mk = (v) => { const V = {}; if (v && v !== '-') for (const f of v.split('+')) V[f] = true; return V; };
if (cmd === 'base') {
  const modes = (a2 || 'R0,R1,R2,F0,F1').split(',');
  for (const name of GROUPS[a1]) for (const m of modes) console.log(line(name, m, null, explore(SC[name], {}, MODES[m], CAP)));
} else if (cmd === 'eye') {
  const only = a2 ? a2.split(',') : EYE.filter((n) => n !== 'e2_empty' && n !== 'v_nb_last'); // 이 둘은 사진 셋(g10)
  for (const name of only) for (const m of (a1 || 'R0,R1,F0,F1').split(',')) console.log(line(name, m, null, explore(SC[name], {}, MODES[m], CAP)));
} else if (cmd === 'evict') {
  const T = { k3a: 'R0e,R0e2,R1e,F0e', k8a: 'R0e,R0e2,R1e,F0e', r604: 'R0e,R0e2,R1e,F0e', n_an_fail: 'R0e,R0e2,R1e,F0e', n_focus: 'R0e,R0e2,R1e,F0e', n_sort: 'R0e,R0e2,R1e',
    n_flaky: 'R0e,R1e', n_touch: 'R0e,R1e', k7b: 'R0e,R1e', m_export: 'R0e', k4c: 'R0e', k8c: 'R0e,R0e2,F0e', m_selreply: 'R0e,R0e2,F0e',
    v_incl: 'R0e,R0e2,F0e', x_order: 'R0e,R0e2', v_sort_undo: 'R0e' };
  const only = a1 ? a1.split(',') : Object.keys(T);
  for (const name of only) for (const m of T[name].split(',')) console.log(line(name, m, null, explore(SC[name], {}, MODES[m], CAP)));
} else if (cmd === 'mut' || cmd === 'mut2') {
  // [변종, 대본, 방식]: 규칙 하나를 옛 방식으로 되돌렸을 때 잡히는지
  const T1 = [
    ['busyReject', 'k2a', 'R0'], ['busyReject', 'k1a', 'R0'],
    ['applyAtJobEnd', 'k1d', 'R0'], ['applyAtJobEnd', 'k2b', 'R0'],
    ['revertOnFail', 'm_fail', 'R0'], ['revertOnFail', 'k1c', 'R0'],
    ['exportAtJobStart', 'm_export', 'R0'], ['exportAtJobStart', 'k4c', 'R0'],
    ['clientGate', 'm_gate', 'R0'],
    ['noteByReply', 'r7a1', 'R0'], ['noteByReply', 'r7a2', 'R0'], ['noteByReply', 'r7a3', 'R0'],
    ['toggleFromShown', 'm_toggle', 'R0'], ['ovResend', 'r7c', 'R0'],
    ['selByReply', 'm_selreply', 'R0'], ['lastArrival+selByReply', 'm_late', 'R0p'],
    ['noCumulative', 'k4a', 'F0'], ['noCumulative', 'k2a', 'F0'], ['noCumulative', 'k5a', 'F1'],
    ['oneAtATime', 'm_take', 'R0'],
    ['anRetry', 'n_an_fail', 'R0'], ['anRetry', 'n_retry3', 'R0'],
    ['loadClears', 'n_touch', 'R0'], ['loadClears', 'n_reload_same', 'R0'],
    ['openAutoNav', 'n_open_nav', 'R0'], ['focusByReply', 'n_focus', 'R0'],
    ['sortByReply', 'n_sort', 'R0'], ['sortByReply', 'n_sort2', 'R0'],
    ['unitNoToken', 'e_unit', 'R0'], ['dropNoConsume', 'n_crash', 'R0'], ['dropNoConsume', 'n_crash2', 'R0'],
    ['exportFromCacheOnly', 'k4c', 'R0'], ['exportFromCacheOnly', 'r604', 'R0e'], ['dimOnEvict', 'k8a', 'R0e'], ['dimOnEvict', 'k3a', 'R0e'],
    ['retryNoToken', 'n_retry2', 'R0'], ['retryNoToken', 'n_take_retry', 'F1'],
  ];
  // v2 가 더한 규칙을 되돌린 변종
  const T2 = [
    ['noFlush', 'x_draft_exp', 'R0'], ['noFlush', 'x_draft_exp', 'F0'], ['noFlush', 'v_draft_view', 'R0'],
    ['storedOrder', 'x_order', 'R0'], ['storedOrder', 'x_order2', 'R0'],
    ['tabByReply', 'x_tab', 'R0'], ['applyShown', 'x_dpi', 'R0'], ['noMerge', 'v_draft_two', 'R0'],
  ];
  for (const [v, name, m] of (cmd === 'mut' ? T1 : T2)) console.log(line(name, m, v, explore(SC[name], mk(v), MODES[m], CAP)));
} else if (cmd === 'one') {
  for (const name of a1.split(',')) for (const m of a2.split(',')) {
    const r = explore(SC[name], mk(a3), MODES[m], CAP);
    console.log(line(name, m, a3, r));
    if (r.stuckEx) console.log('stuck 예:', JSON.stringify(r.stuckEx));
    if (r.badLogEx) console.log('badLog 예:', JSON.stringify(r.badLogEx));
    if (show) for (const f of r.finalList.slice(0, 6)) console.log('끝:', f.slice(0, 1200));
  }
}
