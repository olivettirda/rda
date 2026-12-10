/* Phase 4 화면을 상태별로 캡처하고, 캡처마다 DESIGN 8장의 잴 수 있는 것을 잽니다
   (docs/PHASE4_PLAN.md 13장 '화면 흐름 확인', docs/DESIGN.md 8장 '확인 방법').

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase4_screens.js
         합성 사진 넷(tools/phase4_scenes.py)을 임시 폴더에 만들고, 서버를 스스로 띄워 캡처한 뒤 끕니다.
     NODE_PATH=$(npm root -g) node tools/phase4_screens.js --url http://127.0.0.1:NNNN/ --photo <사진이나 폴더 경로>
                                                           [--noscale <축척 없는 사진>] [--suspect <붙은 물체 사진>]
                                                           [--specks <잡티만 있는 사진>] [--sg-photo <SG 로 볼 사진>]
         이미 떠 있는 서버와 내 사진으로 캡처합니다. 서버는 방금 띄워 아직 사진을 열지 않은 것이어야 '빈 화면'이 찍힙니다.
         이 도구는 그 서버에서 물체 하나를 빼고, 구성마다 한 번씩 내보냅니다(서버의 결과 폴더에 내보낸 폴더가 여럿 생깁니다).
         --specks 사진은 구성마다 목록에서 뺐다가 다시 엽니다(원본 파일은 건드리지 않습니다).
   그 밖의 인자
     --out <폴더>     캡처를 둘 곳. 기본 results/phase4_screens (git 밖)
     --scale <수>     deviceScaleFactor. 기본 2(보여 드릴 캡처). 빨리 훑어볼 때는 1
     --only <이름>    그 구성만 찍습니다. '폭-밝기' 꼴이고 쉼표로 여럿 줍니다(예: 1440-light,1099-light)
     --keep           스스로 만든 임시 폴더(합성 사진과 내보낸 결과)를 지우지 않습니다
     --no-sg          SG 캡처(아래)를 찍지 않습니다

   찍는 것
     상태  빈 화면, 분석 전, 분석함, 물체 고름(확대), 물체 뺌, 내보낸 뒤, 축척 없음, 오류, 분리 의심 '?',
           물체 0개(찾은 조각이 모두 최소 면적보다 작아 지워진 사진의 안내), 목록에서 빼기(X 버튼에 키보드 초점),
           목록에서 뺀 뒤(잠깐 알림),
           보내지 않은 설정([수동 값]만 고르고 아직 분석하지 않아 표가 흐리고, 내보내기가 막힌 모습)
           도구 막대의 '주의 N'·'오류 N'(1099 px 에서는 [설정] 버튼의 '설정 · 주의 N')은 오류, 분리 의심, 보내지 않은
           설정 캡처에 들어 있습니다.
     구성  창 폭 1100·1440·1920 px × 밝은·어두운 화면, 그리고 1099 px(인스펙터가 [설정] 뒤로 접힘)
     SG    위 상태를 다 찍은 뒤, 같은 서버의 새 창에서 까락·지경이 달린 정조 사진(tools/phase4_scenes.py --sg. --url 을 주면
           --sg-photo 의 사진)을 열어 찍습니다(SG 화면 단계 C, 2026-12-10). 상태 넷: SG 표·안내 줄(까락·지경 제거 0),
           사진 위 길이·폭 선(고른 물체를 가운데에, 고른 물체 칸의 SG 값), 세기 4, 세기 4·모양 정사각형.
           구성 다섯: 1440 px 밝은·어두운 화면, 1100 px, 좁은 창 480·380 px(높이 800). 좁은 창은 인스펙터를 접은 모습과
           [설정]으로 편 모습을 함께 찍습니다(상태마다 7장, 모두 28장). 파일은 sg<번호>_<상태>_<폭>_<밝음|어두움>.png 입니다.
           좁은 창에서 SG 작업 전부터 잘리던 것(NARROW_KNOWN_CLIPPED)은 어긋난 것으로 세지 않고 knownClipped 에 적습니다.
     파일  <번호>_<상태>_<폭>_<밝음|어두움>.png 과 checks.json(캡처마다 잰 값과 어긋난 것)
           찍기 전에, 그 폴더에 있던 같은 구성(폭·밝기)의 옛 캡처는 지웁니다(상태가 늘어 번호가 바뀌어도 옛 것이 섞이지 않게).
           이 도구가 붙인 이름 꼴의 PNG 만 지웁니다.
   [폴더 열기]와 [파일 열기]는 누르지 않습니다(실제 탐색기와 파일 선택 창이 뜨기 때문입니다).

   끝 코드: 0 = 어긋난 것 없음, 1 = 어긋난 것이 있음(checks.json 과 출력에 적힙니다), 3 = Playwright 없음
   이 파일에는 색 값을 적지 않습니다. 비교할 색은 화면의 tokens.css 에서 읽습니다(tools/phase4_lib.js). */
'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const HEIGHTS = { 1099: 720, 1100: 720, 1440: 900, 1920: 1080 };
const SCHEME_NAME = { light: '밝음', dark: '어두움' };
const WORK_PREFIX = 'plantimg-screens-';
const ZOOM_WANTED = 2;              // '물체 고름(확대)'에서 휠로 키울 배율
const TOAST_GONE_MS = 8000;

function configs() {
  const all = [];
  for (const width of [1100, 1440, 1920]) {
    for (const scheme of ['light', 'dark']) {
      all.push({ width: width, height: HEIGHTS[width], scheme: scheme, name: width + '-' + scheme });
    }
  }
  all.push({ width: 1099, height: HEIGHTS[1099], scheme: 'light', name: '1099-light' });
  if (typeof args.only !== 'string') {
    return all;
  }
  const wanted = args.only.split(',').map((text) => text.trim());
  return all.filter((config) => wanted.indexOf(config.name) >= 0);
}

const sel = lib.sel;
const baseName = (p) => p.split(/[\\/]/).pop();

async function waitPhoto(page, watch, name) {
  await page.waitForFunction((want) => {
    const item = document.querySelector('.file-item[aria-selected="true"] .file-name');
    const status = document.body.dataset.status;
    return Boolean(item) && item.textContent === want && (status === 'ready' || status === 'analyzed');
  }, name, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await lib.waitTiles(page);
}

async function waitVersionAfter(page, watch, before) {
  await page.waitForFunction((old) => Number(document.body.dataset.version || 0) > old, before, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
}

async function waitToastGone(page) {
  await page.waitForFunction(() => document.getElementById('toast-box').hidden, null, { timeout: TOAST_GONE_MS });
}

async function fit(page) {
  await page.click(sel('zoom-fit-button'));
  await lib.waitTiles(page);
}

/** 사진 가운데에 가장 가까운 물체의 번호(받은 사진에서도 쓸 수 있게 번호를 정해 두지 않습니다). */
async function middleObject(page) {
  return page.evaluate(async () => {
    const app = window.PlantimgApp;
    const id = app.getState().currentId;
    const result = await (await fetch('/api/images/' + encodeURIComponent(id) + '/result', { cache: 'no-store' })).json();
    const view = app.getViewer().getState();
    const cx = view.imageWidth / 2;
    const cy = view.imageHeight / 2;
    let best = null;
    for (const row of result.rows) {
      const d = Math.hypot(row.anchor[0] - cx, row.anchor[1] - cy);
      if (best === null || d < best.d) {
        best = { d: d, label: row.label };
      }
    }
    return best ? best.label : null;
  });
}

/** 파일 목록에서 그 이름의 사진이 몇째인지(0부터). 목록에 없으면 -1 */
async function fileIndex(page, name) {
  return page.evaluate((want) => Array.from(document.querySelectorAll('[id="file-list"] .file-item .file-name'))
    .findIndex((node) => node.textContent === want), name);
}

/** 쓰는 사람이 하듯이: 화면에 맞춘 뒤 그 물체 위에서 휠을 굴려 키웁니다. */
async function zoomOnObject(page, label) {
  await fit(page);
  const point = await lib.objectPoint(page, label);
  const zoomNow = () => page.evaluate(() => window.PlantimgApp.getViewer().getZoom());
  await page.mouse.move(point.x, point.y);
  const STEP = 200;                     // 휠 한 번에 굴리는 양
  let perStep = 0;                      // 그만큼 굴렸을 때 커지는 배수(처음 한 번 굴려서 잽니다)
  for (let i = 0; i < 16; i += 1) {
    const zoom = await zoomNow();
    if (zoom >= ZOOM_WANTED * 0.995) {
      break;
    }
    // 마지막 걸음은 모자란 만큼만 굴려 배율을 구성마다 같게 맞춥니다
    const need = perStep > 1 ? Math.log(ZOOM_WANTED / zoom) / Math.log(perStep) : 1;
    await page.mouse.wheel(0, -STEP * Math.min(1, need));
    await lib.waitTiles(page);
    if (perStep === 0) {
      perStep = (await zoomNow()) / zoom;
    }
  }
  await page.mouse.move(2, 2);
  await lib.waitTiles(page);
}

/** 인스펙터 안에서 그 요소가 보이게 굴립니다(없으면 맨 위로). */
async function showInInspector(page, selector) {
  await page.evaluate((want) => {
    const panel = document.getElementById('inspector-panel');
    const node = want ? document.querySelector(want) : null;
    if (node) {
      node.scrollIntoView({ block: 'center' });
    } else {
      panel.scrollTop = 0;
    }
  }, selector || '');
}

/** 창이 1100 px 보다 좁을 때 인스펙터를 펴거나 접습니다([설정] 버튼). */
async function setNarrowInspector(page, open) {
  const narrow = await page.evaluate(() => document.getElementById('inspector-toggle').getClientRects().length > 0);
  if (!narrow) {
    return;
  }
  const expanded = (await page.getAttribute(sel('inspector-toggle'), 'aria-expanded')) === 'true';
  if (expanded !== open) {
    await page.click(sel('inspector-toggle'));
  }
}

/** 상태 목록. enter 는 그 상태로 한 번 들어가고, prepare 는 창 크기·밝기를 바꾼 뒤마다 화면을 다듬습니다.
    순서는 서버에서 되는 순서입니다(mm 사진만 있을 때 내보내고, 그 뒤에 축척 없는 사진을 엽니다). */
function buildStates(ctx) {
  const page = ctx.page;
  const watch = ctx.watch;
  const photos = ctx.photos;
  const states = [];

  states.push({
    key: '빈화면', title: '빈 화면',
    skip: () => (ctx.startedEmpty ? '' : '서버에 이미 사진이 열려 있어 빈 화면은 찍지 못했습니다.'),
    enter: async () => {},
    prepare: async () => {},
  });
  states.push({
    key: '분석전', title: '분석 전',
    enter: async () => {
      const inputId = ctx.startedEmpty ? 'empty-path-input' : 'path-input';
      await lib.pastePath(page, inputId, photos.photo);
      await page.waitForFunction(() => document.body.dataset.view === 'photo'
        && (document.body.dataset.status === 'ready' || document.body.dataset.status === 'analyzed'), null,
        { timeout: lib.WAIT_MS });
      await lib.settle(page, watch);
      await lib.waitTiles(page);
    },
    prepare: async () => {
      await fit(page);
      await showInInspector(page, '');
    },
  });
  states.push({
    key: '분석함', title: '분석함',
    enter: async () => {
      await page.click(sel('analyze-button'));
      await lib.waitStatus(page, 'analyzed');
      await lib.settle(page, watch);
      ctx.label = await middleObject(page);
    },
    prepare: async () => {
      await fit(page);
      await showInInspector(page, '');
    },
  });
  states.push({
    key: '물체고름_확대', title: '물체 고름(확대)',
    skip: () => (ctx.label === null ? '물체가 없어 고르지 못했습니다.' : ''),
    enter: async () => {
      await page.click(sel('object-row-' + ctx.label));
      await lib.settle(page, watch);
    },
    prepare: async () => {
      await zoomOnObject(page, ctx.label);
      await page.evaluate((label) => document.getElementById('object-row-' + label).scrollIntoView({ block: 'center' }),
        ctx.label);
      await showInInspector(page, '[id="selected-section"]');
    },
  });
  states.push({
    key: '물체뺌', title: '물체 뺌',
    skip: () => (ctx.label === null ? '물체가 없어 빼지 못했습니다.' : ''),
    enter: async () => {
      await fit(page);
      const before = await page.evaluate(() => Number(document.body.dataset.version || 0));
      await page.click(sel('object-row-' + ctx.label));
      await page.keyboard.press('Delete');
      await waitVersionAfter(page, watch, before);
    },
    prepare: async () => {
      await fit(page);
      await page.evaluate((label) => document.getElementById('object-row-' + label).scrollIntoView({ block: 'center' }),
        ctx.label);
      await showInInspector(page, '[id="summary-section"]');
    },
  });
  states.push({
    key: '내보낸뒤', title: '내보낸 뒤',
    toast: true,
    enter: async () => {},
    prepare: async () => {
      await fit(page);
      await waitToastGone(page);
      await page.click(sel('export-button'));              // 구성마다 다시 내보냅니다: 잠깐 알림(3초)이 캡처에 들어가게
      // 알림 글은 '사진 N장, 물체 M개를 내보냈습니다.' 꼴입니다(장수와 개수가 함께 적힙니다)
      await page.waitForFunction(() => !document.getElementById('toast-box').hidden
        && document.getElementById('toast-box').textContent.indexOf('내보냈습니다.') >= 0, null,
        { timeout: lib.WAIT_MS });
      await showInInspector(page, '[id="export-section"]');
    },
  });
  states.push({
    key: '축척없음', title: '축척 없음',
    skip: () => (photos.noscale ? '' : '축척 없는 사진(--noscale)을 주지 않아 찍지 않았습니다.'),
    enter: async () => {
      await waitToastGone(page);
      await lib.pastePath(page, 'path-input', photos.noscale);
      await waitPhoto(page, watch, baseName(photos.noscale));
      await page.click(sel('analyze-button'));
      await lib.waitStatus(page, 'analyzed');
      await lib.settle(page, watch);
    },
    prepare: async () => {
      await fit(page);
      await showInInspector(page, '');
    },
  });
  states.push({
    key: '오류', title: '오류',
    inspectorWhenNarrow: true,
    enter: async () => {
      if (photos.noscale) {
        // mm 사진과 px 사진을 함께 내보내면 서버가 막고 그 글을 보냅니다
        await page.click(sel('export-button'));
        await page.waitForSelector(sel('notice-list') + ' .notice.is-error[data-source="export"]');
      }
      watch.expect(404, 'POST', /^\/api\/open$/);
      await lib.pastePath(page, 'path-input', photos.bad);
      await page.waitForSelector(sel('notice-list') + ' .notice.is-error[data-source="open"]');
      await lib.settle(page, watch);
    },
    prepare: async () => {
      await fit(page);
      await showInInspector(page, '[id="notice-section"]');
    },
  });
  states.push({
    key: '분리의심', title: "분리 의심 '?'",
    skip: () => (photos.suspect ? '' : '붙은 물체 사진(--suspect)을 주지 않아 찍지 않았습니다.'),
    enter: async () => {
      // 앞 상태의 오류 글을 닫습니다(쓰는 사람이 닫기 단추를 누르듯이)
      for (;;) {
        const close = await page.$(sel('notice-list') + ' .notice.is-error .notice-close');
        if (!close) {
          break;
        }
        await close.evaluate((node) => node.scrollIntoView({ block: 'center' }));
        await close.click();
      }
      await page.fill(sel('path-input'), '');
      await lib.pastePath(page, 'path-input', photos.suspect);
      await waitPhoto(page, watch, baseName(photos.suspect));
      if ((await page.getAttribute(sel('split-toggle'), 'aria-checked')) !== 'true') {
        await page.click(sel('split-toggle'));
      }
      await page.click(sel('analyze-button'));
      await lib.waitStatus(page, 'analyzed');
      await lib.settle(page, watch);
      ctx.marked = await page.evaluate(() => {
        const row = Array.from(document.querySelectorAll('[id="object-table-body"] tr'))
          .find((tr) => tr.querySelector('.col-note').textContent.indexOf('?') === 0);
        return row ? Number(row.dataset.label) : null;
      });
      if (ctx.marked !== null) {
        await page.click(sel('object-row-' + ctx.marked));
      }
    },
    prepare: async () => {
      await fit(page);
      await showInInspector(page, '[id="notice-list"] .notice[data-code="split_suspect"]');
    },
  });
  states.push({
    key: '물체0개', title: '물체 0개(지운 조각 안내)',
    skip: () => (photos.specks ? '' : '잡티만 있는 사진(--specks)을 주지 않아 찍지 않았습니다.'),
    enter: async () => {
      // 찾은 조각이 모두 최소 면적보다 작아 지워진 사진: 0개 안내가 지운 조각 수와 할 일을 말합니다(검증 D-10)
      await page.fill(sel('path-input'), '');
      await lib.pastePath(page, 'path-input', photos.specks);
      await waitPhoto(page, watch, baseName(photos.specks));
      await page.click(sel('analyze-button'));
      await lib.waitStatus(page, 'analyzed');
      await lib.settle(page, watch);
    },
    prepare: async () => {
      await fit(page);
      await showInInspector(page, '');
    },
  });
  states.push({
    key: '목록에서빼기', title: '목록에서 빼기(키보드 초점)',
    skip: () => (photos.specks ? '' : '목록에서 뺄 사진(--specks)을 주지 않아 찍지 않았습니다.'),
    enter: async () => {},
    prepare: async () => {
      // 파일 목록에서 그 사진을 가리키고 Tab 을 누르면 [목록에서 빼기] X 버튼에 초점이 갑니다(검증 U-09).
      // 버튼은 마우스를 올리거나 초점이 갔을 때만 보입니다.
      await fit(page);
      await showInInspector(page, '');
      const at = await fileIndex(page, baseName(photos.specks));
      await page.focus(sel('file-list'));
      await page.keyboard.press('Home');
      for (let i = 0; i < at; i += 1) {
        await page.keyboard.press('ArrowDown');
      }
      await page.keyboard.press('Tab');
      await page.waitForFunction((want) => {
        const active = document.activeElement;
        return Boolean(active) && active.classList.contains('file-remove')
          && active.getAttribute('aria-label').indexOf(want) === 0;
      }, baseName(photos.specks), { timeout: lib.WAIT_MS });
    },
  });
  states.push({
    key: '목록에서뺀뒤', title: '목록에서 뺀 뒤',
    toast: true,
    skip: () => (photos.specks ? '' : '목록에서 뺄 사진(--specks)을 주지 않아 찍지 않았습니다.'),
    enter: async () => {},
    prepare: async () => {
      // 구성마다 다시 뺍니다: 잠깐 알림(3초)이 캡처에 들어가게. 앞 구성에서 뺐으면 같은 경로를 다시 열어 되살립니다.
      const name = baseName(photos.specks);
      await waitToastGone(page);
      if ((await fileIndex(page, name)) < 0) {
        await page.fill(sel('path-input'), '');
        await lib.pastePath(page, 'path-input', photos.specks);
        await waitPhoto(page, watch, name);
        await page.waitForFunction(() => !document.getElementById('toast-box').hidden
          && document.getElementById('toast-box').textContent.indexOf('다시 열었습니다.') >= 0, null,
          { timeout: lib.WAIT_MS });
        await waitToastGone(page);
      }
      await fit(page);
      await showInInspector(page, '');
      const row = '.file-row:has(.file-name:text-is("' + name + '"))';
      await page.hover(row);
      await page.click(row + ' .file-remove');
      await page.waitForFunction(() => !document.getElementById('toast-box').hidden
        && document.getElementById('toast-box').textContent.indexOf('목록에서 뺐습니다.') >= 0, null,
        { timeout: lib.WAIT_MS });
      // 지금 보던 사진을 뺐으므로 다음 사진으로 넘어갑니다. 그 사진이 준비될 때까지 기다립니다.
      await page.waitForFunction((gone) => {
        const item = document.querySelector('.file-item[aria-selected="true"] .file-name');
        const status = document.body.dataset.status;
        return Boolean(item) && item.textContent !== gone && (status === 'ready' || status === 'analyzed');
      }, name, { timeout: lib.WAIT_MS });
    },
  });
  states.push({
    key: '보내지않은설정', title: '보내지 않은 설정',
    skip: () => (ctx.analyzedLast ? '' : '분석한 사진이 없어 찍지 않았습니다.'),
    enter: async () => {
      // [수동 값]만 고르고 아직 그 값으로 분석하지 않았습니다: 표가 흐려지고 채운 버튼은 [분석]입니다.
      // 그대로 Ctrl+S 를 누르면 내보내지 않고 까닭을 알립니다(검증 R1-01).
      await setNarrowInspector(page, true);
      await page.click(sel('method-control') + ' .seg[data-value="manual"]');
      await page.keyboard.press('Control+s');
      await page.waitForSelector(sel('notice-list') + ' .notice.is-error[data-source="export-unsent"]');
      await lib.settle(page, watch);
    },
    prepare: async () => {
      await fit(page);
      await showInInspector(page, '[id="notice-section"]');
    },
  });
  return states;
}

// ---------------------------------------------------------------------------
// SG 캡처(SG 화면 단계 C, 2026-12-10). 위 상태들을 다 찍은 뒤 같은 서버의 새 창에서 SG 사진(까락·지경이 달린 정조)을
// 열어 찍습니다. 파일 이름은 sg<번호>_<상태>_<폭>_<밝음|어두움>.png 이고, 위 캡처의 번호와 이름은 그대로입니다.
// ---------------------------------------------------------------------------

/** 좁은 창(760 px 미만)에서 SG 와 상관없이 원래부터 잘리던 것. 바탕(6df0a10, SG 작업 전)의 화면을 같은 점검으로 480·380 px 에서
    재 보니 이것들이 이미 잘렸습니다(2026-12-10, SG 화면 단계 C): 사이드바가 접히지 않아 사진 칸이 좁아 사진 보기 도구 줄의
    배율 글·[-] 버튼이 밀려나고, 380 px 에서는 표 도구 줄의 '물체 N개'가 밀려납니다. 축척 글은 480 px 보다 좁으면 칸 안에서
    자르도록 정한 것입니다(재확인 RC2-01). 그 밖의 잘림(SG 단추·까락·지경 제거 칸 등)은 그대로 어긋난 것으로 셉니다. */
const NARROW_KNOWN_CLIPPED = [
  /^span\[id=zoom-readout\] 가 div\[id=view-tools\] 밖으로 밀려 잘림$/,
  /^button\[id=zoom-(out|in|fit)-button\] 가 div\[id=view-tools\] 밖으로 밀려 잘림$/,
  /^span\[id=table-count\] 가 div\.table-tools 밖으로 밀려 잘림$/,
  /^(button\[id=scale-chip\]|span\[id=scale-chip-value\]) \d+>\d+$/,
];

/** SG 캡처 구성: 1440 px 밝은·어두운 화면, 1100 px, 좁은 창 480·380 px(표 도구 줄의 정의 단추 넷이 꺾이는 폭).
    --only 를 주면 그 이름(폭-밝기)만 찍습니다. */
function sgConfigs() {
  const all = [
    { width: 1440, height: 900, scheme: 'light' }, { width: 1440, height: 900, scheme: 'dark' },
    { width: 1100, height: 720, scheme: 'light' },
    { width: 480, height: 800, scheme: 'light' }, { width: 380, height: 800, scheme: 'light' },
  ];
  all.forEach((config) => { config.name = config.width + '-' + config.scheme; });
  if (typeof args.only !== 'string') {
    return all;
  }
  const wanted = args.only.split(',').map((text) => text.trim());
  return all.filter((config) => wanted.indexOf(config.name) >= 0);
}

async function waitReanalyzed(page, watch, before) {
  await page.waitForFunction((old) => Number(document.body.dataset.version || 0) > old
    && document.body.dataset.status === 'analyzed' && document.body.dataset.analyzing !== 'true', before,
  { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
}

/** SG 값이 가장 긴 물체(까락이 달린 낟알). 사진 위 선을 크게 보일 물체입니다. */
async function longestSgObject(page) {
  return page.evaluate(async () => {
    const id = window.PlantimgApp.getState().currentId;
    const result = await (await fetch('/api/images/' + encodeURIComponent(id) + '/result', { cache: 'no-store' })).json();
    let best = null;
    for (const row of result.rows) {
      const value = row.values.SG_L;
      if (typeof value === 'number' && (best === null || value > best.value)) {
        best = { value: value, label: row.label };
      }
    }
    return best ? best.label : null;
  });
}

/** SG 상태 목록. 찍는 순서: SG 표(까락·지경 제거 0) → 사진 위 선(확대, 고른 물체의 SG 값) → 세기 4 → 모양 정사각형.
    view 는 사진 보기를 맞추고(인스펙터를 펴기 전에 합니다. 좁은 창에서는 편 인스펙터가 [화면에 맞춤]을 덮습니다),
    panel 은 인스펙터 안에서 보이게 굴릴 곳입니다. */
function buildSgStates(ctx) {
  const page = ctx.page;
  const watch = ctx.watch;
  const states = [];
  states.push({
    key: 'SG표_까락0', title: 'SG 표·안내 줄(까락·지경 제거 0)',
    enter: async () => {
      await lib.pastePath(page, ctx.startedEmpty ? 'empty-path-input' : 'path-input', ctx.sgPhoto);
      await waitPhoto(page, watch, baseName(ctx.sgPhoto));
      await page.click(sel('analyze-button'));
      await lib.waitStatus(page, 'analyzed');
      await lib.settle(page, watch);
      await page.click(sel('definition-control') + ' .seg[data-value="SG"]');
      await lib.settle(page, watch);
    },
    view: async () => {
      await fit(page);
    },
    panel: '[id="thin-box"]',
  });
  states.push({
    key: 'SG선_확대', title: 'SG 사진 위 길이·폭 선(확대, 고른 물체)',
    skip: () => (ctx.sgLabel === null ? 'SG 로 잰 물체가 없어 고르지 못했습니다.' : ''),
    enter: async () => {
      ctx.sgLabel = await longestSgObject(page);
      if (ctx.sgLabel !== null) {
        await page.click(sel('object-row-' + ctx.sgLabel));
        await lib.settle(page, watch);
      }
    },
    view: async (config) => {
      // 그 물체를 사진 칸 가운데에 둡니다(200 %. 사진 칸이 좁은 760 px 미만 창은 100 %)
      await lib.showObject(page, ctx.sgLabel, config.width < 760 ? 1 : ZOOM_WANTED);
      await lib.waitTiles(page);
      await page.evaluate((label) => document.getElementById('object-row-' + label).scrollIntoView({ block: 'center' }),
        ctx.sgLabel);
    },
    panel: '[id="selected-section"]',
  });
  states.push({
    key: 'SG까락4', title: 'SG 까락·지경 제거 세기 4',
    enter: async () => {
      await page.keyboard.press('Escape');
      await setNarrowInspector(page, true);                // 좁은 창에서는 설정 칸이 [설정] 뒤에 있습니다
      const before = await page.evaluate(() => Number(document.body.dataset.version || 0));
      await page.click(sel('thin-input'), { clickCount: 3 });
      await page.keyboard.press('Control+A');
      await page.keyboard.type('4');
      await waitReanalyzed(page, watch, before);
    },
    view: async () => {
      await fit(page);
    },
    panel: '[id="thin-box"]',
  });
  states.push({
    key: 'SG까락4_정사각형', title: 'SG 까락·지경 제거 세기 4, 모양 정사각형',
    enter: async () => {
      await setNarrowInspector(page, true);
      const before = await page.evaluate(() => Number(document.body.dataset.version || 0));
      await page.click(sel('thin-kernel-control') + ' .seg[data-value="rect"]');
      await waitReanalyzed(page, watch, before);
    },
    view: async () => {
      await fit(page);
    },
    panel: '[id="thin-box"]',
  });
  return states;
}

/** SG 캡처를 찍습니다. 좁은 창(1100 px 미만)에서는 인스펙터를 접은 모습(사진·표)과 [설정]으로 편 모습을 함께 찍습니다. */
async function captureSg(browser, url, out, scale, checks, sgPhoto, chosen) {
  const context = await browser.newContext({ viewport: { width: chosen[0].width, height: chosen[0].height },
                                             deviceScaleFactor: scale, locale: 'ko-KR', colorScheme: chosen[0].scheme });
  const page = await context.newPage();
  const helper = await context.newPage();
  await page.bringToFront();
  const watch = new lib.Watch(page, url);
  const ctx = { page: page, helper: helper, watch: watch, out: out, scale: scale, checks: checks, sgPhoto: sgPhoto,
                sgLabel: null, startedEmpty: false };
  try {
    await lib.openPage(page, url);
    ctx.startedEmpty = await page.evaluate(() => document.body.dataset.view === 'empty');
    let number = 0;
    for (const state of buildSgStates(ctx)) {
      number += 1;
      const tag = 'sg' + String(number).padStart(2, '0');
      await applyConfig(ctx, chosen[0]);
      await setNarrowInspector(page, false);
      await state.enter();
      const why = state.skip ? state.skip() : '';
      if (why) {
        checks.skipped.push({ state: state.title, why: why });
        process.stdout.write('건너뜀 ' + state.title + ': ' + why + '\n');
        continue;
      }
      for (const config of chosen) {
        await applyConfig(ctx, config);
        await setNarrowInspector(page, false);
        await state.view(config);
        await showInInspector(page, state.panel);
        const known = config.width < 760 ? NARROW_KNOWN_CLIPPED : null;
        await capture(ctx, state, config, tag, null, known);
        if (config.width < 1100) {
          await setNarrowInspector(page, true);
          await showInInspector(page, state.panel);
          await capture(ctx, state, config, tag, state.key + '_설정', known);
        }
      }
    }
  } finally {
    checks.sgWatch = watch.summary();
    await context.close();
  }
}

/** 캡처 한 장: 화면을 가라앉히고 찍은 뒤, 그 화면과 그 픽셀을 잽니다.
    knownClipped(정규식 목록)를 주면 그에 맞는 '잘린 글자'는 어긋난 것으로 세지 않고 checks.json 의 knownClipped 에 따로
    적습니다(SG 캡처의 좁은 창만 줍니다. NARROW_KNOWN_CLIPPED 참고). */
async function capture(ctx, state, config, number, extraName, knownClipped) {
  const page = ctx.page;
  const started = Date.now();
  await page.mouse.move(2, 2);          // 마우스가 버튼 위에 남아 호버 색이 찍히지 않게 합니다
  await lib.settle(page, ctx.watch);
  if (!state.toast) {
    await waitToastGone(page);
  }
  const hasPhoto = await page.evaluate(() => document.body.dataset.view === 'photo');
  if (hasPhoto) {
    await lib.waitTiles(page);
  }
  await lib.waitCalm(page);
  const name = String(number).padStart(2, '0') + '_' + (extraName || state.key) + '_' + config.width + '_'
    + SCHEME_NAME[config.scheme] + '.png';
  const png = await page.screenshot({ path: path.join(ctx.out, name) });
  // 잠깐 알림을 찍으려던 캡처인데 찍기 전에 알림이 사라졌으면 어긋난 것으로 적습니다(빈 캡처를 통과시키지 않습니다)
  const toastShown = await page.evaluate(() => !document.getElementById('toast-box').hidden);
  const audit = await lib.designAudit(page);
  const known = knownClipped ? audit.clipped.filter((text) => knownClipped.some((pattern) => pattern.test(text))) : [];
  audit.clipped = audit.clipped.filter((text) => known.indexOf(text) < 0);
  const box = await page.evaluate(() => {
    const view = document.getElementById('photo-view');
    if (!view || !view.getClientRects().length) {
      return null;
    }
    const r = view.getBoundingClientRect();
    return [r.left, r.top, r.right, r.bottom];
  });
  const exclude = box
    ? [Math.floor(box[0] * ctx.scale), Math.floor(box[1] * ctx.scale), Math.ceil(box[2] * ctx.scale), Math.ceil(box[3] * ctx.scale)]
    : null;
  const pixels = await lib.pixelAudit(ctx.helper, png, exclude, lib.allowedHues(audit.tokens));
  const problems = lib.auditProblems(audit);
  if (state.toast && !toastShown) {
    problems.push('잠깐 알림이 찍히기 전에 사라졌습니다.');
  }
  if (pixels.offHue > 0) {
    problems.push('사진 밖에 틸블루·빨강이 아닌 진한 색 픽셀 ' + pixels.offHue + '개: ' + JSON.stringify(pixels.bins));
  }
  const entry = {
    file: name, state: state.title, width: config.width, height: config.height, scheme: config.scheme,
    problems: problems,
    filledButtons: audit.filledButtons,
    offTokenCount: audit.offTokenCount,
    coloursUsed: audit.coloursUsed.length,
    contrastMin: audit.contrastMin ? { ratio: Math.round(audit.contrastMin.ratio * 100) / 100,
                                       where: audit.contrastMin.where, token: audit.contrastMin.token } : null,
    contrastMinInactive: audit.contrastMinDisabled ? { ratio: Math.round(audit.contrastMinDisabled.ratio * 100) / 100,
                                                       where: audit.contrastMinDisabled.where,
                                                       token: audit.contrastMinDisabled.token } : null,
    contrastFailureCount: audit.contrastFailureCount,
    fontFamilies: audit.fontFamilies, renderedFonts: audit.renderedFonts, fontCheck: audit.fontCheck,
    italics: audit.italics.length, smallFonts: audit.smallFonts.length, clipped: audit.clipped, wrapped: audit.wrapped,
    gradients: audit.gradients.length, textShadows: audit.textShadows.length, emoji: audit.emoji,
    valueBoxes: audit.valueBoxes.length, pageOverflow: audit.pageOverflow,
    pixels: { width: pixels.width, height: pixels.height, checked: pixels.checked, saturated: pixels.saturated,
              offHue: pixels.offHue, bins: pixels.bins, examples: pixels.examples },
    seconds: (Date.now() - started) / 1000,
  };
  if (knownClipped) {
    entry.knownClipped = known;
  }
  ctx.checks.captures.push(entry);
  process.stdout.write((problems.length ? '어긋남 ' : '찍음   ') + name + (problems.length ? '\n  ' + problems.join('\n  ') : '')
    + '\n');
}

async function applyConfig(ctx, config) {
  await ctx.page.setViewportSize({ width: config.width, height: config.height });
  await ctx.page.emulateMedia({ colorScheme: config.scheme });
  await lib.settle(ctx.page, ctx.watch);
}

function summarize(checks, watch) {
  const list = checks.captures;
  const mins = list.filter((c) => c.contrastMin).map((c) => c.contrastMin.ratio);
  const inactive = list.filter((c) => c.contrastMinInactive).map((c) => c.contrastMinInactive.ratio);
  const fonts = {};
  list.forEach((c) => Object.keys(c.renderedFonts).forEach((name) => {
    fonts[name] = (fonts[name] || 0) + c.renderedFonts[name];
  }));
  return {
    captures: list.length,
    withProblems: list.filter((c) => c.problems.length > 0).length,
    oneFilledButton: list.filter((c) => c.filledButtons.length === 1).length,
    offTokenTotal: list.reduce((sum, c) => sum + c.offTokenCount, 0),
    contrastMin: mins.length ? Math.min.apply(null, mins) : null,
    contrastMinInactive: inactive.length ? Math.min.apply(null, inactive) : null,
    contrastFailures: list.reduce((sum, c) => sum + c.contrastFailureCount, 0),
    renderedFonts: fonts,
    pixelsChecked: list.reduce((sum, c) => sum + c.pixels.checked, 0),
    pixelsSaturated: list.reduce((sum, c) => sum + c.pixels.saturated, 0),
    pixelsOffHue: list.reduce((sum, c) => sum + c.pixels.offHue, 0),
    watch: watch,
  };
}

/** 위 상태들을 찍지 않을 때(--only 가 SG 구성만 고름) 첫째 부분을 건너뛰는 표시입니다. */
class SkipMain extends Error {}

/** SG 합성 사진(tools/phase4_scenes.py --sg)을 만듭니다. 돌려주는 값은 그 도구가 찍은 JSON 입니다. */
function makeSgScenes(python, base) {
  const run = require('child_process').spawnSync(python, [path.join(lib.ROOT, 'tools', 'phase4_scenes.py'), '--sg', base], {
    cwd: lib.ROOT,
    encoding: 'utf8',
    env: Object.assign({}, process.env, { PYTHONDONTWRITEBYTECODE: '1', PYTHONIOENCODING: 'utf-8' }),
  });
  if (run.status !== 0) {
    throw new Error('SG 합성 사진을 만들지 못했습니다: ' + (run.stderr || run.stdout || run.error));
  }
  return JSON.parse(run.stdout.trim().split('\n').pop());
}

/** 두 창의 요청 지켜보기를 합칩니다(없는 쪽은 뺍니다). */
function mergeWatch(list) {
  const out = { requests: 0, external: [], unexpected: [] };
  for (const one of list) {
    if (!one) {
      continue;
    }
    out.requests += one.requests;
    out.external = out.external.concat(one.external);
    out.unexpected = out.unexpected.concat(one.unexpected);
  }
  return out;
}

async function main() {
  const playwright = lib.loadPlaywright();
  if (!playwright) {
    process.stderr.write('Playwright 를 불러오지 못했습니다. NODE_PATH=$(npm root -g) 를 붙여 다시 실행해 주십시오.\n');
    process.exit(3);
  }
  const chosen = configs();
  const sgChosen = args['no-sg'] ? [] : sgConfigs();
  if (!chosen.length && !sgChosen.length) {
    process.stderr.write('--only 에 맞는 구성이 없습니다. 예: --only 1440-light\n');
    process.exit(2);
  }
  const out = path.resolve(typeof args.out === 'string' ? args.out : path.join(lib.ROOT, 'results', 'phase4_screens'));
  fs.mkdirSync(out, { recursive: true });
  const scale = Number(args.scale) > 0 ? Number(args.scale) : 2;
  // 앞서 찍은 같은 구성의 캡처는 지웁니다. 상태가 늘거나 번호가 바뀌어도 옛 캡처가 섞여 남지 않게 합니다.
  const staleOf = (prefix, list) => new RegExp('^' + prefix + '\\d\\d_.+_('
    + list.map((config) => config.width + '_' + SCHEME_NAME[config.scheme]).join('|') + ')\\.png$');
  const stale = [chosen.length ? staleOf('', chosen) : null, sgChosen.length ? staleOf('sg', sgChosen) : null]
    .filter(Boolean);
  for (const name of fs.readdirSync(out)) {
    if (stale.some((pattern) => pattern.test(name))) {
      fs.rmSync(path.join(out, name), { force: true });
    }
  }

  let work = null;
  let server = null;
  let url = typeof args.url === 'string' ? args.url : '';
  let photos = null;
  let photoNote = '';
  let sgPhoto = '';
  if (url) {
    if (typeof args.photo !== 'string') {
      process.stderr.write('--url 을 줄 때는 --photo <사진이나 폴더 경로>도 주십시오.\n');
      process.exit(2);
    }
    photos = {
      photo: args.photo,
      noscale: typeof args.noscale === 'string' ? args.noscale : '',
      suspect: typeof args.suspect === 'string' ? args.suspect : '',
      specks: typeof args.specks === 'string' ? args.specks : '',
    };
    photoNote = '받은 사진';
    sgPhoto = typeof args['sg-photo'] === 'string' ? args['sg-photo'] : '';
  } else {
    const python = lib.findPython();
    work = fs.mkdtempSync(path.join(os.tmpdir(), WORK_PREFIX));
    const scenes = lib.makeScenes(python, path.join(work, '사진'));
    photos = { photo: scenes.seed_folder, noscale: scenes.noscale, suspect: scenes.suspect, specks: scenes.specks };
    photoNote = '합성 사진(tools/phase4_scenes.py). 실제 사진이 아닙니다.';
    if (sgChosen.length) {
      sgPhoto = makeSgScenes(python, path.join(work, 'SG 사진')).sg;
    }
    server = await lib.startServer(python, path.join(work, '결과'));
    url = server.url;
  }
  photos.bad = path.join(path.dirname(photos.photo), '없는 폴더', '없는 사진.png');

  const checks = { made: new Date().toISOString(), photos: photoNote, deviceScaleFactor: scale, captures: [],
                   skipped: [], summary: null };
  let failed = false;
  const browser = await playwright.chromium.launch();
  try {
    if (!chosen.length) {
      throw new SkipMain();
    }
    const context = await browser.newContext({ viewport: { width: chosen[0].width, height: chosen[0].height },
                                               deviceScaleFactor: scale, locale: 'ko-KR', colorScheme: chosen[0].scheme });
    const page = await context.newPage();
    const helper = await context.newPage();
    await page.bringToFront();
    const watch = new lib.Watch(page, url);
    const ctx = { page: page, helper: helper, watch: watch, photos: photos, out: out, scale: scale, checks: checks,
                  label: null, marked: null, startedEmpty: false, analyzedLast: false };
    await lib.openPage(page, url);
    ctx.startedEmpty = await page.evaluate(() => document.body.dataset.view === 'empty');
    const states = buildStates(ctx);
    let number = 0;
    let lastState = null;
    for (const state of states) {
      number += 1;
      await applyConfig(ctx, chosen[0]);
      const why = state.skip ? state.skip() : '';
      if (why) {
        checks.skipped.push({ state: state.title, why: why });
        process.stdout.write('건너뜀 ' + state.title + ': ' + why + '\n');
        continue;
      }
      await setNarrowInspector(page, false);
      ctx.analyzedLast = await page.evaluate(() => document.body.dataset.status === 'analyzed');
      await state.enter();
      for (const config of chosen) {
        await applyConfig(ctx, config);
        await setNarrowInspector(page, Boolean(state.inspectorWhenNarrow));
        await state.prepare(config);
        await capture(ctx, state, config, number);
      }
      lastState = state;
    }
    // 1099 px 에서 [설정]을 눌러 인스펙터를 편 모습(마지막 상태 그대로)
    const narrow = chosen.find((config) => config.width < 1100);
    if (narrow && lastState) {
      await applyConfig(ctx, narrow);
      await setNarrowInspector(page, true);
      await lastState.prepare(narrow);
      await capture(ctx, lastState, narrow, number + 1, '인스펙터펼침');
    }
    checks.mainWatch = watch.summary();
    await context.close();
  } catch (e) {
    if (!(e instanceof SkipMain)) {
      failed = true;
      process.stderr.write(String((e && e.stack) || e) + '\n');
    }
  }
  try {
    if (!failed && sgChosen.length) {
      if (sgPhoto) {
        await captureSg(browser, url, out, scale, checks, sgPhoto, sgChosen);
      } else {
        checks.skipped.push({ state: 'SG 캡처', why: '--url 을 줄 때 SG 사진(--sg-photo)을 주지 않아 찍지 않았습니다.' });
        process.stdout.write('건너뜀 SG 캡처: --sg-photo 를 주지 않았습니다.\n');
      }
    }
    if (!failed) {
      checks.summary = summarize(checks, mergeWatch([checks.mainWatch, checks.sgWatch]));
    }
  } catch (e) {
    failed = true;
    process.stderr.write(String((e && e.stack) || e) + '\n');
  } finally {
    await browser.close().catch(() => {});
    if (server) {
      await server.stop();
    }
    if (work && !args.keep && path.basename(work).indexOf(WORK_PREFIX) === 0) {
      fs.rmSync(work, { recursive: true, force: true });      // 이 도구가 방금 만든 임시 폴더만 지웁니다
    }
    fs.writeFileSync(path.join(out, 'checks.json'), JSON.stringify(checks, null, 1), 'utf8');
  }
  const s = checks.summary;
  if (s) {
    process.stdout.write('캡처 ' + s.captures + '장 → ' + out + '\n'
      + '채운 틸블루 버튼이 하나인 캡처 ' + s.oneFilledButton + '/' + s.captures
      + ', 토큰 값이 아닌 색 ' + s.offTokenTotal + '곳, 가장 낮은 글자 대비 ' + s.contrastMin + ':1'
      + ', 대비가 모자란 글자 ' + s.contrastFailures + '개'
      + ', 비활성 글자(못 쓰는 버튼·뺀 물체의 행)의 가장 낮은 대비 ' + s.contrastMinInactive + ':1\n'
      + '사진 밖 픽셀 ' + s.pixelsChecked + '개 가운데 진한 색 ' + s.pixelsSaturated + '개, 그중 틸블루·빨강이 아닌 것 '
      + s.pixelsOffHue + '개\n'
      + '실제로 그려진 글꼴 ' + JSON.stringify(s.renderedFonts) + '\n'
      + '요청 ' + s.watch.requests + '번, 서버 밖으로 나간 요청 ' + s.watch.external.length + '번, 콘솔 오류·실패한 요청 '
      + s.watch.unexpected.length + '건\n');
    if (s.withProblems > 0 || s.watch.external.length > 0 || s.watch.unexpected.length > 0) {
      failed = true;
      s.watch.unexpected.forEach((item) => process.stdout.write('  ' + item.kind + ': ' + item.text + '\n'));
    }
  }
  process.exit(failed ? 1 : 0);
}

main().catch((e) => {
  process.stderr.write(String((e && e.stack) || e) + '\n');
  process.exit(1);
});
