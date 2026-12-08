export const meta = {
  name: 'plantimg-user-decisions-1208',
  description: 'plantimg 사용자 결정 5건 반영: 최소 면적 mm² 기본값, 분리 의심 표시, 흐린 테두리 중간색 경고, analyze_image 공개, QA 그림 표시 — 구현, 독립 검증, 재수정, 3.11·3.13 확인',
  whenToUse: '사용자가 결정 항목(S-01, V3-04, S-04/S-05, SG-01, A-01)을 추천안대로 정한 뒤 코드에 반영할 때',
  phases: [
    { title: 'Implement', detail: '코어(pipeline·api) / QA 그림(qa·phase3_qa) — 파일 소유를 나눠 동시에' },
    { title: 'Verify', detail: '코어 값 불변·탐지기 공격 / QA·통합 공격' },
    { title: 'Refix', detail: '재현된 문제만 모듈별로' },
    { title: 'Confirm', detail: 'Python 3.13·3.11 전체 시험, 값 불변, 속도' },
  ],
}

const A = args || {}
const ROOT = A.root || '/home/user'
const PY = `${ROOT}/.venv/bin/python`
const S = A.scratch || '/tmp/claude-0/s/803465501770/scratchpad'
const PY311 = `${S}/venv311/bin/python`
const HEAD = A.head || 'bd4d3b5'

const BASE = `
[공통 조건]
- 프로젝트 루트는 ${ROOT}(git 저장소, 작업 시작 커밋 ${HEAD})입니다. ${ROOT}/CLAUDE.md 를 지키고 ${ROOT}/docs/SPEC.md 의 지정된 장을 먼저 읽으세요.
- 파이썬: ${PY}(3.13) 이 기본, 같은 고정 판의 Python 3.11 환경: ${PY311}. 패키지를 설치하지 마세요. 코드는 3.11 문법까지만.
- 현재 상태: 두 환경 모두 python -m pytest -q → 1096 passed, 3 xfailed(xfail 셋은 tests/acceptance/test_a05_color_known_limits.py 의 알려진 한계).
- 묶음에서 빠진 것: tests/golden, tests/fixtures, tools/reference, samples, docs/DESIGN.md, docs/REFERENCES.md. 이 이름의 폴더·파일을 만들지 마세요. ImageJ(java)는 실행할 수 없습니다. 시도하지 마세요.
- 같은 작업 폴더에서 다른 에이전트가 동시에 일합니다. [내 파일] 밖은 만들지도 고치지도 마세요(읽기는 됩니다). 남의 파일이 고쳐지는 중이라 잠깐 시험이 실패하면 조금 뒤 다시 돌리세요. git add / git commit / git stash / git checkout 금지(통합자가 합니다). 수정 전 판과 비교할 때는 git show ${HEAD}:경로 > ${S}/<내 폴더>/... 로 꺼내 쓰세요.
- 기존 기능을 지우지 마세요. 공개 함수의 서명과 반환 형식(키)은 그대로 두고, 선택 인자는 뒤에만, 반환 dict 에는 새 키만 더합니다.
- 결과 수치(라벨, 계측 rows, 범주 비율, 평균 색)를 보정·평활·추정으로 바꾸지 않습니다. 이번 결정 가운데 값(어떤 물체가 남는지)을 바꾸는 것은 D4(최소 면적 기본값) 하나뿐이고, 그것도 600 dpi 축척과 축척 없음에서는 예전과 같아야 합니다.
- 주의·경고는 화면과 QA 그림용입니다. 결과표(rows)에 넣지 마세요(CLAUDE.md).
- 시험 기대값은 구현 출력에서 베끼지 말고 정의·합성 영상의 정답·손계산·독립 계산에서 가져옵니다. 새 시험은 고치기 전 코드(${HEAD})에서 실패하는 것을 확인하세요(판별력).
- 수치는 실행해서 확인하고, 확인하지 못한 것은 not_verified 에. 임시 파일은 ${S}/ 아래 내 이름의 하위 폴더에.
- 주석·독스트링·예외·화면 문구는 한국어 존댓말. QA 그림 안 글자만 ASCII(한글 글꼴 파일이 아직 없음). 단위 시험은 빠르게(내 시험 합계 15초 이내).

[사용자 결정(2026-12-08, 사용자가 '모두 추천안대로'라고 답함)]
- D1(S-01 흐린 테두리 중간색): 값을 보정하지 않는다. 표본색 분류에서 배경과 범주 A 사이의 중간색이 제삼의 범주 B 로 가는 경우(예: 검정 배경-배유 중간색이 '배'로 감 → 배 면적비 +4.2 %p @600 dpi)를 화면·QA 그림에 경고하고, 배·배유 어느 쪽과도 색이 겹치지 않는 배경(예: 파랑)으로 찍기를 권한다(SPEC 14장).
- D2(V3-04 세 알·네 알 덩어리의 가운데 쐐기 조각): ImageJ 와 같이 따로 한 물체로 둔다(값 변경 없음). 화면·QA 그림에 '분리 의심' 표시를 단다. 둘레 낟알에 나눠 붙이는 것은 추정이라 하지 않는다.
- D3(S-04/S-05 분리 규칙): 지금 방식(ImageJ 규칙 + 끊는 선 확인, 상수 그대로) 유지. split.py 는 고치지 않는다.
- D4(SG-01 최소 면적): 기본값을 mm² 기준으로 한다. 축척이 없을 때만 px 기본값(50 px)을 쓴다. mm² 기본값은 '600 dpi 에서 지금의 50 px 와 같은 값' = 50 × (25.4/600)² mm²(약 0.0896 mm²). 이 값은 사용자 확인 대기이므로 상수 하나로 두고 독스트링에 그렇게 적는다. 레시피 세 개(종자·잎·줄기 단면) 모두 같은 기본값.
- D5(A-01 공개 API): plantimg/api.py 에 analyze_image 를 여섯 번째 공개 함수로 더한다(SPEC 8장의 다섯 함수는 그대로).

[두 담당 사이의 약속(이 모양을 바꾸지 마세요)]
- separate_objects 와 analyze_image 의 'objects'[i]:
  - 'flags' 에 'split_suspect' 가 들어갈 수 있습니다('split' 이 있는 물체에만).
  - 새 키 'outer_boundary_share': 분리로 생긴 물체는 0~1 의 float, 아니면 None. 뜻은 코어 담당이 독스트링에 적습니다.
- analyze_image 의 반환 dict 에 새 키 'warnings': 경고 dict 의 목록(없으면 빈 목록). 원소 하나는
  {'code': str, 'level': 'warning' 또는 'info', 'message': 한국어 한두 문장, 'advice': 한국어 권고 또는 '',
   'banner': QA 그림 왼쪽 위에 쓸 ASCII 한 줄(60자 이하, 줄바꿈 없음), 'details': JSON 으로 쓸 수 있는 dict}.
  code 는 최소한 'edge_midtone_category'(D1), 'split_suspect'(D2, 의심 물체가 하나라도 있을 때 하나), 'no_scale'(축척이 없을 때. banner 는 정확히 'NO SCALE - values in px', tools/phase3_qa.py 의 NO_SCALE_BANNER 와 같은 글자).
  analyze_image 의 'conditions' 에도 'warnings': [{'code', 'message'}] 를 복사해 남깁니다(분석조건.json 용).
- separate_objects 의 반환에도 'warnings' 키(목록)를 더합니다. 여기에는 'split_suspect' 만 들어갈 수 있습니다(색·축척은 이 함수가 모름).
- QA 그림(plantimg/qa.draw_qa)은 flags 의 'split_suspect' 를 눈에 띄게 그립니다. tools/phase3_qa.py 는 res['warnings'] 의 banner 를 draw_qa(banner=...) 로 넘기고(같은 글자는 한 번만), 경고가 없으면 banner=None 을 넘깁니다.
`

const FIX_SCHEMA = {
  type: 'object',
  properties: {
    module: { type: 'string' },
    handled: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          status: { type: 'string', enum: ['done', 'fixed', 'test_added', 'rejected_not_reproducible', 'rejected_not_a_bug', 'needs_user_decision', 'deferred'] },
          what_changed: { type: 'string' },
          evidence: { type: 'string', description: '고치기 전과 뒤에 실행한 명령의 실제 출력' },
        },
        required: ['id', 'status', 'evidence'],
      },
    },
    files_changed: { type: 'array', items: { type: 'string' } },
    public_api: { type: 'string' },
    decisions: { type: 'array', items: { type: 'string' }, description: '명세·결정에 없어 스스로 정한 것과 근거(문턱값 포함)' },
    test_command: { type: 'string' },
    test_output_tail: { type: 'string' },
    not_verified: { type: 'array', items: { type: 'string' } },
  },
  required: ['module', 'handled', 'files_changed', 'decisions', 'test_command', 'test_output_tail', 'not_verified'],
}

const VERIFY_SCHEMA = {
  type: 'object',
  properties: {
    reviewer: { type: 'string' },
    checks_run: { type: 'array', items: { type: 'string' }, description: '돌린 명령과 실제 출력 요지' },
    regressions_vs_before: { type: 'string', description: `${HEAD} 판과 지금의 비교 표(마크다운)` },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          module: { type: 'string', enum: ['core', 'qa', 'other'] },
          severity: { type: 'string', enum: ['bug', 'regression', 'missing_test', 'decision_for_user', 'note'] },
          title: { type: 'string' },
          repro: { type: 'string', description: '그대로 돌릴 수 있는 명령(스크립트 경로 포함)' },
          observed: { type: 'string' },
          expected: { type: 'string' },
          suggested_fix: { type: 'string' },
        },
        required: ['id', 'module', 'severity', 'title', 'repro', 'observed', 'expected'],
      },
    },
    not_verified: { type: 'array', items: { type: 'string' } },
  },
  required: ['reviewer', 'checks_run', 'regressions_vs_before', 'findings', 'not_verified'],
}

const CONFIRM_SCHEMA = {
  type: 'object',
  properties: {
    pytest_313: { type: 'string' },
    pytest_311: { type: 'string' },
    per_finding: {
      type: 'array',
      items: {
        type: 'object',
        properties: { id: { type: 'string' }, status: { type: 'string', enum: ['fixed_confirmed', 'test_added_confirmed', 'still_reproduces', 'not_handled', 'not_applicable'] }, evidence: { type: 'string' } },
        required: ['id', 'status', 'evidence'],
      },
    },
    invariance: { type: 'string', description: `${HEAD} 판과 값(labels, rows, ratios, colors)이 같은지: 600 dpi·축척 없음은 같아야 하고, 다른 해상도는 최소 면적 문턱 사이의 물체만 달라야 함` },
    benches: { type: 'string' },
    features_kept: { type: 'string', description: `git diff ${HEAD} 에서 지워진 공개 함수·키·인자가 없는지` },
    residual_risks: { type: 'array', items: { type: 'string' } },
  },
  required: ['pytest_313', 'pytest_311', 'per_finding', 'invariance', 'benches', 'features_kept', 'residual_risks'],
}

const CORE = `
당신은 코어 담당입니다: 결정 D1, D2, D4, D5 를 plantimg/pipeline.py 와 plantimg/api.py 에 반영합니다.
읽을 것: docs/SPEC.md 3, 5, 6, 8, 10, 11, 14장. plantimg/pipeline.py 전체, plantimg/segment.py(classify_by_samples, mask_from_labels), plantimg/color.py, plantimg/ratio.py, plantimg/split.py 의 split_touching_info 독스트링, tests/unit/test_pipeline_*.py, tests/integration/test_core_pipeline.py, tests/acceptance/test_a05_color_known_limits.py 와 tests/acceptance/synth.py(scene_grains_black_bg, scene_c03_degraded).
${BASE}
[내 파일] plantimg/pipeline.py, plantimg/api.py, tests/unit/test_pipeline_*.py(새 파일 포함), tests/unit/test_api*.py(새 파일 가능), tests/integration/test_core_pipeline.py, tests/integration/README.md
(plantimg/split.py, segment.py, qa.py, tools/, tests/acceptance 는 고치지 마세요.)

[D4 최소 면적]
- 상수(예: DEFAULT_MIN_AREA_MM2 = 50 * (25.4 / 600) ** 2)를 두고, 설정 해석 규칙을 이렇게 합니다:
  사용자가 settings 에 min_area_px 를 주면 px, min_area_mm2 를 주면 mm²(둘 다 주면 지금처럼 ValueError, mm² 인데 축척이 없으면 지금처럼 ValueError).
  아무것도 주지 않으면 축척이 있을 때 DEFAULT_MIN_AREA_MM2(mm²), 축척이 없을 때 50 px.
  기존 키 min_area_px / min_area_mm2 의 뜻과 오류 규칙은 그대로 둡니다. RECIPE_DEFAULTS 의 모양이 바뀌면 독스트링과 시험을 함께 고치고, 바뀐 단언마다 까닭을 decisions 에 적으세요.
- 경계값 함정: 600 dpi(mm_per_px = 25.4/600)에서 넓이가 정확히 50 px 인 물체는 예전처럼 남아야 합니다. (50*s)*s 와 50*(s*s) 처럼 부동소수 계산 순서가 달라 마지막 자리에서 어긋날 수 있으니, mm² 문턱을 px 문턱으로 바꿀 때 상대 오차 1e-9 안의 값은 같은 것으로 보는 식으로 막고 시험하세요(600 dpi 의 49/50/51 px, scale.read_dpi 가 PNG 600 dpi 를 599.9988 로 읽는 경우의 축척 포함).
- 분석 조건(conditions['objects'])에 실제로 쓴 최소 면적을 남깁니다: 새 키 'min_area_used' = {'value': 수, 'unit': 'mm2' 또는 'px', 'px_equivalent': 이 영상에서의 px 문턱(축척이 있을 때), 'source': '기본값(mm²)' / '기본값(px, 축척 없음)' / '사용자 설정'}. 기존 키 min_area_px / min_area_mm2 도 남깁니다.
- 값 불변 확인: 축척 없음, 축척 25.4/600 에서 ${HEAD} 판의 separate_objects·analyze_image 와 labels·rows·excluded 가 같아야 합니다(무작위·합성 장면 수백 개). 300·1200 dpi 에서는 넓이가 두 문턱 사이인 물체만 달라야 합니다. 표로 보고하세요.

[D2 분리 의심 표시]
- 분리로 생긴 물체마다 'outer_boundary_share' 를 셉니다. 권하는 정의(더 나은 정의를 찾으면 근거와 함께 바꿔도 됩니다): 분리 직후의 라벨 영상(구멍 처리·제외·번호 바꾸기 전)에서 그 물체의 픽셀과 4-이웃으로 맞닿은 '그 물체가 아닌' 픽셀 쌍 가운데, 덩어리 바깥 배경(덩어리를 구멍까지 채운 모양의 바깥, 영상 밖 포함)에 닿은 쌍의 비율. 분리선 픽셀·다른 조각·덩어리 안의 구멍에 닿은 쌍은 바깥이 아닙니다. 최종 물체(구멍을 채운 뒤)에 붙여 objects 에 넣습니다.
- 이 비율이 문턱보다 작으면 flags 에 'split_suspect' 를 더합니다. 문턱은 자료로 정하세요:
  반드시 의심으로 잡을 것: 세 원·네 원 덩어리의 가운데 조각(${S}/verifier/three_probe2.py, three_probe.py 의 배치들, tests/unit/test_split_cut_check.py 의 세 원·네 원 시험 배치; 겹침 1~18 px, 메움/안 메움, 반지름 여러 개).
  잡으면 안 되는 것: 맞닿은 쌍(옆과옆·끝과끝·비스듬히, 겹침 1~12 px, 600·300 dpi 크기, 물결 잡음 쌍 포함), 일렬 세 알, T 자 세 알, tools/phase3_qa.py 의 합성 현미 영상의 세 알 묶음(6·7·13번), 크기가 다른 쌍, 테두리에 잘린 쌍.
  두 무리의 값 분포(최소·최대)와 문턱의 여유를 표로 decisions 에 적고, 7알 육각 밀집처럼 가운데 낟알이 둘레에 갇힌 경우는 어떻게 나오는지도 적으세요(의심으로 잡혀도 됩니다. '의심' 표시일 뿐 값은 그대로이므로).
- 의심 물체가 있으면 separate_objects·analyze_image 의 warnings 에 code 'split_suspect' 하나(details 에 번호 목록과 문턱), banner 예: 'CHECK: N split piece(s) may not be grains (?)'.
- 값(labels, rows)은 바뀌면 안 됩니다. 의심 계산이 무거우면 덩어리 경계 상자 안에서만 하세요. 9900×14000 합성(${S}/verifier/big_make.py 로 만들 수 있음)에서 separate_objects 시간이 늘어난 양을 재 보고하세요.

[D1 흐린 테두리 중간색 경고]
- analyze_image 에서 samples 가 있을 때만 합니다(자동 임계값에는 범주가 없음). 값은 바꾸지 않습니다.
- (가) 표본색만으로 하는 판정: 배경 범주의 표본색 Bg(배경 범주가 여럿이거나 표본이 여럿이면 모두)와 배경이 아닌 범주 A 의 표본색마다, 섞은 색 c(t) = (1−t)·Bg + t·A (t = 0~1, 1001 단계, uint8 로 반올림)를 두 모형으로 만듭니다: (i) 저장된 sRGB 값을 그대로 섞음, (ii) 선형광으로 바꿔 섞고 다시 sRGB 로. 그 색들을 classify_by_samples 와 똑같은 규칙으로 분류해(작은 영상으로 classify_by_samples 를 직접 불러 같은 결과를 보장) Bg 범주도 A 도 아닌 다른 비배경 범주 B 로 가는 t 의 범위를 구합니다. 하나라도 있으면 경고입니다.
  tests/acceptance/test_a05_color_known_limits.py 의 mixed_colors_going_to 는 (i) 과 같은 계산이므로 그 장면에서 같은 범위(검정 배경-배유 → 배 0.390~0.797 등)가 나와야 합니다(독립 대조).
- (나) 영상에서 센 근거(보정 아님, 크기를 알리는 것): 최종 물체 안의 B 픽셀 가운데 물체 바깥 경계(바깥 배경과 맞닿은 테두리)에서 2 px 안(정의를 적으세요)에 있는 픽셀 수와 그것이 물체 안 B 전체에서 차지하는 비율.
- 경고 dict: code 'edge_midtone_category', level 'warning', message 예: "배경('배경')과 '배유' 사이의 중간색(섞는 비 0.39~0.80)이 '배'로 분류됩니다. 물체 테두리가 흐리면 '배' 면적이 실제보다 커질 수 있습니다. 이 사진에서 물체 안 '배' 픽셀의 34.2 %가 테두리 2 px 안에 있습니다." advice: "배경을 배·배유 어느 쪽과도 색이 겹치지 않는 색(예: 파랑)으로 바꿔 찍으십시오(SPEC 14장). 값은 보정하지 않았습니다." 문구 다듬기는 자유. (Bg, A, B) 조합마다 하나 또는 B 마다 하나 — 정해서 적으세요. banner 는 ASCII 60자 이하(범주 이름이 한글이라 넣지 말고 'WARN: blurred edges may inflate a colour category' 같은 고정 문구 + 필요하면 범주 순번).
- 검정 배경 현미(scene_grains_black_bg)와 C03 번짐 판(scene_c03_degraded)에서는 경고가 나와야 하고, 같은 낟알을 파란 배경으로 바꾼 장면(직접 만드세요: 배경 표본을 파랑으로)에서는 'edge_midtone_category' 가 나오지 않아야 합니다(나온다면 그 까닭을 보고). 표본이 한 범주뿐이거나 배경만 있는 경우, 범주 이름이 배경 여럿인 경우도 시험하세요.
- 계산은 표본 조합 수 × 1001 색 × 2 모형이라 가볍게 유지하세요(9900×14000 에서 늘어난 시간 보고).

[no_scale 경고] 축척이 없으면 warnings 에 code 'no_scale', level 'info', banner 정확히 'NO SCALE - values in px'.

[D5] plantimg/api.py 에 from .pipeline import analyze_image 를 더하고 __all__ 에 넣습니다. 모듈 독스트링에 '여섯 번째(사용자 결정 2026-12-08, SPEC 8장의 다섯 함수에 더함)'라고 적으세요. 기존 다섯 함수는 그대로. 시험: from plantimg.api import analyze_image 가 pipeline.analyze_image 와 같은 객체.

[보고] handled 의 id 는 'D1', 'D2', 'D4', 'D5', 'no_scale'. 각 evidence 에 실제 명령과 출력. 전체 시험(${PY} -m pytest -q) 결과를 test_output_tail 에.
`

const QA = `
당신은 QA 그림 담당입니다: 결정 D1, D2 를 그림과 도구에 반영합니다.
읽을 것: docs/SPEC.md 11장(QA 그림, 주의 표시), plantimg/qa.py 전체, tools/phase3_qa.py 전체, tests/unit/test_qa_*.py, plantimg/pipeline.py 의 analyze_image 반환 설명(코어 담당이 동시에 고치는 중입니다. 약속된 모양만 믿고, 실제 반영을 기다리지 말고 합성 dict 로 시험하세요).
${BASE}
[내 파일] plantimg/qa.py, tools/phase3_qa.py, tests/unit/test_qa_*.py(새 파일 포함)
(plantimg/pipeline.py, api.py 는 고치지 마세요.)

[할 일]
1) draw_qa: flags 에 'split_suspect' 가 있는 물체를 눈에 띄게 그립니다. 권하는 모양: 번호 뒤에 '?' 를 붙이고 번호 글자를 BANNER_COLOR(노랑)로 씁니다. 윤곽 색의 기존 뜻(하늘색 보통, 자홍 분리, 주황 테두리, 빨강 둘 다)은 바꾸지 않습니다. numbers=False 일 때도 의심 물체가 보이게 하는 방법(예: 작은 '?' 만)을 정하세요. 색은 파일 맨 위 상수로(새 상수 SUSPECT_COLOR 를 두어도 됨). 9900×14000 축소본(1500 px)에서도 '?' 표시가 구별되는지 보세요.
2) banner 줄이 여러 개이고 길 때: 영상 너비를 넘는 줄은 잘리지 않게 글자 크기를 줄이거나 줄을 나누는 등 처리하고 시험하세요(지금 _draw_banner 는 한 줄 크기를 영상 긴 변으로만 정함). 다섯 줄 이상이어도 물체 번호를 너무 가리지 않게(예: 줄 수 상한과 '...(+N)' 표시) 정하세요.
3) tools/phase3_qa.py:
   - res['warnings'] 의 banner 를 같은 글자는 한 번만 draw_qa(banner=...) 로 넘깁니다. 경고가 없으면 banner=None(기존 시험 test_tool_writes_no_scale_banner_only_when_scale_is_missing 이 [None] 을 기대함). 코어가 아직 'warnings' 키를 주지 않는 판에서도 돌도록, 키가 없으면 지금처럼 unit 이 'px' 일 때 NO_SCALE_BANNER 를 씁니다(기존 동작 유지).
   - 경고 message·advice 를 표준 출력에 사진마다 적고, '이상해 보이는 점' 칸에 경고 code 를 더합니다(이 표는 QA 요약표이지 결과표가 아닙니다).
   - 범례 출력에 '?' 표시(분리 의심)의 뜻을 더합니다.
4) 시험: 의심 표시 그리기(정확한 색·위치는 정의에서), numbers=False 경우, banner 줄 넘침·여러 줄, 도구가 warnings 의 banner 를 중복 없이 넘기는지(monkeypatch 로 analyze_image 결과를 합성), 키가 없는 옛 결과에서도 도는지. 기존 QA 시험은 모두 그대로 통과해야 합니다.
5) 끝에 python tools/phase3_qa.py 를 돌려(결과 폴더는 ${S}/qa_impl/out) 그림을 Read 로 직접 열어 보고 visual_check 를 decisions 에 적으세요. 코어 담당의 반영이 끝나 있으면(pipeline.analyze_image 가 'warnings' 를 돌려주면) 그 상태로도 한 번 더 돌리세요.

[보고] handled 의 id 는 'D2-draw', 'banner-overflow', 'D1-tool', 'tool-warnings'. 전체 시험 결과를 test_output_tail 에.
`

phase('Implement')
const [core, qa] = await parallel([
  () => agent(CORE, { label: 'impl:core', phase: 'Implement', schema: FIX_SCHEMA }),
  () => agent(QA, { label: 'impl:qa', phase: 'Implement', schema: FIX_SCHEMA }),
])
log(`구현 끝: core ${core ? core.handled.length : 'null'}건, qa ${qa ? qa.handled.length : 'null'}건`)

const IMPL_SUMMARY = JSON.stringify({ core, qa }, null, 1)

const V_CORE = `
당신은 독립 검증자(코어)입니다. 방금 다른 에이전트가 사용자 결정 D1·D2·D4·D5 를 plantimg/pipeline.py, plantimg/api.py 에 반영했습니다. 구현을 믿지 말고 깨뜨려 보세요. 고치지는 마세요(읽기 전용, 저장소 파일을 바꾸지 마세요).
${BASE}
[구현자 보고(참고용, 믿지 말 것)]
${IMPL_SUMMARY}

[확인할 것]
1) 값 불변: ${HEAD} 판(git show ${HEAD}:plantimg/pipeline.py 등을 ${S}/v_core/before/plantimg/ 에 꺼내 sys.path 로 불러 씀)과 지금 판을 같은 입력으로 돌려 labels·rows·excluded·ratios·colors 를 비교하세요. 축척 없음과 25.4/600(그리고 scale.read_dpi 가 600 dpi PNG 에서 읽는 599.9988 dpi 의 축척)은 완전히 같아야 합니다. 300·1200 dpi 에서 달라진 물체는 모두 넓이가 옛 문턱(50 px)과 새 문턱(DEFAULT_MIN_AREA_MM2 의 px 환산) 사이여야 하고, 나머지 물체의 rows 는 같아야 합니다. 장면: 합성 낟알 영상(표본색·자동 임계값 둘 다), 무작위 마스크, 잡티가 많은 마스크, tests/acceptance/synth 의 장면들. 수백 개 이상.
2) D4 경계: 49/50/51 px 물체, 축척 여러 개, settings 조합(min_area_px 만, min_area_mm2 만, 둘 다, 0, 음수, 축척 없이 mm²), conditions['objects']['min_area_used'] 가 실제로 쓴 값과 맞는지, JSON 으로 쓸 수 있는지.
3) D2: outer_boundary_share 정의를 독스트링대로 직접(독립 구현) 계산해 대조하세요. 의심으로 잡아야 할 가운데 조각(세 원·네 원, 겹침·반지름·메움 여부를 넓게, ${S}/verifier/three_probe*.py 참고)을 놓치는지, 잡으면 안 되는 보통 쌍·셋(옆과옆, 끝과끝, 비스듬히, 크기 다름, 물결 잡음, 테두리에 잘림, 일렬, T 자, 구멍 있는 낟알 쌍)을 잘못 잡는지 무작위로 수천 개 돌려 오탐·미탐 비율을 표로. 테두리 제외로 형제가 빠진 경우, 구멍을 채운 경우, 분리를 끈 경우('split_suspect' 가 없어야 함)도.
4) D1: 탐지기를 독립 구현(classify_by_samples 를 쓰지 않고 color.rgb_to_lab 와 최근접 규칙을 직접)으로 대조하세요. 표본 여러 개, 배경 범주 여럿, 범주 이름이 배경과 같은 대소문자 차이, 배경 표본이 물체 범주와 같은 색, 범주 하나뿐, 회색 계열에서 오탐이 나는지. tests/acceptance/test_a05 의 장면에서 경고가 나오는지, 파란 배경에서 나오지 않는지. 영상 근거 수치(테두리 2 px 안 비율)를 독립 계산과 대조. message·banner 형식(ASCII, 60자 이하, 줄바꿈 없음), JSON 직렬화.
5) 'warnings' 와 conditions['warnings'] 가 약속된 모양인지, 결과표(rows)에 경고가 섞이지 않았는지, analyze_image 의 기존 반환 키가 모두 남았는지, api 에서 analyze_image 를 부를 수 있는지.
6) 속도·메모리: 9900×14000 합성(${S}/verifier/big_make.py)에서 ${HEAD} 판 대비 analyze_image 시간과 최대 RSS 차이. 표본색 방식으로 한 번은 돌리세요(D1 경로).
7) 두 환경 전체 시험: ${PY} -m pytest -q, ${PY311} -m pytest -q -p no:cacheprovider.
재현되는 문제만 findings 에(재현 명령 필수). 스크립트는 ${S}/v_core/ 에 두세요.
`

const V_QA = `
당신은 독립 검증자(QA 그림·도구·통합)입니다. 방금 두 에이전트가 사용자 결정을 반영했습니다(코어: pipeline/api, QA: qa.py/phase3_qa.py). 고치지 말고 깨뜨려 보세요(저장소 파일을 바꾸지 마세요).
${BASE}
[구현자 보고(참고용, 믿지 말 것)]
${IMPL_SUMMARY}

[확인할 것]
1) 통합: analyze_image(표본색 방식, 검정 배경 현미 장면 tests/acceptance/synth.scene_grains_black_bg 와 세 원 덩어리를 넣은 장면)의 결과를 draw_qa(flags=res['objects'], excluded=res['excluded'], banner=[w['banner'] for w in res['warnings']]) 로 그려 Read 로 직접 열어 보세요. 의심 표시, 경고 줄, 축척 없음 줄이 보이는지, 물체 번호를 가리는지.
2) tools/phase3_qa.py 끝까지: 합성 시범(기본), dpi 없는 사본(축척 없음 줄), 같은 이름 다른 확장자(F-02 회귀), 한글·공백·괄호 경로, PYTHONIOENCODING=cp949 출력, 실패 파일 섞음. 경고 줄이 중복 없이 한 번씩 그려지는지, 경고가 없을 때 banner=None 인지.
3) draw_qa 공격: banner 다섯 줄 이상·아주 긴 줄·아주 작은 영상(40×30)·아주 큰 영상(9900×14000, 축소본 1500 px 에서 '?' 가 보이는지), numbers=False 에서 의심 표시, 의심 물체가 영상 테두리에 닿은 경우, 입력 배열 불변, ASCII 아닌 banner 거절.
4) 기존 시험이 약해지지 않았는지: git diff ${HEAD} -- tests/ 로 지우거나 느슨하게 바꾼 단언이 있으면 근거가 있는지 보세요.
5) 두 환경 전체 시험.
재현되는 문제만 findings 에(재현 명령 필수). 스크립트와 그림은 ${S}/v_qa/ 에.
`

phase('Verify')
const verdicts = (await parallel([
  () => agent(V_CORE, { label: 'verify:core', phase: 'Verify', schema: VERIFY_SCHEMA }),
  () => agent(V_QA, { label: 'verify:qa', phase: 'Verify', schema: VERIFY_SCHEMA }),
])).filter(Boolean)

const all = verdicts.flatMap(v => (v.findings || []).map(f => ({ ...f, reviewer: v.reviewer })))
const toFix = all.filter(f => ['bug', 'regression', 'missing_test'].includes(f.severity))
const byModule = { core: toFix.filter(f => f.module === 'core'), qa: toFix.filter(f => f.module === 'qa') }
const other = toFix.filter(f => f.module === 'other')
log(`검증 보고 ${all.length}건, 고칠 것 core ${byModule.core.length} / qa ${byModule.qa.length} / 담당 없음 ${other.length}`)

phase('Refix')
const OWN = {
  core: 'plantimg/pipeline.py, plantimg/api.py, tests/unit/test_pipeline_*.py, tests/unit/test_api*.py, tests/integration/test_core_pipeline.py, tests/integration/README.md',
  qa: 'plantimg/qa.py, tools/phase3_qa.py, tests/unit/test_qa_*.py',
}
const refixes = (await parallel(['core', 'qa'].filter(m => byModule[m].length).map(m => () => agent(`
당신은 ${m} 담당 재수정자입니다. 독립 검증자가 보고한 문제 가운데 재현되는 것만 고칩니다.
${BASE}
[내 파일] ${OWN[m]}
[처리할 문제(검증자 원문)]
${JSON.stringify(byModule[m], null, 1)}
[규칙]
- 먼저 각 repro 를 그대로 돌려 재현되는지 확인하세요. 재현되지 않으면 rejected_not_reproducible(실제 출력 첨부).
- 고친 것마다 고치기 전에 실패하고 고친 뒤 통과하는 회귀 시험을 넣으세요.
- 고친 뒤 repro 를 다시 돌린 출력, 두 환경 전체 시험 결과를 남기세요.
- 사용자 결정(D1~D5)을 바꿔야만 풀리는 문제는 needs_user_decision.
handled 의 id 는 검증자의 id 를 그대로 쓰세요.
`, { label: `refix:${m}`, phase: 'Refix', schema: FIX_SCHEMA })))).filter(Boolean)

phase('Confirm')
const confirm = await agent(`
당신은 최종 확인자입니다. 사용자 결정 D1·D2·D4·D5 반영과 재수정이 끝났습니다. 저장소 파일을 바꾸지 마세요.
${BASE}
[검증자 보고]
${JSON.stringify(verdicts, null, 1)}
[재수정 보고]
${JSON.stringify(refixes, null, 1)}
[할 일]
1) ${PY} -m pytest -q -p no:cacheprovider -rfEx 와 ${PY311} -m pytest -q -p no:cacheprovider -rfEx 의 마지막 줄과 실패·xfail 목록.
2) 검증자가 올린 bug·regression·missing_test 마다 repro 를 다시 돌려 상태를 per_finding 에(담당 없음으로 남은 것 포함).
3) 값 불변(invariance): ${HEAD} 판과 지금 판을 합성 장면 100개 이상에서 비교(축척 없음, 25.4/600, 300 dpi, 1200 dpi; 표본색·자동 임계값). 600 dpi·축척 없음은 labels·rows·ratios·colors 완전 일치, 나머지는 최소 면적 문턱 사이 물체만 차이.
4) features_kept: git diff ${HEAD} --stat 과 git diff ${HEAD} -- plantimg tools 에서 지워진 def·공개 키·인자가 없는지(내부 함수가 바뀐 것은 적되 공개 동작이 남았는지 확인).
5) 속도: tools/bench_measure.py, tools/bench_split.py, tools/bench_segment.py 기본 인자, 그리고 9900×14000 합성에서 analyze_image(표본색) 한 번의 시간·최대 RSS(${HEAD} 판과 나란히).
6) PYTHONIOENCODING=cp949 로 tools/phase3_qa.py(--out 은 ${S}/confirm3/out)와 python -m tests.acceptance.synth 가 끝 상태 0 인지.
7) 남은 위험을 residual_risks 에.
`, { label: 'confirm', phase: 'Confirm', schema: CONFIRM_SCHEMA })

return { core, qa, verdicts, toFixCount: toFix.length, other, refixes, confirm }
