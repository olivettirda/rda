export const meta = {
  name: 'plantimg-holes-review-recs-phase4plan-1208',
  description: 'D4·V-D4-01을 ImageJ 1.54p 소스와 합성 실험으로 검토·판정, 추천안 항목(V-D1-01, QA-R3-3, QA-6, R3C-02, V-06) 구현·독립 검증, Phase 4 계획 초안·검토',
  phases: [
    { title: 'Review', detail: 'ImageJ 소스 확인 → 합성 장면 실험 → 판정' },
    { title: 'Implement', detail: '코어(V-D1-01) → QA·도구(QA-R3-3, QA-6, R3C-02, V-06)' },
    { title: 'Verify', detail: '독립 검증, 필요하면 한 번 고치고 확인' },
    { title: 'Plan4', detail: 'Phase 4 계획 초안과 검토' },
  ],
}

const A = args || {}
const ROOT = A.root, SCR = A.scratch, HEAD = A.head
const PY313 = A.py313, PY311 = A.py311
const IJ = A.ijsrc

const COMMON = `
작업 폴더: ${ROOT} (plantimg 저장소, git HEAD ${HEAD}). /home/user/rda 는 다른 저장소이니 읽지도 고치지도 마십시오. rda 의 CLAUDE.md·DMRT 디자인 규칙은 이 작업에 적용하지 않습니다(plantimg 은 docs/DESIGN.md 를 따릅니다).
파이썬: 3.13 = ${PY313}, 3.11 = ${PY311}. 시험: cd ${ROOT} && PYTHONDONTWRITEBYTECODE=1 <py> -m pytest -q -p no:cacheprovider
임시 파일은 ${SCR} 아래 자기 이름의 폴더에만 두십시오. git commit 은 하지 마십시오(주 세션이 합니다).
${ROOT}/CLAUDE.md 규칙을 지키십시오. 특히: tests/golden·tests/fixtures·samples 는 만들거나 고치지 않음, 기존 기능·함수·시험을 지우지 않음(지정된 부분만 고치거나 더함), 수치는 실행해서 확인(추정 금지, 못 한 것은 못 했다고 적음), 영상은 plantimg.api.read_image/write_image 로만, 화면 글은 한국어 존댓말, DESIGN.md 7장(한 문장 한 뜻, 무엇이 안 됐는지 + 할 일).
`

const REVIEW_SCHEMA = {
  type: 'object',
  properties: {
    findings: { type: 'array', items: { type: 'object', properties: {
      question: { type: 'string' }, answer: { type: 'string' }, evidence: { type: 'string' } },
      required: ['question', 'answer', 'evidence'] } },
    semantics_spec: { type: 'string' },
    not_verified: { type: 'array', items: { type: 'string' } },
  },
  required: ['findings', 'semantics_spec', 'not_verified'],
}

const EXP_SCHEMA = {
  type: 'object',
  properties: {
    scenarios: { type: 'array', items: { type: 'object', properties: {
      name: { type: 'string' }, dpi: { type: 'string' }, recipe: { type: 'string' },
      current: { type: 'string' }, option_na: { type: 'string' }, imagej_like: { type: 'string' },
      imagej_port_reference: { type: 'string' } },
      required: ['name', 'current', 'option_na', 'imagej_like'] } },
    repo_impact: { type: 'string' },
    scripts: { type: 'array', items: { type: 'string' } },
    not_verified: { type: 'array', items: { type: 'string' } },
  },
  required: ['scenarios', 'repo_impact', 'scripts', 'not_verified'],
}

const DECIDE_SCHEMA = {
  type: 'object',
  properties: {
    imagej_behavior_summary: { type: 'string' },
    d4_recommendation: { type: 'string' },
    d4_reasons: { type: 'array', items: { type: 'string' } },
    v_d4_01_recommendation: { type: 'string' },
    v_d4_01_rule_spec: { type: 'string' },
    expected_value_changes: { type: 'string' },
    risks: { type: 'array', items: { type: 'string' } },
    tests_to_add: { type: 'array', items: { type: 'string' } },
    questions_for_user: { type: 'array', items: { type: 'string' } },
  },
  required: ['imagej_behavior_summary', 'd4_recommendation', 'd4_reasons', 'v_d4_01_recommendation', 'v_d4_01_rule_spec', 'expected_value_changes', 'risks', 'tests_to_add', 'questions_for_user'],
}

const IMPL_SCHEMA = {
  type: 'object',
  properties: {
    handled: { type: 'array', items: { type: 'object', properties: {
      id: { type: 'string' }, status: { type: 'string' }, what_changed: { type: 'string' }, evidence: { type: 'string' } },
      required: ['id', 'status', 'what_changed', 'evidence'] } },
    files_changed: { type: 'array', items: { type: 'string' } },
    contract: { type: 'string' },
    test_output_tail: { type: 'string' },
    not_verified: { type: 'array', items: { type: 'string' } },
  },
  required: ['handled', 'files_changed', 'contract', 'test_output_tail', 'not_verified'],
}

const VERIFY_SCHEMA = {
  type: 'object',
  properties: {
    issues: { type: 'array', items: { type: 'object', properties: {
      id: { type: 'string' }, module: { type: 'string' }, severity: { type: 'string', enum: ['fix', 'note'] },
      title: { type: 'string' }, repro: { type: 'string' }, observed: { type: 'string' }, expected: { type: 'string' }, suggested_fix: { type: 'string' } },
      required: ['id', 'module', 'severity', 'title', 'repro', 'observed', 'expected'] } },
    checks_passed: { type: 'array', items: { type: 'string' } },
    suite: { type: 'string' },
  },
  required: ['issues', 'checks_passed', 'suite'],
}

const PLAN_SCHEMA = {
  type: 'object',
  properties: {
    plan_markdown: { type: 'string' },
    open_questions: { type: 'array', items: { type: 'string' } },
  },
  required: ['plan_markdown', 'open_questions'],
}

// ---------------- Branch 1: review ----------------
const reviewBranch = async () => {
  phase('Review')
  const r1 = await agent(`${COMMON}
과제(검토 1, 읽기만): ImageJ 1.54p 가 '구멍 안에 든 작은 물체'와 '최소 면적'을 어떻게 다루는지 소스로 정확히 확인하십시오. 소스: ${IJ} (ij/plugin/filter/ParticleAnalyzer.java, ij/plugin/filter/Binary.java 의 Fill Holes, ij/gui/Wand.java, ij/process/PolygonFiller 등). 코드는 고치지 않습니다.

배경(우리 쪽): plantimg/pipeline.py 의 separate_objects 는 (1) 최소 면적보다 작은 8-연결 조각을 먼저 지우고 (2) 분리 (3) 구멍(테두리와 4-연결로 이어지지 않은 배경 조각)에 8-이웃으로 맞닿은 물체 라벨이 하나뿐일 때만 그 라벨로 메우고 (4) 가장자리 제외 (5) 최소 면적 거르기를 합니다(모듈 설명 '기본 순서와 그 뜻'). 사용자 결정 D4 로 최소 면적 기본값이 mm² 기준(0.0896 mm² = 600 dpi 50 px, 300 dpi 12.5 px, 1200 dpi 200 px)이 되면서, 300 dpi 에서는 반사광 구멍 안 먼지 25 px 가 (1)에서 지워지지 않고 남아 구멍의 이웃 라벨이 둘이 되어 구멍이 메워지지 않습니다(낟알 4082 → 3826 px, −6.3 %, 먼지가 따로 물체가 됨). docs/DECISIONS.md 의 V-D4-01 을 읽으십시오. 우리 ImageJ 이식은 plantimg/measure.py 등에 있습니다(SPEC 4장).

답할 것(각각 소스 파일:줄과 짧은 인용으로 근거):
1) Analyze Particles 에서 'Include holes' 를 켰을 때: 바깥 물체 안 구멍 속에 든 작은 물체는 따로 측정되는가, 바깥 물체 넓이에 들어가는가? 처리 순서(래스터 스캔, Wand 로 바깥 윤곽, 채우기/지우기 fillColor 등)를 단계로 적으십시오.
2) 'Include holes' 를 끈 때 같은 장면의 결과(바깥 물체 넓이에 구멍·안쪽 물체 픽셀이 들어가는지, 안쪽 물체가 따로 측정되는지).
3) 크기 거르기(Size min~max)는 어느 시점에 무엇의 넓이로 판단하는가(Include holes 일 때 구멍 포함 넓이인가)? 거른 물체는 결과에서 빠지기만 하는가, 다른 물체에 영향을 주는가?
4) Process > Binary > Fill Holes 의 정의(어떤 배경을 메우는가, 4/8-연결)와, Fill Holes 뒤 Analyze Particles 를 했을 때 위 장면의 결과.
5) Size 기본값(대화상자 기본 0-Infinity 인지), 축척이 있을 때 단위(보정 단위인지, 'Pixel units' 체크).
6) Watershed 뒤 Analyze Particles(Include holes) 에서, 세 알이 둘러싼 틈(여러 물체 사이에 갇힌 배경)은 어떻게 되는가?
7) 줄기 단면처럼 고리 모양 물체 안에 다른 물체가 있을 때 Include holes 의 결과.
마지막으로 semantics_spec 에, 'ImageJ(Include holes) 와 같은 뜻'을 우리 라벨 영상에서 재현하는 규칙을 정확히 적으십시오(어떤 물체가 어떤 물체에 흡수되는지, 4/8-연결, 순서, 최소 면적 판단 대상). java 가 있으면 'java -version' 을 한 번 시도해도 되지만 막히면 우회하지 말고 소스로만 답하십시오.`, { label: 'review:imagej-source', phase: 'Review', schema: REVIEW_SCHEMA })

  const r2 = await agent(`${COMMON}
과제(검토 2, 실험): V-D4-01(구멍 안 작은 물체와 최소 면적 D4)의 선택지를 합성 장면에서 값으로 비교하십시오. 저장소 코드는 고치지 마십시오. 다른 담당이 같은 시간에 저장소를 고칠 수 있으니, 먼저 git -C ${ROOT} worktree add ${SCR}/holes_exp/wt ${HEAD} 로 HEAD 사본을 만들고 그 사본에서만 실험하십시오(끝나면 worktree 를 지우십시오: git -C ${ROOT} worktree remove --force ...).

앞 검토(ImageJ 소스)의 결과:
${JSON.stringify(r1)}

비교할 세 방식:
- current: 지금 separate_objects.
- option_na: (나) '구멍을 셀 때 구멍 안에 완전히 든 작은 물체는 빼고 센다'(=구멍의 이웃 라벨을 셀 때, 그 구멍 안에 완전히 갇힌 물체는 세지 않음. 그 구멍을 메우면 안쪽 물체는 어떻게 되는지도 명확히 정해서 구현).
- imagej_like: 위 semantics_spec 대로(Include holes 와 같은 뜻).
두 대안은 ${SCR}/holes_exp/ 의 시험용 함수로만 만들고(저장소 밖), separate_objects 를 감싸거나 복사해 쓰십시오.

장면(합성, 직접 만들고 스크립트를 남기십시오. 픽셀 수는 실행해서 센 값만):
a) 반사광 구멍이 있는 낟알(구멍 지름 여러 가지) + 구멍 안 먼지(5, 12, 25, 60, 200 px), 300·600·1200 dpi 와 축척 없음, 종자 레시피(구멍 메우기 켬), 분리 켬/끔.
b) 세 알·네 알이 맞닿아 가운데 틈을 둘러싼 장면(I-01 류)과, 그 틈 안에 먼지가 있는 경우.
c) 고리 모양 물체(줄기 단면 레시피: 구멍 메우기 끔, SPEC 5.3) 안에 작은 물체가 있는 경우, 그리고 같은 장면을 종자 레시피로.
d) 잎 레시피(구멍 메우기 '선택' — 켬·끔 둘 다)에서 병반 구멍 안 잔해.
e) tools/phase3_qa.py 의 시범 세 장(make_demo_inputs)과 tests/ 아래 합성 장면 생성기(예: tests/acceptance/synth.py)로 만든 장면 몇 개에서 세 방식의 물체 수·넓이 차이.
각 장면에서 낟알(바깥 물체) 넓이 px, 물체 수, 안쪽 물체가 따로 남는지를 표로 적고, 가능하면 우리 ImageJ 이식(plantimg.measure 의 Wand·다각형 채우기)으로 'Include holes' 넓이를 따로 계산해 imagej_port_reference 에 적으십시오.
repo_impact 에는 imagej_like 나 option_na 를 넣으면 지금 시험(tests/ 전체)·수용 시험이 몇 개 깨지는지(사본에서 실제로 바꿔 돌려 본 결과)와 600 dpi·축척 없음 결과가 바뀌는 장면이 있는지 적으십시오.`, { label: 'review:experiments', phase: 'Review', schema: EXP_SCHEMA })

  const decision = await agent(`${COMMON}
과제(판정, 읽기와 짧은 확인 실행만): 사용자가 물었습니다: "D4 최소 면적 기본값 0.0896 mm²(600 dpi 50 px)가 맞는가, V-D4-01 은 (가) 그대로 두고 설명 / (나) 구멍 안 작은 물체를 빼고 셈 중 무엇인가. ImageJ 라면 어떻게 할지 보고, 그게 괜찮은지, 더 나은 방향이 있는지 검토하라." 프로젝트의 기준은 ImageJ 1.x 입니다(CLAUDE.md, SPEC 4장). SPEC 5.3·9장 레시피 표와 docs/DECISIONS.md 를 읽으십시오.

검토 1(ImageJ 소스): ${JSON.stringify(r1)}
검토 2(실험): ${JSON.stringify(r2)}

판정하십시오:
- imagej_behavior_summary: 사용자(개발자 아닌 벼 육종 연구자)가 읽을 수 있게 ImageJ 동작을 3~5문장 한국어로.
- d4_recommendation / d4_reasons: 기본값을 그대로 둘지, 바꿀지(바꾼다면 무엇으로, 왜). 숫자를 새로 제안하면 근거가 실행 결과나 소스여야 하고, 추정이면 questions_for_user 로 돌리십시오.
- v_d4_01_recommendation: (가)/(나)/ImageJ 방식/다른 방식 중 무엇을, 왜. 레시피별(종자·잎·줄기 단면)로 달라야 하면 그렇게.
- v_d4_01_rule_spec: 구현자가 그대로 옮길 수 있게 정확한 규칙(연결성, 순서, 최소 면적 판단 대상, 구멍 메우기 끔일 때, 분리선, 가장자리 제외와의 순서, 분리 의심 표시와의 관계).
- expected_value_changes: 지금 시험·시범 장면·600 dpi 결과가 어떻게 바뀌는지(검토 2의 숫자 인용).
- risks, tests_to_add(고치기 전 실패해야 하는 회귀 시험 목록), questions_for_user(정말 사용자만 정할 수 있는 것만).`, { label: 'decide:holes-d4', phase: 'Review', schema: DECIDE_SCHEMA })
  return { r1, r2, decision }
}

// ---------------- Branch 2: implement recommended items ----------------
const implBranch = async () => {
  phase('Implement')
  const core = await agent(`${COMMON}
과제(구현, 코어): 사용자가 '추천안대로' 정한 V-D1-01 을 구현하십시오. 고칠 파일은 plantimg/pipeline.py 와 tests/unit/ 의 pipeline 시험뿐입니다(qa.py·tools 는 다른 담당).

V-D1-01(docs/DECISIONS.md): 심복백 표본(검정 배경 + 투명부 + 백색부)처럼 표본색 구성만으로 'edge_midtone_category' 경고 조건이 맞으면, 사진에 실제 근거(이 사진에서 배경과 범주 A 사이 테두리 띠에 있는 범주 B 픽셀)가 0 이어도 경고 줄이 붙습니다. 결정: 근거가 0 이면 QA 그림의 경고 줄은 빼고, 화면에서만 '알림'으로 보입니다.
구현 약속(정확히 지키십시오):
- 근거가 0 인 edge_midtone_category 경고는 level 을 'info' 로, banner 를 '' 로 둡니다(QA 그림은 banner 가 빈 경고를 그리지 않음. 지금 도구·qa 가 빈 banner 를 어떻게 다루는지 코드로 확인). 근거가 1 이상이면 지금 그대로 level 'warning'.
- message·advice 는 DESIGN 7장(한 문장 한 뜻, WARNING_MAX_SENTENCES 이하)을 지키고, 근거 0 인 경우 '이 사진에서는 … 픽셀이 없습니다' 류의 사실과 '값은 보정하지 않았습니다' 를 유지하십시오. details 는 그대로.
- 'warnings' 목록의 순서(WARNING_ORDER)와 conditions['warnings'] 복사(V-07: 남김. {code, message} 에 level 도 넣을지는 기존 시험과 계약을 보고 정하되 기존 키를 지우지 마십시오)는 유지. 결과표 rows 에는 넣지 않음.
- 공개 상수로 WARNING_LEVELS = ('warning', 'info') 같은 이름을 더해 다른 담당(qa·도구)이 쓰게 하십시오. 이 계약을 contract 에 정확히 적으십시오.
- 근거 수가 details 의 어느 키인지 코드에서 확인하고, '근거 0' 판단에 쓰는 키를 contract 에 적으십시오.
- 고치기 전 코드에서 실패하는 회귀 시험을 먼저 쓰고(실패 출력 기록), 고친 뒤 통과를 보이십시오. 심복백 장면(근거 0)과 검정 배경 현미(근거 > 0) 둘 다.
- 계측값(rows·labels·ratios·objects 등)은 바뀌지 않아야 합니다: 합성 장면 몇 개로 HEAD 와 비교해 같음을 보이십시오.
- 끝에 전체 시험을 3.13·3.11 에서 돌려 test_output_tail 에 적으십시오(다른 담당이 동시에 qa·도구를 고치고 있을 수 있으니, 실패가 그쪽 파일이면 그렇다고 적기만 하십시오).`, { label: 'impl:core-vd1', phase: 'Implement', schema: IMPL_SCHEMA })

  const qa = await agent(`${COMMON}
과제(구현, QA 그림·도구): 사용자가 '추천안대로' 정한 항목을 구현하십시오. 고칠 파일은 plantimg/qa.py, tools/phase3_qa.py, plantimg/colors.py(필요할 때만, 값 추가만), tests/unit/ 의 qa·도구 시험입니다. pipeline.py 는 고치지 마십시오.

코어 담당이 방금 V-D1-01 을 구현했습니다. 그 계약: ${JSON.stringify(core && core.contract)}
(코어 보고 전체: ${JSON.stringify(core)})

항목(docs/DECISIONS.md 의 해당 줄을 먼저 읽으십시오):
1) V-D1-01 도구 쪽: level 'info' 경고는 QA 그림에 그리지 않고(빈 banner), 도구 화면의 사진별 설명 줄에서 '주의 - …' 대신 '알림 - …' 으로 씁니다. 화면 표의 '주의' 칸에는 level 'warning' 만 적습니다. 범례나 머리 줄에 '알림' 뜻을 한 문장으로 적으십시오(DESIGN.md 에 '알림'·'주의' 정의가 있으면 그대로 따르고 인용).
2) QA-R3-3: 분리 의심 '?' 알약의 글자 크기를 그 물체 번호 알약 글자 크기의 3/4 이상으로 합니다(번호 알약이 없으면 qa_style 의 font_px 의 3/4). 자리가 없을 때만 지금 규칙대로 줄입니다. 겹침 0·거리 상한 규칙은 그대로(tests/unit/test_qa_pill_layout.py 등).
3) QA-6: 선 굵기의 기준 보기 크기를 '긴 변 1600 px 로 볼 때 흰 선 2 px' 로 정합니다. 흰 윤곽 = 2 × (긴 변 / 1600) 를 반올림(최소 2), 바깥 검은 선·점선 무늬·뺀 물체 가는 점선도 같은 비율로 맞추십시오(지금 비율 관계를 코드에서 확인해 유지). line_width 인자를 준 경우는 그 값을 그대로 씁니다(기존 계약 유지). 모듈 설명에 기준을 적고, 상수(예: LINE_REFERENCE_SIDE = 1600, LINE_REFERENCE_WHITE = 2)로 두고 시험에서 값으로 고정하십시오. 빽빽한 장면(7016×4960 낟알 600~700개)과 9900×14000 에서 선이 작은 낟알을 덮지 않는지, 알약 겹침 0 이 유지되는지, 그리기 시간·메모리가 크게 늘지 않는지 확인하십시오(예전 측정: 9900×14000 draw_qa 2.3~2.6 s). 그림을 저장해 Read 로 직접 보십시오(1600 px 축소본과 부분 확대).
4) R3C-02: 가로로 긴 띠 사진에서는 아래 여백이 사진 높이보다 클 수 있다는 것을 qa 모듈 설명과 도구 범례에 한 문장으로 적습니다(동작은 그대로). (600,7016)·(400,5000) 의 여백 높이를 시험에 숫자로 고정하십시오(지금 값을 실행해서 얻은 뒤).
5) V-06: 도구 화면에서 요약 표 바로 위에 '이 표는 QA 점검 기록입니다. 개체별 결과표가 아닙니다.' 같은 한 줄을 씁니다('이상해 보이는 점' 칸이 점검 기록이라는 뜻). CSV 의 열 이름·순서는 바꾸지 마십시오.
- 항목마다 고치기 전 실패하는 시험을 먼저 쓰고 실패 출력을 기록한 뒤 고치십시오. 화면 글은 cp949 로 인코딩되어야 합니다(PYTHONIOENCODING=cp949:strict 로 도구를 돌려 확인).
- 그림의 색은 plantimg/colors.py 토큰만(tests/unit/test_design_rules.py 통과).
- 끝에 전체 시험을 3.13·3.11 에서 돌려 test_output_tail 에 적으십시오.`, { label: 'impl:qa-tool', phase: 'Implement', schema: IMPL_SCHEMA })

  phase('Verify')
  const verify = await agent(`${COMMON}
과제(독립 검증): 방금 두 담당이 구현한 변경(git -C ${ROOT} diff ${HEAD} 와 새 파일들)을 구현과 독립된 눈으로 검증하십시오. 고치지 말고 재현되는 문제만 보고하십시오. severity 'fix' 는 재현되는 버그·약속 위반·DESIGN/CLAUDE.md 위반, 'note' 는 나머지.
구현 보고: 코어 ${JSON.stringify(core)} / QA·도구 ${JSON.stringify(qa)}
볼 것(관점을 나눠서):
1) 값: HEAD ${HEAD} 와 지금 코드로 합성 장면(tests/ 의 생성기, tools/phase3_qa.py 시범 세 장, 300·600·1200 dpi, 축척 없음) 30개 이상을 돌려 rows·labels·ratios·objects·excluded·counts 가 비트까지 같은지(같아야 함). 3.13 과 3.11 모두.
2) V-D1-01: 근거 0/1 경계, 범주 이름이 '범주 N' 인 경우, 경고 여러 개일 때 순서·접기, conditions['warnings'], 도구 화면의 '알림'/'주의' 구분, QA 그림에 info 가 그려지지 않음.
3) QA-R3-3·QA-6: 큰 사진·작은 사진(200×300)·빽빽한 장면에서 겹침 0, 선이 물체를 덮는 정도, 1600·1200 축소본에서 실선·점선 구별(그림을 저장해 Read 로 직접 보기), 9900×14000 시간·RSS(HEAD 와 번갈아 2회씩).
4) 문구: DESIGN 7장(한 문장 한 뜻), cp949, 범례·머리 줄.
5) 시험이 약속을 실제로 지키는지: 상수를 바꾼 변이 사본(저장소 밖 사본)으로 새 시험이 잡는지 몇 개 확인.
6) 기존 함수·인자·시험이 지워지지 않았는지(AST 비교).
suite 에 3.13·3.11 전체 시험 결과를 적으십시오.`, { label: 'verify:recs', phase: 'Verify', schema: VERIFY_SCHEMA })

  const toFix = (verify && verify.issues || []).filter(i => i.severity === 'fix')
  let fix = null, confirm = null
  if (toFix.length) {
    log(`검증 지적 ${verify.issues.length}건 중 고칠 것 ${toFix.length}건`)
    fix = await agent(`${COMMON}
과제(재수정): 독립 검증에서 재현된 아래 문제를 고치십시오. 각 문제마다 고치기 전 실패하는 시험을 먼저 쓰고(실패 출력 기록) 고친 뒤 통과를 보이십시오. 계측값은 바뀌면 안 됩니다. 끝에 3.13·3.11 전체 시험.
문제: ${JSON.stringify(toFix)}
지금까지의 구현 보고: 코어 ${JSON.stringify(core && core.contract)} / QA·도구 ${JSON.stringify(qa && qa.contract)}`, { label: 'fix:recs', phase: 'Verify', schema: IMPL_SCHEMA })
    confirm = await agent(`${COMMON}
과제(확인, 고치지 않음): 재수정이 아래 문제를 실제로 고쳤는지 재현 명령으로 다시 확인하고, 새로 생긴 문제가 없는지 보십시오. 3.13·3.11 전체 시험을 돌리십시오.
문제: ${JSON.stringify(toFix)}
재수정 보고: ${JSON.stringify(fix)}`, { label: 'confirm:recs', phase: 'Verify', schema: VERIFY_SCHEMA })
  } else {
    log('검증에서 고칠 것 0건')
  }
  return { core, qa, verify, fix, confirm }
}

// ---------------- Branch 3: Phase 4 plan ----------------
const planBranch = async () => {
  phase('Plan4')
  const draft = await agent(`${COMMON}
과제(계획만, 코드 쓰지 않음): docs/PROMPTS.md 의 'Phase 4. 첫 화면: 종자 형태를 처음부터 끝까지 (Plan으로 시작)' 를 읽고, 그 프롬프트가 요구하는 계획을 쓰십시오. 읽을 것: docs/SPEC.md 3·9·11·12·13장, docs/DESIGN.md 전체, CLAUDE.md, docs/DECISIONS.md, plantimg/api.py·pipeline.py(analyze_image 의 돌려주는 값)·qa.py(draw_qa, make_preview, notice_area, info)·colors.py, tools/phase3_qa.py(사진별 처리 흐름 참고), requirements.txt.
계획에 반드시 넣을 것(PROMPTS 요구): 화면 구성(DESIGN.md 5장 등 구역·상태·빈 화면·오류·진행), 서버와 화면이 주고받는 것(Flask 경로·요청·응답 JSON 모양, 오래 걸리는 계산의 진행 상태, 되돌리기/다시 하기를 어디서 관리하는지), 파일 구조(어디에 무엇을: 서버, static, tokens.css 하나(DESIGN 토큰 → CSS 변수, 색 값은 이 파일과 plantimg/colors.py 에만), Pretendard 파일 위치(지금 plantimg/fonts 에 있음: 400·600), 실행.bat), 큰 영상을 화면에 보여 주는 방법(9900×14000 원본 계측, 화면에는 축소본/타일, 좌표 변환, 물체 강조 오버레이를 서버 그림으로 할지 화면 SVG/캔버스로 할지와 그 이유), 물체-표 행 연동, 물체 제외와 되돌리기, 내보내기(SPEC 11장: xlsx 열 이름·시트, 분석 조건 기록, CSV utf-8-sig), 한글·공백·괄호 경로와 Windows 대화상자(SPEC 12장: 서버 쪽 처리. tkinter 등 방법과 Linux 시험 환경에서 대체), 오프라인(CDN 없음), 127.0.0.1 만.
또: 완료 기준 중 samples/ 가 없어 실제 사진으로 못 하는 부분을 어떻게 다룰지(합성 장면 + 사용자에게 사진 요청), 시험 계획(tests/unit 에 xlsx 다시 읽기 시험 등, 화면은 Playwright 로 밝은·어두운 캡처: 이 컨테이너에는 Chromium 과 Playwright 가 미리 깔려 있음 — require('playwright') 또는 파이썬 playwright 가 있는지 확인), 작업 순서(작은 단계로 나눠 각 단계 끝의 증거), 위험과 대응, CLAUDE.md '앱 실행' 줄을 무엇으로 바꿀지.
지금 QA 그림의 notice_area='below'(사진 아래 여백)·'overlay' 와 화면의 관계(화면에서는 사진 좌표 위에 겹쳐야 하므로 어느 것을 쓸지), 주의·알림을 화면 어디에 보일지(DESIGN 6장)도 정하십시오.
plan_markdown 은 사용자(개발자 아닌 벼 육종 연구자)에게 보여 줄 한국어 계획서입니다: 짧은 문단과 표, 전문 용어는 처음 나올 때 한 줄 풀이. open_questions 에는 사용자만 정할 수 있는 것만.`, { label: 'plan4:draft', phase: 'Plan4', schema: PLAN_SCHEMA })

  const critique = await agent(`${COMMON}
과제(계획 검토 후 고친 판 쓰기, 코드 쓰지 않음): 아래 Phase 4 계획 초안을 docs/PROMPTS.md Phase 4, docs/SPEC.md 3·9·11·12·13장, docs/DESIGN.md, CLAUDE.md 와 대조해 빠진 것·틀린 것·지키기 어려운 것을 찾고, 고친 계획서 전체를 plan_markdown 에 쓰십시오. 특히: SPEC 11장 내보내기 열 이름을 실제로 대조, DESIGN 의 토큰·글꼴·색 규칙(강조색 하나, 노랑·주황 없음), 오프라인, 한글 경로, Windows 대화상자, 큰 영상 메모리·속도(9900×14000), 되돌리기 범위, 실행.bat(가상환경·파이썬 찾기·포트 충돌), 시험 가능성(Linux 컨테이너에서 무엇을 확인하고 무엇은 못 하는지), 지금 코드 API 로 실제 가능한지(함수 이름·인자를 코드에서 확인). 초안과 달라진 점은 plan_markdown 끝에 '검토에서 고친 점' 짧은 목록으로.
초안: ${JSON.stringify(draft)}`, { label: 'plan4:review', phase: 'Plan4', schema: PLAN_SCHEMA })
  return { draft, critique }
}

const [review, impl, plan] = await parallel([reviewBranch, implBranch, planBranch])
return { review, impl, plan }
