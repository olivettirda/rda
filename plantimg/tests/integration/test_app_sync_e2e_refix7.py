"""순서와 무관한 설정 맞추기의 흐름 시험(아홉째 파일): 재수정 7차(2026-12-18)에서 재확인 6차가 찾은 순서 R6-01~R6-04 와 새 규칙.

test_app_sync_e2e.py 와 같은 도구(tools/phase4_sync_e2e.js)의 --group refix7 입니다. 하는 일과 원칙은 test_app_sync_e2e.py 와
같습니다(답을 지어내지 않고 진짜 답이 화면에 닿는 때만 바꿈, 보려는 순서가 만들어지지 않으면 세 번까지 다시 만들고 그래도 안 되면
실패). 걸음마다 두 갈래('held': 앞 요청의 답을 화면 앞에서 붙잡은 채 뒤의 것을 누름 / 'normal': 답을 받고 조용해진 뒤 누름)를 돌립니다.
누른 차례는 두 갈래가 같고 답이 화면에 닿는 때만 다르므로, 조용해진 뒤 보이는 것과 내보낸 것이 같아야 합니다(사용자 결정 2026-12-11.
3초 안에 사라지는 알림 글은 견주지 않음).

재수정 7차의 구조: 화면은 누른 명령을 누를 때 보내고(줄·cap 없음), 서버가 창마다 보낸 차례(cseq)로 처리합니다(docs/PHASE4_PLAN.md
24.8 의 60~67, 24.18). R6-01~R6-04 의 걸음은 고치기 전 판(8316269)에서 실패하는 것을 먼저 보았습니다(24.18).
busy_* 는 바뀐 동작(24.8 의 61: 분석이 도는 동안의 되돌리기·목록에서 빼기는 서버가 받지 않고 글이 뜸)의 두 갈래입니다.
이 파일만 몇 걸음 돌리려면 PLANTIMG_SYNC_E2E_ONLY 에 걸음 이름을 쉼표로 주십시오.
"""

import pytest

from tests.integration.test_app_sync_e2e import (FILE_LIMIT, NODE_DEADLINE, ONLY, STEP_LIMIT, assert_clean_watch,
                                                 assert_one_asker, run_tool, step)

GROUP = "refix7"
BUSY_TEXT = "분석이 끝나지 않아 받지 않았습니다"
ORDERS = ("held", "normal")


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
    """busy_* 의 409(분석이 도는 동안의 되돌리기·목록에서 빼기)는 보려는 끝이라 그 걸음에서만 받아 둡니다(w.watch.allow).
    export_cap_cut 은 cap 요청을 끊으려고 길을 막아 두지만 고친 판은 그 요청을 보내지 않으므로 끊긴 요청이 없어야 합니다."""
    for name, s in run["steps"].items():
        if s.get("watch"):
            assert_clean_watch(s)
            assert_one_asker(s)


def test_규칙_상태가_끝에_조용하다(run):
    for name, s in run["steps"].items():
        if not s.get("end"):
            continue
        look = s["end"]["look"]
        sync = look["sync"]
        assert sync is not None, name
        assert sync["running"] is False and sync["wait"] is None and sync["pendingJob"] is None, (name, sync)
        assert sync["overlay"] is None and sync["unsent"] == [] and sync["waiting"] is False, (name, sync)
        assert sync["caps"] == 0, (name, sync)
        assert look["exportAfter"] in (None, False), (name, look["exportAfter"])
        assert "export" not in look["busy"], (name, look["busy"])


def _errors(look):
    return [(n["source"], n["text"]) for n in look["notices"] if n["error"]]


def _seen(s):
    """끝에 보이는 것. 사진 번호는 걸음마다 새 사본이라 다르므로 그 걸음의 사진 이름(A·B·C)으로 바꿔 견줍니다."""
    look = s["end"]["look"]
    ids = s["ids"]
    keys = ("status", "rows", "tableCount", "tableDimmed", "primary", "kernel", "minArea", "dpi", "chip", "scaleError")
    out = {k: look[k] for k in keys}
    out["current"] = next((name for name, i in ids.items() if i == look["currentId"]), look["currentId"])
    out["files"] = sorted((name, f["shown"]) for name, i in ids.items() for f in look["files"] if f["id"] == i)
    out["errors"] = _errors(look)
    return out


def test_R6_01_답을_기다리는_동안_누른_목록에서_빼기가_내보내기보다_먼저_닿아_뺀_사진은_내보내지_않음(run):
    """B 에서 Delete(답을 붙잡음) → A 로 → 목록에서 B 를 뺌 → Ctrl+S. 빼기는 누를 때 나가 서버에 [내보내기] 예약보다 먼저 닿습니다.
    고치기 전(8316269): 'held' 에서 빼기가 B 의 줄에 서서(removeAtPress 0) 예약보다 늦게 닿아 B 도 내보냈습니다."""
    held = step(run, "remove_then_export_held")
    assert held["editHeldAtPress"] is True, "빼기 답을 붙잡은 채 눌러야 합니다(보려는 순서)"
    for order in ORDERS:
        s = step(run, "remove_then_export_" + order)
        assert s["editStatus"] == 200, (order, s["editStatus"])
        assert s["removeAtPress"] == 1 and s["removeSent"] == 1, (order, "목록에서 빼기는 누를 때 한 번 나갑니다", s["removeAtPress"])
        assert s["exports"] == 1 and s["export"]["status"] == "done", (order, s["exports"], s["export"])
        # 앞 걸음의 사진도 목록에 남아 함께 나가므로, 이 걸음의 두 사진만 봅니다
        assert s["names"]["A"] in s["export"]["names"], (order, s["export"]["names"])
        assert s["names"]["B"] not in s["export"]["names"], (order, "뺀 사진 B 를 내보냈습니다", s["export"]["names"])
        seen = _seen(s)
        assert [name for name, _ in seen["files"]] == ["A"] and seen["current"] == "A", (order, seen)
        assert seen["errors"] == [], (order, seen["errors"])


def test_R6_01_두_차례의_끝에_보이는_것과_내보낸_것이_같음(run):
    held, normal = (step(run, "remove_then_export_" + o) for o in ORDERS)
    assert _seen(held) == _seen(normal)
    mine = lambda s: sorted(key for key in ("A", "B") if s["names"][key] in s["export"]["names"])
    assert mine(held) == mine(normal) == ["A"]


def _folder_end(s):
    exp = s["export"]
    images = None
    if exp and exp["images"]:
        images = {key: round(exp["images"][s["names"][key]]["dpi"]) for key in ("A", "B") if s["names"][key] in exp["images"]}
    return {"seen": _seen(s), "server": s["server"], "exports": s["exports"], "exported": images}


def test_R6_02_CtrlS_바로_뒤의_같은_폴더에_적용이_다른_사진을_내보내기에서_빼지_않음(run):
    """A 를 300 dpi 로 바꿔 둠. B 에서 Delete 둘(첫 답을 붙잡음) → A 로 → Ctrl+S → A 의 [같은 폴더에 적용]. 누른 차례대로 서버에 닿아
    내보낸 것은 누른 때의 B(600 dpi, 물체 둘 빠짐)와 A(300 dpi)이고, 그 뒤 B 가 300 dpi 가 됩니다.
    고치기 전(8316269): 'held' 에서 [같은 폴더에 적용]이 B 의 cap 보다 먼저 서버에 닿아 B 가 내보내기에서 빠지고 글이 남았습니다."""
    held = step(run, "export_then_folder_held")
    assert held["editHeldAtPress"] is True, "첫 빼기 답을 붙잡은 채 다 눌러야 합니다(보려는 순서)"
    assert held["editsAtPress"] == 2, ("첫 답을 붙잡은 동안 누른 둘째 Delete 가 누를 때 나가지 않았습니다", held["editsAtPress"])
    for order in ORDERS:
        s = step(run, "export_then_folder_" + order)
        assert s["editStatus"] == 200 and s["editsSent"] == 2, (order, s["editStatus"], s["editsSent"])
        assert s["clicked"] is True and s["folderAtPress"] == 1 and s["folderSent"] == 1, (order, s["clicked"], s["folderAtPress"])
        end = _folder_end(s)
        assert end["exports"] == 1 and s["export"]["status"] == "done", (order, s["export"])
        assert end["exported"] == {"A": 300, "B": 600}, (order, "내보낸 것은 누른 때의 B(600 dpi)와 A(300 dpi)", s["export"])
        assert end["server"] == {"excludedB": [2, 3], "dpiA": 300, "dpiB": 300}, (order, end["server"])
        assert end["seen"]["errors"] == [], (order, end["seen"]["errors"])


def test_R6_02_두_차례의_끝에_보이는_것과_내보낸_것이_같음(run):
    assert _folder_end(step(run, "export_then_folder_held")) == _folder_end(step(run, "export_then_folder_normal"))


def test_R6_03_답을_기다리는_동안_누른_둘째_Delete_가_뒤에_누른_같은_폴더에_적용보다_먼저_닿음(run):
    """R6-02 에서 Ctrl+S 를 뺀 것. 둘째 Delete 가 누를 때 나가 [같은 폴더에 적용]보다 먼저 서버에 닿아 둘 다 받아들여집니다.
    고치기 전(8316269): 'held' 에서 둘째 Delete 가 B 의 줄에 서서 [같은 폴더에 적용] 뒤에 닿아 버려지거나 거절됐습니다."""
    held = step(run, "line_then_folder_held")
    assert held["editsAtPress"] == 2, ("둘째 Delete 가 누를 때 나가지 않았습니다", held["editsAtPress"])
    for order in ORDERS:
        s = step(run, "line_then_folder_" + order)
        assert s["editStatus"] == 200 and s["editsSent"] == 2, (order, s["editStatus"], s["editsSent"])
        assert s["clicked"] is True and s["folderAtPress"] == 1 and s["folderSent"] == 1, (order, s["clicked"], s["folderAtPress"])
        assert s["server"] == {"excludedB": [2, 3], "dpiA": 300, "dpiB": 300}, (order, s["server"])
        assert _seen(s)["errors"] == [], (order, _seen(s)["errors"])
    assert _folder_end(step(run, "line_then_folder_held")) == _folder_end(step(run, "line_then_folder_normal"))


def test_R6_04_예약에_cap_이_없어_끊겨도_내보내는_중이_남지_않음(run):
    """Delete(답을 붙잡음), Delete → Ctrl+S → 답을 줌. 화면이 보내는 cap 요청은 모두 끊어 둡니다. 고친 판은 cap 을 보내지 않고(0)
    서버가 예약이 닿은 때의 내용을 정해 내보내기가 끝납니다. 고치기 전(8316269): cap 과 한 번의 다시 보냄이 끊기면 예약이 끝나지 않음."""
    s = step(run, "export_cap_cut")
    assert s["editStatus"] == 200
    assert s["capRequests"] == 0, ("내보내기 예약의 cap 요청이 나갔습니다", s["capRequests"])
    assert s["exportEnded"] is True, ("'내보내는 중'이 남았습니다", s.get("busyAtEnd"))
    assert s["export"] == {"status": "done", "rows": s["rowsAll"] - 2}, (s["export"], s["rowsAll"])
    assert s["serverExcluded"] == [2, 3], s["serverExcluded"]
    assert _errors(s["end"]["look"]) == []


@pytest.mark.parametrize("what,source", [("undo", "edit"), ("remove", "remove")])
def test_분석이_도는_동안의_명령은_두_갈래_모두_서버가_받지_않고_글이_남음(run, what, source):
    """docs/PHASE4_PLAN.md 24.8 의 61(바뀐 동작). 분석 작업 K 가 서버에서 도는 동안 누른 되돌리기·목록에서 빼기는 누를 때 나가
    409 busy 를 받고 '분석이 끝나지 않아 받지 않았습니다…' 글이 남습니다. 화면이 K 를 알든('normal') 모르든('held') 같습니다.
    (재수정 3~6차에는 줄에 두었다가 K 가 끝난 뒤 보냈습니다.)"""
    held = step(run, "busy_%s_held" % what)
    assert held["analyzeHeldAtPress"] is True, "분석 답을 붙잡은 채 눌러야 합니다(보려는 순서)"
    for order in ORDERS:
        s = step(run, "busy_%s_%s" % (what, order))
        assert s["excluded0"] == [2], (order, s["excluded0"])
        assert s["cmd"] == {"status": 409, "code": "busy"}, (order, s["cmd"])
        assert s["cmdAtPress"] == 1 and s["cmdSent"] == 1, (order, "누를 때 한 번 나가고 다시 보내지 않습니다", s["cmdAtPress"], s["cmdSent"])
        assert s["kEnd"] == "done", (order, s["kEnd"])
        assert s["excluded"] == [2] and s["serverExcluded"] == [2], (order, "되돌리기가 적용됐습니다", s["excluded"], s["serverExcluded"])
        seen = _seen(s)
        assert ("A", "analyzed") in seen["files"] and seen["current"] == "A" and seen["kernel"] == "rect", (order, seen)
        mine = [text for src, text in seen["errors"] if src == source]
        assert len(mine) == 1 and BUSY_TEXT in mine[0], (order, seen["errors"])
    assert _seen(step(run, "busy_%s_held" % what)) == _seen(step(run, "busy_%s_normal" % what))
