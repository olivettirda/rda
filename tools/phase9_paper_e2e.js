/* 용지(A4) 축척 칸(Phase 9 갈래 S)의 화면 흐름입니다. tests/integration/test_app_paper_e2e.py 가 부릅니다.
   이 파일은 화면을 움직이고 본 것을 적기만 합니다. 맞는지 틀린지는 파이썬 시험이 판단합니다.
   기존 흐름(tools/phase4_e2e.js 등)과 따로 둡니다. 그 흐름들의 시간 상한을 건드리지 않으려는 것입니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase9_paper_e2e.js --config <설정.json> --report <보고.json>
   설정(JSON)
     url      서버 주소(환경 변수 PLANTIMG_BATCH_TEST_GATE=<gate> 로 띄움)
     folder   사진 폴더(합성 사진입니다)
     first    A4 비 사진 이름(파일에 dpi 가 적혀 있음)
     big      크기가 다른 A4 비 사진 이름
     square   비가 A4 와 다른 사진 이름
     count    폴더의 사진 장수
     paper    바꿔 넣을 용지 [가로, 세로](글)
     bad      틀린 가로 값(글)
     gate     시험 관문 폴더
     shots    화면 그림을 둘 폴더(없으면 찍지 않음)
   하는 일
     폴더 열기 → 첫 사진(자동 A4) → 용지 칸에 paper 를 넣고 [적용] → 틀린 값 → [파일 값 쓰기] → 다시 paper [적용]
     → [같은 폴더에 적용] → 크기가 다른 사진·비가 다른 사진을 열어 봄 → 모두 분석(관문에서 멈춘 동안 잠금) →
     1100 × 700·1440 × 900·1920 × 1080, 밝은·어두운 화면에서 용지 줄의 자리와 디자인 점검(tools/phase4_lib.js designAudit)
   보고(JSON)
     steps   {단계 이름: 그때 화면에서 읽은 것}. scale 은 GET /api/images/<id> 의 scale·scale_warnings 에서 고른 것
     layout  {'<가로>x<세로>_<밝기>': 용지 줄의 자리·디자인 점검의 문제 목록}
     error   멈춘 곳과 까닭(없으면 null)
     watch   콘솔 오류·경고, 실패한 요청, 서버 밖으로 나간 요청(tools/phase4_lib.js 의 Watch)
     seconds 걸린 시간 */
'use strict';

const fs = require('fs');
const path = require('path');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const sel = lib.sel;
const GATE_WAIT_MS = 60000;
const SIZES = [[1100, 700], [1440, 900], [1920, 1080]];

function readConfig() {
  if (!args.config || !args.report) {
    process.stderr.write('쓰는 법: node tools/phase9_paper_e2e.js --config <설정.json> --report <보고.json>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

function gateFile(gate, name) {
  return path.join(gate, name);
}
async function waitGate(gate, k) {
  const f = gateFile(gate, 'at_' + k);
  const end = Date.now() + GATE_WAIT_MS;
  while (!fs.existsSync(f)) {
    if (Date.now() > end) {
      throw new Error('관문 at_' + k + ' 이 생기지 않았습니다');
    }
    await new Promise((r) => setTimeout(r, 50));
  }
}
function resetGate(gate) {
  for (const n of fs.readdirSync(gate)) {
    if (/^(at|go)_/.test(n)) {
      fs.unlinkSync(gateFile(gate, n));
    }
  }
}

/** 축척 칸을 글로 읽고, 서버가 보는 지금 사진의 축척을 함께 적습니다. */
async function read(page) {
  return page.evaluate(async () => {
    const byId = (id) => document.getElementById(id);
    const shown = (node) => Boolean(node) && !node.hidden && node.getClientRects().length > 0;
    const txt = (id) => (shown(byId(id)) ? byId(id).innerText.replace(/\s+/g, ' ').trim() : '');
    const app = window.PlantimgApp.getState();
    let scale = null;
    if (app.currentId) {
      const got = await (await fetch('/api/images/' + encodeURIComponent(app.currentId), { cache: 'no-store' })).json();
      scale = {
        method: got.scale.method, from: got.scale.from, source: got.scale.source, mm_per_px: got.scale.mm_per_px,
        paper_mm: got.scale.paper_mm, size_px: got.scale.size_px, warnings: got.scale_warnings.map((w) => w.code),
        name: got.name,
      };
    }
    const disabled = {};
    for (const id of ['paper-width-input', 'paper-height-input', 'paper-apply-button', 'dpi-input', 'dpi-apply-button',
      'scale-file-button', 'scale-folder-button']) {
      disabled[id] = byId(id).disabled;
    }
    return {
      status: document.body.dataset.status,
      frozenBy: app.frozenBy,
      chip: txt('scale-chip-value'),
      value: txt('scale-value'),
      source: txt('scale-source'),
      warnings: txt('scale-warnings'),
      error: txt('scale-error'),
      width: byId('paper-width-input').value,
      height: byId('paper-height-input').value,
      dpi: byId('dpi-input').value,
      disabled: disabled,
      scale: scale,
      toast: txt('toast-box'),
    };
  });
}

async function fileId(page, name) {
  const id = await page.evaluate((want) => {
    const it = Array.from(document.querySelectorAll('#file-list .file-item'))
      .find((n) => n.querySelector('.file-name').textContent === want);
    return it ? it.dataset.imageId : null;
  }, name);
  if (!id) {
    throw new Error('목록에 사진이 없습니다: ' + name);
  }
  return id;
}

async function clickFile(page, watch, name) {
  const id = await fileId(page, name);
  await page.click('#file-list .file-item[data-image-id="' + id + '"] .file-name');
  await page.waitForFunction((w) => {
    const s = window.PlantimgApp.getState();
    return s.currentId === w && !s.loading && s.status !== null;
  }, id, { timeout: 60000 });
  await lib.waitTiles(page);
  await lib.settle(page, watch);
  return id;
}

/** 축척 출처 글이 바뀔 때까지 기다립니다(서버가 받고 화면이 다시 그림). */
async function waitSource(page, watch, want) {
  await page.waitForFunction((w) => {
    const node = document.getElementById('scale-source');
    return node && node.textContent.indexOf(w) >= 0 && window.PlantimgApp.getState().busy.length === 0;
  }, want, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
}

async function waitBatchDone(page, watch) {
  await page.waitForFunction(() => {
    const s = window.PlantimgApp.getState();
    return s.batch && s.batch.status !== 'running' && s.frozenBy === '' && s.busy.length === 0;
  }, null, { timeout: 120000 });
  await lib.settle(page, watch);
}

/** 용지 줄의 자리(쪽 기준 CSS px)와 인스펙터의 오른쪽 끝, 디자인 점검의 문제 목록. */
async function layout(page) {
  await page.evaluate(() => {
    document.getElementById('paper-width-input').scrollIntoView({ block: 'center' });
  });
  await page.waitForTimeout(200);
  const boxes = await page.evaluate(() => {
    const rect = (id) => {
      const r = document.getElementById(id).getBoundingClientRect();
      return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height };
    };
    const row = document.getElementById('paper-width-input').parentElement;
    const kids = Array.from(row.children).map((n) => {
      const r = n.getBoundingClientRect();
      return { id: n.id || n.textContent.trim(), left: r.left, right: r.right, top: r.top, bottom: r.bottom,
        width: r.width };
    });
    const section = document.getElementById('scale-section').getBoundingClientRect();
    const style = getComputedStyle(document.getElementById('paper-apply-button'));
    const dpiStyle = getComputedStyle(document.getElementById('dpi-apply-button'));
    return {
      row: { left: row.getBoundingClientRect().left, right: row.getBoundingClientRect().right },
      kids: kids,
      section: { left: section.left, right: section.right },
      width: rect('paper-width-input'), height: rect('paper-height-input'), button: rect('paper-apply-button'),
      dpiInput: rect('dpi-input'), dpiButton: rect('dpi-apply-button'),
      buttonLook: { bg: style.backgroundColor, color: style.color, border: style.borderColor, font: style.fontFamily,
        size: style.fontSize },
      dpiButtonLook: { bg: dpiStyle.backgroundColor, color: dpiStyle.color, border: dpiStyle.borderColor,
        font: dpiStyle.fontFamily, size: dpiStyle.fontSize },
      widthText: document.getElementById('paper-width-input').scrollWidth
        <= document.getElementById('paper-width-input').clientWidth,
      heightText: document.getElementById('paper-height-input').scrollWidth
        <= document.getElementById('paper-height-input').clientWidth,
    };
  });
  const audit = await lib.designAudit(page);
  boxes.problems = lib.auditProblems(audit);
  return boxes;
}

async function shot(page, config, name) {
  if (!config.shots) {
    return;
  }
  fs.mkdirSync(config.shots, { recursive: true });
  await page.screenshot({ path: path.join(config.shots, name + '.png') });
}

async function flow(page, watch, report, config) {
  const record = async (name) => {
    await lib.settle(page, watch);
    report.steps[name] = await read(page);
  };
  // 1) 폴더를 열고 첫 사진(A4 비, 파일 dpi 있음)
  await lib.pastePath(page, 'empty-path-input', config.folder);
  await page.waitForFunction((n) => document.querySelectorAll('#file-list .file-item').length >= n, config.count,
    { timeout: 30000 });
  await lib.settle(page, watch);
  await clickFile(page, watch, config.first);
  await record('opened');
  await shot(page, config, 'p9_s1_A4_용지_가정');

  // 2) 용지 칸에 다른 크기를 넣고 [적용]
  await page.fill(sel('paper-width-input'), config.paper[0]);
  await page.fill(sel('paper-height-input'), config.paper[1]);
  await record('typed');
  await page.click(sel('paper-apply-button'));
  await waitSource(page, watch, '용지 가정(' + config.paper[0] + ' × ' + config.paper[1] + ' mm)');
  await record('applied');

  // 3) 틀린 값: 서버가 거절하고 칸에는 넣은 값이 남습니다(Enter 로 보냄)
  await page.fill(sel('paper-width-input'), config.bad);
  watch.expect(400, 'PUT', /^\/api\/images\/[^/]+\/scale$/);
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => {
    const node = document.getElementById('scale-error');
    return node && !node.hidden && node.textContent.trim() !== '';
  }, null, { timeout: lib.WAIT_MS });
  await record('bad');

  // 4) [파일 값 쓰기]: 파일 dpi 로 돌아갑니다. 용지 칸은 A4 로 채워지고 [적용]을 누를 수 있습니다
  await page.click(sel('scale-file-button'));
  await waitSource(page, watch, '파일');
  await page.evaluate(() => document.activeElement && document.activeElement.blur());
  await lib.settle(page, watch);
  await record('file');

  // 5) 다시 용지 [적용] → [같은 폴더에 적용]
  await page.fill(sel('paper-width-input'), config.paper[0]);
  await page.fill(sel('paper-height-input'), config.paper[1]);
  await page.click(sel('paper-apply-button'));
  await waitSource(page, watch, '용지 가정(' + config.paper[0] + ' × ' + config.paper[1] + ' mm)');
  await page.click(sel('scale-folder-button'));
  await page.waitForFunction(() => document.getElementById('toast-box').textContent.indexOf('같은 폴더의 사진') >= 0,
    null, { timeout: lib.WAIT_MS });
  await record('folder');

  // 6) 크기가 다른 A4 사진, 비가 다른 사진
  await clickFile(page, watch, config.big);
  await record('big');
  await clickFile(page, watch, config.square);
  await record('square');
  await shot(page, config, 'p9_s6_비가_다른_사진_주의');

  // 7) 모두 분석: 관문에서 멈춘 동안 용지 칸이 dpi 칸과 같이 잠깁니다
  await clickFile(page, watch, config.first);
  resetGate(config.gate);
  await page.click('#batch-box button[data-batch-key="start"]');
  await page.waitForFunction(() => window.PlantimgApp.getState().batchPlan === true, null, { timeout: 30000 });
  await lib.settle(page, watch);
  await page.click('#batch-box button[data-batch-key="begin"]');
  await waitGate(config.gate, 1);
  await page.waitForFunction(() => window.PlantimgApp.getState().frozenBy !== '', null, { timeout: 30000 });
  await page.waitForTimeout(300);
  report.steps.batch_running = await read(page);
  fs.writeFileSync(gateFile(config.gate, 'go_all'), '');
  await waitBatchDone(page, watch);
  await record('batch_done');

  // 8) 창 크기·밝기마다 용지 줄의 자리와 디자인 점검
  for (const scheme of ['light', 'dark']) {
    await page.emulateMedia({ colorScheme: scheme });
    for (const [w, h] of SIZES) {
      await page.setViewportSize({ width: w, height: h });
      await page.waitForTimeout(400);
      await lib.settle(page, watch);
      const key = w + 'x' + h + '_' + scheme;
      report.layout[key] = await layout(page);
      await shot(page, config, 'p9_용지줄_' + key);
    }
  }
  await page.emulateMedia({ colorScheme: 'light' });
}

async function main() {
  const config = readConfig();
  const report = { steps: {}, layout: {}, error: null, watch: null, seconds: null };
  const started = Date.now();
  const pw = lib.loadPlaywright();
  if (!pw) {
    report.error = { after: null, message: 'Playwright 를 불러오지 못했습니다' };
    fs.writeFileSync(args.report, JSON.stringify(report, null, 1));
    process.exit(3);
  }
  const browser = await pw.chromium.launch();
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1,
                                               colorScheme: 'light', locale: 'ko-KR' });
    const page = await context.newPage();
    const watch = new lib.Watch(page, config.url);
    try {
      await lib.openPage(page, config.url);
      await flow(page, watch, report, config);
    } finally {
      report.watch = watch.summary();
      await context.close();
    }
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
