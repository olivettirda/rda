"""배선 시험: app.js 의 해석기를 떼어 모형 서버와 함께 돌립니다(순서와 무관한 설정 맞추기, PLAN 10장 (ㄷ)·9장 단계 5).

app.js 는 규칙(sync.js)이 낸 명령을 실행만 합니다. 이 파일은 app.js 에서 해석기 함수(runSync·syncExec·syncNote·adoptInfo·
pendingScaleOf·rereadActions·clearErrorOf·selectImage·onListAnswer·listTicket·fetchInfo·loadImage 등)를 글 그대로 떼어, 화면
함수(그리기·toast·announce·loadResult 등)는 불린 차례와 인자만 적는 가짜로 두고, 요청은 모형 서버
(tools/sync_model/server_rules.js)로 보내 걸음대로 돌립니다(tools/sync_model/wiring.js).

- 경우: 설계 기록의 21경우(F1·F1b·F4·F4b·F5·F5d·F5s·F6 둘·F8·F9가·나·다·F11, 옛 배선 흉내·규칙 변종 포함)와 D4·D5·D6 의
  배선 쪽(바꾸지 않은 규칙과 그 구멍을 되돌린 변종), F9라(축척 작업이 도는 동안의 내보내기 막힘 글), F12(이어 내보내기를 그만두면
  '끝나면 내보냅니다' 알림을 거둠. 재수정 1차 func-8). 옛 배선 흉내(two-gates·dedupe·unsentOnly)와 알림 흉내(dropNoHide)는 app.js 의
  글을 바꿔 만들고(찾는 글이 꼭 한 번),
  규칙 변종(noReload·reloadAny·noRejectErr·exportAll·D4-noRewait·D5-noOpened·D6-anyAsk)은 sync.js 의 글을 바꾼 사본입니다.
  흉내·변종은 같은 걸음에서 다른 끝을 내야 맞음입니다(고침이 실제로 그 순서를 막는다는 증거).
- 정적 단언: adoptInfo 를 부르는 곳은 view 실행기(showView) 하나, state.info 에 값을 넣는 곳은 adoptInfo 하나이고 그 밖은 비우기
  (state.info = null)만 loadImage·removeImage 에, state.pendingScale·state.requestWarnings 가 없음, 옛 판정 함수가 없음.

node 가 없으면 건너뜁니다. 환경 변수 PLANTIMG_REQUIRE_BROWSER=1 을 주면 건너뛰지 않고 실패합니다. 배선 시험의 시간 한도는 30초입니다.
"""

import json
import os
import re
import shutil
import subprocess
import time

import pytest

from tests.unit.test_app_static_ui import js_tokens

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP_JS = os.path.join(ROOT, "plantimg", "app", "static", "app.js")
WIRING_JS = os.path.join(ROOT, "tools", "sync_model", "wiring.js")
NODE = shutil.which("node")
REQUIRE_BROWSER = "PLANTIMG_REQUIRE_BROWSER"
TIME_LIMIT = 30

# 배선 시험이 app.js 에서 글 그대로 떼어 쓰는 함수(PLAN 10장 (ㄷ)에 적힌 것. wiring.js 는 이 밖에도 실행기 등을 뗌)
WIRING_FUNCTIONS = ("runSync", "syncExec", "syncNote", "syncTimer", "adoptInfo", "pendingScaleOf", "rereadActions",
                    "clearErrorOf", "selectImage", "onListAnswer", "listTicket", "fetchInfo", "loadImage", "makeClientName")

# 경우 이름. 흉내·변종이 붙은 것은 이름 뒤 괄호에 적힘
CASES = [
    "F1 늦은 같은 판의 장(v2)", "F1 늦은 같은 판의 장(two-gates)",
    "F1b 사진 정보 두 장의 앞뒤 바뀜(v2)", "F1b 사진 정보 두 장의 앞뒤 바뀜(two-gates)",
    "F4 5초 물음(v2)", "F4 5초 물음(dedupe)", "F4b 빼기 전에 물은 목록 답",
    "F5 다시 읽기·깨진 타일",
    "F5d 읽히지 않은 사진을 스스로 다시 읽음", "F5d 읽히지 않은 사진을 스스로 다시 읽음(변종 noReload)",
    "F5s 옛 답의 loaded", "F5s 옛 답의 loaded(변종 reloadAny)",
    "F6 끝남 알림(작업 보기 먼저)", "F6 끝남 알림(사진 정보 먼저)",
    "F8 오류 글의 [다시 읽기]",
    "F9가 거절 오류 글", "F9가 거절 오류 글(변종 noRejectErr)", "F9나 분석 시작이 내보내기 막힘 글을 지움", "F9다 오류 글의 사진 범위",
    "F9라 축척 작업이 도는 동안에도 내보내기 막힘 글이 남음", "F9라 축척 작업이 도는 동안에도 내보내기 막힘 글이 남음(unsentOnly)",
    "F11 고른 사진만 내보내기", "F11 고른 사진만 내보내기(변종 exportAll)",
    "D4 빼기가 거절되면 숫자를 다시 기다려 보냄", "D4 빼기가 거절되면 숫자를 다시 기다려 보냄(변종 D4-noRewait)",
    "D5 빼기 전에 떠난 분석 요청", "D5 빼기 전에 떠난 분석 요청(변종 D5-noOpened)",
    "D6 같은 rev 의 먼저 물은 답", "D6 같은 rev 의 먼저 물은 답(변종 D6-anyAsk)",
    # 재수정 1차 func-8(A07): 이어 내보내기를 그만두면 '끝나면 내보냅니다' 알림을 거둠. 흉내 dropNoHide 는 거두지 않음
    "F12 이어 내보내기를 그만두면 알림을 거둠", "F12 이어 내보내기를 그만두면 알림을 거둠(dropNoHide)",
    # 재수정 2차(2026-12-12): 독립 검증(recheck1)이 찾은 순서의 화면 쪽. 괄호 안은 고친 줄을 되돌린 흉내(같은 걸음에서 다른 끝)
    "R1-01 빼는 중인 보던 사진의 404 가 빼기의 답보다 먼저 닿음", "R1-01 빼는 중인 보던 사진의 404 가 빼기의 답보다 먼저 닿음(goneFirstClears)",
    "R1-06 첫 빼기의 답 전에 누른 둘째 빼기", "R1-06 첫 빼기의 답 전에 누른 둘째 빼기(editDrop)",
    "R1-03 늦은 300 그리기 뒤의 dpi 칸", "R1-03 늦은 300 그리기 뒤의 dpi 칸(dpiSyncAny)",
    # 재수정 3차(2026-12-12): R1-04 의 경우는 사진마다 한 줄 규칙으로 판 충돌이 생기지 않으므로 '줄에 선 축척의 답'으로 바꿈(흉내
    # queuedScaleDrop). R2-01~R2-07 의 화면 쪽(괄호 안은 고친 줄을 되돌린 흉내·규칙 변종)
    "R2-01 줄에 선 축척의 답", "R2-01 줄에 선 축척의 답(queuedScaleDrop)",
    "R2-01 편집의 답 전에 친 dpi", "R2-01 되돌리기의 답 전에 친 dpi",
    # [재수정 6차] R2-02 는 '내보내기를 누른 뒤의 빼기'(잠금 없이 줄에 섬). 흉내 noExported 는 규칙이 exported 를 셈에만 써 지움
    "R2-02 내보내기를 누른 뒤의 빼기", "R2-02 내보내기를 누른 뒤의 빼기(분석 답 먼저)",
    "R2-03 늦은 편집의 답 뒤의 Ctrl+Z", "R2-03 늦은 편집의 답 뒤의 Ctrl+Z(noClone+infoWrite)",
    "R2-04 다른 사진의 축척이 도는 동안 되돌릴 것 없는 사진의 Ctrl+Z",
    "R2-04 다른 사진의 축척이 도는 동안 되돌릴 것 없는 사진의 Ctrl+Z(변종 noNothingCheck)",
    # [재수정 6차] R2-05 는 기다릴 것이 없어 알림이 없음(변종 toastRunning 은 다른 끝을 내지 않아 지움)
    "R2-05 편집의 답만 기다릴 때의 이어 내보내기 알림",
    "R2-07 되돌리기로 분석이 바뀌면 고른 물체를 비움", "R2-07 되돌리기로 분석이 바뀌면 고른 물체를 비움(keepSelection)",
    # 재수정 4차(2026-12-12): R3-05(내보내기를 누른 뒤의 목록 빼기를 세 때에, 흉내 removeLocked 는 예전 removeImage 의 잠금)와
    # R3-07(결과 물음의 404, 흉내 resultErr 는 예전 loadResult 의 catch)
    "R3-05 내보내기를 누른 뒤의 목록 빼기(요청이 가는 동안)", "R3-05 내보내기를 누른 뒤의 목록 빼기(요청의 답 뒤 작업 중)",
    "R3-05 내보내기를 누른 뒤의 목록 빼기(끝난 뒤)",
    "R3-07 결과 물음의 404", "R3-07 결과 물음의 404(그사이 다른 사진으로 옮김)", "R3-07 결과 물음의 404(resultErr)",
    # 재수정 5차(2026-12-12): R4-06(편집의 404 는 오류 글 없이 빠짐). R4-04 는 재수정 6차에 '두 번 누르면 두 번'으로 바꿈
    "R4-04 내보내는 중의 둘째 Ctrl+S",
    "R4-06 다른 창이 뺀 사진의 물체 빼기(404)", "R4-06 다른 창이 뺀 사진의 물체 빼기(404)(edit404Err)",
    # 재수정 6차(2026-12-12): R4-04(흉내 exportOnce: 내보내는 중의 둘째 누름을 받지 않음), R5-01 의 화면 쪽(흉내 olderErr: 앞 누름의 늦은
    # 오류를 띄움, lastAny: 마지막 내보내기를 닿은 차례대로), R5-03 의 화면 쪽([같은 폴더에 적용]이 줄 명령)
    "R4-04 내보내는 중의 둘째 Ctrl+S(exportOnce)",
    "R5-01 앞 내보내기의 오류가 둘째 누름 앞에 닿음", "R5-01 앞 내보내기의 오류가 둘째 누름 뒤에 닿음",
    "R5-01 앞 내보내기의 오류가 둘째 누름 뒤에 닿음(olderErr)",
    "R5-01 두 내보내기의 끝이 거꾸로 닿음", "R5-01 두 내보내기의 끝이 거꾸로 닿음(lastAny)",
    "R5-03 같은 폴더에 적용(편집 답 먼저)", "R5-03 같은 폴더에 적용(편집 답 나중)",
    # 재수정 7차(2026-12-18): 오류 글 자리의 주인(가장 나중에 보낸 요청이 정함. 흉내 editLateClear: 늦게 닿은 앞 요청의 답 200 이 지움)
    "R7 오류 글 자리: 빼기의 답이 되돌리기의 거절보다 먼저", "R7 오류 글 자리: 빼기의 답이 되돌리기의 거절보다 나중",
    "R7 오류 글 자리: 빼기의 답이 되돌리기의 거절보다 나중(editLateClear)",
    # 축척 자리(흉내 scaleLateShow: 다음 축척을 누른 뒤에 닿은 앞 축척의 거절 글이 남음)
    "R7 오류 글 자리: 축척의 거절이 다음 축척 누름보다 먼저", "R7 오류 글 자리: 축척의 거절이 다음 축척 누름보다 나중",
    "R7 오류 글 자리: 축척의 거절이 다음 축척 누름보다 나중(scaleLateShow)",
    # 목록에서 빼기 자리(흉내 removeLateShow: 다른 사진의 빼기를 누른 뒤에 닿은 앞 빼기의 거절 글이 남음)
    "R7 오류 글 자리: 빼기의 거절이 다음 빼기 누름보다 먼저", "R7 오류 글 자리: 빼기의 거절이 다음 빼기 누름보다 나중",
    "R7 오류 글 자리: 빼기의 거절이 다음 빼기 누름보다 나중(removeLateShow)",
]

# 순서와 무관한 구조(PHASE4_PLAN 24장)로 없앤 판정 장치(01b85bf 의 app.js 에 있던 함수와 보기용 사본). 다시 생기면 판정이 둘이 됩니다
OLD_JUDGES = ("trackAnalysis", "settleSuperseded", "nothingToFollow", "analysisBody", "touchOverlay", "overlayGenOf",
              "sentGenOf", "overlayChanged", "adoptManualDraft", "resync")
OLD_STATE = ("state.pendingScale", "state.requestWarnings", "state.overlay", "state.overlayGen", "state.sentGen",
             "state.analysisJobs", "state.exportAfter")


def _need_node():
    if NODE is None:
        if os.environ.get(REQUIRE_BROWSER) == "1":
            pytest.fail("node 가 없어 배선 시험을 돌릴 수 없습니다. %s=1 이므로 건너뛰지 않습니다." % REQUIRE_BROWSER)
        pytest.skip("node 가 없습니다.")


@pytest.fixture(scope="module")
def js_text():
    with open(APP_JS, encoding="utf-8") as f:
        return f.read()


def _functions(js_text):
    """app.js 의 두 칸 들여 쓴 함수마다 (이름, 시작, 끝). 끝은 두 칸 들여 쓴 닫는 괄호 뒤."""
    out = []
    for m in re.finditer(r"\n  (?:async )?function (\w+)\(", js_text):
        start = m.start() + 1
        out.append((m.group(1), start, js_text.index("\n  }\n", start) + len("\n  }\n")))
    return out


def _code_hits(js_text, pattern):
    """주석과 문자열을 뺀 코드에서 pattern 이 나오는 곳마다 그곳을 품은 함수 이름(두 칸 들여 쓴 함수 밖이면 None)."""
    hits = []
    for name, start, end in _functions(js_text):
        hits.extend([name] * len(re.findall(pattern, js_tokens(js_text[start:end])[2])))
    total = len(re.findall(pattern, js_tokens(js_text)[2]))
    return hits + [None] * (total - len(hits))


def test_해석기_함수가_app_js_에_있다(js_text):
    for name in WIRING_FUNCTIONS:
        assert re.search(r"\n  (?:async )?function %s\(" % name, js_text), name
    assert "PlantimgSync.create(" in js_text


def test_배선_시험_일흔여섯_경우가_app_js_에서_뗀_함수로_모두_맞다():
    """설계 기록의 21경우와 D4·D5·D6(바꾸지 않은 규칙 + 변종), F9라(흐름 scale_pick_other_window 가 찾은 것: [수동 값]만 골라
    막힌 내보내기의 글이 축척 작업이 도는 동안 지워지면 안 됨. 흉내 unsentOnly 포함), F12(재수정 1차 func-8: 이어 내보내기를 그만두면
    '끝나면 이어서 내보냅니다' 알림을 거둠. 흉내 dropNoHide 포함), 재수정 2차의 R1-01·R1-06·R1-03·R1-04(각각 고친 줄을 되돌린
    흉내 goneFirstClears·editDrop·dpiSyncAny 포함), 재수정 3차의 R2-01~R2-05·R2-07(흉내 queuedScaleDrop·noExported·infoWrite·
    keepSelection, 규칙 변종 noClone·noNothingCheck·toastRunning 포함. R1-04 의 판 충돌 경우는 줄 규칙으로 생기지 않아 R2-01 의
    '줄에 선 축척의 답'으로 바꿈), 재수정 4차의 R3-05·R3-07(흉내 removeLocked·resultErr 포함. 경우 52 → 60), 재수정 5차의
    R4-04·R4-06(흉내 fenceHidden·edit404Err 포함. 경우 60 → 64. R2-02·R3-05 의 기대는 울타리 동안의 빼기를 받지 않는 것으로 바꿈),
    재수정 6차의 R4-04·R5-01·R5-03(내보내기 잠금을 없애고 서버가 누른 때의 내용을 정함. 흉내 exportOnce·olderErr·lastAny 포함. 지운 것:
    흉내 noExported·removeLocked(둘)·fenceHidden, 변종 toastRunning — 잠금이 없거나 다른 끝을 내지 않음. 경우 64 → 67. R2-02·R3-05·R2-05·
    F12 의 기대는 잠금 없이 받는 것으로 바꿈), 재수정 7차의 오류 글 자리(누를 때 보내 함께 가는 편집 요청의 답이 닿은 차례와 무관하게
    가장 나중에 보낸 요청이 편집·축척·목록 빼기 오류 글을 정함. 흉내 editLateClear·scaleLateShow·removeLateShow 포함. 경우 67 → 76)가 app.js 에서 글 그대로 뗀 해석기로 모두 맞고,
    흉내·변종은 같은 걸음에서 어긋납니다. 경우마다 0.5초 타이머와 규칙의 기다림이 늘 같고, console.error 와 처리되지 않은 거절이 없어야 맞음입니다."""
    _need_node()
    began = time.monotonic()
    done = subprocess.run([NODE, WIRING_JS, "--json"], capture_output=True, text=True, encoding="utf-8", timeout=TIME_LIMIT,
                          cwd=ROOT)
    took = time.monotonic() - began
    lines = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    summary = [x["summary"] for x in lines if "summary" in x]
    rows = [x for x in lines if "case" in x]
    assert summary, done.stdout[-2000:] + done.stderr[-2000:]
    bad = [x for x in rows if not x["ok"]]
    assert not bad, json.dumps(bad, ensure_ascii=False, indent=1)[:4000]
    assert [x["case"] for x in rows] == CASES
    assert summary[0]["total"] == len(CASES) == 76 and summary[0]["ok"] == 76
    assert done.returncode == 0, done.stderr[-2000:]
    assert took < TIME_LIMIT


def test_흉내와_변종을_만드는_글이_꼭_한_번씩_있다():
    """옛 배선 흉내(two-gates·dedupe·unsentOnly)·알림 흉내(dropNoHide)와 이 도구가 만드는 규칙 변종의 찾는 글이 app.js·sync.js 에 꼭 한 번 있어야 합니다(글이 바뀌어
    흉내가 조용히 빠지지 않게). 배선 시험이 그 글로 흉내를 만들어 돌리므로 위 시험도 걸리지만, 까닭을 따로 알리려고 둡니다.
    mutants.js 의 변종(noReload·D4·D5·D6)은 test_app_sync_orders.py 가 같은 것을 봅니다."""
    _need_node()
    script = ("const W = require(%s); const fs = require('fs'); const path = require('path');\n"
              "const app = fs.readFileSync(%s, 'utf8');\n"
              "const sync = fs.readFileSync(path.join(path.dirname(%s), 'sync.js'), 'utf8');\n"
              "const count = (t, f) => t.split(f).length - 1;\n"
              "const out = {};\n"
              "for (const k of Object.keys(W.APP_VARIANTS)) { out['app:' + k] = W.APP_VARIANTS[k].map((e) => count(app, e.find)); }\n"
              "for (const k of Object.keys(W.LOCAL_SYNC)) { out['sync:' + k] = W.LOCAL_SYNC[k].map((e) => count(sync, e.find)); }\n"
              "for (const k of Object.keys(W.RESULT_VARIANTS)) { out['result:' + k] = W.RESULT_VARIANTS[k].map((e) => count(app, e.find)); }\n"
              "console.log(JSON.stringify(out));\n") % (json.dumps(WIRING_JS), json.dumps(APP_JS), json.dumps(APP_JS))
    done = subprocess.run([NODE, "-e", script], capture_output=True, text=True, encoding="utf-8", timeout=TIME_LIMIT, cwd=ROOT)
    assert done.returncode == 0, done.stderr
    got = json.loads(done.stdout)
    assert got == {"app:two-gates": [1], "app:dedupe": [1], "app:unsentOnly": [1], "app:dropNoHide": [1], "sync:reloadAny": [1], "sync:exportAll": [1],
                   "sync:noRejectErr": [1], "app:goneFirstClears": [1], "app:editDrop": [1], "app:dpiSyncAny": [1],
                   "app:scaleFirstAnswer": [1], "app:queuedScaleDrop": [1], "app:infoWrite": [1],
                   "app:keepSelection": [1], "sync:noClone": [1], "sync:noNothingCheck": [1],
                   "result:resultErr": [1], "app:edit404Err": [1],
                   "app:exportOnce": [1], "app:olderErr": [1], "app:lastAny": [1], "app:editLateClear": [1],
                   "app:scaleLateShow": [1], "app:removeLateShow": [1]}


def test_보이는_사진_정보는_view_실행기만_바꾼다(js_text):
    """F1 의 문 하나: adoptInfo 를 부르는 곳은 view 실행기(showView) 하나, state.info 에 값을 넣는 곳은 adoptInfo 하나이고 그 밖은
    비우기(state.info = null)만 읽기 시작(loadImage)과 지금 보던 사진을 뺄 때(removeImage), 보던 사진이 목록에서 빠졌다는 규칙의
    글(syncNote 의 'gone' 갈래. 재수정 1차 func-4). 재수정 2차(R1-01)부터 'gone' 갈래의 비우기는 goneCurrent 로 옮겼고, 그 함수를
    부르는 곳은 'gone' 갈래와 removeImage(빼는 중에 먼저 닿은 '빠짐'을 빼기가 거절된 뒤에 마저 함) 둘뿐입니다."""
    assert sorted(_code_hits(js_text, r"\badoptInfo\(")) == ["adoptInfo", "showView"]     # 정의 하나와 부르는 곳 하나
    # 재수정 3차 (ㄹ): 빼기도 규칙의 줄 명령이라 보내기와 뒷일은 실행기 sendRemove 가 함(removeImage 는 규칙에 넣기만)
    assert sorted(_code_hits(js_text, r"\bstate\.info\s*=(?!=)")) == ["adoptInfo", "goneCurrent", "loadImage", "sendRemove"]
    assert sorted(_code_hits(js_text, r"\bstate\.info\s*=\s*null\b")) == ["goneCurrent", "loadImage", "sendRemove"]
    assert sorted(_code_hits(js_text, r"\bgoneCurrent\(")) == ["goneCurrent", "sendRemove", "syncNote"]   # 정의 하나와 부르는 곳 둘
    note = [js_text[s:e] for n, s, e in _functions(js_text) if n == "syncNote"][0]
    gone = note.index("cmd.what === 'gone'")
    assert note.count("goneCurrent(cmd.id)") == 1 and note.index("goneCurrent(cmd.id)") > gone   # 'gone' 갈래 안에서만 비움
    assert "state.info = null" not in js_tokens(note)[2]
    clear = [js_text[s:e] for n, s, e in _functions(js_text) if n == "goneCurrent"][0]
    assert js_tokens(clear)[2].count("state.info = null") == 1
    show = [js_text[s:e] for n, s, e in _functions(js_text) if n == "showView"][0]
    assert "loaded: cmd.loaded" in show              # loaded 는 장에 든 값이 아니라 규칙이 믿는 값(R17)


def test_옛_판정_장치와_보기용_사본이_없다(js_text):
    code = js_tokens(js_text)[2]
    for name in OLD_JUDGES:
        assert not re.search(r"\b%s\b" % name, code), name
    for name in OLD_STATE:
        assert not re.search(r"%s\b" % re.escape(name), code), name
    # 판정은 규칙 하나: app.js 는 사진 상태의 sync 장부(rev·applied·acks·seen·fails·since)와 목록 rev 를 읽어 견주지 않습니다
    for field in ("rev", "applied", "acks", "seen", "fails", "since", "done", "vask"):
        assert not re.search(r"\.sync\.%s\b" % field, code), field
    assert not re.search(r"\b(?:listRev|lastListRev)\b", code)


def test_목록과_다시_맞추기는_규칙의_사건으로(js_text):
    """5초 물음(pollList)·목록 다시 받기(refreshList)는 성공한 답을 늘 onListAnswer 로 규칙에 넣고(tick{revs, rev, tag}), 연결이
    돌아오면(connectionBack) 사건 online 을 넣습니다. 목록 다시 그리기는 명령 list, 다시 묻기는 relist 입니다(PLAN 6.2)."""
    raw = {n: js_text[s:e] for n, s, e in _functions(js_text)}
    code = {n: js_tokens(t)[2] for n, t in raw.items()}
    assert "{t: 'tick', revs: revs, rev: answer.rev, tag: ticket}" in raw["onListAnswer"]
    assert "PlantimgSync.listTag(state.sync)" in code["listTicket"]
    for name in ("refreshList", "pollList"):
        assert "listTicket()" in code[name] and "onListAnswer(answer, ticket)" in code[name], name
        assert code[name].index("listTicket()") < code[name].index("request("), name    # 표는 묻기 전에 적음
    assert "{t: 'online'}" in raw["connectionBack"] and "refreshList()" in code["connectionBack"]
    assert "pollList()" in code["ping"]
    assert "onListAnswer(st, listTicket())" in code["init"]
    assert "cmd.c === 'list'" in raw["syncExec"] and "cmd.c === 'relist'" in raw["syncExec"]


def test_분석_오류_글을_닫으면_규칙에_알린다(js_text):
    """재수정 1차 func-7: 오류 글이 보이는 채로 누른 [내보내기]는 한 번 막습니다(오류를 확인하라는 뜻). 사용자가 분석 오류 글을
    [닫기]로 닫았으면 확인한 것이므로, 닫기 단추는 그 글이 딸린 사진 번호로 사건 seen 을 규칙에 넣습니다. 이 사건을 부르는 곳은
    닫기 단추 하나입니다."""
    raw = {n: js_text[s:e] for n, s, e in _functions(js_text)}
    node = raw["errorNode"]
    close = node[node.index("notice-close"):]
    assert "clearError(item.source)" in close
    guard = close.index("if (item.source === 'analyze' && item.imageId) {")
    assert close.index("runSync({t: 'seen', id: item.imageId})") > guard
    assert js_text.count("t: 'seen'") == 1 == node.count("t: 'seen'")


def test_되돌리기_다시_하기는_실행기가_보내고_도는_동안에도_규칙에_넣는다(js_text):
    """재수정 1차 func-3: 앞 요청이 도는 동안 누른 되돌리기·다시 하기·축척을 규칙이 줄에 두었다가 나중에 보내므로, 편집 요청은
    실행기(syncExec → sendEdit)가 보내고 알림을 띄웁니다. 화면은 도는 중이라 단추가 잠겨 있어도 이 셋을 규칙에 넣습니다
    (예전에는 undo·redo 가 잠긴 단추에서, editRequest·putScale 이 isBusy 에서 말없이 버림). 재수정 2차(R1-06)부터 빼기·되살리기도
    앞 편집의 답을 기다리는 동안이면 규칙에 넣어 줄에 둡니다(editRequest 가 isBusy('edit') 로 버리지 않음). 줄에서 보낸 빼기의
    done_text 는 실행기 sendEdit 가 알립니다."""
    raw = {n: js_text[s:e] for n, s, e in _functions(js_text)}
    code = {n: js_tokens(t)[2] for n, t in raw.items()}
    assert "cmd.kind === 'undo' || cmd.kind === 'redo' || cmd.kind === 'edit'" in raw["syncExec"]
    assert "cmd.done = sendEdit(cmd)" in code["syncExec"]
    assert "request(" not in code["editRequest"] and "sent.done" in code["editRequest"]
    assert "request(" in code["applyEdit"] and "applyEdit(cmd)" in code["sendEdit"]
    for name in ("undo", "redo"):
        assert "!historyReady()" in code[name] and "toast(" not in code[name], name
    assert "toast(text)" in code["sendEdit"]
    # [재수정 3차 (ㄱ)(ㄷ) R2-04] 전역 isBusy·분석 도는 중으로 막지 않음: 지금 보낼지·줄에 둘지·보내지 않을지는 규칙이 그 사진의 줄과
    # 보내는 순간의 받아들인 되돌리기 기록으로 정함
    assert "historyBusy" not in js_tokens(js_text)[2]
    assert "isBusy(" not in code["historyReady"] and "analysisRunning(" not in code["historyReady"]
    assert "isBusy('scale')" not in raw["putScale"]
    assert "isBusy(" not in code["editRequest"]
    assert "cmd.ctx.queued" in code["sendEdit"] and "announce(answer.done_text)" in code["sendEdit"]


def test_보이는_사진_정보의_칸을_직접_고치지_않는다(js_text):
    """재수정 3차 (ㄴ) R2-03: 보이는 사진 정보(state.info)는 규칙의 view 명령으로 통째로만 바뀝니다. 그 칸(version·history·status·loaded 등)을
    app.js 가 직접 고치면 늦게 닿은 답이 더 새 판을 옛 판으로 되돌리고, 규칙의 장과 같은 물건이면 규칙의 판 번호까지 낮춥니다(예전
    applyEdit 의 state.info.version = … 와 'loaded' 명령의 state.info.loaded = …). 주석과 글을 뺀 코드에서 state.info.<칸> 에 넣는 곳,
    Object.assign(state.info, …), delete state.info.<칸> 이 없어야 합니다."""
    code = js_tokens(js_text)[2]
    writes = re.findall(r"\bstate\.info(?:\.[A-Za-z_$][\w$]*|\[[^\]]*\])+\s*(?:=(?!=)|\+=|-=|\*=|/=|\+\+|--)", code)
    assert writes == [], writes
    assert not re.search(r"Object\.assign\(\s*state\.info\s*,", code)
    assert not re.search(r"\bdelete\s+state\.info\b", code)
    # 줄에 선 명령의 답에서도 판·기록은 앞으로만(늦은 답이 더 새 것을 덮지 않음)
    raw = {n: js_text[s:e] for n, s, e in _functions(js_text)}
    assert "const fresh = !(answer.version < state.version);" in raw["applyEdit"]
    assert "state.version = Math.max(state.version, answer.version);" in raw["applyEdit"]
    assert "!(res.version < state.version)" in raw["sendScale"]


def test_빼기_되살리기_단추와_Delete_는_같은_길이고_도는_동안_잠그지_않는다(js_text):
    """재수정 3차 (ㅁ) R2-06: [빼기]·[되살리기] 단추와 Delete 는 같은 함수(excludeSelected·includeSelected)로 규칙에 넣고, 분석·편집이 도는
    동안에도 잠그지 않습니다(규칙이 그 사진의 줄 뒤에 둠). 재수정 4차(R3-05)부터는 내보내는 동안에도 잠그지 않습니다(누른 때가 내보내기
    요청의 답 앞이면 규칙이 그 뒤로 미루고, 뒤면 바로 보냄. 예전 P-03 잠금은 누른 때에 따라 받거나 거절했음). [재수정 5차]에 둔 내보내기
    잠금(누름~그 요청의 답, exportLockOn)은 [재수정 6차]에 없앴습니다(서버가 누른 때의 내용을 정하므로 누른 뒤의 입력은 평소대로). 되돌리기·
    다시 하기 단추도 도는 동안 잠그지 않습니다(Ctrl+Z·Ctrl+Y 와 같은 길). 표가 보이는 사진 정보의 판과 맞지 않으면(새 결과를 받는 중)
    빼지 않습니다(tableCurrent)."""
    raw = {n: js_text[s:e] for n, s, e in _functions(js_text)}
    code = {n: js_tokens(t)[2] for n, t in raw.items()}
    # 글(문자열)은 js_tokens 가 비우므로 글이 든 단언은 raw 에서, 들지 않은 것은 주석을 뺀 code 에서 봅니다
    whole = js_tokens(js_text)[2]                    # 주석·글을 뺀 코드(없앤 함수 이름은 주석에만 남음)
    assert "exportLockOn" not in whole and "exportFenceOn" not in whole and "exportLocked" not in whole
    assert "setDisabled($('exclude-button'), !canExclude, ['object-table']);" in raw["updateTableTools"]
    assert "setDisabled($('include-button'), !canInclude, ['object-table']);" in raw["updateTableTools"]
    assert "analysisRunning()" not in code["updateTableTools"] and "isBusy(" not in code["updateTableTools"]
    assert "on('exclude-button', 'click', excludeSelected);" in js_text and "on('include-button', 'click', includeSelected);" in js_text
    assert re.search(r"e\.key === 'Delete'[^}]*excludeSelected\(\)", raw["onGlobalKey"], re.S)
    for name in ("excludeSelected", "includeSelected"):
        assert "if (!tableCurrent())" in code[name] and "analysisRunning()" not in code[name] and "isBusy(" not in code[name], name
        assert "editRequest('/edit'" in raw[name], name
    actions = code["updateActions"]
    # 되돌리기·다시 하기 단추: 읽는 동안만(내보내는 동안도 잠그지 않음, 재수정 6차)
    assert "const locked = !loaded;" in actions and "fence" not in actions
    assert "setDisabled($('analyze-button'), !loaded || running || isBusy('analyze-request'), ['object-table']);" in raw["updateActions"]


def test_분석이_바뀐_장을_보이면_고른_물체를_비운다(js_text):
    """재수정 3차 (ㅁ) R2-07: view 명령에 그 장이 가리키는 분석(ana)이 실리고, 같은 사진에서 그 값이 바뀌면 표에서 고른 물체를 비웁니다(물체
    번호는 분석마다 매기므로). 01b85bf 에서도 결과를 다시 받을 때(adoptResult 의 analysis_id 비교) 비웠으나, 그 결과를 받기 전 사이에
    누른 Delete 는 옛 번호로 나갔습니다."""
    raw = {n: js_text[s:e] for n, s, e in _functions(js_text)}
    show = raw["showView"]
    clear = "applySelection(new Set(), {anchor: null, cursor: null});"   # 행 표시·사진·단추·고른 물체 칸을 함께 비움
    assert "cmd.ana" in show and clear in show
    assert show.index("adoptInfo(info)") < show.index(clear) < show.index("loadResult(0)")
