export const meta = {
  name: 'plantimg-core-verify-fix',
  description: 'plantimg 코어 엔진을 구현과 독립된 네 관점으로 검증하고, 재현되는 문제만 모듈별로 고친 뒤 다시 확인한다',
  whenToUse: '코어 엔진(Phase 1~3) 구현 뒤, 커밋 전에 명세 대조와 독립 교차검증이 필요할 때',
  phases: [
    { title: 'Review', detail: '독립 이식본 차분 시험 / 명세 대조·통합 / 분리 공격 / 색·입출력 공격' },
    { title: 'Fix', detail: '재현되는 문제만 모듈별로 수정, Phase 3 QA 그림 도구 추가' },
    { title: 'Confirm', detail: '모든 재현 명령과 전체 테스트를 다시 실행' },
  ],
}

const A = args || {}
const ROOT = A.root || '/home/user'
const PY = A.py || `${ROOT}/.venv/bin/python`
const IJ = A.ijSrc || '/tmp/claude-0/s/803465501770/scratchpad/ij-src-full'
const SCRATCH = A.scratch || '/tmp/claude-0/s/803465501770/scratchpad'
const REFPROJ = A.refproj || `${SCRATCH}/acceptance/refproj`

const BASE = `
[공통 조건]
- 프로젝트 루트는 ${ROOT} 입니다. ${ROOT}/CLAUDE.md 와 ${ROOT}/docs/SPEC.md 의 지정된 장을 먼저 읽으세요.
- 파이썬은 ${PY} 만 씁니다(3.13. 사용자 PC 는 3.11 일 수 있어 3.11 문법까지만). 패키지를 설치하지 마세요.
- 현재 상태: 코어 엔진(Phase 1~3)이 구현돼 있고 ${PY} -m pytest -q 가 788개 통과합니다(tests/unit 709 + tests/acceptance 79).
- 묶음에서 빠진 것: tests/golden, tests/fixtures, tools/reference, samples, docs/DESIGN.md, docs/REFERENCES.md. 이 이름의 폴더·파일을 만들지 마세요.
- ImageJ 는 실행할 수 없습니다(java 로 ImageJ jar 실행이 이 세션에서 권한 정책으로 거부됨). 시도하지 마세요. ImageJ 1.54p 자바 소스 전체를 읽을 수 있습니다: ${IJ}/ij/... (읽기 전용).
- 같은 작업 폴더에서 다른 에이전트가 동시에 일합니다. 아래 [내 파일] 밖의 파일은 만들지도 고치지도 마세요. git add / git commit 금지.
- 수치는 실행해서 확인하고, 확인하지 못한 것은 그대로 적으세요. 임시 파일은 ${SCRATCH}/ 아래 내 이름의 폴더에.
- 주석·문구는 한국어 존댓말.
`

const REVIEW_RULES = `
[검증자 규칙]
- 당신은 구현자가 아닙니다. plantimg/ 와 기존 테스트는 읽기만 합니다. 고치는 것은 다음 단계의 다른 에이전트가 합니다.
- 보고할 것: (1) 틀린 결과를 내는 버그, (2) docs/SPEC.md 의 요구가 빠졌거나 다르게 구현된 곳, (3) 테스트가 없는 경계 사례, (4) 사용자가 정해야 할 설계 결정. 코드 스타일·이름·주석 취향은 보고하지 않습니다.
- 모든 finding 에는 직접 실행한 재현 명령(한 줄 또는 ${SCRATCH} 아래 스크립트 경로)과 실제 출력이 있어야 합니다. 실행으로 보이지 못한 의심은 finding 이 아니라 not_verified 에 적으세요.
- severity: 'bug'(틀린 값·예외·명세 위반 동작), 'spec_gap'(명세 요구 누락), 'missing_test'(동작은 맞지만 시험이 없는 경계 사례), 'decision_for_user'(명세가 정하지 않았고 결과에 영향을 주는 선택), 'note'(참고).
- module 은 문제를 고칠 파일 기준으로 고릅니다: measure(plantimg/measure.py, _measure_imagej.py), split(split.py), segment(segment.py, color.py, ratio.py), io_scale(io.py, scale.py), api_integration(api.py 와 모듈 사이 연결), acceptance_tests(tests/acceptance).
- 문제가 없으면 없다고 보고하세요. 억지로 만들지 마세요. 대신 무엇을 몇 건 돌려 봤는지 checks_run 에 수치로 적으세요.
`

const FINDINGS_SCHEMA = {
  type: 'object',
  properties: {
    reviewer: { type: 'string' },
    checks_run: { type: 'array', items: { type: 'string' }, description: '돌려 본 검사와 건수·결과 수치' },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string', description: '짧은 식별자. 예: M-01' },
          module: { type: 'string', enum: ['measure', 'split', 'segment', 'io_scale', 'api_integration', 'acceptance_tests'] },
          severity: { type: 'string', enum: ['bug', 'spec_gap', 'missing_test', 'decision_for_user', 'note'] },
          title: { type: 'string' },
          spec_ref: { type: 'string', description: 'SPEC 장·절 또는 ImageJ 소스 파일:줄' },
          repro: { type: 'string', description: '재현 명령 또는 스크립트 경로' },
          observed: { type: 'string', description: '실제 출력' },
          expected: { type: 'string', description: '기대 동작과 그 근거' },
          suggested_fix: { type: 'string' },
        },
        required: ['id', 'module', 'severity', 'title', 'repro', 'observed', 'expected'],
      },
    },
    files_written: { type: 'array', items: { type: 'string' } },
    not_verified: { type: 'array', items: { type: 'string' } },
  },
  required: ['reviewer', 'checks_run', 'findings', 'not_verified'],
}

const R_MEASURE = `
당신은 형태 계측의 독립 검증자입니다. 목표는 plantimg.api.measure_objects 가 ImageJ 1.54p 소스의 동작과 같은지를, 구현과 독립된 두 번째 이식본으로 가려내는 것입니다.
읽을 것: docs/SPEC.md 4장.
${BASE}${REVIEW_RULES}
[내 파일] tests/crosscheck/__init__.py, tests/crosscheck/ij_port_reference.py, tests/crosscheck/test_measure_differential.py, tests/crosscheck/README.md, tools/crosscheck_measure.py

[순서: 반드시 이 순서로]
1) plantimg/measure.py 와 plantimg/_measure_imagej.py 를 읽기 전에, 자바 소스만 보고 독립 이식본 tests/crosscheck/ij_port_reference.py 를 씁니다. 빠를 필요 없고 자바를 줄 단위로 따라가면 됩니다(픽셀 반복문 그대로). 따라갈 곳:
   - ${IJ}/ij/plugin/filter/ParticleAnalyzer.java : 훑는 순서, analyzeParticle(폭이나 높이가 1 인 물체의 갈래, PolygonFiller 마스크, floodFill = Include holes 꺼짐일 때 FloodFiller.particleAnalyzerFill), 측정값 저장.
   - ${IJ}/ij/gui/Wand.java : ParticleAnalyzer 가 쓰는 wandMode(LEGACY_MODE)에서의 autoOutline/traceEdge. 꼭짓점 순서와 시작점.
   - ${IJ}/ij/gui/PolygonRoi.java getTracedPerimeter, ${IJ}/ij/process/EllipseFitter.java, ${IJ}/ij/gui/Roi.java getFeretValues·getConvexHull·getFloatConvexHull, ${IJ}/ij/process/FloatPolygon.java, ${IJ}/ij/plugin/filter/Analyzer.java saveResults, ${IJ}/ij/process/ByteStatistics.java·ImageStatistics.java, ${IJ}/ij/process/ImageProcessor.java (setRoi, setMask, getMask), ${IJ}/ij/process/PolygonFiller.java, ${IJ}/ij/process/FloodFiller.java.
   - 자바의 자료형(int 넘침, float 와 double, Math.round)까지 그대로 따르세요.
2) 차분 시험: 무작위 마스크 3000개 이상(크기·밀도 다양, 구멍, 구멍 속 물체, 1픽셀 폭 선, 대각선 사슬, 테두리에 닿은 물체, 한 줄·한 픽셀 물체, 큰 덩어리, 타원·기울인 직사각형·오목한 모양)에서 plantimg.api.measure_objects 와 내 이식본을 물체 수, 순서, ImageJ 키 전부(Area, Perim., Major, Minor, Angle, Feret, MinFeret, FeretAngle, FeretX, FeretY, Circ., AR, Round, Solidity, X, Y, BX, BY, Width, Height)에서 비교합니다(상대오차 1e-9, 각도는 절대 1e-7). 다르면 가장 작은 재현 마스크로 줄이고, 자바 소스를 다시 읽어 어느 쪽이 맞는지 판정한 뒤 finding 으로 적으세요(내 이식본이 틀렸으면 고치고 다시 돌립니다).
3) 세 번째 이식본도 있습니다: ${REFPROJ} (수용 테스트 작성자가 plantimg 를 보지 않고 따로 쓴 확인용 구현). 불러올 수 있으면 세 구현을 함께 비교하고 결과를 checks_run 에 적으세요. 이 폴더는 읽기만 합니다.
4) 그다음에야 plantimg/_measure_imagej.py, measure.py 를 읽고, 차분 시험이 잡지 못하는 차이(큰 물체에서의 자바 int 넘침을 따르는지, 마지막 자리 반올림, mm 환산, RectL·RectW 의 동률 규칙, measure_labels 의 가정)를 자바와 대조하세요.
5) 구현자가 확인하지 못했다고 적은 것들을 소스로 판정하세요: (가) 폭이나 높이가 1 인 물체에서 ImageProcessor.setRoi 뒤 마스크가 있는지와 그때의 타원 값, (나) x·y 대칭 모양(정확히 45도)에서 EllipseFitter 의 0.000001 대체로 Major 가 작게 나온다는 주장(600×200 타원 45도에서 592.69)이 소스대로인지, (다) 한 줄 물체의 둘레가 가로와 세로에서 다르다는 주장.
6) 남길 것: tests/crosscheck/test_measure_differential.py (pytest 안에서는 고정 시드 300개 안팎, 5초 이내), tools/crosscheck_measure.py (개수를 인자로 받아 크게 돌리는 스크립트. 3000개 이상 돌린 출력 끝부분을 checks_run 에), tests/crosscheck/README.md (이 폴더가 무엇이고 왜 두 번째 이식본을 두는지).
SPEC 4장의 요구(키, 단위, 정의)와 measure.py 가 다른 곳도 finding 으로 적으세요.
`

const R_SPEC = `
당신은 명세 대조와 통합 검증자입니다. docs/PROMPTS.md 4절의 '검토' 지시와 같습니다: 명세의 요구가 빠진 곳과 테스트가 없는 경계 사례만 보고하고, 코드 스타일은 건너뜁니다.
읽을 것: docs/SPEC.md 3, 4, 5, 6, 8, 10, 13장 전체와 docs/PROMPTS.md 의 Phase 1~3(완료 기준 포함).
${BASE}${REVIEW_RULES}
[내 파일] tests/integration/__init__.py, tests/integration/test_core_pipeline.py, tests/integration/README.md

[할 일]
1) 요구 대조표: SPEC 3·4·5·6·8·10·13장과 PROMPTS Phase 1~3 에서 코어 엔진에 해당하는 요구를 하나씩 뽑아(문장 단위), 구현 위치(파일:함수)와 그것을 확인하는 테스트를 짝짓습니다. 구현이 없거나 다르거나 테스트가 없는 항목을 finding 으로 적으세요. Phase 4 이후의 일(화면, 레시피 JSON, 내보내기, 부분 영역 그리기)은 빠졌다고 적지 마세요.
2) 공개 함수 다섯 개(plantimg/api.py)의 서명과 반환이 SPEC 8장과 글자 그대로 맞는지 실행으로 확인하세요(반환 자료형, dtype, 모양, 키 철자, 실패 시 예외).
3) 통합 시험을 직접 쓰세요(tests/integration/test_core_pipeline.py, 10초 이내): 합성 '스캔' 영상(검정 배경, 낟알 여러 개, 맞닿은 쌍, 테두리에 닿은 낟알, 반사광 구멍, 잡티)을 한글·공백·괄호 경로에 600 dpi PNG 로 저장 → read_image → 축척(read_dpi → mm/px) → classify_by_samples(스포이트 표본) → 배경 아닌 마스크 → 후처리(종자 기본값) → split_touching → measure_objects(mm) → 범주 비율. 단계 사이에서 값이 어긋나는 곳을 찾으세요. 특히:
   - split_touching 의 라벨과 measure_objects(labels > 0) 의 물체가 같은 순서·같은 픽셀인지(measure_labels 의 'Label' 과 label_objects 순서).
   - classify_by_samples 의 labels 가 uint8 일 때 뒤 단계의 산술이 값을 망가뜨리는 곳이 있는지.
   - 축척을 준 결과가 px 결과 × mm_per_px(면적은 제곱)와 정확히 맞는지, 600 dpi PNG 가 599.9988 로 읽히는 것이 mm 값에 주는 차이.
   - 같은 입력을 두 번 돌리면 한 비트까지 같은지(스레드 수를 바꿔도).
   합성 영상의 정답(낟알 수, 넓이)은 만들 때 아는 값으로 확인합니다.
4) 큰 영상: 9900×14000 RGB 합성 영상 한 장으로 위 흐름 전체를 pytest 밖에서 한 번 돌려 단계별 시간과 프로세스 최대 메모리를 재서 checks_run 에 적으세요(SPEC 13장). 메모리가 급증하는 단계가 있으면 finding.
5) 환경: 모든 plantimg/*.py 와 tools/*.py 가 3.11 문법인지(ast.parse feature_version=(3,11)), Windows 에서만 문제될 코드(resource 모듈, os.replace, 경로 구분자, 파일 이름 인코딩, 스레드)가 있는지 읽어서 확인하세요. 실행으로 확인하지 못한 Windows 의심은 not_verified 에.
6) CLAUDE.md 의 '코드만 봐서는 알 수 없는 결정'과 '함정' 항목 각각이 코드에서 지켜지는지(예: 값 보정·평활 금지, 원본 폴더에 쓰지 않기, cv2.imread 직접 호출 금지, utf-8-sig).
`

const R_SPLIT = `
당신은 붙은 물체 분리(plantimg/split.py)를 공격하는 검증자입니다. 구현자의 보고를 믿지 말고 깨뜨려 보세요.
읽을 것: docs/SPEC.md 5.3, 5.4, 8장. 그리고 plantimg/split.py, tests/unit/test_split_*.py, ${IJ}/ij/plugin/filter/EDM.java, MaximumFinder.java.
${BASE}${REVIEW_RULES}
[내 파일] 없음(${SCRATCH}/review_split/ 에서만 작업).

[구현자의 주장: 사실인지 검증할 대상]
(1) ImageJ 의 EDM 워터셰드 규칙(MaximumFinder, 허용차 0.5, SEGMENTED)을 벡터화해 옮겼고, 시험 안의 줄 단위 이식본과 무작위 마스크 약 1만 개에서 픽셀 단위로 같다.
(2) ImageJ 규칙 그대로는 콩팥 모양, 두께가 고르지 않은 고리, 사각 틀, 가장자리가 거친 직사각형을 쪼개므로, ImageJ 에 없는 '끊는 선 확인'(선의 양 끝에서 파인 깊이가 max(2.0 px, 0.10 × 더 가는 조각의 최대 거리값) 이상일 때만 선을 남김), '가는 조각 거부'(최대 거리값 1.5 미만), '경계선 픽셀 되돌리기'를 더했다.
(3) 그 부작용으로 V 자로 깊이 겹친 실제 두 알은 나누지 않는 경우가 있다.

[할 일]
1) 불변식을 무작위 마스크 5000개 이상과 극단 입력(빈 마스크, 전부 물체, 1픽셀, 바둑판, 1픽셀 폭 선과 대각선, 테두리에 닿은 물체, 구멍, 구멍 속 물체, 최대 거리값이 253 을 넘는 큰 물체, bool/uint8/int 입력, 읽기 전용 배열)에서 확인: 반환 dtype·모양, 0 = 배경, 원래 배경이 물체로 바뀌지 않음, 사라진 픽셀은 경계선뿐, (labels > 0) 의 8-연결 성분과 라벨이 일대일, 번호가 래스터 순서, 한 번 더 넣어도 결과가 같은지(멱등), 같은 입력에 같은 출력, split_touching_info 의 info 가 labels 와 맞는지.
2) (1)의 주장: 시험 안 이식본(tests/unit/test_split_imagej_port.py)이 자바와 줄 단위로 맞는지 EDM.toWatershed → MaximumFinder.findMaxima(…SEGMENTED, isEDM) 의 경로를 따라가며 대조하세요(makeFloatEDM 과 정확한 거리 변환의 차이, make8bit 의 눈금과 반올림, analyseAndMarkMaxima, cleanupMaxima, watershedSegment 의 방향 순서와 fate 표, cleanupExtraLines·watershedPostProcess 등 빠진 단계가 없는지).
3) (2)(3)의 주장: SPEC 5.4 가 말한 단순한 방식(정확한 거리 지도 → 봉우리 '영역'을 표식으로 → skimage.segmentation.watershed, 경계선은 배경)을 ${SCRATCH}/review_split/ 에 기준선으로 직접 짜서, 같은 시험 모음(한 알: 타원·직사각형 400×150 축 나란함과 기울임·콩팥 모양·고리 바깥 600×540. 맞닿은 쌍: 끝과 끝·옆과 옆·비스듬히·크기 다름·세 알. 가장자리 거친 낟알)에서 현재 구현과 조각 수·넓이 오차를 표로 비교하세요. 현재 구현의 추가 규칙이 실제로 필요한지, 더 단순한 방식이 같은 결과를 내는지, 문턱(2.0, 0.10, 1.5)을 조금 바꾸면 결과가 얼마나 흔들리는지 수치로 적으세요. 이것은 고칠 버그가 아니라 사용자가 정할 일이면 decision_for_user 로 올리세요.
4) 실제 스캔에 가까운 조건: 600 dpi 현미(약 5×3 mm → 118×71 px)와 300 dpi(59×35 px) 크기의 낟알에서 맞닿은 쌍의 분리 성공률과 한 알이 쪼개지는 비율을, 가장자리 잡음 세기별로 재서 표로 적으세요.
5) 성능과 안전: 영상 대부분을 덮는 큰 덩어리 하나(4000×4000), 낟알 3000개, 여러 스레드에서 동시에 호출했을 때(warnings 필터) 결과가 같은지와 시간.
`

const R_COLOR_IO = `
당신은 색 분류·후처리·범주 비율과 입출력·축척을 공격하는 검증자입니다. 구현자의 보고를 믿지 말고 독립적인 무식한 방법으로 다시 계산해 비교하세요.
읽을 것: docs/SPEC.md 5.1, 5.2, 5.3, 6장, 8장, 10장, 13장. 그리고 plantimg/segment.py, color.py, ratio.py, io.py, scale.py 와 그 테스트.
${BASE}${REVIEW_RULES}
[내 파일] 없음(${SCRATCH}/review_color_io/ 에서만 작업).

[색 분류]
1) classify_by_samples 를 float64 로 짠 독립 계산(직접 쓴 sRGB→XYZ→Lab, 모든 표본과의 거리)과 무작위 영상·무작위 표본 500조에서 비교: 다른 픽셀 수와 그 픽셀들의 거리 차(거의 동률인지). 줄 묶음 크기·스레드 수를 바꿔도 한 비트까지 같은지. 표본 여러 개 범주, 동률일 때 먼저 나온 범주, names 순서, 예외 조건.
2) sample_color: 원 모양·테두리 잘림·중앙값을 무식한 방법과 비교. 지름이 짝수·1·영상보다 큰 경우.
3) 자동 임계값: Otsu·Triangle 이식을 ${IJ}/ij/process/AutoThresholder.java 와 줄 단위로 대조하고, 실수 영상의 256칸 나누기를 ImageJ 가 32비트 영상에서 하는 방식(${IJ}/ij/process/FloatProcessor.java, ImageProcessor.java, ij/plugin/Thresholder.java, ij/process/TypeConverter.java 등에서 확인)과 비교하세요. '색 차이가 임계값과 같을 때' 어느 쪽인지 등 경계 규칙.
4) 후처리: remove_small·fill_holes·exclude_edge_objects 를 BFS 로 직접 짠 것과 무작위 마스크 2000개에서 비교. postprocess 의 순서가 SPEC 5.3 과 ImageJ(Analyze Particles 의 크기 범위·Include holes·Exclude on edges)의 뜻과 맞는지. min_area 경계값(같을 때 남는지).
5) SPEC 5.1 의 수치를 되짚으세요: 잡음 있는 영상에서 한 픽셀 표본과 지름 9 중앙값 표본의 비율 오차(명세는 최대 0.45 %p 와 0.26 %p). 영상 구성이 명세에 없으므로 가정한 구성을 적고 경향만 확인합니다.
6) 구현자가 적은 한계: 번진 테두리의 중간색이 다른 범주로 분류되는 문제(검정 배경 + 밝은 배유 + 갈색 배에서 배 비율 +2.0 %p). 재현하고, 명세 6·7장의 정의와 허용오차(번짐·잡음 영상 넓이 0.5 %, 비율 0.5 %p)에 비추어 이것이 구현 버그인지 방식의 성질인지 판정하세요. 고칠 수 있는 버그가 아니면 decision_for_user.
7) ratio.py: category_ratios 의 분모가 SPEC 6장('비율의 분모는 물체 면적')과 맞는지, mean_color 의 정의, 물체 번호가 띄엄띄엄일 때, 물체가 없을 때.

[입출력·축척]
8) read_image/write_image: Pillow·tifffile 로 만든 여러 파일(회색조, 팔레트, 팔레트+투명, RGBA, 16비트 회색조·RGB, 1비트, CMYK JPEG, 프로그레시브 JPEG, 여러 장 TIFF, 타일 TIFF, 압축 종류별 TIFF, EXIF 방향이 있는 JPEG·TIFF, 확장자와 내용이 다른 파일, 0바이트, 잘린 파일)을 한글·공백·괄호 경로에서 읽어 Pillow 로 직접 푼 값과 비교하세요. 조용히 틀린 값을 내는 경우가 가장 중요합니다. write_image 뒤 다시 읽기(무손실 완전 일치), 덮어쓰기, 쓰기 실패 때 반쯤 쓴 파일이 남는지, 원본을 건드리지 않는지.
9) read_dpi 와 축척 함수: PNG pHYs(단위 0/1), TIFF(인치·cm·단위 없음·유리수 분모 0), JPEG(JFIF 단위 0/1/2, EXIF 만 있는 것), BMP, 가로·세로가 다른 것. Pillow 가 읽는 info['dpi'] 와 비교. mm_per_px_from_points·from_reference_area 의 식과 예외.
`

const QA_BUILDER = `
당신은 docs/PROMPTS.md 의 Phase 3 의 3번(QA 그림)을 맡았습니다. 물체 분리 결과를 윤곽과 번호로 그려 사람이 눈으로 확인할 수 있게 하는 도구입니다.
읽을 것: docs/SPEC.md 3장, 5장, 11장(QA 그림 설명), 그리고 plantimg/api.py 와 plantimg/measure.py·segment.py·split.py·scale.py·io.py 의 공개 함수 독스트링.
${BASE}
[내 파일] plantimg/qa.py, tools/phase3_qa.py, tests/unit/test_qa_*.py
- 다른 에이전트가 지금 plantimg 의 다른 모듈을 고치는 중일 수 있습니다. 공개 함수의 서명은 바뀌지 않습니다. 잠깐 가져오기 오류가 나면 조금 뒤 다시 돌리세요.

[plantimg/qa.py]
- draw_qa(rgb, labels, *, numbers=True, flags=None, category_labels=None, category_names=None, category_colors=None, alpha=0.35, line_width=None) -> (H, W, 3) uint8 RGB.
  원본 위에 물체마다 바깥 윤곽선(라벨 경계)과 물체 번호(라벨 번호, 무게중심 근처)를 그립니다. flags 는 {라벨 번호: ['edge', 'split', …]} 로 받아 주의 표시가 있는 물체의 윤곽 색을 달리합니다(SPEC 5.4, 11장: 가장자리에 닿음, 분리된 물체). category_labels 가 있으면 색 범주를 반투명으로 겹칩니다(배경 범주는 칠하지 않음).
  선 굵기와 글자 크기는 영상 크기에 맞춰 정합니다(9900×14000 에서도 보이게). 숫자는 cv2.putText 로 그립니다(한글 글꼴 파일이 아직 프로젝트에 없으므로 그림 안에는 숫자와 영문 기호만. 이 한계를 독스트링에 적으세요).
  색은 파일 맨 위의 상수로 한곳에 모으세요(docs/DESIGN.md 가 아직 없어 임시 색입니다. 나중에 바꿀 수 있게). 어두운 배경과 밝은 배경 모두에서 보이도록 선에 테두리를 두르세요.
  원본 배열을 바꾸지 않습니다. 계측값은 건드리지 않습니다(그림만).
- make_preview(rgb, max_side) -> 축소본(화면용). 계측은 항상 원본에서 한다는 점을 독스트링에.

[tools/phase3_qa.py]
- 사용: ${PY} tools/phase3_qa.py [입력 폴더] [--out results/phase3_QA] [--bg auto]
- 입력 폴더를 주지 않으면 samples/ 가 있을 때 그것을, 없으면 합성 시범 영상 세 장(검정 배경 현미 스캔 600 dpi: 낟알 40개 안팎, 맞닿은 쌍 몇 개, 테두리에 닿은 것, 잡티 / 흰 배경의 잎 한 장 / 밝은 배경의 염색 줄기 단면)을 results/phase3_demo_input/ 에 만들어 씁니다. 합성 영상이라는 것을 출력에 분명히 적으세요.
- 사진마다: read_image → 축척(read_dpi, 없으면 px) → 간편 방식 물체 분리(segment_auto, 사용자 표본이 없으므로) → 후처리(종자 기본값) → split_touching_info → measure_objects → QA 그림을 <out>/<원본 이름>_QA.jpg 로 저장(write_image).
- 표준 출력에 표: 파일, 크기(px), dpi, 물체 수, 가장자리에 닿은 물체 수, 분리로 생긴 물체 수, 걸린 시간(초). 같은 표를 <out>/phase3_summary.csv (utf-8-sig) 로도 저장.
- 한 장이 실패해도 나머지는 계속하고 실패 목록을 끝에 보여 줍니다. 입력 폴더에는 아무것도 쓰지 않습니다. 결과는 results/ 아래에만.
- '잘못 잡힌 것으로 보이는 사진'은 고치지 말고 무엇이 이상한지만 출력에 적는 칸을 두세요(물체 수 0, 물체 하나가 영상 대부분, 분리된 물체가 절반 이상 등 기계적으로 알 수 있는 것만).

[테스트] draw_qa 가 원본을 바꾸지 않는지, 모양·dtype, 윤곽 픽셀이 물체 경계에만 놓이는지, flags·범주 겹치기, 라벨이 없는 영상, make_preview 의 크기. tools/phase3_qa.py 를 실제로 돌려 합성 세 장의 표를 결과에 그대로 넣고, 만든 QA 그림 한 장을 직접 열어(Read 로 영상 보기) 윤곽과 번호가 물체 위에 제대로 놓였는지 눈으로 확인한 내용을 적으세요.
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
          evidence: { type: 'string', description: '고친 뒤 재현 명령의 출력 또는 거절 근거' },
        },
        required: ['id', 'status', 'evidence'],
      },
    },
    files_changed: { type: 'array', items: { type: 'string' } },
    test_command: { type: 'string' },
    test_output_tail: { type: 'string' },
    not_verified: { type: 'array', items: { type: 'string' } },
  },
  required: ['module', 'handled', 'files_changed', 'test_command', 'test_output_tail', 'not_verified'],
}

const OWN = {
  measure: 'plantimg/measure.py, plantimg/_measure_imagej.py, tests/unit/test_measure_*.py, tools/bench_measure.py',
  split: 'plantimg/split.py, tests/unit/test_split_*.py, tools/bench_split.py',
  segment: 'plantimg/segment.py, plantimg/color.py, plantimg/ratio.py, tests/unit/test_segment_*.py, tests/unit/test_color_*.py, tests/unit/test_ratio_*.py, tools/bench_segment.py',
  io_scale: 'plantimg/io.py, plantimg/scale.py, tests/unit/test_io_*.py, tests/unit/test_scale_*.py, tools/check_cv2_korean_path.py',
  api_integration: 'plantimg/api.py, plantimg/__init__.py, tests/unit/test_api_*.py',
  acceptance_tests: 'tests/acceptance/**',
}

const fixPrompt = (mod, items) => `
당신은 ${mod} 모듈의 수정 담당입니다. 독립 검증자들이 아래 문제를 보고했습니다. 재현되는 것만, 가장 작게 고치세요.
${BASE}
[내 파일] ${OWN[mod]}

[규칙]
- 항목마다 먼저 재현 명령을 직접 돌려 실제로 재현되는지 확인합니다. 재현되지 않으면 고치지 말고 rejected_not_reproducible 과 출력을 적으세요. 검증자의 기대가 틀렸으면(명세나 ImageJ 소스 ${IJ} 를 근거로) rejected_not_a_bug.
- severity 가 bug·spec_gap 인 것은 고치고 회귀 테스트를 내 테스트 파일에 더합니다. missing_test 는 테스트만 더합니다(test_added). 테스트 기대값은 구현 출력에서 베끼지 말고 정의·손계산·독립 계산에서 가져옵니다.
- 공개 함수의 서명과 반환 형식을 바꾸지 마세요(선택 인자를 뒤에 더하는 것은 가능). 기존 기능을 지우지 마세요. 설계를 다시 짜지 마세요. 명세가 정하지 않았고 결과가 달라지는 선택이면 고치지 말고 needs_user_decision.
- 결과 수치를 보정·평활·추정으로 바꾸는 수정은 금지입니다(CLAUDE.md).
- 다른 모듈의 파일을 고쳐야만 풀리는 문제는 deferred 로 두고 무엇이 필요한지 적으세요.
- 끝나면 ${PY} -m pytest -q 전체를 돌려 출력 끝부분을 적으세요(다른 에이전트가 동시에 고치는 중이라 남의 모듈에서 잠깐 실패가 날 수 있습니다. 내 모듈과 무관한 실패는 그대로 보고만).

[보고된 문제: JSON]
${JSON.stringify(items, null, 1)}
`

const CONFIRM_SCHEMA = {
  type: 'object',
  properties: {
    pytest_command: { type: 'string' },
    pytest_summary: { type: 'string', description: '마지막 줄(예: 812 passed in 25.1s)과 실패 목록' },
    per_finding: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          status: { type: 'string', enum: ['fixed_confirmed', 'still_reproduces', 'rejected_confirmed', 'needs_user_decision', 'test_added_confirmed', 'could_not_check'] },
          evidence: { type: 'string' },
        },
        required: ['id', 'status', 'evidence'],
      },
    },
    benches: { type: 'string', description: 'bench_measure, bench_split, bench_segment 기본 실행의 시간 수치' },
    py311_syntax: { type: 'string' },
    residual_risks: { type: 'array', items: { type: 'string' } },
  },
  required: ['pytest_command', 'pytest_summary', 'per_finding', 'benches', 'py311_syntax', 'residual_risks'],
}

// ---------------- Review ----------------
phase('Review')
const reviewers = [
  { key: 'measure-differential', prompt: R_MEASURE },
  { key: 'spec-integration', prompt: R_SPEC },
  { key: 'split-attack', prompt: R_SPLIT },
  { key: 'color-io-attack', prompt: R_COLOR_IO },
]
// 장벽이 필요한 곳: 모듈별로 묶어 한 수정자에게 넘기려면 네 검증자의 결과가 모두 있어야 합니다.
const reviews = (await parallel(reviewers.map(r => () =>
  agent(r.prompt, { label: `review:${r.key}`, phase: 'Review', schema: FINDINGS_SCHEMA, effort: 'high' })
    .then(v => v ? ({ ...v, key: r.key }) : null)
))).filter(Boolean)
const lost = reviewers.map(r => r.key).filter(k => !reviews.some(v => v.key === k))
if (lost.length) log(`결과가 돌아오지 않은 검증자: ${lost.join(', ')}`)

const all = reviews.flatMap(v => (v.findings || []).map(f => ({ ...f, id: `${v.key}/${f.id}`, reviewer: v.key })))
const actionable = all.filter(f => ['bug', 'spec_gap', 'missing_test'].includes(f.severity))
const forUser = all.filter(f => f.severity === 'decision_for_user')
const notes = all.filter(f => f.severity === 'note')
log(`보고 ${all.length}건: 버그 ${all.filter(f => f.severity === 'bug').length}, 명세 누락 ${all.filter(f => f.severity === 'spec_gap').length}, 시험 없음 ${all.filter(f => f.severity === 'missing_test').length}, 사용자 결정 ${forUser.length}, 참고 ${notes.length}`)

// ---------------- Fix ----------------
phase('Fix')
const groups = Object.keys(OWN).map(m => ({ mod: m, items: actionable.filter(f => f.module === m) })).filter(g => g.items.length)
const fixThunks = groups.map(g => () =>
  agent(fixPrompt(g.mod, g.items), { label: `fix:${g.mod} (${g.items.length}건)`, phase: 'Fix', schema: FIX_SCHEMA, effort: 'high' }))
const qaThunk = () => agent(QA_BUILDER, {
  label: 'build:qa-figures', phase: 'Fix',
  schema: {
    type: 'object',
    properties: {
      files_written: { type: 'array', items: { type: 'string' } },
      summary_table: { type: 'string', description: 'tools/phase3_qa.py 를 실제로 돌린 표 출력 그대로' },
      visual_check: { type: 'string', description: 'QA 그림을 직접 열어 본 내용' },
      qa_image_paths: { type: 'array', items: { type: 'string' } },
      test_output_tail: { type: 'string' },
      odd_results: { type: 'array', items: { type: 'string' }, description: '잘못 잡힌 것으로 보이는 영상과 무엇이 이상한지(고치지 않음)' },
      not_verified: { type: 'array', items: { type: 'string' } },
    },
    required: ['files_written', 'summary_table', 'visual_check', 'qa_image_paths', 'test_output_tail', 'odd_results', 'not_verified'],
  },
})
const fixResults = await parallel([...fixThunks, qaThunk])
const qa = fixResults[fixResults.length - 1]
const fixes = fixResults.slice(0, -1).filter(Boolean)

// ---------------- Confirm ----------------
phase('Confirm')
const confirm = await agent(`
당신은 마지막 확인 담당입니다. 고치는 일은 하지 않습니다. 아무 파일도 고치지 마세요(${SCRATCH}/confirm/ 에 임시 파일만).
${BASE}
[할 일]
1) ${PY} -m pytest -q 전체를 돌려 마지막 줄과 실패 목록을 적으세요. 실패가 있으면 원인을 한 줄씩 적되 고치지 마세요.
2) 아래 '보고된 문제'마다 재현 명령을 다시 돌려 지금 상태를 판정하세요: 고쳐졌는지(fixed_confirmed), 아직 재현되는지(still_reproduces), 수정자의 거절이 타당한지(rejected_confirmed. 명세와 ImageJ 소스 ${IJ} 로 직접 판단), 사용자 결정 사항인지, 시험만 더한 것이 실제로 있는지(test_added_confirmed).
3) tools/bench_measure.py, tools/bench_split.py, tools/bench_segment.py 를 기본값으로 한 번씩 돌려 시간 수치를 적으세요(계측은 10초 기준).
4) plantimg/*.py, tools/*.py, tests/**/*.py 전체를 ast.parse(feature_version=(3, 11)) 로 검사한 결과.
5) 남은 위험을 residual_risks 에 사실만 적으세요(예: ImageJ 를 실행해 대조하지 못함).

[보고된 문제]
${JSON.stringify(actionable.map(f => ({ id: f.id, module: f.module, severity: f.severity, title: f.title, repro: f.repro, expected: f.expected })), null, 1)}

[수정자들의 처리 결과]
${JSON.stringify(fixes.map(x => ({ module: x.module, handled: x.handled })), null, 1)}
`, { label: 'confirm:rerun-all', phase: 'Confirm', schema: CONFIRM_SCHEMA, effort: 'high' })

return {
  counts: { total: all.length, actionable: actionable.length, forUser: forUser.length, notes: notes.length },
  reviews: reviews.map(v => ({ key: v.key, checks_run: v.checks_run, files_written: v.files_written, not_verified: v.not_verified })),
  findings: all,
  fixes,
  qa,
  confirm,
  lostReviewers: lost,
}
