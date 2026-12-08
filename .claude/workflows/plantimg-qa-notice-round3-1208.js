export const meta = {
  name: 'plantimg-qa-notice-round3-1208',
  description: 'QA 그림 주의·범주 이름을 사진 아래 여백으로(기본), 번호 알약 겹침 없애기, 문구 한 문장 한 뜻, 색 값 한 파일, 도구 --dpi·범례, 독립 검증·재수정(최대 2회)·3.11/3.13 확인',
  phases: [
    { title: 'Implement', detail: 'QA 그림(여백·알약 배치) / 코어 문구·색 상수·자동 점검(병렬)' },
    { title: 'Tool', detail: 'tools/phase3_qa.py 여백 사용·범례·--dpi, 시범 그림 확인' },
    { title: 'Verify', detail: '디자인·눈 확인(빽빽한 장면 포함) / 값 불변·약속·성능·판별력' },
    { title: 'Fix', detail: '재현되는 문제만 모듈별 재수정' },
    { title: 'Confirm', detail: '3.13·3.11 전체 시험, 지적별 재확인, 새 문제 찾기' },
  ],
}

const A = args || {}
const ROOT = A.root, SCR = A.scratch, HEAD = A.head, OLD = A.old
const PY = ROOT + '/.venv/bin/python', PY11 = SCR + '/venv311/bin/python'

const COMMON = `
공통 조건(반드시 지킴):
- 저장소: ${ROOT}. 기준 커밋: ${HEAD}(지금 커밋. 회귀 비교용. git archive ${HEAD} 로 ${SCR}/<당신 폴더>/base 에 꺼내 비교). 디자인 이전 판은 ${OLD}(번호 겹침 등 그림 회귀 비교용).
- Python 3.13: ${PY}, Python 3.11: ${PY11}. 둘 다 같은 고정 판(numpy 2.4.6, opencv-python-headless 5.1.0.95, Pillow 13.0.0 등). 패키지를 새로 설치하지 마십시오.
- 디자인 기준: ${ROOT}/docs/DESIGN.md 를 처음부터 끝까지 읽고 따르십시오(1장 원칙 '흑백이 기본·상자보다 여백', 2.1 색 값은 토큰 파일과 그림용 색 상수 파일 하나에만, 2.2 주의는 '주의' 글자 라벨 + 이유 한 줄·노랑·주황 금지, 2.4 사진 위 표시, 3장 Pretendard·11 px 미만 금지, 6장 '주의', 7장 문구(존댓말, 한 문장에 한 뜻, 오류는 무엇이 안 됐는지 + 어떻게 하면 되는지, 느낌표·이모지 금지), 8장 자동 점검).
- 사용자 결정 기록: ${ROOT}/docs/DECISIONS.md(읽기만. 주 세션이 고칩니다).
- 원본 백업: 저장소 파일을 고치기 전에 ${SCR}/backup/round3_1208/ 아래에 저장소 경로 그대로 원래 파일을 복사해 두십시오(cp -n, 이미 있으면 덮어쓰지 말 것).
- tests/fixtures, tests/golden, samples 폴더는 만들지도 고치지도 마십시오. docs/DESIGN.md, CLAUDE.md, docs/DECISIONS.md, 00_README_작업요약.md 도 고치지 마십시오.
- 기존 기능은 지우지 않습니다. 공개 함수의 서명과 공개 이름은 그대로 두고, 새 것은 더합니다(새 키워드 인자는 끝에 기본값과 함께).
- 계측값(analyze_image 의 rows, labels, ratios, colors, excluded, counts, objects 의 값·flags)은 한 비트도 바꾸지 않습니다.
- 영상은 plantimg.api.read_image / write_image 로만 읽고 씁니다. CSV 는 utf-8-sig.
- 주석·독스트링·화면 문구·경고 문구는 한국어 존댓말. 콘솔에 나갈 수 있는 글은 cp949 로 인코딩되는 글자만.
- 인터넷 없이 돌아가야 합니다. 글꼴은 ${ROOT}/plantimg/fonts/ 의 Pretendard(400·600)만, Pillow 배치 엔진은 ImageFont.Layout.BASIC.
- 임시 파일·스크립트·그림은 ${SCR} 아래 자기 이름 폴더에 둡니다. 저장소의 results/ 에 쓰지 마십시오.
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

const FINDING = { type: 'object', properties: {
  id: { type: 'string' },
  module: { type: 'string', enum: ['core', 'qa', 'tool'] },
  severity: { type: 'string', enum: ['bug', 'design_violation', 'decision_for_user', 'note'] },
  title: { type: 'string' }, repro: { type: 'string' }, observed: { type: 'string' },
  expected: { type: 'string' }, suggested_fix: { type: 'string' } },
  required: ['id', 'module', 'severity', 'title', 'repro', 'observed', 'expected', 'suggested_fix'] }

const REVIEW_SCHEMA = {
  type: 'object',
  properties: {
    reviewer: { type: 'string' },
    checks_run: { type: 'array', items: { type: 'string' } },
    findings: { type: 'array', items: FINDING },
    regressions_vs_before: { type: 'string' },
    not_verified: { type: 'array', items: { type: 'string' } },
  },
  required: ['reviewer', 'checks_run', 'findings', 'regressions_vs_before', 'not_verified'],
}

const QA_TASK = `
당신은 QA 그림(plantimg/qa.py) 담당입니다. 지난 검증에서 남은 그림 문제를 고칩니다.
${COMMON}
지금 상태(커밋 ${HEAD}): draw_qa 는 '주의' 줄과 범주 이름 줄을 사진 왼쪽 위의 검정 60 % 둥근 상자에 그립니다. 상자와 겹치는 번호 알약은 _place_labels/_away_from_box 로 상자 밖으로 옮깁니다. 작은 물체의 알약은 _number_pill_rect 로 줄이거나 물체 밖 옆에 둡니다(PILL_MAX_COVER 0.5, SUSPECT_MAX_COVER 0.25).
남은 문제(최종 확인 담당이 재현함):
- NEW-1(bug): 물체가 빽빽한 장면에서 상자를 피해 옮긴 번호 알약이 다른 알약 위에 놓여 글자가 겹칩니다. 잉크가 겹치는 알약 쌍 수(상자 없을 때 → 상자 있을 때): 7016×4960 낟알 682개 0 → 28(주의 1줄), 0 → 42(주의 3줄); 4000×6000 1380개 0 → 81; 3508×2480 368개 0 → 3. 옮긴 알약은 상자 아래 한 줄에 몰려 어느 물체 것인지 알기 어렵습니다. 원인: _away_from_box 의 후보 18자리가 모두 막히면 다른 알약과 겹치는 자리(fallback)를 고름. 재현 스크립트: ${SCR}/confirm_design/scripts/c_dense.py, 그림 ${SCR}/confirm_design/out/dense_7016_crop.png.
- V-04/QA-1 잔여: 상자 밑의 물체 자체는 60 % 검정에 덮여 분할 결과를 볼 수 없고 상자 글자와 겹칩니다(QA 그림의 목적은 분리·분할 결과를 눈으로 확인하는 것).
- NEW-3(minor): 작은 영상에서 접은 줄('외 N건', '외 N개 범주는 칠하지 않았습니다')이 말없이 빠집니다(300×450 주의 3 + 범주 2 → hidden=2 인데 접은 줄 없음; 60×200, 112×400, 120×120 은 범주를 안 칠하면서 접은 줄도 없음; 200×60 은 상자를 아예 안 그림).
- OPINION-A: 작은 영상에서 split_suspect 줄('번호 옆 ?' 설명)이 접혀 그림만 보고는 '?' 뜻을 알 수 없음.

주 세션의 결정(이대로 구현):
1. 새 키워드 인자 draw_qa(..., notice_area='below'). 값 'below'(새 기본) 와 'overlay'(지금의 왼쪽 위 상자, 그대로 남김). 다른 값은 ValueError.
   - 'below': '주의' 줄과 범주 이름 줄을 사진 아래에 덧붙인 흰 여백(DESIGN 1장 '흑백이 기본·상자보다 여백', 2.1 토큰 --bg 흰색, 글자 --text, 나눔선이 필요하면 --separator 1 단위)에 씁니다. 돌려주는 배열은 (H + 여백 높이, W, 3)이고 위쪽 H 행은 사진 좌표 그대로입니다(그래서 위가 아니라 아래). 쓸 줄이 없으면(주의 없음·범주 칠하지 않음) 여백을 붙이지 않아 지금처럼 (H, W, 3)입니다. 색은 plantimg.colors 의 토큰(BG, TEXT 등)만 씁니다.
   - 여백 글자: 줄마다 '주의'(600) + 이유(400), 범주는 '표본색 네모(흰 바탕 위에서도 보이게 얇은 검정/회색 테두리) + 이름'. 글자 크기는 영상 크기에 비례해 make_preview 기본 축소본에서도 읽히게 정하고(규칙과 근거를 독스트링에), 원본에서 11 px 미만은 쓰지 않습니다. 영상 너비를 넘는 줄은 단어/글자 사이에서 다음 줄로 넘깁니다(잘라 버리지 않음). 줄 수는 여유 있게(예: 주의는 모두, 범주는 모두; 아주 많을 때만 상한을 두고 '외 N건'/'외 N개 범주는 칠하지 않았습니다' 로 접되, 접은 줄은 반드시 보이게). 'below' 에서는 split_suspect 줄이 접히지 않게 하십시오(OPINION-A).
   - 'below' 에서는 상자가 사진을 가리지 않으므로 알약을 상자 때문에 옮기지 않습니다.
2. 번호 알약 배치(두 모드 공통, NEW-1): 어떤 두 알약(번호·'!'·'?'·뺀 물체 '테두리'/'작음')도 글자 잉크가 겹치지 않게 하십시오. 작은 물체를 위해 물체 밖에 둘 때와 'overlay' 에서 상자를 피해 옮길 때 모두, 다른 알약·상자 글자와 겹치지 않는 자리를 넓혀 가며 찾고(점유 격자 등으로 빠르게), 옮긴 알약이 어느 물체 것인지 알 수 있게 하십시오(물체에서 가까운 거리 상한, 또는 흰·검 1 단위 짧은 지시선 — 택하고 근거를 적으십시오). 끝까지 빈자리가 없으면 물체 안 원래 자리에 11 px 로 두는 등 '겹치지 않음'을 우선하는 규칙을 정하십시오. 'overlay' 의 NEW-3 도 고치십시오: 숨긴 줄이 있으면 접은 줄이 반드시 보이게(마지막 보이는 줄을 접은 줄로 바꾸는 식), 상자를 못 그리면 그 사실을 함수가 돌려주는 정보나 독스트링에 분명히.
3. 시험(약하게 만들지 말 것, 고치기 전 코드에서 실패함을 확인): 
   - 'below' 모드의 모양·위쪽 H 행이 사진 표시와 같음(여백 말고는 'overlay' 없이 그린 그림과 같은 픽셀)·여백 바탕이 흰색·글자 11 px 이상·줄 넘김·split_suspect 줄이 접히지 않음·범주 이름 줄이 칠한 범주마다 있음·주의 없고 범주 없으면 모양 (H, W, 3).
   - 빽빽한 장면(위 4가지 크기·개수를 따로 짠 합성 장면)에서 두 모드 모두 잉크가 겹치는 알약 쌍 0, 상자 글자와 겹치는 알약 0. 오래 걸리면 시험에는 작은 판(예: 1600×1100 330개, 3508×2480 368개)을 넣고 큰 판은 evidence 로.
   - 'overlay' 의 NEW-3 경우들.
   - 기존 시험(tests/unit/test_qa_draw.py, test_qa_banner.py 의 그리기 부분, test_qa_banner_overflow.py, test_qa_suspect.py, test_qa_text_halo.py, test_qa_preview.py, test_qa_design.py)이 상자 위치를 단언하는 곳은 notice_area='overlay' 를 명시해 그대로 지키고, 기본값('below')을 확인하는 시험을 더하십시오.
   - tools/phase3_qa.py, tests/unit/test_qa_tool*.py, test_qa_banner.py 의 도구 부분은 나중 담당 몫이라 건드리지 마십시오(기본값이 바뀌어 깨지면 그대로 두고 contract 에 적으십시오).
   다른 담당이 동시에 plantimg/pipeline.py, plantimg/colors.py, tests/unit/test_pipeline_*.py, tests/unit/test_design_rules.py, tests/integration 을 고칩니다. 그 파일은 건드리지 말고 작업 중에는 자기 시험만 돌리십시오. colors.py 에 필요한 토큰이 없으면 고치지 말고 contract 에 적으십시오(BG·TEXT·SEPARATOR 등 2.1 토큰은 이미 있음).
4. 성능: 9900×14000·물체 약 850개 합성 장면에서 draw_qa(두 모드) 시간·최대 RSS 를 ${HEAD} 판과 번갈아 두 번씩 재십시오. 예산: ${OLD} 판 대비 시간 1.6배 이하, RSS 증가가 ${OLD} 판보다 +300 MB 이하.
5. 눈으로 확인: 검정·흰·파랑 바탕, 낟알·잎, 분리·가장자리·의심·뺀 물체·범주 3개·한글 주의 3줄, 빽빽한 7016×4960 장면, 작은 200×300, make_preview 축소본을 두 모드로 그려 ${SCR}/qa_round3/ 에 저장하고, 일부를 잘라 2배로 키운 그림을 Read 도구로 직접 보십시오. 무엇을 봤는지 evidence 에 적으십시오.
6. 모듈·draw_qa 독스트링에 새 동작(notice_area, 여백 규칙, 알약 배치 규칙)을 적으십시오.
contract 에는 draw_qa 의 새 동작(돌려주는 모양, 여백 높이를 아는 방법 — 필요하면 새 공개 함수, 예: notice_height(shape, banner, category_names...) — , 알약 배치 규칙)과 도구 담당이 알아야 할 것을 정확히 적으십시오.
`

const CORE_TASK = `
당신은 코어 문구(plantimg/pipeline.py) + 색 상수 파일(plantimg/colors.py) + 디자인 자동 점검 시험(tests/unit/test_design_rules.py) 담당입니다. 계측 로직은 건드리지 않습니다.
${COMMON}
고칠 것(지난 검증·최종 확인에서 재현됨):
1. CORE-3(DESIGN 7장 '한 문장에 한 뜻'): edge_midtone_category message 첫 문장 "배경과 'A' 사이의 중간색이 'B'로 분류되어, 테두리가 흐리면 'B' 면적이 실제보다 커질 수 있습니다." 는 두 뜻(분류 사실, 면적 영향)입니다. 한 문장에 한 뜻이 되게 나누십시오. 근거 숫자 문장(이 사진에서는 …)은 남깁니다. advice 의 '예를 들 수 없는' 갈래 "이 표본색 조합은 X·Y 배경에서도 흐린 테두리 경고가 나오므로, QA 그림에서 … 확인해 주십시오." 도 둘로 나누십시오. 그래서 문장 수 상한은 message 3, advice 3 으로 바꾸고(지금 시험의 '두 문장 이하' 단언도 함께, 약하게가 아니라 '한 문장에 한 뜻'을 대신 확인하는 단언을 더해서 — 예: 쉼표로 이은 '~되어,'·'~므로,'·'~하고,' 꼴 연결이 없음), split_suspect·no_scale 문구도 같은 눈으로 점검하십시오.
   no_scale advice 'dpi나 자로 축척을 정하면 mm 단위로 냅니다.' 는 할 일을 시키는 꼴이 아닙니다. DESIGN 7장 예("축척이 없어 mm로 바꿀 수 없습니다. 도구 막대의 축척에 dpi를 입력해 주세요.")처럼 할 일로 바꾸십시오(이 함수는 화면·도구 어디서나 쓰이므로 특정 화면 자리 이름은 넣지 말고, 예: '사진의 dpi를 입력하거나 자로 축척을 정해 주십시오.'). banner 는 그대로 둡니다(NO_SCALE_BANNER 값 변경 금지).
2. V-11: 범주 이름이 느낌표뿐이거나 정리 후 비면 banner/message 에 빈 따옴표('')가 나옵니다. _display_name 결과가 비거나 빈칸뿐이면 '범주 N'(N 은 화면·결과표에서 쓰는 범주 번호 규칙과 맞추고 근거를 적음)으로 쓰십시오. details 의 원래 이름은 그대로.
3. V-09: 시험이 edge_midtone details 의 예전 키 14개(category, category_index, pairs, mix_steps, mix_models, band_px, category_px_in_objects, category_px_in_band, category_band_share_pct, category_px_in_band_near_from, object_px, object_px_in_band, object_band_share_pct, band_definition)를 모두 확인하지 않습니다('band_px' 줄을 지운 변이가 전체 시험을 통과). 모든 키와 고정 장면의 기대값을 확인하는 시험을 더하십시오.
4. 색 값 한 파일(DESIGN 2.1·8장): pipeline.py 의 BACKDROP_EXAMPLES 에 색 튜플((40,80,200) 등)이 있습니다. 그리는 색은 아니지만 '색 값은 그림용 색 상수 파일 하나에만' 규칙에 따라 plantimg/colors.py 로 옮기십시오(예: BACKDROP_EXAMPLE_COLORS, 독스트링에 '판정용 가상 배경 표본색이고 그리는 색이 아님' 명시, __all__ 에 더함). pipeline.BACKDROP_EXAMPLES 이름은 남기고(값은 colors 에서 가져옴) pipeline.__all__ 에 넣으십시오(지난 보고가 '공개 상수'라 했으나 __all__ 에 없었음). colors.py 의 기존 값은 바꾸지 마십시오(다른 담당 qa.py 가 씀).
5. QA-7(자동 점검 빈틈): tests/unit/test_design_rules.py 가 다음 위반을 놓칩니다: CSS/HTML/QSS/SVG/JS 의 대문자 'RGB(' 'RGBA(' 'HSL(' 'HSLA(', '#RGB'(3자리)·'#RRGGBBAA'(8자리), .py 의 0xRRGGBB 정수(6자리 16진 리터럴), .qss·.svg 확장자, conic-gradient, plantimg/ 의 다른 모듈(qa.py 말고)에 넣은 0~255 정수 3·4개 튜플·리스트 색. 모두 잡게 넓히되 지금 저장소(다른 담당이 고친 뒤 포함)에서 거짓 양성 0 이어야 합니다. .py 파일의 '#' 3자리는 주석과 헷갈리므로 문자열 리터럴 안만(tokenize) 보는 식으로 정하십시오. 튜플 검사 대상은 plantimg/*.py(colors.py 제외)이고, 색이 아닌 정수 튜플(모양·커널 등)과 구분하는 규칙을 정해 독스트링에 적으십시오(필요하면 줄 끝 표시 주석 '# 색 아님' 같은 명시적 예외 장치, 단 지금 저장소에 남용 금지). 각 위반을 넣은 임시 사본으로 판별력을 확인하십시오(지난 검증의 ${SCR}/verify_design/mutate.sh, ${SCR}/confirm_design/scripts/mut_design.sh 참고).
6. V-10(성능, 값 불변): _midtone_spans(와 배경 후보 확인 _backdrop_check) 결과는 표본·이름·배경 이름에만 달렸으므로, 같은 표본으로 여러 사진을 처리할 때 다시 계산하지 않게 내용 기반 키의 작은 캐시(크기 상한, 스레드 안전 고려)를 두십시오. 캐시 적중·미적중 결과가 같음을 시험하고, 표본 30×30·범주 5 장면에서 두 번째 호출 시간을 재십시오. 캐시가 결과 dict 를 공유해 바꿔지는 일이 없게(복사) 하십시오.
7. 시험: 바뀐 약속에 걸리는 단언을 새 약속으로 바꾸고, 새 약속을 확인하는 시험을 더하십시오. 그 시험이 ${HEAD} 판에서 실패하는지(판별력) 확인하십시오. 다른 담당이 동시에 plantimg/qa.py 와 tests/unit/test_qa_*.py 를 고칩니다. 그 파일은 건드리지 말고 작업 중에는 자기 시험만 돌리십시오. tools/phase3_qa.py 와 tests/unit/test_qa_tool*.py 는 나중 담당 몫입니다(advice 글이 바뀌어 거기 시험이 깨지면 그대로 두고 contract 에 적으십시오).
8. 값 불변: ${HEAD} 판과 새 판에서 합성 장면 수십 개로 analyze_image 의 rows·labels·ratios·colors·excluded·counts·objects(flags 포함)가 같고, warnings 의 code·level·banner 와 details(새 키 제외)가 같음을 확인하십시오.
contract 에는 최종 message/advice 형식(세 code 각각의 실제 예), 문장 수 상한, colors.py 에 더한 이름을 정확히 적으십시오.
`

phase('Implement')
const [qa, core] = await parallel([
  () => agent(QA_TASK, { label: 'impl:qa-notice-pills', phase: 'Implement', schema: IMPL_SCHEMA }),
  () => agent(CORE_TASK, { label: 'impl:core-text-colors', phase: 'Implement', schema: IMPL_SCHEMA }),
])
log('구현 두 갈래 끝: qa=' + (qa ? qa.handled.length : 'null') + ', core=' + (core ? core.handled.length : 'null'))

phase('Tool')
const TOOL_TASK = `
당신은 tools/phase3_qa.py(사진별 QA 그림·표 도구) 담당입니다. 앞 단계에서 QA 그림과 코어 문구가 바뀌었습니다.
${COMMON}
QA 그림 담당 보고(약속): ${JSON.stringify(qa ? { contract: qa.contract, files: qa.files_changed, decisions: qa.decisions } : 'QA 담당 결과 없음(실패). 저장소의 현재 qa.py 를 직접 읽으십시오.')}
코어 담당 보고(약속): ${JSON.stringify(core ? { contract: core.contract, files: core.files_changed, decisions: core.decisions } : '코어 담당 결과 없음(실패). 저장소의 현재 pipeline.py 를 직접 읽으십시오.')}

할 일:
1. QA 그림을 새 기본(notice_area='below', 사진 아래 흰 여백)으로 그리게 하십시오(명시적으로 넘기는 편이 좋습니다). 범례·모듈 독스트링의 '왼쪽 위 상자' 설명을 '사진 아래 여백' 으로, '흰 실선(양쪽에 검은 선)'(17행·746행 근처, NEW-2)을 '흰 실선(바깥에 검은 선)' 으로 고치고, 작은 물체의 번호 알약이 물체 옆에 놓일 수 있다는 것과 그 표시(지시선 등, QA 담당 약속대로)를 범례에 한 줄로 적으십시오.
2. CORE-3 의 도구 쪽: 지금 도구에는 dpi 를 줄 방법이 없어 '축척 없음' 권고를 따를 수 없습니다. --dpi 선택지를 더하십시오. 뜻: 값을 주면 모든 사진에 그 dpi 로 mm_per_px = 25.4/dpi 를 씁니다(사진 파일의 dpi 보다 우선. 스캐너가 72·96 dpi 를 잘못 적는 경우가 있어서). 파일 dpi 가 있고 값이 다르면 진행 줄에 둘 다 적습니다. 0 이하·숫자 아님은 할 일을 적은 오류로 멈춥니다. 어떤 dpi 를 썼는지(파일/사용자/없음)는 분석 조건 기록 자리(이미 있는 conditions 의 scale 기록이나 도구 표의 기존 열)에 남기고, 결과 수치 열을 새로 만들지는 마십시오. no_scale 경고가 나온 사진의 권고 줄 다음에 이 도구에서 할 일을 한 줄 덧붙이십시오(예: '이 도구에서는 --dpi 600 처럼 dpi를 주면 mm 단위로 냅니다.'). --help 에 설명을 넣으십시오.
3. 시험: tests/unit/test_qa_tool.py, test_qa_tool_warnings.py, test_qa_banner.py(도구 부분)를 새 약속(여백, 바뀐 advice 글)에 맞추고(약하게 만들지 말 것), --dpi(우선순위, 다름 알림, 잘못된 값, 기록), 여백 그림(위쪽 H 행 = 사진 표시, 아래 여백에 '주의' 줄) 시험을 더하십시오. 고치기 전 도구에서 실패함을 확인하십시오.
4. 전체 시험을 두 환경에서 돌립니다: cd ${ROOT} && ${PY} -m pytest -q -p no:cacheprovider, 그리고 ${PY11} 같은 명령. 실패가 있으면 원인을 보고, 시험이 옛 약속을 단언하는 것이면 고쳐도 됩니다. plantimg/pipeline.py·qa.py 의 동작을 바꿔야 하는 실패라면 고치지 말고 not_verified 와 decisions 에 적으십시오.
5. 시범: make_demo_inputs 로 합성 입력을 ${SCR}/tool_round3/input 에 만들고(저장소 results/ 에 쓰지 말 것), PYTHONIOENCODING=cp949:strict 로 돌려 ${SCR}/tool_round3/QA 에 출력하고, dpi 없는 사본(+ --dpi 600 으로 다시)도 돌리십시오. 현미·잎·줄기·dpi 없는 사본의 QA 그림을 Read 도구로 직접 보고(일부 2배 확대), 여백·범례 문구가 맞는지 evidence 에 적으십시오.
`
const tool = await agent(TOOL_TASK, { label: 'impl:tool', phase: 'Tool', schema: IMPL_SCHEMA })

phase('Verify')
const SUMMARY = JSON.stringify({
  qa: qa ? { contract: qa.contract, files: qa.files_changed, decisions: qa.decisions, not_verified: qa.not_verified } : null,
  core: core ? { contract: core.contract, files: core.files_changed, decisions: core.decisions, not_verified: core.not_verified } : null,
  tool: tool ? { contract: tool.contract, files: tool.files_changed, decisions: tool.decisions, not_verified: tool.not_verified, tests: tool.test_output_tail } : null,
})
const VERIFY_COMMON = `
${COMMON}
당신은 독립 검증자입니다. 저장소 파일은 하나도 고치지 마십시오(읽기 전용. 시작과 끝에 plantimg/*.py, tools/*.py, tests/**/*.py 의 sha256 을 비교해 바뀌지 않았음을 적으십시오). 스크립트와 그림은 ${SCR}/<당신 폴더>/ 에 둡니다.
구현 담당들의 보고(믿지 말고 확인할 대상): ${SUMMARY}
지적은 재현 명령과 관찰값이 있는 것만 적습니다. 사용자가 정할 일은 severity 'decision_for_user', 고칠 문제는 'bug'(동작·약속 위반) 또는 'design_violation'(DESIGN.md 위반)으로. module 은 core(pipeline.py/api.py/colors.py 의 판정용 이름/test_design_rules), qa(qa.py/colors.py 의 그림 색), tool(tools/phase3_qa.py) 중 하나입니다.
이미 사용자 결정 대기로 기록된 것은 다시 지적하지 마십시오: 선 굵기를 화면 크기에 비례(QA-6), conditions['warnings'] 가 분석조건 기록에 남음(CORE-2/V-07), 도구 CSV '이상해 보이는 점'(V-06), alpha 기본값 1.0·서명 기본값 변경(V-08/해석-2), 분리 의심 '?'(해석-1), 심복백 근거 0 경고(V-D1-01), 최소 면적 숫자(D4).
`
const [vDesign, vRegress] = await parallel([
  () => agent(VERIFY_COMMON + `
검증 관점: 디자인 준수와 눈 확인.
1. docs/DESIGN.md 를 직접 읽고, QA 그림을 직접 만들어 봅니다: 배경 4색 × 물체(노란 낟알·녹색 잎·갈색 낟알) × 분리·가장자리·의심·뺀 물체 × 범주 0·1·3개(긴 이름, 한자 이름 포함) × 주의 0·1·3·5줄 × 크기(200×300, 2000×3000, 9900×14000 의 make_preview) × notice_area 두 모드. 그리고 빽빽한 장면(7016×4960 낟알 약 680개, 4000×6000 약 1380개, 3508×2480 약 370개, 1600×1100 약 330개)을 직접 짠 생성기로 만듭니다.
2. 픽셀로 셉니다: 잉크가 겹치는 알약 쌍 수(두 모드, 상자/여백 있음·없음), 상자 글자와 겹치는 알약, 물체가 알약에 가려지는 비율의 분포, 옮긴 알약과 그 물체의 거리(또는 지시선 유무), 여백 바탕·글자 색이 토큰 값인지, 노랑·주황 픽셀, 글자 크기(11 px 이상, 축소본에서 읽히는지), 위쪽 H 행이 사진 표시와 같은지.
3. 원본 일부를 2~3배 키운 그림과 축소본을 Read 도구로 직접 보고, DESIGN 1장(흑백이 기본, 상자보다 여백, 색만으로 전하지 않음), 2.2, 2.4, 3장, 7장(여백·범례 문구)에 맞는지, 어느 번호가 어느 물체 것인지 알 수 있는지 판정합니다. ${OLD} 판·${HEAD} 판 그림과 나란히 견주어 나아졌는지·나빠졌는지 적으십시오.
4. 경고 문구(message·advice·banner)와 도구 범례·--help 가 DESIGN 7장(존댓말, 한 문장에 한 뜻, 오류는 무엇이 안 됐는지 + 할 일, 느낌표·이모지 없음)에 맞는지, 사실과 맞는지 봅니다.
5. tests/unit/test_design_rules.py 가 위반(대문자 RGB(, #FC0, #RRGGBBAA, 0xFFC800, .qss/.svg, conic-gradient, 다른 모듈의 색 튜플)을 실제로 잡는지 임시 사본으로 확인하고, 거짓 양성이 없는지 봅니다.
`, { label: 'verify:design-visual', phase: 'Verify', schema: REVIEW_SCHEMA }),
  () => agent(VERIFY_COMMON + `
검증 관점: 값 불변·약속·성능·판별력.
1. 값 불변: ${HEAD} 판(git archive)과 지금 판에서 구현과 독립으로 짠 합성 장면 생성기(배경 여러 색, 낟알·잎·줄기, 맞닿은 쌍·세 알, 빽빽한 더미, 잡티, 번짐·잡음, 축척 없음/300/600/1200 dpi, 표본색·자동, 배경 범주 둘)로 analyze_image 의 rows·labels·ratios·colors·excluded·counts·objects 가 완전히 같은지 300장면 이상 확인합니다. warnings 는 code·level·banner·순서가 같고 details 의 예전 키 값이 같은지 봅니다. 같은 표본으로 사진 여러 장을 연달아 처리할 때(캐시 적중) 결과가 캐시 없이 처리한 것과 같은지, 캐시가 돌려준 dict 를 바꿔도 다음 결과가 오염되지 않는지 봅니다.
2. 경고 약속: banner 40자·cp949·느낌표 없음·'주의' 접두 없음, 순서, message·advice 문장 수 상한과 '한 문장에 한 뜻'(쉼표로 이은 이유+결과 꼴 없음), 이름이 빈 범주의 '범주 N', backdrop 예시 색이 실제로 경고를 없애는지.
3. draw_qa 약속: notice_area 두 모드의 모양·위쪽 H 행 동일·여백 없음 조건·잘못된 값 ValueError·입력 불변; 알약 잉크 겹침 0(빽빽한 장면 포함); 'overlay' 의 접은 줄이 숨긴 줄이 있을 때 반드시 보임. make_preview 가 여백 붙은 그림에서도 동작.
4. 도구: cp949:strict 콘솔·한글·빈칸 경로로 기본 시범과 dpi 없는 사본, --dpi 600(파일 dpi 없음·있음·다름), 잘못된 --dpi(0, -1, 'abc')를 돌려 종료 코드·출력·CSV(utf-8-sig, 경고 없음)·QA 그림 모양을 봅니다. --dpi 로 바꾼 mm 값이 25.4/dpi 와 맞는지 계산으로 확인합니다.
5. 성능: 9900×14000(물체 약 850개)에서 draw_qa 두 모드 시간·최대 RSS 를 ${OLD} 판·${HEAD} 판과 번갈아 두 번씩(예산: ${OLD} 판 대비 1.6배 이하, RSS +300 MB 이하). analyze_image 시간(캐시 적중·미적중)도 잽니다.
6. 판별력: 새로 생기거나 바뀐 시험들을 ${HEAD} 판 코드(모듈별로 하나씩 되돌린 혼합 사본)에 돌려 새 약속을 실제로 잡는지, 약속 하나만 어긴 변이 사본 20개 이상으로 잡는 비율을 봅니다.
7. 전체 시험: ${PY} -m pytest -q -p no:cacheprovider 와 ${PY11} 같은 명령의 끝줄.
`, { label: 'verify:values-contract', phase: 'Verify', schema: REVIEW_SCHEMA }),
])

const FILES = {
  core: 'plantimg/pipeline.py, plantimg/api.py, plantimg/colors.py(판정용 이름 부분만), tests/unit/test_pipeline_*.py, tests/unit/test_api.py, tests/unit/test_design_rules.py, tests/integration/*',
  qa: 'plantimg/qa.py, plantimg/colors.py(그림 색 부분만), tests/unit/test_qa_draw.py, test_qa_banner.py(그리기 부분), test_qa_banner_overflow.py, test_qa_suspect.py, test_qa_text_halo.py, test_qa_preview.py, test_qa_design.py 와 새 test_qa_*.py(도구 시험 제외)',
  tool: 'tools/phase3_qa.py, tests/unit/test_qa_tool.py, test_qa_tool_warnings.py, test_qa_banner.py(도구 부분)',
}

const CONFIRM_SCHEMA = {
  type: 'object',
  properties: {
    pytest_313: { type: 'string' }, pytest_311: { type: 'string' },
    per_finding: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, status: { type: 'string' }, evidence: { type: 'string' } }, required: ['id', 'status', 'evidence'] } },
    new_findings: { type: 'array', items: FINDING },
    invariance: { type: 'string' }, design_check: { type: 'string' }, visual: { type: 'string' },
    not_verified: { type: 'array', items: { type: 'string' } },
  },
  required: ['pytest_313', 'pytest_311', 'per_finding', 'new_findings', 'invariance', 'design_check', 'visual', 'not_verified'] }

let pending = [vDesign, vRegress].filter(Boolean).flatMap(r => r.findings)
const allFindings = pending.slice()
log('검증 지적 ' + pending.length + '건, 고칠 것 ' + pending.filter(f => f.severity === 'bug' || f.severity === 'design_violation').length + '건')

const rounds = []
let confirm = null
for (let round = 1; round <= 2; round++) {
  const actionable = pending.filter(f => f.severity === 'bug' || f.severity === 'design_violation')
  let fixes = []
  if (actionable.length) {
    const byModule = {}
    for (const f of actionable) { (byModule[f.module] = byModule[f.module] || []).push(f) }
    const mods = Object.keys(byModule)
    fixes = await parallel(mods.map(m => () => agent(`
당신은 ${m} 모듈 재수정 담당입니다(${round}회차). 독립 검증에서 나온 아래 지적을 먼저 재현하고, 재현되는 것만 고치십시오. 재현되지 않으면 status 'not_reproduced' 로 근거와 함께 적으십시오. 사용자 결정 사항으로 보이면 고치지 말고 status 'decision_for_user' 로 이유를 적으십시오.
${COMMON}
고칠 수 있는 파일: ${FILES[m]}. 다른 모듈의 파일은 고치지 마십시오(다른 담당이 동시에 고칩니다. 작업 중에는 자기 시험만 돌리고, 끝에 전체 시험을 두 환경에서 한 번 돌려 결과를 적으십시오. 다른 담당 몫 실패는 그대로 적기만).
지적(JSON): ${JSON.stringify(byModule[m])}
고친 것마다 고치기 전 실패·고친 뒤 통과를 보이는 회귀 시험을 더하십시오. 계측값은 바꾸지 않습니다.
`, { label: 'fix' + round + ':' + m, phase: 'Fix', schema: IMPL_SCHEMA })))
  }
  confirm = await agent(`
당신은 최종 확인 담당입니다(${round}회차). 저장소 파일은 고치지 마십시오.
${COMMON}
1. 전체 시험: cd ${ROOT} && ${PY} -m pytest -q -p no:cacheprovider -rfEx, ${PY11} 같은 명령. 끝줄과 실패·xfail 목록을 적습니다.
2. 아래 지적마다 지금 상태를 다시 재현해 판정합니다(fixed_confirmed / still_reproduces / not_applicable / decision_for_user). 
지적: ${JSON.stringify(pending)}
재수정 보고: ${JSON.stringify(fixes.filter(Boolean).map(f => ({ module: f.module, handled: f.handled, files: f.files_changed, decisions: f.decisions })))}
3. 값 불변을 다시 봅니다: ${HEAD} 판과 지금 판에서 합성 장면 40개 × 축척 3가지(없음·600·300) × 표본색/자동 + 빽빽한 더미 장면 10개의 analyze_image rows·labels·ratios·colors·excluded·counts·objects 가 같은지.
4. DESIGN 8장 자동 점검(tests/unit/test_design_rules.py) 통과, plantimg·tools 에 노랑·주황 그림 색이 없는지 grep.
5. 도구 기본 시범을 ${SCR}/confirm_round3_${round}/ 로 돌리고(make_demo_inputs 로 입력도 그 아래에), 현미 QA 그림(여백 포함)과 빽빽한 7016×4960 장면 QA 그림 일부를 2배로 키워 Read 로 보고 한 줄 평을 적습니다. 번호끼리 겹치는지 픽셀로도 셉니다.
6. 이번 변경(사진 아래 여백, 알약 배치, 문구, --dpi, 색 상수 이동, 자동 점검 확대, 캐시)에서 새로 생긴 문제를 찾아 new_findings 에 적습니다(재현 명령·관찰값 필수, 사용자 결정 대기 항목은 제외).
`, { label: 'confirm' + round, phase: 'Confirm', schema: CONFIRM_SCHEMA })
  rounds.push({ round, fixes, confirm })
  if (!confirm) break
  const still = (confirm.per_finding || []).filter(p => p.status === 'still_reproduces').map(p => pending.find(f => f.id === p.id)).filter(Boolean)
  const fresh = (confirm.new_findings || [])
  pending = still.concat(fresh)
  allFindings.push(...fresh)
  const nextActionable = pending.filter(f => f.severity === 'bug' || f.severity === 'design_violation')
  log(round + '회차 확인: 남은 지적 ' + still.length + '건, 새 지적 ' + fresh.length + '건, 고칠 것 ' + nextActionable.length + '건')
  if (!nextActionable.length) break
  if (round === 2) log('2회차 뒤에도 고칠 것 ' + nextActionable.length + '건이 남았습니다. 주 세션이 판단합니다.')
}

return { qa, core, tool, verify: { design: vDesign, regress: vRegress }, rounds, remaining: pending }
