/* 사각형 고르기(Phase 10 P10-5)의 화면 흐름을 돌리고, 본 것을 JSON 으로 적습니다.

   tests/integration/test_app_box_select_e2e.py 가 부릅니다. 이 파일은 화면을 움직이고 본 것을 적기만 합니다.
   맞는지 틀린지(사각형 안의 물체가 무엇인지 등)는 파이썬 시험이 결과의 경계 상자로 따로 셈해 판단합니다.
   꼴은 tools/phase6_refix_e2e.js 와 같습니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase10_box_e2e.js --config <설정.json> --report <보고.json>
   설정(JSON)
     url      서버 주소(python -m plantimg.app --no-browser --port 0 --results … --my-recipes … --regions …)
     folder   합성 사진 폴더(사진 둘), first·second 사진 이름
     zoom     확대 배율(맞춤에서 가운데를 두고 확대한 뒤 오른쪽 화살표로 한 번 옮김)
     points   누를 자리(사진 좌표): {x(미리 뺄 물체), a(처음 고를 물체), e(Shift+누르기)}
     rects    사각형(사진 좌표, [[x, y], [x, y]] 누른 자리 → 뗀 자리): {r1(Shift+끌기), r2(단추 켜고 끌기),
              r3(터치로 끌기), empty(물체 없는 곳), esc(끄는 중에 Esc), pan(끈 뒤 그냥 끌기)}
     edge     r1 을 끄는 동안 읽을 사각형 테두리 자리 [x, y], inside 사각형 안 빈 바탕 자리 [x, y],
     escEdge  esc 사각형을 끄는 동안 읽을 테두리 자리 [x, y]
   하는 일(밝은 화면, 1440 × 900, 기기 픽셀 1배): 사진을 열어 분석 → 확대·이동 → 물체 하나 빼기 → 누르기 →
     Shift+끌기 → Shift+누르기 → 빈 사각형 → 단추 켜기 → 그냥 끌기 → 터치로 끌기 → 끄는 중 Esc → Esc 로 끄기 →
     그냥 끌기(이동) → Delete → Ctrl+Z → 켠 채 다시 분석 → 켠 채 사진 바꾸기 → 1100 px 도구 줄
   보고(JSON)
     steps {걸음 이름: 그때 읽은 것}, tokens(사진 위 색 토큰), error(멈춘 곳과 까닭, 없으면 null), watch(콘솔 오류 등) */
'use strict';

const fs = require('fs');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const sel = lib.sel;

function readConfig() {
  if (!args.config || !args.report) {
    process.stderr.write('쓰는 법: node tools/phase10_box_e2e.js --config <설정.json> --report <보고.json>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

/** 화면 상태: 앱의 고름·사각형 고르기, 사진 보기의 방식·자리, 단추, 표의 고른 줄, '고른 물체' 칸, 알림 글 */
async function state(page) {
  return page.evaluate(() => {
    const st = window.PlantimgApp.getState();
    const viewer = window.PlantimgApp.getViewer();
    const vs = viewer ? viewer.getState() : null;
    const byId = (id) => document.getElementById(id);
    const button = byId('box-select-button');
    const toast = byId('toast-box');
    const text = button.querySelector('.box-select-text');
    return {
      selection: st.selection,
      boxSelect: st.boxSelect,
      version: st.version,
      status: st.status,
      currentId: st.currentId,
      rows: st.rows,
      mode: vs ? vs.mode : null,
      viewerSelection: vs ? vs.selection.slice().sort((p, q) => p - q) : null,
      view: vs ? { zoom: vs.zoom, x: vs.x, y: vs.y, width: vs.width, height: vs.height } : null,
      pressed: button.getAttribute('aria-pressed'),
      disabled: button.disabled,
      buttonName: button.getAttribute('aria-label'),
      buttonTitle: button.title,
      buttonWidth: button.getBoundingClientRect().width,
      textShown: Boolean(text) && text.getClientRects().length > 0,
      ariaSelected: Array.from(document.querySelectorAll('#object-table-body tr[aria-selected="true"]'))
        .map((tr) => Number(tr.dataset.label)).sort((p, q) => p - q),
      selectedText: byId('selected-section').hidden ? null : byId('selected-box').textContent,
      tableCount: byId('table-count').textContent,
      live: byId('live-status').textContent,
      toast: toast.hidden ? '' : toast.textContent,
      excludeEnabled: !byId('exclude-button').disabled,
      includeEnabled: !byId('include-button').disabled,
      focus: document.activeElement ? document.activeElement.id || document.activeElement.tagName : null,
    };
  });
}

/** 서버의 지금 결과(물체 번호·경계 상자·번호 자리·내가 뺐는지, 프로그램이 뺀 물체) */
async function result(page) {
  return page.evaluate(async () => {
    const id = window.PlantimgApp.getState().currentId;
    const response = await fetch('/api/images/' + encodeURIComponent(id) + '/result', { cache: 'no-store' });
    const body = await response.json();
    return {
      version: body.version,
      rows: body.rows.map((r) => ({ label: r.label, bbox: r.bbox, anchor: r.anchor, user_excluded: r.user_excluded })),
      auto: (body.auto_excluded || []).map((r) => ({ bbox: r.bbox, reason: r.reason })),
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

/** 사진 좌표 (x, y) 를 지나는 세로 한 줄의 겹침 캔버스 픽셀(기기 px, 위아래 half 개씩) */
async function overlayStrip(page, x, y, half) {
  await lib.waitViewerIdle(page);
  return page.evaluate(([ix, iy, n]) => {
    const viewer = window.PlantimgApp.getViewer();
    const dpr = viewer.getState().devicePixelRatio;
    const p = viewer.imageToScreen(ix, iy);
    const canvas = document.getElementById('photo-view').querySelector('canvas[data-layer="overlay"]');
    const copy = document.createElement('canvas');
    copy.width = 1;
    copy.height = 2 * n;
    const ctx = copy.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(canvas, Math.floor(p[0] * dpr), Math.floor(p[1] * dpr) - n, 1, 2 * n, 0, 0, 1, 2 * n);
    const data = ctx.getImageData(0, 0, 1, 2 * n).data;
    const out = [];
    for (let i = 0; i < data.length; i += 4) {
      out.push([data[i], data[i + 1], data[i + 2], data[i + 3]]);
    }
    return out;
  }, [x, y, half]);
}

async function frames(page) {
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
}

/** 사진 좌표 from → to 로 마우스를 끕니다(누름 → 중간 → 끝 → 뗌). during 이 있으면 떼기 전에 부르고 그 값을 돌려줍니다. */
async function mouseDrag(page, from, to, options) {
  const opt = options || {};
  await lib.waitViewerIdle(page);
  const a = await screenPoint(page, from[0], from[1]);
  const b = await screenPoint(page, to[0], to[1]);
  if (opt.shift) {
    await page.keyboard.down('Shift');
  }
  await page.mouse.move(a.x, a.y);
  await page.mouse.down();
  await page.mouse.move((a.x + b.x) / 2, (a.y + b.y) / 2, { steps: 4 });
  await page.mouse.move(b.x, b.y, { steps: 4 });
  await frames(page);
  const during = opt.during ? await opt.during() : null;
  await page.mouse.up();
  if (opt.shift) {
    await page.keyboard.up('Shift');
  }
  return { during: during, from: a, to: b };
}

async function main() {
  const config = readConfig();
  const report = { steps: {}, error: null, watch: {}, tokens: null };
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
      await flow(page, watch, report, config);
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
  return id;
}

async function waitVersion(page, watch, before) {
  await page.waitForFunction((old) => window.PlantimgApp.getState().version > old, before, { timeout: 60000 });
  await lib.settle(page, watch);
}

async function flow(page, watch, report, config) {
  const steps = report.steps;
  const pts = config.points;
  const rects = config.rects;
  report.tokens = await page.evaluate(() => {
    const css = getComputedStyle(document.documentElement);
    return { selected: css.getPropertyValue('--photo-selected').trim(),
             outer: css.getPropertyValue('--photo-selected-outer').trim() };
  });
  // 사진 보기 칸의 누르기 종류(마우스·터치)를 적어 둡니다(터치로 끌었는지 확인용)
  await page.evaluate(() => {
    window.__pointerTypes = [];
    document.getElementById('photo-view').addEventListener('pointerdown', (e) => {
      window.__pointerTypes.push(e.pointerType);
    }, true);
  });

  // 1) 폴더를 열고 첫 사진: 분석 전에는 단추를 누를 수 없습니다
  await lib.pastePath(page, 'empty-path-input', config.folder);
  await page.waitForFunction(() => document.querySelectorAll('#file-list .file-item').length >= 2, null,
    { timeout: 60000 });
  await clickFile(page, watch, config.first);
  await lib.waitTiles(page);
  steps.opened = await state(page);

  // 2) 분석
  let before = steps.opened.version;
  await page.click(sel('analyze-button'));
  await page.waitForFunction(() => document.body.dataset.status === 'analyzed', null, { timeout: 120000 });
  await lib.settle(page, watch);
  await lib.waitTiles(page);
  steps.analyzed = Object.assign(await state(page), { result: await result(page) });

  // 3) 확대하고 가운데에 둔 뒤 오른쪽 화살표로 한 번 옮깁니다(확대·이동한 자리에서 좌표를 봄)
  await page.evaluate((z) => {
    window.PlantimgApp.getViewer().zoomTo(z, { animate: false });     // 맞춤 화면의 가운데를 두고 확대
  }, config.zoom);
  await page.focus(sel('photo-view'));
  await page.keyboard.press('ArrowRight');
  await lib.waitViewerIdle(page);
  steps.zoomed = await state(page);

  // 4) 물체 X 를 눌러 고르고 Delete 로 뺍니다(내가 뺀 물체가 사각형 안에 들 때를 보려고)
  let at = await screenPoint(page, pts.x[0], pts.x[1]);
  await page.mouse.click(at.x, at.y);
  await lib.settle(page, watch);
  before = (await state(page)).version;
  await page.keyboard.press('Delete');
  await waitVersion(page, watch, before);
  steps.excludedX = Object.assign(await state(page), { result: await result(page) });

  // 5) 물체 A 를 그냥 누름: 고른 것이 A 하나
  at = await screenPoint(page, pts.a[0], pts.a[1]);
  await page.mouse.click(at.x, at.y);
  await lib.settle(page, watch);
  steps.clickA = await state(page);

  // 6) Shift+끌기 r1(오른쪽 아래 → 왼쪽 위): 끄는 동안 사각형 테두리와 안쪽 바탕의 픽셀을 읽습니다
  const viewBefore = (await state(page)).view;
  const r1 = await mouseDrag(page, rects.r1[0], rects.r1[1], {
    shift: true,
    during: async () => ({
      edge: await overlayStrip(page, config.edge[0], config.edge[1], 6),
      inside: await overlayStrip(page, config.inside[0], config.inside[1], 1),
      mode: (await state(page)).mode,
    }),
  });
  await lib.settle(page, watch);
  steps.shiftDrag = Object.assign(await state(page), {
    during: r1.during, viewBefore: viewBefore,
    edgeAfter: await overlayStrip(page, config.edge[0], config.edge[1], 6),
  });

  // 7) Shift+누르기(누르기 문턱 안에서 2 px 움직임): 지금처럼 더하기이고 사진은 움직이지 않습니다
  at = await screenPoint(page, pts.e[0], pts.e[1]);
  await page.keyboard.down('Shift');
  await page.mouse.move(at.x, at.y);
  await page.mouse.down();
  await page.mouse.move(at.x + 2, at.y + 1, { steps: 2 });
  await page.mouse.up();
  await page.keyboard.up('Shift');
  await lib.settle(page, watch);
  steps.shiftClick = Object.assign(await state(page), { viewBefore: steps.shiftDrag.view });

  // 8) 물체가 다 들지 않는 사각형: 고른 것은 그대로이고 잠깐 알림이 뜹니다
  await mouseDrag(page, rects.empty[0], rects.empty[1], { shift: true });
  await lib.settle(page, watch);
  steps.emptyBox = await state(page);

  // 9) [사각형 고르기] 켜기
  await page.click(sel('box-select-button'));
  await lib.settle(page, watch);
  steps.boxOn = await state(page);

  // 10) 켠 채 그냥 끌기 r2
  await mouseDrag(page, rects.r2[0], rects.r2[1], {});
  await lib.settle(page, watch);
  steps.plainDragOn = Object.assign(await state(page), { viewBefore: steps.boxOn.view });

  // 11) 켠 채 터치로 끌기 r3(CDP 의 터치 사건. 누르기 종류가 touch 인지 함께 적음)
  const cdp = await page.context().newCDPSession(page);
  const t0 = await screenPoint(page, rects.r3[0][0], rects.r3[0][1]);
  const t1 = await screenPoint(page, rects.r3[1][0], rects.r3[1][1]);
  const typesBefore = await page.evaluate(() => window.__pointerTypes.length);
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: t0.x, y: t0.y, id: 1 }] });
  for (let i = 1; i <= 8; i += 1) {
    const f = i / 8;
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove',
      touchPoints: [{ x: t0.x + (t1.x - t0.x) * f, y: t0.y + (t1.y - t0.y) * f, id: 1 }] });
  }
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  await lib.settle(page, watch);
  steps.touchDrag = Object.assign(await state(page), {
    pointerTypes: await page.evaluate((n) => window.__pointerTypes.slice(n), typesBefore),
  });

  // 12) 켠 채 끄는 중에 Esc: 그 사각형만 버리고(고르지 않음) 고르기는 켜진 채입니다
  await page.focus(sel('photo-view'));
  const e0 = await screenPoint(page, rects.esc[0][0], rects.esc[0][1]);
  const e1 = await screenPoint(page, rects.esc[1][0], rects.esc[1][1]);
  await page.mouse.move(e0.x, e0.y);
  await page.mouse.down();
  await page.mouse.move(e1.x, e1.y, { steps: 6 });
  await frames(page);
  const drawn = await overlayStrip(page, config.escEdge[0], config.escEdge[1], 6);
  const focusBeforeEsc = await page.evaluate(() => document.activeElement && document.activeElement.id);
  await page.keyboard.press('Escape');
  await frames(page);
  const afterEsc = await state(page);
  await page.mouse.up();
  await lib.settle(page, watch);
  steps.escDuringDrag = Object.assign(await state(page), {
    focusBeforeEsc: focusBeforeEsc, modeAfterEsc: afterEsc.mode, boxSelectAfterEsc: afterEsc.boxSelect,
    selectionAfterEsc: afterEsc.selection, drawnEdge: drawn,
    edgeAfter: await overlayStrip(page, config.escEdge[0], config.escEdge[1], 6),
  });

  // 13) Esc 로 끄기
  await page.keyboard.press('Escape');
  await lib.settle(page, watch);
  steps.escOff = await state(page);

  // 14) 끈 뒤 그냥 끌기: 사진이 옮겨지고 고른 것은 그대로
  await mouseDrag(page, rects.pan[0], rects.pan[1], {});
  await lib.settle(page, watch);
  await lib.waitViewerIdle(page);
  steps.panAfterOff = Object.assign(await state(page), { viewBefore: steps.escOff.view });

  // 15) Delete: 고른 물체 가운데 빼지 않은 것을 뺍니다
  await page.focus(sel('photo-view'));
  before = steps.panAfterOff.version;
  await page.keyboard.press('Delete');
  await waitVersion(page, watch, before);
  steps.deleted = Object.assign(await state(page), { result: await result(page) });

  // 16) Ctrl+Z: 방금 뺀 것만 되살아납니다(먼저 뺀 X 는 그대로)
  before = steps.deleted.version;
  await page.keyboard.press('Control+z');
  await waitVersion(page, watch, before);
  steps.undone = Object.assign(await state(page), { result: await result(page) });

  // 17) 켠 채 다시 분석: 분석을 시작하면 꺼집니다
  await page.click(sel('box-select-button'));
  await lib.settle(page, watch);
  const onBeforeAnalyze = await state(page);
  await page.click(sel('analyze-button'));
  await page.waitForFunction(() => document.body.dataset.analyzing === 'true'
    || window.PlantimgApp.getState().version > 0 && !window.PlantimgApp.getState().boxSelect, null, { timeout: 60000 });
  const analyzing = await state(page);
  await page.waitForFunction(() => document.body.dataset.status === 'analyzed'
    && document.body.dataset.analyzing !== 'true', null, { timeout: 120000 });
  await lib.settle(page, watch);
  steps.reanalyzed = Object.assign(await state(page), { onBefore: onBeforeAnalyze, analyzing: analyzing });

  // 18) 켠 채 사진 바꾸기: 꺼지고, 분석하지 않은 사진에서는 단추를 누를 수 없습니다. 돌아오면 누를 수 있고 꺼져 있음
  await page.click(sel('box-select-button'));
  await lib.settle(page, watch);
  const onBeforeSwitch = await state(page);
  await clickFile(page, watch, config.second);
  steps.switched = Object.assign(await state(page), { onBefore: onBeforeSwitch });
  await clickFile(page, watch, config.first);
  await lib.waitTiles(page);
  steps.switchedBack = await state(page);

  // 19) 1100 px 창: 아이콘만 남고 도구 줄은 한 줄
  await page.setViewportSize({ width: 1100, height: 800 });
  await page.waitForTimeout(200);
  await lib.settle(page, watch);
  steps.narrow = Object.assign(await state(page), {
    toolRows: await page.evaluate(() => {
      const tools = document.getElementById('view-tools');
      return new Set(Array.from(tools.querySelectorAll('button')).filter((b) => !b.hidden && b.getClientRects().length)
        .map((b) => Math.round(b.getBoundingClientRect().top))).size;
    }),
  });
}

main();
