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
    // 분석은 돌지 않고 앞서 누른 편집·되돌리기·축척·빼기의 답만 기다리는 동안 누른 내보내기(재수정 3차 (ㅂ) R2-05)
    exportAfterLine: '앞서 누른 작업이 끝나면 이어서 내보냅니다.',
    // [재수정 6차] 재수정 5차의 내보내기 잠금 글(exportLocked·exportLockedOpen·exportPreparing)과 다시 누른 내보내기를 받지 않는다는
    // 글(exportAgain)은 없앴습니다: 누른 뒤의 입력은 평소대로 받고, 두 번 누르면 두 번 내보냅니다(PHASE4_PLAN 24.8 의 51)
    // 앞 작업이나 이어 내보내기 뒤에 빼려고 줄에 선 사진(목록 줄의 작은 글. 재수정 3차 (ㄹ))
    removing: '빼는 중',
    noObjectsFound: '물체를 찾지 못했습니다.',                               // 0개 안내의 첫 문장(D-10)
    lowerMinArea: '최소 면적을 낮춰 보십시오.',                              // 찾은 조각이 모두 최소 면적보다 작음(D-10)
    lowerMinAreaOrValue: '최소 면적이나 임계값을 낮춰 보십시오.',               // 같은 경우, 수동 임계값(D-10)
    removeFromList: '목록에서 빼기',                                       // 파일 목록의 X 버튼(U-09)
    sourceKept: '원본 파일은 그대로입니다.',                                 // 목록에서 뺀 뒤의 알림(U-09)
    reopenRestores: '다시 열면 분석과 뺀 물체가 돌아옵니다.',                   // 분석한 사진을 뺐을 때 덧붙임(U-09)
    goneCurrent: '보던 사진이 목록에서 빠졌습니다(다른 창에서 뺐을 수 있습니다).',  // 보던 사진이 목록에 없어 화면을 비울 때(재수정 1차 func-4)
    // 줄에 둔 물체 빼기·되살리기를 보내기 전에 그 사진의 분석 결과가 바뀜(물체 번호가 다른 물체일 수 있음. 재수정 2차 R1-06)
    editStale: '앞 요청이 끝나며 분석 결과가 바뀌어, 고른 물체를 빼거나 되살리지 않았습니다. 표를 확인한 뒤 다시 골라 주십시오.',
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

  // 물체 표시(flags)의 뜻(계획 2.4: 분리로 생김, 테두리에 닿음, 분리 의심)
  const FLAG_TEXT = {
    split: '분리로 생김',
    edge: '테두리에 닿음',
    split_suspect: '분리 의심',
  };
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
    errors: [],             // [{source, message, advice, names, detail, actions}]
    notes: [],              // [{source, imageId, kind, title, message, advice, items}]
    scaleError: null,
    ruler: {active: false, points: []},
    fileCursor: null,
    busy: new Set(),
    progress: new Map(),    // 열쇠 → {text, fraction, since}
    seq: {load: 0, info: 0, result: 0},
    dpiShown: '',
    dpiSync: null,          // {id, text}: 방금 받아들여진 축척의 dpi 칸 글. 칸에 초점이 있어도 그 값이 보일 때 한 번 칸을 맞춤(재수정 2차 R1-03)
    removing: null,         // 빼기 요청을 보내고 답을 기다리는 지금 사진 번호(재수정 2차 R1-01)
    goneWhileRemoving: null,  // 그 답보다 먼저 규칙이 그 사진이 빠졌다고 알린 사진 번호(실행기 sendRemove 가 뒷일을 함)
    scaleWaiters: [],       // 줄에 선 축척을 누른 곳이 기다리는 결과(사진 번호·풀 함수. 재수정 3차 (ㄱ): 자로 정하기의 [적용])
    exportsRunning: 0,      // [재수정 6차] 보낸 내보내기 가운데 아직 작업이 끝나지 않은 수(여럿이 함께 돌 수 있음. 0 보다 크면 busy 'export')
    exportShown: 0,         // [재수정 6차] 화면에 결과를 보인 내보내기의 누른 차례(더 먼저 누른 것이 나중에 끝나도 덮지 않음)
    exportPressed: 0,       // [재수정 6차] 누른 [내보내기]의 차례
    cseq: 0,                // [재수정 6차] 화면 이름을 실은 바꾸는 요청의 보낸 차례 번호(request 가 붙임)
    // [재수정 7차] 오류 글 자리의 주인(PlantimgSync.slotStep): 편집·되돌리기·다시 하기('edit'), 축척·같은 폴더에 적용('scale'),
    // 목록에서 빼기('remove')
    slots: {edit: {floor: 0, seq: 0}, scale: {floor: 0, seq: 0}, remove: {floor: 0, seq: 0}},
    replyN: null,           // 규칙에 넣는 중인 축척·같은 폴더에 적용 답의 보낸 차례(syncNote 가 그 거절 글의 자리를 정할 때 씀)
    focusTableAfterAnalysis: false,
    tilesFailed: null,      // 타일을 끝내 받지 못한 사진 번호(다른 창이 다른 사진을 골랐을 때 등, 검증 P-04)
    restarted: false,       // 다시 뜬 프로그램에 붙어 새로 연 화면(목록이 비었다고 한 번 알립니다, 검증 U-11)
    manualDraft: null,      // 수동 임계값 칸에 미리 채운 값(아직 서버에 보내지 않음, 검증 U-04)
    unsentShown: '',        // 파일 목록을 마지막으로 그릴 때 '보내지 않은 설정'이 있던 사진 번호(검증 R2-02)
    // 규칙(sync.js)의 상태. 무엇을 보내고 받고 지울지는 규칙이 정하고, 이 파일은 규칙이 낸 명령을 실행만 합니다(계획 6.2)
    sync: null,
    listAnswer: null,       // 규칙에 마지막으로 넣은 목록 답(GET /api/state). 명령 list 가 이것을 그립니다
    listDrawn: null,        // 목록을 마지막으로 그린 답의 목록 전체 rev
    doneSay: null,          // 분석이 끝났다고 읽어 줄 것 {id, n, notice}. 사진 정보와 결과를 받은 뒤 읽어 줍니다
    requesting: 0,          // 답을 기다리는 분석 요청 수(busy 'analyze-request' 는 이것이 0 이 될 때 풂)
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

  /** dpi 칸에 보일 글: 축척이 있으면 그 dpi, 없으면(px) 빈칸 */
  function dpiText(scale) {
    return scale && isNumber(scale.mm_per_px) ? fmtDpi(scale.dpi) : '';
  }

  /** 방금 받아들여진 축척의 dpi 칸 글(state.dpiSync)이 지금 그릴 값과 같으면 한 번 쓰고 true. 다른 사진을 그리면 버립니다
      (재수정 2차 R1-03: 예전에는 참·거짓 하나라, 앞 요청의 값을 늦게 그린 것이 이 표시를 써 버려 초점이 있는 칸에 옛 값이 남았음) */
  function takeDpiSync(id, text) {
    const sync = state.dpiSync;
    if (!sync) {
      return false;
    }
    if (sync.id !== id) {
      state.dpiSync = null;
      return false;
    }
    if (sync.text !== text) {
      return false;
    }
    state.dpiSync = null;
    return true;
  }

  /** dpi 칸: 초점이 없으면 보이는 축척으로 맞춥니다. 초점이 있으면 사용자가 쓰는 글을 두되, 방금 적용한 값이 보일 때는 서버가 받은
      꼴로 맞춥니다(초점은 그대로 둡니다, 검증 U-05). 앞 요청의 값이 늦게 그려져도 칸을 그 값으로 바꾸지 않습니다(재수정 2차 R1-03) */
  function renderDpiField(id, scale) {
    const input = $('dpi-input');
    const dpiNow = dpiText(scale);
    const synced = takeDpiSync(id, dpiNow);
    if (document.activeElement !== input || synced) {
      input.value = dpiNow;
      state.dpiShown = input.value;
    }
  }

  function fmtDpiFile(dpi) {
    return isNumber(dpi) ? trimZeros(dpi.toFixed(4)) : '–';
  }

  function fmtMmPerPx(mm) {
    return isNumber(mm) ? mm.toPrecision(4) : '–';
  }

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

  /** [재수정 6차 R5-02] 사진 정보·목록 물음에 싣는 화면 이름(?client=). 서버가 이 창을 알아 아무것도 누르지 않은 새 창(새 탭·F5)의 첫
      줄 명령도 창마다 판정합니다(맞닿음으로 치지는 않음) */
  function clientQuery() {
    return state.sync && state.sync.me ? '?client=' + encodeURIComponent(state.sync.me) : '';
  }

  /** 서버에 닿지 못했을 때(프로그램 창을 닫았을 때 등) */
  class NetworkError extends Error {}

  async function request(method, url, body, options) {
    const headers = {};
    headers[TOKEN_HEADER] = state.token;
    if (body && typeof body === 'object' && !Array.isArray(body) && typeof body.client === 'string' && method !== 'GET') {
      // [재수정 6차] 화면 이름을 실은 바꾸는 요청에는 보낸 차례 번호를 붙입니다. 서버는 창마다 이 차례로 처리합니다(server.Sequencer):
      // 먼저 누른 것이 먼저 처리되어, 앞 요청의 답을 기다리지 않고 보내도 서버에서 누른 차례가 지켜집니다
      state.cseq += 1;
      body = Object.assign({}, body, {cseq: state.cseq});
      if (options && options.stamp) {
        options.stamp.n = state.cseq;        // [재수정 7차] 보낸 쪽이 이 요청의 보낸 차례를 압니다(오류 글 자리의 주인: slotReply)
      }
    }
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
      throw new ApiError(response.status, data);
    }
    if (options && options.status) {
      return {status: response.status, data: data};     // 규칙은 202 와 200 을 가립니다(requestReply)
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
    // 끊긴 사이에 바뀌었을 수 있는 사진 상태를 다시 물을지는 규칙이 정합니다(사건 online). 목록도 다시 받습니다
    runSync({t: 'online'});
    refreshList();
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
    const wasOffline = state.offline;
    connectionBack();
    schedulePing(PING_MS);
    if (!wasOffline) {
      // 5초 물음: 다른 창이 바꾼 사진 상태를 목록의 rev 로 알아챕니다(끊겼다 돌아온 때는 connectionBack 이 이미 목록을 받음)
      pollList();
    }
  }

  // -- 바쁨 표시와 진행 막대 --------------------------------------------------------

  function busyBegin(key) {
    state.busy.add(key);
    document.body.dataset.busy = 'true';
  }

  function busyEnd(key) {
    state.busy.delete(key);
    document.body.dataset.busy = state.busy.size ? 'true' : 'false';
    updateActions();
    if (key === 'export') {
      updateTableTools();     // [재수정 6차] 내보내는 동안 잠그는 칸은 없음(예전 P-03·내보내기 잠금). 표 도구만 다시 맞춥니다
    }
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
    if (e instanceof ApiError) {
      setError(source, {message: e.message, advice: e.advice, names: e.names}, extra);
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

  function itemList(items) {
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
      el('details', {class: 'more'}, el('summary', {text: '나머지 ' + rest.length + '개'}), el('ul', null, rest)));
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
                                  if (state.slots[item.source]) {
                                    slotWipe(item.source);      // 닫은 뒤 닿은 앞 요청의 거절은 띄우지 않음(재수정 7차)
                                  }
                                  // 분석 오류 글을 닫으면 규칙에 알립니다: 오류를 확인했으므로 다음 [내보내기]를 막지 않습니다(func-7)
                                  if (item.source === 'analyze' && item.imageId) {
                                    runSync({t: 'seen', id: item.imageId});
                                  }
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
      itemList(item.items));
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
    // 도는 분석의 주의(남은 메모리 등): 서버가 기다리는 요청에 적어 둔 것(분석 요청의 202 답과 같은 글. 순서와 무관한 구조 F7)
    ((info.sync && info.sync.pending && info.sync.pending.warnings) || []).forEach(push);
    if (state.result) {
      (state.result.warnings || []).forEach(push);
    }
    (info.warnings || []).forEach(push);
    return out;
  }

  function renderNotices() {
    const list = clear($('notice-list'));
    let errors = 0;
    for (const item of state.errors) {
      if (item.source !== 'scale') {
        list.append(errorNode(item));
        errors += 1;
      }
    }
    for (const w of currentWarnings()) {
      list.append(warningNode(w));
    }
    for (const item of state.notes) {
      if (item.imageId === null || item.imageId === state.currentId) {
        list.append(noteNode(item));
      }
    }
    $('notice-section').hidden = list.childElementCount === 0;
    renderNoticeCounter(errors, list.childElementCount - errors);
  }

  /** 도구 막대의 '주의 N'(검증 D-03). '주의·알림' 칸에 지금 보이는 항목 수를 글자로만 알립니다. 0이면 숨깁니다.
      오류는 '오류 N'으로 따로 세어 앞에 적습니다(두 수를 더하면 그 칸의 항목 수입니다). 오류는 저절로 사라지지
      않으므로, 오류만 보이게 하면 지난 오류 하나가 지금 사진의 주의를 가립니다. 그래서 함께 적습니다.
      축척이 없다는 주의는 그 칸이 아니라 축척 칸과 도구 막대의 축척 글('주의 축척 없음 · px 단위')에 있으므로
      여기에 세지 않습니다(같은 주의를 두 번 세지 않습니다).
      창이 1100 px 보다 좁으면 이 글은 숨고(app.css), 같은 글이 [설정] 버튼에 '설정 · 주의 N'으로 붙습니다.
      그 버튼에는 한 가지만 보입니다: 오류와 주의가 함께 있으면 '설정 · 오류 N'입니다(app.css 가 주의 쪽을 숨깁니다).
      버튼이 길어지는 만큼 자리가 모자라면 레시피 이름이 먼저 줄어듭니다(app.css). */
  function renderNoticeCounter(errors, cautions) {
    const total = errors + cautions;
    $('notice-error-count').textContent = String(errors);
    $('notice-caution-count').textContent = String(cautions);
    $('notice-counter-error').hidden = errors === 0;
    $('notice-counter-caution').hidden = cautions === 0;
    $('notice-counter-dot').hidden = errors === 0 || cautions === 0;
    const counter = $('notice-counter');
    if (total === 0) {
      keepFocus(counter, ['scale-chip']);      // 초점을 가진 채 숨겨지면 옆의 축척 글로 돌려줍니다
    }
    counter.hidden = total === 0;
    $('toggle-error-part').textContent = errors > 0 ? ' · 오류 ' + errors : '';
    $('toggle-caution-part').textContent = cautions > 0 ? ' · 주의 ' + cautions : '';
    $('toggle-error-part').hidden = errors === 0;
    $('toggle-caution-part').hidden = cautions === 0;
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

  // ---------------------------------------------------------------------------
  // 규칙(sync.js)과 잇기(계획 6.2). 무엇을 보내고, 어느 답을 받아들이고, 무엇을 지울지는 모두 규칙이 정합니다.
  // 여기서는 규칙에 사건을 넣고 규칙이 낸 명령을 실행하기만 합니다(요청을 보내고 답을 규칙에 넣기, 사진 정보를
  // 보이기, 알림 띄우기). 판정을 여기에 두지 않습니다.
  // ---------------------------------------------------------------------------

  /** 이 화면의 이름입니다. 화면을 열 때마다 새로 만듭니다(서버가 어느 화면의 요청인지 가립니다). */
  function makeClientName() {
    try {
      const bytes = new Uint8Array(8);
      window.crypto.getRandomValues(bytes);
      return Array.from(bytes, (b) => (b < 16 ? '0' : '') + b.toString(16)).join('');
    } catch (e) {
      return Date.now().toString(16) + Math.random().toString(16).slice(2, 10);
    }
  }

  /** 지금 사진에 대해 규칙이 화면에 보이라는 값들을 이어 적은 글입니다. 사건 앞뒤로 견주어 바뀌었을 때만 다시 그립니다. */
  function syncShape() {
    const s = state.sync;
    const id = state.currentId;
    return JSON.stringify([id, id && PlantimgSync.shown(s, id), id && PlantimgSync.running(s, id),
                           id && PlantimgSync.waiting(s, id), id && PlantimgSync.pendingView(s, id),
                           PlantimgSync.unsent(s, null), PlantimgSync.waitOf(s)]);
  }

  /** 규칙에 사건 하나를 넣고, 규칙이 낸 명령을 차례로 실행합니다. 돌려주는 값: 명령 목록(http 명령의 done 은 그 답을
      규칙에 넣고 뒤따른 명령까지 끝나면 풀리는 약속입니다). */
  function runSync(ev) {
    const before = syncShape();
    const cmds = PlantimgSync.step(state.sync, ev);
    for (const cmd of cmds) {
      syncExec(cmd);
    }
    settleScaleWaiters();
    syncTimer();
    if (syncShape() !== before) {
      renderSync();
    }
    return cmds;
  }

  /* [재수정 6차] 내보내기 잠금(재수정 5차의 syncExportFence·openLocked)은 없앴습니다. [내보내기]를 누르면 규칙이 바로 서버에 예약을
     보내고 서버가 누른 때의 내용을 정하므로, 누른 뒤의 입력·파일 열기를 받지 않을 까닭이 없습니다(잠금은 답이 누름 앞에 닿았는지에 따라
     같은 누름을 받거나 거절해 끝이 갈렸음. PHASE4_PLAN 24.8 의 51) */

  /** [재수정 3차 (ㄱ)] 규칙이 줄에 두었던 축척을 보냄: 그 축척을 누른 곳(가장 먼저 기다리기 시작한 것)이 그 답을 받게 합니다.
      규칙은 한 사진의 줄 명령을 누른 차례대로 보내므로 먼저 기다린 것이 먼저 나간 축척입니다 */
  function takeScaleWaiter(cmd) {
    const i = state.scaleWaiters.findIndex((w) => w.id === cmd.id);
    if (i < 0) {
      return;
    }
    const waiter = state.scaleWaiters.splice(i, 1)[0];
    Promise.resolve(cmd.done).then((ok) => waiter.resolve(ok === true), () => waiter.resolve(false));
  }

  /** [재수정 3차 (ㄱ)] 기다리는 축척이 규칙의 줄에서 없어졌으면(그 사진이 목록에서 빠져 버림) 보내지 않은 것으로 풉니다 */
  function settleScaleWaiters() {
    for (const id of Array.from(new Set(state.scaleWaiters.map((w) => w.id)))) {
      const queued = PlantimgSync.queuedOf(state.sync, id).filter((t) => t === 'scale').length;
      const mine = state.scaleWaiters.filter((w) => w.id === id);
      for (const waiter of mine.slice(0, Math.max(0, mine.length - queued))) {
        state.scaleWaiters.splice(state.scaleWaiters.indexOf(waiter), 1);
        waiter.resolve(false);
      }
    }
  }

  /** 규칙이 바꾼 값(보일 설정, 도는 중, 기다리는 중, 바뀌는 축척)을 화면에 다시 그립니다. */
  function renderSync() {
    renderView();
    renderScale();
    renderSettings();
    renderWaiting();
    restoreFocus();
  }

  /** 숫자 칸의 0.5초 기다림을 규칙에 맞춥니다: 규칙이 기다리는 사진이 없으면 그만두고, 있는데 재고 있지 않으면 잽니다.
      숫자를 칠 때마다 0.5초를 다시 세는 것은 changeSetting 이 waitNumber 를 다시 불러 합니다. */
  function syncTimer() {
    const w = PlantimgSync.waitOf(state.sync);
    if (!w) {
      cancelDebounce('settings');
    } else if (!numberWaiting(w)) {
      waitNumber(w);
    }
  }

  function waitNumber(id) {
    debounce('settings', NUMBER_WAIT_MS, () => runSync({t: 'timer', draft: manualDraftValue()}), id);
  }

  /** 규칙이 낸 명령 하나를 실행합니다. 판정은 하지 않습니다. 빼기 요청은 그 사건을 넣은 removeImage 가 보내고 뒷일을 합니다
      (계획 6.2). 편집 요청(되돌리기·다시 하기·빼기·되살리기)은 실행기 sendEdit 가 합니다(규칙이 줄에 두었다가 나중에 보내는
      되돌리기·다시 하기가 있어서. 재수정 1차 func-3). */
  function syncExec(cmd) {
    if (cmd.c === 'http') {
      if (cmd.kind === 'info') {
        cmd.done = fetchInfo(cmd);
      } else if (cmd.kind === 'load') {
        cmd.done = loadImage(cmd);
      } else if (cmd.kind === 'analyze') {
        cmd.done = sendAnalysis(cmd);
      } else if (cmd.kind === 'scale') {
        cmd.done = sendScale(cmd);
        if (cmd.ctx && cmd.ctx.queued) {
          takeScaleWaiter(cmd);
        }
      } else if (cmd.kind === 'undo' || cmd.kind === 'redo' || cmd.kind === 'edit') {
        cmd.done = sendEdit(cmd);          // 규칙이 줄에 두었다가 보낸 것도 같은 길(재수정 1차 func-3)
      } else if (cmd.kind === 'remove') {
        cmd.done = sendRemove(cmd);        // 앞 작업 뒤로 줄에 섰다가 보내는 것도 같은 길(재수정 3차 (ㄹ))
      } else if (cmd.kind === 'cap') {
        cmd.done = sendCap(cmd);           // [재수정 6차] 내보내기 예약의 그 사진을 정하라고 알림
      } else if (cmd.kind === 'folder') {
        cmd.done = sendFolder(cmd);        // [재수정 6차 R5-03] [같은 폴더에 적용]도 그 사진의 줄 명령
      }
    } else if (cmd.c === 'poll') {
      followAnalysis(cmd);
    } else if (cmd.c === 'view') {
      cmd.done = showView(cmd);
    } else if (cmd.c === 'list') {
      if (state.listAnswer && cmd.rev !== state.listDrawn) {
        state.listDrawn = cmd.rev;
        applyState(state.listAnswer);
      }
    } else if (cmd.c === 'relist') {
      refreshList();
    } else if (cmd.c === 'note') {
      syncNote(cmd);
    } else if (cmd.c === 'export') {
      // [재수정 6차] 누를 때마다 바로 내보내기 예약을 보냅니다(여럿이 함께 돌 수 있음). 그 요청의 답을 받으면(받아들여졌든 거절됐든
      // 끊겼든) 규칙에 한 번 알립니다(exported: 규칙은 셈만 함)
      let told = false;
      const tell = () => {
        if (!told) {
          told = true;
          runSync({t: 'exported'});
        }
      };
      Promise.resolve(sendExport(cmd, tell)).then(tell, tell);
    }
  }

  /** 명령 note: 규칙이 띄우거나 지우라는 글을 지금 그 자리에서 부르던 함수 그대로 띄웁니다(계획 6.2). */
  function syncNote(cmd) {
    if (cmd.what === 'error') {
      if (cmd.source === 'analyze') {
        setError('analyze', cmd.error || {}, {actions: rereadActions(cmd.error || {}), imageId: cmd.id});
        refreshList();
      } else if (cmd.source === 'analyze-request') {
        reportError('analyze', syncError(cmd), {imageId: cmd.id});
      } else if (cmd.source === 'scale' || cmd.source === 'folder') {
        // [재수정 6차 R5-03] [같은 폴더에 적용]의 거절도 축척 칸 아래에 띄웁니다(예전 applyScaleToFolder 의 scaleFailed 와 같은 자리)
        // [재수정 7차] 더 나중에 누른 축척·[같은 폴더에 적용]이나 그 뒤의 사용자 동작(값을 고쳐 씀, 다른 사진을 고름 등)이 이 자리를
        // 비웠으면 띄우지 않습니다(이 거절이 그 누름 앞에 닿았으면 그 누름이 지웠을 글. slotReply)
        if (cmd.status && slotReply('scale', false, state.replyN) === 'show') {
          setScaleError(syncError(cmd));
        }
      } else if (cmd.source === 'export-unsent') {
        const ids = cmd.ids || [];
        const others = ids.some((id) => id !== state.currentId);
        setError('export-unsent', {message: TEXT.unsentMessage,
                                   advice: others ? TEXT.unsentAdviceOthers : TEXT.unsentAdvice,
                                   names: others ? ids.map((id) => (imageBrief(id) || {name: id}).name) : []});
      } else if (cmd.source === 'export-chain') {
        dropExportAfter(cmd.id, true);
      }
      // 빼기(remove)·편집(edit)의 오류 글은 그 요청을 보낸 removeImage·editRequest 가 지금 자리에서 띄웁니다
    } else if (cmd.what === 'clear') {
      if (cmd.source === 'analyze') {
        clearErrorOf('analyze', cmd.id);
      } else if (cmd.source === 'export') {
        clearError('export-unsent', true);      // 보내지 않은 설정 때문에 막혔던 내보내기의 글은 분석을 시작하면 지웁니다
        clearError('export-chain');
      }
    } else if (cmd.what === 'done') {
      if (cmd.clearError) {
        clearErrorOf('analyze', cmd.id);
      }
      // 이 사진을 새로 읽었으니 '다시 분석해 주십시오'라던 알림은 분석이 끝나면 지웁니다(검증 R1-04).
      state.notes = state.notes.filter((item) => !(item.source === 'load' && item.imageId === cmd.id));
      if (cmd.notice) {
        toast(cmd.notice);   // 테두리 물체가 다시 들어왔다는 알림 등(서버의 글)
        setNote('analysis', {imageId: cmd.id, message: cmd.notice});
      } else {
        clearNote('analysis', true);
      }
      refreshList();
      if (cmd.id === state.currentId) {
        state.doneSay = {id: cmd.id, n: cmd.n_rows, notice: cmd.notice || ''};
      }
    } else if (cmd.what === 'toast') {
      if (cmd.source === 'edit-stale') {
        toast(TEXT.editStale);
        announce(TEXT.editStale);
      } else if (cmd.source === 'export-after-running') {
        toast(TEXT.exportAfterRunning);
        announce(TEXT.exportAfterRunning);
      } else if (cmd.source === 'export-after-line') {
        toast(TEXT.exportAfterLine);
        announce(TEXT.exportAfterLine);
      } else {
        toast(TEXT.exportAfterAnalysis);
        announce(TEXT.exportAfterAnalysis);
      }
    } else if (cmd.what === 'gone') {
      clearErrorOf('load', cmd.id);       // 빠진 사진을 읽거나 묻다가 생긴 글은 남기지 않습니다(재수정 1차 func-4)
      if (cmd.id === state.currentId && state.removing === cmd.id) {
        // 내가 빼는 중인 사진: 서버가 이미 뺀 뒤의 물음(404)이 빼기의 답보다 먼저 닿음. 화면은 빼기의 답을 받은 removeImage 가 비우고
        // 다음 사진으로 옮깁니다('다른 창에서 뺐을 수 있습니다' 글을 띄우지 않음. 빼기의 답이 먼저 닿은 차례와 같게. 재수정 2차 R1-01)
        state.goneWhileRemoving = cmd.id;
      } else if (cmd.id === state.currentId) {
        goneCurrent(cmd.id);
      }
      refreshList();
    }
  }

  /** 보던 사진이 목록에서 빠짐(다른 창이 뺌 등). 규칙은 그 사진을 이미 잊어 보는 사진이 없으므로 화면도 내가 뺄 때(removeImage)와
      같이 비웁니다. 빠진 사진의 표·설정이 남으면, 그 사진의 마지막 답이 빠지기 전에 닿았는지에 따라 다르게 보입니다(재수정 1차 func-4) */
  function goneCurrent(id) {
    state.seq.load += 1;
    leaveRuler();
    state.currentId = null;
    state.loadingId = null;
    state.info = null;
    state.version = 0;
    state.history = null;
    state.scaleError = null;
    slotWipe('scale');      // 떠난 사진에 보낸 축척의 거절이 뒤에 닿아도 띄우지 않음(재수정 7차)
    dropResult();
    viewerCall('setImage', null);
    state.notes = state.notes.filter((item) => item.imageId !== id);
    state.errors = state.errors.filter((item) => item.imageId !== id);
    dropRereadAction(id);
    if (state.tilesFailed === id) {
      state.tilesFailed = null;
    }
    clearError('tiles', true);
    renderAll();
    toast(TEXT.goneCurrent + ' ' + TEXT.sourceKept);
    announce(TEXT.goneCurrent + ' ' + TEXT.sourceKept);
  }

  /** 오류 글 자리는 source 마다 하나입니다. 지우라는 명령은 그 자리의 글이 그 사진의 것일 때만 지웁니다(계획 4장 R9). */
  function clearErrorOf(source, id) {
    if (state.errors.some((item) => item.source === source && item.imageId === id)) {
      clearError(source);
    }
  }

  /** 실행기 http info: 사진 상태를 묻고 그 답을 규칙에 넣습니다. 받지 못하면(끊김 등) 글은 지금처럼 'load' 자리에 띄웁니다.
      돌려주는 값: 이 답으로 그 사진의 view 가 나와 화면이 받아들였는지. 서버가 그 사진을 메모리에 두지 않아 규칙이 다시
      읽기를 시작했으면 받아들인 것으로 치지 않습니다(읽기가 끝난 뒤의 사진 상태를 다시 받습니다). */
  async function fetchInfo(cmd) {
    const id = cmd.id;
    let res = null;
    try {
      res = await requestReply('GET', '/api/images/' + encodeURIComponent(id) + clientQuery());
    } catch (e) {
      // 404(다른 창이 그 사진을 뺌)는 규칙이 '빠짐'으로 처리합니다(목록에서 지우고 잊음). 5초 목록 물음이 먼저 알았을 때와 끝이 같도록
      // '사진 번호를 찾지 못했습니다' 글을 띄우지 않습니다(재수정 1차 func-4)
      if (!(e instanceof ApiError && e.status === 404)) {
        reportError('load', e, {imageId: id});
      }
      res = replyOf(e);
    }
    const cmds = runSync({t: 'reply', req: cmd, res: res});
    await settled(cmds);
    if (cmds.some((next) => next.c === 'http' && next.kind === 'load' && next.id === id)) {
      return false;
    }
    for (const next of cmds) {
      if (next.c === 'view' && next.id === id && next.done && await next.done) {
        return true;
      }
    }
    return false;
  }

  /** 실행기 http analyze: 규칙이 만든 분석 요청을 보내고 답(202·거절·끊김)을 규칙에 넣습니다. */
  async function sendAnalysis(cmd) {
    let res = null;
    state.requesting += 1;
    busyBegin('analyze-request');
    try {
      res = await requestReply('POST', '/api/images/' + encodeURIComponent(cmd.id) + '/analyze', cmd.body);
    } catch (e) {
      res = replyOf(e);
    } finally {
      state.requesting -= 1;
      if (!state.requesting) {
        busyEnd('analyze-request');
      }
    }
    await settled(runSync({t: 'reply', req: cmd, res: res}));
    renderAll();
  }

  /** 실행기 http scale: 축척 요청을 보내고 답을 규칙에 넣습니다. 돌려주는 값: 서버가 받았으면(200) true. */
  async function sendScale(cmd) {
    const id = cmd.id;
    let res = null;
    const stamp = {};
    busyBegin('scale');
    try {
      res = await requestReply('PUT', '/api/images/' + encodeURIComponent(id) + '/scale', cmd.body, stamp);
    } catch (e) {
      res = replyOf(e);
    } finally {
      busyEnd('scale');
    }
    const ok = res.http === 200;
    if (ok && id === state.currentId) {
      // 받아들여진 값이 화면에 보일 때 dpi 칸을 맞춥니다(값에 묶음: 그보다 앞의 값이 늦게 그려져도 칸을 바꾸지 않음. 재수정 2차 R1-03)
      state.dpiSync = {id: id, text: dpiText(res.scale)};
      if (!(res.version < state.version)) {
        state.history = res.history || state.history;   // 늦게 닿은 답이 더 새 기록을 옛 것으로 되돌리지 않게(재수정 3차 (ㄴ))
      }
    }
    state.replyN = stamp.n;      // 이 답의 거절 글을 띄울지는 보낸 차례로 정합니다(syncNote 의 slotReply. 재수정 7차)
    const cmds = runSync({t: 'reply', req: cmd, res: res});
    state.replyN = null;
    await settled(cmds);
    // 판 번호 충돌로 규칙이 한 번 다시 보낸 축척(재수정 2차 R1-04): 그 답이 이 요청의 결과입니다(자로 정하기가 받아들여지면 자를 닫음)
    const again = cmds.find((next) => next.c === 'http' && next.kind === 'scale' && next.ctx && next.ctx.attempt);
    if (again && again.done) {
      let okAgain = false;
      try {
        okAgain = await again.done;
      } catch (e) {
        console.error(e);
      }
      return okAgain;
    }
    if (ok && !res.job_id) {
      await refreshList();      // 분석 전 사진: 다시 분석하지 않고 바로 바뀜
    }
    renderAll();
    return ok;
  }

  /** 실행기 http cap: [재수정 6차] 내보내기 예약의 그 사진을 정하라고 서버에 알립니다(규칙이 그 사진 줄의 누르기 전 명령·분석의 답을
      다 받은 뒤 보냄). 답은 규칙에 넣습니다(끊겼으면 규칙이 한 번 다시 보냄). 그 예약의 끝은 sendExport 가 따라가는 작업이 알립니다 */
  async function sendCap(cmd) {
    let res = null;
    try {
      res = await requestReply('POST', '/api/export/capture', cmd.body);
    } catch (e) {
      res = replyOf(e);
    }
    await settled(runSync({t: 'reply', req: cmd, res: res}));
    return res.http === 200;
  }

  /** 실행기 poll: 서버의 기다리는 작업을 끝까지 묻고(0.3초마다) 끝나면 규칙에 알립니다(R7). 어떻게 끝났는지(끝남·오류·
      밀려남)는 규칙이 다시 받은 사진 상태에서 읽습니다. 작업이 없어졌어도(404) 끝난 것과 같습니다. */
  async function followAnalysis(cmd) {
    updateTableChrome();
    updateActions();
    try {
      await followJob(cmd.job, 'analyze:' + cmd.job);
    } catch (e) {
      if (!(e instanceof ApiError)) {
        console.error(e);
      }
    }
    await settled(runSync({t: 'jobEnd', id: cmd.id, job: cmd.job}));
  }

  /** 실행기 view: 규칙이 받아들인 사진 상태를 보이는 사진 정보로 삼습니다. adoptInfo 를 부르는 곳은 여기 하나입니다.
      loaded 는 규칙이 믿는 값(cmd.loaded)입니다. 분석한 사진이면 결과도 다시 받습니다. 돌려주는 값: 받아들였는지. */
  async function showView(cmd) {
    const info = cmd.snap.loaded === cmd.loaded ? cmd.snap : Object.assign({}, cmd.snap, {loaded: cmd.loaded});
    if (!adoptInfo(info)) {
      return false;
    }
    // [재수정 3차 (ㅁ)] 그 장이 가리키는 분석(규칙의 anaKey)이 바뀌면 표에서 고른 물체를 비웁니다. 물체 번호는 분석마다 매기므로 고른 번호가
    // 다른 물체일 수 있습니다. 그래서 분석을 바꾼 답(되돌리기 등)이 Delete 앞에 닿으면 Delete 가 아무것도 하지 않고, 뒤에 닿으면 줄에 선
    // 빼기를 규칙이 보내지 않아(edit-stale) 끝(뺀 물체)이 같습니다
    if (cmd.ana !== undefined && (state.viewAna === undefined || state.viewAna.id !== info.id || state.viewAna.key !== cmd.ana)) {
      const changed = state.viewAna !== undefined && state.viewAna.id === info.id;
      state.viewAna = {id: info.id, key: cmd.ana};
      if (changed && state.selection.size) {
        // 표의 행 표시·사진의 고름·[빼기] 단추·고른 물체 칸을 함께 비웁니다(결과 표를 받기 전에도 고른 행이 보이지 않게)
        applySelection(new Set(), {anchor: null, cursor: null});
      }
    }
    if (info.analyzed) {
      // 같은 사진의 같은 판 결과가 이미 보이면 다시 받지 않습니다(결과가 바뀌면 판 번호가 오릅니다. 물체 빼기의 답처럼
      // 화면이 이미 맞춰 둔 것을 표째로 다시 그리지 않게)
      if (!state.result || state.result.image_id !== info.id || state.result.version !== info.version) {
        await loadResult(0);
      }
    } else {
      dropResult();
    }
    renderAll();
    sayDone();
    return true;
  }

  /** 끝남 알림을 받은 지금 사진의 결과를 받아 그린 뒤 화면 읽기 프로그램에 알립니다(검증 U-06. 진행 글만 읽히고 끝이
      읽히지 않았습니다). 물체 수는 받은 결과의 행 수입니다. */
  function sayDone() {
    const say = state.doneSay;
    if (!say || say.id !== state.currentId || !state.info || state.info.id !== say.id) {
      return;
    }
    state.doneSay = null;
    if (state.result && !analysisRunning()) {
      const n = state.result.rows.length;
      announce((n > 0 ? '분석이 끝났습니다. 물체 ' + n + '개입니다.' : noObjectsText())
        + (say.notice ? ' ' + say.notice : ''));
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

  /** 명령들이 낸 일(요청의 답을 규칙에 넣고 뒤따른 명령까지)이 끝나기를 기다립니다. 작업 묻기(poll)는 기다리지 않습니다. */
  async function settled(cmds) {
    for (const cmd of cmds) {
      if (cmd.done) {
        try {
          await cmd.done;
        } catch (e) {
          console.error(e);
        }
      }
    }
  }

  /** 요청이 실패했을 때 규칙에 넣을 답: 서버의 오류 답은 {http: 상태 번호, …본문}, 연결 끊김은 {http: 0}. */
  function replyOf(e) {
    if (e instanceof ApiError) {
      return Object.assign({}, e.body || {}, {http: e.status});
    }
    if (e instanceof NetworkError) {
      return {http: 0};
    }
    console.error(e);
    return {http: 500, error: {code: 'internal'}};
  }

  /** 규칙의 요청을 보냅니다. 돌려주는 값: 규칙의 꼴 {http: 상태 번호, …본문}. 실패하면 던집니다(replyOf 로 바꿈). */
  async function requestReply(method, url, body, stamp) {
    const got = await request(method, url, body, {status: true, stamp: stamp});
    return Object.assign({}, got.data || {}, {http: got.status});
  }

  /** [재수정 7차, 2026-12-18] 오류 글 자리(편집 'edit', 축척 'scale', 목록에서 빼기 'remove')에 글을 띄우거나 지울지를 답이 닿은 차례와
      무관하게 정합니다(규칙의 slotStep: 그 자리의 주인은 가장 나중에 보낸 요청). 명령을 누를 때 보내 같은 자리의 요청 여럿이 함께 가므로,
      '나중에 닿은 답이 정함'으로 두면 끝에 남는 글이 닿은 차례로 갈립니다.
      slotReply: 답 하나(ok: 받아들여짐, n: 그 요청의 보낸 차례). 돌려주는 값 'show'(그 거절 글을 띄움)·'clear'(그 자리를 지움)·null(둠).
      slotWipe: 누름이나 사용자 동작이 그 자리를 비움. 지금까지 보낸 요청의 글은 뒤에 닿아도 띄우지 않습니다(지금 보내는 요청의 것은 띄움) */
  function slotReply(slot, ok, n) {
    return PlantimgSync.slotStep(state.slots[slot], ok ? 'ok' : 'err', typeof n === 'number' ? n : state.cseq + 1);
  }

  function slotWipe(slot) {
    PlantimgSync.slotStep(state.slots[slot], 'wipe', state.cseq + 1);
  }

  /** 시험(getState().sync)이 읽는 규칙의 상태입니다. 지금 보는 사진 기준이고, 화면에는 쓰지 않습니다.
      running: 도는 중(서버가 기다리는 작업·가는 요청·모름), waiting: 분석 뒤 보내지 않은 변경, wait: 0.5초 기다림이 걸린 사진,
      ready: 보이는 사진 정보가 지금 사진의 새 정보, overlay: 받지 않은 변경, rev: 받아들인 사진 상태의 번호, loaded: 서버가 사진을
      메모리에 둔다고 믿는가, unsent: 보내지 않은 변경이 있는 사진들, error: 규칙이 든 오류, pendingJob: 보이는 사진 정보의 기다리는
      작업, scaleChanging: 축척이 바뀌는 중. */
  function syncState() {
    const st = state.sync;
    const id = state.currentId;
    const pend = state.info && state.info.id === id && state.info.sync ? state.info.sync.pending : null;
    return {
      running: id ? PlantimgSync.running(st, id) : false,
      waiting: id ? PlantimgSync.waiting(st, id) : false,
      wait: PlantimgSync.waitOf(st),
      ready: PlantimgSync.viewReady(st),
      overlay: id ? PlantimgSync.overlayOf(st, id) : null,
      rev: id ? PlantimgSync.revOf(st, id) : 0,
      loaded: PlantimgSync.loadedOf(st),
      unsent: PlantimgSync.unsent(st, null),
      error: id ? PlantimgSync.errorOf(st, id) : null,
      pendingJob: pend ? pend.job_id || null : null,
      scaleChanging: id ? PlantimgSync.pendingView(st, id) !== null : false,
      caps: PlantimgSync.capsOf(st).length,     // [재수정 6차] 기다리는 내보내기 예약의 cap 수(시험이 봄)
    };
  }

  /** 규칙의 오류 알림(cmd.status, cmd.error)을 reportError·setScaleError 가 받는 꼴로 바꿉니다. */
  function syncError(cmd) {
    if (!cmd.status) {
      return new NetworkError(TEXT.disconnected);
    }
    return new ApiError(cmd.status, {error: cmd.error || {}});
  }

  function applyState(st) {
    state.recipe = st.recipe || state.recipe;
    state.images = st.images || [];
    takeLastExport(st.last_export || null);      // [재수정 6차] 서버가 더 나중에 끝낸 기록만(답이 닿는 차례와 무관)
    if (!state.definition && state.recipe) {
      state.definition = state.recipe.definition;
    }
    renderRecipe();
    renderFileList();
    renderExport();
    updateActions();
  }

  /** 목록을 물을 때 적어 두는 표입니다. 답이 오면 onListAnswer 에 그대로 넘깁니다(그사이 이 창이 사진을 열거나 빼면 규칙이
      그 답을 쓰지 않고 다시 묻게 합니다). */
  function listTicket() {
    return PlantimgSync.listTag(state.sync);
  }

  /** 목록 답(GET /api/state)을 받음: 성공한 답은 늘 규칙에 넣습니다(사건 tick). 목록을 다시 그릴지(명령 list)·다시 물을지
      (relist)·어느 사진 상태를 다시 받을지(http info)는 규칙이 정합니다. */
  function onListAnswer(answer, ticket) {
    state.listAnswer = answer;
    const revs = {};
    for (const img of answer.images || []) {
      revs[img.id] = img.rev;
    }
    return runSync({t: 'tick', revs: revs, rev: answer.rev, tag: ticket});
  }

  /** 목록을 다시 받습니다. 그리는 일은 규칙의 명령 list 가 합니다(목록 전체 rev 가 지난번 그린 것과 다를 때만). */
  async function refreshList() {
    const ticket = listTicket();
    let answer = null;
    try {
      answer = await request('GET', '/api/state' + clientQuery());
    } catch (e) {
      reportError('state', e);
      return;
    }
    onListAnswer(answer, ticket);
  }

  /** 5초 물음의 목록 받기: refreshList 와 같고, 실패는 글 없이 넘깁니다(연결 끊김은 ping 이 알립니다). */
  async function pollList() {
    const ticket = listTicket();
    let answer = null;
    try {
      answer = await request('GET', '/api/state' + clientQuery());
    } catch (e) {
      return;
    }
    onListAnswer(answer, ticket);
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
    renderDefinitionControl();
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
        // 빼기를 눌렀는데 앞 작업이나 먼저 누른 [내보내기] 뒤로 줄에 섰거나 답을 기다림(재수정 3차 (ㄹ))
        const removing = PlantimgSync.removingOf(state.sync, img.id);
        if (removing) {
          words.push(TEXT.removing);
        }
        // data-status 는 서버 상태 그대로, data-shown-status 는 목록에 보이는 상태입니다(보내지 않은 설정이 있으면 stale).
        const item = el('div', {
          class: 'file-item' + (img.id === state.fileCursor ? ' is-active' : '') + (removing ? ' is-removing' : ''),
          role: 'option',
          id: 'file-item-' + img.id,
          'aria-selected': current ? 'true' : 'false',
          title: words.length ? img.name + ' · ' + words.join(' · ') : img.name,
          dataset: {imageId: img.id, status: img.status, shownStatus: status},
        },
        el('span', {class: 'file-dot', 'aria-hidden': 'true'}),
        el('span', {class: 'file-name', text: img.name}),
        removing ? el('span', {class: 'file-note', 'aria-hidden': 'true', text: TEXT.removing}) : null,
        el('span', {class: 'file-gap', 'aria-hidden': 'true'}),
        STATUS_ICON[status]
          ? el('span', {class: 'file-mark icon ' + STATUS_ICON[status], 'aria-hidden': 'true'})
          : el('span', {class: 'file-mark', 'aria-hidden': 'true'}),
        words.length ? el('span', {class: 'visually-hidden', text: words.join(', ')}) : null);
        // [목록에서 빼기](검증 U-09)는 항목(role="option")의 옆에 둡니다. 항목 안에 두면 항목 이름에 버튼 이름이 섞여 읽힙니다.
        const remove = el('button', {
          type: 'button', class: 'file-remove', title: TEXT.removeFromList,
          'aria-label': img.name + ' ' + TEXT.removeFromList, tabindex: img.id === tabTarget ? '0' : '-1',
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
      [재수정 3차 (ㄱ)(ㄹ)] 규칙에 알리기만 합니다. 지금 보낼지, 그 사진에 답을 기다리는 요청(분석·편집·축척 등)이 있어 그 뒤 줄에 설지,
      먼저 누른 [내보내기]가 그 사진을 내보낸 뒤로 미룰지는 규칙이 정하고, 보내는 일과 뒷일은 실행기 sendRemove 가 합니다. 줄에 선
      동안 목록에는 '빼는 중'이 보입니다. 다른 사진의 빼기가 가는 중이어도 받습니다(예전의 전역 isBusy('remove') 막음은 앞 답이 누름
      앞에 닿았는지에 따라 두 번째 빼기를 말없이 버렸음). 지금 보는 사진을 빼면 다음 사진으로 옮기고, 남은 사진이 없으면 빈 화면이 됩니다. */
  function removeImage(id) {
    // [재수정 4차 R3-05] 규칙에 넣습니다. [재수정 5차] [내보내기]를 누른 뒤 그 요청의 답 전(내보내기 잠금)이면 규칙이 받지 않고 알립니다
    // ('내보낼 내용을 정하는 중이라…'). 답 뒤면 바로 보냅니다(서버는 내보내기 요청을 받을 때 내보낼 사진을 정함)
    if (!imageBrief(id)) {
      return;
    }
    clearError('remove');
    slotWipe('remove');      // [재수정 7차] 앞서 누른 빼기의 거절이 이 누름 뒤에 닿아도 띄우지 않습니다(누름 앞에 닿았으면 위에서 지웠을 글)
    // 기다리던 숫자 변경은 보낼 때 그만 기다립니다(다시 분석이 시작되어 빼기와 엇갈리지 않게). 빼기가 거절되면 규칙이 다시
    // 기다립니다(D4)
    runSync({t: 'remove', id: id});
    renderFileList();
  }

  /** 실행기 http remove: 빼기 요청을 보내고 답을 규칙에 넣은 뒤 화면의 뒷일을 합니다. 그 사진을 읽거나 분석하는 중이면 서버가
      받지 않고(409) 그 글을 보입니다. 돌려주는 값: 뺐으면 true */
  async function sendRemove(cmd) {
    const id = cmd.id;
    const brief = imageBrief(id) || {id: id, name: '', status: ''};
    busyBegin('remove');
    if (id === state.currentId) {
      state.removing = id;             // 이 답보다 먼저 '빠짐'이 닿아도 화면을 비우는 일은 이 답에서 합니다(재수정 2차 R1-01)
      state.goneWhileRemoving = null;
    }
    let answer = null;
    let res = null;
    const stamp = {};
    try {
      answer = await request('POST', '/api/images/' + encodeURIComponent(id) + '/remove', {client: state.sync.me}, {stamp: stamp});
      res = Object.assign({}, answer, {http: 200});
    } catch (e) {
      res = replyOf(e);
      // [재수정 7차] 가장 나중에 누른 빼기의 거절만 띄웁니다(slotReply). 끊김은 가운데 알림이 따로 알립니다
      if (!(e instanceof NetworkError) && slotReply('remove', false, stamp.n) === 'show') {
        reportError('remove', e);
      }
    } finally {
      busyEnd('remove');
    }
    runSync({t: 'reply', req: cmd, res: res});
    // 빼기의 답보다 먼저 '빠짐'이 닿아 미뤄 둔 사진인지(그때 보던 사진이었음)
    const goneFirst = state.goneWhileRemoving === id;
    if (state.removing === id) {
      state.removing = null;
      state.goneWhileRemoving = null;
    }
    if (!answer) {
      if (goneFirst && id === state.currentId) {
        goneCurrent(id);               // 빼기는 거절됐지만 사진은 빠졌음(다른 창이 뺌 등): 미뤄 둔 뒷일을 지금 합니다
      }
      renderFileList();
      return false;
    }
    const wasCurrent = id === state.currentId;
    // 화면이 그 사진에 대해 간직하던 것(알림, [다시 읽기])을 지웁니다. 보내지 않은 설정은 규칙이 함께 잊습니다(R14).
    state.notes = state.notes.filter((item) => item.imageId !== id);
    dropRereadAction(id);
    // 내보내지 못한 까닭으로 이 사진을 든 오류 글(축척이 섞임 등)은 이제 맞지 않으므로 지웁니다. 그 사진에 딸린
    // 오류 글(읽지 못함, 분석·타일·편집 오류, 이어 내보내기를 그만둔 글)도 지웁니다. 읽기에 실패한 사진은 지금 보는
    // 사진이 아니어서(currentId 가 비어 있음) 아래의 wasCurrent 갈래로는 지워지지 않습니다(검증 V2-02).
    state.errors = state.errors.filter((item) => item.imageId !== id
      && (item.source !== 'export' || item.names.indexOf(brief.name) < 0));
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
      state.currentId = null;
      state.loadingId = null;
      state.info = null;
      state.version = 0;
      state.history = null;
      state.scaleError = null;
      slotWipe('scale');      // 떠난 사진에 보낸 축척의 거절이 뒤에 닿아도 띄우지 않음(재수정 7차)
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
    return true;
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
    // [재수정 6차] 내보내기 잠금으로 막던 것을 없앴습니다. 화면 이름과 차례를 실어 보내 서버가 먼저 누른 [내보내기] 뒤에 처리합니다
    clearError('open');
    clearNote('open', true);
    busyBegin('open');
    let answer = null;
    try {
      answer = await request('POST', '/api/open', Object.assign({}, body, {client: state.sync.me}));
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
      if (again && !PlantimgSync.running(state.sync, again.image_id)) {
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
    state.result = null;
    state.rowByLabel = new Map();
    state.order = [];
    state.selection = new Set();
    state.anchor = null;
    state.cursor = null;
    state.hover = null;
    viewerCall('setObjects', null);
    viewerCall('setSelection', []);
  }

  /** 목록에서 사진을 고름: 규칙에 알립니다(R17). 읽기를 시작할 때의 화면 일은 명령 http load 의 실행기(loadImage)가 합니다.
      options.reload: [다시 읽기](파일도 새로 읽음, 검증 U-02). options.broken: 타일을 받지 못한 사진(다른 창이 다른 사진을
      골라 서버가 이 사진을 내려놓았을 때)이라 지금 보는 사진이어도 새로 읽음(P-04). 기다리던 숫자 변경은 규칙이 사진을 바꾸기
      전에 보냅니다. 돌려주는 값: 규칙이 낸 명령들(읽기와 그 뒤의 사진 정보 물음까지 끝난 뒤). */
  async function selectImage(id, options) {
    const o = options || {};
    const cmds = runSync({t: 'select', id: id, draft: manualDraftValue(), reload: Boolean(o.reload),
                          force: Boolean(o.broken) || state.tilesFailed === id});
    await settled(cmds);
    const loaded = cmds.some((cmd) => cmd.c === 'http' && cmd.kind === 'load');
    if (loaded && o.focusScale && id === state.currentId && !$('scale-chip').hidden) {
      const active = document.activeElement;
      if (!active || active === document.body || active.classList.contains('path-input')) {
        $('scale-chip').focus();
      }
    }
    return cmds;
  }

  /** 실행기 http load: 사진을 읽기 시작합니다(사용자가 골랐든 규칙이 스스로 다시 읽든 같은 길). 보이던 사진 정보를 비우고
      읽기 작업을 끝까지 따라간 뒤 그 답을 규칙에 넣습니다. 다 읽으면 규칙이 사진 정보를 묻습니다. */
  async function loadImage(cmd) {
    const id = cmd.id;
    state.tilesFailed = null;
    clearError('tiles', true);
    const seq = ++state.seq.load;
    leaveRuler();
    state.loadingId = id;
    state.currentId = id;
    state.info = null;
    state.version = 0;
    state.history = null;
    state.scaleError = null;
    slotWipe('scale');      // 떠난 사진에 보낸 축척의 거절이 뒤에 닿아도 띄우지 않음(재수정 7차)
    dropResult();
    viewerCall('setImage', null);
    clearError('load');
    clearError('analyze', true);
    setFileCursor(id);
    renderAll();
    let job = null;
    let res = null;
    try {
      // reload: 지금 보는 사진이어도 파일을 다시 읽습니다(연 뒤에 바뀐 사진의 [다시 읽기], 검증 U-02).
      const answer = await request('POST', '/api/images/' + encodeURIComponent(id) + '/load', cmd.body || undefined);
      job = await followJob(answer.job_id, 'load');
      // 읽기 작업의 끝은 오류가 아니면 다 읽은 것으로 봅니다(지금 동작)
      res = {http: 200, state: job.status === 'error' ? 'error' : 'done', notice: (job.result && job.result.notice) || '',
             error: job.error || null};
    } catch (e) {
      res = replyOf(e);
      if (seq === state.seq.load) {
        reportError('load', e, {imageId: id});
      }
    }
    const mine = seq === state.seq.load;     // 그 사이에 다른 사진을 고르지 않았음
    if (mine) {
      state.loadingId = null;
      if (res.http !== 200 || res.state !== 'done') {
        state.currentId = null;
      }
      if (res.http === 200 && res.state === 'error') {
        setError('load', job.error, {imageId: id});
      }
    }
    const cmds = runSync({t: 'reply', req: cmd, res: res});
    if (!mine) {
      await settled(cmds);
      return;
    }
    if (res.http !== 200 || res.state !== 'done') {
      if (res.http === 200) {
        await refreshList();
      }
      renderAll();
      await settled(cmds);
      return;
    }
    if (res.notice) {
      toast(res.notice);
      setNote('load', {imageId: id, message: res.notice});
      dropRereadAction(id);    // 다른 길(경로 다시 붙여넣기 등)로 새로 읽었어도 그 사진의 [다시 읽기]는 지웁니다(검증 R1-06)
    } else {
      clearNote('load', true);
    }
    await settled(cmds);
    await refreshList();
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
    if (info.loaded) {
      viewerCall('setImage', info);
    }
    return true;
  }

  /** 지금 사진의 정보(와 분석했으면 결과)를 다시 받아 화면을 그립니다(사건 online 과 같은 물음). 돌려주는 값: 방금 받은
      사진 정보를 화면이 받아들였으면 true, 받지 못했거나(연결 끊김 등) 버렸으면(오래된 답, 다른 사진을 고름) false.
      기다리는 작업을 묻기 시작하는 것(poll)과 서버가 사진을 내려놓았을 때의 다시 읽기는 규칙이 정합니다. */
  async function refreshCurrent() {
    const id = state.currentId;
    if (!id) {
      return false;
    }
    const asks = runSync({t: 'online'}).filter((cmd) => cmd.c === 'http' && cmd.kind === 'info');
    let got = false;
    for (const cmd of asks) {
      let adopted = false;
      try {
        adopted = await cmd.done;
      } catch (e) {
        console.error(e);
      }
      if (cmd.id === id && adopted && id === state.currentId) {
        got = true;
      }
    }
    return got;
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
      // [재수정 4차 R3-07] 그사이 다른 사진으로 옮겼거나 더 새 물음을 보냈으면 이 물음의 오류는 띄우지 않습니다(빠진 사진의 오류가
      // 사진이 없는 화면에 남지 않게)
      if (seq !== state.seq.result || id !== state.currentId) {
        return;
      }
      if (e instanceof ApiError && e.code === 'not_analyzed') {
        dropResult();
        return;
      }
      if (e instanceof ApiError && e.status === 404 && e.code === 'not_found_image') {
        // 사진이 목록에서 빠졌습니다(다른 창이 뺌, 내 빼기가 먼저 닿음). 오류 글 대신 목록을 다시 받아 규칙이 '빠짐'으로 처리하게 합니다
        // (사진 정보 물음이 404 일 때와 같은 길: 보던 사진이면 '목록에서 빠졌습니다' 알림 하나)
        refreshList();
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
    }
    viewerCall('setObjects', {rows: result.rows, autoExcluded: result.auto_excluded, outlines: outlines});
    viewerCall('setSelection', Array.from(state.selection));
    syncMeasureLines();
    renderTable();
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

  /** '주의' 칸의 글: 뺀 물체는 '뺌', 표시(mark)와 그 뜻(계획 2.4) */
  function noteText(row) {
    const parts = [];
    if (row.user_excluded) {
      parts.push('뺌');
    }
    const flags = (row.flags || []).map((flag) => FLAG_TEXT[flag] || flag);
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
      cls = spec.role ? 'col-wide' : '';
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
    const names = (state.result && state.result.definitions) || (state.recipe && state.recipe.definitions) || [];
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
    } else if (e.key === 'Escape' && state.selection.size && !state.ruler.active) {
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

  /** 사진에서 물체를 눌렀을 때(viewer.js 의 onSelect). additive 는 Ctrl·Shift 를 누른 채 누른 것입니다. */
  function onViewerSelect(labels, info) {
    if (!state.result) {
      return;
    }
    const known = (labels || []).filter((label) => state.rowByLabel.has(label));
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
        }
      }
    }
    viewerCall('setUserExcluded', Array.from(set));
    if (state.sort.key === 'note') {
      applySort();
    }
  }

  /** 지금 사진의 분석이 도는 중인지(규칙 R6: 서버에 기다리는 요청이 있거나, 보낸 바꾸는 요청이 가는 중이거나, 연결이
      끊겨 서버가 받았는지 모르는 동안) */
  function analysisRunning() {
    return Boolean(state.currentId && PlantimgSync.running(state.sync, state.currentId));
  }

  // -- 아직 보내지 않은 설정(검증 R1-01) -------------------------------------------------
  // 분석한 사진에서 설정을 바꾸면 바로 다시 분석하지만, 두 경우에는 화면의 설정과 표의 값이 잠깐 또는 한동안 어긋납니다:
  // '수동 값'을 고르고 값을 정하지 않았을 때, 숫자 칸을 고치고 0.5초를 기다리는 동안. 그동안에는 표를 '다시 분석
  // 필요'처럼 흐리게 하고 주 버튼을 [분석]으로 두며, 내보내지 않습니다(화면에 보이는 설정으로 낸 값이라고 믿지 않게).

  /** 지금 사진(분석한 사진)에 아직 보내지 않은 설정이 있는지. 분석 전 사진의 변경은 [분석]을 누를 때 보내므로
      여기에 들지 않습니다(그때는 주 버튼이 이미 [분석]입니다). 판정은 규칙(waiting)이 합니다. */
  function settingsWaiting() {
    const info = state.info;
    if (!info || !info.loaded || state.loadingId) {
      return false;
    }
    return PlantimgSync.waiting(state.sync, info.id);
  }

  /** 내보내려는 사진 가운데 보내지 않은 설정이 남은 것(사진 요약의 목록). imageIds 를 주면 그 사진만 봅니다(규칙 unsent). */
  function unsentImages(imageIds) {
    return PlantimgSync.unsent(state.sync, imageIds || null).map((id) => imageBrief(id) || {id: id, name: id});
  }

  /** 보내지 않은 설정이 생기거나 없어졌을 때 표·주 버튼·알림을 맞춥니다.
      '보내지 않은 설정이 있어 내보내지 않았습니다'라는 글은 받지 않은 변경이 남은 사진이 하나도 없을 때만 지웁니다.
      규칙의 unsent 는 작업이 도는 사진을 뺍니다(그 사진은 작업이 끝난 뒤 이어서 내보냄). 그것만 보면 [수동 값]만 골라 둔 채
      축척 작업이 도는 동안 이 글이 지워지고, 작업이 끝나 고름이 그대로 남아도 글은 돌아오지 않습니다. 옛 화면은 이 함수를
      설정을 바꿀 때만 불러 작업이 도는 동안 글을 그대로 두었습니다(흐름 scale_pick_other_window). 분석을 시작할 때 지우는
      것은 규칙의 note clear 가 합니다. */
  function renderWaiting() {
    if (!unsentImages().length && !state.images.some((img) => PlantimgSync.overlayOf(state.sync, img.id) !== null)) {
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
    // 분석·편집이 도는 동안에도 잠그지 않습니다: 눌린 것은 Delete 와 같이 규칙이 그 사진의 줄 뒤에 둡니다(재수정 3차 (ㅁ) R2-06).
    // 내보내기 요청을 보낸 뒤(작업이 도는 동안)에도 잠그지 않습니다(서버는 요청을 받을 때 내보낼 내용을 떠 둠)
    // [재수정 6차] 내보내기 잠금(재수정 5차)을 없앴습니다: 누른 뒤의 Delete 도 평소대로 받습니다(서버가 누른 때의 내용을 정함)
    setDisabled($('exclude-button'), !canExclude, ['object-table']);
    setDisabled($('include-button'), !canInclude, ['object-table']);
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
        text = analysisRunning() ? '' : TEXT.needAnalysis;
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
    renderFileList();
    renderScale();
    renderSettings();
    renderSummary();
    renderNotices();
    renderSelected();
    renderExport();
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
      text = noOpenablePhoto() ? TEXT.noOpenable : TEXT.pickPhoto;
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
  }

  /** 목록에 사진이 있지만 모두 읽지 못한 파일일 때 참입니다. */
  function noOpenablePhoto() {
    return state.images.length > 0 && state.images.every((img) => img.status === 'failed');
  }

  /** 주 버튼(틸블루 채움)은 화면에 하나입니다: 사진이 없으면 [파일 열기], 분석 전·다시 분석 필요면 [분석],
      분석을 마쳤으면 [내보내기](계획 2.1, DESIGN 6장 '버튼'). 목록에 읽지 못한 파일만 있으면 사이드바의
      [파일 열기]입니다(검증 U-10). 아직 보내지 않은 설정이 있으면 다시 분석해야 하므로 [분석]입니다(검증 R1-01). */
  function updateActions() {
    const info = state.info;
    const loaded = Boolean(info && info.loaded && !state.loadingId);
    const running = analysisRunning();
    const analyzed = loaded && info.status === 'analyzed' && Boolean(state.result);
    let primary = 'analyze-button';
    if (!state.images.length) {
      primary = 'empty-open-files-button';
    } else if (noOpenablePhoto() && !state.currentId) {
      primary = 'open-files-button';
    } else if (analyzed && !running && !settingsWaiting()) {
      primary = 'export-button';
    }
    for (const id of ['empty-open-files-button', 'open-files-button', 'analyze-button', 'export-button']) {
      $(id).classList.toggle('is-primary', id === primary);
    }
    // 지금 사진을 분석하는 동안에는 내보내기를 잠급니다(그 사진이 말없이 빠진 채 내보내지지 않게, 검증 U-03). [재수정 4차] 내보내기
    // 요청을 보낸 뒤(작업이 도는 동안)에는 [분석]·되돌리기·다시 하기를 잠그지 않습니다(서버가 내보낼 내용을 이미 정함)
    // [재수정 6차] 내보내기 잠금(재수정 5차)을 없앴고, 내보내는 중에도 [내보내기]를 잠그지 않습니다(누를 때마다 내보냄. R4-04: 잠그면
    // 앞 내보내기의 끝을 화면이 언제 받았는지에 따라 두 번째 누름이 되거나 안 됨)
    setDisabled($('analyze-button'), !loaded || running || isBusy('analyze-request'), ['object-table']);
    setDisabled($('export-button'),
      running || !state.images.some((img) => img.status === 'analyzed'), ['reveal-button']);

    const history = state.history || {};
    // [재수정 3차 (ㄱ)(ㅁ)] 분석·편집이 도는 동안에도 잠그지 않습니다. 눌린 것은 Ctrl+Z·Ctrl+Y 와 같이 규칙이 그 사진의 줄 뒤에 두었다가
    // 보낼 때 되돌릴(다시 할) 것이 있는지 봅니다(예전에는 다른 사진의 편집이 돌아도 잠겨, 앞 답이 누름 앞에 닿았는지에 따라 눌림이 달랐음)
    const locked = !loaded;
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

  /** 다시 분석을 기다리는 새 축척(없으면 null). 규칙이 받아들인 사진 상태의 기다리는 요청이 축척을 바꾸는 중일 때만
      값이 있습니다(보기용 사본을 따로 두지 않습니다. 순서와 무관한 구조 F1) */
  function pendingScaleOf(info) {
    return info ? PlantimgSync.pendingView(state.sync, info.id) : null;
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
    $('scale-source').textContent = '출처: ' + shortSource(scale.source)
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
    $('scale-exif-box').hidden = !hasExif || scale.from === 'exif';
    if (hasExif) {
      $('scale-exif-line').textContent = 'EXIF 후보: ' + fileDpiText(exif);
    }

    const warnings = clear($('scale-warnings'));
    for (const w of shownScaleWarnings()) {
      warnings.append(warningNode(w));
    }

    renderDpiField(info.id, scale);
    updateDpiApply();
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
  }

  function updateDpiApply() {
    const value = $('dpi-input').value.trim();
    setDisabled($('dpi-apply-button'), value === '' || value === state.dpiShown, ['dpi-input']);
  }

  /** 축척 오류 글을 지웁니다(상황이 바뀌었을 때: 자를 다시 잼, 점을 찍음, dpi 를 고쳐 씀. 검증 D-02). */
  function clearScaleError() {
    slotWipe('scale');       // [재수정 7차] 앞서 보낸 축척의 거절이 이 동작 뒤에 닿아도 띄우지 않습니다(앞에 닿았으면 여기서 지웠을 글)
    if (state.scaleError) {
      setScaleError(null);
    }
  }

  /* [재수정 6차] 내보내기 잠금(exportFenceOn·exportLockOn·exportLocked·renderLocks 의 잠그는 칸)은 없앴습니다. [같은 폴더에 적용]은
     규칙의 줄 명령으로 보내고([재수정 6차 R5-03]), [다시 읽기]도 내보내는 동안 막지 않습니다: 서버가 예약이 닿은 때(누른 때)의 내용을
     정하므로, 누른 뒤의 일이 내보낸 파일을 바꾸지 않습니다. 막으면 앞 내보내기의 끝을 화면이 언제 받았는지에 따라 같은 누름이
     받아들여지거나 거절되었습니다(PHASE4_PLAN 24.8 의 51) */

  function setScaleError(e) {
    state.scaleError = e ? {message: e.message, advice: e.advice || ''} : null;
    renderScale();
    if (e) {
      openInspectorForNotice();
      announce(e.message + ' ' + (e.advice || ''));
    }
  }

  /** 규칙 밖의 요청(같은 폴더에 축척 적용)이 409 version_conflict 를 받았을 때: 답에 든 사진 상태를 규칙의 같은 판정에
      넣습니다(사건 snap. 받아들이면 명령 view 가 화면에 보입니다). 상태가 없으면 지금 사진을 다시 묻습니다. 서버의 글은 부른
      쪽이 보입니다. */
  async function adoptConflict(e) {
    const st = e.body && e.body.state;
    if (st && st.sync) {
      await settled(runSync({t: 'snap', snap: st}));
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

  /** PUT /api/images/<id>/scale. body: {method: 'dpi'|'points'|'none', ...}. 규칙에 알리고 그 요청의 답을 기다립니다.
      분석한 사진이면 서버가 다시 분석하는 작업을 넣고, 규칙이 사진 상태에서 그 작업을 찾아 묻습니다. 돌려주는 값: 서버가
      받았으면 true */
  async function putScale(body) {
    const id = state.currentId;
    if (!id || !state.info) {       // 내보내는 동안에도 규칙에 넣음(재수정 5차: 내보내기 잠금 동안이면 규칙이 받지 않고 알림)
      return false;
    }
    // 앞 축척 요청의 답을 기다리는 동안이면 규칙이 줄에 두었다가 그 답 뒤에 보냅니다(예전에는 버림. 재수정 1차 func-3).
    // [재수정 3차 (ㄱ)] 그 사진의 분석·편집·되돌리기의 답과 판이 오른 사진 상태를 기다리는 동안에도 줄에 섭니다. 줄에 섰으면 그 축척이
    // 나가 받아들여졌는지를 기다립니다(자로 정하기의 자가 앞 답이 누름 앞에 닿았든 뒤에 닿았든 같게 닫히도록)
    setScaleError(null);
    slotWipe('scale');       // [재수정 7차] 누를 때 그 자리를 비움: 앞서 보낸 축척의 거절은 뒤에 닿아도 띄우지 않습니다
    const sent = runSync({t: 'scale', scale: body}).find((cmd) => cmd.c === 'http' && cmd.kind === 'scale');
    let ok = false;
    try {
      if (sent) {
        ok = await sent.done;
      } else if (PlantimgSync.queuedOf(state.sync, id).indexOf('scale') >= 0) {
        ok = await new Promise((resolve) => state.scaleWaiters.push({id: id, resolve: resolve}));
      }
    } catch (e) {
      console.error(e);
    }
    restoreFocus();
    return ok;
  }

  function applyDpi() {
    const value = parseNumber($('dpi-input').value);
    if (value === null) {
      return;
    }
    putScale({method: 'dpi', dpi: value});
  }

  /** [같은 폴더에 적용]. [재수정 6차 R5-03] 규칙의 줄 명령으로 넣습니다(앞서 보낸 내 축척·편집의 답 뒤에 나감. 서버는 화면 이름이
      있으면 판 번호 대신 창마다 판정). 예전에는 화면이 본 판 번호로 바로 보내, 다른 창의 변경이나 내 앞 편집의 답이 누름 앞에 닿았는지에
      따라 받아들여지거나 409 가 되었습니다 */
  function applyScaleToFolder() {
    const id = state.currentId;
    // 앞 축척 요청의 답을 기다리는 동안(busy 'scale')에는 단추가 잠겨 있어 누를 수 없습니다(renderScale). 아래 막음은 그 잠김과 같은 뜻
    if (!id || !state.info || isBusy('scale')) {
      return;
    }
    setScaleError(null);
    slotWipe('scale');       // [재수정 7차] 누를 때 그 자리를 비움: 앞서 보낸 축척의 거절은 뒤에 닿아도 띄우지 않습니다
    runSync({t: 'folder'});
  }

  /** 실행기 http folder: [같은 폴더에 적용] 요청을 보내고 답을 규칙에 넣습니다. 받아들여지면 몇 장에 적용했는지 알리고(규칙이 목록을
      다시 받음), 거절되면 규칙이 그 글('folder')을 축척 칸 아래에 띄웁니다(409 이면 그 사진 상태도 규칙이 받음) */
  async function sendFolder(cmd) {
    const id = cmd.id;
    let res = null;
    const stamp = {};
    busyBegin('scale');
    try {
      res = await requestReply('POST', '/api/images/' + encodeURIComponent(id) + '/scale/apply-folder', cmd.body, stamp);
    } catch (e) {
      res = replyOf(e);
    } finally {
      busyEnd('scale');
    }
    state.replyN = stamp.n;
    const cmds = runSync({t: 'reply', req: cmd, res: res});
    state.replyN = null;
    if (res.http === 200) {
      let text = res.applied > 0 ? '같은 폴더의 사진 ' + res.applied + '장에 적용했습니다.'
        : '같은 폴더에 축척을 바꿀 사진이 없습니다.';
      if (res.needs_reanalysis > 0) {
        text += ' 다시 분석해야 하는 사진은 ' + res.needs_reanalysis + '장입니다.';
      }
      toast(text);
      announce(text);
      const skipped = res.skipped || [];
      if (skipped.length) {
        setNote('scale-folder', {title: '축척을 적용하지 못한 사진 ' + skipped.length + '개', items: skippedItems(skipped)});
      } else {
        clearNote('scale-folder');
      }
    }
    await settled(cmds);
    renderAll();
    return res.http === 200;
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
    viewerCall('setMode', 'pan');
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
      !(distance > 0) || $('ruler-length-input').value.trim() === '', ['ruler-length-input']);
  }

  async function applyRuler() {
    // [적용]을 쓸 수 없는 때(두 점이 모자람, 두 점이 같은 자리, 길이가 비어 있음)에는 길이 칸에서 Enter 를 눌러도
    // 보내지 않습니다. 할 일은 안내 줄에 이미 적혀 있습니다(검증 R1-05).
    if (!(rulerDistance() > 0) || $('ruler-length-input').value.trim() === '') {
      return;
    }
    const id = state.currentId;
    const ok = await putScale({method: 'points', points: state.ruler.points,
                               real_length_mm: parseNumber($('ruler-length-input').value)});
    if (ok && state.currentId === id) {
      leaveRuler();
    }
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
  /** 화면에 보일 설정: 서버의 설정(기다리는 요청이 있으면 그 설정) 위에 아직 받지 않은 변경(규칙 R5). */
  function shownSettings() {
    const info = state.info;
    const shown = PlantimgSync.shown(state.sync, info.id);
    if (shown) {
      return shown;
    }
    return {overlay: null, method: info.settings.method, value: info.settings.value,
            resolved: Object.assign({}, info.settings.resolved || {})};
  }

  function minAreaKey(minArea) {
    return minArea && minArea.unit === 'mm2' ? 'min_area_mm2' : 'min_area_px';
  }

  // -- 까락·지경 제거(SG 화면 단계 B, 사용자 결정 2026-12-10 '원형으로', 추천 5) ------------------------------
  // 세기 N(정수, 0이면 끔)과 요소 모양(원형 'disk' · 정사각형 'rect'). 엔진은 폭이 2N + 1 px 보다 가는 부분을 지웁니다.

  function thinLimits() {
    return (state.recipe && state.recipe.thin_limits) || THIN_LIMITS_DEFAULT;
  }

  /** 까락·지경 제거 칸을 보일지: 종자 레시피(recipe.sg)이고 서버 설정에 그 열쇠가 있을 때입니다. 이름이 종자의
      까락·지경이라 잎·줄기 단면 레시피에는 보이지 않습니다(헷갈리지 않게). */
  function thinShown() {
    const recipe = state.recipe || {};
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
    setSegmented($('method-control'), shown.method);
    $('manual-row').hidden = shown.method !== 'manual';
    $('manual-help').hidden = shown.method !== 'manual';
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
    pending.hidden = hint === '';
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
  }

  /** 설정을 바꿉니다. change: {method, value, settings: {이름: 값}, reset}. options.wait 이면 0.5초 기다렸다가 보냅니다.
      보낼지, 기다릴지([수동 값]만 골랐을 때, 숫자 칸), 분석 전이라 기억만 할지는 규칙이 정합니다(R16). 숫자를 칠 때마다
      0.5초를 다시 셉니다. */
  function changeSetting(change, options) {
    const id = state.currentId;
    const info = state.info;
    if (!id || !info || !info.loaded) {      // 내보내는 동안에도 규칙에 넣음(재수정 4차)
      return;
    }
    const wait = Boolean(options && options.wait);
    runSync({t: 'change', change: change, wait: wait, draft: manualDraftValue()});
    if (wait && PlantimgSync.waitOf(state.sync) === id) {
      waitNumber(id);
    }
    renderSettings();
  }

  /** 수동 값 칸에 적혀 있는 값(미리 채운 지금 임계값 포함, 검증 U-04). [수동 값]을 골랐는데 보낼 값이 없으면 규칙이
      이 값을 보낼 값으로 삼습니다. 숫자가 아니면 null. */
  function manualDraftValue() {
    return parseNumber($('manual-input').value);
  }

  /** 그 사진의 숫자 칸 변경이 0.5초를 기다리는 중인지(아직 보내지 않음). 기다리는 동안 다른 분석 작업(축척 바꾸기 등)이
      끝나도 그 변경은 지우지 않습니다. 곧 그 값으로 다시 분석합니다(SG 화면 재수정 2차 RC-01). */
  function numberWaiting(id) {
    const entry = timers.get('settings');
    return Boolean(entry) && entry.owner === id;
  }

  /** 아직 보내지 않은 설정 값 하나를 버립니다(숫자 칸을 비웠을 때). 그것 말고 기다리던 변경이 없으면 보내려던
      다시 분석도 그만둡니다(규칙 clearSetting). */
  function dropPendingSetting(key) {
    runSync({t: 'clearSetting', key: key});
    renderWaiting();
  }

  /** 지금 보는 사진의 분석을 누름([분석]·Enter 등): 규칙에 알립니다. 무엇을 실어 보내고, 판 번호가 어긋나면 다시 보내고,
      오류 글을 어떻게 띄울지는 규칙(sync.js)이 정합니다. */
  function startAnalysis(id) {
    if (!id || id !== state.currentId || !state.info || !state.info.loaded) {     // 내보내는 동안에도 규칙에 넣음(재수정 4차)
      return;
    }
    runSync({t: 'analyze', draft: manualDraftValue()});
    renderAll();
  }

  /** 알림 실행기: 규칙이 그 사진의 분석 뒤에 이어서 하려던 내보내기를 그만뒀습니다(검증 R1-02·R2-01). failed 이면 내보내지
      않았다고 알립니다(분석의 오류 글은 따로 보입니다). */
  function dropExportAfter(id, failed) {
    // '…끝나면 이어서 내보냅니다.'라던 잠깐 알림이 아직 보이면 바로 거둡니다. 내보내지 않는다는 글과 반대되는 글이
    // 함께 보이지 않게 합니다(검증 R2-03). 다른 알림은 건드리지 않습니다.
    hideToast([TEXT.exportAfterAnalysis, TEXT.exportAfterRunning, TEXT.exportAfterLine]);
    if (failed) {
      setError('export-chain', {message: TEXT.exportChainMessage, advice: TEXT.exportChainAdvice}, {imageId: id});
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
    line.append(valueItem('프로그램이 뺀 물체', String(summary.auto_excluded || 0)));
    line.append(valueItem('내가 뺀 물체', String(summary.n_user_excluded || 0)));
    renderSgMeanNote();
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
    box.append(valueList(result.columns.filter((c) => !c.group), row));
    for (const name of result.definitions) {
      const columns = result.columns.filter((c) => c.group === name);
      if (columns.length) {
        // 'SG' 소제목 아래 값은 이름에 '(SG)'를 붙입니다. 위 ImageJ 묶음에도 면적·둘레·원형도가 있어, 이름만으로는 같은
        // 값이 둘로 보였습니다(SG 화면 재수정 UX-04). Feret·타원·사각형 묶음의 이름은 예전 그대로입니다.
        box.append(el('div', {class: 'small-head', text: name, title: name === SG_DEFINITION ? TEXT.sgTitle : null}),
          valueList(columns, row, name === SG_DEFINITION));
      }
    }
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
    // SG 를 보며 내보냈으면(서버 기록의 qa_lines) QA 그림에 SG 길이·폭 선이 들어갔다고 한 줄 적습니다(SG 화면 단계 C).
    const qaLines = $('export-qa-lines');
    qaLines.textContent = last.qa_lines === true ? TEXT.exportQaLines : '';
    qaLines.hidden = last.qa_lines !== true;
    $('export-folder-path').textContent = last.folder || '';
  }

  // ---------------------------------------------------------------------------
  // 빼기·되살리기·되돌리기·다시 하기(계획 4장)
  // ---------------------------------------------------------------------------

  /** 편집 요청 하나(빼기·되살리기·되돌리기·다시 하기)를 규칙에 넣습니다. 보내기와 뒷일은 실행기 sendEdit 가 합니다. 돌려주는 값:
      서버의 답 또는 null(보내지 않았거나 규칙이 줄에 둠) */
  async function editRequest(path, body) {
    const id = state.currentId;
    if (!id || !state.info) {        // 내보내는 동안에도 규칙에 넣음(내보내기 잠금 동안이면 규칙이 받지 않고 알림. 재수정 5차)
      return null;
    }
    const kind = path === '/undo' ? 'undo' : (path === '/redo' ? 'redo' : 'edit');
    // 판 번호는 규칙이 채웁니다. 사진을 다 읽지 않았으면 보내지 않습니다. [재수정 7차 R6-01] 앞 요청이 도는 동안에 누른 것도 규칙이
    // 누를 때 바로 보내고(실행기 sendEdit), 서버가 창마다 누른 차례(cseq)로 처리합니다. 분석이 도는 중이면 서버가 409 busy 로 받지 않아
    // 글이 뜨고, 빼기·되살리기는 누를 때 보던 분석의 보관본 번호(aid)를 실어 그사이 분석이 바뀌었으면 서버가 받지 않습니다(알림 edit-stale).
    // 예전(재수정 1~6차)에는 규칙이 줄에 두었다가 보냈습니다(줄을 기다리는 동안 빼기·내보내기가 끼어들어 끝이 갈림: R6-01~R6-03)
    const sent = runSync(kind === 'edit' ? {t: 'edit', body: body || {}} : {t: kind})
      .find((cmd) => cmd.c === 'http' && cmd.kind === kind);
    return sent && sent.done ? sent.done : null;
  }

  /** 실행기 undo·redo·edit: 편집 요청을 보내고 뒷일을 합니다. 되돌리기·다시 하기가 받아들여지면 알립니다. 돌려주는 값: 서버의 답 또는 null */
  async function sendEdit(cmd) {
    const answer = await applyEdit(cmd);
    if (answer && cmd.kind === 'edit' && cmd.ctx && cmd.ctx.queued && answer.done_text) {
      announce(answer.done_text);        // 줄에 두었다가 보낸 빼기·되살리기: 누른 excludeSelected 는 이 답을 기다리지 않음(R1-06)
    }
    if (answer && cmd.kind !== 'edit') {
      const done = cmd.kind === 'undo' ? '되돌렸습니다' : '다시 했습니다';
      const text = answer.done_text ? done + '(' + answer.done_text + ').' : done + '.';
      toast(text);
      announce(text);
    }
    return answer;
  }

  /** 편집 요청 하나를 보내고 답의 changed 에 따라 필요한 것만 고칩니다. 돌려주는 값: 서버의 답 또는 null */
  async function applyEdit(cmd) {
    const id = cmd.id;
    const path = cmd.kind === 'edit' ? '/edit' : '/' + cmd.kind;
    const sent = cmd;
    busyBegin('edit');
    updateActions();
    let answer = null;
    let res = null;
    const stamp = {};
    try {
      answer = await request('POST', '/api/images/' + encodeURIComponent(id) + path, sent.body, {stamp: stamp});
      res = Object.assign({}, answer, {http: 200});
    } catch (e) {
      res = replyOf(e);        // 판 번호가 어긋났으면(409) 답에 든 사진 상태를 규칙이 받습니다
      // [재수정 5차 R4-06] 그 사진이 이미 빠졌으면(404 not_found_image) 글을 띄우지 않습니다: 규칙이 빠짐으로 보고 목록을 다시 받습니다
      // (다른 창이 뺀 것을 목록 묻기로 먼저 알았을 때와 같게)
      // [재수정 7차 R6-01] 누를 때 바로 보낸 명령을 서버가 앞 명령 뒤에 처리하다 받지 않은 것 가운데, 되돌릴(다시 할) 것이 없음은
      // 예전에 줄에서 말없이 버리던 것과 같게 글을 띄우지 않고, 누른 뒤 분석이 바뀜(edit_stale)은 규칙이 알림(edit-stale)을 띄웁니다
      const quiet = e instanceof ApiError && e.status === 409
        && (e.code === 'nothing_to_undo' || e.code === 'nothing_to_redo' || e.code === 'edit_stale');
      // [재수정 7차, 2026-12-18] 편집 오류 글 자리의 주인은 가장 나중에 보낸 편집 요청입니다(slotReply): 더 나중에 누른 요청의 답이 이미
      // 글을 띄웠거나 지웠으면 이 거절 글은 띄우지 않습니다(이 답이 먼저 닿았으면 그 답이 바꾸거나 지웠을 글). 그 사진이 그사이 목록에서
      // 빠졌으면 글을 띄우지 않고 그 자리만 비웁니다(먼저 닿았으면 빠질 때 함께 지워졌을 글)
      if (!quiet && !(e instanceof NetworkError) && !(e instanceof ApiError && e.status === 404 && e.code === 'not_found_image')
          && slotReply('edit', false, stamp.n) === 'show') {
        if (imageBrief(id)) {
          reportError('edit', e, {imageId: id});
        } else {
          clearError('edit');
        }
      }
    } finally {
      busyEnd('edit');
    }
    const cmds = runSync({t: 'reply', req: sent, res: res});
    if (!answer) {
      await settled(cmds);
      return null;
    }
    // [재수정 7차] 받아들여진 답은 그보다 앞서 보낸 요청의 거절 글만 지웁니다. 더 나중에 누른 요청의 거절 글이 이미 떠 있으면 두고
    // (예전에는 늦게 닿은 앞 요청의 답 200 이 뒤에 누른 요청의 거절 글을 지움: undo_queued_other 의 'held' 갈래에서 찾음)
    if (slotReply('edit', true, stamp.n) === 'clear') {
      clearError('edit');
    }
    if (id !== state.currentId) {
      return answer;
    }
    // [재수정 3차 (ㄴ) R2-03] 보이는 사진 정보(state.info)는 규칙의 view 명령(뒤따르는 사진 정보를 규칙이 받아들일 때)으로만 바뀝니다.
    // 여기서 고치면 늦게 닿은 답이 더 새 판을 옛 판으로 되돌립니다. 판 번호·기록·뺀 물체도 이 답이 화면이 이미 받은 것보다 옛 것이면
    // 고치지 않습니다(앞으로만)
    const fresh = !(answer.version < state.version);
    state.version = Math.max(state.version, answer.version);
    if (fresh) {
      state.history = answer.history || state.history;
    }
    const changed = answer.changed || [];
    if (changed.indexOf('analysis') >= 0 || changed.indexOf('scale') >= 0 || !state.result) {
      // 분석이나 축척이 바뀌었습니다: 사진 정보와 결과를 다시 받습니다.
      // 앞 분석의 알림('뺀 물체가 풀렸습니다. Ctrl+Z로 …')은 되돌린 뒤에는 맞지 않으므로 지웁니다.
      clearNote('analysis', true);
      await settled(cmds);
      await refreshList();
      return answer;
    }
    if (changed.indexOf('exclusions') >= 0 && fresh && state.result.image_id === id) {
      applyUserExcluded(answer.user_excluded || []);
      if (answer.summary) {
        state.result.summary = answer.summary;
      }
      state.result.version = answer.version;
      renderSummary();
      renderSelected();
    }
    if (fresh && answer.status && state.info && answer.status !== state.info.status) {
      refreshList();             // 목록의 상태 글(보이는 사진 정보의 상태는 뒤따르는 view 가 바꿈)
    }
    renderView();
    updateTableChrome();
    updateActions();
    restoreFocus();          // [빼기]를 키보드로 눌렀으면 버튼이 잠기면서 잃은 초점을 표로 돌려줍니다(검증 U-05)
    return answer;
  }

  /** 표가 보이는 사진 정보의 판과 맞는지(맞지 않으면 새 결과를 받는 중이라 고른 번호가 다른 물체일 수 있음. 재수정 3차 (ㅁ)) */
  function tableCurrent() {
    return Boolean(state.result && state.info && state.result.image_id === state.info.id
      && !(state.result.version < state.info.version));
  }

  /** 고른 물체를 뺍니다(Delete, [빼기]). 이미 뺀 것은 건너뜁니다. [재수정 3차 (ㄱ)(ㅁ)] 분석·축척·앞 편집이 도는 중이어도 규칙에
      넣습니다(규칙이 그 사진의 줄 뒤에 두었다가 보냄. 보낼 때 분석이 바뀌었으면 보내지 않고 알림). 단추와 Delete 가 같은 길입니다 */
  async function excludeSelected() {
    if (!tableCurrent()) {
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
    if (!tableCurrent()) {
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

  /** 되돌리기·다시 하기를 규칙에 넣을 수 있는지: 지금 사진을 다 읽었음. [재수정 3차 (ㄱ)(ㄷ) R2-04] 지금 보낼지, 그 사진의 앞 요청 뒤
      줄에 둘지, 되돌릴(다시 할) 것이 없어 보내지 않을지는 규칙이 그 사진의 줄과, 보내는 순간 받아들인 되돌리기 기록으로 정합니다.
      예전에는 다른 사진의 축척·편집이 돌면(전역 isBusy) 되돌릴 것이 없는 사진에서도 보내 409 글이 남았습니다(재수정 1차 func-3 의
      historyBusy). 단추의 잠김은 보이는 표시일 뿐이고 Ctrl+Z·Ctrl+Y 는 늘 규칙에 넣습니다 */
  function historyReady() {
    return Boolean(state.info && state.info.loaded && !state.loadingId);
  }

  async function undo() {
    if (!historyReady()) {
      return;
    }
    await editRequest('/undo');          // 알림은 실행기 sendEdit 가 띄웁니다
  }

  async function redo() {
    if (!historyReady()) {
      return;
    }
    await editRequest('/redo');
  }

  // ---------------------------------------------------------------------------
  // 내보내기(계획 8장)와 결과 폴더 열기
  // ---------------------------------------------------------------------------

  function leftOutItems(list) {
    return (list || []).map((item) => item.name + ': ' + item.reason + (item.advice ? ' ' + item.advice : ''));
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
    if (!imageBrief(id)) {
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

  /** [내보내기]·Ctrl+S: 규칙에 알립니다. 무엇을 실을지(payload)는 누를 때 정합니다: 누를 때 보던 정의로 내보냅니다(SG 화면 단계 C).
      [재수정 6차] 누를 때마다 규칙이 바로 서버에 내보내기 예약을 보냅니다(내보내는 중에 다시 누른 것도 받음. R4-04). 서버가 그 요청이
      닿은 때를 누른 때로 삼아 사진마다 내보낼 내용을 정하고, 기다릴 것(돌던 분석, 앞서 누른 축척·편집)은 끝난 결과를 넣습니다.
      보내지 않은 설정이 남은 사진이 있으면 내보내지 않고 알립니다(검증 R1-01). */
  function startExport(imageIds, definition) {
    const payload = {imageIds: imageIds || null, definition: definition || state.definition || null};
    runSync({t: 'export', draft: manualDraftValue(), payload: payload, ids: imageIds || null});
  }

  /** 결과 폴더 번호('e12')의 차례 수(서버가 내보내기를 끝낸 차례). 모르면 0 */
  function exportSerial(record) {
    const m = record && typeof record.export_id === 'string' ? /^e(\d+)$/.exec(record.export_id) : null;
    return m ? Number(m[1]) : 0;
  }

  /** 마지막 내보내기 기록을 바꿉니다. 서버가 더 나중에 끝낸 것(결과 폴더 번호가 큰 것)만 받습니다: 여러 내보내기의 답이나 목록이
      닿는 차례가 달라도 서버의 마지막 내보내기(last_export)와 같은 것이 남습니다(재수정 6차). 돌려주는 값: 바꿨으면 true */
  function takeLastExport(record) {
    if (!record || (state.lastExport && exportSerial(record) < exportSerial(state.lastExport))) {
      return false;
    }
    state.lastExport = record;
    return true;
  }

  /** 실행기 export: 내보내기 예약을 보내고 작업을 끝까지 따라갑니다. cmd: 규칙의 명령 {payload, key, hold, seqs, cur}.
      payload 는 누를 때 정한 것({imageIds, definition}). sent: 그 요청의 답을 받으면(받아들여졌든 거절됐든 끊겼든) 부름.
      [재수정 6차] 여러 번 누르면 여럿이 함께 돕니다. 화면에 보이는 것은 답이 닿는 차례와 무관하게 정합니다:
        - 오류 글은 가장 나중에 누른 내보내기의 것만 띄웁니다(누를 때 앞 내보내기의 글을 지우므로, 앞 것의 답이 누름 뒤에 닿아도 띄우지 않음)
        - 마지막 내보내기 기록과 빠진 사진 글은 서버가 더 나중에 끝낸 것을 보입니다(takeLastExport) */
  async function sendExport(cmd, sent) {
    const payload = cmd.payload || {};
    const imageIds = payload.imageIds || null;
    state.exportPressed += 1;
    const order = state.exportPressed;
    const latest = () => order === state.exportPressed;
    clearError('export-unsent', true);
    clearError('export-chain', true);
    clearError('export');
    state.exportsRunning += 1;
    if (state.exportsRunning === 1) {
      busyBegin('export');
    }
    updateActions();
    let exported = false;
    try {
      let answer = null;
      try {
        const body = imageIds ? {image_ids: imageIds} : {};
        if (payload.definition) {
          body.definition = payload.definition;
        }
        Object.assign(body, {client: state.sync.me, key: cmd.key, hold: cmd.hold || [], seqs: cmd.seqs || {},
                             cur: cmd.cur || null, ok_job: cmd.ok || null, away: cmd.away || 0});
        answer = await request('POST', '/api/export', body);
      } catch (e) {
        if (latest()) {
          reportError('export', e, {items: e instanceof ApiError ? leftOutItems(e.body.left_out) : []});
        }
        return;
      } finally {
        if (sent) {
          sent();                // 그 요청의 답을 받음(규칙은 셈만 함)
        }
      }
      let job = null;
      try {
        job = await followJob(answer.job_id, 'export:' + answer.job_id);
      } catch (e) {
        if (latest()) {
          reportError('export', e);
        }
        return;
      }
      if (job.status === 'error') {
        const error = job.error || {};
        if (error.code === 'export_chain') {
          // 누를 때 보던 사진의 기다리던 분석이 오류로 끝나 서버가 예약을 그만둠: 예전 이어 내보내기가 그만둘 때와 같게 규칙이 글을 띄움
          runSync({t: 'chain', id: error.image_id || cmd.cur || null, job: error.job_id || null, key: cmd.key});
        } else if (error.code === 'export_stopped' && PlantimgSync.stoppedOf(state.sync, cmd.key)) {
          // 화면이 그만둔 예약(받지 않은 변경·오류 글): 그 글은 이미 띄웠습니다
        } else if (latest()) {
          exportFailed(error);
        }
        return;
      }
      if (job.status !== 'done') {
        return;
      }
      const result = job.result || {};
      const leftOut = result.left_out || answer.left_out || [];
      result.left_out = leftOut;
      const shownNow = takeLastExport(result);
      renderExport();
      // 알림에 무엇을 내보냈는지 적습니다(검증 U-03): 사진 수, 물체 수, 빠진 사진 수, 분석하지 않아 들어가지 않은 수.
      const exportedIds = result.image_ids || answer.image_ids || [];
      const photos = exportedIds.length;
      let text = '사진 ' + photos + '장, 물체 ' + (isNumber(result.n_rows) ? result.n_rows : 0) + '개를 ' + TEXT.exported;
      if (leftOut.length) {
        text += ' ' + leftOut.length + '장은 빠졌습니다.';
      }
      // [재수정 6차] 내보낸 사진은 세지 않습니다. 누를 때 돌던 분석에 핀한 내보내기는 그 분석이 끝나자 서버에서 바로 끝나
      // 화면의 목록(state.images)이 아직 '분석 전'일 수 있습니다(그 사진을 '분석하지 않아 들어 있지 않음'으로 잘못 세지 않게)
      const notAnalyzed = imageIds ? 0
        : state.images.filter((img) => (img.status === 'new' || img.status === 'ready')
                                       && exportedIds.indexOf(img.id) < 0).length;
      if (notAnalyzed > 0) {
        text += ' 분석하지 않은 사진 ' + notAnalyzed + '장은 들어 있지 않습니다.';
      }
      toast(text);
      announce(text);
      if (shownNow) {
        // 빠진 사진 글은 보이는 마지막 내보내기의 것입니다(누를 때 지우지 않음: 앞 내보내기가 누름 앞에 끝났든 뒤에 끝났든 같게)
        if (leftOut.length) {
          setNote('export', {title: '내보내지 않은 사진 ' + leftOut.length + '개', items: leftOutItems(leftOut)});
          // 빠진 사진의 까닭이 보이게 합니다: 좁은 화면이면 인스펙터를 열고, 그 글이 보이는 곳까지 올립니다.
          openInspectorForNotice();
          const shown = $('notice-list').querySelector('.notice[data-source="export"]');
          if (shown) {
            shown.scrollIntoView({block: 'nearest'});
          }
        } else {
          clearNote('export', true);
          renderNotices();
        }
      }
      exported = true;
    } finally {
      state.exportsRunning = Math.max(0, state.exportsRunning - 1);
      if (state.exportsRunning === 0) {
        busyEnd('export');
      }
      updateActions();
      if (exported) {
        // 다음 할 일은 결과 폴더를 여는 것입니다. 초점이 [내보내기]에 있거나 없으면 [폴더 열기]로 옮깁니다(U-05).
        const active = document.activeElement;
        const reveal = $('reveal-button');
        if ((!active || active === document.body || active === $('export-button')) && reveal.offsetParent !== null) {
          reveal.focus();
        }
      }
    }
  }

  /** 마지막 내보내기의 [폴더 열기]: 서버가 만든 결과 폴더만 엽니다(번호로 가리킴). */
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
                                          run: () => selectImage(id, {broken: true})}]});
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
      if (state.ruler.active) {
        e.preventDefault();
        leaveRuler();
        $('scale-ruler-button').focus();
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
      // [재수정 6차] 내보내는 중에 누른 Ctrl+S 도 내보냅니다(두 번 누르면 두 번. R4-04)
      if (!$('export-button').disabled || isBusy('export') || analysisRunning() || isBusy('analyze-request')) {
        startExport();
      }
      return;
    }
    if (isTextField(e.target) || e.altKey) {
      return;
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
    on('undo-button', 'click', undo);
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

    // 개체별 표
    wireSegmented($('definition-control'), setDefinition);
    on('object-table-head', 'click', onHeaderClick);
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
    wireSplitter();
    window.addEventListener('resize', onWindowResize);

    // 축척
    on('dpi-input', 'input', () => {
      clearScaleError();          // 값을 고쳐 쓰기 시작하면 앞 오류 글은 지웁니다(검증 D-02)
      state.dpiSync = null;       // 고쳐 쓰는 글은 앞서 적용한 값이 늦게 보여도 덮지 않습니다(재수정 2차 R1-03)
      updateDpiApply();
    });
    onEnter('dpi-input', applyDpi);
    on('dpi-apply-button', 'click', applyDpi);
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
        definition: state.definition,
        sort: {key: state.sort.key, dir: state.sort.dir},
        images: state.images.length,
        busy: Array.from(state.busy),
        offline: state.offline,
        hasViewer: Boolean(viewer),
        exportAfter: Boolean(PlantimgSync.exportAfterOf(state.sync)),   // 분석이 끝나면 이어서 내보내기로 해 두었는지(검증 R2-01)
        // SG 화면 단계 B: 표의 열(id 순서. 정의 밖 열은 열 key, 역할 열은 'role:length' 등), 고를 수 있는 정의,
        // 까락·지경 제거 칸에 보이는 설정(세기·모양, 보이는지, 칸 아래 오류 글이 있는지)
        columns: state.result ? tableColumns().map((spec) => spec.id) : [],
        definitions: Array.from($('definition-control').querySelectorAll('.seg')).map((item) => item.dataset.value),
        thin: thinState(),
        sync: syncState(),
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
    const me = makeClientName();
    state.sync = PlantimgSync.create(me, null);
    wire();
    createViewer();
    restoreTableHeight();
    renderAll();
    let st = null;
    try {
      st = await request('GET', '/api/state' + clientQuery());
    } catch (e) {
      reportError('state', e);
      schedulePing(PING_LOST_MS);
      return;
    }
    // 레시피(기본값 쓰기의 바탕)를 받았으니 규칙을 그것으로 다시 만듭니다. 아직 넣은 사건이 없습니다
    state.sync = PlantimgSync.create(me, st.recipe || null);
    onListAnswer(st, listTicket());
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
      await settled(runSync({t: 'select', id: st.current, resume: true}));
      renderAll();
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
