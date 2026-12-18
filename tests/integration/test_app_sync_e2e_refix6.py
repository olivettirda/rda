"""순서와 무관한 설정 맞추기의 흐름 시험(여덟째 파일): 재수정 5차(2026-12-12)에서 재확인 4차가 찾은 순서 R4-02·R4-04·R4-06.

test_app_sync_e2e.py 와 같은 도구(tools/phase4_sync_e2e.js)의 --group refix6 입니다. 하는 일과 원칙은 test_app_sync_e2e.py 와
같습니다(답을 지어내지 않고 요청이 서버에 닿는 때와 진짜 답이 화면에 닿는 때만 바꿈, 보려는 순서가 만들어지지 않으면 세 번까지
다시 만들고 그래도 안 되면 실패). 지적마다 두 갈래를 돌립니다. 서버 쪽 차례는 두 갈래가 같고 답이 화면에 닿는 때만 다르므로,
조용해진 뒤 보이는 것과 내보낸 횟수가 같아야 합니다(사용자 결정 2026-12-11. 3초 안에 사라지는 알림 글은 견주지 않음). 걸음마다
고치기 전 판(2f0dad0 의 sync.js·app.js·server)에서 실패하는 것을 먼저 보았습니다(docs/PHASE4_PLAN.md 24.16). R4-01·R4-03 은
test_app_sync_e2e_refix5.py 의 ctrl_s_then_delete_* 와 test_app_e2e.py 의 export_then_delete, R3-06·R4-05 는 refix5 의 undo_queued_other_* 와
test_app_sync_api.py 가 봅니다. 이 파일만 몇 걸음 돌리려면 PLANTIMG_SYNC_E2E_ONLY 에 걸음 이름을 쉼표로 주십시오.
"""

import pytest

from tests.integration.test_app_sync_e2e import (FILE_LIMIT, NODE_DEADLINE, ONLY, STEP_LIMIT, assert_clean_watch,
                                                 assert_one_asker, run_tool, step)

GROUP = "refix6"
EXPORT_AGAIN = "앞서 누른 내보내기를 처리하는 중이라 받지 않았습니다. 끝난 뒤에 다시 눌러 주십시오."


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
    """빠진 사진의 분석 404 와 받지 않는 값의 400 은 보려는 끝이라 그 걸음에서만 받아 둡니다(w.watch.allow). 그 밖은 실패입니다."""
    for name, s in run["steps"].items():
        if s.get("watch"):
            assert_clean_watch(s)
            assert_one_asker(s)


def test_규칙_상태가_끝에_조용하다(run):
    """getState().sync: 끝에 도는 중·기다리는 숫자·보내지 않은 변경·걸어 둔 이어 내보내기·내보내기 잠금이 없습니다."""
    for name, s in run["steps"].items():
        if not s.get("end"):
            continue
        look = s["end"]["look"]
        sync = look["sync"]
        assert sync is not None, name
        assert sync["running"] is False and sync["wait"] is None and sync["pendingJob"] is None, (name, sync)
        assert sync["overlay"] is None and sync["unsent"] == [] and sync["waiting"] is False, (name, sync)
        assert sync["caps"] == 0, (name, sync)   # 재수정 6차: 잠금(fence) 대신 기다리는 예약의 cap 이 남지 않음
        assert look["exportAfter"] in (None, False), (name, look["exportAfter"])


def _errors(look):
    return [(n["source"], n["text"]) for n in look["notices"] if n["error"]]


def _seen(look, ids):
    """끝에 보이는 것. 사진 번호는 걸음마다 새 사본이라 다르므로 그 걸음의 사진 이름(A·B)으로 바꿔 견줍니다."""
    keys = ("status", "rows", "tableCount", "tableDimmed", "primary", "kernel", "minArea")
    out = {k: look[k] for k in keys}
    out["current"] = next((name for name, i in ids.items() if i == look["currentId"]), look["currentId"])
    out["files"] = sorted(name for name, i in ids.items() if i in [f["id"] for f in look["files"]])
    return out


# ---------------------------------------------------------------------------
# R4-04: 이어 내보내기를 기다리는 동안에도 '내보내는 중'이 보여, 끝난 것을 보고 다시 누른 Ctrl+S 는 두 갈래 모두 받아들여짐
# ---------------------------------------------------------------------------

def test_R4_04_첫_CtrlS_뒤에는_두_갈래_모두_내보내는_중이_보이고_둘째_CtrlS_도_내보낸다(run):
    held = step(run, "ctrl_s_twice_held")
    # [재수정 6차] 'held' 에서도 서버는 그 분석이 이미 끝났으면 예약 때 바로 내보내므로 400ms 안에 끝날 수 있습니다. 그래서 '내보내는
    # 중'은 아래처럼 내보내기 답이 아직 없을 때만 보고, R4-04 의 핵심(두 번 누르면 두 번 내보냄)은 두 갈래 모두 exports == 2 로 봅니다
    # [재수정 6차] 예약은 누를 때 바로 나가 답이 곧 오므로, 보려는 순서는 '누를 때 분석 답이 화면에 닿지 않았음'입니다
    assert held["analyzeDeliveredAtPress"] is False, "분석 답을 붙잡은 채 첫 Ctrl+S 를 누릅니다(보려는 순서)"
    assert step(run, "ctrl_s_twice_normal")["analyzeDeliveredAtPress"] is True
    for order in ("held", "normal"):
        s = step(run, "ctrl_s_twice_" + order)
        # 'normal' 은 바로 내보내 400ms 안에 끝날 수 있으므로, 끝나지 않았을 때만 '내보내는 중'을 봅니다
        if not s["exportAnsweredAtCheck"]:
            assert s["shownAfterFirst"] is True, (order, "첫 Ctrl+S 뒤 내보내기의 답 전에는 '내보내는 중'이 보입니다")
        # [재수정 6차] 'held' 에서 첫 내보내기가 400ms 안에 끝나 '내보내는 중'이 보이지 않으면 걸음은 분석 답을 붙잡은 채 둘째 Ctrl+S 를
        # 누릅니다(secondPressedWhileHeld). 예전에는 그 누름을 받지 않아 한 번만 내보냈고(R4-04), 이제는 그때도 두 번 내보내야 합니다
        assert s["exports"] == 2, (order, "끝난 것을 보고 누른 둘째 Ctrl+S 도 내보냅니다", s["exports"], s["toasts"])
        assert not any(EXPORT_AGAIN in t for t in (s["toasts"] or [])), (order, s["toasts"])
        assert _errors(s["end"]["look"]) == [], (order, s["end"]["look"]["notices"])


def test_R4_04_두_차례의_끝에_보이는_것과_내보낸_횟수가_같음(run):
    a, b = step(run, "ctrl_s_twice_held"), step(run, "ctrl_s_twice_normal")
    assert (a["exports"], _seen(a["end"]["look"], {"A": a["id"]})) == (b["exports"], _seen(b["end"]["look"], {"A": b["id"]}))


# ---------------------------------------------------------------------------
# R4-06: 다른 창이 뺀 사진의 분석 요청 404 는 오류 글 없이 빠짐으로
# ---------------------------------------------------------------------------

def test_R4_06_빠진_사진의_분석_404_는_오류_글_없이_빠짐(run):
    for order in ("held", "list_first"):
        s = step(run, "other_removed_analyze_" + order)
        assert s["removed"] == 200 and s["post"]["status"] == 404 and s["post"]["code"] == "not_found_image", (order, s["post"])
        assert s["errorsSeen"] == [], (order, "404 를 받은 뒤 오류 글이 보이지 않습니다", s["errorsSeen"])
        gone = s["afterGone"]
        assert gone["currentId"] != s["ids"]["A"], (order, gone["currentId"])
        assert s["ids"]["A"] not in [f["id"] for f in gone["files"]], (order, gone["files"])
        assert _errors(s["end"]["look"]) == [], (order, s["end"]["look"]["notices"])


def test_R4_06_두_차례의_끝에_보이는_것이_같음(run):
    a, b = step(run, "other_removed_analyze_held"), step(run, "other_removed_analyze_list_first")
    seen = _seen(a["end"]["look"], a["ids"])
    assert seen["current"] == "B" and seen["files"] == ["B"], seen
    assert seen == _seen(b["end"]["look"], b["ids"])


# ---------------------------------------------------------------------------
# R4-02: 떠나기 전에 줄에 선 분석의 거절은 돌아온 뒤에 닿아도 글을 남기지 않음
# ---------------------------------------------------------------------------

def test_R4_02_떠나기_전에_줄에_선_값의_거절_글은_돌아온_뒤에도_남지_않음(run):
    """[재수정 7차, 2026-12-18] 값의 분석 요청은 줄에 서지 않고 누를 때 나갑니다(재수정 6차에는 0). 'held' 는 그 거절(400)을 화면 앞에서
    붙잡아 떠났다 돌아온 뒤에 줍니다(같은 뜻: 떠나기 전에 넣은 값의 거절이 돌아온 뒤에 닿음)."""
    held = step(run, "bad_line_away_held")
    assert held["analyzeAtType"] == 1, "빼기 답을 붙잡은 동안 넣은 값의 분석 요청이 누를 때 나가지 않았습니다(보려는 순서)"
    assert held["rejectHeldUntilBack"] is True, "거절 답은 돌아온 뒤에 줘야 합니다(보려는 순서)"
    assert _errors(held["afterLate"]) == [], ("돌아온 뒤 닿은 거절의 글이 떴습니다", held["afterLate"]["notices"])
    for order in ("held", "normal"):
        s = step(run, "bad_line_away_" + order)
        assert s["editStatus"] == 200 and s["post"] == 400, (order, s["editStatus"], s["post"])
        end = s["end"]["look"]
        assert _errors(end) == [], (order, "거절 글이 남지 않습니다", end["notices"])
        assert s["excluded"] == [2], (order, s["excluded"])
        assert end["minArea"] != "0.0.5", (order, "받지 않은 값은 칸에 남지 않습니다", end["minArea"])


def test_R4_02_두_차례의_끝에_보이는_것이_같음(run):
    a, b = step(run, "bad_line_away_held"), step(run, "bad_line_away_normal")
    seen = _seen(a["end"]["look"], a["ids"])
    assert seen["current"] == "A" and seen["files"] == ["A", "B"], seen
    assert (seen, a["excluded"]) == (_seen(b["end"]["look"], b["ids"]), b["excluded"])


def test_누른_뒤에_잠그는_칸이_없고_예약의_답은_10초_안이다(run):
    """재수정 6차 R5-01·R4-03(24.8 의 51. 재수정 5차의 '내보내기 잠금의 길이' 시험을 바꿈): 조용한 사진에서 누를 때와 분석을 기다리는
    예약을 누를 때 모두, 누른 100ms 뒤에 잠긴 칸이 누르기 전보다 늘지 않습니다(잠금이 없음). 예약 요청의 답까지 걸린 시간은 출력에 남깁니다."""
    s = step(run, "press_no_lock")
    print("내보내기 예약의 답: 조용한 사진 %d ms, 분석을 기다림 %d ms" % (s["quiet"]["answerMs"], s["analysis"]["answerMs"]))
    for name in ("quiet", "analysis"):
        m = s[name]
        assert set(m["lockedAfterPress"]) <= set(m["lockedBefore"]), (name, m)
        assert 0 <= m["answerMs"] < 10000, (name, m)
    assert "min-area-input" not in s["quiet"]["lockedAfterPress"], s["quiet"]   # 재수정 5차 잠금은 이 칸을 잠갔음
