"""[재수정 3차 (ㅅ), 재수정 4차 R3-08 에서 넓힘] 짝 시험: 사용자 동작 두 개의 '순서 있는 짝'을 모두 돌림(PHASE4_PLAN 24.8·24.14·24.15).

tools/sync_model/pairs.js 가 사용자 동작 열여섯 가지(설정 바꾸기, 숫자 치기, [수동 값], 축척, [분석], 물체 빼기, 물체 되살리기,
되돌리기, 다시 하기, 사진 빼기, 다시 열기, 다른 사진 고르기, Ctrl+S, 다른 창의 변경, 끊김·다시 이어짐, 작업 오류)에서 (앞, 뒤)
짝을 모두 만들고, 같은 사진·다른 사진 갈래와 세 시작(조용한 시작·분석 중 시작·줄 명령이 가는 중인 시작 'line')으로 나눠, 짝마다
탐색기(explore.js)로 답이 닿는 모든 차례를 돌립니다. 다른 사진 갈래에도 사건 짝(다른 창·끊김·작업 오류)을 둡니다. Ctrl+S 가 든
시나리오는 내보내기 요청이 가는 동안의 차례도 보는 판('+flight')을 하나 더 돌립니다. 같은 시나리오가 되는 짝은 한 번만 돌립니다
(짝 1,395, 시나리오 1,041. 재수정 3차는 짝 798, 시나리오 540).

이 파일이 보는 것:
- 짝과 시나리오 수가 적어 둔 것과 같고, 열여섯 동작이 모두 앞에도 뒤에도 나오며, 세 시작·두 갈래가 모두 있고 '+flight' 판이 있다.
- 짝 전부를 돌려 어김 0, 합류(CF)에서 끝 상태가 다른 차례 0(끝 상태에는 내보낸 사진 묶음과 사진마다 내보낸 내용이 듦). 상태 수
  합이 하한 이상(헐거워져 탐색이 줄면 실패).
- 상태 수 한도(시나리오마다 60,000)에 걸려 멈춘 시나리오의 수와 이름을 출력하고, 그 수가 적어 둔 상한 이하다.
- 혼자 돌릴 때 360초 안(일꾼 수는 PLANTIMG_SYNC_JOBS, 없으면 min(4, CPU 수). 일꾼이 4보다 적으면 한도를 그만큼 늘림).

고친 줄을 되돌린 변종이 짝의 시나리오에서 잡히는지는 test_app_sync_orders.py(R3·R4 변종)가 봅니다.
node 가 없으면 건너뜁니다. 환경 변수 PLANTIMG_REQUIRE_BROWSER=1 을 주면 건너뛰지 않고 실패합니다.
"""

import json
import os
import shutil
import subprocess
import tempfile
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOLS = os.path.join(ROOT, "tools", "sync_model")
NODE = shutil.which("node")
REQUIRE_BROWSER = "PLANTIMG_REQUIRE_BROWSER"

PAIRS = 1395                          # 재수정 3차 798(세 시작 'line'·다른 사진 갈래의 사건 짝을 더함)
SCENARIOS = 1041                      # 재수정 3차 540('+flight' 판 141 포함)
FLIGHT = 141
MAX_STATES = 60000
LIMIT_S = 360.0                       # 재수정 3차 150초(잰 78.9초). 넓힌 뒤 잰 236초의 약 1.5 배
FULL_JOBS = 4
# 고친 sync.js 로 혼자 돌려 잰 값(2026-12-12 재수정 4차, 3.13 과 같은 PC, 일꾼 4, 236초): 상태 합 3,216,546, 차례 수
# 64,901,881,508,551, 한도에 걸린 시나리오 24 개(모두 분석 중 시작 또는 줄 명령 시작 + 다른 창·끊김·사진 옮기기 둘, 또는 조용한
# 시작의 숫자 → 옮김 + 다른 창 하나). 고치기 전 sync.js(dfa2867)로는 PLAN 24.15 의 어김(I9s·I9e·CF·I3f·I6r·I6s·I4r 등).
# 재수정 3차(짝 798)에서 잰 값은 상태 1,430,340, 한도 7 이었습니다.
# 하한은 상태 합의 90 %, 한도에 걸린 수의 상한은 잰 수 + 2(한도에 걸리는 것은 상태 수로 정해지므로 늘면 탐색이 넓어진 것)
STATES_MEASURED = 3216546
CAPPED_MEASURED = 24
STATES_MIN = int(STATES_MEASURED * 0.9)
CAPPED_MAX = CAPPED_MEASURED + 2
ACTIONS = ("change", "number", "manual", "scale", "analyze", "exclude", "include", "undo", "redo", "remove", "reopen", "pick", "save",
           "other", "lose", "error")


def _need_node():
    if NODE is None:
        if os.environ.get(REQUIRE_BROWSER) == "1":
            pytest.fail("node 가 없어 짝 시험을 돌릴 수 없습니다. %s=1 이므로 건너뛰지 않습니다." % REQUIRE_BROWSER)
        pytest.skip("node 가 없습니다.")


def _jobs():
    try:
        n = int(os.environ.get("PLANTIMG_SYNC_JOBS", "0"))
    except ValueError:
        n = 0
    return max(1, n or min(FULL_JOBS, os.cpu_count() or 1))


def _node(args, timeout):
    res = subprocess.run([NODE] + args, cwd=TOOLS, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    assert res.returncode == 0, "node %s 실패\n%s\n%s" % (" ".join(args), res.stdout[-3000:], res.stderr[-3000:])
    return [json.loads(line) for line in res.stdout.splitlines() if line.strip().startswith("{")]


def test_짝과_시나리오가_열여섯_동작의_순서_있는_짝을_모두_덮는다():
    _need_node()
    probe = ("const P = require('./pairs.js'); const b = P.build();"
             "console.log(JSON.stringify({ pairs: b.pairs, scenarios: b.scenarios.map((s) => s.name) }));")
    got = _node(["-e", probe], 60)[0]
    assert len(got["pairs"]) == PAIRS
    assert len(set(got["scenarios"])) == len(got["scenarios"]) == SCENARIOS
    firsts = {p["a"] for p in got["pairs"]}
    seconds = {p["b"] for p in got["pairs"]}
    assert firsts == set(ACTIONS) and seconds == set(ACTIONS)
    # 사용자 동작 둘의 짝은 (앞, 뒤)와 (뒤, 앞)이 모두 있고, 같은 사진 갈래는 조용한 시작·분석 중 시작 둘 다 있음
    users = [a for a in ACTIONS if a not in ("other", "lose", "error")]
    have = {(p["a"], p["b"], p["mode"], p["start"]) for p in got["pairs"]}
    for a in users:
        for b in users:
            for start in ("quiet", "running"):
                assert (a, b, "same", start) in have, (a, b, start)
    # 다른 사진 갈래: 앞 동작이 사진 빼기·다시 열기가 아니면 모두
    for a in users:
        for b in users:
            if a not in ("remove", "reopen"):
                assert (a, b, "other", "quiet") in have, (a, b)
    # [재수정 4차 R3-08] 줄 명령이 가는 중인 시작('line')도 같은 사진 짝 모두, 다른 사진 갈래에도 사건 짝(사용자 동작 → 사건, 사건 → 사용자 동작)
    for a in users:
        for b in users:
            assert (a, b, "same", "line") in have, (a, b)
    for ev in ("other", "lose", "error"):
        for u in users:
            if u not in ("remove", "reopen"):     # 사진을 빼는 동작 뒤에는 다른 사진 갈래가 뜻이 없음(같은 사진 갈래에 있음)
                for start in ("quiet", "running", "line"):
                    assert (u, ev, "other", start) in have and (ev, u, "other", start) in have, (u, ev, start)
    # Ctrl+S 가 든 시나리오마다 내보내기 요청이 가는 동안의 차례도 보는 판이 있음
    names = set(got["scenarios"])
    flights = [n for n in names if n.endswith("+flight")]
    assert len(flights) == FLIGHT, len(flights)
    for n in flights:
        assert n[:-len("+flight")] in names, n


def test_짝_전부가_어김_없이_돌고_한도에_걸린_수를_알린다():
    _need_node()
    jobs = _jobs()
    limit = LIMIT_S * max(1.0, FULL_JOBS / float(jobs))
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "pairs.json")
        t0 = time.monotonic()
        rows = _node(["pairs.js", "--jobs", str(jobs), "--max", str(MAX_STATES), "--quiet", "--json", out], limit + 120)
        took = time.monotonic() - t0
        with open(out, encoding="utf-8") as f:
            full = json.load(f)
    s = rows[-1]
    print("짝 시험: 짝 %d, 시나리오 %d, 상태 %d, 차례 %s, 한도에 걸림 %d, 어김 %s, %.1f초(일꾼 %d)"
          % (s["pairs"], s["scenarios"], s["states"], s["orders"], s["capped"], s["violations"], took, jobs))
    for name in s["cappedNames"]:
        print("  한도에 걸림: " + name)
    bad = ["%s: 어김 %s" % (r["name"], r["violations"]) for r in full["results"] if r["violations"]]
    assert not bad, "\n".join(bad[:20])
    assert s["violations"] == {} and s["cfDiffering"] == 0, s
    assert s["pairs"] == PAIRS and s["scenarios"] == SCENARIOS, s
    assert s["states"] >= STATES_MIN, "상태 합 %d < 하한 %d" % (s["states"], STATES_MIN)
    assert s["capped"] <= CAPPED_MAX, "한도에 걸린 시나리오 %d > %d: %s" % (s["capped"], CAPPED_MAX, s["cappedNames"])
    assert took < limit, "짝 시험이 %.1f초 걸림(한도 %.0f초, 일꾼 %d)" % (took, limit, jobs)
