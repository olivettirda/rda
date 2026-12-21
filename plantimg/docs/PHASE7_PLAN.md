<!-- 이 문서는 Phase 7 작업 흐름이 작업 폴더에 쓴 설계 문서(DESIGN_P7.md)를 2026-12-21 저장소로 옮긴 것입니다.
     본문에 나오는 /tmp/claude-0/... 경로와 scratchpad/..., backup_fix/..., refix/... 경로는 그 작업의 임시 폴더라 남지 않습니다. 근거 기록으로만 읽어 주십시오.
     옮기면서 더한 것은 이 머리말과 맨 끝 두 절('구현 중 바꾼 것(화면 쪽)', '재확인 뒤 주 작업자 고침')뿐입니다. -->

# Phase 7 설계: 일괄 처리(모두 분석·명령줄·다시 돌리기)와 결과물 11장 맞춤

- 판: **2판**(2026-12-20). 1판에 대한 비판 C-01~C-24 를 반영했습니다. 1판 원본은 `/tmp/claude-0/s/803465501770/scratchpad/p7/design/DESIGN_P7.before_fix1.md` 이고, 지적마다 받아들였는지와 어떻게 했는지는 맨 끝 **13장 '비판 처리'** 에 있습니다. 본문에서 고친 자리에는 `(C-nn)` 표시를 달았습니다.
- 바탕: 가지 phase7(main e75043b 에서 땀). 이 문서의 줄 번호·함수 이름은 e75043b 기준입니다.
- 읽는 사람: 구현자 둘.
  - **서버 쪽**: `plantimg/app/session.py`·`server.py`·`jobs.py`·`plantimg/export.py`·새 `plantimg/batch.py`, 시험.
  - **화면 쪽**: `plantimg/app/static/index.html`·`app.js`·`app.css`, 흐름 시험 도구.
- 두 구현자가 함께 지켜야 하는 약속은 **[계약]** 표시를 단 절입니다(경로·JSON 키·오류 code·화면 글). 계약을 바꿔야 하면 혼자 바꾸지 말고 보고합니다.
- 화면 글·주석·문서는 한국어 존댓말로 씁니다. 글에 '!'를 쓰지 않습니다.
- 수치(시간·메모리)는 이 문서에서 추정하지 않습니다. 잰 값은 '잰 값' 표시와 함께 적고, 아직 재지 않은 것은 재는 방법만 적습니다.

---

## 0. 한눈에

| 무엇 | 어떻게 |
|---|---|
| 화면 [모두 분석] | 사이드바의 레시피 목록과 사진 목록 사이 `batch-box` 안에 둡니다. 누르면 먼저 계획(몇 장, 건너뛸 것, 못 하는 것)을 받아 확인 상자를 펼칩니다. |
| 서버 구조 | 일괄 작업 하나를 `b<n>` 번호로 만듭니다. 실제 분석은 **사진마다 기존 분석 작업 하나**를 같은 작업 줄(JobQueue)에 차례로 넣어 돌립니다. 한 장이 끝나면 다음 장을 넣습니다. |
| 진행 묻기 | 기존 `GET /api/jobs/<id>` 를 `b<n>` 번호로 부릅니다. 기존 작업 꼴에 `batch` 하위 dict 를 붙여 돌려줍니다. |
| 멈추기 | `POST /api/batch/stop`. 지금 사진까지 분석하고 멈춥니다. |
| 실패 | 한 장이 실패해도 다음 장으로 갑니다. 실패한 사진에는 `batch_error` 를 붙이고, 내보내기에서 빼고 그 수를 알립니다. [다시 시도]는 사진마다 그 사진이 실패한 일괄의 틀로 다시 분석합니다(C-16). |
| 일괄 중 다른 요청 | 바꾸는 요청은 모두 `409 batch_running` 으로 거절합니다. 사진 바꾸기(불러오기)·보기·확대·GET 은 받습니다. |
| 명령줄 | `python -m plantimg.batch <폴더> --recipe <id 또는 .json>` 와 `python -m plantimg.batch --rerun <분석조건.json>`. Flask 없이 같은 Session 과 같은 일괄 핵심을 씁니다. |
| 재현성 | 같은 조건으로 다시 돌리면 `개체별_결과.csv` 가 바이트까지 같고, 시트 1·2 가 `==` 로 같고, 시트 3·json 은 정해 둔 휘발 항목만 빼고 같습니다(4.4절 '재현성의 뜻'). |
| 11장 | 지금 결과물은 11장과 맞습니다. 빠진 시험만 더합니다(5장 표). |

---

## 1. 바꾼 것과 까닭(BRIEF 와 다른 점)

| 번호 | BRIEF | 이 설계 | 까닭 |
|---|---|---|---|
| D1 | 서버 작업 하나(`POST /api/batch`)가 100장을 돌리고, 화면은 그 작업의 진행만 묻는다 | `POST /api/batch` 는 그대로입니다. 다만 서버 안에서는 **사진마다 기존 분석 작업 하나**를 같은 작업 줄에 차례로 넣습니다. 일괄 번호(`b<n>`)는 이 작업들을 묶는 기록입니다. 화면은 `GET /api/jobs/b<n>` 하나만 묻습니다 | 작업 하나가 100장(큰 사진이면 한 장에 20초 넘게 걸림, P7-5 의 잰 값)을 돌리면, 그동안 사진 바꾸기(load 작업)가 끝날 때까지 기다려야 합니다. 일꾼이 하나라서입니다. 사진마다 작업을 나누면 사진 바꾸기가 장과 장 사이에 돕니다. 일꾼은 여전히 하나이므로 큰 사진 둘을 함께 메모리에 올리지 않습니다. 기존 분석 작업 함수(`_analysis_work`/`_analysis_steps`)를 그대로 쓰므로 판 번호·기록·보관본 흐름이 한 장 분석과 같습니다. 새 순서 장치는 없습니다 |
| D2 | 진행 글 '12 / 100 분석함 · 실패 2' | '100장 중 12장 분석함 · 실패 2장' | DESIGN.md 6장의 진행 글 꼴이 'n장 중 k장'입니다. 글 꼴은 DESIGN 을 따릅니다 |
| D3 | 분석조건.json 에 레시피 전체·표본색·축척·경로·SHA 가 있는지 보고 없으면 더한다 | 확인해 보니 **지금 키로 다 있습니다**(4.4절 표, 2026-12-20 탐색 결과). 그래서 화면 내보내기의 json 에는 키를 더하지 않습니다. 다시 돌리기에 필요한 값은 기존 키에서 이끌어 냅니다. 명령줄 결과에만 `batch` 키와 `실패_목록.csv` 를 더합니다 | 화면 내보내기의 json·CSV 는 지문 시험(`test_export_p5_unchanged`, `test_export_p6_unchanged`, `test_app_seed_unchanged_p6`)이 바이트·전체 키로 봅니다. 키를 하나라도 더하면 기존 시험의 기대값을 고쳐야 하는데, 이것은 금지입니다. 엄격 키 시험(`BASE_EXPORT_KWARGS`, `BASE_EXPORT_ENTRY_KEYS`)도 같습니다 |
| D4 | 종료 코드는 정하지 않음 | 0·1·3·4·5·6·130 을 정합니다(4.6절). 2 는 앱과 같이 파이썬·꾸러미 문제입니다 | 무인 처리(예약 실행·배치 파일)에서 결과를 판정하려면 코드가 뜻을 가져야 합니다 |
| D5 | `--rerun` 은 사진 경로를 json 에서 찾는다 | json 의 경로에 사진이 없을 때 쓰는 `--photos <폴더>` 를 더합니다(이름으로 찾고, SHA-256 으로 같은 파일인지 확인) | 결과 폴더를 다른 PC 로 옮겨 재현하는 일이 흔합니다. 경로가 달라도 SHA 가 같으면 같은 사진입니다 |
| D6 | 9900×14000 은 재고 넘치면 주의 | 사진마다 분석 직전에 메모리 주의를 봅니다. 한 번도 열지 않은 사진은 `img.shape` 가 없으므로 **파일 머리에서 가로·세로를 읽는 새 함수**(`plantimg.io.read_image_size`, 픽셀은 읽지 않음)로 크기를 얻어 같은 계산을 합니다(C-09). 주의가 나오면 일괄 기록에 한 번 남겨 화면에 보입니다. 작업은 멈추지 않습니다. 메모리 부족으로 한 장이 실패하면 그 장만 실패이고 다음 장으로 갑니다 | 다음 사진이 더 작을 수 있습니다. 실패 까닭('메모리가 모자랍니다')은 실패 목록에 남습니다. 1판은 `_memory_warnings(img)` 를 그대로 썼는데, 그 함수는 `img.shape` 가 None 이면 빈 목록을 돌려주므로 열지 않은 사진(100장 처리의 대부분)에서 아무 일도 하지 않았습니다 |
| D7 | 일괄 중에는 설정 바꾸기·스포이트·영역 그리기를 막는다 | 그에 더해 물체 빼기·되돌리기·다시 하기·목록에서 빼기·내보내기·레시피 저장·축척 같은 폴더 적용·[다시 읽기]도 막습니다(서버 409, 화면 잠금) | 일괄이 손대는 사진의 판 번호가 도중에 바뀌면 409 가 섞여 원인을 알기 어렵습니다. 막는 범위를 '바꾸는 요청 모두'로 잡으면 규칙이 하나라 글과 까닭이 어긋나지 않습니다(P7-5 의 자주 나온 지적 '안내 글이 까닭과 다름') |
| D8 | (BRIEF 에 없음) | 틀은 지금 사진의 설정입니다. 지금 사진의 레시피가 **세션의 지금 레시피와 다르면 [모두 분석]을 받지 않습니다**(409 `batch_recipe_differs`). 계획에는 레시피가 바뀌는 사진 목록(`recipe_change`)을 넣고 확인 글에 장수를 보입니다(C-12) | PROMPTS 의 '현재 레시피'와 '지금 사진의 레시피'가 갈리면 사용자가 어느 레시피로 100장이 분석되는지 알기 어렵습니다. 막으면 둘이 늘 같습니다. 고치는 길은 이미 있는 [지금 레시피로 다시 분석]이나 레시피 목록 고르기입니다 |
| D9 | (BRIEF 에 없음) | [다시 시도]·[모두 다시 시도]는 일괄 번호를 하나 고르지 않고, **사진마다 그 사진이 실패한 일괄의 틀**을 씁니다(`POST /api/batch {"retry": true, "image_ids": […]}`, 서버가 `batch_failed.batch_id` 로 틀을 찾음)(C-16) | 실패 사진이 서로 다른 일괄에서 왔을 때 한 장씩 다시 시도한 것과 모두 다시 시도한 것의 결과가 같아야 합니다. 서버는 한 번에 일괄 하나만 받으므로 화면이 묶음마다 차례로 보내면 새 순서 장치가 생깁니다. 사진마다 틀을 주는 인자(`templates_by_id`)는 `--rerun` 도 함께 씁니다 |

---

## 2. 서버: 일괄 작업 구조(서버 쪽)

### 2.1 용어

- **일괄(batch)**: [모두 분석] 한 번 또는 명령줄 한 번. 번호는 `b1`, `b2`, … 입니다. 세션마다 1부터 셉니다. 작업 번호(`j<n>`)와 겹치지 않습니다.
- **틀(template)**: 모든 대상 사진에 쓸 분석 설정입니다.
  - `settings`: 사진 설정 dict 의 깊은 사본(`method`, `value`, `given`, `recipe`, `samples`).
  - `part_source`: 배 재는 법. 배 레시피가 아니면 None.
  - 화면에서는 지금 사진의 `img.settings` 와 `self._img_source(img)` 를 씁니다. 명령줄에서는 레시피 기본 설정과 레시피 파일의 표본으로 만듭니다(4.3절).
  - **축척은 틀에 넣지 않습니다.** 사진마다 자기 축척(`img.scale`)을 씁니다.
  - 화면에서 틀을 만들 때 `settings['recipe']` 가 세션의 지금 레시피 id(`self._recipe_id(self.recipe)`)와 다르면 409 `batch_recipe_differs` 입니다(D8, C-12).
    - `TEXT['batch_recipe_differs']` = ("지금 사진의 레시피('%s')가 지금 레시피('%s')와 달라 모두 분석을 시작하지 않았습니다.", "레시피 목록에서 레시피를 고르거나 [지금 레시피로 다시 분석]을 누른 뒤 다시 해 주십시오.")
    - 다시 시도(`retry`)와 명령줄은 이 검사를 하지 않습니다(틀을 지금 사진에서 만들지 않음).
- **대상(targets)**: 이번 일괄이 분석할 사진 번호 목록입니다. 순서는 사진 목록 순서입니다.

### 2.2 세션 상태(새로 더함)

```python
self._batch_serial = 0
self.batches = {}          # 'b1' -> _Batch
self.batch_active = None   # 돌고 있는 일괄 번호 또는 None
```

`_Batch` 의 칸(파이썬 클래스, `__slots__`):

- `id`, `template`(위 dict. 다시 시도·`--rerun` 처럼 사진마다 틀이 다르면 None), `templates`(사진 번호 → 틀. 늘 채움: 틀이 하나면 모든 대상이 같은 dict 를 가리킴), `template_from`(`{'id','name'}` 또는 명령줄이면 None), `retry_from`(다시 시도면 틀을 가져온 일괄 번호의 정렬된 목록, 아니면 빈 목록)(C-16)
- `before_photo`: 명령줄 시험용 관문 함수 또는 None(4.6 의 Ctrl+C 시험, C-15). 화면 경로는 늘 None
- `targets`: 사진 번호 목록, `remaining`: 아직 넣지 않은 번호(deque)
- `analyzed`: 사진 번호 목록, `failed`: `[{id, name, code, message, advice, (detail)}]`, `skipped`: `[{id, name, code, reason}]`(시작한 뒤 목록에서 사라진 사진 등. 보통 비어 있음)
- `current`: `{'id','name','job_id'}` 또는 None
- `stop_requested`(bool), `stopped`(bool), `status`(`'running'|'done'|'error'`), `error`(dict 또는 None)
- `warnings`: 화면에 보일 주의 글 목록(같은 글은 한 번만)
- `started`, `finished`: `time.monotonic()`
- `cond`: 끝남을 기다리는 `threading.Condition`(세션 잠금 `self.lock` 위에 만듭니다. 명령줄의 `wait_batch` 가 씁니다)

사진 상태(`ImageState`)에 한 칸을 더합니다.

- `batch_failed`: None 또는 `{'batch_id', 'code', 'message', 'advice', ('detail')}`
- 그 사진의 분석이 끝나 보관본이 새로 생기면(일괄이든 한 장 분석이든) `_analysis_steps` 의 마지막 잠금 안에서 None 으로 지웁니다.

일괄이 넣은 분석 작업의 `img.pending` 에는 `'batch_id'` 키를 더합니다(`pend['kind'] == 'batch'` 일 때만). 화면이 일괄의 사진 작업을 따라가지 않게 `_info` 가 이 값을 내보냅니다(2.4 (마), C-03).

### 2.3 대상 고르기 규칙(계획과 시작에 같은 함수)

`_batch_plan(templates_by_id, image_ids=None)` 이 사진마다 아래 순서로 판정합니다. `templates_by_id` 는 사진 번호 → 틀입니다(틀이 하나면 모두 같은 dict). 아래의 `template` 은 그 사진의 틀입니다. 상태를 바꾸지 않습니다.

1. `img.pending is not None`(분석 중) → **건너뜀** `busy`.
   - 글: "분석이 끝나지 않은 사진이라 넣지 않았습니다."
   - 일괄 중에는 다른 분석 요청을 받지 않으므로 보통 생기지 않습니다.
2. **이미 같은 설정으로 분석함** → **건너뜀** `already`. 조건은 모두입니다.
   - `img.analysis is not None`
   - `img.status() == 'analyzed'`
   - 보관본 `arch['settings'] == template['settings']`(dict 그대로 `==`)
   - `template['part_source'] is None` 또는 `self._img_source(img) == template['part_source']`
   - 글: "이미 같은 설정으로 분석한 사진이라 건너뛰었습니다."
3. `self._validate_settings(template['settings'], img.scale['mm_per_px'])` 가 SessionError 를 내면 → **못 함**. 그 오류의 code·message·advice 를 그대로 씁니다.
   - 예: 축척이 없는 사진에 최소 면적(mm²)을 쓰면 `min_area_needs_scale`.
4. 나머지 → **대상**.
   - 대상 가운데 `self._recipe_of(self._photo_settings(img))` 의 id 가 틀의 `settings['recipe']` 와 다른 사진은 `recipe_change` 목록에도 넣습니다(대상에서 빼지 않음. 10장 Q15, C-12).

- 틀 자체가 분석할 수 없으면(`_can_analyze(settings, part_source)` 가 거짓) 계획·시작 모두 한 장 분석과 같은 오류(400 `no_category` 또는 `samples_missing`, `missing` 함께)를 냅니다.
- 판정에 쓰는 함수는 한 장 분석이 쓰는 것과 같습니다. 그래서 한 장 분석과 판단이 달라지지 않습니다.

### 2.4 경로와 JSON **[계약]**

모든 경로는 기존 보안(Host 검사, 토큰 머리글, Origin)을 그대로 거칩니다. 오류 꼴도 기존과 같습니다(`{'error': {'code','message','advice',(…)}}`).

#### (가) `GET /api/batch/plan?image_id=<지금 사진 번호>`

200 응답:

```json
{
  "image_id": "p3", "version": 7,
  "recipe_id": "seed_shape", "recipe_name": "종자 형태",
  "method_text": "Otsu 자동",
  "part_source": null,
  "targets": [{"id": "p1", "name": "현미 001.png"}],
  "already": [{"id": "p2", "name": "현미 002.png"}],
  "cannot": [{"id": "p9", "name": "현미 009.png", "code": "min_area_needs_scale",
              "reason": "…", "advice": "…"}],
  "busy": [],
  "recipe_change": [{"id": "p7", "name": "잎 007.png", "recipe_name": "잎 면적·형태"}],
  "no_scale": 3,
  "unit_mixed": true,
  "warnings": ["남은 메모리가 분석에 필요한 양보다 적어 보입니다. 다른 프로그램을 닫은 뒤 분석해 주십시오."]
}
```

- `method_text`: 임계값 방법 글입니다. 'Otsu 자동', 'Triangle 자동', '수동 3.0', 표본색 레시피면 '표본색'. 서버가 만들어 줍니다. 화면이 따로 만들지 않습니다.
- `recipe_change`: 대상 가운데 지금 설정의 레시피가 틀의 레시피와 다른 사진입니다. `recipe_name` 은 그 사진의 지금 레시피 이름입니다(C-12).
- `no_scale`: 대상 가운데 축척이 없는(`mm_per_px is None`) 장수입니다. **이미 읽기에 실패한 것으로 아는 사진(`img.error` 가 있거나 `img.resolution_error` 가 있음)은 세지 않습니다**(C-05). 열지 않은 사진이 읽을 수 있는 파일인지는 분석해 봐야 알므로, 이 수는 '파일에 해상도가 적혀 있지 않은 사진'의 수이고 화면 글도 그렇게 적습니다(6.3).
- `unit_mixed`: 대상·이미 분석함 사진에 mm 와 px 가 섞이면 true 입니다. `no_scale` 과 같은 사진을 뺍니다.
- `warnings`: 대상 가운데 메모리 주의를 내는 사진이 하나라도 있으면 그 글 하나입니다(C-09).
  - 크기는 `img.shape` 가 있으면 그것, 없으면 새 함수 `plantimg.io.read_image_size(path)` 로 파일 머리에서 읽은 (세로, 가로)입니다. 머리를 읽지 못하면(깨진 파일) 그 사진은 보지 않습니다.
  - 계산은 기존 `_memory_warnings(img)` 의 몸통을 크기 인자로 떼어 낸 `_memory_warnings_for(shape)` 입니다. `_memory_warnings(img)` 는 `img.shape` 로 그 함수를 부르게만 바꾸고 동작은 그대로입니다.
  - `read_image_size` 는 `plantimg/io.py` 의 기존 머리 읽기(`_png_scan`·`_jpeg_scan`·`_tiff_scan`, BMP 는 머리 54바이트)를 씁니다. 픽셀은 읽지 않습니다. 읽은 값은 `img` 에 적지 않습니다(축척·분석조건.json 이 바뀌지 않게). GET 이 상태를 바꾸지 않는 규칙도 지킵니다.
- 오류:
  - 404 `not_found_image`(기존 `Session._img` 의 code, C-18)
  - 409 `batch_running`(아래 2.6)
  - 409 `busy`: 지금 사진에 기다리는 분석이 있음. 글은 기존 `TEXT['busy']`.
  - 409 `batch_recipe_differs`: 지금 사진의 레시피가 세션의 지금 레시피와 다름(2.1, D8).
  - 400 `no_category`·`samples_missing`: 틀을 분석할 수 없음.

#### (나) `POST /api/batch`

몸통(둘 가운데 하나):

```json
{"image_id": "p3", "base_version": 7, "image_ids": ["p1", "p4", "p5"]}
{"retry": true, "image_ids": ["p9", "p12"]}
```

- 첫 꼴(새 일괄):
  - 틀은 `image_id` 사진에서 만듭니다. `base_version` 이 다르면 409 `version_conflict` 입니다(기존과 같이 `state` 함께). 레시피가 세션의 지금 레시피와 다르면 409 `batch_recipe_differs` 입니다(D8).
  - `image_ids` 는 화면이 계획에서 받은 `targets` 입니다. 서버는 이 목록만 대상으로 삼고, 2.3절로 다시 판정합니다.
    - 그사이 '이미 분석함'이 된 사진은 건너뜁니다.
    - '못 함'이 된 사진은 실패로 넣습니다.
    - 계획에 없던 사진은 넣지 않습니다.
  - 이렇게 하면 확인 상자에 적힌 장수보다 많이 분석하는 일이 없습니다.
- 둘째 꼴(다시 시도, D9, C-16):
  - 사진마다 그 사진의 `batch_failed.batch_id` 일괄에서 **그 사진에 쓴 틀**(`batches[bid].templates[iid]`)을 씁니다. 지금 사진의 설정이 아닙니다. 그래서 [다시 시도]를 한 장씩 누른 결과와 [모두 다시 시도]의 결과가 같습니다.
  - `batch_failed` 가 없는 사진(그사이 성공함)은 건너뜀 `not_failed`("실패한 사진이 아니라 넣지 않았습니다.")입니다.
  - `base_version` 은 받지 않습니다. 틀을 만들 사진이 없기 때문입니다.
  - `image_ids` 의 사진은 2.3절로 판정합니다(사진마다 자기 틀로).
  - 만든 일괄의 `retry_from` 은 쓴 일괄 번호의 정렬된 목록입니다.
  - `retry` 가 true 가 아니거나 `image_ids` 가 문자열 목록이 아니면 400 `bad_batch_body` 입니다.
- 계획의 `cannot`(못 함) 사진도 `image_ids` 에 넣어 보내면, 서버가 시작할 때 곧바로 실패로 적습니다(`batch_failed` 를 붙임). 화면은 계획의 `targets` 와 `cannot` 를 합쳐 보냅니다. 그래야 못 한 사진이 실패 목록에 남고 내보내기에서 빠집니다.
- 202 응답:

```json
{"job_id": "b1", "batch_id": "b1", "total": 12,
 "targets": [{"id": "p1", "name": "…"}], "skipped": [{"id": "p2", "name": "…", "code": "already", "reason": "…"}],
 "failed_now": [{"id": "p9", "name": "…", "code": "…", "message": "…", "advice": "…"}],
 "warnings": []}
```

- `total` 은 대상 수와 `failed_now` 수의 합입니다. 진행 글의 '100장'이 이 수입니다.
- 대상이 하나도 없고 `failed_now` 도 없으면 400 `no_images` 입니다. 글은 "분석할 사진이 없습니다." / "모두 지금 설정으로 분석했습니다." 이고, `skipped` 를 함께 보냅니다.
- 다른 일괄이 돌고 있으면 409 `batch_running` 입니다.

#### (다) `POST /api/batch/stop`

- 몸통: `{"batch_id": "b1"}`
- 200 응답: `{"batch_id": "b1", "stopping": true}`
  - 이미 끝났으면 `stopping: false` 이고 오류가 아닙니다.
- 모르는 번호면 404 `unknown_job` 입니다.

#### (라) `GET /api/jobs/b<n>`(기존 경로)

`Session.job(job_id)` 가 `b` 로 시작하는 번호면 `self.batches` 에서 찾아 아래 꼴을 돌려줍니다. 기존 작업 꼴의 키를 모두 가집니다.

```json
{"id": "b1", "kind": "batch", "image_id": null,
 "status": "running", "step": 14, "steps": 100,
 "text": "현미 015.png 를 분석하고 있습니다",
 "progress_text": "100장 중 12장 분석함 · 실패 2장",
 "elapsed_s": 31.2,
 "batch": {
   "total": 100, "analyzed": 12, "failed": 2, "skipped": 0, "done": 14,
   "current": {"id": "p15", "name": "현미 015.png"},
   "analyzed_ids": ["p1", "…"],
   "failures": [{"id": "p4", "name": "깨진 사진.png", "code": "unreadable", "message": "…", "advice": "…"}],
   "not_done": [],
   "stop_requested": false, "stopped": false,
   "warnings": [], "retry_from": []
 }}
```

- `status`: `'running'` 또는 `'done'` 입니다. 멈춰서 끝나도 `'done'` 이고 `batch.stopped` 가 true 입니다.
  - 일괄 구동 자체가 뜻밖의 오류로 끊기면 `'error'` 이고, `error` 는 기존 `internal` 꼴입니다.
  - `'queued'`·`'superseded'` 는 쓰지 않습니다.
- `step` = `batch.done`(분석함 + 실패 + 시작 뒤 건너뜀), `steps` = `batch.total`.
- `done` 이면 `result` 키에 `batch` 와 같은 dict 를 한 번 더 넣습니다. 기존 작업 꼴과 맞추기 위함입니다.
- `not_done`: 멈췄을 때 분석하지 않고 남은 사진 `[{id, name}]` 입니다.
- `progress_text` 는 서버가 만듭니다. **화면은 이 글을 그대로 한 줄로 보이고 앞뒤에 아무것도 덧붙이지 않습니다**(C-14). 꼴은 아래 표 하나로 정합니다. `<n>` 은 total, `<k>` 는 analyzed, `<f>` 는 실패 수입니다.

| 때 | `progress_text` |
|---|---|
| 도는 중, 실패 0 | `<n>장 중 <k>장 분석함` |
| 도는 중, 실패 있음 | `<n>장 중 <k>장 분석함 · 실패 <f>장` |
| 멈추기를 누른 뒤 아직 도는 중 | 위 글 + ` · 멈추는 중` |
| 끝남 | 위 글(멈추는 중 빼고) + ` · 마쳤습니다` |
| 멈춰서 끝남(`stopped` true) | 위 글(멈추는 중 빼고) + ` · 멈췄습니다` |
| 구동 오류(`status` 'error') | 위 글(멈추는 중 빼고) + ` · 끊겼습니다` |

  - 서버 상수: `BATCH_PROGRESS_TEXT = '%d장 중 %d장 분석함'`, `BATCH_FAILED_TEXT = ' · 실패 %d장'`, `BATCH_TAIL_TEXT = {'stopping': ' · 멈추는 중', 'done': ' · 마쳤습니다', 'stopped': ' · 멈췄습니다', 'error': ' · 끊겼습니다'}`. 화면(app.js)에는 이 글들이 없어야 합니다(정적 시험 7.5).
  - '마쳤습니다'·'멈췄습니다' 는 이 상수 말고 어디에도 없습니다. 그래서 한 줄에 두 번 나오지 않습니다.

#### (마) 기존 응답에 더하는 키(해당할 때만) **[계약]**

| 어디 | 키 | 언제 |
|---|---|---|
| `GET /api/state` | `batch`: 마지막 일괄의 (라) `batch` dict 에 `id`, `status` 를 더한 것 | 이 세션에서 일괄을 한 번이라도 시작했을 때만. 처음 연 세션에는 키가 없습니다 |
| `GET /api/state` 의 `images[]`(brief) | `batch_error`: `{'batch_id','code','message','advice'}` | 그 사진에 `batch_failed` 가 있을 때만 |
| `GET /api/images/<id>`(info) | `batch_error`: 위와 같음 | 같음 |
| `GET /api/images/<id>`(info) | `pending_batch`: 일괄 번호(`'b1'`) | 그 사진의 `img.pending` 이 일괄이 넣은 작업일 때만(`pend['kind'] == 'batch'`). 이때도 `pending_job`·`busy` 는 기존대로 채웁니다(C-03) |

- 엄격 키 시험(`BASE_INFO_KEYS | {"thin"}` 등)은 일괄을 하지 않는 세션에서 돌므로 그대로 통과해야 합니다.
- **값이 None 이나 빈 목록인 키를 두지 않습니다.**

### 2.5 진행 구동(사진마다 작업 잇기)

```text
_start_batch(templates_by_id, image_ids, retry_from=(), template_from=None, before_photo=None)   # 잠금 안
  ├─ 2.3 판정 → targets / skipped / failed_now
  ├─ failed_now 사진에 batch_failed 를 붙임
  ├─ self.batch_active = bid
  └─ _batch_next(batch)

_batch_next(batch)                                     # 잠금 안에서만 부름
  loop:
    stop_requested 이거나 remaining 이 비었으면 → _batch_finish(batch); return
    iid = remaining.popleft()
    사진이 목록에 없으면 → skipped 'removed' 에 넣고 continue
    t = batch.templates[iid]
    _validate_settings(t.settings, img.scale) 가 실패하면 → failed 에 넣고 batch_failed 를 붙인 뒤 continue
    job_id = _submit_batch_analysis(batch, img, scale=deepcopy(img.scale), settings=deepcopy(t.settings))
    batch.current = {...}; return
```

- **배 재는 법은 분석 전에 맞추지 않습니다**(C-01). 1판은 여기서 맞췄는데, 영역 파일이 있고 한 번도 연 적 없는 사진은 분석 **뒤**에 `_analysis_steps` → `_attach_region_file` 이 `img.part_source='draw'` 를 넣어서, '색으로' 틀이 말없이 '직접 그리기'로 바뀌었습니다(비판 실험 exp3: 분석 전 color, 분석 뒤 draw, 기록 항목은 '분석' 하나). 그래서 맞추기는 아래 `_batch_photo_work` 의 성공 가지 한 곳에서만 합니다.
  - 분석 결과(보관본의 `parts`)는 배 재는 법과 상관없이 같습니다. `_measure_parts` 는 색으로 잰 값을 늘 재고, 직접 그린 값은 `_parts_now` 가 지금 영역으로 다시 셉니다(Phase 6 설계 3.11). 그래서 분석 뒤에 맞춰도 값이 틀의 방법을 따릅니다.
  - 표본이 모자란지의 판정(`_missing_for`)은 틀의 `part_source` 로 합니다(2.3·`_can_analyze`). 분석 작업(`_analysis_steps`)은 이 판정을 하지 않으므로 분석 중 사진의 배 재는 법이 틀과 달라도 분석은 됩니다.
- `_submit_batch_analysis` 는 `_submit_analysis` 와 같습니다. 다른 점은 셋입니다.
  - `pend['kind'] = 'batch'`, `pend['batch_id'] = batch.id`
  - 작업 함수가 `lambda report: self._batch_photo_work(batch.id, img.id, holder, report)`
  - 기존 `_submit_analysis` 는 고치지 않습니다. 두 함수가 같은 몸통을 쓰게 하려면 기존 함수에 `work=None` 같은 선택 인자를 더해도 됩니다. 다만 기존 부르는 곳의 동작은 그대로여야 합니다.
- `_batch_photo_work(bid, iid, holder, report)`, 일꾼 스레드에서 돕니다:
  1. **메모리 주의**(잠금 밖, C-09): 크기 = `img.shape` 또는 `plantimg.io.read_image_size(path)`(머리만 읽음, 실패하면 건너뜀). `_memory_warnings_for(크기)` 가 주의를 내면 잠금 안에서 `batch.warnings` 에 더합니다(같은 글은 한 번). 작업은 계속합니다.
  2. `batch.before_photo` 가 있으면 `before_photo(순번)` 을 부릅니다(명령줄 시험 관문, 4.6, C-15). 화면 경로는 늘 None 입니다.
  3. `out = self._analysis_work(iid, holder, report)` 를 `try` 로 감쌉니다(성공 가지를 한 뒤 `out` 을 돌려줌). **직접 그리기 영역 미리 붙이기는 하지 않습니다**(C-02. 1판의 근거 '처음 분석한 사진의 배 칸이 비게 됨'은 사실과 달랐습니다. 분석 뒤 붙은 영역은 `_parts_now`·`_export_parts_entry` 가 압축 라벨로 다시 셉니다. 비판 실험 exp3 에서 영역 파일만 있고 연 적 없는 사진의 CSV 배면적 칸이 찼습니다). 영역 파일은 기존 Phase 6 흐름(분석 뒤 `_attach_region_file`)대로 붙습니다.
     - 성공하면 잠금 안에서 아래를 차례로 합니다.
       - `batch.analyzed` 에 더합니다(`batch_failed` 는 `_analysis_steps` 가 지움).
       - **배 재는 법 맞추기**(C-01): 그 사진의 틀에 `part_source` 가 있고(배 레시피) `self._img_source(img) != 틀의 part_source` 이면, 기존 `_set_part_source` 와 같은 기록 항목 `{'kind':'part_source', 'text': PART_SOURCE_TEXT[s], 'source_before': img.part_source, 'source_after': s}` 를 `_accept_regions(img, entry)` 로 넣습니다(판 번호 +1). 이 자리는 분석과 영역 파일 붙이기가 모두 끝난 뒤이므로, 영역 파일 때문에 바뀐 값도 틀로 되돌립니다. 기록에는 '모두 분석' 다음에 '배 재는 법: …' 항목이 남아 되돌릴 수 있습니다.
     - 예외가 나면 `err = jobs.describe_error('analyze', exc)` 로 오류 dict 를 만듭니다.
       - `describe_error` 는 새 공개 함수입니다. 지금 `JobQueue._run` 의 except 가지들을 그대로 옮기고, `_run` 도 이 함수를 쓰게 합니다. 동작은 같아야 합니다.
       - 잠금 안에서 `batch.failed` 에 `{id, name, **err}` 를 더하고, `img.batch_failed = {'batch_id': bid, **err}` 를 붙인 뒤 예외를 다시 냅니다. 그래서 그 사진 작업의 상태는 기존과 같이 `error` 입니다.
       - `Superseded` 도 실패로 적습니다(code `superseded`, 글 "더 새 요청이 있어 이 사진은 분석하지 않았습니다."). 일괄 중에는 다른 분석을 받지 않으므로 생기지 않아야 합니다.
  4. `finally:` 잠금 안에서 `batch.current = None` 으로 두고 `_batch_next(batch)` 를 부릅니다.
     - `self.jobs.submit` 이 `RuntimeError`(작업 줄이 닫힘)를 내면 `_batch_finish(batch)` 로 끝냅니다.
     - 그 밖의 뜻밖의 예외면 `batch.status='error'` 로 끝냅니다.
- `_analysis_steps` 의 기록 글 가지에 하나를 더합니다: `pend['kind'] == 'batch'` → `BATCH_HISTORY_TEXT = '모두 분석'`. 기록 항목의 `kind` 는 `'batch'` 이고, 되돌리기는 기존 스냅숏 가지를 탑니다.
- `_batch_finish(batch)`:
  - `status='done'`, `stopped = stop_requested and bool(remaining)`
  - `not_done` = 남은 번호의 `{id, name}`
  - `finished` 를 적고, `batch_active=None`, `cond.notify_all()`
- **사진 바꾸기와의 차례**: 화면이 사진 k 분석 중에 다른 사진을 고르면, load 작업이 줄에 들어갑니다. 사진 k+1 작업은 사진 k 작업이 끝날 때(finally) 넣으므로 load 가 먼저 돕니다. 따로 순서 장치를 두지 않습니다.
- **지금 사진**: 대상에 지금 사진이 있으면 `_analysis_steps` 가 캐시의 원본을 씁니다(기존 그대로). 다른 사진은 파일을 새로 읽고, 분석 뒤 원본을 버리고, 라벨은 압축본만 남깁니다(기존 그대로, R-05). 일괄이 새 메모리 보관을 만들지 않습니다.
  - 다만 지금 사진의 원본·피라미드 캐시는 일괄이 다른 큰 사진을 읽어 분석하는 동안에도 그대로 남습니다(기존 규칙). 그래서 그동안 최대 메모리는 '분석 한 장'에 '지금 사진 캐시'가 더해집니다. 이 경우를 8장 B5 로 잽니다(C-10).
  - 사진마다 보관본은 기존 상한 `ARCHIVE_LIMIT`(10벌)까지 남습니다. [모두 분석]을 설정을 바꿔 되풀이하면 장수 × 벌수로 늡니다. 8장 B7 로 재고, 상한을 낮출지는 10장 Q14 로 정합니다(C-10).

### 2.6 일괄 중 다른 요청 **[계약]**

- 새 도움 함수 `_check_no_batch()`(잠금 안): `self.batch_active` 가 있으면 아래 오류를 냅니다.
  - `SessionError('batch_running', TEXT['batch_running'], status=409, extra={'batch_id': …})`
  - `TEXT['batch_running']` = ("모두 분석하는 중이라 받지 않았습니다.", "[멈추기]를 누르거나 모두 분석이 끝난 뒤 다시 해 주십시오.")
- 판 번호 확인보다 **먼저** 봅니다. 까닭이 판 번호 충돌로 잘못 보이지 않게 하기 위함입니다.

| 요청 | 일괄 중 |
|---|---|
| `POST /api/images/<id>/analyze` | 409 batch_running |
| `PUT /api/images/<id>/scale`, `POST …/scale/apply-folder` | 409 |
| `PUT /api/recipe`, `POST /api/images/<id>/recipe` | 409 |
| `POST /api/images/<id>/samples` | 409 |
| `POST /api/images/<id>/regions`(영역·배 재는 법) | 409 |
| `POST /api/images/<id>/edit`, `…/undo`, `…/redo` | 409 |
| `POST /api/images/<id>/remove`(목록에서 빼기) | 409 |
| `POST /api/export` | 409 |
| `POST /api/recipes`(내 레시피 저장) | 409 |
| `POST /api/batch`(새 일괄) | 409 |
| `POST /api/images/<id>/load`(사진 바꾸기) | **받음** |
| `POST /api/images/<id>/load` 에 `reload: true`([다시 읽기]) | 409 batch_running. 다시 읽기는 파일이 바뀌었으면 분석·기록을 지우는(`_reset_changed`) 바꾸는 요청이기 때문입니다. 경로는 같으므로 막음은 `request_load` 의 `reload` 가지에서 합니다(1판에 없던 것, 12장) |
| `POST /api/open`(사진 더 열기) | **받음**. 새 사진은 이번 일괄의 대상이 아닙니다 |
| 모든 GET(상태·사진·타일·결과·윤곽·겹쳐 보기·작업), 대화상자, 폴더 열어 보기, `POST /api/batch/stop` | **받음** |

- 경로는 server.py 의 실제 경로입니다(e75043b 에서 확인).
  - 막는 메서드: `request_analysis`, `set_scale`, `apply_scale_to_folder`, `set_recipe`, `set_image_recipe`, `samples`, `regions`, `edit`, `undo`, `redo`, `remove_image`, `request_export`, `save_recipe`, `start_batch`, `request_load`(reload 가 참일 때만)
  - 서버 쪽은 이 메서드들의 맨 앞(잠금 안)에 `_check_no_batch()` 를 넣습니다.
- **빠뜨림을 잡는 구조 시험**(C-21): `server.py` 에 두 상수를 둡니다.
  - `BATCH_BLOCKED_ROUTES`: 일괄 중 409 인 (메서드, 경로 규칙) 목록
  - `BATCH_ALLOWED_ROUTES`: 일괄 중에도 받는 (메서드, 경로 규칙) 목록(`/api/open`, `/api/images/<id>/load`, `/api/dialog`, 폴더 열어 보기 경로, `/api/batch/stop` 등 e75043b 의 실제 경로 이름 그대로)
  - 시험은 Flask `app.url_map` 의 POST·PUT·DELETE 규칙을 모두 모아, 각 규칙이 두 목록 가운데 **정확히 하나**에 있는지 봅니다. 그리고 `BATCH_BLOCKED_ROUTES` 의 경로마다 실제로 일괄 중 요청을 보내 409 `batch_running` 을 받는지 봅니다(손으로 적은 parametrize 가 아니라 상수에서 만듦). 새 경로를 더하고 목록에 넣지 않으면 앞 시험이, 목록에는 넣고 `_check_no_batch` 를 빠뜨리면 뒤 시험이 실패합니다.

### 2.7 내보내기에서 실패 사진 빼기

`request_export` 의 사진 판정 맨 앞에 가지 하나를 더합니다.

- `img.batch_failed is not None` 이면 left_out 에 넣습니다.
  - code: `batch_failed_left_out`
  - 글: `TEXT['batch_failed_left_out']` = ("모두 분석에서 실패한 사진이라 넣지 않았습니다.", "실패 목록에서 [다시 시도]를 누르거나 이 사진을 따로 분석해 주십시오.")
  - `image_ids` 를 주지 않은 내보내기에서도 넣습니다.
- 앞선 분석의 보관본이 남아 있어도 넣지 않습니다. 이번 설정으로 분석하지 못한 사진을 예전 값으로 섞지 않기 위함입니다.
- 화면은 기존 left_out 알림('N장은 빠졌습니다.')과 노트로 수를 보입니다(6.7절).
- 일괄을 하지 않은 세션은 이 가지를 지나지 않습니다. 그래서 지문 시험이 그대로입니다.

### 2.8 메모리

- 원본 RGB 와 피라미드는 지금 사진의 것만 `_cache` 에 둡니다(기존).
- 일괄로 분석한 다른 사진은 보관본만 남깁니다(라벨 압축본, 윤곽, 기하, 행, 겹쳐 보기 PNG).
- 일꾼이 하나이므로 큰 사진 분석은 한 번에 하나입니다. P7-5 의 잰 값으로 큰 사진 한 장 분석이 약 2 GB 입니다.
- 화면 경로에서는 지금 사진의 원본·피라미드 캐시가 그 위에 더해집니다(2.5 '지금 사진'). 보관본은 사진마다 최대 10벌 남습니다. 둘 다 8장에서 잽니다(C-10).
- 잰 값(비판 실험 exp2, 1600×1100·물체 40개, seed_shape): 보관본 한 벌이 packed 42,306 B, outlines 33,184 B, result(pickle) 27,256 B 이고, 열두 번 분석하면 10벌이 남았습니다. 큰 사진의 한 벌 크기는 아직 재지 않았습니다(8장 B6).
- 내보내기는 기존과 같이 사진마다 라벨을 풀고 버리며 QA 그림을 그립니다.
- 시간·메모리는 8장의 방법으로 재서 보고합니다.

### 2.9 세션 닫기

- `Session.close()` 는 기존대로 작업 줄을 닫습니다.
- 다음 `_batch_next` 의 `submit` 이 `RuntimeError` 를 내면 일괄을 끝냅니다(`stopped=True`).
- `wait_batch` 를 기다리던 쪽은 `cond` 로 깨어납니다.

---

## 3. 일괄 핵심 함수(서버·명령줄이 함께 씀, 서버 쪽)

화면 경로와 명령줄이 같은 함수를 부릅니다. 그래서 두 길의 결과가 달라지지 않습니다.

| 함수 | 하는 일 |
|---|---|
| `Session.batch_plan(image_id)` | 2.4 (가). 지금 사진에서 틀을 만들어 `_batch_plan` 결과를 돌려줌 |
| `Session.start_batch(body)` | 2.4 (나). 두 꼴을 받아 사진마다 틀을 정한 뒤 `_start_batch` 를 부름 |
| `Session._start_batch(templates_by_id, image_ids, retry_from=(), template_from=None, before_photo=None)` | 2.5. `templates_by_id` 는 사진 번호 → 틀입니다(늘 사진마다 줌. 틀이 하나인 새 일괄은 `{iid: 틀 for iid in image_ids}` 로 줌). 명령줄은 이 함수를 바로 부름(틀을 직접 줌) |
| `Session._memory_warnings_for(shape)` | 2.4 (가)·2.5. 기존 `_memory_warnings(img)` 의 몸통(C-09) |
| `plantimg.io.read_image_size(path)` | 파일 머리에서 (세로, 가로). 픽셀을 읽지 않음. 읽지 못하면 None(C-09) |
| `Session.stop_batch(body)` | 2.4 (다) |
| `Session.wait_batch(batch_id, timeout=None)` | 끝날 때까지(또는 timeout) 기다렸다가 (라)의 꼴을 돌려줌. 명령줄과 시험용 |
| `Session.batch_template_for(recipe_id, samples=None, part_source=None)` | 명령줄용. `default_settings(recipe)` 에 표본을 넣은 틀 |
| `jobs.describe_error(kind, exc)` | 예외 → 오류 dict(`JobQueue._run` 의 except 가지를 옮김) |

server.py 에 경로 셋을 더합니다.

- `GET /api/batch/plan` → `session.batch_plan(request.args.get('image_id'))`
- `POST /api/batch` → `session.start_batch(body)`, 202
- `POST /api/batch/stop` → `session.stop_batch(body)`

`GET /api/jobs/<id>` 는 고치지 않습니다. `Session.job` 이 `b` 번호를 다룹니다.

---

## 4. 명령줄 `python -m plantimg.batch`(서버 쪽)

### 4.1 파일과 들여오기

- 새 파일은 `plantimg/batch.py` 하나입니다. `main(argv=None) -> int` 와 `if __name__ == '__main__': sys.exit(main())` 를 둡니다.
- 들여오는 것은 `plantimg.app.session.Session`, `plantimg.app.jobs.JobQueue`, `plantimg.app.paths`, `plantimg.app.__main__` 의 `say`·`_Parser`·`missing_packages`·`broken_packages` 입니다. 앞의 셋은 Flask 를 들여오지 않습니다(`plantimg/app/__init__.py` 는 비어 있음).
- 콘솔 출력은 앱의 `say()` 를 씁니다. cp949 콘솔에서도 깨지지 않습니다.
- 꾸러미 확인(`missing_packages`/`broken_packages`)은 앱과 같은 글과 종료 코드 2 를 씁니다. 다만 **Flask 는 빼고 봅니다**(C-24).
  - 앱의 `REQUIRED_MODULES` 에는 Flask 가 있고, `broken_packages` 는 실제로 들여옵니다. 그대로 쓰면 Flask 가 없는 PC 에서 명령줄도 종료 2 가 됩니다.
  - `broken_packages(modules=…)` 는 이미 `modules` 인자를 받습니다. `missing_packages(find_spec=None, modules=None)` 에도 같은 인자를 더합니다. 기본값 None 이면 지금처럼 `REQUIRED_MODULES` 를 봅니다(앱 동작·기존 시험 그대로).
  - `plantimg/batch.py` 는 `CLI_MODULES = tuple(m for m in REQUIRED_MODULES if m[0] != 'flask')` 를 두 함수에 넘깁니다.
  - 시험: `sys.modules['flask'] = None` 으로 Flask 들여오기를 막은 하위 프로세스에서 `python -m plantimg.batch --help` 가 종료 0 이고, 작은 폴더 처리도 종료 0 인지(7.3 `test_Flask_없이_돈다`).

### 4.2 인자 **[계약: 글은 시험이 봄]**

```text
python -m plantimg.batch <사진 폴더> --recipe <레시피 id 또는 .json 경로> [--out <결과 상위 폴더>]
                         [--dpi <수>] [--part-source color|draw] [--regions <영역 폴더>]
python -m plantimg.batch --rerun <분석조건.json> [--out <결과 상위 폴더>] [--photos <사진 폴더>]
```

| 인자 | 뜻 | 규칙 |
|---|---|---|
| `<사진 폴더>` | 분석할 사진이 든 폴더 | 하위 폴더는 보지 않습니다(화면 '폴더 열기'와 같은 `open_paths`). 결과 폴더 안이면 앱과 같은 까닭(`in_results`)으로 받지 않습니다 |
| `--recipe` | 레시피 | 레시피 id(`seed_shape`, `seed_color`, `leaf_shape`, `leaf_lesion`, `embryo_area`, `stem_section`), **또는 그 레시피 dict 의 `name` 과 글자 그대로 같은 이름**(예: `"배 면적비"`, C-19), 또는 `.json` 파일 경로(내 레시피 파일). 고르는 차례: `.json` 으로 끝나고 파일이 있으면 파일 → id → 이름. 이름은 여섯 기본 레시피 안에서만 찾습니다(서로 다름을 시험이 봄) |
| `--out` | 결과 폴더를 만들 상위 폴더 | 없으면 `paths.DEFAULT_RESULTS_DIR`(저장소의 `results`). 사진 폴더 안이면 받지 않습니다(종료 3, 글은 기존 `out_in_source` 와 같은 뜻). `--rerun` 이면 **앞 결과 폴더(json 이 든 폴더)와 같거나 그 안이어도 받지 않습니다**(종료 3, C-17). 글: "결과 상위 폴더가 앞 결과 폴더 안에 있습니다." / "앞 결과 폴더 밖의 폴더를 --out 으로 주십시오." 판정은 `engine.source_out_relation(앞 결과 폴더, out)` 이 'other' 가 아닐 때입니다 |
| `--dpi` | 모든 사진의 해상도 | 0보다 큰 수. 주면 사진마다 축척을 `{'method':'dpi', 'dpi': N, 'source': '명령줄 --dpi'}` 로 둡니다(화면의 dpi 입력과 같은 `build_scale` 규칙). 없으면 사진마다 파일에 적힌 해상도(`initial_scale`) |
| `--part-source` | 배 재는 법 | `embryo_area` 계열 레시피에서만. 없으면 레시피의 `default_source` |
| `--regions` | 직접 그린 영역 파일 폴더 | `--part-source draw` 일 때 씁니다. 없으면 `paths.DEFAULT_REGIONS_DIR`. **읽기만 합니다**(4.5절) |
| `--rerun` | 앞 결과의 `분석조건.json` | `<사진 폴더>`·`--recipe`·`--dpi`·`--part-source`·`--regions` 와 함께 쓰지 않습니다(종료 3) |
| `--photos` | 다시 돌릴 때 사진을 찾을 폴더 | `--rerun` 과만. json 의 경로에 사진이 없으면 이 폴더에서 같은 이름을 찾습니다 |

- 인자 오류 글은 앱의 `_Parser`(한국어 argparse 오류)를 그대로 씁니다. 종료 코드는 3 입니다.
- 모르는 레시피 id 의 글: "레시피 'abc'를 찾지 못했습니다." / "쓸 수 있는 레시피: seed_shape(종자 형태), seed_color(종자 색), … 또는 내 레시피 .json 파일 경로를 주십시오." 목록은 `id(이름)` 꼴이고 이름은 실제 레시피 dict 의 name 을 씁니다. 그래서 id 와 이름 어느 쪽으로도 고를 수 있음을 글이 보여 줍니다(C-19).
- 표본색 레시피에 표본이 없을 때(기본 레시피에는 표본이 없음)의 글: "'종자 색' 레시피는 표본색이 있어야 분석할 수 있습니다." / "화면에서 표본색을 찍고 [내 레시피로 저장]한 뒤 그 .json 파일을 --recipe 로 주십시오." 종료 코드는 3 입니다.
  - 배 레시피에서 `--part-source draw` 이면 '배' 범주의 표본은 없어도 됩니다(`_missing_for` 규칙 그대로).

### 4.3 한 번 돌리는 흐름(폴더 모드)

1. 인자를 확인하고 레시피를 읽습니다.
   - `.json` 이면 **화면이 내 레시피를 읽는 길과 같은 길**로 등록합니다(C-07). 임시 내 레시피 폴더(`tempfile.mkdtemp(prefix='plantimg_recipes_')`)에 그 파일을 **같은 이름으로 복사**하고, 그 폴더를 `my_recipes_dir` 로 줍니다. 레시피 id 는 세션 규칙대로 `'user:' + 파일 이름(확장자 뺌)` 이 됩니다. 화면에서 같은 파일을 내 레시피로 골랐을 때와 같은 id 입니다.
   - 1판의 '`id` 를 지운 dict 로 `Session(recipe=…)`'(id 'session')는 쓰지 않습니다. 그 길은 `recipe.file.id`·`images[].recipe.id` 가 화면 결과와 달라 재현성 4번이 깨지기 때문입니다(비판 실험 exp4: 화면 내 레시피 결과의 `recipe.file.id` 는 'user:내 종자').
   - 내 레시피 파일 안의 표본(`points`)은 그 레시피의 지금 표본색으로 씁니다. 화면이 내 레시피를 고를 때와 같은 규칙입니다(`_register_recipe` → `_samples_from_categories`).
   - 임시 폴더는 끝날 때 지웁니다(오류는 무시). 원래 파일은 읽기만 합니다.
2. `Session(recipe=None, results_dir=out, jobs=JobQueue(), app_info=None, my_recipes_dir=<1의 임시 폴더 또는 None>, part_recipes=True, regions_dir=<4.5의 임시 사본 또는 None>)` 를 만들고 `set_recipe({'recipe': 고른 id})` 를 부릅니다.
3. `open_paths(paths=[사진 폴더])` 를 부릅니다. 열지 않은 파일(`skipped`)은 콘솔에 까닭을 한 줄씩 적습니다. 이것은 실패 목록에 넣지 않습니다. 사진이 아닌 파일이기 때문입니다.
4. `--dpi` 가 있으면 사진마다 축척을 둡니다. 세션의 `set_scale` 을 `base_version` 과 함께 부릅니다(분석 전이라 작업 없음).
5. 틀 = `batch_template_for(recipe_id, samples, part_source)` 로 만들고 `_start_batch(template, 모든 사진 번호)` 를 부릅니다.
6. 진행을 콘솔에 적습니다(4.7). 주 스레드는 `wait_batch(bid, timeout=0.5)` 를 되풀이합니다. 그래서 Ctrl+C 를 바로 받습니다.
7. **단위 섞임 막기(분석 뒤, C-05)**: 분석한 사진(`batch.analyzed`) 가운데 mm 사진과 px 사진이 섞이면 px 사진을 실패 목록으로 옮기고 내보내기에서 뺍니다.
   - 판정은 **사진을 읽어 분석한 뒤**, 보관본의 `mm_per_px` 로 합니다. 읽지 못한 파일은 이미 분석에서 실패했고 그 까닭(`unreadable` 등)이 그대로 남습니다. 1판처럼 읽기 전에 판정하면 깨진 PNG(해상도 없이 열림)와 0바이트 파일이 '해상도가 없어 단위가 맞지 않음'으로 잘못 안내됩니다(비판 실험).
   - 코드: `no_scale_mixed`
   - 글: "파일에 해상도가 없어 다른 사진과 단위(mm)가 맞지 않습니다." / "--dpi 로 해상도를 주거나 이 사진을 다른 폴더로 옮겨 주십시오."
   - 그 사진의 `batch_failed` 도 이 code 로 붙입니다(내보내기의 2.7 가지가 빼도록). 콘솔에는 분석 줄 뒤에 "[ 12/103] 현미 (012).png  실패 · 파일에 해상도가 없어 …" 꼴의 줄을 한 번 더 적지 않고, 끝 요약 앞에 "단위가 맞지 않아 뺀 사진 N장" 한 줄을 적습니다.
   - 모든 사진이 px 이면 px 표로 냅니다(앱과 같음).
   - 까닭: 그대로 두면 내보내기가 `unit_mixed` 로 통째로 막힙니다.
8. 분석한 사진(7에서 뺀 것 빼고)이 하나 이상이면 내보냅니다.
   - `request_export(image_ids=analyzed_ids, batch_record=<4.8 의 dict>)` 를 부르고 작업을 기다립니다.
   - `batch_record` 는 새 선택 인자입니다. 화면 경로는 주지 않습니다.
   - **사진으로 좁혀지는 내보내기 오류는 그 사진만 뺍니다**(C-23). 내보내기 작업이 error 로 끝났고 code 가 `PER_PHOTO_EXPORT_CODES = ('source_missing', 'source_unreadable', 'source_changed')` 가운데 하나이며 `names` 가 비지 않았으면, 그 사진들을 실패 목록(code·message·advice 그대로)으로 옮기고 나머지로 다시 내보냅니다. export.py 의 설명대로 'source_changed' 는 바뀐 사진을 모두 알리지만 없거나 못 읽는 사진은 처음 만난 한 장만 알리므로, '한 번만'이 아니라 **매번 새 사진이 하나 이상 빠지는 동안** 되풀이합니다(많아야 사진 수만큼). 빠질 사진이 없거나 남은 사진이 0장이 되면 종료 6(남은 사진 0장이면 4)입니다. 다른 code(`unit_mixed`·`same_name`·`duplicate_image`·`scale_changed`·쓰기 실패 등)는 사진 하나의 문제로 볼 수 없거나 명령줄 흐름에서 생기지 않아야 하므로 빼지 않고 종료 6 입니다.
   - 그 밖에 내보내기 작업이 error 로 끝나면(`ExportError` 이든 메모리 부족 같은 `JobError` 이든) code·message·advice 를 적고 종료 6 입니다(C-15).
9. 분석한 사진이 0장이면 결과 상위 폴더 아래에 `make_export_folder(out, 레시피 이름)` 로 폴더를 만들고 `실패_목록.csv` 만 씁니다. 종료 4 입니다. 사진이 0장이라 실패도 없으면 폴더를 만들지 않고 종료 4 입니다.
10. `session.close()` 하고 종료 코드를 돌려줍니다.

### 4.4 `--rerun <분석조건.json>`(다시 돌리기)

**목표**: 앞 결과와 같은 조건으로 다시 분석·내보내기를 해서 이 절 끝의 '재현성의 뜻'을 만족하는 새 결과 폴더를 만듭니다. 앞 결과 폴더에는 아무것도 쓰지 않습니다.

#### 읽는 키와 쓰는 법

json 은 `utf-8` 로 읽고 `utf-8-sig` 도 받습니다.

| 쓰는 것 | json 키(지금 내보내기에 있음, 2026-12-20 잰 결과) | 세션에 넣는 법 |
|---|---|---|
| 레시피 전체 | 한 레시피: `recipe.file`(dict 전체), `recipe.name`, `recipe.definition`. 섞임: `recipes[]` 의 `file` 과 `images[].recipe.id`(구현자가 섞임 장면의 실제 키 이름을 `export_sg_mixed_scenes`·Phase 5 섞임 내보내기로 확인) | **원래 id 로 등록합니다**(C-07). 레시피마다(섞임이면 여럿 모두) `file.id` 를 봅니다. (1) 기본 레시피 id 이고 `file` 이 `engine.load_recipe(id)`(부분 영역이면 `load_part_recipe`)와 깊게 같으면 그 기본 레시피를 씁니다. (2) `user:<이름>` 이면 임시 내 레시피 폴더에 `<이름>.json` 으로 `file` 을 써서 `my_recipes_dir` 로 줍니다(4.3 의 1 과 같은 길). (3) 그 밖의 id(기본 id 인데 내용이 다름(프로그램 판이 바뀌어 기본 레시피 파일이 달라짐 등), 생성자 레시피 id 'session' 등)는 `file` 을 **생성자 레시피**(`Session(recipe=file)`)로 줍니다. 세션 규칙대로 그 id 그대로 등록됩니다(기본 id 면 목록의 그 자리를 바꿈). 생성자 레시피는 하나뿐이므로 (3) 에 드는 레시피가 둘 이상이면 종료 3 과 글 "분석조건.json 의 레시피 '<id>'를 다시 만들 수 없습니다." / "그 레시피를 .json 파일로 저장해 --recipe 로 주십시오." 입니다. 섞임이면 모든 레시피를 같은 임시 폴더에 함께 넣고 세션 하나에 함께 등록합니다(`Session` 의 생성자 레시피는 하나뿐이고 내 레시피는 여럿을 받으므로). 이름이 같은 내 레시피 둘은 섞임 내보내기에서 생기지 않습니다(id 가 같으면 같은 레시피). 내보낸 json 의 `recipe.file`(섞임은 `recipes[].file`, `images[].recipe.id`)이 앞 결과와 깊게 같아야 함(시험). 잰 값: `exp_d1.py`(2026-12-20, 이 PC)에서 화면 내 레시피 'user:내 종자' 결과의 `recipe.file` 을 임시 폴더에 `내 종자.json` 으로 써서 다시 등록·분석·내보내니 `recipe.file`·`recipe.name`·`개체별_결과.csv` 바이트가 모두 같았습니다 |
| 길이·폭 정의 | `recipe.definition` | `request_export(definition=…)` |
| 임계값 방법·값 | 자동 임계값 레시피: `images[].conditions.segmentation.arguments`(`{"method":"otsu"}` 또는 `{"method":"manual","value":3.0}`). **표본색 레시피에는 `arguments` 키가 없습니다**(C-18. 비판 실험 exp1 의 키: method, color_distance, samples, category_names, background) | 자동 임계값 레시피만 settings 의 `method`·`value` 로 씁니다. 표본색 레시피는 `method`·`value` 를 레시피 기본 설정 그대로 둡니다(표본색 분할은 이 둘을 쓰지 않음) |
| 분리 설정 | `images[].settings`(`split`, `fill`, `exclude_edges`, `thin_iterations`, `thin_kernel`, `min_area_px`, `min_area_mm2`, `min_area_used.source`) | `given` 에 `split`·`fill`·`exclude_edges`·`thin_iterations`·`thin_kernel` 을 그대로 넣음. 최소 면적은 `min_area_used.source` 로 가릅니다(pipeline 상수 `MIN_AREA_SOURCE_*` 로 비교, 글자를 하드코딩하지 않음). 기본값 글(`MIN_AREA_SOURCE_MM2`·`MIN_AREA_SOURCE_PX`)이면 두 키 모두 넣지 않습니다. `MIN_AREA_SOURCE_USER`('사용자 설정')이면 **두 키를 적힌 값 그대로(None 포함) 넣습니다**(C-08). 잰 값(`exp_d2.py`·`exp_d3.py`, 2026-12-20): 사용자 값이면 json 에 한쪽만 값이고 다른 쪽은 None 입니다(`{'min_area_mm2': 0.5}` → px None·mm² 0.5, `{'min_area_px': 80}` → px 80·mm² None). 최소 면적을 끈 결과(`given={'min_area_px': None}`)는 두 키 모두 None 이고 출처는 '사용자 설정'이며, 이 결과의 CSV 는 기본값 결과와 **다르고**, 두 키를 None 그대로 넣어 다시 돌린 CSV 와는 **바이트까지 같았습니다**. 사용자 값을 두 키 그대로 넣어 다시 돌린 CSV 도 한 키로 돌린 CSV 와 바이트까지 같았습니다(`exp_d5.py`). 1판 규칙('None 이 아닌 쪽 하나만')은 끈 경우 넣을 키가 없어 기본값이 쓰였습니다 |
| 표본색 | `images[].samples`(`[{name, background, points:[{rgb,x,y,image}]}]`) | settings 의 `samples` 로 그대로(화면 세션의 `settings['samples']` 와 같은 꼴인지 시험으로 확인) |
| 축척 | `images[].scale`(dict 전체), `images[].mm_per_px` | 사진의 `scale` 을 이 dict 의 깊은 사본으로 둠(새 내부 함수 `_restore_scale(img, scale)`. 기록에 넣지 않음). `build_scale` 로 다시 만들지 않음. 기록 글(`source` 등)까지 같아야 json 이 같기 때문 |
| 뺀 물체 | `images[].user_excluded` | 분석 뒤 `edit(id, {'action':'exclude','labels':[…], 'base_version': v})`. 비었으면 부르지 않음 |
| 배 재는 법 | `images[].parts.source` | 틀의 `part_source` |
| 직접 그린 영역 | `images[].parts.region_file`(예: `영역/배 낟알(그리기).png_47180fbbe3b8.json`) | json 폴더의 그 파일을 임시 영역 폴더에 복사(4.5절) |
| 사진 | `images[].path`, `images[].name`, `images[].sha256` | 4.4 의 '사진 찾기' |
| 사진 순서 | `images[]` 순서 | 이 순서대로 `open_paths(paths=[…])`. `open_paths` 가 주어진 순서를 지키는지 구현자가 확인하고, 지키지 않으면 한 장씩 엽니다 |

#### 필요한 키 점검

- `REQUIRED_RERUN_KEYS` 상수를 둡니다. 위 표의 키를 점 경로로 적습니다. **레시피 종류마다 다릅니다**(C-18).
  - 공통 키(`REQUIRED_RERUN_KEYS['common']`): 레시피, 정의, 분리 설정, 축척, 뺀 물체, 사진 키.
  - 자동 임계값 레시피(`segmentation.kind` 가 표본색이 아님)에만: `images[].conditions.segmentation.arguments`.
  - 표본색 레시피에만: `images[].samples`.
  - 배 레시피에만: `images[].parts.source`. 그 가운데 `source == 'draw'` 인 사진에만 `images[].parts.region_file`(영역이 없는 사진은 키가 없을 수 있으므로 구현자가 실제 꼴을 확인하고, 없으면 '영역 없음'으로 다시 돌림).
  - 사진마다 그 사진의 레시피(`images[].recipe.id` 또는 한 레시피면 `recipe.file`)로 종류를 정합니다.
- 빠진 키가 있으면 아래 글을 적고 종료 3 입니다.
  - 글: "분석조건.json 에 다시 돌리는 데 필요한 값이 없습니다: images[2].scale" / "이 판의 프로그램으로 내보낸 결과의 분석조건.json 을 주십시오."
- BRIEF 의 '없으면 더한다'에 대해: 5장 표와 2026-12-20 탐색 결과로 **지금 내보내기에 모든 키가 이미 있습니다.** 그래서 내보내기에 더할 키는 없습니다.
  - 시험 `test_rerun_keys_present`(7.4)가 여섯 레시피와 섞임 내보내기마다 `REQUIRED_RERUN_KEYS` 가 다 있는지 봅니다.
  - 구현 중 빠진 키를 찾으면, 지문 장면에 나타나지 않는 조건에서만 더할 수 있습니다. 그렇지 않으면 더하지 말고 보고합니다. 기존 지문 시험의 기대값은 고치지 않습니다.
- `program.version` 이 지금 판과 다르면 주의 한 줄을 적고 계속합니다.
  - 글: "이 결과는 판 0.3.0 에서 만들었고 지금은 판 0.4.0 입니다. 값이 다를 수 있습니다."

#### 사진 찾기와 SHA-256

1. `images[].path` 에 파일이 있으면 그 파일을 씁니다.
2. 없고 `--photos` 가 있으면 `<photos>/<images[].name>` 을 씁니다.
3. 둘 다 없으면 그 사진은 실패입니다.
   - 코드: `not_found`
   - 글: "사진을 찾지 못했습니다." / "--photos 로 사진이 든 폴더를 주십시오."
4. 찾은 파일의 SHA-256(`paths.sha256_file` 또는 세션의 `_file_digest`)이 `images[].sha256` 과 다르면 실패이고 분석하지 않습니다.
   - 코드: `sha_mismatch`
   - 글: "사진 파일이 앞 결과의 파일과 다릅니다(SHA-256 이 다름)." / "같은 원본 파일을 찾아 --photos 로 그 폴더를 주십시오."
5. 실패 사진을 뺀 나머지로 일괄을 돌립니다.
   - 레시피가 하나면 틀이 하나입니다.
   - 사진마다 설정이 다르면(앞 결과가 사진마다 다른 설정으로 분석됐으면) 사진마다 틀이 다릅니다. 이때는 `_start_batch` 를 사진마다 따로 부르지 않습니다. `templates_by_id` 에 사진마다 틀을 줍니다(화면의 [다시 시도]와 같은 인자, D9).

#### 재현성의 뜻(이 판에서 정함) **[계약: 시험이 봄]**

같은 프로그램 판·같은 라이브러리 판·같은 원본(SHA-256 같음)이면, 앞 결과 A 와 다시 돌린 결과 B 가 아래를 모두 만족합니다. 견줌은 모두 `==` 입니다(허용 오차 없음).

1. `개체별_결과.csv`: 바이트가 같습니다.
2. `개체별_결과.xlsx`·`개체별_결과_서식.xlsx` 시트 1(개체별 값)·시트 2(영상별 요약): 모든 칸의 값이 같습니다.
3. 시트 3(분석 조건): 같은 순서의 줄이 같습니다. 단 아래 휘발 줄은 뺍니다.
   - 기존 지문 시험(`tests/unit/export_p5_scenes.py`)의 목록: 파이썬, 운영체제, 라이브러리, 프로그램, 내보낸 시각, 폴더, 파일 크기(바이트), SHA-256
   - 분석 시각
   - 명령줄이 더하는 '일괄 처리' 줄(4.8)
4. `분석조건.json`: 아래를 지운 뒤 같습니다.
   - 맨 위 `python`, `os`, `libraries`, `program`, `app`, `exported_at`, `batch`(`app` 은 `engine.library_versions()` 의 파이썬·운영체제·Flask 판입니다. 같은 PC 에서는 같지만 결과 폴더를 다른 PC 로 옮겨 재현하면(D5) 늘 다르므로 `python`·`os` 와 같이 뺍니다, C-20)
   - `output.folder_name`. `output.files` 에서는 `실패_목록.csv` 만 뺌
   - 사진마다 `folder`, `path`, `size_bytes`, `size_bytes_when_opened`, `sha256_checked_at_export`, `analyzed_at`
   - `conditions.versions`
   - **`sha256` 은 지우지 않습니다.** 같은 원본이어야 하기 때문입니다.
5. `QA/*.jpg`: 파일 이름 목록이 같고, `read_image` 로 읽은 배열이 같습니다.
6. `영역/*.json`(있으면): 파일 이름 목록이 같고, 파일마다 **`saved_at` 과 `analysis` 를 뺀 나머지 키**(`format`, `program`, `image`, `recipe`, `part`, `coordinates`, `regions`)가 같습니다(C-06).
   - `saved_at` 은 내보낸 시각이고 `analysis` 에는 `analyzed_at` 과 `settings` 가 들어 있습니다. `--rerun` 은 `given` 을 분석조건.json 의 값에서 다시 짓기 때문에(위 표) `analysis.settings.given` 의 키 모양이 앞 결과와 다를 수 있습니다(예: 앞 결과 `{}`, 다시 돌린 결과 `split`·`fill`… 키가 다 있음). 값을 내는 설정은 같으므로 표·QA 는 같습니다.
   - 비판 실험 exp1(두 세션, 같은 직접 그리기 장면): CSV·json(휘발 목록을 뺀 것)·QA 배열은 같았고 영역 json 은 `analysis`·`saved_at` 만 달랐습니다.
   - 시험 도움 함수의 휘발 목록 상수는 하나로 둡니다: `VOLATILE_JSON_TOP`, `VOLATILE_JSON_IMAGE`, `VOLATILE_REGION_KEYS = ('saved_at', 'analysis')`.

- SHA 가 달라 실패한 사진이 있으면, 그 사진을 뺀 A 의 부분집합과 B 를 견줍니다.
  - 표에서는 그 사진의 행을 뺍니다. 요약은 그 사진 줄을 뺍니다.
  - 시험은 이 경우를 '실패가 있으면 종료 1, 나머지 사진의 행이 같다'로 봅니다.

### 4.5 쓰는 곳과 쓰지 않는 곳

- **쓰는 곳**: `--out` 아래 새 결과 폴더 하나뿐입니다.
- **쓰지 않는 곳**:
  - 원본 사진 폴더
  - `--rerun` 의 앞 결과 폴더
  - `--regions` 폴더
- 영역 파일: 세션은 영역이 바뀌면 영역 폴더에 씁니다(`_write_region_file`). 명령줄은 아래처럼 해서 원래 폴더를 건드리지 않습니다.
  - **먼저 원래 영역 폴더가 원본 사진 폴더 안인지 봅니다**(C-17). 화면은 영역 폴더가 원본 폴더와 같거나 그 안이면 `in_source` 로 읽지도 쓰지도 않습니다(`_attach_region_file` 의 `engine.source_out_relation(img.folder, self.regions_dir) in ('same', 'out_under_source', 'out_made_in_source')`). 임시 폴더로 복사한 뒤에는 이 판정이 임시 폴더를 기준으로 하게 되어 원본 폴더 안의 영역 파일을 읽어 버립니다. 그래서 복사하기 **전에** 사진 폴더(다시 돌리기면 사진마다 찾은 사진의 폴더)와 **원래** 영역 폴더로 같은 판정을 합니다.
    - `in_source` 이면 영역 없이 돌립니다(`regions_dir=None`). 콘솔에 화면과 같은 뜻의 글을 한 줄 적습니다. 글은 화면의 `in_source` 상태 글(`region_files` 의 그 글자)을 그대로 씁니다.
    - 다시 돌리기에서 사진 폴더가 여럿이면, `in_source` 인 사진이 하나라도 있을 때 그 사진들만 영역 없이 돌릴 방법이 세션에 없으므로 **전체를 영역 없이** 돌리고 그 글을 적습니다. 앞 결과는 화면이 같은 판정으로 영역을 읽지 않았을 것이므로 결과가 같습니다.
  - `tempfile.mkdtemp(prefix='plantimg_regions_')` 를 만듭니다.
  - 원래 영역 폴더(`--regions`, 또는 `--rerun` 이면 json 옆의 `영역/`)의 `*.json` 을 그 임시 폴더에 복사합니다.
  - 세션의 `regions_dir` 로 그 임시 폴더를 줍니다.
  - 끝나면 지웁니다(`shutil.rmtree`, 오류는 무시).
- 결과 폴더의 `영역/` 은 내보내기가 기존대로 씁니다.
- 원본 사진은 `plantimg.api.read_image` 로만 읽습니다(세션 길 그대로).

### 4.6 종료 코드 **[계약]**

| 코드 | 뜻 | 결과 폴더 |
|---|---|---|
| 0 | 모든 사진을 분석하고 내보냄 | 있음(`실패_목록.csv` 는 머리글만) |
| 1 | 일부 사진이 실패했지만 나머지를 내보냄 | 있음(`실패_목록.csv` 에 실패) |
| 2 | 파이썬·꾸러미 문제(앱과 같음) | 없음 |
| 3 | 인자·레시피·json 문제(시작하지 않음) | 없음 |
| 4 | 결과 없음(사진 0장, 또는 모두 실패) | 모두 실패면 `실패_목록.csv` 만 있는 폴더, 사진 0장이면 없음 |
| 5 | 사용자가 멈춤(분석하는 동안 Ctrl+C 한 번). 지금 사진까지 분석하고, 분석한 사진만 내보냄 | 분석한 것이 있으면 있음 |
| 6 | **내보내기 작업이 error 로 끝남**(`ExportError` 이든 메모리 부족 같은 `JobError` 이든, 4.3 의 8 에서 사진만 빼고 다시 내보낸 뒤에도)(C-15) | 없음(export 가 이번에 만든 것을 지움, 기존 동작) |
| 130 | 분석하는 동안 Ctrl+C 두 번. 바로 끝냄(내보내지 않음) | 없음 |

- Ctrl+C 처리:
  - **분석하는 동안**: 주 스레드의 `wait_batch` 되풀이에서 `KeyboardInterrupt` 를 받습니다. 처음이면 `stop_batch` 를 부르고 아래 글을 적습니다.
    - "멈추기를 받았습니다. 지금 사진까지 분석하고 멈춥니다. 바로 끝내려면 Ctrl+C 를 한 번 더 누르십시오."
    - 두 번째면 `session.close()` 후 130 입니다. 이때는 아직 내보내기를 시작하지 않았으므로 결과 폴더가 없습니다.
  - **내보내는 동안**(C-15): Ctrl+C 를 받아도 내보내기를 끊지 않고 끝날 때까지 기다립니다. 처음 한 번만 "내보내는 중입니다. 결과 폴더가 반쯤 남지 않게 내보내기를 마친 뒤 끝냅니다." 를 적습니다. 종료 코드는 Ctrl+C 가 없었을 때와 같습니다(0·1·4·6, 분석 중에 멈췄으면 5).
    - 까닭: 내보내기는 일꾼(daemon) 스레드가 쓰므로, 주 스레드가 바로 끝나면 결과 폴더가 반쯤 남습니다. 1판 표는 130 을 '결과 폴더 없음'이라 했지만 내보내는 중의 두 번째 Ctrl+C 에서는 그렇지 않았습니다.
    - 콘솔 창을 닫는 것처럼 프로세스가 강제로 끝나는 경우는 막을 수 없습니다. 그때 남은 폴더는 기존 내보내기 규칙대로 다음 내보내기와 이름이 겹치지 않습니다.
  - **시험 관문**(C-15): 환경 변수 `PLANTIMG_BATCH_TEST_GATE` 에 폴더 경로가 있으면, 명령줄은 `_start_batch(before_photo=gate)` 를 줍니다. `gate(k)` 는 k번째(1부터) 사진을 분석하기 직전에 `<폴더>/at_<k>` 파일을 만들고 `<폴더>/go_<k>` 또는 `<폴더>/go_all` 이 생길 때까지 0.05초마다 봅니다. 60초가 지나면 그냥 지나갑니다(시험이 멈춰 버리지 않게). 변수가 없으면 관문은 없고 동작은 그대로입니다.
    - 시험은 `at_3` 이 생기기를 기다렸다가 SIGINT 를 보내고 `go_3` 을 만듭니다. 그러면 PC 빠르기와 상관없이 3번째 사진에서 멈춥니다(1판의 '장당 0.3 s 이상 걸리는 크기'에 기대지 않음).
  - 시험(test_app_main 의 Ctrl+C 시험과 같은 방식)은 `subprocess` 로 띄우고 `send_signal(SIGINT)` 합니다.

### 4.7 콘솔 글 **[계약: 시험이 봄]**

```text
사진 폴더: D:\벼 사진\2026 (현미)
레시피: 종자 형태(seed_shape)
결과 상위 폴더: D:\plantimg\results
사진 100장을 차례로 분석합니다.
[  1/100] 현미 (001).png  분석함 · 물체 38개 · 1.2초
[  2/100] 깨진 사진.png  실패 · 사진을 읽지 못했습니다.
…
분석 98장, 실패 2장, 걸린 시간 3분 12초
결과 폴더: D:\plantimg\results\20261220_101500_종자_형태
실패 목록: D:\plantimg\results\20261220_101500_종자_형태\실패_목록.csv
```

- 한 장에 한 줄입니다(`\r` 로 덮어쓰지 않음). 로그로 남기기 쉽게 하기 위함입니다.
- 번호 칸은 전체 장수의 자릿수만큼 오른쪽으로 맞춥니다.
- 실패 줄은 `실패 · <message>` 입니다. 권고는 `실패_목록.csv` 에 적습니다.
- 걸린 시간 글: 60초 미만은 'N초', 그 이상은 'N분 N초'.
- 메모리 주의는 처음 한 번만 적습니다: "주의 · 남은 메모리가 분석에 필요한 양보다 적어 보입니다. 다른 프로그램을 닫은 뒤 분석해 주십시오."(기존 `_memory_warnings` 의 message·advice 그대로. 열지 않은 사진은 파일 머리에서 읽은 크기로 계산, C-09).
- 글에 '!'를 쓰지 않습니다.

### 4.8 `실패_목록.csv` 와 json 의 `batch` 키(명령줄 결과에만)

`export_results(…, batch=None)` 에 선택 인자 하나를 더합니다. None 이면 지금과 바이트까지 같습니다. 세션의 `_export_work` 는 `batch_record` 가 있을 때만 이 키워드를 넘깁니다(엄격 키 시험 `BASE_EXPORT_KWARGS` 보호).

`batch` dict 의 꼴:

```json
{"mode": "folder", "source": "D:\\벼 사진\\2026 (현미)", "recipe_arg": "seed_shape", "dpi": null,
 "part_source": null, "rerun_of": null,
 "total": 100, "analyzed": 98, "failed": [{"name": "깨진 사진.png", "folder": "…", "code": "unreadable",
 "reason": "사진을 읽지 못했습니다.", "advice": "…"}], "stopped": false}
```

- `mode` 는 `'folder'` 또는 `'rerun'` 입니다.
- `rerun_of` 는 `{"path": json 경로, "exported_at": 앞 결과의 exported_at}` 또는 null 입니다.

`batch` 가 있을 때 export 가 하는 일:

- `실패_목록.csv` 를 씁니다.
  - 인코딩 `utf-8-sig`, 줄 끝 CRLF. `개체별_결과.csv` 와 같은 csv 쓰기 설정입니다.
  - 열: `파일 이름`, `폴더`, `까닭 코드`, `까닭`, `권고`
  - 행은 사진 목록 순서입니다. 실패가 없으면 머리글만 씁니다.
  - `output.files` 에 `분석조건.json` 바로 앞 자리로 넣습니다.
- json 맨 위에 `batch` 키를 둡니다.
- 시트 3 의 '(공통)' 줄 끝에 둘을 더합니다.
  - '일괄 처리': '폴더 전체(python -m plantimg.batch)' 또는 '다시 돌리기(--rerun)'
  - '일괄 처리 실패 사진 수': N
- 모두 실패(4.3 의 9)면 export 를 부르지 않습니다. 대신 `plantimg/batch.py` 가 같은 열 규칙으로 `실패_목록.csv` 를 씁니다. 쓰기 함수 `write_failure_csv(path, rows)` 는 export.py 에 두고 두 곳이 함께 씁니다.

---

## 5. SPEC 11장 맞춤 점검(서버 쪽)

e75043b 의 코드와 기존 시험을 대조한 표입니다. '더할 시험'만 이번에 새로 씁니다. 기존 시험은 고치지 않습니다.

| 11장 항목 | 지금 구현 | 이미 보는 시험 | 맞음 | 더할 시험(파일) |
|---|---|---|---|---|
| 결과 폴더 `results/<날짜_시각>_<레시피 이름>/` | `export_folder_name`, `make_export_folder`, `paths.DEFAULT_RESULTS_DIR`=저장소 `results` | `test_export_xlsx::test_결과_폴더_이름과_파일_목록`, `test_app_paths::test_result_folder_name_rule`, `::test_result_folder_name_matches_export_module_when_present`, `::test_make_result_folder_adds_suffix_in_same_second` | 맞음 | 명령줄 `--out` 을 주지 않으면 `DEFAULT_RESULTS_DIR` 아래에 만드는지(시험에서는 `paths.DEFAULT_RESULTS_DIR` 를 monkeypatch 해 임시 폴더로 돌림. 저장소 `results` 에 쓰지 않음) → `test_batch_cli.py::test_기본_결과_상위_폴더` |
| 원본 폴더에는 아무것도 쓰지 않음 | 내보내기 `out_in_source` 막음 | `test_export_xlsx::test_원본_폴더는_그대로다`, `::test_결과_폴더가_원본_폴더_안이면_막는다` | 맞음 | 일괄(화면·명령줄·다시 돌리기)이 끝난 뒤 원본 폴더의 (이름, 크기, mtime_ns) 목록이 그대로인지, `--rerun` 의 앞 결과 폴더도 그대로인지, `--regions` 폴더도 그대로인지 → `test_batch_cli.py::test_원본과_앞_결과와_영역_폴더는_그대로` |
| `개체별_결과.xlsx` 시트 셋(개체별 값, 영상별 요약, 분석 조건) | `export_results` | `test_export_xlsx::test_시트_이름과_순서` | 맞음 | 명령줄 결과에서 같은 셋인지(한 줄 단언) → `test_batch_cli.py::test_결과물_구조` |
| 글꼴·채우기·테두리 없음 | 서식 없는 판 | `test_export_xlsx::test_서식_없는_판은_글꼴_채우기_테두리를_지정하지_않는다` | 맞음 | 없음 |
| (11장 표에 없음) `개체별_결과_서식.xlsx` | 함께 씀(머리글 굵게·첫 행 고정·자동 필터) | `::test_서식_판은_머리글_굵게_첫_행_고정_자동_필터` | 11장 표에 적혀 있지 않음 | 시험 없음. **SPEC 11장 표에 한 줄 더하기**를 문서 일로 넣음(9장) |
| `개체별_결과.csv` utf-8-sig | BOM, CRLF | `test_export_xlsx::test_CSV_는_BOM_과_CRLF`, `::test_CSV_값은_완전히_같다` | 맞음 | `실패_목록.csv` 의 BOM·CRLF·열 이름 → `test_batch_cli.py::test_실패_목록_CSV` |
| `QA/<원본 이름>_QA.jpg` | `qa_file_names` | `test_export_xlsx::test_QA_파일_이름_규칙은_Phase3_도구와_같다`, `::test_QA_그림을_다시_읽을_수_있고_…` | 맞음 | 한글·공백·괄호 이름(`현미 (001).png` → `QA/현미 (001)_QA.jpg`)이 명령줄 결과에 있고 다시 읽히는지 → `test_batch_cli.py::test_결과물_구조` |
| `분석조건.json`: 프로그램·라이브러리 버전 | `program`, `libraries`, `python`, `os` | `test_export_xlsx::test_분석조건_json` | 맞음 | 없음 |
| 레시피 전체 설정 | `recipe.file`(dict 전체), 섞이면 `recipes[]` | `test_app_samples_api`, `test_export_categories`(recipe.file) | 맞음 | 여섯 레시피마다 `recipe.file == 그 레시피 dict` → `test_batch_rerun.py::test_rerun_keys_present` 안에서 |
| 표본색 | `images[].samples`(찍은 자리·RGB·사진 이름) | `test_export_categories` | 맞음 | 위 시험 안에서 |
| 축척 | `images[].scale`, `mm_per_px` | `test_분석조건_json` | 맞음 | 없음 |
| 파일 이름·SHA-256 | `images[].name`, `sha256`, `path` | `test_분석조건_json` | 맞음 | 없음 |
| 실행 시각 | `exported_at`, `images[].analyzed_at` | `test_분석조건_json` | 맞음 | 없음 |
| `thin_*` 키 | `images[].settings.thin_*`, `thin_removed_px`·`thin_removed_pieces` | `test_pipeline_thin`, `test_export_sg`, `test_app_sg_api` | 맞음 | 없음 |
| `sg_columns`, `summary_sg`, `sg_mixed` | export | `test_export_sg`, `test_export_sg_mixed` | 맞음 | 없음 |
| (11장 표에 없음) `영역/` 폴더 | 직접 그리기 사진이 있을 때 | `test_export_parts`, `test_app_parts_e2e` | 11장 표에 적혀 있지 않음 | SPEC 11장 표에 한 줄 더하기(문서 일) |
| (새로) `실패_목록.csv` | 명령줄 결과에만 | 없음 | — | `test_batch_cli.py::test_실패_목록_CSV`. SPEC 11장 표에 한 줄 더하기 |

결론:

- 결과물 구조는 11장과 맞습니다.
- 다른 점은 11장 표에 적히지 않은 파일 둘(`개체별_결과_서식.xlsx`, `영역/`)뿐입니다. 코드는 그대로 두고 SPEC 11장 표에 줄을 더합니다. 문서 고침이므로 기존 시험에 영향이 없습니다.
- 다시 돌리기에 필요한 키도 다 있어서 내보내기에 더할 키가 없습니다(1장 D3).

---

## 6. 화면(화면 쪽)

### 6.1 자리와 정적 HTML **[계약: 정적 시험]**

- 사이드바 `recipe-skipped-note` 바로 뒤, `file-list-head` 바로 앞에 정적 컨테이너 **하나**를 둡니다.

```html
<div class="batch-box" id="batch-box"></div>
```

- 정적 HTML 에는 단추를 넣지 않습니다. `test_sidebar_rules` 는 정적 사이드바의 `btn-side` 단추가 정확히 둘이어야 한다고 봅니다.
  - 단추는 모두 app.js 가 `document.createElement('button')` 으로 만듭니다(`type="button"`, class **`btn btn-side`**. 사이드바 회색 바탕 위 단추 규칙(`.btn-side`, `--bg-tertiary`)을 따릅니다. `is-primary` 아님. 주 단추는 한 곳 규칙)(C-13).
  - 만든 단추는 변수로 쥡니다. `$('id')` 로 찾지 않습니다. `$()` 로 찾는 id 는 HTML 에 있어야 한다는 시험 때문입니다.
- 새 정적 id 는 `batch-box` 하나입니다(소문자-하이픈 규칙 맞음).
- `batch-box` 에는 `aria-live` 를 **두지 않습니다**(C-13). 두면 그 안의 진행 글이 300 ms 마다 읽힙니다. 끝남·멈춤·실패 수 바뀜만 기존 `announce()` 로 알립니다(1판은 이 둘이 서로 맞지 않았습니다).
- 초점 순서: `batch-box` 는 `path-input` 과 `file-list` 사이에 오므로 `test_focus_order_follows_the_work` 의 순서(`path-input < file-list`)를 깨지 않습니다.
- 새 CSS(app.css):
  - 선택자는 `.batch-` 로 시작합니다.
  - 색은 tokens.css 에 **실제로 있는** 토큰만 씁니다: 글은 `--text`, 보조 글은 `--text-secondary`, 막대 바탕은 `--separator`(C-13. 1판의 `--text-muted`·`--line`·`--surface` 는 tokens.css 에 없어 `test_css_variables_are_all_tokens` 가 실패합니다. 2026-12-20 에 tokens.css 의 이름 목록을 확인함).
  - 글자 크기·줄 짝은 DESIGN.md 의 '보조 설명' 13/20 400 만 씁니다. 12/16 은 DESIGN 의 '작은 머리글'(500, 자간 0.06em)이라 '지금: 사진 이름' 같은 보조 글에 맞지 않습니다(C-13). 간격은 4의 배수만 씁니다.
  - 그림자와 `@media` 는 더하지 않습니다.
  - **틸블루 채움은 기존 `.progress-fill` 클래스를 다시 써서만** 냅니다. 새 선택자에 `--accent-fill` 을 쓰지 않습니다(채움 선택자 시험).
  - `--danger` 는 쓰지 않습니다.

```css
.batch-box { margin-top: 8px; }
.batch-box[hidden] { display: none; }        /* 이미 전역 규칙이 있으면 쓰지 않음 */
.batch-line { font-size: 13px; line-height: 20px; color: var(--text); }
.batch-sub { font-size: 13px; line-height: 20px; font-weight: 400; color: var(--text-secondary); }
.batch-bar { position: relative; height: 4px; overflow: hidden; margin: 4px 0; background: var(--separator); }
.batch-fail-head { font-weight: 600; }        /* '실패' 라벨: --text 600 (DESIGN 6장의 '주의' 표시 꼴) */
.batch-fail-row { display: flex; gap: 8px; align-items: baseline; }
```

### 6.2 상태와 보이기 규칙

화면 상태에 `state.batch` 를 둡니다. 값은 마지막으로 받은 (라)의 꼴이거나 null 입니다. `GET /api/state` 의 `batch` 키가 있으면 그것으로 채웁니다(새로 고침 뒤에도 보이게). 그 값의 `status` 가 'running' 이고 이 페이지가 아직 따라가지 않으면(`!isBusy('batch:')`) 그 자리에서 `followBatch(id)` 를 시작합니다(6.6, C-04).

| 경우 | batch-box 에 보이는 것 |
|---|---|
| 열린 사진이 2장 미만 | 숨김(`hidden`) |
| 2장 이상, 일괄 없음 | [모두 분석] 단추. 지금 사진이 없거나, 지금 사진에 분석이 돌거나, 내보내는 중이면 잠금. 틀을 분석할 수 없으면(표본색이 모자람) 잠그고 아래에 `.batch-sub` 한 줄: "표본색을 모두 찍은 뒤에 모두 분석할 수 있습니다." |
| 계획 받는 중 | 단추 잠금(바쁨 키 `batch-plan`) |
| 확인 상자 | 6.3 |
| 일괄 도는 중 | 6.4 |
| 끝남(실패 0) | 서버 `progress_text` 한 줄 그대로(`.batch-line`, 예: '100장 중 100장 분석함 · 마쳤습니다') + [모두 분석] 단추 |
| 끝남(실패 있음) | 서버 `progress_text` 한 줄 그대로(예: '100장 중 98장 분석함 · 실패 2장 · 마쳤습니다') + 실패 목록(6.5) + [모두 분석] 단추 |
| 멈춤 | 서버 `progress_text` 한 줄 그대로(예: '100장 중 40장 분석함 · 실패 1장 · 멈췄습니다') + `.batch-sub` "남은 사진 59장은 분석하지 않았습니다." + 실패 목록 + [모두 분석] |

- 끝·멈춤 줄은 서버가 만든 글 하나만 보입니다. 화면은 '마쳤습니다'·'멈췄습니다' 같은 말을 앞이나 뒤에 덧붙이지 않습니다(C-14. 1판은 화면 글 '모두 분석을 마쳤습니다 · …' 와 서버 글 '… · 마쳤습니다' 가 둘 다 있어 이어 붙이면 '마쳤습니다'가 두 번 나왔습니다). 화면 글과 서버 글은 6.8 표 하나로 고정합니다.

### 6.3 [모두 분석]과 확인 상자 **[계약: 글]**

1. [모두 분석]을 누르면 `GET /api/batch/plan?image_id=<지금 사진>` 을 부릅니다.
2. 받은 계획으로 batch-box 안에 확인 상자를 펼칩니다. 꼴은 `recipe-overwrite` 와 같습니다(`.note` 글 + `.button-row`).
3. 글:
   - 첫 줄: "'<지금 사진 이름>'의 설정(<recipe_name> · <method_text>)으로 사진 <targets 수>장을 차례로 분석합니다."
   - `already` 가 있으면: "이미 같은 설정으로 분석한 사진 <n>장은 건너뜁니다."
   - `cannot` 가 있으면: "분석할 수 없는 사진 <n>장은 실패 목록에 넣습니다."
   - `recipe_change` 가 있으면: "다른 레시피로 분석했거나 다른 레시피가 정해진 사진 <n>장도 '<recipe_name>'로 다시 분석합니다."(C-12)
   - `no_scale > 0` 이고 `unit_mixed` 이면: "파일에 해상도가 없는 사진 <n>장은 px 로 잽니다. 내보내기 전에 그 사진의 축척을 넣어 주십시오."(C-05. 아직 읽지 않은 사진은 읽을 수 있는지 모르므로 '축척이 없는 사진'이 아니라 '파일에 해상도가 없는 사진'이라 적습니다. 읽지 못하는 파일은 분석할 때 '이 파일을 사진으로 읽지 못했습니다.'로 실패 목록에 들어갑니다)
   - `warnings` 가 있으면 그 글을 '주의' 라벨(600)과 함께 한 줄로 보입니다.
   - 배 레시피이면: "배 재는 법(<색으로|직접 그리기>)도 모든 사진에 씁니다."
   - 축척 안내 한 줄(늘 보임): "축척은 사진마다 자기 것을 씁니다."
4. 단추: [분석 시작] [그만두기].
   - `targets` 와 `cannot` 이 모두 비면 첫 줄 대신 "분석할 사진이 없습니다. 열린 사진을 모두 지금 설정으로 분석했습니다." 를 보이고 [닫기] 단추 하나만 둡니다.
5. [분석 시작]을 누르면 아래 몸통으로 `POST /api/batch` 를 보냅니다.
   - `{image_id, base_version: state.version, image_ids: targets ∪ cannot 의 id}`
   - 202 면 6.4 로 갑니다.
   - 409 `version_conflict` 면 기존 판 충돌 처리(상태를 다시 받음)를 하고 확인 상자를 닫은 뒤 아래 알림을 보입니다.
     - "사진이 그사이 바뀌어 시작하지 않았습니다. [모두 분석]을 다시 눌러 주십시오."
   - 409 `batch_recipe_differs` 는 [모두 분석]을 누를 때(계획 받기) 이미 받습니다. 서버 글을 기존 `setError('batch', …)` 로 보입니다(D8).
   - 다른 오류는 기존 `setError('batch', …)` 로 batch-box 아래에 보입니다.
6. 확인 상자가 펼쳐진 동안 사진을 바꾸거나 설정을 바꾸면 상자를 닫습니다. 틀이 바뀌었기 때문입니다.
   - 구현: 확인 상자를 펼칠 때 `{imageId, version}` 을 적어 두고, `renderAll` 에서 다르면 닫습니다.

### 6.4 도는 동안

- 따라가기는 새 함수 `followBatch(batchId)` 하나입니다.
  - `busyBegin('batch:' + id)` 로 바쁨을 표시합니다.
  - `POLL_MS`(300)마다 `GET /api/jobs/<batchId>` 를 묻고, `status` 가 `done`/`error` 이면 `busyEnd` 합니다.
  - **`trackAnalysis` 는 부르지 않습니다.** 정적 시험 `test_every_tracked_analysis_gets_the_overlay_number` 가 부르는 곳을 정확히 셋으로 봅니다. 사진마다의 분석 작업 번호는 화면이 알 필요가 없습니다.
  - 기존 `followJob` 을 써도 됩니다. 다만 `followJob` 이 끝난 작업마다 하는 일(결과 다시 받기 등)이 일괄에 맞지 않으면 따로 둡니다. 구현자가 `followJob` 의 몸통을 보고 고릅니다. 어느 쪽이든 `trackAnalysis` 를 부르지 않습니다.
- 보이는 것(위에서 아래로):
  - '모두 분석하는 중'(`.batch-line`, 600). 단추·잠금 글의 이름 '모두 분석'과 맞춥니다(C-14. 1판의 '일괄 처리 중'은 쓰지 않음)
  - 진행 글 `progress_text`(서버가 만든 '100장 중 12장 분석함 · 실패 2장', `.batch-line`). 화면은 덧붙이지 않습니다
  - 4 px 막대: `<div class="batch-bar"><div class="progress-fill"></div></div>`. 너비는 `style.width = (done/total*100) + '%'`(style 은 width/height 만 쓰는 규칙에 맞음)
  - `.batch-sub` '지금: <current.name>'
  - [멈추기] 단추
- [멈추기]를 누르면 `POST /api/batch/stop {batch_id}` 를 보냅니다.
  - 단추를 잠급니다. 진행 글은 바꾸지 않습니다. 다음 진행 묻기에서 서버 글이 '… · 멈추는 중'으로 옵니다(글 출처를 서버 하나로, C-14).
  - `.batch-sub` 에 "지금 사진까지 분석하고 멈춥니다." 를 보입니다.
- **진행이 바뀔 때**(`batch.done` 이 늘 때):
  - `GET /api/state` 로 목록을 다시 받습니다(기존 목록 새로 고침 함수). 그래서 사진 목록의 상태 아이콘이 '분석함'으로 바뀝니다.
  - 지금 사진이 `analyzed_ids` 에 새로 들어왔으면 기존 `refreshCurrent()` 를 부릅니다. 그때는 그 사진의 일괄 작업이 끝났으므로 기다리는 분석이 없고 결과만 다시 받습니다.
- **일괄의 사진 작업을 화면이 따라가지 않게**(C-03): 1판은 '지금 사진에는 기다리는 분석이 없다'고 했지만, 지금 사진은 보통 첫 대상이라 일괄이 그 사진을 분석하는 동안 `info.pending_job` 이 있습니다. 그때 `refreshCurrent` 가 불리면(부르는 곳 13곳. 도는 중 분석 중인 사진을 다시 누르는 것도 그중 하나) e75043b 1902~1906행 가지가 `trackAnalysis(id, info.pending_job, …)` 로 일괄의 사진 작업을 따라갑니다. 그러면 기존 3단계 진행 글이 뜨고, `analysisRunning()` 으로 잠기고, 작업이 실패하면 `setError('analyze')` 와 'batch-photo' 오류가 둘 다 뜨고, 보내지 않은 숫자 입력이 있으면 다시 보내 409 가 납니다.
  - 서버: `_info` 가 일괄이 넣은 작업을 기다리는 사진에만 `pending_batch` 키를 더합니다(2.4 (마)).
  - 화면: `refreshCurrent` 의 그 조건에 **새 함수 없이 글로** `&& !info.pending_batch` 를 더합니다. 곧 `if (info.pending_job && !info.pending_batch && state.analysisJobs.get(id) !== info.pending_job)` 입니다. `test_app_sg_ui` 의 node 토막이 `refreshCurrent`·`sentGenOf` 만 떼어 돌리므로 새 함수를 부르면 기존 시험이 깨집니다.
  - `pending_job` 을 읽는 다른 자리(e75043b 의 1276행 근처 레시피 바꾸기 주석, 4600~4603행·4679행 근처 밀려난 작업 처리)는 일괄 중에는 닿지 않습니다(레시피 바꾸기·분석 요청은 409 이고 `trackAnalysis` 를 부르지 않음). 구현자는 `grep -n pending_job app.js` 로 자리를 다시 세어 보고, 닿는 자리가 있으면 같은 조건을 더합니다.
  - 사진을 고르는 길(`selectImage` → load 작업 → 사진 정보)이 `pending_job` 으로 따라가기를 시작하는지도 구현자가 몸통을 보고 확인합니다. 시작하면 같은 조건을 더합니다.
  - 흐름 시험 7.6 의 걸음 4b 가 이것을 봅니다(3단계 진행 글 없음, 오류 글 0, 4xx 0).
- 기존 진행 막대(`progress-box`, 도구 막대 `progress-bar`)는 쓰지 않습니다. 사진 칸을 가리지 않기 위함입니다. 사진 보기·확대·이동·사진 고르기는 그대로 됩니다.
- 큰 사진 메모리 주의(`batch.warnings`)는 기존 `setNote` 의 '주의' 꼴로 한 번 보입니다.
- **새로 고침·다른 탭**(C-04): 페이지를 새로 읽으면 처음 `GET /api/state` 에서 `state.batch.status === 'running'` 을 보고 `followBatch` 를 시작합니다(6.2). 그래서 잠금과 진행 글이 돌아옵니다. 같은 세션을 연 두 번째 탭도 같습니다.

### 6.5 실패 목록 **[계약: 글]**

- batch-box 안에 머리 줄 '실패 2장'(`.batch-fail-head`, `--text` 600)을 둡니다. 빨강을 쓰지 않습니다(사이드바 규칙, DESIGN '빨강은 오류 글자에만').
- 그 아래 줄마다: 사진 이름(누르면 그 사진을 고름) · 까닭(`message`, `.batch-sub`) · [다시 시도] 단추.
- 목록의 출처는 `GET /api/state` 의 `images[].batch_error` 입니다. 사진마다 붙어 있으므로 다시 시도로 성공하면 저절로 빠집니다. `batch.failures` 는 진행 중 개수 표시에만 씁니다.
- 5개까지 보이고, 더 있으면 [나머지 N장 보기] 단추로 펼칩니다(접기 [접기]).
- [다시 시도]:
  - `POST /api/batch {retry: true, image_ids: [그 사진]}` 를 보냅니다. 서버가 그 사진의 `batch_error.batch_id` 일괄에서 그 사진에 쓴 틀을 씁니다(D9, C-16).
  - 머리 줄 옆에 [모두 다시 시도]를 둡니다. 실패 사진이 2장 이상일 때만입니다. 몸통은 `{retry: true, image_ids: [실패 사진 모두]}` 하나입니다. 사진마다 자기 틀을 쓰므로, 실패 사진이 서로 다른 일괄에서 왔어도 한 장씩 다시 시도한 결과와 같습니다. 화면이 일괄 번호로 묶어 차례로 보내지 않습니다(새 순서 장치를 만들지 않음).
  - 일괄이 하나 더 돌아가는 것이므로 6.4 와 같이 보입니다.
- 실패한 사진을 고르면 인스펙터에 기존 오류 칸으로 `batch_error.message`·`advice` 를 빨강 오류 글로 보입니다.
  - 새 `setError` 키 `'batch-photo'` 를 씁니다.
  - 그 사진이 다시 분석에 성공하거나 다른 사진으로 바꾸면 지웁니다. P7-5 '오류 글이 남음' 지적을 막기 위함입니다.
  - **같은 까닭이 두 번 보이지 않게**(C-22): 일괄에서 읽지 못한 사진은 `img.error` 가 없어 목록에서 '처음'·'읽음'으로 보이고, 누르면 load 작업이 실패해 `setError('load', …, {imageId})` 가 뜹니다. 그 사진에 `source === 'load'` 이고 같은 `imageId` 인 오류가 있으면 'batch-photo' 오류는 보이지 않습니다(load 오류가 지워지면 다시 보입니다). 판정은 오류 칸을 그리는 자리(`renderNotices` 의 거르기)에서 합니다. 흐름 시험 7.6 걸음 7 이 오류 글이 **정확히 하나**인지 봅니다.
- 사진 목록(`renderFileList`)의 상태 아이콘·글은 바꾸지 않습니다(정적 시험이 고정). 실패 표시는 batch-box 목록과 인스펙터에서만 합니다.

### 6.6 잠금 **[계약: 정적 시험]**

- 새 도움 함수 하나를 둡니다.

```js
function frozenBy() {                  // 바꾸는 조작을 막는 까닭: 'export' | 'batch' | ''
  if (isBusy('export')) { return 'export'; }
  if (isBusy('batch:') || (state.batch && state.batch.status === 'running')) { return 'batch'; }
  return '';
}
```

- `state.batch.status === 'running'` 도 봅니다(C-04). 바쁨 키 `batch:` 는 이 페이지가 `followBatch` 를 시작했을 때만 생기므로, 그것만 보면 새로 고침·새 탭에서 잠기지 않습니다. 상태를 받을 때(6.2) 따라가기도 시작하므로 둘은 보통 함께 참입니다. 따라가기가 끝나면(`done`/`error`) `state.batch` 도 그 값으로 바뀌어 둘 다 거짓이 됩니다.

- `exportLocked()` 를 넓힙니다. 이름과 부르는 곳은 그대로 둡니다. `removeImage` 안의 `exportLocked()` 를 시험이 봅니다.

```js
function exportLocked() {
  const why = frozenBy();
  if (!why) { return false; }
  const text = why === 'batch' ? TEXT.batchBusy : TEXT.exportBusy;
  toast(text); announce(text);
  return true;
}
```

  - `TEXT.batchBusy = '모두 분석하는 중에는 바꿀 수 없습니다. [멈추기]를 누르거나 끝난 뒤에 다시 해 주십시오.'`
- 잠금 조건의 `isBusy('export')` 를 `frozenBy() !== ''` 로 바꿉니다. e75043b 의 줄 기준이며, 아래 표에 없는 자리는 바꾸지 않습니다.

| 줄 | 함수 | 바꿈 | 까닭 |
|---|---|---|---|
| 1138 | `recipeLocked` | 바꿈 | 레시피 목록 잠금 |
| 1693 | 내보낸 뒤 이어 분석(`state.exportAfter` 처리) | 그대로 | 내보내기 전용 |
| 2752 | `updateTableTools` | 바꿈 | 표에서 물체 빼기 막음 |
| 2878 | `updateActions` | 잠금(disabled)에 쓰는 자리만 바꿈. 주 단추를 고르는 판단은 몸통을 보고 기존과 같게 둠 | [분석]·[내보내기] 잠금 |
| 3052 | `renderScale` | 바꿈 | 축척 칸 |
| 3071 | `exportLocked` | 위 꼴로 | |
| 3088 | `renderLocks` | `const exporting = frozenBy() !== ''`. EXPORT_LOCK_IDS·GROUPS 상수는 **그대로** | `test_export_locks_and_state_keys` 가 상수를 정확히 봄 |
| 3345 | `renderRuler` | 바꿈 | 자 길이 칸 |
| 3427 | `samplesLocked` | 바꿈 | 표본색 칸 |
| 3470 | `renderSamples`(스포이트) | 바꿈 | 스포이트 끔 |
| 4056 | `renderRecipeSave` | 바꿈 | 레시피 저장 |
| 4377 | `renderSettings` | 바꿈 | 분리 설정 |
| 5163 | `startExport` 의 `if (isBusy('export'))` | 그대로. 대신 함수 맨 앞에 `if (frozenBy() === 'batch') { exportLocked(); return; }` 한 줄을 더함. **startExport 안의 `analysisRunning() \|\| isBusy('analyze-request')` 글자는 건드리지 않음**(test_app_finish_fixes 가 찾음) | |
| 5541 | `onGlobalKey` Ctrl+S | **그대로** | 시험 정규식이 이 글자를 봄. 일괄 중에는 [내보내기]가 잠겨 있고 분석 추적이 없으므로 Ctrl+S 는 startExport 에 닿지 않음 |
| 5625 | `partsLocked` | 바꿈 | 배 재는 법·영역 |
| 5673, 5943 | 내보내기 중 영역 안내 | 그대로 | 내보내기 전용 글(`regionExportLocked`). 일괄 중에는 그리기를 시작할 수 없으므로 닿지 않음 |
| 5706 | `renderParts`(그리기 단추) | 바꿈 | |
| 5906 | `closeDraft` | 바꿈. 일괄 중이면 안내 글을 `TEXT.batchBusy` 로 | 글이 까닭과 맞게 |
| 5997 | `postRegions` | 바꿈 | |

- 일괄을 시작할 때 그리던 다각형(초안)이 있으면 [모두 분석] 단추를 잠급니다. 초안이 버려지지 않게 하기 위함입니다. 아래 글을 `.batch-sub` 로 보입니다.
  - "그리던 영역을 닫거나 지운 뒤에 모두 분석할 수 있습니다."

- [내보내기] 단추(`updateActions`)는 일괄 중에 잠급니다. 주 단추 후보 넷 규칙은 그대로입니다.
- 되돌리기·다시 하기 단추, 목록의 빼기 단추, [파일 열기]·[폴더 열기]·경로 붙여넣기:
  - 되돌리기·다시 하기·빼기 → 잠금.
  - 열기 셋 → 받음(서버도 받음).
- 일괄이 끝나면(`busyEnd`) `renderLocks()` 를 한 번 부릅니다. 그래야 잠금이 남지 않습니다(P7-5 '잠금이 남음'). `busyEnd` 가 이미 그렇게 하면 따로 하지 않습니다.
- **빠른 입력이 버려지지 않게**: 일괄 시작 직전에 보내지 않은 숫자 칸 입력(`timers.has('settings')` 등)이 있으면, [분석 시작]은 그것을 먼저 보내고(기존 flush 함수) 판 번호를 받은 뒤 `POST /api/batch` 를 보냅니다. 없으면 바로 보냅니다.
- 서버가 409 `batch_running` 을 돌려주면(다른 창에서 시작함 등) **한 곳에서** 받습니다(C-04).
  - `request()` 의 `if (!response.ok)` 가지에서 `data.error.code === 'batch_running'` 이면 `noteBatchRunning(data.error.batch_id)` 를 부른 뒤 기존대로 `ApiError` 를 던집니다. `noteBatchRunning` 은 `TEXT.batchBusy` 토스트·`announce` 를 하고, 이 페이지가 따라가지 않고 있으면 `followBatch(batch_id)` 를 시작합니다.
  - `reportError` 는 code 가 `batch_running` 이면 오류 칸에 넣지 않고 돌아갑니다(토스트를 이미 보였으므로 같은 까닭을 두 번 보이지 않음).
  - 1판의 '상태를 다시 받으면 `state.batch` 가 채워지고 잠금이 걸립니다'는 그때의 `frozenBy` 정의(바쁨 키만 봄)와 맞지 않았습니다. 위처럼 고쳐 맞춥니다.
- **바꾸는 요청을 보내는 화면 함수 목록**(C-11). 아래 함수는 맨 앞에서 `exportLocked()` 를 부르거나(넓힌 뒤에는 일괄 중이면 `TEXT.batchBusy` 토스트를 보이고 돌아감), `exportLocked()` 를 부르는 함수를 거쳐서만 요청을 보냅니다. e75043b 에서 확인한 상태입니다.

| 함수 | 요청 | e75043b 의 막는 자리 | 2판 |
|---|---|---|---|
| `chooseRecipe` | `PUT /api/recipe` | `exportLocked()`(1289행) | 그대로(넓힌 exportLocked 로 막힘) |
| `reanalyzeWithCurrentRecipe` | `POST …/recipe` | `exportLocked()`(1332행) | 그대로 |
| `removeImage` | `POST …/remove` | `exportLocked()`(1512행) | 그대로 |
| `putScale` | `PUT …/scale` | `exportLocked()`(3161행) | 그대로 |
| `applyScaleToFolder` | `POST …/scale/apply-folder` | `exportLocked()`(3219행) | 그대로 |
| `postSamples`(·`addSamplePoint`·`enterPick`·`openCategoryAdd`) | `POST …/samples` | `exportLocked()`(3590·3684·3763·3810행) | 그대로 |
| `openRecipeSave`·`saveRecipe` | `POST /api/recipes` | `exportLocked()`(4063·4087행) | 그대로 |
| `changeSetting` | `POST …/analyze` | `exportLocked()`(4386행) | 그대로 |
| `startAnalysis` | `POST …/analyze` | `exportLocked()`(4530행) | 그대로 |
| `editRequest`(→ `excludeSelected`·`includeSelected`(Delete 키 등)·`undo`·`redo`) | `POST …/edit`·`/undo`·`/redo` | `exportLocked()`(4934행). `undo`·`redo` 는 맨 앞에서도 부름(5048·5068행) | 그대로 |
| `rereadImage` | `POST …/load`(reload) | `exportLocked()`(5145행) | 그대로 |
| `enterDraw` | (그리기 시작) | `exportLocked()`(5813행) | 그대로 |
| `postRegions` | `POST …/regions` | `isBusy('export')`(5997행) | **`frozenBy() !== ''` 이면 `exportLocked()` 로 돌려보냄** |
| `startExport` | `POST /api/export` | `isBusy('export')`(5163행) | 맨 앞에 `if (frozenBy() === 'batch') { exportLocked(); return; }` 한 줄 |

  - 1판 비판은 `excludeSelected`(Delete 키)가 `analysisRunning()` 만 본다고 했지만, 그 함수는 `editRequest` 를 거치고 `editRequest` 가 `exportLocked()` 를 부르므로 넓힌 `exportLocked` 로 막힙니다. 다만 **일괄 중 Ctrl+Z·Delete 는 '아무 일 없음'이 아니라 `TEXT.batchBusy` 토스트가 뜹니다.** 1판의 흐름 걸음 5 기대를 이것으로 고칩니다(7.6).
  - 정적 시험(7.5 `test_바꾸는_요청은_잠금을_거친다`)이 이 표를 상수로 고정합니다: 표의 함수마다 몸통에 `exportLocked()` 가 있거나(`postRegions`·`startExport` 는 `frozenBy()`), 그 함수가 `editRequest` 만 거쳐 요청을 보내는지 봅니다. 그리고 app.js 에서 `request('POST'`·`request('PUT'` 를 부르는 함수를 모두 모아, 표에 없는 함수가 있으면 실패합니다(새 함수를 더하고 잠금을 빠뜨리면 잡힘). 예외(받는 요청: 열기·대화상자·폴더 열어 보기·사진 고르기 load·`/api/batch`·`/api/batch/stop`·`/api/batch/plan`)는 시험의 받음 목록에 적습니다.
  - `editRequest`·`startExport`·`startAnalysis`·`removeImage`·`refreshCurrent`·`selectImage`·`setError`·`renderNotices`·`adoptInfo` 등은 기존 시험이 몸통을 떼어 봅니다(`function_body`·`_function_code`). 이 함수들을 고칠 때는 `grep -rn '"<함수 이름>"' tests` 로 그 시험을 먼저 읽습니다. node 로 돌리는 토막(`refreshCurrent`·`tableColumns` 등)에서는 새 함수를 부르지 않습니다.

### 6.7 끝난 뒤 내보내기

- 내보내기는 기존 [내보내기] 그대로입니다.
- 서버가 실패 사진을 `batch_failed_left_out` 으로 빼므로, 화면은 기존 left_out 처리로 '내보내지 않은 사진 N개' 노트와 'N장은 빠졌습니다.' 알림을 보입니다. 글은 서버의 `reason`·`advice` 를 씁니다. (Phase 8 P8-10, 2026-12-21: 내보낸 뒤 그 사진이 [다시 시도] 등으로 분석되면 그 줄의 할 일만 화면 글 '이제 분석했습니다. 다시 내보내면 들어갑니다.'로 바꿔 보입니다. 노트의 제목과 노트가 생기고 없어지는 때는 그대로입니다.)
- 마지막 내보내기 칸(`renderExport`)의 '빠진 사진 N장'도 기존대로입니다.
- 미리 묻는 확인 상자는 두지 않습니다(10장 Q1 추천안). 빠진 수는 내보낸 뒤 바로 보이고, 실패 목록이 늘 사이드바에 보이기 때문입니다.

### 6.8 화면 글 한 표 **[계약: 글, 정적 시험]**(C-14)

이 일의 화면 글은 아래 표가 전부입니다. '어디에 있음' 칸의 파일에 **글자 그대로 한 번씩만** 있어야 하고, 다른 파일에는 없어야 합니다(7.5 정적 시험). 이름은 '모두 분석'으로 맞춥니다('일괄 처리'라는 말은 화면에 쓰지 않습니다. 명령줄 결과의 시트 3 '일괄 처리' 줄은 화면 글이 아님).

| 키 | 글 | 어디에 있음 |
|---|---|---|
| 단추 | 모두 분석 / 분석 시작 / 그만두기 / 닫기 / 멈추기 / 다시 시도 / 모두 다시 시도 / 나머지 %d장 보기 / 접기 | app.js `TEXT` |
| 진행 머리 | 모두 분석하는 중 | app.js `TEXT.batchRunning` |
| 진행·끝·멈춤 줄 | 2.4 (라)의 `progress_text` 표 | session.py 상수만(app.js 에 없음) |
| 멈추기 누른 뒤 | 지금 사진까지 분석하고 멈춥니다. | app.js |
| 남은 사진 | 남은 사진 %d장은 분석하지 않았습니다. | app.js |
| 지금 사진 | 지금: %s | app.js |
| 실패 머리 | 실패 %d장 | app.js |
| 잠금 토스트 | 모두 분석하는 중에는 바꿀 수 없습니다. [멈추기]를 누르거나 끝난 뒤에 다시 해 주십시오. | app.js `TEXT.batchBusy` |
| 서버 거절 | 모두 분석하는 중이라 받지 않았습니다. / [멈추기]를 누르거나 모두 분석이 끝난 뒤 다시 해 주십시오. | session.py `TEXT['batch_running']` |
| 확인 상자 | 6.3 의 줄들 | app.js |
| 표본색 모자람 | 표본색을 모두 찍은 뒤에 모두 분석할 수 있습니다. | app.js |
| 그리던 영역 | 그리던 영역을 닫거나 지운 뒤에 모두 분석할 수 있습니다. | app.js |
| 판 충돌 | 사진이 그사이 바뀌어 시작하지 않았습니다. [모두 분석]을 다시 눌러 주십시오. | app.js |
| 레시피 다름 | 2.1 의 `TEXT['batch_recipe_differs']` | session.py |
| 내보내기에서 뺌 | 2.7 의 `TEXT['batch_failed_left_out']` | session.py |

---

## 7. 시험 계획

공통:

- 새 시험 파일만 더합니다. `tests/golden`·`tests/fixtures`·`samples` 는 만들지도 고치지도 않습니다.
- 합성 사진은 시험 안에서 `tmp_path` 아래에 만듭니다. 사진 쓰기는 `plantimg.api.write_image` 로만 합니다.
- 값 견줌은 `==` 입니다. 허용 오차로 덮지 않습니다.
- 새 도움 모듈: `tests/unit/batch_scenes.py`(`tests/fixtures` 가 아님).

### 7.1 합성 사진 폴더(`batch_scenes.make_folder(tmp_path, n=100, …)`)

- 폴더 경로: `<tmp_path>/벼 사진 (합성) 2026/현미 [일괄] 폴더`. 한글·공백·소괄호·대괄호를 넣습니다.
- 사진: `현미 (001).png` … `현미 (100).png`.
  - 240×320 px, 어두운 바탕에 밝은 타원 낟알 6개입니다. 난수 씨앗을 고정하고, 사진마다 자리와 크기를 다르게 둡니다.
  - 파일 해상도 600 dpi 를 적습니다(`write_image(…, dpi=600)`. SG 4단계에서 더한 인자).
  - 몇 장은 dpi 없이 쓰는 선택 인자를 둡니다. 단위 섞임 시험용입니다.
- **잰 값**(2026-12-20, 이 PC, 세션 안에서 같은 꼴의 사진 100장): 열기 0.02 s, 분석 100장 1.69 s(장당 0.017 s), 내보내기 1.41 s, 최대 RSS 114 MB.
  - 재는 데 쓴 스크립트: `/tmp/claude-0/s/803465501770/scratchpad/p7/planner/bench100.py`
  - 그래서 **100장을 줄이지 않습니다.** SPEC 13장의 '100장 무인 처리'를 그대로 시험합니다.
  - 명령줄 하위 프로세스로 돌리면 파이썬 시작·들여오기 시간이 더해집니다. 구현자가 재서 보고합니다.
- 섞는 파일:
  - `깨진 사진.png`: PNG 머리 8바이트 + 난수 바이트 → 읽기 실패(실패 목록).
  - `빈 사진 (0바이트).png`: 0바이트 → 읽기 실패.
  - `빈 사진 (물체 없음).png`: 바탕만 있는 정상 사진 → **실패가 아닙니다.** 분석함, 물체 0개.
    - 잴 것이 없는 사진은 오류가 아니라 0개 결과이고, 화면의 0개 안내와 같습니다.
    - 표에는 행이 없고 요약에는 개수 0 입니다(기존 `test_요약은_물체_1개면…_0개면_개수_0` 과 같은 규칙).
  - `메모.txt`: 사진이 아니라 열지 않습니다(실패 목록에 넣지 않음).
- 큰 사진은 시험에 넣지 않습니다(8장의 측정 도구로만).

### 7.2 서버 단위 시험

`tests/unit/test_batch_session.py`(Session 을 바로 부름). 사진은 7.1 의 작은 폴더를 12장 정도로 줄여 씁니다.

| 시험 | 보는 것 |
|---|---|
| `test_계획_대상_건너뜀_못함` | `targets`/`already`/`cannot`/`no_scale`/`unit_mixed`. 축척 없는 사진 + 최소 면적(mm²) 설정이면 `cannot` 의 code 가 `min_area_needs_scale`. 이미 읽기에 실패한 사진(load 실패로 `img.error` 가 있음)은 `no_scale` 에 세지 않음(C-05) |
| `test_계획의_레시피가_바뀌는_사진` | 잎 레시피가 정해진 사진이 섞이면 `recipe_change` 에 그 사진과 `recipe_name`. 대상에서는 빠지지 않음(C-12) |
| `test_지금_사진_레시피가_다르면_막는다` | 지금 사진의 레시피 ≠ 세션 지금 레시피 → 계획·시작 모두 409 `batch_recipe_differs`, 상태 그대로(D8) |
| `test_계획은_상태를_바꾸지_않는다` | 계획 전후의 `state()`·`info()` 가 같음 |
| `test_시작_응답과_진행_꼴` | 202 응답 키, `job('b1')` 의 키 집합이 **정확히** 2.4 (라)와 같음, `progress_text` 글자 |
| `test_한_장이_실패해도_계속한다` | 깨진 사진이 가운데 있어도 뒤 사진을 분석함. `failed` 에 code·message·advice. brief·info 의 `batch_error` |
| `test_빈_사진은_실패가_아니다` | 물체 0개 사진이 `analyzed` 에 있음 |
| `test_멈추기는_지금_사진까지` | `engine.analyze_image` 를 monkeypatch 해 k번째 사진에서 `threading.Event` 로 붙잡음 → `stop_batch` → 풀어 줌 → k번째는 분석함, 나머지는 `not_done`, `stopped` true, 상태 그대로 |
| `test_일괄_중_바꾸는_요청은_409` | 2.6 표의 막는 메서드마다 `batch_running`, 판 번호·상태 그대로. 받는 요청(load, open, GET)은 성공. `request_load(reload=True)` 는 409. 경로 단위의 빠짐 없는 확인은 `test_batch_api.py` 의 구조 시험이 맡음(C-21) |
| `test_일괄_사진의_info_에_pending_batch` | 일괄이 사진 k 를 분석하는 동안(붙잡음) `info(k)` 에 `pending_batch == 'b1'`, `pending_job` 도 있음. 한 장 분석 중인 사진에는 `pending_batch` 키가 없음(C-03) |
| `test_일괄_중_사진_바꾸기가_장_사이에_돈다` | 1번 사진에서 붙잡은 채 다른 사진 load 를 요청 → 풀어 줌 → load 작업이 2번 사진 분석보다 먼저 끝남(작업 시작 순서를 기록) |
| `test_다시_시도는_처음_일괄의_틀` | 끝난 뒤 지금 사진 설정을 바꾸고 `{retry: true}` 로 다시 시도 → 보관본 settings 가 b1 틀과 같음 |
| `test_모두_다시_시도는_사진마다_자기_틀` | 틀이 다른 두 일괄 b1·b2 에서 사진 x(b1 실패)·y(b2 실패) → 파일을 고친 뒤 `{retry: true, image_ids: [x, y]}` 한 번 → x 의 보관본 settings 는 b1 틀, y 는 b2 틀. 같은 장면에서 한 장씩 다시 시도한 세션과 `result()` 행이 `==`(C-16) |
| `test_성공하면_batch_error_가_지워진다` | 깨진 파일을 정상 사진으로 바꾸고(시험이 만든 합성 파일이라 바꿔도 됨) 다시 시도 → 키가 사라짐 |
| `test_기록_글은_모두_분석이고_되돌릴_수_있다` | `history().undo_text == '모두 분석'`, undo 뒤 분석 전 상태 |
| `test_일괄과_한_장_분석의_결과가_같다` | 같은 설정으로 (a) 일괄, (b) 한 장씩 분석한 두 세션의 `result()` 행과 내보내기 CSV 바이트가 같음 |
| `test_내보내기는_실패_사진을_뺀다` | `left_out` 에 `batch_failed_left_out`, `image_ids` 를 주지 않아도 |
| `test_실패_사진은_예전_보관본이_있어도_뺀다` | 먼저 분석한 뒤 파일을 깨고 다른 설정으로 일괄 → 실패 → 내보내기에서 빠짐 |
| `test_직접_그리기_영역은_처음_보는_사진에도_붙는다` | 배 레시피, 직접 그리기 틀, 영역 폴더에 미리 둔 영역 파일, 열기만 하고 보지 않은 사진 → 일괄 뒤 `result()` 와 내보낸 CSV 의 배 칸이 영역으로 잰 값. 영역 파일이 없는 사진은 실패가 아니고 `regions_missing` 주의, 배 칸 빈칸. 2판에는 미리 붙이기가 없으므로 이 시험은 **Phase 6 흐름(분석 뒤 붙이기 + 다시 세기)이 일괄에서도 그대로 도는지**를 지키는 시험입니다(C-02) |
| `test_색으로_틀은_영역_파일이_있어도_색으로` | 배 레시피, **'색으로' 틀**, 영역 파일이 있고 한 번도 연 적 없는 사진 → 일괄 뒤 `_img_source(img) == 'color'`, `info.parts.source`(또는 같은 뜻의 키)가 'color', 기록 끝 두 항목이 '모두 분석'·'배 재는 법: 색으로'(되돌릴 수 있음), 내보낸 json 의 `images[].parts.source == 'color'`, CSV 배 칸이 색으로 잰 값(같은 사진을 영역 파일 없이 '색으로' 분석한 세션과 `==`). 1판 코드로는 'draw' 가 되어 실패해야 합니다(비판 실험 exp3, C-01) |
| `test_배_재는_법도_틀을_따른다` | 지금 사진 'draw', 다른 사진 'color' → 일괄 뒤 그 사진의 배 재는 법이 'draw' 이고 기록에 항목이 있음. 그리고 다음 [모두 분석] 계획에서 두 사진이 모두 `already`(C-01 의 '이미 같은 설정' 판정 어긋남을 봄) |
| `test_메모리_주의는_한_번` | **한 번도 열지 않은 사진**(`img.shape is None`) 여러 장 + 작은 `memory_probe` → `batch.warnings` 길이 1, 계획의 `warnings` 도 1, 일괄은 계속. 열지 않은 사진의 크기를 `read_image_size` 로 얻었는지(그 함수를 monkeypatch 해 부른 횟수)도 봄. 1판 코드로는 주의가 0개라 실패해야 합니다(C-09) |
| `test_read_image_size` | PNG·TIFF·JPEG·BMP 합성 파일의 (세로, 가로)가 `read_image` 의 shape 앞 둘과 같음. 깨진 PNG·0바이트는 None. 픽셀을 읽지 않음(`plantimg.io._decode` 를 monkeypatch 해 부르지 않았는지 봄) |
| `test_일괄을_안_한_세션의_키는_그대로` | `state()` 에 `batch` 키 없음, brief·info 에 `batch_error` 없음 |
| `test_describe_error_는_작업_줄과_같은_꼴` | MemoryError, cv2 메모리 오류, JobError, 뜻밖의 예외 → `JobQueue` 가 낸 error dict 와 같음 |
| `test_세션을_닫으면_일괄이_끝난다` | 도는 중 `close()` → `wait_batch` 가 돌아옴 |

`tests/unit/test_batch_api.py`(Flask 손님, 기존 `test_app_api.Api` 꼴):

- 세 경로가 토큰·Host·Origin 검사를 거치는지
- 404 `unknown_job`·`not_found_image`, 409 `batch_running`·`version_conflict`·`batch_recipe_differs`, 400 `no_images`·`bad_batch_body` 의 오류 꼴(C-18)
- `test_모든_바꾸는_경로는_막음_또는_받음_목록에_정확히_하나`: `app.url_map` 의 POST·PUT·DELETE 규칙이 `BATCH_BLOCKED_ROUTES`·`BATCH_ALLOWED_ROUTES` 가운데 정확히 하나에 있음(C-21)
- `test_막음_목록의_경로는_일괄_중_409`: `BATCH_BLOCKED_ROUTES` 에서 만든 요청마다(사진 번호·몸통은 시험 도움 함수가 채움) 일괄 중 409 `batch_running`, 상태 그대로
- `GET /api/jobs/b1` 이 기존 작업과 같은 경로로 오는지

### 7.3 명령줄 시험(`tests/unit/test_batch_cli.py`)

하위 프로세스(`[sys.executable, '-m', 'plantimg.batch', …]`, `cwd` 는 저장소)와 `main(argv)` 직접 부르기를 함께 씁니다. `--out` 은 늘 임시 폴더입니다(`results` 에 쓰지 않음).

| 시험 | 보는 것 |
|---|---|
| `test_100장_무인_처리` | 7.1 폴더(100장 + 깨진 둘 + 빈 사진 + 메모), `--recipe seed_shape` → 종료 1. 콘솔에 `[  1/103]` … 줄. 실패 2. **실패 목록의 까닭 코드가 글자 그대로 `깨진 사진.png`·`빈 사진 (0바이트).png` 모두 `unreadable`**('no_scale_mixed' 가 아니어야 함, C-05). 잰 값(`exp_d4.py`, 2026-12-20): 세션에서 두 파일을 열고 분석하니 둘 다 작업 오류 code `unreadable`, 글 '이 파일을 사진으로 읽지 못했습니다.' 였고, 열 때 깨진 PNG 는 `resolution_error` 없이 mm_per_px None, 0바이트는 `resolution_error` 가 있었습니다. 분석이 실패해도 `img.error` 는 None 이고 상태는 'new' 였습니다(C-22 의 사실). 결과 폴더 하나. 걸린 시간을 `print` 로 남김(보고용) |
| `test_결과물_구조` | 위 결과: 시트 셋, `개체별_결과.csv` BOM·CRLF, `QA/현미 (001)_QA.jpg` 가 있고 `read_image` 로 읽힘, `실패_목록.csv`, json `batch` 키 |
| `test_실패_목록_CSV` | utf-8-sig BOM, CRLF, 머리글 `파일 이름,폴더,까닭 코드,까닭,권고`, 행 2, 사진 순서, 두 행의 까닭 코드·까닭 글이 글자 그대로 `unreadable`·`TEXT['unreadable']` 의 글(C-05) |
| `test_원본과_앞_결과와_영역_폴더는_그대로` | 원본 폴더·앞 결과 폴더·`--regions` 폴더의 **하위 폴더까지** (상대 경로, 크기, mtime_ns) 목록이 그대로. 경우: (가) 보통, (나) `--regions` 가 원본 사진 폴더 안 → 영역 없이 돌았고(배 칸 빈칸, 콘솔에 in_source 글) 그 폴더도 그대로, (다) `--rerun` 에 `--out` 을 앞 결과 폴더 자체·그 안 하위 폴더로 줌 → 종료 3, 아무것도 만들지 않음(C-17) |
| `test_모두_실패면_실패_목록만` | 깨진 사진만 있는 폴더 → 종료 4, 폴더 안에 `실패_목록.csv` 하나 |
| `test_사진이_없으면_폴더를_만들지_않는다` | 종료 4, `--out` 아래 비어 있음 |
| `test_모르는_레시피와_표본_없는_레시피` | 종료 3, 4.2 의 글 그대로(stderr 또는 stdout, 구현이 정한 쪽을 시험이 고정) |
| `test_내_레시피_json` | 표본이 든 내 레시피 파일(시험이 Session 으로 저장해 만듦) → 종료 0, 색 열이 있음. 분석조건.json 의 `recipe.file.id` 가 `'user:' + 파일 이름`(화면에서 같은 파일로 낸 결과와 같음, C-07) |
| `test_레시피를_이름으로_고른다` | `--recipe "배 면적비"` 와 `--recipe embryo_area` 의 결과 CSV 가 바이트까지 같음. 모르는 이름이면 종료 3 이고 글의 목록이 `id(이름)` 꼴. 여섯 기본 레시피의 이름이 서로 다름(C-19) |
| `test_dpi_와_단위_섞임` | dpi 없는 **정상** 사진 + 깨진 PNG + 0바이트 파일 + dpi 있는 사진 → 정상 사진만 까닭 코드 `no_scale_mixed`, 깨진 둘은 `unreadable`(글자 그대로 봄, C-05). `--dpi 600` 을 주면 `no_scale_mixed` 없음 |
| `test_한_번_CtrlC_는_지금_사진까지_하고_내보낸다` | `PLANTIMG_BATCH_TEST_GATE` 관문(4.6)으로 `at_3` 을 기다려 SIGINT 한 번 → `go_3` → 종료 5, 결과 폴더의 사진 수 3, `not_done` 이 나머지. 시간에 기대지 않음(C-15) |
| `test_두_번_CtrlC_는_바로_끝낸다` | 같은 관문으로 `at_3` 에서 SIGINT 두 번 → 종료 130, 결과 폴더 없음 |
| `test_내보내는_중_CtrlC_는_끝날_때까지_기다린다` | `plantimg.batch` 의 내보내기 기다림 함수(`_wait_export(session, job_id, wait=…)`)에 처음 두 번 `KeyboardInterrupt` 를 내고 그다음 끝난 작업을 돌려주는 가짜 `wait` 를 줌 → 결과를 돌려주고, 안내 글은 한 번만 적힘(C-15) |
| `test_내보내기에서_원본이_바뀐_사진만_뺀다` | 관문으로 마지막 사진의 `at_N` 에서 1번 사진 파일을 바꾸고(시험이 만든 합성 파일) `go_all` → 종료 1, 1번 사진이 실패 목록에 `source_changed`, 나머지 사진은 결과 폴더에 있음(C-23) |
| `test_Flask_없이_돈다` | `-c "import sys; sys.modules['flask'] = None; import runpy; runpy.run_module('plantimg.batch', run_name='__main__')"` 꼴의 하위 프로세스로 작은 폴더 → 종료 0(C-24). `missing_packages()` 를 인자 없이 부르면 지금처럼 flask 도 봄(기존 동작) |
| `test_기본_결과_상위_폴더` | `main()` 을 바로 부르고 `paths.DEFAULT_RESULTS_DIR` 를 monkeypatch |
| `test_cp949_콘솔` | `PYTHONIOENCODING=cp949` 로 돌려도 종료 코드가 같고 UnicodeEncodeError 가 없음 |
| `test_원본_폴더_안을_결과로_주면_막는다` | `--out <사진 폴더>/결과` → 종료 3, 아무것도 만들지 않음 |

- Ctrl+C 시험은 `run_in_background`·`nohup` 이 아니라 pytest 안의 `subprocess.Popen` + `send_signal(signal.SIGINT)` 입니다. Windows 에서는 건너뜁니다(`CTRL_C_EVENT` 는 콘솔 그룹 전체에 가서 pytest 를 깨뜨림). 건너뛴 수를 보고에 적습니다.

### 7.4 재현성 시험(`tests/unit/test_batch_rerun.py`)

장면마다 같은 순서로 봅니다.

1. 화면 세션(`Session`, 시험 손님)으로 분석·내보내기 → A
2. `python -m plantimg.batch --rerun A/분석조건.json --out <임시2>` → B
3. 4.4 의 '재현성의 뜻' 1~6 을 `==` 로 견줌(휘발 목록은 4.4 의 상수 셋 하나로만 씀. 영역 json 은 `saved_at`·`analysis` 를 뺌, C-06)

| 장면 | 담는 조건 |
|---|---|
| seed_shape 기본 | Otsu, 기본 설정 |
| seed_shape 손댐 | 수동 임계값, 분리 끔, 최소 면적 사용자 값(mm²), 까락 제거 세기 3·rect, 물체 2개 뺌, 정의 SG |
| seed_color | 표본색(범주 셋) |
| leaf_shape, leaf_lesion | 잎 장면(Phase 5 장면 도구 `tools/phase5_scenes.py`) |
| embryo_area 색으로 / 직접 그리기 | `tools/phase6_scenes.py` 장면. 직접 그리기는 영역 파일이 B 의 `영역/` 에도 같게 있음 |
| stem_section | 같은 도구 |
| 섞임 | seed_shape 사진 + leaf_shape 사진 한 번에 내보냄 |
| 축척 없음 | px 표 |
| 최소 면적 끔 | seed_shape, `settings: {min_area_px: null}`(json 에 두 키 모두 None, 출처 '사용자 설정'). B 의 CSV 가 A 와 같고 **기본값으로 돌린 결과와는 다름**을 함께 봄(C-08) |
| 내 레시피 seed_color | 표본 셋을 찍고 [내 레시피로 저장]한 레시피('내 색')로 분석. A 의 `recipe.file.id == 'user:내 색'`, B 도 같음(C-07) |
| 내 레시피 embryo_area 직접 그리기 | 배 레시피를 내 레시피로 저장('내 배')하고 직접 그리기 영역 둘. 영역 json 비교는 4.4 의 6번 규칙(C-06·C-07) |
| 내 레시피 둘 섞임 | '내 색'(seed_color 바탕) 사진 + '내 잎'(leaf_shape 바탕) 사진을 한 번에 내보냄. `recipes[].file` 과 `images[].recipe.id` 가 A·B 같음(C-07) |
| 생성자 레시피 | 생성자 레시피(id 'session')로 만든 A → `--rerun` 이 같은 id 로 다시 만듦, 같음. 생성자 자리가 둘 필요한 섞임(시험이 json 을 고쳐 만듦)이면 종료 3, 4.4 표 '레시피 전체' 의 (3) 글 |

이어서 볼 것:

- `test_rerun_keys_present`: 위 A 마다 그 레시피 종류의 `REQUIRED_RERUN_KEYS` 가 다 있음(표본색 레시피에 `segmentation.arguments` 를 요구하지 않음, C-18). 여섯 레시피의 `recipe.file`(섞임은 `recipes[].file`) == 그 레시피 dict.
- `test_사진을_옮겨도_photos_로_같다`: A 의 사진을 다른 폴더로 복사하고 원래 폴더 이름을 바꿈 → `--photos` → 같음.
- `test_SHA_가_다른_사진은_실패이고_나머지는_같다`: 복사본 한 장의 한 픽셀을 바꿈 → 종료 1, 그 사진 `sha_mismatch`, 나머지 행이 A 와 같음.
- `test_다시_돌린_것을_또_다시_돌려도_같다`: B → C 가 같음(B 의 `batch` 키를 읽어도 문제없음).
- `test_화면_일괄과_명령줄이_같다`: 같은 폴더·같은 틀로 화면 `POST /api/batch` → 내보내기 A′, 명령줄 폴더 모드 → B′. CSV 바이트가 같음.
- `test_필요한_키가_없으면_종료_3`: json 에서 `images[0].scale` 을 지운 사본 → 종료 3, 4.4 의 글.

### 7.5 정적 시험(`tests/unit/test_app_static_p7.py`)

- `batch-box` 가 HTML 에 하나 있고, `recipe-skipped-note` 뒤·`file-list-head` 앞이며, 안에 정적 단추가 없음.
- app.js 가 `/api/batch/plan`, `/api/batch`, `/api/batch/stop` 글자를 가짐.
- `followBatch` 몸통에 `trackAnalysis` 가 없음.
  - 기존 `test_every_tracked_analysis_gets_the_overlay_number` 는 그대로 통과해야 함(부르는 곳 셋).
- `frozenBy` 가 있고 몸통에 `state.batch` 와 `'running'` 이 있음(C-04). `exportLocked` 몸통에 `TEXT.batchBusy` 가 있음. `renderLocks` 가 `frozenBy()` 를 씀.
- `refreshCurrent` 몸통의 `trackAnalysis(` 앞 조건에 `!info.pending_batch` 가 있음(C-03). 기존 `test_app_sg_ui` 의 node 토막 시험이 그대로 통과해야 함.
- `request` 몸통에 `'batch_running'` 과 `noteBatchRunning(` 이 있고, `reportError` 가 그 code 에서 오류 칸에 넣지 않음(C-04).
- `test_바꾸는_요청은_잠금을_거친다`: 6.6 의 함수 표를 상수로 두고 2판 칸대로인지 봄. app.js 에서 `request('POST'`·`request('PUT'` 를 부르는 함수를 모두 모아 표 또는 받음 목록에 없는 함수가 있으면 실패(C-11).
- 6.8 표의 화면 글이 '어디에 있음' 파일에 문자열 상수로 한 번씩만 있고, `progress_text` 의 '마쳤습니다'·'멈췄습니다'·'멈추는 중' 은 app.js 에 없음. '일괄 처리 중' 글자가 app.js·index.html 에 없음(C-14).
- `index.html` 의 `batch-box` 에 `aria-live` 가 없음(C-13).
- 새 CSS 선택자에 `--accent`·`--accent-fill`·`--danger` 가 없고, 쓴 `var(--…)` 가 모두 tokens.css 에 있음(기존 `test_css_variables_are_all_tokens` 가 전체를 보면 따로 쓰지 않음). `.batch-sub` 가 13px/20px(C-13).
- app.js 가 만드는 batch-box 단추의 class 글자가 `'btn btn-side'`(C-13).
- 글자 크기 짝·간격 4의 배수(기존 시험이 이미 전체 CSS 를 보면 따로 쓰지 않음).

### 7.6 브라우저 흐름과 캡처(`tests/integration/test_app_batch_e2e.py` + `tools/phase7_batch_e2e.js`)

- 기존 `test_app_parts_e2e.py` 와 같은 꼴입니다.
  - `_no_browser`, `_node_env` 를 들여옵니다.
  - node 가 없으면 건너뛰고, `PLANTIMG_REQUIRE_BROWSER=1` 이면 실패합니다.
- 서버: `python -m plantimg.app --no-browser --port 0 --results <임시> --my-recipes <임시> --regions <임시>/영역`. 표준 출력의 `PLANTIMG_URL` 줄을 읽습니다.
- 사진: 7.1 폴더에서 12장 + 깨진 사진 1장.
  - 진행 화면을 잡으려면 장마다 시간이 걸려야 하므로, 마지막 6장은 큰 합성 사진(예: 3000×4000)으로 만듭니다. 구현자가 재서 크기를 정합니다.
- 브라우저: Chromium, viewport 1440×900, **deviceScaleFactor 2**, locale ko-KR.
- 걸음과 확인:

| 걸음 | 확인 | 캡처 |
|---|---|---|
| 1. 폴더를 열고 첫 사진을 고름 | batch-box 에 [모두 분석] | `p7_01_모두분석_단추.png` |
| 2. [모두 분석] | 확인 상자의 첫 줄 글이 6.3 과 글자까지 같음(장수 13) | `p7_02_확인.png` |
| 3. [분석 시작] | '모두 분석하는 중', 진행 글이 '13장 중 k장 분석함'꼴, 막대 너비가 늚. [분석]·분리 설정·레시피 목록·되돌리기·[내보내기]가 disabled | `p7_03_진행.png` |
| 4. 도는 중 다른 사진 누름 | 사진이 바뀌어 보임(타일 로드), 확대 단추가 됨 | `p7_04_진행중_사진보기.png` |
| 4b. 첫 사진(지금 사진, 일괄의 첫 대상)이 분석되는 동안 그 사진을 다시 누름 | 기존 3단계 진행 글(`progress-box`·도구 막대 진행)이 **뜨지 않음**, 오류 글 0, 이 걸음의 4xx 0(C-03). 첫 사진이 분석 중인 때를 잡으려고 앱도 시험 관문 `PLANTIMG_BATCH_TEST_GATE` 를 받음(7.6 아래) | — |
| 5. 도는 중 설정 칸에 값 입력 시도, 표에서 물체를 골라 Delete, Ctrl+Z | 칸이 disabled 라 입력이 안 됨. Delete·Ctrl+Z 는 `TEXT.batchBusy` 토스트를 보이고 아무것도 보내지 않음(이 걸음의 요청 수 0, 4xx 0). 1판의 'Ctrl+Z 는 아무 일 없음'은 실제 동작(undo → exportLocked → 토스트)과 달라 고침(C-11) | — |
| 5b. 도는 중 페이지 새로 고침(F5) | 새 문서에서 batch-box 에 '모두 분석하는 중'·진행 글이 돌아오고, 분리 설정 칸·[내보내기]가 disabled(C-04) | `p7_04b_새로고침.png` |
| 6. 끝남 | '마쳤습니다' 줄, 실패 1장 목록(이름·까닭·[다시 시도]), 사진 목록 아이콘이 분석함 | `p7_05_실패목록.png` |
| 7. 실패 사진을 누름 | 인스펙터의 빨강 오류 글이 **정확히 하나**(load 오류와 'batch-photo' 오류가 겹치지 않음, C-22), 다른 사진을 누르면 사라짐 | `p7_06_실패사진_인스펙터.png` |
| 8. [내보내기] | 알림 '1장은 빠졌습니다.', 결과 폴더에 깨진 사진의 QA 가 없음, CSV 의 영상 이름에 없음 | `p7_07_내보내기_빠짐.png` |
| 9. 깨진 파일을 정상 사진으로 바꾸고(시험이 만든 합성 파일) [다시 시도] | 실패 목록이 비어 사라짐. 끝 줄이 서버 글 하나('…장 분석함 · 마쳤습니다')이고 '마쳤습니다'가 한 번만 보임(C-14) | `p7_08_다시시도_성공.png` |
| 10. 새 사진 폴더로 다시 시작하고 [멈추기](관문으로 k번째 사진에 붙잡은 채 누름) | 진행 줄이 서버 글 '… · 멈추는 중' → '… · 멈췄습니다' 로 바뀌고(한 줄, 덧붙인 글 없음), '남은 사진 N장은 분석하지 않았습니다.' | `p7_09_멈춤.png` |
| 11. 멈춘 뒤 잠금 | 모든 잠금이 풀림(설정 칸 enabled) | — |

- 캡처 폴더: 환경 변수 `PLANTIMG_E2E_KEEP` 를 주면 `<폴더>/shots/` 에 남깁니다(기존 관례). 이번 보고용 실행은 `PLANTIMG_E2E_KEEP=/tmp/claude-0/s/803465501770/scratchpad/p7` 로 돌려 `/tmp/claude-0/s/803465501770/scratchpad/p7/shots/` 에 남깁니다.
- 브라우저 콘솔 오류 0, 요청 실패(4xx·5xx) 중 시험이 일부러 낸 것 외 0 을 확인합니다(기존 e2e 와 같음).
- **시험 관문**(C-03·C-15): 걸음 4b 는 첫 사진이 분석 중인 때를 시간에 기대지 않고 잡아야 합니다. 그래서 앱(`python -m plantimg.app`)도 환경 변수 `PLANTIMG_BATCH_TEST_GATE` 가 있으면 명령줄과 같은 관문 함수(`plantimg.batch.make_test_gate(folder)`)를 `session.batch_before_photo` 에 둡니다. `_start_batch` 는 `before_photo` 인자가 없으면 이 속성을 씁니다. 변수가 없으면 None 이고 동작은 그대로입니다. 흐름 시험은 `at_1` 을 기다렸다가 걸음 4b·5·5b 를 하고 `go_all` 을 만듭니다. 진행 화면 캡처를 위해 큰 합성 사진을 둘 필요가 줄어듭니다(남겨도 됨).
- `Watch`·`settle` 은 진행 묻기(`GET /api/jobs/b1`)도 기다리는 요청으로 셉니다(P7-5). 관문에 붙잡힌 동안 300 ms 묻기가 계속되므로, settle 이 '기다리는 요청 없음'을 잡지 못해 끝나지 않을 수 있습니다(재 보지 않았음). 구현자가 `tools/phase4_lib.js` 의 settle 조건을 읽고 그렇다면 그 걸음들은 settle 대신 화면 조건(글·disabled)을 기다리는 `page.waitForFunction` 으로 짭니다. 시험 도구(`Watch`) 자체는 고치지 않습니다.

### 7.7 기존 동작 불변

- 지문 시험 셋 `test_export_p5_unchanged`, `test_export_p6_unchanged`, `test_app_seed_unchanged_p6` 와 엄격 키 시험(`test_app_sg_api`, `test_app_seed_unchanged_p5`)이 **고치지 않고** 통과해야 합니다.
- 전체 시험은 아래 명령으로 돌립니다.

```text
cd /home/user && PLANTIMG_REQUIRE_BROWSER=1 PYTHONDONTWRITEBYTECODE=1 NODE_PATH=$(npm root -g) \
  /home/user/.venv/bin/python -m pytest -q -p no:cacheprovider -rs > <임시>/full.txt 2>&1
```

  - Bash 의 `run_in_background: true`, timeout 2400000 으로 돌립니다. `nohup`·`&` 는 쓰지 않습니다(SIGINT 가 무시되어 test_app_main 의 Ctrl+C 시험이 실패함).
  - 보고에는 passed·failed·skipped 수를 적습니다.
- 지금 기준은 e75043b 에서 3564 passed 입니다. 새 시험 수만큼 늘어야 하고, 기존 시험 가운데 바뀐 것은 0 이어야 합니다.

---

## 8. 시간·메모리 재기(`tools/phase7_bench.py`, 시험이 아님)

- 하위 프로세스마다 따로 잽니다. 바로 부르는 하위 프로세스의 `RUSAGE_CHILDREN` 은 그 아래 모든 자손의 최댓값이 섞이므로, **잴 때마다 작은 감싸기 프로세스를 새로 띄웁니다.**

```text
python -c "import resource,subprocess,sys,time; t=time.perf_counter(); r=subprocess.run(sys.argv[1:]);
           print(r.returncode, round(time.perf_counter()-t,1), resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss//1024)" \
       python -m plantimg.batch <폴더> --recipe … --out <임시>
```

  - 기존 `tools/bench_*.py` 와 같은 꼴로 표를 냅니다.
- 잴 것:

| 번호 | 무엇 | 사진 | 레시피 |
|---|---|---|---|
| B1 | 명령줄 100장 | 7.1 의 240×320 합성 100장 | seed_shape |
| B2 | 명령줄 100장 | 같은 꼴 1200×1600 100장(실제 스캔에 가까운 크기) | seed_shape |
| B3 | 명령줄 큰 사진 3장 | 9900×14000 합성 3장(Phase 6 의 큰 사진 측정에 쓴 생성기를 그대로 씀. 없으면 7.1 생성기를 크게) | seed_shape |
| B4 | 명령줄 큰 사진 3장 | 9900×14000 배 장면 3장 | embryo_area(표본이 든 내 레시피 json, 색으로) |
| B5 | 화면 경로 큰 사진 3장, **큰 사진 하나를 지금 사진으로 연 채** | B4 와 같은 꼴 3장 + 지금 사진으로 열어 둔 큰 사진 1장(대상과 다른 사진) | 앱 서버를 띄우고 그 사진을 `load` 한 뒤 `POST /api/batch` → `GET /api/jobs/b1` 끝까지 → `POST /api/export`. 서버 프로세스의 `/proc/<pid>/status` VmHWM. 지금 사진의 원본·피라미드 캐시가 더해진 최대 메모리를 봄(C-10) |
| B6 | 명령줄 큰 사진 **N≥10장**, 장마다 기록 | 9900×14000 합성 10장(디스크가 모자라면 줄이고 까닭을 적음) | seed_shape 와 embryo_area(색으로) 각각. 관문 대신 진행 줄마다(4.7) 그 순간의 RSS(`/proc/self/status` VmRSS)·VmHWM·**보관본 바이트 합**(사진마다 `packed` 바이트 + `outlines` 길이 + `pickle.dumps(result)` 길이 + 겹쳐 보기 PNG 길이)을 `tools/phase7_bench.py` 가 세션을 바로 불러 적음. 장수에 따라 남는 메모리가 느는지 봄(C-10) |
| B7 | 같은 폴더에 설정을 바꿔 [모두 분석] **3번** | B2 의 1200×1600 100장(그리고 B6 의 큰 사진 10장) | 화면 경로와 같은 세션 함수로 1회: 기본, 2회: 분리 끔, 3회: 수동 임계값. 회마다 끝난 뒤 VmRSS·보관본 바이트 합·사진당 보관본 벌수. 늘어나는 양을 재서 Q14 를 정함(C-10) |

- 표의 열: 장수, 사진 크기, 레시피, 분석 걸린 시간(합·장당), 내보내기 시간, 전체 시간, 최대 RSS(MB), 종료 코드. B6·B7 은 장마다(회마다) 줄을 따로 적습니다.
- **100장 9900×14000 값은 재지 않고 외삽합니다**(C-10). 까닭: 이 컨테이너에서 한 장에 분석 약 20 s·내보내기 약 12 s(P7-5 잰 값)이고 큰 합성 사진 100장을 둘 디스크·시간을 쓰지 않기 위함입니다. 외삽은 B6 의 장마다 값(시간은 장당 평균, 메모리는 '최대 RSS' 와 '보관본 바이트 합의 장당 늚')으로 하고, 보고 표에는 **'외삽'** 이라고 따로 밝혀 적습니다. 잰 장수와 외삽한 장수를 섞어 한 칸에 적지 않습니다.
- 1판은 큰 사진을 3장만 재면서 장수를 줄인 까닭을 적지 않았고, 장수·되풀이에 따라 남는 메모리(보관본)를 재지 않았습니다. B6·B7 이 그것을 채웁니다.
- 큰 사진은 `/tmp/claude-0/s/803465501770/scratchpad/p7/<역할>/` 아래에 만들고 끝나면 지웁니다. 디스크가 모자라면 장수를 줄이고 줄인 까닭을 적습니다.
- 메모리가 모자라 실패하면 그 결과(실패 목록의 `memory` 코드)도 그대로 적습니다. 숨기지 않습니다.
- 결과 표는 `00_README_작업요약.md` 타임라인과 최종 보고에 적습니다. PROMPTS 완료 기준의 'samples/ 전체 일괄 처리 결과 폴더와 걸린 시간'은 **samples/ 가 없으므로 B1·B2 로 대신하고 그렇게 적습니다.**
- Windows 에서의 시간·메모리는 이 환경에서 잴 수 없습니다. 못 쟀다고 적습니다.

---

## 9. 하지 않는 것과 틀만 두는 것

하지 않는 것(이번 판):

- 하위 폴더까지 훑기. 화면 '폴더 열기'와 같이 한 폴더만 봅니다.
- 여러 장을 동시에(병렬로) 분석하기. 큰 사진 한 장이 약 2 GB 라서입니다.
- 화면 일괄에서 사진마다 다른 설정 쓰기. 틀은 하나입니다. 명령줄 `--rerun` 만 사진마다 다른 틀을 받습니다.
- 일괄이 끝나면 저절로 내보내기(화면). 사용자가 [내보내기]를 누릅니다. 명령줄은 저절로 내보냅니다.
- 화면 내보내기에 `실패_목록.csv` 쓰기(10장 Q7).
- 감시 폴더·예약 실행·여러 PC 나눠 돌리기.
- 앱을 닫았다 열어도 일괄 결과 이어 가기. 세션의 보관본은 메모리에만 있습니다(기존). 다시 열고 [모두 분석]을 누르면 처음부터 분석합니다.
  - 같은 세션 안에서 멈춘 뒤 다시 누르면 '이미 같은 설정' 건너뛰기로 저절로 이어서 합니다.
- samples/ 폴더 만들기와 실제 사진 처리. 폴더가 없고 만들지 않습니다.

틀만 두는 것:

- `_Batch.retry_from` 와 `batch.mode`: 기록과 json 에 남기기만 하고, 이를 쓰는 화면 기능(일괄 이력 보기)은 두지 않습니다.

문서 일(서버 쪽이 맡음):

- `docs/SPEC.md` 11장 표에 `개체별_결과_서식.xlsx`, `영역/`, `실패_목록.csv`(명령줄만) 줄을 더합니다.
- 13장의 '100장 무인 처리'·'실패 목록 화면 표시'에 이 판의 시험 이름을 적습니다.
- `docs/DECISIONS.md` 에 1장 D1~D9 와 10장의 사용자 결정(Q14 는 B7 잰 값과 함께)을 적습니다.
- `00_README_작업요약.md` 타임라인에 한 일·결과(시험 수, 8장 표)·남은 일을 덧붙입니다.
- `사용수칙.txt` 는 고치지 않습니다. 사용법 문서는 Phase 9 입니다.

---

## 10. 열린 질문과 추천안

사용자는 계획 질문을 늘 '모두 추천안대로' 정해 왔습니다. 그래서 구현은 추천안으로 진행하고, 결정만 보고에 적습니다.

| 번호 | 질문 | 추천안 | 다른 안 |
|---|---|---|---|
| Q1 | 끝난 뒤 [내보내기]를 누르면 '실패 N장은 빼고 내보냅니다' 확인 상자를 먼저 보일까요? | **두지 않습니다.** 내보낸 뒤 기존 left_out 알림('N장은 빠졌습니다.')과 마지막 내보내기 칸의 '빠진 사진 N장'으로 알립니다. 실패 목록은 사이드바에 늘 보입니다 | 확인 상자를 둠(누름이 한 번 늘고, 확인 상자 꼴을 새로 만들어야 함) |
| Q2 | 일괄 중 사진을 더 열 수 있게 할까요? | **엽니다.** 새 사진은 이번 일괄의 대상이 아닙니다 | 막음 |
| Q3 | 명령줄 종료 코드 | 4.6 의 0·1·2·3·4·5·6·130 | 0/1 만 |
| Q4 | 이미 같은 설정으로 분석한 사진을 다시 분석할까요? | **건너뜁니다.** 멈춘 뒤 다시 누르면 이어서 하는 효과가 납니다. 확인 상자에 건너뛸 장수를 적습니다 | 모두 다시(같은 값이 다시 나와 시간만 듦) |
| Q5 | 배 재는 법(색으로/직접 그리기)도 지금 사진 것을 모두에 쓸까요? | **씁니다.** '지금 보는 사진의 설정을 모두에'(BRIEF)에 맞습니다. 맞추는 때는 분석과 영역 파일 붙이기가 끝난 뒤입니다(2.5, C-01). 바뀐 사진은 기록에 남아 되돌릴 수 있습니다 | 사진마다 자기 것 |
| Q6 | 일괄 중 물체 빼기·되돌리기·목록에서 빼기도 막을까요? | **막습니다**(D7) | 일괄 대상이 아닌 사진은 허용 |
| Q7 | 화면 내보내기에도 `실패_목록.csv` 를 쓸까요? | **쓰지 않습니다.** 화면에 목록이 있고, 결과 json 의 키를 늘리지 않아 기존 지문 시험을 지킵니다 | 실패가 있을 때만 씀 |
| Q8 | 명령줄 기본 결과 위치 | 앱과 같은 저장소 `results` | 사진 폴더 옆(원본 폴더 규칙과 헷갈림) |
| Q9 | 일괄에서 실패했지만 예전 분석 결과가 있는 사진은 내보낼까요? | **뺍니다**(2.7). 이번 설정으로 잰 값과 예전 값이 섞이지 않게 합니다 | 예전 결과로 넣음 |
| Q10 | 진행 글 꼴 | '100장 중 12장 분석함 · 실패 2장'(D2, DESIGN 6장) | BRIEF 꼴 '12 / 100 분석함 · 실패 2' |
| Q11 | 명령줄에서 Ctrl+C 한 번이면 분석한 것까지 내보낼까요? | **내보냅니다**(종료 5) | 내보내지 않고 끝냄 |
| Q12 | 명령줄에서 축척 있는 사진과 없는 사진이 섞이면? | **축척 없는 사진을 실패로 두고 나머지를 냅니다.** 해결법(`--dpi`)을 실패 목록 권고에 적습니다 | 통째로 멈춤(종료 3) |
| Q13 | 빈 사진(물체 0개)은 실패인가요? | **실패가 아닙니다.** 분석함, 물체 0개입니다 | 실패 목록에 넣음 |
| Q14 | 일괄로 분석한 사진(지금 사진이 아님)의 보관본 상한을 낮출까요?(C-10) | **8장 B7 을 잰 뒤 정합니다. 기준: B7 의 잰 값에서 '100장 × 10벌'로 외삽한 보관본 합이 1 GB 를 넘으면, 일괄이 만든 보관본은 지금 사진이 아닌 사진에서 2벌(이번 분석과 바로 앞)만 남깁니다.** 넘지 않으면 기존 상한(10벌) 그대로 둡니다. 낮추면 그 사진의 되돌리기는 두 단계까지만 되고, 이것을 확인 상자에 한 줄로 알립니다('모두 분석한 사진은 되돌리기를 한 번까지 할 수 있습니다.'). 1 GB 는 P7-5 의 '분석 한 장 약 2 GB' 의 절반으로, 큰 사진 한 장을 더 분석할 여유를 남기려는 기준입니다(잰 값이 아니라 정한 값) | 늘 10벌(되돌리기 깊이 유지, 메모리는 장수·되풀이에 비례) / 늘 2벌 |
| Q15 | 다른 레시피로 분석했거나 다른 레시피가 정해진 사진도 지금 레시피로 다시 분석할까요?(C-12) | **다시 분석합니다.** '지금 레시피·지금 설정'(BRIEF P7-1)으로 모두 맞추는 것이 [모두 분석]의 뜻입니다. 확인 상자에 장수를 적고(6.3), 기록에 남아 되돌릴 수 있습니다 | 건너뜀(확인 상자에 '레시피가 다른 사진 N장은 건너뜁니다.') |
| Q16 | 지금 사진의 레시피가 세션의 지금 레시피와 다르면?(C-12) | **막습니다**(409 `batch_recipe_differs`, D8). 사용자가 레시피 목록에서 고르거나 [지금 레시피로 다시 분석]을 누르면 둘이 같아집니다 | 세션 레시피도 지금 사진 레시피로 바꾸고 시작 / 세션 레시피를 틀로 씀 |

---

## 11. 일 순서와 증거(두 구현자)

1. **서버 쪽**:
   - `jobs.describe_error`, `plantimg.io.read_image_size`, `_memory_warnings_for`, `missing_packages(modules=…)`. 기존 시험이 그대로 통과하는지 봅니다.
   - Session 일괄 핵심(2장·3장)과 server 경로 셋.
   - 7.2 시험.
2. **서버 쪽**:
   - `export_results(batch=…)`, `write_failure_csv`, `plantimg/batch.py`.
   - 7.3·7.4 시험.
   - SPEC 11장 표 줄.
3. **화면 쪽**(1번의 경로가 생긴 뒤. 그 전에는 2.4 의 꼴로 가짜 응답을 두고 정적 시험부터):
   - 6장, 7.5·7.6.
4. 함께 하는 일:
   - 7.7 전체 시험.
   - 8장 측정.
   - `00_README` 타임라인.
5. 보고에 넣을 것:
   - 실행한 명령과 출력(passed/failed/skipped 수)
   - 8장 표
   - 캡처 목록(`/tmp/claude-0/s/803465501770/scratchpad/p7/shots/`)
   - 확인하지 못한 것(Windows 시간·메모리, Windows Ctrl+C)
- 커밋은 이 설계의 범위 밖입니다(지휘자가 정함).

---

## 12. 고치며 스스로 찾은 것(비판 목록 밖)

| 번호 | 무엇 | 어떻게 |
|---|---|---|
| S-01 | 1판 2.6 표는 `POST …/load` 를 '사진 바꾸기·다시 읽기' 모두 **받음**으로 두었습니다. 그런데 `reload: true`([다시 읽기])는 파일이 바뀌었으면 `_reset_changed` 로 분석·기록·영역을 지우는 바꾸는 요청입니다(session.py `request_load`·`_reset_changed` 를 읽어 확인). 화면 쪽 `rereadImage` 는 이미 `exportLocked()` 를 거치므로 화면에서는 막히지만 서버 규칙과 어긋났습니다 | `reload` 가 참이면 `_check_no_batch()` 로 409(2.6 표). 같은 경로라 구조 시험(C-21)의 경로 목록에는 '받음'으로 두고, 단위 시험이 reload 가지를 따로 봅니다(7.2) |
| S-02 | C-07 을 고치며 보니, 기본 레시피 id 인데 내용이 지금 판의 기본 레시피와 다른 결과(프로그램 판이 바뀜)와 생성자 레시피 id 'session' 결과는 1판 규칙으로 다시 만들 길이 없었습니다 | 그런 레시피는 `Session(recipe=file)` 생성자 자리로 원래 id 그대로 등록합니다. 자리가 하나뿐이라 둘 이상이면 종료 3(4.4 표) |
| S-03 | C-23 의 '한 번만 다시 내보냄'은 export.py 설명상 `source_missing`·`source_unreadable` 이 처음 만난 한 장만 알리므로, 두 장이 없어지면 두 번째 시도에서 종료 6 이 됩니다 | '새 사진이 하나 이상 빠지는 동안 되풀이(많아야 사진 수만큼)'로 정했습니다(4.3 의 8) |

---

## 13. 비판 처리(1판 → 2판)

비판 묶음 C-01~C-24 를 모두 읽고, 지적마다 코드(e75043b)와 실험으로 사실을 확인했습니다. 실험 스크립트는 `/tmp/claude-0/s/803465501770/scratchpad/p7/design/` 의 `exp_d1.py`~`exp_d5.py` 입니다(모두 2026-12-20 이 PC 에서 돌림). 거절한 지적은 없습니다. 일부만 받아들이거나 제안과 다른 방법을 고른 것은 '어떻게' 칸에 까닭을 적었습니다.

| id | 판정 | 어떻게(고친 자리) |
|---|---|---|
| C-01 | 받아들임 | 배 재는 법 맞추기를 `_batch_next`(분석 전)에서 빼고 `_batch_photo_work` 성공 가지(잠금 안, 분석·영역 파일 붙이기가 끝난 뒤) 한 곳으로 옮겼습니다. 기록 항목은 기존 `_set_part_source` 꼴을 `_accept_regions` 로 넣습니다(2.5). 분석 결과가 배 재는 법과 상관없다는 근거(`_measure_parts` 는 색 값을 늘 재고 `_parts_now` 가 지금 방법으로 고름)를 적었습니다. 시험 `test_색으로_틀은_영역_파일이_있어도_색으로`(제안대로 내보낸 json 의 `images[].parts.source == 'color'` 포함)를 더하고, `test_배_재는_법도_틀을_따른다` 에 다음 계획의 `already` 판정을 더했습니다(7.2) |
| C-02 | 받아들임 | '직접 그리기 영역 미리 붙이기'를 뺐습니다(2.5). 1판 근거가 사실과 달랐음을 본문에 적었습니다. 기존 Phase 6 흐름(분석 뒤 붙이기 + 다시 세기)을 쓰므로 sha 를 먼저 적는 부작용(읽을 수 없는 파일이 'ready')·두 번 읽기·판 번호 없는 바뀜도 없어집니다. `test_직접_그리기_영역은_처음_보는_사진에도_붙는다` 는 남기되 '미리 붙이기를 가리는 시험'이 아니라 'Phase 6 흐름이 일괄에서도 도는지 지키는 시험'으로 뜻을 고쳐 적었습니다(7.2) |
| C-03 | 받아들임 | 서버 `_info` 가 일괄 작업을 기다리는 사진에만 `pending_batch` 키를 더하고(2.4 (마), 엄격 키 시험 보호), `refreshCurrent` 조건에 새 함수 없이 `&& !info.pending_batch` 를 글로 넣습니다(6.4). `pending_job` 을 읽는 다른 자리 넷을 적고 다시 세게 했습니다. 단위 시험 `test_일괄_사진의_info_에_pending_batch`, 정적 시험, 흐름 걸음 4b(3단계 진행 글 없음·오류 0·4xx 0)를 더했습니다. 걸음 4b 를 시간에 기대지 않게 앱도 시험 관문을 받습니다(7.6) |
| C-04 | 받아들임 | `frozenBy()` 가 `state.batch.status === 'running'` 도 봅니다(6.6). 상태를 받을 때 running 이고 따라가지 않으면 `followBatch` 를 시작합니다(6.2·6.4). 409 `batch_running` 은 `request()` 의 공통 자리에서 `noteBatchRunning`(토스트·따라가기 시작)으로 받고 `reportError` 는 그 code 를 오류 칸에 넣지 않습니다(6.6). 흐름 걸음 5b(도는 중 새로 고침 → 잠금·진행 글이 돌아옴)를 더했습니다 |
| C-05 | 받아들임(제안의 (가)) | 명령줄의 단위 섞임 판정을 **분석 뒤**로 옮겼습니다(4.3 의 7). 깨진 PNG·0바이트는 분석에서 `unreadable` 로 실패하고, 읽혔고 px 인 사진만 `no_scale_mixed` 입니다. 잰 값 `exp_d4.py`: 두 파일 모두 code `unreadable`. 화면 계획의 `no_scale`·`unit_mixed` 는 이미 읽기 실패를 아는 사진을 빼고, 글을 '파일에 해상도가 없는 사진'으로 바꿨습니다(2.4 (가)·6.3). 시험이 까닭 코드를 글자 그대로 봅니다(7.3 세 시험) |
| C-06 | 받아들임 | 재현성 6번을 '영역 json 에서 `saved_at`·`analysis` 를 뺀 나머지(`format`·`program`·`image`·`recipe`·`part`·`coordinates`·`regions`)가 같다'로 고쳤습니다(4.4). 비판 실험 exp1 의 영역 json 에서 최상위 키를 다시 읽어 `program` 도 있음을 확인해 목록에 넣었습니다. 휘발 목록 상수에 `VOLATILE_REGION_KEYS` 를 더했습니다 |
| C-07 | 받아들임(제안의 (가)) | `--recipe <.json>` 과 `--rerun` 모두 임시 내 레시피 폴더에 원래 이름으로 파일을 써서 `my_recipes_dir` 로 줍니다. 그래서 id 가 화면과 같은 `user:<이름>` 입니다(4.3 의 1·4.4 표). 섞임이면 여럿을 같은 폴더에 함께 넣습니다. 잰 값 `exp_d1.py`: 화면 내 레시피 결과의 `recipe.file` 을 그렇게 다시 등록해 분석·내보내니 `recipe.file`·`recipe.name`·CSV 바이트가 같았습니다. 7.4 에 장면 셋(내 레시피 seed_color, 내 레시피 embryo_area 직접 그리기, 내 레시피 둘 섞임)을 더했습니다. 고치며 찾은 S-02 도 함께 처리했습니다 |
| C-08 | 받아들임 | 출처가 '사용자 설정'이면 `min_area_px`·`min_area_mm2` 두 키를 적힌 값 그대로(None 포함) `given` 에 넣습니다(4.4 표). 잰 값 `exp_d2.py`·`exp_d3.py`: 끈 결과는 두 키 모두 None·출처 '사용자 설정', 기본값 결과와 CSV 가 다르고, 두 키를 None 그대로 넣어 다시 돌린 CSV 와는 바이트까지 같았습니다. 사용자 값이면 한쪽만 값이라 두 키를 넣어도 거절되지 않고 결과도 같습니다(`exp_d5.py`: `{'min_area_px': None, 'min_area_mm2': 0.5}`·`{'min_area_px': 80, 'min_area_mm2': None}` 로 다시 돌린 CSV 가 한 키로 돌린 CSV 와 바이트까지 같음. 세션 `request_analysis` 길로 잼). 7.4 에 '최소 면적 끔' 장면을 더했습니다 |
| C-09 | 받아들임(제안의 첫 길과 비슷하되 값을 img 에 두지 않음) | 새 함수 `plantimg.io.read_image_size(path)`(기존 머리 읽기 `_png_scan`·`_jpeg_scan`·`_tiff_scan` 을 씀, 픽셀 안 읽음)와 `_memory_warnings_for(shape)` 를 둡니다. 계획과 `_batch_photo_work` 가 열지 않은 사진에 씁니다(2.4 (가)·2.5). 제안의 `img.header_shape` 칸은 두지 않았습니다. 계획(GET)이 상태를 바꾸지 않아야 하고, 크기는 분석 직전에 한 번 읽으면 되기 때문입니다. 축척·json 은 바뀌지 않습니다. 시험은 '열지 않은 사진 + 작은 memory_probe'로 짰고 `test_read_image_size` 를 더했습니다(7.2) |
| C-10 | 받아들임 | 8장에 B6(큰 사진 N≥10장, 장마다 RSS·VmHWM·보관본 바이트 합), B7(같은 폴더에 설정을 바꿔 [모두 분석] 3번), B5 고침(큰 사진을 지금 사진으로 연 채)을 더했습니다. 100장 9900×14000 은 재지 않고 '외삽'이라고 밝혀 적으며 장수를 줄인 까닭을 적었습니다. 보관본 상한을 낮출지는 10장 Q14 결정 항목으로 올렸습니다(기준: B7 외삽 1 GB). 비판 실험 exp2 의 잰 값은 2.8 에 옮겨 적었습니다 |
| C-11 | 일부 받아들임 | 사실 확인: `excludeSelected`(Delete)는 `editRequest` 를 거치고 `editRequest` 가 이미 `exportLocked()` 를 부르므로(e75043b 4934행), 넓힌 `exportLocked` 로 막힙니다. 그래서 'Delete 가 409 오류 글로 끝남'은 2판 설계에서는 생기지 않습니다. 받아들인 부분: 바꾸는 요청을 보내는 함수 표(6.6, 실제 줄 번호와 막는 자리), 표에 없던 빈틈 `postRegions`(`isBusy('export')` 만 봄)를 `frozenBy` 로, `request('POST'/'PUT'` 를 부르는 함수를 모두 모아 표와 견주는 정적 시험, 흐름 걸음 5 의 기대를 '토스트가 뜨고 요청 0·4xx 0'으로 고침(1판 'Ctrl+Z 는 아무 일 없음'은 틀렸음) |
| C-12 | 받아들임 | 계획에 `recipe_change` 목록과 확인 글 한 줄을 더했습니다(2.4 (가)·6.3). 기본값(다시 분석 / 건너뜀)은 10장 Q15 로 올렸습니다(추천: 다시 분석). 틀의 레시피가 세션의 지금 레시피와 다르면 막기로 정했습니다(D8, Q16, 409 `batch_recipe_differs`). 시험 둘을 더했습니다(7.2) |
| C-13 | 받아들임 | 색을 `--text`·`--text-secondary`·`--separator` 로(tokens.css 이름 목록을 확인), `.batch-sub` 를 13/20 400 으로, 단추 class 를 `btn btn-side` 로, `batch-box` 의 `aria-live` 를 빼고 끝남·멈춤·실패 수만 `announce()` 로 알립니다(6.1). 정적 시험에 셋을 더했습니다(7.5) |
| C-14 | 받아들임 | 끝·멈춤 줄은 서버 `progress_text` 한 줄만 보이고 화면이 덧붙이지 않습니다(6.2·6.4). `progress_text` 꼴을 표 하나로 고정했고(2.4 (라)), 진행 머리를 '모두 분석하는 중'으로 맞췄습니다. 화면 글 전체를 6.8 표 하나로 모았고 정적 시험이 한 번씩만 있는지·서버 글이 app.js 에 없는지 봅니다(7.5). 흐름 걸음 9 가 '마쳤습니다' 한 번을 봅니다 |
| C-15 | 받아들임 | (1) 시험 관문 `PLANTIMG_BATCH_TEST_GATE`(`at_k`/`go_k` 파일, 60초 넘으면 지나감)로 k번째 사진에서 신호를 보내게 했습니다(4.6·7.3). (2) 내보내는 동안의 Ctrl+C 는 내보내기가 끝날 때까지 미룹니다(제안의 첫 길). 130 은 분석 중에만 생기므로 '결과 폴더 없음'이 맞습니다. 이것을 보는 시험(`_wait_export` 에 가짜 wait)을 더했습니다. (3) 종료 6 을 '내보내기 작업이 error 로 끝남' 전체로 정의했습니다(4.6 표·4.3 의 8) |
| C-16 | 받아들임(제안의 둘째 길) | 다시 시도 몸통을 `{"retry": true, "image_ids": […]}` 로 바꾸고, 서버가 사진마다 그 사진의 `batch_failed.batch_id` 일괄에서 그 사진에 쓴 틀을 씁니다(D9, 2.4 (나)). `_start_batch` 는 늘 사진마다 틀(`templates_by_id`)을 받습니다(`--rerun` 과 같은 인자). 화면이 묶음마다 차례로 보내는 첫 길은 새 순서 장치가 되므로 고르지 않았습니다. 시험 `test_모두_다시_시도는_사진마다_자기_틀` 을 더했습니다 |
| C-17 | 받아들임 | (1) 복사하기 **전에** 원래 영역 폴더와 사진 폴더로 `source_out_relation` 판정을 하고, `in_source` 이면 영역 없이 돌리며 화면과 같은 글을 적습니다(4.5). 다시 돌리기에서 사진 폴더가 여럿이고 그중 하나라도 `in_source` 이면 전체를 영역 없이 돌리는 까닭을 적었습니다. (2) `--out` 이 앞 결과 폴더와 같거나 그 안이면 종료 3(4.2). 두 경우를 `test_원본과_앞_결과와_영역_폴더는_그대로` 에 넣고 하위 폴더까지 (상대 경로, 크기, mtime_ns)로 봅니다(7.3) |
| C-18 | 받아들임 | 404 code 를 `not_found_image` 로 고쳤습니다(2.4 (가)·7.2). 표본색 레시피의 `conditions.segmentation` 에는 `arguments` 가 없음을 4.4 표에 적고, `REQUIRED_RERUN_KEYS` 를 레시피 종류마다 나눴습니다(공통·자동 임계값·표본색·배) |
| C-19 | 받아들임 | `--recipe` 가 레시피 dict 의 `name` 과 글자 그대로 같으면 받습니다(고르는 차례: 파일 → id → 이름). 오류 글 목록을 `id(이름)` 꼴로 적습니다(4.2). 시험 `test_레시피를_이름으로_고른다` 를 더했습니다 |
| C-20 | 받아들임(제안의 첫 길) | 재현성 4번의 휘발 목록에 맨 위 `app` 을 더했습니다(4.4). D5 의 '다른 PC 로 옮겨 재현'을 지키려면 '같은 PC'로 좁히는 길보다 맞습니다. 재현성의 뜻 첫 줄의 '같은 프로그램 판·같은 라이브러리 판'은 그대로 둡니다(값이 같아야 하는 조건) |
| C-21 | 받아들임 | server.py 에 `BATCH_BLOCKED_ROUTES`·`BATCH_ALLOWED_ROUTES` 상수를 두고, `app.url_map` 의 POST·PUT·DELETE 규칙이 정확히 하나에 드는지 보는 구조 시험과, 막음 목록에서 만든 요청이 모두 409 인지 보는 시험을 더했습니다(2.6·7.2) |
| C-22 | 받아들임 | 같은 사진에 `source === 'load'` 오류가 있으면 'batch-photo' 오류를 보이지 않습니다(`renderNotices` 의 거르기, 6.5). 흐름 걸음 7 이 오류 글이 정확히 하나인지 봅니다. 사실 확인(`exp_d4.py`): 일괄이 아닌 한 장 분석에서도 읽기 실패 뒤 `img.error` 는 None 이고 상태는 'new' 였습니다. 목록 상태(`img.error`)를 일괄이 바꾸는 길은 정적 시험이 고정한 목록 그리기에 닿으므로 고르지 않았습니다 |
| C-23 | 받아들임(되풀이 횟수는 넓힘) | `PER_PHOTO_EXPORT_CODES = ('source_missing', 'source_unreadable', 'source_changed')` 이고 `names` 가 있으면 그 사진을 실패 목록(code 그대로)으로 옮기고 다시 내보냅니다(4.3 의 8). '한 번만'은 export.py 설명상 없거나 못 읽는 사진을 한 장씩만 알리므로 '새 사진이 빠지는 동안 되풀이'로 넓혔습니다(S-03). 시험 `test_내보내기에서_원본이_바뀐_사진만_뺀다` 를 더했습니다 |
| C-24 | 받아들임 | `missing_packages(find_spec=None, modules=None)` 로 인자를 더하고(기본 동작 그대로), 명령줄은 flask 를 뺀 `CLI_MODULES` 를 두 함수에 넘깁니다(4.1). 시험 `test_Flask_없이_돈다` 를 더했습니다 |

---

## 구현 중 바꾼 것(서버·명령줄 구현자, 2026-12-20)

API 꼴(경로, 요청·응답 키, 오류 코드, 종료 코드, 콘솔 글)은 설계대로 두었습니다. 아래는 설계 글과 다르게 했거나 설계가 정하지 않아 구현이 정한 것입니다.

| 번호 | 설계 | 구현 | 까닭 |
|---|---|---|---|
| I-01 | `--rerun` 의 `--out` 판정은 `engine.source_out_relation(앞 결과 폴더, out)` 이 'other' 가 아닐 때(4.2 표) | `relation in ('same', 'out_under_source', 'out_made_in_source') or paths.is_inside(out, prev)` | `source_out_relation` 은 관계가 없을 때 'other' 가 아니라 None 을 돌려줍니다. 'other' 와 견주면 늘 막힘. 뜻(같거나 그 안이면 막음)은 같습니다 |
| I-02 | 세션 TEXT 키는 2.8 의 표 | `bad_batch_body`(400, 몸이 틀림), `batch_no_images`(400 `no_images`, 최상위 `skipped` 함께)를 더함 | 설계가 오류 코드만 적고 글 키를 정하지 않았습니다 |
| I-03 | 진행 글(D2)만 정함 | 일괄 보기의 `now` 글: `BATCH_NOW_TEXT`('%s 를 분석하고 있습니다'), `BATCH_WAIT_TEXT`('다음 사진을 준비하고 있습니다'), `BATCH_END_TEXT`('끝났습니다') | 화면이 '지금 무엇을' 한 줄을 보일 글이 필요했습니다. 화면 구현자는 이 글을 그대로 보이면 됩니다 |
| I-04 | `--dpi` 는 축척으로 넣음 | `set_scale` 로 넣은 뒤 `Session._restore_scale(image_id, scale)` 로 `source` 를 '명령줄 --dpi' 로 적음. `_restore_scale` 은 판 번호를 1 올림. `--rerun` 도 json 의 `scale` 을 같은 함수로 그대로 넣음 | 분석조건에 축척이 어디서 왔는지 남기기 위함. 판 번호를 올려야 앞 보관본과 섞이지 않습니다 |
| I-05 | 콘솔 진행 줄의 장마다 걸린 시간·행 수(4.7) | `_Batch.done_order`(끝난 차례)와 `_Batch.photo_info`({image_id: {'seconds', 'n_rows'}})를 더함. 명령줄 콘솔만 씀. 화면 응답 꼴은 그대로 | 세션 밖에서 끝난 차례와 걸린 시간을 알 길이 없었습니다 |
| I-06 | 메시지의 레시피 이름 | 레시피 dict 의 실제 이름('종자 색 비율', '배 면적비' 등)을 씀 | 설계 예시 글의 이름이 실제 레시피 이름과 달랐습니다 |
| I-07 | 생성자 레시피 id 'session'(S-02) | 내보낸 `recipe.file` 에 id 가 없는 생성자 레시피는 `_file_id` 가 'session' 으로 보고, 다시 돌릴 때도 id 없이 생성자 자리에 넣음 | 생성자 레시피의 json 에는 `id` 가 없습니다(실행해서 확인). id 를 넣으면 다시 만든 `recipe.file` 이 앞 결과와 달라집니다 |
| I-08 | `--part-source` 는 배 레시피일 때 씀 | 배 레시피가 아닌데 주면 종료 3 | 말없이 무시하면 사용자가 잘못 준 줄 모릅니다 |
| I-09 | 사진이 없으면 종료 4 | 사진이 아닌 파일만 있는 폴더(`open_paths` 가 'not_image' 를 냄)와 빈 폴더도 종료 4('분석할 사진이 없습니다.') | '사진이 없다'와 같은 뜻인데 3(인자 문제)으로 나오면 무인 처리 판정이 갈립니다 |
| I-10 | 콘솔 글을 stderr 또는 stdout(7.3 '구현이 정한 쪽') | 모두 stdout(앱의 `say` 그대로). 콘솔 글자표로 못 쓰는 글자는 '?' 로 바꿈 | 앱과 같은 함수를 써서 cp949 콘솔에서도 멈추지 않게 |
| I-11 | 계획의 메모리 주의는 사진마다 | 계획(`_batch_plan`)은 사진 크기를 머리에서 읽다가 첫 주의가 나오면 더 읽지 않음. 분석 직전 검사(D6)는 사진마다 그대로 | 주의는 일괄 기록에 한 번만 남기므로(D6) 100장의 머리를 모두 읽을 까닭이 없습니다 |
| I-12 | `_wait_export(session, job_id)` | `_wait_export(session, job_id, wait=None, interrupted=None)`. 내보내는 동안 SIGINT 를 세기만 하는 처리기를 두고(주 스레드에서만, 끝나면 되돌림), 들어오면 export_wait 글('내보내는 중입니다. 결과 폴더가 반쯤 남지 않게 내보내기를 마친 뒤 끝냅니다.')을 한 번 냄 | Q11 '내보내는 중의 Ctrl+C 는 기다림'을 시험할 수 있게(`test_내보내는_중_CtrlC_는_끝날_때까지_기다린다` 가 가짜 wait 를 넘김) |
| I-13 | json `batch.source` | 폴더 모드는 사진 폴더, `--rerun` 은 `--photos` 폴더(주지 않았으면 null) | 다시 돌리기의 사진 자리는 사진마다 json 의 경로라 폴더 하나로 적을 수 없습니다 |
| I-14 | `--regions` 폴더를 임시로 복사 | 레시피에 `parts` 가 있을 때만 복사(`plantimg_regions_` 임시 폴더). 복사 전에 원본 사진 폴더 안인지 봄 | 부분 영역이 없는 레시피에서는 쓰지 않는 폴더를 읽을 까닭이 없습니다 |
| I-15 | 시험 관문 | `PLANTIMG_BATCH_TEST_GATE=<폴더>` 이면 앱(`python -m plantimg.app`)도 `Session.batch_before_photo` 에 같은 관문을 둠. 관문은 사진마다 `at_<k>` 를 만들고 `go_<k>` 또는 `go_all` 을 기다림(60초가 지나면 그냥 지나감) | 화면 흐름 시험(7.6)이 장과 장 사이에서 멈출 자리가 필요합니다. 변수가 없으면 아무 일도 하지 않습니다 |
| I-16 | 다시 돌리기의 같음 비교(7.4) | 시험 도움 `batch_scenes.compare_results` 가 버리는 키: json 최상위 `python`·`os`·`libraries`·`program`·`app`·`exported_at`·`batch`, `images[]` 의 `folder`·`path`·`size_bytes`·`size_bytes_when_opened`·`sha256_checked_at_export`·`analyzed_at`, `conditions.versions`, `output.folder_name`, `output.files` 의 `실패_목록.csv`, 영역 파일의 `saved_at`·`analysis`, 시트 3 의 시각·일괄 줄. 사진을 뺀 비교에서는 '(공통)' 의 '사진 수'·'개체별 값 행 수', 그 사진의 QA 파일 이름, `n_rows`·요약도 버림 | 판·시각·경로처럼 돌릴 때마다 다른 값만 뺍니다. 값 열·설정·레시피·표본색·축척은 모두 비교합니다 |

설계에서 하지 않은 것(서버·명령줄 쪽): 8장 B3~B7(9900×14000) 측정. B1·B2 만 쟀습니다. 그래서 Q14 는 기존 상한(10벌) 그대로입니다.

## 검증 재수정(재수정자, 2026-12-21)

검증 지적 N1~N5, U1~U9 를 하나씩 재현한 뒤 고쳤습니다. 고치기 전 원본은 `backup_fix/` 에 있습니다. 고치기 전에 실패하는 시험을 먼저 넣었고, 화면 쪽 고치기 전 실행 결과는 `refix/before.txt`(9 failed, 2 passed)에 있습니다.

### 명령줄·서버(N1~N5, U2)

| 지적 | 고친 것 | 시험 |
|---|---|---|
| N1 `--rerun --photos` 가 json 경로의 바뀐 파일만 보고 실패 | `batch._find_photo` 가 후보(json 의 path, 다음 `--photos/<이름>`)를 차례로 보고 SHA-256 이 맞는 첫 파일을 씁니다. 어느 것도 맞지 않으면 처음 찾은 파일로 `sha_mismatch`, 아무것도 없거나 읽지 못하면 `not_found` 입니다. 권고 글은 그대로이고, 이제 권고대로 하면 풀립니다. | `test_batch_rerun.py::test_json_경로의_사진이_바뀌었으면_photos_의_같은_사진을_쓴다`(결과표가 원래 결과와 바이트까지 같음) |
| N2 SPEC 표와 실제(실패 0장이어도 머리글만 씀)가 다름 | 코드가 맞다고 보고 SPEC 11장 표를 고쳤습니다: "명령줄 일괄 처리 결과에만 쓴다. 실패한 사진이 없으면 머리글만 쓰고, 모두 실패해 내보낼 사진이 없으면 이 파일만 든 결과 폴더를 만든다." | `test_batch_cli.py::test_실패가_없으면_실패_목록은_머리글만이고_SPEC_도_같다` |
| N3 하위 폴더에만 사진이 있으면 까닭이 사라짐 | `_open_folder` 가 `no_images`/`not_image` 오류의 `extra.skipped` 를 '열지 않음 · …' 줄로 먼저 적고(준 폴더 자신의 줄은 뺌) 종료 4 로 멈춥니다. 폴더 모드의 같은 줄도 같은 도움 함수 `_say_skipped` 로 냅니다. | `test_batch_cli.py::test_하위_폴더에만_사진이_있으면_열지_않은_까닭을_적는다` |
| N4 Ctrl+C 로 멈추면 분석하지 않은 사진 이름이 남지 않음 | 분석조건.json 의 `batch` 키에 `not_done: [{name, folder}]` 를 더했습니다(SPEC 11장 표에도 적음). 한계: 분석한 사진도 실패도 없이 멈추면 결과 폴더가 없으므로 콘솔에만 남습니다. | 기존 Phase 7 시험 `test_한_번_CtrlC_…` 에 `not_done` 확인을 더함 |
| N5 저장소 뿌리의 `--help/` | `tools/phase5_scenes.py`·`tools/phase6_scenes.py` 가 `-h`/`--help` 면 쓰는 법을 내고 0, 다른 `-` 인자나 인자 수가 틀리면 2 로 끝나며 폴더를 만들지 않습니다. 이미 생긴 `--help/` 는 지우지 않고 `backup_fix/stray/--help/` 로 옮겼습니다(`git status` 에서 사라짐). | `tests/unit/test_scene_tools_help.py`(6개) |
| U2 읽지 못하는 사진의 까닭이 다음 계획에서 '축척 없음'으로 바뀜 | `Session._batch_plan` 의 '분석할 수 없음' 판정에서, 사진에 이미 파일 실패(`unreadable`·`not_found`·`file_locked`, 상수 `BATCH_FILE_FAILURE_CODES`)가 있으면 설정 오류 대신 그 까닭·권고를 씁니다. | `test_batch_session.py::test_읽지_못한_사진은_설정_때문에_못_함이어도_읽지_못한_까닭을_보인다`, 화면 흐름 U2 |

### 화면(U1, U3~U7, U9 일부)

- **U1 실패 목록이 사진 목록을 밀어냄.** 처음에는 batch-box 를 줄어들게(min-height:0) 했습니다. 그런데 안쪽 내용이 줄어들 수 있는 양보다 모자라면 batch-box 가 사진 목록과 겹쳤고, 계획 상자의 [그만두기]를 누르면 사진 줄이 가로챘습니다(Chromium 시험 `refix/flexprobe*.js`). 그래서 구조를 바꿨습니다.
  - 실패 목록을 batch-box 바로 아래의 형제 칸 `<div class="batch-fail-box" id="batch-fail-box" hidden>`(index.html)으로 옮겼습니다. 이 칸은 `flex: 0 1 auto; min-height: 96px; max-height: 320px; overflow-y: auto` 로 저 혼자 구릅니다.
  - batch-box 는 `flex: none` 입니다. 순서는 진행 줄 → 확인 상자 → [모두 분석]·까닭이고, [모두 분석]이 실패 목록 위로 왔습니다.
  - `.file-list` 는 `min-height: 176px`(폴더 이름 한 줄 + 사진 줄 넷 + 여백)입니다.
  - `.sidebar` 는 `overflow-x: hidden; overflow-y: auto` 입니다. 낮은 창에서는 사이드바가 굴러서 목록과 [모두 분석]이 보입니다.
  - `.batch-fail-list` 의 높이 제한은 없앴습니다(칸이 구름).
  - renderBatch 는 `$('batch-box')` 와 `$('batch-fail-box')` 둘만 찾습니다(정적 시험을 이에 맞춤). 포커스 되찾기도 두 칸을 다 봅니다.
  - 확인(흐름 a3·a9, 1440×900): 굴리지 않아도 사진 줄 4, [모두 분석] 보임, 사이드바 넘침 없음. 1100×700: 사이드바를 굴리면 사진 줄 4와 [모두 분석]이 보임. 모든 걸음에서 batch-box·실패 칸·사진 목록이 겹치지 않음(overlapListBox −40, overlapBoxFail −8).
- **U3 내보내기 알림이 빠진 사진을 두 번 셈.** 알림의 '분석하지 않은 사진' 수에서 `left_out` 의 id 를 뺍니다. 흐름 결과는 '사진 3장, 물체 18개를 내보냈습니다. 7장은 빠졌습니다.' 입니다. 서버 상태는 바꾸지 않았습니다.
- **U4 일괄이 지금 사진을 분석하는 동안 '분석을 눌러 주십시오.'** `updateTableChrome` 은 이제 `frozenBy() === 'batch'` 일 때 새 글 `TEXT.batchTableWait` = '모두 분석하는 중입니다. 이 사진을 분석하면 결과가 여기에 나옵니다.' 를 씁니다.
- **U5 그리던 영역이 있는데 [모두 분석]이 켜져 보임.** `syncDraft` 끝에서 `renderBatch()` 를 부릅니다. 꼭짓점을 찍거나 지울 때마다 잠금과 까닭 줄이 바로 바뀝니다.
- **U6 일괄 중 사진을 누르면 꼭짓점이 찍힘.** `addDraftPoint` 는 일괄 잠금 중이면 잠금 안내(`TEXT.batchBusy`)만 보이고 찍지 않습니다. `renderParts` 는 꼭짓점이 없는 그리기 모드를 일괄 잠금 중이면 끕니다(`leaveDraw`). 꼭짓점이 있는 그리던 영역은 U5 때문에 애초에 일괄을 시작할 수 없습니다.
- **U7 숫자.**
  - (a) 실패 칸 머리 글을 '실패 N장' 에서 '실패 목록 N장'(`TEXT.batchFailHead`)으로 바꿨습니다. 진행 줄의 '실패 1장'(이번 일괄)과 목록 전체 장수가 서로 다른 것을 센다는 것이 드러나게 했습니다.
  - (b) 확인 글 첫 줄의 장수는 설계 6.3 대로 targets 수입니다. targets 가 0이면 첫 줄을 내지 않습니다. 둘 다 0일 때만 '분석할 사진이 없습니다' 입니다.
  - Phase 7 흐름 시험 `test_10_빠른_입력을_먼저_분석하고_계획한다` 의 첫 줄 기대값을 `total - 1` 로 맞췄습니다. 이 시험은 main 에 없던 시험입니다.
- **U9(b) 일괄 중 목록의 빼기 단추.** 일괄 잠금 중에는 `disabled` 입니다(tabindex 줄은 그대로).
- **U9(c) 실패 이름 말줄임.** `.batch-fail-name` 은 `overflow-wrap: anywhere` 로 줄을 바꿔 다 보입니다. 뒤에서만 갈리는 긴 이름 6개로 확인했고, 잘린 이름은 0개입니다.

새 화면 흐름은 `tools/phase7_refix_e2e.js` + `tests/integration/test_app_batch_refix_e2e.py`(11개)입니다. 장면은 정상 3장, 이름이 긴 깨진 PNG 6장, 0바이트 1장이고 영역 그리기 폴더가 따로 있습니다. `tools/phase7_batch_e2e.js` 는 두 칸(`#batch-box`, `#batch-fail-box`)을 함께 읽게 고쳤습니다.

### 고치지 않은 것

- **U8**(내보내기 확인 글이 아니라 내보낸 뒤 알림). DECISIONS Q1 과 설계 6.7 에 적은 의도된 차이입니다. 내보내기 앞 확인 상자를 더하는 것은 결정을 바꾸는 일입니다.
- **U9(a)**(도는 동안 틸블루로 채운 단추 0개). 기존 CSS 규칙 `.btn.is-primary:not(:disabled)`('누를 수 없을 때는 채우지 않습니다')대로입니다. 한 장 분석·내보내기 중과 같은 동작입니다.
- **U9(d)**(같은 까닭의 실패가 목록에서 '!' 와 '처음'으로 보임). 설계 6.5 는 사진 목록 표시를 바꾸지 않고(C-22, 정적 시험이 고정) 실패는 batch-box·인스펙터에 보이기로 했습니다. 알림 수가 겹치던 문제(U3)는 서버 상태를 바꾸지 않고 고쳤습니다.

## 구현 중 바꾼 것(화면 쪽, 2026-12-20)

화면 구현자가 보고에 적은 것을 주 작업자가 옮겨 적었습니다(화면 구현자는 이 문서를 고치지 않았습니다).

| 번호 | 설계 | 구현 | 까닭 |
|---|---|---|---|
| F-01 | 6.8 화면 글 표 | 표에 없던 글 셋을 `TEXT` 에 더함: `batchUnsentMessage`·`batchUnsentAdvice`(지금 사진에 보내지 않은 설정을 분석하지 못해 시작하지 않았을 때), `batchCaution`('주의' 라벨) | 설계가 이 경우의 글을 정하지 않았습니다 |
| F-02 | 보내지 않은 입력은 [분석 시작] 직전에 보냄 | [모두 분석]을 누를 때 먼저 보냄(0.5초를 기다리던 숫자 칸 입력이나 바꾼 설정이 있으면 그 설정으로 지금 사진을 먼저 분석한 뒤 계획을 받음) | 확인 상자가 열린 뒤 입력하면 상자가 닫히므로, [분석 시작] 때에는 보내지 않은 입력이 남지 않습니다 |
| F-03 | 6.6 '빼기 → 잠금' | 처음 구현은 잠그지 않고 잠깐 알림으로 막음 → 검증 재수정 U9(b) 에서 `disabled` 로 잠금 | 기존 내보내기 때 동작을 바꾸지 않으려 했으나, 검증이 설계대로 잠그라고 지적했습니다 |
| F-04 | — | `getState()` 에 `batch`·`batchPlan`·`frozenBy` 키를 더함 | 흐름 시험이 화면 상태를 읽을 자리 |
| F-05 | 7.6 걸음 5 '표에서 물체를 골라 Delete' | 첫 사진이 일괄에서 분석된 뒤(둘째 사진 관문)에 함. 4b·5b 는 첫 사진을 붙잡은 동안에 함 | 첫 사진이 분석되기 전에는 표에 물체가 없습니다 |

화면 구현자가 알려 둔 것(고치지 않음): 다시 시도가 성공한 뒤에도 앞 내보내기의 '내보내지 않은 사진 …' 알림이 남습니다(기존 내보내기 알림 동작). 일괄 중 분리 설정의 구획 버튼·켬 스위치는 잠겨 있지만 겉모습은 내보낼 때와 같습니다.

## 재확인 뒤 주 작업자 고침(2026-12-21)

재확인(검증 재수정 뒤 독립 확인)은 N1~N3·N5·U1~U7 을 '고침', N4·U9 를 '부분', U8 을 '고치지 않음(의도)'으로 보았고, 새로 낮은 정도의 지적 셋을 냈습니다.

| 지적 | 내용 | 처리 | 시험(고치기 전 실패를 먼저 확인) |
|---|---|---|---|
| RV-1 | 명령줄에서 분석한 사진이 0장이고 실패만 있을 때 Ctrl+C 로 멈추면 결과 폴더에 `실패_목록.csv` 만 생기고(분석조건.json 없음), 분석하지 않은 사진 이름은 어디에도 남지 않음(N4 의 남은 부분) | 고침. 이때는 콘솔에 '남은 사진 N장은 분석하지 않았습니다.' 다음에 '분석하지 않음 · <이름>' 을 한 장 한 줄로 적습니다(`batch._failure_only`). 결과 폴더는 SPEC 11장대로 `실패_목록.csv` 만 둡니다. 내보내기 중 원본이 바뀐 사진을 빼다가 0장이 된 경우도 같은 함수를 지납니다 | `test_batch_cli.py::test_분석_0장_실패만_있을_때_CtrlC_해도_분석하지_않은_사진_이름이_남는다`(고치기 전 KeyError 로 실패) |
| RV-2 | 1100×700 창에서 `#batch-fail-box` 가 최소 높이 96 px 라 줄 바뀐 실패 이름이 한 줄도 다 보이지 않음 | Phase 8(화면 다듬기, 1100 px 창 배치)로 넘깁니다. 칸 안 굴림으로 모두 볼 수는 있습니다 | — |
| RV-3 | 일괄 중에는 [영역 그리기]가 잠겨 있는데, 부분 영역 안내 줄은 그대로 '[영역 그리기]를 누른 뒤 …'라고 적음 | 고침. `draftGuide()` 가 `frozenBy() === 'batch'` 이면 `TEXT.partsGuideBatch`('모두 분석하는 동안에는 영역을 그릴 수 없습니다. 끝난 뒤에 [영역 그리기]를 눌러 주십시오.')와 영역 수를 적습니다. 꼭짓점을 찍던 중이면(다른 창에서 시작한 일괄) 꼭짓점 안내를 그대로 둡니다 | `test_app_batch_refix_e2e.py::test_RV3_일괄_중에는_부분_영역_안내가_잠긴_영역_그리기를_누르라고_하지_않는다`(고치기 전 실패) |
