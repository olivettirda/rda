/* 화면 다듬기(Phase 8) 고침 흐름: docs/PHASE8_LIST.md 의 '고침' 항목 가운데 화면을 움직여야 잴 수 있는 것을 재서
   JSON 으로 적습니다(P8-03·04·06·07·08·09·10·11·15·16·22·23, 검증 재수정 VD-01·VD-03·VF-01, 재확인 NF-01).

   tests/integration/test_app_phase8_e2e.py 가 부릅니다. 이 파일은 화면을 움직이고 잰 것을 적기만 합니다.
   맞는지 틀린지는 파이썬 시험이 판단합니다. 꼴은 tools/phase7_refix_e2e.js 와 같습니다.

   쓰는 법
     NODE_PATH=$(npm root -g) node tools/phase8_fix_e2e.js --config <설정.json> --report <보고.json>
   설정(JSON)
     url       서버 주소(환경 변수 PLANTIMG_BATCH_TEST_GATE=<gate> 로 띄움)
     folder    실패 많은 폴더(정상 3장 + 깨진 PNG 여럿 + 0바이트 1장)
     count     그 폴더의 파일 수
     first     첫 사진 이름, broken·broken2 깨진 사진 이름 둘(broken 은 흐름 가운데 first 로 덮어 고칩니다)
     draw      직접 그리기 폴더(같은 낟알 사진 셋), drawFirst 그 폴더에서 고를 사진 이름
     gate      시험 관문 폴더
     shots     (선택) 캡처 폴더
   보고(JSON): steps {걸음 이름: 잰 것}, error, watch, seconds */
'use strict';

const fs = require('fs');
const path = require('path');
const lib = require('./phase4_lib.js');

const args = lib.parseArgs(process.argv.slice(2));
const sel = lib.sel;
const GATE_WAIT_MS = 60000;

function readConfig() {
  if (!args.config || !args.report) {
    process.stderr.write('쓰는 법: node tools/phase8_fix_e2e.js --config <설정.json> --report <보고.json>\n');
    process.exit(2);
  }
  return JSON.parse(fs.readFileSync(args.config, 'utf8'));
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
function releaseAll(gate) {
  fs.writeFileSync(gateFile(gate, 'go_all'), '');
}
function resetGate(gate) {
  for (const n of fs.readdirSync(gate)) {
    if (/^(at|go)_/.test(n)) {
      fs.unlinkSync(gateFile(gate, n));
    }
  }
}

/** 화면 곳곳을 잽니다(모든 걸음이 같은 꼴로 적습니다). */
async function look(page) {
  return page.evaluate(() => {
    const byId = (id) => document.getElementById(id);
    const shown = (n) => Boolean(n) && !n.hidden && n.getClientRects().length > 0;
    const st = window.PlantimgApp.getState();
    const vh = window.innerHeight;
    const list = byId('file-list');
    const listRect = list.getBoundingClientRect();
    const side = list.closest('.sidebar');
    const sideRect = side.getBoundingClientRect();
    const failBox = byId('batch-fail-box');
    const first = shown(failBox) ? failBox.querySelector('.batch-fail-item') : null;
    const fb = failBox.getBoundingClientRect();
    const fr = first ? first.getBoundingClientRect() : null;
    const current = st.currentId ? byId('file-item-' + st.currentId) : null;
    const cr = current ? current.getBoundingClientRect() : null;
    const active = document.activeElement;
    const notices = Array.from(document.querySelectorAll('#notice-list .notice')).map((n) => ({
      kind: n.dataset.kind || '', text: n.textContent.replace(/\s+/g, ' ').trim(),
    }));
    const keepDots = Array.from(document.querySelectorAll('#batch-box .keep-dot, #batch-fail-box .keep-dot'));
    // 한 줄의 끝에 '·'만 남았는지: 각 .batch-line·.batch-sub 의 글자마다 줄(top)을 재어, 어떤 줄의 마지막 글자가 '·' 인지 봅니다.
    const dotAtLineEnd = [];
    for (const node of document.querySelectorAll('#batch-box :is(.batch-line, .batch-sub), #batch-fail-box :is(.batch-line, .batch-sub)')) {
      const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
      const chars = [];
      for (let t = walker.nextNode(); t; t = walker.nextNode()) {
        for (let i = 0; i < t.length; i++) {
          const r = document.createRange();
          r.setStart(t, i);
          r.setEnd(t, i + 1);
          const rect = r.getClientRects()[0];
          if (rect && rect.width > 0 && t.data[i].trim() !== '') {
            chars.push({ c: t.data[i], top: Math.round(rect.top) });
          }
        }
      }
      for (let i = 0; i < chars.length - 1; i++) {
        if (chars[i].c === '·' && chars[i + 1].top > chars[i].top + 4) {
          dotAtLineEnd.push(node.textContent);
        }
      }
    }
    return {
      currentId: st.currentId, status: st.status, frozenBy: st.frozenBy,
      batchStatus: st.batch ? st.batch.status : null,
      stageMessage: shown(byId('stage-message')) ? byId('stage-message').textContent : '',
      batchText: [byId('batch-box'), failBox].filter(shown).map((n) => n.innerText).join(' ').replace(/\s+/g, ' ').trim(),
      failedPickRows: Array.from(list.querySelectorAll('.file-item.is-failed-pick'))
        .map((n) => n.querySelector('.file-name').textContent),
      // 읽지 못한 사진을 고른 줄이 사진 목록·사이드바·창 안에 다 보이는지(검증 재수정 VD-03)
      failedPickRow: (() => {
        const n = list.querySelector('.file-item.is-failed-pick');
        if (!n) {
          return null;
        }
        const r = n.getBoundingClientRect();
        return { top: Math.round(r.top), bottom: Math.round(r.bottom),
          visible: r.top >= Math.max(listRect.top, sideRect.top) - 0.5
            && r.bottom <= Math.min(listRect.bottom, sideRect.bottom, vh) + 0.5 };
      })(),
      // 채운 단추 후보(is-primary). id 가 없는 모두 분석 칸의 단추는 'batch:<열쇠>'로 적습니다(P8-15 의 [분석 시작] = batch:begin)
      primary: Array.from(document.querySelectorAll('.is-primary')).filter(shown)
        .map((n) => n.id || (n.dataset.batchKey ? 'batch:' + n.dataset.batchKey : n.className)),
      exportDisabled: byId('export-button').disabled,
      fileListTabIndex: list.tabIndex,
      noticeCounter: shown(byId('notice-counter')) ? byId('notice-counter').innerText.replace(/\s+/g, ' ').trim() : '',
      toggleText: byId('inspector-toggle').innerText.replace(/\s+/g, ' ').trim(),
      notices: notices,
      failFirst: fr ? { itemTop: Math.round(fr.top), itemBottom: Math.round(fr.bottom), boxTop: Math.round(fb.top),
        boxBottom: Math.round(fb.bottom), boxH: Math.round(fb.height), minHeight: failBox.dataset.minHeight || '',
        computedMin: getComputedStyle(failBox).minHeight, scrollTop: failBox.scrollTop } : null,
      keepDots: keepDots.map((n) => ({ text: n.textContent, rects: n.getClientRects().length })),
      dotAtLineEnd: dotAtLineEnd,
      currentRow: cr ? { top: Math.round(cr.top), bottom: Math.round(cr.bottom),
        visible: cr.top >= Math.max(listRect.top, sideRect.top) - 0.5
          && cr.bottom <= Math.min(listRect.bottom, sideRect.bottom, vh) + 0.5 } : null,
      sideScroll: [side.scrollHeight, side.clientHeight, side.scrollTop],
      // 사이드바 안 조작에 초점이 있으면 그 조작이 사이드바·창 안에 보이는지(검증 재수정 VD-03). 밖이면 null
      activeInSidebarVisible: active && active !== document.body && side.contains(active) ? (() => {
        const r = active.getBoundingClientRect();
        return r.top >= sideRect.top - 0.5 && r.bottom <= Math.min(sideRect.bottom, vh) + 0.5;
      })() : null,
      active: active ? { tag: active.tagName, id: active.id || '', key: active.dataset ? active.dataset.batchKey || '' : '',
        inSegmented: Boolean(active.closest && active.closest('.segmented')),
        segValue: active.dataset ? active.dataset.value || '' : '' } : null,
      vw: window.innerWidth, vh: vh,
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
async function clickFile(page, name) {
  const id = await fileId(page, name);
  await page.click('#file-list .file-item[data-image-id="' + id + '"] .file-name');
  await page.waitForFunction((w) => {
    const s = window.PlantimgApp.getState();
    return s.currentId === w && !s.loading && s.status !== null;
  }, id, { timeout: 60000 });
  return id;
}
/** 읽지 못하는 사진을 누릅니다. 지금 사진은 비고 가운데 칸에 글이 뜰 때까지 기다립니다. */
async function clickBroken(page, watch, name) {
  const id = await fileId(page, name);
  await page.click('#file-list .file-item[data-image-id="' + id + '"] .file-name');
  await page.waitForFunction(() => {
    const s = window.PlantimgApp.getState();
    return !s.currentId && !s.loading && !document.getElementById('stage-message').hidden;
  }, null, { timeout: 60000 });
  await lib.settle(page, watch);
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
async function waitBatchDone(page, watch) {
  await page.waitForFunction(() => {
    const s = window.PlantimgApp.getState();
    return s.batch && s.batch.status !== 'running' && s.frozenBy === '' && s.busy.length === 0;
  }, null, { timeout: 120000 });
  await lib.settle(page, watch);
}
async function exportNow(page, watch) {
  await page.evaluate(() => {
    window.__toasts = [];
    const box = document.getElementById('toast-box');
    new MutationObserver(() => window.__toasts.push(box.textContent)).observe(box,
      { childList: true, characterData: true, subtree: true, attributes: true });
  });
  await page.click(sel('export-button'));
  await page.waitForFunction(() => window.__toasts.some((t) => /내보냈습니다/.test(t)), null, { timeout: 120000 });
  await lib.settle(page, watch);
}

/** 실패 목록에서 그 이름의 [다시 시도]를 누릅니다(byKey 면 키보드로). 단추 열쇠를 돌려줍니다. */
async function retryByName(page, name, byKey) {
  const key = await page.evaluate((want) => {
    const item = Array.from(document.querySelectorAll('#batch-fail-box .batch-fail-item'))
      .find((n) => n.querySelector('.batch-fail-name').textContent === want);
    const b = item ? item.querySelector('button[data-batch-key^="retry:"]') : null;
    return b ? b.dataset.batchKey : null;
  }, name);
  if (!key) {
    throw new Error('실패 목록에 [다시 시도]가 없습니다: ' + name);
  }
  const selector = '#batch-fail-box button[data-batch-key="' + key + '"]';
  if (byKey) {
    await page.focus(selector);
    await page.keyboard.press('Enter');
  } else {
    await page.click(selector);
  }
  await page.waitForFunction(() => {
    const s = window.PlantimgApp.getState();
    return s.batch && s.batch.status === 'running';
  }, null, { timeout: 30000 }).catch(() => null);
  return key;
}

/** 지금 초점이 있는 표 머리글 단추와 그 초점 링(바깥 끝 = 단추 끝 ± (띄움 + 굵기))을 표 틀과 함께 잽니다. */
function headerRing() {
  const frame = document.getElementById('table-scroll');
  const box = frame.getBoundingClientRect();
  const a = document.activeElement;
  const b = a.getBoundingClientRect();
  const cs = getComputedStyle(a);
  const out = (parseFloat(cs.outlineOffset) || 0) + (parseFloat(cs.outlineWidth) || 0);
  return { text: a.textContent.trim(), boxLeft: Math.round(box.left), boxRight: Math.round(box.left + frame.clientWidth),
    boxTop: Math.round(box.top), left: Math.round(b.left), right: Math.round(b.right), top: Math.round(b.top),
    bottom: Math.round(b.bottom), outlineOffset: cs.outlineOffset, outlineWidth: cs.outlineWidth, outlineStyle: cs.outlineStyle,
    ringLeft: b.left - out, ringRight: b.right + out, ringTop: b.top - out,
    thTop: Math.round(a.closest('th').getBoundingClientRect().top), thHeight: Math.round(a.closest('th').getBoundingClientRect().height),
    compact: document.getElementById('object-table').classList.contains('is-compact') };
}

/** 표 머리글: 오른쪽 끝 머리글 단추에 초점을 주고, 단추와 그 초점 링이 굴리는 표 틀 안에 보이는지 잽니다(P8-03). */
async function headerFocus(page) {
  await page.evaluate(() => {
    document.getElementById('table-scroll').scrollLeft = 0;
  });
  await page.focus('#object-table-head th:nth-last-child(2) .th-button');
  await page.evaluate(() => {
    document.getElementById('table-scroll').scrollLeft = 0;
  });
  await page.keyboard.press('Tab');
  await page.waitForTimeout(300);
  const last = await page.evaluate(headerRing);
  const more = await page.evaluate(() => {
    const frame = document.getElementById('table-scroll');
    return { isLast: document.activeElement === document.querySelector('#object-table-head th:last-child .th-button'),
      scrollLeft: frame.scrollLeft, wide: frame.scrollWidth > frame.clientWidth };
  });
  // 첫 머리글('번호')로 돌아가 링이 틀 왼쪽·위 끝 안에 있는지(검증 재수정 VD-01)
  await page.focus('#object-table-head th:first-child .th-button');
  await page.waitForTimeout(200);
  const first = await page.evaluate(headerRing);
  return Object.assign(last, more, { first: first });
}

/** 좁은 꼴(두 줄) 머리글의 초점 링이 표 틀 위 끝 안에 있는지 잽니다(검증 재수정 VD-01). 색 범주·부분 영역 표는 표본을
    찍어야 나오므로, 분석한 종자 표에 같은 클래스(is-compact, renderTable 이 붙이는 것)만 붙여 CSS 로 생기는 꼴을 재고
    떼어 냅니다. 이름 아래 단위가 있는 첫 머리글(두 줄)에 초점을 줍니다. */
async function compactHeaderFocus(page, shotNow) {
  await page.evaluate(() => {
    document.getElementById('table-scroll').scrollLeft = 0;
    document.getElementById('table-scroll').scrollTop = 0;
    document.getElementById('object-table').classList.add('is-compact');
  });
  await page.waitForTimeout(200);
  await page.focus('#object-table-head th:not(.col-label):not(.col-note) .th-button:has(.th-unit)');
  await page.keyboard.press('Shift+Tab');
  await page.keyboard.press('Tab');
  await page.waitForTimeout(200);
  const ring = await page.evaluate(headerRing);
  ring.unitBelow = await page.evaluate(() => {
    const a = document.activeElement;
    const n = a.querySelector('.th-name').getBoundingClientRect();
    const u = a.querySelector('.th-unit').getBoundingClientRect();
    return u.top >= n.bottom - 0.5;
  });
  await shotNow();
  await page.evaluate(() => document.getElementById('object-table').classList.remove('is-compact'));
  return ring;
}

/** 실패 목록에서 사진 이름을 누릅니다(읽지 못하는 사진). 지금 사진이 비고 가운데 칸에 글이 뜰 때까지 기다립니다. */
async function clickFailName(page, watch, name) {
  const at = await page.evaluate((want) => {
    const b = Array.from(document.querySelectorAll('#batch-fail-box .batch-fail-name')).find((n) => n.textContent.trim() === want);
    if (!b) {
      return null;
    }
    b.setAttribute('data-p8-pick', '1');
    return true;
  }, name);
  if (!at) {
    throw new Error('실패 목록에 이름이 없습니다: ' + name);
  }
  await page.click('#batch-fail-box [data-p8-pick="1"]');
  await page.waitForFunction(() => {
    const s = window.PlantimgApp.getState();
    return !s.currentId && !s.loading && !document.getElementById('stage-message').hidden;
  }, null, { timeout: 60000 });
  await lib.settle(page, watch);
}

/** 구획 버튼의 고르지 않은 칸에 초점을 두고 Ctrl+S 로 내보낸 뒤 초점이 어디로 가는지 잽니다(검증 재수정 VF-01). */
async function exportFromSeg(page, watch, groupId) {
  const before = await page.evaluate((g) => {
    const b = document.querySelector('#' + g + ' .seg:not([aria-checked="true"]):not(:disabled)');
    b.focus();
    window.__toasts = [];
    const box = document.getElementById('toast-box');
    new MutationObserver(() => window.__toasts.push(box.textContent)).observe(box,
      { childList: true, characterData: true, subtree: true, attributes: true });
    return { value: b.dataset.value || '', active: document.activeElement === b,
      checked: document.querySelector('#' + g + ' .seg[aria-checked="true"]').dataset.value || '' };
  }, groupId);
  await page.keyboard.press('Control+s');
  await page.waitForFunction(() => window.__toasts.some((t) => /내보냈습니다/.test(t)), null, { timeout: 120000 });
  await lib.settle(page, watch);
  await page.waitForTimeout(200);
  const after = await page.evaluate((g) => {
    const a = document.activeElement;
    return { tag: a.tagName, id: a.id || '', inGroup: Boolean(a.closest('#' + g)), value: a.dataset ? a.dataset.value || '' : '',
      checked: a.getAttribute('aria-checked') || '' };
  }, groupId);
  return { before: before, after: after };
}

/** 표본 범주 줄의 [이름 바꾸기]·[지우기]: 잘리거나 서로·줄 밖과 겹치지 않는지 잽니다(P8-04). */
async function categoryRows(page) {
  return page.evaluate(() => Array.from(document.querySelectorAll('#sample-category-list .category-row')).map((row) => {
    const rr = row.getBoundingClientRect();
    const btns = Array.from(row.querySelectorAll('.btn-quiet')).map((b) => {
      const r = b.getBoundingClientRect();
      return { text: b.textContent.trim(), left: r.left, right: r.right, top: r.top, bottom: r.bottom,
        clipped: b.scrollWidth > b.clientWidth + 1 || b.scrollHeight > b.clientHeight + 1 };
    });
    let overlap = 0;
    for (let i = 0; i < btns.length; i++) {
      for (let j = i + 1; j < btns.length; j++) {
        const a = btns[i];
        const c = btns[j];
        const w = Math.min(a.right, c.right) - Math.max(a.left, c.left);
        const h = Math.min(a.bottom, c.bottom) - Math.max(a.top, c.top);
        if (w > 0.5 && h > 0.5) {
          overlap += 1;
        }
      }
    }
    return { name: row.dataset.category, rowLeft: rr.left, rowRight: rr.right, buttons: btns, overlap: overlap,
      outside: btns.filter((b) => b.left < rr.left - 0.5 || b.right > rr.right + 0.5).length,
      sameLine: btns.length < 2 || Math.abs(btns[0].top - btns[btns.length - 1].top) < 1 };
  }));
}

/** 재확인 NF-01: 사진 목록의 굴린 자리와 지금 사진 줄이 목록 칸 안에 보이는지 잽니다. toBottom 이면 먼저 목록을 끝까지
    굴립니다(사용자가 굴린 것과 같은 자리 바꿈. 화면을 다시 그리게 하는 일은 하지 않습니다). */
async function listScroll(page, toBottom) {
  if (toBottom) {
    await page.$eval('#file-list', (n) => { n.scrollTop = n.scrollHeight; });
    await page.waitForTimeout(200);
  }
  return page.evaluate(() => {
    const list = document.getElementById('file-list');
    const cur = document.querySelector('#file-list .file-item[aria-selected="true"]');
    const lb = list.getBoundingClientRect();
    const cb = cur ? cur.getBoundingClientRect() : null;
    const b = window.PlantimgApp.getState().batch;
    return {
      scrollTop: Math.round(list.scrollTop),
      maxScroll: list.scrollHeight - list.clientHeight,
      currentInList: cb ? (cb.top >= lb.top - 1 && cb.bottom <= lb.bottom + 1) : null,
      status: b ? b.status : null,
      done: b && b.done !== null ? Number(b.done) : null,
    };
  });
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
    const gate = config.gate;
    await lib.openPage(page, config.url);
    report.steps.s0_empty = await look(page);                       // P8-22: 빈 목록은 Tab 으로 가지 않음

    // ---- A) 실패 많은 폴더 ----
    await lib.pastePath(page, 'path-input', config.folder);
    await page.waitForFunction((n) => document.querySelectorAll('#file-list .file-item').length >= n, config.count,
      { timeout: 30000 });
    await lib.settle(page, watch);
    report.steps.s1_listed = await look(page);
    // P8-09: 읽지 못하는 사진을 고름
    await clickBroken(page, watch, config.broken);
    report.steps.s2_broken_pick = await look(page);
    await shot(page, 'p8_s2_깨진사진_고름');
    // 첫 사진을 분석
    await clickFile(page, config.first);
    await lib.waitTiles(page);
    await page.click(sel('analyze-button'));
    await lib.waitStatus(page, 'analyzed');
    await lib.settle(page, watch);
    report.steps.s3_first_analyzed = await look(page);
    // P8-03: 1100 px 에서 표가 가로로 넘칩니다
    await page.setViewportSize({ width: 1100, height: 700 });
    await page.waitForTimeout(400);
    report.steps.s3_header = await headerFocus(page);
    report.steps.s3_header_compact = await compactHeaderFocus(page, () => shot(page, 'p8_s3_좁은꼴_머리글_초점'));
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.waitForTimeout(300);
    // 검증 재수정 VF-01: 구획 버튼(임계값 방법)의 고르지 않은 칸에서 Ctrl+S → 초점은 그 묶음의 고른 칸.
    // 축척이 있는 첫 사진만 분석한 때라 내보내기가 됩니다(뒤의 내보내기 알림은 그때 다시 정해집니다)
    report.steps.s3b_export_from_seg = await exportFromSeg(page, watch, 'method-control');
    // P8-15: 읽지 못하는 사진을 고른 동안 내보낼 사진이 있으면 [내보내기]가 채운 단추
    await clickBroken(page, watch, config.broken);
    report.steps.s6_broken_with_analyzed = await look(page);
    await shot(page, 'p8_s6_깨진사진_내보내기채움');

    // 모두 분석(P8-07·08·16)
    await clickFile(page, config.first);
    await lib.settle(page, watch);
    resetGate(gate);
    await page.click('#batch-box button[data-batch-key="start"]');
    await page.waitForFunction(() => window.PlantimgApp.getState().batchPlan === true, null, { timeout: 30000 });
    await lib.settle(page, watch);
    report.steps.s7_plan = await look(page);
    // 실제로 틸블루로 채워 그려진 단추(계산된 바탕색, 켜진 토글 제외. 화면 감사 tools/phase4_lib.js 와 같은 잣대, P8-15)
    report.steps.s7_plan.filledButtons = (await lib.designAudit(page)).filledButtons;
    await page.click('#batch-box button[data-batch-key="begin"]');
    await waitGate(gate, 1);
    // 재확인 NF-01: 모두 분석이 도는 동안 사용자가 굴린 사진 목록이 진행 갱신마다 지금 사진 쪽으로 되돌아가지 않습니다.
    // 1100 × 600 은 목록이 넘쳐 굴릴 수 있는 크기입니다. 창 크기를 바꾼 뒤(배치가 바뀜) 굴리고, 한 장을 보내 진행을 갱신합니다
    await page.setViewportSize({ width: 1100, height: 600 });
    await page.waitForTimeout(400);
    report.steps.n1_scrolled = await listScroll(page, true);
    fs.writeFileSync(gateFile(gate, 'go_1'), '');
    await page.waitForFunction((d) => {
      const b = window.PlantimgApp.getState().batch;
      return Boolean(b && b.done !== null && Number(b.done) > d);
    }, report.steps.n1_scrolled.done, { timeout: 30000 });
    await page.waitForTimeout(500);
    report.steps.n1_after_progress = await listScroll(page, false);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.waitForTimeout(300);
    releaseAll(gate);
    await waitBatchDone(page, watch);
    report.steps.s8_done_1440 = await look(page);
    await shot(page, 'p8_s8_모두분석끝_1440x900');
    for (const [w, h] of [[1100, 700], [1100, 600]]) {
      await page.setViewportSize({ width: w, height: h });
      await page.waitForTimeout(400);
      report.steps['s9_done_' + w + 'x' + h] = await look(page);
      await shot(page, 'p8_s9_모두분석끝_' + w + 'x' + h);
    }
    // P8-08: 실패 목록을 펼쳐 위 칸이 커져도 지금 사진 줄이 보임
    const more = await page.$('#batch-fail-box button[data-batch-key="more"]');
    if (more) {
      await more.click();
      await page.waitForTimeout(400);
    }
    report.steps.s10_more_1100x600 = await look(page);
    // 검증 재수정 VD-03: 1100 × 720 에서 실패 목록의 이름을 눌러 읽지 못한 사진을 고르면 그 줄이 보입니다
    await page.setViewportSize({ width: 1100, height: 720 });
    await page.waitForTimeout(300);
    await clickFailName(page, watch, config.broken2);
    report.steps.s10b_failpick_1100x720 = await look(page);
    await shot(page, 'p8_s10b_실패목록에서_고름_1100x720');
    await clickFile(page, config.first);
    await lib.settle(page, watch);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.waitForTimeout(300);

    // P8-10·P8-11: 실패한 사진이 빠진 채 내보낸 뒤, 그 사진을 고쳐 [다시 시도]로 분석함
    await exportNow(page, watch);
    report.steps.s13_exported = await look(page);
    await shot(page, 'p8_s13_내보냄_알림');
    fs.copyFileSync(path.join(config.folder, config.first), path.join(config.folder, config.broken));
    await retryByName(page, config.broken);
    await waitBatchDone(page, watch);
    report.steps.s14_fixed_retried = await look(page);
    await shot(page, 'p8_s14_다시시도_성공_알림');
    // P8-23: 다른 한 장을 다시 시도(또 실패) → 초점이 그 항목의 [다시 시도]로
    report.steps.s11_retry_key = await retryByName(page, config.broken2, true);
    await waitBatchDone(page, watch);
    await page.waitForTimeout(200);
    report.steps.s12_retry_done = await look(page);
    report.watch.a = watch.summary();

    // ---- B) 직접 그리기 폴더(P8-04·P8-06) ----
    await lib.pastePath(page, 'path-input', config.draw);
    await page.waitForFunction((n) => document.querySelectorAll('#file-list .file-item').length >= n, config.count + 3,
      { timeout: 30000 });
    await lib.settle(page, watch);
    await clickFile(page, config.drawFirst);
    await lib.settle(page, watch);
    await lib.waitTiles(page);
    await chooseRecipe(page, watch, '배 면적비');
    for (const [w, h] of [[1440, 900], [1100, 700]]) {
      await page.setViewportSize({ width: w, height: h });
      await page.waitForTimeout(300);
      report.steps['t1_categories_' + w] = await categoryRows(page);
    }
    await shot(page, 'p8_t1_범주줄_1100x700');
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.waitForTimeout(300);
    // P8-06: 구획 버튼(부분 영역 출처)을 화살표 키로 바꾸면 초점이 그 무리에 남습니다
    await page.focus('#part-source-control .seg[aria-checked="true"]');
    const before = await page.evaluate(() => window.PlantimgApp.getState().parts.source);
    await page.keyboard.press('ArrowRight');
    await page.waitForFunction((b) => window.PlantimgApp.getState().parts.source !== b, before, { timeout: 30000 });
    await lib.settle(page, watch);
    report.steps.t2_seg_before = before;
    report.steps.t2_seg_after = await look(page);
    report.watch.b = watch.summary();
  } catch (e) {
    report.error = String((e && e.stack) || e);
    if (page) {
      try {
        report.steps.zz_error = await look(page);
        await shot(page, 'p8_zz_error');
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
