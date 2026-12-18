"""서버 모형(tools/sync_model/server_rules.js)과 진짜 Session 의 차등 시험(PHASE4_PLAN 24장, 순서와 무관한 설정 맞추기).

씨앗을 정한 아무 요청 순서 200개(각 30걸음)를 진짜 Session 에 넣어 걸음마다의 관찰값을 적고(tools/sync_model/diff_trace.py),
같은 순서를 모형에 넣어 견줍니다(tools/sync_model/diff_check.js). 사건: 분석·축척·작업 끝남(끝남/오류)·되돌리기·다시 하기·
물체 빼기·목록에서 빼기·다시 열기·사진 고르기·다시 읽기(절반은 파일을 바꾼 뒤)·사진 읽기 실패·같은 폴더에 축척 적용.
요청에는 선택 값 client·seq·opened 를 실은 것과 싣지 않은 것을 섞습니다. 견주는 값에는 sync 가 들어가고, rev 는 값이 아니라
차례(어느 걸음에서 올랐는지)로, opened 는 '몇 번째 열기'로 견줍니다.

통과 조건: 어긋난 순서 0, 사건마다·지나야 할 길마다 1번 이상, 모형의 규칙 하나를 일부러 틀리게 바꾼 변이마다 어긋난 순서
1개 이상(차등 시험이 그 규칙을 실제로 본다는 증거), 걸린 시간 60초 미만.
node 가 없으면 건너뜁니다. 환경 변수 PLANTIMG_REQUIRE_BROWSER=1 을 주면 건너뛰지 않고 실패합니다.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import time

import pytest

from plantimg.app import session as S

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOLS = os.path.join(ROOT, "tools", "sync_model")
NODE = shutil.which("node")
REQUIRE_BROWSER = "PLANTIMG_REQUIRE_BROWSER"
LIMIT_S = 60.0
RUNS, STEPS, SEED = 200, 30, 20261211

OPS = ("analyze", "scale", "finish", "undo", "redo", "edit", "remove", "open", "select", "reload", "broken", "folder")
# diff_check.js 가 세는 '지난 길'. 하나라도 0 이면 그 길을 견주지 못한 것입니다.
PATHS = ("stale_seq",                 # 같은 화면의 옛 seq → 409 stale_request
         "stale_opened_analyze",      # 다른 열기의 분석 요청 → 409 stale_request(D5)
         "stale_opened_scale",        # 다른 열기의 축척 요청 → 409 stale_request(D5)
         "job_done", "job_superseded",
         "job_error:source_changed",  # 분석 중 원본이 바뀜
         "job_error:unreadable",      # 분석이 원본을 읽지 못함
         "load_error",                # 사진 읽기 실패(D8)
         "folder_applied", "folder_stale", "folder_busy",   # 같은 폴더에 축척 적용(D8)
         "reopen", "scale_changed", "fails_lost", "fails_full", "names_full",
         "other_changed",             # 재수정 5차 P1: 이름을 실은 줄 명령이 남의 바꿈 뒤라 409 other_changed
         "edit_stale",                # 재수정 7차: 편집이 실은 분석 보관본 번호가 지금과 다름 → 409 edit_stale
         "known_old_version")         # 재수정 7차: 아는 화면의 분석 요청은 옛 판 번호여도 받음


def _need_node():
    if NODE is None:
        if os.environ.get(REQUIRE_BROWSER) == "1":
            pytest.fail("node 가 없어 서버 모형을 돌릴 수 없습니다. %s=1 이므로 건너뛰지 않습니다." % REQUIRE_BROWSER)
        pytest.skip("node 가 없습니다.")


def _trace_module():
    spec = importlib.util.spec_from_file_location("plantimg_sync_diff_trace", os.path.join(TOOLS, "diff_trace.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_서버_모형과_진짜_Session이_아무_순서_200개에서_같다(tmp_path):
    _need_node()
    keep = (S.SYNC_NAMES_KEEP, S.SYNC_FAILS_KEEP)
    t0 = time.perf_counter()
    data = _trace_module().make_traces(str(tmp_path / "work"), runs=RUNS, steps=STEPS, seed=SEED)
    t_trace = time.perf_counter() - t0
    assert (S.SYNC_NAMES_KEEP, S.SYNC_FAILS_KEEP) == keep == (16, 8)     # 줄였던 한도를 되돌려 놓음
    trace = tmp_path / "trace.json"
    trace.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    proc = subprocess.run([NODE, os.path.join(TOOLS, "diff_check.js"), str(trace), "--json", "--mutants"],
                          capture_output=True, text=True, encoding="utf-8", timeout=LIMIT_S)
    elapsed = time.perf_counter() - t0
    out = proc.stdout + proc.stderr
    summary = json.loads(proc.stdout.strip().splitlines()[-1])
    print("진짜 Session 순서 적기 %.1f초, 모형 견주기(변이 포함) %.1f초, 모두 %.1f초" % (t_trace, elapsed - t_trace, elapsed))
    print("\n".join(proc.stdout.strip().splitlines()[:-1]))

    assert summary["bad"] == 0 and proc.returncode == 0, out
    assert summary["runs"] == RUNS and summary["steps"] == RUNS * STEPS, out
    assert all(summary["counts"].get(op, 0) > 0 for op in OPS), summary["counts"]
    missing = [p for p in PATHS if summary["paths"].get(p, 0) == 0]
    assert not missing, (missing, summary["paths"])
    assert summary["mutants"] and all(n > 0 for n in summary["mutants"].values()), summary["mutants"]
    assert elapsed < LIMIT_S, elapsed
