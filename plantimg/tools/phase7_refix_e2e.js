/* 모두 분석(Phase 7) 검증 재수정 흐름: 검증 지적 U1·U3·U4·U5·U6·U7·U9 의 화면 꼴을 보고 JSON 으로 적습니다.

   tests/integration/test_app_batch_refix_e2e.py 가 부릅니다. 이 파일은 화면을 움직이고 본 것을 적기만 합니다.
   맞는지 틀린지는 파이썬 시험이 판단합니다. 꼴은 tools/phase7_batch_e2e.js 와 같습니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase7_refix_e2e.js --config <설정.json> --report <보고.json>
   설정(JSON)
     url      서버 주소(환경 변수 PLANTIMG_BATCH_TEST_GATE=<gate> 로 띄움)
     folder   실패 많은 폴더(정상 3장 + 깨진 PNG 여럿 + 0바이트 1장)
     first    첫 사진 이름(지금 사진. 일괄의 첫 대상)
     draw     직접 그리기 폴더(같은 낟알 사진 셋)
     drawFirst 그 폴더에서 고를 사진 이름
     points   표본 점 {범주 이름: [x, y]}(배경·배유)
     rect     그리던 영역에 찍을 꼭짓점 [[x, y], …](원본 좌표, 앞 둘만 씀)
     rect2    도는 동안 눌러 볼 다른 자리 셋
     gate     시험 관문 폴더
     shots    (선택) 캡처 폴더
   보고(JSON): steps {걸음 이름: 본 것}, error, watch, seconds */
'use strict';

const fs = require('fs');
const path = require('path');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const sel = lib.sel;
const GATE_WAIT_MS = 60000;

function readConfig() {
  if (!args.config || !args.report) {
    process.stderr.write('쓰는 법: node tools/phase7_refix_e2e.js --config <설정.json> --report <보고.json>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

/** 바꾸는 요청(GET 이 아닌 것)과 400 이상 응답을 적습니다. */
function requestLog(page) {
  const list = [];
  page.on('request', (r) => {
    if (r.method() !== 'GET') {
      list.push(r.method() + ' ' + new URL(r.url()).pathname);
    }
  });
  page.on('response', (r) => {
    if (r.status() >= 400) {
      list.push(r.status() + ' ' + r.request().method() + ' ' + new URL(r.url()).pathname);
    }
  });
  return { mark: () => list.length, since: (k) => list.slice(k) };
}

/** batch-box·사이드바 자리·표 안내 글·그리기 상태를 읽습니다. */
async function look(page) {
  return page.evaluate(() => {
    const byId = (id) => document.getElementById(id);
    const shown = (n) => Boolean(n) && !n.hidden && n.getClientRects().length > 0;
    const box = byId('batch-box');
    const st = window.PlantimgApp.getState();
    const vh = window.innerHeight;
    const side = box.parentElement;
    const sideRect = side.getBoundingClientRect();
    const list = byId('file-list');
    const listRect = list.getBoundingClientRect();
    // 사이드바 안에서 실제로 보이는 사진 줄(사이드바와 목록 상자 안에 다 들어온 줄)
    const visibleFiles = Array.from(list.querySelectorAll('.file-item')).filter((n) => {
      const r = n.getBoundingClientRect();
      return r.height > 0 && r.top >= Math.max(listRect.top, sideRect.top) - 0.5
        && r.bottom <= Math.min(listRect.bottom, sideRect.bottom, vh) + 0.5;
    }).length;
    const startBtn = box.querySelector('button[data-batch-key="start"]');
    const startRect = startBtn ? startBtn.getBoundingClientRect() : null;
    // 실패 목록은 batch-box 아래 따로 칸(batch-fail-box)에 있습니다.
    const failBox = byId('batch-fail-box');
    // q 에 쉼표가 있어도 두 칸 안에서만 찾게 :is() 로 묶습니다.
    const all = (q) => Array.from(document.querySelectorAll(':is(#batch-box, #batch-fail-box) :is(' + q + ')'));
    const failRect = failBox.getBoundingClientRect();
    return {
      text: [box, failBox].filter(shown).map((n) => n.innerText).join(' ').replace(/\s+/g, ' ').trim(),
      lines: all('.batch-line, .batch-sub, .note, .batch-fail-head > span')
        .map((n) => ({ cls: n.className, text: n.textContent.trim() })),
      buttons: all('button').map((b) => ({ key: b.dataset.batchKey || '', disabled: b.disabled,
        text: b.textContent.trim() })),
      failRows: all('.batch-fail-item').map((item) => {
        const name = item.querySelector('.batch-fail-name');
        return { name: name.textContent, clipped: name.scrollWidth > name.clientWidth + 1
          || name.scrollHeight > name.clientHeight + 1 };
      }),
      geom: {
        vh: vh, fileListH: Math.round(listRect.height), visibleFiles: visibleFiles,
        files: list.querySelectorAll('.file-item').length,
        boxH: Math.round(box.getBoundingClientRect().height),
        failBoxH: shown(failBox) ? Math.round(failRect.height) : 0,
        // 겹침 확인(위에서 아래로 batch-box, 실패 목록 칸, 사진 목록): 위 칸의 아래 끝이 다음 칸의 위 끝을 넘지 않아야 합니다.
        overlapListBox: Math.round((shown(failBox) ? failRect.bottom : box.getBoundingClientRect().bottom) - listRect.top),
        overlapBoxFail: shown(failBox) ? Math.round(box.getBoundingClientRect().bottom - failRect.top) : null,
        startVisible: startRect ? (startRect.top >= sideRect.top - 0.5 && startRect.bottom <= Math.min(sideRect.bottom, vh) + 0.5) : null,
        sideScroll: [side.scrollHeight, side.clientHeight],
      },
      removes: Array.from(document.querySelectorAll('#file-list .file-remove')).map((b) => b.disabled),
      tableMessage: shown(byId('table-message')) ? byId('table-message').textContent : '',
      toast: shown(byId('toast-box')) ? byId('toast-box').textContent : '',
      drawBtn: { disabled: byId('region-draw-button').disabled, pressed: byId('region-draw-button').getAttribute('aria-pressed') },
      parts: st.parts, frozenBy: st.frozenBy, batch: st.batch, currentId: st.currentId, status: st.status,
      partsGuide: shown(byId('parts-guide')) ? byId('parts-guide').textContent : '',
    };
  });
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
function release(gate, k) {
  fs.writeFileSync(gateFile(gate, k === 'all' ? 'go_all' : 'go_' + k), '');
}
function resetGate(gate) {
  for (const n of fs.readdirSync(gate)) {
    if (/^(at|go)_/.test(n)) {
      fs.unlinkSync(gateFile(gate, n));
    }
  }
}

async function clickFile(page, name) {
  const id = await page.evaluate((want) => {
    const it = Array.from(document.querySelectorAll('#file-list .file-item'))
      .find((n) => n.querySelector('.file-name').textContent === want);
    return it ? it.dataset.imageId : null;
  }, name);
  if (!id) {
    throw new Error('목록에 사진이 없습니다: ' + name);
  }
  await page.click('#file-list .file-item[data-image-id="' + id + '"] .file-name');
  await page.waitForFunction((w) => {
    const s = window.PlantimgApp.getState();
    return s.currentId === w && !s.loading && s.status !== null;
  }, id, { timeout: 60000 });
  return id;
}
async function chooseRecipe(page, watch, name) {
  const id = await page.evaluate((w) => {
    const it = Array.from(document.querySelectorAll('#recipe-list .recipe-item')).find((n) => n.textContent.trim() === w);
    return it ? it.dataset.recipeId : null;
  }, name);
  await page.click('#recipe-list .recipe-item[data-recipe-id="' + id + '"]');
  await page.waitForFunction((w) => window.PlantimgApp.getState().recipeId === w, id, { timeout: 30000 });
  await lib.settle(page, watch);
}
async function screenPoint(page, x, y) {
  return page.evaluate(([ix, iy]) => {
    const v = window.PlantimgApp.getViewer();
    const b = document.getElementById('photo-view').getBoundingClientRect();
    const p = v.imageToScreen(ix, iy);
    return { x: b.left + p[0], y: b.top + p[1] };
  }, [x, y]);
}
async function clickImage(page, x, y) {
  await lib.waitViewerIdle(page);
  const at = await screenPoint(page, x, y);
  await page.mouse.click(at.x, at.y);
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
    await clickImage(page, points[name][0], points[name][1]);
    await page.waitForFunction((w) => {
      const s = window.PlantimgApp.getState();
      return s.samplesMissing.indexOf(w) < 0 && s.busy.indexOf('samples') < 0;
    }, name, { timeout: 30000 });
    await lib.settle(page, watch);
  }
  await page.click(sel('sample-pick-button'));
  await lib.settle(page, watch);
}
async function waitBatchDone(page, watch) {
  await page.waitForFunction(() => {
    const s = window.PlantimgApp.getState();
    return s.batch && s.batch.status !== 'running' && s.frozenBy === '' && s.busy.length === 0;
  }, null, { timeout: 120000 });
  await lib.settle(page, watch);
}
async function openPlan(page) {
  await page.click('#batch-box button[data-batch-key="start"]');
  await page.waitForFunction(() => window.PlantimgApp.getState().batchPlan === true, null, { timeout: 30000 });
}

async function main() {
  const config = readConfig();
  const report = { steps: {}, error: null, watch: {}, seconds: 0 };
  const t0 = Date.now();
  const pw = lib.loadPlaywright();
  const browser = await pw.chromium.launch();
  const shot = async (page, name) => {
    if (config.shots) {
      fs.mkdirSync(config.shots, { recursive: true });
      await page.screenshot({ path: path.join(config.shots, name + '.png') });
    }
  };
  let page = null;
  let watch = null;
  try {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: 'light', locale: 'ko-KR' });
    page = await ctx.newPage();
    watch = new lib.Watch(page, config.url);
    const log = requestLog(page);
    const gate = config.gate;
    await lib.openPage(page, config.url);

    // ---- A) 실패 많은 폴더 ----
    await lib.pastePath(page, 'path-input', config.folder);
    await page.waitForFunction((n) => document.querySelectorAll('#file-list .file-item').length >= n, config.count,
      { timeout: 30000 });
    await lib.settle(page, watch);
    await clickFile(page, config.first);
    await lib.settle(page, watch);
    await lib.waitTiles(page);
    await openPlan(page);
    report.steps.a1_plan = await look(page);
    // U4·U9: 지금 사진(첫 대상)을 일괄이 분석하는 동안
    resetGate(gate);
    await page.click('#batch-box button[data-batch-key="begin"]');
    await waitGate(gate, 1);
    await page.waitForFunction(() => {
      const s = window.PlantimgApp.getState();
      return s.frozenBy === 'batch' && s.batch && s.batch.status === 'running';
    }, null, { timeout: 30000 });
    await page.waitForTimeout(800);
    report.steps.a2_running_current = await look(page);
    await shot(page, 'refix_a2_지금사진_분석중');
    release(gate, 'all');
    await waitBatchDone(page, watch);
    report.steps.a3_done = await look(page);
    await shot(page, 'refix_a3_실패많음_1440x900');
    // U3: 내보내기 알림
    let k = log.mark();
    // 알림은 몇 초 뒤 사라지므로 바뀔 때마다 글을 모아 둡니다
    await page.evaluate(() => {
      window.__toasts = [];
      const box = document.getElementById('toast-box');
      new MutationObserver(() => window.__toasts.push(box.textContent)).observe(box,
        { childList: true, characterData: true, subtree: true, attributes: true });
    });
    await page.click(sel('export-button'));
    await page.waitForFunction(() => window.__toasts.some((t) => /내보냈습니다/.test(t)), null, { timeout: 120000 });
    report.steps.a4_export = { look: await look(page), reqs: log.since(k),
      toast: await page.evaluate(() => window.__toasts.filter((t) => /내보냈습니다/.test(t)).pop()) };
    await lib.settle(page, watch);
    // U7(b): 최소 면적(mm²)을 바꾼 뒤의 확인 상자(못 함 = 깨진 사진들)
    await page.fill(sel('min-area-input'), '0.05');
    await page.press(sel('min-area-input'), 'Enter');
    await page.waitForFunction(() => {
      const s = window.PlantimgApp.getState();
      return s.status === 'analyzed' && s.busy.length === 0;
    }, null, { timeout: 60000 });
    await lib.settle(page, watch);
    await openPlan(page);
    report.steps.a5_plan_cannot = await look(page);
    await page.click('#batch-box button[data-batch-key="cancel"]');
    await lib.settle(page, watch);
    // U7(a): 한 장만 다시 시도했는데 또 실패
    const retryKey = await page.evaluate(() => {
      const b = document.querySelector('#batch-fail-box button[data-batch-key^="retry:"]');
      return b ? b.dataset.batchKey : null;
    });
    await page.click('#batch-fail-box button[data-batch-key="' + retryKey + '"]');
    await page.waitForFunction(() => {
      const s = window.PlantimgApp.getState();
      return s.batch && s.batch.status === 'running';
    }, null, { timeout: 30000 }).catch(() => null);
    await waitBatchDone(page, watch);
    report.steps.a6_retry_again = await look(page);
    await shot(page, 'refix_a6_다시시도_또실패');
    // U1: 낮은 창(1100 × 700)
    await page.setViewportSize({ width: 1100, height: 700 });
    await page.waitForTimeout(300);
    report.steps.a7_small = await look(page);
    await shot(page, 'refix_a7_실패많음_1100x700');
    // 사이드바를 끝까지 굴린 뒤(낮은 창에서는 사이드바가 굴러야 합니다)
    const scrollSide = async (to) => page.evaluate((t) => {
      const side = document.getElementById('batch-box').parentElement;
      side.scrollTop = t === 'end' ? side.scrollHeight : 0;
    }, to);
    await scrollSide('end');
    await page.waitForTimeout(200);
    report.steps.a7_small_scrolled = await look(page);
    await shot(page, 'refix_a7b_실패많음_1100x700_굴림');
    await scrollSide('top');
    // 펼쳐도
    const more = await page.$('#batch-fail-box button[data-batch-key="more"]');
    if (more) {
      await more.click();
      await page.waitForTimeout(300);
    }
    report.steps.a8_small_open = await look(page);
    await shot(page, 'refix_a8_실패많음_펼침_1100x700');
    await scrollSide('end');
    await page.waitForTimeout(200);
    report.steps.a8_small_open_scrolled = await look(page);
    await scrollSide('top');
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.waitForTimeout(300);
    report.steps.a9_open_1440 = await look(page);
    await shot(page, 'refix_a9_실패많음_펼침_1440x900');
    report.watch.a = watch.summary();

    // ---- B) 직접 그리기(U5·U6) ----
    await lib.pastePath(page, 'path-input', config.draw);
    await page.waitForFunction((n) => document.querySelectorAll('#file-list .file-item').length >= n, config.count + 3,
      { timeout: 30000 });
    await lib.settle(page, watch);
    await clickFile(page, config.drawFirst);
    await lib.settle(page, watch);
    await lib.waitTiles(page);
    await chooseRecipe(page, watch, '배 면적비');
    await page.click('#part-source-control .seg[data-value="draw"]');
    await page.waitForFunction(() => window.PlantimgApp.getState().parts.source === 'draw', null, { timeout: 30000 });
    await lib.settle(page, watch);
    await pickAll(page, watch, ['배경', '배유'], config.points);
    await page.click(sel('analyze-button'));
    await lib.waitStatus(page, 'analyzed');
    await lib.settle(page, watch);
    await page.click(sel('region-draw-button'));
    await lib.settle(page, watch);
    await clickImage(page, config.rect[0][0], config.rect[0][1]);
    await clickImage(page, config.rect[1][0], config.rect[1][1]);
    await page.waitForTimeout(400);
    report.steps.b1_draft = await look(page);
    k = log.mark();
    await page.click('#batch-box button[data-batch-key="start"]', { force: true, timeout: 3000 }).catch(() => null);
    await page.waitForTimeout(800);
    report.steps.b2_click_start = { look: await look(page), reqs: log.since(k) };
    await page.keyboard.press('Escape');          // 그리던 점을 버림(그리기는 켜 둠)
    await page.waitForTimeout(300);
    report.steps.b3_draw_no_points = await look(page);
    resetGate(gate);
    await openPlan(page);
    await page.click('#batch-box button[data-batch-key="begin"]');
    await waitGate(gate, 1);
    await page.waitForFunction(() => window.PlantimgApp.getState().frozenBy === 'batch', null, { timeout: 30000 });
    await page.waitForTimeout(500);
    report.steps.b4_running = await look(page);
    k = log.mark();
    for (const p of config.rect2.slice(0, 3)) {
      await clickImage(page, p[0], p[1]);
    }
    await page.waitForTimeout(400);
    report.steps.b5_clicks = { look: await look(page), reqs: log.since(k) };
    await shot(page, 'refix_b5_도는중_사진누름');
    release(gate, 'all');
    await waitBatchDone(page, watch);
    report.steps.b6_done = await look(page);
    report.watch.b = watch.summary();
  } catch (e) {
    report.error = String((e && e.stack) || e);
    if (page) {
      try {
        report.steps.zz_error = await look(page);
        await shot(page, 'refix_zz_error');
      } catch (x) { /* 남기지 못해도 보고는 씁니다 */ }
    }
    if (watch) {
      report.watch.error = watch.summary();
    }
  } finally {
    report.seconds = (Date.now() - t0) / 1000;
    await browser.close();
    fs.writeFileSync(args.report, JSON.stringify(report, null, 1));
  }
}

main();
