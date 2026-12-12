"""순서와 무관한 설정 맞추기의 흐름 시험(셋째 파일): 재수정 1차(2026-12-12)에서 독립 검증이 찾은 순서.

검증이 '답이 화면에 닿는 차례만 다른데 조용해진 뒤 보이는 것이 다름'을 찾은 순서를 실제 서버·브라우저에서 만듭니다(같은 도구
tools/phase4_sync_e2e.js 의 --group refix). 하는 일과 원칙은 test_app_sync_e2e.py 와 같습니다(답을 지어내지 않고 요청이 서버에
닿는 때와 진짜 답이 화면에 닿는 때만 바꿈, 보려는 순서가 만들어지지 않으면 세 번까지 다시 만들고 그래도 안 되면 실패).
걸음마다 고치기 전 판(d7ebeac)에서 실패하는 것을 먼저 보았습니다(docs/PHASE4_PLAN.md 24.12).
이 파일만 몇 걸음 돌리려면 PLANTIMG_SYNC_E2E_ONLY 에 걸음 이름을 쉼표로 주십시오.
"""

import re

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
# ---------------------------------------------------------------------------

def _edit_chain_end(s):
    assert s["K"] and s["kEnd"] == "done" and s["edit"]["status"] == 409, (s.get("K"), s.get("kEnd"), s.get("edit"))
    assert s["afterPress"]["exportAfter"], "Ctrl+S 가 이어 내보내기로 걸리지 않았습니다(보려는 순서가 아님)"
    assert s["exported"] is True, "내보내기 요청이 나가지 않았습니다"
    assert s["export"] is not None and s["export"]["status"] == "done" and s["fileName"] in s["export"]["names"], s["export"]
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
    assert len(resent) == 1, resent
    assert s["end"]["look"]["currentId"] == s["ids"]["A"]
    assert_quiet_end(s, kernel="rect", thin=3)
    assert s["end"]["others"][s["ids"]["A"]]["given"].get("thin_iterations") == 3, s["end"]["others"]
    assert_one_asker(s)


# ---------------------------------------------------------------------------
# func-2: 축척·분석 답을 Ctrl+S 뒤에 잃어도(서버는 받음) 다시 물은 뒤 한 번 내보냄
# ---------------------------------------------------------------------------

def _lost_after_press(s):
    assert s["afterPress"]["exportAfter"], "Ctrl+S 가 이어 내보내기로 걸리지 않았습니다(보려는 순서가 아님)"
    assert s["afterLoss"]["exportAfter"], "끊김을 받자 걸어 둔 이어 내보내기를 거뒀습니다"
    exports = [r for r in s["requests"] if r["kind"] == "export"]
    assert len(exports) == 1, exports
    assert s["ends"]["J"]["state"] == "done", s["ends"]
    assert exports[0]["t"] > s["ends"]["J"]["t"], (exports[0]["t"], s["ends"])
    assert s["export"] is not None and s["export"]["status"] == "done" and s["fileName"] in s["export"]["names"], s["export"]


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
    s = step(run, "scale_held_ctrl_s_conflict")
    assert s["exportsAtPress"] == 0, s["exportsAtPress"]
    assert s["afterPress"]["exportAfter"] and "분석이 끝나면 이어서 내보냅니다." in s["afterPress"]["toast"], s["afterPress"]
    assert s["other"]["status"] == 202 and s["otherEnd"] == "done" and s["put"]["status"] == 409, (s["other"], s["otherEnd"], s["put"])
    assert s["exported"] is False and [r for r in s["requests"] if r["kind"] == "export"] == []
    notices = s["end"]["look"]["notices"]
    assert [n["source"] for n in notices if n["error"] and n["source"] == "export-chain"] == ["export-chain"], notices
    assert "이어서 내보냅니다" not in s["end"]["look"]["toast"], s["end"]["look"]["toast"]
    assert s["end"]["look"]["exportAfter"] in (None, False)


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


# ---------------------------------------------------------------------------
# func-6: 맞지 않는 값의 거절 답이 A 를 떠나기 전·B 를 보는 동안·A 로 돌아와 읽는 중·다 읽은 뒤 어느 때 닿아도 끝이 같음
# ---------------------------------------------------------------------------

BAD_AWAY = ("before_leave", "on_b", "back_loading", "back_ready")


def _bad_away_end(s):
    look = s["end"]["look"]
    assert s["post"]["status"] == 400, s["post"]
    assert look["currentId"] == s["ids"]["A"], (look["currentId"], s["ids"])
    keys = ("status", "minArea", "kernel", "thin", "tableDimmed", "primary", "rows", "tableCount", "fileShown")
    return {"notices": [(n["source"], n["error"], n["text"]) for n in look["notices"]], "look": {k: look[k] for k in keys},
            "unsent": look["sync"]["unsent"]}


def test_func6_떠난_뒤에_닿은_거절은_글을_남기지_않음(run):
    for when in ("back_loading", "back_ready"):
        end = _bad_away_end(step(run, "bad_value_away_" + when))
        assert [n for n in end["notices"] if n[1]] == [], (when, end["notices"])
    s = step(run, "bad_value_away_back_loading")
    assert s["loadingAtDeliver"], "거절 답을 줄 때 A 를 읽는 중이 아니었습니다(보려는 순서가 아님)"


def test_func6_B_를_보는_동안_A_의_거절_글이_뜨지_않음(run):
    s = step(run, "bad_value_away_on_b")
    g = s["afterDeliver"]
    assert g["currentId"] == s["ids"]["B"], g["currentId"]
    assert [n for n in g["notices"] if n["error"]] == [], g["notices"]


def test_func6_보통_차례는_떠나기_전에_거절_글을_보임(run):
    s = step(run, "bad_value_away_before_leave")
    errors = [n for n in s["afterDeliver"]["notices"] if n["error"]]
    assert len(errors) == 1 and errors[0]["source"] == "analyze", s["afterDeliver"]["notices"]


def test_func6_네_차례의_끝에_보이는_것이_같음(run):
    ends = {when: _bad_away_end(step(run, "bad_value_away_" + when)) for when in BAD_AWAY}
    for when in BAD_AWAY:
        assert ends[when] == ends["before_leave"], (when, ends[when], ends["before_leave"])


# ---------------------------------------------------------------------------
# func-7: 분석 오류를 화면이 알기 전에 누른 Ctrl+S 와 안 뒤에 누른 Ctrl+S 의 끝 글이 같음(첫 누름은 막고, 둘째 누름은 보냄)
# ---------------------------------------------------------------------------

def _error_export(s):
    """오류 글(사진 파일 이름은 걸음마다 다르므로 'A.png' 로 바꿈)"""
    assert s["kEnd"] == "error", s["kEnd"]
    name = lambda text: re.sub(r"'[^']*\.png'", "'A.png'", text)
    errors = lambda g: sorted((n["source"], name(n["text"])) for n in g["notices"] if n["error"])
    return {"first": errors(s["first"]), "second": errors(s["second"]), "exports": (s["exportsFirst"], s["exportsSecond"])}


def test_func7_첫_누름은_두_차례_모두_내보내지_않고_이어_내보내기_글(run):
    for order in ("press_first", "error_first"):
        s = step(run, "error_export_" + order)
        e = _error_export(s)
        assert e["exports"][0] == 0, (order, e)
        assert [src for src, _ in e["first"]] == ["analyze", "export-chain"], (order, e["first"])
    assert step(run, "error_export_press_first")["afterPress"]["exportAfter"], "Ctrl+S 가 이어 내보내기로 걸리지 않았습니다(보려는 순서가 아님)"


def test_func7_둘째_누름은_두_차례_모두_보냄(run):
    for order in ("press_first", "error_first"):
        s = step(run, "error_export_" + order)
        e = _error_export(s)
        assert e["exports"] == (0, 1) and s["exported"] is True, (order, e)
        assert s["export"] is not None and s["export"]["status"] == "error", (order, s["export"])


def test_func7_두_차례의_끝에_보이는_것이_같음(run):
    a, b = step(run, "error_export_press_first"), step(run, "error_export_error_first")
    assert _error_export(a) == _error_export(b)


def test_func7_오류_글을_닫은_뒤의_첫_누름은_곧바로_보냄(run):
    """사용자가 분석 오류 글을 [닫기]로 닫았으면 오류를 확인한 것이므로 첫 누름도 막지 않습니다(사용자 행동이 다른 길)."""
    s = step(run, "error_export_closed")
    assert s["kEnd"] == "error", s["kEnd"]
    assert [n for n in s["closedLook"]["notices"] if n["error"]] == [], s["closedLook"]["notices"]
    assert s["firstExported"] is True and s["exportsFirst"] == 1, (s["firstExported"], s["exportsFirst"])
    assert "export-chain" not in [n["source"] for n in s["first"]["notices"] if n["error"]], s["first"]["notices"]


# ---------------------------------------------------------------------------
# func-3: 앞 요청(되돌리기·축척·분석)의 답을 붙잡은 채 누른 둘째 명령(다시 하기·축척·되돌리기)을 버리지 않음. 답을 받고 조용해진
# 뒤에 누른 차례와 끝이 같음
# ---------------------------------------------------------------------------

SECOND = {"undo_redo": {"undo": 1, "redo": 1, "scale": 0}, "scale_twice": {"undo": 0, "redo": 0, "scale": 2},
          "toggle_undo": {"undo": 1, "redo": 0, "scale": 0}}


def _second_end(s):
    look = s["end"]["look"]
    assert [n for n in look["notices"] if n["error"]] == [], look["notices"]
    keys = ("status", "kernel", "dpi", "chip", "rows", "tableCount", "tableDimmed", "primary")
    return {"look": {k: look[k] for k in keys}, "sent": s["sent"]}


def test_func3_앞_답을_붙잡은_채_누른_둘째_명령도_서버에_감(run):
    for what, sent in SECOND.items():
        s = step(run, "second_command_%s_held" % what)
        assert s["sent"] == sent, (what, s["sent"])


def test_func3_두_차례의_끝에_보이는_것이_같음(run):
    ends = {}
    for what in SECOND:
        held, normal = _second_end(step(run, "second_command_%s_held" % what)), _second_end(step(run, "second_command_%s_normal" % what))
        assert held == normal, (what, held, normal)
        ends[what] = held["look"]
    assert ends["undo_redo"]["kernel"] == "rect", "되돌린 뒤 다시 해 [정사각형]으로 끝납니다"
    assert ends["scale_twice"]["dpi"] == "450", "나중에 친 450 dpi 로 끝납니다"
    assert ends["toggle_undo"]["kernel"] != "rect", "[정사각형]을 되돌려 끝납니다"
