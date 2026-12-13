'use strict';
/* [재수정 7차] 검사(ACC·ACC2)가 함께 쓰는 판정: 분석 요청이 실은 칸 가운데, 서버가 '이미 받아들인 요청이 실어 간 변경'이라 다시 얹지 않고
   (session._drop_resent) 그 변경이 분석한 사진의 작업 오류로 버려진 것(sync.fails 의 lost 범위)의 칸 이름을 돌려줍니다.
   그 값은 화면이 오류 글과 함께 되돌리므로(오류가 화면에 먼저 닿았을 때와 같은 끝) 받아들인 설정에 없어도 어김이 아닙니다.

   번호 n(그 칸의 변경 번호)이 버려진 것: n <= seen(받아들인 요청이 실어 감)이고, 분석한 사진의 작업 오류 기록 가운데
   low[화면] < n <= lost[화면] 인 것이 있음(low 는 그 오류 때의 applied. sync.fails 의 low). 분석 전 사진의 다시 얹을 번호(retry
   범위)는 서버가 얹으므로 뺍니다. 지금의 applied·기다리는 작업의 acks 로 거르지 않습니다: 오류 뒤에 받아들인 새 요청이 기다리거나
   끝나도(applied 가 오름) n 은 그 요청에서 빠졌습니다(재수정 7차에 c12-toggle2-number-error 에서 그렇게 걸러 ACC 가 난 것을 보고 고침) */
function resentLost(S, id, body) {
  const out = {};
  const img = S.images[id];
  const b = body || {};
  if (!img || !b.marks || typeof b.client !== 'string') { return out; }
  const c = b.client;
  const seen = img.seen[c] || 0;
  const r = (img.retry || {})[c] || [0, 0];
  const fails = img.fails || [];
  for (const mark of Object.keys(b.marks)) {
    const n = b.marks[mark];
    if (typeof n !== 'number' || n > seen || (r[0] < n && n <= r[1])) { continue; }
    if (fails.some((f) => f.analyzed && f.lost && (f.lost[c] || 0) >= n && ((f.low || {})[c] || 0) < n)) { out[mark.indexOf('s:') === 0 ? mark.slice(2) : mark] = true; }
  }
  return out;
}

module.exports = { resentLost };
