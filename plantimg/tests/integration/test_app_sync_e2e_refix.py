"""순서와 무관한 설정 맞추기의 흐름 시험(셋째 파일): 재수정 1차(2026-12-12)에서 독립 검증이 찾은 순서.

검증이 '답이 화면에 닿는 차례만 다른데 조용해진 뒤 보이는 것이 다름'을 찾은 순서를 실제 서버·브라우저에서 만듭니다(같은 도구
tools/phase4_sync_e2e.js 의 --group refix). 하는 일과 원칙은 test_app_sync_e2e.py 와 같습니다(답을 지어내지 않고 요청이 서버에
닿는 때와 진짜 답이 화면에 닿는 때만 바꿈, 보려는 순서가 만들어지지 않으면 세 번까지 다시 만들고 그래도 안 되면 실패).
걸음마다 고치기 전 판(d7ebeac)에서 실패하는 것을 먼저 보았습니다(docs/PHASE4_PLAN.md 24.12). func-6·func-7·func-3 의 걸음은 한 파일의
180초 한도에 들게 넷째 파일 test_app_sync_e2e_refix2.py(--group refix2)에 있습니다.
이 파일만 몇 걸음 돌리려면 PLANTIMG_SYNC_E2E_ONLY 에 걸음 이름을 쉼표로 주십시오.
"""

import pytest

from tests.integration.test_app_sync_e2e import (FILE_LIMIT, NODE_DEADLINE, ONLY, STEP_LIMIT, assert_clean_watch,
                                                 assert_one_asker, assert_quiet_end, run_tool, step)

GROUP = "refix"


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
    for name, s in run["steps"].items():
        if s.get("watch"):
            assert_clean_watch(s)


def test_규칙_상태가_끝에_조용하다(run):
    """getState().sync: 끝에 도는 중·기다리는 숫자·보내지 않은 변경·걸어 둔 이어 내보내기가 없습니다."""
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


# ---------------------------------------------------------------------------
# SUITE-01: 편집·되돌리기의 409 가 작업 끝보다 먼저 화면에 닿아도 이어 내보내기가 끝남
# [재수정 4차 (나), 2026-12-12] 이 화면의 분석 요청은 보낸 편집의 답 뒤에 나가므로 K 는 다른 창이 넣고, 편집은 K 가 도는 동안
# 서버에 닿아 409 busy 를 받습니다(두 갈래의 차이는 409 를 화면에 주는 때: K 가 끝나기 전·뒤). 기대값은 그대로입니다
# (tools/phase4_sync_e2e.js 의 R1 풀이, 규칙 시험 SUITE01 과 같은 맞춤)
# ---------------------------------------------------------------------------

def _edit_chain_end(s):
    """[재수정 6차] 예약은 누를 때 서버로 가고(PHASE4_PLAN 24.8 의 51), '이어 내보내기를 걸었는지'(getState().exportAfter)는 화면
    속 상태라 보려는 순서의 조건으로 쓰지 않습니다. 대신 누른 뒤에도 K 가 서버에서 돌고 있었고(예약이 K 에 핀함), 내보낸 파일의
    A 가 K 의 결과([정사각형])인지를 봅니다(K 를 기다리지 않고 떴다면 처음 모양)."""
    assert s["K"] and s["kEnd"] == "done" and s["edit"]["status"] == 409, (s.get("K"), s.get("kEnd"), s.get("edit"))
    assert s["kAtPress"] in ("queued", "running"), "누른 뒤 K 가 이미 끝났습니다(보려는 순서가 아님): %s" % s["kAtPress"]
    assert "export" in s["afterPress"]["busy"], s["afterPress"]["busy"]
    assert s["exported"] is True, "내보내기 요청이 나가지 않았습니다"
    assert s["export"] is not None and s["export"]["status"] == "done" and s["fileName"] in s["export"]["names"], s["export"]
    assert s["export"]["images"][s["fileName"]]["kernel"] == "rect", s["export"]["images"]
    assert len([r for r in s["requests"] if r["kind"] == "export"]) == 1, [r for r in s["requests"] if r["kind"] == "export"]
    assert_quiet_end(s, kernel="rect")
    assert_one_asker(s)


def test_SUITE01_빼기의_409_가_작업_끝보다_먼저_닿음(run):
    s = step(run, "edit_409_before_job_end")
    assert s["heldAtRelease"] >= 1, "409 를 줄 때 작업 묻기를 붙잡고 있지 않았습니다(보려는 순서가 아님)"
    _edit_chain_end(s)


def test_SUITE01_빼기의_409_가_작업_끝보다_나중에_닿음(run):
    _edit_chain_end(step(run, "edit_409_after_job_end"))


def test_SUITE01_되돌리기의_409_가_작업_끝보다_먼저_닿음(run):
    s = step(run, "undo_409_before_job_end")
    assert s["heldAtRelease"] >= 1
    _edit_chain_end(s)


def test_SUITE01_두_차례의_끝에_보이는_것이_같다(run):
    a, b = step(run, "edit_409_before_job_end"), step(run, "edit_409_after_job_end")
    keys = ("status", "kernel", "thin", "tableDimmed", "primary", "fileShown", "rows")
    assert {k: a["end"]["look"][k] for k in keys} == {k: b["end"]["look"][k] for k in keys}
    assert [n["text"] for n in a["end"]["look"]["notices"]] == [n["text"] for n in b["end"]["look"]["notices"]]


# ---------------------------------------------------------------------------
# func-1: D4 의 셋째 순서(빼기 409 가 A 로 돌아와 읽는 중에 닿음)
# ---------------------------------------------------------------------------

def test_func1_빼기_409_가_A_를_다시_읽는_중에_닿아도_친_숫자를_보냄(run):
    s = step(run, "number_remove_back_loading")
    assert (s["remove"]["status"], s["remove"]["code"]) == (409, "busy"), s["remove"]
    assert s["currentAtDeliver"] == s["ids"]["A"] and s["loadingAtDeliver"], (s["currentAtDeliver"], s["loadingAtDeliver"])
    assert "noResend" not in s, s.get("noResend")
    resent = [r for r in s["requests"] if r["kind"] == "analyze" and (r.get("body") or {}).get("settings", {}).get("thin_iterations") == 3]
    # 재수정 3차: 다른 창의 작업이 B 를 읽는 동안 끝나 판이 올라, 세기 3 은 옛 판으로 한 번 409 version_conflict 를 받고 받은 판으로
    # 한 번 다시 갑니다(그 밖의 다시 보냄은 없음). 마지막 답은 202
    assert s["resend"][-1]["status"] == 202, s["resend"]
    assert s["resend"][:-1] in ([], [{"status": 409, "code": "version_conflict"}]), s["resend"]
    assert len(resent) == len(s["resend"]), (resent, s["resend"])
    assert s["end"]["look"]["currentId"] == s["ids"]["A"]
    # 재수정 3차: 409 busy 는 다른 창의 축척 바꿈(작업)으로 만듭니다(내 분석이 도는 동안의 빼기는 그 끝을 기다림). 모양 단추는 누르지 않음
    assert s["other"]["status"] == 200 and s["other"]["job"], s["other"]
    assert_quiet_end(s, kernel="disk", thin=3)
    assert s["end"]["others"][s["ids"]["A"]]["given"].get("thin_iterations") == 3, s["end"]["others"]
    assert_one_asker(s)


# ---------------------------------------------------------------------------
# func-2: 축척·분석 답을 Ctrl+S 뒤에 잃어도(서버는 받음) 다시 물은 뒤 한 번 내보냄
# ---------------------------------------------------------------------------

def _lost_after_press(s):
    """[재수정 6차] 예약은 누를 때 서버로 가므로(PHASE4_PLAN 24.8 의 51) 예전 단언('걸어 둔 이어 내보내기가 끊김 뒤에도 남음',
    '내보내기 요청은 J 가 끝난 뒤')은 화면이 기다리던 방식의 것입니다. 대신 누른 뒤에도 J 가 서버에서 끝나지 않았고(보려는 순서),
    내보내기가 한 번이며, 내보낸 파일의 A 가 J 의 결과(축척 300 dpi 또는 [정사각형])인지를 봅니다(J 를 기다리지 않고 떴다면
    600 dpi·처음 모양)."""
    assert s["jAtPress"] in ("queued", "running"), "누른 뒤 J 가 이미 끝났습니다(보려는 순서가 아님): %s" % s["jAtPress"]
    assert "export" in s["afterPress"]["busy"], s["afterPress"]["busy"]
    exports = [r for r in s["requests"] if r["kind"] == "export"]
    assert len(exports) == 1, exports
    assert s["ends"]["J"]["state"] == "done", s["ends"]
    assert s["export"] is not None and s["export"]["status"] == "done" and s["fileName"] in s["export"]["names"], s["export"]
    mine = s["export"]["images"][s["fileName"]]
    if s["kind"] == "scale":
        assert round(mine["dpi"]) == 300, mine
    else:
        assert mine["kernel"] == "rect", mine


def test_func2_축척_답을_Ctrl_S_뒤에_잃어도_한_번_내보냄(run):
    s = step(run, "scale_lost_after_ctrl_s")
    _lost_after_press(s)
    assert_quiet_end(s, dpi=300)


def test_func2_분석_답을_Ctrl_S_뒤에_잃어도_한_번_내보냄(run):
    s = step(run, "analyze_lost_after_ctrl_s")
    _lost_after_press(s)
    assert_quiet_end(s, kernel="rect")


# ---------------------------------------------------------------------------
# func-10: 축척 요청이 가는 중의 Ctrl+S 는 걸어 두고, 축척이 거절되면 내보내지 않고 글을 띄움(01b85bf 와 달라진 동작. PLAN 24.8)
# ---------------------------------------------------------------------------

def test_func10_축척_요청이_가는_중의_Ctrl_S_는_걸어_두고_축척이_거절되면_내보내지_않음(run):
    """[재수정 6차] 예약은 누를 때 서버로 갑니다(PHASE4_PLAN 24.8 의 51: 그 사진은 축척이 가는 중이라 hold 로 cap 을 기다림).
    그래서 누른 때의 내보내기 요청은 0 이 아니라 1 이고, 축척이 거절되면 화면이 그 예약을 그만둬 결과 폴더가 생기지 않습니다.
    보이는 끝(내보내지 않음, 'export-chain' 글, 알림)은 예전과 같습니다."""
    s = step(run, "scale_held_ctrl_s_conflict")
    assert s["exportsAtPress"] == 1, s["exportsAtPress"]
    # 재수정 3차(R2-05): 축척 요청만 기다리는 이어 내보내기는 '앞서 누른 작업이 끝나면 이어서 내보냅니다.'(분석을 기다릴 때만 '분석이 …')
    # [재수정 7차, 2026-12-18] 예약에 cap 이 없어져(24.8 의 64) 화면 안쪽의 '기다리는 cap'(exportAfter)은 늘 비어 있습니다. 사용자가
    # 보는 것으로 봅니다: 누른 뒤 '내보내는 중'(busy 의 export)과 같은 알림 글. 예약은 서버가 축척 요청(앞 번호) 뒤에 처리합니다
    assert "export" in s["afterPress"]["busy"] and "앞서 누른 작업이 끝나면 이어서 내보냅니다." in s["afterPress"]["toast"], s["afterPress"]
    assert s["other"]["status"] == 202 and s["otherEnd"] == "done" and s["put"]["status"] == 409, (s["other"], s["otherEnd"], s["put"])
    assert s["exportsEnd"] == 1 and len([r for r in s["requests"] if r["kind"] == "export"]) == 1, s["exportsEnd"]
    assert s["export"] is not None and s["export"]["status"] == "error" and s["export"]["folder"] is False, s["export"]
    notices = s["end"]["look"]["notices"]
    assert [n["source"] for n in notices if n["error"] and n["source"] == "export-chain"] == ["export-chain"], notices
    assert "이어서 내보냅니다" not in s["end"]["look"]["toast"], s["end"]["look"]["toast"]
    assert s["end"]["look"]["exportAfter"] in (None, False) and "export" not in s["end"]["look"]["busy"], s["end"]["look"]["busy"]
    assert s["export"]["code"] == "export_chain", s["export"]          # [재수정 7차] 서버가 거절된 축척 요청을 보고 그만둠(24.8 의 65)


# ---------------------------------------------------------------------------
# func-4: 이 창의 분석 답을 붙잡은 사이 다른 창이 A 를 빼도, 답이 빼기 앞에 닿든 뒤에 닿든 끝에 오류 글이 없음
# ---------------------------------------------------------------------------

def _removed_end(s):
    """빠진 뒤 보이는 것(사진 번호는 걸음마다 다르므로 A·B 의 자리로 바꿈)"""
    assert s["kEnd"] == "done" and s["removed"] == 200, (s["kEnd"], s["removed"])
    g = s["afterGone"]
    assert [n for n in g["notices"] if n["error"]] == [], g["notices"]
    assert g["currentId"] is None, g["currentId"]                  # 보던 사진을 비움(내가 뺄 때와 같음)
    role = {s["ids"]["A"]: "A", s["ids"]["B"]: "B"}
    files = [role[f["id"]] for f in g["files"] if f["id"] in role]
    assert files == ["B"], files
    keys = ("status", "kernel", "thin", "tableDimmed", "primary", "rows", "tableCount")
    return {"notices": [n["text"] for n in g["notices"]], "files": files, "look": {k: g[k] for k in keys}}


def test_func4_다른_창이_뺀_뒤에_분석_답이_닿아도_오류_글이_남지_않음(run):
    _removed_end(step(run, "other_window_removes_remove_first"))


def test_func4_두_차례의_끝에_보이는_것이_같음(run):
    a, b = step(run, "other_window_removes_answer_first"), step(run, "other_window_removes_remove_first")
    assert _removed_end(a) == _removed_end(b)
    for s in (a, b):
        assert s["end"]["look"]["currentId"] == s["ids"]["B"]


# ---------------------------------------------------------------------------
# func-5: 고른 사진의 읽기 답을 끊김에 잃어도, 연결이 돌아오면 그 사진을 다시 읽어 답이 끊기기 전에 닿은 때와 같이 끝남
# ---------------------------------------------------------------------------

def _loaded_end(s):
    look = s["end"]["look"]
    assert look["currentId"] == s["ids"]["B"], ("고른 사진 B 를 보이지 않습니다", look["currentId"], s["ids"])
    assert look["loading"] in (None, False) and look["offline"] is False and look["offlineAlert"] == "", look
    assert [n for n in look["notices"] if n["error"]] == [], look["notices"]
    role = {s["ids"]["A"]: "A", s["ids"]["B"]: "B"}
    files = [(role[f["id"]], f["current"]) for f in look["files"] if f["id"] in role]
    keys = ("status", "kernel", "thin", "tableDimmed", "primary", "rows", "tableCount", "fileShown", "version")
    return {"notices": [n["text"] for n in look["notices"]], "files": files, "look": {k: look[k] for k in keys}}


def test_func5_읽기_답을_끊김에_잃어도_연결이_돌아오면_고른_사진을_보임(run):
    s = step(run, "load_lost_then_online_lost")
    assert s["load"] == 202 and s["afterLoss"]["offline"] is True, (s.get("load"), s["afterLoss"]["offline"])
    _loaded_end(s)


def test_func5_두_차례의_끝에_보이는_것이_같음(run):
    a, b = step(run, "load_lost_then_online_lost"), step(run, "load_lost_then_online_normal")
    assert _loaded_end(a) == _loaded_end(b)
