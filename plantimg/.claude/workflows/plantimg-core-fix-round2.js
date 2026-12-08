export const meta = {
  name: 'plantimg-core-fix-round2',
  description: 'plantimg 코어 2차: 분리 버그 수정, ImageJ 순서의 흐름 함수, 수용 테스트 보강, QA 그림 도구, 독립 검증 후 재수정과 3.11·3.13 최종 확인',
  whenToUse: '1차 검증(plantimg-core-verify-fix)에서 남은 분리·연결·수용 테스트 문제를 고치고 Phase 3 QA 그림까지 마무리할 때',
  phases: [
    { title: 'Fix', detail: 'split 버그 / 흐름 함수(pipeline) / 수용 테스트 보강 — 파일 소유를 나눠 동시에' },
    { title: 'Build', detail: 'Phase 3 QA 그림 도구와 합성 시범 실행' },
    { title: 'Verify', detail: '분리 재공격(수정 전과 비교) / 흐름·QA 공격' },
    { title: 'Refix', detail: '검증에서 재현된 문제만 모듈별로' },
    { title: 'Confirm', detail: 'Python 3.13·3.11 전체 시험, 속도, 문법' },
  ],
}

const A = args || {}
const ROOT = A.root || '/home/user'
const PY = `${ROOT}/.venv/bin/python`
const S = A.scratch || '/tmp/claude-0/s/803465501770/scratchpad'
const PY311 = `${S}/venv311/bin/python`
const IJ = `${S}/ij-src-full`
const FINDINGS = `${S}/backup/round2_findings.json`
const PATCH = `${S}/backup/split_partial_fix.patch`

const BASE = `
[공통 조건]
- 프로젝트 루트는 ${ROOT}(git 저장소)입니다. ${ROOT}/CLAUDE.md 와 ${ROOT}/docs/SPEC.md 의 지정된 장을 먼저 읽으세요.
- 파이썬: ${PY}(3.13) 이 기본입니다. 같은 고정 판의 Python 3.11 환경도 있습니다: ${PY311}. 패키지를 설치하지 마세요. 고정 판은 requirements.txt(numpy 2.4.6, scipy 1.17.1, opencv-python-headless 5.1.0.95, scikit-image 0.26.0, Pillow 13.0.0, tifffile 2026.3.3, openpyxl, Flask, pytest)이고 두 환경 모두 이 판입니다. 코드는 3.11 문법까지만.
- 현재 상태: ${PY} -m pytest -q → 862 passed, 1 xfailed. 지금까지의 작업은 git log 로 볼 수 있습니다.
- 묶음에서 빠진 것: tests/golden, tests/fixtures, tools/reference, samples, docs/DESIGN.md, docs/REFERENCES.md. 이 이름의 폴더·파일을 만들지 마세요.
- ImageJ 는 실행할 수 없습니다(java 실행이 권한 정책으로 거부됨). 시도하지 마세요. ImageJ 1.54p 자바 소스 전체: ${IJ}/ij/... (읽기 전용).
- 1차 검증자들이 보고한 문제 원문(재현 명령·관찰·기대·제안 포함): ${FINDINGS}. 재현 스크립트는 ${S}/verifier/, ${S}/review_split/, ${S}/review_color_io/ 에 있고 그대로 돌릴 수 있습니다(PYTHONPATH=${ROOT}).
- 같은 작업 폴더에서 다른 에이전트가 동시에 일할 수 있습니다. [내 파일] 밖은 만들지도 고치지도 마세요. 남의 모듈이 고쳐지는 중이라 잠깐 시험이 실패하면 조금 뒤 다시 돌리세요. git add / git commit 금지(통합자가 합니다).
- 기존 기능을 지우지 마세요. 공개 함수의 서명과 반환 형식은 그대로 두고, 선택 인자는 뒤에만 더합니다.
- 결과 수치를 보정·평활·추정으로 바꾸지 않습니다(CLAUDE.md).
- 시험 기대값은 구현 출력에서 베끼지 말고 정의·합성 영상의 정답·손계산·독립 계산에서 가져옵니다.
- 수치는 실행해서 확인하고, 확인하지 못한 것은 not_verified 에. 임시 파일은 ${S}/ 아래 내 이름의 하위 폴더에.
- 주석·독스트링·예외 문구는 한국어 존댓말. 단위 시험은 빠르게(내 시험 합계 15초 이내).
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
          status: { type: 'string', enum: ['fixed', 'test_added', 'rejected_not_reproducible', 'rejected_not_a_bug', 'needs_user_decision', 'deferred'] },
          what_changed: { type: 'string' },
          evidence: { type: 'string', description: '고치기 전과 뒤에 재현 명령을 돌린 실제 출력' },
        },
        required: ['id', 'status', 'evidence'],
      },
    },
    files_changed: { type: 'array', items: { type: 'string' } },
    public_api: { type: 'string', description: '새로 만든 공개 함수의 서명과 반환 형식(있으면)' },
    decisions: { type: 'array', items: { type: 'string' }, description: '명세에 없어 스스로 정한 것과 근거' },
    test_command: { type: 'string' },
    test_output_tail: { type: 'string' },
    not_verified: { type: 'array', items: { type: 'string' } },
  },
  required: ['module', 'handled', 'files_changed', 'decisions', 'test_command', 'test_output_tail', 'not_verified'],
}

const SPLIT_FIX = `
당신은 plantimg/split.py(붙은 물체 분리) 수정 담당입니다.
읽을 것: docs/SPEC.md 5.3, 5.4, 8장. plantimg/split.py 전체와 tests/unit/test_split_*.py.
${BASE}
[내 파일] plantimg/split.py, tests/unit/test_split_*.py, tools/bench_split.py

[처리할 문제: ${FINDINGS} 에서 module 이 'split' 인 bug·missing_test 전부]
- 'S-01'(명세 대조 검증자, 세 원이 겹친 삼각형 덩어리를 하나로 남김: ${S}/verifier/three_probe2.py, three_probe.py)
- 'S-01'(split 검증자, 가는 조각이 두 굵은 조각을 이어 하나로 합침: ${S}/review_split/t3_sliver_min.py, t3_bridge.py, t3_sliver2.py 4000)
- 'S-02'(스레드와 warnings 필터: ${S}/review_split/t5_threads.py default / error)
- 'S-03'(구멍이 3개 이상인 한 알이 나뉨: ${S}/review_split/t3_holes.py 200)
- 'S-08'(V 자·깊은 겹침 쌍을 못 나누는 한계를 '알려진 동작' 시험으로 고정: t3_vshape.py)
- 'S-09'(영상 테두리에 잘린 맞닿은 쌍: t1_border_pair.py)
같은 이름 S-01 이 둘이므로 결과의 id 는 'spec-integration/S-01', 'split-attack/S-01' 처럼 검증자 이름을 붙이세요.

[참고: 이전 수정자가 도중에 끊긴 작업]
${PATCH} 는 이전 수정자가 split.py 를 고치다 끊긴 변경입니다(되돌려 두었습니다). 이 패치를 적용한 상태에서는 tests/unit/test_split_shapes.py::test_symmetric_pair_is_split_at_the_neck[overlapping-side_by_side] 가 실패했습니다. 쓸 만한 생각(가는 조각을 한 이웃에만 붙이기 등)은 가져다 써도 되지만, 그대로 적용하지 말고 각 부분을 이해하고 검증해서 쓰세요. 이 패치는 scikit-image 의 비공개 함수(skimage.morphology._grayreconstruct)를 불러 쓰는데, 판이 바뀌면 깨지므로 피하세요.

[S-02 에 대해] 지금 고정 판의 numpy(2.4.6)에서는 그 DeprecationWarning 이 나지 않을 수 있습니다. 그래도 호출마다 warnings.catch_warnings 로 전역 필터를 저장·복원하는 것은 스레드 안전하지 않으므로 없애세요. (가) 모듈을 불러올 때 한 번, 그 메시지와 skimage 모듈에 한정한 필터를 거는 방식, 또는 (나) 경고를 내지 않는 자체 재구성 중에서 고르고 근거를 적으세요. 시험: 8스레드 동시 호출에서 결과가 한 줄 실행과 같음, 호출 전후 warnings.filters 가 같음, python -W error 에서 예외 없음.

[지켜야 할 것: 고친 뒤 모두 다시 확인]
- check_cuts=False 경로(ImageJ 규칙 이식)는 그대로여야 합니다: tests/unit/test_split_imagej_port.py 가 통과하고, 무작위 마스크 2000개 이상에서 수정 전(git show HEAD:plantimg/split.py 를 ${S}/split_fix/split_before.py 로 저장해 불러 씀)과 check_cuts=False 결과가 픽셀 단위로 같아야 합니다.
- 한 알이 나뉘지 않는 비율이 나빠지면 안 됩니다: 수정 전과 후를 같은 시드로 비교하세요(콩팥 모양, 두께가 고르지 않은 고리, 사각 틀, 가장자리가 거친 직사각형·타원, 구멍 1~10개인 낟알, 600·300 dpi 크기). 표로 적으세요.
- 맞닿은 쌍의 분리율과 넓이 오차(대칭 쌍 2 % 이내)도 수정 전과 후를 표로.
- 문턱 상수(_MIN_NOTCH_DEPTH 2.0, _NOTCH_DEPTH_RATIO 0.10, _MIN_PIECE_HALF_WIDTH 1.5)는 바꾸지 마세요. 사용자 결정 사항(S-05)입니다. 바꿔야만 풀리는 문제면 needs_user_decision.
- 각 버그마다 회귀 시험(저장된 .npy 입력은 시험 파일 안에서 numpy 로 다시 만들 수 있게 하거나 작은 배열을 코드에 넣으세요. tests/fixtures 는 쓰지 마세요).
- tools/bench_split.py 의 시간이 크게 늘지 않았는지(기준: 4960×7016 낟알 300개 약 1.5초).
`

const PIPELINE = `
당신은 코어 흐름을 한 함수로 묶는 담당입니다. SPEC 3장의 흐름(사진 → 축척 → 물체 분리 → 붙은 물체 분리 → 형태 계측 / 색 범주 비율)을 엔진 쪽 함수로 만들어, 화면(Phase 4)과 일괄 처리(Phase 7)가 같은 순서를 쓰게 합니다.
읽을 것: docs/SPEC.md 3, 4, 5(전체), 6, 9, 10, 11장. plantimg 의 공개 함수 독스트링(api.py, measure.py, segment.py, split.py, ratio.py, scale.py, io.py). tests/integration/test_core_pipeline.py 와 tests/integration/README.md.
${BASE}
[내 파일] plantimg/pipeline.py, tests/unit/test_pipeline_*.py, tests/integration/test_core_pipeline.py, tests/integration/README.md
(plantimg/api.py 는 고치지 마세요. 화면이 무엇을 부를지는 사용자 결정 사항입니다.)

[처리할 문제: ${FINDINGS} 에서]
- 'I-01'(종자 기본값의 구멍 메우기 뒤에 분리하면 맞닿은 세 알 사이에 갇힌 배경이 메워져 낟알이 합쳐짐: ${S}/verifier/three_probe4.py, three_probe3.py, 그리고 xfail 시험 test_세_알_묶음은_종자_기본값에서도_셋으로_나뉘어야_한다)
- 'G-01'(네 변에 밝은 띠가 있으면 물체 0개: ${S}/verifier/frame_probe.py)
- 'O-01'(가장자리 제외를 분리 앞에 하면 테두리 낟알과 맞닿은 안쪽 낟알도 빠짐: ${S}/verifier/edge_flow.py 등)
- 'O-02'(분리로 생긴 조각이 최소 면적보다 작아도 남음: ${S}/verifier/order_probe.py)

[만들 것: plantimg/pipeline.py]
기본 순서는 ImageJ 에서 'Watershed 뒤 Analyze Particles' 를 할 때의 뜻을 따릅니다(SPEC 4장: 기본 정의는 ImageJ Analyze Particles. 5.3: Exclude on edges). 곧 분리를 먼저 하고, 가장자리 제외·구멍 메우기·크기 거르기는 '최종 물체마다' 적용합니다.
1) 입력 마스크(True = 물체)에서 최소 면적보다 작은 8-연결 조각(잡티)을 먼저 뺍니다(따로 떨어진 조각이라 분리 결과에 영향이 없습니다. 속도를 위해서).
2) 분리가 켜져 있으면 split_touching_info(구멍을 메우지 않은 마스크), 꺼져 있으면 label_objects.
3) 구멍 처리: 원래 마스크의 구멍(테두리와 이어지지 않은 4-연결 배경 조각)마다, 그 구멍에 맞닿은(8-이웃) 물체 픽셀의 라벨이 하나뿐이면 그 물체의 구멍이고, 둘 이상이면 물체 사이에 갇힌 틈 또는 안에 든 다른 물체를 둘러싼 공간입니다. 구멍 메우기가 켜져 있으면 '라벨 하나뿐인 구멍'만 그 라벨로 채웁니다. 분리선 픽셀(원래 물체였다가 0 이 된 곳)은 구멍이 아니므로 그대로 0 입니다.
4) 가장자리 제외가 켜져 있으면 영상 테두리에 닿은 최종 물체를 뺍니다.
5) 최소 면적(구멍 처리 뒤 넓이) 미만인 최종 물체를 뺍니다.
6) 남은 물체를 래스터 순서(measure.label_objects 와 같은 규칙)로 1부터 다시 번호 매깁니다. measure_labels(labels) 의 순서·값이 measure_objects(labels > 0) 와 같아야 합니다(분리선이 있으므로 성립. 구멍을 채운 뒤에도 성립하는지 시험).
반환에는 최소한 다음이 있어야 합니다: 라벨 영상(int32, 0 = 배경), 물체별 주의 표시(분리로 생긴 물체 'split', 테두리에 닿았지만 제외를 끈 경우 'edge'), 뺀 물체 목록(원래 위치·넓이·까닭: 'edge', 'small'. QA 그림과 화면에서 보여 주기 위해), 사용한 매개변수 전부를 담은 분석 조건 dict(SPEC 3장 '모든 단계의 매개변수는 분석 조건 기록에 남긴다', 11장 분석조건.json).
레시피 기본값(SPEC 5.3 표: 종자 / 잎 / 줄기 단면)을 상수로 두되, segment.POSTPROCESS_DEFAULTS 와 값이 다르면 그 까닭을 적으세요. 최소 면적은 px 와 mm²(축척이 있을 때) 둘 다로 줄 수 있게 하되 기본값은 지금의 50 px 를 그대로 둡니다(해상도에 맞춘 기본값은 사용자 결정 사항 SG-01).
그 위에 사진 한 장 단위의 함수도 만드세요: RGB 영상과 (표본색 dict 또는 자동 임계값 설정), 축척(mm/px 또는 None), 레시피 이름·덮어쓸 설정을 받아 → classify_by_samples 또는 segment_auto → 배경 아닌 마스크 → 위 흐름 → measure_labels(mm) → (표본색이 있으면) category_ratios·mean_color 까지 한 번에 돌려줍니다. 이름과 반환 형식은 직접 정하고 독스트링에 적으세요. 축척이 없으면 px 로 내고 분석 조건에 '축척 없음'을 남깁니다(SPEC 10장).
기존 segment.postprocess 는 고치지 않습니다(다른 파일). 대신 pipeline.py 독스트링에 '분리를 할 때는 postprocess 를 먼저 부르지 말고 이 흐름을 쓰라'고 적고 그 까닭(I-01, G-01, O-01)을 적으세요.

[시험]
- I-01, G-01, O-01, O-02 재현 장면을 새 흐름으로 돌린 회귀 시험(합성 영상의 정답 개수·넓이로 확인).
- 구멍 처리: 반사광 구멍 있는 한 알(채움), 맞닿은 세 알 사이의 틈(안 채움), 고리 안에 든 다른 물체(바깥 물체에 넣지 않음, 별개 물체로 셈), 테두리에 닿은 물체의 구멍 안 물체, 구멍이 분리선과 맞닿은 경우.
- 켜고 끄는 설정 조합(분리·메우기·가장자리·최소 면적) 16가지에서 결과가 정의와 맞는지.
- mm 결과 = px 결과 × 축척(면적은 제곱), 같은 입력 두 번 → 같은 결과.
- tests/integration/test_core_pipeline.py 의 xfail 시험이 '종자 기본값 흐름'을 뜻하면 새 흐름을 부르게 바꾸고 xfail 표시를 지우세요. 예전 순서(postprocess → split)에서 생기는 현상은 지우지 말고 일반 시험(현상을 고정하는 시험)으로 남기세요. README.md 도 맞게 고치세요.
- 9900×14000 합성 영상 한 장으로 사진 단위 함수 전체를 pytest 밖에서 한 번 돌려 단계별 시간과 최대 메모리를 적으세요(1차에서 같은 흐름을 손으로 묶었을 때 27초, 2.2 GB).
다른 에이전트가 split.py 를 동시에 고치고 있습니다. 서명(split_touching_info(mask) -> (labels, info))은 바뀌지 않습니다.
`

const ACCEPT_FIX = `
당신은 임시 수용 테스트(tests/acceptance) 보강 담당입니다. 이 폴더는 구현과 독립된 검수 기준이므로, 1차 작성자와 같은 규칙을 지킵니다: plantimg/ 의 구현 파일(api.py 외)은 읽지 마세요. 기대값의 출처는 (가) 합성 영상의 정답, (나) 정의에서 직접 계산한 값, (다) SPEC 에 적힌 숫자뿐이며 출처를 주석으로 적습니다.
읽을 것: docs/SPEC.md 4, 5, 6, 8장, tests/acceptance/README.md 와 그 폴더 전체.
${BASE}
[내 파일] tests/acceptance/**

[처리할 문제: ${FINDINGS} 에서]
- 'T-01': PYTHONIOENCODING=cp949 ${PY} -m tests.acceptance.synth 가 UnicodeEncodeError 로 멈춤. 폴더 안 모든 print·예외 문구를 cp949 로 출력 가능한 문자로(같은 방식으로 확인).
- 'S-10': SPEC 5.4 의 '한 알(직사각형·오목한 낟알·고리 포함)은 나뉘지 않는다' 를 더 엄격히: 기울인 400×150 직사각형(여러 각도), 오목부가 뚜렷한 낟알, 바깥 600×540 고리(SPEC F09 크기. 구멍 크기는 명세에 없으므로 두 가지 이상), 300 dpi 크기(약 59×35 px)의 맞닿은 쌍. 단 '가장자리가 거친 낟알'과 '깊게 파인 콩팥 모양'처럼 명세가 직접 요구하지 않는 모양은 넣지 마세요(분리 방식은 사용자 결정 사항 S-04).
- 'AT-01': 번짐·잡음 허용오차가 실제 크기·검정 배경에서 넘는 현상(${S}/review_color_io/t5_sample_noise.py, t6_blur.py)은 가장 가까운 표본색 방식의 성질(사용자 결정 사항 S-01)이므로 통과 기준으로 넣지 말고, '알려진 한계' 기록 시험으로 넣으세요: pytest.mark.xfail(strict=False, reason=…) 로 두거나 오차 수치를 출력만 하는 시험. 어느 쪽인지와 까닭을 README 에 적으세요.
README.md 의 가정 목록과 '묶음의 tests/golden 이 오면 먼저 대조할 목록'을 갱신하세요.
끝나면 ${PY} -m pytest tests/acceptance -q 와 cp949 재현 명령의 출력을 적으세요. 구현이 새 시험을 통과하지 못하면 기대값을 바꾸지 말고 그대로 보고하세요(명세에서 나온 기대값이면 구현 쪽 문제입니다).
`

const QA_BUILDER = `
당신은 docs/PROMPTS.md 의 Phase 3 의 3번(QA 그림)을 맡았습니다. 물체 분리 결과를 윤곽과 번호로 그려 사람이 눈으로 확인하게 하는 도구입니다.
읽을 것: docs/SPEC.md 3장, 5장, 11장(QA 그림), docs/PROMPTS.md Phase 3. 그리고 plantimg/pipeline.py(방금 만들어진 흐름 함수)와 plantimg 공개 함수 독스트링.
${BASE}
[내 파일] plantimg/qa.py, tools/phase3_qa.py, tests/unit/test_qa_*.py

[plantimg/qa.py]
- draw_qa(rgb, labels, *, numbers=True, flags=None, excluded=None, category_labels=None, category_names=None, category_colors=None, alpha=0.35, line_width=None) -> (H, W, 3) uint8 RGB. (인자 이름은 pipeline 의 반환에 맞게 조정해도 됩니다.)
  원본 위에 물체마다 바깥 윤곽선과 번호(라벨 번호, 물체 안쪽의 보이는 곳)를 그립니다. 주의 표시(분리된 물체, 테두리에 닿음)는 윤곽 색을 달리하고, 뺀 물체(가장자리·작은 것)는 점선 또는 흐린 색으로 구별합니다. category_labels 가 있으면 색 범주를 반투명으로 겹칩니다(배경 범주는 칠하지 않음).
  선 굵기와 글자 크기는 영상 크기에 맞춰 정합니다(600×400 부터 9900×14000 까지 보이게). 숫자는 cv2.putText 로(한글 글꼴 파일이 아직 없어 그림 안 글자는 숫자·영문만. 독스트링에 적기). 색은 파일 맨 위 상수로 모읍니다(docs/DESIGN.md 가 없어 임시 색. 사용자의 그림 색 규정이 있으면 그것을 따르되 어두운·밝은 배경 모두에서 보이게 선에 테두리를 두르세요).
  원본 배열을 바꾸지 않습니다. 계측값은 건드리지 않습니다.
- make_preview(rgb, max_side) -> 화면용 축소본. 계측은 항상 원본에서 한다는 점을 독스트링에.

[tools/phase3_qa.py]
- 사용: ${PY} tools/phase3_qa.py [입력 폴더] [--out results/phase3_QA]
- 입력 폴더를 주지 않으면 samples/ 가 있을 때 그것을, 없으면 합성 시범 영상 세 장(검정 배경 현미 스캔 600 dpi: 낟알 40개 안팎, 맞닿은 쌍과 세 알 묶음, 테두리에 닿은 것, 반사광 구멍, 잡티 / 흰 배경의 잎 / 밝은 배경의 염색 줄기 단면)을 results/phase3_demo_input/ 에 만들어 씁니다. 합성 영상이라는 것을 출력과 표에 분명히 적으세요.
- 사진마다 pipeline 의 사진 단위 함수로 처리(사용자 표본이 없으므로 자동 임계값. 줄기 단면은 SPEC 5.2 의 함정 때문에 자동 임계값이 틀릴 수 있으니 그 경우 그대로 두고 이상하다고만 적기) → QA 그림을 <out>/<원본 이름>_QA.jpg 로 저장(write_image).
- 표준 출력과 <out>/phase3_summary.csv(utf-8-sig)에 표: 파일, 합성 여부, 크기(px), dpi, 물체 수, 분리로 생긴 물체 수, 뺀 물체 수(가장자리·작은 것), 걸린 시간(초), 이상해 보이는 점.
- 한 장이 실패해도 나머지는 계속하고 실패 목록을 끝에. 입력 폴더에는 아무것도 쓰지 않습니다. 결과는 results/ 아래에만.
- '이상해 보이는 점' 칸은 기계적으로 알 수 있는 것만(물체 0개, 한 물체가 영상 넓이의 30 % 초과, 분리된 물체가 절반 이상, 합성 정답 개수와 다름 등). 고치지 마세요(PROMPTS Phase 3 의 4번).

[시험과 확인] draw_qa 가 원본을 바꾸지 않음, 모양·dtype, 윤곽 픽셀이 물체 경계 근처에만, flags·excluded·범주 겹치기, 물체 없는 영상, make_preview 크기. tools/phase3_qa.py 를 실제로 돌려 표를 결과에 그대로 넣고, QA 그림 세 장을 직접 열어(Read 로 영상 보기) 윤곽·번호·표시가 제자리에 있는지 눈으로 본 내용을 적으세요. 합성 정답 개수와 물체 수가 다르면 그 차이도.
`

const QA_SCHEMA = {
  type: 'object',
  properties: {
    files_written: { type: 'array', items: { type: 'string' } },
    summary_table: { type: 'string', description: 'tools/phase3_qa.py 를 실제로 돌린 표 출력 그대로' },
    visual_check: { type: 'string', description: 'QA 그림을 직접 열어 본 내용' },
    qa_image_paths: { type: 'array', items: { type: 'string' } },
    test_command: { type: 'string' },
    test_output_tail: { type: 'string' },
    odd_results: { type: 'array', items: { type: 'string' } },
    not_verified: { type: 'array', items: { type: 'string' } },
  },
  required: ['files_written', 'summary_table', 'visual_check', 'qa_image_paths', 'test_command', 'test_output_tail', 'odd_results', 'not_verified'],
}

const FINDINGS_SCHEMA = {
  type: 'object',
  properties: {
    reviewer: { type: 'string' },
    checks_run: { type: 'array', items: { type: 'string' }, description: '돌린 검사와 건수·수치' },
    regressions_vs_before: { type: 'string', description: '수정 전(HEAD) 과 비교한 표' },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          module: { type: 'string', enum: ['split', 'pipeline', 'qa', 'acceptance_tests', 'other'] },
          severity: { type: 'string', enum: ['bug', 'regression', 'missing_test', 'decision_for_user', 'note'] },
          title: { type: 'string' },
          repro: { type: 'string' },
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

const REVIEW_RULES = `
[검증자 규칙]
- 당신은 구현자가 아닙니다. plantimg/ 와 tests/ 는 읽기만 합니다. 작업은 ${S}/ 아래 내 폴더에서만.
- 수정 전 상태는 git 의 HEAD 입니다(이번 단계의 변경은 아직 커밋되지 않았습니다). git diff 로 변경을 보고, 비교가 필요하면 git show HEAD:<파일> 로 수정 전 파일을 내 폴더에 저장해 불러 쓰세요. git checkout·stash·reset 은 하지 마세요(작업 폴더를 바꿉니다).
- 모든 finding 에는 직접 돌린 재현 명령과 실제 출력이 있어야 합니다. 실행으로 보이지 못한 의심은 not_verified 에.
- severity: bug(틀린 값·예외), regression(수정 전에는 맞던 것이 틀려짐), missing_test, decision_for_user, note. 코드 스타일은 보고하지 않습니다. 문제가 없으면 없다고 보고하세요.
`

const V_SPLIT = `
당신은 이번에 고친 plantimg/split.py 를 공격하는 독립 검증자입니다. 수정자의 보고를 믿지 마세요.
읽을 것: docs/SPEC.md 5.4. git diff -- plantimg/split.py tests/unit/test_split_*.py.
${BASE}${REVIEW_RULES}
[할 일]
1) ${FINDINGS} 의 split 문제 재현 명령(${S}/review_split/t3_sliver_min.py, t3_bridge.py, t3_sliver2.py 4000, t5_threads.py default·error, t3_holes.py 200, t3_vshape.py, t1_border_pair.py, t3_acceptance_shapes.py, ${S}/verifier/three_probe.py, three_probe2.py)을 모두 다시 돌려 고쳐졌는지 표로.
2) 회귀: 수정 전(HEAD) split.py 와 지금 것을 같은 시드로 비교. (가) check_cuts=False 경로 픽셀 일치(무작위 마스크 3000개 이상), (나) 한 알이 쪼개지는 비율(타원·기울인 400×150 직사각형·콩팥·고르지 않은 고리·사각 틀·가장자리 거친 낟알, 600·300 dpi 크기, 구멍 0~10개), (다) 맞닿은 쌍(끝-끝, 옆-옆, 비스듬히, 크기 다름, 세 알 일렬·삼각형, 테두리에 잘린 쌍) 분리율과 넓이 오차. 나빠진 칸이 있으면 regression.
3) 불변식 fuzz 5000개 이상: dtype int32, 0 = 배경, 배경이 물체로 바뀌지 않음, 사라진 픽셀은 경계선뿐, (labels>0) 8-연결 성분과 라벨 일대일, 래스터 순서, info 가 labels 와 맞음, 같은 입력 같은 출력, 입력 배열 불변.
4) 스레드: 8스레드 동시 호출, python -W error, warnings.filters 전후 동일. Python 3.11 환경(${PY311})에서도 tests/unit/test_split_*.py 를 돌리기.
5) 속도: tools/bench_split.py 기본 실행, 수정 전과 비교(수정 전은 내 폴더에 복사한 split_before 로).
`

const V_PIPE = `
당신은 새 흐름 함수(plantimg/pipeline.py)와 QA 그림 도구(plantimg/qa.py, tools/phase3_qa.py), 보강된 수용 테스트를 공격하는 독립 검증자입니다.
읽을 것: docs/SPEC.md 3, 4, 5, 6, 10, 11장. git status 와 git diff 로 이번 변경 전체.
${BASE}${REVIEW_RULES}
[할 일]
1) ${FINDINGS} 의 I-01, G-01, O-01, O-02 장면을 새 흐름으로 다시 돌려 고쳐졌는지(${S}/verifier/three_probe3.py, three_probe4.py, frame_probe.py, order_probe.py, edge_flow.py 를 새 흐름 함수를 부르게 내 폴더에서 고쳐 돌리기).
2) 흐름의 정의를 독립적으로 다시 구현(내 폴더에, BFS 와 무식한 방법으로)해서 무작위 합성 장면 1000개 이상에서 비교: 구멍 처리(라벨 하나뿐인 구멍만 채움), 가장자리 제외(최종 물체 기준), 최소 면적(구멍 처리 뒤 넓이), 번호 순서, 뺀 물체 목록, 주의 표시. 설정 16조합 모두.
3) 분석 조건 dict 에 실제로 쓴 매개변수가 빠짐없이 들어가는지(SPEC 3장), 축척 없음 표시(SPEC 10장), mm 환산, 같은 입력 같은 출력.
4) 사진 단위 함수: 한글·공백·괄호 경로의 600 dpi PNG 장면으로 read_image → read_dpi → 사진 단위 함수까지, 합성 정답(낟알 수·넓이)과 비교. 표본색 방식과 자동 임계값 방식 둘 다.
5) QA: ${PY} tools/phase3_qa.py 를 내 폴더를 --out 으로 주어 다시 돌리고(results/ 를 건드리지 않게), 만든 QA 그림을 직접 열어(Read) 윤곽·번호·표시가 제자리인지. 원본 배열 불변, 입력 폴더에 쓰지 않음(입력 폴더의 파일 목록과 SHA-256 을 전후 비교), 한 장이 실패해도 계속하는지(깨진 파일 하나를 섞은 입력 폴더로).
6) 수용 테스트: cp949 재현 명령(PYTHONIOENCODING=cp949 ${PY} -m tests.acceptance.synth), 새로 넣은 모양 시험이 명세에서 나온 기대값인지(구현 출력을 베낀 흔적이 없는지) 읽어서 확인.
7) 전체: ${PY} -m pytest -q 와 ${PY311} -m pytest -q -p no:cacheprovider.
`

const fixPrompt = (mod, own, items) => `
당신은 ${mod} 의 재수정 담당입니다. 독립 검증자가 이번 단계의 변경에서 아래 문제를 보고했습니다. 재현되는 것만 가장 작게 고치세요.
${BASE}
[내 파일] ${own}
[규칙] 항목마다 재현 명령을 먼저 돌려 확인. 재현 안 되면 rejected_not_reproducible, 검증자 기대가 틀렸으면(명세·ImageJ 소스 근거) rejected_not_a_bug, 명세가 정하지 않았고 결과가 달라지는 선택이면 needs_user_decision. bug·regression 은 고치고 회귀 시험을 더하고, missing_test 는 시험만. 끝나면 ${PY} -m pytest -q 전체 출력 끝부분.
[보고된 문제]
${JSON.stringify(items, null, 1)}
`

const OWN = {
  split: 'plantimg/split.py, tests/unit/test_split_*.py, tools/bench_split.py',
  pipeline: 'plantimg/pipeline.py, tests/unit/test_pipeline_*.py, tests/integration/**',
  qa: 'plantimg/qa.py, tools/phase3_qa.py, tests/unit/test_qa_*.py',
  acceptance_tests: 'tests/acceptance/** (구현 파일은 읽지 않는 규칙 유지)',
}

// ---------------- Fix ----------------
phase('Fix')
// QA 도구는 pipeline 이 끝나야 만들 수 있으므로, pipeline 뒤에 이어 붙이고 split·수용 테스트는 동시에 돌립니다.
const [splitFix, pipeChain, acceptFix] = await parallel([
  () => agent(SPLIT_FIX, { label: 'fix:split', phase: 'Fix', schema: FIX_SCHEMA, effort: 'high' }),
  () => agent(PIPELINE, { label: 'build:pipeline', phase: 'Fix', schema: FIX_SCHEMA, effort: 'high' })
        .then(p => agent(QA_BUILDER, { label: 'build:qa-figures', phase: 'Build', schema: QA_SCHEMA, effort: 'high' })
          .then(q => ({ pipeline: p, qa: q }))),
  () => agent(ACCEPT_FIX, { label: 'fix:acceptance', phase: 'Fix', schema: FIX_SCHEMA }),
])
const pipeFix = pipeChain ? pipeChain.pipeline : null
const qa = pipeChain ? pipeChain.qa : null
if (!splitFix) log('split 수정 결과가 돌아오지 않았습니다')
if (!pipeFix) log('pipeline 결과가 돌아오지 않았습니다')
if (!qa) log('QA 도구 결과가 돌아오지 않았습니다')
if (!acceptFix) log('수용 테스트 보강 결과가 돌아오지 않았습니다')

// ---------------- Verify ----------------
phase('Verify')
const verdicts = (await parallel([
  () => agent(V_SPLIT, { label: 'verify:split', phase: 'Verify', schema: FINDINGS_SCHEMA, effort: 'high' }),
  () => agent(V_PIPE, { label: 'verify:pipeline-qa', phase: 'Verify', schema: FINDINGS_SCHEMA, effort: 'high' }),
])).filter(Boolean)
const vf = verdicts.flatMap(v => (v.findings || []).map(f => ({ ...f, id: `${v.reviewer}/${f.id}` })))
const toFix = vf.filter(f => ['bug', 'regression', 'missing_test'].includes(f.severity))
log(`검증 보고 ${vf.length}건, 고칠 것 ${toFix.length}건(버그 ${vf.filter(f => f.severity === 'bug').length}, 회귀 ${vf.filter(f => f.severity === 'regression').length}, 시험 없음 ${vf.filter(f => f.severity === 'missing_test').length})`)

// ---------------- Refix ----------------
phase('Refix')
const groups = Object.keys(OWN).map(m => ({ m, items: toFix.filter(f => f.module === m) })).filter(g => g.items.length)
const other = toFix.filter(f => !OWN[f.module])
if (other.length) log(`담당 모듈이 없는 보고 ${other.length}건은 고치지 않고 넘깁니다`)
const refixes = (await parallel(groups.map(g => () =>
  agent(fixPrompt(g.m, OWN[g.m], g.items), { label: `refix:${g.m} (${g.items.length}건)`, phase: 'Refix', schema: FIX_SCHEMA, effort: 'high' })
))).filter(Boolean)

// ---------------- Confirm ----------------
phase('Confirm')
const confirm = await agent(`
당신은 마지막 확인 담당입니다. 아무 파일도 고치지 마세요(${S}/confirm2/ 에 임시 파일만).
${BASE}
1) ${PY} -m pytest -q 와 ${PY311} -m pytest -q -p no:cacheprovider 전체. 마지막 줄과 실패·xfail 목록. 실패가 있으면 원인 한 줄씩.
2) 아래 검증 보고마다 재현 명령을 다시 돌려 지금 상태를 판정(fixed_confirmed / still_reproduces / rejected_confirmed / needs_user_decision / test_added_confirmed / could_not_check).
3) tools/bench_measure.py, tools/bench_split.py, tools/bench_segment.py 기본 실행 시간.
4) plantimg/*.py, tools/*.py, tests/**/*.py 전체 ast.parse(feature_version=(3,11)).
5) ${PY} tools/phase3_qa.py 를 기본값으로 한 번 돌려 results/phase3_QA/ 에 결과가 생기는지와 표.
6) PYTHONIOENCODING=cp949 로 tools/*.py 와 python -m tests.acceptance.synth 를 돌려 인코딩 오류가 없는지.
7) residual_risks 에 사실만.
[검증 보고]
${JSON.stringify(toFix.map(f => ({ id: f.id, module: f.module, severity: f.severity, title: f.title, repro: f.repro })), null, 1)}
[재수정 결과]
${JSON.stringify(refixes.map(r => ({ module: r.module, handled: r.handled })), null, 1)}
`, {
  label: 'confirm:all', phase: 'Confirm', effort: 'high',
  schema: {
    type: 'object',
    properties: {
      pytest_313: { type: 'string' },
      pytest_311: { type: 'string' },
      per_finding: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, status: { type: 'string' }, evidence: { type: 'string' } }, required: ['id', 'status', 'evidence'] } },
      benches: { type: 'string' },
      py311_syntax: { type: 'string' },
      phase3_qa_table: { type: 'string' },
      cp949: { type: 'string' },
      residual_risks: { type: 'array', items: { type: 'string' } },
    },
    required: ['pytest_313', 'pytest_311', 'per_finding', 'benches', 'py311_syntax', 'phase3_qa_table', 'cp949', 'residual_risks'],
  },
})

return { splitFix, pipeFix, qa, acceptFix, verdicts, toFixCount: toFix.length, refixes, confirm }
