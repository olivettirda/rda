/* 레시피 파일에 settings 가 적혀 있을 때 [기본값 쓰기]가 화면에 보이는 값과 서버가 쓰는 값이 같은지 보는 화면 흐름입니다
   (합치기 검증 재수정 SEAM-U1, 2026-12-10).

   tests/integration/test_app_recipe_reset_e2e.py 가 부릅니다. 이 파일은 화면을 움직이고 본 것을 적기만 합니다.
   맞는지 틀린지는 파이썬 시험이 판단합니다(레시피 파일의 값, 엔진으로 다시 잰 값과 견줍니다).
   기존 흐름(tools/phase4_e2e.js, tools/phase4_sg_e2e.js)과 따로 둡니다. 그 흐름들의 시간 상한을 건드리지 않으려는 것입니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase4_recipe_e2e.js --config <설정.json> --report <보고.json>
   설정(JSON)
     url    서버 주소. 레시피 파일의 설정으로 띄운 서버입니다(python tests/integration/recipe_server.py <레시피.json> <결과 폴더>)
     photo  열 사진의 경로(합성 사진입니다)
     typed  분석 전에 세기 칸에 넣어 볼 값(글). 레시피 파일 값·엔진 기본값과 다른 값을 줍니다
     thin   분석 뒤에 세기 칸에 넣어 다시 분석할 값(글)
   하는 일(한 서버, 밝은 화면, 1440 × 900)
     열기(분석 전) → 세기 칸에 typed 를 넣고 분리·구멍 메우기 토글을 누름(보내지 않고 기억만) → [기본값 쓰기](분석 전) → [분석]
     → 세기 칸에 thin + Enter(다시 분석) → [기본값 쓰기](분석한 사진: 바로 다시 분석)
   칸에 값을 넣을 때는 page.fill 로 한 번에 넣습니다(tools/phase4_sg_e2e.js 와 같음).
   보고(JSON)
     steps   {단계 이름: 그때 화면에서 읽은 것}. toggles 는 토글 셋의 aria-checked, thin 은 까락·지경 제거 칸,
             minArea 는 최소 면적 칸, app 은 PlantimgApp.getState() 의 thin, recipe 는 /api/state 의 레시피 설정·엔진 기본값,
             result 는 분석한 사진이면 그때 서버의 결과(GET /api/images/<id>/result)에서 고른 것
     error   멈춘 곳과 까닭(없으면 null)
     watch   콘솔 오류·경고, 실패한 요청, 서버 밖으로 나간 요청(tools/phase4_lib.js 의 Watch)
     seconds 걸린 시간 */
'use strict';

const fs = require('fs');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const sel = lib.sel;

function readConfig() {
  if (!args.config || !args.report) {
    process.stderr.write('쓰는 법: node tools/phase4_recipe_e2e.js --config <설정.json> --report <보고.json>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

/** 물체 분리 설정 칸을 글로 읽고, 서버의 레시피와(분석한 사진이면) 결과를 함께 적습니다. */
async function read(page) {
  return page.evaluate(async () => {
    const byId = (id) => document.getElementById(id);
    const shown = (node) => Boolean(node) && !node.hidden && node.getClientRects().length > 0;
    const txt = (id) => (shown(byId(id)) ? byId(id).innerText.replace(/\s+/g, ' ').trim() : '');
    const app = window.PlantimgApp.getState();
    const state = await (await fetch('/api/state', { cache: 'no-store' })).json();
    const kernel = document.querySelector('[id="thin-kernel-control"] .seg[aria-checked="true"]');
    let result = null;
    if (document.body.dataset.status === 'analyzed') {
      const url = '/api/images/' + encodeURIComponent(app.currentId) + '/result';
      const got = await (await fetch(url, { cache: 'no-store' })).json();
      result = {
        given: got.settings.given, resolved: got.settings.resolved, thin: got.thin, minArea: got.min_area,
        rows: got.rows.length, thinRemovedPx: got.counts.thin_removed_px,
        thinRemovedPieces: got.counts.thin_removed_pieces,
      };
    }
    return {
      status: document.body.dataset.status,
      toggles: {
        split: byId('split-toggle').getAttribute('aria-checked'),
        fill: byId('fill-toggle').getAttribute('aria-checked'),
        exclude_edges: byId('edges-toggle').getAttribute('aria-checked'),
      },
      toggleWords: { split: txt('split-state'), fill: txt('fill-state'), exclude_edges: txt('edges-state') },
      thin: {
        shown: shown(byId('thin-box')), value: byId('thin-input').value, kernel: kernel ? kernel.dataset.value : null,
        help: txt('thin-help'), rectNote: txt('thin-rect-note'), scope: txt('thin-scope'), removed: txt('thin-removed'),
        error: txt('thin-error'),
      },
      minArea: { value: byId('min-area-input').value, unit: txt('min-area-unit'), note: txt('min-area-note') },
      app: app.thin || null,
      tableDimmed: byId('table-scroll').classList.contains('is-dimmed'),
      recipe: { settings: state.recipe.settings, defaults: state.recipe.defaults },
      result: result,
    };
  });
}

async function version(page) {
  return page.evaluate(() => Number(document.body.dataset.version || 0));
}

async function waitAnalyzedAfter(page, watch, before) {
  await page.waitForFunction((old) => Number(document.body.dataset.version || 0) > old
    && document.body.dataset.status === 'analyzed' && document.body.dataset.analyzing !== 'true', before,
  { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
}

/** 글 칸을 떠납니다. 칸에 포커스가 있는 동안에는 화면이 칸의 글을 고치지 않으므로, 떠난 뒤에 서버 값이 보이는지 읽습니다. */
async function leaveField(page) {
  await page.evaluate(() => {
    if (document.activeElement && document.activeElement !== document.body) {
      document.activeElement.blur();
    }
  });
}

async function flow(page, watch, report, config) {
  const record = async (name) => {
    await lib.settle(page, watch);
    report.steps[name] = await read(page);
  };
  // 1) 열기: 분석 전에는 레시피 파일의 값이 보입니다
  await lib.pastePath(page, 'empty-path-input', config.photo);
  await lib.waitStatus(page, 'ready');
  await lib.waitTiles(page);
  await record('opened');

  // 2) 분석 전에 값을 고칩니다(보내지 않고 기억만 합니다): 세기 칸에 typed, 분리 토글과 구멍 메우기 토글을 한 번씩
  await page.fill(sel('thin-input'), config.typed);
  await page.click(sel('split-toggle'));                  // 세기 칸을 떠나 토글로 갑니다(칸은 기억한 값을 다시 보입니다)
  await page.click(sel('fill-toggle'));
  await record('typed_before_analysis');

  // 3) 분석 전 [기본값 쓰기]: 서버가 쓸 값(레시피 파일의 값)이 보여야 합니다
  await page.click(sel('settings-reset-button'));
  await record('reset_before_analysis');

  // 4) [분석]: 서버가 실제로 쓴 값
  let before = await version(page);
  await page.click(sel('analyze-button'));
  await waitAnalyzedAfter(page, watch, before);
  await record('analyzed_after_reset');

  // 5) 분석한 사진에서 세기를 바꿉니다(다시 분석)
  before = await version(page);
  await page.fill(sel('thin-input'), config.thin);
  await page.keyboard.press('Enter');
  await waitAnalyzedAfter(page, watch, before);
  await leaveField(page);
  await record('thin_changed');

  // 6) 분석한 사진에서 [기본값 쓰기]: 바로 다시 분석하고, 레시피 파일의 값으로 돌아옵니다
  before = await version(page);
  await page.click(sel('settings-reset-button'));
  await waitAnalyzedAfter(page, watch, before);
  await record('reset_after_analysis');
}

async function main() {
  const config = readConfig();
  const report = { steps: {}, error: null, watch: null, seconds: null };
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
                                               colorScheme: 'light' });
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
