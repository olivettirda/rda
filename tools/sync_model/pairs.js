'use strict';
/* [재수정 3차 (ㅅ)] 짝 생성기: 사용자 동작 목록에서 두 동작의 '순서 있는 짝'을 모두 만들어, 짝마다 답을 쥐고 모든 차례를 돌립니다.

   동작 목록(ACTIONS)의 열여섯 가지에서 (앞 동작, 뒤 동작) 짝을 모두 만들고, 사진마다 둘로 나눕니다.
     같은 사진: 두 동작을 사진 A(분석함)에서 차례로.
     다른 사진: 앞 동작은 A 에서, 사진 B(분석 전)를 고른 뒤 뒤 동작은 B 에서(뒤 동작이 '사진 빼기'면 B 를 보며 목록의 A 를 뺌).
   그리고 시작 상태를 둘로 나눕니다.
     조용함: 화면이 A 를 읽고 조용해진 데서.
     분석 중: A 의 설정을 하나 바꿔 그 분석 요청이 가는 중인 데서(이어 내보내기·줄을 만드는 짝이 이 시작에서 생김).
   다른 창의 변경·끊김·작업 오류는 사용자 동작이 아니라 탐색기의 사건이라(아무 때나 일어남) 앞뒤 차례가 따로 없습니다: 그 짝은 한도만
   주고, 어느 차례로든 일어나게 둡니다. '다시 열기'는 뺀 사진을 다시 여는 걸음이 한도 없이 늘 열려 있어 '사진 빼기'와 같은 시나리오가
   되고, '물체 되살리기'는 서버 모형에 물체 번호가 없어(판 번호만 오름) '물체 빼기'와 같은 시나리오가 됩니다. 같은 시나리오는 한 번만
   돌립니다(짝 수와 돌린 시나리오 수를 함께 냄).
   짝마다 탐색기(explore.js 의 run)를 그대로 써서 조용한 상태·끝 상태의 불변식과 합류(CF)를 봅니다.

   쓰는 법: node pairs.js [--jobs N] [--secs 초] [--max 상태 수] [--only 이름,…] [--json 파일] [--list] [--quiet]
     --jobs: 함께 돌릴 node 일꾼 수(없으면 환경 변수 PLANTIMG_SYNC_JOBS, 그것도 없으면 min(4, CPU 수)). --max: 시나리오마다 상태 수 한도(60,000)
     --list: 짝과 시나리오만 적고 돌리지 않음.  --only: 그 시나리오만(이름은 --list 로 봄).
   끝 줄(JSON): {pairs, scenarios, states, orders, capped, cappedNames, timeCapped, timeCappedNames, violations: {검사: 곳 수}, cf: {differing}, ms}
   시나리오마다 한 줄(JSON): {name, pairs, states, orders, capped, timeCapped, violations, codes, cf, ms}
   capped 는 상태 수 한도(--max)에 걸린 것, timeCapped 는 시간 한도(--secs)에 걸린 것입니다(재수정 6차 R5-05) */
const path = require('path');
const { fork } = require('child_process');

const ACTIONS = [
  { key: 'change', name: '설정 바꾸기', per: 'toggle' },
  { key: 'number', name: '숫자 치기', per: 'number' },
  { key: 'manual', name: '[수동 값]', per: 'pick' },
  { key: 'scale', name: '축척', per: 'scale' },
  { key: 'analyze', name: '[분석]', per: 'analyze' },
  { key: 'exclude', name: '물체 빼기', per: 'edit' },
  { key: 'include', name: '물체 되살리기', per: 'edit' },
  { key: 'undo', name: '되돌리기', per: 'undo' },
  { key: 'redo', name: '다시 하기', per: 'redo' },
  { key: 'remove', name: '사진 빼기', per: 'remove' },
  { key: 'reopen', name: '다시 열기', per: 'remove' },
  { key: 'pick', name: '다른 사진 고르기', per: 'switch' },
  { key: 'save', name: 'Ctrl+S', per: 'export' },
  { key: 'other', name: '다른 창의 변경', env: 'other' },
  { key: 'lose', name: '끊김·다시 이어짐', env: 'lose' },
  { key: 'error', name: '작업 오류', env: 'err' },
  // [재수정 5차 R3-08·R4-06] 다른 창이 사진을 목록에서 뺌(사건. 5초 물음으로 알거나, 그 사진에 보낸 요청의 404 답으로 앎)
  { key: 'otherRemove', name: '다른 창이 사진 빼기', env: 'otherRemove' },
  // [재수정 7차 R6-05] 같은 폴더에 축척 적용(줄 명령). 예전 짝 생성기에 없어 폴더 적용이 줄에 선 다른 사진의 명령·예약을 앞지르는 꼴(R6-02 W1,
  // R6-03 W1b)을 보지 못했습니다. 이 동작이 든 시나리오는 B 도 분석한 사진(bAnalyzed)이고 축척이 A 와 다릅니다(bScale. 같으면 적용할 것이 없음)
  { key: 'folder', name: '같은 폴더에 적용', per: 'folder' },
];
// [재수정 4차 R3-08] 시작 상태 'line': A 의 물체를 하나 빼 그 편집 요청(줄 명령)이 가는 중인 데서. 지적 R3-01·R3-03·R3-06 의 꼴(편집의 답을
// 쥔 채 Ctrl+S·숫자·되돌리기·다른 창)이 이 시작에서 생깁니다(예전 두 시작으로는 줄 명령 뒤의 짝이 없었음)
const STARTS = ['quiet', 'running', 'line'];
const MODES = ['same', 'other'];

/** 짝 하나의 시나리오(탐색기의 꼴). 다른 사진 갈래가 뜻이 없는 짝(앞 동작이 사진 빼기이거나 둘 다 사건)이면 null.
    [재수정 4차 R3-08] 다른 사진 갈래에도 사건 짝을 둡니다: 사용자 동작을 A 에서 한 뒤 B 를 고르고, 사건은 아무 때나 일어남(예전에는 사건 짝이
    모두 같은 사진 갈래였음) */
function scenarioOf(a, b, mode, start) {
  const per = {};
  const order = [];
  const env = {};
  const add = (name) => { per[name] = (per[name] || 0) + 1; order.push(name); };
  if (start === 'running') { add('toggle'); }
  if (start === 'line') { add('edit'); }
  const users = [a, b].filter((x) => x.per);
  if (mode === 'other') {
    // [재수정 5차 R3-08] 앞 동작이 사진 빼기여도 다른 사진 갈래를 둡니다: A 를 뺀 뒤 B 를 고르고(빼기 답 앞이든 뒤든) 뒤 동작을 B 에서
    if (!users.length) { return null; }
    if (users.length === 2) {
      add(a.per);
      add('switch');
      add(b.per);
    } else {
      add(users[0].per);
      add('switch');
    }
  } else {
    for (const x of users) { add(x.per); }
  }
  for (const x of [a, b]) { if (x.env) { env[x.env] = (env[x.env] || 0) + 1; } }
  const sc = { client: 'new', maxActs: order.length, per: per, order: order, removeAny: true };
  if (per.folder) { sc.bAnalyzed = true; sc.bScale = 'sB'; }
  Object.assign(sc, env);
  finishEnv(sc, env, mode);
  sc.name = 'p-' + start + '-' + order.join('-') + (Object.keys(env).length ? '+' + Object.keys(env).sort().map((k) => k + env[k]).join('+') : '');
  return sc;
}

/** 사건의 덧붙임. 다른 창의 변경·빼기는 5초 물음으로 압니다(없으면 모르는 것이 정상: must 묶음).
    끊김은 분석·축척·사진 정보 요청만이 아니라 편집·되돌리기·다시 하기·목록에서 빼기·내보내기 요청에도 일어납니다(loseAll, 재수정 5차) */
function finishEnv(sc, env, mode) {
  if (env.other || env.otherRemove) { sc.tick = true; }
  if (env.lose) { sc.loseAll = true; }
  return sc;
}

/** [재수정 5차 R3-08] 다른 사진 갈래의 다른 창 사건은 사진 A(사용자가 떠난 사진)에서만 일어났습니다. 사용자가 옮겨 간 사진 B 에서 일어나는
    판('+onB')을 하나 더 돌립니다. 한 시나리오에서 A·B 둘 다 열면 차례가 늘어 한도(6만 상태·20초)에 걸리는 시나리오가 크게 늘어(처음 2분에
    12개) 둘로 나눴습니다 */
function onBOf(sc, mode) {
  if (mode !== 'other' || !(sc.other || sc.otherRemove)) { return null; }
  return Object.assign({}, sc, { per: Object.assign({}, sc.per), order: sc.order.slice(), otherImgs: ['B'], name: sc.name + '+onB' });
}

/* [재수정 5차 R3-08] 세 동작 꼴: 두 동작의 짝으로는 생기지 않는 꼴 가운데 재확인 4차가 찾은 것(Y2·Y3b·Y4·Y9·Y10·Y14)과 그 둘레.
   시작은 조용함. Ctrl+S 가 들면 '+flight' 판도 돌립니다(flightOf) */
const TRIPLE_MID = ['toggle', 'number', 'pick', 'scale', 'edit', 'undo', 'bad'];
function triples() {
  const out = [];
  const mk = (order, env) => {
    const per = {};
    for (const o of order) { per[o] = (per[o] || 0) + 1; }
    const sc = Object.assign({ client: 'new', maxActs: order.length, per: per, order: order.slice(), removeAny: true }, env || {});
    finishEnv(sc, env || {}, order.indexOf('switch') >= 0 ? 'other' : 'same');
    sc.name = 't3-' + order.join('-') + (env && Object.keys(env).length ? '+' + Object.keys(env).sort().map((k) => k + env[k]).join('+') : '');
    out.push(sc);
  };
  for (const b of TRIPLE_MID) {
    mk(['export', b, 'switch', 'switch']);                 // Y2 꼴: 잠금 동안 누름 → 떠났다가 돌아옴
    mk(['export', b, 'export']);                           // Y9 꼴: 잠금 동안 누름 → 다시 Ctrl+S
    mk([b, 'export', b === 'undo' ? 'edit' : 'undo']);     // Y4 꼴(다른 창과 함께도 아래에서)
  }
  for (const a of ['toggle', 'edit', 'scale']) {
    for (const b of ['undo', 'edit', 'export', 'scale']) {
      if (a === b) { continue; }
      mk([a, b], { other: 1 });                            // Y10·X9a(편집 → 축척)·X9b 꼴: 다른 창 변경과 두 동작
      mk([a, b], { otherRemove: 1 });                      // Y14 꼴: 다른 창 빼기와 두 동작
      mk([a, b], { lose: 1 });                             // Y3b 꼴: 끊김과 두 동작
    }
  }
  mk(['edit', 'export', 'undo'], { other: 1 });            // Y4
  mk(['export', 'toggle'], { otherRemove: 1 });            // Y14
  mk(['edit', 'export', 'edit'], { lose: 1 });             // Y3b
  // [재수정 7차 R6-04·R6-05] 끊김 둘(예전에는 하나뿐이라 한 번 다시 보내는 요청이 둘 다 잃는 꼴을 보지 못함. W5 꼴)
  for (const a of ['edit', 'scale', 'toggle']) { mk([a, a, 'export'], { lose: 2 }); mk([a, 'export'], { lose: 2 }); }
  return out;
}

/** [재수정 4차 R3-08] Ctrl+S 가 든 시나리오는 내보내기 요청이 가는 동안의 차례도 보는 판(exportFlight)을 하나 더 돌립니다. 예전 판(내보내기가
    나가는 걸음에 서버에 닿음)은 합류(CF)가 '내보냄/그만둠' 길을 견주고, 이 판은 POST 가 가는 동안 누른 것(R3-05)의 차례를 봅니다 */
function flightOf(sc) {
  if (!sc.per.export || sc.prompt) { return null; }
  return Object.assign({}, sc, { per: Object.assign({}, sc.per), order: sc.order.slice(), exportFlight: true, name: sc.name + '+flight' });
}

/** [재수정 7차 R6-05] 곧바로 닿음 판('+prompt'): 보낸 요청이 그 걸음에 서버에 닿게 하고(explore.js 의 promptArrive), 합류 검사가 사용자 동작·
    다른 창·작업 끝·끊김의 차례가 같은 길을 견줍니다. 예전 합류 검사는 서버 쪽 사건 차례가 같은 길만 견줘, 화면이 요청을 답까지 미뤄 서버
    차례가 바뀐 길(R6-01·R6-02·R6-03)을 견주지 않았습니다. '+flight' 판에는 두지 않습니다(내보내기 요청이 가는 동안을 보는 판이므로) */
function promptOf(sc) {
  if (sc.exportFlight) { return null; }
  return Object.assign({}, sc, { per: Object.assign({}, sc.per), order: sc.order.slice(), prompt: true, name: sc.name + '+prompt' });
}

/** 짝 전부와 돌릴 시나리오(같은 것은 하나로) */
function build() {
  const pairs = [];
  const byName = new Map();
  for (const start of STARTS) {
    for (const mode of MODES) {
      for (const a of ACTIONS) {
        for (const b of ACTIONS) {
          const sc = scenarioOf(a, b, mode, start);
          if (!sc) { continue; }
          pairs.push({ a: a.key, b: b.key, mode: mode, start: start, scenario: sc.name });
          const onB = onBOf(sc, mode);
          for (const one of [sc, flightOf(sc), onB, onB && flightOf(onB), promptOf(sc), onB && promptOf(onB)]) {
            if (!one) { continue; }
            if (!byName.has(one.name)) { byName.set(one.name, Object.assign(one, { pairs: [] })); }
            byName.get(one.name).pairs.push(a.key + '>' + b.key + '@' + mode);
          }
        }
      }
    }
  }
  // [재수정 5차] 세 동작 꼴(짝이 아니므로 pairs 수에는 넣지 않고 시나리오로만)
  const tri = [];
  for (const sc of triples()) {
    for (const one of [sc, flightOf(sc), promptOf(sc)]) {
      if (!one || byName.has(one.name)) { continue; }
      byName.set(one.name, Object.assign(one, { pairs: ['세 동작'] }));
      tri.push(one.name);
    }
  }
  return { pairs: pairs, scenarios: Array.from(byName.values()), triples: tri };
}

function codes(v) { return Array.from(new Set(Object.keys(v).map((k) => k.split(' ')[0]))).sort(); }

function runOne(sc, secs, max) {
  const E = require('./explore.js');
  const t0 = Date.now();
  const r = E.run(Object.assign({}, sc), { secs: secs, max: max, traces: 1 });
  const v = {};
  const traces = {};
  for (const k of Object.keys(r.violations)) { v[k] = r.violations[k].count; traces[k] = r.violations[k].traces[0] || []; }
  // [재수정 6차 R5-05] capped 는 상태 수 한도에 걸린 것만(그 수는 탐색의 넓이로 정해짐). 시간 한도에 걸린 것(timeCapped)은 PC 부하에
  // 따라 달라 따로 셉니다(시간 한도에 걸리면 그 시나리오는 상태 수 한도까지도 못 본 것)
  return { name: sc.name, pairs: sc.pairs.length, states: r.states, orders: r.paths, capped: Boolean(r.capped) && r.capReason === 'max',
    timeCapped: Boolean(r.capped) && r.capReason === 'secs', violations: v, codes: codes(v),
    cf: r.cf ? { mode: r.cf.mode, differing: r.cf.differing } : null, traces: traces, ms: Date.now() - t0 };
}

function main() {
  const args = process.argv.slice(2);
  const arg = (name, dflt) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : dflt; };
  const all = build();
  let list = all.scenarios;
  const only = arg('--only', '');
  if (only) { const want = only.split(','); list = list.filter((s) => want.indexOf(s.name) >= 0); }
  if (args.indexOf('--list') >= 0) {
    for (const s of list) { console.log(JSON.stringify({ name: s.name, pairs: s.pairs })); }
    console.log(JSON.stringify({ pairs: all.pairs.length, scenarios: list.length }));
    return;
  }
  const jobs = Math.max(1, Number(arg('--jobs', process.env.PLANTIMG_SYNC_JOBS || Math.min(4, require('os').cpus().length))) || 1);
  const secs = Number(arg('--secs', 20));
  const max = Number(arg('--max', 60000));
  const quietOut = args.indexOf('--quiet') >= 0;
  const t0 = Date.now();
  const results = [];
  // 일꾼 jobs 개가 시나리오를 하나씩 받아 돌림(무거운 시나리오가 한 일꾼에 몰리지 않게 그때그때 나눠 줌)
  let next = 0;
  let live = 0;
  const finish = () => {
    const sum = { pairs: all.pairs.length, scenarios: results.length, states: 0, orders: 0, capped: 0, cappedNames: [], timeCapped: 0, timeCappedNames: [],
      violations: {}, cfDiffering: 0, ms: Date.now() - t0 };
    let big = BigInt(0);
    for (const r of results) {
      sum.states += r.states;
      if (r.orders) { big += BigInt(r.orders); }
      if (r.capped) { sum.capped += 1; sum.cappedNames.push(r.name + '(' + r.states + ')'); }
      if (r.timeCapped) { sum.timeCapped += 1; sum.timeCappedNames.push(r.name + '(' + r.states + ')'); }
      for (const k of Object.keys(r.violations)) { sum.violations[k] = (sum.violations[k] || 0) + r.violations[k]; }
      if (r.cf && r.cf.differing) { sum.cfDiffering += r.cf.differing; }
    }
    sum.orders = big.toString();
    if (arg('--json', '')) { require('fs').writeFileSync(arg('--json', ''), JSON.stringify({ summary: sum, results: results }, null, 1)); }
    console.log(JSON.stringify(sum));
  };
  const startWorker = () => {
    const w = fork(path.join(__dirname, 'pairs.js'), ['--worker'], { stdio: ['ignore', 'inherit', 'inherit', 'ipc'] });
    live += 1;
    const give = () => {
      if (next >= list.length) { w.send({ stop: true }); return; }
      w.send({ sc: list[next], secs: secs, max: max });
      next += 1;
    };
    w.on('message', (r) => {
      results.push(r);
      if (!quietOut || r.codes.length || r.capped || r.timeCapped) { console.log(JSON.stringify(Object.assign({}, r, { traces: r.codes.length ? r.traces : undefined }))); }
      give();
    });
    w.on('exit', (code) => {
      live -= 1;
      if (code !== 0) { console.error('일꾼이 ' + code + ' 로 끝남'); process.exitCode = 1; }
      if (live === 0) { finish(); }
    });
    give();
  };
  for (let i = 0; i < Math.min(jobs, list.length); i += 1) { startWorker(); }
  if (!list.length) { finish(); }
}

if (require.main === module) {
  if (process.argv.indexOf('--worker') >= 0) {
    process.on('message', (m) => {
      if (m.stop) { process.exit(0); }
      process.send(runOne(m.sc, m.secs, m.max));
    });
  } else {
    main();
  }
}

module.exports = { ACTIONS, STARTS, MODES, scenarioOf, flightOf, promptOf, build, runOne };
