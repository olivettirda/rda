<!-- 이 문서는 Phase 5 작업 흐름이 작업 폴더에 쓴 설계 문서(DESIGN_P5.md)를 2026-12-20 저장소로 옮긴 것입니다.
     본문에 나오는 /tmp/claude-0/... 경로는 그 작업의 임시 폴더라 남지 않습니다. 근거 기록으로만 읽어 주십시오.
     옮기면서 바꾼 것은 이 머리말과 맨 끝 13장(주 작업자의 재확인 N1~N3 고침과 완료 기준 대조)뿐입니다. -->

# Phase 5 설계(DESIGN_P5) — 색 범주(스포이트·겹쳐 보기·비율/평균 색 열·레시피 셋)

작성: 2026-12-20, 설계 담당. 가지 `phase5`(main 1bf70fc 에서 땀). 코드는 고치지 않았습니다.
근거: BRIEF.md(같은 폴더), CLAUDE.md, docs/SPEC.md 5.1·6·9·11·12장, docs/DESIGN.md 2.4·6·7·8장, docs/PHASE4_PLAN.md 25장, 사용수칙.txt, 지금 코드(아래 줄 번호는 1bf70fc 기준).

이 문서만 보고 파이썬 담당(이하 [파이썬])과 화면 담당(이하 [화면])이 서로 맞게 만들 수 있도록 썼습니다. 둘이 함께 지켜야 하는 약속은 [약속]으로 표시했습니다.
수치 옆의 표시: [돌려 봄] = 이 설계 중에 실제로 실행해 얻은 값(부록 A에 명령과 출력), [어림] = 실행하지 않고 어림한 값.

**고침 1판(2026-12-20, 설계 담당)**: 비판 C-01~C-16 을 반영했습니다. 바뀐 자리에는 `[고침 C-xx]` 를 달았고, 받아들임·거절과 그 까닭은 10장 '비판 처리'에 id 별로 적었습니다. 고치며 설계자가 새로 찾은 문제는 10.2 에 적었습니다. 1판 원본은 `/tmp/claude-0/s/803465501770/scratchpad/p5/design/DESIGN_P5.before_fix1.md` 에 남겼습니다.

차례
1. 레시피 파일과 불러오기 규칙
2. 세션 자료 꼴
3. HTTP API
4. 결과표·내보내기 열
5. 화면
6. 시험 계획
7. 하지 않는 것(후순위)과 틀만 두는 것
8. 바꾼 것과 까닭(BRIEF 와 다른 점)
9. 열린 질문
부록 A. 설계 중 실행한 확인
부록 B. 고칠 파일 목록(담당별)
부록 C. 사용자 메모리에서 쓴 것
10. 비판 처리(고침 1판, 문서 맨 끝)

---

## 1. 레시피 파일과 불러오기 규칙 [파이썬]

### 1.1 파일 셋(전체 내용)

`plantimg/recipes/seed_shape.json` 은 한 글자도 바꾸지 않습니다. 아래 셋을 새로 만듭니다. 들여쓰기 2칸, UTF-8(BOM 없음), 끝 줄바꿈 하나.

`plantimg/recipes/seed_color.json`
```json
{
  "format": "plantimg.recipe/1",
  "name": "종자 색 비율",
  "engine_recipe": "종자",
  "definition": "Feret",
  "segmentation": {
    "kind": "samples"
  },
  "categories": [
    {"name": "배경", "background": true},
    {"name": "투명부", "background": false},
    {"name": "백색부", "background": false}
  ],
  "with_color": true,
  "settings": {},
  "note": "표본색 분류(docs/SPEC.md 5.1)로 물체를 나누고, 물체마다 범주별 면적 비율과 평균 색을 냅니다. 범주는 배경, 투명부, 백색부이고 표본색은 화면에서 스포이트로 찍습니다(처음에는 비어 있음). 엔진 레시피가 '종자'라서 SG 여섯 열도 결과표 맨 끝에 나옵니다. 붙은 물체 분리 등 기본값은 엔진 레시피(plantimg.pipeline.RECIPE_DEFAULTS['종자'])에서 옵니다."
}
```

`plantimg/recipes/leaf_shape.json`
```json
{
  "format": "plantimg.recipe/1",
  "name": "잎 면적·형태",
  "engine_recipe": "잎",
  "definition": "Feret",
  "segmentation": {
    "kind": "auto_threshold",
    "default_method": "otsu",
    "methods": ["otsu", "triangle", "manual"]
  },
  "with_color": true,
  "settings": {},
  "note": "자동 임계값으로 잎을 나누고 면적·형태와 평균 색을 냅니다. 색 범주는 없습니다. 기본값(구멍 메우기 끔, 가장자리 물체 제외 끔 등)은 엔진 레시피(plantimg.pipeline.RECIPE_DEFAULTS['잎'])에서 옵니다."
}
```

`plantimg/recipes/leaf_lesion.json`
```json
{
  "format": "plantimg.recipe/1",
  "name": "잎 변색·병반",
  "engine_recipe": "잎",
  "definition": "Feret",
  "segmentation": {
    "kind": "samples"
  },
  "categories": [
    {"name": "배경", "background": true},
    {"name": "건전", "background": false},
    {"name": "황화", "background": false},
    {"name": "괴사", "background": false}
  ],
  "with_color": true,
  "settings": {},
  "note": "표본색 분류(docs/SPEC.md 5.1)로 잎을 나누고, 잎마다 건전·황화·괴사의 면적 비율과 평균 색을 냅니다. 표본색은 화면에서 스포이트로 찍습니다(처음에는 비어 있음). 기본값은 엔진 레시피(plantimg.pipeline.RECIPE_DEFAULTS['잎'])에서 옵니다."
}
```

레시피 목록 순서(화면 고르기 상자의 순서) [약속]: `seed_shape`, `seed_color`, `leaf_shape`, `leaf_lesion`, 그 뒤에 '내 레시피'(이름순). `list_recipes()` 는 지금처럼 파일 이름순(`leaf_lesion, leaf_shape, seed_color, seed_shape`)을 돌려주므로, 화면 순서는 `plantimg/recipes/__init__.py` 에 새 상수 `BUILTIN_ORDER = ("seed_shape", "seed_color", "leaf_shape", "leaf_lesion")` 로 정하고 목록에 없는 파일은 그 뒤 이름순으로 둡니다.

### 1.2 불러오기 확인 규칙(`_check` 넓히기)

형식 이름은 그대로 `"plantimg.recipe/1"` 입니다(넓히기만 하고, 예전 파일은 그대로 읽힘).

- `segmentation.kind` 는 `"auto_threshold"` 또는 `"samples"`. 그 밖이면 RecipeError("레시피 파일 '%s'의 segmentation.kind 는 'auto_threshold' 나 'samples' 여야 합니다.").
- `"auto_threshold"`: 지금 규칙 그대로(methods, default_method). `categories` 키가 있으면 RecipeError(자동 임계값 레시피에는 범주가 없음).
- `"samples"`:
  - `segmentation` 에 `methods`·`default_method` 가 있으면 RecipeError(표본색 레시피는 임계값 방법을 쓰지 않음).
  - `categories`: 목록, 길이 2 이상 `MAX_CATEGORIES`(12, 배경 포함) 이하. 원소는 dict 이고 `name`(문자열), `background`(bool, 꼭 적음)를 가집니다.
  - `background: true` 인 범주는 정확히 하나이고 이름은 `"배경"`. 배경이 아닌 범주가 하나 이상.
  - 이름마다 `category_name_problem(name, others, background)`(1.3)이 None 이어야 합니다.
  - `points`(선택, '내 레시피' 파일에만 있음): 목록, 길이 `MAX_POINTS`(50) 이하. 원소 `{"rgb": [r, g, b](0~255 정수 셋), "x": 0 이상 정수, "y": 0 이상 정수, "image": 문자열}`.
- `with_color`(선택): 있으면 bool. 없으면 쓰는 쪽에서 `.get("with_color", False)`.
- `based_on`, `saved_at`(선택, 내 레시피): 있으면 문자열.
- 돌려주는 dict: 지금처럼 `dict(data)` 에 `settings`, `segmentation`(auto_threshold 는 지금과 같이 `methods` 를 목록으로), `id` 를 넣습니다. **새 키를 기본값으로 채우지 않습니다.** 표본색 레시피의 `categories` 는 원소마다 dict 를 새로 만들어(`dict(c)`, `points` 가 있으면 원소도 새 dict) 넣습니다(호출하는 쪽이 고쳐도 다음 불러오기에 영향이 없게).
- **불변 확인** [약속]: `load_recipe("seed_shape")` 가 돌려주는 dict 는 1bf70fc 와 키·값이 같습니다. 시험은 1bf70fc 에서 얻은 dict 를 시험 파일 안에 글자 그대로 적어 견줍니다(6.2 ①).
- `load_recipe` 의 경로 인자는 지금처럼 받습니다('내 레시피'는 경로로 읽음). 내 레시피의 `id` 는 세션이 `"user:" + 파일 이름(확장자 뺌)` 으로 바꿔 씁니다(load_recipe 는 지금처럼 파일 이름만 넣음).

### 1.3 이름 규칙(한 곳에) [약속]

`plantimg/recipes/__init__.py` 에 두 함수를 더하고, 레시피 확인과 세션 오류가 모두 이것만 씁니다(규칙이 두 곳에 생기지 않게). 두 함수는 문제의 code 만 돌려주고 글은 세션 TEXT(3.6)에 있습니다.

`category_name_problem(name, others=(), background=False)` → None 또는 code. 이름은 부르는 쪽이 앞뒤 빈칸을 지운(strip) 뒤 넘깁니다. 표의 순서대로 보고 처음 걸린 code 하나만 돌려줍니다.
| 순서 | 조건 | code |
|---|---|---|
| 1 | 문자열이 아니거나 빈 글 | `category_name_empty` |
| 2 | 20자 넘음(`len` 기준) | `category_name_long` |
| 3 | 쉼표 `,`, 큰따옴표 `"`, 줄바꿈 등 제어 문자(`unicodedata.category(ch)[0] == "C"`)가 있음 | `category_name_chars` |
| 4 | 첫 글자가 `=`, `+`, `-`, `@` 가운데 하나(범주 이름은 CSV 머리글 `<이름>_px` 의 맨 앞에 오므로 엑셀이 수식으로 읽을 수 있음) [고침 C-13] | `category_name_start` |
| 5 | `background` 가 거짓인데 이름이 `"배경"` 이나 `"배경으로분류"`(열 이름 `배경으로분류_px` 와 겹침) | `category_name_reserved` |
| 6 | `others`(다른 범주 이름들)에 같은 이름이 있음(대소문자 그대로 비교) | `category_name_taken` |

`recipe_name_problem(name, builtin_names=())` → None 또는 code.
| 순서 | 조건 | code |
|---|---|---|
| 1 | 문자열이 아니거나 빈 글 | `recipe_name_empty` |
| 2 | 40자 넘음 | `recipe_name_long` |
| 3 | 제어 문자, 또는 파일 이름에 못 쓰는 글자(빗금 `/`, 역빗금, 쌍점 `:`, 별표 `*`, 물음표 `?`, 큰따옴표, 꺾쇠 `<` `>`, 세로줄)가 있음, `.` 으로 시작하거나 `.`·빈칸으로 끝남, Windows 예약 이름(`CON PRN AUX NUL COM1~COM9 LPT1~LPT9`, 대소문자 무시) | `recipe_name_chars` |
| 4 | 기본 레시피 이름(종자 형태, 종자 색 비율, 잎 면적·형태, 잎 변색·병반)과 같음 | `recipe_name_builtin` |

레시피 이름에는 4번(수식 머리 글자) 규칙을 두지 않습니다. 레시피 이름은 CSV 에 쓰지 않고, xlsx 셀은 지금처럼 글자형(`data_type = 's'`)으로 쓰며, 폴더 이름은 날짜·시각이 앞에 붙기 때문입니다.

상수: `MAX_CATEGORIES = 12`(배경 포함), `MAX_POINTS = 50`(범주 하나), `CATEGORY_NAME_MAX = 20`, `RECIPE_NAME_MAX = 40`, `SAMPLE_DIAMETER = 9`(스포이트 지름 px, SPEC 5.1). 상한 둘(12, 50)은 [어림]으로 정했습니다(9장 열린 질문).

### 1.4 engine.py 에 더할 이름 [파이썬]

P4-8(화면 서버는 엔진을 engine.py 로만)에 따라 다음을 `plantimg/app/engine.py` 에서 옮겨 줍니다(값은 바꾸지 않음): `sample_color`(plantimg.segment), `list_recipes`, `RECIPE_DIR`, `BUILTIN_ORDER`, `category_name_problem`, `recipe_name_problem`, `MAX_CATEGORIES`, `MAX_POINTS`, `SAMPLE_DIAMETER`(plantimg.recipes). `__all__` 에도 더합니다.

---

## 2. 세션 자료 꼴 [파이썬, 화면은 읽기만]

### 2.1 세션이 드는 레시피 [고침 C-08, C-09, C-12]

- `self.recipes = {id: 레시피 dict}`. 값은 **`load_recipe` 가 돌려준 dict 그대로**(또는 생성자 인자 `recipe`)이고, 화면용 키(`group`, `file` 등)를 붙이지 않습니다. 화면용 정보는 따로 둡니다: `self.recipe_meta = {id: {"group": "기본" | "내 레시피", "file": 내 레시피 파일 절대 경로 또는 None}}`, 목록 순서 `self.recipe_order = [id, ...]`. `/api/state` 의 `recipes`(2.5)는 이 셋을 합쳐 응답 때마다 새로 만듭니다(세션이 든 dict 를 고치지 않음).
- 시작할 때 읽는 차례: `BUILTIN_ORDER` 넷 → `RECIPE_DIR` 의 나머지 파일(이름순, group '기본') → '내 레시피' 폴더(2.6)의 `*.json`(이름순, group '내 레시피'). 내 레시피는 `load_recipe(경로)` 가 돌려준 dict 를 얕게 복사해 `id` 만 `"user:" + 파일 이름(확장자 뺌)` 으로 바꿉니다. 읽지 못한 내 레시피 파일은 건너뛰고 `self.recipes_skipped = [{"file": 파일 이름, "message": RecipeError 글}]` 에 적습니다(기본 레시피를 읽지 못하면 지금처럼 예외).
- 생성자 인자 `Session(recipe=r)`(기존 시험 `make_client(recipe=...)`, `tests/integration/recipe_server.py` 가 씀) 규칙 [고침 C-09]:

  | r 의 `id` | 하는 일 |
  |---|---|
  | 기본 레시피 id 와 같음(예: 시험의 `dict(load_recipe(), engine_recipe="잎", name="잎 형태")` 는 id 가 `seed_shape`) | 그 자리의 파일 레시피를 r 로 바꿉니다(목록 자리, group '기본' 그대로) |
  | 목록에 없는 id(예: recipe_server 가 `분리 켬.json` 을 읽으면 id 는 `분리 켬`) | 목록 **맨 앞**에 넣습니다(group '기본') |
  | `"user:"` 로 시작함 | `ValueError`(내 레시피 id 와 겹치지 않게. 지금 이렇게 부르는 코드·시험은 없음) |

  어느 경우든 r 이 처음 '지금 레시피'가 되고, 목록에 있으므로 `_recipe_of` 로 찾을 수 있고 `PUT /api/recipe` 로 다시 고를 수 있습니다. 기존 `tests/unit/test_recipe_seed_shape.py`, `tests/integration/test_app_recipe_reset_e2e.py`(recipe_server 사용), `test_app_sg_api.py`·`test_app_review_fixes.py`·`test_export_sg.py` 의 `Session(recipe=...)` 는 고치지 않고 통과해야 합니다(6.4). 새 시험 6.2 ③-ㅂ 이 recipe_server 꼴(목록에 없는 id)을 따로 확인합니다.
- `self.recipe`, `self.engine_recipe` 는 이름 그대로 '세션의 지금 레시피'를 뜻합니다(BRIEF P5-2 '모든 새 분석 요청이 쓰는 레시피'). 바꿀 때 둘을 함께 바꿉니다. `self.recipe` 는 `self.recipes[지금 id]` 와 같은 객체(순수 dict)입니다.
- 사진마다 쓰는 레시피는 사진 설정의 `"recipe"`(id)입니다(2.2). **사진에 관한 계산(`_settings_view`, `_min_area_view`, `_thin_view`, `_validate_settings`, `_parse_settings` 의 reset, `_parse_threshold`, `_analysis_steps`, `result()` 의 정의·열)은 `self.engine_recipe` 대신 그 사진 설정의 레시피를 씁니다.** 도움 함수 `self._recipe_of(settings)` → 레시피 dict, `self._engine_of(settings)` → 엔진 레시피 이름. 레시피를 목록에서 지우는 길은 없고(내 레시피 덮어쓰기는 3.7 이 막음) 그래서 id 는 늘 목록에 있습니다. 종자 형태만 쓰는 흐름에서는 둘이 지금 값과 같으므로 동작이 바뀌지 않습니다. 사진 설정이 어느 길에서 만들어지고 바뀌는지는 2.2.1 에 모두 적었습니다.
- 분석 보관본(2.4)에는 분석에 쓴 레시피 dict 의 **깊은 사본**(`copy.deepcopy`, 순수 dict) `"recipe"` 를 둡니다. 내보내기·결과 보기는 이 사본을 씁니다(내 레시피를 나중에 덮어써도 지난 분석의 이름·엔진이 바뀌지 않게).
- [고침 C-12] **정의 문구의 출처**: 지금 `self.recipe["definition"]` 을 쓰는 세 자리(`_recipe_view` 는 그대로 세션 지금 레시피용. 바꾸는 것은 `result()` 의 정의 문구 대체 경로와 `_export_definition` 의 대체 정의, `_export_work` 의 `definition is None` 기본값)는 사진마다 **그 사진 보관본의 레시피 사본**의 `definition` 을 씁니다. 여러 사진을 내보낼 때의 규칙은 4.7 에 있습니다.

### 2.2 사진 설정(settings)

지금 꼴 `{"method", "value", "given"}` 에 키를 더합니다.
```text
{
  "method": "otsu" | "triangle" | "manual" | "samples",   # 표본색 레시피는 "samples"
  "value":  수동 임계값 또는 None,                          # 표본색 레시피는 None
  "given":  {엔진 SETTING_KEYS 의 일부},                    # 지금과 같음
  "recipe": "seed_shape" | "seed_color" | ... | "user:<이름>",   # 새 키, 모든 레시피
  "samples": [                                               # 새 키, 표본색 레시피에만
    {"name": "배경", "background": true,
     "points": [{"rgb": [245, 246, 240], "x": 127, "y": 445, "image": "잎두장_번짐.png", "image_id": "i1"}]},
    {"name": "건전", "background": false, "points": [...]},
    ...
  ]
}
```
- `samples` 의 순서 = 범주 순서 = 결과 열 순서 [약속]. 배경 범주는 늘 맨 앞입니다(더하는 범주는 끝에 붙음).
- 점의 `x`, `y` 는 서버가 `math.floor` 한 정수(엔진 `sample_color` 가 실제로 쓴 중심 픽셀, 좌표 약속 [c, c+1)). 화면은 표시할 때 픽셀 중심 `(x + 0.5, y + 0.5)` 에 그립니다.
- `image` 는 찍은 사진의 파일 이름(분석 조건 기록용), `image_id` 는 이 세션의 사진 번호(화면이 '이 사진에서 찍은 점'만 사진 위에 그릴 때 씀). '내 레시피' 파일에 쓸 때는 `image_id` 를 뺍니다.
- `default_settings(recipe)`(인자로 레시피를 받게 넓힘, 인자를 빼면 지금 레시피): 자동 임계값 레시피는 지금과 같은 `{"method": default_method, "value": None, "given": dict(settings)}` 에 `"recipe": id` 를 더한 것. 표본색 레시피는 `{"method": "samples", "value": None, "given": dict(settings), "recipe": id, "samples": 지금 표본색(2.3)의 사본}`.
- 사진을 열 때 설정은 그때의 지금 레시피로 만듭니다(지금과 같은 자리).
- 겹친 dict 라서 엄격 키 시험이 없습니다(맨 위 키 집합만 시험함). `info.settings`·`result.settings` 의 꼴은 2.5.

#### 2.2.1 설정을 만들고 바꾸는 모든 길과 recipe·samples 이어받기 [고침 C-03]

원칙: **사진 설정 dict 를 '새로' 만드는 곳은 `default_settings(레시피)` 하나뿐**입니다. 나머지 길은 지금 설정의 깊은 사본 위에 바꿀 키만 덮어씁니다. 그래서 `recipe`·`samples` 가 어느 길에서도 저절로 사라지지 않습니다. 아래 줄 번호는 1bf70fc 의 `plantimg/app/session.py` 입니다.

| 길(지금 코드) | 지금 하는 일 | 고친 뒤 recipe·samples |
|---|---|---|
| 사진 열기 `open_paths`(840행) | `img.settings = self.default_settings()` | `default_settings()`(지금 레시피). 표본색 레시피면 지금 표본색 사본 |
| 목록에서 뺐다 다시 연 사진(`_removed` 되살림, 820~835행) | 간직한 상태 그대로 | 분석하지 않았고 기다리는 분석이 없고 설정 레시피가 지금 레시피와 다르면 `_follow_current_recipe(img)`(3.1 의 2번과 같은 한 함수)를 부름. 그 밖은 간직한 설정 그대로 |
| 분석 요청 `request_analysis`(1254행 `settings = {"method": …, "value": …, "given": …}`) | 새 dict 를 만듦 → **두 키가 사라짐** | `settings = copy.deepcopy(current)` 뒤 `method`·`value`·`given` 만 덮어씀(current = 기다리는 분석이 있으면 그 설정, 아니면 `img.settings`) |
| 기본값 쓰기 `reset_settings`(`_parse_settings(reset=True)`, 1182행 `self.recipe.get("settings")`) | 세션 레시피의 settings | `_recipe_of(current)` 의 settings 에서 시작. recipe·samples 는 그대로(표본색은 '기본값 쓰기'로 지우지 않음) |
| 임계값 방법 확인 `_parse_threshold`(1154행) | 세션 레시피의 methods | 사진 레시피의 methods. 표본색 레시피는 3.4 규칙 |
| 설정 확인 `_validate_settings`(1060행 `self.engine_recipe`) | 세션 엔진 레시피 | 넘겨받은 settings 의 엔진(`_engine_of(settings)`) |
| 축척 `set_scale`(1072행) | `copy.deepcopy(pend or img.settings)` 를 넘김 | 그대로 이어짐. 확인만 사진 레시피로 |
| 같은 폴더에 축척 적용 `apply_scale_to_folder`(1106행) | 설정을 바꾸지 않음 | 그대로. `_validate_settings(t.settings, …)` 가 t 의 레시피로 확인 |
| 분석 끝 `_analysis_steps`(1383행 `img.settings = copy.deepcopy(settings)`) | pend 설정을 그대로 씀 | 그대로(위 규칙으로 recipe·samples 가 들어 있음) |
| 되돌리기·다시 하기 `_restore`(1425행) | 스냅숏 settings 를 그대로 되살림 | 그대로 되살리되 2.3 의 규칙 하나(분석 전 상태로 가는 '표본색 바꾸기' 아닌 항목은 samples 를 지금 표본색으로) |
| 레시피 바꾸기 `PUT /api/recipe`(3.1), `POST /recipe`(3.2) | (새 길) | `default_settings(새 레시피)` |
| 표본색 바꾸기 `POST /samples`(3.3) | (새 길) | 지금 설정 깊은 사본에서 `samples` 만 바꿈 |
| 분석 전 사진 맞추기 `_sync_unanalyzed`(2.3) | (새 길) | `samples` 만 지금 표본색 사본으로 |
| '다시 분석 필요' 판정 `status()`(571행, 지금은 `mm_per_px` 만 봄) | — | 보관본 settings 와 지금 settings 의 `recipe`·`samples` 도 견줌(2.5) |
| 기록 스냅숏 `snapshot()`(567행) | settings 깊은 사본 | 그대로(두 키가 함께 들어감) |
| 보관본 `archives[aid]["settings"]`(1371행) | pend 설정 깊은 사본 | 그대로 |
| 내 레시피 저장(3.7), 응답 보기(2.5) | — | 읽기만 |

시험(6.2 ③-ㄱ): ⓐ 표본색 사진을 분석한 뒤 `img.settings` 와 보관본 `settings` 의 recipe·samples 가 분석 전과 같음, ⓑ 분석 → 되돌리기 → 다시 하기 뒤에도 같음, ⓒ 분석한 사진의 축척 바꾸기(다시 분석 작업) 뒤에도 같음, ⓓ `reset_settings: true` 분석 뒤 samples 그대로, ⓔ 종자 형태 사진도 분석·되돌리기 뒤 `settings.recipe == "seed_shape"`. 이 시험들은 `request_analysis` 를 지금 코드대로(새 dict) 두면 실패해야 합니다.

### 2.3 레시피마다 '지금 표본색' [고침 C-04, C-05]

- `self.current_samples = {recipe_id: samples 목록}`. 표본색 레시피마다 하나. 처음 값은 레시피 파일의 `categories`(기본 레시피는 점이 없음, 내 레시피는 파일의 점. `image_id` 는 None).
- **바뀌는 때는 이 둘뿐입니다**:
  1. 표본색 바꾸기 요청(3.3)이 받아들여질 때: 그 요청이 만든 samples.
  2. 되돌리기·다시 하기가 **kind 가 `"samples"` 인 기록 항목**을 적용할 때: 그 항목이 되살린 설정의 samples(그 설정의 레시피가 표본색 레시피일 때, 그 레시피 자리에).
  축척·분석·다시 분석·레시피 바꾸기·물체 빼기/되살리기 항목의 되돌리기·다시 하기는 `current_samples` 를 바꾸지 않고 맞추기(`_sync_unanalyzed`)도 하지 않습니다. 그래서 A 사진에서 새로 찍은 지금 표본색이 B 사진의 축척 되돌리기로 옛 값이 되는 일이 없습니다(사용수칙의 '되돌리기는 사진 단위'를 넓히지 않음). BRIEF P5-3 의 '그 레시피 사진에서의 되돌리기·다시 하기'를 '표본색 바꾸기 항목의 되돌리기·다시 하기'로 좁혔습니다(8장 D11).
- 1 이나 2 로 바뀐 뒤 **분석하지 않은 사진 맞추기** `_sync_unanalyzed(recipe_id, except_id)`: `analysis is None`, `pending is None`, 설정 레시피가 그 레시피인 다른 사진마다 `settings["samples"]` 를 새 값의 사본으로 바꾸고 `version += 1`(기록에는 넣지 않고, 기록 스냅숏 속 samples 도 고치지 않음).
- **분석 전 사진의 표본색은 늘 지금 표본색입니다.** 맞추기가 스냅숏을 고치지 않아도 이것이 지켜지도록 되살리기 규칙을 하나 둡니다(C-05): `_apply` 가 스냅숏을 되살릴 때, 되살린 상태가 분석 전(`analysis is None`)이고 그 설정 레시피가 표본색 레시피이며 적용하는 항목의 kind 가 `"samples"` 가 아니면, 스냅숏의 samples 대신 `current_samples[그 레시피]` 의 깊은 사본을 넣습니다. 그래서 분석 전 사진에서 축척을 되돌려도 옛 표본색이 살아나지 않고, 옛 값이 지금 표본색으로 올라가지도 않습니다(위 2 에 해당하지 않음). kind 가 `"samples"` 인 항목은 스냅숏 값을 그대로 되살리고 위 2 대로 지금 표본색이 됩니다.
- 분석한 사진의 표본색은 자기 값입니다(맞추기 대상이 아님). `samples_current`(2.5)가 지금 표본색과 같은지 알려 줍니다.
- 레시피를 바꿔 다시 분석하는 사진(3.2)도 지금 표본색을 씁니다.
- 시험(6.2 ③-ㄴ, 모두 같은 표본색 레시피의 사진 A·B):
  ⓕ (C-04) A(분석 전)에서 표본 찍기 → B 에서 축척 바꾸기 → B 축척 되돌리기 → `current_samples` 는 A 가 만든 값 그대로, A·B 의 samples 도 그 값.
  ⓖ (C-05) A(분석 전)에서 축척 바꾸기 → B 에서 표본 찍기(A 가 맞춰짐) → A 축척 되돌리기 → A 의 samples 는 B 가 만든 값(축척 바꾸기 전의 옛 값이 아님), current 그대로. 다시 하기도 같음.
  ⓗ 분석한 A 에서 표본 찍기 → Ctrl+Z → current 가 되살린 값이 되고 분석 전 B 가 맞춰짐 → Ctrl+Y → 다시 찍은 값.
  ⓘ 분석한 A 에서 물체 빼기·되돌리기, 축척 바꾸기(작업 끝)·되돌리기는 current 와 B 를 바꾸지 않음.
  ⓕ·ⓖ 는 1판 규칙(그 레시피 사진의 모든 되돌리기가 current 를 바꿈, 스냅숏 samples 그대로 되살림)으로 구현하면 실패해야 합니다.

### 2.4 분석 보관본(archives[aid])에 더할 것

지금 키(`id, result, packed, outlines, geometry, mm_per_px, scale, settings, analyzed_at, shape`)는 그대로 두고 더합니다.
| 키 | 언제 | 값 |
|---|---|---|
| `recipe` | 늘 | 분석에 쓴 레시피 dict 의 깊은 사본(순수 dict, 2.1) |
| `categories` | 표본색 레시피 | `[{"name", "background", "rgb": 첫 표본 RGB, "n_points"}]`(분석에 쓴 samples 에서) |
| `overlay_png` | 표본색 레시피 | 겹쳐 보기 PNG 바이트(2.4.2) |
| `overlay` | 표본색 레시피 | `{"level", "width", "height"}`(PNG 크기와 뷰어 단계) |

#### 2.4.1 범주 지도는 보관하지 않고 내보낼 때 다시 셈 [파이썬, 고침 C-11, 8장 D10]

1판은 원본 크기 범주 지도를 보관본마다 압축해 두었습니다(BRIEF P5-4). 고친 판은 **보관본에 범주 지도를 두지 않습니다.**
- `_analysis_steps` 는 엔진 결과의 `category_labels` 로 겹쳐 보기 PNG(2.4.2)만 만들고 바로 버립니다. 캐시(`_cache`)에도 두지 않습니다(R-05).
- QA 그림(4.6)에 쓸 범주 지도는 내보낼 때 사진마다 `classify_by_samples(rgb, 분석에 쓴 samples)` 로 다시 셉니다. 내보내기는 지금도 사진마다 원본을 다시 읽고(지금 사진이 아니면 `export._read_rgb`) SHA-256 이 열 때와 같은지 확인하므로 분석 때와 같은 영상입니다. 분류는 결정적입니다:
  - [돌려 봄] 420×940 C02 열화 장면: 기본 일꾼, `workers=1, chunk_rows=37`, 입력 사본 셋 모두 `np.array_equal` 참.
  - [돌려 봄] 14000×9900(C02 열화 장면 타일, 물체 374): `analyze_image` 의 `category_labels` 와 다시 센 지도가 같음, 범주 이름 같음, 다시 센 지도로 `category_ratios` 를 부르면 물체마다 counts·excluded_px 가 결과와 모두 같음. 다시 세기 1.85 s, `category_ratios` 1.17 s.
  - 비판자도 14000×9900 에서 `workers=1, chunk_rows=37` 로 다시 분류해 같음(equal=True, 3.98 s)을 확인했습니다.
- 내보낼 때의 확인(값을 바꾸지 않고 멈춤): 다시 센 범주 이름이 보관본 `category_names` 와 다르거나, 그 사진의 라벨(압축본에서 푼 것, 사용자 제외로 지우기 **전**)과 다시 센 지도로 부른 `category_ratios` 의 물체마다 `counts`·`excluded_px` 가 보관본 결과의 `ratios` 와 하나라도 다르면 `ExportError("category_mismatch")`(3.8)로 내보내기를 멈춥니다.
- 그래서 `store.pack_categories`·`unpack_categories` 는 만들지 않습니다(1판 부록 B 에서 뺌). 보관본이 사진마다 10개까지 쌓여도 범주 때문에 늘어나는 것은 겹쳐 보기 PNG(14000×9900 에서 297 KB [돌려 봄], 2.4.2)와 범주 요약(이름·첫 표본색)뿐입니다.
- 비용 [돌려 봄]: 14000×9900 사진 한 장 내보낼 때 ≈ 3 s 가 더 듭니다(다시 세기 1.85 s + 확인 1.17 s). 메모리는 4.6.

#### 2.4.2 겹쳐 보기 PNG(분석 때 미리 그림) [파이썬]

- 크기: 뷰어 피라미드(`viewer.pyramid_shapes(h, w)`) 단계 가운데 **가로·세로가 모두 2048 이하인 첫 단계** L. 사진이 작으면 L = 0(원본 크기). 예: 14000×9900 → L = 3(1750×1238), 420×940 → L = 0 [돌려 봄].
- 표본: 그 단계 픽셀 (i, j) 마다 원본 픽셀 `y = min(floor((i + 0.5) · H / h_L), H − 1)`, `x = min(floor((j + 0.5) · W / w_L), W − 1)` 한 점의 값(가장 가까운 픽셀. 흐리지 않음).
- 색: 그 점이 물체 안(최종 라벨 > 0)이고 범주가 배경 범주가 아니면 그 범주의 첫 표본 RGB + 알파 255. 그 밖(물체 밖, 배경 범주)은 알파 0(투명). 칠하는 범위는 '분석 결과의 물체(최종 라벨) 안'입니다: 사용자가 뺀 물체는 칠하고(9장 질문 3), 프로그램이 뺀 물체(가장자리·작음)는 최종 라벨에 없으므로 칠하지 않습니다. 이 범위는 화면 범례 아래 글로 알립니다(5.1, [고침 C-16]). QA 그림(4.6)은 qa.py 해석-2 그대로 사진 전체의 분류를 칠하므로 범위가 다릅니다.
- 배열 만들기 [고침 C-02]: 색을 숫자 튜플 리터럴로 쓰지 않습니다(`tests/unit/test_design_rules.py` 4번이 plantimg/ 의 `.py` 에서 0~255 정수 3·4개 튜플·목록과 대입되는 `(0, 0, 0, 0)` 을 잡음). 팔레트는 `pal = np.zeros((len(names), 4), np.uint8)` 를 만든 뒤 배경이 아닌 범주 i 마다 `pal[i, :3] = 첫 표본 rgb(목록 변수)`, `pal[i, 3] = 255`, 그림은 `rgba = pal[작은 범주 지도]` 뒤 `rgba[~물체 안] = 0` 으로 만듭니다. 표본색은 토큰이 아니라 잰 '자료'이므로 토큰 규칙의 예외이고(DESIGN 2.4 '색 범주: 표본색 그대로', 8장 2번 '사진 위 색 범주 표시 제외'), 그 예외는 이 꼴(자료에서 온 숫자)로만 씁니다.
- 진하기는 PNG 에 넣지 않습니다(화면이 globalAlpha 로 정함).
- 인코딩: `plantimg/app/viewer.py` 에 `encode_png_rgba(rgba)` 를 더해 `cv2.imencode(".png", cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA))` 로 만듭니다(메모리 안 인코딩이라 한글 경로 함정과 무관).
- 잰 값 [돌려 봄]: 14000×9900 에서 L = 3(1750×1238). 1판 값은 Pillow(압축 단계 6) 0.35 초, 147 KB(타원 장면). 고침 1판에서 `cv2.imencode('.png', cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA))` 로 다시 잼: 단계 표본·팔레트·인코딩까지 0.160 s, 297 KB (C02 열화 장면 타일, 물체 안 = 배경이 아닌 범주로 근사. `design/exp_fix_checks.py`). 실제 앱 경로의 시간은 구현 뒤 다시 잽니다.

### 2.5 응답에 더할 키 [약속]

원칙: **엄격 키 시험이 지키는 맨 위 키 집합은 범주·평균 색이 없는 결과에서 그대로 둡니다.** 새 정보는 (가) 겹친 dict(`settings` 보기) 안에, (나) 범주·평균 색이 있는 결과에만 있는 맨 위 키로, (다) `/api/state` 맨 위(엄격 시험 없음)에 둡니다.

`GET /api/state`(맨 위 키 더함):
```text
"recipe":       지금과 같은 _recipe_view() (키 집합 그대로: 표본색 레시피는 methods [], default_method "samples")
"recipe_id":    지금 레시피 id
"recipes": [    목록 순서 = 1.1 의 순서. 원소마다 그 레시피로 만든 _recipe_view() 의 키 전부(id, name, engine_recipe,
                definition, definitions, methods, default_method, settings, setting_keys, defaults,
                default_min_area_mm2, sg, thin_limits)에 아래 키를 더함
  {"id": "leaf_lesion", "name": "잎 변색·병반", "group": "기본" | "내 레시피",
   "kind": "auto_threshold" | "samples", "engine_recipe": "잎", "definition": "Feret",
   "with_color": true,
   "categories": [{"name": "배경", "background": true}, ...],      # 표본색 레시피만, 레시피 파일의 범주
   "samples": [... 2.2 꼴 ...],                                      # 표본색 레시피만, 지금 표본색(2.3)
   "file": "<내 레시피 파일 절대 경로>"}                              # 내 레시피만
]
"my_recipes_dir":   '내 레시피' 폴더 절대 경로(없어도 경로는 적음)
"recipes_skipped":  [{"file", "message"}]  (없으면 빈 목록)
```

사진 정보 `GET /api/images/<id>` 와 그 꼴을 쓰는 모든 응답(맨 위 키는 그대로, `settings` 안에 더함):
```text
"settings": {
  "method", "value", "given", "resolved",            # 지금과 같음
  "recipe": "leaf_lesion", "recipe_name": "잎 변색·병반", "recipe_kind": "samples",
  "samples": [...],                 # 표본색 레시피만. 이 사진의 지금 설정(img.settings)
  "samples_missing": ["황화"],      # 표본색 레시피만. 표본이 없는 범주 이름(범주 순서). 없으면 []
  "samples_pending": [...] | null,  # 표본색 레시피만. 기다리는 분석(pending)이 있고 그 samples 가 다르면 그 값
  "recipe_pending": "leaf_lesion" | null,   # 기다리는 분석의 레시피가 지금 설정과 다르면 그 id
  "samples_current": true | false   # 표본색 레시피만. 이 사진 samples 가 지금 표본색(2.3)과 같은지(점 좌표·색·이름·순서까지)
}
```
화면은 표본색 칸에 `samples_pending` 이 있으면 그것을, 없으면 `samples` 를 보입니다(축척의 pendingScale 같은 화면 쪽 상태를 새로 두지 않으려고 서버가 내려 줌).
[화면] 설정 구역(방법 단추, 기본값, 정의 단추)은 `state.recipe`(세션 지금 레시피)가 아니라 **지금 보는 사진의 레시피**(`state.recipes` 에서 `info.settings.recipe` 인 원소, 결과가 있으면 `result.settings.recipe`)로 그립니다. 종자 형태만 쓰면 둘이 같아 지금과 같습니다.

`status()`('다시 분석 필요' 판정) 넓히기: 지금 조건(mm_per_px 다름)에 더해, 분석 보관본의 설정과 지금 설정의 `recipe` 가 다르거나 `samples` 가 다르면 `"stale"`. 종자 형태만 쓰는 흐름에서는 둘이 늘 같으므로 판정이 바뀌지 않습니다.

결과 `GET /api/images/<id>/result`:
- `settings`(지금 settings_view): 위 사진 정보의 `recipe`, `recipe_name`, `recipe_kind`, `samples` 를 보관본 설정·레시피 사본에서 더합니다(분석에 쓴 값).
- `definition`·`definitions`·`sg_measured` 는 보관본 레시피의 엔진 레시피로 정합니다(종자 색 비율은 엔진 '종자'라 SG 가 있음).
- `columns`·`rows[].values`·`summary.means` 에 4.2 의 화면 열이 더해집니다(범주·평균 색이 있을 때만).
- 맨 위에 더하는 키(그 결과에 해당할 때만):
  - `"categories"`: 보관본 `categories`(범주가 있을 때만).
  - `"category_overlay"`: `{"analysis_id": aid, "level": L, "width": w_L, "height": h_L}`(범주가 있을 때만).
  - `"colors_measured"`: `true`(평균 색이 있을 때만).
- 그래서 seed_shape 결과의 키 집합은 `BASE_RESULT_KEYS | {"sg_measured", "thin"}` 그대로입니다.

편집·되돌리기 응답(`BASE_EDIT_KEYS`)은 키를 더하지 않습니다. `changed` 목록(지금 `['scale', 'analysis', 'exclusions']` 가운데)에는 되살린 설정의 `samples` 가 다르면 `'samples'`, `recipe` 가 다르면 `'recipe'` 를 더합니다(종자 형태 흐름에서는 생기지 않음).

내보내기 응답·기록(3.5)은 레시피가 섞였을 때만 `"recipes"` 를 더합니다.

### 2.6 '내 레시피' 폴더 [고침 C-15]

- 위치는 결과 폴더에서 끌어내지 않습니다(1판의 `dirname(results_dir)` 는 `--results D:\결과` 이면 드라이브 뿌리 `D:\내 레시피` 가 됨). `plantimg/app/paths.py` 에 `DEFAULT_MY_RECIPES_DIR = os.path.join(<저장소 뿌리>, "내 레시피")` 를 둡니다(`DEFAULT_RESULTS_DIR` 과 같은 뿌리, `--results` 와 상관없음).
- 시작 인자 `--my-recipes DIR`(기본 `DEFAULT_MY_RECIPES_DIR`, help '내 레시피 폴더(기본: 저장소 뿌리의 '내 레시피')')를 더합니다. `__main__` 이 `Session(results_dir=…, my_recipes_dir=os.path.abspath(…))` 로 넘기고 시작 글에 결과 폴더 줄처럼 한 줄 알립니다. 브라우저 시험(6.3)은 임시 폴더를 넘겨 저장소에 파일을 만들지 않습니다. argparse 영어 글 바꾸기 규칙(253행 근처)은 그대로 적용됩니다.
- `Session(my_recipes_dir=None)`(생성자 기본값)이면 내 레시피를 읽지도 쓰지도 않습니다: 목록은 기본 레시피뿐이고 `POST /api/recipes` 는 409 `recipe_save_unavailable`(3.8). 그래서 Session 을 직접 만드는 지금 단위 시험들이 개발 PC 의 '내 레시피' 폴더에 영향받지 않습니다. `/api/state` 의 `my_recipes_dir` 는 이때 null 이고 화면은 [레시피로 저장]을 숨깁니다.
- 폴더는 저장할 때만 만듭니다(`os.makedirs(exist_ok=True)`).
- `.gitignore` 에 `내 레시피/` 한 줄을 더합니다(확인: 1bf70fc 의 .gitignore 는 `.venv/ __pycache__/ *.pyc .pytest_cache/ results/ *.egg-info/` 여섯 줄이고 이 항목이 없음). 부록 B 에 적었습니다.

### 2.7 기록(되돌리기) 꼴

기록 항목 꼴은 그대로 `{"kind", "text", "before", "after"}`, 스냅숏도 그대로 `{"scale", "settings", "analysis", "user_excluded"}` 입니다(settings 안에 recipe·samples 가 들어가므로 따로 키를 늘리지 않음).
| 동작 | kind | text |
|---|---|---|
| 표본색 바꾸기(언제나 분석 작업 없이 바로, 3.3 [고침 C-07]) | `"samples"` | `"표본색 바꾸기"` |
| 사진 레시피 바꾸기(바로, 또는 작업이 끝날 때) | `"recipe"` | `"레시피 바꾸기"` |

`_analysis_steps` 의 기록 글 고르기(지금 `pend["kind"] == "scale"` → '축척 바꾸기')에 `"recipe"` → '레시피 바꾸기'를 더합니다(`"samples"` 는 작업을 만들지 않으므로 여기 오지 않음). 100단계·보관본 10개 규칙은 그대로입니다. 표본 찍기는 보관본을 늘리지 않습니다(작업이 없으므로). 되돌리기·다시 하기와 지금 표본색의 관계는 2.3 의 규칙(kind `"samples"` 항목만 current 를 바꿈, 분석 전 상태로 가는 다른 항목은 samples 를 지금 표본색으로)을 따릅니다.

---

## 3. HTTP API [약속]

모든 새 요청은 지금과 같은 보안 검사(토큰 머리글 `X-Plantimg-Token`, Origin, Host)를 거칩니다. 사진에 관한 요청은 지금처럼 `base_version`(정수)이 꼭 있고, 없으면 400 `no_version`, 다르면 409 `version_conflict`(`state`: 사진 정보)입니다. 분석 작업이 생기면 지금처럼 202 와 `job_id` 를 돌려주고 화면은 `/api/jobs/<id>` 로 따라갑니다. 새 순서 장치(새 번호, 새 잠금, 새 줄)를 만들지 않습니다(PHASE4_PLAN 25장, 사용수칙).

### 3.0 표본색 바꾸기를 분석 요청에 싣지 않고 따로 둔 까닭(결정)

`POST /api/images/<id>/samples` 를 따로 둡니다. 분석 요청 몸통에 싣지 않습니다.
1. 스포이트 색은 서버가 원본 해상도 영상(지금 사진의 `_cache["rgb"]`)으로 셉니다(BRIEF P5-3). 분석 요청은 지금 보는 사진이 아니어도 받는데(원본을 다시 읽음), 스포이트는 지금 보는 사진에서만 뜻이 있습니다. 요청을 나누면 '지금 보는 사진이 아님'(409 `not_loaded`)을 분석 요청 규칙에 섞지 않아도 됩니다.
2. 표본색을 바꾸는 요청은 분석 작업을 만들지 않고 설정만 바꿔 기록에 남깁니다(3.3, [고침 C-07]: 1판은 분석한 사진에서 점을 찍을 때마다 다시 분석 작업을 넣었는데, 범주마다 여러 점을 찍는 일이 사실상 '분석 중 조작'이 되어 사용수칙 (2)와 부딪쳤습니다). 분석 요청은 언제나 작업을 만드는 요청이라 이 갈래를 넣을 자리가 없습니다.
3. 화면은 응답의 판 번호·기록·설정 보기를 받기만 하면 됩니다(작업을 따라가지 않음). 다시 분석은 사용자가 [찍기 끝내기]나 [분석]을 누를 때 지금 분석 요청으로 한 번 합니다(5.2). 새 순서 장치가 없습니다.
4. 클릭 한 번이 요청 한 번이고 응답에 새 표본(서버가 센 RGB)이 바로 옵니다. 분석 요청에 실으면 색을 보려면 작업이 끝나기를 기다려야 합니다.

### 3.1 레시피 바꾸기(세션) `PUT /api/recipe`

몸통:
```json
{"recipe": "leaf_lesion", "image_id": "i1", "base_version": 7}
```
- `recipe`(필수): `state.recipes[].id` 가운데 하나. 아니면 400 `unknown_recipe`.
- `image_id`(선택): 지금 보는 사진. 주면 `base_version` 도 필수(없으면 400 `no_version`, 다르면 409 `version_conflict`).

하는 일(잠금 안에서, **모두 확인한 뒤에 바꿈**. 409·400 이면 아무것도 바뀌지 않음):
1. 세션 지금 레시피를 바꿉니다(`self.recipe`, `self.engine_recipe`).
2. 분석하지 않았고(`analysis is None`) 기다리는 분석도 없고(`pending is None`) 설정 레시피가 새 레시피와 다른 모든 사진에 `_follow_current_recipe(img)` 를 합니다(목록에서 뺐다 다시 연 사진도 이 함수를 씀, 2.2.1): 설정을 `default_settings(새 레시피)` 로 바꿉니다. 축척은 그대로. 그 사진의 **되돌리기 기록과 다시 하기 기록 둘 다**에서 kind 가 `"samples"`·`"recipe"` 인 항목을 지우고, 남은 항목(두 기록 모두)의 스냅숏 가운데 **분석 전 상태(`analysis is None`)인 스냅숏**의 `settings` 를 새 설정 사본으로 바꿉니다(되돌리거나 다시 해도 옛 레시피 설정으로 돌아가지 않게. 축척 되돌리기는 그대로 됨) [고침 C-15]. 분석한 상태를 가리키는 스냅숏(되돌리기로 분석 전이 된 사진의 다시 하기 쪽 등)은 보관본과 짝이므로 고치지 않습니다. 그 상태로 다시 하면 그 사진은 옛 레시피로 분석한 사진이 되고, 화면은 '이 사진은 …로 분석했습니다' 안내를 보입니다. 지운 뒤 남은 보관본 정리는 `_push` 와 같은 규칙(`_referenced` 에 없는 보관본 지움)을 씁니다. `version += 1`.
3. `image_id` 의 사진이 분석했거나 기다리는 분석이 있고 그 레시피가 새 레시피와 다르면 '사진 레시피 바꾸기'(3.2 의 하는 일)를 그 사진에 합니다. 기다리는 분석이 있는데 새 레시피로 분석할 수 없으면(표본 모자람) 409 `busy`(1~3 모두 하지 않음).

응답 200:
```json
{"recipe": {... _recipe_view() ...}, "recipe_id": "leaf_lesion", "recipes": [...],
 "changed_images": ["i2", "i3"],
 "image": null}
```
`image` 는 3번을 했거나 2번에서 그 사진이 바뀌었으면 3.2 응답과 같은 꼴, 아니면 null 입니다. 3번에서 분석 작업을 넣었으면 상태 코드는 202 입니다.

### 3.2 사진 레시피 바꾸기 `POST /api/images/<id>/recipe`

화면의 [지금 레시피로 다시 분석] 단추가 씁니다(세션 지금 레시피는 바꾸지 않음). 화면은 보내기 전에 5.3 의 순서(기다리는 설정 숫자 보내기 취소, 보내지 않은 설정 지움)를 따릅니다 [고침 C-06].
```json
{"recipe": "leaf_lesion", "base_version": 7}
```
하는 일:
- 새 설정 = `default_settings(레시피)`(표본색 레시피면 지금 표본색 사본). 축척은 지금 값(기다리는 분석이 있으면 그 축척).
- 분석할 수 있으면(자동 임계값 레시피, 또는 모든 범주에 표본이 있음) 그리고 (분석했거나 기다리는 분석이 있으면): `_submit_analysis(img, "recipe", scale, new)`. 작업이 끝날 때 결과·설정이 함께 바뀌고 기록 한 줄 '레시피 바꾸기'.
- 분석하지 않은 사진이면: 바로 바꾸고 기록 한 줄 '레시피 바꾸기'(작업 없음).
- 분석한 사진인데 표본이 모자라면: 바로 바꾸고 기록 한 줄. 지난 결과는 그대로 두고 상태는 '다시 분석 필요'(2.5 status).
- 기다리는 분석이 있는데 분석할 수 없으면 409 `busy`.
- 사진 레시피가 이미 그 레시피이면 아무것도 하지 않고 200(`job_id` null, 판 번호 그대로).

응답 200(바로 바꿈) 또는 202(작업):
```json
{"image_id": "i1", "version": 8, "status": "stale", "history": {...},
 "job_id": null, "settings": {... 2.5 의 settings 보기 ...}, "missing": ["건전", "황화", "괴사"],
 "warnings": []}
```
`missing` = 새 설정에서 표본이 없는 범주(자동 임계값 레시피면 []), `warnings` = 분석 요청과 같은 메모리 주의.

### 3.3 표본색 바꾸기 `POST /api/images/<id>/samples`

몸통 공통: `{"base_version": 7, "action": "..."}` 와 동작별 키.
| action | 더 받는 키 | 하는 일 |
|---|---|---|
| `add_point` | `category`(이름), `x`, `y`(원본 좌표, 실수 가능) | 지금 사진의 원본에서 `engine.sample_color(rgb, x, y, diameter=SAMPLE_DIAMETER)` 로 색을 세고 그 범주 끝에 점 `{"rgb", "x": floor(x), "y": floor(y), "image": 사진 이름, "image_id"}` 을 더함 |
| `remove_point` | `category`, `index`(그 범주 points 의 0부터 자리) | 그 점을 지움 |
| `add_category` | `name` | 범주 끝에 `{"name", "background": false, "points": []}` |
| `rename_category` | `category`, `name` | 이름을 바꿈(점은 그대로) |
| `remove_category` | `category` | 범주와 그 점을 지움 |
| `use_current` | 없음 | 이 사진 samples 를 지금 표본색(2.3)의 사본으로 바꿈 |

규칙(이 순서로 확인):
1. 사진이 없으면 404 `not_found_image`. 판 번호 확인(400 `no_version`/409 `version_conflict`). 기다리는 분석이 있으면(이 사진이 분석 중) 409 `busy`(지금 `_check_idle` 과 글, 아무것도 바꾸지 않음) [고침 C-07].
2. 이 사진의 설정의 레시피가 표본색 레시피가 아니면 400 `not_samples_recipe`.
3. `action` 이 위 여섯이 아니면 400 `bad_samples_action`.
4. `add_point` 는 지금 보는 사진이어야 합니다(`_is_current`). 아니면 409 `not_loaded`(지금 글 그대로). `x`, `y` 가 유한한 수가 아니면(불리언 포함) 400 `bad_point`, 사진 밖(0 ≤ x < W, 0 ≤ y < H 아님)이면 400 `point_outside`. 범주의 점이 이미 MAX_POINTS 이면 400 `too_many_samples`.
5. `category` 가 없는 이름이면 400 `unknown_category`(이름을 글에 넣음). `index` 가 정수가 아니거나 범위 밖이면 400 `unknown_sample`.
6. 배경 범주에 `rename_category`·`remove_category` 이면 400 `background_fixed`.
7. 새 이름(`add_category`·`rename_category`)은 앞뒤 빈칸을 지운 뒤 `category_name_problem` 의 code 로 400. `add_category` 로 범주가 MAX_CATEGORIES 를 넘으면 400 `too_many_categories`.

받아들이면(언제나 이 한 갈래, [고침 C-07]):
- 새 samples 로 새 설정을 만듭니다(`img.settings` 의 깊은 사본에서 samples 만 바꿈, 2.2.1).
- 바로 `img.settings` 를 바꾸고 기록 한 줄 '표본색 바꾸기'(kind `"samples"`), `version += 1` → 200. **분석 작업을 만들지 않습니다**(분석한 사진도). 그래서 점을 여러 번 찍어도 작업·보관본이 생기지 않습니다.
- 분석한 사진은 상태가 '다시 분석 필요'(stale, 2.5)가 되고 지난 결과는 그대로 보입니다. 다시 분석은 사용자가 [찍기 끝내기](모든 범주에 표본이 있을 때 화면이 분석 요청을 한 번 보냄)나 [분석]을 누를 때 합니다(5.2). 표본이 모자란 범주가 있으면 분석 요청은 400 `samples_missing`(3.4)입니다.
- `current_samples[레시피] = 새 samples`, 그리고 `_sync_unanalyzed`(2.3).
- 분석 전 사진은 표본이 다 차도 저절로 분석하지 않습니다. 사용자가 [분석]을 누릅니다(지금 흐름과 같음).
- 시험(6.2 ③-ㄷ): 분석한 사진에서 `add_point` 를 다섯 번 보내면 작업이 하나도 생기지 않고(`/api/jobs` 기록·`jobs.submit` 부름 수 그대로), `len(img.archives)` 가 그대로이고, 상태는 'stale', 기록은 다섯 줄. 그 뒤 분석 요청 한 번 → 작업 하나, 보관본 하나 늘어남. 기다리는 분석이 있을 때 `add_point` → 409 `busy` 이고 설정·기록·판 번호 그대로.

응답:
```json
{"image_id": "i1", "version": 9, "status": "new", "history": {...}, "job_id": null,
 "samples": [... 새 samples ...], "missing": ["괴사"],
 "point": {"category": "황화", "index": 0, "rgb": [215, 203, 72], "x": 621, "y": 609},
 "settings": {... 2.5 의 settings 보기 ...}, "warnings": []}
```
`point` 는 `add_point` 일 때만 있습니다(다른 동작은 null). `job_id` 는 늘 null 입니다(작업을 만들지 않음. 꼴을 축척 응답과 맞추려고 키는 둠) [고침 C-07].

### 3.4 분석 요청 `POST /api/images/<id>/analyze`(바꾸는 점만)

- 사진 설정(기다리는 분석이 있으면 그 설정)의 레시피가 표본색 레시피이면: 몸통의 `method`·`value` 는 없거나 `"samples"`·null 이어야 합니다(아니면 400 `bad_threshold`, 지금 글). 점이 하나도 없는 범주가 하나라도 있으면 400 `samples_missing`(`extra`: `{"missing": [이름...]}`, 범주 순서).
- `reset_settings: true` 는 사진 레시피의 `settings`(지금 레시피가 아님)에서 시작합니다. samples 는 바꾸지 않습니다(표본색은 '기본값 쓰기'로 지우지 않음).
- 새 설정은 `copy.deepcopy(current)` 위에 `method`·`value`·`given` 만 덮어써 만듭니다(2.2.1, [고침 C-03]).
- 엔진 부르기(`_analysis_steps`):
  - 표본색 레시피: `engine.analyze_image(rgb, samples={c["name"]: [tuple(p["rgb"]) for p in c["points"]] for c in samples}, mm_per_px=…, recipe=엔진 레시피, settings=given, background=[배경 범주 이름들], with_color=bool(recipe.get("with_color")))`. dict 의 넣는 순서 = 범주 순서.
  - 자동 임계값 레시피: 지금과 같은 `auto=…` 부르기. `recipe.get("with_color")` 가 참일 때만 `with_color=True` 를 더 넘깁니다. 없으면 지금과 글자까지 같은 부르기(종자 형태 불변).
  - 결과에서 `category_labels` 는 2.4.2 의 겹쳐 보기 PNG 만 만든 뒤 버립니다(압축본을 만들지 않음, 2.4.1 [고침 C-11]). `ratios`, `colors`, `category_names` 는 결과에 남깁니다.
  - 엔진 부르기 인자(표본색 dict, background, with_color)는 보관본에 두지 않고 보관본의 `settings`(samples)와 `recipe` 에서 다시 만들 수 있게 합니다(내보낼 때 범주 지도 다시 세기, 4.6). 같은 함수 `_engine_samples(settings)` 하나로 만듭니다.

### 3.5 내보내기 `POST /api/export`(바꾸는 점만) [고침 C-01, C-08, C-10, C-12]

- 요청 꼴은 그대로입니다.
- 사진 항목(`_export_work` 의 entry)에 **색 열 표지**를 붙입니다(4.1): `entry["category_columns"] = (보관본 레시피의 segmentation.kind == "samples")`, `entry["color_columns"] = bool(보관본 레시피.get("with_color"))`. 종자 형태는 둘 다 거짓이라 entry 에 키를 넣지 않습니다(값이 거짓인 키도 두지 않음).
- 레시피 섞임 판정: 넣을 사진들의 **보관본 레시피 id** 집합이 둘 이상(이름이 아니라 id. 기본 레시피 이름은 내 레시피 이름으로 못 쓰고 내 레시피 이름은 파일 이름이라 겹치지 않음).
- 섞이지 않음: `recipe_name = 그 레시피 name`, `recipe = 보관본의 순수 레시피 dict`(2.1. seed_shape 만이면 `load_recipe("seed_shape")` 와 같은 dict 라서 분석조건.json 의 `recipe.file` 이 1bf70fc 와 같음 → 6.2 ⑥ 지문이 확인).
- 섞임: `recipe_name="여러 레시피"`, `recipe=None`, 새 인자 `recipes=[{"id", "name", "count", "recipe": 순수 dict}]`(처음 나온 순서), 사진마다 `entry["recipe_name"]`·`entry["recipe_id"]`.
- 기본 정의(열 순서·QA 계측 선): 4.7.
- 작업 결과와 `last_export` 에 레시피가 섞였을 때만 `"recipes": [{"id", "name", "count"}]`(처음 나온 순서)를 더합니다. 섞이지 않으면 키가 없습니다(엄격 시험 그대로).
- '다시 분석 필요'(표본색·레시피가 바뀐 사진 포함)는 지금처럼 left_out 입니다.
- 표본색 보관본이면 4.6 의 QA 용 키(`category_samples` 등)를 entry 에 더합니다.

### 3.6 겹쳐 보기 그림 `GET /api/images/<id>/category-overlay?analysis=<aid>`

- 응답: `image/png`(2.4.2), 머리글 `X-Plantimg-Version: <판 번호>`, `X-Plantimg-Analysis: <aid>`, `Cache-Control: no-store`.
- `aid` 가 이 사진 보관본에 없거나 그 보관본에 범주가 없으면 404 `no_overlay`. 사진이 없으면 404 `not_found_image`.
- 화면은 지금 `request(..., {binary: true})` 로 받고 `createImageBitmap(new Blob([data], {type: "image/png"}))` 로 풉니다.

### 3.7 내 레시피 저장 `POST /api/recipes`

```json
{"name": "내 잎 병반", "overwrite": false, "image_id": "i1"}
```
- 사진과 관계없는 세션 요청이라 `base_version` 을 받지 않습니다(사진 상태를 바꾸지 않음).
- `my_recipes_dir` 가 None 이면 409 `recipe_save_unavailable`(2.6).
- 저장 내용: `self.recipes[지금 id]`(순수 dict, 2.1)의 깊은 사본에서 `id` 를 뺀 것 + `name`(새 이름) + `based_on`(바탕 레시피 id) + `saved_at`(ISO 8601, 시간대 포함) + `note`("plantimg 화면의 [레시피로 저장]으로 만든 레시피입니다.").
  - 표본색 레시피: `categories` = 지금 표본색(2.3)을 `{"name", "background", "points": [{"rgb", "x", "y", "image"}]}` 로(`image_id` 뺌).
  - `image_id` 를 주고 그 사진의 설정 레시피가 지금 레시피이면 `settings` = 그 사진의 `given`, 자동 임계값이면 `segmentation.default_method` = 그 사진의 `method`(수동 값은 레시피 형식에 자리가 없어 저장하지 않음). 아니면 레시피 파일 값 그대로.
- 파일: `<my_recipes_dir>/<이름>.json`, UTF-8, `ensure_ascii=False`, 들여쓰기 2칸. 임시 파일에 쓰고 `os.replace` 로 바꿉니다(반쯤 쓴 파일이 남지 않게). 쓴 뒤 `load_recipe(경로)` 로 다시 읽어 확인합니다(실패하면 파일을 지우고 500 `recipe_save_failed`).
- 오류: 이름 규칙(1.3) 400 `recipe_name_*`; 같은 이름 파일이 있고(대소문자 무시, Windows) `overwrite` 가 거짓이면 409 `recipe_exists`; 덮어쓸 레시피(`user:<이름>`)를 열린 사진의 설정·보관본·기다리는 분석이 쓰고 있으면 409 `recipe_in_use`; 쓰기 실패 500 `recipe_save_failed`(`detail` 에 운영체제 글).
- 성공하면 `self.recipes` 에 넣거나(덮어쓰면 바꿈) `current_samples["user:<이름>"]` 를 저장한 점으로 둡니다. 지금 레시피는 바꾸지 않습니다.
- 응답 200: `{"saved": {"id": "user:내 잎 병반", "name": "내 잎 병반", "file": "<절대 경로>"}, "overwritten": false, "recipes": [...]}`.

### 3.8 오류 code 와 글(세션 TEXT 에 더함) [약속]

글은 '무엇이 안 됐는지 + 어떻게 하면 되는지', 존댓말, 느낌표 없음(DESIGN 7장). `%s` 는 이름.
| code | HTTP | message | advice |
|---|---|---|---|
| `unknown_recipe` | 400 | 모르는 레시피입니다. | 화면을 새로 고쳐 주십시오. |
| `not_samples_recipe` | 400 | 이 사진의 레시피는 표본색을 쓰지 않습니다. | 표본색 레시피(종자 색 비율, 잎 변색·병반)를 골라 주십시오. |
| `bad_samples_action` | 400 | 모르는 표본색 동작입니다. | 화면을 새로 고쳐 주십시오. |
| `bad_point` | 400 | 찍은 점의 좌표를 읽지 못했습니다. | 화면을 새로 고쳐 주십시오. |
| `point_outside` | 400 | 찍은 점이 사진 밖입니다. | 사진 안을 눌러 주십시오. |
| `unknown_category` | 400 | '%s' 범주를 찾지 못했습니다. | 화면을 새로 고쳐 주십시오. |
| `unknown_sample` | 400 | 지울 표본을 찾지 못했습니다. | 화면을 새로 고쳐 주십시오. |
| `background_fixed` | 400 | '배경' 범주는 이름을 바꾸거나 지울 수 없습니다. | 다른 범주를 골라 주십시오. |
| `category_name_empty` | 400 | 범주 이름이 비어 있습니다. | 이름을 넣어 주십시오. |
| `category_name_long` | 400 | 범주 이름은 20자까지 쓸 수 있습니다. | 더 짧은 이름을 넣어 주십시오. |
| `category_name_chars` | 400 | 범주 이름에 쉼표, 큰따옴표, 줄바꿈은 쓸 수 없습니다. | 다른 글자로 바꿔 주십시오. |
| `category_name_start` | 400 | 범주 이름은 =, +, -, @ 로 시작할 수 없습니다. | 엑셀이 수식으로 읽지 않게 다른 글자로 시작해 주십시오. |
| `category_name_reserved` | 400 | '%s'은(는) 범주 이름으로 쓸 수 없습니다. | 다른 이름을 넣어 주십시오. |
| `category_name_taken` | 400 | '%s' 범주가 이미 있습니다. | 다른 이름을 넣어 주십시오. |
| `too_many_categories` | 400 | 범주는 배경을 빼고 11개까지 만들 수 있습니다. | 쓰지 않는 범주를 지운 뒤 더해 주십시오. |
| `too_many_samples` | 400 | 한 범주에 표본은 50개까지 찍을 수 있습니다. | 필요 없는 표본을 지운 뒤 찍어 주십시오. |
| `samples_missing` | 400 | 표본이 없는 범주가 있어 분석하지 않았습니다: %s. | 사진에서 그 범주의 부분을 찍어 주십시오. |
| `no_overlay` | 404 | 이 분석에는 색 범주 그림이 없습니다. | 다시 분석해 주십시오. |
| `recipe_name_empty` | 400 | 레시피 이름이 비어 있습니다. | 이름을 넣어 주십시오. |
| `recipe_name_long` | 400 | 레시피 이름은 40자까지 쓸 수 있습니다. | 더 짧은 이름을 넣어 주십시오. |
| `recipe_name_chars` | 400 | 레시피 이름에 파일 이름으로 쓸 수 없는 글자가 있습니다. | 빗금, 쌍점, 별표, 물음표, 큰따옴표, 꺾쇠, 세로줄과 줄바꿈을 빼 주십시오. |
| `recipe_name_builtin` | 400 | 기본 레시피와 같은 이름은 쓸 수 없습니다. | 다른 이름을 넣어 주십시오. |
| `recipe_exists` | 409 | 같은 이름의 내 레시피가 있습니다. | 덮어쓰려면 [덮어쓰기]를 눌러 주십시오. |
| `recipe_in_use` | 409 | 이 레시피로 분석한 사진이 열려 있어 덮어쓰지 않았습니다. | 다른 이름으로 저장해 주십시오. |
| `recipe_save_unavailable` | 409 | '내 레시피' 폴더가 정해지지 않아 저장하지 않았습니다. | 실행.bat 으로 프로그램을 다시 시작해 주십시오. |
| `recipe_save_failed` | 500 | 레시피 파일을 저장하지 못했습니다. | '내 레시피' 폴더에 쓸 수 있는지 확인해 주십시오. |

내보내기 오류(엔진 `ExportError` → 지금처럼 JobError) 하나를 더합니다 [고침 C-11]:

| code | message | advice |
|---|---|---|
| `category_mismatch` | '%s' 사진의 색 범주를 다시 셌더니 분석 때와 달라 내보내지 않았습니다. | 이 사진을 다시 분석한 뒤 내보내 주십시오. |

지금 있는 `not_loaded`·`busy`·`version_conflict`·`no_version`·`bad_threshold` 는 글을 바꾸지 않고 다시 씁니다. 표본색 요청의 `busy` 는 지금 `_check_idle` 의 글 그대로입니다. `not_loaded` 는 표본색 요청에서 409 로 씁니다. 분석 작업 오류(엔진 ValueError → `bad_settings`)도 그대로입니다.

---

## 4. 결과표·내보내기 열 [파이썬, 화면은 4.2·4.6]

### 4.1 언제 열을 넣나, 비트 불변을 지키는 방법 [약속]

- [고침 C-01] 열을 넣을지는 결과 값으로 짐작하지 않고 **사진 항목의 표지로 명시적으로 켭니다.** `export_results` 의 사진 항목(images 의 dict)에 선택 키 둘을 더합니다(docstring 에 적음):
  - `"category_columns"`: bool, 없으면 거짓. 참이면 이 사진의 `result["ratios"]` 로 색 범주 열을 채웁니다.
  - `"color_columns"`: bool, 없으면 거짓. 참이면 이 사진의 `result["colors"]` 로 평균 색 열을 채웁니다.
- **색 범주 열**은 `category_columns` 가 참이고 `result["ratios"]` 가 None 이 아닌 사진이 한 장이라도 있을 때만, **평균 색 열**은 `color_columns` 가 참이고 `result["colors"]` 가 None 이 아닌 사진이 한 장이라도 있을 때만 넣습니다. 표지가 거짓인 사진은 결과에 ratios·colors 가 있어도 보지 않습니다(그 사진의 색 칸은 빈칸).
- 까닭: 지금 `tests/unit/export_sg_scenes.py` 의 '흐린 정조|표본색|종자|mm|Feret' 경우는 `analyze_image(samples=T.PADDY_SAMPLES, …)`(144행)로 분석하고, `with_color` 기본값 None 은 '표본색이면 냄'(pipeline.analyze_image 설명 2181행)이라 ratios·colors 가 채워집니다(비판자가 실행해 확인: ratios·colors 가 None 아님, 범주 ['배경', '낟알', '어두운 부분'], category_labels uint8). 그리고 `tests/unit/test_export_sg.py` 160행은 `header == old + sg` 를 요구합니다. 1판처럼 결과 값으로 판정하면 이 기존 시험이 깨지고, 표본색으로 분석한 종자 형태 결과의 표가 열 단위로 바뀝니다.
- 세션은 보관본 레시피로 표지를 붙입니다(3.5). 종자 형태는 둘 다 거짓이라 지금 코드 길 그대로입니다. 화면 결과 열(4.3)도 같은 표지(보관본 레시피)로 정합니다.
- 새 시험(6.2 ⑥-ㄴ): 표본색으로 분석해 ratios·colors 가 있는 결과를 표지 없이 내보내면 머리행·CSV 바이트·시트 2·3·분석조건.json 이 같은 결과에서 ratios·colors 를 None 으로 바꿔 내보낸 것과 같음. 이 시험은 1판 판정 규칙(결과 값으로 판정)으로 구현하면 실패해야 합니다.
- 색 열이 둘 다 없으면 `export_results` 는 지금 코드 길을 그대로 지납니다: 새 갈래는 모두 `if cats or color:` 안에 두고, 기존 함수(`sheet1_columns`, `summary_columns`, `column_definitions`, `_condition_rows`, `_json_record`)에 더하는 인자는 기본값이 '없음'(`categories=()`, `color=False`)이라 지금 호출과 같은 값을 냅니다. 분석조건.json 의 새 키도 이 경우 만들지 않습니다(값이 None 인 키도 두지 않음).
- 레시피가 하나뿐이면 `recipe_name`·`recipe`·폴더 이름·'레시피' 줄도 지금과 같습니다. 섞였을 때만 4.5 의 줄과 키가 생깁니다.
- 지키는 시험: 6.2 ⑥(1bf70fc 에서 만든 내보내기 지문과 견줌, 표지 없는 표본색 결과 포함)과 기존 `tests/unit/test_export_sg.py`·`test_export_sg_mixed.py`(고치지 않음).
- 종자 형태 흐름은 엔진 부르기·세션 응답 키·내보내기가 모두 지금과 같아야 합니다(BRIEF P5-7).

### 4.2 열 이름·자리(시트 1 개체별 값과 CSV)

자리: 기존 열 맨 끝 `무게중심Y_{L}(Y)` 바로 뒤, SG 여섯 열 앞. 순서:
1. 범주마다(합집합 순서, 배경 범주 뺌) `<이름>_px`, `<이름>_비율_%`
2. `배경으로분류_px`(색 범주 열이 있을 때)
3. `평균색_R`, `평균색_G`, `평균색_B`, `평균색_L*`, `평균색_a*`, `평균색_b*`(평균 색 열이 있을 때)
4. (종자 엔진 결과가 있으면) SG 여섯 열 — 지금 규칙 그대로 맨 끝

합집합 순서: 내보내는 사진 순서대로, `category_columns` 표지가 참인 각 사진의 `result["category_names"]` 순서(분석 조건 `segmentation.background` 의 이름은 뺌)에서 처음 나온 이름 차례. 같은 이름은 한 열입니다(사진이 달라도 이름이 같으면 같은 범주로 봄).

예: 축척 있음, 잎 변색·병반 한 레시피 → `… 무게중심Y_mm(Y), 건전_px, 건전_비율_%, 황화_px, 황화_비율_%, 괴사_px, 괴사_비율_%, 배경으로분류_px, 평균색_R, 평균색_G, 평균색_B, 평균색_L*, 평균색_a*, 평균색_b*`. 종자 색 비율이면 그 뒤에 `길이_SG_mm … 원형도_SG`.

px 열은 축척과 상관없이 픽셀 수입니다(이름도 `_px` 그대로).

값(엔진 값 그대로, 다시 세지 않음):
| 열 | 값 | 칸이 비는 때 |
|---|---|---|
| `<이름>_px` | `ratios[label]["counts"][이름]`(int) | 그 사진의 표지가 거짓이거나, 범주 결과가 없거나, 그 이름의 범주가 없음 |
| `<이름>_비율_%` | `ratios[label]["ratios_pct"][이름]`(float) | 위와 같음 |
| `배경으로분류_px` | `ratios[label]["excluded_px"]`(int) | 그 사진의 표지가 거짓이거나 범주 결과가 없음 |
| `평균색_R`…`평균색_b*` | `colors[label]` 의 `R, G, B, L, a, b`(float) | 그 사진의 `color_columns` 표지가 거짓이거나 평균 색이 없음 |

빈칸 표기는 SG 빈칸과 같습니다(CSV 빈 글, xlsx 빈 칸, 화면 null). 유한하지 않은 값은 지금처럼 빈칸입니다(`_finite`).

COLUMN_SPECS 에 더하지 않고 `sheet1_columns(unit, definition, sg, categories=(), color=False)` 가 동적으로 만듭니다. 새 열 dict: `{"id", "name", "kind", "key": None, "imagej": None, "group": None, "summary", "source": "color", "category": 이름 또는 None, "field": "px"|"pct"|"bg_px"|"R"|"G"|"B"|"L"|"a"|"b", "unit"}`.
| 열 | id | kind | summary | unit |
|---|---|---|---|---|
| `<이름>_px` | `cat_px:<이름>` | `count` | 거짓 | `px` |
| `<이름>_비율_%` | `cat_pct:<이름>` | `percent` | 참 | `%` |
| `배경으로분류_px` | `cat_bg_px` | `count` | 거짓 | `px` |
| `평균색_R/G/B` | `color_R` 등 | `color` | 참 | None |
| `평균색_L*/a*/b*` | `color_L`, `color_a`, `color_b` | `color` | 참 | None |

`_row_values` 는 `source == "color"` 인 열을 위 표대로 채웁니다(그 사진의 `ratios`·`colors` 와 물체 번호로).

### 4.3 화면 결과 열(`result.columns`) [약속]

세션 `_columns` 가 같은 순서로 더합니다(기존 16열·SG 열 꼴은 그대로). 새 열 dict 는 BASE_COLUMN_KEYS(digits, engine_key, file_name, group, imagej, key, kind, name, ratio_of, role, unit)에 `source: "color"`, `category`, `field` 를 더합니다(SG 열이 `source`·`replaces` 를 더한 것과 같은 방식).
| key | name(화면) | unit | digits | kind | group | role | file_name |
|---|---|---|---|---|---|---|---|
| `cat_px:<이름>` | `<이름> 픽셀` | `px` | 0 | `count` | null | null | `<이름>_px` |
| `cat_pct:<이름>` | `<이름> 비율` | `%` | 2 | `percent` | null | null | `<이름>_비율_%` |
| `cat_bg_px` | `배경으로 분류` | `px` | 0 | `count` | null | null | `배경으로분류_px` |
| `color_R`/`color_G`/`color_B` | `평균 R`/`평균 G`/`평균 B` | `""` | 1 | `color` | null | null | `평균색_R` 등 |
| `color_L`/`color_a`/`color_b` | `평균 L*`/`평균 a*`/`평균 b*` | `""` | 2 | `color` | null | null | `평균색_L*` 등 |
`engine_key`·`imagej`·`ratio_of` 는 null. `rows[].values` 에 같은 key 로 값이 들어가고(4.2 의 값), `summary.means` 에도 저절로 들어갑니다(지금 `_summary` 가 열 key 마다 셈).

### 4.4 열 정의 글(시트 3 '열 정의: <열 이름>' 줄과 분석조건.json `columns[].formula`)

| 열 | formula |
|---|---|
| `<이름>_px` | 물체 안에서 '<이름>' 범주로 분류된 픽셀 수입니다. 픽셀마다 CIELAB(D65)에서 가장 가까운 표본색(CIE76 ΔE*ab)의 범주로 나눴습니다(docs/SPEC.md 5.1·6장). 축척과 상관없이 픽셀 수입니다. |
| `<이름>_비율_%` | <이름>_px ÷ 물체 면적(px) × 100. 물체 면적은 면적 열을 센 것과 같은 픽셀(구멍 메우기를 켠 사진은 메운 구멍 포함, 끈 사진은 뺌)입니다. 사진에서 잰 2차원 면적비이고 무게비가 아닙니다. |
| `배경으로분류_px` | 물체 안에서 배경 범주로 분류된 픽셀 수입니다. 이 픽셀도 비율의 분모(물체 면적)에 들어가므로 범주 비율의 합이 100보다 작을 수 있습니다. |
| `평균색_R`/`_G`/`_B` | 물체 픽셀의 sRGB R(또는 G, B) 값(0~255)의 산술 평균입니다. 물체 픽셀은 면적 열을 센 것과 같은 픽셀입니다(구멍 메우기를 켠 사진은 메운 구멍 픽셀도 들어감). 보정하지 않은 값입니다. |
| `평균색_L*`/`_a*`/`_b*` | 물체 픽셀(위와 같은 픽셀)마다 CIE L*a*b*(D65, sRGB 가정, plantimg/color.py rgb_to_lab)로 바꾼 뒤의 평균입니다. 평균 RGB 를 바꾼 값이 아닙니다. 보정하지 않은 값입니다. |

[고침 C-16] 화소 집합의 근거: 엔진 `ratio.mean_color(rgb, labels)`·`category_ratios(cat, names, labels)` 는 최종 라벨(`analyze_image` 의 `labels`, 구멍 메우기 뒤)의 물체 번호 픽셀을 씁니다. 면적 열도 같은 라벨에서 잽니다. 그래서 '물체 픽셀' = SPEC 4장의 면적을 센 픽셀이고, 메운 구멍 포함 여부는 사진마다 '구멍 메우기' 조건 줄(지금 있음)로 남습니다. 이 뜻을 공통 줄 '평균 색 화소'(4.5)에도 적습니다.

### 4.5 요약(시트 2)·분석 조건(시트 3)·분석조건.json

영상별 요약: 지금 규칙(시트 1 순서, `summary` 가 참인 열마다 `평균_<열 이름>`, `표준편차_<열 이름>`)에 따라 `<이름>_비율_%` 와 평균색 여섯 열이 무게중심 다음 자리(SG 요약 앞)에 들어갑니다. 계산은 `_mean_sd`(빈칸은 건너뜀, n−1) 그대로입니다. px 열과 `배경으로분류_px` 는 요약하지 않습니다.

**'섞임'의 정의** [고침 C-10] (내보내는 사진들에 대해, 표가 그 열을 가질 때만 따짐):
- 레시피 섞임: 보관본 레시피 id 가 둘 이상(3.5).
- 색 범주 열 섞임: 색 범주 열이 있는 표에서, 사진마다의 범주 꼴 `cat_sig` 가 모두 같지는 않음. `cat_sig` = 표지 `category_columns` 가 참이고 ratios 가 있으면 배경 범주를 뺀 범주 이름 튜플(범주 순서), 아니면 None. 그래서 레시피가 같아도 범주 이름을 바꾸거나 더하면 섞임이고, 범주 수가 같아도 이름이 다르면 섞임입니다.
- 평균색 열 섞임: 평균색 열이 있는 표에서, 사진마다의 `color_sig`(표지 `color_columns` 가 참이고 colors 가 있음) 가 모두 같지는 않음(예: 종자 형태 + 잎 변색·병반).
- '빈칸인 사진': 색 범주 열에서는 `cat_sig` 가 표의 범주 합집합(4.2)과 다른 사진, 평균색 열에서는 `color_sig` 가 거짓인 사진.

**시트 3 공통 줄의 차례**(고정 목록. 지금 줄은 지금 자리 그대로이고 ★ 줄은 해당할 때만 그 자리에 끼웁니다):
| # | 항목 | 값 | 언제 |
|---|---|---|---|
| 1~4 | 프로그램, 파이썬, 운영체제, 라이브러리 | 지금 그대로 | 늘 |
| 5 | 레시피 | 레시피 이름, 섞이면 `여러 레시피` | 늘 |
| 6 ★ | 레시피별 사진 수 | "종자 형태 2장, 잎 변색·병반 1장"(처음 나온 순서) | 레시피 섞임 |
| 7 | 기본 정의(열 순서) | 4.7 | 늘 |
| 8 | 열 순서 | 지금 글(`COLUMN_ORDER_NOTE` 또는 `_NO_SG`). 색 열이 있으면 뒤에 한 문장: "무게중심 다음에 색 범주 열(범주마다 _px 와 _비율_%, 그리고 배경으로분류_px)과 평균색 여섯 열을 두었습니다. 기존 열의 자리·이름·값을 바꾸지 않으려고 docs/SPEC.md 11장의 '충실도, 색 범주 비율' 차례와 다르게 두었습니다." | 늘 |
| 9 | SG 열 | 지금 그대로 | 늘 |
| 10~11 | SG 열 빈칸 설명, SG 열 빈칸인 사진 | 지금 그대로 | 지금 규칙(no_sg) |
| 12 | QA 계측 선 | 지금 그대로 | 지금 규칙 |
| 13 ★ | 색 범주 열 | "넣음: <이름1>, <이름2>, …(배경 범주는 열로 두지 않음)" | 색 범주 열 |
| 14 ★ | 색 범주 비율의 분모 | "물체 면적(면적 열을 센 픽셀. 구멍 메우기를 켠 사진은 메운 구멍 포함)입니다. 사진에서 잰 2차원 면적비이고 무게비가 아닙니다." | 색 범주 열 |
| 15 ★ | 색 범주 열 빈칸 | "이 범주로 분석하지 않은 사진(다른 레시피, 다른 범주 이름, 색 범주 열을 내지 않는 레시피)의 행은 그 범주 칸이 빈칸이고, 영상별 요약에서도 빈칸입니다." | 색 범주 열 섞임 |
| 16 ★ | 색 범주 열 빈칸인 사진 | 사진 이름을 ', ' 로 이음(SG 의 길이 제한 규칙 `SG_MIXED_IMAGES_LONG` 과 같은 꼴의 새 글 '%d장(이름이 길어 줄였습니다. 사진마다 '색 범주 열 값' 줄을 보십시오.)') | 색 범주 열 섞임 |
| 17 ★ | 평균 색 | "평균 색은 같은 장비·같은 설정으로 찍은 사진끼리만 비교합니다. 색 보정을 하지 않은 잰 값입니다." | 평균색 열 |
| 18 ★ | 평균 색 화소 | "물체의 면적을 센 픽셀과 같은 픽셀의 평균입니다. 구멍 메우기를 켠 사진은 메운 구멍 픽셀도 들어가고, 끈 사진은 들어가지 않습니다(사진마다 '구멍 메우기' 줄)." [고침 C-16] | 평균색 열 |
| 19 ★ | 평균색 열 빈칸 | "평균 색을 내지 않는 레시피로 분석한 사진의 행은 평균색 칸이 빈칸이고, 영상별 요약에서도 빈칸입니다." | 평균색 열 섞임 |
| 20 ★ | 평균색 열 빈칸인 사진 | 16 과 같은 꼴 | 평균색 열 섞임 |
| 21~ | 내보낸 시각, 사진 수, 개체별 값 행 수, 뺀 물체, 요약 계산, (SG 요약), 엑셀 자릿수, 열 정의 줄들 | 지금 그대로. 색 열의 '열 정의' 줄은 시트 1 열 순서대로(무게중심 열 정의 다음, SG 열 정의 앞) | 늘 |

**사진마다 줄의 차례**(그 사진 블록. 지금 줄은 그대로, ★ 만 끼움):
1. 폴더 … 배경색 R, G, B(지금 그대로)
2. 엔진 레시피(지금)
3. ★ 레시피 — 그 사진의 레시피 이름(레시피 섞임)
4. SG 열 값(지금, no_sg)
5. ★ 색 범주 열 값 — "있음" / "없음(이 사진의 행과 영상별 요약의 색 범주 칸은 빈칸)"(색 범주 열 섞임. '있음' = 그 사진의 `cat_sig` 가 합집합과 같음)
6. ★ 평균색 열 값 — "있음" / "없음(…평균색 칸은 빈칸)"(평균색 열 섞임)
7. ★ 표본색 분류 거리 — 엔진 조건 `segmentation.color_distance` 글 그대로(그 사진이 표본색 레시피)
8. ★ 표본색 지름 — "찍은 점 둘레 지름 9 px 원 안의 채널별 중앙값입니다(docs/SPEC.md 5.1)."(표본색 레시피)
9. ★ 표본색: <범주 이름> — 범주 순서(배경 포함)로 한 줄씩. 점마다 "R, G, B = 58, 132, 53 ('잎두장_번짐.png' x 385, y 137)" 를 '; ' 로 이음(표본색 레시피)
10. 까락·지경 제거 … QA 그림(지금 그대로)

분석조건.json(형식 이름 그대로 `plantimg.export/1`. 아래 키는 해당할 때만 만듦):
- `output.category_columns`: `["건전", "황화", "괴사"]`(색 범주 열이 있을 때), `output.color_columns`: `true`(평균 색 열이 있을 때).
- `color`: `{"ratio_denominator": "물체 면적(면적 열을 센 픽셀)", "ratio_kind": "2차원 면적비(무게비 아님)", "mean_color": "픽셀별 L*a*b*(D65) 평균, RGB 산술 평균", "mean_color_pixels": "면적 열을 센 픽셀과 같음(구멍 메우기를 켜면 메운 구멍 포함)", "sample_diameter_px": 9, "sample_statistic": "채널별 중앙값", "comparison_note": "평균 색은 같은 장비·같은 설정으로 찍은 사진끼리만 비교합니다.", "corrected": false}`(색 열이 있을 때).
- `category_mixed`: `{"note": 15 번 글, "images": [이름...]}`(색 범주 열 섞임). `color_mixed`: `{"note": 19 번 글, "images": [이름...]}`(평균색 열 섞임) [고침 C-10].
- `images[].color_output`: `{"category_columns": bool, "color_columns": bool}`(색 열이 있는 표에서만, 그 사진의 표지).
- `images[].samples`: 그 사진의 표본색(2.2 꼴, `image_id` 뺌)(표본색 레시피 사진).
- 레시피가 섞였을 때: `recipe` = `{"name": "여러 레시피", "definition": 정의, "file": null}`, 새 키 `recipes` = `[{"id", "name", "count", "file": 순수 레시피 dict}]`, `images[].recipe` = `{"id", "name"}`.
- `columns`·`summary_columns`·`column_order` 는 4.2~4.5 의 열과 글을 따릅니다(색 열이 없으면 지금과 같음).
- `images[].conditions` 에는 지금처럼 엔진 조건 전체(표본색 레시피는 `segmentation.samples`·`category_names`·`background` 포함)가 들어갑니다.

시험(6.2 ⑤-ㄴ, V-NUM-02 꼴): (가) 종자 형태 + 잎 변색·병반, (나) 잎 변색·병반 두 장 중 한 장의 범주 이름 하나를 바꿈, (다) 잎 면적·형태(평균색만) + 잎 변색·병반 — 세 경우마다 시트 3 공통 줄의 항목 목록이 위 고정 목록에서 '해당하는 ★ 만 남긴 것'과 순서까지 같음, 사진마다 줄의 항목 목록도 같음, 빈칸인 사진 이름, json 의 `category_mixed`·`color_mixed`·`images[].color_output`, 영상별 요약의 빈칸.

### 4.6 QA 그림 [고침 C-11]

`export._qa_image` 가 사진 항목에 `category_samples` 가 있으면(표본색 레시피 사진) 다음 차례로 합니다. 없으면 지금과 같은 인자로 부릅니다(그림 픽셀까지 같음).
1. 라벨을 지금처럼 풂(`labels_loader`). 사용자 제외로 지우기 **전**입니다.
2. 원본(`_read_rgb`, 이미 SHA-256 확인됨)으로 `cat, names = classify_by_samples(rgb, entry["category_samples"])`. `category_samples` 는 `{이름: [(r, g, b), …]}`(범주 순서, 세션 `_engine_samples` 와 같은 함수로 만듦).
3. 확인: `names` 가 `entry["category_names"]` 와 같고, `category_ratios(cat, names, labels, exclude=entry["category_background"])` 의 물체마다 `counts`·`excluded_px` 가 `result["ratios"]` 와 같아야 함. 다르면 `ExportError("category_mismatch")`(3.8)(값을 고쳐 쓰지 않음).
4. `draw_qa(..., category_labels=cat, category_names=names, category_colors=entry["category_colors"], category_background=tuple(entry["category_background"]))`(qa.py 해석-2 불투명 분류 지도·해석-4 이름 범례 그대로). `category_colors` 는 `{이름: tuple(첫 표본 rgb)}`(목록 변수에서 만듦, 리터럴 아님).
5. `cat` 을 버립니다(사진마다 세고 버림, 라벨과 같은 방식).

세션 `_export_work`: 지금처럼 `result["category_labels"] = None` 으로 두고, 표본색 보관본이면 `entry["category_samples"]`, `entry["category_names"]`, `entry["category_colors"]`, `entry["category_background"]`, `entry["samples"]`(기록용, 2.2 꼴에서 `image_id` 뺌)를 더합니다. 레시피가 섞였으면 `entry["recipe_name"]`, `entry["recipe_id"]` 도 더합니다.

메모리 [돌려 봄 + 어림]:
- 분석(엔진) 쪽 [돌려 봄, `design/exp_mem_samples.py`, 14000×9900 C02 열화 장면 타일, 프로세스 최대 RSS(원본 397 MB·import 포함)]: 자동 임계값 '잎' 1324 MB(10.02 B/px, 6.9 s), 표본색 '잎' 1456 MB(11.02 B/px, 15.8 s), 자동 임계값 '종자' 1324 MB(9.9 s), 표본색 '종자' 1456 MB(19.6 s, 물체 330). 지금 `MEMORY_BYTES_PER_PIXEL = 13`(분석 전 메모리 주의 문턱) 안에 듭니다. 그래서 상수는 바꾸지 않습니다. 세션 경로(엔진 뒤 겹쳐 보기 만들기·라벨 압축 포함)는 구현 전이라 재지 못했고, 구현 뒤 같은 장면으로 재어 13 을 넘으면 상수를 올립니다.
- 내보내기 쪽: 다시 세기만 따로 잰 최대 RSS 656 MB(원본 포함, 분류 임시 ≈ 1.19 B/px) [돌려 봄]. 다시 세기 + 확인을 한 프로세스에서 분석까지 함께 돌린 최대 RSS 1546 MB(`design/exp_recount.py`) [돌려 봄]. 내보내기 한 장의 최대는 원본 416 MB + 라벨 int32 554 MB + 범주 지도 uint8 139 MB + 분류 임시 ≈ 1.3 GB 로 어림합니다 [어림]. 구현 뒤 9900×14000 한 장을 내보내며 재어 보고합니다(못 재면 못 쟀다고 적음).

### 4.7 기본 정의(열 순서·QA 계측 선)의 출처 [고침 C-12]

- 정의 문구와 대체 정의는 세션 지금 레시피가 아니라 **사진 보관본의 레시피 사본**에서 가져옵니다.
- 결과 보기 `result()`: 그 사진 보관본 레시피의 `definition`.
- 내보내기 `_export_definition(definition, items)`: 화면이 'SG' 를 보내고 모든 사진에 SG 값이 있으면 'SG'(지금 규칙). 그 밖에는 넣는 사진들의 보관본 레시피 `definition` 이 모두 같으면 그 값, 다르면 첫 사진의 것을 쓰고 공통 줄 '기본 정의(열 순서)' 값 뒤에 "(레시피마다 기본 정의가 달라 첫 사진의 레시피를 따랐습니다)" 를 덧붙입니다. 지금 기본 레시피 넷은 모두 'Feret' 이라 이 덧붙임은 내 레시피를 고쳐 쓰기 전에는 생기지 않습니다. `_export_work` 의 `definition is None` 기본값도 같은 규칙입니다.
- 종자 형태만 내보내면 지금 값('Feret' 또는 'SG')과 같습니다(6.2 ⑥ 지문).

## 5. 화면 [화면, 서버 약속은 3장]

지키는 것: 색은 tokens.css 토큰만(사진 위 범주색과 표본색 칩은 표본색 그대로. DESIGN 2.4 '색 범주', 8장 2번 예외), 강조색 틸블루 하나, 주 버튼은 지금 둘(분석·내보내기)에서 늘리지 않음(새 단추는 모두 보조 `.btn` 이나 글자 단추), 글자 11 px 이상, CDN 없음, 존댓말·느낌표 없음. viewer 약속(VIEWER_METHODS, VIEWER_OPTIONS)을 늘리지 않습니다(5.4).

**잰 색(표본색)을 화면에 쓰는 방법** [고침 C-02, 약속]:
- 표본색은 토큰이 아니라 '잰 자료'입니다. 토큰 규칙의 예외는 DESIGN 2.4('색 범주: 스포이트로 찍은 표본색 그대로 + 범주 이름')와 8장 2번('사진과 사진 위 색 범주 표시 제외')이 근거이고, 이 예외는 **숫자 자료에서 만든 색**에만 씁니다.
- 소스(`plantimg/`, `tools/` 의 .js·.css·.html·.py)에 `rgb(`·`rgba(` 글자와 `#` + 16진 6자리 글자를 쓰지 않습니다(`tests/unit/test_design_rules.py` 1·1-1 번이 잡음, 예외 표지 없음). 화면의 색 글은 app.js 의 함수 하나 `colorFromRgb(r, g, b)`(0~255 정수 셋을 확인하고 `'#' + 두 자리 16진 셋` 을 돌려줌. 소스에는 `'#'` 와 `toString(16)`·`padStart(2, '0')` 만 있음)로만 만듭니다.
- 칩: HTML 에 `style="…"` 를 쓰지 않고, JS 가 `chip.style.backgroundColor = colorFromRgb(...)` 로 넣고 `chip.dataset.measuredColor = ''`(속성 `data-measured-color`)를 붙입니다.
- viewer.js 의 표본 점: app.js 가 `samplePoints[].color` 에 `colorFromRgb` 값을 넣어 넘기고, viewer.js 는 그 글이 `^#[0-9a-f]{6}$`(이 정규식 글은 `#` 다음이 `[` 라 규칙 1 에 걸리지 않음)인지만 확인해 `fillStyle` 에 씁니다.
- 파이썬 쪽 겹쳐 보기 배열은 2.4.2 의 `np.zeros` 꼴(숫자 튜플 리터럴 없음).
- 시험 도구(tools/phase5_color_e2e.js)의 화소 비교는 숫자 배열(`[r, g, b]`)로 하고, `getComputedStyle` 의 글은 숫자만 뽑아(phase4_lib 의 `numbers` 꼴) 견줍니다. 소스에 `rgb(` 글자를 쓰지 않습니다.
- 화면 감사 도구와의 관계 [설계자가 고치며 새로 찾음, 10.2 N-01]: `tools/phase4_lib.js` 의 `auditInPage`(designAudit)는 `#photo-view` 안이 아닌 모든 보이는 요소의 색이 토큰인지 보고, `pixelAudit` 는 사진 칸 밖 캡처 픽셀의 색상각을 봅니다. 그래서 범례(`#photo-stage` 안, `#photo-view` 밖)와 표본색 칸의 칩은 그대로 두면 감사에 걸립니다. 고침: `auditInPage` 는 `data-measured-color` 속성이 있는 요소의 **배경색 하나만** 토큰 검사에서 뺍니다(테두리·글자색은 그대로 검사, 그 요소에는 글을 두지 않음). `pixelAudit(helper, png, exclude, hues)` 의 `exclude` 는 지금처럼 네모 하나 또는 null 을 받고, 네모 목록도 받게 넓힙니다(지금 부르는 곳 `tools/phase4_screens.js` 637행은 그대로 동작). 새 도움 함수 `measuredRects(page)` 가 `[data-measured-color]` 요소의 캡처 픽셀 네모 목록을 돌려줍니다. 지금 화면 시험(종자 형태)에는 이 속성이 있는 요소가 없으므로 결과가 바뀌지 않습니다.
- 새 CSS 클래스와 다시 쓰는 클래스 [고침 C-14]는 5.9 에 모았습니다.

### 5.1 배치와 요소 id

사이드바 `.sidebar-recipe`(지금 '레시피' small-head 와 `span#sidebar-recipe` 가 있는 칸):
```html
<div class="sidebar-recipe">
  <label class="small-head" for="recipe-select">레시피</label>
  <select class="text-input recipe-select" id="recipe-select"></select>   <!-- optgroup '기본', '내 레시피'. 지금 .text-input 꼴(DESIGN 6장 '입력·선택 상자') -->
  <span class="sidebar-recipe-name visually-hidden" id="sidebar-recipe"></span>   <!-- 남겨 둠(renderRecipe 가 씀) -->
  <button type="button" class="btn btn-quiet" id="recipe-save-button">레시피로 저장</button>   <!-- state.my_recipes_dir 가 null 이면 숨김(2.6) -->
  <div class="recipe-save-box" id="recipe-save-box" hidden>
    <input class="text-input" id="recipe-save-name" type="text" autocomplete="off" maxlength="40"
           placeholder="레시피 이름(40자까지)" aria-label="저장할 레시피 이름">
    <button type="button" class="btn" id="recipe-save-apply">저장</button>
    <button type="button" class="btn btn-quiet" id="recipe-save-cancel">그만두기</button>
    <div class="inline-row" id="recipe-overwrite-box" hidden>
      <span class="note" id="recipe-overwrite-text">같은 이름의 내 레시피가 있습니다. 덮어쓸까요?</span>
      <button type="button" class="btn" id="recipe-overwrite-button">덮어쓰기</button>
      <button type="button" class="btn btn-quiet" id="recipe-overwrite-cancel">그만두기</button>
    </div>
    <p class="error-text" id="recipe-save-error" role="alert" hidden></p>
  </div>
  <p class="note" id="recipe-skipped-note" hidden></p>
</div>
```
- `#recipe-select`: `state.recipes` 로 채웁니다. `<optgroup label="기본">` 에 기본 넷, `<optgroup label="내 레시피">`(있을 때만)에 내 레시피. 값은 레시피 id, 글은 이름. 고른 값 = `state.recipeId`.
- 상단 `#recipe-name` 은 지금처럼 지금 레시피 이름입니다.
- `#sidebar-recipe` 는 지우지 않고 `visually-hidden` 으로 눈에서만 숨깁니다(고른 이름은 고르기 상자에 보임). 이 id 를 가리키는 곳 [확인: 1bf70fc 에서 grep]: `plantimg/app/static/app.js` 935행(`renderRecipe`), `index.html` 66행, `app.css` 563행(`.sidebar-recipe-name`). 시험·도구(tests/, tools/)에는 없습니다. 가까운 시험: `test_app_static_ui.py` 667행·`test_app_verify_fixes.py` 558행·`test_app_finish_fixes.py` 777행은 도구 막대의 `.recipe-name` 을 760 px 아래에서 숨기는 규칙을 보는데 '레시피 이름은 사이드바에도 있습니다'가 그 까닭입니다. 고른 이름이 고르기 상자에 보이므로 그 뜻은 지켜지고, 그 규칙(`.toolbar .recipe-name`)은 고치지 않습니다. `.sidebar-recipe` 는 지금 `display: flex; align-items: baseline; gap: 8px` 한 줄인데, 고르기 상자와 저장 칸이 들어가므로 `flex-wrap: wrap` 을 더하고 고르기 상자는 `flex: 1 1 100%`(5.9).

보기 도구 막대 `#view-tools`(지금 [윤곽][번호][뺀 물체 보기] 뒤):
```html
<button type="button" class="btn btn-quiet btn-toggle" id="show-categories-button" aria-pressed="false" hidden>색 범주</button>
<label class="category-alpha" id="category-alpha-box" hidden>
  <span class="field-label">진하기</span>
  <input type="range" id="category-alpha-input" min="0" max="100" step="5" value="60" aria-label="색 범주 진하기">
  <span class="zoom-readout" id="category-alpha-readout">60 %</span>
</label>
```
- 두 요소는 결과에 `categories` 가 있을 때만 보입니다(종자 형태 등에서는 숨음). `btn-toggle` 은 지금 단추들처럼 CSS 규칙 없이 `.btn[aria-pressed="true"]`(지금 273행) 꼴을 씁니다. 켜고 끄기·진하기는 화면 상태이고 서버에 보내지 않습니다. 사진을 바꿔도 값을 유지합니다(처음 켜짐 거짓, 진하기 60).

사진 칸 `#photo-stage` 안(사진 왼쪽 아래 겹침 상자):
```html
<div class="category-legend" id="category-legend" aria-label="색 범주 범례" hidden></div>
```
- 색 범주 보기가 켜졌을 때만 보입니다. 범주마다 `<span class="legend-item"><span class="legend-chip" data-measured-color></span>건전</span>`(배경 범주는 넣지 않음. 칩 색은 JS 가 `colorFromRgb` 로 넣음, 위 '잰 색' 규칙). 칩은 12×12 px, 1 px `--separator` 테두리(흰 바탕 위의 밝은 표본색이 보이게). 상자 바탕은 토큰 `--bg`, 테두리 1 px `--separator`, 모서리 8 px, 글자 12 px `--text`.
- 범례 맨 아래 `<p class="note legend-note">` 한 줄 [고침 C-16]: "분석한 물체 안만 칠합니다(내가 뺀 물체 포함, 프로그램이 뺀 가장자리·작은 물체 제외). QA 그림에는 사진 전체의 분류를 칠합니다."

인스펙터: 축척 구역 `#scale-section` 과 설정 구역 `#settings-section` 사이에 새 구역:
```html
<section class="insp-section" id="samples-section" aria-labelledby="samples-head" hidden>
  <h2 class="section-head" id="samples-head">표본색</h2>
  <div class="inline-row" id="samples-recipe-box" hidden>             <!-- 사진 레시피가 지금 레시피와 다를 때 -->
    <p class="note" id="samples-recipe-note"></p>
    <button type="button" class="btn" id="recipe-reanalyze-button">지금 레시피로 다시 분석</button>
  </div>
  <p class="note" id="samples-guide" role="status"></p>
  <button type="button" class="btn" id="sample-pick-button" aria-pressed="false">표본 찍기</button>
  <div class="category-list" id="sample-category-list" role="radiogroup" aria-labelledby="samples-head"></div>
  <p class="note" id="samples-missing" hidden></p>
  <div class="inline-row" id="samples-current-box" hidden>             <!-- 지금 표본색과 다를 때 -->
    <p class="note" id="samples-current-note">이 사진의 표본색은 지금 표본색과 다릅니다.</p>
    <button type="button" class="btn" id="samples-use-current-button">지금 표본색 쓰기</button>
  </div>
  <button type="button" class="btn btn-quiet" id="category-add-button">범주 더하기</button>
  <div class="inline-row" id="category-add-box" hidden>
    <input class="text-input" id="category-name-input" type="text" autocomplete="off" maxlength="20"
           placeholder="범주 이름(20자까지)" aria-label="새 범주 이름">
    <button type="button" class="btn" id="category-add-apply">더하기</button>
    <button type="button" class="btn btn-quiet" id="category-add-cancel">그만두기</button>
  </div>
  <p class="error-text" id="samples-error" role="alert" hidden></p>
  <p class="note" id="mean-color-note">평균 색은 같은 장비·같은 설정으로 찍은 사진끼리만 비교합니다.</p>
</section>
```
- 보이는 때: 지금 보는 사진이 있고, 그 사진 설정의 레시피(`info.settings.recipe_kind`)가 `samples` 이거나 지금 레시피가 표본색 레시피일 때. 둘 다 아니면 숨깁니다(`mean-color-note` 는 평균 색이 있는 결과의 '고른 물체' 칸에도 한 번 보임, 5.6).
- 설정 구역 `#settings-section`: 사진 레시피가 표본색 레시피이면 `#method-head`, `#method-control`, `#manual-row`, `#manual-help`, `#manual-pending`, 지금 임계값 줄(`#threshold-value` 의 부모 `p.pair`)을 숨깁니다. 토글·최소 면적·까락 칸은 그대로 보입니다.

범주 줄(`#sample-category-list` 의 자식, 범주마다 하나):
```html
<div class="category-row" data-category="건전">
  <button type="button" class="category-pick" role="radio" aria-checked="true" tabindex="0">
    <span class="legend-chip" data-measured-color></span>     <!-- 색은 JS(colorFromRgb). 표본이 없으면 class "legend-chip is-empty"(점선 테두리, 칠 없음, data-measured-color 없음) -->
    <span class="category-name">건전</span>
    <span class="category-count">표본 2개</span>                                  <!-- 없으면 '표본 없음' -->
  </button>
  <button type="button" class="btn btn-quiet" data-act="rename">이름 바꾸기</button>   <!-- 배경 줄에는 없음 -->
  <button type="button" class="btn btn-quiet" data-act="remove">지우기</button>         <!-- 배경 줄에는 없음 -->
  <ul class="sample-points">                                                    <!-- 고른 범주만 펼침 -->
    <li><span class="legend-chip" data-measured-color></span>
        <span class="point-text">R 58 · G 132 · B 53</span>
        <button type="button" class="btn-icon-text" data-act="remove-point" data-index="0"
                aria-label="건전 표본 1 지우기" title="'잎두장_번짐.png' x 385, y 137">지우기</button></li>
  </ul>
</div>
```
- 고른 범주(radio)는 `--accent-tint` 바탕 줄 + 글자 `--text`(DESIGN 6장 '선택 행'). 이름 바꾸기는 그 줄 안에서 이름 자리가 입력칸(`maxlength=20`)으로 바뀌고 Enter 로 보내고 Esc 로 그만둡니다.

### 5.2 찍기 모드(스포이트)

상태(화면): `state.samplePick = {active: false, category: null}`. 새 순서 장치가 아니라 지금 `state.ruler` 와 같은 화면 상태입니다.
1. [표본 찍기](`#sample-pick-button`)를 누르면 켜집니다(`aria-pressed="true"`, 글 '찍기 끝내기'). 분석 중(`analysisRunning()` 또는 그 사진 `busy`)에는 단추를 잠급니다(사용수칙 (2)). 켜면 자 찍기(`state.ruler.active`)를 끄고, `viewerCall('setMode', 'points')`. 끄면 `viewerCall('setMode', 'pan')`. Esc 로도 끕니다(지금 Esc 처리 자리에서 자 찍기보다 먼저 봄). 자 찍기를 켜면 찍기 모드를 끕니다(둘은 함께 켜지지 않음).
2. 켤 때 고른 범주가 없으면 표본이 없는 첫 범주(범주 순서. 처음이면 '배경'), 그런 범주가 없으면 첫 비배경 범주를 고릅니다. 범주 줄을 누르면 그 범주로 바뀝니다(찍기 모드가 꺼져 있으면 고르기만).
3. `onViewerPoint(x, y)`: `state.samplePick.active` 이면 표본 요청으로 보내고 끝(자 갈래로 가지 않음), 아니면 지금 자 갈래. 표본 요청 `POST /samples {action: "add_point", category, x, y, base_version: state.version}` 은 `putScale` 과 같은 꼴(`busyBegin('samples')`, 응답이 오기 전 클릭은 버리고 `announce('앞 표본을 보내는 중입니다.')`).
4. 응답을 받으면 `state.version`·`state.history` 를 올리고, 응답의 `settings` 로 표본색 칸을 다시 그립니다. 방금 찍은 범주가 응답 전 표본 0개였으면 **표본이 없는 다음 범주**(범주 순서에서 그 범주 다음부터 한 바퀴)로 고른 범주를 옮깁니다(BRIEF '배경 → 건전 → 황화 → 괴사'). 빈 범주가 없으면 그대로 둡니다. 표본색 요청은 분석 작업을 만들지 않습니다(3.3, [고침 C-07]). 분석한 사진이면 상태가 '다시 분석 필요'가 되고 표는 흐리게(지금 `renderWaiting` 꼴) 보이며 주 버튼은 [분석]입니다.
4-1. **다시 분석은 한 번만**: [찍기 끝내기](단추 또는 Esc)를 누를 때, 그 사진이 분석한 사진이고 상태가 'stale' 이며 `settings.samples_missing` 이 비어 있으면 `startAnalysis(id)` 를 한 번 부릅니다(지금 분석 요청. overlay 가 없으므로 몸통은 `base_version` 뿐). 표본이 모자라면 분석하지 않고 `#samples-missing` 을 보입니다. 찍기 모드가 아닐 때의 범주 더하기·이름 바꾸기·지우기·표본 지우기·지금 표본색 쓰기도 분석을 부르지 않고, 사용자가 [분석]을 누릅니다.
5. 오류: `version_conflict` 는 지금 공통 처리(바뀐 상태 받아 다시 그림). 나머지는 `#samples-error` 에 `message + ' ' + advice`. 찍기 모드는 그대로 둡니다.
6. 다른 사진으로 옮기면 찍기 모드를 끕니다(이때는 분석을 부르지 않음. 그 사진은 'stale' 로 남아 내보내기에서 left_out 이 됨).

범주 더하기·이름 바꾸기·지우기·표본 지우기·지금 표본색 쓰기도 같은 요청 함수(`postSamples(body)`)를 씁니다. 지우기는 기록에 남고 Ctrl+Z 로 되돌릴 수 있으므로 확인 대화상자를 두지 않습니다.

키보드:
- `#sample-category-list` 는 radiogroup: 위·아래 화살표로 범주를 옮기고(고르기), Enter·Space 는 고르기. Tab 은 줄 안의 [이름 바꾸기]·[지우기]·표본 [지우기]로 갑니다.
- 찍기 모드에서 사진 칸 키보드(+, −, 0, 화살표)는 지금 그대로입니다. 키보드만으로 표본을 찍는 길은 이번에 두지 않습니다(9장 질문 5).
- Esc: 열린 입력칸(범주 이름·레시피 이름)이 있으면 그것을 닫고, 아니면 찍기 모드를 끕니다.
- 지금 단축키(Delete, Ctrl+Z, Ctrl+Y, Ctrl+S)는 그대로입니다. 되돌리기 뒤에는 지금처럼 사진 정보·결과를 다시 받고 `info.settings.samples` 로 표본색 칸을 그립니다.

### 5.3 레시피 고르기 흐름 [고침 C-06]

**`state.recipe` 쓰는 곳 전부와 바꿀 것**(1bf70fc 의 app.js 줄 번호, `grep -n "state\.recipe"` 로 확인):
| 줄 | 지금 | 고친 뒤 |
|---|---|---|
| 896 `applyState` | `state.recipe = st.recipe` | 그대로(세션 지금 레시피) + `state.recipeId = st.recipe_id`, `state.recipes = st.recipes`, `state.myRecipesDir = st.my_recipes_dir` |
| 899~900 `applyState` | 처음 `state.definition` = `state.recipe.definition` | 그대로(세션 기본값으로 처음 한 번). 사진을 보면 아래 1890 이 사진 레시피로 그림 |
| 933 `renderRecipe` | 상단·사이드바 이름 = `state.recipe.name` | 그대로(세션 지금 레시피) + `#recipe-select` 값 맞추기 |
| 1890 `renderDefinitionControl` | `result.definitions` 없으면 `state.recipe.definitions` | `result.definitions` 없으면 `photoRecipe().definitions` |
| 2891 `shownSettings` | [기본값 쓰기] 바탕 = `state.recipe` 의 default_method·defaults·settings | `photoRecipe()` 의 것. 표본색 레시피면 method 는 `'samples'`, value null |
| 2912 `thinLimits` | `state.recipe.thin_limits` | `photoRecipe().thin_limits` |
| 2918 `thinShown` | `state.recipe.sg`·`setting_keys` | `photoRecipe()` 의 것 |
| 3130 `changeSetting` 의 reset | `method: state.recipe.default_method` | 자동 임계값이면 `photoRecipe().default_method`, 표본색 레시피면 `method` 를 넣지 않음(서버가 3.4 대로 'samples') |

`photoRecipe()`(새 함수 하나): 지금 사진 정보의 `settings.recipe_pending || settings.recipe` 인 원소를 `state.recipes` 에서 찾아 돌려주고, 없으면(사진이 없음 등) `state.recipe`. 방법 단추(otsu/triangle/manual)는 index.html 에 고정이므로 표본색 레시피에서는 5.1 대로 숨깁니다.

**레시피를 바꿀 때의 차례**(`#recipe-select` 바꿈, `#recipe-reanalyze-button` 누름 둘 다):
1. 보내기 **전에** 지금 사진의 기다리는 설정 숫자 보내기를 취소합니다: `cancelDebounce('settings')`(지금 함수. owner 가 그 사진). 그리고 그 사진의 보내지 않은 설정 `state.overlay.delete(id)`, 수동 값 초안도 지웁니다(`adoptManualDraft` 가 다시 살리지 않게). 보내지 않은 설정은 옛 레시피의 방법('otsu'·'manual' 등)을 담고 있어 새 레시피 사진에 보내면 400 `bad_threshold` 가 나기 때문입니다. 지운 값이 있었으면 알림 한 줄 "레시피를 바꿔 보내지 않은 설정은 버렸습니다."
2. `PUT /api/recipe {recipe, image_id: state.currentId, base_version: state.version}`(사진이 없으면 `image_id`·`base_version` 을 뺌), 또는 `POST /api/images/<id>/recipe`. 보내는 동안 고르기 상자를 잠급니다(`disabled`).
3. 응답으로 `state.recipe`, `state.recipeId`, `state.recipes` 를 바꾸고 `renderRecipe()`. `image` 가 있으면 그 판 번호·기록·설정 보기를 받고(`info.settings` 가 새 레시피 → `photoRecipe()` 가 새 레시피, 방법 칸은 새 레시피 기본값으로 그려짐), `image.job_id` 가 있으면 `trackAnalysis(id, job_id, 0)`(보낸 overlay 없음), 없으면 사진 정보·결과를 다시 받습니다(`refreshCurrent`).
4. 실패하면 고른 값을 서버 값(`state.recipeId`)으로 되돌리고 오류를 `#samples-error` 가 아니라 지금 공통 오류 알림으로 보입니다. 1 에서 지운 설정은 되살리지 않습니다.
- 내보내기 잠금(`exportLocked()`) 동안, 분석 중(`analysisRunning()`)에는 고르기 상자와 [지금 레시피로 다시 분석]을 잠급니다(다른 편집 단추와 같음, 사용수칙 (2)).
- 시험(6.3 흐름 3-1): 분석한 종자 형태 사진에서 방법을 '수동 값'으로 고르고 값 칸에 숫자를 친 직후(0.5초 기다림 안에) `#recipe-select` 를 `leaf_lesion` 으로 바꿈 → 그 뒤 2초 동안 실패한 요청(4xx·5xx)이 없고, `/analyze` 요청이 나가지 않거나 나가도 400 이 아니며, 화면 오류 글이 없음. 1 을 빼고 구현하면 이 시험이 400 `bad_threshold` 로 실패해야 합니다.

### 5.4 겹쳐 보기·표본 표시 그리기(viewer.js)

viewer 약속(메서드 이름, `create` 옵션)은 늘리지 않고 `setOptions` 가 받는 키를 넓힙니다. 지금 불리언 다섯(`outlines, numbers, autoExcluded, dimmed, measureLines`)은 그대로이고 다음을 더합니다.
| 키 | 꼴 | 뜻 |
|---|---|---|
| `categoryImage` | `ImageBitmap` 또는 `HTMLCanvasElement` 또는 `null` | 겹쳐 보기 그림(3.6 PNG 를 푼 것). null 이면 그리지 않음 |
| `categoryAlpha` | 0~1 수 | 진하기. 범위 밖은 잘라 씀 |
| `samplePoints` | `[{x, y, color: '#rrggbb', active: bool}]` 또는 null | 이 사진에서 찍은 표본 점(원본 정수 좌표). `color` 는 app.js 가 `colorFromRgb` 로 만든 글(5 머리 '잰 색' 규칙) [고침 C-02]. `active` = 고른 범주의 점 |

- `categoryImage`·`categoryAlpha` 가 오면 `invalidate(true)`(타일 층 다시 그림), `samplePoints` 는 `invalidate(false)`.
- 그리는 자리: `drawTiles()` 끝(타일을 다 그린 뒤, 같은 타일 캔버스). 윤곽·번호·뺀 물체 표시(겹침 캔버스)는 그 위에 그대로 그려집니다.
  ```js
  if (show.categoryImage && image && show.categoryAlpha > 0) {
    ctx.save();
    ctx.imageSmoothingEnabled = false;                       // 범주 경계를 흐리지 않음(가장 가까운 픽셀)
    ctx.globalAlpha = show.categoryAlpha * (show.dimmed ? 0.35 : 1);   // 분석 중에는 윤곽처럼 흐리게
    ctx.drawImage(show.categoryImage, -ox, -oy, Math.round(image.width * a), Math.round(image.height * a));
    ctx.restore();
  }
  ```
  `a = view.zoom * dpr`, `ox`, `oy` 는 `drawTiles` 의 값 그대로입니다. 그림 전체가 원본 [0, W) × [0, H) 를 덮으므로 단계 L 의 픽셀 (i, j) 은 원본 [j·W/w_L, (j+1)·W/w_L) 에 놓입니다. 타일의 `t.lx0 * t.sx * a - ox`(sx = W / w_L)와 같은 식이라 타일과 어긋나지 않습니다. 확대하면 단계 L 픽셀이 블록으로 보입니다(겹쳐 보기는 축소 그림이므로 정상. 9장 질문 2).
- 표본 점: `drawOverlay()` 맨 끝(번호 알약 위)에 그립니다. (Phase 8 P8-01, 2026-12-21 바뀜: 표본 고리가 그 자리 낟알의 번호를 가려, 지금은 윤곽 → 영역 → 표본 점 → (흐림) → 번호 알약 → 자 점 → 그리던 다각형 순서로 그려 표본 점이 번호 알약 아래에 있습니다. 알약이 점을 감싼 네모를 절반 넘게 덮으면 알약을 점 위(자리가 없으면 아래)로 비킵니다. 아래 그리는 법은 그대로입니다.) 중심 = 원본 `(x + 0.5, y + 0.5)` → 화면 `((x + 0.5)·a − ox, (y + 0.5)·a − oy)`. 반지름 r = max(4.5 · a, 6 · dpr)(스포이트 원 지름 9 px 를 확대 때 그대로 보임). 바깥 검은 고리(`style.outlineOuter`, 굵기 (outlinePx + 2·outlineOuterPx)·dpr) → 흰 고리(`style.outline`) → 안을 그 점의 `color` 로 채움(`fillStyle = p.color`, 글 꼴을 확인한 뒤). `active` 점은 검은 고리 바깥에 `style.selected`(토큰 `--photo-selected`, 틸블루) 2·dpr px 고리를 하나 더 그립니다(DESIGN 2.4 '선택한 물체'와 같은 색). 색만으로 범주를 구분하지 않으므로 범례·표본색 칸에 이름이 늘 함께 있습니다.

화면(app.js)이 하는 일:
- 결과를 받으면(`adoptResult`) `result.category_overlay` 가 있고 그 `analysis_id` 의 그림이 없을 때 `GET .../category-overlay?analysis=<aid>`(`request(..., {binary: true})`)로 받아 `createImageBitmap` 으로 풉니다. 다 받았을 때 `state.currentId` 와 `state.result.analysis_id` 가 그대로일 때만 씁니다(지난 답 버리기. 새 번호를 만들지 않고 결과의 분석 번호로 봄). 실패하면 색 범주 단추를 숨기고 `#samples-error` 가 아니라 알림 한 줄 "색 범주 그림을 받지 못했습니다. 다시 분석해 주십시오."
- `viewerCall('setOptions', {categoryImage: 켜짐 ? 그림 : null, categoryAlpha: 진하기 / 100})`. 사진·결과가 바뀌면 그림을 버립니다(`categoryImage: null`).
- 표본 점: `info.settings.samples`(또는 `samples_pending`)의 점 가운데 `image_id === state.currentId` 인 것만 `samplePoints` 로 넘깁니다. 표본색 칸이 보일 때만 넘기고 숨으면 null.

### 5.5 결과표·요약

- 개체별 표: 지금 열 뒤(`TABLE_AFTER_GROUP` 다음, '비고' 앞)에 `kind === 'percent'` 인 열(`cat_pct:<이름>`)을 범주 순서대로 더합니다. 머리글은 열 `name`(예: '건전 비율') + 단위 '%'(DESIGN 6장 '단위는 머리글에'). 정렬은 다른 숫자 열과 같습니다. px 열·평균 색은 표에 넣지 않습니다(BRIEF P5-5).
- 결과 요약 `#summary-section`: `#summary-line` 아래에 새 줄 `<div class="value-row" id="summary-category-line" hidden></div>`. 범주가 있을 때만 '범주 평균 비율' 이름과 범주마다 `건전 81.29 %`(값은 `summary.means["cat_pct:건전"]`, 자릿수 2)를 '값 몇 개 표시' 꼴로 보입니다. 그 아래 `<p class="note" id="summary-category-note" hidden>사진에서 잰 면적비입니다(무게비가 아닙니다). 물체 안에서 배경으로 분류된 픽셀이 있으면 합이 100보다 작습니다.</p>`.

### 5.6 고른 물체 칸

`renderSelected` 의 첫 값 목록 거르기를 `!c.group && c.source !== 'color'` 로 바꾸고(지금 값 목록 그대로), 정의 묶음 뒤에:
- 범주가 있으면 small-head '색 범주' + `kind` 가 `count`·`percent` 인 열의 값 목록(범주 순서: 건전 픽셀, 건전 비율, …, 배경으로 분류).
- 평균 색이 있으면 small-head '평균 색' + `kind === 'color'` 여섯 값 + `<p class="note">평균 색은 같은 장비·같은 설정으로 찍은 사진끼리만 비교합니다.</p>`.

### 5.7 안내 글 전부(화면 TEXT 에 둠) [약속: 서버 오류 글은 3.8]

| 자리 | 글 |
|---|---|
| `#samples-guide`(찍기 꺼짐, 표본 모자람) | [표본 찍기]를 누른 뒤 사진에서 범주마다 대표 색을 눌러 주십시오. |
| `#samples-guide`(찍기 켜짐, 배경 차례) | '배경' 표본을 찍을 차례입니다. 사진에서 물체가 없는 바탕을 눌러 주십시오. |
| `#samples-guide`(찍기 켜짐, 범주 X 차례) | 'X' 표본을 찍을 차례입니다. 사진에서 X 부분을 눌러 주십시오. |
| `#samples-guide`(찍기 켜짐, 빈 범주 없음) | 모든 범주에 표본이 있습니다. 더 찍으면 고른 범주 'X'에 표본이 더해집니다. |
| `#samples-guide`(표본 다 참, 분석 전) | 모든 범주에 표본이 있습니다. [분석]을 눌러 주십시오. |
| `#samples-guide`(표본 다 참, 분석함) | 표본색을 바꾼 뒤 [찍기 끝내기]나 [분석]을 누르면 이 사진을 다시 분석합니다. |
| `#samples-missing` | 표본이 없는 범주: 황화, 괴사. 모든 범주에 표본을 하나 이상 찍어 주십시오. |
| `#samples-missing`(분석했는데 모자람 덧붙임) | 표본색이 바뀌어 다시 분석해야 합니다. |
| `#samples-recipe-note` | 이 사진은 '종자 형태'로 분석했습니다. 지금 레시피는 '잎 변색·병반'입니다. |
| `#samples-recipe-note`(분석 전 사진) | 이 사진의 레시피는 '종자 형태'입니다. 지금 레시피는 '잎 변색·병반'입니다. |
| `#samples-current-note` | 이 사진의 표본색은 지금 표본색과 다릅니다. |
| `#mean-color-note` | 평균 색은 같은 장비·같은 설정으로 찍은 사진끼리만 비교합니다. |
| 범주 줄 개수 | 표본 N개 / 표본 없음 |
| 표본 지우기 단추 aria-label | X 표본 N 지우기 |
| 찍기 단추 | 표본 찍기 / 찍기 끝내기 |
| 찍기 시작 알림(live) | 표본 찍기를 시작했습니다. 사진을 누르면 고른 범주에 표본이 더해집니다. |
| 찍기 끝 알림(live) | 표본 찍기를 마쳤습니다. |
| 찍기 끝 알림(live, 다시 분석함) | 표본 찍기를 마쳤습니다. 바뀐 표본색으로 다시 분석합니다. |
| 레시피 바꿀 때 보내지 않은 설정을 버림(알림) | 레시피를 바꿔 보내지 않은 설정은 버렸습니다. |
| 범례 아래 글(`.legend-note`) | 분석한 물체 안만 칠합니다(내가 뺀 물체 포함, 프로그램이 뺀 가장자리·작은 물체 제외). QA 그림에는 사진 전체의 분류를 칠합니다. |
| 표본 더함 알림(live) | 'X'에 표본을 더했습니다. R 58, G 132, B 53. |
| 보내는 중 클릭(live) | 앞 표본을 보내는 중입니다. |
| 범주 더하기 입력 자리표시 | 범주 이름(20자까지) |
| 레시피 저장 입력 자리표시 | 레시피 이름(40자까지) |
| 저장 성공 알림 | '내 잎 병반' 레시피를 저장했습니다. 레시피 목록의 '내 레시피'에서 고를 수 있습니다. |
| 덮어쓰기 확인 | 같은 이름의 내 레시피가 있습니다. 덮어쓸까요? |
| 덮어쓰기 성공 알림 | '내 잎 병반' 레시피를 덮어썼습니다. |
| `#recipe-skipped-note` | 읽지 못한 내 레시피 파일이 있습니다: a.json, b.json. 파일 내용을 확인해 주십시오. |
| 색 범주 단추 title | 사진 위에 색 범주를 칠해 봅니다. |
| 겹쳐 보기 받기 실패 알림 | 색 범주 그림을 받지 못했습니다. 다시 분석해 주십시오. |
| `#summary-category-line` 이름 | 범주 평균 비율 |
| `#summary-category-note` | 사진에서 잰 면적비입니다(무게비가 아닙니다). 물체 안에서 배경으로 분류된 픽셀이 있으면 합이 100보다 작습니다. |
| 레시피 고르기 실패 | 서버 오류 글 그대로(3.8) |
| 기록 줄 | 표본색 바꾸기 / 레시피 바꾸기(서버가 씀) |
| 내보내기 확인(레시피 섞임, `#export-recipes` 새 `p.note`) | 레시피: 종자 형태 2장, 잎 변색·병반 1장 |
| 후순위 틀(5.8) | 색공간 범위로 고르기는 다음 판에 넣습니다. |

### 5.8 틀만 두는 것(화면)

표본색 구역 맨 아래에 `<details class="more" id="color-range-later"><summary>색공간 범위로 고르기</summary><p class="note">색공간 범위로 고르기는 다음 판에 넣습니다. 지금은 표본색(스포이트)으로 나눕니다.</p></details>`. 단추나 입력칸은 두지 않습니다(누를 수 있는 가짜 기능을 만들지 않음).

### 5.9 CSS 클래스(새로 만드는 것과 다시 쓰는 것) [고침 C-14]

확인 [1bf70fc 의 app.css 를 grep]: `.text-input`(285행), `.btn-quiet`(265행), `.btn[aria-pressed="true"]`(273행), `.inline-row`(1020행), `.visually-hidden`(104행), `.more`(1041행), `.value-row`(1055행), `.zoom-readout`(728행), `.note`, `.error-text`, `.field-label`, `.small-head`, `.insp-section`, `.section-head` 는 있고, `.select-input`·`.btn-toggle`·`.btn-icon-text`·`legend-*`·`category-*` 는 없습니다.

다시 쓰는 것(새 규칙 없음): 고르기 상자 `#recipe-select` 는 `.text-input`(DESIGN 6장 '입력·선택 상자': `--bg`, 1 px `--separator`, 모서리 8 px, 높이 32 px. 1판의 `.select-input` 은 만들지 않음), 켜고 끄기 단추는 `.btn.btn-quiet` + `aria-pressed`(`.btn-toggle` 은 지금처럼 규칙 없는 표지), 표본 지우기 단추는 `.btn.btn-quiet`(1판의 `.btn-icon-text` 대신), 입력 줄은 `.inline-row`, 안내는 `.note`·`.error-text`, 접힌 설명은 `.more`, 요약 줄은 `.value-row`, 진하기 읽기는 `.zoom-readout`.

새로 만드는 것(값은 모두 tokens.css 토큰과 DESIGN 4장 간격만. 색 글자·`rgb(`·그라데이션·글자 그림자 없음, 글자 11 px 이상):
| 클래스 | 규칙 |
|---|---|
| `.sidebar-recipe`(있는 규칙에 더함) | `flex-wrap: wrap` |
| `.recipe-select` | `flex: 1 1 100%` |
| `.recipe-save-box` | `display: flex; flex-wrap: wrap; gap: 8px; width: 100%` |
| `.category-alpha` | `display: inline-flex; align-items: center; gap: 8px` |
| `.category-legend` | `position: absolute; left: 12px; bottom: 12px; display: flex; flex-wrap: wrap; gap: 4px 12px; max-width: calc(100% - 24px); padding: 8px 12px; background: var(--bg); border: 1px solid var(--separator); border-radius: 8px; color: var(--text); font-size: 12px` |
| `.legend-item` | `display: inline-flex; align-items: center; gap: 4px` |
| `.legend-chip` | `width: 12px; height: 12px; border: 1px solid var(--separator); border-radius: 2px; flex: none` (바탕은 JS 가 잰 색으로 넣음) |
| `.legend-chip.is-empty` | `border-style: dashed; background: transparent` |
| `.legend-note` | `flex-basis: 100%; margin: 0` (글자는 `.note` 그대로) |
| `.category-list` | `display: flex; flex-direction: column; gap: 4px` |
| `.category-row` | `display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; padding: 4px 8px; border-radius: 8px` |
| `.category-row.is-selected` | `background: var(--accent-tint); color: var(--text)`(DESIGN 6장 '선택 행') |
| `.category-pick` | 바탕·테두리 없는 단추, `display: inline-flex; align-items: center; gap: 8px; color: var(--text); font: inherit` |
| `.category-name` | `font-weight: 500` |
| `.category-count` | `color: var(--text-secondary); font-size: 12px` |
| `.sample-points` | `list-style: none; margin: 0; padding: 0 0 0 20px; width: 100%` |
| `.point-text` | `font-variant-numeric: tabular-nums; color: var(--text-secondary); font-size: 12px` |

새 `@media (max-width: …)` 규칙은 만들지 않습니다(`test_app_static_ui.py` 655~672행이 좁은 창 규칙을 정확히 셋으로 셈). 1100 px 에서의 배치는 6.3 흐름 14 가 봅니다.

---

## 6. 시험 계획

tests/golden·tests/fixtures·samples 는 저장소에 없고 만들지 않습니다(BRIEF). 완료 기준의 C02 fixture(황화 12.96 %, 괴사 6.31 %) 대신 아래 합성 장면으로 정답을 픽셀 수로 알고 확인합니다. 엔진 수준 색 비율은 기존 `tests/acceptance/test_a04_color_ratio.py` 가 지킵니다(고치지 않음).

### 6.1 합성 장면 도구 `tools/phase5_scenes.py` [파이썬]

`python tools/phase5_scenes.py <바탕 폴더>` → `<바탕 폴더>/색 범주 사진(합성)/` 에 아래를 쓰고, 같은 폴더에 `scene_truth.json` 을 씁니다(한글·공백·괄호 경로를 일부러 씀). 영상은 `plantimg.api.write_image(path, rgb, dpi=600)`(PNG pHYs 600 dpi). `tests/acceptance/synth.py` 를 importlib 로 읽어 `ellipse_mask`, `_paint`, `degrade`, `C02_COLORS`, `C02_DEGRADE`, `SEED` 를 씁니다(그 파일은 고치지 않음).

장면 ㄱ `잎두장_번짐.png`(860×940, 잎 변색·병반용):
- 범주 이름·색: `C02_COLORS`(배경 (245, 245, 240), 건전 (58, 132, 52), 황화 (214, 204, 72), 괴사 (112, 70, 40)).
- 잎 A: `ellipse_mask(shape, 470, 210, 430, 160, 0)`. 황화 반점 넷 `(250,190,70,45,15) (470,250,90,50,−10) (690,180,75,55,30) (560,120,40,28,0)`, 괴사 반점 셋 `(250,190,38,22,15) (470,250,52,26,−10) (690,180,40,30,30)`(C02 와 같은 모양. 괴사가 황화 위).
- 잎 B: `ellipse_mask(shape, 470, 640, 400, 140, −4)`. 황화 둘 `(300,640,60,40,20) (620,610,80,45,−15)`, 괴사 하나 `(460,690,45,30,0)`.
- 정답(깨끗한 판의 픽셀 수) [돌려 봄]: 잎 A 216168 px, 건전 81.2581 %, 황화 13.8207 %, 괴사 4.9212 %. 잎 B 175910 px, 건전 86.8683 %, 황화 10.7168 %, 괴사 2.4149 %. 두 잎은 닿지 않음(2 px 넓혀도 겹치지 않음).
- 번짐·잡음: `degrade(rgb, *C02_DEGRADE, SEED + 1)`(번짐 1.5 px, 잡음 5). 깨끗한 판 `잎두장_깨끗.png` 도 씁니다.
- 표본 점: 범주마다 그 범주 정답 마스크를 1 px 테두리(거짓)로 덧대 거리 변환한 뒤 가장 깊은 픽셀(중심 좌표 x + 0.5, y + 0.5). 테두리를 덧대지 않으면 배경의 가장 깊은 점이 영상 모서리 (0.5, 0.5)로 나옵니다 [돌려 봄]. 결과 [돌려 봄]: 배경 (127.5, 445.5), 건전 (385.5, 137.5), 황화 (621.5, 609.5), 괴사 (459.5, 689.5), 가장자리까지 거리 각각 127.2, 84.1, 45.1, 30.0 px.
- 엔진 확인 [돌려 봄]: 번짐 판에서 그 점으로 찍은 표본(지름 9 중앙값)으로 `analyze_image(recipe="잎", mm_per_px=25.4/600, with_color=True)` → 물체 2, 경고 없음, 0.10 초. 정답과 차이 최대 0.0475 %p(잎 B 건전 86.9158). 깨끗한 판은 차이 0.

장면 ㄴ `낟알색_번짐.png`(400×900, 종자 색 비율용):
- 배경 (30, 60, 140), 투명부 (196, 186, 140), 백색부 (246, 244, 232). 낟알 셋 `ellipse_mask(shape, cx, 200, 120, 60, ang)`: (160, 20°), (450, −10°), (740, 35°). 백색부(낟알 안만): (150, 195, 40, 26, 20°), 없음, (750, 190, 50, 30, 35°).
- 정답 [돌려 봄]: 낟알 (160) 22628 px 투명부 85.5224 % 백색부 14.4776 %, (450) 22634 px 100 % / 0 %, (740) 22610 px 79.1950 % / 20.8050 %.
- 번짐·잡음 `degrade(rgb, 1.0, 3.0, SEED + 2)` 에서 엔진(종자, 600 dpi) [돌려 봄]: 물체 3, SG 값 있음, 경고 없음, 정답과 차이 최대 0.0081 %p. **물체 번호는 낟알 왼쪽부터가 아닙니다**(740 낟알이 1번). 시험은 무게중심으로 짝짓습니다.

`scene_truth.json` 꼴:
```json
{"leaf": {"file": "색 범주 사진(합성)/잎두장_번짐.png", "clean_file": "...", "width": 940, "height": 860, "dpi": 600,
          "recipe": "leaf_lesion", "categories": ["배경", "건전", "황화", "괴사"],
          "points": {"배경": [127.5, 445.5], "건전": [385.5, 137.5], "황화": [621.5, 609.5], "괴사": [459.5, 689.5]},
          "objects": [{"centroid": [x, y], "area_px": 216168,
                       "px": {"건전": n, "황화": n, "괴사": n}, "pct": {"건전": 81.2581..., ...}}, ...]},
 "seed": {... 같은 꼴, "recipe": "seed_color", "categories": ["배경", "투명부", "백색부"] ...}}
```
`pct` 는 반올림하지 않은 float 그대로 적습니다(시험이 직접 비교).

### 6.2 단위 시험(파이썬) [고침: ②·③·⑤·⑥·⑧ 바뀜, ⑨ 새로]

| 파일 | 확인하는 것 |
|---|---|
| ① `tests/unit/test_recipes_p5.py` | 세 레시피 파일을 읽은 dict 가 1.1 과 같음. `load_recipe("seed_shape")` 가 1bf70fc 에서 얻은 dict(시험 안에 글자 그대로)와 같음. seed_shape.json 바이트 SHA-256 이 1bf70fc 와 같음. `list_recipes()` 에 넷. 거절 규칙(kind 모름, samples 에 methods 있음, categories 없음·하나뿐·배경 없음·배경 둘·배경 이름이 '배경' 아님, 이름 규칙 위반, points 꼴 잘못, with_color 가 bool 아님, auto_threshold 에 categories). `category_name_problem`·`recipe_name_problem` 표(경계: 20자 통과·21자 거절, 40자, 탭, `CON`, `con.`, 끝 빈칸, **`=1`·`+a`·`-a`·`@a` 거절과 가운데의 `a-b` 통과** [고침 C-13], 표 순서대로 첫 code 하나). |
| ② `tests/unit/test_categories_recount.py` [고침 C-11] | 다시 세기 결정성: 장면 ㄱ·ㄴ 과 C02 열화 장면에서 `classify_by_samples` 를 기본 일꾼, `workers=1, chunk_rows=37`, 입력 사본으로 불러 `analyze_image` 의 `category_labels` 와 모두 같음. 내보내기 확인 갈래: 결과 `ratios` 의 한 물체 counts 를 1 바꾼 항목을 `export_results` 에 넣으면 `ExportError('category_mismatch')` 이고 결과 폴더에 파일이 남지 않음(지금 내보내기 실패 규칙과 같음). |
| ③ `tests/unit/test_app_samples_api.py` | Flask 손님(지금 `make_client` 꼴, `my_recipes_dir` 은 tmp)으로 장면 ㄱ: `/api/state` 의 `recipes` 순서·꼴(화면용 키는 응답에만, `session.recipes[id]` 에는 `group`·`file` 없음 [C-08]), `PUT /api/recipe`(분석 전 사진 설정이 바뀜, 같은 레시피면 그대로, 409 에서 아무것도 안 바뀜, **되돌리기·다시 하기 두 기록에서 samples·recipe 항목이 지워지고 분석 전 스냅숏만 새 설정** [C-15]), 표본색 여섯 동작과 3.8 의 code·글 전부(글은 시험 안에 따로 적어 견줌), `add_point` 의 RGB = 같은 원본·같은 좌표로 시험 안에서 부른 `plantimg.segment.sample_color`, `x`·`y` 내림, 지금 사진이 아니면 409 not_loaded, `use_current`, `samples_pending`, `POST /recipe` 갈래, 분석 요청의 `samples_missing`, 결과 열(4.3)과 값 = 같은 표본으로 시험 안에서 부른 `analyze_image` 의 `ratios`·`colors` 그대로(float 같음), 정답과 0.5 %p 안. 겹쳐 보기 PNG: 풀어서 크기 = 단계 L, 물체 밖·배경 범주 알파 0, 나머지 픽셀 색 = 2.4.2 규칙으로 시험 안에서 만든 배열과 완전히 같음. 그리고 묶음별:<br>**③-ㄱ** 설정 이어받기 ⓐ~ⓔ(2.2.1) [C-03]<br>**③-ㄴ** 지금 표본색과 되돌리기 ⓕ~ⓘ(2.3) [C-04, C-05]<br>**③-ㄷ** 표본 찍기는 작업·보관본을 만들지 않음, 기다리는 분석 중 409 busy(3.3) [C-07]<br>**③-ㄹ** 내보내기 표지: 표본색 레시피 보관본의 entry 에 `category_columns`·`color_columns` 가 참, 종자 형태 entry 에는 두 키가 없음(`engine.export_results` 를 감싸 인자 기록) [C-01]<br>**③-ㅁ** 분석조건.json 의 `recipe.file` = 보관본 레시피 사본(내 레시피를 덮어쓴 뒤 내보내도 분석 때 사본) [C-08]<br>**③-ㅂ** 목록에 없는 id 의 생성자 레시피(시험 안에서 `dict(load_recipe(), id="분리 켬", settings={"split": True})`)가 목록 맨 앞·group '기본'·처음 지금 레시피이고 `PUT /api/recipe` 로 seed_shape 갔다 돌아올 수 있음, `id="user:x"` 는 ValueError [C-09]<br>**③-ㅅ** 정의 문구: 종자 색 비율(엔진 종자)과 잎 변색·병반 사진을 각각 보면 `result.definition`·`definitions` 가 그 사진 보관본 레시피에서 옴(세션 지금 레시피를 다른 것으로 바꾼 뒤에도) [C-12] |
| ④ `tests/unit/test_app_recipe_save.py` | 저장 파일 내용(1.2 규칙으로 다시 읽힘, `image_id`·`id`·`group`·`file` 없음), 새 Session(같은 `my_recipes_dir`)에서 `user:<이름>` 으로 보이고 지금 표본색이 파일의 점, 409 recipe_exists → overwrite 로 덮어씀, recipe_in_use, 이름 규칙, 기본 레시피 이름 거절, 쓸 수 없는 폴더(권한 0o500)에서 500 recipe_save_failed 와 남은 파일 없음, 망가진 내 레시피 파일은 `recipes_skipped`, **`my_recipes_dir=None` 이면 목록에 내 레시피가 없고 저장은 409 `recipe_save_unavailable`**, **`--my-recipes` 인자를 `__main__` 이 Session 에 넘김**(지금 test_app_main 의 run_in_thread 꼴), 기본값이 `--results` 와 상관없는 `DEFAULT_MY_RECIPES_DIR` [C-15]. |
| ⑤ `tests/unit/test_export_categories.py` | `export_results` 를 직접 불러(표지를 붙인 항목): 열 이름·자리(4.2, 시험 안에 따로 적은 목록), CSV 값 = 엔진 값(float.hex 로 끝 비트까지, 지금 test_export_sg 방식), 합집합 순서와 빈칸, 요약 평균·표준편차(statistics.fmean·stdev), 분석조건.json 키, 레시피 섞임이면 폴더 이름 '여러_레시피', QA 그림 = 같은 인자(다시 센 범주 지도)로 시험 안에서 부른 `draw_qa` 와 픽셀까지 같음, 종자 색 비율은 색 열 뒤에 SG 여섯 열.<br>**⑤-ㄴ** 섞임 세 경우(4.5 끝의 (가)(나)(다)): 시트 3 공통 줄·사진마다 줄의 항목 차례가 4.5 고정 목록에서 해당 ★ 만 남긴 것과 같음, 빈칸인 사진, `category_mixed`·`color_mixed`·`images[].color_output` [C-10]<br>**⑤-ㄷ** 범주 이름 `=x` 꼴은 1.3 이 막으므로 CSV 머리글이 `=` 로 시작하는 일이 없음을 세션 경로로 확인(`add_category` 400) [C-13] |
| ⑥ `tests/unit/test_export_p5_unchanged.py` + `tests/unit/data/export_p5_base.json` | 색 열을 켜지 않은 결과의 내보내기가 1bf70fc 와 같음: `tests/unit/export_sg_scenes.py` 의 사례(종자·잎·줄기 단면, 섞임, **'흐린 정조|표본색' 포함**)를 고정 시각으로 내보내 CSV 바이트 SHA-256, xlsx 세 시트의 모든 칸 값, 분석조건.json(실행·PC 마다 다른 키만 뺌, export_sg_scenes 의 빼는 목록 그대로. **`recipe` 부분은 `file` 까지 포함** [C-08]) 지문을 견줌. 세션 경로(Flask 로 연 뒤 분석·내보내기)의 seed_shape 지문도 같이 넣음. 바탕 지문은 `git archive 1bf70fc` 의 출력을 `tar -x` 로 `/tmp/claude-0/s/803465501770/scratchpad/p5/<역할>/base` 에 푼 트리에서 같은 도구로 한 번 만들어 json 에 고정합니다(가지를 바꾸지 않음).<br>**⑥-ㄴ** 표지 없는 표본색 결과 [C-01]: '흐린 정조' 결과(ratios·colors 가 None 아님을 시험이 먼저 확인)를 표지 없이 내보낸 파일 = 같은 결과의 ratios·colors 를 None 으로 바꿔 내보낸 파일(CSV 바이트, 세 시트, json). 1판 판정 규칙으로 구현하면 실패해야 함 |
| ⑦ `tests/unit/test_app_seed_unchanged_p5.py` | seed_shape 세션에서 `state.recipe`·info·result·row·summary·edit·export 응답의 키 집합이 test_app_sg_api 의 BASE 집합 그대로, info.settings 에 더한 키(recipe 등)만 늘었음, 분석 엔진 부르기 인자가 지금과 같음(엔진 `analyze_image` 를 감싸 인자 기록: `with_color` 를 넘기지 않음), 내보내기 entry 에 색 표지 키가 없음. |
| ⑧ 색 규칙 [고침 C-02] | 새 시험 파일을 만들지 않고 **기존 `tests/unit/test_design_rules.py` 가 새 파일까지 그대로 지킴**(plantimg/·tools/ 의 .js·.css·.html·.py·.json 에서 `#RRGGBB`·`rgb(`·짧은 hex·숫자 색 튜플을 잡음. 고치지 않음). 1판 ⑧ 의 '토큰 밖 색 글자' 항목은 이것과 겹쳐 뺐습니다. 남은 화면 정적 확인은 `tests/unit/test_app_static_p5.py`: index.html 에 5.1 의 id 가 모두 있음, 5.7 의 글이 app.js 에 있음, `style=` 속성이 새 HTML 에 없음, `colorFromRgb` 가 app.js 에 하나 있고 칩·점 색이 그것으로만 만들어짐(`style.backgroundColor =` 와 `color:` 대입의 오른쪽이 `colorFromRgb(` 인지 정규식으로 봄), `viewerCall` 이 부르는 메서드가 VIEWER_METHODS 안, viewer.js `setOptions` 가 `categoryImage`·`categoryAlpha`·`samplePoints` 를 받음, 새 CSS 규칙(5.9)의 값이 `var(--…)`·px·키워드뿐, 새 `@media (max-width` 없음, 글자 11 px 이상, CDN 주소 없음. |
| ⑨ `tests/unit/test_phase4_lib_audit.py`(node 로 도는 짧은 시험, node 가 없으면 건너뜀·`PLANTIMG_REQUIRE_BROWSER=1` 이면 실패) | 감사 예외가 좁은지 [10.2 N-01]: `data-measured-color` 칩의 배경만 빠지고, 같은 칩에 토큰 밖 테두리색을 주면 여전히 걸림, 속성 없는 요소의 토큰 밖 배경은 걸림. `pixelAudit` 가 네모 하나·목록·null 을 모두 받음. |

기존 시험은 고치지 않고 통과해야 합니다(BRIEF P5-7). 단 `tests/unit/test_app_static_ui.py` 의 REQUIRED_IDS 처럼 '있어야 할 것' 목록은 그대로 두고 새 시험에서 새 id 를 확인합니다. 기존 시험이 깨지면 고치지 말고 까닭과 함께 보고합니다.

### 6.3 브라우저 시험 `tests/integration/test_app_color_e2e.py` + `tools/phase5_color_e2e.js` [화면]

꼴은 `tests/integration/test_app_sg_e2e.py`·`tools/phase4_sg_e2e.js` 와 같습니다: module fixture 가 `tools/phase5_scenes.py` 로 장면을 만들고, `test_app_e2e.Server(results, extra_env)` 로 앱을 띄우고(자기가 띄운 프로세스만 PID 로 멈춤), node 도구를 `--config`/`--report` JSON 으로 돌립니다. 서버는 `--my-recipes <임시 폴더>` 를 함께 받아 띄웁니다(저장소에 '내 레시피' 를 만들지 않게, 2.6). node·Playwright 가 없으면 지금처럼 건너뛰고 `PLANTIMG_REQUIRE_BROWSER=1` 이면 실패합니다. 도움 함수는 `tools/phase4_lib.js`(startServer 를 쓰지 않으면 openPage, pastePath, waitStatus, waitRows, waitIdle, settle, snapshot, designAudit)를 씁니다.

흐름(한 페이지, 1440×900, 밝은 화면):
1. 장면 ㄱ 경로를 `#path-input` 에 붙여 넣고 열기. 축척 600 dpi 확인.
2. `#recipe-select` 에서 `leaf_lesion` 고르기 → `#samples-section` 보임, 방법 칸 숨음, 범주 넷 '표본 없음'. 캡처 `p5_01_recipe.png`.
2-1. [고침 C-06] 덧그림(보내지 않은 설정) 취소 확인: 장면 ㄱ 을 먼저 `seed_shape` 로 분석해 둔 상태에서 방법 '수동 값'을 고르고 값 칸에 숫자를 친 직후(0.5초 안) `#recipe-select` 를 `leaf_lesion` 으로 바꿈 → 2초 동안 실패한 요청(4xx·5xx) 없음, 오류 글 없음, 알림 '레시피를 바꿔 보내지 않은 설정은 버렸습니다.'. (흐름 순서: 1 → 2-1 → 2 의 확인. 2-1 에서 레시피가 이미 바뀌므로 2 는 확인만 합니다.)
3. `#sample-pick-button` 누름 → 안내가 '배경' 차례. `scene_truth.points` 의 네 점을 범주 순서대로 사진 위에서 누릅니다. 화면 좌표는 `PlantimgApp.getViewer().imageToScreen(x, y)` + `#photo-view` 의 bounding rect(지금 `objectPoint` 와 같은 방법). 누르기 전에 `viewer.centerOn` 으로 그 점을 가운데 두고(가려진 곳 없게) 누를 때마다 표본 요청 응답과 칸 갱신을 기다립니다. 각 클릭 뒤 고른 범주가 다음 빈 범주로 옮겨졌는지 확인. 두 번째 뒤 캡처 `p5_02_picking.png`, 네 번째 뒤 `p5_03_samples_done.png`. 이 사진은 2-1 에서 종자 형태로 분석한 사진이므로 레시피를 바꾸면서 '다시 분석 필요'가 됩니다. 점을 찍는 동안 `/analyze` 요청과 작업(`/api/jobs/…`)이 하나도 없어야 합니다 [고침 C-07]. 찍기 모드는 켜 둔 채 5 로 갑니다.
4. 서버 응답의 표본 RGB = Python 쪽에서 같은 점(내림한 좌표)으로 센 `sample_color`(시험이 보고 JSON 의 값과 견줌).
5. Ctrl+Z → '괴사' 표본 없음·안내 되돌아옴, Ctrl+Y → 다시 참.
6. [찍기 끝내기] → 분석 요청이 정확히 한 번 나감(3~5 동안에는 0번) → 작업이 끝나면 물체 2. `getState().result` 의 `cat_pct:*` 값을 장면 정답과 무게중심으로 짝지어 **모든 잎·범주에서 |차이| ≤ 0.5 %p**. 표 머리글에 '건전 비율' 등 셋, 요약 줄 '범주 평균 비율'. 캡처 `p5_04_result.png`.
7. [색 범주] 켜기 → 범례 셋, 진하기 60. 겹쳐 보기 그림을 페이지 안에서 `fetch`(토큰 머리글)로 받아 캔버스로 풀고: 정답 마스크로 고른 픽셀 표본(범주마다 내부 20점, 물체 밖 20점)에서 색·투명이 맞는지, 범주별 불투명 픽셀 비율이 정답 비율과 1 %p 안인지(가장 가까운 픽셀 축소라 넉넉히) 확인. 사진 칸 픽셀: 진하기 100 으로 바꾸고 황화 반점 가운데 화면 픽셀이 황화 표본색과 ΔRGB ≤ 8, 진하기 0 이면 원래 사진 색(장면 색과 ΔRGB ≤ 8). 화소 비교는 모두 숫자 배열(`[r, g, b]`)로 하고 도구 소스에 `rgb(` 글자를 쓰지 않습니다 [고침 C-02]. 범례 아래 글(`.legend-note`)이 보임 [고침 C-16]. 캡처 `p5_05_overlay60.png`, `p5_06_overlay100.png`.
8. 내보내기(Ctrl+S) → 결과 폴더의 CSV 머리글이 4.2 순서이고 값이 화면 값과 같음(Python 쪽에서 읽어 견줌), QA 그림 파일 있음.
9. [레시피로 저장] → 이름 '시험 잎 병반' → `<--my-recipes 로 준 임시 폴더>/시험 잎 병반.json` 생김(저장소 뿌리에는 '내 레시피' 가 생기지 않음). 같은 이름으로 다시 저장 → 덮어쓰기 확인 줄 → [덮어쓰기]. 페이지 새로 고침 → `#recipe-select` 에 '내 레시피' 묶음과 그 이름.
10. 장면 ㄴ 을 열고 `seed_color` 로 세 점 찍고 분석 → 물체 3, 정답 0.5 %p 안, 결과 열 끝이 SG 여섯 열. 캡처 `p5_07_seed_color.png`.
11. 레시피를 `seed_shape` 로 되돌리고 장면 ㄱ 사진을 보면 '이 사진은 '잎 변색·병반'으로 분석했습니다' 안내와 [지금 레시피로 다시 분석]. 캡처 `p5_08_mismatch.png`.
12. 어두운 화면(`colorScheme: 'dark'`)으로 7번 상태 한 장 `p5_09_overlay_dark.png`.
13. 지켜보기: 콘솔 오류·실패한 요청·바깥 주소 요청이 없음(지금 SG e2e 와 같은 watch), `designAudit` 통과(5 머리의 `data-measured-color` 예외만 씀), 캡처 `pixelAudit` 는 사진 칸과 `measuredRects(page)` 네모를 빼고 통과, 원본 폴더 바이트·시각 그대로.
14. [고침 C-14] 1100 px: `setViewportSize({width: 1100, height: 900})` 로 7 번 상태와 표본색 칸이 열린 상태를 각각 보고 `designAudit` 의 clipped·wrapped 가 없음(사이드바 고르기 상자·[레시피로 저장], 도구 막대의 [색 범주]·진하기, 인스펙터 범주 줄), 범례가 사진 칸 안에 들어감. 캡처 `p5_10_1100.png`. 1099 px 에서 인스펙터가 접히는 지금 규칙은 phase4_e2e 가 이미 봄.

캡처 남기기: 시험은 환경 변수 `PLANTIMG_E2E_KEEP` 에 폴더를 주면 그 아래 `shots/` 에 캡처와 `color_report.json` 을 남깁니다(지금 SG e2e 와 같은 규칙). 이번 단계 캡처는 다음 명령으로 `/tmp/claude-0/s/803465501770/scratchpad/p5/shots/` 에 남깁니다.
```
cd /home/user && PLANTIMG_REQUIRE_BROWSER=1 PLANTIMG_E2E_KEEP=/tmp/claude-0/s/803465501770/scratchpad/p5 \
  NODE_PATH=$(npm root -g) /home/user/.venv/bin/python -m pytest -q -p no:cacheprovider tests/integration/test_app_color_e2e.py -rs
```
시간 상한: 흐름 전체 150 초(지금 SG 흐름 90 초보다 단계가 많음. 1판 120 초에서 2-1·14 만큼 늘림) [어림].

### 6.4 종자 형태 불변 확인(정리)

1. 기존 전체 시험이 고치지 않고 통과(특히 `test_app_sg_api.py` 의 엄격 키, `test_export_sg.py`·`test_export_sg_mixed.py` 지문, `test_recipe_seed_shape.py`, `tests/integration/test_app_recipe_reset_e2e.py`(recipe_server, 목록에 없는 id 의 생성자 레시피 [C-09]), `test_app_static_ui.py`, `test_design_rules.py`, 화면 e2e 넷).
2. 6.2 ① seed_shape dict·파일 바이트, ⑥ 내보내기 지문(1bf70fc 바탕), ⑦ 응답 키·엔진 부르기 인자.
3. 전체 시험 명령(약 8~9분 [지난 실행에서 잰 값, 이번에 다시 재지 않음]):
```
cd /home/user && PLANTIMG_REQUIRE_BROWSER=1 PYTHONDONTWRITEBYTECODE=1 NODE_PATH=$(npm root -g) \
  /home/user/.venv/bin/python -m pytest -q -p no:cacheprovider -rs
```
보고에는 passed·failed·skipped 수를 모두 적습니다.

---

## 7. 하지 않는 것(후순위)과 틀만 두는 것

하지 않음(화면 5.8 과 docs 에 '다음 판'으로 적음):
- ImageJ Color Threshold 같은 색공간 범위 슬라이더(SPEC 6 '2단계 확장', 15장 후순위). 화면에는 5.8 의 접힌 설명 한 줄만.
- 컬러 기준판 보정(색 보정). 결과는 잰 값 그대로이고 분석 조건에 '보정하지 않음'을 적습니다.
- 키보드만으로 표본 찍기(사진 위 십자 커서를 화살표로 옮기기).
- 표본 점을 끌어 옮기기, 범주 순서 바꾸기(지우고 다시 더하면 끝으로 감).
- 다른 사진에서 찍은 표본 점을 그 사진에 가서 보여 주기 말고 따로 목록으로 모아 보기(점마다 사진 이름은 title 로만).
- 내 레시피 지우기·이름 바꾸기(파일 탐색기에서 지우면 다음 실행에서 사라짐).
- 겹쳐 보기의 원본 해상도 그림(확대하면 단계 L 블록으로 보임).
- 일괄 처리(Phase 7), 부분 영역(Phase 6)의 색 방식 배 면적비.

틀만 둠:
- 5.8 '색공간 범위로 고르기' 접힌 설명.
- 레시피 형식의 `segmentation.kind` 에 앞으로 `"color_range"` 를 더할 자리(1.2 의 kind 확인을 한 함수로 두어 나중에 한 줄로 넓힐 수 있게). 지금은 받지 않습니다.

---

## 8. 바꾼 것과 까닭(BRIEF 와 다른 점)

| # | BRIEF | 이 설계 | 까닭 |
|---|---|---|---|
| D1 | P5-4: 보관본마다 범주 라벨을 '물체 안 픽셀만, 밖은 0'으로 압축 | **(고침 1판에서 D10 으로 바뀜. 아래는 1판 기록)** 원본 크기 범주 지도 **전체**(물체 밖 포함)를 uint8 로 압축(2.4.1). 화면 겹쳐 보기는 BRIEF 대로 물체 안만 칠함 | P5-6 이 'qa.py 해석-2 그대로'라 했는데 해석-2 는 물체 밖 픽셀도 칠하는 불투명 분류 지도입니다. 물체 안만 남기면 QA 그림이 바뀝니다. 크기는 14000×9900 에서 4.5 MB [돌려 봄]라 감당할 만합니다. 또 `pack_labels` 대신 `pack_categories`(uint8 로 풂)를 새로 둡니다(라벨과 함께 풀 때 int32 554 MB 를 아끼려고). |
| D2 | P5-4: 새 엔드포인트가 화면 크기 그림을 '돌려준다'(요청 때 만듦으로 읽힘) | 분석이 끝날 때 PNG 를 미리 만들어 보관본에 두고 엔드포인트는 그 바이트를 돌려줌(2.4.2, 3.6) | 요청 때 만들려면 원본 크기 라벨(int32)과 범주 지도를 다시 풀어야 해서 R-05(풀린 라벨을 들고 있지 않음) 취지에 어긋나고 느립니다. 분석 때는 라벨이 이미 메모리에 있어 0.35 초면 됩니다 [돌려 봄]. 크기 상한은 '뷰어의 가장 큰 축소 단계'를 '가로·세로 2048 이하인 첫 피라미드 단계'로 구체화했습니다(9장 질문 2). |
| D3 | P5-2: 사진 쪽 상태 꼴에 새 키를 더함 | 엄격 키 시험이 지키는 맨 위 키는 범주·평균 색이 없는 결과에서 그대로 두고, 새 정보는 `settings` 안, 범주가 있는 결과의 맨 위, `/api/state` 맨 위에만 둠(2.5) | `tests/unit/test_app_sg_api.py` 가 info·result·row·summary·edit·export 의 키 집합을 정확히 견줍니다(BRIEF 의 '새 키만 더함'을 그대로 하면 이 시험이 깨지고, BRIEF P5-7 은 기존 시험을 고치지 말라고 함). |
| D4 | P5-3: 스포이트를 사진 위에서 | viewer 에 새 메서드·create 옵션을 두지 않고 'points' 모드와 onPoint 를 다시 쓰며, 겹쳐 보기·표본 점은 `setOptions` 의 새 키로 넘김(5.4) | `test_app_static_ui.py` 가 viewer 약속(메서드·옵션 이름 집합)을 정확히 견줍니다. |
| D5 | P5-5: 열 자리 '무게중심Y 뒤, SG 앞' | 그대로. 다만 종자 색 비율(엔진 '종자')에도 SG 여섯 열이 나옴. SPEC 9장 표의 색 레시피 '계측: 면적'처럼 열을 줄이지 않고 모든 형태 열을 냄 | SG 열은 엔진 레시피가 '종자'이면 나오는 지금 규칙(CLAUDE.md '종자 레시피에서만 내고 맨 끝 여섯 열')을 따른 것입니다. 열을 레시피마다 줄이면 '레시피가 섞일 때 같은 열' 규칙과 비트 불변 확인이 복잡해집니다. |
| D6 | 완료 기준: C02 fixture(황화 12.96 %, 괴사 6.31 %) | 합성 장면 ㄱ(정답 잎 A 13.8207/4.9212 %, 잎 B 10.7168/2.4149 %)과 ㄴ 으로 확인(6.1) | fixture 폴더가 저장소에 없고 만들 수 없습니다(편집 차단). BRIEF 가 이미 대체를 정했고, 정답 값이 C02 와 다른 것은 장면이 다르기 때문입니다. |
| D7 | P5-2: 레시피를 바꾸면 '지금 보는 사진을 새 레시피 기본 설정으로 다시 분석' | 분석했던 사진만 다시 분석하고(분석할 수 있을 때), 분석하지 않은 사진은 설정만 바꿈. 분석 전 사진 모두가 새 레시피를 따라감(3.1) | '다시 분석'은 분석한 적이 있는 사진의 말입니다. 분석 전 사진을 레시피만 바꿨다고 분석하면 지금 흐름([분석]을 누름)과 달라집니다. 또 BRIEF '모든 새 분석 요청이 쓰는 레시피'를 지키려면 분석 전 사진이 지금 레시피를 따라가야 합니다. |
| D8 | P5-3: '표본색 바꾸기'를 분석 요청에 실을지 따로 둘지 정함 | 따로 둠(3.0) | 3.0 의 네 까닭. |
| D10 | P5-4 '서버는 분석 보관본마다 범주 라벨을 압축해 둡니다', P5-6 '범주 라벨은 내보낼 때 사진마다 압축본에서 풀어 쓰고 버립니다' | 보관본에 범주 지도를 두지 않고, 내보낼 때 원본에서 `classify_by_samples` 로 다시 세어 쓰고 버림. 다시 센 값이 분석 때와 같은지(범주 이름, 물체마다 counts·excluded_px) 확인하고 다르면 내보내기를 멈춤(2.4.1, 4.6) [고침 C-11] | 보관본은 사진마다 10개까지 쌓이는데 범주 지도 압축본은 14000×9900 에서 2.4~4.5 MB 입니다(비판자·1판 측정). 내보내기는 이미 원본을 다시 읽고 SHA-256 을 확인하므로 같은 영상이고, 분류가 결정적임을 확인했습니다(14000×9900 에서 같음, 다시 세기 1.85 s + 확인 1.17 s [돌려 봄]). 메모리 원칙(R-05)도 그대로 지킵니다. D1 의 '물체 밖 포함' 문제(QA 해석-2)는 다시 세면 저절로 풀립니다. |
| D11 | P5-3 '지금 표본색'은 '그 레시피 사진에서의 되돌리기·다시 하기'를 따름 | kind 가 '표본색 바꾸기'인 기록 항목의 되돌리기·다시 하기만 따름. 분석 전 상태로 가는 다른 항목은 samples 를 지금 표본색으로 둠(2.3) [고침 C-04, C-05] | 축척·분석·물체 빼기 되돌리기까지 따르면 다른 사진에서 새로 찍은 지금 표본색이 옛 값으로 돌아가고 분석 전 사진 전부에 퍼집니다(사용수칙의 '되돌리기는 사진 단위'를 넓힘). |
| D12 | P5-3 '위치는 결과 폴더(results_dir)와 같은 상위의 `내 레시피` 폴더' | 저장소 뿌리의 `내 레시피`(`DEFAULT_MY_RECIPES_DIR`)를 기본으로 하고 시작 인자 `--my-recipes` 로 바꿀 수 있음. Session 을 직접 만들 때 기본은 내 레시피 없음(2.6) [고침 C-15] | `--results D:\결과` 처럼 주면 결과 폴더의 상위가 드라이브 뿌리가 됩니다. 기본 실행(결과 = 저장소/results)에서는 BRIEF 와 같은 자리(저장소/내 레시피)입니다. 시험이 저장소에 파일을 만들지 않게 인자를 둡니다. |
| D13 | P5-5 '범주 열을 넣는 것은 범주가 있는 사진이 한 장이라도 있을 때' | '범주가 있는 사진' = 색 범주 레시피(표본색)로 분석한 사진. 결과에 ratios 가 있어도 레시피가 색 열을 켜지 않으면 열을 넣지 않음(4.1) [고침 C-01] | 기존 시험 사례('흐린 정조|표본색', 종자 형태 레시피)가 표본색으로 분석해 ratios 를 가지는데 머리행이 그대로여야 합니다(test_export_sg.py 160행). |
| D9 | P5-3: [레시피로 저장] '같은 이름이면 덮어쓸지 묻습니다' | 묻되, 그 내 레시피를 열린 사진이 쓰고 있으면 덮어쓰지 않음(409 `recipe_in_use`) | 덮어쓰면 열린 사진의 레시피 id 가 가리키는 내용(엔진 레시피·범주)이 바뀌어 지난 분석과 어긋납니다. 보관본에 레시피 사본을 두어 지난 분석은 지키지만, 분석 전 설정까지 지키려면 이렇게 막는 것이 가장 단순합니다. |

---

## 9. 열린 질문(추천안으로 정해 두었고, 바꾸면 알려 주십시오)

1. 진하기 기본 60 %(BRIEF 값). 표본색이 사진 색과 거의 같은 범주(예: 건전)는 겹쳐 보기에서 구분이 잘 안 됩니다. 추천: 그대로 두고, 범례 칩과 진하기 조절로 봅니다. 대안은 '범주색 대신 대비색'인데 DESIGN 2.4('표본색 그대로')와 어긋납니다.
2. 겹쳐 보기 크기 상한 2048(가로·세로). 확대하면 블록이 보입니다(14000×9900 에서 원본 8 px 가 한 블록). 추천: 이번에는 그대로, 필요하면 다음 판에 타일 꼴로 원본 해상도를 냅니다.
3. 사용자가 뺀 물체에도 범주색을 칠할지. 추천: 칠함(겹쳐 보기는 분석 때 만들므로 빼기·되살리기 때마다 다시 만들지 않으려고). 뺀 물체는 윤곽이 회색 점선이라 구분됩니다. 프로그램이 뺀 물체(가장자리·작음)는 최종 라벨에 없으므로 칠하지 않습니다. 이 범위를 범례 아래 글로 알립니다(5.1·5.7, [고침 C-16]). QA 그림은 지금처럼 해석-2 대로 사진 전체의 분류를 칠합니다(지금 qa.py 동작 그대로).
4. 상한: 범주 12개(배경 포함), 범주마다 표본 50개, 범주 이름 20자, 레시피 이름 40자 [어림]. 추천: 그대로.
5. 키보드만으로 표본 찍기는 후순위로 미뤘습니다(7장). 접근성 요구가 있으면 다음 판에 넣습니다.
6. 내 레시피에 수동 임계값(manual value)을 저장할 자리가 형식에 없습니다. 추천: 이번에는 저장하지 않고(방법만 저장), 형식을 넓히지 않습니다.
7. 레시피를 바꿀 때 분석 전 사진의 기록에서 '표본색 바꾸기'·'레시피 바꾸기' 줄을 지웁니다(3.1 의 2번). 되돌리기로 옛 레시피 설정이 살아나지 않게 하려는 것입니다. 추천: 그대로(그 표본색은 레시피별 '지금 표본색'에 남아 있어 레시피를 다시 고르면 돌아옴).
8. (고침 1판에서 일부 풀림) `cv2.imencode` 로 14000×9900 겹쳐 보기를 만드는 데 0.160 s, 297 KB [돌려 봄]. 앱 경로(세션의 분석 작업 안)에서의 시간 증가와 최대 메모리는 구현 뒤 다시 잽니다(못 재면 못 쟀다고 보고).
9. (새로) 내보낼 때 다시 센 범주가 분석 때와 다르면(일어나지 않아야 함) 내보내기 전체를 멈춥니다(3.8 `category_mismatch`). 대안은 그 사진만 '빠진 사진'(left_out)으로 돌리는 것입니다. 추천: 멈춤(값을 바꾸거나 조용히 빼지 않는다는 원칙, 다른 원본 확인 실패 `source_changed` 와 같은 꼴).
10. (새로) 분석한 사진에서 표본을 찍은 뒤 [찍기 끝내기]를 누르지 않고 다른 사진으로 옮기면 그 사진은 '다시 분석 필요'로 남습니다(내보내기에서 빠진 사진). 추천: 그대로(저절로 분석하면 '분석 중 조작' 문제가 다시 생김). 표본색 칸 안내와 목록의 상태 표시로 알 수 있습니다.

---

## 부록 A. 설계 중 실행한 확인(모두 이 폴더 design/ 아래 스크립트, 코드 저장소는 고치지 않음)

1. `/tmp/claude-0/s/803465501770/scratchpad/p5/design/exp_leaf.py`(앞 단계): C02 장면 한 장, 깨끗한 판 차이 0, 번짐 판 차이 건전 +0.0377, 황화 −0.0081, 괴사 −0.0296 %p, 0.07~0.08 초, 경고 없음. 배경 가장 깊은 점이 (0.5, 0.5)로 나온 문제 발견 → 테두리 덧댐.
2. `.../design/exp_two_leaves.py`(장면 ㄱ): 출력
```
touch? False
leaf 1 area 216168 {'건전': 81.2581, '황화': 13.8207, '괴사': 4.9212}
leaf 2 area 175910 {'건전': 86.8683, '황화': 10.7168, '괴사': 2.4149}
degraded samples {'배경': [(245, 246, 240)], '건전': [(58, 132, 53)], '황화': [(215, 203, 72)], '괴사': [(111, 69, 41)]} objects 2 time 0.10 s warnings []
  obj 1 216126 {'건전': 81.2924, '황화': 13.8239, '괴사': 4.8837} bg_px 0
  obj 2 175876 {'건전': 86.9158, '황화': 10.6979, '괴사': 2.3863} bg_px 0
```
3. `.../design/exp_seed_color.py`(장면 ㄴ): 정답 22628 px 85.5224/14.4776, 22634 px 100/0, 22610 px 79.1950/20.8050. 번짐 판 결과 물체 3(1번 = 740 낟알), SG 있음, 차이 최대 0.0081 %p. (첫 배치는 낟알 둘이 붙어 물체 2가 되어 간격을 넓혔습니다.)
4. `.../design/exp_overlay.py`(14000×9900): `pyramid_shapes` = (14000, 9900), (7000, 4950), (3500, 2475), (1750, 1238), (875, 619), (438, 310); 420×940 → (420, 940), (210, 470). 범주 지도 zlib 1 압축 4.5 MB 0.58 초, 라벨 `pack_labels` 2.6 MB 1.22 초, 겹쳐 보기(L = 3, 1750×1238) 만들기 + PNG 0.35 초 147 KB, 이 스크립트 전체 최대 RSS 1815 MB(시험용 배열 여럿을 함께 든 값이라 앱 메모리가 아님).

고침 1판에서 더 돌린 것(모두 `/tmp/claude-0/s/803465501770/scratchpad/p5/design/` 아래, 코드 저장소는 고치지 않음, 파이썬 `/home/user/.venv/bin/python`):
5. `exp_mem_samples.py <auto|samples|classify> <잎|종자>`(14000×9900 C02 열화 장면 타일, 경로마다 프로세스를 따로 띄움. 큰 임시 배열 없이 채워 바탕 RSS 498 MB):
```
mode auto recipe 잎 shape (14000, 9900) time 6.87 s
maxrss before analysis MB 498 (rgb 397 MB 포함), peak MB 1324, (peak-before) B/px 6.25, peak B/px 10.02
objects 374
mode samples recipe 잎 shape (14000, 9900) time 15.80 s
maxrss before analysis MB 498 (rgb 397 MB 포함), peak MB 1456, (peak-before) B/px 7.25, peak B/px 11.02
objects 374 cat uint8 ratios True colors True
mode classify recipe 잎 shape (14000, 9900) time 1.58 s
maxrss before analysis MB 498 (rgb 397 MB 포함), peak MB 656, (peak-before) B/px 1.19, peak B/px 4.96
mode auto recipe 종자 shape (14000, 9900) time 9.86 s
maxrss before analysis MB 498 (rgb 397 MB 포함), peak MB 1324, (peak-before) B/px 6.25, peak B/px 10.02
objects 330
mode samples recipe 종자 shape (14000, 9900) time 19.56 s
maxrss before analysis MB 498 (rgb 397 MB 포함), peak MB 1456, (peak-before) B/px 7.25, peak B/px 11.02
objects 330 cat uint8 ratios True colors True
```
6. `exp_fix_checks.py`: `small determinism (420, 940, 3) True True True`(기본·workers=1 chunk_rows=37·입력 사본), `overlay level 3 (1750, 1238) cv2.imencode ok True KB 297 s 0.160`.
7. `exp_recount.py`(14000×9900, 잎, 표본색): `objects 374 reclassify s 1.85 category_ratios s 1.17 same map True same counts True`, `maxrss MB 1546`.
8. 코드 확인(실행 아님, grep·읽기): `session.py` 1254행 `request_analysis` 가 settings 를 새 dict 로 만듦(C-03 확인), 840행 열 때 기본 설정, 571행 `status()` 가 `mm_per_px` 만 봄, 1541·1804·1837행 `self.recipe["definition"]`(C-12 확인); `app.js` 의 `state.recipe` 9곳(C-06 표); `tests/unit/export_sg_scenes.py` 144행 `samples=T.PADDY_SAMPLES`, `test_export_sg.py` 160행 `assert header == old + sg`(C-01 확인); `pipeline.analyze_image` 설명 2181행 '`with_color` None 이면 samples 를 줬을 때만 냄'; `test_design_rules.py` 검사 규칙(C-02 확인); `tools/phase4_lib.js` `auditInPage`·`pixelAudit`(10.2 N-01); `.gitignore` 여섯 줄(C-15 확인); `app.css` 클래스 유무(C-14 확인); `test_app_static_ui.py` 655~672행 좁은 창 규칙 셋(5.9).

## 부록 B. 고칠 파일 목록(담당별)

[파이썬]
- `plantimg/recipes/__init__.py`(1.2, 1.3, 상수), 새 `seed_color.json`·`leaf_shape.json`·`leaf_lesion.json`
- `plantimg/app/engine.py`(1.4)
- `plantimg/app/viewer.py`(`encode_png_rgba`, 겹쳐 보기 단계 고르기 도움 함수)
- `plantimg/app/session.py`(2장, 3장 세션 쪽, TEXT 3.8. `request_analysis` 이어받기 2.2.1, `_follow_current_recipe`, `_engine_samples`, `recipe_meta`·`recipe_order`)
- `plantimg/app/server.py`(경로: `PUT /api/recipe`, `POST /api/recipes`, `POST /api/images/<id>/recipe`, `POST /api/images/<id>/samples`, `GET /api/images/<id>/category-overlay`)
- `plantimg/app/paths.py`(`DEFAULT_MY_RECIPES_DIR`), `plantimg/app/__main__.py`(`--my-recipes`) [고침 C-15]
- `plantimg/export.py`(4장: 항목 표지 `category_columns`·`color_columns`, 섞임 규칙, 다시 세기와 확인, `category_mismatch`), `plantimg/qa.py` 는 고치지 않음(지금 인자로 그림)
- `plantimg/app/store.py` 는 고치지 않음(1판의 `pack_categories` 를 뺌) [고침 C-11]
- `.gitignore`(`내 레시피/`)
- `tools/phase5_scenes.py`, 시험 6.2 ①~⑦
- 문서: docs/SPEC.md 11장 열 순서 글 옆에 D5·4.5 의 까닭, docs/DECISIONS.md 에 D1~D13(D1 은 D10 으로 바뀌었다고 적음), docs/DESIGN.md 8장 2번에 '표본색 칩(잰 색을 보이는 자료)도 제외, 소스에는 색 글자를 쓰지 않고 숫자에서 만듦' 한 줄, `00_README_작업요약.md` 타임라인(주 대화가 함)

[화면]
- `plantimg/app/static/index.html`(5.1), `app.js`(5.2~5.7, `colorFromRgb`, `photoRecipe`), `app.css`(5.9, 토큰만), `viewer.js`(5.4 `setOptions` 넓히기와 그리기)
- `tools/phase4_lib.js`(`auditInPage` 의 `data-measured-color` 배경 예외, `pixelAudit` 의 네모 목록, `measuredRects`) [10.2 N-01]
- `tools/phase5_color_e2e.js`, `tests/integration/test_app_color_e2e.py`, 시험 6.2 ⑧·⑨

둘이 맞출 자리 [약속]: 3장 요청·응답 꼴과 오류 code, 2.5 키, 4.3 열 key, 5.4 setOptions 키(`samplePoints[].color`), 6.1 `scene_truth.json` 꼴, 4.1 항목 표지.

## 부록 C. 사용자 메모리에서 쓴 것

고침 1판에서는 메모리 노트를 열지 않았고, 받은 색인 줄(디자인 기준 흑백 + 틸블루 하나, 방법을 스스로 찾기)만 참고했습니다. 설계와 어긋나는 것은 없었습니다. 아래는 1판 기록입니다.

읽기만 했습니다(쓰지 않음). `feedback_design_standard.md`(흑백 + 틸블루 #017F97 하나)는 5장 색 규칙과 같아 그대로 따랐습니다. `feedback_find_solution_yourself.md`(방법을 사용자에게 묻지 말고 스스로 찾기)에 따라 열린 질문은 모두 추천안을 정해 두었습니다.

---

## 10. 비판 처리(고침 1판)

비판 묶음(C-01~C-16)마다 받아들였는지(어떻게, 어디를 고쳤는지) 거절했는지(까닭)를 적습니다. 고친 자리는 본문의 `[고침 C-xx]` 표시로 찾을 수 있습니다. 코드는 고치지 않았고 전체 시험·브라우저 시험은 돌리지 않았습니다(설계 단계). 실행해 확인한 값은 부록 A 5~8 입니다.

### 10.1 지적별 처리

| id | 처리 | 어떻게(고친 자리) |
|---|---|---|
| C-01 (high) | 받아들임 | 열을 결과 값으로 짐작하지 않고 사진 항목의 표지 `category_columns`·`color_columns` 로 명시적으로 켭니다. 세션이 보관본 레시피(kind 'samples' / with_color)로 표지를 붙이고, 종자 형태는 키를 넣지 않습니다(4.1, 4.2, 3.5, 8장 D13). 비판의 전제(export_sg_scenes 144행 `samples=T.PADDY_SAMPLES`, test_export_sg 160행 `header == old + sg`, analyze_image 의 with_color 기본값)를 코드에서 확인했습니다. 새 시험 6.2 ⑥-ㄴ(표지 없는 표본색 결과 = ratios·colors 를 None 으로 바꾼 결과와 파일이 같음, 1판 규칙이면 실패)과 ③-ㄹ(세션의 표지)을 더했습니다. |
| C-02 (high) | 받아들임 | 5장 머리에 '잰 색을 화면에 쓰는 방법'을 약속으로 두었습니다: 소스에 `rgb(`·`#RRGGBB` 글자 없음, 색 글은 `colorFromRgb(r, g, b)` 하나로만, 칩은 HTML `style` 없이 JS 가 넣고 `data-measured-color` 표지, viewer 표본 점은 `samplePoints[].color` 글, 파이썬 겹쳐 보기는 `np.zeros` 팔레트(2.4.2), e2e 화소 비교는 숫자 배열(6.3). 근거(DESIGN 2.4·8장 2번)를 2.4.2·5장 머리에 한 줄씩 남겼습니다. 1판 ⑧ 의 색 검사는 기존 `test_design_rules.py` 가 지키므로 뺐고 남은 정적 확인만 ⑧ 에 두었습니다. 고치며 같은 뿌리의 문제(화면 감사 도구가 잰 색을 막음)를 더 찾아 10.2 N-01 로 처리했습니다. |
| C-03 (high) | 받아들임 | 2.2.1 에 설정을 만들고 바꾸는 모든 길(열기, 되살린 사진, 분석 요청, 기본값 쓰기, 방법 확인, 설정 확인, 축척, 폴더 적용, 분석 끝, 되돌리기, 레시피·표본색 요청, 맞추기, status, 스냅숏, 보관본)을 줄 번호와 함께 표로 적고 규칙을 '새로 만드는 곳은 `default_settings` 하나, 나머지는 깊은 사본 위에 덮어쓰기'로 정했습니다. `request_analysis` 가 지금 새 dict 를 만든다는 것을 코드(1254행)에서 확인했습니다. 시험 ③-ㄱ ⓐ~ⓔ(분석 → 되돌리기 → 다시 하기 뒤에도 남음 포함)를 더했습니다. |
| C-04 (medium) | 받아들임 | 지금 표본색은 kind `"samples"` 항목의 되돌리기·다시 하기로만 바뀌고, 다른 되돌리기에서는 바뀌지도 맞추기를 하지도 않습니다(2.3, 2.7, 8장 D11). 시험 ⓕ(A 표본 찍기 → B 축척 되돌리기 → 그대로)와 ⓘ 를 더했습니다. |
| C-05 (medium) | 받아들임(두 방안 가운데 둘째) | 스냅숏 속 samples 를 고치는 방안은 '분석 전 사진에서 표본색 바꾸기를 되돌려도 아무것도 안 바뀌는' 혼란이 생겨 고르지 않았습니다. 대신 되살리기 규칙 하나: 분석 전 상태로 가는 '표본색 바꾸기' 아닌 항목은 samples 를 지금 표본색 사본으로 둡니다(2.3). 그래서 '분석 전 사진의 표본색은 늘 지금 표본색'이 기록과 어긋나지 않습니다. 시험 ⓖ 를 더했습니다. |
| C-06 (medium) | 받아들임 | `state.recipe` 9곳을 줄 번호와 함께 표로 적고, 사진에 관한 것(정의 단추, 기본값 쓰기 바탕, 까락·지경 한계·보임, 기본값 쓰기의 method)은 새 함수 `photoRecipe()` 로 바꿨습니다(세션 이름 표시·처음 정의는 그대로). 레시피를 바꿀 때 '기다리는 설정 숫자 보내기 취소 → 보내지 않은 설정 지움 → 요청 → 새 레시피로 다시 그림' 순서를 정했습니다(5.3, 3.2). e2e 흐름 2-1(수동 값을 친 직후 레시피를 바꿔도 400 없음)을 더했습니다. 참고: 이 앱의 '덧그림 미리보기'는 따로 된 요청이 아니라 보내지 않은 설정(overlay)과 0.5초 뒤의 분석 요청입니다(app.js 3170행 `debounce('settings', …, () => startAnalysis(id))`). |
| C-07 (medium) | 받아들임(첫째 방안) | 표본색 요청은 언제나 분석 작업 없이 설정만 바꾸고 기록 한 줄을 남깁니다. 분석한 사진은 'stale' 이 되고, 다시 분석은 [찍기 끝내기](모든 범주에 표본이 있을 때 한 번)나 [분석]으로 합니다. 분석 중에는 표본색 요청이 409 busy 이고 [표본 찍기]가 잠깁니다(3.0, 3.3, 5.2). 작업이 없으므로 보관본도 쌓이지 않습니다. 시험 ③-ㄷ 과 e2e 3~6(찍는 동안 분석 요청 0번, 끝낼 때 1번)을 더했습니다. 사용수칙에 새 규칙은 필요 없습니다. |
| C-08 (medium) | 받아들임 | `self.recipes` 는 `load_recipe` 가 돌려준 순수 dict 만 들고, 화면용 키는 `recipe_meta`·`recipe_order` 로 나눴습니다. 보관본·내보내기·저장은 순수 dict 의 깊은 사본만 씁니다(2.1, 3.5, 3.7). ⑥ 지문에 분석조건.json 의 `recipe`(file 포함)를 넣었고, ③-ㅁ 을 더했습니다. |
| C-09 (medium) | 받아들임 | 생성자 레시피 규칙을 표로 정했습니다: 기본 id 면 그 자리를 바꿈, 목록에 없는 id 면 맨 앞(group '기본'), `user:` 로 시작하면 ValueError(2.1). 기존 `test_recipe_seed_shape.py`·`test_app_recipe_reset_e2e.py`(recipe_server) 등이 고치지 않고 통과해야 한다고 6.4 에 적고, ③-ㅂ 을 더했습니다. id 충돌을 '오류'로 하자는 제안은 기본 id 와 같은 경우에는 따르지 않았습니다(기존 시험 `dict(load_recipe(), engine_recipe="잎")` 이 id `seed_shape` 를 그대로 써서 오류로 하면 기존 시험이 깨짐). |
| C-10 (medium) | 받아들임 | '섞임'을 레시피 섞임(id 둘 이상), 색 범주 열 섞임(사진마다의 범주 이름 튜플이 다름), 평균색 열 섞임으로 정의하고, 평균색 빈칸 설명 줄·json `color_mixed` 를 더했습니다. 시트 3 공통 줄과 사진마다 줄의 차례를 번호 붙인 고정 목록으로 바꿔 '바로 뒤' 겹침을 없앴습니다(4.5). V-NUM-02 꼴 시험 ⑤-ㄴ(세 경우)을 더했습니다. |
| C-11 (medium) | 일부 받아들임 | (가) 측정: 표본색 경로의 엔진 최대 메모리를 14000×9900 에서 실제로 쟀습니다 — 11.02 B/px(1456 MB, 원본·import 포함), 자동 임계값 10.02 B/px. 지금 `MEMORY_BYTES_PER_PIXEL = 13` 안이라 상수는 바꾸지 않습니다. 세션 경로 전체는 구현 전이라 재지 못했고 구현 뒤 잽니다(4.6, 9장 8). (나) 범주 지도를 보관하지 않고 내보낼 때 다시 세는 방안을 골랐습니다(2.4.1, 4.6, 8장 D10). 14000×9900 에서 다시 센 지도와 비율이 분석 때와 같음을 확인했고(1.85 s + 확인 1.17 s), 같은지 확인해 다르면 멈추는 갈래를 넣었습니다. 그래서 보관본 총량 상한은 두지 않았습니다(범주 때문에 늘어나는 것은 PNG 297 KB 뿐). |
| C-12 (low) | 받아들임 | 정의 문구와 대체 정의는 사진 보관본의 레시피 사본에서 가져오고, 여러 사진의 규칙을 4.7 에 정했습니다(2.1 끝). 시험 ③-ㅅ 을 더했습니다. |
| C-13 (low) | 받아들임(범주 이름만) | 범주 이름 첫 글자 `=`, `+`, `-`, `@` 를 막는 `category_name_start` 를 더했습니다(1.3, 3.8, 시험 ①·⑤-ㄷ). 레시피 이름에는 두지 않았습니다: CSV 에 쓰지 않고, xlsx 는 글자형 셀이며, 폴더 이름은 날짜가 앞에 붙기 때문입니다(1.3). |
| C-14 (low) | 받아들임 | app.css 의 클래스 유무를 확인해 5.9 에 '다시 쓰는 것'과 '새로 만드는 것(토큰만)'을 나눠 적었습니다. `.select-input` 대신 `.text-input`, `.btn-icon-text` 대신 `.btn.btn-quiet`. `#sidebar-recipe` 를 가리키는 곳(app.js 935, index.html 66, app.css 563. 시험·도구에는 없음)과 가까운 기존 시험(도구 막대 `.recipe-name` 규칙 셋)을 5.1 에 적었습니다. e2e 흐름 14(1100 px)를 더했습니다. 새 `@media` 를 만들지 않는다는 제약(기존 시험이 셋으로 셈)도 적었습니다. |
| C-15 (low) | 받아들임 | PUT /api/recipe 2단계에서 되돌리기·다시 하기 두 기록을 함께 다루고, 분석한 상태의 스냅숏은 고치지 않는다고 정했습니다(3.1). `.gitignore` 에 `내 레시피/` 를 부록 B 에 넣었습니다. 폴더는 저장소 뿌리 기본 + `--my-recipes` 인자, Session 기본은 내 레시피 없음으로 바꿨습니다(2.6, 8장 D12). '앱 데이터 폴더'(예: %APPDATA%)는 고르지 않았습니다: 쓰는 사람이 탐색기로 찾아 지우거나 옮기기 어렵고, 기본 실행에서는 BRIEF 와 같은 자리(저장소/내 레시피)를 지키기 위해서입니다. |
| C-16 (low) | 받아들임 | 평균색·비율의 화소 집합을 '면적 열을 센 픽셀(최종 라벨, 구멍 메우기를 켜면 메운 구멍 포함)'로 정의하고 열 정의·공통 줄 '평균 색 화소'·json 에 남겼습니다(4.4, 4.5). 겹쳐 보기 범위는 범례 아래 글로 알립니다(5.1, 5.7, 9장 3). 비판의 서술 하나를 바로잡습니다: 화면 겹쳐 보기는 최종 라벨 안만 칠하므로 프로그램이 뺀 가장자리 물체(라벨에 없음)는 칠하지 **않고** 사용자가 뺀 물체는 칠합니다. 사진 전체(물체 밖·자동 제외 자리 포함)를 칠하는 것은 QA 그림(qa.py 해석-2)입니다. |

### 10.2 고치며 설계자가 새로 찾은 것

| 번호 | 무엇 | 처리 |
|---|---|---|
| N-01 | `tools/phase4_lib.js` 의 `auditInPage`(designAudit)는 `#photo-view` 밖 모든 보이는 요소의 색이 토큰인지 보고, `pixelAudit` 는 사진 칸 밖 캡처의 색상각을 봅니다. 범례(`#photo-stage` 안이지만 `#photo-view` 밖)와 표본색 칸의 칩은 잰 색이라 그대로면 e2e 감사가 실패합니다. 1판은 이것을 다루지 않았습니다. | `data-measured-color` 요소의 배경색 하나만 감사에서 빼고, `pixelAudit` 가 네모 목록을 받게 넓힘(5장 머리, 부록 B). 예외가 좁은지 보는 시험 ⑨. |
| N-02 | 목록에서 뺐다 다시 연 사진(`_removed`)은 간직한 설정을 그대로 되살리므로, 분석 전 사진이 지금 레시피와 다른 레시피를 들 수 있었습니다(C-03 표를 만들며 찾음). | 되살릴 때 `_follow_current_recipe` 를 부름(2.2.1). |
| N-03 | 1판 3.1 의 2번은 '남은 항목의 스냅숏 settings 를 새 설정으로' 바꾸는데, 분석한 상태를 가리키는 스냅숏까지 바꾸면 보관본과 설정이 어긋나 다시 하기 뒤 상태가 틀립니다. | 분석 전 상태 스냅숏만 바꿈(3.1). |
| N-04 | 기본 `my_recipes_dir` 가 저장소 쪽이면 Session 을 직접 만드는 단위 시험이 개발 PC 의 '내 레시피' 를 읽고, e2e 가 저장소에 파일을 씁니다. | Session 기본은 내 레시피 없음, 앱은 `--my-recipes` 로 넘김, e2e 는 임시 폴더(2.6, 6.3). |
| N-05 | `test_app_static_ui.py` 가 좁은 창 `@media (max-width)` 규칙을 정확히 셋으로 셉니다. | 새 `@media` 를 만들지 않는다고 5.9 에 적음. |
| N-06 | 1판 e2e 흐름은 [분석] 뒤에 Ctrl+Z 를 누르는 순서가 아니었지만, C-07 로 [찍기 끝내기]가 분석을 부르게 되면서 Ctrl+Z 가 분석을 되돌릴 수 있게 됐습니다. | 흐름을 '찍기 → Ctrl+Z/Ctrl+Y → [찍기 끝내기]' 순서로 고정(6.3 3~6). |

### 10.3 확인하지 못한 것

- 세션 경로(분석 작업 안의 겹쳐 보기·라벨 압축 포함)와 내보내기 한 장의 최대 메모리: 구현 전이라 재지 못했습니다(4.6). 엔진만의 값은 쟀습니다.
- 실제 사진(범주 비율이 다른 사진)에서의 겹쳐 보기 PNG 크기: 합성 타일 장면으로만 쟀습니다(297 KB).
- 전체 시험·브라우저 시험: 이번 단계는 설계만 고쳐 돌리지 않았습니다.

## 11. 구현 중 바꾼 것(파이썬 구현자, 2026-12-20) — 화면 구현자가 먼저 읽을 것

API 꼴(경로·몸통·응답 키·오류 code·글)은 3장 그대로입니다. 아래는 설계와 다르게 했거나 설계가 정하지 않은 자리를 정한 것입니다.

| # | 자리 | 설계 | 구현 | 까닭 |
|---|---|---|---|---|
| I-01 | 6.1 장면 PNG 의 600 dpi | `write_image(path, rgb, dpi=600)` | `write_image(path, rgb)` 뒤 `tools/phase3_qa.py` 의 `_add_png_dpi(path, 600)`(phase4_scenes 와 같은 방법) | `plantimg.api.write_image` 의 `dpi` 인자는 TIFF 만 받고 PNG 면 `ImageWriteError` 를 냅니다(돌려 봄). |
| I-02 | 3.3·3.2·2.5 의 `missing`·`samples_missing` | 3.2 응답 예에는 `["건전", "황화", "괴사"]`(배경 없음) | 점이 없는 **모든** 범주(배경 포함, 범주 순서). 처음 고른 잎 변색·병반이면 `["배경", "건전", "황화", "괴사"]` | 배경도 표본이 있어야 분류가 됩니다(3.4 '점이 하나도 없는 범주가 하나라도 있으면', 5.2 찍기 차례가 '배경' 부터). 3.2 의 예가 빠뜨린 것으로 봤습니다. 화면의 '표본 없음' 표시·찍기 차례는 이 목록을 그대로 쓰면 됩니다. |
| I-03 | 3.3 응답 `status` | 예에 `"new"` | 지금 쓰는 말 그대로(`"ready"`·`"analyzed"`·`"stale"` 등, `ImageState.status()`) | 새 상태 이름을 만들지 않았습니다. |
| I-04 | 3.3 바뀐 것이 없는 표본색 요청 | 정하지 않음 | 200 으로 답하되 기록을 넣지 않고 `version` 도 그대로(예: 같은 이름으로 `rename_category`). `current_samples` 맞추기는 함 | 빈 '표본색 바꾸기' 줄이 되돌리기 기록에 쌓이지 않게. |
| I-05 | 3.3 `remove_point` 의 `index` | '정수가 아니면 unknown_sample' | 불리언·실수(`1.0` 포함)·글자·음수·범위 밖 모두 400 `unknown_sample` | JSON 의 `1.0` 도 정수가 아닌 값으로 봄. |
| I-06 | 1.3 레시피 이름 | (앞뒤 빈칸 규칙은 범주 이름만 3.3 에 '지운 뒤') | 레시피 이름은 빈칸을 지우지 않고 그대로 검사합니다. 끝 빈칸은 `recipe_name_chars` | 파일 이름이 되므로 받은 글자 그대로 판정(1.3 의 Windows 규칙). 범주 이름은 3.3 대로 앞뒤 빈칸을 지운 뒤 검사합니다. |
| I-07 | 3.1·3.2 응답 상태 코드 | 3.1: '3번에서 작업을 넣었으면 202' | `Session.set_recipe`·`set_image_recipe` 가 `(본문, 상태)` 를 돌려주고 서버가 그 상태(200/202)로 답합니다 | 같은 요청이 200 과 202 둘 다 될 수 있어서. |
| I-08 | 3.6 겹쳐 보기에 `analysis` 인자가 없음 | 정하지 않음 | 404 `no_overlay` | 보관본을 고를 수 없으므로. |
| I-09 | 2.1 생성자 레시피에 `id` 가 없음 | 정하지 않음 | id `"session"`(`SESSION_RECIPE_ID`)으로 목록 맨 앞에 넣음(목록에 없는 id 와 같은 규칙) | 지금 이렇게 부르는 코드는 없음. 막지 않고 받기로 함. |
| I-10 | 3.7 지금 레시피를 같은 이름으로 덮어쓰기 | 정하지 않음(쓰는 사진이 있으면 409 `recipe_in_use` 만 정함) | 쓰는 사진이 없어 덮어쓰기가 되면 세션 지금 레시피(`self.recipe`·`engine_recipe`)도 새 파일의 dict 로 바꿉니다(id 그대로) | 옛 dict 를 붙들고 있으면 새로 여는 사진이 덮어쓰기 전 내용으로 설정을 만듭니다. 시험 ④ `test_지금_레시피를_덮어쓰면_지금_레시피도_새_파일`. |
| I-11 | 3.7 대소문자만 다른 옛 파일 | '대소문자 무시로 recipe_exists' | 덮어쓰기(`overwrite: true`)면 대소문자만 다른 옛 파일을 지우고 옛 `user:<옛 이름>` 을 목록에서 뺀 뒤 새 이름으로 넣습니다 | Windows 밖에서 두 파일이 함께 남지 않게. |
| I-12 | 2.6 '내 레시피' 폴더 읽기 | `*.json` | `*.json` 만 읽고 다른 파일(예: `메모.txt`)은 보지도 알리지도 않습니다. 읽지 못한 `.json` 만 `recipes_skipped` | — |
| I-13 | 3.5 섞인 내보내기의 이름 | `"여러 레시피"` | 상수 `MIXED_RECIPES_NAME` 은 `plantimg/export.py` 에 두고 `plantimg.app.engine` 이 다시 내보냅니다(세션은 `engine.MIXED_RECIPES_NAME`) | 시트 3·json 글과 한 곳에. |
| I-14 | 1.4 engine.py 에 더한 이름 | 1.4 목록 | 1.4 목록에 더해 `MIXED_RECIPES_NAME`, `category_ratios`, `classify_by_samples` | 세션·시험이 엔진 경계 한 곳으로 부르게. |
| I-15 | 6.2 시험 도움 파일 | 정하지 않음 | `tests/unit/p5_helpers.py`(장면·손님·엔진 직접 부르기 도움, 시험 파일 아님), `tests/unit/export_p5_scenes.py`(⑥ 지문 도구), `tests/unit/data/export_p5_base.json`(1bf70fc 바탕 트리에서 만든 지문 9건) | ③·④·⑤·② 가 같은 장면·항목 꼴을 씀. |
| I-16 | 6.2 ④ '권한 0o500 폴더' | 0o500 폴더에서 500 | 시험 환경이 root 라 권한으로는 쓰기가 막히지 않습니다. 그래서 (가) `os.replace` 를 실패시켜 500·남은 파일 없음, (나) 다시 읽기를 실패시켜 파일을 지우고 500, (다) 폴더 자리가 파일이면 500 으로 확인하고, 0o500 갈래는 root 가 아닐 때만 500 을 확인합니다 | root 에서 0o500 은 효과가 없음(돌려 봄). |

### 11.1 화면 구현자가 알아 둘 것

- 표본이 없는 범주 목록(`missing`, `settings.samples_missing`)에는 **배경도 들어갑니다**(I-02). 처음 고른 표본색 레시피의 찍기 차례는 '배경' 부터입니다(5.2 와 같음).
- 표본색 요청 응답의 `status` 는 기존 낱말(`ready`·`analyzed`·`stale` …)입니다(I-03).
- 바뀐 것이 없는 표본색 요청은 판 번호가 그대로입니다(I-04). 화면은 응답의 `version` 을 그대로 쓰면 됩니다.
- `PUT /api/recipe`·`POST /api/images/<id>/recipe` 는 작업을 넣으면 202(본문 `job_id` 또는 `image.job_id`), 아니면 200 입니다(I-07).

### 11.2 구현 뒤 잰 값(세션 경로, 4.6·10.3 의 '재지 못한 것')

같은 컴퓨터(4코어, 15 GB)에서 잎 장면 ㄱ(번짐 판)을 타일로 이은 9900×14000(세로×가로) PNG, 600 dpi, 잎 변색·병반, 네 점, 물체 345. 스크립트 `/tmp/claude-0/s/803465501770/scratchpad/p5/py/mem/run.py`(Flask 손님으로 열기 → 준비 → 표본 넷 → 분석 → 겹쳐 보기 → 내보내기, 한 프로세스의 `ru_maxrss`):

| 단계 | 시간 | 그때까지의 최대 RSS |
|---|---|---|
| 열기 + 준비(원본·피라미드) | 4.7 s | 1157 MB |
| 분석(엔진 + 겹쳐 보기 PNG + 라벨 압축) | 25.4 s | 1593 MB(11.5 B/px) |
| 겹쳐 보기 PNG | — | 241,539 바이트, 단계 3(1750×1238) |
| 내보내기(다시 세기·확인·QA 포함) | 16.9 s | 2023 MB(15.3 B/px, 프로세스 전체. 지금 보는 사진이라 원본·피라미드가 캐시에 있음) |

- 분석까지의 최대(11.5 B/px)는 `MEMORY_BYTES_PER_PIXEL = 13` 안이라 상수는 바꾸지 않았습니다.
- 내보내기 때의 프로세스 최대(15.3 B/px)는 13 을 넘습니다. 다만 이 상수는 '분석 전 메모리 주의' 문턱입니다. 같은 사진을 종자 형태(자동 임계값)로 내보낼 때의 값은 이번에 재지 않아 Phase 5 가 늘린 몫은 따로 가르지 못했습니다(어림: 다시 센 범주 지도 uint8 139 MB + 분류 임시).

---

## 12. 검증 재수정(재수정자, 2026-12-20) — 검증 지적 V5N-01·V5N-02·UI-01~UI-10

원본(고치기 전)은 `/tmp/claude-0/s/803465501770/scratchpad/p5/backup_fix/` 에 있습니다(이 문서, 고친 코드 파일, 사용수칙.txt).
지적마다 먼저 실패하는 시험을 넣어 실패를 본 뒤 고쳤습니다. 브라우저 쪽은 새 흐름 시험
`tests/integration/test_app_color_refix.py` + `tools/phase5_refix_e2e.js`(밝은 화면, 1440 × 900, 1100·1920 폭도 봄)가 지킵니다.
고치기 전 흐름은 3번 걸음(분석 거절) 뒤 [표본 찍기]가 잠겨 30 초 뒤 멈췄습니다(UI-01 재현: `busy []` 인데
`pickDisabled true`, `recipeLocked 'true'`, 범주 단추 넷 모두 disabled. 보고 `p5/refix3/before/refix_report.json`).

### 12.1 서버(파이썬)

| id | 바꾼 것 | 자리 |
|---|---|---|
| V5N-01 | 분석 조건 '배경이 아닌 범주 1개 이상'(BRIEF P5-3)을 서버가 봅니다. 배경 범주만 남은 표본색이면 분석 요청은 400 `no_category`("배경이 아닌 범주가 없어 분석하지 않았습니다." / "[범주 더하기]로 잴 범주를 하나 이상 더해 주십시오.", 몸통 `missing` 은 그대로), `_can_analyze` 도 거짓이라 레시피 바꾸기·사진 레시피 바꾸기가 분석을 넣지 않습니다. [레시피로 저장]은 파일을 쓰기 전에 400 `recipe_no_category`("배경이 아닌 범주가 없어 레시피로 저장하지 않았습니다." / 같은 권고). 전에는 0행 결과·0행 내보내기와 500 `recipe_save_failed`('폴더에 쓸 수 있는지 확인') 였습니다. 범주 지우기 자체는 막지 않습니다(기존 기능을 줄이지 않음). 확인 순서: no_category 를 samples_missing 보다 먼저 봅니다. | `session.py` `_no_category`, `request_analysis`, `_can_analyze`, `save_recipe`, TEXT 두 줄 |
| V5N-02 | 시트 3 사진마다 '색 범주 열 값' 줄: 모든 범주가 있으면 '있음', 하나도 없으면 '없음(이 사진의 행과 영상별 요약의 색 범주 칸은 빈칸)', **일부만 있으면** '일부: 건전, 황화, 괴사(이 사진에 없는 범주의 칸은 빈칸)'(열 순서 = 합집합 순서). 빈칸 사진 목록(`cat_blank`, 공통 줄 '색 범주 열 빈칸인 사진', json `category_mixed`)은 집합으로 견줍니다: 범주 순서만 다른 사진들은 빈칸이 없으므로 섞임 줄을 내지 않습니다. 수치는 바뀌지 않습니다. | `export.py` `CATEGORY_PER_IMAGE_SOME`, `_category_per_image`, `_color_mode` |
| UI-10(서버) | Windows 예약 이름(CON PRN AUX NUL COM1~9 LPT1~9, 확장자가 붙어도)을 `recipe_name_chars` 에서 떼어 `recipe_name_reserved`("'CON'은(는) Windows가 쓰는 이름이라 파일 이름으로 쓸 수 없습니다." / "다른 이름을 넣어 주십시오.")로 알립니다. 글자 규칙(끝 '.'·빈칸 등)을 먼저 봅니다('con.' 은 그대로 chars). | `recipes/__init__.py` `recipe_name_problem`, `session.py` TEXT·`save_recipe` |

1.3 의 이름 규칙 표에 4번째 code `recipe_name_reserved` 가 더해진 것으로 읽어 주십시오. 3.8 오류 글 표에 `no_category`·`recipe_no_category`·`recipe_name_reserved` 세 줄이 더해졌습니다.

### 12.2 화면(app.js·app.css·index.html)

| id | 바꾼 것 |
|---|---|
| UI-01 | `busyEnd` 가 레시피 목록·표본색 칸·레시피 저장의 잠금 조건이 되는 일(`analyze-request`·`recipe-change`·`samples`·`recipe-save`)이 끝나면 `renderRecipeList`·`renderRecipeMismatch`·`renderSamples`·`renderRecipeSave` 를 다시 부릅니다. 오류 갈래의 `renderAll` 이 `finally` 의 `busyEnd` 보다 먼저 불려 잠긴 채 남던 것을 고쳤습니다. |
| UI-02 | '마지막 내보내기' 칸에 `#export-recipes`("레시피별: 잎 변색·병반 1장 · 종자 형태 1장", 서버 `last_export.recipes` 순서 그대로)를 더하고, 알림 글 끝에도 같은 글을 붙입니다. 레시피가 하나면 보이지 않습니다. |
| UI-03 | 범례를 사진 위에 띄우지 않고 사진 칸 아래쪽 띠(`.category-legend` 왼쪽·오른쪽·아래 0, 위 선만)로 두고, 띠가 보이는 동안 `#photo-view` 의 높이를 `calc(100% - 띠 높이)` 로 줄입니다(`syncLegendSpace`, 범례에 ResizeObserver). viewer 는 크기가 바뀌면 맞춤 보기를 다시 셉니다. 정적 시험 규칙('style 로는 크기만')에 맞춰 `style.height` 만 씁니다. 5.1 의 '사진 왼쪽 아래에 겹칩니다'를 바꾼 것이며 범례는 여전히 사진 칸(`#photo-stage`) 안입니다. 잰 값(맞춤 보기): 1100·1440·1920 모두 사진·물체 상자와 겹친 넓이 0. |
| UI-04 | `setError` 가 서버 오류 code 를 적어 두고, 표본색 요청이 받아들여지면 그 사진의 `analyze` 오류 가운데 code 가 `samples_missing`·`no_category` 인 것을 지웁니다(`dropSamplesErrors`). 지금 모자란 범주는 표본색 칸의 글이 알립니다. |
| UI-05 | 표본이 모자란 '다시 분석 필요' 사진에서, 분석에 쓴 레시피(`result.settings.recipe`)와 지금 사진의 레시피가 다르면 '레시피가 바뀌어 다시 분석해야 합니다.', 같으면 예전 글 '표본색이 바뀌어 다시 분석해야 합니다.' |
| UI-06 | 범주 줄 단추 글 '지우기' → '범주 지우기', 표본 줄 단추 글 '지우기' → '표본 지우기'(aria-label 은 그대로). 범주 줄 단추 둘레를 `0 8px` 로 줄여 짧은 이름 범주는 한 줄에 들어갑니다(320 px 인스펙터). |
| UI-07 | 색 범주 비율 열이 있는 결과의 표에 `.is-compact`(머리글 두 줄: 이름 / 단위, 열 폭 76 px, 정의 열 84 px, 범주 열 `col-cat` 64 px, 번호 56 px)를 겁니다. 범주가 없는 표(종자 형태 등)는 그대로입니다. 잰 값: 1440 에서 scrollWidth 880 = clientWidth 880, 숨은 머리글 없음(전 1021/880, 셋 숨음). 1100 에서는 여전히 가로로 굴립니다(796/540, 범주 넷부터는 1440 에서도 굴림). |
| UI-08 | [색 범주] 단추가 보이는 동안(app.js 가 `#view-tools` 에 `has-categories`)만 사진 보기 도구 줄의 글 단추 둘레 `0 8px`, 구분선 여백 `0 4px`. 1100 px 에서 한 줄(높이 48 px, 전 77 px 두 줄). 처음에는 `@media (max-width: 1279.98px)` 로 했으나 기존 정적 시험(좁은 창 규칙은 셋)과 '종자 형태 화면은 바꾸지 않음'(P5-7)에 맞춰 클래스로 바꿨습니다. |
| UI-09 | 찍기 모드에서 앞 표본의 답을 기다리는 동안 누른 자리를 버리지 않고 줄(최대 20)에 세워, 앞 답을 받아들인 뒤(판 번호·다음 빈 범주가 정해진 뒤) 차례로 보냅니다. 사진을 옮기거나 찍기를 끝내거나 요청이 실패하면 남은 자리는 버립니다. 표본색 요청을 기다리는 동안의 Ctrl+Z·Ctrl+Y(단추 포함)는 미뤄 두었다가 답을 받은 뒤 한 번 합니다(실패하면 버림). 새 순서 장치가 아니라 같은 판 번호·작업 흐름에서 앞 요청이 끝난 뒤 다음 요청을 보내는 것입니다(P5-7). 사용수칙.txt (2)에 표본 찍기 두 줄을 더했습니다. 잰 값: 네 자리를 기다리지 않고 눌러 요청 4개·실패 0·범주마다 표본 1개, 바로 한 번 더 누르고 Ctrl+Z → samples 1·undo 1·실패 0·오류 글 없음. |
| UI-10(화면) | 저장 칸 맨 위에 `#recipe-save-note`: "지금 레시피 '종자 형태'를 바탕으로 저장합니다." + (표본색 레시피면) "지금 표본색도 함께 저장합니다." + 이 사진의 레시피가 같으면 "이 사진의 설정(분리 방식, 최소 면적 등)도 담습니다.", 다르면 "이 사진의 레시피 '잎 변색·병반'과 달라 이 사진의 설정은 담지 않습니다. '잎 변색·병반'으로 저장하려면 레시피 목록에서 먼저 골라 주십시오."(서버 save_recipe 의 규칙 그대로). 이름 칸의 `maxlength="40"` 을 뺐습니다: 붙여 넣은 긴 이름이 말없이 40자로 잘려 저장되던 것을 서버의 '40자까지' 글로 알립니다. |
| V5N-01(화면) | 배경이 아닌 범주가 없으면 표본색 칸에 "배경이 아닌 범주가 없습니다. [범주 더하기]로 잴 범주를 하나 이상 더해 주십시오."를 보이고, '모든 범주에 표본이 있습니다' 안내를 내지 않으며, [찍기 끝내기]가 분석을 부르지 않습니다. |

5.7 의 안내 글 표에 `samplesMissingRecipeStale`·`samplesNoCategory`·`pickQueued`·`historyDeferred`·`exportRecipes`·`recipeSaveBase`·`recipeSaveSamples`·`recipeSavePhoto`·`recipeSaveOther` 가 더해졌습니다(글은 app.js TEXT).

### 12.3 지적의 사실 확인에서 다르게 본 것

- UI-10 의 '80자 이름은 받아들여 245 바이트 파일 이름': 재현해 보니 화면 입력칸의 `maxlength="40"` 이 80자를 40자로 말없이 잘라 40자 이름(파일 이름 125 바이트, 검증의 `myrecipes/가…가.json` 도 40자)으로 저장한 것이었습니다. 서버는 41자를 400 `recipe_name_long` 으로 거절합니다(기존 시험). 245 바이트 파일은 재현되지 않았습니다. 고친 것은 '말없이 잘림'입니다.
- UI-07: 범주가 넷 이상이거나 창이 1440 보다 좁으면 표는 여전히 가로로 굴립니다(이번 고침은 기본 레시피 '잎 변색·병반'의 범주 셋을 1440 에 넣는 것).

### 12.4 고친 시험 기대값(Phase 5 에서 새로 쓴 시험만, 까닭)

- `tests/unit/test_export_categories.py` ⑤-ㄴ '나 범주 이름 하나 바꿈': 사진마다 '색 범주 열 값'이 '없음'이던 기대를 '일부: …'로(V5N-02 가 바로 이 기대를 틀렸다고 지적). 경우 '라 잎 변색·병반 + 종자 색 비율', '마 범주 순서만 다름' 을 더했습니다.
- `tests/unit/test_recipes_p5.py`·`tests/unit/test_app_recipe_save.py`: 'CON'·'con.txt'·'Lpt9' 의 기대 code 를 `recipe_name_chars` → `recipe_name_reserved`(UI-10).
- 1bf70fc 이전부터 있던 시험의 기대값은 고치지 않았습니다.

### 12.5 실행한 확인

- 전체 시험(`PLANTIMG_REQUIRE_BROWSER=1 … -m pytest -q -p no:cacheprovider -rs`, 파이썬 3.13): `3370 passed, 3 xfailed in 590.70s`, skipped 0. 기록 `p5/refix3/full.log`.
- 새 흐름 시험 `tests/integration/test_app_color_refix.py`: 고치기 전 19개 가운데 19개 실패(3번 걸음 뒤 멈춤), 고친 뒤 19 passed. 캡처 `p5/refix3/after/refix_shots/`.
- 검증자 재현 스크립트(`verify_num/repro_bgonly.py`, `repro_save_bgonly.py`): 분석 요청 400 `no_category`, 저장 400 `recipe_no_category`, 내보내기 폴더 없음.

## 13. 재확인 뒤 주 작업자 고침(2026-12-20) — 재확인 N1~N3, 완료 기준 대조

12장의 재수정을 고친 쪽과 다른 작업자가 독립으로 다시 확인했습니다(재확인). 지적 12건 가운데 10건은 '고쳐짐'이었습니다.
UI-07 은 '일부'였습니다: 1440 에서는 넘치지 않고, 1100 에서는 굴립니다. UI-10 의 '80자 → 245 바이트'는 재현되지 않았습니다.
재확인은 새 지적 셋(N1~N3)을 냈고, 주 작업자가 고쳤습니다. 원본(고치기 전)은 작업 폴더 `p5/backup_main/` 에 있습니다.

| id | 지적 | 고친 것 |
|---|---|---|
| N1 (중) | 좁은 꼴 표(UI-07 고침)가 고정 열 폭 76 px 와 말줄임 때문에 잰 값을 '…'로 잘랐습니다. 풍선 글도 없었습니다. px 단위의 둘레 '2051.7…', 4자리 mm² 면적, 주의 칸 '! El…'이 그 예입니다. | 좁은 꼴 표만 `table-layout: auto` 로 바꿨습니다. 열 폭 76·84·64 px 는 '가장 좁은 폭'이 되고, 숫자가 더 길면 그 열이 넓어집니다. 다 들어가지 않으면 표 칸이 가로로 굴러갑니다. 잰 값 칸은 말줄임하지 않습니다(`text-overflow: clip`). 주의 칸만 남는 폭을 차지하고 넘치면 말줄임하며, 전체 글을 풍선 글(`title`)에 둡니다(`buildRow`, `applyUserExcluded`). 범주가 없는 표(종자 형태)는 그대로입니다. |
| N2 (하) | [레시피로 저장] 설명에 '지금 표본색도 함께 저장합니다.'가 나오지 않았습니다. `/api/state` 의 `recipe` 에는 `kind` 가 없고 목록 항목에만 있기 때문입니다. | `recipeSaveNote` 가 목록 항목(`recipeById(state.recipeId)`)으로 표본색 레시피인지 가립니다. 서버 응답의 꼴은 바꾸지 않았습니다. |
| N3 (하) | 표본색 때문에 거절된 분석의 빨간 오류 글이 두 길에서 남았습니다. (가) [되돌리기]로 범주를 되살렸을 때. (나) 다시 분석이 시작되지 않는 레시피로 바꿨을 때(앞 레시피의 범주 이름이 적힌 채로). | (가) 되돌리기·다시 하기가 받아들여지면 그 사진의 `samples_missing`·`no_category` 분석 오류를 지웁니다. (나) 레시피 바꾸기의 답을 받으면(`adoptRecipeAnswer`) 같은 오류를 지웁니다. 지금 모자란 범주는 표본색 칸의 글이 알립니다. UI-04 와 같은 규칙입니다. |

**시험.** `tools/phase5_refix_e2e.js` 끝에 걸음 12~15 를 더하고, `tests/integration/test_app_color_refix.py` 에 시험 6개를 더했습니다.
- N2: 표본색 레시피의 저장 설명.
- N1: px 단위 1100·1440·1920 에서 잘린 잰 값 칸 0, 주의 칸은 풍선 글. 1440 에서 표가 넘치지 않음.
- N3: 되돌리기 뒤, 그리고 분석할 수 없는 레시피로 바꾼 뒤 거절 오류 없음.

앞 걸음 1~11 과 그 시험은 그대로입니다. 고치기 전 app.js·app.css 로 돌리면 새 시험 6개가 실패했고, 고친 뒤에는 26 passed(20 초 남짓)였습니다. N1 은 재확인의 탐침으로 따로 쟀습니다. px 단위 1440 에서 scrollWidth 880 = clientWidth 880 이었고, 잘린 칸은 1440·1920 모두 없었습니다.

**PROMPTS.md Phase 5 완료 기준과의 대조.**
- 'tests/golden/test_04_color_ratio.py 를 포함해 전체 통과': 이 저장소에는 `tests/golden`·`tests/fixtures`·`samples` 가 없습니다. 이 셋은 편집이 막혀 있어 만들 수도 없습니다. 그래서 기준 시험은 돌리지 못했습니다. 전체 시험의 통과 결과는 00_README_작업요약.md 의 2026-12-20 Phase 5 항목에 적습니다.
- 'C02_leaf_lesions_noisy.png 에 표본색 네 개를 찍어 황화 12.96 %·괴사 6.31 % 에서 0.5 %p 안': 그 사진이 없어 하지 못했습니다. 대신 합성 잎 장면(`tools/phase5_scenes.py`, 정답은 픽셀 수로 앎)으로 했습니다. 실제 브라우저에서 표본 넷을 찍은 결과는 정답과 0.05 %p 안이었습니다(5장 시험 6.3, 화면 구현 보고). 재확인도 0.5 %p 안을 다시 봤습니다.
- '사람이 볼 것: 실제 잎 사진에서 범주가 눈으로 본 것과 맞게 칠해지는지': 실제 사진이 없어 하지 못했습니다. 쓰시는 분이 확인하실 일입니다.
