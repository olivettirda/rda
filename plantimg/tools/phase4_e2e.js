/* Phase 4 화면 흐름을 처음부터 끝까지 돌리고, 본 것을 JSON 으로 적습니다(docs/PHASE4_PLAN.md 13장).

   tests/integration/test_app_e2e.py 가 부릅니다. 이 파일은 화면을 움직이고 본 것을 적기만 합니다.
   맞는지 틀린지는 파이썬 시험이 판단합니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase4_e2e.js --config <설정.json> --report <보고.json> [--only <흐름 이름>]
     --only 는 그 흐름만 돌립니다(쉼표로 여럿. 예: --only finish). 고치는 동안 한 흐름만 빨리 볼 때 씁니다.
   설정(JSON)
     main    {url}                첫째 서버: 마우스 흐름(열기 → 분석 → 연동 → 빼기 → 다시 분석 → 내보내기 → 축척 없음 → 분리 의심)
     second  {url, pid}           둘째 서버: 키보드만 쓰는 흐름, 잘못된 경로, 서버 끄기(pid 를 끕니다)
     detail  {url}                셋째 서버: 표의 값·정렬·여러 개 고르기, 캔버스 픽셀, 자, 내보내는 동안 잠금, 원본이 바뀜, 타일을 받지 못함
     batch   {url, folder, first, second}   (선택) 넷째 서버: 사진 두 장(folder 안의 first, second. 합성 사본)으로
                                  빠진 사진이 있는 내보내기, 두 장이 함께 바뀐 내보내기, 다시 읽은 뒤의 알림을 봅니다
                                  (넷째 흐름이 두 사본을 replace_with 로 덮어씁니다)
     finish  {url, changing, replace_with, restore_with}
                                  (선택) 다섯째 서버: 마무리 수정을 봅니다. 물체 0개의 안내(잡티만 있는 사진), 분석이 도는 동안의
                                  Ctrl+S, 파일 목록의 '다시 분석 필요', 이어 내보내기가 실패했을 때의 잠깐 알림, 도구 막대의
                                  '주의 N', [목록에서 빼기]와 다시 열기, 읽지 못한 파일을 뺐을 때의 오류 글(검증 V2-02),
                                  분석 작업이 오류로 끝났을 때의 이어 내보내기(V2-03), 뺀 뒤 바뀐 사진을 다시 열었을 때의 알림(V2-06).
                                  changing 은 합성 사본의 경로이고, 흐름이 이것을 replace_with 로, 그다음 restore_with 로 덮어씁니다
     restart {python, results, env, pid_file}   (선택) 둘째 서버를 끈 뒤 같은 주소에 다시 띄울 때 쓸 파이썬·결과 폴더·환경 변수.
                                  다시 띄운 서버의 pid 를 pid_file 에 적고, 흐름이 끝나면(실패해도) 그 서버를 끕니다.
                                  다른 주소에 뜨면 그 자식을 끄고 포트가 빌 때까지 기다렸다가 다시 띄웁니다(lib.startServerAt)
     changing, replace_with       바뀌는 사진(합성 사본)의 경로와, 그 자리에 덮어쓸 다른 합성 사진의 경로(셋째 흐름이 덮어씁니다)
     odd                          가로·세로가 4 의 배수가 아닌 합성 사진의 경로(거친 단계 타일의 자리를 잽니다)
     broken                       사진이 아닌 내용이 든 .png 파일의 경로(읽지 못하는 사진)
     scenes  tools/phase4_scenes.py 가 출력한 경로 모음
     reveal_main, reveal_second   [폴더 열기]를 눌렀을 때 그 서버가 하는 일: 'opens'(열림), 'fails'(열지 못함, 500), 'skip'(누르지 않음)
     dialog                       'none' 이면 파일 선택 창이 없는 PC 입니다([파일 열기]를 눌러 503 안내를 봅니다). 그 밖에는 누르지 않습니다
     bad_path                     없는 경로(전체 경로)
     shots                        (선택) 단계마다 캡처를 둘 폴더
   보고(JSON)
     steps   {단계 이름: 그때 화면에서 읽은 것}   단계는 흐름 순서대로 적힙니다
             몇 단계에는 audit(DESIGN 8장의 잴 수 있는 것: 채운 버튼 수, 토큰 밖의 색, 글자 대비, 글꼴, 잘림)가 붙습니다
             hover 단계는 버튼마다 마우스를 올리고 눌러 본 값입니다(밝은 화면과 어두운 화면)
     done    끝까지 간 흐름 이름('main', 'second', 'detail', 'batch', 'finish')
     restarted  {pid, url, stopped, attempts}: 둘째 흐름이 다시 띄운 서버(설정에 restart 가 있을 때). attempts 는 다시 띄워 본
                기록({url, pid, ms, holders}. 주소가 달랐을 때 holders 에 그 포트를 쥔 소켓)
     error   멈춘 곳과 까닭(없으면 null)
     watch   {main, second, detail, batch, finish}: 콘솔 오류·경고, 실패한 요청, 서버 밖으로 나간 요청(tools/phase4_lib.js 의 Watch)
     seconds 걸린 시간 */
'use strict';

const fs = require('fs');
const path = require('path');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const TOAST_GONE_MS = 6000;

/** 늦춘 요청을 이어 보냅니다. 늦추는 동안 그 요청이 이미 끝났으면(화면이 거둔 물음 등. Playwright 가 'Route is already
    handled' 를 던짐) 더 할 일이 없으므로 넘어갑니다. 그 밖의 오류는 그대로 던집니다(재수정 6차: 내보내기를 두 번 누르면
    두 번 내보내 작업 물음이 늘어, 늦춘 물음이 이미 처리된 채 이어 보내려다 도구가 멈췄음). */
async function continueRoute(route) {
  try {
    await route.continue();
  } catch (e) {
    if (!/already handled/i.test(String(e && e.message))) {
      throw e;
    }
  }
}

function readConfig() {
  if (!args.config || !args.report) {
    process.stderr.write('쓰는 법: node tools/phase4_e2e.js --config <설정.json> --report <보고.json>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

/** 흐름 하나를 돌리는 틀: 단계마다 화면을 읽어 report.steps 에 적습니다. */
class Flow {
  constructor(name, page, watch, report, shots) {
    this.name = name;
    this.page = page;
    this.watch = watch;
    this.report = report;
    this.shots = shots;
    this.step = '';
    this.count = 0;
  }

  async settle() {
    await lib.settle(this.page, this.watch);
  }

  /** 가라앉기를 기다린 뒤 화면을 읽어 적습니다. extra 는 그 단계에만 있는 값입니다.
      audit 가 참이면 DESIGN 8장의 잴 수 있는 것도 함께 잽니다(가라앉은 뒤에 잽니다: 색 전환이 끝나야 값이 맞습니다). */
  async record(step, extra, audit) {
    this.step = step;
    await this.settle();
    const snap = await lib.snapshot(this.page);
    if (audit) {
      snap.audit = await lib.designAudit(this.page);
    }
    this.report.steps[step] = Object.assign(snap, extra || {});
    this.count += 1;
    if (this.shots) {
      const file = String(this.count).padStart(2, '0') + '_' + this.name + '_' + step + '.png';
      await this.page.screenshot({ path: path.join(this.shots, file) });
    }
    return snap;
  }

  async version() {
    return this.page.evaluate(() => Number(document.body.dataset.version || 0));
  }

  /** 판 번호가 오르고 화면이 가라앉을 때까지(편집·되돌리기·다시 분석·축척) */
  async waitNewVersion(before) {
    await this.page.waitForFunction((old) => Number(document.body.dataset.version || 0) > old, before,
      { timeout: lib.WAIT_MS });
    await this.settle();
  }

  /** 그 이름의 사진이 지금 사진이 되고 다 그려질 때까지 */
  async waitPhoto(name) {
    await this.page.waitForFunction((want) => {
      const item = document.querySelector('.file-item[aria-selected="true"] .file-name');
      const status = document.body.dataset.status;
      return Boolean(item) && item.textContent === want && (status === 'ready' || status === 'analyzed');
    }, name, { timeout: lib.WAIT_MS });
    await this.settle();
    await lib.waitTiles(this.page);
  }

  async waitToast(text) {
    await this.page.waitForFunction((want) => {
      const box = document.getElementById('toast-box');
      return !box.hidden && box.textContent === want;
    }, text, { timeout: lib.WAIT_MS });
  }

  /** 잠깐 알림에 그 글이 들어 있을 때까지(장수·개수가 함께 적히는 '내보냈습니다.' 등). 글 전체는 파이썬 시험이 견줍니다. */
  async waitToastWith(part) {
    await this.page.waitForFunction((want) => {
      const box = document.getElementById('toast-box');
      return !box.hidden && box.textContent.indexOf(want) >= 0;
    }, part, { timeout: lib.WAIT_MS });
  }

  async waitToastGone() {
    await this.page.waitForFunction(() => document.getElementById('toast-box').hidden, null, { timeout: TOAST_GONE_MS });
  }

  async focusId() {
    return this.page.evaluate(() => (document.activeElement ? document.activeElement.id : ''));
  }

  /** 초점이 그 요소에 갈 때까지 키를 누릅니다(마우스 없이). 돌려주는 값: 지나온 초점의 id 목록 */
  async pressUntilFocus(key, id, limit) {
    const seen = [];
    for (let i = 0; i < limit; i += 1) {
      await this.page.keyboard.press(key);
      const at = await this.focusId();
      seen.push(at);
      if (at === id) {
        return seen;
      }
    }
    throw new Error(key + ' 를 ' + limit + '번 눌러도 초점이 ' + id + ' 에 가지 않았습니다: ' + seen.join(' → '));
  }

  /** 잠깐 알림(toast-box)과 화면 낭독기 글(live-status)이 바뀔 때마다, 그리고 키를 누를 때마다 적기 시작합니다.
      행동 직후에 화면을 한 번만 읽으면 느린 PC(다른 일로 CPU 가 바쁜 때)에서는 그 사이에 다음 글(분석 진행 등)로 바뀌어
      처음 알린 글을 놓칩니다(2026-12-10, 부하에서 흔들리던 흐름 시험). 그래서 바뀌는 순간마다 적고, 맞는지는 파이썬
      시험이 기록의 차례로 봅니다. MutationObserver 하나가 두 칸을 함께 보므로, 한 번의 일(같은 작업)에서 함께 바뀐 두
      칸은 한 항목에 같이 적힙니다. 키는 화면의 처리보다 먼저(window 의 capture 단계에서) 그때의 화면과 함께 적습니다.
      글 항목을 읽는 때(검증 R-03): 글이 바뀐 바로 그 순간이 아니라, 그 바뀜을 일으킨 일(task)의 동기 실행이 끝난 뒤
      MutationObserver 가 부를 때 읽습니다. 그래서 글 항목의 busy·exportAfter·analyzing·exportDisabled 는 그 일이 끝난
      때의 상태입니다. 같은 일 안에서 글을 바꾼 뒤 상태를 바꾸면 그 글의 항목에 바뀐 상태가 적힙니다(예: '분석이
      끝났습니다' 알림 뒤 같은 일에서 내보내기를 시작하면 그 항목의 busy 에 이미 'export' 가 있음). toast·live 는 그때 보이는
      글이고, 한 일에서 여러 번 바뀌었으면 마지막 글만 적힙니다. 키 항목(key 가 빈 글이 아닌 항목)은 누른 순간의 상태입니다.
      항목: {n: 차례, t: 기록을 시작한 뒤 화면 시계의 ms(위의 읽는 때), key: 누른 키('Control+s' 꼴, 글 항목은 ''),
             toast: 보이는 잠깐 알림 글(숨었으면 ''), live: 화면 낭독기 글, busy: 하는 일 목록,
             exportAfter: 이어 내보내기 예약, analyzing: 분석이 도는지(body 의 data-analyzing, 'true' 또는 'false'),
             exportDisabled: [내보내기] 잠김}
      첫 항목(n = 0)은 기록을 시작할 때의 화면입니다. 글 항목은 두 칸 가운데 하나라도 바뀌었을 때만 적습니다.
      돌려주는 값: 기록을 꺼내는 함수(꺼내면 기록을 멈춥니다). */
  async watchTexts() {
    const page = this.page;
    await page.evaluate(() => {
      if (window.plantimgTextLog) {
        window.plantimgTextLog.stop();
      }
      const box = document.getElementById('toast-box');
      const live = document.getElementById('live-status');
      const started = performance.now();
      const entries = [];
      const read = (key) => {
        const app = window.PlantimgApp.getState();
        return { n: entries.length, t: Math.round((performance.now() - started) * 10) / 10, key: key,
                 toast: box.hidden ? '' : box.textContent, live: live.textContent, busy: app.busy.slice(),
                 exportAfter: app.exportAfter, analyzing: document.body.dataset.analyzing || '',
                 exportDisabled: document.getElementById('export-button').disabled };
      };
      const onText = () => {
        const now = read('');
        const last = entries.filter((e) => e.key === '').pop();
        if (!last || last.toast !== now.toast || last.live !== now.live) {
          entries.push(now);
        }
      };
      const onKey = (event) => {
        const mods = ['Control', 'Alt', 'Shift', 'Meta'].filter((m) => event.getModifierState(m) && event.key !== m);
        const key = mods.concat([event.key.length === 1 ? event.key.toLowerCase() : event.key]).join('+');
        entries.push(read(key));
      };
      entries.push(read(''));
      const observer = new MutationObserver(onText);
      observer.observe(box, { childList: true, characterData: true, subtree: true, attributes: true,
                              attributeFilter: ['hidden'] });
      observer.observe(live, { childList: true, characterData: true, subtree: true });
      window.addEventListener('keydown', onKey, true);
      window.plantimgTextLog = {
        entries: entries,
        stop: () => {
          onText();                                    // 아직 넘겨받지 않은 바뀜이 있으면 적고 멈춥니다
          observer.disconnect();
          window.removeEventListener('keydown', onKey, true);
        },
      };
    });
    return () => page.evaluate(() => {
      const log = window.plantimgTextLog;
      log.stop();
      window.plantimgTextLog = null;
      return log.entries;
    });
  }

  /** 초점 링의 모양(DESIGN 6장: 2 px 틸블루 링, 2 px 띄움) */
  async focusRing() {
    return this.page.evaluate(() => {
      const node = document.activeElement;
      const style = getComputedStyle(node);
      const probe = document.createElement('span');
      probe.style.color = 'var(--accent)';
      document.body.append(probe);
      const accent = getComputedStyle(probe).color;
      probe.remove();
      return { id: node.id, style: style.outlineStyle, width: style.outlineWidth, offset: style.outlineOffset,
               isAccent: style.outlineColor === accent };
    });
  }
}

// ---------------------------------------------------------------------------
// 첫째 서버: 마우스 흐름
// ---------------------------------------------------------------------------

async function mainFlow(flow, config) {
  const page = flow.page;
  const scenes = config.scenes;
  const report = flow.report;
  const baseName = (p) => p.split(/[\\/]/).pop();

  // (가) 빈 화면 → 경로 붙여넣기 + Enter → 사진 → [분석]
  await lib.openPage(page, config.main.url);
  await flow.record('empty', null, true);
  await lib.pastePath(page, 'empty-path-input', scenes.seed_folder);
  await flow.waitPhoto(baseName(scenes.seed));
  await flow.record('opened', { tiles: flow.watch.tiles.slice() }, true);
  await page.click(lib.sel('analyze-button'));
  await lib.waitStatus(page, 'analyzed');
  await flow.settle();
  await flow.record('analyzed', null, true);

  // (나) 사진의 물체 ↔ 표의 행
  const first = 7;
  const point = await lib.objectPoint(page, first);
  await page.mouse.click(point.x, point.y);
  await flow.record('photo_click', { clicked: first });
  const second = 12;
  await page.click(lib.sel('object-row-' + second));
  await flow.record('row_click', { clicked: second });
  await page.keyboard.press('ArrowDown');
  await flow.record('arrow_down');
  await page.keyboard.press('ArrowUp');
  await page.keyboard.press('ArrowUp');
  await flow.record('arrow_up');

  // (다) Delete → Ctrl+Z → Ctrl+Y
  let version = await flow.version();
  await page.keyboard.press('Delete');
  await flow.waitNewVersion(version);
  await flow.record('delete', null, true);
  version = await flow.version();
  await page.keyboard.press('Control+z');
  await flow.waitNewVersion(version);
  await flow.record('undo');
  version = await flow.version();
  await page.keyboard.press('Control+y');
  await flow.waitNewVersion(version);
  await flow.record('redo');

  // (라) 설정을 바꿔 다시 분석: 라벨이 같으면 뺀 물체 유지(Triangle), 다르면 풀림 알림(붙은 물체 분리)
  version = await flow.version();
  await page.click(lib.sel('method-control') + ' .seg[data-value="triangle"]');
  await flow.waitNewVersion(version);
  await flow.record('same_labels');
  version = await flow.version();
  await page.keyboard.press('Control+z');
  await flow.waitNewVersion(version);
  await flow.record('same_labels_undo');
  version = await flow.version();
  await page.click(lib.sel('split-toggle'));
  await flow.waitNewVersion(version);
  await flow.record('split');
  version = await flow.version();
  await page.keyboard.press('Control+z');
  await flow.waitNewVersion(version);
  await flow.record('split_undo');

  // (마) 내보내기 → '사진 N장, 물체 M개를 내보냈습니다.' → 마지막 내보내기 줄과 [폴더 열기]
  await page.click(lib.sel('export-button'));
  await flow.waitToastWith('내보냈습니다.');
  await flow.record('export', null, true);
  if (config.reveal_main !== 'skip') {
    if (config.reveal_main === 'fails') {
      flow.watch.expect(500, 'POST', /^\/api\/reveal$/);
    }
    await page.click(lib.sel('reveal-button'));
    await flow.record('reveal', { mode: config.reveal_main });
  }

  // (바) 축척 없는 사진: px 단위, mm 사진과 함께 내보내면 막힘, dpi 를 넣으면 mm 로 다시 분석
  await lib.pastePath(page, 'path-input', scenes.noscale);
  await flow.waitPhoto(baseName(scenes.noscale));
  await flow.record('noscale_opened');
  await page.click(lib.sel('analyze-button'));
  await lib.waitStatus(page, 'analyzed');
  await page.waitForFunction(() => document.getElementById('toast-box').hidden, null, { timeout: TOAST_GONE_MS });
  await flow.record('noscale_analyzed', null, true);
  await page.click(lib.sel('export-button'));
  await page.waitForSelector(lib.sel('notice-list') + ' .notice.is-error[data-source="export"]');
  await flow.record('export_mixed', null, true);
  version = await flow.version();
  await page.fill(lib.sel('dpi-input'), '600');
  await page.press(lib.sel('dpi-input'), 'Enter');
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');
  await flow.record('dpi_applied');

  // (자) 분리 의심 '?': 세 원 덩어리, 붙은 물체 분리를 켜고 분석
  await lib.pastePath(page, 'path-input', scenes.suspect);
  await flow.waitPhoto(baseName(scenes.suspect));
  await page.click(lib.sel('split-toggle'));
  await page.click(lib.sel('analyze-button'));
  await lib.waitStatus(page, 'analyzed');
  await flow.settle();
  const marked = await page.evaluate(() => {
    const row = Array.from(document.querySelectorAll('[id="object-table-body"] tr'))
      .find((tr) => tr.querySelector('.col-note').textContent.indexOf('?') === 0);
    return row ? Number(row.dataset.label) : null;
  });
  if (marked !== null) {
    await page.click(lib.sel('object-row-' + marked));
  }
  await flow.record('suspect', { marked: marked }, true);

  // 어두운 화면과 좁은 창(1099 px: 인스펙터가 [설정] 뒤로 접힘)
  await page.emulateMedia({ colorScheme: 'dark' });
  await flow.settle();
  await flow.record('dark', null, true);
  await page.emulateMedia({ colorScheme: 'light' });
  const size = page.viewportSize();
  // 3단 화면의 가장 좁은 폭(1100 px): 가운데 칸이 가장 좁을 때도 버튼과 제목이 잘리거나 꺾이지 않는지
  await page.setViewportSize({ width: 1100, height: size.height });
  await flow.settle();
  await flow.record('min_width', null, true);
  await page.setViewportSize({ width: 1099, height: size.height });
  await flow.settle();
  const folded = await page.evaluate(() => {
    const shown = (id) => document.getElementById(id).getClientRects().length > 0
      && getComputedStyle(document.getElementById(id)).visibility === 'visible';
    const box = document.getElementById('inspector-panel').getBoundingClientRect();
    return { toggle: shown('inspector-toggle'), inspectorOnScreen: shown('inspector-panel') && box.left < window.innerWidth
      && box.width > 0 };
  });
  await page.click(lib.sel('inspector-toggle'));
  await flow.settle();
  const opened = await page.evaluate(() => {
    const box = document.getElementById('inspector-panel').getBoundingClientRect();
    return { expanded: document.getElementById('inspector-toggle').getAttribute('aria-expanded'),
             inspectorOnScreen: box.width > 0 && box.left < window.innerWidth && box.right > 0 };
  });
  await flow.record('narrow', { folded: folded, opened: opened }, true);
  await page.keyboard.press('Escape');
  await page.setViewportSize(size);
  await flow.settle();

  // 호버·눌림 상태에서도 글자가 읽히는지(DESIGN 8장 4번): 밝은 화면과 어두운 화면
  flow.step = 'hover';
  const hover = { light: await lib.hoverAudit(page) };
  await page.emulateMedia({ colorScheme: 'dark' });
  await flow.settle();
  hover.dark = await lib.hoverAudit(page);
  await page.emulateMedia({ colorScheme: 'light' });
  await flow.settle();
  report.steps.hover = hover;
  report.done.push('main');
}

// ---------------------------------------------------------------------------
// 둘째 서버: 키보드만 쓰는 흐름, 잘못된 경로, 서버 끄기
// ---------------------------------------------------------------------------

async function secondFlow(flow, config) {
  const page = flow.page;
  const scenes = config.scenes;
  const report = flow.report;
  const baseName = (p) => p.split(/[\\/]/).pop();

  // (사) 마우스 없이: Tab 으로 경로 입력칸 → 붙여넣기 → Enter → Tab 으로 [분석] → Enter → 표
  await lib.openPage(page, config.second.url);
  const toPath = await flow.pressUntilFocus('Tab', 'empty-path-input', 20);
  await page.keyboard.insertText(scenes.seed_folder);
  await page.keyboard.press('Enter');
  await flow.waitPhoto(baseName(scenes.seed));
  await flow.record('kb_opened', { tabs: toPath, ring: await flow.focusRing() });
  const toAnalyze = await flow.pressUntilFocus('Tab', 'analyze-button', 20);
  const ringAnalyze = await flow.focusRing();
  await page.keyboard.press('Enter');
  await lib.waitStatus(page, 'analyzed');
  await flow.record('kb_analyzed', { tabs: toAnalyze, ring: ringAnalyze });
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('ArrowDown');
  await flow.record('kb_cursor');
  let version = await flow.version();
  await page.keyboard.press('Delete');
  await flow.waitNewVersion(version);
  await flow.record('kb_delete');
  version = await flow.version();
  await page.keyboard.press('Control+z');
  await flow.waitNewVersion(version);
  await flow.record('kb_undo');
  version = await flow.version();
  await page.keyboard.press('Control+y');
  await flow.waitNewVersion(version);
  await flow.record('kb_redo');
  const toExport = await flow.pressUntilFocus('Shift+Tab', 'export-button', 60);
  await page.keyboard.press('Enter');
  await flow.waitToastWith('내보냈습니다.');
  await flow.record('kb_export', { tabs: toExport });
  if (config.reveal_second !== 'skip') {
    // 내보낸 뒤 초점은 [폴더 열기]에 있습니다(검증 U-05). 다른 곳에 있으면 Tab 으로 찾아갑니다.
    const toReveal = (await flow.focusId()) === 'reveal-button' ? []
      : await flow.pressUntilFocus('Tab', 'reveal-button', 120);
    if (config.reveal_second === 'fails') {
      flow.watch.expect(500, 'POST', /^\/api\/reveal$/);
    }
    await page.keyboard.press('Enter');
    if (config.reveal_second === 'fails') {
      await page.waitForSelector(lib.sel('notice-list') + ' .notice.is-error[data-source="reveal"]');
    }
    await flow.record('kb_reveal', { tabs: toReveal.length, mode: config.reveal_second });
  }

  // 파일 선택 창이 없는 PC: 서버의 안내 글을 보이고 경로 입력칸에 초점을 둡니다
  if (config.dialog === 'none') {
    flow.watch.expect(503, 'POST', /^\/api\/dialog$/);
    await page.click(lib.sel('open-files-button'));
    await page.waitForSelector(lib.sel('notice-list') + ' .notice.is-error[data-source="open"]');
    await flow.record('dialog');
  }

  // (아) 잘못된 경로 → 오류 글이 알림 칸에 남음
  flow.watch.expect(404, 'POST', /^\/api\/open$/);        // 서버는 없는 경로에 404 'not_found_path' 를 줍니다
  await lib.pastePath(page, 'path-input', config.bad_path);
  await page.waitForSelector(lib.sel('notice-list') + ' .notice.is-error[data-source="open"]');
  await flow.record('bad_path');
  const shownAt = Date.now();

  // 서버를 끄면 연결이 끊겼다는 글이 보입니다(화면이 스스로 알아챔)
  const before = flow.watch.summary();
  flow.watch.offline = true;
  process.kill(config.second.pid);
  await page.waitForFunction(() => !document.getElementById('connection-alert').hidden, null, { timeout: 20000 });
  const wait = 3500 - (Date.now() - shownAt);
  if (wait > 0) {
    await page.waitForTimeout(wait);        // 잠깐 알림(3초)이 사라질 시간이 지난 뒤에도 오류 글이 남는지 봅니다
  }
  const snap = await lib.snapshot(page);
  report.steps.server_down = Object.assign(snap, { secondsSinceError: (Date.now() - shownAt) / 1000,
                                                   watchBeforeKill: before });
  if (flow.shots) {
    await page.screenshot({ path: path.join(flow.shots, '99_second_server_down.png') });
  }

  // 꺼진 프로그램을 같은 주소에 다시 띄우면(실행.bat 을 다시 누른 것과 같습니다) 화면이 스스로 새로 열리고,
  // 목록이 비었다는 것을 한 번 알립니다(U-11, 검증 R1-07). 다시 띄운 서버는 이 흐름이 끕니다.
  // 그 포트를 다른 프로세스가 잠깐 쥐고 있으면 다른 주소에 뜰 수 있으므로, 그 자식을 끄고 포트가 빌 때까지 기다렸다가
  // 다시 띄웁니다(lib.startServerAt, 검증 R-01). 해 본 기록은 report.restarted.attempts 에 남습니다.
  if (config.restart) {
    flow.step = 'restarted';
    const port = Number(new URL(config.second.url).port);
    report.restarted = { pid: null, url: null, stopped: false, attempts: [] };
    const again = await lib.startServerAt(config.restart.python, config.restart.results, config.restart.env, port, {
      want: config.second.url,
      attempts: report.restarted.attempts,
      onStart: (pid) => {
        if (config.restart.pid_file) {
          fs.writeFileSync(config.restart.pid_file, String(pid), 'utf8');
        }
      },
    });
    report.restarted.pid = again.pid;
    report.restarted.url = again.url;
    try {
      await page.waitForFunction(() => {
        const note = document.getElementById('empty-note');
        return Boolean(window.PlantimgApp) && document.body.dataset.view === 'empty' && Boolean(note) && !note.hidden
          && note.textContent !== '' && document.getElementById('connection-alert').hidden;
      }, null, { timeout: 20000 });
      flow.watch.offline = false;
      await flow.record('restarted');
    } finally {
      flow.watch.offline = true;          // 다시 끄는 사이에 나간 요청은 기대한 것입니다
      await again.stop();
      report.restarted.stopped = true;
    }
  }
  report.done.push('second');
}

// ---------------------------------------------------------------------------
// 셋째 서버: 표의 값·정렬·여러 개 고르기, 캔버스 픽셀, 자, 내보내는 동안 잠금, 원본이 바뀜, 타일을 받지 못함
// (검증 지적 P-01·P-02·P-03·P-04·P-06, D-02·D-07·D-08, U-01·U-02·U-04·U-05·U-13 을 화면에서 다시 봅니다)
// ---------------------------------------------------------------------------

async function detailFlow(flow, config) {
  const page = flow.page;
  const report = flow.report;
  const baseName = (p) => p.split(/[\\/]/).pop();
  const seg = (group, value) => lib.sel(group) + ' .seg[data-value="' + value + '"]';
  const away = () => page.mouse.move(700, 20);          // 마우스를 도구 막대로 치웁니다(사진 위 가리킴 표시가 없게)
  const serverResult = () => page.evaluate(async () => {
    const id = window.PlantimgApp.getState().currentId;
    const response = await fetch('/api/images/' + encodeURIComponent(id) + '/result', { cache: 'no-store' });
    return response.json();
  });

  // 열 수 있는 사진이 없을 때(U-10): 사진이 아닌 파일 하나만 열면 할 일을 한 문장으로 알리고 [파일 열기]를 채웁니다
  await lib.openPage(page, config.detail.url);
  await lib.pastePath(page, 'empty-path-input', config.broken);
  await page.waitForSelector(lib.sel('notice-list') + ' .notice.is-error[data-source="load"]', { timeout: lib.WAIT_MS });
  await flow.record('no_openable', null, true);

  // 바뀌는 사진(합성 사본)을 열고 분석합니다. 표의 칸(Feret 정의)과 분석이 끝났다는 알림을 적습니다.
  await lib.pastePath(page, 'path-input', config.changing);
  await flow.waitPhoto(baseName(config.changing));
  await page.click(lib.sel('analyze-button'));
  await lib.waitStatus(page, 'analyzed');
  await flow.record('d_analyzed');

  // 길이·폭 정의를 바꾸면 머리글과 값이 그 정의의 것으로 바뀝니다(P-01)
  await page.click(seg('definition-control', '타원'));
  await flow.record('def_ellipse');
  await page.click(seg('definition-control', '사각형'));
  await flow.record('def_rect');
  await page.click(seg('definition-control', 'Feret'));

  // 머리글을 누르면 오름차순 → 내림차순 → 번호순(P-06)
  const areaHead = lib.sel('object-table-head') + ' .th-button[data-sort="Area"]';
  const sortMarks = () => page.evaluate(() => Array.from(document.querySelectorAll('[id="object-table-head"] th'))
    .map((th) => th.getAttribute('aria-sort') || ''));
  await page.click(areaHead);
  await flow.record('sort_asc', { ariaSort: await sortMarks() });
  await page.click(areaHead);
  await flow.record('sort_desc', { ariaSort: await sortMarks() });
  await page.click(areaHead);
  await flow.record('sort_reset', { ariaSort: await sortMarks() });

  // Shift+누르기로 이어 고르기, Ctrl+A 로 모두 고르기, Esc 로 풀기(P-06)
  await page.click(lib.sel('object-row-3'));
  await page.click(lib.sel('object-row-7'), { modifiers: ['Shift'] });
  await flow.record('shift_range');
  await page.keyboard.press('Control+a');
  await flow.record('select_all');
  await page.keyboard.press('Escape');
  await flow.record('select_none');

  // 캔버스 픽셀(P-02): 윤곽·번호를 켰을 때와 껐을 때 윤곽 캔버스에 칠해진 픽셀 수, 사진이 그려진 끝
  await away();
  const canvas = { on: await lib.canvasInfo(page), extent: await lib.photoExtent(page) };
  await page.click(lib.sel('show-outlines-button'));
  await page.click(lib.sel('show-numbers-button'));
  await away();
  canvas.off = await lib.canvasInfo(page);
  await page.click(lib.sel('show-outlines-button'));
  await page.click(lib.sel('show-numbers-button'));
  report.steps.canvas = canvas;

  // 윤곽선의 가로 단면(D-07): 보통 물체, 고른 물체, 내가 뺀 물체. 400 % 에서 왼쪽 끝이 세로 직선인 물체를 봅니다.
  flow.step = 'edges';
  const edge = await lib.leftEdge(page, 8);
  const section = async (dy) => (await lib.crossSection(page, edge.x, edge.y + (dy || 0), 6)).list;
  const edges = { edge: edge, tokens: await lib.photoTokens(page) };
  await away();
  await lib.showObject(page, edge.label, 4);
  edges.zoom = await page.evaluate(() => window.PlantimgApp.getViewer().getZoom());
  edges.dpr = await page.evaluate(() => window.PlantimgApp.getViewer().getState().devicePixelRatio);
  edges.normal = await section(0);
  await page.click(lib.sel('object-row-' + edge.label));
  await away();
  await lib.showObject(page, edge.label, 4);
  edges.selected = await section(0);
  // [빼기] 버튼을 키보드로 누릅니다. 버튼이 못 쓰게 바뀌어도 초점이 사라지지 않아야 합니다(U-05).
  let version = await flow.version();
  await page.focus(lib.sel('exclude-button'));
  await page.keyboard.press('Enter');
  await flow.waitNewVersion(version);
  edges.focusAfterExclude = await flow.focusId();
  const other = edge.label === 1 ? 2 : 1;
  await page.click(lib.sel('object-row-' + other));
  await away();
  await lib.showObject(page, edge.label, 4);
  edges.excluded = [];
  for (let dy = -4; dy <= 4; dy += 1) {
    edges.excluded.push(await section(dy));
  }
  version = await flow.version();
  await page.keyboard.press('Control+z');
  await flow.waitNewVersion(version);
  await page.keyboard.press('Escape');
  await page.click(lib.sel('zoom-fit-button'));
  await flow.settle();
  report.steps.edges = edges;

  // 자로 축척 정하기(P-06·D-02): 같은 자리를 두 번 찍으면 안내가 바뀌고 [적용]을 쓸 수 없습니다
  await page.click(lib.sel('scale-ruler-button'));
  await flow.record('ruler_start');
  const spots = await page.evaluate(() => {
    const viewer = window.PlantimgApp.getViewer();
    const box = document.getElementById('photo-view').getBoundingClientRect();
    const at = (x, y) => {
      const p = viewer.imageToScreen(x, y);
      return { x: box.left + p[0], y: box.top + p[1] };
    };
    return [at(200, 300), at(1400, 800)];
  });
  await page.mouse.click(spots[0].x, spots[0].y);
  await page.mouse.click(spots[0].x, spots[0].y);
  await page.fill(lib.sel('ruler-length-input'), '50.8');
  // 길이 칸에서 Enter 를 눌러도 잠긴 [적용]을 지나쳐 서버로 가지 않습니다(검증 R1-05). 가면 400 응답이 Watch 에 잡힙니다.
  const scalePuts = [];
  const notePut = (req) => {
    if (req.method() === 'PUT' && /\/scale$/.test(new URL(req.url()).pathname)) {
      scalePuts.push(req.url());
    }
  };
  page.on('request', notePut);
  await page.press(lib.sel('ruler-length-input'), 'Enter');
  await flow.record('ruler_same', { scalePuts: scalePuts.length });
  page.off('request', notePut);
  await page.mouse.click(spots[0].x, spots[0].y);
  await page.mouse.click(spots[1].x, spots[1].y);
  await flow.record('ruler_points');
  version = await flow.version();
  await page.click(lib.sel('ruler-apply-button'));
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');
  await flow.record('ruler_applied', { scale: (await serverResult()).scale });
  version = await flow.version();
  await page.keyboard.press('Control+z');
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');
  await flow.record('ruler_undo');

  // 최소 면적 칸을 비워도 단위가 px 로 바뀌지 않습니다(U-01). 비운 채 기다린 뒤 0.5 를 넣습니다.
  await page.fill(lib.sel('min-area-input'), '');
  await page.waitForTimeout(800);                     // 숫자 칸이 값을 보내기까지 기다리는 0.5초보다 길게
  await flow.record('min_area_blank');
  version = await flow.version();
  await page.fill(lib.sel('min-area-input'), '0.5');
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');
  await flow.record('min_area_typed', { given: (await serverResult()).settings.given });
  version = await flow.version();
  await page.click(lib.sel('settings-reset-button'));
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');

  // 수동 값(U-04): 칸에 지금 임계값이 들어 있고, Enter 를 누르면 그 값으로 분석합니다
  await page.click(seg('method-control', 'manual'));
  await flow.record('manual_shown');
  version = await flow.version();
  await page.focus(lib.sel('manual-input'));
  await page.keyboard.press('Enter');
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');
  const manual = await serverResult();
  await flow.record('manual_applied', { settings: manual.settings, threshold: manual.threshold });
  version = await flow.version();
  await page.click(lib.sel('settings-reset-button'));
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');
  await flow.record('settings_reset');

  // 보내지 않은 설정(검증 R1-01): [수동 값]만 고르고 아직 그 값으로 분석하지 않은 동안에는 표가 흐리고 채운 버튼은
  // [분석]입니다. 그대로 내보내면 화면에 보이는 설정과 다른 값이 나가므로, 내보내지 않고 까닭을 알립니다.
  const exportPosts = [];
  page.on('request', (req) => {
    if (req.method() === 'POST' && new URL(req.url()).pathname === '/api/export') {
      exportPosts.push(req.url());
    }
  });
  await flow.waitToastGone();
  await page.click(seg('method-control', 'manual'));
  await flow.record('unsent');
  await page.keyboard.press('Control+s');
  await page.waitForSelector(lib.sel('notice-list') + ' .notice.is-error[data-source="export-unsent"]',
    { timeout: lib.WAIT_MS });
  await flow.record('unsent_export', { exportPosts: exportPosts.length }, true);
  // 그 상태에서 다른 설정을 바꾸면 칸에 보이는 수동 값과 함께 다시 분석합니다(바꾼 설정을 삼키지 않습니다).
  version = await flow.version();
  await page.click(lib.sel('split-toggle'));
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');
  const both = await serverResult();
  await flow.record('unsent_split', { settings: both.settings, threshold: both.threshold,
                                      exportPosts: exportPosts.length });
  version = await flow.version();
  await page.click(lib.sel('settings-reset-button'));
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');

  // 숫자를 고치자마자(값을 보내기까지 기다리는 0.5초 안에) Ctrl+S 를 누르면, 고친 값으로 먼저 다시 분석하고
  // 이어서 내보냅니다(검증 R1-02). 다시 누르게 하지 않고, 무슨 일을 하는지 바로 알립니다.
  // 누른 직후에 한 번만 읽지 않고, 누르기 전부터 알림 글이 바뀔 때마다 적어 차례로 봅니다(부하에서 흔들렸음. 기록은
  // 고친 값을 넣기 전에 시작합니다: 넣은 뒤에 시작하면 그 사이에 0.5초가 지나 값이 먼저 보내질 수 있습니다).
  await flow.waitToastGone();
  const before0 = exportPosts.length;
  const takeTexts = await flow.watchTexts();
  await page.focus(lib.sel('min-area-input'));
  await page.keyboard.press('Control+a');
  await page.keyboard.insertText('0.5');
  await page.keyboard.press('Control+s');
  await flow.waitToastWith('내보냈습니다.');
  const texts = await takeTexts();
  const typed = await serverResult();
  await flow.record('export_typed', { texts: texts, given: typed.settings.given, rows: typed.rows.length,
                                      exportPosts: exportPosts.length - before0 });
  version = await flow.version();
  await page.click(lib.sel('settings-reset-button'));
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');

  // 내보내기를 누른 뒤의 Delete(재수정 6차 R5-01·R4-03: 재수정 5차의 '내보낼 내용을 정하는 중' 잠금을 없앰. PLAN 24.8 의 51).
  // 누른 뒤의 입력은 평소대로 받습니다. 서버는 내보내기 예약(POST /api/export)이 닿은 때를 누른 때로 삼고 창마다 cseq 차례로 받으므로,
  // 그 요청을 서버 앞에서 1.5초 늦춰 Delete 가 먼저 서버 앞에 닿아도 내보낸 표는 누른 때의 것(5번 있음)이고 끝에는 5번이 빠집니다.
  // Ctrl+S 로 내보냅니다(U-12).
  const slowExport = async (route) => {
    if (route.request().method() === 'POST') {
      await new Promise((resolve) => setTimeout(resolve, 1500));
    }
    await continueRoute(route);
  };
  // 알림은 누른 직후에 한 번만 읽지 않고, 바뀔 때마다 적은 기록에서 봅니다.
  await page.click(lib.sel('object-row-5'));
  await flow.waitToastGone();
  await page.route(/\/api\/export$/, slowExport);
  const takeLockTexts = await flow.watchTexts();
  await page.keyboard.press('Control+s');
  await page.waitForFunction(() => window.PlantimgApp.getState().busy.indexOf('export') >= 0, null, { timeout: lib.WAIT_MS });
  const during = await lib.snapshot(page);
  await page.keyboard.press('Delete');
  await flow.waitToastWith('내보냈습니다.');
  await flow.settle();
  const lockTexts = await takeLockTexts();
  await page.unroute(/\/api\/export$/, slowExport);
  const excludedAfter = await page.evaluate(() => Array.from(document.querySelectorAll('[id="object-table-body"] tr.is-excluded'))
    .map((tr) => Number(tr.dataset.label)));
  await flow.record('export_then_delete', { during: { disabled: during.disabled, busy: during.app.busy },
                                            texts: lockTexts, excludedAfter: excludedAfter });

  // 좁고 낮은 창(D-08·U-13): 표가 사진을 밀어내지 않고, 도구 막대가 창 밖으로 넘치지 않습니다
  const size = page.viewportSize();
  const measure = () => page.evaluate(() => {
    const bar = document.querySelector('.toolbar');
    return {
      window: [window.innerWidth, window.innerHeight],
      table: document.getElementById('table-pane').offsetHeight,
      photo: [document.getElementById('photo-view').clientWidth, document.getElementById('photo-view').clientHeight],
      toolbar: [bar.scrollWidth, bar.clientWidth],
      page: [document.documentElement.scrollWidth, document.documentElement.clientWidth],
      undoName: document.getElementById('undo-button').innerText.trim(),
    };
  });
  await page.setViewportSize({ width: 1280, height: 600 });
  await flow.settle();
  const low = await measure();
  await page.setViewportSize({ width: 600, height: 800 });
  await flow.settle();
  const slim = await measure();
  await page.setViewportSize(size);
  await flow.settle();
  report.steps.small_window = { low: low, slim: slim };

  // 연 뒤에 원본이 바뀌면(U-02) 다시 분석이 막히고, 알림의 [다시 읽기]로 새로 읽습니다
  fs.copyFileSync(config.replace_with, config.changing);
  await page.click(lib.sel('split-toggle'));
  const changed = lib.sel('notice-list') + ' .notice.is-error[data-source="analyze"]';
  await page.waitForSelector(changed, { timeout: lib.WAIT_MS });
  const actionsOf = (selector) => page.evaluate((q) => Array.from(document.querySelectorAll(q + ' button'))
    .map((b) => b.textContent.trim()), selector);
  await flow.record('changed', { actions: await actionsOf(changed) });
  await page.focus(changed + ' .notice-action button');
  await page.keyboard.press('Enter');
  await lib.waitStatus(page, 'ready');
  await flow.record('reread');

  // 다른 창이 다른 사진을 열면(P-04) 이 창의 타일 요청은 409 입니다. 타일마다 세 번까지만 받아 보고(P-06),
  // 서버의 글과 [다시 읽기]를 보입니다. 다른 창에서는 거친 단계 타일이 제자리에 그려지는지 잽니다(P-02).
  flow.step = 'other_tab';
  const other2 = await page.context().newPage();
  await other2.route(/\/tiles\/0\/\d+_\d+\.jpg/, (route) => route.fulfill({ status: 404, contentType: 'text/plain',
                                                                              body: '' }));
  await lib.openPage(other2, config.detail.url);
  await lib.pastePath(other2, 'path-input', config.odd);
  await other2.waitForFunction((want) => {
    const item = document.querySelector('.file-item[aria-selected="true"] .file-name');
    return Boolean(item) && item.textContent === want && document.body.dataset.status === 'ready';
  }, baseName(config.odd), { timeout: lib.WAIT_MS });
  await lib.waitTiles(other2);
  const corner = await other2.evaluate(() => {
    const viewer = window.PlantimgApp.getViewer();
    const st = viewer.getState();
    const box = document.getElementById('photo-view').getBoundingClientRect();
    const p = viewer.imageToScreen(st.imageWidth, st.imageHeight);
    return { x: box.left + p[0] - 8, y: box.top + p[1] - 8, size: [st.imageWidth, st.imageHeight], fit: st.zoom };
  });
  await other2.mouse.move(corner.x, corner.y);
  for (let i = 0; i < 12; i += 1) {
    const zoom = await other2.evaluate(() => window.PlantimgApp.getViewer().getZoom());
    if (zoom >= 3) {
      break;
    }
    await other2.mouse.wheel(0, -200);
    await lib.waitViewerIdle(other2);
  }
  // 사진을 왼쪽 위로 끌어 오른쪽 아래 모서리가 캔버스 안에 오게 합니다(끌기는 사진 끝에서 멈춥니다)
  const cornerInside = () => other2.evaluate(() => {
    const viewer = window.PlantimgApp.getViewer();
    const st = viewer.getState();
    const p = viewer.imageToScreen(st.imageWidth, st.imageHeight);
    return p[0] <= st.width - 2 && p[1] <= st.height - 2;
  });
  const middle = await other2.evaluate(() => {
    const box = document.getElementById('photo-view').getBoundingClientRect();
    return { x: box.left + box.width / 2, y: box.top + box.height / 2 };
  });
  for (let i = 0; i < 12 && !(await cornerInside()); i += 1) {
    await other2.mouse.move(middle.x, middle.y);
    await other2.mouse.down();
    await other2.mouse.move(middle.x - 300, middle.y - 200, { steps: 4 });
    await other2.mouse.up();
    await lib.waitViewerIdle(other2);
  }
  const coarse = await lib.photoExtent(other2);
  coarse.cornerInside = await cornerInside();
  coarse.size = corner.size;
  coarse.fit = corner.fit;
  coarse.levels = await other2.evaluate(async () => {
    const id = window.PlantimgApp.getState().currentId;
    const response = await fetch('/api/images/' + encodeURIComponent(id), { cache: 'no-store' });
    return (await response.json()).levels;
  });
  await other2.close();
  report.steps.coarse = coarse;

  flow.step = 'tiles_failed';
  const tries = {};
  page.on('response', (res) => {
    if (res.status() === 409 && res.request().resourceType() === 'image') {
      const name = new URL(res.url()).pathname;
      tries[name] = (tries[name] || 0) + 1;
    }
  });
  flow.watch.allow(409, 'GET', /\/tiles\/\d+\/\d+_\d+\.jpg/);
  await page.click(lib.sel('zoom-actual-button'));
  const failed = lib.sel('notice-list') + ' .notice.is-error[data-source="tiles"]';
  await page.waitForSelector(failed, { timeout: lib.WAIT_MS });
  await page.waitForFunction(() => {
    const st = window.PlantimgApp.getViewer().getState();
    return st.pendingTiles === 0 && st.failedTiles > 0;
  }, null, { timeout: lib.WAIT_MS });
  const firstCount = Object.keys(tries).length;
  await page.waitForTimeout(2600);                    // 다시 받아 보는 간격(2초)보다 길게 기다려도 더 묻지 않아야 합니다
  const snap = await lib.snapshot(page);
  report.steps.tiles_failed = Object.assign(snap, {
    tries: Object.values(tries), triedTiles: firstCount, actions: await actionsOf(failed),
    failedTiles: await page.evaluate(() => window.PlantimgApp.getViewer().getState().failedTiles),
  });
  await page.click(failed + ' .notice-action button');
  await page.waitForFunction(() => {
    const viewer = window.PlantimgApp.getViewer();
    const st = viewer.getState();
    return document.body.dataset.status === 'ready' && st.imageWidth > 0 && st.pendingTiles === 0 && st.failedTiles === 0
      && !document.querySelector('[id="notice-list"] .notice.is-error[data-source="tiles"]');
  }, null, { timeout: lib.WAIT_MS });
  await flow.record('tiles_reread', { extent: await lib.photoExtent(page) });

  // 화면 배율 150 %(P-02): 캔버스는 기기 픽셀 크기로 잡히고 사진은 그 크기에 맞게 그려집니다
  flow.step = 'dpr';
  const sharp = await page.context().browser().newContext({ viewport: { width: 1440, height: 900 },
                                                            deviceScaleFactor: 1.5, locale: 'ko-KR',
                                                            colorScheme: 'light' });
  const page3 = await sharp.newPage();
  await lib.openPage(page3, config.detail.url);
  await lib.waitTiles(page3);
  report.steps.dpr = { info: await lib.canvasInfo(page3), extent: await lib.photoExtent(page3) };
  await sharp.close();
  report.done.push('detail');
}

// ---------------------------------------------------------------------------
// 넷째 서버: 사진 두 장. 빠진 사진이 있는 내보내기, 두 장이 함께 바뀐 내보내기, 다시 읽은 뒤의 알림
// (검증 지적 R1-03·R1-04·R1-06·R1-07 을 화면에서 봅니다)
// ---------------------------------------------------------------------------

async function batchFlow(flow, config) {
  const page = flow.page;
  const report = flow.report;
  const batch = config.batch;
  const baseName = (p) => p.split(/[\\/]/).pop();
  const names = [baseName(batch.first), baseName(batch.second)];
  const fileItem = (name) => '.file-item:has(.file-name:text-is("' + name + '"))';
  /** 그 이름의 사진이 지금 사진이 되고 그 상태가 될 때까지 */
  const waitCurrent = async (name, status) => {
    await page.waitForFunction(([want, st]) => {
      const item = document.querySelector('.file-item[aria-selected="true"] .file-name');
      return Boolean(item) && item.textContent === want && document.body.dataset.status === st;
    }, [name, status], { timeout: lib.WAIT_MS });
    await flow.settle();
  };
  const analyze = async () => {
    await page.click(lib.sel('analyze-button'));
    await lib.waitStatus(page, 'analyzed');
    await flow.settle();
  };

  // 두 장을 열어 둘 다 분석합니다
  await lib.openPage(page, batch.url);
  await lib.pastePath(page, 'empty-path-input', batch.folder);
  await flow.waitPhoto(names[0]);
  await analyze();
  await page.click(fileItem(names[1]));
  await flow.waitPhoto(names[1]);
  await analyze();

  // 둘째 사진의 축척을 300 dpi 로 바꾸고 같은 폴더에 적용합니다. 첫째 사진은 '다시 분석 필요'가 됩니다.
  let version = await flow.version();
  await page.fill(lib.sel('dpi-input'), '300');
  await page.press(lib.sel('dpi-input'), 'Enter');
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');
  await page.click(lib.sel('scale-folder-button'));
  await page.waitForFunction((want) => Array.from(document.querySelectorAll('.file-item'))
    .some((item) => item.querySelector('.file-name').textContent === want && item.dataset.status === 'stale'),
    names[0], { timeout: lib.WAIT_MS });
  await flow.record('left_stale');

  // 그대로 내보내면 첫째 사진은 빠집니다. 알림과 '마지막 내보내기' 줄이 빠진 장수를 알립니다(U-03, 검증 R1-07).
  await page.click(lib.sel('export-button'));
  await flow.waitToastWith('내보냈습니다.');
  await flow.record('left_out');
  // 새로 내보내지 않고 지금 사진만 다시 분석해도 '빠진 사진 1장'은 남습니다(검증 R1-03). 화면을 새로 열어도 남습니다.
  version = await flow.version();
  await page.click(lib.sel('fill-toggle'));
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');
  await flow.record('left_out_kept');
  await page.reload();
  await page.waitForFunction(() => Boolean(window.PlantimgApp) && document.fonts.status === 'loaded'
    && Boolean(window.PlantimgApp.getState().currentId) && document.body.dataset.status === 'analyzed', null,
    { timeout: lib.WAIT_MS });
  await flow.record('left_out_reload');

  // 첫째 사진도 분석해 둘 다 '분석함'으로 만든 뒤, 두 파일을 모두 다른 합성 사진으로 덮어씁니다.
  // 내보내기는 바뀐 사진을 한꺼번에 알리고 사진마다 [다시 읽기]를 보입니다(검증 R1-06).
  await page.click(fileItem(names[0]));
  await waitCurrent(names[0], 'stale');
  await analyze();
  fs.copyFileSync(config.replace_with, batch.first);
  fs.copyFileSync(config.replace_with, batch.second);
  const changed = lib.sel('notice-list') + ' .notice.is-error[data-source="export"]';
  await flow.waitToastGone();
  await page.click(lib.sel('export-button'));
  await page.waitForSelector(changed, { timeout: lib.WAIT_MS });
  await flow.record('two_changed', null, true);
  // 첫째 사진의 [다시 읽기]만 누릅니다. 둘째 사진의 버튼은 남습니다.
  await page.click(changed + ' .notice-action button[aria-label="' + names[0] + ' 다시 읽기"]');
  await waitCurrent(names[0], 'ready');
  await flow.record('two_changed_reread');

  // 다시 읽은 사진을 분석하면 '다시 분석해 주십시오' 알림은 사라집니다(검증 R1-04).
  await analyze();
  await flow.record('reread_analyzed');
  // 이미 열려 있고 그 뒤에 바뀐 둘째 사진의 경로를 다시 붙여 넣으면 그 사진으로 옮겨 가 새로 읽습니다.
  // '이미 열린 사진입니다'는 함께 보이지 않습니다(검증 R1-04).
  await lib.pastePath(page, 'path-input', batch.second);
  await waitCurrent(names[1], 'ready');
  await flow.record('repaste_changed');
  report.done.push('batch');
}

// ---------------------------------------------------------------------------
// 다섯째 서버: 마무리 수정(검증 R2-01·R2-02·R2-03, D-03·D-10, U-09)을 화면에서 봅니다
// ---------------------------------------------------------------------------

async function finishFlow(flow, config) {
  const page = flow.page;
  const report = flow.report;
  const scenes = config.scenes;
  const baseName = (p) => p.split(/[\\/]/).pop();
  const seg = (group, value) => lib.sel(group) + ' .seg[data-value="' + value + '"]';
  const fileRow = (name) => '.file-row:has(.file-name:text-is("' + name + '"))';
  const errorOf = (source) => lib.sel('notice-list') + ' .notice.is-error[data-source="' + source + '"]';
  const serverResult = () => page.evaluate(async () => {
    const id = window.PlantimgApp.getState().currentId;
    const response = await fetch('/api/images/' + encodeURIComponent(id) + '/result', { cache: 'no-store' });
    return response.json();
  });
  const exportPosts = [];
  page.on('request', (req) => {
    if (req.method() === 'POST' && new URL(req.url()).pathname === '/api/export') {
      exportPosts.push(req.url());
    }
  });
  // [재수정 6차] 끝난 내보내기 작업의 결과 폴더(작업 물음의 답에서 모음). 두 번 누르면 두 번 내보내므로(PLAN 24.8 의 52)
  // 화면의 '마지막 내보내기' 하나로는 만든 폴더를 다 알 수 없습니다.
  const exportFolders = new Set();
  const folderReads = new Set();
  page.on('response', (res) => {
    if (res.request().method() !== 'GET' || !/^\/api\/jobs\/[^/]+$/.test(new URL(res.url()).pathname)) {
      return;
    }
    const read = res.json().then((job) => {
      if (job && job.status === 'done' && job.result && typeof job.result.folder === 'string' && job.result.export_id) {
        exportFolders.add(job.result.folder);
      }
    }).catch(() => {
      // 본문을 읽지 못한 답(늦춘 물음을 화면이 거둠 등)은 건너뜁니다
    }).finally(() => folderReads.delete(read));
    folderReads.add(read);
  });
  /** 지금까지 끝난 내보내기의 결과 폴더(읽는 중인 답의 본문까지 기다림) */
  const foldersNow = async () => {
    await Promise.all(Array.from(folderReads));
    return Array.from(exportFolders).sort();
  };
  // 잠깐 알림·화면 낭독기 글·이어 내보내기 예약·하는 일은 한 번 읽지 않고 flow.watchTexts 의 기록으로 봅니다.
  /** '주의·알림' 칸이 인스펙터의 보이는 자리에 들어와 있는지와 초점 */
  const noticePlace = () => page.evaluate(() => {
    const section = document.getElementById('notice-section').getBoundingClientRect();
    const panel = document.getElementById('inspector-panel').getBoundingClientRect();
    return { focus: document.activeElement ? document.activeElement.id : '',
             inView: section.top >= panel.top - 1 && section.top < panel.bottom - 1 && panel.width > 0
               && panel.left < window.innerWidth,
             expanded: document.getElementById('inspector-toggle').getAttribute('aria-expanded') };
  });
  const analyze = async () => {
    await page.click(lib.sel('analyze-button'));
    await lib.waitStatus(page, 'analyzed');
    await flow.settle();
  };

  // (D-10) 잡티만 있는 사진: 찾은 조각이 모두 최소 면적보다 작아 지워지면, 0개 안내가 그 까닭과 할 일을 말합니다
  await lib.openPage(page, config.finish.url);
  await lib.pastePath(page, 'empty-path-input', scenes.specks);
  await flow.waitPhoto(baseName(scenes.specks));
  await analyze();
  const speckResult = await serverResult();
  await flow.record('specks_only', { counts: speckResult.counts, serverRows: speckResult.rows.length,
                                     autoExcluded: speckResult.summary.auto_excluded });
  // 수동 임계값으로 분석했을 때는 최소 면적과 임계값을 함께 권합니다
  let version = await flow.version();
  await page.click(seg('method-control', 'manual'));
  await page.focus(lib.sel('manual-input'));
  await page.keyboard.press('Enter');
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');
  await flow.record('specks_manual', { settings: (await serverResult()).settings });
  // 지운 조각이 없는 0개는 앞의 글 그대로입니다. 그런 사진을 따로 만들지 않고, 서버가 준 결과에서 지운 조각 수만
  // 0 으로 바꿔 화면에 줍니다(화면이 그 수를 보고 글을 고르는지 봅니다).
  const noSpecks = async (route) => {
    const response = await route.fetch();
    const json = await response.json();
    json.counts.specks_removed = 0;
    await route.fulfill({ response: response, json: json });
  };
  await page.route(/\/api\/images\/[^/]+\/result$/, noSpecks);
  version = await flow.version();
  await page.click(lib.sel('settings-reset-button'));
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');
  await flow.record('none_default');
  version = await flow.version();
  await page.click(seg('method-control', 'manual'));
  await page.focus(lib.sel('manual-input'));
  await page.keyboard.press('Enter');
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');
  await flow.record('none_manual');
  await page.unroute(/\/api\/images\/[^/]+\/result$/, noSpecks);
  // 지운 조각이 있어도 프로그램이 뺀 물체(테두리에 닿음 등)가 있으면 0개인 까닭이 최소 면적만은 아닙니다. 앞의 글
  // 그대로입니다. 이것도 서버가 준 결과에서 '프로그램이 뺀 물체' 수만 바꿔 봅니다(지운 조각 수는 그대로 3).
  const withExcluded = async (route) => {
    const response = await route.fetch();
    const json = await response.json();
    json.summary.auto_excluded = 2;
    await route.fulfill({ response: response, json: json });
  };
  await page.route(/\/api\/images\/[^/]+\/result$/, withExcluded);
  version = await flow.version();
  await page.click(lib.sel('settings-reset-button'));
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');
  await flow.record('specks_with_excluded', { counts: (await serverResult()).counts });
  await page.unroute(/\/api\/images\/[^/]+\/result$/, withExcluded);

  // (U-09) 키보드로 [목록에서 빼기]: 목록에서 Tab 을 한 번 누르면 가리키는 사진의 X 버튼입니다. 보고 있지 않은 사진을 뺍니다.
  await lib.pastePath(page, 'path-input', scenes.seed);
  await flow.waitPhoto(baseName(scenes.seed));
  await page.focus(lib.sel('file-list'));
  await page.keyboard.press('Home');
  await page.keyboard.press('Tab');
  const removeButton = await page.evaluate(() => {
    const node = document.activeElement;
    const style = getComputedStyle(node);
    const icon = node.querySelector('.icon');
    return { tag: node.tagName, cls: node.className, name: node.getAttribute('aria-label'), title: node.title,
             opacity: style.opacity, type: node.getAttribute('type'),
             icon: icon ? getComputedStyle(icon).maskImage || getComputedStyle(icon).webkitMaskImage : '',
             tabStops: document.querySelectorAll('.file-remove[tabindex="0"]').length,
             buttons: document.querySelectorAll('.file-remove').length };
  });
  removeButton.ring = await flow.focusRing();
  await page.keyboard.press('Enter');
  await flow.waitToastWith('목록에서 뺐습니다.');
  await flow.record('removed_other', { button: removeButton });

  // (R2-01) 분석이 도는 동안 Ctrl+S: 버리지 않고, 분석이 끝나면 이어서 내보냅니다.
  // [재수정 6차] 두 번 누르면 두 번 내보냅니다(PLAN 24.8 의 52. 재수정 5차까지는 한 번). 둘 다 끝난 뒤에 적습니다.
  // 분석이 너무 빨리 끝나 그 사이를 놓치지 않게, 작업 상태를 묻는 요청의 답만 0.7초 늦춥니다.
  const slow = async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 700));
    await continueRoute(route);
  };
  // 누른 직후에 한 번만 읽지 않고, 알림 글이 바뀔 때마다 적은 기록에서 봅니다(그 사이에 분석 진행 글로 바뀔 수 있음).
  await flow.waitToastGone();
  await page.route(/\/api\/jobs\//, slow);
  await page.click(lib.sel('analyze-button'));
  await page.waitForFunction(() => document.body.dataset.analyzing === 'true', null, { timeout: lib.WAIT_MS });
  const takeRunningTexts = await flow.watchTexts();
  await page.keyboard.press('Control+s');
  await page.keyboard.press('Control+s');              // [재수정 6차] 한 번 더 누르면 한 번 더 내보냅니다
  await flow.waitToastWith('내보냈습니다.');
  await page.waitForFunction(() => window.PlantimgApp.getState().busy.indexOf('export') < 0, null, { timeout: lib.WAIT_MS });
  await flow.settle();
  const runningTexts = await takeRunningTexts();
  await page.unroute(/\/api\/jobs\//, slow);
  await flow.record('export_running', { texts: runningTexts, exportPosts: exportPosts.length,
                                        exportFolders: await foldersNow() });

  // (R2-02) 보내지 않은 설정이 있는 사진은 파일 목록에서도 '다시 분석 필요'(↻)로 보입니다. 그 값으로 분석하면 풀립니다.
  await page.click(seg('method-control', 'manual'));
  await flow.record('unsent_list');
  version = await flow.version();
  await page.focus(lib.sel('manual-input'));
  await page.keyboard.press('Enter');
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');
  await flow.record('unsent_sent');
  version = await flow.version();
  await page.click(lib.sel('settings-reset-button'));
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');

  // (R2-03) 이어 내보내기 앞의 다시 분석이 실패하면(최소 면적 -1), '…끝나면 이어서 내보냅니다.'라던 잠깐 알림을
  // 바로 거둡니다. 알림이 스스로 사라지는 3초를 기다리지 않고 봅니다.
  // 알림 글은 바뀔 때마다 적은 기록에서 봅니다. 잠깐 알림을 거둔 때는 화면 시계로 재고, 실패를 알린 바로 그 순간에
  // 함께 거뒀는지(그 앞 항목까지 알림이 보였는지)를 파이썬 시험이 봅니다(부하로 늦어져도 3초 타이머와 가를 수 있게).
  await flow.waitToastGone();
  flow.watch.expect(400, 'POST', /\/analyze$/);
  const takeChainTexts = await flow.watchTexts();
  await page.focus(lib.sel('min-area-input'));
  await page.keyboard.press('Control+a');
  await page.keyboard.insertText('-1');
  await page.keyboard.press('Control+s');
  await page.waitForSelector(errorOf('export-chain'), { timeout: lib.WAIT_MS });
  const chainTexts = await takeChainTexts();
  await flow.record('chain_failed', { texts: chainTexts, exportPosts: exportPosts.length, exportFolders: await foldersNow() });
  version = await flow.version();
  await page.click(lib.sel('settings-reset-button'));
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');

  // (D-03) 도구 막대의 '주의 N': 분리 의심 사진(주의 하나) → 오류 하나를 더함 → 키보드로 눌러 그 칸으로 감
  await lib.pastePath(page, 'path-input', scenes.suspect);
  await flow.waitPhoto(baseName(scenes.suspect));
  await page.click(lib.sel('split-toggle'));
  await analyze();
  await flow.record('counter_caution', null, true);
  await page.click(seg('method-control', 'manual'));
  await page.keyboard.press('Control+s');
  await page.waitForSelector(errorOf('export-unsent'), { timeout: lib.WAIT_MS });
  await page.mouse.move(2, 2);
  await flow.record('counter_both', { exportPosts: exportPosts.length }, true);
  await page.evaluate(() => {
    document.getElementById('inspector-panel').scrollTop = 0;
  });
  await page.focus(lib.sel('scale-chip'));
  await page.keyboard.press('Tab');                    // 축척 글 다음 Tab 자리가 '주의 N'입니다
  const counterRing = await flow.focusRing();
  // 글자색은 화면이 tokens.css 에서 푼 값과 견줍니다(이 파일에 색 값을 적지 않습니다)
  const counterStyle = await page.evaluate(() => {
    const probe = document.createElement('span');
    document.body.append(probe);
    const token = (name) => {
      probe.style.color = 'var(' + name + ')';
      return getComputedStyle(probe).color;
    };
    const colourOf = (id) => getComputedStyle(document.getElementById(id)).color;
    const out = {
      tag: document.getElementById('notice-counter').tagName,
      errorIsDanger: colourOf('notice-counter-error') === token('--danger'),
      cautionIsText: colourOf('notice-counter-caution') === token('--text'),
      labelWeight: getComputedStyle(document.querySelector('[id="notice-counter-caution"] .counter-label')).fontWeight,
      toolbarIsWhite: getComputedStyle(document.querySelector('.toolbar')).backgroundColor === token('--bg'),
    };
    probe.remove();
    return out;
  });
  await page.keyboard.press('Enter');
  const jumped = await noticePlace();
  report.steps.counter_jump = { ring: counterRing, style: counterStyle, place: jumped };

  // 좁은 창(1099 px): '주의 N'은 [설정] 버튼에 붙습니다. 오류가 있으면 '설정 · 오류 N', 오류 글을 닫으면 '설정 · 주의 N'
  const size = page.viewportSize();
  await page.setViewportSize({ width: 1099, height: size.height });
  await flow.settle();
  await flow.record('counter_narrow', null, true);
  await page.click(lib.sel('inspector-toggle'));
  const opened = await noticePlace();
  await page.click(errorOf('export-unsent') + ' .notice-close');
  await flow.record('counter_narrow_caution', { opened: opened });
  await page.keyboard.press('Escape');
  // 더 좁은 창(760, 600 px)에서도, 아주 좁은 창(420·400·380 px, 검증 V2-05)에서도 도구 막대와 쪽이 창 밖으로 넘치지 않습니다
  const widths = {};
  for (const width of [760, 600, 420, 400, 380]) {
    await page.setViewportSize({ width: width, height: 800 });
    await flow.settle();
    widths[width] = await page.evaluate(() => {
      const bar = document.querySelector('.toolbar');
      const toggle = document.getElementById('inspector-toggle');
      // (RC2-01) 축척 글 칸이 줄어도 '축척' 글이 칸 밖으로 나와 되돌리기 버튼 밑으로 들어가지 않습니다.
      // 칸 밖으로 나온 글은 칸이 자르므로(overflow) 보이는 오른쪽 끝은 칸의 오른쪽 끝입니다.
      const chip = document.getElementById('scale-chip');
      const label = document.getElementById('scale-chip-label');
      const undo = document.getElementById('undo-button');
      const box = (node) => node.getBoundingClientRect();
      const visibleRight = getComputedStyle(chip).overflowX === 'hidden'
        ? Math.min(box(label).right, box(chip).right) : box(label).right;
      return { toolbar: [bar.scrollWidth, bar.clientWidth],
               page: [document.documentElement.scrollWidth, document.documentElement.clientWidth],
               toggle: toggle.innerText.replace(/\s+/g, ' ').trim(),
               toggleFits: toggle.scrollWidth <= toggle.clientWidth + 1,
               chipOverflow: getComputedStyle(chip).overflowX,
               labelRight: Math.round(visibleRight * 10) / 10, undoLeft: Math.round(box(undo).left * 10) / 10,
               labelCut: Math.round((box(label).right - box(chip).right) * 10) / 10 };
    });
  }
  report.steps.counter_widths = widths;
  await page.setViewportSize(size);
  await flow.settle();
  version = await flow.version();
  await page.click(lib.sel('settings-reset-button'));
  await flow.waitNewVersion(version);
  await lib.waitStatus(page, 'analyzed');
  // 주의·알림이 없으면 [설정] 버튼의 글은 '설정'뿐입니다(넓은 창에서는 버튼이 숨어 있어 글만 읽습니다)
  await flow.record('counter_gone', {
    toggleRaw: await page.evaluate(() => document.getElementById('inspector-toggle').textContent),
  });

  // (U-09) 축척 없는 사진을 열어 분석하고 물체 하나를 뺍니다. mm 사진과 함께라 내보내기가 막힙니다.
  await lib.pastePath(page, 'path-input', scenes.noscale);
  await flow.waitPhoto(baseName(scenes.noscale));
  await analyze();
  version = await flow.version();
  await page.click(lib.sel('object-row-5'));
  await page.keyboard.press('Delete');
  await flow.waitNewVersion(version);
  await flow.waitToastGone();
  await page.click(lib.sel('export-button'));
  await page.waitForSelector(errorOf('export'), { timeout: lib.WAIT_MS });
  await flow.record('remove_blocked', { exportPosts: exportPosts.length });
  // 그 사진을 목록에서 뺍니다(마우스): X 는 올려야 보입니다. 지금 보는 사진을 뺐으므로 다음 사진으로 옮겨 갑니다.
  const row = fileRow(baseName(scenes.noscale));
  // 목록을 다시 그리는 사이(5초 물음 등)에 떨어진 마디를 읽으면 '' 가 나옵니다. 그때는 다시 올려 다시 읽습니다(재수정 6차: 흐름이
  // 한 번 '' 를 읽어 실패함. 화면의 동작이 아니라 읽는 때의 경쟁)
  const opacityOf = async (hover) => {
    for (let i = 0; i < 20; i += 1) {
      if (hover) {
        await page.hover(row + ' .file-item');
      }
      const value = await page.locator(row + ' .file-remove').evaluate((node) => (node.isConnected ? getComputedStyle(node).opacity : ''));
      if (value !== '') {
        return value;
      }
      await page.waitForTimeout(50);
    }
    return '';
  };
  await page.mouse.move(700, 20);
  const opacity = { away: await opacityOf(false) };
  opacity.over = await opacityOf(true);
  await page.click(row + ' .file-remove');
  await flow.waitToastWith('목록에서 뺐습니다.');
  await flow.waitPhoto(baseName(scenes.suspect));
  await flow.record('removed', { opacity: opacity });
  // 빼고 나면 내보내기가 풀립니다
  await page.click(lib.sel('export-button'));
  await flow.waitToastWith('내보냈습니다.');
  await flow.record('removed_export', { exportPosts: exportPosts.length, exportFolders: await foldersNow() });
  // 같은 경로를 다시 열면 분석과 뺀 물체가 돌아옵니다. 되돌리기 기록도 그대로입니다(Ctrl+Z 로 뺀 물체가 돌아옴).
  await flow.waitToastGone();
  await lib.pastePath(page, 'path-input', scenes.noscale);
  await flow.waitToastWith('다시 열었습니다.');
  const backToast = await page.evaluate(() => document.getElementById('toast-box').textContent);
  await flow.waitPhoto(baseName(scenes.noscale));
  await flow.record('restored', { backToast: backToast });
  version = await flow.version();
  await page.click(lib.sel('object-row-1'));
  await page.keyboard.press('Control+z');
  await flow.waitNewVersion(version);
  await flow.record('restored_undo');

  // (V2-02) 읽지 못한 파일을 고르면 그 파일의 읽기 오류가 보이고 도구 막대에 '오류 1'이 붙습니다. 그 파일을 목록에서
  // 빼면 오류 글과 '오류 N'도 함께 사라집니다(읽기에 실패한 사진은 지금 보는 사진이 아닙니다).
  await flow.waitToastGone();
  await lib.pastePath(page, 'path-input', config.broken);
  await page.waitForSelector(errorOf('load'), { timeout: lib.WAIT_MS });
  const brokenRow = fileRow(baseName(config.broken));
  // (V2-04) 읽지 못한 줄에 마우스를 올리면 상태 기호(읽지 못함)와 [목록에서 빼기] 버튼이 함께 보입니다. 둘의 그림이 달라야 합니다.
  await page.hover(brokenRow + ' .file-item');
  const marks = await page.locator(brokenRow).evaluate((node) => {
    const mask = (el) => (el ? getComputedStyle(el).maskImage || getComputedStyle(el).webkitMaskImage : null);
    const mark = node.querySelector('.file-mark');
    const button = node.querySelector('.file-remove');
    return { markClass: mark ? mark.className : null, markMask: mask(mark),
             removeMask: mask(button ? button.querySelector('.icon') : null),
             removeOpacity: button ? getComputedStyle(button).opacity : null };
  });
  await flow.record('broken_failed', { marks: marks });
  await page.click(brokenRow + ' .file-remove');
  await flow.waitToastWith('목록에서 뺐습니다.');
  await flow.record('broken_removed');

  // (V2-03) 분석이 도는 동안 Ctrl+S 를 눌렀는데 그 분석 작업이 오류로 끝나는 길: 사본을 읽은 뒤 원본을 다른 합성 사진으로
  // 덮어쓰고 분석합니다. 서버의 분석 작업은 '연 뒤에 바뀜'으로 끝나고, 화면은 내보내지 않고 그만둔 까닭을 알립니다.
  // 앞의 (R2-03)은 분석 '요청'이 400 으로 거절되는 길이고, 이것은 받아들여진 분석 '작업'이 오류로 끝나는 길입니다.
  const copy = config.finish.changing;
  await lib.pastePath(page, 'path-input', copy);
  await flow.waitPhoto(baseName(copy));
  await flow.waitToastGone();
  fs.copyFileSync(config.finish.replace_with, copy);
  await page.route(/\/api\/jobs\//, slow);
  await page.click(lib.sel('analyze-button'));
  await page.waitForFunction(() => document.body.dataset.analyzing === 'true', null, { timeout: lib.WAIT_MS });
  const takeFailTexts = await flow.watchTexts();        // 알림 글은 바뀔 때마다 적은 기록에서 봅니다
  await page.keyboard.press('Control+s');
  await page.waitForSelector(errorOf('analyze'), { timeout: lib.WAIT_MS });
  await page.waitForSelector(errorOf('export-chain'), { timeout: lib.WAIT_MS });
  const failTexts = await takeFailTexts();
  await page.unroute(/\/api\/jobs\//, slow);
  await flow.record('running_failed', { texts: failTexts, exportPosts: exportPosts.length, exportFolders: await foldersNow() });
  // 알림의 [다시 읽기]로 바뀐 사진을 읽고 분석합니다(축척 없는 합성 사진이라 px 입니다)
  await page.focus(errorOf('analyze') + ' .notice-action button');
  await page.keyboard.press('Enter');
  await lib.waitStatus(page, 'ready');
  await analyze();
  await flow.record('copy_analyzed', { exportPosts: exportPosts.length, exportFolders: await foldersNow() });

  // (V2-06) 분석한 사진을 목록에서 빼고, 원본을 또 다른 합성 사진으로 덮어쓴 뒤 같은 경로를 다시 엽니다. 서버는 그 번호로
  // 되살리지만 읽을 때 바뀐 것을 알아채 앞 분석을 지웁니다. 화면은 '되살렸습니다'가 아니라 '새로 읽었습니다'를 알립니다.
  // 잠깐 알림과 화면 낭독기 글은 바뀔 때마다 모두 적습니다(곧 다른 글로 바뀌어도 놓치지 않게).
  const copyRow = fileRow(baseName(copy));
  await page.hover(copyRow + ' .file-item');
  await page.click(copyRow + ' .file-remove');
  await flow.waitToastWith('목록에서 뺐습니다.');
  await flow.settle();
  await flow.waitToastGone();
  fs.copyFileSync(config.finish.restore_with, copy);
  await page.evaluate(() => {
    const box = document.getElementById('toast-box');
    const live = document.getElementById('live-status');
    window.plantimgSeen = { toasts: [], lives: [] };
    const seen = window.plantimgSeen;
    const add = (list, text) => {
      if (text && list[list.length - 1] !== text) {
        list.push(text);
      }
    };
    new MutationObserver(() => add(seen.toasts, box.hidden ? '' : box.textContent))
      .observe(box, { childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ['hidden'] });
    new MutationObserver(() => add(seen.lives, live.textContent))
      .observe(live, { childList: true, characterData: true, subtree: true });
  });
  await lib.pastePath(page, 'path-input', copy);
  await flow.waitPhoto(baseName(copy));
  await flow.record('reopened_changed', { seen: await page.evaluate(() => window.plantimgSeen) });
  report.done.push('finish');
}

async function main() {
  const config = readConfig();
  const playwright = lib.loadPlaywright();
  const report = { started: new Date().toISOString(), steps: {}, done: [], error: null, watch: {}, seconds: 0 };
  const startedAt = Date.now();
  const write = () => {
    report.seconds = (Date.now() - startedAt) / 1000;
    fs.writeFileSync(args.report, JSON.stringify(report, null, 1), 'utf8');
  };
  if (!playwright) {
    report.error = { flow: '', step: '', message: 'playwright 를 불러오지 못했습니다.' };
    write();
    process.exit(3);
  }
  if (config.shots) {
    fs.mkdirSync(config.shots, { recursive: true });
  }
  const browser = await playwright.chromium.launch();
  try {
    const plans = [['main', config.main, mainFlow], ['second', config.second, secondFlow]];
    if (config.detail) {
      plans.push(['detail', config.detail, detailFlow]);
    }
    if (config.batch) {
      plans.push(['batch', config.batch, batchFlow]);
    }
    if (config.finish) {
      plans.push(['finish', config.finish, finishFlow]);
    }
    const only = typeof args.only === 'string' ? args.only.split(',').map((text) => text.trim()) : null;
    for (const [name, server, run] of plans) {
      if (only && only.indexOf(name) < 0) {
        continue;
      }
      const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1,
                                                 locale: 'ko-KR', colorScheme: 'light' });
      const page = await context.newPage();
      const watch = new lib.Watch(page, server.url);
      const flow = new Flow(name, page, watch, report, config.shots || null);
      const began = Date.now();
      try {
        await run(flow, config);
      } catch (e) {
        report.error = report.error || { flow: name, step: flow.step, message: String((e && e.stack) || e) };
        if (config.shots) {
          await page.screenshot({ path: path.join(config.shots, 'error_' + name + '.png') }).catch(() => {});
        }
      }
      report.watch[name] = Object.assign(watch.summary(), { seconds: (Date.now() - began) / 1000 });
      await context.close();
    }
  } finally {
    await browser.close().catch(() => {});
    write();
  }
  process.exit(report.error ? 1 : 0);
}

main().catch((e) => {
  process.stderr.write(String((e && e.stack) || e) + '\n');
  process.exit(1);
});
