"""순서와 무관한 설정 맞추기의 흐름 시험(둘째 파일): 계획 10장 (ㄴ) 의 아홉 걸음 밖의 순서.

    - 01b85bf(고치기 전 판)에서 찾은 나쁜 순서 다섯(p14 기능 검증 hunt3 의 D:error:tracked-then-put, D:error:rck:put,post:hold-none,
      F:two:answers-while-away:put,post, F:two:answers-while-away:post,put, F:two:followers-finish-while-away)
    - 코드로만 읽은 순서 둘(분석 요청 둘의 답이 뒤바뀜, 보낸 분석의 오류를 알기 전에 축척을 바꿈)
    - 규칙 쪽에서 메운 구멍 D1·D3·D4·D5 를 브라우저에서 만든 것
하는 일과 원칙은 test_app_sync_e2e.py 와 같습니다(같은 도구 tools/phase4_sync_e2e.js 의 --group orders). 걸음이 많아 파일 하나의
180초 한도 안에 들지 않아 둘로 나눴습니다. 이 파일만 돌리려면 PLANTIMG_SYNC_E2E_ONLY 에 걸음 이름을 쉼표로 주십시오.
"""

import pytest

from tests.integration.test_app_sync_e2e import (FILE_LIMIT, NODE_DEADLINE, ONLY, STEP_LIMIT, assert_clean_watch,
                                                 assert_one_asker, assert_quiet_end, requests_of, run_tool, shown_errors,
                                                 step, visible_error)

GROUP = "orders"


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
    """getState().sync: 끝에 도는 중·기다리는 숫자·보내지 않은 변경이 없습니다."""
    for name, s in run["steps"].items():
        if not s.get("end"):
            continue
        sync = s["end"]["look"]["sync"]
        assert sync is not None, name
        assert sync["running"] is False and sync["wait"] is None and sync["pendingJob"] is None, (name, sync)
        assert sync["overlay"] is None and sync["unsent"] == [] and sync["waiting"] is False, (name, sync)
        assert sync["scaleChanging"] is False, (name, sync)


# ---------------------------------------------------------------------------
# 01b85bf 에서 찾은 나쁜 순서 다섯
# ---------------------------------------------------------------------------

def _error_then_scale_end(s):
    """보낸 모양 단추의 작업이 오류로 끝난 뒤 축척: 오류 글이 한 번 뜨고 끝까지 남으며(사용자가 다시 분석하기 전), 모양은 서버·
    화면 모두 [원형]으로 같고(말없이 잃지 않음: 서버에 없는 값을 화면이 보이지 않음), 축척은 300 dpi 로 조용히 끝납니다."""
    assert s["kEnd"] == "error" and s["put"]["status"] == 200 and s["sEnd"] == "done"
    assert len(shown_errors(s)) == 1, shown_errors(s)
    assert len(visible_error(s["end"]["look"])) == 1, s["end"]["look"]["notices"]
    assert_quiet_end(s, kernel="disk", dpi=300)
    assert_one_asker(s)


def test_O1_묻던_작업이_오류로_끝난_뒤_축척(run):
    """hunt3 D:error:tracked-then-put(01b85bf: 보낸 변경이 서버에도 없는데 오류 글도 보낼 설정도 없음)."""
    s = step(run, "error_tracked_then_scale")
    assert s["heldAtRelease"] >= 1
    _error_then_scale_end(s)


def test_O2_오류로_끝난_분석의_답보다_축척_답이_먼저(run):
    """hunt3 D:error:rck:put,post:hold-none(01b85bf: 오류 글이 볼 틈 없이 지워짐). 재수정 3~6차(사진마다 한 줄)에는 분석 답을 기다리는
    동안 친 축척이 줄에 서서 '축척 답이 먼저'가 생기지 않아 '붙잡은 동안 나가지 않음'을 보았습니다. [재수정 7차, 2026-12-18] 줄을 없애
    축척은 누를 때 나가므로(PHASE4_PLAN 24.8 의 60) 처음 차례(축척 답을 분석 답보다 먼저 화면에 줌)를 다시 만들어 봅니다. 끝은 O1 과 같습니다."""
    s = step(run, "error_then_scale_answer_first")
    assert s["scaleSentWhileHeld"] == 1, "분석 답을 붙잡은 동안 친 축척이 누를 때 나가지 않았습니다"
    assert s["putDeliveredAt"] < s["postDeliveredAt"], (s["putDeliveredAt"], s["postDeliveredAt"])
    _error_then_scale_end(s)


def _away_end(s):
    a = s["ids"]["A"]
    away = {f["id"]: f for f in s["away"]["files"]}
    assert away[a]["shown"] != "stale", away[a]
    assert_quiet_end(s, kernel="rect", dpi=300)
    assert {f["id"]: f["shown"] for f in s["end"]["look"]["files"]}[a] == "analyzed"
    assert s["end"]["others"][a]["resolved"]["thin_kernel"] == "rect"
    assert shown_errors(s) == []
    assert_one_asker(s)


def _sent_at_press(s, first):
    """[재수정 7차, 2026-12-18] 분석 답을 붙잡은 동안 친 축척은 누를 때 나가 답까지 받고(재수정 3~6차에는 줄에 서서 나가지 않았음:
    scaleSentWhileHeld == 0 을 보았음), 두 답은 B 를 보는 동안 정한 차례(first 먼저)로 화면에 닿습니다."""
    assert s["scaleSentWhileHeld"] == 1, "분석 답을 붙잡은 동안 친 축척이 누를 때 나가지 않았습니다"
    assert s["deliveredFirst"] == first, s["deliveredFirst"]


def test_O3_떠나_있는_동안_답_축척_먼저(run):
    """hunt3 F:two:answers-while-away:put,post(01b85bf: 돌아오면 기다리는 표시가 남음). 두 답을 모두 B 를 보는 동안, 축척 답 먼저 줍니다."""
    s = step(run, "two_answers_while_away_put_post")
    assert s["order"]["post"] == 202 and s["order"]["put"] == 200 and s["lastEnd"] == "done"
    _sent_at_press(s, "put")
    _away_end(s)


def test_O4_떠나_있는_동안_답_분석_먼저(run):
    """hunt3 F:two:answers-while-away:post,put. 두 답을 모두 B 를 보는 동안, 분석 답 먼저 줍니다."""
    s = step(run, "two_answers_while_away_post_put")
    assert s["order"]["post"] == 202 and s["order"]["put"] == 200 and s["lastEnd"] == "done"
    _sent_at_press(s, "post")
    _away_end(s)


def test_O3_O4_떠나_있는_동안_답의_차례가_달라도_끝이_같음(run):
    keys = ("status", "method", "kernel", "thin", "tableDimmed", "primary", "fileShown", "dpi")
    ends = [{k: step(run, n)["end"]["look"][k] for k in keys}
            for n in ("two_answers_while_away_put_post", "two_answers_while_away_post_put")]
    assert ends[0] == ends[1], ends


def test_O5_따르던_작업이_떠나_있는_동안_끝남(run):
    """hunt3 F:two:followers-finish-while-away. 일꾼을 붙잡아 분석 답 뒤의 사진 정보에 S 가 기다리는 작업으로 온 판만 봅니다
    (보려는 끼어듦. 재수정 1차 review-01: 그 전에는 끼어듦 없이도 '만들었음'으로 통과한 판이 있었습니다)."""
    s = step(run, "two_followers_finish_while_away")
    # [재수정 7차, 2026-12-18] 축척은 누를 때 나가므로(재수정 3~6차에는 K 의 끝을 기다렸음) 처음 차례 그대로입니다: 분석 답 뒤의
    # 사진 정보에 S 가 기다리는 작업으로 있고, 따르던 작업 S 가 떠나 있는 동안 끝납니다
    assert s["seenAfterPost"]["pending"] == s["order"]["S"], s["seenAfterPost"]
    assert s["scaleSentWhileHeld"] == 1, "분석 답을 붙잡은 동안 친 축척이 누를 때 나가지 않았습니다"
    assert s["held"] >= 1, s["held"]
    assert s["sEnd"] == "done" and s["blockerEnd"] == "done", (s["sEnd"], s["blockerEnd"])
    _away_end(s)


# ---------------------------------------------------------------------------
# 코드로만 읽은 순서 둘
# ---------------------------------------------------------------------------

def test_C1_분석_요청_둘의_답이_뒤바뀜(run):
    """요청 2(모양+세기 3)의 답이 요청 1(모양)의 답보다 먼저 와도 끝은 서버·화면 모두 [정사각형]·세기 3 이고 조용합니다."""
    s = step(run, "analysis_answers_swapped")
    assert s["order"]["first"] == 202 and s["order"]["second"] == 202
    assert s["order"]["bodies"][1]["settings"] == {"thin_kernel": "rect", "thin_iterations": 3}
    assert s["ends"]["A2"] == "done"
    assert_quiet_end(s, kernel="rect", thin=3)
    assert shown_errors(s) == []
    assert_one_asker(s)


def test_C2_보낸_분석의_오류를_알기_전에_축척을_바꿈(run):
    s = step(run, "scale_before_known_error")
    assert s["heldAtRelease"] >= 1
    _error_then_scale_end(s)


# ---------------------------------------------------------------------------
# D1·D3·D4·D5
# ---------------------------------------------------------------------------

def test_D1_빼기_전에_보낸_분석의_오류는_다시_연_뒤_한_번(run):
    """빼기 전에 보낸 분석(K)이 오류로 끝나고 A 를 다시 연 사이 B 를 고르면, K 의 오류 글은 B 를 보는 동안 한 번 뜨고 A 를 다시
    골라도 더 뜨지 않습니다(사진을 고를 때 지우는 것은 지금과 같음). A 는 서버·화면 모두 [원형]으로 조용합니다."""
    s = step(run, "remove_reopen_error_switch")
    assert s["kEnd"] == "error" and s["remove"] == 200 and s["reopenedSameId"] is True
    errors = shown_errors(s)
    assert len(errors) == 1, errors
    assert errors[0]["image"] == s["ids"]["B"], errors
    assert_quiet_end(s, kernel="disk")
    assert s["end"]["look"]["currentId"] == s["ids"]["A"]
    assert_one_asker(s)


def _bad_value_end(s):
    assert s["first"]["status"] == 400, s["first"]
    assert s["second"]["status"] == 202 and (s["second"]["body"] or {}).get("settings") == {"min_area_mm2": 0.05}, s["second"]
    assert s["secondEnd"] == "done"
    assert_quiet_end(s)
    assert s["end"]["look"]["minArea"] == "0.05"
    assert abs(s["end"]["info"]["resolved"]["min_area_mm2"] - 0.05) < 1e-12
    return s["end"]["look"]


def test_D3_거절_답이_타이머_앞이든_뒤든_끝이_같음(run):
    """서버가 받지 않는 값('0.0.5')의 400 이 0.5초 타이머(0.05 를 실은 더 새 요청)보다 먼저 오든 뒤에 오든 끝에 보이는 것이
    같습니다. 둘 다 더 새 요청이 받아들여지므로 거절 글은 뜨지 않습니다(D3: 미뤄 둔 거절을 말없이 버림)."""
    before = step(run, "bad_value_reject_before_timer")
    after = step(run, "bad_value_reject_after_timer")
    keys = ("status", "method", "manualValue", "kernel", "thin", "minArea", "tableDimmed", "primary", "fileShown", "dpi")
    looks = [_bad_value_end(s) for s in (before, after)]
    assert [{k: lk[k] for k in keys} for lk in looks][0] == [{k: lk[k] for k in keys} for lk in looks][1]
    assert [n["text"] for n in looks[0]["notices"]] == [n["text"] for n in looks[1]["notices"]]
    for s in (before, after):
        assert shown_errors(s) == [], shown_errors(s)


def test_D4_숫자를_친_뒤_빼기가_거절되면_그_숫자를_보냄(run):
    """세기 3 을 치고 0.5초 안에 뺐는데 서버가 409 busy 로 거절하면, 그 뒤 세기 3 을 실은 분석 요청이 나가고 끝은 서버·화면 모두
    세기 3 입니다. 빼기 거절 글은 한 번 뜹니다. 재수정 3차: 409 busy 는 이 화면이 모르는 다른 창의 작업(축척 300 dpi)으로 만듭니다
    (내 분석이 도는 동안의 빼기는 그 끝을 기다림). 숫자는 빼기의 답 전에는 나가지 않습니다."""
    s = step(run, "number_then_remove_busy")
    assert (s["remove"]["status"], s["remove"]["code"]) == (409, "busy")
    assert s["other"]["status"] == 200 and s["other"]["job"], s["other"]
    assert s["numberSentBeforeRemove"] is False
    resent = [r for r in requests_of(s, "analyze") if (r.get("body") or {}).get("settings", {}).get("thin_iterations") == 3]
    assert len(resent) == 1 and resent[0]["t"] > s["remove"]["t"] - 200, (resent, s["remove"])
    assert "noResend" not in s
    assert_quiet_end(s, kernel="disk", thin=3)
    assert len(shown_errors(s, "remove")) == 1
    assert shown_errors(s) == []
    assert_one_asker(s)


def test_D5_빼기_전에_떠난_분석_요청은_다시_연_사진에_409(run):
    """빼기 전에 떠난 분석 요청이 다시 연 사진(새 열기 번호)에 닿으면 409 stale_request 이고, 모양은 바뀌지 않으며 글도 없습니다."""
    s = step(run, "post_before_remove_reaches_reopened")
    assert s["remove"] == 200 and s["reopenedSameId"] is True
    assert (s["post"]["status"], s["post"]["code"]) == (409, "stale_request"), s["post"]
    assert_quiet_end(s, kernel="disk")
    assert s["end"]["others"][s["ids"]["A"]]["resolved"]["thin_kernel"] == "disk"
    assert shown_errors(s) == [] and shown_errors(s, "analyze-request") == []
    assert_one_asker(s)
