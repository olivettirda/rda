"""순서와 무관한 설정 맞추기의 흐름 시험(여섯째 파일): 재수정 3차(2026-12-12)에서 재검증이 찾은 순서 R2-01~R2-07.

test_app_sync_e2e.py 와 같은 도구(tools/phase4_sync_e2e.js)의 --group refix4 입니다. 하는 일과 원칙은 test_app_sync_e2e.py 와
같습니다(답을 지어내지 않고 요청이 서버에 닿는 때와 진짜 답이 화면에 닿는 때만 바꿈, 보려는 순서가 만들어지지 않으면 세 번까지
다시 만들고 그래도 안 되면 실패). 지적마다 두 갈래('held': 앞 답을 화면 앞에서 붙잡은 채 다음 동작 / 'normal': 앞 답을 받고
조용해진 뒤)를 돌립니다. 서버 쪽 차례는 두 갈래가 같고 답이 화면에 닿는 때만 다르므로, 조용해진 뒤 보이는 것이 같아야 합니다
(사용자 결정 2026-12-11. 3초 안에 사라지는 알림 글은 견주지 않음). 걸음마다 고치기 전 판(163a0ad)에서 실패하는 것을 먼저
보았습니다(docs/PHASE4_PLAN.md 24.14). 이 파일만 몇 걸음 돌리려면 PLANTIMG_SYNC_E2E_ONLY 에 걸음 이름을 쉼표로 주십시오.
"""

import pytest

from tests.integration.test_app_sync_e2e import (FILE_LIMIT, NODE_DEADLINE, ONLY, STEP_LIMIT, assert_clean_watch,
                                                 assert_one_asker, run_tool, step)

GROUP = "refix4"
LINE_TOAST = "앞서 누른 작업이 끝나면 이어서 내보냅니다."
RUNNING_TOAST = "분석이 끝나면 이어서 내보냅니다."
EXPORT_LOCKED = "내보낼 내용을 정하는 중이라 받지 않았습니다. 잠긴 칸이 풀리면 다시 해 주십시오."   # 재수정 5차(PLAN 24.8 의 45·46)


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
    """이 묶음의 걸음은 409·404 를 일부러 만들지 않습니다. 판 충돌·되돌릴 것 없음의 409 가 하나라도 나오면 실패합니다."""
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
# R2-01: 빼기(Delete)의 답을 기다리는 동안 친 dpi 도 그 답과 사진 상태 뒤에 나가 받아들여짐
# ---------------------------------------------------------------------------

def _dpi_end(s):
    look = s["end"]["look"]
    return {"scaleSent": s["scaleSent"], "scaleStatuses": s["scaleStatuses"], "server": round(s["server"]["scale"]["dpi"]),
            "version": s["server"]["version"], "excluded": s["excluded"], "errors": _errors(look), "look": _seen(look)}


def test_R2_01_빼기_답_전에_친_dpi_가_판_충돌_없이_받아들여짐(run):
    held = step(run, "delete_then_dpi_held")
    # [재수정 7차, 2026-12-18] 줄을 없애 축척은 빼기 답을 기다리지 않고 누를 때 나갑니다(24.8 의 60. 재수정 3~6차에는 줄에 서서 0).
    # 옛 판 번호를 실어도 409 없이 한 번에 받아들여지는 것은 아래 단언이 그대로 봅니다
    assert held["scaleWhileHeld"] == 1, "빼기 답을 붙잡은 동안 친 축척이 누를 때 나가지 않았습니다(보려는 순서)"
    for order in ("held", "normal"):
        s = step(run, "delete_then_dpi_" + order)
        assert s["editStatus"] == 200, (order, s["editStatus"])
        end = _dpi_end(s)
        assert end["scaleSent"] == 1 and end["scaleStatuses"] == [200], (order, end)
        assert end["server"] == 300 and end["look"]["dpi"] == "300", (order, end)
        assert end["errors"] == [] and end["look"]["scaleError"] == "", (order, end)


def test_R2_01_두_차례의_끝에_보이는_것이_같음(run):
    assert _dpi_end(step(run, "delete_then_dpi_held")) == _dpi_end(step(run, "delete_then_dpi_normal"))


# ---------------------------------------------------------------------------
# R2-02: 분석을 기다리는 Ctrl+S 뒤에 뺀 사진은 내보낸 뒤에 빠짐(내보낼 사진 묶음은 누를 때 정함)
# ---------------------------------------------------------------------------

def _remove_end(s):
    look = s["end"]["look"]
    ids = [f["id"] for f in look["files"]]
    exp = s["export"]
    assert exp is not None and exp["status"] == "done", exp
    # 내보내기는 열린 사진을 모두 싣습니다(앞 걸음에서 연 사진도). 이 걸음의 두 사진(A, B)만 견줍니다
    own = {s["names"]["A"], s["names"]["B"]}
    role = {s["names"]["A"]: "A", s["names"]["B"]: "B"}
    return {"exports": s["exports"], "names": sorted(role[n] for n in exp["names"] if n in own), "removeSent": s["removeSent"],
            "serverA": s["serverA"]["http"],
            "listed": (s["ids"]["A"] in ids, s["ids"]["B"] in ids), "current": look["currentId"] == s["ids"]["B"],
            "errors": _errors(look)}


def test_R2_02_누른_뒤_뺀_사진도_내보내고_그다음_뺌(run):
    """[재수정 6차 R5-01·R4-03] 재수정 5차의 잠금(누른 뒤의 빼기를 받지 않음)을 없앴습니다. 누른 뒤의 빼기는 받습니다(다시 누르지
    않아도 됨). 내보낸 사진은 누른 때 정한 A·B 이고 끝에 A 가 빠집니다(끝의 기대는 재수정 4·5차와 같음).
    [재수정 7차, 2026-12-18] 빼기는 줄에 서지 않고 누를 때 나가고(24.8 의 60), 서버가 창의 보낸 차례로 예약 뒤에 받습니다. 두 갈래 모두
    작업이 서버에서 끝난 뒤(화면은 그 끝을 모르는 채) 누릅니다: 도는 동안 누른 빼기는 서버가 받지 않습니다(24.8 의 61,
    test_app_sync_e2e_refix7 의 busy 걸음)."""
    for order in ("held", "normal"):
        s = step(run, "ctrl_s_then_remove_" + order)
        assert s["kEnd"] == "done", (order, s["kEnd"])
        assert s["unknownAtPress"] is True, (order, "누를 때 화면이 작업의 끝을 몰라야 합니다(보려는 순서)")
        assert s["removeWhileWaiting"] == 1, (order, "누른 빼기가 누를 때 나가지 않았습니다")
        assert not any(EXPORT_LOCKED in t for t in s["toasts"]), (order, s["toasts"])
        assert any(RUNNING_TOAST in t for t in s["toasts"]), (order, s["toasts"])
        end = _remove_end(s)
        assert end["exports"] == 1 and end["names"] == ["A", "B"], (order, end)
        assert end["removeSent"] == 1 and end["serverA"] == 404, (order, end)
        assert end["listed"] == (False, True) and end["current"] is True, (order, end)
        assert end["errors"] == [], (order, end)


def test_R2_02_두_차례의_끝에_보이는_것이_같음(run):
    assert _remove_end(step(run, "ctrl_s_then_remove_held")) == _remove_end(step(run, "ctrl_s_then_remove_normal"))


# ---------------------------------------------------------------------------
# R2-03: 늦게 온 빼기 답이 더 새 사진 상태의 판 번호를 낮추지 않아 다음 Ctrl+Z 가 받아들여짐
# ---------------------------------------------------------------------------

def _undo_end(s):
    look = s["end"]["look"]
    return {"undoSent": s["undoSent"], "undoStatuses": s["undoStatuses"], "version": s["server"]["version"] - s["v0"],
            "kernel": s["server"]["resolved"].get("thin_kernel"), "excluded": s["excluded"], "errors": _errors(look),
            "look": _seen(look)}


def test_R2_03_늦은_빼기_답_뒤의_Ctrl_Z_가_409_없이_받아들여짐(run):
    """지적의 최소 재현(R2s): 빼기 답을 붙잡은 채 모양 단추로 다시 분석해 더 새 판을 받아들인 뒤 옛 판의 빼기 답이 닿음 → Ctrl+Z 가
    다시 분석을 되돌립니다(서버 판 +3: 빼기·분석·되돌리기). 다시 분석의 요청이 옛 판이라 409 뒤 다시 가는 것은 지금과 같습니다.
    [재수정 4차 (나), 2026-12-12] 재수정 4~6차에는 분석 요청도 그 사진의 줄 뒤에 서서 'held' 에서 빼기 답을 붙잡은 동안 나가지
    않았습니다(analyzeSentWhileHeld == 0 을 보았음).
    [재수정 7차, 2026-12-18] 줄을 없애 분석 요청은 누를 때 나가고(1), 처음의 차례(더 새 판을 받아들인 뒤에 옛 판의 빼기 답이 닿음)를
    다시 만듭니다. 서버는 아는 창의 분석 요청에서 판 번호를 보지 않아 409 없이 한 번에 202 입니다. 끝의 기대값은 그대로입니다."""
    for order in ("held", "normal"):
        s = step(run, "late_edit_then_undo_" + order)
        assert s["editStatus"] == 200, (order, s["editStatus"])
        if order == "held":
            assert s["analyzeSentWhileHeld"] == 1, "빼기 답을 붙잡은 동안 누른 모양 단추의 분석 요청이 누를 때 나가지 않았습니다"
            assert s["editHeldUntilNewer"] is True, "더 새 판을 받아들인 뒤에 옛 판의 빼기 답을 줘야 합니다(보려는 순서)"
        assert s["analyzeStatuses"] and s["analyzeStatuses"][-1] == 202, (order, s["analyzeStatuses"])
        end = _undo_end(s)
        assert end["undoSent"] == 1 and end["undoStatuses"] == [200], (order, end)
        assert end["version"] == 3 and end["errors"] == [], (order, end)
        assert end["excluded"] == [2] and end["kernel"] == "disk", (order, end)


def test_R2_03_두_차례의_끝에_보이는_것이_같음(run):
    assert _undo_end(step(run, "late_edit_then_undo_held")) == _undo_end(step(run, "late_edit_then_undo_normal"))


# ---------------------------------------------------------------------------
# R2-04: A 의 축척을 기다리는 동안 되돌릴 것이 없는 B 에서 Ctrl+Z 를 눌러도 아무 일도 없음
# ---------------------------------------------------------------------------

def _undo_b_end(s):
    look = s["end"]["look"]
    return {"undoSent": s["undoSent"], "serverA": round(s["serverA"]["scale"]["dpi"]), "current": look["currentId"] == s["ids"]["B"],
            "errors": _errors(look)}


def test_R2_04_되돌릴_것이_없는_B_의_Ctrl_Z_는_나가지_않음(run):
    for order in ("held", "normal"):
        s = step(run, "undo_b_while_a_scale_" + order)
        assert s["historyB"] is None or s["historyB"].get("can_undo") is False, (order, s["historyB"])
        assert s["scaleStatus"] == 200, (order, s["scaleStatus"])
        assert s["undoAtPress"] == 0, order
        assert _undo_b_end(s) == {"undoSent": 0, "serverA": 300, "current": True, "errors": []}, (order, _undo_b_end(s))


def test_R2_04_두_차례의_끝에_보이는_것이_같음(run):
    assert _undo_b_end(step(run, "undo_b_while_a_scale_held")) == _undo_b_end(step(run, "undo_b_while_a_scale_normal"))


# ---------------------------------------------------------------------------
# R2-05: 이어 내보내기 알림이 기다리는 것에 맞음
# ---------------------------------------------------------------------------

def test_R2_05_편집만_기다리면_앞서_누른_작업_알림(run):
    """[재수정 7차, 2026-12-18] 이름은 그대로 두었습니다(R2-05: 편집만 기다릴 때 '분석이 끝나면…' 이라고 하지 않음). 줄과 cap 이 없어져
    (PHASE4_PLAN 24.8 의 60·64) 편집의 답만 기다릴 때는 기다릴 것이 없습니다: 두 빼기는 누를 때 나갔고 서버가 그 뒤에 예약을 받아 바로
    내보냅니다. 그래서 'edit' 에는 '…이어서 내보냅니다' 알림이 어느 것도 뜨지 않고(재수정 6차에는 cap 을 기다려 '앞서 누른 작업이
    끝나면…'이 떴음), 대신 답을 받기 전의 두 빼기가 내보낸 파일에 모두 들었는지를 봅니다. 'analysis' 는 예전과 같습니다."""
    edit = step(run, "export_toast_edit")
    analysis = step(run, "export_toast_analysis")
    # [재수정 7차] 둘째 빼기도 누를 때 나갑니다(재수정 6차에는 줄에 서서 1)
    assert edit["editsBeforePress"] == 2, "첫 답을 붙잡은 동안 누른 둘째 빼기가 누를 때 나가지 않았습니다(보려는 순서)"
    assert edit["exportingAtPress"] is True or edit["exportedAtPress"] is True, edit
    assert not any(RUNNING_TOAST in t for t in edit["toastsAtPress"]), edit["toastsAtPress"]
    assert not any(LINE_TOAST in t for t in edit["toastsAtPress"]), edit["toastsAtPress"]
    assert edit["export"] == {"status": "done", "rows": edit["rowsAll"] - 2}, (edit["export"], edit["rowsAll"])
    assert edit["serverExcluded"] == [2, 4], edit["serverExcluded"]
    assert any(RUNNING_TOAST in t for t in analysis["toastsAtPress"]), analysis["toastsAtPress"]
    assert not any(LINE_TOAST in t for t in analysis["toastsAtPress"]), analysis["toastsAtPress"]
    for s in (edit, analysis):
        assert s["exported"] is True and s["exports"] == 1, (s["kind"], s["exports"])
        assert _errors(s["end"]["look"]) == [], s["kind"]


# ---------------------------------------------------------------------------
# R2-06: [빼기] 단추도 Delete 와 같은 길(앞 빼기의 답을 기다리는 동안 잠기지 않고 줄에 섬)
# ---------------------------------------------------------------------------

def _button_end(s):
    look = s["end"]["look"]
    return {"sent": s["sent"], "statuses": s["statuses"], "excluded": s["excluded"], "errors": _errors(look), "look": _seen(look)}


def test_R2_06_앞_빼기를_기다리는_동안_빼기_단추가_잠기지_않고_줄에_섬(run):
    held = step(run, "exclude_button_while_edit_held")
    # [재수정 7차, 2026-12-18] 둘째 빼기는 첫 답을 기다리지 않고 누를 때 나갑니다(재수정 3~6차에는 줄에 서서 1 이었음)
    assert held["sentAtPress"] == 2, "첫 답을 붙잡은 동안 누른 [빼기] 가 누를 때 나가지 않았습니다(보려는 순서)"
    for order in ("held", "normal"):
        s = step(run, "exclude_button_while_edit_" + order)
        assert s["firstStatus"] == 200 and s["buttonDisabled"] is False, (order, s["firstStatus"], s["buttonDisabled"])
        end = _button_end(s)
        assert end["sent"] == 2 and end["statuses"] == [200, 200] and end["excluded"] == [2, 4] and end["errors"] == [], (order, end)


def test_R2_06_두_차례의_끝에_보이는_것이_같음(run):
    assert _button_end(step(run, "exclude_button_while_edit_held")) == _button_end(step(run, "exclude_button_while_edit_normal"))


# ---------------------------------------------------------------------------
# R2-07: 물체를 고르고 Ctrl+Z(분석이 바뀜) 뒤 Delete: 답이 Delete 앞에 닿든 뒤에 닿든 아무 물체도 빠지지 않음
# ---------------------------------------------------------------------------

def _select_end(s):
    """[재수정 7차, 2026-12-18] 'held' 의 Delete 는 누를 때 나가 서버가 409 edit_stale 로 받지 않고, 'normal' 은 고른 물체가 비어
    나가지 않습니다. 보낸 수(1·0)는 길이 다를 뿐이라 견주지 않고, 서버가 받아들인 빼기 수(0)와 서버·화면의 빠진 물체를 견줍니다."""
    look = s["end"]["look"]
    accepted = len([a for a in s["editAnswers"] if a["status"] == 200])
    return {"accepted": accepted, "excluded": s["excluded"], "serverExcluded": s["serverExcluded"],
            "kernel": s["server"]["resolved"].get("thin_kernel"), "errors": _errors(look), "look": _seen(look)}


def test_R2_07_고르고_되돌린_뒤의_Delete_는_빼지_않음(run):
    held = step(run, "select_undo_delete_held")
    # [재수정 7차, 2026-12-18] 되돌리기 답을 붙잡은 동안 누른 Delete 는 누를 때 나가고(재수정 3~6차에는 줄에 서서 0), 서버가 되돌리기
    # 뒤에 받아 누를 때 보던 분석과 달라 받지 않습니다(24.8 의 63). 화면은 예전 알림 글(3초)을 띄웁니다
    assert held["sentAtPress"] == 1, "되돌리기 답을 붙잡은 동안 누른 Delete 가 누를 때 나가지 않았습니다(보려는 순서)"
    assert held["editAnswers"] == [{"status": 409, "code": "edit_stale"}], held["editAnswers"]
    assert any("분석 결과가 바뀌어" in t for t in held["toasts"]), held["toasts"]
    normal = step(run, "select_undo_delete_normal")
    # 되돌리기의 사진 상태를 받아 분석이 바뀐 때(결과 표를 받기 전) 고른 물체가 이미 비어 Delete 가 아무것도 하지 않음
    assert normal["selectedBeforeResult"] == 0 and normal["sentAtPress"] == 0, (normal["selectedBeforeResult"], normal["sentAtPress"])
    for order in ("held", "normal"):
        s = step(run, "select_undo_delete_" + order)
        assert s["undoStatus"] == 200, (order, s["undoStatus"])
        end = _select_end(s)
        assert end["accepted"] == 0 and end["excluded"] == [] and end["serverExcluded"] == [] and end["errors"] == [], (order, end)
        assert end["look"]["kernel"] == s["kernelBefore"], (order, end, s["kernelBefore"])


def test_R2_07_두_차례의_끝에_보이는_것이_같음(run):
    assert _select_end(step(run, "select_undo_delete_held")) == _select_end(step(run, "select_undo_delete_normal"))
