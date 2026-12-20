'use strict';
// v2 대본 = v1 대본(scenarios_v1.js: 물려받은 51 + n_* + e_*) + 깨뜨린 쪽의 x_*(attackN_logic/model/xscen.js) + v2 가 더한 v_*·e2_*.
// e_*·e2_*·x_sel*·x_tab·x_bump 는 눈 입력(경계 E): 끝이 갈려도 되지만 '서버에 간 줄 + 화면 안 눈 입력의 기록'이 같으면 끝이 같아야 하고 잘못 적용은 0 이어야 합니다.
const S = Object.assign({}, require('./scenarios_v1.js'));
Object.assign(S, {
  // ---- 깨뜨린 쪽의 대본(L01~L06) ----
  x_selonly: [['scale', 'A', 300], ['sel', 'A', 2]],                       // L02: 줄 없는 눈 입력
  x_selonly2: [['flip', 'A', 'split'], ['undo', 'A'], ['sel', 'A', 2]],
  x_tab: [['export'], ['tab'], ['enter']],                                  // L06: Tab 뒤 Enter
  x_order: [['wait', 'A'], ['sort'], ['sel', 'A', 2], ['del'], ['undo', 'A'], ['export']], // L03: 표의 차례
  x_order2: [['wait', 'A'], ['sort'], ['sel', 'A', 2], ['del'], ['undo', 'A'], ['view', 'A']],
  x_nb: [['view', 'B'], ['open', 'C'], ['remove', 'B'], ['flip', '@', 'split']],   // L04: 사진 셋(IDS3=1)
  x_nb_dlg: [['view', 'B'], ['dlg', 'C'], ['remove', 'B'], ['flip', '@', 'split']],
  x_bump: [['set', 'A', 'thin', 2], ['undo', 'A'], ['bump', 'A']],          // L05: 보이던 값에 얹어 고침(눈 입력 E10)
  x_dpi: [['scale', 'A', 300], ['undo', 'A'], ['dpiapply', 'A']],           // L05: 치지 않고 [적용]
  x_draft_exp: [['type', 'A', 'thin', 7], ['export']],                      // L01: 숫자 뒤 0.5초 안의 Ctrl+S
  x_draft_undo: [['flip', 'A', 'split'], ['waitack'], ['type', 'A', 'thin', 7], ['undo', 'A']],
  // ---- v2 가 더한 대본(끝이 하나여야 함) ----
  v_draft_view: [['type', 'A', 'thin', 7], ['view', 'B'], ['flip', '@', 'split'], ['export']], // 치던 값은 친 사진(A)에 들어감
  v_draft_sel: [['wait', 'A'], ['sel', 'A', 2], ['type', 'A', 'thin', 7], ['del']],
  v_draft_two: [['type', 'A', 'thin', 7], ['type', 'A', 'thin', 8], ['export'], ['undo', 'A']],
  v_incl: [['wait', 'A'], ['sel', 'A', 2], ['del'], ['waitack'], ['sel', 'A', 2], ['incl'], ['export']],     // 되살리기
  v_incl2: [['wait', 'A'], ['sel', 'A', 2], ['del'], ['sel', 'A', 2], ['incl'], ['undo', 'A'], ['undo', 'A'], ['redo', 'A']],
  v_nb_first: [['open', 'C'], ['remove', 'A'], ['flip', '@', 'split']],     // 맨 위 사진을 뺌: 아래 사진(B)으로(사진 셋)
  v_nb_last: [['view', 'B'], ['dlg', 'C'], ['remove', 'B'], ['remove', '@'], ['flip', '@', 'split']],
  v_drop_export: [['crash', 'A'], ['export'], ['flip', 'A', 'split']],      // 떨어진 줄의 글이 뒤의 [내보내기]에 지워지지 않음(자리가 따로)
  v_sort_undo: [['wait', 'A'], ['sort'], ['sel', 'A', 2], ['del'], ['undo', 'A'], ['waitack'], ['sel', 'A', 1], ['down'], ['del']],
  // ---- v2 가 더한 눈 입력(끝이 갈려도 됨) ----
  e2_incl: [['wait', 'A'], ['sel', 'A', 2], ['del'], ['scale', 'A', 300], ['sel', 'A', 2], ['incl']], // 흐린 표에서 골라 되살리기
  e2_dimdel: [['flip', 'A', 'split'], ['sel', 'A', 2], ['del'], ['sel', 'A', 3], ['del'], ['export']], // 흐린 표에서 고름(R-10)
  e2_down: [['wait', 'A'], ['sort'], ['sel', 'A', 2], ['del'], ['undo', 'A'], ['sel', 'A', 1], ['down'], ['del']], // 되돌리기 직후의 화살표
  e2_empty: [['remove', 'B'], ['waitack'], ['open', 'C'], ['remove', 'A'], ['flip', '@', 'split']],  // 빈 화면에 새 사진이 뜨는 순간(E9, 사진 셋)
  e2_prefill: [['scale', 'A', 300], ['usecur', 'A'], ['export']],
});
module.exports = S;
