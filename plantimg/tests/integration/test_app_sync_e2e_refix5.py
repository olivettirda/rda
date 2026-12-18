"""순서와 무관한 설정 맞추기의 흐름 시험(일곱째 파일): 재수정 4차(2026-12-12)에서 재검증이 찾은 순서 R3-01·R3-05·R3-06.
[재수정 5차] R3-01 의 둘째 Delete 는 내보내기 잠금 동안이라 받지 않는 것으로, R3-06 의 409 는 서버가 '다른 창이 바꿈'(other_changed)으로
판정하는 것으로 바뀌었습니다(PLAN 24.8 의 45·48).

test_app_sync_e2e.py 와 같은 도구(tools/phase4_sync_e2e.js)의 --group refix5 입니다. 하는 일과 원칙은 test_app_sync_e2e.py 와
같습니다(답을 지어내지 않고 요청이 서버에 닿는 때와 진짜 답이 화면에 닿는 때만 바꿈, 보려는 순서가 만들어지지 않으면 세 번까지
다시 만들고 그래도 안 되면 실패). 지적마다 두 갈래('held': 앞 답을 화면 앞에서 붙잡은 채 다음 동작 / 'normal': 앞 답을 받고
조용해진 뒤)를 돌립니다. 서버 쪽 차례는 두 갈래가 같고 답이 화면에 닿는 때만 다르므로, 조용해진 뒤 보이는 것과 내보낸 내용이
같아야 합니다(사용자 결정 2026-12-11. 3초 안에 사라지는 알림 글은 견주지 않음). 걸음마다 고치기 전 판(dfa2867 의 sync.js·app.js)에서
실패하는 것을 먼저 보았습니다(docs/PHASE4_PLAN.md 24.15). 이 파일만 몇 걸음 돌리려면 PLANTIMG_SYNC_E2E_ONLY 에 걸음 이름을 쉼표로
주십시오.
"""

import pytest

from tests.integration.test_app_sync_e2e import (FILE_LIMIT, NODE_DEADLINE, ONLY, STEP_LIMIT, assert_clean_watch,
                                                 assert_one_asker, run_tool, step)

GROUP = "refix5"
LINE_TOAST = "앞서 누른 작업이 끝나면 이어서 내보냅니다."
EXPORT_DEFER = "내보내기 요청을 보낸 뒤에 적용합니다. 지금 내보내는 파일에는 들어가지 않습니다."
EXPORT_BUSY = "내보내는 중에는 바꿀 수 없습니다. 내보내기가 끝난 뒤에 다시 해 주십시오."
EXPORT_LOCKED = "내보낼 내용을 정하는 중이라 받지 않았습니다. 잠긴 칸이 풀리면 다시 해 주십시오."   # 재수정 5차
OTHER_CHANGED = "다른 창에서 이 사진을 바꿔 요청을 받지 않았습니다."   # 재수정 5차 P1(서버 글의 앞 문장)


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    return run_tool(tmp_path_factory, GROUP, ONLY)


def test_흐름_도구가_한도_안에_끝까지_갔다(run):
    report = run["report"]
    assert run["node_exit"] == 0, (run["node_exit"], report.get("error"), run["node_stderr"][-2000:])
    assert report["stopped"] is None, "시간 한도로 멈춘 걸음: %s" % report["stopped"]
    assert report["seconds"] < NODE_DEADLINE + 5, report["seconds"]
    assert run["seconds"] < FILE_LIMIT, run["seconds"]


def test_걸음마다_30초_안이다(run):
    slow = {name: s["seconds"] for name, s in run["steps"].items() if s["seconds"] is None or s["seconds"] >= STEP_LIMIT}
    assert slow == {}, slow


def test_원본_사진은_그대로다(run):
    assert run["after"] == run["before"]


def test_걸음마다_콘솔_오류와_실패한_요청이_없다(run):
    """X9b 의 되돌리기 409 는 보려는 끝이라 그 걸음에서만 받아 둡니다(w.watch.allow). 그 밖의 409·404 는 실패입니다."""
    for name, s in run["steps"].items():
        if s.get("watch"):
            assert_clean_watch(s)
            assert_one_asker(s)


def test_규칙_상태가_끝에_조용하다(run):
    """getState().sync: 끝에 도는 중·기다리는 숫자·보내지 않은 변경·줄에 둔 명령·걸어 둔 이어 내보내기가 없습니다."""
    for name, s in run["steps"].items():
        if not s.get("end"):
            continue
        look = s["end"]["look"]
        sync = look["sync"]
        assert sync is not None, name
        assert sync["running"] is False and sync["wait"] is None and sync["pendingJob"] is None, (name, sync)
        assert sync["overlay"] is None and sync["unsent"] == [] and sync["waiting"] is False, (name, sync)
        assert sync["scaleChanging"] is False, (name, sync)
        assert look["exportAfter"] in (None, False), (name, look["exportAfter"])


def _errors(look):
    return [(n["source"], n["text"]) for n in look["notices"] if n["error"]]


def _seen(look):
    keys = ("status", "rows", "tableCount", "tableDimmed", "primary", "dpi", "kernel", "scaleError")
    return {k: look[k] for k in keys}


# ---------------------------------------------------------------------------
# R3-01·R3-05: Ctrl+S 를 누른 뒤의 Delete 는 내보낸 파일에 들지 않고, 내보내기 요청의 답 뒤에 받아들여짐
# ---------------------------------------------------------------------------

def _delete_end(s):
    look = s["end"]["look"]
    exp = s["export"]
    assert exp is not None and exp["status"] == "done", exp
    return {"exports": s["exports"], "exportedRows": exp["rows"], "rowsAll": s["rowsAll"], "editSent": s["editSent"],
            "editStatuses": s["editStatuses"], "excluded": s["excluded"], "serverExcluded": s["serverExcluded"],
            "errors": _errors(look), "look": _seen(look)}


def test_R3_01_Ctrl_S_뒤의_Delete_는_내보낸_파일에_들지_않고_평소대로_받음(run):
    """[재수정 6차 R5-01·R4-03] 재수정 5차의 잠금(누른 뒤의 Delete 를 받지 않음)을 없앴습니다. 누른 뒤의 Delete 는 평소대로 받아 끝에
    2·4 가 빠지고, 내보낸 파일에는 2번만 빠집니다(서버가 예약이 닿은 때를 누른 때로 삼고 창마다 cseq 차례로 받음). 'held' 는 첫 빼기
    답을 붙잡아 둘째 Delete 가 그 답 뒤에 서고(누를 때 보낸 빼기 1), 'normal' 은 바로 나갑니다(2). 두 갈래 끝이 같습니다."""
    held = step(run, "ctrl_s_then_delete_held")
    # 가는 중인 첫 빼기는 예약이 기다리지 않습니다(서버가 창마다 cseq 차례로 그 빼기를 예약 앞에 받음). 그래서 예전의 '앞서 누른 작업이
    # 끝나면…' 알림 없이 예약이 바로 나가 곧 내보냅니다
    assert held["exportSentAtPress"] is True, "예약은 누를 때 바로 나갑니다"
    assert not any(LINE_TOAST in t for t in held["toastsAtPress"]), held["toastsAtPress"]
    # [재수정 7차, 2026-12-18] cap 이 없어져 'held' 의 둘째 Delete 도 누를 때 나갑니다(재수정 6차에는 cap 뒤에 서서 1). 서버가 창의
    # 보낸 차례(빼기 2 → 예약 → 빼기 4)로 받아 내보낸 파일에 4 가 들지 않는 것은 아래 단언(exportedRows)이 그대로 봅니다
    assert held["editsAtPress"] == 2, ("첫 답을 붙잡은 동안 누른 둘째 Delete 가 누를 때 나가지 않았습니다", held["editsAtPress"])
    assert step(run, "ctrl_s_then_delete_normal")["editsAtPress"] == 2, "조용한 사진에서는 둘째 Delete 가 바로 나갑니다"
    for order in ("held", "normal"):
        s = step(run, "ctrl_s_then_delete_" + order)
        assert s["firstStatus"] == 200, (order, s["firstStatus"])
        assert not any(EXPORT_LOCKED in t for t in s["toastsAtPress"]), (order, s["toastsAtPress"])
        assert not any(EXPORT_BUSY in t or EXPORT_DEFER in t for t in s["toastsAtPress"]), (order, s["toastsAtPress"])
        end = _delete_end(s)
        assert end["exports"] == 1 and end["exportedRows"] == end["rowsAll"] - 1, (order, "내보낸 파일에는 2번만 빠짐", end)
        assert end["editSent"] == 2 and end["editStatuses"] == [200, 200], (order, end)
        assert end["excluded"] == [2, 4] and end["serverExcluded"] == [2, 4], (order, end)
        assert end["errors"] == [], (order, end)


def test_R3_01_두_차례의_끝에_보이는_것과_내보낸_내용이_같음(run):
    assert _delete_end(step(run, "ctrl_s_then_delete_held")) == _delete_end(step(run, "ctrl_s_then_delete_normal"))


# ---------------------------------------------------------------------------
# R3-06: 줄에 선 Ctrl+Z 가 누를 때 보지 못한 다른 창의 변경을 되돌리지 않음
# ---------------------------------------------------------------------------

def _undo_end(s):
    look = s["end"]["look"]
    return {"undoSent": s["undoSent"], "undoStatuses": s["undoStatuses"], "version": s["server"]["version"] - s["v0"],
            "serverExcluded": s["serverExcluded"], "excluded": s["excluded"], "errors": _errors(look), "look": _seen(look)}


def test_R3_06_줄에_선_되돌리기는_다른_창의_변경_위에서_받아들여지지_않음(run):
    """[재수정 5차 P1] 두 갈래 모두 서버가 '이 창이 맞닿지 않은 다른 창의 바꿈'으로 409 other_changed 를 냅니다(재수정 4차까지는 판 번호
    충돌). 같은 글 하나."""
    held = step(run, "undo_queued_other_held")
    # [재수정 7차, 2026-12-18] Ctrl+Z 는 줄에 서지 않고 누를 때 나갑니다(재수정 5·6차에는 0). 'held' 는 빼기 답을 붙잡은 채, 다른 창의
    # 빼기 뒤에 누릅니다(서버 쪽 차례를 'normal' 과 같게: 걸음 풀이)
    assert held["undoAtPress"] == 1 and held["editHeldAtPress"] is True, (held["undoAtPress"], held["editHeldAtPress"])
    for order in ("held", "normal"):
        s = step(run, "undo_queued_other_" + order)
        assert s["editStatus"] == 200 and s["otherStatus"] == 200, (order, s["editStatus"], s["otherStatus"])
        end = _undo_end(s)
        assert end["undoSent"] == 1 and end["undoStatuses"] == [409], (order, end)
        assert end["version"] == 2, (order, "서버 판은 빼기 둘만 오름(되돌리기 없음)", end)
        assert end["serverExcluded"] == [2, 5] and end["excluded"] == [2, 5], (order, end)
        assert len(end["errors"]) == 1, (order, "판 충돌 글 하나", end["errors"])
        assert OTHER_CHANGED in end["errors"][0][1], (order, "서버가 다른 창의 바꿈으로 판정(P1)", end["errors"])


def test_R3_06_두_차례의_끝에_보이는_것이_같음(run):
    assert _undo_end(step(run, "undo_queued_other_held")) == _undo_end(step(run, "undo_queued_other_normal"))
