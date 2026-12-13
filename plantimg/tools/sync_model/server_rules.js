'use strict';
/* 서버 규칙의 모형(순수 함수). plantimg/app/session.py 와 jobs.py 의 규칙 가운데 순서 판정에 드는 것만 옮겼습니다.
   엔진·픽셀·뺀 물체 번호처럼 순서와 무관한 것은 뺐습니다(되돌리기 기록의 100단계·보관본 10개 한도는 넣었습니다).
   옮긴 곳은 함수마다 session.py 의 함수 이름으로 적었습니다. 설계 단계의 서버 모형에서 옮겼습니다(docs/PHASE4_PLAN.md 24장).
   이 모형이 진짜 Session 과 같은지는 차등 시험이 봅니다: tools/sync_model/diff_trace.py 가 진짜 Session 에 아무 순서를 넣어
   걸음마다의 관찰값을 적고, tools/sync_model/diff_check.js 가 같은 순서를 이 모형에 넣어 견줍니다
   (tests/unit/test_app_sync_server_model.py).

   모형의 값
     설정 {method, value, given: {k, t}}. method 가 'M' 으로 시작하면(또는 'manual') 수동 값입니다(value 가 있어야 함).
     축척은 글자 하나(token): 'none', 'dpi:300.0', 시나리오의 's0'·'s1' 같은 이름. 뒤에 '@f' 가 붙으면 같은 폴더에서 가져온
     축척입니다(apply_scale_to_folder. 진짜 축척 dict 의 'applied_from'). 계측 값이 같은지는 '@' 앞만 견줍니다(_same_scale),
     사진 정보의 scale_changed 는 글자 전체를 견줍니다(진짜 서버는 dict 전체를 견줌: pend['scale'] != img.scale).

   opts
     sync        (기본 참) 서버가 보태는 sync(rev, opened, pending 의 acks·since·by·scale_changed·warnings, applied, seen,
                 fails, done)를 함께 계산합니다. 거짓이면 01b85bf 의 서버 그대로입니다(보탠 값이 답에 없음).
     trackLoaded 서버가 메모리에 둔 사진(current_id)을 따라갑니다(사진 정보의 loaded). 거짓이면 loaded 는 늘 참.
     failsKeep   sync.fails 의 수(기본 8, SYNC_FAILS_KEEP). namesKeep 화면 이름 수(기본 16, SYNC_NAMES_KEEP).

   보탠 것(진짜 서버와 같은 규칙. PHASE4_PLAN 24장, 사용자 결정 D5·D8)
     rev      사진마다의 번호. 판 번호(version)·기다리는 요청(pending)이 바뀔 때, 목록에서 빼거나 다시 열 때 오릅니다(bump).
              진짜 서버의 rev 는 실행 전체에 하나라 값은 다르고, 차등 시험은 '어느 걸음에서 올랐는지'만 견줍니다.
     S.clock  목록 전체의 번호(GET /api/state 의 rev). 사진의 rev 가 오르거나 사진을 열고 뺄 때 오릅니다.
     opened   열기 번호(D5). 사진을 처음 열 때와 뺀 사진을 다시 열 때 서버 전체에서 하나씩 커지는 수(S.openClock).
              분석·축척 요청 본문의 opened 가 정수이고 지금 것과 다르면 판 번호보다 먼저 409 stale_request.
     seen / pending.acks / pending.since / pending.by / applied / fails / done — PHASE4_PLAN 24장 그대로.
     names    화면 이름을 쓴 차례(namesKeep 개를 넘으면 가장 오래 쓰지 않은 이름을 seen·applied·pending 의 acks·by 에서 지움).
     load(S, id, body, how)   사진 읽기·다시 읽기. how.broken 이면 읽기 실패(D8: 진짜 서버의 JobError → img.error, 판 번호 +1,
                              메모리의 사진을 버림), 파일이 바뀌었으면(img.fileChanged) 앞 분석·기록을 지우고 축척을 처음 값으로.
     applyFolder(S, id, body) 같은 폴더에 축척 적용(D8. apply_scale_to_folder): 대상마다 계측 값이 다르면 기록에 넣고 축척을
                              '@f' 로 바꾸며 판 번호 +1. 이 사진이나 대상이 바쁘면 409 busy(그 사진의 state).
     사진의 목록 상태(list_status): 분석했으면 분석한 축척과 지금 축척의 계측 값이 같을 때 'analyzed', 다르면 'stale',
                              분석 전이면 읽기 오류가 있을 때 'failed', 아니면 'ready'(읽은 적 없으면 'new').
     [재수정 5차 P1] clients 세션이 아는 화면 이름(요청에 이름을 실어 온 화면, CLIENTS_KEEP 개). dirty 사진마다, 그 화면이 마지막으로
              맞닿은 뒤(읽기 요청, 받아들여지거나 other_changed 로 거절된 줄 명령) 남(다른 이름·이름 없는 요청·남이 함께 실은 분석 작업)이
              판을 올린 화면들. 이름을 실은 줄 명령(편집·되돌리기·다시 하기·축척)은 판 번호를 보지 않고 dirty 면 409 other_changed.
              파일 쪽 판 올림(읽기)은 누구의 바꿈으로도 치지 않습니다(session._check_line·_sync_changed·_sync_known).
   답의 꼴: 모형의 답은 status 를 HTTP 상태로 씁니다(사진 정보의 목록 상태는 list_status). 실제 화면 규칙(sync.js)은 HTTP 상태를
   res.http 로 받으므로 탐색기·배선 시험이 옮겨 넣습니다. 오류 답은 {status, error: {code}, state?}. */

const FAILS_KEEP = 8;
const NAMES_KEEP = 16;
const HISTORY_LIMIT = 100;                                         // session.HISTORY_LIMIT
const ARCHIVE_LIMIT = 10;                                          // session.ARCHIVE_LIMIT
const NAME_MAX = 64;
const CLIENTS_KEEP = 64;                                           // session.SYNC_CLIENTS_KEEP
const DEFAULT_SETTINGS = { method: 'otsu', value: null, given: { k: 'k0', t: 't0' } };

function clone(x) { return x === undefined ? undefined : JSON.parse(JSON.stringify(x)); }

function newServer(opts) {
  return { opts: Object.assign({ sync: true }, opts || {}), images: {}, jobs: {}, queue: [], nextJob: 1, clock: 0,
    openClock: 0, current: null, clients: [], reserved: {}, pins: {}, exportSerial: 0, exportsDone: [], chained: {} };
}

/* 사진 하나(ImageState.__init__). analyzed 면 처음 축척으로 분석한 사진으로 시작합니다. folder 는 같은 폴더에 축척 적용의 대상을
   고를 때 씁니다(기본: 모두 같은 폴더) */
function addImage(S, id, analyzed, folder) {
  S.openClock += 1;
  S.images[id] = {
    id: id, folder: folder === undefined ? 'f' : folder, version: 1, settings: clone(DEFAULT_SETTINGS), scale: 's0',
    scale0: 's0', analyzed: Boolean(analyzed), aScale: analyzed ? 's0' : null, aid: analyzed ? 1 : null,
    aidSerial: analyzed ? 1 : 0, read: true, error: null,
    pending: null, undo: [], redo: [], removed: false, fileChanged: false, dirty: [],
    rev: 1, opened: S.openClock, fails: [], done: null, applied: {}, seen: {}, names: [], ex: 0, last: {}, srej: {}, retry: {},
  };
  S.clock += 1;
}

function isManual(method) { return typeof method === 'string' && (method[0] === 'M' || method === 'manual'); }
function scaleBase(tok) { return String(tok).split('@')[0]; }
function sameScale(a, b) { return scaleBase(a) === scaleBase(b); }                     // _same_scale
function validName(v) { return typeof v === 'string' && v.length > 0 && v.length <= NAME_MAX; }   // _sync_name
function validCount(v) { return typeof v === 'number' && Number.isInteger(v) && v >= 0; }        // _sync_count

/* ImageState.status */
function listStatus(img) {
  if (img.analyzed) { return sameScale(img.aScale, img.scale) ? 'analyzed' : 'stale'; }
  if (img.error) { return 'failed'; }
  return img.read ? 'ready' : 'new';
}

function err(status, code, extra) { return Object.assign({ status: status, error: { code: code } }, extra || {}); }

/* rev 를 올립니다(진짜 서버는 ImageState.version·pending 의 property 가 대입마다 올림). 목록 전체의 번호도 오릅니다 */
function bump(S, img) { img.rev += 1; S.clock += 1; }

/* ImageState.snapshot 에 해당: 되돌리기 기록 한 칸(aid 는 분석 결과 보관본 번호) */
function stateOf(img) {
  return { scale: img.scale, settings: clone(img.settings), analyzed: img.analyzed, aScale: img.aScale, aid: img.aid, ex: img.ex || 0 };
}
function restore(img, st) {
  img.scale = st.scale; img.settings = clone(st.settings); img.analyzed = st.analyzed; img.aScale = st.aScale; img.aid = st.aid;
  img.ex = st.ex || 0;
}

/* _push: 새 동작을 기록합니다(상태를 바꾼 뒤에 부름). 다시 하기 기록을 비우고, 100단계·보관본 10개를 넘으면 오래된 것부터
   지웁니다. 모형의 기록 칸은 '그 동작 앞의 상태'라 칸 k 의 뒤 상태는 칸 k+1 의 앞 상태(마지막 칸은 지금 상태)이므로,
   보관본을 쓰는 곳(_referenced)은 기록 칸들과 지금 상태의 aid 입니다 */
function push(img, before) {
  img.undo.push(before);
  img.redo = [];
  while (img.undo.length > HISTORY_LIMIT) { img.undo.shift(); }
  const refs = () => new Set(img.undo.map((e) => e.aid).concat([img.aid]).filter((a) => a !== null)).size;
  while (refs() > ARCHIVE_LIMIT && img.undo.length) { img.undo.shift(); }
}

/* _info 가운데 순서 판정에 쓰는 값. sync 는 _sync_view */
function info(S, id) {
  const img = S.images[id];
  if (!img || img.removed) { return err(404, 'not_found_image'); }
  const pend = img.pending;
  const out = {
    status: 200, id: img.id, version: img.version, busy: pend !== null, pending_job: pend ? pend.job_id : null,
    settings: clone(img.settings), scale: img.scale, analyzed: img.analyzed,
    loaded: S.opts.trackLoaded ? S.current === img.id : true, list_status: listStatus(img),
    error: img.error ? clone(img.error) : null,
    history: { can_undo: img.undo.length > 0, can_redo: img.redo.length > 0 },   // 규칙이 줄에 둔 되돌리기를 보낼 때 봄(재수정 1차 func-3)
  };
  if (S.opts.sync) {
    out.sync = {
      rev: img.rev, opened: img.opened, applied: clone(img.applied), seen: clone(img.seen),
      pending: pend ? { job_id: pend.job_id, kind: pend.kind, settings: clone(pend.settings), scale: pend.scale,
        scale_changed: pend.scale !== img.scale, warnings: [], acks: clone(pend.acks), since: pend.since,
        by: clone(pend.by) } : null,
      fails: clone(img.fails),
      done: img.done ? clone(img.done) : null,
      aid: img.analyzed ? img.aid : null,                          // [재수정 7차] 지금 분석의 보관본 번호(편집이 실음)
    };
  }
  return out;
}

/* _check_version: 정수가 아니면 400 no_version, 다르면 409 와 최신 상태 */
function checkVersion(S, img, base) {
  if (typeof base !== 'number' || !Number.isInteger(base)) { return err(400, 'no_version'); }
  if (base !== img.version) { return err(409, 'version_conflict', { state: info(S, img.id) }); }
  return null;
}

/* _check_opened(D5): 본문의 opened 가 0 이상의 정수인데 지금 열기 번호와 다르면 409 stale_request */
function checkOpened(S, img, body) {
  if (S.opts.sync && validCount(body.opened) && body.opened !== img.opened) {
    return err(409, 'stale_request', { state: info(S, img.id) });
  }
  return null;
}

/* [재수정 5차 P1] Session._sync_known: 화면 이름을 아는 화면으로(넘치면 가장 오래 쓰지 않은 이름과 그 dirty 를 지움) */
function known(S, client) {
  if (!S.opts.sync || !client) { return; }
  const at = S.clients.indexOf(client);
  if (at >= 0) { S.clients.splice(at, 1); }
  S.clients.push(client);
  while (S.clients.length > CLIENTS_KEEP) {
    const old = S.clients.shift();
    for (const k of Object.keys(S.images)) { S.images[k].dirty = S.images[k].dirty.filter((c) => c !== old); }
  }
}

/* [재수정 5차 P1] Session._sync_changed: 판을 올린 바꿈. actors(바꾼 화면 이름들)가 '그 화면 하나'가 아닌 아는 화면에 dirty */
function changed(S, img, actors) {
  if (!S.opts.sync) { return; }
  const who = actors && actors.length ? Array.from(new Set(actors)) : null;
  for (const c of S.clients) {
    if (!(who && who.length === 1 && who[0] === c) && img.dirty.indexOf(c) < 0) { img.dirty.push(c); }
  }
  img.dirty.sort();
}

/* [재수정 5차 P1] Session._check_line: 이름이 없으면 판 번호, 있으면 dirty 면 409 other_changed(이 거절이 맞닿음) */
function checkLine(S, img, base, client) {
  const c = S.opts.sync && validName(client) ? client : null;
  if (!c) { return checkVersion(S, img, base); }
  if (S.clients.indexOf(c) < 0) {                                  // [재수정 6차 R5-02] 서버가 모르는 이름: 판 번호로 판정한 뒤 앎
    const bad = checkVersion(S, img, base);
    known(S, c);
    return bad;
  }
  known(S, c);
  if (img.dirty.indexOf(c) >= 0) {
    img.dirty = img.dirty.filter((x) => x !== c);
    return err(409, 'other_changed', { state: info(S, img.id) });
  }
  return null;
}

/* ImageState.sync_touch: 화면 이름을 방금 쓴 것으로 적고, 넘치면 가장 오래 쓰지 않은 이름을 지움 */
function touch(S, img, client) {
  const at = img.names.indexOf(client);
  if (at >= 0) { img.names.splice(at, 1); }
  img.names.push(client);
  while (img.names.length > (S.opts.namesKeep || NAMES_KEEP)) {
    const old = img.names.shift();
    delete img.seen[old];
    delete img.applied[old];
    if (img.retry) { delete img.retry[old]; }
    if (img.pending) {
      delete img.pending.acks[old];
      const i = img.pending.by.indexOf(old);
      if (i >= 0) { img.pending.by.splice(i, 1); }
    }
  }
}

/* _submit_analysis: 새 작업을 줄에 넣고 pending 을 그 작업으로 바꿉니다(옛 작업은 줄에 남아 있다가 돌 때 밀림).
   새 요청은 앞 요청이 쥔 것(acks·since·by)을 이어받습니다 */
function submit(S, img, kind, scale, settings, client) {
  settleCaps(S, img, client);                                      // 남의 예약의 cap 은 이 바꿈 앞 내용으로(재수정 6차)
  const id = 'j' + S.nextJob;
  S.nextJob += 1;
  S.jobs[id] = { id: id, image: img.id, kind: 'analyze', status: 'queued', tokens: [] };
  S.queue.push(id);
  const prev = img.pending;
  const by = prev ? clone(prev.by) : [];
  if (client && by.indexOf(client) < 0) { by.push(client); }
  img.pending = { job_id: id, kind: kind, scale: scale, settings: clone(settings), acks: clone(prev ? prev.acks : img.applied),
    since: prev ? prev.since : 0, by: by };
  bump(S, img);
  if (!prev) { img.pending.since = img.rev; }                      // 이 사진이 바빠지기 시작한 rev
  if (S.opts.sync && client) { touch(S, img, client); }
  return id;
}

/* [재수정 7차] session._drop_resent: 본문의 marks({칸: 변경 번호})에서 번호가 그 화면의 seen(받아들인 요청 번호 가운데 가장 큰 것) 이하인
   칸은 앞서 받아들인 요청이 이미 실어 갔으므로 다시 얹지 않습니다. 분석 전 사진의 작업 오류로 버려진 번호(retry: lo < 번호 <= hi)는
   다시 얹습니다 */
function dropResent(img, body) {
  const marks = body.marks;
  if (!marks || typeof marks !== 'object' || Array.isArray(marks)) { return body; }
  const seen = img.seen[body.client] || 0;
  const r = (img.retry || {})[body.client] || [0, 0];
  const resent = (slot) => {
    const m = marks[slot];
    return validCount(m) && m <= seen && !(r[0] < m && m <= r[1]);
  };
  const out = Object.assign({}, body);
  for (const [key, slot] of [['method', 'method'], ['value', 'value'], ['reset_settings', 'reset']]) {
    if (out[key] !== undefined && resent(slot)) { delete out[key]; }
  }
  if (out.settings && typeof out.settings === 'object') {
    const kept = {};
    for (const k of Object.keys(out.settings)) { if (!resent('s:' + k)) { kept[k] = out.settings[k]; } }
    if (Object.keys(kept).length) { out.settings = kept; } else { delete out.settings; }
  }
  return out;
}

/* request_analysis, _parse_threshold, _parse_settings */
function analyze(S, id, body) {
  const img = S.images[id];
  if (!img || img.removed) { return err(404, 'not_found_image'); }
  const gone = checkOpened(S, img, body);
  if (gone) { return gone; }
  // [재수정 7차] 아는 화면(이름·번호가 맞고 서버가 아는 이름)의 분석 요청은 판 번호를 보지 않습니다(화면이 앞 답을 기다리지 않고 보냄)
  const knownV = S.opts.sync && validName(body.client) && validCount(body.seq) && S.clients.indexOf(body.client) >= 0;
  const bad = knownV ? null : checkVersion(S, img, body.base_version);
  if (bad) { return bad; }
  // client·seq 는 둘 다 맞을 때만 씁니다(꼴이 맞지 않으면 없는 것으로 봄)
  const sync = S.opts.sync && validName(body.client) && validCount(body.seq);
  if (sync && body.seq < (img.seen[body.client] || 0)) {
    return err(409, 'stale_request', { state: info(S, img.id) });
  }
  if (sync) { known(S, body.client); }
  if (sync) { body = dropResent(img, body); }                            // [재수정 7차] session._drop_resent
  const pend = img.pending;
  const current = pend ? pend.settings : img.settings;
  const method = body.method !== undefined ? body.method : current.method;
  let value = body.value !== undefined ? body.value : (method === current.method ? current.value : null);
  if (isManual(method)) {
    if (value === null || value === undefined) {
      if (sync) { img.last[body.client] = { seq: body.seq, rejected: true }; }   // [재수정 7차] 거절(_unseen_reject)
      return err(400, 'bad_manual_value');
    }
  } else {
    value = null;
  }
  const given = Object.assign({}, body.reset_settings ? DEFAULT_SETTINGS.given : current.given, body.settings || {});
  // _validate_settings: 모형에서는 열쇠 bad 나 'X' 로 시작하는 설정 값을 서버가 받지 않는 값으로 둡니다(탐색기의 '받지 않는 값')
  if (body.settings && Object.keys(body.settings).some((k) => k === 'bad' || /^X/.test(String(body.settings[k])))) {
    if (sync) { img.last[body.client] = { seq: body.seq, rejected: true }; }   // [재수정 7차] 마지막 분석 요청이 거절됨(_unseen_reject)
    return err(400, 'bad_settings');
  }
  const scale = pend ? pend.scale : img.scale;
  const kind = sameScale(scale, img.scale) ? 'analysis' : 'scale';
  const jobId = submit(S, img, kind, scale, { method: method, value: value, given: given }, sync ? body.client : null);
  if (sync) {
    img.seen[body.client] = Math.max(img.seen[body.client] || 0, body.seq);
    img.pending.acks[body.client] = Math.max(img.pending.acks[body.client] || 0, body.seq);
    img.last[body.client] = { seq: body.seq, rejected: false };
    if (img.retry) { delete img.retry[body.client]; }
  }
  return { status: 202, job_id: jobId, image_id: img.id, version: img.version };
}

/* set_scale: 분석한 사진(또는 기다리는 요청이 있으면)은 작업으로, 분석 전 사진은 바로 바꿈(기록 한 단계) */
function setScale(S, id, body) {
  const img = S.images[id];
  if (!img || img.removed) { return err(404, 'not_found_image'); }
  const res = setScaleBody(S, img, body);
  // [재수정 7차] session.set_scale: 이 화면의 마지막 축척 요청이 거절됐으면(글이 뜨는 거절) 'srej:번호', 받아들이면 지움
  const sc = S.opts.sync && validName(body.client) ? body.client : null;
  if (sc && res.status !== 200 && ['stale_request', 'version_conflict', 'no_version'].indexOf(res.error.code) < 0) {
    S.rejSerial = (S.rejSerial || 0) + 1;
    if (!img.srej) { img.srej = {}; }
    img.srej[sc] = 'srej:' + S.rejSerial;
  } else if (sc && res.status === 200 && img.srej) {
    delete img.srej[sc];
  }
  return res;
}
function setScaleBody(S, img, body) {
  const id = img.id;
  const gone = checkOpened(S, img, body);
  if (gone) { return gone; }
  const bad = checkLine(S, img, body.base_version, body.client);
  if (bad) { return bad; }
  const next = body.scale;
  const pend = img.pending;
  const settings = clone(pend ? pend.settings : img.settings);
  const client = S.opts.sync && validName(body.client) ? body.client : null;
  let jobId = null;
  if (img.analyzed || pend) {
    if (!sameScale(next, img.scale)) {
      jobId = submit(S, img, 'scale', next, settings, client);
    } else if (pend) {
      jobId = submit(S, img, 'analysis', next, settings, client);
    }
  } else if (!sameScale(next, img.scale)) {
    settleCaps(S, img, client);
    const before = stateOf(img);
    img.scale = next;
    push(img, before);
    img.version += 1;
    bump(S, img);
    changed(S, img, client ? [client] : null);
  }
  return { status: 200, image_id: img.id, version: img.version, scale: next, job_id: jobId };
}

/* apply_scale_to_folder(D8): 이 사진의 축척을 같은 폴더의 다른 열린 사진에 적용 */
function applyFolder(S, id, body) {
  const src = S.images[id];
  if (!src || src.removed) { return err(404, 'not_found_image'); }
  const fc = S.opts.sync && validName((body || {}).client) ? body.client : null;
  const bad = checkLine(S, src, (body || {}).base_version, fc);   // [재수정 6차 R5-03] 이름이 있으면 창마다 판정(판 번호를 보지 않음)
  if (bad) { return bad; }
  const targets = Object.keys(S.images).map((k) => S.images[k])
    .filter((t) => t.id !== src.id && !t.removed && t.folder === src.folder);
  for (const t of [src].concat(targets)) {                        // _check_idle
    if (t.pending) { return err(409, 'busy', { state: info(S, t.id) }); }
  }
  let applied = 0;
  let needs = 0;
  const next = scaleBase(src.scale) + '@f';
  for (const t of targets) {
    if (sameScale(next, t.scale)) { continue; }
    settleCaps(S, t, fc);
    const before = stateOf(t);
    t.scale = next;
    push(t, before);
    t.version += 1;
    bump(S, t);
    changed(S, t, fc ? [fc] : null);
    if (listStatus(t) === 'stale') { needs += 1; }
    applied += 1;
  }
  return { status: 200, applied: applied, needs_reanalysis: needs };
}

/* 작업 줄의 맨 앞 작업이 끝납니다(jobs.py 는 한 번에 하나, 들어온 차례대로). _analysis_work, _still_mine, _analysis_steps 의 끝.
   outcome: 'done' | 'error'. 밀린 작업은 outcome 과 상관없이 'superseded' 입니다. 오류의 이름(code)은 how.code 입니다(기본
   'source_changed': 원본 파일이 바뀜. 진짜 서버의 그 오류에는 image_ids 가 붙음. 'unreadable' 등 다른 이름에는 없음).
   끝나면 사진을 읽은 것으로 봅니다(메모리에 없는 사진은 분석 작업이 파일에서 읽고 읽기 오류를 지움) */
function finishJob(S, outcome, how) {
  const id = S.queue.shift();
  const job = S.jobs[id];
  const img = S.images[job.image];
  if (!img.pending || img.pending.job_id !== id) {                 // _still_mine
    job.status = 'superseded';
    const pin = S.pins[id];                                        // [재수정 6차] 내보내기 예약이 기다리던 작업: 계산한 내용을 그 예약에 넣음
    if (pin) {
      if (outcome === 'error') { pinnedDone(S, img, id, null, true); }
      else { pinnedDone(S, img, id, itemOf(img, pin.pend.settings, pin.pend.scale)); }
    }
    return job;
  }
  const pend = img.pending;
  if (outcome === 'error') {
    img.pending = null;                                            // 판 번호는 그대로
    job.status = 'error';
    const code = (how && how.code) || 'source_changed';
    job.error = code === 'source_changed' ? { code: code, image_ids: [img.id] } : { code: code };
    bump(S, img);
    if (S.opts.sync) {                                             // _sync_failed
      const lost = {};
      for (const c of Object.keys(pend.acks)) { if (pend.acks[c] > (img.applied[c] || 0)) { lost[c] = pend.acks[c]; } }
      // low: 버려진 범위의 아래(그때의 applied). 화면은 버려진 변경을 (low, lost] 로 봅니다(재수정 7차. 탐색기 검사 lost_by_job.js 도 읽음)
      const low = {};
      for (const c of Object.keys(lost)) { low[c] = img.applied[c] || 0; }
      img.fails.push({ job_id: id, rev: img.rev, error: clone(job.error), lost: lost, by: clone(pend.by), since: pend.since,
        analyzed: img.analyzed, low: low });
      while (img.fails.length > (S.opts.failsKeep || FAILS_KEEP)) { img.fails.shift(); }
      if (!img.analyzed) {                                         // [재수정 7차] 분석 전 사진: 버려진 변경은 다시 얹음(sync_retry)
        if (!img.retry) { img.retry = {}; }
        for (const c of Object.keys(lost)) {
          const was = img.retry[c];
          img.retry[c] = was ? [Math.min(low[c], was[0]), Math.max(lost[c], was[1])] : [low[c], lost[c]];
        }
      }
    }
    pinnedDone(S, img, id, null, true);
    return job;
  }
  const before = stateOf(img);
  img.aidSerial += 1;
  img.aid = img.aidSerial;
  img.analyzed = true;
  img.scale = pend.scale;
  img.aScale = pend.scale;
  img.settings = clone(pend.settings);
  img.error = null;
  img.read = true;
  push(img, before);
  img.applied = clone(pend.acks);                                  // 끝난 요청이 쥔 것이 적용됨
  img.pending = null;
  img.version += 1;
  job.status = 'done';
  bump(S, img);
  changed(S, img, pend.by);                                        // [재수정 5차 P1] 그 작업을 실은 화면들의 바꿈
  if (S.opts.sync) { img.done = { job_id: id, rev: img.rev, since: pend.since, by: clone(pend.by), n_rows: 0, notice: '' }; }
  pinnedDone(S, img, id, null, false);
  return job;
}

/* ---- [재수정 6차] 내보내기 예약(session._reserve_export·capture_export·_take·_pin·_pinned_done·_maybe_finish) ----
   Ctrl+S 는 누를 때 늘 요청을 보내고, 서버가 그 요청이 닿은 때를 누른 때로 삼아 사진마다 내용을 정합니다.
   hold 사진은 화면이 cap 을 보낼 때, seqs 사진은 그 번호가 받아들여졌으면 그 작업이 끝날 때, 그 밖은 기다리는 분석이 있고
   (그 작업을 내가 실었거나 보던 사진이면) 그 작업이 끝날 때, 아니면 지금 정합니다. 모형의 내용은 사진마다
   '번호:[방법, 값, k, t, 축척, 뺀 물체 횟수]' 글자입니다(뒤 요청에 밀린 작업은 그 작업의 설정·축척과 지금의 뺀 물체).
   끝난 내보내기는 S.exportsDone 에 {client, key, job, items | error} 로 적습니다. 예약 16개 한도(export_crowded)는 옮기지 않았습니다. */
function itemOf(img, settings, scale) {
  const g = settings.given || {};
  return img.id + ':' + JSON.stringify([settings.method, settings.value === undefined ? null : settings.value, g.k, g.t, scale, img.ex || 0]);
}
function takeExport(S, r, img, item) {
  if (item || (listStatus(img) === 'analyzed' && !img.pending)) {
    r.items[img.id] = item || itemOf(img, img.settings, img.scale);
    return;
  }
  const code = img.pending ? 'busy_left_out' : (listStatus(img) === 'stale' ? 'stale_left_out' : null);
  if (code) { r.left.push(img.id + ':' + code); }
}
function pinExport(S, r, img) {
  const jid = img.pending.job_id;
  if (!S.pins[jid]) { S.pins[jid] = { pend: clone(img.pending), by: [] }; }
  S.pins[jid].by.push(r.ref);
  r.waits[img.id] = 'job:' + jid;
}
function pinnedDone(S, img, jid, item, failed) {
  const pin = S.pins[jid];
  if (!pin) { return; }
  delete S.pins[jid];
  for (const ref of pin.by) {
    const r = S.reserved[ref];
    if (!r || r.waits[img.id] !== 'job:' + jid) { continue; }
    // 한 오류는 내보내기를 한 번만 막음: 같은 작업에 핀한 예약이 여럿이면 먼저 누른 것만 그만둠(session._pinned_done)
    if (failed && img.id === r.cur && jid !== r.okJob && !chainedHas(S, r.client, img.id, jid)) {
      endExport(S, r, 'export_chain', { id: img.id, aj: jid }); continue;
    }
    delete r.waits[img.id];
    takeExport(S, r, img, failed ? null : item);                    // 다른 사진의 오류: 지금(오류 앞의) 분석(재수정 6차)
    finishExport(S, r);
  }
}
function finishExport(S, r) {
  if (Object.keys(r.waits).length || (r.ref in S.reserved && S.reserved[r.ref] !== r)) { return; }
  delete S.reserved[r.ref];
  const items = r.order.filter((id) => id in r.items).map((id) => r.items[id]);
  S.exportsDone.push(items.length ? { client: r.client, key: r.key, job: r.job, items: items, left: r.left.slice() }
    : { client: r.client, key: r.key, job: r.job, error: 'no_images', left: r.left.slice() });
}
function endExport(S, r, code, extra) {
  if (S.reserved[r.ref] === r) { delete S.reserved[r.ref]; }
  if (code === 'export_chain' && extra && extra.id && extra.aj) {        // 한 오류는 내보내기를 한 번만 막음(_chained. 재수정 7차: 모음)
    if (!S.chained) { S.chained = {}; }
    const k = r.client + '|' + extra.id;
    S.chained[k] = (S.chained[k] || []).filter((x) => x !== extra.aj).concat([extra.aj]).sort();
  }
  r.waits = {};
  S.exportsDone.push(Object.assign({ client: r.client, key: r.key, job: r.job, error: code }, extra || {}));
}
/* [재수정 7차] Session._chained 의 모음: 그 화면의 예약을 이 오류(작업 번호·'rej:'·'srej:')로 이미 한 번 그만두었는지 */
function chainedHas(S, client, id, tok) {
  return ((S.chained || {})[client + '|' + id] || []).indexOf(tok) >= 0;
}
/* Session._seq_state: 화면 client 의 분석 요청 번호 n 이 어떻게 되었는지('applied'·'pin'·'lost'·'wait') */
function seqState(img, client, n) {
  if ((img.applied[client] || 0) >= n) { return 'applied'; }
  if (img.pending && (img.pending.acks[client] || 0) >= n) { return 'pin'; }
  if (img.fails.some((f) => ((f.lost || {})[client] || 0) >= n)) { return 'lost'; }
  return 'wait';
}
/* Session._unseen_fail: 보던 사진에서 이 화면이 실은 작업(by)이 마지막 끝난 분석 뒤에 오류로 끝났고, 그 오류가 아직 내보내기를 한 번도
   막지 않았으면(화면이 막음: ok_job, 서버가 막음: S.chained) 그 작업 번호 */
function unseenFail(S, img, r) {
  const doneRev = img.done ? img.done.rev : -1;
  for (let i = img.fails.length - 1; i >= 0; i -= 1) {
    const f = img.fails[i];
    if (f.rev <= doneRev) { return null; }
    if ((f.by || []).indexOf(r.client) >= 0) {
      if (f.job_id === r.okJob || chainedHas(S, r.client, img.id, f.job_id)) { return null; }
      return f.job_id;
    }
  }
  return null;
}
/* [재수정 7차] Session._unseen_reject: 보던 사진에 이 화면이 보낸 마지막 분석 요청이 거절됐고 그 거절이 아직 내보내기를 막지 않았으면 'rej:번호' */
function unseenReject(S, img, r) {
  const last = (img.last || {})[r.client];
  if (last && last.rejected && last.seq > (r.away || 0)) {          // 떠난 뒤 글이 없는 거절(away)은 막지 않음
    const tok = 'rej:' + last.seq;
    if (tok !== r.okJob && !chainedHas(S, r.client, img.id, tok)) { return tok; }
  }
  const st = (img.srej || {})[r.client];                            // 이 화면의 마지막 축척 요청이 거절됨
  if (st && st !== r.okJob && !chainedHas(S, r.client, img.id, st)) { return st; }
  return null;
}
/* POST /api/export(이름·key 가 있는 것). body: {client, key, hold, seqs, cur, ok_job} */
function exportReserve(S, body) {
  const b = body || {};
  const client = validName(b.client) ? b.client : null;
  if (!client || typeof b.key !== 'string') { return err(400, 'bad_request'); }
  if (b.away !== undefined && b.away !== null && !validCount(b.away)) { return err(400, 'bad_request'); }
  known(S, client);
  const hold = b.hold || [];
  const seqs = b.seqs || {};
  S.exportSerial += 1;
  const r = { ref: client + '|' + b.key, client: client, key: b.key, job: 'e' + S.exportSerial, cur: b.cur || null, okJob: b.ok_job || null,
    away: validCount(b.away) ? b.away : 0,
    order: Object.keys(S.images).filter((id) => !S.images[id].removed).sort(), items: {}, left: [], waits: {}, seqs: {} };
  let chain = null;
  for (const id of r.order) {
    const img = S.images[id];
    const n = validCount(seqs[id]) ? seqs[id] : 0;
    if (n) { r.seqs[id] = n; }                                      // hold 사진도 cap 때 그 번호로 정함(session 과 같음)
    if (hold.indexOf(id) >= 0) { r.waits[id] = 'cap'; continue; }
    if (n) {
      const how = seqState(img, client, n);
      if (how === 'pin') { pinExport(S, r, img); continue; }
      // [재수정 7차 R6-04] 'wait'(받아들여지지 않음: 거절·끊김)는 cap 을 기다리지 않고 아래에서 지금 정함(서버가 창마다 차례로 받음)
    }
    if (id === r.cur) {                                             // 화면이 모르는 채 끝난 내 작업의 오류·내 요청 거절(핀한 작업의 오류와 같게)
      const failed = unseenFail(S, img, r) || unseenReject(S, img, r);
      if (failed) { chain = { id: id, aj: failed }; continue; }
    }
    if (img.pending && (id === r.cur || img.pending.by.indexOf(client) >= 0)) { pinExport(S, r, img); continue; }
    takeExport(S, r, img);
  }
  if (chain) { endExport(S, r, 'export_chain', chain); return { status: 202, job_id: r.job, waiting: [] }; }
  const waiting = Object.keys(r.waits).sort();
  if (waiting.length) { S.reserved[r.ref] = r; } else { finishExport(S, r); }
  return { status: 202, job_id: r.job, waiting: waiting };
}
/* POST /api/export/capture. body: {client, key, image_id, abort} */
function exportCapture(S, body) {
  const b = body || {};
  const r = S.reserved[(validName(b.client) ? b.client : '') + '|' + b.key];
  if (!r) { return { status: 200, ok: false, job_id: null, waiting: [] }; }
  if (b.abort) { endExport(S, r, 'export_stopped'); return { status: 200, ok: true, job_id: r.job, waiting: [] }; }
  if (r.waits[b.image_id] === 'cap') {
    const img = S.images[b.image_id];
    if (!img || img.removed) { delete r.waits[b.image_id]; finishExport(S, r); }    // 빠질 때 이미 정함(지킴)
    else if (settleCap(S, r, img)) { return { status: 200, ok: true, job_id: r.job, waiting: [] }; }
  }
  return { status: 200, ok: true, job_id: r.job, waiting: Object.keys(r.waits).sort() };
}
/* Session._settle_cap(재수정 6차): cap 을 기다리던 사진의 내용을 지금 정함(cap 때, 또는 그 사진이 목록에서 빠지기 직전). 그만두었으면 true */
function settleCap(S, r, img) {
  delete r.waits[img.id];
  const n = r.seqs[img.id] || 0;
  const how = n ? seqState(img, r.client, n) : null;
  const failed = how !== 'pin' && img.id === r.cur ? unseenFail(S, img, r) : null;
  if (failed) { endExport(S, r, 'export_chain', { id: img.id, aj: failed }); return true; }
  if (how === 'pin' || (img.pending && (img.id === r.cur || img.pending.by.indexOf(r.client) >= 0))) {
    pinExport(S, r, img);
  } else { takeExport(S, r, img); }
  finishExport(S, r);
  return false;
}
/* Session._settle_caps(재수정 6차): 남(client 가 아닌 화면, null 이면 모두)의 예약 가운데 img 의 cap 을 기다리는 것을 바꾸기 직전 내용으로
   정함. 예약 뒤에 닿은 남의 바꿈은 그 예약의 내보낸 내용에 들지 않음(화면이 hold 했는지와 무관하게) */
function settleCaps(S, img, client) {
  for (const ref of Object.keys(S.reserved)) {
    const r = S.reserved[ref];
    if (r && r.waits[img.id] === 'cap' && (!client || r.client !== client)) { settleCap(S, r, img); }
  }
}
/* [재수정 6차 R5-02] GET /api/state?client=·/api/images/<id>?client=: 서버가 창을 앎(맞닿음은 아님) */
function register(S, client) { if (S.opts.sync && validName(client)) { known(S, client); } }

/* GET /api/jobs/<id> */
function jobView(S, id) {
  const job = S.jobs[id];
  if (!job) { return err(404, 'unknown_job'); }
  const out = { status: 200, id: job.id, image_id: job.image, state: job.status };
  if (job.status === 'error') { out.error = clone(job.error); }
  return out;
}

function activeFor(S, id) { return S.queue.some((j) => S.jobs[j].image === id); }     // JobQueue.active_for

/* remove_image: 기다리는 분석이 있으면 409 busy, 그 사진의 작업이 줄에 있으면 409 busy_load. 빼기도 rev 를 올립니다 */
function removeImage(S, id) {
  const img = S.images[id];
  if (!img || img.removed) { return err(404, 'not_found_image'); }
  if (img.pending) { return err(409, 'busy', { state: info(S, id) }); }
  if (activeFor(S, id)) { return err(409, 'busy_load'); }
  settleCaps(S, img, null);                                        // 이 사진의 cap 을 기다리는 예약은 빼기 직전 내용으로 정함
  img.removed = true;
  bump(S, img);
  img.last = {};                                                   // [재수정 7차] 뺀 사진의 요청 거절은 다시 열 때 넘기지 않음(R14)
  img.srej = {};
  S.clock += 1;                                                    // list_rev
  if (S.current === id) { S.current = null; }
  return { status: 200, removed: { id: id } };
}

/* open_paths 의 되살리기: 간직해 둔 상태를 그 번호 그대로 되살리고, 새 열기 번호를 매깁니다(D5) */
function openImage(S, id) {
  const img = S.images[id];
  if (!img) { return err(404, 'not_found'); }
  if (img.removed) {
    img.removed = false;
    S.openClock += 1;
    img.opened = S.openClock;
    bump(S, img);
    S.clock += 1;                                                  // list_rev
  }
  return { status: 200, added: [{ id: id }] };
}

/* request_load, _load_work: 사진을 읽어 '지금 메모리에 둔 사진'으로 만듭니다. 진짜로는 작업이지만 모형에서는 서버가 요청을
   받는 때 한 번에 끝납니다. reload 면 지금 보는 사진이어도 파일을 다시 읽고, 기다리는 분석이 있으면 409 busy 입니다.
   how.broken 이면 읽기가 실패합니다(D8): 메모리의 사진을 버리고 img.error 를 적고 판 번호를 올림(작업 상태 'error').
   읽기가 성공하면 파일이 바뀌었으면(img.fileChanged) 앞 분석·기록을 지우고 축척을 처음 값으로 되돌리며, 파일이 바뀌었거나
   앞 읽기가 실패했었으면 판 번호를 올립니다(_load_work 의 changed) */
function load(S, id, body, how) {
  const img = S.images[id];
  if (!img || img.removed) { return err(404, 'not_found_image'); }
  const reload = Boolean(body && body.reload);
  if (reload && img.pending) { return err(409, 'busy', { state: info(S, id) }); }
  const lc = S.opts.sync && body && validName(body.client) ? body.client : null;
  if (lc) { known(S, lc); img.dirty = img.dirty.filter((c) => c !== lc); }   // [재수정 5차 P1] 읽기 요청 = 맞닿음
  if (S.current === id && !reload) { return { status: 200, notice: '', state: 'done' }; }
  if (S.opts.trackLoaded) { S.current = null; }                    // 앞 사진의 원본·피라미드를 먼저 버림
  if (how && how.broken) {
    img.error = { code: 'unreadable' };
    img.version += 1;
    bump(S, img);
    return { status: 200, state: 'error', error: { code: 'unreadable' } };
  }
  let notice = '';
  const changed = img.fileChanged || img.error !== null || !img.read;
  if (img.fileChanged) {
    img.analyzed = false; img.aScale = null; img.aid = null; img.undo = []; img.redo = [];
    img.scale = img.scale0;                                        // _reset_changed: 축척도 파일의 처음 값으로
    notice = 'changed';
  }
  img.fileChanged = false;
  img.error = null;
  img.read = true;
  if (changed) {
    img.version += 1;
    bump(S, img);
  }
  if (S.opts.trackLoaded) { S.current = id; }
  return { status: 200, notice: notice, state: 'done' };
}

/* 목록 전체의 번호(GET /api/state 의 rev) */
function listRev(S) { return S.clock; }

/* undo·redo: 판 번호 확인, 기다리는 분석이 있으면 409 busy, 앞(뒤) 상태로 되돌리고 판 번호를 올림 */
function undo(S, id, base, client) {
  const img = S.images[id];
  if (!img || img.removed) { return err(404, 'not_found_image'); }
  const bad = checkLine(S, img, base, client);
  if (bad) { return bad; }
  if (img.pending) { return err(409, 'busy', { state: info(S, id) }); }
  if (!img.undo.length) { return err(409, 'nothing_to_undo'); }
  settleCaps(S, img, validName(client) ? client : null);
  const snap = img.undo.pop();
  img.redo.push(stateOf(img));
  restore(img, snap);
  img.version += 1;
  bump(S, img);
  changed(S, img, validName(client) ? [client] : null);
  return { status: 200, image_id: id, version: img.version };
}

function redo(S, id, base, client) {
  const img = S.images[id];
  if (!img || img.removed) { return err(404, 'not_found_image'); }
  const bad = checkLine(S, img, base, client);
  if (bad) { return bad; }
  if (img.pending) { return err(409, 'busy', { state: info(S, id) }); }
  if (!img.redo.length) { return err(409, 'nothing_to_redo'); }
  settleCaps(S, img, validName(client) ? client : null);
  const snap = img.redo.pop();
  img.undo.push(stateOf(img));
  restore(img, snap);
  img.version += 1;
  bump(S, img);
  changed(S, img, validName(client) ? [client] : null);
  return { status: 200, image_id: id, version: img.version };
}

/* edit: 물체 빼기·되살리기. 분석한 사진이고 기다리는 분석이 없을 때만. 모형은 뺀 물체를 따로 들지 않으므로 바뀐 것이 있는
   편집만 넣습니다(진짜 서버는 바뀐 것이 없으면 판 번호를 올리지 않음). 기록에 한 칸 넣고(설정·축척은 그대로라 되돌려도
   같음) 다시 하기 기록을 비우며 판 번호가 오릅니다 */
function edit(S, id, base, client, aid) {
  const img = S.images[id];
  if (!img || img.removed) { return err(404, 'not_found_image'); }
  const bad = checkLine(S, img, base, client);
  if (bad) { return bad; }
  if (img.pending) { return err(409, 'busy', { state: info(S, id) }); }
  if (!img.analyzed) { return err(409, 'not_analyzed'); }
  // [재수정 7차] 누를 때 보던 분석(보관본 번호)이 그 뒤 바뀜: 그 물체 번호는 다른 물체일 수 있음
  if (aid !== undefined && aid !== null && aid !== img.aid) { return err(409, 'edit_stale', { state: info(S, id) }); }
  settleCaps(S, img, validName(client) ? client : null);
  push(img, stateOf(img));
  img.ex = (img.ex || 0) + 1;                                      // [재수정 6차] 뺀 물체가 바뀐 횟수(내보낸 내용을 견줄 때만 씀)
  img.version += 1;
  bump(S, img);
  changed(S, img, validName(client) ? [client] : null);
  return { status: 200, image_id: id, version: img.version };
}

/* 목록의 사진 줄마다의 rev */
function revs(S) {
  const out = {};
  for (const id of Object.keys(S.images)) { if (!S.images[id].removed) { out[id] = S.images[id].rev; } }
  return out;
}

module.exports = { newServer, addImage, info, analyze, setScale, applyFolder, finishJob, jobView, removeImage, openImage,
  undo, redo, edit, load, listRev, revs, isManual, sameScale, scaleBase, listStatus, clone, DEFAULT_SETTINGS,
  FAILS_KEEP, NAMES_KEEP, exportReserve, exportCapture, register };
// [재수정 6차] 진짜 서버(server.py Sequencer)는 한 창의 바꾸는 요청을 cseq 차례로 처리합니다. 탐색기는 이 값을 보고 그 화면의 바꾸는
// 요청이 보낸 차례대로 서버에 닿게 둡니다(끊겨 닿지 못한 요청은 건너뜀. 3초를 넘게 기다리는 갈래는 24.9 의 남은 위험)
module.exports.inOrder = true;
