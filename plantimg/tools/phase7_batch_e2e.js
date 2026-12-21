/* 모두 분석(Phase 7) 화면 흐름을 처음부터 끝까지 돌리고, 본 것을 JSON 으로 적습니다(DESIGN_P7 7.6).

   tests/integration/test_app_batch_e2e.py 가 부릅니다. 이 파일은 화면을 움직이고 본 것을 적기만 합니다.
   맞는지 틀린지는 파이썬 시험이 판단합니다(설계의 화면 글, 결과 폴더의 파일).
   꼴은 tools/phase6_parts_e2e.js 와 같습니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase7_batch_e2e.js --config <설정.json> --report <보고.json>
   설정(JSON)
     url      서버 주소(python -m plantimg.app --no-browser --port 0 --results … --my-recipes … --regions …,
              환경 변수 PLANTIMG_BATCH_TEST_GATE=<gate>)
     folder   첫 사진 폴더(합성 낟알 사진 12장 + 깨진 사진 1장)
     first    첫 사진 이름(지금 사진으로 고름. 일괄의 첫 대상)
     other    도는 중에 눌러 볼 다른 사진 이름
     broken   깨진 사진 이름
     fix_from 깨진 사진 자리에 덮어쓸 정상 사진 파일(걸음 9)
     folder2  걸음 10 의 새 사진 폴더
     first2   그 폴더에서 고를 사진 이름
     count2   그 폴더의 사진 수
     min_area2 걸음 10 에서 [모두 분석] 바로 앞에 넣을 최소 면적(mm²) 글
     gate     시험 관문 폴더(앱이 사진마다 at_<k> 를 만들고 go_<k> 또는 go_all 을 기다림)
     shots    (선택) 캡처를 둘 폴더. 캡처는 기기 픽셀 2배(deviceScaleFactor 2)입니다
   관문에 붙잡힌 동안에는 진행 묻기(GET /api/jobs/b<n>)가 0.3초마다 이어지므로 lib.settle 은 끝나지 않습니다.
   그래서 도는 동안의 걸음은 화면 조건(글·disabled)을 page.waitForFunction 으로 기다립니다.
   보고(JSON)
     steps   {걸음 이름: 그때 읽은 것}
     error   멈춘 곳과 까닭(없으면 null)
     watch   콘솔 오류·경고, 실패한 요청, 서버 밖으로 나간 요청(tools/phase4_lib.js 의 Watch)
     seconds 걸린 시간 */
'use strict';

const fs = require('fs');
const path = require('path');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const sel = lib.sel;
const GATE_WAIT_MS = 30000;

function readConfig() {
  if (!args.config || !args.report) {
    process.stderr.write('쓰는 법: node tools/phase7_batch_e2e.js --config <설정.json> --report <보고.json>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

/** 요청 기록: 걸음마다 바꾸는 요청(GET 이 아닌 것) 수와 400 이상 응답을 셉니다. */
function requestLog(page) {
  const log = { list: [] };
  page.on('request', (req) => {
    const url = new URL(req.url());
    log.list.push({ method: req.method(), path: url.pathname, t: Date.now() });
  });
  page.on('response', (res) => {
    if (res.status() >= 400) {
      const url = new URL(res.url());
      log.list.push({ method: res.request().method(), path: url.pathname, status: res.status(), t: Date.now() });
    }
  });
  log.mark = () => log.list.length;
  log.since = (mark) => {
    const part = log.list.slice(mark);
    return {
      changing: part.filter((r) => r.method !== 'GET' && !r.status).map((r) => r.method + ' ' + r.path),
      failed: part.filter((r) => r.status >= 400).map((r) => r.status + ' ' + r.method + ' ' + r.path),
    };
  };
  return log;
}

// 모두 분석 칸 둘: batch-box(진행·확인 상자·[모두 분석])와 그 아래 실패 목록 칸(검증 재수정 U1 에서 나눔)
const BOXES = '#batch-box, #batch-fail-box';

/** batch-box·실패 목록 칸과 잠금, 오류 칸을 글로 읽습니다. */
async function batchView(page) {
  return page.evaluate((boxes) => {
    const byId = (id) => document.getElementById(id);
    const shown = (node) => Boolean(node) && !node.hidden && node.getClientRects().length > 0;
    const box = byId('batch-box');
    // q 에 쉼표가 있어도 두 칸 안에서만 찾게 :is() 로 묶습니다.
    const all = (q) => Array.from(document.querySelectorAll(':is(' + boxes + ') :is(' + q + ')'));
    const st = window.PlantimgApp.getState();
    const buttons = all('button').map((b) => ({
      text: b.textContent.trim(), cls: b.className, disabled: b.disabled, key: b.dataset.batchKey || '',
    }));
    const lines = all('.batch-line, .batch-sub, .note, .batch-fail-head > span')
      .map((n) => ({ cls: n.className, text: n.textContent.trim() }));
    const fill = box.querySelector('.batch-bar .progress-fill');
    const failRows = all('.batch-fail-item').map((item) => {
      const name = item.querySelector('.batch-fail-name');
      const why = item.querySelector('.batch-sub');
      return { id: item.dataset.imageId, name: name ? name.textContent : '', title: name ? name.title : '',
               clipped: name ? name.scrollWidth > name.clientWidth + 1 : false, reason: why ? why.textContent : '' };
    });
    const errors = Array.from(document.querySelectorAll('#notice-list .notice.is-error')).map((n) => ({
      source: n.dataset.source || '', text: n.innerText.replace(/\s+/g, ' ').trim(),
    }));
    const files = Array.from(document.querySelectorAll('#file-list .file-item')).map((n) => ({
      id: n.dataset.imageId, name: n.querySelector('.file-name').textContent, status: n.dataset.status,
      shown: n.dataset.shownStatus,
    }));
    return {
      shown: shown(box),
      text: Array.from(document.querySelectorAll(boxes)).filter(shown).map((n) => n.innerText).join(' ')
        .replace(/\s+/g, ' ').trim(),
      ariaLive: box.getAttribute('aria-live'),
      buttons: buttons,
      lines: lines,
      fill: fill ? fill.style.width : null,
      failRows: failRows,
      errors: errors,
      files: files,
      state: { batch: st.batch, batchPlan: st.batchPlan, frozenBy: st.frozenBy, busy: st.busy, currentId: st.currentId,
               status: st.status, rows: st.rows },
      progressBoxShown: shown(byId('progress-box')),
      progressBarShown: shown(byId('progress-bar')),
      toast: shown(byId('toast-box')) ? byId('toast-box').textContent : '',
      disabled: {
        analyze: byId('analyze-button').disabled,
        exportButton: byId('export-button').disabled,
        undo: byId('undo-button').disabled,
        redo: byId('redo-button').disabled,
        minArea: byId('min-area-input').disabled,
        split: byId('split-toggle').disabled,
        method: Array.from(byId('method-control').querySelectorAll('.seg')).every((n) => n.disabled),
        recipeList: byId('recipe-list').getAttribute('aria-disabled') === 'true',
        openFiles: byId('open-files-button').disabled,
        pathInput: byId('path-input') ? byId('path-input').disabled : null,
      },
    };
  }, BOXES);
}

class Flow {
  constructor(page, watch, report, config, log) {
    this.page = page;
    this.watch = watch;
    this.report = report;
    this.config = config;
    this.log = log;
  }

  async record(name, extra) {
    const step = { view: await batchView(this.page) };
    this.report.steps[name] = Object.assign(step, extra || {});
    return step;
  }

  async shot(file) {
    if (this.config.shots) {
      await lib.waitViewerIdle(this.page).catch(() => {});
      await this.page.evaluate(() => new Promise((resolve) => {
        requestAnimationFrame(() => requestAnimationFrame(resolve));
      }));
      await this.page.screenshot({ path: path.join(this.config.shots, file) });
    }
  }

  gatePath(name) {
    return path.join(this.config.gate, name);
  }

  /** 앱이 k번째 사진의 관문에 닿을 때까지(at_<k>) 기다립니다. */
  async waitGate(k) {
    const file = this.gatePath('at_' + k);
    const end = Date.now() + GATE_WAIT_MS;
    while (!fs.existsSync(file)) {
      if (Date.now() > end) {
        throw new Error('관문 at_' + k + ' 가 생기지 않았습니다');
      }
      await this.page.waitForTimeout(50);
    }
  }

  release(k) {
    fs.writeFileSync(this.gatePath(k === 'all' ? 'go_all' : 'go_' + k), '');
  }

  /** 관문 폴더의 at_*·go_* 를 모두 지웁니다(다음 일괄은 다시 1번부터 셉니다). */
  resetGate() {
    for (const name of fs.readdirSync(this.config.gate)) {
      if (/^(at|go)_/.test(name)) {
        fs.unlinkSync(this.gatePath(name));
      }
    }
  }

  async waitBox(fn, arg, timeout) {
    await this.page.waitForFunction(fn, arg, { timeout: timeout || lib.WAIT_MS });
  }

  /** batch-box 의 글에 text 가 들 때까지 */
  async waitBoxText(text, timeout) {
    await this.waitBox((want) => ['batch-box', 'batch-fail-box']
      .some((id) => document.getElementById(id).innerText.indexOf(want) >= 0), text, timeout);
  }

  async clickBox(key) {
    await this.page.click(':is(' + BOXES + ') button[data-batch-key="' + key + '"]');
  }

  async clickFile(name) {
    const id = await this.page.evaluate((want) => {
      const item = Array.from(document.querySelectorAll('#file-list .file-item'))
        .find((n) => n.querySelector('.file-name').textContent === want);
      return item ? item.dataset.imageId : null;
    }, name);
    if (!id) {
      throw new Error('목록에 ' + name + ' 이 없습니다');
    }
    await this.page.click('#file-list .file-item[data-image-id="' + id + '"]');
    return id;
  }

  /** 지금 사진이 그 번호이고 읽기를 마칠 때까지 */
  async waitLoaded(id) {
    await this.waitBox((want) => {
      const st = window.PlantimgApp.getState();
      return st.currentId === want && !st.loading && st.status !== null;
    }, id);
  }
}

async function flowBatch(page, watch, report, config, log) {
  const flow = new Flow(page, watch, report, config, log);
  // 1) 폴더를 열고 첫 사진을 고름
  await lib.pastePath(page, 'path-input', config.folder);
  await flow.waitBox((n) => document.querySelectorAll('#file-list .file-item').length === n, 13);
  await lib.settle(page, watch);
  const firstId = await flow.clickFile(config.first);
  await flow.waitLoaded(firstId);
  await lib.settle(page, watch);
  await lib.waitTiles(page);
  await flow.record('s1_start', { firstId: firstId });
  await flow.shot('p7_01_모두분석_단추.png');

  // 2) [모두 분석] → 확인 상자
  let mark = log.mark();
  await flow.clickBox('start');
  await flow.waitBox(() => window.PlantimgApp.getState().batchPlan === true);
  await lib.settle(page, watch);
  await flow.record('s2_plan', { requests: log.since(mark),
                                 focused: await page.evaluate(() => document.activeElement.dataset.batchKey || '') });
  await flow.shot('p7_02_확인.png');

  // 3) [분석 시작] → 첫 사진(지금 사진)의 관문에서 붙잡힘
  mark = log.mark();
  await flow.clickBox('begin');
  await flow.waitGate(1);
  await flow.waitBox(() => {
    const st = window.PlantimgApp.getState();
    return st.batch && st.batch.status === 'running' && st.batch.progressText !== '';
  });
  await flow.waitBoxText('지금: ');
  await flow.record('s3_running_at1', { requests: log.since(mark) });

  // 4b) 일괄이 지금 사진을 분석하는 동안 그 사진을 다시 누름: 3단계 진행 글·오류·4xx 가 없어야 함(C-03)
  mark = log.mark();
  await flow.clickFile(config.first);
  await page.waitForTimeout(800);
  await flow.record('s4b_reclick', { requests: log.since(mark) });

  // 5b) 도는 중(지금 사진이 일괄의 작업을 기다리는 동안) 새로 고침: 진행 글과 잠금이 돌아와야 함(C-04, C-03)
  mark = log.mark();
  await page.reload();
  await page.waitForFunction(() => Boolean(window.PlantimgApp) && document.fonts.status === 'loaded');
  await flow.waitBox(() => {
    const st = window.PlantimgApp.getState();
    return st.batch && st.batch.status === 'running' && st.batch.progressText !== '' && st.status !== null
      && document.getElementById('batch-box').innerText.indexOf('모두 분석하는 중') >= 0;
  });
  await page.waitForTimeout(800);
  await flow.record('s5b_reload', { requests: log.since(mark) });
  await flow.shot('p7_04b_새로고침.png');

  // 첫 사진을 풀고 둘째 사진의 관문까지: 지금 사진의 결과가 표에 와야 함
  flow.release(1);
  await flow.waitGate(2);
  await flow.waitBox(() => {
    const st = window.PlantimgApp.getState();
    return st.analyzed && st.rows > 0 && st.batch && st.batch.done >= 1;
  });
  await page.waitForTimeout(400);

  // 5) 도는 중 설정 칸 입력, 표에서 물체를 골라 Delete, Ctrl+Z: 칸은 잠김, 키는 잠깐 알림만(요청 0)
  mark = log.mark();
  const minAreaBefore = await page.evaluate(() => document.getElementById('min-area-input').value);
  const typed = await page.locator(sel('min-area-input')).type('77', { timeout: 1000 }).then(() => true, () => false);
  const minAreaAfter = await page.evaluate(() => document.getElementById('min-area-input').value);
  await page.click('#object-table-body tr');
  await page.keyboard.press('Delete');
  await flow.waitBox(() => !document.getElementById('toast-box').hidden);
  const toastDelete = await page.evaluate(() => document.getElementById('toast-box').textContent);
  await page.keyboard.press('Control+z');
  await page.waitForTimeout(300);
  const toastUndo = await page.evaluate(() => document.getElementById('toast-box').textContent);
  await flow.record('s5_input', { requests: log.since(mark), minAreaBefore: minAreaBefore, minAreaAfter: minAreaAfter,
                                  typed: typed, toastDelete: toastDelete, toastUndo: toastUndo });

  // 3) 진행 화면(둘째 사진을 풀고 셋째 관문에서)
  flow.release(2);
  await flow.waitGate(3);
  await flow.waitBox(() => {
    const st = window.PlantimgApp.getState();
    return st.batch && st.batch.done >= 2;
  });
  await page.waitForTimeout(400);
  await flow.record('s3_progress');
  await flow.shot('p7_03_진행.png');

  // 4) 도는 중 다른 사진을 누름: 셋째 사진을 풀면 그 뒤에 읽혀 보임
  mark = log.mark();
  const otherId = await flow.clickFile(config.other);
  flow.release(3);
  await flow.waitLoaded(otherId);
  await lib.waitTiles(page);
  await flow.waitGate(4);
  await page.waitForTimeout(300);
  const zoomBefore = await page.evaluate(() => window.PlantimgApp.getViewer().getZoom());
  await page.click(sel('zoom-in-button'));
  await page.waitForTimeout(300);
  const zoomAfter = await page.evaluate(() => window.PlantimgApp.getViewer().getZoom());
  await flow.record('s4_other', { requests: log.since(mark), otherId: otherId, zoomBefore: zoomBefore,
                                  zoomAfter: zoomAfter });
  await flow.shot('p7_04_진행중_사진보기.png');

  // 6) 끝까지
  flow.release('all');
  await flow.waitBox(() => {
    const st = window.PlantimgApp.getState();
    return st.batch && st.batch.status === 'done' && st.frozenBy === '' && st.busy.length === 0;
  }, null, 60000);
  await lib.settle(page, watch);
  await flow.record('s6_done');
  await flow.shot('p7_05_실패목록.png');

  // 7) 실패 사진을 누름: 오류 글이 하나. 다른 사진을 누르면 사라짐
  mark = log.mark();
  await page.click('#batch-fail-box .batch-fail-name');
  await flow.waitBox(() => document.querySelectorAll('#notice-list .notice.is-error').length > 0
    && !window.PlantimgApp.getState().loading);
  await lib.settle(page, watch);
  await flow.record('s7_failed_photo', { requests: log.since(mark) });
  await flow.shot('p7_06_실패사진_인스펙터.png');
  await flow.clickFile(config.other);
  await flow.waitLoaded(otherId);
  await lib.settle(page, watch);
  await flow.record('s7_other_again');

  // 8) [내보내기]: 실패 사진은 빠짐
  mark = log.mark();
  await page.click(sel('export-button'));
  await flow.waitBox(() => document.getElementById('export-folder-name').textContent !== '');
  await lib.settle(page, watch);
  const toastExport = await page.evaluate(() => document.getElementById('toast-box').textContent);
  const notes = await page.evaluate(() => Array.from(document.querySelectorAll('#notice-list .notice'))
    .map((n) => n.innerText.replace(/\s+/g, ' ').trim()));
  const exported = await page.evaluate(async () => (await (await fetch('/api/state', { cache: 'no-store' })).json())
    .last_export);
  await flow.record('s8_export', { requests: log.since(mark), toast: toastExport, notes: notes, lastExport: exported });
  await flow.shot('p7_07_내보내기_빠짐.png');

  // 9) 깨진 파일을 정상 사진으로 바꾸고 [다시 시도]
  fs.copyFileSync(config.fix_from, path.join(config.folder, config.broken));
  mark = log.mark();
  await page.click('#batch-fail-box button[data-batch-key^="retry:"]');
  await flow.waitBox(() => {
    const st = window.PlantimgApp.getState();
    return st.batch && st.batch.status === 'done' && st.batch.total === 1 && st.frozenBy === ''
      && st.busy.length === 0;
  }, null, 60000);
  await lib.settle(page, watch);
  await flow.record('s9_retry', { requests: log.since(mark) });
  await flow.shot('p7_08_다시시도_성공.png');

  // 10) 새 폴더로 다시 시작하고 둘째 사진에서 [멈추기]
  flow.resetGate();
  await lib.pastePath(page, 'path-input', config.folder2);
  await flow.waitBox((n) => document.querySelectorAll('#file-list .file-item').length === n, 13 + config.count2);
  await lib.settle(page, watch);
  const id2 = await flow.clickFile(config.first2);
  await flow.waitLoaded(id2);
  await lib.settle(page, watch);
  // 빠른 입력: 최소 면적을 고치고 0.5초가 지나기 전에 [모두 분석]을 누름. 그 값으로 지금 사진을 먼저 분석한 뒤 계획을
  // 받아야 합니다(입력이 버려지거나 옛 설정으로 모든 사진을 분석하지 않게)
  mark = log.mark();
  await page.fill(sel('min-area-input'), config.min_area2);
  await flow.clickBox('start');
  await flow.waitBox(() => window.PlantimgApp.getState().batchPlan === true);
  await lib.settle(page, watch);
  const minArea2 = await page.evaluate(() => document.getElementById('min-area-input').value);
  await flow.record('s10_plan', { requests: log.since(mark), minArea: minArea2, id2: id2 });
  mark = log.mark();
  await flow.clickBox('begin');
  await flow.waitGate(1);
  flow.release(1);
  await flow.waitGate(2);
  await flow.waitBox(() => {
    const st = window.PlantimgApp.getState();
    return st.batch && st.batch.done >= 1 && st.batch.progressText !== '';
  });
  await flow.clickBox('stop');
  await flow.waitBoxText('멈추는 중');
  await flow.record('s10_stopping');
  flow.release(2);
  await flow.waitBox(() => {
    const st = window.PlantimgApp.getState();
    return st.batch && st.batch.status !== 'running' && st.frozenBy === '' && st.busy.length === 0;
  }, null, 60000);
  await lib.settle(page, watch);
  await flow.record('s10_stopped', { requests: log.since(mark) });
  await flow.shot('p7_09_멈춤.png');

  // 11) 멈춘 뒤 잠금이 풀렸는지(설정 칸 enabled)
  await flow.record('s11_unlocked');
}

async function main() {
  const config = readConfig();
  const report = { steps: {}, done: [], error: null, watch: {}, seconds: null };
  const started = Date.now();
  const pw = lib.loadPlaywright();
  if (!pw) {
    report.error = { step: 'start', message: 'Playwright 를 불러오지 못했습니다' };
    fs.writeFileSync(args.report, JSON.stringify(report, null, 1));
    process.exit(3);
  }
  if (config.shots) {
    fs.mkdirSync(config.shots, { recursive: true });
  }
  const browser = await pw.chromium.launch();
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2,
                                               colorScheme: 'light', locale: 'ko-KR' });
    const page = await context.newPage();
    const watch = new lib.Watch(page, config.url);
    const log = requestLog(page);
    try {
      await lib.openPage(page, config.url);
      await flowBatch(page, watch, report, config, log);
      report.requests = log.since(0);
    } finally {
      report.watch.batch = watch.summary();
      await context.close();
    }
    report.done.push('batch');
  } catch (e) {
    const last = Object.keys(report.steps).pop() || null;
    report.error = { after: last, message: String((e && e.stack) || e) };
  } finally {
    await browser.close();
    report.seconds = (Date.now() - started) / 1000;
    fs.writeFileSync(args.report, JSON.stringify(report, null, 1));
  }
  process.exit(report.error ? 1 : 0);
}

main();
