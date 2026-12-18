'use strict';
/* 배선 시험 도구(PLAN 10장 (ㄷ)): app.js 의 해석기 함수를 글 그대로 떼어 규칙(sync.js)·서버 모형(server_rules.js)과 함께 돌립니다.
   설계 기록의 기준 구현(model2/wire.js)과 걸음(model2/probes/v2_lib.js·v2_wiring.js)을 진짜 app.js 로 옮긴 것입니다.

   - 떼어 쓰는 것(REAL): runSync·syncExec·syncNote·실행기(fetchInfo·loadImage·sendAnalysis·sendScale·followAnalysis·showView)·
     adoptInfo·pendingScaleOf·rereadActions·clearErrorOf·selectImage·removeImage·editRequest·sendEdit·applyEdit·onListAnswer·listTicket·refreshList·
     pollList·connectionBack·setError·clearError·reportError·debounce 등. 창 하나마다 새로 묶어 따로 둡니다(state 가 창마다 하나).
   - 가짜(FAKES): 화면을 그리는 함수(render*·toast·announce·setScaleError·applyState·loadResult 등)는 불린 차례와 인자만 적습니다.
     request 는 모형 서버로 가는 '가는 중' 목록(W.net)에 넣고, 걸음(srv·rcv·lose)이 정한 차례에 답합니다. followJob 은 읽기 작업이면
     바로 끝나고, 분석 작업이면 end() 가 끝을 알릴 때까지 기다립니다. setTimeout 은 창마다의 가짜(0.5초 기다림은 timer() 가 울림).
   - 옛 배선 흉내(APP_VARIANTS)는 app.js 의 글을 바꿔 만듭니다(찾는 글이 꼭 한 번 있어야 함). 규칙 변종(SYNC_VARIANTS)은 sync.js 의
     글을 바꾼 사본입니다(mutants.js 의 것은 그대로 쓰고, 설계 기록의 깃발 셋은 여기서 같은 뜻으로 글을 바꿈).
   - 경우(CASES): 설계 기록의 21경우(F1·F1b·F4·F4b·F5·F5d·F5s·F6·F8·F9가·나·다·F11, 변종·흉내 포함)와 D4·D5·D6 의 배선 쪽(각각
     바꾸지 않은 규칙과 그 구멍을 되돌린 변종). 경우마다 '어긋나야 하는 변종·흉내'는 같은 걸음에서 다른 끝을 내야 맞음입니다.
   - 늘 보는 것: 규칙이 0.5초를 기다리는 사진(waitOf)과 화면의 0.5초 타이머(numberWaiting)가 같음, console.error 가 없음,
     처리되지 않은 약속 거절이 없음.

   쓰는 법: node tools/sync_model/wiring.js [--json] [-v 경우 이름 앞부분]
     경우마다 JSON 한 줄, 끝에 '모두 맞음: true|false (맞은 수/전체)'. --json 이면 끝에 {"summary": …} 한 줄. 모두 맞으면 종료 코드 0 */
const fs = require('fs');
const os = require('os');
const path = require('path');
const Rules = require('./rules.js');
const Mutants = require('./mutants.js');

const Server = Rules.server();
const toWire = Rules.toWire;
const APP_PATH = path.resolve(__dirname, '..', '..', 'plantimg', 'app', 'static', 'app.js');
const clone = (x) => (x === undefined ? undefined : JSON.parse(JSON.stringify(x)));

/* app.js 에서 글 그대로 떼어 쓰는 함수 */
const REAL = ['syncShape', 'runSync', 'renderSync', 'syncTimer', 'waitNumber', 'syncExec', 'syncNote', 'clearErrorOf', 'settled',
  'replyOf', 'requestReply', 'syncError', 'syncState', 'fetchInfo', 'sendAnalysis', 'sendScale', 'followAnalysis', 'showView', 'sayDone',
  'loadImage', 'selectImage', 'rereadImage', 'removeImage', 'editRequest', 'sendEdit', 'applyEdit', 'listTicket', 'onListAnswer', 'refreshList', 'pollList',
  'connectionBack', 'adoptInfo', 'pendingScaleOf', 'rereadActions', 'setError', 'clearError', 'reportError', 'debounce',
  'cancelDebounce', 'numberWaiting', 'dropExportAfter', 'unsentImages', 'imageBrief', 'isBusy', 'analysisRunning', 'renderWaiting',
  'unsentKey',
  // 재수정 2차(2026-12-12): 보던 사진을 빼는 중의 '빠짐'(R1-01), dpi 칸 맞추기(R1-03)
  'goneCurrent', 'renderDpiField', 'takeDpiSync',
  // 재수정 3차(2026-12-12): 빼기도 규칙의 줄 명령(실행기 sendRemove). 내보내기 요청의 답을 규칙에 알림(exported)
  'sendRemove', 'putScale', 'takeScaleWaiter', 'settleScaleWaiters',
  // 재수정 6차(2026-12-12): 재수정 4·5차의 내보내기 울타리·잠금(exportFenceOn·exportLocked·syncExportFence·exportLockOn·openLocked)은
  // 없앴습니다. 내보내기 예약(sendExport 가 서버 모형의 exportReserve 로 감), cap(sendCap), [같은 폴더에 적용](sendFolder)을 진짜로 씀
  'sendExport', 'sendCap', 'sendFolder', 'takeLastExport', 'exportSerial', 'startExport', 'applyScaleToFolder', 'clientQuery',
  // 재수정 7차(2026-12-18): 오류 글 자리의 주인(가장 나중에 보낸 요청이 정함)
  'slotReply', 'slotWipe'];
const CONSTS = ['POLL_MS', 'NUMBER_WAIT_MS', 'PING_MS', 'PING_LOST_MS'];

/* 화면 함수의 가짜. 창의 state 를 쓰는 것이 있어 묶음 안에 글로 둡니다 */
const FAKES = `
  function $(id) { return env.el(id); }
  function renderView() {}
  function renderScale() {
    const info = state.info;
    if (!info) { return; }
    const pending = pendingScaleOf(info);
    renderDpiField(info.id, pending ? pending.scale : info.scale);   // 진짜 renderScale 이 dpi 칸에 하는 일(R1-03)
  }
  function dpiText(scale) { return scale === null || scale === undefined ? '' : String(scale); }   // 모형의 축척은 낱말
  function renderSettings() {}
  function renderFileList() { state.unsentShown = unsentKey(); }
  function restoreFocus() {}
  function renderAll() { renderScale(); }
  function renderNotices() {}
  function openInspectorForNotice() {}
  function updateActions() {}
  function updateTableChrome() {}
  function renderSummary() {}
  function renderSelected() {}
  function applySelection(next, opts) {                              // 진짜 applySelection 이 규칙 쪽에서 보이는 일(고른 물체를 바꿈)
    state.selection = next;
    if (opts && opts.anchor !== undefined) { state.anchor = opts.anchor; }
    if (opts && opts.cursor !== undefined) { state.cursor = opts.cursor; }
  }
  function applyUserExcluded() {}
  function leaveRuler() {}
  function setFileCursor() {}
  function focusPathInput() {}
  function schedulePing() {}
  function viewerCall(name, arg) { env.calls.push(['viewerCall', name, arg && arg.id ? arg.id : null]); }
  function busyBegin(key) { state.busy.add(key); }
  function busyEnd(key) { state.busy.delete(key); }
  function setProgress(key, text) { env.calls.push(['setProgress', key]); }
  function clearProgress(key) { env.calls.push(['clearProgress', key]); }
  function toast(text) { env.toasts.push(text); }
  function hideToast(texts) { env.calls.push(['hideToast', texts]); }
  function announce(text) { env.said.push(text); }
  function setScaleError(e) { env.scaleErrors.push(e ? e.code || null : null); }
  function setNote(source, item) { env.calls.push(['setNote', source, item && item.message]); }
  function clearNote(source) { env.calls.push(['clearNote', source]); }
  function dropRereadAction(id) { env.calls.push(['dropRereadAction', id]); }
  function noObjectsText() { return '물체를 찾지 못했습니다.'; }
  function manualDraftValue() { return env.draft; }
  function applyState(st) {
    state.recipe = st.recipe || state.recipe;
    state.images = st.images || [];
    env.listDraws += 1;
  }
  function dropResult() { state.result = null; }
  async function loadResult() {
    const id = state.currentId;
    if (env.holdResult) { await new Promise((ok) => env.held.push(ok)); }   // 결과 받기를 붙잡음(R1-03 경우)
    state.result = {image_id: id, version: state.info ? state.info.version : 0, rows: new Array(env.rowsOf(id)).fill(0)};
  }
  function followJob(jobId, key) { return env.followJob(jobId, key); }
  function request(method, url, body, options) {
    // 진짜 request 처럼 화면 이름을 실은 바꾸는 요청에 보낸 차례를 붙이고, 보낸 쪽이 달라면(stamp) 알려 줍니다(재수정 7차: slotReply)
    if (body && typeof body === 'object' && !Array.isArray(body) && typeof body.client === 'string' && method !== 'GET') {
      state.cseq += 1;
      if (options && options.stamp) { options.stamp.n = state.cseq; }
    }
    return env.request(method, url, body, options);
  }
  function leftOutItems(list) { return (list || []).map((x) => String(x.id || x)); }
  function skippedItems(list) { return (list || []).map((x) => String(x.id || x)); }
  function renderExport() { env.calls.push(['renderExport', state.lastExport ? state.lastExport.export_id : null]); }
  function isNumber(x) { return typeof x === 'number' && isFinite(x); }
  function exportFailed(error) { env.exportFails.push(error.code || null); env.calls.push(['exportFailed', error.code || null]); }
  function clone(x) { return x === undefined ? undefined : JSON.parse(JSON.stringify(x)); }
`;
const FAKE_NAMES = (FAKES.match(/function (\w+)\(/g) || []).map((s) => s.slice(9, -1));

/* ── app.js 글 다루기 ── */

/** 꼭 한 번 있는 글을 바꿉니다(없거나 둘 이상이면 던짐) */
function replaceOnce(text, find, replace, what) {
  const n = text.split(find).length - 1;
  if (n !== 1) { throw new Error(what + ': 바꿀 글자가 ' + n + '번 있음(1번이어야 함): ' + JSON.stringify(find.slice(0, 80))); }
  return text.replace(find, () => replace);
}

/** '  function 이름(' 또는 '  async function 이름(' 부터 두 칸 들여 쓴 닫는 괄호까지(시험의 js_any_function 과 같은 규칙) */
function fnText(text, name) {
  const re = new RegExp('\\n  (?:async )?function ' + name + '\\(', 'g');
  const all = text.match(re) || [];
  if (all.length !== 1) { throw new Error('app.js 에 함수 ' + name + ' 가 ' + all.length + '개'); }
  const start = text.search(new RegExp('\\n  (?:async )?function ' + name + '\\(')) + 1;
  const end = text.indexOf('\n  }\n', start) + '\n  }\n'.length;
  return text.slice(start, end);
}
function blockText(text, head) {
  const start = text.indexOf('\n' + head) + 1;
  if (start <= 0) { throw new Error('app.js 에 ' + head + ' 가 없음'); }
  const end = text.indexOf('\n  };\n', start) + '\n  };\n'.length;
  return text.slice(start, end);
}
function classText(text, name) {
  const start = text.indexOf('\n  class ' + name + ' extends') + 1;
  if (start <= 0) { throw new Error('app.js 에 class ' + name + ' 가 없음'); }
  const lineEnd = text.indexOf('\n', start);
  if (text.slice(start, lineEnd).trim().endsWith('{}')) { return text.slice(start, lineEnd + 1); }
  return text.slice(start, text.indexOf('\n  }\n', start) + '\n  }\n'.length);
}
function constLine(text, name) {
  const m = text.match(new RegExp('\\n  const ' + name + ' = [^;]+;'));
  if (!m) { throw new Error('app.js 에 const ' + name + ' 가 없음'); }
  return m[0].slice(1);
}

/** 창 하나를 만드는 함수(env → 그 창의 해석기). app.js 글에서 한 번 짓고 창마다 부릅니다 */
function buildUi(appText) {
  for (const n of REAL) { if (FAKE_NAMES.indexOf(n) >= 0) { throw new Error('가짜와 떼어 쓰는 함수가 겹침: ' + n); } }
  const parts = ["'use strict';",
    'const PlantimgSync = env.Sync;', 'const document = env.document;', 'const console = env.console;',
    'const setTimeout = env.setTimeout;', 'const clearTimeout = env.clearTimeout;',
    'let toastTimer = null;', 'let pingTimer = null;', 'let viewer = null;', 'const timers = new Map();'];
  for (const c of CONSTS) { parts.push(constLine(appText, c)); }
  parts.push(blockText(appText, '  const TEXT = {'));
  parts.push(classText(appText, 'ApiError'));
  parts.push(classText(appText, 'NetworkError'));
  parts.push(blockText(appText, '  const state = {'));
  parts.push(FAKES);
  for (const n of REAL) { parts.push(fnText(appText, n)); }
  parts.push('return {state: state, timers: timers, ApiError: ApiError, NetworkError: NetworkError, runSync: runSync, '
    + 'selectImage: selectImage, removeImage: removeImage, editRequest: editRequest, pollList: pollList, refreshList: refreshList, '
    + 'onListAnswer: onListAnswer, listTicket: listTicket, connectionBack: connectionBack, pendingScaleOf: pendingScaleOf, '
    + 'numberWaiting: numberWaiting, syncState: syncState, putScale: putScale, startExport: startExport, '
    + 'applyScaleToFolder: applyScaleToFolder};');
  // eslint-disable-next-line no-new-func
  return new Function('env', parts.join('\n'));
}

/* ── 변종과 흉내 ── */

/* 옛 배선 흉내(app.js 의 글을 바꿈). two-gates: 1판 배선처럼 사진 정보 답을 받은 곳에서 adoptInfo 를 한 번 더 부름.
   dedupe: 1판 배선처럼 목록 전체 rev 가 지난번과 같으면 규칙에 넣지 않음(넣을 때도 rev·표 없이).
   unsentOnly: 단계 5 첫 배선처럼 '내보내지 않았습니다' 글을 규칙의 unsent(작업이 도는 사진은 뺌)만 보고 지움 */
const APP_VARIANTS = {
  'two-gates': [{ find: "    const cmds = runSync({t: 'reply', req: cmd, res: res});\n    await settled(cmds);\n    if (cmds.some(",
    replace: "    const cmds = runSync({t: 'reply', req: cmd, res: res});\n    if (res.http === 200) { adoptInfo(res); }\n"
      + '    await settled(cmds);\n    if (cmds.some(' }],
  dedupe: [{ find: "    return runSync({t: 'tick', revs: revs, rev: answer.rev, tag: ticket});",
    replace: '    if (state.lastListRev === answer.rev) { return []; }\n    state.lastListRev = answer.rev;\n'
      + "    return runSync({t: 'tick', revs: revs});" }],
  unsentOnly: [{ find: '    if (!unsentImages().length && !state.images.some((img) => PlantimgSync.overlayOf(state.sync, img.id) !== null)) {',
    replace: '    if (!unsentImages().length) {' }],
  // dropNoHide(재수정 1차 func-8 의 A07): 이어 내보내기를 그만둬도 '끝나면 이어서 내보냅니다' 알림을 거두지 않음
  dropNoHide: [{ find: '    hideToast([TEXT.exportAfterAnalysis, TEXT.exportAfterRunning, TEXT.exportAfterLine]);\n', replace: '' }],
  // 재수정 2차(2026-12-12)에서 고친 줄을 되돌린 흉내
  // goneFirstClears(R1-01): 내가 빼는 중인 보던 사진의 '빠짐'이 빼기의 답보다 먼저 닿으면 그 자리에서 화면을 비우고 '다른 창에서 뺐을 수
  // 있습니다' 글을 띄움(빼기의 답에서는 보던 사진이 아니었던 것이 되어 다음 사진으로 옮기지 않음)
  goneFirstClears: [{ find: '      if (cmd.id === state.currentId && state.removing === cmd.id) {',
    replace: '      if (false) {' }],
  // editDrop(R1-06 의 화면 쪽): 앞 편집의 답을 기다리는 동안의 물체 빼기·되살리기를 말없이 버림
  editDrop: [{ find: "    const kind = path === '/undo' ? 'undo' : (path === '/redo' ? 'redo' : 'edit');\n",
    replace: "    const kind = path === '/undo' ? 'undo' : (path === '/redo' ? 'redo' : 'edit');\n"
      + "    if (kind === 'edit' && isBusy('edit')) {\n      return null;\n    }\n" }],
  // dpiSyncAny(R1-03): 방금 적용한 값의 표시를 값에 묶지 않음(예전의 참·거짓처럼 그 사진의 어느 값을 그리든 한 번 칸을 맞춤)
  dpiSyncAny: [{ find: '    if (sync.text !== text) {\n      return false;\n    }\n', replace: '' }],
  // scaleFirstAnswer(R1-04 의 화면 쪽): 판 번호 충돌로 규칙이 다시 보낸 축척의 답을 보지 않고 첫 답(409)으로 끝냄
  scaleFirstAnswer: [{ find: '    if (again && again.done) {\n', replace: '    if (false) {\n' }],
  // 재수정 3차(2026-12-12)에서 고친 줄을 되돌린 흉내
  // queuedScaleDrop(R2-01 의 화면 쪽): 줄에 섰다가 나간 축척의 답을 누른 곳(자로 정하기의 [적용])에 넘기지 않음
  queuedScaleDrop: [{ find: '        if (cmd.ctx && cmd.ctx.queued) {\n          takeScaleWaiter(cmd);\n        }\n', replace: '' }],
  // infoWrite(R2-03): 편집의 답으로 보이는 사진 정보의 판 번호를 직접 고침(예전 applyEdit 의 state.info.version = …)
  infoWrite: [{ find: '    state.version = Math.max(state.version, answer.version);\n',
    replace: '    state.version = Math.max(state.version, answer.version);\n    state.info.version = answer.version;\n' }],
  // keepSelection(R2-07): 그 장이 가리키는 분석이 바뀌어도 표에서 고른 물체를 비우지 않음
  keepSelection: [{ find: '      if (changed && state.selection.size) {\n', replace: '      if (false) {\n' }],
  // [재수정 6차] 재수정 4·5차의 흉내 removeLocked(R3-05)·fenceHidden(R4-04)은 그 잠금을 없애 지웠습니다(찾을 글이 없음)
  // 재수정 6차(2026-12-12)에서 고친 줄을 되돌린 흉내
  // exportOnce(R4-04): 내보내는 중에 누른 [내보내기]·Ctrl+S 를 받지 않음(재수정 4·5차처럼 'export' 바쁨이면 글만 띄움)
  exportOnce: [{ find: "  function startExport(imageIds, definition) {\n    const payload",
    replace: "  function startExport(imageIds, definition) {\n    if (isBusy('export')) {\n      toast(TEXT.exportBusy);\n      return;\n    }\n    const payload" }],
  // olderErr(R5-01 의 화면 쪽): 앞서 누른 내보내기의 오류 글을 다시 누른 뒤에 닿아도 띄움
  olderErr: [{ find: "        } else if (latest()) {\n          exportFailed(error);\n        }\n",
    replace: "        } else {\n          exportFailed(error);\n        }\n" }],
  // lastAny(R5-01 의 화면 쪽): 마지막 내보내기 기록을 답이 닿은 차례대로 바꿈(서버가 끝낸 차례를 보지 않음)
  lastAny: [{ find: "    if (!record || (state.lastExport && exportSerial(record) < exportSerial(state.lastExport))) {\n",
    replace: "    if (!record) {\n" }],
  // edit404Err(R4-06): 편집·되돌리기의 404 not_found_image 에도 오류 글을 띄움(예전 applyEdit)
  // [재수정 7차] 그 줄에 '되돌릴 것 없음·edit_stale 은 조용히(quiet)'가 붙었습니다. 흉내는 404 만 다시 띄웁니다
  // [재수정 7차, 2026-12-18] 그 조건에 '끊김이 아님'과 오류 글 자리의 주인(slotReply)이 붙어 두 줄이 되었습니다. 흉내는 예전처럼 404 만 다시 띄움
  edit404Err: [{ find: "      if (!quiet && !(e instanceof NetworkError) && !(e instanceof ApiError && e.status === 404 && e.code === 'not_found_image')\n",
    replace: '      if (!quiet && !(e instanceof NetworkError)\n' }],
  // editLateClear(재수정 7차): 받아들여진 편집 답이 늘 편집 오류 글을 지움(예전 applyEdit 의 clearError('edit')). 앞서 누른 빼기의 답 200 이
  // 뒤에 누른 되돌리기의 거절 글보다 늦게 닿으면 그 글이 지워짐
  editLateClear: [{ find: "    if (slotReply('edit', true, stamp.n) === 'clear') {\n", replace: '    if (true) {\n' }],
  // scaleLateShow(재수정 7차): 축척 요청의 거절 글을 늘 띄움(예전 syncNote). 그 거절이 뒤에 누른 축척의 누름 뒤에 닿으면 글이 남고,
  // 누름 앞에 닿으면 그 누름이 지워 끝이 갈림
  scaleLateShow: [{ find: "        if (cmd.status && slotReply('scale', false, state.replyN) === 'show') {\n", replace: '        if (cmd.status) {\n' }],
  // removeLateShow(재수정 7차): 목록에서 빼기의 거절 글을 늘 띄움(예전 sendRemove). 그 거절이 뒤에 누른 다른 빼기의 누름 뒤에 닿으면 글이
  // 남고, 누름 앞에 닿으면 그 누름이 지워 끝이 갈림
  removeLateShow: [{ find: "      if (!(e instanceof NetworkError) && slotReply('remove', false, stamp.n) === 'show') {\n",
    replace: '      if (!(e instanceof NetworkError)) {\n' }],
};

/* 규칙 변종 가운데 mutants.js 에 없는 것(설계 기록 sync_core.js 의 깃발과 같은 뜻으로 글을 바꿈).
   reloadAny: 어느 물음의 답에 든 loaded 든 믿음. exportAll: 고른 사진만 내보낼 때도 고르지 않은 사진의 받지 않은 변경으로 막음.
   noRejectErr: 거절(400) 오류 글을 띄우되 규칙이 그 사진의 오류로 적어 두지 않음(그래서 다음 분석을 시작해도 지우라는 명령이 없음).
   mutants.js 의 같은 이름 변종(글을 아예 띄우지 않음)과 달리 설계 기록의 깃발 뜻을 따릅니다 */
const LOCAL_SYNC = {
  reloadAny: [{ find: 'const trusted = id === st.current && !st.loading && ctx.ld !== undefined && ctx.ld === st.loadSeq;',
    replace: 'const trusted = id === st.current && !st.loading;' }],
  exportAll: [{ find: '      if (im.gone || !im.snap || (ids && ids.indexOf(id) < 0)) { return false; }',
    replace: '      if (im.gone || !im.snap) { return false; }' }],
  // [재수정 7차] 거절 글에 status·code 를 함께 적게 되어 찾는 글을 두 줄에서 세 줄로 늘림
  noRejectErr: [{ find: "    pushErr(im, { job: null, rev: im.rev, mine: true, covered: false, need: r.seq, user: false, analyzed: r.analyzed, request: true, lost: lost,\n"
      + "      status: r.status, code: r.error && r.error.code ? r.error.code : null },\n"
      + "      { c: 'note', what: 'error', source: 'analyze-request', id: id, status: r.status, error: r.error }, out);",
    replace: "    out.push({ c: 'note', what: 'error', source: 'analyze-request', id: id, status: r.status, error: r.error });" }],
};
// 재수정 3차: noClone(R2-03, 규칙이 받아들인 장을 화면에 넘기는 장과 같은 물건으로 둠), noNothingCheck(R2-04, 되돌릴 것이 없어도 보냄),
// (toastRunning 은 재수정 6차에 지움)
LOCAL_SYNC.noClone = [{ find: '      im.snap = clone(snap);', replace: '      im.snap = snap;' }];
// [재수정 7차] 앞 답을 기다리는 동안(lineBusy)은 화면이 정하지 않고 보내므로 그 조건이 함께 붙었습니다
LOCAL_SYNC.noNothingCheck = [{ find: "    if (!lineBusy(st, st.current) && nothingToDo(im, ev.t)) { return; }", replace: '' }];
// [재수정 6차] toastRunning(R2-05)은 지웠습니다: 편집의 답만 기다리는 동안의 Ctrl+S 는 기다릴 것이 없어 알림을 띄우지 않으므로 다른 끝을 내지 않음
const FROM_MUTANTS = ['noReload', 'D4-noRewait', 'D5-noOpened', 'D6-anyAsk'];
const TMP_DIRS = [];

function loadSync(name) {
  if (!name) { return require(Rules.SYNC_PATH); }
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'plantimg-wiring-'));
  TMP_DIRS.push(dir);
  if (FROM_MUTANTS.indexOf(name) >= 0) {
    const m = Mutants.list().find((x) => x.name === name);
    if (!m) { throw new Error('mutants.js 에 변종 ' + name + ' 가 없음'); }
    return require(Mutants.apply(m, dir).rules);
  }
  let text = fs.readFileSync(Rules.SYNC_PATH, 'utf8');
  for (const e of LOCAL_SYNC[name]) { text = replaceOnce(text, e.find, e.replace, '규칙 변종 ' + name); }
  const file = path.join(dir, 'sync.js');
  fs.writeFileSync(file, text);
  return require(file);
}

const APP_TEXT = fs.readFileSync(APP_PATH, 'utf8');
/** app.js 의 TEXT 가운데 경우가 견주는 글(이어 내보내기 알림) */
const TEXTS = {};
for (const key of ['exportAfterRunning', 'exportAfterLine', 'exportAfterAnalysis', 'exportBusy']) {
  const m = APP_TEXT.match(new RegExp('\\n    ' + key + ": '([^']+)'"));
  if (!m) { throw new Error('app.js 의 TEXT 에 ' + key + ' 가 없음'); }
  TEXTS[key] = m[1];
}
const BUILT = {};
function uiMaker(mode) {
  if (!BUILT[mode || '']) {
    let text = APP_TEXT;
    for (const e of (mode ? APP_VARIANTS[mode] : [])) { text = replaceOnce(text, e.find, e.replace, '배선 흉내 ' + mode); }
    BUILT[mode || ''] = buildUi(text);
  }
  return BUILT[mode || ''];
}

/* ── 세계: 서버 모형, 가는 중인 것, 창들 ── */

function world(o) {
  const opts = Object.assign({ analyzedA: true, analyzedB: false, sync: '', mode: '' }, o || {});
  const S = Server.newServer({ sync: true, trackLoaded: true });
  Server.addImage(S, 'A', opts.analyzedA);
  Server.addImage(S, 'B', opts.analyzedB);
  return { S: S, Sync: loadSync(opts.sync), mode: opts.mode, uis: {}, net: [], log: [], n: 0, served: 0, loadJobs: { n: 0 },
    problems: [] };
}
function say(W, s) { W.n += 1; W.log.push(W.n + '. ' + s); }
function problem(W, s) { W.problems.push(s); say(W, '!! ' + s); }

function briefs(S) {
  return Object.keys(S.images).filter((id) => !S.images[id].removed).map((id) => {
    const img = S.images[id];
    return { id: id, name: id, rev: img.rev, version: img.version, status: Server.listStatus(img), busy: img.pending !== null };
  });
}
function listAnswer(S) { return { http: 200, rev: Server.listRev(S), images: briefs(S), recipe: clone(Rules.RECIPE) }; }

function parseUrl(method, url0) {
  // [재수정 6차 R5-02] GET 의 ?client=(서버가 창을 앎)는 떼고 봅니다(모형은 물음의 client 를 쓰지 않음)
  const url = String(url0).split('?')[0];
  if (url === '/api/state') { return { kind: 'list', id: '*' }; }
  if (url === '/api/export') { return { kind: 'export', id: '*' }; }
  if (url === '/api/export/capture') { return { kind: 'cap', id: '*' }; }
  const f = url.match(/^\/api\/images\/([^/]+)\/scale\/apply-folder$/);
  if (f) { return { kind: 'folder', id: decodeURIComponent(f[1]) }; }
  const m = url.match(/^\/api\/images\/([^/]+)(?:\/(analyze|scale|load|remove|undo|redo|edit))?$/);
  if (!m) { throw new Error('배선 시험이 모르는 요청: ' + method + ' ' + url); }
  return { kind: m[2] || 'info', id: decodeURIComponent(m[1]) };
}

/** 창 하나(app.js 해석기 묶음 하나)를 엽니다 */
function addUi(W, who) {
  const pending = new Map();
  let nextTimer = 1;
  const steps = [];
  const Sync = W.Sync;
  const el = { hidden: false, disabled: false, textContent: '', dataset: {}, focus() {}, scrollIntoView() {},
    querySelector() { return null; }, querySelectorAll() { return []; }, classList: { contains() { return false; } } };
  const dpiEl = Object.assign({}, el, { value: '' });                // dpi 칸만 따로(R1-03 경우가 그 값을 봄)
  const env = {
    Sync: Object.assign({}, Sync, { step(st, ev) { const out = Sync.step(st, ev); steps.push({ ev: ev, out: out }); return out; } }),
    document: { hidden: false, activeElement: null, body: { dataset: {} } },
    console: { error(e) { problem(W, who + ' console.error: ' + (e && e.stack ? e.stack.split('\n').slice(0, 3).join(' | ') : String(e))); },
      log() {}, warn() {} },
    setTimeout(fn) { const id = nextTimer; nextTimer += 1; pending.set(id, fn); return id; },
    clearTimeout(id) { pending.delete(id); },
    el(id) { return id === 'dpi-input' ? dpiEl : el; },
    dpiEl: dpiEl, holdResult: false, held: [],
    release() { const h = this.held.splice(0); for (const ok of h) { ok(); } },
    calls: [], toasts: [], said: [], scaleErrors: [], exports: [], exportFails: [], listDraws: 0, draft: 'V',
    rowsOf(id) { const img = W.S.images[id]; return img && img.done && img.done.n_rows ? img.done.n_rows : 0; },
    request(method, url, body, options) {
      const p = parseUrl(method, url);
      if (p.kind === 'cap' && body && body.image_id) { p.id = body.image_id; }
      if (p.kind === 'export') { this.exports.push(clone(body)); }          // 서버에 보낸 내보내기 예약(누른 차례)
      return new Promise((resolve, reject) => {
        W.net.push({ who: who, phase: 'req', kind: p.kind, id: p.id, body: body === undefined ? null : clone(body),
          opts: options || {}, resolve: resolve, reject: reject });
      });
    },
    followJob(jobId, key) {
      if (String(key).startsWith('export:')) {
        // 내보내기 작업: 서버 모형이 그 예약을 끝내면(S.exportsDone) drain·expEnd 가 끝을 줌
        return new Promise((resolve) => { W.net.push({ who: who, phase: 'poll', kind: 'expoll', id: '*', job: jobId, resolve: resolve }); });
      }
      if (key === 'load') {
        const d = W.loadJobs[jobId];
        return Promise.resolve({ status: d.state === 'error' ? 'error' : 'done', result: { notice: d.notice || '' }, error: d.error || null });
      }
      return new Promise((resolve) => {
        W.net.push({ who: who, phase: 'poll', kind: 'poll', id: W.S.jobs[jobId] ? W.S.jobs[jobId].image : null, job: jobId, resolve: resolve });
      });
    },
  };
  const u = uiMaker(W.mode)(env);
  u.env = env;
  u.timersPending = pending;
  u.steps = steps;
  u.who = who;
  u.state.sync = Sync.create(who, clone(Rules.RECIPE));
  W.uis[who] = u;
  u.onListAnswer(listAnswer(W.S), u.listTicket());    // 처음 연 화면의 목록(init 과 같은 길)
  return u;
}

/** 답·끝·타이머 뒤 화면의 약속 사슬이 다 돌 때까지 기다리고, 늘 보는 것을 봅니다 */
async function flush(W) {
  for (let i = 0; i < 3; i += 1) { await new Promise((r) => setImmediate(r)); }
  for (const who of Object.keys(W.uis)) {
    const u = W.uis[who];
    const w = W.Sync.waitOf(u.state.sync);
    const armed = u.timers.get('settings');
    if (w && !u.numberWaiting(w)) { problem(W, who + ': 규칙은 ' + w + ' 의 숫자를 기다리는데 0.5초 타이머가 없음'); }
    if (!w && armed) { problem(W, who + ': 규칙은 기다리지 않는데 0.5초 타이머가 걸려 있음'); }
  }
}

function match(m, sel) {
  if (sel.who && m.who !== sel.who) { return false; }
  if (sel.kind && m.kind !== sel.kind) { return false; }
  if (sel.id && m.id !== sel.id) { return false; }
  if (sel.seq !== undefined && !(m.body && m.body.seq === sel.seq)) { return false; }
  if (sel.tag !== undefined && m.tag !== sel.tag) { return false; }
  return true;
}
function find(W, phase, sel) {
  const i = W.net.findIndex((m) => m.phase === phase && match(m, sel));
  if (i < 0) {
    throw new Error('가는 중인 것 가운데 없음: ' + phase + ' ' + JSON.stringify(sel) + ' / 지금: '
      + JSON.stringify(W.net.map((m) => [m.who, m.phase, m.kind, m.id, m.tag || ''])));
  }
  return i;
}

/** 진짜 축척 본문(method·dpi …)을 모형의 축척 글자로 */
function scaleToken(body) {
  if (body.scale !== undefined) { return body.scale; }
  if (body.method === 'dpi') { return 'dpi:' + (body.dpi === undefined ? body.from : body.dpi); }
  return String(body.method);
}
function changedParts(a, b) {
  const out = [];
  if (!Server.sameScale(a.scale, b.scale)) { out.push('scale'); }
  if (a.aid !== b.aid || JSON.stringify(a.settings) !== JSON.stringify(b.settings)) { out.push('analysis'); }
  return out;
}
function serve(W, m) {
  const S = W.S;
  if (m.kind === 'list') { return listAnswer(S); }
  let r;
  const img = S.images[m.id];
  const before = img ? { scale: img.scale, aid: img.aid, settings: clone(img.settings) } : null;
  if (m.kind === 'analyze') { r = Server.analyze(S, m.id, m.body); if (r.status === 202) { S.jobs[r.job_id].by = m.who; } }
  else if (m.kind === 'scale') {
    r = Server.setScale(S, m.id, Object.assign({}, m.body, { scale: scaleToken(m.body) }));
    if (r.status === 200 && r.job_id) { S.jobs[r.job_id].by = m.who; }
  }
  else if (m.kind === 'info') { r = Server.info(S, m.id); }
  else if (m.kind === 'load') { r = Server.load(S, m.id, m.body); }
  else if (m.kind === 'remove') {
    r = Server.removeImage(S, m.id);
    if (r.status === 200 && W.nextOnRemove) { r.next_id = W.nextOnRemove; }   // 진짜 서버처럼 다음 사진을 알려 줌(R1-01 경우만)
  }
  else if (m.kind === 'undo') { r = Server.undo(S, m.id, m.body.base_version, m.body.client); }
  else if (m.kind === 'redo') { r = Server.redo(S, m.id, m.body.base_version, m.body.client); }
  else if (m.kind === 'edit') { r = Server.edit(S, m.id, m.body.base_version, m.body.client); }
  else if (m.kind === 'export') { r = Server.exportReserve(S, m.body); }
  else if (m.kind === 'cap') { r = Server.exportCapture(S, m.body); }
  else if (m.kind === 'folder') { r = Server.applyFolder(S, m.id, m.body); }
  else { throw new Error('모르는 요청 ' + m.kind); }
  if ((m.kind === 'undo' || m.kind === 'redo') && r.status === 200) { r.changed = changedParts(before, img); }
  if (m.kind === 'edit' && r.status === 200) { r.changed = ['exclusions']; }
  const w = toWire(r);
  // 같은 rev 의 장이라도 언제 받은 것인지 가릴 수 있게 받은 차례를 붙입니다(rev 가 덮지 않는 보이기 값 자리. D6)
  if (m.kind === 'info' && w.http === 200) { W.served += 1; w.served = W.served; }
  if (w.state && typeof w.state === 'object') { W.served += 1; w.state.served = W.served; }
  return w;
}
function desc(m) {
  const b = m.body || {};
  const parts = [];
  if (b.method !== undefined) { parts.push('method=' + b.method); }
  if (b.value !== undefined) { parts.push('value=' + b.value); }
  for (const k of Object.keys(b.settings || {})) { parts.push(k + '=' + b.settings[k]); }
  if (m.kind === 'scale') { parts.push('scale=' + scaleToken(b)); }
  if (b.reload) { parts.push('reload'); }
  if (b.seq !== undefined) { parts.push('seq ' + b.seq); }
  if (b.opened !== undefined) { parts.push('opened ' + b.opened); }
  return m.who + ' 의 ' + m.kind + '(' + m.id + (parts.length ? ', ' + parts.join(' ') : '') + ')';
}

/** 요청 하나가 서버에 닿음 */
function srv(W, sel, tag) {
  const m = W.net[find(W, 'req', sel)];
  m.res = serve(W, m);
  m.phase = 'ans';
  if (tag) { m.tag = tag; }
  say(W, '서버가 받음: ' + desc(m) + ' → ' + m.res.http + (m.res.job_id ? ' ' + m.res.job_id : '')
    + (m.res.error ? ' ' + m.res.error.code : '') + (m.res.sync ? ' [rev ' + m.res.sync.rev + ', 판 ' + m.res.version + ']' : '')
    + (m.kind === 'list' ? ' [목록 rev ' + m.res.rev + ']' : '') + (tag ? ' (' + tag + ')' : ''));
  return m;
}
/** 답 하나가 화면에 닿음(진짜 request 가 돌려주는 꼴로) */
async function rcv(W, sel) {
  const m = W.net.splice(find(W, 'ans', sel), 1)[0];
  const u = W.uis[m.who];
  const http = m.res.http;
  const data = Object.assign({}, m.res);
  delete data.http;
  say(W, '화면이 답을 받음: ' + desc(m) + ' → ' + http + (m.tag ? ' (' + m.tag + ')' : ''));
  if (m.kind === 'load' && http === 200) {
    // 읽기는 작업입니다: 답은 job_id, 작업의 끝은 followJob 이 줌(모형에서는 서버가 받을 때 다 읽음)
    W.loadJobs.n += 1;
    const jobId = 'L' + W.loadJobs.n;
    W.loadJobs[jobId] = data;
    m.resolve({ job_id: jobId });
  } else if (http >= 200 && http < 300) {
    m.resolve(m.opts.status ? { status: http, data: data } : data);
  } else if (http === 0) {
    m.reject(new u.NetworkError('연결 끊김'));
  } else {
    m.reject(new u.ApiError(http, data));
  }
  await flush(W);
  return m;
}
/** 요청 또는 답이 끊김 */
async function lose(W, sel) {
  const i = W.net.findIndex((m) => (m.phase === 'req' || m.phase === 'ans') && match(m, sel));
  if (i < 0) { throw new Error('끊을 것이 없음 ' + JSON.stringify(sel)); }
  const m = W.net.splice(i, 1)[0];
  say(W, '연결 끊김(' + (m.phase === 'req' ? '서버에 닿지 못함' : '답을 받지 못함') + '): ' + desc(m));
  m.reject(new W.uis[m.who].NetworkError('연결 끊김'));
  await flush(W);
}
async function both(W, sel) { srv(W, sel); return rcv(W, sel); }

/* 사용자 동작(app.js 의 진짜 함수나 규칙 사건) */
async function act(W, who, ev, label) {
  say(W, who + ' 사용자: ' + label);
  const cmds = W.uis[who].runSync(Object.assign({ draft: 'V' }, ev));
  await flush(W);
  return cmds;
}
async function removeImage(W, who, id) {
  say(W, who + ' 사용자: 목록에서 빼기(' + id + ')');
  W.uis[who].removeImage(id);
  await flush(W);
}
async function undo(W, who) {
  say(W, who + ' 사용자: 되돌리기');
  W.uis[who].editRequest('/undo');
  await flush(W);
}
/** 사진 고르기(진짜 selectImage). 돌려주는 값: 그 select 사건에 규칙이 낸 명령 */
async function select(W, who, id, options, label) {
  say(W, who + ' 사용자: ' + (label || '사진 ' + id + ' 고름'));
  const u = W.uis[who];
  const at = u.steps.length;
  u.selectImage(id, options || undefined);
  const mine = u.steps.slice(at).find((s) => s.ev.t === 'select');
  await flush(W);
  return mine ? mine.out : [];
}
/** 5초 물음(진짜 pollList) */
async function ask(W, who) { say(W, who + ' 5초 물음(목록)'); W.uis[who].pollList(); await flush(W); }
/** 연결이 돌아옴(진짜 connectionBack) */
async function online(W, who) {
  say(W, who + ' 연결이 돌아옴');
  const u = W.uis[who];
  u.state.offline = true;
  u.connectionBack();
  await flush(W);
}
/** 0.5초가 지남(그 창의 가짜 타이머를 울림) */
async function timer(W, who) {
  const u = W.uis[who];
  const fns = Array.from(u.timersPending.values());
  u.timersPending.clear();
  say(W, who + ' 0.5초가 지남(타이머 ' + fns.length + '개)');
  for (const fn of fns) { fn(); }
  await flush(W);
}
function job(W, outcome, how) {
  const j = Server.finishJob(W.S, outcome, how);
  say(W, '서버: 작업 ' + j.id + ' → ' + j.status);
  return j;
}
/** 묻던 작업의 끝이 화면에 닿음 */
async function end(W, who, jobId) {
  const i = W.net.findIndex((x) => x.phase === 'poll' && x.who === who && x.job === jobId);
  if (i < 0) { throw new Error('묻던 작업이 없음 ' + who + ' ' + jobId); }
  const m = W.net.splice(i, 1)[0];
  say(W, who + ' 화면이 작업 ' + jobId + ' 의 끝(' + W.S.jobs[jobId].status + ')을 받음');
  m.resolve({ id: jobId, status: W.S.jobs[jobId].status });
  await flush(W);
}
/** 서버 모형이 끝낸 내보내기 예약(S.exportsDone)의 기록. 없으면 null */
function exportRecord(W, jobId) { return (W.S.exportsDone || []).find((x) => x.job === jobId) || null; }
/** 내보내기 작업의 끝이 화면에 닿음(진짜 followJob 이 돌려주는 꼴로). sel: {who, job} */
async function expEnd(W, sel) {
  const i = W.net.findIndex((x) => x.phase === 'poll' && x.kind === 'expoll' && (!sel.who || x.who === sel.who)
    && (!sel.job || x.job === sel.job) && exportRecord(W, x.job));
  if (i < 0) { throw new Error('끝난 내보내기 작업을 묻는 것이 없음 ' + JSON.stringify(sel)); }
  const m = W.net.splice(i, 1)[0];
  const rec = exportRecord(W, m.job);
  say(W, m.who + ' 화면이 내보내기 ' + m.job + ' 의 끝(' + (rec.error || 'done') + ')을 받음');
  if (rec.error) {
    m.resolve({ id: m.job, status: 'error', error: { code: rec.error, image_id: rec.id || null, job_id: rec.aj || null } });
  } else {
    const ids = rec.items.map((x) => x.split(':')[0]);
    m.resolve({ id: m.job, status: 'done', result: { export_id: m.job, image_ids: ids, n_rows: ids.length, items: rec.items.slice(),
      left_out: rec.left.map((x) => ({ id: x.split(':')[0], code: x.split(':')[1] })) } });
  }
  await flush(W);
  return rec;
}
/** 가는 것(작업 줄과 0.5초 타이머 포함)을 차례대로 다 처리해 조용하게 만듦 */
async function drain(W, max) {
  for (let g = 0; g < (max || 300); g += 1) {
    const i = W.net.findIndex((m) => m.phase === 'req' || m.phase === 'ans'
      || (m.phase === 'poll' && m.kind !== 'expoll' && W.S.jobs[m.job] && W.S.jobs[m.job].status !== 'queued')
      || (m.phase === 'poll' && m.kind === 'expoll' && exportRecord(W, m.job)));
    if (i >= 0) {
      const m = W.net[i];
      m.tag = m.tag || ('d' + W.n + '.' + g);
      if (m.phase === 'req') { srv(W, { who: m.who, kind: m.kind, id: m.id, tag: m.tag }); }
      else if (m.phase === 'ans') { await rcv(W, { who: m.who, kind: m.kind, id: m.id, tag: m.tag }); }
      else if (m.kind === 'expoll') { await expEnd(W, { who: m.who, job: m.job }); }
      else { await end(W, m.who, m.job); }
      continue;
    }
    if (W.S.queue.length) { job(W, 'done'); continue; }
    let waited = false;
    for (const who of Object.keys(W.uis)) { if (W.uis[who].timersPending.size) { await timer(W, who); waited = true; } }
    if (!waited) { return; }
  }
  throw new Error('조용해지지 않음');
}
async function open(W, who, id) { if (!W.uis[who]) { addUi(W, who); } await select(W, who, id); await drain(W); }

function errorsOf(u) {
  const out = {};
  for (const e of u.state.errors) { out[e.source] = { imageId: e.imageId, message: e.message, names: e.names, actions: e.actions }; }
  return out;
}
function screen(W, who) {
  const u = W.uis[who];
  const st = u.state;
  const id = st.currentId;
  const im = id ? st.sync.images[id] : null;
  const S = id ? W.S.images[id] : null;
  const sh = id ? W.Sync.shown(st.sync, id) : null;
  return {
    id: id,
    info: st.info ? { rev: st.info.sync.rev, version: st.info.version, busy: st.info.busy, pending_job: st.info.pending_job,
      k: st.info.settings.resolved.k, scale: st.info.scale, loaded: st.info.loaded, served: st.info.served } : null,
    pendingScale: u.pendingScaleOf(st.info),
    sync: im && im.snap ? { rev: im.rev, running: W.Sync.running(st.sync, id), k: sh ? sh.resolved.k : null, ov: Object.keys(im.ov),
      err: Boolean(im.err), unsure: im.unsure, fresh: st.sync.fresh } : null,
    server: S ? { rev: S.rev, version: S.version, pending: S.pending ? S.pending.job_id : null, k: S.settings.given.k,
      t: S.settings.given.t, scale: S.scale, current: W.S.current } : null,
    errors: errorsOf(u), toasts: u.env.toasts.slice(), said: u.env.said.slice(), listDraws: u.env.listDraws,
  };
}

/* ── 경우 ── */

const DONE_RE = /^분석이 끝났습니다\. 물체 (\d+)개입니다\.(?: (.*))?$/;

/* F1: 같은 판·낮은 rev 의 사진 정보가 늦게 닿음(끊긴 뒤 online). 1판 배선(two-gates)은 끝난 축척 작업의 '바뀌는 중'을 되살림 */
async function f1(mode) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A');
  await act(W, 'w1', { t: 'scale', scale: { method: 'dpi', dpi: 600 } }, 'dpi 를 600 으로(Enter)');
  await both(W, { who: 'w1', kind: 'scale' });
  srv(W, { who: 'w1', kind: 'info' }, 'I1');                          // 기다리는 작업 j1 이 든 장. 오는 길에서 늦어짐
  await online(W, 'w1');
  srv(W, { who: 'w1', kind: 'info' }, 'I2'); await rcv(W, { tag: 'I2' });
  job(W, 'error'); await end(W, 'w1', 'j1');
  srv(W, { who: 'w1', kind: 'info' }, 'I3'); await rcv(W, { tag: 'I3' });
  const mid = screen(W, 'w1');
  await rcv(W, { tag: 'I1' });                                        // 늦은 옛 장
  await ask(W, 'w1'); await drain(W);
  const s = screen(W, 'w1');
  const stale = Boolean(s.pendingScale) || s.info.busy;
  return { W: W, name: 'F1 늦은 같은 판의 장(' + (mode || 'v2') + ')',
    obs: { afterError: { busy: mid.info.busy, pendingScale: mid.pendingScale }, end: { serverPending: s.server.pending, infoBusy: s.info.busy,
      infoRev: s.info.rev, syncRev: s.sync.rev, pendingScale: s.pendingScale }, staleShownAgain: stale },
    ok: mode === 'two-gates' ? stale === true : stale === false && s.info.rev === s.sync.rev };
}

/* F1b: 끊김 없이. dpi Enter 뒤 모양 단추 → 축척 작업 때의 사진 정보(I1)가 분석 작업 때의 사진 정보(I2)보다 늦게 닿음.
   [재수정 4차 (나)] 분석 요청은 보낸 축척의 답과 뒤따르는 사진 정보를 받은 뒤에 나가므로, 늦어지는 옛 장 I1 은 축척 작업이 도는 동안
   연결이 돌아와 다시 물은 사진 정보입니다(예전에는 축척 뒤따름의 사진 정보가 늦어지는 사이 분석이 나갔음) */
async function f1b(mode) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A');
  await act(W, 'w1', { t: 'scale', scale: { method: 'dpi', dpi: 600 } }, 'dpi 를 600 으로(Enter)');
  await both(W, { who: 'w1', kind: 'scale' });
  await both(W, { who: 'w1', kind: 'info' });
  await online(W, 'w1');
  srv(W, { who: 'w1', kind: 'info' }, 'I1');
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '모양 단추 K1');
  await both(W, { who: 'w1', kind: 'analyze' });
  srv(W, { who: 'w1', kind: 'info' }, 'I2'); await rcv(W, { tag: 'I2' });
  const before = screen(W, 'w1');
  await rcv(W, { tag: 'I1' });                                        // 밀려난 j1 의 장이 늦게 닿음
  const s = screen(W, 'w1');
  const back = s.info.pending_job !== s.server.pending;
  return { W: W, name: 'F1b 사진 정보 두 장의 앞뒤 바뀜(' + (mode || 'v2') + ')',
    obs: { before: before.info.pending_job, after: s.info.pending_job, serverPending: s.server.pending, pendingScale: s.pendingScale, wentBack: back },
    ok: mode === 'two-gates' ? back === true : back === false };
}

/* F4: 5초 물음의 목록 답을 늘 규칙에 넣음. 1판 배선(dedupe: 목록 rev 가 같으면 넣지 않음)은 '가는 중이라 건너뛴 사진'을 다시 묻지 않음 */
async function f4(mode) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A'); await open(W, 'w2', 'A');
  await ask(W, 'w1'); await ask(W, 'w2'); await drain(W);
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '모양 단추 K1');
  await both(W, { who: 'w1', kind: 'analyze' }); await both(W, { who: 'w1', kind: 'info' });
  await ask(W, 'w2'); await both(W, { who: 'w2', kind: 'list' }); await both(W, { who: 'w2', kind: 'info' });
  job(W, 'done');
  await end(W, 'w2', 'j1'); await both(W, { who: 'w2', kind: 'info' });
  await end(W, 'w1', 'j1');
  srv(W, { who: 'w1', kind: 'info' }, 'OLD');                         // K1 이 적용된 장. 오는 길
  // [재수정 5차 P1] w1 의 작업이 끝난 뒤 w2 의 첫 Ctrl+Z 는 서버가 '다른 창에서 바꿈'(409 other_changed)으로 받지 않고, 다시 누르면 받음
  const vFirst = W.S.images.A.version;
  await undo(W, 'w2');
  await both(W, { who: 'w2', kind: 'undo' });
  const firstRefused = W.S.images.A.version === vFirst;
  await undo(W, 'w2');
  await both(W, { who: 'w2', kind: 'undo' }); await both(W, { who: 'w2', kind: 'info' });
  await ask(W, 'w1'); await both(W, { who: 'w1', kind: 'list' });    // A 는 요청이 가는 중이라 이번에는 건너뜀
  await rcv(W, { tag: 'OLD' });
  const draws = W.uis.w1.env.listDraws;
  await ask(W, 'w1'); await drain(W);
  await ask(W, 'w1'); await drain(W);
  const s = screen(W, 'w1');
  const same = s.sync.k === s.server.k && s.info.version === s.server.version;
  return { W: W, name: 'F4 5초 물음(' + (mode || 'v2') + ')',
    obs: { serverK: s.server.k, serverVersion: s.server.version, shownK: s.sync.k, infoVersion: s.info.version, same: same,
      listDrawsAfter: s.listDraws - draws, firstRefused: firstRefused },
    ok: firstRefused && (mode === 'dedupe' ? same === false : same === true && s.listDraws - draws === 0) };
}

/* F4b: 내가 사진을 뺀 뒤 닿은 '빼기 전에 물은 목록 답'은 쓰지 않고 다시 물음(relist) */
async function f4b() {
  const W = world();
  await open(W, 'w1', 'A');
  await ask(W, 'w1'); srv(W, { who: 'w1', kind: 'list' }, 'L1');     // 옛 목록(A 있음)
  await removeImage(W, 'w1', 'A');
  await both(W, { who: 'w1', kind: 'remove' });
  const u = W.uis.w1;
  const goneBefore = u.state.sync.images.A.gone;
  const at = u.steps.length;
  const listsBefore = W.net.filter((m) => m.kind === 'list' && m.phase === 'req').length;
  await rcv(W, { tag: 'L1' });                                        // 빼기 전에 물은 목록 답이 이제 닿음
  const relistCmd = u.steps.slice(at).some((s) => s.out.some((c) => c.c === 'relist'));
  const relisted = relistCmd && W.net.filter((m) => m.kind === 'list' && m.phase === 'req').length > listsBefore;
  const shownA = u.state.images.some((img) => img.id === 'A');
  await drain(W);
  return { W: W, name: 'F4b 빼기 전에 물은 목록 답',
    obs: { goneBefore: goneBefore, relisted: relisted, listShowsAAfterL1: shownA, goneAfter: u.state.sync.images.A.gone,
      listShowsAEnd: u.state.images.some((img) => img.id === 'A') },
    ok: goneBefore === true && relisted === true && shownA === false && u.state.sync.images.A.gone === true
      && !u.state.images.some((img) => img.id === 'A') };
}

/* F5: 지금 보는 사진을 다시 고르는 세 길(그냥 다시 누름·[다시 읽기]·깨진 타일) */
async function f5() {
  const W = world();
  await open(W, 'w1', 'B');                                           // B 는 분석 전
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '모양 단추 K1(분석 전: 기억만)');
  const plain = await select(W, 'w1', 'B', null, '같은 사진을 그냥 다시 누름');
  const reread = await select(W, 'w1', 'B', { reload: true }, '[다시 읽기]');
  const loadReq = W.net.find((m) => m.kind === 'load');
  const body = loadReq ? loadReq.body : null;
  const ovKept = Object.keys(W.uis.w1.state.sync.images.B.ov);
  await drain(W);
  const broken = await select(W, 'w1', 'B', { broken: true }, '타일이 깨진 사진을 다시 고름');
  const brokenReq = W.net.find((m) => m.kind === 'load');
  const brokenBody = brokenReq ? brokenReq.body : 'none';
  await drain(W);
  await act(W, 'w1', { t: 'analyze' }, '[분석]');
  const sent = W.net.find((m) => m.kind === 'analyze');
  const sentK = sent && sent.body.settings ? sent.body.settings.k : null;
  await drain(W);
  const s = screen(W, 'w1');
  return { W: W, name: 'F5 다시 읽기·깨진 타일',
    obs: { plainCmds: plain.length, rereadCmds: reread.map((c) => c.c + '/' + (c.kind || c.what || '')), rereadBody: body, ovKept: ovKept,
      brokenCmds: broken.length, brokenBody: brokenBody, sentK: sentK, endK: s.server.k, ov: s.sync.ov },
    // [재수정 5차 P1] 읽기 요청에는 화면 이름이 실림(깨진 타일의 다시 고르기는 reload 없이 이름만)
    ok: plain.length === 0 && Boolean(body && body.reload === true && body.client === 'w1') && ovKept.length === 1 && broken.length > 0
      && Boolean(brokenBody && brokenBody !== 'none' && brokenBody.reload === undefined && brokenBody.client === 'w1')
      && sentK === 'K1' && s.server.k === 'K1' && s.sync.ov.length === 0 };
}

/* F5d: 다른 창이 다른 사진을 읽은 뒤(서버가 내 사진을 메모리에 두지 않음) 내 사진 상태를 받으면 스스로 다시 읽음 */
async function f5d(variant) {
  const W = world({ sync: variant });
  await open(W, 'w1', 'A');
  await open(W, 'w2', 'B');                                           // 서버가 메모리에 둔 사진 = B
  const cur1 = W.S.current;
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '모양 단추 K1');
  await drain(W);
  const s = screen(W, 'w1');
  const ok = cur1 === 'B' && s.server.current === 'A' && s.sync.k === 'K1' && s.server.k === 'K1' && s.sync.fresh === true;
  return { W: W, name: 'F5d 읽히지 않은 사진을 스스로 다시 읽음' + (variant ? '(변종 ' + variant + ')' : ''),
    obs: { serverCurrentBefore: cur1, serverCurrentAfter: s.server.current, shownK: s.sync.k, serverK: s.server.k, infoLoaded: s.info ? s.info.loaded : null },
    ok: variant ? s.server.current === 'B' : ok };
}

/* F5s: 사진을 옮겼다 돌아온 사이에 닿은 옛 답(서버가 다른 사진을 메모리에 두던 때의 것)이 화면을 '읽히지 않음'으로 되돌리거나
   헛되이 다시 읽게 하지 않음. 변종 reloadAny(어느 답의 loaded 든 믿음)는 다시 읽음 */
async function f5s(variant) {
  const W = world({ sync: variant });
  await open(W, 'w1', 'A');
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '모양 단추 K1');
  await both(W, { who: 'w1', kind: 'analyze' });
  await select(W, 'w1', 'B');
  srv(W, { who: 'w1', kind: 'load', id: 'B' });                       // 서버가 B 를 읽음(A 를 내려놓음)
  srv(W, { who: 'w1', kind: 'info', id: 'A' }, 'OLD');                // A 의 사진 정보: loaded 아님. 오는 길에서 늦어짐
  await rcv(W, { who: 'w1', kind: 'load', id: 'B' }); await both(W, { who: 'w1', kind: 'info', id: 'B' });
  await select(W, 'w1', 'A');
  await both(W, { who: 'w1', kind: 'load', id: 'A' });
  srv(W, { who: 'w1', kind: 'info', id: 'A' }, 'NEW'); await rcv(W, { tag: 'NEW' });
  const before = W.uis.w1.state.info ? W.uis.w1.state.info.loaded : null;
  await rcv(W, { tag: 'OLD' });                                       // 같은 rev 의 옛 답(loaded 아님)이 이제 닿음
  const after = W.uis.w1.state.info ? W.uis.w1.state.info.loaded : null;
  const reloads = W.net.filter((m) => m.kind === 'load').length;
  await drain(W);
  const s = screen(W, 'w1');
  return { W: W, name: 'F5s 옛 답의 loaded' + (variant ? '(변종 ' + variant + ')' : ''),
    obs: { loadedBefore: before, loadedAfter: after, extraLoads: reloads, endLoaded: s.info.loaded, serverCurrent: s.server.current,
      shownK: s.sync.k, serverK: s.server.k },
    ok: variant ? reloads === 1
      : (before === true && after === true && reloads === 0 && s.server.current === 'A' && s.sync.k === s.server.k) };
}

/* F6: 끝남 알림에 notice·물체 수가 실려 나오고 작업마다 한 번(작업 보기보다 사진 정보를 먼저 받아도 같음) */
async function f6(viaTick) {
  const W = world();
  await open(W, 'w1', 'A');
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '모양 단추 K1');
  await both(W, { who: 'w1', kind: 'analyze' }); await both(W, { who: 'w1', kind: 'info' });
  job(W, 'done');
  W.S.images.A.done.notice = '다시 분석해 뺀 물체 2개가 풀렸습니다.';   // 서버가 done 에 적는 것(모형은 늘 빈 글이라 여기서 채움)
  W.S.images.A.done.n_rows = 7;
  if (viaTick) {                                                      // 작업 보기보다 사진 정보를 먼저
    await ask(W, 'w1'); await both(W, { who: 'w1', kind: 'list' }); await both(W, { who: 'w1', kind: 'info' });
  }
  await drain(W); await ask(W, 'w1'); await drain(W);
  const u = W.uis.w1;
  const said = u.env.said.filter((t) => DONE_RE.test(t)).map((t) => { const m = t.match(DONE_RE); return { rows: Number(m[1]), notice: m[2] || '' }; });
  return { W: W, name: 'F6 끝남 알림(' + (viaTick ? '사진 정보 먼저' : '작업 보기 먼저') + ')',
    obs: { said: said, toasts: u.env.toasts },
    ok: said.length === 1 && said[0].rows === 7 && said[0].notice.length > 0 && u.env.toasts.length === 1
      && u.env.toasts[0] === W.S.images.A.done.notice };
}

/* F8: 사진 파일이 바뀐 오류 글에 [다시 읽기] 단추. 누르면(단추의 run = 진짜 rereadImage) 다시 읽고 오류 글이 지워짐 */
async function f8() {
  const W = world();
  await open(W, 'w1', 'A');
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '모양 단추 K1');
  await both(W, { who: 'w1', kind: 'analyze' }); await both(W, { who: 'w1', kind: 'info' });
  job(W, 'error');
  const f = W.S.images.A.fails[W.S.images.A.fails.length - 1];
  f.error = { code: 'source_changed', image_ids: ['A'], message: '사진 파일이 바뀌었습니다.' };   // 작업 보기의 error 와 같은 dict
  W.S.images.A.fileChanged = true;
  await drain(W);
  const u = W.uis.w1;
  const e = u.state.errors.find((x) => x.source === 'analyze');
  const actions = e ? e.actions : [];
  say(W, 'w1 사용자: 오류 글의 [다시 읽기]');
  if (actions.length) { actions[0].run(); }
  await flush(W);
  const loadReq = W.net.find((m) => m.kind === 'load');
  const body = loadReq ? loadReq.body : null;
  await drain(W);
  const s = screen(W, 'w1');
  return { W: W, name: 'F8 오류 글의 [다시 읽기]',
    obs: { message: e ? e.message : null, imageId: e ? e.imageId : null, actions: actions.map((a) => a.label), rereadBody: body,
      errorsAfter: Object.keys(s.errors), syncErrAfter: s.sync.err, analyzedAfter: W.S.images.A.analyzed },
    ok: Boolean(e) && e.imageId === 'A' && actions.length === 1 && actions[0].label === '다시 읽기' && Boolean(body && body.reload)
      && !s.errors.analyze };
}

/* F9가: 거절(400) 오류 글은 값을 고쳐 다시 분석을 시작할 때 지워짐. 변종 noRejectErr(규칙이 그 글을 적어 두지 않음)는 남음 */
async function f9a(variant) {
  const W = world({ sync: variant });
  await open(W, 'w1', 'A');
  await act(W, 'w1', { t: 'change', change: { settings: { bad: true } } }, '서버가 거절할 값');
  await drain(W);
  const u = W.uis.w1;
  const err = u.state.errors.find((x) => x.source === 'analyze');
  const shownAfterReject = Boolean(err) && err.imageId === 'A';
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '값을 고쳐 다시(모양 단추 K1)');
  const clearedAtStart = !u.state.errors.some((x) => x.source === 'analyze');
  await drain(W);
  const s = screen(W, 'w1');
  return { W: W, name: 'F9가 거절 오류 글' + (variant ? '(변종 ' + variant + ')' : ''),
    obs: { shownAfterReject: shownAfterReject, clearedAtStart: clearedAtStart, errorsEnd: Object.keys(s.errors), serverK: s.server.k },
    ok: variant ? (shownAfterReject && !clearedAtStart) : (shownAfterReject && clearedAtStart && !s.errors.analyze && s.server.k === 'K1') };
}

/* F9나: 분석을 시작하면 '보내지 않은 설정이 있어 내보내지 못함' 글도 지움 */
async function f9b() {
  const W = world();
  await open(W, 'w1', 'A');
  await act(W, 'w1', { t: 'change', change: { method: 'manual' } }, '[수동 값]만 고름(값을 기다림)');
  await act(W, 'w1', { t: 'export', payload: { imageIds: ['A'], definition: null }, ids: ['A'], draft: null }, '[내보내기]');
  const u = W.uis.w1;
  const blocked = u.state.errors.some((x) => x.source === 'export-unsent');
  await act(W, 'w1', { t: 'change', change: { value: 100 } }, '수동 값 100 (바로 보냄)');
  const cleared = !u.state.errors.some((x) => x.source === 'export-unsent');
  await drain(W);
  return { W: W, name: 'F9나 분석 시작이 내보내기 막힘 글을 지움', obs: { blocked: blocked, clearedAtStart: cleared, exports: u.env.exports.length },
    ok: blocked && cleared };
}

/* F9다: 오류 글 자리는 하나. 다른 사진의 지우기 명령이 지금 떠 있는 사진의 오류 글을 지우지 않음 */
async function f9c() {
  const W = world({ analyzedB: true });
  await open(W, 'w1', 'A');
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'A 모양 단추 K1');
  await both(W, { who: 'w1', kind: 'analyze' }); await both(W, { who: 'w1', kind: 'info' });
  job(W, 'error'); await drain(W);                                     // A 의 오류 글이 뜸
  const u = W.uis.w1;
  const errA = () => { const e = u.state.errors.find((x) => x.source === 'analyze'); return e ? e.imageId : null; };
  const shownA = errA();
  await select(W, 'w1', 'B'); await drain(W);                         // 사진을 옮기면 글은 지워짐(지금 동작). 규칙의 A 오류 기록은 남음
  const afterSwitch = errA() !== null;
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K2' } } }, 'B 모양 단추 K2');
  await both(W, { who: 'w1', kind: 'analyze' }); await both(W, { who: 'w1', kind: 'info' });
  job(W, 'error'); await drain(W);                                     // B 의 오류 글이 뜸
  const shownB = errA();
  // A 의 오류 기록을 지우라는 명령이 나오는 길: A 가 목록에서 빠짐(다른 창이 뺌) → note clear{id: A}
  Server.removeImage(W.S, 'A');
  say(W, '다른 창: A 를 목록에서 뺌');
  await ask(W, 'w1'); await drain(W);
  const stillB = errA();
  return { W: W, name: 'F9다 오류 글의 사진 범위', obs: { shownA: shownA, afterSwitch: afterSwitch, shownB: shownB, afterClearOfA: stillB },
    ok: shownA === 'A' && afterSwitch === false && shownB === 'B' && stillB === 'B' };
}

/* F9라: [수동 값]만 골라 막힌 내보내기의 글은 그 사진의 축척 작업이 도는 동안과 끝난 뒤에도 남음(고름은 아직 보내지 않은
   변경이므로). 흐름 scale_pick_other_window 의 같은 표시 단언을 배선에서 봄. 흉내 unsentOnly 는 작업이 도는 동안 지움 */
async function f9d(mode) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  const shownNow = () => u.state.errors.some((x) => x.source === 'export-unsent');
  await act(W, 'w1', { t: 'change', change: { method: 'manual' } }, '[수동 값]만 고름(값을 기다림)');
  await act(W, 'w1', { t: 'export', payload: { imageIds: ['A'], definition: null }, ids: ['A'], draft: null }, '[내보내기]');
  const blocked = shownNow();
  await act(W, 'w1', { t: 'scale', scale: { method: 'dpi', dpi: 600 } }, 'dpi 를 600 으로(Enter)');
  await both(W, { who: 'w1', kind: 'scale' });
  await both(W, { who: 'w1', kind: 'info' });                         // 기다리는 축척 작업이 든 사진 정보
  const running = W.Sync.running(u.state.sync, 'A');
  const duringJob = shownNow();
  job(W, 'done'); await drain(W);
  const afterJob = shownNow();
  const ov = W.Sync.overlayOf(u.state.sync, 'A');
  const pickKept = Boolean(ov) && ov.method === 'manual';
  return { W: W, name: 'F9라 축척 작업이 도는 동안에도 내보내기 막힘 글이 남음' + (mode ? '(' + mode + ')' : ''),
    obs: { blocked: blocked, running: running, duringJob: duringJob, afterJob: afterJob, pickKept: pickKept,
      exports: u.env.exports.length },
    ok: mode ? (blocked && running && !duringJob && !afterJob && pickKept)
      : (blocked && running && duringJob && afterJob && pickKept && u.env.exports.length === 0) };
}

/* F11: 고른 사진만 내보낼 때 고르지 않은 사진의 받지 않은 변경으로 막히지 않음. 변종 exportAll 은 막힘 */
async function f11(variant) {
  const W = world({ analyzedB: true, sync: variant });
  await open(W, 'w1', 'A');
  await act(W, 'w1', { t: 'change', change: { method: 'manual' } }, 'A 에서 [수동 값]만 고름(받지 않은 변경이 남음)');
  await select(W, 'w1', 'B'); await drain(W);
  const u = W.uis.w1;
  const blockedNow = () => u.state.errors.find((x) => x.source === 'export-unsent') || null;
  await act(W, 'w1', { t: 'export', payload: { imageIds: ['B'], definition: null }, ids: ['B'], draft: null }, '같은 묶음만 내보내기(B 만)');
  const onlyB = { exports: u.env.exports.length, blocked: Boolean(blockedNow()) };
  await act(W, 'w1', { t: 'export', payload: { imageIds: null, definition: null }, ids: null, draft: null }, '[내보내기](전부)');
  const e = blockedNow();
  const all = { exports: u.env.exports.length, blocked: Boolean(e), names: e ? e.names : null };
  return { W: W, name: 'F11 고른 사진만 내보내기' + (variant ? '(변종 ' + variant + ')' : ''), obs: { onlyB: onlyB, all: all },
    ok: variant ? (onlyB.exports === 0 && onlyB.blocked)
      : (onlyB.exports === 1 && !onlyB.blocked && all.exports === 1 && all.blocked && all.names.join() === 'A') };
}

/* D4: 숫자를 치고 0.5초 안에 뺐는데 빼기가 409(분석이 도는 중)면 그 숫자를 다시 기다렸다 보냄. 배선 쪽: removeImage 가 409 답을
   규칙에 넣고, 규칙이 다시 기다리라고 하면 runSync 의 syncTimer 가 0.5초 타이머를 다시 검 */
async function d4(variant) {
  const W = world({ sync: variant });
  await open(W, 'w1', 'A');
  await open(W, 'w2', 'A');
  // [재수정 3차 (ㄱ)] 내 분석 요청이 답을 기다리는 동안의 빼기는 줄에 서므로, 서버의 기다리는 분석은 다른 창(w2)이 넣고 내 창은 아직 모름
  await act(W, 'w2', { t: 'change', change: { settings: { k: 'K1' } } }, 'w2 모양 단추 K1');
  await both(W, { who: 'w2', kind: 'analyze' });
  await act(W, 'w1', { t: 'change', change: { settings: { t: 'T2' } }, wait: true }, '세기 칸에 숫자 T2(0.5초 기다림)');
  const u = W.uis.w1;
  const armedBefore = u.numberWaiting('A');
  await removeImage(W, 'w1', 'A');
  const armedAfterRemove = u.numberWaiting('A');
  await both(W, { who: 'w1', kind: 'remove' });                       // 기다리는 분석이 있어 409 busy
  const removeError = u.state.errors.some((x) => x.source === 'remove');
  const rearmed = u.numberWaiting('A');
  await drain(W);
  const s = screen(W, 'w1');
  return { W: W, name: 'D4 빼기가 거절되면 숫자를 다시 기다려 보냄' + (variant ? '(변종 ' + variant + ')' : ''),
    obs: { armedBefore: armedBefore, armedAfterRemove: armedAfterRemove, removeError: removeError, rearmed: rearmed, serverT: s.server.t,
      ov: s.sync.ov },
    ok: variant ? (!rearmed && s.server.t !== 'T2')
      : (armedBefore && !armedAfterRemove && removeError && rearmed && s.server.t === 'T2' && s.server.k === 'K1' && s.sync.ov.length === 0) };
}

/* D5: 빼기 전에 떠난 분석 요청이 다시 연 사진에 닿으면 409 stale_request. 배선 쪽: 보내는 본문에 열기 번호(opened)가 그대로 실림 */
async function d5(variant) {
  const W = world({ sync: variant });
  await open(W, 'w1', 'A');
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '모양 단추 K1');
  const sent = W.net.find((m) => m.kind === 'analyze');
  const openedSent = sent && sent.body ? sent.body.opened : undefined;
  // [재수정 3차 (ㄱ)] 내 빼기는 그 분석 요청의 답을 기다리는 동안 줄에 서므로, 요청이 떠 있는 채로 사진이 빠지는 길은 다른 창의 빼기.
  // 내 창은 연결이 돌아와 물은 사진 정보(404)로 빠진 것을 앎
  addUi(W, 'w2');
  await removeImage(W, 'w2', 'A');
  await both(W, { who: 'w2', kind: 'remove' });
  await online(W, 'w1');
  await both(W, { who: 'w1', kind: 'info', id: 'A' });
  Server.openImage(W.S, 'A');
  say(W, 'w1 사용자: A 를 다시 엶(서버가 되살림)');
  await select(W, 'w1', 'A');
  const old = srv(W, { who: 'w1', kind: 'analyze' });               // 빼기 전에 떠난 요청이 이제 서버에 닿음
  const answer = { http: old.res.http, code: old.res.error ? old.res.error.code : null };
  await drain(W);
  const s = screen(W, 'w1');
  return { W: W, name: 'D5 빼기 전에 떠난 분석 요청' + (variant ? '(변종 ' + variant + ')' : ''),
    obs: { openedSent: openedSent, answer: answer, serverK: s.server.k, errors: Object.keys(s.errors), current: s.id },
    ok: variant ? (openedSent === undefined && answer.http === 202 && s.server.k === 'K1')
      : (typeof openedSent === 'number' && answer.http === 409 && answer.code === 'stale_request' && s.server.k === 'k0'
        && !s.errors.analyze && s.id === 'A') };
}

/* D6: 같은 rev 의 장이 둘이면 더 나중에 물은 답만 화면에 보임(rev 가 덮지 않는 값도 그 답의 것). 배선 쪽: 보이는 사진 정보는
   명령 view 로만 바뀌므로 먼저 물은 답(409 의 state)이 늦게 닿아도 state.info 가 그 장으로 바뀌지 않음 */
async function d6(variant) {
  const W = world({ sync: variant });
  await open(W, 'w1', 'A');
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '모양 단추 K1');
  await act(W, 'w1', { t: 'change', change: { settings: { t: 'T2' } }, wait: true }, '세기 칸에 숫자 T2(0.5초 기다림)');
  await timer(W, 'w1');                                               // K1·T2 를 싣고 다시 보냄
  await both(W, { who: 'w1', kind: 'analyze', seq: 4 });
  job(W, 'done');
  const early = srv(W, { who: 'w1', kind: 'analyze', seq: 2 });     // 먼저 물은 것: 409 stale_request 와 그때의 사진 상태
  const late = srv(W, { who: 'w1', kind: 'info' });                  // 나중에 물은 것
  await rcv(W, { tag: undefined, who: 'w1', kind: 'info' });
  const shownLate = W.uis.w1.state.info ? W.uis.w1.state.info.served : null;
  await rcv(W, { who: 'w1', kind: 'analyze', seq: 2 });
  const s = screen(W, 'w1');
  const sameRev = early.res.state && late.res.sync ? early.res.state.sync.rev === late.res.sync.rev : false;
  await drain(W);
  return { W: W, name: 'D6 같은 rev 의 먼저 물은 답' + (variant ? '(변종 ' + variant + ')' : ''),
    obs: { earlyHttp: early.res.http, sameRev: sameRev, served: { early: early.res.state ? early.res.state.served : null, late: late.res.served },
      shownAfterLate: shownLate, shownEnd: s.info.served },
    ok: variant ? (sameRev && s.info.served === early.res.state.served)
      : (early.res.http === 409 && sameRev && shownLate === late.res.served && s.info.served === late.res.served) };
}

/* F12(재수정 1차 func-8): 분석이 도는 동안 [내보내기](걸어 두고 '분석이 끝나면 이어서 내보냅니다' 알림) → 그 분석이 오류로 끝남.
   배선 쪽: 규칙의 export-chain 글 명령이 dropExportAfter 로 가서 그 알림을 바로 거두고 '내보내지 않았습니다' 글을 띄움.
   흉내 dropNoHide 는 알림을 거두지 않음(오류 글 옆에 '내보냅니다' 알림이 몇 초 더 남음) */
async function f12(mode) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '모양 단추 K1');
  await act(W, 'w1', { t: 'export', payload: { imageIds: ['A'], definition: null }, ids: ['A'], draft: null }, '[내보내기](도는 중이라 걸어 둠)');
  const toasted = u.env.toasts.slice();
  const hidesBefore = u.env.calls.filter((c) => c[0] === 'hideToast').length;
  await both(W, { who: 'w1', kind: 'analyze' });
  await both(W, { who: 'w1', kind: 'info' });
  job(W, 'error');
  await drain(W);
  const hid = u.env.calls.filter((c) => c[0] === 'hideToast').slice(hidesBefore);
  const hidden = hid.some((c) => (c[1] || []).indexOf(toasted[0]) >= 0);
  const chainErr = u.state.errors.some((x) => x.source === 'export-chain');
  return { W: W, name: 'F12 이어 내보내기를 그만두면 알림을 거둠' + (mode ? '(' + mode + ')' : ''),
    obs: { toasted: toasted, hidden: hidden, chainErr: chainErr, exports: u.env.exports.length, fails: u.env.exportFails.slice() },
    // [재수정 6차] 누를 때 바로 예약을 보내고(exports 1), 서버가 그 분석의 오류로 예약을 그만둔 것('export_chain')을 규칙에 넣어 글을 띄움
    ok: toasted.length === 1 && chainErr && u.env.exports.length === 1 && u.env.exportFails.length === 0 && (mode ? !hidden : hidden) };
}

/* R1-01(재수정 2차): 보던 사진 A 를 내가 뺌. 앞서 떠난 A 의 사진 정보 물음이 빼기 뒤에 서버에 닿아 404 가 빼기의 답보다 먼저 화면에 닿음.
   빼기의 답이 먼저 닿은 때와 같게 다음 사진(B)으로 옮기고 '사진 1장을 목록에서 뺐습니다' 알림만 띄움. 흉내 goneFirstClears 는 404 에서
   화면을 비우고 '다른 창에서 뺐을 수 있습니다' 글을 띄우며 B 로 옮기지 않음 */
async function r101(mode) {
  const W = world({ mode: mode });
  W.nextOnRemove = 'B';
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  // [재수정 3차 (ㄱ)] 받아들여진 분석 뒤의 사진 정보 물음은 빼기를 줄에 세우므로, 줄 밖의 물음(연결이 돌아와 물은 사진 정보)이 가는 중
  await online(W, 'w1');                                              // A 의 사진 정보 물음이 가는 중(서버 앞에 붙잡힘)
  await removeImage(W, 'w1', 'A');
  srv(W, { who: 'w1', kind: 'remove' });                              // 서버가 A 를 뺌
  await both(W, { who: 'w1', kind: 'info', id: 'A' });               // 붙잡혔던 물음 → 404 가 빼기의 답보다 먼저 닿음
  const mid = u.state.currentId;
  await rcv(W, { who: 'w1', kind: 'remove' });
  await drain(W);
  const s = screen(W, 'w1');
  const gone = s.toasts.filter((t) => t.indexOf('보던 사진이 목록에서 빠졌습니다') === 0).length;
  const removed = s.toasts.filter((t) => t.indexOf('사진 1장을 목록에서 뺐습니다') === 0).length;
  return { W: W, name: 'R1-01 빼는 중인 보던 사진의 404 가 빼기의 답보다 먼저 닿음' + (mode ? '(' + mode + ')' : ''),
    obs: { midCurrent: mid, current: s.id, goneToasts: gone, removedToasts: removed },
    ok: mode ? (s.id === null && gone === 1) : (mid === 'A' && s.id === 'B' && gone === 0 && removed === 1) };
}

/* R1-06(재수정 2차) 화면 쪽: 첫 물체 빼기의 답을 기다리는 동안 둘째 빼기를 누름. 규칙이 줄에 두었다가 첫 빼기 뒤의 사진 상태를 받은 뒤
   보내므로 서버에 빼기가 둘 닿고(판 번호 둘 오름) 판 충돌이 없음. 흉내 editDrop 은 둘째를 말없이 버림(서버에 하나만 닿음)
   [재수정 7차 R6-01] 둘째 빼기도 누를 때 나갑니다(줄 없음. queued 0). 서버가 창의 차례(cseq)로 첫 빼기 뒤에 처리해 빼기가 둘 닿음 */
async function r106(mode) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  const v0 = W.S.images.A.version;
  say(W, 'w1 사용자: 물체 빼기(2)');
  u.editRequest('/edit', { action: 'exclude', labels: [2] });
  await flush(W);
  srv(W, { who: 'w1', kind: 'edit' });
  say(W, 'w1 사용자: 물체 빼기(4)(첫 빼기의 답 전)');
  u.editRequest('/edit', { action: 'exclude', labels: [4] });
  await flush(W);
  const queued = u.state.sync.queue.length;
  await drain(W);
  const s = screen(W, 'w1');
  const edits = W.S.images.A.version - v0;
  return { W: W, name: 'R1-06 첫 빼기의 답 전에 누른 둘째 빼기' + (mode ? '(' + mode + ')' : ''),
    obs: { queued: queued, editsAtServer: edits, errors: Object.keys(s.errors) },
    ok: mode ? (queued === 0 && edits === 1) : (queued === 0 && edits === 2 && !s.errors.edit) };
}

/* R1-03(재수정 2차): dpi 칸에 초점을 둔 채 300 Enter, 그 답 전에 450 Enter(줄에 둠). 300 의 작업이 끝난 사진 정보를 그리는 일이 결과
   받기에 붙잡힌 사이 450 이 받아들여지고, 붙잡혔던 그리기가 늦게 300 을 그림. 칸은 끝에 450 이어야 함. 흉내 dpiSyncAny 는 그 늦은 300
   그리기(또는 450 답 바로 뒤의 300 그리기)가 표시를 써 버려 칸이 300 에 남음 */
async function r103(mode) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  u.env.document.activeElement = u.env.dpiEl;
  await act(W, 'w1', { t: 'scale', scale: { method: 'dpi', dpi: 300 } }, 'dpi 300 Enter(칸에 초점)');
  srv(W, { who: 'w1', kind: 'scale' });
  await act(W, 'w1', { t: 'scale', scale: { method: 'dpi', dpi: 450 } }, 'dpi 450 Enter(앞 답 전이라 줄에 둠)');
  await rcv(W, { who: 'w1', kind: 'scale' });
  await both(W, { who: 'w1', kind: 'info' });
  const at300 = u.env.dpiEl.value;
  job(W, 'done');
  u.env.holdResult = true;
  await end(W, 'w1', 'j1');
  await both(W, { who: 'w1', kind: 'info' });                        // 300 끝남: 결과 받기가 붙잡힘, 규칙은 줄의 450 을 보냄
  await both(W, { who: 'w1', kind: 'scale' });                       // 450 받아들여짐
  u.env.holdResult = false;
  u.env.release();                                                    // 붙잡혔던 그리기가 늦게 300 을 그림
  await flush(W);
  await drain(W);
  const s = screen(W, 'w1');
  const field = u.env.dpiEl.value;
  return { W: W, name: 'R1-03 늦은 300 그리기 뒤의 dpi 칸' + (mode ? '(' + mode + ')' : ''),
    obs: { at300: at300, field: field, serverScale: s.server.scale },
    ok: s.server.scale === 'dpi:450' && at300 === 'dpi:300' && (mode ? field === 'dpi:300' : field === 'dpi:450') };
}

/* R1-04(재수정 2차) → R2-01(재수정 3차) 화면 쪽: 300 의 답을 받고 그 작업이 서버에서 끝났는데 뒤따른 사진 정보가 닿기 전에 450 을 침(자로
   정하기의 [적용]과 같은 putScale). 450 은 그 사진 상태를 받을 때까지 줄에 섰다가 그 판 번호로 나가 받아들여지고(판 충돌이 없음),
   누른 곳의 약속이 그 답(true)으로 풀리며 축척 오류 글이 없음. 흉내 queuedScaleDrop 은 줄에서 나간 축척의 답을 누른 곳에 넘기지 않아
   false 로 풀림(자가 닫히지 않음). 예전의 판 충돌 뒤 다시 보내기(흉내 scaleFirstAnswer)는 이 줄 때문에 내 창에서는 생기지 않음
   [재수정 7차 R6-01] 450 은 누를 때 나갑니다(queued false). 서버가 이름으로 판정해(P1) 판 충돌 없이 받아들이고 그 답(true)으로 풀림.
   줄에서 나가는 축척이 없어 흉내 queuedScaleDrop 이 바꾸는 줄은 지나가지 않으므로 그 판도 같은 끝(true)이어야 합니다(같은 뜻의 흉내) */
async function r104(mode) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  await act(W, 'w1', { t: 'scale', scale: { method: 'dpi', dpi: 300 } }, 'dpi 300 Enter');
  await both(W, { who: 'w1', kind: 'scale' });                       // 200 j1 → 사진 정보 물음이 가는 중
  job(W, 'done');                                                     // 서버에서 j1 이 끝남(판 번호 오름)
  say(W, 'w1 사용자: dpi 450 (putScale)');
  let answer = null;
  u.putScale({ method: 'dpi', dpi: 450 }).then((v) => { answer = v; });
  await flush(W);
  const queued = !W.net.some((m) => m.kind === 'scale') && W.Sync.queuedOf(u.state.sync, 'A').indexOf('scale') >= 0;
  await drain(W);
  await flush(W);
  const s = screen(W, 'w1');
  const conflicts = W.log.filter((l) => l.indexOf('scale') >= 0 && l.indexOf('version_conflict') >= 0).length;
  return { W: W, name: 'R2-01 줄에 선 축척의 답' + (mode ? '(' + mode + ')' : ''),
    obs: { queued: queued, answer: answer, serverScale: s.server.scale, conflicts: conflicts, scaleErrors: u.env.scaleErrors.filter((e) => e) },
    ok: !queued && s.server.scale === 'dpi:450' && conflicts === 0 && u.env.scaleErrors.filter((e) => e).length === 0
      && answer === true };
}

/* R2-01(재수정 3차): 물체 빼기(편집)의 답 전에 dpi 를 바꿈. 축척은 편집의 답과 판이 오른 사진 상태를 받을 때까지 줄에 섰다가 그 판
   번호로 나감(예전에는 바로 나가 서버가 옛 판 번호라며 409). 되돌리기 뒤도 같음. 규칙 변종 없이 고친 줄 자체를 봄(탐색기 I3k·변종
   scaleNoWait 가 같은 것을 봄)
   [재수정 7차 R6-01] 축척도 누를 때 나갑니다(queued false). 서버가 창의 차례로 편집·되돌리기 뒤에 처리하고 이름으로 판정해 판 충돌이 없음 */
async function r201(kind) {
  const W = world();
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  if (kind === 'undo') { u.editRequest('/edit', { action: 'exclude', labels: [2] }); await flush(W); await drain(W); }
  say(W, 'w1 사용자: ' + (kind === 'undo' ? 'Ctrl+Z' : '물체 빼기(2)') + '(답 붙잡음)');
  u.editRequest(kind === 'undo' ? '/undo' : '/edit', kind === 'undo' ? undefined : { action: 'exclude', labels: [2] });
  await flush(W);
  let answer = null;
  u.putScale({ method: 'dpi', dpi: 450 }).then((v) => { answer = v; });
  await flush(W);
  const queued = !W.net.some((m) => m.kind === 'scale');
  await drain(W);
  await flush(W);
  const s = screen(W, 'w1');
  const conflicts = W.log.filter((l) => l.indexOf('version_conflict') >= 0).length;
  return { W: W, name: 'R2-01 ' + (kind === 'undo' ? '되돌리기' : '편집') + '의 답 전에 친 dpi',
    obs: { queued: queued, answer: answer, serverScale: s.server.scale, conflicts: conflicts, errors: Object.keys(s.errors),
      scaleErrors: u.env.scaleErrors.filter((e) => e) },
    ok: !queued && answer === true && s.server.scale === 'dpi:450' && conflicts === 0 && !s.errors.edit
      && u.env.scaleErrors.filter((e) => e).length === 0 };
}

/* R2-02(재수정 3차): A 의 분석이 도는 동안 Ctrl+S 뒤 A 를 목록에서 뺌. 내보낸 내용에는 누를 때의 A(K1 로 분석한 것)가 들어감.
   [재수정 6차] 잠금 없이 받습니다: 그 빼기는 A 줄(분석의 답과 뒤따르는 사진 상태, cap)과 도는 분석이 끝난 뒤에 나가 받아들여지고(재수정 3차
   (ㄹ)), 서버는 예약이 닿은 때(누른 때)의 A 를 정했으므로 내보낸 내용에는 K1 로 분석한 A 가 들어감. 분석의 답이 누름 앞에 닿든 뒤에 닿든 같음
   [재수정 7차 R6-01·PLAN 24.8 의 61] 빼기는 누를 때 나가고, 서버는 A 의 분석 작업이 도는 동안이라 409 busy 로 받지 않습니다(글이 뜸:
   '분석이 끝나지 않아 받지 않았습니다'). 내보낸 내용은 예전과 같이 K1 로 분석한 A 이고, A 는 목록에 남아 보던 사진 그대로입니다 */
async function r202(mode, early) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '모양 단추 K1');
  if (early) { await both(W, { who: 'w1', kind: 'analyze' }); }
  await act(W, 'w1', { t: 'export', payload: { imageIds: null, definition: null }, ids: null }, 'Ctrl+S(분석이 끝나면 이어 내보냄)');
  await removeImage(W, 'w1', 'A');
  const removeSentEarly = W.net.some((m) => m.kind === 'remove');
  await drain(W);
  const rec = exportRecord(W, 'e1');
  const items = rec && rec.items ? rec.items : [];
  const removedFirst = Boolean(W.S.images.A.removed);
  const s = screen(W, 'w1');
  return { W: W, name: 'R2-02 내보내기를 누른 뒤의 빼기' + (early ? '(분석 답 먼저)' : '') + (mode ? '(' + mode + ')' : ''),
    obs: { removeSentEarly: removeSentEarly, exports: u.env.exports.length, items: items, removedFirst: removedFirst,
      removedAtEnd: Boolean(W.S.images.A.removed), current: s.id },
    ok: u.env.exports.length === 1 && items.length === 1 && items[0].indexOf('A:') === 0 && items[0].indexOf('"K1"') >= 0
      && removeSentEarly && !removedFirst && !W.S.images.A.removed && s.id === 'A' && Boolean(s.errors.remove) };
}

/* R2-03(재수정 3차): 물체 빼기(e1)의 답을 붙잡은 채 다른 설정을 바꿔 분석이 끝나고(판 v+2) 그 장을 받은 뒤 e1 의 답(v+1)이 늦게 닿음. 그
   뒤 Ctrl+Z 는 v+2 로 나가 받아들여짐. 흉내(규칙 변종 noClone + 화면 흉내 infoWrite)는 규칙의 장과 화면의 사진 정보가 같은 물건이고
   늦은 답이 그 판 번호를 낮춰 되돌리기가 409 로 거절됨.
   [재수정 4차 (나)] 내 분석 요청은 보낸 물체 빼기의 답 뒤에 나가므로, e1 의 답보다 먼저 판 v+2 를 만드는 설정 바꾸기는 다른 창(w2)이
   하고, w1 은 연결이 돌아와 다시 물은 사진 정보로 그 장(v+2)을 받습니다 */
async function r203(both2) {
  const W = world(both2 ? { sync: 'noClone', mode: 'infoWrite' } : {});
  await open(W, 'w1', 'A');
  await open(W, 'w2', 'A');
  const u = W.uis.w1;
  say(W, 'w1 사용자: 물체 빼기(2)(답 붙잡음)');
  u.editRequest('/edit', { action: 'exclude', labels: [2] });
  await flush(W);
  srv(W, { who: 'w1', kind: 'edit' }, 'E1');
  await online(W, 'w2');
  await both(W, { who: 'w2', kind: 'info' });
  await act(W, 'w2', { t: 'change', change: { settings: { k: 'K1' } } }, '다른 창 모양 단추 K1');
  const rest = async () => {
    for (let g = 0; g < 50; g += 1) {                                 // e1 의 답만 붙잡고 나머지를 다 돌림
      const m = W.net.find((x) => x.tag !== 'E1' && (x.phase === 'req' || x.phase === 'ans'
        || (x.phase === 'poll' && W.S.jobs[x.job] && W.S.jobs[x.job].status !== 'queued')));
      if (m) {
        if (m.phase === 'req') { srv(W, { who: m.who, kind: m.kind, id: m.id, tag: m.tag }); }
        else if (m.phase === 'ans') { await rcv(W, { who: m.who, kind: m.kind, id: m.id, tag: m.tag }); }
        else { await end(W, m.who, m.job); }
        continue;
      }
      if (W.S.queue.length) { job(W, 'done'); continue; }
      break;
    }
  };
  await rest();
  await online(W, 'w1');                                              // w1 이 v+2 의 장을 받음
  await rest();
  const vBefore = W.S.images.A.version;
  await rcv(W, { tag: 'E1' });                                        // 늦은 편집의 답
  await drain(W);
  await undo(W, 'w1');
  const undoReq = W.net.find((m) => m.kind === 'undo');
  const base = undoReq ? undoReq.body.base_version : null;
  await drain(W);
  // [재수정 5차 P1] w2 가 바꾼 뒤라 첫 Ctrl+Z 는 서버가 판 번호와 상관없이 409 other_changed 로 받지 않습니다(맞닿음). 다시 누르면 받음.
  // 늦은 답이 판 번호를 낮추지 않는지는 실은 판 번호(base)로 봅니다(흉내는 낮은 판을 실음)
  const firstErr = Object.keys(screen(W, 'w1').errors);
  await undo(W, 'w1');
  await drain(W);
  const s = screen(W, 'w1');
  return { W: W, name: 'R2-03 늦은 편집의 답 뒤의 Ctrl+Z' + (both2 ? '(noClone+infoWrite)' : ''),
    obs: { serverVersionBefore: vBefore, undoBase: base, firstErrors: firstErr, errors: Object.keys(s.errors), serverVersion: W.S.images.A.version },
    ok: both2 ? base !== vBefore : (base === vBefore && firstErr.indexOf('edit') >= 0 && W.S.images.A.version === vBefore + 1) };
}

/* R2-04(재수정 3차): A 의 축척 요청이 답을 기다리는 동안 분석 전 사진 B(되돌릴 것 없음)로 옮겨 Ctrl+Z. 되돌릴 것이 없으므로 보내지 않고
   글도 없음(다른 사진의 줄은 막지 않음). 규칙 변종 noNothingCheck 는 보내서 '되돌릴 것이 없습니다' 409 글이 남음 */
async function r204(variant) {
  const W = world({ sync: variant });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  await act(W, 'w1', { t: 'scale', scale: { method: 'dpi', dpi: 450 } }, 'A 의 dpi 450(답 붙잡음)');
  srv(W, { who: 'w1', kind: 'scale' }, 'S1');
  await select(W, 'w1', 'B');
  for (let g = 0; g < 20; g += 1) {
    const m = W.net.find((x) => x.tag !== 'S1' && x.id === 'B' && (x.phase === 'req' || x.phase === 'ans'));
    if (!m) { break; }
    if (m.phase === 'req') { srv(W, { who: m.who, kind: m.kind, id: m.id }); } else { await rcv(W, { who: m.who, kind: m.kind, id: m.id }); }
  }
  await undo(W, 'w1');
  const sentUndo = W.net.some((m) => m.kind === 'undo');
  await drain(W);
  const s = screen(W, 'w1');
  return { W: W, name: 'R2-04 다른 사진의 축척이 도는 동안 되돌릴 것 없는 사진의 Ctrl+Z' + (variant ? '(변종 ' + variant + ')' : ''),
    obs: { current: s.id, sentUndo: sentUndo, errors: Object.keys(s.errors) },
    ok: variant ? (sentUndo || Boolean(s.errors.edit)) : (s.id === 'B' && !sentUndo && !s.errors.edit) };
}

/* R2-05(재수정 3차 → 6차): 물체 빼기의 답만 기다리는 동안 Ctrl+S. [재수정 6차] 바로 예약을 보내고(서버가 창마다 차례로 처리하므로 앞서 보낸
   빼기 뒤의 A 를 정함) 기다리는 것이 없어 '…끝나면 이어서 내보냅니다' 알림도 띄우지 않음(재수정 5차까지는 '앞서 누른 작업이 끝나면…').
   규칙 변종 toastRunning 은 이 경우 다른 끝을 내지 않아(알림을 띄우는 갈래에 닿지 않음) 지웠습니다 */
async function r205(variant) {
  const W = world({ sync: variant });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  say(W, 'w1 사용자: 물체 빼기(2)(답 붙잡음)');
  u.editRequest('/edit', { action: 'exclude', labels: [2] });
  await flush(W);
  const toastsBefore = u.env.toasts.length;
  await act(W, 'w1', { t: 'export', payload: { images: ['A'] }, ids: null }, 'Ctrl+S');
  const shown = u.env.toasts.slice(toastsBefore);
  await drain(W);
  return { W: W, name: 'R2-05 편집의 답만 기다릴 때의 이어 내보내기 알림' + (variant ? '(변종 ' + variant + ')' : ''),
    obs: { toasts: shown, exports: u.env.exports.length },
    ok: u.env.exports.length === 1 && shown.length === 0 };
}

/* R2-07(재수정 3차): 표에서 물체를 고른 뒤 Ctrl+Z(분석을 되돌림). 그 답이 받아들여져 그 장이 가리키는 분석이 바뀌면 고른 물체를 비움(물체
   번호가 다른 물체일 수 있음). 그래서 그 뒤의 Delete 는 아무것도 하지 않고, 답 전에 누른 Delete 는 규칙이 보내지 않음(edit-stale): 두 차례의
   끝(뺀 물체)이 같음. 화면 흉내 keepSelection 은 고른 것을 남김 */
async function r207(mode) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, '모양 단추 K1(분석이 바뀜)');
  await drain(W);
  u.state.selection = new Set([2]);
  say(W, 'w1 사용자: 2번 물체를 고름');
  await undo(W, 'w1');                                                 // 분석을 되돌림
  await drain(W);
  const kept = Array.from(u.state.selection);
  return { W: W, name: 'R2-07 되돌리기로 분석이 바뀌면 고른 물체를 비움' + (mode ? '(' + mode + ')' : ''),
    obs: { selection: kept, serverK: W.S.images.A.settings.given.k },
    ok: W.S.images.A.settings.given.k !== 'K1' && (mode ? kept.length === 1 : kept.length === 0) };
}

/* R3-05(재수정 4차): [내보내기]를 누른 뒤 세 때(예약 요청이 가는 동안, 그 답 뒤 작업을 따라가는 동안, 끝난 뒤)에 목록에서 B 를 뺌.
   [재수정 6차] 잠금이 없어 세 때 모두 바로 보내 빠지고, 서버가 예약이 닿은 때(누른 때)의 B 를 정하므로 내보낸 내용에는 세 때 모두 B 가
   들어감(분석한 사진). 거절 글('내보내는 중에는…')도 없음 */
async function r305(mode, when) {
  const W = world({ mode: mode, analyzedB: true });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  await act(W, 'w1', { t: 'export', payload: { imageIds: null, definition: null }, ids: null }, 'Ctrl+S');
  if (when !== 'flight') { await both(W, { who: 'w1', kind: 'export' }); }   // 예약 요청의 답이 닿음(작업은 아직 따라가는 중)
  if (when === 'after') { await drain(W); }
  const busy = u.state.busy.has('export');
  const toasts0 = u.env.toasts.length;
  await removeImage(W, 'w1', 'B');
  const sent = W.net.some((m) => m.kind === 'remove');
  await drain(W);
  const toasts = u.env.toasts.slice(toasts0);
  const removed = Boolean(W.S.images.B.removed);
  const rec = exportRecord(W, 'e1');
  const items = rec && rec.items ? rec.items.map((x) => x.split(':')[0]) : [];
  const label = when === 'flight' ? '요청이 가는 동안' : (when === 'job' ? '요청의 답 뒤 작업 중' : '끝난 뒤');
  return { W: W, name: 'R3-05 내보내기를 누른 뒤의 목록 빼기(' + label + ')' + (mode ? '(' + mode + ')' : ''),
    obs: { busy: busy, sent: sent, removed: removed, items: items, toasts: toasts, busyEnd: u.state.busy.has('export') },
    ok: sent && removed && items.join() === 'A,B' && toasts.indexOf(TEXTS.exportBusy) < 0 && !u.state.busy.has('export')
      && (when === 'after' ? !busy : busy) };
}

/* R3-07(재수정 4차): 결과(표·윤곽) 물음이 404 not_found_image(그사이 사진이 목록에서 빠짐)이면 '사진 번호 …을(를) 찾지 못했습니다' 오류
   글 대신 목록을 다시 받습니다(규칙이 '빠짐'으로 처리). 진짜 loadResult 만 떼어 가짜 request 로 돌립니다. 흉내 resultErr 는 예전 catch
   (not_analyzed 만 따로 봄) */
const RESULT_VARIANTS = {
  resultErr: [{ find: "      if (e instanceof ApiError && e.status === 404 && e.code === 'not_found_image') {\n", replace: '      if (false) {\n' }],
};
function resultHarness(appText) {
  const parts = ["'use strict';", blockText(appText, '  const TEXT = {'), classText(appText, 'ApiError'), classText(appText, 'NetworkError'),
    'const state = env.state;',
    'function request(method, url, body, options) { return env.request(method, url, body, options); }',
    "function dropResult() { env.calls.push('dropResult'); }",
    "function refreshList() { env.calls.push('refreshList'); }",
    "function reportError(source, e) { env.calls.push('reportError:' + source + ':' + (e && e.code)); }",
    "function adoptResult() { env.calls.push('adoptResult'); }",
    fnText(appText, 'loadResult'),
    'return { loadResult: loadResult, ApiError: ApiError };'];
  // eslint-disable-next-line no-new-func
  return new Function('env', parts.join('\n'));
}
async function r307(mode, moved) {
  let text = APP_TEXT;
  for (const e of (mode ? RESULT_VARIANTS[mode] : [])) { text = replaceOnce(text, e.find, e.replace, '결과 흉내 ' + mode); }
  const env = { calls: [], state: { currentId: 'A', seq: { result: 0 }, version: 1 } };
  const h = resultHarness(text)(env);
  env.request = (method, url) => {
    if (moved) { env.state.currentId = 'B'; }                       // 답을 기다리는 동안 다른 사진으로 옮김
    return Promise.reject(new h.ApiError(404, { error: { code: 'not_found_image', message: '사진 번호 A 을(를) 찾지 못했습니다.' } }));
  };
  await h.loadResult(0);
  const errs = env.calls.filter((c) => c.indexOf('reportError') === 0);
  const relist = env.calls.filter((c) => c === 'refreshList').length;
  const W = { problems: [], log: env.calls.slice() };
  let ok;
  if (mode) { ok = errs.length > 0; } else { ok = errs.length === 0 && relist === (moved ? 0 : 1); }
  return { W: W, name: 'R3-07 결과 물음의 404' + (moved ? '(그사이 다른 사진으로 옮김)' : '') + (mode ? '(' + mode + ')' : ''),
    obs: { calls: env.calls }, ok: ok };
}

/* R4-04(재수정 5차 → 6차): 분석이 도는 동안 Ctrl+S 뒤 또 Ctrl+S. [재수정 6차] 두 번 누르면 두 번 내보냅니다(예약 둘. 둘 다 누를 때 돌던
   분석(K1)의 결과를 넣음). '내보내는 중'은 둘 다 끝나야 꺼짐. 흉내 exportOnce 는 재수정 4·5차처럼 내보내는 중의 둘째 누름을 받지 않음
   (앞 내보내기의 끝이 둘째 누름 앞에 닿았는지에 따라 한 번·두 번으로 갈리던 것) */
async function r404(mode) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  await act(W, 'w1', { t: 'change', change: { settings: { k: 'K1' } } }, 'K1(분석이 돎)');
  srv(W, { who: 'w1', kind: 'analyze' });
  say(W, 'w1 사용자: Ctrl+S');
  u.startExport();
  await flush(W);
  const busyFirst = u.state.busy.has('export');
  say(W, 'w1 사용자: Ctrl+S 또');
  u.startExport();
  await flush(W);
  await drain(W);
  const recs = (W.S.exportsDone || []).map((r) => ({ job: r.job, items: r.items || [], error: r.error || null }));
  const busyEnd = u.state.busy.has('export');
  const last = u.state.lastExport ? u.state.lastExport.export_id : null;
  const obs = { busyFirst: busyFirst, exports: u.env.exports.length, recs: recs, busyEnd: busyEnd, last: last,
    toasts: u.env.toasts.filter((x) => x === TEXTS.exportBusy).length };
  const k1 = (r) => r.items.length === 1 && r.items[0].indexOf('"K1"') >= 0;
  return { W: W, name: 'R4-04 내보내는 중의 둘째 Ctrl+S' + (mode ? '(' + mode + ')' : ''), obs: obs,
    ok: mode ? (u.env.exports.length === 1 && obs.toasts === 1)
      : (busyFirst && u.env.exports.length === 2 && recs.length === 2 && recs.every(k1) && !busyEnd && last === 'e2' && obs.toasts === 0) };
}

/* R5-01(재수정 6차) 화면 쪽 (가): 내보내기를 두 번 눌렀고 첫째가 오류로 끝남. 그 오류의 끝이 둘째 누름 앞에 닿든(order='before') 뒤에
   닿든('after') 끝에 남는 글은 같음(둘째를 누를 때 내보내기 글을 지우고, 앞 누름의 늦은 오류는 띄우지 않음). 흉내 olderErr 는 늦게 닿은 앞
   오류를 띄움 */
async function r501err(mode, order) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  say(W, 'w1 사용자: Ctrl+S(첫째)');
  u.startExport();
  await flush(W);
  await both(W, { who: 'w1', kind: 'export' });
  const r1 = exportRecord(W, 'e1');
  if (r1) { r1.error = 'same_name'; delete r1.items; say(W, '서버: 첫째 내보내기가 오류(same_name)로 끝남'); }
  if (order === 'before') { await expEnd(W, { who: 'w1', job: 'e1' }); }
  say(W, 'w1 사용자: Ctrl+S(둘째)');
  u.startExport();
  await flush(W);
  await both(W, { who: 'w1', kind: 'export' });
  await expEnd(W, { who: 'w1', job: 'e2' });
  if (order === 'after') { await expEnd(W, { who: 'w1', job: 'e1' }); }
  await drain(W);
  const s = screen(W, 'w1');
  const obs = { errors: Object.keys(s.errors), fails: u.env.exportFails.slice(), last: u.state.lastExport ? u.state.lastExport.export_id : null };
  return { W: W, name: 'R5-01 앞 내보내기의 오류가 둘째 누름 ' + (order === 'before' ? '앞' : '뒤') + '에 닿음' + (mode ? '(' + mode + ')' : ''),
    obs: obs,
    ok: mode ? obs.fails.length === 1 && order === 'after' && obs.last === 'e2'
      : (!s.errors.export && obs.last === 'e2' && (order === 'before' ? obs.fails.length === 1 : obs.fails.length === 0)) };
}

/* R5-01(재수정 6차) 화면 쪽 (나): 두 내보내기의 끝이 거꾸로 닿음(둘째가 먼저). 마지막 내보내기 기록은 서버가 나중에 끝낸 것(결과 폴더
   번호 e2). 흉내 lastAny 는 닿은 차례대로 바꿔 첫째(e1)가 남음 */
async function r501last(mode) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  say(W, 'w1 사용자: Ctrl+S 두 번');
  u.startExport();
  u.startExport();
  await flush(W);
  await both(W, { who: 'w1', kind: 'export' });
  await both(W, { who: 'w1', kind: 'export' });
  await expEnd(W, { who: 'w1', job: 'e2' });
  await expEnd(W, { who: 'w1', job: 'e1' });
  await drain(W);
  const last = u.state.lastExport ? u.state.lastExport.export_id : null;
  return { W: W, name: 'R5-01 두 내보내기의 끝이 거꾸로 닿음' + (mode ? '(' + mode + ')' : ''), obs: { last: last, exports: u.env.exports.length },
    ok: u.env.exports.length === 2 && (mode ? last === 'e1' : last === 'e2') };
}

/* R5-03(재수정 6차) 화면 쪽: [같은 폴더에 적용]은 규칙의 줄 명령(A 줄의 앞 편집의 답 뒤에 나감)이고, 받아들여지면 몇 장에 적용했는지
   알리고 목록을 다시 받음. 편집의 답이 누름 앞에 닿든(order='before') 뒤에 닿든('after') 서버가 받아들임(화면 이름으로 판정)
   [재수정 7차 R6-02] 폴더 적용도 누를 때 나갑니다(편집 답 나중이면 편집의 답 전에 나감: sentBeforeEdit). 서버가 창의 차례로 편집 뒤에 처리 */
async function r503(mode, order) {
  const W = world({ mode: mode, analyzedB: true });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  say(W, 'w1 사용자: 물체 빼기(2)');
  u.editRequest('/edit', { action: 'exclude', labels: [2] });
  await flush(W);
  if (order === 'before') { await drain(W); }
  say(W, 'w1 사용자: [같은 폴더에 적용]');
  u.applyScaleToFolder();
  await flush(W);
  const sentBeforeEdit = order === 'after' && W.net.some((m) => m.kind === 'folder');
  await drain(W);
  const s = screen(W, 'w1');
  const told = u.env.toasts.filter((x) => x.indexOf('같은 폴더') === 0).length;
  return { W: W, name: 'R5-03 같은 폴더에 적용(편집 답 ' + (order === 'before' ? '먼저' : '나중') + ')' + (mode ? '(' + mode + ')' : ''),
    obs: { sentBeforeEdit: sentBeforeEdit, told: told, scaleErrors: u.env.scaleErrors.filter((e) => e), errors: Object.keys(s.errors) },
    ok: (order === 'after' ? sentBeforeEdit : true) && told === 1 && u.env.scaleErrors.filter((e) => e).length === 0
      && Object.keys(s.errors).length === 0 };
}

/* R4-06(재수정 5차): 보던 사진 A 를 다른 창이 목록에서 뺀 뒤(이 창은 아직 모름) 물체 빼기를 누름 → 서버 404 not_found_image. 화면은 오류 글을
   띄우지 않고 규칙이 '빠짐'으로 처리(목록을 다시 받고 화면을 비움): 목록 물음으로 먼저 알았을 때와 끝이 같음. 흉내 edit404Err 는 예전처럼
   '사진 번호 …을(를) 찾지 못했습니다' 글을 띄움 */
async function r406(mode) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  say(W, '다른 창이 A 를 목록에서 뺌(서버)');
  Server.removeImage(W.S, 'A');
  say(W, 'w1 사용자: 물체 빼기(2)');
  const said0 = u.env.said.length;
  u.editRequest('/edit', { action: 'exclude', labels: [2] });
  await flush(W);
  await drain(W);
  const s = screen(W, 'w1');
  // 잠깐이라도 띄운 오류 글은 읽어 주기(announce)에 남습니다(뒤따른 '빠짐'이 오류 칸을 비워도). 모형 서버의 404 에는 글이 없어
  // 화면이 기본 오류 글(TEXT.fallbackMessage)을 띄움
  const flashed = u.env.said.slice(said0).filter((x) => x.indexOf('찾지 못했습니다') >= 0 || x.indexOf('뜻밖의 오류') >= 0).length;
  const obs = { errors: Object.keys(s.errors), flashed: flashed, current: s.id, gone: Boolean(u.state.sync.images.A && u.state.sync.images.A.gone) };
  return { W: W, name: 'R4-06 다른 창이 뺀 사진의 물체 빼기(404)' + (mode ? '(' + mode + ')' : ''), obs: obs,
    ok: mode ? flashed > 0 : (obs.errors.length === 0 && flashed === 0 && obs.current === null && obs.gone) };
}

/* [재수정 7차, 2026-12-18] 오류 글 자리의 주인. w1 이 물체를 빼고(E1, 서버 200) 그 답을 받기 전에, 다른 창이 그 사진을 바꾼 뒤(서버),
   w1 이 Ctrl+Z 를 누름(누를 때 나감. 서버 409 other_changed). late: 되돌리기의 거절이 먼저 닿고 E1 의 답 200 이 나중에 닿음 /
   아니면 E1 의 답이 먼저. 두 차례 모두 끝에 그 거절 글이 남아야 맞음(가장 나중에 보낸 요청이 그 자리를 정함).
   흉내 editLateClear 는 late 에서 늦게 닿은 E1 의 답이 그 글을 지움 */
async function r7slot(mode, late) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  say(W, 'w1 사용자: 물체 빼기(2)');
  u.editRequest('/edit', { action: 'exclude', labels: [2] });
  await flush(W);
  srv(W, { who: 'w1', kind: 'edit' }, 'E1');
  say(W, '다른 창이 A 의 물체를 뺌(서버)');
  Server.edit(W.S, 'A', W.S.images.A.version, 'w2');
  await undo(W, 'w1');
  const sentAtPress = W.net.some((m) => m.kind === 'undo');
  const un = srv(W, { who: 'w1', kind: 'undo' }, 'U1');
  if (late) { await rcv(W, { tag: 'U1' }); await rcv(W, { tag: 'E1' }); } else { await rcv(W, { tag: 'E1' }); await rcv(W, { tag: 'U1' }); }
  await drain(W);
  const s = screen(W, 'w1');
  const obs = { sentAtPress: sentAtPress, undo: un.res.http, code: un.res.error ? un.res.error.code : null, errors: Object.keys(s.errors) };
  const want = mode && late ? obs.errors.indexOf('edit') < 0 : obs.errors.indexOf('edit') >= 0;
  return { W: W, name: 'R7 오류 글 자리: 빼기의 답이 되돌리기의 거절보다 ' + (late ? '나중' : '먼저') + (mode ? '(' + mode + ')' : ''), obs: obs,
    ok: sentAtPress && obs.undo === 409 && obs.code === 'other_changed' && want };
}

/* [재수정 7차, 2026-12-18] 축척 오류 글 자리의 주인. 다른 창이 A 를 바꾼 뒤(서버), w1 이 dpi 300(S1. 서버 409 other_changed)을 누르고
   이어 dpi 450(S2. 서버가 받음)을 누름. late: S1 의 거절이 S2 의 누름 뒤에 닿음 / 아니면 S2 의 누름 앞에 닿음(그 누름이 글을 지움).
   두 차례 모두 끝에 축척 오류 글이 없어야 맞음(가장 나중에 누른 요청이 그 자리를 정함). 흉내 scaleLateShow 는 late 에서 그 글이 남음 */
async function r7slotScale(mode, late) {
  const W = world({ mode: mode });
  await open(W, 'w1', 'A');
  const u = W.uis.w1;
  say(W, '다른 창이 A 의 물체를 뺌(서버)');
  Server.edit(W.S, 'A', W.S.images.A.version, 'w2');
  say(W, 'w1 사용자: dpi 300 (putScale)');
  u.putScale({ method: 'dpi', dpi: 300 });
  await flush(W);
  const s1 = srv(W, { who: 'w1', kind: 'scale' }, 'S1');
  if (!late) { await rcv(W, { tag: 'S1' }); }
  const shownBefore = u.env.scaleErrors.filter((e) => e).length;
  say(W, 'w1 사용자: dpi 450 (putScale)');
  u.putScale({ method: 'dpi', dpi: 450 });
  await flush(W);
  const sentAtPress = W.net.filter((m) => m.kind === 'scale' && !m.tag).length === 1;
  const s2 = srv(W, { who: 'w1', kind: 'scale' }, 'S2');
  await rcv(W, { tag: 'S2' });
  if (late) { await rcv(W, { tag: 'S1' }); }
  await drain(W);
  await flush(W);
  const s = screen(W, 'w1');
  const last = u.env.scaleErrors.length ? u.env.scaleErrors[u.env.scaleErrors.length - 1] : null;
  const obs = { sentAtPress: sentAtPress, s1: s1.res.http, code: s1.res.error ? s1.res.error.code : null, s2: s2.res.http,
    shownBefore: shownBefore, last: last, serverScale: s.server.scale };
  const want = mode && late ? last === 'other_changed' : last === null;
  return { W: W, name: 'R7 오류 글 자리: 축척의 거절이 다음 축척 누름보다 ' + (late ? '나중' : '먼저') + (mode ? '(' + mode + ')' : ''), obs: obs,
    ok: sentAtPress && obs.s1 === 409 && obs.code === 'other_changed' && obs.s2 === 200 && obs.serverScale === 'dpi:450'
      && shownBefore === (late ? 0 : 1) && want };
}

/* [재수정 7차, 2026-12-18] 목록에서 빼기 오류 글 자리의 주인. 다른 창이 건 A 의 분석이 서버에서 기다리는 동안 w1 이 A 를 빼고(R1. 서버
   409 busy) 이어 B 를 뺌(R2. 서버가 받음). late: R1 의 거절이 R2 의 누름 뒤에 닿음 / 아니면 R2 의 누름 앞에 닿음(그 누름이 글을 지움).
   두 차례 모두 끝에 빼기 오류 글이 없어야 맞음. 흉내 removeLateShow 는 late 에서 그 글이 남음 */
async function r7slotRemove(mode, late) {
  const W = world({ mode: mode, analyzedB: true });
  await open(W, 'w1', 'A');
  await open(W, 'w2', 'A');
  await act(W, 'w2', { t: 'change', change: { settings: { k: 'K1' } } }, 'w2 모양 단추 K1');
  await both(W, { who: 'w2', kind: 'analyze' });                      // 서버에 A 의 기다리는 분석(w1 은 아직 모름)
  const u = W.uis.w1;
  await removeImage(W, 'w1', 'A');
  const r1 = srv(W, { who: 'w1', kind: 'remove' }, 'R1');
  if (!late) { await rcv(W, { tag: 'R1' }); }
  const shownBefore = u.state.errors.some((x) => x.source === 'remove');
  await removeImage(W, 'w1', 'B');
  const sentAtPress = W.net.filter((m) => m.kind === 'remove' && !m.tag).length === 1;
  const r2 = srv(W, { who: 'w1', kind: 'remove' }, 'R2');
  await rcv(W, { tag: 'R2' });
  if (late) { await rcv(W, { tag: 'R1' }); }
  await flush(W);
  const shownEnd = u.state.errors.some((x) => x.source === 'remove');
  const obs = { sentAtPress: sentAtPress, r1: r1.res.http, code: r1.res.error ? r1.res.error.code : null, r2: r2.res.http,
    shownBefore: shownBefore, shownEnd: shownEnd, removedB: Boolean(W.S.images.B.removed), removedA: Boolean(W.S.images.A.removed) };
  return { W: W, name: 'R7 오류 글 자리: 빼기의 거절이 다음 빼기 누름보다 ' + (late ? '나중' : '먼저') + (mode ? '(' + mode + ')' : ''), obs: obs,
    ok: sentAtPress && obs.r1 === 409 && obs.code === 'busy' && obs.r2 === 200 && obs.removedB && !obs.removedA
      && shownBefore === !late && shownEnd === Boolean(mode && late) };
}

const CASES = [
  () => f1(''), () => f1('two-gates'), () => f1b(''), () => f1b('two-gates'),
  () => f4(''), () => f4('dedupe'), () => f4b(),
  () => f5(), () => f5d(''), () => f5d('noReload'), () => f5s(''), () => f5s('reloadAny'),
  () => f6(false), () => f6(true), () => f8(),
  () => f9a(''), () => f9a('noRejectErr'), () => f9b(), () => f9c(), () => f9d(''), () => f9d('unsentOnly'),
  () => f11(''), () => f11('exportAll'),
  () => d4(''), () => d4('D4-noRewait'), () => d5(''), () => d5('D5-noOpened'), () => d6(''), () => d6('D6-anyAsk'),
  () => f12(''), () => f12('dropNoHide'),
  () => r101(''), () => r101('goneFirstClears'), () => r106(''), () => r106('editDrop'),
  () => r103(''), () => r103('dpiSyncAny'), () => r104(''), () => r104('queuedScaleDrop'),
  // 재수정 3차(2026-12-12): R2-01~R2-07 의 화면 쪽. 괄호 안은 고친 줄을 되돌린 흉내·변종(같은 걸음에서 다른 끝)
  // [재수정 6차] r202('noExported') 는 지웠습니다(규칙이 exported 를 셈에만 써 흉내가 다른 끝을 내지 않음)
  () => r201('edit'), () => r201('undo'), () => r202('', false), () => r202('', true),
  () => r203(false), () => r203(true), () => r204(''), () => r204('noNothingCheck'), () => r205(''),
  () => r207(''), () => r207('keepSelection'),
  // 재수정 4차(2026-12-12): R3-05·R3-07 의 화면 쪽
  () => r305('', 'flight'), () => r305('', 'job'), () => r305('', 'after'),
  () => r307('', false), () => r307('', true), () => r307('resultErr', false),
  // 재수정 5차(2026-12-12): R4-04·R4-06 의 화면 쪽
  () => r404(''), () => r406(''), () => r406('edit404Err'),
  // 재수정 6차(2026-12-12): R4-04·R5-01·R5-03 의 화면 쪽
  () => r404('exportOnce'), () => r501err('', 'before'), () => r501err('', 'after'), () => r501err('olderErr', 'after'),
  () => r501last(''), () => r501last('lastAny'), () => r503('', 'before'), () => r503('', 'after'),
  // 재수정 7차(2026-12-18): 오류 글 자리의 주인(흉내 editLateClear)
  () => r7slot('', false), () => r7slot('', true), () => r7slot('editLateClear', true),
  () => r7slotScale('', false), () => r7slotScale('', true), () => r7slotScale('scaleLateShow', true),
  () => r7slotRemove('', false), () => r7slotRemove('', true), () => r7slotRemove('removeLateShow', true),
];

const UNHANDLED = [];
process.on('unhandledRejection', (e) => { UNHANDLED.push(e && e.stack ? e.stack.split('\n').slice(0, 3).join(' | ') : String(e)); });

async function main() {
  const args = process.argv.slice(2);
  const json = args.indexOf('--json') >= 0;
  const vi = args.indexOf('-v');
  const verbose = vi >= 0 ? args[vi + 1] : null;
  const results = [];
  for (const run of CASES) {
    let r;
    const before = UNHANDLED.length;
    try {
      r = await run();
      await new Promise((ok) => setImmediate(ok));
    } catch (e) {
      r = { W: null, name: String(run).replace(/^\(\) => /, ''), obs: { thrown: String(e && e.stack ? e.stack.split('\n').slice(0, 4).join(' | ') : e) }, ok: false };
    }
    const problems = (r.W ? r.W.problems : []).concat(UNHANDLED.slice(before).map((s) => '처리되지 않은 거절: ' + s));
    const ok = r.ok === true && problems.length === 0;
    results.push({ case: r.name, ok: ok, obs: r.obs, problems: problems });
    console.log(JSON.stringify({ case: r.name, ok: ok, obs: r.obs, problems: problems }));
    if (r.W && ((verbose && r.name.indexOf(verbose) === 0) || (!ok && !json && verbose === ''))) {
      console.log('=== ' + r.name + ' ===\n' + r.W.log.join('\n'));
    }
  }
  for (const d of TMP_DIRS) { fs.rmSync(d, { recursive: true, force: true }); }
  const good = results.filter((x) => x.ok).length;
  console.log('모두 맞음: ' + (good === results.length) + ' (' + good + '/' + results.length + ')');
  if (json) { console.log(JSON.stringify({ summary: { total: results.length, ok: good, cases: results.map((x) => ({ case: x.case, ok: x.ok })) } })); }
  process.exitCode = good === results.length ? 0 : 1;
}

if (require.main === module) { main(); }

module.exports = { buildUi, fnText, replaceOnce, APP_VARIANTS, LOCAL_SYNC, RESULT_VARIANTS, REAL, CASES };
