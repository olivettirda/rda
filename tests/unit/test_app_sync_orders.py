"""모든 순서 탐색기를 상설 시험으로(순서와 무관한 설정 맞추기, PLAN 10장 (ㄱ)·9장 단계 4).

tools/sync_model/ 의 탐색기(explore.js 화면 하나, explore2.js 화면 둘)가 규칙 파일 plantimg/app/static/sync.js 를 그대로 불러
사용자 동작·서버 쪽 사건·답이 닿는 차례의 모든 순서를 돌리고, 조용한 상태·끝 상태마다 불변식과 합류(같은 사용자 동작이면 답의
차례와 상관없이 끝 상태가 같음)를 봅니다. 이 파일이 보는 것:

- 탐색기가 sync.js 를 사본 없이 그 경로에서 부른다.
- 빠른 묶음(늘 돎): 화면 하나 74개(재수정 1차의 r·q, 3차의 t, 4차의 u, 5차의 n 시나리오 포함)·화면 둘 4개가 어김 0 으로 끝까지 돌고, 상태 수가 하한 이상이다. 시나리오 하나 20초 한도
  (c10-bad-value-error 와 화면 둘 m3-noHint-ok·y7-undo-then-change 는 40초), 묶음 전체 90초 한도. 묶음은 node 를 몇 개 함께 띄워 나눠 돌립니다(PLANTIMG_SYNC_JOBS 로 개수).
- 5초 물음이 없으면 다른 창의 변경을 모르는 것이 정상인 한도(k2·x7)는 어김이 나온다(검사가 실제로 본다는 증거).
- 변종(늘 돎): 규칙 파일의 글자 한 군데를 바꾼 사본으로 돌리면 어김이 나오고, 걸린 검사가 적어 둔 것과 같다. PLAN 18.3 의 17개와
  이번에 메운 순서(D1~D8)를 되돌린 14개, 재수정 1차에서 고친 줄을 되돌린 R 변종. 바꿀 글자가 규칙 파일에 꼭 한 번 있어야 한다.
- 이름 붙은 순서(늘 돎): replay.js 의 15개는 새 규칙에서 어김 0, 옛 규칙 모형에서는 PLAN 16장의 표대로 어김. D 항목 14개는 새 규칙에서
  어김 0, 재수정 1차의 R 순서(R_ORDERS)도 새 규칙에서 어김 0. 걸음 도구(probes/) 넷의 결과가 새 규칙·1판 규칙에서 표와 같다.
- 깊은 묶음(PLANTIMG_SYNC_DEEP=1 일 때만): 빠른 묶음에 없는 화면 하나 시나리오 전부(240초), 화면 둘 x·y·z(110초), 화면 둘 변종
  m1~m5(110초). 시나리오마다 상태 150만 한도. 한도에서 멈춘 것도 통과로 치되 이름과 상태 수를 경고로 알립니다.
  PLANTIMG_SYNC_DEEP_LOG=파일 을 주면 시나리오마다의 결과를 JSON 줄로 씁니다.

상태 수 하한은 이 파일을 쓸 때 시나리오마다 혼자 끝까지 돌려 잰 수의 90 % 입니다(끝까지 돈 탐색의 상태 수는 정해진 값이므로,
검사·사건이 헐거워져 탐색이 줄면 실패하게).
node 가 없으면 건너뜁니다. 환경 변수 PLANTIMG_REQUIRE_BROWSER=1 을 주면 건너뛰지 않고 실패합니다.
"""

import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import time
import warnings

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOLS = os.path.join(ROOT, "tools", "sync_model")
SYNC_PATH = os.path.join(ROOT, "plantimg", "app", "static", "sync.js")
SERVER_PATH = os.path.join(TOOLS, "server_rules.js")
NODE = shutil.which("node")
REQUIRE_BROWSER = "PLANTIMG_REQUIRE_BROWSER"
DEEP = os.environ.get("PLANTIMG_SYNC_DEEP") == "1"

# [재수정 6차] c5 가 내보내기 예약·cap·작업 끝의 차례가 늘어 혼자 51초(상태 166,337)라 c5 에 70초를 따로 주고 파일 한도를 120초로
# 올렸습니다(빠른 묶음 전체의 상태 수는 줄지 않음)
# [재수정 7차] 누른 명령을 누를 때 다 보내게 되어(줄 없음) 같은 때 가는 요청이 늘고 그 답·뒤따르는 사진 정보가 엇갈리는 차례가 늘어,
# c3·q3c·q4c·q4d·n4 가 20초에 끝까지 돌지 못했습니다(같은 탐색기로 고치기 전 규칙 → 고친 뒤 상태 수: 아래 QUICK_MIN 의 주석,
# logs/refix7_prefix_counts.log·refix7_slow5.log). 다섯과 새 r7-w12 에 시간을 따로 주고 파일 한도를 올렸습니다(검사·한도 상태 수는 그대로이고
# 다섯 모두 끝까지 돎)
QUICK_FILE_LIMIT_S = 300.0
QUICK_SCENARIO_S = 20
# 진짜 sync.js 로는 c10 의 상태가 78,011 개(설계 모형은 31,256 개)라 이 PC 에서 혼자 돌려도 19.5초쯤 걸립니다. 20초 한도에서는
# 끝까지 돌지 못할 때가 있어 40초로 둡니다(보고의 deviations). 화면 둘 m3·y7 도 두 코어 부하에서 20초 한도의 0.5~0.6 을 써서
# (검증 SUITE-03) 같은 40초로 둡니다. 화면 하나·화면 둘 이름이 겹치지 않아 한 표에 둡니다(PLAN 24.9 의 9)
QUICK_SCENARIO_OWN_S = {"c10-bad-value-error": 40, "m3-noHint-ok": 40, "y7-undo-then-change": 40, "c5-export-error": 70,
                        "c3-undo-error": 90, "q3c-scale-undo-redo-export": 90, "q4c-toggle-undo-switch-export": 90,
                        "q4d-toggle-undo-switch-export-error": 150, "n4-edit-export-undo-other": 60, "r7-w12-edit-scale-export-other": 45,
                        "r7-c3-toggle-analyze-other": 60}
MUTANT_LIMIT_S = 120.0
MUTANT_S = 20
DEEP_ONE_S = 240
DEEP_TWO_S = 110
# 깊은 묶음의 상태 수 한도. 상태 하나가 펼치기 전까지 4KB 남짓을 차지해(45초에 33만 상태·1.35GB) node 둘을 함께 띄워도 메모리가 남게
DEEP_MAX_STATES = 1500000

# 처음 잰 상태 수(혼자 끝까지 돌림)의 90 %. 괄호 안이 잰 수
# 재수정 4차(2026-12-12): [내보내기]를 누른 뒤의 바꾸는 입력을 내보내기 요청의 답 뒤로 미루고(울타리), 분석 요청도 그 사진의 줄 뒤에
# 서게 되어(줄 명령의 답 전에는 나가지 않음) 서버에 함께 가는 차례가 더 줄었습니다. 줄어든 시나리오는 같은 탐색기(I9e·I9s·I3f·I4r·I6r 를
# 더하고 내보내기는 예전처럼 나가는 걸음에 닿는 판)로 고치기 전 sync.js(dfa2867)를 돌린 수를 '고치기 전'에 적고 하한을 고친 뒤 수의 90 %로
# 낮췄습니다(끝까지 다 도는 것은 그대로). 고치기 전 규칙은 그 시나리오 대부분에서 새 검사에 걸립니다(PLAN 24.15)
# 재수정 3차(2026-12-12): 축척·편집·되돌리기·다시 하기·빼기가 그 사진의 분석과 앞 명령의 답·사진 상태를 기다리게 되어(사진마다 한 줄)
# 그 요청들이 서버에 함께 가는 차례가 없어졌고, 그만큼 상태가 줄었습니다. 줄어든 시나리오는 같은 탐색기로 고치기 전 sync.js(163a0ad)를
# 돌린 수를 '고치기 전'에 적고(모두 예전 하한 이상), 하한을 고친 뒤 수의 90 % 로 낮췄습니다(끝까지 다 도는 것은 그대로)
QUICK_MIN = {
    "k1-toggle-scale": 411,               # 1,014 → 재수정 3차 802(고치기 전 1,308) → 재수정 4차 457(고치기 전 802)
    "k2t-toggle-other-tick": 2527,        # 2,808
    "k3-toggle-scale-error": 886,         # 2,210 → 재수정 3차 1,683(고치기 전 2,699) → 재수정 4차 985(고치기 전 1,683)
    # [재수정 6차] k5·c1b·l3·r6·n2b: 서버가 창마다 보낸 차례(cseq)로 처리해 같은 창의 요청이 서로 앞지르는 차례가 없어져 상태가 줄었습니다.
    # 같은 탐색기로 고치기 전(8323582)을 돌린 수 → 고친 뒤 수(logs/refix6_lowered.log). 하한은 고친 뒤 수의 90 %
    "k5-toggle-toggle": 341,              # 456 → 재수정 6차 379(고치기 전 491)
    "k6-number-scale": 810,               # 1,101 → 재수정 4차 900(고치기 전 1,580)
    "k7-pick-scale": 36,                  # 41
    "k8-toggle-number": 844,              # 938
    "c1-toggle-number-error": 1715,       # 1,906
    "c1b-toggle2-error": 706,             # 925 → 재수정 6차 785(고치기 전 997)
    "c2-clear": 5422,                     # 6,025
    "c3-undo-error": 5782,               # 37,965 → 재수정 3차 8,613(고치기 전 42,695) → 재수정 4차 6,425(고치기 전 10,794)
    # [재수정 6차] 내보내기 예약(닿음·cap·작업 끝을 화면이 받음)과 그동안의 분석이 엇갈리는 차례가 늘었습니다(고치기 전 13,734 에 I6k 50)
    # [재수정 7차] c5·c10·n6b·z6·z6b: 누른 명령을 누를 때 보내고 예약이 cap 을 기다리지 않아(줄·cap 걸음이 없어짐) 상태가 줄었습니다. 같은
    # 탐색기로 고치기 전 규칙(8316269 의 sync.js·server_rules.js)을 돌린 수 → 고친 뒤 수(logs/refix7_prefix_counts2.log·refix7_quick_after3.log).
    # 하한은 고친 뒤 수의 90 %
    "c5-export-error": 52789,             # 9,392 → 재수정 6차 166,337(고치기 전 13,734, I6k) → 재수정 7차 58,655(고치기 전 166,337)
    "c7a-number-other-error-tick": 10477,  # 11,642
    "c10-bad-value-error": 38195,         # 78,011 → 재수정 7차 42,439(고치기 전 79,822)
    "s1-any2-error": 10586,               # 14,547 → 재수정 4차 11,763(고치기 전 14,495)
    "s7-lost-connection": 14532,          # 23,444(재수정 1차 func-2 뒤 23,402) → 재수정 3차 18,443(고치기 전 26,873) → 재수정 4차 16,147(고치기 전 19,719)
    "f2-unanalyzed-other-undo": 3795,     # 4,217
    "f2b-other-undo-error": 21439,        # 23,822
    # e1: 재수정 2차 R1-06 으로 앞 빼기의 사진 상태를 받기 전의 둘째 빼기를 줄에 두어(서버에 둘이 함께 가는 차례가 없어짐) 상태가
    # 16,002 → 7,732 로 줄었습니다(같은 탐색기). 하한은 줄어든 수의 90 %(끝까지 다 도는 것은 그대로이고, 하한은 탐색이 잘리지 않았는지 보는 값)
    "e1-edit-undo-redo": 2925,            # 7,732(처음 잰 16,476) → 재수정 3차 4,727(고치기 전 8,028) → 재수정 4차 3,250(고치기 전 7,057)
    "v1-undo-other": 532,                 # 663 → 재수정 3차 592(고치기 전 825)
    "l3-list-late-reopen": 2887,          # 9,350 → 재수정 3차 3,849(고치기 전 9,350) → 재수정 6차 3,208(고치기 전 5,243)
    # 재수정 1차(2026-12-12)에서 보탠 것(고친 sync.js 로 잰 수의 90 %)
    "r1-undo-toggle-export": 108,         # 482 → 재수정 3차 120(고치기 전 545)
    "r2-edit-toggle-export": 315,         # 973 → 재수정 4차 351(고치기 전 1,597)
    "r3-undo-analyze-export-unanalyzed": 108,  # 482 → 재수정 3차 120(고치기 전 545)
    "r5-switch-lose-load": 1681,          # 1,868
    "r5b-switch-lose-load-late": 14,      # 16
    "r6-bad-switch-back": 163,            # 238 → 재수정 6차 182(고치기 전 238)
    "r7-error-export-twice": 141,         # 157
    "r7b-bad-export-twice": 22,           # 25
    # func-3(줄에 둔 사용자 명령). 이 고침으로 c3 37,965→42,308, e1 16,476→15,932, r1·r3 482→523, r2 973→1,031, s1 14,567→14,712,
    # v1 663→695, 화면 둘 m3·y7 48,856→55,320 이 되었습니다(하한은 그대로: 모두 하한 이상)
    "q3a-scale-twice": 37,               # 175 → 재수정 3차 42(고치기 전 314)
    "q3b-toggle-undo-redo": 81,          # 703 → 재수정 3차 90(고치기 전 728)
    "q3c-scale-undo-redo-export": 290,   # 2,474 → 재수정 3차 323(고치기 전 2,744)
    # func-3 뒤따름(줄에 둔 명령을 다른 사진으로 옮겨도 그 사진에 보냄)
    "q3d-toggle-undo-switch": 269,       # 1,503 → 재수정 3차 299(고치기 전 1,515)
    "q3e-scale-twice-switch": 425,       # 1,941 → 재수정 3차 473(고치기 전 3,487)
    # 재수정 2차(2026-12-12): R1-06(빼기 두 번)·R1-02(다른 사진의 줄을 두고 내보내기, 그 사진의 오류와 함께). 고친 sync.js 로 잰 수의 90 %.
    # 같은 탐색기(I3k·I6u 를 더한 판)로 잰 고치기 전 → 뒤: k1 1,030→1,308, k3 2,226→2,699, k6 1,117→1,395(축척 409 를 한 번
    # 다시 보내는 길), c3 42,308→42,695, c5 9,393→10,165, s1 14,774→16,190, s7 23,452→26,783, v1 763→793, q3a 189→314,
    # q3b 703→728, q3c 2,474→2,563, q3d 1,503→1,515, q3e 2,045→3,487, r1·r3 523→529, e1 16,002→7,732, 화면 둘 m3·y7
    # 55,320→58,118, x9 35,862→54,309. 그 밖은 그대로. e1 말고는 모두 하한 이상이라 하한을 두었습니다
    "q4a-edit-twice": 15,                 # 17
    "q4b-edit-twice-toggle": 250,         # 1,057 → 재수정 4차 278(고치기 전 1,615)
    "q4c-toggle-undo-switch-export": 1108,  # 5,935 → 재수정 3차 1,232(고치기 전 6,086)
    "q4d-toggle-undo-switch-export-error": 1920,  # 11,302(다른 사진의 줄을 기다리는 내보내기와 그 사진의 오류) → 재수정 3차 2,134(고치기 전 11,609)
    # 재수정 3차(2026-12-12): 짝 생성기가 고치기 전 규칙에서 찾은 순서(R2-01~R2-05, R3-01~R3-03). 고친 sync.js 로 잰 수의 90 %(t4b 는 상태 하나라 1)
    "t1-edit-scale": 23,                 # 26
    "t1b-toggle-undo-scale": 60,         # 67
    "t2-toggle-export-remove": 57,       # 64
    "t2b-toggle-export-switch-remove": 245, # 273
    "t2c-toggle-remove-export": 54,      # 60
    "t2d-switch-analyze-export-remove": 48, # 54
    "t3-edit-undo": 15,                  # 17
    "t4-scale-switch-undo": 102,         # 114
    "t4b-undo-alone": 1,                 # 1
    "t5-scale-export": 24,               # 27
    "t6-toggle-edit": 28,                # 32
    "t7-toggle-pick-switch-export": 204, # 227
    "t8-toggle-export-switch-export": 214, # 238 → 재수정 4차 257(고치기 전 293)
    # 재수정 4차(2026-12-12): 지적 R3-01~R3-06 의 꼴(refix4-new, 내보내기 요청이 가는 동안의 차례도 봄). 고친 sync.js 로 잰 수의 90 %.
    # 괄호 안은 같은 탐색기로 고치기 전 sync.js(dfa2867)를 돌린 수와 그때 걸린 검사(고친 뒤에는 모두 어김 0)
    # [재수정 5차] u1·u2·u2b·u6·u7·u8: 내보내기 잠금 동안 누른 입력을 받지 않아(미루지 않음) 그 입력이 줄에 선 상태들이 없어졌고(u6 은
    # P1: 다른 창의 변경 뒤 첫 줄 명령은 409 로 끝나 그 뒤의 차례가 줄어듦) 상태가 줄었습니다. 같은 탐색기로 고치기 전 규칙(2f0dad0 의
    # sync.js·server_rules.js)을 돌린 수를 '5차 고치기 전'에 적고(모두 예전 하한 이상), 하한을 고친 뒤 수의 90 % 로 낮췄습니다
    "u1-edit-export-edit": 29,           # 40(고치기 전 68, I9e) → 재수정 5차 33(5차 고치기 전 40, I6u)
    "u2-toggle-export-toggle": 68,       # 91(고치기 전 617, I9e) → 재수정 5차 76(5차 고치기 전 91, I6u)
    "u2b-toggle-export-number": 70,      # 119(고치기 전 707, I9e) → 재수정 5차 78(5차 고치기 전 119, I6u)
    "u3-toggle-number-remove": 1423,     # 1,582(고치기 전 1,582, I4r)
    "u4-edit-number-undo": 288,          # 321(고치기 전 2,008, I9s)
    "u5-edit-undo-toggle": 85,           # 95(고치기 전 859, I9s)
    "u6-edit-undo-other": 1640,          # 2,031(고치기 전 2,029, I3f) → 재수정 5차 1,823(5차 고치기 전 2,031, CF: X9b 꼴 R3-06)
    "u7-toggle-export-remove-b": 284,    # 404(고치기 전 404. R3-05 는 화면 쪽 거절이라 배선·흐름 시험이 봄) → 재수정 5차 316(5차 고치기 전 404)
    "u8-edit-export-undo": 29,           # 54(고치기 전 82, I9e) → 재수정 5차 33(5차 고치기 전 54, I6u)
    # 넓힌 짝 시험이 고친 규칙에서 찾은 꼴(재수정 4차 4판): u9 내가 건 분석이 도는 다른 사진, u10 줄에 선 분석이 실을 칸
    "u9-scale-switch-export": 209,       # 233(고치기 전 271, CF)
    "u10-edit-analyze-number": 2611,     # 2,902(고치기 전 31,358, I9s)
    "u11-other-pick-switch-export": 1816,  # 2,018(고치기 전 2,018, 어김 0. R3-unsentNoFresh 변종을 잡는 자리)
    # 재수정 5차(2026-12-12): 재확인 4차가 찾은 꼴(refix5-new). 고친 규칙으로 잰 수의 90 %. 괄호 안은 같은 탐색기로 고치기 전
    # 규칙(2f0dad0 의 sync.js·server_rules.js)을 돌린 수와 그때 걸린 검사(고친 뒤에는 모두 어김 0)
    "n1-toggle-export-export": 37,       # 42(고치기 전 42, CF: Y9 R4-04)
    "n1b-toggle-export-export-flight": 45,  # 50(고치기 전 50, 어김 0: 내보내기 요청이 가는 동안의 판)
    "n2-export-bad-switch-switch": 261,  # 290(고치기 전 680, I5a·CF: Y2 R4-02)
    "n2b-edit-bad-switch-switch": 729,   # 1,140(고치기 전 1,140, I5a·CF: R4-02 의 줄 갈래) → 재수정 6차 810(고치기 전 1,140)
    "n3-edit-export-edit-lose": 267,     # 297(고치기 전 382, I6u·I3k·CF: Y3b R4-01)
    "n4-edit-export-undo-other": 3091,   # 3,435(고치기 전 7,097, I6u·CF: Y4 R4-03)
    "n5-toggle-undo-other": 10815,       # 12,017(고치기 전 13,607, CF: Y10 R4-05)
    "n6-export-toggle-otherremove": 102,  # 114(고치기 전 126, I4g: Y14 R4-06)
    "n6b-toggle-analyze-otherremove": 2690,  # 3,509(고치기 전 3,595, I4g: R4-06) → 재수정 7차 2,989(고치기 전 3,185)
    "n7-edit-scale-other": 3289,         # 3,655(고치기 전 4,014, CF: X9a R4-05)
    "n8-edit-undo-other-lose": 8586,     # 9,540(고치기 전 10,882, CF: X9b 꼴 R3-06)
    # 재수정 6차(2026-12-13): 재확인 5차가 찾은 꼴(refix6). 고친 규칙으로 잰 수의 90 %. 괄호 안은 같은 탐색기로 고치기 전 규칙(8323582 의
    # sync.js·server_rules.js)을 돌린 수와 그때 걸린 검사(고친 뒤에는 모두 어김 0. logs/refix6_explore_base3.log)
    "z1-export-edit": 18,                # 21(고치기 전 12, I6k: R5-01 잠금 동안의 편집)
    "z1b-export-toggle": 40,             # 45(고치기 전 20, I6k: R5-01 잠금 동안의 설정)
    "z1c-toggle-export-undo": 1020,      # 1,134(고치기 전 67, I6k: R4-04·R5-01 이어 내보내기 동안의 되돌리기)
    "z3-other-edit": 406,                # 452(고치기 전 637, I3u: R5-02 아무것도 누르지 않은 창의 첫 줄 명령)
    "z22-other-folder": 623,             # 693(고치기 전 202, CF: R5-03 [같은 폴더에 적용]의 판)
    "z4-edit-folder": 18,                # 20(고치기 전 15, CF: R5-03 앞 편집 답 전의 [같은 폴더에 적용])
    "z5-edit-edit-export-lose": 1540,    # 1,712(고치기 전 444, 어김 0. 끊긴 cap 을 다시 보냄: R-lostScaleDrops 를 잡는 자리)
    "z6-scale-export-other": 16389,      # 34,681(고치기 전 34,277 CF 7: 예약 뒤 다른 창의 물체 빼기가 cap 을 기다린 사진에만 들어감) → 재수정 7차 18,210(고치기 전 34,681)
    "z6b-scale-export-otherremove": 1141,  # 2,472(고치기 전 2,409 CF 2: 예약 뒤 다른 창이 뺀 사진이 묶음에 들거나 no_images) → 재수정 7차 1,268(고치기 전 2,472)
    # 재수정 7차(2026-12-13): 재확인 6차가 찾은 꼴(R6-01~R6-04). 고친 규칙으로 잰 수의 90 %. 괄호 안은 같은 탐색기로 고치기 전 규칙(8316269 의
    # sync.js·server_rules.js)을 돌린 수와 그때 걸린 검사(고친 뒤에는 모두 어김 0. logs/refix7_prefix_counts3.log·refix7_r7_counts_after.log)
    "r7-w8-edit-switch-remove-export": 231,        # 257(고치기 전 139, CF: W8 R6-01)
    "r7-w1-edit-edit-switch-export-folder": 1282,  # 1,425(고치기 전 770, CF: W1 R6-02)
    "r7-w1b-edit-edit-switch-folder": 199,         # 222(고치기 전 104, CF: W1b R6-03)
    "r7-w12-edit-scale-export-other": 35324,       # 39,249(고치기 전 20,221, CF 4: W12 R6-03)
    "r7-w12b-edit-scale-other": 3453,              # 3,837(고치기 전 1,536, CF: W12 의 내보내기 없는 꼴)
    "r7-w5-edit-edit-export-lose2": 7295,          # 8,106(고치기 전 7,101, I6·I6w: W5 R6-04)
    "r7-w5b-scale-export-lose2": 2368,             # 2,632(고치기 전 13,304, I6·I6w·CF: W5 의 축척 꼴)
    # 재수정 7차 넓힌 짝 시험(+prompt)이 찾은 꼴(PLAN 24.8 의 67): 다시 실린 옛 값을 서버가 다시 얹어 되돌리기·작업 오류·다른 창의 바꿈을
    # 덮음. 괄호: 다시 얹는 서버(변종 R7-srvResend, c4 는 R7-srvNoRetry)로 잰 수와 걸린 검사, 8316269 로 잰 수(logs/refix7_dedup_mut_probe.log·
    # refix7_prefix_cf8.json)
    "r7-c1-toggle-undo-number": 3438,              # 3,820(다시 얹으면 3,849 CF 1. 8316269 는 277 어김 0: 되돌리기를 줄에서 기다렸음)
    "r7-c2-toggle-number-err": 746,                # 829(다시 얹으면 831 CF 1. 8316269 도 739 CF 1)
    "r7-c3-toggle-analyze-other": 30913,           # 34,348(다시 얹으면 34,554 CF 2. 8316269 는 25,978 CF 3)
    "r7-c4-unanalyzed-toggle-analyze-err": 416,    # 463(sync_retry 없으면 463 I2 20)
    # 재수정 7차 이어 하기(2026-12-18): 변종 R7-noLow·noCover·D7-noAgain 의 자리(고친 규칙으로 잰 수의 90 %. logs/refix7b_c567.log)
    "r7-c5-number-toggle2-err": 19752,             # 21,947(low 없는 변종 R7-noLow 는 22,585 CF 1)
    "r7-c6-toggle2-number-err": 28098,             # 31,221(변종 noCover 는 32,422 CF 2)
    "r7-c7-toggle2-lose-err": 23191,               # 25,768(변종 D7-noAgain 도 25,768 어김 0: 같은 뜻이 됨)
}
QUICK2_MIN = {
    "m3-noHint-ok": 16290,                # 48,856 → 재수정 3차 26,680(고치기 전 58,118) → 재수정 4차 18,100(고치기 전 26,680)
    "x9-lost-twice": 27715,               # 35,990 → 재수정 4차 30,795(고치기 전 33,215)
    "y6-clear-error": 16128,              # 17,921
    "y7-undo-then-change": 16290,         # 48,856 → 재수정 3차 26,680(고치기 전 58,118) → 재수정 4차 18,100(고치기 전 26,680)
}

PLAN_MUTANTS = ("noRev", "noAckDrop", "dropAllOnDone", "noMut", "noStale", "dropOnHeld", "doneClearsAll", "noCover", "timerClears",
                "rejectDropsAll", "analyzedGate", "unsureAny", "noView", "rejectNoCover", "noListGuard", "noRejectErr", "noReload")
D_MUTANTS = ("D1-noReopenInfo", "D2-dropOnReject", "D3-rejectNow", "D4-noRewait", "D4-noAwaySend", "D5-noOpened", "D6-anyAsk",
             "D7-noViewing", "D7-noAgain", "D7-relNoRevert", "D7-revertApplied", "D8-poll404", "D8-broken")
# [재수정 6차] 변종은 은퇴했지만(바꿀 글자가 없어짐) 이름 붙은 순서는 새 규칙에서 어김이 없는지 그대로 보는 것
D_ORDER_ONLY = ("D7-chainDrop",)
# [재수정 7차] R-exportIgnoresQueue 도 은퇴(예약의 hold 가 없어짐). 그 이름 붙은 순서는 새 규칙에서 어김 0 인지 그대로 봄
R_ORDER_ONLY = ("R-otherDropsOnError", "R-exportIgnoresQueue")
# [재수정 6차] 서버가 창마다 cseq 차례로 받아(Sequencer) 생기지 않게 된 뒤바뀜에서 멈춘 이름 붙은 순서(replay.js 의 HELD)
HELD = "창마다 차례(cseq)라 생기지 않는 걸음: "
TWO_MUTANTS = ("m1-noRelevance", "m2-dropOnHeld", "m3-noHint-ok", "m4-doneClearsAll", "m5-noReload")
# 재수정 1차(2026-12-12): 독립 검증이 찾은 순서를 고친 줄을 되돌린 변종. 시나리오(와 있으면 이름 붙은 순서)에서 잡혀야 합니다
R_MUTANTS = ("R-editNoSettle", "R-d4BackNoSend", "R-lostAnalyzeDrops", "R-lostScaleDrops", "R-lostLoadNoReload", "R-awayRejectShown", "R-errorExportFirst",
             "R-queueDrop", "R-queueNoDrain", "R-queueSwitchDrop",
             # 재수정 2차(2026-12-12): R1-06·R1-02·R1-04 를 고친 줄을 되돌린 변종
             "R-editNoQueue", "R-scaleNoResend")
# 그 가운데 이름 붙은 순서(replay.js 의 R_ORDERS)가 있는 것
R_ORDER_MUTANTS = ("R-d4BackNoSend", "R-lostAnalyzeDrops", "R-lostScaleDrops", "R-lostLoadNoReload", "R-awayRejectShown", "R-errorExportFirst",
                   "R-queueDrop", "R-queueNoDrain", "R-queueSwitchDrop", "R-editNoQueue", "R-exportIgnoresQueue", "R-otherDropsOnError",
                   "R-scaleNoResend")
R_MUTANT_LIMIT_S = 120.0
# 재수정 3차(2026-12-12): 짝 생성기(pairs.js)가 고치기 전 규칙에서 찾은 순서(R2-01~R2-05, R3-01~R3-03)를 고친 줄을 되돌린 변종.
# 시나리오는 scenarios.js 의 refix3(짝 시험의 같은 한도)이고 빠른 묶음에도 듭니다
# [재수정 7차] R3-noPre 은퇴(누르기 전 빼기를 기다리던 hold 가 없어짐. 빼기를 줄에 되살린 R7-removeQueue 가 같은 걱정을 봄)
R3_MUTANTS = ("R3-lineIgnored", "R3-noClone", "R3-noNothingCheck", "R3-toastRunning", "R3-editIgnored",
              "R3-unsentNoFresh")
R3_MUTANT_LIMIT_S = 90.0
# 재수정 4차(2026-12-12): R3-01~R3-06·R3-08 을 고친 줄을 되돌린 변종(울타리·설정 분석 미룸·분석 요청의 줄·빼기 때 기다림 지움·누를 때의
# 판·다시 누른 [내보내기] 받지 않음). 시나리오는 refix4-new(u1~u8)와 r7 이고 빠른 묶음에도 듭니다
# [재수정 5차] R4-baseNow(줄에 섰던 명령을 보내는 때의 판으로 보냄)는 P1 서버가 이름을 실은 줄 명령의 판 번호를 보지 않게 되어 같은 뜻의
# 변종이 되었으므로 빼고, 서버의 P1 판정을 끈 R5-P1off 로 그 자리(u6, I3f)를 봅니다
R4_MUTANTS = ("R4-anaNoLine", "R4-removeKeepsWait")
R4_MUTANT_LIMIT_S = 90.0
# 재수정 5차(2026-12-12): R4-01~R4-06·R3-06 을 고친 줄을 되돌린 변종(잠금 알림, 404 빠짐, 떠날 때 줄에 선 분석, 서버의 P1 판정,
# 잠금 동안의 줄 명령 받지 않음(R4-01 은 n3, R4-03 은 n4 에서), 이어 내보내기를 기다리는 동안의 잠김 보임(R4-04)).
# 시나리오는 refix5(n1~n8)와 u2·u6 이고 빠른 묶음에도 듭니다
R5_MUTANTS = ("R5-P1off", "R5-goneErr", "R5-leaveNotAway")
R5_MUTANT_LIMIT_S = 90.0
# 재수정 6차(2026-12-13): 내보내기 잠금·울타리를 없애고 누를 때마다 서버에 예약(창마다 cseq 차례)으로 바꾼 것과 R5-01~R5-03 을 고친 줄을
# 되돌린 변종. 은퇴한 변종(바꿀 글자가 없어짐): R3-removeNoDefer·R3-exportNoReplace·R4-noFence·R4-noFenceChange·R4-exportReplace·
# R4-otherMine·R5-lockSilent·R5-cmdNoLock·R5-cmdNoLockU·R5-chainHidden·D7-chainDrop·R-otherDropsOnError(까닭은 mutants.js 의 주석)
# R6-noSettleCaps: 짝 시험이 찾은 것(예약 뒤 다른 창의 바꿈·빼기는 cap 을 기다리던 사진을 먼저 정함, PLAN 24.8 의 59)
R6_MUTANTS = ("R6-noInOrder", "R6-noLatestKey", "R6-clientBlocksMine", "R6-pinTwice", "R6-noChained", "R6-srvUnknown", "R6-srvFolderVersion",
              "R6-noSettleCaps")
R6_MUTANT_LIMIT_S = 90.0
# 재수정 7차(2026-12-13): 화면의 줄·예약의 hold/cap 을 없애고 누른 명령을 누를 때 보낸 것(R6-01·R6-03·R6-04), 빼기의 aid(edit_stale),
# 요청 거절의 내보내기 막음을 서버로(R6-02 의 거절 갈래·func-7) 옮긴 것을 되돌린 변종. 은퇴: R-exportIgnoresQueue·R3-noPre(hold 가 없어짐).
# 같은 뜻이 된 변종(ok): R4-anaNoLine·R-queueNoDrain·R-queueSwitchDrop·R5-leaveNotAway(줄이 늘 빔), R-lostScaleDrops(cap 다시 보내기)·
# R6-noSettleCaps(이 화면은 cap 을 보내지 않음. 서버의
# _settle_caps 는 test_app_sync_api.py 의 R6 cap 시험 셋이 봄). 기대 검사가 바뀐 변종: D1-noReopenInfo(+I5r)·D3-rejectNow(+I6e)·
# R6-noInOrder(+I9s)는 더 잡고, R5-P1off 는 I3f(줄에 섰다가 더 새 판을 실음)가 생기지 않아 I3u 로만 잡힘. D7-revertApplied 는 서버 모형의
# 아는 화면 판 번호 생략(knownV)도 함께 끔(겹 막음. 이 줄만 되돌리면 bad 시나리오 12 개 모두 어김 0: logs/refix7_d7_probe.log)
R7_MUTANTS = ("R7-cmdQueue", "R7-removeQueue", "R7-capsBack", "R7-noAid", "R7-srvNoAid", "R7-srvNoReject",
              "R7-srvResend", "R7-srvNoRetry", "R7-coversResent", "R7-noLow")
R7_MUTANT_LIMIT_S = 90.0

# PLAN 16장: 옛 규칙 모형(old_rules.js 의 깃발)으로 이름 붙은 순서를 밟으면 나와야 하는 검사(I8 은 2판 탐색기가 더한 검사라 견주지
# 않음. PLAN 18.8). 깃발이 PRE_* 인 순서는 01b85bf(OLD) 에서는 이미 고쳐져 있어 어김이 없어야 합니다.
OLD_EXPECT = {
    "V-FUNC-01": ("PRE_VFUNC", {"I2"}),
    "RC-01": ("PRE_RC1", {"I2"}),
    "RC2-01": ("PRE_RC2", {"I2"}),
    "FUNC2-01 가": ("PRE_FUNC2", {"I1"}),
    "FUNC2-01 나": ("PRE_FUNC2", {"I1"}),
    "RCK-01": ("PRE_RCK", {"I1"}),
    "D:error:tracked-then-put": ("OLD", {"I5", "I2"}),
    "D:error:rck:put,post:hold-none": ("OLD", {"I5"}),
    "F:two:answers-while-away:put,post": ("OLD", {"I1"}),
    "F:two:answers-while-away:post,put": ("OLD", {"I1"}),
    "F:two:followers-finish-while-away": ("OLD", set()),
    "F:two:followers-finish-while-away (RCK-01 을 고치기 전 ab98a84 에서)": ("PRE_RCK", {"I1"}),
    "코드로만 읽은 순서 1": ("OLD", {"I1"}),
    "코드로만 읽은 순서 2": ("OLD", {"I5", "I2"}),
    "새로 찾은 순서": ("OLD", {"I2"}),
}

# PLAN 16장·18.8 의 걸음 도구: (새 규칙의 결과, 1판 규칙의 결과)
PROBES = {
    "a1_undo_before_seen": ("same", True, False),                       # F2: 두 차례의 끝 상태가 같은가
    "z4_unsure_cleared_by_old_info": ("exportedWhilePending", False, True),  # F3: 서버에 내 작업이 기다리는 중인데 내보냈는가
    "c8_reject_error_not_cleared": ("clearedLater", True, False),       # F9가: 거절 오류 글이 뒤에 지워지는가
}


def _need_node():
    if NODE is None:
        if os.environ.get(REQUIRE_BROWSER) == "1":
            pytest.fail("node 가 없어 탐색기를 돌릴 수 없습니다. %s=1 이므로 건너뛰지 않습니다." % REQUIRE_BROWSER)
        pytest.skip("node 가 없습니다.")


def _jobs(default):
    try:
        n = int(os.environ.get("PLANTIMG_SYNC_JOBS", "0"))
    except ValueError:
        n = 0
    return max(1, n or min(default, os.cpu_count() or 1))


def _lines(text):
    return [json.loads(line) for line in text.splitlines() if line.strip().startswith("{")]


def _node(args, timeout, env=None):
    res = subprocess.run([NODE] + args, cwd=TOOLS, capture_output=True, text=True, encoding="utf-8", timeout=timeout,
                         env=dict(os.environ, **(env or {})))
    assert res.returncode == 0, "node %s 실패\n%s\n%s" % (" ".join(args), res.stdout[-3000:], res.stderr[-3000:])
    return res.stdout


def _run_suite(names, jobs, limit_s, weights, extra=()):
    """시나리오마다 suite.js 를 새 node 로 띄워(끝나면 메모리를 돌려받게) 많아야 jobs 개를 함께 돌림. 무거운 것부터 띄웁니다.
    돌려주는 값: (시나리오 이름 → 한 줄, 걸린 초)"""
    t0 = time.monotonic()

    def one(item):
        left = max(30.0, limit_s + 60.0 - (time.monotonic() - t0))
        try:
            res = subprocess.run([NODE, "suite.js", item] + list(extra), cwd=TOOLS, capture_output=True, text=True,
                                 encoding="utf-8", timeout=left)
        except subprocess.TimeoutExpired:
            return item, None, "시간 안에 끝나지 않음"
        if res.returncode != 0:
            return item, None, "실패(%s): %s" % (res.returncode, res.stderr[-2000:])
        return item, _lines(res.stdout), ""

    out = {}
    errors = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        for item, rows, err in pool.map(one, sorted(names, key=lambda it: -weights.get(it, 1))):
            if err:
                errors.append("%s: %s" % (item, err))
            for r in rows or []:
                out[("two:" if r["two"] else "") + r["name"]] = r
    assert not errors, "\n".join(errors)
    return out, time.monotonic() - t0


def test_탐색기가_sync_js_를_사본_없이_그_경로에서_부른다():
    _need_node()
    probe = ("const R = require('./rules.js');"
             "const C = R.load('new');"
             "console.log(JSON.stringify({ sync: R.SYNC_PATH, file: C.file }));")
    got = _lines(_node(["-e", probe], 60))[0]
    assert os.path.realpath(got["sync"]) == os.path.realpath(SYNC_PATH)
    assert os.path.realpath(got["file"]) == os.path.realpath(SYNC_PATH)
    # tools/sync_model 아래에 sync.js 의 사본(같은 내용)이나 같은 이름의 파일이 없음
    with open(SYNC_PATH, "rb") as f:
        sync_bytes = f.read()
    for base, _dirs, files in os.walk(TOOLS):
        for name in files:
            path = os.path.join(base, name)
            assert name != "sync.js", "사본으로 보이는 파일: %s" % path
            if name.endswith(".js") and os.path.getsize(path) == len(sync_bytes):
                with open(path, "rb") as f:
                    assert f.read() != sync_bytes, "sync.js 와 같은 내용의 사본: %s" % path
    # 탐색기·걸음 도구는 규칙을 rules.js 로만 고릅니다
    for rel in ("explore.js", "explore2.js", os.path.join("probes", "drive.js")):
        with open(os.path.join(TOOLS, rel), encoding="utf-8") as f:
            text = f.read()
        assert re.search(r"require\(['\"]\.{1,2}/rules\.js['\"]\)", text), rel
        assert not re.search(r"require\([^)]*(static|sync_core|sync\.js)", text), rel


def test_변종의_바꿀_글자가_규칙_파일에_꼭_한_번_있고_아니면_변종을_만들지_않는다():
    _need_node()
    probe = ("const M = require('./mutants.js');"
             "console.log(JSON.stringify(M.list().map((m) => ({ name: m.name, file: m.file || 'sync', edits: m.edits, serverEdits: m.serverEdits || [] }))));"
             "let threw = '';"
             "try { M.apply({ name: 'x', edits: [{ find: '이 글자는 규칙 파일에 없습니다', replace: '' }] }); } catch (e) { threw = String(e.message); }"
             "console.log(JSON.stringify({ threw: threw }));")
    out = _node(["-e", probe], 60).splitlines()
    mutants = json.loads(out[0])
    assert json.loads(out[1])["threw"], "바꿀 글자가 없는데 변종을 만들었습니다"
    with open(SYNC_PATH, encoding="utf-8") as f:
        sync_text = f.read()
    with open(SERVER_PATH, encoding="utf-8") as f:
        server_text = f.read()
    names = [m["name"] for m in mutants]
    for want in PLAN_MUTANTS + D_MUTANTS + TWO_MUTANTS + R_MUTANTS + R3_MUTANTS + R4_MUTANTS + R5_MUTANTS + R6_MUTANTS + R7_MUTANTS:
        assert names.count(want) == 1, want
    for m in mutants:
        text = server_text if m["file"] == "server" else sync_text
        for e in m["edits"] + m.get("serverEdits", []):
            if e in m.get("serverEdits", []):
                text = server_text
            assert text.count(e["find"]) == 1, "변종 %s: 바꿀 글자가 %d번 있음" % (m["name"], text.count(e["find"]))
            assert e["find"] != e["replace"], m["name"]


def test_빠른_묶음이_어김_없이_끝까지_돌고_상태_수가_하한_이상이다():
    _need_node()
    own = lambda n: "@%d" % QUICK_SCENARIO_OWN_S[n] if n in QUICK_SCENARIO_OWN_S else ""
    names = [n + own(n) for n in QUICK_MIN]
    names += ["two:" + n + own(n) for n in QUICK2_MIN]
    weights = dict({n + own(n): v for n, v in QUICK_MIN.items()}, **{"two:" + n + own(n): v for n, v in QUICK2_MIN.items()})
    got, took = _run_suite(names, _jobs(3), QUICK_FILE_LIMIT_S, weights)
    bad = []
    for name, low in list(QUICK_MIN.items()) + [("two:" + n, v) for n, v in QUICK2_MIN.items()]:
        r = got.get(name)
        if r is None:
            bad.append("%s: 결과가 없음" % name)
            continue
        want_s = QUICK_SCENARIO_OWN_S.get(r["name"], QUICK_SCENARIO_S)
        if r["secs"] != want_s:
            bad.append("%s: 한도 %s초로 돌림(%s초여야 함)" % (name, r["secs"], want_s))
        if r["violations"]:
            bad.append("%s: 어김 %s" % (name, r["violations"]))
        if not r["finished"]:
            bad.append("%s: %d초 한도에서 멈춤(상태 %d)" % (name, want_s, r["states"]))
        if r["states"] < low:
            bad.append("%s: 상태 %d < 하한 %d" % (name, r["states"], low))
    assert not bad, "\n".join(bad)
    assert took < QUICK_FILE_LIMIT_S, "빠른 묶음이 %.1f초 걸림(한도 %.0f초)" % (took, QUICK_FILE_LIMIT_S)


def test_5초_물음이_없으면_다른_창의_변경을_모르는_한도는_어김이_나온다():
    _need_node()
    # 나와야 하는 검사는 scenarios.js 의 MUST_VIOLATE·MUST_VIOLATE2 에 적힌 대로입니다(시나리오마다 다를 수 있음. [재수정 5차] k2 는 CF·I3o)
    must = json.loads(_node(["-e", "const s=require('./scenarios.js');"
                             "console.log(JSON.stringify(Object.assign({}, s.MUST_VIOLATE, s.MUST_VIOLATE2)))"], 60))
    seen = set()
    for which in ("must", "must2"):
        for r in _lines(_node(["suite.js", which], 120)):
            assert r["finished"], r["name"]
            assert "I3o" in r["codes"], (r["name"], r["violations"])
            assert r["codes"] == must[r["name"]], (r["name"], r["violations"])
            seen.add(r["name"])
    assert seen == set(must), seen


def _mutants(names, limit_s):
    t0 = time.monotonic()
    out = _node(["mutants.js", ",".join(names), "--secs", str(MUTANT_S), "--auto", "--json"], limit_s + 120)
    took = time.monotonic() - t0
    got = {r["mutant"]: r for r in _lines(out)}
    probe = ("const M = require('./mutants.js');"
             "console.log(JSON.stringify(M.list().map((m) => ({ name: m.name, expect: m.expect, slow: Boolean(m.slow),"
             " ok: Boolean(m.ok), expectOrder: m.expectOrder || null }))));")
    meta = {m["name"]: m for m in json.loads(_node(["-e", probe], 60).splitlines()[0])}
    return got, meta, took


def _check_mutant(name, r, m):
    """어김 ≥ 1 이고 걸린 검사가 적어 둔 것과 같음(어김을 하나 찾으면 멈춘 변종은 적어 둔 것 안에 있음).
    ok 인 변종(같은 뜻이 된 변종: 다른 줄이 같은 때를 막음)은 어김 0 이어야 합니다"""
    total = sum(r["violations"].values())
    if m.get("ok"):
        return ["%s: 같은 뜻의 변종인데 어김 %d(%s)" % (name, total, r["name"])] if total else []
    if total < 1:
        return ["%s: 어김 0(%s 에서 잡히지 않음)" % (name, r["name"])]
    codes = set(r["codes"])
    want = set(m["expect"])
    if r["stopped"] == "":
        if codes != want:
            return ["%s: 걸린 검사 %s(적어 둔 것 %s)" % (name, sorted(codes), sorted(want))]
    elif not codes <= want:
        return ["%s: 걸린 검사 %s 가 적어 둔 것 %s 밖임" % (name, sorted(codes), sorted(want))]
    return []


def test_PLAN_18_3_의_변종_17개가_모두_잡힌다():
    _need_node()
    got, meta, took = _mutants(PLAN_MUTANTS, MUTANT_LIMIT_S)
    bad = []
    for name in PLAN_MUTANTS:
        if name not in got:
            bad.append("%s: 결과가 없음" % name)
            continue
        bad += _check_mutant(name, got[name], meta[name])
    assert not bad, "\n".join(bad)
    assert took < MUTANT_LIMIT_S, "변종 17개가 %.1f초 걸림(한도 %.0f초)" % (took, MUTANT_LIMIT_S)


def test_메운_순서_D1_D8_을_되돌린_변종이_시나리오와_이름_붙은_순서_모두에서_잡힌다():
    _need_node()
    got, meta, took = _mutants(D_MUTANTS, MUTANT_LIMIT_S)
    bad = []
    for name in D_MUTANTS:
        if name not in got:
            bad.append("%s: 결과가 없음" % name)
            continue
        r = got[name]
        bad += _check_mutant(name, r, meta[name])
        order = r.get("order")
        if not order:
            bad.append("%s: 이름 붙은 순서가 없음" % name)
            continue
        if (order["stopped"] or "").startswith(HELD):
            continue                    # [재수정 6차] 그 뒤바뀜이 서버 차례기로 생기지 않음(시나리오에서 잡히는 것은 위에서 봄)
        if order["stopped"]:
            bad.append("%s: 이름 붙은 순서를 끝까지 밟지 못함: %s" % (name, order["stopped"]))
        if meta[name].get("ok"):
            # [재수정 7차] 같은 뜻이 된 변종(D7-noAgain): 이름 붙은 순서도 어김 0 이어야 함(그 순서가 새 규칙에서 어김 0 인 것은
            # test_이름_붙은_순서는_… 가 봄)
            if order["total"] != 0:
                bad.append("%s: 같은 뜻의 변종인데 이름 붙은 순서의 어김 %d, 검사 %s" % (name, order["total"], order["codes"]))
            continue
        if order["total"] < 1 or order["codes"] != meta[name]["expectOrder"]:
            bad.append("%s: 이름 붙은 순서의 어김 %d, 검사 %s(적어 둔 것 %s)"
                       % (name, order["total"], order["codes"], meta[name]["expectOrder"]))
    assert not bad, "\n".join(bad)
    assert took < MUTANT_LIMIT_S, "D 변종 14개가 %.1f초 걸림(한도 %.0f초)" % (took, MUTANT_LIMIT_S)


def test_재수정_1차에서_고친_줄을_되돌린_변종이_잡힌다():
    """R 변종: 고친 줄을 되돌린 사본으로 돌리면 시나리오에서 적어 둔 검사로 잡히고, 이름 붙은 순서가 있는 변종은 그 순서에서도
    적어 둔 검사로 잡힙니다(PLAN 24.12)."""
    _need_node()
    got, meta, took = _mutants(R_MUTANTS, R_MUTANT_LIMIT_S)
    bad = []
    for name in R_MUTANTS:
        if name not in got:
            bad.append("%s: 결과가 없음" % name)
            continue
        r = got[name]
        if meta[name]["ok"]:
            # [재수정 5차] 같은 뜻이 된 변종(R-scaleNoResend: P1 서버는 이름을 실은 축척 요청에 판 번호 충돌 409 를 주지 않으므로 그 409 뒤
            # 다시 보내기를 꺼도 끝이 같음): 시나리오와 이름 붙은 순서 모두 어김 0 이어야 합니다(어김이 나오면 P1 이 빠진 것)
            total = sum(r["violations"].values())
            order = r.get("order") or {"total": 0, "stopped": ""}
            if total or order["total"] or order["stopped"]:
                bad.append("%s: 같은 뜻의 변종인데 어김 %d·순서 어김 %d %s" % (name, total, order["total"], order["stopped"]))
            continue
        bad += _check_mutant(name, r, meta[name])
        want = meta[name]["expectOrder"]
        order = r.get("order")
        if want is None:
            continue
        if not order:
            bad.append("%s: 이름 붙은 순서가 없음" % name)
            continue
        if (order["stopped"] or "").startswith(HELD):
            continue
        if order["stopped"]:
            bad.append("%s: 이름 붙은 순서를 끝까지 밟지 못함: %s" % (name, order["stopped"]))
        if order["total"] < 1 or order["codes"] != want:
            bad.append("%s: 이름 붙은 순서의 어김 %d, 검사 %s(적어 둔 것 %s)" % (name, order["total"], order["codes"], want))
    assert not bad, "\n".join(bad)
    assert took < R_MUTANT_LIMIT_S, "R 변종 %d개가 %.1f초 걸림(한도 %.0f초)" % (len(R_MUTANTS), took, R_MUTANT_LIMIT_S)


def test_재수정_3차에서_고친_줄을_되돌린_변종이_짝의_시나리오에서_잡힌다():
    """R3 변종: 사진마다 한 줄(축척·편집·되돌리기가 앞 답과 사진 상태를 기다림), 받아들인 사진 상태를 화면과 나누지 않음, 보낼 때
    되돌릴 것 확인, 내보낼 사진 묶음을 누를 때 정함, 알림 문구, 도는 동안의 물체 빼기, 내보낼 때 보내지 않은 칸, 다시 누른 내보내기를
    되돌리면 그 순서의 시나리오에서 적어 둔 검사로 잡힙니다(PLAN 24.14)."""
    _need_node()
    got, meta, took = _mutants(R3_MUTANTS, R3_MUTANT_LIMIT_S)
    bad = []
    for name in R3_MUTANTS:
        if name not in got:
            bad.append("%s: 결과가 없음" % name)
            continue
        bad += _check_mutant(name, got[name], meta[name])
    assert not bad, "\n".join(bad)
    assert took < R3_MUTANT_LIMIT_S, "R3 변종 %d개가 %.1f초 걸림(한도 %.0f초)" % (len(R3_MUTANTS), took, R3_MUTANT_LIMIT_S)


def test_재수정_4차에서_고친_줄을_되돌린_변종이_그_지적의_시나리오에서_잡힌다():
    """R4 변종: [내보내기] 울타리(누른 뒤의 입력을 내보내기 요청의 답 뒤로), 설정 분석도 미룸, 분석 요청이 그 사진의 줄 뒤에 섬, 빼기를
    누를 때 0.5초 기다림을 지움, 줄에 섰던 명령은 누를 때의 판(+ 그 뒤 내 것)으로 보냄, 다시 누른 [내보내기]는 받지 않음을 되돌리면 그
    지적의 시나리오에서 적어 둔 검사(I9e·I9s·I4r·I3f·I6r)로 잡힙니다. 같은 검사가 고치기 전 sync.js(dfa2867)에서도 나왔습니다(PLAN 24.15)."""
    _need_node()
    got, meta, took = _mutants(R4_MUTANTS, R4_MUTANT_LIMIT_S)
    bad = []
    for name in R4_MUTANTS:
        if name not in got:
            bad.append("%s: 결과가 없음" % name)
            continue
        bad += _check_mutant(name, got[name], meta[name])
    assert not bad, "\n".join(bad)
    assert took < R4_MUTANT_LIMIT_S, "R4 변종 %d개가 %.1f초 걸림(한도 %.0f초)" % (len(R4_MUTANTS), took, R4_MUTANT_LIMIT_S)


def test_재수정_5차에서_고친_줄을_되돌린_변종이_그_지적의_시나리오에서_잡힌다():
    """R5 변종: 내보내기 잠금 동안 누른 입력을 알리지 않음(I-lock), 다른 창이 뺀 사진의 404 답에 오류 글(I4g), 떠날 때 줄에 선 분석에
    떠났음을 적지 않음(I5a·CF. [재수정 7차] 줄이 늘 비어 같은 뜻의 변종), 서버의 P1 판정(다른 창 변경 뒤 첫 줄 명령 409 other_changed)을
    끔(I3f. [재수정 7차] I3u), 잠금 동안의 줄 명령을 받지 않는
    줄을 뺌(I-lock·I9e, R4-01 은 n3·R4-03 은 n4), 이어 내보내기를 기다리는 동안 잠김을 보이지 않음(CF, R4-04)을 되돌리면 그 지적의
    시나리오에서 적어 둔 검사로 잡힙니다. 같은 지적이 고치기 전 sync.js·server_rules.js(2f0dad0)에서도 같은 시나리오의 검사로 나왔습니다(PLAN 24.16)."""
    _need_node()
    got, meta, took = _mutants(R5_MUTANTS, R5_MUTANT_LIMIT_S)
    bad = []
    for name in R5_MUTANTS:
        if name not in got:
            bad.append("%s: 결과가 없음" % name)
            continue
        bad += _check_mutant(name, got[name], meta[name])
    assert not bad, "\n".join(bad)
    assert took < R5_MUTANT_LIMIT_S, "R5 변종 %d개가 %.1f초 걸림(한도 %.0f초)" % (len(R5_MUTANTS), took, R5_MUTANT_LIMIT_S)


def test_재수정_6차에서_고친_줄을_되돌린_변종이_그_지적의_시나리오에서_잡힌다():
    """R6 변종: 서버 차례기(cseq)를 끔(I9e), 앞 예약의 그만둠 글을 뒤에 다시 눌렀어도 띄움(CF), 내 작업 오류도 화면이 막음(I6k·I6d),
    같은 작업에 핀한 예약 둘을 그 오류로 둘 다 그만둠(I6d), 서버가 그 오류로 그만둔 것을 적지 않음(CF), 사진 정보 물음으로 창을 알지
    않고 모르는 창의 판 번호도 보지 않음(I3u, Z3), 폴더 적용을 판 번호로 판정(CF, Z22), 예약 뒤 다른 창의 바꿈·빼기가 cap 을 기다리던
    사진을 먼저 정하지 않음(CF, z6b. [재수정 7차] 이 화면은 cap 을 보내지 않아 같은 뜻의 변종)을 되돌리면 그 지적의 시나리오에서 잡힙니다. 같은 시나리오를 고치기 전 규칙(8323582)으로 돌리면 I6k(z1·z1b·z1c·n1·n1b·n4)·I3u(z3)·CF(z22·z4·n1)로 잡혔습니다(PLAN 24.17)."""
    _need_node()
    got, meta, took = _mutants(R6_MUTANTS, R6_MUTANT_LIMIT_S)
    bad = []
    for name in R6_MUTANTS:
        if name not in got:
            bad.append("%s: 결과가 없음" % name)
            continue
        bad += _check_mutant(name, got[name], meta[name])
    assert not bad, "\n".join(bad)
    assert took < R6_MUTANT_LIMIT_S, "R6 변종 %d개가 %.1f초 걸림(한도 %.0f초)" % (len(R6_MUTANTS), took, R6_MUTANT_LIMIT_S)


def test_재수정_7차에서_고친_줄을_되돌린_변종이_그_지적의_시나리오에서_잡힌다():
    """R7 변종: 앞 요청이 도는 동안 누른 줄 명령을 화면의 줄에 둠(CF·I6u, W12), 목록에서 빼기를 줄에 둠(CF·I6u, W8), 답을 기다리는 축척이
    있는 사진을 예약이 기다리고 cap 을 뒤에 보냄(I6·I6w, W5 의 축척 갈래), 빼기에 aid 를 싣지 않음·서버가 aid 를 보지 않음(I9a), 서버가 요청
    거절로 [내보내기]를 막지 않음(I6e)을 되돌리면 그 지적의 시나리오에서 잡힙니다. 같은 시나리오를 고치기 전 규칙(8316269)으로 돌리면
    r7-w8·w1·w1b·w12·w12b·w5·w5b 가 CF·I6·I6w 로 잡혔습니다(PLAN 24.18, logs/refix7_prefix_scen.log).
    넓힌 짝 시험(+prompt)이 찾은 것: 서버가 다시 실린 옛 값을 다시 얹음(CF, r7-c1), 분석 전 사진의 작업 오류로 버려진 변경을 다시 얹지
    않음(I2, r7-c4), 화면이 옛 값을 다시 실은 요청으로 분석한 사진의 작업 오류를 덮음(CF·I2, r7-c2)도 잡힙니다(PLAN 24.8 의 67)."""
    _need_node()
    got, meta, took = _mutants(R7_MUTANTS, R7_MUTANT_LIMIT_S)
    bad = []
    for name in R7_MUTANTS:
        if name not in got:
            bad.append("%s: 결과가 없음" % name)
            continue
        bad += _check_mutant(name, got[name], meta[name])
    assert not bad, "\n".join(bad)
    assert took < R7_MUTANT_LIMIT_S, "R7 변종 %d개가 %.1f초 걸림(한도 %.0f초)" % (len(R7_MUTANTS), took, R7_MUTANT_LIMIT_S)


def _prefix_match(name, table):
    keys = [k for k in table if name.startswith(k)]
    return max(keys, key=len) if keys else None


def test_이름_붙은_순서는_새_규칙에서_어김이_없고_옛_규칙에서는_표대로_어긴다():
    _need_node()
    rows = _lines(_node(["replay.js", "--json"], 300))
    old_seen = set()
    d_seen = 0
    r_seen = []
    bad = []
    for r in rows:
        name = r["order"]
        codes = {k.split(" ")[0] for k in r["kinds"]}
        if r.get("mutant"):
            if r.get("refix"):
                r_seen.append(r["mutant"])
            else:
                d_seen += 1
            if (r["stopped"] and not r["stopped"].startswith(HELD)) or codes:
                bad.append("D 순서 %s: 멈춤 %s, 어김 %s" % (name, r["stopped"], r["kinds"]))
            continue
        key = _prefix_match(name, OLD_EXPECT)
        if key is None:
            bad.append("표에 없는 순서: %s" % name)
            continue
        if r["stopped"]:
            bad.append("%s(%s %s): 걸음을 다 밟지 못함: %s" % (name, r["client"], r["flags"], r["stopped"]))
        if r["client"] == "new":
            if codes:
                bad.append("%s: 새 규칙에서 어김 %s" % (name, r["kinds"]))
            continue
        flag, want = OLD_EXPECT[key]
        old_seen.add((key, r["flags"]))
        expect = want if r["flags"] == flag else set()
        if codes - {"I8"} != expect:
            bad.append("%s(옛 규칙 %s): 검사 %s(16장 표는 %s)" % (name, r["flags"], sorted(codes), sorted(expect)))
    assert d_seen == len(D_MUTANTS) + len(D_ORDER_ONLY), d_seen
    assert sorted(r_seen) == sorted(R_ORDER_MUTANTS), r_seen
    assert {k for k, _ in old_seen} == set(OLD_EXPECT), sorted(set(OLD_EXPECT) - {k for k, _ in old_seen})
    assert not bad, "\n".join(bad)


def test_걸음_도구가_새_규칙과_1판_규칙에서_표와_같다():
    _need_node()
    for probe, (key, new_value, v1_value) in PROBES.items():
        for rules, want in (("new", new_value), ("v1", v1_value)):
            out = _lines(_node([os.path.join("probes", probe + ".js")], 120, env={"PROBE_RULES": rules}))
            assert out and out[-1][key] is want, (probe, rules, out[-1] if out else None)
    # F13나(w4): 1판 규칙은 B 를 보는 동안 A 의 오류 글이 없고 A 를 다시 고를 때 늦게 뜸. 새 규칙은 다시 연 A 의 상태를 B 를 고른
    # 사이에도 받아 두어 B 를 보는 동안 한 번 뜨고, A 를 다시 골라도 더 뜨지 않음(D1. 수는 again 이 아닌 오류 글을 모두 합친 것)
    w4_new = _lines(_node([os.path.join("probes", "w4_remove_reopen_error.js")], 120, env={"PROBE_RULES": "new"}))[-1]
    w4_v1 = _lines(_node([os.path.join("probes", "w4_remove_reopen_error.js")], 120, env={"PROBE_RULES": "v1"}))[-1]
    assert (w4_v1["whileB"], w4_v1["afterA"]) == (0, 1), w4_v1
    assert (w4_new["whileB"], w4_new["afterA"]) == (1, 1), w4_new


@pytest.mark.skipif(not DEEP, reason="깊은 묶음은 PLANTIMG_SYNC_DEEP=1 일 때만 돕니다.")
def test_깊은_묶음():
    _need_node()
    names = json.loads(_node(["-e", "const S = require('./scenarios.js'); console.log(JSON.stringify({ deep: S.DEEP, deep2: S.DEEP2 }))"], 60))
    items = ["%s@%d" % (n, DEEP_ONE_S) for n in names["deep"]] + ["two:%s@%d" % (n, DEEP_TWO_S) for n in names["deep2"]]
    # 화면 하나는 240초, 화면 둘은 110초까지 돌 수 있으므로 그 시간을 무게로 나눔. 한 node 가 상태를 수백만 개 들 수 있어 기본은 둘만 함께
    weights = {it: (DEEP_ONE_S if not it.startswith("two:") else DEEP_TWO_S) for it in items}
    jobs = _jobs(2)
    total_s = sum(weights.values()) / jobs + 600
    got, took = _run_suite(items, jobs, total_s, weights, ("--max", str(DEEP_MAX_STATES)))
    log = os.environ.get("PLANTIMG_SYNC_DEEP_LOG")
    bad = []
    capped = []
    for it in items:
        key = it.split("@")[0]
        r = got.get(key)
        if r is None:
            bad.append("%s: 결과가 없음" % key)
            continue
        if r["violations"]:
            bad.append("%s: 어김 %s" % (key, r["violations"]))
        if not r["finished"]:
            capped.append("%s(상태 %d, %d초)" % (key, r["states"], r["secs"]))
    # 화면 둘 변종 m1~m5: m3 은 바꿔도 어김 0, 나머지는 어김 ≥ 1. m4 는 화면 둘 탐색기로 잡히지 않는 것이 알려진 변종(miss. 설계 모형도
    # PLAN 18.7 에서 어김 0)이라 알리기만 합니다. 같은 글자 바꿈은 화면 하나 변종 doneClearsAll 이 늘 도는 시험에서 잡습니다.
    mut = _lines(_node(["mutants.js", ",".join(TWO_MUTANTS), "--secs", str(DEEP_TWO_S), "--json"], DEEP_TWO_S * len(TWO_MUTANTS) + 300))
    probe = ("const M = require('./mutants.js'); console.log(JSON.stringify(M.TWO.map((m) => ({ name: m.name, ok: Boolean(m.ok),"
             " miss: Boolean(m.miss), expect: m.expect }))))")
    meta = {m["name"]: m for m in json.loads(_node(["-e", probe], 60))}
    for r in mut:
        m = meta[r["mutant"]]
        total = sum(r["violations"].values())
        if m["miss"]:
            capped.append("%s(잡히지 않는 것이 알려진 변종: 어김 %d, 상태 %d)" % (m["name"], total, r["states"]))
        elif m["ok"]:
            if total:
                bad.append("%s: 괜찮은 변종인데 어김 %s" % (m["name"], r["violations"]))
            if r["stopped"]:
                capped.append("%s(상태 %d, 변종)" % (m["name"], r["states"]))
        elif total < 1:
            bad.append("%s: 어김 0" % m["name"])
        elif not set(r["codes"]) <= set(m["expect"]):
            bad.append("%s: 걸린 검사 %s 가 적어 둔 것 %s 밖임" % (m["name"], r["codes"], m["expect"]))
    if log:
        with open(log, "w", encoding="utf-8") as f:
            for r in list(got.values()) + mut:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("깊은 묶음: 시나리오 %d개, %.0f초, 한도에서 멈춤 %d개" % (len(items), took, len(capped)))
    for c in capped:
        print("  한도에서 멈춤: " + c)
    if capped:
        warnings.warn("깊은 묶음에서 한도에 걸려 멈춘 시나리오 %d개: %s" % (len(capped), ", ".join(capped)))
    assert not bad, "\n".join(bad)
