/* 색 범주(Phase 5) 화면 흐름을 처음부터 끝까지 돌리고, 본 것을 JSON 으로 적습니다(DESIGN_P5 6.3).

   tests/integration/test_app_color_e2e.py 가 부릅니다. 이 파일은 화면을 움직이고 본 것을 적기만 합니다.
   맞는지 틀린지는 파이썬 시험이 판단합니다(장면 정답, 엔진으로 센 표본색, 결과 폴더의 파일과 견줍니다).
   꼴은 tools/phase4_sg_e2e.js 와 같습니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase5_color_e2e.js --config <설정.json> --report <보고.json>
   설정(JSON)
     url     서버 주소(python -m plantimg.app --no-browser --port 0 --results <폴더> --my-recipes <폴더>)
     leaf    잎 장면 ㄱ: {path(사진 경로), categories(범주 순서), points({범주: [x, y]} 스포이트 점, 픽셀 가운데),
             checks({범주: [x, y]} 겹쳐 보기 화소를 볼 점. 배경 포함)}
     seed    낟알 장면 ㄴ: {path, categories, points}
     shots   (선택) 캡처를 둘 폴더. 캡처는 기기 픽셀 2배(deviceScaleFactor 2)입니다
   하는 일(밝은 화면, 1440 × 900)
     1 잎 장면 열기 → 2-1 종자 형태로 분석한 뒤 [수동 값]과 값을 넣자마자 레시피를 잎 변색·병반으로 바꿈(보내지 않은 설정을
     버림, 실패한 요청 없음) → 2 표본색 칸 → 3 표본 넷 찍기(분석 요청·작업 0번) → 5 Ctrl+Z·Ctrl+Y → 6 [찍기 끝내기]
     (분석 한 번) → 7 [색 범주]·진하기·화소 → 8 Ctrl+S 내보내기 → 9 레시피로 저장·덮어쓰기·새로 고침
     → 10 낟알 장면 종자 색 비율 → 11 레시피를 종자 형태로 되돌리고 잎 사진의 안내 → 14 1100 px → 12 어두운 화면
   보고(JSON)
     steps   {단계 이름: 그때 읽은 것}
     done    끝까지 갔으면 ['color']
     error   멈춘 곳과 까닭(없으면 null)
     watch   콘솔 오류·경고, 실패한 요청, 서버 밖으로 나간 요청(tools/phase4_lib.js 의 Watch)
     seconds 걸린 시간
   색 값을 이 파일에 적지 않습니다. 화소는 숫자 배열([r, g, b])로 읽어 보고에 적고 파이썬 시험이 견줍니다. */
'use strict';

const fs = require('fs');
const path = require('path');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const sel = lib.sel;

function readConfig() {
  if (!args.config || !args.report) {
    process.stderr.write('쓰는 법: node tools/phase5_color_e2e.js --config <설정.json> --report <보고.json>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

/** 색 범주 칸들을 글로 읽습니다(snapshot 에 없는 것). */
async function colorView(page) {
  return page.evaluate(() => {
    const byId = (id) => document.getElementById(id);
    const shown = (node) => Boolean(node) && !node.hidden && node.getClientRects().length > 0;
    const st = window.PlantimgApp.getState();
    return {
      recipeId: st.recipeId,
      photoRecipe: st.photoRecipe,
      recipeItems: Array.from(document.querySelectorAll('#recipe-list .recipe-item')).map((n) => ({
        id: n.dataset.recipeId, name: n.textContent.trim(), selected: n.getAttribute('aria-selected') === 'true',
        group: n.closest('[role="group"]').getAttribute('aria-label'),
        // 목록 칸 안에 다 보이는지(목록이 높이를 묶고 굴리므로 아래로 밀려 가려지지 않았는지)
        inView: (() => {
          const a = n.getBoundingClientRect();
          const b = byId('recipe-list').getBoundingClientRect();
          return a.top >= b.top - 0.5 && a.bottom <= b.bottom + 0.5;
        })(),
      })),
      samplesShown: shown(byId('samples-box')),
      methodShown: shown(byId('method-control')),
      thresholdShown: shown(byId('threshold-row')),
      guide: byId('samples-guide').textContent,
      missing: shown(byId('samples-missing')) ? byId('samples-missing').textContent : '',
      pick: st.samplePick,
      samplesMissing: st.samplesMissing,
      pickButton: {text: byId('sample-pick-button').textContent.trim(),
                   pressed: byId('sample-pick-button').getAttribute('aria-pressed')},
      categories: Array.from(document.querySelectorAll('#sample-category-list .category-row')).map((row) => ({
        name: row.dataset.category, selected: row.classList.contains('is-selected'),
        count: row.querySelector('.category-count').textContent,
        measured: Boolean(row.querySelector('.category-pick [data-measured-color]')),
      })),
      error: shown(byId('samples-error')) ? byId('samples-error').textContent : '',
      meanColorNote: shown(byId('mean-color-note')) ? byId('mean-color-note').textContent : '',
      mismatch: shown(byId('samples-recipe-box')) ? byId('samples-recipe-note').textContent : '',
      reanalyzeShown: shown(byId('recipe-reanalyze-button')),
      categoryButton: {shown: shown(byId('show-categories-button')),
                       pressed: byId('show-categories-button').getAttribute('aria-pressed')},
      legend: shown(byId('category-legend')) ? {
        items: Array.from(document.querySelectorAll('#legend-items .legend-item')).map((n) => n.textContent.trim()),
        chips: document.querySelectorAll('#legend-items [data-measured-color]').length,
        alpha: byId('category-alpha-readout').textContent,
        note: document.querySelector('#category-legend .legend-note').textContent,
        noteShown: shown(document.querySelector('#category-legend .legend-note')),
        // 둘째 문장은 [자세히] 안에 있습니다(Phase 8 P8-24): 펼침 글, 안의 글, 펼쳤는지
        more: (() => {
          const d = document.querySelector('#category-legend details.legend-more');
          return d ? {summary: d.querySelector('summary').textContent.trim(), open: d.open,
                      text: Array.from(d.children).filter((n) => n.tagName !== 'SUMMARY')
                        .map((n) => n.textContent.trim()).join(' ')} : null;
        })(),
      } : null,
      categoryShown: st.categoryShown,
      categoryAlpha: st.categoryAlpha,
      categoryReady: st.categoryReady,
      summaryCategory: shown(byId('summary-category-line')) ? byId('summary-category-line').textContent : '',
      summaryCategoryNote: shown(byId('summary-category-note')) ? byId('summary-category-note').textContent : '',
      heads: Array.from(document.querySelectorAll('#object-table-head th')).map((th) => th.textContent.trim()),
      saveShown: shown(byId('recipe-save-button')),
      toast: shown(byId('toast-box')) ? byId('toast-box').textContent : '',
    };
  });
}

/** 지금 사진의 정보와 결과(서버 값 그대로) */
async function apiImage(page) {
  return page.evaluate(async () => {
    const id = window.PlantimgApp.getState().currentId;
    const get = async (url) => {
      const res = await fetch(url, { cache: 'no-store' });
      return res.ok ? res.json() : null;
    };
    const info = await get('/api/images/' + encodeURIComponent(id));
    const result = info && info.analyzed ? await get('/api/images/' + encodeURIComponent(id) + '/result') : null;
    return { id: id, info: info, result: result };
  });
}

/** 요청 기록: 지금부터 나간 분석 요청과 작업 묻기의 수를 셉니다. */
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
      analyze: part.filter((r) => r.method === 'POST' && /\/analyze$/.test(r.path) && !r.status).length,
      jobs: part.filter((r) => /^\/api\/jobs\//.test(r.path) && !r.status).length,
      samples: part.filter((r) => r.method === 'POST' && /\/samples$/.test(r.path) && !r.status).length,
      failed: part.filter((r) => r.status >= 400).map((r) => r.status + ' ' + r.method + ' ' + r.path),
    };
  };
  return log;
}

/** 사진 좌표 (x, y) 를 화면에서 누릅니다(맞춤 보기에서). */
async function clickImage(page, x, y) {
  await lib.waitViewerIdle(page);
  const at = await page.evaluate(([ix, iy]) => {
    const viewer = window.PlantimgApp.getViewer();
    const box = document.getElementById('photo-view').getBoundingClientRect();
    const p = viewer.imageToScreen(ix, iy);
    return { x: box.left + p[0], y: box.top + p[1] };
  }, [x, y]);
  await page.mouse.click(at.x, at.y);
}

/** 타일 캔버스(겹쳐 보기가 그려지는 층)에서 사진 좌표 (x, y) 자리의 기기 픽셀 하나 [r, g, b, a] */
async function tilePixel(page, x, y) {
  await lib.waitViewerIdle(page);
  return page.evaluate(([ix, iy]) => {
    const viewer = window.PlantimgApp.getViewer();
    const dpr = viewer.getState().devicePixelRatio;
    const p = viewer.imageToScreen(ix, iy);
    const canvas = document.getElementById('photo-view').querySelector('canvas[data-layer="tiles"]');
    const copy = document.createElement('canvas');
    copy.width = 1;
    copy.height = 1;
    const ctx = copy.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(canvas, Math.floor(p[0] * dpr), Math.floor(p[1] * dpr), 1, 1, 0, 0, 1, 1);
    return Array.from(ctx.getImageData(0, 0, 1, 1).data);
  }, [x, y]);
}

/** 겹쳐 보기 그림(PNG)을 쪽 안에서 받아 풀고, 사진 좌표 점들의 [r, g, b, a] 와 그림 크기를 돌려줍니다. */
async function overlayPixels(page, points) {
  return page.evaluate(async (pts) => {
    const st = window.PlantimgApp.getState();
    const token = document.querySelector('meta[name="plantimg-token"]').getAttribute('content');
    const base = '/api/images/' + encodeURIComponent(st.currentId);
    const result = await (await fetch(base + '/result', { cache: 'no-store' })).json();
    const info = await (await fetch(base, { cache: 'no-store' })).json();
    const aid = result.category_overlay.analysis_id;
    const res = await fetch(base + '/category-overlay?analysis=' + encodeURIComponent(String(aid)),
      { headers: { 'X-Plantimg-Token': token }, cache: 'no-store' });
    const bitmap = await createImageBitmap(await res.blob());
    const canvas = new OffscreenCanvas(bitmap.width, bitmap.height);
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(bitmap, 0, 0);
    const out = {};
    for (const name of Object.keys(pts)) {
      const px = Math.floor(pts[name][0] * bitmap.width / info.width);
      const py = Math.floor(pts[name][1] * bitmap.height / info.height);
      out[name] = Array.from(ctx.getImageData(px, py, 1, 1).data);
    }
    return { status: res.status, size: [bitmap.width, bitmap.height], image: [info.width, info.height],
             overlay: result.category_overlay, categories: result.categories, pixels: out };
  }, points);
}

async function waitSamplesIdle(page, watch) {
  await page.waitForFunction(() => window.PlantimgApp.getState().busy.indexOf('samples') < 0, null,
    { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
}

async function chooseRecipe(page, watch, id) {
  await page.click('#recipe-list .recipe-item[data-recipe-id="' + id + '"]');
  await page.waitForFunction((want) => window.PlantimgApp.getState().recipeId === want, id,
    { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
}

async function openPhoto(page, watch, file) {
  const before = await page.evaluate(() => window.PlantimgApp.getState().currentId);
  const empty = await page.evaluate(() => document.body.dataset.view === 'empty');
  await lib.pastePath(page, empty ? 'empty-path-input' : 'path-input', file);
  await page.waitForFunction((old) => {
    const st = window.PlantimgApp.getState();
    return st.currentId && st.currentId !== old && !st.loading;
  }, before, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await lib.waitTiles(page);
}

/** 범주 순서대로 표본을 찍습니다. 찍을 때마다 답을 기다리고 고른 범주를 적습니다. */
async function pickAll(page, watch, scene, flow, shotsAt) {
  const after = [];
  for (let k = 0; k < scene.categories.length; k += 1) {
    const name = scene.categories[k];
    const before = await page.evaluate(() => window.PlantimgApp.getState().samplePick.category);
    if (before !== name) {
      await page.click('#sample-category-list .category-row[data-category="' + name + '"] .category-pick');
      await lib.settle(page, watch);
    }
    const p = scene.points[name];
    await clickImage(page, p[0], p[1]);
    await page.waitForFunction((want) => {
      const st = window.PlantimgApp.getState();
      return st.samplesMissing.indexOf(want) < 0 && st.busy.indexOf('samples') < 0;
    }, name, { timeout: lib.WAIT_MS });
    await waitSamplesIdle(page, watch);
    const view = await colorView(page);
    after.push({ name: name, selectedAfter: view.pick.category, missing: view.samplesMissing });
    if (shotsAt && shotsAt[k]) {
      await flow.shot(shotsAt[k]);
    }
  }
  return after;
}

class Flow {
  constructor(page, watch, report, shots) {
    this.page = page;
    this.watch = watch;
    this.report = report;
    this.shots = shots;
  }

  async record(name, extra, options) {
    const o = options || {};
    await lib.settle(this.page, this.watch);
    const step = { snap: await lib.snapshot(this.page), color: await colorView(this.page) };
    if (o.api) {
      step.api = await apiImage(this.page);
    }
    if (o.audit) {
      step.audit = await lib.designAudit(this.page);
      step.problems = lib.auditProblems(step.audit);
    }
    this.report.steps[name] = Object.assign(step, extra || {});
    return step;
  }

  async shot(file) {
    if (this.shots) {
      await lib.settle(this.page, this.watch);
      await lib.waitViewerIdle(this.page);
      await this.page.screenshot({ path: path.join(this.shots, file) });
    }
  }

  /** 캡처 한 장의 픽셀 감사(사진 칸과 표본색 칩을 빼고). 캡처는 남기지 않아도 합니다. */
  async pixels(helper, audit) {
    const png = await this.page.screenshot();
    const view = await this.page.evaluate(() => {
      const box = document.getElementById('photo-view').getBoundingClientRect();
      return [box.left, box.top, box.right, box.bottom].concat([window.devicePixelRatio || 1]);
    });
    const r = view[4];
    const rects = [[Math.floor(view[0] * r), Math.floor(view[1] * r), Math.ceil(view[2] * r), Math.ceil(view[3] * r)]]
      .concat(await lib.measuredRects(this.page));
    const out = await lib.pixelAudit(helper, png, rects, lib.allowedHues(audit.tokens));
    out.excluded = rects.length;
    return out;
  }
}

async function flowColor(page, watch, report, config, helper) {
  const flow = new Flow(page, watch, report, config.shots);
  const log = requestLog(page);
  const leaf = config.leaf;
  const seed = config.seed;

  // 1) 잎 장면 열기. 처음 레시피는 종자 형태
  await openPhoto(page, watch, leaf.path);
  await lib.waitStatus(page, 'ready');
  await flow.record('opened', null, { api: true });

  // 2-1) 종자 형태로 분석 → [수동 값]과 값 → 0.5초 안에 레시피를 잎 변색·병반으로
  await page.click(sel('analyze-button'));
  await lib.waitStatus(page, 'analyzed');
  await flow.record('seed_analyzed');
  await page.click(sel('method-control') + ' .seg[data-value="manual"]');
  await page.fill(sel('manual-input'), '30');
  const mark21 = log.mark();
  const t0 = Date.now();
  await page.click('#recipe-list .recipe-item[data-recipe-id="leaf_lesion"]');
  const clickedMs = Date.now() - t0;
  await page.waitForFunction(() => window.PlantimgApp.getState().recipeId === 'leaf_lesion', null,
    { timeout: lib.WAIT_MS });
  const toastText = await page.evaluate(() => document.getElementById('toast-box').textContent);
  await page.waitForTimeout(2000);
  await lib.settle(page, watch);
  await flow.record('recipe_switched', { requests: log.since(mark21), toast: toastText, clickedMs: clickedMs },
    { api: true, audit: true });
  await flow.shot('p5_01_recipe.png');

  // 3) 표본 찍기. 찍는 동안 분석 요청·작업이 없어야 합니다
  const mark3 = log.mark();
  await page.click(sel('sample-pick-button'));
  await lib.settle(page, watch);
  await flow.record('pick_started');
  const picked = await pickAll(page, watch, leaf, flow, { 1: 'p5_02_picking.png', 3: 'p5_03_samples_done.png' });
  await flow.record('picked', { picked: picked, requests: log.since(mark3) }, { api: true, audit: true });

  // 5) 되돌리기·다시 하기(표본 하나)
  await page.focus(sel('photo-view'));
  await page.keyboard.press('Control+z');
  await page.waitForFunction(() => window.PlantimgApp.getState().samplesMissing.length === 1, null,
    { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await flow.record('undone');
  await page.keyboard.press('Control+y');
  await page.waitForFunction(() => window.PlantimgApp.getState().samplesMissing.length === 0, null,
    { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await flow.record('redone', { requests: log.since(mark3) });

  // 6) [찍기 끝내기] → 분석 한 번
  const mark6 = log.mark();
  await page.click(sel('sample-pick-button'));
  await lib.waitStatus(page, 'analyzed');
  await lib.waitRows(page, leaf.objects);
  await flow.record('analyzed', { requests: log.since(mark6) }, { api: true, audit: true });
  await flow.shot('p5_04_result.png');

  // 7) [색 범주] 켜기 → 범례·진하기, 화소
  await page.click(sel('show-categories-button'));
  await page.waitForFunction(() => window.PlantimgApp.getState().categoryReady, null, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  const overlayStep = await flow.record('overlay60', null, { audit: true });
  overlayStep.pixelAudit = await flow.pixels(helper, overlayStep.audit);
  overlayStep.overlay = await overlayPixels(page, leaf.checks);
  await flow.shot('p5_05_overlay60.png');
  // 윤곽·번호를 끄고(겹침 층이 화소를 가리지 않게) 진하기 100 과 0 에서 타일 층 화소를 읽습니다
  await page.click(sel('show-outlines-button'));
  await page.click(sel('show-numbers-button'));
  for (let k = 0; k < 4; k += 1) {
    await page.click(sel('category-alpha-up'));
  }
  await lib.settle(page, watch);
  const at100 = {};
  for (const name of Object.keys(leaf.checks)) {
    at100[name] = await tilePixel(page, leaf.checks[name][0], leaf.checks[name][1]);
  }
  await flow.record('overlay100', { tile: at100 });
  await flow.shot('p5_06_overlay100.png');
  for (let k = 0; k < 10; k += 1) {
    await page.click(sel('category-alpha-down'));
  }
  await lib.settle(page, watch);
  const at0 = {};
  for (const name of Object.keys(leaf.checks)) {
    at0[name] = await tilePixel(page, leaf.checks[name][0], leaf.checks[name][1]);
  }
  await flow.record('overlay0', { tile: at0 });
  for (let k = 0; k < 6; k += 1) {
    await page.click(sel('category-alpha-up'));
  }
  await page.click(sel('show-outlines-button'));
  await page.click(sel('show-numbers-button'));
  await lib.settle(page, watch);

  // 14) 1100 px: 7 번 상태와 표본색 칸이 열린 상태
  await page.setViewportSize({ width: 1100, height: 900 });
  await lib.settle(page, watch);
  await lib.waitViewerIdle(page);
  const narrow = await flow.record('w1100', null, { audit: true });
  narrow.legendInside = await page.evaluate(() => {
    const a = document.getElementById('category-legend').getBoundingClientRect();
    const b = document.getElementById('photo-stage').getBoundingClientRect();
    return a.left >= b.left && a.right <= b.right && a.top >= b.top && a.bottom <= b.bottom;
  });
  await flow.shot('p5_10_1100.png');
  await page.setViewportSize({ width: 1440, height: 900 });
  await lib.settle(page, watch);

  // 8) 내보내기(Ctrl+S)
  const beforeExport = await page.evaluate(() => document.getElementById('export-folder-name').textContent);
  await page.focus(sel('object-table'));
  await page.keyboard.press('Control+s');
  await page.waitForFunction((old) => {
    const name = document.getElementById('export-folder-name').textContent;
    return name && name !== old;
  }, beforeExport, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  const exported = await page.evaluate(async () => (await (await fetch('/api/state', { cache: 'no-store' })).json())
    .last_export);
  await flow.record('exported', { lastExport: exported }, { api: true });

  // 9) 레시피로 저장 → 같은 이름으로 다시 → 덮어쓰기 → 새로 고침
  const saveName = config.saveName;
  await page.click(sel('recipe-save-button'));
  await page.fill(sel('recipe-save-name'), saveName);
  await page.click(sel('recipe-save-apply'));
  await page.waitForFunction(() => document.getElementById('recipe-save-box').hidden, null, { timeout: lib.WAIT_MS });
  const savedToast = await page.evaluate(() => document.getElementById('toast-box').textContent);
  await lib.settle(page, watch);
  // 같은 이름으로 다시 저장하면 서버가 409(recipe_exists)로 답하고 화면이 덮어쓸지 묻습니다(기대한 응답)
  watch.expect(409, 'POST', /^\/api\/recipes$/);
  await page.click(sel('recipe-save-button'));
  await page.fill(sel('recipe-save-name'), saveName);
  await page.click(sel('recipe-save-apply'));
  await page.waitForFunction(() => !document.getElementById('recipe-overwrite-box').hidden, null,
    { timeout: lib.WAIT_MS });
  const askText = await page.evaluate(() => document.getElementById('recipe-overwrite-text').textContent);
  await page.click(sel('recipe-overwrite-button'));
  await page.waitForFunction(() => document.getElementById('recipe-save-box').hidden, null, { timeout: lib.WAIT_MS });
  const overwrittenToast = await page.evaluate(() => document.getElementById('toast-box').textContent);
  await page.reload();
  await page.waitForFunction(() => Boolean(window.PlantimgApp) && document.fonts.status === 'loaded');
  await lib.settle(page, watch);
  await lib.waitTiles(page);
  await flow.record('saved', { savedToast: savedToast, askText: askText, overwrittenToast: overwrittenToast });

  // 10) 낟알 장면: 종자 색 비율로 세 점 찍고 분석
  await openPhoto(page, watch, seed.path);
  await chooseRecipe(page, watch, 'seed_color');
  await page.click(sel('sample-pick-button'));
  await lib.settle(page, watch);
  const seedPicked = await pickAll(page, watch, seed, flow, null);
  await page.click(sel('sample-pick-button'));
  await lib.settle(page, watch);
  await page.click(sel('analyze-button'));
  await lib.waitStatus(page, 'analyzed');
  await lib.waitRows(page, seed.objects);
  await flow.record('seed_color', { picked: seedPicked }, { api: true });
  await flow.shot('p5_07_seed_color.png');

  // 11) 레시피를 종자 형태로 되돌리고 잎 사진을 보면 안내와 [지금 레시피로 다시 분석]
  await chooseRecipe(page, watch, 'seed_shape');
  await page.click('#file-list .file-item[data-image-id]:not([aria-selected="true"])');
  await page.waitForFunction(() => {
    const st = window.PlantimgApp.getState();
    return st.photoRecipe === 'leaf_lesion' && !st.loading;
  }, null, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await lib.waitTiles(page);
  await flow.record('mismatch', null, { audit: true });
  await flow.shot('p5_08_mismatch.png');
}

/** 12) 어두운 화면: 같은 서버에서 잎 사진(분석함)을 열고 겹쳐 보기를 켠 화면 한 장 */
async function flowDark(browser, config, report, helper) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2,
                                             colorScheme: 'dark' });
  const page = await context.newPage();
  const watch = new lib.Watch(page, config.url);
  try {
    await lib.openPage(page, config.url);
    await page.waitForFunction(() => window.PlantimgApp.getState().currentId, null, { timeout: lib.WAIT_MS });
    await lib.settle(page, watch);
    await lib.waitTiles(page);
    await page.click(sel('show-categories-button'));
    await page.waitForFunction(() => window.PlantimgApp.getState().categoryReady, null, { timeout: lib.WAIT_MS });
    await lib.settle(page, watch);
    const flow = new Flow(page, watch, report, config.shots);
    const step = await flow.record('dark', null, { audit: true });
    step.pixelAudit = await flow.pixels(helper, step.audit);
    await flow.shot('p5_09_overlay_dark.png');
  } finally {
    report.watch.dark = watch.summary();
    await context.close();
  }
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
  let current = 'color';
  try {
    const helperContext = await browser.newContext();
    const helper = await helperContext.newPage();
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2,
                                               colorScheme: 'light' });
    const page = await context.newPage();
    const watch = new lib.Watch(page, config.url);
    try {
      await lib.openPage(page, config.url);
      await flowColor(page, watch, report, config, helper);
    } finally {
      report.watch.color = watch.summary();
      await context.close();
    }
    current = 'dark';
    await flowDark(browser, config, report, helper);
    await helperContext.close();
    report.done.push('color');
  } catch (e) {
    const last = Object.keys(report.steps).pop() || null;
    report.error = { flow: current, after: last, message: String((e && e.stack) || e) };
  } finally {
    await browser.close();
    report.seconds = (Date.now() - started) / 1000;
    fs.writeFileSync(args.report, JSON.stringify(report, null, 1));
  }
  process.exit(report.error ? 1 : 0);
}

main();
