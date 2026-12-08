export const meta = {
  name: 'plantimg-design-conformance-1208',
  description: 'QA 그림·경고 문구를 docs/DESIGN.md(흑백 + 틸블루 하나, Pretendard, 사진 위 표시 2.4장)에 맞추고, 검증 지적 중 사용자 결정이 아닌 것을 고친 뒤 독립 검증·재수정·3.11/3.13 확인',
  phases: [
    { title: 'Implement', detail: '코어 경고 문구 한글화 + QA 그림 디자인 맞춤(병렬)' },
    { title: 'Tool', detail: 'tools/phase3_qa.py 범례·시범 잡티·경고 전달, 시범 QA 그림 확인' },
    { title: 'Verify', detail: '디자인 준수(눈으로 확인 포함) / 값 불변·약속·성능 독립 검증' },
    { title: 'Fix', detail: '재현되는 문제만 모듈별 재수정' },
    { title: 'Confirm', detail: '3.13·3.11 전체 시험과 지적별 재확인' },
  ],
}

const A = args || {}
const ROOT = A.root, SCR = A.scratch, HEAD = A.head
const PY = ROOT + '/.venv/bin/python', PY11 = SCR + '/venv311/bin/python'

const COMMON = `
공통 조건(반드시 지킴):
- 저장소: ${ROOT}. 기준 커밋: ${HEAD}(이 커밋과 비교해 회귀를 봅니다. git archive ${HEAD} 로 꺼내 비교하십시오).
- Python 3.13: ${PY}, Python 3.11: ${PY11}. 둘 다 같은 고정 판(numpy 2.4.6, opencv-python-headless 5.1.0.95, Pillow 13.0.0 등)입니다. 패키지를 새로 설치하지 마십시오.
- 디자인 기준: ${ROOT}/docs/DESIGN.md 를 처음부터 끝까지 읽고 따르십시오. 특히 1장(원칙), 2.1(토큰·색 값은 토큰 파일과 그림용 색 상수 파일에만), 2.2(주의는 '주의' 글자 라벨 + 이유 한 줄, 노랑·주황 금지), 2.4(사진 위 표시), 3장(글꼴 Pretendard, 11 px 미만 글자 금지), 6장 '주의', 7장(문구: 존댓말, 한 문장 한 뜻, 오류는 무엇이 안 됐는지 + 어떻게 하면 되는지, 느낌표·이모지 금지), 8장(자동 점검).
- 사용자 결정 기록: ${ROOT}/docs/DECISIONS.md. 이 문서는 고치지 마십시오(주 세션이 고칩니다).
- 원본 백업: 저장소 파일을 고치기 전에 ${SCR}/backup/design_1208/ 아래에 원래 파일을 복사해 두십시오(이미 있으면 덮어쓰지 말 것).
- tests/fixtures, tests/golden, samples 폴더는 만들지도 고치지도 마십시오. docs/DESIGN.md, CLAUDE.md, docs/DECISIONS.md, 00_README_작업요약.md 도 고치지 마십시오.
- 기존 기능은 지우지 않습니다. 공개 함수의 서명과 공개 상수 이름은 그대로 두고(값은 디자인에 맞게 바뀔 수 있음), 새 것은 더합니다.
- 계측값(rows, labels, ratios, colors, excluded, counts, objects 의 값·flags)은 한 비트도 바꾸지 않습니다. 이번 일은 그림과 문구만 바꿉니다.
- 영상은 plantimg.api.read_image / write_image 로만 읽고 씁니다. CSV 는 utf-8-sig.
- 주석·독스트링·화면 문구·경고 문구는 한국어 존댓말. 콘솔에 나갈 수 있는 글은 cp949 로 인코딩되는 글자만 씁니다(예: U+2212 '−' 대신 '-').
- 인터넷 없이 돌아가야 합니다. 글꼴은 ${ROOT}/plantimg/fonts/ 의 Pretendard-Regular.otf(400), Pretendard-SemiBold.otf(600)만 씁니다. Pillow 의 ImageFont.truetype(..., layout_engine=ImageFont.Layout.BASIC)을 쓰십시오(Windows 의 Pillow 에 raqm 이 없을 수 있어 배치 엔진을 고정합니다). 글꼴 경로는 모듈 파일 위치 기준으로 찾습니다.
- 임시 파일·스크립트·그림은 ${SCR} 아래 자기 이름 폴더에 둡니다.
- 수치는 추정하지 말고 실행해서 확인하십시오. 확인하지 못한 것은 not_verified 에 적으십시오.
- 커밋하지 마십시오(주 세션이 커밋합니다).
`

const IMPL_SCHEMA = {
  type: 'object',
  properties: {
    module: { type: 'string' },
    handled: { type: 'array', items: { type: 'object', properties: {
      id: { type: 'string' }, status: { type: 'string' }, what_changed: { type: 'string' }, evidence: { type: 'string' } },
      required: ['id', 'status', 'what_changed', 'evidence'] } },
    files_changed: { type: 'array', items: { type: 'string' } },
    decisions: { type: 'array', items: { type: 'string' } },
    contract: { type: 'string' },
    test_command: { type: 'string' },
    test_output_tail: { type: 'string' },
    not_verified: { type: 'array', items: { type: 'string' } },
  },
  required: ['module', 'handled', 'files_changed', 'decisions', 'contract', 'test_command', 'test_output_tail', 'not_verified'],
}

const REVIEW_SCHEMA = {
  type: 'object',
  properties: {
    reviewer: { type: 'string' },
    checks_run: { type: 'array', items: { type: 'string' } },
    findings: { type: 'array', items: { type: 'object', properties: {
      id: { type: 'string' },
      module: { type: 'string', enum: ['core', 'qa', 'tool'] },
      severity: { type: 'string', enum: ['bug', 'design_violation', 'decision_for_user', 'note'] },
      title: { type: 'string' }, repro: { type: 'string' }, observed: { type: 'string' },
      expected: { type: 'string' }, suggested_fix: { type: 'string' } },
      required: ['id', 'module', 'severity', 'title', 'repro', 'observed', 'expected', 'suggested_fix'] } },
    regressions_vs_before: { type: 'string' },
    not_verified: { type: 'array', items: { type: 'string' } },
  },
  required: ['reviewer', 'checks_run', 'findings', 'regressions_vs_before', 'not_verified'],
}

const CORE_TASK = `
당신은 plantimg 코어(plantimg/pipeline.py)의 '경고(warnings) 문구' 담당입니다. 계측 로직은 건드리지 않습니다.
${COMMON}
배경: analyze_image 는 'warnings'(list of dict: code, level, message, advice, banner, details)를 돌려주고 conditions['warnings'] 에 {code, message} 를 복사합니다. code 는 'edge_midtone_category'(D1), 'split_suspect'(D2), 'no_scale'. 지금 banner 는 영문 ASCII 입니다('WARN: blurred edges may inflate category #k', 'CHECK: %d split piece(s) may not be grains (?)', NO_SCALE_BANNER='NO SCALE - values in px'). QA 그림이 이제 한글 글꼴(Pretendard)로 그리므로 banner 를 한국어로 바꿉니다. 이전 독립 검증의 지적 중 다음을 고칩니다.

할 일(새 약속, 다른 담당 QA·도구가 이 약속에 맞춰 일합니다):
1. banner 는 한국어 한 줄의 '이유'만 담습니다. '주의' 라벨은 붙이지 않습니다(draw_qa 가 붙임). len(banner) <= 40, 줄바꿈 없음, cp949 로 인코딩됨, 느낌표 없음.
   - no_scale: NO_SCALE_BANNER 상수 이름은 그대로 두고 값을 '축척 없음: 길이·면적이 px 단위입니다' 로 바꿉니다(이 글자 그대로). message 는 DESIGN 7장 예처럼 '무엇이 안 됐는지 + 어떻게 하면 되는지'(예: '축척이 없어 길이·면적을 px 단위로 냈습니다.' / advice: 'dpi나 자로 축척을 정하면 mm 단위로 냅니다.').
   - edge_midtone_category: banner 에 범주 이름을 넣어 QA 그림만 보고도 어느 범주인지 알게 합니다(이전 지적 F4/V-D1-03: '#k' 번호 체계 혼동). 형식: "흐린 테두리가 '<B 이름>'로 잡힐 수 있습니다" 류. 이름이 길면 앞부분 + '…'(U+2026, cp949 가능)로 줄여 40자 안에 맞춥니다. details 의 category_index 등 기존 키는 그대로 둡니다.
   - split_suspect: banner 예 "분리 조각 n개는 낟알이 아닐 수 있습니다(번호 옆 ?)". 
2. 경고 순서를 no_scale → edge_midtone_category → split_suspect 로 바꿉니다(이전 지적 F3: 줄이 접힐 때 '축척 없음'이 먼저 숨음. 단위가 바뀌는 주의라 맨 앞). conditions['warnings'] 순서도 같게.
3. message 는 한두 문장으로 줄입니다(이전 지적 V-D1-02: 지금 세 문장, 최대 316자). 근거 숫자(띠 안 픽셀 수 등)는 details 에(이미 있으면 그대로) 두고, 필요하면 advice 로 옮깁니다. '값은 보정하지 않았습니다'는 message 나 advice 어딘가에 남깁니다. edge_midtone advice 는 '배경을 두 범주 모두와 다른 색(예: 파랑)으로 바꿔 찍으면 줄어듭니다' 취지(사용자 결정 D1).
4. details.spans 가 표본이 많으면 수천 개가 되는 문제(V-D1-02): B 마다 (모형, 배경 표본, A) 묶음별 최소·최대 비만 남기는 식으로 줄이고, 개수 상한을 두십시오. 줄여도 a05 기준값 비교 등 기존 시험이 쓰는 정보(구간 최소·최대)는 남겨야 합니다. 시간도 재십시오(표본 30×30, 범주 5 에서 지금 4.55 s 이었음; 늘지 않게).
5. split_suspect message 를 사실에 맞게 고칩니다(V-D2-01): 바깥 경계 몫이 0 에 가까운 조각은 '세 알·네 알 덩어리의 가운데 쐐기'일 수도, '빽빽한 더미에서 사방이 다른 낟알에 둘러싸인 진짜 낟알'일 수도 있습니다. 예: "번호 옆 '?' 조각은 둘레가 모두 다른 조각·분리선과 맞닿아 있어 낟알이 아니거나 겹친 낟알일 수 있습니다." 번호 목록은 message 에 앞의 5개까지 + '외 n개', 전체는 details 에.
6. pipeline.py 의 바깥 경계 몫 독스트링 숫자 고침(V-D2-02): '가운데 쐐기 조각은 0.03 이하'를 검증 최댓값(0.0385, 이전 검증 보고)과 맞게 '0.04 미만' 류로.
7. 판정 로직·문턱·level 은 바꾸지 않습니다. V-D1-01(심복백 표본에서 근거 0 이어도 warning)은 사용자 결정 대기라 그대로 둡니다.
8. 시험: tests/unit/test_pipeline_warnings.py, tests/unit/test_pipeline_split_suspect.py, tests/unit/test_pipeline_min_area.py, tests/unit/test_api.py, tests/integration/test_core_pipeline.py, tests/integration/README.md 중 바뀐 약속에 걸리는 단언을 새 약속으로 바꾸고(약하게 만들지 말 것), 새 약속(길이 40, cp949, 순서, 범주 이름 포함, 두 문장 이하, spans 상한)을 확인하는 시험을 더하십시오. 그 시험이 ${HEAD} 판에서 실패하는지(판별력) 확인하십시오.
   다른 담당이 동시에 plantimg/qa.py·plantimg/colors.py·tests/unit/test_qa_*.py·tests/unit/test_design_rules.py 를 고치고 있습니다. 그 파일은 건드리지 말고, 작업 중에는 자기 시험 파일만 돌리십시오. tools/phase3_qa.py 와 tests/unit/test_qa_tool*.py 는 나중 담당 몫입니다(그쪽 시험이 NO_SCALE_BANNER 값 때문에 깨지면 그대로 두고 contract 에 적으십시오).
9. 값 불변 확인: ${HEAD} 판과 새 판에서 analyze_image 결과의 rows·labels·ratios·colors·excluded·counts·objects(flags 포함)가 같고, warnings 의 code·level·details(spans 줄인 것 제외) 집합이 같음을 합성 장면 수십 개로 확인하십시오.
contract 에는 최종 banner 글자(세 code 각각의 예), 순서, message/advice 형식을 정확히 적으십시오(도구 담당이 그대로 씁니다).
`

const QA_TASK = `
당신은 QA 그림(plantimg/qa.py) 디자인 맞춤 담당입니다. docs/DESIGN.md 2.4장 '사진 위에 그리는 표시'를 QA 그림에 그대로 옮깁니다.
${COMMON}
지금 상태: qa.py 상단에 색 상수(하늘색·자홍·주황·빨강 윤곽, 회색 점선, 노랑 BANNER_COLOR·SUSPECT_COLOR, 무지개 CATEGORY_PALETTE)가 있고, 글자는 cv2.putText(Hershey, ASCII만)로 쓰며 _check_banner 가 ASCII 가 아니면 ValueError 를 냅니다. 모두 DESIGN.md 와 어긋납니다.

할 일:
1. 새 파일 plantimg/colors.py: '그림·QA 그림을 그리는 코드용 색 상수 파일 하나'(DESIGN 2.1). DESIGN 2.1 토큰(밝은·어두운 화면 값, 이름은 토큰 이름을 파이썬식으로), 9장 차트 계열 색(틸블루 단계, 회색 #8E8E93), 2.4 사진 위 표시용 값(흰·검 윤곽, 틸블루 선택선, 부분 영역 35 % 채움, 번호 알약 검정 60 %)을 둡니다. 저장소에서 색 값은 이 파일과 앞으로 생길 화면 토큰 CSS 파일 하나(이름 tokens.css)에만 있어야 합니다. 독스트링에 DESIGN.md 의 해당 장을 적습니다.
2. plantimg/qa.py 를 DESIGN 2.4 에 맞춰 다시 그립니다. 색은 모두 plantimg.colors 에서 가져오고 qa.py 안에는 색 값(숫자 RGB 튜플, #RRGGBB)을 쓰지 않습니다. 기존 공개 이름(OUTLINE_COLORS, EXCLUDED_COLOR, HALO_COLOR, TEXT_COLOR, BANNER_COLOR, SUSPECT_COLOR, CATEGORY_PALETTE, EXCLUDED_TAGS, SUSPECT_FLAG, SUSPECT_MARK, BANNER_* 상수, qa_style, draw_qa, make_preview)은 import 가 되게 남기되 값은 디자인에 맞게 바꾸고(예: 윤곽 색은 모두 흰색, BANNER_COLOR·SUSPECT_COLOR 는 흰 글자색), 어디에 쓰이는지 주석에 적습니다.
   - 물체 윤곽: 흰 선 + 바깥 검은 선(굵기 비 2:1, DESIGN '흰 선 2 px + 바깥 검은 선 1 px'). 원본 해상도 QA 그림에서는 사진 크기에 비례해 키웁니다(qa_style 의 기존 크기 규칙 유지, 비율만 2:1). 검은 선은 흰 선 양쪽에 1 단위씩 보이게 그려도 됩니다(흰·검 어느 바탕에서도 보이게).
   - 주의 물체(flags 에 'split' 또는 'edge'): 흰·검이 번갈아 나오는 점선 윤곽 + 번호 옆 '!'. 색으로 구분하지 않습니다.
   - 분리 의심('split_suspect'): 같은 흰·검 점선 + 번호 옆 '?'('!' 대신. 주 세션의 해석이며 사용자 확인 대기). numbers=False 이면 '!' 나 '?' 만 알약에 씁니다.
   - 물체 번호: 흰 글자 Pretendard SemiBold(600) + 검정 60 % 불투명 알약 바탕(모서리 반지름 = 알약 높이의 절반). 글자 크기는 qa_style 의 기존 글자 높이 규칙을 따르되 11 px 보다 작게 쓰지 않습니다. 흰 사진 위에서도 대비 5.7:1 이 나오는지 픽셀로 확인하십시오.
   - 뺀 물체(excluded): 측정하지 않은 물체임이 선 모양으로 구분되게(예: 더 가늘고 짧은 흰·검 점선). 이유 표시는 한국어 짧은 글(EXCLUDED_TAGS 값을 '테두리', '작음' 으로)을 작은 알약에. 색으로 구분하지 않습니다.
   - 색 범주 겹치기: '스포이트로 찍은 표본색 그대로 + 범주 이름'. category_colors 를 주면 그 색, 주지 않으면 그 범주에 든 픽셀의 원본 평균색(새 색을 만들지 않음)을 씁니다. 같은 색을 반투명으로 겹치면 보이지 않으므로 alpha 기본값을 1.0(범주 픽셀을 표본색으로 칠한 분류 지도)으로 바꾸고 이유를 독스트링에 적습니다(alpha 매개변수는 그대로 받음). 범주 이름은 왼쪽 위 안내 상자에 '표본색 네모(흰·검 테두리) + 이름' 줄로 적습니다.
   - 주의 줄(banner): 노랑 금지. 왼쪽 위 안내 상자(검정 60 % 둥근 사각형)에 줄마다 '주의'(SemiBold 600) + 이유(Regular 400)를 흰 글자로. 한국어를 받도록 _check_banner 를 바꾸되(줄바꿈·제어 문자는 거부) 기존 ASCII banner 도 그대로 받습니다. 줄 넘침·줄임·접기 규칙(BANNER_MAX_LINES, '...(+N)')은 유지하되 접힌 줄 글은 '외 N건' 으로. 접을 때 첫 줄('축척 없음' 이 오는 자리)은 항상 남깁니다. 범주 이름 줄과 주의 줄의 높이를 합쳐 BANNER_MAX_HEIGHT_FRACTION 안에 둡니다.
   - 틸블루는 QA 그림에 지금 쓸 곳이 없으면 쓰지 않습니다(선택한 물체·부분 영역은 화면용. 상수만 colors.py 에 둠).
   - 그라데이션·글자 그림자 금지. (_draw_text_halo 도우미는 지우지 말고 남겨 두되, 알약 바탕을 쓰는 글자에는 쓰지 않아도 됩니다.)
   - 글자는 Pillow 로 작은 조각에 그려 numpy 로 합성하십시오(9900×14000 전체를 PIL 로 바꾸지 말 것). 같은 글·크기는 캐시합니다.
   - 성능 예산: 9900×14000·물체 약 800개 합성 장면에서 draw_qa 시간이 지금(${HEAD} 판, 3.5~3.85 s)의 1.6배 이하, 최대 RSS 증가 300 MB 이하. 둘 다 재서 evidence 에 적으십시오.
   - make_preview 는 바꾸지 않습니다.
   - 모듈·draw_qa 독스트링을 새 그림 규칙에 맞게 고칩니다('한글 글꼴이 없어 ASCII만' 같은 옛 설명 삭제).
3. 새 시험 tests/unit/test_design_rules.py: DESIGN 8장 자동 점검. plantimg/ 와 tools/ 아래 .py/.css/.html/.js/.json 파일(plantimg/colors.py 와 tokens.css 이름의 파일 하나는 제외)에 '#' 뒤 16진 6자리, 'rgb(', 'rgba(', 'hsl(', 'linear-gradient', 'radial-gradient', 'text-shadow' 가 있으면 실패. 그리고 plantimg/qa.py 의 AST 에 0~255 정수 셋으로 된 튜플 리터럴이 없어야 함(우회 방지). tools/ 의 합성 사진 장면 물감 색(튜플)은 '사진' 이라 대상 밖임을 시험 독스트링에 적으십시오. 시험이 ${HEAD} 판의 qa.py 에서 실패하는지 확인하십시오.
4. 기존 시험 tests/unit/test_qa_draw.py, test_qa_banner.py(그리기 부분), test_qa_banner_overflow.py, test_qa_suspect.py, test_qa_text_halo.py, test_qa_preview.py 중 옛 색·옛 글꼴을 단언하는 것은 새 디자인의 같은 뜻 단언으로 바꿉니다(약하게 만들지 말 것). 새 규칙(흰·검 2중선, 점선 + '!', '?', 알약 바탕 대비, 한글 banner, '주의' 라벨, 노랑·주황 픽셀 없음, 범주 표본색 그대로, 11 px 이상)을 확인하는 시험을 더합니다. tools/phase3_qa.py 와 tests/unit/test_qa_tool*.py, test_qa_banner.py 의 도구 부분은 나중 담당 몫이라 건드리지 마십시오(깨지면 contract 에 적으십시오). 다른 담당이 동시에 plantimg/pipeline.py 와 tests/unit/test_pipeline_*.py, tests/integration 을 고치고 있으니 작업 중에는 자기 시험만 돌리십시오.
5. 눈으로 확인: 합성 장면(검정·흰·파랑 바탕, 낟알·잎, 분리·가장자리·의심·뺀 물체·범주 겹치기·한글 주의 3줄)으로 QA 그림을 만들어 ${SCR}/qa_design/ 에 저장하고, 원본 크기 일부를 잘라 2배로 키운 그림을 Read 도구로 직접 보십시오. 작은 영상(200×300)과 큰 영상(9900×14000 의 make_preview 1500 px)도 보십시오. 무엇을 봤는지 evidence 에 적으십시오.
contract 에는 draw_qa 의 바뀐 동작(banner 형식, '주의' 자동 라벨, alpha 기본값, 범주 이름 상자, 뺀 물체 표시)과 도구 담당이 알아야 할 것을 적으십시오.
`

phase('Implement')
const [core, qa] = await parallel([
  () => agent(CORE_TASK, { label: 'impl:core-messages', phase: 'Implement', schema: IMPL_SCHEMA }),
  () => agent(QA_TASK, { label: 'impl:qa-design', phase: 'Implement', schema: IMPL_SCHEMA }),
])
log('구현 두 갈래 끝: core=' + (core ? core.handled.length : 'null') + ', qa=' + (qa ? qa.handled.length : 'null'))

phase('Tool')
const TOOL_TASK = `
당신은 tools/phase3_qa.py(사진별 QA 그림·표 도구) 담당입니다. 앞 단계에서 코어 경고 문구와 QA 그림이 docs/DESIGN.md 에 맞게 바뀌었습니다.
${COMMON}
코어 담당 보고(약속): ${JSON.stringify(core ? { contract: core.contract, files: core.files_changed, decisions: core.decisions } : '코어 담당 결과 없음(실패). 저장소의 현재 pipeline.py 를 직접 읽으십시오.')}
QA 그림 담당 보고(약속): ${JSON.stringify(qa ? { contract: qa.contract, files: qa.files_changed, decisions: qa.decisions } : 'QA 담당 결과 없음(실패). 저장소의 현재 qa.py 를 직접 읽으십시오.')}

할 일:
1. tools/phase3_qa.py 가 새 약속에 맞게 경고 banner 를 draw_qa 에 넘기는지 확인하고 고칩니다(중복 제거, 없으면 None 유지). NO_SCALE_BANNER 는 pipeline 의 상수를 그대로 쓰게 하십시오(두 곳에 다른 글이 생기지 않게).
2. 범례·콘솔·md 표의 설명을 새 그림 규칙에 맞는 한국어로 바꿉니다(흰 실선 = 잰 물체, 흰·검 점선 + '!' = 주의 물체(분리됨·테두리에 닿음), '?' = 분리 의심, 가는 점선 + '테두리'/'작음' = 뺀 물체, 왼쪽 위 '주의' 줄과 범주 이름). 경고 이름은 표에서 한국어 짧은 이름(축척 없음, 흐린 테두리, 분리 의심)으로. 결과표(CSV·엑셀 성격의 산출 파일)에는 주의·경고를 넣지 않는다는 규칙(CLAUDE.md, DESIGN 6·11장)을 지키는지 확인하십시오. 이 도구의 md 요약표는 QA 보고용이라 경고 이름을 적어도 됩니다.
3. 이전 검증 지적 F2: 최소 면적 기본값이 mm²(pipeline.DEFAULT_MIN_AREA_MM2) 기준으로 바뀐 뒤, 도구의 합성 시범 잎(300 dpi)의 잡티 16·32 px 가 문턱 12.5 px 를 넘어 물체 6개가 되고 '합성 정답 4개와 다름(+2)' 거짓 경보가 납니다. 시범 장면의 잡티 넓이를 그 시범 dpi 의 기본 문턱(DEFAULT_MIN_AREA_MM2 에서 계산) 절반 이하가 되게 만들고, 정답 설명 글('잡티는 최소 면적 50 px 보다 작음')을 '최소 면적 기본값보다 작음'으로 고칩니다. 다른 시범(현미 600 dpi 40개, 줄기 1200 dpi)의 결과가 바뀌지 않는지 확인하십시오. 계측 코드는 고치지 않습니다.
4. 시험: tests/unit/test_qa_tool.py, test_qa_tool_warnings.py, test_qa_banner.py(도구 부분)를 새 약속에 맞추고(약하게 만들지 말 것), F2 회귀 시험(시범 잎이 4개, 이상한 점 없음)을 더합니다.
5. 전체 시험을 두 환경에서 돌립니다: cd ${ROOT} && ${PY} -m pytest -q -p no:cacheprovider, 그리고 ${PY11} 같은 명령. 실패가 있으면 원인 담당 파일을 가리지 말고 고치되, plantimg/pipeline.py·plantimg/qa.py 의 동작을 바꿔야 하는 실패라면 고치지 말고 not_verified 와 decisions 에 적으십시오(시험 쪽이 옛 약속을 단언하는 것이면 고쳐도 됩니다).
6. 시범 실행: 도구의 기본 시범을 ${SCR}/tool_design/ 로 출력하게 돌려(cp949 콘솔: PYTHONIOENCODING=cp949), 현미·잎·줄기 QA 그림과 dpi 없는 사본의 그림을 Read 도구로 직접 보고(필요하면 일부를 잘라 2배 확대), DESIGN 2.4 와 맞는지 evidence 에 적으십시오.
`
const tool = await agent(TOOL_TASK, { label: 'impl:tool', phase: 'Tool', schema: IMPL_SCHEMA })

phase('Verify')
const SUMMARY = JSON.stringify({
  core: core ? { contract: core.contract, files: core.files_changed, decisions: core.decisions, not_verified: core.not_verified } : null,
  qa: qa ? { contract: qa.contract, files: qa.files_changed, decisions: qa.decisions, not_verified: qa.not_verified } : null,
  tool: tool ? { contract: tool.contract, files: tool.files_changed, decisions: tool.decisions, not_verified: tool.not_verified, tests: tool.test_output_tail } : null,
})
const VERIFY_COMMON = `
${COMMON}
당신은 독립 검증자입니다. 저장소 파일은 하나도 고치지 마십시오(읽기 전용. 시작과 끝에 plantimg/*.py, tools/*.py, tests/**/*.py 의 sha256 을 비교해 바뀌지 않았음을 적으십시오). 스크립트와 그림은 ${SCR}/<당신 폴더>/ 에 둡니다.
구현 담당들의 보고(믿지 말고 확인할 대상): ${SUMMARY}
지적은 재현 명령과 관찰값이 있는 것만 적습니다. 사용자가 정할 일(디자인 문서가 정하지 않은 해석 등)은 severity 'decision_for_user' 로, 고칠 문제는 'bug'(동작·약속 위반) 또는 'design_violation'(DESIGN.md 위반)으로 적습니다. module 은 core(pipeline.py/api.py), qa(qa.py/colors.py/test_design_rules), tool(tools/phase3_qa.py) 중 하나입니다.
`
const [vDesign, vRegress] = await parallel([
  () => agent(VERIFY_COMMON + `
검증 관점: 디자인 준수. docs/DESIGN.md 를 직접 읽고, 구현 보고와 독립적으로 다음을 확인하십시오.
1. DESIGN 8장 자동 점검을 직접 짠 스크립트로 저장소 전체(plantimg, tools, tests 의 그림 그리는 코드)에 돌립니다. tests/unit/test_design_rules.py 가 실제로 위반을 잡는지(일부러 위반을 넣은 임시 사본으로) 확인합니다.
2. QA 그림을 직접 만들어 봅니다: 합성 장면(검정·흰·파랑·회색 바탕 / 노란 낟알·녹색 잎·갈색 낟알 / 분리·가장자리·의심·뺀 물체 / 표본색 범주 겹치기 / 한글 주의 1~5줄 / 긴 범주 이름) × 영상 크기(작은 200×300, 보통 2000×3000, 큰 9900×14000 의 make_preview). 원본 크기 일부를 잘라 2~3배 키운 그림을 Read 도구로 직접 보고, DESIGN 2.4 표의 각 줄(윤곽 흰 2 + 검 1, 주의 점선 + '!', 번호 흰 600 + 검정 60 % 알약, 색 범주 표본색 + 이름)과 2.2(노랑·주황 없음, '주의' 라벨 + 이유 한 줄), 3장(Pretendard, 11 px 이상, 기울임 없음), 1장(그라데이션·그림자 없음, 색만으로 전하지 않음)에 맞는지 판정합니다. 픽셀로도 셉니다(예: 노랑·주황 계열 픽셀 수, 알약 위 글자 대비, 윤곽의 흰·검 비율).
3. 한글이 잘리거나 넘치거나 겹치지 않는지(긴 범주 이름, 좁은 영상), 번호 알약이 작은 물체를 다 가리지 않는지 봅니다.
4. 문구(경고 message·advice·banner, 도구 범례)가 DESIGN 7장(존댓말, 한 문장 한 뜻, 느낌표·이모지 없음, 오류는 무엇이 안 됐는지 + 할 일)에 맞는지, 사실과 맞는지 봅니다.
5. 주 세션의 해석 두 가지가 문서와 충돌하지 않는지 의견을 적으십시오: (가) 분리 의심에 '?' 를 씀, (나) 색 범주 alpha 기본값 1.0(분류 지도).
`, { label: 'verify:design', phase: 'Verify', schema: REVIEW_SCHEMA }),
  () => agent(VERIFY_COMMON + `
검증 관점: 값 불변·약속·성능·판별력.
1. 값 불변: ${HEAD} 판(git archive 로 꺼냄)과 지금 판에서, 구현과 독립으로 짠 합성 장면 생성기(배경 여러 색, 낟알·잎·줄기, 맞닿은 쌍·세 알, 잡티, 번짐·잡음, 축척 없음/600/300/1200 dpi, 표본색·자동)로 analyze_image 의 rows·labels·ratios·colors·excluded·counts·objects 가 완전히 같은지 100장면 이상 확인합니다. warnings 는 code·level 목록(순서 제외)과 details 의 기존 키 값이 같은지 봅니다.
2. 경고 약속: 모든 장면에서 banner 가 한국어 한 줄, 40자 이하, cp949 인코딩 가능, 느낌표 없음, '주의' 접두 없음; 순서 no_scale → edge_midtone_category → split_suspect; message 두 문장 이하; edge_midtone banner 에 범주 이름이 있음; details.spans 크기 상한; conditions['warnings'] 복사; rows 에 경고 없음. 표본 30×30·범주 5 장면에서 시간과 spans 크기를 잽니다.
3. 도구: tools/phase3_qa.py 기본 시범을 cp949 콘솔로 돌려 현미 600 dpi 40개, 잎 4개(F2 고침 확인), 줄기 결과, dpi 없는 사본의 '축척 없음' 줄, 같은 이름 다른 확장자, 한글·공백 경로가 동작하는지 봅니다. 결과 CSV(utf-8-sig)에 경고가 들어가지 않는지 봅니다.
4. 성능: 9900×14000(물체 약 800개) 합성 영상에서 draw_qa 시간·최대 RSS 를 ${HEAD} 판과 번갈아 두 번씩 잽니다(예산: 시간 1.6배 이하, RSS +300 MB 이하). analyze_image 시간도 잽니다.
5. 판별력: 새로 생기거나 바뀐 시험들(test_design_rules.py, test_qa_*.py, test_pipeline_warnings.py 등)을 ${HEAD} 판 코드에 돌려 새 약속을 실제로 잡는지 봅니다.
6. 전체 시험: ${PY} -m pytest -q -p no:cacheprovider 와 ${PY11} 같은 명령. 결과 끝줄을 적습니다.
`, { label: 'verify:regress', phase: 'Verify', schema: REVIEW_SCHEMA }),
])

const allFindings = [vDesign, vRegress].filter(Boolean).flatMap(r => r.findings)
const actionable = allFindings.filter(f => f.severity === 'bug' || f.severity === 'design_violation')
log('검증 지적 ' + allFindings.length + '건, 고칠 것 ' + actionable.length + '건')

phase('Fix')
const byModule = {}
for (const f of actionable) { (byModule[f.module] = byModule[f.module] || []).push(f) }
const FILES = {
  core: 'plantimg/pipeline.py, plantimg/api.py, tests/unit/test_pipeline_*.py, tests/unit/test_api.py, tests/integration/*',
  qa: 'plantimg/qa.py, plantimg/colors.py, tests/unit/test_qa_draw.py, test_qa_banner.py(그리기 부분), test_qa_banner_overflow.py, test_qa_suspect.py, test_qa_text_halo.py, test_qa_preview.py, test_design_rules.py',
  tool: 'tools/phase3_qa.py, tests/unit/test_qa_tool.py, test_qa_tool_warnings.py, test_qa_banner.py(도구 부분)',
}
const mods = Object.keys(byModule)
const fixes = await parallel(mods.map(m => () => agent(`
당신은 ${m} 모듈 재수정 담당입니다. 독립 검증에서 나온 아래 지적을 먼저 재현하고, 재현되는 것만 고치십시오. 재현되지 않으면 status 'not_reproduced' 로 근거와 함께 적으십시오.
${COMMON}
고칠 수 있는 파일: ${FILES[m]}. 다른 모듈의 파일은 고치지 마십시오(다른 담당이 동시에 고칩니다. 작업 중에는 자기 시험만 돌리고, 끝에 전체 시험을 두 환경에서 한 번 돌려 결과를 적으십시오. 다른 담당 몫 실패는 그대로 적기만).
지적(JSON): ${JSON.stringify(byModule[m])}
고친 것마다 고치기 전 실패·고친 뒤 통과를 보이는 회귀 시험을 더하십시오. 계측값은 바꾸지 않습니다.
`, { label: 'fix:' + m, phase: 'Fix', schema: IMPL_SCHEMA })))

phase('Confirm')
const confirm = await agent(`
당신은 최종 확인 담당입니다. 저장소 파일은 고치지 마십시오.
${COMMON}
1. 전체 시험: cd ${ROOT} && ${PY} -m pytest -q -p no:cacheprovider -rfEx, ${PY11} 같은 명령. 끝줄과 실패·xfail 목록을 적습니다.
2. 아래 지적마다 지금 상태를 다시 재현해 판정합니다(fixed_confirmed / still_reproduces / not_applicable). 사용자 결정 사항도 지금 어떻게 동작하는지 적습니다.
지적: ${JSON.stringify(allFindings)}
재수정 보고: ${JSON.stringify(fixes.filter(Boolean).map(f => ({ module: f.module, handled: f.handled, files: f.files_changed })))}
3. 값 불변을 짧게 다시 봅니다: ${HEAD} 판과 지금 판에서 합성 장면 40개 × 축척 3가지(없음·600·300) × 표본색/자동의 analyze_image rows·labels·ratios·colors 가 같은지.
4. DESIGN 8장 자동 점검(tests/unit/test_design_rules.py)이 통과하는지, 그리고 저장소의 plantimg·tools 에 노랑·주황 그림 색이 남아 있지 않은지 grep 으로 확인합니다.
5. 도구 기본 시범을 ${SCR}/confirm_design/ 로 돌리고 현미 QA 그림 한 장의 일부를 2배로 키워 Read 로 보고 한 줄 평을 적습니다.
`, { label: 'confirm', phase: 'Confirm', schema: {
  type: 'object',
  properties: {
    pytest_313: { type: 'string' }, pytest_311: { type: 'string' },
    per_finding: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, status: { type: 'string' }, evidence: { type: 'string' } }, required: ['id', 'status', 'evidence'] } },
    invariance: { type: 'string' }, design_check: { type: 'string' }, visual: { type: 'string' },
    not_verified: { type: 'array', items: { type: 'string' } },
  },
  required: ['pytest_313', 'pytest_311', 'per_finding', 'invariance', 'design_check', 'visual', 'not_verified'] } })

return { core, qa, tool, verify: { design: vDesign, regress: vRegress }, fixes, confirm }
