/* 부분 영역(Phase 6) 검증 재수정의 화면 흐름(UI-P6-01·02·03·04·05)을 돌리고, 본 것을 JSON 으로 적습니다.

   tests/integration/test_app_parts_refix_e2e.py 가 부릅니다. 이 파일은 화면을 움직이고 본 것을 적기만 합니다.
   맞는지 틀린지는 파이썬 시험이 판단합니다. 꼴은 tools/phase6_parts_e2e.js 와 같습니다(도움 함수는 그 파일이 부르면 바로
   흐름을 돌리므로 여기에 필요한 만큼 옮겨 두었습니다).

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase6_refix_e2e.js --config <설정.json> --report <보고.json> --part <1|2>
   설정(JSON)
     url     서버 주소(python -m plantimg.app --no-browser --port 0 --results … --my-recipes … --regions …)
     color   '배 낟알(색)': {path, points({범주: [x, y]}), rects([{points, center}]) 낟알 안의 네모}
     draw    '배 낟알(그리기)': {path, points, grains([{center}])}
   하는 일(밝은 화면, 1440 × 900, 기기 픽셀 1배)
     --part 1
       R1(UI-P6-01) '배 낟알(그리기)': 종자 형태로 분석 → 배 면적비 → [직접 그리기] → 표본 → 분석 → 잎 면적·형태 → 배 면적비
          → [영역 그리기] → Ctrl+Z(레시피 바꿈을 되돌림) → 사진 세 번 누름 → Enter
       R2(UI-P6-02) '배 낟알(색)': 배 면적비 → [직접 그리기] → 표본 → 분석 → [영역 그리기] → 네모 하나 닫기 → 꼭짓점 둘
          → [되돌리기] 단추
       R3(UI-P6-03) 같은 사진: Esc → 두 낟알에 걸친 다각형 → Enter → 알림 글
       R4(UI-P6-04) 같은 사진: 네모 가운데의 겹침 캔버스 화소를 [윤곽] 켬·끔·다시 켬으로 읽음
     --part 2(같은 --regions 로 서버를 다시 띄운 뒤)
       R5(UI-P6-05) '배 낟알(색)'을 다시 열어 부분 영역 칸의 영역 파일 글을 읽음
   보고(JSON)
     steps {단계 이름: 그때 읽은 것}, error(멈춘 곳과 까닭, 없으면 null), watch(콘솔 오류·실패한 요청) */
'use strict';

const fs = require('fs');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const sel = lib.sel;

function readConfig() {
  if (!args.config || !args.report || !args.part) {
    process.stderr.write('쓰는 법: node tools/phase6_refix_e2e.js --config <설정.json> --report <보고.json> --part <1|2>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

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
      regions: part.filter((r) => r.method === 'POST' && /\/regions$/.test(r.path) && !r.status).length,
      undo: part.filter((r) => r.method === 'POST' && /\/undo$/.test(r.path) && !r.status).length,
      failed: part.filter((r) => r.status >= 400).map((r) => r.status + ' ' + r.method + ' ' + r.path),
    };
  };
  return log;
}

async function state(page) {
  return page.evaluate(() => {
    const st = window.PlantimgApp.getState();
    const byId = (id) => document.getElementById(id);
    const shown = (node) => Boolean(node) && !node.hidden && node.getClientRects().length > 0;
    return {
      parts: st.parts,
      recipeId: st.recipeId,
      busy: st.busy,
      mode: window.PlantimgApp.getViewer().getState().mode,
      drawPressed: byId('region-draw-button').getAttribute('aria-pressed'),
      fileNote: shown(byId('region-file-note')) ? byId('region-file-note').textContent : '',
      outlinesPressed: byId('show-outlines-button').getAttribute('aria-pressed'),
      live: Array.from(document.querySelectorAll('[aria-live]')).map((n) => n.textContent).join(' | '),
      notices: byId('notice-list') ? byId('notice-list').textContent : '',
    };
  });
}

async function screenPoint(page, x, y) {
  return page.evaluate(([ix, iy]) => {
    const viewer = window.PlantimgApp.getViewer();
    const box = document.getElementById('photo-view').getBoundingClientRect();
    const p = viewer.imageToScreen(ix, iy);
    return { x: box.left + p[0], y: box.top + p[1] };
  }, [x, y]);
}

async function clickImage(page, x, y) {
  await lib.waitViewerIdle(page);
  const at = await screenPoint(page, x, y);
  await page.mouse.click(at.x, at.y);
}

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
  await page.click(sel('sample-pick-button'));
  await lib.settle(page, watch);
}

async function analyze(page, watch, rows) {
  await page.click(sel('analyze-button'));
  await lib.waitStatus(page, 'analyzed');
  await lib.waitRows(page, rows);
  await lib.settle(page, watch);
}

async function chooseDraw(page, watch) {
  await page.click('#part-source-control .seg[data-value="draw"]');
  await page.waitForFunction(() => window.PlantimgApp.getState().parts.source === 'draw', null,
                             { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
}

async function pickMissingAndAnalyze(page, watch, points) {
  const miss = await page.evaluate(() => window.PlantimgApp.getState().samplesMissing);
  if (miss.length) {
    await pickAll(page, watch, miss, points);
  }
  await analyze(page, watch, 3);
}

async function waitRegions(page, watch, want) {
  await page.waitForFunction((n) => {
    const st = window.PlantimgApp.getState();
    return st.parts.regions === n && !st.parts.draining && st.parts.queued === 0 && st.busy.length === 0;
  }, want, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
}

async function sleep(ms) {
  await new Promise((resolve) => setTimeout(resolve, ms));
}

async function part1(page, watch, report, config, log) {
  const draw = config.draw;
  // R1(UI-P6-01)
  await openPhoto(page, watch, draw.path);
  await chooseRecipeByName(page, watch, '종자 형태');
  await analyze(page, watch, 3);
  await chooseRecipeByName(page, watch, '배 면적비');
  await chooseDraw(page, watch);
  await pickMissingAndAnalyze(page, watch, draw.points);
  await chooseRecipeByName(page, watch, '잎 면적·형태');
  await chooseRecipeByName(page, watch, '배 면적비');
  await page.click(sel('region-draw-button'));
  await lib.settle(page, watch);
  report.steps.r1_draw_on = await state(page);
  await page.keyboard.press('Control+z');
  await page.waitForFunction(() => window.PlantimgApp.getState().recipeId !== null, null, { timeout: lib.WAIT_MS });
  await sleep(300);
  await lib.settle(page, watch);
  report.steps.r1_after_undo = await state(page);
  let mark = log.mark();
  const c = draw.grains[0].center;
  await clickImage(page, c[0], c[1]);
  await clickImage(page, c[0] + 20, c[1]);
  await clickImage(page, c[0] + 20, c[1] + 20);
  const mid = await state(page);
  await page.keyboard.press('Enter');
  await sleep(400);
  await lib.settle(page, watch);
  report.steps.r1_clicks = { mid: mid, after: await state(page), requests: log.since(mark) };

  // R2(UI-P6-02)
  const color = config.color;
  await openPhoto(page, watch, color.path);
  await chooseRecipeByName(page, watch, '배 면적비');
  await chooseDraw(page, watch);
  await pickMissingAndAnalyze(page, watch, color.points);
  await page.click(sel('region-draw-button'));
  await lib.settle(page, watch);
  const rect = color.rects[0].points;
  for (const p of rect) {
    await clickImage(page, p[0], p[1]);
  }
  await page.keyboard.press('Enter');
  await waitRegions(page, watch, 1);
  const q = color.rects[1].points;                 // 다른 낟알 네모의 대각 두 꼭짓점(닫힘 거리보다 멂)
  await clickImage(page, q[0][0], q[0][1]);
  await clickImage(page, q[2][0], q[2][1]);
  const before = await state(page);
  mark = log.mark();
  await page.click(sel('undo-button'));
  await sleep(400);
  await lib.settle(page, watch);
  report.steps.r2_undo_button = { before: before, after: await state(page), requests: log.since(mark) };

  // R3(UI-P6-03): 두 낟알에 걸친 다각형. 남은 꼭짓점을 버리고 그리기가 켜진 채로 둡니다
  await page.keyboard.press('Escape');
  await lib.settle(page, watch);
  const now = await state(page);
  if (now.parts.draftPoints > 0) {
    await page.keyboard.press('Escape');
    await lib.settle(page, watch);
  }
  if (!(await state(page)).parts.drawing) {
    await page.click(sel('region-draw-button'));
    await lib.settle(page, watch);
  }
  let [p0, p1] = [color.rects[1].center, color.rects[2].center];
  if (p0[0] > p1[0]) {
    [p0, p1] = [p1, p0];
  }
  const span = [[p0[0], p0[1] - 4], [p1[0], p1[1] - 4], [p1[0], p1[1] + 4], [p0[0], p0[1] + 4]];
  // 요청 셈은 꼭짓점을 찍기 전부터 합니다(Phase 8 재확인). 넷째 점은 첫 점과 사진 좌표로 8 px 떨어져 있어, 보기 배율에 따라
  // 첫 꼭짓점 가까이(CLOSE_FIRST_PX, 화면 8 px)로 잡혀 그 자리에서 영역이 닫히고 요청이 Enter 보다 먼저 갑니다.
  // 부하가 걸린 전체 시험에서 이 순서로 요청이 셈에서 빠져 regions 0 으로 가끔 실패했습니다(main 54519c3 에서도 같음).
  // 어느 쪽으로 닫혀도 이 걸음이 보내는 영역 요청은 하나입니다.
  mark = log.mark();
  for (const p of span) {
    await clickImage(page, p[0], p[1]);
  }
  await page.keyboard.press('Enter');
  await waitRegions(page, watch, 2);
  report.steps.r3_span = { after: await state(page), requests: log.since(mark), points: span };

  // R4(UI-P6-04): [윤곽]을 끄면 부분 영역도 꺼짐
  await page.keyboard.press('Escape');
  await page.keyboard.press('Escape');
  await lib.settle(page, watch);
  const m = color.rects[0].center;
  await page.click(sel('show-numbers-button'));    // 번호 알약이 네모 가운데를 가리지 않게 번호를 끕니다
  await lib.settle(page, watch);
  const on = await overlayPixel(page, m[0], m[1]);
  await page.click(sel('show-outlines-button'));
  await lib.settle(page, watch);
  const off = await overlayPixel(page, m[0], m[1]);
  const offState = await state(page);
  await page.click(sel('show-outlines-button'));
  await lib.settle(page, watch);
  const again = await overlayPixel(page, m[0], m[1]);
  report.steps.r4_toggle = { on: on, off: off, again: again, offState: offState };
}

async function part2(page, watch, report, config) {
  await openPhoto(page, watch, config.color.path);
  await chooseRecipeByName(page, watch, '배 면적비');
  await lib.settle(page, watch);
  const st = await state(page);
  st.info = await page.evaluate(async () => {
    const id = window.PlantimgApp.getState().currentId;
    const info = await (await fetch('/api/images/' + encodeURIComponent(id), { cache: 'no-store' })).json();
    return { parts: info.parts };
  });
  report.steps.r5_reopen = st;
}

async function main() {
  const config = readConfig();
  const report = { steps: {}, error: null, watch: {} };
  const pw = lib.loadPlaywright();
  if (!pw) {
    report.error = { step: 'start', message: 'Playwright 를 불러오지 못했습니다' };
    fs.writeFileSync(args.report, JSON.stringify(report, null, 1));
    process.exit(3);
  }
  const browser = await pw.chromium.launch();
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1,
                                               colorScheme: 'light' });
    const page = await context.newPage();
    const watch = new lib.Watch(page, config.url);
    const log = requestLog(page);
    try {
      await lib.openPage(page, config.url);
      if (String(args.part) === '1') {
        await part1(page, watch, report, config, log);
      } else {
        await part2(page, watch, report, config);
      }
    } catch (e) {
      try {
        report.last = await state(page);         // 멈춘 때의 화면(까닭 찾기용)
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

main();
