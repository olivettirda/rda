'use strict';
// 시나리오: corpus 갈래(K1~K12), 6차 끝에 열린 것(R6-01~04), 7차의 새 것(R7-A·B·C), 이어받기.
// 처음 상태: 사진 A·B 가 분석돼 있고(물체 번호 1~5 가 있다고 봄) 창 W1 이 붙어 있음.
const S = {
  // K1 작업 끝과의 엮음
  k1a: [['flip', 'A', 'split'], ['an', 'A'], ['set', 'A', 'thin', 3], ['an', 'A']],
  k1b: [['scale', 'A', 300], ['flip', 'A', 'split'], ['an', 'A']],
  k1c: [['set', 'A', 'thin', 'boom'], ['an', 'A'], ['scale', 'A', 300], ['undo', 'A']],
  k1d: [['set', 'A', 'thin', 2], ['an', 'A'], ['undo', 'A'], ['redo', 'A']],
  // K2 바쁨 문
  k2a: [['scale', 'A', 300], ['scale', 'A', 450]],
  k2b: [['flip', 'A', 'split'], ['an', 'A'], ['undo', 'A'], ['redo', 'A']],
  k2c: [['scale', 'A', 300], ['view', 'B'], ['undo', 'B'], ['scale', 'B', 200]],
  // K3 보낼 때의 판 번호
  k3a: [['wait', 'A'], ['sel', 'A', 2], ['del'], ['scale', 'A', 300]],
  k3b: [['wait', 'A'], ['sel', 'A', 2], ['del'], ['flip', 'A', 'split'], ['undo', 'A']],
  k3c: [['wait', 'A'], ['sel', 'A', 2], ['del'], ['folder', 'A']],
  // K4 앞지르기
  k4a: [['flip', 'A', 'split'], ['flip', 'A', 'split'], ['flip', 'A', 'split']],
  k4b: [['wait', 'A'], ['sel', 'A', 2], ['del'], ['export'], ['sel', 'A', 4], ['del']],
  k4c: [['flip', 'A', 'split'], ['an', 'A'], ['export'], ['set', 'A', 'thin', 2]],
  k4d: [['wait', 'A'], ['sel', 'A', 2], ['del'], ['undo', 'A'], ['set', 'A', 'thin', 2]],
  // K5 잃은 답
  k5a: [['flip', 'A', 'split'], ['an', 'A'], ['export']],
  // K7 내보내기 묶음
  k7a: [['flip', 'A', 'split'], ['undo', 'A'], ['view', 'B'], ['export']],
  k7b: [['flip', 'A', 'split'], ['an', 'A'], ['export'], ['remove', 'A']],
  k7c: [['flip', 'A', 'split'], ['an', 'A'], ['export'], ['view', 'B'], ['export']],
  // K8 물체 번호
  k8a: [['wait', 'A'], ['sel', 'A', 2], ['del'], ['sel', 'A', 4], ['del']],
  k8b: [['wait', 'A'], ['sel', 'A', 3], ['undo', 'A'], ['del']],
  k8c: [['wait', 'A'], ['sel', 'A', 3], ['flip', 'A', 'split'], ['del']],
  // K9 빼기·다시 열기
  k9a: [['set', 'A', 'thin', 'boom'], ['an', 'A'], ['remove', 'A'], ['open', 'A'], ['view', 'B']],
  k9b: [['set', 'A', 'thin', 2], ['an', 'A'], ['remove', 'A'], ['open', 'A'], ['an', 'A']],
  // K10 잠금의 때
  k10a: [['export'], ['export']],
  k10b: [['flip', 'A', 'split'], ['an', 'A'], ['export'], ['set', 'A', 'thin', 2], ['undo', 'A']],
  // K11 거절·오류 글
  k11a: [['set', 'A', 'thin', 'bad'], ['set', 'A', 'thin', 3], ['export']],
  k11b: [['set', 'A', 'thin', 'bad'], ['view', 'B'], ['view', 'A']],
  k11c: [['set', 'A', 'thin', 'boom'], ['an', 'A'], ['export']],
  // K12 늦은 장(덤 물음과 함께 돌림)
  k12a: [['scale', 'A', 300], ['scale', 'A', 450]],
  k12b: [['scale', 'A', 300], ['wait', 'A'], ['sel', 'A', 2], ['del']],
  // 6차 끝에 열린 것
  r601: [['view', 'B'], ['wait', 'B'], ['sel', 'B', 2], ['del'], ['view', 'A'], ['remove', 'B'], ['export']],
  r602: [['view', 'B'], ['wait', 'B'], ['sel', 'B', 2], ['del'], ['export'], ['view', 'A'], ['folder', 'A']],
  r603: [['view', 'B'], ['wait', 'B'], ['sel', 'B', 2], ['del'], ['sel', 'B', 4], ['del'], ['view', 'A'], ['folder', 'A']],
  r604: [['wait', 'A'], ['sel', 'A', 2], ['del'], ['export']],
  // 7차의 새 것
  r7a1: [['scale', 'A', 'bad'], ['scale', 'A', 300]],
  r7a2: [['scale', 'A', 300], ['scale', 'A', 'bad']],
  r7a3: [['set', 'A', 'thin', 2], ['undo', 'A'], ['undo', 'A']],
  r7b: [['wait', 'A'], ['sel', 'A', 2], ['del'], ['@W2', 'attach'], ['@W2', 'ready'], ['@W2', 'undo', 'A']],
  r7c: [['flip', 'A', 'split'], ['undo', 'A'], ['set', 'A', 'thin', 2]],
  // K6 두 창 → 이어받기
  k6a: [['scale', 'A', 300], ['export'], ['@W2', 'attach'], ['@W2', 'ready'], ['@W2', 'set', 'A', 'thin', 2]],
  k6b: [['flip', 'A', 'split'], ['@W2', 'attach'], ['set', 'A', 'thin', 2], ['@W2', 'ready'], ['@W2', 'an', 'A']],
  k6c: [['flip', 'A', 'split'], ['an', 'A'], ['@W2', 'attach'], ['@W2', 'ready'], ['@W2', 'undo', 'A'], ['undo', 'A']],
  k11d: [['set', 'A', 'thin', 'boom'], ['an', 'A'], ['@W2', 'attach'], ['@W2', 'ready']],
  // 변종 확인용 짧은 대본
  m_toggle: [['flip', 'A', 'split'], ['undo', 'A'], ['flip', 'A', 'split']],
  m_gate: [['flip', 'A', 'split'], ['undo', 'A'], ['redo', 'A']],
  m_selreply: [['wait', 'A'], ['sel', 'A', 3], ['scale', 'A', 300], ['del']],
  m_fail: [['set', 'A', 'thin', 'boom'], ['an', 'A'], ['flip', 'A', 'split']],
  m_late: [['scale', 'A', 300], ['wait', 'A'], ['sel', 'A', 2], ['del']],
  m_export: [['flip', 'A', 'split'], ['an', 'A'], ['export'], ['flip', 'A', 'split'], ['an', 'A']],
  m_take: [['flip', 'A', 'split'], ['an', 'A'], ['@W2', 'attach'], ['@W2', 'ready']],
  // 가리킴 잔여(갈림이 나오는 것이 맞음): 표가 맑아지기를 기다리지 않고 행을 누름
  point1: [['scale', 'A', 300], ['sel', 'A', 2], ['del']],
};
module.exports = S;
