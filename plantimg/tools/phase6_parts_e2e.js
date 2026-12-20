/* 부분 영역(Phase 6) 화면 흐름을 처음부터 끝까지 돌리고, 본 것을 JSON 으로 적습니다(DESIGN_P6 7.6).

   tests/integration/test_app_parts_e2e.py 가 부릅니다. 이 파일은 화면을 움직이고 본 것을 적기만 합니다.
   맞는지 틀린지는 파이썬 시험이 판단합니다(장면 정답, 돌려받은 꼭짓점을 파이썬으로 다시 센 값, 결과 폴더의 파일).
   꼴은 tools/phase5_color_e2e.js 와 같습니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase6_parts_e2e.js --config <설정.json> --report <보고.json>
   설정(JSON)
     url     서버 주소(python -m plantimg.app --no-browser --port 0 --results <폴더> --my-recipes <폴더>
             --regions <폴더>/영역)
     color   '배 낟알(색)': {path, categories, points({범주: [x, y]})}
     draw    '배 낟알(그리기)': {path, categories, points, rects([{points: [[x, y] ×4]}] 낟알 셋 안의 네모)}
     stem    '줄기 단면': {path, categories(레시피 범주), extra(더할 범주 이름), points}
     shots   (선택) 캡처를 둘 폴더. 캡처는 기기 픽셀 2배(deviceScaleFactor 2)입니다
   하는 일(밝은 화면, 1440 × 900)
     (차례는 B·G → F → A → C → D·E 입니다. 표본색은 레시피마다 함께 쓰므로 G 를 '배' 표본이 없을 때 봅니다)
     A 배 색으로: 열기 → 레시피 '배 면적비' → 표본 셋 → 분석 → 표·사진 위 영역·도움말 → 1100 px 캡처
     B·G 직접 그리기: 열기 → 레시피 → 분석 전에 [직접 그리기](모자란 범주에서 '배'가 빠짐) → 표본 둘 → 분석
       → [영역 그리기] → 네모 하나(마지막 꼭짓점 두 번 누름) → 그리기 중 캡처·Enter 로 닫기 → Esc → Ctrl+Z
       (꼭짓점 지움) → 점 없을 때 Ctrl+Z·Ctrl+Y(영역 되돌림·다시 함)
     F 순서: 닫은 직후 Ctrl+Z(답 뒤 한 번), 다각형 셋 빠르게(대기열), 그리던 중 Ctrl+S(꼭짓점 남음, 끝난 뒤 Enter),
       한글 입력기 조합 중 Enter(닫지 않음)
     C 줄기 단면: 열기 → 레시피 '줄기 단면' → [범주 더하기] → 표본 셋 → 분석
     D 내보내기(Ctrl+S) → E 줄기 사진을 '종자 형태'로 바꿈(부분 영역 칸이 숨음)
   보고(JSON)
     steps   {단계 이름: 그때 읽은 것}
     done    끝까지 갔으면 ['parts']
     error   멈춘 곳과 까닭(없으면 null)
     watch   콘솔 오류·경고, 실패한 요청, 서버 밖으로 나간 요청(tools/phase4_lib.js 의 Watch)
     seconds 걸린 시간 */
'use strict';

const fs = require('fs');
const path = require('path');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const sel = lib.sel;

function readConfig() {
  if (!args.config || !args.report) {
    process.stderr.write('쓰는 법: node tools/phase6_parts_e2e.js --config <설정.json> --report <보고.json>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

/** 부분 영역 칸·표·고른 물체 칸을 글로 읽습니다(snapshot 에 없는 것). */
async function partsView(page) {
  return page.evaluate(() => {
    const byId = (id) => document.getElementById(id);
    const shown = (node) => Boolean(node) && !node.hidden && node.getClientRects().length > 0;
    const st = window.PlantimgApp.getState();
    const heads = Array.from(document.querySelectorAll('#object-table-head th')).map((th) => ({
      name: (th.querySelector('.th-name') || th).textContent.trim(),
      unit: th.querySelector('.th-unit') ? th.querySelector('.th-unit').textContent.trim() : '',
    }));
    const rows = {};
    for (const tr of document.querySelectorAll('#object-table-body tr')) {
      const cells = Array.from(tr.children);
      const row = {};
      heads.forEach((h, i) => {
        const td = cells[i];
        row[h.name] = td ? {text: td.textContent, clipped: td.scrollWidth > td.clientWidth + 1} : null;
      });
      rows[tr.dataset.label] = row;
    }
    const seg = Array.from(document.querySelectorAll('#part-source-control .seg'));
    return {
      state: st.parts,
      samplesMissing: st.samplesMissing,
      recipeId: st.recipeId,
      busy: st.busy,
      boxShown: shown(byId('parts-box')),
      guide: shown(byId('parts-guide')) ? byId('parts-guide').textContent : '',
      embryoShown: shown(byId('embryo-controls')),
      lumenNote: shown(byId('lumen-note')) ? byId('lumen-note').textContent : '',
      source: seg.filter((n) => n.getAttribute('aria-checked') === 'true').map((n) => n.dataset.value)[0] || null,
      sourceRole: byId('part-source-control').getAttribute('role'),
      sourceRadios: seg.map((n) => [n.getAttribute('role'), n.dataset.value, n.textContent.trim(), n.disabled]),
      drawToolsShown: shown(byId('draw-tools')),
      drawButton: {pressed: byId('region-draw-button').getAttribute('aria-pressed'),
                   disabled: byId('region-draw-button').disabled},
      brush: {disabled: byId('region-brush-button').disabled,
              describedby: byId('region-brush-button').getAttribute('aria-describedby'),
              note: byId('region-brush-note').textContent, noteShown: shown(byId('region-brush-note'))},
      drawHint: shown(byId('draw-samples-hint')) ? byId('draw-samples-hint').textContent : '',
      clearShown: shown(byId('region-clear-row')),
      clearAllDisabled: byId('region-clear-all-button').disabled,
      orphansShown: shown(byId('region-clear-orphans-button')),
      fileNote: shown(byId('region-file-note')) ? byId('region-file-note').textContent : '',
      error: shown(byId('parts-error')) ? byId('parts-error').textContent : '',
      helpSummary: byId('area-ratio-help').querySelector('summary').textContent.trim(),
      helpText: byId('area-ratio-help-text').textContent,
      analyzeDisabled: byId('analyze-button').disabled,
      heads: heads,
      rows: rows,
      tableCompact: byId('object-table').classList.contains('is-compact'),
      selected: shown(byId('selected-box')) ? byId('selected-box').innerText : byId('selected-box').textContent,
      notices: byId('notice-list') ? byId('notice-list').textContent : '',
      summary: byId('summary-line') ? byId('summary-line').textContent : '',
      live: Array.from(document.querySelectorAll('[aria-live]')).map((n) => n.textContent).join(' | '),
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

/** 요청 기록: 실패한 요청과 영역 요청 수를 셉니다. */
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
      regions: part.filter((r) => r.method === 'POST' && /\/regions$/.test(r.path) && !r.status).length,
      undo: part.filter((r) => r.method === 'POST' && /\/undo$/.test(r.path) && !r.status).length,
      analyze: part.filter((r) => r.method === 'POST' && /\/analyze$/.test(r.path) && !r.status).length,
      failed: part.filter((r) => r.status >= 400).map((r) => r.status + ' ' + r.method + ' ' + r.path),
    };
  };
  return log;
}

/** 사진 좌표 (x, y) 의 화면 자리(쪽 기준 CSS px) */
async function screenPoint(page, x, y) {
  return page.evaluate(([ix, iy]) => {
    const viewer = window.PlantimgApp.getViewer();
    const box = document.getElementById('photo-view').getBoundingClientRect();
    const p = viewer.imageToScreen(ix, iy);
    return { x: box.left + p[0], y: box.top + p[1] };
  }, [x, y]);
}

async function clickImage(page, x, y, options) {
  await lib.waitViewerIdle(page);
  const at = await screenPoint(page, x, y);
  await page.mouse.click(at.x, at.y, options);
}

/** 겹침 캔버스(윤곽·부분 영역이 그려지는 층)에서 사진 좌표 (x, y) 자리의 기기 픽셀 하나 [r, g, b, a] */
async function overlayPixel(page, x, y) {
  await lib.waitViewerIdle(page);
  return page.evaluate(([ix, iy]) => {
    const viewer = window.PlantimgApp.getViewer();
    const dpr = viewer.getState().devicePixelRatio;
    const p = viewer.imageToScreen(ix, iy);
    const canvas = document.getElementById('photo-view').querySelector('canvas[data-layer="overlay"]');
    const copy = document.createElement('canvas');
    copy.width = 1;
    copy.height = 1;
    const ctx = copy.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(canvas, Math.floor(p[0] * dpr), Math.floor(p[1] * dpr), 1, 1, 0, 0, 1, 1);
    return Array.from(ctx.getImageData(0, 0, 1, 1).data);
  }, [x, y]);
}

async function waitParts(page, watch, test, arg) {
  await page.waitForFunction(test, arg, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
}

async function chooseRecipeByName(page, watch, name) {
  const id = await page.evaluate((want) => {
    const item = Array.from(document.querySelectorAll('#recipe-list .recipe-item'))
      .find((n) => n.textContent.trim() === want);
    return item ? item.dataset.recipeId : null;
  }, name);
  if (!id) {
    throw new Error('레시피 목록에 없습니다: ' + name);
  }
  await page.click('#recipe-list .recipe-item[data-recipe-id="' + id + '"]');
  await page.waitForFunction((want) => window.PlantimgApp.getState().recipeId === want, id, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  return id;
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

/** 범주 순서대로 표본을 찍습니다(찍기 켜기·끄기 포함). 찍을 때마다 답을 기다립니다. */
async function pickAll(page, watch, categories, points) {
  await page.click(sel('sample-pick-button'));
  await lib.settle(page, watch);
  for (const name of categories) {
    const before = await page.evaluate(() => window.PlantimgApp.getState().samplePick.category);
    if (before !== name) {
      await page.click('#sample-category-list .category-row[data-category="' + name + '"] .category-pick');
      await lib.settle(page, watch);
    }
    const p = points[name];
    await clickImage(page, p[0], p[1]);
    await page.waitForFunction((want) => {
      const st = window.PlantimgApp.getState();
      return st.samplesMissing.indexOf(want) < 0 && st.busy.indexOf('samples') < 0;
    }, name, { timeout: lib.WAIT_MS });
    await lib.settle(page, watch);
  }
  await page.click(sel('sample-pick-button'));       // 찍기 끝내기(분석 전 사진이면 분석하지 않음)
  await lib.settle(page, watch);
}

async function analyze(page, watch, rows) {
  await page.click(sel('analyze-button'));
  await lib.waitStatus(page, 'analyzed');
  await lib.waitRows(page, rows);
  await lib.settle(page, watch);
}

/** 영역 수가 want 가 되고 영역 요청·대기열이 다 끝날 때까지 */
async function waitRegions(page, watch, want) {
  await waitParts(page, watch, (n) => {
    const st = window.PlantimgApp.getState();
    return st.parts.regions === n && !st.parts.draining && st.parts.queued === 0 && st.busy.length === 0;
  }, want);
}

/** 꼭짓점 여럿을 차례로 누릅니다(닫지 않음). */
async function clickVertices(page, points) {
  for (const p of points) {
    await clickImage(page, p[0], p[1]);
  }
}

/** 다각형 가운데가 든 물체의 번호(결과 행의 경계 상자로 찾습니다) */
async function labelAt(page, points) {
  const mid = polygonMiddle(points);
  return page.evaluate(async (at) => {
    const id = window.PlantimgApp.getState().currentId;
    const result = await (await fetch('/api/images/' + encodeURIComponent(id) + '/result', { cache: 'no-store' }))
      .json();
    const row = result.rows.find((r) => at[0] >= r.bbox[0] && at[0] <= r.bbox[0] + r.bbox[2]
      && at[1] >= r.bbox[1] && at[1] <= r.bbox[1] + r.bbox[3]);
    return row ? row.label : null;
  }, mid);
}

/** 지연을 넣은 길(page.route). 영역 요청이나 내보내기 요청의 답을 늦춰 '답을 기다리는 동안'을 만듭니다. */
async function delayRoute(page, pattern, ms) {
  const handler = async (route) => {
    await new Promise((resolve) => setTimeout(resolve, ms));
    await route.continue();
  };
  await page.route(pattern, handler);
  return async () => page.unroute(pattern, handler);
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
    if (!o.noSettle) {
      await lib.settle(this.page, this.watch);
    }
    const step = { snap: await lib.snapshot(this.page), parts: await partsView(this.page) };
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
}

/** 한 다각형의 꼭짓점 평균(사진 위 영역 화소를 볼 자리) */
function polygonMiddle(points) {
  let sx = 0;
  let sy = 0;
  for (const p of points) {
    sx += p[0];
    sy += p[1];
  }
  return [sx / points.length, sy / points.length];
}

async function flowColor(page, watch, report, config, log) {
  const flow = new Flow(page, watch, report, config.shots);
  const scene = config.color;
  const mark = log.mark();
  await openPhoto(page, watch, scene.path);
  await lib.waitStatus(page, 'ready');
  await flow.record('a_opened');
  const recipes = await page.evaluate(() => Array.from(document.querySelectorAll('#recipe-list .recipe-item')).map(
    (n) => {
      const a = n.getBoundingClientRect();
      const b = document.getElementById('recipe-list').getBoundingClientRect();
      return { id: n.dataset.recipeId, name: n.textContent.trim(),
               group: n.closest('[role="group"]').getAttribute('aria-label'),
               inView: a.top >= b.top - 0.5 && a.bottom <= b.bottom + 0.5 };
    }));
  const recipeId = await chooseRecipeByName(page, watch, '배 면적비');
  await flow.record('a_recipe', { recipes: recipes, recipeIdChosen: recipeId });
  await pickAll(page, watch, scene.categories, scene.points);
  await flow.record('a_picked');
  await analyze(page, watch, scene.grains.length);
  const step = await flow.record('a_analyzed', { requests: log.since(mark) }, { api: true, audit: true });
  // 사진 위 배 영역: 각 낟알의 첫 배 윤곽의 꼭짓점 평균 자리와 낟알 가운데(배 밖) 자리의 겹침 화소
  const outlines = (step.api.result.parts || {}).outlines || {};
  const pixels = {};
  for (const label of Object.keys(outlines)) {
    const poly = outlines[label][0];
    const mid = polygonMiddle(poly);
    pixels[label] = { at: mid, px: await overlayPixel(page, mid[0], mid[1]) };
  }
  step.regionPixels = pixels;
  step.grainPixels = [];
  for (const g of scene.grains) {
    step.grainPixels.push({ at: g.center, px: await overlayPixel(page, g.center[0], g.center[1]) });
  }
  // 낟알 하나를 고르면 '고른 물체' 칸에 부분 영역 줄이 나옵니다
  await page.click('#object-table-body tr[data-label="1"]');
  await lib.settle(page, watch);
  await page.click('#area-ratio-help summary');
  await flow.record('a_selected', null, { audit: true });
  await flow.shot('p6_embryo_color.png');
  await page.setViewportSize({ width: 1100, height: 900 });
  await lib.settle(page, watch);
  await flow.record('a_narrow', null, { audit: true });
  await flow.shot('p6_embryo_color_1100.png');
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.click('#area-ratio-help summary');
  await lib.settle(page, watch);
}

async function flowDraw(page, watch, report, config, log) {
  const flow = new Flow(page, watch, report, config.shots);
  const scene = config.draw;
  const rects = scene.rects.map((r) => r.points);
  const mark = log.mark();
  await openPhoto(page, watch, scene.path);
  await lib.waitStatus(page, 'ready');
  await chooseRecipeByName(page, watch, '배 면적비');
  await flow.record('b_recipe');
  // G) 분석 전에 [직접 그리기]: 모자란 범주에서 '배'가 빠지고 표본 둘로 [분석]이 켜집니다(C-09)
  await page.click('#part-source-control .seg[data-value="draw"]');
  await waitParts(page, watch, () => window.PlantimgApp.getState().parts.source === 'draw');
  await flow.record('g_source_draw', null, { api: true });
  await pickAll(page, watch, scene.categories, scene.points);
  await flow.record('g_picked');
  await analyze(page, watch, scene.grains.length);
  await flow.record('b_analyzed', { requests: log.since(mark) }, { api: true });

  // 영역을 그리지 않은 낟알을 고르면 '고른 물체' 칸에 그렇다고 나옵니다
  const firstLabel = await labelAt(page, rects[0]);
  await page.click('#object-table-body tr[data-label="' + firstLabel + '"]');
  await lib.settle(page, watch);
  await flow.record('b_selected_empty', { label: firstLabel });

  // B) 영역 그리기
  await page.click(sel('region-draw-button'));
  await lib.settle(page, watch);
  await flow.record('b_draw_on');
  // 네모 1: 꼭짓점 넷을 찍고 마지막 꼭짓점을 한 번 더 눌러(두 번 누름) 닫습니다
  await clickVertices(page, rects[0]);
  await flow.record('b_four_points');
  const last = rects[0][rects[0].length - 1];
  await clickImage(page, last[0], last[1]);
  await waitRegions(page, watch, 1);
  await flow.record('b_closed_repeat', null, { api: true });
  // 네모 2: 꼭짓점 셋을 찍은 채 캡처, 넷째를 찍고 Enter
  await clickVertices(page, rects[1].slice(0, 3));
  await flow.record('b_draft3');
  await flow.shot('p6_embryo_draft.png');
  await clickVertices(page, rects[1].slice(3));
  await page.keyboard.press('Enter');
  await waitRegions(page, watch, 2);
  await flow.record('b_closed_enter', null, { api: true });
  // Esc: 그리던 점 둘을 버립니다(그리기는 켠 채)
  await clickVertices(page, rects[2].slice(0, 2));
  await page.keyboard.press('Escape');
  await lib.settle(page, watch);
  await flow.record('b_escape');
  // Ctrl+Z: 그리던 점이 있으면 마지막 꼭짓점만 지웁니다(서버 되돌리기 없음)
  const markZ = log.mark();
  await clickVertices(page, rects[2].slice(0, 3));
  await page.keyboard.press('Control+z');
  await lib.settle(page, watch);
  await flow.record('b_ctrlz_point', { requests: log.since(markZ) });
  await clickVertices(page, rects[2].slice(2));
  await page.keyboard.press('Enter');
  await waitRegions(page, watch, 3);
  await flow.record('b_three', null, { api: true });
  await flow.shot('p6_embryo_drawn.png');
  // 점이 없을 때 Ctrl+Z 는 서버 되돌리기: 마지막 영역이 빠집니다. Ctrl+Y 로 다시 합니다
  await page.keyboard.press('Control+z');
  await waitRegions(page, watch, 2);
  await flow.record('b_undo', null, { api: true });
  await page.keyboard.press('Control+y');
  await waitRegions(page, watch, 3);
  await flow.record('b_redo', { requests: log.since(mark) }, { api: true });
  // [고른 물체의 영역 지우기]: 고른 낟알(네모 1)의 영역만 지웁니다. 되돌리기(Ctrl+Z)로 돌아옵니다
  await page.click(sel('region-clear-selected-button'));
  await waitRegions(page, watch, 2);
  await flow.record('b_clear_selected', null, { api: true });
  await page.keyboard.press('Control+z');
  await waitRegions(page, watch, 3);
  await flow.record('b_clear_undone', { requests: log.since(mark) }, { api: true });
}

async function flowOrder(page, watch, report, config, log) {
  const flow = new Flow(page, watch, report, config.shots);
  const rects = config.draw.rects.map((r) => r.points);
  const mark = log.mark();
  // 1) 다각형을 닫은 직후(답 오기 전) Ctrl+Z: 답을 받은 뒤 한 번 되돌립니다(409·빨간 오류 글 없음)
  let undelay = await delayRoute(page, '**/regions', 400);
  await clickVertices(page, rects[0]);
  await page.keyboard.press('Enter');
  await page.keyboard.press('Control+z');
  const during = await page.evaluate(() => window.PlantimgApp.getState());
  await waitRegions(page, watch, 3);
  await page.waitForFunction(() => document.getElementById('undo-button') !== null, null, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await flow.record('f_undo_after_close', { during: { busy: during.busy, parts: during.parts },
                                            requests: log.since(mark) }, { api: true });
  // 2) 다각형 셋을 빠르게 닫습니다: 앞 영역의 답을 기다리는 동안 닫은 것은 대기열에서 차례로 들어갑니다
  const mark2 = log.mark();
  const queued = [];
  for (let k = 0; k < 3; k += 1) {
    await clickVertices(page, rects[k]);
    await page.keyboard.press('Enter');
    queued.push(await page.evaluate(() => window.PlantimgApp.getState().parts));
  }
  await waitRegions(page, watch, 6);
  await undelay();
  await flow.record('f_three_fast', { queued: queued, requests: log.since(mark2) }, { api: true });
  // 3) 그리던 중 Ctrl+S: 꼭짓점은 남고 닫기는 막힙니다. 내보내기가 끝난 뒤 Enter 로 닫힙니다
  const mark3 = log.mark();
  undelay = await delayRoute(page, '**/api/export', 800);
  const beforeExport = await page.evaluate(() => document.getElementById('export-folder-name').textContent);
  await clickVertices(page, rects[1].slice(0, 3));
  await page.keyboard.press('Control+s');
  await page.waitForFunction(() => window.PlantimgApp.getState().busy.some((k) => k.indexOf('export') === 0), null,
    { timeout: lib.WAIT_MS });
  await page.keyboard.press('Enter');
  const locked = await partsView(page);
  await page.waitForFunction((old) => {
    const name = document.getElementById('export-folder-name').textContent;
    return name && name !== old;
  }, beforeExport, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await undelay();
  const afterExport = await partsView(page);
  await page.keyboard.press('Enter');
  await waitRegions(page, watch, 7);
  await flow.record('f_export_draft', { locked: locked, afterExport: afterExport, requests: log.since(mark3) },
    { api: true });
  // 4) 한글 입력기 조합 중의 Enter(isComposing 참)는 닫지 않습니다
  await clickVertices(page, rects[2].slice(0, 3));
  await page.evaluate(() => {
    const target = document.activeElement || document.body;
    target.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', isComposing: true,
                                                        bubbles: true, cancelable: true }));
  });
  await lib.settle(page, watch);
  const composing = await partsView(page);
  await page.keyboard.press('Escape');            // 그리던 점을 버림
  await page.keyboard.press('Escape');            // 그리기를 끝냄
  await lib.settle(page, watch);
  await flow.record('f_composing', { composing: composing, requests: log.since(mark) }, { api: true });
}

async function flowStem(page, watch, report, config, log) {
  const flow = new Flow(page, watch, report, config.shots);
  const scene = config.stem;
  const mark = log.mark();
  await openPhoto(page, watch, scene.path);
  await lib.waitStatus(page, 'ready');
  await chooseRecipeByName(page, watch, '줄기 단면');
  await flow.record('c_recipe');
  // [범주 더하기] '염색 조직'
  await page.click(sel('category-add-button'));
  await page.fill(sel('category-name-input'), scene.extra);
  await page.click(sel('category-add-apply'));
  await page.waitForFunction((want) => Array.from(document.querySelectorAll('#sample-category-list .category-row'))
    .some((n) => n.dataset.category === want), scene.extra, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await pickAll(page, watch, scene.categories.concat([scene.extra]), scene.points);
  await analyze(page, watch, 1);
  await page.click('#object-table-body tr[data-label="1"]');
  await lib.settle(page, watch);
  await page.click('#area-ratio-help summary');
  const step = await flow.record('c_analyzed', { requests: log.since(mark) }, { api: true, audit: true });
  const outlines = (step.api.result.parts || {}).outlines || {};
  step.regionPixels = {};
  for (const label of Object.keys(outlines)) {
    const mid = polygonMiddle(outlines[label][0]);
    step.regionPixels[label] = { at: mid, px: await overlayPixel(page, mid[0], mid[1]) };
  }
  await flow.shot('p6_stem.png');
  await page.click('#area-ratio-help summary');
  await lib.settle(page, watch);
}

async function flowExport(page, watch, report, config, log) {
  const flow = new Flow(page, watch, report, config.shots);
  const mark = log.mark();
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
  await flow.record('d_exported', { lastExport: exported, requests: log.since(mark) });
  // E) 줄기 사진을 종자 형태로 바꾸면 다시 분석되고(E11) 부분 영역 칸이 숨습니다
  await chooseRecipeByName(page, watch, '종자 형태');
  await lib.waitStatus(page, 'analyzed');
  await flow.record('e_seed_shape', { requests: log.since(mark) }, { api: true });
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
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2,
                                               colorScheme: 'light' });
    const page = await context.newPage();
    const watch = new lib.Watch(page, config.url);
    const log = requestLog(page);
    try {
      await lib.openPage(page, config.url);
      // 직접 그리기를 먼저 합니다. 표본색은 레시피마다 함께 쓰므로, 색으로 흐름의 '배' 표본이 없는 때에 G(모자란
      // 범주에서 '배'가 빠짐)를 봅니다.
      current = 'draw';
      await flowDraw(page, watch, report, config, log);
      current = 'order';
      await flowOrder(page, watch, report, config, log);
      current = 'color';
      await flowColor(page, watch, report, config, log);
      current = 'stem';
      await flowStem(page, watch, report, config, log);
      current = 'export';
      await flowExport(page, watch, report, config, log);
      report.requests = log.since(0);
    } finally {
      report.watch.parts = watch.summary();
      await context.close();
    }
    report.done.push('parts');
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
