/* 개체 표 도구 줄이 창 폭과 숫자 자릿수에 상관없이 [표시로 고르기] 묶음 때문에 줄이 늘지 않는지 훑어 봅니다
   (Phase 10 재수정 2차, 독립 재확인 R 의 남은 지적 V2-01. 재수정 3차에서 '다시 분석 필요' 장면·긴 개수 글·680 px 부터를 더함,
   독립 재확인 R2 의 V2-01 남은 경우).

   tests/integration/test_app_mark_fit_e2e.py 가 부릅니다. 이 파일은 화면을 움직이고 본 것을 JSON 으로 적기만 합니다.
   맞는지(줄 수, 잘린 글자, 줄인 단계)는 파이썬 시험이 판단합니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase10_fit_e2e.js --config <설정.json> --report <보고.json>
   설정(JSON)
     url       서버 주소(python -m plantimg.app --no-browser --port 0 …)
     folder    합성 사진 폴더, first(표시가 붙는 사진)·second(다른 사진. 결과를 다시 받게 하려고 잠깐 옮겨 갑니다)
     scenarios [{name, rows, flagged, select, stale, texts, hideTable, from, to, step, widths}]
               rows 가 0 이면 서버 결과 그대로(합성 장면의 실제 수). rows 가 있으면 화면이 받는 /result 의 행 수를 바꿉니다
               (시험용 큰 장면): 앞 행을 되풀이해 rows 줄을 만들고 번호를 1..rows 로 다시 매기며, 앞의 flagged 줄에만
               두 표시('odd_shape'·'short_piece')를 붙입니다. 그래서 단추는 '△ flagged'·'싸 flagged', 개수 글은 '물체 rows개'
               입니다. 되풀이한 줄(합성 장면의 물체 수보다 뒤)은 경계 상자를 1 px 로 두어 사진 위에 그리지 않습니다
               (사진 그리기에 드는 시간을 줄이려는 것. 표의 줄과 단추 수는 그대로 rows·flagged).
               select 가 참이면 Ctrl+A 로 모두 고른 뒤 잽니다('물체 N개 · 고른 물체 N개').
               stale 이 참이면 고르기 전에 사진 레시피를 '종자 색 비율'로 바꿉니다(실제 흐름. 표본색이 없어 '다시 분석
               필요'가 되고 종자 형태 결과와 묶음은 남음). 그래서 개수 글 앞에 '다시 분석 필요 · '가 붙습니다. 이 장면은
               레시피를 되돌리지 않으므로 마지막에 둡니다.
               texts([{name, text}])를 주면 폭마다 개수 글(#table-count)을 앱의 글과 그 글들로 차례로 바꿔 넣고 잽니다(긴
               개수 글 시험). 글을 바꿀 때마다 표 칸(#table-pane)의 아래 안쪽 여백을 0 ↔ 1 px 로 바꿔(표 칸의 바깥 크기와
               표 도구 줄의 폭은 그대로) 앱의 표 칸 크기 관찰(ResizeObserver)이 그 글로 줄이기 단계를 다시 고르게 합니다(앱
               코드는 그대로. 글꼴 사건 'loadingdone' 은 사진 보기도 글자 그림을 모두 다시 만들어 행이 많으면 느림). 보고에는 갈래마다(장면 이름과 각 text 의 name) 따로 적습니다. 폭마다 개수 글을
               적어 두므로 앱이 글을 되돌렸는지 파이썬 시험이 봅니다. 창 폭이 바뀌면 앱이 스스로 다시 재는지(ResizeObserver)는
               texts 가 없는 장면이 봅니다.
               앞 장면과 rows·flagged 가 같고 앞 장면이 고르거나 레시피를 바꾸지 않았으면 결과를 다시 받지 않습니다.
               hideTable 이 참이면 훑는 동안 표 본문(#table-scroll)과 사진 보기(#photo-view)를 숨깁니다(행이 많을 때 창 폭마다
               표와 사진 위 번호 글자를 모두 다시 그리는 시간을 줄이려는 것. 재수정 3차에 사진 보기를 더함: 물체 9999개면 한 폭에
               0.4 초 남짓 걸려 680~1700 px 을 다 훑지 못했음). 표 도구 줄은 둘과 따로 놓여(표 칸의 폭은 창 폭이 정함) 배치가
               같습니다. 그것을 몇 폭에서 숨기기 전후로 견주어 적습니다.
               from..to 를 step px 간격으로 훑고, 이웃한 두 폭의 결과(줄 수·줄인 단계)가 다르면 그 사이 폭을 1 px 간격으로
               더 잽니다. widths 를 주면 그 폭들만 잽니다.
   하는 일(밝은 화면, 기기 픽셀 1배, 창 높이 900 px): 사진을 열어 분석 → 장면마다 결과를 바꿔 다시 받고 → 창 폭을 바꿔 가며
     표 도구 줄을 잼.
   폭마다 적는 것
     level    app.js 가 고른 줄이기 단계(0: 없음, 1: is-mark-compact, 2: + is-mark-headless, 3: + is-mark-tight,
              4: + is-mark-lift(묶음을 정의 단추 줄 오른쪽 끝으로 올림. 수는 다시 보임), 5: + is-mark-lift-tight(올린 묶음의 수를
              다시 숨김))
     place    묶음·정의 단추·개수 글의 세로 가운데, 묶음 오른쪽 끝과 도구 줄 안쪽 오른쪽 끝의 거리, 묶음과 정의 단추 사이
     h, rows  표 도구 줄의 높이(CSS px)와 줄 수(보이는 단추·개수 글의 세로 가운데가 몇 갈래인지)
     h0, rows0  묶음을 숨기고 줄이기 규칙을 모두 뗀 예전 화면의 높이와 줄 수(잠깐 바꿔 재고 되돌림. 그리기 전이라 화면에는
               보이지 않음)
     hLess    한 단계 덜 줄였을 때의 높이(level 이 1 이상일 때). 그 단계가 꼭 필요했는지 보려는 것
     clipped  도구 줄 안에서 잘린 글(scrollWidth > clientWidth), 꺾인 글(한 줄이어야 할 글이 두 줄), 도구 줄이나 단추 밖으로
              밀린 것
     buttons  두 단추의 보이는 글·이름(aria-label)·개수 글이 보이는지, head(정의 머리글의 보이는 글·화면 읽기 이름),
              count(개수 글)
   보고(JSON): scenarios {이름: {info, samples: [폭마다], same: [표를 숨기기 전후 견줌]}}, error, watch */
'use strict';

const fs = require('fs');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const sel = lib.sel;
const FIT_CLASSES = ['is-mark-compact', 'is-mark-headless', 'is-mark-tight', 'is-mark-lift', 'is-mark-lift-tight'];

function readConfig() {
  if (!args.config || !args.report) {
    process.stderr.write('쓰는 법: node tools/phase10_fit_e2e.js --config <설정.json> --report <보고.json>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

/** 지금 창 폭에서 표 도구 줄을 잽니다(위 '폭마다 적는 것'). 앱이 창 폭 변화에 맞춰 줄이기 단계를 고른 뒤(그리기 한 번)
    잽니다. */
async function measure(page, now) {
  return page.evaluate(([fitClasses, now]) => new Promise((resolve) => {
    // now 가 참이면 바로 잽니다. 아니면 창 폭이나 개수 글을 바꾼 뒤 앱이 표 칸 크기 관찰(ResizeObserver)로 맞추기를
    // 기다립니다(그리기 한 번. 관찰은 배치 뒤·그리기 전에 불림).
    const later = now ? (fn) => fn() : (fn) => requestAnimationFrame(() => setTimeout(fn, 0));
    later(() => {
      const tools = document.querySelector('#table-pane .table-tools');
      const group = document.getElementById('mark-pick');
      const visible = (n) => {
        if (n.closest('[hidden]')) {
          return false;
        }
        const r = n.getBoundingClientRect();
        return r.width > 1 && r.height > 1;
      };
      const rowsNow = () => new Set(Array.from(tools.querySelectorAll('button, .table-count')).filter(visible)
        .map((b) => { const r = b.getBoundingClientRect(); return Math.round(r.top + r.height / 2); })).size;
      const height = () => tools.getBoundingClientRect().height;
      const saved = tools.className;
      const classes = fitClasses.filter((c) => tools.classList.contains(c));
      const out = { width: window.innerWidth, level: classes.length, classes: classes, h: height(), rows: rowsNow() };
      // 묶음의 자리(4단계 이상에서 정의 단추 줄 오른쪽 끝인지 보려는 것)
      const mid = (n) => { const r = n.getBoundingClientRect(); return Math.round(r.top + r.height / 2); };
      const seg = document.getElementById('definition-control');
      const toolsBox = tools.getBoundingClientRect();
      out.place = { group: mid(group), seg: mid(seg), count: mid(document.getElementById('table-count')),
                    exclude: mid(document.getElementById('exclude-button')),
                    rightGap: Math.round(toolsBox.right - parseFloat(getComputedStyle(tools).paddingRight)
                                         - group.getBoundingClientRect().right),
                    afterSeg: Math.round(group.getBoundingClientRect().left - seg.getBoundingClientRect().right) };
      group.hidden = true;
      tools.className = 'table-tools';
      out.h0 = height();
      out.rows0 = rowsNow();
      group.hidden = false;
      tools.className = saved;
      if (classes.length) {
        tools.classList.remove(classes[classes.length - 1]);
        out.hLess = height();
        out.rowsLess = rowsNow();
        tools.className = saved;
      }
      // 잘린 글·꺾인 글·밀린 것(도구 줄 안만)
      const problems = [];
      const box = tools.getBoundingClientRect();
      const name = (n) => n.id || n.className || n.tagName;
      for (const n of Array.from(tools.querySelectorAll('*')).filter(visible)) {
        const r = n.getBoundingClientRect();
        const style = getComputedStyle(n);
        if (n.matches('button, .small-head, .table-count') && n.scrollWidth > n.clientWidth + 1
            && style.overflow !== 'visible') {
          problems.push('잘림 ' + name(n) + ' ' + n.scrollWidth + '>' + n.clientWidth);
        }
        if (r.right > box.right + 1 || r.left < box.left - 1) {
          problems.push('도구 줄 밖 ' + name(n));
        }
        const button = n.closest('button');
        if (button && button !== n) {
          const b = button.getBoundingClientRect();
          if (r.right > b.right + 1 || r.left < b.left - 1 || r.bottom > b.bottom + 1 || r.top < b.top - 1) {
            problems.push('단추 밖 ' + name(n));
          }
        }
        if (n.matches('button, .small-head, .table-count')) {
          const tops = new Set();
          const walker = document.createTreeWalker(n, NodeFilter.SHOW_TEXT);
          for (let t = walker.nextNode(); t; t = walker.nextNode()) {
            if (t.textContent.trim() === '' || !visible(t.parentElement)) {
              continue;
            }
            const range = document.createRange();
            range.selectNodeContents(t);
            Array.from(range.getClientRects()).forEach((q) => tops.add(Math.round(q.top)));
          }
          if (tops.size > 1) {
            problems.push('꺾임 ' + name(n) + ' ' + tops.size + '줄');
          }
        }
      }
      if (tools.scrollWidth > tools.clientWidth + 1) {
        problems.push('도구 줄 넘침 ' + tools.scrollWidth + '>' + tools.clientWidth);
      }
      out.clipped = problems;
      const pick = (id) => {
        const b = document.getElementById(id);
        const part = (cls) => {
          const n = b.querySelector('.' + cls);
          return n ? visible(n) : null;
        };
        return { shown: visible(b), text: b.innerText.replace(/\s+/g, ' ').trim(), name: b.getAttribute('aria-label'),
                 glyph: part('mark-pick-glyph'), label: part('mark-pick-name'), count: part('mark-pick-count') };
      };
      out.odd = pick('pick-odd-button');
      out.short = pick('pick-short-button');
      // 정의 머리글: 보이는 글(눈에만 숨긴 토막은 뺌. 머리글이 통째로 숨으면 '')과 화면 읽기 이름(글 전체)
      const head = document.getElementById('definition-head');
      const seen = Array.from(head.childNodes)
        .map((n) => (n.nodeType === Node.TEXT_NODE ? n.textContent : (visible(n) ? n.textContent : ''))).join('');
      out.head = { text: visible(head) ? seen.replace(/\s+/g, ' ').trim() : '',
                   full: head.textContent.replace(/\s+/g, ' ').trim() };
      out.count = document.getElementById('table-count').textContent;
      out.groupShown = visible(group);
      resolve(out);
    });
  }), [FIT_CLASSES, Boolean(now)]);
}

/** 개수 글을 바꿔 넣고(null 이면 앱의 글로 되돌림) 앱이 표 도구 줄을 다시 맞추게 합니다. 앱은 표 칸(#table-pane)의 크기가
    바뀔 때(ResizeObserver)와 글꼴을 다 받았을 때 다시 잽니다. 글만 바꾸면 크기가 그대로라, 표 칸의 아래 안쪽 여백을 0 ↔ 1 px 로
    바꿉니다(상자 크기 규칙이 border-box 라 표 칸의 바깥 크기·폭은 그대로이고 안쪽 높이만 1 px 바뀜. 표 도구 줄의 폭도 그대로).
    앱은 표 칸 폭·창 폭·개수 글이 같으면 다시 재지 않으므로(fitTableTools 의 cache) 글이 바뀐 때만 다시 고릅니다. 앱 코드는
    그대로입니다. 잴 때는 measure(page) 로 그리기 한 번을 기다립니다. */
async function setCountText(page, text, appText) {
  await page.evaluate((t) => {
    document.getElementById('table-count').textContent = t;
    const pane = document.getElementById('table-pane');
    pane.style.paddingBottom = pane.style.paddingBottom ? '' : '1px';
  }, text === null ? appText : text);
}

/** 표 칸의 아래 안쪽 여백을 되돌립니다(다음 창 폭으로 가기 전). */
async function resetPane(page) {
  await page.evaluate(() => { document.getElementById('table-pane').style.paddingBottom = ''; });
}

/** 한 폭에서 잽니다. 창 폭을 바꾼 뒤 앱이 스스로 맞춘 것(앱의 글)을 먼저 잽니다. texts 가 있으면 각 글로 차례로 바꿔 가며
    더 잽니다(돌려주는 목록의 차례는 variants 와 같음). 끝에 앱의 글로 되돌립니다(다음 폭에서 창 폭이 바뀌어 앱이 그 글로
    다시 맞춤). */
async function atWidth(page, width, scenario, appText) {
  await page.setViewportSize({ width: width, height: 900 });
  const out = [await measure(page)];
  if (!scenario.texts) {
    return out;
  }
  for (const v of scenario.texts) {
    await setCountText(page, v.text, appText);
    out.push(await measure(page));
  }
  await page.evaluate((t) => { document.getElementById('table-count').textContent = t; }, appText);
  await resetPane(page);
  return out;
}

/** 표 본문과 사진 보기를 숨기거나(true) 되돌립니다(false). 표 도구 줄은 둘과 따로 놓여 배치가 같습니다. */
async function hideBusy(page, hidden) {
  await page.evaluate((h) => {
    for (const id of ['table-scroll', 'photo-view']) {
      document.getElementById(id).style.display = h ? 'none' : '';
    }
  }, hidden);
}

/** 장면의 갈래: 앱의 글(text null)과 장면의 texts(긴 개수 글) */
function variants(scenario) {
  return [{ name: scenario.name, text: null }].concat(scenario.texts || []);
}

function differs(a, b) {
  return a.some((x, i) => x.level !== b[i].level || x.rows !== b[i].rows || x.rows0 !== b[i].rows0);
}

/** 폭을 훑어 갈래마다 측정 목록을 돌려줍니다({갈래 이름: [폭마다]}). */
async function sweep(page, scenario, appText) {
  let all = [];
  if (scenario.widths) {
    for (const w of scenario.widths) {
      all.push(await atWidth(page, w, scenario, appText));
    }
  } else {
    const coarse = [];
    for (let w = scenario.from; w <= scenario.to; w += scenario.step) {
      coarse.push(await atWidth(page, w, scenario, appText));
    }
    // 이웃한 두 폭의 결과가 (어느 갈래에서든) 다르면 그 사이를 1 px 간격으로 더 잽니다(경계 근처)
    const fine = [];
    for (let i = 1; i < coarse.length; i += 1) {
      if (differs(coarse[i - 1], coarse[i])) {
        for (let w = coarse[i - 1][0].width + 1; w < coarse[i][0].width; w += 1) {
          fine.push(await atWidth(page, w, scenario, appText));
        }
      }
    }
    all = coarse.concat(fine).sort((p, q) => p[0].width - q[0].width);
  }
  const out = {};
  variants(scenario).forEach((v, i) => { out[v.name] = all.map((at) => at[i]); });
  return out;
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

async function mouseAway(page) {
  const box = await page.locator(sel('file-list-head')).boundingBox();
  await page.mouse.move(box.x + 4, box.y + 4);
}

async function main() {
  const config = readConfig();
  const report = { scenarios: {}, error: null, watch: {} };
  const pw = lib.loadPlaywright();
  if (!pw) {
    report.error = { step: 'start', message: 'Playwright 를 불러오지 못했습니다' };
    fs.writeFileSync(args.report, JSON.stringify(report, null, 1));
    process.exit(3);
  }
  const browser = await pw.chromium.launch();
  let last = 'start';
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1,
                                               colorScheme: 'light', locale: 'ko-KR' });
    const page = await context.newPage();
    const watch = new lib.Watch(page, config.url);
    let current = null;
    // 시험용 큰 장면: 화면이 받는 /result 의 행 수와 표시 수를 바꿉니다(위 설정 scenarios 설명)
    await page.route(/\/api\/images\/[^/]+\/result$/, async (route) => {
      if (!current || !current.rows) {
        await route.continue();
        return;
      }
      const response = await route.fetch();
      const body = await response.json();
      const base = body.rows;
      const rows = [];
      for (let i = 0; i < current.rows; i += 1) {
        const row = JSON.parse(JSON.stringify(base[i % base.length]));
        row.label = i + 1;
        const flags = (row.flags || []).filter((f) => f !== 'odd_shape' && f !== 'short_piece' && f !== 'split_suspect');
        if (i < current.flagged) {
          flags.push('odd_shape', 'short_piece');
        }
        row.flags = flags;
        row.mark = i < current.flagged ? '△' : (flags.indexOf('split') >= 0 || flags.indexOf('edge') >= 0 ? '!' : '');
        row.user_excluded = false;
        if (i >= base.length) {
          row.bbox = [1, 1, 1, 1];
          row.anchor = [1.5, 1.5];
          row.area_px = 1;
          row.sg_lines = null;
        }
        rows.push(row);
      }
      body.rows = rows;
      await route.fulfill({ response: response, json: body });
    });
    try {
      last = 'open';
      await lib.openPage(page, config.url);
      await lib.pastePath(page, 'empty-path-input', config.folder);
      await page.waitForFunction(() => document.querySelectorAll('#file-list .file-item').length >= 2, null,
        { timeout: 60000 });
      await clickFile(page, watch, config.first);
      await lib.waitTiles(page);
      await page.click(sel('analyze-button'));
      await page.waitForFunction(() => document.body.dataset.status === 'analyzed'
        && document.body.dataset.analyzing !== 'true', null, { timeout: 120000 });
      await lib.settle(page, watch);
      let loaded = null;
      for (const scenario of config.scenarios) {
        last = scenario.name;
        await page.setViewportSize({ width: 1440, height: 900 });
        const same = loaded && !loaded.dirty && loaded.rows === (scenario.rows || 0)
          && loaded.flagged === (scenario.flagged || 0);
        if (!same) {
          // 다른 사진으로 갔다가 돌아와 결과를 다시 받습니다(이때 위 route 가 행 수를 바꿈)
          current = null;
          await clickFile(page, watch, config.second);
          current = scenario;
          await clickFile(page, watch, config.first);
          await page.waitForFunction((n) => (n ? window.PlantimgApp.getState().rows === n
            : window.PlantimgApp.getState().rows > 0), scenario.rows || 0, { timeout: 120000 });
          await lib.settle(page, watch);
        }
        loaded = { rows: scenario.rows || 0, flagged: scenario.flagged || 0,
                   dirty: Boolean(scenario.select || scenario.stale) };
        if (scenario.stale) {
          // 사진 레시피를 '종자 색 비율'로: 표본색이 없어 '다시 분석 필요'(결과와 묶음은 남음)
          await page.click('#recipe-list .recipe-item[data-recipe-id="seed_color"]');
          await page.waitForFunction(() => window.PlantimgApp.getState().photoRecipe === 'seed_color'
            && window.PlantimgApp.getState().status === 'stale', null, { timeout: 60000 });
          await lib.settle(page, watch);
        }
        if (scenario.select) {
          await page.focus(sel('object-table'));
          await page.keyboard.press('Control+a');
          await lib.settle(page, watch);
        }
        await mouseAway(page);
        const appText = await page.evaluate(() => document.getElementById('table-count').textContent);
        const info = async () => page.evaluate(() => ({
          rows: window.PlantimgApp.getState().rows,
          status: window.PlantimgApp.getState().status,
          photoRecipe: window.PlantimgApp.getState().photoRecipe,
          selected: (window.PlantimgApp.getState().selection || []).length,
          group: document.getElementById('mark-pick').innerText.replace(/\s+/g, ' ').trim(),
          count: document.getElementById('table-count').textContent,
        }));
        const started = Date.now();
        const entries = {};
        for (const v of variants(scenario)) {
          if (v.text !== null) {
            await setCountText(page, v.text, appText);
          }
          entries[v.name] = { info: await info(), samples: [], same: [] };
          report.scenarios[v.name] = entries[v.name];
        }
        if (scenario.texts) {
          await setCountText(page, null, appText);
          await measure(page);
          await resetPane(page);
          await measure(page);
        }
        const entry = entries[scenario.name];
        if (scenario.hideTable) {
          // 표 본문과 사진 보기를 숨기기 전후로 몇 폭에서 견줍니다(표 도구 줄의 배치가 같아야 함. 앱의 글로 잼)
          for (const w of [740, 960, 1280, 1530]) {
            const [shown] = await atWidth(page, w, { name: scenario.name }, appText);
            await hideBusy(page, true);
            const [hidden] = await atWidth(page, w, { name: scenario.name }, appText);
            await hideBusy(page, false);
            entry.same.push({ width: w, shown: [shown.level, shown.h, shown.h0, shown.rows],
                              hidden: [hidden.level, hidden.h, hidden.h0, hidden.rows] });
          }
          await hideBusy(page, true);
        }
        const swept = await sweep(page, scenario, appText);
        for (const name of Object.keys(swept)) {
          entries[name].samples = swept[name];
        }
        entry.ms = Date.now() - started;
        if (scenario.hideTable) {
          await hideBusy(page, false);
        }
        if (scenario.select) {
          await page.focus(sel('object-table'));
          await page.keyboard.press('Escape');
          await lib.settle(page, watch);
        }
      }
      current = null;
    } finally {
      report.watch = watch.summary();
      await context.close();
    }
  } catch (e) {
    report.error = { after: last, message: String((e && e.stack) || e) };
  } finally {
    await browser.close();
    fs.writeFileSync(args.report, JSON.stringify(report, null, 1));
  }
  process.exit(report.error ? 1 : 0);
}

main();
