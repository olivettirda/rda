/* 카메라 사진의 'EXIF 후보' 줄(Phase 9b F1)의 화면 흐름입니다. tests/integration/test_app_exif_camera_e2e.py 가 부릅니다.
   이 파일은 화면을 움직이고 본 것을 적기만 합니다. 맞는지 틀린지는 파이썬 시험이 판단합니다.
   기존 흐름(tools/phase9_paper_e2e.js 등)과 따로 둡니다. 그 흐름들의 시간 상한을 건드리지 않으려는 것입니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase9b_exif_camera_e2e.js --config <설정.json> --report <보고.json>
   설정(JSON)
     url      서버 주소
     folder   사진 폴더(합성 사진입니다)
     camera   카메라 EXIF(제조사·모델·촬영 정보·dpi)가 든 JPEG 이름
     scanner  스캐너처럼 EXIF 에 dpi 만(촬영 정보 없음) 든 JPEG 이름
     count    폴더의 사진 장수
     shots    화면 그림을 둘 폴더(없으면 찍지 않음)
   하는 일
     폴더 열기 → 카메라 사진(접힌 'EXIF 후보 … · 카메라 값') → 1100 × 700·1440 × 900, 밝은·어두운 화면에서 축척 칸의
     디자인 점검(접힘·펼침) → 펼침 → [이 값 쓰기] → '주의' → 스캐너 사진(예전 줄) → 카메라 사진으로 돌아와 [축척 없이 쓰기(px)]
   보고(JSON)
     steps   {단계 이름: 그때 화면에서 읽은 것}
     layout  {'<가로>x<세로>_<밝기>_<접힘|펼침>': 축척 칸의 자리와 디자인 점검(tools/phase4_lib.js designAudit)의 문제 목록}
     error   멈춘 곳과 까닭(없으면 null)
     watch   콘솔 오류·경고, 실패한 요청, 서버 밖으로 나간 요청(tools/phase4_lib.js 의 Watch)
     seconds 걸린 시간 */
'use strict';

const fs = require('fs');
const path = require('path');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const sel = lib.sel;
const SIZES = [[1100, 700], [1440, 900]];

function readConfig() {
  if (!args.config || !args.report) {
    process.stderr.write('쓰는 법: node tools/phase9b_exif_camera_e2e.js --config <설정.json> --report <보고.json>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
}

/** 축척 칸의 EXIF 후보 줄·접는 칸·주의를 읽고, 서버가 보는 지금 사진의 축척을 함께 적습니다. */
async function read(page) {
  return page.evaluate(async () => {
    const byId = (id) => document.getElementById(id);
    // 닫힌 <details> 안의 요소는 Chromium 이 자리(getClientRects)를 남겨 두므로 checkVisibility 로도 봅니다
    const shown = (node) => Boolean(node) && !node.hidden && node.getClientRects().length > 0
      && (typeof node.checkVisibility !== 'function' || node.checkVisibility());
    const txt = (id) => (shown(byId(id)) ? byId(id).innerText.replace(/\s+/g, ' ').trim() : '');
    const app = window.PlantimgApp.getState();
    let scale = null;
    if (app.currentId) {
      const got = await (await fetch('/api/images/' + encodeURIComponent(app.currentId), { cache: 'no-store' })).json();
      const file = got.scale.file || {};
      scale = {
        from: got.scale.from, mm_per_px: got.scale.mm_per_px,
        camera: 'exif_camera' in file ? file.exif_camera : null,       // 카메라가 아니면 서버 값에 키가 없습니다
        exif: got.scale.file ? got.scale.file.exif_dpi : null, warnings: got.scale_warnings.map((w) => w.code),
        name: got.name,
      };
    }
    const row = byId('scale-exif-box');
    const fold = byId('scale-exif-camera-box');
    const button = byId('scale-exif-button');
    const notices = Array.from(byId('scale-warnings').querySelectorAll('.notice')).map((n) => ({
      code: n.dataset.code, kind: n.dataset.kind, text: n.innerText.replace(/\s+/g, ' ').trim(),
    }));
    return {
      rowParent: row.parentElement ? row.parentElement.id : null,
      rowShown: shown(row),
      foldShown: shown(fold),
      foldOpen: fold.open,
      summary: txt('scale-exif-camera-line'),
      note: byId('scale-exif-camera-note').textContent,
      noteShown: shown(byId('scale-exif-camera-note')),
      line: txt('scale-exif-line'),
      buttonShown: shown(button),
      buttonText: button.textContent.trim(),
      source: txt('scale-source'),
      notices: notices,
      scale: scale,
    };
  });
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
  await lib.waitTiles(page);
  await lib.settle(page, watch);
  return id;
}

/** 축척 출처 글이 바뀔 때까지 기다립니다(서버가 받고 화면이 다시 그림). */
async function waitSource(page, watch, want) {
  await page.waitForFunction((w) => {
    const node = document.getElementById('scale-source');
    return node && node.textContent.indexOf(w) >= 0 && window.PlantimgApp.getState().busy.length === 0;
  }, want, { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
}

/** 축척 칸(EXIF 후보 줄·접는 칸)의 자리와 디자인 점검의 문제 목록. */
async function layout(page) {
  await page.evaluate(() => {
    document.getElementById('scale-section').scrollIntoView({ block: 'start' });
  });
  await page.waitForTimeout(200);
  const boxes = await page.evaluate(() => {
    const rect = (node) => {
      const r = node.getBoundingClientRect();
      return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height };
    };
    const byId = (id) => document.getElementById(id);
    const button = byId('scale-exif-button');
    const visible = button.getClientRects().length > 0 && button.checkVisibility();
    const style = getComputedStyle(button);
    // 견줄 단추: 같은 축척 칸의 채우지 않은 단추 [자로 정하기](사진을 띄운 동안 누를 수 있음. dpi 줄 [적용]은 빈 칸이면 잠김)
    const plainStyle = getComputedStyle(byId('scale-ruler-button'));
    return {
      section: rect(byId('scale-section')),
      fold: rect(byId('scale-exif-camera-box')),
      summary: rect(byId('scale-exif-camera-line')),
      button: visible ? rect(button) : null,
      summaryFits: byId('scale-exif-camera-line').scrollWidth <= byId('scale-exif-camera-line').clientWidth + 1,
      buttonLook: { bg: style.backgroundColor, color: style.color, border: style.borderColor, font: style.fontFamily,
        size: style.fontSize },
      plainButtonLook: { bg: plainStyle.backgroundColor, color: plainStyle.color, border: plainStyle.borderColor,
        font: plainStyle.fontFamily, size: plainStyle.fontSize },
    };
  });
  const audit = await lib.designAudit(page);
  boxes.problems = lib.auditProblems(audit);
  return boxes;
}

async function shot(page, config, name) {
  if (!config.shots) {
    return;
  }
  fs.mkdirSync(config.shots, { recursive: true });
  const box = await page.evaluate(() => {
    const r = document.getElementById('inspector-panel').getBoundingClientRect();
    return { x: Math.max(0, r.left), y: Math.max(0, r.top), width: r.width, height: Math.min(r.height, 520) };
  });
  await page.screenshot({ path: path.join(config.shots, name + '.png'), clip: box });
}

async function setOpen(page, open) {
  const now = await page.evaluate(() => document.getElementById('scale-exif-camera-box').open);
  if (now !== open) {
    await page.click(sel('scale-exif-camera-line'));
    await page.waitForFunction((want) => document.getElementById('scale-exif-camera-box').open === want, open,
      { timeout: 10000 });
  }
}

async function flow(page, watch, report, config) {
  const record = async (name) => {
    await lib.settle(page, watch);
    report.steps[name] = await read(page);
  };
  // 1) 폴더를 열고 카메라 사진: 'EXIF 후보 … · 카메라 값'이 접혀 있고 [이 값 쓰기]는 보이지 않습니다
  await lib.pastePath(page, 'empty-path-input', config.folder);
  await page.waitForFunction((n) => document.querySelectorAll('#file-list .file-item').length >= n, config.count,
    { timeout: 30000 });
  await lib.settle(page, watch);
  await clickFile(page, watch, config.camera);
  await record('camera_opened');

  // 2) 창 크기·밝기마다 축척 칸의 디자인 점검(접힘·펼침)
  for (const scheme of ['light', 'dark']) {
    await page.emulateMedia({ colorScheme: scheme });
    for (const [w, h] of SIZES) {
      await page.setViewportSize({ width: w, height: h });
      await page.waitForTimeout(300);
      await lib.settle(page, watch);
      for (const open of [false, true]) {
        await setOpen(page, open);
        await lib.settle(page, watch);
        const key = w + 'x' + h + '_' + scheme + '_' + (open ? '펼침' : '접힘');
        report.layout[key] = await layout(page);
        await shot(page, config, 'p9b_F1_카메라_EXIF_후보_' + key);
      }
    }
  }
  await page.emulateMedia({ colorScheme: 'light' });
  await page.setViewportSize({ width: 1440, height: 900 });
  await setOpen(page, false);
  await lib.settle(page, watch);

  // 3) 펼치면 까닭과 [이 값 쓰기]가 보입니다
  await setOpen(page, true);
  await record('camera_open');

  // 4) [이 값 쓰기]: 카메라가 적은 dpi 를 축척으로 쓰는 동안 '주의'
  await page.click(sel('scale-exif-button'));
  await waitSource(page, watch, 'EXIF');
  await record('camera_used');
  await shot(page, config, 'p9b_F1_카메라_EXIF_사용_주의');

  // 5) 스캐너처럼 EXIF 에 dpi 만 든 사진: 예전 줄(본디 자리, 단추가 바로 보임)
  await clickFile(page, watch, config.scanner);
  await record('scanner');
  await shot(page, config, 'p9b_F1_스캐너_EXIF_후보');

  // 6) 카메라 사진으로 돌아와 [축척 없이 쓰기(px)]: 다시 접힌 후보가 보이고 주의는 없어집니다
  await clickFile(page, watch, config.camera);
  await record('camera_back');
  await page.click(sel('scale-none-button'));
  await waitSource(page, watch, '없음');
  await record('camera_none');
}

async function main() {
  const config = readConfig();
  const report = { steps: {}, layout: {}, error: null, watch: null, seconds: null };
  const started = Date.now();
  const pw = lib.loadPlaywright();
  if (!pw) {
    report.error = { after: null, message: 'Playwright 를 불러오지 못했습니다' };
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
    } finally {
      report.watch = watch.summary();
      await context.close();
    }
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
