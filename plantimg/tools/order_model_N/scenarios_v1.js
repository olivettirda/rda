'use strict';
// 대본. 앞의 51개는 p20/simple/model/scenarios.js 그대로(뜻: corpus 갈래 K1~K12, R6-01~04, R7-A·B·C, 이어받기).
// 뒤의 n_* 는 설계 N 에서 더한 것(끝이 하나여야 함), e_* 는 경계 E 에 든 눈 입력(끝이 갈려도 되지만,
// 갈림은 '줄의 내용이 달라서'여야 하고 다른 대상에 잘못 적용되면 안 됨).
const S = Object.assign({}, require('./scenarios_simple_orig.js'));
delete S.point1;
Object.assign(S, {
  // A-01: 실패한 분석 뒤의 [분석]·되돌리기, 다시 분석(시도 번호)
  n_an_fail: [['set', 'A', 'thin', 'boom'], ['an', 'A'], ['undo', 'A']],
  n_flaky: [['set', 'A', 'thin', 'flaky'], ['waiterr', 'A'], ['retry', 'A'], ['undo', 'A']],
  n_retry2: [['set', 'A', 'thin', 'flaky'], ['waiterr', 'A'], ['retry', 'A'], ['retry', 'A']],
  n_retry3: [['set', 'A', 'thin', 'boom'], ['waiterr', 'A'], ['retry', 'A'], ['an', 'A'], ['export']],
  // A-12: 바뀐 원본 파일과 읽기 작업, [다시 읽기]
  n_touch: [['touch', 'A'], ['flip', 'A', 'split'], ['undo', 'A'], ['export']],
  n_touch_reload: [['touch', 'A'], ['reload', 'A'], ['an', 'A'], ['export']],
  n_reload_same: [['flip', 'A', 'split'], ['reload', 'A'], ['undo', 'A']],
  // A-04: 답이 보는 사진을 바꾸지 않음(보는 사진은 손 상태)
  n_open_nav: [['remove', 'B'], ['open', 'B'], ['flip', '@', 'split']],
  n_rmcur: [['view', 'B'], ['remove', 'B'], ['flip', '@', 'split'], ['open', 'B']],
  n_rmall: [['remove', 'A'], ['remove', 'B'], ['flip', '@', 'split'], ['export']],
  // A-06: 답이 초점을 옮기지 않음
  n_focus: [['export'], ['enter']],
  n_focus2: [['export'], ['waitexp'], ['enter'], ['flip', 'A', 'split']],
  // A-09: 떨어진 줄
  n_crash: [['flip', 'A', 'split'], ['crash', 'A'], ['set', 'A', 'thin', 2]],
  n_crash2: [['crash', 'A'], ['export'], ['undo', 'A']],
  // A-07: 정렬된 표의 화살표(누를 때 다시 정렬하면 손만으로 정해짐)
  n_sort: [['wait', 'A'], ['sort'], ['sel', 'A', 2], ['del'], ['down'], ['del']],
  n_sort2: [['wait', 'A'], ['sort'], ['sel', 'A', 4], ['del'], ['sel', 'A', 1], ['down'], ['del'], ['export']],
  // 이어받기 + 새 규칙
  n_take_retry: [['set', 'A', 'thin', 'flaky'], ['waitack'], ['@W2', 'attach'], ['@W2', 'ready'], ['@W2', 'waiterr', 'A'], ['@W2', 'retry', 'A']],
  n_take_undo: [['flip', 'A', 'split'], ['crash', 'A'], ['@W2', 'attach'], ['@W2', 'ready'], ['@W2', 'undo', 'A'], ['@W2', 'undo', 'A']],
  // [같은 폴더에 적용]: 다른 사진은 '다시 분석 필요'로 남음(계획 4장). 내보내기에서 빠지고, [분석]을 눌러야 대상이 옮겨짐
  n_folder_stale: [['an', 'B'], ['scale', 'A', 300], ['wait', 'A'], ['folder', 'A'], ['export']],
  n_folder_an: [['an', 'B'], ['scale', 'A', 300], ['wait', 'A'], ['folder', 'A'], ['an', 'B'], ['undo', 'B'], ['export']],
  // ---- 경계 E(눈 입력) ----
  e_point: [['scale', 'A', 300], ['sel', 'A', 2], ['del']],            // 표가 맑아지는 순간의 클릭
  e_point2: [['flip', 'A', 'split'], ['sel', 'A', 2], ['del'], ['export']],
  e_unit: [['scale', 'A', 0], ['undo', 'A'], ['minarea', 'A', 30]],    // A-03: 단위가 바뀌는 칸
  e_prefill: [['flip', 'A', 'split'], ['usecur', 'A']],                // A-05: 미리 채운 값
  e_folder: [['scale', 'A', 300], ['undo', 'A'], ['folder', 'A']],     // 본 축척을 폴더에 적용
  e_retry: [['set', 'A', 'thin', 'boom'], ['retry', 'A']],             // 실패 글의 단추가 보이기 전·뒤
  e_list: [['remove', 'B'], ['open', 'B'], ['view', 'B'], ['flip', '@', 'split']], // 목록에 보여야 누를 수 있음
  e_touch_sel: [['touch', 'A'], ['sel', 'A', 2], ['del'], ['export']], // 원본이 바뀐 것을 화면이 알기 전·뒤
});
module.exports = S;
