<!-- 이 문서는 Phase 6 작업 흐름이 작업 폴더에 쓴 설계 문서(DESIGN_P6.md)를 2026-12-20 저장소로 옮긴 것입니다.
     본문에 나오는 /tmp/claude-0/... 경로와 scratchpad/... 경로는 그 작업의 임시 폴더라 남지 않습니다. 근거 기록으로만 읽어 주십시오.
     옮기면서 바꾼 것은 이 머리말과 맨 끝 '재확인 뒤 주 작업자 고침' 절(재확인 N1 고침과 완료 기준 대조)뿐입니다. -->

# Phase 6 설계: 부분 영역(배 면적비·줄기 단면)

- 바탕: main `23108ed`(Phase 5 색 범주). 이 문서는 코드를 고치지 않고 만든 설계입니다.
- 판: 2판(2026-12-20). 1판에 대한 비판 C-01~C-21 을 반영했습니다. 1판 원본은
  `/tmp/claude-0/s/803465501770/scratchpad/p6/design/DESIGN_P6.before_fix1.md` 이고, 지적마다 받아들였는지와 고친 자리는
  문서 끝 '비판 처리' 절에 있습니다. 2판에서 고친 문단에는 `(C-nn)` 표지를 달았습니다.
- 읽는 사람: 구현자 둘(엔진·서버 쪽 = 「엔진」, 화면 쪽 = 「화면」). 둘이 이 문서만 보고 서로 맞는 코드를 만들 수 있게
  이름·키·글·오류 코드를 글자 그대로 적었습니다. 두 사람이 함께 지킬 약속은 [약속]으로 표시했습니다.
- 표시 규칙(PHASE5_PLAN 과 같음)
  - [약속] 두 구현자가 글자 그대로 맞출 것(키 이름, 열 이름, 오류 코드, 화면 글)
  - [돌려 봄] 이 설계를 쓰며 실제로 돌려 본 값(명령과 출력은 부록 A)
  - [어림] 돌려 보지 않은 짐작. 구현자가 확인해 결과 보고에 적습니다
  - [못 함] 확인하지 못한 것
- 답변·주석·화면 글은 한국어 존댓말, '배 비율' 대신 '배 면적비'(2차원 면적비)라고 씁니다(CLAUDE.md).

---

## 0. 한눈에 보기

1. 기본 레시피 둘을 더합니다: '배 면적비'(엔진 '종자', 표본색 배경·배유·배)와 '줄기 단면'(엔진 '줄기 단면', 표본색
   배경·조직). 파일은 `plantimg/recipes/parts/` 아래에 두어 기존 레시피 목록(`list_recipes`, 기본 넷)은 그대로입니다.
2. 새 엔진 모듈 `plantimg/parts.py` 하나가 부분 영역을 잽니다. `analyze_image`·`measure_labels` 등 기존 함수는 고치지
   않고, 세션이 분석 뒤에 따로 부릅니다.
   - 배(색으로): 물체 안 '배' 범주 픽셀.
   - 배(직접 그리기): 다각형을 원본 해상도에서 픽셀 중심 규칙으로 채우고 물체 마스크와 곱합니다. 주인 물체는 가장
     많이 겹친 물체입니다.
   - 배 길이·폭: 배의 가장 큰 8-연결 조각의 ImageJ Feret·MinFeret.
   - 줄기: 강 = 가장 큰 구멍. 바깥면적·강면적·강면적비·벽면적·등가벽두께·그밖구멍을 냅니다. 강을 찾지 못한 단면은
     강면적·강면적비·등가벽두께가 빈칸입니다(Q5, C-10).
3. 영역(그린 다각형)은 사진 설정이 아니라 사진 상태(`ImageState.regions`)에 둡니다(9장 '바꾼 것' B1).
   - 부분 영역의 값·열·영역 요청 판정은 지금 보관본(분석)의 레시피를 따릅니다(3.11, C-05).
   - 영역을 그리고 지우는 일은 '빼기'처럼 작업을 만들지 않습니다. 다시 분석할 필요도 없고, 그 자리에서 값을 다시 셉니다.
   - 영역 하나를 더해 값을 다시 세는 데 9900×14000에서 0.3초 안쪽입니다([돌려 봄], 2.11).
4. 영역 파일 저장
   - 자리: 사진마다 한 파일 `영역/<원본 파일 이름>_<SHA-256 앞 12자리>.json`. 기본 폴더는 저장소 뿌리의 `영역`이고
     `--regions` 인자로 바꿉니다(B12).
   - 사진 내용이 다르면 읽지 않고 알립니다. 이 세션이 읽거나 쓴 적이 없는 파일은 덮어쓰지 않습니다(C-02).
   - 내보낼 때 결과 폴더의 `영역/` 에도 씁니다.
5. 결과표 열의 자리는 색 범주 열 뒤, SG 열 앞입니다(5장).
   - 부분 영역 레시피를 쓰지 않은 내보내기는, 실행·판마다 다른 줄(프로그램 판, 파이썬·라이브러리 판, 시각 등)을 뺀
     지문이 23108ed 와 같습니다. CSV 파일(`개체별_결과.csv`)은 바이트까지 같습니다(판을 0.4.0 으로 올리므로 xlsx·json 은 '프로그램'
     줄·`program.version` 이 다릅니다. C-16). 지문 시험으로 이것을 확인합니다.
6. 화면
   - 레시피 목록에 둘을 더합니다.
   - '부분 영역' 칸을 둡니다: 배 재는 법(색으로 / 직접 그리기), 영역 그리기, 영역 지우기, 붓(틀만), '무게비가 아닙니다'
     도움말.
   - 다각형 그리기는 기존 viewer.js 의 'points' 방식과 onPoint 를 그대로 씁니다. 새 메서드·새 생성 옵션 없이
     setOptions 의 새 키 둘(`regions`, `regionDraft`)만 더합니다.
7. 완료 기준: 넓이를 아는 다각형으로 면적비를 확인하는 단위 시험(7.1)과 전체 pytest 입니다.
   - C01·C03 사진은 없습니다. 그래서 합성 장면 둘로 대신합니다.
     - 낟알·배 장면: 배 픽셀 수를 압니다.
     - 고리 줄기 단면: 강 픽셀 수를 압니다. 강면적비 38.7004 %([돌려 봄])입니다.
   - 7.48 %·38.71 % 사진 캡처는 [못 함]으로 보고합니다.

### 0.1 두 구현자의 나눔

| 할 일 | 엔진 | 화면 |
|---|---|---|
| `plantimg/parts.py`, 레시피 파일·검증, `store.unpack_rows` | ● | |
| 세션(영역·배 재는 법·값 캐시·기록), 서버 경로, 영역 파일, `--regions` | ● | |
| `export.py` 부분 영역 열·조건·json·영역 파일 | ● | |
| 합성 장면 `tools/phase6_scenes.py` | ● | (흐름 시험에서 씀) |
| index.html·app.js·app.css·viewer.js | | ● |
| 정적 시험·브라우저 흐름 시험·캡처 | | ● |
| 단위·서버·내보내기 시험, 지문 시험 | ● | |
| 문서(SPEC 7·9·11·12, DECISIONS, 00_README 타임라인) | ● | 화면 글 대조 |

두 사람이 만나는 곳은 4장(HTTP JSON)과 5.2(화면 열)뿐입니다. 이 두 곳의 키·글은 모두 [약속]입니다.

---

## 1. 레시피

### 1.1 두 레시피 파일 전문 [약속]

`plantimg/recipes/parts/embryo_area.json`

```json
{
  "format": "plantimg.recipe/1",
  "name": "배 면적비",
  "engine_recipe": "종자",
  "definition": "Feret",
  "segmentation": {
    "kind": "samples"
  },
  "categories": [
    {"name": "배경", "background": true},
    {"name": "배유", "background": false},
    {"name": "배", "background": false}
  ],
  "with_color": false,
  "parts": {"kind": "embryo", "category": "배", "default_source": "color"},
  "settings": {},
  "note": "낟알마다 배의 2차원 면적비(배 ÷ 낟알, 배 ÷ (낟알 − 배))와 배 길이·폭(가장 큰 조각의 Feret·MinFeret)을 냅니다. 사진에서 잰 면적비이고 무게비가 아닙니다(docs/SPEC.md 7장). 기본은 '배' 범주의 표본색으로 배를 찾고(색으로), 화면에서 [직접 그리기]를 고르면 낟알 위에 그린 다각형으로 잽니다. 엔진 레시피가 '종자'라서 SG 여섯 열도 결과표 맨 끝에 나옵니다. '배' 범주의 색 범주 열(배_px, 배_비율_%)은 배면적·배면적비 열과 겹치므로 내지 않고, 다른 범주(배유, 사용자가 더한 범주)의 색 범주 열은 냅니다."
}
```

`plantimg/recipes/parts/stem_section.json`

```json
{
  "format": "plantimg.recipe/1",
  "name": "줄기 단면",
  "engine_recipe": "줄기 단면",
  "definition": "Feret",
  "segmentation": {
    "kind": "samples"
  },
  "categories": [
    {"name": "배경", "background": true},
    {"name": "조직", "background": false}
  ],
  "with_color": false,
  "parts": {"kind": "lumen"},
  "settings": {},
  "note": "단면마다 바깥 윤곽 안 면적, 강(가운데 빈 곳) 면적과 강면적비, 벽 면적, 등가 벽 두께를 냅니다. 강은 단면 안의 가장 큰 구멍으로 자동으로 찾으므로 구멍 메우기를 끈 채로 씁니다(엔진 기본값). 염색한 조직이 따로 보이면 화면에서 '염색 조직' 같은 범주를 더해 표본을 찍습니다. 색 범주 열은 단면(벽) 면적에 대한 비율입니다."
}
```

- 'note' 글은 화면에 나오지 않습니다. 레시피 파일을 읽는 사람을 위한 글입니다. 기존 레시피와 같습니다.
- '배 면적비'의 '배' 범주는 직접 그리기에서는 표본이 없어도 됩니다(3.7).
- 레시피 note 글은 실제 동작과 같아야 합니다. 「엔진」은 5.1 의 '색 범주 열' 규칙(C-03)과 위 글이 맞는지 시험에서
  글자로 봅니다(`'배_비율_%' 는 열에 없고 '배유_비율_%' 는 있음`).

### 1.2 `parts` 키 규칙과 검증(`recipes._check`) [약속]

레시피 파일의 새 선택 키 `parts`. 없으면 지금과 같습니다. 기존 넷에는 두지 않습니다.

| 꼴 | 규칙 | 어기면 RecipeError 글(끝은 지금 글들과 같은 꼴) |
|---|---|---|
| `{"kind": "embryo", "category": <str>, "default_source": "color"\|"draw"}` | segmentation.kind 가 'samples' 여야 하고, category 는 배경이 아닌 범주 이름이어야 합니다 | "레시피 파일 '%s'의 parts.category %r 은(는) 배경이 아닌 범주 이름이어야 합니다." |
| `{"kind": "lumen"}` | 다른 키를 두지 않습니다. segmentation.kind 는 어느 것이든 됩니다 | "레시피 파일 '%s'의 parts 에 모르는 키가 있습니다: %s" |
| 그 밖 | kind 가 `PART_KINDS = ("embryo", "lumen")` 밖 | "레시피 파일 '%s'의 parts.kind 는 'embryo' 나 'lumen' 이어야 합니다. 받은 값: %r" |

- `parts` 가 dict 가 아니면: "레시피 파일 '%s'의 parts 는 JSON 객체여야 합니다."
- 돌려주는 dict 에는 `parts` 의 새 사본을 넣습니다(부르는 쪽이 고쳐도 파일 값이 바뀌지 않게, `_check_categories` 와 같은
  까닭).
- [레시피로 저장]은 바탕 레시피의 키를 모두 옮겨 적습니다(지금 `save_recipe` 동작, test_app_recipe_save.py:102). 그래서
  내 레시피에도 `parts` 가 따라갑니다. 고칠 것이 없습니다. 읽을 때 위 검증을 지나므로 그대로 씁니다.

### 1.3 읽는 자리와 목록 순서 [약속]

기존 시험이 기본 레시피 목록을 글자 그대로 잽니다(부록 C). 그래서 새 레시피는 다음처럼 '켜야 보이는' 자리에 둡니다.

- `plantimg/recipes/__init__.py`
  - 이미 있는 것: `BUILTIN_ORDER`, `BUILTIN_NAMES`, `list_recipes()`, `RECIPE_DIR`. 이것들은 그대로 둡니다.
    - `list_recipes()` 는 이 폴더의 `*.json` 만 보므로 하위 폴더 `parts/` 를 보지 않습니다.
      `test_recipes_p5.py:87` 의 네 개 목록도 그대로 맞습니다.
  - 새로 더할 것
    - `PART_RECIPE_DIR = os.path.join(RECIPE_DIR, "parts")`
    - `PART_RECIPE_ORDER = ("embryo_area", "stem_section")`
    - `PART_RECIPE_NAMES = ("배 면적비", "줄기 단면")`
    - `PART_KINDS`
    - `load_part_recipe(rid)` = `load_recipe(os.path.join(PART_RECIPE_DIR, rid + ".json"))`. id 는 파일 이름이므로
      `'embryo_area'`·`'stem_section'` 입니다.
  - `__all__` 에 새 이름을 더합니다.
- `Session(..., part_recipes=False, regions_dir=None)`. 두 인자를 새로 더하고 기본값은 끈 상태입니다.
  - `part_recipes=True` 이면 기본 넷 다음, 이 폴더의 나머지 파일 앞에 둘을 '기본' 묶음으로 등록합니다. 그러면
    `/api/state` 의 recipes 순서는 `seed_shape, seed_color, leaf_shape, leaf_lesion, embryo_area, stem_section, (생성자
    레시피), user:…` 입니다.
  - 내 레시피 이름 검사(`recipe_name_problem`)에 넘기는 기본 이름은 `BUILTIN_NAMES + PART_RECIPE_NAMES` 입니다
    (`part_recipes=True` 일 때만).
  - `part_recipes=False` 이면 지금과 똑같습니다. 기존 시험의 `make_client` 는 이 인자를 주지 않습니다.
- 앱 실행(`plantimg/app/__main__.py`)은 `Session(results_dir=…, my_recipes_dir=…, part_recipes=True,
  regions_dir=<--regions 또는 기본>)` 으로 만듭니다.
  - 그래서 실행.bat 으로 띄운 앱과 브라우저 흐름 시험에서는 여섯이 보입니다.
  - `server.create_app(session=None)` 이 새로 만드는 Session 은 지금처럼 인자 없이 만듭니다.
- 레시피 목록 칸은 `max-height: 288px` 입니다. 기본 여섯과 내 레시피 하나가 굴리지 않고 다 보여야 합니다
  (test_app_color_e2e.py:400 이 1440×900 에서 확인합니다).
  - 묶음 머리 둘과 항목 일곱을 어림하면 약 264 px 로 들어갑니다 [어림].
  - 「화면」이 캡처로 확인하고, 넘치면 `.recipe-list` 의 max-height 만 올립니다(새 @media 없이).

### 1.4 기존 넷은 그대로

`seed_shape.json` 등 네 파일과 `RECIPE_DEFAULTS`·`SETTING_KEYS` 는 고치지 않습니다. 줄기 단면 엔진 기본값(구멍 메우기
끔, 가장자리 제외 끔)은 이미 RECIPE_DEFAULTS['줄기 단면'] 에 있습니다.

---

## 2. 엔진: `plantimg/parts.py`(새 모듈)

`plantimg.api` 의 `__all__` 은 시험이 글자 그대로 잽니다(test_api.py:22). 그래서 api.py 에는 더하지 않습니다. 화면 서버는
`plantimg/app/engine.py` 의 다시 내보내기(P4-8 방식)로 씁니다.

### 2.1 좌표와 다각형 채우기 [약속]

- 좌표는 원본 픽셀 좌표입니다. 픽셀 (열 c, 행 r) 은 [c, c+1) × [r, r+1) 입니다(ImageJ·outline_polygons 와 같은 약속).
  viewer.js 의 onPoint 가 주는 (x, y) 가 바로 이 좌표입니다.
- 꼭짓점은 서버가 받을 때 소수 둘째 자리로 반올림해 저장합니다(`round(v, 2)`). 계산과 파일은 저장한 값을 씁니다.
- 채우기 규칙: **픽셀 중심 (c + 0.5, r + 0.5) 이 다각형 안**인 픽셀입니다.
  - 안·밖은 짝홀(even-odd) 규칙으로 정하고, 경계는 반열림으로 셉니다.
    - 행 y = r + 0.5 에서 변 (x0, y0)–(x1, y1) 은 `min(y0, y1) <= y < max(y0, y1)` 일 때만 교차로 셉니다.
    - 교차 x 를 정렬해 짝지은 [xa, xb) 구간에서 `ceil(xa − 0.5) <= c < ceil(xb − 0.5)` 인 열을 채웁니다.
  - 이 규칙이면 정수 꼭짓점의 축 나란한 다각형(직사각형·ㄱ자 등)은 픽셀 수가 넓이와 정확히 같습니다
    ([돌려 봄] 10×7 → 70).
  - 맞붙은 두 다각형이 같은 픽셀을 두 번 세지 않습니다.
- OpenCV `fillPoly`·scikit-image `draw.polygon` 은 쓰지 않습니다. 둘은 경계 위 픽셀을 넣어 10×7 직사각형이 88 픽셀입니다
  ([돌려 봄]). 우리 규칙은 numpy 로 직접 짭니다(부록 A-3 의 함수가 시험 대조용 기준입니다).
- 돌려주는 값은 경계 상자 안 마스크 `(r0, c0, mask)` 입니다. 전체 크기 마스크를 만들지 않습니다(9900×14000 이면 138 MB).
- 빗변이 픽셀 중심을 지나는 다각형은 넓이와 픽셀 수가 다릅니다. 예: (0,0),(10,0),(0,10) 삼각형은 넓이 50, 픽셀 45
  ([돌려 봄]). 그래서 '넓이를 아는 다각형' 시험은 정수 꼭짓점의 직교 다각형으로 합니다. 일반 다각형은 무차별 대조
  (픽셀마다 중심 점 판정)와 픽셀 단위로 같은지 봅니다(7.1).

### 2.2 다각형 검사 `polygon_problem(points, shape)` [약속]

돌려주는 값은 아래 코드 하나이거나 None 입니다. 서버 오류 코드는 이 코드에 `region_` 을 붙인 것입니다(4.3).

| 순서 | 코드 | 조건 |
|---|---|---|
| 1 | `bad_points` | 목록이 아니거나, 원소가 길이 2 의 유한한 수(bool 아님) 목록이 아님 |
| 2 | `too_few_points` | 서로 다른 꼭짓점이 3개 미만(연달아 같은 점과 끝=처음인 점은 하나로 셈) |
| 3 | `too_many_points` | 꼭짓점 1000개 초과(`MAX_REGION_POINTS = 1000`) |
| 4 | `point_outside` | 0 <= x <= W, 0 <= y <= H 밖(W, H 는 원본 가로·세로) |
| 5 | `self_cross` | 이웃하지 않은 두 변이 만나거나 겹침(넓이 0 인 다각형 포함. numpy 로 모든 변 쌍을 한 번에 판정, 1000개면 약 50만 쌍) |
| 6 | `empty` | 채운 픽셀이 0개 |

- 연달아 같은 점과 마지막=처음인 점은 지운 뒤 저장합니다.
- 방향(시계·반시계)은 상관없습니다.

### 2.3 주인 물체 `assign_owner` [약속]

- 다각형을 채운 픽셀 가운데 라벨 k 인 픽셀 수(겹침)가 가장 큰 k 가 주인입니다.
- 겹침이 같으면 번호가 작은 물체입니다.
- 어느 물체와도 겹치지 않으면 주인이 없습니다(None).
- 그릴 때 주인이 없으면 받아들이지 않습니다. 까닭을 둘로 나눠 알립니다(C-14).
  - 채운 픽셀 가운데 하나라도 프로그램이 뺀 물체(결과 `excluded` 의 bbox, 가장자리에 닿음·작음) 안이면
    `region_on_excluded`. 라벨 영상에서 그 물체는 0 이라 '겹치지 않음'으로만 보이기 때문입니다. bbox 는 물체보다 넓을 수
    있으나 글을 고르는 데에만 씁니다.
  - 그 밖이면 `region_no_object`.
- 다시 분석해 물체가 바뀌면 주인을 새 라벨로 다시 정합니다. 그때 주인이 없어진 영역은 '주인 없는 영역'으로 남깁니다
  (값에 넣지 않고 경고).
- 한 영역이 두 물체에 걸치면 주인 물체에만 넣습니다. 다른 물체와 겹친 픽셀은 어디에도 넣지 않고 알립니다
  (`region_shared`).
- 주인 정보(object·overlap_px·다른 물체와 겹친 픽셀 수)는 영역 dict 에 두지 않고 영역 밖의 캐시에 둡니다(3.2, C-08).

### 2.4 배: 색으로(`measure_embryo_color`)

- 물체 k 의 배 마스크 = (labels == k) ∧ (category_labels == '배' 범주 번호).
- 범주 이름 목록에 '배'가 없으면(직접 그리기로 분석해 '배' 표본이 없던 분석) 모든 물체의 값이 None(빈칸)입니다. 이때
  경고 `embryo_no_category` 를 냅니다.
- 낟알 면적은 면적 열(`Area`)을 센 픽셀입니다. 종자 엔진은 구멍 메우기를 켜므로 메운 구멍 픽셀도 들어갑니다. 색 범주
  비율의 분모(Phase 5)와 같습니다.
- 배 마스크는 반드시 `labels == k` 로 자른 뒤 셉니다(경계 상자 안 '배' 픽셀로 세지 않음. 이웃 낟알의 상자가 겹칠 때
  다른 낟알의 배가 섞이기 때문, C-19).
- [약속] 색으로 잰 e 는 같은 분석의 `result['ratios'][k]['counts'][category]` 와 같아야 합니다. Phase 5 가 내보낼 때
  범주 지도를 다시 세어 이 값과 견주므로(category_mismatch), 배 값도 같은 검증에 묶입니다. 시험으로 봅니다(7.2).

### 2.5 배: 직접 그리기(`measure_embryo_regions`)

- 물체 k 의 배 마스크 = (k 가 주인인 영역들을 채운 마스크의 합집합) ∧ (labels == k).
- 다각형끼리 겹친 픽셀은 한 번만 셉니다. 물체 밖으로 나간 부분은 자동으로 잘립니다(PROMPTS 의 '자동 클리핑').
- k 가 주인인 영역이 없으면 k 의 배 값은 모두 None(빈칸)입니다. '그리지 않음'과 '배 0'을 구별하기 위해서입니다.

### 2.6 배 값의 정의(두 방법 공통) [약속]

픽셀 수 `e` = 배 마스크 픽셀 수, `n` = 물체 k 의 픽셀 수(= 면적 열을 센 픽셀), `s` = mm/px(축척 없으면 1, 단위 px).

| 엔진 키 | 값 | 비고 |
|---|---|---|
| `area` | 축척이 있으면 `float(e) * s * s`, 없으면 `float(e)` | `measure_labels` 가 Area 를 바꾸는 식(measure.py 의 `row[key] * scale * scale`)과 글자까지 같은 식입니다. `e * s ** 2` 로 쓰지 않습니다(마지막 비트가 다를 수 있음, C-19). 바깥면적·강면적·벽면적·그밖구멍도 같은 식입니다 |
| `pct` | 100 × e / n | 픽셀 수로 나눕니다(단위와 무관) |
| `rest_pct` | 100 × e / (n − e) | n == e 이면 None |
| `feret`, `minferet` | 배 마스크의 8-연결 조각 가운데 가장 큰 조각(같으면 래스터 순서로 먼저 만난 조각)만 라벨 1 로 둔 라벨 영상에 `measure_labels(…, mm_per_px)` 를 불러 얻은 `Feret`·`MinFeret` | e == 0 이면 None |
| `part_px`, `object_px` | e, n | 화면·조건 기록용(열 아님) |
| `pieces` | 8-연결 조각 수 | 2 이상이면 알림 `embryo_pieces`(열 아님) |
| `largest_px` | 가장 큰 조각 픽셀 수 | 열 아님 |
| `outside_pct` | 100 × (e − largest_px) / e(e == 0 이면 None) | 가장 큰 조각 밖 배 픽셀의 비율. 열 아님. `embryo_pieces` 의 details 와 '고른 물체' 칸에 씁니다(C-20) |

- 길이·폭(가장 큰 조각)과 넓이(모든 조각)는 서로 다른 픽셀 집합에서 나온 값입니다. 이것이 이 열들의 정의이며 보정이
  아닙니다. 열 정의 글(5.1)과 분석 조건 '배 길이·폭' 줄(5.5)에 '넓이·면적비는 모든 조각, 길이·폭은 가장 큰 조각'을
  함께 적습니다(C-20).
- 조각 수에 문턱을 두지 않습니다(결정, C-20). [돌려 봄] 번진 C01 합성(부록 A-8)에서는 번짐이 약해도 낟알마다 조각이
  8~10개이고, 가장 큰 조각 밖 배 픽셀은 0.12~0.19 % 였습니다(번짐 σ 3 px + 잡음 5 에서는 84~91개, 1.8~2.7 %).
  그래서 실제 사진에서는 `embryo_pieces` 가 거의 모든 낟알에 붙을 수 있습니다. 알림은 낟알마다 하나씩이 아니라 사진에
  한 줄이고, 글에 '가장 큰 조각 밖 배 픽셀 최대 x %'를 넣어 사용자가 잡음인지 판단하게 합니다(2.8). 문턱(예: 5 %)을
  두는 안은 10장 Q21 의 대안으로 남깁니다.
- ImageJ Feret 은 바깥 윤곽의 볼록 껍질에서 재므로, 조각 안 구멍은 길이·폭에 영향이 없습니다.
- 길이·폭은 경계 상자로 자른 영상에서 재도 같습니다(평행 이동에 불변).
- [약속] s(mm/px)는 언제나 **지금 보관본의 `arch['mm_per_px']`** 입니다. 색으로·직접 그림·강 모두 같습니다. 축척을
  바꿔 결과가 stale 이 된 뒤 영역을 더해도 새 값은 옛 축척(보관본)으로 셉니다. `img.scale`·기다리는 분석의 축척을 쓰지
  않습니다. 한 표 안에 다른 축척의 값이 섞이지 않게 하려는 것입니다(C-17).

### 2.7 줄기 단면: 강(`measure_lumen`) [약속]

물체 k 마다, 경계 상자에 배경 1 픽셀 테를 둘러 자른 영상에서 셉니다.

- `F` = `scipy.ndimage.binary_fill_holes(labels == k)`. 이것이 '바깥 윤곽 안쪽'입니다. 기본 구조(십자)이므로 바깥과
  4-연결로 이어지지 않은 곳을 채웁니다. 8-연결 물체와 짝이 맞습니다.
- 구멍 `H` = F ∧ (labels ≠ k). 배경 픽셀뿐 아니라 강 안에 따로 센 다른 물체의 픽셀도 들어갑니다.
  - 그래서 test_a04 의 '강 = inside & ~tissue' 정의와 같습니다.
  - 강 안에 다른 물체가 있으면 경고 `lumen_objects` 를 냅니다.
- 구멍 덩어리는 `ndimage.label(H)`(기본 십자 = 4-연결)로 나눕니다.
  - `binary_fill_holes` 에도 `ndimage.label` 에도 `structure=np.ones((3, 3))` 을 주지 않습니다. 물체가 8-연결이므로
    배경·구멍은 4-연결이어야 짝이 맞습니다. 대각으로만 바깥과 닿은 구멍은 구멍이고, 대각으로만 닿은 두 구멍은 두
    구멍입니다. 시험 장면으로 봅니다(7.2, C-19).
- 강 = 가장 큰 덩어리입니다. 크기가 같으면 번호가 작은 덩어리(래스터 순서로 먼저 만난 것)입니다.

| 엔진 키 | 값 |
|---|---|
| `outer_px` / `outer_area` | \|F\| / 넓이 식(2.6) |
| `lumen_px` / `lumen_area` | 강 픽셀 수 / 넓이 식. **강이 없으면 둘 다 None(빈칸)** (C-10, Q5) |
| `lumen_pct` | 100 × lumen_px / outer_px. 강이 없으면 None |
| `wall_area` | (outer_px − lumen_px) 의 넓이 식. 강이 없으면 outer_px 의 넓이 식(구멍이 없으므로 바깥 = 벽) |
| `wall_thickness` | (√(4·outer_px/π) − √(4·lumen_px/π)) / 2 × s(축척 없으면 × 1). 강이 없으면 None |
| `other_holes_px` / `other_holes_area` | (\|H\| − lumen_px) / 넓이 식. 강이 없으면 0 |
| `n_holes` | 구멍 덩어리 수(열 아님) |
| `second_px` | 둘째로 큰 구멍 덩어리의 픽셀 수(없으면 0, 열 아님. `lumen_many` 판정, C-10) |
| `enclosed_objects` | F 안에 든 다른 물체 번호 목록(열 아님) |
| `edge` | 그 물체의 flags 에 'edge'(사진 테두리에 닿음)가 있는지(열 아님. `lumen_edge`, C-10) |

- 강이 없으면 강에 관한 세 값(강면적·강면적비·등가벽두께)이 모두 빈칸입니다. '정의 밖' 빈칸이 한 가지 뜻이 되고,
  영상별 요약에서 세 열의 n 이 같아집니다. 갈라진 단면(C 자)에서 강면적비 0 이 평균을 말없이 끌어내리는 일도 없습니다.
  구멍이 정말 없는 단면(속이 찬 마디 등)과 갈라진 단면은 사진만으로 가릴 수 없으므로 둘 다 빈칸 + 경고입니다(Q5).
- 항등식(px 단위, 언제나 정확): `outer_px = n + |H|`, 그래서 `벽면적 = 면적 + 그밖구멍`(n = 면적 열 픽셀). 시험에 씁니다.
- 교차 확인: `outer_px` 는 같은 물체를 구멍 메우기를 켜고(`fill=True`) 분석한 면적 열(ImageJ Include holes 와 같은
  정의)과 같아야 합니다. 시험에 씁니다(7.2, C-19). 단 메우기는 구멍 안 다른 물체를 바깥 물체에 넣는 규칙
  (`absorbed_objects`)와 테두리 예외(구멍 규칙)가 있으므로 강 안에 물체가 없고 사진 테두리에 닿지 않은 장면에서만 견줍니다.
- 둘째로 큰 구멍이 가장 큰 구멍의 `LUMEN_MANY_RATIO = 0.25` 이상이면 알림 `lumen_many` 를 냅니다(붙어 한 물체가 된 두
  단면, 강이 둘인 단면). 둘째 구멍은 그밖구멍(벽)에 들어가므로 값이 크게 달라집니다. 0.25 는 [어림] 기준이고 근거
  사진이 없습니다. 「엔진」이 합성 장면(강 둘, 같은 크기·절반 크기)으로 알림이 나오는지만 봅니다.
- 벽면적은 '바깥 − 강'입니다. 강이 아닌 작은 구멍(그밖구멍)은 벽에 넣습니다. 등가벽두께와 같은 두 넓이에서 나온 값이
  되게 하려는 것입니다(10장 Q9).
- 구멍 메우기를 켜고 분석하면 k 가 구멍을 이미 품으므로 H 가 비어 모든 단면이 '강 없음'입니다. 이때 경고
  `lumen_fill_on` 하나로 알립니다(분석 조건 objects 의 fill 이 참일 때).

### 2.8 없는 경우의 값과 경고 [약속]

| 경우 | 값 | 화면 경고 코드(결과표에는 넣지 않음) | 보이는 때(C-21) |
|---|---|---|---|
| 색으로: 낟알에 배 픽셀 0 | area 0, pct 0, rest_pct 0, feret·minferet None | `embryo_none`(N개) | 배 재는 법이 '색으로'일 때만 |
| 색으로: 분석에 '배' 범주 없음 | 모두 None | `embryo_no_category` | '색으로'일 때만 |
| 직접 그리기: 그 낟알에 영역 없음 | 모두 None | `regions_missing`(N개) | '직접 그리기'일 때만 |
| 배가 여러 조각 | 값은 그대로, 길이·폭은 가장 큰 조각 | `embryo_pieces`(N개) | 지금 보이는 값(색으로 또는 직접 그림)의 조각 수로 |
| 주인 없는 영역 | 값에 넣지 않음 | `region_orphan`(N개) | '직접 그리기'일 때만 |
| 두 물체에 걸친 영역 | 주인에게만 넣음 | `region_shared`(N개) | '직접 그리기'일 때만 |
| 줄기: 구멍 없음 | lumen_area·lumen_pct·wall_thickness None, wall = outer, other 0 (C-10) | `lumen_missing`(N개) | 구멍 메우기를 끄고 분석했을 때만 |
| 줄기: 구멍 메우기 켬 | 위와 같음 | `lumen_fill_on`(하나) | 이것이 나오면 `lumen_missing` 은 내지 않음(까닭이 하나) |
| 줄기: 강 안에 다른 물체 | 강에 그 물체 픽셀도 넣음 | `lumen_objects`(N개) | 늘 |
| 줄기: 둘째 구멍이 가장 큰 구멍의 25 % 이상 | 둘째 구멍은 그밖구멍(벽)에 넣음 | `lumen_many`(N개) (C-10) | 늘 |
| 줄기: 사진 테두리에 닿은 단면(가장자리 제외 끔) | 값은 그대로 | `lumen_edge`(N개) (C-10) | 늘 |
| 색으로 배·강 윤곽이 화면 상한을 넘음 | 값은 그대로 | `part_outlines_cut`(하나, 화면만) (C-12) | 4.5 |

- 경고는 '지금 배 재는 법'에 맞는 것만 /result 의 `warnings`·`parts.warnings` 와 내보내기 항목 `parts.warnings` 에
  넣습니다. 보관본 `arch['parts']['warnings']` 에는 분석 때 정해지는 것(색으로 쪽 셋, 줄기 쪽 다섯)만 두고, 직접 그림 쪽
  넷은 직접 그림 값을 셀 때 만듭니다. 고르는 일은 응답을 만들 때 합니다(C-21).

경고 글(화면 `warnings` 의 `message`·`advice`, 존댓말, 문장 3개 이하, 근거 숫자 넣음) [약속]

- `embryo_none`: "배를 찾지 못한 낟알이 %d개 있습니다. 이 낟알의 배면적과 배면적비는 0 입니다." / "'배' 범주의 표본을 더 찍고 다시 분석하거나 [직접 그리기]로 그려 주십시오."
- `embryo_no_category`: "이 분석에는 '배' 범주의 표본이 없어 색으로 배를 잴 수 없습니다." / "'배' 범주에 표본을 찍고 다시 분석하거나 [직접 그리기]를 골라 주십시오."
- `regions_missing`: "영역을 그리지 않은 낟알이 %d개 있습니다. 이 낟알의 배 값은 빈칸입니다." / "배를 잴 낟알마다 영역을 그려 주십시오."
- `embryo_pieces`(C-20): "배가 여러 조각인 낟알이 %d개 있습니다. 배 길이·폭은 가장 큰 조각으로 쟀고, 가장 큰 조각 밖의 배 픽셀은 낟알마다 많아야 %.2f %%입니다." / "이 비율이 작으면 가장자리 번짐입니다. 크면 배가 실제로 갈라졌는지 사진을 확인해 주십시오."
- `region_orphan`(C-14): "어느 물체와도 겹치지 않는 영역이 %d개 있어 값에 넣지 않았습니다. 다시 분석해 물체가 바뀌었을 수 있습니다." / "[주인 없는 영역 지우기]를 누른 뒤 낟알 위에 다시 그려 주십시오."
- `region_shared`: "두 물체에 걸친 영역이 %d개 있습니다. 더 많이 겹친 물체에만 넣었습니다." / ""
- `lumen_missing`(C-10): "강(가운데 빈 곳)을 찾지 못한 단면이 %d개 있습니다. 이 단면의 강면적·강면적비·등가벽두께는 빈칸입니다." / "단면이 갈라져 강이 바깥과 이어졌는지 확인해 주십시오."
- `lumen_fill_on`(C-10): "구멍 메우기를 켜서 강이 단면에 채워졌습니다. 강면적·강면적비·등가벽두께가 모두 빈칸입니다." / "구멍 메우기를 끄고 다시 분석해 주십시오."
- `lumen_objects`: "강 안에 따로 센 물체가 있는 단면이 %d개 있습니다. 강면적에는 그 물체의 픽셀도 들어 있습니다." / "강 안의 물체는 결과에서 빼 주십시오."
- `lumen_many`(C-10): "큰 구멍이 둘 이상인 단면이 %d개 있습니다. 가장 큰 구멍만 강으로 쟀고 나머지 구멍은 벽면적에 넣었습니다. 둘째 구멍은 가장 큰 구멍의 많아야 %.0f %%입니다." / "두 단면이 붙어 한 물체가 되었거나 강이 둘인 단면인지 사진에서 확인해 주십시오."
- `lumen_edge`(C-10): "사진 테두리에 닿은 단면이 %d개 있습니다. 잘린 단면의 값은 실제 단면과 다를 수 있습니다." / "가장자리 물체 제외를 켜거나 단면이 사진 안에 다 들어오게 찍어 주십시오."
- `part_outlines_cut`(C-12): "윤곽 꼭짓점이 많아 조각 %d개는 사진 위에 그리지 않았습니다. 값에는 모두 들어 있습니다." / ""

경고 dict 꼴은 pipeline 경고와 같습니다(`{'code', 'level': 'warning'|'info', 'message', 'advice', 'banner', 'details': {'labels': [...]}}`).

- level 은 `embryo_pieces`·`region_shared`·`lumen_edge`·`part_outlines_cut` 이 'info', 나머지는 'warning' 입니다.
- details 에 더하는 키(C-10·C-20): `embryo_pieces` → `{'labels', 'outside_pct': {번호: 값}, 'max_outside_pct'}`,
  `lumen_many` → `{'labels', 'second_px': {번호: px}, 'lumen_px': {번호: px}, 'max_ratio_pct'}`,
  `lumen_objects` → `{'labels', 'enclosed': {번호: [다른 물체 번호]}}`. JSON 으로 보낼 때 번호 키는 글자입니다.
- `banner`(QA 그림 아래 주의 줄, C-04) [약속]. `pipeline.BANNER_MAX_CHARS`(40자) 이하, cp949 로 쓸 수 있는 글자, 느낌표
  없음. `part_outlines_cut` 은 화면 전용이라 빈 글입니다.

| 코드 | banner |
|---|---|
| `embryo_none` | "배를 찾지 못한 낟알 %d개(배면적 0)" |
| `embryo_no_category` | "'배' 표본이 없어 색으로 배를 재지 못함" |
| `regions_missing` | "영역을 그리지 않은 낟알 %d개(배 값 빈칸)" |
| `embryo_pieces` | "배가 여러 조각인 낟알 %d개(길이·폭은 큰 조각)" |
| `region_orphan` | "물체와 겹치지 않는 영역 %d개(값에 안 넣음)" |
| `region_shared` | "두 물체에 걸친 영역 %d개" |
| `lumen_missing` | "강을 찾지 못한 단면 %d개(강 값 빈칸)" |
| `lumen_fill_on` | "구멍 메우기를 켜서 강을 재지 못함" |
| `lumen_objects` | "강 안에 물체가 있는 단면 %d개" |
| `lumen_many` | "큰 구멍이 둘 이상인 단면 %d개(작은 쪽은 벽)" |
| `lumen_edge` | "사진 테두리에 닿은 단면 %d개" |

- 「엔진」은 %d 에 9999 를 넣어도 40자 이하인지, cp949 로 인코딩되는지 시험합니다.
- 결과표·CSV 에는 경고를 넣지 않습니다(CLAUDE.md). 내보낼 때 QA 그림 아래 여백의 주의 줄에는 넣습니다(5.10).

### 2.9 함수 목록(서명) [약속]

```python
# plantimg/parts.py
PART_KINDS = ("embryo", "lumen")
MAX_REGION_POINTS = 1000
LUMEN_MANY_RATIO = 0.25                 # [어림] (C-10)
MAX_PART_OUTLINE_VERTICES = 300000      # 화면에 보내는 색으로 배·강 윤곽 꼭짓점 상한(C-12)
PART_BANNERS = {...}                    # 2.8 banner 표
EMBRYO_FIELDS = ("area", "pct", "rest_pct", "feret", "minferet")
LUMEN_FIELDS = ("outer_area", "lumen_area", "lumen_pct", "wall_area", "wall_thickness", "other_holes_area")

def clean_points(points) -> list[list[float]]
    # 소수 둘째 자리 반올림, 연달아 같은 점·끝=처음 점 지움. 꼴이 틀리면 ValueError
def polygon_problem(points, shape) -> str | None                     # 2.2
def rasterize_polygon(points, shape) -> tuple[int, int, np.ndarray]  # (r0, c0, bool mask). 2.1
def assign_owner(points, shape, labels_rows, excluded_bboxes=()) -> tuple[int | None, int, dict, bool]
    # (주인 번호, 주인과 겹친 픽셀 수, {다른 물체 번호: 겹친 픽셀 수}, 주인이 없을 때 채운 픽셀이 excluded_bboxes
    # 안에 있는지(region_on_excluded 판정, C-14)). labels_rows(r0, r1) 는 라벨 영상의 r0..r1-1 줄(전체 가로, int)을
    # 돌려주는 함수(전체 라벨이면 lambda a, b: labels[a:b], 압축본이면 unpack_rows)
def clip_counts(points, shape, labels_rows, owner) -> tuple[int, int]
    # (다각형을 채운 픽셀 수, 그 가운데 주인 물체 픽셀 수). add 답의 region_clip(4.2, C-09)
def measure_embryo_color(labels, category_labels, category_names, category="배", mm_per_px=None)
    -> tuple[dict[int, dict], list[dict]]                            # ({번호: 2.6 행}, 경고)
def measure_embryo_regions(owned, shape, labels_rows, mm_per_px=None, labels_wanted=None)
    -> dict[int, dict]
    # owned: {물체 번호: [다각형 points, ...]}. labels_wanted 가 있으면 그 물체만 셉니다(나머지 키 없음).
    # 필요한 줄 범위를 하나로 묶어 labels_rows 를 한 번만 부릅니다
def measure_lumen(labels, mm_per_px=None, fill_used=False, edge_labels=()) -> tuple[dict[int, dict], list[dict]]
    # edge_labels: flags 에 'edge' 가 있는 물체 번호(lumen_edge, C-10)
def part_outlines(labels, part_masks, max_vertices=MAX_PART_OUTLINE_VERTICES) -> tuple[dict, int]
    # ({번호: [다각형, ...]}, 상한 때문에 넣지 않은 조각 수). 다각형 = [[x, y], ...] 픽셀 모서리 정수 좌표
    # (outline_polygons 와 같은 약속, 방향이 바뀌는 곳에만 꼭짓점이 있어 한 직선 위의 꼭짓점은 이미 없음).
    # 조각마다 바깥 윤곽만. 번호가 작은 물체부터 넣고, 다음 조각을 넣으면 꼭짓점 합이 max_vertices 를 넘을 때 거기서
    # 멈춥니다(조각을 자르지 않음, 같은 입력이면 언제나 같은 결과). 색으로 배·강을 화면에 그릴 때 씁니다(C-12)
def part_warnings(kind, rows, source, extra) -> list[dict]          # 2.8 의 경고를 모읍니다(source 에 맞는 것만)
```

- 값 행에는 언제나 `Label` 키(int)를 둡니다.
- 유한하지 않은 값은 None 입니다(NaN 을 두지 않음).
- 바꾸지 않는 입력: labels, category_labels(복사하지 않고 읽기만 합니다).

### 2.10 `store.unpack_rows(packed, r0, r1)`(새 함수) [약속]

- `unpack_labels` 와 같은 압축본에서 r0..r1-1 줄만 int32 로 돌려줍니다.
- zlib 흐름이 하나이므로 앞부분은 풀되, 버릴 바이트는 모아 두지 않습니다(부록 A-4 의 함수).
- 기존 `pack_labels`·`unpack_labels`·`PackedLabels` 는 고치지 않습니다.
- 줄 범위가 틀리면 ValueError 입니다.
- 시험: 무작위 범위에서 `unpack_labels(p)[r0:r1]` 와 같은지(uint16·int32 둘 다) 봅니다.

### 2.11 성능 [돌려 봄](합성 라벨, 이 컨테이너)

- 9900×14000, 물체 900개 라벨
  - 압축 0.88 s(2.59 MB), 전체 풀기 0.52 s
  - 줄 범위 풀기: 100–600줄 0.026 s, 7000–7500줄 0.149 s, 13400–13999줄 0.258 s
- 반지름 2000 px, 꼭짓점 300개 다각형 채우기: 0.091 s(전체 크기 마스크로 잼. 상자 마스크면 더 작음)
- C01 합성(3 낟알) 배 길이·폭: 0.017 s
- 결론: 영역 하나를 더하는 요청은 잠금 안에서 0.3 s 남짓이면 끝납니다. 작업(job)을 만들지 않습니다.
  - 실제 사진의 라벨은 합성보다 덜 압축되므로 풀기가 더 걸릴 수 있습니다 [어림].
  - 「엔진」이 9900×14000 실제 크기 합성 장면으로 영역 추가 요청 시간을 재어 보고에 적습니다.

---

## 3. 세션 자료(`plantimg/app/session.py`)

### 3.1 영역은 `ImageState` 에 둡니다 [약속]

ImageState 에 새 속성을 둡니다(`__init__`).

```python
self.regions = []                  # 영역 dict 목록(3.2). 그린 차례. 영역 dict 는 만든 뒤 바꾸지 않습니다
self.region_serial = 0             # 영역 번호 'r<n>' 의 n(되돌려도 줄이지 않음. 파일에서 읽으면 3.12)
self.part_source = None            # 'color' | 'draw' | None(사용자가 고른 적 없음). 읽는 쪽은 _part_source(3.3)
self.region_file = None            # {'name', 'state', 'message'}(4.4) 또는 None(regions_dir 없음·아직 SHA 모름)
self.region_file_owned = False     # 이 세션이 그 파일을 읽었거나 썼는지(덮어쓰기 막기, 3.12, C-02)
self.region_file_backup = False    # loaded_some 파일을 처음 덮어쓰기 전에 .bak 를 만들었는지(3.12, C-13)
self.parts_cache = None            # 직접 그림의 주인·값 캐시(3.5)
```

- `snapshot()` 의 키(`scale, settings, analysis, user_excluded`)는 바꾸지 않습니다.
- 영역은 분석과 무관한 원본 좌표 자료입니다. 그래서 분석·설정을 되돌려도 영역은 그대로이고, 주인만 지금 분석으로 다시
  정합니다.
- 레시피를 바꿔도 영역은 지우지 않습니다.
  - 보관본 레시피가 배 레시피가 아닌 동안에는 보이지도 내보내지도 않습니다(3.11).
  - 다시 배 레시피로 분석하면 그대로 보입니다.

### 3.2 영역 dict [약속] (C-08)

세션 안의 꼴(바꾸지 않는 값):

```python
{"id": "r3", "points": <numpy float64 (n, 2) 배열, setflags(write=False)>, "drawn_at": "2026-12-20T15:30:12+09:00"}
```

- 만든 뒤에는 어느 키도 바꾸지 않습니다. 그래서 목록·기록·캐시가 같은 dict 를 사본 없이 나눠 가집니다.
- 꼭짓점을 파이썬 [x, y] 목록 대신 읽기 전용 numpy 배열로 둡니다. 한 점에 16 바이트입니다(파이썬 목록이면 약 120
  바이트[어림]).
- 주인(`object`·`overlap_px`·다른 물체와 겹친 픽셀)은 dict 에 두지 않고 `parts_cache['owners']` 에 둡니다(3.5). 기록에
  든 영역에는 주인 값이 없으므로 '기록의 주인 값을 믿을지'를 따질 일이 없습니다.
- 화면·파일로 보내는 꼴(보기)은 응답을 만들 때 합칩니다:

```python
{"id": "r3", "points": [[x, y], ...], "object": 5 | None, "overlap_px": 1234, "drawn_at": "..."}
```

  - `object`·`overlap_px` 는 지금 보관본(img.analysis)의 라벨로 정한 주인입니다. 분석 전이면 None·0 입니다.

### 3.3 배 재는 법 `part_source` [약속]

- 읽는 쪽은 언제나 `_part_source(img, recipe)` 를 씁니다:
  `img.part_source` 가 있으면 그 값, 없으면 `recipe['parts']['default_source']`. recipe 에 parts.kind 'embryo' 가
  없으면 None.
  - 이 함수는 계산만 하고 `img.part_source` 에 쓰지 않습니다. GET(`/api/images/<id>`, `/result`)은 상태를 바꾸지
    않습니다(C-21).
  - `img.part_source` 를 쓰는 곳은 둘뿐입니다: `/regions` 의 `set_source`(기록 한 줄, 판 번호 +1)와, 영역 파일에서 영역을
    하나 이상 읽었을 때(3.12, 'draw'. 사진을 처음 읽는 작업 안에서이고 그 작업이 판 번호를 올림).
- 바꾸는 길은 `POST /regions` 의 `set_source` 하나이고(4.1), 기록 한 줄을 남깁니다.
- 작업을 만들지 않고 'stale' 로 만들지도 않습니다.
  - 색으로 값은 분석 때 이미 셌고(3.4), 직접 그림 값은 영역으로 셉니다.
  - 그래서 고르는 즉시 그 값을 보입니다.
- 어느 레시피의 parts 를 보는지는 3.11 입니다.

### 3.4 분석 때(보관본) [약속]

`_analysis_steps` 에서 `engine.analyze_image(...)` 를 부른 뒤, **분석에 쓴 레시피(보관본에 넣을 `recipe` 사본)에 parts
가 있을 때만** 다음을 합니다.

- 기존 부르기의 키(`BASE_ANALYZE_KWARGS`)는 바꾸지 않습니다. 엔진에 넘기는 표본은 `_engine_samples` 그대로이고, 그
  함수가 빈 '배' 범주를 뺍니다(3.7, C-01).
- 진행 글 하나를 더합니다: "부분 영역을 재고 있습니다".
- embryo
  - `measure_embryo_color(labels, cat, res['category_names'], parts['category'], mm_per_px)` 를 부릅니다(labels·cat 을
    버리기 전, `res.pop` 한 뒤의 지역 변수로).
  - 그리고 `part_outlines` 로 배 조각 윤곽을 만듭니다(상한 300000 꼭짓점, C-12).
  - img.regions 가 있으면 새 라벨(메모리에 있음)로 모든 영역의 주인을 다시 정하고 직접 그림 값을 셉니다.
    결과는 `parts_cache` 에 넣습니다(3.5). 분석이 도는 동안 `/regions` 는 409 `busy` 이므로 영역이 바뀌지 않습니다.
- lumen: `measure_lumen(labels, mm_per_px, fill_used=조건의 fill, edge_labels=flags 에 'edge' 가 있는 번호)` 와 강 윤곽을
  만듭니다.
- 보관본 dict 에 키 `parts` 를 더합니다(parts 레시피만).

```python
arch["parts"] = {"kind": "embryo"|"lumen", "category": "배"|None,
                 "rows": {번호: 2.6/2.7 행},          # embryo 는 '색으로' 값, lumen 은 강 값
                 "outlines": {번호: [다각형, ...]},     # embryo 색으로 배 조각, lumen 강
                 "outlines_cut": 0,                    # 상한 때문에 넣지 않은 조각 수(C-12)
                 "warnings": [...],                    # 2.8 가운데 분석 때 정해지는 것(색으로 쪽·줄기 쪽)
                 "category_present": bool}             # embryo: 분석 범주에 '배'가 있었는지
```

- `res` 자체(보관본 result)에는 키를 더하지 않습니다.
- 이렇게 하면 export 항목의 'result' 가 바뀌지 않습니다. 부분 영역 값은 export 항목의 새 키로 넘깁니다(5.8).
- `fresh`(지금 사진이 아니어서 원본을 새로 읽은 분석)이고 `img.sha256` 이 처음 정해지거나 바뀌면, 같은 잠금 안에서
  `_attach_region_file(img)` 를 부릅니다(3.12, C-02).

### 3.5 직접 그림의 주인·값 캐시 [약속]

```python
img.parts_cache = {"aid": 보관본 번호, "key": 영역 id 의 tuple(그린 차례),
                   "owners": {영역 id: {"object": 번호|None, "overlap_px": int, "others": {번호: px}, "on_excluded": bool}},
                   "rows": {번호: 2.6 행}}
```

- 영역 dict 는 바뀌지 않으므로(3.2) 영역 목록이 같은지는 id 의 tuple 로 봅니다.
- `_drawn(img)`(주인과 값을 함께 돌려줌)
  - `parts_cache` 의 aid 가 지금 분석과 같고 key 가 같으면 그대로 씁니다.
  - 아니면 다시 셉니다.
    - 분석이 달라진 경우: 모든 영역의 주인을 다시 정하고 모든 물체를 다시 셉니다. 압축본 전체를 한 번 풉니다
      (9900×14000 에서 0.52 s, 2.11. 잠금 안에서 함. 되돌리기로 다른 보관본에 갈 때 한 번).
    - 영역만 달라진 경우: 새로 생긴 영역의 주인만 정하고, 주인이 바뀐 물체(옛·새)만 다시 셉니다. 필요한 줄 범위를 하나로
      묶어 unpack_rows 를 한 번 부릅니다.
- 압축본만 씁니다. 캐시에 라벨 영상을 두지 않습니다(R-05 그대로).
- 지금 보는 사진이어도 `_cache['labels']` 는 늘 None 입니다.
- s(mm/px)는 지금 보관본의 `arch['mm_per_px']` 입니다(2.6, C-17).
- 내보내기(C-21): `_export_item`(잠금 안)은 영역 목록의 얕은 사본과, 캐시가 지금 분석·영역과 맞으면 그 `rows`·`owners`
  사본만 넣습니다. 맞지 않으면 None 을 넣고, `_export_work`(잠금 밖, 작업 안)에서 `functools.partial(unpack_rows,
  packed)` 로 셉니다. 잠금을 쥔 채 압축본 전체를 풀지 않습니다.

### 3.6 되돌리기 기록 [약속] (C-08)

새 기록 kind 둘입니다. 기존 kind 의 `before`·`after` 키를 쓰지 않습니다. 쓰면 `_referenced` 가 dict 로 보고 `.get` 을
부르다 깨집니다.

| kind | 글(`text`) | 담는 키 |
|---|---|---|
| `regions` | 더하기: `_label_text([주인], "영역 그리기")` 예 "5번 영역 그리기" / 물체 지우기: `_label_text(labels, "영역 지우기")` / 주인 없는 것 지우기: `"주인 없는 영역 지우기(%d개)"` / 모두: `"영역 모두 지우기(%d개)"` | `op`: `"add"` 또는 `"remove"`, `items`: `[(자리, 영역 dict), ...]`(자리 오름차순) |
| `part_source` | `"배 재는 법: 색으로"` 또는 `"배 재는 법: 직접 그리기"`(바뀐 뒤 값) | `source_before`, `source_after` |

- 기록에는 바뀐 것만 둡니다. add 는 더한 영역 하나와 그 자리(목록 끝), remove 는 지운 영역들과 원래 자리입니다. 영역
  목록 전체의 사본을 두지 않습니다.
  - 영역 dict 는 바뀌지 않으므로 사본 없이 같은 dict 를 가리킵니다(깊은 사본도 얕은 사본도 만들지 않음).
  - 앞으로(`forward`): add → 그 자리에 넣음, remove → 그 id 들을 뺌. 뒤로: 반대.
  - 기록의 차례가 한 줄이므로 앞으로·뒤로 할 때 목록 상태는 언제나 그 기록을 만들 때와 같습니다. 그래서 자리 그대로
    넣으면 됩니다. 「엔진」은 넣기 전에 자리가 목록 길이 이하인지, 뺄 id 가 목록에 있는지 assert 로 봅니다.
- 메모리 [어림]: 기록이 붙잡는 영역은 지금 목록에 없는 것(지운 영역)뿐입니다. 2000개를 모두 지우고 다시 2000개를
  그리면 앞의 '모두 지우기' 기록은 100단계 밖으로 밀려나므로, 붙잡히는 영역은 대략 4000개(지금 2000 + 지운 2000)를
  넘지 않습니다. 꼭짓점 상한(1000)에서도 4000 × 1000 × 16 바이트 = 64 MB 이고, 보통(영역 수백 개, 꼭짓점 수십 개)은
  1 MB 아래입니다.
- `_apply(img, entry, forward)` 에서 이 두 kind 를 `exclude/include` 처럼 맨 앞에서 처리합니다.
  - 스냅숏을 쓰지 않습니다.
  - `img.regions` 또는 `img.part_source` 를 바꾸고 `["regions"]` / `["part_source"]` 를 돌려줍니다.
  - regions 이면 영역 파일도 다시 씁니다(4.4).
- `_push` 의 100단계·보관본 10개 규칙은 그대로입니다. 새 기록은 보관본을 붙잡지 않습니다.
- 바뀐 것 목록(`changed`)에 새 값 `regions`·`part_source` 가 나올 수 있습니다. 부분 영역 레시피 사진에서만 그렇습니다.

### 3.7 표본색과의 관계 [약속] (C-01, C-09)

빈 '배' 범주를 다루는 곳은 둘이고, 서로 다른 입력으로 정합니다.

1. **분석 엔진에 넘기는 표본(보관본 자료만으로 정함, C-01)**
   - `_engine_samples_of(r, settings)` 안에서, `r` 에 `parts.kind == 'embryo'` 가 있고 `parts.category` 범주에 점이
     하나도 없으면 그 범주를 samples dict·background 목록에서 뺍니다. 그 밖은 지금 그대로입니다.
   - 입력은 레시피 사본과 설정뿐입니다(part_source·사진 상태를 보지 않음). 분석 때(`_analysis_steps`: 지금 레시피·기다리는
     설정)와 내보낼 때(`_export_color_entry`: 보관본 레시피·보관본 설정)가 같은 함수·같은 꼴의 입력을 쓰므로, 내보낼 때
     다시 센 범주 이름 목록이 분석 때와 같습니다. 그래서 `classify_by_samples` 의 "범주 '배' 에 표본색이 없습니다"
     ValueError 도, category_mismatch 도 나지 않습니다.
   - Phase 5 레시피에는 parts 가 없으므로 결과가 그대로입니다. 배 레시피를 '색으로' 쓸 때는 빈 '배' 범주로 분석할 수
     없으므로(아래 2) 이 규칙이 닿지 않습니다.
   - `_export_color_entry` 의 `samples`(분석 조건의 표본 줄)는 지금처럼 설정의 모든 범주를 적습니다. '배' 가 점 0개로
     적히는 것이 사실 그대로이기 때문입니다.
2. **모자란 범주(분석을 막는지, C-09)**
   - 새 함수 `_missing_for(recipe, settings, source)`: `_samples_missing(settings['samples'])` 에서, recipe 가 배
     레시피이고 source 가 'draw' 이면 `parts.category` 를 뺍니다. 그 밖은 `_samples_missing` 과 같습니다.
   - 부르는 다섯 곳 모두 이 함수로 바꿉니다. source 는 `self._part_source(img, 그 설정의 레시피)` 입니다.

     | 자리(23108ed 의 줄) | 바꿀 것 |
     |---|---|
     | `_settings_view`(1027) | 새 키워드 인자 `source=None` 을 받아 `samples_missing` 에 씀. 부르는 세 곳(1098·1824·2004)이 img 로 정한 source 를 넘김 |
     | `request_analysis`(1612) | `missing = self._missing_for(recipe, current, source)` |
     | `_can_analyze(settings)`(1817) | `_can_analyze(settings, source=None)`. 부르는 두 곳(1836·1846)이 img 로 정한 source 를 넘김 |
     | `_recipe_change_view`(1826) | `missing` 에 같은 함수 |
     | `/samples` 답(2002) | `missing` 에 같은 함수 |

     source=None 이면 `_samples_missing` 과 같으므로 Phase 5 사진의 답은 바뀌지 않습니다.
   - `/regions` 의 `set_source` 답에도 `missing`(바뀐 뒤 source 로 센 것)과 `settings`(`_settings_view`)를 넣습니다
     (4.2). 그래야 화면의 [분석] 단추가 곧바로 켜지거나 꺼집니다.
   - [약속] 화면의 `missingCategories(samples)` 는 같은 규칙을 따릅니다: `state.info.parts` 가 있고 `kind === 'embryo'`,
     `source === 'draw'` 이면 `parts.category` 를 뺍니다(6.3). 서버 답의 `missing`·`samples_missing` 이 기준이고, 화면은
     기다리는 표본(samples_pending)을 보일 때처럼 서버 목록이 없는 때에만 같은 규칙으로 셉니다. [분석] 단추·
     leavePick 자동 분석·표본색 칸의 '모자람' 표시 셋이 모두 이 함수를 지납니다(3392·3710·5723 행).
3. **직접 그리기에서 '배' 표본이 낟알 윤곽에 주는 영향(C-09)**
   - '배' 표본이 없으면 배 자리 픽셀은 가장 가까운 다른 범주(배유 또는 배경)로 분류됩니다. 배 색이 배경에 더 가까우면
     낟알 가장자리의 배가 낟알(분모)에서 빠질 수 있습니다.
   - 그래서 직접 그리기 안내(`TEXT.drawSamplesHint`, 6.8)에 이것을 적고, add 답에 `region_clip`(채운 픽셀 수, 그 가운데
     주인 물체 픽셀 수)을 넣습니다. 남은 픽셀이 채운 픽셀의 80 % 아래이면 화면이 `TEXT.regionClipped` 로 알립니다
     (80 % 는 [어림] 기준, 값은 바꾸지 않음).
- '배' 범주의 이름 바꾸기·지우기는 `POST /samples` 에서 400 `part_category_fixed` 로 막습니다.
  - 레시피 parts.category 가 이름을 가리키기 때문입니다.
  - 표본 찍기·지우기는 됩니다.
- 줄기 단면은 범주 더하기('염색 조직')·이름 바꾸기·지우기 모두 Phase 5 그대로입니다.

### 3.8 상태(stale)

영역 그리기·지우기, 배 재는 법 바꾸기는 `status()` 를 바꾸지 않습니다(stale 판정 키에 넣지 않음). 분석 결과(라벨)는
그대로이고, 값만 다시 셉니다.

### 3.9 원본이 바뀐 사진

- [다시 읽기]로 원본 SHA-256 이 바뀌면(`_reset_changed`) 그 사진의 영역 관련 상태를 비웁니다.
  - `img.regions`, `region_serial`, `parts_cache`, `part_source`, `region_file`, `region_file_owned`,
    `region_file_backup` 을 처음 값으로 둡니다. 기록은 `_reset_changed` 가 이미 모두 지웁니다.
  - 그 뒤 `_load_work` 가 새 SHA 를 넣은 직후 `_attach_region_file(img)` 를 부릅니다(3.12).
- 옛 파일은 이름에 옛 SHA 가 들어 있으므로 덮어쓰지 않습니다.

### 3.10 응답 키: 엄격 키 시험 지키기 [약속]

- 기존 시험(부록 C)은 종자 형태·표본색 레시피 흐름의 응답 키 집합을 글자 그대로 잽니다.
- 그래서 새 키는 **지금 설정의 레시피나 보관본 레시피에 parts 가 있을 때만** 넣습니다(어느 쪽을 보는지는 3.11).
- `/api/state` 의 맨 위 키 `regions_dir` 는 `part_recipes=True` 일 때만 넣습니다.

| 응답 | 더하는 키(부분 영역 사진만) | 넣는 조건 |
|---|---|---|
| `/api/state` recipes[] 와 `recipe` | `parts`(레시피 파일의 parts 사본) | 그 레시피에 parts 가 있을 때 |
| `/api/state` 맨 위 | `regions_dir`(절대 경로 또는 None) | part_recipes=True |
| `/api/images/<id>` | `parts`(4.5 의 info 꼴) | 지금 설정 레시피 또는 보관본 레시피에 parts |
| `/result` | 맨 위 `parts`(4.5), columns 의 부분 영역 열, rows[].values 의 그 값, rows[].`part` | 보관본 레시피에 parts |
| edit·undo·redo 응답 | `regions`, `parts`, `values`, `region_file`(4.2 와 같은 뜻) | 보관본 레시피에 parts |
| `/regions` 응답 | 4.2 | 언제나 |

`_edit_view` 는 보관본 레시피를 보고 위 키를 붙입니다. 종자 형태 사진의 undo 응답은 지금과 같은 키입니다.

### 3.11 어느 레시피를 따르는지 [약속] (C-05)

사진에는 레시피가 둘 있을 수 있습니다: 지금 설정의 레시피(`_photo_settings(img)['recipe']`, 다음 분석에 씀)와 지금
보관본의 레시피(`arch['recipe']`, 보이는 값을 만든 것). 둘이 다르면 사진은 stale 입니다(Phase 5 규칙).

| 하는 일 | 따르는 레시피 |
|---|---|
| 부분 영역 값·열(`/result`, 내보내기), 주인 정하기, 경고 | 보관본 레시피 |
| 영역 더하기·지우기(`add`·`remove`·`clear_*`) | 보관본 레시피가 배 레시피이고, **지금 설정 레시피 id 가 보관본 설정의 레시피 id 와 같을 때만**. 다르면 409 `parts_recipe_stale` |
| 배 재는 법 고르기(`set_source`) | 지금 설정 레시피(다음 분석의 '배' 표본이 필요한지를 정하므로 분석 전에도 고를 수 있어야 함) |
| 모자란 범주(3.7 의 2) | 지금 설정 레시피 |

- 보기: 종자 형태로 분석한 뒤 '배 면적비'로 바꿨는데 '배' 표본이 없어 다시 분석하지 못한 사진
  - `/result` 에는 부분 영역 열이 없습니다(보관본은 종자 형태).
  - `set_source 'draw'` 는 됩니다. 그러면 '배' 가 모자란 범주에서 빠져 [분석]이 켜집니다.
  - `add` 는 409 `not_part_recipe` 입니다(보관본에 parts 가 없음).
- 보기: 배로 분석한 뒤 종자 형태로 바꾼 사진(stale)
  - `/result` 에는 배 열이 그대로 있습니다(보관본).
  - `add` 는 409 `parts_recipe_stale`, `set_source` 는 409 `not_part_recipe` 입니다.
- 화면도 같은 기준을 씁니다: info.parts 의 `analysis_kind`(보관본 parts.kind 또는 None)와 `recipe_stale`(위 id 가
  다른지)로 [영역 그리기]·지우기 단추를 켜고 끕니다. 배 재는 법 단추는 `kind`(지금 설정 레시피의 parts.kind)로 보입니다.

### 3.12 영역 파일 붙이기 `_attach_region_file(img)` [약속] (C-02, C-13, C-18)

`img.sha256` 이 None 에서 값으로 바뀌거나 다른 값으로 바뀌는 **모든 자리**에서 같은 잠금 안에서 부릅니다.

| 자리 | 언제 |
|---|---|
| `_load_work` | `img.sha256 = digest` 바로 뒤, `first` 이거나 SHA 가 바뀌었을 때(다시 읽기 포함) |
| `_analysis_steps` | `fresh` 가지에서 `img.sha256 = fresh["sha256"]` 바로 뒤(보지 않던 사진을 분석, 폴더에 축척 적용 뒤 분석 등) |

하는 일(regions_dir 가 None 이면 아무것도 하지 않고 region_file 은 None):

1. 원본 폴더 검사(C-18): `export.source_out_relation(사진 폴더, regions_dir)` 가 `same`·`out_under_source`·
   `out_made_in_source` 이면 state `in_source` 로 두고 읽지도 쓰지도 않습니다. 원본 폴더에는 쓰지 않는다는 규칙을
   내보내기와 같은 함수로 지킵니다.
2. 같은 세션의 다른 사진 검사(C-02): 이 세션의 다른 ImageState 가 같은 파일 이름(같은 원본 이름 + 같은 SHA 12자리)을
   이미 붙였고 그 state 가 `duplicate`·`in_source` 가 아니면, 이 사진은 state `duplicate` 로 두고 읽지도 쓰지도
   않습니다. 이 사진의 영역은 메모리에만 남습니다. 먼저 붙인 사진을 목록에서 빼도 이 사진은 [다시 읽기] 전까지
   `duplicate` 입니다.
3. 파일 읽기(`regions.read_regions`): 4.4 의 (가)(나)(다)를 따릅니다.
   - (가)이면 영역을 읽고 `region_file_owned = True`.
     - 영역 id 는 `r<양의 정수>` 꼴이고 서로 달라야 합니다. 하나라도 어긋나면 읽은 영역 모두에 차례로 r1, r2, … 를 새로
       매깁니다(파일의 id 는 다음 쓰기 때 바뀜). `region_serial` 은 읽은(또는 새로 매긴) id 의 가장 큰 수입니다(C-13).
     - 영역이 `MAX_REGIONS`(2000)개를 넘으면 앞 2000개만 읽습니다. 넘은 수와 꼭짓점이 맞지 않아 버린 수를 합쳐
       `loaded_some` 으로 알립니다(4.4 표).
     - 영역을 하나 이상 읽었으면 `img.part_source = 'draw'`(3.3).
   - (나)이면 `blocked`, (다)이면 `mismatch`, 파일이 없으면 `none`. 셋 다 `region_file_owned = False`.
4. 쓰기 직전 검사(`_write_region_file(img)`, 받아들인 영역 변경마다):
   - state 가 `in_source`·`duplicate`·`blocked` 이면 쓰지 않고 state·글을 그대로 둡니다.
   - 파일이 있는데 `region_file_owned` 가 거짓이면(붙인 뒤에 다른 프로그램·창이 만든 파일 등) 덮어쓰지 않고 state 를
     `blocked` 로 바꿉니다.
   - state 가 `loaded_some` 이고 `region_file_backup` 이 거짓이면, 처음 덮어쓰기 전에 원래 파일을 같은 폴더의
     `<파일 이름>.bak` 로 복사합니다(이미 있으면 그대로 둠). 읽지 못한 영역이 파일에서 사라지지 않게 하려는 것입니다.
     `.bak` 는 `.json` 으로 끝나지 않으므로 다시 읽을 때 찾지 않습니다(4.4 의 이름 규칙).
   - 쓰기에 성공하면 `region_file_owned = True`, state `saved`. 실패하면 `failed`(메모리의 영역은 그대로).

---

## 4. HTTP API

### 4.1 `POST /api/images/<id>/regions` [약속]

분석 요청과 따로 갑니다.

- 작업(job)을 만들지 않고 다시 세기만 합니다.
- 판 번호(base_version)·409 흐름은 `/edit`·`/samples` 와 같습니다.
- 새 순서 장치는 없습니다. 화면은 표본색과 같은 한 줄 대기열(4.6)을 씁니다.

본문(모두 `base_version` 필수):

| action | 더 받는 키 | 하는 일 |
|---|---|---|
| `add` | `points: [[x, y], ...]` | 2.2 검사 → 주인 정하기 → 영역 더하기 → 값 다시 세기 |
| `remove` | `region_id: "r3"` | 그 영역 지우기 |
| `clear_objects` | `labels: [번호, ...]` | 주인이 그 물체인 영역을 모두 지우기 |
| `clear_orphans` | (없음) | 주인이 없는 영역(지금 분석에서 어느 물체와도 겹치지 않음)을 모두 지우기(C-14) |
| `clear_all` | (없음) | 이 사진의 영역을 모두 지우기 |
| `set_source` | `source: "color"\|"draw"` | 배 재는 법 바꾸기 |

확인 순서

1. body 가 dict 가 아니면 빈 dict 로 봅니다.
2. `_img`(404 `unknown_image`) → `_check_version`(400 `no_version` / 409 `version_conflict`) → `_check_idle`(409 `busy`).
3. action 이 표 밖 → 400 `bad_region_action`.
4. `set_source`(지금 설정 레시피를 봄, 3.11)
   - 지금 설정 레시피에 parts 가 없음 → 409 `not_part_recipe`. parts.kind 가 lumen → 409 `regions_not_for_lumen`.
   - source 가 둘 밖이면 400 `bad_part_source`.
   - 값이 `_part_source(img, 그 레시피)` 와 같으면 바뀐 것 없이 200(판 번호 그대로, changed []).
   - 분석 전에도 됩니다.
5. `add`·`remove`·`clear_*`(보관본 레시피를 봄, 3.11)
   - 분석 전(`img.analysis is None`) → 409 `not_analyzed`.
   - 보관본 레시피에 parts 가 없음 → 409 `not_part_recipe`. parts.kind 가 lumen → 409 `regions_not_for_lumen`.
   - 지금 설정 레시피 id 가 보관본 설정의 레시피 id 와 다름 → 409 `parts_recipe_stale`(C-05).
6. `add`
   - `_part_source(img, 보관본 레시피)` 가 'draw' 가 아니면 409 `draw_not_chosen`.
   - `polygon_problem` 이 코드를 돌려주면 400 `region_<코드>`.
   - 영역 수가 2000개(`MAX_REGIONS = 2000`)이면 409 `too_many_regions`.
   - 주인이 없으면 400 `region_on_excluded`(채운 픽셀이 프로그램이 뺀 물체의 bbox 안) 또는 `region_no_object`(2.3, C-14).
   - id 는 `region_serial += 1` 뒤 `"r%d" % region_serial` 입니다.
7. `remove`: 모르는 region_id → 400 `unknown_region`.
8. `clear_objects`
   - labels 꼴은 `/edit` 과 같게 봅니다(400 `bad_labels`).
   - 결과에 없는 번호는 400 `unknown_label`.
   - 지울 영역이 없으면 바뀐 것 없이 200.
9. `clear_orphans`·`clear_all`: 지울 영역이 없으면 바뀐 것 없이 200.
10. 받아들이면
    - 기록을 남기고 `img.version += 1` 합니다.
    - 영역 파일을 씁니다(3.12 의 4, 4.4). 파일을 쓰지 못해도 바뀐 것은 받아들이고 `region_file.state = "failed"` 로
      알립니다.

### 4.2 응답 [약속]

200 의 본문은 `_edit_view` 의 키에 넷을 더한 것입니다. 열 key 는 5.1 의 id 입니다.

```json
{
  "image_id": "i1", "version": 7, "status": "done", "user_excluded": [], "summary": {...},
  "history": {...}, "changed": ["regions"], "done_text": "5번 영역 그리기", "scale": {...},
  "regions": [{"id": "r1", "points": [[...]], "object": 5, "overlap_px": 812, "drawn_at": "..."}],
  "parts": { /* 4.5 의 /result 맨 위 parts 와 같은 꼴 */ },
  "values": {"5": {"part:embryo_area": 0.512, "part:embryo_pct": 13.2, "...": null}},
  "region_file": {"name": "현미 01.png_3fa2c4d1e9b0.json", "state": "saved", "message": ""},
  "region_clip": {"filled_px": 812, "kept_px": 812},
  "missing": [], "settings": {...}
}
```

- `region_clip` 은 `add` 답에만 있습니다(3.7 의 3, C-09).
- `missing`·`settings` 는 `set_source` 답에만 있습니다(3.7 의 2, C-09). `settings` 는 `_settings_view(…, source=바뀐 뒤)`.
- `parts` 에서 `outlines` 는 `set_source` 답과 `/result` 에만 넣고 다른 `/regions` 답에서는 뺍니다(색으로 배 윤곽은
  영역 요청으로 바뀌지 않으므로 매번 보내지 않음, C-12). 직접 그리기에서는 원래 빈 dict 입니다.

- `values` 는 모든 측정 물체의 부분 영역 열 값입니다(JSON 이라 번호가 글자 키). 화면은 표의 그 칸을 바꿉니다.
- `summary.means` 에도 부분 영역 열의 평균이 있습니다.
- `region_file` 은 regions_dir 가 None 이면 None 입니다.
- add 에서 받은 점이 주인 말고 다른 물체와도 겹쳤으면 `parts.warnings` 에 `region_shared` 가 들어 있습니다.

### 4.3 오류 코드와 글 [약속]

모두 `SessionError(code, message, advice, status)` 꼴입니다(`_err` 표에 더함). 글은 '무엇이 안 됐는지 + 할 일'
(DESIGN 7장)이고, 느낌표를 쓰지 않습니다.

| 코드 | 상태 | message | advice |
|---|---|---|---|
| `not_part_recipe` | 409 | 이 사진의 레시피는 부분 영역을 재지 않습니다. | '배 면적비' 레시피를 고른 뒤 그려 주십시오. |
| `regions_not_for_lumen` | 409 | 줄기 단면은 강을 자동으로 찾으므로 영역을 그리지 않습니다. | 강이 이상하면 구멍 메우기가 꺼져 있는지 확인하고 다시 분석해 주십시오. |
| `bad_region_action` | 400 | 영역 요청의 종류를 알 수 없습니다. | 화면을 새로 고친 뒤 다시 해 주십시오. |
| `bad_part_source` | 400 | 배 재는 법은 '색으로'나 '직접 그리기'여야 합니다. | 화면을 새로 고친 뒤 다시 골라 주십시오. |
| `draw_not_chosen` | 409 | 지금은 배를 색으로 잽니다. | [직접 그리기]를 고른 뒤 그려 주십시오. |
| `region_bad_points` | 400 | 영역의 꼭짓점 목록이 맞지 않습니다. | 다각형을 다시 그려 주십시오. |
| `region_too_few_points` | 400 | 꼭짓점이 3개보다 적어 영역을 닫을 수 없습니다. | 꼭짓점을 3개 이상 찍은 뒤 닫아 주십시오. |
| `region_too_many_points` | 400 | 꼭짓점이 1000개보다 많습니다. | 영역을 나눠 그려 주십시오. |
| `region_point_outside` | 400 | 사진 밖에 찍은 꼭짓점이 있습니다. | 사진 안에서만 꼭짓점을 찍어 주십시오. |
| `region_self_cross` | 400 | 다각형의 변이 서로 엇갈렸습니다. | 변이 엇갈리지 않게 다시 그려 주십시오. |
| `region_empty` | 400 | 다각형 안에 든 픽셀이 없습니다. | 조금 더 크게 그려 주십시오. |
| `region_no_object` | 400 | 그린 영역이 어느 물체와도 겹치지 않습니다. | 배를 잴 낟알 위에 그려 주십시오. |
| `region_on_excluded` | 400 | 프로그램이 뺀 물체(사진 테두리에 닿음·작음) 위에는 영역을 그릴 수 없습니다. | 그 낟알을 재려면 가장자리 물체 제외나 최소 면적을 바꿔 다시 분석한 뒤 그려 주십시오. |
| `parts_recipe_stale` | 409 | 지금 고른 레시피가 이 결과를 낸 레시피와 다릅니다. | 다시 분석한 뒤 영역을 그리거나 지워 주십시오. |
| `too_many_regions` | 409 | 이 사진의 영역이 2000개입니다. 더 그릴 수 없습니다. | 필요 없는 영역을 지운 뒤 그려 주십시오. |
| `unknown_region` | 400 | 그 영역을 찾지 못했습니다. | 화면을 새로 고친 뒤 다시 해 주십시오. |
| `part_category_fixed` | 400 | '%s' 범주는 배 면적비에 쓰므로 이름을 바꾸거나 지울 수 없습니다. | 다른 범주를 고쳐 주십시오. |

- 기존 코드(`unknown_image`, `no_version`, `version_conflict`, `busy`, `not_analyzed`, `bad_labels`, `unknown_label`)는
  그대로 씁니다.
- 화면은 `e.message + ' ' + e.advice` 를 '부분 영역' 칸의 오류 줄(`parts-error`)에 보입니다.

### 4.4 영역 파일 [약속]

자리와 이름

- 폴더
  - 기본은 `plantimg.app.paths.DEFAULT_REGIONS_DIR = <저장소 뿌리>/영역` 입니다('내 레시피'와 같은 뿌리). `--results` 를
    바꿔도 따라가지 않습니다(B12, C-18).
  - 실행 인자 `--regions DIR` 로 바꿉니다.
  - 시작할 때 `TEXT_REGIONS = "영역 파일 폴더: %s"` 를 '내 레시피' 줄 다음에 한 줄 알립니다.
  - `.gitignore` 에 `영역/` 을 더합니다.
- 원본 폴더에는 쓰지 않습니다(C-18).
  - 사진마다 `export.source_out_relation(사진 폴더, regions_dir)` 로 봅니다. `same`·`out_under_source`·
    `out_made_in_source` 이면 그 사진의 영역 파일은 읽지도 쓰지도 않고 state `in_source` 로 알립니다(3.12 의 1).
    결과 폴더를 고르는 규칙(결정 P4-13)과 같은 함수·같은 판정입니다.
  - 그 밖(사진 폴더의 두 단계 이상 아래이고 가는 길의 폴더가 이미 있음 등)이면 씁니다. 사진 폴더 자체에는 아무것도
    생기지 않기 때문입니다.
- `Session(regions_dir=None)` 이면 파일을 읽지도 쓰지도 않습니다. 시험의 기본값이고, Phase 5 D12 와 같은 까닭입니다.
- 파일 이름: `<원본 파일 이름(확장자 포함)>_<SHA-256 16진 앞 12자리>.json`. 예: `현미 01.png_3fa2c4d1e9b0.json`.
  - 사진마다 한 파일입니다. 같은 내용·같은 이름의 사진을 다른 폴더에서 열면 같은 파일 이름이 됩니다. 한 세션 안에서는
    먼저 붙인 사진 하나만 그 파일을 쓰고, 나중 사진은 `duplicate` 입니다(3.12 의 2, C-02).
  - 이름이 같고 내용이 다른 사진은 다른 파일입니다(덮어쓰지 않음).
  - (다)의 '이름만 같은 파일'은 정규식 `^<re.escape(원본 이름)>_[0-9a-f]{12}\.json$` 으로만 찾습니다. 그래서 `.bak`
    (3.12 의 4)·임시 파일은 찾지 않습니다.

꼴(`format: plantimg.regions/1`)

```json
{
  "format": "plantimg.regions/1",
  "image": {"name": "현미 01.png", "sha256": "<64자리>", "width": 4000, "height": 3000},
  "recipe": {"id": "embryo_area", "name": "배 면적비"},
  "part": "배",
  "coordinates": "원본 픽셀 좌표입니다. 픽셀 (열 c, 행 r)은 [c, c+1) × [r, r+1)입니다. 꼭짓점을 차례로 이은 닫힌 다각형이고 마지막 꼭짓점 다음은 첫 꼭짓점입니다. 픽셀 중심이 다각형 안에 드는 픽셀을 영역으로 셉니다.",
  "analysis": {"analyzed_at": "...", "settings": {"split": false, "...": "..."}},
  "saved_at": "2026-12-20T15:30:12+09:00",
  "program": {"name": "plantimg", "version": "0.4.0"},
  "regions": [{"id": "r1", "object": 5, "points": [[812.25, 300.5], [830.0, 301.75], [825.5, 340.0]], "drawn_at": "..."}]
}
```

- `object` 는 저장할 때의 분석에서 정한 주인입니다(학습 자료에서 물체를 찾는 단서). `analysis` 는 그 분석의 시각·설정
  사본이고, 분석 전이면 None 입니다.
- [약속] `analysis.settings` 는 보관본 설정의 깊은 사본에서 `samples[].points[]` 마다 `image_id` 키를 뺀 것입니다.
  내보내기의 `_export_color_entry` 가 `samples` 를 만드는 규칙(`{k: v for k, v in p.items() if k != "image_id"}`)과
  같습니다. 세션 안 번호(i1, i2 …)는 다음 실행에서 뜻이 없기 때문입니다(C-18). 시험으로 파일에 `image_id` 글자가 없는지
  봅니다.
- 쓰기(3.12 의 4 검사를 지난 뒤)
  - 받아들인 영역 변경마다(더하기·지우기·되돌리기·다시 하기) 같은 폴더의 임시 파일에 쓴 뒤 `os.replace` 로 바꿉니다.
  - 인코딩은 utf-8, `ensure_ascii=False`, `indent=1`, 끝에 줄바꿈 하나입니다.
  - 영역이 0개가 되면 파일을 지웁니다(빈 파일을 남기지 않음). 지우기도 쓰기와 같은 검사를 지납니다(이 세션이 읽거나
    쓴 파일만 지움, loaded_some 이면 먼저 .bak).
  - 폴더가 없으면 만듭니다.
- 읽기(3.12 의 3)
  - (가) `<이름>_<sha12>.json` 이 있고 JSON 이 맞으며 `image.sha256` 이 이 사진과 같으면 영역을 읽습니다.
    - 점마다 2.2 검사를 다시 합니다. 틀린 영역은 버리고 그 수를 알립니다.
    - 2000개를 넘는 영역은 앞 2000개만 읽습니다(C-13).
    - id 와 region_serial 은 3.12 의 3 입니다(C-13).
    - 주인은 분석 뒤에 정합니다.
  - (나) (가)의 파일은 있지만 JSON 이 깨졌거나 sha256 이 다르면 읽지 않습니다.
    - 그 파일을 덮어쓰지 않도록 `state = "blocked"` 로 둡니다.
    - 이 사진의 영역 변경은 메모리에서만 받아들이고, 저장 때마다 같은 알림을 보입니다.
  - (다) (가)의 파일은 없고 이름만 같은 파일(위 정규식)이 있으면 `state = "mismatch"` 로 알립니다.
    새로 그리면 이 사진의 SHA 로 새 파일을 씁니다.
- 사진 알림
  - `/api/images/<id>` 의 `parts.region_file`, 그리고 `/result` 맨 위 parts 의 `region_file` 로 보냅니다.
  - 상태와 글은 아래 표와 같습니다.

| state | message |
|---|---|
| `none` | ""(아직 파일 없음) |
| `loaded` | "저장해 둔 영역 %d개를 읽었습니다." |
| `loaded_some` | "저장해 둔 영역 %d개를 읽었습니다. 읽지 않은 영역이 %d개 있습니다(꼭짓점이 맞지 않음 %d개, 한 사진 상한 2000개를 넘음 %d개). 원래 파일은 처음 저장할 때 '.bak' 로 남깁니다." |
| `saved` | "" |
| `mismatch` | "이름이 같은 사진의 영역 파일이 있지만 사진 내용이 달라 읽지 않았습니다." |
| `blocked` | "영역 파일 '%s'을(를) 읽지 못했거나 이 프로그램이 읽은 적이 없는 파일이라 덮어쓰지 않았습니다. 파일을 옮기거나 지운 뒤 다시 그려 주십시오." |
| `in_source` | "영역 파일 폴더가 원본 사진 폴더 안이라 영역을 파일에 저장하지 않습니다. 프로그램을 --regions 로 다른 폴더를 정해 다시 실행해 주십시오." |
| `duplicate` | "같은 사진('%s')을 다른 폴더에서도 열어 그 사진이 이 영역 파일을 씁니다. 이 사진의 영역은 파일에 저장하지 않습니다." |
| `failed` | "영역을 파일에 저장하지 못했습니다(%s). 이번 영역은 프로그램을 닫기 전까지만 남습니다." |

영역 파일 읽기·쓰기는 새 모듈 `plantimg/app/regions.py` 에 둡니다.

- 함수: `file_name(name, sha256)`, `read_regions(folder, name, sha256)` → `(regions, state, message, counts)`,
  `write_regions(folder, record)`, `remove_regions(folder, name, sha256)`, `backup_regions(folder, name, sha256)`.
- 시험: 한글 경로에서 써도 됩니다(open 은 파이썬 내장이라 cv2 함정이 없음).

### 4.5 다른 응답에 더하는 키 [약속]

`/result` 맨 위 `parts`(보관본 레시피에 parts 가 있는 사진만, 3.11):

```json
{
  "kind": "embryo",
  "source": "color",
  "category": "배",
  "color_ready": true,
  "outlines": {"5": [[[x, y], ...]]},
  "outlines_cut": 0,
  "regions": [ /* 3.2 */ ],
  "region_file": {"name": "...", "state": "loaded", "message": "..."},
  "warnings": [ /* 2.8 */ ],
  "counts": {"objects": 3, "with_part": 3, "regions": 4, "orphans": 0, "multi_piece": 0}
}
```

- `outlines` 는 지금 보이는 값의 영역입니다.
  - embryo 색으로: 배 조각 윤곽(정수 모서리 좌표).
  - embryo 직접 그리기: 빈 dict. 화면은 `regions` 의 다각형을 그립니다.
  - lumen: 강 윤곽.
- 윤곽 크기(C-12)
  - `outline_polygons` 는 방향이 바뀌는 곳에만 꼭짓점을 둡니다(measure.py 설명). 그래서 한 직선 위의 꼭짓점은 이미
    없고, 남은 꼭짓점은 픽셀 계단의 모서리입니다.
  - [돌려 봄] 9900×14000 에 배(61×49 px 타원) 900개: 꼭짓점 118,800개(배 하나 132개), 윤곽 0.66 s, 이 dict 를 JSON 으로
    쓰면 1.45 MB(공백 없는 꼴)·1.68 MB(기본 꼴)(부록 A-7). 번짐으로 조각이 낟알마다 8~10개가 되면 더 늘어납니다.
  - 서버는 꼭짓점 합이 `MAX_PART_OUTLINE_VERTICES`(300000)를 넘기 전까지만 넣고(2.9 의 `part_outlines`), 넣지 않은 조각
    수를 `outlines_cut` 에 적고 알림 `part_outlines_cut` 을 냅니다. 화면(viewer)의 상한도 같은 300000 이므로 viewer 가
    말없이 버리는 일이 없습니다(6.4).
  - 「엔진」은 9900×14000 합성 장면(낟알 900, 번짐 σ 1·잡음 3)으로 /result 의 바이트 수, 꼭짓점 수, 응답 시간을 재어
    보고합니다. /result 가 5 MB 를 넘으면 `/outlines` 처럼 2진 경로(`GET /api/images/<id>/part-outlines`, encode_outlines
    와 같은 꼴에 조각마다 한 항목)로 옮기는 안을 보고에 적고 이번에는 만들지 않습니다(8장).
- Phase 5 의 맨 위 키 `categories`·`category_overlay` 는 배 레시피에서도 그대로 있습니다. `_color_info` 의 ratios 를
  바꾸지 않기 때문입니다(C-03). 그래서 [색 범주] 겹쳐 보기와 범례로 '색으로' 분류를 눈으로 확인할 수 있습니다.
- lumen 이면 `source`·`category`·`regions`·`region_file` 은 None 입니다.
- `color_ready` 는 embryo 에서 보관본의 `category_present` 입니다.
- 2.8 의 경고는 `/result` 의 기존 `warnings` 목록에도 같은 꼴로 넣습니다(화면의 주의 칸이 그대로 보임).
- columns
  - 5.1 의 부분 영역 열을 색 열 뒤, SG 열 앞에 넣습니다.
  - 화면 열 dict 는 BASE_COLUMN_KEYS + `source: "part"`, `part: "embryo"|"lumen"`, `field` 입니다(5.2).
- rows[]: `values` 에 부분 영역 열 값을 넣고, `part: {"pieces": 1|null, "outside_pct": 0.0|null, "regions": 2,
  "has_part": true, "lumen_found": null}` 키를 더합니다(보관본 레시피에 parts 가 있는 사진만). lumen 이면 `pieces`·
  `outside_pct`·`regions` 는 null 이고 `lumen_found` 가 참·거짓입니다.
- `counts.orphans` 가 1 이상이면 화면이 [주인 없는 영역 지우기] 단추를 보입니다(6.3, C-14).
- settings(`/result` 의 settings_view): 키를 더하지 않습니다(엄격 시험 NEW_RESULT_SETTINGS_KEYS).

`/api/images/<id>`(info) 의 `parts`(지금 설정 레시피나 보관본 레시피에 parts 가 있을 때, 3.11):

```json
{"kind": "embryo", "analysis_kind": "embryo", "recipe_stale": false, "source": "draw", "category": "배",
 "n_regions": 4, "n_orphans": 0, "region_file": {...}}
```

- `kind`: 지금 설정 레시피의 parts.kind(없으면 null). `analysis_kind`: 보관본 레시피의 parts.kind(분석 전·없으면 null).
- `recipe_stale`: 분석했고 지금 설정 레시피 id 가 보관본 설정의 레시피 id 와 다른지.
- `source`: `_part_source(img, 지금 설정 레시피)`(embryo 가 아니면 null). 계산만 하고 상태에 쓰지 않습니다(3.3).
- 분석 전에도 있습니다.

### 4.6 순서·판 번호·작업 [약속]

- 서버
  - 영역 요청은 `_check_version`·`_check_idle` 을 지나야 합니다.
  - 분석 작업이 도는 동안에는 409 `busy` 입니다(빼기와 같음).
  - 작업 번호(job_id)는 언제나 None 입니다.
- 화면
  - 영역 요청을 `postSamples` 와 같은 꼴의 `postRegions(body)` 로 보냅니다.
    - `busyBegin('regions')`, `base_version: state.version`.
    - `version_conflict` 이면 `adoptConflict` 하고, 오류 글은 '부분 영역' 칸에 보입니다.
  - 다각형을 닫는 동안 앞 요청이 가는 중이면 닫은 다각형을 대기열(`regionQueue`, 5개까지)에 넣습니다.
    - 한 번에 하나씩 보냅니다(`regionDraining` 이 참인 동안). 표본 찍기의 pickQueue(UI-09)와 같은 방식입니다.
    - 다른 사진으로 옮기거나 그리기를 끝내면 대기열을 비웁니다.
    - 대기열이 가득 차면 닫지 않고 그리던 점을 그대로 둔 채 `TEXT.regionBusy` 를 알립니다(점을 버리지 않음).
  - 되돌리기·다시 하기(C-07): `deferHistory(kind)` 와 `runDeferredHistory()` 의 '기다리는 중' 판정에
    `regionDraining || isBusy('regions')` 를 더합니다. 영역 요청의 답을 기다리는 동안 누른 Ctrl+Z·Ctrl+Y 는 옛 판 번호로
    나가지 않고, 대기열이 다 빠진 뒤 한 번 합니다. 영역 대기열이 끝나는 자리(`finally`)에서 `runDeferredHistory()` 를
    부릅니다. 영역 요청이 실패하면 `deferredHistory = null` 입니다(표본과 같음).
  - 잠금(C-07): `recipeLocked()`·`samplesLocked()`·분석 시작 조건(`startAnalysis` 를 부르는 단추·Enter·leavePick 자동
    분석)·[레시피로 저장]에 `isBusy('regions') || regionDraining` 을 더합니다. 영역 요청이 가는 동안 레시피·표본·분석이
    옛 판 번호로 나가지 않습니다. 반대로 영역 단추는 `isBusy('samples')`·`pickDraining`·`isBusy('recipe-change')`·
    `isBusy('edit')`·분석 중에 잠급니다.
  - 사용수칙.txt 의 (2)에 한 줄을 더합니다(C-07): "영역 그리기에서 다각형을 빠르게 여러 개 닫으시면 차례로 넣습니다.
    '부분 영역' 칸의 영역 수가 다 늘어난 것을 보고 다음 일을 하십시오."
  - 꼭짓점을 찍는 동안에는 서버에 보내지 않습니다. 닫을 때 한 번 보냅니다.
  - 새 `trackAnalysis` 부르는 곳을 만들지 않습니다. 정적 시험이 세 곳을 잽니다.

---
## 5. 결과표와 내보내기(`plantimg/export.py`)

### 5.1 열 [약속]

자리: 무게중심Y → (색 범주 열·평균색 열, Phase 5) → **부분 영역 열** → (SG 여섯 열). 기존 열의 자리·이름·값은 그대로입니다.
배 열과 줄기 열이 한 내보내기에 함께 있으면(레시피 섞임) 배 열 다음에 줄기 열입니다. {A} 는 `mm2`·`px2`, {L} 은
`mm`·`px` 입니다(COLUMN_SPECS 와 같은 틀).

| id | 시트 1 열 이름 | kind | 엔진 키 | 화면 이름 | 화면 자릿수 | 정의 글(열 정의 formula) |
|---|---|---|---|---|---|---|
| `part:embryo_area` | `배면적_{A}` | area | area | 배면적 | mm 3 · px 0 | 물체 안 배 픽셀 수 × (mm/px)². 배는 '색으로'면 '배' 범주로 분류된 픽셀, '직접 그리기'면 그린 다각형(픽셀 중심이 안에 드는 픽셀)과 물체가 겹친 픽셀입니다. 배가 여러 조각이면 모든 조각을 셉니다. |
| `part:embryo_pct` | `배면적비_%` | percent | pct | 배면적비 | 2 | 배 픽셀 수 ÷ 물체 면적(면적 열을 센 픽셀) × 100. 사진에서 잰 2차원 면적비이고 무게비가 아닙니다. |
| `part:embryo_rest_pct` | `배_배유_면적비_%` | percent | rest_pct | 배/배유 면적비 | 2 | 배 픽셀 수 ÷ (물체 면적 − 배 픽셀 수) × 100. 배유는 낟알에서 배를 뺀 나머지 픽셀입니다. 2차원 면적비이고 무게비가 아닙니다. |
| `part:embryo_feret` | `배길이_Feret_{L}` | length | feret | 배 길이(Feret) | 3 | 배의 가장 큰 8-연결 조각의 ImageJ Feret(최대 캘리퍼 지름)입니다. 배면적·배면적비는 모든 조각으로 셉니다. |
| `part:embryo_minferet` | `배폭_MinFeret_{L}` | length | minferet | 배 폭(MinFeret) | 3 | 배의 가장 큰 8-연결 조각의 ImageJ MinFeret(최소 캘리퍼 지름)입니다. 배면적·배면적비는 모든 조각으로 셉니다. |
| `part:outer_area` | `바깥면적_{A}` | area | outer_area | 바깥 면적 | mm 3 · px 0 | 단면 바깥 윤곽 안의 픽셀 수(강·구멍 포함) × (mm/px)². |
| `part:lumen_area` | `강면적_{A}` | area | lumen_area | 강 면적 | mm 3 · px 0 | 바깥 윤곽 안에서 단면이 아닌 픽셀의 4-연결 덩어리 가운데 가장 큰 것(강)의 픽셀 수 × (mm/px)². 강이 없으면 빈칸. |
| `part:lumen_pct` | `강면적비_%` | percent | lumen_pct | 강면적비 | 2 | 강 픽셀 수 ÷ 바깥 윤곽 안 픽셀 수 × 100(2차원 면적비). 강이 없으면 빈칸. |
| `part:wall_area` | `벽면적_{A}` | area | wall_area | 벽 면적 | mm 3 · px 0 | 바깥면적 − 강면적(강이 없으면 바깥면적). 강이 아닌 작은 구멍(그밖구멍)은 벽에 넣습니다. 면적 열 + 그밖구멍과 같습니다. |
| `part:wall_thickness` | `등가벽두께_{L}` | length | wall_thickness | 등가 벽 두께 | 3 | (√(4·바깥면적/π) − √(4·강면적/π)) ÷ 2. 바깥과 강을 같은 넓이의 원으로 본 두 지름 차의 절반입니다. 강이 없으면 빈칸. |
| `part:other_holes_area` | `그밖구멍_{A}` | area | other_holes_area | 그 밖 구멍 | mm 3 · px 0 | 바깥 윤곽 안의 구멍 가운데 강이 아닌 것의 픽셀 수 합 × (mm/px)². |

- 모든 부분 영역 열은 `summary: True`(영상별 요약에 평균·표준편차)이고, `source: "part"`, `imagej: None` 입니다.
- 값은 엔진 값 그대로입니다(반올림·보정 없음). None 은 빈칸입니다.
- SPEC 7장의 일반 이름 `부분면적_mm2`·`부분면적비` 는 이번에는 열로 두지 않습니다. 배에서 `부분면적 = 배면적`,
  `부분면적비 = 배면적비_% ÷ 100` 입니다. SPEC 7·11장에 이 대응을 적습니다(10장 Q4).
- 배 레시피 사진은 parts.category('배') 범주의 색 범주 열 둘(`배_px`, `배_비율_%`)만 내지 않습니다(C-03, B4).
  - 다른 범주(배유, 사용자가 더한 '착색' 등)의 색 범주 열과 `배경으로분류_px` 는 Phase 5 그대로 냅니다. SPEC 9장 표의
    '배 면적비: 색 범주 선택'과 맞습니다.
  - 화면: `_color_info` 는 바꾸지 않습니다(ratios 그대로. `/result` 의 `categories`·`category_overlay` 가 남아 겹쳐 보기와
    범례가 보임). 열을 빼는 일은 `_arch_columns` 에서만 합니다: 보관본 레시피가 배 레시피이면 `cats` 에서
    parts.category 를 뺀 뒤 `_columns` 에 넘깁니다.
  - 내보내기: `_export_color_entry` 가 배 레시피 사진에만 새 항목 키 `category_hidden: ["배"]` 를 넣습니다(종자 형태·Phase 5
    레시피 사진에는 키가 없음, 엄격 키 시험). `export._prepare_color` 가 이 키를 받아(문자열 목록이 아니면 ValueError)
    `cat_sig` 에서 뺍니다. 그리고 `_color_value` 는 그 사진의 숨긴 범주 칸에 None 을 돌려줍니다(다른 사진의 범주 이름이
    우연히 '배' 여서 열이 생겨도, 배 레시피 사진의 그 칸은 빈칸).
  - `category_samples` 등 QA 칠하기 키는 그대로 넣습니다. 그래서 QA 그림에는 배·배유가 표본색으로 칠해집니다.
- 줄기 단면은 색 범주 열을 냅니다. 분모는 단면(벽) 픽셀이고, 구멍 메우기를 끈 기본값이기 때문입니다.

`export.py` 새 함수·인자:

- `part_column_specs(kinds=())`
  - 부를 때마다 새 dict 를 만듭니다.
  - kinds 는 `("embryo",)`, `("lumen",)`, `("embryo", "lumen")` 가운데 하나이고 차례는 언제나 embryo → lumen 입니다.
- `sheet1_columns(..., parts=())`, `summary_columns(..., parts=())`, `column_definitions(..., parts=())`
  - 새 키워드 인자이고 기본은 빈 튜플이라 지금과 같습니다.
  - 넣는 자리는 색 열 뒤, SG 열 앞입니다(색 열을 넣는 코드 바로 다음에 같은 방식으로 끼움).
- `_formula` 는 `source == "part"` 이면 위 표의 정의 글을 돌려줍니다(단위 글자는 넣지 않음).

### 5.2 화면 열(서버 `_columns`) [약속]

- 화면 열 dict 는 `_color_column` 과 같은 꼴입니다.
  - `{"key": id, "name": 화면 이름, "unit": "mm²"|"px²"|"mm"|"px"|"%", "imagej": None, "digits": 위 표, "group": None,
    "role": None, "kind": kind, "file_name": 시트 1 열 이름, "engine_key": None, "ratio_of": None, "source": "part",
    "part": "embryo"|"lumen", "field": 엔진 키}`
  - 단위 글자는 기존 열과 같은 표기(`mm²` 등)를 씁니다.
- 표에 늘 보이는 열(나머지는 '고른 물체' 칸에서 봄)
  - embryo: `part:embryo_pct`, `part:embryo_rest_pct`
  - lumen: `part:lumen_pct`, `part:wall_thickness`
  - 자리는 색 범주 비율 열 뒤, '비고' 앞입니다(app.js 의 표 열 목록에서 Phase 5 색 열 다음에 같은 방식으로 더함).

### 5.3 영상별 요약

부분 영역 열마다 `평균_<열 이름>`·`표준편차_<열 이름>` 를 냅니다. 내가 뺀 물체와 빈칸은 넣지 않습니다(지금 `_mean_sd`
규칙 그대로).

- 그래서 부분 영역 열은 열마다 평균에 쓴 물체 수가 '개수'보다 적을 수 있습니다(그리지 않은 낟알, 배가 0 이라 길이·폭이
  없는 낟알, 강이 없는 단면). 이것을 분석 조건의 '부분 영역 열 요약 계산' 줄과 json `summary_parts` 에 적습니다(5.5,
  5.6, C-15). SG 열의 'SG 열 요약 계산' 과 같은 방식입니다.

### 5.4 섞임 빈칸 [약속]

- 부분 영역 열은 그 kind 의 사진이 한 장이라도 있을 때만 넣습니다.
- 다른 레시피 사진의 행과 요약에서 그 칸은 빈칸입니다.
- 사진의 '부분 영역 열 값' 표지(`part_sig`)는 그 사진의 kind 하나입니다. 부분 영역 레시피가 아니면 None 입니다.
- Phase 5 `_color_mode` 와 같은 방식의 `_parts_mode(items)` 가 다음을 돌려줍니다.
  - `{"kinds": (...), "blank": [빈칸인 사진 이름]}`.
  - 섞임은 kinds 가 하나라도 있고 사진마다의 표지가 둘 이상일 때입니다.

### 5.5 분석 조건 시트(시트 3) 줄 [약속]

부분 영역 열이 있을 때만 더합니다. 없으면 한 줄도 더하지 않고 기존 줄의 글도 바꾸지 않습니다(지문 시험).

[약속] 줄 자리(C-15). `_condition_rows` 의 지금 차례에 다음처럼 끼웁니다.

| 끼우는 것 | 자리 |
|---|---|
| '열 순서' 줄의 글 | 부분 영역 열이 있을 때만 지금 글(`order_note`, 색 열이 있으면 COLOR_COLUMN_ORDER_NOTE 를 붙인 뒤) 끝에 `" " + PART_COLUMN_ORDER_NOTE` 를 붙입니다 |
| 아래 '전체 줄' 표 | Phase 5 색 범주·평균색 줄(`if color:` 묶음) 바로 다음, '내보낸 시각' 줄 바로 앞 |
| '부분 영역 열 요약 계산' 줄 | '요약 계산' 줄 다음. SG 열이 있으면 'SG 열 요약 계산' 줄 다음, '엑셀 자릿수' 줄 앞 |
| 부분 영역 열의 '열 정의: …' 줄 | `column_definitions(..., parts=kinds)` 가 내는 차례 그대로(색 열 정의 다음, SG 열 정의 앞) |
| 아래 '사진별 줄' 표 | 그 사진의 'QA 그림' 줄 바로 다음(사진 줄의 맨 끝) |

- `PART_COLUMN_ORDER_NOTE = "부분 영역 열(배 또는 강)은 색 범주 열 뒤, SG 열 앞에 둡니다."`
- `PART_SUMMARY_ROW = "부분 영역 열 요약 계산"`, `PART_SUMMARY_NOTE = "부분 영역 열의 평균·표준편차는 빈칸(영역을 그리지 않은 낟알, 배가 없어 길이·폭을 잴 수 없는 낟알, 강을 찾지 못한 단면)을 빼고 셉니다. 그래서 열마다 평균에 쓴 물체 수가 '개수'보다 적을 수 있고, 값이 하나뿐이면 표준편차가 빕니다."`

전체 줄(영상 이름 칸은 빈칸):

| 항목 | 값 |
|---|---|
| 부분 영역 열 | "넣음: 배(배면적, 배면적비, 배_배유_면적비, 배길이_Feret, 배폭_MinFeret)" / "넣음: 강(바깥면적, 강면적, 강면적비, 벽면적, 등가벽두께, 그밖구멍)" (둘이면 '; ' 로 이음) |
| 배 면적비의 분모 | "물체 면적(면적 열을 센 픽셀. 종자 레시피는 메운 구멍 포함)입니다." |
| 면적비와 무게비 | "배면적비와 배_배유_면적비는 사진에서 잰 2차원 면적비입니다. 문헌의 배 비율은 대부분 무게비(배/배유 무게비, 현미 중 쌀눈 무게 비율)이므로 값을 바로 견주지 마십시오. 무게비가 필요하면 일부 시료로 둘의 관계를 먼저 확인해 주십시오." |
| 배 길이·폭 | "배가 여러 조각이면 길이·폭은 가장 큰 조각(8-연결)의 ImageJ Feret·MinFeret 이고, 배면적·배면적비는 모든 조각으로 셉니다. 조각 수에 문턱을 두지 않습니다." |
| 직접 그린 영역 | "픽셀 중심이 다각형 안에 드는 픽셀 가운데 그 물체의 픽셀만 셉니다. 다각형이 겹치면 한 번만 세고, 두 물체에 걸치면 더 많이 겹친 물체에만 넣습니다." |
| 강의 정의 | "단면 바깥 윤곽 안에서 단면이 아닌 픽셀의 4-연결 덩어리 가운데 가장 큰 것입니다. 벽면적 = 바깥면적 − 강면적이고, 등가벽두께 = (√(4·바깥면적/π) − √(4·강면적/π)) ÷ 2 입니다. 강을 찾지 못한 단면은 강면적·강면적비·등가벽두께가 빈칸이고 벽면적은 바깥면적과 같습니다." |
| 부분 영역 열 빈칸 | (섞임일 때만) "부분 영역을 재지 않은 레시피로 분석한 사진의 행은 부분 영역 칸이 빈칸이고, 영상별 요약에서도 빈칸입니다." |
| 부분 영역 열 빈칸인 사진 | (섞임일 때만) 이름 목록(Phase 5 의 길이 줄임 규칙 그대로) |

- 배 열이 있을 때: '배 면적비의 분모', '면적비와 무게비', '배 길이·폭', '직접 그린 영역'(직접 그리기 사진이 한 장이라도
  있을 때) 줄을 둡니다.
- 줄기 열이 있을 때: '강의 정의' 줄을 둡니다.
- 줄의 차례는 위 표의 차례입니다('부분 영역 열' → … → '부분 영역 열 빈칸인 사진').

사진별 줄(부분 영역 레시피 사진마다):

| 항목 | 값 |
|---|---|
| 부분 영역 열 값 | (섞임일 때만) "있음" / "없음(이 사진의 행과 영상별 요약의 부분 영역 칸은 빈칸)" |
| 배 재는 법 | "색으로(표본색 '배' 범주)" / "직접 그림(영역 %d개)" |
| 영역을 그리지 않은 물체 | (직접 그림이고 있을 때만) "%d개(그 행의 배 칸은 빈칸): 번호 %s" |
| 영역 파일 | (직접 그림이고 영역이 있을 때만) "영역/<파일 이름>" |
| 부분 영역 주의 | (그 사진의 parts.warnings 가 있을 때만) 경고 message 를 ' / ' 로 이은 글(화면·QA 그림과 같은 글, C-04) |

### 5.6 `분석조건.json` 키 [약속]

부분 영역 열이 있을 때만 더합니다.

- 맨 위 `parts`
  ```json
  {"kinds": ["embryo"], "ratio_kind": "2차원 면적비(무게비 아님)",
   "embryo": {"area_denominator": "물체 면적(면적 열을 센 픽셀)", "length_width": "가장 큰 8-연결 조각의 ImageJ Feret·MinFeret",
              "region_rule": "픽셀 중심이 다각형 안(짝홀 규칙, 경계 반열림)인 픽셀 ∩ 물체 픽셀"},
   "lumen": {"lumen": "바깥 윤곽 안 비단면 픽셀의 4-연결 덩어리 중 가장 큰 것", "wall_area": "바깥면적 − 강면적",
             "wall_thickness": "(√(4·바깥/π) − √(4·강/π)) / 2"},
   "region_files": ["영역/현미 01.png_3fa2c4d1e9b0.json"]}
  ```
  kinds 에 없는 kind 의 키는 두지 않습니다.
- `output.part_columns`: 부분 영역 열 이름 목록(시트 1 순서).
- 맨 위 `summary_parts`: PART_SUMMARY_NOTE(C-15). 부분 영역 열이 없으면 키를 두지 않습니다(`summary_sg` 처럼 None 으로
  두지 않음. 지문 시험).
- `images[i].parts`(부분 영역 레시피 사진만)
  - `{"kind", "source": "color"|"draw"|null, "category": "배"|null, "n_regions", "region_file": "영역/…json"|null,
    "objects_without_region": [...], "multi_piece_objects": [...], "lumen_missing": [...], "warnings": [code, ...]}`
  - kind 에 맞지 않는 목록은 빈 목록입니다.
- 섞임이면 `images[i].part_output = {"part_columns": bool}`(Phase 5 `color_output` 과 같은 방식)입니다.

### 5.7 영역 파일을 결과 폴더에 [약속]

- 직접 그림이고 영역이 하나 이상인 사진마다 결과 폴더의 `영역/<4.4 와 같은 파일 이름>` 을 씁니다.
  - 원래 파일을 복사하지 않고, 내보낼 때의 영역을 4.4 꼴로 새로 씁니다.
  - 원래 파일을 쓰지 못했거나('failed'·'blocked') regions_dir 가 None 이어도 결과 폴더에는 남게 하려는 것입니다.
- 쓰는 때는 QA 그림 다음, 분석조건.json 앞입니다.
  - 진행 단계 수(`2n + 4`)는 바꾸지 않습니다. 같은 단계 안에서 `tell("영역 파일을 쓰고 있습니다")` 만 합니다.
  - 쓴 파일은 `written` 과 돌려주는 `files` 에 `영역/<이름>` 으로 들어갑니다. 실패하면 지금처럼 모두 지웁니다.
- 영역 파일이 없는 내보내기는 `영역` 폴더를 만들지 않습니다.
- `영역` 폴더를 만들면 `made_dirs` 에 넣습니다(QA 폴더와 같음). 그래서 그 뒤 실패하면 `_cleanup` 이 쓴 파일과 함께
  폴더도 지웁니다(C-21). 시험: 영역 파일을 쓴 뒤 분석조건.json 쓰기를 monkeypatch 로 실패시키면 결과 폴더가 남지
  않습니다.

### 5.8 `export_results` 입력(사진 항목의 새 선택 키) [약속]

```python
"parts": {"kind": "embryo"|"lumen", "source": "color"|"draw"|None, "category": "배"|None,
          "rows": {번호: 2.6/2.7 행},     # 지금 보이는 값(색으로·직접 그림·강 가운데 하나)
          "regions": [3.2 영역, ...],     # embryo 만, 없으면 []
          "region_record": {4.4 꼴 dict} | None,   # 직접 그림이고 영역이 있을 때만
          "warnings": [2.8 경고 dict, ...],        # 지금 배 재는 법에 맞는 것만(2.8). QA 주의 줄과 시트 3 에 씀(C-04)
          "warnings_summary": {"objects_without_region": [...], "multi_piece_objects": [...], "lumen_missing": [...]}}
"category_hidden": ["배"]                        # 배 레시피 사진만(5.1, C-03)
```

- 직접 그림 값(`rows`)은 3.5 의 내보내기 규칙대로 `_export_work` 안에서 셉니다(캐시가 맞으면 그 사본, C-21).

- 세션 `_export_item` 이 부분 영역 레시피 사진에만 `parts` 를 넣고, `_export_work` 가 entry 에 그대로 옮깁니다.
- 종자 형태 사진의 entry 키는 지금과 같습니다(엄격 시험 BASE_EXPORT_ENTRY_KEYS).
- `rows` 의 번호는 결과 rows 의 번호와 같아야 합니다. 다르면 ValueError 입니다(입력 구조 약속, 부르는 쪽 잘못).

### 5.9 지문 시험: 부분 영역을 쓰지 않으면 23108ed 와 같음 [약속]

Phase 5 의 방식(`tests/unit/export_p5_scenes.py` + `data/export_p5_base.json`)을 그대로 따릅니다.

- '같다'의 뜻(C-16): 실행·PC·판마다 다른 것(export_p5_scenes 의 빼는 목록: json 맨 위 `python`·`os`·`libraries`·
  `program`·`exported_at`, 시트 3 의 파이썬·운영체제·라이브러리·프로그램·내보낸 시각·폴더·파일 크기·SHA-256 줄 등)을
  뺀 지문이 같습니다. Q20 으로 판을 0.4.0 으로 올리므로 시트 3 '프로그램' 줄과 json `program.version` 은 23108ed 와
  다르고, 그래서 xlsx·json 파일은 바이트까지 같지 않습니다. CSV 파일(`개체별_결과.csv`, 지문의 `csv_bytes`)은 판 글자가 없어 바이트까지
  같습니다. 문서·보고에서 '바이트까지 같음'은 CSV 에만 씁니다.

- 새 도움 모듈 `tests/unit/export_p6_scenes.py`
  - `full_fingerprint` 와 빼는 목록은 export_p5_scenes 것을 import 해서 그대로 씁니다.
  - 사례
    1. `export_sg_scenes.CASES` 전부(엔진 직접 내보내기)
    2. 세션 seed_shape(분리 켬, 3 뺌). export_p5 의 session_fingerprint 와 같습니다
    3. 세션 seed_color(표본색 셋 찍고 분석, 내보내기)
    4. 세션 leaf_lesion(표본색 넷)
    5. 세션 섞임(seed_shape 한 장 + leaf_lesion 한 장)
  - 세션 사례는 `Session(**extra)` 로 만듭니다.
    - `extra` 는 그 트리의 Session 이 `part_recipes`·`regions_dir` 인자를 받으면
      `{"part_recipes": True, "regions_dir": <tmp>/영역}`, 받지 않으면 `{}` 입니다(`inspect.signature` 로 판단).
    - 그래서 같은 모듈로 바탕(23108ed) 지문과 지금 지문을 만듭니다.
  - 장면은 합성뿐입니다(`tools/phase5_scenes.py`·`export_sg_scenes.scenes`).
- 바탕 지문 `tests/unit/data/export_p6_base.json`
  - 가지를 바꾸지 않고 `git archive 23108ed | tar -x -C <임시 폴더>` 로 푼 트리를 씁니다.
  - 그 트리를 뿌리로 `python tests/unit/export_p6_scenes.py <그 트리> <나올 json>` 을 한 번 돌려 만듭니다.
  - `"base": "23108ed"` 를 적습니다.
- 시험 `tests/unit/test_export_p6_unchanged.py`
  - 사례마다 지문의 모든 키가 바탕과 같아야 합니다.
  - 덧붙여 결과 폴더에 `영역` 폴더가 없고, 분석조건.json 에 `parts` 키가 없어야 합니다.
- 세션을 `part_recipes=True` 로 켜도 종자 형태 흐름의 응답 키·엔진 부르기·내보내기 항목이 지금과 같아야 합니다.
  - 새 시험 `test_app_seed_unchanged_p6.py` 가 `test_app_seed_unchanged_p5` 의 단언을 그 세션으로 한 번 더 부릅니다.
  - 기존 시험 파일은 고치지 않고, 함수를 import 하거나 같은 단언을 새 파일에 씁니다.

### 5.10 QA 그림 [약속] (C-04)

- 주의 줄: `_qa_image` 가 `draw_qa(..., banner=...)` 에 넘기는 줄을 `_banner_lines(result)` 다음에 그 사진
  `parts.warnings` 의 `banner`(2.8 표)를 같은 규칙(빈 글 건너뜀, 같은 글 한 번)으로 이어 붙인 목록으로 바꿉니다.
  `notice_area='below'` 그대로입니다. 부분 영역 사진이 아니면(항목에 `parts` 가 없으면) 넘기는 목록이 지금과 같아
  QA 그림이 픽셀까지 같습니다(지문 시험의 QA 해시).
- 부분 영역의 윤곽(그린 다각형, 색으로 배 조각, 강)은 이번에는 QA 그림에 **그리지 않습니다**(Q8, 8장).
  - 까닭: qa.py 는 틸블루를 화면 전용으로 정해 두었고(모듈 설명), QA 그림에서 부분 영역을 어떤 선·칠로 그릴지
    (DESIGN 2.4 의 갱신)는 Phase 8 화면 다듬기에서 함께 정합니다.
  - 그 사이 QA 그림으로 알 수 있는 것: '색으로' 배는 Phase 5 범주 칠(배 범주가 표본색으로 칠해짐)로 보이고, 직접
    그림과 강은 주의 줄과 결과 폴더의 영역 파일로만 남습니다.
  - SPEC 11장 표의 QA 그림 설명('…부분 영역을 그린 그림')에 "Phase 6 에서는 부분 영역 윤곽을 그리지 않고 주의 줄만
    넣는다(Phase 8 에서 표시 규칙과 함께)" 를 덧붙이고, DECISIONS 의 Phase 6 절에 같은 결정을 적습니다(부록 B 문서).

---

## 6. 화면(index.html·app.js·app.css·viewer.js)

### 6.1 레시피 목록

- 서버가 보내는 목록을 그대로 그리므로 '기본' 묶음에 '배 면적비'·'줄기 단면'이 더해집니다(코드 고칠 것 없음 [어림]).
  「화면」이 확인합니다.
- 두 레시피는 표본색 레시피(kind 'samples')이므로 표본색 칸이 함께 보입니다.
- '부분 영역' 칸(6.2)은 `state.info.parts` 가 있을 때 보입니다(3.11, C-05). `photoRecipe()`(지금 설정 레시피)만 보지
  않습니다. 칸 안의 단추는 3.11 의 기준을 따릅니다.
  - 배 재는 법 단추: `info.parts.kind === 'embryo'`.
  - [영역 그리기]·지우기 단추: `info.parts.analysis_kind === 'embryo' && !info.parts.recipe_stale`. 아니면 끄고 안내 줄에
    `TEXT.partsGuideStale`(stale)이나 `TEXT.partsGuideDrawNotAnalyzed`(분석 전)를 보입니다.
  - 줄기 안내(lumen-note): `kind === 'lumen' || analysis_kind === 'lumen'`.

### 6.2 '부분 영역' 칸(index.html) [약속]

- 자리: '물체 분리 설정' 구역(`#settings-section`) 안, 표본색 칸(`#samples-box`) 바로 다음입니다.
- 구역 제목(h2)을 새로 만들지 않습니다(계획 2.1 의 여섯 구역 그대로). 표본색 칸처럼 작은 머리글로 둡니다.
- 새 id 는 아래가 전부입니다.

```html
<div class="parts-box" id="parts-box" hidden>
  <div class="small-head" id="parts-head">부분 영역</div>
  <p class="note" id="parts-guide" role="status"></p>
  <!-- 배 면적비만 -->
  <div id="embryo-controls" hidden>
    <div class="field-label" id="part-source-head">배 재는 법</div>
    <div class="segmented" id="part-source-control" role="radiogroup" aria-labelledby="part-source-head">
      <button type="button" class="seg" role="radio" aria-checked="false" data-value="color" tabindex="-1">색으로</button>
      <button type="button" class="seg" role="radio" aria-checked="false" data-value="draw" tabindex="-1">직접 그리기</button>
    </div>
    <div class="button-row" id="draw-tools" hidden>
      <button type="button" class="btn" id="region-draw-button" aria-pressed="false">영역 그리기</button>
      <button type="button" class="btn" id="region-brush-button" disabled aria-describedby="region-brush-note">붓으로 그리기</button>
    </div>
    <p class="note" id="region-brush-note">붓은 다음 판에 넣습니다. 지금은 다각형으로 그려 주십시오.</p>
    <p class="note" id="draw-samples-hint" hidden></p>
    <div class="button-row" id="region-clear-row" hidden>
      <button type="button" class="btn" id="region-clear-selected-button">고른 물체의 영역 지우기</button>
      <button type="button" class="btn" id="region-clear-orphans-button" hidden>주인 없는 영역 지우기</button>
      <button type="button" class="btn" id="region-clear-all-button">이 사진의 영역 모두 지우기</button>
    </div>
    <p class="note" id="region-file-note" hidden></p>
  </div>
  <!-- 줄기 단면만 -->
  <p class="note" id="lumen-note" hidden>강(가운데 빈 곳)은 단면 안의 가장 큰 구멍으로 자동으로 찾습니다. 구멍 메우기를 켜면 강을 찾을 수 없습니다.</p>
  <p class="error-text" id="parts-error" role="alert" hidden></p>
  <details class="more" id="area-ratio-help">
    <summary>면적비와 무게비</summary>
    <p class="note" id="area-ratio-help-text"></p>
  </details>
</div>
```

- `select`·`option`·`input[type=range]` 를 쓰지 않습니다. 고르기는 기존 `.segmented`/`.seg` 단추입니다
  (방법 고르기와 같은 키보드 동작).
- 붓 단추는 늘 `disabled` 이고 안내 줄이 곁에 있습니다(6.7).
- 색은 토큰만 씁니다. 새 CSS 는 `.parts-box` 의 여백 정도이고 `@media (max-width` 를 새로 만들지 않습니다.

### 6.3 그리기 도구 동작 [약속]

상태: `state.draw = {active: false, points: []}`(points 는 원본 좌표 [[x, y], ...]).

- [영역 그리기](`enterDraw`)
  - 켜지는 조건: `info.parts.analysis_kind === 'embryo'` 이고 `!info.parts.recipe_stale`(3.11, C-05), 배 재는 법이
    '직접 그리기', 분석했고(info.analyzed), 내보내기 잠금이 아니고, 분석·표본·레시피 요청 중이 아님. 'regions' 요청 중이어도
    켤 수 있습니다(닫은 다각형은 대기열로 감).
  - 켤 때 자로 정하기와 표본 찍기를 끕니다(`leaveRuler()`, `leavePick(false)`). 하나만 켜집니다.
  - `viewerCall('setMode', 'points')`, aria-pressed="true".
  - 다시 누르면 `leaveDraw()`(그리던 다각형은 버림).
- 사진 누르기
  - `onViewerPoint(x, y)` 의 맨 앞에 `if (state.draw.active) { addDraftPoint(x, y); return; }` 를 둡니다.
  - 표본 찍기·자 분기는 그대로입니다.
  - viewer 는 사진 안을 누를 때만 onPoint 를 부르고, 끌기(이동)는 누르기로 치지 않습니다. 그래서 그리는 중에도 끌어서
    옮기고 휠로 확대할 수 있습니다.
- 닫기(셋 가운데 하나, 꼭짓점이 3개 이상일 때)
  1. 첫 꼭짓점 가까이를 누름
     - 화면 좌표 거리는 `viewerCall('imageToScreen', x, y)` 로 잽니다(C-06). viewer 메서드를 `viewer.imageToScreen(...)`
       처럼 바로 부르지 않습니다. 정적 시험(test_script_keeps_viewer_contract)이 `viewer.<메서드>(` 직접 부르기를 막고,
       `imageToScreen` 은 약속 메서드(VIEWER_METHODS) 안에 있습니다. 이 메서드는 `[sx, sy]`(CSS px)를 돌려줍니다.
     - 새 점과 첫 꼭짓점을 각각 바꾼 두 화면 좌표의 거리가 `CLOSE_FIRST_PX = 8`(CSS px) 이하이면 그 점을 더하지 않고
       닫습니다.
     - 돌려받은 값이 길이 2 의 유한한 수 배열이 아니면(viewer 없음·오류로 undefined) 거리 판정을 하지 않고 그 점을
       꼭짓점으로 더합니다(닫기는 Enter 로).
  2. 두 번 누름
     - 새 점이 마지막 꼭짓점에서 `CLOSE_REPEAT_PX = 4`(CSS px, 위와 같은 방법으로 잰 화면 거리) 이하이면 그 점을 더하지
       않고 닫습니다.
     - points 방식의 viewer 는 두 번 누름을 확대로 쓰지 않고 onPoint 를 두 번 부릅니다(viewer.js onDoubleClick 은 'pan'
       에서만 확대). 그래서 첫 누름은 마지막 꼭짓점이 되고 둘째 누름이 닫습니다.
  3. Enter
     - 키 처리는 `e.key === 'Enter' && !e.isComposing` 일 때만입니다(한글 입력기 조합 중의 Enter 를 닫기로 받지 않음,
       C-19). 글자 칸·이름 칸에 초점이 있으면 받지 않습니다(지금 단축키 규칙).
  - 꼭짓점이 3개보다 적은데 닫으려 하면 닫지 않고 안내 줄에 `TEXT.regionTooFew` 를 보입니다.
  - 닫을 수 없는 때(C-07): 내보내기 잠금(`exportLocked()`) 중이거나 영역 대기열이 가득 찼으면 닫지 않고 그리던 점을 그대로
    둡니다. 안내는 `TEXT.regionExportLocked` / `TEXT.regionBusy` 입니다. 잠금이 풀린 뒤 Enter·첫 점 누르기로 닫습니다.
- 닫으면 `postRegions({action: 'add', points})` 를 보내고 그리던 점을 비웁니다. 그리기 방식은 켠 채로 둡니다(다음 낟알을
  바로 그림).
- Esc
  - 그리던 점이 있으면 버립니다(`TEXT.regionDiscarded`).
  - 없으면 그리기를 끝냅니다(`leaveDraw()`).
  - 열린 이름 칸이 있으면 그것을 먼저 닫는 지금 규칙 다음에 둡니다.
- Backspace: 글자 칸에 초점이 없을 때 마지막 꼭짓점을 하나 지웁니다.
- Ctrl+Z(되돌리기)
  - 그리던 점이 있는 동안에는 서버 되돌리기를 하지 않고 마지막 꼭짓점을 지웁니다.
  - 점이 없으면 지금처럼 서버 되돌리기입니다. 영역 기록도 되돌려집니다.
- 그리기가 끝나는 때(`leaveDraw()`, 그리던 점 버림, 대기열 비움)
  - 다른 사진으로 옮김, 레시피·배 재는 법 바꿈, 분석 시작, 사진 목록에서 뺌.
  - 내보내기 잠금은 그리기를 끝내지 않습니다(C-07). 그리던 점은 남고, 닫기만 막힙니다(위).
  - 그리던 점이 있는데 끝나면 언제나 `TEXT.regionDiscarded` 를 알립니다(말없이 버리지 않음, C-07).
- 지우기
  - [고른 물체의 영역 지우기]는 표·사진에서 고른 물체 번호로 `clear_objects` 를 보냅니다. 고른 물체에 영역이 없으면
    단추를 끕니다.
  - [주인 없는 영역 지우기]는 `clear_orphans` 입니다. `/result` 의 `parts.counts.orphans` 가 1 이상일 때만 보입니다(C-14).
  - [이 사진의 영역 모두 지우기]는 `clear_all` 입니다. 확인 창은 없습니다(되돌리기가 있음).
- 배 재는 법 단추는 `set_source` 를 보냅니다. 답을 받으면 표 값·사진 위 영역·경고를 답의 `parts`·`values` 로 바꾸고,
  `missing`·`settings` 로 표본색 칸과 [분석] 단추를 다시 그립니다(C-09).
- 답을 받은 뒤: 공용 함수 `applyPartsAnswer(answer)` 하나가 합니다(C-07).
  - `state.version`·history·summary 를 지금 edit 답처럼 반영합니다(`postSamples` 와 같은 꼴).
  - rows 의 부분 영역 값을 `values` 로 바꾸고, `state.result.parts`·`state.info.parts` 를 답의 `parts` 로 바꿉니다
    (`outlines` 가 답에 없으면 지금 것을 둠, 4.2).
  - `viewerCall('setOptions', {regions: ...})` 를 부르고 announce 로 `done_text` 와 그 물체의 배면적비를 알립니다.
  - add 답의 `region_clip.kept_px / filled_px` 가 0.8 아래이면 `TEXT.regionClipped(남은 %)` 를 함께 알립니다(C-09).
  - `region_file.state` 가 'failed'·'blocked'·'mismatch'·'in_source'·'duplicate'·'loaded_some' 이면 `#region-file-note` 에
    message 를 보입니다.
  - 표(`renderTable` 의 부분 영역 칸)·'고른 물체' 칸·주의 칸·부분 영역 칸을 다시 그립니다.
- 되돌리기·다시 하기 답(C-07): `editRequest` 의 답 처리에서 `changed` 에 `'regions'` 나 `'part_source'` 가 있으면
  (분석·축척·표본·레시피가 함께 바뀌어 `refreshCurrent()` 로 가는 경우가 아니면) 같은 `applyPartsAnswer(answer)` 를
  부릅니다. undo/redo 답에는 3.10 대로 `regions`·`parts`·`values`·`region_file` 이 있습니다.
- 빼기(Delete)·넣기 답에서도 부분 영역 사진이면 `summary` 의 부분 영역 평균이 바뀌므로 지금처럼 `renderSummary()` 합니다
  (새 일 없음).
- 바쁜 동안(busyEnd 다시 그리기 UI-01)과 오류 지우기(UI-04/N3)는 표본색 칸과 같은 규칙입니다.
- 모자란 범주(C-09): `missingCategories(samples)` 는 `state.info.parts` 가 `kind === 'embryo'`·`source === 'draw'` 이면
  `parts.category` 를 뺍니다(3.7 의 2). [분석] 단추(5723 행)·leavePick 자동 분석(3710 행)·표본색 칸 표시(3392 행)가 모두
  이 함수를 지나므로, 직접 그리기에서 '배' 표본 없이 [분석]이 켜집니다.
- 직접 그리기를 고르면 `#draw-samples-hint` 에 `TEXT.drawSamplesHint` 를 보입니다(C-09).

### 6.4 사진 위 표시(viewer.js 계약) [약속]

- 계약 시험(test_app_static_ui.py 966–984)이 메서드 집합과 `api.create` 옵션 집합을 글자 그대로 잽니다. 그래서 다음을
  지킵니다.
  - **새 메서드·새 생성 옵션을 만들지 않습니다.**
  - 'points' 방식과 `onPoint` 를 그대로 씁니다.
  - `setOptions` 가 받는 키 둘만 더합니다.
- `setOptions({regions: [...]})`
  - 원소 `{points: [[x, y], ...]}` 입니다. 원본 좌표이고, 꼭짓점 3개 이상, 모두 유한한 수인 것만 받습니다.
  - 전체 꼭짓점 상한은 300000개이고 서버의 `MAX_PART_OUTLINE_VERTICES` 와 같습니다(C-12). 서버가 이미 상한 안으로
    자르고 `outlines_cut`·`part_outlines_cut` 알림으로 알리므로, viewer 가 이 상한에 걸리는 일은 직접 그린 영역(2000 ×
    1000 = 200만 꼭짓점까지 가능)뿐입니다. 그때 viewer 는 넘는 다각형을 그리지 않고, 화면(app.js)이 보내기 전에 꼭짓점
    합을 세어 넘으면 `TEXT.regionsNotDrawn(n)` 을 부분 영역 칸에 보입니다(말없이 버리지 않음).
  - 빈 목록이나 null 이면 지웁니다.
- `setOptions({regionDraft: {points: [[x, y], ...]}})`
  - 그리는 중인 다각형입니다. null 이면 지웁니다.
- 그리기
  - 색은 `tokens.css` 에 이미 있는 토큰만 읽습니다. 새 토큰을 만들지 않습니다(test_app_static.py 가 PHOTO_ 토큰 집합을
    잼). style 객체에 다음을 더합니다:
    - `regionFill: color('--photo-region-fill')`
    - `regionFillAlpha: number('--photo-region-fill-alpha', 0.35)`
    - `regionLine: color('--photo-region-line')`
    - `regionLinePx: number('--photo-region-line-px', 1.5)`
  - `regions`
    - 물체 윤곽 다음, 번호 알약 앞(drawOverlay 의 '3) 뺀 물체' 다음)에 그립니다.
    - 다각형마다 path 를 만들고 `globalAlpha = regionFillAlpha` 로 `fill('evenodd')` 한 뒤, alpha 1 로
      `regionLinePx × dpr` 실선을 긋습니다.
    - DESIGN 2.4 '부분 영역 = 틸블루 35 % 채움 + 틸블루 실선 1.5 px' 그대로입니다.
  - `regionDraft`
    - 표본 점 다음, 맨 위에 그립니다.
    - 이은 선은 regionLine 실선 1.5 px 이고 닫는 변은 그리지 않습니다.
    - 꼭짓점마다 반지름 3 px 원: 바깥 `--photo-outline-outer`, 안 `--photo-outline`.
    - 첫 꼭짓점은 반지름 5 px 로 크게 그려 닫는 자리를 보입니다.
  - 윤곽 숨기기(outlines false)와 상관없이 그립니다. '분석 중 흐리게(dimmed)'는 overlay 와 함께 흐려집니다.
- 화면이 넘기는 것
  - 배 색으로: `/result` 의 parts.outlines 의 모든 다각형.
  - 직접 그리기: parts.regions 의 points.
  - 줄기 단면: parts.outlines.
  - 부분 영역 레시피가 아니면 `regions: []`.
- 내가 뺀 물체의 영역도 그립니다(값에는 넣지 않음). 결과에서 뺀 물체라는 것은 윤곽 점선이 이미 보입니다.

### 6.5 표와 '고른 물체' 칸

- 표: 5.2 의 '늘 보이는 열'을 색 범주 비율 열 다음에 둡니다.
  - 숫자 칸은 줄임표 없이 다 보입니다(.is-compact 규칙 N1 그대로).
  - 열 머리 이름은 화면 이름(배면적비, 배/배유 면적비, 강면적비, 등가 벽 두께)과 단위입니다.
- 고른 물체 한 개일 때: 지금 값 목록 다음에 '부분 영역' 작은 머리글과 다음 줄들을 더합니다.
  - 그 kind 의 모든 부분 영역 열(이름 값 단위).
  - embryo
    - `part.pieces` 가 2 이상이면 "배 조각 %d개(길이·폭은 가장 큰 조각으로 잼, 가장 큰 조각 밖 배 픽셀 %.2f %)" 줄을
      더합니다(`part.outside_pct`, C-20).
    - 직접 그리기에서 영역이 없으면 "이 낟알에는 영역을 그리지 않았습니다." 줄을 더합니다.
  - lumen: 강이 없으면 "강을 찾지 못했습니다. 강면적·강면적비·등가벽두께는 빈칸입니다." 줄을 더합니다(C-10).
- 경고(2.8)는 결과 위 주의 칸에 지금 경고처럼 보입니다. 결과표·CSV 에는 넣지 않습니다.

### 6.6 도움말: 무게비가 아님 [약속]

`#area-ratio-help-text` 의 글(`TEXT.areaRatioHelp`):

> 여기의 배면적비와 배/배유 면적비는 사진에서 잰 2차원 면적의 비율입니다. 벼 거대배 연구의 배 비율은 대부분 배와
> 배유를 떼어 잰 무게의 비율(배/배유 무게비, 현미 중 쌀눈 무게 비율)이므로 값을 바로 견주지 마십시오. 면적비는 이와
> 정의가 다른 대용 지표입니다. 무게비가 필요하면 일부 시료로 면적비와 무게비의 관계를 먼저 확인해 주십시오.

- 줄기 단면에서는 같은 칸에 `TEXT.lumenRatioHelp` 를 씁니다: "강면적비는 단면 사진에서 잰 2차원 면적비입니다."
- 결과표와 화면에는 '배 비율'이라는 말을 쓰지 않습니다. 시험은 새 글에 '배 비율'이 없는지 봅니다.

### 6.7 붓(틀만)

[붓으로 그리기] 단추를 늘 끈 채로 두고 곁에 "붓은 다음 판에 넣습니다. 지금은 다각형으로 그려 주십시오." 를 보입니다.

- 붓은 누른 채 끄는 동안의 좌표가 필요합니다. 지금 viewer.js 는 끌기를 이동(팬)으로 쓰고, 화면에 누른 좌표를 알리는
  것은 onPoint(누르기) 하나뿐입니다.
- 새 생성 옵션(예: onStroke)을 만들면 계약 시험이 깨지고, 기존 시험의 기대값은 고칠 수 없습니다.
- 그래서 이번에는 틀만 둡니다(8장).

### 6.8 화면 글(TEXT 에 더할 것) [약속]

| 키 | 글 |
|---|---|
| `partsGuideColor` | "배는 '배' 범주의 표본색으로 찾습니다. 표본을 찍고 분석하면 낟알마다 배면적비가 나옵니다." |
| `partsGuideDraw` | "[영역 그리기]를 누른 뒤 낟알의 배 둘레를 차례로 눌러 주십시오. 첫 점을 다시 누르거나, 마지막 점을 두 번 누르거나, Enter 를 누르면 닫힙니다." |
| `partsGuideDrawNotAnalyzed` | "영역은 분석한 뒤에 그릴 수 있습니다. 먼저 [분석]을 눌러 주십시오." |
| `partsGuideLumen` | "강(가운데 빈 곳)은 단면 안의 가장 큰 구멍으로 자동으로 찾습니다." |
| `drawStarted` | "영역 그리기를 켰습니다. 사진을 눌러 꼭짓점을 찍어 주십시오. Esc 를 누르면 그리던 영역을 버립니다." |
| `drawEnded` | "영역 그리기를 껐습니다." |
| `draftPoints` | (n) => "꼭짓점 " + n + "개를 찍었습니다. 첫 점을 다시 누르거나 Enter 로 닫아 주십시오." |
| `regionTooFew` | "꼭짓점을 3개 이상 찍은 뒤 닫아 주십시오." |
| `regionDiscarded` | "그리던 영역을 버렸습니다." |
| `regionQueued` | (n) => "앞 영역을 저장하는 중입니다. 닫은 영역 " + n + "개가 기다립니다." |
| `regionBusy` | "앞 영역을 저장하는 중입니다. 잠시 뒤 다시 닫아 주십시오." |
| `regionAdded` | (label, pct) => label + "번 물체에 영역을 더했습니다. 배면적비 " + pct + " %입니다." |
| `regionCleared` | "영역을 지웠습니다." |
| `sourceColor` | "배를 색으로 잽니다." |
| `sourceDraw` | "배를 그린 영역으로 잽니다." |
| `brushLater` | "붓은 다음 판에 넣습니다. 지금은 다각형으로 그려 주십시오." |
| `areaRatioHelp` | 6.6 의 글 |
| `lumenRatioHelp` | "강면적비는 단면 사진에서 잰 2차원 면적비입니다." |
| `partsGuideStale` | "지금 고른 레시피가 이 결과를 낸 레시피와 다릅니다. 다시 분석한 뒤 영역을 그려 주십시오." (C-05) |
| `regionExportLocked` | "내보내는 동안에는 영역을 닫을 수 없습니다. 찍은 꼭짓점은 그대로 있으니 내보내기가 끝난 뒤 닫아 주십시오." (C-07) |
| `regionClipped` | (pct) => "그린 영역 가운데 " + pct + " %만 낟알 안이라 넣었습니다. 낟알 윤곽이 배를 빠뜨렸으면 '배' 범주에도 표본을 찍고 다시 분석해 주십시오." (C-09) |
| `drawSamplesHint` | "배 색이 배유와 많이 다르면 '배' 범주에도 표본을 찍어 두십시오. 찍지 않으면 배 자리가 배경으로 분류되어 낟알 윤곽에서 빠질 수 있습니다." (C-09) |
| `regionsNotDrawn` | (n) => "영역 꼭짓점이 많아 영역 " + n + "개는 사진 위에 그리지 않았습니다. 값에는 모두 들어 있습니다." (C-12) |
| `orphansCleared` | (n) => "주인 없는 영역 " + n + "개를 지웠습니다." (C-14) |

모든 글은 '-니다./-십시오.' 로 끝나고 느낌표를 쓰지 않습니다(정적 시험의 존댓말 끝 규칙).

### 6.9 정적 시험 제약 지키기(체크 목록)

- `select`·`option`·`input type=range` 없음.
- `@media (max-width` 를 새로 만들지 않음(지금 셋 그대로).
- `.style.` 대입은 width/height 만.
- `trackAnalysis(` 부르는 곳 세 곳 그대로.
- viewer 메서드는 `viewerCall('…')` 로만 부름(`viewer.imageToScreen(` 같은 직접 부르기 없음, C-06).
- 그리기의 Enter 분기에 `!e.isComposing` 이 있음(C-19).
- app.js·app.css·viewer.js 에 `rgb(`·`#hex`·색 튜플 없음. 색은 var(--…) 와 getComputedStyle 토큰.
- 글자 11 px 이상, CDN 없음.
- viewer.js 메서드 17개·생성 옵션 6개 그대로. 새 키는 setOptions 안에서만 받음.
- 새 정적 시험 `tests/unit/test_app_static_p6.py`
  - 6.2 의 id 가 모두 index.html 에 있습니다.
  - setOptions 안에 'regions'·'regionDraft' 가 있습니다.
  - viewer.js 가 `--photo-region-*` 네 토큰을 읽습니다.
  - onViewerPoint 의 첫 분기가 그리기입니다.
  - 붓 단추가 disabled 이고 안내 줄과 이어져 있습니다.
  - TEXT 의 새 글이 존댓말로 끝나고 '배 비율'이 없습니다.
  - 그리기 Enter 분기에 `isComposing` 검사가 있고, `viewerCall('imageToScreen'` 을 씁니다(C-06·C-19).
  - `deferHistory`·`runDeferredHistory` 의 본문에 `regionDraining`·`isBusy('regions')` 가 있고, `recipeLocked`·
    `samplesLocked` 본문에 `isBusy('regions')` 가 있습니다(C-07).
  - `missingCategories` 본문이 `parts` 의 `source`·`category` 를 봅니다(C-09).

---

## 7. 시험 계획

### 7.1 완료 기준: 넓이를 아는 다각형의 면적비 단위 시험 [약속]

파일: `tests/unit/test_parts_polygon.py`.

1. 채우기
   - 정수 꼭짓점 직사각형(사진 안, 테두리에 붙은 것, 1×1)의 픽셀 수 = w·h 이고 위치도 맞습니다.
   - ㄱ자·ㄷ자 직교 다각형의 픽셀 수 = 넓이(신발끈 공식)입니다.
   - 꼭짓점 방향을 뒤집어도 같습니다.
   - 무작위 다각형 60개를 무차별 대조 함수(픽셀마다 중심점 판정)와 픽셀 단위로 견주면 0 차이입니다([돌려 봄] 0).
   - 64각 원(반지름 200)의 픽셀 수와 신발끈 넓이의 차이가 0.05 % 미만입니다([돌려 봄] +0.0176 %).
2. 면적비(이것이 완료 기준)
   - 직사각형 낟알(라벨 1, 40×30 = 1200 px) 위에 정수 꼭짓점 직사각형 영역(10×12 = 120 px)을 그립니다.
     - area 120, pct 10.0, rest_pct 100 × 120/1080 = 11.111…(정확히 `100*120/1080` 과 같음).
     - feret = √(10² + 12²), minferet = 10.
     - mm 축척 0.05 이면 area = 120 × 0.05² 와 같은 식, 길이 × 0.05 입니다.
   - 영역이 낟알 밖으로 반쯤 나간 경우: 잘린 픽셀 수(겹친 직사각형 넓이)만 셉니다.
   - 두 영역이 겹친 경우: 합집합 픽셀 수입니다.
   - 영역 둘이 떨어진 두 조각이 되는 경우: pieces 2, 길이·폭은 큰 조각입니다.
   - 영역 하나가 낟알 둘에 걸친 경우: 많이 겹친 쪽이 주인이고, 같으면 작은 번호입니다.
   - 넓이 식(C-19): 무작위 영역·축척 몇 가지에서 `area` 가 그 배 마스크를 라벨 1 로 둔 `measure_labels(…, s)[0]['Area']`
     와 비트까지 같습니다(`==`, 근사 비교 아님). 바깥면적·강면적·벽면적·그밖구멍도 같은 방법으로 봅니다.
   - 경계 상자가 겹치는 낟알(C-19): ㄱ자 낟알 둘을 서로의 경계 상자 안으로 파고들게 두고, 한 낟알의 상자 안에 다른
     낟알의 배(또는 영역)가 들어오게 합니다. 각 낟알의 배 픽셀 수가 자기 픽셀만 센 참값과 같습니다(`labels == k` 로
     자르지 않으면 틀림).
3. `polygon_problem` 의 코드 여섯 가지가 각각 나오고, 문제없는 다각형은 None 입니다. 엇갈린 나비꼴은 `self_cross`
   입니다.

### 7.2 엔진 시험

- `tests/unit/test_parts_embryo.py`
  - C01 합성(`synth.scene_c01_grain_embryo`)을 `analyze_image(samples=…, recipe='종자')` 로 분석한 뒤
    `measure_embryo_color` 를 부릅니다.
  - 낟알마다 part_px == 장면의 '배' 픽셀 수이고, pct == 100 × 배/낟알 이 정확히 같습니다([돌려 봄]).
    - 라벨 1 = 가운데 낟알(낟알 36198, 배 5742, 15.8628 %)
    - 라벨 2 = 왼쪽(32048, 4716, 14.7154 %)
    - 라벨 3 = 오른쪽(29148, 4049, 13.8912 %)
    - 장면의 grains 목록 순서(왼→오)와 라벨 순서가 다르므로 center 로 짝짓습니다.
  - feret·minferet == 장면 배 마스크(가장 큰 조각)에 measure_labels 를 직접 부른 값([돌려 봄] 88.843/84.853 등).
  - 색으로 e == `result['ratios'][k]['counts']['배']`(같은 분석, C-19). 이것으로 Phase 5 가 내보낼 때 하는 범주 다시 세기
    검증과 배 값이 묶입니다.
  - 경계 상자가 겹치는 ㄱ자 낟알 둘의 색 장면(7.1 과 같은 꼴)에서 낟알마다 배 픽셀 수가 참값과 같습니다(C-19).
  - 번짐 변형(C-20): `synth.degrade(rgb, 1.0, 3.0)`·`(2.0, 3.0)`·`(3.0, 5.0)` 에서 낟알마다 pieces 와 outside_pct 를
    출력하고, outside_pct == 100 × (e − largest_px) / e 를 확인합니다. 값의 크기는 단언하지 않고 보고에 적습니다
    ([돌려 봄] 부록 A-8 과 견줌).
  - 배 없는 낟알(배를 칠하지 않은 장면 변형): area 0, pct 0, feret None, 경고 embryo_none.
  - 배가 두 조각인 변형: pieces 2, embryo_pieces 경고.
  - 범주에 '배'가 없는 분석: 모두 None, embryo_no_category.
  - px 와 mm 결과의 관계(넓이 s², 길이 s, 비율 같음).
- `tests/unit/test_parts_lumen.py`
  - C03 합성(`synth.scene_c03_stem_section`)을 `analyze_image(samples={'배경', '조직'=옅은, '염색 조직'=진한},
    recipe='줄기 단면')` 로 분석합니다.
  - 물체 1개, outer_px 263904, lumen_px 102132, lumen_pct 38.700436522371774(= 100 × 102132/263904 와 정확히 같음),
    other_holes_px 0, 면적 열 161772.
  - wall_thickness(px) 109.52888788941206([돌려 봄], 식으로 다시 셈).
  - 항등식: outer_px == 면적 픽셀 + lumen_px + other_holes_px.
  - 고리에 작은 구멍을 하나 더 뚫은 변형: other_holes_px == 그 구멍 픽셀 수.
  - 꽉 찬 원판: lumen_area·lumen_pct·thickness None, wall_area = outer_area, other 0, lumen_missing(C-10).
  - fill=True 로 분석: 위와 같은 값 + lumen_fill_on 하나, lumen_missing 은 없음(C-21).
  - 강 안에 작은 물체(최소 면적보다 큼)를 둔 변형: 강에 그 픽셀이 들어가고 lumen_objects.
  - 대각 틈 구멍(C-19): 8-연결 고리에서 한 군데만 대각으로 이어진(4-연결로는 막힌) 장면. 그 구멍이 강으로 잡힙니다
    (`binary_fill_holes` 에 `ones((3, 3))` 을 주면 틀림). 대각으로만 닿은 두 구멍 장면은 n_holes 2 입니다(`ndimage.label`
    을 8-연결로 하면 틀림).
  - 교차 확인(C-19): 강 안에 물체가 없고 테두리에 닿지 않은 고리 장면을 `fill=True` 로 분석한 면적 열 == 메우기를 끄고
    잰 outer_px.
  - 강 둘(같은 크기, 절반 크기) 장면: lumen_many 가 나오고 details 의 second_px 가 참값입니다. 강 하나 + 작은 구멍(가장
    큰 구멍의 10 %)은 lumen_many 가 없습니다(C-10).
  - 사진 테두리에 닿은 고리(가장자리 제외 끔): lumen_edge 가 나옵니다(C-10).
  - 2.8 의 banner 마다 %d 에 9999 를 넣어 40자 이하·cp949 인코딩이 되는지 봅니다(C-04).
- `tests/unit/test_recipes_p6.py`
  - 두 파일이 읽히고 id·이름·parts 가 1.1 과 같습니다.
  - `list_recipes()`·`BUILTIN_ORDER`·`BUILTIN_NAMES` 는 그대로입니다.
  - parts 검증 오류 네 가지(1.2)의 글이 나옵니다.
  - 내 레시피로 저장한 파일에 parts 가 남고 다시 읽힙니다.
- `tests/unit/test_app_store.py` 에 더하지 않고 새 파일 `test_store_unpack_rows.py` 에 2.10 시험을 둡니다.

### 7.3 합성 장면 둘(C01·C03 대신) [약속]

새 도구 `tools/phase6_scenes.py` 하나가 장면을 PNG(600 dpi, `write_image`)와 참값 JSON 으로 씁니다. 사진은 결과 폴더가
아닌 시험 임시 폴더에 씁니다.

| 장면 | 만드는 법 | 참값 |
|---|---|---|
| `배 낟알(색).png` | `synth.scene_c01_grain_embryo()` 그대로(420×760, 낟알 셋, 배 색 (176,128,64)) | 낟알마다 낟알·배 픽셀 수, 배면적비(위 7.2), 전체 14.895 %([돌려 봄]) |
| `배 낟알(그리기).png` | 같은 낟알 셋이지만 배를 배유와 같은 색으로 칠한 장면(색으로는 배를 못 찾음) | 낟알 픽셀 수. 그릴 다각형은 정수 꼭짓점 직사각형(낟알 안)으로 정하고 넓이를 함께 적음 |
| `줄기 단면.png` | `synth.scene_c03_stem_section()` 그대로(620×660) | 바깥 263904, 강 102132, 강면적비 38.7004 %([돌려 봄]) |

- 실제 사진 C01(7.48 %)·C03(38.71 %)은 tests/fixtures·samples 에 없습니다. 그 폴더는 만들거나 고치지 않습니다.
- 합성 줄기 단면은 38.71 % 와 가까운 38.70 % 이지만 같은 사진이 아닙니다.
- 보고에는 "실제 사진 대조는 [못 함], 합성 참값과 맞음"으로 적습니다.

### 7.4 서버 시험(`tests/unit/test_app_regions_api.py`)

`p5_helpers.make_client` 를 쓰지 않고 새 helper 에서 `Session(part_recipes=True, regions_dir=tmp/영역)` 으로 만듭니다
(기존 helper 파일은 고치지 않음).

- `/api/state`
  - 레시피 순서가 1.3 과 같습니다.
  - 두 레시피 보기의 `parts` 가 있고, `regions_dir` 가 맨 위에 있습니다.
- 배 레시피 흐름
  - 표본 셋을 찍고 분석하면 `/result` columns 에 5.1 의 배 열 다섯이 색 범주 열(배유 열과 배경으로분류_px, '배' 범주
    열은 없음, C-03) 다음, SG 앞에 있습니다.
  - 값은 7.2 와 같습니다.
- `set_source` 'draw'
  - 판 번호 +1, 기록 "배 재는 법: 직접 그리기", status 그대로, job_id None 입니다.
  - 배 값이 모두 None 이고 regions_missing 경고가 납니다.
- `add`(정수 꼭짓점 직사각형)
  - 값 = 무차별 대조로 다시 센 값입니다.
  - 기록 "N번 영역 그리기", 영역 파일 생김(4.4 꼴, sha256·object·points 같음).
- 되돌리기·다시 하기
  - `changed == ["regions"]` 이고 값이 돌아갑니다. 영역 파일도 따라 바뀌고, 0개면 파일이 지워집니다.
- 오류: 4.3 의 코드마다 상태·message·advice 가 글자 그대로 나옵니다(not_part_recipe 는 seed_shape 사진으로).
- 판 번호
  - 옛 base_version 이면 409 version_conflict, 없으면 400 no_version 입니다.
  - 분석 작업 중이면 409 busy 입니다(`jobs` 를 막아 둔 JobQueue 로).
- 다시 분석(설정 바꿈) 뒤에는 주인을 다시 정합니다. 낟알 밖이 된 영역은 orphan 경고를 냅니다.
- 영역 파일 읽기
  - 사진을 닫았다 다시 열면 영역을 읽어 'draw' 로 시작합니다(state loaded).
  - 같은 이름·다른 내용 사진은 mismatch, 깨진 파일은 blocked 이고 그 파일이 바뀌지 않습니다.
  - 쓰기 실패(C-11): 시험은 root 로 돌므로 chmod 로 만든 읽기 전용 폴더는 쓰기를 막지 못합니다. 그래서 둘 가운데 하나로
    실패를 만듭니다. (가) regions_dir 자리에 같은 이름의 '파일'을 미리 만들어 폴더를 만들 수 없게 함(`os.makedirs` 가
    FileExistsError/NotADirectoryError). (나) `plantimg.app.regions.write_regions` 를 monkeypatch 로 `OSError` 를 내게 함.
    두 경우 모두 state 'failed', 영역이 메모리에 남음(/result 의 regions), 판 번호 +1, 내보내기 결과 폴더의 `영역/` 에는
    파일이 써짐(B6)을 봅니다.
  - 보지 않은 채 분석한 사진(C-02): 영역 파일이 이미 있는 사진을 열지 않고(목록에만 두고) `request_analysis` 로 분석
    → `_analysis_steps` 의 fresh 가지 → info.parts.region_file.state 가 'loaded', n_regions 가 파일의 영역 수.
    그 뒤 영역을 하나 더해도 파일에 옛 영역이 모두 남아 있습니다(덮어써 잃지 않음).
  - 붙인 뒤 생긴 파일(C-02): 파일이 없던 사진에 영역을 그리기 전에 같은 이름의 파일을 시험이 만들어 두면, add 뒤
    state 'blocked' 이고 그 파일의 바이트가 그대로입니다.
  - 같은 사진 두 폴더(C-02): 같은 바이트·같은 이름 사진을 두 폴더에서 열면 둘째는 'duplicate' 이고, 둘째에 그린 영역은
    파일에 쓰이지 않습니다.
  - 원본 폴더 안(C-18): regions_dir 를 사진 폴더 바로 아래로 주면 state 'in_source' 이고 그 폴더가 생기지 않습니다.
  - 파일 내용(C-18): 쓴 영역 파일에 `image_id` 글자가 없습니다.
  - id(C-13): r1~r5 를 담은 파일을 읽은 뒤 add 하면 새 id 가 'r6' 입니다. id 가 겹치거나 꼴이 틀린 파일은 r1… 로 새로
    매겨 읽습니다. 2003개를 담은 파일은 2000개만 읽고 'loaded_some'(상한 넘음 3), 첫 쓰기 전에 `.bak` 가 생깁니다.
- `/samples` 에서 '배' 이름 바꾸기·지우기는 400 part_category_fixed 입니다.
  - 직접 그리기에서 '배' 표본 없이 분석됩니다(missing 에 '배' 없음).
  - 분석 전 `set_source 'draw'` 의 답 `missing` 에 '배' 가 없고, `settings.samples_missing` 도 같습니다. `'color'` 로
    되돌리면 다시 들어갑니다(C-09). `/samples` 답·`/recipe` 답·`/api/images/<id>` 의 settings 도 같은 규칙입니다.
  - 직접 그리기 + '배' 표본 없이 분석 → 영역 하나 그림 → 내보내기 성공(일반 작업 오류 없음), QA 범주 다시 세기 통과
    (category_mismatch 없음), CSV 에 배 열 값이 있음(C-01). 같은 사진을 '배' 표본을 찍고 '색으로' 분석한 경우도
    내보내기가 됩니다(빼지 않은 경우의 대조).
- 어느 레시피를 따르는지(C-05)
  - 종자 형태로 분석 → '배 면적비'로 바꿈('배' 표본 없음, 다시 분석 못 함): `/result` 에 배 열 없음, `set_source 'draw'`
    200, `add` 409 not_part_recipe.
  - 배 면적비로 분석 → 종자 형태로 바꿈(stale): `/result` 에 배 열 있음, `add` 409 parts_recipe_stale, `set_source` 409
    not_part_recipe. info.parts 의 analysis_kind 'embryo', recipe_stale true.
- 축척(C-17): 축척 0.05 로 분석 → 축척을 0.1 로 바꿔 stale → add → 새 영역의 area 가 0.05 로 센 값(`float(e) * 0.05 *
  0.05`)입니다.
- GET 은 상태를 바꾸지 않음(C-21): 분석 전 배 레시피 사진에 `/api/images/<id>`·`/result` 를 여러 번 불러도 판 번호와
  `img.part_source`(None)가 그대로입니다.
- 색 범주(C-03): 배 레시피(색으로) `/result` 에 Phase 5 의 `categories`·`category_overlay` 가 있고, columns 에 `배유_비율_%`
  는 있고 `배_비율_%`·`배_px` 는 없습니다. '착색' 범주를 더해 분석하면 `착색_비율_%` 열이 있습니다.
- 주인 없는 영역(C-14): 다시 분석으로 주인이 없어진 영역이 있으면 counts.orphans ≥ 1, `clear_orphans` 로 지워지고 기록
  "주인 없는 영역 지우기(N개)" 가 되돌려집니다. 프로그램이 뺀 물체(가장자리) 위에 그리면 400 region_on_excluded 입니다.
- 되돌리기 기록(C-08): add·remove 기록에 영역 목록 전체가 들지 않습니다(기록 dict 의 items 길이 = 바뀐 영역 수). 같은
  영역 dict 가 목록과 기록에서 같은 객체(`is`)입니다. 영역의 points 배열은 쓰기 금지(`flags.writeable` 거짓)입니다.
- 줄기 단면 흐름
  - 분석 값은 7.2 와 같습니다.
  - `/regions` add 는 409 regions_not_for_lumen 입니다.
  - '염색 조직' 범주 더하기가 됩니다.
- 응답 키
  - 종자 형태 사진의 info·result·edit·undo 응답 키는 3.10 표의 새 키가 없습니다(`part_recipes=True` 세션에서도).
- 성능: 9900×14000 합성 장면(낟알 많음)에서 add 한 번의 시간을 재어 출력합니다. 단언은 넉넉히 5 s 미만으로 두고,
  보고에는 잰 값을 적습니다.

### 7.5 내보내기 시험

- `tests/unit/test_export_parts.py`(엔진 직접)
  - 열 이름·순서: 색 열 뒤·SG 앞이고 mm/px 단위 틀입니다.
  - 시트 1·CSV 값이 엔진 행 값 그대로입니다.
  - 요약의 평균·표준편차가 맞고, 내가 뺀 물체와 빈칸은 들어가지 않습니다.
  - 시트 3 의 5.5 줄과 json 의 5.6 키가 있습니다.
  - 결과 폴더 `영역/` 의 파일이 4.4 꼴입니다.
  - '부분 영역 열 요약 계산' 줄이 '요약 계산'(과 'SG 열 요약 계산') 다음에 있고, json `summary_parts` 가 있습니다.
    '열 순서' 글 끝에 PART_COLUMN_ORDER_NOTE 가 있습니다(C-15). 부분 영역이 없는 내보내기에는 셋 다 없습니다.
  - `category_hidden` 이 있는 배 사진: `배_비율_%`·`배_px` 열이 없고 `배유_비율_%` 는 있음. 섞임에서 다른 사진의 범주
    '배' 열이 생겨도 배 레시피 사진의 그 칸은 빈칸(C-03).
  - QA 주의 줄(C-04): parts.warnings 의 banner 가 draw_qa 의 banner 인자에 결과 경고 banner 다음 차례로 들어갑니다
    (draw_qa 를 감싸 인자를 잡아 봄). parts 가 없는 사진의 banner 인자는 23108ed 와 같습니다.
  - 정리(C-21): 영역 파일을 쓴 뒤 분석조건.json 쓰기를 실패시키면 결과 폴더(영역/ 포함)가 남지 않습니다.
  - 섞임(배 + 줄기 + 종자 형태): 빈칸과 '부분 영역 열 빈칸' 줄이 나옵니다.
  - CSV 는 utf-8-sig 입니다.
- `tests/unit/test_export_p6_unchanged.py` + `data/export_p6_base.json`(5.9).

### 7.6 화면 흐름(브라우저)과 캡처 [약속]

- 도구는 `tools/phase6_parts_e2e.js` 입니다(phase4_lib.js 의 도움 함수를 씁니다).
- 시험은 `tests/integration/test_app_parts_e2e.py` 입니다.
- 앱은 `python -m plantimg.app --no-browser --port 0 --results <tmp> --my-recipes <tmp> --regions <tmp>/영역` 으로 띄웁니다.
  --regions 를 반드시 줍니다. 주지 않으면 저장소의 '영역' 폴더에 씁니다.
- node·Playwright 가 없으면 건너뜁니다. 단 `PLANTIMG_REQUIRE_BROWSER=1` 이면 실패합니다(지금 규칙).
- 캡처는 `/tmp/claude-0/s/803465501770/scratchpad/p6/shots/` 에 둡니다. deviceScaleFactor 2, 1440×900 이고, 좁은 화면
  한 장은 1100×900 입니다.

| 흐름 | 걸음 | 확인 | 캡처 |
|---|---|---|---|
| A. 배 색으로 | '배 낟알(색)' 열기 → 축척 → 레시피 '배 면적비' → 표본 셋(배경·배유·배, `imageToScreen` 으로 아는 자리) → 분석 | 표의 배면적비 = 참값(소수 둘째 자리), 사진 위 배 영역이 틸블루로 칠해짐, 도움말 글, 요청 실패 0 | `p6_embryo_color.png`, `p6_embryo_color_1100.png` |
| B. 직접 그리기 | '배 낟알(그리기)' 열기 → 레시피 → 표본(배경·배유) → 분석 → [직접 그리기] → [영역 그리기] → 꼭짓점 넷 → 마지막 두 번 누름 | 답의 값 = 돌려받은 꼭짓점을 파이썬 기준 함수로 다시 센 값(정확히), 그리기 중 캡처, 닫은 뒤 표 값, Esc 로 버림, Enter 로 닫힘, Ctrl+Z 로 꼭짓점 하나 지움 → 점 없을 때 Ctrl+Z 로 영역 되돌림, 영역 파일 생김 | `p6_embryo_draft.png`, `p6_embryo_drawn.png` |
| C. 줄기 단면 | '줄기 단면' 열기 → 레시피 '줄기 단면' → 표본 배경·조직 → [범주 더하기] '염색 조직' → 표본 → 분석 | 강면적비 38.70, 등가 벽 두께 표시, 강 윤곽 칠, [영역 그리기] 없음(lumen-note 보임) | `p6_stem.png` |
| D. 내보내기 | A·B·C 를 각각 내보내기 | CSV 열 이름·값, 결과 폴더 `영역/` 파일(B 만) | (없음) |
| F. 순서(C-07) | B 에 이어: 다각형 닫기 직후(답 오기 전) Ctrl+Z → 답 뒤 한 번 되돌려짐(409·빨간 오류 글 없음). 다각형 셋을 빠르게 닫기 → 셋 모두 들어감. 그리던 중 Ctrl+S(내보내기) → 꼭짓점이 남고, 끝난 뒤 Enter 로 닫힘. 되돌리기 답 뒤 표 값·사진 위 영역·영역 수가 바뀜. 한글 입력기 조합 중 Enter(isComposing 참인 키 사건을 보냄)는 닫지 않음 | 요청 실패 0, version_conflict 0 | (없음) |
| G. 모자란 범주(C-09) | '배 낟알(그리기)' 에서 레시피 고른 뒤 분석 전에 [직접 그리기] → 표본 배경·배유만 찍음 | [분석] 단추가 켜짐, 분석 성공 | (없음) |
| E. 그대로 | 종자 형태 흐름 한 번(기존 phase4 흐름 도구의 짧은 걸음) | 부분 영역 칸이 숨어 있음, 요청 실패 0 | (없음) |

### 7.7 바뀌지 않음 확인

- 기존 시험 전부를 기대값 그대로 지나야 합니다. 특히 부록 C 의 엄격 시험입니다.
- 지문 시험(5.9)과 `test_app_seed_unchanged_p6.py` 를 돌립니다.
- 기존 브라우저 흐름(test_app_color_e2e 등)은 앱이 레시피 여섯을 보이는 상태에서 지나야 합니다. 레시피 목록 inView
  단언이 여기에 해당합니다(1.3).

### 7.8 명령

```bash
cd /home/user && PLANTIMG_REQUIRE_BROWSER=1 PYTHONDONTWRITEBYTECODE=1 NODE_PATH=$(npm root -g) \
  /home/user/.venv/bin/python -m pytest -q -p no:cacheprovider -rs
```

- 앞에서 돌립니다(nohup·& 이면 Ctrl+C 시험이 실패함).
- 보고에는 passed·skipped 수를 적습니다.

---
## 8. 이번에 하지 않는 것과 틀만 두는 것

| 항목 | 이번 처리 | 까닭·다음 |
|---|---|---|
| 붓으로 그리기 | 틀만(끈 단추 + '다음 판에 넣습니다') | viewer 계약(생성 옵션 집합 고정) 안에서는 끄는 좌표를 받을 길이 없음. 계약을 넓히는 결정이 필요(다음 판) |
| 자동 배 분리(학습 모델) | 하지 않음 | SPEC 7장 '후순위'. 이번에 저장하는 영역 파일이 학습 자료가 됨 |
| 꼭짓점 옮기기·영역 하나 골라 고치기 | 하지 않음 | 지우고 다시 그림. [고른 물체의 영역 지우기]·되돌리기로 대신 |
| QA 그림에 영역·강 윤곽 그리기 | 하지 않음. 주의 줄(2.8 banner)만 넣음(5.10, C-04) | qa.py 는 틸블루를 화면 전용으로 정해 둠(모듈 설명). QA 에서의 표시 규칙(DESIGN 2.4 갱신)을 정한 뒤(Phase 8). 배 색으로는 QA 의 범주 칠로 보임. SPEC 11장 표·DECISIONS 에 이 결정을 적음 |
| 색으로 배·강 윤곽의 2진 전송 | 하지 않음(JSON + 300000 꼭짓점 상한 + 알림) | [돌려 봄] 낟알 900개에서 1.45 MB(부록 A-7). 「엔진」이 잰 /result 가 5 MB 를 넘으면 `GET /api/images/<id>/part-outlines`(encode_outlines 꼴)로 옮김(C-12) |
| 붙인 단면·강 둘을 나눠 재기 | 하지 않음. `lumen_many` 로 알림 | 둘째 구멍을 둘째 강으로 셀 정의가 필요(C-10) |
| 줄기 단면의 강 직접 그리기(갈라진 단면) | 하지 않음 | 강이 바깥과 이어진 단면은 lumen_missing·작은 강으로 보임. 물체 밖을 영역으로 세는 다른 정의가 필요 |
| 일반 '부분면적' kind(배 말고 다른 부분) | 하지 않음 | 열 이름 규칙(5.1)만 정해 둠. 레시피 parts.kind 를 늘리면 됨 |
| 면적비 → 무게비 환산 | 하지 않음 | 결과 수치를 바꾸지 않음(CLAUDE.md). 관계 확인은 Phase 9 |
| 일괄 처리에서 영역 파일 쓰기 | 하지 않음 | Phase 7. 영역 파일 꼴(4.4)은 그대로 읽게 설계 |
| C01·C03 실제 사진 캡처 | [못 함] | 사진이 없음(fixtures·samples 편집 금지). 합성 참값으로 대신(7.3) |
| 그리기 시간(낟알 하나 몇 초) | [못 함] | 사람 확인 항목(PROMPTS). 흐름 시험은 요청 시간만 잼 |

---

## 9. 바꾼 것과 까닭(BRIEF 와 다른 것)

- **B1. 영역을 '사진 설정'이 아니라 사진 상태(`ImageState.regions`)에 둡니다.**
  - 사진 설정(`img.settings`)은 레시피를 바꾸면 `default_settings` 가 새로 만들어 영역이 사라집니다.
  - 분석·설정 되돌리기도 스냅숏을 통째로 되돌려 영역이 함께 바뀝니다.
  - 영역은 원본 좌표 자료라 분석과 무관하므로 빼기(user_excluded)처럼 따로 둡니다.
  - 스냅숏 키를 바꾸지 않으므로 기존 되돌리기 시험도 그대로입니다.
- **B2. 배 재는 법(색으로/직접 그리기)도 사진 상태(`ImageState.part_source`)에 두고, 바꿔도 다시 분석하지 않습니다.**
  - 색으로 값은 분석 때 늘 세어 두고, 직접 그림 값은 영역으로 셉니다. 그래서 고르는 즉시 보일 수 있습니다.
  - BRIEF 는 '스위치'만 정했습니다.
- **B3. 새 레시피는 `plantimg/recipes/parts/` 하위 폴더에 두고 `Session(part_recipes=True)` 일 때만 목록에 넣습니다.**
  - 기존 시험 넷이 기본 레시피 목록을 글자 그대로 잽니다: test_app_samples_api.py:135·944,
    test_app_recipe_save.py:281·293, test_recipes_p5.py:87.
  - 기대값을 고칠 수 없으므로 앱 실행만 켭니다. 앱 사용자는 여섯을 봅니다.
- **B4. 배 레시피는 '배' 범주의 색 범주 열 둘(`배_px`, `배_비율_%`)만 내지 않습니다(2판에서 좁힘, C-03).**
  - 색으로 재면 `배_비율_%` 가 `배면적비_%` 와 같은 값이라 겹칩니다.
  - 직접 그리기면 서로 다른 두 배 값이 한 표에 생겨 헷갈립니다.
  - 다른 범주(배유, 사용자가 더한 범주) 열은 냅니다. SPEC 9장 표의 '배 면적비: 색 범주 선택'과 맞습니다.
  - 화면의 [색 범주] 겹쳐 보기·범례(`categories`·`category_overlay`)는 그대로 보입니다. QA 그림의 범주 칠도 그대로입니다.
  - 1판은 배 레시피의 색 범주 열을 모두 끄고 화면 `_color_info` 의 ratios 도 끄려 했습니다. 그러면 겹쳐 보기가 사라지고
    SPEC 9장과 어긋났습니다.
- **B5. 영역 파일 이름에 SHA-256 앞 12자리를 붙입니다(`<이름>_<sha12>.json`).**
  - BRIEF 는 '사진마다 한 파일, SHA 가 다르면 읽지 않고 알림'입니다.
  - 이름만으로 파일을 만들면, 내용이 바뀐 같은 이름 사진에 새로 그릴 때 옛 학습 자료를 덮어씁니다.
  - '이름은 같고 SHA 가 다른 파일'은 mismatch 로 알립니다(BRIEF 의 알림 그대로).
- **B6. 결과 폴더의 영역 파일은 원래 파일을 복사하지 않고 내보낼 때의 영역을 같은 꼴로 새로 씁니다.**
  - 원래 파일 저장이 실패했거나(failed·blocked) 영역 폴더가 없을 때도 결과 폴더에는 남게 하려는 것입니다.
  - 내용은 복사본과 같습니다.
- **B7. 강을 찾지 못한 단면은 강면적·강면적비·등가벽두께를 빈칸으로 둡니다(2판에서 바꿈, C-10).**
  - 바깥면적·벽면적(= 바깥면적)·그밖구멍(0)은 값을 냅니다.
  - BRIEF 는 '등가벽두께 빈칸 + 주의, 설계에서 다시 봄'이었습니다. 1판은 강면적·강면적비를 0 으로 두었습니다.
  - 바꾼 까닭: 갈라진 단면(C 자)은 강이 있는데도 0 이 들어가 영상별 요약의 강면적비 평균을 말없이 끌어내렸고, 같은
    요약에서 두께 평균만 그 행을 빼 두 열의 n 이 달랐습니다. 사진만으로는 '정말 속이 찬 단면'과 '갈라진 단면'을 가릴 수
    없으므로 둘 다 '정의 밖' 빈칸 + 경고 하나의 뜻으로 둡니다.
  - 1판의 안(넓이 0)은 Q5 의 대안으로 남깁니다.
- **B8. 벽면적은 '바깥 − 강'으로 정하고 작은 구멍(그밖구멍)을 벽에 넣습니다.**
  - BRIEF 는 벽면적 정의를 정하지 않았습니다.
  - 등가벽두께와 같은 두 넓이에서 나오게 하려는 것입니다.
  - 면적 열(구멍 뺀 픽셀)과의 관계는 `벽면적 = 면적 + 그밖구멍` 입니다(Q9).
- **B9. C01 은 배 픽셀 수를 아는 합성 장면(전체 14.895 %)으로, C03 은 기존 합성 고리 단면(38.7004 %)으로 대신합니다.**
  - BRIEF 는 C01·C03 사진이 없다는 사실만 적었습니다.
  - 7.48 % 를 흉내 낸 장면은 만들지 않습니다. 수치를 맞추는 것이 목적이 아니라 참값과 같은지가 목적입니다.
- **B10. 일반 이름 `부분면적_mm2`·`부분면적비` 열은 두지 않고 배·강 이름 열만 둡니다.**
  - BRIEF 가 '관계를 정하라'고 한 항목의 추천안입니다(Q4).
  - SPEC 7·11장에 대응을 적습니다.
- **B11. 직접 그리기 영역은 '직접 그리기'를 고른 동안에만 더할 수 있습니다(`draw_not_chosen`).**
  - 색으로 재는 동안 그린 영역이 값에 쓰이지 않는데 그려지면 헷갈리기 때문입니다.
- **B12. 영역 파일 기본 폴더는 저장소 뿌리의 `영역` 이고, `--results` 를 바꿔도 따라가지 않습니다(C-18).**
  - BRIEF 는 '결과 폴더와 같은 상위의 `영역` 폴더'입니다. 기본 결과 폴더(`<저장소 뿌리>/results`)에서는 둘이 같은
    자리입니다.
  - 다른 점은 `--results D:\결과` 처럼 결과 폴더를 따로 줄 때입니다. 그 상위는 드라이브 뿌리(`D:\`)가 되어 `D:\영역`
    이 생깁니다. '내 레시피' 폴더(Phase 5 설계 2.6, paths.py 의 DEFAULT_MY_RECIPES_DIR 설명)가 같은 까닭으로 결과
    폴더를 따라가지 않으므로 같은 규칙을 씁니다. 바꾸려면 `--regions` 를 줍니다.
- **B13. 배 조각 알림은 BRIEF 대로 조각이 둘 이상이면 내되, 낟알마다가 아니라 사진에 한 줄이고 '가장 큰 조각 밖 배
  픽셀' 비율을 함께 적습니다(C-20, Q21).**
- **B14. 영역 요청의 레시피 판정을 둘로 나눕니다: 그리기·지우기는 보관본 레시피, 배 재는 법 고르기는 지금 레시피(C-05,
  Q23).**

---

## 10. 열린 질문과 추천안

사용자가 '모두 추천안대로' 할 수 있게 질문마다 추천안을 정했습니다. 구현자는 추천안대로 만듭니다.

| 번호 | 질문 | 추천안 | 까닭 |
|---|---|---|---|
| Q1 | 영역을 어디에 둘까(사진 설정 vs 사진 상태) | 사진 상태(B1) | 레시피 바꾸기·되돌리기에 지워지지 않음, 엄격 키 시험 지킴 |
| Q2 | 영역 파일 폴더와 이름 | 저장소 뿌리 `영역`(+ `--regions`), `<이름>_<sha12>.json`(B5, B12) | '내 레시피'와 같은 자리 규칙, 덮어쓰기 없음. 대안: `results_dir` 의 상위/영역(BRIEF 글 그대로) |
| Q3 | 배 레시피에서 색 범주 열을 낼까 | '배' 범주 열 둘만 빼고 나머지는 냄(B4, 2판) | 같은 값의 열이 겹치지 않게 하면서 SPEC 9장 '색 범주 선택'과 겹쳐 보기를 지킴. 대안: 배 레시피는 색 범주 열 없음(1판, SPEC 9장을 고쳐 적어야 함) |
| Q4 | 열 이름: 일반 이름(부분면적) vs 배 이름 | 배 이름(`배면적_mm2` 등). SPEC 에 대응 적음(B10) | 연구자가 바로 읽음. 일반 kind 는 다음에 |
| Q5 | 강이 없는 단면의 값 | 강면적·강면적비·두께 모두 빈칸 + 경고(B7, 2판) | '정의 밖'이 한 뜻, 요약의 n 이 세 열에서 같음, 갈라진 단면이 평균을 말없이 끌어내리지 않음. 대안(1판): 강면적·강면적비 0, 두께만 빈칸(구멍 픽셀 0 을 잰 값으로 봄) |
| Q6 | 배가 없는 낟알(색으로) / 영역을 안 그린 낟알(직접 그리기) | 색으로: 넓이·비율 0, 길이·폭 빈칸 + 경고. 직접 그리기: 모두 빈칸 + 경고 | '배 0'과 '아직 안 그림'을 구별 |
| Q7 | 붓 | 틀만(끈 단추 + 안내)(8장) | viewer 계약을 넓히지 않고는 못 만듦 |
| Q8 | QA 그림에 영역을 그릴까 | 윤곽은 이번에는 그리지 않고, 부분 영역 경고는 QA 주의 줄에 넣음(5.10, 8장) | QA 의 틸블루 금지 규칙과 DESIGN 2.4 를 함께 정할 일. SPEC 11·DECISIONS 에 적음 |
| Q9 | 벽면적에 작은 구멍을 넣을까 | 넣음(바깥 − 강)(B8) | 등가벽두께와 같은 두 넓이, 면적 열 + 그밖구멍과 같음 |
| Q10 | 새 레시피를 언제 보일까 | 앱 실행(`part_recipes=True`)에서만. 라이브러리·시험 기본은 안 보임(B3) | 기존 시험 기대값을 고칠 수 없음 |
| Q11 | 영역을 그리면 다시 분석할까 | 하지 않음. 그 자리에서 값만 다시 셈(작업 없음, stale 아님) | 라벨이 그대로이고, 0.3 s 안쪽([돌려 봄]) |
| Q12 | 영역이 0개가 되면 파일을 | 지움(되돌리면 다시 씀) | 빈 파일을 남기지 않음 |
| Q13 | 색으로 재는 동안에도 그리게 할까 | 막음(`draw_not_chosen`)(B11) | 값에 쓰이지 않는 그림으로 헷갈림 |
| Q14 | 변이 엇갈린 다각형 | 받지 않음(`region_self_cross`) | 짝홀 규칙의 넓이가 그린 사람 뜻과 다름 |
| Q15 | 강 안에 따로 센 물체 | 강에 넣고 경고(lumen_objects) | test_a04 의 강 정의와 같음. 그 물체 행은 사용자가 뺌 |
| Q16 | 영역 파일 저장 실패 | 영역은 받아들이고 알림(failed). 결과 폴더에는 남음(B6) | 그리기 흐름을 끊지 않음 |
| Q17 | 다각형 닫는 거리 | 첫 점 8 CSS px, 두 번 누름 4 CSS px, Enter | 손떨림 정도. 확대와 무관하게 화면 거리 |
| Q18 | 꼭짓점·영역 수 상한 | 다각형당 1000, 사진당 2000 | 엇갈림 판정·요청 크기(1 MiB) 안 |
| Q19 | 영역 파일이 있으면 직접 그리기로 시작할까 | 영역을 하나 이상 읽었으면 'draw' 로 시작 | 저장해 둔 그림을 다시 열면 그 값을 보는 것이 자연스러움 |
| Q20 | 판 번호(plantimg.__version__) | 0.3.0 → 0.4.0(Phase 5 가 판을 올리지 않았으면 함께) | 새 결과 열·파일 꼴이 생김. 「엔진」이 Phase 5 커밋의 판 기록을 보고 정함. 그래서 xlsx·json 은 23108ed 와 '프로그램' 줄이 다르고, 같은 것은 변하는 줄을 뺀 지문과 CSV 바이트입니다(5.9, C-16) |
| Q21 | 배 조각 알림에 문턱을 둘까 | 두지 않음. 사진에 한 줄, 글에 '가장 큰 조각 밖 배 픽셀 최대 x %'(2.6, C-20) | [돌려 봄] 약한 번짐에도 낟알마다 8~10 조각(부록 A-8). 문턱은 근거 사진 없이 정하게 됨. 대안: 밖 비율 5 % 이상일 때만 알림 |
| Q22 | 강이 여럿인 단면 | 가장 큰 구멍만 강, 둘째가 25 % 이상이면 `lumen_many`(2.7, C-10) | 0.25 는 [어림]. 대안: 알림 없음(1판) |
| Q23 | 영역을 그린 뒤 다른 레시피로 바꾼 사진 | 값·열·그리기는 보관본 레시피, 배 재는 법 고르기는 지금 레시피(3.11, C-05) | 분석 전에 [직접 그리기]를 골라야 '배' 표본 없이 분석할 수 있음 |
| Q24 | 같은 사진을 두 폴더에서 열었을 때 영역 파일 | 먼저 붙인 사진만 씀, 나중 사진은 `duplicate`(3.12, C-02) | 두 사진이 한 파일을 번갈아 덮어쓰지 않게 |
| Q25 | 영역 파일 폴더가 사진 폴더 안일 때 | 읽지도 쓰지도 않음(`in_source`)(4.4, C-18) | 결과 폴더와 같은 '원본 폴더에 쓰지 않음' 규칙 |

---

## 부록 A. 돌려 본 것(명령과 출력)

모두 `/home/user/.venv/bin/python`(3.13)으로, 스크립트는 `/tmp/claude-0/s/803465501770/scratchpad/p6/design/` 에 있습니다.

### A-1. C01 합성을 지금 엔진(표본색, 종자)으로 분석 — `c01_check.py`

```
names ['배경', '배유', '배'] nobj 3 rows [(1, 36198.0), (2, 32048.0), (3, 29148.0)]
1 36198 5742 {'배유': 84.13724515166584, '배': 15.862754848334163}
2 32048 4716 {'배유': 85.28457314028957, '배': 14.715426859710433}
3 29148 4049 {'배유': 86.10882393303143, '배': 13.891176066968574}
truth [{'낟알': 32048, '배': 4716, 'center': (140.0, 210.0)}, {'낟알': 36198, '배': 5742, 'center': (380.0, 205.0)}, {'낟알': 29148, '배': 4049, 'center': (620.0, 212.0)}]
```

- 엔진이 참값 픽셀 수를 그대로 냅니다. 라벨 순서는 래스터 순서라 가운데 낟알이 1번입니다.
- 전체 배면적비(배 합 ÷ 낟알 합)는 14507 / 97394 = 14.895 % 입니다.

### A-2. C03 합성을 줄기 단면 엔진(표본색)으로 분석하고 2.7 정의로 강 계산 — `c03_check.py`

```
nobj 1 [(1, 161772.0, 600.8527273800128)] {... 'holes_filled': 0 ...}
1 Aout 263904 nholes 1 lumen 102132 others 0 ratio% 38.700436522371774 wall 161772 area 161772
eq wall thickness px 109.52888788941206
truth 263904 102132 38.700436522371774
```

### A-3. 다각형 채우기(픽셀 중심·짝홀·반열림) — `raster_check.py`

```
random mismatch px 0            # 무작위 60개, 무차별 대조와 견줌
circle64 px 125484 shoelace 125461.94 diff% 0.0176
tri px 45                        # (0,0),(10,0),(0,10): 빗변 위 중심 9개가 빠짐(넓이 50)
skimage rect 10x7 -> 88          # 경계 포함 규칙이라 쓰지 않음
cv2.fillPoly rect 10x7 -> 88
big raster s 0.091 12565608      # 꼭짓점 300, 반지름 2000, 14000×9900 전체 마스크
```

직사각형 세 개(10×7, 40×30 사진 전체, 1×1)의 픽셀 수 = 넓이는 assert 로 확인했습니다. 이 스크립트의 `rasterize` 와
`brute` 함수를 시험의 기준 함수로 옮겨 써도 됩니다.

### A-4. 압축 라벨 줄 범위 풀기 — `unpack_check.py`(합성 9900×14000, 물체 900)

```
objects 900
pack s 0.88 MB 2.59
unpack all s 0.52
rows 100 600 s 0.026 30
rows 7000 7500 s 0.149 510
rows 13400 13999 s 0.258 900
```

### A-5. 배 가장 큰 조각의 Feret·MinFeret(measure_labels 로) — `feret_check.py`

```
1 pieces 1 Area 5742.0 Feret 88.843 MinFeret 84.853
2 pieces 1 Area 4716.0 Feret 80.753 MinFeret 76.368
3 pieces 1 Area 4049.0 Feret 73.98 MinFeret 71.418
s 0.017
```

### A-7. 색으로 배 윤곽의 크기(C-12) — `outline_size_check.py`(2판에서 돌림)

9900×14000 라벨에 배(반지름 30×24 px 타원, 61×49 px) 900개를 30×30 으로 두고 `plantimg.measure.outline_polygons` 를
불러 4.5 의 JSON 꼴로 썼습니다.

```
objects 900 vertices 118800 per 132.0 outline s 0.66
json bytes compact 1446373 default 1684872
```

- 배 하나 132 꼭짓점, 합 118,800(상한 300,000 안), JSON 1.45 MB(공백 없음)·1.68 MB(기본 꼴).
- 조각이 여럿이 되는 번진 사진에서는 더 늘어납니다([못 함], 「엔진」이 잼).

### A-8. 번진 C01 에서 배 조각 수(C-20) — `pieces_blur_check.py`(2판에서 돌림)

`synth.degrade(rgb, 번짐 σ, 잡음 σ)` 로 C01 합성을 흐리게 한 뒤 표본 셋(참 색)으로 종자 분석. 낟알마다
(번호, 낟알 px, 배 px, 8-연결 조각 수, 가장 큰 조각 밖 배 픽셀 %).

```
blur 0 noise 0 nobj 3 [(1, 36198, 5742, 1, 0.0), (2, 32048, 4716, 1, 0.0), (3, 29148, 4049, 1, 0.0)]
blur 1.0 noise 3.0 nobj 3 [(1, 36206, 5754, 8, 0.122), (2, 32058, 4727, 10, 0.19), (3, 29157, 4060, 8, 0.172)]
blur 2.0 noise 3.0 nobj 3 [(1, 36300, 5783, 26, 0.467), (2, 32162, 4763, 32, 0.777), (3, 29249, 4091, 26, 0.66)]
blur 1.0 noise 8.0 nobj 3 [(1, 36251, 5791, 37, 0.673), (2, 32094, 4752, 29, 0.652), (3, 29194, 4097, 34, 0.928)]
blur 3.0 noise 5.0 nobj 3 [(1, 36405, 5882, 89, 1.768), (2, 32254, 4854, 91, 2.349), (3, 29350, 4196, 84, 2.741)]
```

- 약한 번짐에도 모든 낟알이 여러 조각입니다. 그래서 `embryo_pieces` 는 실제 사진에서 거의 늘 나올 것입니다. 글에 밖
  비율을 넣어 판단하게 합니다(2.6, Q21).
- 번짐이 세질수록 배 픽셀 수도 참값보다 늘어납니다(예: 5742 → 5882). 이것은 Phase 5 색 범주 분류의 성질이고 이번에
  바꾸지 않습니다(결과 수치를 보정하지 않음).

### A-6. 돌려 보지 않은 것

- 전체 pytest(이 설계는 코드를 고치지 않아 돌리지 않았습니다).
- 레시피 목록 칸 높이(1.3), 실제 사진 라벨의 풀기 시간(2.11), 화면 그리기 동작은 [어림] 입니다.
- 2판에서 새로 정한 기준값 셋은 근거 사진 없이 정했습니다([어림]): `LUMEN_MANY_RATIO = 0.25`, 잘린 영역 알림 80 %,
  윤곽 상한 300000. 되돌리기 기록의 메모리(3.6)도 셈으로만 어림했습니다.
- C-01 의 ValueError 는 비판자가 돌려 확인했다는 것을 받아들였고, 이 설계에서 다시 돌리지 않았습니다. 고친 뒤의 확인은
  7.4 의 시험이 합니다.

---

## 부록 B. 구현자별 파일 목록

「엔진」(새 파일 ★)

- ★ `plantimg/parts.py`
- ★ `plantimg/recipes/parts/embryo_area.json`, ★ `plantimg/recipes/parts/stem_section.json`
- `plantimg/recipes/__init__.py`: PART_* 이름, `load_part_recipe`, `parts` 검증. 기존 이름은 그대로
- `plantimg/app/store.py`: `unpack_rows` 더함
- ★ `plantimg/app/regions.py`: 영역 파일
- `plantimg/app/engine.py`: parts 함수·PART_* 다시 내보내기
- `plantimg/app/session.py`: 1.3, 3장 전부(3.11 레시피 판정, 3.12 영역 파일 붙이기 포함), 4.1~4.5,
  `_engine_samples_of`·`_missing_for`·`_settings_view(source=)`·`_can_analyze(source=)`(3.7), `_arch_columns` 의 '배' 열
  빼기·`_export_color_entry` 의 `category_hidden`(5.1)
- `plantimg/app/server.py`: `POST /api/images/<id>/regions` 경로(본문 크기 MAX_BODY_BYTES 규칙 그대로)
- `plantimg/app/paths.py`: `DEFAULT_REGIONS_DIR`
- `plantimg/app/__main__.py`: `--regions`, `TEXT_REGIONS`, Session 인자
- `plantimg/export.py`: 5장(5.5 줄 자리, `summary_parts`, `category_hidden`, `영역` 을 made_dirs 에, 5.10 QA 주의 줄)
- `.gitignore`: `영역/`
- ★ `tools/phase6_scenes.py`
- 시험(새 파일)
  - ★ test_parts_polygon.py, ★ test_parts_embryo.py, ★ test_parts_lumen.py, ★ test_recipes_p6.py
  - ★ test_store_unpack_rows.py, ★ test_app_regions_api.py, ★ test_export_parts.py
  - ★ export_p6_scenes.py, ★ data/export_p6_base.json, ★ test_export_p6_unchanged.py, ★ test_app_seed_unchanged_p6.py
- 문서
  - docs/SPEC.md: 7장 정의 확정과 이름 대응, 9장 레시피 표에 둘, 11장 열 자리, 12장 화면.
  - docs/SPEC.md 9장 표 '배 면적비' 줄: 색 범주 '선택(‘배’ 범주 열은 배면적 열과 겹쳐 내지 않음)'(C-03). 11장 QA 그림
    줄: 'Phase 6 은 부분 영역 윤곽을 그리지 않고 주의 줄만 넣음(Phase 8)'(C-04). 11장 열 순서에 부분 영역 열 요약 계산
    줄(C-15).
  - docs/DECISIONS.md: 'Phase 6' 결정 B1~B14·Q 추천안(Q1~Q25).
  - 사용수칙.txt (2): 영역 대기열 한 줄(4.6, C-07).
  - 00_README_작업요약.md 타임라인.
  - CLAUDE.md '코드만 봐서는 알 수 없는 결정'에 영역 파일 폴더 한 줄을 넣을지 사용자에게 묻기(제안만).

「화면」

- `plantimg/app/static/index.html`: 6.2
- `plantimg/app/static/app.js`
  - TEXT(6.8), 그리기 상태·onViewerPoint 분기·키(6.3), postRegions·regionQueue(4.6)
  - 표 열(5.2), 고른 물체 칸(6.5), 부분 영역 칸 그리기
- `plantimg/app/static/viewer.js`: setOptions 의 `regions`·`regionDraft`, style 의 region 토큰, 그리기(6.4)
- `plantimg/app/static/app.css`: `.parts-box` 여백 정도(토큰만)
- 시험·도구(새 파일): ★ tests/unit/test_app_static_p6.py, ★ tools/phase6_parts_e2e.js,
  ★ tests/integration/test_app_parts_e2e.py
- 캡처: `/tmp/claude-0/s/803465501770/scratchpad/p6/shots/`(7.6 표의 다섯 장)

두 사람이 함께 볼 것: 4.2(응답), 4.3(오류 글), 4.5(/result 의 parts), 5.2(화면 열), 6.8(화면 글).

---

## 부록 C. 기대값을 고칠 수 없는 엄격 시험(이 설계가 지키는 것)

| 시험 | 재는 것 | 이 설계의 대응 |
|---|---|---|
| test_app_samples_api.py:135, :944 | /api/state 레시피 id 목록(기본 넷) | `part_recipes` 기본 False(1.3) |
| test_app_recipe_save.py:125, :281, :293 | 목록 앞 넷·묶음 '기본'×4 | 같음 |
| test_recipes_p5.py:87 | `list_recipes()` == 네 파일 | 새 파일은 하위 폴더(1.3) |
| test_app_samples_api.py:141 | 레시피 보기 키 집합(목록 전부) | 새 레시피가 그 세션 목록에 없음. 기존 레시피 보기에는 parts 없음 |
| test_app_seed_unchanged_p5.py 전부 | 종자 형태 흐름의 info·result·row·edit·undo·export 키, analyze_image 인자 키, export 항목·인자 키 | 새 키는 부분 영역 레시피 사진만(3.10), analyze_image 인자 그대로(3.4), export 항목 새 키는 parts 사진만(5.8) |
| test_app_static_ui.py:966–984 | viewer 메서드 17개·생성 옵션 6개, `viewer.<메서드>(` 직접 부르기 없음 | setOptions 키만 더함(6.4). 닫기 거리는 `viewerCall('imageToScreen', …)`(6.3, C-06) |
| test_app_color_refix.py:102 | 표본 거절 뒤 레시피 목록의 aria-disabled 가 'false' | `recipeLocked` 에 더하는 것은 `isBusy('regions')`·`regionDraining` 뿐이라 Phase 5 흐름에서는 늘 거짓(4.6, C-07) |
| test_app_static.py:253 | PHOTO_ 토큰 집합 = colors.py | 새 토큰 없음(있는 region 토큰만 읽음) |
| test_api.py:22 | `plantimg.api.__all__` | api.py 에 더하지 않음(2장 머리) |
| test_export_p5_unchanged.py | 색 열 없는 내보내기 = 1bf70fc | 부분 영역 없으면 한 줄·키·파일도 더하지 않음(5장) |
| test_app_static*(trackAnalysis 세 곳, @media 셋, .style, 색 문자열) | 정적 규칙 | 6.9 |
| test_app_color_e2e.py:400 | 레시피 목록이 굴리지 않고 다 보임(1440×900) | 여섯 + 내 레시피 하나가 288 px 안 [어림], 넘치면 max-height 만 올림(1.3) |

---

## 비판 처리(1판 → 2판, 2026-12-20)

1판 원본: `/tmp/claude-0/s/803465501770/scratchpad/p6/design/DESIGN_P6.before_fix1.md`. 2판에서 새로 돌린 것은 부록 A-7·A-8
(스크립트는 같은 폴더의 `outline_size_check.py`·`pieces_blur_check.py`)과 코드 대조(23108ed 의 session.py·export.py·
app.js·viewer.js·measure.py·test_app_static_ui.py·export_p5_scenes.py)입니다. 코드는 고치지 않았습니다.

| id | 처리 | 어떻게(고친 자리) 또는 까닭 |
|---|---|---|
| C-01 | 받아들임 | 뺄 범주를 사진 상태(part_source)가 아니라 보관본 자료(레시피 사본의 parts + 설정의 표본)만으로 `_engine_samples_of` 안에서 정합니다. 분석과 내보내기가 같은 함수·같은 꼴의 입력을 씁니다(3.7 의 1, 3.4). 시험: 직접 그리기 + '배' 표본 없이 분석 → 내보내기 성공 → QA 범주 다시 세기 통과(7.4). |
| C-02 | 받아들임 | `_attach_region_file(img)` 를 SHA 가 정해지거나 바뀌는 모든 자리(`_load_work`, `_analysis_steps` 의 fresh)에서 부릅니다. 쓰기 직전 '이 세션이 읽거나 쓴 적 없는 파일이 있으면 blocked', 같은 파일 이름을 쓰는 둘째 사진은 `duplicate`(3.12, 4.4, Q24). 시험 셋(보지 않고 분석, 붙인 뒤 생긴 파일, 두 폴더)(7.4). |
| C-03 | 받아들임(범위를 좁히는 안) | `_color_info` 는 그대로 두어 `categories`·`category_overlay`·범례가 남습니다. 열 빼기는 `_arch_columns`(화면)와 새 항목 키 `category_hidden`(내보내기)에서만 하고, 빼는 것은 parts.category('배')의 두 열뿐입니다. 배유·사용자 범주 열은 냅니다(5.1, B4, Q3, 레시피 note 1.1). SPEC 9장 표 글을 맞춰 적습니다(부록 B). 시험: /result 에 categories·category_overlay 있음, 배_비율_% 없음, 착색 열 있음(7.4). |
| C-04 | 받아들임 | 2.8 경고마다 QA 주의 줄 글(banner, 40자·cp949 시험)을 정하고, 내보내기 항목 `parts.warnings` 로 넘겨 `_qa_image` 가 결과 경고 banner 다음에 붙입니다(2.8, 5.8, 5.10). 윤곽은 이번에는 그리지 않기로 하고 SPEC 11장 표·DECISIONS 에 적게 했습니다(5.10, 8장, Q8). 시트 3 사진별 줄에 '부분 영역 주의'도 둡니다(5.5). |
| C-05 | 받아들임 | [약속] 3.11: 값·열·주인·그리기/지우기는 보관본 레시피, 배 재는 법 고르기·모자란 범주는 지금 설정 레시피. 둘이 다르면 add 등은 409 `parts_recipe_stale`. info.parts 에 `analysis_kind`·`recipe_stale` 을 보내 화면이 같은 기준으로 단추를 켭니다(4.1, 4.3, 4.5, 6.1, 6.3, B14, Q23). set_source 를 stale 로 막지 않은 까닭: 분석 전에 [직접 그리기]를 골라야 '배' 표본 없이 분석할 수 있기 때문입니다. |
| C-06 | 받아들임 | 닫기 거리를 `viewerCall('imageToScreen', x, y)`(돌려주는 값 [sx, sy], 23108ed viewer.js 2128행)로 재고, 값이 없으면 거리 판정을 하지 않습니다(6.3). 정적 확인 항목·부록 C 에 더했습니다(6.9). |
| C-07 | 받아들임 | (1) deferHistory·runDeferredHistory 판정에 `regionDraining`·`isBusy('regions')`(4.6). (2) recipeLocked·samplesLocked·분석 시작·[레시피로 저장]에 같은 조건, 반대로 영역 단추는 다른 요청 중에 잠금(4.6). (3) undo/redo 답의 changed 에 regions·part_source 가 오면 공용 `applyPartsAnswer`(6.3). (4) 내보내기 잠금은 그리기를 끝내지 않고 닫기만 막음, 버릴 때는 언제나 regionDiscarded(6.3, 6.8). 사용수칙.txt (2)에 한 줄(4.6, 부록 B). 흐름 시험 F(7.6). |
| C-08 | 받아들임 | 기록에는 바뀐 것만(add: 영역 하나와 자리, remove: 지운 영역들과 자리). 영역 dict 는 만든 뒤 바꾸지 않고 points 는 읽기 전용 numpy 배열이라 목록·기록·캐시가 사본 없이 나눠 가집니다. 주인은 `parts_cache['owners']` 로 분리해 기록의 주인 값을 믿을 일이 없습니다(3.1, 3.2, 3.5, 3.6). 메모리 상한 어림(3.6)과 시험(7.4). |
| C-09 | 받아들임(화면 쪽은 일부 바꿈) | 서버 다섯 곳을 `_missing_for(recipe, settings, source)` 하나로(3.7 의 2 표), set_source 답에 missing·settings. 화면은 서버 목록을 기준으로 하되, 서버 목록이 없는 때(기다리는 표본을 보일 때)를 위해 `missingCategories` 가 info.parts 로 같은 규칙을 셉니다. '화면은 서버 목록만 따른다'를 글자 그대로 하지 않은 까닭은 Phase 5 의 화면이 기다리는 표본(samples_pending)에 대해 서버 목록 없이 세고 있어, 그 경로를 바꾸면 Phase 5 흐름이 바뀌기 때문입니다. '배' 표본이 낟알 윤곽에 주는 영향은 안내(drawSamplesHint)와 add 답의 `region_clip` 알림으로 알립니다(3.7 의 3, 6.3, 6.8). 시험(7.4, 흐름 G). |
| C-10 | 받아들임 | (1) 강이 없으면 강면적·강면적비·등가벽두께 모두 빈칸을 추천안으로 바꾸고 1판 안을 대안으로 남겼습니다(2.7, 2.8, 5.1, 5.5, B7, Q5). (2) `lumen_many`(둘째 구멍 ≥ 가장 큰 구멍의 25 %, [어림], details 에 second_px)(2.7, 2.8, Q22). (3) `lumen_edge`(테두리에 닿은 단면)(2.7, 2.8). 시험(7.2). |
| C-11 | 받아들임 | 읽기 전용 폴더 대신 (가) regions_dir 자리에 같은 이름의 파일, (나) `write_regions` monkeypatch 로 OSError. failed·메모리에 남음·판 번호·결과 폴더에 써짐을 확인(7.4). |
| C-12 | 받아들임(측정 포함) | 돌려 봄: 낟알 900개 배 윤곽 꼭짓점 118,800개, JSON 1.45 MB(부록 A-7). `outline_polygons` 는 이미 방향이 바뀌는 곳에만 꼭짓점을 두므로 한 직선 위의 꼭짓점 지우기는 따로 할 일이 없습니다. 서버 상한 300000 과 `outlines_cut`·`part_outlines_cut` 알림, viewer 상한을 같게 하여 말없이 버리지 않음, 직접 그린 영역이 상한을 넘으면 화면 알림, 영역 요청 답에서는 outlines 를 빼 매번 보내지 않음(2.9, 4.2, 4.5, 6.4). 2진 경로는 「엔진」의 9900×14000 측정이 5 MB 를 넘을 때의 다음 안으로 적었습니다(4.5, 8장). |
| C-13 | 받아들임 | region_serial = 읽은 id 의 최댓값, 꼴이 틀리거나 겹치면 새로 매김, 2000 개 넘으면 앞 2000개와 loaded_some(글에 수), 첫 덮어쓰기 전 `.bak`(3.12, 4.4). 시험(7.4). |
| C-14 | 받아들임 | `clear_orphans` 동작과 [주인 없는 영역 지우기] 단추(counts.orphans ≥ 1 일 때만), region_orphan 권고 글을 그 단추로 바꿈. 프로그램이 뺀 물체 bbox 위면 `region_on_excluded` 로 따로 알림(2.3, 2.8, 4.1, 4.3, 6.2, 6.3). 시험(7.4). |
| C-15 | 받아들임 | '부분 영역 열 요약 계산' 줄·json `summary_parts`, '열 순서' 끝에 PART_COLUMN_ORDER_NOTE, 줄 자리를 표로 글자 그대로(5.3, 5.5, 5.6). 시험(7.5). |
| C-16 | 받아들임 | '바이트까지 같음'을 '실행·판마다 다른 줄을 뺀 지문이 같음, CSV 는 바이트까지 같음'으로 고쳤습니다(0장, 5.9, Q20). 판은 그대로 올립니다. |
| C-17 | 받아들임 | [약속] s 는 언제나 지금 보관본의 `arch['mm_per_px']`(2.6, 3.5). 시험: 축척 바꿔 stale 뒤 add(7.4). |
| C-18 | 받아들임 | (1) 영역 파일의 settings 사본에서 `image_id` 를 export 와 같은 규칙으로 뺌(4.4, 시험 7.4). (2) 서로 어긋난 문장을 지우고 `source_out_relation` 으로 원본 폴더 안이면 `in_source`(읽지도 쓰지도 않음)(3.12, 4.4, Q25). (3) 기본 자리를 저장소 뿌리로 두는 까닭을 B12 로 적고, BRIEF 글 그대로의 안(results_dir 의 상위)을 Q2 대안으로 남김. |
| C-19 | 받아들임 | 시험 더함: 대각 틈 구멍·대각으로 닿은 두 구멍(2.7, 7.2), outer_px == fill=True 면적 교차 확인(2.7, 7.2), 경계 상자가 겹치는 ㄱ자 낟알(색·그림)(2.4, 7.1, 7.2), 넓이 == measure_labels Area 비트 같음과 식 `float(e) * s * s` 고정(2.6, 7.1), 색으로 e == ratios counts(2.4, 7.2), Enter 의 `!e.isComposing` 정적 확인과 흐름 F(6.3, 6.9, 7.6). |
| C-20 | 받아들임(측정 포함, 문턱은 두지 않음) | 돌려 봄: 번짐 σ 1·잡음 3 에서도 낟알마다 8~10 조각, 밖 비율 0.12~0.19 %(부록 A-8). 분석 조건 '배 길이·폭' 줄과 열 정의에 '넓이는 모든 조각'을 적고(5.1, 5.5), `outside_pct` 를 행·details·경고 글·고른 물체 칸에 넣었습니다(2.6, 2.8, 4.5, 6.5). 알림은 사진에 한 줄. 문턱 없이 두는 것을 결정으로 적고 문턱 안을 Q21 대안으로 남김(B13). 번짐 변형 시험은 값을 출력해 보고(7.2). |
| C-21 | 받아들임 | (1) 경고는 지금 배 재는 법에 맞는 것만, fill_on 이면 lumen_missing 없음(2.8 표의 '보이는 때'). (2) `_part_source` 는 계산만, GET 에서 쓰지 않음(3.3, 시험 7.4). (3) '영역' 폴더를 made_dirs 에(5.7, 시험 7.5). (4) `_export_item` 은 영역 얕은 사본·맞는 캐시만 잡고 다시 세기는 `_export_work` 안에서(3.5, 5.8). |

거절한 지적은 없습니다. 지적의 제안과 다르게 받아들인 것은 C-03(열 끄기를 '배' 두 열로 좁힘, SPEC 고쳐 적기 대신),
C-09(화면이 서버 목록만 따르게 하지 않고 같은 규칙을 함께 셈), C-12(2진 경로는 측정 뒤의 다음 안), C-20(문턱 없음)
입니다. 까닭은 위 표에 있습니다.

---

## 구현 중 바꾼 것(엔진·서버 구현자, 2026-12-20)

다음 구현자(화면)가 읽을 것. [약속] 의 API 는 그대로 두었고, 아래는 더한 인자·설계와 다르게 한 자리·시험에서 알게 된 동작입니다.

### 더한 것(설계 서명은 그대로, 키워드 인자만 더함)

- E1. `parts.measure_embryo_regions(..., object_px=None)`: 물체 넓이(px) {번호: px}. 세션은 보관본 geometry 의
  `area_px` 를 넘겨 분모를 위해 물체 전체를 풀지 않습니다. None 이면 예전처럼 라벨에서 셉니다.
- E2. `parts.measure_embryo_color(..., masks=None)`, `parts.measure_lumen(..., masks=None)`: dict 를 주면 물체별 배 조각·
  강 마스크(bbox 기준)를 담아 돌려줍니다. 세션이 `part_outlines` 에 넘길 마스크를 다시 만들지 않으려고 씁니다.
- E3. `parts.part_warning(code, count=None, details=None, extra_args=())`: 경고 dict 하나를 만드는 함수(세션이 직접 그림
  경고 region_orphan·region_shared 등을 만들 때 씀). `part_warnings` 는 그대로입니다.
- E4. `regions.read_regions(folder, name, sha256, shape=None)`: shape(세로, 가로)를 주면 꼭짓점 검사
  (`polygon_problem`)를 그 크기로 합니다. 세션은 `img.shape` 를 넘깁니다. None 이면 파일의 image.width·height.
- E5. `recipes._check` 의 parts 검사에 `default_source` 가 'color'·'draw' 가 아니면 RecipeError 를 내는 글을 더했습니다.

### 설계와 다르게 한 것

- E6(설계 3.4·1.1). 두 부분 영역 레시피는 `with_color: false` 이지만, 세션은 엔진(`analyze_image`)에 `with_color=True`
  를 넘깁니다(`_engine_samples_of`). 그래야 Phase 5 의 범주 비율(`ratios`)과 범주 지도가 생겨 `/result` 의 색 범주 열
  (`배유_px`·`배유_비율_%`·`배경으로분류_px`)과 '색으로' 배를 잴 수 있습니다. 평균색 여섯 열은 레시피 표지(`with_color`
  거짓)대로 화면·결과표에 내지 않습니다.
- E7(설계 3.5·5.8). 내보내기에서 직접 그림 캐시가 지금 영역과 맞지 않으면(드묾) `_export_parts_entry` 가 잠금 밖에서
  `unpack_labels` 로 라벨 전체를 풀어 다시 셉니다(`unpack_rows` 가 아님). 내보내기는 QA 그림 때문에 어차피 라벨 전체를
  풀므로 메모리 상한이 늘지 않습니다.
- E8(설계 5.4). `export._parts_mode(items)` 는 `{kinds, blank, mixed}` 를 돌려줍니다. `mixed` 는 부분 영역 사진과 아닌
  사진이 섞였는지(사진별 '부분 영역 열 값' 줄과 json `images[].part_output` 을 낼지)입니다.
- E9(설계 5.6). json `column_order` 끝에도 `PART_COLUMN_ORDER_NOTE` 를 붙입니다(시트 3 '열 순서' 줄과 같은 글).
- E10(설계 4.2). 보관본에 parts 가 없는 사진(예: 종자 형태로 분석한 뒤 '배 면적비'로 바꿈)의 `set_source` 답은
  `parts` 가 None 이고 `values` 가 {} 입니다(그릴 값이 없음). 화면은 parts 가 None 이면 표 칸을 바꾸지 않습니다.

### 시험에서 알게 된 동작(화면 흐름을 짤 때 참고)

- E11. 분석한 사진의 레시피를 바꾸면 다시 분석할 수 있는 경우 곧바로 다시 분석합니다(PUT /api/recipe 가 202). 그래서
  '배 면적비로 분석 → 종자 형태로 바꿈' 은 stale 이 아니라 새 분석이 됩니다. `parts_recipe_stale` 은 다시 분석할 수
  없는 레시피(예: 표본이 모자란 종자 색 비율)로 바꿨을 때 나옵니다(`test_app_regions_api.test_어느_레시피를_따르는지`).
- E12. `region_on_excluded` 는 분석 결과 `excluded`(가장자리·작음, bbox 있음)에 든 물체 위에서만 납니다. 최소 면적을
  키워 분리 전 '잡티'로 지워진 조각은 `excluded` 에 없으므로 그 위에 그리면 `region_no_object` 입니다.
- E13(C-17). 분석한 사진에 축척을 바꾸면 세션이 곧바로 다시 분석 작업을 넣고, 그동안 `/regions` 는 409 busy 입니다.
  그래서 7.4 의 '축척 바꿔 stale 뒤 add' 걸음은 API 로 만들 수 없어 시험하지 않았습니다. 넓이는 언제나 보관본의
  `mm_per_px` 로 셉니다(`_drawn`, `_add_region`).
- E14. 9900×14000 합성(물체 1200개)에서 add 한 번 0.444 s, 그 뒤 /result 0.128 s·1,346,181 바이트(이 컨테이너,
  `test_app_regions_api.test_큰_사진에서_add_한_번의_시간` 출력).

## 검증 재수정(2026-12-20)

검증 지적 11건(수치 F1~F5, 화면 UI-P6-01~06)을 하나씩 재현하고, 고치기 전에 실패하는 시험을 먼저 넣은 뒤 고쳤습니다.
고치기 전 원본은 `scratchpad/p6/backup_fix/` 에 있습니다. 새 시험이 원본에서 실패하는 것은 원본 파일을 넣은 사본
(`scratchpad/p6/refix/oldtree/`)에서 돌려 확인했습니다.

### 고친 것

- **F1 구멍 메우기를 켠 줄기 단면의 벽면적.** 메우기를 켜면 강·작은 구멍이 단면에 채워져 벽과 강을 가를 수 없으므로
  `measure_lumen(fill_used=True)` 의 `wall_area`·`other_holes_area` 도 빈칸(None)으로 둡니다(강면적·강면적비·등가벽두께는
  원래 빈칸). 바깥면적은 단면 전체 넓이라 그대로 냅니다. 주의 글 `lumen_fill_on` 을 "…강면적·강면적비·벽면적·등가벽두께·
  그밖구멍이 모두 빈칸입니다. 바깥면적은 강까지 든 단면 전체 넓이입니다." 로, 열 정의 글(벽면적·그밖구멍)과 '강의 정의'
  줄에 메우기를 켠 사진은 빈칸이라고 더했습니다. 재현: check6 의 S1 `(None, 56.30…, 56.30…)` → 고친 뒤 `(None, 56.30…, None)`.
  시험 `test_parts_lumen.test_fill_on_wall_blank`.
- **F2 QA 그림의 부분 영역.** 5.10 은 이번에 그리지 않기로 했으나 SPEC 11장 표('…부분 영역을 그린 그림')와 어긋났습니다.
  DESIGN 2.4 의 화면 표시(틸블루 35 % 채움)는 qa.py 의 '틸블루는 화면 전용' 규칙과 부딪치므로, 새 색 없이 이미 있는
  어휘인 계측 선(흰 선 + 양쪽 검은 선, 굵기 `_measure_line_widths`)으로 조각의 경계만 그립니다. `draw_qa(part_masks=…)`
  (기본 None 이면 그림이 예전과 픽셀까지 같음), `export._part_qa_masks`: 색으로 배 = 물체 ∩ 다시 센 범주 지도의 배,
  직접 그림 = 다각형(픽셀 중심) ∩ 주인 물체(같은 물체의 영역은 합침), 강 = `measure_lumen` 의 강. 사용자가 뺀 물체는
  넣지 않습니다. 순서는 계측 선 다음·물체 윤곽 앞입니다. docs/SPEC.md 11장 표와 docs/DESIGN.md 2.4 에 한 줄씩
  더했습니다. 시험 `test_export_parts.test_QA_그림에_부분_영역_경계를_그린다`, `test_draw_qa_part_masks_흰_검만_칠하고_없으면_같다`.
- **F3 낟알 전체가 배인 낟알.** 새 경고 `embryo_whole`(warning): "낟알 전체가 배로 잡힌 낟알이 %d개 있습니다. 배유가 없어
  이 낟알의 배_배유_면적비는 빈칸입니다." / "사진에서 배가 낟알 전체로 잡혔는지 확인하고, '배유' 범주 표본을 더 찍거나
  영역을 다시 그려 주십시오." QA 줄 "낟알 전체가 배인 낟알 %d개(배_배유 면적비 빈칸)". 색으로·직접 그리기 모두
  (`part_px == object_px > 0`). `PART_SUMMARY_NOTE` 의 빈칸 까닭에 '배유가 없는 낟알'과 '구멍 메우기를 켜서 강을 잴 수
  없는 단면'을 더했습니다. 시험 `test_parts_embryo.test_whole_grain_embryo_warns`, `test_summary_note_names_whole_grain`.
- **F4 넓이가 0 인 다각형.** 검사 차례에 `flat`(꼭짓점이 모두 한 직선 위, 정확한 외적 0)을 `self_cross` 앞에 두고, 서버
  오류 `region_flat`(400): "꼭짓점이 모두 한 직선 위에 있어 다각형에 넓이가 없습니다." / "배 둘레를 따라 꼭짓점을 찍어
  주십시오." 넓이 합이 0 인 나비꼴은 그대로 `self_cross` 입니다. Phase 6 시험 `test_parts_polygon` 의 '넓이 0' 기대를
  `flat` 으로 바꿨습니다(main 23108ed 에 없던 시험).
- **F5 영역 더하기 시간.** 원인 둘: (가) 영역을 더할 때마다 그 물체의 모든 다각형을 다시 채움, (나) 한 번 더하기에 라벨
  압축본을 세 번 풂(주인 정하기·잘림 세기·값). 고침: 직접 그림 캐시에 물체마다 배 마스크(`emb`, 배 픽셀에 딱 맞게 자름)를
  두고, 영역을 더하면 `engine.embryo_add_polygon` 이 (앞 마스크) ∪ (새 다각형 ∩ 물체) 로 새 값을 셉니다(합의 성질상
  처음부터 잰 값과 같음, 시험으로 `==` 확인). 지우기·되돌리기·주인을 새로 정한 물체는 예전처럼 처음부터 셉니다.
  `_add_region` 은 `_RowsMemo` 로 새 다각형의 줄을 한 번만 풀어 셋이 나눠 씁니다. 잰 시간(이 컨테이너):
  addtime(한 낟알에 2000개) 처음 10개 평균 0.0042 s, 마지막 10개 0.0749 s(전 0.312), 최대 0.157 s(전 0.596), 합 85 s(전 378);
  big draw(9900×14000) 첫 0.034 s(전 0.051), 평균 0.088 s(전 0.249), 최대 0.147 s(전 0.462). 남은 영역 수 비례분은 답에
  영역 목록 전체를 싣는 것(4.2 약속)과 영역 파일 쓰기입니다. 시험 `test_parts_polygon.test_add_polygon_matches_full`,
  `test_app_regions_api.test_영역_더하기는_그_물체의_다른_다각형을_다시_채우지_않음`(다각형 채우기 4번 이하·풀기 1번, 원본은 34번·3번).
- **UI-P6-01.** `renderParts` 에서 '그리기를 켤 수 없으면 끔' 검사를 칸을 숨기는 `return` 앞으로 옮겼습니다. 숨은 칸의
  [영역 그리기] 눌림 표시도 지웁니다.
- **UI-P6-02.** [되돌리기] 단추를 `undoButton` 에 이었습니다: 그리던 꼭짓점이 있으면 Ctrl+Z 처럼 마지막 꼭짓점을 지우고,
  없으면 예전 `undo`.
- **UI-P6-03.** 영역 더하기 답의 `region_clip` 에 `others_px`(그린 영역 가운데 다른 물체 픽셀 수)를 더하고, 화면은
  `others_px > 0` 이면 "그린 영역이 다른 낟알에도 걸쳐 N %만 이 낟알에 넣었습니다. 다른 낟알에 든 부분은 넣지
  않았습니다. 낟알 하나 안에만 그려 주십시오." 를, 아니면 예전 글('배' 범주 표본 안내)을 냅니다.
- **UI-P6-04.** 새 단추를 두지 않고 [윤곽]을 끄면 부분 영역도 함께 끕니다(DESIGN 2.4 의 '윤곽 표시를 끄면 계측 선도 함께
  끈다'와 같은 규칙). 도구 줄에 단추를 더하면 좁은 창 규칙(Phase 8)과 부딪칠 수 있어 이 길을 골랐습니다.
- **UI-P6-05.** 서버가 영역을 읽어 배 재는 법을 직접 그리기로 두면 영역 파일 글 끝에 "배 재는 법을 '직접 그리기'로
  두었습니다." 를 붙이고(`regions.REGION_LOADED_SOURCE_TEXT`), 화면은 'loaded' 도 부분 영역 칸에 보입니다. 처음 저장하면
  상태가 'saved' 가 되어 글이 사라집니다.
- **UI-P6-06.** 열 순서 글을 실제로 둔 색 열만 말하게 했습니다(`export._color_order_note`): 범주 열과 평균색 열이 모두
  있으면 Phase 5 의 글 그대로(지문 시험 통과), 범주 열만이면 `CATEGORY_ONLY_ORDER_NOTE`, 평균색만이면
  `COLOR_ONLY_ORDER_NOTE`. 시트 3 '열 순서' 줄과 json `column_order` 둘 다. 시험 `test_export_parts.test_열_순서_글은_실제로_둔_색_열만_말한다`.
- 화면 흐름 시험 `tests/integration/test_app_parts_refix_e2e.py`(+ `tools/phase6_refix_e2e.js`, 서버를 두 번 띄워 같은
  `--regions` 를 다시 읽음): UI-P6-01·02·03·04·05. 원본 app.js·session.py 에서는 R2(되돌리기 단추가 저장한 영역을
  지움) 때문에 흐름이 멈춰 실패합니다.

### 바꾼 Phase 6 시험 기대값(main 23108ed 에 없던 시험)

- `test_parts_polygon`: `[[0,0],[5,0],[10,0]]` → `flat`(전 `self_cross`).
- `test_app_regions_api`: 오류 글 표에 `region_flat`, `region_clip` 에 `others_px: 0`, 읽은 영역 글 끝의 '배 재는 법…'.

### 전체 시험(재수정 뒤)

`PLANTIMG_REQUIRE_BROWSER=1 python -m pytest -q -p no:cacheprovider -rs` 마지막 줄: `3554 passed, 3 xfailed in 654.04s (0:10:54)`, 종료 코드 0, skipped 0.

## 재확인 뒤 주 작업자 고침(2026-12-20) — 재확인 N1, 캡처 R1, 완료 기준 대조

'검증 재수정'을 고친 쪽과 다른 작업자가 독립으로 다시 확인했습니다(재확인). 지적 11건 가운데 9건은 '고쳐짐', F4·F5 는 '일부'였습니다.
F5(영역 수에 비례해 늘어나는 더하기 시간, 2000개에서 0.157 s)는 답에 영역 목록 전체를 싣는 4.2 약속 때문이라 그대로 둡니다.
재확인은 새 지적 하나(N1)를 냈습니다. 주 작업자가 N1 을 고치고, 캡처를 보다 찾은 것(R1)을 하나 더 고쳤습니다.
원본(고치기 전)은 작업 폴더 `p6/n1fix/`·`p6/r1fix/backup/` 에 있습니다.

| id | 지적 | 고친 것 |
|---|---|---|
| N1 (하) | F4 의 한 직선 검사(`parts._collinear`)가 실수 외적을 0 과 바로 견주었습니다. 그래서 화면이 보내는 소수 둘째 자리 좌표가 십진으로 정확히 한 직선 위여도 '변이 서로 엇갈렸습니다'로 잘못 안내했습니다. 예: `[[200.7,182.55],[201.61,184.28],[202.52,186.01]]`. 무작위 493개 가운데 372개가 그랬습니다. | `_segments_cross`·`_shoelace2` 처럼 좌표를 100 배 한 정수로 외적을 셉니다. 시험 `test_parts_polygon.test_flat_decimal_points_are_flat_not_self_cross`: 보고된 점 하나와 정수로 만든 한 직선 위 점 300 묶음 넘게가 모두 `flat` 이어야 합니다. 고치기 전 parts.py 에서는 1 failed, 39 passed, 고친 뒤에는 40 passed 입니다. |
| R1 (중) | 캡처 `p6_embryo_drawn` 의 표에 '배유 비율 100.00 %'가 '배면적비 3.74 %' 옆에 나왔습니다. 배 표본 없이 분석하면 색 분류가 낟알 전체를 배유로 세기 때문입니다. '색으로' 에서도 배유 비율 = 100 − 배면적비라 같은 정보가 두 번 나왔습니다. 설계 C-03 은 '배' 열만 숨겼습니다. | 레시피 `parts` 에 `rest_category: "배유"` 를 더했습니다. 세션의 `_fixed_part_categories` 하나가 화면 열(`_arch_columns`), 내보내기(`category_hidden`), 범주 이름 바꾸기·지우기 막기(`_check_part_category`)에 같은 이름 목록을 줍니다. 사용자가 더한 범주의 열은 그대로 냅니다. 남는 범주 열이 없으면 `배경으로분류_px` 도 나오지 않습니다(Phase 5 규칙 그대로). 시험 `test_app_regions_api.py` 의 `test_R1_*` 넷은 고치기 전 4개 모두 실패했습니다. 이 결정에 맞춰 Phase 6 시험 기대값 넷을 고쳤습니다(DECISIONS 2026-12-20 Phase 6 '바뀐 시험 기대값'). |

R1 뒤 화면 흐름 시험 `test_app_parts_e2e.py`·`test_app_parts_refix_e2e.py` 는 23 passed 입니다. 새 캡처에서 표의 부분 영역 열은 배면적비와 배/배유 면적비만 남았고, 값은 고치기 전과 같습니다(색으로 15.86 / 14.72 / 13.89 %, 직접 그리기 3.32 / 3.74 / 4.12 %).

**PROMPTS.md Phase 6 완료 기준과의 대조.**
- '넓이를 아는 다각형으로 면적비를 검증하는 테스트(tests/unit/)': 됐습니다. `test_parts_polygon.py` 가 직사각형·직교 다각형의 픽셀 수 = 신발끈 넓이, 무작위 다각형 = 무차별 래스터, 알려진 직사각형의 면적비를 확인합니다. 예: 40×30 = 1200 px.
- 'python -m pytest -q 전체 통과': 세 파이썬 결과는 `00_README_작업요약.md` 2026-12-20 Phase 6 항목에 적습니다.
- 'C01 에서 색 방식으로 배면적비 7.48 % 가 나오는 캡처', 'C03 에서 강면적비 38.71 % 가 나오는 캡처': 사진이 저장소에 없어 하지 못했습니다(`tests/fixtures` 편집 차단). 대신 합성 장면의 캡처가 있습니다. 색 방식 배면적비 15.86 / 14.72 / 13.89 % 는 정답 15.8628 / 14.7154 / 13.8912 % 와 같습니다. 줄기 강면적비 38.70 % 는 정답 38.700436 % 와 같습니다.
- '사람이 볼 것: 실제 현미 사진에서 배를 그리는 데 한 알당 몇 초': 사람이 그려 봐야 해서 하지 못했습니다.

**전체 시험에서 나온 시험 도구 문제(T1).** 위 고침 뒤 세 파이썬 전체 시험에서 3.13·3.12 는 모두 통과했고, 3.11 한 판에서만
Phase 4 흐름(`tests/integration/test_app_e2e.py`)의 새로 고침 직후 단계가 '답을 기다리는 요청 1개'로 30 초 동안 멈춰 시험 10개가
실패했습니다. 같은 파일을 3.11 로 다시 세 번 돌리면 모두 통과했습니다. 까닭은 Phase 6 코드가 아니라 Phase 4 부터 있던 시험 도구
`tools/phase4_lib.js` 의 요청 셈이었습니다: 이 컨테이너의 Playwright 1.63 에서는 새로 고침에 끊긴 요청에 끝·실패 사건이 오지 않아,
5 초마다 나가는 `/api/ping` 이 새로 고침과 겹치면 셈이 1 로 남습니다. 새 문서가 뜨면 옛 문서의 GET·HEAD 를 셈에서 빼도록
고쳤습니다(POST 등은 그대로 세고 멈추면 주소를 알림). 첫 고침은 새 셈의 이름이 기존 함수 `pending()` 을 덮어 다음 전체 시험이
세 파이썬 모두 92 failed, 6 errors 였습니다. 이름을 바꿔 다시 고쳤습니다. 시험 `tests/integration/test_watch_reload.py`(도구
`tools/watch_reload_check.js`, 경우 다섯)는 고치기 전 판 3 failed·2 passed, 이름이 겹친 판 5 errors, 고친 판 5 passed 입니다. 자세한 것은 `tests/integration/README.md` 의 '시험 도구의 요청 셈 확인' 절입니다.
