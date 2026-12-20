#!/usr/bin/env node
'use strict';
/*
 * 시험 도구 확인: tools/phase4_lib.js 의 Watch 가 '답을 기다리는 요청 수(inflight)'를 새로 고침 뒤에도 바르게 세는지 봅니다.
 *
 * 까닭(2026-12-20, Phase 6 전체 시험의 3.11 한 판에서 Phase 4 흐름의 left_out_reload 단계가 30 초 동안 '답을 기다리는
 * 요청 1개'로 멈춤): 이 컨테이너의 Playwright 1.63 + Chromium 에서는 문서가 보낸 요청이 답을 받기 전에 page.reload()
 * 로 끊기면 'request' 사건만 오고 'requestfinished'·'requestfailed' 는 오지 않습니다(response() 도 끝나지 않음).
 * 앱은 5 초마다 /api/ping 을 보내므로, 그 요청이 새로 고침과 겹치면 inflight 가 1 로 남았습니다.
 *
 * 작은 서버(이 파일 안)를 띄우고 네 경우를 돌려 보고 JSON 을 씁니다. 판정은 tests/integration/test_watch_reload.py 가 합니다.
 *   get_orphan   : 느린 GET 이 걸린 채 새로 고침 → 새 문서가 뜬 뒤 inflight 0, orphaned 에 그 GET
 *   post_kept    : 느린 POST 가 걸린 채 새로 고침 → 서버 쪽 효과가 있을 수 있으므로 그대로 셈(inflight 1), waitingList 에 그 POST
 *   new_doc_get  : 새 문서가 보낸 느린 GET 은 답이 올 때까지 셈(1 → 0)
 *   plain        : 새로 고침 없이 끝난 요청은 0
 * 쓰는 법: node tools/watch_reload_check.js --report <보고.json>
 */
const fs = require('fs');
const http = require('http');
const path = require('path');
const lib = require(path.join(__dirname, 'phase4_lib.js'));

const SLOW_MS = 1500;

function argOf(name) {
  const i = process.argv.indexOf(name);
  return i >= 0 ? process.argv[i + 1] : null;
}

function startServer() {
  const server = http.createServer((req, res) => {
    if (req.url.startsWith('/slow')) {
      req.resume();
      setTimeout(() => {
        res.writeHead(200, { 'content-type': 'application/json' });
        res.end('{}');
      }, SLOW_MS);
      return;
    }
    if (req.url.startsWith('/fast')) {
      res.writeHead(200, { 'content-type': 'application/json' });
      res.end('{}');
      return;
    }
    res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
    res.end('<!doctype html><html><body>확인<script>'
      + 'window.getSlow=()=>fetch("/slow?get="+Math.random(),{cache:"no-store"});'
      + 'window.postSlow=()=>fetch("/slow?post="+Math.random(),{method:"POST",body:"x",cache:"no-store"});'
      + 'window.getFast=()=>fetch("/fast?"+Math.random(),{cache:"no-store"});'
      + '</script></body></html>');
  });
  return new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server)));
}

async function main() {
  const reportPath = argOf('--report');
  const report = { error: null, cases: {} };
  let browser = null;
  let server = null;
  try {
    const { chromium } = lib.loadPlaywright();
    server = await startServer();
    const base = 'http://127.0.0.1:' + server.address().port + '/';
    browser = await chromium.launch();
    const page = await browser.newPage();
    const watch = new lib.Watch(page, base);
    await page.goto(base);
    await page.waitForTimeout(300);
    const list = () => (typeof watch.waitingList === 'function' ? watch.waitingList() : null);
    const orphaned = () => (Array.isArray(watch.orphaned) ? watch.orphaned.slice() : null);

    // plain: 끝난 요청은 0
    await page.evaluate(() => window.getFast());
    await page.waitForTimeout(300);
    report.cases.plain = { inflight: watch.inflight };

    // get_orphan: 느린 GET 이 걸린 채 새로 고침
    await page.evaluate(() => { window.getSlow(); });
    await page.waitForTimeout(100);
    const getBefore = watch.inflight;
    await page.reload();
    await page.waitForTimeout(SLOW_MS + 800);
    report.cases.get_orphan = { before: getBefore, inflight: watch.inflight, pending: list(), orphaned: orphaned() };

    // new_doc_get: 새 문서의 느린 GET 은 답이 올 때까지 셈
    await page.evaluate(() => { window.getSlow(); });
    await page.waitForTimeout(100);
    const during = watch.inflight;
    await page.waitForTimeout(SLOW_MS + 800);
    report.cases.new_doc_get = { during: during, after: watch.inflight };

    // post_kept: 느린 POST 가 걸린 채 새로 고침(맨 끝에 둡니다: 셈이 남으므로)
    await page.evaluate(() => { window.postSlow(); });
    await page.waitForTimeout(100);
    await page.reload();
    await page.waitForTimeout(SLOW_MS + 800);
    report.cases.post_kept = { inflight: watch.inflight, pending: list() };

    // summary: 기존 Watch 의 '알렸는데 오지 않은 응답'(pending()·summary())이 그대로 도는지(2026-12-20, 새 셈의 이름이
    // 이 함수를 덮어 흐름 시험 9개가 'this.pending is not a function' 으로 멈췄던 것을 다시 막습니다)
    watch.expect(404, 'GET', /^\/never-called$/);
    const sum = watch.summary();
    report.cases.summary = { pending: sum.pending, requests: sum.requests };
  } catch (e) {
    report.error = String((e && e.stack) || e);
  } finally {
    if (browser) {
      await browser.close();
    }
    if (server) {
      server.close();
    }
  }
  const text = JSON.stringify(report, null, 1);
  if (reportPath) {
    fs.writeFileSync(reportPath, text, 'utf-8');
  } else {
    console.log(text);
  }
}

main();
