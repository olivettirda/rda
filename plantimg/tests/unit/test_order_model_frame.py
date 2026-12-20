"""'틀'로 남긴 설계 N v2 의 작은 모형(tools/order_model_N)이 썩지 않았는지 봅니다. 앱을 보는 시험이 아닙니다.

2026-12-20 사용자 결정("구현 어려운건 걍 틀만 남기고 마무리 짓고싶다")에 따라, 순서 문제를 없애는 새 구조(설계 N v2)는
실제 프로그램으로 짓지 않고 틀(설계 글, 이 작은 모형, 단계 계획과 멈춤 기준, 다시 시작할 때 여쭐 것)만 남겼습니다.
이 시험은 그 가운데 모형이 지금도 돌고, 2026-12-20 에 tools/order_model_N/run_all.sh 로 전체를 돌려 확인한 판정을
그대로 내는지만 봅니다. 앱 코드(plantimg/)는 읽지도 돌리지도 않습니다. 그래서 이 시험이 통과해도 앱의 순서 문제에
대해서는 아무것도 말하지 않습니다(모형은 실제 코드가 아닙니다. tools/order_model_N/README.md 의 '말해 주지 않는 것').

보는 것(전체 17묶음 가운데 이 PC 에서 20초 안에 끝나는 일부. 전체는 run_all.sh 로 돌립니다)
  (가) 바탕 규칙: base g4·g7·g9·g10(사진 셋, IDS3=1)·eye(방식 R0·R1·F0 만) 와, 창 둘 대본 넷을 'one' 으로 돌림. g5 의
       r7b·k11d·n_take_retry 는 g5 와 같은 방식 다섯(R0·R1·R2·F0·F1)으로, g8 의 m_take 는 g8 의 방식 여섯 가운데 넷(R0·R1·F0·F1)
       만 돌립니다(덤 물음 R0p·F0p 는 뺌). 모든 줄이 통과(OK, 또는 눈 입력 통과 OK-E)이고 막힘·앞머리 어긋남·잘못 적용이 0,
       'K 가 같으면 끝이 같음'이 참인지 봅니다. 묶음마다 줄 수와 판정별 수도 봅니다(빈 출력이 통과로 읽히지 않게).
  (나) 변종: mut·mut2·mut3 의 28가지(뺀 dimOnEvict 포함)마다 잡히는지가 2026-12-20 에 확인한 것과 같은지 봅니다.
       잡힘 = 통과 판정(OK, 또는 눈 입력 대본의 OK-E. (가)와 같은 통과의 뜻)이 아닌 줄이 하나라도 있음. 2026-12-20 의
       변종 49줄에는 OK-E 가 없어 'OK 가 아닌 줄'로 세어도 셈은 같습니다. oneAtATime 만은 판정 글자가 OK 로 찍히므로(창 둘의
       기준이 '적용한 열의 함수'라서), 규칙 그대로(m_take R0)보다 끝의 수가 많으면 잡힌 것으로 셉니다(설계N_v2_DESIGN.md 7.3 의
       셈과 같음).
       27가지(dimOnEvict 뺌) 가운데 26가지가 잡히고, 못 잡는 것은 retryNoToken 하나입니다.

기대값의 출처: 2026-12-20 에 run_all.sh 로 전체를 돌린 출력에서 센 값(tools/order_model_N/README.md 의 '직접 돌린 결과').
그 출력은 2026-12-18 의 출력과 걸린 시간 칸 말고는 글자 그대로 같았고, 설계N_v2_SUMMARY.md 6절의 값(550번·대본 103개
통과, 일부러 되돌린 27가지 가운데 26가지를 잡음)과도 같았습니다. 판정 규칙을 바꾸려면 이 시험이 아니라 설계 글과
모형을 함께 고치고, 전체를 다시 돌려 README 의 값부터 고쳐야 합니다.

node 가 없으면 node 를 쓰는 시험은 건너뜁니다. 환경 변수 PLANTIMG_REQUIRE_BROWSER=1 을 주면 건너뛰지 않고 실패합니다
(tests/unit/test_app_viewer_js.py 와 같은 규칙).
"""

import collections
import functools
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODEL_DIR = os.path.join(ROOT, "tools", "order_model_N")
RUN_JS = os.path.join(MODEL_DIR, "run.js")
NODE = shutil.which("node")
REQUIRE_BROWSER = "PLANTIMG_REQUIRE_BROWSER"
NO_NODE = "node 가 없어 '틀'로 남긴 작은 모형(tools/order_model_N)을 돌릴 수 없습니다"
TIMEOUT_S = 170  # run_all.sh 의 묶음마다 한도와 같음

# (가) 바탕 규칙: (이름, run.js 인자, 사진 셋(IDS3=1), 판정별 줄 수). 줄 수는 2026-12-20 에 run_all.sh 로 돌린 출력에서 셈.
BASE_RUNS = [
    ("g4", ("base", "g4"), False, {"OK": 40}),
    ("g7", ("base", "g7"), False, {"OK": 45}),
    ("g9", ("base", "g9"), False, {"OK": 10}),
    ("g10", ("base", "g10", "R0,R1,F0"), True, {"OK": 18, "OK-E(끝 2)": 6}),
    # eye 는 방식 넷 가운데 가장 느린 F1(eye 시간의 3분의 2 남짓. 2026-12-18·12-20 에 잰 값 65~73 %)을 빼고 셋만 돌립니다.
    # 대본 16개는 모두 듭니다.
    ("eye", ("eye", "R0,R1,F0"), False, {"OK-E(끝 2)": 45, "OK-E(끝 3)": 3}),
    ("two_window_g5", ("one", "r7b,k11d,n_take_retry", "R0,R1,R2,F0,F1"), False, {"OK": 15}),
    ("two_window_g8", ("one", "m_take", "R0,R1,F0,F1"), False, {"OK": 4}),
]

# (나) 변종: (이름, run.js 인자, 사진 셋, 줄 수)
MUT_RUNS = [
    ("mut", ("mut",), False, 37),
    ("mut2", ("mut2",), False, 8),
    ("mut3", ("one", "x_nb,x_nb_dlg", "R0,F0", "neighborNext"), True, 4),
]
CAUGHT = {
    # v1 에서 물려받은 것(dimOnEvict·retryNoToken 빼고 20)
    "busyReject", "applyAtJobEnd", "revertOnFail", "exportAtJobStart", "clientGate", "noteByReply", "toggleFromShown",
    "ovResend", "selByReply", "lastArrival+selByReply", "noCumulative", "oneAtATime", "anRetry", "loadClears",
    "openAutoNav", "focusByReply", "sortByReply", "unitNoToken", "dropNoConsume", "exportFromCacheOnly",
    # v2 가 더한 여섯
    "noFlush", "storedOrder", "tabByReply", "applyShown", "noMerge", "neighborNext",
}
NOT_CAUGHT = {"retryNoToken"}   # 창 하나에서는 화면의 겹침이 낡은 표지가 갈 길을 막음(설계N_v2_DESIGN.md 7.3)
DROPPED = {"dimOnEvict"}        # v2 에서 뜻이 없어져 변종 목록에서 뺌(되돌려도 끝 1). 27가지 셈에 들지 않음

FIELDS = ("states", "ends", "finals", "logs", "ks", "fnOfLog", "fnOfK", "stuck", "badLog", "misapply")


def _no_node():
    """node 가 없을 때: 보통은 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다.
    이 파일만 따로 돌려도 '돌리지 못한 것'이 '통과'로 읽히지 않게 합니다."""
    if os.environ.get(REQUIRE_BROWSER) == "1":
        pytest.fail("%s. %s=1 이므로 건너뛰지 않습니다." % (NO_NODE, REQUIRE_BROWSER))
    pytest.skip(NO_NODE + ".")


@functools.lru_cache(maxsize=None)
def _run_cached(args, ids3):
    env = dict(os.environ)
    env.pop("IDS3", None)  # 모형은 IDS3 가 있기만 하면 사진 셋으로 돕니다(model.js 23줄). 바깥 값이 끼지 않게 지웁니다.
    if ids3:
        env["IDS3"] = "1"
    proc = subprocess.run([NODE, "--max-old-space-size=1500", RUN_JS] + list(args), cwd=MODEL_DIR, env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_S)
    assert proc.returncode == 0, (args, proc.returncode, proc.stderr[-2000:])
    rows = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        cols = line.split("\t")
        assert len(cols) == 15, ("결과 줄의 칸 수가 15 가 아닙니다", args, line)
        kv = dict(c.split("=", 1) for c in cols[3:13])
        assert tuple(kv) == FIELDS, (args, line)
        rows.append({"name": cols[0], "mode": cols[1], "variant": cols[2], "verdict": cols[14], **kv})
    return rows


def run_model(args, ids3=False):
    """tools/order_model_N/run.js 를 한 번 돌리고 결과 줄을 나눠 돌려줍니다(같은 인자는 한 번만 돌림)."""
    if NODE is None:
        _no_node()
    return _run_cached(tuple(args), bool(ids3))


@pytest.mark.parametrize("label,args,ids3,expected", BASE_RUNS, ids=[r[0] for r in BASE_RUNS])
def test_base_rules_all_pass(label, args, ids3, expected):
    rows = run_model(args, ids3)
    assert collections.Counter(r["verdict"] for r in rows) == collections.Counter(expected), label
    for r in rows:
        where = (label, r["name"], r["mode"])
        assert r["verdict"] == "OK" or r["verdict"].startswith("OK-E("), where
        assert r["variant"] == "-", where
        assert r["ends"] != "0", where
        assert (r["stuck"], r["badLog"], r["misapply"], r["fnOfK"]) == ("0", "0", "0", "true"), where


def test_mutants_caught_as_measured():
    rows = []
    for label, args, ids3, count in MUT_RUNS:
        got = run_model(args, ids3)
        assert len(got) == count, (label, len(got))
        rows += got
    base_m_take = [r for r in run_model(("one", "m_take", "R0,R1,F0,F1")) if r["mode"] == "R0"]
    assert len(base_m_take) == 1 and base_m_take[0]["finals"] == "1"

    caught = collections.defaultdict(bool)
    for r in rows:
        hit = not (r["verdict"] == "OK" or r["verdict"].startswith("OK-E("))   # (가)와 같은 통과의 뜻
        if r["variant"] == "oneAtATime" and r["name"] == "m_take" and r["mode"] == "R0":
            hit = int(r["finals"]) > int(base_m_take[0]["finals"])
        caught[r["variant"]] |= hit

    assert set(caught) == CAUGHT | NOT_CAUGHT | DROPPED, sorted(set(caught) ^ (CAUGHT | NOT_CAUGHT | DROPPED))
    assert {v for v, hit in caught.items() if hit} == CAUGHT
    assert {v for v, hit in caught.items() if not hit} == NOT_CAUGHT | DROPPED
    counted = set(caught) - DROPPED
    assert (len(counted), sum(caught[v] for v in counted)) == (27, 26)


def test_without_node_skips_unless_browser_is_required(monkeypatch):
    """node 가 없으면 모형을 돌리는 시험은 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다.
    이 시험은 node 가 있든 없든 돕니다(node 를 찾지 못한 것처럼 꾸며서 봅니다)."""
    import sys
    monkeypatch.setattr(sys.modules[__name__], "NODE", None)
    monkeypatch.delenv(REQUIRE_BROWSER, raising=False)
    with pytest.raises(pytest.skip.Exception) as skipped:
        run_model(("base", "g4"))
    assert NO_NODE in str(skipped.value)
    monkeypatch.setenv(REQUIRE_BROWSER, "1")
    with pytest.raises(pytest.fail.Exception) as failed:
        run_model(("base", "g4"))
    assert NO_NODE in str(failed.value) and "건너뛰지 않습니다" in str(failed.value)
    monkeypatch.setenv(REQUIRE_BROWSER, "0")
    with pytest.raises(pytest.skip.Exception):
        run_model(("base", "g4"))
