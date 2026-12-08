export const meta = {
  name: 'plantimg-holes-imagej-round4-1208',
  description: '구멍 규칙을 ImageJ Include holes 방식(+테두리 예외)으로, 실제 ImageJ 대조 시험, 흐린 테두리 근거 px 상한(VR-01/02), 알림 권고(VI-06), ? 알약 자리(VR-03), 도구 범례(VI-05) — 구현·독립 검증·재수정·3.11/3.13 확인',
  phases: [
    { title: 'Implement', detail: '코어(구멍 → 흐린 테두리) 순서로, QA·도구는 나란히' },
    { title: 'Verify', detail: 'ImageJ 동등성 / 흐린 테두리 / QA 그림 / 문서·계약 네 관점' },
    { title: 'Fix', detail: '재현되는 지적만 고침' },
    { title: 'Confirm', detail: '두 판 전체 시험과 재현 다시 돌리기' },
  ],
}

const A = args || {}
const ROOT = A.root, SCR = A.scratch, BASE = A.base, OLD = A.old_head
const PY313 = A.py313, PY311 = A.py311
const COMMON = `
공통 조건(꼭 지킬 것):
- 저장소: ${ROOT} (plantimg, 식물 영상 분석기). 지금 커밋은 ${BASE} 입니다. 결정·구현 이전 기준 커밋은 ${OLD}(71f02ef) 입니다.
- CLAUDE.md 를 지키십시오. tests/fixtures, tests/golden, samples 는 편집 금지(만들지도 마십시오). 기존 기능은 지우지 않습니다(지정한 곳만 고치거나 더함). 결과 수치는 잰 값 그대로. 영상은 plantimg.api.read_image/write_image 로만. CSV 는 utf-8-sig. 화면·그림은 docs/DESIGN.md.
- 커밋하지 마십시오. 주 세션이 확인한 뒤 커밋합니다.
- 임시 파일은 ${SCR} 아래 자기 폴더에만 두십시오. 원본 파일을 고치기 전에 git 이 원본이므로 따로 백업은 필요 없습니다.
- 시험: cd ${ROOT} && PYTHONDONTWRITEBYTECODE=1 ${PY313} -m pytest -q -p no:cacheprovider, 그리고 같은 명령을 ${PY311} 로.
- 고치기 전에 실패하는 회귀 시험을 먼저 쓰고, 고치기 전 실패 출력을 파일로 남긴 뒤 고치십시오.
- 수치는 추정하지 말고 실행해서 확인하십시오. 확인하지 못한 것은 not_verified 에 적으십시오.
- 답(문자열 값)은 한국어 존댓말로, 짧은 문장으로 쓰십시오.`

const IMPL_SCHEMA = {
  type: 'object',
  properties: {
    handled: { type: 'array', items: { type: 'object', properties: {
      id: { type: 'string' }, status: { type: 'string' }, what_changed: { type: 'string' }, evidence: { type: 'string' } },
      required: ['id', 'status', 'what_changed', 'evidence'] } },
    files_changed: { type: 'array', items: { type: 'string' } },
    contract: { type: 'string' },
    user_confirm: { type: 'array', items: { type: 'string' } },
    test_output_tail: { type: 'string' },
    not_verified: { type: 'array', items: { type: 'string' } },
  },
  required: ['handled', 'files_changed', 'contract', 'user_confirm', 'test_output_tail', 'not_verified'],
}
const VERIFY_SCHEMA = {
  type: 'object',
  properties: {
    suite: { type: 'string' },
    issues: { type: 'array', items: { type: 'object', properties: {
      id: { type: 'string' }, module: { type: 'string' }, severity: { type: 'string', enum: ['fix', 'note'] },
      title: { type: 'string' }, repro: { type: 'string' }, observed: { type: 'string' }, expected: { type: 'string' },
      suggested_fix: { type: 'string' } },
      required: ['id', 'module', 'severity', 'title', 'repro', 'observed', 'expected', 'suggested_fix'] } },
    checks_passed: { type: 'array', items: { type: 'string' } },
  },
  required: ['suite', 'issues', 'checks_passed'],
}

// ---------------------------------------------------------------- Implement
const coreBranch = async () => {
  const holes = await agent(`${COMMON}

당신은 plantimg/pipeline.py 의 구멍 처리 담당입니다. 맡은 파일: plantimg/pipeline.py, tests/unit/ 의 pipeline 관련 시험(기존 시험 기대값 수정 포함), 새 폴더 tests/crosscheck/data/imagej_include_holes/, 새 시험 tests/crosscheck/test_imagej_include_holes.py. 다른 파일(qa.py, tools/, docs/)은 고치지 마십시오.

할 일 1. V-D4-01 을 'ImageJ Include holes 방식 + 테두리 예외 하나'로 바꿉니다. 사용자는 'ImageJ 라면 어떻게 하는지 보고, 더 나은 방향이 있으면 그쪽으로'라고 맡겼고, 주 세션이 이 추천안을 택했습니다.
- 규칙 명세: ${SCR}/holes_impl/decision.json 의 v_d4_01_rule_spec 을 그대로 구현하십시오(1 잡티 |F(c)| 판정, 2.5 분리 의심 몫을 흡수 전에 셈, 3 흡수 + (가) exclude_edges 테두리 물체는 안쪽 물체를 풀어 줌, counts 새 키 absorbed_objects·absorbed_px·released_from_edge, 예전 키 유지, conditions['hole_rule']·ORDER_DESCRIPTION·첫머리 설명 갱신). 기존 _process_holes 는 지우지 말고 새 함수를 더하십시오.
- 근거 자료: ${SCR}/holes_impl/review_imagej_source.json(ImageJ 1.54p 소스 해석), ${SCR}/holes_impl/review_experiments.json(실험과 깨지는 시험 목록), 시제품 ${SCR}/judge_d4/proposed.py, 실험 도구 ${SCR}/holes_exp/(common.py, ij_sim.py 등).
- decision.json 의 expected_value_changes 4) 에 적힌 기존 시험들의 기대값을 새 규칙으로 고치고, 각 시험 위에 한 줄 주석으로 'V-D4-01(ImageJ Include holes 방식, 2026-12-08)로 기대값을 바꿈'을 적으십시오. 시험을 지우지 마십시오.
- decision.json 의 tests_to_add 를 모두 시험으로 만드십시오(고치기 전 실패 확인).
- D4: 최소 면적 기본값 0.0896 mm²(=50×(25.4/600)²)는 그대로 둡니다. conditions 에 최소 면적이 mm²(유효숫자 3자리 이상, 예: 0.0896)와 그 영상의 px 문턱으로 함께 남는지 확인하고, 없으면 더하십시오(예전 키는 지우지 않음).

할 일 2. 실제 ImageJ 대조 시험을 저장소에 넣습니다.
- 주 세션이 실제 ImageJ 1.54p(java, headless)로 만든 자료가 ${SCR}/ijdata/ 에 있습니다: imagej_include_holes.npz(영상 70장 160×220, 실행 1120회 = Include holes 켬/끔 × Exclude on edges 켬/끔 × 최소 크기 0/12.5/50/200 px, 남은 입자의 XStart·YStart·Area), 만든 스크립트 gen_ij_holes.py, ImageJ 실행 도구 PaBatch.java. 주 세션이 파이썬 이식본(ij_sim)과 1120/1120 같음을 확인했습니다.
- 이 세 파일을 tests/crosscheck/data/imagej_include_holes/ 로 복사하고, README.md(만든 방법·ImageJ 판·재현 명령·각 배열 뜻)를 한국어로 쓰십시오. java·ImageJ 는 시험 실행에 필요 없게 합니다.
- tests/crosscheck/test_imagej_include_holes.py: 각 실행마다 separate_objects(mask, '종자', settings={split: False, fill: Include holes, exclude_edges: Exclude on edges, min_area_px: 최소 크기}, mm_per_px=None) 결과의 물체마다 (첫 픽셀 x, 첫 픽셀 y, 넓이 px)를 ImageJ 목록과 견줍니다.
  - fill 끔: 모든 실행에서 목록이 똑같아야 합니다.
  - fill 켬 + exclude_edges 끔: 똑같아야 합니다.
  - fill 켬 + exclude_edges 켬: ImageJ 목록은 우리 목록에 순서대로 모두 있어야 하고, 우리에게만 있는 물체는 모두 '테두리에 닿아 빠진 물체의 자기 구멍 안에 있던 물체(풀어 준 물체)'여야 합니다(시험 안에서 binary_fill_holes 로 따로 확인). 이 경우가 몇 회인지도 시험 출력에 남기십시오.
  - 시험 시간이 길면(10 초 넘으면) 실행 일부를 고르지 말고 영상별로 한 번 분리해 재사용하는 식으로 줄이고, 고른다면 고른 수를 출력에 밝히십시오.
- 1.54p 와 기준값을 만든 1.54u 의 차이는 확인하지 못했다고 README 에 적으십시오.

끝으로 전체 시험을 두 판에서 돌려 test_output_tail 에 적고, user_confirm 에는 사용자에게 보고할 값 변화(600 dpi·축척 없음에서 바뀌는 장면)와 남은 결정만 적으십시오.`, { label: 'impl:core-holes', phase: 'Implement', schema: IMPL_SCHEMA })

  const midtone = await agent(`${COMMON}

당신은 plantimg/pipeline.py 의 흐린 테두리 경고(edge_midtone_category) 담당입니다. 앞 담당이 같은 파일에서 구멍 처리를 바꿨습니다(보고: ${JSON.stringify(holes && holes.contract)}). 그 부분은 건드리지 마십시오. 맡은 파일: plantimg/pipeline.py 의 흐린 테두리 부분과 _midtone_advice, tests/unit/ 의 흐린 테두리 시험.

배경: 직전 재수정(VI-01)에서 근거를 '배경 2 px 띠 안의 B 픽셀 가운데 같은 물체의 A까지 거리 ≤ max(2 px, 0.25 × 안쪽 반지름)'으로 바꿨습니다(EDGE_BETWEEN_RATIO). 독립 확인에서 두 문제가 나왔습니다.
- VR-01: 상한이 물체 크기에 비례해, 같은 두께의 진짜 B 층이 큰 물체(잎)에서는 근거가 되고, 백색부가 큰 심복백도 warning 이 됩니다. 번짐 고리 너비는 물체 크기가 아니라 광학(px)에 달려 있습니다.
- VR-02: 139 MP 단일 물체 사진에서 최대 RSS 1943 MB(71f02ef) → 2710 MB, 전체 15.6 s → 22.4 s. 원인은 경계 상자 전체 float32 거리 변환과 0.25R ≈ 1100 px 여유.
재현 도구: ${SCR}/verify_refix2/(vi01_sens.py, big_leaf139_mk.py, big_leaf139_run.py, stage_mem_big.py, vi01_repro.txt 등), ${SCR}/refix_vi/.

할 일 1(VR-01/02). 상한을 max(2 px, min(EDGE_BETWEEN_RATIO × R, EDGE_BETWEEN_MAX_PX)) 로 바꿉니다. EDGE_BETWEEN_MAX_PX 는 새 공개 상수입니다.
- 값은 실행으로 정하십시오: tests/unit/test_pipeline_midtone_thick_ring.py 와 vi01_repro 장면(600 dpi σ1~8, 1200 dpi σ1~8, 300 dpi)에서 번짐 고리가 지금처럼 warning 으로 남는 가장 작은 '둥근 수' px 를 찾고, 그 근거(σ 별 근거 수 표)를 남기십시오. σ 가 큰 쪽에서 info 로 바뀌는 경계도 표로 남기십시오.
- 진짜 층 손 장면(vi01_sens.py 의 사각형 둘레 t px, 크기별)과 심복백 백색부 비율 f 표를 새 값으로 다시 돌려, 크기와 상관없이 같은 두께에서 같은 판정이 나는지 확인하십시오.
- 메모리·시간: 139 MP 장면(big_leaf139_*)에서 최대 RSS 와 전체 시간을 71f02ef 사본과 지금 둘 다 같은 방법으로 재십시오. 목표는 최대 RSS 가 71f02ef 대비 +5 % 이내, 전체 시간 +15 % 이내입니다. R 은 상한을 넘는지만 알면 되므로 상한 px 까지만 거리 변환을 하거나 행 묶음으로 나누는 등으로 줄이십시오. 목표를 못 맞추면 숫자와 함께 그렇다고 적으십시오.
- 근거 정의가 바뀌므로 EDGE_BETWEEN_DEFINITION, 설명 글, 경고 message 세 번째 문장, details['between_definition'] 을 맞추십시오. 계측값(rows·labels·ratios)은 71f02ef 와 바이트까지 같아야 합니다(합성 장면 묶음으로 확인).

할 일 2(VI-06). 근거 0(level 'info', banner '')인 경고의 advice 가 '테두리 경고가 나옵니다 … QA 그림에서 테두리에 잡힌 픽셀을 확인해 주십시오'로, 이 사진에서는 할 일이 없는데 경고 말투이고 QA 그림에도 없는 것을 보라고 합니다. DESIGN 7장(무엇이 안 됐는지 + 할 일)에 맞춰 근거 0 일 때의 advice 를 바꾸십시오. 예: 이 사진에서는 따로 확인할 것이 없다는 것, 같은 표본색으로 테두리가 흐린 사진을 분석할 때 무엇을 보면 되는지. 지킬 것: 문장 수 WARNING_MAX_SENTENCES 이하, 마지막 문장 '값은 보정하지 않았습니다.' 유지, cp949 로 인코딩 가능, 근거가 있는(warning) 경우의 advice 는 그대로.

끝으로 전체 시험을 두 판에서 돌려 test_output_tail 에 적고, user_confirm 에는 EDGE_BETWEEN_MAX_PX 값과 그 근거 한 줄, 남은 한계만 적으십시오.`, { label: 'impl:core-midtone', phase: 'Implement', schema: IMPL_SCHEMA })
  return { holes, midtone }
}

const qaBranch = async () => {
  return await agent(`${COMMON}

당신은 QA 그림(plantimg/qa.py)과 도구(tools/phase3_qa.py) 담당입니다. 맡은 파일: plantimg/qa.py, tools/phase3_qa.py, tests/unit/test_qa_*.py. pipeline.py 는 다른 담당이 동시에 고치고 있으니 건드리지 마십시오(시험이 pipeline 쪽 때문에 잠시 깨지면 그렇다고 적기만 하십시오).

할 일 1(VR-03). 분리 의심 '?' 알약의 자리. 사용자 결정 QA-R3-3 은 "'?' 알약을 그 그림의 번호 알약 글자 크기의 3/4 이상으로"입니다. 직전 재수정(VI-02)은 자리(제 조각 위·곁, 알약 가운데에서 가장 가까운 물체가 제 물체)를 먼저 지키고 크기를 줄였습니다. 독립 확인(VR-03)에서 그 결과 알약이 쐐기 조각의 분리선(약 1/4)과 꼭짓점, 이웃 낟알을 가리고(71f02ef 는 0), 큰 사진에서 3/4 크기에 못 미치는 것이 나왔습니다. 그림: ${SCR}/verify_refix2/crop_g1200.png, crop_huge.png, crop_denseA.png, ${SCR}/refix_vi/crop_huge_3.png, crop_denseA_3.png. 지표 도구: ${SCR}/verify_refix2/splitline_cover.py, draw_metrics2.py, ${SCR}/verify_indep/gen_dense.py, draw_metrics.py, crops2.py.
목표(지표로 확인):
  (a) 어느 물체의 '?' 인지 바로 알 수 있음: 알약이 제 조각 위나 바로 곁이고 가장 가까운 물체가 제 조각, 또는 지시선으로 제 조각과 이어짐.
  (b) 글자 크기 ≥ 3/4(QA-R3-3). 정말 자리가 없을 때만 줄이고, 줄인 수를 info 에 셉니다.
  (c) 쐐기 조각의 분리선·꼭짓점과 이웃 낟알을 거의 가리지 않음(분리선 가림 몫·이웃 가림 px 를 71f02ef·지금(${BASE})과 견줌).
  (d) 알약끼리 겹침 0, 못 놓음 0, 사진 밖 0, 다른 물체 번호 알약은 그대로.
두 방식을 비공개 매개변수로 함께 구현해 견주십시오.
  (다) 조각 안 먼저: 크기를 줄여 가며 조각 안(분리선을 덮지 않는 자리)을 먼저 찾고, 그다음에 걸친 자리를 봄.
  (라) 지시선: 3/4 크기 알약을 조각 가까운 빈 배경(물체를 가리지 않는 자리)에 두고, 알약 가장자리에서 조각 안 한 점까지 짧은 지시선을 그음. 선은 DESIGN 2.4 의 어휘만 씁니다(흰 선 + 바깥 검은 선, 새 색 없음). 지시선 길이에 상한을 두고, 상한 안에 빈자리가 없으면 (다)로 돌아갑니다. 지시선은 다른 알약·지시선과 겹치지 않게 합니다.
7개 장면(g1200, huge, denseA, denseB, mid, strip, small)에서 71f02ef / 지금 / (다) / (라) 의 지표 표와 같은 위치 비교 그림(가로로 네 칸)을 ${SCR}/round4_qa/ 에 만들고, 지표가 목표를 가장 잘 맞추는 쪽을 기본으로 정하십시오. 결정 근거를 contract 에 적고, 나머지 방식도 비공개로 남겨 두십시오. 그림을 직접 보고(Read 로 이미지 열기) 판단하십시오.
QA 그림 범례(도구 범례의 '?' 줄)와 qa.py 설명도 기본 방식에 맞추십시오.

할 일 2(VI-05). tools/phase3_qa.py 범례의 ALERT_LEGEND 줄은 이번 실행에 '알림'이 하나라도 있을 때만 적습니다. 알림이 없는 실행(시범 세 장 등)에서는 적지 않습니다. 시험으로 두 경우를 확인하십시오.

끝으로 전체 시험을 두 판에서 돌려 test_output_tail 에 적고, user_confirm 에는 사용자가 그림을 보고 정할 것만 적으십시오(그림 경로 포함).`, { label: 'impl:qa-tool', phase: 'Implement', schema: IMPL_SCHEMA })
}

phase('Implement')
const [core, qa] = await parallel([coreBranch, qaBranch])
const implReport = JSON.stringify({ core_holes: core && core.holes && { contract: core.holes.contract, files: core.holes.files_changed }, core_midtone: core && core.midtone && { contract: core.midtone.contract, files: core.midtone.files_changed }, qa: qa && { contract: qa.contract, files: qa.files_changed } })

// ---------------------------------------------------------------- Verify
phase('Verify')
const VERIFY_COMMON = `${COMMON}
당신은 구현과 독립된 검증자입니다. 파일을 고치지 마십시오(임시 폴더의 사본·스크립트만). 구현 보고를 믿지 말고 직접 돌려서 확인하십시오. 각 지적에는 그대로 따라 할 수 있는 repro 를 적으십시오. 고칠 것(fix)과 알릴 것(note)을 나누십시오. 기준 비교에는 ${OLD} 와 ${BASE} 사본(git worktree 를 ${SCR} 아래에 만들고 끝나면 지움)을 쓰십시오.
구현 보고: ${implReport}`

const lenses = [
  { key: 'imagej', prompt: `관점: 구멍 규칙이 실제로 ImageJ Include holes 와 같은 뜻인가.
- ${SCR}/holes_impl/decision.json 의 v_d4_01_rule_spec, expected_value_changes, tests_to_add 와 실제 동작을 견주십시오.
- ${SCR}/holes_exp/ 의 장면 실험(exp_scenes.py, exp_random.py, exp_tests_scenes.py, exp_demo.py)을 새 코드로 돌려(HOLES_WT 등 경로를 새 코드에 맞춰 사본 스크립트로) imagej_like/ij_sim 결과와 견주십시오. 다른 경우는 모두 테두리 예외로 설명되어야 합니다.
- 새 시험 tests/crosscheck/test_imagej_include_holes.py 가 정말 실제 ImageJ 자료를 견주는지(자료를 바꾸면 실패하는지) 확인하십시오.
- 분리를 켠 장면: split 결과(labels>0)를 ij_sim.analyze(include_holes=True) 로 잰 것과 새 separate_objects 결과가 같은지 무작위 장면 200개 이상으로 확인하십시오.
- 시범 세 장(정답 레시피) 물체 수·넓이가 300·600·1200·None 에서 ${OLD} 와 같은지, 분리 의심 몫(D2)이 흡수 전 라벨로 세어지는지, 번호가 래스터 순서인지, measure_labels(labels) == measure_objects(labels>0) 인지 확인하십시오.
- 9900×9600 타일 스캔(물체 2000개 이상) 시간을 ${OLD} 와 견주십시오(두 번씩).` },
  { key: 'midtone', prompt: `관점: 흐린 테두리 근거 상한(EDGE_BETWEEN_MAX_PX)과 근거 0 권고.
- ${SCR}/verify_refix2/ 의 vi01_repro, vi01_sens, big_leaf139_* 를 새 코드와 ${OLD} 로 다시 돌려 숫자를 표로 내십시오: σ별 판정(300·600·1200 dpi), 진짜 층 두께 t × 물체 크기 판정, 심복백 f 판정, 139 MP 장면 최대 RSS·전체 시간·흐린 테두리 단계 시간.
- 근거 수를 정의대로 scipy distance_transform_edt 로 따로 세어(자르지 않고 전체 영상) 구현 값과 장면 30개 이상에서 견주십시오.
- 근거 0 advice: 문장 수, 마지막 문장, cp949, DESIGN 7장(무엇이 안 됐는지 + 할 일)에 맞는지, warning 쪽 advice 가 바뀌지 않았는지.
- 계측값(rows·labels·ratios·colors)이 ${OLD} 와 바이트까지 같은지 합성 장면 묶음으로 확인하십시오.` },
  { key: 'qa', prompt: `관점: QA 그림과 도구.
- '?' 알약: 7개 장면(g1200, huge, denseA, denseB, mid, strip, small)과 무작위 세 알·네 알 덩어리 장면 50개 이상에서 (a) 가장 가까운 물체=제 조각 또는 지시선이 제 조각에 닿음 (b) 글자 ≥ 3/4 비율 (c) 분리선 가림 몫·이웃 가림 px (d) 겹침·못 놓음·사진 밖·지시선 교차를 ${OLD}·${BASE}·지금 셋으로 표로 내십시오. 같은 위치 비교 그림을 만들어 직접 보고(Read 로 이미지 열기) 읽기 쉬운지 판단하십시오.
- DESIGN 2.4·3장(11 px 이상, 흰·검 2중선, 새 색 없음)을 지키는지, 분리 의심이 아닌 물체의 번호 알약·윤곽이 ${BASE} 와 픽셀까지 같은지(같은 입력에서) 확인하십시오.
- 도구: 시범 세 장 실행(알림 없음)에서 ALERT_LEGEND 가 안 나오고, 알림이 있는 실행에서는 나오는지. cp949 strict 출력에서 깨지지 않는지.
- QA 그림 시간(huge 장면)을 ${BASE} 와 두 번씩 견주십시오.` },
  { key: 'docs', prompt: `관점: 문서·계약·기존 기능 보존(적대적으로 읽기).
- pipeline.py 첫머리 설명, ORDER_DESCRIPTION, conditions['hole_rule'], counts 키 설명, EDGE_BETWEEN_DEFINITION, qa.py·tools/phase3_qa.py 설명과 범례가 실제 동작과 맞는지 한 줄씩 대조하십시오. 숫자가 적혀 있으면 실행으로 다시 셈하십시오.
- 기존 기능을 지운 것이 없는지: _process_holes, 예전 counts 키, 예전 details 키, 공개 이름(__all__) 목록을 ${BASE} 와 견주십시오. 바뀐 기존 시험의 기대값이 모두 decision.json 의 expected_value_changes 로 설명되는지 확인하십시오(설명 안 되는 변경은 fix).
- docs/SPEC.md, docs/DECISIONS.md 의 구멍·최소 면적·흐린 테두리 서술 가운데 이제 틀린 것을 목록으로 내십시오(고치지는 말고, 줄 번호와 고칠 문장 제안).
- 새 시험 파일이 tests/fixtures·tests/golden·samples 를 만들거나 쓰지 않는지, 시험이 인터넷·java 없이 도는지 확인하십시오.` },
]
const verifies = await parallel(lenses.map(l => () => agent(`${VERIFY_COMMON}

${l.prompt}

suite 에는 두 판 전체 시험 결과를 적으십시오.`, { label: `verify:${l.key}`, phase: 'Verify', schema: VERIFY_SCHEMA })))
const allIssues = verifies.filter(Boolean).flatMap(v => v.issues || [])
const fixIssues = allIssues.filter(i => i.severity === 'fix')
log(`검증 지적 ${allIssues.length}건, 고칠 것 ${fixIssues.length}건`)

// ---------------------------------------------------------------- Fix
let fix = null
if (fixIssues.length) {
  phase('Fix')
  fix = await agent(`${COMMON}

독립 검증에서 나온 '고칠 것'입니다. 먼저 각 repro 를 그대로 돌려 재현되는지 확인하고, 재현되는 것만 고치십시오(재현 안 되면 status 에 그렇게 적음). 고치기 전 실패하는 시험을 먼저 쓰십시오. 사용자 결정이 필요한 것은 고치지 말고 user_confirm 에 적으십시오. 문서(docs/SPEC.md, docs/DECISIONS.md)는 고치지 마십시오(주 세션 몫). 끝에 두 판 전체 시험.
구현 보고: ${implReport}
지적: ${JSON.stringify(fixIssues)}`, { label: 'fix:round4', phase: 'Fix', schema: IMPL_SCHEMA })
}

// ---------------------------------------------------------------- Confirm
phase('Confirm')
const confirm = await agent(`${VERIFY_COMMON}

당신은 최종 확인자입니다. 두 판 전체 시험을 돌리고, 아래 지적의 repro 를 모두 다시 돌려 고쳐졌는지(fix) 또는 그대로인지(note) 확인하십시오. 재수정이 새로 만든 문제가 있으면 issues 에 적으십시오.
재수정 보고: ${JSON.stringify(fix)}
지적 전체: ${JSON.stringify(allIssues)}`, { label: 'confirm:round4', phase: 'Confirm', schema: VERIFY_SCHEMA })

return { core, qa, verifies, fix, confirm }
