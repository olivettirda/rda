# 순서 문제 새 구조(설계 N v2)의 작은 모형: '틀'로 남긴 것

## 1. 이것은 무엇입니까

- **앱 코드가 아닙니다.** 순서 문제(같은 것을 같은 차례로 눌렀는데 끝이 달라지거나, 누른 것이 말없이 사라지는 일)를 없애려고 2026-12-18 에 설계한 새 구조 '설계 N v2'의 규칙을 node 로 도는 작은 JavaScript 모형으로 옮긴 것입니다.
- 모형 안에는 서버의 줄임판, 화면의 줄임판, 그리고 요청·답·계산이 닿는 모든 차례를, 방식(잃는 횟수 등, 6장)이 정한 테두리 안에서 하나도 빠짐없이 밟아 보는 탐색이 들어 있습니다. 대본(누르는 차례)마다 '답이 어떤 차례로 오든 끝이 같은가'를 셉니다.
- **설계 N v2 는 실제 프로그램으로 지은 적이 없습니다.** 앱(`plantimg/`)은 이 모형을 부르지 않고, 이 모형도 앱을 읽지 않습니다. 이 모형이 통과해도 지금 쓰시는 판(`01b85bf` 바탕)의 순서 문제는 그대로입니다.

## 2. 왜 남깁니까

- 2026-12-20 사용자 말씀: "구현 어려운건 걍 틀만 남기고 마무리 짓고싶다".
- 이 말씀을 따라 새 구조는 짓지 않고 **틀**만 본 저장소에 남깁니다. 틀은 넷입니다.
  1. 설계 글: `docs/순서문제_다시점검_2026-12-18/설계N_v2_DESIGN.md`, `설계N_v2_SUMMARY.md`
  2. 실행되는 작은 모형: 이 폴더
  3. 단계 계획과 멈춤 기준: `설계N_v2_DESIGN.md` 9장, `REASSESS.md` 9장
  4. 다시 시작할 때 여쭐 것: `REASSESS.md` 10장
- 순서 문제 쪽 앱 코드는 `01b85bf` 그대로입니다. 같은 날 순서 문제 밖의 작업 번호 경쟁 고침 하나만 `plantimg/app/session.py` 에 들어갔습니다(본 저장소 `docs/PHASE4_PLAN.md` 25.3 끝. 이 모형과는 무관). 7차 판(`022beb5`)은 병합하지 않습니다. 남은 순서 문제는 알려진 한계로 두고, 그동안은 `REASSESS.md` 8장의 사용 수칙 다섯으로 씁니다.
- 원래 자리는 작업 환경의 임시 폴더(`/tmp/claude-0/s/803465501770/scratchpad/p20/designN/model_v2`)라 사라질 수 있어, 돌리는 데 필요한 파일만 이 폴더로 옮겼습니다.

## 3. 파일

| 파일 | 줄 | 하는 일 |
|---|---|---|
| `model.js` | 441 | 모형 본체(서버·화면 줄임판, 변종 깃발, 모든 끼워 넣기 탐색 `explore`). node 에 들어 있는 `crypto` 만 씁니다 |
| `run.js` | 93 | 묶음(g1~g11), 방식(R0·F1 등), 판정 규칙(`verdict`), 변종 목록(mut·mut2)을 담고 결과 줄을 찍습니다 |
| `scenarios.js` | 35 | v2 대본(깨뜨린 쪽의 x_*, v2 가 더한 v_*·e2_*). `scenarios_v1.js` 를 불러 더합니다 |
| `scenarios_v1.js` | 46 | v1 대본(n_*·e_*). `scenarios_simple_orig.js` 를 불러 더합니다 |
| `scenarios_simple_orig.js` | 73 | 처음 대본(k*·r*·m_* 등 51개) |
| `run_all.sh` | | 전체 17묶음을 하나씩 차례로 돌립니다 |

- `scenarios_v1.js`·`scenarios_simple_orig.js` 는 이름이 옛 판처럼 보이지만, `scenarios.js` → `scenarios_v1.js` → `scenarios_simple_orig.js` 로 이어 불러야 대본 103개가 다 차므로 옮겼습니다(옛 판이 아니라 지금 대본의 앞부분입니다).
- **옮기지 않은 것:** 결과물 `out_*.txt`·`time_*.txt`·`all_base.txt`·`runall.log`, v1 모형을 v2 로 고칠 때 쓴 `patch_v2.py`·`patch_v2b.py`(고친 내용은 이미 `model.js` 에 들어 있음), 절대 경로를 쓰던 `runall.sh`(아래 `run_all.sh` 로 다시 씀).
- **손본 곳:**
  - 모형 파일 다섯(`model.js`, `run.js`, `scenarios.js`, `scenarios_v1.js`, `scenarios_simple_orig.js`)은 한 글자도 바꾸지 않았습니다. 원래 자리의 파일과 `cmp` 로 같음을 확인했습니다. 판정 규칙도 그대로입니다.
  - 그래서 머리 주석에 나오는 `p20/simple/model/…`, `patch_v2.py`, `model_simple_orig.js`, `attackN_logic/model/xscen.js` 는 2026-12-18 임시 폴더 안의 자리를 가리키는 그날의 기록입니다. 이 저장소에는 없습니다.
  - `run_all.sh` 는 옛 `runall.sh` 를 다시 쓴 것입니다. 묶음, 인자, 묶음마다 170초 한도, `nice -n 19`, `node --max-old-space-size=1500`, 사진 셋 묶음의 `IDS3=1` 은 같습니다. 다른 점은 셋입니다. ① 임시 폴더의 절대 경로로 옮겨 가지 않고 스크립트가 있는 폴더에서 `run.js` 를 돌립니다. ② 출력을 이 폴더가 아니라 결과 폴더(첫 인자, 없으면 새 임시 폴더)에 씁니다. 저장소 안에 결과 파일이 생기지 않게 하려는 것입니다. ③ 마지막 줄에 결과 폴더를 알려 드립니다.

## 4. 돌리는 법

필요한 것은 node 하나입니다(이 PC 에서는 v22.23.5). 바깥 꾸러미와 인터넷은 필요 없습니다.

전체(17묶음, 이 PC 에서 약 4분 반):

```
bash tools/order_model_N/run_all.sh <결과 폴더>
```

결과 폴더를 주지 않으면 새 임시 폴더를 만들어 쓰고, 마지막 줄에 그 자리를 알려 드립니다. 결과 폴더 안의 `out_*.txt`·`time_*.txt`·`all_base.txt`·`runall.log` 는 지우고 새로 씁니다.

묶음 하나만(이 폴더에서):

```
cd tools/order_model_N
node run.js base g4                                   # 바탕 규칙, 묶음 g4, 방식 R0,R1,R2,F0,F1
node run.js base g8 R0,R1,F0,F1,R0p,F0p               # 방식을 골라서
IDS3=1 node run.js base g10 R0,R1,F0                  # 사진 셋이 필요한 묶음
node run.js eye                                       # 눈 입력 대본
node run.js evict k3a,k8a                             # 결과 기억을 잊는 방식
node run.js mut                                       # 변종(v1 에서 물려받은 것)
node run.js mut2                                      # 변종(v2 가 더한 것)
IDS3=1 node run.js one x_nb,x_nb_dlg R0,F0 neighborNext   # 대본·방식·변종을 골라 하나씩
```

모형이 썩지 않았는지 보는 시험(전체의 일부만 돌림, 이 PC 에서 8~11초):

```
python -m pytest tests/unit/test_order_model_frame.py -q
```

- node 가 없으면 이 시험은 건너뜁니다. `PLANTIMG_REQUIRE_BROWSER=1` 을 주면 건너뛰지 않고 실패합니다(다른 화면 시험과 같은 규칙).
- Windows 에서는 돌려 보지 않았습니다. `run_all.sh` 는 bash 스크립트라 Git Bash 같은 것이 있어야 합니다. 저장소의 `.gitattributes` 에 `*.sh text eol=lf` 를 두어, Git 으로 받으면 Windows 에서도 줄 끝이 LF 로 남게 했습니다(이 리눅스에서 `git check-attr eol` 이 `lf` 인 것만 보았고, Windows 에서는 확인하지 못했습니다). 압축 파일로 받는 등으로 줄 끝이 CRLF 로 바뀌어 bash 가 읽지 못하면 위의 `node run.js …` 를 하나씩 돌려 주십시오. 시험 파일은 node 를 바로 부르므로 이 문제와 상관없습니다.

## 5. 2026-12-20 에 직접 돌린 결과

- 때: 2026-12-20 08:24:03 ~ 08:28:37
- 환경: 리눅스(x86_64), Intel Xeon 2.10 GHz 4코어, 메모리 16 GB, node v22.23.5. 같은 시각에 다른 작업자가 같은 기계에서 일하고 있었고(그 사이 다른 파이썬 과정이 돈 흔적이 있음), 그동안 다른 프로그램이 얼마나 돌았는지는 재지 않았습니다.
- 명령: `bash tools/order_model_N/run_all.sh <결과 폴더>` 한 번(묶음마다 프로세스 하나씩 차례로). 17묶음 모두 `rc=0`.
- 같은 날 한 번 더, 결과 폴더를 주지 않고 다른 폴더에서 `bash …/run_all.sh` 로 돌려 '새 임시 폴더' 쪽도 확인했습니다. 302초 걸렸고 17묶음 모두 `rc=0`, 출력은 첫 번째와 걸린 밀리초 칸만 빼고 같았습니다. 아래 수치는 첫 번째 실행의 것입니다.
- 걸린 시간: 전체 273.7초. 묶음 시간의 합도 273.7초입니다. 같은 묶음을 2026-12-18 에 돌린 기록(원래 자리의 `time_*.txt`)의 합은 197.9초였습니다. 같은 기계였는지는 알 수 없습니다.
- 판정은 아래 표를 출력 파일에서 직접 센 값입니다.

### 5.1 묶음마다

| 묶음 | 명령 | 줄 | 판정별 줄 수 | 걸린 시간(12-20) | 걸린 시간(12-18) |
|---|---|---|---|---|---|
| g1 | `base g1` | 50 | OK 50 | 8.0초 | 3.9초 |
| g2 | `base g2` | 40 | OK 40 | 22.3초 | 14.3초 |
| g3 | `base g3` | 50 | OK 50 | 71.8초 | 46.0초 |
| g4 | `base g4` | 40 | OK 40 | 0.6초 | 0.5초 |
| g5 | `base g5` | 35 | OK 35 | 25.5초 | 19.1초 |
| g6 | `base g6` | 35 | OK 35 | 9.5초 | 7.6초 |
| g7 | `base g7` | 45 | OK 45 | 1.0초 | 0.7초 |
| g8 | `base g8 R0,R1,F0,F1,R0p,F0p` | 54 | OK 54 | 85.6초 | 66.1초 |
| g9 | `base g9` | 10 | OK 10 | 1.5초 | 1.2초 |
| g10 | `IDS3=1 base g10 R0,R1,F0` | 24 | OK 18, OK-E(끝 2) 6 | 0.3초 | 0.2초 |
| g11 | `base g11` | 60 | OK 60 | 8.3초 | 7.4초 |
| eye | `eye` | 64 | OK-E(끝 2) 60, OK-E(끝 3) 4 | 3.8초 | 3.3초 |
| evict1 | `evict k3a,k8a,r604,n_an_fail,n_focus,n_sort,k8c,m_selreply` | 29 | OK 29 | 8.6초 | 7.4초 |
| evict2 | `evict n_flaky,n_touch,k7b,m_export,k4c,v_incl,x_order,v_sort_undo` | 14 | OK 14 | 25.4초 | 19.2초 |
| mut | `mut` | 37 | DIVERGE(K 가 같은데 끝이 다름) 18, DIVERGE 6, BROKEN 3, LIVELOCK 2, MISAPPLY 1, OK 7 | 1.0초 | 0.7초 |
| mut2 | `mut2` | 8 | DIVERGE 5, DIVERGE(K 가 같은데 끝이 다름) 2, MISAPPLY 1 | 0.4초 | 0.3초 |
| mut3 | `IDS3=1 one x_nb,x_nb_dlg R0,F0 neighborNext` | 4 | DIVERGE 4 | 0.1초 | 0.1초 |

### 5.2 바탕 규칙(규칙 그대로, 위 표의 g1~eye·evict 14묶음)

- **550줄, 대본 103개(이름으로 셈). 모두 통과: OK 480, 눈 입력 통과 OK-E 70(끝 2 가 66, 끝 3 이 4).**
- CAPPED·LIVELOCK·BROKEN·MISAPPLY·DIVERGE 0. 막힘(stuck) 0, 앞머리 어긋남(badLog) 0, 잘못 적용(misapply) 0, 'K 가 같으면 끝이 같음'(fnOfK) 550줄 모두 참.
- 밟은 상태의 합 1,885,781, 가장 큰 것 352,057(m_export, F0p).

### 5.3 변종(규칙 하나를 옛 방식으로 되돌린 판)

잡힘 = 그 변종의 줄 가운데 통과 판정(OK, 또는 눈 입력 대본의 OK-E)이 아닌 줄이 하나라도 있음. 바탕 규칙의 통과와 같은 뜻입니다. 오늘 변종 49줄에는 OK-E 가 없어, 'OK 가 아닌 줄'로 세어도 셈은 같습니다. oneAtATime 만은 판정 글자가 OK 로 찍히므로(창 둘 대본의 기준이 '서버가 적용한 열의 함수'라서), 규칙 그대로의 같은 대본·방식(m_take R0, 끝 1)보다 끝의 수가 많으면 잡힌 것으로 셌습니다. 설계 글 7.3 의 셈과 같습니다.

| 변종 | 대본·방식 | 판정 | 잡힘 |
|---|---|---|---|
| busyReject | k2a R0, k1a R0 | DIVERGE(K…) 둘(끝 2·4) | 잡힘 |
| applyAtJobEnd | k1d R0, k2b R0 | DIVERGE(K…) 둘(끝 4·4) | 잡힘 |
| revertOnFail | m_fail R0, k1c R0 | DIVERGE(K…) 둘 | 잡힘 |
| exportAtJobStart | m_export R0, k4c R0 | DIVERGE(K…) 둘 | 잡힘 |
| clientGate | m_gate R0 | DIVERGE | 잡힘 |
| noteByReply | r7a1·r7a2·r7a3 R0 | DIVERGE(K…) 셋 | 잡힘 |
| toggleFromShown | m_toggle R0 | DIVERGE | 잡힘 |
| ovResend | r7c R0 | DIVERGE(K…) | 잡힘 |
| selByReply | m_selreply R0 | DIVERGE | 잡힘 |
| lastArrival+selByReply | m_late R0p | DIVERGE(끝 3) | 잡힘 |
| noCumulative | k4a F0, k2a F0, k5a F1 | BROKEN 셋(앞머리 어긋남) | 잡힘 |
| oneAtATime | m_take R0 | OK(끝 2, 규칙 그대로는 끝 1) | 잡힘(끝 수로) |
| anRetry | n_an_fail R0, n_retry3 R0 | DIVERGE(K…) 둘 | 잡힘 |
| loadClears | n_touch R0, n_reload_same R0 | DIVERGE(K…, 끝 4), OK | 잡힘 |
| openAutoNav | n_open_nav R0 | DIVERGE(K…, 끝 3) | 잡힘 |
| focusByReply | n_focus R0 | DIVERGE | 잡힘 |
| sortByReply | n_sort R0, n_sort2 R0 | DIVERGE, OK | 잡힘 |
| unitNoToken | e_unit R0 | MISAPPLY(잘못 적용 3) | 잡힘 |
| dropNoConsume | n_crash R0, n_crash2 R0 | LIVELOCK 둘(끝에 닿지 못함) | 잡힘 |
| exportFromCacheOnly | k4c R0, r604 R0e | DIVERGE(K…) 둘 | 잡힘 |
| retryNoToken | n_retry2 R0, n_take_retry F1 | OK 둘(끝 1) | **못 잡음** |
| noFlush | x_draft_exp R0·F0, v_draft_view R0 | DIVERGE 셋 | 잡힘 |
| storedOrder | x_order R0, x_order2 R0 | DIVERGE(K…) 둘 | 잡힘 |
| tabByReply | x_tab R0 | MISAPPLY(잘못 적용 1) | 잡힘 |
| applyShown | x_dpi R0 | DIVERGE | 잡힘 |
| noMerge | v_draft_two R0 | DIVERGE | 잡힘 |
| neighborNext | x_nb R0·F0, x_nb_dlg R0·F0 | DIVERGE 넷 | 잡힘 |
| dimOnEvict | k8a R0e, k3a R0e | OK 둘(끝 1) | (셈에서 뺌) |

- **27가지(dimOnEvict 뺌) 가운데 26가지가 잡혔고, 못 잡은 것은 retryNoToken 하나입니다.** dimOnEvict 는 v2 에서 흐림이 누름을 막지 않게 되면서 되돌려도 끝이 갈리지 않아 변종 목록에서 뺀 것이고, 오늘도 끝 1 이었습니다.

### 5.4 설계 때 적힌 값과의 대조

| 설계 때 적힌 값 | 근거 | 2026-12-20 | 같은가 |
|---|---|---|---|
| 모형 550번(대본 103개)이 모두 통과 | `설계N_v2_SUMMARY.md` 6절 | 550줄, 대본 103개, 모두 통과 | 같음 |
| 통과 480 + 눈 입력 통과 70, 눈 입력의 끝 2 가 66·끝 3 이 4 | `설계N_v2_DESIGN.md` 7.3 | 480 + 70, 66·4 | 같음 |
| 밟은 상태의 합 1,885,781, 가장 큰 것 352,057(m_export, F0p) | `설계N_v2_DESIGN.md` 7.3 | 1,885,781, 352,057(m_export, F0p) | 같음 |
| 일부러 되돌린 27가지 가운데 26가지를 잡음, 못 잡은 것 retryNoToken | `설계N_v2_SUMMARY.md` 6절, `설계N_v2_DESIGN.md` 7.3 | 27가지 가운데 26가지, retryNoToken | 같음 |
| 가장 긴 묶음 g8 이 66초 | `설계N_v2_DESIGN.md` 7.3 | 85.6초 | **다름(시간만)** |

- 2026-12-18 의 출력 17개(원래 자리의 `out_*.txt`)와 오늘의 출력 17개를 걸린 밀리초 칸만 빼고 견주었더니 모두 글자 그대로 같았습니다. 다른 것은 걸린 시간뿐입니다(위 5.1 표).

### 5.5 시험 파일 `tests/unit/test_order_model_frame.py`

- 같은 PC, 파이썬 3.13.18 에서 잼. 시험 9개(바탕 7묶음 + 변종 1 + node 없음 꾸밈 1).
- node 가 있을 때: 9 passed, pytest 가 적은 시간 8.22초·9.36초·10.38초(세 번). 처음에는 eye 를 방식 넷 모두 돌렸는데 11.63초·16.18초가 나와, 20초에 여유를 두려고 가장 느린 F1 을 뺐습니다.
- PATH 에서 node 를 뺐을 때(변수 없음): 1 passed, 8 skipped, 0.03초.
- PATH 에서 node 를 뺐을 때(`PLANTIMG_REQUIRE_BROWSER=1`): 8 failed, 1 passed, 0.07초. 실패 글은 "node 가 없어 '틀'로 남긴 작은 모형(tools/order_model_N)을 돌릴 수 없습니다. PLANTIMG_REQUIRE_BROWSER=1 이므로 건너뛰지 않습니다."입니다.
- 검토 반영 뒤(변종의 '잡힘'을 바탕 규칙의 통과와 같은 뜻으로 고친 뒤) 같은 PC, 3.13 에서 다시 돌림: 9 passed(`tests/unit/test_launcher_bat.py` 와 함께 28 passed, 7.39초). 기대값은 바꾸지 않았습니다.

## 6. 결과 줄을 읽는 법

한 줄이 '대본 하나 × 방식 하나 × 변종 하나'를 끝까지 다 밟아 본 결과입니다. 칸은 탭으로 나뉜 15개입니다.

| 칸 | 이름 | 뜻 |
|---|---|---|
| 1 | 대본 | 누르는 차례의 이름(예: k1a, x_order, e_unit). 뜻은 `scenarios*.js` 의 주석 |
| 2 | 방식 | 요청·답이 어떻게 닿는지(아래 표) |
| 3 | 변종 | 되돌린 규칙의 이름. `-` 는 규칙 그대로 |
| 4 | states= | 밟은 서로 다른 상태의 수. 60만을 넘으면 멈추고 CAPPED |
| 5 | ends= | 대본을 끝까지 마치고 더 일어날 일이 없는 끝 상태에 닿은 수 |
| 6 | finals= | 끝에서 화면에 보이는 것(창마다의 서명)이 몇 가지인가. 창 하나·눈 입력 없는 대본은 1 이어야 함 |
| 7 | logs= | 서버가 적용한 줄의 열이 몇 가지인가 |
| 8 | ks= | 누름 기록 K(서버가 적용한 줄의 열 + 창마다 화면 안 눈 입력의 기록)가 몇 가지인가 |
| 9 | fnOfLog= | 서버가 적용한 열이 같으면 끝이 늘 같은가 |
| 10 | fnOfK= | K 가 같으면 끝이 늘 같은가 |
| 11 | stuck= | 대본을 다 마치지 못했는데 더 일어날 일이 없는 상태의 수(막힘) |
| 12 | badLog= | 서버가 적용한 열이 그 창이 누른 기록의 앞머리(내용까지)가 아닌 끝의 수(앞머리 어긋남) |
| 13 | misapply= | 누른 것이 다른 대상(다른 표·다른 단위의 칸 등)에 잘못 적용된 수 |
| 14 | ms | 그 줄을 밟는 데 걸린 밀리초(기계마다 다름. 견줄 때 뺌) |
| 15 | 판정 | 아래 표 |

판정(`run.js` 의 `verdict`, 위에서부터 먼저 걸리는 것):

| 판정 | 뜻 |
|---|---|
| CAPPED | 상태가 60만을 넘어 다 밟지 못함 |
| LIVELOCK | 끝에 닿은 길이 하나도 없음 |
| BROKEN | 막힘 또는 앞머리 어긋남이 있음 |
| MISAPPLY | 잘못 적용이 있음 |
| DIVERGE(K 가 같은데 끝이 다름) | 누름 기록이 같은데 끝이 갈림 |
| OK / OK-E(끝 n) | 눈 입력 대본: 끝이 하나면 OK, 여럿이면 OK-E(갈려도 되는 곳에서만 갈림) |
| OK / DIVERGE | 그 밖: 창 하나는 끝이 하나면 OK, 창 둘은 '서버가 적용한 열이 같으면 끝이 같음'이면 OK. 아니면 DIVERGE |

방식(`run.js` 의 `MODES`):

| 방식 | 뜻 |
|---|---|
| R0·R1·R2 | 요청은 누른 때 서버에 닿고, 답과 계산만 뒤바뀌거나 늦거나 잃음. 숫자는 잃는 횟수(0·1·2번) |
| F0·F1·F2 | 요청도 늦고 뒤바뀌고 잃음. 숫자는 잃는 횟수 |
| R0p·F0p·R1p | 위에 '덤 물음'(때가 아니어도 서버에 다시 물음)을 더함 |
| R0e·R0e2·R1e·F0e | 위에 '결과 기억을 아무 때나 잊음'(1번, e2 는 2번)을 더함 |

`IDS3=1` 이면 사진이 둘(A·B)이 아니라 셋(A·B·C)입니다(`model.js` 23줄).

## 7. 이 모형이 말해 주지 않는 것

- **실제 프로그램에서 통하는지.** 규칙을 옮긴 모형이지 실제 코드가 아닙니다. 설계 N v2 는 실제 코드로 지은 적이 없습니다(`설계N_v2_SUMMARY.md` 6절, `REASSESS.md` 12장).
- **입력 목록에 빠진 것이 더 없는지.** v1 은 '없다'고 썼다가 틀렸습니다(`설계N_v2_SUMMARY.md` 6절, `설계N_v2_DESIGN.md` 15.2).
- **고친 v2 를 다른 사람이 다시 깨뜨려 보았는지.** 하지 않았습니다. v1 의 깨뜨림 30건의 고침 가운데 모형에 들어간 것은 8건, 일부만 2건, 글뿐인 것 17건, 해당 없음 3건입니다(`REASSESS.md` 12장).
- **모형에 없는 규칙.** 받아 둠(N7), 줄의 크기 한도(N4), 파일 고르기 창(N18), 되돌리기 100단계, 떠날 때 보내기(N3), 내보내기를 막는 판정(N14), 자로 재기(E5), 글 닫기, 폴더 열기가 한 번만 열리는지. v2 가 더한 규칙 가운데 [여기서 쓰기](N15), 자리 고정(N27), 멈춘 줄의 한도(N28), '잊지 않는 표'(N9), 원본 표지를 둘로 나눔(N11), 글 번호(N17), 요약의 '확인 중'(N20) 등은 글뿐입니다(`설계N_v2_DESIGN.md` 7.3).
- **모형의 크기.** 사진 둘(일부 셋), 물체 다섯, 대본 2~8걸음이고 계산은 한 순간의 사건입니다. 대본은 지난 지적 85건의 갈래마다의 대표이지 하나하나가 아닙니다(`설계N_v2_DESIGN.md` 7.3).
- **서버의 표지 검사.** retryNoToken 을 못 잡은 까닭은, 창 하나에서는 화면의 겹침이 낡은 표지가 서버에 갈 길을 막기 때문입니다. 서버 쪽 검사는 끝에서 끝까지 도는 모형으로는 보이지 않고, 실제 코드에서 줄 적용기의 단위 시험(S3-나)으로 따로 봐야 합니다(`설계N_v2_DESIGN.md` 7.3·8.2).
- **브라우저와 쓰임.** 탭 저장소·닫힐 때 보내기·탭 복제 같은 브라우저의 성질, Windows PC, 실제 사진, 사람 손의 빠르기는 모형에 없고 재지도 않았습니다(`REASSESS.md` 12장).
- **크기와 시간의 어림.** 설계 글의 코드 줄 수·작업 횟수·시험 시간은 모두 어림이고, 이 모형은 그것을 확인해 주지 않습니다(`설계N_v2_SUMMARY.md` 6절).
- **시험 파일이 보는 범위.** `tests/unit/test_order_model_frame.py` 는 20초 안에 끝나게 17묶음 가운데 일부만 돌립니다. 바탕 규칙은 550줄 가운데 186줄(g4·g7·g9·g10 전부, eye 의 방식 셋, 창 둘 대본 넷: g5 의 r7b·k11d·n_take_retry 는 g5 와 같은 방식 다섯, g8 의 m_take 는 방식 R0·R1·F0·F1 넷만이고 덤 물음 R0p·F0p 는 뺌)이고, 변종은 49줄 전부입니다. 나머지 바탕 묶음(g1~g3·g5·g6·g8·g11·evict)은 `run_all.sh` 로 돌려야 봅니다.

## 8. 다시 시작할 때 읽을 곳

사용자께서 '시작'이라고 말씀하시기 전에는 아무것도 하지 않습니다(`REASSESS.md` 9장 첫 줄).

1. `docs/순서문제_다시점검_2026-12-18/REASSESS.md`
   - 9장 '다시 시작한다면': 걸음 가~사(여쭘 → 다시 깨뜨림 → 0단계 → 1~4단계)와 걸음마다의 멈춤 기준, 전체 한도(재수정 두 번, 앱 코드 더함 4,200줄, 전체 시험 20분).
   - 10장 '여쭐 것': 꼭 답을 주셔야 하는 넷(17 다시 시작할지, 18 '끝났다'의 기준, 14·15 앞서 정하신 답과 부딪치거나 넓히는 곳)과 기본값으로 가는 나머지.
   - 8장 '그동안 쓰실 판과 사용 수칙': 수칙 다섯.
2. `docs/순서문제_다시점검_2026-12-18/설계N_v2_DESIGN.md`
   - 9장 '단계 계획': 단계 0~4 표의 '멈춤 기준' 칸, 단계 사이에 지킬 것 셋, 일부러 달라지는 내보내기 다섯 장면.
   - 8장 '끝 신호': 8.1 성질 시험 S1~S6(실제 코드에 겁니다), 8.2 변종(이 모형의 27가지를 실제 코드의 한 줄 바꿈으로 옮김), 8.4 독립 검증의 판정 기준.
   - 7.3 '작은 모형': 이 모형이 무엇을 넓혔고 돌리다 무엇이 나왔는지.
   - 13장 '확인하지 못한 것', 15.2 '말할 수 없는 것'.
3. `docs/순서문제_다시점검_2026-12-18/설계N_v2_SUMMARY.md`: 5절 '단계와 멈춤 기준', 8절 '여쭐 것'(한 장 요약).
