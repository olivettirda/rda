# tools/sync_model — 순서와 무관한 설정 맞추기의 모형과 모든 순서 탐색기

화면 규칙 `plantimg/app/static/sync.js` 를 **그대로** 불러, 사용자 동작·서버 쪽 사건·답이 닿는 차례의 모든 순서를 돌려 봅니다.
규칙 파일의 사본은 두지 않습니다(`tests/unit/test_app_sync_orders.py` 가 경로와 사본 없음을 봅니다). 모두 node 만 있으면 돌고,
브라우저·인터넷은 쓰지 않습니다. 명령은 이 폴더에서 돌립니다.

## 파일

| 파일 | 하는 일 |
|---|---|
| `rules.js` | 규칙 고르기(`load('new' / 'old' / 'v1')`)와 답의 꼴 맞추기. 새 규칙은 `sync.js` 경로(`SYNC_PATH`) 그대로. 변종을 돌릴 때만 환경 변수 `PLANTIMG_SYNC_RULES`(규칙 사본)·`PLANTIMG_SYNC_SERVER`(서버 모형 사본)로 바꿈 |
| `server_rules.js` | 서버 모형. 진짜 `plantimg/app/session.py` 와 차등 시험을 거친 것(`diff_check.js`·`diff_trace.py`, 시험 `tests/unit/test_app_sync_server_model.py`). 사진 정보에 되돌리기·다시 하기가 있는지(`history.can_undo`·`can_redo`)도 냅니다(규칙이 줄에 둔 되돌리기를 보낼 때 봄. 재수정 1차 func-3 에서 보태고 차등 시험도 이 값을 견줌) |
| `explore.js` | 화면 하나 탐색기(너비 우선, 같은 상태는 md5 지문으로 한 번만). 조용한 상태·끝 상태마다 불변식, 끝에서 합류 검사(CF) |
| `explore2.js` | 화면 둘 탐색기(두 창이 같은 서버를 봄) |
| `scenarios.js` | 화면 하나 시나리오(사용자 동작의 몫·서버 쪽 사건의 몫)와 묶음 이름: `QUICK`(51)·`QUICK2`(4)·`DEEP`·`DEEP2`·`MUST_VIOLATE`·`MUST_VIOLATE2` |
| `suite.js` | 묶음을 돌려 시나리오마다 JSON 한 줄을 냄(시험이 읽음) |
| `pairs.js` | 짝 시험(재수정 3차, 재수정 4차·5차 R3-08 에서 넓힘): 사용자 동작 열일곱(재수정 5차에 '다른 창이 사진 빼기')의 (앞, 뒤) 짝 1,686 개(재수정 4차 1,395)를 같은 사진·다른 사진(사건 짝 포함), 세 시작(조용함·분석 중·줄 명령이 가는 중 `line`)으로 나눠 시나리오로 만들고, Ctrl+S 가 든 시나리오마다 내보내기 요청이 가는 동안의 차례도 보는 판(`+flight`)을 더해 시나리오 1,041 개(같은 시나리오는 한 번). 재수정 5차: 다른 사진 갈래의 다른 창 사건이 옮겨 간 사진 B 에서 일어나는 판(`+onB` 72), 세 동작 꼴(`t3-` 87), 끊김이 편집·되돌리기·다시 하기·빼기·내보내기 요청에도(`loseAll`), 빼기 뒤의 다른 사진 갈래. 시나리오 1,329 개. 일꾼 여럿(`--jobs`)으로 탐색기를 돌려 불변식과 합류를 봄. 시나리오마다 60,000 상태 한도(시험 `tests/unit/test_app_sync_pairs.py`) |
| `mutants.js` | 변종: 규칙 파일의 글자 한 군데를 바꾼 사본으로 돌려 탐색기가 잡는지 봄(설계·D 항목 31개, 재수정 1차·2차의 R 항목 14개, 재수정 3차의 R3 항목 9개, 화면 둘 5개) |
| `replay.js` | 이름 붙은 순서: 알려진 나쁜 순서 15개(`ORDERS`), 메운 순서 14개(`D_ORDERS`), 재수정 1차·2차에서 찾은 순서 13개(`R_ORDERS`)를 걸음대로 밟음 |
| `old_rules.js` | 01b85bf 와 그 앞 판의 app.js 규칙을 옮긴 모형(깃발 `OLD`·`PRE_RCK`·`PRE_FUNC2`·`PRE_RC2`·`PRE_RC1`·`PRE_VFUNC`). 탐색기가 알려진 순서를 잡는지 보는 데만 씀 |
| `old_rules_v1.js` | 설계 1판의 규칙. 걸음 도구의 비교에만 씀 |
| `probes/` | 걸음 도구. `drive.js`(손으로 한 걸음씩 밟는 틀) + `a1`(F2)·`z4`(F3)·`c8`(F9가)·`w4`(F13나·D1). `PROBE_RULES=new|v1|old` |
| `diff_check.js`·`diff_trace.py` | 서버 모형과 진짜 Session 의 차등 시험 |
| `wiring.js` | 배선 시험: `app.js` 의 해석기 함수(runSync·syncExec·실행기·selectImage·onListAnswer 등)를 글 그대로 떼어 가짜 화면·모형 서버와 함께 52경우(21경우 + D4·D5·D6 + F9라(축척 작업이 도는 동안의 내보내기 막힘 글) + 재수정 1차의 F12 둘 + 재수정 2차의 R1-01·R1-06·R1-03·R1-04 여덟 + 재수정 3차의 R2-01~R2-07 열셋 등)를 밟음. 옛 배선 흉내(two-gates·dedupe·unsentOnly)는 `app.js` 의 글을, 규칙 변종은 `sync.js` 의 글을 바꿔 만듦(시험 `tests/unit/test_app_sync_wiring.py`) |

## 자주 쓰는 명령

```
node explore.js c10-bad-value-error                 # 시나리오 하나(끝까지). --secs 20 으로 시간 한도, --show 2 로 어김의 예 둘
node explore.js all --secs 60                       # 화면 하나 시나리오 전부
node explore2.js x9-lost-twice --secs 110           # 화면 둘
node suite.js quick                                 # 빠른 묶음(화면 하나 51개)을 JSON 줄로. quick2·deep·deep2·must·must2, 또는 이름,이름@초
node mutants.js all --secs 20 --auto                # 변종 전부(slow 인 것만 어김 하나에서 멈춤). --json, --trace
node replay.js [이름 일부] [--steps] [--json]       # 이름 붙은 순서(옛 규칙·새 규칙)와 D 순서
node pairs.js --jobs 4                              # 짝 시험 전부(약 4분). --list 로 짝·시나리오만, --only 이름 으로 하나, --json 파일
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
- I3n(재수정 1차 func-5): 고른 사진의 읽기 답을 끊김에 잃은 뒤 연결이 돌아와도 보는 사진이 빈 채 남지 않음
- I3q(재수정 1차 func-3): 앞 요청이 도는 동안 누른 되돌리기·다시 하기·축척을 말없이 버리지 않음(사용자 걸음에서 봄), 줄에 둔 명령이
  쉬는 상태에 남지 않음, 줄에서 빠진 명령은 보냈거나(그 걸음의 http 명령으로 셈) 사진이 목록에서 빠졌거나 막힘이 풀린 때 되돌릴(다시 할)
  것이 없을 때만임(`checkQueue`: 걸음마다 앞 줄과 지금 줄을 사진·종류별로 셈. 사진을 옮길 때 버리면 여기서 걸림). 재수정 2차 R1-06 부터
  물체 빼기(`edit`)도 줄에 들고, 보낼 때 분석이 바뀌어 알림('edit-stale')과 함께 버린 것은 말없이 버린 것이 아님. 분석·축척이 도는
  동안 누른 빼기를 받지 않는 것은 I3q 로 치지 않음(예전 그대로 받지 않는 동작). 재수정 3차(R3-01)부터는 그 빼기도 줄에 들므로 말없이
  버리면 I3q 입니다. 목록에서 빼기도 줄 명령으로 셈
- I3a(재수정 3차 R2-03): 화면에 넘긴 사진 상태(view 명령의 장)가 규칙이 든 장과 같은 물건이 아님(같으면 화면이 그 장을 고칠 때 규칙의
  판 번호·되돌리기 기록이 함께 바뀜)
- I3h(재수정 3차 R2-04): 되돌릴(다시 할) 것이 없다고 받은 사진에 되돌리기·다시 하기를 보내지 않음
- I3k(재수정 2차 R1-04·R1-06): 다른 창이 없는 시나리오에서, 보낼 때 이미 서버보다 옛 판 번호를 실은(앞 요청의 사진 상태가 아직 닿지
  않은) 이 화면의 축척·편집 요청이 409 `version_conflict` 로 거절되어 글이 뜨지 않음(판 번호를 바꾼 것은 이 화면의 앞 요청뿐이므로
  답이 늦게 닿은 탓). 보낸 뒤 서버에 닿기 전에 다른 요청이 먼저 닿은 것(서버 쪽 차례가 다름)은 세지 않음(`staleAtSend`)
- I4·I4w: 도는 표시가 서버와 맞음, 0.5초 뒤 보내기로 한 값이 남지 않음(D4)
- I5a(재수정 1차 func-6): 보낸 뒤 떠났던 사진과 보지 않는 사진의 요청 거절 글을 띄우지 않음
- I5·I5b·I5c·I5k·I5r·I5w·I5x: 오류 글이 알릴 것만, 한 번, 사용자가 볼 틈을 두고 뜸(D1: I5r). I5x(화면 둘)는 내 요청도 없고 기다림을
  본 적도 없는 작업의 오류 글을 어김으로 보되, 그 작업이 오류로 끝나기 전부터 사용자가 그 사진을 줄곧 보고 있었으면 알려도 됨(D7)
- I6·I6q: 내보내기가 누름마다 한 번 끝나고, 내 분석이 기다리는 중에 내보내지 않음. 걸어 둔 이어 내보내기를 그만둘 때는 글
  ('export-chain')이 남음(그 사진이 목록에서 빠졌을 때만 말없이 거둬도 됨. 재수정 1차 func-2)
- I6u(재수정 2차 R1-02): 줄에 둔 사용자 명령이 남았는데 내보내지 않음(어느 사진의 줄이든. 그 명령이 [내보내기] 앞에 보내졌을 때와
  내보낸 설정이 달라짐). I6 의 '누른 뒤 내 작업이 오류로 끝나면 내보내지 않음'은 그 사진의 분석을 기다린 이어 내보내기에만 봄(다른
  사진의 줄을 기다린 것(`exportAfter.other`)은 그 사진의 오류 뒤에 누른 것과 끝이 같게 내보내야 하므로 합류 검사 CF 가 봄. q4d)
- I6s(재수정 3차 R2-02): 내보낸 사진 묶음이 [내보내기]를 누를 때 목록에 있던 사진과 같음(누를 때 이미 빼는 요청이 가던 사진은 빠져도 됨),
  내가 뺀 사진 때문에 누른 내보내기가 사라지지 않음. 내보낸 묶음은 끝 상태 비교(`visKey`)에도 듦
- I6t(재수정 3차 R2-05): '분석이 끝나면 이어서 내보냅니다'는 그 사진에 분석(서버의 작업·가는 분석 요청)이 있을 때만, '앞서 누른 작업이
  끝나면…'은 화면이 아는 분석이 없을 때만 띄움
- I6e(재수정 1차 func-7): 분석 오류 글이 보이는 채로 처음 누른 내보내기가 나가지 않음(이어 내보내기가 그 오류로 그만둘 때와 끝이 같게)
- I6r(재수정 4차): 앞 [내보내기]의 울타리(누른 때~그 요청의 답) 동안 다시 누른 [내보내기]는 받지 않는다는 글('export-again')만 띄우고
  아무것도 바꾸지 않음
- I9e(재수정 4차 R3-01·R3-02·R3-05): [내보내기]를 누른 뒤에 누른 바꾸는 입력이 그 내보내기보다 먼저 서버에 닿지 않음(사용자 걸음마다
  `_s` 도장을 붙이고 서버에 닿는 차례와 견줌)
- I9s(재수정 4차 R3-03): 같은 사진에서 앞서 누른 줄 명령보다 뒤에 누른 변경(분석 요청 포함)이 먼저 서버에 닿지 않음
- I3f(재수정 4차 R3-06): 줄에 섰던 명령이 누를 때 보지 못한 다른 창의 변경 위에서 받아들여지지 않음(누를 때의 판 `_o` 도장)
- I4r(재수정 4차 R3-04): 목록에서 빼기를 누른 뒤 그 사진의 0.5초 기다림이 남지 않음
- I-lock(재수정 5차 R4-01·R4-03·R4-04): 내보내기 잠금 동안(규칙의 `fencedOf`) 누른 바꾸는 입력(설정·숫자·[분석]·축척·편집·되돌리기·
  다시 하기·목록 빼기)은 받지 않는다는 글('export-locked')을 띄우고 요청·줄·상태를 바꾸지 않음. 잠기지 않았는데 그 글을 띄우면 어김.
  잠긴 동안 누른 사용자 걸음의 이름에는 ' (잠김)' 이 붙어 합류 검사에서 다른 동작으로 칩니다(화면이 잠금을 보이므로). 고치기 전 규칙
  (글 'export-locked' 가 없는 sync.js)에서는 이 검사와 꼬리표를 쓰지 않습니다(`LOCK_SHOWN`)
- I4g(재수정 5차 R4-06): 다른 창이 목록에서 뺀 사진에 보낸 분석·축척·편집·되돌리기·다시 하기의 404 `not_found_image` 답으로 오류 글을 띄우지 않음
- I6u(재수정 5차에 넓힘): 줄에 둔 사용자 명령이 남은 채 내보내지 않음. 재수정 4차의 '울타리가 미룬 명령'(`q.after`) 면제는 없앰(미룸이 없어짐)
- I7: 다른 열기(빼기 전)에 보낸 요청이 다시 연 사진에 받아들여지지 않음(D5)
- I8·I9: 끝남 알림이 작업마다 한 번, 목록에서 빠진 사진이 남지 않음
- ACC·ACC2: 서버가 받아들인 설정이 보낼 때의 화면과 같음(재수정 4차: 줄에 섰다 나간 분석은 누를 때의 화면과 견줌. `noteAnaShown`)
- CF(합류, D7): 사용자 동작과 서버 쪽 사건의 차례가 같으면 답이 닿는 차례가 달라도 끝 상태의 보이는 것이 같음. 재수정 4차부터 끝 상태에
  사진마다 내보낸 내용(설정·축척·뺀 물체·판)이 듦. 다른 창이 바꾼 사진의 내용은 가림(두 창이 서버에 닿는 차례는 순서 문제가 아님.
  사용자 결정 2026-12-11. 내보낸 사진 묶음은 견줌). 재수정 5차: 다른 창이 목록에서 뺀 사진은 묶음에 들었는지도 견주지 않음(그 빼기와
  내보내기 요청 가운데 어느 것이 서버에 먼저 닿는지로 정해짐), 끝 상태에 사진마다 서버의 되돌리기·다시 하기 기록 수(`hist`)가 듦,
  목록 표시(`list`)는 지금 사진만 견줌(목록 표시는 목록 답으로 그림), 읽기만 하는 요청(사진 정보 물음)이 서버에 닿는 걸음도 자유로운
  걸음(`FREE`), 줄 명령의 걸음 이름에서 판 번호를 뺌(서버가 P1 로 창마다 판정하므로 같은 누름이 같은 이름)

내보내기는 보통 나가는 걸음에 서버에 닿고 답합니다(합류가 '내보냄/그만둠' 길을 견줌). 시나리오에 `exportFlight: true` 를 주면(u 시나리오
일부와 짝의 `+flight` 판) 요청이 가는 중·서버에 닿음·답을 받음 세 걸음으로 나눠 그 사이에 누른 것의 차례를 봅니다(`FLIGHT`).
모형의 다른 창 축척 요청은 화면 이름(`client: 'w2'`)을 싣습니다(실제 화면과 같음. 없으면 규칙이 그 작업을 내 것으로 셈).

사용자 동작의 이름에는 그때 보이던 것이 붙습니다(`[오류 글 보임: …]`, `[이어 내보내기 기다림]`, `[축척 오류 글 보임]`). 다른 것을
보고 한 동작은 합류 검사에서 다른 동작으로 칩니다.

### 재수정 6차(2026-12-13)에 바뀐 검사와 모형

내보내기 잠금·울타리·이어 내보내기를 없애고 누를 때마다 서버에 예약을 보내게 되어(PLAN 24.8 의 51~58), 위 검사 가운데 잠금에 걸린 것을
바꿨습니다.

- I-lock·I6r·잠김 꼬리표(' (잠김)')는 없앴습니다(잠금이 없음). 고치기 전 규칙(잠금 글 'export-locked'·'export-again' 이 있는 sync.js)을
  돌릴 때는 아래 I6k 가 그 갈래를 봅니다.
- I6k(새): 규칙이 입력을 받지 않았는데(잠금 거절, 또는 화면이 [내보내기]를 스스로 막은 'export-chain' 거절·'export-unsent'), 가던 답과
  서버 쪽 사건만 먼저 다 닿게 한 상태(`settleAnswers`: 사용자·다른 창이 아닌 사건을 몫을 쓰지 않는 것부터 밟음)에서는 같은 이름의
  사용자 동작을 받으면 어김. 받음·거절로 서버 사건이 달라져 합류(CF)가 한 묶음으로 보지 못하는 갈래를 잡습니다(R5-01·R5-04).
- I6d(새): 한 작업 오류가 내보내기를 두 번 막으면 어김(서버의 `export_chain` 과 화면이 막은 'export-chain' 거절을 `noteBlock` 으로 셈).
- I6e(바꿈): 내 작업의 오류 글이 보이는 채로 누른 [내보내기]는 쉬는 끝 상태까지 그 오류가 어느 예약이든 한 번은 막았어야 합니다
  (`needBlock`). 누르기 전에 보낸 내 더 새 분석이 돌고 있었거나(seqs) 그 오류 뒤에 그 사진의 분석이 끝났으면 바라지 않습니다(서버가
  그 결과를 내보냄). 요청 거절 글·남의 작업 오류 글은 예전처럼 누를 때 바로 봅니다.
- 모형: 내보내기는 예약(서버에 닿은 때가 누른 때) → 답 → 화면이 작업의 끝을 받음(`expoll`, 'export_chain' 이면 규칙에 chain 사건)의
  걸음이고, 줄을 기다리는 사진은 `cap` 요청으로 정합니다. 서버 모형은 창마다 보낸 차례(`cseq`, `inOrder`)로 처리하므로 새 화면의 바꾸는
  요청은 보낸 차례로 닿습니다(옛 화면은 cseq 를 싣지 않음). 사진 정보 물음은 서버에 창을 알립니다(`register`, R5-02).
- 시나리오 꼴 `resume`: 서버가 A 를 이미 읽어 둔 채 시작하고 화면은 사진 정보 물음만 합니다(아무것도 누르지 않은 새 창. z3).
- `explore2.js`(화면 둘)도 같은 예약·cap·작업 끝·창마다 차례로 봅니다(예전 I6 '기다리는 중인데 내보냄'은 예약 모형에서 어김이 아님).
- `replay.js`: 창마다 차례 때문에 밟을 수 없는 걸음에서는 `창마다 차례(cseq)라 생기지 않는 걸음: …` 으로 멈춥니다(HELD. 시험은 이 멈춤을
  받아들임). 짝 순서는 적은 걸음 뒤에 서버 쪽 사건만 남으면 끝까지 밟습니다.
- `mutants.js`: 변종이 서버 모형도 함께 바꿀 수 있습니다(`serverEdits`). 같은 뜻이 된 변종은 `ok: true`(어김 0 이어야 함).
- `pairs.js`(R5-05): 시나리오마다 `capped`(상태 수 한도)와 `timeCapped`(시간 한도)를 나눠 셉니다. 짝 시험은 `--secs 90` 으로 돌려
  시간 한도에 걸린 시나리오가 0 이어야 하고, 상태 수 한도에 걸린 수만 상한과 견줍니다.
- 합류 검사(CF)의 거름을 뺐습니다(`visKey`). 재수정 4·5차는 다른 창이 바꾼 사진의 내보낸 내용과 다른 창이 뺀 사진이 내보낸 묶음에
  들었는지를 견주지 않았습니다('두 창의 요청이 서버에 닿는 차례'라서). 그러나 합류 검사는 정해진 걸음(사용자 동작·서버가 받음·작업
  끝·다른 창 사건)의 차례가 같은 길끼리만 견주므로 그 까닭으로 갈리는 길은 애초에 한 묶음이 아니고, 거름은 같은 서버 차례 안에서
  답의 차례로만 갈린 차이를 숨기고 있었습니다. 빼자 짝 t3-scale-export+other1 에서 CF 7 이 드러났고 아래 `settleCaps` 로 고쳤습니다.
- 서버 모형 `settleCaps(S, img, client)`(PLAN 24.8 의 59, `session._settle_caps`): 남(이름이 다르거나 없는 요청, 빼기는 모두)의 바꿈이
  서버에 닿으면 그 사진의 cap 을 기다리던 예약을 바꿈 직전 내용으로 먼저 정합니다(`settleCap`. `exportCapture` 도 같은 함수). 부르는
  곳: 분석 요청·축척(바로 바꿈)·폴더 적용 대상·편집·되돌리기·다시 하기·목록에서 빼기. 자기 명령은 사진마다 한 줄이라 cap 앞에 닿는
  것이 누르기 전 명령이므로 정하지 않습니다.

### 재수정 7차(2026-12-13~18)에 바뀐 검사와 모형

화면이 바꾸는 요청을 누를 때 보내고 서버가 창마다 차례로 판정하게 되어(PLAN 24.8 의 60~68, 24.18) 모형과 검사를 바꿨습니다.

- 규칙의 줄(`st.queue`)은 늘 비어 있습니다(I3q 가 쉬는 상태마다 봄). 줄을 전제로 한 변종은 같은 뜻(`ok`)이 되거나 은퇴했습니다(아래 변종 절).
- 서버 모형(`server_rules.js`): 아는 창의 분석 요청은 판 번호를 보지 않음(`knownV`), 편집의 `aid` 와 409 `edit_stale`, 분석이 도는
  동안의 편집·되돌리기·빼기·폴더 적용은 409 `busy`, 예약의 `seqs` 가운데 받아들여지지 않은 요청은 cap 없이 바로 정함, 내 요청 거절이
  내보내기를 한 번 막음(`unseenReject`), 분석 요청의 `marks` 와 다시 얹지 않음(`dropResent`·`sync_retry`).
- 검사: I6w(새. 쉬는 상태에 내 예약이 끝나지 않은 채 남음), I9a(새. 누를 때 보던 표와 다른 분석 위에서 물체 빼기를 받음), I3h 는
  '기다리는 답이 없을 때 보낸 것'만(기다리는 동안 누른 되돌리기는 보내고 서버가 정함), I6e 에 서버가 적는 요청 거절을 넣음, 물체 빼기
  동작의 이름에 보던 표를 넣음.
- 짝 생성기(`pairs.js`, R6-05): 동작에 [같은 폴더에 적용](`folder`. 그 시나리오는 B 도 분석했고 축척이 A 와 다름. 348 개), 곧바로 닿음
  판 `+prompt`(1,314 개: 보낸 요청이 그 걸음에 서버에 닿아, 합류 검사가 사용자 동작·다른 창·작업 끝·끊김의 차례가 같은 길을 견줌.
  예전 합류 검사는 서버 쪽 사건 차례가 같은 길만 견줘 화면이 요청을 답까지 미뤄 서버 차례가 바뀐 길을 견주지 않았음), 끊김 둘의
  세 동작 꼴(`+lose2`). 짝 1,896·시나리오 2,835.
- 잰 값(2026-12-18, 일꾼 4, `--secs 90`): 어김 0, 합류에서 끝이 다른 차례 0, 상태 14,204,199, 상태 수 한도에 걸린 것 85, 시간 한도 0,
  734초. 시험의 상한은 87, 하한은 상태 합의 90 %, 시간 한도 1,100초입니다(`tests/unit/test_app_sync_pairs.py`).
- 보지 못하는 것(PLAN 24.9 의 41): 합류 검사의 '보이는 끝'(`visKey`)에는 사진 분석 오류 글·내보내기 오류 글·내보내기 알림만 있습니다.
  편집·축척·목록에서 빼기의 오류 글 자리는 해석기(`app.js`)가 답을 받을 때 띄우고 지우므로 모형에 없고, 탐색기·짝 시험은 그 글이
  답 차례에 따라 남거나 지워지는 꼴을 보지 못합니다. 그 세 자리는 규칙 시험(`slotStep` 의 모든 끼움)과 배선 시험 아홉 경우가 봅니다.
- `lost_by_job.js`: 작업 오류로 버려진 변경의 범위(`low` 보다 크고 `lost` 이하)를 손으로 밟아 보는 도구(24.8 의 67 을 고칠 때 씀).

재수정 7차의 변종(`test_재수정_7차에서_고친_줄을_되돌린_변종이_그_지적의_시나리오에서_잡힌다`, R7 열 개):

| 변종 | 지적 | 시나리오 | 걸린 검사 | 되돌린 것 |
|---|---|---|---|---|
| `R7-cmdQueue` | R6-03(W12)·R6-01 | `r7-w12-edit-scale-export-other` | CF·I6u | 앞 답을 기다리는 동안의 명령을 다시 줄에 둠 |
| `R7-removeQueue` | R6-01(W8) | `r7-w8-edit-switch-remove-export` | CF·I6u | 목록에서 빼기를 다시 줄에 둠 |
| `R7-capsBack` | R6-04(W5) | `r7-w5b-scale-export-lose2` | I6·I6w | 예약이 다시 cap 을 기다림 |
| `R7-noAid` | R6-02·R6-03 의 빼기 갈래 | `t6-toggle-edit` | I9a | 화면이 편집에 보던 분석 번호를 싣지 않음 |
| `R7-srvNoAid` | 같음 | `t6-toggle-edit` | I9a | 서버가 `aid` 를 견주지 않음 |
| `R7-srvNoReject` | func-7(서버로 옮김) | `r7b-bad-export-twice` | I6e | 서버가 요청 거절로 내보내기를 막지 않음 |
| `R7-srvResend` | +prompt | `r7-c1-toggle-undo-number` | CF | 서버가 이미 실어 간 변경을 다시 얹음 |
| `R7-srvNoRetry` | +prompt(분석 전 사진) | `r7-c4-unanalyzed-toggle-analyze-err` | ACC·I2 | 분석 전 사진의 작업 오류로 버려진 변경을 다시 얹지 않음 |
| `R7-coversResent` | +prompt(작업 오류) | `r7-c2-toggle-number-err` | CF·I2 | 화면이 옛 번호를 다시 실은 것으로도 오류를 덮음 |
| `R7-noLow` | 작업 오류의 버려진 범위 | `r7-c5-number-toggle2-err` | CF | 버려진 범위의 아래 끝(`low`)을 보지 않음 |

은퇴(바꿀 글자가 없어짐): `R-exportIgnoresQueue`·`R3-noPre`(예약의 `hold` 가 없어짐. 앞 것의 이름 붙은 순서는 그대로 돎). 같은 뜻(`ok`)이
된 것: `D7-noAgain`, `R-lostScaleDrops`, `R-queueNoDrain`, `R-queueSwitchDrop`, `R4-anaNoLine`, `R5-leaveNotAway`, `R6-noSettleCaps`.
걸린 검사가 바뀐 것: `noCover`(r7-c6, CF), `D1-noReopenInfo`(CF·I5r), `D3-rejectNow`(CF·I6e), `R6-noInOrder`(I9e·I9s),
`R-errorExportFirst`(f3b, I6e), `R5-P1off`(I3u), `D7-revertApplied`(아는 창 판정도 함께 끔). 변종은 화면 하나 71, 화면 둘 5 입니다.

배선(`wiring.js`)은 76 경우입니다(재수정 6차 67). 재수정 7차에 더한 아홉은 오류 글 자리(PLAN 24.8 의 68)의 편집·축척·빼기 자리마다 두
차례와 흉내(`editLateClear`·`scaleLateShow`·`removeLateShow`: 고친 줄을 되돌리면 늦게 닿는 차례에서 다른 끝)입니다. 가짜 `request` 가
보낸 차례(`cseq`)를 매기고, `slotReply`·`slotWipe` 를 진짜로 떼어 씁니다.

## 상설 시험(`tests/unit/test_app_sync_orders.py`)

| 묶음 | 내용 | 한도 |
|---|---|---|
| 빠른 묶음(늘) | `QUICK` 74개(재수정 1차의 r·q 13개, 재수정 2차의 q4 넷, 재수정 3차의 t 13개, 재수정 4차의 u 12개, 재수정 5차의 n 11개 포함) + `QUICK2` 4개: 어김 0, 끝까지 돎, 상태 수 ≥ 하한(처음 잰 수의 90 %) | 시나리오 20초(c10 과 화면 둘 m3·y7 은 40초), 묶음 90초. node 를 셋까지 함께 띄움(`PLANTIMG_SYNC_JOBS`) |
| 어김이 나와야 하는 한도(늘) | k2-toggle-other·x7-two-windows-notick → I3o | - |
| 변종(늘) | PLAN 18.3 의 17개, D1~D8 을 되돌린 14개(시나리오와 이름 붙은 순서 모두에서), 재수정 1차·2차의 R 14개(시나리오에서. R-editNoSettle 밖의 13개는 이름 붙은 순서 `R_ORDERS` 에서도), 재수정 3차의 R3 9개(짝 시험과 같은 한도의 t·u 시나리오에서. 묶음 90초), 재수정 4차의 R4 6개(u 시나리오와 r7 에서. 묶음 90초), 재수정 5차의 R5 7개(n·u 시나리오에서. 묶음 90초) | 변종 하나 20초(`secs` 를 적은 것은 그 값), 묶음마다 120초 |
| 이름 붙은 순서·걸음 도구(늘) | 새 규칙 어김 0, 옛 규칙은 PLAN 16장 표대로 | - |
| 깊은 묶음(`PLANTIMG_SYNC_DEEP=1`) | `DEEP`(화면 하나 나머지 전부)·`DEEP2`(화면 둘 x·y·z)·변종 m1~m5(m3 은 어김 0, m4 는 화면 둘로 잡히지 않는 것이 알려진 변종이라 알리기만) | 화면 하나 240초, 화면 둘 110초, 상태 150만. node 둘(`PLANTIMG_SYNC_JOBS`). 한도에서 멈춘 것은 경고로 알림. `PLANTIMG_SYNC_DEEP_LOG=파일` 로 결과를 JSON 줄로 |

변종(`mutants.js`)마다 적어 둔 것: `find`(규칙 파일에 꼭 한 번 있어야 함. 아니면 변종을 만들지 않고 실패), `replace`, `scenario`,
`expect`(20초 한도로 멈추지 않고 돌려 잰 걸린 검사), `slow`(그렇게 돌리면 20초에 걸림 → 시험은 어김 하나에서 멈추게 돌리고
걸린 검사가 `expect` 안에 있는지 봄), D·R 항목은 `expectOrder`(이름 붙은 순서에서 걸린 검사), `secs`(그 변종만의 시간 한도. 넓은
시나리오에서 어김을 찾는 데 20초 가까이 걸리는 R-d4BackNoSend 만 60초), R 항목은 `r`(고친 지적 번호).

짝 시험(`tests/unit/test_app_sync_pairs.py`, 늘 돎): 짝 1,395·시나리오 1,041(`+flight` 141 포함)의 수, 열여섯 동작이 앞에도 뒤에도 나옴, 세 시작·다른 사진 갈래의 사건 짝이 있음, 어김 0, 합류에서 끝이 다른 차례 0, 상태 합 ≥ 하한(잰 3,216,546 의 90 %), 60,000 상태 한도에 걸린 시나리오 ≤ 26(잰 24. 이름을 출력), 360초(일꾼 4. 적으면 그만큼 늘림. 잰 236~265초). 재수정 3차(짝 798·시나리오 540, 잰 1,430,340·한도 7·78.9초)에서 넓힌 까닭은 PHASE4_PLAN 24.15(R3-08): 예전 짝은 내보낸 내용을 견주지 않고, 줄 명령 뒤의 짝이 없고, 사건 짝이 같은 사진뿐이었습니다. 고치기 전 규칙(dfa2867)에서 넓힌 짝은 시나리오 156 곳에서 어김(I9s·I9e·CF·I3f·I6r·I6s·I4r)을 찾습니다.

배선 시험(`tests/unit/test_app_sync_wiring.py`, 늘 돎): `wiring.js` 의 52경우가 모두 맞음(30초 한도), 흉내·변종의 찾는 글이 꼭 한 번, `adoptInfo` 를 부르는 곳은 view 실행기 하나 등 정적 단언.

## 규칙을 고친 뒤

1. `node --check ../../plantimg/app/static/sync.js`
2. `python -m pytest tests/unit/test_app_sync_rules.py tests/unit/test_app_sync_orders.py tests/unit/test_app_sync_wiring.py -q`(저장소 맨 위에서)
3. 변종의 `find` 글자가 바뀌었으면 `mutants.js` 를 같이 고침(시험이 알려 줌). 걸린 검사가 바뀌었으면 `node mutants.js 이름 --secs 20
   --json` 으로 다시 재어 `expect` 를 고치고 까닭을 적음
4. 상태 수가 하한 아래로 줄었으면 검사·사건이 헐거워진 것인지 먼저 찾음. 늘거나 줄어든 까닭이 맞으면 다시 재어 하한(90 %)을 고침
5. 큰 고침 뒤에는 `PLANTIMG_SYNC_DEEP=1` 로 깊은 묶음을 한 번 돌림(한 시간 넘게 걸림)

## 시나리오(`scenarios.js`)

시나리오는 탐색의 한도입니다. `per` 는 사용자 동작마다의 횟수, `maxActs` 는 사용자 동작 전체, `err` 는 오류로 끝나는 작업 수,
`other` 는 다른 창의 동작 수, `lose` 는 연결 끊김 수입니다. 사진은 둘(A: 분석함, B: 분석 전)이고 화면은 A 를 보는 데서 시작합니다
(`startAnalyzed: false` 면 A 도 분석 전). 사용자 동작: `toggle`(누르면 바로 보내는 설정), `number`(0.5초 뒤 보내는 숫자 칸),
`pick`([수동 값]만 고름), `value`([수동 값]의 값만 고침), `scale`(축척), `analyze`, `export`, `switch`(사진 옮기기), `undo`·`redo`·
`edit`, `clear`(숫자 칸 비우기), `bad`(서버가 받지 않는 값), `remove`(목록에서 빼고 다시 엶), `reread`·`reselect`, `folder`(같은 폴더에
축척). 서버 쪽 사건 깃발: `tick`(5초 물음), `otherUndo`(다른 창의 되돌리기), `steal`(다른 창이 다른 사진을 읽음), `changed`(사진 파일이
바뀜), `lateOnline`(끊긴 뒤 online 이 따로 옴), `listLate`(목록 답이 늦게·뒤바뀌어 옴), `poll404`(작업 보기 404), `broken`(사진 읽기 실패).

| 무리 | 뜻 | 예 |
|---|---|---|
| `k` | 알려진 나쁜 순서가 들어 있는 가장 작은 한도. 옛 규칙의 판(`@01b85bf`·`@ab98a84`·`@648399c`·`@pre-RC2-01`·`@pre-RC-01`·`@pre-V-FUNC-01`)으로도 돌림 | `k1-toggle-scale`, `k3-toggle-scale-error` |
| `s` | 넓게: 동작 종류를 섞어 둘·셋. `@01b85bf` 로도 돌림 | `s1-any2-error`, `s7-lost-connection` |
| `c` | 최종안에서 보탠 한도(C-1: 받았으나 적용 전에 오류로 버려진 변경, 숫자 칸 비우기, 되돌리기, 빼고 다시 열기) | `c1-toggle-number-error`, `c10-bad-value-error` |
| `s8a`~`s8c` | 시간 한도에 걸린 `s8-away` 를 나눈 것 | `s8b-away-number` |
| `w` | 설계 검증자가 넓힌 한도 | `w1-any3-error2-lose` |
| `f`·`e`·`v`·`l` | 최종안 깨뜨리기(F1~F13) 뒤에 보탠 한도(`f`: F 항목, `e`: 편집·되돌리기·다시 하기, `v`: 되돌리기와 다른 창, `l`: 늦은 목록 답) | `f5c-steal`, `e1-edit-undo-redo`, `l3-list-late-reopen` |
| `d` | 이번에 메운 구멍 D1~D8 의 순서. 바꾸지 않은 규칙에서 어김 0 이고 D 변종을 잡음 | `d1-remove-reopen-switch-error`, `d8a-pick-value-poll404` |
| `x`·`y`·`z`·`m` | 화면 둘 탐색기(`explore2.js`). `m` 은 화면 둘 변종의 한도 | `x9-lost-twice`, `y7-undo-then-change`, `m3-noHint-ok` |
| `r` | 재수정 1차(2026-12-12)에서 독립 검증의 지적을 밟는 한도(SUITE-01·func-5·6·7). r6b·r7c 는 깊은 묶음 | `r1-undo-toggle-export`, `r5-switch-lose-load`, `r6-bad-switch-back`, `r7-error-export-twice` |
| `q` | 재수정 1차 func-3: 앞 요청이 도는 동안 누른 둘째 명령(되돌리기·다시 하기·축척)과 사진 옮기기 | `q3a-scale-twice`, `q3c-scale-undo-redo-export`, `q3d-toggle-undo-switch`, `q3e-scale-twice-switch` |
| `q4` | 재수정 2차: 앞 편집의 답 전에 누른 둘째 빼기(R1-06), 다른 사진의 줄이 남은 채 누른 [내보내기]와 그 사진의 오류(R1-02) | `q4a-edit-twice`, `q4b-edit-twice-toggle`, `q4c-toggle-undo-switch-export`, `q4d-toggle-undo-switch-export-error` |
| `t` | 재수정 3차: 짝 시험이 고치기 전 규칙(163a0ad)에서 찾은 순서(R2-01~R2-05, R3-01~R3-03)를 짝 시험과 같은 한도로. 빠른 묶음 | `t1-edit-scale`(R2-01), `t2d-switch-analyze-export-remove`(R2-02), `t3-edit-undo`(R2-03), `t4-scale-switch-undo`(R2-04), `t5-scale-export`(R2-05), `t6-toggle-edit`(R3-01), `t7-toggle-pick-switch-export`(R3-02), `t8-toggle-export-switch-export`(R3-03) 등 13개 |
| `u` | 재수정 4차: 지적 R3-01~R3-06 의 꼴(u1~u8)과 넓힌 짝 시험이 고친 규칙에서 찾은 꼴(u9·u10), R3-unsentNoFresh 변종 자리(u11). 빠른 묶음 | `u1-edit-export-edit`(R3-01), `u2-toggle-export-toggle`(R3-02), `u3-toggle-number-remove`(R3-04), `u5-edit-undo-toggle`(R3-03), `u6-edit-undo-other`(R3-06), `u7-toggle-export-remove-b`(R3-05·R2-02), `u9-scale-switch-export`, `u11-other-pick-switch-export` 등 12개 |
| `n` | 재수정 5차: 재확인 4차가 찾은 꼴(Y2·Y3b·Y4·Y9·Y10·Y14·X9a·X9b). 빠른 묶음. 고치기 전 규칙(2f0dad0)에서는 n1b 밖의 열 개가 어김 | `n1-toggle-export-export`(R4-04), `n2b-edit-bad-switch-switch`(R4-02), `n3-edit-export-edit-lose`(R4-01), `n4-edit-export-undo-other`(R4-03), `n5-toggle-undo-other`·`n7-edit-scale-other`(R4-05), `n6b-toggle-analyze-otherremove`(R4-06), `n8-edit-undo-other-lose`(R3-06) 등 11개 |
| `z` | 재수정 6차: 재확인 5차가 찾은 꼴(Z1·Z2·Z3·Z4, 잠금 동안 누름)과 짝 시험이 고친 규칙에서 찾은 꼴(z6·z6b). 빠른 묶음. 고치기 전 규칙(8323582)에서는 z1·z1b·z1c 가 I6k, z3 이 I3u, z22·z4 가 CF. z6·z6b 는 `settleCaps` 를 넣기 전 6차 판에서 CF 7·2 | `z1-export-edit`·`z1b-export-toggle`·`z1c-toggle-export-undo`(R5-01·R4-03·R4-04), `z3-other-edit`(R5-02, `resume`), `z22-other-folder`·`z4-edit-folder`(R5-03), `z5-edit-edit-export-lose`(끊긴 cap 을 다시 보냄), `z6-scale-export-other`·`z6b-scale-export-otherremove`(24.8 의 59) |
| `r7-w`·`r7-c`·`r7b` | 재수정 7차: 재확인 6차가 찾은 꼴(W8·W1·W1b·W12·W5·W5b)과 넓힌 짝 시험('+prompt')이 찾은 꼴(c1~c7). 빠른 묶음. 고치기 전 규칙(8316269)에서는 r7-w8·w1·w1b·w12·w12b 가 CF, r7-w5·w5b 가 I6·I6w | `r7-w8-edit-switch-remove-export`(R6-01), `r7-w1-edit-edit-switch-export-folder`(R6-02), `r7-w1b-edit-edit-switch-folder`·`r7-w12-edit-scale-export-other`·`r7-w12b-edit-scale-other`(R6-03), `r7-w5-edit-edit-export-lose2`·`r7-w5b-scale-export-lose2`(R6-04), `r7-c1-toggle-undo-number`·`r7-c2-toggle-number-err`·`r7-c3-toggle-analyze-other`·`r7-c4-unanalyzed-toggle-analyze-err`·`r7-c5-number-toggle2-err`·`r7-c6-toggle2-number-err`·`r7-c7-toggle2-lose-err`(24.8 의 67) |
| `d4x`·`d4y`·`d4z`·`r1x` | 재수정 3차: 빼기·편집의 409(busy) 갈래(D4·func-1·SUITE-01)는 이제 이 화면이 모르는 다른 창의 작업이 있을 때만 닿아, 다른 창의 축척 바꿈과 5초 물음을 넣은 한도. 깊은 묶음과 변종 D4-noRewait·D4-noAwaySend·R-d4BackNoSend·R-editNoSettle 의 시나리오 | `d4x-number-remove-other`, `r1x-edit-export-other` |

`k2-toggle-other`(화면 하나)와 `x7-two-windows-notick`(화면 둘)은 5초 물음이 없는 한도라 다른 창의 변경을 모르는 것이 정상이고,
I3o 어김이 나와야 합니다(`MUST_VIOLATE`·`MUST_VIOLATE2`. 검사가 실제로 본다는 증거).

## 변종(`mutants.js`)

화면 하나(`ONE`, 31개: 설계 계획 18.3 의 17개 + D1~D8 을 되돌린 14개). '걸린 검사'는 20초 한도로 멈추지 않고 돌려 잰 것이고, D 항목은
`/` 뒤에 이름 붙은 순서에서 걸린 검사(`expectOrder`)입니다. 'slow' 는 그렇게 돌리면 20초에 걸려 시험이 어김 하나에서 멈추게 돌리는 변종입니다.

| 변종 | 출처 | 시나리오 | 걸린 검사 | slow | 바꾼 것 |
|---|---|---|---|---|---|
| `noRev` | 18.3 | `k1-toggle-scale` | CF·I1·I1s·I3·I3b·I3v·I8 |  | 옛 사진 상태도 받아들임 |
| `noAckDrop` | 18.3 | `k1-toggle-scale` | I1·I1s |  | 적용된 변경을 지우지 않음 |
| `dropAllOnDone` | 18.3 | `k8-toggle-number` | I2 |  | 끝나면 받지 않은 변경까지 지움 |
| `noMut` | 18.3 | `s1-any2-error` | CF·I6 |  | 가는 중인 요청을 도는 중으로 치지 않음 |
| `noStale` | 18.3 | `k5-toggle-toggle` | I2 |  | 서버가 옛 번호의 요청을 409 stale_request 로 거절하지 않음 |
| `dropOnHeld` | 18.3 | `c1-toggle-number-error` | ACC·I2·I2n |  | 서버가 쥐면 바로 지움(C-1 이 다시 생김) |
| `doneClearsAll` | 18.3 | `k3-toggle-scale-error` | I2 |  | 끝남이 오류 글을 늘 지움 |
| `noCover` | 18.3 | `r7-c6-toggle2-number-err` | CF |  | 더 새 요청이 실어 갔는지 보지 않고 되돌림(재수정 7차: 24.8 의 67 뒤로 c12 에서는 다른 끝이 나지 않아 곧바로 닿음 판 r7-c6 으로 옮김. 예전 c12 의 ACC·I2n) |
| `timerClears` | 18.3 | `c1-toggle-number-error` | I5k |  | 0.5초 타이머의 보내기도 오류 글을 지움 |
| `rejectDropsAll` | 18.3 | `c10-bad-value-error` | ACC·CF | 예 | 거절 때 그 번호까지의 칸을 모두 지움 |
| `analyzedGate` | 18.3 | `f2-unanalyzed-other-undo` | CF·I1s |  | 분석한 사진일 때만 적용된 변경을 지움(F2 를 되돌림) |
| `unsureAny` | 18.3 | `f3-lose-late-export` | I6 | 예 | 아무 사진 정보 답이나 끊김의 모름을 풂(F3 를 되돌림) |
| `noView` | 18.3 | `v1-undo-other` | I3v |  | 409 의 사진 상태를 받아들일 때 화면에 알리지 않음 |
| `rejectNoCover` | 18.3 | `f13-bad-toggle-number2` | ACC·I2n | 예 | 거절된 요청의 칸을 더 새 요청이 실어 가도 되돌림(F13 을 되돌림) |
| `noListGuard` | 18.3 | `l3-list-late-reopen` | CF·I2 |  | 옛 목록 답도 씀 |
| `noRejectErr` | 18.3 | `c10-bad-value-error` | I2 | 예 | 거절의 오류 글을 띄우지 않음 |
| `noReload` | 18.3 | `f5c-steal` | I3L |  | 읽혀 있지 않은 줄 알아도 다시 읽지 않음 |
| `D1-noReopenInfo` | D1 | `d1-remove-reopen-switch-error` | CF·I5r / I5r |  | 다시 연 사진의 상태를 다른 사진을 고른 사이에 받아 두지 않음 |
| `D2-dropOnReject` | D2 | `f13-bad-toggle-number2` | ACC / ACC | 예 | 거절 때 앞 요청이 실은 내 값으로 돌리지 않고 지움 |
| `D3-rejectNow` | D3 | `d3-bad-number-export` | CF / CF |  | 더 새 요청이 가는 중이어도 옛 요청의 거절 글을 바로 띄움 |
| `D4-noRewait` | D4 | `d4-toggle-number-remove` | I4w / I4w |  | 빼기가 거절돼도 그만둔 숫자를 다시 기다리지 않음 |
| `D4-noAwaySend` | D4 | `d4b-toggle-number-remove-switch` | I4w / I4w | 예 | 빼기 답이 오기 전에 다른 사진으로 옮겼으면 빼기가 거절돼도 그 숫자를 보내지 않음 |
| `D5-noOpened` | D5 | `c9-remove-reopen-error` | I7 / I7 | 예 | 분석 요청에 열기 번호를 싣지 않음 |
| `D6-anyAsk` | D6 | `f5c-steal` | I3d / I3d | 예 | 같은 rev 의 먼저 물은 답도 화면에 보임 |
| `D7-noViewing` | D7 | `c7a-number-other-error-tick` | CF / CF |  | 줄곧 보고 있던 사진의 남의 작업 오류를 기다림을 본 때만 알림 |
| `D7-chainDrop` | D7 | `c5-export-error` | CF / CF |  | 누르기 전에 보낸 더 새 요청이 다시 실어 가도 이어 내보내기를 그만둠 |
| `D7-noAgain` | D7 | `r7-c7-toggle2-lose-err` | 어김 0(`ok`) / 0 |  | 덮였던 오류의 칸을 되돌릴 때 그 글을 다시 띄우지 않음(재수정 7차: 24.8 의 67 뒤로 같은 뜻의 변종. 분석한 사진의 작업 오류는 옛 번호를 다시 실어도 덮이지 않아 그 줄에 닿지 않음. 예전 c4 의 I2) |
| `D7-relNoRevert` | D7 | `d7a-bad-toggle-number-pick` | CF / CF |  | 미뤄 둔 거절을 기다리던 숫자를 그만둘 때 띄우면서 그 칸을 되돌리지 않음 |
| `D7-revertApplied` | D7 | `d7b-number-toggle-bad-pick` | I1·I1s / I1·I1s |  | 되돌린 값이 서버가 이미 적용한 번호의 것이어도 보낼 설정으로 둠 |
| `D8-poll404` | D8 | `d8a-pick-value-poll404` | I1·I1s·I3b·I4 / I1·I1s·I3b·I4 |  | 작업 보기가 404 이면 사진 상태를 다시 받지 않음 |
| `D8-broken` | D8 | `d8b-switch-broken` | I3e / I3e | 예 | 사진 읽기 실패(state error)를 읽힌 것으로 봄 |

화면 둘(`TWO`, 다섯. 깊은 묶음에서만 돎):

| 변종 | 걸린 검사 | 기대 | 바꾼 것 |
|---|---|---|---|
| `m1-noRelevance` | I5x | 잡혀야 함 | 남의·옛 오류 글도 보임 |
| `m2-dropOnHeld` | ACC2 | 잡혀야 함 | 서버가 쥐면 바로 지움 |
| `m3-noHint-ok` | - | 어김 0 이어야 함 | 답의 판 번호를 쓰지 않음(409 뒤 다시 보내기로 풀려 끝 상태는 같음) |
| `m4-doneClearsAll` | - | 화면 둘 탐색기로 잡히지 않음(알리기만) | 끝남이 오류 글을 늘 지움 |
| `m5-noReload` | I3L | 잡혀야 함 | 읽혀 있지 않은 줄 알아도 다시 읽지 않음 |

`m4-doneClearsAll` 과 같은 글자 바꿈은 화면 하나 변종 `doneClearsAll` 이 `k3-toggle-scale-error` 에서 I2 로 잡습니다(늘 도는 시험).

재수정 1차·2차의 R 항목(`ONE` 안, 14개. 고친 줄을 되돌린 것. 늘 도는 시험 `test_재수정_1차에서_고친_줄을_되돌린_변종이_잡힌다` 와, R-editNoSettle
밖의 13개는 이름 붙은 순서 `R_ORDERS` 에서도 같은 검사로 잡혀야 함):

| 변종 | 지적 | 시나리오 | 걸린 검사 | 바꾼 것 |
|---|---|---|---|---|
| `R-editNoSettle` | SUITE-01 | `r1-undo-toggle-export` | CF·I6 | 편집·되돌리기의 409 갈래가 settle 을 부르지 않음 |
| `R-d4BackNoSend` | func-1 | `d4c-toggle-number-remove-switch-back` | I4w(slow, `secs` 60) | 빼기 409 가 A 로 돌아와 읽는 중에 닿으면 그만둔 숫자를 보내지 않음 |
| `R-lostAnalyzeDrops` | func-2 | `s7-lost-connection` | I6q | 분석 답을 잃으면 걸어 둔 이어 내보내기를 말없이 거둠 |
| `R-lostScaleDrops` | func-2 | `s7-lost-connection` | I6q | 축척 답을 잃으면 걸어 둔 이어 내보내기를 말없이 거둠 |
| `R-lostLoadNoReload` | func-5 | `r5-switch-lose-load` | I3n | 읽기 답을 끊김에 잃어도 연결이 돌아올 때 다시 읽지 않음 |
| `R-awayRejectShown` | func-6 | `r6-bad-switch-back` | I5a | 보낸 뒤 떠났던 사진의 요청 거절 글을 띄움 |
| `R-errorExportFirst` | func-7 | `r7-error-export-twice` | I6e | 오류 글이 보이는 채로 처음 누른 [내보내기]를 막지 않음 |
| `R-queueDrop` | func-3 | `q3a-scale-twice` | I3q | 앞 요청이 도는 동안 누른 명령을 줄에 두지 않고 버림 |
| `R-queueNoDrain` | func-3 | `q3a-scale-twice` | I3q | 줄에 둔 명령을 막던 것이 풀려도 보내지 않음 |
| `R-queueSwitchDrop` | func-3 뒤따름 | `q3d-toggle-undo-switch` | I3q | 줄에 둔 명령을 다른 사진으로 옮길 때 버림(첫 고침과 같음) |
| `R-editNoQueue` | R1-06(재수정 2차) | `q4a-edit-twice` | I3k | 앞 편집의 답 전에 누른 빼기를 줄에 두지 않고 옛 판 번호로 곧바로 보냄 |
| `R-exportIgnoresQueue` | R1-02 | `q4c-toggle-undo-switch-export` | I6u | [내보내기]가 다른 사진의 줄을 보지 않고 곧바로 내보냄 |
| `R-otherDropsOnError` | R1-02 뒤따름 | `q4d-toggle-undo-switch-export-error` | CF | 다른 사진의 줄을 기다리던 내보내기를 그 사진의 분석 오류로 그만둠(바꾼 곳 둘) |
| `R-scaleNoResend` | R1-04 | `q3a-scale-twice` | I3k | 앞 축척 작업의 끝을 모른 채 친 축척의 판 번호 충돌(409)을 다시 보내지 않고 글을 띄움. 재수정 3차부터는 축척이 도는 작업을 기다리는 줄도 함께 되돌림(둘 중 하나만 있어도 막으므로) |

재수정 3차의 R3 변종 9개(고친 줄을 되돌린 사본. `test_재수정_3차에서_고친_줄을_되돌린_변종이_짝의_시나리오에서_잡힌다`). 이 차수에서 R-editNoSettle·D4-noRewait·D4-noAwaySend·R-d4BackNoSend 의 시나리오를 다른 창이 든 r1x·d4x·d4y·d4z 로 옮겼습니다.

| 변종 | 지적 | 시나리오 | 걸린 검사 | 되돌린 것 |
|---|---|---|---|---|
| `R3-lineIgnored` | R2-01 | `t1-edit-scale` | I3k | 사진의 줄(답을 기다리는 요청)을 보지 않고 축척을 그때 판 번호로 바로 보냄 |
| `R3-removeNoDefer` | R2-02 | `t2d-switch-analyze-export-remove` | I6s | [내보내기]를 누른 뒤의 빼기를 이어 내보내기 뒤로 미루지 않음 |
| `R3-noPre` | R2-02 | `t2c-toggle-remove-export` | CF | 누르기 전에 줄에 선 빼기를 내보내기가 기다리지 않음 |
| `R3-noClone` | R2-03 | `t3-edit-undo` | I3a | 받아들인 사진 상태를 화면에 넘기는 장과 같은 물건으로 둠 |
| `R3-noNothingCheck` | R2-04 | `t4-scale-switch-undo` | I3h | 되돌릴 것이 없다고 받은 사진에도 되돌리기를 보냄 |
| `R3-toastRunning` | R2-05 | `t5-scale-export` | I6t | 앞 요청의 답만 기다려도 '분석이 끝나면' 알림 |
| `R3-editIgnored` | R3-01 | `t6-toggle-edit` | I3q | 분석이 도는 동안 누른 물체 빼기를 말없이 버림 |
| `R3-unsentNoFresh` | R3-02 | `u11-other-pick-switch-export`(재수정 4차에 t7 에서 옮김) | CF | 내보낼 때 도는 사진의 보내지 않은 칸을 세지 않음 |
| `R3-exportNoReplace` | R3-03 | `t8-toggle-export-switch-export` | I6r(재수정 4차 전 I6) | 다시 누른 [내보내기]를 따로 처리함(재수정 4차부터는 받지 않는 막음을 뺌) |

재수정 4차에 바꾼 것: R3-removeNoDefer 는 울타리의 빼기 미룸도 함께 뺌(걸린 검사 CF·I6s·I9e), R3-lineIgnored·R-editNoQueue 는 I9s 도 걸림,
R-queueDrop·noCover 는 바뀐 줄에 같은 뜻으로 글자를 맞춤. R3-unsentNoFresh 를 u11 로 옮긴 까닭: [내보내기]가 내가 건 분석이 도는 다른 사진을
기다리게 되어(mineRunning) t7 에서는 그 분석 끝 뒤에 다시 막혀 두 갈래가 같아짐.

재수정 4차의 R4 변종 7개(`test_재수정_4차에서_고친_줄을_되돌린_변종이_그_지적의_시나리오에서_잡힌다`). 같은 검사가 고치기 전 sync.js(dfa2867)에서도 나옵니다.

| 변종 | 지적 | 시나리오 | 걸린 검사 | 되돌린 것 |
|---|---|---|---|---|
| `R4-noFence` | R3-01 | `u1-edit-export-edit` | I9e | [내보내기]를 누른 뒤의 바꾸는 입력을 내보내기 요청 뒤로 미루지 않음 |
| `R4-noFenceChange` | R3-02 | `u2-toggle-export-toggle` | I9e | 누른 뒤의 설정 분석만 미루지 않음 |
| `R4-anaNoLine` | R3-03 | `u5-edit-undo-toggle` | I9s | 분석 요청이 그 사진의 줄을 보지 않고 바로 나감 |
| `R4-removeKeepsWait` | R3-04 | `u3-toggle-number-remove` | I4r | 목록 빼기를 누를 때 0.5초 기다림을 지우지 않음 |
| `R4-exportReplace` | R3-08 | `r7-error-export-twice` | I6r | 울타리 동안 다시 누른 [내보내기]가 앞 것을 대신함(재수정 3차 뜻) |
| `R4-otherMine` | 짝 시험 | `u9-scale-switch-export` | CF | 내가 건 분석이 도는 다른 사진을 [내보내기]가 기다리지 않음 |

재수정 5차에 바꾼 것: `R4-baseNow`(줄 명령을 보내는 때의 판으로 보냄)는 없앴습니다. 서버가 P1 로 창마다 판정해 화면이 싣는 판 번호를 보지
않으므로 같은 뜻이 되었습니다. 그 자리를 `R5-P1off`(서버 모형의 판정을 끔)가 잇습니다. `R3-removeNoDefer`·`R4-noFenceChange` 는 잠금의
거절을 함께 빼고(걸린 검사 I-lock·I6s·I9e / I-lock·I9e), `R4-noFence`·`R4-anaNoLine`·`R4-removeKeepsWait`·`R4-exportReplace` 는 바뀐 줄에
같은 뜻으로 글자를 맞췄습니다. 기대를 바꾼 것: `dropOnHeld` ACC·CF·I2·I2n, `D8-poll404` CF·I1·I1s·I3b·I4, `R-editNoQueue`·`R3-lineIgnored` I9s,
`R-scaleNoResend` 는 P1 에서 이름 붙은 축척 요청이 판 번호로 거절되지 않아 같은 뜻(어김 0, `ok: true`. 시험은 어김 0 을 봄).

재수정 5차의 R5 변종 7개(`test_재수정_5차에서_고친_줄을_되돌린_변종이_그_지적의_시나리오에서_잡힌다`). 같은 시나리오에서 고치기 전 규칙(2f0dad0)도 어김을 냅니다(PLAN 24.16).

| 변종 | 지적 | 시나리오 | 걸린 검사 | 되돌린 것 |
|---|---|---|---|---|
| `R5-P1off` | R3-06·R4-05 | `u6-edit-undo-other` | I3f | 서버 모형(`server_rules.js`)이 다른 창의 바꿈 뒤 맞닿지 않은 창의 줄 명령을 거절하지 않음(`file: 'server'`) |
| `R5-lockSilent` | R4-01·R4-03·R4-04 | `u2-toggle-export-toggle` | I-lock·I2 | 잠금 동안 누른 입력을 글 없이 버림 |
| `R5-goneErr` | R4-06 | `n6b-toggle-analyze-otherremove` | I4g | 404 `not_found_image` 답을 빠짐으로 보지 않고 오류 글을 띄움 |
| `R5-leaveNotAway` | R4-02 | `n2b-edit-bad-switch-switch` | CF·I5a | 떠날 때 줄에 선 분석에 '떠났음'을 적지 않음 |
| `R5-cmdNoLock` | R4-01 | `n3-edit-export-edit-lose` | I-lock·I9e | 잠금 동안 누른 줄 명령(축척·빼기·되살리기·되돌리기·다시 하기)을 받지 않는 줄을 뺌 |
| `R5-cmdNoLockU` | R4-03 | `n4-edit-export-undo-other` | I-lock·I9e | 같은 줄을 뺌(잠금 동안의 Ctrl+Z) |
| `R5-chainHidden` | R4-04 | `n1-toggle-export-export` | CF | 이어 내보내기를 기다리는 동안 잠김을 보이지 않음(`fencedOf` 가 내보내기 요청이 가는 동안만 참. 탐색기는 `fencedOf` 로 둘째 [내보내기]의 이름을 가름) |

`im.ended` 만 보지 않게 한 변종은 넣지 않았습니다: 짝 540 시나리오에서 상태·차례 수까지 같고 어김 0 인 같은 뜻의 변종입니다(받아들인 장에 그 작업이 기다리는 중으로 남아 `running` 이 같은 때를 막음).

재수정 6차(2026-12-13): 잠금·울타리·이어 내보내기를 없애 바꿀 글자가 없어진 변종은 은퇴했습니다(`D7-chainDrop`, `R-otherDropsOnError`,
`R4-otherMine`, `R3-removeNoDefer`, `R3-exportNoReplace`, `R4-noFence`, `R4-noFenceChange`, `R4-exportReplace`, `R5-lockSilent`,
`R5-cmdNoLock`, `R5-cmdNoLockU`, `R5-chainHidden`. 까닭은 `mutants.js` 주석). `D7-chainDrop`·`R-otherDropsOnError` 의 이름 붙은 순서는
새 규칙에서 어김 0 인지 그대로 봅니다(`D_ORDER_ONLY`·`R_ORDER_ONLY`). 바꿀 글자를 옮긴 것: `R-errorExportFirst`(r7b, I6e),
`R-exportIgnoresQueue`(I6u), `R3-lineIgnored`(서버 차례도 끔, I9s), `R3-noPre`(I6u), `R3-toastRunning`(I6t), `R-lostScaleDrops`(z5, I6),
`R-lostAnalyzeDrops`(답 잃은 분석을 모름으로 두지 않음, CF). 같은 뜻(`ok`)이 된 것: `noStale`·`D5-noOpened`·`R-editNoQueue`(창마다
차례가 같은 때를 막음), `R-editNoSettle`(화면의 이어 내보내기가 없어짐), `R-scaleNoResend`·`R3-unsentNoFresh`(예전부터).

재수정 6차의 R6 변종 8개(`test_재수정_6차에서_고친_줄을_되돌린_변종이_그_지적의_시나리오에서_잡힌다`):

| 변종 | 지적 | 시나리오 | 걸린 검사 | 되돌린 것 |
|---|---|---|---|---|
| `R6-noInOrder` | R5-01 | `u1-edit-export-edit` | I9e | 서버 모형이 창마다 보낸 차례로 처리하지 않음(`inOrder = false`) |
| `R6-noLatestKey` | R4-04 | `r7-error-export-twice` | CF | 앞 예약의 그만둠 글을 뒤에 다시 눌렀어도 띄움 |
| `R6-clientBlocksMine` | R5-01·func-7 | `r7-error-export-twice` | I6d·I6k | 내 작업 오류 글로도 화면이 [내보내기]를 막음(예전 `blocksHere`) |
| `R6-pinTwice` | func-7 | `r7-error-export-twice` | I6d | 같은 작업에 핀한 예약이 모두 그 오류로 그만둠 |
| `R6-noChained` | func-7 | `r7-error-export-twice` | CF·I6d | 서버가 앞 예약을 그만둔 오류를 기억하지 않음 |
| `R6-srvUnknown` | R5-02 | `z3-other-edit` | I3u | 서버가 사진 정보 물음으로 창을 알지 않고 모르는 이름의 첫 줄 명령을 판정하지 않음 |
| `R6-srvFolderVersion` | R5-03 | `z22-other-folder` | CF | [같은 폴더에 적용]을 판 번호로 판정 |
| `R6-noSettleCaps` | 짝 시험(24.8 의 59) | `z6b-scale-export-otherremove` | CF | 서버 모형이 남의 바꿈 앞에 cap 을 기다리던 예약을 정하지 않음(`settleCaps` 를 비움) |

## 배선 경우(`wiring.js`, 64)

`app.js` 에서 글 그대로 떼어 내는 함수(`REAL`, 61개. `sendEdit`·`applyEdit` 는 재수정 1차 func-3, `goneCurrent`·`renderDpiField`·`takeDpiSync` 는 재수정 2차, `sendRemove`·`putScale`·`takeScaleWaiter`·`settleScaleWaiters` 는 재수정 3차, `exportFenceOn`·`exportLocked` 는 재수정 4차, `syncExportFence`·`exportLockOn`·`openLocked` 는 재수정 5차(재수정 4차의 `settleFenceWaiters`·`afterFence` 는 미룸이 없어져 뺌)): `syncShape`, `runSync`, `renderSync`, `syncTimer`, `waitNumber`, `syncExec`,
`syncNote`, `clearErrorOf`, `settled`, `replyOf`, `requestReply`, `syncError`, `syncState`, `fetchInfo`, `sendAnalysis`, `sendScale`,
`followAnalysis`, `showView`, `sayDone`, `loadImage`, `selectImage`, `rereadImage`, `removeImage`, `editRequest`, `sendEdit`, `applyEdit`, `listTicket`,
`onListAnswer`, `refreshList`, `pollList`, `connectionBack`, `adoptInfo`, `pendingScaleOf`, `rereadActions`, `setError`, `clearError`,
`reportError`, `debounce`, `cancelDebounce`, `numberWaiting`, `dropExportAfter`, `unsentImages`, `imageBrief`, `isBusy`,
`analysisRunning`, `renderWaiting`, `unsentKey`, `goneCurrent`, `renderDpiField`, `takeDpiSync`, `sendRemove`, `putScale`, `takeScaleWaiter`, `settleScaleWaiters`, `exportFenceOn`, `exportLocked`, `syncExportFence`, `exportLockOn`, `openLocked`. 그리기 함수(재수정 3차부터 `applySelection` 가짜 포함)와 `fetch` 는 가짜이고(재수정 2차부터 `renderScale` 가짜는
`renderDpiField` 를 부르고, 결과 받기를 붙잡을 수 있음) 서버는 `server_rules.js` 입니다. `app.js` 에서 이
함수의 이름을 바꾸거나 나누면 `wiring.js` 의 `REAL` 과 `tests/unit/test_app_sync_wiring.py` 를 함께 고칩니다(시험이 '함수가 없음'으로
알려 줌).

| 경우 | 보는 것 | 흉내·변종(어긋나야 함) |
|---|---|---|
| F1 | 늦은 같은 판의 장이 끝난 축척 바꾸기를 다시 '바뀌는 중'으로 보이게 하지 않음 | 흉내 `two-gates`(사진 정보를 받은 곳에서 한 번 더 받아들임) |
| F1b | 사진 정보 두 장의 앞뒤가 바뀌어도 보이는 기다리는 작업이 서버와 같음 | 흉내 `two-gates` |
| F4 | 5초 물음 뒤 다른 창의 설정을 따라감 | 흉내 `dedupe`(목록 rev 가 같으면 규칙에 넣지 않음) |
| F4b | 빼기 전에 물은 목록 답이 뺀 사진을 되살리지 않음 | - |
| F5 | [다시 읽기]·깨진 타일이 다시 읽기 요청을 내고 받지 않은 변경을 남김 | - |
| F5d | 읽히지 않은 사진을 스스로 다시 읽음 | 규칙 변종 `noReload` |
| F5s | 옛 답의 '읽혀 있음'으로 다시 읽지 않음 | 규칙 변종 `reloadAny` |
| F6 | 끝남 알림이 작업 보기 먼저든 사진 정보 먼저든 한 번, 같은 글 | - |
| F8 | 작업 오류 글의 [다시 읽기] 단추 | - |
| F9가 | 거절 오류 글이 다음 분석 시작에 지워짐 | 규칙 변종 `noRejectErr` |
| F9나 | 분석 시작이 내보내기 막힘 글을 지움 | - |
| F9다 | 오류 글의 사진 범위 | - |
| F9라 | 축척 작업이 도는 동안에도 내보내기 막힘 글이 남음 | 흉내 `unsentOnly` |
| F11 | 고른 사진만 내보내기 | 규칙 변종 `exportAll` |
| D4 | 빼기가 거절되면 숫자를 다시 기다려 보냄 | 규칙 변종 `D4-noRewait` |
| D5 | 빼기 전에 떠난 분석 요청이 409 `stale_request` | 규칙 변종 `D5-noOpened` |
| D6 | 같은 rev 의 먼저 물은 답을 보이지 않음 | 규칙 변종 `D6-anyAsk` |
| F12 | 이어 내보내기를 그만두면 '분석이 끝나면 이어서 내보냅니다' 알림을 거둠(재수정 1차 func-8) | 흉내 `dropNoHide`(거두지 않음) |
| R1-01 | 보던 사진을 빼는 중 그 사진의 404 가 빼기의 답보다 먼저 닿아도 다음 사진(B)으로 옮기고 '빠졌습니다' 알림이 없음(재수정 2차) | 흉내 `goneFirstClears`(404 에서 화면을 비움) |
| R1-06 | 첫 빼기의 답 전에 누른 둘째 빼기를 줄에 두었다가 보내 서버에 빼기가 둘 닿음 | 흉내 `editDrop`(둘째를 버림) |
| R1-03 | 초점이 있는 dpi 칸이 늦은 300 그리기 뒤에도 450 | 흉내 `dpiSyncAny`(표시가 참·거짓) |
| R2-01 줄에 선 축척의 답 | (재수정 2차의 R1-04 경우를 바꿈: 이제 판 충돌이 생기지 않음) 줄에 섰다가 나간 축척의 답이 누른 곳의 결과(true), 판 충돌 0 | 흉내 `queuedScaleDrop`(누른 곳에 넘기지 않아 false) |
| R2-01 편집·되돌리기의 답 전에 친 dpi | 줄에 섰다가 새 판으로 나가 판 충돌 0, 축척 오류 글 없음(둘) | - |
| R2-02 | 이어 내보내기를 걸어 둔 뒤의 빼기: [재수정 5차] 내보내기 잠금 동안이라 받지 않고 알림 하나('내보낼 내용을 정하는 중이라…'), A·B 를 내보냄, 답 뒤에 다시 빼면 나감(분석 답이 먼저인 차례 포함 둘. 재수정 3·4차에는 '빼는 중'을 보이고 답 뒤로 미룸) | 흉내 `noExported`('exported' 사건을 규칙에 넣지 않음) |
| R2-03 | 늦은 편집의 답 뒤의 Ctrl+Z 가 가장 새 판으로 나가 받아들여짐 | 흉내 `infoWrite` + 변종 `noClone` |
| R2-04 | 다른 사진의 축척이 도는 동안 되돌릴 것 없는 사진의 Ctrl+Z 를 보내지 않음 | 변종 `noNothingCheck` |
| R2-05 | 편집의 답만 기다리는 이어 내보내기의 알림이 '앞서 누른 작업이 끝나면…' | 변종 `toastRunning` |
| R2-07 | 되돌리기로 분석이 바뀌면 고른 물체를 비움 | 흉내 `keepSelection` |
| R3-05(재수정 4차) | [내보내기]를 누른 뒤 세 때(요청이 가는 동안·요청의 답 뒤 작업 중·끝난 뒤)의 목록 빼기가 거절되지 않고, 답 앞이면 미뤘다가 내보낸 뒤 빠짐(가짜 `sendExport` 가 진짜처럼 'export' 바쁨을 켬) | 흉내 `removeLocked`(예전 `removeImage` 의 내보내는 동안 잠금) |
| R3-07(재수정 4차) | 결과 물음의 404 `not_found_image` 에 오류 글 대신 목록을 다시 받음(그사이 다른 사진으로 옮겼으면 아무것도 안 함). `loadResult` 만 떼어 가짜 요청으로 돌림 | 흉내 `resultErr`(예전 catch) |
| R3-05(재수정 5차에 바꿈) | 위 R3-05 의 '요청이 가는 동안' 빼기는 미루지 않고 받지 않으며 알림 하나('내보낼 내용을 정하는 중이라…'), 답 뒤·끝난 뒤는 바로 빠짐 | 흉내 `removeLocked` |
| R4-04(재수정 5차) | 분석이 도는 동안 Ctrl+S(이어 내보내기를 걺) 뒤 또 Ctrl+S: 울타리 동안 '내보내는 중'(busy 'export')과 칸 잠금(`renderLocks`)이 보이고, 둘째 누름은 받지 않는다는 글, 내보내기 한 번, 끝나면 꺼짐 | 흉내 `fenceHidden`(재수정 4차처럼 요청을 보낸 뒤에만 '내보내는 중') |
| R4-06(재수정 5차) | 다른 창이 뺀 사진의 물체 빼기가 404 `not_found_image` 로 답하면 오류 글 없이 빠짐으로 봄(규칙의 'gone') | 흉내 `edit404Err`(예전 catch: 오류 글) |

바른 경우 38 에 흉내·변종 26경우(R2-03 은 흉내와 변종을 함께 넣은 한 경우)를 더해 64경우입니다(재수정 3차 52, 4차 60, 5차에 R4-04·R4-06 의 넷을 더함). 흉내(`two-gates`·`dedupe`·`unsentOnly`·`dropNoHide`·`goneFirstClears`·`editDrop`·`dpiSyncAny`·`queuedScaleDrop`·`noExported`·`infoWrite`·`keepSelection`·`removeLocked`·`resultErr`·`fenceHidden`·`edit404Err`. `scaleFirstAnswer` 는 글만 남아 있음)는 `app.js` 의
글을, 규칙 변종(`noReload`·`reloadAny`·`noRejectErr`·`exportAll`·`D4-noRewait`·`D5-noOpened`·`D6-anyAsk`·`noClone`·`noNothingCheck`·`toastRunning`)은 `sync.js` 의 글을 바꿔
만들고, 바꿀 글이 꼭 한 번 있는지를 시험이 먼저 봅니다. 흉내·변종은 같은 걸음에서 다른 끝을 내야 '맞음'입니다.

## 어김이 나왔을 때 걸음을 다시 밟는 법

1. 탐색기로 어김의 예를 봅니다: `node explore.js 시나리오 --show 2`(화면 둘은 `explore2.js`). 예마다 처음부터 그 상태까지의 사건이
   차례로 찍힙니다. 깜박임(어김은 아님: 받아들인 값이 잠깐 옛 값으로 보였다 돌아옴)은 `--flicker` 로 봅니다.
2. 이름 붙은 순서라면 `node replay.js 이름 일부 --steps` 로 그 순서를 새 규칙과 옛 규칙에서 한 걸음씩 봅니다.
3. 사건 차례를 손으로 바꿔 보려면 `probes/` 의 걸음 도구 꼴로 작은 파일을 씁니다(`probes/drive.js` 를 `require`).
   `world()` 로 서버와 사진 A·B 를 만들고, `addClient(W, '창')`·`open(W, '창', 'A')` 로 화면을 열고, `user(W, '창', 사건, '설명')` 으로
   사용자 동작, `srv(W, 고르기)`(요청이 서버에 닿음)·`rcv(W, 고르기)`(답이 화면에 닿음)·`both`·`lose`(끊김)·`online`·`tick`(5초 물음)·
   `timer`(0.5초)·`job(W, 'done'|'error')`(서버의 작업 끝)·`end(W, '창', 작업)`(화면이 작업 끝을 받음)·`drain(W)`(남은 것을 차례대로)
   를 부르고, `view(W, '창', 'A')` 로 서버·화면 상태를, `print(W, 제목)` 으로 걸음 기록을 찍습니다. 규칙은 `PROBE_RULES=new|v1|old`
   로 고릅니다(`old` 는 옛 규칙 모형이라 새 사건 일부를 받지 않음).
4. 고친 뒤에는 아래 '규칙을 고친 뒤' 차례를 따릅니다.

## 검사의 면제를 고칠 때

검사(`explore.js`·`explore2.js`)에는 어김으로 치지 않는 경우(면제)가 몇 있습니다. 면제를 넓히면 진짜 잘못도 가려질 수 있습니다.
설계 때 ACC 면제를 넓게 고쳤더니 변종 `rejectDropsAll` 이 잡히지 않게 된 일이 있었습니다. 그래서 면제를 고치면 변종 전부
(`node mutants.js all --secs 20 --auto`, 화면 둘은 `PLANTIMG_SYNC_DEEP=1` 의 깊은 묶음)를 다시 돌려 모두 잡히는지 봅니다. 지금 ACC 의
면제는 '뒤에 고른 값이 거절돼 드러난 옛 값을 실은 작업이 오류로 끝난 경우' 하나입니다('거절이 있었던 사진의 앞서 보낸 내 값' 면제는
D2 를 메우며 없앴습니다. `explore.js` 머리 주석).
재수정 2차에서 고친 면제 셋: I6 의 '누른 뒤 내 작업이 오류로 끝나면 내보내지 않음'을 다른 사진의 줄을 기다린 내보내기(`exportAfter.other`)에는
보지 않음(그 경우는 합류 검사 CF 가 봄), I3q 에서 분석이 바뀌어 알림과 함께 버린 줄의 빼기와 분석·축척이 도는 동안 누른 빼기를 뺌. 고친 뒤
늘 도는 변종 전부(계획 17·D 14·R 14)가 그대로 잡혔습니다(`test_app_sync_orders.py` 통과). 변종 `noMut` 은 새 검사 I3k 에도 걸려 `expect` 에 I3k 를 보탰습니다.
