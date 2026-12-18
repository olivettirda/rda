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
     열기 → 분석 → [SG](마우스) → 사진 위 선의 픽셀(가로 길이 선·세로 폭 선, 화면 배율 200 %) → 윤곽 끄기(물체를 골라도 선 없음)
     → 내가 뺀 물체 → 800 % 에서 선 끝의 픽셀 → 키보드로 정의 옮기기 → SG 표 정렬 → 고른 물체(잴 수 있는 것·잴 수 없는 것)
     → 까락·지경 제거 세기 4 → 정사각형 → 잘못된 세기 → [기본값 쓰기] → 세기 0 에서 정사각형
     → 앞 분석이 끝나는 때와 겹친 입력(세기, 최소 면적) → SG 로 내보내기 → Feret 으로 내보내기
     → 세기를 고치자마자 Ctrl+S(이어 내보내기)
     → 축척(dpi)을 바꿔 다시 분석하는 때와 겹친 설정 변경(세기, 최소 면적, 바로 앞에 친 세기, 수동 값)
     → [수동 값]만 골라 둔 채 축척을 바꿈(고름이 남고 기다리는 표시가 그대로) → 그 채로 다른 창이 축척을 바꿔 넣음
       (고름이 남음) → 설정을 보낸 바로 뒤 축척을 바꿈(보낸 변경은 작업이 끝나면 지워짐)
     → 축척 요청의 답이 늦게 오는 동안 모양 단추를 누름(서버가 받은 변경이 '보내지 않은 설정'으로 남지 않음)
     → 모양 단추를 누른 바로 뒤 다른 창이 축척을 바꿔 넣은 작업이 화면이 알기 전에 끝남(같음. 끝나면 축척을 되돌림)
     → 모양 단추의 분석 요청과 dpi 의 축척 요청이 함께 가는 중에 화면이 축척 답을 먼저 받음(같음. 재확인 RCK-01. 축척을
       되돌리는 것은 이 단계 뒤입니다)
     → 축척 없는 사진 → 낮은 창(1100 × 720)의 쪽 넘침 → 좁은 창(480 px)의 SG 안내 줄
     → 화면 배율 200 %(기기 픽셀 2배)에서 선의 픽셀
   칸에 값을 넣을 때는 page.fill 로 한 번에 넣습니다(SG 화면 재수정 VT-06: 한 글자씩 치면 '16' 의 '1' 처럼 중간 값이
   글자 사이의 시간에 따라 분석될 수 있었습니다).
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
    const note = byId('definition-note');
    // 눈에 보이는 안내 줄 글: 눈에만 숨긴 토막(clip-path)을 뺀 글(좁은 창, SG 화면 재수정 UX-08)
    const visible = (node) => {
      let out = '';
      for (const c of node.childNodes) {
        if (c.nodeType === 3) {
          out += c.textContent;
        } else if (c.nodeType === 1) {
          const cs = getComputedStyle(c);
          if (cs.display !== 'none' && (!cs.clipPath || cs.clipPath === 'none')) {
            out += visible(c);
          }
        }
      }
      return out;
    };
    const selectedNote = byId('selected-box').querySelector('p.note');
    return {
      defs: Array.from(document.querySelectorAll('[id="definition-control"] .seg')).map((b) => ({
        value: b.dataset.value, text: b.textContent, title: b.title, checked: b.getAttribute('aria-checked'),
        tab: b.tabIndex })),
      defNote: txt('definition-note'),
      defNoteTitle: note.title,
      // 숨긴 뒤에도 남은 글이 있는지(정의 단추의 aria-describedby 가 가리킵니다. SG 화면 재수정 UX-06)
      defNoteRaw: note.textContent,
      defNoteVisible: shown(note) ? visible(note).replace(/\s+/g, ' ').trim() : '',
      // 안내 줄이 차지한 줄 수(높이 ÷ 줄 높이)
      defNoteLines: shown(note) ? Math.round(note.getBoundingClientRect().height
        / parseFloat(getComputedStyle(note).lineHeight)) : 0,
      live: byId('live-status').textContent,
      summaryNote: txt('summary-sg-note'),
      selectedNote: selectedNote && shown(selectedNote) ? selectedNote.innerText.replace(/\s+/g, ' ').trim() : '',
      tableHeight: Math.round(byId('table-scroll').getBoundingClientRect().height),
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
      columns: r.columns, summary: r.summary, thin: r.thin, settings: r.settings, scale: r.scale,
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

/** 세기 칸과 최소 면적 칸의 오른쪽 끝(CSS px)과 두 단위 자리의 글(SG 화면 재수정 2차 RC-03). 세기 칸의 단위 자리는
    글 없이 최소 면적 단위와 같은 폭을 남겨 두 칸의 오른쪽 끝이 맞아야 합니다. */
async function fieldEdges(page) {
  return page.evaluate(() => {
    const right = (id) => document.getElementById(id).getBoundingClientRect().right;
    return { thin: right('thin-input'), minArea: right('min-area-input'),
             thinUnit: document.getElementById('thin-unit').textContent,
             minAreaUnit: document.getElementById('min-area-unit').textContent };
  });
}

/** 칸에 글을 한 번에 넣습니다(입력 사건 하나). 한 글자씩 치면 글자 사이의 시간에 따라 중간 값('16' 의 '1')이
    분석될 수 있어, 시험이 키 속도에 기대게 됩니다(SG 화면 재수정 VT-06). 포커스는 그 칸에 남습니다. */
async function fillField(page, id, text) {
  await page.fill(sel(id), text);
}

async function typeThin(page, text) {
  await fillField(page, 'thin-input', text);
}

/** 800 % 에서 길이 선 왼쪽 끝 둘레의 픽셀 한 줄(선의 가운데 줄)을 읽습니다(SG 화면 재수정 VT-05).
    선 끝은 자르듯(butt) 긋습니다. 그래서 물체 경계의 윤곽 흰 선과 선 끝 사이에 투명한 픽셀이 남습니다. 둥근 끝이면
    검은 띠 굵기의 절반만큼 선이 경계 쪽으로 늘어 그 틈이 줄어듭니다. 왼쪽 끝이 화면 안에 오도록 사진 보기의
    화살표 키(한 번에 64 px)로 옮깁니다. 돌려주는 값: {zoom, dpr, edge: 경계의 기기 픽셀 x, end: 선 끝(맞추기 전)의
    기기 픽셀 x, start: 첫 픽셀의 x, list: [[r, g, b, a] …]} */
async function lineEnd(page, obj) {
  const left = obj.L[0][0] <= obj.L[1][0] ? obj.L[0] : obj.L[1];
  const y = left[1] + 0.5;
  await lib.showObject(page, obj.label, 8);
  const screenX = () => page.evaluate(([ix, iy]) => window.PlantimgApp.getViewer().imageToScreen(ix, iy)[0], [left[0], y]);
  let sx = await screenX();
  if (sx < 128) {
    await page.focus(sel('photo-view'));
    for (let i = 0; i < Math.ceil((128 - sx) / 64); i += 1) {
      await page.keyboard.press('ArrowLeft');
    }
    await lib.waitViewerIdle(page);
    sx = await screenX();
  }
  if (sx < 16) {
    throw new Error('길이 선 왼쪽 끝을 화면 안에 두지 못했습니다: ' + sx);
  }
  await lib.waitViewerIdle(page);
  return page.evaluate(([x, iy, half]) => {
    const viewer = window.PlantimgApp.getViewer();
    const st = viewer.getState();
    const dpr = st.devicePixelRatio;
    const edge = viewer.imageToScreen(x, iy)[0] * dpr;
    const end = viewer.imageToScreen(x + 0.5, iy)[0] * dpr;
    const row = Math.floor(viewer.imageToScreen(x, iy)[1] * dpr);
    const canvas = document.getElementById('photo-view').querySelector('canvas[data-layer="overlay"]');
    const start = Math.round(edge) - half;
    const copy = document.createElement('canvas');
    copy.width = 4 * half;
    copy.height = 1;
    const ctx = copy.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(canvas, start, row, 4 * half, 1, 0, 0, 4 * half, 1);
    const data = ctx.getImageData(0, 0, 4 * half, 1).data;
    const list = [];
    for (let i = 0; i < 4 * half; i += 1) {
      list.push([data[4 * i], data[4 * i + 1], data[4 * i + 2], data[4 * i + 3]]);
    }
    return { zoom: st.zoom, dpr: dpr, edge: edge, end: end, row: row, start: start, list: list };
  }, [left[0], y, 4]);
}

/** 앞 분석이 끝나는 때와 새 값을 치는 때가 겹쳐도 마지막에 친 값으로 다시 분석하는지 봅니다(SG 화면 재수정 V-FUNC-01).
    첫 값 + Enter 로 분석을 보낸 뒤, 화면이 그 작업이 끝났음을 알기 전에(작업을 묻는 응답을 잡아 둡니다) 둘째 값을 넣습니다
    (Enter 없음, 0.5초 기다림). 그다음 잡아 둔 응답을 풀어 앞 분석이 끝났다고 알리고, 이어지는 분석이 끝나기를 기다립니다.
    고치기 전에는 앞 분석이 끝날 때 둘째 값까지 '보낸 값'으로 여겨 지워, 둘째 요청에 설정이 없었습니다.
    돌려주는 값: {bodies: 분석 요청의 본문들, versions: 두 요청의 응답 판 번호} */
async function raceStep(page, watch, config, field, first, second) {
  const bodies = [];
  const isAnalyze = (request) => request.method() === 'POST' && /\/api\/images\/[^/]+\/analyze$/.test(new URL(request.url()).pathname);
  const onRequest = (request) => {
    if (isAnalyze(request)) {
      bodies.push(request.postDataJSON());
    }
  };
  let release = null;
  const gate = new Promise((resolve) => { release = resolve; });
  const hold = async (route) => {
    await gate;
    await route.continue();
  };
  const versions = [];
  page.on('request', onRequest);
  await page.route('**/api/jobs/**', hold);
  try {
    const firstPost = page.waitForResponse((r) => isAnalyze(r.request()), { timeout: lib.WAIT_MS });
    await fillField(page, field, first);
    await page.keyboard.press('Enter');
    const answer = await (await firstPost).json();
    versions.push(answer.version);
    // 서버에서 그 작업이 끝날 때까지 기다립니다(화면은 작업을 묻는 응답이 잡혀 있어 아직 모릅니다). page.request 는
    // 이 창의 쿠키를 함께 쓰고 page.route 에 걸리지 않습니다.
    const jobUrl = new URL('/api/jobs/' + encodeURIComponent(answer.job_id), config.url).toString();
    for (let i = 0; ; i += 1) {
      const view = await (await page.request.get(jobUrl)).json();
      if (view.status === 'done') {
        break;
      }
      if (i > 300 || view.status === 'error' || view.status === 'superseded') {
        throw new Error('앞 분석이 끝나지 않았습니다: ' + JSON.stringify(view).slice(0, 200));
      }
      await page.waitForTimeout(50);
    }
    const secondPost = page.waitForResponse((r) => isAnalyze(r.request()) && bodies.length >= 2, { timeout: lib.WAIT_MS });
    await fillField(page, field, second);
    release();
    const again = await (await secondPost).json();
    versions.push(again.version);
  } finally {
    release();
    await page.unroute('**/api/jobs/**', hold);
    page.off('request', onRequest);
  }
  await page.waitForFunction((v) => Number(document.body.dataset.version || 0) >= v
    && document.body.dataset.status === 'analyzed' && document.body.dataset.analyzing !== 'true', versions[1],
  { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  // 칸을 떠나면 보인 값(서버가 쓴 값)으로 되돌립니다. 그 값이 둘째 값이어야 합니다
  await page.evaluate(() => document.activeElement && document.activeElement.blur());
  await lib.settle(page, watch);
  return { bodies: bodies, versions: versions };
}

// 숫자 칸의 기다림(app.js NUMBER_WAIT_MS). 아래 holdNumberWait 가 이 길이의 타이머만 붙잡습니다. app.js 의 값이 바뀌면
// 붙잡은 수(held)가 0 이 되어 파이썬 시험이 알아챕니다.
const NUMBER_WAIT_MS = 500;

/** 숫자 칸의 0.5초 기다림(setTimeout(…, NUMBER_WAIT_MS))을 붙잡아 둡니다. releaseNumberWait 를 부를 때 한꺼번에 끝냅니다.
    기다림이 끝나는 때를 시험이 정해, 시간에 기대지 않고 '다른 분석 작업이 먼저 끝난 뒤 기다림이 끝나는' 순서를
    만듭니다(SG 화면 재수정 2차 RC-01). 화면과 사진 보기의 다른 타이머는 이 길이를 쓰지 않습니다. */
async function holdNumberWait(page) {
  await page.evaluate((ms) => {
    if (window.__plantimgNumberWait) {
      return;
    }
    const realSet = window.setTimeout;
    const realClear = window.clearTimeout;
    const held = new Map();
    let next = -1;
    window.__plantimgNumberWait = { realSet: realSet, realClear: realClear, held: held };
    window.setTimeout = function (fn, delay, ...rest) {
      if (delay === ms && typeof fn === 'function') {
        const id = next;
        next -= 1;
        held.set(id, () => fn(...rest));
        return id;
      }
      return realSet.call(window, fn, delay, ...rest);
    };
    window.clearTimeout = function (id) {
      if (held.has(id)) {
        held.delete(id);
        return undefined;
      }
      return realClear.call(window, id);
    };
  }, NUMBER_WAIT_MS);
}

/** 붙잡아 둔 기다림을 지금 끝내고 타이머를 원래대로 돌립니다. 돌려주는 값: 끝낸 기다림의 수(그사이 취소된 것은 빼고) */
async function releaseNumberWait(page) {
  return page.evaluate(() => {
    const hold = window.__plantimgNumberWait;
    if (!hold) {
      return 0;
    }
    window.setTimeout = hold.realSet;
    window.clearTimeout = hold.realClear;
    delete window.__plantimgNumberWait;
    const fns = Array.from(hold.held.values());
    hold.held.clear();
    fns.forEach((fn) => fn());
    return fns.length;
  });
}

/** 서버에서 그 작업이 끝날 때까지 기다립니다. page.request 는 이 창의 쿠키를 함께 쓰고 page.route 에 걸리지 않습니다. */
async function waitServerJob(page, config, jobId) {
  const jobUrl = new URL('/api/jobs/' + encodeURIComponent(jobId), config.url).toString();
  for (let i = 0; ; i += 1) {
    const view = await (await page.request.get(jobUrl)).json();
    if (view.status === 'done') {
      return;
    }
    if (i > 300 || view.status === 'error' || view.status === 'superseded') {
      throw new Error('축척 다시 분석이 끝나지 않았습니다: ' + JSON.stringify(view).slice(0, 200));
    }
    await page.waitForTimeout(50);
  }
}

/** 축척(dpi)을 바꿔 서버가 다시 분석하는 때와 설정 변경이 겹쳐도, 바꾼 설정을 버리지 않는지 봅니다(SG 화면 재수정 2차
    RC-01). 고치기 전에는 축척 작업이 끝날 때 보낼 설정을 조건 없이 지워, 이어진 분석 요청에 설정이 없었습니다.
    mode
      'after'  dpi + Enter 로 축척을 바꾸고, 화면이 그 작업이 끝났음을 알기 전에(작업을 묻는 응답을 잡아 둠) 칸에 값을
               넣습니다(Enter 없음). 응답을 풀어 작업이 끝났다고 알리고 화면이 가라앉은 뒤에 0.5초 기다림을 끝냅니다.
      'before' 칸에 값을 넣고(0.5초 기다림은 붙잡아 둠) 바로 dpi + Enter. 화면이 축척 작업이 끝났음을 안 뒤에 기다림을
               끝냅니다(작은 사진처럼 다시 분석이 0.5초 안에 끝나는 경우).
      'manual' 'after' 와 같되 칸 대신 [수동 값]을 고릅니다(0.5초 기다림 없이 값을 기다리는 변경. 다시 분석하지 않음).
    돌려주는 값: {mode, put: PUT 답, bodies: 이 단계에서 보낸 분석 요청의 본문들, beforeRelease: 기다림을 끝내기 전에 나간
    분석 요청 수, held: 끝낸 기다림 수, field: 칸을 떠난 뒤의 칸 값, method: 골라진 임계값 방법, manualHidden} */
async function scaleRaceStep(page, watch, config, mode, dpi, field, value) {
  const bodies = [];
  const isAnalyze = (request) => request.method() === 'POST' && /\/api\/images\/[^/]+\/analyze$/.test(new URL(request.url()).pathname);
  const isScale = (request) => request.method() === 'PUT' && /\/api\/images\/[^/]+\/scale$/.test(new URL(request.url()).pathname);
  const onRequest = (request) => {
    if (isAnalyze(request)) {
      bodies.push(request.postDataJSON());
    }
  };
  let release = null;
  const gate = new Promise((resolve) => { release = resolve; });
  const hold = async (route) => {
    await gate;
    await route.continue();
  };
  const held = mode !== 'before';
  const out = { mode: mode, bodies: bodies };
  page.on('request', onRequest);
  await holdNumberWait(page);
  if (held) {
    await page.route('**/api/jobs/**', hold);
  }
  try {
    if (mode === 'before') {
      await fillField(page, field, value);
    }
    const putAnswer = page.waitForResponse((r) => isScale(r.request()), { timeout: lib.WAIT_MS });
    await fillField(page, 'dpi-input', dpi);
    await page.keyboard.press('Enter');
    const answer = await (await putAnswer).json();
    out.put = { version: answer.version, job: Boolean(answer.job_id) };
    if (!answer.job_id) {
      throw new Error('축척을 바꿨는데 다시 분석 작업이 없습니다');
    }
    await waitServerJob(page, config, answer.job_id);
    if (mode === 'after') {
      await fillField(page, field, value);
    } else if (mode === 'manual') {
      await page.click(seg('method-control', 'manual'));
    }
    release();
    // 화면이 축척 작업이 끝났음을 알고 사진 정보·결과를 다시 받을 때까지 기다립니다(보낼 설정을 지울지 이때 정합니다)
    await lib.settle(page, watch);
    out.beforeRelease = bodies.length;
    const next = mode === 'manual' ? null
      : page.waitForResponse((r) => isAnalyze(r.request()), { timeout: lib.WAIT_MS });
    out.held = await releaseNumberWait(page);
    if (next) {
      const again = await (await next).json();
      out.version = again.version;
      await page.waitForFunction((v) => Number(document.body.dataset.version || 0) >= v
        && document.body.dataset.status === 'analyzed' && document.body.dataset.analyzing !== 'true', again.version,
      { timeout: lib.WAIT_MS });
    }
  } finally {
    release();
    await releaseNumberWait(page);
    if (held) {
      await page.unroute('**/api/jobs/**', hold);
    }
    page.off('request', onRequest);
  }
  await lib.settle(page, watch);
  // 칸을 떠나면 보인 값(서버가 쓴 값)으로 되돌립니다. 그 값이 넣은 값이어야 합니다
  await page.evaluate(() => document.activeElement && document.activeElement.blur());
  await lib.settle(page, watch);
  out.field = field ? await page.evaluate((id) => document.getElementById(id).value, field) : null;
  out.method = await page.evaluate(() => {
    const on = document.querySelector('#method-control .seg[aria-checked="true"]');
    return on ? on.dataset.value : null;
  });
  out.manualHidden = await page.evaluate(() => document.getElementById('manual-row').hidden);
  return out;
}

/** 보내지 않은 설정을 기다리는 표시(사용자가 보는 것)를 읽습니다: 임계값 방법 단추, 수동 값 칸(보이는지, 미리 채운 값,
    칸 아래 글), 주 버튼, 표가 흐린지와 표 위의 글, 파일 목록의 상태 표시, 내보내기를 막은 글. 축척을 바꾸기 전과 뒤에
    같은지 견주려고 읽습니다(RC2-01). */
async function waitingLook(page) {
  const snap = await lib.snapshot(page);
  const current = snap.files.find((f) => f.current) || {};
  return {
    method: snap.method,
    manualHidden: await page.evaluate(() => document.getElementById('manual-row').hidden),
    manualValue: snap.manualValue, manualPending: snap.manualPending,
    primary: snap.primary, tableDimmed: snap.tableDimmed, tableCount: snap.tableCount,
    fileShown: current.shown, fileWords: current.words,
    unsent: snap.notices.filter((n) => n.source === 'export-unsent').map((n) => n.text),
  };
}

/** 이 단계에서 화면이 보낸 요청을 셉니다: 분석 요청의 본문들(bodies), 내보내기 요청 수(exports), 작업을 물은 번호들(jobs).
    돌려주는 값: {bodies, counts, stop()} */
function watchRequests(page) {
  const bodies = [];
  const counts = { exports: 0, jobs: [] };
  const onRequest = (request) => {
    const pathname = new URL(request.url()).pathname;
    if (request.method() === 'POST' && /\/api\/images\/[^/]+\/analyze$/.test(pathname)) {
      bodies.push(request.postDataJSON());
    } else if (request.method() === 'POST' && /\/api\/export$/.test(pathname)) {
      counts.exports += 1;
    } else if (request.method() === 'GET' && /\/api\/jobs\/[^/]+$/.test(pathname)) {
      counts.jobs.push(decodeURIComponent(pathname.replace(/^.*\//, '')));
    }
  };
  page.on('request', onRequest);
  return { bodies: bodies, counts: counts, stop: () => page.off('request', onRequest) };
}

const isScalePut = (request) => request.method() === 'PUT'
  && /\/api\/images\/[^/]+\/scale$/.test(new URL(request.url()).pathname);
const isAnalyzePost = (request) => request.method() === 'POST'
  && /\/api\/images\/[^/]+\/analyze$/.test(new URL(request.url()).pathname);

/** 서버가 아는 지금 사진의 판 번호(화면을 거치지 않음) */
async function serverVersion(page, config) {
  const id = await page.evaluate(() => window.PlantimgApp.getState().currentId);
  const url = new URL('/api/images/' + encodeURIComponent(id), config.url).toString();
  return (await (await page.request.get(url)).json()).version;
}

/** 화면이 그 판 번호까지 따라오고 분석 작업을 다 따라갈 때까지 기다립니다. */
async function waitVersion(page, watch, target) {
  await page.waitForFunction((v) => Number(document.body.dataset.version || 0) >= v
    && document.body.dataset.status === 'analyzed' && document.body.dataset.analyzing !== 'true', target,
  { timeout: lib.WAIT_MS });
  await lib.settle(page, watch);
  await page.evaluate(() => document.activeElement && document.activeElement.blur());
  await lib.settle(page, watch);
}

/** [수동 값]만 골라 둔 채(값은 아직 정하지 않음. 다시 분석하지 않고 값을 기다림) 축척(dpi)을 바꿉니다(RC2-01).
    고치기 전에는 축척을 바꾸기 앞에 고른 [수동 값]이 축척 작업이 끝날 때 말없이 'Otsu'로 돌아갔습니다(작업이 도는 동안
    고르면 남았습니다. 위 scaleRaceStep 의 'manual'). 앞 단계에서 고른 [수동 값]이 남아 있으면 그대로 두고, 아니면 여기서
    고릅니다(골라진 단추를 다시 누르면 아무 일도 없습니다). 축척 작업이 끝난 뒤 기다리는 표시가 바꾸기 전과 같은지 보려고
    앞뒤에서 같은 것을 읽고, 끝으로 내보내기를 눌러 보내지 않은 설정 때문에 막히는지 봅니다.
    돌려주는 값: {put: PUT 답, before·after·exportTried: waitingLook, bodies: 분석 요청의 본문들, exports: 내보내기 요청 수} */
async function scaleAfterPickStep(page, watch, config, dpi) {
  const seen = watchRequests(page);
  const out = { bodies: seen.bodies };
  try {
    await page.click(seg('method-control', 'manual'));
    await lib.settle(page, watch);
    out.before = await waitingLook(page);
    const putAnswer = page.waitForResponse((r) => isScalePut(r.request()), { timeout: lib.WAIT_MS });
    await fillField(page, 'dpi-input', dpi);
    await page.keyboard.press('Enter');
    const answer = await (await putAnswer).json();
    out.put = { version: answer.version, job: Boolean(answer.job_id) };
    if (!answer.job_id) {
      throw new Error('축척을 바꿨는데 다시 분석 작업이 없습니다');
    }
    await waitServerJob(page, config, answer.job_id);
    await waitVersion(page, watch, await serverVersion(page, config));
    out.after = await waitingLook(page);
    await page.click(sel('export-button'));
    await lib.settle(page, watch);
    out.exportTried = await waitingLook(page);
    out.exports = seen.counts.exports;
  } finally {
    seen.stop();
  }
  return out;
}

/** 다른 창이 하듯, 화면(app.js)을 거치지 않고 같은 서버에 바로 축척을 바꿉니다(이 쪽의 토큰을 붙인 PUT). dpi 는 숫자입니다.
    돌려주는 값: {status: HTTP 상태, body: PUT 답} */
async function putScaleOutside(page, dpi) {
  return page.evaluate(async (value) => {
    const id = window.PlantimgApp.getState().currentId;
    const base = '/api/images/' + encodeURIComponent(id);
    const token = document.querySelector('meta[name="plantimg-token"]').getAttribute('content');
    const info = await (await fetch(base, { cache: 'no-store' })).json();
    const response = await fetch(base + '/scale', {
      method: 'PUT', headers: { 'Content-Type': 'application/json', 'X-Plantimg-Token': token },
      body: JSON.stringify({ base_version: info.version, method: 'dpi', dpi: value }) });
    return { status: response.status, body: await response.json() };
  }, dpi);
}

/** [수동 값]만 골라 둔 채, 다른 창이 넣은 작업이 도는 동안 화면이 사진 정보를 받아도 그 고름이 남는지 봅니다(RC2-01 의
    둘째 길).
    하는 일: 작업을 묻는 응답을 잡아 둔 채 화면에서 dpi 를 바꿉니다(작업 1). 서버에서 그 작업이 끝나면 다른 창이 하듯 서버에
    바로 다른 dpi 를 넣고(작업 2. 화면은 모름) 곧바로 잡아 둔 응답을 풉니다. 화면은 작업 1 이 끝났음을 알고 사진 정보를
    다시 받습니다. 그 사진 정보에 작업 2 가 기다리는 중이면(sync.pending) 화면은 그 작업을 따라갑니다. 작업 2 가 그사이에
    벌써 끝났으면 따라갈 작업이 없습니다. 답을 고치지 않으므로(순서와 무관한 설정 맞추기, PHASE4_PLAN 24장) 어느 쪽인지는
    화면이 실제로 받은 사진 정보로 적습니다(pendingSeen). 화면이 작업 2 를 물은 횟수는 followed 로 봅니다.
    '찾아서 따라가는 길'을 반드시 밟는 것은 tools/phase4_sync_e2e.js 의 other_window_follow 걸음이 맡습니다.
    돌려주는 값: {put: 화면의 PUT 답, other: 다른 창의 PUT 답, pendingSeen: 화면이 받은 사진 정보에 작업 2 가 기다리는 중이었는지,
    followed: 화면이 작업 2 를 물은 횟수, before·after: waitingLook, bodies: 분석 요청의 본문들} */
async function otherWindowScaleStep(page, watch, config, dpi, otherDpi) {
  const seen = watchRequests(page);
  const out = { bodies: seen.bodies, pendingSeen: false };
  let release = null;
  const gate = new Promise((resolve) => { release = resolve; });
  const hold = async (route) => {
    await gate;
    await route.continue();
  };
  let otherJob = null;
  const infoUrl = /\/api\/images\/[^/]+$/;
  const reads = [];
  // 화면이 받은 사진 정보를 고치지 않고 읽기만 합니다(작업 2 가 기다리는 중이었는지)
  const onInfo = (response) => {
    const request = response.request();
    if (!otherJob || request.method() !== 'GET' || !infoUrl.test(new URL(response.url()).pathname)) {
      return;
    }
    reads.push(response.json().then((json) => {
      const pend = json && json.sync ? json.sync.pending : null;
      if (pend && pend.job_id === otherJob) {
        out.pendingSeen = true;
      }
    }, () => null));
  };
  await page.route('**/api/jobs/**', hold);
  page.on('response', onInfo);
  try {
    await page.click(seg('method-control', 'manual'));
    await page.waitForFunction(() => document.getElementById('table-scroll').classList.contains('is-dimmed'), null,
      { timeout: lib.WAIT_MS });
    out.before = await waitingLook(page);
    const putAnswer = page.waitForResponse((r) => isScalePut(r.request()), { timeout: lib.WAIT_MS });
    await fillField(page, 'dpi-input', dpi);
    await page.keyboard.press('Enter');
    const answer = await (await putAnswer).json();
    out.put = { version: answer.version, job: Boolean(answer.job_id) };
    if (!answer.job_id) {
      throw new Error('축척을 바꿨는데 다시 분석 작업이 없습니다');
    }
    await waitServerJob(page, config, answer.job_id);
    const other = await putScaleOutside(page, otherDpi);
    otherJob = other.body.job_id || null;
    out.other = { status: other.status, version: other.body.version, job: Boolean(otherJob) };
    if (!otherJob) {
      throw new Error('다른 창의 축척 바꾸기에 다시 분석 작업이 없습니다: ' + JSON.stringify(other).slice(0, 200));
    }
    release();
    await waitServerJob(page, config, otherJob);
    await waitVersion(page, watch, await serverVersion(page, config));
    await Promise.all(reads);
    out.followed = seen.counts.jobs.filter((id) => id === otherJob).length;
    out.after = await waitingLook(page);
  } finally {
    release();
    await page.unroute('**/api/jobs/**', hold);
    page.off('response', onInfo);
    seen.stop();
  }
  return out;
}

/** 이미 보낸 변경은 축척 작업이 끝날 때 지워지는지 봅니다(RC2-01. 보내지 않은 변경만 남기려다 보낸 변경까지 남기면,
    서버가 이미 쓴 설정인데도 표가 '다시 분석 필요'로 흐려지고 내보내기가 막힙니다).
    하는 일: [수동 값]을 골라 둡니다(앞 단계에서 고른 것이 남아 있으면 그대로). 작업을 묻는 응답을 잡아 둔 채 세기 칸에 값을
    넣고 Enter 로 보냅니다(화면은 그 분석이 끝났는지 모름. 보낸 설정이 화면에 그대로 있음). 골라 둔 [수동 값]도 칸에 채워 둔
    값과 함께 보내집니다. 곧 dpi 를 바꿉니다. 서버에서 축척 작업이 끝나면 응답을 풉니다.
    보낸 분석이 축척 요청보다 먼저 서버에서 끝나 버리면(한 번씩 잰 값: 혼자일 때 분석 0.33초에 두 요청의 간격 0.03초,
    CPU 하나 + 바쁜 반복 둘일 때 분석 1.07초에 간격 0.14초) 서버의 판 번호가 올라, 그 끝남을 모르는 화면의 축척 요청은
    409(version_conflict)로 돌아옵니다. 화면이 모르는 것은 이 도구가 응답을 잡아 두었기 때문이므로, 그때만 축척 요청의 판 번호를 서버의 지금
    값으로 바꿔 한 번 더 보내고 그 답을 화면에 줍니다(바꿨는지는 rebased 에 적음). 어느 순서든 화면이 가는 길은 같아
    (보낸 설정이 화면에 남은 채 축척 작업을 따라감) 시간에 기대지 않습니다.
    돌려주는 값: {before: waitingLook(보내기 전), sent: 분석 요청의 답, put: PUT 답, rebased, bodies: 분석 요청의 본문들,
    after: waitingLook, field: 세기 칸의 값} */
async function scaleAfterSentStep(page, watch, config, value, dpi) {
  const seen = watchRequests(page);
  const out = { bodies: seen.bodies, rebased: false };
  let release = null;
  const gate = new Promise((resolve) => { release = resolve; });
  const hold = async (route) => {
    await gate;
    await route.continue();
  };
  const scaleUrl = /\/api\/images\/[^/]+\/scale$/;
  const rebase = async (route) => {
    const request = route.request();
    if (request.method() !== 'PUT') {
      await route.continue();
      return;
    }
    let response = await route.fetch();
    if (response.status() === 409) {
      const body = Object.assign({}, request.postDataJSON(), { base_version: await serverVersion(page, config) });
      response = await route.fetch({ postData: JSON.stringify(body) });
      out.rebased = true;
    }
    await route.fulfill({ response: response });
  };
  await page.route('**/api/jobs/**', hold);
  await page.route(scaleUrl, rebase);
  try {
    await page.click(seg('method-control', 'manual'));
    await page.waitForFunction(() => document.getElementById('table-scroll').classList.contains('is-dimmed'), null,
      { timeout: lib.WAIT_MS });
    out.before = await waitingLook(page);
    const firstPost = page.waitForResponse((r) => isAnalyzePost(r.request()), { timeout: lib.WAIT_MS });
    await fillField(page, 'thin-input', value);
    await page.keyboard.press('Enter');
    const sent = await (await firstPost).json();
    out.sent = { version: sent.version, job: Boolean(sent.job_id) };
    const putAnswer = page.waitForResponse((r) => isScalePut(r.request()), { timeout: lib.WAIT_MS });
    await fillField(page, 'dpi-input', dpi);
    await page.keyboard.press('Enter');
    const answer = await (await putAnswer).json();
    out.put = { version: answer.version, job: Boolean(answer.job_id) };
    if (!answer.job_id) {
      throw new Error('축척을 바꿨는데 다시 분석 작업이 없습니다');
    }
    await waitServerJob(page, config, answer.job_id);
    const target = await serverVersion(page, config);
    release();
    await waitVersion(page, watch, target);
    out.after = await waitingLook(page);
    out.field = await page.evaluate(() => document.getElementById('thin-input').value);
  } finally {
    release();
    await page.unroute('**/api/jobs/**', hold);
    await page.unroute(scaleUrl, rebase);
    seen.stop();
  }
  return out;
}

/** 축척 요청의 답이 늦게 오는 동안 바로 보내는 설정(까락·지경 제거 모양 단추)을 눌러도, 서버가 이미 받아 분석까지 끝낸
    그 변경이 화면에 '보내지 않은 설정'으로 남지 않는지 봅니다(마지막 검증 FUNC2-01).
    하는 일: 작업을 묻는 응답을 잡아 둔 채 dpi 를 바꿉니다. 서버가 받은 축척 요청의 답(작업 1)은 화면에 주지 않고 잡아
    둡니다. 그사이 모양 단추를 누릅니다(분석 요청 → 작업 2. 서버에서는 작업 2 가 작업 1 을 밀어냅니다). 화면이 그 답을 받아
    작업 2 를 묻기 시작하면 잡아 둔 축척 답을 줍니다. 서버에서 작업 2 가 끝난 뒤에 작업을 묻는 응답을 풉니다.
    고치기 전에는 늦게 온 축척 답으로 화면이 옛 작업 1 을 따라가기 시작했고(작업 2 를 따라가던 쪽은 자리를 잃어, 끝난 것을
    알아도 아무 일도 하지 않음), 작업 1 이 밀렸다는 것을 알았을 때는 작업 2 가 벌써 끝나 따라갈 작업이 없어, 아무도 보낸
    설정을 지우지 않았습니다(표가 흐리고 주 버튼이 [분석], 목록에 ↻, 내보내기가 막힘). 응답을 주는 순서를 이 도구가
    정하므로 시간에 기대지 않습니다. 화면 읽기용 알림 칸은 이 단계의 알림만 보려고 시작할 때 비웁니다(화면은 이 칸에
    쓰기만 합니다).
    [재수정 4차 (나), 2026-12-12] 분석 요청도 그 사진의 줄 뒤에 서므로(PHASE4_PLAN 24.8 의 40) 축척 답을 붙잡은 동안 누른
    모양 단추의 분석 요청은 서버에 가지 않고, 축척 답과 그 뒤 사진 상태를 받은 뒤에 나갑니다. 그래서 '분석 요청의 답보다 축척
    답을 늦게 받는' 차례는 이제 생기지 않습니다(같은 맞춤: scale_answer_first 의 재수정 3차).
    [재수정 7차, 2026-12-18] 줄을 없애 분석 요청은 누를 때 나갑니다. 이 걸음은 다시 '분석 요청의 답을 먼저 받고 축척 답을 늦게 받는'
    차례를 만듭니다(postSentWhileHeld 1, postSentAt < putDeliveredAt). 아래 재수정 4차의 풀이는 그때의 기록입니다. 이 걸음은 축척 답을 붙잡은 채
    0.4초 동안 분석 요청이 나가지 않는지(postSentWhileHeld), 축척 답을 준 뒤에 분석 요청이 나가는지를 적고, 그 뒤는 예전처럼
    서버에서 분석 작업이 끝난 뒤에 작업을 묻는 응답을 풉니다. 축척 답을 먼저 받으므로 화면이 축척 작업을 묻는 것은 맞는 일이라
    scaleJobAsked·sentJobAsked 는 적기만 합니다. 끝(모양·축척·보내지 않은 설정 없음·'분석이 끝났습니다' 알림)의 기대값은 그대로입니다.
    돌려주는 값: {put: 축척 답, sent: 분석 요청의 답, bodies: 분석 요청의 본문들, postSentWhileHeld: 축척 답을 붙잡은 동안 나간
    분석 요청 수, putDeliveredAt·postSentAt(ms), scaleJobAsked: 화면이 작업 1 을 물은 횟수, sentJobAsked: 작업 2 를 물은 횟수,
    after: waitingLook, kernel: 골라진 모양, live: 화면 읽기용 알림 글, rows: 표의 줄 수} */
async function scalePutLateStep(page, watch, config, dpi, kernel) {
  const seen = watchRequests(page);
  const out = { bodies: seen.bodies };
  let releaseJobs = null;
  const jobsGate = new Promise((resolve) => { releaseJobs = resolve; });
  const holdJobs = async (route) => {
    await jobsGate;
    await route.continue();
  };
  let releasePut = null;
  const putGate = new Promise((resolve) => { releasePut = resolve; });
  let putReached = null;
  const reached = new Promise((resolve) => { putReached = resolve; });
  let putAnswer = null;
  const scaleUrl = /\/api\/images\/[^/]+\/scale$/;
  const holdPut = async (route) => {
    if (route.request().method() !== 'PUT') {
      await route.continue();
      return;
    }
    const response = await route.fetch();
    putAnswer = { status: response.status(), body: await response.json() };
    putReached();
    await putGate;
    out.putDeliveredAt = Date.now();
    await route.fulfill({ response: response });
  };
  const onPost = (request) => {
    if (isAnalyzePost(request) && out.postSentAt === undefined) {
      out.postSentAt = Date.now();
    }
  };
  await page.route('**/api/jobs/**', holdJobs);
  await page.route(scaleUrl, holdPut);
  page.on('request', onPost);
  try {
    await page.evaluate(() => { document.getElementById('live-status').textContent = ''; });
    await fillField(page, 'dpi-input', dpi);
    await page.keyboard.press('Enter');
    await reached;
    out.put = { status: putAnswer.status, version: putAnswer.body.version, job: Boolean(putAnswer.body.job_id) };
    if (!putAnswer.body.job_id) {
      throw new Error('축척을 바꿨는데 다시 분석 작업이 없습니다: ' + JSON.stringify(putAnswer).slice(0, 200));
    }
    const post = page.waitForResponse((r) => isAnalyzePost(r.request()), { timeout: lib.WAIT_MS });
    await page.click(seg('thin-kernel-control', kernel));
    // [재수정 7차, 2026-12-18] 분석 요청은 줄에 서지 않고 누를 때 나갑니다(PHASE4_PLAN 24.8 의 60). 그래서 이 걸음은 처음 만든 뜻
    // (마지막 검증 FUNC2-01: 분석 요청의 답보다 축척 답을 늦게 받는 차례)으로 돌아갑니다: 축척 답을 붙잡은 채 분석 요청의 답을 먼저
    // 받고, 그 뒤에 축척 답을 줍니다. 재수정 4~6차에는 그 요청이 줄에 서서 이 차례가 생기지 않았습니다(postSentWhileHeld 0)
    const sent = await (await post).json();
    out.postSentWhileHeld = seen.bodies.length;
    await page.waitForTimeout(200);
    releasePut();
    out.sent = { version: sent.version, job: Boolean(sent.job_id) };
    // 화면이 축척 답을 다 받아들일 때까지(busy 의 'scale' 이 풀리는 때와 그 답의 작업을 따라갈지 정하는 때가 같은 차례입니다)
    await page.waitForFunction(() => window.PlantimgApp.getState().busy.indexOf('scale') < 0, null,
      { timeout: lib.WAIT_MS });
    await waitServerJob(page, config, sent.job_id);
    const target = await serverVersion(page, config);
    releaseJobs();
    await waitVersion(page, watch, target);
    out.scaleJobAsked = seen.counts.jobs.filter((id) => id === putAnswer.body.job_id).length;
    out.sentJobAsked = seen.counts.jobs.filter((id) => id === sent.job_id).length;
    out.after = await waitingLook(page);
    out.kernel = await page.evaluate(() => {
      const on = document.querySelector('#thin-kernel-control .seg[aria-checked="true"]');
      return on ? on.dataset.value : null;
    });
    out.live = await page.evaluate(() => document.getElementById('live-status').textContent);
    out.rows = await page.evaluate(() => document.querySelectorAll('[id="object-table-body"] tr').length);
  } finally {
    releasePut();
    releaseJobs();
    page.off('request', onPost);
    await page.unroute('**/api/jobs/**', holdJobs);
    await page.unroute(scaleUrl, holdPut);
    seen.stop();
  }
  return out;
}

/** 설정을 보낸 바로 뒤 다른 창이 넣은 분석이 그 작업을 밀어내고, 이 화면이 알기 전에 끝나도, 보낸 변경이 '보내지 않은
    설정'으로 남지 않는지 봅니다(마지막 검증 FUNC2-01 의 둘째 길: 밀려난 작업을 따라가던 쪽의 정리).
    하는 일: 작업을 묻는 응답을 잡아 둔 채 모양 단추를 누릅니다(분석 요청 → 작업 1. 화면은 작업 1 을 따라감). 곧바로 다른
    창이 하듯 서버에 바로 dpi 를 넣습니다(작업 2. 작업 1 을 밀어내고 그 설정을 이어받음. 화면은 모름). 서버에서 작업 2 가
    끝난 뒤에 잡아 둔 응답을 풉니다. 화면은 작업 1 이 밀렸음을 알고 사진 정보를 다시 받지만, 따라갈(기다리는) 작업이 없습니다.
    고치기 전에는 이때 아무것도 하지 않아, 서버가 이미 받아 분석까지 끝낸 변경이 '보내지 않은 설정'으로 남았습니다.
    작업 1 이 다른 창의 요청보다 먼저 끝나 버리면(밀리지 않음) 서버에서 작업 1 의 끝 상태가 'done' 입니다. 화면은 작업의
    끝 상태가 아니라 사진 상태(sync)로 정리하므로(PHASE4_PLAN 24장) 답을 고치지 않습니다. 서버의 끝 상태는 두 순서에서
    같습니다(모양도 축척도 씀). 화면이 작업 2 를 물었는지(otherJobAsked)는 적기만 합니다(사진 정보에 그 작업이 기다리는
    중이면 화면은 그 작업을 묻습니다).
    돌려주는 값: {sent: 분석 요청의 답, other: 다른 창의 PUT 답, sentEnd: 서버에서 작업 1 의 끝 상태,
    otherJobAsked: 화면이 작업 2 를 물은 횟수, bodies: 분석 요청의 본문들, after: waitingLook, kernel: 골라진 모양} */
async function otherWindowDoneStep(page, watch, config, kernel, otherDpi) {
  const seen = watchRequests(page);
  const out = { bodies: seen.bodies };
  let release = null;
  const gate = new Promise((resolve) => { release = resolve; });
  let sentJob = null;
  const hold = async (route) => {
    await gate;
    await route.continue();
  };
  await page.route('**/api/jobs/**', hold);
  try {
    const post = page.waitForResponse((r) => isAnalyzePost(r.request()), { timeout: lib.WAIT_MS });
    await page.click(seg('thin-kernel-control', kernel));
    const sent = await (await post).json();
    sentJob = sent.job_id;
    out.sent = { version: sent.version, job: Boolean(sent.job_id) };
    const other = await putScaleOutside(page, otherDpi);
    const otherJob = other.body.job_id || null;
    out.other = { status: other.status, version: other.body.version, job: Boolean(otherJob) };
    if (!otherJob) {
      throw new Error('다른 창의 축척 바꾸기에 다시 분석 작업이 없습니다: ' + JSON.stringify(other).slice(0, 200));
    }
    await waitServerJob(page, config, otherJob);
    const sentUrl = new URL('/api/jobs/' + encodeURIComponent(sentJob), config.url).toString();
    out.sentEnd = (await (await page.request.get(sentUrl)).json()).status;
    const target = await serverVersion(page, config);
    release();
    await waitVersion(page, watch, target);
    out.otherJobAsked = seen.counts.jobs.filter((id) => id === otherJob).length;
    out.after = await waitingLook(page);
    out.kernel = await page.evaluate(() => {
      const on = document.querySelector('#thin-kernel-control .seg[aria-checked="true"]');
      return on ? on.dataset.value : null;
    });
  } finally {
    release();
    await page.unroute('**/api/jobs/**', hold);
    seen.stop();
  }
  return out;
}

/** 분석 요청(모양 단추)과 축척 요청(dpi)이 함께 가는 중에, 서버는 분석 요청을 먼저 받고 화면은 축척 답을 먼저 받아도,
    서버가 이미 받아 분석까지 끝낸 변경이 화면에 '보내지 않은 설정'으로 남지 않는지 봅니다(재확인 RCK-01).
    하는 일
      1) 모양 단추를 누릅니다. 분석 요청이 서버에 닿은 것(작업 A)을 본 뒤에도 그 답은 화면에 주지 않고 붙잡아 둡니다.
      2) dpi 를 바꿉니다. 축척 요청이 서버에 닿으면(작업 S. A 를 밀어내고 그 설정을 이어받음) 그 답도 붙잡습니다.
      3) 축척 답을 먼저 줍니다. 화면은 작업 S 를 묻기 시작합니다. 화면이 S 를 묻는 요청은 줄을 세워 붙잡아 둡니다.
      4) 분석 답을 줍니다(화면에 닿을 때까지 기다림). 화면은 사진마다 한 작업만 묻습니다(순서와 무관한 설정 맞추기,
         PHASE4_PLAN 24장). 그래서 같은 작업을 묻는 쪽이 둘이 되지 않아야 합니다(heldAsks).
      5) 서버에서 S 가 끝난 뒤 붙잡아 둔 물음을 풉니다.
    고치기 전(01b85bf 앞)에는 먼저 따라가던 쪽이 '끝남'을 받고도 보낼 설정을 남겼고, 늦은 쪽은 자리를 잃어 말없이 돌아가,
    표가 '다시 분석 필요'로 흐리고 주 버튼이 [분석], 목록에 ↻, 내보내기가 막혔습니다.
    답을 주는 순서를 이 도구가 정하므로 시간에 기대지 않습니다. 답은 고치지 않습니다. 축척 요청이 닿기 전에 A 가 끝나
    버렸으면(밀리지 않음) 서버의 판 번호가 올라 축척 요청이 409 로 돌아옵니다. 그때만 판 번호를 서버 값으로 바꿔 한 번 더
    보냅니다(rebased. 서버의 끝 상태는 두 경우에 같습니다: 모양도 축척도 씀).
    순서가 실제로 만들어졌는지는 order 에 적습니다: 작업 번호(서버가 만든 차례. 축척 작업이 분석 작업보다 뒤여야 함),
    S 의 끝을 풀 때 줄에 서 있던 물음 수. 화면 읽기용 알림 칸은 이 단계의 알림만 보려고 시작할 때 비웁니다.
    [재수정 3차 (ㄱ), 2026-12-12] 축척은 그 사진의 분석 요청의 답과 그 작업의 끝(판이 오른 사진 상태)을 기다린 뒤 나가므로
    (사진마다 한 줄, PHASE4_PLAN 24.8 의 29) 2)~3)의 차례('분석 답보다 축척 답을 먼저 받음')는 이제 생기지 않습니다. 그래서
    2) 에서 dpi 를 친 뒤 0.4초 동안 축척 요청이 서버에 가지 않는지(scaleSentWhileHeld), 분석 답을 준 뒤에 축척 요청이 서버에
    닿는지(scaleArrivedAt > postDeliveredAt)를 적고, 그 뒤는 3)·5) 그대로 축척 답을 주고 S 를 묻는 물음을 붙잡았다 풉니다.
    A 는 밀리지 않고 끝납니다(sentEnd 'done'. 축척 요청은 새 판 번호로 나가 409 가 없으므로 rebased false).
    끝(모양·축척·보내지 않은 설정 없음)의 기대값은 그대로입니다(같은 뜻. orders 묶음의 error_then_scale_answer_first 와 같은 맞춤).
    돌려주는 값: {sent: 분석 요청의 답, put: 축척 답, order: {sentJob, scaleJob, heldAsks}, sentEnd: 서버에서 A 의 끝 상태,
    rebased, scaleSentWhileHeld, postDeliveredAt·scaleArrivedAt(ms), bodies: 분석 요청의 본문들, scaleJobAsked·sentJobAsked:
    화면이 물은 횟수(적기만 함), after: waitingLook, kernel: 골라진 모양, live: 화면 읽기용 알림 글, rows: 표의 줄 수} */
async function scaleAnswerFirstStep(page, watch, config, dpi, kernel) {
  const seen = watchRequests(page);
  const out = { bodies: seen.bodies, rebased: false };
  const gate = () => {
    const g = {};
    g.wait = new Promise((resolve) => { g.open = resolve; });
    g.reached = new Promise((resolve) => { g.hit = resolve; });
    return g;
  };
  const post = gate();
  const put = gate();
  let sentJob = null;
  let scaleJob = null;
  const holdPost = async (route) => {
    if (route.request().method() !== 'POST') {
      await route.continue();
      return;
    }
    const response = await route.fetch();
    post.answer = { status: response.status(), body: await response.json() };
    sentJob = post.answer.body.job_id || null;
    post.hit();
    await post.wait;
    await route.fulfill({ response: response });
  };
  const holdPut = async (route) => {
    const request = route.request();
    if (request.method() !== 'PUT') {
      await route.continue();
      return;
    }
    out.scaleArrivedAt = Date.now();
    let response = await route.fetch();
    if (response.status() === 409) {
      const body = Object.assign({}, request.postDataJSON(), { base_version: await serverVersion(page, config) });
      response = await route.fetch({ postData: JSON.stringify(body) });
      out.rebased = true;
    }
    put.answer = { status: response.status(), body: await response.json() };
    scaleJob = put.answer.body.job_id || null;
    put.hit();
    await put.wait;
    await route.fulfill({ response: response });
  };
  const asks = [];              // 화면이 작업 S 를 물은 요청을 풀어 주는 함수(온 차례대로)
  let holding = true;
  const holdJobs = async (route) => {
    const name = decodeURIComponent(new URL(route.request().url()).pathname.replace(/^.*\//, ''));
    if (name === scaleJob && holding) {
      await new Promise((resolve) => asks.push(resolve));
    }
    await route.continue();
  };
  const waitAsks = async (count, what) => {
    for (let i = 0; asks.length < count; i += 1) {
      if (i > 400) {
        throw new Error(what);
      }
      await page.waitForTimeout(25);
    }
  };
  const number = (job) => Number(String(job).replace(/^\D+/, ''));
  const analyzeUrl = /\/api\/images\/[^/]+\/analyze$/;
  const scaleUrl = /\/api\/images\/[^/]+\/scale$/;
  await page.route('**/api/jobs/**', holdJobs);
  await page.route(analyzeUrl, holdPost);
  await page.route(scaleUrl, holdPut);
  try {
    await page.evaluate(() => { document.getElementById('live-status').textContent = ''; });
    await page.click(seg('thin-kernel-control', kernel));
    await post.reached;
    out.sent = { status: post.answer.status, version: post.answer.body.version, job: Boolean(sentJob) };
    if (!sentJob) {
      throw new Error('모양 단추를 눌렀는데 분석 작업이 없습니다: ' + JSON.stringify(post.answer).slice(0, 200));
    }
    await fillField(page, 'dpi-input', dpi);
    await page.keyboard.press('Enter');
    // [재수정 7차, 2026-12-18] 축척은 줄에 서지 않고 누를 때 나갑니다(PHASE4_PLAN 24.8 의 60). 그래서 이 걸음은 처음 뜻(재확인 RCK-01:
    // 서버는 분석 요청을 먼저 받고 화면은 축척 답을 먼저 받음)으로 돌아갑니다: 분석 답을 붙잡은 채 축척 요청이 서버에 닿고(작업 S 가 A 를
    // 밀어내고 그 설정을 이어받음), 축척 답을 먼저 준 뒤 화면이 S 를 묻는 것을 붙잡고, 그다음에 분석 답을 줍니다.
    // 재수정 3~6차에는 축척이 줄에 서서 분석 답 뒤에 나갔습니다(scaleSentWhileHeld 0)
    let timer = null;
    await Promise.race([put.reached, new Promise((resolve, reject) => {
      timer = setTimeout(() => reject(new Error('분석 답을 붙잡은 동안 축척 요청이 서버에 가지 않았습니다(누를 때 보내야 함)')), lib.WAIT_MS);
    })]);
    clearTimeout(timer);
    out.scaleSentWhileHeld = put.answer ? 1 : 0;
    out.put = { status: put.answer.status, version: put.answer.body.version, job: Boolean(scaleJob) };
    if (!scaleJob) {
      throw new Error('축척을 바꿨는데 다시 분석 작업이 없습니다: ' + JSON.stringify(put.answer).slice(0, 200));
    }
    put.open();
    await waitAsks(1, '화면이 축척 작업을 묻지 않았습니다');
    const delivered = page.waitForEvent('requestfinished', { predicate: (r) => isAnalyzePost(r), timeout: lib.WAIT_MS });
    post.open();
    await delivered;
    out.postDeliveredAt = Date.now();
    await waitServerJob(page, config, scaleJob);
    await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    const sentUrl = new URL('/api/jobs/' + encodeURIComponent(sentJob), config.url).toString();
    out.sentEnd = (await (await page.request.get(sentUrl)).json()).status;
    const target = await serverVersion(page, config);
    out.order = { sentJob: number(sentJob), scaleJob: number(scaleJob), heldAsks: asks.length };
    holding = false;
    asks.splice(0).forEach((open) => open());
    await waitVersion(page, watch, target);
    out.scaleJobAsked = seen.counts.jobs.filter((id) => id === scaleJob).length;
    out.sentJobAsked = seen.counts.jobs.filter((id) => id === sentJob).length;
    out.after = await waitingLook(page);
    out.kernel = await page.evaluate(() => {
      const on = document.querySelector('#thin-kernel-control .seg[aria-checked="true"]');
      return on ? on.dataset.value : null;
    });
    out.live = await page.evaluate(() => document.getElementById('live-status').textContent);
    out.rows = await page.evaluate(() => document.querySelectorAll('[id="object-table-body"] tr').length);
  } finally {
    post.open();
    put.open();
    holding = false;
    asks.splice(0).forEach((open) => open());
    await page.unroute('**/api/jobs/**', holdJobs);
    await page.unroute(analyzeUrl, holdPost);
    await page.unroute(scaleUrl, holdPut);
    seen.stop();
  }
  return out;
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
  await flow.record('opened', { edges: await fieldEdges(page) });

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
  // 윤곽을 끈 채 물체를 골라도(고른 물체의 윤곽만 그려짐) 선은 그리지 않습니다(SG 화면 재수정 VT-03)
  await page.click(sel('object-row-' + obj.label));
  await flow.record('lines_outlines_off_selected', { cross: await lineCross(page, obj) });
  await page.keyboard.press('Escape');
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
  // 800 % 에서 선 끝: 자르듯(butt) 그은 끝과 윤곽 흰 선 사이의 투명한 틈(SG 화면 재수정 VT-05)
  const end = await lineEnd(page, obj);
  await flow.record('line_end', { end: end });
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
  // 잴 수 없는 물체(1 px 선, 번호 21)를 고르면 SG 값은 '–'(단위 없이)이고 주의에 'SG로 잴 수 없음'(SG 화면 재수정
  // V-FUNC-03, UX-01). 그다음 앞 물체를 다시 고릅니다(다음 단계는 예전과 같은 상태에서 갑니다)
  await page.click(sel('object-row-21'));
  await flow.record('selected_unmeasured');
  await page.click(sel('object-row-' + obj.label));
  await lib.settle(page, watch);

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

  // 11b) 세기 0 에서 정사각형: 지우지 않으므로 정사각형 안내는 '켜면 …'(SG 화면 재수정 UX-07). 원형으로 되돌립니다
  before = await version(page);
  await page.click(seg('thin-kernel-control', 'rect'));
  await waitAnalyzedAfter(page, watch, before);
  await flow.record('rect0', null, { api: true });
  before = await version(page);
  await page.click(seg('thin-kernel-control', 'disk'));
  await waitAnalyzedAfter(page, watch, before);

  // 11c) 앞 분석이 끝나는 때와 겹친 입력(SG 화면 재수정 V-FUNC-01): 세기 4 + Enter, 곧 7(Enter 없음).
  //      최소 면적 0.03 + Enter, 곧 0.02. 마지막에 넣은 값으로 분석해야 합니다. 끝나면 [기본값 쓰기]
  for (const [name, field, first, second] of [['race_thin', 'thin-input', '4', '7'],
                                              ['race_min_area', 'min-area-input', '0.03', '0.02']]) {
    const race = await raceStep(page, watch, config, field, first, second);
    await flow.record(name, { race: race, field: await page.evaluate((id) => document.getElementById(id).value, field) },
                      { api: true });
    before = await version(page);
    await page.click(sel('settings-reset-button'));
    await waitAnalyzedAfter(page, watch, before);
  }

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

  // 12c) 축척을 바꿔 다시 분석하는 때와 겹친 설정 변경(SG 화면 재수정 2차 RC-01): dpi 300 으로 바꾸는 동안 세기 3,
  //      dpi 600 으로 바꾸는 동안 최소 면적 0.02, 세기 5 를 넣자마자 dpi 300, dpi 600 으로 바꾸는 동안 [수동 값].
  //      바꾼 설정은 이어서 쌓입니다(단계마다 바꾼 열쇠만 봅니다)
  for (const [name, mode, dpi, field, value] of [['scale_race_thin', 'after', '300', 'thin-input', '3'],
                                                 ['scale_race_min_area', 'after', '600', 'min-area-input', '0.02'],
                                                 ['scale_wait_thin', 'before', '300', 'thin-input', '5'],
                                                 ['scale_manual', 'manual', '600', null, null]]) {
    const race = await scaleRaceStep(page, watch, config, mode, dpi, field, value);
    await flow.record(name, { race: race }, { api: true });
  }

  // 12d) 보내지 않은 변경은 축척을 바꾸기 앞에 생겼어도 남고, 이미 보낸 변경은 축척 작업이 끝나면 지워집니다(RC2-01).
  //      [수동 값]만 골라 둔 채 dpi 300 → 그 채로 dpi 600 으로 바꾸는 동안 다른 창이 dpi 450 을 넣음(사진 정보에서 그
  //      작업이 기다리는 중이면 화면이 따라감) → 세기 2 + Enter 로 보낸 바로 뒤 dpi 300(골라 둔 [수동 값]도 칸의 값과
  //      함께 보내짐).
  //      끝나면 [기본값 쓰기]로 설정을, [파일의 해상도]로 축척을 처음(파일의 600 dpi)으로 되돌립니다
  await flow.record('scale_pick_before', { race: await scaleAfterPickStep(page, watch, config, '300') }, { api: true });
  await flow.record('scale_pick_other_window', { race: await otherWindowScaleStep(page, watch, config, '600', 450) },
                    { api: true });
  await flow.record('scale_sent_before', { race: await scaleAfterSentStep(page, watch, config, '2', '300') }, { api: true });
  // 12e) 축척 요청(dpi 600)의 답이 늦게 오는 동안 모양 단추 [정사각형]을 누릅니다(마지막 검증 FUNC2-01). 서버가 받아
  //      분석까지 끝낸 변경이 '보내지 않은 설정'으로 남지 않아야 합니다. 앞 단계의 설정(수동 값, 세기 2)은 그대로 둡니다
  //      (재수정 4차: 분석 요청은 축척 답 뒤에 나갑니다. scalePutLateStep 의 풀이)
  await flow.record('scale_put_late', { race: await scalePutLateStep(page, watch, config, '600', 'rect') }, { api: true });
  // 12f) 모양 단추 [원형]을 누른 바로 뒤, 다른 창이 dpi 450 을 넣은 작업이 이 화면이 알기 전에 끝납니다(FUNC2-01 의
  //      둘째 길). 밀려난 작업을 따라가던 쪽이 정리해, 보낸 변경이 '보내지 않은 설정'으로 남지 않아야 합니다
  await flow.record('sent_other_window_done', { race: await otherWindowDoneStep(page, watch, config, 'disk', 450) },
                    { api: true });
  // 12g) 모양 단추 [정사각형]을 누르고 곧 dpi 300 을 넣습니다. 서버는 분석 요청을 먼저 받았는데 화면은 축척 답을 먼저
  //      받습니다(재확인 RCK-01). 화면은 같은 작업을 둘이 묻지 않고, 서버가 받아 분석까지 끝낸 변경이 '보내지 않은
  //      설정'으로 남지 않아야 합니다
  await flow.record('scale_answer_first', { race: await scaleAnswerFirstStep(page, watch, config, '300', 'rect') },
                    { api: true });
  before = await version(page);
  await page.click(sel('settings-reset-button'));
  await waitAnalyzedAfter(page, watch, before);
  before = await version(page);
  await page.click(sel('scale-file-button'));
  await waitAnalyzedAfter(page, watch, before);
  await page.click(seg('definition-control', 'SG'));
  await flow.record('scale_restored', null, { api: true });
  await page.click(seg('definition-control', 'Feret'));
  await lib.settle(page, watch);

  // 13) 축척 없는 사진: SG 표는 px 단위
  await lib.pastePath(page, 'path-input', scenes.sg_noscale);
  await lib.waitStatus(page, 'ready');
  before = await version(page);
  await page.click(sel('analyze-button'));
  await waitAnalyzedAfter(page, watch, before);
  await page.click(seg('definition-control', 'SG'));
  await flow.record('noscale_sg', { edges: await fieldEdges(page) }, { api: true });

  // 14) 낮은 창(1100×720): 쪽이 창보다 넘치지 않습니다. 축척 없는 사진은 축척 칸(dpi 입력 등)이 길어 까락·지경 제거 칸이
  //     창 아래에 놓입니다. 그 칸의 화면 읽기용 글(absolute)이 인스펙터 밖에 붙어 쪽을 76 px 늘리던 것을 SG 화면 단계 C 에서
  //     고쳤습니다(app.css .thin-box). 재고 나면 창을 되돌립니다.
  await page.setViewportSize({ width: 1100, height: 720 });
  await lib.settle(page, watch);
  await flow.record('small_window', { page: await page.evaluate(() => [document.scrollingElement.scrollWidth,
    document.scrollingElement.scrollHeight, window.innerWidth, window.innerHeight]),
  thinBottom: await page.evaluate(() => Math.round(document.getElementById('thin-box').getBoundingClientRect().bottom)) });
  // 14b) 좁은 창(480 px): SG 안내 줄은 둘째 문장(값이 다른 것이 정상)이 눈에 보입니다(SG 화면 재수정 UX-08).
  //      표의 높이는 예전(첫 문장만 보이던 때)과 같아야 합니다(줄 수가 늘지 않음)
  await page.setViewportSize({ width: 480, height: 900 });
  await lib.settle(page, watch);
  await flow.record('narrow_note');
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
