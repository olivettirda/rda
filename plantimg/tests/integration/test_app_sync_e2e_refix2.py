"""순서와 무관한 설정 맞추기의 흐름 시험(넷째 파일): 재수정 1차(2026-12-12)에서 독립 검증이 찾은 순서 가운데 func-6·func-7·func-3.

test_app_sync_e2e_refix.py 와 같은 도구(tools/phase4_sync_e2e.js)의 --group refix2 입니다. 걸음이 늘어 한 파일의 180초 한도에
들지 않아 나눴습니다(걸음과 단언은 그대로 옮김). 하는 일과 원칙은 test_app_sync_e2e.py 와 같습니다(답을 지어내지 않고 요청이
서버에 닿는 때와 진짜 답이 화면에 닿는 때만 바꿈, 보려는 순서가 만들어지지 않으면 세 번까지 다시 만들고 그래도 안 되면 실패).
걸음마다 고치기 전 판에서 실패하는 것을 먼저 보았습니다(docs/PHASE4_PLAN.md 24.12).
이 파일만 몇 걸음 돌리려면 PLANTIMG_SYNC_E2E_ONLY 에 걸음 이름을 쉼표로 주십시오.
"""

import re

import pytest

from tests.integration.test_app_sync_e2e import (FILE_LIMIT, NODE_DEADLINE, ONLY, STEP_LIMIT, assert_clean_watch,
                                                 assert_one_asker, assert_quiet_end, run_tool, step)

GROUP = "refix2"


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
    """[재수정 6차] 예약은 누를 때 서버로 가고(PHASE4_PLAN 24.8 의 51), 화면이 모르는 채 끝난 내 분석의 오류는 서버가 한 번 막습니다
    (24.8 의 54: 작업 오류 export_chain). 그래서 첫 누름의 내보내기 요청은 0 이 아니라 1 이고, 그 작업은 결과 폴더 없이
    export_chain 으로 끝납니다. 보이는 끝(첫 누름 뒤 [analyze, export-chain] 글)은 예전과 같습니다. 'press_first' 의 보려는 순서는
    '분석 요청의 답을 화면이 아직 받지 않은 때 누름'(누른 뒤 busy 에 analyze-request)입니다."""
    for order in ("press_first", "error_first"):
        s = step(run, "error_export_" + order)
        e = _error_export(s)
        assert e["exports"][0] == 1, (order, e)
        first = s["firstExport"]
        assert first is not None and (first["status"], first["code"], first["folder"]) == ("error", "export_chain", False), (order, first)
        assert [src for src, _ in e["first"]] == ["analyze", "export-chain"], (order, e["first"])
    assert "analyze-request" in step(run, "error_export_press_first")["afterPress"]["busy"], \
        "누를 때 분석 요청의 답을 이미 받았습니다(보려는 순서가 아님)"


def test_func7_둘째_누름은_두_차례_모두_보냄(run):
    for order in ("press_first", "error_first"):
        s = step(run, "error_export_" + order)
        e = _error_export(s)
        assert e["exports"] == (1, 2) and s["exported"] is True, (order, e)
        assert s["export"] is not None and s["export"]["status"] == "error", (order, s["export"])
        assert s["export"]["code"] != "export_chain" and s["export"]["folder"] is False, (order, s["export"])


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
    # [재수정 7차, 2026-12-18] toggle_undo 의 'held': 작업이 서버에서 끝난 뒤(화면은 분석 답도 모름) 누른 되돌리기가 누를 때 나감
    held = step(run, "second_command_toggle_undo_held")
    assert held["kEnd"] == "done" and held["sentWhileHeld"] == 1, (held["kEnd"], held["sentWhileHeld"])


def test_func3_두_차례의_끝에_보이는_것이_같음(run):
    ends = {}
    for what in SECOND:
        held, normal = _second_end(step(run, "second_command_%s_held" % what)), _second_end(step(run, "second_command_%s_normal" % what))
        assert held == normal, (what, held, normal)
        ends[what] = held["look"]
    assert ends["undo_redo"]["kernel"] == "rect", "되돌린 뒤 다시 해 [정사각형]으로 끝납니다"
    assert ends["scale_twice"]["dpi"] == "450", "나중에 친 450 dpi 로 끝납니다"
    assert ends["toggle_undo"]["kernel"] != "rect", "[정사각형]을 되돌려 끝납니다"


def test_func3_줄에_둔_되돌리기는_다른_사진으로_옮겨도_A_에_감(run):
    """모양 단추 → (분석 답을 붙잡은 채) Ctrl+Z → B 로 옮김. 분석 답이 옮기기 앞에 닿든 뒤에 닿든 A 에 되돌리기가 한 번 가고
    서버의 A 가 [정사각형] 앞의 모양으로 돌아옵니다. 고치기 전(128880d)에는 옮기기 뒤에 닿으면 줄에 둔 되돌리기를 버렸습니다."""
    ends = {}
    for order in ("held", "normal"):
        s = step(run, "second_command_toggle_undo_switch_%s" % order)
        # [재수정 7차, 2026-12-18] 되돌리기는 줄에 서지 않고 누를 때 나갑니다(재수정 3~6차에는 0). 작업은 서버에서 끝난 뒤입니다
        assert s["kEnd"] == "done" and s["undoWhileHeld"] == 1, (order, s["kEnd"], s["undoWhileHeld"])
        assert s["undoSent"] == 1, (order, s["undoSent"])
        assert s["serverA"]["resolved"].get("thin_kernel") == s["serverBefore"]["resolved"].get("thin_kernel"), (order, s["serverA"])
        assert s["serverA"]["pending"] is None, s["serverA"]
        look = s["end"]["look"]
        assert look["currentId"] == s["ids"]["B"], look["currentId"]
        assert [n for n in look["notices"] if n["error"]] == [], look["notices"]
        keys = ("status", "kernel", "dpi", "chip", "rows", "tableCount", "tableDimmed", "primary")
        ends[order] = {"look": {k: look[k] for k in keys}, "A": {k: s["serverA"][k] for k in ("resolved", "status", "analyzed")}}
    held = step(run, "second_command_toggle_undo_switch_held")
    assert held["undoBeforeDeliver"] == 1, "누를 때 나간 되돌리기 하나뿐이어야 합니다(B 로 옮기며 다시 보내지 않음)"
    assert ends["held"] == ends["normal"], ends
