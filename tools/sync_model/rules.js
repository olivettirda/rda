'use strict';
/* 탐색기(explore.js, explore2.js)·걸음 도구(probes/)가 쓰는 규칙 파일과 서버 모형을 고르고, 답의 꼴을 맞춥니다.

   - 새 규칙: plantimg/app/static/sync.js 를 그대로 불러 씁니다(사본을 두지 않음. tests/unit/test_app_sync_orders.py 가 경로를 봄).
     변종을 돌릴 때만 환경 변수 PLANTIMG_SYNC_RULES 로 글자를 바꾼 사본(임시 폴더)을 줍니다.
   - 서버 모형: 이 폴더의 server_rules.js(진짜 Session 과의 차등 시험을 거친 것). 변종은 PLANTIMG_SYNC_SERVER 로 사본을 줍니다.
   - 답의 꼴: 서버 모형의 답은 status 를 HTTP 상태로 쓰고 사진의 목록 상태를 list_status 로, 설정을 {method, value, given} 으로
     둡니다. 진짜 서버의 꼴(화면 규칙 sync.js 가 받는 꼴)은 HTTP 상태가 http, 목록 상태가 status, 설정의 바탕이 resolved 입니다.
     toWire 가 모형의 답을 진짜 꼴로 바꿉니다(모형의 given 은 진짜의 resolved 와 같은 자리이므로 이름만 옮김).
   - 옛 규칙(old_rules.js: 01b85bf 와 그 앞 판의 app.js 를 옮긴 모형)은 모형의 꼴로 쓰였으므로 toModel 로 되돌려 넣고, 수동 방법의
     이름도 옛 꼴('M')과 진짜 꼴('manual') 사이에서 옮깁니다. 옛 규칙은 알려진 순서를 탐색기가 잡는지 보는 데만 씁니다. */
const path = require('path');

const SYNC_PATH = path.resolve(__dirname, '..', '..', 'plantimg', 'app', 'static', 'sync.js');
const SERVER_PATH = path.resolve(__dirname, 'server_rules.js');
const RECIPE = { default_method: 'otsu', defaults: { k: 'k0', t: 't0' }, settings: {} };

const clone = (x) => (x === undefined ? undefined : JSON.parse(JSON.stringify(x)));

function rulesPath() { return process.env.PLANTIMG_SYNC_RULES ? path.resolve(process.env.PLANTIMG_SYNC_RULES) : SYNC_PATH; }
function serverPath() { return process.env.PLANTIMG_SYNC_SERVER ? path.resolve(process.env.PLANTIMG_SYNC_SERVER) : SERVER_PATH; }
function server() { return require(serverPath()); }

function moveResolved(o) {
  if (o.settings && o.settings.given) { o.settings.resolved = o.settings.given; delete o.settings.given; }
  const p = o.sync && o.sync.pending;
  if (p && p.settings && p.settings.given) { p.settings.resolved = p.settings.given; delete p.settings.given; }
}

/** 서버 모형의 답 → 진짜 꼴 {http, …}. 409 의 state(사진 정보 한 장)도 같은 꼴로 */
function toWire(res) {
  const o = clone(res);
  const http = o.status;
  delete o.status;
  if (o.list_status !== undefined) { o.status = o.list_status; delete o.list_status; }
  o.http = http;
  moveResolved(o);
  if (o.state && typeof o.state === 'object') {
    delete o.state.status;
    if (o.state.list_status !== undefined) { o.state.status = o.state.list_status; delete o.state.list_status; }
    moveResolved(o.state);
  }
  return o;
}

const toOld = (m) => (m === 'manual' ? 'M' : m);
const fromOld = (m) => (typeof m === 'string' && m[0] === 'M' ? 'manual' : m);

function oldSettings(o) {
  if (o.settings) {
    if (o.settings.resolved) { o.settings.given = o.settings.resolved; delete o.settings.resolved; }
    o.settings.method = toOld(o.settings.method);
  }
  const p = o.sync && o.sync.pending;
  if (p && p.settings) {
    if (p.settings.resolved) { p.settings.given = p.settings.resolved; delete p.settings.resolved; }
    p.settings.method = toOld(p.settings.method);
  }
  if (o.sync && o.sync.done && o.sync.done.n_rows !== undefined) { o.sync.done.rows = o.sync.done.n_rows; }
}

/** 진짜 꼴의 답 → 옛 규칙(모형의 꼴) */
function toModel(res) {
  const o = clone(res);
  const listStatus = o.status;
  o.status = o.http;
  delete o.http;
  if (typeof listStatus === 'string') { o.list_status = listStatus; }
  oldSettings(o);
  if (o.state && typeof o.state === 'object') {
    const s = o.state;
    if (typeof s.status === 'string') { s.list_status = s.status; }
    s.status = 200;
    oldSettings(s);
  }
  return o;
}

/** 새 규칙(sync.js)을 탐색기의 꼴로 감쌉니다. 탐색기가 보는 값(overlayTokens 등)은 규칙의 상태를 읽기만 합니다 */
function wrapNew(Sync, file) {
  const slotKey = (slot) => (slot === 'method' || slot === 'value' ? slot : 's:' + slot);
  const C = {
    name: 'new', kind: 'new', file: file, raw: Sync,
    create: (me) => Sync.create(me, clone(RECIPE)),
    step: Sync.step,
    viewReady: Sync.viewReady,
    revOf: Sync.revOf,
    listTag: Sync.listTag,
    loadedOf: Sync.loadedOf,
    overlayTokens(st, id) {
      const im = st.images[id];
      return im ? Object.keys(im.ov).filter((s) => s !== 'reset').map((s) => im.ov[s].v) : [];
    },
    overlaySlot(st, id, slot) {
      const im = st.images[id];
      const o = im ? im.ov[slotKey(slot)] : undefined;
      return o ? o.v : undefined;
    },
    shownFlat(st, id) {
      const sh = Sync.shown(st, id);
      return sh ? { method: sh.method, value: sh.value === undefined ? null : sh.value, k: sh.resolved.k, t: sh.resolved.t } : null;
    },
    indicators: (st, id) => ({ running: Sync.running(st, id), waiting: Sync.waiting(st, id) }),
    knows(st, id) {
      const im = st.images[id];
      return im && im.snap ? { rev: im.rev, version: im.snap.version } : null;
    },
    hasError: (st, id) => Boolean(Sync.errorOf(st, id)),
    errorOf(st, id) { const e = Sync.errorOf(st, id); return e ? e.job : null; },
    epochOf(st, id) { const im = st.images[id]; return im ? im.epoch : 0; },
  };
  return C;
}

/** 옛 규칙(모형의 꼴)을 탐색기의 꼴로 감쌉니다 */
function wrapOld(Old, file) {
  return {
    name: 'old', kind: 'old', file: file, raw: Old,
    create: (me, recipe, flags) => Old.create(me, null, flags),
    step(st, ev) {
      let e = ev;
      if (ev.t === 'change' && ev.change && ev.change.method !== undefined) {
        e = Object.assign({}, ev, { change: Object.assign({}, ev.change, { method: toOld(ev.change.method) }) });
      }
      if (ev.t === 'reply') { e = Object.assign({}, ev, { res: toModel(ev.res) }); }
      return Old.step(st, e);
    },
    viewReady: Old.viewReady,
    overlayTokens: (st, id) => Old.overlayTokens(st, id).map(fromOld),
    overlaySlot(st, id, slot) { const v = Old.overlaySlot(st, id, slot); return slot === 'method' ? fromOld(v) : v; },
    shownFlat(st, id) {
      const r = Old.shownFlat(st, id);
      return r ? Object.assign({}, r, { method: fromOld(r.method) }) : r;
    },
    indicators: Old.indicators,
    knows: Old.knows,
  };
}

/** spec: 'new'(sync.js, 기본) | 'old'(old_rules.js: 01b85bf 와 그 앞 판) | 'v1'(old_rules_v1.js: 설계 1판의 규칙. 걸음 도구 셋이 1판에서
    무엇이 틀렸는지 보이는 데만 씀) */
function load(spec) {
  if (spec === 'old' || spec === 'v1') {
    const file = path.resolve(__dirname, spec === 'old' ? 'old_rules.js' : 'old_rules_v1.js');
    const w = wrapOld(require(file), file);
    w.name = spec;
    return w;
  }
  const file = rulesPath();
  return wrapNew(require(file), file);
}

module.exports = { SYNC_PATH, SERVER_PATH, RECIPE, load, server, serverPath, rulesPath, toWire, toModel, fromOld, toOld, clone };
