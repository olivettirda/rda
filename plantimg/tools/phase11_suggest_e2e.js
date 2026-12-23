/* Phase 11 화면 흐름: [표본 자동 찍기](P11-D), [제안 값으로 다시 분석](P11-E), [사이에 낀 물체 고르기](P11-F),
   모두 분석의 '사진마다 표본 자동 찍기'(P11-G)를 실제 서버와 브라우저로 돌리고 본 것을 JSON 으로 적습니다.

   tests/integration/test_app_suggest_e2e.py 가 부릅니다. 이 파일은 화면을 움직이고 본 것을 적기만 합니다. 맞는지 틀린지는
   파이썬 시험이 서버 결과(점·레시피·경고 details)로 따로 판단합니다. 꼴은 tools/phase10_mark_e2e.js 와 같습니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase11_suggest_e2e.js --config <설정.json> --report <보고.json>
   설정(JSON)
     mode     'main'(한 폴더: 작은 점·회색 종이·빈 종이·백미) 또는 'mixed'(섞인 폴더: 짙은 종이·회색 종이 둘·빈 종이)
     url      서버 주소, folder 합성 사진 폴더, names 사진 이름 목록(목록 순서)
     shots    그림(PNG)을 남길 폴더(없으면 남기지 않음)
   하는 일(밝은 화면, 1440 × 900)
     main : 레시피 '종자 형태' → 작은 점 사진 분석 → [제안 값으로 다시 분석] → 회색 종이 사진 분석(큰 물체 알림) →
            [표본 자동 찍기] → Ctrl+Z → Ctrl+Y → [사이에 낀 물체 n개 고르기] → [빼기] → 새로 고침 → 빈 종이 사진에서
            [표본 자동 찍기](실패) → 레시피 '잎 변색·병반'(단추 없음) → (재수정 1차) 레시피 '종자 형태' → 백미 사진 분석 →
            표 한 줄 고르기 → [표본 자동 찍기](요청을 1.5초 늦춰 그 사이 [빼기]·Delete 잠금을 봄) → 끝난 뒤 '큰 물체' 알림
            (단추 없음)
     mixed: 레시피 '종자 형태' → 짙은 종이 사진 분석 → [모두 분석] → 내보내기 1 → 회색 종이 사진에서 [표본 자동 찍기] →
            [모두 분석](선택 끔) → [모두 분석](선택 켬, 기본값) → 새로 고침 → 내보내기 2
   보고(JSON)
     steps {걸음 이름: 그때 읽은 것}, error(멈춘 곳과 까닭, 없으면 null), watch(콘솔 오류 등) */
'use strict';

const fs = require('fs');
const path = require('path');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const sel = lib.sel;

function readConfig() {
  if (!args.config || !args.report) {
    process.stderr.write('쓰는 법: node tools/phase11_suggest_e2e.js --config <설정.json> --report <보고.json>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

/** 화면 상태: 앱 상태, 알림(글·단추), 표본색 칸, 되돌리기 설명, 사진 목록, 모두 분석 칸, 채운 단추 */
async function state(page) {
  return page.evaluate(() => {
    const st = window.PlantimgApp.getState();
    const byId = (id) => document.getElementById(id);
    const shown = (node) => Boolean(node) && !node.hidden && node.getClientRects().length > 0;
    const text = (node) => (node ? node.innerText.replace(/\s+/g, ' ').trim() : '');
    const button = (b) => (b ? { id: b.id, text: text(b), disabled: b.disabled, title: b.title, shown: shown(b),
                                 primary: b.classList.contains('is-primary'),
                                 background: getComputedStyle(b).backgroundColor } : null);
    const rows = Array.from(document.querySelectorAll('#object-table-body tr'));
    const selected = document.querySelector('#sample-category-list .category-row.is-selected');
    return {
      currentId: st.currentId,
      version: st.version,
      status: st.status,
      rows: st.rows,
      selection: st.selection,
      recipeId: st.recipeId,
      photoRecipe: st.photoRecipe,
      busy: st.busy,
      batchPlan: st.batchPlan,
      batchSuggest: st.batchSuggest,
      batch: st.batch,
      noticeActions: st.noticeActions,
      notices: Array.from(document.querySelectorAll('#notice-list .notice')).filter(shown).map((n) => ({
        code: n.dataset.code || '', source: n.dataset.source || '', kind: n.dataset.kind || '', text: text(n),
        buttons: Array.from(n.querySelectorAll('button')).map(button),
        actionNote: n.querySelector('.notice-action .note') ? text(n.querySelector('.notice-action .note')) : null,
      })),
      samples: {
        shown: shown(byId('samples-box')),
        suggest: button(byId('samples-suggest-button')),
        note: shown(byId('samples-suggest-note')) ? text(byId('samples-suggest-note')) : '',
        guide: text(byId('samples-guide')),
        categories: Array.from(document.querySelectorAll('#sample-category-list .category-row'))
          .map((r) => ({ name: r.dataset.category, count: text(r.querySelector('.category-count')) })),
        selected: selected ? selected.dataset.category : null,
        points: selected ? Array.from(selected.querySelectorAll('.sample-point')).map((p) => ({
          text: text(p.querySelector('.point-text')),
          origin: p.querySelector('.point-origin') ? text(p.querySelector('.point-origin')) : null,
          // 색 글이 한 줄인지(꺾이지 않음): 글 높이가 줄 높이(20 px) 하나
          textHeight: p.querySelector('.point-text').getBoundingClientRect().height,
        })) : [],
      },
      mismatch: shown(byId('samples-recipe-box')) ? text(byId('samples-recipe-note')) : '',
      undo: { title: byId('undo-button').title, disabled: byId('undo-button').disabled },
      redo: { title: byId('redo-button').title, disabled: byId('redo-button').disabled },
      minArea: byId('min-area-input').value,
      tableCount: text(byId('table-count')),
      excludedRows: rows.filter((tr) => tr.classList.contains('is-excluded')).map((tr) => Number(tr.dataset.label))
        .sort((p, q) => p - q),
      excludeEnabled: !byId('exclude-button').disabled,
      includeEnabled: !byId('include-button').disabled,
      toast: shown(byId('toast-box')) ? text(byId('toast-box')) : '',
      live: byId('live-status').textContent,
      focus: document.activeElement ? document.activeElement.id || document.activeElement.tagName : null,
      primary: Array.from(document.querySelectorAll('.btn.is-primary')).filter(shown).map((n) => n.id || text(n)),
      files: Array.from(document.querySelectorAll('#file-list .file-item')).map((n) => ({
        id: n.dataset.imageId, name: text(n.querySelector('.file-name')), status: n.dataset.status, title: n.title,
        caution: n.querySelector('.file-caution') ? text(n.querySelector('.file-caution')) : null,
        hidden: n.querySelector('.visually-hidden') ? n.querySelector('.visually-hidden').textContent : '',
      })),
      batchBox: shown(byId('batch-box')) ? text(byId('batch-box')) : '',
      batchToggle: byId('batch-suggest-toggle') ? {
        checked: byId('batch-suggest-toggle').getAttribute('aria-checked'), role: byId('batch-suggest-toggle').getAttribute('role'),
        name: text(byId('batch-suggest-name')), disabled: byId('batch-suggest-toggle').disabled,
        background: getComputedStyle(byId('batch-suggest-toggle')).backgroundColor,
      } : null,
      batchPlanLines: Array.from(document.querySelectorAll('#batch-box .batch-plan p')).map(text),
    };
  });
}

/** 서버의 지금 사진 정보(설정의 표본 점)와 결과(행 수, 경고 code·details 일부, 뺀 물체) */
async function server(page) {
  return page.evaluate(async () => {
    const id = window.PlantimgApp.getState().currentId;
    const info = await (await fetch('/api/images/' + encodeURIComponent(id), { cache: 'no-store' })).json();
    // 분석 전 사진의 결과는 묻지 않습니다(404 는 뜻밖의 응답으로 셈)
    const body = info.analyzed
      ? await (await fetch('/api/images/' + encodeURIComponent(id) + '/result', { cache: 'no-store' })).json() : null;
    return {
      id: id, version: info.version, status: info.status, recipe: info.settings ? info.settings.recipe : null,
      given: info.settings ? info.settings.given : null,
      samples: info.settings && info.settings.samples ? info.settings.samples.map((c) => ({
        name: c.name, background: c.background,
        points: c.points.map((p) => ({ x: p.x, y: p.y, rgb: p.rgb, image_id: p.image_id, image: p.image,
                                       origin: p.origin || null, role: p.role || null, rule: p.rule || null })),
      })) : null,
      history: info.history,
      result: body ? {
        recipe: body.settings ? body.settings.recipe : null, rows: body.rows.length,
        excluded: body.rows.filter((r) => r.user_excluded).map((r) => r.label).sort((p, q) => p - q),
        warnings: (body.warnings || []).map((w) => ({ code: w.code, kind: w.kind, banner: w.banner, message: w.message,
                                                       advice: w.advice, details: w.details || {} })),
      } : null,
    };
  });
}

async function shot(page, config, name) {
  if (!config.shots) {
    return null;
  }
  fs.mkdirSync(config.shots, { recursive: true });
  const file = path.join(config.shots, name);
  await page.screenshot({ path: file, fullPage: false });
  return file;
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
  await lib.settle(page, watch);
  await lib.waitTiles(page);
  return id;
}

async function analyze(page, watch) {
  await page.click(sel('analyze-button'));
  await page.waitForFunction(() => document.body.dataset.status === 'analyzed'
    && document.body.dataset.analyzing !== 'true', null, { timeout: 120000 });
  await lib.settle(page, watch);
}

/** 판 번호가 올라가고 분석이 끝나 화면이 가라앉을 때까지 */
async function waitVersion(page, watch, before) {
  await page.waitForFunction((old) => {
    const s = window.PlantimgApp.getState();
    return s.version > old && document.body.dataset.analyzing !== 'true' && s.busy.length === 0;
  }, before, { timeout: 120000 });
  await lib.settle(page, watch);
}

async function chooseRecipe(page, watch, id) {
  await page.click('#recipe-list .recipe-item[data-recipe-id="' + id + '"]');
  await page.waitForFunction((want) => window.PlantimgApp.getState().recipeId === want, id, { timeout: 60000 });
  await lib.settle(page, watch);
}

async function openFolder(page, watch, config) {
  await lib.pastePath(page, 'empty-path-input', config.folder);
  await page.waitForFunction((n) => document.querySelectorAll('#file-list .file-item').length >= n,
    config.names.length, { timeout: 60000 });
  await lib.settle(page, watch);
}

/** [모두 분석] → 확인 상자 */
async function openPlan(page, watch) {
  await page.click('#batch-box [data-batch-key="start"]');
  await page.waitForFunction(() => window.PlantimgApp.getState().batchPlan, null, { timeout: 60000 });
  await lib.settle(page, watch);
}

/** [분석 시작] → 끝까지 */
async function runPlan(page, watch) {
  await page.click('#batch-box [data-batch-key="begin"]');
  await page.waitForFunction(() => {
    const st = window.PlantimgApp.getState();
    return st.batch && st.batch.status !== 'running' && st.frozenBy === '' && st.busy.length === 0;
  }, null, { timeout: 180000 });
  await lib.settle(page, watch);
}

/** 사진마다 서버의 설정·결과(목록 순서) */
async function allPhotos(page) {
  return page.evaluate(async () => {
    const st = await (await fetch('/api/state', { cache: 'no-store' })).json();
    const out = [];
    for (const img of st.images) {
      const info = await (await fetch('/api/images/' + encodeURIComponent(img.id), { cache: 'no-store' })).json();
      const body = info.analyzed
        ? await (await fetch('/api/images/' + encodeURIComponent(img.id) + '/result', { cache: 'no-store' })).json()
        : null;
      out.push({
        id: img.id, name: img.name, status: img.status, suggest_failed: img.suggest_failed === true,
        recipe: info.settings ? info.settings.recipe : null,
        samples: info.settings && info.settings.samples ? info.settings.samples.map((c) => ({
          name: c.name, points: c.points.map((p) => ({ image_id: p.image_id, origin: p.origin || null, role: p.role || null })),
        })) : null,
        rows: body ? body.rows.length : null,
        warnings: body ? (body.warnings || []).map((w) => ({ code: w.code, kind: w.kind, banner: w.banner,
                                                             message: w.message, advice: w.advice })) : null,
      });
    }
    return out;
  });
}

async function exportAll(page, watch) {
  const before = await page.evaluate(async () => {
    const st = await (await fetch('/api/state', { cache: 'no-store' })).json();
    return st.last_export ? st.last_export.export_id || st.last_export.folder : null;
  });
  await page.click(sel('export-button'));
  await page.waitForFunction(async (old) => {
    const st = await (await fetch('/api/state', { cache: 'no-store' })).json();
    const now = st.last_export ? st.last_export.export_id || st.last_export.folder : null;
    return now && now !== old;
  }, before, { timeout: 120000, polling: 300 });
  await lib.settle(page, watch);
  return page.evaluate(async () => (await (await fetch('/api/state', { cache: 'no-store' })).json()).last_export);
}

async function main() {
  const config = readConfig();
  const report = { steps: {}, error: null, watch: {}, shots: [] };
  const pw = lib.loadPlaywright();
  if (!pw) {
    report.error = { step: 'start', message: 'Playwright 를 불러오지 못했습니다' };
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
      if (config.mode === 'mixed') {
        await mixedFlow(page, watch, report, config);
      } else {
        await mainFlow(page, watch, report, config);
      }
    } catch (e) {
      try {
        report.last = await state(page);
      } catch (e2) {
        report.last = null;
      }
      throw e;
    } finally {
      report.watch = watch.summary();
      await context.close();
    }
  } catch (e) {
    const last = Object.keys(report.steps).pop() || null;
    report.error = { after: last, message: String((e && e.stack) || e) };
  } finally {
    await browser.close();
    fs.writeFileSync(args.report, JSON.stringify(report, null, 1));
  }
  process.exit(report.error ? 1 : 0);
}

async function snap(page) {
  return Object.assign(await state(page), { server: await server(page) });
}

async function mainFlow(page, watch, report, config) {
  const steps = report.steps;
  const [dots, gray, blank, white, bars] = config.names;
  await openFolder(page, watch, config);
  await chooseRecipe(page, watch, 'seed_shape');

  // 1) 작은 점이 많은 사진: 알림 안의 제안 값과 [제안 값으로 다시 분석]
  await clickFile(page, watch, dots);
  await analyze(page, watch);
  steps.dotsAnalyzed = await snap(page);
  report.shots.push(await shot(page, config, 'p11_01_작은점_알림.png'));
  let before = steps.dotsAnalyzed.version;
  await page.click(sel('notice-min-area-button'));
  await waitVersion(page, watch, before);
  steps.dotsSuggested = await snap(page);

  // 2) 회색 종이 + 흰 여백: 기본 분석은 큰 물체 알림 → 알림 안 [표본 자동 찍기]
  await clickFile(page, watch, gray);
  await analyze(page, watch);
  steps.grayAnalyzed = await snap(page);
  report.shots.push(await shot(page, config, 'p11_02_큰물체_알림.png'));
  before = steps.grayAnalyzed.version;
  await page.click(sel('notice-suggest-button'));
  await page.waitForFunction(() => {
    const s = window.PlantimgApp.getState();
    return s.photoRecipe === 'seed_shape_samples' && s.status === 'analyzed' && s.busy.length === 0
      && document.body.dataset.analyzing !== 'true';
  }, null, { timeout: 120000 });
  await waitVersion(page, watch, before);
  // 표본색 칸에서 '배경' 범주를 골라 점 목록(자동 표시)을 봅니다
  await page.click('#sample-category-list .category-row[data-category="배경"] .category-pick');
  await lib.settle(page, watch);
  steps.graySuggested = await snap(page);
  report.shots.push(await shot(page, config, 'p11_03_자동찍기_뒤.png'));

  // 3) Ctrl+Z 한 번: 앞 상태(종자 형태, 큰 물체 알림). Ctrl+Y: 다시 자동 찍기 뒤
  before = steps.graySuggested.version;
  await page.focus(sel('object-table'));
  await page.keyboard.press('Control+z');
  await waitVersion(page, watch, before);
  steps.grayUndo = await snap(page);
  before = steps.grayUndo.version;
  await page.focus(sel('object-table'));
  await page.keyboard.press('Control+y');
  await waitVersion(page, watch, before);
  steps.grayRedo = await snap(page);

  // 4) 중간색 알림 안 [사이에 낀 물체 n개 고르기] → [빼기]
  await page.click(sel('notice-midtone-button'));
  await lib.settle(page, watch);
  steps.midtonePicked = await snap(page);
  before = steps.midtonePicked.version;
  await page.click(sel('exclude-button'));
  await waitVersion(page, watch, before);
  steps.midtoneExcluded = await snap(page);
  report.shots.push(await shot(page, config, 'p11_04_사이에낀_뺌.png'));

  // 5) 새로 고침: 같은 모습(레시피·점·뺀 물체·꺼진 단추)
  await lib.openPage(page, config.url);
  await page.waitForFunction((n) => document.querySelectorAll('#file-list .file-item').length >= n,
    config.names.length, { timeout: 60000 });
  await clickFile(page, watch, gray);
  await page.click('#sample-category-list .category-row[data-category="배경"] .category-pick');
  await lib.settle(page, watch);
  steps.reloaded = await snap(page);

  // 6) 빈 종이(분석 전, 지금 레시피를 따름): 표본색 칸의 [표본 자동 찍기] → 찍지 못함(알림만, 점·판 번호 그대로)
  await clickFile(page, watch, blank);
  steps.blankOpened = await snap(page);
  await page.click(sel('samples-suggest-button'));
  await page.waitForFunction(() => document.querySelector('#notice-list .notice[data-source="suggest"]'), null,
    { timeout: 60000 });
  await lib.settle(page, watch);
  steps.blankFailed = await snap(page);
  report.shots.push(await shot(page, config, 'p11_05_자동찍기_실패.png'));

  // 7) 잎 레시피(표본색 레시피 '잎 변색·병반'): 표본색 칸은 보이지만 [표본 자동 찍기]는 없음
  await chooseRecipe(page, watch, 'leaf_lesion');
  steps.leaf = await snap(page);

  // 8) (재수정 1차 V11UI-03·02·01) 백미 + 회색 종이 + 흰 여백(100 dpi): 종자 형태로 분석하면 큰 물체 알림. 표 한 줄을 고르고
  //    [표본 자동 찍기]를 누른 뒤, 요청이 가는 동안(1.5초 늦춤) [빼기]·[되살리기]가 잠기고 Delete 가 요청을 보내지 않는지 봅니다.
  await chooseRecipe(page, watch, 'seed_shape');
  await clickFile(page, watch, white);
  await analyze(page, watch);
  steps.whiteAnalyzed = await snap(page);
  await page.click('#object-table-body tr');
  await lib.settle(page, watch);
  steps.whiteRowPicked = await state(page);
  let edits = 0;
  const countEdit = (req) => {
    if (/\/api\/images\/[^/]+\/edit$/.test(req.url())) {
      edits += 1;
    }
  };
  page.on('request', countEdit);
  const slowSuggest = async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 1500));
    await route.continue();
  };
  await page.route(/\/suggest-samples$/, slowSuggest);
  before = steps.whiteAnalyzed.version;
  await page.click(sel('notice-suggest-button'));
  await page.waitForFunction(() => window.PlantimgApp.getState().busy.indexOf('suggest') >= 0, null,
    { timeout: 60000 });
  steps.whiteSuggestDuring = await state(page);
  await page.focus(sel('object-table'));
  await page.keyboard.press('Delete');
  await page.waitForFunction(() => window.PlantimgApp.getState().busy.indexOf('suggest') < 0, null,
    { timeout: 60000 });
  steps.whiteSuggestDone = await state(page);       // 끝난 바로 뒤(잠깐 알림이 보이는 동안)
  await page.unroute(/\/suggest-samples$/, slowSuggest);
  await page.waitForFunction(() => {
    const s = window.PlantimgApp.getState();
    return s.photoRecipe === 'seed_shape_samples' && s.status === 'analyzed' && s.busy.length === 0
      && document.body.dataset.analyzing !== 'true';
  }, null, { timeout: 120000 });
  await waitVersion(page, watch, before);
  page.off('request', countEdit);
  steps.whiteSuggested = Object.assign(await snap(page), { edits: edits });
  report.shots.push(await shot(page, config, 'p11_09_백미_자동찍기_뒤.png'));

  // 9) (재수정 3.1 V3a-R11-3-E3) 막대 무늬가 낟알보다 많은 사진: 표본색 칸의 [표본 자동 찍기] → 점은 찍고(다시 분석),
  //    점 없이 빠지는 낟알 무리를 '주의' 알림으로 보입니다. 재수정 3.2(R113-N6)부터 서버의 결과 '주의'(suggest_lost)라
  //    자동 점을 쓰는 동안 다시 분석해도 남습니다.
  if (bars) {
    await clickFile(page, watch, bars);
    steps.barsOpened = await snap(page);
    await page.click(sel('samples-suggest-button'));
    await page.waitForFunction(() => {
      const s = window.PlantimgApp.getState();
      return document.querySelector('#notice-list .notice[data-code="suggest_lost"]') && s.status === 'analyzed'
        && s.busy.length === 0 && document.body.dataset.analyzing !== 'true';
    }, null, { timeout: 120000 });
    await lib.settle(page, watch);
    steps.barsSuggested = await snap(page);
    report.shots.push(await shot(page, config, 'p11_10_막대_빠진무리_주의.png'));
    before = steps.barsSuggested.version;
    await analyze(page, watch);
    await waitVersion(page, watch, before);
    steps.barsReanalyzed = await snap(page);
  }
}

async function mixedFlow(page, watch, report, config) {
  const steps = report.steps;
  const [dark, gray1] = config.names;
  await openFolder(page, watch, config);
  await chooseRecipe(page, watch, 'seed_shape');

  // 1) 짙은 종이 사진(앞): 기본 분석 → [모두 분석](종자 형태. 선택 없음)
  await clickFile(page, watch, dark);
  await analyze(page, watch);
  steps.darkAnalyzed = await snap(page);
  await openPlan(page, watch);
  steps.plan1 = await state(page);
  await runPlan(page, watch);
  steps.batch1 = Object.assign(await state(page), { photos: await allPhotos(page) });
  steps.export1 = await exportAll(page, watch);

  // 2) 회색 종이 사진 하나에서 [표본 자동 찍기]
  await clickFile(page, watch, gray1);
  steps.grayOpened = await snap(page);
  const before = steps.grayOpened.version;
  await page.click(sel('notice-suggest-button'));
  await page.waitForFunction(() => {
    const s = window.PlantimgApp.getState();
    return s.photoRecipe === 'seed_shape_samples' && s.status === 'analyzed' && s.busy.length === 0
      && document.body.dataset.analyzing !== 'true';
  }, null, { timeout: 120000 });
  await waitVersion(page, watch, before);
  steps.graySuggested = await snap(page);

  // 3) [모두 분석]: 확인 상자의 '사진마다 표본 자동 찍기'(기본 켬) → 끄고 시작
  await openPlan(page, watch);
  steps.plan2 = await state(page);
  report.shots.push(await shot(page, config, 'p11_06_모두분석_선택.png'));
  await page.click(sel('batch-suggest-toggle'));
  await lib.settle(page, watch);
  steps.plan2Off = await state(page);
  await runPlan(page, watch);
  steps.batchOff = Object.assign(await state(page), { photos: await allPhotos(page) });

  // 4) 다시 [모두 분석]: 기본(켬) 그대로 시작
  await openPlan(page, watch);
  steps.plan3 = await state(page);
  await runPlan(page, watch);
  steps.batchOn = Object.assign(await state(page), { photos: await allPhotos(page) });
  report.shots.push(await shot(page, config, 'p11_07_모두분석_켬_뒤.png'));
  // 찍지 못한 사진을 열어 알림을 봅니다
  const failedName = steps.batchOn.photos.filter((p) => p.suggest_failed).map((p) => p.name)[0];
  if (failedName) {
    await clickFile(page, watch, failedName);
    steps.failedPhoto = await snap(page);
    report.shots.push(await shot(page, config, 'p11_08_실패사진.png'));
  }

  // 5) 새로 고침: 목록의 '주의'와 사진마다의 점이 그대로
  await lib.openPage(page, config.url);
  await page.waitForFunction((n) => document.querySelectorAll('#file-list .file-item').length >= n,
    config.names.length, { timeout: 60000 });
  await lib.settle(page, watch);
  steps.reloaded = Object.assign(await state(page), { photos: await allPhotos(page) });

  // 6) 내보내기 2(모두 '종자 형태(표본색)')
  await clickFile(page, watch, dark);
  steps.export2 = await exportAll(page, watch);
}

main();
