/* 순서와 무관한 설정 맞추기의 흐름 시험(PHASE4_PLAN 24장, 계획 10장 (ㄴ)). 실제 서버와 실제 브라우저에서 진짜 답의 차례만
   바꿔 화면이 끝에 보이는 것을 적습니다.

   tests/integration/test_app_sync_e2e.py 가 부릅니다. 이 파일은 화면을 움직이고 본 것을 JSON 으로 적기만 합니다.
   맞는지 틀린지는 파이썬 시험이 판단합니다. SG 흐름(tools/phase4_sg_e2e.js)과 따로 둡니다(그 흐름의 시간 상한을 건드리지 않게).

   원칙
     - 답을 지어내지 않습니다. Playwright 의 page.route 로 화면의 요청이 서버에 닿는 때(route.fetch 를 늦춤)와 진짜 답이
       화면에 닿는 때(route.fulfill 을 늦춤)만 바꿉니다. 답을 잃게 할 때는 서버에 닿게 한 뒤(route.fetch) route.abort 합니다.
     - 다른 창이 하는 일은 화면을 거치지 않는 요청(page.request, route 에 걸리지 않음)으로 서버에 바로 넣습니다.
     - 보려는 순서가 만들어졌는지는 진짜 답(작업 번호, 상태 번호, 서버의 작업 끝 상태)에서 확인합니다. 맞지 않으면 그 걸음을
       새 사진으로 세 번까지 다시 만들고, 그래도 안 되면 '보려는 순서가 만들어지지 않음'으로 적습니다(말없이 다른 순서를 보고
       통과하지 않게).
     - 걸음마다 새 창(브라우저 문맥)과 그 걸음만의 사진 사본을 씁니다(앞 걸음이 남긴 것이 섞이지 않게). 사본은 config.work
       폴더에 만들고, 원본(config.scenes)은 읽기만 합니다. 원본 파일이 바뀐 때를 만드는 걸음은 자기 사본만 바꿉니다.
     - 화면의 안쪽 상태(getState().sync)는 있으면 적기만 하고, 흐름을 정하는 데는 쓰지 않습니다(같은 도구를 고치기 전
       판에서도 돌릴 수 있게). 화면에서 읽는 것은 DOM 과 getState() 의 맨 위 열쇠입니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase4_sync_e2e.js --config <설정.json> --report <보고.json>
       [--group plan|orders|refix|refix2|refix3|refix4|refix5|refix6|refix7] [--only 이름,이름] [--deadline 초]
     --group plan 은 계획 10장 ㄴ 의 아홉 걸음(test_app_sync_e2e.py), orders 는 그 밖의 순서(test_app_sync_e2e_orders.py)입니다.
     refix·refix2 는 재수정 1차, refix3 은 재수정 2차에서 찾은 순서입니다(test_app_sync_e2e_refix*.py).
   설정(JSON)
     url     서버 주소(python -m plantimg.app --no-browser --port 0 --results <폴더>)
     scenes  {base: 합성 정조 사진(600 dpi, 1800 × 1200), big: 같은 장면을 3 × 3 으로 붙인 큰 사진(분석이 1초 넘게 걸림)}
     work    걸음마다 사진 사본을 만들 폴더
   보고(JSON)
     steps    {걸음 이름: 그 걸음에서 본 것}. 모든 걸음에 made(순서를 만들었는지), attempts(다시 만든 까닭), seconds,
              error(멈춘 곳과 까닭), watch(콘솔 오류·실패한 요청·서버 밖 요청), asks(작업마다 화면이 물은 횟수와 동시에
              물은 가장 큰 수), notices(오류·알림 글이 나타난 차례), end(끝 상태: 화면 look, 서버 info) 가 있습니다
     order    돈 걸음의 차례
     stopped  시간 한도로 멈췄으면 그때 돌던 걸음 이름(없으면 null)
     seconds  걸린 시간 */
'use strict';

const fs = require('fs');
const path = require('path');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const sel = lib.sel;
const seg = (group, value) => sel(group) + ' .seg[data-value="' + value + '"]';
const STEP_MS = 30000;          // 걸음 하나의 한도(계획 10장 ㄴ)
const WAIT_MS = 10000;          // 걸음 안에서 조건 하나를 기다리는 한도
const TRIES = 3;                // 보려는 순서가 만들어지지 않으면 다시 만드는 횟수

function readConfig() {
  if (!args.config || !args.report) {
    process.stderr.write('쓰는 법: node tools/phase4_sync_e2e.js --config <설정.json> --report <보고.json> '
      + '[--only 이름,이름] [--deadline 초]\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const pathOf = (r) => new URL(r.url()).pathname;
const jobNumber = (job) => Number(String(job || '').replace(/^\D+/, ''));

/** 순서가 만들어지지 않았음을 알리는 오류(그 걸음을 새 사진으로 다시 만듭니다). */
class NotMade extends Error {}

/** 열리기를 기다리는 문. open() 하면 wait 가 풀립니다. */
function gate() {
  const g = { opened: false };
  g.wait = new Promise((resolve) => {
    g.open = () => {
      g.opened = true;
      resolve();
    };
  });
  return g;
}

/** 한 번 일어나는 일. fire(값) 하면 p 가 그 값으로 풀립니다. */
function signal() {
  const s = { fired: false, value: undefined };
  s.p = new Promise((resolve) => {
    s.fire = (value) => {
      if (!s.fired) {
        s.fired = true;
        s.value = value;
        resolve(value);
      }
    };
  });
  return s;
}

/** promise 를 ms 안에 기다립니다. 넘으면 what 을 적은 오류(NotMade 이면 다시 만듦). */
async function within(promise, ms, what, notMade) {
  let timer = null;
  const late = new Promise((resolve, reject) => {
    timer = setTimeout(() => reject(notMade ? new NotMade(what) : new Error(what)), ms);
  });
  try {
    return await Promise.race([promise, late]);
  } finally {
    clearTimeout(timer);
  }
}

/** 화면의 요청 종류(주소와 방법으로) */
function kindOf(request) {
  const p = pathOf(request);
  const m = request.method();
  if (m === 'POST' && /^\/api\/images\/[^/]+\/analyze$/.test(p)) {
    return 'analyze';
  }
  if (m === 'PUT' && /^\/api\/images\/[^/]+\/scale$/.test(p)) {
    return 'scale';
  }
  if (m === 'POST' && /^\/api\/images\/[^/]+\/remove$/.test(p)) {
    return 'remove';
  }
  if (m === 'POST' && /^\/api\/images\/[^/]+\/load$/.test(p)) {
    return 'load';
  }
  if (m === 'POST' && /^\/api\/images\/[^/]+\/(undo|redo|edit)$/.test(p)) {
    return 'edit';
  }
  if (m === 'GET' && /^\/api\/images\/[^/]+$/.test(p)) {
    return 'info';
  }
  if (m === 'GET' && /^\/api\/images\/[^/]+\/result$/.test(p)) {
    return 'result';                  // 분석 결과 받기(재수정 2차 R1-03 에서 붙잡음)
  }
  if (m === 'GET' && /^\/api\/jobs\/[^/]+$/.test(p)) {
    return 'job';
  }
  if (m === 'GET' && p === '/api/state') {
    return 'list';
  }
  if (m === 'POST' && p === '/api/export') {
    return 'export';
  }
  if (m === 'POST' && p === '/api/open') {
    return 'open';
  }
  return null;
}

function bodyOf(request) {
  try {
    return request.postDataJSON();
  } catch (e) {
    return null;
  }
}

/** 요청을 붙잡는 틀(걸음마다 새 쪽에 하나). 종류마다 계획(slot)을 미리 넣어 두면, 그 종류의 요청이 오는 차례대로 계획을
    하나씩 씁니다. 계획이 없는 요청은 그대로 지나갑니다.
    slot 의 문: toServer(열리면 서버에 보냄), toScreen(열리면 답을 화면에 줌). lose 이면 서버에 보낸 뒤 화면에는 끊김으로
    줍니다(route.abort. holdScreen 을 함께 주면 그 끊김을 주는 때를 toScreen 으로 붙잡음). 일: arrived(요청이 옴), answered(서버가 답함: {status, json}), delivered(화면에 줌).
    작업 묻기(GET /api/jobs/<번호>)는 jobHold(번호) 가 참이면 서버에 보내기 전에 줄을 세웁니다(releaseJobs 로 풂). */
class Rig {
  constructor(page) {
    this.page = page;
    this.slots = { analyze: [], scale: [], remove: [], load: [], info: [], list: [], export: [], edit: [], result: [] };
    this.jobHold = null;
    this.jobQueue = [];
    this.handler = null;
  }

  plan(kind, options) {
    const o = options || {};
    const slot = {
      kind: kind, toServer: o.holdServer ? gate() : null, toScreen: o.holdScreen ? gate() : null, lose: Boolean(o.lose),
      arrived: signal(), answered: signal(), delivered: signal(), when: o.when || null, request: null,
    };
    this.slots[kind].push(slot);
    return slot;
  }

  async install() {
    const take = (kind, request) => {
      const list = this.slots[kind] || [];
      const i = list.findIndex((s) => !s.request && (!s.when || s.when(request)));
      if (i < 0) {
        return null;
      }
      list[i].request = request;
      return list[i];
    };
    const through = async (route) => {
      const request = route.request();
      const kind = kindOf(request);
      if (kind === 'job') {
        await this.onJob(route);
        return;
      }
      const slot = kind ? take(kind, request) : null;
      if (!slot) {
        await route.continue();
        return;
      }
      slot.body = bodyOf(request);
      slot.arrived.fire(Date.now());
      if (slot.toServer) {
        await slot.toServer.wait;
      }
      let response = null;
      try {
        response = await route.fetch();
      } catch (e) {
        slot.answered.fire({ status: 0, json: null, error: String(e.message || e) });
        await route.abort().catch(() => null);
        slot.delivered.fire(Date.now());
        return;
      }
      let json = null;
      try {
        json = JSON.parse(await response.text());
      } catch (e) {
        json = null;
      }
      slot.answered.fire({ status: response.status(), json: json });
      if (slot.lose) {
        if (slot.toScreen) {
          await slot.toScreen.wait;                                // 끊김을 화면에 주는 때도 붙잡을 수 있음(재수정 1차 func-2)
        }
        await route.abort('connectionreset').catch(() => null);
        slot.delivered.fire(Date.now());
        return;
      }
      if (slot.toScreen) {
        await slot.toScreen.wait;
      }
      await route.fulfill({ response: response }).catch(() => null);
      slot.delivered.fire(Date.now());
    };
    this.handler = through;
    await this.page.route(/\/api\//, through);
  }

  async onJob(route) {
    const name = decodeURIComponent(pathOf(route.request()).replace(/^.*\//, ''));
    if (this.jobHold && this.jobHold(name)) {
      await new Promise((resolve) => this.jobQueue.push({ name: name, release: resolve, done: false }));
    }
    await route.continue().catch(() => null);
  }

  held(name) {
    return this.jobQueue.filter((q) => !q.done && (!name || q.name === name));
  }

  releaseJobs() {
    this.jobHold = null;
    for (const q of this.jobQueue) {
      if (!q.done) {
        q.done = true;
        q.release();
      }
    }
  }

  /** 걸음이 끝날 때: 모든 문을 열고 붙잡은 물음을 풉니다. */
  async openAll() {
    for (const kind of Object.keys(this.slots)) {
      for (const s of this.slots[kind]) {
        if (s.toServer) {
          s.toServer.open();
        }
        if (s.toScreen) {
          s.toScreen.open();
        }
      }
    }
    this.releaseJobs();
  }

  async uninstall() {
    await this.openAll();
    if (this.handler) {
      await this.page.unroute(/\/api\//, this.handler).catch(() => null);
    }
  }
}

/** 화면이 보낸 요청과 받은 답을 적습니다(쪽의 사건만 봄. 요청을 바꾸지 않음). 작업마다 물은 횟수(asked)와 동시에 묻고
    있던 가장 큰 수(most)를 셉니다(사진마다 한 작업만 묻는지). */
class Recorder {
  constructor(page) {
    this.t0 = Date.now();
    this.requests = [];
    this.answers = [];
    this.failed = [];
    this.asks = {};
    this.lists = [];            // 목록 답(GET /api/state)의 {t, rev}: 같은 rev 를 두 번 받았는지 봄
    this.reads = [];
    const jobName = (r) => decodeURIComponent(pathOf(r).replace(/^.*\//, ''));
    const ask = (r) => {
      const name = jobName(r);
      return this.asks[name] || (this.asks[name] = { asked: 0, inflight: 0, most: 0 });
    };
    page.on('request', (r) => {
      const kind = kindOf(r);
      if (!kind) {
        return;
      }
      const item = { t: Date.now() - this.t0, kind: kind, path: pathOf(r) };
      if (r.method() !== 'GET') {
        item.body = bodyOf(r);
      }
      this.requests.push(item);
      if (kind === 'job') {
        const a = ask(r);
        a.asked += 1;
        a.inflight += 1;
        a.most = Math.max(a.most, a.inflight);
      }
    });
    const done = (failed) => (r) => {
      if (kindOf(r) === 'job') {
        ask(r).inflight -= 1;
      }
      if (failed && kindOf(r)) {
        this.failed.push({ t: Date.now() - this.t0, kind: kindOf(r), path: pathOf(r) });
      }
    };
    page.on('requestfinished', done(false));
    page.on('requestfailed', done(true));
    page.on('response', (res) => {
      const kind = kindOf(res.request());
      if (kind === 'list') {
        const item = { t: Date.now() - this.t0, rev: null };
        this.lists.push(item);
        this.reads.push(res.json().then((json) => {
          item.rev = json ? json.rev : null;
        }, () => null));
        return;
      }
      if (!kind) {
        return;
      }
      const item = { t: Date.now() - this.t0, kind: kind, path: pathOf(res.request()), status: res.status() };
      this.answers.push(item);
      this.reads.push(res.json().then((json) => {
        if (!json) {
          return;
        }
        if (json.job_id) {
          item.job = json.job_id;
        }
        if (json.error && json.error.code) {
          item.code = json.error.code;
        }
        if (kind === 'info') {
          item.version = json.version;
          item.pending = json.sync ? (json.sync.pending ? json.sync.pending.job_id : null) : (json.pending_job || null);
          item.rev = json.sync ? json.sync.rev : null;
        } else if (kind === 'job') {
          item.state = json.status;
        } else if (kind === 'export' && Array.isArray(json.waiting)) {
          item.waiting = json.waiting;       // [재수정 6차] 예약이 cap 을 기다리는 사진
        }
      }, () => null));
    });
  }

  /** 받은 답의 본문을 다 읽을 때까지 기다립니다. */
  async flush() {
    await Promise.all(this.reads);
  }

  of(kind) {
    return this.requests.filter((r) => r.kind === kind);
  }
}

/** 쪽 안에서 글(오류·알림 글, 축척 오류 글, 연결 끊김 글)이 나타나고 사라진 차례를 적습니다(DOM 만 봄). */
async function installDomLog(page) {
  await page.evaluate(() => {
    const t0 = performance.now();
    const log = window.__syncE2eLog = [];
    const text = (n) => n.innerText.replace(/\s+/g, ' ').trim();
    const shownNode = (n) => Boolean(n) && !n.hidden && n.getClientRects().length > 0;
    let last = new Set();
    const scan = () => {
      const now = new Set();
      for (const n of document.querySelectorAll('[id="notice-list"] .notice')) {
        if (shownNode(n)) {
          now.add('notice|' + (n.dataset.source || '') + '|' + (n.classList.contains('is-error') ? 'error' : 'note') + '|'
            + text(n));
        }
      }
      const scaleError = document.getElementById('scale-error');
      if (shownNode(scaleError) && text(scaleError)) {
        now.add('scale-error|||' + text(scaleError));
      }
      if (shownNode(document.getElementById('connection-alert'))) {
        now.add('offline|||' + text(document.getElementById('connection-alert')));
      }
      const t = Math.round(performance.now() - t0);
      for (const k of now) {
        if (!last.has(k)) {
          log.push({ t: t, ev: 'show', key: k, image: (window.PlantimgApp.getState() || {}).currentId || null });
        }
      }
      for (const k of last) {
        if (!now.has(k)) {
          log.push({ t: t, ev: 'hide', key: k, image: (window.PlantimgApp.getState() || {}).currentId || null });
        }
      }
      last = now;
    };
    new MutationObserver(scan).observe(document.body, { childList: true, subtree: true, attributes: true,
                                                      characterData: true });
    scan();
    // 목록을 다시 그린 횟수(사진 목록의 자식이 바뀐 묶음 수. 적기만 함)
    window.__syncE2eListDraws = [];
    const list = document.getElementById('file-list');
    if (list) {
      new MutationObserver(() => window.__syncE2eListDraws.push(Math.round(performance.now() - t0)))
        .observe(list, { childList: true });
    }
  });
}

async function domLog(page) {
  return page.evaluate(() => (window.__syncE2eLog || []).map((e) => {
    const [where, source, kind, words] = e.key.split('|');
    return { t: e.t, ev: e.ev, where: where, source: source, kind: kind, text: words, image: e.image };
  }));
}

/** 화면에 보이는 설정·축척·기다리는 표시·글을 읽습니다(사용자가 보는 것). sync 는 화면의 규칙 상태가 있으면 적기만 합니다. */
async function look(page) {
  return page.evaluate(() => {
    const $ = (id) => document.getElementById(id);
    const shown = (node) => Boolean(node) && !node.hidden && node.getClientRects().length > 0;
    const text = (id) => (shown($(id)) ? $(id).innerText.replace(/\s+/g, ' ').trim() : '');
    const segOf = (id) => ($(id).querySelector('.seg[aria-checked="true"]') || { dataset: {} }).dataset.value || '';
    const app = window.PlantimgApp.getState();
    const item = (id) => document.querySelector('.file-item[data-image-id="' + id + '"]');
    const cur = app.currentId ? item(app.currentId) : null;
    return {
      currentId: app.currentId, loading: app.loading, busy: app.busy, offline: app.offline,
      exportAfter: app.exportAfter, sync: app.sync || null,
      status: document.body.dataset.status, analyzing: document.body.dataset.analyzing || '',
      version: Number(document.body.dataset.version || 0),
      method: segOf('method-control'), manualHidden: $('manual-row').hidden, manualValue: $('manual-input').value,
      manualPending: text('manual-pending'),
      thin: $('thin-input').value, kernel: segOf('thin-kernel-control'), minArea: $('min-area-input').value,
      split: $('split-toggle').getAttribute('aria-checked'),
      primary: Array.from(document.querySelectorAll('.is-primary')).filter(shown).map((n) => n.id),
      tableDimmed: $('table-scroll').classList.contains('is-dimmed'), tableCount: text('table-count'),
      rows: document.querySelectorAll('[id="object-table-body"] tr').length,
      fileShown: cur ? (cur.dataset.shownStatus || '') : '', fileStatus: cur ? cur.dataset.status : '',
      files: Array.from(document.querySelectorAll('.file-item')).map((n) => ({ id: n.dataset.imageId,
        status: n.dataset.status, shown: n.dataset.shownStatus || '', current: n.getAttribute('aria-selected') === 'true' })),
      chip: text('scale-chip'), scaleValue: text('scale-value'), scaleError: text('scale-error'), dpi: $('dpi-input').value,
      scaleSource: text('scale-source'),          // '… · 다시 분석이 끝나면 쓰입니다.' 이면 축척이 바뀌는 중
      notices: Array.from(document.querySelectorAll('[id="notice-list"] .notice')).filter(shown).map((n) => ({
        source: n.dataset.source || '', error: n.classList.contains('is-error'),
        text: n.innerText.replace(/\s+/g, ' ').trim(),
        buttons: Array.from(n.querySelectorAll('button')).map((b) => b.getAttribute('aria-label') || b.textContent.trim()),
      })),
      toast: text('toast-box'), offlineAlert: text('connection-alert'),
    };
  });
}

/** 서버가 아는 사진 상태(화면을 거치지 않음, route 에 걸리지 않음) */
async function serverInfo(w, id) {
  const url = new URL('/api/images/' + encodeURIComponent(id), w.url).toString();
  const res = await w.page.request.get(url);
  if (res.status() !== 200) {
    return { http: res.status() };
  }
  const j = await res.json();
  const s = j.settings || {};
  return {
    http: 200, version: j.version, status: j.status, analyzed: j.analyzed, loaded: j.loaded,
    method: s.method, value: s.value, given: s.given || {}, resolved: s.resolved || {},
    scale: j.scale ? { from: j.scale.from, dpi: j.scale.dpi, method: j.scale.method } : null,
    pending: j.sync ? (j.sync.pending ? j.sync.pending.job_id : null) : (j.pending_job || null),
    rev: j.sync ? j.sync.rev : null, fails: j.sync ? j.sync.fails.length : null,
  };
}

async function jobState(w, job) {
  const url = new URL('/api/jobs/' + encodeURIComponent(job), w.url).toString();
  const res = await w.page.request.get(url);
  if (res.status() !== 200) {
    return 'http ' + res.status();
  }
  return (await res.json()).status;
}

/** 서버에서 그 작업이 끝날 때까지(끝남·오류·밀려남) 기다립니다. 돌려주는 값: 끝 상태 */
async function serverJobEnd(w, job, ms) {
  const limit = Date.now() + (ms || WAIT_MS);
  for (;;) {
    const s = await jobState(w, job);
    if (['done', 'error', 'superseded'].indexOf(s) >= 0 || /^http/.test(s)) {
      return s;
    }
    if (Date.now() > limit) {
      throw new Error('서버에서 작업 ' + job + ' 이 끝나지 않았습니다(' + s + ')');
    }
    await sleep(20);
  }
}

/** 다른 창이 하듯 화면을 거치지 않고 서버에 바로 보냅니다(이 창의 토큰. base_version 은 서버의 지금 값). */
async function outside(w, method, tail, body, id) {
  const base = new URL('/api/images/' + encodeURIComponent(id), w.url).toString();
  const info = await (await w.page.request.get(base)).json();
  const res = await w.page.request.fetch(base + tail, {
    method: method, headers: { 'Content-Type': 'application/json', 'X-Plantimg-Token': w.token },
    data: JSON.stringify(Object.assign({ base_version: info.version }, body || {})),
  });
  let json = null;
  try {
    json = await res.json();
  } catch (e) {
    json = null;
  }
  return { status: res.status(), json: json, job: json && json.job_id ? json.job_id : null };
}

/** 화면이 가라앉고 숫자 칸의 0.5초 기다림까지 끝난 뒤(사용자가 더 움직이지 않음) */
async function calm(w) {
  await lib.settle(w.page, w.watch, WAIT_MS);
  await w.page.evaluate(() => document.activeElement && document.activeElement.blur());
  await sleep(650);
  await lib.settle(w.page, w.watch, WAIT_MS);
  await sleep(120);
  await lib.settle(w.page, w.watch, WAIT_MS);
}

/** 끝 상태: 화면에 보이는 것과 서버의 사진 상태(지금 보는 사진, 그리고 ids 의 사진들). */
async function endOf(w, ids) {
  await w.rec.flush();
  const out = { look: await look(w.page) };
  out.info = out.look.currentId ? await serverInfo(w, out.look.currentId) : null;
  out.others = {};
  for (const id of ids || []) {
    out.others[id] = await serverInfo(w, id);
  }
  return out;
}

// ---------------------------------------------------------------------------
// 창·사진·사용자 동작
// ---------------------------------------------------------------------------

/** 새 창(브라우저 문맥) 하나를 열고 화면을 띄웁니다. 화면은 서버가 지금 보는 사진을 되살립니다. */
async function openWindow(browser, config) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1,
                                             colorScheme: 'light' });
  const page = await context.newPage();
  const w = { context: context, page: page, url: config.url, config: config };
  w.watch = new lib.Watch(page, config.url);
  w.rec = new Recorder(page);
  await lib.openPage(page, config.url);
  w.token = await page.evaluate(() => document.querySelector('meta[name="plantimg-token"]').getAttribute('content'));
  await installDomLog(page);
  w.rig = new Rig(page);
  await w.rig.install();
  return w;
}

async function closeWindow(w) {
  if (w.rig) {
    await w.rig.uninstall().catch(() => null);
  }
  await w.context.close().catch(() => null);
}

/** 원본 장면(config.scenes[kind])을 걸음 사본 폴더에 새 이름으로 베낍니다. 돌려주는 값: 사본 경로 */
function copyScene(config, kind, name) {
  fs.mkdirSync(config.work, { recursive: true });
  const target = path.join(config.work, name + '.png');
  fs.copyFileSync(config.scenes[kind], target);
  return target;
}

const currentId = (page) => page.evaluate(() => window.PlantimgApp.getState().currentId);
const version = (page) => page.evaluate(() => Number(document.body.dataset.version || 0));

/** 화면이 그 판 번호보다 새 분석 결과를 보일 때까지(분석함, 도는 중 아님) 기다립니다. */
async function waitAnalyzed(w, before, ms) {
  await w.page.waitForFunction((old) => Number(document.body.dataset.version || 0) > old
    && document.body.dataset.status === 'analyzed' && document.body.dataset.analyzing !== 'true', before,
  { timeout: ms || WAIT_MS });
  await lib.settle(w.page, w.watch, WAIT_MS);
}

/** 사본을 경로 칸에 붙여 넣어 엽니다(지금 보는 사진이 됨). analyze 가 거짓이 아니면 [분석]까지 합니다. 돌려주는 값: 사진 번호 */
async function openCopy(w, file, analyze) {
  const page = w.page;
  const before = await currentId(page);
  const input = (await page.isVisible(sel('path-input'))) ? 'path-input' : 'empty-path-input';
  await lib.pastePath(page, input, file);
  await page.waitForFunction((old) => {
    const st = window.PlantimgApp.getState();
    return st.currentId && st.currentId !== old && !st.loading && document.body.dataset.status === 'ready';
  }, before, { timeout: WAIT_MS });
  await lib.settle(page, w.watch, WAIT_MS);
  const id = await currentId(page);
  if (analyze !== false) {
    const v = await version(page);
    await page.click(sel('analyze-button'));
    await waitAnalyzed(w, v);
  }
  return id;
}

/** 목록에서 그 사진을 누릅니다. settle 이 거짓이면(답을 붙잡고 있어 화면이 바쁨) 고른 것만 확인합니다. */
async function goTo(w, id, settle) {
  await w.page.click('.file-item[data-image-id="' + id + '"]');
  await w.page.waitForFunction((want) => window.PlantimgApp.getState().currentId === want, id, { timeout: WAIT_MS });
  if (settle !== false) {
    await w.page.waitForFunction(() => !window.PlantimgApp.getState().loading
      && ['ready', 'analyzed', 'stale'].indexOf(document.body.dataset.status) >= 0, null, { timeout: WAIT_MS });
    await lib.settle(w.page, w.watch, WAIT_MS);
  } else {
    await sleep(300);
  }
}

const act = {
  kernel: (w, value) => w.page.click(seg('thin-kernel-control', value)),
  dpi: async (w, value) => {
    await w.page.fill(sel('dpi-input'), String(value));
    await w.page.keyboard.press('Enter');
  },
  thin: async (w, value, enter) => {
    await w.page.fill(sel('thin-input'), String(value));
    if (enter) {
      await w.page.keyboard.press('Enter');
    }
  },
  manual: async (w, value, enter) => {
    await w.page.click(seg('method-control', 'manual'));
    if (value !== undefined && value !== null) {
      await w.page.fill(sel('manual-input'), String(value));
      if (enter) {
        await w.page.keyboard.press('Enter');
      }
    }
  },
  remove: (w, id) => w.page.click('.file-remove[data-image-id="' + id + '"]'),
};

/** 화면이 그 작업을 물을 때까지 기다립니다(쪽이 보낸 요청으로 봄). */
async function waitAsked(w, job, what) {
  await within((async () => {
    while (!(w.rec.asks[job] && w.rec.asks[job].asked > 0)) {
      await sleep(20);
    }
  })(), WAIT_MS, what || ('화면이 작업 ' + job + ' 을 묻지 않았습니다'));
}

/** 그 종류의 요청이 화면에 닿아(받은 답을 다 읽어) 끝날 때까지 기다리는 약속을 만듭니다. */
function finished(w, kind) {
  return w.page.waitForEvent('requestfinished', { predicate: (r) => kindOf(r) === kind, timeout: WAIT_MS });
}

// ---------------------------------------------------------------------------
// 걸음 돌리기
// ---------------------------------------------------------------------------

/** 걸음 하나: 새 창과 새 사본으로 fn 을 돌립니다. fn 이 NotMade 를 던지면(보려는 순서가 만들어지지 않음) 세 번까지
    다시 만듭니다. 돌려주는 값: 보고의 그 걸음 칸 */
async function runStep(browser, config, step, index, deadline) {
  const started = Date.now();
  const out = { made: false, attempts: [], error: null, seconds: null };
  for (let attempt = 1; attempt <= TRIES; attempt += 1) {
    const left = Math.min(STEP_MS - (Date.now() - started), deadline - Date.now());
    if (left <= 1000) {
      out.error = out.error || ('걸음 한도(' + STEP_MS / 1000 + '초) 또는 파일 한도에 걸림');
      break;
    }
    let w = null;
    try {
      w = await openWindow(browser, config);
      const ctx = {
        w: w, attempt: attempt, config: config, browser: browser,
        file: (kind, label) => copyScene(config, kind, '걸음 ' + String(index).padStart(2, '0') + '-' + attempt
          + ' ' + (label || step.name) + ' (합성)'),
      };
      const running = step.fn(ctx);
      running.catch(() => null);
      const res = await within(running, left, '걸음이 한도 안에 끝나지 않았습니다(' + Math.round(left / 1000) + '초)');
      Object.assign(out, res || {});
      out.made = true;
      out.error = null;
    } catch (e) {
      if (e instanceof NotMade) {
        out.attempts.push(String(e.message));
        out.error = '보려는 순서가 만들어지지 않음: ' + out.attempts.join(' / ');
      } else {
        out.error = String((e && e.stack) || e).slice(0, 1500);
      }
    }
    if (w) {
      try {
        await w.rec.flush();
        out.notices = await domLog(w.page).catch(() => null);
        out.asks = w.rec.asks;
        out.requests = w.rec.requests.filter((r) => r.kind !== 'job' && r.kind !== 'list').map((r) => {
          const item = { t: r.t, kind: r.kind, path: r.path };
          if (r.body !== undefined) {
            item.body = r.body;
          }
          return item;
        });
        out.answers = w.rec.answers.filter((r) => r.kind !== 'job');
        out.lists = w.rec.lists;
        out.listDraws = await w.page.evaluate(() => window.__syncE2eListDraws || []).catch(() => null);
        out.failedRequests = w.rec.failed;
        out.watch = w.watch.summary();
      } catch (e) {
        out.recordError = String(e.message || e);
      }
      await closeWindow(w);
    }
    if (out.made || !(out.attempts.length === attempt)) {
      break;
    }
  }
  out.seconds = (Date.now() - started) / 1000;
  return out;
}

// ---------------------------------------------------------------------------
// 걸음에서 함께 쓰는 것
// ---------------------------------------------------------------------------

/** 걸음의 사본(kind: base·big)을 열고(analyze 가 거짓이 아니면 분석까지) 그 사진 번호와 사본 경로를 돌려줍니다. */
async function prep(ctx, kind, label, analyze) {
  const file = ctx.file(kind, label);
  const id = await openCopy(ctx.w, file, analyze);
  return { id: id, file: file };
}

/** 사본 파일의 바이트를 바꿔 서버의 분석이 source_changed 로 끝나게 합니다. 돌려주는 함수는 원래 바이트로 되돌립니다. */
function breakFile(file) {
  const orig = fs.readFileSync(file);
  fs.writeFileSync(file, Buffer.concat([orig, Buffer.from('\n바뀜')]));
  return () => fs.writeFileSync(file, orig);
}

/** [수동 값] 칸에 값만 넣습니다(방법은 고르지 않음). */
async function typeManual(w, value, enter) {
  await w.page.fill(sel('manual-input'), String(value));
  if (enter) {
    await w.page.keyboard.press('Enter');
  }
}

/** 화면의 축척 요청이 끝날 때까지(busy 에 scale 이 없음) */
async function scaleIdle(w) {
  await w.page.waitForFunction(() => window.PlantimgApp.getState().busy.indexOf('scale') < 0, null, { timeout: WAIT_MS });
}

/** 분석 오류 글이 보일 때까지 기다립니다. 돌려주는 값: 그 글({source, error, text, buttons}) */
async function waitAnalyzeError(w, ms) {
  await w.page.waitForFunction(() => Array.from(document.querySelectorAll('[id="notice-list"] .notice.is-error'))
    .some((n) => n.dataset.source === 'analyze' && !n.hidden), null, { timeout: ms || WAIT_MS });
  return (await look(w.page)).notices.find((n) => n.error && n.source === 'analyze');
}

/** 화면이 그 작업을 묻는 요청을 하나라도 붙잡혀 있게 될 때까지(Rig.jobHold) */
async function waitHeld(w, job, ms) {
  await within((async () => {
    while (!w.rig.held(job).length) {
      await sleep(20);
    }
  })(), ms || WAIT_MS, '화면이 작업 ' + job + ' 을 묻지 않았습니다', true);
}

/** 화면이 받은 사진 정보 답 가운데 pred 에 맞는 것이 올 때까지(Recorder 의 답 기록) */
async function waitInfoAnswer(w, pred, ms, what, notMade) {
  return within((async () => {
    for (;;) {
      await w.rec.flush();
      const hit = w.rec.answers.find((a) => a.kind === 'info' && a.status === 200 && pred(a));
      if (hit) {
        return hit;
      }
      await sleep(30);
    }
  })(), ms || WAIT_MS, what || '맞는 사진 정보 답이 오지 않았습니다', notMade);
}

/** 서버 작업의 끝을 따로 지켜보고 그 때(Recorder 의 시계)를 적습니다. */
function watchEnd(w, job, out, key) {
  return serverJobEnd(w, job, 20000).then((state) => {
    out[key] = { job: job, state: state, t: Date.now() - w.rec.t0 };
    return state;
  });
}

/** 사진 두 장(B 를 먼저 열고 분석, 그다음 A 를 열고 분석. A 를 보는 채로 끝남) */
async function prepTwo(ctx, kind) {
  const b = await prep(ctx, kind || 'base', 'B');
  const a = await prep(ctx, kind || 'base', 'A');
  return { a: a, b: b };
}

// ---------------------------------------------------------------------------
// 걸음(계획 10장 ㄴ 의 아홉, 01b85bf 에서 찾은 나쁜 순서 다섯, 코드로만 읽은 순서 둘, D1·D3·D4·D5)
// 각 걸음은 { name, group, fn } 입니다. group: 'plan'(계획의 아홉) 또는 'orders'(그 밖). fn 은 그 걸음에서 본 것을 돌려줍니다.
// ---------------------------------------------------------------------------

const STEPS = [];

/* 1. scale_then_toggle_post_first(RCK-01 의 순서): dpi 300 을 넣고 곧 모양 단추 [정사각형]. 두 요청을 서버 앞에서 붙잡았다가
      분석 요청을 먼저 서버에 보내고 0.3초 뒤 축척 요청을 보냅니다. 화면에는 축척 답을 먼저 주고 그 처리가 끝난 뒤에 분석 답을 줍니다.
      [재수정 4차 (나)] 분석 요청이 그 사진의 줄 뒤에 서던 동안(재수정 4~6차)에는 축척 답을 화면에 주기 전에는 분석 요청이 나가지
      않아 이 차례를 만들 수 없었습니다(그때는 '붙잡은 동안 나가지 않음'을 보았음).
      [재수정 7차, 2026-12-18] 줄을 없애 분석 요청은 누를 때 나갑니다(PHASE4_PLAN 24.8 의 60). 그래서 처음(d70c967)의 차례를 다시
      만듭니다. 달라진 것은 서버입니다: 분석 요청이 먼저 닿아도 서버가 창마다 보낸 차례(cseq)로 앞 번호(축척)를 기다렸다 처리하므로
      (24.8 의 58) 서버의 처리 차례는 누른 차례(축척 200 S → 분석 202 A)입니다. 적는 것: postSentAtPress(축척 답을 화면에 주기 전에
      분석 요청이 나갔는지), postAnsweredBeforePut(분석 요청만 서버에 닿은 0.3초 동안 답이 왔는지: 오지 않아야 함), 작업 번호,
      서버에서의 끝(S 는 A 가 닿을 때 아직 돌면 밀리고 이미 끝났으면 done. 서버 쪽 시간이며 끝은 같음).
      조건: S 200(작업), A 202. 단언(파이썬): 끝(흐림 없음·[내보내기]·서버와 화면 모두 [정사각형]·300 dpi·모양을 실은 분석 요청 한 번)은
      예전 기대값 그대로. */
async function toggleScaleOrder(ctx, serverFirst) {
  const w = ctx.w;
  const out = {};
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const put = w.rig.plan('scale', { holdServer: true, holdScreen: true });
  const post = w.rig.plan('analyze', { holdServer: true, holdScreen: true });
  await act.dpi(w, 300);
  await within(put.arrived.p, WAIT_MS, '축척 요청이 나가지 않았습니다');
  await act.kernel(w, 'rect');
  // [재수정 7차] 분석 요청은 축척 답을 기다리지 않고 누를 때 나갑니다(축척 요청은 아직 서버 앞에 붙잡혀 있음)
  await within(post.arrived.p, WAIT_MS, '분석 요청이 누를 때 나가지 않았습니다');
  out.postSentAtPress = put.delivered.fired ? 0 : 1;
  out.cseq = { put: put.body && put.body.cseq, post: post.body && post.body.cseq };
  if (serverFirst === 'post') {
    post.toServer.open();
    await sleep(300);
    out.postAnsweredBeforePut = post.answered.fired;        // 서버가 앞 번호(축척)를 기다리므로 답이 없어야 함
    put.toServer.open();
  } else {
    put.toServer.open();
    await within(put.answered.p, WAIT_MS, '축척 요청의 답');
    post.toServer.open();
  }
  const s = await within(put.answered.p, WAIT_MS, '축척 요청의 답');
  const p = await within(post.answered.p, WAIT_MS, '분석 요청의 답');
  out.order = { serverFirst: serverFirst, post: p.status, put: s.status, A: p.json && p.json.job_id, S: s.json && s.json.job_id,
                postCode: p.json && p.json.error ? p.json.error.code : null };
  if (p.status !== 202 || s.status !== 200 || !out.order.S) {
    throw new NotMade('서버가 축척 요청(200, 작업)과 분석 요청(202)을 받지 않았습니다: ' + JSON.stringify(out.order));
  }
  const ends = {};
  const aEnd = watchEnd(w, out.order.A, ends, 'A');
  const sEnd = watchEnd(w, out.order.S, ends, 'S');
  // 화면에는 서버에 늦게 닿은 쪽의 답을 먼저 줍니다(RCK-01: 축척 답 먼저, FUNC2-01 가: 분석 답 먼저)
  const screenFirst = serverFirst === 'post' ? put : post;
  const screenSecond = serverFirst === 'post' ? post : put;
  screenFirst.toScreen.open();
  await within(screenFirst.delivered.p, WAIT_MS, '먼저 줄 답');
  if (screenFirst === put) {
    await scaleIdle(w);
  } else {
    await sleep(150);
  }
  screenSecond.toScreen.open();
  await within(screenSecond.delivered.p, WAIT_MS, '나중 줄 답');
  await aEnd;
  await sEnd;
  out.ends = ends;
  await waitAnalyzed(w, 0, 15000).catch(() => null);
  await calm(w);
  out.end = await endOf(w);
  return out;
}

STEPS.push({ name: 'scale_then_toggle_post_first', group: 'plan', fn: (ctx) => toggleScaleOrder(ctx, 'post') });

/* 2. scale_then_toggle_put_first(FUNC2-01 가): 같은 동작. 서버에는 축척 요청이 먼저(200 S), 분석 요청이 나중(202 A)에 닿고, 화면에는
      분석 답을 먼저 주고 축척 답을 나중에 줍니다(재수정 7차에 처음 차례로 되돌림. 위 1 의 풀이). */
STEPS.push({ name: 'scale_then_toggle_put_first', group: 'plan', fn: (ctx) => toggleScaleOrder(ctx, 'put') });

/* 3. two_posts_swapped_at_server: [정사각형]으로 분석해 둔 사진에서 [원형](요청 1) → [정사각형](요청 2). 두 요청을 서버 앞에서
      붙잡았다가 요청 2 를 먼저 서버에 보내고(202) 요청 1 을 보냄. 화면에는 받은 차례대로 줍니다.
      조건: 요청 2 가 202. 단언(파이썬): 요청 1 은 409 stale_request, 화면 글 없음, 서버·화면 모두 [정사각형]. */
STEPS.push({ name: 'two_posts_swapped_at_server', group: 'plan', fn: async (ctx) => {
  const w = ctx.w;
  const out = {};
  w.watch.allow(409, 'POST', /\/analyze$/);
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  let v = await version(w.page);
  await act.kernel(w, 'rect');
  await waitAnalyzed(w, v);
  await calm(w);
  const p1 = w.rig.plan('analyze', { holdServer: true });
  const p2 = w.rig.plan('analyze', { holdServer: true });
  await act.kernel(w, 'disk');
  await within(p1.arrived.p, WAIT_MS, '요청 1 이 나가지 않았습니다');
  await act.kernel(w, 'rect');
  await within(p2.arrived.p, WAIT_MS, '요청 2 가 나가지 않았습니다');
  out.bodies = [p1.body, p2.body];
  p2.toServer.open();
  const r2 = await within(p2.answered.p, WAIT_MS, '요청 2 의 답');
  p1.toServer.open();
  const r1 = await within(p1.answered.p, WAIT_MS, '요청 1 의 답');
  out.order = { first: r2.status, second: r1.status, secondCode: r1.json && r1.json.error ? r1.json.error.code : null,
                job: r2.json && r2.json.job_id };
  if (r2.status !== 202) {
    throw new NotMade('나중 요청이 서버에 먼저 닿아 받아들여지지 않았습니다: ' + JSON.stringify(out.order));
  }
  await within(p1.delivered.p, WAIT_MS, '요청 1 의 답을 화면에 줌');
  out.jobEnd = await serverJobEnd(w, out.order.job);
  await calm(w);
  out.end = await endOf(w);
  return out;
} });

/* 4. error_then_next_request_carries_all(C-1 의 순서 + F8): 원본 사본을 바꿔 둠 → [수동 값] 100 + Enter(요청 1). 그 202 답(J1)은
      화면에 주고, 화면이 뒤이어 묻는 사진 정보는 서버 앞에서 붙잡습니다(화면은 J1 이 오류로 끝난 것을 아직 모름). 서버에서 J1 이
      오류(source_changed)로 끝난 뒤 값을 120 + Enter(요청 2, 서버 앞에서 붙잡음). 사진 정보를 풀어 화면이 오류를 알게 함 → 오류
      글의 [다시 읽기] 단추를 확인 → 파일을 되돌리고 [다시 읽기](읽기 요청 reload: true) → 읽기가 끝난 뒤 요청 2 를 서버에 보냄.
      조건: 요청 1 202, J1 이 서버에서 error, 요청 2 가 화면이 오류를 알기 전에 나감. 단언(파이썬): 요청 2 의 본문(method manual·
      value 120), 끝 상태, 오류 글 한 번, [다시 읽기] 단추, 읽기 요청 한 번(reload: true). */
STEPS.push({ name: 'error_then_next_request_carries_all', group: 'plan', fn: async (ctx) => {
  const w = ctx.w;
  const out = {};
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const restore = breakFile(a.file);
  try {
    const p1 = w.rig.plan('analyze', {});
    const info = w.rig.plan('info', { holdServer: true });
    await act.manual(w, 100, true);
    const r1 = await within(p1.answered.p, WAIT_MS, '요청 1 의 답');
    out.first = { status: r1.status, job: r1.json && r1.json.job_id, body: p1.body };
    if (r1.status !== 202) {
      throw new NotMade('요청 1 이 받아들여지지 않았습니다: ' + r1.status);
    }
    await within(info.arrived.p, WAIT_MS, '요청 1 뒤의 사진 정보 물음이 나가지 않았습니다', true);
    out.firstEnd = await serverJobEnd(w, out.first.job);
    if (out.firstEnd !== 'error') {
      throw new NotMade('요청 1 의 작업이 오류로 끝나지 않았습니다: ' + out.firstEnd);
    }
    const before = await look(w.page);
    out.beforeSecond = { method: before.method, manualHidden: before.manualHidden, notices: before.notices.length };
    if (before.manualHidden || before.notices.some((n) => n.error)) {
      throw new NotMade('화면이 요청 2 앞에 오류를 알았습니다');
    }
    const p2 = w.rig.plan('analyze', { holdServer: true });
    await typeManual(w, 120, true);
    await within(p2.arrived.p, WAIT_MS, '요청 2 가 나가지 않았습니다');
    out.second = { body: p2.body };
    info.toServer.open();
    out.errorNotice = await waitAnalyzeError(w);
    out.midLook = await look(w.page);
    restore();
    const load = w.rig.plan('load', {});
    await w.page.click('[id="notice-list"] .notice.is-error[data-source="analyze"] .notice-action button');
    const lr = await within(load.answered.p, WAIT_MS, '다시 읽기 요청의 답');
    out.reload = { status: lr.status, body: load.body };
    await w.page.waitForFunction(() => !window.PlantimgApp.getState().loading, null, { timeout: WAIT_MS });
    await sleep(100);
    p2.toServer.open();
    const r2 = await within(p2.answered.p, WAIT_MS, '요청 2 의 답');
    out.second.status = r2.status;
    out.second.job = r2.json && r2.json.job_id;
    out.second.code = r2.json && r2.json.error ? r2.json.error.code : null;
    if (out.second.job) {
      out.secondEnd = await serverJobEnd(w, out.second.job);
    }
    await calm(w);
    out.end = await endOf(w);
  } finally {
    restore();
  }
  return out;
} });

async function main() {
  const config = readConfig();
  const report = { steps: {}, order: [], stopped: null, error: null, seconds: null };
  const started = Date.now();
  const deadline = started + (Number(args.deadline) || 170) * 1000;
  const only = args.only ? String(args.only).split(',') : null;
  const group = args.group || null;
  const pw = lib.loadPlaywright();
  if (!pw) {
    report.error = 'Playwright 를 불러오지 못했습니다';
    fs.writeFileSync(args.report, JSON.stringify(report, null, 1));
    process.exit(3);
  }
  const browser = await pw.chromium.launch();
  try {
    let index = 0;
    for (const step of STEPS) {
      index += 1;
      if ((only && only.indexOf(step.name) < 0) || (group && step.group !== group)) {
        continue;
      }
      if (Date.now() > deadline - 3000) {
        report.stopped = step.name;
        break;
      }
      process.stderr.write('걸음 ' + step.name + ' …\n');
      report.order.push(step.name);
      report.steps[step.name] = await runStep(browser, config, step, index, deadline);
      process.stderr.write('  ' + (report.steps[step.name].error ? '멈춤' : '끝') + ' '
        + report.steps[step.name].seconds + '초\n');
      fs.writeFileSync(args.report, JSON.stringify(report, null, 1));
    }
  } catch (e) {
    report.error = String((e && e.stack) || e);
  } finally {
    await browser.close().catch(() => null);
    report.seconds = (Date.now() - started) / 1000;
    fs.writeFileSync(args.report, JSON.stringify(report, null, 1));
  }
  process.exit(report.error ? 1 : 0);
}

/* 5. other_window_follow(큰 사진): 분석한 사진에서 [수동 값]만 골라 둠(값은 아직 없음) → 화면의 5초 목록 물음을 서버 앞에서
      붙잡은 동안 시험이 API 로 바로 분석([정사각형])을 넣음(다른 창, 작업 X) → 목록 물음을 풂.
      조건: 화면이 받은 사진 정보에 X 가 기다리는 작업으로 있음. 단언(파이썬): 화면이 X 를 물음(followed ≥ 1), 끝나면 새 값이
      보임, [수동 값] 고름은 그대로. */
STEPS.push({ name: 'other_window_follow', group: 'plan', fn: async (ctx) => {
  const w = ctx.w;
  const out = {};
  const a = await prep(ctx, 'big', 'A');
  out.id = a.id;
  await act.manual(w);
  await calm(w);
  const list = w.rig.plan('list', { holdServer: true });
  await within(list.arrived.p, 7000, '화면이 5초 안에 목록을 묻지 않았습니다');
  const o = await outside(w, 'POST', '/analyze', { settings: { thin_kernel: 'rect' } }, a.id);
  out.other = { status: o.status, job: o.job };
  if (o.status !== 202 || !o.job) {
    throw new Error('다른 창의 분석 요청이 받아들여지지 않았습니다: ' + JSON.stringify(o.json));
  }
  list.toServer.open();
  const ends = {};
  const xEnd = watchEnd(w, o.job, ends, 'X');
  out.seenPending = await waitInfoAnswer(w, (ans) => ans.pending === o.job, 4000,
    '화면이 받은 사진 정보에 다른 창의 작업이 기다리는 작업으로 없었습니다', true);
  await xEnd;
  out.ends = ends;
  const server = await serverInfo(w, a.id);
  await w.page.waitForFunction((v) => Number(document.body.dataset.version || 0) === v
    && document.body.dataset.analyzing !== 'true', server.version, { timeout: WAIT_MS });
  await calm(w);
  out.end = await endOf(w);
  return out;
} });

/* 6. answer_while_away: 사진 둘(B, A). A 에서 모양 단추 [정사각형](요청은 서버에 바로 닿고 202 답만 화면 앞에서 붙잡음) →
      B 로 옮김 → 그동안 답을 주고 서버에서 작업이 끝남 → 1.5초 뒤 A 로 돌아옴.
      조건: 요청 202, 작업이 서버에서 done. 단언(파이썬): 흐림 없음, 목록 ↻ 없음(떠나 있는 동안과 끝), 서버·화면 [정사각형]. */
async function awayStep(ctx, opts) {
  const w = ctx.w;
  const out = {};
  const two = await prepTwo(ctx, 'base');
  out.ids = { A: two.a.id, B: two.b.id };
  const post = w.rig.plan('analyze', { holdScreen: true });
  const put = opts.dpi ? w.rig.plan('scale', { holdScreen: true }) : null;
  await act.kernel(w, 'rect');
  const pr = await within(post.answered.p, WAIT_MS, '분석 요청의 답');
  let sr = null;
  if (put) {
    // 재수정 3~6차(사진마다 한 줄)에는 분석 답을 기다리는 동안 친 축척이 줄에 서서 두 답을 함께 붙잡을 수 없었습니다.
    // [재수정 7차, 2026-12-18] 줄을 없애 축척은 누를 때 나갑니다(PHASE4_PLAN 24.8 의 60). 처음(d70c967)의 차례로 되돌립니다: 두 답을
    // 모두 화면 앞에서 붙잡은 채 B 로 옮기고, B 를 보는 동안 축척 답 먼저('put,post', O3) 또는 분석 답 먼저('post,put', O4) 줍니다
    await act.dpi(w, 300);
    sr = await within(put.answered.p, WAIT_MS, '축척 요청의 답');
    out.scaleSentWhileHeld = post.delivered.fired ? 0 : 1;      // 분석 답을 화면에 주기 전에 축척 요청이 나가 답까지 받음
  }
  out.order = { post: pr.status, K: pr.json && pr.json.job_id, put: sr ? sr.status : null, S: sr && sr.json ? sr.json.job_id : null };
  if (pr.status !== 202 || (put && (sr.status !== 200 || !out.order.S))) {
    throw new NotMade('서버가 요청을 받아들이지 않았습니다: ' + JSON.stringify(out.order));
  }
  await goTo(w, two.b.id, false);
  const first = opts.release === 'post,put' || !put ? post : put;
  const second = first === post ? put : post;
  first.toScreen.open();
  if (second) {
    await within(first.delivered.p, WAIT_MS, '먼저 줄 답');
    await sleep(150);
    second.toScreen.open();
    await within(second.delivered.p, WAIT_MS, '나중 줄 답');
    out.deliveredFirst = first === post ? 'post' : 'put';
  }
  const ends = {};
  out.lastEnd = await watchEnd(w, out.order.S || out.order.K, ends, 'last');
  if (out.order.S) {
    out.kEnd = await serverJobEnd(w, out.order.K);
  }
  out.ends = ends;
  if (out.lastEnd !== 'done') {
    throw new NotMade('마지막 작업이 서버에서 끝나지 않았습니다: ' + out.lastEnd);
  }
  await sleep(1500);
  const away = await look(w.page);
  out.away = { files: away.files, currentId: away.currentId, sync: away.sync };
  await goTo(w, two.a.id);
  await calm(w);
  out.end = await endOf(w, [two.a.id, two.b.id]);
  return out;
}

STEPS.push({ name: 'answer_while_away', group: 'plan', fn: (ctx) => awayStep(ctx, {}) });

/* 7. error_text_survives_later_done: 원본 사본을 바꿔 둠 → 모양 단추 [정사각형] → 내 작업이 오류(source_changed)로 끝나 오류
      글이 뜸 → 파일을 되돌림 → 시험이 API 로 바로 분석(세기 2, 다른 창, 작업 X)을 넣어 끝냄 → 화면이 5초 물음으로 그 끝을
      받음 → [분석]을 누름.
      조건: X 가 서버에서 done, 화면이 X 뒤의 사진 정보를 받음. 단언(파이썬): X 뒤에도 내 오류 글이 그대로, [분석]을 누르면 지워짐. */
STEPS.push({ name: 'error_text_survives_later_done', group: 'plan', fn: async (ctx) => {
  const w = ctx.w;
  const out = {};
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const restore = breakFile(a.file);
  try {
    const post = w.rig.plan('analyze', {});
    await act.kernel(w, 'rect');
    const pr = await within(post.answered.p, WAIT_MS, '분석 요청의 답');
    out.mine = { status: pr.status, job: pr.json && pr.json.job_id };
    out.mineEnd = out.mine.job ? await serverJobEnd(w, out.mine.job) : null;
    if (out.mineEnd !== 'error') {
      throw new NotMade('내 작업이 오류로 끝나지 않았습니다: ' + out.mineEnd);
    }
    out.errorNotice = await waitAnalyzeError(w);
    restore();
    await calm(w);
    const o = await outside(w, 'POST', '/analyze', { settings: { thin_iterations: 2 } }, a.id);
    out.other = { status: o.status, job: o.job };
    if (o.status !== 202 || !o.job) {
      throw new Error('다른 창의 분석 요청이 받아들여지지 않았습니다: ' + JSON.stringify(o.json));
    }
    out.otherEnd = await serverJobEnd(w, o.job);
    if (out.otherEnd !== 'done') {
      throw new NotMade('다른 창의 작업이 끝나지 않았습니다: ' + out.otherEnd);
    }
    const server = await serverInfo(w, a.id);
    out.otherVersion = server.version;
    const since = Date.now() - w.rec.t0;
    const mine = '/api/images/' + encodeURIComponent(a.id);
    out.seenOther = await waitInfoAnswer(w, (ans) => ans.path === mine && ans.t >= since && ans.version >= server.version, 7000,
      '화면이 다른 창의 작업 뒤 사진 정보를 받지 않았습니다');
    await calm(w);
    out.afterOther = await look(w.page);
    const v = await version(w.page);
    await w.page.click(sel('analyze-button'));
    await waitAnalyzed(w, v);
    await calm(w);
    out.end = await endOf(w);
  } finally {
    restore();
  }
  return out;
} });

/* 8. other_window_undo_follow(F1·F4): 분석하고 모양 단추 [정사각형]으로 다시 분석해 끝냄 → 가만히 둠 → 시험이 API 로 바로
      되돌리기(다른 창) → 화면이 5초 물음으로 받음 → 다음 5초 물음까지 더 둠(같은 rev 의 목록을 두 번 받음).
      단언(파이썬): 화면의 설정 칸·판 번호가 서버와 같음, '바뀌는 중' 축척 글이 없음. 목록을 다시 그린 횟수는 적기만 함. */
STEPS.push({ name: 'other_window_undo_follow', group: 'plan', fn: async (ctx) => {
  const w = ctx.w;
  const out = {};
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const v = await version(w.page);
  await act.kernel(w, 'rect');
  await waitAnalyzed(w, v);
  await calm(w);
  const o = await outside(w, 'POST', '/undo', {}, a.id);
  out.other = { status: o.status, version: o.json ? o.json.version : null };
  if (o.status !== 200) {
    throw new Error('다른 창의 되돌리기가 받아들여지지 않았습니다: ' + JSON.stringify(o.json));
  }
  const server = await serverInfo(w, a.id);
  out.serverAfterUndo = { version: server.version, kernel: server.resolved.thin_kernel, rev: server.rev };
  const listsBefore = w.rec.lists.length;
  await w.page.waitForFunction((want) => Number(document.body.dataset.version || 0) === want.version
    && (document.querySelector('[id="thin-kernel-control"] .seg[aria-checked="true"]') || { dataset: {} }).dataset.value
      === want.kernel, out.serverAfterUndo, { timeout: 7000 });
  out.followedAt = Date.now() - w.rec.t0;
  // 다음 5초 물음까지(같은 rev 의 목록 답을 한 번 더 받음)
  await within((async () => {
    while (w.rec.lists.length < listsBefore + 2) {
      await sleep(50);
    }
  })(), 7000, '화면이 목록을 두 번 묻지 않았습니다');
  await calm(w);
  out.end = await endOf(w);
  return out;
} });

/* 9. export_after_lost_answer(F3, 큰 사진): dpi 300 + Enter → 그 요청을 서버에 닿게 한 뒤(200, 작업 S) 화면에는 끊김으로 줌 →
      화면이 그 끊김을 처리하자마자 Ctrl+S.
      조건: 축척 요청 200(작업 있음). 단언(파이썬): S 가 서버에서 끝나기 전에는 내보내기 요청이 나가지 않음, 끝난 뒤 화면이
      받은 사진 정보 뒤에 한 번 나감, 내보낸 결과의 축척이 300 dpi. */
STEPS.push({ name: 'export_after_lost_answer', group: 'plan', fn: async (ctx) => {
  const w = ctx.w;
  const out = { lost: [] };
  const a = await prep(ctx, 'big', 'A');
  out.id = a.id;
  out.fileName = path.basename(a.file);
  const put = w.rig.plan('scale', { lose: true });
  await act.dpi(w, 300);
  const sr = await within(put.answered.p, WAIT_MS, '축척 요청의 답');
  out.put = { status: sr.status, job: sr.json && sr.json.job_id };
  if (sr.status !== 200 || !out.put.job) {
    throw new NotMade('축척 요청이 작업을 만들지 않았습니다: ' + JSON.stringify(out.put));
  }
  out.lost.push(new URL(put.request.url()).pathname);
  const ends = {};
  const sEnd = watchEnd(w, out.put.job, ends, 'S');
  await within(put.delivered.p, WAIT_MS, '끊김을 화면에 줌');
  // 화면이 끊김을 받아 처리한 바로 뒤(서버가 받았는지 모르는 동안)에 누릅니다. 끊김을 처리하기 전에 누르는 순서는 group refix 의
  // scale_lost_after_ctrl_s 가 봅니다(재수정 1차 func-2 부터 두 순서의 끝이 같음: 다시 물은 뒤 한 번 내보냄)
  await scaleIdle(w);
  await w.page.keyboard.press('Control+s');
  out.pressedAt = Date.now() - w.rec.t0;
  await sEnd;
  out.ends = ends;
  await within((async () => {
    while (!w.rec.answers.some((r) => r.kind === 'export')) {
      await sleep(50);
    }
  })(), 15000, '내보내기 요청이 나가지 않았습니다');
  await w.page.waitForFunction(() => {
    const box = document.getElementById('toast-box');
    return !box.hidden && box.textContent.indexOf('내보냈습니다.') >= 0;
  }, null, { timeout: 15000 });
  await calm(w);
  await w.rec.flush();
  const exp = w.rec.answers.find((r) => r.kind === 'export');
  if (exp && exp.job) {
    const res = await w.page.request.get(new URL('/api/jobs/' + encodeURIComponent(exp.job), w.url).toString());
    const job = await res.json();
    out.exported = { status: job.status, images: ((job.result || {}).images || []).map((im) => ({ id: im.id, scale: im.scale })),
                     folder: (job.result || {}).folder || null };
  }
  out.end = await endOf(w);
  return out;
} });

// ---------------------------------------------------------------------------
// 01b85bf 에서 찾은 나쁜 순서 다섯(p14 hunt3 의 D·F 경우를 화면 밖에서만 보도록 옮김), 코드로만 읽은 순서 둘, D1·D3·D4·D5
// ---------------------------------------------------------------------------

/** 일꾼(작업 줄은 하나)을 붙잡아 둘 다른 창의 분석: 큰 사진 B 를 연(분석하지 않음) 뒤 그 사진에 API 로 분석을 넣습니다.
    그동안 들어온 내 작업은 줄에서 기다립니다(화면이 받은 사진 정보에 기다리는 작업으로 보임). */
async function occupyWorker(w, bigId) {
  const o = await outside(w, 'POST', '/analyze', { settings: { thin_iterations: 1 } }, bigId);
  if (o.status !== 202 || !o.job) {
    throw new Error('일꾼을 붙잡을 분석이 받아들여지지 않았습니다: ' + JSON.stringify(o.json));
  }
  return o.job;
}

/* O1. error_tracked_then_scale(hunt3 D:error:tracked-then-put): 원본 사본을 바꿔 둠 → 모양 단추 [정사각형](202 K). 화면은 K 를
       기다리는 작업으로 받아 묻기 시작하는데 그 물음은 붙잡아 둠 → 서버에서 K 가 오류로 끝남 → 파일을 되돌림 → dpi 300(200, 작업 S)
       → S 가 서버에서 끝나고 0.6초 뒤 K 의 물음을 풂. (K 가 줄에서 기다리게 큰 사진 B 의 다른 창 분석으로 일꾼을 붙잡아 둡니다.)
       조건: K 202, 화면이 K 를 물음, K 가 error, S 200(작업). release: 'after-end'(S 가 끝난 뒤 풂) 또는 'after-answer'(축척 답을
       받자마자 풂: 코드로만 읽은 순서 2 '보낸 분석의 오류를 알기 전에 축척을 바꿈') */
async function errorThenScale(ctx, release) {
  const w = ctx.w;
  const out = {};
  const b = await prep(ctx, 'big', 'B', false);
  const a = await prep(ctx, 'base', 'A');
  out.ids = { A: a.id, B: b.id };
  const restore = breakFile(a.file);
  try {
    out.blocker = await occupyWorker(w, b.id);
    const post = w.rig.plan('analyze', { holdScreen: true });
    await act.kernel(w, 'rect');
    const pr = await within(post.answered.p, WAIT_MS, '분석 요청의 답');
    out.K = pr.json && pr.json.job_id;
    if (pr.status !== 202 || !out.K) {
      throw new NotMade('분석 요청이 받아들여지지 않았습니다: ' + pr.status);
    }
    w.rig.jobHold = (n) => n === out.K;
    post.toScreen.open();
    await waitHeld(w, out.K, 4000);
    out.kEnd = await serverJobEnd(w, out.K, 15000);
    if (out.kEnd !== 'error') {
      throw new NotMade('K 가 오류로 끝나지 않았습니다: ' + out.kEnd);
    }
    restore();
    const put = w.rig.plan('scale', {});
    await act.dpi(w, 300);
    const sr = await within(put.answered.p, WAIT_MS, '축척 요청의 답');
    out.put = { status: sr.status, S: sr.json && sr.json.job_id };
    if (sr.status !== 200 || !out.put.S) {
      throw new NotMade('축척 요청이 작업을 만들지 않았습니다: ' + JSON.stringify(out.put));
    }
    await within(put.delivered.p, WAIT_MS, '축척 답을 화면에 줌');
    if (release === 'after-answer') {
      out.heldAtRelease = w.rig.held(out.K).length;
      w.rig.releaseJobs();
    }
    out.sEnd = await serverJobEnd(w, out.put.S, 15000);
    if (release !== 'after-answer') {
      await sleep(600);
      out.mid = await look(w.page);
      out.heldAtRelease = w.rig.held(out.K).length;
      w.rig.releaseJobs();
    }
    await sleep(900);
    await calm(w);
    out.end = await endOf(w);
  } finally {
    restore();
  }
  return out;
}

STEPS.push({ name: 'error_tracked_then_scale', group: 'orders', fn: (ctx) => errorThenScale(ctx, 'after-end') });

/* O2. error_then_scale_answer_first(hunt3 D:error:rck:put,post:hold-none): 원본 사본을 바꿔 둠 → 모양 단추(202 K, 답은 화면 앞에서
       붙잡음) → K 가 서버에서 오류 → 파일을 되돌림 → dpi 300(200 S, 답도 붙잡음) → 화면에 축척 답을 먼저 주고 그 처리가 끝난 뒤
       분석 답을 줌. 조건: K 202·error, S 200(작업).
       재수정 3~6차(사진마다 한 줄)에는 분석 답을 기다리는 동안 친 축척이 줄에 서서 '축척 답이 분석 답보다 먼저 화면에 닿는' 차례가
       생기지 않았습니다(그때는 scaleSentWhileHeld 0 을 보았음). [재수정 7차, 2026-12-18] 줄을 없애 축척은 누를 때 나가므로
       (PHASE4_PLAN 24.8 의 60) 처음(d70c967)의 차례로 되돌립니다. scaleSentWhileHeld 는 이제 1 이어야 합니다. 끝은 O1 과 같습니다. */
STEPS.push({ name: 'error_then_scale_answer_first', group: 'orders', fn: async (ctx) => {
  const w = ctx.w;
  const out = {};
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const restore = breakFile(a.file);
  try {
    const post = w.rig.plan('analyze', { holdScreen: true });
    await act.kernel(w, 'rect');
    const pr = await within(post.answered.p, WAIT_MS, '분석 요청의 답');
    out.K = pr.json && pr.json.job_id;
    if (pr.status !== 202 || !out.K) {
      throw new NotMade('분석 요청이 받아들여지지 않았습니다: ' + pr.status);
    }
    out.kEnd = await serverJobEnd(w, out.K);
    if (out.kEnd !== 'error') {
      throw new NotMade('K 가 오류로 끝나지 않았습니다: ' + out.kEnd);
    }
    restore();
    const put = w.rig.plan('scale', { holdScreen: true });
    await act.dpi(w, 300);
    const sr = await within(put.answered.p, WAIT_MS, '축척 요청의 답');
    out.scaleSentWhileHeld = post.delivered.fired ? 0 : 1;
    out.put = { status: sr.status, S: sr.json && sr.json.job_id };
    if (sr.status !== 200 || !out.put.S) {
      throw new NotMade('축척 요청이 작업을 만들지 않았습니다: ' + JSON.stringify(out.put));
    }
    put.toScreen.open();
    out.putDeliveredAt = (await within(put.delivered.p, WAIT_MS, '축척 답을 화면에 줌')) - w.rec.t0;
    await scaleIdle(w);
    await sleep(60);
    post.toScreen.open();
    out.postDeliveredAt = (await within(post.delivered.p, WAIT_MS, '분석 답을 화면에 줌')) - w.rec.t0;
    out.sEnd = await serverJobEnd(w, out.put.S);
    await sleep(900);
    out.mid = await look(w.page);
    await calm(w);
    out.end = await endOf(w);
  } finally {
    restore();
  }
  return out;
} });

/* O3·O4. two_answers_while_away_put_post / _post_put(hunt3 F:two:answers-while-away): 사진 둘. A 에서 모양 단추 + dpi 300(두 답 모두
       화면 앞에서 붙잡음) → B 로 옮김 → 답을 풂(축척 먼저 / 분석 먼저) → 작업이 서버에서 끝나고 1.5초 뒤 A 로 돌아옴.
       재수정 3~6차에는 축척이 분석 답과 K 의 끝을 기다렸다 나가 두 답을 함께 붙잡을 수 없었습니다. [재수정 7차] 축척은 누를 때
       나가므로 처음 차례로 되돌립니다(awayStep 의 설명). 끝은 두 갈래 모두 같아야 합니다. */
STEPS.push({ name: 'two_answers_while_away_put_post', group: 'orders',
             fn: (ctx) => awayStep(ctx, { dpi: true, release: 'put,post' }) });
STEPS.push({ name: 'two_answers_while_away_post_put', group: 'orders',
             fn: (ctx) => awayStep(ctx, { dpi: true, release: 'post,put' }) });

/* O5. two_followers_finish_while_away(hunt3 F:two:followers-finish-while-away): 사진 둘. A 에서 모양 단추 + dpi 300(두 답 모두 붙잡음)
       → 축척 답을 먼저 주고(그 작업 S 를 묻는 것은 붙잡음) 분석 답을 줌 → S 가 서버에서 끝남 → B 로 옮김 → S 의 물음을 풂 → 1.2초
       뒤 A 로 돌아옴. 조건: K 202, S 200(작업), 분석 답을 준 뒤 화면이 받은 A 의 사진 정보에 S 가 기다리는 작업으로 있음, S done.
       (재수정 1차 review-01) 누르기 전에 큰 사진 C 의 다른 창 분석으로 일꾼을 붙잡아(O1·C2 와 같음) S 가 서버 줄에 남게 합니다.
       그래야 분석 답 뒤에 화면이 S 를 기다리는 작업으로 받아 따라가기 시작하는 끼어듦이 생깁니다. 그 사진 정보가 4초 안에 오지
       않으면 '만들어지지 않음'으로 다시 만듭니다.
       재수정 3~6차(사진마다 한 줄)에는 축척이 K 의 끝을 기다렸다 나가 이 차례가 생기지 않았습니다(그때는 사진 정보에 K 가 있는 것과
       scaleSentWhileHeld 0 을 보았음). [재수정 7차, 2026-12-18] 축척은 누를 때 나가므로(PHASE4_PLAN 24.8 의 60) 처음 차례로 되돌립니다. */
STEPS.push({ name: 'two_followers_finish_while_away', group: 'orders', fn: async (ctx) => {
  const w = ctx.w;
  const out = {};
  const c = await prep(ctx, 'big', 'C', false);
  const two = await prepTwo(ctx, 'base');
  out.ids = { A: two.a.id, B: two.b.id, C: c.id };
  const post = w.rig.plan('analyze', { holdScreen: true });
  const put = w.rig.plan('scale', { holdScreen: true });
  out.blocker = await occupyWorker(w, c.id);
  await act.kernel(w, 'rect');
  const pr = await within(post.answered.p, WAIT_MS, '분석 요청의 답');
  await act.dpi(w, 300);
  const sr = await within(put.answered.p, WAIT_MS, '축척 요청의 답');
  out.scaleSentWhileHeld = post.delivered.fired ? 0 : 1;
  out.order = { post: pr.status, K: pr.json && pr.json.job_id, put: sr.status, S: sr.json && sr.json.job_id };
  if (pr.status !== 202 || sr.status !== 200 || !out.order.S) {
    throw new NotMade('서버가 요청을 받아들이지 않았습니다: ' + JSON.stringify(out.order));
  }
  w.rig.jobHold = (n) => n === out.order.S;
  put.toScreen.open();
  await within(put.delivered.p, WAIT_MS, '축척 답을 화면에 줌');
  await scaleIdle(w);
  await sleep(60);
  post.toScreen.open();
  const deliveredAt = (await within(post.delivered.p, WAIT_MS, '분석 답을 화면에 줌')) - w.rec.t0;
  out.postDeliveredAt = deliveredAt;
  // 보려는 끼어듦: 분석 답을 준 뒤 화면이 받은 A 의 사진 정보에 S 가 아직 기다리는 작업으로 있음(일꾼을 붙잡아 둔 동안)
  const aPath = '/api/images/' + encodeURIComponent(two.a.id);
  const seen = await waitInfoAnswer(w, (ans) => ans.path === aPath && ans.pending === out.order.S && ans.t >= deliveredAt - 5,
    4000, '분석 답 뒤의 사진 정보에 S 가 기다리는 작업으로 오지 않았습니다', true);
  out.seenAfterPost = { t: seen.t, pending: seen.pending };
  out.blockerEnd = await serverJobEnd(w, out.blocker, 20000);
  out.sEnd = await serverJobEnd(w, out.order.S, 20000);
  out.kEnd = await serverJobEnd(w, out.order.K);
  if (out.sEnd !== 'done') {
    throw new NotMade('S 가 서버에서 끝나지 않았습니다: ' + out.sEnd);
  }
  await sleep(300);
  out.held = w.rig.held(out.order.S).length;
  await goTo(w, two.b.id, false);
  w.rig.releaseJobs();
  await sleep(1200);
  const away = await look(w.page);
  out.away = { files: away.files, currentId: away.currentId };
  await goTo(w, two.a.id);
  await calm(w);
  out.end = await endOf(w, [two.a.id, two.b.id]);
  return out;
} });

/* C1. analysis_answers_swapped(코드로만 읽은 순서 1): 모양 단추 [정사각형](요청 1) → 세기 3 + Enter(요청 2). 서버에는 차례대로
       닿고(둘 다 202), 화면에는 요청 2 의 답을 먼저, 요청 1 의 답을 나중에 줍니다. */
STEPS.push({ name: 'analysis_answers_swapped', group: 'orders', fn: async (ctx) => {
  const w = ctx.w;
  const out = {};
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const p1 = w.rig.plan('analyze', { holdScreen: true });
  const p2 = w.rig.plan('analyze', { holdScreen: true });
  await act.kernel(w, 'rect');
  const r1 = await within(p1.answered.p, WAIT_MS, '요청 1 의 답');
  await act.thin(w, 3, true);
  const r2 = await within(p2.answered.p, WAIT_MS, '요청 2 의 답');
  out.order = { first: r1.status, A1: r1.json && r1.json.job_id, second: r2.status, A2: r2.json && r2.json.job_id,
                bodies: [p1.body, p2.body] };
  if (r1.status !== 202 || r2.status !== 202) {
    throw new NotMade('두 요청이 모두 받아들여지지 않았습니다: ' + JSON.stringify(out.order));
  }
  p2.toScreen.open();
  await within(p2.delivered.p, WAIT_MS, '요청 2 의 답을 화면에 줌');
  await sleep(200);
  p1.toScreen.open();
  await within(p1.delivered.p, WAIT_MS, '요청 1 의 답을 화면에 줌');
  out.ends = { A1: await serverJobEnd(w, out.order.A1), A2: await serverJobEnd(w, out.order.A2) };
  await calm(w);
  out.end = await endOf(w);
  return out;
} });

/* C2. scale_before_known_error(코드로만 읽은 순서 2): O1 과 같은 앞부분, 축척 답을 받자마자 K 의 물음을 풂. */
STEPS.push({ name: 'scale_before_known_error', group: 'orders', fn: (ctx) => errorThenScale(ctx, 'after-answer') });

/* D1. remove_reopen_error_switch: 사진 둘(B, A). 원본 사본 A 를 바꿔 둠 → A 에서 모양 단추(요청은 서버 앞에서 붙잡음) → A 를 목록에서
       뺌(서버 앞에서 붙잡음) → 분석 요청을 서버에 보냄(202 K) → K 가 오류로 끝남 → 빼기를 서버에 보냄(200) → 화면이 빼기 답을 받고
       B 로 옮김 → 분석 답을 줌 → 파일을 되돌리고 A 를 다시 엶(읽기 요청은 서버 앞에서 붙잡음) → B 를 고름 → A 의 읽기를 서버에 보냄.
       조건: K 202·error, 빼기 200. 단언(파이썬): K 의 오류 글이 한 번 뜸(B 를 보는 동안도 되고, 다시 A 를 볼 때 더 뜨지 않음). */
STEPS.push({ name: 'remove_reopen_error_switch', group: 'orders', fn: async (ctx) => {
  const w = ctx.w;
  const out = {};
  const two = await prepTwo(ctx, 'base');
  out.ids = { A: two.a.id, B: two.b.id };
  const restore = breakFile(two.a.file);
  try {
    const post = w.rig.plan('analyze', { holdServer: true, holdScreen: true });
    const rem = w.rig.plan('remove', { holdServer: true });
    // 재수정 3차(사진마다 한 줄): 분석이 도는 동안 누른 빼기는 그 끝을 기다리므로, 빼기를 먼저 누르고(서버 앞에서 붙잡음) 그 답 전에
    // 모양 단추를 누르는 차례로 같은 서버 쪽 차례(분석이 오류로 끝난 뒤 빼기 200)를 만듭니다(replay.js 의 D1 과 같음)
    await act.remove(w, two.a.id);
    await within(rem.arrived.p, WAIT_MS, '빼기 요청이 나가지 않았습니다');
    await act.kernel(w, 'rect');
    await within(post.arrived.p, WAIT_MS, '분석 요청이 나가지 않았습니다');
    post.toServer.open();
    const pr = await within(post.answered.p, WAIT_MS, '분석 요청의 답');
    out.K = pr.json && pr.json.job_id;
    if (pr.status !== 202 || !out.K) {
      throw new NotMade('분석 요청이 받아들여지지 않았습니다: ' + pr.status);
    }
    out.kEnd = await serverJobEnd(w, out.K);
    if (out.kEnd !== 'error') {
      throw new NotMade('K 가 오류로 끝나지 않았습니다: ' + out.kEnd);
    }
    rem.toServer.open();
    const rr = await within(rem.answered.p, WAIT_MS, '빼기 요청의 답');
    out.remove = rr.status;
    if (rr.status !== 200) {
      throw new NotMade('빼기가 받아들여지지 않았습니다: ' + rr.status);
    }
    await within(rem.delivered.p, WAIT_MS, '빼기 답을 화면에 줌');
    await w.page.waitForFunction((b) => window.PlantimgApp.getState().currentId === b, two.b.id, { timeout: WAIT_MS });
    post.toScreen.open();
    await within(post.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
    await lib.settle(w.page, w.watch, WAIT_MS);
    out.afterRemove = await look(w.page);
    restore();
    const load = w.rig.plan('load', { holdServer: true });
    await lib.pastePath(w.page, 'path-input', two.a.file);
    await within(load.arrived.p, WAIT_MS, '다시 연 A 의 읽기 요청이 나가지 않았습니다');
    out.reopenLoad = { path: new URL(load.request.url()).pathname };
    await w.page.waitForFunction((id) => window.PlantimgApp.getState().currentId === id, two.a.id, { timeout: WAIT_MS })
      .catch(() => null);
    out.reopenedSameId = (await currentId(w.page)) === two.a.id;
    await goTo(w, two.b.id, false);
    load.toServer.open();
    const lr = await within(load.answered.p, WAIT_MS, '다시 연 A 의 읽기 답');
    out.load = lr.status;
    await calm(w);
    out.whileB = await look(w.page);
    await goTo(w, two.a.id);
    await calm(w);
    out.end = await endOf(w, [two.a.id, two.b.id]);
  } finally {
    restore();
  }
  return out;
} });

/* D3. bad_value_reject_before_timer / _after_timer: 최소 면적 칸에 서버가 받지 않는 값('0.0.5', 화면은 글자 그대로 보냄)을 넣고
       Enter(요청 1, 400 답은 화면 앞에서 붙잡음) → 같은 칸에 0.05 를 침(0.5초 기다림). 거절 답을 0.5초 타이머가 요청 2 를 보내기
       앞에(before) / 요청 2 가 나간 뒤에(after) 줌. 단언(파이썬): 두 걸음의 끝(보이는 설정·오류 글·흐림)이 같음. */
async function badValueStep(ctx, when) {
  const w = ctx.w;
  const out = {};
  w.watch.allow(400, 'POST', /\/analyze$/);
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const p1 = w.rig.plan('analyze', { holdScreen: true });
  const p2 = w.rig.plan('analyze', {});
  await w.page.fill(sel('min-area-input'), '0.0.5');
  await w.page.keyboard.press('Enter');
  const r1 = await within(p1.answered.p, WAIT_MS, '요청 1 의 답');
  out.first = { status: r1.status, code: r1.json && r1.json.error ? r1.json.error.code : null, body: p1.body };
  if (r1.status !== 400) {
    throw new Error('서버가 그 값을 400 으로 거절하지 않았습니다: ' + JSON.stringify(out.first));
  }
  await w.page.fill(sel('min-area-input'), '0.05');
  out.typedAt = Date.now() - w.rec.t0;
  if (when === 'before') {
    p1.toScreen.open();
    await within(p1.delivered.p, WAIT_MS, '거절 답을 화면에 줌');
    out.deliveredAt = Date.now() - w.rec.t0;
    if (p2.arrived.fired) {
      throw new NotMade('거절 답을 주기 전에 0.5초 타이머가 요청 2 를 보냈습니다');
    }
    await within(p2.arrived.p, WAIT_MS, '요청 2 가 나가지 않았습니다');
  } else {
    await within(p2.arrived.p, WAIT_MS, '요청 2 가 나가지 않았습니다');
    p1.toScreen.open();
    await within(p1.delivered.p, WAIT_MS, '거절 답을 화면에 줌');
    out.deliveredAt = Date.now() - w.rec.t0;
  }
  const r2 = await within(p2.answered.p, WAIT_MS, '요청 2 의 답');
  out.second = { status: r2.status, job: r2.json && r2.json.job_id, body: p2.body };
  if (out.second.job) {
    out.secondEnd = await serverJobEnd(w, out.second.job);
  }
  await calm(w);
  out.end = await endOf(w);
  return out;
}

STEPS.push({ name: 'bad_value_reject_before_timer', group: 'orders', fn: (ctx) => badValueStep(ctx, 'before') });
STEPS.push({ name: 'bad_value_reject_after_timer', group: 'orders', fn: (ctx) => badValueStep(ctx, 'after') });

/* D4. number_then_remove_busy(큰 사진): 모양 단추 [정사각형](202 K, 1초 넘게 돎) → 세기 칸에 3(0.5초 기다림) → 0.5초 안에 목록에서 빼기
       → 서버는 K 가 기다리는 중이라 409 busy. 조건: 빼기 409. 단언(파이썬): 세기 3 을 실은 분석 요청이 빼기 거절 뒤에 나가고, 끝에
       서버·화면 모두 세기 3·[정사각형].
       재수정 3차(2026-12-12, 사진마다 한 줄): 내 분석이 도는 동안 누른 빼기는 그 끝을 기다렸다 나가므로 내 작업으로는 409 busy 가 나지
       않습니다. 빼기가 409 를 받는 것은 이 화면이 모르는 다른 창의 작업이 서버에서 기다릴 때뿐이라(replay.js 의 D4, 탐색기 d4x),
       그 차례로 만듭니다: 일꾼을 큰 사진 C 의 다른 창 분석으로 붙잡음 → A 의 세기 칸에 3(0.5초 기다림) → 0.5초 안에 빼기(서버 앞에서
       붙잡음) → 다른 창이 A 의 축척을 300 dpi 로 바꿈(작업 X 가 서버 줄에 남음) → 빼기를 서버에 보냄(409 busy). 단언(파이썬): 세기 3 을
       실은 분석 요청이 빼기 거절 뒤에 나가고, 끝에 서버·화면 모두 세기 3·300 dpi. */
STEPS.push({ name: 'number_then_remove_busy', group: 'orders', fn: async (ctx) => {
  const w = ctx.w;
  const out = {};
  w.watch.allow(409, 'POST', /\/remove$/);
  w.watch.allow(409, 'POST', /\/analyze$/);
  const c = await prep(ctx, 'big', 'C', false);
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  out.blocker = await occupyWorker(w, c.id);
  const rem = w.rig.plan('remove', { holdServer: true });
  await act.thin(w, 3, false);
  await act.remove(w, a.id);
  await within(rem.arrived.p, WAIT_MS, '빼기 요청이 나가지 않았습니다');
  out.numberSentBeforeRemove = w.rec.requests.some((r) => r.kind === 'analyze' && r.body && r.body.settings
    && r.body.settings.thin_iterations === 3);
  const o = await outside(w, 'PUT', '/scale', { method: 'dpi', dpi: 300 }, a.id);
  out.other = { status: o.status, job: o.job };
  if (o.status !== 200 || !o.job) {
    throw new Error('다른 창의 축척 바꿈이 작업을 만들지 않았습니다: ' + JSON.stringify(o.json));
  }
  rem.toServer.open();
  const rr = await within(rem.answered.p, WAIT_MS, '빼기 요청의 답');
  out.remove = { status: rr.status, code: rr.json && rr.json.error ? rr.json.error.code : null, t: Date.now() - w.rec.t0 };
  if (rr.status !== 409) {
    throw new NotMade('빼기가 거절되지 않았습니다(다른 창의 작업이 이미 끝남): ' + rr.status);
  }
  out.blockerEnd = await serverJobEnd(w, out.blocker, 20000);
  out.otherEnd = await serverJobEnd(w, o.job, 20000);
  await within((async () => {
    while (!w.rec.requests.some((r) => r.kind === 'analyze' && r.body && r.body.settings
      && r.body.settings.thin_iterations === 3)) {
      await sleep(50);
    }
  })(), 8000, '세기 3 을 실은 분석 요청이 나가지 않았습니다').catch((e) => {
    out.noResend = String(e.message);
  });
  await sleep(300);
  await calm(w);
  await serverIdle(w, a.id);
  await calm(w);
  out.end = await endOf(w);
  return out;
} });

/* D5. post_before_remove_reaches_reopened: 사진 둘(B, A). A 에서 모양 단추(요청은 서버 앞에서 붙잡음) → A 를 목록에서 뺌(200) → A 를
       다시 엶 → 붙잡았던 분석 요청을 서버에 보냄. 조건: 빼기 200, 다시 연 A 가 같은 번호. 단언(파이썬): 서버가 409 stale_request,
       서버·화면 모두 모양이 바뀌지 않음, 오류 글 없음. */
STEPS.push({ name: 'post_before_remove_reaches_reopened', group: 'orders', fn: async (ctx) => {
  const w = ctx.w;
  const out = {};
  w.watch.allow(409, 'POST', /\/analyze$/);
  const two = await prepTwo(ctx, 'base');
  out.ids = { A: two.a.id, B: two.b.id };
  const post = w.rig.plan('analyze', { holdServer: true });
  const rem = w.rig.plan('remove', { holdServer: true });
  // 재수정 3차(사진마다 한 줄): 분석 답을 기다리는 동안 누른 빼기는 그 답과 끝을 기다리므로, 빼기를 먼저 누르고(서버 앞에서 붙잡음)
  // 그 답 전에 모양 단추를 누른 뒤 빼기를 서버에 보냅니다(replay.js 의 D5 와 같음)
  await act.remove(w, two.a.id);
  await within(rem.arrived.p, WAIT_MS, '빼기 요청이 나가지 않았습니다');
  await act.kernel(w, 'rect');
  await within(post.arrived.p, WAIT_MS, '분석 요청이 나가지 않았습니다');
  rem.toServer.open();
  const rr = await within(rem.answered.p, WAIT_MS, '빼기 요청의 답');
  out.remove = rr.status;
  if (rr.status !== 200) {
    throw new NotMade('빼기가 받아들여지지 않았습니다: ' + rr.status);
  }
  // 붙잡은 분석 요청이 가는 중이라 화면은 가라앉지 않습니다(settle 을 쓰지 않음). B 를 다 읽을 때까지만 기다립니다
  await w.page.waitForFunction((b) => window.PlantimgApp.getState().currentId === b && !window.PlantimgApp.getState().loading
    && document.body.dataset.status === 'analyzed', two.b.id, { timeout: WAIT_MS });
  await lib.pastePath(w.page, 'path-input', two.a.file);
  await w.page.waitForFunction((id) => window.PlantimgApp.getState().currentId === id && !window.PlantimgApp.getState().loading,
    two.a.id, { timeout: WAIT_MS }).catch(() => null);
  out.reopenedSameId = (await currentId(w.page)) === two.a.id;
  if (!out.reopenedSameId) {
    throw new Error('다시 연 A 가 같은 번호로 되살아나지 않았습니다');
  }
  post.toServer.open();
  const pr = await within(post.answered.p, WAIT_MS, '분석 요청의 답');
  out.post = { status: pr.status, code: pr.json && pr.json.error ? pr.json.error.code : null, body: post.body };
  await calm(w);
  out.end = await endOf(w, [two.a.id]);
  return out;
} });

// ---------------------------------------------------------------------------
// 재수정 1차(2026-12-12): 독립 검증이 찾은 순서(group 'refix', tests/integration/test_app_sync_e2e_refix.py. 파일 하나의 180초 한도에
// 들게 func-6·func-7·func-3 의 걸음은 group 'refix2', tests/integration/test_app_sync_e2e_refix2.py)
// ---------------------------------------------------------------------------

/** 내보내기 요청의 답이 화면에 닿을 때까지 ms 기다립니다. 돌려주는 값: 닿았으면 true */
async function exportAnswered(w, ms) {
  try {
    await within((async () => {
      while (!w.rec.answers.some((r) => r.kind === 'export')) {
        await sleep(50);
      }
    })(), ms, '내보내기 요청이 나가지 않았습니다');
    return true;
  } catch (e) {
    return false;
  }
}

/** 마지막 내보내기 작업의 끝(서버에 물음): {status, names, folder, code, images} 또는 null.
    [재수정 6차] code: 오류로 끝났으면 그 까닭(export_chain 등), images: 결과 폴더의 분석조건.json 에서 사진 이름마다
    {dpi, kernel}(내보낸 축척과 모양 단추. 예약이 누를 때 나가므로 '무엇을 내보냈는지'를 파일로 봅니다) */
async function exportedOf(w) {
  await w.rec.flush();
  const exp = w.rec.answers.filter((r) => r.kind === 'export').pop();
  if (!exp || !exp.job) {
    return null;
  }
  await serverJobEnd(w, exp.job, 20000);
  const res = await w.page.request.get(new URL('/api/jobs/' + encodeURIComponent(exp.job), w.url).toString());
  const job = await res.json();
  const folder = (job.result || {}).folder;
  let images = null;
  if (job.status === 'done' && folder) {
    images = {};
    const cond = JSON.parse(fs.readFileSync(path.join(folder, '분석조건.json'), 'utf8').replace(/^\uFEFF/, ''));
    for (const im of cond.images || []) {
      images[im.name] = { dpi: (im.scale || {}).dpi, kernel: (im.settings || {}).thin_kernel };
    }
  }
  return { status: job.status, names: ((job.result || {}).images || []).map((im) => im.name), folder: Boolean(folder),
           code: (job.error || {}).code || null, images: images };
}

/* R1. edit_409_*(SUITE-01): 큰 사진 A(분석함). 표의 물체 하나를 고르고(되돌리기 차례는 먼저 물체 하나를 빼 둠) → [빼기] 또는
       Ctrl+Z(요청은 서버 앞에서 붙잡음) → 모양 단추 [정사각형](202 K, 작업 묻기는 붙잡음) → Ctrl+S(도는 중이라 걸어 둠) → K 가
       서버에서 끝남 → 붙잡은 편집 요청을 서버에 보냄(옛 판이라 409). first: 'edit' 이면 409 를 화면에 준 뒤 작업 묻기를 풂,
       'job' 이면 작업 묻기를 풀어 화면이 끝을 받은 뒤 409 를 줌. 서버 쪽 차례는 두 갈래가 같습니다.
       조건: K 202·done, 편집 409. 단언(파이썬): 두 갈래 모두 내보내기 한 번, 걸어 둔 것이 남지 않음.
       [재수정 6차] 예약은 누를 때 나가 K 에 핀합니다(24.8 의 51). 조건을 '누른 뒤 K 가 서버에서 아직 돎'(kAtPress)으로, 내보낸
       A 가 K 의 결과([정사각형])인지를 더 봅니다.
       [재수정 4차 (나), 2026-12-12] 이 화면의 분석 요청은 보낸 편집의 답 뒤에 나가므로(PHASE4_PLAN 24.8 의 40) 편집보다 먼저
       서버에 닿는 분석 K 는 다른 창이 하듯 서버에 바로 넣습니다(모양 [정사각형]. 규칙 시험 SUITE01 의 busy·job 과 같은 맞춤).
       편집 요청이 가는 동안 화면은 그 사진의 사진 정보를 다시 묻지 않으므로(R13) K 를 409 답의 사진 상태로 처음 압니다. 그래서
       편집은 K 가 도는 동안 서버에 닿아 409 busy 를 받고(답은 화면 앞에서 붙잡음), first 'edit' 이면 그 답을 K 가 끝나기 전에
       화면에 줍니다(화면이 K 를 따라가고 그 물음을 붙잡았다가 K 가 서버에서 끝난 뒤 풂), 'job' 이면 K 가 서버에서 끝난 뒤에 줍니다.
       두 갈래 모두 409 의 글이 같아(busy) 끝에 보이는 것을 견줄 수 있습니다. 조건: K 202·done, 편집 409 busy. */
async function editConflictChain(ctx, kind, first) {
  const w = ctx.w;
  const out = { kind: kind, first: first };
  w.watch.allow(409, 'POST', /\/(edit|undo|redo)$/);
  const a = await prep(ctx, 'big', 'A');
  out.id = a.id;
  out.fileName = path.basename(a.file);
  await w.page.click('[id="object-table-body"] tr:nth-child(2)');
  if (kind === 'undo') {
    await w.page.click(sel('exclude-button'));
    await lib.settle(w.page, w.watch, WAIT_MS);
    await w.page.waitForFunction(() => !document.getElementById('undo-button').disabled, null, { timeout: WAIT_MS });
  }
  const ed = w.rig.plan('edit', { holdServer: true, holdScreen: true });
  if (kind === 'undo') {
    await w.page.click(sel('undo-button'));
  } else {
    await w.page.click(sel('exclude-button'));
  }
  await within(ed.arrived.p, WAIT_MS, '편집 요청이 나가지 않았습니다');
  // [재수정 4차 (나)] 편집보다 먼저 서버에 닿는 분석은 다른 창이 넣습니다(이 화면의 분석은 편집 답 뒤에 나감)
  const o = await outside(w, 'POST', '/analyze', { settings: { thin_kernel: 'rect' } }, a.id);
  out.K = o.job;
  if (o.status !== 202 || !out.K) {
    throw new NotMade('다른 창의 분석 요청이 받아들여지지 않았습니다: ' + o.status);
  }
  w.rig.jobHold = first === 'edit' ? (n) => n === out.K : null;
  await w.page.keyboard.press('Control+s');
  out.afterPress = await look(w.page);
  out.kAtPress = await jobState(w, out.K);      // [재수정 6차] 누른 뒤 K 가 서버에서 아직 돎(예약이 K 에 핀함: 보려는 순서)
  ed.toServer.open();
  const er = await within(ed.answered.p, WAIT_MS, '편집 요청의 답');
  out.edit = { status: er.status, code: er.json && er.json.error ? er.json.error.code : null };
  if (er.status !== 409 || out.edit.code !== 'busy') {
    throw new NotMade('편집 요청이 409 busy 가 아닙니다(K 가 먼저 끝남): ' + JSON.stringify(out.edit));
  }
  if (first === 'job') {
    out.kEnd = await serverJobEnd(w, out.K, 15000);
  }
  ed.toScreen.open();
  await within(ed.delivered.p, WAIT_MS, '편집 답을 화면에 줌');
  if (first === 'edit') {
    await sleep(300);
    out.heldAtRelease = w.rig.held(out.K).length;
    out.kEnd = await serverJobEnd(w, out.K, 15000);
    w.rig.releaseJobs();
  }
  if (out.kEnd !== 'done') {
    throw new NotMade('K 가 끝나지 않았습니다: ' + out.kEnd);
  }
  out.exported = await exportAnswered(w, 7000);
  await calm(w);
  out.export = await exportedOf(w);
  out.end = await endOf(w);
  return out;
}

STEPS.push({ name: 'edit_409_before_job_end', group: 'refix', fn: (ctx) => editConflictChain(ctx, 'edit', 'edit') });
STEPS.push({ name: 'edit_409_after_job_end', group: 'refix', fn: (ctx) => editConflictChain(ctx, 'edit', 'job') });
STEPS.push({ name: 'undo_409_before_job_end', group: 'refix', fn: (ctx) => editConflictChain(ctx, 'undo', 'edit') });

/* R2. number_remove_back_loading(func-1, D4 의 셋째 순서): 큰 사진 C(분석하지 않음)와 사진 B·A. C 에 다른 창의 분석을 넣어 일꾼을
       붙잡음 → A 에서 모양 단추 [정사각형](202 K, 줄에서 기다림) → 세기 칸에 3(0.5초 기다림) → 0.5초 안에 A 를 목록에서 뺌(409 busy,
       답은 화면 앞에서 붙잡음) → B 를 고름 → A 를 고름(A 의 읽기 요청은 서버 앞에서 붙잡음) → 빼기 409 를 화면에 줌(A 를 읽는 중)
       → A 의 읽기를 풂. 조건: 빼기 409, 세기 3 을 실은 분석 요청이 서버에 닿을 때 K 가 아직 끝나지 않음(K 가 먼저 끝나 판 번호가
       오르면 그 요청은 409 version_conflict 로 한 번 더 보내집니다. 서버 쪽 차례가 다른 것이라 다시 만듦. 전체 시험 안에서 한 번
       그렇게 된 판이 있었음). 단언(파이썬): 세기 3 을 실은 분석 요청이 나가고, 끝에 서버·화면 모두 [정사각형]·세기 3,
       표가 흐리지 않음.
       재수정 3차(2026-12-12, 사진마다 한 줄): 내 분석이 도는 동안 누른 빼기는 그 끝을 기다렸다 나가므로 내 작업으로는 409 busy 가 나지
       않습니다. 그래서 409 busy 를 이 화면이 모르는 다른 창의 작업으로 만듭니다(replay.js 의 R func-1, 탐색기 d4z): 일꾼을 붙잡음 →
       A 의 세기 칸에 3(0.5초 기다림) → 0.5초 안에 빼기(서버 앞에서 붙잡음) → 다른 창이 A 의 축척을 300 dpi 로 바꿈(작업 X 가 서버 줄에
       남음) → 빼기를 서버에 보냄(409 busy, 답은 화면 앞에서 붙잡음) → B 를 고름 → A 를 고름(읽기는 서버 앞에서 붙잡음) → 빼기 409 를
       화면에 줌(A 를 읽는 중) → A 의 읽기를 풂. 단언(파이썬): 세기 3 을 실은 분석 요청이 한 번 나가고, 끝에 서버·화면 모두 세기 3,
       표가 흐리지 않음(모양은 처음 그대로). */
STEPS.push({ name: 'number_remove_back_loading', group: 'refix', fn: async (ctx) => {
  const w = ctx.w;
  const out = {};
  w.watch.allow(409, 'POST', /\/remove$/);
  w.watch.allow(409, 'POST', /\/analyze$/);
  const c = await prep(ctx, 'big', 'C', false);
  const two = await prepTwo(ctx, 'base');
  out.ids = { A: two.a.id, B: two.b.id, C: c.id };
  out.blocker = await occupyWorker(w, c.id);
  const rem = w.rig.plan('remove', { holdServer: true, holdScreen: true });
  await act.thin(w, 3, false);
  await act.remove(w, two.a.id);
  await within(rem.arrived.p, WAIT_MS, '빼기 요청이 나가지 않았습니다');
  const o = await outside(w, 'PUT', '/scale', { method: 'dpi', dpi: 300 }, two.a.id);
  out.other = { status: o.status, job: o.job };
  if (o.status !== 200 || !o.job) {
    throw new Error('다른 창의 축척 바꿈이 작업을 만들지 않았습니다: ' + JSON.stringify(o.json));
  }
  out.K = o.job;
  rem.toServer.open();
  const rr = await within(rem.answered.p, WAIT_MS, '빼기 요청의 답');
  out.remove = { status: rr.status, code: rr.json && rr.json.error ? rr.json.error.code : null };
  if (rr.status !== 409) {
    throw new NotMade('빼기가 거절되지 않았습니다(다른 창의 작업이 이미 끝남): ' + rr.status);
  }
  await goTo(w, two.b.id, false);
  await w.page.waitForFunction(() => !window.PlantimgApp.getState().loading, null, { timeout: WAIT_MS });
  const load = w.rig.plan('load', { holdServer: true });
  await w.page.click('.file-item[data-image-id="' + two.a.id + '"]');
  await within(load.arrived.p, WAIT_MS, 'A 의 읽기 요청이 나가지 않았습니다');
  out.loadingAtDeliver = await w.page.evaluate(() => window.PlantimgApp.getState().loading);
  out.currentAtDeliver = await currentId(w.page);
  const thin3 = (q) => {
    try {
      const b = q.postDataJSON();
      return Boolean(b && b.settings && b.settings.thin_iterations === 3);
    } catch (e) {
      return false;
    }
  };
  const resend = w.rig.plan('analyze', { when: thin3 });
  const resend2 = w.rig.plan('analyze', { when: thin3 });
  rem.toScreen.open();
  await within(rem.delivered.p, WAIT_MS, '빼기 답을 화면에 줌');
  await sleep(200);
  load.toServer.open();
  await within(load.delivered.p, WAIT_MS, 'A 의 읽기 답을 화면에 줌');
  out.kEnd = await serverJobEnd(w, out.K, 20000);
  await within((async () => {
    while (!w.rec.requests.some((r) => r.kind === 'analyze' && r.body && r.body.settings
      && r.body.settings.thin_iterations === 3)) {
      await sleep(50);
    }
  })(), 6000, '세기 3 을 실은 분석 요청이 나가지 않았습니다').catch((e) => {
    out.noResend = String(e.message);
  });
  if (!out.noResend) {
    // 재수정 3차: 다른 창의 작업 X 는 B 를 읽는 동안(읽기도 일꾼 줄에 섬) 끝나므로, 세기 3 은 A 를 다시 읽는 중에 이 화면이 아는
    // 옛 판으로 나가 409 version_conflict 를 받고 받은 판으로 한 번 다시 갑니다(다른 창이 바꾼 뒤의 설정 요청과 같은 길. 24.9 의 1).
    // 그래서 예전의 '다시 만듦'을 빼고 답을 모두 적습니다(파이썬이 마지막 답 202 와 다시 보냄 한 번까지를 봄)
    const rs = await within(resend.answered.p, WAIT_MS, '세기 3 을 실은 분석 요청의 답');
    out.resend = [{ status: rs.status, code: rs.json && rs.json.error ? rs.json.error.code : null }];
    if (rs.status === 409) {
      const rs2 = await within(resend2.answered.p, WAIT_MS, '세기 3 을 다시 실은 분석 요청의 답');
      out.resend.push({ status: rs2.status, code: rs2.json && rs2.json.error ? rs2.json.error.code : null });
    }
  }
  await sleep(300);
  await calm(w);
  out.end = await endOf(w, [two.a.id]);
  return out;
} });

/* R3. *_lost_after_ctrl_s(func-2): 큰 사진 A(분석함). dpi 300 + Enter(축척) 또는 모양 단추 [정사각형](분석) → 그 요청을 서버에
       닿게 함(200 작업 S 또는 202 작업 K) → Ctrl+S(도는 중이라 걸어 둠) → 그 뒤에 화면에는 끊김으로 줌. 화면은 다음에 성공한
       답(목록·작업 묻기)에서 연결이 돌아온 것을 알고 사진 정보를 다시 받습니다.
       조건: 축척 200(작업) 또는 분석 202, 누른 때 걸어 둠. 단언(파이썬): 내보내기 요청 한 번(서버에서 작업이 끝난 뒤), 내보낸
       결과에 A, 걸어 둔 것이 남지 않음(export_after_lost_answer 의 '끊김을 처리한 뒤 누름'과 끝이 같음).
       [재수정 6차] 예약은 누를 때 나갑니다(PHASE4_PLAN 24.8 의 51). 조건을 '누른 뒤 J 가 서버에서 아직 끝나지 않음'(jAtPress)으로,
       단언을 '내보내기 요청 한 번, 내보낸 A 가 J 의 결과(300 dpi 또는 [정사각형])'로 바꿨습니다. */
async function lostAfterCtrlS(ctx, kind) {
  const w = ctx.w;
  const out = { kind: kind, lost: [] };
  const a = await prep(ctx, 'big', 'A');
  out.id = a.id;
  out.fileName = path.basename(a.file);
  const slot = w.rig.plan(kind, { lose: true, holdScreen: true });
  if (kind === 'scale') {
    await act.dpi(w, 300);
  } else {
    await act.kernel(w, 'rect');
  }
  const r = await within(slot.answered.p, WAIT_MS, kind + ' 요청의 답');
  out.job = r.json && r.json.job_id;
  out.status = r.status;
  if (!out.job || r.status !== (kind === 'scale' ? 200 : 202)) {
    throw new NotMade(kind + ' 요청이 작업을 만들지 않았습니다: ' + r.status);
  }
  out.lost.push(new URL(slot.request.url()).pathname);
  const ends = {};
  const jEnd = watchEnd(w, out.job, ends, 'J');
  await w.page.keyboard.press('Control+s');
  out.afterPress = await look(w.page);
  out.jAtPress = await jobState(w, out.job);    // [재수정 6차] 누른 뒤 J 가 서버에서 아직 끝나지 않음(보려는 순서)
  slot.toScreen.open();
  await within(slot.delivered.p, WAIT_MS, '끊김을 화면에 줌');
  out.lostAt = Date.now() - w.rec.t0;
  await sleep(100);
  out.afterLoss = await look(w.page);
  await jEnd;
  out.ends = ends;
  out.exported = await exportAnswered(w, 15000);
  await calm(w);
  out.export = await exportedOf(w);
  out.end = await endOf(w);
  return out;
}

STEPS.push({ name: 'scale_lost_after_ctrl_s', group: 'refix', fn: (ctx) => lostAfterCtrlS(ctx, 'scale') });
STEPS.push({ name: 'analyze_lost_after_ctrl_s', group: 'refix', fn: (ctx) => lostAfterCtrlS(ctx, 'analyze') });

/* R4. scale_held_ctrl_s_conflict(func-10, 검증 GS10): 사진 A(분석함). dpi 300 + Enter(요청은 서버 앞에서 붙잡음) → Ctrl+S →
       다른 창이 A 에 분석을 넣어 끝남(판 번호가 오름) → 붙잡은 축척 요청을 서버에 보냄(옛 판이라 409).
       조건: 누른 때 축척 요청이 붙잡혀 있음, 다른 창의 분석 202·done, 축척 409. 단언(파이썬): 누를 때 내보내기 요청 없이 '분석이 끝나면
       이어서 내보냅니다' 알림, 축척이 거절된 뒤에도 내보내기 요청 0, '내보내지 않았습니다' 글(export-chain), 걸어 둔 것이 남지 않음
       (01b85bf 는 누르자마자 옛 축척으로 내보냄. PLAN 24.8).
       [재수정 6차] 예약은 누를 때 나가므로(24.8 의 51) 내보내기 요청은 누를 때 1, 끝에도 1 이고, 그 작업은 결과 폴더 없이 끝납니다
       (화면이 축척 거절을 받고 예약을 그만둠). 알림·글·걸어 둔 것이 남지 않음은 그대로입니다. */
STEPS.push({ name: 'scale_held_ctrl_s_conflict', group: 'refix', fn: async (ctx) => {
  const w = ctx.w;
  const out = {};
  w.watch.allow(409, 'PUT', /\/scale$/);
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const put = w.rig.plan('scale', { holdServer: true });
  await act.dpi(w, 300);
  await within(put.arrived.p, WAIT_MS, '축척 요청이 나가지 않았습니다');
  await w.page.keyboard.press('Control+s');
  await sleep(200);
  out.afterPress = await look(w.page);
  out.exportsAtPress = w.rec.requests.filter((r) => r.kind === 'export').length;
  const o = await outside(w, 'POST', '/analyze', { settings: { fill: false } }, a.id);
  out.other = { status: o.status, job: o.job };
  if (o.status !== 202 || !o.job) {
    throw new NotMade('다른 창의 분석이 받아들여지지 않았습니다: ' + o.status);
  }
  out.otherEnd = await serverJobEnd(w, o.job, 20000);
  put.toServer.open();
  const r = await within(put.answered.p, WAIT_MS, '축척 요청의 답');
  out.put = { status: r.status, code: r.json && r.json.error ? r.json.error.code : null };
  if (r.status !== 409) {
    throw new NotMade('축척 요청이 409 가 아닙니다: ' + JSON.stringify(out.put));
  }
  await within(put.delivered.p, WAIT_MS, '축척 답을 화면에 줌');
  out.exported = await exportAnswered(w, 2500);
  await calm(w);
  out.export = await exportedOf(w);             // [재수정 6차] 누를 때 나간 예약의 끝(결과 폴더가 없어야 함)
  out.exportsEnd = w.rec.requests.filter((r) => r.kind === 'export').length;
  out.end = await endOf(w);
  return out;
} });

/* R5. other_window_removes_*(func-4, 검증 B5): 사진 B·A(A 를 봄). 모양 단추 [정사각형](202 K, 답은 화면 앞에서 붙잡음) → K 가 서버에서
       끝남 → order 'remove_first': 다른 창이 A 를 뺌 → 6초(5초 목록 물음이 지나감) → 붙잡은 202 를 화면에 줌(뒤따르는 사진 정보가 404).
       'answer_first': 202 를 먼저 주고 화면이 사진 정보를 받은 뒤 다른 창이 A 를 뺌 → 6초.
       서버 쪽 차례는 두 갈래가 같습니다(분석 202 → K 끝 → 빼기). 단언(파이썬): 빠진 뒤(afterGone) 오류 글이 없고(특히 '사진 번호 …을
       찾지 못했습니다. 화면을 새로 고쳐 주십시오.'가 남지 않음), 보던 사진이 비워지며(내가 뺄 때와 같음), 두 갈래의 보이는 것이 같음.
       그 뒤 B 를 골라 끝 상태(end)를 봅니다. */
async function otherWindowRemoves(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  w.watch.allow(404, 'GET', /\/api\/images\/[^/]+$/);           // 빠진 사진의 정보 물음(remove_first 에서 생김)
  const two = await prepTwo(ctx, 'base');
  out.ids = { A: two.a.id, B: two.b.id };
  const post = w.rig.plan('analyze', { holdScreen: true });
  await act.kernel(w, 'rect');
  const pr = await within(post.answered.p, WAIT_MS, '분석 요청의 답');
  out.K = pr.json && pr.json.job_id;
  if (pr.status !== 202 || !out.K) {
    throw new NotMade('분석 요청이 받아들여지지 않았습니다: ' + pr.status);
  }
  out.kEnd = await serverJobEnd(w, out.K, 20000);
  const removeA = async () => {
    const o = await outside(w, 'POST', '/remove', {}, two.a.id);
    out.removed = o.status;
    if (o.status !== 200) {
      throw new NotMade('다른 창의 빼기가 받아들여지지 않았습니다: ' + o.status);
    }
  };
  if (order === 'remove_first') {
    await removeA();
    await sleep(6000);
    post.toScreen.open();
    await within(post.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
  } else {
    const t = Date.now() - w.rec.t0;
    post.toScreen.open();
    await within(post.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
    await waitInfoAnswer(w, (a) => a.path === '/api/images/' + two.a.id && a.t >= t, WAIT_MS, '분석 뒤 사진 정보 답이 오지 않았습니다');
    await removeA();
    await sleep(6000);
  }
  await sleep(500);
  await w.page.waitForFunction((id) => window.PlantimgApp.getState().currentId !== id, two.a.id, { timeout: 8000 }).catch(() => null);
  out.afterGone = await look(w.page);
  await goTo(w, two.b.id);
  await calm(w);
  out.end = await endOf(w);
  return out;
}

STEPS.push({ name: 'other_window_removes_answer_first', group: 'refix', fn: (ctx) => otherWindowRemoves(ctx, 'answer_first') });
STEPS.push({ name: 'other_window_removes_remove_first', group: 'refix', fn: (ctx) => otherWindowRemoves(ctx, 'remove_first') });

/* R6. load_lost_then_online_*(func-5, 검증 K5 o2): 사진 B·A(A 를 봄). 'lost': 목록에서 B 를 고름 → B 의 읽기 요청은 서버에 보내고(202)
       그 답은 화면에 끊김으로 줌 → 화면이 끊김을 알고, 2초 뒤 살아 있음 물음이 닿으면 연결이 돌아옴. 'normal': 같은 B 를 그냥 고름.
       서버 쪽 차례는 두 갈래가 같습니다(B 읽기). 단언(파이썬): 두 갈래 모두 끝에 B 를 보이고(읽는 중 아님, 끊김 알림·오류 글 없음)
       보이는 것이 같음. 고치기 전(7c8ce34)에는 'lost' 에서 연결이 돌아와도 보는 사진이 빈 채 남았습니다. */
async function loadLostThenOnline(ctx, order) {
  const w = ctx.w;
  const out = { order: order, lost: [] };
  const two = await prepTwo(ctx, 'base');
  out.ids = { A: two.a.id, B: two.b.id };
  const loadPath = '/api/images/' + encodeURIComponent(two.b.id) + '/load';
  if (order === 'lost') {
    const slot = w.rig.plan('load', { lose: true, when: (r) => pathOf(r) === loadPath });
    out.lost.push(loadPath);
    await w.page.click('.file-item[data-image-id="' + two.b.id + '"]');
    const r = await within(slot.answered.p, WAIT_MS, '읽기 요청의 답');
    out.load = r.status;
    if (r.status !== 202) {
      throw new NotMade('B 의 읽기 요청이 받아들여지지 않았습니다: ' + r.status);
    }
    await within(slot.delivered.p, WAIT_MS, '끊김을 화면에 줌');
    await sleep(100);
    out.afterLoss = await look(w.page);
    if (!out.afterLoss.offline) {
      throw new NotMade('화면이 끊김을 알지 못했습니다');
    }
    await w.page.waitForFunction((want) => {
      const st = window.PlantimgApp.getState();
      return !st.offline && st.currentId === want && !st.loading
        && ['ready', 'analyzed', 'stale'].indexOf(document.body.dataset.status) >= 0;
    }, two.b.id, { timeout: 12000 }).catch(() => null);
  } else {
    await goTo(w, two.b.id);
  }
  await calm(w);
  out.end = await endOf(w);
  return out;
}

STEPS.push({ name: 'load_lost_then_online_lost', group: 'refix', fn: (ctx) => loadLostThenOnline(ctx, 'lost') });
STEPS.push({ name: 'load_lost_then_online_normal', group: 'refix', fn: (ctx) => loadLostThenOnline(ctx, 'normal') });

/* R7. bad_value_away_*(func-6, 검증 L7): 사진 B·A(A 를 봄). 최소 면적 칸에 서버가 받지 않는 값('0.0.5')을 넣고 Enter(400 답은 화면 앞에서
       붙잡음) → B 를 고름 → A 를 고름. 붙잡은 거절 답을 주는 때: 'before_leave' B 를 고르기 전(보통 차례), 'on_b' B 를 보는 동안,
       'back_loading' A 로 돌아와 읽는 중(A 의 읽기 답을 붙잡음), 'back_ready' A 를 다 읽은 뒤. 서버 쪽 차례는 넷이 같습니다(분석 400).
       단언(파이썬): 넷의 끝에 보이는 것(오류 글, 최소 면적 칸 값, 흐림)이 같고 거절 글이 남지 않음. 'on_b' 는 B 를 보는 동안 A 의 거절
       글이 뜨지 않음. 고치기 전(7c8ce34 까지)에는 back_* 에서 글이 끝까지 남고 on_b 에서 B 를 보는 동안 A 의 글이 떴습니다. */
async function badValueAway(ctx, when) {
  const w = ctx.w;
  const out = { when: when };
  w.watch.allow(400, 'POST', /\/analyze$/);
  const two = await prepTwo(ctx, 'base');
  out.ids = { A: two.a.id, B: two.b.id };
  out.before = await look(w.page);
  const post = w.rig.plan('analyze', { holdScreen: true });
  await w.page.fill(sel('min-area-input'), '0.0.5');
  await w.page.keyboard.press('Enter');
  const r = await within(post.answered.p, WAIT_MS, '분석 요청의 답');
  out.post = { status: r.status, code: r.json && r.json.error ? r.json.error.code : null };
  if (r.status !== 400) {
    throw new NotMade('서버가 그 값을 400 으로 거절하지 않았습니다: ' + JSON.stringify(out.post));
  }
  // 거절 답을 붙잡은 동안은 화면이 '조용함'(lib.settle)에 이르지 않으므로, 고른 사진을 다 읽을 때까지만 기다립니다
  const shown = (id) => w.page.waitForFunction((want) => window.PlantimgApp.getState().currentId === want
    && !window.PlantimgApp.getState().loading && ['ready', 'analyzed', 'stale'].indexOf(document.body.dataset.status) >= 0, id,
  { timeout: WAIT_MS });
  const held = () => !post.delivered.fired;
  const deliver = async () => {
    post.toScreen.open();
    await within(post.delivered.p, WAIT_MS, '거절 답을 화면에 줌');
    await sleep(150);
    return look(w.page);
  };
  if (when === 'before_leave') {
    out.afterDeliver = await deliver();
  }
  await goTo(w, two.b.id, !held());
  if (held()) {
    await shown(two.b.id);
  }
  if (when === 'on_b') {
    out.afterDeliver = await deliver();
  }
  if (when === 'back_loading') {
    const loadPath = '/api/images/' + encodeURIComponent(two.a.id) + '/load';
    const ld = w.rig.plan('load', { holdScreen: true, when: (q) => pathOf(q) === loadPath });
    await goTo(w, two.a.id, false);
    await within(ld.answered.p, WAIT_MS, 'A 의 읽기 답');
    out.afterDeliver = await deliver();
    out.loadingAtDeliver = out.afterDeliver.loading;
    ld.toScreen.open();
    await within(ld.delivered.p, WAIT_MS, 'A 의 읽기 답을 화면에 줌');
    await shown(two.a.id);
  } else {
    await goTo(w, two.a.id, !held());
    if (held()) {
      await shown(two.a.id);
    }
  }
  if (when === 'back_ready') {
    out.afterDeliver = await deliver();
  }
  await calm(w);
  out.end = await endOf(w);
  return out;
}

for (const when of ['before_leave', 'on_b', 'back_loading', 'back_ready']) {
  STEPS.push({ name: 'bad_value_away_' + when, group: 'refix2', fn: (ctx) => badValueAway(ctx, when) });
}

/* R8. error_export_*(func-7, 검증 B2): 사진 A(분석함)의 사본 파일을 바꿔 둠 → 모양 단추 [정사각형](202 K, 답은 화면 앞에서 붙잡음) →
       K 가 서버에서 오류로 끝남(source_changed). 'press_first': 붙잡은 202 를 주기 전에 Ctrl+S(분석 요청이 가는 중이라 이어 내보내기로
       걸어 둠) → 202 를 줌. 'error_first': 202 를 주고 화면이 오류 글을 띄운 뒤 Ctrl+S. 그다음 두 갈래 모두 Ctrl+S 를 한 번 더 누름.
       서버 쪽 차례는 두 갈래가 같습니다(분석 202·오류). 단언(파이썬): 첫 누름 뒤에는 두 갈래 모두 내보내기 요청 없이 '다시 분석하지
       못해 내보내지 않았습니다' 글(export-chain), 둘째 누름은 두 갈래 모두 내보내기 요청 하나(서버가 정함: 바뀐 파일이라 내보내기 오류).
       두 갈래의 보이는 끝이 같음. 고치기 전(33f1ef4 까지)에는 error_first 의 첫 누름이 곧바로 내보내기 요청을 보냈습니다.
       [재수정 6차] 예약은 누를 때 나가고 서버가 화면이 모르는 내 작업의 오류로 한 번 막습니다(24.8 의 51·54). 그래서 첫 누름의
       내보내기 요청은 1(작업 오류 export_chain, 결과 폴더 없음), 둘째 누름까지 2 입니다. 보이는 글은 그대로입니다.
       'closed': error_first 와 같되 Ctrl+S 앞에 사용자가 분석 오류 글을 [닫기]로 닫음(사건 seen) → 첫 누름이 곧바로 내보내기 요청을
       보냄(오류를 확인했으므로 막지 않음. 사용자 행동이 다른 길이라 앞 두 갈래와 끝이 달라도 됨). */
async function errorExport(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const restore = breakFile(a.file);
  const exportsNow = async () => { await w.rec.flush(); return w.rec.requests.filter((r) => r.kind === 'export').length; };
  try {
    const post = w.rig.plan('analyze', { holdScreen: true });
    await act.kernel(w, 'rect');
    const pr = await within(post.answered.p, WAIT_MS, '분석 요청의 답');
    out.K = pr.json && pr.json.job_id;
    if (pr.status !== 202 || !out.K) {
      throw new NotMade('분석 요청이 받아들여지지 않았습니다: ' + pr.status);
    }
    out.kEnd = await serverJobEnd(w, out.K, 15000);
    if (out.kEnd !== 'error') {
      throw new NotMade('K 가 오류로 끝나지 않았습니다: ' + out.kEnd);
    }
    if (order === 'press_first') {
      await w.page.keyboard.press('Control+s');
      await sleep(150);
      out.afterPress = await look(w.page);
      post.toScreen.open();
      await within(post.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
      await waitAnalyzeError(w);
    } else {
      post.toScreen.open();
      await within(post.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
      await waitAnalyzeError(w);
      await calm(w);
      if (order === 'closed') {
        // 사용자가 오류 글을 [닫기]로 닫음: 오류를 확인했으므로 첫 누름도 막지 않습니다(사용자 행동의 차례가 다른 길)
        await w.page.click(lib.sel('notice-list') + ' .notice.is-error[data-source="analyze"] .notice-close');
        await calm(w);
        out.closedLook = await look(w.page);
      }
      await w.page.keyboard.press('Control+s');
    }
    if (order === 'closed') {
      out.firstExported = await exportAnswered(w, 8000);
      await calm(w);
    }
    await sleep(300);
    await calm(w);
    out.first = await look(w.page);
    out.exportsFirst = await exportsNow();
    out.firstExport = await exportedOf(w);      // [재수정 6차] 첫 누름의 예약이 어떻게 끝났는지(서버가 막으면 export_chain)
    await w.page.keyboard.press('Control+s');
    out.exported = await exportAnswered(w, 8000);
    await calm(w);
    out.export = await exportedOf(w);
    out.second = await look(w.page);
    out.exportsSecond = await exportsNow();
    out.end = await endOf(w);
  } finally {
    restore();
  }
  return out;
}

STEPS.push({ name: 'error_export_press_first', group: 'refix2', fn: (ctx) => errorExport(ctx, 'press_first') });
STEPS.push({ name: 'error_export_error_first', group: 'refix2', fn: (ctx) => errorExport(ctx, 'error_first') });
STEPS.push({ name: 'error_export_closed', group: 'refix2', fn: (ctx) => errorExport(ctx, 'closed') });

/* R9. second_command_*(func-3, 검증 B3·K4·M4): 앞 요청의 답을 화면 앞에서 붙잡은 채 둘째 명령을 누름('held') / 앞 답을 받고
       조용해진 뒤 누름('normal'). 서버 쪽 차례는 같습니다(첫 요청·둘째 요청이 차례대로 서버에 닿음).
       undo_redo: 사진 A(분석함)에서 모양 단추 [정사각형] → 조용해진 뒤 Ctrl+Z(되돌리기 답을 붙잡음) → Ctrl+Y.
       scale_twice: dpi 300 Enter(축척 답을 붙잡음) → dpi 450 Enter.
       toggle_undo: 모양 단추 [정사각형](분석 답을 붙잡음) → Ctrl+Z.
       단언(파이썬): 두 갈래의 끝(모양 단추·dpi·표의 물체 수·알림)이 같고, 둘째 명령의 요청이 두 갈래 모두 서버에 감.
       고치기 전(func-3 앞)에는 'held' 에서 둘째 명령을 말없이 버렸습니다(되돌린 [원형]·300 dpi·[원형]으로 끝남).
       [재수정 7차, 2026-12-18] 둘째 명령은 줄에 서지 않고 누를 때 나갑니다(24.8 의 60). toggle_undo 의 'held' 는 작업이 서버에서 끝난
       뒤에 Ctrl+Z 를 누릅니다(아래 풀이). */
async function secondCommand(ctx, what, order) {
  const w = ctx.w;
  const out = { what: what, order: order };
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const count = async (re) => { await w.rec.flush(); return w.rec.requests.filter((r) => re.test(r.path)).length; };
  const before = { undo: await count(/\/undo$/), redo: await count(/\/redo$/), scale: await count(/\/scale$/) };
  const press = async (key) => {
    await w.page.focus(sel('object-table'));
    await w.page.keyboard.press(key);
  };
  if (what === 'undo_redo') {
    await act.kernel(w, 'rect');
    await calm(w);
    const hold = order === 'held' ? w.rig.plan('edit', { holdScreen: true }) : null;
    await press('Control+z');
    if (hold) {
      await within(hold.answered.p, WAIT_MS, '되돌리기 요청의 답');
      await press('Control+y');
      await sleep(200);
      out.whileHeld = await look(w.page);
      hold.toScreen.open();
      await within(hold.delivered.p, WAIT_MS, '되돌리기 답을 화면에 줌');
    } else {
      await calm(w);
      await press('Control+y');
    }
  } else if (what === 'scale_twice') {
    const hold = order === 'held' ? w.rig.plan('scale', { holdScreen: true }) : null;
    await act.dpi(w, 300);
    if (hold) {
      await within(hold.answered.p, WAIT_MS, '첫 축척 요청의 답');
      await act.dpi(w, 450);
      await sleep(200);
      out.whileHeld = await look(w.page);
      hold.toScreen.open();
      await within(hold.delivered.p, WAIT_MS, '첫 축척 답을 화면에 줌');
    } else {
      await calm(w);
      await act.dpi(w, 450);
    }
  } else {
    const hold = order === 'held' ? w.rig.plan('analyze', { holdScreen: true }) : null;
    await act.kernel(w, 'rect');
    if (hold) {
      const hr = await within(hold.answered.p, WAIT_MS, '분석 요청의 답');
      // [재수정 7차, 2026-12-18] 되돌리기는 누를 때 나갑니다(24.8 의 60). 분석이 서버에서 도는 동안 닿으면 받지 않으므로(24.8 의 61.
      // 그 갈래는 refix7 의 busy_undo_*) 'normal' 과 같은 서버 쪽 차례(분석 → 작업 끝 → 되돌리기)가 되게 작업이 서버에서 끝난 뒤에
      // 누릅니다. 화면은 분석 답을 받지 못해 그 작업도 끝도 모릅니다
      out.kEnd = hr.json && hr.json.job_id ? await serverJobEnd(w, hr.json.job_id) : null;
      await press('Control+z');
      await sleep(200);
      out.whileHeld = await look(w.page);
      out.sentWhileHeld = (await count(/\/undo$/)) - before.undo;
      hold.toScreen.open();
      await within(hold.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
    } else {
      await calm(w);
      await press('Control+z');
    }
  }
  await sleep(300);
  await calm(w);
  out.sent = { undo: await count(/\/undo$/) - before.undo, redo: await count(/\/redo$/) - before.redo,
               scale: await count(/\/scale$/) - before.scale };
  out.end = await endOf(w);
  return out;
}

for (const what of ['undo_redo', 'scale_twice', 'toggle_undo']) {
  for (const order of ['held', 'normal']) {
    STEPS.push({ name: 'second_command_' + what + '_' + order, group: 'refix2', fn: (ctx) => secondCommand(ctx, what, order) });
  }
}

/* R10. second_command_toggle_undo_switch_*(func-3 뒤따름): 사진 A 에서 모양 단추 [정사각형](분석 답을 화면 앞에서 붙잡음) → Ctrl+Z
       (도는 중이라 규칙이 줄에 둠). 'held': 분석 답을 붙잡은 채 사진 B 로 옮기고 B 를 다 읽은 뒤 답을 줌 / 'normal': 답을 주고 A 의
       작업 끝과 줄에 둔 되돌리기를 받아 조용해진 뒤 B 로 옮김. 서버 쪽 차례는 같습니다(분석 → 작업 끝 → A 의 되돌리기).
       단언(파이썬): 두 갈래 모두 A 에 되돌리기 요청이 한 번 가고 서버의 A 가 [원형]으로 돌아오며, B 를 보고 끝남.
       고치기 전(128880d)에는 'held' 에서 B 로 옮길 때 줄에 둔 되돌리기를 버려 A 가 [정사각형]으로 남았습니다. */
async function secondCommandSwitch(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  const two = await prepTwo(ctx, 'base');
  out.ids = { A: two.a.id, B: two.b.id };
  const undoPath = '/api/images/' + encodeURIComponent(two.a.id) + '/undo';
  const undos = async () => { await w.rec.flush(); return w.rec.requests.filter((r) => r.path === undoPath).length; };
  const before = await undos();
  out.serverBefore = await serverInfo(w, two.a.id);
  const hold = w.rig.plan('analyze', { holdScreen: true });
  await act.kernel(w, 'rect');
  const r = await within(hold.answered.p, WAIT_MS, '분석 요청의 답');
  if (r.status !== 202) {
    throw new NotMade('분석 요청이 202 가 아닙니다: ' + r.status);
  }
  // [재수정 7차, 2026-12-18] 되돌리기는 줄에 서지 않고 누를 때 나갑니다(24.8 의 60). 서버 쪽 차례(분석 → 작업 끝 → A 의 되돌리기)가
  // 되게 작업이 서버에서 끝난 뒤에 누릅니다(도는 동안 누르면 서버가 받지 않음: 24.8 의 61). 화면은 분석 답을 받지 못한 채입니다
  out.kEnd = r.json && r.json.job_id ? await serverJobEnd(w, r.json.job_id) : null;
  await w.page.focus(sel('object-table'));
  await w.page.keyboard.press('Control+z');
  await sleep(200);
  out.whileHeld = await look(w.page);
  out.undoWhileHeld = (await undos()) - before;
  if (order === 'held') {
    await goTo(w, two.b.id, false);
    await w.page.waitForFunction((want) => window.PlantimgApp.getState().currentId === want
      && !window.PlantimgApp.getState().loading && ['ready', 'analyzed', 'stale'].indexOf(document.body.dataset.status) >= 0, two.b.id,
    { timeout: WAIT_MS });
    out.undoBeforeDeliver = (await undos()) - before;
    hold.toScreen.open();
    await within(hold.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
  } else {
    hold.toScreen.open();
    await within(hold.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
    await calm(w);
    await goTo(w, two.b.id);
  }
  await calm(w);
  // 서버에서 A 의 되돌리기가 끝날 때까지(되돌리기가 다시 분석을 부르면 그 작업까지) 기다립니다
  const t0 = Date.now();
  let srv = await serverInfo(w, two.a.id);
  while (srv.pending && Date.now() - t0 < WAIT_MS) {
    await sleep(100);
    srv = await serverInfo(w, two.a.id);
  }
  await calm(w);
  out.undoSent = (await undos()) - before;
  out.serverA = await serverInfo(w, two.a.id);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'second_command_toggle_undo_switch_' + order, group: 'refix2', fn: (ctx) => secondCommandSwitch(ctx, order) });
}

// ---------------------------------------------------------------------------
// 재수정 2차(2026-12-11): 재검증이 찾은 순서 R1-01·R1-02·R1-03·R1-04·R1-06(group 'refix3', tests/integration/test_app_sync_e2e_refix3.py).
// 걸음마다 두 갈래(답을 붙잡은 차례 / 보통 차례)를 돌리고, 파이썬 쪽에서 두 갈래의 끝이 같고 기대한 값인지 봅니다. 서버 쪽 차례(요청이
// 서버에 닿는 차례와 작업이 끝나는 때)는 두 갈래가 같고, 답이 화면에 닿는 때만 다릅니다.
// ---------------------------------------------------------------------------

/** 잠깐 알림(#toast-box)에 나타난 글을 차례대로 적습니다(DOM 만 봄). */
async function installToastLog(page) {
  await page.evaluate(() => {
    const box = document.getElementById('toast-box');
    const log = window.__syncE2eToasts = [];
    const scan = () => {
      const text = box.hidden ? '' : box.textContent.replace(/\s+/g, ' ').trim();
      if (text && log[log.length - 1] !== text) {
        log.push(text);
      }
      if (!text && log.length && log[log.length - 1] !== '') {
        log.push('');
      }
    };
    new MutationObserver(scan).observe(box, { childList: true, subtree: true, attributes: true, characterData: true });
  });
}

async function toastsOf(page) {
  return page.evaluate(() => (window.__syncE2eToasts || []).filter((t) => t));
}

/** 마지막 내보내기 작업의 결과 폴더에서 분석조건.json 을 읽어 사진마다 내보낸 모양 단추(thin_kernel)를 돌려줍니다. */
async function exportedKernels(w) {
  await w.rec.flush();
  const exp = w.rec.answers.filter((r) => r.kind === 'export').pop();
  if (!exp || !exp.job) {
    return null;
  }
  await serverJobEnd(w, exp.job, 20000);
  const job = await (await w.page.request.get(new URL('/api/jobs/' + encodeURIComponent(exp.job), w.url).toString())).json();
  const folder = (job.result || {}).folder;
  if (job.status !== 'done' || !folder) {
    return { status: job.status, kernels: null };
  }
  const cond = JSON.parse(fs.readFileSync(path.join(folder, '분석조건.json'), 'utf8'));
  const kernels = {};
  for (const im of cond.images || []) {
    kernels[im.name] = (im.settings || {}).thin_kernel;
  }
  return { status: job.status, kernels: kernels };
}

/** 화면이 가라앉을 때까지 기다리되 초점은 그대로 둡니다(calm 은 초점을 거둠). 숫자 칸의 0.5초 기다림도 지나게 합니다. */
async function quiet(w) {
  await lib.settle(w.page, w.watch, WAIT_MS);
  await sleep(700);
  await lib.settle(w.page, w.watch, WAIT_MS);
  await sleep(150);
  await lib.settle(w.page, w.watch, WAIT_MS);
}

/** 서버에서 그 사진의 기다리는 작업이 없어질 때까지 */
async function serverIdle(w, id) {
  const t0 = Date.now();
  let srv = await serverInfo(w, id);
  while (srv.http === 200 && srv.pending && Date.now() - t0 < WAIT_MS) {
    await sleep(80);
    srv = await serverInfo(w, id);
  }
  return srv;
}

const infoPath = (id) => '/api/images/' + encodeURIComponent(id);

/* S1. remove_current_404_*(R1-01): 사진 B·A(분석함, A 를 봄). A 의 사진 정보 물음 하나를 서버 앞에서 붙잡은 채 목록에서 A 를
       뺌(서버가 뺌) → 붙잡은 물음을 서버에 보냄(404).
       'first': 빼기의 답을 화면 앞에서 붙잡고 404 를 먼저 화면에 준 뒤 빼기의 답을 줌 / 'normal': 빼기의 답을 먼저 주고 404 를 줌.
       단언(파이썬): 두 갈래 모두 B 를 보고 끝나고, '보던 사진이 목록에서 빠졌습니다' 알림이 없고 '뺐습니다' 알림이 있음.
       고치기 전(c0c98e1)에는 'first' 에서 404 가 화면을 비우고 '빠졌습니다' 알림을 띄워, 빼기의 답이 와도 B 로 옮기지 않았습니다.
       재수정 3차(2026-12-12, 사진마다 한 줄): 처음 꼴(모양 단추의 작업이 끝난 뒤 뒤따르는 사진 정보 물음을 붙잡음)에서는 빼기가 그 사진
       상태를 기다렸다 나가므로 404 가 빼기 답과 엇갈리지 않습니다. 줄을 막지 않는 물음(목록 답에서 판이 오른 것을 보고 다시 묻는 5초
       물음)으로 같은 엇갈림을 만듭니다: 다른 창이 A 의 물체 4 를 뺌(작업 없음, 판만 오름) → 화면이 5초 물음으로 A 를 다시 물음(서버 앞에서
       붙잡음) → 목록에서 A 를 뺌. */
async function removeCurrent404(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  w.watch.allow(404, 'GET', /^\/api\/images\/[^/]+$/);
  const two = await prepTwo(ctx, 'base');
  out.ids = { A: two.a.id, B: two.b.id };
  await installToastLog(w.page);
  const held = w.rig.plan('info', { holdServer: true, when: (r) => pathOf(r) === infoPath(two.a.id) });
  const other = await outside(w, 'POST', '/edit', { action: 'exclude', labels: [4] }, two.a.id);
  out.otherStatus = other.status;
  if (other.status !== 200) {
    throw new Error('다른 창의 빼기가 받아들여지지 않았습니다: ' + JSON.stringify(other.json));
  }
  await within(held.arrived.p, 9000, 'A 의 사진 정보 물음이 오지 않았습니다', true);
  const rm = w.rig.plan('remove', { holdScreen: order === 'first' });
  await act.remove(w, two.a.id);
  const rr = await within(rm.answered.p, WAIT_MS, '빼기 요청의 답');
  out.removeStatus = rr.status;
  if (order === 'first') {
    held.toServer.open();
    const got = await within(held.delivered.p.then(() => held.answered.value), WAIT_MS, '붙잡은 물음의 답');
    out.infoStatus = got.status;
    await sleep(250);
    out.beforeRemoveAnswer = await look(w.page);
    rm.toScreen.open();
    await within(rm.delivered.p, WAIT_MS, '빼기 답을 화면에 줌');
  } else {
    await within(rm.delivered.p, WAIT_MS, '빼기 답을 화면에 줌');
    await sleep(250);
    held.toServer.open();
    const got = await within(held.delivered.p.then(() => held.answered.value), WAIT_MS, '붙잡은 물음의 답');
    out.infoStatus = got.status;
  }
  await calm(w);
  out.toasts = await toastsOf(w.page);
  out.end = await endOf(w);
  out.serverA = await serverInfo(w, two.a.id);
  return out;
}

for (const order of ['first', 'normal']) {
  STEPS.push({ name: 'remove_current_404_' + order, group: 'refix3', fn: (ctx) => removeCurrent404(ctx, order) });
}

/* S2. undo_queued_export_*(R1-02): 사진 B·A(분석함, A 를 봄). A 에서 모양 단추 [정사각형](202) → 그 작업이 서버에서 끝남 → Ctrl+Z.
       'held': 분석 답과 되돌리기 답을 화면 앞에서 붙잡은 채 B 로 옮겨 Ctrl+S, 그다음 두 답을 줌 / 'normal': 답을 다 받고 조용해진 뒤
       B 로 옮겨 Ctrl+S. 서버 쪽 차례는 같습니다(분석 → 작업 끝 → 되돌리기 → 내보내기).
       단언(파이썬): 두 갈래 모두 내보내기가 한 번이고, 내보낸 A 의 모양 단추가 처음 값(되돌린 값)이며 서버의 A 와 같음.
       고치기 전(c0c98e1)에는 'held' 의 Ctrl+S 가 A 의 줄을 기다리지 않고 곧바로 내보내 A 를 [정사각형]으로 내보냈습니다.
       [재수정 6차] 예약은 누를 때 나갑니다(24.8 의 51).
       [재수정 7차, 2026-12-18] 줄을 없애 되돌리기는 누를 때 나갑니다(24.8 의 60). 재수정 3~6차에는 분석이 도는 동안 누른 되돌리기가
       줄에 섰는데, 이제 도는 동안 누르면 서버가 받지 않으므로(24.8 의 61. 그 갈래는 refix7 의 busy_undo_*) 두 갈래 모두 작업이
       서버에서 끝난 뒤에 누릅니다. 'held' 는 화면이 분석 답도 되돌리기 답도 모르는 채 누른 Ctrl+S 가 되돌린 A 를 내보내는지 봅니다
       (서버가 창의 보낸 차례로 되돌리기 뒤에 예약을 받음). */
async function undoQueuedExport(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  const two = await prepTwo(ctx, 'base');
  out.ids = { A: two.a.id, B: two.b.id };
  out.names = { A: path.basename(two.a.file), B: path.basename(two.b.file) };
  out.kernelBefore = (await look(w.page)).kernel;
  await installToastLog(w.page);
  const undoPath = infoPath(two.a.id) + '/undo';
  const undos = async () => { await w.rec.flush(); return w.rec.requests.filter((q) => q.path === undoPath).length; };
  const before = await undos();
  const held = order === 'held';
  const hold = w.rig.plan('analyze', { holdScreen: held });
  await act.kernel(w, 'rect');
  const r = await within(hold.answered.p, WAIT_MS, '분석 요청의 답');
  if (r.status !== 202 || !r.json || !r.json.job_id) {
    throw new NotMade('분석 요청이 202 가 아닙니다: ' + r.status);
  }
  out.kEnd = await serverJobEnd(w, r.json.job_id);
  if (!held) {
    await calm(w);
  }
  const un = w.rig.plan('edit', { holdScreen: held });
  await w.page.focus(sel('object-table'));
  await w.page.keyboard.press('Control+z');
  const ur = await within(un.answered.p, WAIT_MS, '되돌리기 요청의 답');
  out.undoStatus = ur.status;
  out.undoAtPress = (await undos()) - before;
  if (held) {
    out.undoBeforeAnalyzeAnswer = !hold.delivered.fired;       // 분석 답을 화면에 주기 전에 되돌리기가 나가 답까지 받음
    await goTo(w, two.b.id, false);
    await w.page.waitForFunction((want) => window.PlantimgApp.getState().currentId === want
      && !window.PlantimgApp.getState().loading && ['ready', 'analyzed', 'stale'].indexOf(document.body.dataset.status) >= 0, two.b.id,
    { timeout: WAIT_MS });
    await w.page.keyboard.press('Control+s');
    out.exportedAtPress = await exportAnswered(w, 800);
    await w.rec.flush();
    const pressed = w.rec.answers.filter((q) => q.kind === 'export').pop();
    out.waitingAtPress = pressed ? (pressed.waiting || null) : null;
    out.afterPress = await look(w.page);
    out.toastsAtPress = await toastsOf(w.page);
    out.answersHeldAtPress = !hold.delivered.fired && !un.delivered.fired;
    hold.toScreen.open();
    await within(hold.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
    un.toScreen.open();
    await within(un.delivered.p, WAIT_MS, '되돌리기 답을 화면에 줌');
  } else {
    await calm(w);
    await serverIdle(w, two.a.id);
    await calm(w);
    await goTo(w, two.b.id);
    await w.page.keyboard.press('Control+s');
  }
  out.exported = await exportAnswered(w, 15000);
  await calm(w);
  out.undoSent = (await undos()) - before;
  out.exports = w.rec.requests.filter((q) => q.kind === 'export').length;
  out.export = await exportedKernels(w);
  out.serverA = await serverIdle(w, two.a.id);
  out.toasts = await toastsOf(w.page).catch(() => null);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'undo_queued_export_' + order, group: 'refix3', fn: (ctx) => undoQueuedExport(ctx, order) });
}

/* S3. scale_twice_late_result_*(R1-03): 큰 사진 A(분석함). dpi 칸에 초점을 둔 채 300 Enter → 450 Enter.
       'held': 300 의 답을 화면 앞에서 붙잡아, 450 이 받아들여지고 그 작업이 끝나 450 의 결과가 그려진 뒤에 300 의 답을 줌(늦은 300) /
       'normal': 붙잡지 않음. 칸의 값은 초점을 둔 채 읽습니다(calm 은 초점을 거두므로 쓰지 않음).
       단언(파이썬): 두 갈래 모두 초점이 칸에 있고 칸이 '450', 서버도 450 dpi, 축척 오류 글 없음.
       고치기 전(c0c98e1)에는 'held' 에서 늦은 300 그리기가 '방금 받아들여짐' 표시(참·거짓)를 써 버려 칸이 '300' 에 남았습니다.
       [재수정 7차, 2026-12-18] 재수정 3~6차에는 450 이 300 의 답과 작업 끝을 기다려 줄에 섰고, 그래서 '300 의 작업이 끝난 뒤의 결과
       받기를 450 이 받아들여진 뒤에 줌'으로 늦은 300 을 만들었습니다. 줄을 없애 450 은 누를 때 나가므로(24.8 의 60) 300 의 작업은
       서버에서 450 의 작업에 밀리고(또는 이미 끝남: 서버 쪽 시간) 300 의 결과 받기는 생기지 않습니다. 늦게 닿는 300 은 이제 그 답
       자체이므로 그것을 450 의 결과가 그려진 뒤에 줍니다(같은 뜻: 받아들여진 450 뒤에 300 의 것이 늦게 닿아도 칸이 450). */
async function scaleTwiceLateResult(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  const a = await prep(ctx, 'big', 'A');
  out.id = a.id;
  const held = order === 'held';
  const s1 = w.rig.plan('scale', { holdScreen: held });
  await act.dpi(w, 300);
  const r1 = await within(s1.answered.p, WAIT_MS, '첫 축척 요청의 답');
  if (r1.status !== 200 || !r1.json || !r1.json.job_id) {
    throw new NotMade('첫 축척 요청이 작업 있는 200 이 아닙니다: ' + r1.status);
  }
  const j1 = r1.json.job_id;
  const s2 = w.rig.plan('scale', {});
  await act.dpi(w, 450);
  const r2 = await within(s2.answered.p, WAIT_MS, '둘째 축척 요청의 답');
  out.secondAtPress = held ? !s1.delivered.fired : null;        // 300 의 답을 화면에 주기 전에 450 이 나가 답까지 받음
  out.secondStatus = r2.status;
  if (r2.status !== 200 || !r2.json || !r2.json.job_id) {
    throw new NotMade('둘째 축척 요청이 작업 있는 200 이 아닙니다: ' + r2.status);
  }
  out.j1End = await serverJobEnd(w, j1, 20000);
  out.j2End = await serverJobEnd(w, r2.json.job_id, 20000);
  if (held) {
    // 450 의 작업이 끝나 화면이 그 결과를 받을 때까지 기다린 뒤 300 의 답을 줍니다(300 의 답을 기다리는 동안 화면은 '처리 중'일 수 있음)
    const t2 = s2.answered.value.t !== undefined ? s2.answered.value.t : 0;
    await within((async () => {
      for (;;) {
        await w.rec.flush();
        if (w.rec.answers.some((x) => x.kind === 'result' && x.path === infoPath(a.id) + '/result' && x.t >= t2 && x.status === 200
            && w.rec.answers.some((y) => y.kind === 'scale' && y.t <= x.t))) {
          return;
        }
        await sleep(100);
      }
    })(), 15000, '450 의 결과를 화면이 받지 않았습니다', true);
    await sleep(300);
    out.lookBeforeLate = await look(w.page);
    out.secondDrawnBeforeLate = !s1.delivered.fired;
    out.fieldBeforeLate = await w.page.$eval(sel('dpi-input'), (n) => n.value);
    s1.toScreen.open();
    await within(s1.delivered.p, WAIT_MS, '300 의 답을 화면에 줌');
    await sleep(400);
    out.fieldAfterLate = await w.page.$eval(sel('dpi-input'), (n) => n.value);
    out.chipAfterLate = (await look(w.page)).chip;
  }
  await quiet(w);
  await serverIdle(w, a.id);
  await quiet(w);
  out.focused = await w.page.evaluate(() => document.activeElement && document.activeElement.id);
  out.field = await w.page.$eval(sel('dpi-input'), (n) => n.value);
  out.server = await serverInfo(w, a.id);
  out.scaleError = (await look(w.page)).scaleError;
  await calm(w);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'scale_twice_late_result_' + order, group: 'refix3', fn: (ctx) => scaleTwiceLateResult(ctx, order) });
}

/* S4. scale_twice_info_held_*(R1-04): 사진 A(분석함). dpi 300 Enter(200, 작업 있음) → 서버에서 그 작업이 끝남 → dpi 450 Enter.
       'held': 300 의 뒤따르는 사진 정보 물음을 화면 앞에서 붙잡고 작업 묻기도 붙잡아, 화면이 작업 끝을 모른 채 450 을 보냄(옛 판 번호라 409,
       규칙이 한 번 다시 보냄) / 'normal': 붙잡지 않고 화면이 끝을 받아 조용해진 뒤 450 을 보냄. 서버 쪽 차례(300 → 작업 끝 → 450)는 같습니다.
       단언(파이썬): 두 갈래 모두 서버가 450 dpi 이고 축척 오류 글이 없으며 화면의 dpi 칸이 450.
       고치기 전(c0c98e1)에는 'held' 에서 409 를 그대로 축척 오류로 띄우고 서버는 300 dpi 로 남았습니다.
       재수정 3차(2026-12-12, 사진마다 한 줄): 450 은 앞 축척의 답·뒤따르는 사진 상태·작업 끝(판이 오른 사진 상태)을 모두 받은 뒤에
       나갑니다. 그래서 'held' 는 이제 300 뒤의 사진 정보(작업이 기다리는 중)는 받게 두고 작업 묻기만 붙잡아, 화면이 서버의 작업 끝을
       모르는 동안 450 을 누릅니다(replay.js 의 R R1-04 와 같은 차례). 끝은 두 갈래가 같습니다.
       [재수정 7차, 2026-12-18] 줄을 없애 450 은 화면이 작업 끝을 모르는 동안에도 누를 때 나갑니다(sentWhileHeld 1. 재수정 3~6차에는 0).
       실은 판 번호가 옛것이어도 서버는 아는 창의 축척 요청을 '남이 바꿨는가'로만 보므로(24.8 의 48) 한 번에 200 이고 다시 보냄이
       없습니다. */
async function scaleTwiceInfoHeld(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  w.watch.allow(409, 'PUT', /\/scale$/);
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const s1 = w.rig.plan('scale', {});
  const held = order === 'held';
  if (held) {
    w.rig.jobHold = () => true;
  }
  await act.dpi(w, 300);
  const r1 = await within(s1.answered.p, WAIT_MS, '첫 축척 요청의 답');
  if (r1.status !== 200 || !r1.json || !r1.json.job_id) {
    throw new NotMade('첫 축척 요청이 작업 있는 200 이 아닙니다: ' + r1.status);
  }
  await within(s1.delivered.p, WAIT_MS, '첫 축척 답을 화면에 줌');
  if (held) {
    const seen = await waitInfoAnswer(w, (x) => x.path === infoPath(a.id) && x.pending === r1.json.job_id, WAIT_MS,
      '300 뒤의 사진 정보에 작업이 기다리는 중으로 오지 않았습니다', true);
    out.seenPending = seen.pending;
  }
  out.j1End = await serverJobEnd(w, r1.json.job_id);
  if (!held) {
    await calm(w);
  }
  const s2 = w.rig.plan('scale', {});
  const s3 = w.rig.plan('scale', {});
  await act.dpi(w, 450);
  if (held) {
    await sleep(400);
    out.sentWhileHeld = s2.arrived.fired ? 1 : 0;
    w.rig.releaseJobs();
  }
  const r2 = await within(s2.answered.p, WAIT_MS, '둘째 축척 요청의 답');
  out.secondStatus = r2.status;
  out.secondCode = r2.json && r2.json.error ? r2.json.error.code : null;
  await calm(w);
  out.resent = s3.arrived.fired;
  out.resentStatus = s3.answered.fired ? s3.answered.value.status : null;
  out.server = await serverIdle(w, a.id);
  await calm(w);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'scale_twice_info_held_' + order, group: 'refix3', fn: (ctx) => scaleTwiceInfoHeld(ctx, order) });
}

/* S5. delete_twice_*(R1-06): 사진 A(분석함). 표의 물체 2 를 누르고 Delete(빼기) → 물체 4 를 누르고 Delete.
       'held': 첫 빼기의 답을 화면 앞에서 붙잡은 채 둘째 Delete 를 누른 뒤 답을 줌 / 'normal': 첫 답을 받고 조용해진 뒤 둘째를 누름.
       단언(파이썬): 두 갈래 모두 빼기 요청이 서버에 둘 가고(판 충돌 없음) 표에 빠진 물체가 둘, 오류 글이 없음.
       고치기 전(c0c98e1)에는 'held' 의 둘째 Delete 를 말없이 버려 빠진 물체가 하나였습니다. */
async function deleteTwice(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const editPath = infoPath(a.id) + '/edit';
  const edits = async () => { await w.rec.flush(); return w.rec.requests.filter((q) => q.path === editPath).length; };
  const before = await edits();
  const row = (label) => '[id="object-table-body"] tr[data-label="' + label + '"]';
  const excluded = () => w.page.evaluate(() => Array.from(document.querySelectorAll('[id="object-table-body"] tr.is-excluded'))
    .map((n) => Number(n.dataset.label)).sort((x, y) => x - y));
  const e1 = w.rig.plan('edit', { holdScreen: order === 'held' });
  await w.page.click(row(2));
  await w.page.keyboard.press('Delete');
  const r1 = await within(e1.answered.p, WAIT_MS, '첫 빼기 요청의 답');
  out.firstStatus = r1.status;
  if (order === 'held') {
    await w.page.click(row(4));
    await w.page.keyboard.press('Delete');
    await sleep(250);
    out.sentWhileHeld = (await edits()) - before;
    e1.toScreen.open();
    await within(e1.delivered.p, WAIT_MS, '첫 빼기 답을 화면에 줌');
  } else {
    await within(e1.delivered.p, WAIT_MS, '첫 빼기 답을 화면에 줌');
    await calm(w);
    await w.page.click(row(4));
    await w.page.keyboard.press('Delete');
  }
  await sleep(300);
  await calm(w);
  out.sent = (await edits()) - before;
  out.excluded = await excluded();
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'delete_twice_' + order, group: 'refix3', fn: (ctx) => deleteTwice(ctx, order) });
}

// ---------------------------------------------------------------------------
// 재수정 3차(2026-12-12): R2-01~R2-07 의 걸음(group 'refix4', tests/integration/test_app_sync_e2e_refix4.py).
// 지적마다 두 갈래: 'held'(앞 요청의 답을 화면 앞에서 붙잡은 채 다음 동작을 누름) / 'normal'(앞 답을 받고 조용해진 뒤 누름).
// 서버 쪽 차례는 두 갈래가 같고 답이 화면에 닿는 때만 다르므로, 조용해진 뒤 보이는 것이 같아야 합니다(사용자 결정 2026-12-11).
// 걸음마다 고치기 전 판(163a0ad)에서 실패하는 것을 먼저 보았습니다(docs/PHASE4_PLAN.md 24.14).
// ---------------------------------------------------------------------------

const rowSel = (label) => '[id="object-table-body"] tr[data-label="' + label + '"]';

/** 표에서 뺀 물체 번호(보이는 행 가운데 is-excluded) */
async function excludedLabels(w) {
  return w.page.evaluate(() => Array.from(document.querySelectorAll('[id="object-table-body"] tr.is-excluded'))
    .map((n) => Number(n.dataset.label)).sort((x, y) => x - y));
}

/** 그 경로로 나간 요청 수 */
async function sentTo(w, p) {
  await w.rec.flush();
  return w.rec.requests.filter((q) => q.path === p).length;
}

/** 서버가 아는 되돌리기 기록(can_undo·can_redo) */
async function historyOf(w, id) {
  const res = await w.page.request.get(new URL(infoPath(id), w.url).toString());
  const j = await res.json();
  return j.history || null;
}

/* T1. delete_then_dpi_*(R2-01): 사진 A(분석함). 물체 2 를 누르고 Delete → dpi 300 Enter.
       'held': 빼기의 답을 화면 앞에서 붙잡은 채 dpi 를 침(축척은 그 사진의 줄에 섬) → 답을 줌 / 'normal': 빼기의 답과 사진 상태를 받아
       조용해진 뒤 dpi 를 침. 단언(파이썬): 두 갈래 모두 축척 요청이 한 번(200)이고 409 가 없으며, 서버가 300 dpi, dpi 칸 300, 빠진 물체 같음.
       고치기 전(163a0ad)에는 'held' 의 축척이 옛 판 번호로 바로 나가 409 로 버려지고 서버는 축척이 바뀌지 않았습니다.
       [재수정 7차, 2026-12-18] 줄을 없애 'held' 의 축척은 다시 누를 때 나갑니다(scaleWhileHeld 1. 재수정 3~6차에는 줄에 서서 0).
       옛 판 번호를 실어도 서버는 아는 창의 축척 요청을 '남이 바꿨는가'로만 보므로(24.8 의 48) 409 가 아니라 200 입니다. */
async function deleteThenDpi(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const scalePath = infoPath(a.id) + '/scale';
  const e1 = w.rig.plan('edit', { holdScreen: order === 'held' });
  await w.page.click(rowSel(2));
  await w.page.keyboard.press('Delete');
  const r1 = await within(e1.answered.p, WAIT_MS, '빼기 요청의 답');
  out.editStatus = r1.status;
  if (order === 'held') {
    await act.dpi(w, 300);
    await sleep(300);
    out.scaleWhileHeld = await sentTo(w, scalePath);
    e1.toScreen.open();
    await within(e1.delivered.p, WAIT_MS, '빼기 답을 화면에 줌');
  } else {
    await within(e1.delivered.p, WAIT_MS, '빼기 답을 화면에 줌');
    await calm(w);
    await act.dpi(w, 300);
  }
  await quiet(w);
  await serverIdle(w, a.id);
  await calm(w);
  await w.rec.flush();
  out.scaleSent = await sentTo(w, scalePath);
  out.scaleStatuses = w.rec.answers.filter((r) => r.kind === 'scale').map((r) => r.status);
  out.server = await serverInfo(w, a.id);
  out.excluded = await excludedLabels(w);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'delete_then_dpi_' + order, group: 'refix4', fn: (ctx) => deleteThenDpi(ctx, order) });
}

/* T2. ctrl_s_then_remove_*(R2-02): 사진 B·A(분석함, A 를 봄). A 에서 모양 단추 [정사각형](202) → Ctrl+S(분석을 기다림) → 목록에서
       A 를 뺌. 'held': 분석 답을 화면 앞에서 붙잡은 채 Ctrl+S·빼기를 누른 뒤 답을 줌 / 'normal': 분석 답은 받되 작업 묻기를 붙잡아
       화면이 끝을 모르는 채 누른 뒤 풂. 서버 쪽 차례(분석 → 끝 → 내보내기)는 같습니다.
       [재수정 5차] 이어 내보내기를 기다리는 동안은 내보내기 잠금이라 빼기를 받지 않고 '내보낼 내용을 정하는 중이라 받지 않았습니다…'를
       알립니다(재수정 3·4차에는 내보내기 뒤로 미루고 '빼는 중'. PLAN 24.8 의 46). 내보낸 뒤 사용자가 다시 빼면 빠집니다.
       [재수정 6차 R5-01·R4-03] 잠금을 없앰: 누른 뒤의 빼기는 받아 A 의 줄(분석의 끝·cap 뒤)에 섰다가 나가 끝에 A 가 빠집니다(다시 빼지
       않음). 내보낸 사진은 누른 때 정한 A·B.
       단언(파이썬): 두 갈래 모두 내보내기가 한 번이고 내보낸 사진이 A·B 둘, 잠금 동안의 빼기는 나가지 않고 알림, 다시 뺀 뒤 A 가 빠지고
       B 를 봄. 고치기 전(163a0ad)에는 빼기가 바로 나가(분석이 끝난 뒤) 내보낸 사진이 차례에 따라 B 하나이거나 내보내기가 사라졌습니다. */
async function ctrlSThenRemove(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  // [재수정 6차] 누른 뒤의 빼기는 분석의 끝을 기다렸다 곧바로 나가므로, 그 끝에 화면이 받는 결과·윤곽 물음보다 먼저 서버에 닿을 수
  // 있습니다(그 404 not_found_image 는 app.js loadResult 가 '빠짐'으로 처리: 오류 글 없음, 끝 단언이 봄). 그 두 물음의 404 만 받아 둡니다
  w.watch.allow(404, 'GET', /\/(result|outlines)$/);
  const two = await prepTwo(ctx, 'base');
  out.ids = { A: two.a.id, B: two.b.id };
  out.names = { A: path.basename(two.a.file), B: path.basename(two.b.file) };
  await installToastLog(w.page);
  const removePath = infoPath(two.a.id) + '/remove';
  const held = order === 'held';
  const an = w.rig.plan('analyze', { holdScreen: held });
  if (!held) {
    w.rig.jobHold = () => true;
  }
  await act.kernel(w, 'rect');
  const r = await within(an.answered.p, WAIT_MS, '분석 요청의 답');
  if (r.status !== 202 || !r.json || !r.json.job_id) {
    throw new NotMade('분석 요청이 202 가 아닙니다: ' + r.status);
  }
  if (!held) {
    await within(an.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
    await waitHeld(w, r.json.job_id);
  }
  // [재수정 7차, 2026-12-18] 빼기는 누를 때 나갑니다(24.8 의 60). 분석이 서버에서 도는 동안 닿으면 받지 않으므로(24.8 의 61. 그 갈래는
  // refix7 의 busy_remove_*) 두 갈래 모두 작업이 서버에서 끝난 뒤에 누릅니다. 화면은 그 끝을 모릅니다('held' 는 분석 답도 받지 못했고
  // 'normal' 은 작업 묻기가 붙잡혀 있음). 서버 쪽 차례: 분석 → 끝 → 내보내기 예약 → 빼기
  out.kEnd = await serverJobEnd(w, r.json.job_id);
  await w.page.keyboard.press('Control+s');
  await sleep(200);
  await act.remove(w, two.a.id);
  await sleep(300);
  out.removeWhileWaiting = await sentTo(w, removePath);
  out.exportedWhileWaiting = await exportAnswered(w, 200);
  out.noteWhileWaiting = await w.page.evaluate((id) => {
    const n = document.querySelector('.file-item[data-image-id="' + id + '"] .file-note');
    return n ? n.textContent.trim() : '';
  }, two.a.id);
  out.unknownAtPress = held ? !an.delivered.fired : w.rig.held(r.json.job_id).length > 0;
  if (held) {
    an.toScreen.open();
    await within(an.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
  } else {
    w.rig.releaseJobs();
  }
  out.exported = await exportAnswered(w, 15000);
  await calm(w);
  // [재수정 6차 R5-01·R4-03] 누른 뒤의 빼기는 받습니다(다시 빼지 않음). [재수정 7차] 줄 없이 누를 때 나가 서버가 예약 뒤에 받습니다
  await w.page.waitForFunction((id) => !document.querySelector('.file-item[data-image-id="' + id + '"]'), two.a.id,
    { timeout: WAIT_MS });
  await calm(w);
  await serverIdle(w, two.b.id);
  await calm(w);
  out.exports = w.rec.requests.filter((q) => q.kind === 'export').length;
  out.removeSent = await sentTo(w, removePath);
  out.export = await exportedOf(w);
  out.serverA = await serverInfo(w, two.a.id);
  out.toasts = await toastsOf(w.page).catch(() => null);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'ctrl_s_then_remove_' + order, group: 'refix4', fn: (ctx) => ctrlSThenRemove(ctx, order) });
}

/* T3. late_edit_then_undo_*(R2-03, 지적의 최소 재현 R2s): 사진 A(분석함). 물체 2 를 누르고 Delete → 모양 단추 [정사각형](다시 분석)
       → 그 작업이 서버에서 끝나고 화면이 판이 오른 사진 상태를 받음 → Ctrl+Z. 'held': 빼기 답을 화면 앞에서 붙잡은 채 모양 단추를 눌러
       (분석 요청은 옛 판이라 409 뒤 한 번 다시 감), 더 새 판을 받아들인 뒤에 그 (옛 판의) 빼기 답을 줌 / 'normal': 빼기 답을 받고
       조용해진 뒤 모양 단추. 단언(파이썬): 두 갈래 모두 Ctrl+Z 가 한 번 나가 200(409 없음)이고 서버 판(+3)·빠진 물체·오류 글 없음이 같음.
       고치기 전(163a0ad)에는 늦게 온 빼기 답이 규칙이 든 사진 상태의 판 번호를 낮춰(화면과 같은 물건) Ctrl+Z 가 409 로 거절됐습니다.
       (다른 창의 편집과 5초 물음으로 만들려던 첫 꼴은 이 창의 요청이 가는 동안 5초 물음이 그 사진을 다시 묻지 않아 만들 수 없었습니다.)
       [재수정 4차 (나), 2026-12-12] 분석 요청도 그 사진의 줄 뒤에 서므로(PHASE4_PLAN 24.8 의 40) 'held' 의 모양 단추 분석은 빼기 답을
       화면에 주기 전에는 나가지 않습니다(analyzeSentWhileHeld: 누른 뒤 0.4초 동안 나간 분석 요청 수). 그래서 '더 새 판을 받아들인 뒤에
       옛 판의 빼기 답이 닿는' 차례는 이제 생기지 않고, 'held' 는 0.4초 뒤 빼기 답을 주고 그 뒤 분석(409 없이 한 번)을 기다립니다.
       끝(Ctrl+Z 200 한 번·판 +3·빠진 물체·오류 글 없음·두 갈래 같음)의 기대값은 그대로입니다. */
async function lateEditThenUndo(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  w.watch.allow(409, 'POST', /\/analyze$/);
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const undoPath = infoPath(a.id) + '/undo';
  const v0 = (await serverInfo(w, a.id)).version;
  const e1 = w.rig.plan('edit', { holdScreen: order === 'held' });
  await w.page.click(rowSel(2));
  await w.page.keyboard.press('Delete');
  const r1 = await within(e1.answered.p, WAIT_MS, '빼기 요청의 답');
  out.editStatus = r1.status;
  if (order === 'normal') {
    await within(e1.delivered.p, WAIT_MS, '빼기 답을 화면에 줌');
    await calm(w);
  }
  const analyzeBefore = await sentTo(w, infoPath(a.id) + '/analyze');    // 연 뒤의 첫 분석(prep)은 빼고 셈
  await act.kernel(w, 'rect');
  if (order === 'held') {
    // [재수정 4차 (나)] 재수정 4~6차에는 분석 요청이 빼기 답과 그 뒤 사진 상태를 받은 뒤에 나갔습니다(그때는 0 을 보았음).
    // [재수정 7차, 2026-12-18] 줄을 없애 분석 요청은 누를 때 나갑니다(24.8 의 60). 그래서 처음(163a0ad 를 고칠 때)의 차례를 다시
    // 만듭니다: 빼기 답을 붙잡은 채 다시 분석해 화면이 더 새 판을 받아들인 뒤에 옛 판의 빼기 답을 줌
    await sleep(400);
    out.analyzeSentWhileHeld = (await sentTo(w, infoPath(a.id) + '/analyze')) - analyzeBefore;
  }
  const target = v0 + 2;
  await within((async () => {
    for (;;) {
      const info = await serverInfo(w, a.id);
      if (info.version >= target && !info.pending) {
        return info;
      }
      await sleep(100);
    }
  })(), 15000, '다시 분석이 서버에서 끝나지 않았습니다', true);
  await waitInfoAnswer(w, (x) => x.path === infoPath(a.id) && x.version >= target, 9000, '화면이 다시 분석 뒤의 판을 받지 못했습니다', true);
  if (order === 'held') {
    await sleep(200);
    out.editHeldUntilNewer = !e1.delivered.fired;
    e1.toScreen.open();
    await within(e1.delivered.p, WAIT_MS, '빼기 답을 화면에 줌');
  }
  await quiet(w);
  await w.page.focus(sel('object-table'));
  await w.page.keyboard.press('Control+z');
  await sleep(300);
  await quiet(w);
  await serverIdle(w, a.id);
  await calm(w);
  await w.rec.flush();
  out.undoSent = await sentTo(w, undoPath);
  out.undoStatuses = w.rec.answers.filter((x) => x.path === undoPath).map((x) => x.status);
  out.analyzeStatuses = w.rec.answers.filter((x) => x.path === infoPath(a.id) + '/analyze').map((x) => x.status);
  out.server = await serverInfo(w, a.id);
  out.v0 = v0;
  out.excluded = await excludedLabels(w);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'late_edit_then_undo_' + order, group: 'refix4', fn: (ctx) => lateEditThenUndo(ctx, order) });
}

/* T4. undo_b_while_a_scale_*(R2-04): 사진 B(열기만 함: 분석하지 않아 되돌릴 것이 없음)·A(분석함, A 를 봄). A 에서 dpi 300 Enter → B 를 고름 → Ctrl+Z.
       'held': A 의 축척 답을 화면 앞에서 붙잡은 채 B 에서 Ctrl+Z 를 누른 뒤 답을 줌 / 'normal': A 의 축척 답을 받고 조용해진 뒤.
       단언(파이썬): 두 갈래 모두 B 에 되돌리기 요청이 나가지 않고 오류 글이 없으며, 서버의 A 가 300 dpi.
       고치기 전(163a0ad)에는 'held' 의 Ctrl+Z 가 A 의 축척을 기다리는 전역 줄에 섰다가 B 로 나가 409('되돌릴 것이 없습니다') 글이 남았습니다. */
async function undoBWhileAScale(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  // B 는 열기만 하고 분석하지 않음(되돌릴 것이 없음: 지적의 '분석 안 한 B'), 그다음 A 를 열고 분석(A 를 봄)
  const b = await prep(ctx, 'base', 'B', false);
  const a = await prep(ctx, 'base', 'A');
  const two = { a: a, b: b };
  out.ids = { A: two.a.id, B: two.b.id };
  out.historyB = await historyOf(w, two.b.id);
  const undoB = infoPath(two.b.id) + '/undo';
  const s1 = w.rig.plan('scale', { holdScreen: order === 'held' });
  await act.dpi(w, 300);
  const r1 = await within(s1.answered.p, WAIT_MS, '축척 요청의 답');
  out.scaleStatus = r1.status;
  if (order === 'normal') {
    await within(s1.delivered.p, WAIT_MS, '축척 답을 화면에 줌');
    await calm(w);
    await serverIdle(w, two.a.id);
    await calm(w);
  }
  // A 의 축척 답을 붙잡은 동안에는 화면이 가라앉지 않으므로(가는 요청이 있음) B 를 다 읽을 때까지만 기다립니다
  await goTo(w, two.b.id, false);
  await w.page.waitForFunction(() => !window.PlantimgApp.getState().loading && document.body.dataset.status === 'ready',
    null, { timeout: WAIT_MS });
  await sleep(200);
  await w.page.evaluate(() => document.activeElement && document.activeElement.blur());
  await w.page.keyboard.press('Control+z');
  await sleep(300);
  out.undoAtPress = await sentTo(w, undoB);
  if (order === 'held') {
    s1.toScreen.open();
    await within(s1.delivered.p, WAIT_MS, '축척 답을 화면에 줌');
  }
  await quiet(w);
  await serverIdle(w, two.a.id);
  await calm(w);
  out.undoSent = await sentTo(w, undoB);
  out.serverA = await serverInfo(w, two.a.id);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'undo_b_while_a_scale_' + order, group: 'refix4', fn: (ctx) => undoBWhileAScale(ctx, order) });
}

/* T5. export_toast_*(R2-05): 사진 A(분석함). 'edit': 물체 2 를 누르고 Delete(답을 화면 앞에서 붙잡음) → [재수정 6차] 물체 4 를
       누르고 Delete(줄에 섬) → Ctrl+S / 'analysis': 모양 단추 [정사각형](답을 붙잡음) → Ctrl+S. 그다음 답을 줌.
       단언(파이썬): 'edit' 은 '앞서 누른 작업이 끝나면 이어서 내보냅니다.', 'analysis' 는 '분석이 끝나면 이어서 내보냅니다.' 알림이 뜨고,
       둘 다 내보내기가 한 번. 고치기 전(163a0ad)에는 'edit' 에서도 '분석이 끝나면 …' 이 떴습니다.
       [재수정 7차, 2026-12-18] 줄과 cap 을 없애(24.8 의 60·64) 'edit' 은 기다릴 것이 없습니다: 두 빼기는 누를 때 나갔고 서버가 창의 보낸
       차례로 그 뒤에 예약을 받아 바로 내보냅니다. 그래서 'edit' 에는 '…이어서 내보냅니다' 알림이 뜨지 않고(특히 '분석이 끝나면…'이
       아님), 내보낸 파일에는 답을 받기 전의 두 빼기가 모두 들어 있어야 합니다(exportRows = 물체 수 - 2). */
async function exportToast(ctx, kind) {
  const w = ctx.w;
  const out = { kind: kind };
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  out.rowsAll = await tableRows(w);
  await installToastLog(w.page);
  const plan = w.rig.plan(kind === 'edit' ? 'edit' : 'analyze', { holdScreen: true });
  if (kind === 'edit') {
    await w.page.click(rowSel(2));
    await w.page.keyboard.press('Delete');
  } else {
    await act.kernel(w, 'rect');
  }
  const r = await within(plan.answered.p, WAIT_MS, '앞 요청의 답');
  out.firstStatus = r.status;
  if (kind === 'edit') {
    // [재수정 6차] 가는 중인 빼기 하나는 기다리지 않습니다(서버가 창마다 cseq 차례로 받아 예약에 듦). 그 답을 기다려 줄에 선 둘째
    // 빼기(물체 4)가 있어야 예약이 그 사진의 cap 을 기다리고 '앞서 누른 작업이 끝나면…' 알림이 뜹니다
    await w.page.click(rowSel(4));
    await w.page.keyboard.press('Delete');
    await sleep(100);
    out.editsBeforePress = await sentTo(w, infoPath(a.id) + '/edit');
  }
  await w.page.keyboard.press('Control+s');
  await sleep(300);
  out.exportedAtPress = await exportAnswered(w, 100);
  out.exportingAtPress = await exportingShown(w);
  out.toastsAtPress = await toastsOf(w.page);
  plan.toScreen.open();
  await within(plan.delivered.p, WAIT_MS, '앞 답을 화면에 줌');
  out.exported = await exportAnswered(w, 15000);
  await calm(w);
  await serverIdle(w, a.id);
  await calm(w);
  out.exports = w.rec.requests.filter((q) => q.kind === 'export').length;
  out.export = await exportedRowsOf(w, path.basename(a.file));
  out.serverExcluded = await serverExcluded(w, a.id);
  out.end = await endOf(w);
  return out;
}

for (const kind of ['edit', 'analysis']) {
  STEPS.push({ name: 'export_toast_' + kind, group: 'refix4', fn: (ctx) => exportToast(ctx, kind) });
}

/* T6. exclude_button_while_edit_*(R2-06): 사진 A(분석함). 물체 2 를 누르고 Delete → 물체 4 를 누르고 [빼기] 단추.
       'held': 첫 빼기의 답을 화면 앞에서 붙잡은 채 단추를 누름(단추가 잠기지 않고 둘째 빼기는 줄에 섬) → 답을 줌 / 'normal': 첫 답을
       받고 조용해진 뒤 누름. 단언(파이썬): 두 갈래 모두 누를 때 [빼기] 가 잠기지 않았고, 빼기 요청이 둘(판 충돌 없음), 빠진 물체 [2, 4].
       고치기 전(163a0ad)에는 첫 답을 기다리는 동안 [빼기]·[되살리기] 가 잠겨 Delete 만 줄에 섰습니다(PLAN 24.8 의 글과 다름). */
async function excludeButtonWhileEdit(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const editPath = infoPath(a.id) + '/edit';
  const e1 = w.rig.plan('edit', { holdScreen: order === 'held' });
  await w.page.click(rowSel(2));
  await w.page.keyboard.press('Delete');
  const r1 = await within(e1.answered.p, WAIT_MS, '첫 빼기 요청의 답');
  out.firstStatus = r1.status;
  if (order === 'normal') {
    await within(e1.delivered.p, WAIT_MS, '첫 빼기 답을 화면에 줌');
    await calm(w);
  }
  await w.page.click(rowSel(4));
  await sleep(100);
  out.buttonDisabled = await w.page.$eval(sel('exclude-button'), (n) => n.disabled);
  await w.page.click(sel('exclude-button'), { force: true });
  await sleep(250);
  out.sentAtPress = await sentTo(w, editPath);
  if (order === 'held') {
    e1.toScreen.open();
    await within(e1.delivered.p, WAIT_MS, '첫 빼기 답을 화면에 줌');
  }
  await sleep(300);
  await calm(w);
  out.sent = await sentTo(w, editPath);
  out.statuses = w.rec.answers.filter((x) => x.path === editPath).map((x) => x.status);
  out.excluded = await excludedLabels(w);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'exclude_button_while_edit_' + order, group: 'refix4', fn: (ctx) => excludeButtonWhileEdit(ctx, order) });
}

/* T7. select_undo_delete_*(R2-07): 사진 A(분석함) → 모양 단추 [정사각형] 으로 다시 분석(되돌릴 것이 생김) → 물체 2 를 누름 → Ctrl+Z
       → Delete. 'held': 되돌리기 답을 화면 앞에서 붙잡은 채 Delete 를 누름(그 빼기는 줄에 섬) → 답을 줌(분석이 바뀌어 보내지 않고 알림) /
       'normal': 되돌리기 답과 그 뒤의 사진 상태를 받은 뒤, 바뀐 결과(물체 표)의 답은 붙잡은 채 Delete(분석이 바뀌어 고른 물체가 비었음). 단언(파이썬): 두 갈래 모두 빼기
       요청이 나가지 않고 빠진 물체가 없으며, 서버가 처음 모양 단추로 돌아감(알림 글은 3초 안에 사라지는 것이라 견주지 않음).
       고치기 전(163a0ad)에는 'normal' 에서 바뀐 결과를 받기 전까지 고른 물체가 남아, 표가 바뀐 뒤 누른 Delete 가 옛 번호로 나갈 수 있었습니다. */
async function selectUndoDelete(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  // [재수정 7차, 2026-12-18] 'held' 의 Delete 는 누를 때 나가 서버가 되돌리기 뒤에 받고, 누를 때 보던 분석(aid)이 바뀌어 409
  // edit_stale 로 받지 않습니다(24.8 의 63. 재수정 3~6차에는 화면이 줄에서 보낼 때 견줘 보내지 않았음)
  w.watch.allow(409, 'POST', /\/edit$/);
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  out.kernelBefore = (await look(w.page)).kernel;
  const v = await version(w.page);
  await act.kernel(w, 'rect');
  await waitAnalyzed(w, v);
  await calm(w);
  await installToastLog(w.page);
  const editPath = infoPath(a.id) + '/edit';
  const undo = w.rig.plan('edit', { holdScreen: order === 'held', when: (q) => pathOf(q) === infoPath(a.id) + '/undo' });
  // 'normal': 되돌리기 답과 그 뒤의 사진 상태는 받되 바뀐 결과(물체 표)를 받는 요청은 화면 앞에서 붙잡아, 표가 아직 옛 물체인 채
  // Delete 를 누름(지적 R2j 의 보통 차례: 고치기 전에는 고른 물체가 남아 옛 번호 2 가 바뀐 분석에서 빠짐)
  const res = order === 'normal' ? w.rig.plan('result', { holdScreen: true, when: (q) => pathOf(q) === infoPath(a.id) + '/result' }) : null;
  await w.page.click(rowSel(2));
  await w.page.keyboard.press('Control+z');
  const r1 = await within(undo.answered.p, WAIT_MS, '되돌리기 요청의 답');
  out.undoStatus = r1.status;
  if (order === 'normal') {
    await within(undo.delivered.p, WAIT_MS, '되돌리기 답을 화면에 줌');
    await within(res.answered.p, WAIT_MS, '바뀐 결과를 받는 요청이 나가지 않았습니다', true);
    await sleep(150);
    out.selectedBeforeResult = await w.page.evaluate(() => document.querySelectorAll('[id="object-table-body"] tr[aria-selected="true"]').length);
  }
  await w.page.focus(sel('object-table'));
  await w.page.keyboard.press('Delete');
  await sleep(250);
  out.sentAtPress = await sentTo(w, editPath);
  if (order === 'held') {
    undo.toScreen.open();
    await within(undo.delivered.p, WAIT_MS, '되돌리기 답을 화면에 줌');
  } else {
    res.toScreen.open();
    await within(res.delivered.p, WAIT_MS, '바뀐 결과를 화면에 줌');
  }
  await quiet(w);
  await serverIdle(w, a.id);
  await calm(w);
  out.sent = await sentTo(w, editPath);
  await w.rec.flush();
  out.editAnswers = w.rec.answers.filter((x) => x.path === editPath).map((x) => ({ status: x.status, code: x.code || null }));
  out.excluded = await excludedLabels(w);
  out.serverExcluded = await serverExcluded(w, a.id);
  out.server = await serverInfo(w, a.id);
  out.toasts = await toastsOf(w.page).catch(() => null);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'select_undo_delete_' + order, group: 'refix4', fn: (ctx) => selectUndoDelete(ctx, order) });
}

// ---------------------------------------------------------------------------
// 재수정 4차(2026-12-12): R3-01·R3-05·R3-06 의 걸음(group 'refix5', tests/integration/test_app_sync_e2e_refix5.py).
// 걸음마다 고치기 전 판(dfa2867 의 sync.js·app.js)에서 실패하는 것을 먼저 보았습니다(docs/PHASE4_PLAN.md 24.15).
// ---------------------------------------------------------------------------

/** 마지막 내보내기 작업이 낸 그 사진의 개체별 값 행 수(내가 뺀 물체는 들지 않음). 내보내기가 없으면 null */
async function exportedRowsOf(w, name) {
  await w.rec.flush();
  const exp = w.rec.answers.filter((r) => r.kind === 'export').pop();
  if (!exp || !exp.job) {
    return null;
  }
  await serverJobEnd(w, exp.job, 20000);
  const res = await w.page.request.get(new URL('/api/jobs/' + encodeURIComponent(exp.job), w.url).toString());
  const job = await res.json();
  const im = ((job.result || {}).images || []).find((x) => x.name === name);
  return { status: job.status, rows: im ? im.n_rows : null };
}

/** 서버가 아는 그 사진의 내가 뺀 물체 번호(결과의 user_excluded) */
async function serverExcluded(w, id) {
  const res = await w.page.request.get(new URL(infoPath(id) + '/result', w.url).toString());
  if (res.status() !== 200) {
    return null;
  }
  const j = await res.json();
  return (j.rows || []).filter((r) => r.user_excluded).map((r) => Number(r.label)).sort((x, y) => x - y);
}

/** 표의 물체 행 수(뺀 행 포함) */
async function tableRows(w) {
  return w.page.evaluate(() => document.querySelectorAll('[id="object-table-body"] tr[data-label]').length);
}

/* X1. ctrl_s_then_delete_*(R3-01·R3-05): 사진 A(분석함). 물체 2 를 누르고 Delete → Ctrl+S → 물체 4 를 누르고 Delete.
       'held': 첫 빼기의 답을 화면 앞에서 붙잡아 Ctrl+S 가 '앞서 누른 작업이 끝나면…' 으로 기다리는 동안 둘째 Delete 를 누름 → 답을 줌 /
       'normal': 첫 빼기의 답을 받고 조용해진 뒤 Ctrl+S(내보내기 요청은 서버 앞에서 붙잡음) → 둘째 Delete → 요청을 서버에 보냄.
       서버 쪽 차례(빼기 2 → 내보내기)는 두 갈래가 같습니다. 단언(파이썬): 두 갈래 모두 내보낸 행 수가 물체 수 - 1(2번만 빠짐).
       [재수정 5차] 둘째 Delete 는 내보내기 잠금 동안이라 받지 않고(보내지 않음) '내보낼 내용을 정하는 중이라 받지 않았습니다…' 를
       알리며, 끝에 2 만 빠짐(재수정 4차에는 내보내기 요청의 답 뒤에 보내 2·4 가 빠졌음).
       [재수정 6차 R5-01·R4-03] 잠금을 없앰: 둘째 Delete 는 평소대로 받아 끝에 2·4 가 빠지고 내보낸 파일에는 2 만 빠짐. 'held' 의 둘째
       빼기는 A 의 줄에서 cap 뒤에 서고(누를 때 보낸 빼기 1), 'normal' 은 바로 나가(2) 서버가 cseq 차례로 예약 뒤에 받음.
       고치기 전(dfa2867)에는 'held' 의 둘째 빼기가 이어 내보내기보다 먼저 나가 내보낸 파일에서 4 도 빠졌고(R3-01), 'normal' 은
       '내보내는 중에는 바꿀 수 없습니다' 로 거절되어 끝에 4 가 빠지지 않았습니다(R3-05 와 같은 잠금).
       [재수정 7차, 2026-12-18] cap 이 없어져(24.8 의 64) 'held' 의 둘째 빼기도 누를 때 나갑니다(누를 때 보낸 빼기 2). 서버가 창의 보낸
       차례(빼기 2 → 예약 → 빼기 4)로 받아 내보낸 파일에는 2 만 빠집니다. */
async function ctrlSThenDelete(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  out.name = path.basename(a.file);
  await installToastLog(w.page);
  const editPath = infoPath(a.id) + '/edit';
  out.rowsAll = await tableRows(w);
  const held = order === 'held';
  const e1 = w.rig.plan('edit', { holdScreen: held });
  await w.page.click(rowSel(2));
  await w.page.keyboard.press('Delete');
  const r1 = await within(e1.answered.p, WAIT_MS, '첫 빼기 요청의 답');
  out.firstStatus = r1.status;
  let ex = null;
  if (!held) {
    await within(e1.delivered.p, WAIT_MS, '첫 빼기 답을 화면에 줌');
    await calm(w);
    ex = w.rig.plan('export', { holdServer: true });
  }
  await w.page.focus(sel('object-table'));
  await w.page.keyboard.press('Control+s');
  if (ex) {
    await within(ex.arrived.p, WAIT_MS, '내보내기 요청이 나감');
  } else {
    await sleep(200);
    // [재수정 6차] 예약은 누를 때 바로 나갑니다(A 는 첫 빼기 답을 기다리므로 hold: 그 답 뒤에 cap 으로 정함)
    out.exportSentAtPress = w.rec.requests.some((q) => q.kind === 'export');
  }
  await w.page.click(rowSel(4));
  await w.page.keyboard.press('Delete');
  await sleep(300);
  out.editsAtPress = await sentTo(w, editPath);
  out.toastsAtPress = await toastsOf(w.page).catch(() => null);
  if (held) {
    e1.toScreen.open();
    await within(e1.delivered.p, WAIT_MS, '첫 빼기 답을 화면에 줌');
  } else {
    ex.toServer.open();
  }
  out.exported = await exportAnswered(w, 15000);
  await quiet(w);
  await serverIdle(w, a.id);
  await calm(w);
  await w.rec.flush();
  out.exports = w.rec.requests.filter((q) => q.kind === 'export').length;
  out.editSent = await sentTo(w, editPath);
  out.editStatuses = w.rec.answers.filter((x) => x.path === editPath).map((x) => x.status);
  out.export = await exportedRowsOf(w, out.name);
  out.excluded = await excludedLabels(w);
  out.serverExcluded = await serverExcluded(w, a.id);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'ctrl_s_then_delete_' + order, group: 'refix5', fn: (ctx) => ctrlSThenDelete(ctx, order) });
}

/* X9b. undo_queued_other_*(R3-06): 사진 A(분석함). 물체 2 를 누르고 Delete(서버에 닿음) → 다른 창이 물체 5 를 뺌(이 창은 5초 물음을
       붙잡아 모름) → 이 창에서 Ctrl+Z. 'held': 빼기의 답을 화면 앞에서 붙잡은 채 Ctrl+Z 를 누름(되돌리기는 그 사진의 줄에 섬) → 다른 창의
       빼기 → 답을 줌 / 'normal': 빼기의 답을 받고 조용해진 뒤 다른 창의 빼기 → Ctrl+Z. 서버 쪽 차례(빼기 2 → 다른 창 빼기 5 → 되돌리기)는
       두 갈래가 같습니다([재수정 7차] 'held' 도 다른 창의 빼기 뒤에 Ctrl+Z 를 누름: 함수 안의 풀이).
       단언(파이썬): 두 갈래 모두 되돌리기가 한 번 나가 409(누를 때 보지 못한 다른 창의 변경을 되돌리지 않음),
       서버와 화면 모두 2·5 가 빠져 있고 같은 오류 글. 고치기 전(dfa2867)에는 'held' 의 되돌리기가 빼기 답 뒤의 사진 정보 판(다른 창
       변경 포함)으로 나가 200 이 되어 다른 창이 뺀 5 를 되살렸습니다. */
async function undoQueuedOther(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  w.watch.allow(409, 'POST', /\/undo$/);
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  const undoPath = infoPath(a.id) + '/undo';
  const held = order === 'held';
  const v0 = (await serverInfo(w, a.id)).version;
  const list = w.rig.plan('list', { holdServer: true });      // 다른 창의 변경을 5초 물음으로 알지 못하게(두 갈래 같음)
  const e1 = w.rig.plan('edit', { holdScreen: held });
  await w.page.click(rowSel(2));
  await w.page.keyboard.press('Delete');
  const r1 = await within(e1.answered.p, WAIT_MS, '빼기 요청의 답');
  out.editStatus = r1.status;
  if (!held) {
    await within(e1.delivered.p, WAIT_MS, '빼기 답을 화면에 줌');
    await calm(w);
  }
  // [재수정 7차, 2026-12-18] 되돌리기는 줄에 서지 않고 누를 때 나갑니다(24.8 의 60). 서버 쪽 차례(빼기 2 → 다른 창 빼기 5 → 되돌리기)가
  // 두 갈래에서 같게, 다른 창의 빼기를 Ctrl+Z 앞에 넣습니다('held' 는 빼기 답을 붙잡은 채). 재수정 5·6차의 'held' 는 Ctrl+Z 를 먼저
  // 누르고(줄에 섬) 다른 창의 빼기를 넣었는데, 이제 그 차례는 되돌리기가 다른 창의 빼기보다 먼저 서버에 닿는 다른 차례입니다
  const other = await outside(w, 'POST', '/edit', { action: 'exclude', labels: [5] }, a.id);
  out.otherStatus = other.status;
  if (other.status !== 200) {
    throw new NotMade('다른 창의 빼기가 200 이 아닙니다: ' + other.status);
  }
  await w.page.focus(sel('object-table'));
  await w.page.keyboard.press('Control+z');
  await sleep(300);
  out.undoAtPress = await sentTo(w, undoPath);
  if (held) {
    out.editHeldAtPress = !e1.delivered.fired;
    e1.toScreen.open();
    await within(e1.delivered.p, WAIT_MS, '빼기 답을 화면에 줌');
  }
  await within((async () => {
    while ((await sentTo(w, undoPath)) < 1) {
      await sleep(50);
    }
  })(), WAIT_MS, '되돌리기 요청이 나가지 않았습니다');
  await within((async () => {
    while (!w.rec.answers.some((x) => x.path === undoPath)) {
      await w.rec.flush();
      await sleep(50);
    }
  })(), WAIT_MS, '되돌리기 요청의 답');
  list.toServer.open();
  await quiet(w);
  await serverIdle(w, a.id);
  await calm(w);
  await w.rec.flush();
  out.undoSent = await sentTo(w, undoPath);
  out.undoStatuses = w.rec.answers.filter((x) => x.path === undoPath).map((x) => x.status);
  out.v0 = v0;
  out.server = await serverInfo(w, a.id);
  out.serverExcluded = await serverExcluded(w, a.id);
  out.excluded = await excludedLabels(w);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'undo_queued_other_' + order, group: 'refix5', fn: (ctx) => undoQueuedOther(ctx, order) });
}

// ---------------------------------------------------------------------------
// 재수정 5차(2026-12-12): R4-02·R4-04·R4-06 의 걸음(group 'refix6', tests/integration/test_app_sync_e2e_refix6.py).
// R4-01·R4-03(누른 뒤의 Delete·Ctrl+Z)은 refix5 의 ctrl_s_then_delete_* 와 test_app_e2e 의 export_then_delete 가, R3-06·R4-05 는
// refix5 의 undo_queued_other_* 와 서버 시험(test_app_sync_api)이 봅니다. 걸음마다 고치기 전 판(2f0dad0)에서 실패하는 것을 먼저
// 보았습니다(docs/PHASE4_PLAN.md 24.16).
// ---------------------------------------------------------------------------

/** 화면이 '내보내는 중'을 보이는지(busy 에 export) */
async function exportingShown(w) {
  return w.page.evaluate(() => window.PlantimgApp.getState().busy.indexOf('export') >= 0);
}

/** 화면이 '내보내는 중'을 보이지 않게 될 때까지(사용자가 끝난 것을 보고 다시 누를 수 있는 때) */
async function notExporting(w, ms) {
  await w.page.waitForFunction(() => window.PlantimgApp.getState().busy.indexOf('export') < 0
    && !document.getElementById('export-button').disabled, null, { timeout: ms || 20000 });
}

/* Y9. ctrl_s_twice_*(R4-04): 사진 A(분석함). 모양 단추 [정사각형](202, 그 작업은 서버에서 끝남) → Ctrl+S → 화면이 '내보내는 중'을
       보이지 않게 되면 Ctrl+S 한 번 더(사용자는 보이는 것을 보고 누름). 'held': 202 를 화면 앞에서 붙잡은 채 첫 Ctrl+S(이어 내보내기를
       걸음) / 'normal': 202 를 받고 조용해진 뒤 첫 Ctrl+S(바로 내보냄). 단언(파이썬): 두 갈래 모두 첫 Ctrl+S 바로 뒤 '내보내는 중'이
       보이고(이어 내보내기를 기다리는 동안도), 내보내기는 두 번, 끝에 보이는 것이 같음. 고치기 전(2f0dad0)에는 'held' 에서 이어
       내보내기를 기다리는 동안 '내보내는 중'이 보이지 않아 사용자가 다시 누르면 받지 않았고(앞서 누른 내보내기를 처리하는 중…)
       내보내기가 한 번뿐이었습니다(재확인 4차 Y9 o1). */
async function ctrlSTwice(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  await installToastLog(w.page);
  const held = order === 'held';
  const post = w.rig.plan('analyze', { holdScreen: held });
  await act.kernel(w, 'rect');
  const r = await within(post.answered.p, WAIT_MS, '분석 요청의 답');
  out.K = r.json && r.json.job_id;
  if (r.status !== 202 || !out.K) {
    throw new NotMade('분석 요청이 받아들여지지 않았습니다: ' + r.status);
  }
  out.kEnd = await serverJobEnd(w, out.K, 20000);
  if (!held) {
    await within(post.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
    await calm(w);
  }
  await w.page.focus(sel('object-table'));
  // [재수정 6차] 보려는 순서: 'held' 는 분석 답을 화면 앞에서 붙잡은 채 누름. 예약은 누를 때 바로 나가 그 답이 곧 오므로(예전 이어
  // 내보내기를 기다리지 않음) '내보내기 답이 아직 없음'이 아니라 '누를 때 분석 답이 화면에 닿지 않았음'으로 봅니다
  out.analyzeDeliveredAtPress = post.delivered.fired;
  await w.page.keyboard.press('Control+s');
  await sleep(400);
  out.shownAfterFirst = await exportingShown(w);
  out.exportAnsweredAtCheck = (await (async () => { await w.rec.flush(); return w.rec.answers.filter((x) => x.kind === 'export').length; })()) > 0;
  if (held && !out.shownAfterFirst) {
    // 화면이 '내보내는 중'을 보이지 않으므로 사용자는 끝난 것으로 보고 다시 누름(고치기 전 판의 길)
    await w.page.keyboard.press('Control+s');
    await sleep(300);
    out.secondPressedWhileHeld = true;
  }
  if (held) {
    post.toScreen.open();
    await within(post.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
  }
  if (!out.secondPressedWhileHeld) {
    await notExporting(w);
    await sleep(300);
    await w.page.focus(sel('object-table'));
    await w.page.keyboard.press('Control+s');
    await sleep(400);
  }
  await notExporting(w);
  await quiet(w);
  await calm(w);
  await w.rec.flush();
  out.exports = w.rec.requests.filter((q) => q.kind === 'export').length;
  out.toasts = await toastsOf(w.page).catch(() => null);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'ctrl_s_twice_' + order, group: 'refix6', fn: (ctx) => ctrlSTwice(ctx, order) });
}

/* press_no_lock(재수정 6차 R5-01·R4-03, 24.8 의 51. 재수정 5차의 lock_time 을 바꿈): 사진 A(분석함). (가) 조용한 사진에서 Ctrl+S,
       (나) 모양 단추를 누르고 곧바로 Ctrl+S(분석을 기다리는 예약). 누르기 바로 전과 누른 100ms 뒤에 잠긴 칸(재수정 5차 잠금이 잠그던
       칸)을 적고, 예약 요청의 답까지 걸린 시간을 잽니다. 단언(파이썬): 누름이 잠그는 칸이 없고(뒤 ⊆ 앞), 답은 10초 안 */
const LOCK_IDS = ['min-area-input', 'dpi-input', 'settings-reset-button', 'split-toggle', 'analyze-button', 'undo-button', 'exclude-button'];
async function pressNoLock(ctx) {
  const w = ctx.w;
  const out = {};
  await prep(ctx, 'base', 'A');
  const lockedNow = () => w.page.evaluate((ids) => ids.filter((id) => document.getElementById(id)
    && document.getElementById(id).disabled), LOCK_IDS);
  const measure = async (before) => {
    await w.page.focus(sel('object-table'));
    const lockedBefore = await lockedNow();
    const t0 = Date.now() - w.rec.t0;
    await w.page.keyboard.press('Control+s');
    await sleep(100);
    const lockedAfterPress = await lockedNow();
    await notExporting(w);
    await w.rec.flush();
    const ans = w.rec.answers.filter((x) => x.kind === 'export' && x.t >= t0).shift();
    if (!ans) {
      throw new NotMade('내보내기 요청의 답이 적히지 않았습니다');
    }
    return { answerMs: Math.round(ans.t - t0), lockedBefore: lockedBefore, lockedAfterPress: lockedAfterPress, before: before };
  };
  out.quiet = await measure('quiet');
  await calm(w);
  await act.kernel(w, 'rect');
  out.analysis = await measure('analysis');
  await quiet(w);
  await calm(w);
  out.end = await endOf(w);
  return out;
}

STEPS.push({ name: 'press_no_lock', group: 'refix6', fn: (ctx) => pressNoLock(ctx) });

/* Y14. other_removed_analyze_*(R4-06): 사진 B·A(A 를 봄). 모양 단추 [정사각형] → 그 분석 요청을 서버 앞에서 붙잡은 동안 다른 창이 A 를
       목록에서 뺌 → 요청을 서버에 보냄(404 not_found_image). 'held': 빠진 것을 목록 물음으로 알기 전에 404 를 받음 / 'list_first':
       5초 목록 물음으로 빠진 것을 먼저 안 뒤에 404 를 받음. 서버 쪽 차례(빼기 → 분석 404)는 두 갈래가 같습니다. 단언(파이썬): 두 갈래
       모두 404 를 받은 뒤 2.5초 동안 오류 글이 한 번도 보이지 않고, 보던 사진이 비워지며(목록에 A 없음) 끝에 보이는 것이 같음.
       고치기 전(2f0dad0)에는 'held' 에서 '사진 번호 …을 찾지 못했습니다' 오류 글이 목록 물음까지(약 1.8초) 보였습니다. */
async function otherRemovedAnalyze(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  w.watch.allow(404, 'POST', /\/analyze$/);
  w.watch.allow(404, 'GET', /\/api\/images\/[^/]+$/);
  const two = await prepTwo(ctx, 'base');
  out.ids = { A: two.a.id, B: two.b.id };
  const post = w.rig.plan('analyze', { holdServer: true });
  await act.kernel(w, 'rect');
  await within(post.arrived.p, WAIT_MS, '분석 요청이 나감');
  const o = await outside(w, 'POST', '/remove', {}, two.a.id);
  out.removed = o.status;
  if (o.status !== 200) {
    throw new NotMade('다른 창의 빼기가 받아들여지지 않았습니다: ' + o.status);
  }
  if (order === 'list_first') {
    await w.page.waitForFunction((id) => !document.querySelector('.file-item[data-image-id="' + id + '"]'), two.a.id,
      { timeout: 9000 }).catch(() => null);
    out.goneBeforeAnswer = await w.page.evaluate((id) => !document.querySelector('.file-item[data-image-id="' + id + '"]'), two.a.id);
    if (!out.goneBeforeAnswer) {
      throw new NotMade('목록 물음으로 빠진 것을 알지 못했습니다');
    }
  }
  post.toServer.open();
  const r = await within(post.answered.p, WAIT_MS, '분석 요청의 답');
  out.post = { status: r.status, code: r.json && r.json.error ? r.json.error.code : null };
  if (r.status !== 404) {
    throw new NotMade('빠진 사진의 분석 요청이 404 가 아닙니다: ' + JSON.stringify(out.post));
  }
  await within(post.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
  out.errorsSeen = [];
  for (let i = 0; i < 25; i += 1) {
    const l = await look(w.page);
    for (const n of l.notices) {
      if (n.error && out.errorsSeen.indexOf(n.text) < 0) {
        out.errorsSeen.push(n.text);
      }
    }
    await sleep(100);
  }
  out.afterGone = await look(w.page);
  await goTo(w, two.b.id);
  await calm(w);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'list_first']) {
  STEPS.push({ name: 'other_removed_analyze_' + order, group: 'refix6', fn: (ctx) => otherRemovedAnalyze(ctx, order) });
}

/* Y2 의 줄 갈래. bad_line_away_*(R4-02): 사진 B·A(A 를 봄). 물체 2 를 누르고 Delete → 최소 면적 칸에 서버가 받지 않는 값('0.0.5')을
       넣고 Enter → B 를 고름 → A 로 돌아옴. 'held': 떠났다가 돌아온 뒤에 거절(400)이 화면에 닿음 / 'normal': Delete 의 답을 받고
       조용해진 뒤 값을 넣음(400 을 A 에서 받고 떠남). 서버 쪽 차례(빼기 → 분석 400)는 두 갈래가 같습니다.
       단언(파이썬): 끝에 거절 글이 남지 않고, 최소 면적 칸 값과 보이는 것이 같음.
       고치기 전(2f0dad0)에는 'held' 에서 돌아온 뒤 닿은 거절의 글이 끝까지 남았습니다.
       [재수정 7차, 2026-12-18] 재수정 6차의 'held' 는 Delete 의 답을 붙잡아 값의 분석 요청이 그 사진의 줄에 선 채 떠났다 돌아왔습니다.
       줄을 없애 그 요청은 누를 때 나가므로(24.8 의 60) 'held' 는 Delete 의 답과 그 요청의 거절(400)을 화면 앞에서 붙잡은 채 떠났다
       돌아온 뒤에 줍니다(같은 뜻: 떠나기 전에 넣은 값의 거절이 돌아온 뒤에 닿음). */
async function badLineAway(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  w.watch.allow(400, 'POST', /\/analyze$/);
  const two = await prepTwo(ctx, 'base');
  out.ids = { A: two.a.id, B: two.b.id };
  const held = order === 'held';
  const e1 = w.rig.plan('edit', { holdScreen: held });
  await w.page.click(rowSel(2));
  await w.page.keyboard.press('Delete');
  const r1 = await within(e1.answered.p, WAIT_MS, '빼기 요청의 답');
  out.editStatus = r1.status;
  if (!held) {
    await within(e1.delivered.p, WAIT_MS, '빼기 답을 화면에 줌');
    await calm(w);
  }
  const post = w.rig.plan('analyze', { holdScreen: held });
  const analyzeBefore = await sentTo(w, infoPath(two.a.id) + '/analyze');    // 연 뒤의 첫 분석(prep)은 빼고 셈
  await w.page.fill(sel('min-area-input'), '0.0.5');
  await w.page.keyboard.press('Enter');
  const r = await within(post.answered.p, WAIT_MS, '분석 요청의 답');
  out.post = r.status;
  out.analyzeAtType = (await sentTo(w, infoPath(two.a.id) + '/analyze')) - analyzeBefore;
  if (out.post !== 400) {
    throw new NotMade('서버가 그 값을 400 으로 거절하지 않았습니다: ' + out.post);
  }
  if (!held) {
    await within(post.delivered.p, WAIT_MS, '거절 답을 화면에 줌');
    await sleep(200);
    out.onA = await look(w.page);
  }
  const shown = (id) => w.page.waitForFunction((want) => window.PlantimgApp.getState().currentId === want
    && !window.PlantimgApp.getState().loading && ['ready', 'analyzed', 'stale'].indexOf(document.body.dataset.status) >= 0, id,
  { timeout: WAIT_MS });
  await goTo(w, two.b.id, !held);
  if (held) {
    await shown(two.b.id);
  }
  await goTo(w, two.a.id, !held);
  if (held) {
    await shown(two.a.id);
    out.rejectHeldUntilBack = !post.delivered.fired && !e1.delivered.fired;
    e1.toScreen.open();
    await within(e1.delivered.p, WAIT_MS, '빼기 답을 화면에 줌');
    post.toScreen.open();
    await within(post.delivered.p, WAIT_MS, '거절 답을 화면에 줌');
    await sleep(300);
    out.afterLate = await look(w.page);
  }
  await calm(w);
  out.excluded = await excludedLabels(w);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'bad_line_away_' + order, group: 'refix6', fn: (ctx) => badLineAway(ctx, order) });
}

// ---------------------------------------------------------------------------
// 재수정 7차(2026-12-18): R6-01~R6-04 의 걸음과 새 규칙(누를 때 보냄, 도는 동안의 명령은 서버가 받지 않음, 오류 글 자리)의 걸음
// (group 'refix7', tests/integration/test_app_sync_e2e_refix7.py). R6-01~R6-04 의 걸음은 고치기 전 판(8316269)에서 실패하는 것을
// 먼저 보았습니다(docs/PHASE4_PLAN.md 24.18).
// ---------------------------------------------------------------------------

/** 그 사진이 화면에 다 보일 때까지(붙잡은 답이 있어 조용해지지 않는 동안 goTo 의 기다림 대신 씀) */
function shownPhoto(w, id) {
  return w.page.waitForFunction((want) => window.PlantimgApp.getState().currentId === want
    && !window.PlantimgApp.getState().loading && ['ready', 'analyzed', 'stale'].indexOf(document.body.dataset.status) >= 0, id,
  { timeout: WAIT_MS });
}

/** 사진 둘(B 를 먼저 열고 A 를 엶)과 그 파일 이름 */
async function twoNamed(ctx, out, analyze) {
  const b = await prep(ctx, 'base', 'B', analyze);
  const a = await prep(ctx, 'base', 'A', analyze);
  out.ids = { A: a.id, B: b.id };
  out.names = { A: path.basename(a.file), B: path.basename(b.file) };
  return { a: a, b: b };
}

/** 서버가 아는 그 사진의 dpi(반올림) */
async function serverDpi(w, id) {
  const info = await serverInfo(w, id);
  return info && info.scale && typeof info.scale.dpi === 'number' ? Math.round(info.scale.dpi) : null;
}

/* Z1. remove_then_export_*(R6-01, 재확인 6차 W8): 사진 B·A. B 에서 물체 2 를 누르고 Delete → A 로 옮김 → 목록에서 B 를 뺌 → Ctrl+S.
       'held': Delete 의 답을 화면 앞에서 붙잡은 채 / 'normal': 그 답을 받고 조용해진 뒤. 누른 차례는 두 갈래가 같습니다.
       단언(파이썬): 두 갈래 모두 빼기가 누를 때 나가고(removeAtPress 1), 내보낸 것은 A 하나, 끝에 목록에 B 가 없음, 끝이 같음.
       고치기 전(8316269)에는 'held' 에서 빼기가 B 의 줄(Delete 의 답)에 서서 [내보내기] 예약보다 늦게 닿아 B 도 내보냈습니다. */
async function removeThenExport(ctx, order) {
  const w = ctx.w;
  const out = { order: order };
  const two = await twoNamed(ctx, out);
  const held = order === 'held';
  await goTo(w, two.b.id, true);
  const e1 = w.rig.plan('edit', { holdScreen: held });
  await w.page.click(rowSel(2));
  await w.page.keyboard.press('Delete');
  const r1 = await within(e1.answered.p, WAIT_MS, '빼기 요청의 답');
  out.editStatus = r1.status;
  if (!held) {
    await within(e1.delivered.p, WAIT_MS, '빼기 답을 화면에 줌');
    await calm(w);
  }
  await goTo(w, two.a.id, !held);
  if (held) {
    await shownPhoto(w, two.a.id);
  }
  const removePath = infoPath(two.b.id) + '/remove';
  await act.remove(w, two.b.id);
  await sleep(400);
  out.removeAtPress = await sentTo(w, removePath);
  out.editHeldAtPress = held ? !e1.delivered.fired : null;
  await w.page.focus(sel('object-table'));
  await w.page.keyboard.press('Control+s');
  await sleep(500);
  if (held) {
    e1.toScreen.open();
    await within(e1.delivered.p, WAIT_MS, '빼기 답을 화면에 줌');
  }
  await notExporting(w);
  await quiet(w);
  await calm(w);
  await w.rec.flush();
  out.exports = w.rec.requests.filter((q) => q.kind === 'export').length;
  out.export = await exportedOf(w);
  out.removeSent = await sentTo(w, removePath);
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'remove_then_export_' + order, group: 'refix7', fn: (ctx) => removeThenExport(ctx, order) });
}

/* Z2. export_then_folder_*(R6-02, W1)와 line_then_folder_*(R6-03, W1b): 사진 B·A(같은 폴더). A 를 300 dpi 로 바꿔 둠(B 는 600).
       B 에서 물체 2 를 누르고 Delete, 물체 3 을 누르고 Delete → A 로 옮김 → (export 면 Ctrl+S) → A 의 [같은 폴더에 적용].
       'held': 첫 Delete 의 답을 화면 앞에서 붙잡은 채 그 뒤를 다 누름 / 'normal': 누를 때마다 답을 받고 조용해진 뒤.
       단언(파이썬): 두 갈래 모두 둘째 Delete 가 누를 때 나가고(editsAtPress 2), 서버의 B 는 2·3 이 빠지고 300 dpi,
       export 면 내보낸 것이 B(누른 때의 600 dpi)와 A(300 dpi) 둘, 끝이 같고 오류 글이 없음.
       고치기 전(8316269)에는 'held' 에서 둘째 Delete 가 B 의 줄에 서서 [같은 폴더에 적용]보다 늦게 닿았습니다: Ctrl+S 가 있으면
       [같은 폴더에 적용]이 B 의 cap 보다 먼저 닿아 B 가 내보내기에서 빠지고 글이 남았고(R6-02), 없으면 둘째 Delete 가 버려지거나
       거절됐습니다(R6-03). */
async function lineThenFolder(ctx, withExport, order) {
  const w = ctx.w;
  const out = { order: order, withExport: withExport };
  const two = await twoNamed(ctx, out);
  const held = order === 'held';
  const v0 = (await serverInfo(w, two.a.id)).version;
  await act.dpi(w, 300);
  await within((async () => {
    while ((await serverInfo(w, two.a.id)).version <= v0 || (await serverInfo(w, two.a.id)).pending) {
      await sleep(100);
    }
  })(), 20000, 'A 의 300 dpi 다시 분석');
  await quiet(w);
  await calm(w);
  out.dpi0 = { A: await serverDpi(w, two.a.id), B: await serverDpi(w, two.b.id) };
  if (out.dpi0.A !== 300 || out.dpi0.B !== 600) {
    throw new NotMade('처음 축척이 A 300·B 600 이 아닙니다: ' + JSON.stringify(out.dpi0));
  }
  await goTo(w, two.b.id, true);
  const editPath = infoPath(two.b.id) + '/edit';
  let folderSent = 0;        // [같은 폴더에 적용] 요청 수(쪽이 보낸 요청으로 셈. 기록기는 이 요청을 적지 않음)
  const onFolder = (request) => {
    if (request.method() === 'POST' && /\/scale\/apply-folder$/.test(pathOf(request))) {
      folderSent += 1;
    }
  };
  w.page.on('request', onFolder);
  const e1 = w.rig.plan('edit', { holdScreen: held });
  await w.page.click(rowSel(2));
  await w.page.keyboard.press('Delete');
  const r1 = await within(e1.answered.p, WAIT_MS, '첫 빼기 요청의 답');
  out.editStatus = r1.status;
  if (!held) {
    await within(e1.delivered.p, WAIT_MS, '첫 빼기 답을 화면에 줌');
    await calm(w);
  }
  await w.page.click(rowSel(3));
  await w.page.keyboard.press('Delete');
  await sleep(400);
  out.editsAtPress = await sentTo(w, editPath);
  if (!held) {
    await quiet(w);
    await calm(w);
  }
  await goTo(w, two.a.id, !held);
  if (held) {
    await shownPhoto(w, two.a.id);
  }
  if (withExport) {
    await w.page.focus(sel('object-table'));
    await w.page.keyboard.press('Control+s');
    await sleep(500);
  }
  out.clicked = await w.page.click(sel('scale-folder-button'), { timeout: 3000 }).then(() => true, () => false);
  await sleep(500);
  out.folderAtPress = folderSent;
  out.editHeldAtPress = held ? !e1.delivered.fired : null;
  if (held) {
    e1.toScreen.open();
    await within(e1.delivered.p, WAIT_MS, '첫 빼기 답을 화면에 줌');
  }
  if (withExport) {
    await notExporting(w);
  }
  await quiet(w);
  await calm(w);
  w.page.off('request', onFolder);
  out.folderSent = folderSent;
  await w.rec.flush();
  out.editsSent = await sentTo(w, editPath);
  out.exports = w.rec.requests.filter((q) => q.kind === 'export').length;
  out.export = withExport ? await exportedOf(w) : null;
  out.server = { excludedB: await serverExcluded(w, two.b.id), dpiA: await serverDpi(w, two.a.id), dpiB: await serverDpi(w, two.b.id) };
  out.end = await endOf(w);
  return out;
}

for (const order of ['held', 'normal']) {
  STEPS.push({ name: 'export_then_folder_' + order, group: 'refix7', fn: (ctx) => lineThenFolder(ctx, true, order) });
  STEPS.push({ name: 'line_then_folder_' + order, group: 'refix7', fn: (ctx) => lineThenFolder(ctx, false, order) });
}

/* Z3. export_cap_cut(R6-04, W5·W5b): 사진 A. 물체 2 를 누르고 Delete(답을 화면 앞에서 붙잡음), 물체 3 을 누르고 Delete → Ctrl+S →
       첫 답을 줌. 화면이 보내는 내보내기 예약의 cap 요청(/api/export/capture)은 모두 끊습니다(연결이 끊긴 것처럼).
       단언(파이썬): cap 요청이 하나도 없고(capRequests 0: 예약에 cap 이 없음), 내보내기가 끝나며('내보내는 중'이 남지 않음), 내보낸
       A 는 물체 둘이 빠진 것. 고치기 전(8316269)에는 Ctrl+S 가 A 의 cap 을 기다리는데 그 cap 과 한 번의 다시 보냄이 둘 다 끊기면
       예약이 끝나지 않아 '내보내는 중'이 끝없이 남았습니다. */
async function exportCapCut(ctx) {
  const w = ctx.w;
  const out = {};
  const a = await prep(ctx, 'base', 'A');
  out.id = a.id;
  out.name = path.basename(a.file);
  out.rowsAll = await tableRows(w);
  let caps = 0;
  const cut = async (route) => {
    caps += 1;
    await route.abort('failed');
  };
  await w.page.route('**/api/export/capture', cut);
  try {
    const e1 = w.rig.plan('edit', { holdScreen: true });
    await w.page.click(rowSel(2));
    await w.page.keyboard.press('Delete');
    const r1 = await within(e1.answered.p, WAIT_MS, '첫 빼기 요청의 답');
    out.editStatus = r1.status;
    await w.page.click(rowSel(3));
    await w.page.keyboard.press('Delete');
    await sleep(300);
    await w.page.keyboard.press('Control+s');
    await sleep(500);
    e1.toScreen.open();
    await within(e1.delivered.p, WAIT_MS, '첫 빼기 답을 화면에 줌');
    out.exportEnded = await notExporting(w, 15000).then(() => true, () => false);
  } finally {
    await w.page.unroute('**/api/export/capture', cut);
  }
  out.capRequests = caps;
  if (out.exportEnded) {
    await quiet(w);
    await calm(w);
    out.export = await exportedRowsOf(w, out.name);
    out.serverExcluded = await serverExcluded(w, a.id);
    out.end = await endOf(w);
  } else {
    out.busyAtEnd = (await look(w.page)).busy;
  }
  return out;
}

STEPS.push({ name: 'export_cap_cut', group: 'refix7', fn: (ctx) => exportCapCut(ctx) });

/* Z4. busy_undo_*·busy_remove_*(PHASE4_PLAN 24.8 의 61): 큰 사진 C 의 다른 창 분석으로 일꾼을 붙잡아 둔 채, 사진 A(물체 2 를 빼 둠)에서
       모양 단추 [정사각형](202 K: 줄에서 기다림) → Ctrl+Z(undo) 또는 목록에서 A 빼기(remove). 'held': 분석 요청의 답을 화면 앞에서
       붙잡은 채 누름(화면은 K 를 모름) / 'normal': 그 답을 받은 뒤 누름(화면은 K 가 도는 것을 앎). 서버에서는 두 갈래 모두 K 가 도는 동안
       그 명령이 닿습니다. 단언(파이썬): 두 갈래 모두 그 명령이 누를 때 나가 409 busy 로 받지 않고('분석이 끝나지 않아 받지 않았습니다…'
       글이 남음), 물체 2 는 빠진 채, A 는 목록에 남고, 끝에 보이는 것이 같음.
       (재수정 3~6차에는 그 명령을 줄에 두었다가 K 가 끝난 뒤 보냈습니다. 줄이 다른 순서 문제를 만들어 없앴습니다.) */
async function busyCommand(ctx, what, order) {
  const w = ctx.w;
  const out = { order: order, what: what };
  w.watch.allow(409, 'POST', what === 'undo' ? /\/undo$/ : /\/remove$/);
  const c = await prep(ctx, 'big', 'C', false);
  const a = await prep(ctx, 'base', 'A');
  out.ids = { A: a.id, C: c.id };
  await w.page.click(rowSel(2));
  await w.page.keyboard.press('Delete');
  await quiet(w);
  await calm(w);
  out.excluded0 = await excludedLabels(w);
  const held = order === 'held';
  out.blocker = await occupyWorker(w, c.id);
  const post = w.rig.plan('analyze', { holdScreen: held });
  await act.kernel(w, 'rect');
  const r = await within(post.answered.p, WAIT_MS, '분석 요청의 답');
  out.K = r.json && r.json.job_id;
  if (r.status !== 202 || !out.K) {
    throw new NotMade('분석 요청이 받아들여지지 않았습니다: ' + r.status);
  }
  if (!held) {
    await within(post.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
    await sleep(300);
  }
  const cmdPath = infoPath(a.id) + (what === 'undo' ? '/undo' : '/remove');
  const cmd = w.rig.plan(what === 'undo' ? 'edit' : 'remove', {});
  if (what === 'undo') {
    await w.page.focus(sel('object-table'));
    await w.page.keyboard.press('Control+z');
  } else {
    await act.remove(w, a.id);
  }
  const cr = await within(cmd.answered.p, WAIT_MS, '그 명령의 답');
  out.cmd = { status: cr.status, code: cr.json && cr.json.error ? cr.json.error.code : null };
  out.cmdAtPress = await sentTo(w, cmdPath);
  out.kAtCmd = (await serverInfo(w, a.id)).pending;
  if (out.kAtCmd !== out.K) {
    throw new NotMade('그 명령이 닿을 때 K 가 서버에서 돌고 있지 않았습니다(보려는 순서가 아님)');
  }
  out.analyzeHeldAtPress = held ? !post.delivered.fired : null;
  if (held) {
    post.toScreen.open();
    await within(post.delivered.p, WAIT_MS, '분석 답을 화면에 줌');
  }
  out.kEnd = await serverJobEnd(w, out.K, 25000);
  await quiet(w);
  await calm(w);
  out.cmdSent = await sentTo(w, cmdPath);
  out.excluded = await excludedLabels(w);
  out.serverExcluded = await serverExcluded(w, a.id);
  out.end = await endOf(w);
  return out;
}

for (const what of ['undo', 'remove']) {
  for (const order of ['held', 'normal']) {
    STEPS.push({ name: 'busy_' + what + '_' + order, group: 'refix7', fn: (ctx) => busyCommand(ctx, what, order) });
  }
}

module.exports = { STEPS: STEPS };

if (require.main === module) {
  main();
}
