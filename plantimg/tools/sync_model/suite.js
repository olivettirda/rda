'use strict';
/* 시나리오 묶음을 차례로 돌려 시나리오마다 JSON 한 줄을 냅니다(tests/unit/test_app_sync_orders.py 가 읽음).
   쓰는 법: node suite.js <묶음|이름,이름…> [--secs 초] [--max 상태 수]
     묶음: quick(화면 하나 빠른 묶음 21개), quick2(화면 둘 4개), deep(화면 하나 깊은 묶음), deep2(화면 둘 깊은 묶음),
           must(화면 하나, 어김이 나와야 하는 것), must2(화면 둘, 어김이 나와야 하는 것)
     이름: 화면 하나 시나리오 이름. 화면 둘이면 앞에 'two:' 를 붙임(예: two:x9-lost-twice). 뒤에 '@초' 를 붙이면 그 시나리오만
           시간 한도를 바꿈(예: c10-bad-value-error@40)
   한 줄의 꼴: {name, two, states, ms, finished, stopped, violations: {검사 이름: 곳 수}, codes: [검사 이름의 앞 낱말], cf}
   finished: 시간·상태 한도에 걸리지 않고 끝까지 돌았는가 */
const SCENARIOS = require('./scenarios.js');

function codes(v) { return Array.from(new Set(Object.keys(v).map((k) => k.split(' ')[0]))).sort(); }

function one(name, secs, max) {
  const E = require('./explore.js');
  const sc0 = SCENARIOS.find((s) => s.name === name && s.client === 'new');
  if (!sc0) { throw new Error('모르는 시나리오: ' + name); }
  const r = E.run(Object.assign({}, sc0), { secs: secs, traces: 1, max: max || 3000000 });
  const v = {};
  for (const k of Object.keys(r.violations)) { v[k] = r.violations[k].count; }
  return { name: name, two: false, states: r.states, ms: r.ms, finished: !r.capped, stopped: r.capped ? '한도' : '', violations: v, codes: codes(v),
    cf: r.cf ? r.cf.mode : null };
}

function two(name, secs, max) {
  const E2 = require('./explore2.js');
  if (!E2.SC[name]) { throw new Error('모르는 화면 둘 시나리오: ' + name); }
  const r = E2.run(Object.assign({ name: name }, E2.SC[name]), { secs: secs, max: max || 1500000, traces: 1 });
  const v = {};
  for (const k of Object.keys(r.violations)) { v[k] = r.violations[k].count; }
  return { name: name, two: true, states: r.states, ms: r.ms, finished: !r.stopped, stopped: r.stopped || '', violations: v, codes: codes(v), cf: null };
}

function pick(what) {
  if (what === 'quick') { return SCENARIOS.QUICK.map((n) => ['one', n]); }
  if (what === 'quick2') { return SCENARIOS.QUICK2.map((n) => ['two', n]); }
  if (what === 'deep') { return SCENARIOS.DEEP.map((n) => ['one', n]); }
  if (what === 'deep2') { return SCENARIOS.DEEP2.map((n) => ['two', n]); }
  if (what === 'must') { return Object.keys(SCENARIOS.MUST_VIOLATE).map((n) => ['one', n]); }
  if (what === 'must2') { return Object.keys(SCENARIOS.MUST_VIOLATE2).map((n) => ['two', n]); }
  return what.split(',').map((n0) => {
    const [n, s] = n0.split('@');
    const item = n.startsWith('two:') ? ['two', n.slice(4)] : ['one', n];
    if (s) { item.push(Number(s)); }
    return item;
  });
}

module.exports = { one, two, pick };

if (require.main === module) {
  const args = process.argv.slice(2);
  const i = args.indexOf('--secs');
  const secs = i >= 0 ? Number(args[i + 1]) : 20;
  const j = args.indexOf('--max');
  const max = j >= 0 ? Number(args[j + 1]) : 0;
  for (const [kind, name, own] of pick(args[0] || 'quick')) {
    const s = own || secs;
    console.log(JSON.stringify(Object.assign(kind === 'two' ? two(name, s, max) : one(name, s, max), { secs: s })));
  }
}
