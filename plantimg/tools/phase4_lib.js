/* Phase 4 화면 흐름 시험(tools/phase4_e2e.js)과 캡처 도구(tools/phase4_screens.js)가 함께 쓰는 도움 함수입니다
   (docs/PHASE4_PLAN.md 13장 '화면 흐름 확인', docs/DESIGN.md 8장 '확인 방법').

   개발용입니다. 쓰는 사람의 PC 에는 node 가 없어도 됩니다(프로그램은 이 파일을 쓰지 않습니다).
   Playwright 는 전역 설치를 씁니다: NODE_PATH=$(npm root -g) node tools/phase4_screens.js

   규칙
   - 이 파일에는 색 값을 적지 않습니다(tests/unit/test_design_rules.py 가 tools 의 JS 도 봅니다). 화면에서 읽은 색 글은
     tokens.css 의 토큰을 브라우저가 같은 꼴로 바꾼 글과 견줍니다.
   - 기다림은 고정 시간이 아니라 화면의 상태(조건)를 기다립니다. */
'use strict';

const { spawn, spawnSync } = require('child_process');
const fs = require('fs');
const net = require('net');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const URL_LINE = /PLANTIMG_URL (http:\/\/127\.0\.0\.1:\d+\/)/;
const WAIT_MS = 30000;

function loadPlaywright() {
  try {
    return require('playwright');
  } catch (e) {
    return null;
  }
}

/** '--이름 값' 과 '--이름' 꼴의 인자를 읽습니다. 돌려주는 값: {이름: 값 또는 true} */
function parseArgs(argv) {
  const out = {};
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (!arg.startsWith('--')) {
      continue;
    }
    const name = arg.slice(2);
    const next = argv[i + 1];
    if (next !== undefined && !next.startsWith('--')) {
      out[name] = next;
      i += 1;
    } else {
      out[name] = true;
    }
  }
  return out;
}

/** 이 저장소의 파이썬(.venv)을 찾습니다. 없으면 PATH 의 python 입니다. */
function findPython() {
  const candidates = [
    path.join(ROOT, '.venv', 'bin', 'python'),
    path.join(ROOT, '.venv', 'Scripts', 'python.exe'),
  ];
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  return process.platform === 'win32' ? 'python' : 'python3';
}

/** 합성 사진 넷을 만듭니다(tools/phase4_scenes.py). 돌려주는 값: 그 도구가 출력한 경로 모음 */
function makeScenes(python, base) {
  const run = spawnSync(python, [path.join(ROOT, 'tools', 'phase4_scenes.py'), base], {
    cwd: ROOT,
    encoding: 'utf8',
    env: Object.assign({}, process.env, { PYTHONDONTWRITEBYTECODE: '1', PYTHONIOENCODING: 'utf-8' }),
  });
  if (run.status !== 0) {
    throw new Error('합성 사진을 만들지 못했습니다: ' + (run.stderr || run.stdout || run.error));
  }
  return JSON.parse(run.stdout.trim().split('\n').pop());
}

/** 화면 서버를 띄웁니다(--no-browser --port 0). 돌려주는 값: {url, pid, stop()}. 다 쓰면 stop() 을 꼭 부릅니다.
    port 를 주면 그 번호로 띄웁니다(꺼진 프로그램을 같은 주소에 다시 띄워 볼 때만 씁니다. 그 밖에는 주지 않습니다). */
function startServer(python, resultsDir, extraEnv, port) {
  return new Promise((resolve, reject) => {
    fs.mkdirSync(resultsDir, { recursive: true });
    const child = spawn(python, ['-m', 'plantimg.app', '--no-browser', '--port', String(port || 0), '--results',
                                 resultsDir], {
      cwd: ROOT,
      env: Object.assign({}, process.env, { PYTHONDONTWRITEBYTECODE: '1', PYTHONUNBUFFERED: '1',
                                            PYTHONIOENCODING: 'utf-8' }, extraEnv || {}),
    });
    let text = '';
    let done = false;
    const stop = () => new Promise((end) => {
      if (child.exitCode !== null || child.signalCode !== null) {
        end();
        return;
      }
      child.once('exit', () => end());
      child.kill();
      setTimeout(() => {
        try {
          child.kill('SIGKILL');
        } catch (e) {
          // 이미 끝났습니다
        }
      }, 3000).unref();
    });
    const timer = setTimeout(() => {
      if (!done) {
        done = true;
        stop();
        reject(new Error('서버가 30초 안에 뜨지 않았습니다: ' + text));
      }
    }, WAIT_MS);
    const onData = (chunk) => {
      text += chunk.toString();
      const found = text.match(URL_LINE);
      if (found && !done) {
        done = true;
        clearTimeout(timer);
        resolve({ url: found[1], pid: child.pid, stop: stop, output: () => text });
      }
    };
    child.stdout.on('data', onData);
    child.stderr.on('data', onData);
    child.on('exit', (code) => {
      if (!done) {
        done = true;
        clearTimeout(timer);
        reject(new Error('서버가 끝 코드 ' + code + ' 로 끝났습니다: ' + text));
      }
    });
  });
}

// TCP 소켓 상태(/proc/net/tcp 의 st 칸)
const TCP_STATES = {
  '01': 'ESTABLISHED', '02': 'SYN_SENT', '03': 'SYN_RECV', '04': 'FIN_WAIT1', '05': 'FIN_WAIT2', '06': 'TIME_WAIT',
  '07': 'CLOSE', '08': 'CLOSE_WAIT', '09': 'LAST_ACK', '0A': 'LISTEN', '0B': 'CLOSING',
};

/** 그 포트를 쓰는 TCP 소켓(Linux 의 /proc/net/tcp·tcp6 에서 읽음. 그 밖의 운영체제와 읽지 못하면 null).
    포트를 누가 쥐었는지 알리려는 기록입니다(같은 주소에 다시 띄우지 못했을 때, 검증 R-01).
    돌려주는 값: [{local, remote, state, inode, pids}] — pids 는 /proc/<pid>/fd 에서 그 소켓을 찾은 프로세스 번호. */
function portHolders(port) {
  if (process.platform !== 'linux') {
    return null;
  }
  const hexPort = ('0000' + Number(port).toString(16).toUpperCase()).slice(-4);
  const found = [];
  for (const file of ['/proc/net/tcp', '/proc/net/tcp6']) {
    let text;
    try {
      text = fs.readFileSync(file, 'utf8');
    } catch (e) {
      continue;
    }
    for (const line of text.split('\n').slice(1)) {
      const cols = line.trim().split(/\s+/);
      if (cols.length < 10 || !cols[1].endsWith(':' + hexPort)) {
        continue;
      }
      found.push({ local: cols[1], remote: cols[2], state: TCP_STATES[cols[3]] || cols[3], inode: cols[9], pids: [] });
    }
  }
  const wanted = new Map(found.filter((s) => s.inode !== '0').map((s) => ['socket:[' + s.inode + ']', s]));
  if (wanted.size) {
    let pids = [];
    try {
      pids = fs.readdirSync('/proc').filter((name) => /^\d+$/.test(name));
    } catch (e) {
      pids = [];
    }
    for (const pid of pids) {
      let fds = [];
      try {
        fds = fs.readdirSync('/proc/' + pid + '/fd');
      } catch (e) {
        continue;                                    // 끝났거나 볼 수 없는 프로세스
      }
      for (const fd of fds) {
        let link = '';
        try {
          link = fs.readlinkSync('/proc/' + pid + '/fd/' + fd);
        } catch (e) {
          continue;
        }
        const socket = wanted.get(link);
        if (socket && socket.pids.indexOf(Number(pid)) < 0) {
          socket.pids.push(Number(pid));
        }
      }
    }
  }
  return found;
}

/** 127.0.0.1:port 에 지금 붙을 수 있는지(잠깐 듣고 바로 닫아 봄) */
function portFree(port) {
  return new Promise((resolve) => {
    const probe = net.createServer();
    probe.once('error', () => resolve(false));
    probe.listen({ host: '127.0.0.1', port: port, exclusive: true }, () => probe.close(() => resolve(true)));
  });
}

/** 꺼진 서버와 같은 주소(127.0.0.1:port)에 서버를 다시 띄웁니다(검증 R-01, 2026-12-10).
    그 포트를 다른 프로세스가 잠깐 쥐고 있으면 프로그램(find_port)이 다음 빈 포트에 뜨거나, 옆 포트에 떠 있는 다른
    plantimg 를 '이미 떠 있음'으로 알려 주소가 달라집니다. 그러면 이 함수가 띄운 자식 프로세스를 끄고(다른 plantimg 는
    건드리지 않음), 그 포트가 빌 때까지 waitMs 안에서 기다렸다가 다시 띄웁니다(tries 번까지).
    options: {want: 바라는 주소, tries(기본 5), waitMs(기본 2000), attempts: 해 본 기록을 넣을 배열(주면 실패해도 남음),
              onStart(pid): 자식을 띄울 때마다 부름}
    attempts 항목: {url, pid, ms: 처음 띄우기 시작한 뒤의 ms, holders: 주소가 달랐을 때 그 포트를 쥔 소켓(portHolders)}
    돌려주는 값: startServer 의 값(주소가 want 와 같음). 끝까지 다르면 Error(해 본 횟수와 그 포트를 쥔 소켓). */
async function startServerAt(python, resultsDir, extraEnv, port, options) {
  const opts = Object.assign({ tries: 5, waitMs: 2000 }, options || {});
  const attempts = opts.attempts || [];
  const want = opts.want || ('http://127.0.0.1:' + port + '/');
  const started = Date.now();
  for (let k = 0; k < opts.tries; k += 1) {
    const server = await startServer(python, resultsDir, extraEnv, port);
    if (opts.onStart) {
      opts.onStart(server.pid);
    }
    const attempt = { url: server.url, pid: server.pid, ms: Date.now() - started, holders: null };
    attempts.push(attempt);
    if (server.url === want) {
      return server;
    }
    attempt.holders = portHolders(port);
    await server.stop();                       // 다른 포트에 뜬 자식, 또는 '이미 떠 있음'만 알리고 끝난 자식
    if (k + 1 < opts.tries) {
      const until = Date.now() + opts.waitMs;
      while (Date.now() < until && !(await portFree(port))) {
        await new Promise((resolve) => setTimeout(resolve, 100));
      }
    }
  }
  const last = attempts[attempts.length - 1];
  throw new Error('서버를 같은 주소에 다시 띄우지 못했습니다: ' + last.url + ' (바라는 주소 ' + want + '). '
                  + attempts.length + '번 해 봤지만 바라는 포트 ' + port + ' 를 다른 프로세스가 쓰고 있었습니다: '
                  + JSON.stringify(last.holders));
}

function originOf(url) {
  const u = new URL(url);
  return u.protocol + '//' + u.host;
}

/** 쪽(page)을 지켜봅니다: 콘솔 오류·경고, 쪽 오류, 실패한 요청, 400 이상 응답, 이 서버 밖으로 나간 요청.
    미리 알린 것(expect)은 expected 에, 나머지는 unexpected 에 모읍니다. */
class Watch {
  constructor(page, baseUrl) {
    this.origin = originOf(baseUrl);
    this.requests = 0;
    this.tiles = [];              // 타일 응답의 상태 번호
    this.external = [];           // 이 서버 밖으로 나간 요청 주소
    this.unexpected = [];         // {kind, text}
    this.expected = [];           // {kind, text}
    this.expectations = [];       // {status, method, pattern, left}
    this.offline = false;         // 서버를 끈 뒤: 닿지 못한 요청은 기대한 것입니다
    this.inflight = 0;            // 답을 기다리는 요청 수(= waitingReqs 의 크기)
    this.withToken = 0;           // 토큰 머리글을 붙여 보낸 POST·PUT 요청 수
    this.noToken = [];            // 토큰 머리글 없이 나간 POST·PUT 요청(있으면 안 됩니다. 검증 P-07)
    // 답을 기다리는 요청과, 새로 고침으로 문서가 바뀌어 셈에서 뺀 옛 문서의 GET(2026-12-20, tools/watch_reload_check.js).
    // 이 컨테이너의 Playwright 1.63 + Chromium 에서는 답을 받기 전에 page.reload() 로 끊긴 요청에 끝·실패 사건이 오지
    // 않습니다. 그래서 주 프레임이 새 문서로 바뀌면(그 앞에 문서 요청이 있었던 framenavigated) 옛 문서가 보낸 GET·HEAD 는
    // 셈에서 빼고 orphaned 에 적습니다. 그 밖의 요청(POST 등)은 서버 쪽 효과가 있을 수 있으므로 그대로 셉니다.
    this.waitingReqs = new Map();     // Request → {text, doc}
    this.orphaned = [];           // '방법 경로' 글
    this.doc = 0;                 // 주 프레임 문서 번호(새 문서가 뜰 때마다 1 씩)
    this.docRequested = false;    // 주 프레임의 문서 요청이 나갔고 아직 그 문서가 뜨지 않음
    page.on('framenavigated', (frame) => {
      if (frame !== page.mainFrame() || !this.docRequested) {
        return;                   // 같은 문서 안의 이동(주소 # 등)은 문서가 바뀐 것이 아닙니다
      }
      this.docRequested = false;
      const old = this.doc;
      this.doc += 1;
      for (const [req, item] of this.waitingReqs) {
        if (item.doc <= old && !req.isNavigationRequest() && (req.method() === 'GET' || req.method() === 'HEAD')) {
          this.waitingReqs.delete(req);
          this.orphaned.push(item.text);
        }
      }
      this.inflight = this.waitingReqs.size;
    });
    page.on('request', (req) => {
      const url = req.url();
      this.requests += 1;
      if (req.isNavigationRequest() && req.frame() === page.mainFrame()) {
        this.docRequested = true;
      }
      this.waitingReqs.set(req, { text: req.method() + ' ' + this.pathOf(url), doc: this.doc });
      this.inflight = this.waitingReqs.size;
      if (req.method() !== 'GET' && url.startsWith(this.origin + '/api/')) {
        if (req.headers()['x-plantimg-token']) {
          this.withToken += 1;
        } else {
          this.noToken.push(req.method() + ' ' + this.pathOf(url));
        }
      }
      if (!url.startsWith(this.origin + '/') && !/^(data|blob|about):/.test(url)) {
        this.external.push(url);
      }
    });
    page.on('requestfinished', (req) => {
      this.waitingReqs.delete(req);   // 셈에서 이미 뺀 옛 문서의 GET 이면 아무것도 바뀌지 않습니다
      this.inflight = this.waitingReqs.size;
    });
    page.on('response', (res) => {
      const url = res.url();
      const status = res.status();
      if (/\/tiles\/\d+\/\d+_\d+\.jpg/.test(url)) {
        this.tiles.push(status);
      }
      if (status >= 400) {
        const text = status + ' ' + res.request().method() + ' ' + this.pathOf(url);
        this.note('http', text, this.take(status, res.request().method(), url));
      }
    });
    page.on('requestfailed', (req) => {
      this.waitingReqs.delete(req);
      this.inflight = this.waitingReqs.size;
      const failure = req.failure();
      const text = req.method() + ' ' + this.pathOf(req.url()) + ' ' + (failure ? failure.errorText : '');
      this.note('requestfailed', text, this.offline);
    });
    page.on('console', (msg) => {
      const type = msg.type();
      if (type !== 'error' && type !== 'warning') {
        return;
      }
      const where = msg.location() && msg.location().url ? msg.location().url : '';
      const text = type + ': ' + msg.text() + (where ? ' @ ' + this.pathOf(where) : '');
      // 브라우저는 400 이상 응답과 닿지 못한 요청을 콘솔 오류로도 적습니다. 미리 알린 것이면 기대한 것으로 셉니다.
      const resource = /Failed to load resource/.test(msg.text());
      const known = resource && (this.offline || this.matchesConsumed(where));
      this.note('console', text, known);
    });
    page.on('pageerror', (err) => {
      this.note('pageerror', String((err && err.stack) || err), false);
    });
  }

  pathOf(url) {
    return url.startsWith(this.origin) ? url.slice(this.origin.length) : url;
  }

  /** 답을 기다리는 요청의 '방법 경로' 글 목록(가라앉지 않을 때 무엇을 기다리는지 알리려고 씁니다). */
  waitingList() {
    return Array.from(this.waitingReqs.values(), (item) => item.text);
  }

  note(kind, text, expected) {
    (expected ? this.expected : this.unexpected).push({ kind: kind, text: text });
  }

  /** 다음에 올 400 이상 응답을 미리 알립니다. pattern 은 주소 경로에 맞출 정규식입니다. */
  expect(status, method, pattern, times) {
    this.expectations.push({ status: status, method: method, pattern: pattern, left: times || 1, used: [] });
  }

  /** 몇 번 올지 모르는 400 이상 응답을 허락합니다(시험이 일부러 막은 타일 등). 오지 않아도 pending 에 넣지 않습니다. */
  allow(status, method, pattern) {
    this.expectations.push({ status: status, method: method, pattern: pattern, left: Infinity, used: [], open: true });
  }

  take(status, method, url) {
    const pathText = this.pathOf(url);
    for (const item of this.expectations) {
      if (item.left > 0 && item.status === status && item.method === method && item.pattern.test(pathText)) {
        item.left -= 1;
        item.used.push(url);
        return true;
      }
    }
    return false;
  }

  matchesConsumed(url) {
    return this.expectations.some((item) => item.used.indexOf(url) >= 0);
  }

  /** 알렸는데 오지 않은 응답 */
  pending() {
    return this.expectations.filter((item) => item.left > 0 && !item.open)
      .map((item) => item.status + ' ' + item.method + ' ' + String(item.pattern));
  }

  summary() {
    return {
      requests: this.requests,
      tiles: this.tiles.length,
      tiles_ok: this.tiles.filter((s) => s === 200).length,
      external: this.external.slice(),
      withToken: this.withToken,
      noToken: this.noToken.slice(),
      unexpected: this.unexpected.slice(),
      expected: this.expected.slice(),
      pending: this.pending(),
    };
  }
}

// ---------------------------------------------------------------------------
// 화면을 다루는 작은 함수(조건을 기다립니다)
// ---------------------------------------------------------------------------

function sel(id) {
  return '[id="' + id + '"]';
}

/** 화면이 한가해질 때까지(읽기·분석·편집·내보내기 요청이 모두 끝남) 기다립니다. */
async function waitIdle(page, timeout) {
  await page.waitForFunction(() => {
    const app = window.PlantimgApp;
    if (!app) {
      return false;
    }
    const st = app.getState();
    return st.busy.length === 0 && !st.loading && document.body.dataset.analyzing !== 'true';
  }, null, { timeout: timeout || WAIT_MS });
}

/** 화면이 가라앉을 때까지 기다립니다: 한가하고, 답을 기다리는 요청이 없고, 움직임(전환 효과)이 끝남.
    동작 하나를 한 뒤 화면을 읽기 전에 부릅니다. */
async function settle(page, watch, timeout) {
  const limit = Date.now() + (timeout || WAIT_MS);
  for (;;) {
    await waitIdle(page, timeout);
    const calm = await page.evaluate(() => new Promise((resolve) => {
      requestAnimationFrame(() => requestAnimationFrame(() => {
        const st = window.PlantimgApp.getState();
        const moving = document.getAnimations().some((a) => a.playState === 'running');
        resolve(st.busy.length === 0 && !st.loading && document.body.dataset.analyzing !== 'true' && !moving);
      }));
    }));
    if (calm && (!watch || watch.inflight <= 0)) {
      return;
    }
    if (Date.now() > limit) {
      const waiting = watch && typeof watch.waitingList === 'function' ? watch.waitingList() : [];
      throw new Error('화면이 가라앉지 않았습니다(답을 기다리는 요청 ' + (watch ? watch.inflight : '?') + '개'
        + (waiting.length ? ': ' + waiting.slice(0, 5).join(', ') : '') + ').');
    }
    await page.waitForTimeout(30);
  }
}

/** 사진이 다 그려질 때까지(받는 타일이 없음) 기다립니다. */
async function waitTiles(page, timeout) {
  await page.waitForFunction(() => {
    const viewer = window.PlantimgApp && window.PlantimgApp.getViewer();
    if (!viewer) {
      return false;
    }
    const st = viewer.getState();
    return st.imageWidth > 0 && st.pendingTiles === 0 && !st.animating;
  }, null, { timeout: timeout || WAIT_MS });
}

async function openPage(page, url) {
  await page.goto(url);
  await page.waitForFunction(() => Boolean(window.PlantimgApp) && document.fonts.status === 'loaded');
  await waitIdle(page);
}

/** 경로 입력칸에 글을 붙여 넣고 Enter 를 누릅니다(키보드로 하는 것과 같습니다). */
async function pastePath(page, inputId, text) {
  await page.focus(sel(inputId));
  await page.keyboard.insertText(text);
  await page.keyboard.press('Enter');
}

/** 지금 사진이 그 상태(ready·analyzed 등)가 되고 화면이 한가해질 때까지 기다립니다. */
async function waitStatus(page, status, timeout) {
  await page.waitForFunction((want) => document.body.dataset.status === want, status,
    { timeout: timeout || WAIT_MS });
  await waitIdle(page, timeout);
}

async function waitRows(page, n, timeout) {
  await page.waitForFunction((want) => {
    const st = window.PlantimgApp.getState();
    return st.rows === want && st.busy.length === 0 && document.body.dataset.analyzing !== 'true'
      && document.querySelectorAll('[id="object-table-body"] tr').length === want;
  }, n, { timeout: timeout || WAIT_MS });
}

/** 물체 번호의 번호 자리(anchor)가 화면의 어디인지(쪽 기준 CSS px) */
async function objectPoint(page, label) {
  return page.evaluate(async (want) => {
    const app = window.PlantimgApp;
    const id = app.getState().currentId;
    const response = await fetch('/api/images/' + encodeURIComponent(id) + '/result', { cache: 'no-store' });
    const result = await response.json();
    const row = result.rows.find((r) => r.label === want);
    const viewer = app.getViewer();
    const box = document.getElementById('photo-view').getBoundingClientRect();
    const at = viewer.imageToScreen(row.anchor[0], row.anchor[1]);
    return { x: box.left + at[0], y: box.top + at[1] };
  }, label);
}

/** 화면에 보이는 것을 글로 모읍니다(시험이 견줄 값). */
async function snapshot(page) {
  return page.evaluate(() => {
    const byId = (id) => document.getElementById(id);
    const shown = (node) => Boolean(node) && !node.hidden && node.getClientRects().length > 0;
    const text = (id) => (shown(byId(id)) ? byId(id).innerText.replace(/\s+/g, ' ').trim() : '');
    const app = window.PlantimgApp.getState();
    const viewer = window.PlantimgApp.getViewer();
    const rows = Array.from(document.querySelectorAll('[id="object-table-body"] tr'));
    return {
      view: document.body.dataset.view,
      status: document.body.dataset.status,
      app: app,
      viewerSelection: viewer ? viewer.getState().selection.slice().sort((a, b) => a - b) : null,
      zoom: viewer ? viewer.getZoom() : null,
      focus: document.activeElement ? document.activeElement.id : '',
      primary: Array.from(document.querySelectorAll('.is-primary')).filter(shown).map((n) => n.id),
      emptyTitle: shown(document.querySelector('.empty-title')) ? document.querySelector('.empty-title').innerText : '',
      chip: text('scale-chip'),
      tableMessage: text('table-message'),
      tableCount: text('table-count'),
      tableDimmed: byId('table-scroll').classList.contains('is-dimmed'),     // 표가 흐린지(다시 분석이 필요한 결과)
      head: Array.from(document.querySelectorAll('[id="object-table-head"] th'))
        .map((th) => th.innerText.replace(/\s+/g, ' ').trim()),
      rowCount: rows.length,
      order: rows.map((tr) => Number(tr.dataset.label)),
      // 표의 칸에 적힌 글(행마다, 보이는 순서). 시험이 엔진으로 다시 잰 값을 자릿수만 맞춰 견줍니다.
      cells: rows.map((tr) => Array.from(tr.cells).map((td) => td.textContent)),
      headTitles: Array.from(document.querySelectorAll('[id="object-table-head"] .th-button')).map((b) => b.title),
      definition: (document.querySelector('[id="definition-control"] .seg[aria-checked="true"]') || { dataset: {} })
        .dataset.value || '',
      liveStatus: byId('live-status').textContent,
      rulerGuide: text('ruler-guide'),
      minAreaValue: byId('min-area-input').value,
      minAreaUnit: text('min-area-unit'),
      minAreaRemoved: text('min-area-removed'),
      manualValue: byId('manual-input').value,
      manualHelp: text('manual-help'),
      manualPending: text('manual-pending'),
      stageMessage: text('stage-message'),
      emptyNote: text('empty-note'),
      disabled: ['analyze-button', 'export-button', 'undo-button', 'redo-button', 'exclude-button', 'include-button',
                 'split-toggle', 'min-area-input', 'dpi-input', 'settings-reset-button', 'ruler-apply-button']
        .filter((id) => byId(id).disabled),
      selectedRows: rows.filter((tr) => tr.getAttribute('aria-selected') === 'true').map((tr) => Number(tr.dataset.label)),
      excludedRows: rows.filter((tr) => tr.classList.contains('is-excluded')).map((tr) => Number(tr.dataset.label)),
      notes: rows.map((tr) => [Number(tr.dataset.label), tr.querySelector('.col-note').textContent])
        .filter((pair) => pair[1] !== ''),
      summary: text('summary-line'),
      notices: Array.from(document.querySelectorAll('[id="notice-list"] .notice')).filter(shown).map((n) => ({
        kind: n.dataset.kind || '', code: n.dataset.code || '', source: n.dataset.source || '',
        error: n.classList.contains('is-error'), text: n.innerText.replace(/\s+/g, ' ').trim(),
        buttons: Array.from(n.querySelectorAll('.notice-action button')).map((b) => b.getAttribute('aria-label')
          || b.textContent.trim()),
      })),
      scaleNotices: Array.from(document.querySelectorAll('[id="scale-warnings"] .notice')).filter(shown)
        .map((n) => n.innerText.replace(/\s+/g, ' ').trim()),
      scaleValue: text('scale-value'),
      scaleSource: text('scale-source'),
      scaleFileLine: text('scale-file-line'),
      scaleError: text('scale-error'),
      toast: text('toast-box'),
      alert: text('connection-alert'),
      undoTitle: byId('undo-button').title,
      undoDisabled: byId('undo-button').disabled,
      redoTitle: byId('redo-button').title,
      redoDisabled: byId('redo-button').disabled,
      exportName: text('export-folder-name'),
      exportCount: text('export-file-count'),
      exportPath: text('export-folder-path'),
      revealShown: shown(byId('reveal-button')),
      // status 는 서버가 준 상태, shown 은 목록에 보이는 상태입니다(보내지 않은 설정이 있으면 'stale'. 검증 R2-02).
      // words 는 화면 낭독기가 읽는 글, mark 는 상태 기호의 클래스, remove 는 [목록에서 빼기] 버튼의 이름입니다(검증 U-09).
      files: Array.from(document.querySelectorAll('.file-item')).map((n) => ({
        id: n.dataset.imageId, name: n.querySelector('.file-name').textContent, status: n.dataset.status,
        current: n.getAttribute('aria-selected') === 'true',
        shown: n.dataset.shownStatus || '', title: n.title,
        words: (n.querySelector('.visually-hidden') || { textContent: '' }).textContent,
        mark: (n.querySelector('.file-mark') || { className: '' }).className,
        remove: (n.parentElement.querySelector('.file-remove') || { getAttribute: () => '' }).getAttribute('aria-label'),
      })),
      // 도구 막대의 '주의 N'(넓은 창)과 [설정] 버튼의 글(좁은 창). 보이지 않으면 빈 글입니다(검증 D-03).
      noticeCounter: text('notice-counter'),
      settingsToggle: text('inspector-toggle'),
      noticeTotal: document.body.dataset.notices || '',
      split: byId('split-toggle').getAttribute('aria-checked'),
      method: (document.querySelector('[id="method-control"] .seg[aria-checked="true"]') || { dataset: {} }).dataset.value || '',
    };
  });
}

// ---------------------------------------------------------------------------
// 사진 보기의 캔버스를 픽셀로 잽니다(검증 P-02·D-07). 색 값은 적지 않고 화면에서 읽은 토큰과 견줍니다.
// ---------------------------------------------------------------------------

/* 캔버스의 한 조각을 읽는 함수(쪽 안에서 씁니다). 사진 보기의 캔버스에서 바로 읽지 않고 따로 만든 캔버스에 옮겨 그린 뒤
   읽습니다. 바로 읽으면 브라우저가 그 캔버스의 그리는 방식을 바꾸고 콘솔에 경고를 적습니다. */
const READ_PIXELS = `(canvas, x, y, w, h) => {
  const copy = document.createElement('canvas');
  copy.width = w;
  copy.height = h;
  const ctx = copy.getContext('2d', { willReadFrequently: true });
  ctx.drawImage(canvas, x, y, w, h, 0, 0, w, h);
  return ctx.getImageData(0, 0, w, h).data;
}`;

/** 쪽 안에서 돌 함수 fn(arg, read) 에 위의 픽셀 읽기 함수를 붙여 page.evaluate 에 넘길 함수로 만듭니다. */
function withRead(fn) {
  return new Function('arg', 'const read = ' + READ_PIXELS + ';\nreturn (' + fn.toString() + ')(arg, read);');
}

/** 사진 보기가 그리기를 마칠 때까지(움직임 없음, 받는 타일 없음, 그릴 것이 남지 않음) 기다립니다. */
async function waitViewerIdle(page, timeout) {
  await page.waitForFunction(() => {
    const viewer = window.PlantimgApp && window.PlantimgApp.getViewer();
    return Boolean(viewer) && viewer.getState().idle;
  }, null, { timeout: timeout || WAIT_MS });
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
}

/** 두 캔버스의 크기와 칠해진 픽셀 수. 돌려주는 값:
    {dpr, css: [가로, 세로](사진 보기 칸의 CSS px), tiles: [width, height], overlay: [width, height],
     overlayPainted: 윤곽 캔버스에서 투명하지 않은 픽셀 수, tilesPainted: 타일 캔버스에서 투명하지 않은 픽셀 수} */
async function canvasInfo(page) {
  await waitViewerIdle(page);
  return page.evaluate(withRead((arg, read) => {
    const box = document.getElementById('photo-view');
    const count = (canvas) => {
      const data = read(canvas, 0, 0, canvas.width, canvas.height);
      let n = 0;
      for (let i = 3; i < data.length; i += 4) {
        if (data[i] > 0) {
          n += 1;
        }
      }
      return n;
    };
    const tiles = box.querySelector('canvas[data-layer="tiles"]');
    const overlay = box.querySelector('canvas[data-layer="overlay"]');
    const rect = box.getBoundingClientRect();
    return {
      dpr: window.devicePixelRatio, viewerDpr: window.PlantimgApp.getViewer().getState().devicePixelRatio,
      css: [box.clientWidth, box.clientHeight], rect: [rect.width, rect.height],
      tiles: [tiles.width, tiles.height], overlay: [overlay.width, overlay.height],
      overlayPainted: count(overlay), tilesPainted: count(tiles),
    };
  }), null);
}

/** 왼쪽 끝이 가장 긴 세로 직선인 물체를 찾습니다(윤곽 2진 자료를 풀어서 봅니다).
    돌려주는 값: {label, x, y, length}: 그 직선의 x(사진 px, 픽셀 경계)와 가운데 y, 길이. 직선의 왼쪽이 물체 밖입니다. */
async function leftEdge(page, minLength) {
  return page.evaluate(async (need) => {
    const id = window.PlantimgApp.getState().currentId;
    const response = await fetch('/api/images/' + encodeURIComponent(id) + '/outlines', { cache: 'no-store' });
    const map = window.PlantimgViewer.decodeOutlines(await response.arrayBuffer());
    let best = null;
    map.forEach((poly, label) => {
      const n = poly.xs.length;
      let minX = Infinity;
      for (let i = 0; i < n; i += 1) {
        minX = Math.min(minX, poly.xs[i]);
      }
      // 가장 왼쪽 x 에 놓인 꼭짓점들의 y 범위(왼쪽 끝은 볼록해서 한 토막입니다)
      let y0 = Infinity;
      let y1 = -Infinity;
      for (let i = 0; i < n; i += 1) {
        if (poly.xs[i] === minX) {
          y0 = Math.min(y0, poly.ys[i]);
          y1 = Math.max(y1, poly.ys[i]);
        }
      }
      const length = y1 - y0;
      if (length >= need && (!best || length > best.length)) {
        best = { label: label, x: minX, y: (y0 + y1) / 2, length: length };
      }
    });
    return best;
  }, minLength || 8);
}

/** 물체 하나를 주어진 배율로 화면 가운데에 둡니다(움직임 없이). 윤곽 픽셀을 재기 전에 부릅니다. */
async function showObject(page, label, zoom) {
  await page.evaluate(([name, z]) => {
    const viewer = window.PlantimgApp.getViewer();
    viewer.zoomTo(z, { animate: false });
    viewer.centerOn(name, { animate: false });
  }, [label, zoom]);
  await waitViewerIdle(page);
}

/** 사진 좌표 (ix, iy) 를 지나는 가로 한 줄에서 윤곽 캔버스의 픽셀을 읽습니다(기기 픽셀).
    돌려주는 값: {edge: 그 x 의 기기 픽셀 좌표, list: [[r, g, b, a] …](edge 왼쪽 n 개 + 오른쪽 n 개), n}
    list[n - 1] 이 경계 바로 왼쪽(물체 밖), list[n] 이 경계 바로 오른쪽(물체 안) 픽셀입니다. */
async function crossSection(page, ix, iy, n) {
  await waitViewerIdle(page);
  return page.evaluate(withRead(([x, y, half], read) => {
    const viewer = window.PlantimgApp.getViewer();
    const dpr = viewer.getState().devicePixelRatio;
    const at = viewer.imageToScreen(x, y);
    const edge = at[0] * dpr;
    const canvas = document.getElementById('photo-view').querySelector('canvas[data-layer="overlay"]');
    const start = Math.round(edge) - half;
    const data = read(canvas, start, Math.round(at[1] * dpr), 2 * half, 1);
    const list = [];
    for (let i = 0; i < 2 * half; i += 1) {
      list.push([data[4 * i], data[4 * i + 1], data[4 * i + 2], data[4 * i + 3]]);
    }
    return { edge: edge, start: start, n: half, zoom: viewer.getZoom(), dpr: dpr, list: list };
  }), [ix, iy, n || 6]);
}

/** tokens.css 의 사진 위 표시 색을 브라우저가 푼 [r, g, b] 로 읽습니다(시험이 픽셀과 견줍니다). */
async function photoTokens(page) {
  return page.evaluate(() => {
    const out = {};
    const probe = document.createElement('span');
    document.body.append(probe);
    for (const name of ['--photo-outline', '--photo-outline-outer', '--photo-selected', '--photo-selected-outer',
                        '--photo-dash-light', '--photo-dash-dark']) {
      probe.style.color = 'var(' + name + ')';
      out[name] = (getComputedStyle(probe).color.match(/[0-9.]+/g) || []).slice(0, 3).map(Number);
    }
    probe.remove();
    return out;
  });
}

/** 타일 캔버스에서 사진이 그려진 곳의 오른쪽·아래 끝(기기 픽셀)과, 좌표 셈(imageToScreen)이 말하는 끝.
    사진이 캔버스에 보이는 범위의 가운데 가로줄·세로줄에서 마지막으로 칠해진 픽셀의 다음 자리를 끝으로 봅니다
    (크게 확대해 사진의 왼쪽·위가 캔버스 밖에 있어도 잴 수 있습니다. 오른쪽·아래 끝은 캔버스 안에 있어야 합니다).
    돌려주는 값: {drawn: [오른쪽, 아래], expect: [오른쪽, 아래], dpr, zoom, canvas: [width, height]} */
async function photoExtent(page) {
  await waitViewerIdle(page);
  return page.evaluate(withRead((arg, read) => {
    const viewer = window.PlantimgApp.getViewer();
    const st = viewer.getState();
    const dpr = st.devicePixelRatio;
    const canvas = document.getElementById('photo-view').querySelector('canvas[data-layer="tiles"]');
    const a = viewer.imageToScreen(0, 0);
    const b = viewer.imageToScreen(st.imageWidth, st.imageHeight);
    const middle = (from, to, size) => Math.round((Math.max(from * dpr, 0) + Math.min(to * dpr, size)) / 2);
    const midX = middle(a[0], b[0], canvas.width);
    const midY = middle(a[1], b[1], canvas.height);
    const row = read(canvas, 0, midY, canvas.width, 1);
    const col = read(canvas, midX, 0, 1, canvas.height);
    const last = (data) => {
      for (let i = data.length / 4 - 1; i >= 0; i -= 1) {
        if (data[4 * i + 3] > 0) {
          return i + 1;
        }
      }
      return 0;
    };
    return { drawn: [last(row), last(col)], expect: [b[0] * dpr, b[1] * dpr], dpr: dpr, zoom: st.zoom,
             canvas: [canvas.width, canvas.height] };
  }), null);
}

// ---------------------------------------------------------------------------
// DESIGN 8장의 확인 방법 가운데 화면에서 잴 수 있는 것
// ---------------------------------------------------------------------------

/** 지금 화면을 잽니다. 돌려주는 값은 designAudit 의 설명을 보십시오. 쪽 안에서 돕니다. */
function auditInPage() {
  const numbers = (textValue) => (String(textValue).match(/-?\d*\.?\d+(?:e-?\d+)?/g) || []).map(Number);
  const alphaOf = (colour) => {
    const n = numbers(colour);
    return n.length >= 4 ? n[3] : 1;
  };
  const probe = document.createElement('span');
  probe.style.position = 'absolute';
  probe.style.visibility = 'hidden';
  document.body.append(probe);
  const rootStyle = getComputedStyle(document.documentElement);
  const tokens = {};
  const names = new Set();
  for (const sheet of Array.from(document.styleSheets)) {
    if (!sheet.href || sheet.href.indexOf('tokens.css') < 0) {
      continue;
    }
    const walk = (rules) => {
      for (const rule of Array.from(rules)) {
        if (rule.cssRules && rule.cssRules.length) {
          walk(rule.cssRules);
        }
        if (rule.style) {
          for (const prop of Array.from(rule.style)) {
            if (prop.startsWith('--')) {
              names.add(prop);
            }
          }
        }
      }
    };
    walk(sheet.cssRules);
  }
  const allowed = new Map();        // 브라우저가 돌려주는 색 글 → 토큰 이름
  for (const name of names) {
    const raw = rootStyle.getPropertyValue(name).trim();
    if (CSS.supports('color', raw)) {
      probe.style.color = '';
      probe.style.color = 'var(' + name + ')';
      const value = getComputedStyle(probe).color;
      tokens[name] = value;
      if (name.indexOf('--photo') === 0) {
        continue;          // 사진 위 표시용 토큰은 캔버스에서만 씁니다. 화면 틀의 색으로는 치지 않습니다.
      }
      // 값이 같은 토큰이 여럿이면 이름을 모두 적습니다(예: 흰색은 --bg, --on-accent, --on-band)
      allowed.set(value, allowed.has(value) ? allowed.get(value) + ' ' + name : name);
    } else if (name.indexOf('shadow') >= 0) {
      probe.style.boxShadow = 'var(' + name + ')';
      const shadow = getComputedStyle(probe).boxShadow;
      const found = shadow.match(/^[a-z]+\([^)]*\)/);
      if (found && !allowed.has(found[0])) {
        allowed.set(found[0], name);
      }
      probe.style.boxShadow = '';
    }
  }
  probe.remove();

  const visible = (node) => {
    if (!node.getClientRects().length) {
      return false;
    }
    const style = getComputedStyle(node);
    if (style.visibility !== 'visible' || Number(style.opacity) === 0) {
      return false;
    }
    const box = node.getBoundingClientRect();
    return box.width > 0 && box.height > 0 && box.bottom > 0 && box.right > 0
      && box.top < window.innerHeight && box.left < window.innerWidth;
  };
  const hasOwnText = (node) => Array.from(node.childNodes)
    .some((child) => child.nodeType === 3 && child.textContent.trim() !== '');
  const describe = (node) => {
    let textValue = node.tagName.toLowerCase();
    if (node.id) {
      textValue += '[id=' + node.id + ']';
    } else if (node.className && typeof node.className === 'string') {
      textValue += '.' + node.className.trim().split(/\s+/).join('.');
    }
    return textValue;
  };
  const luminance = (rgb) => {
    const f = (v) => {
      const c = v / 255;
      return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
    };
    return 0.2126 * f(rgb[0]) + 0.7152 * f(rgb[1]) + 0.0722 * f(rgb[2]);
  };
  const contrast = (a, b) => {
    const la = luminance(a);
    const lb = luminance(b);
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
  };
  /** 그 요소 뒤에 실제로 깔린 바탕색(불투명한 조상까지 올라가며 겹칩니다) */
  const backdrop = (node) => {
    const layers = [];
    for (let at = node; at && at.nodeType === 1; at = at.parentElement) {
      const colour = getComputedStyle(at).backgroundColor;
      const n = numbers(colour);
      const alpha = alphaOf(colour);
      if (alpha > 0) {
        layers.push([n[0], n[1], n[2], alpha]);
        if (alpha >= 1) {
          break;
        }
      }
    }
    let out = null;
    for (let i = layers.length - 1; i >= 0; i -= 1) {
      const layer = layers[i];
      if (out === null || layer[3] >= 1) {
        out = [layer[0], layer[1], layer[2]];
      } else {
        out = [0, 1, 2].map((k) => layer[k] * layer[3] + out[k] * (1 - layer[3]));
      }
    }
    return out;
  };

  const used = new Map();            // 색 글 → 쓰인 곳 예
  const offToken = [];
  const useColour = (colour, node, what) => {
    if (!colour || alphaOf(colour) === 0) {
      return;
    }
    if (!used.has(colour)) {
      used.set(colour, describe(node) + ' ' + what);
    }
    if (!allowed.has(colour)) {
      offToken.push({ colour: colour, where: describe(node), what: what });
    }
  };
  const textChecks = [];
  const gradients = [];
  const textShadows = [];
  const valueBoxes = [];
  const italics = [];
  const smallFonts = [];
  const fontFamilies = new Map();
  const fontWeights = new Map();
  const clipped = [];
  const wrapped = [];
  const filled = [];
  const accentFill = tokens['--accent-fill'];
  const photo = document.getElementById('photo-view');
  for (const node of Array.from(document.body.querySelectorAll('*'))) {
    if (node.tagName === 'CANVAS' || node.tagName === 'SCRIPT' || (photo && photo.contains(node) && node !== photo)) {
      continue;
    }
    if (!visible(node)) {
      continue;
    }
    const style = getComputedStyle(node);
    // 잰 색(표본색 칩, Phase 5 DESIGN_P5 5장 '잰 색')은 토큰이 아니라 자료입니다. data-measured-color 가 붙은 요소와 그 안
    // (SVG 칩의 네모)의 바탕색 하나만 토큰 검사에서 뺍니다. 테두리·글자색은 그대로 봅니다.
    if (!node.closest('[data-measured-color]')) {
      useColour(style.backgroundColor, node, 'background');
    }
    if (style.backgroundImage.indexOf('gradient') >= 0) {
      gradients.push(describe(node));
    }
    if (style.textShadow !== 'none') {
      textShadows.push(describe(node));
    }
    if (node.matches('.value-item, .value-row, .pair, .notice-counter:not(:hover)')) {
      // 값 몇 개는 상자·칩에 넣지 않습니다(DESIGN 1장·6장): 바탕도 테두리도 없어야 합니다.
      // 도구 막대의 '주의 N'도 글자만입니다(검증 D-03). 마우스를 올린 동안의 바탕색(옆의 축척 글과 같음)은 보지 않습니다.
      const edges = ['Top', 'Right', 'Bottom', 'Left']
        .some((side) => parseFloat(style['border' + side + 'Width']) > 0 && style['border' + side + 'Style'] !== 'none');
      if (alphaOf(style.backgroundColor) > 0 || edges || style.boxShadow !== 'none') {
        valueBoxes.push(describe(node));
      }
    }
    for (const side of ['Top', 'Right', 'Bottom', 'Left']) {
      if (parseFloat(style['border' + side + 'Width']) > 0 && style['border' + side + 'Style'] !== 'none') {
        useColour(style['border' + side + 'Color'], node, 'border');
      }
    }
    if (style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0) {
      useColour(style.outlineColor, node, 'outline');
    }
    if (style.boxShadow && style.boxShadow !== 'none') {
      const found = style.boxShadow.match(/[a-z]+\([^)]*\)/g) || [];
      found.forEach((colour) => useColour(colour, node, 'shadow'));
    }
    const field = node.tagName === 'INPUT' || node.tagName === 'TEXTAREA';
    if (hasOwnText(node) || field) {
      useColour(style.color, node, 'text');
      const family = style.fontFamily.split(',')[0].trim().replace(/["']/g, '');
      fontFamilies.set(family, (fontFamilies.get(family) || 0) + 1);
      fontWeights.set(style.fontWeight, (fontWeights.get(style.fontWeight) || 0) + 1);
      if (style.fontStyle !== 'normal') {
        italics.push(describe(node));
      }
      const size = parseFloat(style.fontSize);
      if (size < 11) {
        smallFonts.push(describe(node) + ' ' + size);
      }
      // 비활성 글자(DESIGN 6장 '비활성': --text-tertiary)는 대비 기준에서 뺍니다: 못 쓰는 버튼과, 표에서 뺀 물체의 행,
      // 잠긴 토글의 이름·'켬/끔' 글자(토글 단추 옆에 있는 글. Phase 8 P8-02)
      const disabled = node.matches(':disabled, [aria-disabled="true"]')
        || Boolean(node.closest(':disabled, [aria-disabled="true"], tr.is-excluded'))
        || node.matches('.toggle-row:has(.toggle:disabled) :is(.toggle-name, .toggle-state)');
      if (hasOwnText(node)) {
        const back = backdrop(node);
        const fore = numbers(style.color);
        if (back && fore.length >= 3) {
          const large = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700);
          textChecks.push({
            where: describe(node), text: node.textContent.trim().slice(0, 24), ratio: contrast(fore, back),
            need: large ? 3 : 4.5, disabled: disabled, colour: style.color, token: allowed.get(style.color) || '',
            size: size,
          });
        }
      }
    }
    // 마우스를 올리거나 누른 채운 버튼(--accent-pressed)도 채운 버튼으로 셉니다
    const teal = style.backgroundColor === accentFill || style.backgroundColor === tokens['--accent-pressed'];
    if (node.tagName === 'BUTTON' && teal && node.getAttribute('role') !== 'switch') {
      filled.push(node.id || describe(node));
    }
    const mustFit = node.matches('button, th, .th-name, .value-item, .small-head, .section-head, .file-name, .chip-value');
    if (mustFit && node.scrollWidth > node.clientWidth + 1 && style.overflow !== 'visible'
        && !node.matches('.file-name, .path-text')) {
      clipped.push(describe(node) + ' ' + node.scrollWidth + '>' + node.clientWidth);
    }
    // 버튼·작은 제목·개수 글이 감싼 칸 밖으로 밀려 잘렸는지(칸이 overflow: hidden 일 때). 굴릴 수 있는 칸 안은 보지 않습니다.
    if (node.matches('button, .small-head, .section-head, .table-count, .zoom-readout, .scale-chip')) {
      const box = node.getBoundingClientRect();
      for (let up = node.parentElement; up && up !== document.body; up = up.parentElement) {
        const upStyle = getComputedStyle(up);
        const flows = [upStyle.overflowX, upStyle.overflowY];
        if (flows.indexOf('auto') >= 0 || flows.indexOf('scroll') >= 0) {
          break;
        }
        if (flows.indexOf('hidden') >= 0 || flows.indexOf('clip') >= 0) {
          const frame = up.getBoundingClientRect();
          if (box.right > frame.right + 1 || box.left < frame.left - 1 || box.bottom > frame.bottom + 1
              || box.top < frame.top - 1) {
            clipped.push(describe(node) + ' 가 ' + describe(up) + ' 밖으로 밀려 잘림');
            break;
          }
        }
      }
    }
    // 한 줄이어야 하는 글(버튼, 작은 제목, 개수)이 여러 줄로 꺾였는지
    if (node.matches('button, .small-head, .section-head, .table-count') && hasOwnText(node)) {
      const tops = new Set();
      for (const child of Array.from(node.childNodes)) {
        if (child.nodeType === 3 && child.textContent.trim() !== '') {
          const range = document.createRange();
          range.selectNodeContents(child);
          Array.from(range.getClientRects()).forEach((r) => tops.add(Math.round(r.top)));
        }
      }
      if (tops.size > 1) {
        wrapped.push(describe(node) + ' ' + tops.size + '줄');
      }
    }
  }
  const active = textChecks.filter((item) => !item.disabled);
  const failures = active.filter((item) => item.ratio + 0.005 < item.need);
  const minOf = (list) => list.reduce((best, item) => (best === null || item.ratio < best.ratio ? item : best), null);
  const fonts = Array.from(document.fonts).map((face) => ({
    family: face.family.replace(/["']/g, ''), weight: face.weight, status: face.status,
  }));
  return {
    viewport: [window.innerWidth, window.innerHeight],
    dark: window.matchMedia('(prefers-color-scheme: dark)').matches,
    tokens: tokens,
    filledButtons: filled,
    primaryClass: Array.from(document.querySelectorAll('.is-primary')).filter(visible).map((n) => n.id),
    coloursUsed: Array.from(used.entries()).map((pair) => ({
      colour: pair[0], token: allowed.get(pair[0]) || '', where: pair[1],
    })),
    offToken: offToken.slice(0, 20),
    offTokenCount: offToken.length,
    contrastMin: minOf(active),
    contrastMinDisabled: minOf(textChecks.filter((item) => item.disabled)),
    contrastFailures: failures.slice(0, 20),
    contrastFailureCount: failures.length,
    textCount: textChecks.length,
    fontFamilies: Array.from(fontFamilies.entries()),
    fontWeights: Array.from(fontWeights.entries()),
    fontFaces: fonts,
    // 화면에 쓰인 굵기만 봅니다(Chromium 은 쓰이지 않게 된 굵기의 글꼴을 다시 '안 불러옴'으로 돌려놓습니다)
    fontCheck: Array.from(fontWeights.keys()).map(Number).sort((a, b) => a - b)
      .map((w) => [w, document.fonts.check(w + ' 14px Pretendard')]),
    italics: italics,
    gradients: gradients,
    textShadows: textShadows,
    valueBoxes: valueBoxes,
    emoji: (document.body.innerText.match(/\p{Emoji_Presentation}|️/gu) || []).length,
    smallFonts: smallFonts,
    clipped: clipped,
    wrapped: wrapped,
    pageOverflow: [document.documentElement.scrollWidth - window.innerWidth,
                   document.documentElement.scrollHeight - window.innerHeight],
  };
}

/** 브라우저가 실제로 글자를 그린 글꼴(이름 → 글자 수). 글자를 가진 요소마다 묻습니다(CDP).
    document.fonts 는 '불러왔다'까지만 알려 줍니다. 이 값은 그 글꼴로 실제로 그렸는지(다른 글꼴로 대신 그리지 않았는지)입니다. */
async function renderedFonts(page) {
  const client = await page.context().newCDPSession(page);
  const out = {};
  try {
    await client.send('DOM.enable');
    await client.send('CSS.enable');
    const doc = await client.send('DOM.getDocument', { depth: -1 });
    const withText = [];
    const walk = (node) => {
      const children = node.children || [];
      const name = (node.nodeName || '').toUpperCase();
      if (name === 'SCRIPT' || name === 'STYLE' || name === 'HEAD') {
        return;
      }
      if (node.nodeType === 1 && children.some((child) => child.nodeType === 3 && child.nodeValue.trim() !== '')) {
        withText.push(node.nodeId);
      }
      children.forEach(walk);
    };
    walk(doc.root);
    for (const nodeId of withText) {
      const answer = await client.send('CSS.getPlatformFontsForNode', { nodeId: nodeId });
      for (const font of answer.fonts) {
        out[font.familyName] = (out[font.familyName] || 0) + font.glyphCount;
      }
    }
  } finally {
    await client.detach().catch(() => {});
  }
  return out;
}

/** DESIGN 8장의 확인 방법 가운데 화면에서 잴 수 있는 것을 잽니다.

    돌려주는 값(주요 항목)
      filledButtons     틸블루(--accent-fill)로 채운 버튼의 id(켜진 토글 제외). 하나여야 합니다.
      offTokenCount     화면에 쓰인 색(글자·바탕·테두리·초점 링·그림자) 가운데 토큰 값이 아닌 것의 수. 사진 캔버스 제외
      contrastMin       보이는 글자 가운데 대비가 가장 낮은 것(비활성 제외). contrastFailureCount 는 기준에 못 미친 수
                        비활성(못 쓰는 버튼, 표에서 뺀 물체의 행)은 contrastMinDisabled 에 따로 적습니다
      fontCheck         화면에 쓰인 굵기마다 그 Pretendard 가 불러와졌는지(document.fonts.check)
      fontFamilies      글자가 있는 요소의 첫째 글꼴 이름과 수. renderedFonts 는 브라우저가 실제로 그린 글꼴
      italics, smallFonts(11 px 미만), clipped(잘린 버튼·머리글), wrapped(여러 줄로 꺾인 버튼·작은 제목),
      pageOverflow(쪽이 창보다 넘친 px)
      gradients, textShadows(있으면 안 됨), emoji(그림 글자 수), valueBoxes(상자·칩에 넣은 '값 몇 개') */
async function designAudit(page) {
  const audit = await page.evaluate(auditInPage);
  audit.renderedFonts = await renderedFonts(page);
  return audit;
}

/** 움직임(색 전환)이 끝날 때까지 기다립니다. */
async function waitCalm(page) {
  await page.evaluate(() => new Promise((resolve) => {
    const check = () => {
      if (document.getAnimations().some((a) => a.playState === 'running')) {
        requestAnimationFrame(check);
      } else {
        requestAnimationFrame(() => resolve());
      }
    };
    requestAnimationFrame(check);
  }));
}

/** 호버·눌림 상태에서도 글자가 읽히는지 잽니다(DESIGN 8장 4번, 2.3의 제약).
    보이는 버튼·구획 칸·파일 줄·표의 행에 마우스를 올리고(버튼은 눌러도 보고) 그때마다 화면 전체를 다시 잽니다.
    눌렀다가 버튼 밖에서 떼므로 동작은 일어나지 않습니다.
    돌려주는 값: {hovered, pressed, contrastMin, failures, offToken} */
async function hoverAudit(page) {
  const handles = await page.$$('button, .seg, .file-item, [id="object-table-body"] tr, summary, th');
  const out = { hovered: 0, pressed: 0, contrastMin: null, failures: [], offToken: [] };
  const keep = (audit, id, mode) => {
    if (audit.contrastMin && (out.contrastMin === null || audit.contrastMin.ratio < out.contrastMin.ratio)) {
      out.contrastMin = Object.assign({ over: id, mode: mode }, audit.contrastMin);
    }
    audit.contrastFailures.forEach((item) => out.failures.push(Object.assign({ over: id, mode: mode }, item)));
    audit.offToken.forEach((item) => out.offToken.push(Object.assign({ over: id, mode: mode }, item)));
  };
  let rows = 0;
  for (const handle of handles) {
    const info = await handle.evaluate((node) => {
      const box = node.getBoundingClientRect();
      const seen = box.width > 0 && box.height > 0 && box.top >= 0 && box.left >= 0
        && box.bottom <= window.innerHeight && box.right <= window.innerWidth
        && getComputedStyle(node).visibility === 'visible';
      const x = box.left + box.width / 2;
      const y = box.top + box.height / 2;
      const top = seen ? document.elementFromPoint(x, y) : null;
      return {
        ok: seen && Boolean(top) && (top === node || node.contains(top)), disabled: node.matches(':disabled'),
        name: node.id || node.tagName.toLowerCase() + '.' + String(node.className).trim().split(/\s+/).join('.'),
        button: node.tagName === 'BUTTON', row: node.tagName === 'TR', x: x, y: y,
      };
    });
    if (!info.ok) {
      continue;
    }
    if (info.row) {
      rows += 1;
      if (rows > 3) {
        continue;            // 표의 행은 모두 같은 규칙이므로 몇 줄만 봅니다
      }
    }
    await page.mouse.move(info.x, info.y);
    await waitCalm(page);
    keep(await page.evaluate(auditInPage), info.name, 'hover');
    out.hovered += 1;
    if (info.button && !info.disabled) {
      await page.mouse.down();
      await waitCalm(page);
      keep(await page.evaluate(auditInPage), info.name, 'pressed');
      out.pressed += 1;
      await page.mouse.move(2, 2);        // 버튼 밖에서 뗍니다: 누른 것으로 치지 않습니다
      await page.mouse.up();
    }
  }
  await page.mouse.move(2, 2);
  await waitCalm(page);
  return out;
}

const SATURATED_CHROMA = 60;        // 가장 큰 채널과 가장 작은 채널의 차이(0~255)가 이보다 크고
const SATURATED_RATIO = 0.4;        // 그 차이 ÷ 가장 큰 채널이 이보다 크면 '채도가 높은 픽셀'로 봅니다
const HUE_TOLERANCE = 25;           // 허용 색상에서 이만큼(도)까지는 같은 색상으로 봅니다(글자 가장자리의 섞인 색)

/** 감사 결과의 토큰 값에서 허용 색상(틸블루·빨강: 이름이 --accent, --danger 로 시작하는 토큰)의 색상각(도)을 냅니다. */
function allowedHues(tokens) {
  const hues = [];
  for (const name of Object.keys(tokens)) {
    if (name.indexOf('--accent') !== 0 && name.indexOf('--danger') !== 0) {
      continue;
    }
    const n = (String(tokens[name]).match(/-?\d*\.?\d+/g) || []).map(Number);
    const max = Math.max(n[0], n[1], n[2]);
    const min = Math.min(n[0], n[1], n[2]);
    if (n.length < 3 || max - min < SATURATED_CHROMA) {
      continue;
    }
    let hue = 0;
    if (max === n[0]) {
      hue = 60 * (((n[1] - n[2]) / (max - min)) % 6);
    } else if (max === n[1]) {
      hue = 60 * ((n[2] - n[0]) / (max - min) + 2);
    } else {
      hue = 60 * ((n[0] - n[1]) / (max - min) + 4);
    }
    hues.push(Math.round(((hue + 360) % 360) * 10) / 10);
  }
  return Array.from(new Set(hues));
}

/** 캡처(PNG) 한 장의 픽셀을 봅니다(PHASE4_PLAN 13장): 사진 밖 픽셀 가운데 채도가 높은 것의 색상이 허용 색상
    (틸블루·빨강) 근처인지. 노랑·주황·파랑 같은 브라우저 기본색이 섞였는지 잡습니다.

    helper  빈 쪽(about:blank). 그 쪽의 캔버스로 PNG 를 풉니다(바깥 요청 없음)
    png     캡처(Buffer)
    exclude 빼고 볼 네모 [x0, y0, x1, y1](캡처 픽셀. 사진 칸) 또는 null. 네모 목록 [[x0, y0, x1, y1], …]도 받습니다
            (Phase 5: 사진 칸과 표본색 칩 네모들, measuredRects)
    hues    허용 색상각(도) 목록(allowedHues)
    돌려주는 값: {width, height, checked, saturated, offHue, bins{30도 칸: 수}, examples[]} */
async function pixelAudit(helper, png, exclude, hues) {
  return helper.evaluate(async (arg) => {
    const blob = await (await fetch('data:image/png;base64,' + arg.data)).blob();
    const bitmap = await createImageBitmap(blob);
    const canvas = new OffscreenCanvas(bitmap.width, bitmap.height);
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(bitmap, 0, 0);
    const width = bitmap.width;
    const height = bitmap.height;
    const data = ctx.getImageData(0, 0, width, height).data;
    const raw = arg.exclude || [];
    const rects = raw.length && Array.isArray(raw[0]) ? raw : (raw.length ? [raw] : []);
    const out = { width: width, height: height, checked: 0, saturated: 0, offHue: 0, bins: {}, examples: [] };
    for (let y = 0; y < height; y += 1) {
      const rowRects = rects.filter((ex) => y >= ex[1] && y < ex[3]);
      for (let x = 0; x < width; x += 1) {
        if (rowRects.length && rowRects.some((ex) => x >= ex[0] && x < ex[2])) {
          continue;
        }
        const i = (y * width + x) * 4;
        const r = data[i];
        const g = data[i + 1];
        const b = data[i + 2];
        const max = r > g ? (r > b ? r : b) : (g > b ? g : b);
        const min = r < g ? (r < b ? r : b) : (g < b ? g : b);
        const chroma = max - min;
        out.checked += 1;
        if (chroma < arg.chroma || chroma < arg.ratio * max) {
          continue;
        }
        out.saturated += 1;
        let hue = 0;
        if (max === r) {
          hue = 60 * (((g - b) / chroma) % 6);
        } else if (max === g) {
          hue = 60 * ((b - r) / chroma + 2);
        } else {
          hue = 60 * ((r - g) / chroma + 4);
        }
        hue = (hue + 360) % 360;
        let near = false;
        for (const want of arg.hues) {
          const d = Math.abs(hue - want) % 360;
          if ((d > 180 ? 360 - d : d) <= arg.tolerance) {
            near = true;
            break;
          }
        }
        if (!near) {
          out.offHue += 1;
          const bin = String(Math.floor(hue / 30) * 30);
          out.bins[bin] = (out.bins[bin] || 0) + 1;
          if (out.examples.length < 8) {
            out.examples.push({ x: x, y: y, hue: Math.round(hue), values: [r, g, b] });
          }
        }
      }
    }
    return out;
  }, { data: png.toString('base64'), exclude: exclude, hues: hues, tolerance: HUE_TOLERANCE,
       chroma: SATURATED_CHROMA, ratio: SATURATED_RATIO });
}

/** 잰 색 요소(data-measured-color, Phase 5 표본색 칩)의 캡처 픽셀 네모 목록 [[x0, y0, x1, y1], …]. 보이는 것만, 가장자리
    섞임까지 1 px 넓혀 돌려줍니다. pixelAudit 의 exclude 에 사진 칸 네모와 함께 넘깁니다. 창 캡처(전체 쪽이 아님) 기준입니다. */
async function measuredRects(page) {
  return page.evaluate(() => {
    const ratio = window.devicePixelRatio || 1;
    const out = [];
    for (const node of Array.from(document.querySelectorAll('[data-measured-color]'))) {
      const box = node.getBoundingClientRect();
      if (box.width <= 0 || box.height <= 0 || !node.getClientRects().length) {
        continue;
      }
      out.push([Math.floor(box.left * ratio) - 1, Math.floor(box.top * ratio) - 1,
        Math.ceil(box.right * ratio) + 1, Math.ceil(box.bottom * ratio) + 1]);
    }
    return out;
  });
}

/** 감사 결과에서 어긋난 것만 글로 모읍니다(없으면 빈 목록). */
function auditProblems(audit) {
  const out = [];
  if (audit.filledButtons.length !== 1) {
    out.push('틸블루로 채운 버튼이 하나가 아닙니다: ' + JSON.stringify(audit.filledButtons));
  }
  if (audit.offTokenCount) {
    out.push('토큰 값이 아닌 색: ' + JSON.stringify(audit.offToken));
  }
  if (audit.contrastFailureCount) {
    out.push('대비가 모자란 글자: ' + JSON.stringify(audit.contrastFailures));
  }
  const families = audit.fontFamilies.map((pair) => pair[0]).filter((name) => name !== 'Pretendard');
  if (families.length) {
    out.push('Pretendard 가 아닌 글꼴 지정: ' + JSON.stringify(families));
  }
  const rendered = Object.keys(audit.renderedFonts).filter((name) => name.indexOf('Pretendard') !== 0);
  if (rendered.length) {
    out.push('Pretendard 가 아닌 글꼴로 그려진 글자: ' + JSON.stringify(audit.renderedFonts));
  }
  if (audit.fontCheck.some((pair) => !pair[1])) {
    out.push('불러오지 못한 글꼴 굵기: ' + JSON.stringify(audit.fontCheck));
  }
  if (audit.italics.length) {
    out.push('기울임꼴: ' + JSON.stringify(audit.italics));
  }
  if (audit.gradients.length || audit.textShadows.length) {
    out.push('그라데이션·글자 그림자: ' + JSON.stringify(audit.gradients.concat(audit.textShadows)));
  }
  if (audit.emoji) {
    out.push('그림 글자(이모지) ' + audit.emoji + '개');
  }
  if (audit.valueBoxes.length) {
    out.push('상자·칩에 넣은 값: ' + JSON.stringify(audit.valueBoxes));
  }
  if (audit.smallFonts.length) {
    out.push('11 px 보다 작은 글자: ' + JSON.stringify(audit.smallFonts));
  }
  if (audit.clipped.length) {
    out.push('잘린 글자: ' + JSON.stringify(audit.clipped));
  }
  if (audit.wrapped.length) {
    out.push('여러 줄로 꺾인 버튼·제목: ' + JSON.stringify(audit.wrapped));
  }
  if (audit.pageOverflow[0] > 0 || audit.pageOverflow[1] > 0) {
    out.push('쪽이 창보다 넘칩니다: ' + JSON.stringify(audit.pageOverflow));
  }
  return out;
}

module.exports = {
  ROOT, WAIT_MS, loadPlaywright, parseArgs, findPython, makeScenes, startServer, startServerAt, portHolders, portFree,
  originOf, Watch, sel, waitIdle,
  settle,
  waitTiles, openPage, pastePath, waitStatus, waitRows, objectPoint, snapshot, designAudit, auditProblems,
  waitViewerIdle, canvasInfo, leftEdge, showObject, crossSection, photoTokens, photoExtent,
  waitCalm, hoverAudit, allowedHues, pixelAudit, measuredRects, SATURATED_CHROMA, SATURATED_RATIO, HUE_TOLERANCE,
};
