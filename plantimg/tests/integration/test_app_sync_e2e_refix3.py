"""순서와 무관한 설정 맞추기의 흐름 시험(다섯째 파일): 재수정 2차(2026-12-11)에서 재검증이 찾은 순서 R1-01·R1-02·R1-03·R1-04·R1-06.

test_app_sync_e2e.py 와 같은 도구(tools/phase4_sync_e2e.js)의 --group refix3 입니다. 하는 일과 원칙은 test_app_sync_e2e.py 와
같습니다(답을 지어내지 않고 요청이 서버에 닿는 때와 진짜 답이 화면에 닿는 때만 바꿈, 보려는 순서가 만들어지지 않으면 세 번까지
다시 만들고 그래도 안 되면 실패). 지적마다 두 갈래(답을 붙잡은 차례 / 보통 차례)를 돌립니다. 서버 쪽 차례는 두 갈래가 같고 답이
화면에 닿는 때만 다르므로, 조용해진 뒤 보이는 것이 같아야 합니다(사용자 결정 2026-12-11).
걸음마다 고치기 전 판(c0c98e1)에서 실패하는 것을 먼저 보았습니다(docs/PHASE4_PLAN.md 24.12).
이 파일만 몇 걸음 돌리려면 PLANTIMG_SYNC_E2E_ONLY 에 걸음 이름을 쉼표로 주십시오.
"""

import pytest

from tests.integration.test_app_sync_e2e import (FILE_LIMIT, NODE_DEADLINE, ONLY, STEP_LIMIT, assert_clean_watch,
                                                 assert_one_asker, run_tool, step)

GROUP = "refix3"
GONE_TOAST = "보던 사진이 목록에서 빠졌습니다"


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
    """걸음이 일부러 만든 404(빠진 사진의 물음)·409(옛 판 번호의 축척)만 허락합니다(도구의 watch.allow)."""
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


# ---------------------------------------------------------------------------
# R1-01: 보던 사진을 빼는 중에 그 사진의 404 가 빼기의 답보다 먼저 닿아도, 빼기의 답이 먼저 닿은 때와 같게 다음 사진으로 옮김
# ---------------------------------------------------------------------------

def _remove_end(s):
    assert s["removeStatus"] == 200 and s["infoStatus"] == 404, (s["removeStatus"], s["infoStatus"])
    look = s["end"]["look"]
    ids = [f["id"] for f in look["files"]]          # 서버는 파일 하나에 하나라 앞 걸음의 사진도 목록에 있음
    return {"current": look["currentId"] == s["ids"]["B"], "listed": (s["ids"]["A"] in ids, s["ids"]["B"] in ids),
            "goneToast": any(t.startswith(GONE_TOAST) for t in s["toasts"]),
            "removedToast": any("목록에서 뺐습니다" in t for t in s["toasts"]),
            "errors": _errors(look), "status": look["status"]}


def test_R1_01_빼기의_답보다_먼저_닿은_404_에도_B_로_옮김(run):
    first = step(run, "remove_current_404_first")
    assert first["beforeRemoveAnswer"]["currentId"] == first["ids"]["A"], "404 를 받은 때 아직 A 를 봐야 합니다(뒷일은 빼기의 답에서 함)"
    for order in ("first", "normal"):
        s = step(run, "remove_current_404_" + order)
        assert s["serverA"]["http"] == 404, (order, s["serverA"])
        end = _remove_end(s)
        assert end["current"] is True and end["listed"] == (False, True), (order, s["end"]["look"]["currentId"], s["ids"], end)
        assert end["goneToast"] is False, (order, s["toasts"])
        assert end["removedToast"] is True, (order, s["toasts"])
        assert end["errors"] == [], (order, end["errors"])


def test_R1_01_두_차례의_끝에_보이는_것이_같음(run):
    assert _remove_end(step(run, "remove_current_404_first")) == _remove_end(step(run, "remove_current_404_normal"))


# ---------------------------------------------------------------------------
# R1-02: 다른 사진(A)의 줄에 둔 되돌리기가 있을 때 B 에서 누른 Ctrl+S 는 그 되돌리기가 끝난 뒤 내보냄
# ---------------------------------------------------------------------------

def _export_end(s):
    exp = s["export"]
    assert exp is not None and exp["status"] == "done", exp
    kernels = exp["kernels"]
    return {"exports": s["exports"], "undoSent": s["undoSent"], "A": kernels.get(s["names"]["A"]), "B": kernels.get(s["names"]["B"]),
            "serverA": s["serverA"]["resolved"].get("thin_kernel"), "current": s["end"]["look"]["currentId"] == s["ids"]["B"],
            "errors": _errors(s["end"]["look"])}


def test_R1_02_줄에_둔_되돌리기가_내보내기에_실림(run):
    """[재수정 6차] 예약은 누를 때 서버로 갑니다(PHASE4_PLAN 24.8 의 51). A 는 줄에 보내지 않은 되돌리기가 있어 hold 로 가고, 서버는
    화면이 A 의 줄을 다 보낸 뒤(cap) A 를 정합니다. 그래서 예전 단언('A 의 줄이 끝나기 전에 내보내기를 보내지 않음')을 '누른 때의
    예약이 A 를 기다리고 그 작업이 아직 끝나지 않음'으로 바꿨습니다. 내보낸 A 가 되돌린 값인지는 그대로 봅니다."""
    held = step(run, "undo_queued_export_held")
    assert held["undoAtPress"] == 0, "분석 답을 붙잡은 동안 되돌리기는 줄에 둡니다(보려는 순서)"
    assert held["undoBeforeDeliver"] == 0, "Ctrl+S 를 누른 때 되돌리기가 아직 서버에 가지 않았어야 합니다(보려는 순서)"
    assert held["exportedAtPress"] is True, "누를 때 내보내기 예약이 나가지 않았습니다"
    assert held["waitingAtPress"] == [held["ids"]["A"]], (held["waitingAtPress"], held["ids"])
    assert held["exportStateAtPress"] == "queued", "A 의 줄이 끝나기 전에 내보내기 작업이 돌았습니다: %s" % held["exportStateAtPress"]
    assert any("이어서 내보냅니다" in t for t in held["toastsAtPress"]), held["toastsAtPress"]
    for order in ("held", "normal"):
        s = step(run, "undo_queued_export_" + order)
        end = _export_end(s)
        assert end["exports"] == 1 and end["undoSent"] == 1, (order, end)
        assert end["A"] == s["kernelBefore"] and end["serverA"] == s["kernelBefore"], (order, end, s["kernelBefore"])
        assert end["B"] == s["kernelBefore"], (order, end)
        assert end["errors"] == [], (order, end["errors"])


def test_R1_02_두_차례의_끝에_보이는_것이_같음(run):
    assert _export_end(step(run, "undo_queued_export_held")) == _export_end(step(run, "undo_queued_export_normal"))


# ---------------------------------------------------------------------------
# R1-03: 줄에 둔 둘째 축척(450) 뒤에 300 의 결과가 늦게 그려져도 초점이 있는 dpi 칸이 450 으로 끝남
# ---------------------------------------------------------------------------

def _late_result_end(s):
    assert s["j1End"] == "done" and s["secondStatus"] == 200, (s["j1End"], s["secondStatus"])
    return {"focused": s["focused"], "field": s["field"], "server": round(s["server"]["scale"]["dpi"]), "scaleError": s["scaleError"]}


def test_R1_03_늦은_300_그리기_뒤에도_dpi_칸이_450(run):
    held = step(run, "scale_twice_late_result_held")
    assert held["secondAtPress"] is False, "450 은 첫 답 전이라 줄에 둡니다(보려는 순서)"
    assert held["secondBeforeResult"] is True, "450 이 받아들여진 뒤에 300 의 결과를 줘야 합니다(보려는 순서)"
    for order in ("held", "normal"):
        end = _late_result_end(step(run, "scale_twice_late_result_" + order))
        assert end == {"focused": "dpi-input", "field": "450", "server": 450, "scaleError": ""}, (order, end)


def test_R1_03_두_차례의_끝에_보이는_것이_같음(run):
    assert _late_result_end(step(run, "scale_twice_late_result_held")) == _late_result_end(step(run, "scale_twice_late_result_normal"))


# ---------------------------------------------------------------------------
# R1-04: 첫 축척의 작업이 서버에서 끝난 뒤 화면이 그 끝을 받기 전에 보낸 둘째 축척이 판 충돌(409)이어도 한 번 다시 보내 받아들여짐
# ---------------------------------------------------------------------------

def _info_held_end(s):
    look = s["end"]["look"]
    return {"server": round(s["server"]["scale"]["dpi"]), "pending": s["server"]["pending"], "dpi": look["dpi"],
            "scaleError": look["scaleError"], "errors": _errors(look)}


def test_R1_04_판_충돌한_둘째_축척을_한_번_다시_보냄(run):
    """재수정 3차(사진마다 한 줄): 둘째 축척은 앞 작업의 끝과 판이 오른 사진 상태를 기다렸다가 새 판으로 나가므로 409 를 받지 않고
    다시 보낼 일도 없습니다(409 뒤 한 번 다시 보내는 길은 남아 있고, 두 겹을 함께 되돌린 변종 R-scaleNoResend 를 탐색기가 잡음)."""
    held = step(run, "scale_twice_info_held_held")
    assert held["seenPending"], "300 뒤의 사진 정보에 작업이 기다리는 중으로 오지 않았습니다(보려는 순서가 아님)"
    assert held["sentWhileHeld"] == 0, "화면이 앞 작업의 끝을 모르는 동안 450 을 보냈습니다"
    assert held["secondStatus"] == 200 and held["resent"] is False, (held["secondStatus"], held["secondCode"], held["resent"])
    normal = step(run, "scale_twice_info_held_normal")
    assert normal["secondStatus"] == 200 and normal["resent"] is False, (normal["secondStatus"], normal["resent"])
    for s in (held, normal):
        assert s["j1End"] == "done", s["j1End"]
        assert _info_held_end(s) == {"server": 450, "pending": None, "dpi": "450", "scaleError": "", "errors": []}, (s["order"], _info_held_end(s))


def test_R1_04_두_차례의_끝에_보이는_것이_같음(run):
    assert _info_held_end(step(run, "scale_twice_info_held_held")) == _info_held_end(step(run, "scale_twice_info_held_normal"))


# ---------------------------------------------------------------------------
# R1-06: 첫 물체 빼기의 답을 기다리는 동안 누른 둘째 Delete 도 서버에 감
# ---------------------------------------------------------------------------

def _delete_end(s):
    look = s["end"]["look"]
    keys = ("status", "rows", "tableCount", "tableDimmed", "primary")
    return {"sent": s["sent"], "excluded": s["excluded"], "errors": _errors(look), "look": {k: look[k] for k in keys}}


def test_R1_06_둘째_Delete_를_버리지_않음(run):
    held = step(run, "delete_twice_held")
    assert held["sentWhileHeld"] == 1, "첫 답을 붙잡은 동안에는 둘째를 줄에 둡니다(보려는 순서)"
    for order in ("held", "normal"):
        s = step(run, "delete_twice_" + order)
        assert s["firstStatus"] == 200, s["firstStatus"]
        end = _delete_end(s)
        assert end["sent"] == 2 and end["excluded"] == [2, 4] and end["errors"] == [], (order, end)


def test_R1_06_두_차례의_끝에_보이는_것이_같음(run):
    assert _delete_end(step(run, "delete_twice_held")) == _delete_end(step(run, "delete_twice_normal"))
