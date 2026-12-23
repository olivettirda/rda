"""코어 흐름을 한 순서로 묶은 함수(docs/SPEC.md 3장, 5.3, 5.4, 10장, 11장).

화면(Phase 4)과 일괄 처리(Phase 7)가 같은 순서를 쓰도록, 물체 분리 뒤의 처리 순서를 이 파일
한 곳에 고정합니다.

공개 함수
- separate_objects(mask, recipe='종자', settings=None, mm_per_px=None)
      물체 마스크 → 최종 물체 라벨 영상(까락·지경 제거(켰을 때)·잡티 제거·붙은 물체 분리·구멍 처리·가장자리 제외·
      크기 거르기).
- analyze_image(rgb, samples=None, auto=None, mm_per_px=None, recipe='종자', settings=None, ...)
      사진 한 장 → 분류(표본색 또는 자동 임계값) → separate_objects → 계측 → 색 범주 비율·평균 색.
- RECIPE_DEFAULTS : 레시피별 기본 설정(SPEC 5.3 표).
- DEFAULT_MIN_AREA_MM2, DEFAULT_MIN_AREA_PX : 최소 면적의 기본값(사용자 결정 D4. 아래 '최소 면적').
- THIN_ORDER_DESCRIPTION : 까락·지경 제거를 켰을 때 분석 조건의 처리 순서(conditions['order']) 맨 앞에 넣는 줄.
- SG_RECIPES : SG 값(plantimg.sg.measure_objects_sg)을 재는 엔진 레시피(종자만. 사용자 결정 2026-12-10 추천 2).

SG 값(SG 3단계. 사용자 결정 2026-12-10)
    종자 레시피(SG_RECIPES)이면 analyze_image 가 최종 라벨 영상(아래 '기본 순서' 6) 뒤의 번호)을 그대로
    plantimg.sg.measure_objects_sg(None, mm_per_px, labels=labels) 에 넘겨 'sg_rows' 에 둡니다. 그래서 sg_rows 의
    'label' 과 rows 의 'Label' 은 같은 물체입니다. 잴 수 없는 물체(한 줄짜리 등)도 번호와 함께 행이 있고 값만 NaN
    입니다. rows(ImageJ 정의)는 바꾸지 않습니다. 잎·줄기 단면 레시피는 SG 값을 재지 않고 'sg_rows' 가 None 입니다.

까락·지경 제거(SG 2단계. 사용자 결정 2026-12-10 '원형으로', '나머지는 추천안대로'. 근거 docs/SPEC_추가_SG방식_종자형태.md 4장)
    설정 'thin_iterations'(세기 N, 정수 0~15)와 'thin_kernel'(요소 모양 'rect' 정사각형 | 'disk' 원형)입니다. 세 레시피
    모두 기본값은 세기 0(끔)과 'disk' 입니다(질문 A, 추천 6·14). 공개 함수 plantimg.sg.remove_thin_parts 의 인자
    기본값은 추가 명세 7장대로 'rect' 이고, 여기 기본값과 다릅니다.
    - 자리(추천 1): 다른 후처리보다 먼저 합니다(아래 '기본 순서' 0). 추가 명세 4장의 순서('구멍 메우기 → 까락·지경 제거
      → 잡티 → 가장자리 → 분리')는 아래 'segment.postprocess 와의 관계'의 I-01·G-01 문제가 생기는 순서라 쓰지 않습니다.
    - 세기 0 이면 이 단계를 부르지 않습니다. 그래서 라벨·rows·counts 의 기존 키·조건의 기존 키가 바탕 커밋(3bf6b07)과
      비트 단위로 같습니다(tests/unit/test_pipeline_thin.py 가 합성 장면 100 조합의 지문으로 지킵니다).
    - 분석 조건(추천 5): conditions 에 세기, 요소 모양, 사라지는 폭(px, 축척이 있으면 mm)을 남깁니다. counts 에 지운
      픽셀 수와 통째로 사라진 조각 수를 남깁니다.
    - 까락으로만 이어진 두 알은 이 단계에서 갈립니다. 갈린 물체에는 '분리' 표시를 붙이지 않습니다(추천 12).
    - 세기가 약하면 까락이 끊긴 토막이 남을 수 있습니다. 토막은 1) 잡티 제거가 최소 면적으로 지웁니다.
    - F(c) 로 열므로 가는 부분이 구멍을 둘러싸 고리가 되면(얇은 벽의 고리, 네 변의 띠) 지워지지 않습니다. 띠에 닿은
      낟알은 띠와 한 조각이라 그 까락도 지워지지 않습니다(종자 레시피에서는 가장자리 제외로 띠와 함께 빠짐).
    - 원형 요소는 네 변의 띠처럼 영상 모서리를 채운 조각의 모서리를 몇 픽셀 둥글게 깎습니다(정사각형 요소는 깎지
      않음). 띠에 낟알이 닿은 합성 장면에서 분리를 켜면 이 몇 픽셀만으로 분리 결과가 달라져, 띠에 닿은 안쪽 낟알 하나가
      띠와 함께 빠졌습니다(세기 0 에서 물체 24개, 세기 4 원형에서 23개. 2026-12-10 확인). 띠에 아무것도 닿지 않으면
      띠가 있든 없든 라벨이 같았습니다(tests/unit/test_pipeline_thin.py).

사용자 결정(2026-12-08, docs/DECISIONS.md)
    D1 흐린 테두리의 중간색: 값을 보정하지 않습니다. 표본색 분류에서 배경과 범주 A 사이의 중간색이 제삼의
       범주 B 로 가면 analyze_image 의 'warnings' 에 'edge_midtone_category' 를 넣습니다(_midtone_spans,
       _edge_band_counts). 화면·QA 그림용이며 결과표(rows)에는 넣지 않습니다. 권고(advice)의 '예: 색'은
       BACKDROP_EXAMPLES(파랑, 검정, 흰색. 값은 색 상수 파일 plantimg.colors.BACKDROP_EXAMPLE_COLORS) 가운데 배경
       표본색을 그 색으로 바꿔 같은 판정을 다시 했을 때 경고가 없고 지금 배경과 같은 이름이 아닌 첫 색입니다
       (_backdrop_check, 독립 검증 CORE-1). 표본색만으로 하는 두 판정(_midtone_spans, _backdrop_check)의 결과는
       표본색·범주 이름·배경 이름에만 달렸으므로, 같은 표본으로 여러 사진을 처리할 때 다시 계산하지 않게 내용 기반
       키의 작은 캐시(_MIDTONE_CACHE_MAX 개, 잠금으로 스레드 안전, 돌려줄 때마다 복사)를 둡니다(독립 검증 V-10).
       V-D1-01(2026-12-08 '추천안대로'): 표본색 구성만으로 걸리고 이 사진에 근거(details[EDGE_EVIDENCE_KEY] =
       배경과 A 사이 테두리에 낀 B 픽셀 수)가 0 이면 level 'info', banner '' 입니다(QA 그림의 주의 줄에서 빼고 화면
       에서만 '알림'). 근거가 1 이상이면 예전 그대로 level 'warning' 입니다. level 의 값은 WARNING_LEVELS 입니다.
       근거는 띠 안 B 가운데 같은 물체의 A 까지 max(EDGE_BAND_PX, min(EDGE_BETWEEN_RATIO × 물체 안쪽 반지름,
       EDGE_BETWEEN_MAX_PX)) 이하인 것을 셉니다(EDGE_BETWEEN_DEFINITION. 독립 검증 VI-01: 번짐 고리가 두꺼워도 근거가
       0 이 되지 않게. 독립 확인 VR-01: 번짐 고리의 너비는 물체 크기가 아니라 광학(px)에 달렸으므로 px 상한을 둠).
       근거 0 인 경고('알림')의 권고는 테두리가 흐린 사진에서 볼 곳과, 두껍게 낀 B 층은 근거로 세지 않는다는 것을
       적습니다(독립 확인 VI-06, _midtone_advice. 2026-12-08 독립 확인 VE-02: 번짐이 상한보다 넓으면 근거가 0 이어도
       거짓 면적이 클 수 있으므로 '확인할 것이 없다'고 단정하지 않음).
    D2 세 알·네 알 덩어리의 가운데 쐐기 조각: ImageJ 와 같이 따로 한 물체로 둡니다(값 그대로). 분리로 생긴
       물체마다 'outer_boundary_share'(바깥 경계 몫)를 세고, SPLIT_SUSPECT_SHARE 보다 작으면 flags 에
       'split_suspect' 를 더하고 'warnings' 에 'split_suspect' 하나를 넣습니다.
    D4 최소 면적: 축척이 있으면 mm² 기본값(DEFAULT_MIN_AREA_MM2 = 50 × (25.4/600)² mm², 2026-12-08 V-D4-01 과 함께 확정),
       축척이 없을 때만 50 px. 분석 조건(conditions['min_area_used'])에 mm² 값(줄이지 않은 값, 0.0896…)과
       이 영상의 px 문턱(px_equivalent)을 함께 남깁니다.
    V-D4-01 구멍 처리(2026-12-08, '추천안대로'): 구멍 메우기를 켜면 ImageJ 'Include holes' 와 같은 뜻으로, 물체의
       바깥 윤곽 안을 모두 그 물체로 칩니다(아래 '기본 순서' 3). 그래서 낟알 넓이가 dpi·최소 면적과 상관없습니다.
       ImageJ 와 다른 곳은 하나뿐입니다(아래 'ImageJ 와 일부러 다르게 한 곳').
    D5 analyze_image 는 plantimg.api 의 여섯 번째 공개 함수입니다.

뺄 물체 후보 표시(Phase 10, 2026-12-22, docs/SPEC.md 5.6)
    종자 레시피(OBJECT_MARK_RECIPES)에서 결과 물체가 OBJECT_MARK_MIN_COUNT(10)개 이상이면 analyze_image 가 계측 뒤에
    물체 dict 의 'flags' 끝에 'odd_shape'(모양 다름: 충실도 < ODD_SHAPE_SOLIDITY 또는 넓이 > ODD_SHAPE_AREA_RATIO ×
    중앙값)와 'short_piece'(싸라기 의심: Feret < SHORT_PIECE_FERET_RATIO × 중앙값)를 더하고, 표시가 붙은 물체가
    있으면 알림(level 'info') 'odd_shape_objects'·'short_pieces' 를 냅니다. 중앙값은 '기준 물체'(many_small_objects 의
    작은 물체가 아닌 것)로 세고, 표시도 기준 물체에만 붙입니다. 기준 물체의 충실도 중앙값이
    OBJECT_MARK_MIN_MEDIAN_SOLIDITY 미만이면(지경·까락이 붙은 정조처럼 물체 대부분이 볼록하지 않음) 표시하지 않습니다.
    결과 값·열·요약은 바꾸지 않고, 표시는 결과표에 넣지 않습니다. 문턱의 근거는 이 파일 앞쪽 상수 설명에 있습니다.
    축척이 없으면 analyze_image 의 'warnings' 에 'no_scale'(banner NO_SCALE_BANNER)을 넣습니다.
    경고의 순서는 WARNING_ORDER(no_scale → auto_threshold_disagree → large_object → edge_midtone_category →
    background_midtone_category → thin_removed_objects → thin_fragments → many_small_objects → split_suspect →
    edge_removed_largest → odd_shape_objects → short_pieces)입니다. auto_threshold_disagree 부터 many_small_objects 까지
    (thin_fragments 빼고) 다섯은 Phase 9(2026-12-21) 실제 스캔 대조에서, thin_fragments·edge_removed_largest 는 Phase 9b
    에서, 맨 끝 둘은 Phase 10(2026-12-22)에서 더한 경고입니다(docs/SPEC.md 5.5). banner 는 QA 그림에
    '주의' 라벨 뒤에 붙일 한국어 이유 한 줄(BANNER_MAX_CHARS 자 이하, cp949 로 인코딩되는 글자, 느낌표 없음)입니다
    (docs/DESIGN.md 2.2, 6장 '주의', 7장 문구). message 와 advice 는 각각 WARNING_MAX_SENTENCES(3) 문장 이하이고,
    한 문장에 한 뜻만 적습니다(쉼표로 두 뜻을 잇는 '~되어,', '~므로,', '~하고,' 꼴을 쓰지 않음. DESIGN 7장).
    경고 글에 넣는 범주 이름이 느낌표 등을 빼고 나서 비거나 빈칸뿐이면 '범주 N'(N = 범주 순서의 1부터 센 자리,
    _shown_name)으로 적습니다(독립 검증 V-11). details 에는 원래 이름을 그대로 둡니다.

기본 순서와 그 뜻
    ImageJ 에서 'Binary > Watershed 뒤에 Analyze Particles' 를 하는 것과 같은 뜻을 따릅니다
    (SPEC 4장: 기본 정의는 ImageJ Analyze Particles, 5.3: Exclude on edges). 곧 분리를 먼저 하고,
    가장자리 제외·구멍 메우기·크기 거르기는 '최종 물체마다' 적용합니다. 구멍 메우기를 켜면 ImageJ 의
    'Include holes' 켬, 끄면 꺼짐과 같은 뜻입니다(V-D4-01, 2026-12-08).
    낱말: 물체 A 의 '자기 구멍' H(A) 는 A 가 아닌 픽셀 가운데, A 가 아닌 픽셀만 지나는 4-연결 경로로 영상 밖에
    닿지 못하는 픽셀 전부입니다. 벽은 A 하나뿐이고 다른 물체·분리선·배경은 모두 지나갈 수 있습니다
    (scipy.ndimage.binary_fill_holes(A) 에서 A 를 뺀 것과 같음). F(A) = A ∪ H(A) 는 A 의 바깥 윤곽 안 전체이고,
    경계 상자와 첫 픽셀(맨 윗줄의 가장 왼쪽)은 A 와 같습니다.
    0) 까락·지경 제거(세기 N 이 1 이상일 때만): 입력 마스크의 8-연결 조각 c 마다 F(c)(c 혼자의 구멍을 메운 모양)를
       요소 모양으로 열고(침식 뒤 같은 만큼 팽창), c 의 픽셀 가운데 그 안에 남은 것만 둡니다(_remove_thin_by_piece).
       폭이 2N + 1 px 에 못 미치는 부분이 사라집니다. 구멍은 구멍으로 남습니다. F(c) 로 열기 때문에 가장자리 가까운
       반사광 구멍의 얇은 벽이 뚫리지 않고, 네 변의 띠(G-01)도 안쪽 전체를 품은 F 로 열려 그대로 남습니다.
       영상 밖은 배경으로 봅니다(테두리를 따라 붙은 까락도 지워짐). 아래 1)~6) 은 이 결과 마스크를 입력으로 봅니다.
    1) 잡티 제거: 입력 마스크의 8-연결 조각 c 가운데 최소 면적보다 작은 것을 먼저 뺍니다.
       구멍 메우기를 켰으면 넓이는 c 혼자를 벽으로 한 |F(c)|(구멍까지 친 넓이)이고, 껐으면 픽셀 수 |c| 입니다.
       |c| 가 문턱 이상이면 F 를 계산하지 않습니다(빠르게 하려는 것). 남을 물체 A ⊂ c 는 F(A) ⊂ F(c) 이므로
       이 판정은 ImageJ 가 남길 물체를 빼지 않습니다. 따로 떨어진 조각이라 다른 물체의 분리에는 영향이 없습니다.
       뺀 잡티 자리는 배경이 되므로, 구멍 안에 든 잡티는 그 구멍의 일부가 됩니다.
    2) 분리가 켜져 있으면 split_touching_info(구멍을 메우지 않은 마스크), 꺼져 있으면 8-연결 번호 붙이기.
    2.5) 분리 의심(D2)의 바깥 경계 몫은 3) 전에 2) 직후의 라벨로 셉니다(흡수된 픽셀을 그 물체로 세지 않게).
    3) 구멍 처리(구멍 메우기를 켰을 때만): 라벨을 첫 픽셀의 래스터 순서로 돌며, 이미 흡수된 라벨은 건너뛰고,
       라벨 A 마다 자기 구멍 H(A) 를 A 로 채웁니다. H(A) 안의 다른 라벨은 크기·색·개수와 상관없이 A 에 '흡수'되어
       따로 세지 않습니다(겹 고리 A ⊃ B ⊃ C 는 B·C 모두 A 에). H(A) 안의 분리선 픽셀도 A 가 됩니다.
       흡수는 5) 의 크기 판정과 상관없이 합니다(ImageJ 가 판정과 상관없이 ip.fill(mask) 를 하는 것과 같음).
       예외 하나: 가장자리 제외가 켜져 있고 A 의 경계 상자가 영상 테두리에 닿으면(4) 에서 빠질 물체), H(A) 를
       4-연결 조각으로 나눠 다른 라벨이 든 조각은 메우지 않고 그 라벨들을 '풀어 줍니다'(흡수하지 않음). 풀어 준
       라벨은 래스터 순서로 뒤에 오므로 자기 차례에 같은 규칙으로 처리됩니다. 다른 라벨이 없는 조각만 A 로 채웁니다.
       분리선을 거쳐 바깥이나 다른 라벨 쪽으로 4-연결되는 구멍과, 분리를 켰을 때 여러 라벨이 함께 둘러싼 틈(세 알
       사이)은 어느 H 에도 들지 않으므로 0 으로 남습니다(ImageJ 와 같음). 분리를 끄면 맞닿은 세 알은 한 라벨이므로
       그 틈은 그 라벨의 자기 구멍이 되어 메워집니다.
    4) 가장자리 제외가 켜져 있으면 영상 테두리에 닿은 최종 물체를 뺍니다.
    5) 최소 면적: 3) 뒤의 넓이(구멍 메우기를 켰으면 |F(A)|, 결과표 Area 와 같은 넓이)가 최소 면적보다 작은 최종
       물체를 뺍니다(분리로 생긴 작은 조각 포함). 흡수된 라벨은 objects 에도 excluded 에도 넣지 않습니다.
       최소 면적은 settings 에 주지 않으면 축척이 있을 때 DEFAULT_MIN_AREA_MM2(mm²), 없을 때 50 px 입니다.
       mm² 는 이 영상의 px 문턱(mm² ÷ (mm/px)², 정수와 상대 1e-9 안이면 그 정수)으로 바꿔 1)·5) 에 씁니다.
    6) 남은 물체에 래스터 순서(measure.label_objects 와 같은 규칙: 맨 윗줄, 그 줄의 가장 왼쪽 픽셀)로
       1 부터 다시 번호를 붙입니다. 흡수는 첫 픽셀을 앞당기지 않으므로 순서는 2) 뒤 첫 픽셀 순서 그대로입니다.
       서로 다른 라벨은 8-이웃으로 맞닿지 않으므로(분리선이 있음) measure_labels(labels) 와
       measure_objects(labels > 0) 의 순서와 값이 같습니다.

segment.postprocess 와의 관계(중요)
    붙은 물체 분리를 할 때는 segment.postprocess 를 먼저 부르지 말고 이 흐름을 쓰십시오.
    postprocess 는 마스크 전체에 '구멍 메우기 → 잡티 제거 → 가장자리 제외' 를 한 뒤 분리에 넘기므로
    다음 문제가 생깁니다(검증 보고).
    - I-01: 서로 맞닿은 세 알 사이에 갇힌 배경까지 '구멍'으로 메워져, 분리가 두 알을 한 물체로 남깁니다.
    - G-01: 스캔 네 변에 밝은 띠가 있으면 띠 안쪽 전체가 '구멍'으로 메워져 띠와 한 덩어리가 되고,
      그 덩어리가 가장자리 물체로 빠져 물체가 0개가 됩니다.
    - O-01: 가장자리 제외를 분리 앞에 하면 테두리에 닿은 낟알과 맞닿은 안쪽 낟알까지 함께 빠집니다
      (ImageJ 의 Watershed 뒤 Analyze Particles 와 다른 결과).
    - O-02: 잡티 제거가 분리 앞에서만 적용되어, 분리로 생긴 최소 면적 미만 조각이 결과에 남습니다.
    분리를 하지 않을 때도 이 흐름은 postprocess 와 같거나(대부분의 영상) 위 G-01 의 경우에 더 맞는 결과를
    냅니다. postprocess 는 지우지 않고 그대로 둡니다.

ImageJ 와 일부러 다르게 한 곳(하나)
    - ImageJ 는 테두리로 빠진 물체 안의 물체도 함께 지우지만, 여기서는 풀어서 따로 판정합니다.
      ImageJ 의 Include holes 는 물체를 측정한 뒤 판정과 상관없이 바깥 윤곽 안 전체를 지웁니다
      (ij/plugin/filter/ParticleAnalyzer.java 의 analyzeParticle: ip.fill(mask)). 그래서 스캔 네 변에 밝은 띠가
      찍히면(G-01, 분리 끔) 띠 안의 낟알이 모두 사라집니다. 여기서는 가장자리 제외로 빠질 물체만 안쪽 물체를
      흡수하지 않습니다. 이 예외는 '어떤 물체를 목록에 넣는가'만 바꾸고, ImageJ 와 함께 남는 물체의 넓이는
      바꾸지 않습니다. 그래서 가장자리 제외를 켜고 테두리 물체 안에 최소 면적 이상인 다른 물체가 있으면 물체 수가
      ImageJ 보다 많을 수 있습니다. 풀어 준 물체는 'ImageJ 에서 테두리 물체가 없었다면 남았을 물체'와 넓이까지
      같습니다(분리 끔·px 문턱에서 tests/crosscheck/test_imagej_include_holes.py 가 실제 ImageJ 1.54p 결과로 확인.
      분리를 켠 경우와 mm² 문턱은 실제 ImageJ 로 확인하지 않음).
    - (다른 점이 아니라 같은 점) 분리선은 ImageJ 처럼 배경(0)으로 남습니다. 분리로 생긴 작은 조각을 5) 에서
      빼도 그 사이의 선 픽셀은 옆 물체에 돌려주지 않습니다.

알아 둘 것
    - 구멍 메우기를 켠 레시피(종자, 그리고 잎에서 메움을 켠 경우)에서는 물체의 바깥 윤곽 안에 든 것(반사광
      구멍, 그 안의 먼지, 고리 안의 물체)이 크기와 상관없이 그 물체의 넓이에 들어가고 따로 세지 않습니다.
      줄기 단면 사진을 종자 레시피로 돌리면 고리 안의 물체가 모두 흡수되어 물체가 1개만 나옵니다.
      흡수된 물체 수는 counts['absorbed_objects'] 에 남습니다(화면에서 보여 줄 수 있게).
    - 분리를 끈 채 맞닿은 낟알들이 고리 모양으로 다른 낟알을 둘러싸면 가운데 낟알이 덩어리에 흡수됩니다
      (ImageJ 와 같음). 분리를 켜면 생기지 않습니다.
    - 1) 은 구멍 메우기를 켜면 구멍까지 친 넓이로 판정합니다. 픽셀 수는 최소 면적보다 작지만 구멍까지 치면 넘는
      가는 고리 모양 조각(예: 600 dpi 에서 픽셀 32개로 구멍까지 84 px 인 고리)은 물체로 남습니다(ImageJ 와 같음).
    - 분리를 켜면 메우지 않은 구멍이 거리 지도에 들어갑니다. 반사광 구멍이 하나 있는 낟알 300개를
      메우지 않고 분리에 넣었을 때 잘못 나뉜 것은 0개였습니다(1차 검증 hole_split.py). 9900 × 14000 합성
      스캔(구멍 난 낟알 83개)에서도 낟알 수는 정답과 같았습니다. 반사광 구멍이 우연히 분리선에 닿아 분리선을
      거쳐 바깥과 이어지면 그 구멍은 메우지 않습니다(ImageJ 와 같음. 맞닿은 두 알 260장 실험에서 8장, 1~9 px).
    - 예전 구멍 규칙('맞닿은 라벨이 하나뿐인 구멍만 채움', _process_holes)은 지우지 않고 남겨 두었지만
      separate_objects 는 쓰지 않습니다.
    - 결과 수치는 잰 그대로입니다. 보정·평활·추정을 하지 않습니다.
"""

import copy
import math
import numbers
import threading
import time
from collections import OrderedDict

import cv2
import numpy as np
from scipy import ndimage

from . import __version__
from .colors import BACKDROP_EXAMPLE_COLORS
from .measure import measure_labels
from .qa import MARK_PRIORITY, ODD_MARK, SHORT_MARK, mark_for_flags
from .ratio import category_ratios, mean_color
from .segment import auto_threshold_values, classify_by_samples, mask_from_labels, segment_auto, segment_auto_detail
from .sg import THIN_DEFAULT_KERNEL, THIN_KERNELS, THIN_MAX_ITERATIONS, measure_objects_sg, remove_thin_parts
from .split import split_touching_info

__all__ = [
    "RECIPE_DEFAULTS",
    "SETTING_KEYS",
    "DEFAULT_MIN_AREA_MM2",
    "DEFAULT_MIN_AREA_PX",
    "SPLIT_SUSPECT_SHARE",
    "NO_SCALE_BANNER",
    "BANNER_MAX_CHARS",
    "WARNING_ORDER",
    "WARNING_LEVELS",
    "EDGE_EVIDENCE_KEY",
    "EDGE_BETWEEN_RATIO",
    "EDGE_BETWEEN_MAX_PX",
    "EDGE_BETWEEN_DEFINITION",
    "EDGE_SPANS_LIMIT",
    "BACKDROP_EXAMPLES",
    "WARNING_MAX_SENTENCES",
    "THIN_ORDER_DESCRIPTION",
    "MANY_SMALL_REF_RANK",
    "MANY_SMALL_RATIO",
    "MANY_SMALL_MIN_COUNT",
    "MANY_SMALL_SHARE",
    "MIN_AREA_SUGGEST_RATIO",
    "MIN_AREA_SUGGEST_DIGITS",
    "MIN_AREA_ORIGIN_SUGGESTED",
    "MIN_AREA_SUGGEST_DEFINITION",
    "floor_significant",
    "suggested_min_area",
    "min_area_suggestion_record",
    "LARGE_OBJECT_SHARE",
    "LARGE_OBJECT_MIN_MM2",
    "LARGE_OBJECT_MIN_PX",
    "LARGE_OBJECT_RECIPES",
    "AUTO_DISAGREE_RATIO",
    "AUTO_DISAGREE_MIN_LOST",
    "BG_MIX_BETWEEN_SHARE",
    "THIN_LOST_REF_RANK",
    "THIN_LOST_SMALL_RATIO",
    "THIN_FRAGMENT_RATIO",
    "EDGE_REMOVED_CONTACT_RATIO",
    "EDGE_REMOVED_SPAN_RATIO",
    "OBJECT_MARK_RECIPES",
    "OBJECT_MARK_MIN_COUNT",
    "ODD_SHAPE_FLAG",
    "SHORT_PIECE_FLAG",
    "ODD_SHAPE_SOLIDITY",
    "ODD_SHAPE_AREA_RATIO",
    "SHORT_PIECE_FERET_RATIO",
    "OBJECT_MARK_MIN_MEDIAN_SOLIDITY",
    "OBJECT_MARK_CODES",
    "object_mark_banner",
    "object_mark_message",
    "object_mark_groups",
    "resolve_settings",
    "separate_objects",
    "analyze_image",
]

# ---------------------------------------------------------------------------
# 레시피 기본값(SPEC 5.3 표)
# ---------------------------------------------------------------------------

# 최소 면적의 기본값(사용자 결정 D4, 2026-12-08: '모두 추천안대로', 검증 번호 SG-01).
# - 축척이 있으면 mm² 기본값 DEFAULT_MIN_AREA_MM2 를 씁니다(세 레시피 모두 같은 값).
# - 축척이 없을 때만 px 기본값 DEFAULT_MIN_AREA_PX(50 px)를 씁니다.
# DEFAULT_MIN_AREA_MM2 는 '600 dpi 에서 지금까지의 50 px 와 같은 넓이' = 50 × (25.4 / 600)² mm²
# (약 0.0896 mm²)입니다. 이 숫자는 2026-12-08 V-D4-01(ImageJ Include holes 방식)과 함께 확정했습니다('나머지는
# 추천안대로'). 바뀌면 이 상수 하나만 고치십시오.
# 그래서 600 dpi(와 축척 없음)에서는 결과가 예전과 같고, 300 dpi 에서는 문턱이 12.5 px,
# 1200 dpi 에서는 200 px 가 됩니다(docs/DECISIONS.md D4).
DEFAULT_MIN_AREA_PX = 50
DEFAULT_MIN_AREA_MM2 = 50 * (25.4 / 600) ** 2
_DEFAULT_MIN_AREA_PX = DEFAULT_MIN_AREA_PX           # 예전 이름(지우지 않습니다)

# mm² 문턱을 px 문턱으로 바꿀 때, 정수 px 와의 상대 차이가 이 값 이하이면 그 정수로 봅니다.
# 50 × (s × s) 와 (50 × s) × s 처럼 계산 순서만 다른 값이 마지막 자리에서 어긋나, 600 dpi 에서
# 넓이가 정확히 50 px 인 물체가 빠지는 일을 막으려는 것입니다(부동소수 오차는 1e-15 수준).
_AREA_REL_TOL = 1e-9

# 분리 의심 표시(사용자 결정 D2)의 문턱. 분리로 생긴 물체의 바깥 경계 몫(_outer_boundary_shares)이
# 이 값보다 작으면 flags 에 'split_suspect' 를 더합니다. 값(라벨·계측)은 바꾸지 않습니다.
SPLIT_SUSPECT_SHARE = 0.15

# 경고(analyze_image 의 'warnings')의 글 약속(docs/DESIGN.md 2.2, 6장 '주의', 7장 문구)
# - banner: QA 그림의 주의 줄(draw_qa 기본: 사진 아래 흰 여백)에 '주의' 라벨(그리는 쪽 plantimg.qa.draw_qa 가
#   붙임) 뒤에 쓸 이유 한 줄입니다.
#   '주의' 라벨은 넣지 않습니다. BANNER_MAX_CHARS 자 이하, 줄바꿈 없음, cp949 로 인코딩되는 글자만, 느낌표 없음.
# - 순서: WARNING_ORDER. 단위가 바뀌는 '축척 없음'을 맨 앞에 둡니다(QA 그림에서 줄이 접혀도 먼저 보이게).
#   그 뒤는 처리 단계 순서입니다: 분리(자동 임계값·배경) → 색(흐린 테두리·배경 표본 사이) → 까락·지경 제거 → 최소 면적
#   → 붙은 물체 분리. Phase 9(2026-12-21, 실제 스캔 대조 보고서 9.1 의 (1)~(5))에서 다섯 code 를 더했습니다. 예전 세
#   code(no_scale, edge_midtone_category, split_suspect)의 서로 간 순서는 그대로입니다.
#   Phase 9b(GrainShape 대조 F5·F3)에서 둘을 더했습니다: 까락·지경 제거로 잘린 조각(thin_fragments)은 같은 단계의
#   thin_removed_objects 바로 뒤, 가장자리 물체 제외(4 단계)로 빠진 큰 물체(edge_removed_largest)는 분리(2 단계) 뒤인
#   맨 끝입니다. 앞의 여덟 code 의 서로 간 순서는 그대로입니다.
#   Phase 10(2026-12-22, P10-2)에서 둘을 맨 끝에 더했습니다: 계측 뒤에 세는 뺄 물체 후보 알림 odd_shape_objects
#   (모양 다름, 번호 옆 '△')와 short_pieces(싸라기 의심, 번호 옆 '싸'). 앞의 열 code 의 서로 간 순서는 그대로입니다.
BANNER_MAX_CHARS = 40
WARNING_ORDER = ("no_scale", "auto_threshold_disagree", "large_object", "edge_midtone_category",
                 "background_midtone_category", "thin_removed_objects", "thin_fragments", "many_small_objects",
                 "split_suspect", "edge_removed_largest", "odd_shape_objects", "short_pieces")
# 경고 dict 의 'level' 이 가질 수 있는 값(사용자 결정 V-D1-01, 2026-12-08 '추천안대로'). 다른 값은 내지 않습니다.
# - 'warning': split_suspect 와, 이 사진의 근거(details[EDGE_EVIDENCE_KEY])가 1 이상인 edge_midtone_category.
#              banner 가 언제나 있습니다.
# - 'info'   : no_scale(예전부터 'info'. banner NO_SCALE_BANNER 가 있음)과, 이 사진의 근거가 0 인
#              edge_midtone_category(banner '').
# QA 그림의 주의 줄에 넣을지는 level 이 아니라 banner 로 정합니다: banner 가 '' 인 경고는 주의 줄로 그리지 않습니다
# (plantimg.qa.draw_qa 의 _check_banner 와 tools/phase3_qa.py 의 banner_lines 가 빈 글을 건너뜁니다).
# 결정 V-D1-01 의 '화면에서만 알림'은 level 'info' 이면서 banner 가 '' 인 경고입니다. no_scale 도 level 'info' 이므로
# level 만으로 '알림'을 고르면 축척 없음도 '알림'이 됩니다(축척 없음의 표시는 이 결정에 들지 않습니다).
WARNING_LEVELS = ("warning", "info")
# 흐린 테두리 경고(edge_midtone_category)에서 '이 사진의 근거' 수가 든 details 키. 물체 안 범주 B 픽셀 가운데 배경에서
# EDGE_BAND_PX 안의 테두리에 있으면서, 같은 물체의 범주 A 픽셀까지의 거리가 max(EDGE_BAND_PX, min(EDGE_BETWEEN_RATIO ×
# 그 물체의 안쪽 반지름, EDGE_BETWEEN_MAX_PX)) 이하인 수(배경과 A 사이에 얇게 낀 B, _edge_band_counts 의
# 'between_by_category')입니다.
# 이 값이 0 이면 level 'info', banner '' 입니다(V-D1-01). 정의 글은 details['between_definition'] 에 둡니다.
# 예전에는 'category_px_in_band_near_from'(A 까지도 EDGE_BAND_PX 안)을 근거로 썼습니다. 그러면 번짐이 넓어 B 고리가
# 4 px 보다 두꺼울 때(흐린 테두리가 가장 심할 때) 근거가 0 이 되어 경고가 QA 그림에서 빠졌습니다(독립 검증 VI-01).
# 예전 키는 값과 뜻을 그대로 details 에 남깁니다.
EDGE_EVIDENCE_KEY = "category_px_between_background_and_from"
# message 와 advice 의 문장 수 상한(각각). 한 문장에 한 뜻만 적으므로(DESIGN 7장) 흐린 테두리 경고의 message 는
# '분류 사실 → 면적 영향 → 이 사진의 근거' 세 문장, advice 는 길어야 '사실 → 할 일 → 보정하지 않음' 세 문장입니다.
WARNING_MAX_SENTENCES = 3

# 축척이 없을 때의 banner(이 글자 그대로. 2026-12-08 디자인 기준에 맞춰 한국어로 바꿨습니다.
# 예전 값은 영문 ASCII 'NO SCALE - values in px' 였습니다)
NO_SCALE_BANNER = "축척 없음: 길이·면적이 px 단위입니다"

# ---------------------------------------------------------------------------
# Phase 9(2026-12-21) 실제 스캔 대조에서 나온 경고 다섯 가지의 문턱(docs/SPEC.md 5.5)
# ---------------------------------------------------------------------------
# 문턱은 사용자가 준 실제 스캔 사진(저장소에 넣지 않음)과 합성 장면으로 '뜰 곳에서 뜨고, 뜨지 말 곳에서 안 뜸'을
# 확인해 정했습니다. 사진에서 나온 수는 저장소에 적지 않습니다(사용자 허락 전). 경고는 값을 바꾸지 않습니다.
#
# (1) many_small_objects(모든 레시피): 물체가 아주 많고 대부분이 작을 때 '최소 면적을 올려 보십시오'.
#     기준 넓이 = 넓이 순으로 MANY_SMALL_REF_RANK 번째 물체의 넓이(물체가 그보다 적으면 판정하지 않음).
#     '작은 물체' = 넓이가 기준 넓이 × MANY_SMALL_RATIO 보다 작은 물체.
#     작은 물체가 MANY_SMALL_MIN_COUNT 개 이상이고 전체 물체의 MANY_SMALL_SHARE 이상이면 냅니다.
#     기준을 최소 면적에 두지 않은 까닭: 최소 면적을 낟알 크기 가까이 올린 사진(낟알 수백 알)에서도 낟알이 모두
#     '최소 면적의 몇 배 안'이 되어 뜨기 때문입니다. 넓이 가중 중앙값을 쓰지 않은 까닭: 봉투 조각 같은 큰 물체 하나가
#     넓이를 차지하면 낟알까지 모두 '작은 물체'가 되기 때문입니다. 10번째 물체는 큰 물체 몇 개에 흔들리지 않습니다.
#     물체가 모두 작은 빈 사진(낟알 없음)에서는 기준도 작아 뜨지 않습니다(알려진 한계).
MANY_SMALL_REF_RANK = 10
MANY_SMALL_RATIO = 0.1
MANY_SMALL_MIN_COUNT = 100
MANY_SMALL_SHARE = 0.5
#     Phase 11(2026-12-22, 결정 P11-E): details 에 최소 면적 제안 값을 더합니다. 제안 값 = MIN_AREA_SUGGEST_RATIO × 기준 넓이
#     (규칙 R1. '작은 물체'의 경계와 같은 값)를 유효숫자 MIN_AREA_SUGGEST_DIGITS 자리로 내린 값입니다. 축척이 있으면 mm² 에서
#     내리고(suggested_min_area_mm2) 그 값을 이 사진의 px 로 바꾼 값을 suggested_min_area_px 에 적습니다. 축척이 없으면 px 에서
#     내립니다. 내린 값은 기준 넓이의 0.1배 이하이므로 '작은 물체'가 아닌 물체(기준 물체)는 이 값으로 다시 분석해도 남습니다.
#     기본값(DEFAULT_MIN_AREA_MM2, 결정 D4/SG-01)은 바꾸지 않습니다. 제안 값은 화면 알림 안의 단추로만 씁니다.
MIN_AREA_SUGGEST_RATIO = MANY_SMALL_RATIO
MIN_AREA_SUGGEST_DIGITS = 2
MIN_AREA_ORIGIN_SUGGESTED = "제안(10번째 물체 넓이의 0.1배)"
# (2) large_object(LARGE_OBJECT_RECIPES 만): 남은 물체 하나가 사진 넓이의 LARGE_OBJECT_SHARE 이상이고 넓이가
#     LARGE_OBJECT_MIN_MM2 이상이면 '배경을 잘못 잡았을 수 있음'. 낟알을 세는 종자 레시피에서만 냅니다. 잎·줄기 단면은
#     물체 하나가 사진의 큰 몫을 차지하는 것이 정상이라 내지 않습니다. Phase 11(2026-12-22, 결정 P11-A)부터 가장자리
#     제외로 빠진 물체('excluded' 의 reason 'edge')도 같은 문턱으로 봅니다(details['edge_excluded']). 종이가 봉투·그림자
#     띠를 거쳐 사진 테두리에 닿아 통째로 빠지면 남은 쓰레기 물체만 결과에 남고 알림이 하나도 없었기 때문입니다(저장소 밖
#     실제 스캔). 짙은 종이 사진의 테두리 띠는 사진의 20 % 에 못 미쳐 뜨지 않음을 확인했습니다. 넓이 하한을 둔 까닭: 낟알 몇 알만 담은 작은 사진(잘라 낸 사진, 시험용 합성 장면)에서는 낟알 하나도
#     사진의 20 % 를 넘을 수 있습니다. 10 cm²(1000 mm²)는 종자 하나로는 나올 수 없는 넓이(콩·옥수수 낟알도 1 cm² 안팎)이고
#     종이 한 장(A6 도 약 155 cm²)보다는 훨씬 작습니다. 축척이 없으면 최소 면적 기본값(DEFAULT_MIN_AREA_MM2)처럼 600 dpi 로
#     보고 px 로 바꾼 LARGE_OBJECT_MIN_PX 를 씁니다.
LARGE_OBJECT_SHARE = 0.20
LARGE_OBJECT_MIN_MM2 = 1000.0
LARGE_OBJECT_MIN_PX = LARGE_OBJECT_MIN_MM2 / (25.4 / 600) ** 2
LARGE_OBJECT_RECIPES = ("종자",)
# (3) auto_threshold_disagree(모든 레시피, 자동 임계값 Triangle 일 때): 같은 히스토그램에서 Otsu 임계값도 세어
#     Triangle 임계값이 Otsu 의 AUTO_DISAGREE_RATIO 배 이상이면 냅니다. 배경이 대부분인 사진에서 Triangle 은 배경
#     봉우리 가까이에 잡혀 Otsu 보다 낮은 것이 보통입니다. Triangle 이 Otsu 보다 크게 높으면 물체를 잃을 수 있습니다
#     (실제 스캔에서 낟알을 모두 잃은 사진이 이 경우였음). Otsu 를 쓸 때는 내지 않습니다: Otsu 는 보통 Triangle 보다
#     높아 둘의 비로는 정상 사진과 가를 수 없고, Triangle 이 Otsu 보다 높았던 사진에서도 Otsu 결과는 낟알을 모두
#     찾았습니다. 계산된 임계값과 분리 결과는 바꾸지 않고 Otsu 값은 경고의 details 에만 남깁니다.
#     함께 보는 조건(AUTO_DISAGREE_MIN_LOST): Otsu 가 물체로 본 픽셀 가운데 Triangle 이 배경으로 본 몫이 이 값 이상일 때만
#     냅니다. 잡음 없는 합성 영상(배경이 한 색)에서는 두 임계값이 모두 0 가까이여서 비가 1.5 를 넘어도 두 방법이 같은
#     픽셀을 물체로 봅니다(놓친 것이 없음). 낟알을 잃은 실제 스캔에서는 이 몫이 0.05 보다 훨씬 컸습니다.
AUTO_DISAGREE_RATIO = 1.5
AUTO_DISAGREE_MIN_LOST = 0.05
# (4) background_midtone_category(표본색 분류에서 배경 표본색이 둘 이상일 때): 배경 표본 두 색을 섞은 색이 물체
#     범주로 분류되면 냅니다(흐린 테두리 경고와 같은 방식: EDGE_MIX_STEPS 단계, 두 섞는 모형, classify_by_samples).
#     이 사진의 근거 = 물체 안에서 섞은 색이 가는 범주의 픽셀 가운데 EDGE_BAND_PX 안에 짝의 두 배경 표본색 각각에
#     가장 가까운 배경 범주 픽셀(메운 구멍 안 포함)이 함께 있는 픽셀의 몫이 BG_MIX_BETWEEN_SHARE 이상인 물체(두 배경
#     색 사이에 얇게 낀 물체). 근거가 있으면 level 'warning', 없으면 'info'·banner ''(흐린 테두리와 같음).
#     처음에는 '둘레 배경 가운데 두 색이 각각 5 % 이상'으로 셌는데, 실제 스캔(검은 종이 + 흰 여백 표본)에서 낟알의
#     반사광(흰 표본에 가까움)과 검은 종이가 함께 둘레에 잡혀 진짜 낟알 다수가 근거로 셌습니다. 그래서 물체 픽셀 몫으로
#     바꿨습니다. 두 색 사이의 띠 조각은 거의 모든 픽셀이 두 색 사이에 끼고, 낟알은 둘레 일부만 그렇습니다.
#     사진마다 경고 하나입니다. 배경 표본색이 하나이면 계산하지 않습니다(흐린 테두리 판정의 캐시와 호출 수는 그대로).
BG_MIX_BETWEEN_SHARE = 0.5
# (5) thin_removed_objects(모든 레시피, 까락·지경 제거를 켰을 때): 제거 전 8-연결 조각 가운데 최소 면적 이상이던
#     것(잡티 제거와 같은 판정: 구멍 메우기를 켰으면 구멍까지 친 넓이)이 제거 때문에 결과에서 사라졌으면 그 수를 셉니다.
#     사라짐 = 제거 뒤 픽셀이 하나도 남지 않음(통째로, details 'lost_whole') 또는 남은 픽셀의 8-연결 조각이 모두 1) 잡티
#     제거(최소 면적)에서 빠짐(details 'lost_below_min_area'. 재수정 V2-01: 처음에는 통째로 사라진 것만 세어, 작은 핵이
#     남았다가 최소 면적에 걸려 빠진 낟알을 세지 않았습니다). 지우는 폭(2N + 1 px, 축척이 있으면 mm)과 남은 물체 폭
#     (MinFeret)의 중앙값을 나란히 적습니다. 기존 counts 의 'thin_removed_pieces'(통째로 사라진 모든 조각)는 그대로 둡니다.
#     Phase 9b 에서 두 가지를 더 뺍니다(값·분리 결과는 그대로이고, 세는 수만 바뀝니다).
#     - 재확인 R-01: 제거하지 않았어도 결과 물체가 아니었을 조각은 세지 않습니다. 가장자리 제외를 켰으면 경계 상자가
#       영상 테두리에 닿은 조각(details 'not_result_edge'), 구멍 메우기를 켰으면 다른 조각 A 의 자기 구멍 H(A) 안에 든
#       조각(3) 에서 A 에 흡수됨. 가장자리 제외로 안쪽을 풀어 주는 테두리 조각 A 는 빼고 봄. details 'not_result_in_hole').
#       분리를 끈 경우 이 판정은 '제거하지 않은 분석의 결과 물체'와 똑같습니다(시험이 견줌).
#     - W(5) 먼지: 기준 넓이 = '제거하지 않았으면 결과 물체였을 조각'(위 R-01 과 최소 면적을 거친 조각)의 넓이(구멍 메우기를
#       켰으면 구멍까지 친 넓이) 가운데 THIN_LOST_REF_RANK 번째로 큰 것. 사라진 조각 가운데 넓이가 기준 넓이 ×
#       THIN_LOST_SMALL_RATIO 보다 작은 것은 세지 않고 수만 details 'lost_small_excluded' 에 남깁니다. 그런 조각이
#       THIN_LOST_REF_RANK 개보다 적으면 기준이 없으므로 빼지 않습니다(낟알 몇 알만 찍은 사진에서 낟알을 먼지로 보지 않게).
#       기준과 비는 (1) many_small_objects 와 같은 값입니다(먼지와 물체를 가르는 같은 약속).
#     - 분리를 켠 경우(2026-12-21 재수정, 독립 검증 V2-9b-01): 위 조각 단위 판정을 쓰지 않습니다. 분리를 켜면 제거 전 조각
#       하나가 여러 물체가 되고, 테두리 띠에 붙은 가는 낟알처럼 분리로 갈라져야 결과 물체가 되는 것도 있어 조각 단위로는
#       사라진 수가 양쪽(덜 셈·더 셈)으로 어긋났습니다(처음 9b 판은 이를 '드문 경우'라 적었으나 독립 검증 V2 의 분리 켬
#       무작위 장면 434개 가운데 261개가 어긋났음). 그래서 같은 마스크를 같은 설정에서 세기만 0 으로 한 번 더
#       분석해(separate_objects) 그 결과 물체를 '제거하지 않은 분석의 결과 물체'로 삼고, 물체마다 제 픽셀(그 물체의 첫 픽셀이 든 제거 전 8-연결 조각에 든
#       픽셀. 구멍 메우기로 들어간 다른 조각과 메운 구멍은 뺌) 가운데 제거 뒤에 남은 것이 제거한 결과의 물체에 하나도
#       들지 않으면 사라진 것으로 셉니다(제거로 지워진 픽셀이 다른 결과 물체의 메운 구멍에 들어간 것은 남은 것이 아님).
#       제 픽셀이 제거 뒤 하나도 남지 않았으면 'lost_whole', 남았지만 결과 물체에 들지 못했으면
#       'lost_below_min_area' 입니다. 먼지 기준 넓이는 그 결과 물체 넓이의 THIN_LOST_REF_RANK 번째입니다(정확한 값).
#       값·분리 결과는 그대로이고 경고의 수만 바뀝니다. 분석을 한 번 더 하므로 분리와 제거를 함께 켜면 시간이 더 듭니다
#       (9900 × 14000 합성 사진에서 잰 값은 docs/SPEC.md 5.5). 제거로 지운 픽셀이 없으면 다시 분석하지 않습니다.
THIN_LOST_REF_RANK = MANY_SMALL_REF_RANK
THIN_LOST_SMALL_RATIO = MANY_SMALL_RATIO
# (6) thin_fragments(모든 레시피, 까락·지경 제거를 켰을 때. Phase 9b, GrainShape 대조 F5): 제거 전 한 조각이 제거로
#     둘 이상의 부분(8-연결)으로 갈렸을 때, 가장 큰 부분(픽셀 수)을 몸통으로 보고 몸통의 THIN_FRAGMENT_RATIO 배보다 작은
#     나머지 부분에서 결과 물체(최소 면적 이상, 가장자리 제외 뒤에 남은 물체)가 나왔으면 그 물체 수를 셉니다.
#     thin_removed_objects(결과에서 사라진 물체)와 반대쪽 일입니다: 이쪽은 잘려 나온 조각이 따로 물체로 남아 물체 수가
#     늘어난 경우입니다. 비를 둔 까닭: 까락으로만 이어진 비슷한 크기의 두 알이 제거로 갈리는 것은 바라는 동작이라 뜨면
#     안 됩니다(두 부분의 넓이 비가 1 가까이). GrainShape 공개 사진(Xu 2025, doi:10.5281/zenodo.15515366, CC BY 4.0)
#     231장을 표본색·가장자리 제외 끔·최소 면적 1000 px 로 분석하고 세기 15 로 잘랐을 때, 잘려 나와 결과 물체로 남은
#     조각의 넓이는 몸통의 0.35배(정사각형 요소)·0.21배(원형 요소) 이하였습니다(그런 사진 71장·30장에서 모두 뜸).
#     0.5 는 그것과 비슷한 크기의 두 알(1 가까이) 사이에서 고른 값입니다.
THIN_FRAGMENT_RATIO = 0.5
# (7) edge_removed_largest(모든 레시피, 가장자리 제외를 켰을 때. Phase 9b, GrainShape 대조 F3): 가장자리 제외로 빠진
#     물체 가운데, 넓이가 최소 면적 이상이고 남은 물체 어느 것보다 크며(남은 물체가 없어도 해당) 띠 모양이 아닌 것이
#     있으면 냅니다. 낟알의 까락·지경 끝만 사진 테두리에 닿아 사진의 주인공 낟알이 통째로 빠진 경우입니다.
#     띠 모양 = 영상 테두리 위에 놓인 픽셀 수가 EDGE_REMOVED_CONTACT_RATIO × √넓이 보다 많은 물체(스캐너 여백 띠·종이
#     가장자리처럼 테두리를 따라 길게 닿은 것. 빠지는 것이 맞으므로 세지 않음). 까락 끝만 닿은 낟알은 닿은 길이가 낟알
#     크기(√넓이)보다 훨씬 짧습니다: GrainShape 공개 사진에서 테두리에 닿아 빠진 낟알 22장은 √넓이의 0.026~0.132배였고,
#     실제 스캔의 여백 띠는 이보다 훨씬 컸습니다(수는 작업 보고에만). 1.0 은 '같은 넓이 정사각형의 한 변보다 길게 닿음'입니다.
#     남은 물체를 둘러싼 틀 모양도 세지 않습니다: (가) 자기 구멍 안에 결과 물체가 있음(닫힌 틀), (나) 결과 물체가 있고
#     경계 상자가 영상의 너비와 높이를 함께 EDGE_REMOVED_SPAN_RATIO 이상 덮음(스캐너 여백이 두 변 이상을 두른 ㄱ·ㄷ 자 틀).
#     여백 틀은 까락·지경 제거를 세게 켜면 테두리에 닿은 부분이 깎여 테두리에 조금만 닿은 채 남으므로 띠 모양 판정을
#     빠져나갑니다(실제 스캔에서 확인. 수는 작업 보고에만). 낟알 한 알은 사진을 가로세로로 함께 거의 다 걸치지 않습니다:
#     GrainShape 에서 빠진 낟알 22장의 경계 상자는 너비의 0.58~1.00배였지만 높이는 0.25배 이하였습니다(0.9 는 그
#     사이에서 고른 값).
EDGE_REMOVED_CONTACT_RATIO = 1.0
EDGE_REMOVED_SPAN_RATIO = 0.9

# ---------------------------------------------------------------------------
# Phase 10(2026-12-22): 뺄 물체 후보 표시(물체 표시 'odd_shape'·'short_piece', docs/SPEC.md 5.6)
# ---------------------------------------------------------------------------
# 결과 값·열·요약은 바꾸지 않습니다. analyze_image 가 계측(rows) 뒤에 물체 dict 의 'flags' 에 표시를 더하고, 표시가 붙은
# 물체가 있으면 경고(level 'info') 하나씩을 냅니다. 빼는 것은 사용자가 화면에서 합니다(자동으로 빼지 않음).
# - 레시피: OBJECT_MARK_RECIPES(엔진 레시피 '종자' = 앱의 '종자 형태'·'종자 색 비율'·'배 면적비')만. 잎·줄기 단면은
#   물체 모양이 낟알처럼 고르지 않아 표시하지 않습니다.
# - 물체 수: 결과 물체(가장자리 제외·최소 면적 뒤 번호가 붙은 물체)가 OBJECT_MARK_MIN_COUNT 개 이상일 때만 셉니다
#   (중앙값이 뜻이 있게. many_small_objects 의 기준 순위와 같은 10).
# - 기준 물체: 결과 물체 가운데 넓이가 MANY_SMALL_REF_RANK 번째로 큰 물체 넓이의 MANY_SMALL_RATIO 배 이상인 것
#   (many_small_objects 의 '작은 물체'가 아닌 것. 위 10번째 물체도 들므로 기준 물체는 10개 이상). 넓이·Feret 중앙값은
#   기준 물체로 세고, 표시도 기준 물체에만 붙입니다. 계획(주 작업자 P10-1)은 '결과 물체 전부의 중앙값'이었는데, 저장소 밖
#   실제 스캔 대조에서 앱 기본 최소 면적으로 분석하면 먼지가 물체의 대부분이라 중앙값이 먼지 크기가 되어 낟알 대부분이
#   '넓이 > 3 × 중앙값'으로 걸렸습니다(낟알을 뺄 후보로 잘못 보이게 하는 일). 기준 물체로 세면 같은 사진·설정에서 낟알이
#   걸리지 않았습니다. 기준 물체가 아닌 아주 작은 물체(먼지)는 표시하지 않습니다(그것은 many_small_objects 의 일:
#   최소 면적을 올려 빼는 것이 맞음). 사용자가 화면에서 뺀 물체는 엔진이 모르므로 함께 셉니다.
# - 대부분이 볼록한 사진만: 기준 물체의 충실도 중앙값이 OBJECT_MARK_MIN_MEDIAN_SOLIDITY(= ODD_SHAPE_SOLIDITY) 미만이면
#   두 표시를 모두 붙이지 않습니다. 이 규칙은 '물체 대부분이 볼록한 낟알'이라는 전제에서만 뜻이 있기 때문입니다.
#   공개 자료 GrainShape(정조 한 알 사진 231장, 지경·까락이 붙어 있음)의 낟알을 20알씩 무작위로 묶어 보면, 이 문이
#   없을 때 낟알의 89 % 가 '모양 다름', 14 % 가 '싸라기 의심'으로 걸렸습니다(지경·까락 때문에 충실도가 낮고 길이가
#   고르지 않음). 문을 두면 0 % 입니다(docs/검증기록.md 5장). 저장소 밖 실제 스캔(현미)에서는 이 문 때문에 낟알 표시가
#   늘거나 줄지 않았습니다.
# - 'odd_shape'(모양 다름, 낟알 아님 의심): 충실도(Solidity, ImageJ 정의) < ODD_SHAPE_SOLIDITY 또는
#   넓이(구멍 처리 뒤 픽셀 수) > ODD_SHAPE_AREA_RATIO × 넓이 중앙값.
#   충실도 0.80: 저장소 밖 실제 스캔(현미, 사람 판정이 있는 사진)에서 낟알 한 알의 충실도는 모두 이 값보다 컸고, 봉투·
#   비닐 반사·라벨 조각은 대부분 작았습니다(넓이 조건까지 더하면 거의 모두 걸림. 맞닿은 두 알도 충실도로 걸림). 넓이 3배:
#   충실도가 높아도 아주 큰 물체(세 알 이상 덩어리, 큰 조각)를 잡으려는 것이고, 낟알 한 알의 넓이는 중앙값의 3배에 크게 못
#   미쳤습니다(계획의 출발점 그대로).
# - 'short_piece'(싸라기 의심): 최대 지름(Feret) < SHORT_PIECE_FERET_RATIO × Feret 중앙값. 근거는 싸라기의 정의
#   '길이가 완전한 낟알 평균 길이의 3/4 미만'(Codex Standard for Rice CXS 198-1995 부속서의 head rice·broken kernel 정의,
#   농림축산식품부 「쌀 등급 및 단백질함량 기준」의 싸라기 정의. docs/REFERENCES.md R1·R2)입니다.
#   중앙값은 '완전한 낟알의 평균 길이'를 대신하는 근사입니다: 깨진 알이 많으면 중앙값이 낮아져 덜 걸립니다. Feret 은
#   레시피의 길이 정의와 상관없이 씁니다(표시는 정의와 무관하고, 결과표의 열은 그대로입니다).
# 화면·QA 그림의 표시 글자는 '?'(분리 의심) > '△'(모양 다름) > '싸'(싸라기 의심) > '!'(분리로 생김·테두리) 의 우선순위로
# 한 글자입니다(plantimg.qa, plantimg.app.session). 표시는 결과표(엑셀·CSV)에 넣지 않습니다.
OBJECT_MARK_RECIPES = ("종자",)
OBJECT_MARK_MIN_COUNT = MANY_SMALL_REF_RANK
ODD_SHAPE_FLAG = "odd_shape"
SHORT_PIECE_FLAG = "short_piece"
ODD_SHAPE_SOLIDITY = 0.80
ODD_SHAPE_AREA_RATIO = 3.0
SHORT_PIECE_FERET_RATIO = 0.75
OBJECT_MARK_MIN_MEDIAN_SOLIDITY = ODD_SHAPE_SOLIDITY
# 알림 둘의 code → (표시 이름, 그 표시의 글자). 재수정(2026-12-22, 독립 검증 V1-V1-01·V2-V2-02): 한 물체에는 글자가
# 하나뿐이라('?' > '△' > '싸' > '!'), 표시가 붙은 물체 가운데 일부는 그 표시의 글자가 아니라 앞 글자로 그려집니다(두 표시가 다
# 붙은 물체는 '△', 분리 의심 물체는 '?'). 그래서 알림 글의 수는 표시 수(화면 [표시로 고르기] 단추 수와 같음) 그대로 두고,
# 번호 목록은 '번호 옆에 실제로 그려지는 글자'(plantimg.qa.mark_for_flags)로 묶어 적으며, banner 끝의 '(번호 옆 …)' 에는 그
# 물체들에 실제로 그려지는 글자만 적습니다(그 표시의 글자가 먼저, 나머지는 MARK_PRIORITY 차례). 사진에 '싸'가 하나도 없는데
# '(번호 옆 싸)'라고 적는 일이 없게 하려는 것입니다.
OBJECT_MARK_CODES = {"odd_shape_objects": (ODD_SHAPE_FLAG, ODD_MARK), "short_pieces": (SHORT_PIECE_FLAG, SHORT_MARK)}
_OBJECT_MARK_BANNERS = {"odd_shape_objects": ("모양이 다른 물체 %d개는 낟알이 아닐 수 있습니다(번호 옆 %s)",
                                              "모양이 다른 물체 %d개(번호 옆 %s)"),
                        "short_pieces": ("짧은 물체 %d개는 싸라기일 수 있습니다(번호 옆 %s)",
                                         "짧은 물체 %d개(번호 옆 %s)")}

# 분석 조건(conditions['objects']['min_area_used']['source'])에 적는 말
MIN_AREA_SOURCE_MM2 = "기본값(mm²)"
MIN_AREA_SOURCE_PX = "기본값(px, 축척 없음)"
MIN_AREA_SOURCE_USER = "사용자 설정"

# 값은 segment.POSTPROCESS_DEFAULTS(min_area, fill, exclude_edges) 와 segment.SPLIT_TOUCHING_DEFAULTS
# 를 합친 것과 같습니다(단위 시험에서 확인합니다). 다른 점은 값이 아니라 뜻입니다.
# - 이름: min_area → min_area_px(단위를 밝힘), 그리고 min_area_mm2 를 더했습니다.
# - min_area_px(50)는 '축척이 없을 때'의 기본값입니다. 축척이 있고 settings 에 최소 면적
#   (min_area_px, min_area_mm2 가운데 어느 키도)을 주지 않으면 resolve_settings 가 이 둘 대신
#   min_area_mm2 = DEFAULT_MIN_AREA_MM2 를 씁니다(사용자 결정 D4). 이 표의 모양은 그대로 두었습니다.
# - 적용 순서: postprocess 는 마스크 전체에 적용하고, 여기서는 분리 뒤 '최종 물체마다' 적용합니다.
# - fill: postprocess 는 마스크 전체의 모든 구멍을 메우고, 여기서는 최종 물체마다 그 물체 하나를 벽으로 본 자기
#   구멍을 메웁니다(ImageJ Include holes, V-D4-01. 세 알 사이의 틈 I-01 과 테두리 띠 G-01 의 예외는 첫머리 참고).
RECIPE_DEFAULTS = {
    "종자": {
        "split": False,             # 붙은 물체 분리: 선택(기본 끔. SPEC 2장 '떨어뜨려 놓음'이 기본)
        "fill": True,               # 구멍 메우기: 켬
        "exclude_edges": True,      # 가장자리 물체 제외: 켬
        "min_area_px": _DEFAULT_MIN_AREA_PX,    # 잡티 제거: 켬
        "min_area_mm2": None,
        "thin_iterations": 0,                   # 까락·지경 제거 세기: 0(끔. 사용자 결정 2026-12-10 추천 14)
        "thin_kernel": THIN_DEFAULT_KERNEL,     # 요소 모양: 'disk'(원형. 사용자 결정 2026-12-10 질문 A)
    },
    "잎": {
        "split": False,             # 끔
        "fill": False,              # 선택(기본 끔)
        "exclude_edges": False,     # 끔
        "min_area_px": _DEFAULT_MIN_AREA_PX,
        "min_area_mm2": None,
        "thin_iterations": 0,
        "thin_kernel": THIN_DEFAULT_KERNEL,
    },
    "줄기 단면": {
        "split": False,             # 끔
        "fill": False,              # 끔(속 빈 부분이 계측 대상)
        "exclude_edges": False,     # 끔
        "min_area_px": _DEFAULT_MIN_AREA_PX,
        "min_area_mm2": None,
        "thin_iterations": 0,
        "thin_kernel": THIN_DEFAULT_KERNEL,
    },
}

SETTING_KEYS = ("split", "fill", "exclude_edges", "min_area_px", "min_area_mm2", "thin_iterations", "thin_kernel")

# SG 값(SmartGrain 논문 정의)을 재는 엔진 레시피(SG 3단계, 사용자 결정 2026-12-10 추천 2: 종자 레시피에서만).
# 잎·줄기 단면은 SG 값을 재지 않습니다(analyze_image 의 'sg_rows' 가 None, 결과표에 SG 열이 없음).
SG_RECIPES = ("종자",)

ORDER_DESCRIPTION = [
    "잡티 제거(분리 전, 떨어진 조각마다 넓이가 최소 면적보다 작으면 뺌. 구멍 메우기를 켰으면 조각 안 구멍까지 친 "
    "넓이로, 껐으면 픽셀 수로 판정)",
    "붙은 물체 분리(split_touching_info) 또는 8-연결 번호 붙이기",
    "구멍 처리(메우기를 켰을 때만. ImageJ Include holes 와 같이 물체마다 바깥 윤곽 안의 자기 구멍을 그 물체로 채우고, "
    "그 안의 다른 물체는 크기와 상관없이 흡수함. 예외: 가장자리 제외를 켰을 때 테두리에 닿은 물체는 다른 물체가 든 "
    "구멍을 채우지 않고 그 물체를 풀어서 따로 판정함)",
    "가장자리 물체 제외(최종 물체가 영상 테두리에 닿으면 뺌. 켰을 때만)",
    "최소 면적(구멍 처리 뒤 최종 물체의 넓이 < 최소 면적이면 뺌)",
    "번호 다시 매기기(래스터 순서, measure.label_objects 와 같은 규칙)",
]

# 까락·지경 제거(세기 1 이상)를 켰을 때 conditions['order'] 의 맨 앞에 넣는 줄(SG 2단계, 2026-12-10).
# ORDER_DESCRIPTION 은 바꾸지 않습니다(세기 0 이면 conditions['order'] 가 예전과 같고, 시험이 번호로 읽습니다).
THIN_ORDER_DESCRIPTION = (
    "까락·지경 제거(세기 N 이 1 이상일 때만, 다른 후처리보다 먼저. 8-연결 조각마다 그 조각 혼자의 구멍을 메운 모양을 "
    "요소 모양으로 침식한 뒤 같은 만큼 팽창하고, 조각의 픽셀 가운데 그 안에 남은 것만 둠. 폭이 2N + 1 px 에 못 미치는 "
    "부분이 사라짐. 구멍은 구멍으로 남김. 영상 밖은 배경으로 봄)"
)

_ROW_CHUNK = 1 << 22            # 큰 영상을 줄 묶음으로 다룰 때 한 번에 다루는 픽셀 수
_EIGHT_OFFSETS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))

# ---------------------------------------------------------------------------
# 설정 확인
# ---------------------------------------------------------------------------


def _check_scale(mm_per_px):
    """mm_per_px 를 확인해 float 이나 None 으로 돌려줍니다."""
    if mm_per_px is None:
        return None
    if isinstance(mm_per_px, bool) or not isinstance(mm_per_px, numbers.Real):
        raise ValueError("mm_per_px 는 0 보다 큰 수이거나 None 이어야 합니다. 받은 값: %r" % (mm_per_px,))
    value = float(mm_per_px)
    if not (math.isfinite(value) and value > 0.0):
        raise ValueError("mm_per_px 는 0 보다 큰 유한한 수여야 합니다. 받은 값: %r" % (mm_per_px,))
    return value


def _check_bool(value, key):
    if not isinstance(value, (bool, np.bool_)):
        raise ValueError("설정 '%s' 는 True 나 False 여야 합니다. 받은 값: %r" % (key, value))
    return bool(value)


def _check_thin_iterations(value):
    """까락·지경 제거 세기(설정 'thin_iterations')를 확인해 int 로 돌려줍니다. 0 이상 THIN_MAX_ITERATIONS(15) 이하의
    정수만 받습니다. bool, 실수(4.0 포함), 글자, None 은 거절합니다(plantimg.recipes 도 이 함수로 확인합니다)."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, numbers.Integral) \
            or not 0 <= int(value) <= THIN_MAX_ITERATIONS:
        raise ValueError("설정 'thin_iterations'(까락·지경 제거 세기)는 0 부터 %d 까지의 정수여야 합니다. 받은 값: %r"
                         % (THIN_MAX_ITERATIONS, value))
    return int(value)


def _check_thin_kernel(value):
    """까락·지경 제거 요소 모양(설정 'thin_kernel')을 확인해 str 로 돌려줍니다. 'rect'(정사각형)나 'disk'(원형)만 받습니다."""
    if not isinstance(value, str) or value not in THIN_KERNELS:
        raise ValueError("설정 'thin_kernel'(까락·지경 제거 요소 모양)은 'rect'(정사각형) 또는 'disk'(원형)이어야 합니다. "
                         "받은 값: %r" % (value,))
    return str(value)


def _check_area(value, key):
    if value is None:
        return None
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, numbers.Real):
        raise ValueError("설정 '%s' 는 0 이상의 수이거나 None 이어야 합니다. 받은 값: %r" % (key, value))
    v = float(value)
    if not (math.isfinite(v) and v >= 0.0):
        raise ValueError("설정 '%s' 는 0 이상의 유한한 수여야 합니다. 받은 값: %r" % (key, value))
    return int(v) if v == int(v) and isinstance(value, numbers.Integral) else v


def resolve_settings(recipe="종자", settings=None, mm_per_px=None):
    """레시피 기본값에 settings 를 덮어써서 쓸 설정 dict 를 만듭니다.

    recipe: RECIPE_DEFAULTS 의 이름('종자', '잎', '줄기 단면').
    settings: 덮어쓸 값 dict. 키는 SETTING_KEYS 가운데 일부입니다. 모르는 키는 ValueError 입니다.
        - min_area_mm2 를 주면(None 이 아니면) 레시피의 min_area_px 는 쓰지 않습니다.
          settings 에 min_area_px 와 min_area_mm2 를 둘 다 주면 ValueError 입니다.
        - min_area_mm2 는 축척(mm_per_px)이 있어야 씁니다.
        - 최소 면적 0(또는 None 둘 다)은 잡티 제거·크기 거르기를 끕니다.
        - settings 에 min_area_px 와 min_area_mm2 가운데 어느 키도 없으면 기본값을 씁니다(사용자 결정 D4).
          축척이 있으면 min_area_mm2 = DEFAULT_MIN_AREA_MM2(min_area_px 는 None),
          축척이 없으면 레시피의 min_area_px(DEFAULT_MIN_AREA_PX = 50).
          두 키 가운데 하나라도 있으면(값이 None 이어도) 위의 예전 규칙을 그대로 따릅니다.
        - thin_iterations: 까락·지경 제거 세기 N. 0 부터 THIN_MAX_ITERATIONS(15) 까지의 정수(bool·실수·글자는 거절).
          0 이면 끕니다(세 레시피 모두 기본값 0). thin_kernel: 요소 모양 'rect'(정사각형) 또는 'disk'(원형, 기본값).
          separate_objects 첫머리의 '0) 까락·지경 제거'를 보십시오.
    mm_per_px: 축척. 0 보다 큰 수이거나 None 이어야 합니다(아니면 ValueError).
    돌려주는 값: SETTING_KEYS 를 모두 가진 새 dict.
    """
    return _resolve(recipe, settings, mm_per_px)[0]


def _resolve(recipe, settings, mm_per_px):
    """resolve_settings 의 본체입니다. (설정 dict, 최소 면적의 출처 글) 을 돌려줍니다."""
    if recipe not in RECIPE_DEFAULTS:
        raise ValueError("레시피 이름 %r 을(를) 모릅니다. 쓸 수 있는 이름: %s" % (recipe, list(RECIPE_DEFAULTS)))
    cfg = dict(RECIPE_DEFAULTS[recipe])
    given = dict(settings or {})
    unknown = [k for k in given if k not in SETTING_KEYS]
    if unknown:
        raise ValueError("모르는 설정 이름 %s 이(가) 있습니다. 쓸 수 있는 이름: %s" % (unknown, list(SETTING_KEYS)))
    scale = _check_scale(mm_per_px)
    if "min_area_px" in given or "min_area_mm2" in given:
        source = MIN_AREA_SOURCE_USER
    elif scale is not None:
        cfg["min_area_px"] = None
        cfg["min_area_mm2"] = DEFAULT_MIN_AREA_MM2
        source = MIN_AREA_SOURCE_MM2
    else:
        source = MIN_AREA_SOURCE_PX
    if given.get("min_area_mm2") is not None:
        if given.get("min_area_px") is not None:
            raise ValueError("최소 면적은 min_area_px 와 min_area_mm2 가운데 하나만 주십시오.")
        cfg["min_area_px"] = None
    elif given.get("min_area_px") is not None:
        cfg["min_area_mm2"] = None
    cfg.update(given)
    for key in ("split", "fill", "exclude_edges"):
        cfg[key] = _check_bool(cfg[key], key)
    cfg["min_area_px"] = _check_area(cfg["min_area_px"], "min_area_px")
    cfg["min_area_mm2"] = _check_area(cfg["min_area_mm2"], "min_area_mm2")
    cfg["thin_iterations"] = _check_thin_iterations(cfg["thin_iterations"])
    cfg["thin_kernel"] = _check_thin_kernel(cfg["thin_kernel"])
    if cfg["min_area_mm2"] is not None and cfg["min_area_px"] is not None:
        raise ValueError("최소 면적은 min_area_px 와 min_area_mm2 가운데 하나만 주십시오.")
    if cfg["min_area_mm2"] is not None and scale is None:
        raise ValueError("min_area_mm2 를 쓰려면 축척(mm_per_px)이 있어야 합니다. 축척이 없으면 min_area_px 를 주십시오.")
    return cfg, source


def _px_threshold(cfg, scale):
    """최소 면적을 이 영상의 px 문턱으로 바꿉니다. 최소 면적이 None 이면 None 입니다.

    mm² 기준이면 문턱 = min_area_mm2 / (s × s) 입니다. 이 값이 어떤 정수 px 와 상대 _AREA_REL_TOL(1e-9)
    안에서 같으면 그 정수로 봅니다. 예: 600 dpi(s = 25.4/600)에서 DEFAULT_MIN_AREA_MM2 는 50 px,
    PNG 의 600 dpi 를 599.9988 로 읽은 축척에서는 49.9998 px, 300 dpi 에서 12.5 px, 1200 dpi 에서 200 px.
    """
    if cfg["min_area_mm2"] is not None:
        value = float(cfg["min_area_mm2"])
        if value <= 0.0:
            return 0.0
        thr = value / (scale * scale)
        near = round(thr)
        if near > 0 and abs(thr - near) <= _AREA_REL_TOL * near:
            thr = float(near)
        return thr
    return cfg["min_area_px"]


def _area_ok(area_px, cfg, scale):
    """넓이(픽셀 수) 배열마다 최소 면적 이상이면 True 인 bool 배열.

    mm² 기준이면 _px_threshold 로 바꾼 px 문턱과 견줍니다. 계측의 면적((A × s) × s)과 문턱이 상대 1e-9
    안에서 같은 물체는 '같은 넓이'로 보고 남깁니다(계산 순서에 따른 마지막 자리 차이를 막으려는 것).
    넓이가 최소 면적과 같으면 남깁니다.
    """
    area = np.asarray(area_px)
    thr = _px_threshold(cfg, scale)
    if thr is None or thr <= 0:
        return np.ones(area.shape, dtype=bool)
    return area >= thr


def _min_area_on(cfg):
    if cfg["min_area_mm2"] is not None:
        return cfg["min_area_mm2"] > 0
    return cfg["min_area_px"] is not None and cfg["min_area_px"] > 0


def _min_area_used(cfg, scale, source):
    """분석 조건에 남길 '실제로 쓴 최소 면적'(conditions['objects']['min_area_used'])."""
    if cfg["min_area_mm2"] is not None:
        value, unit = cfg["min_area_mm2"], "mm2"
    else:
        value, unit = cfg["min_area_px"], "px"
    return {
        "value": value,
        "unit": unit,
        "px_equivalent": _px_threshold(cfg, scale),
        "source": source,
    }


# ---------------------------------------------------------------------------
# 줄 묶음 도우미(큰 영상에서 임시 배열이 커지지 않게)
# ---------------------------------------------------------------------------

def _tick(timings, name, start):
    """timings[name] 에 start 부터 지금까지의 초를 적고 지금 시각을 돌려줍니다."""
    now = time.perf_counter()
    timings[name] = now - start
    return now


def _rows_per_chunk(width):
    return max(1, _ROW_CHUNK // max(1, width))


def _apply_lut(labels, lut):
    """labels 의 번호를 lut[번호] 로 바꿉니다(제자리)."""
    step = _rows_per_chunk(labels.shape[1])
    for a in range(0, labels.shape[0], step):
        part = labels[a:a + step]
        part[...] = lut[part]


def _lut_to_bool(labels, lut):
    """lut[labels] 를 bool 영상으로 만듭니다."""
    out = np.empty(labels.shape, dtype=bool)
    step = _rows_per_chunk(labels.shape[1])
    for a in range(0, labels.shape[0], step):
        out[a:a + step] = lut[labels[a:a + step]]
    return out


def _bincount(labels, n):
    """라벨별 픽셀 수(길이 n + 1). 0 번 칸은 배경입니다."""
    counts = np.zeros(n + 1, dtype=np.int64)
    step = _rows_per_chunk(labels.shape[1])
    for a in range(0, labels.shape[0], step):
        counts += np.bincount(labels[a:a + step].ravel(), minlength=n + 1)[: n + 1]
    return counts


def _as_mask(mask):
    arr = np.asarray(mask)
    if arr.ndim != 2:
        raise ValueError("마스크는 2차원 배열이어야 합니다. 받은 배열의 모양: %s" % (arr.shape,))
    if arr.dtype != np.bool_:
        if arr.dtype.kind not in "biuf":
            raise ValueError("마스크는 bool 이나 숫자 배열이어야 합니다. 받은 자료형: %s" % (arr.dtype,))
        arr = arr != 0
    return np.ascontiguousarray(arr)


# ---------------------------------------------------------------------------
# 0) 까락·지경 제거(SG 2단계, 사용자 결정 2026-12-10 '추천안대로' 추천 1)
# ---------------------------------------------------------------------------

def _remove_thin_by_piece(binary, iterations, kernel, judge=None, fades=None, judge_all=None, remnant=None):
    """까락·지경 제거. 8-연결 조각 c 마다 c ∩ 열기(F(c)) 만 남깁니다. binary 는 바꾸지 않고 새 bool 영상을 돌려줍니다.

    F(c) 는 c 혼자를 벽으로 본 자기 구멍을 메운 모양입니다(첫머리 '낱말'의 F 와 같은 정의, 4-연결 구멍).
    열기는 plantimg.sg.remove_thin_parts(침식 뒤 같은 만큼 팽창. 요소 모양 kernel, 세기 iterations)입니다.
    - 구멍은 구멍으로 남습니다(c 의 픽셀만 남기므로). 반사광 구멍이 가장자리 가까이 있어 벽이 얇아도, F(c) 에서는
      벽이 얇지 않으므로 깎이지 않습니다. 얇은 벽의 고리(속 빈 줄기 단면 등)도 F(c) 가 꽉 찬 원판이라 남습니다.
    - 영상 밖은 배경으로 봅니다. remove_thin_parts 를 그대로 부르면 OpenCV 가 침식할 때 영상 밖을 물체로 보아
      영상 테두리를 따라 붙은 가는 띠가 남습니다(추가 명세 7장 그대로의 동작, 그 함수의 설명). 여기서는 조각의 경계
      상자를 배경 한 줄로 덧대어 부르므로 테두리에 닿은 까락도 안쪽과 같이 지워집니다. 요소가 볼록하고 가운데에
      대해 대칭이라(정사각형, 원판), 영상 밖 픽셀에 닿는 요소는 덧댄 한 줄에도 닿습니다. 그래서 한 줄이면 됩니다.
    - 조각마다 경계 상자(+ 덧댄 한 줄) 안에서만 계산합니다. F(c) 와 그 열기는 상자 밖으로 나가지 않으므로 영상 전체에서
      계산한 것과 같습니다(tests/unit/test_pipeline_thin.py 가 영상 전체로 한 계산과 견줍니다).
    - 상자의 너비나 높이가 2N + 1 보다 작은 조각은 통째로 사라지므로 계산하지 않고 지웁니다(어느 픽셀이든 가로나
      세로로 N 떨어진 곳에 상자 밖, 곧 배경이 있고, 두 요소 모두 그 자리를 품습니다).
    - 서로 다른 조각은 8-이웃으로 맞닿지 않으므로 조각마다 따로 열어도 서로 영향이 없습니다. 다른 조각의 구멍 안에
      든 조각(반사광 구멍 안의 먼지 등)도 자기 F 로 따로 판정합니다.

    돌려주는 값: (새 bool 영상, {'removed_px': 지운 픽셀 수, 'removed_pieces': 통째로 사라진 조각 수,
        'n_pieces': 입력의 8-연결 조각 수(2026-12-21 재수정. 분리를 켰을 때 _thin_lost_split_prepare 가 조각 번호 영상의
        자료형을 고를 때 씀)})
    judge(Phase 9 갈래 W): 주면 judge(cc, stats, ids) 를 한 번 부르고 그 값을 dict 의 'lost_objects' 에 넣습니다.
        cc·stats 는 입력의 8-연결 조각 번호 영상과 cv2 통계, ids 는 통째로 사라진 조각 번호(오름차순 int 배열)입니다.
        separate_objects 가 '최소 면적 이상이던 조각이 사라진 수'(thin_removed_objects 경고)를 셀 때 씁니다.
        주지 않으면(기본) 예전과 같은 dict 입니다.
    fades(재수정 V2-01): judge 와 함께 주면, 일부만 지워진 조각마다 남은 픽셀(그 조각의 경계 상자 크기 bool 영상)로
        fades(남은 픽셀) 을 부르고, 참이면(남은 조각이 모두 1) 잡티 제거에서 빠짐) 그 조각 번호를 모아 judge 로 한 번 더
        센 값을 dict 의 'lost_faded' 에 넣습니다. 제거 뒤의 8-연결 조각은 늘 제거 전 한 조각의 부분이므로(픽셀을 지우기만
        하고, 서로 다른 조각은 8-이웃으로 맞닿지 않음) 조각마다 따로 판정해도 영상 전체의 1) 과 같습니다.
    remnant(Phase 9b): 주면 fades 대신, 일부만 지워진 조각마다 remnant(조각 번호, 상자 x, 상자 y, 남은 픽셀) 을 부르고
        참이면 그 조각을 '남은 부분이 모두 잡티 제거에서 빠진 조각'으로 모읍니다. 남은 부분이 여럿으로 갈렸는지도 그
        함수가 봅니다(thin_fragments 경고).
    judge_all(Phase 9b): 주면 judge 대신 judge_all(cc, stats, 통째로 사라진 조각 번호, remnant 가 모은 조각 번호) 를 한 번
        부르고, 돌려준 dict 를 돌려주는 dict 에 더합니다(R-01·W(5) 판정이 두 묶음을 함께 보아야 하므로).
    """
    size = 2 * iterations + 1
    n_cc, cc, stats, _ = cv2.connectedComponentsWithStats(binary.view(np.uint8), connectivity=8, ltype=cv2.CV_32S)
    width = stats[:, cv2.CC_STAT_WIDTH]
    height = stats[:, cv2.CC_STAT_HEIGHT]
    big = (width >= size) & (height >= size)
    big[0] = False
    small = ~big
    small[0] = False
    removed_px = int(stats[small, cv2.CC_STAT_AREA].sum())
    removed_pieces = int(np.count_nonzero(small))
    out = _lut_to_bool(cc, big) if removed_pieces else binary.copy()
    gone = [np.flatnonzero(small)] if judge is not None or judge_all is not None else None
    faded = [] if (judge is not None and fades is not None) or remnant is not None else None
    for k in np.flatnonzero(big):
        x, y, w, h = (int(v) for v in stats[k, :4])
        is_c = cc[y:y + h, x:x + w] == k
        # F(c): 덧댄 한 줄(배경)에서 4-연결로 닿는 'c 아닌 픽셀'을 2 로 칠하면, 나머지(c 와 자기 구멍)가 F(c) 입니다.
        padded = np.pad(is_c, 1).view(np.uint8)
        cv2.floodFill(padded, None, (0, 0), 2, flags=4)
        opened = remove_thin_parts(padded != 2, iterations, kernel)[1:-1, 1:-1]
        drop = is_c & ~opened
        n_drop = int(np.count_nonzero(drop))
        if n_drop:
            out[y:y + h, x:x + w][drop] = False
            removed_px += n_drop
            if n_drop == int(stats[k, cv2.CC_STAT_AREA]):
                removed_pieces += 1
                if gone is not None:
                    gone.append(np.array([k]))
            elif remnant is not None:
                if remnant(int(k), x, y, is_c & opened):
                    faded.append(int(k))
            elif faded is not None and fades(is_c & opened):
                faded.append(int(k))
    info = {"removed_px": removed_px, "removed_pieces": removed_pieces, "n_pieces": int(n_cc - 1)}
    if judge_all is not None:
        ids = np.sort(np.concatenate(gone)).astype(np.int64) if gone else np.zeros(0, dtype=np.int64)
        info.update(judge_all(cc, stats, ids, np.array(sorted(faded or []), dtype=np.int64)))
    elif judge is not None:
        ids = np.sort(np.concatenate(gone)).astype(np.int64) if gone else np.zeros(0, dtype=np.int64)
        info["lost_objects"] = int(judge(cc, stats, ids))
        if faded is not None:
            info["lost_faded"] = int(judge(cc, stats, np.array(sorted(faded), dtype=np.int64)))
    return out, info


# ---------------------------------------------------------------------------
# 3) 구멍 처리
# ---------------------------------------------------------------------------

def _process_holes(labels, mask, windows, fill):
    """구멍마다 맞닿은 라벨을 세고, fill 이면 라벨이 하나뿐인 구멍을 그 라벨로 채웁니다(labels 를 고침).

    labels : int32 라벨 영상(분리선과 배경은 0).
    mask   : 잡티를 뺀 물체 마스크(bool). 구멍은 이 마스크에서 정합니다(분리선은 물체 쪽입니다).
    windows: 덩어리(8-연결 성분)마다 경계 상자 (x, y, w, h).

    덩어리가 둘러싼 구멍은 그 덩어리의 경계 상자 안쪽에 완전히 들어 있습니다(구멍에서 위·아래·
    왼쪽·오른쪽 어느 쪽으로 가도 그 덩어리를 지나야 영상 테두리에 닿으므로). 그래서 경계 상자마다
    '상자 테두리에 닿지 않은 4-연결 배경 조각'을 찾으면 그것은 영상 전체에서도 온전한 구멍이고,
    모든 구멍은 그것을 둘러싼 덩어리의 상자에서 한 번 이상 찾아집니다. 겹쳐 찾아진 구멍(고리 안 물체의
    구멍 등)은 같은 판정을 받습니다.

    돌려주는 값: {'filled': [(첫 픽셀 위치, 픽셀 수, 라벨)], 'kept': [(첫 픽셀 위치, 픽셀 수, 맞닿은 라벨 수)]}
        위치는 영상을 일렬로 폈을 때의 번호(y × 너비 + x)입니다. 같은 구멍은 한 번만 적습니다.
    """
    height, width = labels.shape
    filled = {}
    kept = {}
    for x, y, w, h in windows:
        if w < 3 or h < 3:
            continue                                   # 둘러쌀 수 없는 크기
        sub = mask[y:y + h, x:x + w]
        n_bg, bg, stats, _ = cv2.connectedComponentsWithStats(
            np.logical_not(sub).view(np.uint8), connectivity=4, ltype=cv2.CV_32S
        )
        if n_bg <= 1:
            continue
        left = stats[:, cv2.CC_STAT_LEFT]
        top = stats[:, cv2.CC_STAT_TOP]
        right = left + stats[:, cv2.CC_STAT_WIDTH]
        bottom = top + stats[:, cv2.CC_STAT_HEIGHT]
        is_hole = (left > 0) & (top > 0) & (right < w) & (bottom < h)
        is_hole[0] = False                             # 0 번은 물체 자리
        if not is_hole.any():
            continue
        sub_labels = labels[y:y + h, x:x + w]
        # 구멍 픽셀은 상자 안쪽에만 있으므로 안쪽 영역의 8-이웃만 보면 됩니다.
        centre = bg[1:-1, 1:-1]
        centre_hole = is_hole[centre]
        pair_hole = []
        pair_label = []
        for dy, dx in _EIGHT_OFFSETS:
            nb_mask = sub[1 + dy:h - 1 + dy, 1 + dx:w - 1 + dx]
            nb_label = sub_labels[1 + dy:h - 1 + dy, 1 + dx:w - 1 + dx]
            sel = centre_hole & nb_mask & (nb_label > 0)
            if sel.any():
                pair_hole.append(centre[sel])
                pair_label.append(nb_label[sel])
        hole_ids = np.flatnonzero(is_hole)
        lo = np.full(n_bg, np.iinfo(np.int32).max, dtype=np.int64)
        hi = np.zeros(n_bg, dtype=np.int64)
        if pair_hole:
            ph = np.concatenate(pair_hole)
            pl = np.concatenate(pair_label).astype(np.int64)
            np.minimum.at(lo, ph, pl)
            np.maximum.at(hi, ph, pl)
            # 서로 다른 라벨 수(둘 이상인지만 쓰지만, 기록을 위해 셉니다)
            pairs = np.unique(ph.astype(np.int64) * (int(pl.max()) + 1) + pl)
            n_distinct = np.bincount(pairs // (int(pl.max()) + 1), minlength=n_bg)
        else:
            n_distinct = np.zeros(n_bg, dtype=np.int64)
        single = is_hole & (hi > 0) & (lo == hi)
        fill_lut = np.zeros(n_bg, dtype=np.int32)
        fill_lut[single] = hi[single].astype(np.int32)
        for k in hole_ids:
            row = bg[top[k], left[k]:right[k]]
            fx = int(left[k] + np.argmax(row == k))
            key = (y + int(top[k])) * width + (x + fx)
            if key in filled or key in kept:
                continue
            if single[k]:
                filled[key] = (int(stats[k, cv2.CC_STAT_AREA]), int(hi[k]))
            else:
                kept[key] = (int(stats[k, cv2.CC_STAT_AREA]), int(n_distinct[k]))
        if fill and single.any():
            target = fill_lut[bg]
            put = target > 0
            sub_labels[put] = target[put]
    return {
        "filled": sorted((k, a, lab) for k, (a, lab) in filled.items()),
        "kept": sorted((k, a, n) for k, (a, n) in kept.items()),
    }


# ---------------------------------------------------------------------------
# 3) 구멍 처리: ImageJ Include holes 방식 + 테두리 예외 하나(사용자 결정 V-D4-01, 2026-12-08)
# 위의 _process_holes(예전 규칙)는 지우지 않고 둡니다. separate_objects 는 아래 함수를 씁니다.
# ---------------------------------------------------------------------------

def _own_holes(is_a):
    """경계 상자 안의 bool 영상 is_a(물체 A 의 픽셀) 하나만 벽으로 본 자기 구멍 H(A) 를 4-연결 조각으로 나눕니다.

    'A 가 아닌 픽셀' 의 4-연결 조각 가운데 상자 테두리에 닿지 않은 것이 H(A) 의 조각입니다. 상자 밖은 A 가
    아니므로 상자 테두리에 닿은 조각은 영상 밖까지 이어지고, 닿지 않은 조각은 A 를 지나지 않고는 나갈 수 없습니다.
    그래서 scipy.ndimage.binary_fill_holes(is_a) & ~is_a(기본 구조 = 십자, 배열 밖 = 바깥)와 같은 픽셀입니다
    (빠르게 하려고 OpenCV 로 셉니다).
    돌려주는 값: (조각 수 + 1, 조각 번호 영상(0 = A 의 픽셀), 조각 통계, 조각마다 구멍인지 bool 배열)
    """
    h, w = is_a.shape
    n, comp, stats, _ = cv2.connectedComponentsWithStats(
        np.logical_not(is_a).view(np.uint8), connectivity=4, ltype=cv2.CV_32S
    )
    left = stats[:, cv2.CC_STAT_LEFT]
    top = stats[:, cv2.CC_STAT_TOP]
    is_hole = (left > 0) & (top > 0) & (left + stats[:, cv2.CC_STAT_WIDTH] < w) & (top + stats[:, cv2.CC_STAT_HEIGHT] < h)
    is_hole[0] = False                                 # 0 번은 A 의 픽셀
    return n, comp, stats, is_hole


def _keep_by_outline(keep, cc, stats, cfg, scale):
    """1) 잡티 제거(구멍 메우기를 켰을 때): 픽셀 수 |c| 가 문턱 미만인 조각만 c 혼자를 벽으로 한 |F(c)| 로 다시
    판정해, 문턱 이상이면 keep 을 True 로 바꿉니다(제자리). |F(c)| 는 경계 상자 넓이를 넘지 않으므로, 상자 넓이가
    문턱 미만이거나 상자 너비·높이가 3 미만(구멍이 생길 수 없음)인 조각은 계산하지 않습니다."""
    cand = np.flatnonzero(~keep)
    cand = cand[cand > 0]
    if cand.size == 0:
        return keep
    w = stats[cand, cv2.CC_STAT_WIDTH].astype(np.int64)
    h = stats[cand, cv2.CC_STAT_HEIGHT].astype(np.int64)
    cand = cand[(w >= 3) & (h >= 3) & _area_ok(w * h, cfg, scale)]
    for k in cand:
        x, y, ww, hh = (int(v) for v in stats[k, :4])
        _, _, st, is_hole = _own_holes(cc[y:y + hh, x:x + ww] == k)
        if not is_hole.any():
            continue
        filled = int(stats[k, cv2.CC_STAT_AREA]) + int(st[is_hole, cv2.CC_STAT_AREA].sum())
        if _area_ok(np.array([filled]), cfg, scale)[0]:
            keep[k] = True
    return keep


def _mask_holes(mask, windows):
    """마스크의 구멍(영상 테두리와 4-연결로 이어지지 않은 배경 조각)마다 (첫 픽셀 위치, 픽셀 수) 의 목록.

    windows 는 덩어리(8-연결 성분)마다 경계 상자 (x, y, w, h) 입니다. 덩어리가 둘러싼 구멍은 그 덩어리의 상자 안쪽에
    완전히 들어 있으므로 상자마다 찾으면 됩니다(_process_holes 와 같은 방법). 위치는 y × 너비 + x 이고, 같은 구멍은
    한 번만 적습니다. counts['holes_between_objects'] 를 셀 때만 씁니다.
    """
    width = mask.shape[1]
    found = {}
    for x, y, w, h in windows:
        if w < 3 or h < 3:
            continue
        n_bg, bg, stats, is_hole = _own_holes(mask[y:y + h, x:x + w])
        for k in np.flatnonzero(is_hole):
            t, lft = int(stats[k, cv2.CC_STAT_TOP]), int(stats[k, cv2.CC_STAT_LEFT])
            row = bg[t, lft:lft + int(stats[k, cv2.CC_STAT_WIDTH])]
            key = (y + t) * width + (x + lft + int(np.argmax(row == k)))
            found.setdefault(key, int(stats[k, cv2.CC_STAT_AREA]))
    return sorted(found.items())


def _absorb_own_holes(labels, slices, order, exclude_edges):
    """3) 구멍 처리(V-D4-01): 라벨마다 자기 구멍 H(A) 를 A 로 채우고 그 안의 다른 라벨을 흡수합니다(labels 를 고침).

    labels : int32 라벨 영상(2) 직후. 0 = 배경과 분리선). 각 라벨은 8-연결이고 서로 다른 라벨은 8-이웃으로 맞닿지
             않습니다. 그래서 다른 라벨 B 의 픽셀 하나가 H(A) 에 있으면 B 전체가 H(A) 안에 있습니다.
    slices : ndimage.find_objects(labels) (2) 직후). H(A) 는 A 의 경계 상자 안쪽에만 있으므로 상자는 바뀌지 않습니다.
    order  : 돌 라벨 번호(첫 픽셀의 래스터 순서). 바깥 물체의 첫 픽셀은 안쪽 물체보다 늘 앞섭니다.
    exclude_edges : 참이면 예외(가)를 씁니다. 경계 상자가 영상 테두리에 닿은 라벨(4) 에서 빠질 물체)은 H(A) 의
             4-연결 조각 가운데 다른 라벨이 든 것을 메우지 않고 그 라벨들을 풀어 줍니다(흡수하지 않음).
             다른 라벨이 없는 조각만 채웁니다. 테두리 물체는 늘 빠지므로 남는 물체의 값은 바뀌지 않습니다.

    돌려주는 값: dict
        'filled'      : [(첫 픽셀 위치 y × 너비 + x, 그 조각 안에서 0 이었다가 A 가 된 픽셀 수, A)] 채운 H 조각마다
        'absorbed'    : bool 배열(길이 라벨 수 + 1). 흡수된 라벨
        'absorbed_px' : 흡수된 라벨의 픽셀 수 합(분리선 제외)
        'released'    : 예외(가)에서 풀어 준 라벨 수(다른 라벨이 든 조각 안의 라벨 전부. 그 가운데 뒤에 다른 풀어 준
                        물체에 흡수된 것도 셉니다)
        'released_labels' : bool 배열(길이 라벨 수 + 1). 예외(가)에서 풀어 준 라벨(2026-12-09 더함, 결정 P4-11.
                        separate_objects 가 이 가운데 마지막 번호까지 남은 수를 counts['released_kept'] 로 셉니다)
    """
    height, width = labels.shape
    absorbed = np.zeros(len(slices) + 1, dtype=bool)
    released_labels = np.zeros(len(slices) + 1, dtype=bool)
    absorbed_px = 0
    released = 0
    filled = []
    for k in order:
        k = int(k)
        if absorbed[k]:
            continue
        sy, sx = slices[k - 1]
        if sy.stop - sy.start < 3 or sx.stop - sx.start < 3:
            continue                                   # 둘러쌀 수 없는 크기: H(A) 는 늘 비어 있음
        sub = labels[sy, sx]
        n, comp, stats, is_hole = _own_holes(sub == k)
        if not is_hole.any():
            continue
        other = is_hole[comp] & (sub > 0)              # H(A) 안의 다른 라벨 픽셀
        touches = sy.start == 0 or sx.start == 0 or sy.stop == height or sx.stop == width
        if exclude_edges and touches:
            has_other = np.zeros(n, dtype=bool)
            has_other[comp[other]] = True
            put_comp = is_hole & ~has_other
            if has_other.any():
                freed = np.unique(sub[other])
                released += int(freed.size)
                released_labels[freed] = True
        else:
            put_comp = is_hole
            if other.any():
                absorbed[np.unique(sub[other])] = True
                absorbed_px += int(np.count_nonzero(other))
        if not put_comp.any():
            continue
        put = put_comp[comp]
        zero = np.bincount(comp[put & (sub == 0)], minlength=n)
        for j in np.flatnonzero(put_comp):
            t, lft = int(stats[j, cv2.CC_STAT_TOP]), int(stats[j, cv2.CC_STAT_LEFT])
            row = comp[t, lft:lft + int(stats[j, cv2.CC_STAT_WIDTH])]
            key = (sy.start + t) * width + (sx.start + lft + int(np.argmax(row == j)))
            filled.append((key, int(zero[j]), k))
        sub[put] = k
    return {"filled": sorted(filled), "absorbed": absorbed, "absorbed_px": absorbed_px, "released": released,
            "released_labels": released_labels}


# ---------------------------------------------------------------------------
# 분리 의심 표시(사용자 결정 D2)
# ---------------------------------------------------------------------------

_FOUR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def _outer_boundary_shares(labels, mask1, slices, info):
    """분리로 생긴 라벨마다 '바깥 경계 몫'을 셉니다(separate_objects 의 objects[i]['outer_boundary_share']).

    정의
        분리 직후의 라벨 영상(구멍 처리·제외·번호 바꾸기 전)에서, 그 라벨의 픽셀 p 와 4-이웃으로 맞닿은
        '그 라벨이 아닌' 픽셀 q 의 쌍을 모두 셉니다(영상 밖의 이웃도 q 로 셉니다). 그 가운데 q 가
        덩어리 바깥 배경에 있는 쌍의 비율이 바깥 경계 몫입니다.
        - 덩어리: 분리 전 마스크(잡티를 뺀 것)의 8-연결 성분 가운데 그 라벨이 나온 것.
        - 덩어리 바깥 배경: 덩어리를 구멍까지 채운 모양의 바깥(영상 밖 포함). 구멍은 덩어리가 둘러싼
          4-연결 배경 조각입니다.
        - 바깥이 아닌 것: 분리선 픽셀, 같은 덩어리의 다른 조각, 덩어리 안의 구멍.
        맞닿은 두 알은 둘레의 대부분이 바깥 배경이라 몫이 큽니다. 세 알·네 알 덩어리의 가운데에
        생기는 쐐기 조각은 둘레가 거의 모두 분리선이라 몫이 0 에 가깝습니다.

    labels : 분리 직후의 라벨 영상. V-D4-01(2026-12-08)부터 separate_objects 는 3) 구멍 처리(흡수) 전에 부릅니다.
             흡수는 다른 라벨의 픽셀(mask1 이 True 인 곳)도 바꾸므로 구멍 처리 뒤에는 분리 직후 라벨을 되살릴 수
             없습니다. np.where(mask1, labels, 0) 은 예전(구멍 처리 뒤에 부르던 때)과 같은 결과를 내도록 둔 것입니다.
    mask1  : 분리에 넣은 마스크(잡티를 뺀 것).
    slices : ndimage.find_objects(labels) (분리 직후). 덩어리의 경계 상자를 정하는 데만 씁니다.
             구멍은 덩어리 상자 안에 있고, 분리선 픽셀은 조각에서 2 픽셀 안에 있으므로 조각들의 상자를
             2 픽셀 넓히면 덩어리 전체와 그 바깥 한 줄이 들어옵니다.
    돌려주는 값: float64 배열(길이 라벨 수 + 1). 분리로 생기지 않은 라벨은 nan 입니다.
    덩어리마다 그 경계 상자 안에서만 계산합니다.
    """
    n_labels = int(info["n_labels"])
    share = np.full(n_labels + 1, np.nan, dtype=np.float64)
    split_ids = np.flatnonzero(info["is_split"][: n_labels + 1])
    if split_ids.size == 0:
        return share
    height, width = labels.shape
    parent = info["parent"]
    by_parent = {}
    for k in split_ids:
        by_parent.setdefault(int(parent[k]), []).append(int(k))
    for ids in by_parent.values():
        boxes = [slices[k - 1] for k in ids if slices[k - 1] is not None]
        if not boxes:
            continue
        y0 = max(min(b[0].start for b in boxes) - 2, 0)
        y1 = min(max(b[0].stop for b in boxes) + 2, height)
        x0 = max(min(b[1].start for b in boxes) - 2, 0)
        x1 = min(max(b[1].stop for b in boxes) + 2, width)
        m_w = np.ascontiguousarray(mask1[y0:y1, x0:x1])
        pre = np.where(m_w, labels[y0:y1, x0:x1], 0)       # 분리 직후의 라벨(채운 구멍은 0)
        ids_arr = np.asarray(sorted(ids), dtype=np.int64)
        mine = np.isin(pre, ids_arr)
        # 덩어리 = 조각을 품은 8-연결 성분(상자 안에 온전히 들어 있음)
        _, comp = cv2.connectedComponents(m_w.view(np.uint8), connectivity=8, ltype=cv2.CV_32S)
        blob = np.isin(comp, np.unique(comp[mine]))
        # 구멍 = 상자 테두리에 닿지 않은 4-연결 배경 조각. 그 밖의 배경이 '바깥'입니다.
        not_blob = np.logical_not(blob)
        _, bg = cv2.connectedComponents(not_blob.view(np.uint8), connectivity=4, ltype=cv2.CV_32S)
        rim = np.concatenate([bg[0], bg[-1], bg[:, 0], bg[:, -1]])
        rim = np.unique(rim[rim > 0])
        outer = np.isin(bg, rim) & not_blob
        # 한 줄 넓혀 영상 밖을 '바깥'으로 둡니다(상자가 영상 테두리에서 잘린 쪽).
        lab_p = np.pad(np.where(mine, pre, 0).astype(np.int64), 1, constant_values=-1)
        out_p = np.pad(outer, 1, constant_values=True)
        h, w = pre.shape
        centre = lab_p[1:h + 1, 1:w + 1]
        compact = np.searchsorted(ids_arr, centre[centre > 0])
        index = np.zeros(centre.shape, dtype=np.int64)
        index[centre > 0] = compact
        total = np.zeros(ids_arr.size, dtype=np.int64)
        outside = np.zeros(ids_arr.size, dtype=np.int64)
        for dy, dx in _FOUR_OFFSETS:
            nb_lab = lab_p[1 + dy:h + 1 + dy, 1 + dx:w + 1 + dx]
            nb_out = out_p[1 + dy:h + 1 + dy, 1 + dx:w + 1 + dx]
            sel = (centre > 0) & (nb_lab != centre)
            total += np.bincount(index[sel], minlength=ids_arr.size)
            outside += np.bincount(index[sel & nb_out], minlength=ids_arr.size)
        ok = total > 0
        share[ids_arr[ok]] = outside[ok] / total[ok]
    return share


# ---------------------------------------------------------------------------
# 경고 글(banner, message, advice)을 만드는 도움 함수
# ---------------------------------------------------------------------------

_ELLIPSIS = "\u2026"                     # '…'(cp949 로 인코딩됩니다)
_EXCLAMATIONS = ("!", "\uff01", "\u00a1")  # 느낌표('!', 전각 '！', 거꾸로 '¡')는 글에서 뺍니다
_MESSAGE_MAX_LABELS = 5                  # message 에 적는 물체 번호의 수(나머지는 '외 n개', 전체는 details)


def _display_name(name, number=None):
    """범주 이름을 경고 글에 넣을 꼴로 바꿉니다(details 에는 원래 이름을 그대로 둡니다).

    줄바꿈·제어 문자는 빈칸으로, 느낌표는 빼고, cp949 로 인코딩되지 않는 글자는 '?' 로 바꿉니다.
    QA 그림과 콘솔(cp949)에 그대로 쓸 수 있게 하려는 것입니다.
    그렇게 바꾼 글이 비거나 빈칸뿐이면(이름이 '!' 뿐이거나 빈 글 등) 따옴표 안이 비지 않도록 '범주 N' 으로 씁니다
    (독립 검증 V-11). N 은 number(범주 순서에서 1부터 센 자리. _shown_name 이 정함)이고, number 가 None 이면 '범주'.
    """
    out = []
    for ch in str(name):
        if ch in _EXCLAMATIONS:
            continue
        if ch.isspace() or not ch.isprintable():
            out.append(" ")
            continue
        try:
            ch.encode("cp949")
        except UnicodeEncodeError:
            ch = "?"
        out.append(ch)
    text = "".join(out)
    if not text.strip():
        return "범주" if number is None else "범주 %d" % (number,)
    return text


def _shown_name(name, names=None):
    """경고 글에 적을 범주 이름(_display_name). 이름이 비게 되면 '범주 N' 으로 적습니다.

    N = names(classify_by_samples 가 돌려준 범주 이름 목록 = samples 에 넣은 순서, 배경 범주 포함) 안의 자리 + 1
      = details['category_index'] + 1.
    근거: 범주 번호는 category_labels 의 값과 details['category_index'] 가 쓰는 names 순서(0 부터) 하나뿐이고,
    결과표(plantimg.ratio.category_ratios 의 counts·ratios_pct)도 범주를 이 순서로 적습니다(열 이름은 범주 이름).
    사람에게 보이는 번호는 물체 번호처럼 1 부터 셉니다. 그래서 표본 목록(레시피)의 위에서부터 센 자리와 같습니다.
    names 가 없거나 이름이 names 에 없으면 번호 없이 '범주' 로 적습니다.
    """
    number = None
    if names is not None:
        names = list(names)
        if name in names:
            number = names.index(name) + 1
    return _display_name(name, number=number)


def _shorten(text, limit):
    """글이 limit 자보다 길면 앞부분 + '…' 로 줄여 limit 자에 맞춥니다."""
    if len(text) <= limit:
        return text
    return text[: max(limit - 1, 0)] + _ELLIPSIS


def _number_list(labels):
    """물체 번호 목록을 message 용 글로 만듭니다. 앞의 _MESSAGE_MAX_LABELS 개만 적고 나머지는 '외 n개'."""
    shown = ", ".join(str(k) for k in labels[:_MESSAGE_MAX_LABELS])
    rest = len(labels) - _MESSAGE_MAX_LABELS
    return shown + (" 외 %d개" % rest if rest > 0 else "")


def _split_suspect_warning(suspects):
    """분리 의심 물체 목록 [(번호, 바깥 경계 몫)] 로 경고 dict 하나를 만듭니다.

    바깥 경계 몫이 0 에 가까운 조각은 세 알·네 알 덩어리의 가운데 쐐기일 수도 있고, 빽빽한 더미에서
    사방이 다른 낟알에 둘러싸인 진짜 낟알일 수도 있습니다(독립 검증 V-D2-01). message 는 둘 다 적습니다.
    한 문장에 한 뜻(DESIGN 7장): message 는 (1) 무엇이 그런지 (2) 무엇일 수 있는지 두 문장, advice 는
    (1) 확인할 곳 (2) 할 일 (3) 값을 어떻게 두었는지 세 문장입니다.
    """
    labels = [int(k) for k, _ in suspects]
    return {
        "code": "split_suspect",
        "level": "warning",
        "message": ("번호 옆 '?' 물체 %d개(번호 %s)는 둘레의 대부분이 분리선이나 다른 조각과 맞닿아 있습니다. "
                    "덩어리 가운데에 생긴 낟알 아닌 조각이거나 사방이 다른 낟알에 둘러싸인 낟알일 수 있습니다."
                    % (len(labels), _number_list(labels))),
        "advice": ("QA 그림에서 확인해 주십시오. 낟알이 아니면 화면에서 빼 주십시오. "
                   "값은 보정하지 않고 ImageJ와 같이 한 물체로 두었습니다."),
        "banner": _shorten("분리 조각 %d개는 낟알이 아닐 수 있습니다(번호 옆 ?)" % len(labels), BANNER_MAX_CHARS),
        "details": {
            "labels": labels,
            "outer_boundary_share": [float(s) for _, s in suspects],
            "threshold": SPLIT_SUSPECT_SHARE,
            "definition": "분리 직후 라벨의 4-이웃 경계 쌍 가운데 덩어리 바깥 배경(구멍까지 채운 모양의 바깥)과 맞닿은 쌍의 비율",
        },
    }


def _num(value, digits=4):
    """경고 글에 적는 수. 정수이면 정수로, 아니면 유효숫자 digits 자리로 적습니다(예: 4, 12.5, 0.08961)."""
    value = float(value)
    if value.is_integer():
        return "%d" % int(value)
    return "%.*g" % (digits, value)


def _thin_lost_count(cc, stats, ids, cfg, scale):
    """까락·지경 제거로 사라진 조각(ids: 통째로 사라진 것, 또는 남은 부분이 모두 최소 면적에 걸린 것) 가운데 제거 전에
    최소 면적 이상이던 것의 수(Phase 9 (5), 재수정 V2-01).

    판정은 1) 잡티 제거와 같습니다: 픽셀 수가 문턱 이상이면 최소 면적 이상이고, 구멍 메우기를 켰으면 픽셀 수가
    문턱 미만인 조각만 |F(c)|(자기 구멍까지 친 넓이)로 다시 봅니다(_keep_by_outline). 최소 면적을 쓰지 않으면
    사라진 조각을 모두 셉니다(모든 조각이 물체가 될 수 있었으므로).
    """
    if ids.size == 0:
        return 0
    if not _min_area_on(cfg):
        return int(ids.size)
    keep = np.ones(stats.shape[0], dtype=bool)          # 사라진 조각만 다시 판정하도록 나머지는 True 로 둡니다
    keep[ids] = _area_ok(stats[ids, cv2.CC_STAT_AREA], cfg, scale)
    if cfg["fill"]:
        _keep_by_outline(keep, cc, stats, cfg, scale)
    return int(np.count_nonzero(keep[ids]))


def _thin_remnant_fades(rem, cfg, scale):
    """까락·지경 제거 뒤 한 조각에 남은 픽셀(rem: 그 조각의 경계 상자 크기 bool 영상, 남은 픽셀이 하나 이상)의 8-연결
    조각이 모두 1) 잡티 제거에서 빠지면 True(재수정 V2-01). 판정은 1) 과 같습니다: 픽셀 수가 문턱 이상이면 남고, 구멍
    메우기를 켰으면 문턱 미만인 조각만 자기 구멍까지 친 넓이로 다시 봅니다. 최소 면적을 쓰지 않으면 늘 False 입니다."""
    if not _min_area_on(cfg):
        return False
    thr = _px_threshold(cfg, scale)
    if not cfg["fill"] and int(np.count_nonzero(rem)) < thr:
        return True                                         # 남은 픽셀을 다 합쳐도 문턱 미만(구멍 판정 없음)
    rem = np.ascontiguousarray(rem)
    n, sub, st, _ = cv2.connectedComponentsWithStats(rem.view(np.uint8), connectivity=8, ltype=cv2.CV_32S)
    keep = _area_ok(st[:, cv2.CC_STAT_AREA], cfg, scale)
    keep[0] = False
    if cfg["fill"]:
        _keep_by_outline(keep, sub, st, cfg, scale)
    return not bool(keep[1:].any())


def _piece_touches(stats, ids, height, width):
    """조각(ids)의 경계 상자가 영상 테두리에 닿는지(bool 배열). 4) 가장자리 제외와 같은 기준입니다."""
    x = stats[ids, cv2.CC_STAT_LEFT].astype(np.int64)
    y = stats[ids, cv2.CC_STAT_TOP].astype(np.int64)
    return (x == 0) | (y == 0) | (x + stats[ids, cv2.CC_STAT_WIDTH] == width) | (y + stats[ids, cv2.CC_STAT_HEIGHT] == height)


def _piece_first_pixels(cc, stats, ids):
    """조각마다 래스터 순서로 처음 만나는 픽셀 (x 배열, y 배열). 맨 윗줄에서 가장 왼쪽 픽셀입니다."""
    fx = np.zeros(len(ids), dtype=np.int64)
    fy = np.zeros(len(ids), dtype=np.int64)
    for i, k in enumerate(ids):
        x, y, w = int(stats[k, cv2.CC_STAT_LEFT]), int(stats[k, cv2.CC_STAT_TOP]), int(stats[k, cv2.CC_STAT_WIDTH])
        fx[i] = x + int(np.argmax(cc[y, x:x + w] == k))
        fy[i] = y
    return fx, fy


def _pieces_in_own_hole(cc, stats, ids, allowed, cache):
    """조각(ids)마다 다른 조각 A(allowed[A] 가 참)의 자기 구멍 H(A) 안에 드는지(bool 배열). 3) 구멍 처리에서 A 에
    흡수될 조각입니다(재확인 R-01).

    H(A) 는 A 의 경계 상자 안쪽에만 있으므로 상자가 그 조각의 상자를 네 쪽 모두 넘어서는 A 만 봅니다. 서로 다른 조각은
    8-이웃으로 맞닿지 않으므로 조각의 픽셀 하나(첫 픽셀)가 H(A) 에 있으면 조각 전체가 H(A) 에 있습니다. cache 는 A 마다
    H(A) 의 bool 영상(A 의 상자 크기)을 한 번만 셉니다(같은 호출 묶음 안에서 씁니다).
    """
    out = np.zeros(len(ids), dtype=bool)
    if len(ids) == 0:
        return out
    left = stats[:, cv2.CC_STAT_LEFT].astype(np.int64)
    top = stats[:, cv2.CC_STAT_TOP].astype(np.int64)
    right = left + stats[:, cv2.CC_STAT_WIDTH]
    bottom = top + stats[:, cv2.CC_STAT_HEIGHT]
    walls = np.flatnonzero(allowed & (stats[:, cv2.CC_STAT_WIDTH] >= 3) & (stats[:, cv2.CC_STAT_HEIGHT] >= 3))
    walls = walls[walls > 0]
    if walls.size == 0:
        return out
    fx, fy = _piece_first_pixels(cc, stats, ids)
    by_wall = {}
    for i, k in enumerate(ids):
        k = int(k)
        around = walls[(left[walls] < left[k]) & (top[walls] < top[k]) & (right[walls] > right[k])
                       & (bottom[walls] > bottom[k])]
        for a in around:
            by_wall.setdefault(int(a), []).append(i)
    for a in sorted(by_wall):
        ax, ay, aw, ah = (int(v) for v in stats[a, :4])
        hole = cache.get(a)
        if hole is None:
            _, comp, _, is_hole = _own_holes(cc[ay:ay + ah, ax:ax + aw] == a)
            hole = is_hole[comp]
            cache[a] = hole
        for i in by_wall[a]:
            if not out[i] and hole[fy[i] - ay, fx[i] - ax]:
                out[i] = True
    return out


def _piece_areas(cc, stats, ids, fill):
    """조각마다 제거하지 않은 분석에서의 넓이: 구멍 메우기를 켰으면 자기 구멍까지 친 넓이 |F(c)|, 끄면 픽셀 수 |c|."""
    area = stats[ids, cv2.CC_STAT_AREA].astype(np.int64)
    if not fill:
        return area
    for i, k in enumerate(ids):
        x, y, w, h = (int(v) for v in stats[k, :4])
        if w < 3 or h < 3:
            continue
        _, _, st, is_hole = _own_holes(cc[y:y + h, x:x + w] == k)
        if is_hole.any():
            area[i] += int(st[is_hole, cv2.CC_STAT_AREA].sum())
    return area


def _thin_reference_area(cc, stats, cfg, scale, allowed, cache):
    """W(5) 의 기준 넓이: 제거하지 않았으면 결과 물체였을 조각(가장자리 제외·구멍 흡수·최소 면적을 거친 조각)의 넓이
    (_piece_areas) 가운데 THIN_LOST_REF_RANK 번째로 큰 값. 그런 조각이 그보다 적으면 None.

    구멍 메우기를 켰을 때는 넓이의 위 한계(경계 상자 넓이)가 큰 조각부터 묶음으로 정확한 넓이를 세고, 다음 조각의 위
    한계가 지금까지의 THIN_LOST_REF_RANK 번째 값 이하가 되면 멈춥니다(남은 조각은 그 값을 바꿀 수 없음).
    """
    height, width = cc.shape
    rank = THIN_LOST_REF_RANK
    ids = np.arange(1, stats.shape[0], dtype=np.int64)
    if cfg["exclude_edges"]:
        ids = ids[~_piece_touches(stats, ids, height, width)]
    if cfg["fill"]:
        upper = stats[ids, cv2.CC_STAT_WIDTH].astype(np.int64) * stats[ids, cv2.CC_STAT_HEIGHT]
    else:
        upper = stats[ids, cv2.CC_STAT_AREA].astype(np.int64)
    if _min_area_on(cfg):
        ok = _area_ok(upper, cfg, scale)
        ids, upper = ids[ok], upper[ok]
    if ids.size < rank:
        return None
    if not cfg["fill"]:
        return float(np.sort(upper)[::-1][rank - 1])       # 구멍 메우기를 끄면 흡수가 없고 넓이 = 픽셀 수
    order = np.argsort(-upper, kind="stable")
    ids, upper = ids[order], upper[order]
    found = []
    pos = 0
    step = rank
    while pos < ids.size:
        if len(found) >= rank and upper[pos] <= sorted(found, reverse=True)[rank - 1]:
            break
        part = ids[pos:pos + step]
        pos += step
        step = min(step * 2, 1024)
        area = _piece_areas(cc, stats, part, True)
        if _min_area_on(cfg):
            ok = _area_ok(area, cfg, scale)
            part, area = part[ok], area[ok]
        if part.size:
            inside = _pieces_in_own_hole(cc, stats, part, allowed, cache)
            found.extend(int(a) for a in area[~inside])
    if len(found) < rank:
        return None
    return float(sorted(found, reverse=True)[rank - 1])


def _thin_lost_info(cc, stats, gone, faded, cfg, scale):
    """까락·지경 제거로 결과에서 사라진 물체 수(thin_removed_objects. Phase 9 (5), 재수정 V2-01, Phase 9b R-01·W(5)).

    gone 은 제거 뒤 픽셀이 하나도 남지 않은 조각 번호, faded 는 남은 부분이 모두 1) 잡티 제거에서 빠진 조각 번호입니다.
    차례대로 거릅니다.
    1) 1) 잡티 제거와 같은 판정으로 최소 면적 이상이던 것만(예전 _thin_lost_count).
    2) R-01: 가장자리 제외를 켰으면 경계 상자가 영상 테두리에 닿은 조각을 뺍니다('not_result_edge').
    3) R-01: 구멍 메우기를 켰으면 다른 조각의 자기 구멍 안에 든 조각을 뺍니다('not_result_in_hole'). 가장자리 제외를
       켰을 때 테두리에 닿은 조각은 안쪽을 풀어 주므로(3) 의 예외) 벽으로 보지 않습니다.
    4) W(5) 먼지는 _thin_lost_finish 가 뺍니다. 여기서는 남은 후보의 넓이(_piece_areas)와 '통째로'인지, 기준 넓이
       (_thin_reference_area, 제거 전 조각으로 정확히 셈)를 넘깁니다.
    분리를 끈 경우에만 씁니다. 분리를 켜면 separate_objects 가 _thin_lost_split_prepare·_thin_lost_split_list 로 셉니다
    (2026-12-21 재수정, 독립 검증 V2-9b-01. 첫머리 주석 (5)).
    돌려주는 값: dict('not_result_edge', 'not_result_in_hole', 'reference_area_px'(기준이 없으면 None),
        'candidate_area'(int 배열), 'candidate_whole'(bool 배열))
    """
    height, width = cc.shape
    info = {"not_result_edge": 0, "not_result_in_hole": 0, "reference_area_px": None,
            "candidate_area": np.zeros(0, dtype=np.int64), "candidate_whole": np.zeros(0, dtype=bool)}
    ids = np.concatenate([np.asarray(gone, dtype=np.int64), np.asarray(faded, dtype=np.int64)])
    whole = np.concatenate([np.ones(len(gone), dtype=bool), np.zeros(len(faded), dtype=bool)])
    if ids.size == 0:
        return info
    if _min_area_on(cfg):
        keep = np.ones(stats.shape[0], dtype=bool)          # 사라진 조각만 다시 판정하도록 나머지는 True 로 둡니다
        keep[ids] = _area_ok(stats[ids, cv2.CC_STAT_AREA], cfg, scale)
        if cfg["fill"]:
            _keep_by_outline(keep, cc, stats, cfg, scale)
        ok = keep[ids]
        ids, whole = ids[ok], whole[ok]
    if cfg["exclude_edges"] and ids.size:
        edge = _piece_touches(stats, ids, height, width)
        info["not_result_edge"] = int(np.count_nonzero(edge))
        ids, whole = ids[~edge], whole[~edge]
    allowed = None
    cache = {}
    if cfg["fill"]:
        allowed = np.ones(stats.shape[0], dtype=bool)
        allowed[0] = False
        if cfg["exclude_edges"]:
            allowed &= ~_piece_touches(stats, np.arange(stats.shape[0]), height, width)
        if ids.size:
            inside = _pieces_in_own_hole(cc, stats, ids, allowed, cache)
            info["not_result_in_hole"] = int(np.count_nonzero(inside))
            ids, whole = ids[~inside], whole[~inside]
    if ids.size:
        info["candidate_area"] = _piece_areas(cc, stats, ids, cfg["fill"])
        info["candidate_whole"] = whole
        info["reference_area_px"] = _thin_reference_area(cc, stats, cfg, scale, allowed, cache)
    return info


def _thin_lost_finish(info):
    """_thin_lost_info 의 후보에서 W(5) 먼지를 빼고 thin_removed_objects 의 수를 정합니다(분리를 끈 경우).

    기준 넓이는 _thin_lost_info 가 제거 전 조각으로 정확히 센 값입니다. 예전(처음 9b 판)에는 분리를 켜면 '이 결과의 물체
    넓이 + 사라진 후보의 넓이' 목록으로 근사했는데, 분리를 켠 경우는 이제 _thin_lost_split_list 가 셉니다(V2-9b-01).
    돌려주는 값: dict('lost_whole', 'lost_faded', 'lost_small_excluded', 'reference_area_px', 'small_limit_px')
    """
    area = info["candidate_area"]
    whole = info["candidate_whole"]
    ref = info["reference_area_px"]
    out = {"lost_small_excluded": 0, "reference_area_px": None, "small_limit_px": None}
    if ref is not None and area.size:
        limit = float(ref) * THIN_LOST_SMALL_RATIO
        out["reference_area_px"] = float(ref)
        out["small_limit_px"] = float(limit)
        dust = area < limit
        out["lost_small_excluded"] = int(np.count_nonzero(dust))
        whole = whole[~dust]
    out["lost_whole"] = int(np.count_nonzero(whole))
    out["lost_faded"] = int(np.count_nonzero(~whole))
    return out


def _thin_remnant_parts(rem, cfg, scale):
    """까락·지경 제거 뒤 한 조각에 남은 픽셀(rem: 그 조각의 경계 상자 크기 bool 영상)의 8-연결 부분과, 부분마다 1) 잡티
    제거에서 남는지(_thin_remnant_fades 와 같은 판정. 최소 면적을 쓰지 않으면 모두 남음).
    돌려주는 값: (부분 번호 영상, 부분마다 픽셀 수(0 번 = 배경), 부분마다 남는지 bool(0 번 = False))"""
    rem = np.ascontiguousarray(rem)
    n, sub, st, _ = cv2.connectedComponentsWithStats(rem.view(np.uint8), connectivity=8, ltype=cv2.CV_32S)
    if _min_area_on(cfg):
        keep = _area_ok(st[:, cv2.CC_STAT_AREA], cfg, scale)
        keep[0] = False
        if cfg["fill"]:
            _keep_by_outline(keep, sub, st, cfg, scale)
    else:
        keep = np.ones(n, dtype=bool)
    keep[0] = False
    return sub, st[:, cv2.CC_STAT_AREA].astype(np.int64), keep


def _thin_cut_piece(rem, cfg, scale):
    """remnant 콜백의 몸체: (사라졌는지, 잘린 조각 기록 또는 None).

    사라짐 = 남은 부분이 모두 1) 에서 빠짐(V2-01). 잘린 조각 기록 = 남는 부분이 둘 이상이고, 가장 큰 남는 부분(몸통)의
    THIN_FRAGMENT_RATIO 배보다 작은 남는 부분이 있을 때 (부분 번호 영상, 부분마다 잘려 나온 조각인지 bool, 몸통 픽셀 수).
    """
    if _min_area_on(cfg) and not cfg["fill"] and int(np.count_nonzero(rem)) < _px_threshold(cfg, scale):
        return True, None                                   # 남은 픽셀을 다 합쳐도 문턱 미만(구멍 판정 없음)
    sub, part_area, keep = _thin_remnant_parts(rem, cfg, scale)
    kept = np.flatnonzero(keep)
    if kept.size == 0:
        return True, None
    if kept.size < 2:
        return False, None
    body = int(kept[np.argmax(part_area[kept])])
    frag = keep & (part_area < THIN_FRAGMENT_RATIO * part_area[body])
    frag[body] = False
    if not frag.any():
        return False, None
    return False, (sub, frag, int(part_area[body]))


def _thin_fragment_objects(cuts, final, top, first_x):
    """잘려 나온 조각에서 나온 결과 물체(thin_fragments, Phase 9b F5).

    cuts : [(상자 x, 상자 y, 부분 번호 영상, 부분마다 잘려 나온 조각인지, 몸통 픽셀 수)] (_thin_cut_piece 의 기록)
    final, top, first_x : separate_objects 의 2) 직후 라벨 번호로 센 '결과 물체인지'와 첫 픽셀.
    결과 물체의 첫 픽셀은 2) 직후 그 라벨의 픽셀이고, 2) 직후 라벨은 제거 뒤 한 부분 안에 있으므로 첫 픽셀이 든 부분이
    그 물체가 나온 부분입니다(3) 의 흡수는 첫 픽셀을 바꾸지 않음).
    돌려주는 값: [(2) 직후 라벨 번호, 몸통 픽셀 수, 잘린 조각의 순번)]
    """
    ids = np.flatnonzero(final)
    out = []
    if not cuts or ids.size == 0:
        return out
    fx, fy = first_x[ids], top[ids]
    for j, (x, y, sub, frag, body_area) in enumerate(cuts):
        h, w = sub.shape
        sel = (fx >= x) & (fx < x + w) & (fy >= y) & (fy < y + h)
        if not sel.any():
            continue
        hit = frag[sub[fy[sel] - y, fx[sel] - x]]
        for old in ids[sel][hit]:
            out.append((int(old), int(body_area), j))
    return out


def _edge_encloses_result(labels, slices, k, final, top, first_x):
    """라벨 k 의 자기 구멍 H(k) 안에 결과 물체(final)의 첫 픽셀이 있는지(edge_removed_largest 의 '틀 모양' 가).

    스캐너 여백·종이 둘레처럼 사진을 두른 틀은 안쪽의 낟알을 둘러쌉니다. 까락·지경 제거로 틀이 테두리에 닿은 부분이
    깎이면 테두리 위 픽셀이 줄어 띠 모양 판정(EDGE_REMOVED_CONTACT_RATIO)만으로는 가를 수 없습니다. 낟알은 다른 결과
    물체를 둘러싸지 않습니다. 3) 에서 가장자리 제외로 빠질 테두리 물체는 다른 물체가 든 구멍을 메우지 않으므로(예외 가)
    그 구멍은 그대로 남아 있습니다. labels 는 4) 의 라벨 영상(6) 의 번호 붙이기 전)입니다.
    """
    sy, sx = slices[k - 1]
    ids = np.flatnonzero(final)
    fx, fy = first_x[ids], top[ids]
    inside = (fx > sx.start) & (fx < sx.stop - 1) & (fy > sy.start) & (fy < sy.stop - 1)
    if not inside.any():
        return False
    _, comp, _, is_hole = _own_holes(labels[sy, sx] == k)
    return bool(is_hole[comp[fy[inside] - sy.start, fx[inside] - sx.start]].any())


def _edge_spans_image(bbox_slices, height, width):
    """경계 상자가 영상의 너비와 높이를 함께 EDGE_REMOVED_SPAN_RATIO 이상 덮는지(edge_removed_largest 의 '틀 모양' 나).

    스캐너 여백이 사진의 두 변 이상을 두른 ㄱ·ㄷ 자 틀은 닫혀 있지 않아 자기 구멍이 없지만, 경계 상자가 사진 거의
    전체입니다. 결과 물체가 있을 때만 이 판정을 씁니다(틀이 남은 물체를 둘러쌈).
    """
    sy, sx = bbox_slices
    return (sy.stop - sy.start) >= EDGE_REMOVED_SPAN_RATIO * height and \
        (sx.stop - sx.start) >= EDGE_REMOVED_SPAN_RATIO * width


def _border_contact(labels, n_labels):
    """라벨마다 영상 테두리(맨 윗줄·맨 아랫줄·맨 왼쪽 열·맨 오른쪽 열) 위에 놓인 픽셀 수(길이 n_labels + 1)."""
    h, w = labels.shape
    parts = [labels[0, :]]
    if h > 1:
        parts.append(labels[h - 1, :])
    if h > 2:
        parts.append(labels[1:h - 1, 0])
        if w > 1:
            parts.append(labels[1:h - 1, w - 1])
    return np.bincount(np.concatenate(parts).ravel(), minlength=n_labels + 1)[:n_labels + 1]


def _thin_width_text(cfg, scale):
    width_px = 2 * cfg["thin_iterations"] + 1
    if scale is None:
        return "%d px" % width_px
    return "%d px(%.2f mm)" % (width_px, width_px * scale)


# Phase 9b(R-01·W(5))에서 뒤 두 문장을 더했습니다. 앞 문장은 예전 글 그대로입니다.
THIN_LOST_DEFINITION = (
    "까락·지경 제거 전의 8-연결 조각 가운데 최소 면적 이상이던 것(잡티 제거와 같은 판정. 구멍 메우기를 켰으면 "
    "자기 구멍까지 친 넓이)이 제거 뒤 픽셀이 하나도 남지 않았거나(lost_whole), 남은 픽셀의 8-연결 조각이 모두 "
    "잡티 제거(최소 면적)에서 빠진(lost_below_min_area) 수. lost_objects 는 둘의 합. "
    "제거하지 않았어도 결과 물체가 아니었을 조각은 세지 않음: 가장자리 제외를 켰으면 경계 상자가 영상 테두리에 닿은 "
    "조각(not_result_edge), 구멍 메우기를 켰으면 다른 조각(가장자리 제외로 안쪽을 풀어 주는 테두리 조각은 뺌)의 자기 "
    "구멍 안에 든 조각(not_result_in_hole). "
    "먼지도 세지 않음: 제거하지 않았으면 결과 물체였을 조각이 %d개 이상이면 그 넓이 가운데 %d번째 값(reference_area_px)의 "
    "%s배(small_limit_px)보다 넓이가 작은 조각(lost_small_excluded)"
    % (THIN_LOST_REF_RANK, THIN_LOST_REF_RANK, THIN_LOST_SMALL_RATIO))


# 분리를 켰을 때의 정의(2026-12-21 재수정, 독립 검증 V2-9b-01). 첫머리 주석 (5) 의 마지막 항목과 같은 뜻입니다.
THIN_LOST_DEFINITION_SPLIT = (
    "붙은 물체 분리를 켰을 때: 같은 마스크를 같은 설정에서 까락·지경 제거만 끄고(세기 0) 분석한 결과 물체(plain_objects 개) "
    "가운데, 제 픽셀(그 물체의 첫 픽셀이 든 제거 전 8-연결 조각에 든 픽셀. 구멍 메우기로 들어간 다른 조각과 메운 구멍은 "
    "뺌) 가운데 제거 뒤에 남은 픽셀이 제거한 결과의 물체에 하나도 들지 않은 수. 제거 뒤 제 픽셀이 하나도 남지 않은 것이 "
    "lost_whole, 남았지만 결과 물체에 들지 못한 것이 lost_below_min_area 이고 lost_objects 는 둘의 합. "
    "먼지는 세지 않음: 그 결과 물체가 %d개 이상이면 넓이(구멍 메우기를 켰으면 구멍까지 친 넓이) 가운데 %d번째 값"
    "(reference_area_px)의 %s배(small_limit_px)보다 넓이가 작은 물체(lost_small_excluded). "
    "not_result_edge·not_result_in_hole 은 분리를 끈 경우에만 셈(여기서는 null)"
    % (THIN_LOST_REF_RANK, THIN_LOST_REF_RANK, THIN_LOST_SMALL_RATIO))


def _thin_removed_warning(n_whole, n_faded, cfg, scale, extra=None, split=False):
    """까락·지경 제거로 최소 면적 이상이던 조각이 결과에서 사라졌을 때의 경고(Phase 9 (5), 재수정 V2-01). 값은 바꾸지
    않습니다. n_whole 은 제거 뒤 픽셀이 하나도 남지 않은 수, n_faded 는 남은 부분이 모두 최소 면적에 걸려 빠진 수입니다.

    message 는 (1) 사라진 수(n_faded 가 있으면 괄호 안에 그 수) (2) 지우는 폭 두 문장입니다. analyze_image 가 계측 뒤
    (3) 남은 물체 폭(MinFeret)의 중앙값 문장을 더합니다(_thin_add_widths). advice 는 (1) 볼 곳 (2) 할 일 (3) 값을 어떻게
    두었는지 세 문장입니다.
    extra(Phase 9b): _thin_lost_info 가 센 R-01·W(5) 의 수. 주면 details 의 맨 뒤에 그대로 더합니다(앞 키는 그대로).
    split(2026-12-21 재수정, V2-9b-01): 분리를 켜고 센 수이면 True. 세는 단위가 결과 물체이므로 첫 문장의 '조각'을
        '물체'로, 괄호 안을 '남은 부분이 결과 물체에 들지 못한'으로 쓰고 정의 글을 THIN_LOST_DEFINITION_SPLIT 으로 둡니다.
        banner·advice 와 details 의 키 차례는 같습니다.
    """
    width_px = 2 * cfg["thin_iterations"] + 1
    n_lost = int(n_whole) + int(n_faded)
    if split:
        unit = "물체"
        faded_words = "(남은 부분이 결과 물체에 들지 못한 %d개 포함)" % n_faded if n_faded else ""
    else:
        unit = "조각"
        faded_words = "(남은 부분이 최소 면적보다 작아 빠진 %d개 포함)" % n_faded if n_faded else ""
    return {
        "code": "thin_removed_objects",
        "level": "warning",
        "message": ("까락·지경 제거로 최소 면적 이상이던 %s %d개가 결과에서 사라졌습니다%s. "
                    "이 세기는 폭이 %s보다 좁은 부분을 지웁니다."
                    % (unit, n_lost, faded_words, _thin_width_text(cfg, scale))),
        "advice": ("QA 그림에서 윤곽선 없이 남은 물체를 확인해 주십시오. "
                   "재야 할 물체가 사라졌으면 까락·지경 제거 세기를 낮춰 주십시오. "
                   "값은 보정하지 않았습니다."),
        "banner": _shorten("까락·지경 제거로 물체 %d개가 결과에서 사라졌습니다" % n_lost, BANNER_MAX_CHARS),
        "details": {
            "lost_objects": int(n_lost),
            "lost_whole": int(n_whole),
            "lost_below_min_area": int(n_faded),
            "thin_iterations": int(cfg["thin_iterations"]),
            "thin_kernel": cfg["thin_kernel"],
            "removed_width_px": int(width_px),
            "removed_width_mm": float(width_px * scale) if scale is not None else None,
            "remaining_minferet_median": None,
            "remaining_minferet_unit": None,
            "remaining_objects": None,
            "definition": THIN_LOST_DEFINITION_SPLIT if split else THIN_LOST_DEFINITION,
            **(extra or {}),
        },
    }


def _thin_add_widths(warning, rows, scale):
    """thin_removed_objects 경고에 남은 물체 폭(MinFeret, 결과표와 같은 정의·단위)의 중앙값 문장을 더합니다.

    결과 값은 바꾸지 않습니다. 남은 물체가 없으면 그렇다고 적습니다. 새 dict 를 돌려줍니다.
    """
    out = dict(warning)
    details = dict(warning["details"])
    widths = np.array([float(r["MinFeret"]) for r in rows if np.isfinite(float(r["MinFeret"]))], dtype=np.float64)
    details["remaining_objects"] = int(len(rows))
    if widths.size:
        med = float(np.median(widths))
        unit = "mm" if scale is not None else "px"
        details["remaining_minferet_median"] = med
        details["remaining_minferet_unit"] = unit
        if scale is not None:
            text = "%.2f mm(%.1f px)" % (med, med / scale)
        else:
            text = "%.1f px" % med
        out["message"] = warning["message"] + " 남은 물체 폭(MinFeret)의 중앙값은 %s입니다." % text
    else:
        out["message"] = warning["message"] + " 남은 물체가 없습니다."
    out["details"] = details
    return out


def _thin_removed_list(thin, cfg, scale):
    """thin_removed_objects 경고(있으면 하나)를 담은 목록(분리를 끈 경우). thin 은 _remove_thin_by_piece 가 돌려준
    dict(_thin_lost_info 를 더한 것)입니다. 분리를 켠 경우는 _thin_lost_split_list 입니다."""
    if thin is None or "candidate_area" not in thin:
        return []
    done = _thin_lost_finish(thin)
    if not (done["lost_whole"] or done["lost_faded"]):
        return []
    extra = {
        "not_result_edge": int(thin["not_result_edge"]),
        "not_result_in_hole": int(thin["not_result_in_hole"]),
        "lost_small_excluded": done["lost_small_excluded"],
        "reference_area_px": done["reference_area_px"],
        "small_limit_px": done["small_limit_px"],
        "reference_rank": THIN_LOST_REF_RANK,
        "small_ratio": THIN_LOST_SMALL_RATIO,
    }
    return [_thin_removed_warning(done["lost_whole"], done["lost_faded"], cfg, scale, extra)]


def _thin_lost_split_prepare(mask0, thinned, n_pieces, recipe, settings, mm_per_px):
    """분리를 켰을 때 thin_removed_objects 를 셀 준비(2026-12-21 재수정, 독립 검증 V2-9b-01. 첫머리 주석 (5)).

    mask0 은 까락·지경 제거 전 마스크, thinned 는 제거 뒤 마스크, n_pieces 는 mask0 의 8-연결 조각 수입니다. 같은 마스크를
    같은 레시피·설정에서 세기만 0 으로 분석해(separate_objects) '제거하지 않은 분석의 결과 물체'를 얻고, 물체마다 제 픽셀(그 물체의 첫 픽셀(래스터 순서)이 든
    mask0 의 8-연결 조각에 든 픽셀. 구멍 메우기로 들어간 다른 조각과 메운 구멍은 뺌) 가운데 제거 뒤(thinned)에 남은 것만
    남긴 번호 영상을 만듭니다. 제거로 지워진 픽셀은 제거한 결과에서 다른 물체의 메운 구멍에 들어가도 그 물체의 픽셀이
    아니므로 처음부터 뺍니다(독립 검증 V2 의 무작위 장면 대조에서 이 차이로 14 장면이 덜 세었음).
    제거한 결과의 라벨이 나오기 전에 부르므로, 두 분석의 라벨 영상을 함께 들고 있지 않습니다. 메모리를 줄이려고 제 픽셀
    영상은 세기 0 결과의 라벨 영상을 그 자리에서 고쳐 만들고, 물체가 65535개 이하이면 uint16 으로 바꿉니다. 조각 번호
    영상도 조각이 65535개 이하이면 uint16 입니다(값은 같음).
    돌려주는 값: dict('core'(제거 뒤 남은 제 픽셀의 번호 영상), 'n'(물체 수), 'area'(물체 넓이 px, 0 번 칸 포함 int64),
        'left'(물체마다 제 픽셀이 제거 뒤 하나라도 남았는지 bool))
    """
    settings0 = dict(settings or {})
    settings0["thin_iterations"] = 0
    plain = separate_objects(mask0, recipe, settings0, mm_per_px)
    lab0 = plain["labels"]
    n0 = int(plain["n_objects"])
    area0 = np.zeros(n0 + 1, dtype=np.int64)
    if n0:
        area0[1:] = [int(o["area_px"]) for o in plain["objects"]]
    del plain
    height, width = lab0.shape
    left = np.zeros(n0 + 1, dtype=bool)
    if n0 == 0:
        return {"core": None, "n": 0, "area": area0, "left": left}
    if n0:
        first_y = np.zeros(n0 + 1, dtype=np.int64)
        first_x = np.zeros(n0 + 1, dtype=np.int64)
        for k, sl in enumerate(ndimage.find_objects(lab0, max_label=n0), start=1):
            sy, sx = sl
            first_y[k] = sy.start
            first_x[k] = sx.start + int(np.argmax(lab0[sy.start, sx.start:sx.stop] == k))
        small_ids = n_pieces <= np.iinfo(np.uint16).max
        _, cc0 = cv2.connectedComponents(mask0.view(np.uint8), connectivity=8,
                                         ltype=cv2.CV_16U if small_ids else cv2.CV_32S)
        piece_of = np.zeros(n0 + 1, dtype=np.int64)
        piece_of[1:] = cc0[first_y[1:], first_x[1:]]
        step = _rows_per_chunk(width)
        for a in range(0, height, step):
            l0 = lab0[a:a + step]
            own = (l0 > 0) & (cc0[a:a + step] == piece_of[l0]) & thinned[a:a + step]
            left[l0[own]] = True
            l0[~own] = 0                                   # 제거 뒤 남은 제 픽셀만 둡니다(세기 0 결과의 라벨은 여기서만 씀)
        del cc0
    core = lab0.astype(np.uint16) if n0 <= np.iinfo(np.uint16).max else lab0
    del lab0
    return {"core": core, "n": n0, "area": area0, "left": left}


def _thin_lost_split_list(prep, final_labels, cfg, scale):
    """thin_removed_objects 경고(있으면 하나)를 담은 목록(분리를 켠 경우. _thin_lost_split_prepare 의 준비 prep 과
    제거한 결과의 최종 라벨 final_labels(결과 물체가 없으면 None)). 사라짐 = 제거 뒤 남은 제 픽셀이 결과 물체에 하나도
    들지 않음.
    W(5) 먼지 기준은 '제거하지 않은 분석의 결과 물체' 넓이의 THIN_LOST_REF_RANK 번째입니다."""
    if prep is None or prep["n"] == 0:
        return []
    n0 = prep["n"]
    core = prep["core"]
    hit = np.zeros(n0 + 1, dtype=bool)
    if final_labels is not None:
        step = _rows_per_chunk(core.shape[1])
        for a in range(0, core.shape[0], step):
            c = core[a:a + step]
            hit[c[(c > 0) & (final_labels[a:a + step] > 0)]] = True
    lost = ~hit
    lost[0] = False
    area = prep["area"]
    ref = None
    dust = np.zeros(n0 + 1, dtype=bool)
    if n0 >= THIN_LOST_REF_RANK:
        ref = float(np.sort(area[1:])[::-1][THIN_LOST_REF_RANK - 1])
        dust = area < ref * THIN_LOST_SMALL_RATIO
    counted = lost & ~dust
    n_whole = int(np.count_nonzero(counted & ~prep["left"]))
    n_faded = int(np.count_nonzero(counted & prep["left"]))
    if not (n_whole or n_faded):
        return []
    has_ref = ref is not None
    extra = {
        "not_result_edge": None,
        "not_result_in_hole": None,
        "lost_small_excluded": int(np.count_nonzero(lost & dust)),
        "reference_area_px": ref,
        "small_limit_px": float(ref * THIN_LOST_SMALL_RATIO) if has_ref else None,
        "reference_rank": THIN_LOST_REF_RANK,
        "small_ratio": THIN_LOST_SMALL_RATIO,
        "plain_objects": int(n0),
    }
    return [_thin_removed_warning(n_whole, n_faded, cfg, scale, extra, split=True)]


def _area_text(px, scale):
    """경고 글의 넓이: 축척이 있으면 'mm²(px)', 없으면 'px'."""
    if scale is None:
        return "%d px" % int(px)
    return "%s mm²(%d px)" % (_num((px * scale) * scale), int(px))


THIN_FRAGMENT_DEFINITION = (
    "까락·지경 제거 전의 8-연결 조각 하나가 제거 뒤 둘 이상의 8-연결 부분으로 갈렸고 그 가운데 잡티 제거(최소 면적)를 "
    "거치는 부분이 둘 이상일 때, 가장 큰 부분(픽셀 수)을 몸통으로 보고 몸통 픽셀 수의 %s배보다 작은 나머지 부분에서 나온 "
    "결과 물체(가장자리 제외·최소 면적을 거쳐 번호가 붙은 물체. 첫 픽셀이 그 부분에 있음)의 수(n_fragments)와 번호(labels). "
    "n_cut_objects 는 그런 물체가 나온 제거 전 조각 수" % THIN_FRAGMENT_RATIO)


def _thin_fragments_warning(found, lut, area, cfg, scale):
    """까락·지경 제거로 잘려 나온 조각이 따로 결과 물체로 남았을 때의 경고(Phase 9b, GrainShape 대조 F5). 없으면 None.

    found 는 _thin_fragment_objects 의 [(2) 직후 라벨, 몸통 픽셀 수, 잘린 조각 순번)], lut 는 6) 의 새 번호, area 는
    라벨마다 최종 넓이(px)입니다. thin_removed_objects(결과에서 사라짐)와 헷갈리지 않게 '따로 남았습니다'로 적습니다.
    message 는 (1) 몇 물체에서 잘려 나온 조각 몇 개(번호)가 따로 남았는지 (2) 지우는 폭 두 문장, advice 는 (1) 볼 곳
    (2) 할 일 (3) 값을 어떻게 두었는지 세 문장입니다.
    """
    if not found:
        return None
    items = sorted((int(lut[old]), int(area[old]), body, j) for old, body, j in found)
    labels = [k for k, _, _, _ in items]
    n_cut = len({j for _, _, _, j in items})
    width_px = 2 * cfg["thin_iterations"] + 1
    return {
        "code": "thin_fragments",
        "level": "warning",
        "message": ("까락·지경 제거로 물체 %d개에서 잘려 나온 조각 %d개(번호 %s)가 따로 물체로 남았습니다. "
                    "이 세기는 폭이 %s보다 좁은 부분을 지웁니다."
                    % (n_cut, len(labels), _number_list(labels), _thin_width_text(cfg, scale))),
        "advice": ("QA 그림에서 그 번호의 물체를 확인해 주십시오. "
                   "낟알이 아닌 조각(지경·까락 끝이나 비닐 조각)이면 화면에서 그 번호를 빼 주십시오. "
                   "값은 보정하지 않았습니다."),
        "banner": _shorten("까락·지경 제거로 잘린 조각 %d개가 따로 남았습니다" % len(labels), BANNER_MAX_CHARS),
        "details": {
            "labels": labels,
            "n_fragments": len(labels),
            "n_cut_objects": n_cut,
            "fragment_area_px": [a for _, a, _, _ in items],
            "body_area_px": [b for _, _, b, _ in items],
            "ratio_limit": THIN_FRAGMENT_RATIO,
            "thin_iterations": int(cfg["thin_iterations"]),
            "thin_kernel": cfg["thin_kernel"],
            "removed_width_px": int(width_px),
            "removed_width_mm": float(width_px * scale) if scale is not None else None,
            "definition": THIN_FRAGMENT_DEFINITION,
        },
    }


EDGE_REMOVED_DEFINITION = (
    "가장자리 제외(최종 물체의 경계 상자가 영상 테두리에 닿음)로 빠진 물체 가운데 넓이가 최소 면적 이상이고, 남은 물체 "
    "어느 것보다 넓으며(남은 물체가 없어도 해당), 영상 테두리 위에 놓인 픽셀 수(border_contact_px)가 %s × √넓이 이하인 "
    "것(띠 모양이 아닌 것). 스캐너 여백 띠처럼 테두리를 따라 길게 닿은 물체와, 남은 물체를 둘러싼 틀 모양 물체(자기 구멍 "
    "안에 결과 물체가 있거나, 결과 물체가 있고 경계 상자가 영상의 너비와 높이를 함께 %s배 이상 덮는 물체)는 세지 않음"
    % (_num(EDGE_REMOVED_CONTACT_RATIO), _num(EDGE_REMOVED_SPAN_RATIO)))


def _edge_removed_warning(removed, kept_max, scale):
    """가장자리 제외로 남은 물체보다 큰 물체가 빠졌을 때의 경고(Phase 9b, GrainShape 대조 F3). 값은 바꾸지 않습니다.

    removed 는 [dict(area_px, bbox, first_pixel, border_contact_px)](첫 픽셀의 래스터 순서), kept_max 는 남은 물체의
    가장 큰 넓이(px, 남은 물체가 없으면 None)입니다. message 는 (1) 몇 개가 빠졌는지 (2) 빠진 가장 큰 물체의 넓이
    (3) 남은 가장 큰 물체의 넓이(없으면 없다고) 세 문장, advice 는 (1) 볼 곳 (2) 할 일 (3) 값을 어떻게 두었는지 세
    문장입니다.
    """
    top = max(r["area_px"] for r in removed)
    if kept_max is None:
        last = "남은 물체가 없습니다."
    else:
        last = "남은 가장 큰 물체의 넓이는 %s입니다." % _area_text(kept_max, scale)
    return {
        "code": "edge_removed_largest",
        "level": "warning",
        "message": ("가장자리 물체 제외로 남은 물체보다 큰 물체 %d개가 결과에서 빠졌습니다. "
                    "빠진 가장 큰 물체의 넓이는 %s입니다. %s" % (len(removed), _area_text(top, scale), last)),
        "advice": ("QA 그림에서 '테두리' 표시가 붙은 물체를 확인해 주십시오. "
                   "낟알의 까락·지경이 사진 테두리에 닿았다면 '가장자리 물체 제외'를 꺼 주십시오. "
                   "값은 보정하지 않았습니다."),
        "banner": _shorten("가장자리 제외로 남은 물체보다 큰 물체가 빠졌습니다", BANNER_MAX_CHARS),
        "details": {
            "n_removed": len(removed),
            "removed": removed,
            "removed_max_area_px": int(top),
            "kept_max_area_px": int(kept_max) if kept_max is not None else None,
            "contact_ratio_limit": EDGE_REMOVED_CONTACT_RATIO,
            "definition": EDGE_REMOVED_DEFINITION,
        },
    }


# ---------------------------------------------------------------------------
# 공개 함수: 물체 마스크 → 최종 물체
# ---------------------------------------------------------------------------

def _empty_result(shape, cfg, scale, recipe, source, thin=None):
    thin = thin or {}
    return {
        "labels": np.zeros(shape, dtype=np.int32),
        "n_objects": 0,
        "objects": [],
        "excluded": [],
        "counts": _counts(0, 0, 0, 0, 0, {"filled": [], "kept": []}, [], cfg,
                          thin_removed_px=thin.get("removed_px", 0), thin_removed_pieces=thin.get("removed_pieces", 0)),
        "conditions": _conditions(recipe, cfg, scale, source),
        "timings_s": {},
        "warnings": [],
    }


def _counts(n_specks, speck_px, n_parents, n_line_pixels, n_rejected_cuts, holes, excluded, cfg,
            absorbed_objects=0, absorbed_px=0, released_from_edge=0, released_kept=0,
            thin_removed_px=0, thin_removed_pieces=0):
    """단계별 개수(separate_objects 의 'counts').

    holes['filled'] = [(위치, 픽셀 수, 라벨)] 은 3) 에서 채운 H 조각(픽셀 수는 그 안에서 0 이었다가 물체가 된 것),
    holes['kept'] = [(위치, 픽셀 수, _)] 는 마스크 구멍 가운데 3) 뒤에도 모두 0 인 것입니다(V-D4-01).
    예전 이름 holes_single_label(_px) 은 지우지 않고 holes_filled(_px) 와 같은 값을 넣습니다.
    'released_kept' 는 2026-12-09 에 맨 뒤에 더한 키입니다(결정 P4-11). 앞의 키와 값, 순서는 그대로입니다.
    'thin_removed_px'·'thin_removed_pieces' 는 2026-12-10(SG 2단계)에 맨 뒤에 더한 키입니다. 0) 까락·지경 제거에서
    지운 픽셀 수와 통째로 사라진 조각 수이고, 세기 0 이면 둘 다 0 입니다. 앞의 키와 값, 순서는 그대로입니다.
    """
    return {
        "specks_removed": int(n_specks),
        "speck_px": int(speck_px),
        "n_parents": int(n_parents),
        "split_line_px": int(n_line_pixels),
        "split_rejected_cuts": int(n_rejected_cuts),
        "holes_single_label": len(holes["filled"]),
        "holes_single_label_px": int(sum(a for _, a, _ in holes["filled"])),
        "holes_filled": len(holes["filled"]) if cfg["fill"] else 0,
        "holes_filled_px": int(sum(a for _, a, _ in holes["filled"])) if cfg["fill"] else 0,
        "holes_between_objects": len(holes["kept"]),
        "holes_between_objects_px": int(sum(a for _, a, _ in holes["kept"])),
        "excluded_edge": sum(1 for e in excluded if e["reason"] == "edge"),
        "excluded_small": sum(1 for e in excluded if e["reason"] == "small"),
        "absorbed_objects": int(absorbed_objects),
        "absorbed_px": int(absorbed_px),
        "released_from_edge": int(released_from_edge),
        "released_kept": int(released_kept),
        "thin_removed_px": int(thin_removed_px),
        "thin_removed_pieces": int(thin_removed_pieces),
    }


# 분석 조건(conditions['hole_rule'])에 적는 구멍 규칙(V-D4-01, 2026-12-08). 예전 결과와 다시 맞춰 볼 수 있게 남깁니다.
# 예전 글: '맞닿은(8-이웃) 물체 라벨이 하나뿐인 구멍만 그 라벨로 채움. 분리선 픽셀은 라벨로 세지 않음'
HOLE_RULE = (
    "V-D4-01(2026-12-08)부터: 구멍 메우기를 켜면 ImageJ Analyze Particles 의 Include holes 와 같이, 물체 A 하나만 "
    "벽으로 보고 4-연결로 영상 밖에 닿지 못하는 A 아닌 픽셀(자기 구멍, 바깥 윤곽 안)을 A 로 채움. 그 안의 다른 물체는 "
    "크기와 상관없이 A 에 흡수(따로 세지 않음, 넓이는 A 에 들어감). 분리선을 거쳐 바깥과 이어진 구멍과 여러 물체가 "
    "함께 둘러싼 틈은 채우지 않음. 예외 하나: 가장자리 제외를 켰을 때 테두리에 닿은 물체는 다른 물체가 든 구멍을 "
    "채우지 않고 그 물체를 풀어서 따로 판정함(ImageJ 는 함께 지움). 잡티 제거와 최소 면적은 구멍까지 친 넓이로 판정. "
    "구멍 메우기를 끄면 Include holes 꺼짐과 같음"
)


def _conditions(recipe, cfg, scale, source):
    n_thin = cfg["thin_iterations"]
    order = list(ORDER_DESCRIPTION)
    if n_thin:
        order.insert(0, THIN_ORDER_DESCRIPTION)
    return {
        "recipe": recipe,
        "split": cfg["split"],
        "fill": cfg["fill"],
        "exclude_edges": cfg["exclude_edges"],
        "min_area_px": cfg["min_area_px"],
        "min_area_mm2": cfg["min_area_mm2"],
        "min_area_used": _min_area_used(cfg, scale, source),
        # 까락·지경 제거(SG 2단계, 사용자 결정 2026-12-10 추천 5): 세기(px)와 요소 모양, 사라지는 폭(2N + 1 px 미만이
        # 사라짐. 축척이 있으면 mm 로도). 세기 0(끔)이면 사라지는 폭은 None 입니다.
        "thin_iterations": n_thin,
        "thin_kernel": cfg["thin_kernel"],
        "thin_removed_width_px": 2 * n_thin + 1 if n_thin else None,
        "thin_removed_width_mm": (2 * n_thin + 1) * scale if n_thin and scale is not None else None,
        "mm_per_px": scale,
        "unit": "mm" if scale is not None else "px",
        "object_connectivity": 8,
        "hole_connectivity": 4,
        "hole_rule": HOLE_RULE,
        "edge_rule": "최종 물체의 픽셀이 영상의 네 변 가운데 하나에 있으면 가장자리 물체(ImageJ Exclude on edges 와 같은 기준)",
        "split_method": "plantimg.split.split_touching_info(ImageJ Binary > Watershed 규칙, 선 되돌리기, 끊는 선 확인)"
        if cfg["split"] else None,
        "order": order,
    }


def separate_objects(mask, recipe="종자", settings=None, mm_per_px=None):
    """물체 마스크에서 최종 물체 라벨 영상을 만듭니다(이 파일 첫머리의 1~6 단계 순서).

    매개변수
        mask      : 2차원 배열. 0 이 아닌 곳(True)이 물체입니다. 입력은 바꾸지 않습니다.
        recipe    : RECIPE_DEFAULTS 의 이름. 기본 '종자'.
        settings  : 레시피 값을 덮어쓸 dict(키: split, fill, exclude_edges, min_area_px, min_area_mm2,
                    thin_iterations, thin_kernel). resolve_settings 를 보십시오.
        mm_per_px : 축척. min_area_mm2 를 쓸 때와, 뺀 물체의 넓이를 mm² 로도 적을 때 씁니다.
                    라벨 영상 자체는 축척과 상관없습니다.

    돌려주는 값: dict
        'labels'    : int32 라벨 영상(mask 와 같은 크기). 0 = 배경(분리선 포함), 1 부터 물체.
                      번호는 래스터 순서이고 measure_labels(labels) 와 measure_objects(labels > 0) 의
                      순서·값이 같습니다.
        'n_objects' : 물체 수.
        'objects'   : 물체마다 dict 하나(번호 순서). 결과표가 아니라 화면·QA 그림의 주의 표시용입니다.
            'label'    : 물체 번호
            'area_px'  : 픽셀 수(구멍 처리 뒤. measure 의 Area 와 같은 값)
            'flags'    : 주의 표시 목록. 'split'(분리로 생긴 물체), 'edge'(테두리에 닿았지만 제외를 끔)
                         'split_suspect'(분리 의심: 'split' 이 있는 물체에만. 아래 outer_boundary_share 가
                         SPLIT_SUSPECT_SHARE 보다 작음. 세 알·네 알 덩어리의 가운데 조각일 수 있다는 뜻).
                         이 함수는 이 셋만 붙입니다. analyze_image 는 계측 뒤에 'odd_shape'·'short_piece'(Phase 10)를
                         끝에 더할 수 있습니다(모듈 설명 '뺄 물체 후보 표시').
            'n_parts'  : 원래 덩어리가 몇 개로 나뉘었는지(1 = 안 나뉨)
            'siblings' : 같은 덩어리에서 나뉜 다른 최종 물체의 번호들
            'outer_boundary_share' : 분리로 생긴 물체는 0~1 의 float, 아니면 None. 분리 직후의 라벨 영상에서
                         그 물체의 둘레(4-이웃 경계 쌍) 가운데 덩어리 바깥 배경(덩어리를 구멍까지 채운 모양의
                         바깥, 영상 밖 포함)에 닿은 몫입니다. 분리선·다른 조각·덩어리 안의 구멍에 닿은 쌍은
                         바깥이 아닙니다. 맞닿은 두 알은 0.28 이상, 가운데 쐐기 조각은 0.04 미만이었습니다
                         (문턱을 정한 자료에서 최댓값 0.028, 독립 검증 장면 3900개에서 최댓값 0.0385.
                         _outer_boundary_shares, SPLIT_SUSPECT_SHARE 의 근거). 몫이 0 에 가까운 조각은 가운데
                         쐐기일 수도, 사방이 다른 낟알에 둘러싸인 진짜 낟알일 수도 있습니다(7알 육각 밀집의 가운데
                         원은 0). 값(넓이·라벨)과는 상관없습니다.
        'excluded'  : 4)·5) 에서 뺀 물체마다 dict 하나(원래 위치 순서). 1) 의 잡티는 수만 'counts' 에 적습니다.
            'reason'   : 'edge'(가장자리) 또는 'small'(최소 면적 미만). 둘 다면 먼저 적용한 'edge'
            'area_px', 'area_mm2'(축척이 없으면 None). 가장자리 제외로 빠진 물체가 안쪽 물체를 풀어 주었으면
                       넓이는 그 물체 + 다른 물체가 없는 자기 구멍만입니다(ImageJ 의 바깥 윤곽 안 넓이와 다름)
            'bbox'     : [x, y, 너비, 높이](픽셀)
            'centroid' : [X, Y](픽셀 좌표 평균 + 0.5, ImageJ 와 같은 약속)
            'first_pixel': [x, y](래스터 순서로 처음 만나는 픽셀. 화면에서 다시 찾을 때 씁니다)
            'touches_edge', 'split' : bool
        'counts'    : 단계별 개수(잡티 수·픽셀, 덩어리 수, 분리선 픽셀, 채운 구멍, 물체 사이에 남긴 구멍, 뺀 물체 수).
                      구멍 처리(V-D4-01): 'holes_filled'(_px) = 3) 에서 채운 자기 구멍 조각 수와 그 안에서 0 이었다가
                      물체가 된 픽셀 수(예전 이름 'holes_single_label'(_px) 도 같은 값), 'holes_between_objects'(_px)
                      = 마스크의 구멍 가운데 3) 뒤에도 비어 있는 것(세 알 사이 틈 등), 'absorbed_objects'·'absorbed_px'
                      = 다른 물체의 자기 구멍 안에 있어 흡수된 물체 수와 그 픽셀 수(분리선 제외),
                      'released_from_edge' = 가장자리 제외로 빠질 테두리 물체가 흡수하지 않고 풀어 준 물체 수
                      (풀어 준 물체가 뒤에 다른 풀어 준 물체에 흡수되거나 최소 면적으로 빠져도 셉니다. 그래서
                      '풀려서 남은 물체 수'보다 클 수 있습니다),
                      'released_kept' = 그 풀어 준 물체 가운데 6) 의 번호 매기기까지 물체로 남은 수(흡수되거나
                      최소 면적으로 빠진 것은 세지 않음. 화면의 '따로 셌습니다' 알림에 씁니다. 결정 P4-11).
                      구멍 메우기나 가장자리 제외를 끄면 두 값 모두 0 입니다.
                      'thin_removed_px'·'thin_removed_pieces' = 0) 까락·지경 제거에서 지운 픽셀 수와 통째로 사라진
                      조각 수(세기 0 이면 0. 맨 뒤의 두 키, SG 2단계).
        'conditions': 쓴 설정 전부(분석 조건 기록용. JSON 으로 바로 쓸 수 있는 값만 듭니다).
                      까락·지경 제거: 'thin_iterations'(세기 N), 'thin_kernel'('rect'|'disk'),
                      'thin_removed_width_px'(2N + 1, 세기 0 이면 None), 'thin_removed_width_mm'((2N + 1) × mm_per_px,
                      축척이 없거나 세기 0 이면 None). 세기가 1 이상이면 'order' 의 맨 앞에 THIN_ORDER_DESCRIPTION 이
                      들어갑니다(세기 0 이면 'order' 는 ORDER_DESCRIPTION 그대로).
                      'min_area_used' = {'value', 'unit'('mm2'|'px'), 'px_equivalent'(이 영상의 px 문턱),
                      'source'('기본값(mm²)'|'기본값(px, 축척 없음)'|'사용자 설정')} 에 실제로 쓴 최소 면적을 남깁니다.
        'timings_s' : 단계별 걸린 시간(초). 결과 값이 아니며 실행마다 달라집니다.
        'warnings'  : 경고 dict 의 목록(없으면 빈 목록). 이 함수는 'thin_removed_objects'(까락·지경 제거로 최소 면적
                      이상이던 조각이 결과에서 사라졌을 때 하나. Phase 9, 재수정 V2-01. Phase 9b 부터 제거하지 않았어도
                      결과 물체가 아니었을 조각과 먼지는 세지 않음), 'thin_fragments'(까락·지경 제거로 잘려 나온 조각이
                      따로 결과 물체로 남았을 때 하나. Phase 9b), 'split_suspect'(분리 의심 물체가 하나라도 있을 때 하나),
                      'edge_removed_largest'(가장자리 제외로 남은 물체보다 큰 물체가 빠졌을 때 하나. Phase 9b)만 이
                      순서로 넣습니다. 모양은 analyze_image 의 'warnings' 와 같습니다.
                      thin_removed_objects 의 '남은 물체 폭' 문장은 계측(MinFeret) 뒤에 analyze_image 가 채웁니다.
                      붙은 물체 분리를 켜면 thin_removed_objects 는 세기 0 으로 한 번 더 분석한 결과 물체와 견주어 셉니다
                      (2026-12-21 재수정 V2-9b-01. 그 시간은 'timings_s' 의 'thin_lost_split', 지운 픽셀이 없으면 하지 않음).
    """
    scale = _check_scale(mm_per_px)
    cfg, source = _resolve(recipe, settings, scale)
    timings = {}
    clock = time.perf_counter()
    binary = _as_mask(mask)
    height, width = binary.shape
    if binary.size == 0 or not binary.any():
        return _empty_result(binary.shape, cfg, scale, recipe, source)

    # 0) 까락·지경 제거(세기 1 이상일 때만). 세기 0 이면 부르지 않으므로 결과가 예전과 비트 단위로 같습니다.
    # 최소 면적 이상이던 조각이 결과에서 사라졌으면(통째로, 또는 남은 부분이 모두 1) 의 최소 면적에 걸림) 'thin_removed_objects'
    # 경고를 냅니다(Phase 9 (5), 재수정 V2-01. 값은 그대로).
    # Phase 9b: 제거하지 않았어도 결과 물체가 아니었을 조각과 먼지는 세지 않습니다(R-01·W(5), _thin_lost_info).
    # 분리를 켰으면 조각 단위가 아니라 세기 0 으로 한 번 더 분석한 결과 물체와 견주어 셉니다(2026-12-21 재수정, 독립 검증
    # V2-9b-01, _thin_lost_split_prepare). 제거로 지운 픽셀이 없으면 두 결과가 같으므로 다시 분석하지 않습니다.
    # 제거로 갈린 조각에서 잘려 나온 작은 부분은 기록해 두었다가 6) 의 번호로 'thin_fragments' 를 냅니다(F5).
    thin = None
    thin_split = None
    thin_warnings = []
    thin_cuts = []
    if cfg["thin_iterations"] > 0:
        def _remnant(k, x, y, rem):
            gone_all, cut = _thin_cut_piece(rem, cfg, scale)
            if cut is not None:
                thin_cuts.append((x, y) + cut)
            return gone_all

        def _judge_all(cc0, st0, gone0, faded0):
            return _thin_lost_info(cc0, st0, gone0, faded0, cfg, scale)

        mask0 = binary
        binary, thin = _remove_thin_by_piece(
            mask0, cfg["thin_iterations"], cfg["thin_kernel"],
            judge_all=None if cfg["split"] else _judge_all, remnant=_remnant)
        clock = _tick(timings, "thin", clock)
        if cfg["split"] and thin["removed_px"]:
            thin_split = _thin_lost_split_prepare(mask0, binary, thin["n_pieces"], recipe, settings, mm_per_px)
            clock = _tick(timings, "thin_lost_split", clock)
        del mask0

        def _thin_lost(final_labels):
            if cfg["split"]:
                return _thin_lost_split_list(thin_split, final_labels, cfg, scale)
            return _thin_removed_list(thin, cfg, scale)

        if not binary.any():
            out = _empty_result(binary.shape, cfg, scale, recipe, source, thin)
            out["warnings"] = _thin_lost(None)
            return out

    # 1) 잡티 제거(분리 전 8-연결 조각). 구멍 메우기를 켰으면 |c| < 문턱인 조각만 |F(c)| 로 다시 판정합니다.
    n_cc, cc, stats, _ = cv2.connectedComponentsWithStats(
        binary.view(np.uint8), connectivity=8, ltype=cv2.CV_32S
    )
    areas = stats[:, cv2.CC_STAT_AREA]
    if _min_area_on(cfg):
        keep = _area_ok(areas, cfg, scale)
        keep[0] = False
        if cfg["fill"]:
            _keep_by_outline(keep, cc, stats, cfg, scale)
    else:
        keep = np.ones(n_cc, dtype=bool)
    keep[0] = False
    n_specks = int(n_cc - 1 - keep[1:].sum())
    speck_px = int(areas[1:][~keep[1:]].sum())
    windows = [tuple(int(v) for v in stats[k, :4]) for k in np.flatnonzero(keep)]
    clock = _tick(timings, "specks", clock)
    if not windows:
        out = _empty_result(binary.shape, cfg, scale, recipe, source, thin)
        out["counts"]["specks_removed"] = n_specks
        out["counts"]["speck_px"] = speck_px
        if thin is not None:
            out["warnings"] = _thin_lost(None)
        return out

    # 2) 분리 또는 번호 붙이기
    info = None
    if cfg["split"]:
        mask1 = binary if n_specks == 0 else _lut_to_bool(cc, keep)
        del cc
        labels, info = split_touching_info(mask1)
        n_labels = info["n_labels"]
    else:
        if n_specks:
            lut = np.where(keep, np.arange(n_cc, dtype=np.int32), 0).astype(np.int32)
            _apply_lut(cc, lut)
            mask1 = cc > 0 if cfg["fill"] else None
        else:
            mask1 = binary
        labels = cc
        n_labels = n_cc - 1
    clock = _tick(timings, "split" if cfg["split"] else "label", clock)

    # 2) 직후 라벨의 경계 상자와 첫 픽셀(래스터 순서). 3) 의 차례와 6) 의 번호에 씁니다.
    # 3) 은 남는 라벨의 경계 상자와 첫 픽셀을 바꾸지 않습니다(H(A) 는 A 의 상자 안쪽에만 있고 맨 윗줄에 들 수 없음).
    slices = ndimage.find_objects(labels, max_label=n_labels)
    has = np.zeros(n_labels + 1, dtype=bool)
    top = np.zeros(n_labels + 1, dtype=np.int64)
    first_x = np.zeros(n_labels + 1, dtype=np.int64)
    for k, sl in enumerate(slices, start=1):
        if sl is None:
            continue
        sy, sx = sl
        has[k] = True
        top[k] = sy.start
        row = labels[sy.start, sx.start:sx.stop]
        first_x[k] = sx.start + int(np.argmax(row == k))
    _tick(timings, "first_pixels", clock)

    # 2.5) 분리 의심(사용자 결정 D2): 분리로 생긴 라벨마다 바깥 경계 몫. 3) 의 흡수 전, 2) 직후의 라벨로 셉니다
    # (흡수 뒤에 세면 흡수된 픽셀이 그 물체로 세어져 몫이 틀립니다). 값(라벨)은 바꾸지 않습니다.
    t_share = time.perf_counter()
    share = _outer_boundary_shares(labels, mask1, slices, info) if info is not None else None
    timings["split_suspect"] = time.perf_counter() - t_share
    clock = time.perf_counter()

    # 3) 구멍 처리(ImageJ Include holes 방식 + 테두리 예외 하나, V-D4-01)
    absorbed_objects = absorbed_px = released = 0
    released_labels = None
    if cfg["fill"]:
        mask_holes = _mask_holes(mask1, windows)
        ids = np.flatnonzero(has)
        result3 = _absorb_own_holes(labels, slices, ids[np.lexsort((first_x[ids], top[ids]))], cfg["exclude_edges"])
        absorbed_objects = int(result3["absorbed"].sum())
        absorbed_px = result3["absorbed_px"]
        released = result3["released"]
        released_labels = result3["released_labels"]
        # 마스크 구멍 하나는 통째로 어떤 H 조각 안에 들거나 어디에도 들지 않으므로 첫 픽셀만 보면 됩니다.
        between = [(key, a, 0) for key, a in mask_holes if labels[key // width, key % width] == 0]
        holes = {"filled": result3["filled"], "kept": between}
    else:
        holes = {"filled": [], "kept": []}
    del mask1
    clock = _tick(timings, "holes", clock)

    # 4), 5) 최종 물체마다 가장자리·최소 면적. 흡수된 라벨은 픽셀이 없어 여기서 빠집니다.
    area = _bincount(labels, n_labels)
    present = area > 0
    present[0] = False
    touches = np.zeros(n_labels + 1, dtype=bool)
    for k in np.flatnonzero(present):
        sy, sx = slices[k - 1]
        touches[k] = sy.start == 0 or sx.start == 0 or sy.stop == height or sx.stop == width
    drop_edge = present & touches if cfg["exclude_edges"] else np.zeros(n_labels + 1, dtype=bool)
    small = present & ~_area_ok(area, cfg, scale) if _min_area_on(cfg) else np.zeros(n_labels + 1, dtype=bool)
    drop_small = small & ~drop_edge
    final = present & ~drop_edge & ~drop_small

    # 가장자리 제외로 남은 물체보다 큰 물체가 빠졌는지(Phase 9b F3. 값은 그대로). 띠 모양(테두리 위 픽셀이 많음)과
    # 남은 물체를 둘러싼 틀 모양(사진 가로세로를 함께 거의 다 덮거나, 자기 구멍 안에 결과 물체가 있음)은 뺍니다.
    edge_removed = []
    kept_max = int(area[final].max()) if final.any() else None
    if cfg["exclude_edges"] and drop_edge.any():
        big_edge = np.flatnonzero(drop_edge)
        if _min_area_on(cfg):
            big_edge = big_edge[_area_ok(area[big_edge], cfg, scale)]
        big_edge = big_edge[area[big_edge] > (kept_max or 0)]
        if big_edge.size:
            contact = _border_contact(labels, n_labels)
            big_edge = big_edge[contact[big_edge] <= EDGE_REMOVED_CONTACT_RATIO * np.sqrt(area[big_edge])]
        if big_edge.size and final.any():
            big_edge = np.array([k for k in big_edge if not _edge_spans_image(slices[int(k) - 1], height, width)
                                 and not _edge_encloses_result(labels, slices, int(k), final, top, first_x)],
                                dtype=np.int64)
        if big_edge.size:
            for k in big_edge[np.lexsort((first_x[big_edge], top[big_edge]))]:
                k = int(k)
                sy, sx = slices[k - 1]
                edge_removed.append({
                    "area_px": int(area[k]),
                    "area_mm2": (int(area[k]) * scale) * scale if scale is not None else None,
                    "bbox": [int(sx.start), int(sy.start), int(sx.stop - sx.start), int(sy.stop - sy.start)],
                    "first_pixel": [int(first_x[k]), int(top[k])],
                    "border_contact_px": int(contact[k]),
                })

    is_split = info["is_split"] if info is not None else np.zeros(n_labels + 1, dtype=bool)
    excluded = []
    dropped = np.flatnonzero(drop_edge | drop_small)
    if dropped.size:
        order_d = np.lexsort((first_x[dropped], top[dropped]))
        for k in dropped[order_d]:
            k = int(k)
            sy, sx = slices[k - 1]
            ys, xs = np.nonzero(labels[sy, sx] == k)
            a = int(area[k])
            excluded.append({
                "reason": "edge" if drop_edge[k] else "small",
                "area_px": a,
                "area_mm2": (a * scale) * scale if scale is not None else None,
                "bbox": [int(sx.start), int(sy.start), int(sx.stop - sx.start), int(sy.stop - sy.start)],
                "centroid": [float(xs.mean() + sx.start + 0.5), float(ys.mean() + sy.start + 0.5)],
                "first_pixel": [int(first_x[k]), int(top[k])],
                "touches_edge": bool(touches[k]),
                "split": bool(is_split[k]),
            })

    clock = _tick(timings, "edge_and_size", clock)

    # 6) 래스터 순서로 다시 번호 붙이기
    kept_ids = np.flatnonzero(final)
    order = kept_ids[np.lexsort((first_x[kept_ids], top[kept_ids]))]
    lut = np.zeros(n_labels + 1, dtype=np.int32)
    lut[order] = np.arange(1, order.size + 1, dtype=np.int32)
    if not np.array_equal(lut, np.arange(n_labels + 1)):
        _apply_lut(labels, lut)

    parent = info["parent"] if info is not None else None
    objects = []
    suspects = []
    for new, old in enumerate(order, start=1):
        old = int(old)
        flags = []
        if is_split[old]:
            flags.append("split")
        if touches[old]:
            flags.append("edge")
        siblings = []
        n_parts = 1
        outer_share = None
        if parent is not None and is_split[old]:
            n_parts = int(info["n_parts"][old])
            same = np.flatnonzero(parent == parent[old])
            siblings = sorted(int(lut[s]) for s in same if s != old and lut[s] > 0)
            if share is not None and not math.isnan(share[old]):
                outer_share = float(share[old])
                if outer_share < SPLIT_SUSPECT_SHARE:
                    flags.append("split_suspect")
                    suspects.append((new, outer_share))
        objects.append({
            "label": new,
            "area_px": int(area[old]),
            "flags": flags,
            "n_parts": n_parts,
            "siblings": siblings,
            "outer_boundary_share": outer_share,
        })

    # 까락·지경 제거로 결과에서 사라진 물체(분리를 켰으면 세기 0 으로 분석한 결과 물체와 6) 의 라벨을 견줍니다)
    if thin is not None:
        thin_warnings.extend(_thin_lost(labels))
        thin_split = None
    # 까락·지경 제거로 잘려 나온 조각에서 나온 결과 물체(Phase 9b F5). final 과 2) 직후의 첫 픽셀로 찾고 6) 의 번호로 적습니다.
    if thin_cuts:
        frag_warning = _thin_fragments_warning(_thin_fragment_objects(thin_cuts, final, top, first_x), lut, area,
                                               cfg, scale)
        if frag_warning is not None:
            thin_warnings.append(frag_warning)
        del thin_cuts[:]

    # 풀어 준 물체 가운데 6) 까지 남은 수(결정 P4-11). final 은 흡수(픽셀 없음)·가장자리·최소 면적으로 빠진 라벨이 거짓입니다.
    released_kept = int(np.count_nonzero(released_labels & final)) if released_labels is not None else 0
    counts = _counts(
        n_specks, speck_px, len(windows),
        info["n_line_pixels"] if info is not None else 0,
        info["n_rejected_cuts"] if info is not None else 0,
        holes, excluded, cfg,
        absorbed_objects=absorbed_objects, absorbed_px=absorbed_px, released_from_edge=released,
        released_kept=released_kept,
        thin_removed_px=thin["removed_px"] if thin else 0,
        thin_removed_pieces=thin["removed_pieces"] if thin else 0,
    )
    _tick(timings, "renumber", clock)
    return {
        "labels": labels,
        "n_objects": int(order.size),
        "objects": objects,
        "excluded": excluded,
        "counts": counts,
        "conditions": _conditions(recipe, cfg, scale, source),
        "timings_s": timings,
        "warnings": thin_warnings + ([_split_suspect_warning(suspects)] if suspects else [])
        + ([_edge_removed_warning(edge_removed, kept_max, scale)] if edge_removed else []),
    }


# ---------------------------------------------------------------------------
# 흐린 테두리의 중간색 경고(사용자 결정 D1). 값은 바꾸지 않고 알리기만 합니다.
# ---------------------------------------------------------------------------

EDGE_MIX_STEPS = 1001        # 섞는 비 t = 0, 0.001, ..., 1
EDGE_BAND_PX = 2.0           # 테두리 띠: 배경 픽셀까지의 거리(픽셀 중심 사이 유클리드 거리)가 이 값 이하
# 이 사진의 근거(details[EDGE_EVIDENCE_KEY], 사용자 결정 V-D1-01 의 '배경과 A 사이에 낀 B')를 셀 때, 띠 안 B 픽셀에서
# 같은 물체의 A 픽셀까지 거리의 상한은 max(EDGE_BAND_PX, min(EDGE_BETWEEN_RATIO × R, EDGE_BETWEEN_MAX_PX)) 입니다.
# R 은 그 물체의 안쪽 반지름(물체 픽셀에서 물체 밖까지 거리의 최댓값)입니다. 곧 작은 물체(R < 4 × 10 = 40 px)는
# 물체 크기에 대한 비율, 큰 물체는 10 px, 아주 작은 물체(R < 8 px)는 EDGE_BAND_PX 입니다.
# 까닭 1(독립 검증 VI-01, 2026-12-08): 번짐으로 생기는 B 고리의 두께는 번짐의 표준편차 σ 의 약 1.1~1.5 배라 σ 에 따라
# 커집니다. 예전처럼 A 까지도 2 px 안으로 세면, 고리가 4 px 보다 두꺼워질 때(600·1200 dpi 에서 σ 5 px 이상) 근거가
# 0 이 되어 흐린 테두리가 가장 심할 때 경고가 QA 그림에서 빠졌습니다. 한편 심복백(투명부 낟알 한가운데의 백색부)은
# 테두리와 백색부 사이에 투명부가 두껍게 있어 근거가 0 이어야 합니다. 300 dpi 심복백의 투명부 두께가 600 dpi σ 6
# 고리의 두께와 비슷해, 작은 물체에서는 물체 크기에 대한 비율(0.25)로 둡니다.
# 까닭 2(독립 확인 VR-01·VR-02, 2026-12-08): 비율만 두면 상한이 물체 크기에 비례해, 같은 두께의 진짜 B 층이 큰
# 물체(잎)에서만 근거가 되고, 1200 dpi 의 백색부가 큰 심복백(투명부 약 14~17 px)도 'warning' 이 되었습니다. 번짐 고리의
# 너비는 물체 크기가 아니라 광학(px)에 달렸으므로 px 상한 EDGE_BETWEEN_MAX_PX 를 둡니다. 또 R 은 상한을 넘는지만 알면
# 되므로 4 × 10 px 까지만 줄 묶음으로 거리 변환을 합니다(139 MP 잎 한 장에서 경계 상자 전체의 실수 거리 변환과
# 0.25R ≈ 1100 px 여유 때문에 늘었던 메모리·시간을 줄임).
# 10 px 를 고른 근거(검증 VI-01 의 번짐 고리 장면: 배를 없앤 현미 세 알, 번짐 σ, 잡음 3 단계, 실행 값):
#   지금(상한 없음)처럼 600·1200 dpi σ 1~8, 300 dpi σ 1~7 이 모두 근거 > 0 으로 남는 가장 작은 정수는 5 px 입니다
#   (근거 600 dpi σ 8: 2, 1200 dpi σ 8: 1). 잡음 시드 20 개로 다시 세면 5 px 에서 600 dpi σ 8 이 20 번 가운데 11 번,
#   1200 dpi σ 8 이 3 번 근거 0 이 되고, 6 px 부터는 20 번 모두 근거가 있습니다(최솟값 18, 50). 그 위의 가장 작은
#   둥근 수(5 의 배수)가 10 px 입니다. 10 px 에서 600 dpi 는 σ 12 까지 근거가 있고 σ 13 부터 0(상한 없음과 같음),
#   1200 dpi 는 σ 13 까지 근거가 있고 σ 14 부터 0(상한 없음에서는 σ 16 에도 근거 있음), 300 dpi 는 σ 7 까지(상한
#   없음과 같음)입니다.
#   진짜 층: R ≥ 40 px 인 물체의 바깥 t px 층은 크기와 상관없이 t ≤ 11 이면 근거가 있고 t ≥ 12 이면 0 입니다.
#   심복백(번짐 1 px): 투명부 층 6.9·10.3 px 는 600·1200 dpi 모두 근거가 있고, 13.7 px 이상은 모두 0 입니다.
#   남은 한계: R < 40 px 인 물체(300 dpi 현미 R ≈ 17 px, 600 dpi 현미 R ≈ 34 px)는 비율 상한이라 상한이 10 px 보다
#   작습니다(300 dpi 심복백의 투명부 6.9 px 는 근거 0).
# 비율 0.25 와 10 px 는 구현에서 정한 값이며 사용자 확인 대기입니다(docs/DECISIONS.md).
EDGE_BETWEEN_RATIO = 0.25
EDGE_BETWEEN_MAX_PX = 10
EDGE_BETWEEN_DEFINITION = (
    "띠 안의 범주 B 픽셀 가운데, 같은 물체의 'from' 범주 픽셀까지의 거리(픽셀 중심 사이 유클리드 거리)가 "
    "max(%g px, min(%g × 그 물체의 안쪽 반지름, %g px)) 이하인 것(배경과 'from' 사이에 얇게 낀 B). 안쪽 반지름은 "
    "물체 픽셀에서 물체 밖(영상 밖 포함)의 가장 가까운 픽셀까지 거리의 최댓값"
    % (EDGE_BAND_PX, EDGE_BETWEEN_RATIO, EDGE_BETWEEN_MAX_PX))
# 경고 하나(범주 B 하나)의 details['spans'] 에 남기는 묶음 수의 상한. 표본이 많으면(배경 30개 × 범주 A 30개)
# 표본 짝마다 하나씩 수천 개가 되어(독립 검증 V-D1-02), (배경 범주, 배경 표본, A, 모형) 묶음으로 줄이고 이 수에서
# 자릅니다. (배경 범주, A) 짝의 전체 범위는 details['pairs'] 에 자르지 않고 남습니다.
EDGE_SPANS_LIMIT = 64
_MIX_MODELS = ("srgb", "linear")
_MIX_MODEL_TEXT = {
    "srgb": "저장된 sRGB 값을 그대로 섞음",
    "linear": "선형광(sRGB 감마를 푼 값)으로 섞고 다시 sRGB 로 바꿈",
}

# 흐린 테두리 경고의 권고에 '예: 색'으로 들 수 있는 흔한 배경색(이름, 표본색 R, G, B). 판정용 가상 배경 표본색이며
# 그림에 그리는 색이 아닙니다. 이 순서로 보고, 확인된 첫 색만 예로 듭니다(_backdrop_check, 독립 검증 CORE-1).
# 값은 합성 장면의 배경과 같습니다: 파랑 = 검정 배경 현미를 파란 배경으로 바꾼 시험 장면의 배경(사용자 결정 D1 의
# '예: 파랑'이 확인된 색), 검정 = 검정 천, 흰색 = 흰 스캐너 덮개(tests/acceptance/synth.py).
# 색 값은 색 상수 파일 하나에만 둔다는 약속(docs/DESIGN.md 2.1, 8장)에 따라 값은 plantimg/colors.py 의
# BACKDROP_EXAMPLE_COLORS 에 두고 여기서는 그 이름을 씁니다(예전 이름 BACKDROP_EXAMPLES 는 그대로 둡니다).
BACKDROP_EXAMPLES = BACKDROP_EXAMPLE_COLORS
# _color_name 의 문턱(HSV, 명도·채도는 0~1, 색상은 도). 색 이름으로 부를 때의 대략적인 범위입니다.
_NAME_BLACK_MAX_VALUE = 0.25          # 명도가 이보다 작으면 '검정'
_NAME_WHITE_MIN_VALUE = 0.85          # 명도가 이 이상이고
_NAME_WHITE_MAX_SAT = 0.15            # 채도가 이보다 작으면 '흰색'
_NAME_BLUE_MIN_SAT = 0.25             # 채도가 이 이상이고
_NAME_BLUE_HUE = (180.0, 260.0)       # 색상이 이 범위(양 끝 포함)이면 '파랑'


def _srgb_to_linear(values):
    """sRGB 값(0~255, 실수)을 선형광(0~1)으로 바꿉니다(IEC 61966-2-1, plantimg.color 와 같은 상수)."""
    c = np.asarray(values, dtype=np.float64) / 255.0
    return np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)


def _linear_to_srgb(lin):
    """선형광(0~1)을 sRGB 값(0~255, 실수)으로 바꿉니다(_srgb_to_linear 의 역)."""
    lin = np.clip(np.asarray(lin, dtype=np.float64), 0.0, 1.0)
    c = np.where(lin > 0.0031308, 1.055 * lin ** (1.0 / 2.4) - 0.055, lin * 12.92)
    return c * 255.0


def _sample_rows(samples, name):
    return np.asarray(samples[name], dtype=np.float64).reshape(-1, 3)


# ---------------------------------------------------------------------------
# 표본색만으로 하는 판정의 캐시(독립 검증 V-10. 속도만 바뀌고 값은 같습니다)
# ---------------------------------------------------------------------------

# _midtone_spans 와 _backdrop_check 의 결과는 영상과 상관없이 (표본색, 범주 이름 순서, 배경 범주 이름)과 이 파일의
# 판정 상수에만 달렸습니다. 같은 표본으로 사진 여러 장을 처리할 때(일괄 처리) 다시 계산하지 않도록 결과를 기억합니다.
# - 키: 표본색 dict 의 (이름, 표본 배열의 모양과 float64 바이트)를 넣은 순서대로, names, bg_names, 그리고 결과를
#   바꾸는 상수(EDGE_MIX_STEPS, _MIX_MODELS, BACKDROP_EXAMPLES, 색 이름 문턱). classify_by_samples 와 _sample_rows 가
#   표본을 float64 로 읽으므로 키가 같으면 결과가 같습니다. 키를 만들 수 없으면(해시가 안 되는 이름 등) 기억하지 않고
#   그때마다 계산합니다.
# - 크기: 가장 오래 쓰지 않은 것부터 지워 _MIDTONE_CACHE_MAX 개까지만 둡니다(두 판정을 합친 수. 표본 한 벌이 두 칸).
#   표본 30×30·범주 5 한 벌(판정 + 권고)이 약 3 MB(tracemalloc, 2026-12-08)라 가장 나쁠 때 약 25 MB 입니다.
#   표본이 범주마다 몇 개인 보통 경우는 한 벌에 수 kB 입니다.
# - 스레드: 사전을 읽고 쓰는 곳만 잠급니다. 계산은 잠그지 않으므로 같은 키를 두 스레드가 함께 계산할 수 있지만
#   결과가 같아 어느 것을 남겨도 됩니다.
# - 복사: 기억한 값은 부르는 쪽에 주지 않습니다. 적중이든 아니든 돌려주는 값은 늘 새로 만든 복사본이라, 받은 쪽이
#   목록·dict 를 고쳐도 다음 결과가 바뀌지 않습니다.
_MIDTONE_CACHE_MAX = 16
_MIDTONE_CACHE = OrderedDict()
_MIDTONE_CACHE_LOCK = threading.Lock()
_MIDTONE_CACHE_STATS = {"hits": 0, "misses": 0, "uncached": 0}


def _midtone_cache_clear():
    """캐시를 비우고 적중 수를 0 으로 되돌립니다(시험과 메모리 정리용)."""
    with _MIDTONE_CACHE_LOCK:
        _MIDTONE_CACHE.clear()
        for k in _MIDTONE_CACHE_STATS:
            _MIDTONE_CACHE_STATS[k] = 0


def _midtone_cache_info():
    """{'hits', 'misses', 'uncached', 'size', 'max'} (시험과 진단용)."""
    with _MIDTONE_CACHE_LOCK:
        out = dict(_MIDTONE_CACHE_STATS)
        out["size"] = len(_MIDTONE_CACHE)
    out["max"] = _MIDTONE_CACHE_MAX
    return out


def _name_key(name):
    """이름을 키에 넣는 꼴. 값이 같아도 형이 다르면(1 과 True, 1 과 1.0) 다른 이름으로 봅니다."""
    return (type(name).__module__, type(name).__qualname__, name)


def _midtone_cache_key(kind, samples, names, bg_names):
    """캐시 키. 만들 수 없으면 None(그때는 기억하지 않습니다)."""
    try:
        sample_part = []
        for name in samples:
            v = np.asarray(samples[name], dtype=np.float64)
            sample_part.append((_name_key(name), v.shape, v.tobytes()))
        key = (kind, tuple(sample_part), tuple(_name_key(n) for n in names),
               tuple(_name_key(n) for n in bg_names), EDGE_MIX_STEPS, tuple(_MIX_MODELS),
               tuple((n, tuple(float(v) for v in c)) for n, c in BACKDROP_EXAMPLES),
               (_NAME_BLACK_MAX_VALUE, _NAME_WHITE_MIN_VALUE, _NAME_WHITE_MAX_SAT, _NAME_BLUE_MIN_SAT,
                tuple(_NAME_BLUE_HUE)))
        hash(key)
    except Exception:          # 키를 못 만들면 계산만 합니다(잘못된 입력의 오류는 계산하는 쪽이 알립니다)
        return None
    return key


def _cached(kind, samples, names, bg_names, compute, clone):
    """compute() 의 결과를 내용 기반 키로 기억합니다. 돌려주는 값은 늘 clone(기억한 값) 꼴의 새 복사본입니다."""
    key = _midtone_cache_key(kind, samples, names, bg_names)
    if key is None:
        with _MIDTONE_CACHE_LOCK:
            _MIDTONE_CACHE_STATS["uncached"] += 1
        return compute()
    with _MIDTONE_CACHE_LOCK:
        stored = _MIDTONE_CACHE.get(key)
        if stored is not None:
            _MIDTONE_CACHE.move_to_end(key)
            _MIDTONE_CACHE_STATS["hits"] += 1
    if stored is not None:
        return clone(stored)
    value = compute()
    stored = clone(value)
    with _MIDTONE_CACHE_LOCK:
        _MIDTONE_CACHE_STATS["misses"] += 1
        _MIDTONE_CACHE[key] = stored
        _MIDTONE_CACHE.move_to_end(key)
        while len(_MIDTONE_CACHE) > _MIDTONE_CACHE_MAX:
            _MIDTONE_CACHE.popitem(last=False)
    return value


def _clone_spans(spans):
    # 원소 dict 의 값은 모두 글·정수·실수(바꿀 수 없는 값)이므로 dict 마다 얕은 복사면 충분합니다.
    return [dict(s) for s in spans]


def _midtone_spans(samples, names, bg_names):
    """_midtone_spans_compute 의 결과를 캐시를 거쳐 돌려줍니다(값은 같고, 돌려주는 목록은 늘 새 복사본)."""
    return _cached("spans", samples, names, bg_names,
                   lambda: _midtone_spans_compute(samples, names, bg_names), _clone_spans)


def _midtone_spans_compute(samples, names, bg_names):
    """(가) 표본색만으로 하는 판정. 배경 표본과 물체 범주 표본 사이의 중간색이 제삼의 범주로 가는 범위.

    배경 범주의 표본색 Bg(배경 범주가 여럿이거나 표본이 여럿이면 모두)와 배경이 아닌 범주 A 의 표본색마다
    섞은 색 c(t) = (1 - t)·Bg + t·A (t = 0~1, EDGE_MIX_STEPS 단계)를 두 모형으로 만들고 uint8 로
    반올림합니다(np.rint, 0~255 로 자름).
        'srgb'  : 저장된 sRGB 값을 그대로 섞습니다(번짐을 sRGB 값에 건 경우. tests/acceptance 의 합성과 같음).
        'linear': 선형광으로 바꿔 섞고 다시 sRGB 로 바꿉니다(렌즈·센서에서 빛이 섞이는 경우).
    그 색들로 작은 영상을 만들어 classify_by_samples(같은 samples)로 분류하므로, 사진의 픽셀과 똑같은 규칙으로
    판정됩니다. Bg 의 범주도 A 도 아닌 '배경이 아닌' 범주 B 로 가는 t 가 있으면 그 범위를 돌려줍니다.

    돌려주는 값: [{'background', 'background_sample', 'from', 'from_sample', 'to', 'model', 't_min', 't_max',
                  'n_steps'}] (t 는 A 쪽 비율. 범위 안의 t 가 모두 B 로 가는 것은 아닐 수 있어 n_steps 를 함께 둡니다)
    """
    bg_set = set(bg_names)
    objects = [n for n in names if n not in bg_set]
    if not objects or not bg_set:
        return []
    t = np.linspace(0.0, 1.0, EDGE_MIX_STEPS)
    w0, w1 = (1.0 - t)[:, None], t[:, None]
    blocks, meta = [], []
    for bg in [n for n in names if n in bg_set]:
        for i, cb in enumerate(_sample_rows(samples, bg)):
            lin_b = _srgb_to_linear(cb)
            for a in objects:
                for j, ca in enumerate(_sample_rows(samples, a)):
                    mixes = {
                        "srgb": w0 * cb + w1 * ca,
                        "linear": _linear_to_srgb(w0 * lin_b + w1 * _srgb_to_linear(ca)),
                    }
                    for model in _MIX_MODELS:
                        blocks.append(np.clip(np.rint(mixes[model]), 0, 255).astype(np.uint8))
                        meta.append((bg, i, a, j, model))
    img = np.ascontiguousarray(np.concatenate(blocks)[:, None, :])
    cat, cat_names = classify_by_samples(img, samples)
    rows = cat[:, 0].reshape(len(blocks), EDGE_MIX_STEPS)
    index = {n: k for k, n in enumerate(cat_names)}
    found = []
    for row, (bg, i, a, j, model) in zip(rows, meta):
        for b in objects:
            if b == a:
                continue
            hit = row == index[b]
            if hit.any():
                found.append({
                    "background": bg, "background_sample": i, "from": a, "from_sample": j, "to": b,
                    "model": model, "t_min": float(t[hit].min()), "t_max": float(t[hit].max()),
                    "n_steps": int(hit.sum()),
                })
    return found


def _color_name(color):
    """표본색 하나(R, G, B, 0~255 실수)를 BACKDROP_EXAMPLES 의 이름('검정', '흰색', '파랑') 가운데 하나로 부를 수
    있으면 그 이름을, 아니면 None 을 돌려줍니다.

    HSV(명도 = 최댓값/255, 채도 = (최댓값 - 최솟값)/최댓값, 색상은 도)로 이 순서로 봅니다.
        검정: 명도 < _NAME_BLACK_MAX_VALUE(0.25)
        흰색: 명도 >= _NAME_WHITE_MIN_VALUE(0.85) 이고 채도 < _NAME_WHITE_MAX_SAT(0.15)
        파랑: 채도 >= _NAME_BLUE_MIN_SAT(0.25) 이고 색상이 _NAME_BLUE_HUE(180~260도) 안
    권고에서 지금 배경과 같은 이름의 색을 예로 들지 않으려는 것입니다(독립 검증 CORE-1). 회색·녹색·자홍 등은 None.
    """
    r, g, b = (float(v) for v in np.asarray(color, dtype=np.float64).reshape(3))
    hi, lo = max(r, g, b), min(r, g, b)
    value = hi / 255.0
    if value < _NAME_BLACK_MAX_VALUE:
        return "검정"
    sat = (hi - lo) / hi if hi > 0 else 0.0
    if value >= _NAME_WHITE_MIN_VALUE and sat < _NAME_WHITE_MAX_SAT:
        return "흰색"
    if sat < _NAME_BLUE_MIN_SAT:
        return None
    span = hi - lo
    if hi == r:
        hue = (60.0 * (g - b) / span) % 360.0
    elif hi == g:
        hue = 60.0 * (b - r) / span + 120.0
    else:
        hue = 60.0 * (r - g) / span + 240.0
    return "파랑" if _NAME_BLUE_HUE[0] <= hue <= _NAME_BLUE_HUE[1] else None


def _backdrop_check(samples, names, bg_names):
    """_backdrop_check_compute 의 결과를 캐시를 거쳐 돌려줍니다(값은 같고, 돌려주는 dict 는 늘 새 복사본)."""
    return _cached("backdrop", samples, names, bg_names,
                   lambda: _backdrop_check_compute(samples, names, bg_names), copy.deepcopy)


def _backdrop_check_compute(samples, names, bg_names):
    """흐린 테두리 경고의 권고에 들 배경색 예를 고릅니다(독립 검증 CORE-1: 배경이 이미 파랑인데 '예: 파랑').

    BACKDROP_EXAMPLES 의 후보마다 배경 범주(bg_names)의 표본색을 모두 그 후보 색 하나로 바꾸고 _midtone_spans 와
    같은 판정을 다시 합니다(배경이 아닌 범주의 표본색은 그대로). 흐린 테두리 경고가 나올 범주가 하나도 없고, 지금
    배경 표본색 가운데 그 후보와 같은 이름(_color_name)으로 불리는 것이 없는 첫 후보를 예로 듭니다. 권고를 따라
    배경을 바꾼 사진에서 같은 권고가 다시 나오지 않게 하려는 것입니다. 값은 바꾸지 않습니다.

    돌려주는 값(JSON 으로 쓸 수 있는 dict. 경고의 details['backdrop_check'] 에 그대로 넣습니다):
        {'example': 예로 든 이름 또는 None,
         'candidates': [{'name', 'sample': [R, G, B], 'current_background': bool,
                         'warning_categories': [경고가 나올 범주 이름(범주 순서)]}, ...] (BACKDROP_EXAMPLES 순서),
         'definition': 판정 방법의 설명}
    """
    names = list(names)
    bg_set = set(bg_names)
    current = set()
    for bg in bg_names:
        for row in _sample_rows(samples, bg):
            name = _color_name(row)
            if name is not None:
                current.add(name)
    candidates = []
    example = None
    for name, color in BACKDROP_EXAMPLES:
        trial = {n: (color if n in bg_set else samples[n]) for n in names}
        hits = {s["to"] for s in _midtone_spans_compute(trial, names, bg_names)}    # 후보는 기억하지 않음
        entry = {
            "name": name,
            "sample": [int(v) for v in color],
            "current_background": name in current,
            "warning_categories": [n for n in names if n in hits],
        }
        candidates.append(entry)
        if example is None and not entry["current_background"] and not entry["warning_categories"]:
            example = name
    return {
        "example": example,
        "candidates": candidates,
        "definition": ("배경 범주의 표본색을 모두 후보 색 하나로 바꾸고 같은 판정(표본색끼리 섞은 색의 분류)을 다시 했을 때 "
                       "흐린 테두리 경고가 나올 범주가 warning_categories. current_background 는 지금 배경 표본색 가운데 "
                       "그 후보와 같은 이름(HSV 문턱)으로 불리는 것이 있다는 뜻. 둘 다 아닌 첫 후보를 권고의 예로 듭니다"),
    }


def _edge_band_counts(cat, labels, bg_index, targets):
    """(나) 영상에서 센 근거(보정이 아니라 크기를 알리는 것).

    배경 픽셀 = 최종 라벨이 0 이고 배경 범주로 분류된 픽셀(물체 밖의 배경과 메우지 않은 구멍. 메운 구멍과
    분리선, 뺀 물체는 넣지 않습니다). 테두리 띠 = 최종 물체의 픽셀 가운데 배경 픽셀까지의 거리(픽셀 중심
    사이 유클리드 거리)가 EDGE_BAND_PX(2 px) 이하인 픽셀. 영상 밖은 배경으로 보지 않습니다.
    targets: {범주 B 의 번호: (A 범주 번호들)}. B 마다 '물체 안 B 픽셀 수', '그 가운데 띠 안의 수',
    '띠 안이면서 A 범주 픽셀(라벨과 상관없이)에서도 EDGE_BAND_PX 안인 수'(예전 근거, details 의
    'category_px_in_band_near_from')를 셉니다. 줄 묶음으로 셉니다(큰 영상에서 임시 배열이 커지지 않게).
    이 사진의 근거(EDGE_EVIDENCE_KEY, 배경과 A 사이에 얇게 낀 B)는 띠 안 B 픽셀이 있는 물체마다 _between_counts 로
    셉니다(독립 검증 VI-01, 독립 확인 VR-01·VR-02).

    돌려주는 값: {'by_category': {B: (물체 안, 띠 안, 띠 안이면서 A 가까이)},
                 'between_by_category': {B: 배경과 A 사이에 얇게 낀 B 픽셀 수(EDGE_BETWEEN_DEFINITION)},
                 'object_px': 물체 픽셀 수, 'object_band_px': 띠 안의 물체 픽셀 수}
    """
    r = int(math.floor(EDGE_BAND_PX))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    kernel = ((yy * yy + xx * xx) <= EDGE_BAND_PX * EDGE_BAND_PX).astype(np.uint8)

    def in_set(chunk, values):
        # 범주 번호 비교(표 찾기 cat[...] 보다 임시 메모리가 작고 빠릅니다)
        out = chunk == values[0]
        for v in values[1:]:
            out |= chunk == v
        return out

    def grow(hit, a, b, lo):
        grown = cv2.dilate(np.ascontiguousarray(hit).view(np.uint8), kernel,
                           borderType=cv2.BORDER_CONSTANT, borderValue=0)
        return grown[a - lo:a - lo + (b - a)].view(bool)

    bg_values = list(bg_index)
    height, width = labels.shape
    step = _rows_per_chunk(width)
    by_cat = {k: [0, 0, 0] for k in targets}
    with_band = {k: set() for k in targets}         # 띠 안 B 픽셀이 있는 물체 번호(근거를 셀 물체)
    n_obj = n_band = 0
    for a in range(0, height, step):
        b = min(a + step, height)
        lo, hi = max(0, a - r), min(height, b + r)
        bg = in_set(cat[lo:hi], bg_values)
        bg &= labels[lo:hi] == 0
        obj = labels[a:b] > 0
        band = obj & grow(bg, a, b, lo)
        n_obj += int(np.count_nonzero(obj))
        n_band += int(np.count_nonzero(band))
        c = cat[a:b]
        near_from = {}
        for k, group in targets.items():
            is_k = c == k
            k_band = is_k & band
            n_k_band = int(np.count_nonzero(k_band))
            by_cat[k][0] += int(np.count_nonzero(is_k & obj))
            by_cat[k][1] += n_k_band
            if n_k_band:
                with_band[k].update(int(v) for v in np.unique(labels[a:b][k_band]))
                if group not in near_from:
                    near_from[group] = grow(in_set(cat[lo:hi], list(group)), a, b, lo)
                by_cat[k][2] += int(np.count_nonzero(k_band & near_from[group]))
    between = _between_counts(cat, labels, bg_values, targets, with_band, kernel)
    return {"by_category": {k: tuple(v) for k, v in by_cat.items()}, "between_by_category": between,
            "object_px": n_obj, "object_band_px": n_band}


def _in_set(values_img, values):
    """values_img 의 값이 values 가운데 하나인 bool 영상(범주 번호 비교. np.isin 과 같고 임시 메모리가 작음)."""
    values = list(values)
    out = values_img == values[0]
    for v in values[1:]:
        out |= values_img == v
    return out


def _between_counts(cat, labels, bg_values, targets, with_band, kernel):
    """이 사진의 근거(EDGE_EVIDENCE_KEY): 범주 B 마다 배경과 A 사이에 얇게 낀 B 픽셀 수(EDGE_BETWEEN_DEFINITION).

    with_band: {B: 띠 안 B 픽셀이 있는 물체 번호들}. 그 물체마다 경계 상자(배경 띠를 보려고 둘레 + kernel 반지름 + 1)
    안에서 셉니다.
        띠      = 그 물체 픽셀 가운데 배경 픽셀(라벨 0 이고 배경 범주)까지의 거리가 EDGE_BAND_PX 이하(kernel 로 넓힘.
                  _edge_band_counts 의 띠와 같음. 영상 밖은 배경으로 보지 않음).
        안쪽 반지름 R = 그 물체 픽셀에서 물체 밖(영상 밖 포함)의 가장 가까운 픽셀까지 거리의 최댓값.
        근거 픽셀 = 띠 안의 B 픽셀 가운데 같은 물체의 A 픽셀(targets[B] 범주)까지의 거리 d 가
                  max(EDGE_BAND_PX, min(EDGE_BETWEEN_RATIO × R, EDGE_BETWEEN_MAX_PX)) 이하인 것.
    거리는 픽셀 중심 사이 유클리드 거리(cv2.distanceTransform, DIST_MASK_PRECISE)이고, 제곱한 정수로 비교합니다
    (d² ≤ max(EDGE_BAND_PX², min(EDGE_BETWEEN_RATIO² × R², EDGE_BETWEEN_MAX_PX²)). 비율 0.25, 2 px, 10 px 에서는
    부동소수 반올림 없이 정확합니다).
    A 를 같은 물체로 묶는 것은 좁은 틈 건너 이웃 물체의 A 를 근거로 세지 않으려는 것입니다.
    메모리와 시간(독립 확인 VR-02): 경계 상자 전체의 배열을 만들지 않습니다. 경계 상자를 줄 묶음(_rows_per_chunk)으로
    나누고, 묶음마다 위아래로 필요한 줄(띠는 kernel 반지름, A 까지의 거리는 ceil(√상한²) + 1)만 더 붙여 셉니다.
    R 은 상한을 넘는지만 알면 되므로 _inner_radius_sq 가 R ≥ EDGE_BETWEEN_MAX_PX / EDGE_BETWEEN_RATIO(40 px)인 줄
    묶음을 찾으면 멈춥니다. A 까지의 거리는 _count_near 가 B 픽셀 둘레만 봅니다. 센 수는 경계 상자 전체에서 한 번에
    센 것과 같습니다(tests/unit/test_pipeline_midtone_between_cap.py).
    돌려주는 값: {B: 수}
    """
    out = {k: 0 for k in targets}
    wanted = sorted(set().union(*with_band.values())) if with_band else []
    if not wanted:
        return out
    rr = kernel.shape[0] // 2
    pad = rr + 1
    height, width = labels.shape
    slices = ndimage.find_objects(labels, max_label=int(wanted[-1]))
    band_sq = EDGE_BAND_PX * EDGE_BAND_PX
    ratio_sq = EDGE_BETWEEN_RATIO * EDGE_BETWEEN_RATIO
    cap_sq = float(EDGE_BETWEEN_MAX_PX) * float(EDGE_BETWEEN_MAX_PX)
    for lab_id in wanted:
        sl = slices[lab_id - 1]
        if sl is None:
            continue
        ks = [k for k in targets if lab_id in with_band[k]]
        y0, y1 = max(0, sl[0].start - pad), min(height, sl[0].stop + pad)
        x0, x1 = max(0, sl[1].start - pad), min(width, sl[1].stop + pad)
        r_sq = _inner_radius_sq(labels, lab_id, (y0, y1, x0, x1), cap_sq / ratio_sq)
        limit_sq = max(band_sq, min(ratio_sq * r_sq, cap_sq))
        margin = max(rr, int(math.ceil(math.sqrt(limit_sq))) + 1)
        step = max(2 * margin, _rows_per_chunk(x1 - x0))
        for a in range(y0, y1, step):
            b = min(a + step, y1)
            lo, hi = max(y0, a - margin), min(y1, b + margin)
            core = slice(a - lo, b - lo)
            lab = labels[lo:hi, x0:x1]
            own = lab == lab_id
            if not own[core].any():
                continue
            c = cat[lo:hi, x0:x1]
            band = _in_set(c, bg_values)
            band &= lab == 0
            band = cv2.dilate(band.view(np.uint8), kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0).view(bool)
            band &= own
            for k in ks:
                hits = np.zeros_like(own)               # 이 묶음의 줄(core)에 있는 띠 안 B 만
                np.equal(c[core], k, out=hits[core])
                hits[core] &= band[core]
                if not hits.any():
                    continue
                from_px = _in_set(c, targets[k])
                from_px &= own
                if from_px.any():
                    out[k] += _count_near(from_px, hits, limit_sq)
                del hits, from_px
            del band, own
    return out


def _inner_radius_sq(labels, lab_id, box, stop_sq):
    """물체 lab_id 의 안쪽 반지름 R 의 제곱(rint(R²)). R² ≥ stop_sq 인 것을 알면 거기서 멈추고 그때까지 본 값을
    돌려줍니다(stop_sq 이상. _between_counts 는 그 값이면 상한을 EDGE_BETWEEN_MAX_PX 로 둡니다).

    box = (y0, y1, x0, x1): 물체의 경계 상자에 둘레 여유를 더한 것(영상 끝에 닿은 쪽을 빼면 물체 밖 픽셀이 둘러쌈).
    줄 묶음마다 위아래로 m = ceil(√stop_sq) + 1 줄을 더 붙여 거리 변환을 하고, 묶음의 줄(붙인 줄 말고)에서만 최댓값을
    봅니다. 묶음 안 픽셀의 참 거리가 m 이하이면 가장 가까운 물체 밖 픽셀이 붙인 줄 안에 있어 값이 정확하고, m 보다
    크면 붙인 줄 안에서 잰 값도 m 보다 큽니다(물체 밖 픽셀 일부만 보고 잰 거리는 참 거리보다 작지 않음). 그래서
    R ≤ m 이면 경계 상자 전체에서 잰 값과 같고, R > m 이면 stop_sq 보다 큰 값을 돌려줍니다.
    영상 끝에 닿은 쪽(영상 밖은 물체 밖)에만 0 한 줄을 덧댑니다(cv2.distanceTransform 은 영상 밖을 0 으로 보지 않음).
    """
    y0, y1, x0, x1 = box
    height, width = labels.shape
    m = int(math.ceil(math.sqrt(stop_sq))) + 1
    step = max(2 * m, _rows_per_chunk(x1 - x0))
    left, right = int(x0 == 0), int(x1 == width)
    best_sq = 0.0
    for a in range(y0, y1, step):
        b = min(a + step, y1)
        lo, hi = max(y0, a - m), min(y1, b + m)
        own = labels[lo:hi, x0:x1] == lab_id
        if not own[a - lo:b - lo].any():
            continue
        top, bottom = int(lo == 0), int(hi == height)
        src = np.pad(own, ((top, bottom), (left, right))) if (top or bottom or left or right) else own
        d = cv2.distanceTransform(src.view(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        v = float(d[top + a - lo:top + b - lo, left:left + (x1 - x0)].max())
        del d, src, own
        best_sq = max(best_sq, float(np.rint(v * v)))
        if best_sq >= stop_sq:
            break
    return best_sq


def _count_near(from_px, hits, limit_sq):
    """hits 픽셀 가운데 from_px 픽셀까지의 거리 d(픽셀 중심 사이 유클리드 거리)가 d² ≤ limit_sq 인 수.

    m = ceil(√limit_sq) + 1. hits 가 있는 줄의 범위를 줄 묶음(묶음 높이는 2m 와 _rows_per_chunk 가운데 큰 것)으로
    나누고, 묶음마다 hits 가 있는 칸을 좌우로 m 칸씩 넓힌 구간(겹치면 하나로 합침)만 위아래로 m 줄을 더 붙여 거리
    변환을 합니다(큰 물체에서 B 픽셀이 테두리에만 있을 때 물체 안쪽을 보지 않게. 독립 확인 VR-02). 거리가 √limit_sq
    이하인 from_px 픽셀은 언제나 그 안에 있고, 더 먼 픽셀은 잘린 영상에서도 멀게 나오므로(from_px 일부만 보고 잰
    거리는 참 거리보다 작지 않음) 센 수는 전체 영상에서 거리 변환을 한 것과 같습니다. 구간은 서로 겹치지 않아
    hits 픽셀 하나는 한 번만 셉니다.
    """
    rows = np.flatnonzero(hits.any(axis=1))
    if rows.size == 0:
        return 0
    height, width = hits.shape
    m = int(math.ceil(math.sqrt(limit_sq))) + 1
    y0, y1 = int(rows[0]), int(rows[-1]) + 1
    step = max(2 * m, _rows_per_chunk(width))
    n = 0
    for a in range(y0, y1, step):
        b = min(a + step, y1)
        cols = np.flatnonzero(hits[a:b].any(axis=0))
        if cols.size == 0:
            continue
        lo, hi = max(0, a - m), min(height, b + m)
        cut = np.flatnonzero(np.diff(cols) > 2 * m)
        firsts = np.concatenate((cols[:1], cols[cut + 1]))
        lasts = np.concatenate((cols[cut], cols[-1:]))
        for first, last in zip(firsts.tolist(), lasts.tolist()):
            c0, c1 = max(0, first - m), min(width, last + 1 + m)
            near = from_px[lo:hi, c0:c1]
            if not near.any():
                continue
            d = cv2.distanceTransform(np.ascontiguousarray(~near).view(np.uint8), cv2.DIST_L2,
                                      cv2.DIST_MASK_PRECISE)
            d_sq = np.rint(d[a - lo:b - lo][hits[a:b, c0:c1]].astype(np.float64) ** 2)
            n += int(np.count_nonzero(d_sq <= limit_sq))
    return n


def _quote(name):
    return "'%s'" % (name,)


def _ro(name):
    """이름 뒤에 붙일 조사 '로'/'으로'. 끝 글자가 한글이 아니면 '(으)로' 입니다."""
    text = str(name)
    code = ord(text[-1]) - 0xAC00 if text else -1
    if not 0 <= code < 11172:
        return "(으)로"
    final = code % 28
    return "로" if final in (0, 8) else "으로"           # 받침 없음 또는 ㄹ 받침


def _reduce_spans(mine, names):
    """범주 B 하나의 (가) 결과(표본 짝마다 하나)를 (배경 범주, 배경 표본, A, 모형) 묶음마다 하나로 줄입니다.

    묶음마다 섞는 비의 최소·최대(t_min, t_max)와, 그 묶음에서 B 로 가는 A 표본의 수(n_from_samples), 표본 하나의
    가장 많은 단계 수(n_steps_max)를 남깁니다. 순서는 범주 순서(names) → 배경 표본 번호 → A → 모형('srgb',
    'linear')입니다. 앞에서부터 EDGE_SPANS_LIMIT 개만 돌려줍니다.
    돌려주는 값: (줄인 목록, 자르기 전 묶음 수)
    """
    groups = {}
    for s in mine:
        key = (s["background"], s["background_sample"], s["from"], s["model"])
        g = groups.get(key)
        if g is None:
            groups[key] = {
                "background": s["background"], "background_sample": s["background_sample"], "from": s["from"],
                "to": s["to"], "model": s["model"], "t_min": s["t_min"], "t_max": s["t_max"],
                "n_from_samples": 1, "n_steps_max": s["n_steps"],
            }
        else:
            g["t_min"] = min(g["t_min"], s["t_min"])
            g["t_max"] = max(g["t_max"], s["t_max"])
            g["n_from_samples"] += 1
            g["n_steps_max"] = max(g["n_steps_max"], s["n_steps"])
    rank = {n: i for i, n in enumerate(names)}
    order = sorted(groups, key=lambda k: (rank[k[0]], k[1], rank[k[2]], _MIX_MODELS.index(k[3])))
    return [groups[k] for k in order[:EDGE_SPANS_LIMIT]], len(order)


def _midtone_banner(b, names=None):
    """edge_midtone_category 의 banner. 범주 이름을 넣고, 길면 앞부분 + '…' 로 줄여 BANNER_MAX_CHARS 자에 맞춥니다.

    이름 뒤 조사를 이름에 따라 바꾸지 않도록 "'이름' 범주로" 꼴로 씁니다(줄인 이름에도 같은 꼴).
    이름이 비게 되면 '범주 N' 으로 씁니다(_shown_name. names 를 주면 N 은 그 안의 자리 + 1).
    """
    template = "흐린 테두리가 '%s' 범주로 잡힐 수 있습니다"
    budget = BANNER_MAX_CHARS - len(template % "")
    return template % _shorten(_shown_name(b, names), budget)


def _background_phrase(bg, froms, names=None):
    """'배경과 '배유'·'겨'' 처럼 배경 범주 하나와 A 범주들을 잇는 말. 배경 범주 이름이 '배경' 이 아니면 괄호로 적습니다."""
    head = "배경" if bg == "배경" else "배경(%s)" % _quote(_shown_name(bg, names))
    return "%s과 %s" % (head, "·".join(_quote(_shown_name(a, names)) for a in froms))


def _edge_midtone_warnings(spans, band, names, backdrop=None):
    """(가)의 결과를 범주 B 마다 경고 하나로 묶습니다((배경 범주, A) 짝은 details['pairs'] 와 문구에 적습니다).

    한 문장에 한 뜻(DESIGN 7장)으로 씁니다. message 는 세 문장입니다.
        (1) 분류 사실 : "배경과 'A' 사이의 중간색이 'B'로 분류됩니다."
        (2) 면적 영향 : "테두리가 흐리면 'B' 면적이 실제보다 커질 수 있습니다."
        (3) 이 사진의 근거: "이 사진에서는 물체 안 'B' 픽셀 n개 가운데 m개(p %)가 배경에서 2 px 안의 테두리에 있습니다."
                        (물체 안에 B 픽셀이 없으면 "이 사진의 물체 안에는 'B' 픽셀이 없습니다.",
                         B 픽셀은 있지만 근거가 0 이면
                         "이 사진에서는 배경과 'A' 사이의 테두리에 얇게 낀 'B' 픽셀이 없습니다."
                         '배경과 'A'' 부분은 (1) 과 같은 말입니다. '얇게'는 근거의 거리 상한(EDGE_BETWEEN_DEFINITION)을
                         넘는 두꺼운 층은 근거로 세지 않는다는 뜻입니다(독립 확인 VR-01).)
    근거(사용자 결정 V-D1-01) = details[EDGE_EVIDENCE_KEY]('category_px_between_background_and_from', 배경과 A 사이에 얇게
    낀 B 픽셀 수, band['between_by_category']. 정의는 EDGE_BETWEEN_DEFINITION: 띠 안 B 가운데 같은 물체의 A 까지
    max(2 px, min(0.25 × 물체 안쪽 반지름, 10 px)) 이하. 독립 검증 VI-01 로 'A 까지도 2 px 안'(예전 키
    'category_px_in_band_near_from', 값은 그대로 남김)에서 바꿨고(번짐 고리가 4 px 보다 두꺼우면 예전 정의로는 근거가
    0 이 되었음), 독립 확인 VR-01 로 10 px 상한(EDGE_BETWEEN_MAX_PX)을 더했습니다(큰 물체에서 두꺼운 진짜 층을 세지 않게).
    근거가 1 이상이면 level 'warning' 과 banner(_midtone_banner)입니다. 근거가 0 이면 표본색 구성만으로 걸린 것이라
    level 'info', banner '' 입니다(QA 그림의 주의 줄에 넣지 않고 화면에서만 '알림'으로 보임). message 의 (1)(2)와
    details 는 근거와 상관없이 같은 규칙입니다.
    섞는 비의 범위와 'A 가까이' 수는 details 에만 둡니다. advice 는 _midtone_advice 가 정하고, 끝 문장은 언제나
    '값은 보정하지 않았습니다.'(사용자 결정 D1)입니다. 근거가 있으면 backdrop(_backdrop_check 의 결과)에 따라 셋 가운데
    하나입니다(독립 검증 CORE-1, CORE-3).
        예가 있으면(두 문장)      : "배경을 'B'·'A' 모두와 다른 색(예: <예>)으로 바꿔 찍으면 줄어듭니다.
                                     값은 보정하지 않았습니다."
        예가 없고 바꿔도 경고가 나오는 후보가 있으면(세 문장):
                                     "이 표본색 조합은 <후보>·... 배경에서도 흐린 테두리 경고가 나옵니다.
                                     QA 그림에서 테두리에 잡힌 'B' 픽셀을 확인해 주십시오. 값은 보정하지 않았습니다."
        그 밖(backdrop 이 None 이거나 후보가 모두 지금 배경과 같은 이름. 두 문장):
                                     "배경을 'B'·'A' 모두와 다른 색으로 바꿔 찍으면 줄어듭니다. 값은 보정하지 않았습니다."
    근거가 0 이면 backdrop 과 상관없이 한 가지입니다(세 문장. 독립 확인 VI-06·VE-02: 테두리가 흐린 사진에서 볼 곳 →
    두꺼운 층은 근거로 세지 않음 → 보정하지 않음):
                                     "테두리가 흐린 사진이면 QA 그림에서 테두리에 잡힌 'B' 픽셀을 확인해 주십시오.
                                     두껍게 낀 'B' 층은 이 판정의 근거로 세지 않습니다. 값은 보정하지 않았습니다."
    글에 넣는 범주 이름은 _shown_name 으로 바꿉니다(비게 되면 '범주 N'). details 에는 원래 이름을 둡니다.
    backdrop 은 details['backdrop_check'] 에 그대로 넣습니다(None 이면 넣지 않습니다).
    """
    names = list(names)
    out = []
    for b in names:
        mine = [s for s in spans if s["to"] == b]
        if not mine:
            continue
        grouped = {}
        for s in mine:
            grouped.setdefault((s["background"], s["from"]), []).append(s)
        pair_info = []
        for (bg, a), items in grouped.items():
            t_min = min(s["t_min"] for s in items)
            t_max = max(s["t_max"] for s in items)
            by_model = {}
            for m in _MIX_MODELS:
                got = [s for s in items if s["model"] == m]
                by_model[m] = ([min(s["t_min"] for s in got), max(s["t_max"] for s in got)] if got else None)
            pair_info.append({"background": bg, "from": a, "t_min": t_min, "t_max": t_max, "by_model": by_model})
        k = names.index(b)
        froms = []
        by_bg = {}
        for p in pair_info:
            if p["from"] not in froms:
                froms.append(p["from"])
            by_bg.setdefault(p["background"], [])
            if p["from"] not in by_bg[p["background"]]:
                by_bg[p["background"]].append(p["from"])
        n_in, n_near, n_between = band["by_category"].get(k, (0, 0, 0))
        n_evidence = int(band.get("between_by_category", {}).get(k, 0))     # details[EDGE_EVIDENCE_KEY]
        pct = 100.0 * n_near / n_in if n_in else None
        shown_b = _shown_name(b, names)
        qb = _quote(shown_b)
        pairs_text = ", ".join(_background_phrase(bg, a, names) for bg, a in by_bg.items())
        has_evidence = n_evidence > 0          # details[EDGE_EVIDENCE_KEY] > 0 (V-D1-01, VI-01)
        if not n_in:
            evidence = "이 사진의 물체 안에는 %s 픽셀이 없습니다." % (qb,)
        elif has_evidence:
            evidence = ("이 사진에서는 물체 안 %s 픽셀 %d개 가운데 %d개(%.1f %%)가 배경에서 %g px 안의 테두리에 있습니다."
                        % (qb, n_in, n_near, pct, EDGE_BAND_PX))
        else:
            evidence = "이 사진에서는 %s 사이의 테두리에 얇게 낀 %s 픽셀이 없습니다." % (pairs_text, qb)
        fact = "%s 사이의 중간색이 %s%s 분류됩니다." % (pairs_text, qb, _ro(shown_b))
        effect = "테두리가 흐리면 %s 면적이 실제보다 커질 수 있습니다." % (qb,)
        message = " ".join((fact, effect, evidence))
        advice = _midtone_advice(b, froms, backdrop, names=names, has_evidence=has_evidence)
        spans_kept, spans_total = _reduce_spans(mine, names)
        n_obj, n_obj_band = band["object_px"], band["object_band_px"]
        out.append({
            "code": "edge_midtone_category",
            "level": "warning" if has_evidence else "info",
            "message": message,
            "advice": advice,
            "banner": _midtone_banner(b, names) if has_evidence else "",
            "details": {
                "category": b,
                "category_index": k,
                "pairs": pair_info,
                "spans": spans_kept,
                "spans_total": spans_total,
                "spans_sample_pairs": len(mine),
                "spans_limit": EDGE_SPANS_LIMIT,
                "spans_definition": ("(배경 범주, 배경 표본 번호, from 범주, 모형) 묶음마다 from 범주의 표본들을 합친 "
                                     "섞는 비의 최소·최대. 앞에서부터 spans_limit 개만 남김. spans_sample_pairs 는 "
                                     "합치기 전 (배경 표본, from 표본, 모형) 짝의 수"),
                "mix_steps": EDGE_MIX_STEPS,
                "mix_models": dict(_MIX_MODEL_TEXT),
                "band_px": EDGE_BAND_PX,
                "category_px_in_objects": n_in,
                "category_px_in_band": n_near,
                "category_band_share_pct": pct,
                "category_px_in_band_near_from": n_between,
                EDGE_EVIDENCE_KEY: n_evidence,
                "between_definition": EDGE_BETWEEN_DEFINITION,
                "object_px": n_obj,
                "object_px_in_band": n_obj_band,
                "object_band_share_pct": 100.0 * n_obj_band / n_obj if n_obj else None,
                "band_definition": ("최종 물체의 픽셀 가운데, 라벨이 0 이고 배경 범주로 분류된 픽셀까지의 거리(픽셀 중심 "
                                    "사이 유클리드 거리)가 %g px 이하인 픽셀. 'near_from' 은 그 가운데 'from' 범주 "
                                    "픽셀까지의 거리도 %g px 이하인 것" % (EDGE_BAND_PX, EDGE_BAND_PX)),
            },
        })
        if backdrop is not None:
            out[-1]["details"]["backdrop_check"] = copy.deepcopy(backdrop)
    return out


def _midtone_advice(b, froms, backdrop, names=None, has_evidence=True):
    """edge_midtone_category 의 advice(두세 문장). 고르는 규칙은 _edge_midtone_warnings 의 설명에 있습니다.

    names(범주 이름 목록)를 주면 비게 되는 이름을 '범주 N' 으로 적을 때 N 을 그 안의 자리 + 1 로 씁니다(_shown_name).
    has_evidence: 이 사진의 근거(details[EDGE_EVIDENCE_KEY])가 1 이상인지. 거짓이면(level 'info', banner '') backdrop 과
    상관없이 '테두리가 흐린 사진에서 볼 곳 → 두꺼운 층은 근거로 세지 않음 → 보정하지 않음' 세 문장을 씁니다(독립 확인
    VI-06. 예전에는 '경고가 나옵니다 … QA 그림에서 확인해 주십시오'로 QA 그림에 없는 것을 보라고 했음. 독립 확인
    VE-02: 번짐이 근거 상한보다 넓으면 근거가 0 이어도 거짓 면적이 클 수 있으므로 '확인할 것이 없다'고 단정하지 않음).
    참(기본값)이면 예전 세 갈래 그대로입니다.
    """
    done = " 값은 보정하지 않았습니다."
    if not has_evidence:
        shown = _quote(_shown_name(b, names))
        return ("테두리가 흐린 사진이면 QA 그림에서 테두리에 잡힌 %s 픽셀을 확인해 주십시오. "
                "두껍게 낀 %s 층은 이 판정의 근거로 세지 않습니다.%s" % (shown, shown, done))
    qnames = "·".join(_quote(_shown_name(n, names)) for n in [b] + list(froms))
    example = backdrop.get("example") if backdrop else None
    if example is not None:
        return "배경을 %s 모두와 다른 색(예: %s)으로 바꿔 찍으면 줄어듭니다.%s" % (qnames, example, done)
    failing = [c["name"] for c in (backdrop or {}).get("candidates", []) if c["warning_categories"]]
    if failing:
        return ("이 표본색 조합은 %s 배경에서도 흐린 테두리 경고가 나옵니다. QA 그림에서 테두리에 잡힌 %s 픽셀을 "
                "확인해 주십시오.%s" % ("·".join(failing), _quote(_shown_name(b, names)), done))
    return "배경을 %s 모두와 다른 색으로 바꿔 찍으면 줄어듭니다.%s" % (qnames, done)


def _no_scale_warning():
    """축척이 없을 때의 경고. message 는 무엇이 그런지, advice 는 할 일(DESIGN 7장의 '어떻게 하면 되는지')입니다.

    advice 는 화면·도구 어디서나 쓰이므로 특정 화면 자리(도구 막대 등)의 이름을 넣지 않습니다.
    banner 는 NO_SCALE_BANNER 그대로입니다.
    """
    return {
        "code": "no_scale",
        "level": "info",
        "message": "축척이 없어 길이·면적을 px 단위로 냈습니다.",
        "advice": "mm 단위로 내려면 사진의 dpi를 입력하거나 자로 축척을 정해 주십시오.",
        "banner": NO_SCALE_BANNER,
        "details": {},
    }


# ---------------------------------------------------------------------------
# Phase 9 실제 스캔 경고 (1)~(4)(문턱과 근거는 이 파일 앞쪽 'Phase 9' 상수 묶음, docs/SPEC.md 5.5)
# ---------------------------------------------------------------------------

def _min_area_text(min_used):
    """분석 조건의 min_area_used 로 '0.08961 mm²(12.5 px)'(300 dpi 의 기본값) 나 '50 px' 꼴의 글을 만듭니다(꺼져 있으면 None)."""
    px = min_used.get("px_equivalent")
    if px is None or px <= 0:
        return None
    if min_used.get("unit") == "mm2":
        return "%s mm²(%s px)" % (_num(min_used["value"]), _num(px))
    return "%s px" % _num(px)


MANY_SMALL_DEFINITION = (
    "기준 넓이 = 남은 물체를 넓이(픽셀 수) 순으로 늘어놓은 %d번째 물체의 넓이. 작은 물체 = 넓이가 기준 넓이 × %g "
    "보다 작은 물체. 작은 물체가 %d개 이상이고 남은 물체의 %g 이상이면 냄"
    % (MANY_SMALL_REF_RANK, MANY_SMALL_RATIO, MANY_SMALL_MIN_COUNT, MANY_SMALL_SHARE))


MIN_AREA_SUGGEST_DEFINITION = (
    "제안 최소 면적 = %g × %d번째로 큰 물체 넓이(기준 넓이)를 유효숫자 %d자리로 내린 값. 축척이 있으면 mm² 에서 내리고 그 값을 "
    "이 사진의 px 로 바꿔 함께 적음. 축척이 없으면 px 에서 내림. 기준 넓이의 %g배 이상인 물체는 이 값으로 다시 분석해도 남음"
    % (MIN_AREA_SUGGEST_RATIO, MANY_SMALL_REF_RANK, MIN_AREA_SUGGEST_DIGITS, MIN_AREA_SUGGEST_RATIO))


def floor_significant(value, digits=MIN_AREA_SUGGEST_DIGITS):
    """value(0 이상)를 유효숫자 digits 자리로 내립니다. 예: 1.3456 → 1.3, 0.08961 → 0.089, 24.7 → 24, 123 → 120.
    0 이하이면 0.0. 1 이상의 자리에서 내리면 int, 소수 자리에서 내리면 float 를 돌려줍니다(10 의 거듭제곱으로 나눠 만든
    값이라 2.4 같은 값이 2.4000000000000004 가 되지 않습니다)."""
    v = float(value)
    if not math.isfinite(v):
        raise ValueError("유한한 수여야 합니다. 받은 값: %r" % (value,))
    if v <= 0.0:
        return 0.0
    e = math.floor(math.log10(v)) - (digits - 1)
    m = math.floor(round(v / 10.0 ** e, 9)) if e < 0 else math.floor(round(v / 10 ** e, 9))
    if m >= 10 ** digits:                      # log10 의 마지막 자리 때문에 자리가 하나 밀린 경우
        m, e = m // 10, e + 1
    elif m < 10 ** (digits - 1):
        m, e = math.floor(round(v / 10.0 ** (e - 1), 9)), e - 1
    return m * 10 ** e if e >= 0 else m / 10 ** (-e)


def suggested_min_area(reference_area_px, mm_per_px=None):
    """최소 면적 제안 값(Phase 11 결정 P11-E, 규칙 R1). reference_area_px 는 many_small_objects 의 기준 넓이
    (details['reference_area_px'], 넓이 순 MANY_SMALL_REF_RANK 번째 물체의 픽셀 수)입니다.
    돌려주는 값: {'px': 이 사진의 px 문턱(float 또는 int), 'mm2': mm² 값 또는 None(축척 없음)}."""
    scale = _check_scale(mm_per_px)
    raw_px = MIN_AREA_SUGGEST_RATIO * float(reference_area_px)
    if scale is None:
        return {"px": floor_significant(raw_px), "mm2": None}
    mm2 = floor_significant((raw_px * scale) * scale)
    return {"px": mm2 / (scale * scale), "mm2": mm2}


def min_area_suggestion_record(details):
    """제안 단추로 최소 면적을 정했을 때 분석 조건에 남길 키(P11-H). details 는 many_small_objects 경고의 details 입니다.
    돌려주는 값: 새 dict {'min_area_origin': MIN_AREA_ORIGIN_SUGGESTED, 'reference_rank', 'reference_area_px',
    'suggested_min_area_px', 'suggested_min_area_mm2'}."""
    if not isinstance(details, dict) or "suggested_min_area_px" not in details:
        raise ValueError("many_small_objects 경고의 details(제안 값이 든 것)를 주십시오.")
    return {"min_area_origin": MIN_AREA_ORIGIN_SUGGESTED, "reference_rank": int(details["reference_rank"]),
            "reference_area_px": int(details["reference_area_px"]),
            "suggested_min_area_px": details["suggested_min_area_px"],
            "suggested_min_area_mm2": details["suggested_min_area_mm2"]}


def _many_small_warning(objects, min_used, scale=None):
    """(1) 물체가 아주 많고 대부분이 작을 때의 경고. 조건이 맞지 않으면 None. 값은 바꾸지 않습니다.

    message 는 (1) 몇 개가 작은지 (2) 무엇일 수 있는지 두 문장, advice 는 (1) 지금 최소 면적 (2) 할 일 (3) 값을
    어떻게 두었는지 세 문장입니다. 축척이 없으면 최소 면적을 px 로만 적습니다. Phase 11(P11-E)부터 details 에 최소 면적
    제안 값(suggested_min_area_px·suggested_min_area_mm2, suggested_min_area 참고)을 더합니다. 글은 그대로입니다(제안 값
    문장과 단추는 화면이 알림 안에만 붙입니다).
    """
    areas = np.array([o["area_px"] for o in objects], dtype=np.int64)
    n = int(areas.size)
    if n < MANY_SMALL_REF_RANK:
        return None
    ref = int(np.sort(areas)[::-1][MANY_SMALL_REF_RANK - 1])
    limit = ref * MANY_SMALL_RATIO
    n_small = int(np.count_nonzero(areas < limit))
    if n_small < MANY_SMALL_MIN_COUNT or n_small < MANY_SMALL_SHARE * n:
        return None
    share = n_small / n
    suggested = suggested_min_area(ref, scale)
    current = _min_area_text(min_used)
    if current is None:
        advice = ("지금은 최소 면적을 쓰지 않습니다. 최소 면적을 정해 작은 물체를 빼 보십시오. "
                  "값은 보정하지 않았습니다.")
    else:
        advice = ("지금 최소 면적은 %s입니다. 최소 면적을 올려 보십시오. 값은 보정하지 않았습니다." % current)
    return {
        "code": "many_small_objects",
        "level": "warning",
        "message": ("물체 %d개 가운데 %d개(%.0f %%)는 넓이가 %d번째로 큰 물체의 %s보다 작습니다. "
                    "먼지나 얼룩이 물체로 잡혔을 수 있습니다."
                    % (n, n_small, 100.0 * share, MANY_SMALL_REF_RANK, "10분의 1" if MANY_SMALL_RATIO == 0.1
                       else "%g배" % MANY_SMALL_RATIO)),
        "advice": advice,
        "banner": "작은 물체가 많습니다: 최소 면적을 올려 보십시오",
        "details": {
            "n_objects": n,
            "n_small": n_small,
            "small_share": float(share),
            "reference_rank": MANY_SMALL_REF_RANK,
            "reference_area_px": ref,
            "small_ratio": MANY_SMALL_RATIO,
            "small_limit_px": float(limit),
            "min_count": MANY_SMALL_MIN_COUNT,
            "min_share": MANY_SMALL_SHARE,
            "min_area_used": dict(min_used),
            "definition": MANY_SMALL_DEFINITION,
            "suggested_min_area_px": suggested["px"],
            "suggested_min_area_mm2": suggested["mm2"],
            "suggested_min_area_definition": MIN_AREA_SUGGEST_DEFINITION,
        },
    }


OBJECT_MARK_REFERENCE_DEFINITION = (
    "기준 물체: 결과 물체 가운데 넓이(픽셀 수, 메운 구멍 포함)가 %d번째로 큰 물체 넓이의 %g배 이상인 물체"
    "(many_small_objects 의 '작은 물체'가 아닌 것). 중앙값은 기준 물체로 세고 표시도 기준 물체에만 붙임. "
    "결과 물체가 %d개 이상이고 기준 물체의 충실도 중앙값이 %g 이상일 때만 셈. 레시피 %s 에서만 냄"
    % (MANY_SMALL_REF_RANK, MANY_SMALL_RATIO, OBJECT_MARK_MIN_COUNT, OBJECT_MARK_MIN_MEDIAN_SOLIDITY,
       "·".join(OBJECT_MARK_RECIPES)))
ODD_SHAPE_DEFINITION = (
    "충실도(Solidity, ImageJ 정의) < %g 또는 넓이(픽셀 수, 메운 구멍 포함) > %g × 기준 물체 넓이 중앙값"
    % (ODD_SHAPE_SOLIDITY, ODD_SHAPE_AREA_RATIO))
SHORT_PIECE_DEFINITION = (
    "최대 지름(Feret, ImageJ 정의) < %g × 기준 물체 Feret 중앙값. 싸라기 정의(완전한 낟알 평균 길이의 3/4 미만, "
    "Codex Standard for Rice CXS 198-1995 부속서)의 '완전한 낟알 평균 길이'를 Feret 중앙값으로 근사함"
    % SHORT_PIECE_FERET_RATIO)


def _object_marks(objects, rows, recipe):
    """Phase 10(P10-1) 물체 표시 'odd_shape'·'short_piece' 를 셉니다. 값은 바꾸지 않습니다.

    objects 는 separate_objects 의 'objects', rows 는 measure_labels 의 결과(같은 번호)입니다. 규칙과 근거는 이 파일 앞쪽
    상수(OBJECT_MARK_*·ODD_SHAPE_*·SHORT_PIECE_*)의 설명을 보십시오. 셈하지 않으면(레시피·물체 수·충실도 중앙값) None,
    셈하면 {'odd': [(번호, 충실도, 넓이 ÷ 중앙값)], 'short': [(번호, Feret ÷ 중앙값)], 'median_solidity', 'median_area_px',
    'median_feret', 'n_reference'} 를 돌려줍니다. objects 는 바꾸지 않습니다(표시를 붙이는 것은 _add_object_marks).
    충실도·Feret 이 유한하지 않은 물체(NaN)는 중앙값에 넣지 않고 그 값으로 표시하지도 않습니다.
    """
    if recipe not in OBJECT_MARK_RECIPES or len(objects) < OBJECT_MARK_MIN_COUNT:
        return None
    by_label = {int(r["Label"]): r for r in rows}
    labels = [int(o["label"]) for o in objects]
    area = np.array([float(o["area_px"]) for o in objects], dtype=np.float64)
    sol = np.array([float(by_label[k]["Solidity"]) for k in labels], dtype=np.float64)
    feret = np.array([float(by_label[k]["Feret"]) for k in labels], dtype=np.float64)
    rank_area = float(np.sort(area)[::-1][MANY_SMALL_REF_RANK - 1])
    ref = area >= MANY_SMALL_RATIO * rank_area
    sol_ok = ref & np.isfinite(sol)
    fer_ok = ref & np.isfinite(feret)
    if not sol_ok.any() or not fer_ok.any():
        return None
    median_sol = float(np.median(sol[sol_ok]))
    if median_sol < OBJECT_MARK_MIN_MEDIAN_SOLIDITY:
        return None
    median_area = float(np.median(area[ref]))
    median_feret = float(np.median(feret[fer_ok]))
    odd, short = [], []
    for i, k in enumerate(labels):
        if not ref[i]:
            continue
        ratio = area[i] / median_area
        if (sol_ok[i] and sol[i] < ODD_SHAPE_SOLIDITY) or ratio > ODD_SHAPE_AREA_RATIO:
            odd.append((k, float(sol[i]), float(ratio)))
        if fer_ok[i] and median_feret > 0 and feret[i] < SHORT_PIECE_FERET_RATIO * median_feret:
            short.append((k, float(feret[i] / median_feret)))
    return {"odd": odd, "short": short, "median_solidity": median_sol, "median_area_px": median_area,
            "median_feret": median_feret, "n_reference": int(np.count_nonzero(ref))}


def _add_object_marks(objects, marks):
    """_object_marks 의 결과대로 물체 dict 의 'flags' 끝에 ODD_SHAPE_FLAG·SHORT_PIECE_FLAG 를 더합니다(제자리에서)."""
    if not marks:
        return
    odd = {k for k, _, _ in marks["odd"]}
    short = {k for k, _ in marks["short"]}
    for o in objects:
        k = int(o["label"])
        if k in odd and ODD_SHAPE_FLAG not in o["flags"]:
            o["flags"].append(ODD_SHAPE_FLAG)
        if k in short and SHORT_PIECE_FLAG not in o["flags"]:
            o["flags"].append(SHORT_PIECE_FLAG)


def _mark_groups(objects, code):
    """code(OBJECT_MARK_CODES) 의 표시가 붙은 물체를 '번호 옆에 실제로 그려지는 글자'(plantimg.qa.mark_for_flags)로 묶습니다.

    돌려주는 값: [(글자, [번호…])]. 그 표시의 글자 묶음이 먼저이고 나머지는 MARK_PRIORITY 차례, 빈 묶음은 없습니다. 묶음 안의
    번호는 objects 차례(번호 순)입니다. 표시가 붙은 물체가 없으면 [].
    """
    flag, own = OBJECT_MARK_CODES[code]
    groups = {}
    for o in objects:
        flags = o.get("flags") or ()
        if flag in flags:
            groups.setdefault(mark_for_flags(flags), []).append(int(o["label"]))
    order = [own] + [m for m in MARK_PRIORITY if m != own]
    return [(m, groups[m]) for m in order if m in groups]


def _mark_banner(code, groups):
    n = sum(len(labels) for _, labels in groups)
    marks = "·".join(m for m, _ in groups)
    full, short = _OBJECT_MARK_BANNERS[code]
    text = full % (n, marks)
    if len(text) > BANNER_MAX_CHARS:                 # 물체가 아주 많을 때(수가 다섯 자리)도 '(번호 옆 …)' 를 자르지 않음
        text = _shorten(short % (n, marks), BANNER_MAX_CHARS)
    return text


def object_mark_banner(code, objects):
    """뺄 물체 후보 알림(code 'odd_shape_objects'·'short_pieces')의 banner 를 objects(물체 dict 목록, 'label'·'flags')로
    만듭니다. 그 표시가 붙은 물체가 없으면 None.

    수는 그 표시가 붙은 물체 수이고, 끝의 '(번호 옆 …)' 에는 그 물체들에 실제로 그려지는 글자만 적습니다(OBJECT_MARK_CODES
    설명). analyze_image 의 알림과 내보내기(plantimg.export, 사용자가 뺀 물체를 뺀 목록으로 QA 그림 주의 줄을 다시 셈)가 함께
    씁니다. 그래서 뺀 물체가 없으면 두 곳의 글이 같습니다.
    """
    groups = _mark_groups(objects, code)
    return _mark_banner(code, groups) if groups else None


def _mark_group_text(groups):
    """message 첫 문장의 주어: "번호 옆 '△' 물체 3개(번호 1, 2, 3)" 에 묶음이 더 있으면 ", '?' 물체 …" 와 마지막 "와 …"."""
    parts = ["'%s' 물체 %d개(번호 %s)" % (m, len(labels), _number_list(labels)) for m, labels in groups]
    head = ", ".join(parts[:-1]) + "와 " + parts[-1] if len(parts) > 1 else parts[0]
    return "번호 옆 " + head


def _odd_shape_message(groups):
    return ("%s는 다른 물체와 모양이 다릅니다. "
            "충실도(Solidity)가 %s 미만이거나 넓이가 먼지를 뺀 물체 넓이 중앙값의 %s배를 넘습니다. "
            "붙은 낟알이거나 낟알이 아닌 물체(봉투·라벨 조각 등)일 수 있습니다."
            % (_mark_group_text(groups), _num(ODD_SHAPE_SOLIDITY), _num(ODD_SHAPE_AREA_RATIO)))


def _short_piece_message(groups):
    return ("%s는 최대 지름(Feret)이 먼지를 뺀 물체 최대 지름 중앙값의 %s배보다 짧습니다. "
            "싸라기(깨진 낟알)이거나 낟알이 아닌 작은 조각일 수 있습니다."
            % (_mark_group_text(groups), _num(SHORT_PIECE_FERET_RATIO)))


_OBJECT_MARK_MESSAGES = {"odd_shape_objects": _odd_shape_message, "short_pieces": _short_piece_message}


def object_mark_message(code, objects):
    """뺄 물체 후보 알림(code 'odd_shape_objects'·'short_pieces')의 message 를 objects(물체 dict 목록, 'label'·'flags')로
    만듭니다. 그 표시가 붙은 물체가 없으면 None. 번호는 object_mark_banner 와 같은 묶음(번호 옆에 실제로 그려지는 글자)으로
    적고, 기준(문턱·중앙값)을 적은 문장은 분석 때 글과 같습니다(중앙값은 분석 때 값 그대로라 숫자를 적지 않음).

    analyze_image 의 알림과 화면 서버(plantimg.app.session.screen_mark_warning: 사용자가 뺀 물체를 빼고 다시 셈, Phase 10
    재수정 2차 R-01)가 함께 씁니다. 그래서 뺀 물체가 없으면 두 곳의 글이 같습니다."""
    groups = _mark_groups(objects, code)
    return _OBJECT_MARK_MESSAGES[code](groups) if groups else None


def object_mark_groups(code, objects):
    """그 알림의 번호 묶음(details['marks'] 꼴): [{'mark': 글자, 'labels': [번호…]}]. 표시가 붙은 물체가 없으면 []."""
    return [{"mark": m, "labels": ls} for m, ls in _mark_groups(objects, code)]


def _odd_shape_warning(marks, objects):
    """'odd_shape' 물체가 있을 때의 알림(level 'info'). 없으면 None.

    message 는 (1) 어느 물체가 (2) 어떤 기준으로 (3) 무엇일 수 있는지 세 문장, advice 는 (1) 확인할 곳 (2) 할 일 (3) 값을
    어떻게 두었는지 세 문장입니다. banner 에 표시 글자('△', 다른 표시가 먼저인 물체가 있으면 그 글자도)를 적어 QA 그림의 주의
    줄이 그 뜻을 설명하게 합니다. objects 는 표시를 붙인 뒤의 물체 dict 목록입니다(번호 옆 글자로 묶는 데 씀).
    """
    if not marks or not marks["odd"]:
        return None
    labels = [k for k, _, _ in marks["odd"]]
    groups = _mark_groups(objects, "odd_shape_objects")
    return {
        "code": "odd_shape_objects",
        "level": "info",
        "message": _odd_shape_message(groups),
        "advice": ("QA 그림에서 확인해 주십시오. 낟알이 아니면 화면에서 빼 주십시오. 값은 보정하지 않았습니다."),
        "banner": _mark_banner("odd_shape_objects", groups),
        "details": {
            "labels": labels,
            "marks": [{"mark": m, "labels": ls} for m, ls in groups],
            "solidity": [s for _, s, _ in marks["odd"]],
            "area_to_median": [r for _, _, r in marks["odd"]],
            "solidity_threshold": ODD_SHAPE_SOLIDITY,
            "area_ratio": ODD_SHAPE_AREA_RATIO,
            "median_solidity": marks["median_solidity"],
            "median_area_px": marks["median_area_px"],
            "n_reference": marks["n_reference"],
            "definition": ODD_SHAPE_DEFINITION,
            "reference_definition": OBJECT_MARK_REFERENCE_DEFINITION,
        },
    }


def _short_piece_warning(marks, unit, objects):
    """'short_piece' 물체가 있을 때의 알림(level 'info'). 없으면 None. 글의 꼴은 _odd_shape_warning 과 같습니다."""
    if not marks or not marks["short"]:
        return None
    labels = [k for k, _ in marks["short"]]
    groups = _mark_groups(objects, "short_pieces")
    return {
        "code": "short_pieces",
        "level": "info",
        "message": _short_piece_message(groups),
        "advice": ("QA 그림에서 확인해 주십시오. 싸라기를 빼고 재려면 화면에서 빼 주십시오. 값은 보정하지 않았습니다."),
        "banner": _mark_banner("short_pieces", groups),
        "details": {
            "labels": labels,
            "marks": [{"mark": m, "labels": ls} for m, ls in groups],
            "feret_to_median": [r for _, r in marks["short"]],
            "feret_ratio": SHORT_PIECE_FERET_RATIO,
            "median_feret": marks["median_feret"],
            "unit": unit,
            "n_reference": marks["n_reference"],
            "definition": SHORT_PIECE_DEFINITION,
            "reference_definition": OBJECT_MARK_REFERENCE_DEFINITION,
        },
    }


LARGE_OBJECT_DEFINITION = (
    "남은 물체와 가장자리 물체 제외로 빠진 물체(Phase 11 부터)의 넓이(픽셀 수, 메운 구멍 포함) ÷ 사진 넓이(가로 × 세로 px)가 "
    "%g 이상이고, 넓이가 %g mm² 이상(축척이 없으면 600 dpi 로 보아 %.0f px 이상)인 물체. 레시피 %s 에서만 냄. 가장자리 "
    "제외로 빠진 물체는 번호가 없어 details['edge_excluded'] 에 넓이·몫·경계 상자·첫 픽셀로 적음"
    % (LARGE_OBJECT_SHARE, LARGE_OBJECT_MIN_MM2, LARGE_OBJECT_MIN_PX, "·".join(LARGE_OBJECT_RECIPES)))


def _large_object_warning(objects, shape, recipe, by_samples, scale, excluded=()):
    """(2) 남은 물체 하나가 사진 넓이의 LARGE_OBJECT_SHARE 이상이고 LARGE_OBJECT_MIN_MM2 이상일 때의 경고(종자
    레시피만). Phase 11(결정 P11-A)부터 가장자리 물체 제외로 빠진 물체(excluded 의 reason 'edge')도 같은 문턱으로 봅니다.
    없으면 None.

    message 는 (1) 어느 물체가 얼마나 큰지 (2) 무엇일 수 있는지 두 문장, advice 는 (1) 할 일 (2) 볼 곳 (3) 값을
    어떻게 두었는지 세 문장입니다. 할 일은 분리 방법에 따라 다릅니다(자동 임계값이면 표본색 방법으로 배경 한 점,
    표본색이면 배경 표본을 다시 확인). 남은 큰 물체가 있으면 글은 Phase 10 까지와 같습니다(남은 물체의 번호와 몫). 남은 큰
    물체가 없고 가장자리 제외로 빠진 큰 물체만 있으면 첫 문장만 '가장자리 물체 제외로 빠진 물체'로 바뀝니다(번호가 없음).
    details 의 'labels'·'area_share'·'area_px' 는 남은 물체만, 'edge_excluded' 는 빠진 물체만 적습니다.
    """
    if recipe not in LARGE_OBJECT_RECIPES or (not objects and not excluded):
        return None
    total = float(shape[0]) * float(shape[1])
    if total <= 0:
        return None
    if scale is not None:
        min_px = LARGE_OBJECT_MIN_MM2 / (scale * scale)
    else:
        min_px = LARGE_OBJECT_MIN_PX
    big = [(int(o["label"]), o["area_px"] / total) for o in objects
           if o["area_px"] / total >= LARGE_OBJECT_SHARE and o["area_px"] >= min_px]
    edge_big = [e for e in excluded or () if e.get("reason") == "edge"
                and e["area_px"] / total >= LARGE_OBJECT_SHARE and e["area_px"] >= min_px]
    if not big and not edge_big:
        return None
    labels = [k for k, _ in big]
    if big:
        top = max(s for _, s in big)
        if len(labels) == 1:
            first_msg = "번호 %d 물체가 사진 넓이의 %.0f %%를 차지합니다." % (labels[0], 100.0 * top)
        else:
            first_msg = ("번호 %s 물체가 각각 사진 넓이의 %.0f %% 이상을 차지합니다."
                         % (_number_list(labels), 100.0 * LARGE_OBJECT_SHARE))
    else:
        top = max(e["area_px"] / total for e in edge_big)
        if len(edge_big) == 1:
            first_msg = "가장자리 물체 제외로 빠진 물체 하나가 사진 넓이의 %.0f %%를 차지합니다." % (100.0 * top)
        else:
            first_msg = ("가장자리 물체 제외로 빠진 물체 %d개가 각각 사진 넓이의 %.0f %% 이상을 차지합니다."
                         % (len(edge_big), 100.0 * LARGE_OBJECT_SHARE))
    if by_samples:
        first = "배경 표본에 물체 둘레의 종이 색을 찍었는지 확인해 주십시오. "
    else:
        first = "표본색 방법으로 바꿔 배경 표본에 물체 둘레의 종이 한 점을 찍어 보십시오. "
    return {
        "code": "large_object",
        "level": "warning",
        "message": first_msg + " 배경을 물체로 잘못 잡았을 수 있습니다.",
        "advice": first + "QA 그림에서 큰 물체의 윤곽을 확인해 주십시오. 값은 보정하지 않았습니다.",
        "banner": _shorten("큰 물체(사진의 %.0f %%): 배경을 잘못 잡았을 수 있습니다" % (100.0 * top),
                           BANNER_MAX_CHARS),
        "details": {
            "labels": labels,
            "area_share": [float(s) for _, s in big],
            "area_px": [int(s * total + 0.5) for _, s in big],
            "threshold": LARGE_OBJECT_SHARE,
            "min_area_mm2": LARGE_OBJECT_MIN_MM2,
            "min_area_px": float(min_px),
            "image_area_px": int(total),
            "recipes": list(LARGE_OBJECT_RECIPES),
            "definition": LARGE_OBJECT_DEFINITION,
            "edge_excluded": [{"area_px": int(e["area_px"]), "area_share": float(e["area_px"] / total),
                               "bbox": [int(v) for v in e["bbox"]], "first_pixel": [int(v) for v in e["first_pixel"]]}
                              for e in edge_big],
        },
    }


AUTO_DISAGREE_DEFINITION = (
    "자동 임계값 Triangle 을 쓸 때, 같은 색 차이 256칸 히스토그램에서 ImageJ Otsu 로 센 임계값 대비 Triangle 임계값의 "
    "비가 %g 이상이고, Otsu 가 물체로 본 픽셀 가운데 Triangle 이 배경으로 본 몫이 %g 이상이면 냄(임계값은 segment_auto "
    "와 같은 규칙의 색 차이 값, 물체 몫은 히스토그램에서 셈)" % (AUTO_DISAGREE_RATIO, AUTO_DISAGREE_MIN_LOST))


def _auto_disagree_warning(auto_info, histogram):
    """(3) Triangle 임계값이 같은 히스토그램의 Otsu 임계값보다 크게 높을 때의 경고. 없으면 None.

    계산된 임계값과 분리 결과는 바꾸지 않습니다. Otsu 값은 details 에만 남깁니다(분석 조건의 segmentation 은
    예전 그대로). message 는 (1) 두 값의 비 (2) 놓친 몫 (3) 무엇일 수 있는지 세 문장, advice 는 (1) 할 일 (2) 볼 곳
    (3) 값을 어떻게 두었는지 세 문장입니다.
    """
    if auto_info is None or histogram is None or auto_info.get("method") != "triangle":
        return None
    tri = auto_info.get("threshold")
    values = auto_threshold_values(histogram, methods=("otsu", "triangle"))
    other, mine = values.get("otsu"), values.get("triangle")
    if tri is None or other is None or mine is None:
        return None
    otsu = float(other["threshold"])
    tri = float(tri)
    if otsu <= 0.0 or other["object_share"] <= 0.0:
        return None
    ratio = tri / otsu
    lost = max(0.0, (other["object_share"] - mine["object_share"]) / other["object_share"])
    if ratio < AUTO_DISAGREE_RATIO or lost < AUTO_DISAGREE_MIN_LOST:
        return None
    return {
        "code": "auto_threshold_disagree",
        "level": "warning",
        "message": ("Triangle 임계값(색 차이 %.1f)이 같은 사진의 Otsu 임계값(%.1f)의 %.1f배입니다. "
                    "Otsu가 물체로 본 픽셀의 %.0f %%를 Triangle은 배경으로 봤습니다. "
                    "물체의 일부나 전부를 놓쳤을 수 있습니다." % (tri, otsu, ratio, 100.0 * lost)),
        "advice": ("Otsu로 바꿔 분석해 보십시오. QA 그림에서 놓친 물체가 없는지 확인해 주십시오. "
                   "임계값과 결과는 바꾸지 않았습니다."),
        "banner": _shorten("Triangle 임계값이 Otsu의 %s배: 물체를 놓칠 수 있습니다"
                           % ("%.1f" % ratio if ratio < 10 else "%.0f" % ratio), BANNER_MAX_CHARS),
        "details": {
            "method": "triangle",
            "threshold": tri,
            "threshold_bin": auto_info.get("threshold_bin"),
            "otsu_threshold": otsu,
            "otsu_threshold_bin": int(other["threshold_bin"]),
            "otsu_object_share": float(other["object_share"]),
            "triangle_object_share": float(mine["object_share"]),
            "lost_share_of_otsu_objects": float(lost),
            "ratio": float(ratio),
            "limit_ratio": AUTO_DISAGREE_RATIO,
            "limit_lost_share": AUTO_DISAGREE_MIN_LOST,
            "definition": AUTO_DISAGREE_DEFINITION,
        },
    }


# (4) 배경 표본 두 색 사이의 중간색. 결과는 표본색에만 달려 일괄 처리에서 다시 계산하지 않도록 기억합니다.
# 흐린 테두리 판정의 캐시(_MIDTONE_CACHE)와 따로 둡니다(그 캐시의 크기·적중 수는 예전 그대로).
_BG_PAIR_CACHE_MAX = 16
_BG_PAIR_CACHE = OrderedDict()
_BG_PAIR_CACHE_LOCK = threading.Lock()

BG_MIX_DEFINITION = (
    "배경 범주의 서로 다른 표본색 두 개를 섞은 색(sRGB 그대로와 선형광, %d 단계)을 같은 표본으로 분류해 배경이 아닌 "
    "범주로 가는 섞는 비가 있으면 냄. 이 사진의 근거 = 물체 안에서 섞은 색이 가는 범주의 픽셀 가운데, %g px 안에 "
    "그 범주로 섞이는 두 배경 표본색 각각에 가장 가까운 배경 범주 픽셀(메운 구멍 안 포함)이 함께 있는 픽셀(두 배경 "
    "색 사이에 낀 픽셀)이 %g 이상인 물체(두 배경 색 사이에 얇게 낀 물체)의 수"
    % (EDGE_MIX_STEPS, EDGE_BAND_PX, BG_MIX_BETWEEN_SHARE))


def _background_colors(samples, bg_names):
    """배경 범주들의 표본색을 (범주 이름, 표본 번호, [R, G, B]) 목록으로 풉니다. 색이 같은 표본은 처음 것만 둡니다."""
    out, seen = [], set()
    for bg in bg_names:
        for i, row in enumerate(_sample_rows(samples, bg)):
            key = tuple(float(v) for v in row)
            if key in seen:
                continue
            seen.add(key)
            out.append((bg, i, [float(v) for v in row]))
    return out


def _background_pair_spans(samples, names, bg_names):
    """배경 표본 두 색 사이의 중간색이 배경이 아닌 범주로 가는 범위(표본색만으로 하는 판정, 캐시를 거침).

    배경 표본색이 둘 미만이면 계산하지 않고 빈 목록입니다. 돌려주는 목록은 늘 새 복사본입니다.
    """
    if len(_background_colors(samples, bg_names)) < 2:
        return []
    key = _midtone_cache_key("bg_pairs", samples, names, bg_names)
    if key is not None:
        with _BG_PAIR_CACHE_LOCK:
            stored = _BG_PAIR_CACHE.get(key)
            if stored is not None:
                _BG_PAIR_CACHE.move_to_end(key)
                return _clone_spans(stored)
    value = _background_pair_spans_compute(samples, names, bg_names)
    if key is not None:
        with _BG_PAIR_CACHE_LOCK:
            _BG_PAIR_CACHE[key] = _clone_spans(value)
            _BG_PAIR_CACHE.move_to_end(key)
            while len(_BG_PAIR_CACHE) > _BG_PAIR_CACHE_MAX:
                _BG_PAIR_CACHE.popitem(last=False)
    return value


def _background_pair_spans_compute(samples, names, bg_names):
    """_midtone_spans_compute 와 같은 방법으로 배경 표본색 두 개 Bg1, Bg2 를 섞은 색 c(t) = (1 - t)·Bg1 + t·Bg2 를
    두 모형으로 만들어 classify_by_samples(같은 samples)로 분류하고, 배경이 아닌 범주 B 로 가는 t 의 범위를 셉니다.

    돌려주는 값: [{'background_a', 'sample_a', 'color_a', 'background_b', 'sample_b', 'color_b', 'to', 'model',
                  't_min', 't_max', 'n_steps'}] (t 는 Bg2 쪽 비율, 색은 [R, G, B])
    """
    bg_set = set(bg_names)
    objects = [n for n in names if n not in bg_set]
    colors = _background_colors(samples, [n for n in names if n in bg_set])
    if not objects or len(colors) < 2:
        return []
    t = np.linspace(0.0, 1.0, EDGE_MIX_STEPS)
    w0, w1 = (1.0 - t)[:, None], t[:, None]
    blocks, meta = [], []
    for p in range(len(colors)):
        for q in range(p + 1, len(colors)):
            ca, cb = np.array(colors[p][2]), np.array(colors[q][2])
            mixes = {
                "srgb": w0 * ca + w1 * cb,
                "linear": _linear_to_srgb(w0 * _srgb_to_linear(ca) + w1 * _srgb_to_linear(cb)),
            }
            for model in _MIX_MODELS:
                blocks.append(np.clip(np.rint(mixes[model]), 0, 255).astype(np.uint8))
                meta.append((p, q, model))
    img = np.ascontiguousarray(np.concatenate(blocks)[:, None, :])
    cat, cat_names = classify_by_samples(img, samples)
    rows = cat[:, 0].reshape(len(blocks), EDGE_MIX_STEPS)
    index = {n: k for k, n in enumerate(cat_names)}
    found = []
    for row, (p, q, model) in zip(rows, meta):
        for b in objects:
            hit = row == index[b]
            if hit.any():
                found.append({
                    "background_a": colors[p][0], "sample_a": colors[p][1], "color_a": list(colors[p][2]),
                    "background_b": colors[q][0], "sample_b": colors[q][1], "color_b": list(colors[q][2]),
                    "to": b, "model": model, "t_min": float(t[hit].min()), "t_max": float(t[hit].max()),
                    "n_steps": int(hit.sum()),
                })
    return found


def _background_pair_evidence(rgb, cat, labels, names, bg_names, samples, spans):
    """(4) 이 사진의 근거: 두 배경 색 사이에 얇게 낀 물체(BG_MIX_DEFINITION). 줄 묶음으로 셉니다.

    물체 안에서 섞은 색이 가는 범주(spans 의 'to')의 픽셀을 셉니다. 그 픽셀에서 EDGE_BAND_PX 안(픽셀 중심 사이
    유클리드 거리)의 배경 범주 픽셀(최종 라벨과 상관없이. 메운 구멍 안의 배경 색도 넣습니다)마다 배경
    표본색(_background_colors) 가운데 가장 가까운 것(CIELAB 거리, classify_by_samples)을 정합니다. 'to' 픽셀에서
    EDGE_BAND_PX 안에 짝의 두 색에 가까운 배경 픽셀이 모두 있으면(섞은 색이 그 범주로 가는 짝만) '두 배경 색 사이에
    낀 픽셀'입니다. 물체의 'to' 픽셀 가운데 그 몫이 BG_MIX_BETWEEN_SHARE 이상이면 근거 물체입니다.
    두 배경 색이 맞닿은 곳의 얇은 띠 조각은 거의 모든 픽셀이 두 색 사이에 낍니다. 낟알은 둘레의 얇은 띠만 배경에
    닿고, 그 가운데 두 색에 함께 닿는 것은 반사광 둘레 같은 일부라서 몫이 작습니다(실제 스캔에서 확인함).
    띠 모양 조각을 둘러싼 고리(배경 종이 가장자리 등)를 구멍 메우기가 메워도 안쪽 배경 색을 볼 수 있게 라벨이
    아니라 범주로 배경을 정합니다.
    돌려주는 값: [근거 물체 번호(오름차순)]
    """
    colors = _background_colors(samples, bg_names)
    color_samples = {"c%d" % k: c for k, (_, _, c) in enumerate(colors)}
    index = {n: k for k, n in enumerate(names)}
    bg_values = [index[n] for n in bg_names]
    key_of = {(c[0], c[1]): k for k, c in enumerate(colors)}
    to_by_pair = {}
    for s in spans:
        pair = (key_of[(s["background_a"], s["sample_a"])], key_of[(s["background_b"], s["sample_b"])])
        to_by_pair.setdefault(pair, set()).add(index[s["to"]])
    to_values = sorted({v for vs in to_by_pair.values() for v in vs})
    used = sorted({c for pair in to_by_pair for c in pair})
    n_labels = int(labels.max()) if labels.size else 0
    if n_labels == 0 or not to_values:
        return []
    r = int(math.floor(EDGE_BAND_PX))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    kernel = ((yy * yy + xx * xx) <= EDGE_BAND_PX * EDGE_BAND_PX).astype(np.uint8)

    def grow(mask):
        return cv2.dilate(mask.view(np.uint8), kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0).view(bool)

    height, width = labels.shape
    step = _rows_per_chunk(width)
    same_tos = all(sorted(tos) == to_values for tos in to_by_pair.values())
    n_between = np.zeros(n_labels + 1, dtype=np.int64)
    # 1) 물체마다 두 색 사이에 낀 'to' 픽셀 수. 고리(배경 픽셀)는 라벨과 상관없이 'to' 범주 픽셀 둘레에서 찾습니다
    #    ('to' 픽셀 p 의 판정에 쓰는 배경 픽셀은 모두 p 에서 EDGE_BAND_PX 안이라 결과는 같고, 라벨 비교를 한 번 덜 합니다).
    for a in range(0, height, step):
        b = min(a + step, height)
        lo, hi = max(0, a - 2 * r), min(height, b + 2 * r)
        to_all = _in_set(cat[lo:hi], to_values)
        to_rows = to_all[a - lo:b - lo]
        if not to_rows.any():
            continue
        ra, rb = max(0, a - r), min(height, b + r)
        ring = _in_set(cat[ra:rb], bg_values)
        ring &= grow(np.ascontiguousarray(to_all))[ra - lo:rb - lo]
        idx = np.flatnonzero(ring)
        if idx.size == 0:
            continue
        pix = np.ascontiguousarray(rgb[ra:rb]).reshape(-1, 3)[idx]
        near = classify_by_samples(pix[:, None, :], color_samples)[0][:, 0]
        close = {}
        for c in used:
            hit = np.zeros(ring.size, dtype=np.uint8)
            hit[idx[near == c]] = 1
            close[c] = grow(hit.reshape(ring.shape).view(bool))[a - ra:b - ra]
        between = np.zeros(to_rows.shape, dtype=bool)
        for (pa, pb), tos in to_by_pair.items():
            both = close[pa] & close[pb]
            if not same_tos:
                both &= _in_set(cat[a:b], sorted(tos))
            between |= both
        between &= to_rows
        if between.any():
            n_between += np.bincount(labels[a:b][between], minlength=n_labels + 1)[:n_labels + 1]
    n_between[0] = 0
    if not n_between.any():
        return []
    # 2) 근거 후보가 있을 때만 물체마다 'to' 픽셀 수를 셉니다(몫의 분모).
    n_to = np.zeros(n_labels + 1, dtype=np.int64)
    for a in range(0, height, step):
        b = min(a + step, height)
        to_rows = _in_set(cat[a:b], to_values)
        if to_rows.any():
            n_to += np.bincount(labels[a:b][to_rows], minlength=n_labels + 1)[:n_labels + 1]
    found = [int(o) for o in np.flatnonzero(n_between) if n_between[o] >= BG_MIX_BETWEEN_SHARE * n_to[o]]
    return sorted(found)


# (4) 의 짧은 글(banner). analyze_image 의 알림과 내보내기(plantimg.export: 사용자가 뺀 근거 물체를 빼고 QA 그림 주의 줄을
# 다시 셈, Phase 11 재수정 2차 R11-1-N2)가 함께 씁니다. 그래서 뺀 근거가 없으면 두 곳의 글이 같습니다.
MIDTONE_BANNER = "배경 두 색 사이의 물체 %d개는 배경일 수 있습니다"


def midtone_banner(n):
    """background_midtone_category 의 banner(근거 물체 n개, n ≥ 1). n 이 0 이면 None(그 줄을 쓰지 않음)."""
    return _shorten(MIDTONE_BANNER % n, BANNER_MAX_CHARS) if n > 0 else None


def _background_midtone_warning(spans, evidence, names):
    """(4) 배경 표본 두 색 사이의 중간색 경고 하나(사진마다 하나). 근거가 없으면 level 'info'·banner ''.

    message 는 (1) 분류 사실 (2) 무엇이 생길 수 있는지 (3) 이 사진의 근거 세 문장, advice 는 근거가 있으면
    (1) 볼 곳 (2) 할 일 (3) 값을 어떻게 두었는지, 없으면 (1) 볼 곳 (2) 값을 어떻게 두었는지입니다.
    """
    tos = [n for n in names if any(s["to"] == n for s in spans)]
    shown = ", ".join(_quote(_shown_name(n, names)) for n in tos)
    pair_keys = {(s["background_a"], s["sample_a"], s["background_b"], s["sample_b"]) for s in spans}
    n_ev = len(evidence)
    if n_ev:
        third = "이 사진에서는 두 배경 색 사이에 낀 물체가 %d개(번호 %s) 있습니다." % (n_ev, _number_list(evidence))
        advice = ("QA 그림에서 그 물체가 재야 할 물체인지 확인해 주십시오. 재야 할 물체가 아니면 화면에서 빼 주십시오. "
                  "값은 보정하지 않았습니다.")
        banner = midtone_banner(n_ev)
        level = "warning"
    else:
        third = "이 사진에서는 두 배경 색 사이에 낀 물체가 없습니다."
        advice = ("두 배경 색이 맞닿은 사진이면 QA 그림에서 그 경계에 잡힌 물체가 없는지 확인해 주십시오. "
                  "값은 보정하지 않았습니다.")
        banner = ""
        level = "info"
    reduced = []
    for s in spans[:EDGE_SPANS_LIMIT]:
        reduced.append(dict(s))
    return {
        "code": "background_midtone_category",
        "level": level,
        "message": ("배경 표본 두 색 사이의 중간색이 %s 범주로 분류됩니다. "
                    "두 배경 색이 맞닿은 곳에 물체가 아닌 조각이 잡힐 수 있습니다. %s" % (shown, third)),
        "advice": advice,
        "banner": banner,
        "details": {
            "to_categories": list(tos),
            "category_index": [names.index(n) for n in tos],
            "n_background_pairs": len(pair_keys),
            "spans": reduced,
            "n_spans": len(spans),
            "evidence_objects": n_ev,
            "evidence_labels": list(evidence),
            "between_share": BG_MIX_BETWEEN_SHARE,
            "band_px": EDGE_BAND_PX,
            "definition": BG_MIX_DEFINITION,
        },
    }


def _sort_warnings(warnings):
    """경고를 WARNING_ORDER 순서로 늘어놓습니다(같은 code 끼리는 들어온 순서 그대로)."""
    rank = {code: i for i, code in enumerate(WARNING_ORDER)}
    return sorted(warnings, key=lambda w: rank.get(w["code"], len(WARNING_ORDER)))


# ---------------------------------------------------------------------------
# 공개 함수: 사진 한 장
# ---------------------------------------------------------------------------

def _samples_record(samples):
    """표본색을 분석 조건에 적을 수 있는 꼴({이름: [[R, G, B], ...]})로 바꿉니다."""
    record = {}
    for name, value in samples.items():
        arr = np.asarray(value, dtype=np.float64)
        rows = arr.reshape(1, -1) if arr.ndim == 1 else arr
        record[str(name)] = [[int(v) if float(v).is_integer() else float(v) for v in row] for row in rows]
    return record


def _plain(value):
    """numpy 값과 튜플을 JSON 으로 쓸 수 있는 파이썬 값으로 바꿉니다."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, np.ndarray):
        # 배경색처럼 배열로 받은 인자도 분석조건.json 에 쓸 수 있도록 목록으로 바꿉니다.
        return [_plain(v) for v in value.tolist()]
    if isinstance(value, np.generic):
        return value.item()
    return value


def _library_versions():
    import PIL
    import scipy
    import skimage
    return {
        "plantimg": __version__,
        "numpy": np.__version__,
        "opencv": cv2.__version__,
        "scipy": scipy.__version__,
        "scikit-image": skimage.__version__,
        "Pillow": PIL.__version__,
    }


def analyze_image(rgb, samples=None, auto=None, mm_per_px=None, recipe="종자", settings=None,
                  background="배경", with_color=None):
    """사진 한 장을 SPEC 3장의 순서로 끝까지 처리합니다(형태 계측, 색 범주 비율, 평균 색).

    순서: 분류(표본색: classify_by_samples → mask_from_labels, 또는 자동 임계값: segment_auto 와 같은 계산인
          segment_auto_detail. 히스토그램은 경고 auto_threshold_disagree 에만 씁니다)
          → separate_objects(잡티·분리·구멍·가장자리·최소 면적·번호) → measure_labels(mm 또는 px)
          → (표본색이 있으면) category_ratios, mean_color.

    매개변수
        rgb        : (H, W, 3) uint8 영상(원본 해상도. 축소본을 넣지 마십시오).
        samples    : 표본색 분류(SPEC 5.1)의 {'범주': (R, G, B) 또는 [(R, G, B), ...]}. 배경 범주를 넣습니다.
        auto       : 자동 임계값(SPEC 5.2) 설정. True(기본: Otsu) 또는 segment_auto 의 인자 dict
                     (예: {'method': 'triangle'}, {'method': 'manual', 'value': 12.0}).
                     samples 와 auto 가운데 하나만 줍니다.
        mm_per_px  : 축척(mm/px). None 이면 결과를 px 단위로 내고 분석 조건에 '축척 없음'을 적습니다(SPEC 10장).
        recipe, settings : separate_objects 와 같습니다.
        background : 표본색 분류에서 배경으로 볼 범주 이름(하나 또는 여럿). 기본 '배경'.
        with_color : 범주 비율·평균 색을 낼지. None 이면 samples 를 줬을 때만 냅니다. 자동 임계값에서
                     True 로 주면 평균 색만 냅니다(범주가 없으므로 비율은 None).

    돌려주는 값: dict
        'labels'     : 최종 물체 라벨 영상(int32, 0 = 배경). separate_objects 와 같습니다.
        'rows'       : measure_labels(labels, mm_per_px) 의 결과(물체 번호 순서. 4장의 키).
        'unit'       : 'mm' 또는 'px'.
        'objects', 'excluded', 'counts' : separate_objects 와 같습니다(주의 표시와 뺀 물체). 다만 'objects' 의 flags 끝에
                       'odd_shape'·'short_piece'(Phase 10 뺄 물체 후보 표시)가 더해질 수 있습니다.
        'ratios'     : category_ratios 의 결과({번호: {...}}) 또는 None.
        'colors'     : mean_color 의 결과({번호: {...}}) 또는 None.
        'category_labels', 'category_names' : 표본색 분류 결과(QA 그림의 색 범주용). 자동 임계값이면 None.
        'auto_info'  : segment_auto 의 info(자동 임계값일 때만, 아니면 None).
        'conditions' : 분석 조건 기록용 dict(JSON 으로 쓸 수 있는 값). 'segmentation', 'objects'(separate_objects
                       의 조건), 'scale', 'image', 'versions', 'notes' 를 담습니다. 파일 이름·SHA-256·실행
                       시각은 이 함수가 모르므로 부르는 쪽(Phase 7)이 더합니다.
        'timings_s'  : 단계별 걸린 시간(초). 결과 값이 아니며 실행마다 달라집니다. SG 값을 재면 'measure_sg' 가 있습니다.
        'warnings'   : 경고 dict 의 목록(없으면 빈 목록). 화면과 QA 그림에 보여 주는 것이고 결과표(rows)에는
                       넣지 않습니다. 값은 바꾸지 않습니다. 원소 하나:
                       {'code': str, 'level': WARNING_LEVELS 가운데 하나('warning' 또는 'info'),
                        'message': 한국어 존댓말 WARNING_MAX_SENTENCES(3) 문장 이하(무엇이 그런지. 근거 숫자는
                                   짧게. 한 문장에 한 뜻),
                        'advice': 한국어 존댓말 권고 WARNING_MAX_SENTENCES(3) 문장 이하(어떻게 하면 되는지. 한
                                  문장에 한 뜻) 또는 '',
                        'banner': QA 그림의 주의 줄(draw_qa 기본: 사진 아래 흰 여백)에 '주의' 라벨 뒤로 쓸
                                  이유 한 줄('주의' 는 넣지 않음.
                                  BANNER_MAX_CHARS(40) 자 이하, 줄바꿈 없음, cp949 로 인코딩됨, 느낌표 없음)
                                  또는 ''(QA 그림에 그리지 않는 경고. 지금은 근거 0 인 edge_midtone_category 뿐),
                        'details': JSON 으로 쓸 수 있는 dict(근거 숫자 전부)}
                       순서(WARNING_ORDER)와 code:
                       - 'no_scale'(축척이 없을 때, level 'info', banner NO_SCALE_BANNER). 단위가 바뀌는 주의라
                         맨 앞에 둡니다.
                       - 'edge_midtone_category'(D1, 표본색 분류일 때만. 중간색이 가는 범주 B 마다 하나, 범주 순서):
                         배경 범주와 범주 A 의 표본색을 섞은 색(sRGB 그대로와 선형광, 1001 단계)을
                         classify_by_samples 로 분류해 제삼의 범주 B 로 가는 섞는 비가 있을 때.
                         banner 에 B 의 이름이 들어갑니다(길면 앞부분 + '…', 느낌표 등을 빼고 비게 되면
                         '범주 N', N = details['category_index'] + 1).
                         details 에 범위('pairs' 는 전부, 'spans' 는 EDGE_SPANS_LIMIT 개까지)와, 물체 안 B 픽셀
                         가운데 배경에서 2 px 안의 테두리에 있는 수를 적습니다. advice 의 '예: 색'은 후보 배경색
                         (BACKDROP_EXAMPLES)으로 바꿔 같은 판정을 다시 해서 고르고, 그 판정을
                         details['backdrop_check'] 에 적습니다(_backdrop_check).
                         level 과 banner 는 이 사진의 근거 details[EDGE_EVIDENCE_KEY](배경과 A 사이에 얇게 낀 B 픽셀
                         수. 정의는 details['between_definition'] = EDGE_BETWEEN_DEFINITION)로
                         정합니다(사용자 결정 V-D1-01): 1 이상이면 level 'warning' 과 위의 banner, 0 이면 level 'info'
                         와 banner ''(QA 그림의 주의 줄에 넣지 않고 화면에서만 '알림'). 근거가 0 이어도 목록에는
                         남기고 순서도 같습니다. 근거가 0 이면 advice 는 테두리가 흐린 사진에서 볼 곳과, 두껍게 낀
                         B 층은 근거로 세지 않는다는 것을 적습니다(독립 확인 VI-06·VE-02).
                       - 'split_suspect'(D2): separate_objects 의 것을 그대로 옮깁니다.
                       Phase 9(2026-12-21, 실제 스캔 대조, docs/SPEC.md 5.5)에서 더한 다섯(문턱은 이 파일 앞쪽 상수):
                       - 'auto_threshold_disagree'(자동 임계값 Triangle 일 때만): 같은 히스토그램의 Otsu 임계값의
                         AUTO_DISAGREE_RATIO 배 이상. Otsu 값은 details 에만 둡니다(segmentation 기록은 그대로).
                       - 'large_object'(LARGE_OBJECT_RECIPES 만): 남은 물체가 사진 넓이의 LARGE_OBJECT_SHARE 이상이고
                         LARGE_OBJECT_MIN_MM2 이상(축척이 없으면 LARGE_OBJECT_MIN_PX). Phase 11 부터 가장자리 물체 제외로
                         빠진 물체도 같은 문턱으로 봄(details['edge_excluded']).
                       - 'background_midtone_category'(표본색 분류에서 배경 표본색이 둘 이상일 때만, 사진마다 하나):
                         배경 표본 두 색을 섞은 색이 물체 범주로 감. 근거(두 배경 색 사이에 낀 물체)가 0 이면 level
                         'info', banner ''(흐린 테두리와 같은 규칙).
                       - 'thin_removed_objects'(까락·지경 제거를 켰을 때): separate_objects 의 것에 남은 물체 폭
                         (MinFeret) 중앙값 문장을 더해 옮깁니다.
                       - 'many_small_objects': 물체가 MANY_SMALL_MIN_COUNT 개 이상 작고(넓이 MANY_SMALL_REF_RANK 번째
                         물체의 MANY_SMALL_RATIO 배 미만) 그것이 MANY_SMALL_SHARE 이상일 때.
                       Phase 9b 의 둘('thin_fragments', 'edge_removed_largest')은 separate_objects 의 것을 그대로 옮깁니다.
                       Phase 10(2026-12-22, docs/SPEC.md 5.6)의 둘(level 'info', 맨 끝. 'objects' 의 flags 와 같은 물체):
                       - 'odd_shape_objects': flags 에 'odd_shape' 가 붙은 물체가 있을 때. banner 에 '(번호 옆 △)'.
                       - 'short_pieces': flags 에 'short_piece' 가 붙은 물체가 있을 때. banner 에 '(번호 옆 싸)'.
                       두 알림은 banner 가 있어 QA 그림의 주의 줄이 표시 글자의 뜻을 설명하고, 화면은 banner 가 있는
                       경고를 '주의'로 보입니다(session.notice_kind. no_scale 과 같음).
                       conditions['warnings'] 에는 [{'code', 'message'}] 만 같은 순서로 복사해 남깁니다(분석조건.json 용.
                       level 'info' 인 경고도 남깁니다. level 은 복사하지 않습니다).
        'sg_rows'    : 종자 레시피(SG_RECIPES)이면 plantimg.sg.measure_objects_sg(None, mm_per_px, labels=labels) 의
                       결과(SG 3단계, 2026-12-10). 'labels' 와 같은 최종 라벨로 재므로 행마다 'label' 이 rows 의
                       'Label' 과 같은 물체이고, 번호 순서·행 수도 rows 와 같습니다. 잴 수 없는 물체도 행이 있고 값만
                       NaN 입니다. 키: label, SG_AS, SG_PL, SG_L, SG_W, SG_LWR, SG_CS, SG_DS, SG_draw(QA 그림용 좌표).
                       SmartGrain 논문 정의(OpenCV 윤곽, 픽셀 중심 다각형)라 ImageJ 정의의 rows 와 값이 다른 것이
                       정상입니다. 잎·줄기 단면 레시피에서는 None 입니다. 결과표에 넣는 것은 plantimg.export 가 정합니다.

    결과 수치는 잰 그대로입니다. 메운 구멍의 픽셀은 색 범주가 '배경'으로 남아 비율의 분모에는 들어가고
    분자에는 들어가지 않습니다(plantimg.ratio.category_ratios).
    """
    if (samples is None) == (auto is None or auto is False):
        raise ValueError("samples(표본색)와 auto(자동 임계값) 가운데 하나만 주십시오.")
    scale = _check_scale(mm_per_px)
    resolve_settings(recipe, settings, scale)              # 영상을 다루기 전에 설정 잘못을 알립니다
    timings = {}
    notes = []
    t0 = time.perf_counter()

    cat = names = auto_info = histogram = None
    if samples is not None:
        cat, names = classify_by_samples(rgb, samples)
        timings["classify"] = time.perf_counter() - t0
        t = time.perf_counter()
        mask = mask_from_labels(cat, names, background=background)
        timings["mask"] = time.perf_counter() - t
        bg_names = [background] if isinstance(background, str) else list(background)
        segmentation = {
            "method": "표본색 분류(SPEC 5.1)",
            "color_distance": "CIELAB(D65) 유클리드 거리 CIE76 ΔE*ab, 가장 가까운 표본의 범주",
            "samples": _samples_record(samples),
            "category_names": list(names),
            "background": bg_names,
        }
    else:
        kwargs = {} if auto is True else dict(auto)
        # segment_auto 와 같은 계산입니다. 히스토그램은 (3) 다른 자동 방법과 견주는 경고에만 씁니다.
        mask, auto_info, histogram = segment_auto_detail(rgb, **kwargs)
        timings["segment_auto"] = time.perf_counter() - t0
        bg_names = []
        segmentation = {"method": "자동 임계값(SPEC 5.2)", "arguments": _plain(kwargs), "result": _plain(auto_info)}
        if auto_info.get("note"):
            notes.append(auto_info["note"])

    t = time.perf_counter()
    seg = separate_objects(mask, recipe=recipe, settings=settings, mm_per_px=scale)
    del mask
    timings["separate_objects"] = time.perf_counter() - t
    for name, value in seg["timings_s"].items():
        timings["separate_objects." + name] = value
    labels = seg["labels"]

    t = time.perf_counter()
    rows = measure_labels(labels, mm_per_px=scale)
    timings["measure"] = time.perf_counter() - t

    # Phase 10(P10-1): 뺄 물체 후보 표시. 계측 값(rows)이 있어야 하므로 여기서 셉니다. 값·열은 바꾸지 않고 물체 dict 의
    # 'flags' 끝에만 더합니다(결과표에는 넣지 않음).
    t = time.perf_counter()
    marks = _object_marks(seg["objects"], rows, recipe)
    _add_object_marks(seg["objects"], marks)
    timings["object_marks"] = time.perf_counter() - t

    # SG 값(종자 레시피만). 같은 최종 라벨을 넘기므로 번호가 rows 와 같습니다. rows 는 그대로 둡니다.
    sg_rows = None
    if recipe in SG_RECIPES:
        t = time.perf_counter()
        sg_rows = measure_objects_sg(None, mm_per_px=scale, labels=labels)
        timings["measure_sg"] = time.perf_counter() - t

    if with_color is None:
        with_color = samples is not None
    ratios = colors = None
    if with_color:
        t = time.perf_counter()
        if cat is not None:
            ratios = category_ratios(cat, names, labels, exclude=tuple(bg_names))
        timings["category_ratios"] = time.perf_counter() - t
        t = time.perf_counter()
        colors = mean_color(rgb, labels)
        timings["mean_color"] = time.perf_counter() - t

    # 주의·경고(화면·QA 그림용. 결과표 rows 에는 넣지 않습니다. 값은 바꾸지 않습니다)
    # 순서는 WARNING_ORDER(마지막에 _sort_warnings 로 맞춥니다. 같은 code 끼리는 넣은 순서 그대로).
    warnings_out = []
    if scale is None:
        warnings_out.append(_no_scale_warning())
    t = time.perf_counter()
    w = _auto_disagree_warning(auto_info, histogram)                              # (3)
    if w is not None:
        warnings_out.append(w)
    del histogram
    w = _large_object_warning(seg["objects"], labels.shape, recipe, samples is not None, scale,    # (2)
                              seg["excluded"])
    if w is not None:
        warnings_out.append(w)
    w = _many_small_warning(seg["objects"], seg["conditions"]["min_area_used"], scale)     # (1)
    if w is not None:
        warnings_out.append(w)
    timings["scan_warnings"] = time.perf_counter() - t
    if cat is not None:
        t = time.perf_counter()
        spans = _midtone_spans(samples, names, bg_names)
        if spans:
            targets = {}
            for b_name in names:
                froms = sorted({names.index(s["from"]) for s in spans if s["to"] == b_name})
                if froms:
                    targets[names.index(b_name)] = tuple(froms)
            bg_index = [names.index(n) for n in bg_names]
            band = _edge_band_counts(cat, labels, bg_index, targets)
            backdrop = _backdrop_check(samples, names, bg_names)      # 권고에 들 배경색 예(CORE-1)
            warnings_out.extend(_edge_midtone_warnings(spans, band, names, backdrop=backdrop))
        timings["edge_midtone"] = time.perf_counter() - t
        t = time.perf_counter()
        pair_spans = _background_pair_spans(samples, names, bg_names)            # (4)
        if pair_spans:
            evidence = _background_pair_evidence(rgb, cat, labels, names, bg_names, samples, pair_spans)
            warnings_out.append(_background_midtone_warning(pair_spans, evidence, names))
        timings["background_midtone"] = time.perf_counter() - t
    for w in seg["warnings"]:
        if w["code"] == "thin_removed_objects":                                  # (5) 남은 물체 폭을 더함
            w = _thin_add_widths(w, rows, scale)
        warnings_out.append(w)
    for w in (_odd_shape_warning(marks, seg["objects"]),
              _short_piece_warning(marks, "mm" if scale is not None else "px", seg["objects"])):
        if w is not None:                                                        # Phase 10(P10-2) 알림 둘
            warnings_out.append(w)
    warnings_out = _sort_warnings(warnings_out)
    timings["total"] = time.perf_counter() - t0

    if scale is None:
        notes.append("축척 없음: 결과는 px 단위입니다(길이 px, 면적 px²).")
    conditions = {
        "image": {"height": int(np.shape(rgb)[0]), "width": int(np.shape(rgb)[1])},
        "segmentation": segmentation,
        "objects": seg["conditions"],
        "scale": {
            "mm_per_px": scale,
            "unit": "mm" if scale is not None else "px",
            "status": "축척 있음" if scale is not None else "축척 없음",
        },
        "measure": "ImageJ 1.x Analyze Particles 정의(8-연결, 구멍 제외, docs/SPEC.md 4장)",
        "color": {"ratios": ratios is not None, "mean_color": colors is not None,
                  "ratio_denominator": "물체 면적(메운 구멍 포함)"},
        "versions": _library_versions(),
        "notes": notes,
        "warnings": [{"code": w["code"], "message": w["message"]} for w in warnings_out],
    }
    return {
        "labels": labels,
        "rows": rows,
        "unit": "mm" if scale is not None else "px",
        "objects": seg["objects"],
        "excluded": seg["excluded"],
        "counts": seg["counts"],
        "ratios": ratios,
        "colors": colors,
        "category_labels": cat,
        "category_names": names,
        "auto_info": auto_info,
        "conditions": conditions,
        "timings_s": timings,
        "warnings": warnings_out,
        "sg_rows": sg_rows,
    }
