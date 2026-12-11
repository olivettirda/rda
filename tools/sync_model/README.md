# tools/sync_model — 순서와 무관한 설정 맞추기의 모형과 모든 순서 탐색기

화면 규칙 `plantimg/app/static/sync.js` 를 **그대로** 불러, 사용자 동작·서버 쪽 사건·답이 닿는 차례의 모든 순서를 돌려 봅니다.
규칙 파일의 사본은 두지 않습니다(`tests/unit/test_app_sync_orders.py` 가 경로와 사본 없음을 봅니다). 모두 node 만 있으면 돌고,
브라우저·인터넷은 쓰지 않습니다. 명령은 이 폴더에서 돌립니다.

## 파일

| 파일 | 하는 일 |
|---|---|
| `rules.js` | 규칙 고르기(`load('new' / 'old' / 'v1')`)와 답의 꼴 맞추기. 새 규칙은 `sync.js` 경로(`SYNC_PATH`) 그대로. 변종을 돌릴 때만 환경 변수 `PLANTIMG_SYNC_RULES`(규칙 사본)·`PLANTIMG_SYNC_SERVER`(서버 모형 사본)로 바꿈 |
| `server_rules.js` | 서버 모형. 진짜 `plantimg/app/session.py` 와 차등 시험을 거친 것(`diff_check.js`·`diff_trace.py`, 시험 `tests/unit/test_app_sync_server_model.py`) |
| `explore.js` | 화면 하나 탐색기(너비 우선, 같은 상태는 md5 지문으로 한 번만). 조용한 상태·끝 상태마다 불변식, 끝에서 합류 검사(CF) |
| `explore2.js` | 화면 둘 탐색기(두 창이 같은 서버를 봄) |
| `scenarios.js` | 화면 하나 시나리오(사용자 동작의 몫·서버 쪽 사건의 몫)와 묶음 이름: `QUICK`(21)·`QUICK2`(4)·`DEEP`·`DEEP2`·`MUST_VIOLATE`·`MUST_VIOLATE2` |
| `suite.js` | 묶음을 돌려 시나리오마다 JSON 한 줄을 냄(시험이 읽음) |
| `mutants.js` | 변종: 규칙 파일의 글자 한 군데를 바꾼 사본으로 돌려 탐색기가 잡는지 봄 |
| `replay.js` | 이름 붙은 순서: 알려진 나쁜 순서 15개(`ORDERS`)와 이번에 메운 순서 13개(`D_ORDERS`)를 걸음대로 밟음 |
| `old_rules.js` | 01b85bf 와 그 앞 판의 app.js 규칙을 옮긴 모형(깃발 `OLD`·`PRE_RCK`·`PRE_FUNC2`·`PRE_RC2`·`PRE_RC1`·`PRE_VFUNC`). 탐색기가 알려진 순서를 잡는지 보는 데만 씀 |
| `old_rules_v1.js` | 설계 1판의 규칙. 걸음 도구의 비교에만 씀 |
| `probes/` | 걸음 도구. `drive.js`(손으로 한 걸음씩 밟는 틀) + `a1`(F2)·`z4`(F3)·`c8`(F9가)·`w4`(F13나·D1). `PROBE_RULES=new|v1|old` |
| `diff_check.js`·`diff_trace.py` | 서버 모형과 진짜 Session 의 차등 시험 |
| `wiring.js` | 배선 시험: `app.js` 의 해석기 함수(runSync·syncExec·실행기·selectImage·onListAnswer 등)를 글 그대로 떼어 가짜 화면·모형 서버와 함께 21경우 + D4·D5·D6 + F9라(축척 작업이 도는 동안의 내보내기 막힘 글)를 밟음. 옛 배선 흉내(two-gates·dedupe·unsentOnly)는 `app.js` 의 글을, 규칙 변종은 `sync.js` 의 글을 바꿔 만듦(시험 `tests/unit/test_app_sync_wiring.py`) |

## 자주 쓰는 명령

```
node explore.js c10-bad-value-error                 # 시나리오 하나(끝까지). --secs 20 으로 시간 한도, --show 2 로 어김의 예 둘
node explore.js all --secs 60                       # 화면 하나 시나리오 전부
node explore2.js x9-lost-twice --secs 110           # 화면 둘
node suite.js quick                                 # 빠른 묶음(화면 하나 21개)을 JSON 줄로. quick2·deep·deep2·must·must2, 또는 이름,이름@초
node mutants.js all --secs 20 --auto                # 변종 전부(slow 인 것만 어김 하나에서 멈춤). --json, --trace
node replay.js [이름 일부] [--steps] [--json]       # 이름 붙은 순서(옛 규칙·새 규칙)와 D 순서
PROBE_RULES=v1 node probes/a1_undo_before_seen.js -v
node wiring.js [-v 경우 이름 앞부분] [--json]      # 배선 시험(app.js 에서 뗀 해석기). -v 로 그 경우의 걸음을 찍음
```

## 검사(불변식)

조용한 상태(그 사진에 도는 작업·가는 요청·0.5초 기다림·할 일 있는 5초 물음이 없음)와 끝 상태에서 봅니다. 이름의 앞 낱말이
검사 이름입니다(시험은 앞 낱말로 견줌).

- I1·I1s·I1f·I1r: 서버에 적용된(또는 오류로 버려진) 변경이 보낼 설정(overlay)으로 남지 않음
- I2·I2s·I2n: 서버가 받지 않은 변경을 말없이 버리지 않음, 더 새 요청이 실어 간 변경을 거절 때 되돌리지 않음
- I3·I3b·I3v·I3d·I3o·I3L·I3e: 화면의 설정·판 번호·보이는 사진 상태가 서버 + 받지 않은 변경과 맞음, 같은 rev 의 먼저 물은 답이 보이지
  않음(D6), 읽히지 않은 사진을 다시 읽음, 읽기 실패한 사진을 보는 사진으로 두지 않음(D8)
- I4·I4w: 도는 표시가 서버와 맞음, 0.5초 뒤 보내기로 한 값이 남지 않음(D4)
- I5·I5b·I5c·I5k·I5r·I5w·I5x: 오류 글이 알릴 것만, 한 번, 사용자가 볼 틈을 두고 뜸(D1: I5r). I5x(화면 둘)는 내 요청도 없고 기다림을
  본 적도 없는 작업의 오류 글을 어김으로 보되, 그 작업이 오류로 끝나기 전부터 사용자가 그 사진을 줄곧 보고 있었으면 알려도 됨(D7)
- I6: 내보내기가 누름마다 한 번 끝나고, 내 분석이 기다리는 중에 내보내지 않음
- I7: 다른 열기(빼기 전)에 보낸 요청이 다시 연 사진에 받아들여지지 않음(D5)
- I8·I9: 끝남 알림이 작업마다 한 번, 목록에서 빠진 사진이 남지 않음
- ACC·ACC2: 서버가 받아들인 설정이 보낼 때의 화면과 같음
- CF(합류, D7): 사용자 동작과 서버 쪽 사건의 차례가 같으면 답이 닿는 차례가 달라도 끝 상태의 보이는 것이 같음

사용자 동작의 이름에는 그때 보이던 것이 붙습니다(`[오류 글 보임: …]`, `[이어 내보내기 기다림]`, `[축척 오류 글 보임]`). 다른 것을
보고 한 동작은 합류 검사에서 다른 동작으로 칩니다.

## 상설 시험(`tests/unit/test_app_sync_orders.py`)

| 묶음 | 내용 | 한도 |
|---|---|---|
| 빠른 묶음(늘) | `QUICK` 21개 + `QUICK2` 4개: 어김 0, 끝까지 돎, 상태 수 ≥ 하한(처음 잰 수의 90 %) | 시나리오 20초(c10 만 40초), 묶음 90초. node 를 셋까지 함께 띄움(`PLANTIMG_SYNC_JOBS`) |
| 어김이 나와야 하는 한도(늘) | k2-toggle-other·x7-two-windows-notick → I3o | - |
| 변종(늘) | PLAN 18.3 의 17개, D1~D8 을 되돌린 13개(시나리오와 이름 붙은 순서 모두에서) | 변종 하나 20초, 묶음마다 120초 |
| 이름 붙은 순서·걸음 도구(늘) | 새 규칙 어김 0, 옛 규칙은 PLAN 16장 표대로 | - |
| 깊은 묶음(`PLANTIMG_SYNC_DEEP=1`) | `DEEP`(화면 하나 나머지 전부)·`DEEP2`(화면 둘 x·y·z)·변종 m1~m5(m3 은 어김 0, m4 는 화면 둘로 잡히지 않는 것이 알려진 변종이라 알리기만) | 화면 하나 240초, 화면 둘 110초, 상태 150만. node 둘(`PLANTIMG_SYNC_JOBS`). 한도에서 멈춘 것은 경고로 알림. `PLANTIMG_SYNC_DEEP_LOG=파일` 로 결과를 JSON 줄로 |

변종(`mutants.js`)마다 적어 둔 것: `find`(규칙 파일에 꼭 한 번 있어야 함. 아니면 변종을 만들지 않고 실패), `replace`, `scenario`,
`expect`(20초 한도로 멈추지 않고 돌려 잰 걸린 검사), `slow`(그렇게 돌리면 20초에 걸림 → 시험은 어김 하나에서 멈추게 돌리고
걸린 검사가 `expect` 안에 있는지 봄), D 항목은 `expectOrder`(이름 붙은 순서에서 걸린 검사).

배선 시험(`tests/unit/test_app_sync_wiring.py`, 늘 돎): `wiring.js` 의 29경우가 모두 맞음(30초 한도), 흉내·변종의 찾는 글이 꼭 한 번, `adoptInfo` 를 부르는 곳은 view 실행기 하나 등 정적 단언.

## 규칙을 고친 뒤

1. `node --check ../../plantimg/app/static/sync.js`
2. `python -m pytest tests/unit/test_app_sync_rules.py tests/unit/test_app_sync_orders.py tests/unit/test_app_sync_wiring.py -q`(저장소 맨 위에서)
3. 변종의 `find` 글자가 바뀌었으면 `mutants.js` 를 같이 고침(시험이 알려 줌). 걸린 검사가 바뀌었으면 `node mutants.js 이름 --secs 20
   --json` 으로 다시 재어 `expect` 를 고치고 까닭을 적음
4. 상태 수가 하한 아래로 줄었으면 검사·사건이 헐거워진 것인지 먼저 찾음. 늘거나 줄어든 까닭이 맞으면 다시 재어 하한(90 %)을 고침
5. 큰 고침 뒤에는 `PLANTIMG_SYNC_DEEP=1` 로 깊은 묶음을 한 번 돌림(한 시간 넘게 걸림)
