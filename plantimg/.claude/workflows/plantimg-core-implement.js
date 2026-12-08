export const meta = {
  name: 'plantimg-core-implement',
  description: 'plantimg 코어 엔진(Phase 1~3)을 모듈별 에이전트가 구현하고, 명세만 보고 쓴 수용 테스트를 따로 만든다',
  whenToUse: '묶음의 골든 테스트가 없을 때 SPEC 4·5·6·8·10장과 ImageJ 소스를 근거로 코어 엔진을 처음 구현할 때',
  phases: [
    { title: 'Implement', detail: '계측 / 입출력·축척 / 색 분류·후처리 / 붙은 물체 분리 / 수용 테스트 (파일 소유를 나눠 동시에 작업)' },
  ],
}

const A = args || {}
const ROOT = A.root || '/home/user'
const PY = A.py || `${ROOT}/.venv/bin/python`
const IJ = A.ijSrc || '/tmp/claude-0/s/803465501770/scratchpad/ij-src'

const COMMON = `
[공통 조건]
- 프로젝트 루트는 ${ROOT} 입니다. 먼저 ${ROOT}/CLAUDE.md 를 읽고, ${ROOT}/docs/SPEC.md 에서 아래에 지정한 장을 읽으세요.
- 파이썬은 ${PY} 만 씁니다(3.13이지만 사용자 PC는 3.11일 수 있으므로 3.11에서 도는 문법만 씁니다). 패키지를 새로 설치하지 마세요. 설치된 것: numpy 2.5.5, scipy 1.18.1, opencv-python-headless 5.1.0.95(cv2, 5.x 는 새 주 버전이므로 쓰는 함수는 실행해서 확인), scikit-image 0.26.0, Pillow 13.0.0, tifffile, openpyxl, Flask, pytest. 더 필요하면 설치하지 말고 결과의 not_verified 에 적으세요.
- 묶음에서 빠진 것: tests/golden, tests/fixtures, tools/reference(reference_impl.py), samples, docs/DESIGN.md, docs/REFERENCES.md. 이 이름의 폴더·파일을 만들지 마세요. 사용자가 나중에 진짜 파일을 넣을 자리입니다.
- ImageJ 는 실행할 수 없습니다(이 세션에서 java 로 ImageJ jar 를 실행하는 것이 권한 정책으로 거부됐습니다). 실행을 시도하지 마세요. 대신 ImageJ 1.54p 의 자바 소스를 읽을 수 있습니다: ${IJ}/ij/... (읽기 전용, 이 폴더에 아무것도 쓰지 마세요). ImageJ 와 같아야 하는 계산은 이 소스를 줄 단위로 따라 옮기세요.
- 같은 작업 폴더에서 다른 에이전트들이 동시에 다른 모듈을 만들고 있습니다. 아래 [내 파일] 에 적힌 파일만 만들고 고치세요. plantimg/api.py, plantimg/__init__.py, requirements.txt, pytest.ini, CLAUDE.md, docs/ 는 고치지 마세요. git add / git commit 을 하지 마세요(통합자가 합니다).
- 다른 모듈이 아직 뼈대(NotImplementedError)일 수 있습니다. 내 테스트는 내 모듈만으로 돌게 쓰세요(다른 모듈이 필요하면 테스트 안에서 numpy 로 직접 만드세요).
- 수치는 추정하지 말고 실행해서 확인하세요. 확인하지 못한 것은 not_verified 에 그대로 적으세요. 테스트 기대값을 구현 출력에서 베껴 넣지 마세요. 기대값은 정의·해석식·손계산·독립적인 무식한 방법(brute force)에서 나와야 합니다.
- 주석, 독스트링, 예외 문구는 한국어 존댓말로 씁니다.
- 단위 테스트 전체는 빨라야 합니다(내 테스트 합계 20초 이내). 큰 영상 확인은 pytest 가 아니라 tools/ 의 별도 스크립트로 하세요.
- 임시 파일은 /tmp/claude-0/s/803465501770/scratchpad/ 아래에 내 이름의 하위 폴더를 만들어 쓰세요.
- 끝나면 내 테스트를 실제로 돌린 명령과 출력 끝부분을 결과에 넣으세요.
`

const IMPL_SCHEMA = {
  type: 'object',
  properties: {
    module: { type: 'string' },
    files_written: { type: 'array', items: { type: 'string' } },
    public_functions: { type: 'array', items: { type: 'string' }, description: '함수 서명과 한 줄 설명' },
    test_command: { type: 'string' },
    tests_passed: { type: 'integer' },
    tests_failed: { type: 'integer' },
    test_output_tail: { type: 'string', description: '실제 pytest 출력의 마지막 15줄 이내' },
    measured_numbers: { type: 'string', description: '실행해서 얻은 핵심 수치(속도, SPEC 인용값과의 비교 등)' },
    decisions: { type: 'array', items: { type: 'string' }, description: '명세에 없어 스스로 정한 것과 그 근거' },
    not_verified: { type: 'array', items: { type: 'string' }, description: '확인하지 못한 것' },
  },
  required: ['module', 'files_written', 'test_command', 'tests_passed', 'tests_failed', 'test_output_tail', 'decisions', 'not_verified'],
}

const MEASURE = `
당신은 ImageJ 1.x 의 Analyze Particles 계측을 파이썬으로 정확히 옮기는 일을 맡았습니다(docs/PROMPTS.md 의 Phase 2).
읽을 것: docs/SPEC.md 4장 전체(4, 4.1, 4.2, 4.3, 4.4)와 8장.
${COMMON}
[내 파일] plantimg/measure.py (필요하면 plantimg/_measure_*.py 보조 모듈), tests/unit/test_measure_*.py, tools/bench_measure.py

[만들 것] plantimg.measure.measure_objects(mask, mm_per_px=None) -> list[dict]
- mask: 2차원 배열. 0 이 아닌 곳이 물체입니다(bool, uint8 모두). 물체는 8-연결 성분입니다.
- 물체 순서는 ImageJ Analyze Particles 와 같게 합니다(위에서 아래, 왼쪽에서 오른쪽으로 훑을 때 처음 만나는 픽셀 순서). ParticleAnalyzer.java 에서 확인하세요.
- dict 의 키(정확히 이 철자): 'Area', 'Perim.', 'Major', 'Minor', 'Feret', 'MinFeret', 'Circ.', 'AR', 'Round', 'Solidity', 'X', 'Y', 'RectL', 'RectW'. 값은 파이썬 float.
  ImageJ 이름을 그대로 쓰는 보조 키는 더해도 됩니다: 'Angle', 'FeretAngle', 'FeretX', 'FeretY', 'MinFeretAngle'(있다면), 'BX', 'BY', 'Width', 'Height'. 화면에서 물체와 행을 잇기 위해 정수 'Label'(1부터, 순서와 같음)도 넣으세요.
- 같은 순서의 라벨 영상이 필요하므로 label_objects(mask) -> int32 라벨 영상(0 = 배경, 1.. = 위 순서) 과, 이미 라벨이 붙은 영상을 재는 measure_labels(labels, mm_per_px=None) 도 공개하세요. measure_objects 는 이 둘의 조합이면 됩니다. measure_labels 는 라벨 하나가 8-연결 한 덩어리라고 가정하되, 아니면 예외를 내세요.
- mm_per_px 가 None 이면 px 단위, 값이 있으면 길이 × mm_per_px, 면적 × mm_per_px², X·Y·BX·BY·Width·Height 도 길이로 환산, 비율 지표(Circ., AR, Round, Solidity)와 각도는 그대로입니다. 0 이하·NaN 이면 예외.

[정의: ImageJ 소스를 따라 옮기세요]
- ${IJ}/ij/plugin/filter/ParticleAnalyzer.java : 8-연결, 'Include holes' 꺼짐(구멍 제외. floodFill 로 만든 마스크), 폭이나 높이가 1인 물체의 특수 처리, wandMode, 측정값을 표에 넣는 곳.
- ${IJ}/ij/gui/Wand.java : 윤곽 추적(legacy 모드 포함). 꼭짓점의 순서와 시작점이 둘레 값에 영향을 주므로(아래 getTracedPerimeter 가 계단에서 모서리를 하나 걸러 세기 때문) 추적 순서를 그대로 재현해야 합니다.
- ${IJ}/ij/gui/PolygonRoi.java 의 getTracedPerimeter : 둘레.
- ${IJ}/ij/process/EllipseFitter.java : Major, Minor, Angle. 식을 요약하지 말고 소스의 계산 순서를 그대로 옮기세요(1/12 보정, 넓이 맞춤, 한 픽셀·한 줄 물체의 특수 처리 포함).
- ${IJ}/ij/gui/Roi.java 의 getFeretValues, getConvexHull / getFloatConvexHull 과 ${IJ}/ij/plugin/filter/Analyzer.java 의 saveResults : Feret, MinFeret, FeretAngle, Circ.(1 초과 시 1), AR, Round, Solidity(볼록껍질 넓이의 정의 포함).
- ${IJ}/ij/process/ByteStatistics.java, ImageStatistics.java : 면적(픽셀 수), 무게중심(+0.5).
- RectL, RectW 는 ImageJ 기본 측정에 없는 추가 항목입니다: 바깥 윤곽 볼록껍질을 감싸는 넓이 최소 회전 사각형의 긴 변·짧은 변(회전 캘리퍼스로 정확히. 껍질의 변 하나와 나란한 사각형 중 최소).
- 쓰면 안 되는 것(SPEC 4.2): cv2.contourArea, cv2.fitEllipse, cv2.minAreaRect 로 값 내기, skimage 의 axis_major_length·perimeter. 라벨 붙이기(cv2.connectedComponents, scipy.ndimage.label)와 배열 연산은 써도 됩니다.

[검증: ImageJ 를 돌릴 수 없으므로 아래로 확인합니다]
1) 소스 주석에 있는 손계산 값: 1×1 물체 둘레 4 − 2(2 − √2), 2×2 물체 둘레 8 − 4(2 − √2).
2) 축에 나란한 w×h 직사각형의 닫힌 식: 둘레 2(w+h) − 4(2 − √2), Feret = √(w²+h²), MinFeret = min(w,h), 타원 장축·단축(모멘트와 넓이 맞춤으로 손유도), 400×150 에서 Major 451.35(= SPEC 의 451.3), AR 2.667.
3) SPEC 4.3 인용값: 장·단축 600×200 타원에서 ImageJ 둘레 1402.6, 원형도 0.602(타원의 놓인 방향과 래스터 규칙은 명세에 없습니다. 축에 나란한 타원을 픽셀 중심 규칙으로 그려서 비교하고, 맞는지·얼마나 다른지 measured_numbers 에 그대로 적으세요. 맞추려고 구현을 바꾸지 마세요).
4) SPEC 4.2 의 표를 되짚기: 400×150 직사각형에서 skimage axis_major_length 가 우리 Major 보다 2.33 % 크게 나오는지 실행해서 적으세요.
5) Feret·MinFeret·RectL·RectW·볼록껍질 넓이는 무식한 방법(물체 픽셀의 모든 모서리 점에서 직접 계산)과 무작위 모양 200개에서 비교하는 테스트.
6) tests/unit 에 넣을 경계 사례: 물체 없는 마스크([] 반환), 1픽셀 물체, 한 줄짜리(1×n, n×1) 물체, 영상 테두리에 닿은 물체, 구멍이 있는 물체(면적은 구멍 제외, 둘레·Feret 은 바깥 윤곽), 구멍 안에 든 다른 물체(별개 물체로 세고 바깥 물체 면적에 들어가지 않음), 대각선으로만 이어진 픽셀(8-연결이라 한 물체), 물체 순서, mm 환산.

[속도] tools/bench_measure.py 를 만드세요: 600 dpi A4(4960×7016 px)에 낟알 모양(약 150×70 px 타원, 방향 제각각, 서로 닿지 않음) 300개를 놓은 합성 마스크를 만들어 measure_objects 시간을 잽니다. 10초를 넘으면 결과가 달라지지 않는 범위에서 빠르게 고치세요(물체별 경계 상자 잘라내기 등). 9900×14000 마스크에서도 메모리가 터지지 않는지 한 번 돌려 시간과 최대 메모리를 적으세요. 측정값을 measured_numbers 에 넣으세요.
`

const IO_SCALE = `
당신은 영상 입출력과 축척을 맡았습니다(docs/PROMPTS.md 의 Phase 1 과 Phase 3 의 2번).
읽을 것: docs/SPEC.md 8장, 10장, 13장.
${COMMON}
[내 파일] plantimg/io.py, plantimg/scale.py, tests/unit/test_io_*.py, tests/unit/test_scale_*.py, tools/check_cv2_korean_path.py

[plantimg/io.py]
- read_image(path) -> (H, W, 3) uint8 RGB numpy 배열. 한글·공백·괄호가 든 경로와 파일 이름에서 동작해야 합니다(Windows 에서 cv2.imread 는 한글 경로에서 실패할 수 있으므로 바이트로 읽어 디코딩하는 방식). PNG, TIFF, JPEG, BMP. 회색조·팔레트·알파·16비트 입력을 (H,W,3) uint8 로 바꾸는 규칙을 정하고 독스트링에 적으세요(값을 바꾸는 변환은 사용자가 알 수 있어야 합니다). JPEG 의 EXIF 방향을 적용할지 정하고 근거를 적으세요(파일에 저장된 픽셀 그대로가 ImageJ 와 맞습니다. cv2.imdecode 와 Pillow 의 기본 동작이 서로 다르니 실행해서 확인). 없는 파일·깨진 파일·영상이 아닌 파일은 None 이 아니라 예외를 냅니다.
- write_image(path, rgb) -> None. 확장자로 형식 결정(.png, .tif/.tiff, .jpg/.jpeg, .bmp). 한글 경로 가능. PNG·TIFF 는 다시 읽으면 완전히 같아야 합니다. 모르는 확장자·모양이 틀린 배열은 예외. 상위 폴더가 없을 때의 동작을 정해 적으세요.
- 큰 영상(약 9900×14000 px)을 읽을 수 있어야 합니다. Pillow 를 쓰면 MAX_IMAGE_PIXELS 경고·한계에 걸리지 않는지 확인하세요. 9900×14000 PNG 를 임시 폴더에 만들어 읽는 시간과 메모리를 재서 적으세요(pytest 밖에서).
- tools/check_cv2_korean_path.py: 이 PC 에서 cv2.imread 에 한글 경로를 직접 넣으면 어떻게 되는지 보여 주는 스크립트(운영체제·파이썬·cv2 버전과 함께 결과 출력). 실행한 출력을 measured_numbers 에 그대로 넣으세요. 이 세션은 Linux 이므로 Windows 에서의 결과는 확인하지 못했다고 not_verified 에 적으세요.

[plantimg/scale.py] (SPEC 10장)
- read_dpi(path): 파일에 적힌 해상도를 읽어 (x_dpi, y_dpi) 또는 없으면 None. PNG(pHYs), TIFF(XResolution/YResolution/ResolutionUnit, 인치와 cm), JPEG(JFIF 밀도, 단위 없음은 None), 한글 경로 가능.
- mm_per_px_from_dpi(dpi) = 25.4 / dpi (600 dpi → 0.04233…).
- mm_per_px_from_points(p1, p2, real_length_mm): 영상 위 두 점과 실제 길이(ImageJ 의 Set Scale 과 같은 방식).
- mm_per_px_from_reference_area(pixel_count, real_area_mm2): 크기를 아는 기준 물체의 면적으로 환산.
- 가로·세로 dpi 가 다른 파일은 어떻게 할지 정하고 적으세요(조용히 평균 내지 마세요). 잘못된 입력(0, 음수, 같은 두 점)은 예외.

[테스트] 한글·공백·괄호 경로(예: tmp_path / '한글 폴더 (1)' / '현미 600dpi (2).png')에서 PNG·TIFF·JPEG 읽고 쓰기, 무손실 완전 일치, JPEG 은 모양과 근사값, 회색조·RGBA·16비트 입력, 없는 파일·깨진 파일 예외, dpi 읽기(PNG·TIFF 인치·TIFF cm·JPEG·없음), 축척 계산.
`

const SEGMENT = `
당신은 물체 분리(색 표본 분류, 자동 임계값, 후처리)를 맡았습니다(docs/PROMPTS.md 의 Phase 3 의 1번 중 5.1, 5.2, 5.3 과 6장의 기초 계산).
읽을 것: docs/SPEC.md 5장(5.1, 5.2, 5.3)과 6장, 8장, 13장의 큰 영상 요구.
${COMMON}
[내 파일] plantimg/segment.py, plantimg/color.py, plantimg/ratio.py, tests/unit/test_segment_*.py, tests/unit/test_color_*.py, tests/unit/test_ratio_*.py, tools/bench_segment.py

[plantimg/color.py] rgb_to_lab(rgb) : sRGB(D65) uint8 → CIELAB(L*, a*, b*) float32. 식과 백색점을 독스트링에 적고, skimage.color.rgb2lab 과 무작위 색 10만 개에서 비교하는 테스트(허용 차이를 실행해서 정함).

[plantimg/segment.py]
- classify_by_samples(rgb, samples) -> (labels, names)  (SPEC 5.1, 8장)
  samples: {'범주 이름': (R, G, B)} 또는 {'범주 이름': [(R, G, B), ...]}(한 범주에 표본 여러 개). 배경도 범주 하나로 넣습니다.
  names: samples 의 키를 넣은 순서 그대로의 list. labels: (H, W) 정수 배열, 값은 names 의 색인.
  픽셀마다 CIELAB 에서 가장 가까운 표본(유클리드 거리)의 범주로 분류합니다. 범주에 표본이 여러 개면 그중 가장 가까운 것과의 거리로 판정합니다. 거리가 같으면 먼저 나온 범주. 빈 dict, 표본 없는 범주, 범위 밖 색 값은 예외.
  큰 영상(9900×14000)에서 메모리가 터지지 않게 줄 묶음 단위로 처리하세요(전체를 float64 Lab 으로 한 번에 바꾸지 않기). 줄 묶음 처리 결과가 한 번에 처리한 결과와 완전히 같은지 테스트.
- sample_color(rgb, x, y, diameter=9) -> (R, G, B) : 찍은 점 주변(지름 diameter 의 원, 영상 밖은 제외)의 채널별 중앙값(SPEC 5.1 의 스포이트). 반환 정수.
- mask_from_labels(labels, names, background=('배경',)) -> bool 마스크(배경이 아닌 범주가 물체). background 이름이 names 에 없으면 예외.
- 간편 방식(SPEC 5.2): estimate_background_color(rgb, border=…) (영상 가장자리 띠의 중앙값), color_difference(rgb, color) (Lab 거리 지도 float32), threshold_otsu(values 또는 히스토그램), threshold_triangle(…), segment_auto(rgb, method='otsu'|'triangle'|'manual', value=None, …) -> (mask, 사용한 임계값·배경색 정보 dict).
  Otsu 와 Triangle 은 ${IJ}/ij/process/AutoThresholder.java 의 해당 방법을 옮기고(256칸 히스토그램), 거리 지도를 256칸으로 나누는 방식을 독스트링에 적으세요. skimage.filters.threshold_otsu 와의 차이를 실행해서 적으세요.
- 후처리(SPEC 5.3): remove_small(mask, min_area) (8-연결 조각 중 min_area 보다 작은 것 제거), fill_holes(mask) (테두리와 이어지지 않은 배경 조각을 물체로 채움. 배경은 4-연결로 봅니다. 물체가 8-연결이므로), exclude_edge_objects(mask) (영상 테두리에 닿은 8-연결 물체 제외. ImageJ 의 Exclude on edges), postprocess(mask, min_area=…, fill=…, exclude_edges=…) 와 SPEC 5.3 표의 레시피별 기본값 상수(종자·잎·줄기 단면. '선택'은 False 로 두고 주석에 '선택'이라고 적기).
- SPEC 5.2 의 함정을 재현하는 테스트: 밝은 배경 위에 옅은 조직과 진한 조직이 함께 있는 고리(줄기 단면 모양)에서 segment_auto(otsu) 는 옅은 조직을 놓치고, classify_by_samples 는 둘 다 잡는다는 것.

[plantimg/ratio.py] (SPEC 6장의 기초)
- category_ratios(category_labels, names, object_labels, exclude=('배경',)) -> 물체 번호별 dict: 범주별 픽셀 수, 물체 면적(물체 라벨의 픽셀 수) 대비 비율(%). 분모가 물체 면적임을 독스트링에 적습니다.
- mean_color(rgb, object_labels) -> 물체 번호별 평균 R, G, B 와 L*, a*, b*(Lab 평균은 픽셀별 Lab 의 평균인지 평균 RGB 의 Lab 인지 정하고 적으세요).
  두 함수 모두 물체 수가 300개여도 빠르게(np.bincount 등). 값은 잰 그대로, 보정하지 않습니다.

[테스트] 정답을 아는 합성 영상(예: 낟알 타원 안에 배 색 영역, 잎 모양 안에 황화·괴사 반점, 밝은 배경의 염색 고리)을 테스트 안에서 numpy 로 만들고, 깨끗한 영상은 범주별 픽셀 수가 정답과 완전히 일치, 번짐(가우시안)·잡음(고정 시드)을 넣은 영상은 넓이 0.5 %, 비율 0.5 %p 안인지 확인. 후처리 각 함수의 경계 사례(테두리에 닿은 구멍, 중첩 구멍, min_area 경계값).
[속도] tools/bench_segment.py: 4960×7016 RGB 에서 범주 4개 classify_by_samples 시간과 최대 메모리, 9900×14000 에서도 한 번. measured_numbers 에 적기.
`

const SPLIT = `
당신은 붙은 물체 분리를 맡았습니다(docs/PROMPTS.md 의 Phase 3 의 1번 중 5.4).
읽을 것: docs/SPEC.md 5.4, 8장, 그리고 4장의 물체 정의(8-연결).
${COMMON}
[내 파일] plantimg/split.py, tests/unit/test_split_*.py, tools/bench_split.py

[만들 것] plantimg.split.split_touching(mask) -> 정수(int32) 라벨 영상, 0 = 배경.
- 기준 동작은 ImageJ 의 Process > Binary > Watershed 입니다. ${IJ}/ij/plugin/filter/EDM.java 의 toWatershed 와 ${IJ}/ij/plugin/filter/MaximumFinder.java (EDM 용 분기, 허용차 0.5, SEGMENTED 출력) 를 읽고 무엇을 하는지 파악하세요. ImageJ 는 나뉜 물체 사이에 1픽셀 폭의 선을 배경으로 만듭니다.
- SPEC 5.4 의 방식: 거리 지도의 봉우리 '영역'(한 점이 아니라 허용차 안에서 이어진 영역)을 표식으로 워터셰드. 정확한 유클리드 거리 변환을 쓰세요(근사 마스크 거리 금지).
- 나뉜 물체 사이의 경계선 픽셀은 0(배경)으로 둡니다. 그래서 결과에서 (labels > 0) 의 8-연결 성분이 라벨과 일대일이어야 합니다(테스트로 확인. 이렇게 해야 measure_objects(labels > 0) 가 같은 물체를 잽니다).
- 라벨 번호는 위에서 아래, 왼쪽에서 오른쪽으로 훑을 때 처음 만나는 픽셀 순서(1부터)로 매깁니다.
- 어떤 라벨이 분리로 생긴 것인지 알 수 있어야 합니다(SPEC: 분리된 물체에 화면에서 표시를 답니다): split_touching_info(mask) -> (labels, info) 를 함께 공개하세요. info 는 라벨별로 '원래 한 덩어리가 몇 개로 나뉘었는지' 또는 '분리로 생긴 라벨인지'를 담습니다. split_touching 은 labels 만 돌려주는 얇은 함수입니다.
- 큰 영상에서 전체 거리 변환을 한 번에 하지 말고 8-연결 덩어리의 경계 상자 단위로 처리하세요.

[지켜야 할 결과]
- 한 알은 나뉘지 않습니다: 타원 낟알, 400×150 직사각형(축에 나란한 것과 기울인 것), 오목부가 있는 낟알 모양(콩팥 모양), 속 빈 고리(바깥 600×540). 여러 방향·크기에서 확인하세요.
- 맞닿은 두 알은 둘로 나뉩니다. ImageJ Watershed 대비 넓이 2 % 이내가 기준인데 ImageJ 를 돌릴 수 없으므로, 대칭인 두 타원(끝과 끝, 옆과 옆, 비스듬히, 조금 겹친 것)에서 '잘록한 목을 지나는 선으로 나눈 넓이'라는 기하학적 정답과 2 % 이내인지로 확인하세요. 크기가 다른 두 알, 세 알이 한 줄로 붙은 경우도 넣으세요.
- 가장자리가 울퉁불퉁한(잡음 있는) 긴 낟알이 잘못 둘로 나뉘는지도 시험해서, 나뉘는 조건이 있으면 숨기지 말고 measured_numbers 와 not_verified 에 적으세요. MaximumFinder 의 실제 규칙(허용차 0.5, EDM 을 8비트로 바꿀 때의 처리 등)과 우리 구현이 어디서 달라질 수 있는지도 적으세요.

[속도] tools/bench_split.py: 4960×7016 에 낟알 300개(그중 30쌍은 맞닿게)인 마스크에서 시간을 재서 적으세요.
`

const ACCEPT = `
당신은 구현자와 독립된 검수자입니다. 구현 코드를 보지 않고, 명세만 보고 '임시 수용 테스트'를 씁니다.
배경: 원래 묶음에는 완료 기준인 tests/golden(ImageJ 1.54u 기준값 포함)이 있는데 이 세션에는 올라오지 않았습니다. 그것이 올 때까지 쓸 임시 기준을 tests/acceptance 에 만듭니다. tests/golden 과 tests/fixtures 는 만들지 마세요.
읽을 것: docs/SPEC.md 4장, 5장, 6장, 7장의 출력 정의, 8장(공개 함수와 기준 테스트 표), 10장. 그리고 plantimg/api.py(서명만).
${COMMON}
[추가 규칙]
- plantimg/ 안의 구현 파일(api.py 외)은 읽지 마세요. 다른 에이전트가 지금 구현 중이라 테스트가 실패하거나 NotImplementedError 가 나는 것은 정상입니다. 실패한다고 기대값을 바꾸지 마세요.
- 기대값의 출처는 셋뿐입니다: (가) 합성 영상을 만들 때 아는 정답(픽셀 수), (나) 정의에서 직접 계산한 값(테스트 안의 독립적인 무식한 방법), (다) SPEC 에 적힌 숫자. 출처를 테스트마다 주석으로 적으세요.
- ImageJ 정의의 둘레·타원은 해석적 참값과 다릅니다(SPEC 4.3). 둘레·타원 기대값은 닫힌 식이 있는 경우(축에 나란한 직사각형, 1×1, 2×2)와 SPEC 인용값만 쓰세요. ImageJ 소스(${IJ})는 정의를 확인하는 데 읽어도 됩니다.
[내 파일] tests/acceptance/__init__.py, tests/acceptance/synth.py(합성 영상 생성기. 고정 시드, 결정적), tests/acceptance/conftest.py, tests/acceptance/test_a01_io_korean_path.py, test_a02_measure_definitions.py, test_a03_split_touching.py, test_a04_color_ratio.py, tests/acceptance/README.md

[내용: SPEC 8장의 기준 테스트 표를 본뜹니다. 공개 함수 다섯 개(plantimg.api)만 부릅니다]
- a01: 한글·공백·괄호 경로에서 PNG·TIFF·JPEG 읽고 쓰기. 무손실 형식은 완전 일치. 실패하면 예외.
- a02: measure_objects.
  · 키 14개가 모두 있는지, 물체 없는 마스크는 [].
  · 면적 = 픽셀 수(구멍 제외), X·Y = 픽셀 좌표 평균 + 0.5.
  · Feret = 물체 픽셀 모서리 점들 사이 최대 거리, MinFeret = 볼록껍질의 최소 캘리퍼 폭, RectL·RectW = 넓이 최소 회전 사각형, Solidity = 면적 / 볼록껍질 넓이: 테스트 안에서 무식한 방법으로 직접 계산해 비교(상대오차 0.01 %). 모양: 타원 여러 방향, 기울인 직사각형, 오목한 낟알, 고리.
  · 축에 나란한 직사각형 400×150: 둘레 2(w+h) − 4(2 − √2), Major 451.35·Minor(손유도), AR 2.667, Feret √(400²+150²).
  · SPEC 4.1 의 '정의별 차이': 직사각형에서 장폭비_타원(2.667)과 Feret 비가 다르다는 것, 고리에서 Major 가 바깥지름보다 훨씬 작고 Feret 은 바깥지름과 같다는 것.
  · SPEC 4.3 인용값: 600×200 타원 둘레 1402.6, 원형도 0.602(타원 방향·래스터 규칙은 명세에 없으므로 축에 나란한 타원·픽셀 중심 규칙으로 가정했다고 적고, 허용오차 0.3 % 로 별도 테스트 하나로 분리).
  · 단위 환산: mm_per_px = 25.4/600 일 때 길이·면적·비율.
  · Circ. = 4π·Area/Perim.² (1 초과 시 1), AR = Major/Minor, Round = 4·Area/(π·Major²) 의 항등 관계.
- a03: split_touching. 맞닿은 두 타원은 라벨 2개(대칭이면 두 넓이가 서로 2 % 이내이고 합이 원래 넓이의 98 % 이상), 한 알(타원, 직사각형, 오목한 낟알, 고리)은 라벨 1개이고 픽셀이 원래와 같음. 반환은 정수 배열, 0 = 배경.
- a04: classify_by_samples. 정답을 아는 합성 영상 세 종류: 낟알 안의 배(C01 을 본뜸), 잎의 황화·괴사 반점(C02, 번짐+잡음 판 포함), 밝은 배경의 염색한 줄기 단면 고리(C03, 강 = 가운데 빈 곳). 깨끗한 영상은 범주별 픽셀 수가 정답과 완전히 일치. 번짐·잡음 영상은 넓이 0.5 %, 비율 0.5 %p. samples 는 dict 로 배경을 포함하고, 반환 (labels, names) 에서 names 는 dict 키 순서라고 가정(명세의 서명 그대로)하되 가정한 점을 README 에 적으세요.
- README.md: 이 폴더가 임시 기준이며 묶음의 tests/golden 이 오면 그것이 우선이라는 것, 각 기대값의 출처, 명세가 모호해서 가정한 것의 목록.

끝나면 ${PY} -m pytest tests/acceptance -q 를 돌려 '수집이 되고 테스트 자체의 오류(문법, 생성기 버그)가 없는지'만 확인하세요. 생성기의 정답(픽셀 수)이 맞는지는 생성기만 따로 돌려 확인하세요. 구현이 없어서 나는 실패는 그대로 두고 개수를 보고하세요.
`

phase('Implement')
const specs = [
  { key: 'measure', prompt: MEASURE, effort: 'high' },
  { key: 'acceptance', prompt: ACCEPT, effort: 'high' },
  { key: 'io_scale', prompt: IO_SCALE },
  { key: 'segment', prompt: SEGMENT, effort: 'high' },
  { key: 'split', prompt: SPLIT, effort: 'high' },
]
const results = await parallel(specs.map(s => () =>
  agent(s.prompt, { label: `impl:${s.key}`, phase: 'Implement', schema: IMPL_SCHEMA, effort: s.effort })
    .then(r => ({ key: s.key, result: r }))
))
const done = results.filter(Boolean)
const missing = specs.map(s => s.key).filter(k => !done.some(d => d.key === k && d.result))
if (missing.length) log(`결과가 돌아오지 않은 모듈: ${missing.join(', ')}`)
return { done, missing }
