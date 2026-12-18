"""[재수정 3차 (ㅅ), 재수정 4차 R3-08 에서 넓힘] 짝 시험: 사용자 동작 두 개의 '순서 있는 짝'을 모두 돌림(PHASE4_PLAN 24.8·24.14·24.15).

tools/sync_model/pairs.js 가 사용자 동작 열일곱 가지(설정 바꾸기, 숫자 치기, [수동 값], 축척, [분석], 물체 빼기, 물체 되살리기,
되돌리기, 다시 하기, 사진 빼기, 다시 열기, 다른 사진 고르기, Ctrl+S, 다른 창의 변경, 끊김·다시 이어짐, 작업 오류, 다른 창이 사진 빼기. [재수정 7차] 같은 폴더에 적용을 더해 열여덟)에서 (앞, 뒤)
짝을 모두 만들고, 같은 사진·다른 사진 갈래와 세 시작(조용한 시작·분석 중 시작·줄 명령이 가는 중인 시작 'line')으로 나눠, 짝마다
탐색기(explore.js)로 답이 닿는 모든 차례를 돌립니다. 다른 사진 갈래에도 사건 짝(다른 창·끊김·작업 오류)을 둡니다. Ctrl+S 가 든
시나리오는 내보내기 요청이 가는 동안의 차례도 보는 판('+flight')을 하나 더 돌립니다. 같은 시나리오가 되는 짝은 한 번만 돌립니다
(짝 1,896, 시나리오 2,835. 재수정 6차는 짝 1,686, 시나리오 1,329, 재수정 4차는 짝 1,395, 시나리오 1,041, 재수정 3차는 짝 798, 시나리오 540).
[재수정 7차 R6-05] 넓힌 것: 같은 폴더에 적용(이 동작이 든 시나리오는 B 도 분석했고 축척이 A 와 다름), 곧바로 닿음 판('+prompt' 1,314 개:
보낸 요청이 그 걸음에 서버에 닿아, 합류 검사가 사용자 동작·다른 창·작업 끝·끊김의 차례가 같은 길을 견줌. 예전 합류 검사는 서버 쪽 사건 차례가
같은 길만 견줘 화면이 요청을 답까지 미뤄 서버 차례가 바뀐 길(R6-01·R6-02·R6-03)을 견주지 않았음), 끊김 둘의 세 동작 꼴(편집·축척·설정 →
[내보내기], 한 번 다시 보내는 요청이 둘 다 잃는 R6-04 W5 꼴).
[재수정 5차 R3-08] 넓힌 것: 다른 창이 사진을 목록에서 빼는 사건(otherRemove), 앞 동작이 사진 빼기인 다른 사진 갈래, 다른 사진 갈래에서
다른 창의 사건이 사용자가 옮겨 간 사진 B 에서 일어나는 판('+onB' 72개), 끊김이 편집·되돌리기·다시 하기·목록 빼기·내보내기 요청에도
일어남(loseAll), 짝으로는 생기지 않는 세 동작 꼴('t3-' 87개: 잠금 동안 누름 → 떠났다가 돌아옴, 잠금 동안 누름 → 다시 Ctrl+S, 두 동작 +
다른 창 변경·다른 창 빼기·끊김. 두 동작에는 편집 → 축척(X9a 꼴)도). 짝의 수에는 세 동작 꼴을 넣지 않습니다.

이 파일이 보는 것:
- 짝과 시나리오 수가 적어 둔 것과 같고, 열여덟 동작이 모두 앞에도 뒤에도 나오며, 세 시작·두 갈래가 모두 있고 '+flight'·'+onB'·'+prompt'
  판과 세 동작 꼴(끊김 둘 포함)이 있다.
- 짝 전부를 돌려 어김 0, 합류(CF)에서 끝 상태가 다른 차례 0(끝 상태에는 내보낸 사진 묶음과 사진마다 내보낸 내용이 듦). 상태 수
  합이 하한 이상(헐거워져 탐색이 줄면 실패).
- 상태 수 한도(시나리오마다 60,000)에 걸려 멈춘 시나리오의 수와 이름을 출력하고, 그 수가 적어 둔 상한 이하다.
- 혼자 돌릴 때 1,100초 안(LIMIT_S. 일꾼 수는 PLANTIMG_SYNC_JOBS, 없으면 min(4, CPU 수). 일꾼이 4보다 적으면 한도를 그만큼 늘림).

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

PAIRS = 1896                          # 재수정 6차 1,686(재수정 7차: 같은 폴더에 적용을 더함), 재수정 4차 1,395, 재수정 3차 798
SCENARIOS = 2835                      # 재수정 6차 1,329('+flight' 207, '+onB' 150, '+prompt' 1,314, 세 동작 꼴 159 포함)
FLIGHT = 207                          # 재수정 6차 189
ON_B = 150                            # 재수정 6차 72('+onB+prompt' 를 더함)
TRIPLES = 159                         # 재수정 6차 87(끊김 둘 꼴 6 과 그 '+flight'·'+prompt' 를 더함)
PROMPT = 1314                         # [재수정 7차 R6-05] 곧바로 닿음 판
FOLDER = 348                          # [재수정 7차 R6-05] 같은 폴더에 적용이 든 시나리오
MAX_STATES = 60000
LIMIT_S = 1100.0                      # 재수정 3차 150초, 재수정 4차 360초(잰 236초), 재수정 5차 550초(잰 367초의 약 1.5 배).
                                      # 재수정 6차 750초: 시나리오마다 90초(R5-05)·예약 걸음으로 잰 499초의 약 1.5 배.
                                      # 재수정 7차 1,100초: 시나리오 1,329 → 2,835(R6-05)로 잰 734초의 약 1.5 배
FULL_JOBS = 4
# 고친 sync.js 로 혼자 돌려 잰 값(2026-12-12 재수정 4차, 3.13 과 같은 PC, 일꾼 4, 236초): 상태 합 3,216,546, 차례 수
# 64,901,881,508,551, 한도에 걸린 시나리오 24 개(모두 분석 중 시작 또는 줄 명령 시작 + 다른 창·끊김·사진 옮기기 둘, 또는 조용한
# 시작의 숫자 → 옮김 + 다른 창 하나). 고치기 전 sync.js(dfa2867)로는 PLAN 24.15 의 어김(I9s·I9e·CF·I3f·I6r·I6s·I4r 등).
# 재수정 3차(짝 798)에서 잰 값은 상태 1,430,340, 한도 7 이었습니다.
# 재수정 5차(2026-12-12, 같은 PC, 일꾼 4, 367초): 상태 합 4,648,913(세 동작 꼴 81 개일 때 4,628,419 에 편집 → 축척 꼴 6 개의 20,494 를 더함), 한도에 걸린 시나리오 37 개(늘어난 13 개는
# '+onB' 판 11 개와 빼기 뒤의 다른 사진 갈래·조용한 시작의 설정 → 옮김 + 다른 창. 모두 어김 0). 고치기 전 sync.js·server_rules.js(2f0dad0)로는
# PLAN 24.16 의 어김.
# 하한은 상태 합의 90 %, 한도에 걸린 수의 상한은 잰 수 + 2(한도에 걸리는 것은 상태 수로 정해지므로 늘면 탐색이 넓어진 것)
# 재수정 6차(2026-12-13, 같은 PC, 일꾼 4, --secs 90, 499초): 상태 합 6,301,924, 상태 수 한도에 걸린 시나리오 53 개, 시간 한도 0, 어김 0
# (logs 의 refix6_pairs2). 늘어난 까닭: 내보내기 예약의 걸음(예약이 서버에 닿음·cap·작업 끝)과 창마다 차례(cseq)로 시나리오마다 상태가
# 늘어 60,000 에 닿는 시나리오가 늘었습니다. 고치기 전(5차 판) 코드로 이 53 개를 같은 설정으로 돌린 수는 PLAN 24.17 에 적었습니다.
# 고치기 전 6차 판(settleCaps 없음)은 CF 4(t3-scale-export+otherRemove1·+flight 각 2: logs 의 refix6_pairs)
# 재수정 7차(2026-12-18, 같은 PC, 일꾼 4, --secs 90, 734초. logs 의 refix7b_pairs_full): 짝 1,896·시나리오 2,835, 상태 합 14,204,199, 차례 수
# 47,148,897,962,301, 상태 수 한도에 걸린 시나리오 85 개, 시간 한도 0, 어김 0, 합류에서 끝이 다른 차례 0. 늘어난 까닭(하한은 올렸고 내린 것은 없음):
# - 새 시나리오 1,506 개(상태 4,505,036. '+prompt' 1,314 개가 3,485,789)가 더해졌고,
# - 재수정 6차에도 있던 1,329 개는 6,301,924 → 9,699,163 으로 늘었습니다(바꾸는 요청을 누를 때 보내 함께 가는 요청이 늘어, 답이 닿는 차례가 늚).
# - 상태 수 한도 53 → 85: 38 개는 그대로, 15 개는 이제 60,000 아래에서 끝나고(13,206~59,083), 새로 걸린 47 개 가운데 23 개는 새 시나리오,
#   24 개는 재수정 6차에 1,004~53,790 상태로 끝나던 시나리오입니다(탐색이 넓어진 것이지 덜 본 것이 아님. PLAN 24.18).
# 처음(설계 S 를 넣기 전)의 판은 '+prompt' 8 시나리오에서 CF(logs 의 refix7_pairs_full) → 24.8 의 67 로 고친 뒤 0.
STATES_MEASURED = 14204199
CAPPED_MEASURED = 85
STATES_MIN = int(STATES_MEASURED * 0.9)
CAPPED_MAX = CAPPED_MEASURED + 2
# [재수정 6차 R5-05] 예전에는 시간 한도(시나리오마다 20초)에 걸린 것도 '한도에 걸림'으로 함께 셌습니다. 시간 한도는 PC 부하로 정해져,
# 느린 PC 에서는 상태 수 한도까지 보지 못한 시나리오가 CAPPED_MAX 안에서 통과할 수 있었습니다. 이제 상태 수 한도에 걸린 것만 CAPPED_MAX 와
# 견주고, 시간 한도는 상태 수 한도(60,000)에 먼저 닿을 만큼 넉넉히(SCENARIO_S) 주어 시간 한도에 걸린 시나리오는 0 이어야 합니다
SCENARIO_S = 90
ACTIONS = ("change", "number", "manual", "scale", "analyze", "exclude", "include", "undo", "redo", "remove", "reopen", "pick", "save",
           "other", "lose", "error", "otherRemove", "folder")
EVENTS = ("other", "lose", "error", "otherRemove")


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


def test_짝과_시나리오가_열여덟_동작의_순서_있는_짝을_모두_덮는다():
    _need_node()
    probe = ("const P = require('./pairs.js'); const b = P.build();"
             "console.log(JSON.stringify({ pairs: b.pairs, scenarios: b.scenarios.map((s) => s.name), triples: b.triples,"
             " onB: b.scenarios.filter((s) => s.otherImgs && s.otherImgs[0] === 'B').map((s) => s.name),"
             " loseAll: b.scenarios.filter((s) => s.lose).every((s) => s.loseAll),"
             " folder: b.scenarios.filter((s) => s.per && s.per.folder).map((s) => ({ name: s.name, bAnalyzed: Boolean(s.bAnalyzed),"
             " bScale: s.bScale || null })) }));")
    got = _node(["-e", probe], 60)[0]
    assert len(got["pairs"]) == PAIRS
    assert len(set(got["scenarios"])) == len(got["scenarios"]) == SCENARIOS
    firsts = {p["a"] for p in got["pairs"]}
    seconds = {p["b"] for p in got["pairs"]}
    assert firsts == set(ACTIONS) and seconds == set(ACTIONS)
    # 사용자 동작 둘의 짝은 (앞, 뒤)와 (뒤, 앞)이 모두 있고, 같은 사진 갈래는 조용한 시작·분석 중 시작 둘 다 있음
    users = [a for a in ACTIONS if a not in EVENTS]
    have = {(p["a"], p["b"], p["mode"], p["start"]) for p in got["pairs"]}
    for a in users:
        for b in users:
            for start in ("quiet", "running"):
                assert (a, b, "same", start) in have, (a, b, start)
    # 다른 사진 갈래: [재수정 5차] 앞 동작이 사진 빼기·다시 열기여도 모두(A 를 뺀 뒤 B 를 고르고 뒤 동작을 B 에서)
    for a in users:
        for b in users:
            assert (a, b, "other", "quiet") in have, (a, b)
    # [재수정 4차 R3-08] 줄 명령이 가는 중인 시작('line')도 같은 사진 짝 모두, 다른 사진 갈래에도 사건 짝(사용자 동작 → 사건, 사건 → 사용자 동작)
    for a in users:
        for b in users:
            assert (a, b, "same", "line") in have, (a, b)
    for ev in EVENTS:
        for u in users:
            for start in ("quiet", "running", "line"):
                assert (u, ev, "other", start) in have and (ev, u, "other", start) in have, (u, ev, start)
    # Ctrl+S 가 든 시나리오마다 내보내기 요청이 가는 동안의 차례도 보는 판이 있음
    names = set(got["scenarios"])
    flights = [n for n in names if n.endswith("+flight")]
    assert len(flights) == FLIGHT, len(flights)
    for n in flights:
        assert n[:-len("+flight")] in names, n
    # [재수정 5차] 다른 창의 사건이 옮겨 간 사진 B 에서 일어나는 판, 세 동작 꼴(재확인 4차의 Y2·Y3b·Y4·Y9·Y10·Y14 꼴), 끊김이 모든 요청에
    assert len(got["onB"]) == ON_B and all(n.endswith("+onB") or n.endswith("+onB+flight") or n.endswith("+onB+prompt")
                                           for n in got["onB"]), got["onB"][:5]
    for n in got["onB"]:
        base = n.replace("+onB", "")
        assert base in names, n
    assert len(got["triples"]) == TRIPLES and all(n.startswith("t3-") for n in got["triples"]), got["triples"][:5]
    for want in ("t3-export-undo-switch-switch", "t3-export-toggle-export", "t3-edit-export-undo+other1", "t3-export-toggle+otherRemove1",
                 "t3-edit-export-edit+lose1", "t3-toggle-undo+other1"):
        assert want in names, want
    assert got["loseAll"] is True
    # [재수정 7차 R6-05] 곧바로 닿음 판: '+flight' 가 아닌 시나리오마다 하나('+flight' 판에는 없음)
    prompts = [n for n in names if n.endswith("+prompt")]
    assert len(prompts) == PROMPT, len(prompts)
    for n in prompts:
        assert n[:-len("+prompt")] in names and "+flight" not in n, n
    # 같은 폴더에 적용이 든 시나리오는 B 도 분석했고 축척이 A 와 다름(같으면 적용할 것이 없어 폴더 걸음이 아무 일도 하지 않음)
    assert len(got["folder"]) == FOLDER, len(got["folder"])
    assert all(f["bAnalyzed"] and f["bScale"] for f in got["folder"]), [f for f in got["folder"] if not (f["bAnalyzed"] and f["bScale"])][:3]
    # 끊김 둘(한 번 다시 보내는 요청이 둘 다 잃음. R6-04 W5 꼴)
    for want in ("t3-edit-edit-export+lose2", "t3-scale-export+lose2", "t3-toggle-toggle-export+lose2", "t3-edit-edit-export+lose2+prompt"):
        assert want in names, want


def test_짝_전부가_어김_없이_돌고_한도에_걸린_수를_알린다():
    _need_node()
    jobs = _jobs()
    limit = LIMIT_S * max(1.0, FULL_JOBS / float(jobs))
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "pairs.json")
        t0 = time.monotonic()
        rows = _node(["pairs.js", "--jobs", str(jobs), "--max", str(MAX_STATES), "--secs", str(SCENARIO_S), "--quiet", "--json", out],
                     limit + 120)
        took = time.monotonic() - t0
        with open(out, encoding="utf-8") as f:
            full = json.load(f)
    s = rows[-1]
    print("짝 시험: 짝 %d, 시나리오 %d, 상태 %d, 차례 %s, 상태 한도에 걸림 %d, 시간 한도에 걸림 %d, 어김 %s, %.1f초(일꾼 %d)"
          % (s["pairs"], s["scenarios"], s["states"], s["orders"], s["capped"], s["timeCapped"], s["violations"], took, jobs))
    for name in s["cappedNames"]:
        print("  상태 한도에 걸림: " + name)
    for name in s["timeCappedNames"]:
        print("  시간 한도에 걸림: " + name)
    bad = ["%s: 어김 %s" % (r["name"], r["violations"]) for r in full["results"] if r["violations"]]
    assert not bad, "\n".join(bad[:20])
    assert s["violations"] == {} and s["cfDiffering"] == 0, s
    assert s["pairs"] == PAIRS and s["scenarios"] == SCENARIOS, s
    assert s["states"] >= STATES_MIN, "상태 합 %d < 하한 %d" % (s["states"], STATES_MIN)
    assert s["capped"] <= CAPPED_MAX, "상태 한도에 걸린 시나리오 %d > %d: %s" % (s["capped"], CAPPED_MAX, s["cappedNames"])
    assert s["timeCapped"] == 0, "시간 한도(%d초)에 걸린 시나리오 %d: %s" % (SCENARIO_S, s["timeCapped"], s["timeCappedNames"])
    assert took < limit, "짝 시험이 %.1f초 걸림(한도 %.0f초, 일꾼 %d)" % (took, limit, jobs)
