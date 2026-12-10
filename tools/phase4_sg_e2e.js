/* SG 화면 흐름을 처음부터 끝까지 돌리고, 본 것을 JSON 으로 적습니다(SG 화면 단계 C, 2026-12-10).

   tests/integration/test_app_sg_e2e.py 가 부릅니다. 이 파일은 화면을 움직이고 본 것을 적기만 합니다.
   맞는지 틀린지는 파이썬 시험이 판단합니다(엔진으로 다시 잰 값, 결과 폴더의 파일과 견줍니다).
   기존 흐름(tools/phase4_e2e.js)과 따로 둡니다. 그 흐름의 시간 상한을 건드리지 않으려는 것입니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase4_sg_e2e.js --config <설정.json> --report <보고.json>
   설정(JSON)
     url     서버 주소(python -m plantimg.app --no-browser --port 0 --results <폴더>)
     scenes  tools/phase4_scenes.py --sg 가 출력한 경로 모음(sg: 600 dpi, sg_noscale: 해상도 정보 없음). 합성 사진입니다
     shots   (선택) 단계마다 캡처를 둘 폴더
   하는 일(한 서버, 밝은 화면, 1440 × 900)
     열기 → 분석 → [SG](마우스) → 사진 위 선의 픽셀(가로 길이 선·세로 폭 선, 화면 배율 200 %) → 윤곽 끄기 → 내가 뺀 물체
     → 키보드로 정의 옮기기 → SG 표 정렬 → 고른 물체 → 까락·지경 제거 세기 4 → 정사각형 → 잘못된 세기 → [기본값 쓰기]
     → SG 로 내보내기 → Feret 으로 내보내기 → 세기를 고치자마자 Ctrl+S(이어 내보내기) → 축척 없는 사진 → 낮은 창(1100 × 720)의 쪽 넘침
     → 화면 배율 200 %(기기 픽셀 2배)에서 선의 픽셀
   보고(JSON)
     steps   {단계 이름: 그때 화면에서 읽은 것}. snap 은 tools/phase4_lib.js 의 snapshot, sg 는 SG 칸·까락·지경 칸·
             마지막 내보내기 칸, api 는 그때 서버의 결과(GET /api/images/<id>/result), viewer 는 사진 보기의 상태와 그리기 수.
             몇 단계에는 audit(DESIGN 8장의 잴 수 있는 것)가 붙습니다
     done    끝까지 갔으면 ['sg']
     error   멈춘 곳과 까닭(없으면 null)
     watch   콘솔 오류·경고, 실패한 요청, 서버 밖으로 나간 요청(tools/phase4_lib.js 의 Watch). dpr2 는 둘째 창
     seconds 걸린 시간
   색 값을 이 파일에 적지 않습니다. 선의 색은 화면이 tokens.css 에서 푼 값을 읽어 와 파이썬 시험이 견줍니다. */
'use strict';

const fs = require('fs');
const path = require('path');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const sel = lib.sel;
const seg = (group, value) => sel(group) + ' .seg[data-value="' + value + '"]';

function readConfig() {
  if (!args.config || !args.report) {
    process.stderr.write('쓰는 법: node tools/phase4_sg_e2e.js --config <설정.json> --report <보고.json>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

/** SG 화면 단계에서 더한 칸을 글로 읽습니다(snapshot 에 없는 것). */
async function sgView(page) {
  return page.evaluate(() => {
    const byId = (id) => document.getElementById(id);
    const shown = (node) => Boolean(node) && !node.hidden && node.getClientRects().length > 0;
    const txt = (id) => (shown(byId(id)) ? byId(id).innerText.replace(/\s+/g, ' ').trim() : '');
    const heads = Array.from(byId('selected-box').querySelectorAll('.small-head'));
    const sgHead = heads.find((n) => n.textContent === 'SG');
    return {
      defs: Array.from(document.querySelectorAll('[id="definition-control"] .seg')).map((b) => ({
        value: b.dataset.value, text: b.textContent, title: b.title, checked: b.getAttribute('aria-checked'),
        tab: b.tabIndex })),
      defNote: txt('definition-note'),
      defNoteTitle: byId('definition-note').title,
      headIds: Array.from(document.querySelectorAll('[id="object-table-head"] th')).map((th) => th.dataset.sort || ''),
      ariaSort: Array.from(document.querySelectorAll('[id="object-table-head"] th'))
        .map((th) => th.getAttribute('aria-sort') || ''),
      selectedHeads: heads.map((n) => [n.textContent, n.title]),
      selectedSg: sgHead && sgHead.nextElementSibling ? Array.from(sgHead.nextElementSibling.children).map((d) => [
        d.querySelector('dt').textContent, d.querySelector('dt').title,
        d.querySelector('dd').innerText.replace(/\s+/g, ' ').trim()]) : null,
      focusValue: document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.value || '' : '',
      thin: {
        shown: shown(byId('thin-box')), value: byId('thin-input').value, unit: txt('thin-unit'),
        invalid: byId('thin-input').getAttribute('aria-invalid'), error: txt('thin-error'), help: txt('thin-help'),
        resolution: txt('thin-resolution'), rect: txt('thin-rect-note'), scope: txt('thin-scope'),
        removed: txt('thin-removed'),
        kernel: (document.querySelector('[id="thin-kernel-control"] .seg[aria-checked="true"]') || { dataset: {} })
          .dataset.value || '',
      },
      exportQa: txt('export-qa-lines'),
      exportQaHidden: byId('export-qa-lines').hidden,
    };
  });
}

/** 서버의 지금 결과(화면을 거치지 않은 값) */
async function apiResult(page) {
  return page.evaluate(async () => {
    const id = window.PlantimgApp.getState().currentId;
    const response = await fetch('/api/images/' + encodeURIComponent(id) + '/result', { cache: 'no-store' });
    const r = await response.json();
    return {
      version: r.version, definition: r.definition, definitions: r.definitions, sg_measured: r.sg_measured,
      columns: r.columns, summary: r.summary, thin: r.thin, settings: r.settings,
      rows: r.rows.map((row) => ({ label: row.label, values: row.values, sg_lines: row.sg_lines,
                                   user_excluded: row.user_excluded, anchor: row.anchor })),
    };
  });
}

async function apiState(page) {
  return page.evaluate(async () => {
    const response = await fetch('/api/state', { cache: 'no-store' });
    const st = await response.json();
    return { last_export: st.last_export };
  });
}

/** 사진 보기의 상태와 지난 그리기의 수 */
async function viewerInfo(page) {
  await lib.waitViewerIdle(page);
  return page.evaluate(() => {
    const viewer = window.PlantimgApp.getViewer();
    const st = viewer.getState();
    const stats = viewer.getStats();
    return { measureLines: st.measureLines, drawn: stats.measureLines, objectsDrawn: stats.objectsDrawn,
             zoom: st.zoom, dpr: st.devicePixelRatio, outlines: document.getElementById('show-outlines-button')
               .getAttribute('aria-pressed') };
  });
}

/** 사진 좌표 (ix, iy) 둘레의 윤곽 캔버스 픽셀(기기 픽셀). axis 'y' 이면 그 x 에서 세로로, 'x' 이면 그 y 에서 가로로
    2n 개를 읽습니다. 돌려주는 값: {at: 기기 픽셀 좌표(실수), start: 첫 픽셀의 좌표(정수), list: [[r, g, b, a] …]} */
async function pixelsAcross(page, ix, iy, axis, n) {
  await lib.waitViewerIdle(page);
  return page.evaluate(([x, y, along, half]) => {
    // 사진 보기의 캔버스에서 바로 읽지 않고 따로 만든 캔버스에 옮겨 그린 뒤 읽습니다(tools/phase4_lib.js 와 같은 방식)
    const read = (canvas, rx, ry, w, h) => {
      const copy = document.createElement('canvas');
      copy.width = w;
      copy.height = h;
      const ctx = copy.getContext('2d', { willReadFrequently: true });
      ctx.drawImage(canvas, rx, ry, w, h, 0, 0, w, h);
      return ctx.getImageData(0, 0, w, h).data;
    };
    const viewer = window.PlantimgApp.getViewer();
    const dpr = viewer.getState().devicePixelRatio;
    const at = viewer.imageToScreen(x, y);
    const px = at[0] * dpr;
    const py = at[1] * dpr;
    const canvas = document.getElementById('photo-view').querySelector('canvas[data-layer="overlay"]');
    let data;
    let start;
    if (along === 'y') {
      start = Math.round(py) - half;
      data = read(canvas, Math.floor(px), start, 1, 2 * half);
    } else {
      start = Math.round(px) - half;
      data = read(canvas, start, Math.floor(py), 2 * half, 1);
    }
    const list = [];
    for (let i = 0; i < 2 * half; i += 1) {
      list.push([data[4 * i], data[4 * i + 1], data[4 * i + 2], data[4 * i + 3]]);
    }
    return { at: along === 'y' ? py : px, cross: along === 'y' ? px : py, start: start, dpr: dpr, list: list };
  }, [ix, iy, axis, n || 5]);
}

/** 결과 행 가운데 길이 선이 가로(두 끝의 y 가 같음)이고 폭 선이 세로(두 끝의 x 가 같음)인 물체(가장 긴 것).
    돌려주는 값: {label, L, W}(sg_lines 그대로. OpenCV 방식 좌표) */
function straightObject(result) {
  let best = null;
  for (const row of result.rows) {
    const s = row.sg_lines;
    if (!s || row.user_excluded) {
      continue;
    }
    const flat = s.L[0][1] === s.L[1][1] && Math.abs(s.W[0][0] - s.W[1][0]) < 1e-9;
    const length = Math.abs(s.L[1][0] - s.L[0][0]);
    if (flat && (!best || length > best.length)) {
      best = { label: row.label, L: s.L, W: s.W, length: length };
    }
  }
  return best;
}

/** 선 위 두 곳(길이 선의 1/4 지점, 폭 선의 1/4 지점)에서 선을 가로지르는 픽셀을 읽습니다.
    sg_lines 는 픽셀 중심 좌표이므로 사진 좌표로는 0.5 를 더합니다. */
async function lineCross(page, obj) {
  const lx = obj.L[0][0] + 0.25 * (obj.L[1][0] - obj.L[0][0]) + 0.5;
  const ly = obj.L[0][1] + 0.5;
  const wx = obj.W[0][0] + 0.5;
  const wy = obj.W[0][1] + 0.25 * (obj.W[1][1] - obj.W[0][1]) + 0.5;
  return {
    length: await pixelsAcross(page, lx, ly, 'y', 5),
    width: await pixelsAcross(page, wx, wy, 'x', 5),
  };
}

async function waitAnalyzedAfter(page, watch, before) {
  await page.waitForFunction((old) => Number(document.body.dataset.version || 0) > old
    && document.body.dataset.status === 'analyzed' && document.body.dataset.analyzing !== 'true', before,
  { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
}

async function version(page) {
  return page.evaluate(() => Number(document.body.dataset.version || 0));
}

async function typeThin(page, text) {
  await page.click(sel('thin-input'), { clickCount: 3 });
  await page.keyboard.press('Control+A');
  if (text === '') {
    await page.keyboard.press('Backspace');
  } else {
    await page.keyboard.type(text);
  }
}

/** 내보내기를 누르고 '내보냈습니다' 알림과 마지막 내보내기 칸이 바뀔 때까지 기다립니다. */
async function exportNow(page, watch, before) {
  await page.click(sel('export-button'));
  await page.waitForFunction((old) => {
    const box = document.getElementById('toast-box');
    const name = document.getElementById('export-folder-name').textContent;
    return !box.hidden && box.textContent.indexOf('내보냈습니다.') >= 0 && name && name !== old;
  }, before, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
}

/** 흐름 하나: 단계마다 화면을 읽어 report.steps 에 적습니다. */
class Flow {
  constructor(page, watch, report, shots) {
    this.page = page;
    this.watch = watch;
    this.report = report;
    this.shots = shots;
    this.count = 0;
  }

  /** 가라앉기를 기다린 뒤 화면을 읽어 적습니다. withApi 이면 서버의 결과도, audit 이면 DESIGN 8장의 잴 것도 적습니다. */
  async record(name, extra, options) {
    const o = options || {};
    await lib.settle(this.page, this.watch);
    const step = { snap: await lib.snapshot(this.page), sg: await sgView(this.page), viewer: await viewerInfo(this.page) };
    if (o.api) {
      step.api = await apiResult(this.page);
    }
    if (o.audit) {
      step.audit = await lib.designAudit(this.page);
    }
    this.report.steps[name] = Object.assign(step, extra || {});
    this.count += 1;
    if (this.shots) {
      const file = String(this.count).padStart(2, '0') + '_sg_' + name + '.png';
      await this.page.screenshot({ path: path.join(this.shots, file) });
    }
    return step;
  }
}

async function flowSg(page, watch, report, config) {
  const flow = new Flow(page, watch, report, config.shots);
  const scenes = config.scenes;
  report.tokens = await lib.photoTokens(page);

  // 1) 열기(분석 전): 까락·지경 제거 칸은 세기 0, 원형
  await lib.pastePath(page, 'empty-path-input', scenes.sg);
  await lib.waitStatus(page, 'ready');
  await lib.waitTiles(page);
  await flow.record('opened');

  // 2) 분석: 먼저 보이는 정의는 Feret. 사진 위 선은 없습니다
  let before = await version(page);
  await page.click(sel('analyze-button'));
  await waitAnalyzedAfter(page, watch, before);
  await lib.waitTiles(page);
  const analyzed = await flow.record('analyzed', null, { api: true });

  // 3) [SG] 를 마우스로: 표·안내 줄·요약이 SG 이고 사진 위에 물체마다 선 둘
  await page.click(seg('definition-control', 'SG'));
  await flow.record('sg_mouse', null, { audit: true });

  // 4) 사진 위 선의 픽셀: 길이 선이 가로이고 폭 선이 세로인 물체를 200 % 로 가운데에 두고 선을 가로질러 읽습니다
  const obj = straightObject(analyzed.api);
  if (!obj) {
    throw new Error('길이 선이 가로이고 폭 선이 세로인 물체가 이 장면에 없습니다.');
  }
  report.lineObject = obj;
  await lib.showObject(page, obj.label, 2);
  await flow.record('lines_on', { cross: await lineCross(page, obj) });
  // 윤곽을 끄면 선도 꺼집니다
  await page.click(sel('show-outlines-button'));
  await flow.record('lines_outlines_off', { cross: await lineCross(page, obj) });
  await page.click(sel('show-outlines-button'));
  await flow.record('lines_outlines_on', { cross: await lineCross(page, obj) });
  // 다른 정의(Feret)에서는 선이 없습니다
  await page.click(seg('definition-control', 'Feret'));
  await flow.record('lines_feret', { cross: await lineCross(page, obj) });
  await page.click(seg('definition-control', 'SG'));
  // 내가 뺀 물체에는 그리지 않습니다(QA 그림과 같음). 되돌리면 다시 보입니다
  await page.click(sel('object-row-' + obj.label));
  before = await version(page);
  await page.keyboard.press('Delete');
  await flow.record('lines_excluded', { cross: await lineCross(page, obj) });
  if ((await version(page)) <= before) {
    throw new Error('Delete 로 물체를 빼지 못했습니다.');
  }
  before = await version(page);
  await page.keyboard.press('Control+z');
  await page.waitForFunction((old) => Number(document.body.dataset.version || 0) > old, before, { timeout: lib.WAIT_MS });
  await flow.record('lines_restored', { cross: await lineCross(page, obj) });
  await page.keyboard.press('Escape');
  await page.evaluate(() => window.PlantimgApp.getViewer().fit({ animate: false }));

  // 5) 키보드로 정의 옮기기(화살표·Home·End). SG 에서 Home → Feret(충실도 다시 보임), End → SG, ← → 사각형, → → SG
  await page.focus(seg('definition-control', 'SG'));
  await page.keyboard.press('Home');
  await flow.record('key_home');
  await page.keyboard.press('End');
  await flow.record('key_end');
  await page.keyboard.press('ArrowLeft');
  await flow.record('key_left');
  await page.keyboard.press('ArrowRight');
  await flow.record('key_right');

  // 6) SG 표의 정렬: 길이 머리글을 두 번(오름차순, 내림차순), 면적 머리글을 한 번
  await page.click('[id="object-table-head"] .th-button[data-sort="role:length"]');
  await flow.record('sort_length_asc');
  await page.click('[id="object-table-head"] .th-button[data-sort="role:length"]');
  await flow.record('sort_length_desc');
  await page.click('[id="object-table-head"] .th-button[data-sort="SG_AS"]');
  await flow.record('sort_area_asc');

  // 7) 고른 물체: 표에서 행 하나를 누르면 고른 물체 칸에 'SG' 소제목과 여섯 값
  await page.click(sel('object-row-' + obj.label));
  await flow.record('selected');

  // 8) 까락·지경 제거 세기 4(0.5초 뒤 다시 분석). SG 길이가 줄고 지운 픽셀 수가 보입니다
  before = await version(page);
  await typeThin(page, '4');
  await waitAnalyzedAfter(page, watch, before);
  await flow.record('thin4', null, { api: true });

  // 9) 모양 정사각형(바로 다시 분석)
  before = await version(page);
  await page.click(seg('thin-kernel-control', 'rect'));
  await waitAnalyzedAfter(page, watch, before);
  await flow.record('thin4_rect', null, { api: true, audit: true });

  // 10) 잘못된 세기: 칸 아래 오류 글, 다시 분석하지 않음(요청도 보내지 않음). 칸을 떠나면 보인 값으로 되돌림
  for (const [name, text] of [['bad_16', '16'], ['bad_abc', 'abc'], ['bad_half', '4.5']]) {
    before = await version(page);
    await typeThin(page, text);
    await page.waitForTimeout(900);
    await flow.record(name, { versionBefore: before, versionAfter: await version(page) });
  }
  await page.keyboard.press('Tab');
  await flow.record('bad_left');

  // 11) [기본값 쓰기]: 세기 0, 원형으로 다시 분석
  before = await version(page);
  await page.click(sel('settings-reset-button'));
  await waitAnalyzedAfter(page, watch, before);
  await flow.record('reset', null, { api: true });

  // 12) SG 를 보며 내보내기, 그다음 Feret 으로 내보내기(같은 분석)
  await page.click(seg('definition-control', 'SG'));
  await lib.settle(page, watch);
  await exportNow(page, watch, '');
  await flow.record('export_sg', { state: await apiState(page) }, { audit: true });
  const firstName = await page.evaluate(() => document.getElementById('export-folder-name').textContent);
  await page.click(seg('definition-control', 'Feret'));
  await lib.settle(page, watch);
  await exportNow(page, watch, firstName);
  await flow.record('export_feret', { state: await apiState(page) });

  // 12b) 세기를 고치자마자 SG 를 보며 Ctrl+S: 다시 분석한 뒤 이어서 내보냅니다. 기다리는 동안 [Feret] 을 눌러도
  //      누를 때 보던 정의(SG)로 내보냅니다(SG 화면 단계 C 결정 C-6). 그다음 [기본값 쓰기]로 세기를 0 으로 되돌립니다
  const secondName = await page.evaluate(() => document.getElementById('export-folder-name').textContent);
  await page.click(seg('definition-control', 'SG'));
  await lib.settle(page, watch);
  before = await version(page);
  await typeThin(page, '2');
  await page.keyboard.press('Control+s');
  await page.click(seg('definition-control', 'Feret'));
  await page.waitForFunction((old) => {
    const box = document.getElementById('toast-box');
    const name = document.getElementById('export-folder-name').textContent;
    return !box.hidden && box.textContent.indexOf('내보냈습니다.') >= 0 && name && name !== old;
  }, secondName, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await flow.record('export_deferred', { state: await apiState(page), versionBefore: before,
                                         versionAfter: await version(page) });
  before = await version(page);
  await page.click(sel('settings-reset-button'));
  await waitAnalyzedAfter(page, watch, before);

  // 13) 축척 없는 사진: SG 표는 px 단위
  await lib.pastePath(page, 'path-input', scenes.sg_noscale);
  await lib.waitStatus(page, 'ready');
  before = await version(page);
  await page.click(sel('analyze-button'));
  await waitAnalyzedAfter(page, watch, before);
  await page.click(seg('definition-control', 'SG'));
  await flow.record('noscale_sg', null, { api: true });

  // 14) 낮은 창(1100×720): 쪽이 창보다 넘치지 않습니다. 축척 없는 사진은 축척 칸(dpi 입력 등)이 길어 까락·지경 제거 칸이
  //     창 아래에 놓입니다. 그 칸의 화면 읽기용 글(absolute)이 인스펙터 밖에 붙어 쪽을 76 px 늘리던 것을 SG 화면 단계 C 에서
  //     고쳤습니다(app.css .thin-box). 재고 나면 창을 되돌립니다.
  await page.setViewportSize({ width: 1100, height: 720 });
  await lib.settle(page, watch);
  await flow.record('small_window', { page: await page.evaluate(() => [document.scrollingElement.scrollWidth,
    document.scrollingElement.scrollHeight, window.innerWidth, window.innerHeight]),
  thinBottom: await page.evaluate(() => Math.round(document.getElementById('thin-box').getBoundingClientRect().bottom)) });
  await page.setViewportSize({ width: 1440, height: 900 });
  await lib.settle(page, watch);
}

/** 둘째 창(기기 픽셀 2배): 같은 서버의 지금 사진(축척 없음)을 되살린 화면에서 SG 를 고르고 선의 픽셀을 읽습니다. */
async function flowDpr2(browser, config, report) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  const page = await context.newPage();
  const watch = new lib.Watch(page, config.url);
  try {
    await lib.openPage(page, config.url);
    await lib.waitStatus(page, 'analyzed');
    await lib.waitTiles(page);
    const flow = new Flow(page, watch, report, config.shots);
    const result = await apiResult(page);
    const obj = straightObject(result);
    await page.click(seg('definition-control', 'SG'));
    await lib.showObject(page, obj.label, 2);
    await flow.record('dpr2_lines', { cross: await lineCross(page, obj), object: obj });
    await page.click(seg('definition-control', 'Feret'));
    await flow.record('dpr2_feret', { cross: await lineCross(page, obj) });
  } finally {
    report.watch.dpr2 = watch.summary();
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
  let current = 'sg';
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1,
                                               colorScheme: 'light' });
    const page = await context.newPage();
    const watch = new lib.Watch(page, config.url);
    try {
      await lib.openPage(page, config.url);
      await flowSg(page, watch, report, config);
    } finally {
      report.watch.sg = watch.summary();
      await context.close();
    }
    current = 'dpr2';
    await flowDpr2(browser, config, report);
    report.done.push('sg');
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
