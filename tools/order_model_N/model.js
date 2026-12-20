'use strict';
// 설계 N v2 의 작은 모형: 서버 줄임판 + 화면 줄임판 + 모든 끼워 넣기 탐색.
// v2(2026-12-18): 깨뜨리기 L01~L07 의 고침을 기본 규칙으로 넣고, 옛 규칙은 변종으로 남겼습니다(patch_v2.py 가 만든 파일).
// p20/simple/model/model.js 를 복사해 넓혔습니다(원본은 model_simple_orig.js).
// 실제 코드가 아니라 설계 N 의 규칙을 옮긴 것입니다. 변종(V)은 규칙 하나를 옛 방식으로 되돌립니다.
// 넓힌 것: 보는 사진·초점·정렬은 손 상태 / 눈 입력(표가 맑아지는 순간, 정렬된 표의 화살표, 단위가 바뀌는 칸,
//          미리 채운 값, 다시 분석 단추) / 읽기 작업과 바뀐 원본 / 다시 계산(시도 번호) / 결과 기억을 잊음 / 떨어진 줄.
const crypto = require('crypto');
const clone = (o) => JSON.parse(JSON.stringify(o));

// ---- 명세·결과(순수 함수) ----
const specStr = (sp) => sp.scale + '/' + sp.split + '/' + sp.thin + '/' + sp.min + '/' + sp.man;
const akeyOf = (id, im) => (im.anchor ? id + ':f' + im.src + ':t' + im.att + ':' + specStr(im.anchor) : null);
const lfOf = (sp) => (sp ? sp.split + '/' + sp.thin + '/' + sp.min + '/' + sp.man : null); // 라벨 지문: 축척과 무관
const unitOf = (sp) => (sp.scale === 0 ? 'px' : 'mm'); // 축척이 없으면 px
// 결과는 (명세, 시도 번호)만의 함수. 'boom' 은 늘 실패, 'flaky' 는 첫 시도만 실패.
const resultOf = (sp, att) => (sp.thin === 'boom' || (sp.thin === 'flaky' && att === 0) ? 'err' : 'ok');
const freshImg = (src) => ({ present: true, src, att: 0, spec: { scale: 100, split: 0, thin: 1, min: 'mm:5', man: '-' }, anchor: null, excl: [], exRef: null, undo: [], redo: [], pend: null, visit: null });
const effExcl = (im) => (im.anchor && im.exRef === lfOf(im.anchor) ? im.excl : []);
const snapOf = (im) => clone({ spec: im.spec, anchor: im.anchor, excl: im.excl, exRef: im.exRef });
const restore = (im, s) => { im.spec = s.spec; im.anchor = s.anchor; im.excl = s.excl; im.exRef = s.exRef; };
const push = (im) => { im.undo.push(snapOf(im)); im.redo = []; };
const IDS = process.env.IDS3 ? ['A', 'B', 'C'] : ['A', 'B'];
const START = ['A', 'B']; // 처음에 열려 있는 사진
// 깨뜨리기가 더한 것: 설계 글 그대로의 흐림 규칙(textDim)에서 '미리 알 수 없는 줄'
const UNPRED = new Set(['undo', 'redo', 'reset', 'reload', 'open', 'an', 'retry', 'crash']);
// 화면이 결과를 미리 알 수 없는 줄(이 줄이 확인되기 전에는 표가 흐림)
const DIRTY = new Set(['set', 'flip', 'scale', 'an', 'undo', 'redo', 'folder', 'remove', 'open', 'reload', 'retry', 'minarea', 'usecur', 'crash']);

// ---- 서버 ----
function newServer(env) {
  const S = { wid: 'W1', retired: {}, last: 0, ver: 1, imgs: {}, notes: {}, exports: [], cache: {}, stat: {}, facts: {}, revealed: [], misapply: 0, log: [] };
  for (const id of IDS) {
    const im = freshImg(env.file[id]); S.imgs[id] = im; S.facts[id] = env.file[id];
    if (!START.includes(id)) { im.present = false; continue; } // 아직 열지 않은 사진(분석 전)
    im.anchor = clone(im.spec);
    const k = akeyOf(id, im); S.cache[k] = 1; S.stat[k] = 'ok';
  }
  return S;
}
function takeExportSnap(S, env) {
  const out = [];
  for (const id of IDS) {
    const im = S.imgs[id]; if (!im.present) continue;
    if (!im.anchor) out.push({ id, skip: 'none' });
    else if (env.file[id] !== im.src) out.push({ id, skip: 'changed' }); // 줄을 적용할 때 파일을 살핌
    else if (specStr(im.spec) !== specStr(im.anchor)) out.push({ id, skip: 'stale' }); // 다시 분석 필요
    else out.push({ id, key: akeyOf(id, im), spec: clone(im.anchor), att: im.att, excl: clone(effExcl(im)) });
  }
  return out;
}
function dialogOpen(S, id) { S.ver++; S.imgs[id].present = true; S.log.push('dlg:' + id); }
function busy(S, id) {
  const im = S.imgs[id];
  if (im && im.present && (im.pend || (im.anchor && !S.cache[akeyOf(id, im)]))) return true;
  return S.exports.some((e) => !e.files);
}
// 분석된 사진의 설정이 바뀌면 분석 대상도 그 줄에서 함께 옮깁니다(변종 applyAtJobEnd 는 작업 끝에 옮김)
function retarget(im, V) { if (!im.anchor) return; if (V.applyAtJobEnd) im.pend = clone(im.spec); else im.anchor = clone(im.spec); }
// 줄 하나를 적용합니다. 돌려주는 값: {slot, text}(글 자리와 글, text 가 null 이면 그 자리를 비움)
function applyLine(S, ln, V, env) {
  const c = ln.c, k = c[0], id = c[1];
  S.log.push(S.wid + '#' + ln.n + ':' + c.join(','));
  S.ver++;
  const note = (slot, text) => { if (text) S.notes[slot] = text; else delete S.notes[slot]; return { slot, text }; };
  if (V.ovResend && ln.ov) { const o = S.imgs[ln.ov.img]; if (o && o.present) o.spec = clone(ln.ov.spec); }
  if (k === 'crash') return note('drop', 'dropped:' + ln.n); // 떨어진 줄: 번호는 쓰고 글을 남김(상태는 그대로)
  if (k === 'export') {
    if (V.busyReject && S.exports.some((e) => !e.files)) return note('export', 'busy:export');
    S.exports.push({ n: 'E' + (S.exports.length + 1), snap: V.exportAtJobStart ? null : takeExportSnap(S, env), files: null });
    return note('export', null);
  }
  if (k === 'reveal') { S.revealed.push(c[1]); return note('reveal', null); }
  if (k === 'open') { S.imgs[id].present = true; return note(id, null); } // 뺄 때 간직한 기록이 돌아옴
  const im = S.imgs[id];
  if (!im || !im.present) return note('*', 'gone:' + k);
  if (V.busyReject && busy(S, id)) return note(id, 'busy:' + k);
  const sameVisit = !V.noMerge && k === 'set' && c[4] && im.visit === c[4]; // N13: 같은 칸을 떠나지 않고 이어 친 값
  if (!sameVisit) im.visit = null;
  switch (k) {
    case 'set': if (c[3] === 'bad') return note(id, 'bad:' + c[2]); if (!sameVisit) push(im); im.spec[c[2]] = c[3]; retarget(im, V); im.visit = c[4] || null; break;
    case 'flip': push(im); im.spec[c[2]] = 1 - im.spec[c[2]]; retarget(im, V); break;
    case 'scale': if (c[2] === 'bad') return note(id, 'bad:scale'); push(im); im.spec.scale = c[2]; retarget(im, V); break;
    case 'minarea': { // 눈 입력: 본 단위를 싣고, 서버의 단위와 다르면 받지 않음
      const u = unitOf(im.spec);
      if (!V.unitNoToken && u !== c[2]) return note(id, 'unitchanged');
      if (u !== c[2]) S.misapply++; // 본 단위와 다른 단위로 들어감(변종에서만)
      push(im); im.spec.min = u + ':' + c[3]; retarget(im, V); break;
    }
    case 'usecur': { // 눈 입력: 미리 채운 임계값. 본 표의 이름이 지금 분석 대상과 같을 때만
      if (akeyOf(id, im) !== c[2]) return note(id, 'tablechanged');
      push(im); im.spec.man = c[3]; retarget(im, V); break;
    }
    case 'an':
      if (V.applyAtJobEnd) { im.pend = clone(im.spec); break; }
      if (im.anchor && specStr(im.anchor) === specStr(im.spec)) {
        // 이미 같은 대상: 아무 일 없음. 계산이 끝났는지·실패했는지를 보지 않음(A-01)
        if (V.anRetry && S.stat[akeyOf(id, im)] === 'err') { push(im); delete S.cache[akeyOf(id, im)]; delete S.stat[akeyOf(id, im)]; }
        break;
      }
      push(im); im.anchor = clone(im.spec); break;
    case 'retry': { // 눈 입력: 실패 글의 [다시 분석]. 본 표 이름·시도 번호를 실음
      const base = id + ':f' + im.src + ':';
      if (!V.retryNoToken) {
        if (!im.anchor || c[2] !== akeyOf(id, im)) {
          // 같은 누름이 이미 적용된 뒤(시도 번호만 앞섬)면 말없이 같은 것으로 봄
          const same = im.anchor && c[2].startsWith(base) && c[2].endsWith(':' + specStr(im.anchor)) && im.att > c[3];
          return same ? note(id, null) : note(id, 'tablechanged');
        }
      }
      im.att++; break;
    }
    case 'undo': if (!im.undo.length) return note(id, 'noundo'); { const cur = snapOf(im); restore(im, im.undo.pop()); im.redo.push(cur); } break;
    case 'redo': if (!im.redo.length) return note(id, 'noredo'); { const cur = snapOf(im); restore(im, im.redo.pop()); im.undo.push(cur); } break;
    case 'folder': // 눈 입력: 본 축척 값을 싣고, 그 사진의 지금 축척과 다르면 받지 않음
      if (im.spec.scale !== c[2]) return note(id, 'scalechanged');
      for (const o of IDS) { const t = S.imgs[o]; if (o !== id && t.present) { push(t); t.spec.scale = c[2]; } } break; // 다른 사진은 대상을 옮기지 않음: '다시 분석 필요'
    case 'del': {
      if (!im.anchor || akeyOf(id, im) !== c[2]) return note(id, 'tablechanged');
      const eff = effExcl(im); if (eff.includes(c[3])) return note(id, null); // 이미 빠져 있음: 같은 것으로 봄
      push(im); im.excl = eff.concat([c[3]]).sort(); im.exRef = lfOf(im.anchor); break;
    }
    case 'incl': { // 되살리기: 본 표 이름이 지금 분석 대상과 같을 때만
      if (!im.anchor || akeyOf(id, im) !== c[2]) return note(id, 'tablechanged');
      const eff = effExcl(im); if (!eff.includes(c[3])) return note(id, null); // 이미 들어 있음: 같은 것으로 봄
      push(im); im.excl = eff.filter((x) => x !== c[3]); im.exRef = lfOf(im.anchor); break;
    }
    case 'remove': im.present = false; delete S.notes[id]; return { slot: id, text: null };
    case 'reload': { // 지우는 것은 이 줄뿐. 기준은 바라는 상태에 적힌 원본 지문
      const fp = env.file[id];
      if (fp === im.src) return note(id, null);
      S.imgs[id] = freshImg(fp); break;
    }
    default: throw new Error('모르는 명령 ' + k);
  }
  return note(id, null);
}
// 계산이 필요한 것들(하나씩 따로 끝날 수 있음)
function computeItems(S, env) {
  const out = [];
  for (const id of IDS) {
    const im = S.imgs[id]; if (!im.present) continue;
    if (S.facts[id] !== env.file[id]) out.push({ k: 'read', id });
    if (im.pend) out.push({ k: 'pend', id });
    else if (im.anchor && !S.cache[akeyOf(id, im)]) out.push({ k: 'an', id });
  }
  S.exports.forEach((e, i) => { if (!e.files) out.push({ k: 'ex', i }); });
  return out;
}
function computeDo(S, it, V, env) {
  S.ver++;
  if (it.k === 'read') { // 읽기 작업은 '파일 사실'만 씀
    S.facts[it.id] = env.file[it.id];
    if (V.loadClears && S.imgs[it.id].src !== env.file[it.id]) S.imgs[it.id] = freshImg(env.file[it.id]); // 옛 방식: 작업 끝이 분석·기록을 지움
    return;
  }
  if (it.k === 'ex') {
    const e = S.exports[it.i];
    if (!e.snap) e.snap = takeExportSnap(S, env); // 변종 exportAtJobStart 만 여기로 옴
    e.files = e.snap.map((x) => {
      if (x.skip) return x.id + ':skip-' + x.skip;
      if (V.exportFromCacheOnly && !S.cache[x.key]) return x.id + ':skip-nocache'; // 옛 방식: 기억에 없으면 빠짐
      return resultOf(x.spec, x.att) === 'ok' ? x.key + '-[' + x.excl.join(',') + ']' : x.id + ':skip-err';
    });
    return;
  }
  const im = S.imgs[it.id];
  if (it.k === 'pend') { push(im); im.anchor = im.pend; im.pend = null; }
  const key = akeyOf(it.id, im); S.cache[key] = 1; S.stat[key] = resultOf(im.anchor, im.att);
  if (V.revertOnFail && S.stat[key] === 'err' && im.undo.length) restore(im, im.undo.pop()); // 옛 방식: 실패하면 되돌림
}
// 상태 한 장(답에 실림). 내용이 같은 장은 같은 번호로 묶어 둡니다.
const SN = [], SNIDX = new Map();
function intern(o) { const s = JSON.stringify(o); let i = SNIDX.get(s); if (i === undefined) { i = SN.length; SN.push(o); SNIDX.set(s, i); } return i; }
function snapshot(S) {
  const imgs = {};
  for (const id of IDS) {
    const im = S.imgs[id]; if (!im.present) continue;
    const ak = akeyOf(id, im);
    imgs[id] = { spec: clone(im.spec), ak, att: im.att, stale: !!im.anchor && specStr(im.spec) !== specStr(im.anchor), res: ak ? S.stat[ak] || null : null, ready: !!(ak && S.cache[ak]), changed: S.facts[id] !== im.src,
      excl: clone(effExcl(im)), ud: im.undo.length, rd: im.redo.length };
  }
  return { ver: S.ver, acked: S.last, imgs, notes: clone(S.notes), exports: S.exports.map((e) => ({ n: e.n, files: e.files })), revealed: clone(S.revealed) };
}
function serve(S, req, V, env) {
  const fenced = () => ({ t: 'rsp', w: req.w, fenced: true, last: S.retired[req.w] });
  if (S.retired[req.w] !== undefined) return fenced(); // 한 번 물러난 창은 다시 못 붙음
  if (req.attach) {
    if (S.wid !== req.w) { S.retired[S.wid] = S.last; S.wid = req.w; S.last = 0; S.ver++; }
    return { t: 'rsp', w: req.w, sid: intern(snapshot(S)) };
  }
  if (S.wid !== req.w) return fenced();
  let res = null;
  for (const ln of req.lines) {
    if (V.noCumulative) { if (ln.n > S.last) { res = applyLine(S, ln, V, env); S.last = ln.n; } } // 옛 방식: 닿은 차례로, 빈 번호는 건너뜀
    else if (ln.n === S.last + 1) {
      if (V.dropNoConsume && ln.c[0] === 'crash') break; // 옛 방식: 떨어진 줄이 번호를 쓰지 않음(그 뒤가 모두 막힘)
      res = applyLine(S, ln, V, env); S.last++;
    }
  }
  const rsp = { t: 'rsp', w: req.w, sid: intern(snapshot(S)) };
  if (V.noteByReply && res) rsp.res = res;
  return rsp;
}

// ---- 화면 ----
const V0 = {}; // 지금 도는 변종(tableClear 가 봄)
const takeBlobs = (C) => { if (C.sid === null) return; const p = SN[C.sid]; for (const id of IDS) if (p.imgs[id] && p.imgs[id].ready) C.blobs[p.imgs[id].ak] = 1; };
const newClient = (w, sid) => ({ w, att: sid !== null, want: sid !== null, n: 0, tail: [], sid, blobs: {}, sel: null, cur: 'A', focus: null, sort: false, rowCur: null,
  fenced: false, fLast: null, busy: false, cnote: {}, journal: [], order: null, draft: null, shown: {}, klog: [], visitN: 0, visitOpen: false });
// 보이는 목록: 받은 장의 목록에서 내가 뺀(아직 확인 못 받은) 사진을 가림
function shownList(C) {
  if (C.sid === null) return [];
  const gone = new Set(C.tail.filter((l) => l.c[0] === 'remove').map((l) => l.c[1]));
  return IDS.filter((id) => SN[C.sid].imgs[id] && !gone.has(id));
}
// 보이는 표: 지금 분석 대상의 덩어리를 받았으면 그것, 아직이면 앞서 보이던 표가 흐린 채 남음. 실패·분석 전·원본 바뀜이면 표가 없음
function refreshShown(C) {
  if (C.sid === null) return; const p = SN[C.sid];
  for (const id of IDS) {
    const im = p.imgs[id];
    if (!im || !im.ak || im.changed || im.res === 'err') { delete C.shown[id]; continue; }
    if (im.res === 'ok' && C.blobs[im.ak]) C.shown[id] = im.ak;
  }
}
function shownPhoto(C) { const L = shownList(C); return L.includes(C.cur) ? C.cur : (L[0] || null); }
function tableClear(C, id) {
  if (C.sid === null) return false;
  const im = SN[C.sid].imgs[id];
  const dirty = V0.dimAll ? C.tail.some((l) => DIRTY.has(l.c[0])) : C.tail.some((l) => DIRTY.has(l.c[0]) && (l.c[1] === id || l.c[0] === 'folder'));
  return !!im && !!im.ak && !im.stale && im.res === 'ok' && (V0.dimOnEvict ? im.ready : !!C.blobs[im.ak]) && !im.changed && !dirty;
}
// 화면이 미리 알 수 있는 값만 겹쳐 그린 설정(되돌리기는 알 수 없어 겹치지 않음)
function shownSpec(C, id) {
  const im = SN[C.sid].imgs[id]; if (!im) return null;
  const sp = clone(im.spec);
  for (const l of C.tail) { if (l.c[1] !== id) continue; if (l.c[0] === 'set') sp[l.c[2]] = l.c[3]; if (l.c[0] === 'flip') sp[l.c[2]] = 1 - sp[l.c[2]]; if (l.c[0] === 'scale') sp.scale = l.c[2]; }
  return sp;
}
// 표의 보이는 차례: '비고' 정렬이면 뺀 물체가 맨 뒤. 내가 뺀(확인 못 받은) 물체도 누를 때 바로 반영
function shownOrder(C, id, V) {
  const im = SN[C.sid].imgs[id]; const ex = new Set(im.excl);
  if (!V.sortByReply) for (const l of C.tail) { if (l.c[1] !== id) continue; if (l.c[0] === 'del') ex.add(l.c[3]); if (l.c[0] === 'incl') ex.delete(l.c[3]); }
  const all = [1, 2, 3, 4, 5];
  return C.sort ? all.filter((x) => !ex.has(x)).concat(all.filter((x) => ex.has(x))) : all;
}
function sendReq(st, w, V, M, isPoll) {
  const C = st.C[w]; let req;
  if (!C.att) req = { t: 'req', w, attach: true };
  else {
    if (V.oneAtATime) { if (C.busy && !isPoll) return; C.busy = true; }
    let lines = C.tail;
    if (V.noCumulative) lines = isPoll ? C.tail.slice(0, 1) : C.tail.slice(-1);
    req = { t: 'req', w, lines: clone(lines) };
  }
  if (M.F) st.net.push(req); else st.net.push(serve(st.S, req, V, st.env));
}
function trySelect(C, id, label) {
  // v2(R-10·L02): 표가 보이면 흐려도 고를 수 있음. 고른 것에는 '고를 때 보이던 표 이름'이 붙고, 무엇이 골라졌는지는 눈 입력의 기록(klog)에 남음
  if (V0.selOnlyClear) { // v1 규칙: 맑은 표에서만
    if (!tableClear(C, id)) { C.klog.push('sel:' + id + ':-'); return; }
    C.sel = { img: id, akey: SN[C.sid].imgs[id].ak, label }; C.klog.push('sel:' + id + ':' + C.sel.akey + ':' + label); return;
  }
  const ak = C.shown[id];
  if (!ak) { C.klog.push('sel:' + id + ':-'); return; }
  C.sel = { img: id, akey: ak, label }; C.klog.push('sel:' + id + ':' + ak + ':' + label);
}
function press(st, w, a0, V, M) {
  const C = st.C[w]; let a = a0.slice(); const k = a[0];
  if (k === 'attach') { C.want = true; sendReq(st, w, V, M, false); return; }
  if (C.fenced || !C.att) return; // 넘어간 창·아직 안 붙은 창에서는 누를 수 없음
  if (a[1] === '@') { a[1] = shownPhoto(C); if (a[1] === null) { C.klog.push(k + ':nophoto'); return; } } // '@' = 누를 때 보이던 사진
  const id = a[1];
  // -- 깨뜨리기가 더한 누름 --
  if (V.storedOrder && C.sid !== null) { const pid0 = shownPhoto(C); if (pid0 && SN[C.sid].imgs[pid0]) C.order = shownOrder(C, pid0, V); } // 설계 글 N23 그대로: 누를 때 표의 차례를 다시 매겨 간직
  if (k === 'type') { if (!C.visitOpen) { C.visitOpen = true; C.visitN++; } C.draft = { id, key: a[2], val: a[3], visit: w + '/' + C.visitN }; return; } // 숫자 칸에 침(0.5초 뒤에 줄이 됨). 칸 차례 번호에 창 번호를 함께 실음
  if (k === 'timer') { if (!C.draft) return; const d = C.draft; C.draft = null; const keep = C.visitOpen; press(st, w, ['set', d.id, d.key, d.val, d.visit], V, M); C.visitOpen = keep; return; }
  if (!V.noFlush && C.draft) { const d = C.draft; C.draft = null; press(st, w, ['set', d.id, d.key, d.val, d.visit], V, M); }
  if (!(k === 'set' && a.length === 5)) C.visitOpen = false; // 다른 것을 누르면 그 칸의 한 번 들어옴이 끝남 // 고침 후보: 다른 줄을 적기 전에 치던 값을 먼저 적음
  if (k === 'tab') { // Tab: 초점이 [내보내기]에 있으면 다음 단추로. [폴더 열기]는 끝난 내보내기가 보일 때만 있음
    if (C.focus === 'export') { const has = SN[C.sid].exports.some((e) => e.files); C.focus = (has || !V.tabByReply) ? 'reveal' : 'undo'; }
    return;
  }
  if (k === 'bump') { const sp = shownSpec(C, id); if (!sp) return; return press(st, w, ['set', id, 'thin', sp.thin + 1], V, M); } // 숫자 칸의 위 화살표: 보이던 값 + 1
  if (k === 'dpiapply') { if (!V.applyShown) return; const sp = shownSpec(C, id); if (!sp) return; return press(st, w, ['scale', id, sp.scale], V, M); } // 치지 않고 [적용]: 칸에 보이던 값
  // -- 화면 안에서 끝나는 누름(줄 없음) --
  if (k === 'view') { if (shownList(C).includes(id)) { C.cur = id; C.sel = null; C.klog.push('view:' + id); } else C.klog.push('view:' + id + ':-'); return; }
  if (k === 'sort') { C.sort = !C.sort; return; }
  if (k === 'sel') { C.rowCur = a[2]; trySelect(C, id, a[2]); return; }
  if (k === 'down') { // 표의 화살표: 보이는 차례의 다음 줄
    const pid = shownPhoto(C); if (pid === null || C.rowCur === null) return;
    const ord = shownOrder(C, pid, V); const at = ord.indexOf(C.rowCur); const to = Math.min(ord.length - 1, at + 1);
    C.rowCur = ord[to]; C.sel = null; trySelect(C, pid, ord[to]); return;
  }
  if (k === 'enter') { // 초점이 있는 단추를 누름
    if (C.focus === 'export') return press(st, w, ['export'], V, M);
    if (C.focus === 'reveal') { const ex = SN[C.sid].exports.filter((e) => e.files); if (!ex.length) { C.klog.push('enter:reveal:-'); return; } return press(st, w, ['reveal', ex[ex.length - 1].n], V, M); }
    if (C.focus === 'undo') { st.S.misapply++; return press(st, w, ['undo', '@'], V, M); } // 변종 tabByReply 에서만 옴: 같은 키가 다른 단추에 감
    return;
  }
  // -- 줄이 되는 누름 --
  let c = a;
  if (k === 'del' || k === 'incl') { if (!C.sel) return; c = [k, C.sel.img, C.sel.akey, C.sel.label]; C.sel = null; }
  else if (k !== 'export' && k !== 'reveal' && !V.selByReply) C.sel = null; // 고른 것은 내 누름으로만 풀림
  if (k === 'export') C.focus = 'export'; // 초점은 누를 때만 옮김
  if ((k === 'minarea' || k === 'folder') && !SN[C.sid].imgs[id]) return;
  if (k === 'minarea') c = ['minarea', id, unitOf(shownSpec(C, id)), a[2]]; // 본 단위를 실음
  if (k === 'usecur') { const ak = V.selOnlyClear ? (tableClear(C, id) ? SN[C.sid].imgs[id].ak : null) : C.shown[id]; if (!ak) { C.klog.push('usecur:-'); return; } c = ['usecur', id, ak, 'T(' + ak + ')']; } // 미리 채움은 맑은 표에서만 보임
  if (k === 'retry') { const im = SN[C.sid].imgs[id]; if (!im || im.res !== 'err' || C.tail.some((l) => DIRTY.has(l.c[0]))) { C.klog.push('retry:-'); return; } c = ['retry', id, im.ak, im.att]; } // 단추는 실패 글에만 있음
  if (k === 'folder') c = ['folder', id, shownSpec(C, id).scale]; // 본 축척 값을 실음
  if (k === 'remove' && shownPhoto(C) === id) { const L0 = shownList(C), at = L0.indexOf(id), L = L0.filter((x) => x !== id); C.cur = V.neighborNext ? (L0[at + 1] || L0[at - 1] || null) : V.neighborFirst ? (L[0] || null) : (L0[at - 1] || L0[at + 1] || null); } // v2(L04): 위 사진, 없으면 아래 사진 // 누를 때 옆 사진으로
  if (V.clientGate && (k === 'undo' || k === 'redo')) { // 옛 방식: 받은 답으로 보낼지를 정함
    const im = SN[C.sid].imgs[id]; if (!im || !(k === 'undo' ? im.ud : im.rd)) return;
  }
  if (V.toggleFromShown && k === 'flip') { const sp = shownSpec(C, id); if (!sp) return; c = ['set', id, a[2], 1 - sp[a[2]]]; }
  const ln = { n: ++C.n, c };
  if (V.ovResend && c[1] && c[0] !== 'undo' && c[0] !== 'redo' && SN[C.sid].imgs[c[1]]) { const sp = shownSpec(C, c[1]); if (sp) ln.ov = { img: c[1], spec: sp }; }
  C.tail.push(ln); C.journal.push(w + '#' + ln.n + ':' + c.join(','));
  sendReq(st, w, V, M, false);
}
function recv(st, m, V, M) {
  const C = st.C[m.w];
  if (V.oneAtATime) C.busy = false;
  if (C.fenced) return;
  if (m.fenced) { C.fenced = true; C.fLast = m.last; C.tail = []; C.sel = null; return; }
  C.att = true;
  const ns = SN[m.sid];
  if (C.sid === null || V.lastArrival || ns.ver > SN[C.sid].ver) { // 번호가 가장 큰 장만
    const old = C.sid === null ? null : SN[C.sid];
    C.sid = m.sid;
    if (V.selByReply && C.sel) { const im = ns.imgs[C.sel.img]; if (!im || im.ak !== C.sel.akey) C.sel = null; }
    if (V.openAutoNav && old) for (const id of IDS) if (ns.imgs[id] && !old.imgs[id]) C.cur = id; // 옛 방식: 답이 보는 사진을 바꿈
    if (V.focusByReply && ns.exports.some((e) => e.files)) C.focus = 'reveal'; // 옛 방식: 답이 초점을 옮김
  }
  takeBlobs(C); refreshShown(C); // 표·윤곽 덩어리는 (사진, 표 이름)으로 받아 화면이 간직함
  const acked = SN[C.sid].acked;
  C.tail = C.tail.filter((l) => l.n > acked);
  if (V.noteByReply && m.res) { if (m.res.text) C.cnote[m.res.slot] = m.res.text; else delete C.cnote[m.res.slot]; }
  if (V.oneAtATime && C.tail.length) sendReq(st, m.w, V, M, false);
}
function visible(st, w, V) {
  const C = st.C[w];
  if (C.fenced) return { fenced: true, last: C.fLast };
  if (C.sid === null) return null;
  const sn = SN[C.sid];
  let sel = null;
  if (C.sel) { const im = sn.imgs[C.sel.img]; if (im && im.ak === C.sel.akey) sel = C.sel.img + ':' + C.sel.label; }
  const pidv = shownPhoto(C); let order = null;
  if (pidv && sn.imgs[pidv]) order = V.storedOrder ? C.order : shownOrder(C, pidv, V);
  const clear = IDS.filter((x) => tableClear(C, x)).join('');
  return { shown: IDS.map((x) => C.shown[x] || null), draft: C.draft, cur: pidv, focus: C.focus, sort: C.sort, order, clear, imgs: sn.imgs, notes: V.noteByReply ? C.cnote : sn.notes, exports: sn.exports, revealed: sn.revealed, sel };
}

// ---- 탐색 ----
// 대본 항목: ['@W2', …] 는 그 창에서, 없으면 W1. 기다림: ['wait', img] 표가 맑을 때까지, ['waiterr', img] 실패 글이 보일 때까지,
// ['waitexp'] 끝난 내보내기가 보일 때까지, ['ready'] 창이 붙을 때까지. ['touch', img] 는 누름이 아니라 원본 파일이 바뀌는 바깥 사건.
function explore(script, V, M, cap) {
  V = V || {}; cap = cap || 600000;
  const env0 = { file: { A: 1, B: 1, C: 1 } };
  const st0 = { env: env0, S: newServer(env0), C: {}, net: [], pc: 0, loss: M.loss || 0, fp: M.fp || 0, ev: M.ev || 0 };
  for (const k0 of Object.keys(V0)) delete V0[k0]; Object.assign(V0, V);
  st0.C.W1 = newClient('W1', intern(snapshot(st0.S))); takeBlobs(st0.C.W1); refreshShown(st0.C.W1);
  if (script.some((a) => a[0] === '@W2')) st0.C.W2 = newClient('W2', null);
  const seen = new Set(), stack = [st0];
  const finals = new Map(), byLog = new Map(), byK = new Map(); let ends = 0, stuck = 0, stuckEx = null, capped = false, badLog = 0, badLogEx = null, misapply = 0;
  const key = (st) => { st.net.sort((x, y) => (JSON.stringify(x) < JSON.stringify(y) ? -1 : 1)); return crypto.createHash('md5').update(JSON.stringify(st)).digest('base64'); };
  seen.add(key(st0));
  const t0 = Date.now();
  while (stack.length) {
    const st = stack.pop();
    const nexts = [];
    const fork = (fn) => { const n = clone(st); fn(n); nexts.push(n); };
    // 1. 사용자 동작(과 바깥 사건)
    if (st.pc < script.length) {
      let a = script[st.pc], w = 'W1';
      if (a[0] === '@W2') { w = 'W2'; a = a.slice(1); }
      const C = st.C[w];
      const pg = C.sid === null ? null : SN[C.sid];
      if (a[0] === 'wait') { if (C.fenced || tableClear(C, a[1])) fork((n) => { n.pc++; }); }
      else if (a[0] === 'waiterr') { if (C.fenced || (pg && pg.imgs[a[1]] && pg.imgs[a[1]].res === 'err' && !C.tail.length)) fork((n) => { n.pc++; }); }
      else if (a[0] === 'waitexp') { if (C.fenced || (pg && pg.exports.some((e) => e.files) && !C.tail.length)) fork((n) => { n.pc++; }); }
      else if (a[0] === 'ready') { if (C.att || C.fenced) fork((n) => { n.pc++; }); }
      else if (a[0] === 'waitack') { if (C.fenced || (C.att && !C.tail.length)) fork((n) => { n.pc++; }); }
      else if (a[0] === 'touch') fork((n) => { n.pc++; n.env.file[a[1]]++; });
      else if (a[0] === 'dlg') fork((n) => { n.pc++; n.dlg = (n.dlg || []).concat([a[1]]); }); // 사용자가 파일 고르기 창에서 [열기]를 누름: 서버가 곧 적용
      else fork((n) => { n.pc++; press(n, w, a, V, M); });
    }
    // 2. 요청·답이 닿음 / 잃음
    for (let i = 0; i < st.net.length; i++) {
      if (i > 0 && JSON.stringify(st.net[i]) === JSON.stringify(st.net[i - 1])) continue;
      fork((n) => { const m = n.net.splice(i, 1)[0]; if (m.t === 'req') n.net.push(serve(n.S, m, V, n.env)); else recv(n, m, V, M); });
      if (st.loss > 0) fork((n) => { const m = n.net.splice(i, 1)[0]; n.loss--; if (m.t === 'rsp' && V.oneAtATime) n.C[m.w].busy = false; });
    }
    // 2-1. 파일 고르기 창의 열기가 서버에 적용됨 / 숫자 칸의 0.5초가 지남(치는 빠르기)
    if (st.dlg && st.dlg.length) fork((n) => { const id = n.dlg.shift(); dialogOpen(n.S, id); });
    for (const w of Object.keys(st.C)) if (st.C[w].draft && !V.noTimer) fork((n) => press(n, w, ['timer'], V, M));
    // 3. 계산 하나가 끝남
    const items = computeItems(st.S, st.env);
    for (let i = 0; i < items.length; i++) fork((n) => computeDo(n.S, computeItems(n.S, n.env)[i], V, n.env));
    // 3-1. 결과 기억을 잊음(잊음 한도): 아무 결과나, 아무 때나
    if (st.ev > 0) {
      const live = new Set();
      for (const id of IDS) { const im = st.S.imgs[id]; if (im.present && im.anchor) live.add(akeyOf(id, im)); }
      for (const e of st.S.exports) if (!e.files && e.snap) for (const x of e.snap) if (x.key) live.add(x.key);
      for (const k2 of live) if (st.S.cache[k2]) fork((n) => { n.ev--; delete n.S.cache[k2]; n.S.ver++; });
    }
    // 4. 물음(때가 되면 다시 보냄): 그 창의 것이 오가는 중이 아니고 아직 받을 것이 남았을 때. 덤 물음(fp)은 아무 때나.
    for (const w of Object.keys(st.C)) {
      const C = st.C[w]; if (C.fenced || !C.want) continue;
      const inflight = st.net.some((m) => m.w === w);
      const behind = !C.att || C.tail.length > 0 || st.S.wid !== w || SN[C.sid].ver < st.S.ver || items.length > 0;
      if (!inflight && behind) fork((n) => sendReq(n, w, V, M, true));
      else if (st.fp > 0 && C.att) fork((n) => { n.fp--; sendReq(n, w, V, M, true); });
    }
    if (!nexts.length) {
      const done = st.pc === script.length;
      if (!done) { stuck++; if (!stuckEx) stuckEx = { pc: st.pc, step: script[st.pc] }; continue; }
      ends++;
      misapply += st.S.misapply;
      const vis = {}; for (const w of Object.keys(st.C)) vis[w] = visible(st, w, V);
      const fk = JSON.stringify(vis), lk = JSON.stringify(st.S.log);
      finals.set(fk, (finals.get(fk) || 0) + 1);
      if (!byLog.has(lk)) byLog.set(lk, new Set()); byLog.get(lk).add(fk);
      const kk = JSON.stringify([st.S.log, Object.keys(st.C).map((w) => st.C[w].klog)]);
      if (!byK.has(kk)) byK.set(kk, new Set()); byK.get(kk).add(fk);
      // 서버가 적용한 열 = 그 창이 누른 기록의 앞머리(내용까지)인지
      for (const w of Object.keys(st.C)) {
        const mine = st.S.log.filter((x) => x.startsWith(w + '#')), j = st.C[w].journal;
        const lim = st.C[w].fenced ? st.C[w].fLast : j.length;
        if (JSON.stringify(mine) !== JSON.stringify(j.slice(0, lim))) { badLog++; if (!badLogEx) badLogEx = { w, applied: mine, pressed: j }; }
      }
      continue;
    }
    for (const n of nexts) { const k2 = key(n); if (!seen.has(k2)) { seen.add(k2); stack.push(n); } }
    if (seen.size > cap) { capped = true; break; }
  }
  let fnOfLog = true; for (const s of byLog.values()) if (s.size > 1) fnOfLog = false;
  let fnOfK = true; for (const s of byK.values()) if (s.size > 1) fnOfK = false;
  return { states: seen.size, ends, finals: finals.size, logs: byLog.size, fnOfLog, fnOfK, ks: byK.size, stuck, stuckEx, badLog, badLogEx, misapply, capped, ms: Date.now() - t0, finalList: [...finals.keys()] };
}
module.exports = { explore, SN };
