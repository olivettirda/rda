/* 표시로 고르기(Phase 10 P10-4)와 사진 위 표시 글자('△'·'싸', P10-3)의 화면 흐름을 돌리고, 본 것을 JSON 으로 적습니다.

   tests/integration/test_app_mark_pick_e2e.py 가 부릅니다. 이 파일은 화면을 움직이고 본 것을 적기만 합니다.
   맞는지 틀린지(어느 물체가 표시를 가졌는지, 알약 폭이 얼마여야 하는지)는 파이썬 시험이 서버 결과로 따로 판단합니다.
   꼴은 tools/phase10_box_e2e.js 와 같습니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase10_mark_e2e.js --config <설정.json> --report <보고.json>
   설정(JSON)
     url      서버 주소(python -m plantimg.app --no-browser --port 0 --results … --my-recipes … --regions …)
     folder   합성 사진 폴더, first(표시가 붙는 사진, 물체 10개 이상)·second(물체 9개, 표시를 세지 않음) 사진 이름
     zoom     알약을 읽을 때의 확대 배율
     shots    그림(PNG)을 남길 폴더(없으면 남기지 않음)
   알약을 읽을 물체는 분석 결과에서 이 파일이 고릅니다: 번호 옆 글자가 '△'·'싸' 인 물체 모두와 글자가 없는 물체 둘.
   하는 일(밝은 화면, 1440 × 900, 기기 픽셀 1배): 사진을 열어 분석 → 알약 읽기(윤곽을 끄고 물체마다 확대, 그다음 맞춤 배율) →
     [△ 모양 다름] → [빼기] → Ctrl+Z → Ctrl+Y → 새로 고침 → 표에서 골라 [되살리기] → 키보드(Tab·Enter)로 [싸 싸라기 의심]과 [빼기] → Ctrl+Z → 하나만 빼기 → Ctrl+Z →
     내보내는 동안의 잠금 → 1520·1519·1240·1100·1440 px 창 → 물체 9개 사진 → 잎 레시피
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
    process.stderr.write('쓰는 법: node tools/phase10_mark_e2e.js --config <설정.json> --report <보고.json>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

/** 화면 상태: 앱의 고름, 단추 둘(보이는지·잠금·글·이름·설명·폭), 표의 고른 줄과 '주의' 칸, 개수 글, 알림 글, 초점 */
async function state(page) {
  return page.evaluate(() => {
    const st = window.PlantimgApp.getState();
    const byId = (id) => document.getElementById(id);
    const shown = (node) => Boolean(node) && !node.hidden && node.getClientRects().length > 0;
    const pick = (id) => {
      const b = byId(id);
      const part = (cls) => {
        const n = b.querySelector('.' + cls);
        return n ? { text: n.textContent, shown: n.getClientRects().length > 0,
                     hidden: n.getAttribute('aria-hidden') } : null;
      };
      const r = b.getBoundingClientRect();
      return {
        shown: shown(b), disabled: b.disabled, text: b.innerText.replace(/\s+/g, ' ').trim(),
        name: b.getAttribute('aria-label'), title: b.title, flag: b.dataset.flag,
        glyph: part('mark-pick-glyph'), label: part('mark-pick-name'), count: part('mark-pick-count'),
        rect: [r.left, r.top, r.width, r.height], scroll: [b.scrollWidth, b.clientWidth],
        primary: b.classList.contains('is-primary'), background: getComputedStyle(b).backgroundColor,
      };
    };
    const rows = Array.from(document.querySelectorAll('#object-table-body tr'));
    const group = byId('mark-pick');
    return {
      selection: st.selection,
      version: st.version,
      status: st.status,
      currentId: st.currentId,
      rows: st.rows,
      busy: st.busy,
      photoRecipe: st.photoRecipe,
      group: { shown: shown(group), role: group.getAttribute('role'), name: group.getAttribute('aria-label') },
      odd: pick('pick-odd-button'),
      short: pick('pick-short-button'),
      ariaSelected: rows.filter((tr) => tr.getAttribute('aria-selected') === 'true')
        .map((tr) => Number(tr.dataset.label)).sort((p, q) => p - q),
      excludedRows: rows.filter((tr) => tr.classList.contains('is-excluded')).map((tr) => Number(tr.dataset.label))
        .sort((p, q) => p - q),
      notes: rows.map((tr) => [Number(tr.dataset.label), tr.querySelector('.col-note').textContent]),
      tableCount: byId('table-count').textContent,
      live: byId('live-status').textContent,
      excludeEnabled: !byId('exclude-button').disabled,
      includeEnabled: !byId('include-button').disabled,
      focus: document.activeElement ? document.activeElement.id || document.activeElement.tagName : null,
      notices: Array.from(document.querySelectorAll('#notice-list .notice')).filter(shown)
        .map((n) => ({ code: n.dataset.code || '', kind: n.dataset.kind || '',
                       text: n.innerText.replace(/\s+/g, ' ').trim() })),
      // 뺄 물체 후보 알림 둘('주의·알림' 칸): 라벨, 보이는 글, 권고, '자세히' 안의 글(재수정 2차 R-01)
      markNotices: Object.fromEntries(['odd_shape_objects', 'short_pieces'].map((code) => {
        const n = document.querySelector('#notice-list .notice[data-code="' + code + '"]');
        const part = (selector) => {
          const x = n.querySelector(selector);
          return x ? x.textContent : null;
        };
        return [code, n ? { kind: n.dataset.kind, text: part('.notice-text'), advice: part('.notice-advice'),
                            more: part('details .note') } : null];
      })),
      tools: (() => {
        const tools = document.querySelector('#table-pane .table-tools');
        // 줄 수: 보이는 단추·개수 글의 세로 가운데가 몇 갈래인지(높이가 다른 글과 단추가 한 줄이면 가운데가 같음)
        const rowsNow = () => new Set(Array.from(tools.querySelectorAll('button, .table-count'))
          .filter((b) => !b.hidden && b.getClientRects().length && b.closest('[hidden]') === null)
          .map((b) => { const r = b.getBoundingClientRect(); return Math.round(r.top + r.height / 2); })).size;
        const box = tools.getBoundingClientRect();
        const out = { rows: rowsNow(), height: box.height, width: box.width,
                      scroll: [tools.scrollWidth, tools.clientWidth] };
        // 단추 묶음이 없을 때(예전 화면)의 줄 수와 높이: 잠깐 숨겨 재고 되돌립니다(그리기 전이라 화면에는 보이지 않음).
        // 묶음이 보일 때만 붙는 줄이기 규칙(.has-mark-pick, 재수정 V2-V2-01)도 함께 떼어 예전 화면과 같게 합니다.
        if (!group.hidden) {
          const had = tools.classList.contains('has-mark-pick');
          group.hidden = true;
          tools.classList.remove('has-mark-pick');
          out.rowsWithout = rowsNow();
          out.heightWithout = tools.getBoundingClientRect().height;
          group.hidden = false;
          if (had) {
            tools.classList.add('has-mark-pick');
          }
        }
        // 정의 머리글: 보이는 글과 화면 읽기 이름(재수정 V2-V2-01: 묶음이 보이는 좁은 창에서는 '정의'만 보임)
        // 보이는 글: 화면에서 1 px 이하로 접힌 글(.visually-hidden 꼴)은 뺍니다(innerText 는 접힌 글도 셈)
        const head = document.getElementById('definition-head');
        const seenText = Array.from(head.childNodes).map((n) => {
          if (n.nodeType === Node.TEXT_NODE) {
            return n.textContent;
          }
          const r = n.getBoundingClientRect();
          return r.width > 1 && r.height > 1 ? n.textContent : '';
        }).join('');
        out.head = { text: seenText.replace(/\s+/g, ' ').trim(), full: head.textContent.replace(/\s+/g, ' ').trim(),
                     scroll: [head.scrollWidth, head.clientWidth] };
        return out;
      })(),
    };
  });
}

/** 서버의 지금 결과(물체 번호·표시·글자·경계 상자·번호 자리·내가 뺐는지) */
async function result(page) {
  return page.evaluate(async () => {
    const id = window.PlantimgApp.getState().currentId;
    const response = await fetch('/api/images/' + encodeURIComponent(id) + '/result', { cache: 'no-store' });
    const body = await response.json();
    return {
      version: body.version,
      sg_measured: body.sg_measured,
      recipe: body.settings ? body.settings.recipe : null,
      rows: body.rows.map((r) => ({ label: r.label, flags: r.flags, mark: r.mark, bbox: r.bbox, anchor: r.anchor,
                                    user_excluded: r.user_excluded })),
      warnings: (body.warnings || []).map((w) => ({ code: w.code, level: w.level, banner: w.banner,
                                                     message: w.message })),
    };
  });
}

/** 물체 번호 알약을 읽습니다. 윤곽을 끄고(고른 물체·마우스를 올린 물체가 없게) 확대해 그 물체를 가운데 두면 겹침
    캔버스에는 알약만 남습니다. 번호 자리 둘레(±60 × ±14 px)에서 불투명한 픽셀이 든 칸을 재고, 알약 오른쪽 끝에서
    글자 폭만큼(뒤 글자 자리)에 흰 글자 픽셀이 있는지 셉니다. 기대 폭은 같은 글꼴로 잰 글자 폭으로 이 함수가 따로
    셉니다(viewer.js 의 알약 식: 글자 폭 합 + 사이 2 px + 좌우 5 px, 올림). */
async function readPill(page, label, glyph, zoom) {
  await lib.showObject(page, label, zoom);
  return measurePill(page, label, glyph);
}

/** 지금 배율 그대로 번호 자리의 알약을 읽습니다(윤곽을 끈 상태에서. 알약이 없으면 measuredWidth 0). box 는 경계 상자의
    화면 너비·높이(CSS px)입니다. */
async function measurePill(page, label, glyph) {
  await lib.waitViewerIdle(page);
  return page.evaluate(([want, mark]) => {
    const app = window.PlantimgApp;
    const viewer = app.getViewer();
    const view = document.getElementById('photo-view');
    const canvas = view.querySelector('canvas[data-layer="overlay"]');
    return fetch('/api/images/' + encodeURIComponent(app.getState().currentId) + '/result', { cache: 'no-store' })
      .then((r) => r.json()).then((body) => {
        const row = body.rows.find((r) => r.label === want);
        const at = viewer.imageToScreen(row.anchor[0], row.anchor[1]);
        const cx = Math.round(at[0]);
        const cy = Math.round(at[1]);
        const W = 120;
        const H = 28;
        const x0 = cx - W / 2;
        const y0 = cy - H / 2;
        const copy = document.createElement('canvas');
        copy.width = W;
        copy.height = H;
        const ctx = copy.getContext('2d', { willReadFrequently: true });
        ctx.drawImage(canvas, x0, y0, W, H, 0, 0, W, H);
        const data = ctx.getImageData(0, 0, W, H).data;
        const alpha = (x, y) => data[4 * (y * W + x) + 3];
        let left = null;
        let right = null;
        let top = null;
        let bottom = null;
        for (let y = 0; y < H; y += 1) {
          for (let x = 0; x < W; x += 1) {
            if (alpha(x, y) > 100) {
              left = left === null ? x : Math.min(left, x);
              right = right === null ? x : Math.max(right, x);
              top = top === null ? y : Math.min(top, y);
              bottom = bottom === null ? y : Math.max(bottom, y);
            }
          }
        }
        const font = '600 11px ' + getComputedStyle(view).fontFamily;
        const m = document.createElement('canvas').getContext('2d');
        m.font = font;
        const num = m.measureText(String(want)).width;
        const tail = mark ? m.measureText(mark).width : 0;
        const expected = Math.ceil(num + (mark ? 2 + tail : 0) + 10);
        // 뒤 글자 자리: 알약 오른쪽 안쪽 여백(5 px)을 뺀 끝에서 글자 폭만큼. 흰 글자 픽셀(불투명, 밝음)을 셉니다.
        let bright = 0;
        let numberBright = 0;
        if (left !== null) {
          const glyphFrom = right - 5 - Math.ceil(tail || m.measureText('0').width);
          for (let y = top; y <= bottom; y += 1) {
            for (let x = left; x <= right; x += 1) {
              const i = 4 * (y * W + x);
              if (data[i + 3] > 200 && data[i] > 180 && data[i + 1] > 180 && data[i + 2] > 180) {
                if (x >= glyphFrom && x <= right - 4) {
                  bright += 1;
                } else if (x < glyphFrom - 1) {
                  numberBright += 1;
                }
              }
            }
          }
        }
        const z = viewer.getZoom();
        return { label: want, mark: row.mark, font: font, measuredWidth: left === null ? 0 : right - left + 1,
                 box: [row.bbox[2] * z, row.bbox[3] * z], bareWidth: Math.ceil(num + 10),
                 measuredHeight: top === null ? 0 : bottom - top + 1, expectedWidth: expected,
                 numberWidth: num, glyphWidth: tail, glyphBright: bright, numberBright: numberBright,
                 zoom: viewer.getZoom(), fonts: document.fonts.check(font, String(want) + (mark || '')) };
      });
  }, [label, glyph]);
}

async function shot(page, config, name, clip) {
  if (!config.shots) {
    return null;
  }
  fs.mkdirSync(config.shots, { recursive: true });
  const file = path.join(config.shots, name);
  await page.screenshot(Object.assign({ path: file }, clip ? { clip: clip } : { fullPage: false }));
  return file;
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

async function analyze(page, watch) {
  await page.click(sel('analyze-button'));
  await page.waitForFunction(() => document.body.dataset.status === 'analyzed'
    && document.body.dataset.analyzing !== 'true', null, { timeout: 120000 });
  await lib.settle(page, watch);
  await lib.waitTiles(page);
}

/** 마우스를 사진 칸 밖(왼쪽 사진 목록 제목)으로 옮겨 사진 위 '마우스를 올린 물체'가 없게 합니다. */
async function mouseAway(page) {
  const box = await page.locator(sel('file-list-head')).boundingBox();
  await page.mouse.move(box.x + 4, box.y + 4);
}

async function flow(page, watch, report, config) {
  const steps = report.steps;

  // 1) 폴더를 열고 첫 사진: 분석 전에는 단추 묶음이 없습니다
  await lib.pastePath(page, 'empty-path-input', config.folder);
  await page.waitForFunction(() => document.querySelectorAll('#file-list .file-item').length >= 2, null,
    { timeout: 60000 });
  await clickFile(page, watch, config.first);
  await lib.waitTiles(page);
  steps.opened = await state(page);

  // 2) 분석: 단추 둘의 글·개수, 표의 '주의' 칸, 알림
  await analyze(page, watch);
  await mouseAway(page);
  steps.analyzed = Object.assign(await state(page), { result: await result(page) });
  report.shots.push(await shot(page, config, 's2_01_분석_1440.png'));

  // 3) 알약: 윤곽을 끄고 물체마다 확대해 읽습니다. 그다음 윤곽을 켜고 표시가 붙은 물체 둘레를 그림으로 남깁니다
  await page.click(sel('show-outlines-button'));
  await lib.settle(page, watch);
  const marks = {};
  for (const row of steps.analyzed.result.rows) {
    marks[row.label] = row.mark;
  }
  const rowsNow = steps.analyzed.result.rows;
  const plain = rowsNow.filter((r) => !r.mark).map((r) => r.label);
  const pillLabels = rowsNow.filter((r) => r.mark === '△' || r.mark === '싸').map((r) => r.label)
    .concat(plain.slice(0, 2));
  steps.pillLabels = pillLabels;
  const pills = [];
  for (const label of pillLabels) {
    const mark = marks[label] || '';
    pills.push(await readPill(page, label, ['!', '△', '싸'].indexOf(mark) >= 0 ? mark : '', config.zoom));
  }
  steps.pills = pills;
  // 맞춤 배율(처음 보이는 배율)에서도 읽습니다: 글자를 붙인 알약이 물체보다 넓어도 번호만이면 보였을 알약은 보여야 합니다
  await page.click(sel('zoom-fit-button'));
  await mouseAway(page);
  const fitPills = [];
  for (const label of pillLabels) {
    const mark = marks[label] || '';
    fitPills.push(await measurePill(page, label, ['!', '△', '싸'].indexOf(mark) >= 0 ? mark : ''));
  }
  steps.fitPills = fitPills;
  steps.fitSelection = await page.evaluate(() => Array.from(window.PlantimgApp.getState().selection || []));
  await page.click(sel('show-outlines-button'));
  await lib.settle(page, watch);
  for (const label of pillLabels) {
    if (!marks[label]) {
      continue;
    }
    await lib.showObject(page, label, config.zoom);
    await mouseAway(page);
    const at = await lib.objectPoint(page, label);       // 번호 자리(쪽 기준 CSS px)를 가운데에 둔 그림
    report.shots.push(await shot(page, config, 's2_02_알약_' + label + '.png',
      { x: Math.round(at.x) - 150, y: Math.round(at.y) - 80, width: 300, height: 160 }));
  }
  await page.click(sel('zoom-fit-button'));
  await lib.waitViewerIdle(page);

  // 4) [△ 모양 다름 n]: 그 표시가 붙은 물체만 고릅니다(먼저 다른 물체를 하나 골라 두어 '바꿈'을 봄)
  await page.click('#object-table-body tr[data-label="' + plain[0] + '"]');
  await lib.settle(page, watch);
  steps.before = await state(page);
  await page.click(sel('pick-odd-button'));
  await lib.settle(page, watch);
  steps.pickOdd = await state(page);
  report.shots.push(await shot(page, config, 's2_03_모양다름_고름.png'));

  // 5) [빼기]: 모양 다름 개수가 0 이 되고 단추가 꺼집니다
  let before = steps.pickOdd.version;
  await page.click(sel('exclude-button'));
  await waitVersion(page, watch, before);
  steps.excludedOdd = Object.assign(await state(page), { result: await result(page) });
  report.shots.push(await shot(page, config, 's2_04_모양다름_뺌.png'));

  // 6) Ctrl+Z: 되살아나고 개수가 돌아옵니다
  before = steps.excludedOdd.version;
  await page.focus(sel('object-table'));
  await page.keyboard.press('Control+z');
  await waitVersion(page, watch, before);
  steps.undoOdd = Object.assign(await state(page), { result: await result(page) });

  // 6b) 재수정 2차(R-01): Ctrl+Y(다시 하기)로 다시 빼면 '주의·알림' 칸의 모양 다름 알림이 '모두 뺐음'으로 바뀝니다.
  //     그 물체를 표에서 골라(Ctrl+누르기로 더함) [되살리기]를 누르면 분석 때 글로 돌아옵니다.
  before = steps.undoOdd.version;
  await page.focus(sel('object-table'));
  await page.keyboard.press('Control+y');
  await waitVersion(page, watch, before);
  steps.redoOdd = Object.assign(await state(page), { result: await result(page) });
  // 화면을 다시 열어도(새로 고침) 서버가 지금 뺀 물체로 세어 보내므로 '모두 뺐음' 글이 그대로입니다
  await lib.openPage(page, config.url);
  const listed = await page.evaluate(() => document.querySelectorAll('#file-list .file-item').length);
  if (listed < 2) {
    await lib.pastePath(page, 'empty-path-input', config.folder);
    await page.waitForFunction(() => document.querySelectorAll('#file-list .file-item').length >= 2, null,
      { timeout: 60000 });
  }
  await clickFile(page, watch, config.first);
  await lib.waitTiles(page);
  await mouseAway(page);
  steps.reloadedOdd = Object.assign(await state(page), { result: await result(page) });
  const oddLabels = rowsNow.filter((r) => (r.flags || []).indexOf('odd_shape') >= 0).map((r) => r.label);
  await page.click('#object-table-body tr[data-label="' + oddLabels[0] + '"]');
  for (const label of oddLabels.slice(1)) {
    await page.click('#object-table-body tr[data-label="' + label + '"]', { modifiers: ['Control'] });
  }
  await lib.settle(page, watch);
  steps.pickedExcluded = await state(page);
  before = steps.pickedExcluded.version;
  await page.click(sel('include-button'));
  await waitVersion(page, watch, before);
  steps.includeOdd = Object.assign(await state(page), { result: await result(page) });

  // 7) 키보드: [△]에서 Tab 으로 [싸]에 닿고 Enter 로 고른 뒤, Tab 으로 [빼기]에 닿아 Enter 로 뺍니다
  await page.focus(sel('pick-odd-button'));
  await page.keyboard.press('Tab');
  const focusAfterTab = await page.evaluate(() => document.activeElement.id);
  await page.keyboard.press('Enter');
  await lib.settle(page, watch);
  steps.keyPickShort = Object.assign(await state(page), { focusAfterTab: focusAfterTab });
  await page.keyboard.press('Tab');
  const focusBeforeExclude = await page.evaluate(() => document.activeElement.id);
  before = steps.keyPickShort.version;
  await page.keyboard.press('Enter');
  await waitVersion(page, watch, before);
  steps.keyExcludeShort = Object.assign(await state(page), { focusBeforeExclude: focusBeforeExclude,
                                                             result: await result(page) });
  before = steps.keyExcludeShort.version;
  await page.focus(sel('object-table'));
  await page.keyboard.press('Control+z');
  await waitVersion(page, watch, before);
  steps.undoShort = Object.assign(await state(page), { result: await result(page) });

  // 8) 모양 다름 물체 하나만 표에서 골라 Delete: 개수가 하나 줄고, 누르면 남은 것만 고릅니다
  const one = rowsNow.find((r) => (r.flags || []).indexOf('odd_shape') >= 0).label;
  steps.oneOdd = one;
  await page.click('#object-table-body tr[data-label="' + one + '"]');
  await lib.settle(page, watch);
  before = (await state(page)).version;
  await page.keyboard.press('Delete');
  await waitVersion(page, watch, before);
  steps.excludedOne = Object.assign(await state(page), { result: await result(page) });
  await page.click(sel('pick-odd-button'));
  await lib.settle(page, watch);
  steps.pickOddRest = await state(page);
  before = steps.pickOddRest.version;
  await page.focus(sel('object-table'));
  await page.keyboard.press('Control+z');
  await waitVersion(page, watch, before);
  steps.undoOne = await state(page);

  // 9) 내보내는 동안: 단추 둘이 [빼기]처럼 잠기고, 끝나면 풀립니다(작업 상태 답을 0.8초 늦춰 그 사이를 봄)
  const slow = async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 800));
    await route.continue();
  };
  await page.route(/\/api\/jobs\//, slow);
  await page.click(sel('export-button'));
  await page.waitForFunction(() => window.PlantimgApp.getState().busy.indexOf('export') >= 0, null,
    { timeout: 60000 });
  steps.exportDuring = await state(page);
  await page.waitForFunction(() => window.PlantimgApp.getState().busy.indexOf('export') < 0, null,
    { timeout: 120000 });
  await page.unroute(/\/api\/jobs\//, slow);
  await lib.settle(page, watch);
  steps.exportAfter = await state(page);

  // 10) 창 폭: 1520 px(이름이 보이는 가장 좁은 창), 1519·1440·1240·1100 px(기호와 개수만). 잘린 글자가 없는지 함께 잽니다
  await mouseAway(page);
  await page.click(sel('pick-odd-button'));
  await lib.settle(page, watch);
  // 재수정 V2-V2-01: 흔한 노트북 폭 1280·1366 px 과, 인스펙터가 접히는 좁은 창 1000·1050 px 도 봅니다(예전에는 이 폭들에서
  // 묶음 때문에 표 도구 줄이 두 줄이 되었음). 마지막은 1440 px(다음 걸음의 창 폭)입니다.
  for (const [name, width] of [['w1520', 1520], ['w1519', 1519], ['w1240', 1240], ['w1100', 1100],
                                ['w1366', 1366], ['w1280', 1280], ['w1050', 1050], ['w1000', 1000],
                                ['w1440', 1440]]) {
    await page.setViewportSize({ width: width, height: 900 });
    await page.waitForTimeout(200);
    await lib.settle(page, watch);
    await mouseAway(page);
    const audit = await lib.designAudit(page);
    steps[name] = Object.assign(await state(page), {
      audit: { clipped: audit.clipped, wrapped: audit.wrapped, filledButtons: audit.filledButtons,
               contrastFailures: audit.contrastFailures, offToken: audit.offToken, renderedFonts: audit.renderedFonts,
               problems: lib.auditProblems(audit) },
    });
    const tools = await page.locator('#table-pane .table-tools').boundingBox();
    report.shots.push(await shot(page, config, 's2_05_표도구_' + width + '.png',
      { x: tools.x, y: tools.y, width: tools.width, height: Math.min(tools.height + 60, 300) }));
  }

  // 10b) 두 표시가 다 붙은 물체가 있는 사진(재수정 V2-V2-02): [싸]의 설명은 번호 옆 글자가 '싸'가 아닌 물체 수를 적고,
  //      누르면 그 물체도 함께 고릅니다. '주의·알림' 칸의 글은 실제로 그려지는 글자를 적습니다.
  if (config.both) {
    await clickFile(page, watch, config.both);
    await lib.waitTiles(page);
    await analyze(page, watch);
    await mouseAway(page);
    steps.both = Object.assign(await state(page), { result: await result(page) });
    await page.click(sel('pick-short-button'));
    await lib.settle(page, watch);
    steps.bothPickShort = await state(page);
  }

  // 10c) 물체가 많은 사진(재수정 V2-V2-03): 맞춤 배율에서 모두 고르면(Ctrl+A) 화면에 든 고른 물체가 30개를 넘어, 고른 물체의
  //      번호 알약도 다른 물체처럼 물체 안에 들 때만 그립니다(고르지 않았을 때와 같은 수). 마우스를 올린 물체의 알약은
  //      그래도 그립니다. [싸]로 다섯만 고르면(30개 이하) 예전처럼 고른 물체의 알약을 모두 그립니다.
  if (config.many) {
    await clickFile(page, watch, config.many);
    await lib.waitTiles(page);
    await analyze(page, watch);
    await page.click(sel('zoom-fit-button'));
    await mouseAway(page);
    const labelsNow = async () => {
      await lib.waitViewerIdle(page);
      return page.evaluate(() => {
        const app = window.PlantimgApp;
        const viewer = app.getViewer();
        viewer.drawNow();
        const view = document.getElementById('photo-view').getBoundingClientRect();
        const sel0 = new Set(app.getState().selection || []);
        return fetch('/api/images/' + encodeURIComponent(app.getState().currentId) + '/result', { cache: 'no-store' })
          .then((r) => r.json()).then((body) => {
            // 화면에 든 고른 물체: 경계 상자가 화면(둘레 8 px 여유)과 겹치는 것
            let inView = 0;
            for (const r of body.rows) {
              if (!sel0.has(r.label)) continue;
              const a = viewer.imageToScreen(r.bbox[0], r.bbox[1]);
              const b = viewer.imageToScreen(r.bbox[0] + r.bbox[2], r.bbox[1] + r.bbox[3]);
              if (b[0] >= -8 && a[0] <= view.width + 8 && b[1] >= -8 && a[1] <= view.height + 8) inView += 1;
            }
            const stats = viewer.getStats();
            return { labelsDrawn: stats.labelsDrawn, selectedLabelsFit: stats.selectedLabelsFit, zoom: viewer.getZoom(),
                     selected: sel0.size, rows: body.rows.length, inView: inView };
          });
      });
    };
    const none = await labelsNow();
    await page.focus(sel('object-table'));
    await page.keyboard.press('Control+a');
    await lib.settle(page, watch);
    await mouseAway(page);
    const all = await labelsNow();
    report.shots.push(await shot(page, config, 's2_06_많이_고름_맞춤.png'));
    // 낟알 하나(첫 물체)의 번호 자리에 마우스를 올립니다
    const first = (await result(page)).rows[0];
    const at = await page.evaluate((p) => {
      const r = document.getElementById('photo-view').getBoundingClientRect();
      const s0 = window.PlantimgApp.getViewer().imageToScreen(p[0], p[1]);
      return [r.left + s0[0], r.top + s0[1]];
    }, first.anchor);
    await page.mouse.move(at[0], at[1]);
    await page.waitForTimeout(150);
    const hovered = Object.assign(await labelsNow(), { hover: first.label });
    await mouseAway(page);
    await page.click(sel('pick-short-button'));
    await lib.settle(page, watch);
    await mouseAway(page);
    const few = await labelsNow();
    report.shots.push(await shot(page, config, 's2_07_싸_다섯_고름_맞춤.png'));
    steps.many = { none: none, all: all, hovered: hovered, few: few };
  }

  // 10d) 표시가 일곱씩 붙는 사진(재수정 3차, 독립 재확인 R2-01): [△ 7]→[빼기] 로 모양 다름을 모두 빼면 '주의·알림' 칸의
  //      그 알림은 '…를 모두 뺐습니다.'가 되고 번호를 일곱 개 모두 적습니다(예전에는 다섯 개 + '외 2개'). [싸 7]도 같습니다.
  if (config.seven) {
    await clickFile(page, watch, config.seven);
    await lib.waitTiles(page);
    await analyze(page, watch);
    await mouseAway(page);
    steps.seven = Object.assign(await state(page), { result: await result(page) });
    for (const [name, button] of [['sevenOdd', 'pick-odd-button'], ['sevenShort', 'pick-short-button']]) {
      await page.click(sel(button));
      await lib.settle(page, watch);
      const picked = await state(page);
      await page.click(sel('exclude-button'));
      await waitVersion(page, watch, picked.version);
      await mouseAway(page);
      steps[name] = Object.assign(await state(page), { picked: picked.selection, result: await result(page) });
    }
    report.shots.push(await shot(page, config, 's2_08_일곱_모두_뺌.png'));
  }

  // 11) 물체 9개 사진: 종자 레시피라 단추는 보이지만 표시가 없어 둘 다 꺼져 있습니다
  await clickFile(page, watch, config.second);
  await lib.waitTiles(page);
  await analyze(page, watch);
  steps.nine = Object.assign(await state(page), { result: await result(page) });

  // 12) 잎 레시피로 바꿔 다시 분석: 단추 묶음이 숨습니다
  await page.click('#recipe-list .recipe-item[data-recipe-id="leaf_shape"]');
  await page.waitForFunction(() => window.PlantimgApp.getState().photoRecipe === 'leaf_shape', null,
    { timeout: 60000 });
  await lib.settle(page, watch);
  if ((await state(page)).status !== 'analyzed') {
    await analyze(page, watch);
  } else {
    await page.waitForFunction(() => document.body.dataset.analyzing !== 'true', null, { timeout: 120000 });
    await lib.settle(page, watch);
  }
  steps.leaf = Object.assign(await state(page), { result: await result(page) });
}

main();
