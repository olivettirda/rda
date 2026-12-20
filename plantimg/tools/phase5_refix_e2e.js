/* 색 범주(Phase 5) 검증 재수정 흐름: 검증 지적 UI-01~UI-10 이 고쳐졌는지 실제 브라우저로 봅니다.

   tests/integration/test_app_color_refix.py 가 부릅니다. 이 파일은 화면을 움직이고 본 것을 JSON 으로 적기만 합니다.
   맞는지 틀린지는 파이썬 시험이 판단합니다. 꼴은 tools/phase5_color_e2e.js 와 같습니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase5_refix_e2e.js --config <설정.json> --report <보고.json>
   설정(JSON)
     url   서버 주소
     leaf  잎 장면 ㄱ: {path, categories, points({범주: [x, y]})}
     seed  낟알 장면 ㄴ: {path}
     shots (선택) 캡처를 둘 폴더
   하는 일(밝은 화면, 1440 × 900, 기기 픽셀 1배)
     1 잎 장면을 종자 형태로 분석 → 2 레시피를 종자 색 비율로(UI-05 안내 글) → 3 [분석](표본이 없어 거절, UI-01 잠금)
     → 4 세 범주 찍기(UI-04 오류 글) → 5 진짜 마우스로 레시피 잎 변색·병반(UI-01 목록 잠금)
     → 6 찍기 모드에서 네 자리를 빠르게 누르고 바로 한 번 더 누른 뒤 Ctrl+Z(UI-09) → 7 단추 글(UI-06)
     → 8 찍기 끝내기(분석) → 9 [색 범주] 범례·사진 겹침, 도구 줄, 표 폭(UI-03·UI-07·UI-08, 1100·1440)
     → 10 낟알 사진을 종자 형태로 분석해 내보내기(UI-02) → 11 레시피로 저장 칸(UI-10) */
'use strict';

const fs = require('fs');
const path = require('path');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const sel = lib.sel;

function readConfig() {
  if (!args.config || !args.report) {
    process.stderr.write('쓰는 법: node tools/phase5_refix_e2e.js --config <설정.json> --report <보고.json>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

/** 표본색 칸·레시피 목록의 잠금과 글 */
async function locks(page) {
  return page.evaluate(() => {
    const byId = (id) => document.getElementById(id);
    const shown = (node) => Boolean(node) && !node.hidden && node.getClientRects().length > 0;
    const st = window.PlantimgApp.getState();
    const rows = Array.from(document.querySelectorAll('#sample-category-list .category-row'));
    return {
      busy: st.busy, recipeId: st.recipeId, photoRecipe: st.photoRecipe, status: st.status,
      pickDisabled: byId('sample-pick-button').disabled,
      recipeLocked: byId('recipe-list').getAttribute('aria-disabled'),
      addDisabled: byId('category-add-button').disabled,
      rowButtonsDisabled: rows.flatMap((r) => Array.from(r.querySelectorAll('button[data-act]'))
        .filter((b) => b.dataset.act !== 'pick').map((b) => b.disabled)),
      missing: shown(byId('samples-missing')) ? byId('samples-missing').textContent : '',
      guide: byId('samples-guide').textContent,
      errors: Array.from(document.querySelectorAll('#notice-list .notice.is-error')).map((n) => n.textContent.trim()),
      samplesMissing: st.samplesMissing,
      pick: st.samplePick,
      counts: rows.map((r) => [r.dataset.category, r.querySelector('.category-count').textContent]),
    };
  });
}

/** 요청 기록(4xx·5xx 와 표본색·되돌리기 요청 수) */
function requestLog(page) {
  const log = { list: [] };
  page.on('request', (req) => {
    const url = new URL(req.url());
    log.list.push({ method: req.method(), path: url.pathname });
  });
  page.on('response', (res) => {
    if (res.status() >= 400) {
      const url = new URL(res.url());
      log.list.push({ method: res.request().method(), path: url.pathname, status: res.status() });
    }
  });
  log.mark = () => log.list.length;
  log.since = (mark) => {
    const part = log.list.slice(mark);
    return {
      samples: part.filter((r) => r.method === 'POST' && /\/samples$/.test(r.path) && !r.status).length,
      undo: part.filter((r) => r.method === 'POST' && /\/undo$/.test(r.path) && !r.status).length,
      analyze: part.filter((r) => r.method === 'POST' && /\/analyze$/.test(r.path) && !r.status).length,
      failed: part.filter((r) => r.status >= 400).map((r) => r.status + ' ' + r.method + ' ' + r.path),
    };
  };
  return log;
}

/** 사진 좌표 (x, y) 의 화면 자리(맞춤 보기에서) */
async function screenAt(page, x, y) {
  await lib.waitViewerIdle(page);
  return page.evaluate(([ix, iy]) => {
    const viewer = window.PlantimgApp.getViewer();
    const box = document.getElementById('photo-view').getBoundingClientRect();
    const p = viewer.imageToScreen(ix, iy);
    return { x: box.left + p[0], y: box.top + p[1] };
  }, [x, y]);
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

/** 진짜 마우스로 레시피 줄을 누릅니다(page.click 과 같지만 자리를 직접 구해 누름). */
async function mouseRecipe(page, id) {
  const box = await page.locator('#recipe-list .recipe-item[data-recipe-id="' + id + '"]').boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
}

/** 겹침: 범례 상자와 화면에 보이는 사진 사각형(맞춤 보기), 물체 경계 상자들의 겹친 넓이 */
async function overlap(page) {
  await lib.waitViewerIdle(page);
  return page.evaluate(async () => {
    const st = window.PlantimgApp.getState();
    const viewer = window.PlantimgApp.getViewer();
    const view = document.getElementById('photo-view').getBoundingClientRect();
    const legendNode = document.getElementById('category-legend');
    const legend = legendNode.getBoundingClientRect();
    const result = await (await fetch('/api/images/' + encodeURIComponent(st.currentId) + '/result',
      { cache: 'no-store' })).json();
    const info = await (await fetch('/api/images/' + encodeURIComponent(st.currentId), { cache: 'no-store' })).json();
    const toScreen = (x, y) => {
      const p = viewer.imageToScreen(x, y);
      return [view.left + p[0], view.top + p[1]];
    };
    const inter = (a, b) => Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0]))
      * Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
    const lg = [legend.left, legend.top, legend.right, legend.bottom];
    const p0 = toScreen(0, 0);
    const p1 = toScreen(info.width, info.height);
    const photo = [Math.max(p0[0], view.left), Math.max(p0[1], view.top), Math.min(p1[0], view.right),
                   Math.min(p1[1], view.bottom)];
    const objects = result.rows.map((r) => {
      const a = toScreen(r.bbox[0], r.bbox[1]);
      const b = toScreen(r.bbox[0] + r.bbox[2], r.bbox[1] + r.bbox[3]);
      return inter([a[0], a[1], b[0], b[1]], lg);
    });
    const stage = document.getElementById('photo-stage').getBoundingClientRect();
    return {
      legendShown: !legendNode.hidden && legend.width > 0,
      legend: lg, photo: photo,
      photoCovered: inter(photo, lg), objectsCovered: objects,
      legendInStage: legend.left >= stage.left - 0.5 && legend.right <= stage.right + 0.5
        && legend.top >= stage.top - 0.5 && legend.bottom <= stage.bottom + 0.5,
      zoom: viewer.getState().zoom,
    };
  });
}

/** 사진 보기 도구 줄의 높이와 단추들의 줄 수, 표의 넘침 */
async function chrome(page) {
  return page.evaluate(() => {
    const tools = document.getElementById('view-tools');
    const tops = new Set(Array.from(tools.querySelectorAll('button')).filter((b) => !b.hidden
      && b.getClientRects().length).map((b) => Math.round(b.getBoundingClientRect().top)));
    const scroll = document.querySelector('.table-scroll');
    const heads = Array.from(document.querySelectorAll('#object-table-head th'));
    const box = scroll.getBoundingClientRect();
    const kids = Array.from(tools.children).filter((n) => !n.hidden && n.getClientRects().length);
    return {
      toolsWidth: tools.clientWidth,
      toolsItems: kids.map((n) => [n.id || n.className, Math.round(n.getBoundingClientRect().width)]),
      toolsHeight: tools.getBoundingClientRect().height,
      toolRows: tops.size,
      scrollWidth: scroll.scrollWidth, clientWidth: scroll.clientWidth,
      hiddenHeads: heads.filter((th) => th.getBoundingClientRect().right > box.right + 0.5)
        .map((th) => th.textContent.trim()),
      heads: heads.map((th) => th.textContent.trim()),
    };
  });
}

async function shot(page, config, file) {
  if (config.shots) {
    await lib.waitViewerIdle(page);
    await page.screenshot({ path: path.join(config.shots, file) });
  }
}

async function flow(page, watch, report, config) {
  const steps = report.steps;
  const log = requestLog(page);
  const leaf = config.leaf;
  const pts = leaf.points;

  // 1) 잎 장면 열기 → 종자 형태로 분석
  await openPhoto(page, watch, leaf.path);
  await lib.waitStatus(page, 'ready');
  await page.click(sel('analyze-button'));
  await lib.waitStatus(page, 'analyzed');
  await lib.settle(page, watch);

  // 2) 레시피를 종자 색 비율로: 분석한 사진이지만 표본이 없어 다시 분석하지 않음(UI-05 안내 글)
  await page.click('#recipe-list .recipe-item[data-recipe-id="seed_color"]');
  await page.waitForFunction(() => window.PlantimgApp.getState().recipeId === 'seed_color', null,
    { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  steps.to_seed_color = await locks(page);

  // 3) [분석]: 표본이 없어 400 samples_missing. 일이 끝난 뒤 잠금이 풀려야 함(UI-01)
  const mark3 = log.mark();
  await page.click(sel('analyze-button'));
  await page.waitForFunction(() => document.querySelector('#notice-list .notice.is-error') !== null, null,
    { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await page.waitForTimeout(600);
  steps.refused = Object.assign(await locks(page), { requests: log.since(mark3) });
  await shot(page, config, 'r01_after_refused.png');

  // 4) 세 범주 찍기(배경·투명부·백색부, 점은 잎 장면 점을 빌려 씀). 거절 오류 글이 사라져야 함(UI-04)
  await page.click(sel('sample-pick-button'));
  const borrowed = { 배경: pts['배경'], 투명부: pts['건전'], 백색부: pts['황화'] };
  for (const name of ['배경', '투명부', '백색부']) {
    const cur = await page.evaluate(() => window.PlantimgApp.getState().samplePick.category);
    if (cur !== name) {
      await page.click('#sample-category-list .category-row[data-category="' + name + '"] .category-pick');
    }
    const at = await screenAt(page, borrowed[name][0], borrowed[name][1]);
    await page.mouse.click(at.x, at.y);
    await page.waitForFunction((want) => {
      const st = window.PlantimgApp.getState();
      return st.samplesMissing.indexOf(want) < 0 && st.busy.indexOf('samples') < 0;
    }, name, { timeout: lib.WAIT_MS });
    await lib.settle(page, watch);
  }
  steps.picked_seed_color = await locks(page);
  await page.click(sel('sample-pick-button'));        // 찍기 끝내기(분석하지 않은 상태가 아니면 분석)
  await lib.settle(page, watch);
  await page.waitForFunction(() => window.PlantimgApp.getState().busy.length === 0 && !document.body.dataset.analyzing
    || document.body.dataset.analyzing === 'false', null, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);

  // 5) 진짜 마우스로 레시피 잎 변색·병반(UI-01: 목록이 잠겨 있지 않아야 함)
  await mouseRecipe(page, 'leaf_lesion');
  await page.waitForFunction(() => window.PlantimgApp.getState().recipeId === 'leaf_lesion', null,
    { timeout: 5000 }).catch(() => null);
  await lib.settle(page, watch);
  steps.mouse_recipe = await locks(page);

  // 6) 찍기 모드에서 네 범주 자리를 기다리지 않고 누름 → 바로 한 번 더 누르고 Ctrl+Z(UI-09)
  if (!(await page.evaluate(() => window.PlantimgApp.getState().samplePick.active))) {
    await page.click(sel('sample-pick-button'));
  }
  const order = leaf.categories;
  const spots = [];
  for (const name of order) {
    spots.push(await screenAt(page, pts[name][0], pts[name][1]));
  }
  const mark6 = log.mark();
  for (const at of spots) {
    await page.mouse.click(at.x, at.y);
  }
  await page.waitForFunction((n) => {
    const st = window.PlantimgApp.getState();
    return st.samplesMissing.length === 0 && st.busy.indexOf('samples') < 0;
  }, order.length, { timeout: lib.WAIT_MS }).catch(() => null);
  await lib.settle(page, watch);
  await page.waitForTimeout(500);
  steps.rapid = Object.assign(await locks(page), { requests: log.since(mark6) });
  const mark6b = log.mark();
  const extra = spots[1];
  await page.mouse.click(extra.x + 6, extra.y + 6);
  await page.keyboard.press('Control+z');
  await page.waitForTimeout(300);
  await lib.settle(page, watch);
  await page.waitForTimeout(500);
  steps.click_then_undo = Object.assign(await locks(page), { requests: log.since(mark6b) });

  // 7) 표본이 있는 범주를 고른 줄의 단추 글(UI-06)
  steps.buttons = await page.evaluate(() => {
    const row = document.querySelector('#sample-category-list .category-row.is-selected');
    return {
      category: row ? row.dataset.category : null,
      remove: row && row.querySelector('[data-act="remove"]') ? row.querySelector('[data-act="remove"]').textContent : null,
      point: row && row.querySelector('[data-act="remove-point"]')
        ? row.querySelector('[data-act="remove-point"]').textContent : null,
    };
  });
  await shot(page, config, 'r02_buttons.png');

  // 8) 찍기 끝내기 → 분석
  await page.click(sel('sample-pick-button'));
  await lib.waitStatus(page, 'analyzed');
  await lib.settle(page, watch);

  // 9) [색 범주] 켜기: 1100·1440 에서 범례가 사진을 가리는지, 도구 줄, 표 폭(UI-03·UI-07·UI-08)
  await page.click(sel('show-categories-button'));
  await page.waitForFunction(() => window.PlantimgApp.getState().categoryReady, null, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  steps.widths = {};
  for (const width of [1100, 1440, 1920]) {
    await page.setViewportSize({ width: width, height: 900 });
    await lib.settle(page, watch);
    await page.click(sel('zoom-fit-button'));
    await lib.settle(page, watch);
    steps.widths[width] = { overlap: await overlap(page), chrome: await chrome(page) };
    await shot(page, config, 'r03_legend_' + width + '.png');
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await lib.settle(page, watch);

  // 10) 낟알 사진을 열고(분석 전이라 지금 레시피를 따름) 그 사진을 보며 레시피를 종자 형태로 바꾼 뒤 분석
  //     → 내보내기(잎 변색·병반 1장 + 종자 형태 1장, UI-02). 잎 사진은 다른 사진이라 그대로 잎 변색·병반입니다
  await openPhoto(page, watch, config.seed.path);
  await lib.waitStatus(page, 'ready');
  await page.click('#recipe-list .recipe-item[data-recipe-id="seed_shape"]');
  await page.waitForFunction(() => window.PlantimgApp.getState().recipeId === 'seed_shape'
    && window.PlantimgApp.getState().photoRecipe === 'seed_shape', null, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await page.click(sel('analyze-button'));
  await lib.waitStatus(page, 'analyzed');
  await lib.settle(page, watch);
  const beforeExport = await page.evaluate(() => document.getElementById('export-folder-name').textContent);
  let toastSeen = '';
  await page.click(sel('export-button'));
  await page.waitForFunction((old) => {
    const name = document.getElementById('export-folder-name').textContent;
    return name && name !== old;
  }, beforeExport, { timeout: lib.WAIT_MS });
  toastSeen = await page.evaluate(() => document.getElementById('toast-box').textContent);
  await lib.settle(page, watch);
  steps.exported = await page.evaluate(async () => {
    const byId = (id) => document.getElementById(id);
    const shown = (node) => Boolean(node) && !node.hidden && node.getClientRects().length > 0;
    return {
      folder: byId('export-folder-name').textContent,
      count: byId('export-file-count').textContent,
      recipes: shown(byId('export-recipes')) ? byId('export-recipes').textContent : '',
      lastExport: (await (await fetch('/api/state', { cache: 'no-store' })).json()).last_export,
    };
  });
  steps.exported.toast = toastSeen;
  await shot(page, config, 'r04_exported.png');

  // 11) 레시피로 저장 칸(UI-10): 잎 사진을 보며 지금 레시피가 종자 형태일 때의 설명 글, 'CON', 45자 이름
  const leafId = await page.evaluate(async () => {
    const st = await (await fetch('/api/state', { cache: 'no-store' })).json();
    return st.images[0].id;
  });
  await page.click('#file-list .file-item[data-image-id="' + leafId + '"]');
  await page.waitForFunction((id) => window.PlantimgApp.getState().currentId === id
    && !window.PlantimgApp.getState().loading, leafId, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await page.click(sel('recipe-save-button'));
  await lib.settle(page, watch);
  const saveNote = async () => page.evaluate(() => {
    const byId = (id) => document.getElementById(id);
    const shown = (node) => Boolean(node) && !node.hidden && node.getClientRects().length > 0;
    return {
      note: shown(byId('recipe-save-note')) ? byId('recipe-save-note').textContent : '',
      error: shown(byId('recipe-save-error')) ? byId('recipe-save-error').textContent : '',
      photoRecipe: window.PlantimgApp.getState().photoRecipe,
      recipeId: window.PlantimgApp.getState().recipeId,
      maxLength: byId('recipe-save-name').maxLength,
    };
  });
  steps.save_box = await saveNote(page);
  steps.save_names = [];
  for (const name of ['CON', '가'.repeat(45)]) {
    await page.fill(sel('recipe-save-name'), name);
    await page.click(sel('recipe-save-apply'));
    await page.waitForFunction(() => !document.getElementById('recipe-save-error').hidden, null,
      { timeout: 5000 }).catch(() => null);
    await lib.settle(page, watch);
    steps.save_names.push(Object.assign({ name: name }, await saveNote(page)));
  }
  await shot(page, config, 'r05_save_box.png');
  await page.click(sel('recipe-save-cancel')).catch(() => null);
  await lib.settle(page, watch);

  // 12) 재확인 N2: 세션 레시피와 이 사진의 레시피가 모두 잎 변색·병반(표본색 레시피)이면 저장 칸 설명에 표본색 문장이 있음
  await mouseRecipe(page, 'leaf_lesion');
  await page.waitForFunction(() => window.PlantimgApp.getState().recipeId === 'leaf_lesion'
    && window.PlantimgApp.getState().busy.length === 0, null, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await lib.waitStatus(page, 'analyzed');
  await page.click(sel('recipe-save-button'));
  await lib.settle(page, watch);
  steps.save_box_samples = await saveNote(page);
  await page.click(sel('recipe-save-cancel')).catch(() => null);
  await lib.settle(page, watch);

  // 13) 재확인 N1: px 단위(축척 없이 쓰기)에서 좁은 꼴 표의 잰 값이 말줄임으로 잘리지 않음(주의 칸은 풍선 글)
  await page.setViewportSize({ width: 1440, height: 900 });
  await lib.settle(page, watch);
  await page.click(sel('scale-none-button'));
  await page.waitForTimeout(500);
  await lib.waitStatus(page, 'analyzed');
  await lib.settle(page, watch);
  const cutCells = async () => page.evaluate(() => {
    const heads = Array.from(document.querySelectorAll('#object-table-head th')).map((th) => th.textContent.trim());
    const scroll = document.querySelector('.table-scroll');
    const out = { cls: document.getElementById('object-table').className, cut: [], noteNoTitle: [], units: heads,
                  scrollWidth: scroll.scrollWidth, clientWidth: scroll.clientWidth };
    for (const tr of Array.from(document.querySelectorAll('#object-table-body tr'))) {
      Array.from(tr.children).forEach((td, k) => {
        if (td.classList.contains('col-note')) {
          if (td.textContent && td.title !== td.textContent) {
            out.noteNoTitle.push(td.textContent);
          }
        } else if (td.scrollWidth > td.clientWidth + 0.5) {
          out.cut.push(heads[k] + '=' + td.textContent);
        }
      });
    }
    return out;
  });
  steps.px_cells = {};
  for (const width of [1100, 1440, 1920]) {
    await page.setViewportSize({ width: width, height: 900 });
    await lib.settle(page, watch);
    steps.px_cells[width] = await cutCells();
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await lib.settle(page, watch);
  await shot(page, config, 'r06_px_table.png');

  // 14) 재확인 N3(가): 배경만 남겨 [분석]이 거절(no_category)된 뒤 [되돌리기]로 범주를 되살리면 거절 오류 글이 사라짐
  for (const name of ['건전', '황화', '괴사']) {
    await page.click('#sample-category-list .category-row[data-category="' + name + '"] .category-pick');
    await lib.settle(page, watch);
    await page.click('#sample-category-list .category-row[data-category="' + name + '"] [data-act="remove"]');
    await page.waitForFunction((nm) => !document.querySelector('#sample-category-list .category-row[data-category="'
      + nm + '"]') && window.PlantimgApp.getState().busy.length === 0, name, { timeout: lib.WAIT_MS });
    await lib.settle(page, watch);
  }
  if (await page.evaluate(() => window.PlantimgApp.getState().samplePick.active)) {
    await page.keyboard.press('Escape');
    await lib.settle(page, watch);
  }
  await page.click(sel('analyze-button'));
  await page.waitForFunction(() => document.querySelector('#notice-list .notice.is-error') !== null, null,
    { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  steps.bg_only_refused = await locks(page);
  await page.click(sel('undo-button'));
  await page.waitForFunction(() => window.PlantimgApp.getState().busy.length === 0, null, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await page.waitForTimeout(300);
  steps.undo_after_refused = await locks(page);

  // 15) 재확인 N3(나): 분석할 수 없는 레시피로 바꾸면(다시 분석이 시작되지 않으면) 앞 레시피의 거절 오류 글이 사라짐.
  //     잎 변색·병반은 배경만 남기고(분석 불가), 종자 색 비율에서 백색부 표본을 지워 거절시킨 뒤 잎 변색·병반으로 바꿉니다.
  const leavePick = async () => {
    if (await page.evaluate(() => window.PlantimgApp.getState().samplePick.active)) {
      await page.keyboard.press('Escape');
      await lib.settle(page, watch);
    }
  };
  await page.click('#sample-category-list .category-row[data-category="괴사"] .category-pick');
  await lib.settle(page, watch);
  await page.click('#sample-category-list .category-row[data-category="괴사"] [data-act="remove"]');
  await page.waitForFunction(() => !document.querySelector('#sample-category-list .category-row[data-category="괴사"]')
    && window.PlantimgApp.getState().busy.length === 0, null, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await leavePick();
  await mouseRecipe(page, 'seed_color');
  await page.waitForFunction(() => window.PlantimgApp.getState().recipeId === 'seed_color'
    && window.PlantimgApp.getState().busy.length === 0, null, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await lib.waitStatus(page, 'analyzed').catch(() => null);
  await lib.settle(page, watch);
  await page.click('#sample-category-list .category-row[data-category="백색부"] .category-pick');
  await lib.settle(page, watch);
  await page.click('#sample-category-list .category-row[data-category="백색부"] [data-act="remove-point"]');
  await page.waitForFunction(() => window.PlantimgApp.getState().samplesMissing.indexOf('백색부') >= 0
    && window.PlantimgApp.getState().busy.length === 0, null, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await leavePick();
  await page.click(sel('analyze-button'));
  await page.waitForFunction(() => document.querySelector('#notice-list .notice.is-error') !== null, null,
    { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  steps.bg_only_refused2 = await locks(page);
  const mark15 = log.mark();
  await mouseRecipe(page, 'leaf_lesion');
  await page.waitForFunction(() => window.PlantimgApp.getState().recipeId === 'leaf_lesion'
    && window.PlantimgApp.getState().busy.length === 0, null, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await page.waitForTimeout(300);
  steps.recipe_after_refused = Object.assign(await locks(page), { requests: log.since(mark15) });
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
    report.done.push('refix');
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
