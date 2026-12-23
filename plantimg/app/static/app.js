/* 식물 영상 분석기의 화면 틀입니다(docs/PHASE4_PLAN.md 2·4·5·6·7·8장, docs/DESIGN.md 5·6·7장).

   맡는 일: 서버와 주고받기, 사진 목록, 도구 막대, 개체별 표, 인스펙터, 주의·알림, 진행 막대, 단축키.
   사진 보기(타일, 확대·이동, 윤곽 캔버스)는 viewer.js 의 window.PlantimgViewer 가 맡습니다.
   viewer.js 가 없어도 화면이 멈추지 않습니다(사진 자리만 빕니다).

   규칙
   - 서버가 보낸 message·advice 는 그대로 보입니다. 오류 글을 여기서 새로 짓지 않습니다.
   - 결과 수치는 잰 값 그대로 받고, 보일 때 자릿수만 줄입니다(columns[].digits). 값을 고치지 않습니다.
   - 색 값을 적지 않습니다. 모양은 app.css 의 클래스로만 바꿉니다.
   - 글은 textContent 로만 넣습니다(파일 이름에 든 글자가 태그로 읽히지 않게). */
(function () {
  'use strict';

  // ---------------------------------------------------------------------------
  // 고정 값과 고정 문구
  // ---------------------------------------------------------------------------

  const TOKEN_HEADER = 'X-Plantimg-Token';
  const POLL_MS = 300;            // 작업 상태를 묻는 간격(계획 5장)
  const NUMBER_WAIT_MS = 500;     // 숫자 칸은 이만큼 기다렸다가 보냅니다(계획 4장)
  const TOAST_MS = 3000;          // 잠깐 알림이 보이는 시간(DESIGN 6장)
  const PROGRESS_DELAY_MS = 300;  // 이보다 빨리 끝나는 작업은 진행 글을 보이지 않습니다(깜박임 막기)
  const PING_MS = 5000;           // 프로그램이 살아 있는지 묻는 간격
  const PING_LOST_MS = 2000;      // 연결이 끊긴 동안의 간격
  const ZOOM_STEP = 1.25;
  const TABLE_HEIGHT_KEY = 'plantimg.tableHeight';
  const TABLE_HEIGHT_MIN = 96;
  const TABLE_HEIGHT_DEFAULT = 280;   // 처음 표 높이(px). 낮은 창에서는 창 높이의 TABLE_HEIGHT_SHARE 까지만 씁니다
  const TABLE_HEIGHT_SHARE = 0.35;
  const PHOTO_HEIGHT_MIN = 120;
  const SKIPPED_SHOWN = 5;        // 건너뛴 파일을 이만큼만 바로 보이고 나머지는 펼쳐 봅니다

  // 계획 2.2 의 고정 문구(글자 그대로). tests/unit/test_app_static_ui.py 가 봅니다.
  const TEXT = {
    needAnalysis: '분석을 눌러 주십시오.',
    noObjects: '물체를 찾지 못했습니다. 설정에서 임계값 방법을 바꿔 보십시오.',
    exported: '내보냈습니다.',
    exportRecipes: '레시피별: ',                 // 레시피가 섞인 내보내기(재수정 UI-02)
    // [레시피로 저장] 칸의 설명(재수정 UI-10)
    recipeSaveBase: (name) => "지금 레시피 '" + name + "'" + pairParticle(name, '을', '를') + ' 바탕으로 저장합니다.',
    recipeSaveSamples: '지금 표본색도 함께 저장합니다.',
    recipeSavePhoto: '이 사진의 설정(분리 방식, 최소 면적 등)도 담습니다.',
    recipeSaveOther: (name) => "이 사진의 레시피 '" + name + "'" + pairParticle(name, '과', '와')
      + " 달라 이 사진의 설정은 담지 않습니다. '" + name + "'" + roParticle(name)
      + ' 저장하려면 레시피 목록에서 먼저 골라 주십시오.',
    disconnected: '프로그램과 연결이 끊겼습니다. 실행.bat을 두 번 눌러 다시 열어 주십시오.',
    dropped: '끌어다 놓은 파일은 위치를 알 수 없습니다. 파일 열기를 누르거나 경로를 붙여 넣어 주십시오.',
    pickPhoto: '목록에서 사진을 골라 주십시오.',
    dialogWaiting: '파일 선택 창에서 고르는 중입니다. 창이 보이지 않으면 작업 표시줄을 확인해 주십시오.',
    // 서버가 JSON 이 아닌 답을 보냈을 때만 씁니다(서버의 'internal' 문구와 같은 글).
    fallbackMessage: '처리 중에 뜻밖의 오류가 났습니다.',
    fallbackAdvice: '화면을 새로 고친 뒤 다시 해 주십시오.',
    noScale: '축척 없음 · px 단위',
    noViewer: '사진을 보여 주는 부분을 불러오지 못했습니다. 화면을 새로 고쳐 주십시오.',
    // 아래는 독립 검증(D·U·P)에서 더한 글입니다.
    noObjectsManual: '물체를 찾지 못했습니다. 임계값을 낮춰 보십시오.',            // 수동 값으로 0개(U-04)
    noOpenable: '열 수 있는 사진이 없습니다. 파일이나 폴더를 다시 열어 주십시오.',     // 목록에 읽지 못한 파일만 있음(U-10)
    disconnectedLoss: '내보내지 않은 작업은 다시 열면 남아 있지 않습니다.',           // 연결 끊김 글에 덧붙임(U-11)
    restarted: '프로그램이 다시 시작되어 목록이 비었습니다.',                       // 다시 뜬 프로그램에 붙었을 때 한 번(U-11)
    exportBusy: '내보내는 중에는 바꿀 수 없습니다. 내보내기가 끝난 뒤에 다시 해 주십시오.',   // P-03
    rulerSamePoint: '두 점이 같은 자리입니다. 자의 두 눈금을 따로 찍어 주십시오.',       // 계획 2.2(D-02)
    reread: '다시 읽기',                                                    // 원본이 바뀐 사진(U-02)
    notInImageJ: 'ImageJ에 없는 값',                                        // ImageJ 이름이 없는 열(D-01)
    // 아래는 2차 검증(R1)에서 더한 글입니다.
    manualEnter: 'Enter를 누르면 이 값으로 다시 분석합니다.',                    // 수동 값 칸에 채워 둔 값을 아직 보내지 않음(R1-01)
    manualEmpty: '값을 넣으면 그 값으로 다시 분석합니다.',                       // 분석한 사진에서 수동 값 칸이 비어 있음(R1-01)
    manualEmptyNew: '값을 넣고 분석을 눌러 주십시오.',                         // 분석 전 사진에서 수동 값 칸이 비어 있음(R1-01)
    unsentMessage: '아직 분석하지 않은 설정이 있어 내보내지 않았습니다.',           // 보내지 않은 설정이 남은 채 내보내기(R1-01)
    unsentAdvice: '분석을 누른 뒤 다시 내보내 주십시오.',
    unsentAdviceOthers: '아래 사진을 골라 분석을 누른 뒤 다시 내보내 주십시오.',
    exportAfterAnalysis: '고친 값으로 먼저 다시 분석합니다. 끝나면 이어서 내보냅니다.',   // 숫자를 고친 직후의 내보내기(R1-02)
    exportChainMessage: '다시 분석하지 못해 내보내지 않았습니다.',                // 그 다시 분석이 실패함(R1-02)
    exportChainAdvice: '오류를 확인한 뒤 다시 내보내 주십시오.',
    // 아래는 마무리 수정(R2·D·U)에서 더한 글입니다.
    exportAfterRunning: '분석이 끝나면 이어서 내보냅니다.',                     // 분석이 도는 동안 누른 내보내기(R2-01)
    noObjectsFound: '물체를 찾지 못했습니다.',                               // 0개 안내의 첫 문장(D-10)
    lowerMinArea: '최소 면적을 낮춰 보십시오.',                              // 찾은 조각이 모두 최소 면적보다 작음(D-10)
    lowerMinAreaOrValue: '최소 면적이나 임계값을 낮춰 보십시오.',               // 같은 경우, 수동 임계값(D-10)
    removeFromList: '목록에서 빼기',                                       // 파일 목록의 X 버튼(U-09)
    sourceKept: '원본 파일은 그대로입니다.',                                 // 목록에서 뺀 뒤의 알림(U-09)
    reopenRestores: '다시 열면 분석과 뺀 물체가 돌아옵니다.',                   // 분석한 사진을 뺐을 때 덧붙임(U-09)
    restored: '분석과 뺀 물체를 되살렸습니다.',                               // 뺐던 사진을 다시 열었을 때(U-09)
    // 아래는 SG 화면 단계 B(2026-12-10, 사용자 결정 '헷갈리지 않게')에서 더한 글입니다.
    sgTitle: 'SmartGrain 논문 정의(Tanabata 등 2012)',                      // [SG] 단추와 고른 물체의 'SG' 소제목 풍선 글
    sgSource: 'SmartGrain 논문 정의',                                       // SG 열의 머리글·값 풍선 글
    // SG 를 고른 동안 정의 단추 아래 한 줄. 창이 760 px 보다 좁으면 앞 문장(sgNoteLead)만 눈에 보이고 뒤 문장은
    // 화면 읽기 프로그램과 풍선 글로만 남습니다(app.css. 좁은 창에서 안내가 표 자리를 먹지 않게).
    sgNoteLead: 'SG: SmartGrain 논문 정의로 잰 값입니다.',
    sgNoteMore: 'ImageJ 정의와 값이 다른 것이 정상입니다. 충실도는 SG 정의가 없어 숨겼습니다.',
    // 세기 0 의 안내. 세기 1 이상의 안내('폭 … 보다 가는 부분을 지웁니다.')는 thinHelpText 가 짓습니다.
    // '해상도가 다르면 …'·'정사각형은 …' 두 줄은 index.html 에 글이 있고 여기서는 보이고 숨기기만 합니다.
    // 세기 0 의 안내. SG 화면 재수정(UX-02. 사용자가 맡긴 범위 '헷갈리지 않게'에서 검증 추천 A 를 따라 정함, 사용자 확인 권장.
    // 2차 RC-04: 사용자 답 '나머지는 추천안대로'는 그 앞의 검토 보고서 추천에 대한 것이라 근거로 적지 않음)에서 식(2N+1)을 빼고 뜻만
    // 적었습니다. 예전 글: '0이면 끕니다. 세기 N을 넣으면 폭이 2N+1 px보다 가는 부분(까락·지경)을 지웁니다.' 세기를 넣으면
    // 아래 thinHelpText 가 지우는 폭(mm·px)을 그대로 보입니다.
    // (바로잡음, 합치기 검증 재수정 R-03: UX-02 는 사용자가 보고 답하신 것이 아니라 작업자가 검증의 추천 A 를 골라 정한
    // 것입니다. 사용자 확인 전입니다. docs/DECISIONS.md '합치기 검증 재수정')
    thinOff: '0이면 끕니다. 세기를 올릴수록 더 굵은 까락·지경까지 지웁니다.',
    // 켜면 기존 열도 지운 모양으로 잼(세기 0 / 1 이상). 재수정(UX-02)에서 조사 겹침('…을 …을 … 모양으로')을 '모양에서'로
    thinScopeOff: '켜면 모든 값을 까락·지경을 지운 모양에서 잽니다.',
    thinScopeOn: '모든 값을 까락·지경을 지운 모양에서 잽니다.',
    thinRect: '정사각형은 비스듬한 부분을 더 넓게(최대 약 1.4배) 지웁니다.',      // 세기 1 이상에서 정사각형(index.html 과 같은 글)
    thinBadMessage: '까락·지경 제거 세기 값이 맞지 않습니다.',                      // 칸 아래 오류 글(서버의 bad_thin 과 같은 글)
    // 아래는 SG 화면 단계 C(2026-12-10)에서 더한 글입니다. SG 를 보며 내보냈을 때 '마지막 내보내기' 칸에 한 줄.
    exportQaLines: 'QA 그림에 SG 길이·폭 선을 넣었습니다.',
    // 아래는 SG 화면 재수정(2026-12-10, 검증 지적)에서 더한 글입니다.
    // 좁은 창(760 px 미만)에서 눈에 보이는 SG 안내 줄. 헷갈림을 막는 문장을 남깁니다(UX-08). 전체 글은 풍선 글과 화면 읽기
    // 프로그램에 그대로 있습니다. 안내 줄을 만드는 토막은 SG_NOTE_PIECES 입니다.
    sgNoteShort: 'SG: ImageJ 정의와 값이 다른 것이 정상입니다.',
    sgUnmeasured: 'SG로 잴 수 없음',                                        // SG 를 보는 동안 SG 값이 없는 행의 주의 칸(UX-01)
    // SG 를 보는 동안 결과 요약 아래 한 줄(V-FUNC-02·UX-01). SG 엔진 재수정 갈래(sgwork)가 내보낸 파일에 더한
    // 'SG 열 요약 계산' 줄과 같은 뜻입니다(두 갈래를 합치면 함께 있습니다. 2026-12-10 에 합쳤고, sgwork 는 그 갈래를
    // 만든 임시 작업 폴더의 이름입니다).
    sgMeanNote: (n) => 'SG로 잴 수 없는 물체 ' + n + '개는 SG 평균에서 뺐습니다.',
    // 세기를 1 이상으로 올렸을 때 통째로 지워진 조각의 수(UX-05). 무엇인지 단정하지 않고 어떤 조각인지만 적습니다(SG 화면
    // 재수정 2차 RC-02). 티끌·가는 선만이 아니라, 해상도가 낮거나 세기가 크면 지우는 폭보다 가는 낟알도 여기에 듭니다(합성
    // 장면을 150 dpi 로 줄이고 세기 15 이면 물체 23개가 모두 지워져 조각 37개). 예전 글: '통째로 지워진 작은 조각 N개(티끌·가는 선)'
    thinPieces: (n) => '통째로 지워진 조각 ' + n + '개(지우는 폭보다 가는 조각)',
    thinRectOff: '켜면 정사각형은 비스듬한 부분을 더 넓게(최대 약 1.4배) 지웁니다.',   // 세기 0 에서 정사각형(UX-07)
    // 아래는 Phase 5(색 범주, DESIGN_P5 5.7)에서 더한 글입니다.
    samplesGuideStart: '[표본 찍기]를 누른 뒤 사진에서 범주마다 대표 색을 눌러 주십시오.',
    samplesGuideBackground: "'배경' 표본을 찍을 차례입니다. 사진에서 물체가 없는 바탕을 눌러 주십시오.",
    samplesGuideTurn: (name) => "'" + name + "' 표본을 찍을 차례입니다. 사진에서 " + name + ' 부분을 눌러 주십시오.',
    samplesGuideMore: (name) => "모든 범주에 표본이 있습니다. 더 찍으면 고른 범주 '" + name + "'에 표본이 더해집니다.",
    samplesGuideReady: '모든 범주에 표본이 있습니다. [분석]을 눌러 주십시오.',
    samplesGuideAnalyzed: '표본색을 바꾼 뒤 [찍기 끝내기]나 [분석]을 누르면 이 사진을 다시 분석합니다.',
    samplesMissing: (names) => '표본이 없는 범주: ' + names.join(', ') + '. 모든 범주에 표본을 하나 이상 찍어 주십시오.',
    samplesMissingStale: '표본색이 바뀌어 다시 분석해야 합니다.',
    // 분석한 레시피와 지금 사진의 레시피가 다를 때(레시피만 바꾼 사진, 재수정 UI-05)
    samplesMissingRecipeStale: '레시피가 바뀌어 다시 분석해야 합니다.',
    // 배경이 아닌 범주가 없을 때(서버 no_category 와 같은 조건, 재수정 V5N-01)
    samplesNoCategory: '배경이 아닌 범주가 없습니다. [범주 더하기]로 잴 범주를 하나 이상 더해 주십시오.',
    recipeAnalyzed: (photo, now) => "이 사진은 '" + photo + "'" + roParticle(photo) + ' 분석했습니다. 지금 레시피는 '
      + "'" + now + "'입니다.",
    recipeOfPhoto: (photo, now) => "이 사진의 레시피는 '" + photo + "'입니다. 지금 레시피는 '" + now + "'입니다.",
    pickOn: '찍기 끝내기',
    pickOff: '표본 찍기',
    pickStarted: '표본 찍기를 시작했습니다. 사진을 누르면 고른 범주에 표본이 더해집니다.',
    pickEnded: '표본 찍기를 마쳤습니다.',
    pickEndedAnalyze: '표본 찍기를 마쳤습니다. 바뀐 표본색으로 다시 분석합니다.',
    pickBusy: '앞 표본을 보내는 중입니다.',
    pickQueued: (n) => '누른 자리를 차례로 넣습니다. 남은 자리는 ' + n + '개입니다.',   // 재수정 UI-09
    historyDeferred: '표본을 넣은 뒤 되돌립니다.',
    pointAdded: (name, rgb) => "'" + name + "'에 표본을 더했습니다. R " + rgb[0] + ', G ' + rgb[1] + ', B ' + rgb[2] + '.',
    pointCount: (n) => (n > 0 ? '표본 ' + n + '개' : '표본 없음'),
    pointRemoveLabel: (name, n) => name + ' 표본 ' + n + ' 지우기',
    recipeDropped: '레시피를 바꿔 보내지 않은 설정은 버렸습니다.',
    recipeSaved: (name) => "'" + name + "' 레시피를 저장했습니다. 레시피 목록의 '내 레시피'에서 고를 수 있습니다.",
    recipeOverwritten: (name) => "'" + name + "' 레시피를 덮어썼습니다.",
    recipeSkipped: (files) => '읽지 못한 내 레시피 파일이 있습니다: ' + files.join(', ') + '. 파일 내용을 확인해 주십시오.',
    overlayFailed: '색 범주 그림을 받지 못했습니다. 다시 분석해 주십시오.',
    summaryCategory: '범주 평균 비율',
    meanColorNote: '평균 색은 같은 장비·같은 설정으로 찍은 사진끼리만 비교합니다.',
    renameNote: (name) => "'" + name + "' 범주의 새 이름을 넣어 주십시오.",
    recipeGroupBase: '기본',
    recipeGroupMine: '내 레시피',
    // 아래는 Phase 6(부분 영역, 설계 6.8)에서 더한 글입니다. '배 비율' 대신 '배면적비'(2차원 면적비)라고 적습니다.
    partsGuideColor: "배는 '배' 범주의 표본색으로 찾습니다. 표본을 찍고 분석하면 낟알마다 배면적비가 나옵니다.",
    partsGuideDraw: '[영역 그리기]를 누른 뒤 낟알의 배 둘레를 차례로 눌러 주십시오. 첫 점을 다시 누르거나, 마지막 점을 두 번'
      + ' 누르거나, Enter를 누르면 닫힙니다.',
    partsGuideDrawNotAnalyzed: '영역은 분석한 뒤에 그릴 수 있습니다. 먼저 [분석]을 눌러 주십시오.',
    // 모두 분석하는 동안([영역 그리기]가 잠김)의 안내(Phase 7 검증 재수정 RV-3)
    partsGuideBatch: '모두 분석하는 동안에는 영역을 그릴 수 없습니다. 끝난 뒤에 [영역 그리기]를 눌러 주십시오.',
    partsGuideLumen: '강(가운데 빈 곳)은 단면 안의 가장 큰 구멍으로 자동으로 찾습니다.',
    drawStarted: '영역 그리기를 켰습니다. 사진을 눌러 꼭짓점을 찍어 주십시오. Esc를 누르면 그리던 영역을 버립니다.',
    drawEnded: '영역 그리기를 껐습니다.',
    draftPoints: (n) => '꼭짓점 ' + n + '개를 찍었습니다. 첫 점을 다시 누르거나 Enter로 닫아 주십시오.',
    regionTooFew: '꼭짓점을 3개 이상 찍은 뒤 닫아 주십시오.',
    regionDiscarded: '그리던 영역을 버렸습니다.',
    regionQueued: (n) => '앞 영역을 저장하는 중입니다. 닫은 영역 ' + n + '개가 기다립니다.',
    regionBusy: '앞 영역을 저장하는 중입니다. 잠시 뒤 다시 닫아 주십시오.',
    regionAdded: (label, pct) => label + '번 물체에 영역을 더했습니다. 배면적비 ' + pct + ' %입니다.',
    regionCleared: '영역을 지웠습니다.',
    sourceColor: '배를 색으로 잽니다.',
    sourceDraw: '배를 그린 영역으로 잽니다.',
    brushLater: '붓은 다음 판에 넣습니다. 지금은 다각형으로 그려 주십시오.',
    areaRatioHelp: '여기의 배면적비와 배/배유 면적비는 사진에서 잰 2차원 면적의 비율입니다. 벼 거대배 연구의 배 비율은'
      + ' 대부분 배와 배유를 떼어 잰 무게의 비율(배/배유 무게비, 현미 중 쌀눈 무게 비율)이므로 값을 바로 견주지 마십시오.'
      + ' 면적비는 이와 정의가 다른 대용 지표입니다. 무게비가 필요하면 일부 시료로 면적비와 무게비의 관계를 먼저 확인해'
      + ' 주십시오.',
    lumenRatioHelp: '강면적비는 단면 사진에서 잰 2차원 면적비입니다.',
    partsGuideStale: '지금 고른 레시피가 이 결과를 낸 레시피와 다릅니다. 다시 분석한 뒤 영역을 그려 주십시오.',
    regionExportLocked: '내보내는 동안에는 영역을 닫을 수 없습니다. 찍은 꼭짓점은 그대로 있으니 내보내기가 끝난 뒤 닫아'
      + ' 주십시오.',
    regionClipped: (pct) => '그린 영역 가운데 ' + pct + " %만 낟알 안이라 넣었습니다. 낟알 윤곽이 배를 빠뜨렸으면 '배'"
      + ' 범주에도 표본을 찍고 다시 분석해 주십시오.',
    regionClippedOthers: (pct) => '그린 영역이 다른 낟알에도 걸쳐 ' + pct + ' %만 이 낟알에 넣었습니다. 다른 낟알에 든'
      + ' 부분은 넣지 않았습니다. 낟알 하나 안에만 그려 주십시오.',
    drawSamplesHint: "배 색이 배유와 많이 다르면 '배' 범주에도 표본을 찍어 두십시오. 찍지 않으면 배 자리가 배경으로"
      + ' 분류되어 낟알 윤곽에서 빠질 수 있습니다.',
    regionsNotDrawn: (n) => '영역 꼭짓점이 많아 영역 ' + n + '개는 사진 위에 그리지 않았습니다. 값에는 모두 들어 있습니다.',
    orphansCleared: (n) => '주인 없는 영역 ' + n + '개를 지웠습니다.',
    // 아래 넷은 설계 6.5 의 '고른 물체' 칸 줄과, 화면 구현에서 더한 글입니다.
    partsHead: '부분 영역',
    embryoPieces: (n, pct) => '배 조각 ' + n + '개(길이·폭은 가장 큰 조각으로 잼, 가장 큰 조각 밖 배 픽셀 ' + pct + ' %)',
    noRegionOnObject: '이 낟알에는 영역을 그리지 않았습니다.',
    lumenNotFound: '강을 찾지 못했습니다. 강면적·강면적비·등가벽두께는 빈칸입니다.',
    regionCount: (n) => '이 사진에 그린 영역은 ' + n + '개입니다.',
    regionWait: '다른 요청을 처리하는 중이라 닫지 않았습니다. 찍은 꼭짓점은 그대로 있으니 잠시 뒤 다시 닫아 주십시오.',
    // 아래는 Phase 7(모두 분석, DESIGN_P7 6.8 의 글 표)에서 더한 글입니다. 진행·끝·멈춤 줄은 서버가 progress_text 로
    // 만들어 보내므로 여기에 없습니다(화면은 그 글을 그대로 한 줄로 보이고 덧붙이지 않음).
    batchButton: '모두 분석',
    batchStartButton: '분석 시작',
    batchCancelButton: '그만두기',
    batchCloseButton: '닫기',
    batchStopButton: '멈추기',
    batchRetryButton: '다시 시도',
    batchRetryAllButton: '모두 다시 시도',
    batchMore: (n) => '나머지 ' + n + '장 보기',
    batchLess: '접기',
    batchRunning: '모두 분석하는 중',
    batchStopping: '지금 사진까지 분석하고 멈춥니다.',
    batchNotDone: (n) => '남은 사진 ' + n + '장은 분석하지 않았습니다.',
    batchNow: (name) => '지금: ' + name,
    // 진행 줄의 '실패 N장'(이번 일괄)과 다른 수임을 밝힙니다: 목록에 남은 실패 사진 모두(검증 재수정 U7)
    batchFailHead: (n) => '실패 목록 ' + n + '장',
    batchBusy: '모두 분석하는 중에는 바꿀 수 없습니다. [멈추기]를 누르거나 끝난 뒤에 다시 해 주십시오.',
    batchNeedSamples: '표본색을 모두 찍은 뒤에 모두 분석할 수 있습니다.',
    batchNeedDraft: '그리던 영역을 닫거나 지운 뒤에 모두 분석할 수 있습니다.',
    batchConflict: '사진이 그사이 바뀌어 시작하지 않았습니다. [모두 분석]을 다시 눌러 주십시오.',
    // 확인 상자(DESIGN_P7 6.3)
    batchPlanLead: (photo, recipe, method, n) => "'" + photo + "'의 설정(" + recipe + ' · ' + method + ')으로 사진 ' + n
      + '장을 차례로 분석합니다.',
    batchPlanAlready: (n) => '이미 같은 설정으로 분석한 사진 ' + n + '장은 건너뜁니다.',
    batchPlanCannot: (n) => '분석할 수 없는 사진 ' + n + '장은 실패 목록에 넣습니다.',
    batchPlanRecipe: (n, name) => '다른 레시피로 분석했거나 다른 레시피가 정해진 사진 ' + n + "장도 '" + name + "'"
      + roParticle(name) + ' 다시 분석합니다.',
    batchPlanNoScale: (n) => '파일에 해상도가 없는 사진 ' + n + '장은 px 로 잽니다. 내보내기 전에 그 사진의 축척을 넣어'
      + ' 주십시오.',
    batchPlanParts: (how) => '배 재는 법(' + how + ')도 모든 사진에 씁니다.',
    batchPlanScale: '축척은 사진마다 자기 것을 씁니다.',
    batchPlanNone: '분석할 사진이 없습니다. 열린 사진을 모두 지금 설정으로 분석했습니다.',
    batchPartsColor: '색으로',
    batchPartsDraw: '직접 그리기',
    batchCaution: '주의',          // 확인 상자·알림의 '주의' 라벨(DESIGN 6장의 '주의' 표시 꼴)
    // 화면 구현에서 더한 글: [모두 분석]을 누를 때 지금 사진에 보내지 않은 설정이 있으면 그 설정으로 먼저 분석합니다(설정
    // 칸에 보이는 값과 다른 설정으로 모든 사진을 분석하지 않게). 그 분석을 하지 못했을 때만 이 글을 보입니다
    batchUnsentMessage: '지금 사진의 바꾼 설정을 분석하지 못해 모두 분석을 시작하지 않았습니다.',
    batchUnsentAdvice: '설정 칸을 확인하고 [분석]을 누른 뒤 다시 해 주십시오.',
    // Phase 8 화면 다듬기에서 더한 글(DESIGN 7장: 안내는 지금 상태와 맞게, 무엇이 안 됐는지 + 할 일)
    leftOutNowAnalyzed: '이제 분석했습니다. 다시 내보내면 들어갑니다.',          // P8-10
    photoUnreadable: '이 사진을 읽지 못했습니다.',                               // P8-09(가운데 사진 칸)
    photoUnreadableNext: '목록에서 다른 사진을 골라 주십시오.',
    batchNeedReadable: '읽을 수 있는 사진을 고르면 모두 분석할 수 있습니다.',     // P8-09([모두 분석] 아래)
    // 모두 분석이 도는 동안 결과가 없는 사진의 표 자리 글([분석]이 잠겨 있으므로 누르라고 하지 않음, 검증 재수정 U4)
    batchTableWait: '모두 분석하는 중입니다. 이 사진을 분석하면 결과가 여기에 나옵니다.',
    // 사각형 고르기(Phase 10 P10-5). 켜고 끌 때와 고른 뒤의 화면 읽기 글, 사각형 안에 다 든 물체가 없을 때의 잠깐 알림
    boxOn: '사각형 고르기를 켰습니다. 사진에서 끌면 사각형 안에 다 들어간 물체를 더 고릅니다. Esc를 누르면 끕니다.',
    boxOff: '사각형 고르기를 껐습니다.',
    boxPicked: (n, total) => '사각형 안의 물체 ' + n + '개를 골랐습니다. 고른 물체는 모두 ' + total + '개입니다.',
    boxEmpty: '사각형 안에 다 들어간 물체가 없습니다. 물체 전체가 들어가게 그려 주십시오.',
    // 표시로 고르기(Phase 10 P10-4). 단추 이름(화면 읽기), 설명(풍선 글), 고른 뒤의 화면 읽기 글
    markPickName: (name, n) => name + ' ' + n + '개 고르기',
    markPickTitle: (glyph, meaning, n) => '번호 옆에 ' + glyph + '가 붙은 물체(' + meaning + ') 가운데 아직 빼지 않은 '
      + n + '개를 고릅니다. 빼려면 고른 뒤 [빼기]를 누르십시오.',
    // 고를 물체 가운데 다른 표시가 먼저라 번호 옆 글자가 그 기호가 아닌 물체(한 물체에 글자는 하나: '?' > '△' > '싸' > '!')가
    // 있을 때의 설명(Phase 10 재수정 V2-V2-02). 단추는 표시(flags)로 세고 고르므로 그런 물체도 함께 고릅니다.
    markPickTitleMixed: (name, glyph, meaning, n, other) => name + ' 표시가 붙은 물체(' + meaning + ') 가운데 아직 빼지 않은 '
      + n + '개를 고릅니다. 그 가운데 ' + other + '개는 다른 표시가 먼저라 번호 옆 글자가 ' + glyph + '가 아닙니다. '
      + '빼려면 고른 뒤 [빼기]를 누르십시오.',
    markPickTitleNone: (glyph) => '번호 옆에 ' + glyph + '가 붙은 물체 가운데 빼지 않은 것이 없습니다.',
    markPicked: (name, n) => name + ' 표시가 붙은 물체 ' + n + '개를 골랐습니다. 빼려면 [빼기]를 누르십시오.',
    // Phase 11(P11-D·E·F·G). 알림 안 단추는 모두 보조 단추입니다(DESIGN 6장: 채운 주 버튼은 한 화면에 하나)
    suggestButton: '표본 자동 찍기',
    suggestBusy: '표본을 고르고 있습니다',
    suggestTitle: '이 사진에서 배경(종이·여백)과 낟알 표본을 자동으로 찍고 다시 분석합니다. 레시피는 '
      + "'종자 형태(표본색)'으로 바뀝니다. Ctrl+Z 한 번으로 되돌립니다.",
    suggestFailedTitle: '표본을 자동으로 찍지 못했습니다.',
    suggestDone: (n) => '표본 ' + n + '개를 자동으로 찍고 다시 분석합니다. 사진 위 점을 확인해 주십시오.',
    // 레시피가 바뀐 때(재수정 1차 V11UI-01·05): 바뀐 레시피와, 고친 설정(최소 면적 등)은 그대로라는 것을 함께 알립니다
    suggestDoneRecipe: (n) => '표본 ' + n + "개를 자동으로 찍고 레시피를 '종자 형태(표본색)'으로 바꿔 다시 분석합니다. "
      + '고친 설정(최소 면적 등)은 그대로 둡니다. 사진 위 점을 확인해 주십시오.',
    // 표본색 칸: 자동으로 찍은 점이 있을 때(갈래 E11 넘김 (3): 제안 점을 사용자가 확인하게)
    // 재수정 3차(규칙 S3, 독립 검증 V11a-P11V-E2): 색이 다른 낟알 무리마다 낟알 점을 찍습니다('낟알 1'·'낟알 2'·'낟알 3').
    // 어느 색은 찍지 못할 수 있으므로(색은 최대 셋, 낟알이 셋보다 적은 색은 무리가 되지 않음) 빠진 색은 손으로 더 찍게 알립니다
    suggestCheck: '자동으로 찍은 점입니다. 사진 위 점이 종이·여백과 낟알 위에 있는지 확인해 주십시오. '
      + "색이 다른 낟알(흑미·적미 등)이 섞였으면 색마다 '낟알 1'·'낟알 2'처럼 점을 찍습니다. 점이 없는 색의 낟알이 "
      + "있으면 그 낟알에 '낟알' 표본을 한 점 더 찍어 주십시오. 틀린 점은 [표본 지우기]로 지우고 손으로 찍어 주십시오.",
    pointAuto: '자동',
    // 작은 물체가 많다는 알림 안의 제안 값(P11-E, 사용법 8.1)
    minAreaSuggestText: (value) => '제안 값은 ' + value + '입니다. 10번째로 큰 물체 넓이의 10분의 1을 유효숫자 두 자리로'
      + ' 내린 값으로, 낟알을 잃지 않는 아래쪽 값입니다.',
    minAreaSuggestButton: '제안 값으로 다시 분석',
    // 중간색 알림 안(P11-F). 고르기만 하고 빼기는 [빼기]로 사용자가 합니다
    midtonePickName: (n) => '사이에 낀 물체 ' + n + '개 고르기',
    midtonePickTitle: '두 배경 색 사이에 낀 물체 가운데 아직 빼지 않은 것을 고릅니다. 빼려면 고른 뒤 [빼기]를 누르십시오.',
    midtonePickNone: '두 배경 색 사이에 낀 물체 가운데 빼지 않은 것이 없습니다.',
    midtonePicked: (n) => '두 배경 색 사이에 낀 물체 ' + n + '개를 골랐습니다. 빼려면 [빼기]를 누르십시오.',
    // 모두 분석 확인 상자(P11-G)
    batchSuggestName: '사진마다 표본 자동 찍기',
    batchSuggestOn: '사진마다 표본을 자동으로 찍습니다. 찍지 못한 사진은 이 사진의 표본으로 분석하고 주의를 붙입니다.',
    batchSuggestOff: '모든 사진을 이 사진의 표본으로 분석합니다.',
    batchSuggestFailed: (n) => '표본 자동 찍기 실패 ' + n + '장(이 사진의 표본으로 분석함)',
    suggestFailedMark: '표본 자동 찍기 실패',
  };
  // SG 안내 줄의 토막: [글, 좁은 창에서 눈에만 숨길지]. 이어 붙이면 sgNoteLead + ' ' + sgNoteMore 와 같습니다(시험이 봄).
  // 좁은 창에서는 숨기지 않은 토막만 보여 TEXT.sgNoteShort 가 됩니다(SG 화면 재수정 UX-08).
  const SG_NOTE_PIECES = [
    ['SG: ', false],
    ['SmartGrain 논문 정의로 잰 값입니다. ', true],
    ['ImageJ 정의와 값이 다른 것이 정상입니다.', false],
    [' 충실도는 SG 정의가 없어 숨겼습니다.', true],
  ];
  // 길이·폭 정의 가운데 SmartGrain 논문 정의(SG 화면 단계 B). 종자 레시피의 결과에만 있습니다(서버가 definitions 에 넣음).
  const SG_DEFINITION = 'SG';
  // 까락·지경 제거 세기의 범위(서버가 recipe.thin_limits 로 보냅니다. 받기 전에만 이 값을 씁니다)
  const THIN_LIMITS_DEFAULT = {min: 0, max: 15, kernels: ['disk', 'rect'], default_kernel: 'disk'};
  const RESTART_KEY = 'plantimg.restarted';   // 다시 뜬 프로그램에 붙어 화면을 새로 열 때 남기는 표시(sessionStorage)

  // 물체 표시(flags)의 뜻(계획 2.4: 분리로 생김, 테두리에 닿음, 분리 의심. Phase 10 P10-3: 뺄 물체 후보 둘)
  const FLAG_TEXT = {
    split: '분리로 생김',
    edge: '테두리에 닿음',
    split_suspect: '분리 의심',
    odd_shape: '모양 다름',
    short_piece: '싸라기 의심',
  };
  // 뺄 물체 후보 표시(Phase 10, 엔진 plantimg/pipeline.py 의 ODD_SHAPE_FLAG·SHORT_PIECE_FLAG)와 사진 위 번호 옆 글자
  // (plantimg/qa.py 의 ODD_MARK·SHORT_MARK, 서버 rows[].mark), 단추 아이디. 표시로 고르기(P10-4)와 '주의' 칸이 씁니다.
  // meaning 은 단추 풍선 글에 적는 짧은 뜻입니다(엔진 알림의 message 와 같은 뜻).
  const MARK_PICKS = [
    {flag: 'odd_shape', glyph: '△', button: 'pick-odd-button', meaning: '낟알이 아닐 수 있음'},
    {flag: 'short_piece', glyph: '싸', button: 'pick-short-button', meaning: '길이가 짧음'},
  ];
  const STATUS_TEXT = {
    analyzed: '분석함',
    stale: '다시 분석 필요',
    failed: '읽지 못함',
  };
  const STATUS_ICON = {
    analyzed: 'icon-check',
    stale: 'icon-refresh',
    // 읽지 못함은 원 안 느낌표입니다. 같은 줄의 [목록에서 빼기] 버튼이 X 라 상태 기호까지 X 이면 둘이 헷갈립니다(검증 V2-04).
    failed: 'icon-alert',
  };
  // 개체별 표에 보이는 열(계획 2.1: 번호, 면적, 길이, 폭, 장폭비, 둘레, 원형도, 충실도, 주의).
  // 길이·폭·장폭비는 고른 정의의 열(columns[].group·role)입니다. 나머지 열은 '고른 물체' 칸에서 봅니다.
  const TABLE_BEFORE_GROUP = ['Area'];
  const TABLE_AFTER_GROUP = ['Perim.', 'Circ.', 'Solidity'];
  const ROLES = ['length', 'width', 'ratio'];

  // ---------------------------------------------------------------------------
  // 상태
  // ---------------------------------------------------------------------------

  const state = {
    token: '',
    runId: null,
    offline: false,
    recipe: null,
    images: [],             // /api/state 의 images(사진 요약)
    lastExport: null,
    currentId: null,        // 지금 보는 사진 번호
    loadingId: null,        // 읽는 중인 사진 번호
    info: null,             // GET /api/images/<id> 의 본문
    version: 0,             // 화면이 아는 지금 사진의 판 번호
    result: null,           // GET /result 의 본문
    rowByLabel: new Map(),
    rowEls: new Map(),      // 번호 → {tr, cells(역할 → td), note(td)}
    order: [],              // 표에 보이는 순서의 번호
    definition: null,       // 표에서 고른 길이·폭 정의
    sort: {key: null, dir: 1},
    selection: new Set(),
    anchor: null,
    cursor: null,
    hover: null,
    history: null,
    view: {outlines: true, numbers: true, autoExcluded: false},
    overlay: new Map(),       // 사진 번호 → 아직 서버 상태가 되지 않은 설정(분석 전에 바꾼 값, 분석을 기다리는 값)
    // 설정을 바꿀 때마다 1씩 올려 그 overlay 의 gen 에 적는 번호. 분석 요청을 보낸 뒤 설정이 또 바뀌었는지 보려고 씁니다
    // (SG 화면 재수정 V-FUNC-01: 분석이 끝날 때 보내지 않은 새 값까지 지우던 것)
    overlayGen: 0,
    // 사진 번호 → 서버가 마지막으로 받은 분석 요청에 실려 있던 overlay 의 번호(startAnalysis 가 적음). 화면이 설정을 싣지
    // 않은 작업(축척 바꾸기, 새로 고침 뒤 찾은 작업)이 끝날 때 '이미 보낸 변경'과 '아직 보내지 않은 변경'을 가릅니다(RC2-01)
    sentGen: new Map(),
    pendingScale: new Map(),  // 사진 번호 → 다시 분석이 끝나면 쓰일 축척
    analysisJobs: new Map(),  // 사진 번호 → 따라가고 있는 분석 작업 번호
    requestWarnings: new Map(),  // 사진 번호 → 분석 요청의 답에 온 주의(남은 메모리 등)
    errors: [],             // [{source, message, advice, names, detail, actions}]
    notes: [],              // [{source, imageId, kind, title, message, advice, items}]
    scaleError: null,
    ruler: {active: false, points: []},
    boxSelect: false,         // [사각형 고르기]를 켰는지(Phase 10 P10-5). 켜면 사진에서 그냥 끌어도 사각형으로 고릅니다
    minAreaSuggestion: null,  // [제안 값으로 다시 분석]을 누른 사진 번호(다음 분석 요청 한 번에만 실음, Phase 11 P11-E)
    batchSuggest: null,       // 모두 분석 확인 상자의 '사진마다 표본 자동 찍기'(null 이면 계획의 기본값, Phase 11 P11-G)
    fileCursor: null,
    busy: new Set(),
    progress: new Map(),    // 열쇠 → {text, fraction, since}
    seq: {load: 0, info: 0, result: 0},
    dpiShown: '',
    paperShown: '',         // 용지 칸에 마지막으로 맞춘 값('가로×세로' 글, Phase 9 갈래 S)
    paperSync: false,       // 방금 적용한 용지 값은 칸에 초점이 있어도 서버가 받은 값으로 맞춥니다(dpiSync 와 같음)
    focusTableAfterAnalysis: false,
    tilesFailed: null,      // 타일을 끝내 받지 못한 사진 번호(다른 창이 다른 사진을 골랐을 때 등, 검증 P-04)
    restarted: false,       // 다시 뜬 프로그램에 붙어 새로 연 화면(목록이 비었다고 한 번 알립니다, 검증 U-11)
    manualDraft: null,      // 수동 임계값 칸에 미리 채운 값(아직 서버에 보내지 않음, 검증 U-04)
    exportAfter: null,      // {id, imageIds}: 그 사진의 다시 분석이 끝나면 이어서 내보냅니다(검증 R1-02)
    unsentShown: '',        // 파일 목록을 마지막으로 그릴 때 '보내지 않은 설정'이 있던 사진 번호(검증 R2-02)
    // 아래는 Phase 5(색 범주, DESIGN_P5 5장)에서 더한 화면 상태입니다. 순서 장치가 아니라 state.ruler 와 같은 화면 상태입니다.
    recipeId: null,         // 세션의 지금 레시피 id(/api/state 의 recipe_id)
    recipes: [],            // 고를 수 있는 레시피(기본 넷, 그다음 내 레시피). 원소는 서버의 레시피 보기 + group·kind
    myRecipesDir: null,     // '내 레시피' 폴더(없으면 [레시피로 저장]을 숨김)
    recipesSkipped: [],     // 읽지 못한 내 레시피 파일 [{file, message}]
    recipeCursor: null,     // 레시피 목록에서 키보드가 가리키는 레시피 id
    samplePick: {active: false, category: null},   // 표본 찍기 모드와 고른 범주
    categoryEdit: null,     // 이름을 바꾸는 범주 이름(이름 바꾸기 칸이 열렸을 때)
    categoryShown: false,   // 사진 위에 색 범주를 칠해 보는지(화면 상태. 사진을 바꿔도 그대로)
    categoryAlpha: 60,      // 색 범주 진하기(%, 0~100)
    categoryImage: null,    // {key: '사진 번호/분석 번호', bitmap} 받아 푼 겹쳐 보기 그림
    categoryLoading: null,  // 받는 중인 겹쳐 보기 그림의 열쇠
    saveOverwrite: null,    // 덮어쓸지 묻는 레시피 이름
    samplesError: null,     // 표본색 칸 아래 오류 글
    categoryFailed: null,   // 받지 못한 겹쳐 보기 그림의 열쇠([색 범주] 단추를 숨김)
    // 아래는 Phase 6(부분 영역, 설계 6.3)에서 더한 화면 상태입니다. 순서 장치가 아니라 state.ruler 와 같은 화면 상태입니다.
    draw: {active: false, points: []},   // 영역 그리기 방식과 그리는 중인 꼭짓점(원본 좌표 [[x, y], ...])
    partsError: null,       // 부분 영역 칸 아래 오류 글(서버의 message + advice)
    partsHint: null,        // 부분 영역 안내 줄을 잠깐 바꾸는 글(닫을 수 없는 까닭 등). 다음 누르기·그리기에서 지웁니다
    partsBaseWarnings: [],  // 결과 경고에서 부분 영역 경고(맨 끝)를 뺀 목록. 영역 답이 오면 그 끝만 바꿉니다
    // 아래는 Phase 7(모두 분석, DESIGN_P7 6.2)에서 더한 화면 상태입니다. 순서 장치가 아니라 서버가 준 일괄 보기를 적어 둔
    // 것입니다. 일괄의 차례는 서버(작업 줄 하나)가 정하고, 화면은 GET /api/jobs/b<n> 으로 묻기만 합니다.
    // batch: {id, status, progressText(서버 글 그대로), data(일괄 dict), error} 또는 null
    batch: null,
    // batchPlan: 펼친 확인 상자 {plan(GET /api/batch/plan 의 답), imageId, version, gen(그때의 보낼 설정 번호)} 또는 null.
    // 펼친 뒤 사진·판 번호·보낼 설정이 바뀌면 닫습니다(틀이 바뀌었으므로, DESIGN_P7 6.3 의 6)
    batchPlan: null,
    batchStopSent: null,    // [멈추기]를 보낸 일괄 번호(단추를 잠그고 '지금 사진까지 …' 를 보입니다)
    batchFailOpen: false,   // 실패 목록을 다 펼쳤는지([나머지 N장 보기])
  };

  let viewer = null;
  let measureLinesOn = false;      // viewer 에 SG 길이 선·폭 선을 켜 두었는지(syncMeasureLines)
  let tableHeightChosen = false;   // 쓰는 사람이 표 높이를 정했는지(띠를 끌었거나 기억해 둔 값이 있음)
  let toastTimer = null;
  let pingTimer = null;
  const timers = new Map();

  // ---------------------------------------------------------------------------
  // 작은 도움 함수
  // ---------------------------------------------------------------------------

  function $(id) {
    return document.getElementById(id);
  }

  /** 요소를 만듭니다. props: class, text, dataset, on<사건>, 그 밖은 속성. children: 요소·글·null */
  function el(tag, props, ...children) {
    const node = document.createElement(tag);
    if (props) {
      for (const key of Object.keys(props)) {
        const value = props[key];
        if (value === null || value === undefined || value === false) {
          continue;
        }
        if (key === 'class') {
          node.className = value;
        } else if (key === 'text') {
          node.textContent = value;
        } else if (key === 'dataset') {
          Object.assign(node.dataset, value);
        } else if (key.startsWith('on')) {
          node.addEventListener(key.slice(2), value);
        } else {
          node.setAttribute(key, value === true ? '' : String(value));
        }
      }
    }
    for (const child of children.flat()) {
      if (child !== null && child !== undefined && child !== false) {
        node.append(child);
      }
    }
    return node;
  }

  function clear(node) {
    node.textContent = '';
    return node;
  }

  /** 이름 뒤에 붙는 조사 '로'/'으로'(받침이 있으면 '으로', 받침이 ㄹ 이거나 없으면 '로'). 한글이 아니면 '로'. */
  function roParticle(name) {
    const text = String(name || '');
    const code = text.charCodeAt(text.length - 1) - 0xac00;
    if (!(code >= 0 && code <= 11171)) {
      return '로';
    }
    const last = code % 28;
    return last === 0 || last === 8 ? '로' : '으로';
  }

  /** 이름 뒤 조사: 받침이 있으면 앞 글, 없으면 뒤 글(한글이 아니면 뒤 글). 예: pairParticle('잎 변색·병반', '을', '를') */
  function pairParticle(name, withFinal, withoutFinal) {
    const text = String(name || '');
    const code = text.charCodeAt(text.length - 1) - 0xac00;
    if (!(code >= 0 && code <= 11171)) {
      return withoutFinal;
    }
    return code % 28 === 0 ? withoutFinal : withFinal;
  }

  /** 잰 색(0~255 정수 셋)을 '#' + 두 자리 16진 셋 글로 바꿉니다. 표본색 칩과 사진 위 표본 점에만 씁니다(DESIGN 2.4 '색 범주':
      표본색은 토큰이 아니라 잰 자료입니다). 값이 맞지 않으면 null. */
  function colorFromRgb(r, g, b) {
    const parts = [r, g, b];
    if (!parts.every((v) => Number.isInteger(v) && v >= 0 && v <= 255)) {
      return null;
    }
    return '#' + parts.map((v) => v.toString(16).padStart(2, '0')).join('');
  }

  /** 표본색 칩: 12 px 네모. 칠은 SVG 의 fill 로 넣습니다(화면 코드는 style 로 색을 넣지 않습니다). 색이 없으면 점선 빈 칩. */
  function colorChip(rgb) {
    const color = Array.isArray(rgb) && rgb.length === 3 ? colorFromRgb(rgb[0], rgb[1], rgb[2]) : null;
    if (!color) {
      return el('span', {class: 'legend-chip is-empty', 'aria-hidden': 'true'});
    }
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('class', 'legend-chip');
    svg.setAttribute('viewBox', '0 0 12 12');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    svg.setAttribute('data-measured-color', '');
    const rect = document.createElementNS(ns, 'rect');
    rect.setAttribute('width', '12');
    rect.setAttribute('height', '12');
    rect.setAttribute('fill', color);
    svg.append(rect);
    return svg;
  }

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  function isNumber(value) {
    return typeof value === 'number' && Number.isFinite(value);
  }

  function trimZeros(text) {
    return text.indexOf('.') >= 0 ? text.replace(/0+$/, '').replace(/\.$/, '') : text;
  }

  /** 표와 요약의 값: 자릿수만 줄여 보입니다. 값이 없으면(null) 줄표입니다. */
  function fmt(value, digits) {
    return isNumber(value) ? value.toFixed(digits) : '–';
  }

  function fmtDpi(dpi) {
    return isNumber(dpi) ? trimZeros(dpi.toFixed(1)) : '–';
  }

  function fmtDpiFile(dpi) {
    return isNumber(dpi) ? trimZeros(dpi.toFixed(4)) : '–';
  }

  function fmtMmPerPx(mm) {
    return isNumber(mm) ? mm.toPrecision(4) : '–';
  }

  // 용지 축척(Phase 9 갈래 S): 지금 축척이 용지가 아니면 용지 칸에 채워 두는 값(A4, mm). 서버의 session.PAPER_A4_MM 과
  // 같은 값입니다(tests/unit/test_app_static_paper.py 가 견줍니다).
  const PAPER_DEFAULT_MM = [210, 297];

  function scaleText(scale) {
    if (!scale || !isNumber(scale.mm_per_px)) {
      return TEXT.noScale;
    }
    return fmtDpi(scale.dpi) + ' dpi · ' + fmtMmPerPx(scale.mm_per_px) + ' mm/px';
  }

  function baseName(path) {
    const parts = String(path).split(/[\\/]/).filter(Boolean);
    return parts.length ? parts[parts.length - 1] : String(path);
  }

  /** 입력칸의 글 → 서버에 보낼 값. 빈칸은 null, 숫자가 아니면 글 그대로(서버가 자기 글로 거절합니다). */
  function parseNumber(text) {
    const trimmed = String(text).trim();
    if (trimmed === '') {
      return null;
    }
    const value = Number(trimmed);
    return Number.isFinite(value) ? value : trimmed;
  }

  function isTextField(node) {
    if (!node || !node.tagName) {
      return false;
    }
    const tag = node.tagName.toLowerCase();
    return tag === 'textarea' || (tag === 'input' && !node.readOnly) || node.isContentEditable;
  }

  /** 잠깐 기다렸다가 한 번만 합니다. 같은 열쇠로 다시 부르면 앞의 것은 버립니다(마지막 것만). owner 는 누구의 일인지
      적어 둡니다(설정 숫자 칸은 사진 id. numberWaiting 이 봅니다, SG 화면 재수정 2차 RC-01). */
  function debounce(key, ms, fn, owner) {
    cancelDebounce(key);
    const entry = {fn: fn, timer: null, owner: owner};
    entry.timer = setTimeout(() => {
      timers.delete(key);
      fn();
    }, ms);
    timers.set(key, entry);
  }

  function cancelDebounce(key) {
    const entry = timers.get(key);
    if (entry) {
      clearTimeout(entry.timer);
      timers.delete(key);
    }
  }

  /** 기다리던 일이 있으면 지금 합니다. */
  function flushDebounce(key) {
    const entry = timers.get(key);
    if (entry) {
      clearTimeout(entry.timer);
      timers.delete(key);
      entry.fn();
    }
  }

  function viewerCall(name, ...args) {
    if (!viewer || typeof viewer[name] !== 'function') {
      return undefined;
    }
    try {
      return viewer[name](...args);
    } catch (e) {
      console.error(e);
      return undefined;
    }
  }

  // ---------------------------------------------------------------------------
  // 서버와 주고받기(계획 5장, 12장)
  // ---------------------------------------------------------------------------

  /** 서버가 오류 꼴({error: {code, message, advice}})로 답했을 때 */
  class ApiError extends Error {
    constructor(status, body) {
      const error = (body && body.error) || {};
      super(error.message || TEXT.fallbackMessage);
      this.status = status;
      this.body = body || {};
      this.code = error.code || 'internal';
      this.advice = error.message ? (error.advice || '') : TEXT.fallbackAdvice;
      this.names = error.names || [];
      this.detail = error.detail || '';
    }
  }

  /** 서버에 닿지 못했을 때(프로그램 창을 닫았을 때 등) */
  class NetworkError extends Error {}

  async function request(method, url, body, options) {
    const headers = {};
    headers[TOKEN_HEADER] = state.token;
    const init = {method: method, headers: headers, cache: 'no-store', credentials: 'same-origin'};
    if (body !== undefined) {
      headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }
    let response;
    try {
      response = await fetch(url, init);
    } catch (e) {
      connectionLost();
      throw new NetworkError(TEXT.disconnected);
    }
    connectionBack();
    if (options && options.binary && response.ok) {
      return {data: await response.arrayBuffer(), version: Number(response.headers.get('X-Plantimg-Version'))};
    }
    let data = null;
    try {
      data = await response.json();
    } catch (e) {
      data = null;
    }
    if (!response.ok) {
      // 모두 분석이 도는 중이라 거절됨(다른 창이 시작함 등, DESIGN_P7 6.6 C-04): 여기 한 곳에서 알리고 따라가기를 시작합니다.
      // 일괄 번호는 서버가 응답 맨 위(batch_id)에 둡니다
      if (data && data.error && data.error.code === 'batch_running') {
        noteBatchRunning(data.batch_id || data.error.batch_id || null);
      }
      throw new ApiError(response.status, data);
    }
    return data;
  }

  // -- 연결이 끊겼을 때(계획 2.2 '서버가 꺼짐') ---------------------------------------

  function connectionLost() {
    if (state.offline) {
      return;
    }
    state.offline = true;
    const box = $('connection-alert');
    // 프로그램이 꺼지면 열어 둔 목록과 분석이 함께 없어집니다. 그 점을 한 문장 덧붙입니다(검증 U-11).
    box.textContent = TEXT.disconnected + ' ' + TEXT.disconnectedLoss;
    box.hidden = false;
    document.body.dataset.offline = 'true';
    schedulePing(PING_LOST_MS);
  }

  function connectionBack() {
    if (!state.offline) {
      return;
    }
    state.offline = false;
    $('connection-alert').hidden = true;
    document.body.dataset.offline = 'false';
    schedulePing(PING_MS);
    resync();
  }

  function schedulePing(ms) {
    clearTimeout(pingTimer);
    pingTimer = setTimeout(ping, ms);
  }

  /** 프로그램이 살아 있는지 묻습니다. 다시 뜬 프로그램(실행 번호가 다름)이면 화면을 새로 엽니다. */
  async function ping() {
    if (document.hidden && !state.offline) {
      schedulePing(PING_MS);
      return;
    }
    let data = null;
    try {
      const response = await fetch('/api/ping', {cache: 'no-store', credentials: 'same-origin'});
      data = response.ok ? await response.json() : null;
    } catch (e) {
      connectionLost();
      schedulePing(PING_LOST_MS);
      return;
    }
    if (data && data.run_id) {
      if (state.runId && data.run_id !== state.runId) {
        // 새로 연 화면이 '다시 시작되어 목록이 비었습니다'를 한 번 보이게 표시를 남깁니다(검증 U-11).
        try {
          window.sessionStorage.setItem(RESTART_KEY, '1');
        } catch (e) {
          // 저장하지 못해도 화면은 새로 엽니다
        }
        window.location.reload();
        return;
      }
      state.runId = data.run_id;
    }
    connectionBack();
    schedulePing(PING_MS);
  }

  // -- 바쁨 표시와 진행 막대 --------------------------------------------------------

  function busyBegin(key) {
    state.busy.add(key);
    document.body.dataset.busy = 'true';
  }

  // 끝나면 레시피 목록·표본색 칸·레시피 저장의 잠금을 다시 그려야 하는 일(recipeLocked·samplesLocked 의 조건, 재수정 UI-01)
  const LOCKING_BUSY = new Set(['analyze-request', 'recipe-change', 'samples', 'recipe-save', 'regions', 'suggest']);

  function busyEnd(key) {
    state.busy.delete(key);
    document.body.dataset.busy = state.busy.size ? 'true' : 'false';
    updateActions();
    if (key === 'export' || key.startsWith('batch:')) {
      // 내보내는 동안(모두 분석하는 동안, DESIGN_P7 6.6) 잠갔던 표 도구와 설정 칸을 풉니다(검증 P-03, 잠금이 남지 않게).
      updateTableTools();
      renderLocks();
    } else if (LOCKING_BUSY.has(key)) {
      // 요청이 거절되어(400 samples_missing 등) 다른 그리기가 없어도 잠금이 풀린 모습으로 다시 그립니다(재수정 UI-01).
      // 전에는 오류 갈래의 renderAll 이 이 일이 끝나기 전에 불려 [표본 찍기]·레시피 목록이 잠긴 채 남았습니다.
      renderRecipeList();
      if (state.info && state.info.settings) {
        renderRecipeMismatch();
        renderSamples();
        renderRecipeSave();
      }
    }
    renderParts();               // 부분 영역 칸의 단추 잠금도 같은 규칙으로 다시 그립니다(Phase 6)
    syncNoticeActions();         // 알림 안 단추(Phase 11)의 잠금도 맞춥니다
    restoreFocus();
  }

  // -- 초점 지키기(검증 U-05) -------------------------------------------------------
  // 버튼은 일하는 동안 disabled 가 됩니다. 초점을 가진 버튼이 disabled 가 되면 브라우저가 초점을 문서 맨 앞으로
  // 돌려, 키보드로 쓰는 사람이 처음부터 다시 Tab 을 눌러야 합니다. 그래서 초점을 가진 채 잠긴 버튼을 적어 두었다가
  // 일이 끝나면 초점을 돌려줍니다. 그 버튼이 여전히 잠겨 있으면 그 일의 다음 자리(표 등)로 보냅니다.

  let focusKeeper = null;     // {node, fallback}

  /** 버튼의 disabled 를 바꿉니다. 초점을 가진 버튼을 잠글 때는 돌려줄 자리를 적어 둡니다. */
  function setDisabled(node, flag, fallback) {
    if (flag && !node.disabled && document.activeElement === node) {
      focusKeeper = {node: node, fallback: fallback || null};
    }
    node.disabled = Boolean(flag);
  }

  /** 초점을 가진 요소가 곧 숨겨지거나 지워질 때 돌려줄 자리를 적어 둡니다(알림의 버튼 등). */
  function keepFocus(node, fallback) {
    if (node && document.activeElement === node) {
      focusKeeper = {node: node, fallback: fallback || null};
    }
  }

  /** 초점을 받을 수 있는 요소인지: 문서에 있고, 잠기지 않았고, 화면에 보입니다. */
  function canFocus(node) {
    return Boolean(node) && node.isConnected && !node.disabled && node.getClientRects().length > 0;
  }

  /** 초점을 잃은 채(문서 맨 앞, 또는 잠기거나 사라진 요소) 일이 끝났으면 적어 둔 자리로 돌려줍니다.
      쓰는 사람이 다른 곳을 눌렀으면 두어 둡니다. */
  function restoreFocus() {
    if (!focusKeeper || state.busy.size || state.loadingId || analysisRunning()) {
      return;              // 일이 끝난 뒤에 돌려줍니다(그때 쓸 수 있는 버튼이 정해집니다)
    }
    const keeper = focusKeeper;
    focusKeeper = null;
    const active = document.activeElement;
    if (active && active !== document.body && canFocus(active)) {
      return;
    }
    // id 없는 구획 버튼에 있던 초점은 같은 묶음의 고른 단추로 돌려줍니다(Phase 8 P8-06: 배 재는 법을 화살표로 바꾸면
    // 초점이 사진 칸으로 넘어갔습니다). 내보내기(Ctrl+S)·분석으로 잠겼다 풀린 때도 같아, 전처럼 표로 가지 않고 그 묶음에
    // 남습니다. 고르지 않은 칸에 있었어도 고른 칸으로 갑니다(라디오 묶음의 규칙, 검증 재수정 VF-01)
    const group = !keeper.node.id && keeper.node.isConnected ? keeper.node.closest('.segmented') : null;
    const checked = group ? group.querySelector('.seg[aria-checked="true"]') : null;
    if (canFocus(checked)) {
      checked.focus();
      if (document.activeElement === checked) {
        return;
      }
    }
    const ids = [keeper.node.id].concat(keeper.fallback || [], ['object-table', 'photo-view']).filter(Boolean);
    for (const id of ids) {
      const node = $(id);
      if (canFocus(node)) {
        node.focus();
        if (document.activeElement === node) {
          return;
        }
      }
    }
  }

  function isBusy(prefix) {
    for (const key of state.busy) {
      if (key.startsWith(prefix)) {
        return true;
      }
    }
    return false;
  }

  /** 진행 글과 4 px 막대. fraction 이 null 이면 막대 없이 글만 보입니다. */
  function setProgress(key, text, fraction, immediate) {
    const old = state.progress.get(key);
    const since = old ? old.since : (immediate ? 0 : Date.now());
    state.progress.set(key, {text: text, fraction: fraction, since: since});
    renderProgress();
  }

  function clearProgress(key) {
    state.progress.delete(key);
    renderProgress();
  }

  function renderProgress() {
    const entries = Array.from(state.progress.values());
    const entry = entries.length ? entries[entries.length - 1] : null;
    const bar = $('progress-bar');
    const box = $('progress-box');
    if (!entry) {
      bar.hidden = true;
      box.hidden = true;
      $('progress-fill').style.width = '0';
      cancelDebounce('progress');
      return;
    }
    const wait = entry.since + PROGRESS_DELAY_MS - Date.now();
    if (wait > 0) {
      debounce('progress', wait, renderProgress);
      return;
    }
    $('progress-text').textContent = entry.text;
    box.hidden = false;
    if (isNumber(entry.fraction)) {
      const percent = Math.max(0, Math.min(100, Math.round(entry.fraction * 100)));
      bar.hidden = false;
      bar.setAttribute('aria-valuenow', String(percent));
      bar.setAttribute('aria-valuetext', entry.text);
      $('progress-fill').style.width = percent + '%';
    } else {
      bar.hidden = true;
    }
  }

  /** 화면 읽기 프로그램에 알립니다(보이지 않는 aria-live 칸). */
  function announce(text) {
    $('live-status').textContent = text;
  }

  /** 잠깐 알림: 화면 아래 가운데, 3초 뒤 사라집니다. */
  function toast(text) {
    const box = $('toast-box');
    box.textContent = text;
    box.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      box.hidden = true;
    }, TOAST_MS);
  }

  /** 잠깐 알림을 바로 거둡니다. 지금 보이는 글이 texts 가운데 하나일 때만 거둡니다(다른 알림은 3초를 채웁니다). */
  function hideToast(texts) {
    const box = $('toast-box');
    if (box.hidden || texts.indexOf(box.textContent) < 0) {
      return;
    }
    clearTimeout(toastTimer);
    box.hidden = true;
  }

  /** 작업을 끝까지 따라갑니다(0.3초마다 물음). 돌려주는 값: 끝난 작업의 상태(done·error·superseded). */
  async function followJob(jobId, key) {
    const busyKey = 'job:' + jobId;
    busyBegin(busyKey);
    let said = '';
    try {
      for (;;) {
        let view;
        try {
          view = await request('GET', '/api/jobs/' + encodeURIComponent(jobId));
        } catch (e) {
          if (e instanceof NetworkError) {
            await sleep(PING_LOST_MS);    // 연결이 돌아오면 이어서 묻습니다
            continue;
          }
          throw e;
        }
        if (view.status === 'done' || view.status === 'error' || view.status === 'superseded') {
          return view;
        }
        const fraction = view.steps ? Math.max(0, (view.step - 0.5) / view.steps) : null;
        setProgress(key, view.progress_text, view.status === 'queued' ? 0 : fraction);
        // 초가 바뀔 때마다 읽어 주지 않게, 단계가 바뀔 때만 알립니다.
        const stepKey = view.step + ':' + view.text;
        if (stepKey !== said) {
          said = stepKey;
          announce(view.progress_text);
        }
        await sleep(POLL_MS);
      }
    } finally {
      clearProgress(key);
      busyEnd(busyKey);
    }
  }

  // ---------------------------------------------------------------------------
  // 오류와 알림을 모아 두는 곳(계획 2.5). 오류는 저절로 사라지지 않습니다.
  // ---------------------------------------------------------------------------

  /** 오류를 '주의·알림' 칸에 빨강 글로 보입니다. 같은 source 의 앞 오류는 바꿉니다.
      error: {message, advice, names, detail}(서버의 글 그대로),
      extra: {items: [글], actions: [{label, name, run}], imageId: 그 오류가 딸린 사진 번호}.
      imageId 를 적어 둔 오류는 그 사진을 목록에서 빼면 함께 지웁니다(검증 V2-02). 이름이 아니라 번호로 가르므로
      다른 폴더의 같은 이름 사진의 오류는 남습니다. */
  function setError(source, error, extra) {
    clearError(source, true);
    state.errors.push({
      source: source,
      message: error.message || TEXT.fallbackMessage,
      advice: error.advice || '',
      names: (error.names || []).slice(),
      code: error.code || '',
      items: (extra && extra.items) || [],
      actions: (extra && extra.actions) || [],
      imageId: (extra && extra.imageId) || null,
    });
    renderNotices();
    openInspectorForNotice();
    if (source !== 'scale') {
      const shown = $('notice-list').querySelector('.notice.is-error[data-source="' + source + '"]');
      if (shown) {
        shown.scrollIntoView({block: 'nearest'});
      }
    }
    announce((error.message || '') + ' ' + (error.advice || ''));
  }

  function clearError(source, quiet) {
    const before = state.errors.length;
    state.errors = state.errors.filter((item) => item.source !== source);
    if (!quiet && before !== state.errors.length) {
      renderNotices();
    }
  }

  /** 요청이 실패했을 때: 서버의 글을 보입니다. 연결이 끊긴 것은 아래 가운데 알림이 따로 알립니다. */
  function reportError(source, e, extra) {
    if (e instanceof NetworkError) {
      return;
    }
    if (e instanceof ApiError && e.code === 'batch_running') {
      return;                  // request() 가 이미 잠깐 알림으로 알렸습니다(같은 까닭을 오류 칸에 한 번 더 넣지 않음, C-04)
    }
    if (e instanceof ApiError) {
      setError(source, {message: e.message, advice: e.advice, names: e.names, code: e.code}, extra);
      return;
    }
    console.error(e);
    setError(source, {message: TEXT.fallbackMessage, advice: TEXT.fallbackAdvice}, extra);
  }

  /** 알림(회색 글). imageId 가 있으면 그 사진을 볼 때만 보입니다. */
  function setNote(source, note) {
    clearNote(source, true);
    if (note) {
      state.notes.push(Object.assign({source: source, imageId: null, kind: '알림', title: '', message: '',
                                      advice: '', items: []}, note));
    }
    renderNotices();
  }

  function clearNote(source, quiet) {
    const before = state.notes.length;
    state.notes = state.notes.filter((item) => item.source !== source);
    if (!quiet && before !== state.notes.length) {
      renderNotices();
    }
  }

  /** 서버가 준 경고 하나(kind, banner, message, advice) → 요소. kind 는 서버가 준 것을 그대로 씁니다. */
  function warningNode(w) {
    const kind = w.kind || '주의';
    const banner = (w.banner || '').trim();
    // 짧은 글(banner)이 없고 글이 세 문장 이상이면 첫 문장만 보이고 나머지는 [자세히] 안에 둡니다(Phase 8 P8-12,
    // DESIGN 7장 '한 문장에 한 뜻·설명은 줄인다'). 서버의 글 자체는 그대로이고, 펼치면 모두 보입니다.
    const said = sentencesOf(w.message || '');
    const advised = sentencesOf(w.advice || '');
    if (!banner && said.length && said.length + advised.length > 2) {
      return el('div', {class: 'notice' + (kind === '알림' ? ' is-info' : ''), dataset: {kind: kind, code: w.code || ''}},
        el('div', {class: 'notice-body'},
          el('span', {class: 'notice-label', text: kind}),
          ' ',
          el('span', {class: 'notice-text', text: said[0]}),
          el('details', {class: 'more'}, el('summary', {text: '자세히'}),
            said.length > 1 ? el('p', {class: 'note', text: said.slice(1).join(' ')}) : null,
            w.advice ? el('p', {class: 'note', text: w.advice}) : null)));
    }
    const body = el('div', {class: 'notice-body'},
      el('span', {class: 'notice-label', text: kind}),
      ' ',
      el('span', {class: 'notice-text', text: banner || w.message || ''}),
      w.advice ? el('span', {class: 'notice-advice', text: w.advice}) : null,
      banner && w.message
        ? el('details', {class: 'more'}, el('summary', {text: '자세히'}), el('p', {class: 'note', text: w.message}))
        : null);
    return el('div', {class: 'notice' + (kind === '알림' ? ' is-info' : ''), dataset: {kind: kind, code: w.code || ''}},
      body);
  }

  // -- Phase 11: 알림 안의 보조 단추(P11-D·E·F, DESIGN 2.4·6장) -----------------------------------------------
  // 세 단추는 그 알림이 보일 때만 알림 안에 있습니다. 채운 주 버튼이 아니라 보조 단추(.btn)입니다. 잠금과 개수는
  // syncNoticeActions 가 알림을 다시 그리지 않고 맞춥니다(표에서 빼거나 분석이 시작될 때 등).
  const SUGGEST_RECIPE_ID = 'seed_shape_samples';      // 서버 engine.SUGGEST_RECIPE_ID('종자 형태(표본색)')
  const SAMPLE_ORIGIN_AUTO = '자동 제안';               // 서버 engine.SAMPLE_ORIGIN_SUGGESTED(자동으로 찍은 표본 점)
  const NOTICE_ACTION_IDS = ['notice-suggest-button', 'notice-min-area-button', 'notice-midtone-button'];

  /** 알림 칸 안의 단추 하나(그 알림이 보일 때만 있고 index.html 에는 없습니다). 없으면 null */
  function noticeAction(id) {
    return $('notice-list').querySelector('#' + id);
  }

  /** [표본 자동 찍기]를 둘 사진인지: 지금 사진의 레시피가 종자 레시피(엔진 '종자')이고 부분 영역 레시피도 색 범주
      레시피(with_color)도 아님(P11-D). 잎·줄기 단면·배 면적비·종자 색 비율 레시피에는 두지 않습니다(색 범주 레시피는
      재수정 1차 V11UI-05: 누르면 색 범주·평균색 열이 사라졌음. 서버도 400 suggest_not_seed). */
  function suggestRecipeOk() {
    const r = photoRecipe();
    return Boolean(r) && r.engine_recipe === '종자' && !r.parts && !r.with_color;
  }

  /** [표본 자동 찍기]를 잠글 때: 표본색 칸의 잠금(분석 중·내보내는 중·모두 분석 중·레시피 바꾸는 중 등)과 같고,
      표본색 요청·자동 찍기 요청을 보내는 중이거나 사진이 메모리에 없을 때도 잠급니다. */
  function suggestLocked() {
    return !state.info || !state.info.loaded || samplesLocked() || isBusy('samples') || isBusy('suggest');
  }

  /** 중간색 알림의 근거 물체 가운데 아직 빼지 않은 번호(표 순서. Phase 10 [표시로 고르기]처럼 뺀 물체는 세지 않음) */
  function midtoneLabels(w) {
    const d = (w && w.details) || {};
    const wanted = new Set(Array.isArray(d.evidence_labels) ? d.evidence_labels : []);
    if (!state.result || !wanted.size) {
      return [];
    }
    return state.order.filter((label) => {
      const row = state.rowByLabel.get(label);
      return wanted.has(label) && row && !row.user_excluded;
    });
  }

  /** 최소 면적 제안 값의 글(축척이 있으면 mm², 없으면 px) */
  function minAreaSuggestValue(d) {
    if (d.suggested_min_area_mm2 !== null && d.suggested_min_area_mm2 !== undefined) {
      return d.suggested_min_area_mm2 + ' mm²';
    }
    return d.suggested_min_area_px + ' px';
  }

  /** 경고 하나의 알림 안 단추 묶음(없으면 null). */
  function noticeExtra(w) {
    const d = w.details || {};
    const action = (button, before) => el('div', {class: 'notice-action'}, before || null, button);
    const make = (id, text, run, extra) => el('button', Object.assign({
      type: 'button', class: 'btn', id: id, text: text,
      onclick: (e) => {
        keepFocus(e.currentTarget, ['object-table']);
        run();
      }}, extra || {}));
    // 이 사진에서 자동으로 찍은 점으로 낸 결과에 남은 큰 물체(서버가 own_suggested 를 붙임)에는 다시 두지 않습니다. 같은 점이
    // 다시 찍혀 되풀이되기 때문입니다. 권고가 [구멍 메우기]를 끄라고 적습니다(재수정 1차 V11UI-02)
    if (w.code === 'large_object' && state.result && suggestRecipeOk() && !w.own_suggested) {
      return action(make('notice-suggest-button', TEXT.suggestButton, suggestSamples, {title: TEXT.suggestTitle}));
    }
    if (w.code === 'many_small_objects' && d.suggested_min_area_px !== null && d.suggested_min_area_px !== undefined
        && state.result) {
      return action(make('notice-min-area-button', TEXT.minAreaSuggestButton, reanalyzeWithSuggestedMinArea),
        el('span', {class: 'note', id: 'notice-min-area-text', text: TEXT.minAreaSuggestText(minAreaSuggestValue(d))}));
    }
    if (w.code === 'background_midtone_category' && Array.isArray(d.evidence_labels) && d.evidence_labels.length
        && state.result) {
      return action(make('notice-midtone-button', TEXT.midtonePickName(midtoneLabels(w).length),
        () => selectMidtone(w), {dataset: {evidence: d.evidence_labels.join(',')}}));
    }
    return null;
  }

  /** 알림 안 단추의 잠금·개수를 지금 상태에 맞춥니다(알림을 다시 그리지 않음). */
  function syncNoticeActions() {
    const suggest = noticeAction('notice-suggest-button');
    if (suggest) {
      setDisabled(suggest, suggestLocked(), ['object-table']);
      suggest.textContent = isBusy('suggest') ? TEXT.suggestBusy : TEXT.suggestButton;
    }
    const minArea = noticeAction('notice-min-area-button');
    if (minArea) {
      const info = state.info;
      const result = state.result;
      // 결과를 낸 뒤 축척이 바뀌었으면 서버가 받지 않습니다(제안 값의 뜻이 달라짐)
      const sameScale = Boolean(info && result && info.scale && result.scale)
        && info.scale.mm_per_px === result.scale.mm_per_px;
      setDisabled(minArea, !info || !info.loaded || !sameScale || analysisRunning() || isBusy('analyze-request')
        || frozenBy() !== '' || isBusy('suggest') || isBusy('regions') || regionDraining, ['object-table']);
    }
    const midtone = noticeAction('notice-midtone-button');
    if (midtone) {
      const labels = midtoneLabels({details: {evidence_labels: midtone.dataset.evidence.split(',').map(Number)}});
      const n = labels.length;
      const name = TEXT.midtonePickName(n);
      if (midtone.textContent !== name) {
        midtone.textContent = name;
      }
      midtone.title = n ? TEXT.midtonePickTitle : TEXT.midtonePickNone;
      // [빼기]와 같은 잠금(Phase 10 [표시로 고르기]와 같은 규칙), 0개이면 잠금
      const locked = analysisRunning() || isBusy('edit') || frozenBy() !== '' || isBusy('regions') || regionDraining
        || isBusy('suggest');
      setDisabled(midtone, n === 0 || locked, ['object-table']);
    }
  }

  /** [사이에 낀 물체 n개 고르기](P11-F): 근거 물체 가운데 빼지 않은 것만 고릅니다(지금 고른 것을 바꿈). 빼지는 않습니다. */
  function selectMidtone(w) {
    const button = noticeAction('notice-midtone-button');
    if (!button || button.disabled) {
      return;
    }
    const labels = midtoneLabels(w);
    if (!labels.length) {
      return;
    }
    applySelection(new Set(labels), {cursor: labels[0], anchor: labels[0], reveal: true});
    announce(TEXT.midtonePicked(labels.length));
  }

  /** [제안 값으로 다시 분석](P11-E): 지금 결과의 최소 면적 제안 값으로 다시 분석합니다. 서버가 값을 넣고 기록을 남깁니다
      (분석 요청에 'min_area_suggestion': true). 화면에 고쳐 두고 보내지 않은 다른 설정은 함께 보냅니다. */
  function reanalyzeWithSuggestedMinArea() {
    const id = state.currentId;
    const button = noticeAction('notice-min-area-button');
    if (!id || !button || button.disabled || exportLocked()) {
      return;
    }
    // 화면에 쳐 둔 최소 면적(보내지 않은 값)은 제안 값이 대신합니다
    const overlay = state.overlay.get(id);
    if (overlay && overlay.settings) {
      delete overlay.settings.min_area_mm2;
      delete overlay.settings.min_area_px;
    }
    state.minAreaSuggestion = id;
    clearNote('suggest', true);
    startAnalysis(id).finally(() => {
      state.minAreaSuggestion = null;       // 보내지 못하고 돌아왔어도 다음 분석에 실리지 않게 합니다
    });
  }

  /** [표본 자동 찍기](P11-D): 서버가 지금 사진에서 점을 고르고, 레시피를 '종자 형태(표본색)'로 바꿔 점을 넣고 다시
      분석합니다(기록 한 건). 고르지 못하면 상태는 그대로이고 까닭과 '손으로 찍어 주십시오'를 알림 칸에 보입니다. */
  async function suggestSamples() {
    const id = state.currentId;
    if (!id || suggestLocked() || exportLocked()) {
      return;
    }
    leaveDraw();
    leaveBox(true);
    leavePick(false);
    if (dropUnsentForRecipe(id)) {
      toast(TEXT.recipeDropped);
      announce(TEXT.recipeDropped);
    }
    clearNote('suggest', true);
    clearError('suggest', true);
    clearError('recipe', true);
    const recipeBefore = photoRecipe().id;
    busyBegin('suggest');
    announce(TEXT.suggestBusy);
    renderAll();
    let answer = null;
    try {
      answer = await request('POST', '/api/images/' + encodeURIComponent(id) + '/suggest-samples',
        {base_version: state.version});
    } catch (e) {
      busyEnd('suggest');
      if (e instanceof ApiError && e.code === 'version_conflict') {
        await adoptConflict(e);
      }
      reportError('suggest', e, {imageId: id});
      renderAll();
      return;
    }
    busyEnd('suggest');
    if (!answer.ok) {
      setNote('suggest', {imageId: id, kind: '주의', title: TEXT.suggestFailedTitle, message: answer.message || '',
                          advice: answer.advice || ''});
      announce(TEXT.suggestFailedTitle + ' ' + (answer.message || '') + ' ' + (answer.advice || ''));
      renderAll();
      return;
    }
    const n = (answer.points || []).length;
    const done = recipeBefore !== SUGGEST_RECIPE_ID ? TEXT.suggestDoneRecipe(n) : TEXT.suggestDone(n);
    toast(done);
    announce(done);
    await adoptRecipeAnswer({recipe: answer.recipe, recipe_id: answer.recipe_id, recipes: answer.recipes,
                             changed_images: answer.changed_images, image: answer.image}, id);
    // 점 없이 빠지는 낟알다운 무리(재수정 3.1 V3a-R11-3-E3)는 재수정 3.2(R113-N6)부터 서버가 결과의 화면 '주의'
    // (code 'suggest_lost')로 냅니다. 자동 점을 쓰는 동안 다음 분석 뒤에도 남고 QA 그림 주의 줄에도 적힙니다
  }

  /** 글을 문장으로 나눕니다(마침표 뒤의 빈칸에서. '0.5 px' 처럼 빈칸 없는 마침표에서는 나누지 않습니다). */
  function sentencesOf(text) {
    return String(text).trim().split(/(?<=\.)\s+/).filter((part) => part !== '');
  }

  /** 알림 아래 목록. SKIPPED_SHOWN 개만 바로 보이고 나머지는 펼쳐 봅니다. unit 은 나머지를 세는 말입니다: 사진이면 '장',
      파일·그 밖이면 '개'(기본). 사진 수는 '장'으로 셉니다(Phase 8 P8-25, 사용자 확인 2026-12-21). */
  function itemList(items, unit) {
    if (!items || !items.length) {
      return null;
    }
    const shown = items.slice(0, SKIPPED_SHOWN).map((text) => el('li', {text: text}));
    const list = el('ul', null, shown);
    if (items.length <= SKIPPED_SHOWN) {
      return list;
    }
    const rest = items.slice(SKIPPED_SHOWN).map((text) => el('li', {text: text}));
    return el('div', null, list,
      el('details', {class: 'more'}, el('summary', {text: '나머지 ' + rest.length + (unit || '개')}), el('ul', null, rest)));
  }

  function errorNode(item) {
    let lines = Array.from(new Set(item.names.concat(item.items)));
    // 이름이 하나뿐이고 그 이름이 이미 글에 들어 있으면 목록으로 한 번 더 적지 않습니다(검증 D-09).
    if (lines.length === 1 && item.message.indexOf(lines[0]) >= 0) {
      lines = [];
    }
    const body = el('div', {class: 'notice-body'},
      el('span', {class: 'notice-label', text: '오류'}),
      ' ',
      el('span', {class: 'notice-text', text: item.message}),
      item.advice ? el('span', {class: 'notice-advice', text: item.advice}) : null,
      itemList(lines));
    for (const action of item.actions) {
      body.append(el('div', {class: 'notice-action'},
        action.name ? el('span', {class: 'note path-text', text: action.name}) : null,
        el('button', {type: 'button', class: 'btn', text: action.label, 'aria-label': action.aria || action.label,
                      onclick: (e) => {
                        // 이 버튼은 일이 끝나면 알림과 함께 사라집니다. 초점이 사라지지 않게 돌려줄 자리를 적어 둡니다.
                        keepFocus(e.currentTarget, action.focus);
                        action.run();
                      }})));
    }
    const close = el('button', {type: 'button', class: 'notice-close', 'aria-label': '이 오류 글 닫기', title: '닫기',
                                onclick: (e) => {
                                  keepFocus(e.currentTarget);
                                  clearError(item.source);
                                  restoreFocus();
                                }},
      el('span', {class: 'icon icon-close', 'aria-hidden': 'true'}));
    return el('div', {class: 'notice is-error', role: 'alert', dataset: {kind: '오류', source: item.source}}, body, close);
  }

  function noteNode(item) {
    const body = el('div', {class: 'notice-body'},
      el('span', {class: 'notice-label', text: item.kind}),
      ' ',
      el('span', {class: 'notice-text', text: item.title || item.message}),
      item.title && item.message ? el('span', {class: 'notice-advice', text: item.message}) : null,
      item.advice ? el('span', {class: 'notice-advice', text: item.advice}) : null,
      itemList(item.leftOut ? leftOutItemsNow(item.leftOut) : item.items, item.unit));
    return el('div', {class: 'notice' + (item.kind === '알림' ? ' is-info' : ''),
                      dataset: {kind: item.kind, source: item.source}}, body);
  }

  /** 지금 사진의 경고 목록. 분석했으면 결과의 경고에 사진 정보의 경고(읽기 알림 등)를 더합니다.
      축척에 대한 것(info.scale_warnings 의 code)은 축척 칸에 보이므로 여기서는 뺍니다. */
  function currentWarnings() {
    const info = state.info;
    if (!info) {
      return [];
    }
    const scaleCodes = new Set((shownScaleWarnings() || []).map((w) => w.code));
    scaleCodes.add('no_scale');
    const out = [];
    const seen = new Set();
    const push = (w) => {
      const key = (w.code || '') + '|' + (w.message || '');
      if (scaleCodes.has(w.code) || seen.has(key)) {
        return;
      }
      seen.add(key);
      out.push(w);
    };
    (state.requestWarnings.get(info.id) || []).forEach(push);
    if (state.result) {
      (state.result.warnings || []).forEach(push);
    }
    (info.warnings || []).forEach(push);
    return out;
  }

  function renderNotices() {
    // 알림 안 단추(Phase 11)에 초점이 있었으면 다시 그린 뒤 같은 단추로 돌려줍니다(알림 칸은 통째로 다시 그림)
    const active = document.activeElement;
    const focusedAction = active && NOTICE_ACTION_IDS.indexOf(active.id) >= 0 ? active.id : '';
    const list = clear($('notice-list'));
    let errors = 0;
    for (const item of state.errors) {
      if (item.source !== 'scale') {
        // 모두 분석에서 실패한 사진의 글('batch-photo')은 같은 사진의 읽기 오류가 보이는 동안 숨깁니다. 같은 까닭(읽지 못함)을
        // 두 번 보이지 않게 합니다(DESIGN_P7 6.5, C-22). 읽기 오류를 닫으면 다시 보입니다
        if (item.source === 'batch-photo'
            && state.errors.some((other) => other.source === 'load' && other.imageId === item.imageId)) {
          continue;
        }
        list.append(errorNode(item));
        errors += 1;
      }
    }
    for (const w of currentWarnings()) {
      const node = warningNode(w);
      const extra = noticeExtra(w);                  // Phase 11: 그 알림이 권하는 일을 하는 보조 단추(알림 칸에서만)
      if (extra) {
        node.querySelector('.notice-body').append(extra);
      }
      list.append(node);
    }
    for (const item of state.notes) {
      if (item.imageId === null || item.imageId === state.currentId) {
        list.append(noteNode(item));
      }
    }
    $('notice-section').hidden = list.childElementCount === 0;
    renderNoticeCounter(errors, list.childElementCount - errors);
    syncNoticeActions();
    if (focusedAction) {
      const again = noticeAction(focusedAction);
      if (canFocus(again)) {
        again.focus();
      } else {
        // 단추가 사라졌거나 잠겼으면 일이 끝난 뒤 표 등으로 돌려줍니다(restoreFocus)
        focusKeeper = {node: active, fallback: ['object-table']};
      }
    }
  }

  /** 도구 막대의 '주의 N'(검증 D-03). '주의·알림' 칸에 지금 보이는 항목 수를 글자로만 알립니다. 0이면 숨깁니다.
      오류는 '오류 N'으로 따로 세어 앞에 적습니다. '알림' 라벨의 항목은 '알림 M'으로 따로 셉니다(Phase 8 P8-11: 전에는
      '주의 N'에 함께 세어, 칸에 '주의' 항목이 없는데도 '주의 1'로 보였습니다). 적힌 수를 모두 더하면 그 칸의 항목 수입니다.
      오류는 저절로 사라지지 않으므로, 오류만 보이게 하면 지난 오류 하나가 지금 사진의 주의를 가립니다. 그래서 함께 적습니다.
      축척이 없다는 주의는 그 칸이 아니라 축척 칸과 도구 막대의 축척 글('주의 축척 없음 · px 단위')에 있으므로
      여기에 세지 않습니다(같은 주의를 두 번 세지 않습니다).
      창이 1100 px 보다 좁으면 이 글은 숨고(app.css), 같은 글이 [설정] 버튼에 '설정 · 주의 N'으로 붙습니다.
      그 버튼에는 한 가지만 보입니다: 오류 → 주의 → 알림 순으로 앞의 것 하나입니다(오류가 있으면 '설정 · 오류 N',
      주의 쪽은 app.css 가 숨깁니다. 오류 없이 알림만 있으면 '설정 · 알림 M').
      버튼이 길어지는 만큼 자리가 모자라면 레시피 이름이 먼저 줄어듭니다(app.css). */
  function renderNoticeCounter(errors, others) {
    // others 는 오류 밖의 항목 수입니다. 그 가운데 '알림' 라벨인 항목을 따로 셉니다(Phase 8 P8-11)
    const infos = $('notice-list').querySelectorAll('.notice[data-kind="알림"]').length;
    const cautions = others - infos;
    const total = errors + others;
    $('notice-error-count').textContent = String(errors);
    $('notice-caution-count').textContent = String(cautions);
    $('notice-info-count').textContent = String(infos);
    $('notice-counter-error').hidden = errors === 0;
    $('notice-counter-caution').hidden = cautions === 0;
    $('notice-counter-info').hidden = infos === 0;
    $('notice-counter-dot').hidden = errors === 0 || others === 0;
    $('notice-counter-dot-info').hidden = cautions === 0 || infos === 0;
    const counter = $('notice-counter');
    if (total === 0) {
      keepFocus(counter, ['scale-chip']);      // 초점을 가진 채 숨겨지면 옆의 축척 글로 돌려줍니다
    }
    counter.hidden = total === 0;
    $('toggle-error-part').textContent = errors > 0 ? ' · 오류 ' + errors : '';
    $('toggle-caution-part').textContent = cautions > 0 ? ' · 주의 ' + cautions : (infos > 0 ? ' · 알림 ' + infos : '');
    $('toggle-error-part').hidden = errors === 0;
    // [설정]에는 한 가지만: 오류가 있으면 주의·알림 쪽을 숨깁니다(주의는 app.css 의 has-both 도 숨김)
    $('toggle-caution-part').hidden = errors > 0 || others === 0;
    $('inspector-toggle').classList.toggle('has-both', errors > 0 && cautions > 0);
    document.body.classList.toggle('has-notices', total > 0);
    document.body.dataset.notices = String(total);
  }

  /** '주의·알림' 칸으로 갑니다: 좁은 창이면 인스펙터를 열고, 그 칸이 보이게 굴린 뒤 초점을 옮깁니다(키보드로 눌러도
      같습니다). 그 칸이 비어 숨겨져 있으면 아무것도 하지 않습니다. 넓은 창에서는 도구 막대의 '주의 N'이, 좁은 창에서는
      [설정] 버튼('설정 · 주의 N')이 이 함수를 부릅니다. */
  function showNotices() {
    const section = $('notice-section');
    if (section.hidden) {
      return;
    }
    if (isNarrow()) {
      setInspectorOpen(true);
    }
    section.scrollIntoView({block: 'start'});
    section.focus({preventScroll: true});
  }

  // ---------------------------------------------------------------------------
  // 처음 상태와 사진 목록(계획 5장 GET /api/state, 2.1 사이드바)
  // ---------------------------------------------------------------------------

  function applyState(st) {
    state.recipe = st.recipe || state.recipe;
    state.recipeId = st.recipe_id || state.recipeId;
    state.recipes = Array.isArray(st.recipes) ? st.recipes : state.recipes;
    state.myRecipesDir = st.my_recipes_dir === undefined ? state.myRecipesDir : st.my_recipes_dir;
    state.recipesSkipped = Array.isArray(st.recipes_skipped) ? st.recipes_skipped : state.recipesSkipped;
    state.images = st.images || [];
    state.lastExport = st.last_export || state.lastExport;
    if (!state.definition && state.recipe) {
      state.definition = state.recipe.definition;
    }
    adoptBatchState(st.batch);   // 모두 분석(Phase 7): 새로 고침·다른 탭에서도 진행과 잠금이 돌아오게(C-04)
    renderRecipe();
    renderFileList();
    renderExport();
    syncBatchPhotoError();
    renderNotices();
    renderBatch();
    updateActions();
  }

  async function refreshList() {
    try {
      applyState(await request('GET', '/api/state'));
    } catch (e) {
      reportError('state', e);
    }
  }

  /** 연결이 돌아왔을 때 서버 상태에 화면을 다시 맞춥니다. */
  async function resync() {
    await refreshList();
    if (state.currentId && !state.loadingId) {
      await refreshCurrent();
    }
  }

  /** 빈 화면에 '프로그램이 다시 시작되어 목록이 비었습니다.'를 보이거나 지웁니다(사진을 열면 지웁니다). */
  function setRestarted(flag) {
    state.restarted = Boolean(flag);
    const note = $('empty-note');
    note.textContent = state.restarted ? TEXT.restarted : '';
    note.hidden = !state.restarted;
  }

  function renderRecipe() {
    const name = state.recipe ? state.recipe.name : '';
    $('recipe-name').textContent = name;
    $('sidebar-recipe').textContent = name;
    renderRecipeList();
    renderDefinitionControl();
  }

  // -- 레시피 고르기(Phase 5, DESIGN_P5 5.3) -------------------------------------------------------
  // 사이드바의 목록 상자(파일 목록과 같은 꼴). 기본 넷과 '내 레시피'를 묶음으로 나눕니다.

  function recipeById(id) {
    return state.recipes.find((r) => r.id === id) || null;
  }

  /** 지금 보는 사진의 레시피(서버가 바꾸는 중이면 그 레시피). 사진이 없거나 목록에 없으면 세션의 지금 레시피입니다.
      설정 칸(방법·기본값·까락·지경 제거)과 길이·폭 정의 단추가 이 레시피를 따릅니다. */
  function photoRecipe() {
    const settings = state.info && state.info.settings;
    const id = settings ? (settings.recipe_pending || settings.recipe) : null;
    return (id && recipeById(id)) || state.recipe || {};
  }

  /** 표본색 레시피인지(잎 변색·병반, 종자 색 비율, 그렇게 만든 내 레시피) */
  function isSamplesRecipe(recipe) {
    return Boolean(recipe) && recipe.kind === 'samples';
  }

  /** 레시피를 바꿀 수 없는 때: 분석 중, 내보내는 중, 레시피·표본색 요청을 보내는 중 */
  function recipeLocked() {
    return analysisRunning() || isBusy('analyze-request') || frozenBy() !== '' || isBusy('recipe-change')
      || isBusy('samples') || isBusy('recipe-save') || isBusy('regions') || regionDraining || Boolean(state.loadingId)
      || isBusy('suggest');
  }

  function renderRecipeList() {
    const list = $('recipe-list');
    const groups = [[TEXT.recipeGroupBase, []], [TEXT.recipeGroupMine, []]];
    for (const recipe of state.recipes) {
      (recipe.group === TEXT.recipeGroupMine ? groups[1][1] : groups[0][1]).push(recipe);
    }
    if (!state.recipeCursor || !recipeById(state.recipeCursor)) {
      state.recipeCursor = state.recipeId;
    }
    clear(list);
    for (const [name, recipes] of groups) {
      if (!recipes.length) {
        continue;
      }
      const group = el('div', {class: 'recipe-group', role: 'group', 'aria-label': name},
        el('div', {class: 'recipe-group-name', 'aria-hidden': 'true', text: name}));
      for (const recipe of recipes) {
        const current = recipe.id === state.recipeId;
        group.append(el('div', {
          class: 'recipe-item' + (recipe.id === state.recipeCursor ? ' is-active' : ''),
          role: 'option',
          id: 'recipe-item-' + String(recipes.indexOf(recipe)) + '-' + (recipe.group === TEXT.recipeGroupMine ? 'mine' : 'base'),
          'aria-selected': current ? 'true' : 'false',
          title: recipe.description || recipe.name,
          dataset: {recipeId: recipe.id},
        },
        el('span', {class: 'recipe-dot', 'aria-hidden': 'true'}),
        el('span', {class: 'recipe-item-name', text: recipe.name})));
      }
      list.append(group);
    }
    const locked = recipeLocked();
    list.setAttribute('aria-disabled', locked ? 'true' : 'false');
    const active = list.querySelector('.recipe-item.is-active');
    if (active) {
      list.setAttribute('aria-activedescendant', active.id);
    } else {
      list.removeAttribute('aria-activedescendant');
    }
    const skipped = $('recipe-skipped-note');
    const files = state.recipesSkipped.map((item) => item.file);
    skipped.textContent = files.length ? TEXT.recipeSkipped(files) : '';
    skipped.hidden = files.length === 0;
  }

  function setRecipeCursor(id) {
    state.recipeCursor = id;
    const list = $('recipe-list');
    let node = null;
    for (const item of list.querySelectorAll('.recipe-item')) {
      const on = item.dataset.recipeId === id;
      item.classList.toggle('is-active', on);
      if (on) {
        node = item;
      }
    }
    if (node) {
      list.setAttribute('aria-activedescendant', node.id);
      node.scrollIntoView({block: 'nearest'});
    }
  }

  function onRecipeListKey(e) {
    const ids = state.recipes.map((r) => r.id);
    if (!ids.length) {
      return;
    }
    const at = ids.indexOf(state.recipeCursor);
    let next = null;
    if (e.key === 'ArrowDown') {
      next = at < 0 ? 0 : Math.min(ids.length - 1, at + 1);
    } else if (e.key === 'ArrowUp') {
      next = at < 0 ? ids.length - 1 : Math.max(0, at - 1);
    } else if (e.key === 'Home') {
      next = 0;
    } else if (e.key === 'End') {
      next = ids.length - 1;
    } else if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      if (at >= 0) {
        chooseRecipe(ids[at]);
      }
      return;
    } else {
      return;
    }
    e.preventDefault();
    setRecipeCursor(ids[next]);
  }

  /** 레시피를 바꾸기 전에 지금 사진의 보내지 않은 설정을 버립니다. 옛 레시피의 방법('otsu'·'manual' 등)을 담고 있어
      새 레시피 사진에 보내면 서버가 거절합니다(DESIGN_P5 5.3 의 1번). 버린 것이 있으면 true. */
  function dropUnsentForRecipe(id) {
    if (!id) {
      return false;
    }
    const waiting = numberWaiting(id);
    cancelDebounce('settings');
    const had = overlayChanged(state.overlay.get(id)) || waiting;
    state.overlay.delete(id);
    state.manualDraft = null;
    return had;
  }

  /** 레시피 요청의 답(PUT /api/recipe 또는 POST /api/images/<id>/recipe)을 받아들입니다. */
  async function adoptRecipeAnswer(answer, id) {
    // 레시피가 바뀌면 그 앞 레시피에서 표본색 때문에 거절된 분석의 오류 글은 맞지 않습니다. 지금 모자란 범주는
    // 표본색 칸이 알립니다(재확인 N3, 재수정 UI-04 와 같은 규칙)
    if (id) {
      dropSamplesErrors(id);
    }
    if (answer.recipe && !answer.image_id) {
      state.recipe = answer.recipe;
    }
    if (answer.recipe_id) {
      state.recipeId = answer.recipe_id;
      state.recipeCursor = answer.recipe_id;
    }
    if (Array.isArray(answer.recipes)) {
      state.recipes = answer.recipes;
    }
    const image = answer.image_id ? answer : answer.image;
    renderRecipe();
    if (image && id && image.image_id === id && id === state.currentId) {
      state.version = Math.max(state.version, image.version);
      state.history = image.history || state.history;
      if (state.info) {
        state.info.version = image.version;
        state.info.status = image.status || state.info.status;
        if (image.settings) {
          state.info.settings = image.settings;
        }
      }
      leavePick(false);
      // 서버가 다시 분석하는 작업을 넣었으면(202) 사진 정보의 pending_job 으로 그 작업을 찾아 따라갑니다(refreshCurrent 가
      // 화면이 보내지 않은 작업을 따라가는 지금 길. 보낸 설정은 위에서 버렸습니다)
    }
    await refreshList();
    if (state.currentId) {
      await refreshCurrent();
    }
    renderAll();
  }

  /** 세션의 지금 레시피를 바꿉니다(PUT /api/recipe). 지금 보는 사진도 함께 그 레시피로 바뀝니다(분석한 사진이면 서버가
      다시 분석하는 작업을 넣습니다). */
  async function chooseRecipe(recipeId) {
    if (!recipeId || recipeLocked() || exportLocked()) {
      return;
    }
    if (recipeId === state.recipeId && !(state.info && state.info.settings
        && (state.info.settings.recipe_pending || state.info.settings.recipe) !== recipeId)) {
      setRecipeCursor(recipeId);
      return;
    }
    const id = state.currentId && state.info && state.info.loaded ? state.currentId : null;
    leaveDraw();                     // 레시피를 바꾸면 영역 그리기를 끝냅니다(Phase 6 설계 6.3)
    if (dropUnsentForRecipe(id)) {
      toast(TEXT.recipeDropped);
      announce(TEXT.recipeDropped);
    }
    clearError('recipe');
    clearNote('suggest', true);
    const body = {recipe: recipeId};
    if (id) {
      body.image_id = id;
      body.base_version = state.version;
    }
    busyBegin('recipe-change');
    renderRecipeList();
    let answer = null;
    try {
      answer = await request('PUT', '/api/recipe', body);
    } catch (e) {
      busyEnd('recipe-change');
      state.recipeCursor = state.recipeId;
      if (e instanceof ApiError && e.code === 'version_conflict') {
        await adoptConflict(e);
      }
      reportError('recipe', e, {imageId: id});
      renderAll();
      renderRecipeList();
      return;
    }
    busyEnd('recipe-change');
    await adoptRecipeAnswer(answer, id);
  }

  /** [지금 레시피로 다시 분석]: 이 사진만 세션의 지금 레시피로 바꿉니다(POST /api/images/<id>/recipe). */
  async function reanalyzeWithCurrentRecipe() {
    const id = state.currentId;
    if (!id || !state.info || !state.recipeId || recipeLocked() || exportLocked()) {
      return;
    }
    leaveDraw();
    if (dropUnsentForRecipe(id)) {
      toast(TEXT.recipeDropped);
      announce(TEXT.recipeDropped);
    }
    clearError('recipe');
    busyBegin('recipe-change');
    renderRecipeList();
    let answer = null;
    try {
      answer = await request('POST', '/api/images/' + encodeURIComponent(id) + '/recipe',
        {recipe: state.recipeId, base_version: state.version});
    } catch (e) {
      busyEnd('recipe-change');
      if (e instanceof ApiError && e.code === 'version_conflict') {
        await adoptConflict(e);
      }
      reportError('recipe', e, {imageId: id});
      renderAll();
      return;
    }
    busyEnd('recipe-change');
    await adoptRecipeAnswer(answer, id);
  }

  function imageBrief(id) {
    return state.images.find((img) => img.id === id) || null;
  }

  /** 목록에 보일 상태. 서버 상태(img.status)는 그대로 두고 표시만 바꿉니다: 분석한 사진에 아직 보내지 않은 설정이
      있으면 표의 '다시 분석 필요'와 같게 ↻ 로 보입니다(검증 R2-02). */
  function shownStatus(img, unsentIds) {
    return unsentIds.has(img.id) ? 'stale' : img.status;
  }

  /** 보내지 않은 설정이 남은 사진 번호를 이어 적은 글(목록을 다시 그려야 하는지 견줄 때 씁니다). */
  function unsentKey() {
    return unsentImages().map((img) => img.id).join(',');
  }

  /** Tab 으로 갈 [목록에서 빼기] 버튼은 하나만 둡니다: 목록에서 가리키는 사진, 없으면 지금 보는 사진, 그것도 없으면
      첫 사진의 버튼입니다. 사진마다 Tab 자리가 생겨 표와 [내보내기]까지 가는 길이 길어지지 않게 합니다. */
  function removeTabTarget() {
    if (state.fileCursor && imageBrief(state.fileCursor)) {
      return state.fileCursor;
    }
    if (state.currentId && imageBrief(state.currentId)) {
      return state.currentId;
    }
    return state.images.length ? state.images[0].id : null;
  }

  const HEADER_FOCUS_PAD = 8;   // 머리글 버튼을 보이게 굴릴 때 둘 여유(px, P8-03)
  let fileShownFor = null;     // 목록을 굴려 줄을 보이게 한 지금 사진(P8-08)

  function renderFileList() {
    const list = $('file-list');
    // 초점을 가진 [목록에서 빼기] 버튼은 목록을 다시 그리면 사라집니다. 같은 사진의 새 버튼으로 초점을 돌려줍니다.
    const active = document.activeElement;
    const focusedRemove = active && active.classList.contains('file-remove') && list.contains(active)
      ? active.dataset.imageId : null;
    clear(list);
    const groups = new Map();
    for (const img of state.images) {
      if (!groups.has(img.folder)) {
        groups.set(img.folder, []);
      }
      groups.get(img.folder).push(img);
    }
    const unsentIds = new Set(unsentImages().map((img) => img.id));
    state.unsentShown = Array.from(unsentIds).join(',');
    const tabTarget = removeTabTarget();
    const failedPick = failedPickId();
    for (const [folder, images] of groups) {
      const group = el('div', {class: 'file-group', role: 'group', 'aria-label': baseName(folder)},
        el('div', {class: 'file-group-name', text: baseName(folder), title: folder}));
      for (const img of images) {
        const current = img.id === state.currentId;
        const status = shownStatus(img, unsentIds);
        const words = [];
        if (current) {
          words.push('지금 보는 사진');
        }
        if (STATUS_TEXT[status]) {
          words.push(STATUS_TEXT[status]);
        }
        if (img.suggest_failed) {
          words.push(TEXT.suggestFailedMark);       // 모두 분석에서 표본을 자동으로 찍지 못한 사진(Phase 11 P11-G)
        }
        // data-status 는 서버 상태 그대로, data-shown-status 는 목록에 보이는 상태입니다(보내지 않은 설정이 있으면 stale).
        const item = el('div', {
          // is-failed-pick: 방금 골랐지만 읽지 못한 사진(지금 사진은 아님). 고른 줄과 같은 바탕으로 보입니다(P8-09)
          class: 'file-item' + (img.id === state.fileCursor ? ' is-active' : '')
            + (img.id === failedPick ? ' is-failed-pick' : ''),
          role: 'option',
          id: 'file-item-' + img.id,
          'aria-selected': current ? 'true' : 'false',
          title: words.length ? img.name + ' · ' + words.join(' · ') : img.name,
          dataset: {imageId: img.id, status: img.status, shownStatus: status},
        },
        el('span', {class: 'file-dot', 'aria-hidden': 'true'}),
        el('span', {class: 'file-name', text: img.name}),
        el('span', {class: 'file-gap', 'aria-hidden': 'true'}),
        img.suggest_failed ? el('span', {class: 'file-caution', 'aria-hidden': 'true', text: '주의'}) : null,
        STATUS_ICON[status]
          ? el('span', {class: 'file-mark icon ' + STATUS_ICON[status], 'aria-hidden': 'true'})
          : el('span', {class: 'file-mark', 'aria-hidden': 'true'}),
        words.length ? el('span', {class: 'visually-hidden', text: words.join(', ')}) : null);
        // [목록에서 빼기](검증 U-09)는 항목(role="option")의 옆에 둡니다. 항목 안에 두면 항목 이름에 버튼 이름이 섞여 읽힙니다.
        const remove = el('button', {
          type: 'button', class: 'file-remove', title: TEXT.removeFromList,
          'aria-label': img.name + ' ' + TEXT.removeFromList, tabindex: img.id === tabTarget ? '0' : '-1',
          disabled: frozenBy() === 'batch',    // 모두 분석하는 중에는 잠급니다(DESIGN_P7 6.6 '빼기 → 잠금', 검증 재수정 U9)
          dataset: {imageId: img.id},
        }, el('span', {class: 'icon icon-close', 'aria-hidden': 'true'}));
        group.append(el('div', {class: 'file-row', role: 'none'}, item, remove));
      }
      list.append(group);
    }
    if (state.fileCursor && $('file-item-' + state.fileCursor)) {
      list.setAttribute('aria-activedescendant', 'file-item-' + state.fileCursor);
    } else {
      list.removeAttribute('aria-activedescendant');
    }
    // 고를 사진이 없으면 Tab 이 목록에 멈추지 않게 합니다(Phase 8 P8-22). 사진이 생기면 전처럼 들어갑니다
    list.tabIndex = state.images.length ? 0 : -1;
    // 지금 사진이 바뀌었으면 그 줄이 보이게 굴립니다(Phase 8 P8-08). 읽지 못한 사진을 골랐으면 그 줄을 보이되,
    // 그 사진을 실패 목록에서 눌렀을 수 있으므로 초점이 있는 조작은 밀어내지 않습니다(검증 재수정 VD-03)
    if (state.currentId && state.currentId !== fileShownFor) {
      fileShownFor = state.currentId;
      keepCurrentFileInView(true);
    } else if (!state.currentId && failedPick && failedPick !== fileShownFor) {
      fileShownFor = failedPick;
      keepCurrentFileInView(false);
    } else if (!state.currentId && !failedPick) {
      fileShownFor = null;
    }
    if (focusedRemove) {
      const again = list.querySelector('.file-remove[data-image-id="' + focusedRemove + '"]');
      if (again) {
        again.focus();
      }
    }
  }

  function setFileCursor(id) {
    state.fileCursor = id;
    const list = $('file-list');
    for (const item of list.querySelectorAll('.file-item')) {
      item.classList.toggle('is-active', item.dataset.imageId === id);
    }
    const tabTarget = removeTabTarget();
    for (const button of list.querySelectorAll('.file-remove')) {
      button.tabIndex = button.dataset.imageId === tabTarget ? 0 : -1;
    }
    const node = id ? $('file-item-' + id) : null;
    if (node) {
      list.setAttribute('aria-activedescendant', node.id);
      node.scrollIntoView({block: 'nearest'});
    } else {
      list.removeAttribute('aria-activedescendant');
    }
  }

  function onFileListKey(e) {
    if (e.target !== e.currentTarget) {
      return;              // [목록에서 빼기] 버튼에서 누른 키는 그 버튼의 것입니다(Enter·Space 로 누름)
    }
    const ids = state.images.map((img) => img.id);
    if (!ids.length) {
      return;
    }
    const at = ids.indexOf(state.fileCursor);
    let next = null;
    if (e.key === 'ArrowDown') {
      next = at < 0 ? 0 : Math.min(ids.length - 1, at + 1);
    } else if (e.key === 'ArrowUp') {
      next = at < 0 ? ids.length - 1 : Math.max(0, at - 1);
    } else if (e.key === 'Home') {
      next = 0;
    } else if (e.key === 'End') {
      next = ids.length - 1;
    } else if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      if (at >= 0) {
        selectImage(ids[at]);
      }
      return;
    } else {
      return;
    }
    e.preventDefault();
    setFileCursor(ids[next]);
  }

  /** [목록에서 빼기](검증 U-09): 사진을 목록에서만 뺍니다. 원본 파일은 건드리지 않습니다. 서버가 그 사진의 분석과
      뺀 물체, 되돌리기 기록을 간직하므로 같은 경로를 다시 열면 돌아옵니다. 그래서 확인 창을 띄우지 않습니다(계획 4장).
      그 사진을 읽거나 분석하는 중이면 서버가 받지 않고(409) 그 글을 보입니다. 지금 보는 사진을 빼면 다음 사진으로
      옮기고, 남은 사진이 없으면 빈 화면이 됩니다. */
  async function removeImage(id) {
    const brief = imageBrief(id);
    if (!brief || isBusy('remove') || exportLocked()) {
      return;
    }
    clearError('remove');
    if (id === state.currentId) {
      cancelDebounce('settings');      // 기다리던 숫자 변경으로 다시 분석이 시작되어 빼기와 엇갈리지 않게 합니다
    }
    busyBegin('remove');
    let answer = null;
    try {
      answer = await request('POST', '/api/images/' + encodeURIComponent(id) + '/remove');
    } catch (e) {
      reportError('remove', e);
    } finally {
      busyEnd('remove');
    }
    if (!answer) {
      return;
    }
    const wasCurrent = id === state.currentId;
    // 화면이 그 사진에 대해 간직하던 것(보내지 않은 설정, 알림, [다시 읽기])을 지웁니다.
    state.overlay.delete(id);
    state.sentGen.delete(id);
    state.pendingScale.delete(id);
    state.requestWarnings.delete(id);
    state.notes = state.notes.filter((item) => item.imageId !== id);
    dropRereadAction(id);
    // 내보내지 못한 까닭으로 이 사진을 든 오류 글(축척이 섞임 등)은 이제 맞지 않으므로 지웁니다. 그 사진에 딸린
    // 오류 글(읽지 못함, 분석·타일·편집 오류, 이어 내보내기를 그만둔 글)도 지웁니다. 읽기에 실패한 사진은 지금 보는
    // 사진이 아니어서(currentId 가 비어 있음) 아래의 wasCurrent 갈래로는 지워지지 않습니다(검증 V2-02).
    state.errors = state.errors.filter((item) => item.imageId !== id
      && (item.source !== 'export' || item.names.indexOf(brief.name) < 0));
    dropExportAfter(id, false);
    if (state.tilesFailed === id) {
      state.tilesFailed = null;
    }
    state.images = answer.images || state.images.filter((img) => img.id !== id);
    if (state.fileCursor === id) {
      state.fileCursor = answer.next_id && imageBrief(answer.next_id) ? answer.next_id : null;
    }
    if (!unsentImages().length) {
      clearError('export-unsent', true);
    }
    if (wasCurrent) {
      state.seq.load += 1;             // 이 사진을 읽던 일이 있었다면 그 답은 버립니다
      leaveRuler();
      leaveDraw();
      state.partsError = null;
      state.currentId = null;
      state.loadingId = null;
      state.info = null;
      state.version = 0;
      state.history = null;
      state.scaleError = null;
      dropResult();
      viewerCall('setImage', null);
      clearError('load', true);
      clearError('analyze', true);
      clearError('tiles', true);
    }
    renderAll();
    const hadAnalysis = brief.status === 'analyzed' || brief.status === 'stale';
    const text = '사진 1장을 목록에서 뺐습니다. ' + TEXT.sourceKept + (hadAnalysis ? ' ' + TEXT.reopenRestores : '');
    const moveOn = wasCurrent && answer.next_id && imageBrief(answer.next_id);
    toast(text);
    if (!moveOn) {
      announce(text);
    }
    // 누른 버튼은 목록과 함께 사라졌습니다. 초점은 사진이 남았으면 목록으로, 없으면 경로 입력칸으로 옮깁니다.
    if (!document.activeElement || document.activeElement === document.body) {
      if (state.images.length) {
        $('file-list').focus();
      } else {
        focusPathInput();
      }
    }
    if (moveOn) {
      await selectImage(answer.next_id);
      announce(text);          // 다음 사진을 읽는 동안의 진행 글에 묻히지 않게, 다 읽은 뒤에 화면 낭독기에 알립니다
    }
  }

  // ---------------------------------------------------------------------------
  // 사진 열기(계획 6장): 대화상자, 경로 붙여넣기, 끌어다 놓기 안내
  // ---------------------------------------------------------------------------

  function focusPathInput() {
    const input = document.body.dataset.view === 'empty' ? $('empty-path-input') : $('path-input');
    input.focus();
  }

  const OPEN_BUTTON_IDS = ['open-files-button', 'open-folder-button', 'empty-open-files-button',
                           'empty-open-folder-button'];

  /** [파일 열기]·[폴더 열기]: 서버가 파일 선택 창을 엽니다. kind 는 'files' 또는 'folder'. */
  async function openDialog(kind) {
    if (isBusy('dialog')) {
      return;
    }
    clearError('open');
    busyBegin('dialog');
    setProgress('dialog', TEXT.dialogWaiting, null, true);
    setOpenButtonsDisabled(true);
    let answer = null;
    try {
      answer = await request('POST', '/api/dialog', {kind: kind});
    } catch (e) {
      reportError('open', e);
      if (e instanceof ApiError && e.code === 'no_dialog') {
        focusPathInput();
      }
    } finally {
      clearProgress('dialog');
      setOpenButtonsDisabled(false);
      busyEnd('dialog');
    }
    if (!answer) {
      return;
    }
    if (answer.status === 'ok' && answer.paths && answer.paths.length) {
      await openPaths({paths: answer.paths});
    } else if (answer.message) {
      // 고르지 않고 시간이 넘었을 때 등: 서버의 글을 알림으로 보입니다.
      setNote('open', {message: answer.message, advice: answer.advice || ''});
    }
  }

  function setOpenButtonsDisabled(disabled) {
    // 누른 버튼이 초점을 가진 채 잠깁니다. 파일 선택 창이 닫히면 busyEnd 가 초점을 돌려줍니다(검증 U-05).
    for (const id of OPEN_BUTTON_IDS) {
      setDisabled($(id), disabled, ['path-input', 'empty-path-input']);
    }
  }

  function skippedItems(skipped) {
    return (skipped || []).map((s) => s.name + ': ' + s.reason + (s.advice ? ' ' + s.advice : ''));
  }

  /** 경로를 서버에 보냅니다. body: {text: 붙여 넣은 글} 또는 {paths: [경로]}. 연 뒤 첫 사진을 고릅니다. */
  async function openPaths(body, options) {
    clearError('open');
    clearNote('open', true);
    busyBegin('open');
    let answer = null;
    try {
      answer = await request('POST', '/api/open', body);
    } catch (e) {
      const skipped = e instanceof ApiError ? (e.body.skipped || []) : [];
      // 이유가 오류 글과 같은 파일은 이름만 적습니다(같은 글을 되풀이하지 않게).
      const items = skipped.map((item) => (item.reason === e.message ? item.name : skippedItems([item])[0]));
      reportError('open', e, {items: items});
    } finally {
      busyEnd('open');
    }
    if (!answer) {
      renderNotices();
      return false;
    }
    if (options && options.input) {
      options.input.value = '';
      fitPathInput(options.input);
    }
    state.images = answer.images || state.images;
    if (answer.images && answer.images.length) {
      setRestarted(false);
    }
    if (answer.skipped && answer.skipped.length) {
      setNote('open', {title: '열지 않은 파일 ' + answer.skipped.length + '개', items: skippedItems(answer.skipped)});
    } else {
      renderNotices();
    }
    renderFileList();
    updateActions();
    const focusScale = Boolean(options && options.fromKeyboard);
    if (answer.added && answer.added.length) {
      await selectImage(answer.added[0].id, {focusScale: focusScale});
      tellRestored(answer.restored || []);
    } else {
      // 이미 열린 사진의 경로를 다시 넣었으면 그 사진으로 옮겨 가 파일을 새로 읽습니다(검증 U-02).
      // 연 뒤에 파일이 바뀌었으면 서버가 '새로 읽었습니다'를 알리고, 같으면 분석이 그대로 남습니다.
      const again = (answer.skipped || []).find((item) => item.code === 'already_open' && item.image_id);
      if (again && !state.analysisJobs.has(again.image_id) && !isBusy('export')) {
        await selectImage(again.image_id, {reload: true, focusScale: focusScale});
        // 바뀐 파일을 새로 읽었다고 알렸으면 그 사진의 '이미 열린 사진입니다'는 알림에서 뺍니다. 새로 읽었다는 글과
        // 나란히 보이면 열지 않았다는 말로 읽힙니다(검증 R1-04). 바뀌지 않은 사진이면 그대로 둡니다.
        if (state.notes.some((item) => item.source === 'load' && item.imageId === again.image_id)) {
          const rest = answer.skipped.filter((item) => item !== again);
          setNote('open', rest.length
            ? {title: '열지 않은 파일 ' + rest.length + '개', items: skippedItems(rest)} : null);
        }
      }
    }
    if (focusScale && (!document.activeElement || document.activeElement === document.body)) {
      // 빈 화면의 경로 입력칸은 사진이 열리면 사라집니다. 사진을 읽지 못해 초점이 갈 곳이 없으면 옆의 경로 입력칸에 둡니다(U-05).
      focusPathInput();
    }
    return true;
  }

  /** 목록에서 뺐던 사진을 다시 열었을 때(검증 U-09): 서버가 되살린 분석과 뺀 물체가 그대로 있는 사진 수를 알립니다.
      분석하지 않고도 결과가 보이는 까닭을 한 번 말해 줍니다. 먼저 고른 사진을 다 읽은 뒤에 부릅니다(읽는 동안의
      진행 글에 묻히지 않게). 그사이 파일이 바뀐 사진은 서버가 새로 읽어 분석이 없으므로 세지 않습니다. 그때는
      서버의 '새로 읽었습니다' 글이 보입니다. */
  function tellRestored(ids) {
    const back = ids.map(imageBrief).filter((img) => img && (img.status === 'analyzed' || img.status === 'stale'));
    if (!back.length) {
      return;
    }
    const text = '목록에서 뺐던 사진 ' + back.length + '장을 다시 열었습니다. ' + TEXT.restored;
    toast(text);
    announce(text);
  }

  /** 경로 입력칸의 줄 수에 맞춰 높이를 늘립니다(네 줄까지). */
  function fitPathInput(input) {
    const lines = input.value.split('\n').length;
    input.rows = Math.max(1, Math.min(4, lines));
  }

  function onPathKey(e) {
    if (e.key !== 'Enter' || e.shiftKey || e.isComposing) {
      return;
    }
    e.preventDefault();
    const input = e.currentTarget;
    if (input.value.trim() === '') {
      return;
    }
    openPaths({text: input.value}, {input: input, fromKeyboard: true});
  }

  /** 끌어다 놓기: 브라우저가 그 파일로 넘어가지 않게 막고 안내를 보입니다(계획 6장). */
  function onDragOver(e) {
    if (e.dataTransfer && Array.from(e.dataTransfer.types || []).indexOf('Files') >= 0) {
      e.preventDefault();
      e.dataTransfer.dropEffect = 'none';
    }
  }

  function onDrop(e) {
    if (e.dataTransfer && Array.from(e.dataTransfer.types || []).indexOf('Files') >= 0) {
      e.preventDefault();
      setError('open', {message: TEXT.dropped, advice: ''});
    }
  }

  // ---------------------------------------------------------------------------
  // 지금 보는 사진: 읽기 작업, 사진 정보, 결과
  // ---------------------------------------------------------------------------

  function dropResult() {
    leaveBox(true);                  // 결과가 없으면 고를 물체가 없습니다(Phase 10 P10-5)
    state.result = null;
    state.rowByLabel = new Map();
    state.order = [];
    state.selection = new Set();
    state.anchor = null;
    state.cursor = null;
    state.hover = null;
    viewerCall('setObjects', null);
    viewerCall('setSelection', []);
    syncCategoryOverlay();           // 결과가 없으면 겹쳐 보기도 끕니다(Phase 5)
    syncRegions();                   // 사진 위 부분 영역도 지웁니다(Phase 6)
  }

  /** 목록에서 사진을 골랐을 때: 읽기 작업을 돌리고 끝나면 정보와 결과를 받습니다. */
  async function selectImage(id, options) {
    const reload = Boolean(options && options.reload);
    // 타일을 받지 못한 사진(다른 창이 다른 사진을 골라 서버가 이 사진을 내려놓았을 때)은 다시 누르면 새로 읽습니다(P-04).
    const broken = state.tilesFailed === id;
    if (!reload && !broken && id === state.currentId && state.info && state.info.loaded && !state.loadingId) {
      return;
    }
    state.tilesFailed = null;
    clearError('tiles', true);
    flushDebounce('settings');     // 기다리던 숫자 변경이 있으면 사진을 바꾸기 전에 보냅니다
    const seq = ++state.seq.load;
    leaveRuler();
    leavePick(false);                // 다른 사진으로 옮기면 표본 찍기를 끕니다(분석은 부르지 않음, DESIGN_P5 5.2 의 6번)
    leaveDraw();                     // 영역 그리기도 끕니다(그리던 점은 버리고 알림, Phase 6 설계 6.3)
    leaveBox(true);                  // 사각형 고르기도 끕니다(Phase 10 P10-5)
    closeCategoryBoxes();
    state.samplesError = null;
    state.partsError = null;
    state.partsHint = null;
    sampleKeyShown = null;           // viewer 가 사진을 비우며 표본 점과 겹쳐 보기 그림도 지웁니다
    categoryKeyShown = null;
    state.loadingId = id;
    state.currentId = id;
    state.info = null;
    state.version = 0;
    state.history = null;
    state.scaleError = null;
    dropResult();
    viewerCall('setImage', null);
    clearError('load');
    clearError('analyze', true);
    setFileCursor(id);
    renderAll();
    let job = null;
    try {
      // reload: 지금 보는 사진이어도 파일을 다시 읽습니다(연 뒤에 바뀐 사진의 [다시 읽기], 검증 U-02).
      const answer = await request('POST', '/api/images/' + encodeURIComponent(id) + '/load',
        reload ? {reload: true} : undefined);
      job = await followJob(answer.job_id, 'load');
    } catch (e) {
      if (seq !== state.seq.load) {
        return;
      }
      state.loadingId = null;
      state.currentId = null;
      reportError('load', e, {imageId: id});
      renderAll();
      return;
    }
    if (seq !== state.seq.load) {
      return;              // 그 사이에 다른 사진을 골랐습니다
    }
    state.loadingId = null;
    if (job.status === 'error') {
      state.currentId = null;
      setError('load', job.error, {imageId: id});
      await refreshList();
      renderAll();
      return;
    }
    const notice = job.result && job.result.notice;
    if (notice) {
      toast(notice);
      setNote('load', {imageId: id, message: notice});
      dropRereadAction(id);    // 다른 길(경로 다시 붙여넣기 등)로 새로 읽었어도 그 사진의 [다시 읽기]는 지웁니다(검증 R1-06)
    } else {
      clearNote('load', true);
    }
    await refreshCurrent();
    await refreshList();
    if (options && options.focusScale && !$('scale-chip').hidden) {
      const active = document.activeElement;
      if (!active || active === document.body || active.classList.contains('path-input')) {
        $('scale-chip').focus();
      }
    }
  }

  /** 서버의 사진 정보를 화면 상태로 받아들입니다. 판 번호가 낮은(오래된) 답은 버립니다. */
  function adoptInfo(info) {
    if (!info || info.id !== state.currentId) {
      return false;
    }
    if (state.info && state.info.id === info.id && info.version < state.version) {
      return false;
    }
    state.info = info;
    state.version = info.version;
    state.history = info.history || state.history;
    if (!info.busy) {
      state.pendingScale.delete(info.id);
    }
    if (info.loaded) {
      viewerCall('setImage', info);
    }
    return true;
  }

  /** 지금 사진의 정보(와 분석했으면 결과)를 다시 받아 화면을 그립니다. 돌려주는 값: 방금 받은 사진 정보를 화면이
      받아들였으면 true, 받지 못했거나(연결 끊김 등) 버렸으면(더 새 요청이 있음, 다른 사진을 고름, 오래된 답) false.
      밀려난 작업을 따라가던 쪽(trackAnalysis)이 '따라갈 작업이 없다'를 방금 받은 정보로만 판단하려고 봅니다(FUNC2-01). */
  async function refreshCurrent() {
    const id = state.currentId;
    if (!id) {
      return false;
    }
    const seq = ++state.seq.info;
    let info = null;
    try {
      info = await request('GET', '/api/images/' + encodeURIComponent(id));
    } catch (e) {
      reportError('load', e, {imageId: id});
      return false;
    }
    if (seq !== state.seq.info || id !== state.currentId) {
      return false;
    }
    if (!adoptInfo(info)) {
      return false;
    }
    if (!info.loaded && !state.loadingId) {
      // 서버가 이 사진을 메모리에 두고 있지 않습니다(다른 창에서 다른 사진을 골랐을 때 등). 다시 읽습니다.
      state.info = null;
      await selectImage(id);
      return false;
    }
    // 모두 분석이 넣은 사진 작업(pending_batch)은 따라가지 않습니다. 진행은 일괄 하나로 따라갑니다(DESIGN_P7 6.4, C-03)
    if (info.pending_job && !info.pending_batch && state.analysisJobs.get(id) !== info.pending_job) {
      // 화면이 보내지 않은 작업이라 설정을 싣지 않았습니다. 마지막으로 보낸 번호를 주어, 이미 보낸 변경만 작업이 끝날 때
      // 지우고 아직 보내지 않은 변경(작업 앞에 생겼든 도는 동안 생겼든)은 남깁니다(RC-01, RC2-01)
      trackAnalysis(id, info.pending_job, sentGenOf(id));
    }
    if (info.analyzed) {
      await loadResult(0);
    } else {
      dropResult();
    }
    renderAll();
    return true;
  }

  /** 결과와 윤곽을 받습니다. 둘의 판 번호가 다르면(그 사이에 바뀜) 한 번 더 받습니다. */
  async function loadResult(attempt) {
    const id = state.currentId;
    const seq = ++state.seq.result;
    const base = '/api/images/' + encodeURIComponent(id);
    let result = null;
    let outlines = null;
    try {
      const got = await Promise.all([request('GET', base + '/result'),
                                     request('GET', base + '/outlines', undefined, {binary: true})]);
      result = got[0];
      outlines = got[1];
    } catch (e) {
      if (e instanceof ApiError && e.code === 'not_analyzed') {
        dropResult();
        return;
      }
      reportError('analyze', e, {imageId: id});
      return;
    }
    if (seq !== state.seq.result || id !== state.currentId) {
      return;
    }
    if (result.version < state.version) {
      return;              // 오래된 답
    }
    if (outlines.version !== result.version && attempt < 2) {
      await loadResult(attempt + 1);
      return;
    }
    adoptResult(result, outlines.data);
  }

  function adoptResult(result, outlines) {
    const sameAnalysis = state.result && state.result.analysis_id === result.analysis_id
      && state.result.image_id === result.image_id;
    state.result = result;
    state.version = Math.max(state.version, result.version);
    state.history = result.history || state.history;
    state.rowByLabel = new Map(result.rows.map((row) => [row.label, row]));
    if (!state.definition || result.definitions.indexOf(state.definition) < 0) {
      state.definition = result.definition;
    }
    if (sameAnalysis) {
      state.selection = new Set(Array.from(state.selection).filter((label) => state.rowByLabel.has(label)));
    } else {
      state.selection = new Set();
      state.anchor = null;
      state.cursor = null;
      state.hover = null;
      leaveBox(true);                // 새 분석의 결과: 사각형 고르기를 끕니다(Phase 10 P10-5)
    }
    viewerCall('setObjects', {rows: result.rows, autoExcluded: result.auto_excluded, outlines: outlines});
    viewerCall('setSelection', Array.from(state.selection));
    syncMeasureLines();
    adoptPartsResult(result);        // 부분 영역(Phase 6): 사진 위 영역과 주의 목록의 바탕
    renderTable();
    ensureCategoryImage();           // 색 범주 겹쳐 보기 그림(Phase 5)
  }

  /** SG 를 보는 동안 사진 위에 물체마다 SG 길이 선·폭 선을 그립니다(SG 화면 단계 C, DESIGN 2.4 '계측 선').
      선은 결과 행의 sg_lines(엔진 SG_draw 그대로)이고, viewer 가 윤곽 아래·번호 알약 아래에 그립니다. 윤곽을 끄면
      viewer 가 선도 함께 끕니다. 다른 정의로 돌아오면 끄므로 사진 그림은 예전과 같습니다. 바뀔 때만 viewer 에 알립니다. */
  function syncMeasureLines() {
    const on = Boolean(state.result) && Boolean(state.result.sg_measured) && state.definition === SG_DEFINITION;
    if (on !== measureLinesOn) {
      measureLinesOn = on;
      viewerCall('setOptions', {measureLines: on});
    }
  }

  // ---------------------------------------------------------------------------
  // 세그먼트 컨트롤(DESIGN 6장): 묶음은 radiogroup, 항목은 radio. 화살표 키로 옮깁니다.
  // ---------------------------------------------------------------------------

  function setSegmented(group, value) {
    const items = Array.from(group.querySelectorAll('.seg'));
    let any = false;
    for (const item of items) {
      const on = item.dataset.value === value;
      any = any || on;
      item.setAttribute('aria-checked', on ? 'true' : 'false');
      item.tabIndex = on ? 0 : -1;
    }
    if (!any && items.length) {
      items[0].tabIndex = 0;
    }
  }

  function wireSegmented(group, onChange) {
    group.addEventListener('click', (e) => {
      const item = e.target.closest('.seg');
      if (item && !item.disabled && item.getAttribute('aria-checked') !== 'true') {
        onChange(item.dataset.value);
      }
    });
    group.addEventListener('keydown', (e) => {
      const items = Array.from(group.querySelectorAll('.seg')).filter((item) => !item.disabled);
      const at = items.indexOf(document.activeElement);
      if (at < 0) {
        return;
      }
      let to = null;
      if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
        to = (at + 1) % items.length;
      } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
        to = (at - 1 + items.length) % items.length;
      } else if (e.key === 'Home') {
        to = 0;
      } else if (e.key === 'End') {
        to = items.length - 1;
      } else {
        return;
      }
      e.preventDefault();
      items[to].focus();
      onChange(items[to].dataset.value);
    });
  }

  // ---------------------------------------------------------------------------
  // 개체별 표(계획 2.1·4장, DESIGN 6장 '표')
  // 행은 결과가 올 때 한 번만 만듭니다. 고르기·빼기·정의 바꾸기·정렬은 바뀐 칸만 고치거나 있는 행을 옮깁니다.
  // ---------------------------------------------------------------------------

  function columnByKey(key) {
    return state.result.columns.find((c) => c.key === key) || null;
  }

  /** 고른 정의에서 그 역할(length·width·ratio)을 맡는 열 */
  function roleColumn(role) {
    return state.result.columns.find((c) => c.group === state.definition && c.role === role) || null;
  }

  /** 정의 밖 열(면적·둘레·원형도·충실도) 자리에 보일 열. 고른 정의가 그 자리를 맡는 열(columns[].replaces)을 가지면
      그 열입니다(SG: 면적 SG_AS, 둘레 SG_PL, 원형도 SG_CS). 그런 정의에서 맡는 열이 없는 자리(SG 의 충실도)는 숨깁니다
      (null). 한 표 안에서 정의를 섞지 않습니다(계획 8장, SG 화면 단계 B). 그 밖의 정의(Feret·타원·사각형)는 예전과 같이
      ImageJ 열 그대로입니다. */
  function outsideColumn(key, definition) {
    const columns = state.result.columns;
    const own = columns.find((c) => c.group === definition && c.replaces === key);
    if (own) {
      return own;
    }
    const replacing = columns.some((c) => c.group === definition && c.replaces);
    return replacing ? null : columnByKey(key);
  }

  /** 표의 열 목록. 정의 밖 열의 id 는 그 열의 key 입니다(ImageJ 열은 예전과 같은 'Area' 등, SG 가 맡은 자리는 'SG_AS' 등).
      그래서 정렬 열쇠(state.sort.key)가 언제나 보이는 열의 값을 가리킵니다. */
  function tableColumns(definition) {
    const chosen = definition === undefined ? state.definition : definition;
    const out = [{id: 'label'}];
    for (const key of TABLE_BEFORE_GROUP) {
      const column = outsideColumn(key, chosen);
      if (column) {
        out.push({id: column.key, column: column});
      }
    }
    for (const role of ROLES) {
      const column = state.result.columns.find((c) => c.group === chosen && c.role === role) || null;
      if (column) {
        out.push({id: 'role:' + role, role: role, column: column});
      }
    }
    for (const key of TABLE_AFTER_GROUP) {
      const column = outsideColumn(key, chosen);
      if (column) {
        out.push({id: column.key, column: column});
      }
    }
    // 색 범주 비율 열(Phase 5, DESIGN_P5 5.5): 범주 순서대로 '비고' 앞에. 픽셀 수·평균 색은 '고른 물체' 칸에서 봅니다.
    for (const column of state.result.columns) {
      if (column.source === 'color' && column.kind === 'percent') {
        out.push({id: column.key, column: column});
      }
    }
    // 부분 영역 열(Phase 6, 설계 5.2): 배면적비·배/배유 면적비 또는 강면적비·등가 벽 두께를 색 범주 열 다음에.
    // 나머지 부분 영역 열(넓이·배 길이·폭 등)은 '고른 물체' 칸에서 봅니다. 이 함수만 떼어 돌려 보는 시험이 있어
    // 열 목록을 이 안에 둡니다.
    for (const key of ['part:embryo_pct', 'part:embryo_rest_pct', 'part:lumen_pct', 'part:wall_thickness']) {
      const column = state.result.columns.find((c) => c.key === key && c.source === 'part');
      if (column) {
        out.push({id: column.key, column: column});
      }
    }
    out.push({id: 'note'});
    return out;
  }

  /** 정의를 바꿀 때 정렬 열쇠를 옮깁니다: 면적으로 정렬하던 표는 SG 를 고르면 SG 면적으로, 돌아오면 다시 면적으로
      정렬합니다(columns[].replaces 로 짝지음). 짝이 없는 열(SG 를 고를 때의 충실도)은 renderTable 이 정렬을 풉니다. */
  function carriedSortKey(key, definition) {
    if (!key || key.startsWith('role:') || key === 'label' || key === 'note') {
      return key;
    }
    const columns = state.result.columns;
    const now = columns.find((c) => c.key === key) || null;
    const base = now && now.replaces ? now.replaces : key;       // ImageJ 쪽 열쇠로 되돌린 뒤
    const spec = tableColumns(definition).find((s) => s.column && (s.id === base || s.column.replaces === base));
    return spec ? spec.id : key;
  }

  /** '주의' 칸에 적을 표시의 차례. 엔진 차례 그대로이되, 번호 옆 글자가 '△'·'싸'(Phase 10)이면 그 글자의 표시를 맨
      앞에 둡니다(엔진이 이 둘을 끝에 붙여 '△ 분리로 생김, 모양 다름'처럼 글자와 첫 뜻이 어긋나지 않게). '!'·'?' 는 예전 그대로. */
  function noteFlags(row) {
    const flags = Array.isArray(row.flags) ? row.flags.slice() : [];
    const pick = MARK_PICKS.find((item) => item.glyph === row.mark);
    const at = pick ? flags.indexOf(pick.flag) : -1;
    if (at > 0) {
      flags.splice(at, 1);
      flags.unshift(pick.flag);
    }
    return flags;
  }

  /** '주의' 칸의 글: 뺀 물체는 '뺌', 표시(mark)와 그 뜻(계획 2.4) */
  function noteText(row) {
    const parts = [];
    if (row.user_excluded) {
      parts.push('뺌');
    }
    const flags = noteFlags(row).map((flag) => FLAG_TEXT[flag] || flag);
    if (flags.length) {
      parts.push((row.mark ? row.mark + ' ' : '') + flags.join(', '));
    }
    // SG 를 보는 동안 SG 값이 없는 행(1 px 굵기 선 등)은 까닭을 적습니다. 화면에만 보이고 결과표에는 넣지 않습니다
    // (CLAUDE.md '주의·경고는 화면에'. SG 화면 재수정 UX-01). 다른 정의에서는 예전 글 그대로입니다.
    if (state.definition === SG_DEFINITION && sgUnmeasured(row)) {
      parts.push(TEXT.sgUnmeasured);
    }
    return parts.join(' · ');
  }

  /** 그 행에 SG 값이 없는지(엔진이 잴 수 없어 NaN, API 의 null). SG 값이 있는 결과에서만 참이 될 수 있습니다.
      SG 값은 물체마다 여섯이 함께 있거나 함께 없습니다(엔진 sg_rows). 길이 열로 봅니다. */
  function sgUnmeasured(row) {
    const result = state.result;
    if (!result || !result.sg_measured) {
      return false;
    }
    const length = result.columns.find((c) => c.group === SG_DEFINITION && c.role === 'length');
    return Boolean(length) && !isNumber(row.values[length.key]);
  }

  /** 열 이름에 정의를 밝힌 글. 예: '최대 지름(Feret)' */
  function columnFullName(column) {
    return column.name + (column.group ? '(' + column.group + ')' : '');
  }

  /** 열의 ImageJ 이름을 풍선 글에 적습니다. ImageJ 에 없는 값(장폭비(Feret), 사각형 값 등)은 그렇다고 적습니다(D-01). */
  function imagejText(column) {
    return column.imagej ? 'ImageJ 이름 ' + column.imagej : TEXT.notInImageJ;
  }

  /** 열의 풀이(풍선 글). SG 열(columns[].source 'sg')은 'SmartGrain 논문 정의 · ImageJ에 없는 값'입니다(SG 화면 단계 B). */
  function columnHelp(column) {
    if (column.source === 'part') {
      // 부분 영역 열(Phase 6): 비율은 사진에서 잰 2차원 면적비입니다(무게비가 아님, 설계 6.6)
      return TEXT.notInImageJ + (column.unit === '%' ? ' · 사진에서 잰 2차원 면적비' : '');
    }
    return column.source === 'sg' ? TEXT.sgSource + ' · ' + TEXT.notInImageJ : imagejText(column);
  }

  function headerCell(spec) {
    let name = '';
    let unit = '';
    let title = '';
    let cls = '';
    if (spec.id === 'label') {
      name = '번호';
      title = '사진 위 번호';
      cls = 'col-label';
    } else if (spec.id === 'note') {
      name = '주의';
      title = '물체에 붙은 표시와 그 뜻';
      cls = 'col-note';
    } else {
      const c = spec.column;
      name = c.name;
      // 단위는 머리글에만 적습니다. 장폭비는 단위가 없으므로 그 자리에 정의 이름을 적습니다. 정의에 딸린 열 가운데
      // 단위가 없는 다른 열(SG 를 고른 표의 원형도)도 같이 정의 이름을 적습니다(ImageJ 원형도와 헷갈리지 않게, SG 화면 단계 B).
      unit = spec.role === 'ratio' || (c.group && !c.unit) ? c.group : (c.unit || '');
      title = columnFullName(c) + ' · ' + columnHelp(c) + ' · 결과표 열 ' + c.file_name;
      cls = spec.role || c.source === 'part' ? 'col-wide' : (c.source === 'color' ? 'col-cat' : '');
    }
    return el('th', {scope: 'col', class: cls, 'aria-sort': 'none', dataset: {sort: spec.id}},
      el('button', {type: 'button', class: 'th-button', title: title, dataset: {sort: spec.id}},
        el('span', {class: 'th-name', text: name}),
        unit ? el('span', {class: 'th-unit', text: unit}) : null,
        el('span', {class: 'th-sort', 'aria-hidden': 'true'})));
  }

  function buildRow(row, specs) {
    const tr = document.createElement('tr');
    tr.id = 'object-row-' + row.label;
    tr.dataset.label = String(row.label);
    tr.setAttribute('aria-selected', 'false');
    if (row.user_excluded) {
      tr.className = 'is-excluded';
    }
    const entry = {tr: tr, cells: {}, note: null};
    for (const spec of specs) {
      const td = document.createElement('td');
      if (spec.id === 'label') {
        td.textContent = String(row.label);
      } else if (spec.id === 'note') {
        td.className = 'col-note';
        td.textContent = noteText(row);
        td.title = td.textContent;       // 주의 칸은 좁으면 말줄임하므로 전체 글을 풍선 글로 둡니다(재확인 N1)
        entry.note = td;
      } else {
        td.textContent = fmt(row.values[spec.column.key], spec.column.digits);
        if (spec.role) {
          entry.cells[spec.role] = td;
        }
      }
      tr.append(td);
    }
    state.rowEls.set(row.label, entry);
    return tr;
  }

  /** 결과가 새로 왔을 때 표를 만듭니다. */
  function renderTable() {
    const head = clear($('object-table-head'));
    const body = clear($('object-table-body'));
    state.rowEls = new Map();
    state.order = [];
    const result = state.result;
    // 색 범주 비율 열이 붙는 표는 좁은 꼴(머리글 두 줄, 좁은 열)로 그려 1440 px 에서 범주 셋까지 가로 굴림 없이
    // 보이게 합니다(재수정 UI-07). 범주가 없는 표(종자 형태 등)는 지금과 같습니다.
    $('object-table').classList.toggle('is-compact', Boolean(result)
      && result.columns.some((c) => (c.source === 'color' && c.kind === 'percent') || c.source === 'part'));
    if (result) {
      const specs = tableColumns();
      for (const spec of specs) {
        head.append(headerCell(spec));
      }
      const fragment = document.createDocumentFragment();
      for (const row of result.rows) {
        fragment.append(buildRow(row, specs));
      }
      body.append(fragment);
      if (state.sort.key && !specs.some((spec) => spec.id === state.sort.key)) {
        state.sort = {key: null, dir: 1};
      }
      applySort();
      markSortHeader();
      for (const label of state.selection) {
        markSelected(label, true);
      }
      setCursor(state.cursor !== null && state.rowEls.has(state.cursor) ? state.cursor : null);
    }
    renderDefinitionControl();
    updateTableChrome();
  }

  /** 정렬 값: 숫자가 아닌 값(null)은 방향과 상관없이 맨 아래에 둡니다. */
  function sortGetter(key) {
    if (key === 'label') {
      return (row) => row.label;
    }
    if (key === 'note') {
      return (row) => noteText(row) || null;
    }
    let valueKey = key;
    if (key.startsWith('role:')) {
      const column = roleColumn(key.slice(5));
      valueKey = column ? column.key : null;
    }
    return (row) => {
      const v = row.values[valueKey];
      return isNumber(v) ? v : null;
    };
  }

  /** 정렬 순서를 다시 세고, 있는 행을 그 순서로 옮깁니다(행을 새로 만들지 않습니다). */
  function applySort() {
    const rows = state.result.rows.slice();
    const dir = state.sort.dir;
    if (state.sort.key) {
      const value = sortGetter(state.sort.key);
      rows.sort((a, b) => {
        const x = value(a);
        const y = value(b);
        if (x === null || y === null) {
          if (x === y) {
            return a.label - b.label;
          }
          return x === null ? 1 : -1;
        }
        if (x < y) {
          return -dir;
        }
        if (x > y) {
          return dir;
        }
        return a.label - b.label;
      });
    } else {
      rows.sort((a, b) => a.label - b.label);
    }
    state.order = rows.map((row) => row.label);
    const fragment = document.createDocumentFragment();
    for (const label of state.order) {
      fragment.append(state.rowEls.get(label).tr);
    }
    $('object-table-body').append(fragment);
  }

  function markSortHeader() {
    for (const th of $('object-table-head').children) {
      const on = state.sort.key === th.dataset.sort;
      th.setAttribute('aria-sort', on ? (state.sort.dir > 0 ? 'ascending' : 'descending') : 'none');
      const glyph = th.querySelector('.th-sort');
      if (glyph) {
        glyph.textContent = on ? (state.sort.dir > 0 ? '↑' : '↓') : '';
      }
    }
  }

  /** 머리글 버튼에 초점이 가면 그 버튼(과 초점 링)이 보이게 표 칸을 가로로 굴립니다(Phase 8 P8-03). 머리글은 위에
      붙어 있어(sticky) 브라우저가 스스로 굴려 주지 않으므로, 가로로만 직접 맞춥니다. 8 px 는 초점 링(2 px 띄움 + 2 px)과
      여유입니다. */
  function onHeaderFocus(e) {
    const button = e.target.closest('.th-button');
    const scroll = $('table-scroll');
    if (!button || !scroll) {
      return;
    }
    const b = button.getBoundingClientRect();
    const frame = scroll.getBoundingClientRect();
    const left = frame.left + scroll.clientLeft;
    const right = left + scroll.clientWidth;
    if (b.right + HEADER_FOCUS_PAD > right) {
      scroll.scrollLeft += b.right + HEADER_FOCUS_PAD - right;
    } else if (b.left - HEADER_FOCUS_PAD < left) {
      scroll.scrollLeft -= left - (b.left - HEADER_FOCUS_PAD);
    }
  }

  /** 머리글을 누르면 오름차순, 다시 누르면 내림차순, 한 번 더 누르면 번호순입니다. */
  function onHeaderClick(e) {
    const button = e.target.closest('.th-button');
    if (!button || !state.result) {
      return;
    }
    const key = button.dataset.sort;
    const sort = state.sort;
    if (sort.key !== key) {
      // 번호 열은 처음 순서가 이미 오름차순이므로 내림차순부터 시작합니다.
      state.sort = {key: key, dir: key === 'label' ? -1 : 1};
    } else if (sort.dir === 1) {
      state.sort = {key: key, dir: -1};
    } else {
      state.sort = {key: null, dir: 1};
    }
    applySort();
    markSortHeader();
    if (state.cursor !== null) {
      revealRow(state.cursor);
    }
  }

  function renderDefinitionControl() {
    const group = $('definition-control');
    // 결과가 없으면 사진의 레시피(Phase 5: 세션의 지금 레시피와 다를 수 있음)의 정의를 보입니다.
    const names = (state.result && state.result.definitions) || photoRecipe().definitions || [];
    const have = Array.from(group.querySelectorAll('.seg')).map((item) => item.dataset.value);
    if (have.join('|') !== names.join('|')) {
      clear(group);
      for (const name of names) {
        // [SG] 는 SG 값이 있는 결과(종자 레시피)에만 있습니다(서버의 definitions). 풍선 글로 출처를 밝힙니다.
        group.append(el('button', {type: 'button', class: 'seg', role: 'radio', 'aria-checked': 'false',
                                   tabindex: '-1', dataset: {value: name}, text: name,
                                   title: name === SG_DEFINITION ? TEXT.sgTitle : null}));
      }
      group.dataset.count = String(names.length);      // 단추가 넷이면 묶음을 넓힙니다(app.css)
    }
    setSegmented(group, state.definition);
    renderDefinitionNote();
  }

  /** SG 를 고른 동안 정의 단추 아래에 한 줄 안내를 둡니다(SG 화면 단계 B). 다른 정의로 돌아오면 숨기고 글도 비웁니다.
      정의 단추 묶음의 aria-describedby 가 이 줄을 가리키므로, 숨긴 줄에 글이 남으면 Feret 을 보는 동안에도 화면 읽기
      프로그램이 SG 안내를 읽었습니다(SG 화면 재수정 UX-06).
      글은 토막(SG_NOTE_PIECES)으로 둡니다. 좁은 창에서는 note-more 토막을 눈에만 숨겨 'SG: ImageJ 정의와 값이 다른 것이
      정상입니다.'만 보입니다(app.css. 예전에는 앞 문장만 보여 헷갈림을 막는 문장이 보이지 않았음, UX-08). 전체 글은
      풍선 글과 화면 읽기 프로그램에 그대로 있습니다. */
  function renderDefinitionNote() {
    const note = $('definition-note');
    const on = Boolean(state.result) && state.definition === SG_DEFINITION;
    const full = TEXT.sgNoteLead + ' ' + TEXT.sgNoteMore;
    if (on && note.textContent !== full) {
      clear(note).append(...SG_NOTE_PIECES.map(([text, more]) => el('span', more ? {class: 'note-more', text: text}
                                                                                  : {text: text})));
      note.title = full;
    } else if (!on && note.textContent !== '') {
      clear(note);
      note.title = '';
    }
    note.hidden = !on;
  }

  /** 정의 밖 열(번호·역할 열·주의 칸이 아닌 열)의 id 목록. 정의를 바꿔 이것이 달라지면 표를 다시 만듭니다. */
  function outsideIds(definition) {
    return tableColumns(definition).filter((spec) => spec.column && !spec.role).map((spec) => spec.id).join('|');
  }

  /** 길이·폭 정의를 바꿉니다. Feret·타원·사각형 사이에서는 머리글 셋과 행마다 칸 셋만 고칩니다. SG 를 고르거나 SG 에서
      돌아올 때는 정의 밖 열도 바뀌므로(면적·둘레·원형도가 SG 값, 충실도 숨김) 표를 다시 만듭니다. 그때도 고른 물체,
      정렬(맡는 열로 옮김), 굴린 자리, 키보드 커서는 그대로 둡니다. 한 표 안에서 정의를 섞지 않습니다. */
  function setDefinition(name) {
    if (!name || name === state.definition) {
      return;
    }
    const before = state.definition;
    if (state.result && outsideIds(before) !== outsideIds(name)) {
      state.sort = {key: carriedSortKey(state.sort.key, name), dir: state.sort.dir};
      state.definition = name;
      syncMeasureLines();
      const scroll = $('table-scroll');
      const top = scroll.scrollTop;
      const left = scroll.scrollLeft;
      const hovered = state.hover !== null && state.rowEls.has(state.hover)
        && state.rowEls.get(state.hover).tr.classList.contains('is-hover');
      renderTable();
      scroll.scrollTop = top;
      scroll.scrollLeft = left;
      if (hovered && state.rowEls.has(state.hover)) {
        state.rowEls.get(state.hover).tr.classList.add('is-hover');
      }
      if (state.cursor !== null) {
        revealRow(state.cursor);
      }
      renderSummary();
      renderSelected();
      if (name === SG_DEFINITION) {
        // 화면 읽기 프로그램에 SG 안내 줄을 한 번 읽어 줍니다(눈으로는 정의 단추 아래에 보임, SG 화면 재수정 UX-06)
        announce(TEXT.sgNoteLead + ' ' + TEXT.sgNoteMore);
      }
      return;
    }
    state.definition = name;
    syncMeasureLines();
    renderDefinitionControl();
    if (state.result) {
      const specs = tableColumns().filter((spec) => spec.role);
      const headRow = $('object-table-head');
      for (const spec of specs) {
        const old = Array.from(headRow.children).find((th) => th.dataset.sort === spec.id);
        if (old) {
          old.replaceWith(headerCell(spec));
        }
      }
      for (const row of state.result.rows) {
        const entry = state.rowEls.get(row.label);
        for (const spec of specs) {
          entry.cells[spec.role].textContent = fmt(row.values[spec.column.key], spec.column.digits);
        }
      }
      if (state.sort.key && state.sort.key.startsWith('role:')) {
        applySort();
      }
      markSortHeader();
    }
    renderSummary();
    renderSelected();
  }

  // -- 고르기 ---------------------------------------------------------------------

  function markSelected(label, on) {
    const entry = state.rowEls.get(label);
    if (entry) {
      entry.tr.setAttribute('aria-selected', on ? 'true' : 'false');
    }
  }

  /** 키보드가 가리키는 행(초점 링이 보이는 행) */
  function setCursor(label) {
    const old = state.cursor !== null ? state.rowEls.get(state.cursor) : null;
    if (old) {
      old.tr.classList.remove('is-cursor');
    }
    state.cursor = label;
    const entry = label !== null ? state.rowEls.get(label) : null;
    const table = $('object-table');
    if (entry) {
      entry.tr.classList.add('is-cursor');
      table.setAttribute('aria-activedescendant', entry.tr.id);
    } else {
      table.removeAttribute('aria-activedescendant');
    }
  }

  /** 그 행이 보이게 표만 굴립니다(화면 전체는 굴리지 않습니다). */
  function revealRow(label) {
    const entry = state.rowEls.get(label);
    if (!entry) {
      return;
    }
    const scroll = $('table-scroll');
    const headHeight = $('object-table-head').offsetHeight;
    const top = entry.tr.offsetTop;
    const bottom = top + entry.tr.offsetHeight;
    if (top - headHeight < scroll.scrollTop) {
      scroll.scrollTop = top - headHeight;
    } else if (bottom > scroll.scrollTop + scroll.clientHeight) {
      scroll.scrollTop = bottom - scroll.clientHeight;
    }
  }

  /** 고른 물체를 바꿉니다. 바뀐 행만 고칩니다.
      options: {cursor, anchor, reveal(행이 보이게 표를 굴림), center(사진에서 그 물체가 보이게 옮김)} */
  function applySelection(next, options) {
    const opts = options || {};
    for (const label of state.selection) {
      if (!next.has(label)) {
        markSelected(label, false);
      }
    }
    for (const label of next) {
      if (!state.selection.has(label)) {
        markSelected(label, true);
      }
    }
    state.selection = next;
    if (opts.anchor !== undefined) {
      state.anchor = opts.anchor;
    }
    if (opts.cursor !== undefined) {
      setCursor(opts.cursor);
    }
    if (opts.reveal && state.cursor !== null) {
      revealRow(state.cursor);
    }
    viewerCall('setSelection', Array.from(next));
    if (opts.center && state.cursor !== null && next.has(state.cursor)) {
      viewerCall('centerOn', state.cursor);
    }
    updateTableTools();
    renderSelected();
    renderParts();           // [고른 물체의 영역 지우기]는 고른 물체를 따릅니다(Phase 6)
  }

  function rangeLabels(from, to) {
    const a = state.order.indexOf(from);
    const b = state.order.indexOf(to);
    if (a < 0 || b < 0) {
      return [to];
    }
    return state.order.slice(Math.min(a, b), Math.max(a, b) + 1);
  }

  function rowLabelOf(target) {
    const tr = target.closest ? target.closest('tr') : null;
    return tr && tr.dataset.label ? Number(tr.dataset.label) : null;
  }

  /** 행 누르기: 그냥 누르면 하나, Ctrl 은 더하거나 빼기, Shift 는 범위 */
  function onRowClick(e) {
    const label = rowLabelOf(e.target);
    if (label === null) {
      return;
    }
    const toggle = e.ctrlKey || e.metaKey;
    let next = null;
    let anchor = label;
    if (e.shiftKey && state.anchor !== null && state.rowEls.has(state.anchor)) {
      next = toggle ? new Set(state.selection) : new Set();
      for (const item of rangeLabels(state.anchor, label)) {
        next.add(item);
      }
      anchor = state.anchor;
    } else if (toggle) {
      next = new Set(state.selection);
      if (next.has(label)) {
        next.delete(label);
      } else {
        next.add(label);
      }
    } else {
      next = new Set([label]);
    }
    applySelection(next, {cursor: label, anchor: anchor, center: true});
    $('object-table').focus({preventScroll: true});
  }

  /** 표의 키보드: ↑↓ 로 옮기고(Shift 는 범위), Home·End·PageUp·PageDown, Ctrl+A 는 모두, Esc 는 고르기 풀기 */
  function onTableKey(e) {
    if (e.target !== e.currentTarget || !state.order.length || e.altKey) {
      return;
    }
    const order = state.order;
    const last = order.length - 1;
    const at = state.cursor !== null ? order.indexOf(state.cursor) : -1;
    const first = state.rowEls.get(order[0]);
    const rowHeight = (first && first.tr.offsetHeight) || 32;
    const page = Math.max(1, Math.floor($('table-scroll').clientHeight / rowHeight) - 2);
    let to = null;
    if (e.key === 'ArrowDown') {
      to = at < 0 ? 0 : Math.min(last, at + 1);
    } else if (e.key === 'ArrowUp') {
      to = at < 0 ? 0 : Math.max(0, at - 1);
    } else if (e.key === 'Home') {
      to = 0;
    } else if (e.key === 'End') {
      to = last;
    } else if (e.key === 'PageDown') {
      to = Math.min(last, Math.max(0, at) + page);
    } else if (e.key === 'PageUp') {
      to = Math.max(0, Math.max(0, at) - page);
    } else if ((e.key === 'a' || e.key === 'A') && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      applySelection(new Set(order), {});
      return;
    } else if (e.key === 'Escape' && state.selection.size && !state.ruler.active && !state.boxSelect) {
      e.preventDefault();
      applySelection(new Set(), {anchor: null});
      return;
    } else {
      return;
    }
    if (e.ctrlKey || e.metaKey) {
      return;
    }
    e.preventDefault();
    const label = order[to];
    if (e.shiftKey) {
      const anchor = state.anchor !== null && state.rowEls.has(state.anchor) ? state.anchor
        : (state.cursor !== null ? state.cursor : label);
      applySelection(new Set(rangeLabels(anchor, label)), {cursor: label, anchor: anchor, reveal: true, center: true});
    } else {
      applySelection(new Set([label]), {cursor: label, anchor: label, reveal: true, center: true});
    }
  }

  /** 사진에서 물체를 눌렀을 때(viewer.js 의 onSelect). additive 는 Ctrl·Shift 를 누른 채 누른 것입니다.
      info.box 이면 사각형 고르기(Phase 10 P10-5)이고 labels 는 사각형 안에 경계 상자가 다 든 물체입니다. */
  function onViewerSelect(labels, info) {
    if (!state.result) {
      return;
    }
    const known = (labels || []).filter((label) => state.rowByLabel.has(label));
    if (info && info.box) {
      selectBoxed(known);
      return;
    }
    const additive = Boolean(info && info.additive);
    let next = null;
    if (additive) {
      next = new Set(state.selection);
      for (const label of known) {
        if (next.has(label)) {
          next.delete(label);
        } else {
          next.add(label);
        }
      }
    } else {
      next = new Set(known);
    }
    if (known.length) {
      applySelection(next, {cursor: known[0], anchor: known[0], reveal: true});
    } else {
      applySelection(next, {});
    }
  }

  /** 사각형 고르기의 결과: 사각형 안의 물체를 지금 고른 것에 더합니다(이미 고른 것은 그대로, 빼지 않음). 고른 경로는
      다른 고르기와 같은 applySelection 이라 표 줄 강조, '고른 물체' 칸, 표 위 개수, [빼기]·[되살리기], Delete 가 그대로
      따라옵니다. 표의 커서는 사각형 안의 물체 가운데 지금 표 순서로 맨 앞 줄로 옮기고 그 줄이 보이게 굴립니다.
      내가 뺀 물체도 사각형 안이면 고릅니다(누르기로 고를 때와 같음). [빼기]는 그 가운데 빼지 않은 것만, [되살리기]는 뺀
      것만 다룹니다(섞인 고름의 기존 규칙). 프로그램이 뺀 물체(가장자리·작은 조각)는 표에 없어 고르지 않습니다. */
  function selectBoxed(labels) {
    const next = new Set(state.selection);
    for (const label of labels) {
      next.add(label);
    }
    if (!labels.length) {
      applySelection(next, {});        // 고른 것은 그대로(사진 보기의 고름도 앱의 것으로 다시 맞춤)
      toast(TEXT.boxEmpty);
      return;
    }
    const inBox = new Set(labels);
    const first = state.order.find((label) => inBox.has(label));
    applySelection(next, first === undefined ? {} : {cursor: first, anchor: first, reveal: true});
    announce(TEXT.boxPicked(labels.length, next.size));
  }

  /** 마우스를 올린 물체: 표의 행과 사진의 윤곽을 함께 표시합니다. */
  function setRowHover(label, fromViewer) {
    if (state.hover === label) {
      return;
    }
    const old = state.hover !== null ? state.rowEls.get(state.hover) : null;
    if (old) {
      old.tr.classList.remove('is-hover');
    }
    state.hover = label;
    const entry = label !== null ? state.rowEls.get(label) : null;
    if (entry && fromViewer) {
      entry.tr.classList.add('is-hover');
    }
    if (!fromViewer) {
      viewerCall('setHover', label);
    }
  }

  // -- 빼기 표시와 표 둘레 ------------------------------------------------------------

  /** 내가 뺀 물체 목록을 행과 사진에 맞춥니다. 바뀐 행만 고칩니다. */
  function applyUserExcluded(labels) {
    if (!state.result) {
      return;
    }
    const set = new Set(labels || []);
    for (const row of state.result.rows) {
      const on = set.has(row.label);
      if (row.user_excluded !== on) {
        row.user_excluded = on;
        const entry = state.rowEls.get(row.label);
        if (entry) {
          entry.tr.classList.toggle('is-excluded', on);
          entry.note.textContent = noteText(row);
          entry.note.title = entry.note.textContent;
        }
      }
    }
    viewerCall('setUserExcluded', Array.from(set));
    if (state.sort.key === 'note') {
      applySort();
    }
  }

  function analysisRunning() {
    return Boolean(state.currentId && state.analysisJobs.has(state.currentId));
  }

  // -- 아직 보내지 않은 설정(검증 R1-01) -------------------------------------------------
  // 분석한 사진에서 설정을 바꾸면 바로 다시 분석하지만, 두 경우에는 화면의 설정과 표의 값이 잠깐 또는 한동안 어긋납니다:
  // '수동 값'을 고르고 값을 정하지 않았을 때, 숫자 칸을 고치고 0.5초를 기다리는 동안. 그동안에는 표를 '다시 분석
  // 필요'처럼 흐리게 하고 주 버튼을 [분석]으로 두며, 내보내지 않습니다(화면에 보이는 설정으로 낸 값이라고 믿지 않게).

  /** 그 overlay 에 보낼 변경이 들어 있는지 */
  function overlayChanged(overlay) {
    return Boolean(overlay) && (Boolean(overlay.reset) || overlay.method !== undefined || overlay.value !== undefined
      || Object.keys(overlay.settings || {}).length > 0);
  }

  /** 지금 사진(분석한 사진)에 아직 보내지 않은 설정이 있는지. 분석 전 사진의 변경은 [분석]을 누를 때 보내므로
      여기에 들지 않습니다(그때는 주 버튼이 이미 [분석]입니다). */
  function settingsWaiting() {
    const info = state.info;
    if (!info || !info.loaded || !info.analyzed || state.loadingId || analysisRunning()) {
      return false;
    }
    return overlayChanged(state.overlay.get(info.id));
  }

  /** 내보내려는 사진 가운데 보내지 않은 설정이 남은 것(사진 요약의 목록). imageIds 를 주면 그 사진만 봅니다. */
  function unsentImages(imageIds) {
    return state.images.filter((img) => img.status === 'analyzed' && !state.analysisJobs.has(img.id)
      && (!imageIds || imageIds.indexOf(img.id) >= 0) && overlayChanged(state.overlay.get(img.id)));
  }

  /** 보내지 않은 설정이 생기거나 없어졌을 때 표·주 버튼·알림을 맞춥니다. */
  function renderWaiting() {
    if (!unsentImages().length) {
      clearError('export-unsent');
    }
    if (unsentKey() !== state.unsentShown) {
      renderFileList();       // 파일 목록의 ↻('다시 분석 필요')도 함께 맞춥니다(검증 R2-02)
    }
    updateTableChrome();
    updateActions();
  }

  function updateTableTools() {
    const result = state.result;
    let canExclude = false;
    let canInclude = false;
    if (result) {
      for (const label of state.selection) {
        const row = state.rowByLabel.get(label);
        if (row && row.user_excluded) {
          canInclude = true;
        } else if (row) {
          canExclude = true;
        }
      }
    }
    // 내보내는 동안에는 빼기·되살리기를 잠급니다. 내보낸 파일과 화면이 달라지지 않게 합니다(검증 P-03).
    // 영역 요청이 가는 동안에도 잠급니다(빼기가 옛 판 번호로 나가지 않게, Phase 6 설계 4.6)
    // [표본 자동 찍기] 요청이 가는 동안에도 잠급니다. 그 사이 빼기는 서버가 409 로 거절했습니다(재수정 1차 V11UI-03)
    const locked = analysisRunning() || isBusy('edit') || frozenBy() !== '' || isBusy('regions') || regionDraining
      || isBusy('suggest');
    setDisabled($('exclude-button'), !canExclude || locked, ['object-table']);
    setDisabled($('include-button'), !canInclude || locked, ['object-table']);
    syncMarkPick(locked);
    syncNoticeActions();
    const parts = [];
    if (result) {
      if ((state.info && state.info.status === 'stale') || settingsWaiting()) {
        parts.push(STATUS_TEXT.stale);
      }
      parts.push('물체 ' + result.rows.length + '개');
      if (state.selection.size) {
        parts.push('고른 물체 ' + state.selection.size + '개');
      }
    }
    $('table-count').textContent = parts.join(' · ');
    syncBoxButton();
    fitTableTools(false);
  }

  // -- 표 도구 줄 맞추기(Phase 10 재수정 2차, 독립 재확인 V2-01 남음) ------------------------------------------------
  // [표시로 고르기] 묶음은 표 도구 줄을 넓힙니다. 넓이가 단추 수의 자릿수('△ 9'·'△ 999')와 개수 글('물체 9999개 · 고른
  // 물체 5개')에 따라 달라서, 창 폭 띠로 줄이는 규칙(app.css 760~1519 px)만으로는 자릿수가 커지면 어떤 창 폭에서 줄이 한 줄
  // 늘었습니다(표가 그만큼 낮아짐). 띠를 하나씩 메우지 않고, 그리기 전에 실제로 잽니다: 지금 줄 높이가 묶음을 숨긴 예전
  // 화면보다 높으면 TOOLS_FIT_STEPS 의 단계를 하나씩 더하고, 예전 높이가 되면 멈춥니다(app.css '재어서 한 단계씩' 설명).
  // 3단계(개수를 눈에서 숨김)의 단추는 기호만이라 폭이 자릿수와 상관없이 일정합니다. 다만 좁은 창(700~731 px)에서 개수 글이
  // 길면('다시 분석 필요 · 물체 800개 · 고른 물체 800개') 3단계로도 [되살리기]가 꺾여 줄이 늘었습니다(재수정 3차, 독립 재확인
  // R2 의 V2-01 남은 경우). 4단계는 묶음을 정의 단추 줄 오른쪽 끝, 곧 예전 화면에서 정의 머리글이 쓰던 자리로 올리고(자리가
  // 남아 수를 다시 보임), 5단계는 그 묶음의 수를 다시 숨깁니다. 5단계 묶음은 머리글보다 좁고 나머지 덩어리는 예전 오른쪽
  // 묶음과 폭이 같아, 어느 자릿수·창 폭·개수 글에서도 줄이 늘지 않습니다(app.css '재어서 한 단계씩' 설명.
  // tests/integration/test_app_mark_fit_e2e.py 가 680~1700 px 와 긴 개수 글 열 가지로 훑음).
  // 재는 일은 표 도구 줄만 잠깐 바꿨다 되돌리는 것이라 그리기 전에 끝나 화면에는 보이지 않고, 행이 1만 개여도 1 ms 안팎
  // 입니다(표 본문은 다시 배치하지 않음). 창 폭·글이 그대로면 다시 재지 않습니다(toolsFitKey).
  const TOOLS_FIT_STEPS = ['is-mark-compact', 'is-mark-headless', 'is-mark-tight', 'is-mark-lift', 'is-mark-lift-tight'];
  let toolsFitKey = null;

  /** 표 도구 줄의 높이(CSS px) */
  function toolsHeight(tools) {
    return tools.getBoundingClientRect().height;
  }

  /** 묶음을 숨기고 줄이기 규칙을 모두 뗀 예전 화면의 표 도구 줄 높이. 묶음은 hidden 대신 흐름에서만 빼서(position:
      absolute, app.css '.is-fit-probe') 단추에 있던 초점을 잃지 않게 합니다. 재고 나면 되돌립니다. */
  function toolsHeightWithout(tools) {
    const saved = tools.className;
    tools.className = 'table-tools is-fit-probe';
    const height = toolsHeight(tools);
    tools.className = saved;
    return height;
  }

  /** 표 도구 줄을 맞춥니다(위 설명). force 가 참이면 창 폭·글이 그대로여도 다시 잽니다(글꼴을 다 받았을 때). */
  function fitTableTools(force) {
    const group = $('mark-pick');
    const tools = group.closest('.table-tools');
    if (group.hidden) {
      tools.classList.remove(...TOOLS_FIT_STEPS);
      toolsFitKey = null;
      return;
    }
    const key = [tools.clientWidth, window.innerWidth, tools.textContent].join('\n');
    if (!force && key === toolsFitKey) {
      return;
    }
    toolsFitKey = key;
    tools.classList.remove(...TOOLS_FIT_STEPS);
    const limit = toolsHeightWithout(tools) + 0.5;
    for (const step of TOOLS_FIT_STEPS) {
      if (toolsHeight(tools) <= limit) {
        return;
      }
      tools.classList.add(step);
    }
  }

  // -- 표시로 고르기(Phase 10 P10-4) -------------------------------------------------------
  // 개체 표 위 단추 둘('△ 모양 다름 n', '싸 싸라기 의심 n'): 그 표시가 붙고 아직 빼지 않은 물체를 고릅니다(지금 고른 것을
  // 바꿈). 빼기는 쓰는 사람이 [빼기]로 합니다(자동으로 빼지 않음). 개수 n 이 0 이면 누를 수 없고, 잠금은 [빼기]와 같습니다
  // (분석·편집·영역 요청 중, 내보내는 동안. 고른 뒤 할 일이 [빼기]라 그것이 잠긴 동안에는 고르지도 않게 합니다).
  // 표시는 엔진이 종자 레시피에서만 셉니다(plantimg/pipeline.py 의 OBJECT_MARK_RECIPES). 그 레시피의 결과에만 단추를 둡니다.

  /** 이 결과가 뺄 물체 후보 표시를 세는 레시피의 것인지. 엔진은 표시(OBJECT_MARK_RECIPES)와 SG 값(SG_RECIPES)을 같은
      레시피('종자')에서만 셉니다(tests/unit/test_app_mark_pick.py 가 둘이 같은지 봄). 그래서 결과의 sg_measured 로 가립니다.
      SG 값이 없는 예전 결과라도 표시가 붙은 물체가 있으면 단추를 둡니다. */
  function markRecipeResult(result) {
    if (!result || !result.rows.length) {
      return false;
    }
    return result.sg_measured === true
      || result.rows.some((row) => MARK_PICKS.some((item) => (row.flags || []).indexOf(item.flag) >= 0));
  }

  /** 그 표시가 붙고 아직 빼지 않은 물체 번호(표 순서) */
  function markedLabels(flag) {
    if (!state.result) {
      return [];
    }
    const out = [];
    for (const label of state.order) {
      const row = state.rowByLabel.get(label);
      if (row && !row.user_excluded && (row.flags || []).indexOf(flag) >= 0) {
        out.push(label);
      }
    }
    return out;
  }

  /** 단추 둘의 글·이름·설명·잠금을 지금 결과와 뺀 물체에 맞춥니다. locked 는 [빼기]의 잠금과 같은 값입니다. */
  function syncMarkPick(locked) {
    const box = $('mark-pick');
    const shown = markRecipeResult(state.result);
    for (const item of MARK_PICKS) {
      const button = $(item.button);
      const name = FLAG_TEXT[item.flag];
      const labels = shown ? markedLabels(item.flag) : [];
      const n = labels.length;
      // 다른 표시가 먼저라 번호 옆 글자가 이 기호가 아닌 물체 수(서버 rows[].mark, 재수정 V2-V2-02)
      const other = labels.filter((label) => (state.rowByLabel.get(label) || {}).mark !== item.glyph).length;
      const key = n + '|' + other + '|' + name;
      if (button.dataset.key !== key) {
        button.dataset.key = key;
        button.replaceChildren(
          el('span', {class: 'mark-pick-glyph', 'aria-hidden': 'true'}, item.glyph),
          el('span', {class: 'mark-pick-name'}, name),
          el('span', {class: 'mark-pick-count'}, String(n)));
        button.setAttribute('aria-label', TEXT.markPickName(name, n));
        button.title = !n ? TEXT.markPickTitleNone(item.glyph)
          : other ? TEXT.markPickTitleMixed(name, item.glyph, item.meaning, n, other)
            : TEXT.markPickTitle(item.glyph, item.meaning, n);
      }
      setDisabled(button, !shown || n === 0 || locked, ['object-table']);
    }
    box.hidden = !shown;
    // 묶음이 보이는 동안만 표 도구 줄을 조금 줄입니다(app.css '.has-mark-pick', 재수정 V2-V2-01)
    box.closest('.table-tools').classList.toggle('has-mark-pick', shown);
  }

  /** [표시로 고르기]: 그 표시가 붙고 아직 빼지 않은 물체를 고릅니다(지금 고른 것을 바꿈). 표의 커서는 그 가운데 표 순서로
      맨 앞 줄로 옮기고 보이게 굴립니다. 초점은 단추에 남습니다(Tab 한 번이면 [빼기]). */
  function selectMarked(flag) {
    const item = MARK_PICKS.find((pick) => pick.flag === flag);
    if (!item || $(item.button).disabled) {
      return;
    }
    const labels = markedLabels(flag);
    if (!labels.length) {
      return;
    }
    applySelection(new Set(labels), {cursor: labels[0], anchor: labels[0], reveal: true});
    announce(TEXT.markPicked(FLAG_TEXT[flag], labels.length));
  }

  // -- 사각형 고르기(Phase 10 P10-5) -------------------------------------------------------
  // 사진에서 Shift+끌기, 또는 [사각형 고르기]를 켠 동안 그냥 끌기로 사각형을 그리면 그 안에 경계 상자가 다 든 물체를
  // 지금 고른 것에 더합니다(viewer.js 가 그리고 고르며, 결과는 onViewerSelect → selectBoxed). 켜기·끄기는 여기서만
  // 합니다. 자·표본 찍기·영역 그리기와는 함께 켜지지 않습니다(사진을 누르는 뜻이 서로 다름).

  /** [사각형 고르기]를 누를 수 있는지: 사진을 보고 있고 결과에 물체가 있으며 지금 사진을 분석하는 중이 아닐 때. */
  function canBoxSelect() {
    const info = state.info;
    return Boolean(viewer && info && info.loaded && !state.loadingId && state.result && state.result.rows.length
      && !analysisRunning());
  }

  /** 단추의 누름 표시와 잠금을 상태에 맞춥니다. 누를 수 없게 되면(사진·결과가 없어짐, 분석 시작) 켜져 있던 것을 끕니다. */
  function syncBoxButton() {
    const can = canBoxSelect();
    if (!can && state.boxSelect) {
      leaveBox(true);
      return;
    }
    const button = $('box-select-button');
    button.disabled = !can;
    button.setAttribute('aria-pressed', state.boxSelect ? 'true' : 'false');
  }

  function toggleBox() {
    if (state.boxSelect) {
      leaveBox(false);
    } else {
      enterBox();
    }
  }

  function enterBox() {
    if (state.boxSelect || !canBoxSelect()) {
      return;
    }
    leaveRuler();
    leavePick(false);
    leaveDraw();
    state.boxSelect = true;
    viewerCall('setMode', 'box');
    syncBoxButton();
    announce(TEXT.boxOn);
  }

  /** 사각형 고르기를 끕니다. quiet 이면(다른 방식을 켜거나 사진·결과가 바뀜) 알리지 않습니다. 고른 것은 그대로 둡니다. */
  function leaveBox(quiet) {
    if (!state.boxSelect) {
      return;
    }
    state.boxSelect = false;
    if (!state.ruler.active && !state.samplePick.active && !state.draw.active) {
      viewerCall('setMode', 'pan');
    }
    syncBoxButton();
    if (!quiet) {
      announce(TEXT.boxOff);
    }
  }

  /** 물체가 0개일 때의 글. 수동 임계값으로 분석했으면 방법이 아니라 값을 낮추라고 권합니다(검증 U-04).
      찾은 조각이 모두 최소 면적보다 작아 지워졌으면(counts.specks_removed) 그 수를 적고 최소 면적을 낮추라고
      권합니다(검증 D-10). 수동 임계값이면 임계값이 높아 낟알이 조각난 것일 수도 있으므로 두 가지를 함께 권합니다.
      프로그램이 뺀 물체(테두리에 닿음 등)가 있으면 0개인 까닭이 최소 면적만은 아니므로 앞의 글을 그대로 씁니다. */
  function noObjectsText() {
    const result = state.result;
    const manual = Boolean(result && result.settings && result.settings.method === 'manual');
    const counts = (result && result.counts) || {};
    const summary = (result && result.summary) || {};
    if (counts.specks_removed > 0 && !(summary.auto_excluded > 0)) {
      return TEXT.noObjectsFound + ' 최소 면적보다 작아 지운 조각이 ' + counts.specks_removed + '개 있습니다. '
        + (manual ? TEXT.lowerMinAreaOrValue : TEXT.lowerMinArea);
    }
    return manual ? TEXT.noObjectsManual : TEXT.noObjects;
  }

  /** 표 자리의 글(계획 2.2), 흐리게 두기, 정의 고르기 */
  function updateTableChrome() {
    const result = state.result;
    const info = state.info;
    let text = '';
    if (state.currentId && !state.loadingId && info && info.loaded) {
      if (!result) {
        text = analysisRunning() ? '' : frozenBy() === 'batch' ? TEXT.batchTableWait : TEXT.needAnalysis;
      } else if (result.rows.length === 0) {
        text = noObjectsText();
      }
    }
    const message = $('table-message');
    message.textContent = text;
    message.hidden = text === '';
    $('object-table').hidden = !result || result.rows.length === 0;
    // 분석 중이거나 다시 분석해야 하는 결과는 흐리게 둡니다. 아직 보내지 않은 설정이 있을 때도 같습니다(검증 R1-01).
    const dimmed = Boolean(result) && (analysisRunning() || (info && info.status === 'stale') || settingsWaiting());
    $('table-scroll').classList.toggle('is-dimmed', dimmed);
    viewerCall('setOptions', {dimmed: dimmed});
    for (const item of $('definition-control').querySelectorAll('.seg')) {
      item.disabled = !result;
    }
    renderDefinitionNote();
    updateTableTools();
  }

  // ---------------------------------------------------------------------------
  // 화면 전체와 도구 막대의 버튼(계획 2.1·2.2)
  // ---------------------------------------------------------------------------

  function renderAll() {
    renderView();
    renderRecipeList();
    syncCategoryOverlay();
    renderFileList();
    renderScale();
    renderSettings();
    renderSummary();
    syncBatchPhotoError();   // 모두 분석에서 실패한 사진이면 그 까닭을 오류 칸에(Phase 7, DESIGN_P7 6.5)
    renderNotices();
    renderSelected();
    renderParts();           // 부분 영역 칸(Phase 6)
    renderExport();
    renderBatch();           // 모두 분석 칸(Phase 7)
    updateTableChrome();
    updateActions();
    restoreFocus();
  }

  function renderView() {
    const body = document.body;
    const has = state.images.length > 0;
    body.dataset.view = has ? 'photo' : 'empty';
    body.dataset.image = state.currentId || '';
    body.dataset.status = state.info ? state.info.status : '';
    body.dataset.version = String(state.version || 0);
    body.dataset.analyzing = analysisRunning() ? 'true' : 'false';
    const shown = Boolean(state.info && state.info.loaded);
    const message = $('stage-message');
    let text = '';
    if (has && !state.currentId) {
      // 목록에 읽지 못한 파일만 있으면 고를 사진이 없습니다. 다시 열라고 알립니다(검증 U-10).
      // 방금 고른 사진을 읽지 못했으면 그렇다고 적고 할 일을 붙입니다(Phase 8 P8-09. 까닭은 오른쪽 칸의 오류 글에 있습니다)
      text = noOpenablePhoto() ? TEXT.noOpenable
        : (failedPickId() ? TEXT.photoUnreadable + ' ' + TEXT.photoUnreadableNext : TEXT.pickPhoto);
    } else if (shown && !viewer) {
      text = TEXT.noViewer;
    }
    message.textContent = text;
    message.hidden = text === '';
    $('scale-section').hidden = !shown;
    $('settings-section').hidden = !shown;
    $('summary-section').hidden = !(shown && state.result);
    $('selected-section').hidden = !(shown && state.result);
    $('scale-chip').hidden = !shown;
    const noViewer = !viewer || !shown;
    for (const id of ['zoom-fit-button', 'zoom-actual-button', 'zoom-out-button', 'zoom-in-button',
                      'show-outlines-button', 'show-numbers-button', 'show-excluded-button']) {
      $(id).disabled = noViewer;
    }
    if (noViewer) {
      $('zoom-readout').textContent = '';
    }
    syncBoxButton();
  }

  /** 지금 사진 없이, 방금 고른 사진을 읽지 못했을 때 그 사진 번호(읽기 오류 글이 가리키는 목록의 사진). 아니면 null.
      지금 사진 상태(state.currentId)는 바꾸지 않고 화면 표시에만 씁니다(Phase 8 P8-09). */
  function failedPickId() {
    if (state.currentId || state.loadingId) {
      return null;
    }
    const err = state.errors.find((item) => item.source === 'load' && item.imageId && imageBrief(item.imageId));
    return err ? err.imageId : null;
  }

  /** 목록에 사진이 있지만 모두 읽지 못한 파일일 때 참입니다. */
  function noOpenablePhoto() {
    return state.images.length > 0 && state.images.every((img) => img.status === 'failed');
  }

  /** 채운 버튼을 정해 붙입니다(updateActions·renderBatch 가 부릅니다). 붙이는 곳은 여기 한 곳이고, 후보 가운데 하나에만
      붙습니다. 후보는 HTML 의 네 단추와, 모두 분석 확인 상자가 열린 동안 renderBatch 가 만들어 쥐는 [분석 시작]
      (batchBeginButton, 'batch-begin')입니다(Phase 8 P8-15, 사용자 확인 2026-12-21). */
  function applyPrimary() {
    const primary = primaryAction();
    const candidates = ['empty-open-files-button', 'open-files-button', 'analyze-button', 'export-button']
      .map((id) => [id, $(id)]).concat([['batch-begin', batchBeginButton]]);
    for (const [name, node] of candidates) {
      if (node) {
        node.classList.toggle('is-primary', name === primary);
      }
    }
  }

  /** 지금 할 일(채운 버튼). 계획 2.1 과 검증 U-10·R1-01 의 규칙에, Phase 8 P8-15 의 둘을 더했습니다. (1) 지금 사진을
      분석할 수 없는데(사진을 고르지 않았거나 읽지 못함) 내보낼 사진이 있으면 [내보내기]입니다. (2) 모두 분석 확인 상자가
      열린 동안에는 그 상자의 [분석 시작]('batch-begin')입니다. 도구 막대 [분석]·[내보내기]는 채우지 않습니다(사용자 확인
      2026-12-21. 그 전에는 채운 단추가 없었음). 분석할 사진이 없어 [닫기]만 있는 상자에서는 [분석 시작]이 없으므로 아래
      규칙 그대로입니다. 단추가 하는 일과 누를 수 있는지는 그대로입니다. */
  function primaryAction() {
    const info = state.info;
    const loaded = Boolean(info && info.loaded && !state.loadingId);
    const running = analysisRunning();
    const analyzed = loaded && info.status === 'analyzed' && Boolean(state.result);
    if (!state.images.length) {
      return 'empty-open-files-button';
    }
    if (state.batchPlan && !batchPlanEmpty(state.batchPlan.plan)) {
      return 'batch-begin';
    }
    if (noOpenablePhoto() && !state.currentId) {
      return 'open-files-button';
    }
    if (analyzed && !running && !settingsWaiting()) {
      return 'export-button';
    }
    if (!state.currentId && !state.loadingId && !running && frozenBy() === ''
        && state.images.some((img) => img.status === 'analyzed')) {
      return 'export-button';
    }
    return 'analyze-button';
  }

  /** 주 버튼(틸블루 채움)은 화면에 하나입니다: 사진이 없으면 [파일 열기], 분석 전·다시 분석 필요면 [분석],
      분석을 마쳤으면 [내보내기](계획 2.1, DESIGN 6장 '버튼'). 목록에 읽지 못한 파일만 있으면 사이드바의
      [파일 열기]입니다(검증 U-10). 아직 보내지 않은 설정이 있으면 다시 분석해야 하므로 [분석]입니다(검증 R1-01). */
  function updateActions() {
    const info = state.info;
    const loaded = Boolean(info && info.loaded && !state.loadingId);
    const running = analysisRunning();
    const exporting = frozenBy() !== '';      // 내보내는 중이거나 모두 분석하는 중(DESIGN_P7 6.6)
    applyPrimary();
    // 내보내는 동안에는 분석·되돌리기·다시 하기를 잠급니다(검증 P-03). 지금 사진을 분석하는 동안에는 내보내기를
    // 잠급니다(그 사진이 말없이 빠진 채 내보내지지 않게, 검증 U-03).
    // 영역 요청이 가는 동안에도 잠급니다. 분석이 옛 판 번호로 나가지 않게 합니다(Phase 6 설계 4.6, C-07)
    setDisabled($('analyze-button'), !loaded || running || isBusy('analyze-request') || exporting || isBusy('regions')
      || regionDraining || isBusy('suggest'), ['object-table']);
    setDisabled($('export-button'),
      exporting || running || !state.images.some((img) => img.status === 'analyzed'), ['reveal-button']);

    const history = state.history || {};
    const locked = !loaded || running || isBusy('edit') || exporting || isBusy('suggest');
    const undo = $('undo-button');
    const redo = $('redo-button');
    setDisabled(undo, locked || !history.can_undo, ['redo-button', 'object-table']);
    setDisabled(redo, locked || !history.can_redo, ['undo-button', 'object-table']);
    undo.title = history.can_undo && history.undo_text ? history.undo_text + ' 되돌리기' : '되돌리기';
    redo.title = history.can_redo && history.redo_text ? history.redo_text + ' 다시 하기' : '다시 하기';
    undo.setAttribute('aria-label', undo.title);
    redo.setAttribute('aria-label', redo.title);
    updateTableTools();
  }

  // -- 좁은 화면(1100 px 미만)에서 [설정]으로 여닫는 인스펙터 ------------------------------

  function isNarrow() {
    return window.matchMedia('(max-width: 1099.98px)').matches;
  }

  function setInspectorOpen(open) {
    document.body.classList.toggle('inspector-open', open);
    $('inspector-toggle').setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  function openInspectorForNotice() {
    if (isNarrow()) {
      setInspectorOpen(true);
    }
  }

  // ---------------------------------------------------------------------------
  // 축척(계획 7장, SPEC 10장)
  // ---------------------------------------------------------------------------

  function pendingScaleOf(info) {
    return info ? state.pendingScale.get(info.id) || null : null;
  }

  /** 화면에 보일 축척: 다시 분석을 기다리는 새 축척이 있으면 그것, 아니면 서버의 지금 축척 */
  function shownScale() {
    const pending = pendingScaleOf(state.info);
    return pending ? pending.scale : (state.info ? state.info.scale : null);
  }

  function shownScaleWarnings() {
    const pending = pendingScaleOf(state.info);
    if (pending) {
      return pending.warnings || [];
    }
    return state.info ? state.info.scale_warnings || [] : [];
  }

  function shownMinArea() {
    const pending = pendingScaleOf(state.info);
    if (pending && pending.min_area) {
      return pending.min_area;
    }
    return state.info ? state.info.min_area : null;
  }

  function fileDpiText(dpi) {
    if (Array.isArray(dpi)) {
      return dpi[0] === dpi[1] ? fmtDpiFile(dpi[0]) + ' dpi'
        : '가로 ' + fmtDpiFile(dpi[0]) + ' dpi · 세로 ' + fmtDpiFile(dpi[1]) + ' dpi';
    }
    return fmtDpiFile(dpi) + ' dpi';
  }

  /** 출처 줄의 글. 용지 축척은 서버의 글을 그대로 둡니다('A4 용지 가정(210 × 297 mm)': 괄호 안이 가정한 용지 크기라
      빼지 않습니다. Phase 9 갈래 S). 다른 축척은 shortSource 로 줄입니다. */
  function sourceText(scale) {
    return scale.method === 'paper' ? String(scale.source || '') : shortSource(scale.source);
  }

  /** 축척 출처의 짧은 글: 서버가 준 글에서 괄호 안의 덧붙임('파일(PNG pHYs 청크)'의 괄호)을 뺍니다. */
  function shortSource(source) {
    const text = String(source || '없음');
    const at = text.indexOf('(');
    return at > 0 ? text.slice(0, at).trim() : text;
  }

  function renderScale() {
    const info = state.info;
    const scale = shownScale();
    if (!info || !scale) {
      return;
    }
    const has = isNumber(scale.mm_per_px);
    const text = scaleText(scale);
    // 도구 막대: '축척 600 dpi · 0.04233 mm/px' 또는 '주의 축척 없음 · px 단위'
    const chip = $('scale-chip');
    chip.classList.toggle('is-caution', !has);
    $('scale-chip-label').textContent = has ? '축척' : '주의';
    $('scale-chip-value').textContent = text;
    chip.title = '축척을 확인하거나 바꿉니다.';

    $('scale-value').textContent = text;
    const waiting = Boolean(pendingScaleOf(info));
    // 출처는 '파일'처럼 짧게 적습니다. 파일 안의 어느 자리에서 읽었는지(PNG pHYs 청크 등)는 펼쳐 보는 칸에
    // 서버의 글 그대로 둡니다(검증 D-09).
    $('scale-source').textContent = '출처: ' + sourceText(scale)
      + (waiting ? ' · 다시 분석이 끝나면 쓰입니다.' : '');

    const file = scale.file || {};
    const hasFile = file.dpi !== null && file.dpi !== undefined;
    $('scale-file-line').textContent = hasFile
      ? '파일에 적힌 값: ' + fileDpiText(file.dpi)
      : '파일에 적힌 값: 없음';
    const fileNotes = [];
    if (hasFile && file.source) {
      fileNotes.push('읽은 곳: ' + file.source);
    }
    if (file.note) {
      fileNotes.push(file.note);
    }
    $('scale-file-note').textContent = fileNotes.join(' ');
    $('scale-file-box').hidden = !(hasFile || file.note);

    const resolutionError = $('scale-resolution-error');
    resolutionError.textContent = info.resolution_error || '';
    resolutionError.hidden = !info.resolution_error;

    const exif = file.exif_dpi;
    const hasExif = exif !== null && exif !== undefined;
    renderExifCandidate(info, hasExif && scale.from !== 'exif', hasExif ? fileDpiText(exif) : '',
      typeof file.exif_camera === 'string' ? file.exif_camera.trim() : '');

    const warnings = clear($('scale-warnings'));
    for (const w of shownScaleWarnings()) {
      warnings.append(warningNode(w));
    }

    const input = $('dpi-input');
    if (document.activeElement !== input || state.dpiSync) {
      // dpiSync: 방금 적용한 값은 칸에 초점이 있어도 서버가 받은 꼴로 맞춥니다(초점은 그대로 둡니다, 검증 U-05).
      input.value = has ? fmtDpi(scale.dpi) : '';
      state.dpiShown = input.value;
      state.dpiSync = false;
    }
    updateDpiApply();
    renderPaper(scale);
    // 누르면 스스로 잠기는 버튼들입니다([파일 값 쓰기]는 파일 값을 쓰는 동안, [축척 없이 쓰기(px)]는 축척이 없는 동안).
    // 초점을 가진 채 잠기면 dpi 칸으로 돌려줍니다(검증 U-05).
    setDisabled($('scale-file-button'), !hasFile || scale.from === 'file', ['dpi-input']);
    setDisabled($('scale-none-button'), !has, ['dpi-input']);
    $('scale-ruler-button').disabled = !viewer;
    const sameFolder = state.images.filter((img) => img.folder === info.folder).length;
    setDisabled($('scale-folder-button'), sameFolder < 2 || analysisRunning() || waiting, ['dpi-input']);

    const error = $('scale-error');
    if (state.scaleError) {
      error.textContent = state.scaleError.message + (state.scaleError.advice ? ' ' + state.scaleError.advice : '');
      error.hidden = false;
    } else {
      error.textContent = '';
      error.hidden = true;
    }
    renderRuler();
    if (frozenBy() !== '') {
      renderLocks();
    }
  }

  /** 'EXIF 후보 … [이 값 쓰기]' 줄(Phase 9b F1). 카메라 사진(서버의 file.exif_camera: EXIF에 제조사·모델과 촬영 정보가
      있음)이면 그 줄을 접는 칸(scale-exif-camera-box) 안으로 옮겨 뒤로 뺍니다. 접힌 줄에는 '카메라 값'을 적고, 펼치면 까닭과
      [이 값 쓰기]가 보입니다. 단추는 하나이고 하는 일은 같습니다. 카메라가 아니면 줄을 본디 자리(접는 칸 앞)에 둡니다.
      다른 사진으로 바뀌면 접는 칸을 닫습니다. show: 후보를 보일지(EXIF dpi 가 있고 지금 쓰고 있지 않음). */
  let exifFoldImage = null;        // 카메라 EXIF 후보 접는 칸을 마지막으로 그린 사진(바뀌면 닫음)

  function renderExifCandidate(info, show, dpiText, camera) {
    const row = $('scale-exif-box');
    const fold = $('scale-exif-camera-box');
    if (exifFoldImage !== info.id) {
      exifFoldImage = info.id;
      fold.open = false;
    }
    if (camera) {
      if (row.parentElement !== fold) {
        fold.append(row);
      }
      row.hidden = false;
      fold.hidden = !show;
    } else {
      if (row.parentElement === fold) {
        fold.before(row);
      }
      row.hidden = !show;
      fold.hidden = true;
      fold.open = false;
    }
    $('scale-exif-line').hidden = Boolean(camera);
    $('scale-exif-line').textContent = dpiText ? 'EXIF 후보: ' + dpiText : '';
    $('scale-exif-camera-line').textContent = camera && dpiText ? 'EXIF 후보: ' + dpiText + ' · 카메라 값' : '';
    $('scale-exif-camera-note').textContent = camera ? '카메라(' + camera + ')가 적은 dpi는 실제 크기와 관계없습니다.' : '';
  }

  function updateDpiApply() {
    const value = $('dpi-input').value.trim();
    setDisabled($('dpi-apply-button'), value === '' || value === state.dpiShown, ['dpi-input']);
  }

  /** 용지 칸(Phase 9 갈래 S): 지금 축척이 용지이면 그 크기, 아니면 A4(PAPER_DEFAULT_MM)를 채웁니다. 칸에 초점이 있으면
      쓰는 중인 글을 덮지 않습니다(dpi 칸과 같은 규칙). */
  function renderPaper(scale) {
    const width = $('paper-width-input');
    const height = $('paper-height-input');
    const paper = scale && scale.method === 'paper' && Array.isArray(scale.paper_mm) ? scale.paper_mm : PAPER_DEFAULT_MM;
    const focused = document.activeElement === width || document.activeElement === height;
    if (!focused || state.paperSync) {
      width.value = trimZeros(String(paper[0]));
      height.value = trimZeros(String(paper[1]));
      state.paperSync = false;
    }
    // 지금 축척이 용지이면 같은 값은 다시 보내지 않습니다. 용지가 아니면 채워 둔 A4 그대로도 적용할 수 있습니다
    state.paperShown = scale && scale.method === 'paper' && Array.isArray(scale.paper_mm)
      ? paperKey(trimZeros(String(scale.paper_mm[0])), trimZeros(String(scale.paper_mm[1]))) : '';
    updatePaperApply();
  }

  function paperKey(width, height) {
    return String(width).trim() + '×' + String(height).trim();
  }

  function updatePaperApply() {
    const width = $('paper-width-input').value.trim();
    const height = $('paper-height-input').value.trim();
    setDisabled($('paper-apply-button'), width === '' || height === '' || paperKey(width, height) === state.paperShown,
      ['paper-width-input']);
  }

  /** [적용](용지): PUT 축척 {method: 'paper', paper_mm: [가로, 세로]}. 숫자가 아닌 글은 그대로 보내 서버의 글로 거절합니다. */
  function applyPaper() {
    const width = parseNumber($('paper-width-input').value);
    const height = parseNumber($('paper-height-input').value);
    if (width === null || height === null) {
      return;
    }
    putScale({method: 'paper', paper_mm: [width, height]});
  }

  /** 축척 오류 글을 지웁니다(상황이 바뀌었을 때: 자를 다시 잼, 점을 찍음, dpi 를 고쳐 씀. 검증 D-02). */
  function clearScaleError() {
    if (state.scaleError) {
      setScaleError(null);
    }
  }

  /** 내보내는 동안에는 결과를 바꾸는 일을 받지 않습니다(검증 P-03). 막았으면 까닭을 알리고 true 를 돌려줍니다. */
  function exportLocked() {
    const why = frozenBy();
    if (!why) {
      return false;
    }
    // 모두 분석하는 중에도 같은 자리에서 막습니다(DESIGN_P7 6.6). 까닭에 맞는 글을 보입니다
    const text = why === 'batch' ? TEXT.batchBusy : TEXT.exportBusy;
    toast(text);
    announce(text);
    return true;
  }

  /** 바꾸는 조작을 막는 까닭: 'export'(내보내는 중) | 'batch'(모두 분석하는 중) | ''(막지 않음). 모두 분석은 이 화면이
      따라가는 중(바쁨 키 batch:)이거나, 서버가 알려 준 마지막 일괄이 아직 도는 중이면 막습니다(새로 고침·다른 탭, C-04). */
  function frozenBy() {
    if (isBusy('export')) {
      return 'export';
    }
    if (isBusy('batch:') || (state.batch && state.batch.status === 'running')) {
      return 'batch';
    }
    return '';
  }

  // 내보내는 동안 잠그는 칸(축척·분리 설정). 표의 빼기·되살리기와 도구 막대의 버튼은 따로 잠급니다.
  const EXPORT_LOCK_IDS = ['dpi-input', 'paper-width-input', 'paper-height-input', 'paper-apply-button',
                           'scale-ruler-button', 'scale-file-button', 'scale-none-button',
                           'scale-folder-button', 'scale-exif-button', 'manual-input', 'split-toggle', 'fill-toggle',
                           'edges-toggle', 'min-area-input', 'thin-input', 'settings-reset-button'];
  // 위 칸 말고 함께 잠그는 구획 버튼 묶음(임계값 방법, 까락·지경 제거 모양)
  const EXPORT_LOCK_GROUPS = ['method-control', 'thin-kernel-control'];

  /** 내보내는 동안 축척·분리 설정 칸을 잠그고, 끝나면 풉니다(다른 까닭으로 잠긴 칸은 그 까닭대로 둡니다). */
  function renderLocks() {
    const exporting = frozenBy() !== '';      // 내보내는 중이거나 모두 분석하는 중(DESIGN_P7 6.6)
    const nodes = EXPORT_LOCK_IDS.map($);
    for (const group of EXPORT_LOCK_GROUPS) {
      nodes.push(...Array.from($(group).querySelectorAll('.seg')));
    }
    for (const node of nodes) {
      if (exporting) {
        if (!node.disabled) {
          node.dataset.exportLock = 'true';
          setDisabled(node, true);
        }
      } else if (node.dataset.exportLock) {
        delete node.dataset.exportLock;
        node.disabled = false;
      }
    }
    if (!exporting && state.info) {
      renderScale();        // 풀린 뒤에는 저마다의 규칙(파일 값이 없으면 잠금 등)으로 다시 맞춥니다
    }
    // 레시피 목록·표본색 칸·레시피 저장은 저마다 내보내는 동안을 잠금 조건에 넣어 그립니다(Phase 5)
    renderRecipeList();
    if (state.info && state.info.settings) {
      renderRecipeMismatch();
      renderSamples();
      renderRecipeSave();
    }
    renderParts();           // 부분 영역 칸도 내보내는 동안을 잠금 조건에 넣어 그립니다(Phase 6)
  }

  function setScaleError(e) {
    state.scaleError = e ? {message: e.message, advice: e.advice || ''} : null;
    renderScale();
    if (e) {
      openInspectorForNotice();
      announce(e.message + ' ' + (e.advice || ''));
    }
  }

  /** 409 version_conflict: 답에 든 사진 상태를 받아들입니다(계획 4장). 서버의 글은 부른 쪽이 보입니다. */
  async function adoptConflict(e) {
    const st = e.body && e.body.state;
    if (st && st.id === state.currentId && adoptInfo(st)) {
      if (st.analyzed) {
        await loadResult(0);
      } else {
        dropResult();
      }
      renderAll();
    } else {
      await refreshCurrent();
    }
    refreshList();
  }

  async function scaleFailed(e) {
    if (e instanceof NetworkError) {
      return;
    }
    if (e instanceof ApiError) {
      if (e.code === 'version_conflict') {
        await adoptConflict(e);
      }
      setScaleError(e);
      return;
    }
    console.error(e);
    setScaleError({message: TEXT.fallbackMessage, advice: TEXT.fallbackAdvice});
  }

  /** PUT /api/images/<id>/scale. body: {method: 'dpi'|'points'|'paper'|'none', ...}. 분석한 사진이면 서버가 다시 분석하는
      작업(job_id)을 넣으므로 그 작업을 따라갑니다. 돌려주는 값: 서버가 받았으면 true */
  async function putScale(body) {
    const id = state.currentId;
    if (!id || !state.info || isBusy('scale') || exportLocked()) {
      return false;
    }
    setScaleError(null);
    busyBegin('scale');
    const jobBefore = state.analysisJobs.get(id);     // 요청을 보낼 때 따라가던 분석 작업(없으면 undefined. FUNC2-01)
    let answer = null;
    try {
      answer = await request('PUT', '/api/images/' + encodeURIComponent(id) + '/scale',
        Object.assign({base_version: state.version}, body));
    } catch (e) {
      await scaleFailed(e);
      return false;
    } finally {
      busyEnd('scale');
    }
    if (id !== state.currentId) {
      return true;
    }
    state.dpiSync = true;
    state.paperSync = true;       // 용지 칸도 서버가 받은 값으로 맞춥니다(Phase 9 갈래 S)
    state.version = Math.max(state.version, answer.version);
    state.history = answer.history || state.history;
    if (answer.job_id) {
      // thin: 새 축척으로 본 까락·지경 제거의 지우는 폭(엔진 값, SG 화면 단계 B 에서 더함)
      state.pendingScale.set(id, {scale: answer.scale, warnings: answer.warnings || [], min_area: answer.min_area,
                                  thin: answer.thin || null});
      // 축척 요청은 설정을 싣지 않습니다. 서버가 넣은 다시 분석 작업이 끝날 때, 그 앞에 분석 요청으로 이미 보낸 변경만
      // 지우고(마지막으로 보낸 번호와 같은 overlay), 아직 보내지 않은 변경은 남깁니다: 작업이 도는 동안 세기 칸에 친 값
      // (SG 화면 재수정 2차 RC-01)도, 축척을 바꾸기 앞에 [수동 값]만 골라 둔 것도 같습니다(RC2-01. 예전에는 요청을 보내는
      // 때의 overlay 번호를 주어, 앞에 고른 [수동 값]은 작업이 끝날 때 말없이 지워지고 도는 동안 고른 것만 남았습니다)
      // 이 응답을 기다리는 동안 다른 작업을 따라가기 시작했으면(축척 요청 뒤에 누른 모양 단추·토글의 분석 요청이 먼저
      // 답을 받음. 서버에서는 그 작업이 축척 작업을 밀어냄) 그 작업을 그대로 따라갑니다. 늦게 온 이 응답으로 옛 축척
      // 작업을 따라가면, 새 작업이 끝난 것을 받아 줄 곳이 없어 서버가 이미 쓴 변경이 '보내지 않은 설정'으로 남았습니다
      // (마지막 검증 FUNC2-01). 따라가던 작업이 그대로이거나 없을 때만 축척 작업을 따라갑니다
      const jobNow = state.analysisJobs.get(id);
      if (!jobNow || jobNow === jobBefore) {
        trackAnalysis(id, answer.job_id, sentGenOf(id));
      }
      renderAll();
    } else {
      state.pendingScale.delete(id);
      await refreshCurrent();
      await refreshList();
    }
    restoreFocus();
    return true;
  }

  function applyDpi() {
    const value = parseNumber($('dpi-input').value);
    if (value === null) {
      return;
    }
    putScale({method: 'dpi', dpi: value});
  }

  async function applyScaleToFolder() {
    const id = state.currentId;
    if (!id || !state.info || isBusy('scale') || exportLocked()) {
      return;
    }
    setScaleError(null);
    busyBegin('scale');
    let answer = null;
    try {
      answer = await request('POST', '/api/images/' + encodeURIComponent(id) + '/scale/apply-folder',
        {base_version: state.version});
    } catch (e) {
      await scaleFailed(e);
      return;
    } finally {
      busyEnd('scale');
    }
    let text = answer.applied > 0 ? '같은 폴더의 사진 ' + answer.applied + '장에 적용했습니다.'
      : '같은 폴더에 축척을 바꿀 사진이 없습니다.';
    if (answer.needs_reanalysis > 0) {
      text += ' 다시 분석해야 하는 사진은 ' + answer.needs_reanalysis + '장입니다.';
    }
    if (answer.paper_ratio > 0) {
      // 용지 축척(Phase 9 갈래 S): 비가 용지와 다른 사진에는 서버가 '주의'를 붙입니다(그 사진의 축척 칸에 보임)
      text += ' 사진의 비가 용지와 다른 ' + answer.paper_ratio + '장은 축척 칸에 주의가 보입니다.';
    }
    toast(text);
    announce(text);
    const skipped = answer.skipped || [];
    if (skipped.length) {
      setNote('scale-folder', {title: '축척을 적용하지 못한 사진 ' + skipped.length + '장', items: skippedItems(skipped),
                               unit: '장'});
    } else {
      clearNote('scale-folder');
    }
    await refreshList();
  }

  // -- 자로 정하기: 사진에서 두 점을 찍고 실제 길이(mm)를 넣습니다 ---------------------------

  function enterRuler() {
    const scale = shownScale();
    if (!viewer || !state.info || !scale) {
      return;
    }
    if (state.ruler.active) {
      leaveRuler();
      return;
    }
    leavePick(false);              // 표본 찍기와 함께 켜지지 않습니다(Phase 5)
    leaveDraw();                   // 영역 그리기와도 함께 켜지지 않습니다(Phase 6)
    leaveBox(true);                // 사각형 고르기와도 함께 켜지지 않습니다(Phase 10 P10-5)
    const points = Array.isArray(scale.points) && scale.points.length === 2 ? scale.points.map((p) => p.slice()) : [];
    state.ruler = {active: true, points: points};
    $('ruler-length-input').value = points.length === 2 && isNumber(scale.real_length_mm)
      ? String(scale.real_length_mm) : '';
    viewerCall('setMode', 'points');
    viewerCall('setPoints', points);
    clearScaleError();              // 앞서 난 축척 오류 글은 자를 새로 잴 때 지웁니다(검증 D-02)
    renderRuler();
    announce($('ruler-guide').textContent);
  }

  function leaveRuler() {
    if (!state.ruler.active) {
      return;
    }
    const inside = $('ruler-box').contains(document.activeElement);
    state.ruler = {active: false, points: []};
    viewerCall('setMode', state.draw.active ? 'points' : 'pan');
    viewerCall('setPoints', []);
    clearScaleError();
    renderRuler();
    if (inside) {
      // 자 칸이 닫히면 그 안에 있던 초점을 [자로 정하기]로 돌려줍니다(검증 U-05). 분석 중이면 끝난 뒤에 돌려줍니다.
      focusKeeper = {node: $('scale-ruler-button'), fallback: null};
      restoreFocus();
    }
  }

  /** viewer.js 의 onPoint: 점 찍기 방식에서 사진을 누른 자리(원본 픽셀 좌표) */
  function onViewerPoint(x, y) {
    if (state.draw.active) { addDraftPoint(x, y); return; }    // 영역 그리기(Phase 6 설계 6.3): 맨 앞에 둡니다
    if (state.samplePick.active) {
      addSamplePoint(x, y);        // 표본 찍기(Phase 5): 고른 범주에 표본을 더합니다
      return;
    }
    if (!state.ruler.active) {
      return;
    }
    if (state.ruler.points.length >= 2) {
      state.ruler.points = [[x, y]];        // 셋째로 누르면 처음부터 다시 찍습니다
    } else {
      state.ruler.points.push([x, y]);
    }
    viewerCall('setPoints', state.ruler.points);
    clearScaleError();
    renderRuler();
    announce($('ruler-guide').textContent);
    if (state.ruler.points.length === 2 && rulerDistance() > 0) {
      $('ruler-length-input').focus();
    }
  }

  /** 찍은 두 점 사이의 거리(원본 px). 두 점이 아니면 null */
  function rulerDistance() {
    const points = state.ruler.points;
    if (points.length !== 2) {
      return null;
    }
    return Math.hypot(points[1][0] - points[0][0], points[1][1] - points[0][1]);
  }

  function renderRuler() {
    const active = state.ruler.active;
    $('ruler-box').hidden = !active;
    $('scale-ruler-button').setAttribute('aria-pressed', active ? 'true' : 'false');
    if (!active) {
      return;
    }
    const points = state.ruler.points;
    const distance = rulerDistance();
    let guide = '사진에서 자의 첫 눈금을 눌러 주십시오.';
    if (points.length === 1) {
      guide = '둘째 눈금을 눌러 주십시오.';
    } else if (distance !== null && !(distance > 0)) {
      // 같은 자리를 두 번 찍었습니다. [적용]을 누르기 전에 바로 알립니다(계획 2.2 의 글, 검증 D-02).
      guide = TEXT.rulerSamePoint;
    } else if (distance !== null) {
      guide = '두 점 사이는 ' + trimZeros(distance.toFixed(1)) + ' px입니다. 실제 길이를 넣어 주십시오.'
        + ' 점을 다시 찍으려면 첫 눈금부터 다시 눌러 주십시오.';
    }
    $('ruler-guide').textContent = guide;
    setDisabled($('ruler-apply-button'),
      !(distance > 0) || $('ruler-length-input').value.trim() === '' || frozenBy() !== '', ['ruler-length-input']);
  }

  async function applyRuler() {
    // [적용]을 쓸 수 없는 때(두 점이 모자람, 두 점이 같은 자리, 길이가 비어 있음)에는 길이 칸에서 Enter 를 눌러도
    // 보내지 않습니다. 할 일은 안내 줄에 이미 적혀 있습니다(검증 R1-05).
    if (!(rulerDistance() > 0) || $('ruler-length-input').value.trim() === '') {
      return;
    }
    const ok = await putScale({method: 'points', points: state.ruler.points,
                               real_length_mm: parseNumber($('ruler-length-input').value)});
    if (ok) {
      leaveRuler();
    }
  }

  // ---------------------------------------------------------------------------
  // 표본색(Phase 5, DESIGN_P5 5.1·5.2): 범주마다 사진에서 대표 색을 찍습니다(스포이트).
  // 표본색 요청(POST /samples)은 분석 작업을 만들지 않습니다. 분석한 사진은 '다시 분석 필요'가 되고, [찍기 끝내기]나
  // [분석]을 누를 때 한 번 다시 분석합니다. 순서는 지금 판 번호(base_version)·409 흐름을 그대로 씁니다.
  // ---------------------------------------------------------------------------

  let sampleKeyShown = null;       // viewer 에 마지막으로 넘긴 표본 점(같으면 다시 넘기지 않음)
  let categoryKeyShown = null;     // viewer 에 마지막으로 넘긴 겹쳐 보기 그림·진하기

  /** 지금 사진의 표본색 범주 목록(기다리는 분석이 있으면 그 표본색). 표본색 레시피가 아니면 null */
  function shownSamples() {
    const settings = state.info && state.info.settings;
    if (!settings) {
      return null;
    }
    const list = settings.samples_pending || settings.samples;
    return Array.isArray(list) ? list : null;
  }

  /** 표본이 없는 범주. 배 면적비를 '직접 그리기'로 재는 사진은 '배' 범주가 비어도 됩니다(Phase 6 설계 3.7 의 2,
      서버 _missing_for 와 같은 규칙. 서버 목록이 없는 때(기다리는 표본)에도 같게 셉니다). */
  function missingCategories(samples) {
    const parts = state.info && state.info.parts;
    const skip = parts && parts.kind === 'embryo' && parts.source === 'draw' ? parts.category : null;
    return (samples || []).filter((c) => !(c.points || []).length && c.name !== skip).map((c) => c.name);
  }

  /** 범주 순서에서 name 다음부터 한 바퀴 돌며 표본이 없는 첫 범주(없으면 null) */
  function nextMissing(samples, name) {
    const names = samples.map((c) => c.name);
    const start = names.indexOf(name);
    for (let k = 1; k <= names.length; k += 1) {
      const c = samples[(start + k + names.length) % names.length];
      if (!(c.points || []).length) {
        return c.name;
      }
    }
    return null;
  }

  /** 고른 범주가 목록에 없으면 정합니다: 표본이 없는 첫 범주, 그런 범주가 없으면 배경이 아닌 첫 범주. */
  function ensurePickCategory(samples) {
    if (samples.some((c) => c.name === state.samplePick.category)) {
      return;
    }
    const empty = samples.find((c) => !(c.points || []).length);
    const plain = samples.find((c) => !c.background);
    state.samplePick.category = empty ? empty.name : (plain ? plain.name : (samples[0] ? samples[0].name : null));
  }

  /** 점들의 평균 색(칩에 보이는 범주 대표 색). 점이 없으면 null */
  function meanRgb(points) {
    if (!points || !points.length) {
      return null;
    }
    const sum = [0, 0, 0];
    for (const p of points) {
      for (let k = 0; k < 3; k += 1) {
        sum[k] += Number(p.rgb[k]) || 0;
      }
    }
    return sum.map((v) => Math.round(v / points.length));
  }

  /** 표본색 칸의 단추를 잠글 때: 분석 중, 내보내는 중, 레시피를 바꾸는 중 */
  function samplesLocked() {
    return analysisRunning() || isBusy('analyze-request') || frozenBy() !== '' || isBusy('recipe-change')
      || isBusy('regions') || regionDraining || Boolean(state.loadingId) || isBusy('suggest');
  }

  function setText(node, text) {
    if (node.textContent !== text) {
      node.textContent = text;         // 바뀔 때만 고칩니다(화면 읽기 프로그램이 같은 글을 되풀이해 읽지 않게)
    }
    node.hidden = text === '';
  }

  /** 사진의 레시피가 세션의 지금 레시피와 다를 때의 안내와 [지금 레시피로 다시 분석] */
  function renderRecipeMismatch() {
    const info = state.info;
    const settings = info && info.loaded ? info.settings : null;
    const photoId = settings ? (settings.recipe_pending || settings.recipe) : null;
    const differs = Boolean(photoId) && Boolean(state.recipeId) && photoId !== state.recipeId;
    $('samples-recipe-box').hidden = !differs;
    if (!differs) {
      return;
    }
    const photo = recipeById(photoId);
    const photoName = photo ? photo.name : (settings.recipe_name || photoId);
    const nowName = state.recipe ? state.recipe.name : '';
    setText($('samples-recipe-note'), info.analyzed ? TEXT.recipeAnalyzed(photoName, nowName)
      : TEXT.recipeOfPhoto(photoName, nowName));
    setDisabled($('recipe-reanalyze-button'), samplesLocked() || isBusy('samples'), ['samples-recipe-note']);
  }

  function renderSamples() {
    const info = state.info;
    const samples = info && info.loaded && isSamplesRecipe(photoRecipe()) ? shownSamples() : null;
    $('samples-box').hidden = !samples;
    if (!samples) {
      if (state.samplePick.active) {
        leavePick(false);
      }
      syncSamplePoints();
      return;
    }
    ensurePickCategory(samples);
    const pick = state.samplePick;
    const locked = samplesLocked();
    if (pick.active && (analysisRunning() || frozenBy() !== '')) {
      leavePick(false);
    }
    const missing = missingCategories(samples);
    const chosen = samples.find((c) => c.name === pick.category) || null;
    let guide = '';
    if (pick.active) {
      if (!missing.length) {
        guide = TEXT.samplesGuideMore(pick.category);
      } else {
        guide = chosen && chosen.background ? TEXT.samplesGuideBackground : TEXT.samplesGuideTurn(pick.category);
      }
    } else if (missing.length) {
      guide = TEXT.samplesGuideStart;
    } else if (!samples.some((c) => !c.background)) {
      guide = '';                    // 배경이 아닌 범주가 없으면 '모든 범주에 표본이 있습니다'라 하지 않습니다(V5N-01)
    } else {
      guide = info.analyzed ? TEXT.samplesGuideAnalyzed : TEXT.samplesGuideReady;
    }
    setText($('samples-guide'), guide);
    const button = $('sample-pick-button');
    button.setAttribute('aria-pressed', pick.active ? 'true' : 'false');
    button.textContent = pick.active ? TEXT.pickOn : TEXT.pickOff;
    setDisabled(button, !pick.active && (locked || !viewer), ['sample-category-list']);
    // [표본 자동 찍기](Phase 11 P11-D): '종자 형태(표본색)' 레시피의 사진에서만 보입니다
    const suggest = $('samples-suggest-button');
    const suggestShown = photoRecipe().id === SUGGEST_RECIPE_ID;
    if (!suggestShown) {
      keepFocus(suggest, ['sample-pick-button']);
    }
    suggest.hidden = !suggestShown;
    suggest.title = TEXT.suggestTitle;
    const suggestText = isBusy('suggest') ? TEXT.suggestBusy : TEXT.suggestButton;
    if (suggest.textContent !== suggestText) {
      suggest.textContent = suggestText;
    }
    setDisabled(suggest, pick.active || suggestLocked(), ['sample-pick-button']);
    // 이 사진에서 자동으로 찍은 점이 있으면 사진 위에서 확인하라고 알립니다(점을 사용자가 확인하게)
    const autoHere = samples.some((c) => (c.points || []).some((p) => p.origin === SAMPLE_ORIGIN_AUTO
      && p.image_id === state.currentId));
    setText($('samples-suggest-note'), autoHere && !pick.active ? TEXT.suggestCheck : '');

    // 범주 줄. 초점을 가진 단추는 다시 그린 뒤 같은 자리의 새 단추로 돌려줍니다.
    const list = $('sample-category-list');
    const active = document.activeElement;
    let focusAct = null;
    let focusCat = null;
    let focusIndex = null;
    if (active && list.contains(active) && active.dataset.act) {
      focusAct = active.dataset.act;
      focusCat = active.closest('.category-row').dataset.category;
      focusIndex = active.dataset.index || null;
    }
    clear(list);
    for (const cat of samples) {
      const selected = cat.name === pick.category;
      const points = cat.points || [];
      const row = el('div', {class: 'category-row' + (selected ? ' is-selected' : ''), dataset: {category: cat.name}},
        el('button', {type: 'button', class: 'category-pick', 'aria-pressed': selected ? 'true' : 'false',
                      dataset: {act: 'pick'}},
          colorChip(meanRgb(points)),
          el('span', {class: 'category-name', text: cat.name}),
          el('span', {class: 'category-count', text: TEXT.pointCount(points.length)})),
        // [이름 바꾸기]·[범주 지우기]는 이름 아래 한 묶음으로 둡니다(이름 길이와 상관없이 같은 꼴, Phase 8 P8-04)
        cat.background ? null : el('div', {class: 'category-actions'},
          el('button', {type: 'button', class: 'btn btn-quiet', dataset: {act: 'rename'},
                        'aria-label': cat.name + ' 이름 바꾸기', text: '이름 바꾸기'}),
          // 범주 지우기와 표본 지우기는 눈으로도 가를 수 있게 글을 다르게 둡니다(재수정 UI-06)
          el('button', {type: 'button', class: 'btn btn-quiet', dataset: {act: 'remove'},
                        'aria-label': cat.name + ' 범주 지우기', text: '범주 지우기'})),
        selected && points.length ? el('ul', {class: 'sample-points'}, points.map((p, k) => el('li',
          {class: 'sample-point'},
          colorChip(p.rgb),
          // 자동으로 찍은 점(Phase 11)은 색 글 아래 줄에 '자동 · 배경 1'처럼 적습니다(색이 아니라 글자로 가름). 한 줄에
          // 두면 좁은 인스펙터에서 색 글이 'B' 와 숫자 사이에서 꺾입니다. 손으로 찍은 점은 예전 모습 그대로입니다
          p.origin === SAMPLE_ORIGIN_AUTO
            ? el('span', {class: 'point-body'},
              el('span', {class: 'point-text', text: 'R ' + p.rgb[0] + ' · G ' + p.rgb[1] + ' · B ' + p.rgb[2]}),
              el('span', {class: 'point-origin', text: TEXT.pointAuto + (p.role ? ' · ' + p.role : '')}))
            : el('span', {class: 'point-text', text: 'R ' + p.rgb[0] + ' · G ' + p.rgb[1] + ' · B ' + p.rgb[2]}),
          el('button', {type: 'button', class: 'btn btn-quiet', dataset: {act: 'remove-point', index: String(k)},
                        'aria-label': TEXT.pointRemoveLabel(cat.name, k + 1),
                        title: (p.image ? "'" + p.image + "' " : '') + 'x ' + p.x + ', y ' + p.y, text: '표본 지우기'}))))
          : null);
      for (const node of row.querySelectorAll('button')) {
        node.disabled = locked && node.dataset.act !== 'pick';
      }
      list.append(row);
    }
    if (focusAct) {
      const selector = '.category-row[data-category="' + CSS.escape(focusCat) + '"] [data-act="' + focusAct + '"]'
        + (focusIndex !== null ? '[data-index="' + focusIndex + '"]' : '');
      const again = list.querySelector(selector) || list.querySelector('.category-row.is-selected .category-pick');
      if (again && !again.disabled) {
        again.focus();
      }
    }

    let missingText = missing.length ? TEXT.samplesMissing(missing) : '';
    if (!samples.some((c) => !c.background)) {
      missingText = (TEXT.samplesNoCategory + ' ' + missingText).trim();
    }
    if (missingText && info.analyzed && info.status === 'stale') {
      // 분석에 쓴 레시피와 지금 사진의 레시피가 다르면 레시피 때문이라고 적습니다(재수정 UI-05)
      const used = state.result && state.result.settings ? state.result.settings.recipe : null;
      const now = info.settings.recipe_pending || info.settings.recipe;
      missingText += ' ' + (used && now && used !== now ? TEXT.samplesMissingRecipeStale : TEXT.samplesMissingStale);
    }
    setText($('samples-missing'), pick.active ? '' : missingText);
    const settings = info.settings;
    $('samples-current-box').hidden = settings.samples_current !== false || Boolean(settings.samples_pending);
    setDisabled($('samples-use-current-button'), locked, ['sample-category-list']);
    setDisabled($('category-add-button'), locked, ['sample-category-list']);
    setDisabled($('category-add-apply'), locked, ['category-name-input']);
    setDisabled($('category-rename-apply'), locked, ['category-rename-input']);
    if (state.categoryEdit && !samples.some((c) => c.name === state.categoryEdit)) {
      closeCategoryBoxes();
    }
    setText($('samples-error'), state.samplesError || '');
    syncSamplePoints();
  }

  /** 사진 위 표본 점: 이 사진에서 찍은 점만 넘깁니다. 표본색 칸이 숨으면 지웁니다. */
  function syncSamplePoints() {
    const samples = $('samples-box').hidden ? null : shownSamples();
    const points = [];
    for (const cat of samples || []) {
      for (const p of cat.points || []) {
        const color = p.image_id === state.currentId && Array.isArray(p.rgb) ? colorFromRgb(p.rgb[0], p.rgb[1], p.rgb[2])
          : null;
        if (color) {
          points.push({x: p.x, y: p.y, color: color, active: cat.name === state.samplePick.category});
        }
      }
    }
    const key = JSON.stringify(points);
    if (key !== sampleKeyShown) {
      sampleKeyShown = key;
      viewerCall('setOptions', {samplePoints: points});
    }
  }

  /** POST /api/images/<id>/samples. 답의 판 번호·기록·설정을 받아들이고 칸을 다시 그립니다. 돌려주는 값: 답 또는 null */
  async function postSamples(body) {
    const id = state.currentId;
    if (!id || !state.info || isBusy('samples') || exportLocked()) {
      return null;
    }
    state.samplesError = null;
    clearNote('suggest');            // 손으로 표본을 찍으면 표본 자동 찍기 실패 알림을 거둡니다(Phase 11)
    busyBegin('samples');
    let answer = null;
    try {
      answer = await request('POST', '/api/images/' + encodeURIComponent(id) + '/samples',
        Object.assign({base_version: state.version}, body));
    } catch (e) {
      busyEnd('samples');
      if (e instanceof NetworkError) {
        return null;
      }
      if (e instanceof ApiError && e.code === 'version_conflict') {
        await adoptConflict(e);
      }
      if (id === state.currentId) {
        state.samplesError = e instanceof ApiError ? e.message + (e.advice ? ' ' + e.advice : '')
          : TEXT.fallbackMessage + ' ' + TEXT.fallbackAdvice;
        announce(state.samplesError);
        renderSamples();
      }
      if (!pickDraining) {
        deferredHistory = null;        // 실패한 뒤에는 미뤄 둔 되돌리기를 하지 않습니다
      }
      return null;
    }
    busyEnd('samples');
    if (id !== state.currentId) {
      return answer;
    }
    // 표본이 모자라 거절된 분석의 오류 글은 표본색을 바꾸면 지웁니다. 지금 모자란 범주는 표본색 칸이 알립니다(재수정 UI-04)
    dropSamplesErrors(id);
    state.version = Math.max(state.version, answer.version);
    state.history = answer.history || state.history;
    let statusChanged = false;
    if (state.info) {
      state.info.version = answer.version;
      state.info.history = answer.history || state.info.history;
      statusChanged = Boolean(answer.status) && answer.status !== state.info.status;
      state.info.status = answer.status || state.info.status;
      if (answer.settings) {
        state.info.settings = answer.settings;
      }
    }
    renderAll();
    if (statusChanged) {
      refreshList();
    }
    if (!pickDraining) {
      runDeferredHistory();
    }
    return answer;
  }

  // 분석 요청이 표본색 때문에 거절된 오류 code(서버 TEXT 의 samples_missing·no_category)
  const SAMPLES_ERROR_CODES = new Set(['samples_missing', 'no_category']);

  /** 그 사진의 '표본색 때문에 분석하지 않았습니다' 오류 글을 지웁니다(재수정 UI-04). */
  function dropSamplesErrors(id) {
    state.errors = state.errors.filter((item) => !(item.source === 'analyze' && item.imageId === id
      && SAMPLES_ERROR_CODES.has(item.code)));
  }

  // 찍기 모드에서 앞 표본의 답을 기다리는 동안 누른 자리(재수정 UI-09). 전에는 버리고 낭독용 글만 냈습니다.
  // 앞 답을 받아들인 뒤(판 번호·다음 빈 범주가 정해진 뒤) 누른 차례대로 하나씩 보냅니다. 사진을 옮기거나 찍기를
  // 끝내거나 요청이 실패하면 남은 자리는 버립니다. 새 순서 장치가 아니라 앞 요청이 끝난 뒤 다음을 보내는 것입니다.
  const PICK_QUEUE_MAX = 20;
  const pickQueue = [];
  let pickDraining = false;
  // 표본색 요청의 답을 기다리는 동안 누른 Ctrl+Z·Ctrl+Y(되돌리기 단추 포함): 답을 받은 뒤 한 번 합니다(재수정 UI-09).
  // 전에는 옛 판 번호로 바로 보내 409 와 빨간 오류 글이 났습니다.
  let deferredHistory = null;      // {kind: 'undo'|'redo', imageId}

  /** 사진을 누른 자리에 고른 범주의 표본을 더합니다. 앞 표본의 답을 기다리는 중이면 줄에 세워 두었다가 차례로 보냅니다. */
  async function addSamplePoint(x, y) {
    if (pickDraining) {
      if (pickQueue.length < PICK_QUEUE_MAX) {
        pickQueue.push({imageId: state.currentId, x: x, y: y});
        announce(TEXT.pickQueued(pickQueue.length));
      } else {
        announce(TEXT.pickBusy);
      }
      return;
    }
    if (isBusy('samples')) {
      announce(TEXT.pickBusy);       // 범주 더하기 등 다른 표본색 요청의 답을 기다리는 중
      return;
    }
    pickDraining = true;
    try {
      let next = {imageId: state.currentId, x: x, y: y};
      while (next) {
        if (next.imageId !== state.currentId || !state.samplePick.active || exportLocked()) {
          pickQueue.length = 0;
          break;
        }
        if (!(await addOnePoint(next.x, next.y))) {
          pickQueue.length = 0;      // 실패한 뒤의 자리는 보내지 않습니다(오류 글은 표본색 칸에 있음)
          deferredHistory = null;
          break;
        }
        next = pickQueue.shift() || null;
      }
    } finally {
      pickDraining = false;
      pickQueue.length = 0;
    }
    runDeferredHistory();
  }

  /** 표본 하나를 보냅니다. 그 범주가 비어 있었으면 다음 빈 범주로 옮깁니다(DESIGN_P5 5.2 의 4번). 돌려주는 값: 받아들여졌는지 */
  async function addOnePoint(x, y) {
    const samples = shownSamples();
    const name = state.samplePick.category;
    const cat = samples ? samples.find((c) => c.name === name) : null;
    if (!cat) {
      return false;
    }
    const wasEmpty = !(cat.points || []).length;
    const answer = await postSamples({action: 'add_point', category: name, x: x, y: y});
    if (!answer) {
      return false;
    }
    if (answer.point && Array.isArray(answer.point.rgb)) {
      announce(TEXT.pointAdded(answer.point.category, answer.point.rgb));
    }
    const now = shownSamples();
    if (wasEmpty && now && state.samplePick.active && state.samplePick.category === name) {
      const next = nextMissing(now, name);
      if (next) {
        state.samplePick.category = next;
      }
      renderSamples();
    }
    return true;
  }

  /** 표본색 요청을 기다리는 중이면 되돌리기·다시 하기를 미뤄 둡니다. 돌려주는 값: 미뤘는지 */
  function deferHistory(kind) {
    if (!pickDraining && !isBusy('samples') && !regionDraining && !isBusy('regions')) {
      return false;
    }
    deferredHistory = {kind: kind, imageId: state.currentId};
    announce(TEXT.historyDeferred);
    return true;
  }

  /** 미뤄 둔 되돌리기·다시 하기를 합니다(같은 사진을 보고 있고 표본색 요청이 끝났을 때만). */
  function runDeferredHistory() {
    const item = deferredHistory;
    if (!item || pickDraining || isBusy('samples') || regionDraining || isBusy('regions')) {
      return;
    }
    deferredHistory = null;
    if (item.imageId !== state.currentId) {
      return;
    }
    if (item.kind === 'undo') {
      undo();
    } else {
      redo();
    }
  }

  /** [표본 찍기]: 사진을 누르면 고른 범주에 표본이 더해지는 방식으로 바꿉니다. 자로 정하기와 함께 켜지지 않습니다. */
  function enterPick() {
    if (state.samplePick.active) {
      leavePick(true);
      return;
    }
    const samples = shownSamples();
    if (!viewer || !state.info || !samples || $('samples-box').hidden || samplesLocked() || exportLocked()) {
      return;
    }
    leaveRuler();
    leaveDraw();                     // 영역 그리기와 함께 켜지지 않습니다(Phase 6)
    leaveBox(true);                  // 사각형 고르기와도 함께 켜지지 않습니다(Phase 10 P10-5)
    state.samplePick.active = true;
    const empty = samples.find((c) => !(c.points || []).length);
    if (empty) {
      state.samplePick.category = empty.name;
    }
    viewerCall('setMode', 'points');
    renderSamples();
    announce(TEXT.pickStarted);
  }

  /** 찍기 모드를 끝냅니다. analyze 이면(찍기 끝내기 단추·Esc) 분석한 사진이 다시 분석할 상태이고 표본이 모자라지 않을 때
      한 번 다시 분석합니다. 다른 사진으로 옮길 때 등은 분석하지 않습니다. */
  function leavePick(analyze) {
    if (!state.samplePick.active) {
      return;
    }
    state.samplePick.active = false;
    if (!state.ruler.active && !state.draw.active) {
      viewerCall('setMode', 'pan');
    }
    const info = state.info;
    const samples = shownSamples();
    let started = false;
    if (analyze && info && info.loaded && info.analyzed && info.status === 'stale' && samples
        && !missingCategories(samples).length && samples.some((c) => !c.background) && !analysisRunning()
        && !isBusy('analyze-request')) {
      startAnalysis(state.currentId);
      started = true;
    }
    if (analyze) {
      announce(started ? TEXT.pickEndedAnalyze : TEXT.pickEnded);
    }
    renderSamples();
  }

  function closeCategoryBoxes() {
    state.categoryEdit = null;
    $('category-add-box').hidden = true;
    $('category-rename-box').hidden = true;
  }

  function openCategoryAdd() {
    if (samplesLocked() || exportLocked()) {
      return;
    }
    closeCategoryBoxes();
    $('category-add-box').hidden = false;
    $('category-name-input').value = '';
    $('category-name-input').focus();
  }

  async function applyCategoryAdd() {
    const name = $('category-name-input').value;
    const answer = await postSamples({action: 'add_category', name: name});
    if (answer) {
      const added = (shownSamples() || []).find((c) => c.name === name.trim());
      closeCategoryBoxes();
      if (added) {
        state.samplePick.category = added.name;
      }
      renderSamples();
      $('category-add-button').focus();
    }
  }

  function openCategoryRename(name) {
    closeCategoryBoxes();
    state.categoryEdit = name;
    $('category-rename-note').textContent = TEXT.renameNote(name);
    $('category-rename-box').hidden = false;
    $('category-rename-input').value = name;
    $('category-rename-input').focus();
    $('category-rename-input').select();
  }

  async function applyCategoryRename() {
    const from = state.categoryEdit;
    const name = $('category-rename-input').value;
    if (!from) {
      return;
    }
    const answer = await postSamples({action: 'rename_category', category: from, name: name});
    if (answer) {
      const renamed = (shownSamples() || []).find((c) => c.name === name.trim());
      if (renamed && state.samplePick.category === from) {
        state.samplePick.category = renamed.name;
      }
      closeCategoryBoxes();
      renderSamples();
    }
  }

  function onCategoryListClick(e) {
    const button = e.target.closest('button');
    const row = e.target.closest('.category-row');
    if (!button || !row || button.disabled) {
      return;
    }
    const name = row.dataset.category;
    const act = button.dataset.act;
    if (act === 'pick') {
      state.samplePick.category = name;
      renderSamples();
    } else if (act === 'rename') {
      openCategoryRename(name);
    } else if (act === 'remove') {
      postSamples({action: 'remove_category', category: name});
    } else if (act === 'remove-point') {
      postSamples({action: 'remove_point', category: name, index: Number(button.dataset.index)});
    }
  }

  /** 범주 고르기 단추에서 위·아래 화살표로 범주를 옮깁니다. */
  function onCategoryListKey(e) {
    if (!e.target.classList.contains('category-pick') || (e.key !== 'ArrowDown' && e.key !== 'ArrowUp')) {
      return;
    }
    const samples = shownSamples() || [];
    const names = samples.map((c) => c.name);
    const at = names.indexOf(state.samplePick.category);
    const next = e.key === 'ArrowDown' ? Math.min(names.length - 1, at + 1) : Math.max(0, at - 1);
    e.preventDefault();
    if (next >= 0 && names[next] !== undefined) {
      state.samplePick.category = names[next];
      renderSamples();
      const node = $('sample-category-list').querySelector('.category-row.is-selected .category-pick');
      if (node) {
        node.focus();
      }
    }
  }

  // -- 색 범주 겹쳐 보기(DESIGN_P5 5.4): 결과의 겹쳐 보기 그림을 받아 viewer 에 넘깁니다 ----------------------

  /** 지금 결과의 겹쳐 보기 그림 열쇠('사진 번호/분석 번호'). 색 범주가 없는 결과면 null */
  function categoryKey() {
    const r = state.result;
    return r && r.category_overlay && state.currentId ? state.currentId + '/' + r.category_overlay.analysis_id : null;
  }

  function dropCategoryImage() {
    if (state.categoryImage && state.categoryImage.bitmap && typeof state.categoryImage.bitmap.close === 'function') {
      viewerCall('setOptions', {categoryImage: null});
      categoryKeyShown = null;
      state.categoryImage.bitmap.close();
    }
    state.categoryImage = null;
  }

  /** 결과가 오면 겹쳐 보기 그림을 받습니다. 다 받았을 때 그 사진·그 분석이 그대로일 때만 씁니다(지난 답 버리기). */
  async function ensureCategoryImage() {
    const key = categoryKey();
    if (!key) {
      syncCategoryOverlay();
      return;
    }
    if ((state.categoryImage && state.categoryImage.key === key) || state.categoryLoading === key
        || state.categoryFailed === key) {
      syncCategoryOverlay();
      return;
    }
    dropCategoryImage();
    state.categoryLoading = key;
    syncCategoryOverlay();
    const id = state.currentId;
    const aid = state.result.category_overlay.analysis_id;
    let bitmap = null;
    try {
      const got = await request('GET', '/api/images/' + encodeURIComponent(id) + '/category-overlay?analysis='
        + encodeURIComponent(String(aid)), undefined, {binary: true});
      bitmap = await createImageBitmap(new Blob([got.data], {type: 'image/png'}));
    } catch (e) {
      if (state.categoryLoading === key) {
        state.categoryLoading = null;
      }
      if (categoryKey() === key && !(e instanceof NetworkError)) {
        state.categoryFailed = key;
        toast(TEXT.overlayFailed);
        announce(TEXT.overlayFailed);
      }
      syncCategoryOverlay();
      return;
    }
    if (state.categoryLoading === key) {
      state.categoryLoading = null;
    }
    if (categoryKey() !== key) {
      bitmap.close();
      return;
    }
    dropCategoryImage();
    state.categoryImage = {key: key, bitmap: bitmap};
    syncCategoryOverlay();
  }

  /** [색 범주] 단추·범례·진하기와 viewer 의 겹쳐 보기를 맞춥니다. */
  function syncCategoryOverlay() {
    const result = state.result;
    const key = categoryKey();
    const has = Boolean(key) && (result.categories || []).length > 0 && state.categoryFailed !== key;
    const shown = Boolean(state.info && state.info.loaded) && Boolean(viewer);
    const button = $('show-categories-button');
    button.hidden = !has;
    // [색 범주] 단추가 붙는 동안만 도구 줄의 글 단추 둘레를 줄입니다(재수정 UI-08, app.css .view-tools.has-categories)
    $('view-tools').classList.toggle('has-categories', has);
    button.setAttribute('aria-pressed', state.categoryShown ? 'true' : 'false');
    button.disabled = !shown;
    const on = has && shown && state.categoryShown;
    const legend = $('category-legend');
    legend.hidden = !on;
    if (on) {
      const items = clear($('legend-items'));
      for (const cat of result.categories) {
        if (!cat.background) {
          items.append(el('span', {class: 'legend-item'}, colorChip(cat.rgb), el('span', {text: cat.name})));
        }
      }
    }
    syncLegendSpace();
    $('category-alpha-readout').textContent = state.categoryAlpha + ' %';
    setDisabled($('category-alpha-down'), state.categoryAlpha <= 0, ['category-alpha-up']);
    setDisabled($('category-alpha-up'), state.categoryAlpha >= 100, ['category-alpha-down']);
    const image = on && state.categoryImage && state.categoryImage.key === key ? state.categoryImage.bitmap : null;
    const want = (image ? state.categoryImage.key : '') + '|' + state.categoryAlpha;
    if (want !== categoryKeyShown) {
      categoryKeyShown = want;
      viewerCall('setOptions', {categoryImage: image, categoryAlpha: state.categoryAlpha / 100});
    }
  }

  /** 범례 띠가 보이면 사진 보기의 높이를 띠 높이만큼 줄입니다(재수정 UI-03). 사진 보기 크기가 바뀌면 viewer 가
      맞춤 보기를 다시 셉니다(viewer.js onResize). 띠 높이가 바뀌면(창 폭, 범주 수) ResizeObserver 가 다시 부릅니다. */
  function syncLegendSpace() {
    const legend = $('category-legend');
    const height = legend.hidden ? 0 : Math.ceil(legend.getBoundingClientRect().height);
    // 크기만 style 로 넣습니다(높이. 위·아래 끝을 다 둔 절대 위치 상자에 높이를 주면 위 끝을 따릅니다)
    const want = height > 0 ? 'calc(100% - ' + height + 'px)' : '';
    const view = $('photo-view');
    if (view.style.height !== want) {
      view.style.height = want;
    }
  }

  function toggleCategories() {
    state.categoryShown = !state.categoryShown;
    syncCategoryOverlay();
  }

  function stepCategoryAlpha(direction) {
    state.categoryAlpha = Math.max(0, Math.min(100, state.categoryAlpha + 10 * direction));
    syncCategoryOverlay();
    announce('색 범주 진하기 ' + state.categoryAlpha + ' %');
  }

  // -- 레시피로 저장(DESIGN_P5 3.7): 지금 레시피와 이 사진의 표본색을 '내 레시피' 폴더에 씁니다 -------------------

  /** [레시피로 저장] 칸의 설명: 세션의 지금 레시피를 바탕으로 저장하고, 이 사진의 레시피가 다르면 이 사진의 설정은
      담지 않는다고 적습니다(서버 save_recipe 와 같은 규칙, 재수정 UI-10). */
  function recipeSaveNote() {
    const now = state.recipe;
    if (!now) {
      return '';
    }
    let text = TEXT.recipeSaveBase(now.name);
    // /api/state 의 recipe 에는 kind 가 없고 목록(recipes[])의 항목에만 있습니다. 목록 항목으로 가립니다(재확인 N2)
    if (isSamplesRecipe(recipeById(state.recipeId) || now)) {
      text += ' ' + TEXT.recipeSaveSamples;
    }
    const settings = state.info && state.info.loaded ? state.info.settings : null;
    const photoId = settings ? settings.recipe : null;
    if (photoId && photoId === state.recipeId) {
      text += ' ' + TEXT.recipeSavePhoto;
    } else if (photoId) {
      const photo = recipeById(photoId);
      text += ' ' + TEXT.recipeSaveOther(photo ? photo.name : (settings.recipe_name || photoId));
    }
    return text;
  }

  function renderRecipeSave() {
    const can = Boolean(state.myRecipesDir) && Boolean(state.info && state.info.loaded);
    $('recipe-save-button').hidden = !can;
    if (!can) {
      $('recipe-save-box').hidden = true;
      state.saveOverwrite = null;
    }
    $('recipe-overwrite-box').hidden = !state.saveOverwrite;
    setText($('recipe-save-note'), recipeSaveNote());
    const busy = isBusy('recipe-save') || frozenBy() !== '' || isBusy('regions') || regionDraining;
    setDisabled($('recipe-save-button'), busy, ['recipe-save-name']);
    setDisabled($('recipe-save-apply'), busy, ['recipe-save-name']);
    setDisabled($('recipe-overwrite-button'), busy, ['recipe-save-name']);
  }

  function openRecipeSave() {
    if (exportLocked()) {
      return;
    }
    const box = $('recipe-save-box');
    if (!box.hidden) {
      closeRecipeSave();
      return;
    }
    box.hidden = false;
    state.saveOverwrite = null;
    setText($('recipe-save-error'), '');
    renderRecipeSave();
    $('recipe-save-name').focus();
  }

  function closeRecipeSave() {
    $('recipe-save-box').hidden = true;
    state.saveOverwrite = null;
    setText($('recipe-save-error'), '');
    renderRecipeSave();
  }

  async function saveRecipe(overwrite) {
    const name = overwrite && state.saveOverwrite ? state.saveOverwrite : $('recipe-save-name').value;
    if (isBusy('recipe-save') || exportLocked()) {
      return;
    }
    setText($('recipe-save-error'), '');
    busyBegin('recipe-save');
    renderRecipeSave();
    let answer = null;
    try {
      answer = await request('POST', '/api/recipes', {name: name, overwrite: Boolean(overwrite),
                                                      image_id: state.currentId});
    } catch (e) {
      busyEnd('recipe-save');
      if (e instanceof ApiError && e.code === 'recipe_exists' && !overwrite) {
        state.saveOverwrite = name;
        renderRecipeSave();
        announce($('recipe-overwrite-text').textContent);
        $('recipe-overwrite-button').focus();
        return;
      }
      state.saveOverwrite = null;
      const text = e instanceof ApiError ? e.message + (e.advice ? ' ' + e.advice : '') : e.message;
      setText($('recipe-save-error'), text);
      announce(text);
      renderRecipeSave();
      return;
    }
    busyEnd('recipe-save');
    if (Array.isArray(answer.recipes)) {
      state.recipes = answer.recipes;
    }
    const saved = answer.saved || {name: name};
    const text = answer.overwritten ? TEXT.recipeOverwritten(saved.name) : TEXT.recipeSaved(saved.name);
    $('recipe-save-name').value = '';
    closeRecipeSave();
    renderRecipeList();
    toast(text);
    announce(text);
    $('recipe-save-button').focus();
  }

  // ---------------------------------------------------------------------------
  // 물체 분리 설정(계획 4·5장). 분석한 사진은 바꾸면 바로 다시 분석하고, 분석 전에는 기억만 해 둡니다.
  // ---------------------------------------------------------------------------

  /** 화면에 보일 설정: 서버의 지금 값 위에 아직 서버 상태가 되지 않은 값(overlay)을 덮습니다.
      [기본값 쓰기]를 누른 뒤(overlay.reset)의 바탕은 서버가 reset_settings 에서 시작하는 값과 같아야 합니다. 서버는
      레시피 파일의 settings 에서 시작하고(session.py 의 _parse_settings), 거기에 없는 키는 엔진 기본값이므로, 엔진
      기본값(recipe.defaults) 위에 레시피 파일의 값(recipe.settings)을 덮습니다. 예전에는 엔진 기본값만 보여, 레시피
      파일에 설정이 적혀 있으면 분석 전 사진에서 [기본값 쓰기] 뒤의 토글과 까락·지경 제거 칸이 서버가 쓸 값과 달랐습니다
      (합치기 검증 재수정 SEAM-U1, 2026-12-10. 지금 기본 레시피는 settings 가 비어 있어 보이는 값이 그대로입니다). */
  function shownSettings() {
    const info = state.info;
    const overlay = state.overlay.get(info.id) || null;
    const recipe = photoRecipe();      // 사진의 레시피(Phase 5). 표본색 레시피의 방법은 'samples'(서버가 정함)
    const base = overlay && overlay.reset
      ? {method: isSamplesRecipe(recipe) ? 'samples' : recipe.default_method, value: null,
         resolved: Object.assign({}, recipe.defaults || {}, recipe.settings || {})}
      : info.settings;
    return {
      overlay: overlay,
      method: overlay && overlay.method !== undefined ? overlay.method : base.method,
      value: overlay && overlay.value !== undefined ? overlay.value : base.value,
      resolved: Object.assign({}, base.resolved || {}, overlay ? overlay.settings : {}),
    };
  }

  function minAreaKey(minArea) {
    return minArea && minArea.unit === 'mm2' ? 'min_area_mm2' : 'min_area_px';
  }

  // -- 까락·지경 제거(SG 화면 단계 B, 사용자 결정 2026-12-10 '원형으로', 추천 5) ------------------------------
  // 세기 N(정수, 0이면 끔)과 요소 모양(원형 'disk' · 정사각형 'rect'). 엔진은 폭이 2N + 1 px 보다 가는 부분을 지웁니다.

  function thinLimits() {
    // 사진의 레시피(photoRecipe 와 같은 규칙, Phase 5). 이 함수는 state 만 읽습니다(시험이 이 함수만 떼어 돌립니다)
    const settings = state.info && state.info.settings;
    const id = settings ? (settings.recipe_pending || settings.recipe) : null;
    const recipe = (id && (state.recipes || []).find((r) => r.id === id)) || state.recipe;
    return (recipe && recipe.thin_limits) || THIN_LIMITS_DEFAULT;
  }

  /** 까락·지경 제거 칸을 보일지: 종자 레시피(recipe.sg)이고 서버 설정에 그 열쇠가 있을 때입니다. 이름이 종자의
      까락·지경이라 잎·줄기 단면 레시피에는 보이지 않습니다(헷갈리지 않게). */
  function thinShown() {
    const recipe = photoRecipe();
    return Boolean(recipe.sg) && (recipe.setting_keys || []).indexOf('thin_iterations') >= 0;
  }

  /** 세기 칸의 글 → {value} | {empty: true} | {error: true}. 0부터 max 까지의 정수만 받습니다(서버·엔진과 같은 규칙).
      parseInt 로 읽지 않습니다: '4.5'·'4a'·'1e1'·'-1'·'+4' 는 모두 틀린 값입니다. 화면은 숫자 4 를 보내므로 서버는
      JSON 정수로 받습니다. */
  function parseThin(text) {
    const trimmed = String(text).trim();
    if (trimmed === '') {
      return {empty: true};
    }
    const limits = thinLimits();
    if (!/^[0-9]+$/.test(trimmed)) {
      return {error: true};
    }
    const value = Number(trimmed);
    return value >= limits.min && value <= limits.max ? {value: value} : {error: true};
  }

  /** 세기 N 일 때 지우는 폭 {px, mm}. 서버가 보낸 엔진 값(사진 정보·축척 답의 thin)이 같은 세기의 것이면 그 값을
      쓰고, 아직 서버에 보내지 않은 세기(분석 전에 고친 값, 0.5초를 기다리는 값)이면 엔진과 같은 식으로 셉니다:
      2N + 1 px, 축척이 있으면 (2N + 1) × mm/px(plantimg/pipeline.py 의 _conditions). 같은 축척이면 두 값은 같습니다. */
  function thinWidth(n) {
    if (!(n >= 1)) {
      return null;
    }
    const pending = pendingScaleOf(state.info);
    const served = pending ? pending.thin : (state.info ? state.info.thin : null);
    if (served && served.iterations === n && isNumber(served.removed_width_px)) {
      return {px: served.removed_width_px, mm: isNumber(served.removed_width_mm) ? served.removed_width_mm : null};
    }
    const scale = shownScale();
    return {px: 2 * n + 1, mm: scale && isNumber(scale.mm_per_px) ? (2 * n + 1) * scale.mm_per_px : null};
  }

  /** 세기 안내의 첫 줄. 0 이면 끈다는 글, 1 이상이면 지우는 폭(축척이 있으면 mm 와 px, 없으면 px) */
  function thinHelpText(n) {
    const width = thinWidth(n);
    if (!width) {
      return TEXT.thinOff;
    }
    const text = isNumber(width.mm) ? width.mm.toFixed(2) + ' mm(' + width.px + ' px)' : width.px + ' px';
    return '폭 ' + text + '보다 가는 부분을 지웁니다.';
  }

  /** 세기 칸 아래의 오류 글을 보이거나 지웁니다(칸에는 aria-invalid). */
  function setThinError(on) {
    const error = $('thin-error');
    const text = on ? TEXT.thinBadMessage + ' ' + thinLimits().min + '부터 ' + thinLimits().max
      + '까지의 정수를 넣어 주십시오.' : '';
    if (error.textContent !== text) {
      error.textContent = text;
    }
    error.hidden = !on;
    $('thin-input').setAttribute('aria-invalid', on ? 'true' : 'false');
  }

  function renderThin(shown) {
    const box = $('thin-box');
    box.hidden = !thinShown();
    if (box.hidden) {
      return;
    }
    const limits = thinLimits();
    const n = isNumber(shown.resolved.thin_iterations) ? shown.resolved.thin_iterations : limits.min;
    const kernel = shown.resolved.thin_kernel || limits.default_kernel;
    const input = $('thin-input');
    if (document.activeElement !== input) {
      input.value = String(n);
      setThinError(false);
    }
    setSegmented($('thin-kernel-control'), kernel);
    const help = $('thin-help');
    const text = thinHelpText(n);
    if (help.textContent !== text) {
      help.textContent = text;
    }
    $('thin-resolution').hidden = !(n >= 1);
    // 세기 0(끔)이면 '켜면 …'으로 적습니다. 꺼져 있는데 '지웁니다'만 보이면 앞 줄 '0이면 끕니다.'와 맞지 않았습니다
    // (SG 화면 재수정 UX-07). 세기 1 이상의 글은 index.html 의 글과 같습니다.
    const rectNote = $('thin-rect-note');
    const rectText = n >= 1 ? TEXT.thinRect : TEXT.thinRectOff;
    if (rectNote.textContent !== rectText) {
      rectNote.textContent = rectText;
    }
    rectNote.hidden = kernel !== 'rect';
    $('thin-scope').textContent = n >= 1 ? TEXT.thinScopeOn : TEXT.thinScopeOff;
    // 지금 분석에서 지운 것(결과의 thin: 엔진 counts 의 thin_removed_px·thin_removed_pieces). 지운 것이 없으면 숨깁니다.
    const done = state.result && state.result.thin ? state.result.thin : {};
    const parts = [];
    if (done.removed_px > 0) {
      parts.push('까락·지경 제거로 지운 픽셀 ' + done.removed_px + '개');
    }
    if (done.removed_pieces > 0) {
      // 통째로 지워진 조각에는 최소 면적보다 작은 티끌도 들어갑니다(세기 1 이상이면 '최소 면적보다 작아 지운 조각' 줄 대신
      // 여기에 셈). 지우는 폭보다 가는 낟알도 들어갈 수 있어, 무엇인지 단정하지 않고 어떤 조각인지만 적습니다(SG 화면 재수정
      // UX-05, 2차 RC-02. 예전 글 '사라진 조각 M개', '통째로 지워진 작은 조각 M개(티끌·가는 선)').
      parts.push(TEXT.thinPieces(done.removed_pieces));
    }
    const removed = $('thin-removed');
    removed.textContent = parts.join(' · ');
    removed.hidden = parts.length === 0;
  }

  /** 세기 칸에 글을 쓸 때: 맞는 값이면 0.5초 뒤 다시 분석하고(분석 전 사진은 기억만), 틀린 값이면 칸 아래에 알리고
      보내지 않습니다(기다리던 세기 변경도 버립니다). 빈칸은 최소 면적 칸처럼 값을 넣을 때까지 기다립니다. */
  function onThinInput(e) {
    const parsed = parseThin(e.currentTarget.value);
    setThinError(Boolean(parsed.error));
    if (parsed.value === undefined) {
      dropPendingSetting('thin_iterations');
      renderSettings();
      return;
    }
    changeSetting({settings: {thin_iterations: parsed.value}}, {wait: true});
  }

  /** 모양 고르기: 토글처럼 바로 다시 분석합니다. 세기 0(끔)이어도 그렇게 합니다. 결과 값은 같지만 분석 조건에 모양이
      남으므로(내보낸 '분석 조건'의 '까락·지경 제거 요소 모양'), 화면에 보인 모양과 기록이 어긋나지 않게 합니다.
      라벨이 같으므로 뺀 물체는 그대로 남습니다(계획 4장). */
  function onThinKernel(value) {
    changeSetting({settings: {thin_kernel: value}});
  }

  function renderSettings() {
    const info = state.info;
    if (!info || !info.settings) {
      return;
    }
    const shown = shownSettings();
    // 표본색 레시피(Phase 5)는 임계값 방법·수동 값·지금 임계값을 쓰지 않으므로 숨깁니다(DESIGN_P5 5.1)
    const bySamples = isSamplesRecipe(photoRecipe());
    $('method-head').hidden = bySamples;
    $('method-control').hidden = bySamples;
    $('threshold-row').hidden = bySamples;
    setSegmented($('method-control'), shown.method);
    $('manual-row').hidden = bySamples || shown.method !== 'manual';
    $('manual-help').hidden = bySamples || shown.method !== 'manual';
    const threshold = state.result && state.result.threshold ? state.result.threshold.value : null;
    const manual = $('manual-input');
    const noValue = shown.value === null || shown.value === undefined;
    // 수동 값을 아직 넣지 않았으면 지금 분석의 임계값을 칸에 미리 채워 둡니다(검증 U-04). 채운 값은 보낸 값이
    // 아닙니다. Enter 를 누르거나 값을 고치거나 [분석]을 누를 때 그 값으로 분석합니다.
    state.manualDraft = shown.method === 'manual' && noValue && isNumber(threshold) ? fmt(threshold, 2) : null;
    if (document.activeElement !== manual) {
      manual.value = noValue ? (state.manualDraft || '') : String(shown.value);
    }
    // 수동 값을 골랐지만 보낼 값이 아직 없을 때: 무엇을 하면 분석되는지 한 줄로 알립니다(검증 U-04·R1-01).
    let hint = '';
    if (shown.method === 'manual' && noValue) {
      if (manual.value.trim() === '') {
        hint = info.analyzed ? TEXT.manualEmpty : TEXT.manualEmptyNew;
      } else if (info.analyzed) {
        hint = TEXT.manualEnter;
      }
    }
    const pending = $('manual-pending');
    if (pending.textContent !== hint) {
      pending.textContent = hint;        // 글이 바뀔 때만 고칩니다(화면 읽기 프로그램이 같은 글을 되풀이해 읽지 않게)
    }
    pending.hidden = hint === '' || bySamples;
    $('threshold-value').textContent = fmt(threshold, 2);

    for (const toggle of [$('split-toggle'), $('fill-toggle'), $('edges-toggle')]) {
      const on = Boolean(shown.resolved[toggle.dataset.key]);
      toggle.setAttribute('aria-checked', on ? 'true' : 'false');
      $(toggle.id.replace('-toggle', '-state')).textContent = on ? '켬' : '끔';
    }

    const minArea = shownMinArea();
    const key = minAreaKey(minArea);
    const overlay = shown.overlay;
    const given = (info.settings.given || {});
    let text = '';
    let note = '';
    if (overlay && overlay.settings && key in overlay.settings) {
      const v = overlay.settings[key];
      text = v === null || v === undefined ? '' : String(v);
    } else if (minArea && isNumber(minArea.value) && !(overlay && overlay.reset)) {
      // 사용자가 넣은 값은 그대로, 기본값(0.0896055… mm²)은 유효 숫자 셋으로 줄여 보입니다.
      text = key in given && given[key] !== null ? String(minArea.value)
        : (minArea.unit === 'mm2' ? String(Number(minArea.value.toPrecision(3))) : String(minArea.value));
      note = minArea.source || '';
      if (minArea.unit === 'mm2' && isNumber(minArea.px_equivalent)) {
        note += (note ? ' · ' : '') + '이 사진에서 ' + trimZeros(minArea.px_equivalent.toFixed(1)) + ' px';
      }
    }
    const input = $('min-area-input');
    if (document.activeElement !== input) {
      input.value = text;
    }
    input.dataset.key = key;
    $('min-area-unit').textContent = minArea && minArea.unit === 'mm2' ? 'mm²' : 'px';
    // 세기 칸의 빈 단위 자리를 최소 면적 단위와 같은 폭으로 둡니다(두 칸의 오른쪽 끝을 맞춤, app.css. SG 화면 재수정 2차 RC-03)
    $('thin-unit').dataset.match = $('min-area-unit').textContent;
    $('min-area-note').textContent = note;
    // 지금 분석에서 최소 면적보다 작아 지운 조각 수(검증 U-08). 값을 올리면 낟알도 여기에 들어갑니다.
    const counts = state.result && state.result.counts ? state.result.counts : {};
    const removed = $('min-area-removed');
    removed.textContent = counts.specks_removed > 0 ? '최소 면적보다 작아 지운 조각 ' + counts.specks_removed + '개' : '';
    removed.hidden = removed.textContent === '';
    renderThin(shown);
    renderRecipeMismatch();
    renderSamples();
    renderRecipeSave();
    if (frozenBy() !== '') {
      renderLocks();
    }
    renderBatch();           // 설정이 바뀌면 펼친 [모두 분석] 확인 상자를 닫습니다(DESIGN_P7 6.3 의 6)
  }

  /** 설정을 바꿉니다. change: {method, value, settings: {이름: 값}, reset}. options.wait 이면 0.5초 기다렸다가 보냅니다. */
  function changeSetting(change, options) {
    const id = state.currentId;
    const info = state.info;
    if (!id || !info || !info.loaded || exportLocked()) {
      return;
    }
    let overlay = state.overlay.get(id) || {settings: {}};
    if (change.reset) {
      // 표본색 레시피는 방법을 보내지 않습니다(서버가 'samples' 로 둡니다, DESIGN_P5 3.4)
      const recipe = photoRecipe();
      overlay = {reset: true, method: isSamplesRecipe(recipe) ? undefined : recipe.default_method, settings: {}};
    }
    if (change.method !== undefined) {
      overlay.method = change.method;
      if (change.method !== 'manual') {
        delete overlay.value;
      }
    }
    if (change.value !== undefined) {
      overlay.value = change.value;
    }
    if (change.settings) {
      Object.assign(overlay.settings, change.settings);
    }
    touchOverlay(overlay);
    state.overlay.set(id, overlay);
    renderSettings();
    if (!info.analyzed && !analysisRunning()) {
      return;                 // 분석 전: 기억만 하고 [분석]을 누를 때 보냅니다
    }
    const noManualValue = () => {
      const shown = shownSettings();
      return shown.method === 'manual' && (shown.value === null || shown.value === undefined);
    };
    if (noManualValue()) {
      // '수동 값'만 골랐을 때는 값을 정할 때까지 기다립니다. 칸에 채운 값은 지금 임계값을 자릿수만 줄인 것이라,
      // 고르기만 해도 다시 분석하면 값이 조금 바뀔 수 있습니다. 그 상태에서 다른 설정(분리, 최소 면적 등)을 바꾸면
      // 칸에 보이는 값을 보낼 값으로 삼아 함께 다시 분석합니다. 바꾼 설정을 삼키지 않습니다(검증 R1-01).
      const pickedOnly = change.method === 'manual' && !change.settings && !change.reset && change.value === undefined;
      if (!pickedOnly) {
        adoptManualDraft();
        renderSettings();
      }
      if (noManualValue()) {
        cancelDebounce('settings');
        renderWaiting();      // 표를 흐리게 하고 주 버튼을 [분석]으로 둡니다. 값을 넣을 때까지 기다립니다
        return;
      }
    }
    if (options && options.wait) {
      debounce('settings', NUMBER_WAIT_MS, () => startAnalysis(id), id);
      renderWaiting();
    } else {
      cancelDebounce('settings');
      startAnalysis(id);
    }
  }

  /** 수동 값 칸에 미리 채워 둔 값(또는 그 칸에 적혀 있는 값)을 보낼 값으로 삼습니다(검증 U-04). */
  function adoptManualDraft() {
    const id = state.currentId;
    if (!id || !state.info || !state.info.settings) {
      return;
    }
    const shown = shownSettings();
    if (shown.method !== 'manual' || (shown.value !== null && shown.value !== undefined)) {
      return;
    }
    const value = parseNumber($('manual-input').value);
    if (value === null) {
      return;
    }
    const overlay = state.overlay.get(id) || {settings: {}};
    overlay.value = value;
    touchOverlay(overlay);
    state.overlay.set(id, overlay);
  }

  /** 보낼 설정(overlay)이 바뀌었다고 적습니다(새 번호). 분석이 끝날 때 보낸 뒤에 바뀐 overlay 는 지우지 않습니다
      (trackAnalysis, SG 화면 재수정 V-FUNC-01). */
  function touchOverlay(overlay) {
    state.overlayGen += 1;
    overlay.gen = state.overlayGen;
  }

  /** 그 사진의 보낼 설정(overlay)의 지금 번호(없으면 0). startAnalysis 가 분석 요청에 실은 번호로 trackAnalysis 에 줍니다.
      작업이 끝났을 때 overlay 의 번호가 이와 같으면 그 작업으로 끝난 변경으로 보고 지우고, 다르면(그 뒤에 바뀜) 남깁니다. */
  function overlayGenOf(id) {
    const overlay = state.overlay.get(id);
    return overlay && overlay.gen ? overlay.gen : 0;
  }

  /** 그 사진에서 서버가 마지막으로 받은 분석 요청에 실려 있던 overlay 의 번호(보낸 적이 없으면 0). 화면이 설정을 싣지 않은
      작업(축척 바꾸기, 새로 고침 뒤 찾은 작업)을 따라가기 시작할 때 trackAnalysis 에 줍니다. 번호는 바꿀 때마다 새로 매겨
      (touchOverlay) 사진끼리도 겹치지 않으므로, overlay 의 번호가 이것과 같으면 '이미 보낸 변경', 다르면 '아직 보내지 않은
      변경'입니다. 보낸 변경은 그 작업이 끝날 때 지우고, 보내지 않은 변경은 축척을 바꾸기 앞에 생겼든 작업이 도는 동안
      생겼든 남깁니다(RC2-01). */
  function sentGenOf(id) {
    return state.sentGen.get(id) || 0;
  }

  /** 그 사진의 숫자 칸 변경이 0.5초를 기다리는 중인지(아직 보내지 않음). 기다리는 동안 다른 분석 작업(축척 바꾸기 등)이
      끝나도 그 변경은 지우지 않습니다. 곧 그 값으로 다시 분석합니다(SG 화면 재수정 2차 RC-01). */
  function numberWaiting(id) {
    const entry = timers.get('settings');
    return Boolean(entry) && entry.owner === id;
  }

  /** 아직 보내지 않은 설정 값 하나를 버립니다(숫자 칸을 비웠을 때). 그것 말고 기다리던 변경이 없으면 보내려던
      다시 분석도 그만둡니다. */
  function dropPendingSetting(key) {
    const id = state.currentId;
    const overlay = id ? state.overlay.get(id) : null;
    if (!overlay) {
      return;
    }
    delete overlay.settings[key];
    const rest = overlay.reset || overlay.method !== undefined || overlay.value !== undefined
      || Object.keys(overlay.settings).length > 0;
    if (!rest) {
      state.overlay.delete(id);
      cancelDebounce('settings');
    }
    renderWaiting();
  }

  /** 분석 요청의 본문: 바뀐 것만 보냅니다(서버가 지금 값 위에 덮어씁니다). */
  function analysisBody(id) {
    const overlay = state.overlay.get(id) || {settings: {}};
    const body = {base_version: state.version};
    if (overlay.method !== undefined) {
      body.method = overlay.method;
    }
    if (overlay.value !== undefined) {
      body.value = overlay.value;
    }
    if (overlay.settings && Object.keys(overlay.settings).length) {
      body.settings = overlay.settings;
    }
    if (overlay.reset) {
      body.reset_settings = true;
    }
    if (state.minAreaSuggestion === id) {
      body.min_area_suggestion = true;      // [제안 값으로 다시 분석](Phase 11 P11-E): 서버가 제안 값을 넣고 기록을 남깁니다
    }
    return body;
  }

  /** POST /api/images/<id>/analyze 를 보내고 작업을 따라갑니다. 지금 보는 사진에만 씁니다. */
  async function startAnalysis(id) {
    if (!id || id !== state.currentId || !state.info || !state.info.loaded || exportLocked()) {
      return;
    }
    if (isBusy('regions') || regionDraining) {
      analysisAfterRegions = id;     // 영역 요청이 끝난 뒤 시작합니다(옛 판 번호로 나가지 않게, Phase 6 설계 4.6)
      return;
    }
    leaveDraw();                     // 분석을 시작하면 영역 그리기를 끝냅니다(Phase 6 설계 6.3)
    leaveBox(true);                  // 사각형 고르기도 끕니다(다시 분석하면 물체 번호가 바뀜, Phase 10 P10-5)
    adoptManualDraft();
    cancelDebounce('settings');
    clearNote('suggest', true);      // 표본 자동 찍기 실패 알림은 다음 분석을 시작하면 거둡니다(Phase 11)
    clearError('analyze');
    clearError('export-unsent', true);      // 보내지 않은 설정 때문에 막혔던 내보내기의 글은 분석을 시작하면 지웁니다
    clearError('export-chain');
    const url = '/api/images/' + encodeURIComponent(id) + '/analyze';
    let answer = null;
    let sentGen = 0;          // 이 요청에 실은 overlay 의 번호(없으면 0). 분석이 끝날 때 견줍니다(V-FUNC-01)
    busyBegin('analyze-request');
    try {
      for (let attempt = 0; attempt < 2 && !answer; attempt += 1) {
        try {
          sentGen = overlayGenOf(id);
          answer = await request('POST', url, analysisBody(id));
        } catch (e) {
          // 그 사이에 판 번호가 바뀌었으면(앞 분석이 막 끝남 등) 서버 상태를 받아 한 번만 다시 보냅니다.
          const st = e instanceof ApiError && e.code === 'version_conflict' ? e.body.state : null;
          if (attempt === 0 && st && id === state.currentId && adoptInfo(st)) {
            continue;
          }
          if (id === state.currentId && state.info && state.info.analyzed) {
            state.overlay.delete(id);       // 받아들여지지 않은 값은 화면에서도 되돌립니다
          }
          reportError('analyze', e, {imageId: id});
          dropExportAfter(id, !(e instanceof NetworkError));
          if (e instanceof ApiError && e.code === 'version_conflict') {
            await refreshCurrent();
          }
          renderAll();
          return;
        }
      }
    } finally {
      state.minAreaSuggestion = null;       // 제안 값 요청은 한 번만 보냅니다(P11-E)
      busyEnd('analyze-request');
    }
    if (id === state.currentId) {
      state.version = Math.max(state.version, answer.version);
    }
    state.requestWarnings.set(id, answer.warnings || []);
    // 서버가 받은 요청에 실은 번호를 적어 둡니다(판 번호 충돌로 다시 보냈으면 받아들여진 둘째 요청의 번호). 받지 않은 요청의
    // 번호는 적지 않습니다. 축척 바꾸기처럼 설정을 싣지 않은 작업이 끝날 때 이 번호의 overlay 만 지웁니다(sentGenOf, RC2-01)
    state.sentGen.set(id, sentGen);
    trackAnalysis(id, answer.job_id, sentGen);
    renderAll();
  }

  /** 그 사진의 분석 뒤에 이어서 하려던 내보내기를 그만둡니다(검증 R1-02·R2-01). failed 이면 내보내지 않았다고
      알립니다(분석의 오류 글은 따로 보입니다). */
  function dropExportAfter(id, failed) {
    if (!state.exportAfter || state.exportAfter.id !== id) {
      return;
    }
    state.exportAfter = null;
    // '…끝나면 이어서 내보냅니다.'라던 잠깐 알림이 아직 보이면 바로 거둡니다. 내보내지 않는다는 글과 반대되는 글이
    // 함께 보이지 않게 합니다(검증 R2-03). 다른 알림은 건드리지 않습니다.
    hideToast([TEXT.exportAfterAnalysis, TEXT.exportAfterRunning]);
    if (failed) {
      setError('export-chain', {message: TEXT.exportChainMessage, advice: TEXT.exportChainAdvice}, {imageId: id});
    }
  }

  /** 밀려난(superseded) 작업을 따라가던 쪽이 사진 정보를 다시 받은 뒤에 봅니다: 서버에 그 사진의 기다리는 분석이 없고
      (pending_job 없음. 밀어낸 작업이 벌써 끝남) 화면도 그 사진의 다른 작업을 따라가고 있지 않은지(마지막 검증 FUNC2-01). */
  function nothingToFollow(id) {
    const info = state.info;
    return id === state.currentId && Boolean(info) && info.id === id && !info.pending_job
      && !state.analysisJobs.has(id);
  }

  /** 밀려난 작업을 따라가다 보니 밀어낸 작업이 벌써 끝나 있을 때의 정리입니다(다른 창이 넣은 분석이 이 화면이 알기 전에
      끝난 경우 등). 끝난 작업을 따라가던 쪽이 하는 정리(trackAnalysis 의 뒤쪽) 가운데, 밀어낸 작업이 어떻게 끝났는지
      몰라도 맞는 것만 합니다. 예전에는 아무것도 하지 않아, 서버가 이미 받아 분석까지 끝낸 변경이 화면에 '보내지 않은
      설정'으로 남았습니다(표가 흐리고 주 버튼이 [분석], 목록에 ↻, 내보내기가 막힘. 마지막 검증 FUNC2-01).
      - 서버가 이미 받은 변경(번호가 sentGenOf 와 같은 overlay)은 지웁니다. 화면은 방금 받은 서버의 설정을 보입니다.
        아직 보내지 않은 변경(번호가 다르거나 숫자 칸이 0.5초를 기다리는 중)은 남깁니다(RC2-01 과 같은 규칙). 한 번도
        분석하지 못한 사진이면 남깁니다(고른 설정을 다음 [분석]에 실어야 합니다. 오류로 끝난 작업의 정리와 같습니다).
      - 축척을 바꾸는 중이라는 표시와 분석 요청의 답에 온 주의는 거둡니다(그 요청의 일은 끝났습니다).
      - 분석이 끝나면 이어서 내보내기로 해 두었으면 이어서 내보냅니다. 보내지 않은 설정이 남았으면 startExport 가 막고
        알립니다.
      밀어낸 작업의 알림·오류 글은 그 작업을 따라가던 쪽(다른 창 등)이 보입니다. 여기서는 그 작업의 결과를 몰라 보이지
      않습니다. */
  async function settleSuperseded(id) {
    state.pendingScale.delete(id);
    state.requestWarnings.delete(id);
    const left = state.overlay.get(id);
    if (left && state.info.analyzed && (left.gen || 0) === sentGenOf(id) && !numberWaiting(id)) {
      state.overlay.delete(id);
    }
    await refreshList();
    renderAll();
    const after = state.exportAfter;
    if (after && after.id === id && !state.analysisJobs.has(id) && !isBusy('analyze-request')) {
      state.exportAfter = null;
      startExport(after.imageIds || undefined, after.definition || undefined);
    }
  }

  /** 분석 작업을 끝까지 따라가고, 끝나면 사진 정보와 결과를 다시 받습니다. sentGen 은 그 분석 요청에 실은 overlay 의
      번호입니다(startAnalysis 가 줌. 없으면 0). 끝났을 때 overlay 가 그 뒤에 또 바뀌었으면(분석이 도는 동안 숫자 칸에 새
      값을 쳐서 0.5초를 기다리는 중 등) 그 overlay 를 남겨, 기다리던 다시 분석이 새 값을 보내게 합니다. 예전에는 조건 없이
      지워서, 분석이 0.5초 안에 끝나면 새 값이 말없이 버려지고 설정 없는 분석이 한 번 더 나갔습니다(검증 V-FUNC-01).
      화면이 설정을 싣지 않은 작업(축척 바꾸기, 새로 고침 뒤 찾은 작업)은 그 사진에서 마지막으로 보낸 번호(sentGenOf)를
      받습니다. 이미 보낸 변경(그 번호의 overlay)은 작업이 끝나면 지우고, 아직 보내지 않은 변경은 작업 앞에 생겼든 도는
      동안 생겼든 남깁니다(RC2-01. 재수정 2차 RC-01 에서는 따라가기 시작할 때의 overlay 번호를 받아, 그 앞에 [수동 값]만
      골라 둔 것은 지우고 도는 동안 고른 것은 남겨 앞뒤가 맞지 않았습니다). 숫자 칸 변경이 아직 0.5초를 기다리는 중이면
      (numberWaiting) 번호가 같아도 남깁니다. 기다리는 변경은 늘 보낸 번호보다 새 번호라서 지금은 번호만 견주어도 결과가
      같지만, 보내지 않은 값을 지우지 않는다는 뜻을 한 번 더 지키려고 남겨 둡니다. 예전에는 이 두 곳이 번호 없이 불러 조건
      없이 지웠고, 축척을 바꾼 뒤 세기 칸에 친 값이 같은 꼴로 버려졌습니다(SG 화면 재수정 2차 RC-01). sentGen 이
      없으면(undefined) 예전처럼 지웁니다.
      작업이 끝났을 때는 받은 번호(sentGen)뿐 아니라 그때의 마지막으로 보낸 번호(sentGenOf)와 같은 overlay 도 지웁니다
      (재확인 RCK-01). 분석 요청과 축척 요청이 함께 가는 중에 서버는 분석 요청을 먼저 받고 화면은 축척 답을 먼저 받으면,
      축척 작업을 따라가기 시작할 때의 번호는 아직 옛 값입니다(분석 요청의 답이 와야 state.sentGen 이 바뀜). 그 뒤 분석
      작업이 밀린 것을 보고 refreshCurrent 가 같은 축척 작업을 새 번호로 한 번 더 따라가는데, 옛 번호를 받은 쪽이 먼저
      '끝남'을 받으면 예전에는 overlay 를 남겼고 늦은 쪽은 자리를 잃어 말없이 돌아가, 서버가 이미 받아 분석까지 끝낸
      변경이 '보내지 않은 설정'으로 남았습니다. 끝난 때의 번호로도 견주면 누가 먼저 받든 결과가 같습니다. 밀려난 작업의
      정리(settleSuperseded)와 같은 규칙입니다. 보내지 않은 변경의 번호는 어느 보낸 번호와도 같지 않으므로 여전히 남습니다.
      화면이 '끝남'을 받아 쓰는 작업은 그 번호를 실은 분석 요청의 작업이거나 그보다 뒤에 서버가 만든 작업입니다(그 요청이
      받아들여지려면 판 번호가 맞아야 하므로 그 앞에 끝난 작업의 사진 정보는 화면이 이미 알고, 더 옛 정보는 adoptInfo 가
      버립니다). docs/PHASE4_PLAN.md 23.14 */
  async function trackAnalysis(id, jobId, sentGen) {
    state.analysisJobs.set(id, jobId);
    updateTableChrome();
    updateActions();
    let job = null;
    try {
      job = await followJob(jobId, 'analyze:' + jobId);
    } catch (e) {
      if (state.analysisJobs.get(id) === jobId) {
        state.analysisJobs.delete(id);
        state.pendingScale.delete(id);
        reportError('analyze', e, {imageId: id});
        dropExportAfter(id, true);
        renderAll();
      }
      return;
    }
    if (state.analysisJobs.get(id) !== jobId) {
      return;                 // 화면이 이미 더 새 작업을 따라가고 있습니다
    }
    state.analysisJobs.delete(id);
    if (job.status === 'superseded') {
      // 더 새 분석이 이 작업을 밀어냈습니다. 사진 정보의 pending_job 으로 그 작업을 찾아 따라갑니다.
      // 밀어낸 작업이 벌써 끝나 따라갈 작업이 없으면(방금 받은 사진 정보에 pending_job 이 없고 화면도 다른 작업을
      // 따라가고 있지 않음) 여기서 정리합니다. 하지 않으면 서버가 이미 받은 변경이 '보내지 않은 설정'으로 남습니다(FUNC2-01)
      if (id === state.currentId && await refreshCurrent() && nothingToFollow(id)) {
        await settleSuperseded(id);
      }
      return;
    }
    state.pendingScale.delete(id);
    state.requestWarnings.delete(id);
    if (job.status === 'error') {
      const brief = imageBrief(id);
      if (brief && brief.status !== 'new' && brief.status !== 'ready') {
        state.overlay.delete(id);
      }
      setError('analyze', job.error || {}, {actions: rereadActions(job.error || {}), imageId: id});
      dropExportAfter(id, true);
      await refreshList();
      if (id === state.currentId) {
        await refreshCurrent();
      }
      return;
    }
    // 지울지는 따라가기 시작할 때 받은 번호뿐 아니라 끝난 지금의 '마지막으로 보낸 번호'(sentGenOf)로도 견줍니다(RCK-01).
    // 같은 작업을 둘이 따라가다 옛 번호를 받은 쪽이 먼저 '끝남'을 받아도, 그사이 서버가 받은 변경은 여기서 지웁니다
    // (늦은 쪽은 위의 '다른 작업을 따라가는 중' 줄에서 말없이 돌아가므로 여기가 아니면 지울 곳이 없습니다)
    const left = state.overlay.get(id);
    if (!left || ((sentGen === undefined || (left.gen || 0) === sentGen || (left.gen || 0) === sentGenOf(id))
                  && !numberWaiting(id))) {
      state.overlay.delete(id);
    }
    clearError('analyze');
    // 이 사진을 새로 읽었으니 '다시 분석해 주십시오'라던 알림은 분석이 끝나면 지웁니다(검증 R1-04).
    state.notes = state.notes.filter((item) => !(item.source === 'load' && item.imageId === id));
    const result = job.result || {};
    if (result.notice) {
      toast(result.notice);   // 테두리 물체가 다시 들어왔다는 알림 등(서버의 글)
      setNote('analysis', {imageId: id, message: result.notice});
    } else {
      clearNote('analysis', true);
    }
    await refreshList();
    if (id === state.currentId) {
      await refreshCurrent();
      // 화면 읽기 프로그램에 분석이 끝났음을 알립니다(검증 U-06). 진행 글만 읽히고 끝이 읽히지 않았습니다.
      if (state.result && !analysisRunning()) {
        const n = state.result.rows.length;
        announce((n > 0 ? '분석이 끝났습니다. 물체 ' + n + '개입니다.' : noObjectsText())
          + (result.notice ? ' ' + result.notice : ''));
      }
      if (state.focusTableAfterAnalysis) {
        state.focusTableAfterAnalysis = false;
        const active = document.activeElement;
        if (state.result && state.result.rows.length
            && (!active || active === document.body || active === $('analyze-button'))) {
          $('object-table').focus();
        }
      }
    }
    // 숫자를 고친 직후에 내보내기를 눌렀으면, 그 값으로 다시 분석한 지금 이어서 내보냅니다(검증 R1-02).
    const after = state.exportAfter;
    if (after && after.id === id && !state.analysisJobs.has(id)) {
      state.exportAfter = null;
      startExport(after.imageIds || undefined, after.definition || undefined);
    }
  }

  // ---------------------------------------------------------------------------
  // 인스펙터: 결과 요약, 고른 물체, 마지막 내보내기(계획 2.1)
  // ---------------------------------------------------------------------------

  function valueItem(name, value, unit) {
    return el('span', {class: 'value-item'},
      el('span', {class: 'value-name', text: name}),
      el('span', {class: 'value-value', text: value}),
      unit ? el('span', {class: 'value-unit', text: unit}) : null);
  }

  /** 결과 요약: 상자 없이 가운데 한 줄. 평균은 표에서 고른 정의의 값이고 이름에 정의를 밝힙니다. */
  function renderSummary() {
    const line = clear($('summary-line'));
    const result = state.result;
    if (!result) {
      renderCategorySummary();
      return;
    }
    const summary = result.summary || {};
    const means = summary.means || {};
    line.append(valueItem('개수', String(summary.n)));
    for (const role of ['length', 'width']) {
      const column = roleColumn(role);
      if (column) {
        line.append(valueItem('평균 ' + columnFullName(column), fmt(means[column.key], column.digits), column.unit));
      }
    }
    // 부분 영역(Phase 6): 표에 늘 보이는 부분 영역 열의 평균(내가 뺀 물체·빈칸은 넣지 않음, 설계 5.3)
    for (const column of partTableColumns()) {
      if (isNumber(means[column.key])) {
        line.append(valueItem('평균 ' + column.name, fmt(means[column.key], column.digits), column.unit));
      }
    }
    line.append(valueItem('프로그램이 뺀 물체', String(summary.auto_excluded || 0)));
    line.append(valueItem('내가 뺀 물체', String(summary.n_user_excluded || 0)));
    renderSgMeanNote();
    renderCategorySummary();
  }

  /** 범주 평균 비율 한 줄(Phase 5, DESIGN_P5 5.5). 범주가 있는 결과에서만 보입니다. */
  function renderCategorySummary() {
    const line = clear($('summary-category-line'));
    const result = state.result;
    const columns = result ? result.columns.filter((c) => c.source === 'color' && c.kind === 'percent') : [];
    const means = (result && result.summary && result.summary.means) || {};
    line.hidden = columns.length === 0;
    $('summary-category-note').hidden = columns.length === 0;
    if (!columns.length) {
      return;
    }
    line.append(el('span', {class: 'value-name', text: TEXT.summaryCategory}));
    for (const column of columns) {
      line.append(valueItem(column.category || column.name, fmt(means[column.key], column.digits), column.unit));
    }
  }

  /** SG 를 보는 동안, 남은 물체(내가 뺀 물체 밖) 가운데 SG 로 잴 수 없는 것이 있으면 요약 아래에 'SG로 잴 수 없는 물체
      N개는 SG 평균에서 뺐습니다.'를 보입니다. 개수와 SG 평균의 대상 수가 다른 까닭을 알리려는 것입니다(서버의 SG 평균은
      그 물체를 빼고 셉니다. SG 엔진 재수정 갈래가 내보낸 파일에 더한 'SG 열 요약 계산' 줄과 같은 뜻, SG 화면 재수정
      V-FUNC-02·UX-01). */
  function renderSgMeanNote() {
    const note = $('summary-sg-note');
    const result = state.result;
    let missing = 0;
    if (result && state.definition === SG_DEFINITION) {
      missing = result.rows.filter((row) => !row.user_excluded && sgUnmeasured(row)).length;
    }
    note.textContent = missing > 0 ? TEXT.sgMeanNote(missing) : '';
    note.hidden = missing === 0;
  }

  function selectedLabels() {
    return Array.from(state.selection).sort((a, b) => a - b);
  }

  /** 고른 물체 칸의 값 목록. 값이 없으면(NaN, API 의 null) 표 칸과 같이 '–'만 보이고 단위를 붙이지 않습니다('–mm'가
      되지 않게, SG 화면 재수정 V-FUNC-03). fullName 이면 이름에 정의를 밝힙니다('면적(SG)'. ImageJ 면적과 헷갈리지
      않게, UX-04). */
  function valueList(columns, row, fullName) {
    const list = el('dl', {class: 'value-list'});
    for (const column of columns) {
      const value = row.values[column.key];
      list.append(el('div', null,
        el('dt', {text: fullName ? columnFullName(column) : column.name, title: columnHelp(column)}),
        el('dd', null, fmt(value, column.digits),
          column.unit && isNumber(value) ? el('span', {class: 'value-unit', text: column.unit}) : null)));
    }
    return list;
  }

  /** 고른 물체: 하나면 정의마다(Feret·타원·사각형, 종자 결과이면 SG 도) 값을 작은 머리글로 나눠 보이고, 여럿이면
      개수만 보입니다. 'SG' 소제목 아래에는 SG 여섯 값(길이·폭·장폭비·면적·둘레·원형도)이 있습니다(SG 화면 단계 B). */
  function renderSelected() {
    const box = clear($('selected-box'));
    const result = state.result;
    if (!result) {
      return;
    }
    const labels = selectedLabels();
    if (labels.length === 0) {
      box.append(el('p', {class: 'selected-empty', text: '표나 사진에서 물체를 고르면 값이 보입니다.'}));
      return;
    }
    if (labels.length > 1) {
      box.append(el('p', {class: 'selected-title', text: '물체 ' + labels.length + '개를 골랐습니다.'}));
      return;
    }
    const row = state.rowByLabel.get(labels[0]);
    if (!row) {
      return;
    }
    box.append(el('p', {class: 'selected-title', text: row.label + '번 물체'}));
    const note = noteText(row);
    if (note) {
      box.append(el('p', {class: 'note', text: note}));
    }
    box.append(valueList(result.columns.filter((c) => !c.group && c.source !== 'color' && c.source !== 'part'), row));
    for (const name of result.definitions) {
      const columns = result.columns.filter((c) => c.group === name);
      if (columns.length) {
        // 'SG' 소제목 아래 값은 이름에 '(SG)'를 붙입니다. 위 ImageJ 묶음에도 면적·둘레·원형도가 있어, 이름만으로는 같은
        // 값이 둘로 보였습니다(SG 화면 재수정 UX-04). Feret·타원·사각형 묶음의 이름은 예전 그대로입니다.
        box.append(el('div', {class: 'small-head', text: name, title: name === SG_DEFINITION ? TEXT.sgTitle : null}),
          valueList(columns, row, name === SG_DEFINITION));
      }
    }
    // 색 범주(Phase 5, DESIGN_P5 5.6): 범주마다 픽셀 수·비율, 배경으로 분류. 그다음 평균 색과 비교 주의 한 줄
    const counts = result.columns.filter((c) => c.source === 'color' && (c.kind === 'count' || c.kind === 'percent'));
    if (counts.length) {
      box.append(el('div', {class: 'small-head', text: '색 범주'}), valueList(counts, row));
    }
    const colors = result.columns.filter((c) => c.source === 'color' && c.kind === 'color');
    if (colors.length) {
      box.append(el('div', {class: 'small-head', text: '평균 색'}), valueList(colors, row),
        el('p', {class: 'note', text: TEXT.meanColorNote}));
    }
    box.append(...selectedPartsNodes(row));     // 부분 영역(Phase 6, 설계 6.5)
  }

  /** 내보내기 기록의 레시피별 장수 글. 레시피가 하나면 빈 글입니다(서버는 섞였을 때만 recipes 를 줍니다). */
  function exportRecipesText(last) {
    const list = Array.isArray(last.recipes) ? last.recipes : [];
    if (list.length < 2) {
      return '';
    }
    return TEXT.exportRecipes + list.map((r) => r.name + ' ' + r.count + '장').join(' · ');
  }

  function renderExport() {
    const last = state.lastExport;
    $('export-section').hidden = !last;
    if (!last) {
      return;
    }
    $('export-folder-name').textContent = last.folder_name || baseName(last.folder || '');
    // 무엇이 들어갔는지 적습니다: 사진 수, 물체(개체별 표의 행) 수, 파일 수. 빠진 사진이 있으면 그 수도 적습니다(U-03).
    const parts = [];
    const photos = (last.image_ids || last.images || []).length;
    if (photos) {
      parts.push('사진 ' + photos + '장');
    }
    if (isNumber(last.n_rows)) {
      parts.push('물체 ' + last.n_rows + '개');
    }
    parts.push('파일 ' + (last.files || []).length + '개');
    if (last.left_out && last.left_out.length) {
      parts.push('빠진 사진 ' + last.left_out.length + '장');
    }
    $('export-file-count').textContent = parts.join(' · ');
    // 레시피가 섞인 내보내기는 레시피별 장수를 적습니다(BRIEF P5-2, 재수정 UI-02)
    const recipes = $('export-recipes');
    recipes.textContent = exportRecipesText(last);
    recipes.hidden = recipes.textContent === '';
    // SG 를 보며 내보냈으면(서버 기록의 qa_lines) QA 그림에 SG 길이·폭 선이 들어갔다고 한 줄 적습니다(SG 화면 단계 C).
    const qaLines = $('export-qa-lines');
    qaLines.textContent = last.qa_lines === true ? TEXT.exportQaLines : '';
    qaLines.hidden = last.qa_lines !== true;
    $('export-folder-path').textContent = last.folder || '';
  }

  // ---------------------------------------------------------------------------
  // 모두 분석(Phase 7, DESIGN_P7 6장): 지금 사진의 설정으로 열린 사진을 차례로 분석합니다. 사이드바의 batch-box 한 칸에
  // [모두 분석] 단추·확인 상자·진행·실패 목록을 그립니다. 진행은 일괄 하나(GET /api/jobs/b<n>)로만 따라가고, 사진마다의
  // 분석 작업은 따라가지 않습니다(trackAnalysis 를 부르지 않음, C-03). 도는 동안의 잠금은 frozenBy() 가 정합니다.
  // ---------------------------------------------------------------------------

  let batchShown = '';        // 마지막으로 그린 batch-box 의 모습. 같으면 다시 그리지 않습니다(초점·깜빡임을 지킴)
  let batchFocus = '';        // 다음에 그릴 때 초점을 줄 단추의 열쇠(data-batch-key)
  let batchBeginButton = null;  // 확인 상자의 [분석 시작](renderBatch 가 만들어 쥠). 채운 단추 후보입니다(applyPrimary, P8-15)
  const FAIL_BOX_MIN = 104;   // 실패 목록 칸의 최소·최대 높이(app.css 와 같음, 둘레 4 px × 2 포함)와 아래 둘레(P8-07)
  const FAIL_BOX_MAX = 328;
  const FAIL_BOX_PAD = 4;
  const KEEP_DOT_MAX = 12;    // 가운뎃점에 붙일 낱말의 가장 긴 글자 수(P8-16)
  const FILE_VIEW_PAD = 8;     // 지금 사진 줄을 보이게 굴릴 때 사이드바 끝에서 띄우는 거리(초점 링 4 px + 여유, P8-08)
  let fileListBoxSeen = '';     // 모두 분석 칸을 그릴 때 본 사진 목록 칸의 자리·높이(재확인 NF-01)
  let batchRetryFocus = [];   // [다시 시도]로 돌린 일괄이 끝났을 때 먼저 초점을 줄 단추 열쇠(남은 항목의 [다시 시도], P8-23)
  let batchPhotoShown = '';   // 오류 칸에 올린 'batch-photo' 오류의 열쇠(사진 번호|일괄 번호|code)

  /** 서버가 모두 분석하는 중이라며 거절했을 때(request() 한 곳에서 부름, C-04): 잠깐 알림을 보이고, 이 화면이 그 일괄을
      따라가지 않고 있으면 따라가기를 시작합니다. 그러면 잠금과 진행 글이 돌아옵니다. */
  function noteBatchRunning(batchId) {
    toast(TEXT.batchBusy);
    announce(TEXT.batchBusy);
    if (batchId && !isBusy('batch:')) {
      const old = state.batch && state.batch.id === batchId ? state.batch : null;
      state.batch = {id: batchId, status: 'running', progressText: old ? old.progressText : '',
                     data: old ? old.data : null, fetched: false};
      followBatch(batchId);
    }
  }

  /** GET /api/state 의 batch(마지막 일괄)를 받아들입니다(DESIGN_P7 6.2). 도는 중이고 이 화면이 따라가지 않으면 따라가기를
      시작합니다(새로 고침·다른 탭). 끝난 일괄도 끝 줄(progress_text)을 한 번 받아 옵니다. 따라가는 동안에는 진행 묻기의
      답이 출처이므로 상태의 값으로 덮지 않습니다. */
  function adoptBatchState(sb) {
    if (!sb || !sb.id) {
      if (!isBusy('batch:')) {
        state.batch = null;
      }
      return;
    }
    if (isBusy('batch:' + sb.id)) {
      return;
    }
    const old = state.batch && state.batch.id === sb.id ? state.batch : null;
    if (old && old.status !== 'running' && sb.status === 'running') {
      return;                  // 끝난 것을 본 뒤에 온 늦은 상태는 버립니다(거꾸로 가지 않게)
    }
    state.batch = {id: sb.id, status: sb.status, progressText: old ? old.progressText : '', data: sb,
                   fetched: Boolean(old && old.fetched)};
    if (sb.status === 'running' || !state.batch.fetched) {
      followBatch(sb.id);
    }
  }

  /** 지금 사진이 모두 분석에서 실패한 사진이면 그 까닭을 오류 칸(빨강 글)에 둡니다. 다른 사진으로 바꾸거나 다시 분석에
      성공하면 지웁니다(DESIGN_P7 6.5). 같은 사진의 읽기 오류가 보이는 동안에는 renderNotices 가 숨깁니다(C-22). */
  function syncBatchPhotoError() {
    const id = state.currentId;
    const img = id ? imageBrief(id) : null;
    const err = img && img.batch_error ? img.batch_error : null;
    const key = err ? id + '|' + (err.batch_id || '') + '|' + (err.code || '') : '';
    if (key === batchPhotoShown) {
      return;
    }
    batchPhotoShown = key;
    if (err) {
      setError('batch-photo', {message: err.message, advice: err.advice, code: err.code}, {imageId: id});
    } else {
      clearError('batch-photo', true);
    }
  }

  /** 모두 분석에서 실패한 사진(목록 순서). 출처는 사진마다 붙은 batch_error 입니다(DESIGN_P7 6.5). */
  function batchFailures() {
    return state.images.filter((img) => img.batch_error);
  }

  /** [모두 분석]을 누를 수 없는 까닭. locked 이면 단추를 잠그고, why 가 있으면 그 글을 단추 아래에 보입니다. */
  function batchStartLock() {
    const info = state.info;
    if (!state.currentId || !info || !info.loaded || state.loadingId) {
      // 읽지 못한 사진을 고른 동안은 잠긴 까닭을 단추 아래에 적습니다(Phase 8 P8-09. 잠그는 조건은 그대로)
      return {locked: true, why: failedPickId() && !noOpenablePhoto() ? TEXT.batchNeedReadable : ''};
    }
    if (state.draw.points.length) {
      return {locked: true, why: TEXT.batchNeedDraft};
    }
    if (isSamplesRecipe(photoRecipe()) && missingCategories(shownSamples() || []).length) {
      return {locked: true, why: TEXT.batchNeedSamples};
    }
    const busy = analysisRunning() || isBusy('analyze-request') || frozenBy() !== '' || isBusy('batch-plan')
      || isBusy('batch-start') || isBusy('recipe-change') || isBusy('samples') || isBusy('regions') || regionDraining
      || isBusy('edit') || isBusy('suggest');
    return {locked: busy, why: ''};
  }

  /** 펼친 확인 상자가 낡았으면 닫습니다: 사진·판 번호·보낼 설정이 바뀌었거나, 숫자 칸 입력을 기다리거나, 잠겼을 때
      (DESIGN_P7 6.3 의 6). 계획은 그때의 설정으로 만든 것이라 그대로 시작하면 보이는 설정과 다른 틀로 분석합니다. */
  function closeStaleBatchPlan() {
    const p = state.batchPlan;
    if (!p) {
      return;
    }
    if (p.imageId !== state.currentId || p.version !== state.version || p.gen !== overlayGenOf(p.imageId)
        || timers.has('settings') || frozenBy() !== '' || analysisRunning() || state.draw.points.length > 0) {
      state.batchPlan = null;
    }
  }

  /** 계획에 분석할 사진도 분석할 수 없는 사진도 없는지. 그런 확인 상자에는 [분석 시작] 없이 [닫기]만 있습니다. */
  function batchPlanEmpty(p) {
    return !(p.targets || []).length && !(p.cannot || []).length;
  }

  /** 확인 상자의 '사진마다 표본 자동 찍기'(Phase 11 P11-G)가 켜졌는지. 계획에 그 선택이 없으면 null 입니다(종자 형태
      (표본색) 레시피가 아닌 사진). 사용자가 고르기 전에는 서버가 정한 기본값(틀 사진의 표본이 자동으로 찍은 것이면 켬)입니다. */
  function batchSuggestOn(p) {
    if (!p || !p.suggest_each) {
      return null;
    }
    return state.batchSuggest === null ? Boolean(p.suggest_each.default) : state.batchSuggest;
  }

  /** 지금 고른 선택에 맞는 계획(켰으면 서버가 켰을 때로 따로 센 targets·already·cannot·busy·recipe_change). */
  function effectiveBatchPlan(p) {
    return batchSuggestOn(p) ? Object.assign({}, p, p.suggest_each.plan) : p;
  }

  /** 확인 상자의 글 줄(DESIGN_P7 6.3 의 3). */
  function batchPlanLines(plan) {
    const p = effectiveBatchPlan(plan);
    const suggestOn = batchSuggestOn(plan);
    const lines = [];
    const img = imageBrief(p.image_id);
    const name = img ? img.name : '';
    const targets = (p.targets || []).length;
    if (batchPlanEmpty(p)) {
      return {none: true, lines: [{text: TEXT.batchPlanNone}]};
    }
    // 첫 줄의 장수는 실제로 분석할 사진(targets)만 셉니다. 분석할 수 없는 사진은 아래 줄이 따로 셉니다(검증 재수정 U7).
    // 분석할 사진 없이 못 함만 있으면 첫 줄을 두지 않습니다('사진 0장을 차례로 분석합니다'가 되지 않게)
    if (targets) {
      lines.push({text: TEXT.batchPlanLead(name, p.recipe_name || '', p.method_text || '', targets)});
    }
    if ((p.already || []).length) {
      lines.push({text: TEXT.batchPlanAlready(p.already.length)});
    }
    if ((p.cannot || []).length) {
      lines.push({text: TEXT.batchPlanCannot(p.cannot.length)});
    }
    if ((p.recipe_change || []).length) {
      lines.push({text: TEXT.batchPlanRecipe(p.recipe_change.length, p.recipe_name || '')});
    }
    if (p.no_scale > 0 && p.unit_mixed) {
      lines.push({text: TEXT.batchPlanNoScale(p.no_scale)});
    }
    for (const w of p.warnings || []) {
      lines.push({text: w, caution: true});
    }
    if (p.part_source === 'color' || p.part_source === 'draw') {
      lines.push({text: TEXT.batchPlanParts(p.part_source === 'draw' ? TEXT.batchPartsDraw : TEXT.batchPartsColor)});
    }
    if (suggestOn !== null) {
      lines.push({text: suggestOn ? TEXT.batchSuggestOn : TEXT.batchSuggestOff});
    }
    lines.push({text: TEXT.batchPlanScale});
    return {none: false, lines: lines};
  }

  /** batch-box 에 보일 모습(글과 단추 상태)을 정합니다. 같으면 다시 그리지 않으려고 따로 둡니다. */
  function batchModel() {
    const b = state.batch;
    const running = frozenBy() === 'batch' && Boolean(b);
    const failures = running ? [] : batchFailures();
    const model = {hidden: false, running: running, lines: [], plan: null, failures: [], more: 0, start: null};
    if (state.images.length < 2 && !running && !failures.length) {
      model.hidden = true;
      return model;
    }
    if (running) {
      const data = b.data || {};
      const total = data.total || 0;
      model.lines.push({cls: 'batch-line batch-head', text: TEXT.batchRunning});
      if (b.progressText) {
        model.lines.push({cls: 'batch-line', text: b.progressText});
      }
      model.fraction = total > 0 ? Math.max(0, Math.min(1, (data.done || 0) / total)) : 0;
      if (state.batchStopSent === b.id || data.stop_requested) {
        model.lines.push({cls: 'batch-sub', text: TEXT.batchStopping, after: true});
      } else if (data.current && data.current.name) {
        model.lines.push({cls: 'batch-sub', text: TEXT.batchNow(data.current.name), after: true});
      }
      model.stop = {disabled: state.batchStopSent === b.id || Boolean(data.stop_requested)};
      return model;
    }
    if (b && b.status !== 'running' && b.progressText) {
      // 끝·멈춤 줄은 서버가 만든 글 한 줄만 보입니다(덧붙이지 않음, C-14)
      model.lines.push({cls: 'batch-line', text: b.progressText});
      const notDone = b.data && b.data.stopped && Array.isArray(b.data.not_done) ? b.data.not_done.length : 0;
      if (notDone > 0) {
        model.lines.push({cls: 'batch-sub', text: TEXT.batchNotDone(notDone)});
      }
      // 사진마다 표본 자동 찍기에서 찍지 못한 사진 수(Phase 11 P11-G). 사진마다의 알림은 그 사진의 '주의·알림' 칸에 있습니다
      const suggestFailed = b.data && b.data.suggest && Array.isArray(b.data.suggest.failed)
        ? b.data.suggest.failed.length : 0;
      if (suggestFailed > 0) {
        model.lines.push({cls: 'batch-sub', text: TEXT.batchSuggestFailed(suggestFailed)});
      }
    }
    const frozen = frozenBy() !== '' || isBusy('batch-start');
    if (failures.length) {
      const shown = state.batchFailOpen ? failures : failures.slice(0, 5);
      model.failures = shown.map((img) => ({id: img.id, name: img.name, message: img.batch_error.message || '',
                                             disabled: frozen}));
      model.failCount = failures.length;
      model.more = failures.length > 5 ? failures.length - 5 : 0;
      model.retryAll = failures.length >= 2 ? {disabled: frozen} : null;
    }
    if (state.batchPlan) {
      const shown = batchPlanLines(state.batchPlan.plan);
      const suggestOn = batchSuggestOn(state.batchPlan.plan);
      model.plan = {none: shown.none, lines: shown.lines, busy: isBusy('batch-start'),
                    suggest: suggestOn === null || shown.none && !state.batchPlan.plan.suggest_each ? null
                      : {on: suggestOn}};
      return model;
    }
    const lock = batchStartLock();
    model.start = {disabled: lock.locked, why: lock.why};
    return model;
  }

  /** batch-box 와 실패 목록 칸(batch-fail-box)을 그립니다(DESIGN_P7 6.2~6.5). 단추는 모두 여기서 만들고 변수로 쥡니다
      ($() 로 찾지 않음). 실패 목록은 따로 둔 칸에 그립니다: 창이 낮으면 그 칸만 줄고 진행 줄·[모두 분석]·확인 상자와
      사진 목록은 밀리지 않습니다(검증 재수정 U1). */
  function renderBatch() {
    closeStaleBatchPlan();
    applyPrimary();      // 확인 상자가 열리고 닫힐 때 채운 단추를 다시 정합니다(Phase 8 P8-15)
    const box = $('batch-box');
    const failBox = $('batch-fail-box');
    const model = batchModel();
    const key = JSON.stringify(model);
    if (key === batchShown && !batchFocus) {
      return;
    }
    batchShown = key;
    const active = document.activeElement;
    const inside = active && (box.contains(active) || failBox.contains(active));
    const focusKey = batchFocus || (inside ? active.dataset.batchKey || '' : '');
    batchFocus = '';
    clear(box);
    clear(failBox);
    batchBeginButton = null;
    box.hidden = model.hidden;
    failBox.hidden = model.hidden || !model.failures.length;
    if (model.hidden) {
      return;
    }
    const button = (text, batchKey, disabled, run, extra) => el('button', Object.assign({
      type: 'button', class: 'btn btn-side', text: text, disabled: Boolean(disabled), dataset: {batchKey: batchKey},
      onclick: run,
    }, extra || {}));
    for (const line of model.lines) {
      if (!line.after) {
        box.append(batchLineNode(line));
      }
    }
    if (model.running) {
      const fill = el('div', {class: 'progress-fill'});
      fill.style.width = Math.round(model.fraction * 1000) / 10 + '%';
      box.append(el('div', {class: 'batch-bar', 'aria-hidden': 'true'}, fill));
      for (const line of model.lines) {
        if (line.after) {
          box.append(batchLineNode(line));
        }
      }
      box.append(el('div', {class: 'button-row'},
        button(TEXT.batchStopButton, 'stop', model.stop.disabled, stopBatch)));
    }
    if (model.plan) {
      const plan = el('div', {class: 'batch-plan'});
      if (model.plan.suggest) {
        // '사진마다 표본 자동 찍기'(Phase 11 P11-G). 켜고 끄면 아래 글 줄의 장수도 그 선택에 맞게 바뀝니다
        const on = model.plan.suggest.on;
        plan.append(el('div', {class: 'toggle-row batch-suggest-row'},
          el('span', {class: 'toggle-name', id: 'batch-suggest-name', text: TEXT.batchSuggestName}),
          el('span', {class: 'toggle-state', 'aria-hidden': 'true', text: on ? '켬' : '끔'}),
          el('button', {type: 'button', class: 'toggle', id: 'batch-suggest-toggle', role: 'switch',
                        'aria-checked': on ? 'true' : 'false', 'aria-labelledby': 'batch-suggest-name',
                        disabled: Boolean(model.plan.busy), dataset: {batchKey: 'suggest'},
                        onclick: toggleBatchSuggest}, el('span', {class: 'toggle-knob'}))));
      }
      for (const line of model.plan.lines) {
        plan.append(line.caution
          ? el('p', {class: 'note'}, el('span', {class: 'batch-caution', text: TEXT.batchCaution}), ' ' + line.text)
          : el('p', {class: 'note', text: line.text}));
      }
      const row = el('div', {class: 'button-row'});
      if (model.plan.none) {
        row.append(button(TEXT.batchCloseButton, 'close', false, closeBatchPlan));
      } else {
        // [분석 시작]은 확인 상자가 열린 동안 채운 단추입니다. 채움은 applyPrimary 가 붙입니다(아래, P8-15)
        batchBeginButton = button(TEXT.batchStartButton, 'begin', model.plan.busy, startBatch);
        row.append(batchBeginButton, button(TEXT.batchCancelButton, 'cancel', model.plan.busy, closeBatchPlan));
      }
      plan.append(row);
      box.append(plan);
      applyPrimary();
    }
    if (model.start) {
      box.append(el('div', {class: 'button-row'},
        button(TEXT.batchButton, 'start', model.start.disabled, openBatchPlan)));
      if (model.start.why) {
        box.append(el('div', {class: 'batch-sub', text: model.start.why}));
      }
    }
    if (model.failures.length) {
      failBox.append(el('div', {class: 'batch-fail-head'},
        el('span', {text: TEXT.batchFailHead(model.failCount)}),
        model.retryAll ? button(TEXT.batchRetryAllButton, 'retry-all', model.retryAll.disabled,
          () => retryBatch(batchFailures().map((img) => img.id))) : null));
      const list = el('div', {class: 'batch-fail-list'});
      for (const f of model.failures) {
        list.append(el('div', {class: 'batch-fail-item', dataset: {imageId: f.id}},
          el('div', {class: 'batch-fail-row'},
            el('button', {type: 'button', class: 'batch-fail-name', text: f.name, title: f.name,
                          dataset: {batchKey: 'name:' + f.id}, onclick: () => selectImage(f.id)}),
            button(TEXT.batchRetryButton, 'retry:' + f.id, f.disabled, () => retryBatch([f.id]),
                   {'aria-label': f.name + ' ' + TEXT.batchRetryButton})),
          f.message ? el('div', {class: 'batch-sub', text: f.message}) : null));
      }
      failBox.append(list);
      fitFailBox(failBox);
      if (model.more > 0 || state.batchFailOpen) {
        failBox.append(el('div', {class: 'button-row'},
          button(state.batchFailOpen ? TEXT.batchLess : TEXT.batchMore(model.more), 'more', false, () => {
            state.batchFailOpen = !state.batchFailOpen;
            batchFocus = 'more';
            renderBatch();
          })));
      }
    }
    keepCurrentFileInViewIfMoved();   // 위 칸 높이가 바뀌어 지금 사진 줄이 목록 밖으로 밀리지 않게(P8-08, NF-01)
    if (focusKey) {
      const selector = '[data-batch-key="' + focusKey + '"]';
      const again = box.querySelector(selector) || failBox.querySelector(selector);
      let target = again && !again.disabled ? again : null;
      if (!target && focusKey === 'stop' && !model.running) {
        // [다시 시도]로 돌린 일괄이 끝나 [멈추기]가 사라졌습니다. 그 항목이 실패 목록에 남아 있으면 그 [다시 시도]로
        // 초점을 돌려줍니다(Phase 8 P8-23). 남지 않았으면 전처럼 [모두 분석]입니다
        for (const k of batchRetryFocus) {
          const node = failBox.querySelector('[data-batch-key="' + k + '"]');
          if (node && !node.disabled) {
            target = node;
            break;
          }
        }
        batchRetryFocus = [];
      }
      target = target || box.querySelector('button:not(:disabled)') || failBox.querySelector('button:not(:disabled)');
      if (target) {
        target.focus();
      }
    }
  }

  /** 모두 분석 칸의 글 한 줄. 글은 그대로 두고, ' · '로 이은 덩어리에서 가운뎃점을 다음 덩어리의 첫 낱말에 붙여(줄바꿈
      없음) 줄이 '·' 앞에서만 꺾이게 합니다. 줄 끝에 '·'가 남지 않습니다(Phase 8 P8-16). */
  function batchLineNode(line) {
    const parts = String(line.text).split(' · ');
    if (parts.length < 2) {
      return el('div', {class: line.cls, text: line.text});
    }
    const node = el('div', {class: line.cls}, parts[0]);
    for (const part of parts.slice(1)) {
      const cut = part.indexOf(' ');
      const head = cut < 0 ? part : part.slice(0, cut);
      if (head.length > KEEP_DOT_MAX) {
        node.append(' · ' + part);      // 긴 낱말(파일 이름 등)은 붙이지 않습니다(한 줄을 넘쳐 잘리지 않게)
        continue;
      }
      node.append(' ', el('span', {class: 'keep-dot', text: '· ' + head}), cut < 0 ? '' : part.slice(cut));
    }
    return node;
  }

  /** 실패 목록 칸이 줄어도 첫 항목(머리 + 이름 + 까닭 + [다시 시도])은 다 보이게, 그 높이를 칸의 최소 높이로 적습니다
      (Phase 8 P8-07). 값은 data-min-height 에 두고 app.css 가 attr() 로 씁니다(.style 에는 크기 width·height 만 넣는
      규칙). attr() 를 모르는 브라우저는 전처럼 104 px(안쪽 96 px)입니다. 위는 328 px(칸의 최대 높이)에서 멈춥니다. */
  function fitFailBox(failBox) {
    const first = failBox.querySelector('.batch-fail-item');
    if (!first || failBox.hidden) {
      delete failBox.dataset.minHeight;
      return;
    }
    const top = failBox.getBoundingClientRect().top - failBox.scrollTop;
    const need = Math.ceil(first.getBoundingClientRect().bottom - top + FAIL_BOX_PAD);
    failBox.dataset.minHeight = String(Math.min(FAIL_BOX_MAX, Math.max(FAIL_BOX_MIN, need)));
  }

  /** 모두 분석 칸을 다시 그린 뒤: 사진 목록 칸의 자리나 높이가 바뀌었을 때만 지금 사진 줄을 보이게 굴립니다(재확인 NF-01).
      진행 갱신마다 굴리면 사용자가 굴려 둔 목록이 한 장 끝날 때마다 지금 사진 쪽으로 되돌아갑니다. 자리는 레이아웃 값
      (offsetTop·clientHeight)으로 재므로 사용자가 목록이나 사이드바를 굴린 것만으로는 바뀌지 않습니다. */
  function keepCurrentFileInViewIfMoved() {
    const list = $('file-list');
    if (!list) {
      return;
    }
    if (fileListBox(list) !== fileListBoxSeen) {
      keepCurrentFileInView(false);
    }
  }

  /** 사진 목록 칸의 자리·높이(레이아웃 값. 굴린 자리와 무관합니다, 재확인 NF-01) */
  function fileListBox(list) {
    return list.offsetTop + ':' + list.clientHeight;
  }

  /** 지금 사진 줄이 사진 목록·사이드바 밖에 있으면 보이게 굴립니다(Phase 8 P8-08). 먼저 사진 목록을, 그래도 모자라면
      사이드바를 굴립니다. force 가 아니면(위 칸의 높이·창 크기만 바뀜) 사이드바의 다른 조작(모두 분석·실패 목록의 단추 등)에
      초점이 있을 때 그 조작이 사이드바 위로 밀려 나가지 않는 만큼만 굴립니다(초점은 늘 보여야 함, DESIGN 6장). */
  function keepCurrentFileInView(force) {
    // 이 칸 자리를 맞춘 때의 목록 칸 자리·높이를 적어 둡니다. 모두 분석 칸을 다시 그릴 때 이것이 그대로면 굴리지 않습니다(NF-01)
    const listNow = $('file-list');
    if (listNow) {
      fileListBoxSeen = fileListBox(listNow);
    }
    // 지금 사진이 없고 방금 고른 사진을 읽지 못했으면 그 줄(is-failed-pick)을 보입니다(검증 재수정 VD-03)
    const shownId = state.currentId || failedPickId();
    const row = shownId ? $('file-item-' + shownId) : null;
    if (!row) {
      return;
    }
    const list = $('file-list');
    const sidebar = row.closest('.sidebar');
    let r = row.getBoundingClientRect();
    const box = list.getBoundingClientRect();
    if (r.top < box.top - 0.5) {
      list.scrollTop -= box.top - r.top;
    } else if (r.bottom > box.bottom + 0.5) {
      list.scrollTop += Math.min(r.bottom - box.bottom, r.top - box.top);
    }
    r = row.getBoundingClientRect();
    const side = sidebar.getBoundingClientRect();
    const top = side.top + FILE_VIEW_PAD;
    const bottom = Math.min(side.bottom, window.innerHeight) - FILE_VIEW_PAD;
    let delta = 0;
    if (r.bottom > bottom + 0.5) {
      delta = Math.min(r.bottom - bottom, r.top - top);
    } else if (r.top < top - 0.5) {
      delta = r.top - top;
    }
    const active = document.activeElement;
    if (!force && delta > 0 && active && active !== document.body && sidebar.contains(active) && !list.contains(active)) {
      delta = Math.min(delta, Math.max(0, active.getBoundingClientRect().top - top));
    }
    if (Math.abs(delta) >= 1) {
      sidebar.scrollTop += delta;
    }
  }

  /** [모두 분석]: 계획을 받아 확인 상자를 펼칩니다(DESIGN_P7 6.3). 지금 사진에 보내지 않은 설정(0.5초를 기다리는 숫자 칸,
      분석 전 사진에서 바꾼 설정)이 있으면 먼저 그 설정으로 지금 사진을 분석합니다. 서버의 계획은 서버가 가진 설정으로
      만들므로, 그러지 않으면 설정 칸에 보이는 값과 다른 설정으로 모든 사진을 분석합니다(빠른 입력이 버려지지 않게). */
  async function openBatchPlan() {
    const id = state.currentId;
    if (!id || isBusy('batch-plan') || exportLocked() || batchStartLock().locked) {
      return;
    }
    busyBegin('batch-plan');
    clearError('batch');
    renderBatch();
    try {
      flushDebounce('settings');
      if (id === state.currentId && overlayChanged(state.overlay.get(id)) && !analysisRunning()
          && !isBusy('analyze-request')) {
        await startAnalysis(id);
      }
      while (id === state.currentId && (isBusy('analyze-request') || analysisRunning())) {
        await sleep(POLL_MS);
      }
      if (id !== state.currentId || frozenBy() !== '') {
        return;
      }
      if (overlayChanged(state.overlay.get(id))) {
        setError('batch', {message: TEXT.batchUnsentMessage, advice: TEXT.batchUnsentAdvice});
        return;
      }
      const plan = await request('GET', '/api/batch/plan?image_id=' + encodeURIComponent(id));
      if (id !== state.currentId || frozenBy() !== '') {
        return;
      }
      state.batchPlan = {plan: plan, imageId: id, version: state.version, gen: overlayGenOf(id)};
      state.batchSuggest = null;          // 새 계획은 서버의 기본값으로 시작합니다(Phase 11 P11-G)
      batchFocus = 'begin';
      const shown = batchPlanLines(plan);
      announce(shown.lines.map((line) => line.text).join(' '));
    } catch (e) {
      reportError('batch', e);
    } finally {
      busyEnd('batch-plan');
      if (state.batchPlan && !batchFocus) {
        batchFocus = 'begin';
      }
      renderBatch();
    }
  }

  /** 확인 상자의 '사진마다 표본 자동 찍기'를 켜고 끕니다(Phase 11 P11-G). 계획은 다시 받지 않습니다(서버가 켰을 때의
      계획도 함께 보냈습니다). */
  function toggleBatchSuggest() {
    const held = state.batchPlan;
    if (!held || isBusy('batch-start') || batchSuggestOn(held.plan) === null) {
      return;
    }
    state.batchSuggest = !batchSuggestOn(held.plan);
    batchFocus = 'suggest';
    renderBatch();
    announce(batchPlanLines(held.plan).lines.map((line) => line.text).join(' '));
  }

  /** 확인 상자를 닫습니다([그만두기]·[닫기]). 초점은 [모두 분석]으로 돌려줍니다. */
  function closeBatchPlan() {
    state.batchPlan = null;
    state.batchSuggest = null;
    batchFocus = 'start';
    renderBatch();
  }

  /** [분석 시작]: 확인한 계획의 사진(대상과 분석할 수 없는 사진)으로 모두 분석을 시작합니다(DESIGN_P7 6.3 의 5).
      판 번호가 그사이 바뀌었으면(409 version_conflict) 사진 상태를 다시 받고 시작하지 않았다고 알립니다. */
  async function startBatch() {
    const held = state.batchPlan;
    if (!held || isBusy('batch-start') || exportLocked()) {
      return;
    }
    batchRetryFocus = [];
    const plan = effectiveBatchPlan(held.plan);
    const suggestOn = batchSuggestOn(held.plan);
    const ids = (plan.targets || []).concat(plan.cannot || []).map((item) => item.id);
    const body = {image_id: held.imageId, base_version: state.version, image_ids: ids};
    if (suggestOn !== null) {
      body.suggest_each = suggestOn;      // 종자 형태(표본색) 사진에서만 보냅니다(Phase 11 P11-G)
    }
    busyBegin('batch-start');
    renderBatch();
    let answer = null;
    try {
      answer = await request('POST', '/api/batch', body);
    } catch (e) {
      state.batchPlan = null;
      if (e instanceof ApiError && e.code === 'version_conflict') {
        await adoptConflict(e);
        setError('batch', {message: TEXT.batchConflict, code: e.code});
      } else {
        reportError('batch', e);
      }
      batchFocus = 'start';
      return;
    } finally {
      busyEnd('batch-start');
      renderBatch();
    }
    beginBatch(answer);
  }

  /** 실패한 사진만 다시 분석합니다([다시 시도]·[모두 다시 시도], DESIGN_P7 6.5). 서버가 사진마다 실패했던 일괄의 틀을
      씁니다(D9). 화면은 묶어 차례로 보내지 않고 한 번에 보냅니다. */
  async function retryBatch(imageIds) {
    if (!imageIds.length || isBusy('batch-start') || exportLocked()) {
      return;
    }
    busyBegin('batch-start');
    batchRetryFocus = imageIds.length === 1 ? ['retry:' + imageIds[0]]
      : ['retry-all'].concat(imageIds.map((id) => 'retry:' + id));
    renderBatch();
    let answer = null;
    try {
      answer = await request('POST', '/api/batch', {retry: true, image_ids: imageIds});
    } catch (e) {
      reportError('batch', e);
      await refreshList();
      return;
    } finally {
      busyEnd('batch-start');
      renderBatch();
    }
    beginBatch(answer);
  }

  /** 서버가 받은 일괄(202)을 화면 상태로 두고 따라가기를 시작합니다. */
  function beginBatch(answer) {
    const id = answer.batch_id || answer.job_id;
    state.batchPlan = null;
    state.batchSuggest = null;
    state.batchFailOpen = false;
    state.batchStopSent = null;
    clearError('batch', true);
    clearNote('batch', true);
    state.batch = {id: id, status: 'running', progressText: '', fetched: false,
                   data: {total: answer.total || 0, done: 0, analyzed: 0, failed: 0, current: null, analyzed_ids: []}};
    batchFocus = 'stop';
    followBatch(id);
    if ((answer.warnings || []).length) {
      setNote('batch', {kind: TEXT.batchCaution, message: answer.warnings.join(' ')});
    }
  }

  /** [멈추기]: 지금 사진까지 분석하고 멈추게 합니다. 진행 글은 서버가 다음 물음에서 '멈추는 중' 꼬리를 붙여 보냅니다(C-14). */
  async function stopBatch() {
    const b = state.batch;
    if (!b || b.status !== 'running' || state.batchStopSent === b.id) {
      return;
    }
    state.batchStopSent = b.id;
    renderBatch();
    try {
      await request('POST', '/api/batch/stop', {batch_id: b.id});
    } catch (e) {
      state.batchStopSent = null;
      reportError('batch', e);
      renderBatch();
    }
  }

  /** 일괄 하나를 끝까지 따라갑니다(0.3초마다 GET /api/jobs/b<n>, DESIGN_P7 6.4). 바쁨 키 'batch:<번호>' 를 두어 바꾸는
      조작을 잠그고(frozenBy), 끝나면 풉니다. 한 장이 끝날 때마다 목록을 다시 받아 상태 아이콘과 실패 까닭을 맞추고, 지금
      사진이 방금 분석되었으면 그 결과를 받습니다. 사진마다의 분석 작업은 따라가지 않습니다. */
  async function followBatch(batchId) {
    const busyKey = 'batch:' + batchId;
    if (!batchId || state.busy.has(busyKey)) {
      return;
    }
    busyBegin(busyKey);
    renderAll();
    const seen = new Set();         // 이 따라가기에서 결과를 다시 받은 지금 사진
    let lastDone = state.batch && state.batch.id === batchId && state.batch.data ? state.batch.data.done : null;
    let lastFailed = null;
    let sawRunning = false;
    let warned = '';
    try {
      for (;;) {
        let view;
        try {
          view = await request('GET', '/api/jobs/' + encodeURIComponent(batchId));
        } catch (e) {
          if (e instanceof NetworkError) {
            await sleep(PING_LOST_MS);    // 연결이 돌아오면 이어서 묻습니다
            continue;
          }
          if (state.batch && state.batch.id === batchId) {
            state.batch = null;
          }
          if (!(e instanceof ApiError && e.code === 'unknown_job')) {
            reportError('batch', e);
          }
          return;
        }
        const data = view.batch || {};
        const ended = view.status !== 'running';
        sawRunning = sawRunning || !ended;
        state.batch = {id: batchId, status: view.status, progressText: view.progress_text || '', data: data,
                       fetched: true};
        const warnings = (data.warnings || []).join(' ');
        if (warnings && warnings !== warned && sawRunning) {
          warned = warnings;
          setNote('batch', {kind: TEXT.batchCaution, message: warnings});
        }
        const moved = lastDone !== null && data.done !== lastDone;
        lastDone = data.done;
        if (moved || (ended && sawRunning)) {
          await refreshList();
          const id = state.currentId;
          if (id && !seen.has(id) && (data.analyzed_ids || []).indexOf(id) >= 0 && !state.loadingId) {
            seen.add(id);
            await refreshCurrent();
          }
        }
        // 진행 글은 자주 바뀌므로 읽어 주지 않고, 실패 수가 바뀔 때와 끝날 때만 알립니다(C-13)
        if ((lastFailed !== null && data.failed !== lastFailed) || (ended && sawRunning)) {
          announce(view.progress_text || '');
        }
        lastFailed = data.failed;
        if (ended) {
          if (view.status === 'error') {
            setError('batch', view.error || {});
          }
          return;
        }
        renderBatch();
        await sleep(POLL_MS);
      }
    } finally {
      if (state.batchStopSent === batchId) {
        state.batchStopSent = null;
      }
      hideToast([TEXT.batchBusy]);    // 끝난 뒤에 '모두 분석하는 중에는 …' 잠깐 알림이 남아 까닭과 어긋나지 않게
      busyEnd(busyKey);
      renderAll();
    }
  }

  // ---------------------------------------------------------------------------
  // 빼기·되살리기·되돌리기·다시 하기(계획 4장)
  // ---------------------------------------------------------------------------

  /** 편집 요청 하나를 보내고 답의 changed 에 따라 필요한 것만 고칩니다. 돌려주는 값: 서버의 답 또는 null */
  async function editRequest(path, body) {
    const id = state.currentId;
    if (!id || !state.info || isBusy('edit') || exportLocked() || isBusy('regions') || regionDraining) {
      return null;
    }
    busyBegin('edit');
    updateActions();
    let answer = null;
    try {
      answer = await request('POST', '/api/images/' + encodeURIComponent(id) + path,
        Object.assign({base_version: state.version}, body || {}));
    } catch (e) {
      if (e instanceof ApiError && e.code === 'version_conflict') {
        await adoptConflict(e);
      }
      reportError('edit', e, {imageId: id});
      return null;
    } finally {
      busyEnd('edit');
    }
    clearError('edit');
    if (id !== state.currentId) {
      return answer;
    }
    state.version = Math.max(state.version, answer.version);
    state.history = answer.history || state.history;
    const changed = answer.changed || [];
    if (changed.indexOf('analysis') >= 0 || changed.indexOf('scale') >= 0 || changed.indexOf('samples') >= 0
        || changed.indexOf('recipe') >= 0 || !state.result) {
      // 분석이나 축척이 바뀌었습니다: 사진 정보와 결과를 다시 받습니다.
      // 앞 분석의 알림('뺀 물체가 풀렸습니다. Ctrl+Z로 …')은 되돌린 뒤에는 맞지 않으므로 지웁니다.
      clearNote('analysis', true);
      await refreshCurrent();
      await refreshList();
      return answer;
    }
    if (changed.indexOf('regions') >= 0 || changed.indexOf('part_source') >= 0) {
      // 영역·배 재는 법을 되돌렸습니다(Phase 6, C-07): 답의 regions·parts·values 로 표·사진 위 영역·경고를 바꿉니다.
      // 보관본에 부분 영역이 없는 사진(답에 parts 가 없음)은 사진 정보를 다시 받아 배 재는 법을 맞춥니다.
      if (answer.parts) {
        applyPartsAnswer(answer, null);
      } else {
        await refreshCurrent();
        return answer;
      }
    }
    if (changed.indexOf('exclusions') >= 0) {
      applyUserExcluded(answer.user_excluded || []);
      if (answer.summary) {
        state.result.summary = answer.summary;
      }
      state.result.version = answer.version;
      adoptMarkWarnings(answer.mark_warnings);
      renderSummary();
      renderSelected();
      renderNotices();
    }
    if (state.info) {
      state.info.version = answer.version;
      state.info.history = answer.history || state.info.history;
      if (answer.status && answer.status !== state.info.status) {
        state.info.status = answer.status;
        refreshList();
      }
    }
    renderView();
    updateTableChrome();
    updateActions();
    restoreFocus();          // [빼기]를 키보드로 눌렀으면 버튼이 잠기면서 잃은 초점을 표로 돌려줍니다(검증 U-05)
    return answer;
  }

  /** 뺄 물체 후보 알림 둘('odd_shape_objects'·'short_pieces')을 편집 답의 'mark_warnings'(서버가 지금 뺀 물체로 다시 센
      화면 사본)로 바꿉니다(Phase 10 재수정 2차, 독립 재확인 R-01). 같은 code 의 알림만 제자리에서 바꾸므로 '주의·알림' 칸의
      차례는 그대로입니다. 부분 영역 사진은 영역 답이 오면 경고 목록을 바탕 목록(partsBaseWarnings)에서 다시 만들므로 그
      목록도 같이 바꿉니다. 세는 규칙은 서버 한 곳(plantimg.app.session.screen_mark_warning)에만 있습니다. */
  function adoptMarkWarnings(list) {
    if (!Array.isArray(list) || !list.length || !state.result) {
      return;
    }
    const byCode = new Map(list.map((w) => [w.code, w]));
    const swap = (warnings) => (warnings || []).map((w) => (byCode.has(w.code) ? byCode.get(w.code) : w));
    state.result.warnings = swap(state.result.warnings);
    state.partsBaseWarnings = swap(state.partsBaseWarnings);
  }

  /** 고른 물체를 뺍니다(Delete, [빼기]). 이미 뺀 것은 건너뜁니다. */
  async function excludeSelected() {
    // [빼기] 단추와 같은 잠금(Delete 키도 여기로 옴). 표본 자동 찍기 요청 중에는 보내지 않습니다(재수정 1차 V11UI-03)
    if (!state.result || analysisRunning() || isBusy('suggest')) {
      return;
    }
    const labels = selectedLabels().filter((label) => {
      const row = state.rowByLabel.get(label);
      return row && !row.user_excluded;
    });
    if (!labels.length) {
      return;
    }
    const answer = await editRequest('/edit', {action: 'exclude', labels: labels});
    if (answer && answer.done_text) {
      announce(answer.done_text);
    }
  }

  async function includeSelected() {
    if (!state.result || analysisRunning() || isBusy('suggest')) {
      return;
    }
    const labels = selectedLabels().filter((label) => {
      const row = state.rowByLabel.get(label);
      return row && row.user_excluded;
    });
    if (!labels.length) {
      return;
    }
    const answer = await editRequest('/edit', {action: 'include', labels: labels});
    if (answer && answer.done_text) {
      announce(answer.done_text);
    }
  }

  /** [되돌리기] 단추: 같은 단축키(Ctrl+Z)처럼, 그리던 꼭짓점이 있으면 서버 되돌리기 대신 마지막 꼭짓점을 지웁니다
      (검증 UI-P6-02). */
  function undoButton() {
    if (state.draw.active && state.draw.points.length) {
      dropDraftPoint();
      return;
    }
    undo();
  }

  async function undo() {
    if (exportLocked() || deferHistory('undo') || $('undo-button').disabled) {
      return;
    }
    const id = state.currentId;
    const answer = await editRequest('/undo');
    if (answer) {
      // 되돌리기·다시 하기로 표본색·레시피가 바뀌었을 수 있으므로 표본색 때문에 거절된 분석의 오류 글을 지웁니다.
      // 지금 모자란 범주는 표본색 칸이 알립니다(재확인 N3)
      if (id && state.errors.some((item) => item.source === 'analyze' && item.imageId === id
          && SAMPLES_ERROR_CODES.has(item.code))) {
        dropSamplesErrors(id);
        renderNotices();
      }
      const text = answer.done_text ? '되돌렸습니다(' + answer.done_text + ').' : '되돌렸습니다.';
      toast(text);
      announce(text);
    }
  }

  async function redo() {
    if (exportLocked() || deferHistory('redo') || $('redo-button').disabled) {
      return;
    }
    const id = state.currentId;
    const answer = await editRequest('/redo');
    if (answer) {
      // 되돌리기·다시 하기로 표본색·레시피가 바뀌었을 수 있으므로 표본색 때문에 거절된 분석의 오류 글을 지웁니다.
      // 지금 모자란 범주는 표본색 칸이 알립니다(재확인 N3)
      if (id && state.errors.some((item) => item.source === 'analyze' && item.imageId === id
          && SAMPLES_ERROR_CODES.has(item.code))) {
        dropSamplesErrors(id);
        renderNotices();
      }
      const text = answer.done_text ? '다시 했습니다(' + answer.done_text + ').' : '다시 했습니다.';
      toast(text);
      announce(text);
    }
  }

  // ---------------------------------------------------------------------------
  // 내보내기(계획 8장)와 결과 폴더 열기
  // ---------------------------------------------------------------------------

  function leftOutItems(list) {
    return (list || []).map((item) => item.name + ': ' + item.reason + (item.advice ? ' ' + item.advice : ''));
  }

  /** 내보내지 않은 사진 알림의 줄(지금 상태로). 내보낼 때 분석하지 않았던 사진을 그 뒤에 분석했으면 그 줄의 할 일 문장만
      '이제 분석했습니다. 다시 내보내면 들어갑니다.'로 바꿉니다(Phase 8 P8-10). 알림 제목과 생기고 없어지는 때는 그대로입니다. */
  function leftOutItemsNow(list) {
    return (list || []).map((item) => {
      const img = item.id ? imageBrief(item.id) : null;
      if (img && item.statusThen !== 'analyzed' && img.status === 'analyzed' && !img.batch_error) {
        return item.name + ': ' + item.reason + ' ' + TEXT.leftOutNowAnalyzed;
      }
      return item.name + ': ' + item.reason + (item.advice ? ' ' + item.advice : '');
    });
  }

  /** 작업이 오류로 끝났을 때: 서버의 글·할 일·파일 이름을 빨강 글로 보입니다.
      이름이 겹쳐 못 내보낸 경우(same_name)에는 폴더마다 [이 폴더만 내보내기]를 붙입니다. */
  function exportFailed(error) {
    const actions = [];
    if (error.code === 'same_name' && Array.isArray(error.folders)) {
      for (const group of error.folders) {
        const name = baseName(group.folder);
        actions.push({
          label: '이 폴더만 내보내기',
          name: name + '(사진 ' + group.image_ids.length + '장)',
          aria: name + ' 폴더만 내보내기',
          run: () => startExport(group.image_ids),
        });
      }
    }
    const reread = rereadActions(error);
    // 바뀐 사진이 여럿이면 이름은 [다시 읽기] 버튼 옆에 하나씩 적습니다. 위에 목록으로 한 번 더 적지 않습니다(R1-06).
    const shown = reread.length > 1 ? Object.assign({}, error, {names: []}) : error;
    setError('export', shown, {actions: actions.concat(reread)});
  }

  /** 연 뒤에 원본 파일이 바뀐 사진(source_changed)에는 [다시 읽기]를 붙입니다(검증 U-02). 서버가 사진 번호를
      함께 보냈을 때만 붙입니다. 누르면 그 사진을 새로 읽고, 분석이 필요한 상태가 됩니다. */
  function rereadActions(error) {
    if (!error || error.code !== 'source_changed' || !Array.isArray(error.image_ids)) {
      return [];
    }
    return error.image_ids.map((id) => {
      const brief = imageBrief(id);
      const name = brief ? brief.name : '';
      // 사진이 하나면 이름은 오류 글에 이미 있습니다. 버튼 옆에 한 번 더 적지 않습니다.
      // 누른 버튼은 오류 글과 함께 사라집니다. 초점은 다음 할 일인 [분석]으로 옮깁니다(focus).
      return {label: TEXT.reread, name: error.image_ids.length > 1 ? name : '', rereadId: id,
              aria: (name ? name + ' ' : '') + TEXT.reread, run: () => rereadImage(id), focus: ['analyze-button']};
    });
  }

  /** 내보내기 오류 글에서 그 사진의 [다시 읽기]만 뺍니다. 다시 읽을 사진이 더 없으면 오류 글도 지웁니다.
      바뀐 사진이 여럿일 때 하나를 다시 읽어도 나머지 사진의 버튼은 남습니다(검증 R1-06). */
  function dropRereadAction(id) {
    state.errors = state.errors.filter((item) => {
      if (item.source !== 'export' || !item.actions.some((action) => action.rereadId === id)) {
        return true;
      }
      item.actions = item.actions.filter((action) => action.rereadId !== id);
      return item.actions.some((action) => action.rereadId);
    });
  }

  async function rereadImage(id) {
    if (!imageBrief(id) || exportLocked()) {
      return;
    }
    dropRereadAction(id);
    clearError('analyze', true);
    await selectImage(id, {reload: true});
    const next = $('analyze-button');
    if (!next.disabled && (!document.activeElement || document.activeElement === document.body)) {
      next.focus();            // 누른 버튼이 오류 글과 함께 사라졌습니다. 다음 할 일인 [분석]으로 초점을 옮깁니다
    }
  }

  /** POST /api/export 를 보내고 끝까지 따라갑니다. imageIds 를 주면 그 사진만 내보냅니다.
      definition 은 내보내기를 누를 때 화면이 보던 길이·폭 정의입니다(주지 않으면 지금 보는 정의. SG 화면 단계 C).
      서버는 그것이 'SG' 이고 내보낼 사진 모두에 SG 값이 있을 때만 SG 로 내보내 QA 그림에 SG 길이·폭 선을 넣고, 그 밖에는
      예전처럼 레시피 기본 정의로 내보냅니다. 결과표의 열 순서는 어느 쪽이든 같습니다. 분석이 끝난 뒤 이어서 내보낼 때도
      누를 때의 정의로 내보냅니다. */
  async function startExport(imageIds, definition) {
    if (frozenBy() === 'batch') { exportLocked(); return; }      // 모두 분석하는 중(DESIGN_P7 6.6)
    if (isBusy('export')) {
      return;
    }
    const shownDefinition = definition || state.definition || null;
    if (analysisRunning() || isBusy('analyze-request')) {
      // 지금 보는 사진의 분석이 돌고 있습니다. 누른 것을 말없이 버리지 않고, 분석이 끝나면 이어서 내보냅니다
      // (검증 R2-01). 처음 하는 분석일 수도 있으므로 '고친 값으로'라고 하지 않고 일어날 일만 한 문장으로 알립니다.
      // 분석이 실패하면 dropExportAfter 가 내보내지 않았다고 알립니다. 여러 번 눌러도 내보내기는 한 번입니다.
      state.exportAfter = {id: state.currentId, imageIds: imageIds || null};
      state.exportAfter.definition = shownDefinition;      // 누를 때 보던 정의로 이어서 내보냅니다(SG 화면 단계 C)
      toast(TEXT.exportAfterRunning);
      announce(TEXT.exportAfterRunning);
      return;
    }
    if (timers.has('settings')) {
      // 방금 고친 숫자가 아직 분석되지 않았습니다. 그 값으로 먼저 다시 분석하고, 끝나면 이어서 내보냅니다.
      // 누른 뜻이 내보내기이므로 다시 누르게 하지 않습니다. 무슨 일을 하는지는 바로 알립니다(검증 R1-02).
      state.exportAfter = {id: state.currentId, imageIds: imageIds || null};
      state.exportAfter.definition = shownDefinition;      // 누를 때 보던 정의로 이어서 내보냅니다(SG 화면 단계 C)
      flushDebounce('settings');
      if (isBusy('analyze-request') || analysisRunning()) {
        toast(TEXT.exportAfterAnalysis);
        announce(TEXT.exportAfterAnalysis);
        return;
      }
      state.exportAfter = null;      // 다시 분석이 시작되지 않았습니다. 아래에서 보내지 않은 설정이 남았는지 봅니다
    }
    // 보내지 않은 설정이 남은 사진이 있으면 내보내지 않습니다. 화면에 보이는 설정과 다른 값이 나가지 않게
    // 합니다(검증 R1-01). 분석을 누르면(또는 설정을 되돌리면) 풀립니다.
    const waiting = unsentImages(imageIds);
    if (waiting.length) {
      const others = waiting.some((img) => img.id !== state.currentId);
      setError('export-unsent', {message: TEXT.unsentMessage,
                                 advice: others ? TEXT.unsentAdviceOthers : TEXT.unsentAdvice,
                                 names: others ? waiting.map((img) => img.name) : []});
      return;
    }
    clearError('export-unsent', true);
    clearError('export-chain', true);
    clearError('export');
    clearNote('export', true);
    busyBegin('export');
    updateActions();
    renderLocks();
    let exported = false;
    try {
      let answer = null;
      try {
        const body = imageIds ? {image_ids: imageIds} : {};
        if (shownDefinition) {
          body.definition = shownDefinition;
        }
        answer = await request('POST', '/api/export', body);
      } catch (e) {
        reportError('export', e, {items: e instanceof ApiError ? leftOutItems(e.body.left_out) : []});
        return;
      }
      let job = null;
      try {
        job = await followJob(answer.job_id, 'export:' + answer.job_id);
      } catch (e) {
        reportError('export', e);
        return;
      }
      if (job.status === 'error') {
        exportFailed(job.error || {});
        return;
      }
      if (job.status !== 'done') {
        return;
      }
      const result = job.result || {};
      const leftOut = result.left_out || answer.left_out || [];
      result.left_out = leftOut;
      state.lastExport = result;
      renderExport();
      // 알림에 무엇을 내보냈는지 적습니다(검증 U-03): 사진 수, 물체 수, 빠진 사진 수, 분석하지 않아 들어가지 않은 수.
      const photos = (result.image_ids || answer.image_ids || []).length;
      let text = '사진 ' + photos + '장, 물체 ' + (isNumber(result.n_rows) ? result.n_rows : 0) + '개를 ' + TEXT.exported;
      if (leftOut.length) {
        text += ' ' + leftOut.length + '장은 빠졌습니다.';
      }
      if (exportRecipesText(result)) {
        text += ' ' + exportRecipesText(result) + '.';
      }
      // 빠진 사진(left_out, 모두 분석 실패 등)은 앞 글이 이미 셌으므로 다시 세지 않습니다(검증 재수정 U3)
      const leftIds = new Set(leftOut.map((item) => item.id));
      const notAnalyzed = imageIds ? 0
        : state.images.filter((img) => !leftIds.has(img.id) && (img.status === 'new' || img.status === 'ready')).length;
      if (notAnalyzed > 0) {
        text += ' 분석하지 않은 사진 ' + notAnalyzed + '장은 들어 있지 않습니다.';
      }
      toast(text);
      announce(text);
      if (leftOut.length) {
        // leftOut 에는 내보낼 때의 사진 상태를 함께 둡니다. 그 뒤 분석한 사진은 그 줄의 할 일만 바꿔 보입니다(P8-10)
        // 사진 수는 '장'으로 셉니다(잠깐 알림의 'N장은 빠졌습니다.'와 같게, Phase 8 P8-25)
        setNote('export', {title: '내보내지 않은 사진 ' + leftOut.length + '장', items: leftOutItems(leftOut), unit: '장',
                           leftOut: leftOut.map((item) => Object.assign({}, item,
                             {statusThen: item.status || (imageBrief(item.id) ? imageBrief(item.id).status : '')}))});
        // 빠진 사진의 까닭이 보이게 합니다: 좁은 화면이면 인스펙터를 열고, 그 글이 보이는 곳까지 올립니다.
        openInspectorForNotice();
        const shown = $('notice-list').querySelector('.notice[data-source="export"]');
        if (shown) {
          shown.scrollIntoView({block: 'nearest'});
        }
      } else {
        renderNotices();
      }
      exported = true;
    } finally {
      busyEnd('export');
      if (exported) {
        // 다음 할 일은 결과 폴더를 여는 것입니다. 초점이 [내보내기]에 있거나 없으면 [결과 폴더 열기]로 옮깁니다(U-05).
        const active = document.activeElement;
        const reveal = $('reveal-button');
        if ((!active || active === document.body || active === $('export-button')) && reveal.offsetParent !== null) {
          reveal.focus();
        }
      }
    }
  }

  /** 마지막 내보내기의 [결과 폴더 열기]: 서버가 만든 결과 폴더만 엽니다(번호로 가리킴). */
  async function revealExport() {
    const last = state.lastExport;
    if (!last || isBusy('reveal')) {
      return;
    }
    clearError('reveal');
    busyBegin('reveal');
    try {
      await request('POST', '/api/reveal', {export_id: last.export_id});
    } catch (e) {
      reportError('reveal', e, {items: e instanceof ApiError && e.body.folder ? [e.body.folder] : []});
    } finally {
      busyEnd('reveal');
    }
  }

  // ---------------------------------------------------------------------------
  // 사진 보기 잇기(viewer.js 의 window.PlantimgViewer). 없으면 사진 자리만 비고 나머지는 그대로 돌아갑니다.
  // ---------------------------------------------------------------------------

  function tileUrl(level, tx, ty) {
    const info = state.info || {};
    return '/api/images/' + encodeURIComponent(info.id || 'none') + '/tiles/' + level + '/' + tx + '_' + ty
      + '.jpg?v=' + encodeURIComponent(info.tile_version || '');
  }

  function onViewerZoom(zoom) {
    $('zoom-readout').textContent = isNumber(zoom) ? Math.round(zoom * 100) + ' %' : '';
  }

  /** viewer.js 의 onTileError: 사진 조각(타일)을 다시 받기까지 해도 끝내 받지 못했습니다.
      다른 창에서 다른 사진을 고르면 서버가 이 사진을 내려놓아 타일이 모두 409 가 됩니다(검증 P-04).
      같은 주소를 한 번 물어 서버의 글을 그대로 보이고 [다시 읽기]를 붙입니다. 목록에서 같은 사진을 다시 눌러도
      새로 읽습니다. 사진마다 한 번만 알립니다. */
  async function onViewerTileError(tile) {
    const id = state.currentId;
    if (!id || state.loadingId || state.offline || state.tilesFailed === id || !tile || !tile.url) {
      return;
    }
    state.tilesFailed = id;
    try {
      await request('GET', tile.url);
    } catch (e) {
      if (id !== state.currentId || state.tilesFailed !== id) {
        return;
      }
      const brief = imageBrief(id);
      const name = brief ? brief.name : '';
      reportError('tiles', e, {imageId: id,
                               actions: [{label: TEXT.reread, name: name, aria: (name ? name + ' ' : '') + TEXT.reread,
                                          run: () => selectImage(id)}]});
      return;
    }
    // 이제는 받을 수 있습니다(잠깐의 장애였습니다). 표시를 지우고 사진을 다시 그립니다.
    if (state.tilesFailed === id) {
      state.tilesFailed = null;
      viewerCall('retryTiles');
    }
  }

  function createViewer() {
    const api = window.PlantimgViewer;
    if (!api || typeof api.create !== 'function') {
      return;
    }
    try {
      viewer = api.create($('photo-view'), {
        tileUrl: tileUrl,
        onSelect: onViewerSelect,
        onHover: (label) => setRowHover(label === undefined ? null : label, true),
        onPoint: onViewerPoint,
        onZoom: onViewerZoom,
        onTileError: onViewerTileError,
      });
      viewerCall('setOptions', state.view);
    } catch (e) {
      console.error(e);
      viewer = null;
    }
  }

  function zoomStep(direction) {
    if (viewer && typeof viewer.zoomStep === 'function') {
      viewerCall('zoomStep', direction);
    } else {
      viewerCall('zoomBy', direction > 0 ? ZOOM_STEP : 1 / ZOOM_STEP);
    }
  }

  /** 윤곽·번호·뺀 물체 보기 버튼(누름 상태는 aria-pressed) */
  function toggleViewOption(button, name) {
    state.view[name] = !state.view[name];
    button.setAttribute('aria-pressed', state.view[name] ? 'true' : 'false');
    const options = {};
    options[name] = state.view[name];
    viewerCall('setOptions', options);
    if (name === 'outlines') {
      syncRegions();                 // 부분 영역도 윤곽과 함께 켜고 끕니다(검증 UI-P6-04)
      renderParts();
    }
  }

  // ---------------------------------------------------------------------------
  // 표 높이 조절(사진과 표 사이의 띠). 높이는 이 PC 의 브라우저에 기억합니다.
  // ---------------------------------------------------------------------------

  function tableHeightMax() {
    const room = $('work-area').clientHeight - $('view-tools').offsetHeight - $('table-splitter').offsetHeight
      - PHOTO_HEIGHT_MIN;
    return Math.max(TABLE_HEIGHT_MIN, room);
  }

  function setTableHeight(px, save) {
    const max = tableHeightMax();
    const height = Math.round(Math.max(TABLE_HEIGHT_MIN, Math.min(max, px)));
    $('table-pane').style.height = height + 'px';
    const splitter = $('table-splitter');
    splitter.setAttribute('aria-valuemin', String(TABLE_HEIGHT_MIN));
    splitter.setAttribute('aria-valuemax', String(max));
    splitter.setAttribute('aria-valuenow', String(height));
    splitter.setAttribute('aria-valuetext', '표 높이 ' + height + ' px');
    if (save) {
      tableHeightChosen = true;
      try {
        window.localStorage.setItem(TABLE_HEIGHT_KEY, String(height));
      } catch (e) {
        // 기억하지 못해도 쓰는 데는 지장이 없습니다
      }
    }
    return height;
  }

  /** 처음 표 높이: 280 px 과 창 높이의 35 % 가운데 작은 쪽입니다. 낮은 창에서 사진 자리가 좁아지지 않게
      합니다(검증 D-08). 쓰는 사람이 띠를 끌어 정한 높이가 있으면 그 값을 씁니다. */
  function defaultTableHeight() {
    return Math.min(TABLE_HEIGHT_DEFAULT, Math.round(window.innerHeight * TABLE_HEIGHT_SHARE));
  }

  function currentTableHeight() {
    const styled = parseFloat($('table-pane').style.height);
    return Number.isFinite(styled) ? styled : defaultTableHeight();
  }

  function restoreTableHeight() {
    let stored = NaN;
    try {
      stored = parseFloat(window.localStorage.getItem(TABLE_HEIGHT_KEY));
    } catch (e) {
      stored = NaN;
    }
    tableHeightChosen = Number.isFinite(stored);
    setTableHeight(tableHeightChosen ? stored : defaultTableHeight(), false);
  }

  /** 창 크기가 바뀌었을 때: 정해 둔 높이가 없으면 처음 높이를 새 창에 맞춰 다시 셉니다. */
  function onWindowResize() {
    setTableHeight(tableHeightChosen ? currentTableHeight() : defaultTableHeight(), false);
    keepCurrentFileInView(false);   // 창이 낮아져 지금 사진 줄이 사이드바 밖으로 밀리지 않게(P8-08)
  }

  function wireSplitter() {
    const splitter = $('table-splitter');
    let drag = null;
    splitter.addEventListener('pointerdown', (e) => {
      if (e.button !== 0) {
        return;
      }
      drag = {y: e.clientY, height: $('table-pane').offsetHeight};
      splitter.setPointerCapture(e.pointerId);
      document.body.classList.add('is-resizing');
      e.preventDefault();
    });
    splitter.addEventListener('pointermove', (e) => {
      if (drag) {
        setTableHeight(drag.height + (drag.y - e.clientY), false);
      }
    });
    const end = () => {
      if (!drag) {
        return;
      }
      drag = null;
      document.body.classList.remove('is-resizing');
      setTableHeight(currentTableHeight(), true);
    };
    splitter.addEventListener('pointerup', end);
    splitter.addEventListener('pointercancel', end);
    splitter.addEventListener('keydown', (e) => {
      const step = e.shiftKey ? 64 : 16;
      if (e.key === 'ArrowUp') {
        setTableHeight(currentTableHeight() + step, true);
      } else if (e.key === 'ArrowDown') {
        setTableHeight(currentTableHeight() - step, true);
      } else if (e.key === 'Home') {
        setTableHeight(tableHeightMax(), true);
      } else if (e.key === 'End') {
        setTableHeight(TABLE_HEIGHT_MIN, true);
      } else {
        return;
      }
      e.preventDefault();
    });
  }

  // ---------------------------------------------------------------------------
  // 단축키(계획 2.2·4장). 글자 입력칸에서는 Delete·Ctrl+Z 가 글자 편집으로 갑니다.
  // ---------------------------------------------------------------------------

  function onGlobalKey(e) {
    if (e.defaultPrevented) {
      return;
    }
    if (e.key === 'Escape') {
      // 열린 이름 칸(범주 더하기·이름 바꾸기·레시피 저장)이 있으면 그것을 닫고, 아니면 표본 찍기를 끝냅니다(Phase 5)
      const box = e.target && e.target.closest ? e.target.closest('#category-add-box, #category-rename-box, #recipe-save-box')
        : null;
      if (box) {
        e.preventDefault();
        if (box.id === 'recipe-save-box') {
          closeRecipeSave();
          $('recipe-save-button').focus();
        } else {
          closeCategoryBoxes();
          $('category-add-button').focus();
        }
        return;
      }
      if (state.samplePick.active) {
        e.preventDefault();
        leavePick(true);
        $('sample-pick-button').focus();
        return;
      }
      if (state.draw.active) {
        // 영역 그리기(Phase 6 설계 6.3): 그리던 점이 있으면 버리고, 없으면 그리기를 끝냅니다
        e.preventDefault();
        escapeDraw();
        if (!state.draw.active && canFocus($('region-draw-button'))) {
          $('region-draw-button').focus();
        }
        return;
      }
      if (state.ruler.active) {
        e.preventDefault();
        leaveRuler();
        $('scale-ruler-button').focus();
      } else if (state.boxSelect) {
        // 사각형 고르기(Phase 10 P10-5)를 끕니다. 고른 것은 그대로이고 초점도 옮기지 않습니다(끄던 사각형만 버리는 첫 Esc 는
        // viewer.js 가 먼저 받아 여기까지 오지 않습니다)
        e.preventDefault();
        leaveBox(false);
      } else if (document.body.classList.contains('inspector-open')) {
        e.preventDefault();
        setInspectorOpen(false);
        $('inspector-toggle').focus();
      }
      return;
    }
    const ctrl = e.ctrlKey || e.metaKey;
    const key = (e.key || '').toLowerCase();
    if (ctrl && !e.shiftKey && !e.altKey && (key === 's' || e.code === 'KeyS')) {
      // Ctrl+S: 내보내기(검증 U-12). 표에서 [내보내기]까지 Tab 을 여러 번 누르지 않아도 됩니다. 글자 입력칸에서도
      // 받습니다(브라우저의 '쪽 저장' 창이 뜨지 않게 합니다).
      // 지금 사진을 분석하는 동안에는 [내보내기] 버튼이 잠겨 있지만 Ctrl+S 는 받습니다. startExport 가 분석이 끝난
      // 뒤로 내보내기를 미루고 그렇게 알립니다(검증 R2-01).
      e.preventDefault();
      if (!$('export-button').disabled || (!isBusy('export') && (analysisRunning() || isBusy('analyze-request')))) {
        startExport();
      }
      return;
    }
    if (isTextField(e.target) || e.altKey) {
      return;
    }
    if (state.draw.active && state.draw.points.length) {
      // 영역 그리기(Phase 6 설계 6.3). 한글 입력기 조합 중의 Enter 는 닫기로 받지 않습니다(C-19)
      if (e.key === 'Enter' && !e.isComposing && !ctrl && !e.shiftKey) {
        e.preventDefault();
        closeDraft();
        return;
      }
      if ((e.key === 'Backspace' && !ctrl) || (ctrl && !e.shiftKey && (key === 'z' || e.code === 'KeyZ'))) {
        e.preventDefault();          // 그리던 점이 있는 동안 Ctrl+Z 는 서버 되돌리기가 아니라 마지막 꼭짓점 지우기입니다
        dropDraftPoint();
        return;
      }
    }
    if (e.key === 'Delete' && !ctrl) {
      if (state.selection.size) {
        e.preventDefault();
        excludeSelected();
      }
    } else if (ctrl && (key === 'z' || e.code === 'KeyZ')) {
      e.preventDefault();
      if (e.shiftKey) {
        redo();
      } else {
        undo();
      }
    } else if (ctrl && !e.shiftKey && (key === 'y' || e.code === 'KeyY')) {
      e.preventDefault();
      redo();
    }
  }

  // ---------------------------------------------------------------------------
  // 부분 영역(Phase 6, 설계 6.1~6.6): 배 재는 법, 영역 그리기, 사진 위 영역, 고른 물체 칸
  // 영역 요청은 postSamples 와 같은 꼴(판 번호·409·바쁨 표시)로 보내고, 닫은 다각형은 표본 찍기의 pickQueue 와 같은
  // 방식으로 앞 요청이 끝난 뒤 하나씩 보냅니다(새 순서 장치가 아닙니다).
  // ---------------------------------------------------------------------------

  const CLOSE_FIRST_PX = 8;        // 첫 꼭짓점 가까이를 누르면 닫습니다(CSS px, 설계 6.3)
  const CLOSE_REPEAT_PX = 4;       // 마지막 꼭짓점을 다시 누르면(두 번 누름) 닫습니다(CSS px)
  const REGION_QUEUE_MAX = 5;      // 앞 영역을 저장하는 동안 닫아 둘 수 있는 다각형 수(설계 4.6)
  const REGION_VERTEX_MAX = 300000;   // 사진 위에 그리는 꼭짓점 상한(viewer.js·서버 MAX_PART_OUTLINE_VERTICES 와 같음)
  const REGION_CLIP_WARN = 0.8;    // 그린 영역 가운데 낟알 안에 든 몫이 이보다 작으면 알립니다(C-09)
  // 'loaded': 저장해 둔 영역을 읽은 것과 배 재는 법을 직접 그리기로 둔 것을 알립니다(검증 UI-P6-05)
  const REGION_FILE_NOTE_STATES = new Set(['failed', 'blocked', 'mismatch', 'in_source', 'duplicate', 'loaded_some',
    'loaded']);
  const regionQueue = [];          // [{imageId, points}]
  let regionDraining = false;      // 닫은 다각형을 차례로 보내는 중
  let analysisAfterRegions = null; // 영역 요청이 끝난 뒤 시작할 분석의 사진 id(설계 4.6: 분석이 옛 판 번호로 나가지 않게)
  let regionsKeyShown = null;      // viewer 에 마지막으로 넘긴 부분 영역(같은 것이면 다시 넘기지 않음)
  let regionsSkipped = 0;          // 꼭짓점 상한 때문에 사진 위에 그리지 않은 영역 수(C-12)
  let partRowsSeq = 0;             // 행의 부분 영역 정보(조각 수 등)를 다시 받는 요청의 차례

  function infoParts() {
    return state.info && state.info.parts ? state.info.parts : null;
  }

  function resultParts() {
    return state.result && state.result.parts ? state.result.parts : null;
  }

  /** 영역을 그릴 수 있는 사진인지(설계 6.1·3.11): 배 면적비로 분석했고, 지금 레시피가 같고, 배를 직접 그리기로 잽니다. */
  function canDraw() {
    const p = infoParts();
    const info = state.info;
    return Boolean(p && info && info.loaded && info.analyzed && p.analysis_kind === 'embryo' && !p.recipe_stale
      && p.kind === 'embryo' && p.source === 'draw');
  }

  /** 영역 그리기를 켤 수 없는 다른 요청 중(설계 4.6). 영역 요청 중에는 켤 수 있습니다(닫은 다각형은 대기열로 감). */
  function drawBlocked() {
    return analysisRunning() || isBusy('analyze-request') || isBusy('samples') || pickDraining
      || isBusy('recipe-change') || isBusy('edit') || Boolean(state.loadingId);
  }

  /** 영역 단추(배 재는 법·지우기)를 잠그는 때: 다른 요청 중, 영역 요청 중, 내보내는 중(설계 4.6). */
  function partsLocked() {
    return drawBlocked() || isBusy('regions') || regionDraining || frozenBy() !== '';
  }

  /** 부분 영역 안내 줄을 잠깐 바꿉니다(닫을 수 없는 까닭 등). 다음 꼭짓점을 찍으면 지웁니다. */
  function showPartsHint(text) {
    state.partsHint = text;
    announce(text);
    renderParts();
  }

  function draftGuide(p) {
    if (p.recipe_stale && p.analysis_kind === 'embryo') {
      return TEXT.partsGuideStale;
    }
    if (p.kind !== 'embryo') {
      return '';
    }
    if (p.source === 'color') {
      return TEXT.partsGuideColor;
    }
    if (!state.info.analyzed || p.analysis_kind !== 'embryo') {
      return TEXT.partsGuideDrawNotAnalyzed;
    }
    const rp = resultParts();
    const count = TEXT.regionCount(rp && Array.isArray(rp.regions) ? rp.regions.length : 0);
    if (state.draw.active && state.draw.points.length) {
      return TEXT.draftPoints(state.draw.points.length) + ' ' + count;
    }
    if (frozenBy() === 'batch') {
      return TEXT.partsGuideBatch + ' ' + count;   // 도는 동안 [영역 그리기]는 잠겨 있습니다(RV-3)
    }
    return TEXT.partsGuideDraw + ' ' + count;
  }

  /** '부분 영역' 칸을 그립니다(설계 6.1·6.2). state.info.parts 가 있을 때만 보입니다. */
  function renderParts() {
    const box = $('parts-box');
    const p = infoParts();
    const show = Boolean(p) && Boolean(state.info && state.info.loaded);
    // 칸을 숨기기 전에 봅니다: 되돌리기로 레시피가 부분 영역 레시피가 아니게 되면 칸이 숨는데, 그때도 그리기를
    // 끝내야 사진 누르기가 꼭짓점이 되지 않습니다(검증 UI-P6-01)
    if (state.draw.active && !canDraw()) {
      leaveDraw();                   // 배 재는 법·레시피가 바뀌었습니다(되돌리기 등). 그리던 점은 버리고 알립니다
      return;                        // leaveDraw 가 다시 그립니다
    }
    // 모두 분석이 시작되면 찍은 점이 없는 그리기를 끝냅니다. 도는 동안 사진을 눌러도 꼭짓점이 찍히지 않고, [영역 그리기]
    // 단추도 잠긴 채 보입니다(검증 재수정 U6). 찍은 점이 있으면(다른 창에서 시작함) 점을 지키려고 그대로 둡니다
    if (state.draw.active && !state.draw.points.length && frozenBy() === 'batch') {
      leaveDraw();
      return;
    }
    box.hidden = !show;
    if (!show) {
      $('region-draw-button').setAttribute('aria-pressed', 'false');   // 숨은 칸에 눌린 표시를 남기지 않습니다
      $('region-draw-button').classList.remove('is-active');
      return;
    }
    if (state.partsHint === TEXT.regionExportLocked && !isBusy('export')) {
      state.partsHint = null;        // 내보내기가 끝났으면 '닫을 수 없음' 안내를 거둡니다
    }
    const rp = resultParts();
    const embryoNow = p.kind === 'embryo';
    const embryoAnalysis = p.analysis_kind === 'embryo';
    const lumen = p.kind === 'lumen' || p.analysis_kind === 'lumen';
    const guide = state.partsHint || (lumen && !embryoNow ? '' : draftGuide(p));
    setText($('parts-guide'), guide);
    $('parts-guide').hidden = !guide;
    $('embryo-controls').hidden = !(embryoNow || embryoAnalysis);
    $('lumen-note').hidden = !lumen;
    setText($('area-ratio-help-text'), lumen && !embryoNow ? TEXT.lumenRatioHelp : TEXT.areaRatioHelp);
    const error = $('parts-error');
    setText(error, state.partsError || '');
    error.hidden = !state.partsError;

    const locked = partsLocked();
    const sourceGroup = $('part-source-control');
    setSegmented(sourceGroup, embryoNow ? p.source : null);
    for (const item of sourceGroup.querySelectorAll('.seg')) {
      setDisabled(item, !embryoNow || locked, ['photo-view']);
    }
    const drawing = embryoNow && p.source === 'draw';
    $('draw-tools').hidden = !drawing;
    const drawHint = $('draw-samples-hint');
    setText(drawHint, drawing ? TEXT.drawSamplesHint : '');
    drawHint.hidden = !drawing;
    $('region-brush-note').hidden = !drawing;
    const drawButton = $('region-draw-button');
    drawButton.setAttribute('aria-pressed', state.draw.active ? 'true' : 'false');
    drawButton.classList.toggle('is-active', state.draw.active);
    // 그리는 중이면 끌 수 있게 둡니다(내보내기 잠금은 그리기를 끝내지 않음, C-07)
    setDisabled(drawButton, !state.draw.active && (!canDraw() || drawBlocked() || frozenBy() !== ''), ['photo-view']);

    const regions = rp && Array.isArray(rp.regions) ? rp.regions : [];
    const counts = (rp && rp.counts) || {};
    const clearRow = drawing && embryoAnalysis && !p.recipe_stale && Boolean(state.info.analyzed);
    $('region-clear-row').hidden = !clearRow;
    const selected = new Set(selectedLabels());
    const selectedHas = regions.some((r) => r.object !== null && selected.has(r.object));
    setDisabled($('region-clear-selected-button'), locked || !selectedHas, ['region-clear-all-button']);
    const orphans = Number(counts.orphans || p.n_orphans || 0);
    $('region-clear-orphans-button').hidden = !(orphans >= 1);
    setDisabled($('region-clear-orphans-button'), locked || orphans < 1, ['region-clear-all-button']);
    setDisabled($('region-clear-all-button'), locked || !regions.length, ['region-draw-button']);

    const notes = [];
    const file = (rp && rp.region_file) || p.region_file;
    if (embryoNow || embryoAnalysis) {
      if (file && REGION_FILE_NOTE_STATES.has(file.state) && file.message) {
        notes.push(file.message);
      }
      if (regionsSkipped) {
        notes.push(TEXT.regionsNotDrawn(regionsSkipped));
      }
    }
    const fileNote = $('region-file-note');
    setText(fileNote, notes.join(' '));
    fileNote.hidden = !notes.length;
  }

  /** 사진 위에 부분 영역을 넘깁니다(설계 6.4): 색으로·줄기 단면은 parts.outlines, 직접 그리기는 parts.regions.
      꼭짓점 합이 상한을 넘으면 넘는 다각형은 넘기지 않고 부분 영역 칸에 그 수를 알립니다(말없이 버리지 않음, C-12). */
  function syncRegions() {
    const rp = resultParts();
    let polygons = [];
    // [윤곽]을 끄면 계측 선처럼 부분 영역도 함께 끕니다. 그린 배 경계 아래 원래 색을 채움 없이 볼 수 있게 합니다
    // (검증 UI-P6-04, DESIGN 2.4 '윤곽 표시를 끄면 함께 끄고')
    if (rp && state.view.outlines) {
      if (rp.kind === 'embryo' && rp.source === 'draw') {
        polygons = (rp.regions || []).map((r) => r.points);
      } else {
        for (const label of Object.keys(rp.outlines || {})) {
          polygons.push(...(rp.outlines[label] || []));
        }
      }
    }
    let total = 0;
    let skipped = 0;
    const shown = [];
    for (const points of polygons) {
      if (!Array.isArray(points) || points.length < 3) {
        continue;
      }
      if (total + points.length > REGION_VERTEX_MAX) {
        skipped += 1;
        continue;
      }
      total += points.length;
      shown.push({points: points});
    }
    regionsSkipped = skipped;
    if (shown.length === 0 && regionsKeyShown === null) {
      return;
    }
    // 같은 목록(같은 배열들)이면 다시 넘기지 않습니다. 배열을 새로 받으면(답마다) 넘깁니다.
    const key = shown.length ? shown : null;
    if (key && regionsKeyShown && key.length === regionsKeyShown.length
        && key.every((item, i) => item.points === regionsKeyShown[i].points)) {
      return;
    }
    regionsKeyShown = key;
    viewerCall('setOptions', {regions: key ? shown : []});
  }

  /** 그리는 중인 다각형을 viewer 에 넘깁니다. */
  function syncDraft() {
    const points = state.draw.points;
    viewerCall('setOptions', {regionDraft: state.draw.active && points.length ? {points: points.slice()} : null});
    renderBatch();      // 그리던 점이 있으면 [모두 분석]을 잠그고 까닭을 보입니다(batchStartLock, 검증 재수정 U5)
  }

  /** 결과를 받을 때(adoptResult): 사진 위 영역과 주의 목록의 바탕(부분 영역 경고를 뺀 목록)을 적어 둡니다. */
  function adoptPartsResult(result) {
    const rp = result && result.parts ? result.parts : null;
    const warnings = result && Array.isArray(result.warnings) ? result.warnings : [];
    const n = rp && Array.isArray(rp.warnings) ? rp.warnings.length : 0;
    // 서버는 부분 영역 경고를 /result 의 warnings 맨 끝에 붙입니다(설계 4.5). 영역 답이 오면 그 끝만 바꿉니다.
    state.partsBaseWarnings = warnings.slice(0, warnings.length - n);
    regionsKeyShown = null;          // 사진을 다시 받았으면 viewer 가 영역을 비웠을 수 있으므로 늘 다시 넘깁니다
    syncRegions();
    renderParts();
  }

  /** 표에 늘 보이는 부분 영역 열(tableColumns 가 정함, 설계 5.2) */
  function partTableColumns() {
    if (!state.result) {
      return [];
    }
    return tableColumns().filter((spec) => spec.column && spec.column.source === 'part').map((spec) => spec.column);
  }

  // -- 영역 그리기(설계 6.3) -------------------------------------------------------------

  /** [영역 그리기]: 사진을 누르면 꼭짓점이 찍히는 방식으로 바꿉니다. 자로 정하기·표본 찍기와 함께 켜지지 않습니다. */
  function enterDraw() {
    if (state.draw.active) {
      leaveDraw();
      return;
    }
    if (!viewer || !canDraw() || drawBlocked() || exportLocked()) {
      return;
    }
    leaveRuler();
    leavePick(false);
    leaveBox(true);                  // 사각형 고르기와 함께 켜지지 않습니다(Phase 10 P10-5)
    state.draw = {active: true, points: []};
    state.partsHint = null;
    state.partsError = null;
    viewerCall('setMode', 'points');
    syncDraft();
    renderParts();
    announce(TEXT.drawStarted);
  }

  /** 영역 그리기를 끝냅니다. 그리던 점과 기다리던 다각형은 버리고, 버린 것이 있으면 알립니다(C-07). */
  function leaveDraw() {
    if (!state.draw.active) {
      return;
    }
    const dropped = state.draw.points.length > 0 || regionQueue.length > 0;
    state.draw = {active: false, points: []};
    regionQueue.length = 0;
    state.partsHint = null;
    if (!state.ruler.active && !state.samplePick.active) {
      viewerCall('setMode', 'pan');
    }
    syncDraft();
    announce(dropped ? TEXT.regionDiscarded : TEXT.drawEnded);
    renderParts();
  }

  /** 두 원본 좌표의 화면 거리(CSS px)가 limit 이하인지. viewer 가 값을 주지 않으면 거리 판정을 하지 않습니다(C-06). */
  function nearOnScreen(p, x, y, limit) {
    const a = viewerCall('imageToScreen', p[0], p[1]);
    const b = viewerCall('imageToScreen', x, y);
    const ok = (v) => Array.isArray(v) && v.length === 2 && Number.isFinite(v[0]) && Number.isFinite(v[1]);
    if (!ok(a) || !ok(b)) {
      return false;
    }
    return Math.hypot(a[0] - b[0], a[1] - b[1]) <= limit;
  }

  /** 사진을 누른 자리: 첫 꼭짓점·마지막 꼭짓점 가까이면 닫고, 아니면 꼭짓점을 더합니다. */
  function addDraftPoint(x, y) {
    if (!Number.isFinite(x) || !Number.isFinite(y)) {
      return;
    }
    if (frozenBy() === 'batch') {
      showPartsHint(TEXT.batchBusy);   // 모두 분석하는 중에는 영역을 그리지 않습니다(DESIGN_P7 6.6, 검증 재수정 U6)
      return;
    }
    state.partsHint = null;
    const points = state.draw.points;
    if (points.length && (nearOnScreen(points[0], x, y, CLOSE_FIRST_PX)
        || nearOnScreen(points[points.length - 1], x, y, CLOSE_REPEAT_PX))) {
      closeDraft();
      return;
    }
    points.push([x, y]);
    syncDraft();
    renderParts();
    announce(TEXT.draftPoints(points.length));
  }

  /** 마지막 꼭짓점 하나를 지웁니다(Backspace, 그리는 중의 Ctrl+Z). */
  function dropDraftPoint() {
    if (!state.draw.points.length) {
      return;
    }
    state.draw.points.pop();
    state.partsHint = null;
    syncDraft();
    renderParts();
    announce(state.draw.points.length ? TEXT.draftPoints(state.draw.points.length) : TEXT.regionDiscarded);
  }

  /** Esc: 그리던 점이 있으면 버리고, 없으면 그리기를 끝냅니다. */
  function escapeDraw() {
    if (state.draw.points.length) {
      state.draw.points = [];
      state.partsHint = null;
      syncDraft();
      renderParts();
      announce(TEXT.regionDiscarded);
      return;
    }
    leaveDraw();
  }

  /** 그리던 다각형을 닫아 보냅니다. 닫을 수 없는 때(점이 모자람·내보내는 중·대기열이 가득 참·다른 요청 중)에는
      점을 그대로 두고 까닭을 알립니다(C-07). */
  function closeDraft() {
    const points = state.draw.points;
    if (points.length < 3) {
      showPartsHint(TEXT.regionTooFew);
      return;
    }
    if (frozenBy() === 'batch') {
      showPartsHint(TEXT.batchBusy);     // 모두 분석하는 중: 까닭이 내보내기가 아니므로 그 글을 씁니다(DESIGN_P7 6.6)
      return;
    }
    if (isBusy('export')) {
      showPartsHint(TEXT.regionExportLocked);
      return;
    }
    if (regionDraining) {
      if (regionQueue.length >= REGION_QUEUE_MAX) {
        showPartsHint(TEXT.regionBusy);
        return;
      }
    } else if (isBusy('regions')) {
      showPartsHint(TEXT.regionBusy);
      return;
    } else if (drawBlocked()) {
      showPartsHint(TEXT.regionWait);
      return;
    }
    const item = {imageId: state.currentId, points: points.slice()};
    state.draw.points = [];
    state.partsHint = null;
    syncDraft();
    if (regionDraining) {
      regionQueue.push(item);
      announce(TEXT.regionQueued(regionQueue.length));
      renderParts();
      return;
    }
    drainRegions(item);
  }

  /** 닫은 다각형을 하나씩 보냅니다. 사진을 옮기거나 그리기를 끝내거나 요청이 실패하면 남은 것은 버립니다. */
  async function drainRegions(first) {
    regionDraining = true;
    renderRegionLocks();             // 영역을 보내는 동안 레시피 목록·표본색 칸을 잠급니다(recipeLocked·samplesLocked)
    try {
      let next = first;
      while (next) {
        // 내보내는 동안에는 보내지 않고 기다립니다(내보낸 파일과 화면이 달라지지 않게, 검증 P-03)
        while (isBusy('export') && next.imageId === state.currentId && state.draw.active) {
          await sleep(POLL_MS);
        }
        if (next.imageId !== state.currentId || !state.draw.active) {
          regionQueue.length = 0;
          break;
        }
        const answer = await postRegions({action: 'add', points: next.points});
        if (!answer) {
          if (regionQueue.length) {
            announce(TEXT.regionDiscarded);
          }
          regionQueue.length = 0;    // 실패한 뒤의 다각형은 보내지 않습니다(오류 글은 부분 영역 칸에 있음)
          deferredHistory = null;
          break;
        }
        next = regionQueue.shift() || null;
      }
    } finally {
      regionDraining = false;
      regionQueue.length = 0;
    }
    renderRegionLocks();             // 잠금을 풀어 다시 그립니다(busyEnd 의 다시 그리기, 재수정 UI-01 과 같은 규칙)
    runDeferredHistory();
    runAnalysisAfterRegions();
  }

  /** 영역 요청의 잠금이 바뀐 칸을 다시 그립니다: 레시피 목록·표본색 칸·레시피 저장·[분석]·부분 영역 칸. */
  function renderRegionLocks() {
    renderRecipeList();
    if (state.info && state.info.settings) {
      renderRecipeMismatch();
      renderSamples();
      renderRecipeSave();
    }
    renderParts();
    updateActions();
  }

  /** 영역 요청을 기다리느라 미룬 분석을 시작합니다. */
  function runAnalysisAfterRegions() {
    const id = analysisAfterRegions;
    if (!id || regionDraining || isBusy('regions')) {
      return;
    }
    analysisAfterRegions = null;
    if (id === state.currentId) {
      startAnalysis(id);
    }
  }

  /** POST /api/images/<id>/regions(설계 4.1). 답을 applyPartsAnswer 로 받아들입니다. 돌려주는 값: 답 또는 null */
  async function postRegions(body) {
    const id = state.currentId;
    if (!id || !state.info || isBusy('regions') || frozenBy() !== '') {
      if (frozenBy() === 'batch') {
        exportLocked();      // 모두 분석하는 중: 까닭을 알립니다(DESIGN_P7 6.6 표 postRegions)
      }
      return null;
    }
    state.partsError = null;
    busyBegin('regions');
    renderRegionLocks();             // 영역 요청이 가는 동안 레시피·표본·분석 단추를 잠근 모습으로 그립니다
    let answer = null;
    try {
      answer = await request('POST', '/api/images/' + encodeURIComponent(id) + '/regions',
        Object.assign({base_version: state.version}, body));
    } catch (e) {
      if (e instanceof ApiError && e.code === 'version_conflict') {
        await adoptConflict(e);
      }
      if (id === state.currentId && !(e instanceof NetworkError)) {
        state.partsError = e instanceof ApiError ? e.message + (e.advice ? ' ' + e.advice : '')
          : TEXT.fallbackMessage + ' ' + TEXT.fallbackAdvice;
        announce(state.partsError);
      }
      if (!regionDraining) {
        deferredHistory = null;      // 실패한 뒤에는 미뤄 둔 되돌리기를 하지 않습니다(표본과 같음)
      }
      busyEnd('regions');            // 오류 글을 넣은 뒤에 풀어, 잠금이 풀린 칸에 오류 글이 함께 보입니다(재수정 UI-01)
      if (!regionDraining) {
        runAnalysisAfterRegions();
      }
      return null;
    }
    if (id === state.currentId) {
      applyPartsAnswer(answer, body);
    }
    busyEnd('regions');
    if (!regionDraining) {
      runDeferredHistory();
      runAnalysisAfterRegions();
    }
    return answer;
  }

  /** 영역 답과 되돌리기·다시 하기 답(regions·parts·values·region_file)을 화면에 받아들입니다(설계 6.3, C-07). */
  function applyPartsAnswer(answer, body) {
    const action = body ? body.action : null;
    const before = resultParts();
    const orphansBefore = before && before.counts ? Number(before.counts.orphans || 0) : 0;
    state.version = Math.max(state.version, answer.version);
    state.history = answer.history || state.history;
    const info = state.info;
    let statusChanged = false;
    if (info) {
      info.version = answer.version;
      info.history = answer.history || info.history;
      statusChanged = Boolean(answer.status) && answer.status !== info.status;
      info.status = answer.status || info.status;
      if (answer.settings) {
        info.settings = answer.settings;
      }
      if (info.parts) {
        if (answer.parts && answer.parts.source) {
          info.parts.source = answer.parts.source;
        } else if (action === 'set_source' && typeof body.source === 'string') {
          info.parts.source = body.source;
        }
        if (Array.isArray(answer.regions)) {
          info.parts.n_regions = answer.regions.length;
        }
        if (answer.parts && answer.parts.counts) {
          info.parts.n_orphans = answer.parts.counts.orphans || 0;
        }
        if ('region_file' in answer) {
          info.parts.region_file = answer.region_file;
        }
      }
    }
    const result = state.result;
    const changedLabels = [];
    if (result) {
      result.version = Math.max(result.version || 0, answer.version);
      if (answer.summary) {
        result.summary = answer.summary;
      }
      if (answer.parts) {
        // 답의 parts 를 받아들입니다. 윤곽은 영역 답에 없으므로(설계 4.2) 지금 것을 둡니다.
        const old = result.parts || {};
        const parts = Object.assign({}, answer.parts);
        if (!('outlines' in answer.parts)) {
          parts.outlines = old.outlines || {};
        }
        result.parts = parts;
        result.warnings = (state.partsBaseWarnings || []).concat(parts.warnings || []);
        const owners = new Map();
        for (const r of parts.regions || []) {
          if (r.object !== null && r.object !== undefined) {
            owners.set(r.object, (owners.get(r.object) || 0) + 1);
          }
        }
        const values = answer.values || {};
        for (const row of result.rows) {
          const v = values[String(row.label)];
          if (!v) {
            continue;
          }
          let changed = false;
          for (const key of Object.keys(v)) {
            if (row.values[key] !== v[key]) {
              changed = true;
            }
            row.values[key] = v[key];
          }
          if (row.part && parts.kind === 'embryo') {
            row.part.regions = owners.get(row.label) || 0;
            const area = v['part:embryo_area'];
            row.part.has_part = isNumber(area) && area > 0;
          }
          if (changed) {
            changedLabels.push(row.label);
          }
        }
      }
    }
    syncRegions();
    // 알림: 서버의 done_text, 영역을 더했으면 그 물체의 배면적비, 낟알 밖으로 많이 잘렸으면 그 몫(C-09)
    const texts = [];
    if (action === 'add' && Array.isArray(answer.regions) && answer.regions.length) {
      const added = answer.regions[answer.regions.length - 1];
      const row = added && added.object !== null ? state.rowByLabel.get(added.object) : null;
      const column = state.result ? state.result.columns.find((c) => c.key === 'part:embryo_pct') : null;
      if (row && column) {
        texts.push(TEXT.regionAdded(row.label, fmt(row.values['part:embryo_pct'], column.digits)));
      } else if (answer.done_text) {
        texts.push(answer.done_text);
      }
      const clip = answer.region_clip;
      if (clip && clip.filled_px > 0 && clip.kept_px / clip.filled_px < REGION_CLIP_WARN) {
        // 다른 물체에 걸쳐 잘렸으면 그 까닭을, 배경으로만 잘렸으면 '배' 범주 표본 안내를 냅니다(검증 UI-P6-03)
        const pct = fmt(100 * clip.kept_px / clip.filled_px, 0);
        texts.push(Number(clip.others_px) > 0 ? TEXT.regionClippedOthers(pct) : TEXT.regionClipped(pct));
      }
    } else if (action === 'set_source') {
      texts.push(body.source === 'draw' ? TEXT.sourceDraw : TEXT.sourceColor);
    } else if (action === 'clear_orphans') {
      texts.push(TEXT.orphansCleared(orphansBefore));
    } else if (action === 'clear_objects' || action === 'clear_all' || action === 'remove') {
      texts.push(TEXT.regionCleared);
    }
    if (texts.length) {
      announce(texts.join(' '));
    }
    // 표의 부분 영역 칸만 고칩니다(행을 다시 만들지 않음). 조각 수 등 행의 부분 영역 정보는 결과를 다시 받아 맞춥니다.
    for (const label of changedLabels) {
      updatePartCells(label);
    }
    if (changedLabels.length) {
      refreshRowParts(changedLabels);
    }
    renderSummary();
    renderSelected();
    renderNotices();
    renderRegionLocks();
    if (statusChanged) {
      refreshList();
    }
  }

  /** 표의 그 행에서 부분 영역 칸의 글을 고칩니다. */
  function updatePartCells(label) {
    const entry = state.rowEls.get(label);
    const row = state.rowByLabel.get(label);
    if (!entry || !row) {
      return;
    }
    const specs = tableColumns();
    specs.forEach((spec, i) => {
      if (spec.column && spec.column.source === 'part') {
        const td = entry.tr.children[i];
        if (td) {
          td.textContent = fmt(row.values[spec.column.key], spec.column.digits);
        }
      }
    });
  }

  /** 값이 바뀐 행의 부분 영역 정보(배 조각 수·가장 큰 조각 밖 몫)를 /result 에서 다시 받습니다. 영역 답에는 이것이
      없습니다(설계 4.2). 그 사이에 판이 바뀌었으면 버립니다. 받지 못하면 그 줄을 보이지 않습니다. */
  async function refreshRowParts(labels) {
    const id = state.currentId;
    const version = state.version;
    const seq = ++partRowsSeq;
    for (const label of labels) {
      const row = state.rowByLabel.get(label);
      if (row && row.part) {
        row.part.pieces = null;
        row.part.outside_pct = null;
      }
    }
    let result = null;
    try {
      result = await request('GET', '/api/images/' + encodeURIComponent(id) + '/result');
    } catch (e) {
      return;
    }
    if (seq !== partRowsSeq || id !== state.currentId || !state.result || result.version !== version
        || state.version !== version || result.analysis_id !== state.result.analysis_id) {
      return;
    }
    for (const fresh of result.rows || []) {
      const row = state.rowByLabel.get(fresh.label);
      if (row && fresh.part) {
        row.part = fresh.part;
      }
    }
    renderSelected();
  }

  /** 배 재는 법 구획 버튼 [색으로 | 직접 그리기]를 만듭니다(설계 6.2 의 꼴: radiogroup 안의 radio). 정의 고르기처럼
      app.js 가 만듭니다. 처음 HTML 의 구획 버튼 묶음은 기존 정적 시험이 셋으로 잽니다. */
  function buildPartSourceControl() {
    const group = $('part-source-control');
    group.setAttribute('role', 'radiogroup');
    for (const [value, name] of [['color', '색으로'], ['draw', '직접 그리기']]) {
      group.append(el('button', {type: 'button', class: 'seg', role: 'radio', 'aria-checked': 'false', tabindex: '-1',
        dataset: {value: value}}, name));
    }
  }

  /** 배 재는 법 단추(설계 6.3): set_source 를 보냅니다. 레시피·배 재는 법을 바꾸면 그리기를 끝냅니다. */
  async function setPartSource(value) {
    const p = infoParts();
    if (!p || p.kind !== 'embryo' || p.source === value || partsLocked()) {
      return;
    }
    leaveDraw();
    await postRegions({action: 'set_source', source: value});
  }

  async function clearRegions(action) {
    if (partsLocked()) {
      return;
    }
    const body = {action: action};
    if (action === 'clear_objects') {
      const rp = resultParts();
      const selected = new Set(selectedLabels());
      const labels = Array.from(new Set(((rp && rp.regions) || []).filter((r) => r.object !== null
        && selected.has(r.object)).map((r) => r.object))).sort((a, b) => a - b);
      if (!labels.length) {
        return;
      }
      body.labels = labels;
    }
    await postRegions(body);
  }

  /** '고른 물체' 칸의 부분 영역 줄(설계 6.5): 그 kind 의 모든 부분 영역 열, 조각 수, 그리지 않음, 강 없음. */
  function selectedPartsNodes(row) {
    const result = state.result;
    const rp = resultParts();
    const columns = result.columns.filter((c) => c.source === 'part');
    if (!columns.length) {
      return [];
    }
    const out = [el('div', {class: 'small-head', text: TEXT.partsHead}), valueList(columns, row)];
    const part = row.part || {};
    if (rp && rp.kind === 'embryo') {
      if ((part.pieces || 0) >= 2) {
        out.push(el('p', {class: 'note', text: TEXT.embryoPieces(part.pieces, fmt(part.outside_pct, 2))}));
      }
      if (rp.source === 'draw' && !part.regions) {
        out.push(el('p', {class: 'note', text: TEXT.noRegionOnObject}));
      }
    } else if (rp && rp.kind === 'lumen' && part.lumen_found === false) {
      out.push(el('p', {class: 'note', text: TEXT.lumenNotFound}));
    }
    return out;
  }

  // ---------------------------------------------------------------------------
  // 사건 잇기
  // ---------------------------------------------------------------------------

  function on(id, type, handler) {
    $(id).addEventListener(type, handler);
  }

  function onEnter(id, handler) {
    on(id, 'keydown', (e) => {
      if (e.key === 'Enter' && !e.isComposing) {
        e.preventDefault();
        handler();
      }
    });
  }

  function wire() {
    // 열기
    on('open-files-button', 'click', () => openDialog('files'));
    on('open-folder-button', 'click', () => openDialog('folder'));
    on('empty-open-files-button', 'click', () => openDialog('files'));
    on('empty-open-folder-button', 'click', () => openDialog('folder'));
    for (const id of ['path-input', 'empty-path-input']) {
      on(id, 'keydown', onPathKey);
      on(id, 'input', (e) => fitPathInput(e.currentTarget));
    }
    window.addEventListener('dragover', onDragOver);
    window.addEventListener('drop', onDrop);
    // 범례 띠의 높이가 바뀌면 사진 보기 자리를 다시 맞춥니다(재수정 UI-03)
    if (typeof window.ResizeObserver === 'function') {
      new window.ResizeObserver(() => syncLegendSpace()).observe($('category-legend'));
      // 표 칸의 폭이 바뀌면(창 폭, 인스펙터 접힘) 표 도구 줄을 다시 맞춥니다(재수정 2차 V2-01). 표 칸의 높이는 표 도구 줄과
      // 상관없이 정해지므로(app.css .table-pane) 맞추는 일이 이 관찰을 다시 부르지 않습니다.
      new window.ResizeObserver(() => fitTableTools(false)).observe($('table-pane'));
    } else {
      window.addEventListener('resize', () => fitTableTools(false));
    }
    // 글꼴(Pretendard)을 다 받으면 글 폭이 바뀌므로 다시 잽니다
    if (document.fonts && typeof document.fonts.addEventListener === 'function') {
      document.fonts.addEventListener('loadingdone', () => fitTableTools(true));
    }

    // 사진 목록
    on('file-list', 'click', (e) => {
      const remove = e.target.closest('.file-remove');
      if (remove) {
        removeImage(remove.dataset.imageId);
        return;
      }
      const item = e.target.closest('.file-item');
      if (item) {
        selectImage(item.dataset.imageId);
      }
    });
    on('file-list', 'keydown', onFileListKey);
    on('file-list', 'focus', () => {
      if (!state.fileCursor || !imageBrief(state.fileCursor)) {
        setFileCursor(state.currentId || (state.images.length ? state.images[0].id : null));
      }
    });

    // 도구 막대
    on('analyze-button', 'click', () => {
      state.focusTableAfterAnalysis = true;
      startAnalysis(state.currentId);
    });
    on('export-button', 'click', () => startExport());
    on('undo-button', 'click', undoButton);
    on('redo-button', 'click', redo);
    on('inspector-toggle', 'click', () => {
      const open = !document.body.classList.contains('inspector-open');
      if (open && !$('notice-section').hidden) {
        // '설정 · 주의 N'으로 알린 것이 바로 보이게 그 칸에서 엽니다(검증 D-03). 인스펙터를 여는 일은 showNotices 가 합니다.
        showNotices();
      } else {
        setInspectorOpen(open);
      }
    });
    on('notice-counter', 'click', showNotices);
    on('scale-chip', 'click', () => {
      setInspectorOpen(isNarrow());
      $('scale-section').scrollIntoView({block: 'start'});
      $('dpi-input').focus();
      $('dpi-input').select();
    });
    window.matchMedia('(max-width: 1099.98px)').addEventListener('change', (e) => {
      if (!e.matches) {
        setInspectorOpen(false);
      }
    });

    // 사진 보기 도구
    on('zoom-fit-button', 'click', () => viewerCall('fit'));
    on('zoom-actual-button', 'click', () => viewerCall('zoomTo', 1));
    on('zoom-out-button', 'click', () => zoomStep(-1));
    on('zoom-in-button', 'click', () => zoomStep(1));
    on('show-outlines-button', 'click', (e) => toggleViewOption(e.currentTarget, 'outlines'));
    on('show-numbers-button', 'click', (e) => toggleViewOption(e.currentTarget, 'numbers'));
    on('show-excluded-button', 'click', (e) => toggleViewOption(e.currentTarget, 'autoExcluded'));
    on('box-select-button', 'click', toggleBox);      // 사각형 고르기(Phase 10 P10-5)
    // 색 범주 겹쳐 보기(Phase 5)
    on('show-categories-button', 'click', toggleCategories);
    on('category-alpha-down', 'click', () => stepCategoryAlpha(-1));
    on('category-alpha-up', 'click', () => stepCategoryAlpha(1));

    // 레시피 고르기(Phase 5)
    on('recipe-list', 'click', (e) => {
      const item = e.target.closest('.recipe-item');
      if (item && $('recipe-list').getAttribute('aria-disabled') !== 'true') {
        setRecipeCursor(item.dataset.recipeId);
        chooseRecipe(item.dataset.recipeId);
      }
    });
    on('recipe-list', 'keydown', onRecipeListKey);
    on('recipe-list', 'focus', () => setRecipeCursor(state.recipeCursor || state.recipeId));
    on('recipe-reanalyze-button', 'click', reanalyzeWithCurrentRecipe);

    // 표본색(Phase 5)
    on('sample-pick-button', 'click', enterPick);
    on('samples-suggest-button', 'click', suggestSamples);      // Phase 11 P11-D
    // 부분 영역(Phase 6 설계 6.2·6.3). 붓 단추는 늘 꺼 두므로 잇지 않습니다(6.7)
    buildPartSourceControl();
    wireSegmented($('part-source-control'), setPartSource);
    on('region-draw-button', 'click', enterDraw);
    on('region-clear-selected-button', 'click', () => clearRegions('clear_objects'));
    on('region-clear-orphans-button', 'click', () => clearRegions('clear_orphans'));
    on('region-clear-all-button', 'click', () => clearRegions('clear_all'));
    on('sample-category-list', 'click', onCategoryListClick);
    on('sample-category-list', 'keydown', onCategoryListKey);
    on('samples-use-current-button', 'click', () => postSamples({action: 'use_current'}));
    on('category-add-button', 'click', openCategoryAdd);
    on('category-add-apply', 'click', applyCategoryAdd);
    onEnter('category-name-input', applyCategoryAdd);
    on('category-add-cancel', 'click', () => {
      closeCategoryBoxes();
      $('category-add-button').focus();
    });
    on('category-rename-apply', 'click', applyCategoryRename);
    onEnter('category-rename-input', applyCategoryRename);
    on('category-rename-cancel', 'click', () => {
      closeCategoryBoxes();
      $('category-add-button').focus();
    });

    // 레시피로 저장(Phase 5)
    on('recipe-save-button', 'click', openRecipeSave);
    on('recipe-save-apply', 'click', () => saveRecipe(false));
    onEnter('recipe-save-name', () => saveRecipe(false));
    on('recipe-save-name', 'input', () => {
      state.saveOverwrite = null;
      renderRecipeSave();
    });
    on('recipe-save-cancel', 'click', () => {
      closeRecipeSave();
      $('recipe-save-button').focus();
    });
    on('recipe-overwrite-button', 'click', () => saveRecipe(true));
    on('recipe-overwrite-cancel', 'click', () => {
      state.saveOverwrite = null;
      renderRecipeSave();
      $('recipe-save-name').focus();
    });

    // 개체별 표
    wireSegmented($('definition-control'), setDefinition);
    on('object-table-head', 'click', onHeaderClick);
    on('object-table-head', 'focusin', onHeaderFocus);
    on('object-table-body', 'click', onRowClick);
    on('object-table-body', 'mousedown', (e) => {
      if (e.shiftKey) {
        e.preventDefault();        // Shift 로 범위를 고를 때 글자가 선택되지 않게 합니다
      }
    });
    on('object-table-body', 'mouseover', (e) => setRowHover(rowLabelOf(e.target), false));
    on('object-table-body', 'mouseleave', () => setRowHover(null, false));
    on('object-table', 'keydown', onTableKey);
    on('object-table', 'focus', () => {
      if (state.cursor === null && state.selection.size) {
        setCursor(selectedLabels()[0]);
      }
    });
    on('exclude-button', 'click', excludeSelected);
    on('include-button', 'click', includeSelected);
    for (const item of MARK_PICKS) {
      on(item.button, 'click', () => selectMarked(item.flag));      // 표시로 고르기(Phase 10 P10-4)
    }
    wireSplitter();
    window.addEventListener('resize', onWindowResize);

    // 축척
    on('dpi-input', 'input', () => {
      clearScaleError();          // 값을 고쳐 쓰기 시작하면 앞 오류 글은 지웁니다(검증 D-02)
      updateDpiApply();
    });
    onEnter('dpi-input', applyDpi);
    on('dpi-apply-button', 'click', applyDpi);
    for (const id of ['paper-width-input', 'paper-height-input']) {
      on(id, 'input', () => {
        clearScaleError();
        updatePaperApply();
      });
      onEnter(id, applyPaper);
    }
    on('paper-apply-button', 'click', applyPaper);
    on('scale-ruler-button', 'click', enterRuler);
    on('scale-file-button', 'click', () => putScale({method: 'dpi', dpi: null}));
    on('scale-none-button', 'click', () => putScale({method: 'none'}));
    on('scale-exif-button', 'click', () => putScale({method: 'dpi', from: 'exif'}));
    on('ruler-length-input', 'input', () => {
      clearScaleError();
      renderRuler();
    });
    onEnter('ruler-length-input', applyRuler);
    on('ruler-apply-button', 'click', applyRuler);
    on('ruler-cancel-button', 'click', leaveRuler);
    on('scale-folder-button', 'click', applyScaleToFolder);

    // 물체 분리 설정
    wireSegmented($('method-control'), (value) => changeSetting({method: value}));
    on('manual-input', 'input', (e) => changeSetting({value: parseNumber(e.currentTarget.value)}, {wait: true}));
    onEnter('manual-input', () => {
      // 미리 채워 둔 값(지금 임계값)을 고치지 않고 Enter 를 누르면 그 값으로 분석합니다(검증 U-04).
      const value = parseNumber($('manual-input').value);
      if (state.manualDraft !== null && value !== null && !timers.has('settings')) {
        changeSetting({value: value});
      } else {
        flushDebounce('settings');
      }
    });
    on('manual-input', 'blur', renderSettings);
    for (const id of ['split-toggle', 'fill-toggle', 'edges-toggle']) {
      on(id, 'click', (e) => {
        const key = e.currentTarget.dataset.key;
        const change = {};
        change[key] = e.currentTarget.getAttribute('aria-checked') !== 'true';
        changeSetting({settings: change});
      });
    }
    on('min-area-input', 'input', (e) => {
      const key = e.currentTarget.dataset.key || 'min_area_px';
      const value = parseNumber(e.currentTarget.value);
      if (value === null) {
        // 빈칸은 보내지 않습니다(검증 U-01). 보내면 서버가 단위 없는 기본값으로 받아 mm² 칸이 px 로 바뀌고,
        // 이어서 넣은 숫자가 px 로 읽혔습니다. 숫자를 넣을 때까지 기다리고, 비운 채 칸을 떠나면 앞 값을 되살립니다.
        dropPendingSetting(key);
        return;
      }
      const change = {};
      change[key] = value;
      changeSetting({settings: change}, {wait: true});
    });
    onEnter('min-area-input', () => flushDebounce('settings'));
    on('min-area-input', 'blur', renderSettings);
    // 까락·지경 제거(SG 화면 단계 B): 세기 칸은 최소 면적 칸과 같은 방식, 모양은 토글처럼 바로 다시 분석합니다.
    on('thin-input', 'input', onThinInput);
    onEnter('thin-input', () => flushDebounce('settings'));
    on('thin-input', 'blur', renderSettings);         // 칸을 떠나면 보인 값으로 되돌리고 오류 글을 지웁니다
    wireSegmented($('thin-kernel-control'), onThinKernel);
    on('settings-reset-button', 'click', () => changeSetting({reset: true}));

    // 마지막 내보내기
    on('reveal-button', 'click', revealExport);

    document.addEventListener('keydown', onGlobalKey);
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) {
        schedulePing(0);
      }
    });
  }

  // ---------------------------------------------------------------------------
  // 시작
  // ---------------------------------------------------------------------------

  /** getState 의 thin: 까락·지경 제거 칸에 보이는 설정(사진 정보가 없으면 null) */
  function thinState() {
    if (!state.info || !state.info.settings) {
      return null;
    }
    const resolved = shownSettings().resolved;
    return {shown: !$('thin-box').hidden, iterations: resolved.thin_iterations, kernel: resolved.thin_kernel,
            error: !$('thin-error').hidden};
  }

  /** 시험과 점검에 쓰는 창구입니다. 화면 상태를 읽기만 합니다. */
  window.PlantimgApp = {
    getState: function () {
      return {
        currentId: state.currentId,
        loading: Boolean(state.loadingId),
        version: state.version,
        status: state.info ? state.info.status : null,
        analyzed: Boolean(state.result),
        rows: state.result ? state.result.rows.length : 0,
        selection: selectedLabels(),
        boxSelect: state.boxSelect,                  // [사각형 고르기]를 켰는지(Phase 10 P10-5)
        definition: state.definition,
        sort: {key: state.sort.key, dir: state.sort.dir},
        images: state.images.length,
        busy: Array.from(state.busy),
        offline: state.offline,
        hasViewer: Boolean(viewer),
        exportAfter: Boolean(state.exportAfter),     // 분석이 끝나면 이어서 내보내기로 해 두었는지(검증 R2-01)
        // SG 화면 단계 B: 표의 열(id 순서. 정의 밖 열은 열 key, 역할 열은 'role:length' 등), 고를 수 있는 정의,
        // 까락·지경 제거 칸에 보이는 설정(세기·모양, 보이는지, 칸 아래 오류 글이 있는지)
        columns: state.result ? tableColumns().map((spec) => spec.id) : [],
        definitions: Array.from($('definition-control').querySelectorAll('.seg')).map((item) => item.dataset.value),
        thin: thinState(),
        // Phase 5(색 범주): 세션의 지금 레시피, 사진의 레시피, 표본 찍기, 겹쳐 보기
        recipeId: state.recipeId,
        photoRecipe: photoRecipe().id || null,
        samplePick: {active: state.samplePick.active, category: state.samplePick.category},
        samplesMissing: missingCategories(shownSamples() || []),
        categoryShown: state.categoryShown,
        categoryAlpha: state.categoryAlpha,
        categoryReady: Boolean(state.categoryImage && state.categoryImage.key === categoryKey()),
        // Phase 6(부분 영역): 칸이 보이는지, 배 재는 법, 그리기, 대기열, 영역 수, 오류 글
        parts: {
          shown: !$('parts-box').hidden,
          kind: infoParts() ? infoParts().kind : null,
          source: infoParts() ? infoParts().source : null,
          drawing: state.draw.active,
          draftPoints: state.draw.points.length,
          queued: regionQueue.length,
          draining: regionDraining,
          regions: resultParts() && Array.isArray(resultParts().regions) ? resultParts().regions.length : 0,
          error: state.partsError,
          guide: $('parts-guide').textContent,
          skipped: regionsSkipped,
        },
        // Phase 7(모두 분석): 마지막 일괄(번호·상태·진행 글·센 수)과 확인 상자가 펼쳐졌는지
        batch: state.batch ? {
          id: state.batch.id, status: state.batch.status, progressText: state.batch.progressText,
          total: state.batch.data ? state.batch.data.total : null, done: state.batch.data ? state.batch.data.done : null,
          failed: state.batch.data ? state.batch.data.failed : null,
        } : null,
        batchPlan: Boolean(state.batchPlan),
        frozenBy: frozenBy(),
        // Phase 11: 확인 상자의 '사진마다 표본 자동 찍기'(없으면 null), 알림 안 단추들(보이면 글과 잠금)
        batchSuggest: state.batchPlan ? batchSuggestOn(state.batchPlan.plan) : null,
        noticeActions: NOTICE_ACTION_IDS.filter((id) => $(id)).map((id) => ({
          id: id, text: $(id).textContent, disabled: $(id).disabled})),
      };
    },
    /** viewer.js 가 만든 사진 보기(없으면 null). 시험에서 좌표를 물을 때 씁니다. */
    getViewer: function () {
      return viewer;
    },
  };

  async function init() {
    const meta = document.querySelector('meta[name="plantimg-token"]');
    state.token = meta ? meta.getAttribute('content') || '' : '';
    wire();
    createViewer();
    restoreTableHeight();
    renderAll();
    let st = null;
    try {
      st = await request('GET', '/api/state');
    } catch (e) {
      reportError('state', e);
      schedulePing(PING_LOST_MS);
      return;
    }
    applyState(st);
    // 다시 뜬 프로그램에 붙어 새로 연 화면이면 목록이 비었다고 한 번 알립니다(검증 U-11).
    let restarted = false;
    try {
      restarted = window.sessionStorage.getItem(RESTART_KEY) === '1';
      window.sessionStorage.removeItem(RESTART_KEY);
    } catch (e) {
      restarted = false;
    }
    setRestarted(restarted && state.images.length === 0);
    renderAll();
    ping();
    if (st.current && imageBrief(st.current)) {
      // 새로 고침: 보던 사진과 결과를 서버 상태에서 되살립니다.
      state.currentId = st.current;
      setFileCursor(st.current);
      await refreshCurrent();
      renderAll();
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
