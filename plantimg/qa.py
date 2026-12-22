"""QA 그림: 물체 분리 결과를 원본 위에 윤곽과 번호로 그립니다(docs/SPEC.md 3장, 11장).

공개 함수
- draw_qa(rgb, labels, ...)   : 원본 위에 물체마다 바깥 윤곽선과 번호, 주의 표시, 뺀 물체, 색 범주 지도를 그리고,
                                주의 줄·범주 이름(안내)을 사진 아래 흰 여백(기본, notice_area='below')이나 왼쪽 위
                                상자(notice_area='overlay')에 쓴 uint8 RGB 영상을 돌려줍니다. 'below' 는
                                (H + 여백 높이, W, 3)(쓸 안내가 없으면 (H, W, 3)), 'overlay' 는 (H, W, 3) 입니다.
                                결과 폴더의 QA/<원본 이름>_QA.jpg 용입니다.
- notice_plan(shape, ...)     : draw_qa 가 안내를 어떻게 쓸지(여백 높이, 상자, 줄, 접은 수)를 그리지 않고 알려 줍니다.
- notice_height(shape, ...)   : 'below' 여백 높이(px)만 돌려줍니다(0 이면 여백 없음).
- make_preview(rgb, max_side) : 화면에 보여 줄 축소본을 만듭니다.
- qa_style(shape, ...)        : 영상·물체 크기에 맞춘 선 굵기와 글자 크기를 돌려줍니다.

이 파일은 그림만 그립니다. 계측값·라벨·마스크는 읽기만 하고 바꾸지 않습니다. 계측은 언제나 원본 해상도의
라벨 영상에서 합니다(SPEC 3장). 축소본이나 QA 그림으로 계측하지 마십시오.

그림 규칙(docs/DESIGN.md 2.4 '사진 위에 그리는 표시', 1장 원칙, 3장 글자, 6장 '주의')
    사진에는 녹색 잎, 노랑·갈색 낟알, 검정·파랑 배경이 섞이므로 새 색을 들이지 않고 흰·검 2중선으로 구분합니다.
    색 값은 이 파일에 쓰지 않고 plantimg.colors(그림용 색 상수 파일 하나, DESIGN 2.1)에서 가져옵니다.
    - 물체 윤곽: 흰 선 + 그 바깥쪽의 검은 선(굵기 비 2 : 1, DESIGN 2.4 '흰 선 2 px + 바깥 검은 선 1 px').
      원본 해상도 그림에서는 qa_style 의 선 굵기 규칙대로 키웁니다. 흰 선은 물체 경계에 반씩 걸치고(물체 안
      ceil(흰 / 2) + 밖 floor(흰 / 2)), 검은 선은 흰 선 바깥(물체 밖)에만 둡니다. 물체 안쪽에는 검은 선이 없습니다.
      선 굵기의 기준(검증 QA-6, 사용자 결정): 긴 변 1600 px 로 볼 때 흰 선 2 px 입니다. 곧 흰 선 = max(2,
      반올림(LINE_REFERENCE_WHITE × 긴 변 / LINE_REFERENCE_SIDE)) = max(2, 반올림(2 × 긴 변 / 1600)) 이고, 검은 선은
      그 절반(반올림)입니다. 물체가 작으면(넓이 중앙값 지름 / 15 보다 굵으면) 그만큼 가늘게 합니다(최소 흰 2 px).
      line_width 를 주면 그 값을 씁니다(qa_style 참고).
      지름 상한이 없을 때 흰 선은 1600 px 이하 2 px, 7016 px 9 px, 14000 px 18 px 입니다. 이 값은 넓이 중앙값
      지름 135·270 px 이상일 때만 나옵니다. 실제 낟알에서는 지름 / 15 상한이 먼저 걸려 기준보다 가늡니다(검증 VI-04,
      사용자 결정 대기). 예: A4 600 dpi 현미(5.1 × 2.9 mm, 지름 약 91 px)는 흰 6 px 이고, 1600 px 로 줄여 보면
      1.37 px 입니다. 300·1200 dpi 현미도 1.37 px, 600 dpi 벼는 1.60 px 입니다.
      흰 바탕(잎·흰 종이)에서는 바깥 검은 선이 흰 선과 바탕을 가르고, 검정 바탕(스캐너)에서는 흰 선이 보입니다.
    - 주의 물체(flags 의 'split' 붙은 물체를 나눠 생김, 'edge' 영상 테두리에 닿음): 흰 선 자리에 흰·검이 번갈아
      나오는 점선 + 같은 바깥 검은 선, 번호 옆 '!'(CAUTION_MARK). 색으로 구분하지 않습니다.
    - 분리 의심(flags 의 'split_suspect', 사용자 결정 D2): 같은 흰·검 점선 + 번호 옆 '?'(SUSPECT_MARK, '!' 대신).
    - 뺄 물체 후보(Phase 10, 2026-12-22): flags 의 'odd_shape'(모양 다름)는 번호 옆 '△'(ODD_MARK), 'short_piece'
      (싸라기 의심)는 번호 옆 '싸'(SHORT_MARK). 윤곽은 바꾸지 않습니다(점선은 위 두 경우만). 물체마다 글자는 하나이고
      여러 표시가 있으면 '?' > '△' > '싸' > '!' 순서에서 앞의 것입니다(mark_for_flags, 화면과 같음). 뜻은 엔진 알림
      'odd_shape_objects'·'short_pieces' 의 banner('(번호 옆 △)'·'(번호 옆 싸)')가 사진 아래 주의 줄에서 설명합니다.
      '싸'는 '!'·'?'보다 넓은 글자라 알약이 그만큼 넓어지고, 자리 규칙(PILL_MAX_COVER, 겹치지 않음)은 '!' 알약과 같습니다.
    - 물체 번호: 흰 글자 Pretendard SemiBold(600) + 검정 60 % 알약 바탕(모서리 반지름 = 알약 높이의 절반).
      흰 사진 위에서도 바탕이 102, 글자가 255 라 대비가 5.7:1 입니다.
      알약은 물체 안(경계에서 가장 먼 픽셀)에 둡니다. 알약 높이는 물체의 짧은 축(그 픽셀에서 네 방향으로 이어진
      물체 길이 가운데 가장 짧은 것 × 2 + 1)을, 알약 너비·높이는 사진 너비·높이 - 2 를 넘지 않게 그 물체의 글자를
      줄입니다(11 px 까지. 좁고 긴 물체에서 알약이 물체 밖으로 나가고 사진 밖으로 잘리던 문제, 검증 QA-R3-2).
      알약이 그 물체 픽셀의 PILL_MAX_COVER(분리 의심은
      SUSPECT_MAX_COVER)보다 많이 덮으면 그 물체의 글자만 11 px(MIN_FONT_PX)까지 줄이고, 그래도 덮으면 알약을
      물체 바깥 옆(윤곽에 닿지 않게)에 둡니다. 작은 물체와 쐐기 조각의 모양이 번호에 가려지지 않게 하려는 것입니다.
      분리 의심 '?' 알약의 글자는 번호 알약 글자(font_px)의 3/4(SUSPECT_MIN_FONT_RATIO, 올림) 이상입니다(사용자
      결정 QA-R3-3). 그 크기로 물체 가운데에 들면(물체를 SUSPECT_MAX_COVER 이하로 가리고 자리가 비면) 물체 안에 둡니다.
      들지 않으면 알약을 다른 알약을 모두 둔 뒤에 옮깁니다(기본 방식 _SUSPECT_PLACE = 'leader', 검증 VR-03,
      _suspect_place):
        1) 깨끗한 자리: 3/4 크기로 제 물체 위나 바로 곁이면서 다른 물체 픽셀과 분리선 픽셀을 하나도 가리지 않는 자리.
        2) 없으면 3/4 크기 알약을 조각 가까운 빈 배경(물체와 윤곽 띠를 가리지 않는 자리)에 두고, 알약 가장자리에서
           조각 안 한 점까지 곧은 지시선을 긋습니다(흰 선 + 바깥 검은 선. 뺀 물체 점선과 같은 가는 굵기, DESIGN 2.4
           어휘. 새 색 없음). 지시선이 알약 가장자리에서 조각에 닿을 때까지의 길이는 알약 높이의 _LEADER_MAX(=
           PILL_MOVE_MAX) 배 이하입니다. 그 뒤로 조각 안의 한 점까지 조금 더 들어갑니다(검증 DOC-01). 지시선은 다른
           알약·지시선과 닿지 않습니다. 이웃 낟알을 지나는 길이, 분리선을 지나는 길이, 바깥 길이가 짧은 자리를
           고릅니다. 알약 가운데에서 가장 가까운 조각 안 점으로 가는 선이 모두 막히면 조각 안의 다른 점들로 가는 선도
           봅니다(검증 VQA-01, _leader_spot).
        3) 그래도 없을 때(정말 자리가 없을 때)만 글자를 줄여 조각 안(분리선·윤곽 띠를 덮지 않는 자리)을 찾고, 그다음
           VI-02 의 길(제 물체 위나 바로 곁, 알약 가운데에서 가장 가까운 물체가 제 물체, 3/4·1/2·11 px)입니다.
      먼저 그은 지시선은 뒤에 어느 길로 두는 '?' 알약에도 장애물입니다(검증 VQA-02). 그래서 지시선은 제 알약 말고 어떤
      알약과도 닿지 않습니다.
      3/4 아래로 줄인 '?' 알약 수는 draw_qa(info=dict) 의 'suspect_shrunk' 에 셉니다.
      빽빽한 덩어리 가운데의 쐐기 조각은 사방이 이웃 낟알이라 배경에 닿는 곳이 꼭짓점 틈뿐입니다. 그래서 지시선은
      보통 꼭짓점 하나를 지나 조각에 닿습니다(나머지 꼭짓점과 분리선은 보임). 예전(VI-02, a3d1889)에는 알약이 조각과
      이웃 낟알 사이에 걸쳐 분리선의 약 1/4 과 이웃 낟알을 가렸고, 그 전(71f02ef)에는 '?' 알약이 번호 글자의 1/3
      정도로 작았습니다.
    - 뺀 물체: 더 가늘고 짧은 흰·검 점선(바깥 검은 선). 이유는 작은 알약에 한국어로(EXCLUDED_TAGS: '테두리', '작음').
      excluded 원소에 'tag' 를 주면 그 글(예: 사용자가 뺀 물체의 '5 뺌')을 씁니다.
    - 색 범주: 스포이트로 찍은 표본색 그대로 칠한 분류 지도(category_colors 가 없으면 그 범주에 든 원본 픽셀의
      평균색) + 안내의 '표본색 네모 + 범주 이름' 줄. 이름을 쓰지 못한 범주는 칠하지 않습니다(색만으로 전하지 않음,
      DESIGN 1장). 그때는 마지막 범주 줄에 CATEGORY_FOLD 를 씁니다.
    - 주의 줄(banner): 줄마다 '주의'(NOTICE_LABEL, 600) + 이유(400). 노랑·주황을 쓰지 않습니다(DESIGN 2.2·6장).
    - 그라데이션·글자 그림자를 쓰지 않습니다. 채움은 모두 단색입니다(글자·알약 가장자리를 매끄럽게 하는 것만 있음).
    - 틸블루(선택한 물체·부분 영역 표시)는 화면용이라 QA 그림에는 쓰지 않습니다. 값은 plantimg.colors 에 있습니다.
      그래서 부분 영역(배·강, draw_qa 의 part_masks)은 채우지 않고 경계만 계측 선과 같은 흰 선 + 양쪽 검은 선으로
      그립니다(Phase 6 재수정 F2).
    - 계측 선(SG 4단계, 사용자 결정 2026-12-10 추천 7. draw_qa 의 measure_lines. 주지 않으면 그리지 않습니다):
      물체마다 받은 선분(SG 방식의 길이 선과 폭 선, plantimg.sg 의 SG_draw 'L'·'W')을 흰 선 + 양쪽 검은 선으로
      그립니다. 색은 윤곽과 같은 흰색(PHOTO_OUTLINE)과 검정(PHOTO_OUTLINE_OUTER)뿐이고 새 색이 없습니다(DESIGN 2.4
      '계측 선' 행). 굵기는 그 물체 윤곽의 흰 선보다 가늡니다(_measure_line_widths): 계측 흰 선 = 2 × floor(윤곽 흰 선
      / 4) + 1(홀수, 윤곽 흰 2·3 px → 1 px, 4~7 → 3, 8~11 → 5), 검은 선(한쪽) = max(1, floor(계측 흰 선 / 2)).
      좌표는 SG_draw 그대로입니다(OpenCV 방식: 정수 = 픽셀 중심. 픽셀 (행 i, 열 j)의 중심이 (x = j, y = i)).
      이 파일의 다른 연속 좌표(지시선·알약 자리. 픽셀 j 가 [j, j + 1))와는 반 픽셀 다르므로 섞지 않습니다. 계측 선은
      픽셀 중심에서 선분까지의 거리로 칠합니다(흰 선: 거리 <= 흰 굵기 / 2, 검은 선: <= 흰 굵기 / 2 + 검은 굵기. 끝은
      둥긂). 그래서 0.5 를 더하거나 내림하지 않고, 가로 선 y = 59.6 은 60 행에 칠합니다. cv2.line 의 굵은 선은 굵기가
      홀수로 늘어 굵기를 정확히 맞출 수 없어 쓰지 않습니다(_outline_bands 와 같은 까닭).
      그리는 자리는 물체 윤곽 아래입니다(윤곽보다 먼저). 길이 선의 끝은 윤곽 위 점(경계 픽셀의 중심)이라 윤곽의 흰
      띠에 덮이고, 선은 윤곽 안쪽 가장자리에서 반대쪽 가장자리까지 보입니다. 선 끝이 윤곽 밖으로 튀어나와 실제보다
      길어 보이지 않게 하려는 것입니다. 번호 알약은 그 위에 그립니다. 알약의 검정 60 % 바탕 밑으로 흰 선이 회색(102)
      으로 비치는데, 흰 사진 위 알약과 같은 밝기라 글자 대비는 5.7:1 그대로입니다.

안내를 쓰는 자리(draw_qa 의 notice_area)
    'below'(기본): 사진 아래에 흰 여백을 덧붙여 씁니다(DESIGN 1장 '흑백이 기본·상자보다 여백'). 사진은 한 픽셀도
        가리지 않으므로 상자 밑 물체가 어두워지거나 상자 글자와 겹치는 일이 없습니다. 돌려주는 배열의 위쪽 H 행은
        사진 좌표 그대로(안내가 없을 때의 그림과 같은 픽셀)이고, 그 아래 여백 높이는 notice_height(...) 또는
        (돌려받은 높이 - H) 입니다. 쓸 줄이 없으면(주의 없음·칠한 범주 없음) 여백을 붙이지 않습니다.
        여백 규칙(_below_layout)
        - 색은 DESIGN 2.1 토큰만 씁니다: 바탕 --bg(흰색), 글자 --text, 접은 줄('외 N건' 등) --text-secondary,
          맨 위 나눔선 --separator(1 단위), 표본색 네모 테두리 --text(흰 바탕에서도 옅은 표본색이 보이게).
        - 글자 크기 f = max(11 px, ceil(NOTICE_PREVIEW_FONT_PX × 사진 긴 변 / NOTICE_PREVIEW_SIDE)). 사진을 긴 변
          NOTICE_PREVIEW_SIDE(1200) px 로 줄인 축소본(make_preview)에서 글자가 NOTICE_PREVIEW_FONT_PX(13) px, 곧
          DESIGN 3장 '보조 설명' 크기가 되게 하려는 것입니다. 1200 px 는 DESIGN 5장 3단 화면에서 영상 구역 폭
          (창 1100~1920 px 에서 540~1360 px)에 맞춘 축소본 크기입니다. 원본에서 11 px 아래로는 쓰지 않습니다.
          여백 높이는 f 에 넣지 않습니다. 그래서 여백까지 붙인 그림의 축소본에서는 가로 사진이 13 px, 세로 사진이
          여백 몫만큼 조금 작습니다(A4 세로 주의 2줄 + 범주 2개: 12.2 px). 예전에는 '사진 + 여백' 의 긴 변으로 정해,
          좁고 긴 사진에서 여백과 글자가 서로를 키워 여백이 사진보다 몇 배 커졌습니다(검증 QA-R3-1, VR3-01).
          가로로 긴 띠 사진(예: 높이 600 × 너비 7016)에서는 사진 아래 여백이 사진 높이보다 클 수 있습니다.
          (STRIP_MARGIN_NOTE, 검증 R3C-02. 사용자 결정 '추천안(가)'로 동작은 그대로 두었습니다. 글자 크기를 긴 변으로
          정하므로, 600 × 7016 에 주의 3줄 + 범주 2개이면 여백 785 px(사진 높이의 1.3배), 같은 띠를 세로로 두면 639 px
          (0.09배)입니다. 미리보기 글자 13 px 를 지키려는 것입니다.)
        - 다만 라벨·네모 옆 줄에 '가' NOTICE_BELOW_LINE_CHARS(12) 자가 들지 않으면 들 때까지 f 를 줄입니다(11 px 까지).
          좁고 긴 사진(잎 한 장을 잘라 스캔한 띠 등)에서 글자가 커져 한 줄에 한두 글자만 쓰이지 않게 하려는 것입니다.
          이 규칙으로 여백 높이는 사진 높이에 대해 줄지 않고(단조), 사진 크기와 글의 양으로만 정해집니다.
          여백 간격은 화면 13 px 글자 기준의 값(줄 높이 20, 좌우 16, 위아래 12, 라벨과 글 사이 8 px, 4의 배수)을
          f / 13 배 한 것입니다.
        - 너비를 넘는 줄은 잘라 버리지 않고 낱말 사이에서 다음 줄로 넘깁니다(DESIGN 3장 keep-all). '가' 12 자보다 긴
          낱말만 글자 사이에서 고르게 나눕니다. 라벨 옆에 낱말이 들지 않으면 라벨만 한 줄에 두고 글은 다음 줄부터
          씁니다. 11 px 에서도 여백 너비에 낱말이 들지 않는 아주 좁은 사진(너비 약 60~80 px 아래)에서만 낱말 안에서도
          고르게 나누고, 줄 너비가 '가' NOTICE_BELOW_MIN_LINE_CHARS(4) 자도 안 되면(너비 약 48 px 아래) 여백을 붙이지
          않습니다(info['notice_drawn'] = False). 한 줄에 한두 글자씩 쓰거나 '주의' 라벨을 잘라 쓰지 않습니다.
        - 주의는 NOTICE_BELOW_MAX_CAUTIONS 개, 범주는 NOTICE_BELOW_MAX_CATEGORIES 개까지 모두 씁니다. 그보다 많을
          때만 접고, 접은 줄('외 N건', CATEGORY_FOLD)은 언제나 씁니다. 주의를 접을 때도 첫 주의('축척 없음' 자리)와
          그림 속 표시('?', '△', '싸', '!', '번호 옆')를 설명하는 줄(예: 분리 의심 줄)은 남깁니다.
    'overlay': 예전처럼 사진 왼쪽 위의 검정 60 % 둥근 상자에 흰 글자로 씁니다(아래 '안내 상자' 규칙). 돌려주는
        배열은 (H, W, 3) 입니다. 상자 밑 물체는 어둡게 덮이므로 분할 결과를 보려면 'below' 를 쓰십시오.

알약 자리(번호, '!', '?', '△', '싸', 뺀 물체 '테두리'·'작음'. _place_labels)
    - 어떤 두 알약도 겹치지 않습니다(알약 사이 여유 1 px 이상). 그래서 글자 잉크도 겹치지 않습니다. 'overlay' 에서는
      어떤 알약도 안내 상자(와 둘레 여유)에 걸리지 않습니다.
    - 먼저 물체 안 첫 자리(경계에서 가장 먼 픽셀, 글자 줄이기 규칙 그대로)에 번호 순서로 둡니다. 다른 알약이나
      상자에 걸리면 옮깁니다. 아주 작은 물체(11 px 에서도 PILL_MAX_COVER 를 넘게 가림)는 물체 밖 옆에 둡니다.
    - 옮길 때는 물체 경계 상자 둘레를 넓혀 가며(알약 높이의 1/3 간격 격자 + 물체·상자에 딱 붙는 자리) 다른 알약·
      상자와 겹치지 않고, 그 물체를 가리는 정도가 상한 이하인 가장 가까운 자리를 고릅니다(같은 거리면 다른 물체를
      덜 가리는 자리). 옆 자리는 윤곽 띠 밖입니다.
    - 어느 물체의 알약인지는 '거리 상한'으로 알 수 있게 합니다: 옮긴 알약과 그 물체 경계 상자 사이의 빈칸은
      PILL_MOVE_MAX(2) × 알약 높이 이하입니다(옆 자리는 윤곽 띠 너비를 더함). 'overlay' 에서 상자에 가린
      물체는 상자 바깥까지의 거리 + PILL_UNDER_MOVE_MAX(4) × 알약 높이 이하입니다(상자 바로 아래·오른쪽).
      지시선을 쓰지 않는 까닭: 흰·검 선은 이미 물체 윤곽과 주의 점선의 표시라 지시선이 윤곽 조각처럼 보이고,
      빽빽한 장면에서 다른 물체 윤곽을 가로질러 어지럽기 때문입니다. 예외는 분리 의심 '?' 알약 하나입니다(위
      '분리 의심'. 쐐기 조각은 사방이 이웃 낟알이라 3/4 크기 알약을 조각 위·곁에 두면 분리선과 이웃 낟알을 가리므로,
      짧은 곧은 선 하나로 잇습니다. 검증 VR-03).
    - 상한 안에 빈자리가 없으면 글자를 3/4·1/2·11 px 로 차례로 줄여 같은 상한 안에서 다시 찾고, 그래도 없으면
      물체 안 첫 자리에 11 px 로(다른 알약·상자와 겹치지 않을 때만) 둡니다. 'overlay' 상자 밑 물체는 그다음 상자 밖
      가장 가까운 빈자리(거리 제한 없음)를 찾습니다. 끝까지 빈자리가 없으면 겹쳐 그리지 않고 그 알약을 빼며,
      draw_qa(info=dict) 의 'pills_unplaced' 에 남깁니다(겹치지 않음을 우선). 빽빽한 장면에서 드물게 생깁니다.
      번호 알약을 먼저 두고 뺀 물체의 이유 알약('테두리'·'작음')은 그 뒤에 두므로, 빠지는 것은 대개 이유 알약입니다.

글자
    plantimg/fonts 의 Pretendard(Regular 400, SemiBold 600, SIL OFL 1.1)를 Pillow 로 그립니다. 인터넷 없이 됩니다.
    글자 배치 엔진은 BASIC 으로 고정합니다(Windows 의 Pillow 에는 raqm 이 없을 수 있어, 어느 PC 에서나 같은 그림이
    나오게). 글꼴 파일은 이 파일 위치를 기준으로 찾고 바이트로 읽어 넘기므로 한글 경로에서도 됩니다.
    글자는 작은 조각에 그려 numpy 로 합성하고(큰 영상 전체를 Pillow 영상으로 바꾸지 않음), 같은 글·크기는 한 번만
    그립니다. 11 px(MIN_FONT_PX)보다 작은 글자는 쓰지 않습니다(DESIGN 3장).
    Pretendard 에 없는 글자(예: 범주 이름의 한자 '胚')는 빈 네모(.notdef) 대신 MISSING_GLYPH('?')로 바꿔 씁니다.

안내 상자('overlay' 의 주의 줄 + 범주 이름)의 크기와 줄 수
    물체 번호를 너무 가리지 않게 상자 높이를 영상 높이의 BANNER_TARGET_HEIGHT_FRACTION 안에 두려고 글자를 줄이고
    (기본 크기의 BANNER_MIN_SCALE 배, 11 px 아래로는 줄이지 않음), 그래도 너비를 넘는 주의 줄은 단어 사이에서
    나눕니다. 상자 전체(위 여백 포함)는 영상 높이의 BANNER_MAX_HEIGHT_FRACTION 안에 둡니다. 그 안에서
    - 꼭 쓰는 줄: 첫 주의('축척 없음' 이 오는 자리) 한 줄과, 쓰지 못한 것이 있을 때의 접은 줄('외 N건',
      CATEGORY_FOLD). 숨긴 주의·범주가 있는데 접은 줄이 없는 일은 없습니다(검증 NEW-3).
    - 그다음 범주 이름 줄, 그다음 나머지 주의 줄입니다(칠한 색마다 이름이 있어야 하므로).
    - 주의 줄은 BANNER_MAX_LINES 줄까지만 쓰고, 넘치면 끝까지 쓴 주의 뒤에 '외 N건' 줄을 둡니다(N = 그림에 쓰지
      못한 주의 수).
    - 범주 이름이 다 들어가지 않으면 들어가는 만큼 쓰고, 마지막 줄에 CATEGORY_FOLD('외 N개 범주는 칠하지
      않았습니다', 너비를 넘으면 여러 줄로 나눔)를 쓰고 그 범주들은 칠하지 않습니다.
    꼭 쓰는 줄이 높이 비율 안에 들지 않는 작은 영상에서는 그 줄들이 들어갈 만큼만 상자를 영상 높이 안에서 늘리고,
    그래도 안 들면 여백·줄 간격을 줄인 촘촘한 상자로 다시 짭니다. 그래도 영상 안에 들지 않으면(너비·높이가
    모자람) 상자를 그리지 않고 범주도 칠하지 않습니다. 그 사실은 notice_plan(...)['drawn'] 과 draw_qa(info=dict) 의
    'notice_drawn' 으로 알 수 있습니다. 글자가 잘린 채 그려지는 일은 없습니다.
"""

import functools
import io
import math
import numbers as _numbers
import os
import re
import unicodedata

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

from . import colors as _colors

__all__ = [
    "OUTLINE_COLORS",
    "EXCLUDED_COLOR",
    "HALO_COLOR",
    "TEXT_COLOR",
    "BANNER_COLOR",
    "SUSPECT_COLOR",
    "LABEL_BG_COLOR",
    "LABEL_BG_ALPHA",
    "SUSPECT_FLAG",
    "SUSPECT_MARK",
    "CAUTION_FLAGS",
    "CAUTION_MARK",
    "ODD_FLAG",
    "ODD_MARK",
    "SHORT_FLAG",
    "SHORT_MARK",
    "MARK_PRIORITY",
    "mark_for_flags",
    "NOTICE_LABEL",
    "NOTICE_FOLD",
    "CATEGORY_FOLD",
    "MIN_FONT_PX",
    "FONT_FILES",
    "LINE_REFERENCE_SIDE",
    "LINE_REFERENCE_WHITE",
    "BANNER_MAX_LINES",
    "BANNER_TARGET_HEIGHT_FRACTION",
    "BANNER_MAX_HEIGHT_FRACTION",
    "BANNER_MIN_SCALE",
    "PILL_MAX_COVER",
    "SUSPECT_MAX_COVER",
    "SUSPECT_MIN_FONT_RATIO",
    "MISSING_GLYPH",
    "CATEGORY_PALETTE",
    "EXCLUDED_TAGS",
    "NOTICE_AREAS",
    "NOTICE_PREVIEW_SIDE",
    "NOTICE_PREVIEW_FONT_PX",
    "STRIP_MARGIN_NOTE",
    "NOTICE_BELOW_MAX_CAUTIONS",
    "NOTICE_BELOW_MAX_CATEGORIES",
    "NOTICE_BELOW_LINE_CHARS",
    "NOTICE_BELOW_MIN_LINE_CHARS",
    "NOTICE_BG_COLOR",
    "NOTICE_TEXT_COLOR",
    "NOTICE_SECONDARY_COLOR",
    "NOTICE_RULE_COLOR",
    "PILL_MOVE_MAX",
    "PILL_UNDER_MOVE_MAX",
    "MEASURE_LINE_COLOR",
    "MEASURE_HALO_COLOR",
    "qa_style",
    "draw_qa",
    "notice_plan",
    "notice_height",
    "make_preview",
]

# ---------------------------------------------------------------------------
# 색과 모양 상수. 색 값은 plantimg.colors 에만 있고 여기서는 이름으로 가져옵니다(DESIGN 2.1).
# 예전 이름은 가져다 쓰는 코드(tools/phase3_qa.py 등)가 깨지지 않게 남기고, 값만 디자인에 맞게 바꿨습니다.
# ---------------------------------------------------------------------------

# 윤곽 흰 선의 색(표시 종류별). 예전에는 하늘색·자홍·주황·빨강으로 나눴지만 지금은 모두 흰색이고, 주의 물체는
# 색이 아니라 흰·검 점선 모양으로 구분합니다. 쓰는 곳: 물체 윤곽의 흰 선(주의 물체는 그 점선의 흰 칸).
OUTLINE_COLORS = {
    "normal": _colors.PHOTO_OUTLINE,
    "split": _colors.PHOTO_DASH_LIGHT,
    "edge": _colors.PHOTO_DASH_LIGHT,
    "split+edge": _colors.PHOTO_DASH_LIGHT,
}
EXCLUDED_COLOR = _colors.PHOTO_DASH_LIGHT   # 뺀 물체 점선의 흰 칸(예전 회색). 검은 칸은 HALO_COLOR
HALO_COLOR = _colors.PHOTO_OUTLINE_OUTER    # 윤곽·점선의 검은 선(흰 선 바깥쪽). _draw_text_halo 의 테두리 색
TEXT_COLOR = _colors.PHOTO_LABEL_TEXT       # 알약 안의 글자: 물체 번호, '!', '?', 뺀 물체 이유(흰색)
BANNER_COLOR = _colors.PHOTO_LABEL_TEXT     # 안내 상자의 글자: '주의' 라벨, 이유, 범주 이름(예전 노랑 → 흰색)
SUSPECT_COLOR = _colors.PHOTO_LABEL_TEXT    # 분리 의심 물체의 번호와 '?'(예전 노랑 → 흰색. '?' 글자로 구분)
LABEL_BG_COLOR = _colors.PHOTO_LABEL_BG     # 알약과 안내 상자의 바탕(검정)
LABEL_BG_ALPHA = _colors.PHOTO_LABEL_BG_ALPHA   # 그 불투명도(0.60)

SUSPECT_FLAG = "split_suspect"      # flags 안의 '분리 의심' 표시 이름(pipeline 의 'objects'[i]['flags'])
SUSPECT_MARK = "?"                  # 분리 의심 물체의 번호 옆에 붙이는 글자(번호를 안 쓰면 이것만)
CAUTION_FLAGS = ("split", "edge")   # 주의 물체로 보는 표시 이름(분리로 생긴 물체, 테두리에 닿은 물체)
CAUTION_MARK = "!"                  # 주의 물체의 번호 옆에 붙이는 글자(번호를 안 쓰면 이것만)
# Phase 10(2026-12-22, P10-3) 뺄 물체 후보 표시. 표시 이름은 plantimg.pipeline 의 ODD_SHAPE_FLAG·SHORT_PIECE_FLAG 와 같습니다.
ODD_FLAG = "odd_shape"              # flags 안의 '모양 다름' 표시 이름
ODD_MARK = "△"                     # '△'(U+25B3). 모양 다름 물체의 번호 옆에 붙이는 글자
SHORT_FLAG = "short_piece"          # flags 안의 '싸라기 의심' 표시 이름
SHORT_MARK = "싸"                  # '싸'(U+C2F8). 싸라기 의심 물체의 번호 옆에 붙이는 글자(넓은 글자)
# 물체마다 한 글자만 붙입니다. 여러 표시가 있으면 이 순서에서 앞의 것: '?' > '△' > '싸' > '!'.
MARK_PRIORITY = (SUSPECT_MARK, ODD_MARK, SHORT_MARK, CAUTION_MARK)
NOTICE_LABEL = "주의"               # 안내 상자의 주의 줄마다 앞에 붙이는 라벨(SemiBold 600). draw_qa 가 붙입니다
NOTICE_FOLD = "외 %d건"             # 주의 줄을 접었을 때 마지막 줄(N = 그림에 쓰지 못한 주의 수)
# 범주 이름 줄을 접었을 때 마지막 줄(N = 이름을 쓰지 못한 범주 수). 이름이 없는 색이 생기지 않게 그 범주들은
# 칠하지 않으므로, 그 사실을 함께 적습니다(예전 값 '외 %d개').
CATEGORY_FOLD = "외 %d개 범주는 칠하지 않았습니다"
MIN_FONT_PX = _colors.PHOTO_LABEL_FONT_PX   # 그림 안 글자의 가장 작은 크기(11 px, DESIGN 3장)
FONT_FILES = {400: "Pretendard-Regular.otf", 600: "Pretendard-SemiBold.otf"}   # plantimg/fonts 안의 파일

# 선 굵기의 기준 보기 크기(검증 QA-6, 사용자 결정 '추천안대로'): QA 그림을 긴 변 LINE_REFERENCE_SIDE px 로 줄여 볼 때
# 흰 윤곽이 LINE_REFERENCE_WHITE px(DESIGN 2.4 '흰 선 2 px')가 되게 합니다. 흰 윤곽 = max(2, 반올림(2 × 긴 변 / 1600)).
# 바깥 검은 선·점선·뺀 물체 선은 이 흰 선에 대한 예전 비율(qa_style)을 그대로 따릅니다.
LINE_REFERENCE_SIDE = 1600
LINE_REFERENCE_WHITE = 2

BANNER_MAX_LINES = 4                # 주의 줄을 이 줄 수까지만 씁니다. 넘치면 마지막 줄을 '외 N건' 으로
BANNER_TARGET_HEIGHT_FRACTION = 0.10  # 안내 상자(위 여백 포함)를 이 높이(영상 높이 비율) 안에 두려고 글자를 줄입니다
BANNER_MAX_HEIGHT_FRACTION = 0.25   # 줄인 하한 크기에서도 상자가 이 높이를 넘으면 줄 수를 줄입니다(주의 줄 최소 2줄)
BANNER_MIN_SCALE = 0.4              # 글자를 줄일 때의 하한(기본 글자 크기에 대한 비율, MIN_FONT_PX 이상)

# 번호 알약이 그 물체를 가리는 정도의 상한. 알약 상자 안에 든 그 물체의 픽셀 수 / 물체 넓이가 이 값을 넘으면
# 그 물체의 글자만 줄이고(MIN_FONT_PX 까지), 그래도 넘으면 알약을 물체 바깥 옆에 둡니다.
PILL_MAX_COVER = 0.5
SUSPECT_MAX_COVER = 0.25            # 분리 의심 물체(쐐기 조각 모양이 보여야 하므로 더 엄격하게)
# 분리 의심 '?' 알약 글자의 첫 크기: 번호 알약 글자(qa_style 의 font_px)의 이 비율(검증 QA-R3-3, 사용자 결정 '추천안대로').
# 쐐기 조각 안에 이 크기로 두면 조각을 SUSPECT_MAX_COVER 넘게 가릴 때는 알약을 옮깁니다. 기본 방식(_SUSPECT_PLACE
# 'leader', 검증 VR-03)은 이 크기를 지키고 가까운 빈 배경 + 지시선으로 어느 조각인지 알리며, 정말 자리가 없을 때만
# 줄입니다(줄인 수: draw_qa info['suspect_shrunk']). VI-02(a3d1889)는 자리(제 조각 위나 바로 곁)를 크기보다 먼저 지켜
# 줄였고, 그 알약이 분리선과 이웃 낟알을 가렸습니다('near'). 더 예전에는 쐐기 조각의 '?' 알약이 11~13 px 로, 같은
# 그림의 번호 알약(41~56 px)보다 훨씬 작았습니다.
SUSPECT_MIN_FONT_RATIO = 0.75
# 분리 의심 '?' 알약이 3/4 크기로 물체 가운데에 들지 않을 때 자리를 찾는 방식(비공개 매개변수, 검증 VR-03).
#   'leader' (라) 3/4 크기 알약을 조각 가까운 빈 배경(물체와 윤곽을 가리지 않는 자리)에 두고, 알약 가장자리에서 조각 안
#            한 점까지 짧은 지시선(흰 선 + 바깥 검은 선, DESIGN 2.4)을 긋습니다. 지시선이 알약 가장자리에서 조각에 닿을
#            때까지의 길이는 알약 높이의 _LEADER_MAX 배 이하입니다. 끝점은 조각 안 깊은 점 가운데 알약 가운데에서 가장
#            가까운 것을 먼저 보고, 그 선이 모두 막히면 다른 깊은 점들도 봅니다(검증 VQA-01). 그래도 빈자리가 없으면
#            'inside' 의 길로 갑니다.
#   'inside' (다) 글자를 줄여 가며 조각 안(분리선·윤곽 띠를 덮지 않는 자리)을 먼저 찾고, 그다음에 조각에 걸친 자리
#            (VI-02 의 'near' 길)를 봅니다.
#   'near'   VI-02(a3d1889)의 방식: 제 물체 위나 바로 곁(가운데에서 가장 가까운 물체가 제 물체)을 크기보다 먼저 지키고
#            3/4·1/2·11 px 로 줄여 찾습니다.
# 'leader'·'inside' 는 먼저 3/4 크기로 '깨끗한 자리'(제 물체 위나 바로 곁이면서 다른 물체 픽셀과 분리선 픽셀을 하나도
# 가리지 않는 자리, _near_spot 의 clean)를 봅니다. 외따로 있는 분리 의심 낟알은 보통 여기서 정해집니다.
_SUSPECT_PLACES = ("leader", "inside", "near")
_SUSPECT_PLACE = "leader"
# 분리선 픽셀: 조각 픽셀 가운데 다른 물체 픽셀과 이 거리(px, 픽셀 중심 사이 유클리드) 안에 있는 것(검증 VR-03 의 지표와 같음)
_SPLIT_LINE_PX = 3
MISSING_GLYPH = "?"                 # 글꼴(Pretendard)에 없는 글자 대신 쓰는 글자(빈 네모 .notdef 대신)
# 색 범주의 기본 색 목록. 지금은 비어 있습니다: 범주는 새 색을 만들지 않고 표본색 그대로 칠합니다(DESIGN 2.4).
# 색을 주지 않은 범주는 그 범주에 든 원본 픽셀의 평균색으로 칠합니다. 예전 이름을 가져다 쓰는 코드를 위해 남깁니다.
CATEGORY_PALETTE = ()
# 뺀 물체의 이유(pipeline 'excluded' 의 'reason')를 알약에 쓰는 짧은 한국어
EXCLUDED_TAGS = {"edge": "테두리", "small": "작음"}

# 안내(주의 줄·범주 이름)를 쓰는 자리. 'below' = 사진 아래 흰 여백(기본), 'overlay' = 사진 왼쪽 위 상자(예전 방식)
NOTICE_AREAS = ("below", "overlay")
# 'below' 여백 글자 크기의 기준: 그림을 긴 변 NOTICE_PREVIEW_SIDE px 로 줄인 축소본에서 NOTICE_PREVIEW_FONT_PX px
# (DESIGN 3장 '보조 설명' 13 px)가 되게 합니다. 원본에서는 MIN_FONT_PX 아래로 쓰지 않습니다.
NOTICE_PREVIEW_SIDE = 1200
NOTICE_PREVIEW_FONT_PX = 13
# 위 규칙의 결과로 생기는 일(검증 R3C-02, 사용자 결정 '추천안(가)': 동작은 그대로 두고 설명에 적기). 모듈 설명과
# tools/phase3_qa.py 범례에 같은 문장을 씁니다.
STRIP_MARGIN_NOTE = "가로로 긴 띠 사진(예: 높이 600 × 너비 7016)에서는 사진 아래 여백이 사진 높이보다 클 수 있습니다."
# 'below' 여백에 모두 쓰는 개수의 상한. 넘을 때만 접고 접은 줄('외 N건', CATEGORY_FOLD)을 씁니다.
NOTICE_BELOW_MAX_CAUTIONS = 12
NOTICE_BELOW_MAX_CATEGORIES = 24
# 'below' 여백 한 줄(라벨·네모 옆)에 '가' 가 이만큼 들어가도록 글자를 줄입니다(MIN_FONT_PX 까지). 좁고 긴 사진에서
# 글자가 커져 한 줄에 한두 글자만 쓰이던 문제(검증 QA-R3-1, VR3-01)를 막습니다. 이보다 긴 낱말만 글자 사이에서
# 나누고, 이보다 짧은 낱말은 나누지 않습니다(DESIGN 3장 keep-all).
NOTICE_BELOW_LINE_CHARS = 12
# 'below' 여백에서 글을 쓰는 줄 너비의 하한('가' 글자 수). 11 px 에서도 이만큼 들지 않는 좁은 사진에는 여백을
# 붙이지 않습니다(notice_plan(...)['drawn'] = False). 한 줄에 한두 글자씩 쓰지 않으려는 것입니다.
NOTICE_BELOW_MIN_LINE_CHARS = 4
# 'below' 여백의 색(DESIGN 2.1 토큰. 값은 plantimg.colors 에 있습니다)
NOTICE_BG_COLOR = _colors.hex_to_rgb(_colors.BG)                    # 여백 바탕 --bg(흰색)
NOTICE_TEXT_COLOR = _colors.hex_to_rgb(_colors.TEXT)                # '주의' 라벨·이유·범주 이름, 표본색 네모 테두리
NOTICE_SECONDARY_COLOR = _colors.hex_to_rgb(_colors.TEXT_SECONDARY)  # 접은 줄('외 N건', CATEGORY_FOLD)
NOTICE_RULE_COLOR = _colors.hex_to_rgb(_colors.SEPARATOR)           # 사진과 여백 사이 나눔선
# 옮긴 알약과 그 물체(경계 상자) 사이 빈칸의 상한(알약 높이의 배수). 어느 물체의 번호인지 가까이 있어 알 수 있게.
PILL_MOVE_MAX = 2.0
# 분리 의심 '?' 알약 지시선의 바깥 길이(알약 가장자리에서 조각까지) 상한(알약 높이의 배수, 비공개, 검증 VR-03).
# 옮긴 번호 알약의 거리 상한과 같습니다.
_LEADER_MAX = PILL_MOVE_MAX
_LEADER_GRID = 4                    # 지시선 알약 자리 격자 간격 = 알약 높이 // 이 값(px)
_LEADER_TARGETS = 128               # 지시선 끝점을 여러 개 볼 때(VQA-01) 깊은 점을 이 수 안팎으로 솎습니다
_LEADER_CHUNK = 2048                # 그때 한 번에 셈하는 (알약 자리, 끝점) 짝 수(메모리용)
# 'overlay' 상자에 가린 물체의 알약 상한(알약 높이의 배수, 상자 바깥까지의 거리에 더함). 그 물체는 상자에 가려
# 보이지 않으므로 알약을 상자 바로 밖에 늘어놓습니다. 이 값이 작으면 상자 둘레가 붐벼 글자를 11 px 까지 줄여야
# 했습니다(7016 × 4960 물체 682 개 합성 장면: 2배 → 11 px 4개, 4배 → 0개).
PILL_UNDER_MOVE_MAX = 4.0

# 계측 선(SG 길이·폭 선, draw_qa 의 measure_lines)의 흰 선과 그 양쪽 검은 선. 윤곽과 같은 색이고 새 색이 아닙니다
# (DESIGN 2.4 '계측 선' 행, 사용자 결정 2026-12-10 추천 7).
MEASURE_LINE_COLOR = _colors.PHOTO_OUTLINE
MEASURE_HALO_COLOR = _colors.PHOTO_OUTLINE_OUTER

_FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
_PILL_HEIGHT = 1.25                 # 알약 높이 = 글자 크기 × 이 값
_PILL_PAD_X = 0.4                   # 알약 좌우 여백 = 글자 크기 × 이 값
_TAG_FONT_RATIO = 0.7               # 뺀 물체 이유 글자 = 번호 글자 높이 × 이 값(MIN_FONT_PX 이상)
_TILE = 1024                        # 큰 물체의 윤곽 띠를 나눠 계산하는 칸(px)
_EPS = 1e-3

# 아래 셋은 예전 글자 테두리 도우미(_draw_text_halo)용입니다. 지금 그림의 글자는 알약·상자 바탕을 쓰므로
# 테두리를 칠하지 않지만, 도우미는 지우지 않고 남겨 둡니다.
_FONT = cv2.FONT_HERSHEY_SIMPLEX
_FONT_BASE_HEIGHT = cv2.getTextSize("0", _FONT, 1.0, 1)[0][1]   # cv2 글자 크기 1 일 때 숫자 높이(px)
_HALO_KERNELS = {}                                              # 글자 테두리용 원판(반지름별로 한 번만 만듭니다)
_ROW_CHUNK = 1 << 22                                            # 줄 묶음 하나의 픽셀 수(큰 영상 메모리용)


def _round(value):
    """0.5 를 올리는 반올림(파이썬 round 는 짝수 쪽으로 보내므로 크기 계산에는 이것을 씁니다)."""
    return int(math.floor(float(value) + 0.5))


# ---------------------------------------------------------------------------
# 입력 확인
# ---------------------------------------------------------------------------

def _check_rgb(rgb):
    if not isinstance(rgb, np.ndarray):
        raise ValueError("rgb 는 numpy 배열이어야 합니다. 받은 것: %s" % (type(rgb).__name__,))
    if rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError("rgb 는 (높이, 너비, 3) uint8 배열이어야 합니다. 받은 것: 모양 %s, 자료형 %s"
                         % (rgb.shape, rgb.dtype))
    if rgb.shape[0] == 0 or rgb.shape[1] == 0:
        raise ValueError("크기가 0 인 영상은 그릴 수 없습니다. 받은 모양: %s" % (rgb.shape,))
    return rgb


def _check_labels(labels, shape, name="labels"):
    arr = np.asarray(labels)
    if arr.ndim != 2 or arr.shape != tuple(shape):
        raise ValueError("%s 는 영상과 같은 크기 %s 의 2차원 배열이어야 합니다. 받은 모양: %s"
                         % (name, tuple(shape), arr.shape))
    if arr.dtype == np.bool_:
        return arr.view(np.uint8)
    if arr.dtype.kind not in "iu":
        raise ValueError("%s 는 정수 배열이어야 합니다. 받은 자료형: %s" % (name, arr.dtype))
    if arr.dtype.kind == "i" and arr.size and int(arr.min()) < 0:
        raise ValueError("%s 에 음수가 있습니다. 0 = 배경, 1 부터 물체 번호여야 합니다." % (name,))
    return arr


def _check_color(value, what):
    try:
        c = tuple(int(v) for v in value)
    except (TypeError, ValueError):
        raise ValueError("%s 의 색은 (R, G, B) 정수 세 개여야 합니다. 받은 값: %r" % (what, value)) from None
    if len(c) != 3 or any(v < 0 or v > 255 for v in c):
        raise ValueError("%s 의 색은 0~255 의 (R, G, B) 세 개여야 합니다. 받은 값: %r" % (what, value))
    return c


def mark_for_flags(flags):
    """물체 표시 목록(pipeline 의 'objects'[i]['flags'])에서 번호 옆에 붙일 글자 하나를 고릅니다(P10-3).

    우선순위 MARK_PRIORITY: 'split_suspect' → '?', 'odd_shape' → '△', 'short_piece' → '싸', 'split'·'edge' → '!'.
    해당하는 표시가 없으면 ''. 화면(plantimg.app.session 의 rows[].mark)과 QA 그림이 같은 함수를 씁니다.
    """
    marks = set(flags or ())
    if SUSPECT_FLAG in marks:
        return SUSPECT_MARK
    if ODD_FLAG in marks:
        return ODD_MARK
    if SHORT_FLAG in marks:
        return SHORT_MARK
    if any(f in marks for f in CAUTION_FLAGS):
        return CAUTION_MARK
    return ""


def _flags_by_label(flags):
    """flags 를 {번호: set(표시)} 로 바꿉니다.

    받는 꼴: {번호: ['split', 'edge']} 또는 pipeline 의 'objects' 목록([{'label': 3, 'flags': [...]}, ...]).
    """
    if flags is None:
        return {}
    out = {}
    if isinstance(flags, dict):
        items = flags.items()
    else:
        items = []
        for obj in flags:
            if not isinstance(obj, dict) or "label" not in obj:
                raise ValueError("flags 목록의 원소는 'label' 과 'flags' 를 가진 dict 여야 합니다(pipeline 의 "
                                 "'objects'). 받은 원소: %r" % (obj,))
            items.append((obj["label"], obj.get("flags", ())))
    for label, marks in items:
        if isinstance(marks, str):
            marks = (marks,)
        out[int(label)] = set(marks)
    return out


def _check_notice_area(notice_area):
    """notice_area 가 NOTICE_AREAS('below', 'overlay')의 하나인지 확인합니다."""
    if not isinstance(notice_area, str) or notice_area not in NOTICE_AREAS:
        raise ValueError("notice_area 는 'below'(사진 아래 흰 여백) 또는 'overlay'(사진 왼쪽 위 상자)여야 합니다. "
                         "받은 값: %r" % (notice_area,))
    return notice_area


_NOTICE_PREFIX = re.compile(r"^\s*" + NOTICE_LABEL + r"\s*[:：]\s*")


def _check_excluded_tag(tag):
    """excluded 원소의 'tag'(뺀 물체 알약에 쓸 글)를 확인합니다. 돌려주는 값: 쓸 글 또는 None(알약 없음).

    None 이나 앞뒤 빈칸을 지워 빈 글이면 None 입니다. 문자열이 아니거나 줄바꿈·제어 문자가 있으면 ValueError 입니다.
    글꼴에 없는 글자는 MISSING_GLYPH('?')로 바꿉니다(알약 글자는 SemiBold 600).
    """
    if tag is None:
        return None
    if not isinstance(tag, str):
        raise ValueError("excluded 원소의 'tag' 는 문자열이나 None 이어야 합니다. 받은 값: %r" % (tag,))
    if any(unicodedata.category(ch) in ("Cc", "Zl", "Zp") for ch in tag):
        raise ValueError("excluded 원소의 'tag' 에 줄바꿈이나 제어 문자가 있어 그릴 수 없습니다. 한 줄 글로 주십시오. "
                         "받은 값: %r" % (tag,))
    text = tag.strip()
    return _drawable(text, 600) if text else None


def _check_banner(banner):
    """banner 인자를 주의 줄(이유 글) 목록으로 바꿉니다.

    한국어를 포함한 글자를 받습니다(예전의 영문 ASCII banner 도 그대로 받습니다). 줄바꿈·탭 같은 제어 문자와
    줄·문단 구분 문자는 한 줄 안에 그릴 수 없어 거절합니다. 앞뒤 빈칸은 지우고, 빈 줄은 건너뜁니다.
    줄 앞에 '주의:' 가 이미 있으면 지웁니다('주의' 라벨은 draw_qa 가 붙이므로 두 번 쓰지 않게).
    """
    if banner is None:
        return []
    lines = [banner] if isinstance(banner, str) else list(banner)
    out = []
    for line in lines:
        if not isinstance(line, str):
            raise ValueError("주의 줄(banner)은 문자열이나 문자열 목록이어야 합니다. 받은 원소: %r" % (line,))
        if any(unicodedata.category(ch) in ("Cc", "Zl", "Zp") for ch in line):
            raise ValueError("주의 줄에 줄바꿈이나 제어 문자가 있어 그릴 수 없습니다. 줄마다 목록의 원소 하나로 "
                             "나눠 넣어 주십시오. 받은 줄: %r" % (line,))
        text = _NOTICE_PREFIX.sub("", line).strip()
        if text:
            out.append(text)
    return out


# ---------------------------------------------------------------------------
# 선 굵기와 글자 크기
# ---------------------------------------------------------------------------

def qa_style(shape, median_diameter=None, line_width=None):
    """영상 크기와 물체 크기에 맞춘 선 굵기와 글자 크기를 dict 로 돌려줍니다.

    shape           : (높이, 너비[, 3]).
    median_diameter : 물체 넓이 중앙값의 원 지름(px) = 2 × sqrt(중앙값 넓이 / π). 물체가 없으면 None.
    line_width      : 직접 정한 선 굵기(px). None 이면 아래 규칙으로 정합니다.

    선 굵기의 기준 보기 크기(검증 QA-6, 사용자 결정 '추천안대로'): 긴 변 1600 px 로 볼 때 흰 선 2 px.
    DESIGN 2.4 의 '흰 선 2 px + 바깥 검은 선 1 px' 는 화면 기준이므로, 원본 해상도의 QA 그림을 긴 변
    LINE_REFERENCE_SIDE(1600) px 로 줄여 볼 때 흰 선이 LINE_REFERENCE_WHITE(2) px 가 되게 사진 크기에 비례시킵니다.

    규칙(line_width 가 None 일 때)
        선 굵기  = max(2, 반올림(2 × 긴 변 / 1600)). 반올림은 0.5 를 올립니다. 물체가 있으면 floor(물체 지름 / 15)
                   이하로(최소 1) 가늘게 합니다(작은 물체를 선이 덮지 않게. 예전 규칙 그대로).
                   지름 상한이 없을 때 1600 px 이하 2 px, 2000 px 3 px, 3508 px 4 px, 7016 px 9 px, 14000 px
                   18 px 입니다. 7016 px 9 px · 14000 px 18 px 은 지름 135·270 px 이상일 때만 나옵니다.
                   실제 낟알에서는 지름 상한이 먼저 걸립니다(검증 VI-04, 사용자 결정 대기). A4 600 dpi 현미
                   (5.1 × 2.9 mm, 지름 약 91 px)는 선 6 px · 흰 6 px · 검 3 px 이고, 1600 px 로 줄여 보면 1.37 px
                   입니다. 300·1200 dpi 현미(흰 3·12 px)도 1.37 px, 600 dpi 벼는 1.60 px(흰 7 px), 1200 dpi
                   벼는 1.71 px(흰 15 px)입니다.
        흰 선    = max(2, 선 굵기). 물체 경계에 반씩 걸칩니다: 물체 안 ceil(흰 / 2) px, 밖 floor(흰 / 2) px.
        검은 선  = max(1, 반올림(흰 / 2)) px, 흰 선 바깥에만(굵기 비 2 : 1. 흰 선이 홀수이면 반올림한 값).
        점선 길이 = max(4, 선 굵기 × 4) px(주의 물체). 뺀 물체는 흰 max(1, 반올림(흰 / 2)) px + 검 반올림(그 흰 / 2)
                   px(최소 1), 점선 길이 max(3, 점선 길이 // 3) px 로 더 가늘고 짧습니다.
        이 비율 관계(흰 : 검 = 2 : 1, 점선 = 선 굵기 × 4, 뺀 물체 = 절반)는 예전(긴 변 / 1500 규칙)과 같습니다.
        예전 값: 긴 변 2250 px 까지 흰 2 px, 7016 px 흰 4 px, 14000 px 흰 8 px(1600 px 로 줄이면 0.9 px).
    line_width 를 주면(예전 계약 그대로) 윤곽 단위 u = max(1, floor(line_width / 2)), 흰 선 = 2u, 검은 선 = u,
        점선 = max(4, line_width × 4), 뺀 물체 흰 u + 검 ceil(u / 2) 입니다(흰 선은 언제나 짝수, 안 u + 밖 u).
    글자 높이 = 물체 지름 × 0.35 를 [10 px, 긴 변 / 25] 안으로(물체가 없으면 긴 변 / 40 을 같은 범위로).
    글자 크기(font_px) = 글자 높이를 반올림한 값을 MIN_FONT_PX(11 px) 이상으로. 그림에 쓰는 Pretendard 의
               크기(em, px)입니다. 뺀 물체 이유 글자(tag_font_px)는 글자 높이 × 0.7 을 같은 하한으로.

    돌려주는 값: {'line': 선 굵기, 'halo': 검은 선, 'outline_white': 흰 선, 'outline_black': 검은 선, 'dash',
                 'excluded_white', 'excluded_black', 'excluded_dash', 'text_height', 'font_px', 'tag_font_px',
                 'font_scale', 'text_thickness', 'text_halo'}. 마지막 셋은 예전 cv2 글꼴 기준 값으로, 예전
                 코드를 위해 남깁니다(지금 그림에는 쓰지 않음).
    """
    height, width = int(shape[0]), int(shape[1])
    long_side = max(height, width, 1)
    if line_width is None:
        lw = max(2, _round(LINE_REFERENCE_WHITE * long_side / float(LINE_REFERENCE_SIDE)))
        if median_diameter is not None and median_diameter > 0:
            lw = min(lw, max(1, int(median_diameter // 15)))
        white = max(2, lw)
        black = max(1, _round(white / 2.0))
        ex_white = max(1, _round(white / 2.0))
    else:
        if isinstance(line_width, bool) or not isinstance(line_width, _numbers.Integral) or line_width < 1:
            raise ValueError("line_width 는 1 이상의 정수(px)여야 합니다. 받은 값: %r" % (line_width,))
        lw = int(line_width)
        unit = max(1, lw // 2)
        white, black, ex_white = 2 * unit, unit, unit
    upper = max(10.0, long_side / 25.0)
    if median_diameter is not None and median_diameter > 0:
        text_h = 0.35 * float(median_diameter)
    else:
        text_h = long_side / 40.0
    text_h = min(max(text_h, 10.0), upper)
    dash = max(4, lw * 4)
    return {
        "line": lw,
        "halo": black,
        "outline_white": white,
        "outline_black": black,
        "dash": dash,
        "excluded_white": ex_white,
        "excluded_black": max(1, (ex_white + 1) // 2),
        "excluded_dash": max(3, dash // 3),
        "text_height": text_h,
        "font_px": max(MIN_FONT_PX, _round(text_h)),
        "tag_font_px": max(MIN_FONT_PX, _round(text_h * _TAG_FONT_RATIO)),
        "font_scale": text_h / float(_FONT_BASE_HEIGHT),
        "text_thickness": max(1, int(round(text_h / 12.0))),
        "text_halo": max(1, int(round(text_h / 10.0))),
    }


def _object_line(style, area):
    """물체 하나의 윤곽 굵기 (흰 선 안쪽 px, 흰 선 바깥쪽 px, 검은 선 px, 점선 길이 px). line_width 를 주지 않았을 때 씁니다.

    qa_style 의 '물체가 작으면 가늘게'(지름 / 15) 규칙을 그 물체의 지름(넓이의 원 지름 = 2 × sqrt(넓이 / π))에도
    적용합니다. 선 굵기 = min(그림 전체 선 굵기 style['line'], max(1, floor(그 물체 지름 / 15))), 흰 선 = max(2, 선 굵기),
    검은 선 = max(1, 반올림(흰 / 2)), 점선 길이 = min(style['dash'], max(4, 4 × 흰 선)). 그림 전체 값보다 굵어지는
    일은 없습니다.
    까닭(검증 QA-6 확인): 기준 보기 크기(긴 변 1600 px 에서 흰 2 px)로 큰 사진의 선이 굵어지면(7016 px 에서 흰 9 px),
    넓이 중앙값으로만 정한 굵기로는 같은 사진의 작은 물체를 덮습니다. 7016 × 4960 낟알 368개 + 깨진 낟알 177개 +
    잡티 153개 합성 장면에서 잡티(넓이 약 76 px) 153개가 모두 흰 선에 덮였습니다(예전 규칙에서는 덮인 비율 중앙값 0.62).
    긴 변 2000 px 아래(흰 2 px)에서는 그림 전체 값과 같아 예전 그림과 같습니다.
    """
    d = 2.0 * math.sqrt(max(float(area), 0.0) / math.pi)
    lw = min(int(style["line"]), max(1, int(d // 15)))
    white = max(2, lw)
    black = max(1, _round(white / 2.0))
    dash = min(int(style["dash"]), max(4, 4 * white))
    return (white + 1) // 2, white // 2, black, dash


# ---------------------------------------------------------------------------
# 글꼴과 글자 조각(Pillow 로 작은 조각만 그리고, 같은 글·크기는 한 번만 그립니다)
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def _font_bytes(weight):
    """글꼴 파일을 바이트로 읽습니다(FreeType 이 한글 경로를 못 여는 Windows 를 피하려고 파이썬이 엽니다)."""
    path = os.path.join(_FONT_DIR, FONT_FILES[weight])
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError as exc:
        raise FileNotFoundError("QA 그림 글꼴 파일을 읽지 못해 글자를 쓸 수 없습니다: %s. 프로그램 묶음의 "
                                "plantimg/fonts 폴더에 Pretendard 글꼴 파일을 다시 넣어 주십시오." % (path,)) from exc


@functools.lru_cache(maxsize=128)
def _font(size, weight):
    """Pretendard 글꼴(크기 size px = em, 굵기 400 또는 600). 배치 엔진은 BASIC 으로 고정합니다."""
    size = int(size)
    if size < MIN_FONT_PX:
        raise ValueError("그림 안 글자는 %d px 보다 작게 쓰지 않습니다(DESIGN 3장). 받은 크기: %d px"
                         % (MIN_FONT_PX, size))
    return ImageFont.truetype(io.BytesIO(_font_bytes(weight)), size, layout_engine=ImageFont.Layout.BASIC)


_GLYPH_PROBE_PX = 40                # 글꼴에 글자가 있는지 볼 때 쓰는 크기(px)
_NOTDEF_PROBE = "\U0010FFFD"        # 어느 글꼴에도 없는 글자(사용자 영역 끝). 이 글자의 모양이 곧 .notdef


@functools.lru_cache(maxsize=None)
def _notdef_mask(weight):
    """글꼴에 없는 글자를 그릴 때 나오는 빈 네모(.notdef)의 모양((크기, 바이트))."""
    mask = _font(_GLYPH_PROBE_PX, weight).getmask(_NOTDEF_PROBE)
    return mask.size, bytes(mask)


@functools.lru_cache(maxsize=4096)
def _has_glyph(ch, weight):
    """글자 ch 를 Pretendard(굵기 weight)가 그릴 수 있는지. 빈칸처럼 모양이 없는 글자는 있다고 봅니다.

    판정: 그 글자를 그린 모양이 .notdef(빈 네모)와 픽셀까지 같으면 글꼴에 없는 글자입니다.
    """
    if ch.isspace():
        return True
    mask = _font(_GLYPH_PROBE_PX, weight).getmask(ch)
    return (mask.size, bytes(mask)) != _notdef_mask(weight)


def _drawable(text, weight):
    """text 에서 글꼴에 없는 글자를 MISSING_GLYPH('?')로 바꿉니다(빈 네모 대신 읽을 수 있는 글자로)."""
    return "".join(ch if _has_glyph(ch, weight) else MISSING_GLYPH for ch in text)


@functools.lru_cache(maxsize=4096)
def _text_width(text, size, weight):
    """글 text 의 나아감 너비(px, 올림)."""
    return int(math.ceil(_font(size, weight).getlength(text)))


@functools.lru_cache(maxsize=8192)
def _text_ink(text, size, weight):
    """글 text 를 크기 size px·굵기 weight 로 그린 글자 모양과 자리를 돌려줍니다.

    돌려주는 값: (모양, 왼쪽 띄움, 위 띄움). 모양은 잉크 상자로 자른 (h, w) uint8(0~255, 글자가 덮은 정도)이고
    읽기 전용입니다(캐시를 함께 쓰므로). 띄움은 글 원점(Pillow ImageDraw.text 의 xy = 글줄 상자의 왼쪽 위)에서
    잉크 상자 왼쪽 위까지의 거리(px)입니다. 빈칸만 있는 글이면 모양은 (0, 0) 입니다.
    """
    font = _font(size, weight)
    ascent, descent = font.getmetrics()
    pad = 2 + size // 4
    w = int(math.ceil(font.getlength(text))) + 2 * pad
    h = ascent + descent + 2 * pad
    img = Image.new("L", (max(1, w), max(1, h)), 0)
    ImageDraw.Draw(img).text((pad, pad), text, font=font, fill=255)
    a = np.array(img, dtype=np.uint8)
    rows = np.flatnonzero(a.any(axis=1))
    cols = np.flatnonzero(a.any(axis=0))
    if rows.size == 0:
        mask = np.zeros((0, 0), dtype=np.uint8)
        mask.flags.writeable = False
        return mask, 0, 0
    mask = np.ascontiguousarray(a[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1])
    mask.flags.writeable = False
    return mask, int(cols[0]) - pad, int(rows[0]) - pad


# ---------------------------------------------------------------------------
# 합성 도우미(작은 조각만 고칩니다)
# ---------------------------------------------------------------------------

def _clip_box(img, x, y, h, w):
    """(x, y) 에서 시작하는 h × w 조각과 영상이 겹치는 범위: (영상 x0, y0, x1, y1, 조각 x0, y0) 또는 None."""
    H, W = img.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + w), min(H, y + h)
    if x0 >= x1 or y0 >= y1:
        return None
    return x0, y0, x1, y1, x0 - x, y0 - y


def _blend(img, x, y, cover, color, alpha=1.0):
    """img 의 (x, y) 부터 덮임 정도 cover(0~1 float 또는 0~255 uint8 의 (h, w))만큼 단색 color 를 섞습니다.

    새 값 = round(원래 값 × (1 - a) + color × a), a = alpha × 덮임 정도. 영상 밖은 자릅니다. img 를 고칩니다.
    """
    if cover.size == 0:
        return
    box = _clip_box(img, int(x), int(y), cover.shape[0], cover.shape[1])
    if box is None:
        return
    x0, y0, x1, y1, cx, cy = box
    c = cover[cy:cy + (y1 - y0), cx:cx + (x1 - x0)]
    if c.dtype == np.uint8:
        a = c.astype(np.float64) * (float(alpha) / 255.0)
    else:
        a = np.asarray(c, dtype=np.float64) * float(alpha)
    if not a.any():
        return
    part = img[y0:y1, x0:x1]
    a = a[..., None]
    col = np.asarray(color, dtype=np.float64)
    mixed = part * (1.0 - a) + col * a          # 덮임 0 인 픽셀은 원래 값 그대로 나옵니다
    np.rint(mixed, out=mixed)
    np.clip(mixed, 0, 255, out=mixed)
    part[...] = mixed.astype(np.uint8)


def _blend_full(img, x0, y0, x1, y1, color, alpha):
    """영상의 [y0:y1, x0:x1] 전체에 단색 color 를 불투명도 alpha 로 섞습니다(0~255 표로 빠르게. 값은 _blend 와 같음)."""
    H, W = img.shape[:2]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    if x0 >= x1 or y0 >= y1:
        return
    values = np.arange(256, dtype=np.float64)
    region = img[y0:y1, x0:x1]
    for ch in range(3):
        lut = np.clip(np.rint(values * (1.0 - alpha) + float(color[ch]) * alpha), 0, 255).astype(np.uint8)
        region[..., ch] = lut[region[..., ch]]


def _round_rect_cover(w, h, radius, rows=None):
    """w × h 둥근 사각형(모서리 반지름 radius)의 픽셀 덮임 정도(0~1, float64). rows 를 주면 그 행만.

    픽셀 가운데에서 안쪽 사각형 [r, w - r] × [r, h - r] 까지의 거리 d 로 덮임 = clip(r - d + 0.5, 0, 1) 입니다.
    곧은 변의 픽셀은 모두 1 이고, 모서리만 매끄럽게 줄어듭니다(그라데이션 채움이 아닙니다).
    """
    r = min(float(radius), w / 2.0, h / 2.0)
    ys = (np.arange(h, dtype=np.float64) if rows is None else np.asarray(rows, dtype=np.float64)) + 0.5
    xs = np.arange(w, dtype=np.float64) + 0.5
    dx = np.maximum(np.maximum(r - xs, xs - (w - r)), 0.0)
    dy = np.maximum(np.maximum(r - ys, ys - (h - r)), 0.0)
    d = np.sqrt(dy[:, None] ** 2 + dx[None, :] ** 2)
    return np.clip(r - d + 0.5, 0.0, 1.0)


@functools.lru_cache(maxsize=1024)
def _pill_cover(w, h):
    """w × h 알약(모서리 반지름 = 높이의 절반)의 덮임 정도. 읽기 전용."""
    cover = _round_rect_cover(w, h, h / 2.0)
    cover.flags.writeable = False
    return cover


def _shade_round_rect(img, x, y, w, h, radius, color, alpha):
    """(x, y) 에서 시작하는 w × h 둥근 사각형을 단색 color, 불투명도 alpha 로 덮습니다(큰 상자도 빠르게).

    모서리가 있는 위·아래 띠만 덮임 정도를 계산하고, 가운데 행들은 덮임이 1 이므로 _blend_full 로 칠합니다.
    """
    if w <= 0 or h <= 0:
        return
    r = int(math.ceil(min(float(radius), w / 2.0, h / 2.0)))
    top = np.arange(0, min(r, h))
    bottom = np.arange(max(h - r, r), h)
    if top.size:
        _blend(img, x, y, _round_rect_cover(w, h, radius, top), color, alpha)
    if bottom.size:
        _blend(img, x, y + int(bottom[0]), _round_rect_cover(w, h, radius, bottom), color, alpha)
    if h - r > r:
        _blend_full(img, x, y + r, x + w, y + h - r, color, alpha)


def _pill_size(text, font_px):
    """알약 크기 (너비, 높이)와 글자 모양. 높이 = 글자 크기 × 1.25(잉크 + 2 px 이상), 너비 ≥ 높이."""
    mask, _, _ = _text_ink(text, font_px, 600)
    ink_h, ink_w = mask.shape
    h = max(ink_h + 2, _round(font_px * _PILL_HEIGHT))
    w = max(h, ink_w + 2 * _round(font_px * _PILL_PAD_X))
    return w, h, mask


def _pill_box(img_shape, text, centre, font_px):
    """centre(x, y)에 가운데를 맞춘 알약의 왼쪽 위 (x, y)와 크기. 영상 밖으로 나가지 않게 옮깁니다."""
    w, h, _ = _pill_size(text, font_px)
    H, W = img_shape[:2]
    x = _round(centre[0] - w / 2.0)
    y = _round(centre[1] - h / 2.0)
    x = min(max(x, 0), max(0, W - w))
    y = min(max(y, 0), max(0, H - h))
    return x, y, w, h


def _draw_pill(img, text, centre, font_px):
    """흰 글자 + 검정 60 % 알약 바탕을 centre 에 그립니다(DESIGN 2.4 '물체 번호'). 돌려주는 값: 알약 (x, y, w, h)."""
    x, y, w, h = _pill_box(img.shape, text, centre, font_px)
    _, _, mask = _pill_size(text, font_px)
    _blend(img, x, y, _pill_cover(w, h), LABEL_BG_COLOR, LABEL_BG_ALPHA)
    ink_h, ink_w = mask.shape
    _blend(img, x + (w - ink_w) // 2, y + (h - ink_h) // 2, mask, TEXT_COLOR)
    return x, y, w, h


def _draw_pill_at(img, text, x, y, font_px):
    """왼쪽 위를 (x, y)에 둔 알약(영상 밖으로 나가지 않게 옮김). 뺀 물체의 이유 글자에 씁니다."""
    w, h, _ = _pill_size(text, font_px)
    return _draw_pill(img, text, (x + w / 2.0, y + h / 2.0), font_px)


# ---------------------------------------------------------------------------
# 알약 자리 정하기(물체를 다 가리지 않게, 안내 상자와 겹치지 않게)
# ---------------------------------------------------------------------------

def _rects_overlap(a, b):
    """두 사각형 (x, y, 너비, 높이)가 한 픽셀이라도 겹치는지."""
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def _clamp_rect(x, y, w, h, img_shape):
    """(x, y)를 w × h 사각형이 영상 안에 들도록 옮깁니다(영상보다 크면 왼쪽 위에 붙임)."""
    H, W = int(img_shape[0]), int(img_shape[1])
    x = min(max(int(x), 0), max(0, W - w))
    y = min(max(int(y), 0), max(0, H - h))
    return x, y


def _pill_rect(img_shape, text, centre, font_px):
    """centre 에 가운데를 맞춘 알약 사각형 (x, y, w, h, 글자 크기). 영상 밖으로 나가지 않게 옮깁니다."""
    x, y, w, h = _pill_box(img_shape, text, centre, font_px)
    return x, y, w, h, int(font_px)


def _hidden_px(lab, k, rect):
    """사각형 rect 안에 든 물체 k 의 픽셀 수(알약이 가리는 물체 픽셀)."""
    x, y, w, h = rect[:4]
    return int(np.count_nonzero(lab[y:y + h, x:x + w] == k))


def _object_bbox(contours):
    """윤곽 점들의 경계 상자 (x0, y0, x1, y1), 끝 포함."""
    pts = np.concatenate([np.asarray(c).reshape(-1, 2) for c in contours])
    return int(pts[:, 0].min()), int(pts[:, 1].min()), int(pts[:, 0].max()), int(pts[:, 1].max())


def _number_pill_rect(lab, k, area, contours, text, centre, font_px, limit, reach):
    """물체 k 의 번호 알약 자리 (x, y, w, h, 글자 크기)를 정합니다.

    1) 물체 안(centre = 경계에서 가장 먼 픽셀)에 font_px 로 둡니다. 알약 상자 안에 든 물체 k 의 픽셀이 넓이의
       limit 배 이하이면 그 자리입니다.
    2) 넘으면 그 물체의 글자만 줄입니다(MIN_FONT_PX 까지. 넓이 비로 크기를 어림한 뒤 10 % 씩).
    3) MIN_FONT_PX 에서도 넘으면(아주 작은 물체) 알약을 물체 경계 상자의 오른쪽·왼쪽·아래·위 가운데 하나에
       윤곽 띠(reach px) 바깥으로 띄워 둡니다. 그 물체를 가장 적게, 그다음 다른 물체를 가장 적게 덮는 쪽을
       고릅니다(같으면 이 순서).
    """
    shape = lab.shape
    f = int(font_px)
    rect = _pill_rect(shape, text, centre, f)
    hidden = _hidden_px(lab, k, rect)
    if hidden <= limit * area:
        return rect
    f_next = max(MIN_FONT_PX, min(f - 1, int(f * math.sqrt(limit * area / float(hidden)))))
    while f > MIN_FONT_PX:
        f = f_next
        rect = _pill_rect(shape, text, centre, f)
        if _hidden_px(lab, k, rect) <= limit * area:
            return rect
        f_next = max(MIN_FONT_PX, min(f - 1, int(f * 0.9)))
    w, h, _ = _pill_size(text, f)
    bx0, by0, bx1, by1 = _object_bbox(contours)
    gap = int(reach) + 1
    cx, cy = centre
    wants = [(bx1 + 1 + gap, cy - h / 2.0),          # 오른쪽
             (bx0 - gap - w, cy - h / 2.0),          # 왼쪽
             (cx - w / 2.0, by1 + 1 + gap),          # 아래
             (cx - w / 2.0, by0 - gap - h)]          # 위
    best = None
    for wx, wy in wants:
        x, y = _clamp_rect(_round(wx), _round(wy), w, h, shape)
        part = lab[y:y + h, x:x + w]
        own = int(np.count_nonzero(part == k))
        other = int(np.count_nonzero(part)) - own
        score = (own, other)
        if best is None or score < best[0]:
            best = (score, (x, y, w, h, f))
    return best[1]


def _away_from_box(rect, box, img_shape, taken, gap):
    """안내 상자 box(x0, y0, x1, y1, 끝 제외)와 겹치는 알약 rect 를 상자 바로 아래나 오른쪽으로 옮깁니다.

    아래(같은 x)와 오른쪽(같은 y) 가운데 덜 움직이는 쪽부터, 상자 가장자리를 따라 알약 한 칸씩 비켜 가며 상자·
    다른 알약(taken)과 겹치지 않고 영상 안에 드는 첫 자리를 고릅니다. 그런 자리가 없으면 상자와 가장 적게
    겹치는 자리입니다. 돌려주는 값: 새 rect (x, y, w, h, 글자 크기).
    """
    x, y, w, h, f = rect
    bx0, by0, bx1, by1 = box
    guard = (bx0 - gap, by0 - gap, (bx1 - bx0) + 2 * gap, (by1 - by0) + 2 * gap)
    below = [(x + s * (w + gap), by1 + gap) for s in (0, 1, -1, 2, -2, 3, -3, 4, -4)]
    right = [(bx1 + gap, y + s * (h + gap)) for s in (0, 1, -1, 2, -2, 3, -3, 4, -4)]
    order = (below, right) if (by1 + gap - y) <= (bx1 + gap - x) else (right, below)
    fallback = None
    for line in order:
        for wx, wy in line:
            cx, cy = _clamp_rect(wx, wy, w, h, img_shape)
            cand = (cx, cy, w, h)
            if _rects_overlap(cand, guard):
                ox = max(0, min(cx + w, bx1) - max(cx, bx0))
                oy = max(0, min(cy + h, by1) - max(cy, by0))
                if fallback is None or ox * oy < fallback[0]:
                    fallback = (ox * oy, cand)
                continue
            if any(_rects_overlap(cand, t) for t in taken):
                if fallback is None or fallback[0] > 0:
                    fallback = (0, cand)
                continue
            return cx, cy, w, h, f
    return fallback[1] + (f,)


class _RectIndex:
    """놓은 알약 사각형 (x, y, w, h) 의 칸 색인. 새 사각형이 어느 것과 겹치는지 가까운 칸만 보고 빠르게 셉니다.

    정한 지시선(add_line)도 넣을 수 있습니다. 그러면 hits 가 그 선에서 굵기의 절반 + gap 안에 드는 사각형도 막습니다
    (검증 VQA-02: 지시선을 그은 뒤 어느 길로 두는 알약도 그 지시선 위에 놓이지 않게).
    """

    def __init__(self, cell):
        self.cell = max(8, int(cell))
        self.cells = {}
        self.rects = []
        self.lines = []          # 지시선 (점들 (N, 2), 굵기의 절반)(검증 VQA-02)
        self.line_cells = {}

    def _keys(self, x, y, w, h):
        c = self.cell
        for cy in range(int(y) // c, (int(y) + int(h) - 1) // c + 1):
            for cx in range(int(x) // c, (int(x) + int(w) - 1) // c + 1):
                yield cx, cy

    def add(self, rect):
        x, y, w, h = (int(v) for v in rect[:4])
        i = len(self.rects)
        self.rects.append((x, y, w, h))
        for key in self._keys(x, y, w, h):
            self.cells.setdefault(key, []).append(i)

    def add_line(self, points, half):
        """정한 지시선(점들 (N, 2), 굵기의 절반 half px)을 넣습니다. 그 뒤 hits 는 이 선도 장애물로 봅니다(검증 VQA-02)."""
        pts = np.asarray(points, dtype=np.float64)
        i = len(self.lines)
        self.lines.append((pts, float(half)))
        r = int(math.ceil(half)) + 1
        lx0, ly0 = int(math.floor(pts[:, 0].min())) - r, int(math.floor(pts[:, 1].min())) - r
        lx1, ly1 = int(math.floor(pts[:, 0].max())) + r, int(math.floor(pts[:, 1].max())) + r
        for key in self._keys(lx0, ly0, lx1 - lx0 + 1, ly1 - ly0 + 1):
            self.line_cells.setdefault(key, []).append(i)

    def near(self, rect, gap):
        """rect 둘레로 gap px 를 넓힌 사각형과 겹치는 놓은 사각형 (x, y, w, h) 목록(지시선 검사용, 검증 VR-03)."""
        x, y, w, h = (int(v) for v in rect[:4])
        q = (x - gap, y - gap, w + 2 * gap, h + 2 * gap)
        seen, out = set(), []
        for key in self._keys(*q):
            for i in self.cells.get(key, ()):
                if i not in seen:
                    seen.add(i)
                    if _rects_overlap(q, self.rects[i]):
                        out.append(self.rects[i])
        return out

    def hits(self, rect, gap):
        """rect 둘레로 gap px 를 넓힌 사각형이 놓은 사각형 하나와라도 겹치는지(알약 사이에 gap px 이상 비게),
        또는 정한 지시선의 점이 rect 에서 (그 선 굵기의 절반 + gap) px 안에 있는지(_leader_spot 의 지시선-알약 검사와 같은
        부등호. 검증 VQA-02)."""
        x, y, w, h = (int(v) for v in rect[:4])
        q = (x - gap, y - gap, w + 2 * gap, h + 2 * gap)
        seen = set()
        for key in self._keys(*q):
            for i in self.cells.get(key, ()):
                if i in seen:
                    continue
                seen.add(i)
                if _rects_overlap(q, self.rects[i]):
                    return True
        if self.lines:
            seen = set()
            for key in self._keys(*q):
                for i in self.line_cells.get(key, ()):
                    if i in seen:
                        continue
                    seen.add(i)
                    pts, half = self.lines[i]
                    if _points_rect_gap(pts, (x, y, w, h)) <= half + gap:
                        return True
        return False


def _object_reach(lab, k, x, y):
    """픽셀 (x, y)에서 물체 k 안으로 왼쪽·오른쪽·위·아래로 이어진 물체 픽셀 수 (왼, 오, 위, 아래)(그 픽셀 제외).

    (x, y)가 영상 밖이거나 물체 k 의 픽셀이 아니면 None 입니다.
    """
    height, width = lab.shape
    if not (0 <= x < width and 0 <= y < height) or lab[y, x] != k:
        return None

    def run(seq):
        off = np.flatnonzero(seq != k)
        return int(off[0]) if off.size else int(seq.size)

    row, col = lab[y], lab[:, x]
    left = run(row[x - 1::-1]) if x > 0 else 0
    right = run(row[x + 1:])
    up = run(col[y - 1::-1]) if y > 0 else 0
    down = run(col[y + 1:])
    return left, right, up, down


def _pill_font_within(lab, k, text, centre, font_px):
    """번호 알약이 물체의 짧은 축보다 두껍거나 사진보다 크지 않게 줄인 글자 크기(px, MIN_FONT_PX 이상).

    알약은 centre(경계에서 가장 먼 픽셀의 가운데)에 가운데를 맞춰 둡니다. 그 픽셀에서 물체 안으로 왼쪽·오른쪽·
    위·아래로 이어진 픽셀 수 가운데 가장 작은 것을 d 라 하면(물체의 짧은 축은 약 2d + 1),
        알약 높이 ≤ 2d + 1, 알약 너비 ≤ 사진 너비 - 2, 알약 높이 ≤ 사진 높이 - 2
    가 되는 가장 큰 글자 크기를 고릅니다. 그러면 알약이 물체보다 두껍지 않아 물체 위에 놓이고(가운데 픽셀에서
    위·아래 d 안), 사진 밖으로 잘리지 않습니다(검증 QA-R3-2: 너비 120 px 사진의 너비 80 px 긴 잎에 175 × 175 px
    알약이 사진 밖으로 55 px 잘리고 물체 위끝보다 48 px 위로 나감). 알약 너비는 물체 폭으로 묶지 않습니다(길쭉한
    낟알의 두 자리 번호처럼 알약이 물체 폭보다 조금 넓은 것은 예전처럼 둡니다).
    11 px 에서도 들지 않으면 11 px 입니다(작은 물체는 그다음 가림 규칙이 물체 밖 옆에 둘지 정합니다).
    """
    f = int(font_px)
    if f <= MIN_FONT_PX:
        return f
    height, width = lab.shape
    reach = _object_reach(lab, k, int(math.floor(centre[0])), int(math.floor(centre[1])))
    if reach is None:
        return f
    max_w = width - 2
    max_h = min(2 * min(reach) + 1, height - 2)
    w, h, _ = _pill_size(text, f)
    if w <= max_w and h <= max_h:
        return f
    f = max(MIN_FONT_PX, min(f - 1, int(f * min(max_w / float(w), max_h / float(h)))))
    while f > MIN_FONT_PX:
        w, h, _ = _pill_size(text, f)
        if w <= max_w and h <= max_h:
            break
        f -= 1
    return f


def _suspect_min_font(shape, text, font_px):
    """분리 의심 '?' 알약 글자의 하한(px): max(MIN_FONT_PX, 올림(SUSPECT_MIN_FONT_RATIO × font_px)).

    font_px 는 그 그림의 번호 알약 글자 크기(qa_style 의 font_px)입니다. 번호 없이 그려도(numbers=False) 같습니다.
    그 크기의 알약이 사진(너비·높이 - 2)에 들지 않으면 들 때까지 줄입니다(MIN_FONT_PX 까지).
    """
    t = max(MIN_FONT_PX, int(math.ceil(SUSPECT_MIN_FONT_RATIO * int(font_px))))
    height, width = shape[:2]
    while t > MIN_FONT_PX:
        w, h, _ = _pill_size(text, t)
        if w <= width - 2 and h <= height - 2:
            break
        t -= 1
    return t


def _number_pill_plan(lab, k, area, text, centre, font_px, limit, min_font=None):
    """번호 알약의 첫 자리: ('inside', 사각형), ('beside', 사각형) 또는 ('move', 사각형, 분리 의심만).

    _number_pill_rect 의 1)·2) 단계(물체 안 경계에서 가장 먼 픽셀 + 그 물체의 글자만 줄이기)와 같습니다. 다만 글자
    크기는 먼저 _pill_font_within 으로 알약이 물체(가운데 가로줄·세로줄)와 사진 밖으로 나가지 않는 크기까지 줄입니다
    (좁고 긴 물체에서 알약이 물체보다 넓어 사진 밖으로 잘리던 문제, 검증 QA-R3-2). MIN_FONT_PX 에서도 물체 픽셀을
    limit × 넓이보다 많이 가리면 'beside'(물체 밖 옆에 둘 11 px 알약)이고, 자리는 _place_labels 가 다른 알약과
    겹치지 않게 찾습니다. 사각형은 (x, y, w, h, 글자 크기)입니다.

    min_font(분리 의심 '?' 알약, _suspect_min_font)를 주면 글자를 그 아래로 줄이지 않습니다(검증 QA-R3-3). 물체 가운데에
    min_font 이상으로 들지 않거나(짧은 축·사진 크기) 물체를 limit × 넓이보다 많이 가리면 min_font 알약을 옮깁니다.
    알약(너비 × 높이)이 물체 넓이보다 작으면 'move'(물체를 limit × 넓이 이하로 가리는 가장 가까운 자리. 물체에 걸칠 수
    있음), 크면 'beside'(물체 밖 옆)입니다. 빽빽한 낟알 사이에서 알약이 이웃 낟알 쪽에 놓여 어느 물체의 표시인지
    헷갈리지 않게 하려는 것입니다(7016 × 4960 낟알 682 개 장면: 모두 'beside' 이면 분리 의심 알약 30 개 가운데 19 개가
    제 물체보다 이웃 물체에 더 가까웠음). min_font 가 없으면 예전과 같습니다.
    """
    shape = lab.shape
    f = _pill_font_within(lab, k, text, centre, font_px)
    floor = MIN_FONT_PX if min_font is None else max(MIN_FONT_PX, int(min_font))

    def moved():
        rect_t = _pill_rect(shape, text, centre, floor)
        return ("move" if rect_t[2] * rect_t[3] <= area else "beside"), rect_t

    if min_font is not None and f < floor:
        return moved()
    rect = _pill_rect(shape, text, centre, f)
    hidden = _hidden_px(lab, k, rect)
    if hidden <= limit * area:
        return "inside", rect
    f_next = max(floor, min(f - 1, int(f * math.sqrt(limit * area / float(hidden)))))
    while f > floor:
        f = f_next
        rect = _pill_rect(shape, text, centre, f)
        if _hidden_px(lab, k, rect) <= limit * area:
            return "inside", rect
        f_next = max(floor, min(f - 1, int(f * 0.9)))
    if min_font is not None:
        return moved()
    return "beside", rect


def _rect_gap(x, y, w, h, bbox):
    """사각형 (x, y, w, h) 와 경계 상자 bbox(x0, y0, x1, y1, 끝 포함) 사이 빈 픽셀 수(유클리드). 겹치면 0. 배열도 됩니다."""
    bx0, by0, bx1, by1 = bbox
    dx = np.maximum(0, np.maximum(bx0 - (x + w), x - bx1 - 1))
    dy = np.maximum(0, np.maximum(by0 - (y + h), y - by1 - 1))
    return np.hypot(dx, dy)


def _outside_guard_reach(bbox, guard):
    """상자(guard, (x, y, w, h)) 밑에 든 물체 경계 상자에서 상자 바깥(아래·오른쪽)까지의 빈칸 수. 밑에 없으면 0."""
    if guard is None:
        return 0
    gx, gy, gw, gh = guard
    bx0, by0, bx1, by1 = bbox
    if bx1 < gx or by1 < gy or bx0 >= gx + gw or by0 >= gy + gh:
        return 0
    return max(0, min(gy + gh - by1 - 1, gx + gw - bx1 - 1))


def _find_spot(lab, k, area_limit, bbox, size, pref, index, gap, guard, d_min, d_max, step, near=None, leader=None):
    """알약을 둘 빈자리를 물체 둘레에서 가까운 것부터 찾습니다. 돌려주는 값: (x, y) 또는 None.

    lab, k     : 라벨 영상과 그 물체 번호(뺀 물체 이유 알약은 0: 가리는 물체 픽셀이 없음).
    area_limit : 그 물체 픽셀을 가려도 되는 수(px). size: 알약 (너비, 높이). pref: 바라는 왼쪽 위 (x, y).
    index, gap : 놓은 알약(_RectIndex)과 알약 사이 여유(px). guard: 피할 상자 (x, y, w, h) 또는 None.
    d_min, d_max : 알약과 물체 경계 상자 사이 빈 픽셀 수(유클리드)의 범위. step: 후보 격자 간격(px).
    near       : 분리 의심 '?' 알약이면 {'ctx': _near_context 값, 'd_lo', 'd_hi'[, 'clean']}. 그러면 _near_spot 으로
                 찾습니다(제 물체 위나 바로 곁, 가운데가 다른 물체보다 제 물체에 가까운 자리. d_min·d_max·step 은 쓰지 않음).
    leader     : (라) 지시선 자리이면 _leader_spot 의 인자 dict(it, s, reach, style, leaders, inner). 그러면 _leader_spot 의
                 값((사각형, 지시선) 또는 None)을 돌려줍니다(검증 VR-03. 글자 크기마다 자리를 찾는 길을 한곳에 둡니다).

    후보: 바라는 자리를 지나는 step 간격 격자 + 물체 경계 상자와 상자(guard)에 d_min 만큼 띄워 딱 붙는 자리.
    영상 안이고, guard·놓은 알약과 겹치지 않고, 그 물체를 area_limit 이하로 가리는 후보 가운데 거리가 가장 가까운
    것을 찾고, 그 거리 + step 안의 후보들 가운데 다른 물체를 가장 덜 가리는 자리를 고릅니다(같으면 가까운 것).
    """
    if leader is not None:
        return _leader_spot(lab, leader["it"], leader["s"], index, gap, guard, leader["reach"], leader["style"],
                            leader["leaders"], leader["inner"])
    if near is not None:
        return _near_spot(k, area_limit, bbox, size, pref, index, gap, guard, near)
    H, W = lab.shape
    w, h = int(size[0]), int(size[1])
    if w > W or h > H:
        return None
    bx0, by0, bx1, by1 = bbox
    reach = int(math.ceil(d_max))
    lo_x, hi_x = max(0, bx0 - reach - w), min(W - w, bx1 + reach + 1)
    lo_y, hi_y = max(0, by0 - reach - h), min(H - h, by1 + reach + 1)
    if lo_x > hi_x or lo_y > hi_y:
        return None
    px = min(max(int(pref[0]), lo_x), hi_x)
    py = min(max(int(pref[1]), lo_y), hi_y)
    dm = int(math.ceil(d_min))
    extra_x = [px, bx1 + 1 + dm, bx0 - dm - w, lo_x, hi_x]
    extra_y = [py, by1 + 1 + dm, by0 - dm - h, lo_y, hi_y]
    if guard is not None:
        gx, gy, gw, gh = guard
        extra_x += [gx + gw, gx - w]
        extra_y += [gy + gh, gy - h]
    xs = np.arange(px - ((px - lo_x) // step) * step, hi_x + 1, step, dtype=np.int64)
    ys = np.arange(py - ((py - lo_y) // step) * step, hi_y + 1, step, dtype=np.int64)
    xs = np.unique(np.concatenate([xs, [v for v in extra_x if lo_x <= v <= hi_x]]).astype(np.int64))
    ys = np.unique(np.concatenate([ys, [v for v in extra_y if lo_y <= v <= hi_y]]).astype(np.int64))
    X, Y = np.meshgrid(xs, ys)
    X, Y = X.ravel(), Y.ravel()
    D = _rect_gap(X, Y, w, h, bbox)
    ok = (D >= d_min - _EPS) & (D <= d_max + _EPS)
    if guard is not None:
        gx, gy, gw, gh = guard
        ok &= ~((X < gx + gw) & (gx < X + w) & (Y < gy + gh) & (gy < Y + h))
    if not ok.any():
        return None
    X, Y, D = X[ok], Y[ok], D[ok]
    C = (X - px) ** 2 + (Y - py) ** 2
    order = np.lexsort((C, D))
    best = None
    d_first = None
    for i in order:
        d = float(D[i])
        if d_first is not None and d > d_first + step:
            break
        x, y = int(X[i]), int(Y[i])
        if index.hits((x, y, w, h), gap):
            continue
        part = lab[y:y + h, x:x + w]
        own = int(np.count_nonzero(part == k)) if k else 0
        if own > area_limit:
            continue
        other = int(np.count_nonzero(part)) - own
        if d_first is None:
            d_first = d
        score = (other, d, int(C[i]))
        if best is None or score < best[0]:
            best = (score, (x, y))
    return None if best is None else best[1]


def _near_context(lab, k, bbox, d_hi, size):
    """분리 의심 '?' 알약 자리 찾기(_near_spot)에 쓰는 물체 k 둘레의 지도. 알약 크기 size(가장 큰 것) 기준입니다.

    물체 경계 상자를 여유 2 × (d_hi + 너비 + 높이) + 2 px 만큼 넓힌 곳(영상 안)에서
        own_d   : 각 픽셀 중심에서 물체 k 의 가장 가까운 픽셀 중심까지 거리(cv2.distanceTransform, 정확한 유클리드)
        other_d : 다른 물체(라벨 > 0, k 아님)까지 같은 거리(그 안에 다른 물체가 없으면 inf)
        own_i, other_i : 물체 k·다른 물체 픽셀 수의 적분 영상(알약이 가리는 수를 셈)
        split_i : 분리선 픽셀(물체 k 픽셀 가운데 다른 물체와 _SPLIT_LINE_PX 안) 수의 적분 영상('clean' 자리 찾기용)
    여유를 알약 자리의 거리 범위보다 넉넉히 두므로, 지도 밖의 다른 물체가 지도 안의 알약 가운데에 제 물체보다 가까울
    수는 없습니다(가운데에서 제 물체까지 ≤ d_hi + 너비 + 높이 < 가운데에서 지도 끝까지).
    """
    height, width = lab.shape
    bx0, by0, bx1, by1 = bbox
    m = 2 * (int(math.ceil(d_hi)) + int(size[0]) + int(size[1])) + 2
    x0, y0 = max(0, bx0 - m), max(0, by0 - m)
    x1, y1 = min(width, bx1 + 1 + m), min(height, by1 + 1 + m)
    sub = lab[y0:y1, x0:x1]
    own = sub == k
    other = sub > 0
    other &= ~own
    own_d = cv2.distanceTransform((~own).view(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    if other.any():
        other_d = cv2.distanceTransform((~other).view(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    else:
        other_d = np.full(own.shape, np.inf, dtype=np.float32)
    split = own & (other_d <= _SPLIT_LINE_PX)          # 분리선 픽셀(조각 픽셀 가운데 다른 물체와 3 px 안, 검증 VR-03)
    return {"x0": x0, "y0": y0, "own_d": own_d, "other_d": other_d,
            "own_i": cv2.integral(own.view(np.uint8)), "other_i": cv2.integral(other.view(np.uint8)),
            "split_i": cv2.integral(split.view(np.uint8))}


def _near_spot(k, area_limit, bbox, size, pref, index, gap, guard, near):
    """분리 의심 '?' 알약의 빈자리 (x, y) 또는 None(검증 VI-02). 지도는 near['ctx'](_near_context)입니다.

    후보는 지도 안의 모든 왼쪽 위 자리(1 px 간격) 가운데
        - 알약 사각형 안 픽셀에서 제 물체(k)까지 가장 가까운 픽셀 중심 거리 D 가 near['d_lo'] 이상 near['d_hi'] 이하
          (D = 0 이면 알약이 물체에 걸침. d_hi = 윤곽 띠 너비 + 2 + 알약 사이 여유 → 물체 위나 바로 곁),
        - 제 물체를 area_limit px 이하로 가리고,
        - 알약 가운데 픽셀에서 제 물체까지 거리 + √2 < 다른 물체까지 거리(√2 는 가운데 점과 그 픽셀 중심의 차이를
          두 번 더한 여유라, 알약의 실제 가운데에서도 제 물체가 다른 물체보다 가깝습니다),
        - 상자(guard)와 겹치지 않는 것입니다.
    그 가운데 (가운데에서 제 물체까지 거리(반올림), 다른 물체를 가리는 수, 바라는 자리 pref 까지 거리²) 가 작은
    순서로, 놓은 알약(index, 여유 gap)과 겹치지 않는 첫 자리를 고릅니다.
    near['clean'] 이 참이면 다른 물체 픽셀과 분리선 픽셀(_near_context 의 split_i)을 하나도 가리지 않는 자리만 봅니다
    (검증 VR-03. 사방이 이웃 낟알인 쐐기 조각에는 이런 자리가 없고, 외따로 있는 분리 의심 낟알에는 보통 있습니다).
    """
    ctx = near["ctx"]
    d_lo, d_hi = float(near["d_lo"]), float(near["d_hi"])
    w, h = int(size[0]), int(size[1])
    own_d, other_d = ctx["own_d"], ctx["other_d"]
    hc, wc = own_d.shape
    x0, y0 = ctx["x0"], ctx["y0"]
    bx0, by0, bx1, by1 = bbox
    r = int(math.ceil(d_hi)) + 1
    lx, hx = max(0, bx0 - x0 - r - w), min(wc - w, bx1 - x0 + r + 1)
    ly, hy = max(0, by0 - y0 - r - h), min(hc - h, by1 - y0 + r + 1)
    if lx > hx or ly > hy:
        return None
    nx, ny = hx - lx + 1, hy - ly + 1
    rect_min = cv2.erode(own_d, np.ones((h, w), np.uint8), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT,
                         borderValue=float(np.finfo(np.float32).max))[ly:ly + ny, lx:lx + nx]

    def box_sum(integ):
        return (integ[ly + h:ly + h + ny, lx + w:lx + w + nx] - integ[ly:ly + ny, lx + w:lx + w + nx]
                - integ[ly + h:ly + h + ny, lx:lx + nx] + integ[ly:ly + ny, lx:lx + nx])

    own_cover = box_sum(ctx["own_i"])
    other_cover = box_sum(ctx["other_i"])
    cy0, cx0 = ly + h // 2, lx + w // 2
    c_own = own_d[cy0:cy0 + ny, cx0:cx0 + nx]
    c_other = other_d[cy0:cy0 + ny, cx0:cx0 + nx]
    ok = (rect_min >= d_lo - _EPS) & (rect_min <= d_hi + _EPS) & (own_cover <= area_limit)
    ok &= c_own + math.sqrt(2.0) < c_other
    if near.get("clean"):
        # 깨끗한 자리(검증 VR-03): 다른 물체 픽셀과 제 물체의 분리선 픽셀을 하나도 가리지 않는 자리만
        ok &= (other_cover == 0) & (box_sum(ctx["split_i"]) == 0)
    Y, X = np.mgrid[ly + y0:ly + y0 + ny, lx + x0:lx + x0 + nx]
    if guard is not None:
        gx, gy, gw, gh = guard
        ok &= ~((X < gx + gw) & (gx < X + w) & (Y < gy + gh) & (gy < Y + h))
    idx = np.flatnonzero(ok)
    if idx.size == 0:
        return None
    X, Y = X.ravel()[idx], Y.ravel()[idx]
    C = (X - int(pref[0])) ** 2 + (Y - int(pref[1])) ** 2
    order = np.lexsort((C, other_cover.ravel()[idx], np.rint(c_own.ravel()[idx])))
    for i in order:
        x, y = int(X[i]), int(Y[i])
        if not index.hits((x, y, w, h), gap):
            return x, y
    return None


def _suspect_spot(lab, it, font_px, index, gap, guard, reach, blocked):
    """분리 의심 '?' 알약의 최종 자리 (사각형, 'inside' 또는 'near') 또는 (None, None)(검증 VI-02).

    위치를 크기보다 먼저 지킵니다. 글자 크기를 첫 크기(it['rect'] 의 크기, 보통 번호 글자의 3/4 =
    _suspect_min_font) → 그 3/4 → 1/2 → MIN_FONT_PX 로 차례로 낮추며, 크기마다
      1) 물체 가운데(경계에서 가장 먼 픽셀)에 두어 물체를 it['limit'] px 이하로 가리고 비어 있으면 그 자리('inside',
         _pill_font_within 의 크기 이하일 때만),
      2) 아니면 _find_spot(near=...) = _near_spot 으로 제 물체 위나 바로 곁에서 가운데가 다른 물체보다 제 물체에 가까운
         빈자리('near'). 알약(너비 × 높이)이 물체보다 넓으면 물체를 가리지 않고 윤곽 띠 바깥 바로 곁
         (D 가 띠 너비 + 2 이상)입니다.
    빽빽한 덩어리 가운데의 쐐기 조각은 사방이 이웃 낟알이라 3/4 크기로는 그런 자리가 없고, 그러면 줄인 알약이
    조각 위에 놓입니다(고치기 전 판(71f02ef)과 같은 자리. 3/4 크기를 지키려 조각 옆 빈자리로 옮기면 알약이 이웃
    낟알 옆에 놓여 어느 물체의 표시인지 헷갈렸습니다).
    """
    text, k, bbox, centre = it["text"], it["k"], it["bbox"], it["centre"]
    shape = lab.shape
    floor = int(it["rect"][4])
    area = it["area"]
    f_within = _pill_font_within(lab, k, text, centre, font_px)
    sizes = sorted({floor, max(MIN_FONT_PX, _round(floor * 0.75)), max(MIN_FONT_PX, _round(floor * 0.5)),
                    MIN_FONT_PX}, reverse=True)
    sizes = [s for s in sizes if s <= floor]
    ctx = None
    for s in sizes:
        if s <= f_within:
            rect = _pill_rect(shape, text, centre, s)
            if _hidden_px(lab, k, rect) <= it["limit"] and not blocked(rect):
                return rect, "inside"
        w, h, _ = _pill_size(text, s)
        d_hi = reach + 2 + gap
        if ctx is None:
            ctx = _near_context(lab, k, bbox, d_hi, (w, h))
        beside = w * h > area
        near = {"ctx": ctx, "d_lo": (reach + 2) if beside else 0, "d_hi": d_hi}
        pref = _pill_rect(shape, text, centre, s)[:2]
        spot = _find_spot(lab, k, 0 if beside else it["limit"], bbox, (w, h), pref, index, gap, guard,
                          0.0, float(d_hi), max(2, h // 3), near=near)
        if spot is not None:
            return (spot[0], spot[1], w, h, s), "near"
    return None, None


def _suspect_place(lab, it, style, index, gap, guard, reach, blocked, place, leaders):
    """(다)·(라) 분리 의심 '?' 알약의 자리(검증 VR-03). 돌려주는 값: (사각형, 방법, 지시선 dict 또는 None).

    it['rect'][4] 가 첫 글자 크기(보통 번호 글자의 3/4, _suspect_min_font)입니다. 차례로
      1) 'clean': 그 크기로 제 물체 위나 바로 곁(_near_spot, 가운데에서 가장 가까운 물체가 제 물체)이면서 다른 물체
         픽셀과 분리선 픽셀을 하나도 가리지 않는 자리. 외따로 있는 분리 의심 낟알은 보통 여기서 정해집니다.
      2) 'leader'(place 가 'leader' 일 때만): 그 크기로 조각 가까운 빈 배경 + 지시선(_leader_spot).
      3) 'inside': 글자를 10 % 씩 줄여 가며(_suspect_sizes) 조각 안, 분리선과 윤곽 안쪽 흰 띠를 덮지 않는 자리
         (_inside_spot).
      4) VI-02 의 길(_suspect_spot): 제 물체 위나 바로 곁, 3/4·1/2·11 px 로 줄이며. 방법은 'inside' 또는 'near'.
    어디에도 없으면 (None, None, None) 이고, _place_labels 가 예전 길로 둡니다.
    """
    text, k, bbox, centre = it["text"], it["k"], it["bbox"], it["centre"]
    shape = lab.shape
    floor = int(it["rect"][4])
    inner = (int(style["outline_white"]) + 1) // 2            # 물체 윤곽의 안쪽 흰 띠(가장 굵은 것)
    w, h, _ = _pill_size(text, floor)
    d_hi = reach + 2 + gap
    beside = w * h > it["area"]
    near = {"ctx": _near_context(lab, k, bbox, d_hi, (w, h)), "d_lo": (reach + 2) if beside else 0, "d_hi": d_hi,
            "clean": True}
    pref = _pill_rect(shape, text, centre, floor)[:2]
    spot = _find_spot(lab, k, 0 if beside else it["limit"], bbox, (w, h), pref, index, gap, guard, 0.0,
                      float(d_hi), max(2, h // 3), near=near)
    if spot is not None:
        return (spot[0], spot[1], w, h, floor), "clean", None
    if place == "leader":
        got = _find_spot(lab, k, 0, bbox, (w, h), pref, index, gap, guard, 0.0, 0.0, max(2, h // 3),
                         leader={"it": it, "s": floor, "reach": reach, "style": style, "leaders": leaders,
                                 "inner": inner})
        if got is not None:
            return got[0], "leader", got[1]
    rect = _inside_spot(lab, it, _suspect_sizes(floor), blocked, max(_SPLIT_LINE_PX, inner) + 1)
    if rect is not None:
        return rect, "inside", None
    final, how = _suspect_spot(lab, it, int(style["font_px"]), index, gap, guard, reach, blocked)
    return final, how, None


def _suspect_sizes(floor):
    """(다) 조각 안 자리를 찾을 글자 크기들: floor 부터 10 % 씩 줄여 MIN_FONT_PX 까지(큰 것부터)."""
    sizes = [int(floor)]
    while sizes[-1] > MIN_FONT_PX:
        sizes.append(max(MIN_FONT_PX, min(sizes[-1] - 1, int(sizes[-1] * 0.9))))
    return sizes


def _inside_spot(lab, it, sizes, blocked, d_safe):
    """(다) 분리 의심 '?' 알약을 조각 안에 둘 자리 (x, y, w, h, 글자 크기) 또는 None(검증 VR-03).

    알약 사각형의 모든 픽셀이 제 물체 픽셀이고, 그 픽셀에서 물체 밖(다른 물체·배경·분리선 틈)까지 거리(픽셀 중심 사이)가
    d_safe 이상인 자리만 봅니다. 그러면 알약이 분리선 픽셀(다른 물체와 _SPLIT_LINE_PX 안)과 물체 윤곽의 안쪽 흰 띠를
    덮지 않습니다. 물체를 it['limit'] px(SUSPECT_MAX_COVER × 넓이) 넘게 가리는 크기는 건너뜁니다.
    sizes 의 큰 크기부터, 크기마다 알약 가운데가 물체 가운데(it['centre'])에 가장 가까운 빈자리(blocked 가 아님)를 고릅니다.
    """
    text, k, bbox, centre = it["text"], it["k"], it["bbox"], it["centre"]
    height, width = lab.shape
    bx0, by0, bx1, by1 = bbox
    x0, y0 = max(0, bx0 - 1), max(0, by0 - 1)
    x1, y1 = min(width, bx1 + 2), min(height, by1 + 2)
    own = lab[y0:y1, x0:x1] == k
    depth = cv2.distanceTransform(own.view(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    hc, wc = own.shape
    for s in sizes:
        w, h, _ = _pill_size(text, s)
        if w > wc or h > hc or w * h > it["limit"]:
            continue
        rect_min = cv2.erode(depth, np.ones((h, w), np.uint8), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT,
                             borderValue=0)[:hc - h + 1, :wc - w + 1]
        ys, xs = np.nonzero(rect_min >= d_safe - _EPS)
        if ys.size == 0:
            continue
        X, Y = xs + x0, ys + y0
        D = (X + w / 2.0 - centre[0]) ** 2 + (Y + h / 2.0 - centre[1]) ** 2
        for i in np.lexsort((X, Y, D)):
            rect = (int(X[i]), int(Y[i]), int(w), int(h), int(s))
            if not blocked(rect):
                return rect
    return None


def _leader_widths(style):
    """지시선의 (흰 선, 바깥 검은 선 한쪽) 굵기(px): 뺀 물체 점선과 같은 가는 굵기(흰 2 px 이상, DESIGN 2.4 어휘)."""
    return max(2, int(style["excluded_white"])), max(1, int(style["excluded_black"]))


def _segment_points(p0, p1, step=0.5):
    """선분 p0-p1 위의 점들 (N, 2)(step px 간격, 끝 포함)."""
    n = max(2, int(math.ceil(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / step)) + 1)
    t = np.linspace(0.0, 1.0, n)
    return np.column_stack([p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t])


def _points_rect_gap(pts, rect):
    """점들 (N, 2)(연속 좌표) 과 사각형 (x, y, w, h)(픽셀 [x, x + w) × [y, y + h)) 사이 가장 가까운 거리."""
    x, y, w, h = (float(v) for v in rect[:4])
    dx = np.maximum(0.0, np.maximum(x - pts[:, 0], pts[:, 0] - (x + w)))
    dy = np.maximum(0.0, np.maximum(y - pts[:, 1], pts[:, 1] - (y + h)))
    return float(np.hypot(dx, dy).min())


def _points_gap(a, b):
    """점들 a, b (N, 2) 사이 가장 가까운 거리."""
    d = (a[:, None, 0] - b[None, :, 0]) ** 2 + (a[:, None, 1] - b[None, :, 1]) ** 2
    return float(math.sqrt(float(d.min())))


def _leader_clear(rect, line, index, gap, guard, leaders, half, total):
    """지시선 자리 (알약 사각형 rect, 지시선 점들 line) 이 놓은 것들과 닿지 않는가(검증 VR-03, VQA-01).

    알약이 놓은 알약(여유 gap)·이미 정한 지시선(index 에 넣은 것)과 겹치지 않고, 지시선이 안내 상자(guard)·다른 알약에서
    굵기의 절반 + gap 넘게, 다른 지시선에서 굵기 + gap 넘게 떨어지고, 다른 지시선도 이 알약에서 굵기의 절반 + gap 넘게
    떨어지면 참입니다. half, total: 지시선 굵기(흰 선 + 양쪽 검은 선)의 절반과 전체(px).
    """
    if index.hits(rect, gap):
        return False
    lx0, ly0 = int(math.floor(line[:, 0].min())), int(math.floor(line[:, 1].min()))
    lbox = (lx0, ly0, int(math.ceil(line[:, 0].max())) - lx0 + 1, int(math.ceil(line[:, 1].max())) - ly0 + 1)
    pad = int(math.ceil(total + gap)) + 1
    if guard is not None and _points_rect_gap(line, guard) <= half + gap:
        return False
    if any(_points_rect_gap(line, r) <= half + gap for r in index.near(lbox, pad)):
        return False
    box = (min(lbox[0], rect[0]), min(lbox[1], rect[1]), max(lbox[0] + lbox[2], rect[0] + rect[2]),
           max(lbox[1] + lbox[3], rect[1] + rect[3]))
    for ld in _leaders_near(leaders, box, pad):
        if (_points_gap(line, ld["points"]) <= total + gap or _points_rect_gap(ld["points"], rect) <= half + gap
                or _points_rect_gap(line, ld["rect"]) <= half + gap):
            return False
    return True


def _leaders_near(leaders, box, pad):
    """box (x0, y0, x1, y1) 를 pad px 넓힌 곳에 지시선 점이나 알약 사각형이 걸칠 수 있는 지시선들(빨리 거르기만 함)."""
    out = []
    for ld in leaders:
        lb = ld.get("box")
        if lb is None:
            pts, r = ld["points"], ld["rect"]
            lb = (min(float(pts[:, 0].min()), r[0]), min(float(pts[:, 1].min()), r[1]),
                  max(float(pts[:, 0].max()), r[0] + r[2]), max(float(pts[:, 1].max()), r[1] + r[3]))
        if lb[0] - pad <= box[2] and box[0] <= lb[2] + pad and lb[1] - pad <= box[3] and box[1] <= lb[3] + pad:
            out.append(ld)
    return out


def _leader_lines(win, xs, ys, T, forbid=None):
    """지시선 후보 (알약 왼쪽 위 xs, ys(창 좌표), 끝점 T) 마다 시작점·바깥 길이·이웃 길이·분리선 길이를 셉니다.

    win: _leader_spot 의 창 정보 dict. 시작점 S 는 알약 가운데에서 T 로 가는 선분과 알약 사각형 가장자리가 만나는 점입니다.
    바깥 길이는 S 에서 제 조각 픽셀에 처음 닿을 때까지의 길이, 이웃 길이는 선 위의 점 가운데 다른 물체 픽셀에서 굵기의
    절반 안에 드는 길이, 분리선 길이는 분리선 픽셀에서 굵기의 절반 안에 드는 길이입니다.
    forbid 를 주면(_leader_forbid 의 창 마스크) 그 픽셀을 지나는 선은 처음부터 뺍니다(어차피 _leader_clear 에서 막힘).
    돌려주는 값: (남긴 번호, S, L, 바깥 길이, 이웃 길이, 분리선 길이) 또는 None(바깥 길이 ≤ 상한인 것이 없음).
    """
    w, h, cap, half = win["w"], win["h"], win["cap"], win["half"]
    own, hc, wc = win["own"], win["hc"], win["wc"]
    C = np.column_stack([xs + w / 2.0, ys + h / 2.0])
    v = T - C
    with np.errstate(divide="ignore"):
        ts = np.minimum(np.where(v[:, 0] != 0, (w / 2.0) / np.abs(v[:, 0]), np.inf),
                        np.where(v[:, 1] != 0, (h / 2.0) / np.abs(v[:, 1]), np.inf))
    S = C + ts[:, None] * v
    L = np.hypot(T[:, 0] - S[:, 0], T[:, 1] - S[:, 1])
    near = L <= cap + 2.0 * win["depth_max"] + win["total"] + 4
    if not near.any():
        return None
    keep = np.flatnonzero(near)
    S, T, L = S[keep], T[keep], L[keep]
    M = int(math.ceil(float(L.max()))) + 2
    t = np.linspace(0.0, 1.0, M)
    P = S[:, None, :] + (T - S)[:, None, :] * t[None, :, None]
    ix = np.clip(np.floor(P[..., 0]).astype(np.int64), 0, wc - 1)
    iy = np.clip(np.floor(P[..., 1]).astype(np.int64), 0, hc - 1)
    inside = own[iy, ix]
    entry = np.where(inside.any(axis=1), np.argmax(inside, axis=1), M - 1)
    seg = L / (M - 1)
    out_len = entry * seg
    ok = out_len <= cap + _EPS
    if forbid is not None:
        ok &= ~forbid[iy, ix].any(axis=1)
    if not ok.any():
        return None
    sel = np.flatnonzero(ok)
    iy, ix = iy[sel], ix[sel]
    neigh = np.count_nonzero(win["other_d"][iy, ix] <= half, axis=1) * seg[sel]
    over_split = np.count_nonzero(win["split_d"][iy, ix] <= half, axis=1) * seg[sel]
    return keep[sel], S[sel], T[sel], out_len[sel], neigh, over_split


def _leader_forbid(win, index, gap, guard, leaders):
    """지시선의 점이 들어가면 틀림없이 막히는 창 픽셀(VQA-01 의 다른 끝점 거르기, 보수적으로 좁게).

    픽셀 가운데에서 놓은 알약·안내 상자까지 (굵기의 절반 + gap - 1) px 이하, 이미 정한 지시선 점의 픽셀 가운데까지
    (굵기 + gap - 1.75) px 이하인 픽셀입니다. _leader_lines 의 표본점과 그 픽셀 가운데는 0.71 px 안이고, _leader_clear 가
    보는 0.5 px 간격 점 가운데 하나는 그 표본점에서 0.25 px 안입니다. 그래서 이 픽셀을 지나는 선은 _leader_clear 에서도
    반드시 막힙니다. 여기서 걸러지지 않은 선은 _leader_clear 로 정확히 다시 봅니다.
    """
    x0, y0, hc, wc = win["x0"], win["y0"], win["hc"], win["wc"]
    half, total = win["half"], win["total"]
    forbid = np.zeros((hc, wc), bool)
    r_rect = half + gap - 1.0
    pad = int(math.ceil(half + gap)) + 2
    rects = index.near((x0, y0, wc, hc), pad)
    if guard is not None:
        rects = list(rects) + [tuple(int(v) for v in guard)]
    if r_rect > 0:
        for rx, ry, rw, rh in rects:
            ax0, ay0 = max(0, rx - x0 - pad), max(0, ry - y0 - pad)
            ax1, ay1 = min(wc, rx - x0 + rw + pad), min(hc, ry - y0 + rh + pad)
            if ax0 >= ax1 or ay0 >= ay1:
                continue
            cx = np.arange(ax0, ax1) + x0 + 0.5
            cy = np.arange(ay0, ay1) + y0 + 0.5
            dx = np.maximum(0.0, np.maximum(rx - cx, cx - (rx + rw)))
            dy = np.maximum(0.0, np.maximum(ry - cy, cy - (ry + rh)))
            forbid[ay0:ay1, ax0:ax1] |= (dx[None, :] ** 2 + dy[:, None] ** 2) <= r_rect * r_rect
    r_line = total + gap - 1.75
    if leaders and r_line > 0:
        seed = np.zeros((hc, wc), bool)
        for ld in _leaders_near(leaders, (x0, y0, x0 + wc, y0 + hc), pad + total):
            px = np.floor(ld["points"][:, 0]).astype(np.int64) - x0
            py = np.floor(ld["points"][:, 1]).astype(np.int64) - y0
            m = (px >= 0) & (px < wc) & (py >= 0) & (py < hc)        # 창 밖 점은 빼도 됩니다(덜 거를 뿐)
            seed[py[m], px[m]] = True
        if seed.any():
            d = cv2.distanceTransform((~seed).view(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
            forbid |= d <= r_line
    return forbid


def _leader_spot(lab, it, s, index, gap, guard, reach, style, leaders, inner):
    """(라) 분리 의심 '?' 알약을 조각 가까운 빈 배경에 두고 조각 안까지 지시선을 그을 자리(검증 VR-03, VQA-01).

    돌려주는 값: (사각형 (x, y, w, h, s), 지시선 {'start', 'end', 'white', 'black', 'rect', 'points'}) 또는 None.
    lab, it : 라벨 영상과 _place_labels 의 알약 항목. s: 글자 크기. index, gap, guard: 놓은 알약·여유·안내 상자.
    reach   : 윤곽 띠가 물체 밖으로 나온 너비. leaders: 이미 정한 지시선 목록. inner: 조각 윤곽의 안쪽 흰 띠 너비(px).

    알약 자리(왼쪽 위, 알약 높이의 1/4 간격 격자)는 알약 사각형의 모든 픽셀이 어느 물체에서도 reach + gap + 1 px 넘게
    떨어진 곳(물체와 윤곽을 가리지 않음)입니다. 지시선은 알약 가운데에서 조각 안 '깊은 점'(조각 밖까지 inner + 지시선
    굵기의 절반 + 1 px 이상인 픽셀)으로 가는 선분을 알약 사각형 가장자리에서 시작해 그 점에서 끝냅니다. 알약 가장자리에서
    조각에 닿을 때까지의 바깥 길이는 _LEADER_MAX × 알약 높이 이하입니다. 후보를 (지시선이 덮는 다른 물체의 길이,
    분리선 픽셀의 길이, 바깥 길이) 가 작은 순서로 보고, _leader_clear(놓은 알약·안내 상자·다른 지시선과 닿지 않음)를
    지키는 첫 자리를 고릅니다.
      1) 먼저 알약 자리마다 알약 가운데에서 가장 가까운 깊은 점 하나로 선을 긋습니다.
      2) 1) 에서 자리가 없으면(가장 가까운 깊은 점으로 가는 선이 모두 다른 알약 등에 막힘) 알약 자리마다 깊은 점 여러
         개(깊은 점을 고른 간격으로 솎은 것, _LEADER_TARGETS 개 안팎)로 선을 긋고 같은 조건·순서로 다시 봅니다(검증
         VQA-01). 알약 자리의 모든 선이 막힐 때만 그 자리를 버립니다. 그래서 3/4 크기 자리를 정말 찾지 못할 때만
         _suspect_place 가 글자를 줄입니다. 모든 '?' 알약이 1) 에서 자리를 찾으면 그림은 예전과 같습니다. 2) 로 놓인
         알약이 있으면 뒤 번호 '?' 알약의 자리가 바뀔 수 있습니다(최종 확인 NEW-01: 빽빽한 4000 × 6000 합성 장면에서
         줄인 알약은 609 → 509 개로 줄었지만, 그 가운데 14 개는 앞 번호 알약이 2) 로 자리를 먼저 차지해 줄었습니다).
    """
    from scipy.spatial import cKDTree

    text, k, bbox = it["text"], it["k"], it["bbox"]
    height, width = lab.shape
    w, h, _ = _pill_size(text, s)
    white, black = _leader_widths(style)
    total = white + 2 * black
    half = total / 2.0
    cap = _LEADER_MAX * h
    clear = reach + gap + 1
    bx0, by0, bx1, by1 = bbox
    m = int(math.ceil(cap)) + w + h + total + reach + gap + 8
    x0, y0 = max(0, bx0 - m), max(0, by0 - m)
    x1, y1 = min(width, bx1 + 1 + m), min(height, by1 + 1 + m)
    sub = lab[y0:y1, x0:x1]
    hc, wc = sub.shape
    if w > wc or h > hc:
        return None
    own = sub == k
    obj = sub > 0
    other = obj & ~own

    def dist_to(mask):
        if not mask.any():
            return np.full(mask.shape, np.inf, dtype=np.float32)
        return cv2.distanceTransform((~mask).view(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)

    rect_min = cv2.erode(dist_to(obj), np.ones((h, w), np.uint8), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT,
                         borderValue=0)[:hc - h + 1, :wc - w + 1]
    step = max(1, h // _LEADER_GRID)
    ys, xs = np.nonzero(rect_min >= clear)
    keep = (ys % step == 0) & (xs % step == 0)
    ys, xs = ys[keep], xs[keep]
    if guard is not None and ys.size:
        gx, gy, gw, gh = guard
        X, Y = xs + x0, ys + y0
        sel = ~((X < gx + gw) & (gx < X + w) & (Y < gy + gh) & (gy < Y + h))
        ys, xs = ys[sel], xs[sel]
    if ys.size == 0:
        return None
    depth = cv2.distanceTransform(own.view(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    d_in = inner + math.ceil(half) + 1
    deep = own & (depth >= min(d_in, float(depth.max())) - _EPS)
    dy, dx = np.nonzero(deep)
    pts = np.column_stack([dx + 0.5, dy + 0.5])
    other_d = dist_to(other)
    split = own & (other_d <= _SPLIT_LINE_PX)
    win = {"w": w, "h": h, "cap": cap, "half": half, "total": total, "own": own, "hc": hc, "wc": wc,
           "x0": x0, "y0": y0, "depth_max": float(depth.max()), "other_d": other_d, "split_d": dist_to(split)}

    def first_clear(got, cand):
        """got(_leader_lines 값)을 (이웃, 분리선, 바깥 길이) 순서로 보고 _leader_clear 를 지키는 첫 자리."""
        if got is None:
            return None
        sel, S, T, out_len, neigh, over_split = got
        order = np.lexsort((out_len, np.rint(over_split), np.rint(neigh)))
        for i in order:
            c = cand[sel[i]]
            rect = (int(xs[c] + x0), int(ys[c] + y0), int(w), int(h))
            p0 = (float(S[i, 0] + x0), float(S[i, 1] + y0))
            p1 = (float(T[i, 0] + x0), float(T[i, 1] + y0))
            line = _segment_points(p0, p1)
            if _leader_clear(rect, line, index, gap, guard, leaders, half, total):
                box = (min(float(line[:, 0].min()), rect[0]), min(float(line[:, 1].min()), rect[1]),
                       max(float(line[:, 0].max()), rect[0] + w), max(float(line[:, 1].max()), rect[1] + h))
                return rect + (int(s),), {"start": p0, "end": p1, "white": white, "black": black, "rect": rect,
                                          "points": line, "box": box}
        return None

    # 1) 알약 자리마다 가장 가까운 깊은 점 하나
    _, iT = cKDTree(pts).query(np.column_stack([xs + w / 2.0, ys + h / 2.0]))
    found = first_clear(_leader_lines(win, xs, ys, pts[iT]), np.arange(xs.size))
    if found is not None:
        return found
    # 2) 깊은 점 여러 개(VQA-01): 놓은 알약·상자·지시선에 막히지 않는 알약 자리만, 제 조각까지 바깥 길이 상한 안인 것
    own_min = cv2.erode(dist_to(own), np.ones((h, w), np.uint8), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT,
                        borderValue=float(np.finfo(np.float32).max))[ys, xs]
    cand = np.flatnonzero(own_min <= cap + 2.0)
    cand = np.array([c for c in cand if _leader_rect_free((int(xs[c] + x0), int(ys[c] + y0), int(w), int(h)),
                                                          index, gap, leaders, half)], dtype=np.int64)
    if cand.size == 0:
        return None
    # 끝점: 깊은 점 전부. _LEADER_TARGETS 개보다 많으면 창 좌표가 g 의 배수인 것만(g = 2, 3, ... 개수가 그 안이 될 때까지)
    tsel = np.ones(dy.shape, bool)
    g = 1
    while np.count_nonzero(tsel) > _LEADER_TARGETS:
        g += 1
        tsel = (dy % g == 0) & (dx % g == 0)
    if not tsel.any():
        tsel[int(np.argmax(depth[dy, dx]))] = True
    targets = pts[tsel]
    forbid = _leader_forbid(win, index, gap, guard, leaders)
    ci = np.repeat(cand, targets.shape[0])
    ti = np.tile(np.arange(targets.shape[0]), cand.size)
    # 알약 가운데에서 끝점까지가 1) 의 길이 상한보다 먼 짝은 처음부터 뺍니다(S 는 알약 가장자리라 그보다 가까움).
    reach_max = cap + 2.0 * win["depth_max"] + total + 4 + math.hypot(w / 2.0, h / 2.0)
    far = np.hypot(targets[ti, 0] - (xs[ci] + w / 2.0), targets[ti, 1] - (ys[ci] + h / 2.0)) <= reach_max
    ci, ti = ci[far], ti[far]
    parts = []
    for a in range(0, ci.size, _LEADER_CHUNK):
        c_, t_ = ci[a:a + _LEADER_CHUNK], ti[a:a + _LEADER_CHUNK]
        got = _leader_lines(win, xs[c_], ys[c_], targets[t_], forbid)
        if got is not None:
            parts.append((c_[got[0]],) + got[1:])
    if not parts:
        return None
    merged = tuple(np.concatenate([p[j] for p in parts]) for j in range(6))
    return first_clear((np.arange(merged[0].size),) + merged[1:], merged[0])


def _leader_rect_free(rect, index, gap, leaders, half):
    """알약 사각형이 놓은 알약(여유 gap)과 겹치지 않고, 이미 정한 지시선에서 굵기의 절반 + gap 넘게 떨어졌는가."""
    if index.hits(rect, gap):
        return False
    box = (rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3])
    return not any(_points_rect_gap(ld["points"], rect) <= half + gap
                   for ld in _leaders_near(leaders, box, half + gap + 1))


def _draw_leader(img, leader):
    """분리 의심 '?' 알약의 지시선을 그립니다(검증 VR-03). leader = (글, 시작점, 끝점, 흰 선, 검은 선, 알약 사각형).

    DESIGN 2.4 의 어휘만 씁니다: 흰 선(OUTLINE_COLORS['normal']) + 그 양쪽 바깥의 검은 선(HALO_COLOR). 새 색은 없습니다.
    선은 알약 가운데에서 끝점(조각 안 한 점)까지 긋되, 알약 모양(덮임 0.5 이상) 밑 픽셀은 칠하지 않습니다. 그래서 알약
    가장자리에서 선이 나오고, 알약의 검정 60 % 바탕 밑으로 선이 비치지 않습니다. 끝은 둥급니다(cv2.line).
    """
    _, _, end, white, black, rect = leader
    x, y, w, h = (int(v) for v in rect[:4])
    cx, cy = x + w / 2.0, y + h / 2.0
    total = int(white) + 2 * int(black)
    pad = total + 2
    height, width = img.shape[:2]
    lx0, ly0 = max(0, int(math.floor(min(cx, end[0]))) - pad), max(0, int(math.floor(min(cy, end[1]))) - pad)
    lx1 = min(width, int(math.floor(max(cx, end[0]))) + pad + 1)
    ly1 = min(height, int(math.floor(max(cy, end[1]))) + pad + 1)
    if lx0 >= lx1 or ly0 >= ly1:
        return
    p0 = (int(math.floor(cx)) - lx0, int(math.floor(cy)) - ly0)
    p1 = (int(math.floor(end[0])) - lx0, int(math.floor(end[1])) - ly0)
    black_m = np.zeros((ly1 - ly0, lx1 - lx0), np.uint8)
    white_m = np.zeros_like(black_m)
    cv2.line(black_m, p0, p1, 1, total, cv2.LINE_8)
    cv2.line(white_m, p0, p1, 1, int(white), cv2.LINE_8)
    under = np.zeros(black_m.shape, bool)
    cover = _pill_cover(w, h) >= 0.5
    ux0, uy0 = max(x, lx0), max(y, ly0)
    ux1, uy1 = min(x + w, lx1), min(y + h, ly1)
    if ux0 < ux1 and uy0 < uy1:
        under[uy0 - ly0:uy1 - ly0, ux0 - lx0:ux1 - lx0] = cover[uy0 - y:uy1 - y, ux0 - x:ux1 - x]
    sub = img[ly0:ly1, lx0:lx1]
    sub[(black_m > 0) & ~under] = HALO_COLOR
    sub[(white_m > 0) & ~under] = OUTLINE_COLORS["normal"]


def _free_spot_anywhere(shape, size, bbox, index, gap, guard, cell):
    """영상 어디든 놓은 알약·상자와 겹치지 않는 자리 가운데 물체 경계 상자에 가장 가까운 자리 (x, y) 또는 None.

    cell px 칸 격자에 놓은 것(여유 gap 포함)과 정한 지시선(index.lines, 굵기의 절반 + gap + 1 px 둘레)이 걸친 칸을
    칠하고, 칸 경계에 맞춘 알약이 덮는 칸이 모두 빈 자리만 봅니다(보수적이라 고른 자리는 언제나 비어 있습니다).
    'overlay' 상자 밑 물체의 마지막 수단입니다.
    """
    H, W = int(shape[0]), int(shape[1])
    w, h = int(size[0]), int(size[1])
    c = max(4, int(cell))
    rows, cols = -(-H // c), -(-W // c)
    occ = np.zeros((rows + 1, cols + 1), dtype=np.int32)
    blocked = list(index.rects)
    if guard is not None:
        blocked.append(tuple(int(v) for v in guard))
    for x, y, rw, rh in blocked:
        x0, y0 = max(0, x - gap), max(0, y - gap)
        x1, y1 = min(W, x + rw + gap), min(H, y + rh + gap)
        if x0 < x1 and y0 < y1:
            occ[y0 // c:(y1 - 1) // c + 1, x0 // c:(x1 - 1) // c + 1] = 1
    for pts, half in getattr(index, "lines", ()):          # 정한 지시선(검증 VQA-02). 1 px 더 넓게 칠함
        r = half + gap + 1
        lx0 = np.clip(np.floor(pts[:, 0] - r).astype(np.int64), 0, W - 1) // c
        lx1 = np.clip(np.floor(pts[:, 0] + r).astype(np.int64), 0, W - 1) // c
        ly0 = np.clip(np.floor(pts[:, 1] - r).astype(np.int64), 0, H - 1) // c
        ly1 = np.clip(np.floor(pts[:, 1] + r).astype(np.int64), 0, H - 1) // c
        for a0, a1, b0, b1 in set(zip(lx0.tolist(), lx1.tolist(), ly0.tolist(), ly1.tolist())):
            occ[b0:b1 + 1, a0:a1 + 1] = 1
    kw, kh = -(-w // c), -(-h // c)
    if kw > cols or kh > rows:
        return None
    integ = np.zeros((rows + 2, cols + 2), dtype=np.int64)
    integ[1:, 1:] = occ.cumsum(0).cumsum(1)
    ii = np.arange(rows - kh + 1)
    jj = np.arange(cols - kw + 1)
    used = (integ[ii[:, None] + kh, jj[None, :] + kw] - integ[ii[:, None], jj[None, :] + kw]
            - integ[ii[:, None] + kh, jj[None, :]] + integ[ii[:, None], jj[None, :]])
    yy, xx = np.nonzero(used == 0)
    if yy.size == 0:
        return None
    X, Y = xx.astype(np.int64) * c, yy.astype(np.int64) * c
    inside = (X + w <= W) & (Y + h <= H)
    X, Y = X[inside], Y[inside]
    if X.size == 0:
        return None
    D = _rect_gap(X, Y, w, h, bbox)
    i = int(np.lexsort((X, Y, D))[0])
    return int(X[i]), int(Y[i])


# ---------------------------------------------------------------------------
# 물체 모양과 윤곽 띠
# ---------------------------------------------------------------------------

def _rows_per_chunk(width):
    return max(1, _ROW_CHUNK // max(1, width))


def _object_areas(labels, n):
    counts = np.zeros(n + 1, dtype=np.int64)
    step = _rows_per_chunk(labels.shape[1])
    for a in range(0, labels.shape[0], step):
        counts += np.bincount(labels[a:a + step].ravel(), minlength=n + 1)[: n + 1]
    return counts


def _object_shapes(labels):
    """물체마다 (번호, 바깥 윤곽 목록, 번호를 쓸 점 (x, y), 넓이) 를 번호 순서로 돌려줍니다."""
    n = int(labels.max()) if labels.size else 0
    if n == 0:
        return []
    slices = ndimage.find_objects(labels, max_label=n)
    shapes = []
    for k, sl in enumerate(slices, start=1):
        if sl is None:
            continue
        sy, sx = sl
        crop = labels[sl] == k
        sub = np.zeros((crop.shape[0] + 2, crop.shape[1] + 2), dtype=np.uint8)
        sub[1:-1, 1:-1] = crop
        contours, _ = cv2.findContours(sub, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE,
                                       offset=(int(sx.start) - 1, int(sy.start) - 1))
        dist = cv2.distanceTransform(sub, cv2.DIST_L2, 3)
        py, px = np.unravel_index(int(np.argmax(dist)), dist.shape)
        # 거리 최댓값 자리(물체 안에서 경계와 가장 먼 픽셀)의 중심. 오목하거나 속 빈 물체에서도 물체 안입니다.
        anchor = (int(sx.start) + int(px) - 1, int(sy.start) + int(py) - 1)
        shapes.append((k, list(contours), anchor, int(crop.sum())))
    return shapes


def _rect_points(x0, y0, x1, y1):
    """직사각형 둘레를 1 px 간격 점으로(점선 계산용)."""
    top = [(x, y0) for x in range(x0, x1 + 1)]
    right = [(x1, y) for y in range(y0 + 1, y1 + 1)]
    bottom = [(x, y1) for x in range(x1 - 1, x0 - 1, -1)]
    left = [(x0, y) for y in range(y1 - 1, y0, -1)]
    return np.array(top + right + bottom + left, dtype=np.int64)


def _dash_on(points, dash):
    """닫힌 윤곽의 점마다 점선의 흰 칸(True)인지: 윤곽을 따라 잰 길이 s 에서 floor(s / dash) 가 짝수이면 흰 칸."""
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if len(pts) < 2:
        return np.ones(len(pts), dtype=bool)
    seg = np.hypot(np.diff(pts[:, 0]), np.diff(pts[:, 1]))
    s = np.concatenate([[0.0], np.cumsum(seg)])
    return (np.floor(s / float(dash)).astype(np.int64) % 2) == 0


def _band_windows(points, img_shape, reach):
    """윤곽 점 points((N, 2) 정수 x, y)에서 reach px 안을 덮는 계산 창 목록 [(y0, y1, x0, x1)](영상 안).

    작은 물체는 창 하나(경계 상자 + reach)입니다. 큰 물체(잎 한 장이 영상을 거의 채우는 경우 등)는 _TILE 칸으로
    나눠 윤곽 근처 칸만 계산합니다(물체 안쪽 넓은 곳은 띠가 없으므로 건너뜀).
    """
    H, W = int(img_shape[0]), int(img_shape[1])
    xs, ys = points[:, 0], points[:, 1]
    x0, x1 = max(0, int(xs.min()) - reach), min(W, int(xs.max()) + reach + 1)
    y0, y1 = max(0, int(ys.min()) - reach), min(H, int(ys.max()) + reach + 1)
    if x0 >= x1 or y0 >= y1:
        return []
    if (x1 - x0) * (y1 - y0) <= _TILE * _TILE:
        return [(y0, y1, x0, x1)]
    keys = set()
    for dx in (-reach, reach):
        for dy in (-reach, reach):
            tx = np.clip((xs + dx - x0) // _TILE, 0, (x1 - x0 - 1) // _TILE)
            ty = np.clip((ys + dy - y0) // _TILE, 0, (y1 - y0 - 1) // _TILE)
            keys.update(zip(ty.tolist(), tx.tolist()))
    windows = []
    for ty, tx in sorted(keys):
        wy0, wx0 = y0 + ty * _TILE, x0 + tx * _TILE
        windows.append((wy0, min(y1, wy0 + _TILE), wx0, min(x1, wx0 + _TILE)))
    return windows


def _outline_bands(contours, img_shape, w_in, w_out, black, dash=None, inner_black=0):
    """닫힌 윤곽(들)을 따라 흰 띠와 검은 띠를 픽셀 단위로 정확히 만듭니다.

    contours : cv2 윤곽 목록(물체의 바깥 윤곽. 안의 구멍은 메운 것으로 봅니다).
    흰 띠     : 윤곽 안쪽 w_in px(경계 픽셀부터) + 바깥쪽 w_out px. 거리는 유클리드(cv2 5×5 거리 변환)입니다.
    전체 띠   : 흰 띠의 바깥쪽(물체 밖)으로 black px 를 더한 것. 이 띠를 먼저 검게, 그 위에 흰 띠를 칠하면
               '흰 선 + 바깥 검은 선'(DESIGN 2.4)이 됩니다. 물체 안쪽에는 검은 선이 없습니다.
    inner_black : 안쪽(물체 안)에도 검은 선을 둘 때의 굵기(px). 기본 0(DESIGN 2.4). 예전 그림('흰 선 + 양쪽 검은
               선')을 다시 만들 때만 black 과 같은 값을 줍니다.
    dash     : 주면 흰 띠를 윤곽을 따라 dash px 마다 끊습니다(가장 가까운 윤곽 점의 흰·검 칸을 따름).

    cv2 의 굵은 선은 언제나 홀수 굵기(굵기 2 → 3 px)라 '흰 2 : 검 1' 을 정확히 그릴 수 없어 이렇게 만듭니다.
    돌려주는 값: [(y0, y1, x0, x1, 전체 띠 bool, 흰 띠 bool)] 창마다(영상 안 좌표).
    """
    cs = [np.asarray(c, dtype=np.int32).reshape(-1, 1, 2) for c in contours if len(c)]
    if not cs:
        return []
    pts = np.concatenate([c.reshape(-1, 2) for c in cs]).astype(np.int64)
    reach = max(w_in + inner_black, w_out + black) + 2
    windows = _band_windows(pts, img_shape, reach)
    on = None
    if dash:
        on = np.concatenate([_dash_on(c.reshape(-1, 2), dash) for c in cs])
    out = []
    lim_in, lim_out = w_in + _EPS, w_out + _EPS
    full_in, full_out = w_in + inner_black + _EPS, w_out + black + _EPS
    for y0, y1, x0, x1 in windows:
        ey0, ex0 = y0 - reach, x0 - reach          # 계산 창(띠가 정확하도록 reach 만큼 넓힘. 영상 밖은 0)
        hh, ww = (y1 - y0) + 2 * reach, (x1 - x0) + 2 * reach
        m = np.zeros((hh, ww), dtype=np.uint8)
        cv2.drawContours(m, cs, -1, 1, cv2.FILLED, offset=(-ex0, -ey0))
        inner = (slice(reach, reach + y1 - y0), slice(reach, reach + x1 - x0))
        inside = m[inner].astype(bool)
        d_in = cv2.distanceTransform(m, cv2.DIST_L2, 5)[inner]
        d_out = cv2.distanceTransform(1 - m, cv2.DIST_L2, 5)[inner]
        full = np.where(inside, d_in <= full_in, d_out <= full_out)
        if not full.any():
            continue
        white = np.where(inside, d_in <= lim_in, d_out <= lim_out)
        if on is not None and white.any():
            px, py = pts[:, 0] - ex0, pts[:, 1] - ey0
            keep = (px >= 0) & (px < ww) & (py >= 0) & (py < hh)
            src = np.ones((hh, ww), dtype=np.uint8)
            src[py[keep], px[keep]] = 0
            _, lab = cv2.distanceTransformWithLabels(src, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
            lut = np.zeros(int(lab.max()) + 1, dtype=bool)
            lut[lab[py[keep], px[keep]]] = on[keep]
            white &= lut[lab[inner]]
        out.append((y0, y1, x0, x1, full, white))
    return out


def _paint_bands(img, bands, which, color):
    """_outline_bands 의 띠(which = 4 전체, 5 흰 칸)를 단색으로 칠합니다."""
    for band in bands:
        y0, y1, x0, x1 = band[:4]
        mask = band[which]
        if mask.any():
            img[y0:y1, x0:x1][mask] = color


def _white_points(bands):
    """흰 칸만 좌표로 줄여 둡니다(검은 띠를 모두 칠한 뒤 흰 칸을 칠할 때까지 메모리를 적게 쓰려고)."""
    out = []
    for y0, _, x0, _, _, white in bands:
        ys, xs = np.nonzero(white)
        if ys.size:
            out.append((ys.astype(np.int32) + y0, xs.astype(np.int32) + x0))
    return out


def _paint_points(img, points, color):
    """_white_points 의 좌표를 단색으로 칠합니다."""
    for ys, xs in points:
        img[ys, xs] = color


# ---------------------------------------------------------------------------
# 계측 선(SG 길이·폭 선. draw_qa 의 measure_lines, SG 4단계)
# ---------------------------------------------------------------------------

def _measure_line_widths(outline_white):
    """계측 선의 (흰 선 굵기, 한쪽 검은 선 굵기) px. outline_white 는 그 물체 윤곽의 흰 선 굵기(px, 2 이상)입니다.

    흰 선 = 2 × floor(윤곽 흰 선 / 4) + 1. 홀수라 픽셀 중심을 지나는 선의 양쪽에 같은 굵기로 놓이고, 윤곽 흰 선보다
    언제나 가늡니다(윤곽 흰 2·3 px → 1, 4~7 → 3, 8~11 → 5, 18 → 9). 검은 선(흰 선 양쪽에 각각) = max(1, floor(흰 / 2)).
    전체 굵기(흰 + 검 × 2)도 윤곽의 흰 선 + 바깥 검은 선보다 굵지 않습니다(윤곽 흰 2 px 일 때만 3 px 로 같음).
    """
    ow = max(2, int(outline_white))
    white = 2 * (ow // 4) + 1
    return white, max(1, white // 2)


def _check_point(value, where):
    """계측 선의 점 하나를 (x, y) 실수 튜플로 확인합니다. 유한한 실수 두 개가 아니면 ValueError."""
    try:
        pair = tuple(value)
    except TypeError:
        pair = ()
    if len(pair) != 2 or any(isinstance(v, bool) or not isinstance(v, _numbers.Real) or not math.isfinite(float(v))
                             for v in pair):
        raise ValueError("measure_lines 의 점은 유한한 실수 두 개 (x, y) 여야 합니다(%s). 받은 값: %r" % (where, value))
    return float(pair[0]), float(pair[1])


def _check_measure_lines(measure_lines, present):
    """measure_lines 를 확인해 [(번호, (x0, y0), (x1, y1))] 로 바꿉니다(번호 순서, 같은 번호 안에서는 받은 순서).

    measure_lines : None 또는 {물체 번호: [선분, ...]}. 선분은 ((x0, y0), (x1, y1)) 이고 좌표는 OpenCV 방식(정수 = 픽셀
                    중심, plantimg.sg 의 SG_draw 'L'·'W' 그대로)입니다. 번호는 라벨 영상에 있는 물체여야 합니다
                    (present). 길이가 0 인 선분(두 점이 같음)은 점 하나로 그립니다.
    """
    if measure_lines is None:
        return []
    if not isinstance(measure_lines, dict):
        raise ValueError("measure_lines 는 None 이나 {물체 번호: [((x0, y0), (x1, y1)), ...]} dict 여야 합니다. "
                         "받은 것: %s" % (type(measure_lines).__name__,))
    out = []
    for k, segs in measure_lines.items():
        if isinstance(k, bool) or not isinstance(k, _numbers.Integral) or int(k) < 1:
            raise ValueError("measure_lines 의 열쇠는 1 이상의 물체 번호(정수)여야 합니다. 받은 값: %r" % (k,))
        if int(k) not in present:
            raise ValueError("measure_lines 의 물체 번호 %d 는 라벨 영상에 없습니다. 그리는 라벨 영상에 있는 물체의 "
                             "선만 넣어 주십시오(뺀 물체는 넣지 않습니다)." % int(k))
        if isinstance(segs, (str, bytes)) or not isinstance(segs, (list, tuple)):
            raise ValueError("measure_lines[%d] 는 선분 목록이어야 합니다. 받은 것: %r" % (int(k), segs))
        for j, seg in enumerate(segs):
            where = "물체 %d 의 %d 번째 선분" % (int(k), j + 1)
            try:
                ends = tuple(seg)
            except TypeError:
                ends = ()
            if len(ends) != 2:
                raise ValueError("measure_lines 의 선분은 두 점 ((x0, y0), (x1, y1)) 이어야 합니다(%s). 받은 값: %r"
                                 % (where, seg))
            out.append((int(k), _check_point(ends[0], where), _check_point(ends[1], where)))
    out.sort(key=lambda item: item[0])
    return out


def _capsule_mask(p0, p1, radius, x0, y0, x1, y1):
    """창 [y0, y1) × [x0, x1) 의 픽셀 가운데 중심(x = 열, y = 행)에서 선분 p0-p1 까지 거리가 radius 이하인 것(bool).

    좌표는 OpenCV 방식(정수 = 픽셀 중심)입니다. 선분 끝은 둥급니다(끝점에서의 거리). 부동소수 오차로 경계의 픽셀이
    빠지지 않게 1e-9 를 더해 견줍니다.
    """
    yy, xx = np.mgrid[y0:y1, x0:x1]
    xx = xx.astype(np.float64) - p0[0]
    yy = yy.astype(np.float64) - p0[1]
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    l2 = dx * dx + dy * dy
    if l2 > 0.0:
        t = np.clip((xx * dx + yy * dy) / l2, 0.0, 1.0)
        xx -= t * dx
        yy -= t * dy
    return xx * xx + yy * yy <= radius * radius + 1e-9


# 계측 선을 칠할 때 선분을 이 길이(px) 이하의 토막으로 나눠, 토막마다 그 둘레의 작은 창에서만 거리를 계산합니다.
# 선분 전체의 외접 사각형으로 계산하면 사진을 비스듬히 가로지르는 긴 선 하나에 메모리와 시간이 사진 넓이만큼
# 듭니다(4960×7016 에서 선 하나에 +1138 MB·6.8 초. SG 재수정 Q-01, 2026-12-10). 토막으로 나누면 창 하나가
# (토막 길이 + 선 굵기 + 여유)² 픽셀을 넘지 않아 메모리가 선 길이·굵기에만 비례합니다.
_MEASURE_LINE_STEP = 256


def _paint_capsule(img, p0, p1, radius, color, x0, y0, x1, y1):
    """창 [y0, y1) × [x0, x1) 안에서 선분 p0-p1 까지 거리가 radius 이하인 픽셀(_capsule_mask)을 color 로 칠합니다.

    선분을 _MEASURE_LINE_STEP px 이하의 토막으로 나누고, 토막마다 '토막의 외접 사각형 + radius + 1 px 여유'를 큰 창
    안으로 자른 작은 창에서 _capsule_mask 를 부릅니다. 거리는 언제나 토막이 아니라 선분 전체(p0, p1)까지로 재므로
    픽셀마다 같은 식·같은 부동소수 계산이고, 칠하는 픽셀은 큰 창 하나로 계산할 때와 같습니다(창이 겹친 곳은 같은
    색을 두 번 칠할 뿐입니다). 선분 위의 가장 가까운 점은 어느 한 토막 위에 있으므로 칠할 픽셀은 모두 어느 한 작은
    창 안에 있습니다.
    """
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    n = max(1, int(math.ceil(math.hypot(dx, dy) / _MEASURE_LINE_STEP)))
    for i in range(n):
        ta, tb = i / n, (i + 1) / n
        ax, ay = p0[0] + ta * dx, p0[1] + ta * dy
        bx, by = (p1[0], p1[1]) if i == n - 1 else (p0[0] + tb * dx, p0[1] + tb * dy)
        wx0 = max(x0, int(math.floor(min(ax, bx) - radius)) - 1)
        wy0 = max(y0, int(math.floor(min(ay, by) - radius)) - 1)
        wx1 = min(x1, int(math.floor(max(ax, bx) + radius)) + 2)
        wy1 = min(y1, int(math.floor(max(ay, by) + radius)) + 2)
        if wx0 >= wx1 or wy0 >= wy1:
            continue
        img[wy0:wy1, wx0:wx1][_capsule_mask(p0, p1, radius, wx0, wy0, wx1, wy1)] = color


def _check_part_masks(part_masks, present):
    """part_masks 를 확인해 [(번호, r0, c0, bool 마스크)] 로 바꿉니다(번호 순서, 같은 번호 안에서는 받은 순서).
    빈 마스크는 건너뜁니다. 꼴이 틀리거나 labels 에 없는 번호이면 ValueError."""
    if not isinstance(part_masks, dict):
        raise ValueError("part_masks 는 None 이나 {물체 번호: [(r0, c0, 마스크), ...]} dict 여야 합니다. 받은 것: %s"
                         % (type(part_masks).__name__,))
    out = []
    for k in sorted(part_masks, key=lambda v: int(v) if isinstance(v, (int, np.integer)) else -1):
        if isinstance(k, bool) or not isinstance(k, (int, np.integer)) or int(k) < 1:
            raise ValueError("part_masks 의 열쇠는 1 이상의 물체 번호(정수)여야 합니다. 받은 값: %r" % (k,))
        if int(k) not in present:
            raise ValueError("part_masks 의 물체 번호 %d 는 라벨 영상에 없습니다." % int(k))
        for item in part_masks[k]:
            try:
                r0, c0, m = item
            except (TypeError, ValueError):
                raise ValueError("part_masks[%d] 의 원소는 (r0, c0, 마스크) 여야 합니다. 받은 값: %r" % (int(k), item))
            m = np.asarray(m)
            if m.ndim != 2 or isinstance(r0, bool) or isinstance(c0, bool) \
                    or not isinstance(r0, (int, np.integer)) or not isinstance(c0, (int, np.integer)):
                raise ValueError("part_masks[%d] 의 원소는 (정수 r0, 정수 c0, 2차원 마스크) 여야 합니다." % int(k))
            m = m.astype(bool, copy=False)
            if m.any():
                out.append((int(k), int(r0), int(c0), m))
    return out


def _draw_measure_lines(img, lines):
    """계측 선을 그립니다. lines = [(번호, p0, p1, 흰 선, 검은 선)].

    모든 선의 검은 띠를 먼저 칠하고 그다음 흰 선을 칠합니다. 그래서 길이 선과 폭 선이 만나는 곳에서 검은 띠가 다른
    선의 흰 선을 끊지 않습니다(윤곽과 같은 방식). 선분마다 그 둘레의 작은 창에서만, 그것도 토막으로 나눠 계산합니다
    (_paint_capsule. 큰 영상에서 긴 대각선이어도 메모리가 선 길이·굵기에만 비례).
    """
    height, width = img.shape[:2]
    plans = []
    for _, p0, p1, white, black in lines:
        r_white = white / 2.0
        r_full = r_white + black
        x0 = max(0, int(math.floor(min(p0[0], p1[0]) - r_full)))
        y0 = max(0, int(math.floor(min(p0[1], p1[1]) - r_full)))
        x1 = min(width, int(math.floor(max(p0[0], p1[0]) + r_full)) + 1)
        y1 = min(height, int(math.floor(max(p0[1], p1[1]) + r_full)) + 1)
        if x0 >= x1 or y0 >= y1:
            continue
        plans.append((p0, p1, r_white, r_full, x0, y0, x1, y1))
    for p0, p1, _, r_full, x0, y0, x1, y1 in plans:
        _paint_capsule(img, p0, p1, r_full, MEASURE_HALO_COLOR, x0, y0, x1, y1)
    for p0, p1, r_white, _, x0, y0, x1, y1 in plans:
        _paint_capsule(img, p0, p1, r_white, MEASURE_LINE_COLOR, x0, y0, x1, y1)


# ---------------------------------------------------------------------------
# 색 범주 지도
# ---------------------------------------------------------------------------

def _category_means(img, cat, indices):
    """범주 번호 indices 마다 그 범주에 든 픽셀의 원본 평균색(R, G, B 정수, 반올림). 픽셀이 없으면 넣지 않습니다.

    합은 정수로 셉니다(줄 묶음마다 cv2.mean × 픽셀 수를 반올림. 8비트 합이라 정확합니다).
    """
    sums = {i: np.zeros(3, dtype=np.float64) for i in indices}
    counts = {i: 0 for i in indices}
    step = _rows_per_chunk(cat.shape[1])
    for a in range(0, cat.shape[0], step):
        c = cat[a:a + step]
        part = np.ascontiguousarray(img[a:a + step])
        for i in indices:
            mask = np.equal(c, i).view(np.uint8)
            k = int(cv2.countNonZero(mask))
            if k:
                mean = cv2.mean(part, mask=mask)
                sums[i] += np.rint(np.asarray(mean[:3], dtype=np.float64) * k)
                counts[i] += k
    out = {}
    for i in indices:
        if counts[i]:
            out[i] = tuple(int(math.floor(s / counts[i] + 0.5)) for s in sums[i])
    return out


def _category_legend(img, cat, names, colors, background, alpha):
    """칠할 범주와 그 색을 정합니다(칠하지는 않음). 돌려주는 값: [(범주 번호, 이름, (R, G, B))] 번호 순.

    범주 색: category_colors 에 있으면 그 색(스포이트로 찍은 표본색), 없으면 그 범주에 든 원본 픽셀의 평균색
    (새 색을 만들지 않음). 배경 범주, 픽셀도 색도 없는 범주는 넣지 않습니다. alpha = 0 이면 빈 목록입니다.
    평균색은 img(아직 칠하지 않은 원본 복사본)에서 셉니다.
    """
    n = len(names)
    if cat.size and int(cat.max()) >= n:
        raise ValueError("category_labels 의 값(최대 %d)이 범주 수(%d)를 벗어납니다." % (int(cat.max()), n))
    bg = {background} if isinstance(background, str) else set(background or ())
    given = {}
    for i, name in enumerate(names):
        if name not in bg and colors is not None and name in colors:
            given[i] = _check_color(colors[name], "범주 '%s'" % (name,))
    if alpha <= 0.0:
        return []
    need = [i for i, name in enumerate(names) if name not in bg and i not in given]
    means = _category_means(img, cat, need) if need else {}
    legend = []
    for i, name in enumerate(names):
        if name in bg:
            continue
        c = given.get(i, means.get(i))
        if c is None:
            continue
        legend.append((i, name, c))
    return legend


def _overlay_categories(out, cat, names, colors, background, alpha):
    """배경이 아닌 범주 픽셀을 범주 색으로 칠합니다(out 을 고침). 돌려주는 값: 안내 상자에 쓸 [(이름, 색)].

    범주 색은 _category_legend 가 정합니다. 새 값 = round(원래 값 × (1 - alpha) + 범주 색 × alpha).
    alpha = 1 이면 범주 색 그대로(분류 지도). alpha = 0 이면 아무것도 칠하지 않고 안내 상자에도 넣지 않습니다.
    draw_qa 는 이름을 안내 상자에 쓴 범주만 칠하려고 _category_legend 와 _paint_categories 를 따로 부릅니다.
    """
    legend = _category_legend(out, cat, names, colors, background, alpha)
    _paint_categories(out, cat, {i: c for i, _, c in legend}, len(names), alpha)
    return [(name, c) for _, name, c in legend]


def _paint_categories(out, cat, col, n, alpha):
    """범주 번호 → 색 col 의 범주 픽셀을 칠합니다(out 을 고침). n = 범주 수(category_names 의 길이)."""
    if not col or alpha <= 0.0:
        return
    size = max(n, 1)
    paint = np.zeros(size, dtype=bool)
    lut = np.zeros((size, 3), dtype=np.uint8)
    for i, c in col.items():
        paint[i] = True
        lut[i] = c
    blend = None
    if alpha < 1.0:
        values = np.arange(256, dtype=np.float64)
        blend = np.zeros((size, 3, 256), dtype=np.uint8)
        for i, c in col.items():
            for ch in range(3):
                blend[i, ch] = np.clip(np.rint(values * (1.0 - alpha) + c[ch] * alpha), 0, 255).astype(np.uint8)
    small = size <= 256                         # 범주 번호가 8비트에 들면 cv2 표(LUT)로 빠르게 칠합니다
    if small:
        paint8 = np.zeros(256, dtype=np.uint8)
        paint8[:size] = paint * 255
        luts8 = [np.zeros(256, dtype=np.uint8) for _ in range(3)]
        for ch in range(3):
            luts8[ch][:size] = lut[:, ch]
    step = _rows_per_chunk(out.shape[1])
    for a in range(0, out.shape[0], step):
        c = cat[a:a + step]
        part = out[a:a + step]
        if blend is None and small:
            c8 = c if c.dtype == np.uint8 else c.astype(np.uint8)
            mask = cv2.LUT(c8, paint8)
            if not cv2.countNonZero(mask):
                continue
            colour = cv2.merge([cv2.LUT(c8, luts8[ch]) for ch in range(3)])
            cv2.copyTo(colour, mask, part)
            continue
        sel = paint[c]
        if not sel.any():
            continue
        if blend is None:
            np.copyto(part, lut[c], where=sel[..., None])
        else:
            cs = c[sel]
            vals = part[sel]
            for ch in range(3):
                vals[:, ch] = blend[cs, ch, vals[:, ch]]
            part[sel] = vals


# ---------------------------------------------------------------------------
# 왼쪽 위 안내 상자(주의 줄 + 범주 이름)
# ---------------------------------------------------------------------------

def _glue_symbol_words(text):
    """text 를 빈칸으로 나눈 낱말 목록. 글자·숫자가 없는 기호만의 낱말('?)', '!)', ')' 등)은 앞 낱말에 빈칸과 함께
    붙여 한 낱말로 둡니다. '(번호 옆 ?)' 를 줄 바꿀 때 '?)' 만 다음 줄에 떨어지지 않게 합니다(3차 확인 지적 R3C-01).
    """
    words = []
    for word in text.split():
        if words and not any(ch.isalnum() for ch in word):
            words[-1] = words[-1] + " " + word
        else:
            words.append(word)
    return words


def _wrap_banner_line(text, fits):
    """text 를 fits(조각) 가 참인 조각들로 나눕니다. 단어 사이에서 나누고, 한 단어가 너무 길면 글자 사이에서.

    기호만의 낱말은 앞 낱말과 한 덩어리로 다룹니다(_glue_symbol_words).
    """
    if fits(text):
        return [text]
    pieces = []
    current = ""
    for word in _glue_symbol_words(text):
        candidate = word if not current else current + " " + word
        if fits(candidate):
            current = candidate
            continue
        if current:
            pieces.append(current)
            current = ""
        if fits(word):
            current = word
            continue
        for ch in word:                      # 한 단어가 한 줄보다 길 때: 글자 사이에서 나눕니다
            if current and not fits(current + ch):
                pieces.append(current)
                current = ""
            current += ch
    if current:
        pieces.append(current)
    return pieces or [text]


def _shorten_to_fit(text, fits):
    """text 가 fits 에 맞지 않으면 끝을 줄이고 '…' 를 붙입니다(최소 한 글자 + '…')."""
    if fits(text):
        return text
    cut = text
    while len(cut) > 1:
        cut = cut[:-1]
        if fits(cut.rstrip() + "…"):
            return cut.rstrip() + "…"
    return cut + "…"


def _notice_metrics(font_px, tight=False):
    """안내 상자의 글자 크기(px)에 따른 여백·줄 간격 등(모두 px 정수).

    tight=True 는 꼭 쓸 줄(첫 주의·접은 줄)이 보통 여백으로는 영상에 들지 않는 아주 작은 영상용입니다: 영상
    가장자리·상자 안 여백을 2 px, 줄 간격을 글줄 높이(ascent + descent), 묶음 사이를 0 으로 줄입니다.
    """
    f = int(font_px)
    ascent, descent = _font(f, 400).getmetrics()
    if tight:
        pitch = max(f + 2, ascent + descent)
        return {
            "font_px": f,
            "text_height": float(f),
            "margin": 2,
            "pad_x": max(2, _round(0.3 * f)),
            "pad_y": 2,
            "pitch": pitch,
            "gap": max(3, _round(0.4 * f)),
            "section_gap": 0,
            "radius": max(2, _round(0.3 * f)),
            "label_w": _text_width(NOTICE_LABEL, f, 600),
            "swatch": max(7, _round(0.8 * f)),
            "swatch_border": max(1, _round(f / 14.0)),
            "pen_dy": (pitch - (ascent + descent)) // 2,
            "tight": True,
        }
    pitch = max(f + 2, _round(1.45 * f))
    return {
        "font_px": f,
        "text_height": float(f),
        "margin": max(4, _round(0.4 * f)),           # 영상 가장자리와 상자 사이
        "pad_x": max(4, _round(0.6 * f)),            # 상자 안 좌우 여백
        "pad_y": max(3, _round(0.4 * f)),            # 상자 안 위아래 여백
        "pitch": pitch,                              # 줄 간격
        "gap": max(3, _round(0.5 * f)),              # '주의' 라벨·표본색 네모와 글 사이
        "section_gap": max(2, _round(0.3 * f)),      # 주의 줄 묶음과 범주 이름 묶음 사이
        "radius": max(2, _round(0.6 * f)),           # 상자 모서리 반지름
        "label_w": _text_width(NOTICE_LABEL, f, 600),
        "swatch": max(7, _round(0.8 * f)),           # 표본색 네모(테두리 포함) 한 변
        "swatch_border": max(1, _round(f / 14.0)),   # 네모의 검은 테두리, 그 안 흰 테두리 굵기
        "pen_dy": (pitch - (ascent + descent)) // 2,  # 줄 위끝에서 글 원점까지
    }


def _fold_cautions(entries, cap, fits):
    """줄 나눔을 마친 주의 줄들을 cap 줄(1 이상) 안으로 접습니다.

    entries : 주의마다 [줄 조각, ...]. 돌려주는 값: ([(조각, 'label' | 'cont' | 'fold')], 쓰지 못한 주의 수).
    - 다 들어가면 모두 씁니다.
    - 넘치면 첫 주의는 언제나 남기고(조각이 cap - 1 줄보다 많으면 cap - 1 줄로 줄이고 끝에 '…'), 그 뒤로 통째로
      들어가는 주의만 차례로 쓴 다음 마지막 줄에 '외 N건' 을 씁니다(주의가 하나뿐이면 cap 줄로 줄임).
    - cap 이 1 이면(아주 작은 영상) 첫 주의의 첫 줄만 씁니다('외 N건' 을 쓸 자리가 없음. N 은 돌려주는 값에 있음).
    """
    cap = max(1, int(cap))
    rows = []

    def add(pieces):
        for j, piece in enumerate(pieces):
            rows.append((piece, "label" if j == 0 else "cont"))

    def cut(pieces, n):
        if len(pieces) <= n:
            return pieces
        last = pieces[n - 1]
        while len(last) > 1 and not fits(last.rstrip() + "…"):
            last = last[:-1]
        return pieces[:n - 1] + [last.rstrip() + "…"]

    total = sum(len(e) for e in entries)
    if total <= cap:
        for e in entries:
            add(e)
        return rows, 0
    if len(entries) == 1:
        add(cut(entries[0], cap))
        return rows, 0
    if cap == 1:
        add(cut(entries[0], 1))
        return rows, len(entries) - 1
    first = cut(entries[0], cap - 1)
    add(first)
    used = len(first)
    k = 1
    while k < len(entries) and used + len(entries[k]) <= cap - 1:
        add(entries[k])
        used += len(entries[k])
        k += 1
    hidden = len(entries) - k
    rows.append((NOTICE_FOLD % hidden, "fold"))
    return rows, hidden


def _notice_layout(shape, cautions, categories=()):
    """안내 상자를 어떤 크기로 어디에 쓸지 정합니다(그리지는 않음).

    cautions   : 주의 줄(이유 글) 목록. 줄마다 앞에 '주의' 라벨이 붙습니다.
    categories : [(범주 이름, (R, G, B))]. 줄마다 '표본색 네모 + 이름'.

    규칙
        0) 글꼴(Pretendard)에 없는 글자는 MISSING_GLYPH('?')로 바꿔 씁니다(빈 네모 대신).
        1) 기본 글자 크기 f0 = qa_style(shape, None) 의 font_px(영상 긴 변 / 40 을 [10, 긴 변 / 25] 로, 11 px 이상).
        2) 주의 줄(라벨 포함)이나 범주 줄이 (영상 너비 - 양쪽 여백)를 넘거나, min(주의 수, BANNER_MAX_LINES) 줄과
           범주 줄을 합친 상자(위 여백 포함)가 영상 높이 × BANNER_TARGET_HEIGHT_FRACTION 을 넘으면 글자를 5 %
           씩(적어도 1 px) 줄입니다. 하한은 max(11 px, f0 × BANNER_MIN_SCALE)(f0 가 그보다 작으면 f0)입니다.
        3) 그 크기에서도 너비를 넘는 주의 줄은 _wrap_banner_line 으로 나눕니다(이어지는 줄은 라벨 없이 들여 씀).
           너비를 넘는 범주 이름은 끝을 '…' 로 줄입니다.
        4) 꼭 쓰는 줄: 첫 주의 한 줄(주의가 둘 이상이면 '외 N건' 줄까지)과, 쓰지 못한 범주가 있을 때의 CATEGORY_FOLD
           ('외 N개 범주는 칠하지 않았습니다'. 너비를 넘으면 단어 사이에서 여러 줄로 나눔). 숨긴 주의·범주가
           있는데 접은 줄이 없는 일은 없습니다(검증 NEW-3).
        5) 줄 수 b 는 영상 높이 × BANNER_MAX_HEIGHT_FRACTION 에 들어가는 줄 수(한 줄도 안 들면 1)부터 시작합니다.
           - 꼭 쓰는 주의 줄 + 범주 수 ≤ b 이면 범주 줄을 모두 쓰고, 주의 줄은 min(BANNER_MAX_LINES, b - 범주 수)
             줄 안으로 _fold_cautions 로 접습니다('외 N건').
           - 아니면 주의 줄은 꼭 쓰는 줄만 쓰고, 남은 줄 수 안에서 범주 이름을 앞에서부터 들어가는 만큼 쓰고
             마지막에 CATEGORY_FOLD 를 씁니다. 이름을 쓰지 못한 범주는 칠하지 않습니다(draw_qa 가
             'shown_categories' 만 칠함).
           꼭 쓰는 줄이 b 줄에 들지 않으면 b 를 한 줄씩 늘립니다(영상 높이 안까지). 그래서 아주 작은 영상에서는
           상자가 높이 비율을 넘을 수 있지만, 그것은 꼭 쓰는 줄 때문일 때뿐입니다.
        6) 그래도 영상에 들지 않으면 여백을 줄인 촘촘한 상자(_notice_metrics(tight=True))로 다시 짭니다. 그래도 줄이
           너비에 들지 않거나 상자가 영상 밖으로 나가면 상자를 그리지 않습니다(box = None, 'drawn' = False, 모든
           주의·범주가 숨김). 글자가 영상 밖으로 나가 잘리는 일은 없습니다.

    돌려주는 값: {'rows': [줄 dict], 'box': (x0, y0, x1, y1) 또는 None, 'lines': [(주의 글, x, 글 원점 y)],
                 'hidden': 쓰지 못한 주의 수, 'hidden_categories': 이름을 쓰지 못한(칠하지 않을) 범주 수,
                 'shown_categories': 이름을 쓴 범주의 순번 목록(categories 안의 자리),
                 'drawn': 쓸 것이 있을 때 상자를 그리는가(쓸 것이 없으면 True), 'tight': 촘촘한 상자인가,
                 그리고 _notice_metrics 값}.
    줄 dict: {'kind': 'label'|'cont'|'fold'|'category'|'category_fold', 'top', 'pen_y', 'text', 'text_x',
              'label_x'(주의 첫 줄만), 'swatch'((x, y, 한 변), 범주 줄만), 'color'(범주 줄만),
              'category_index'(범주 줄만)}.
    """
    height, width = int(shape[0]), int(shape[1])
    cautions = [_drawable(t, 400) for t in cautions]
    cats = [(_drawable(str(name), 400), c) for name, c in categories]
    h0 = qa_style((height, width), None, None)["text_height"]
    f0 = max(MIN_FONT_PX, _round(h0))
    f_min = min(f0, max(MIN_FONT_PX, _round(h0 * BANNER_MIN_SCALE)))
    n_c = min(len(cautions), BANNER_MAX_LINES)
    n_k = len(cats)

    def box_height(m, rows_c, rows_k):
        gap = m["section_gap"] if rows_c and rows_k else 0
        return 2 * m["pad_y"] + (rows_c + rows_k) * m["pitch"] + gap

    def fits(m):
        f = m["font_px"]
        avail = width - 2 * m["margin"] - 2 * m["pad_x"]
        if any(m["label_w"] + m["gap"] + _text_width(t, f, 400) > avail for t in cautions):
            return False
        if any(m["swatch"] + m["gap"] + _text_width(name, f, 400) > avail for name, _ in cats):
            return False
        return m["margin"] + box_height(m, n_c, n_k) <= height * BANNER_TARGET_HEIGHT_FRACTION

    f = f0
    m = _notice_metrics(f)
    while f > f_min and not fits(m):
        f = max(f_min, min(f - 1, int(f * 0.95)))
        m = _notice_metrics(f)

    plan = None
    if cautions or cats:
        plan = _notice_rows(height, width, m, cautions, cats)
        if plan is None:
            m = _notice_metrics(f, tight=True)
            plan = _notice_rows(height, width, m, cautions, cats)
    out = dict(m)
    out.setdefault("tight", False)
    if plan is None:
        rows, box = [], None
        hidden, hidden_k = len(cautions), n_k
    else:
        rows, box, hidden, hidden_k = plan
    out["rows"] = rows
    out["box"] = box
    out["lines"] = [(r["text"], r["text_x"], r["pen_y"]) for r in rows if r["kind"] in ("label", "cont", "fold")]
    out["hidden"] = hidden
    out["hidden_categories"] = hidden_k
    out["shown_categories"] = [r["category_index"] for r in rows if r["kind"] == "category"]
    out["drawn"] = box is not None or not (cautions or cats)
    return out


def _notice_rows(height, width, m, cautions, cats):
    """_notice_layout 의 4)~6): 여백 m 으로 줄을 고르고 자리를 정합니다. 영상에 들지 않으면 None.

    돌려주는 값: (줄 dict 목록, 상자 (x0, y0, x1, y1), 쓰지 못한 주의 수, 쓰지 못한 범주 수).
    """
    f = m["font_px"]
    avail = width - 2 * m["margin"] - 2 * m["pad_x"]
    avail_text = avail - m["label_w"] - m["gap"]
    avail_name = avail - m["swatch"] - m["gap"]
    if (cautions and avail_text <= 0) or (cats and avail_name <= 0):
        return None

    def fits_text(t):
        return _text_width(t, f, 400) <= avail_text

    def fits_name(t):
        return _text_width(t, f, 400) <= avail_name

    entries = [_wrap_banner_line(t, fits_text) for t in cautions]
    names = [(_shorten_to_fit(name, fits_name), c) for name, c in cats]
    n_k = len(cats)
    sgap = m["section_gap"] if cautions and cats else 0

    def rows_within(limit_h):
        return int((limit_h - m["margin"] - 2 * m["pad_y"] - sgap) // m["pitch"])

    c_min = 0 if not entries else (1 if len(entries) == 1 else 2)

    def fold_k(n):
        pieces = _wrap_banner_line(CATEGORY_FOLD % n, fits_name)
        return pieces if all(fits_name(p) for p in pieces) else None

    def allocate(b):
        if b < max(1, c_min):
            return None
        caution_rows, hidden = [], 0
        if c_min + n_k <= b:
            if entries:
                caution_rows, hidden = _fold_cautions(entries, min(BANNER_MAX_LINES, b - n_k), fits_text)
            cat_rows = [(t, c, j) for j, (t, c) in enumerate(names)]
            hidden_k = 0
        else:
            if entries:
                caution_rows, hidden = _fold_cautions(entries, c_min, fits_text)
            left = b - len(caution_rows)
            choice = None
            for s in range(min(n_k - 1, left), -1, -1):
                pieces = fold_k(n_k - s)
                if pieces is not None and s + len(pieces) <= left:
                    choice = (s, pieces)
                    break
            if choice is None:
                return None
            s, pieces = choice
            cat_rows = [(t, c, j) for j, (t, c) in enumerate(names[:s])] + [(p, None, None) for p in pieces]
            hidden_k = n_k - s
        if any(not fits_text(t) for t, kind in caution_rows if kind == "fold"):
            return None
        return caution_rows, hidden, cat_rows, hidden_k

    b0 = max(1, rows_within(height * BANNER_MAX_HEIGHT_FRACTION))
    plan = None
    for b in range(b0, max(b0, rows_within(height)) + 1):
        plan = allocate(b)
        if plan is not None:
            break
    if plan is None:
        return None
    caution_rows, hidden, cat_rows, hidden_k = plan

    bx0 = by0 = m["margin"]
    x_label = bx0 + m["pad_x"]
    x_text = x_label + m["label_w"] + m["gap"]
    x_name = x_label + m["swatch"] + m["gap"]
    rows = []
    y = by0 + m["pad_y"]
    right = 0
    for text, kind in caution_rows:
        row = {"kind": kind, "top": y, "pen_y": y + m["pen_dy"], "text": text, "text_x": x_text}
        if kind == "label":
            row["label_x"] = x_label
        rows.append(row)
        right = max(right, x_text + _text_width(text, f, 400))
        y += m["pitch"]
    if caution_rows and cat_rows:
        y += m["section_gap"]
    for name, c, j in cat_rows:
        row = {"kind": "category" if c is not None else "category_fold", "top": y, "pen_y": y + m["pen_dy"],
               "text": name, "text_x": x_name}
        if c is not None:
            row["swatch"] = (x_label, y + (m["pitch"] - m["swatch"]) // 2, m["swatch"])
            row["color"] = tuple(int(v) for v in c)
            row["category_index"] = j
        rows.append(row)
        right = max(right, x_name + _text_width(name, f, 400))
        y += m["pitch"]
    if not rows:
        return None
    box = (bx0, by0, right + m["pad_x"], y + m["pad_y"])
    # 영상 안에 들지 않는 상자는 그리지 않습니다. 잘린 글자를 그리지 않으려는 것입니다.
    if box[2] > width - m["margin"] or box[3] > height:
        return None
    return rows, box, hidden, hidden_k


def _banner_layout(shape, lines):
    """주의 줄만 있을 때의 _notice_layout(예전 이름. 시험과 예전 코드가 씁니다)."""
    return _notice_layout(shape, lines, ())


def _place_labels(lab, shapes, marks_by_label, numbers, style, tags=(), lay=None, stats=None, suspect_place=None):
    """번호 알약과 뺀 물체 이유 알약의 자리를 정합니다(그리지는 않음). 어떤 두 알약도 겹치지 않습니다.

    lab, shapes     : 라벨 영상과 _object_shapes(lab).
    marks_by_label  : _flags_by_label(flags). numbers : draw_qa 의 numbers.
    style           : qa_style 값. tags : [(이유 글, 사각형[, 뺀 물체 경계 상자 (x0, y0, x1, y1)])] 뺀 물체 이유
                      알약(경계 상자 안 왼쪽 위 자리). 경계 상자가 없으면 알약 사각형을 그 자리로 봅니다.
    lay             : 'overlay' 안내 상자의 _notice_layout 값(없으면 None. 'below' 에서는 None 을 넘깁니다).
    stats           : dict 를 주면 'moved'(첫 자리에서 옮긴 수), 'beside'(작아서 물체 밖 옆에 둔 수),
                      'shrunk'(빈자리를 찾으려고 글자를 줄인 수), 'far'(상자 밑 물체를 거리 제한 없이 둔 수),
                      'unplaced'(빈자리가 없어 빼 버린 알약 글 목록), 'leader'(지시선을 그은 '?' 알약 수),
                      'suspect_shrunk'(글자가 _suspect_min_font 아래인 '?' 알약 수), 'leaders'([(글, 시작점, 끝점,
                      흰 선, 검은 선, 알약 사각형)] 지시선, _draw_leader 에 넘김)를 넣습니다.
    suspect_place   : 분리 의심 '?' 알약 자리 방식('leader'·'inside'·'near', 비공개. None 이면 _SUSPECT_PLACE).
                      다른 값이면 ValueError 입니다.

    1) 첫 자리: 번호 알약은 _number_pill_plan(물체 안 경계에서 가장 먼 픽셀. 물체를 PILL_MAX_COVER, 분리 의심은
       SUSPECT_MAX_COVER 보다 많이 가리면 그 물체의 글자만 줄임), 뺀 물체 이유 알약은 받은 자리입니다.
       분리 의심 '?' 알약은 _suspect_min_font(font_px 의 SUSPECT_MIN_FONT_RATIO) 크기로 물체 가운데에 들지 않으면
       옮길 알약('move' 또는 'beside')입니다. 'leader'·'inside' 에서는 3) 에서 건너뛰고 4) 에서 둡니다. 'near'
       (VI-02) 에서는 3) 에서 _suspect_spot 으로 제 물체 위나 바로 곁을 찾고, 없으면 3/4·1/2·11 px 로 줄여 찾습니다.
       11 px 에서도 없을 때만 아래 예전 길로 갑니다.
    2) 번호 순서로(뺀 물체 이유 알약은 그 뒤) 첫 자리가 비어 있으면(다른 알약과 알약 사이 여유 gap 안에 들지 않고,
       상자와 상자 둘레 여유 안에 걸리지 않으면) 그대로 둡니다.
    3) 나머지(첫 자리가 막힌 알약, 아주 작은 물체의 알약)는 같은 순서로 _find_spot 으로 물체 경계 상자 둘레의
       가장 가까운 빈자리를 찾습니다. 거리 상한은 PILL_MOVE_MAX × 알약 높이(아주 작은 물체는 윤곽 띠 너비만큼
       띄운 뒤부터. 상자에 가린 물체는 상자 바깥까지의 거리 + PILL_UNDER_MOVE_MAX × 알약 높이)이고, 물체를
       가리는 정도도 상한 이하입니다(아주 작은 물체는 0 px). 없으면 글자를 3/4·1/2·11 px 로 차례로 줄여 다시
       찾고, 그래도 없으면 물체 안 첫 자리에 11 px(비어 있을 때만), 상자에 가린 물체는 그다음 상자 밖 가장 가까운
       빈자리(_free_spot_anywhere)입니다. 끝까지 없으면 그 알약은 빼고(None)
       stats['unplaced'] 에 남깁니다. 겹쳐 그리는 일은 없습니다.
    4) 'leader'·'inside' 에서 옮길 분리 의심 '?' 알약은 다른 알약을 모두 둔 뒤 _suspect_place 로 둡니다(깨끗한 자리 →
       'leader' 이면 빈 배경 + 지시선 → 줄여 가며 조각 안 → VI-02 의 길). 그래서 다른 물체의 번호 알약 자리는 '?'
       알약 때문에 바뀌지 않습니다. 그래도 자리가 없으면 3) 의 길입니다. 지시선을 정하면 index.add_line 으로 색인에
       넣습니다. 그래서 뒤에 어느 길(깨끗한 자리·조각 안·VI-02·3) 의 길)로 두는 '?' 알약도 그 지시선에서 굵기의
       절반 + gap 넘게 떨어집니다(검증 VQA-02).
    사각형은 (x, y, 너비, 높이, 글자 크기)입니다.
    돌려주는 값: (tags [(이유 글, 사각형 또는 None)], pills [(글, 사각형 또는 None, 분리 의심인가)]). 순서는 받은
    순서(tags)와 번호 순서(pills) 그대로입니다.
    """
    shape = lab.shape
    place = _SUSPECT_PLACE if suspect_place is None else suspect_place
    if place not in _SUSPECT_PLACES:
        raise ValueError("suspect_place 는 %s 가운데 하나여야 합니다. 받은 값: %r" % (", ".join(_SUSPECT_PLACES), place))
    reach = style["outline_white"] // 2 + style["outline_black"]     # 윤곽 띠가 물체 밖으로 나온 너비
    gap = max(1, int(style["font_px"]) // 8)                          # 알약 사이 여유(px)
    pill_h = _pill_size("0", int(style["font_px"]))[1]
    index = _RectIndex(2 * pill_h + 2 * gap)
    guard = None
    box = lay["box"] if lay else None
    if box is not None:
        bgap = _box_gap(lay)
        guard = (box[0] - bgap, box[1] - bgap, box[2] - box[0] + 2 * bgap, box[3] - box[1] + 2 * bgap)

    items = []
    for k, contours, anchor, area in shapes:
        marks = marks_by_label.get(k, ())
        mark = mark_for_flags(marks)                   # '?' > '△' > '싸' > '!'(P10-3)
        suspect = mark == SUSPECT_MARK
        text = (str(k) + mark) if numbers else mark
        if not text:
            continue
        centre = (anchor[0] + 0.5, anchor[1] + 0.5)
        limit = SUSPECT_MAX_COVER if suspect else PILL_MAX_COVER
        min_font = _suspect_min_font(shape, text, style["font_px"]) if suspect else None
        mode, rect = _number_pill_plan(lab, k, area, text, centre, style["font_px"], limit, min_font)
        items.append({"text": text, "suspect": suspect, "k": k, "limit": limit * area, "mode": mode,
                      "bbox": _object_bbox(contours), "centre": centre, "rect": rect, "final": None, "area": area,
                      "target": min_font})
    n_pills = len(items)
    for tag in tags:
        t, r = tag[0], tuple(tag[1])
        x, y, w, h = r[:4]
        bbox = tuple(int(v) for v in tag[2]) if len(tag) > 2 else (x, y, x + w - 1, y + h - 1)
        items.append({"text": t, "suspect": None, "k": 0, "limit": 0, "mode": "inside", "bbox": bbox,
                      "centre": (x + w / 2.0, y + h / 2.0), "rect": r, "final": None})

    def blocked(rect):
        if guard is not None and _rects_overlap(rect[:4], guard):
            return True
        return index.hits(rect, gap)

    counts = {"moved": 0, "beside": 0, "shrunk": 0, "far": 0, "unplaced": [], "leader": 0, "suspect_shrunk": 0}
    leaders = []
    # 2) 첫 자리가 비어 있는 알약
    for it in items:
        if it["mode"] == "inside" and not blocked(it["rect"]):
            it["final"] = it["rect"]
            index.add(it["rect"])

    def place_plain(it):
        """예전 길: 물체 둘레의 가장 가까운 빈자리 → 글자 줄이기 → 물체 안 11 px → (상자 밑) 상자 밖 → 빼기."""
        text, rect, bbox = it["text"], it["rect"], it["bbox"]
        beside = it["mode"] == "beside"
        f = int(rect[4])
        w, h = int(rect[2]), int(rect[3])
        under = guard is not None and _rects_overlap(rect[:4], guard)
        d_min = float(reach + 1) if beside else 0.0
        d_max = d_min + (PILL_UNDER_MOVE_MAX if under else PILL_MOVE_MAX) * h + _outside_guard_reach(bbox, guard)
        limit = 0 if beside else it["limit"]
        spot = _find_spot(lab, it["k"], limit, bbox, (w, h), rect[:2], index, gap, guard, d_min, d_max,
                          max(2, h // 3))
        final = None if spot is None else (spot[0], spot[1], w, h, f)
        # 빈자리가 없으면 글자를 3/4, 1/2, 11 px 로 차례로 줄여 같은 거리 안에서 다시 찾습니다.
        smaller = sorted({max(MIN_FONT_PX, _round(f * 0.75)), max(MIN_FONT_PX, _round(f * 0.5)), MIN_FONT_PX},
                         reverse=True)
        for f2 in smaller:
            if final is not None or f2 >= f:
                continue
            w2, h2, _ = _pill_size(text, f2)
            small = _pill_rect(shape, text, it["centre"], f2)
            spot = _find_spot(lab, it["k"], limit, bbox, (w2, h2), small[:2], index, gap, guard, d_min, d_max,
                              max(2, h2 // 3))
            if spot is not None:
                final = (spot[0], spot[1], w2, h2, f2)
                counts["shrunk"] += 1
        if final is None:
            small = _pill_rect(shape, text, it["centre"], MIN_FONT_PX)     # 물체 안 첫 자리, 11 px
            if not blocked(small):
                final = small
                counts["shrunk"] += 1
        if final is None and under:
            w2, h2, _ = _pill_size(text, MIN_FONT_PX)
            spot = _free_spot_anywhere(shape, (w2, h2), bbox, index, gap, guard, max(4, h2 // 2))
            if spot is not None:
                final = (spot[0], spot[1], w2, h2, MIN_FONT_PX)
                counts["far"] += 1
        if final is None:
            counts["unplaced"].append(text)
            return
        it["final"] = final
        index.add(final)
        if beside:
            counts["beside"] += 1
        else:
            counts["moved"] += 1

    # 3) 옮길 알약
    deferred = []
    for it in items:
        if it["final"] is not None:
            continue
        if it["suspect"]:
            if place != "near":
                deferred.append(it)       # (다)·(라): 다른 알약을 모두 둔 뒤 4) 에서 둡니다
                continue
            # 'near'(VI-02): 제 물체 위나 바로 곁(가운데가 다른 물체보다 제 물체에 가까움)을 크기보다 먼저
            # 지킵니다(_suspect_spot). 어느 크기(11 px 까지)에도 그런 자리가 없을 때만(이웃 낟알에 바짝
            # 둘러싸인 아주 작은 조각) 아래의 예전 길로 갑니다(조각을 가리지 않는 물체 밖 옆 → 줄이기 → 가운데 11 px).
            final, how = _suspect_spot(lab, it, int(style["font_px"]), index, gap, guard, reach, blocked)
            if final is not None:
                it["final"] = final
                index.add(final)
                if int(final[4]) < int(it["rect"][4]):
                    counts["shrunk"] += 1
                if how == "near":
                    counts["beside" if final[2] * final[3] > it["area"] else "moved"] += 1
                continue
        place_plain(it)
    # 4) (다)·(라) 분리 의심 '?' 알약(_suspect_place). 다른 알약을 모두 둔 뒤라 지시선이 나중에 둔 알약에 가리지 않고,
    #    다른 물체의 번호 알약 자리는 '?' 알약 때문에 바뀌지 않습니다. 자리가 없으면 예전 길(place_plain)입니다.
    for it in deferred:
        final, how, leader = _suspect_place(lab, it, style, index, gap, guard, reach, blocked, place, leaders)
        if final is None:
            place_plain(it)
            continue
        it["final"] = final
        index.add(final)
        if int(final[4]) < int(it["rect"][4]):
            counts["shrunk"] += 1
        if leader is not None:
            leaders.append(dict(leader, text=it["text"]))
            # 정한 지시선은 뒤에 어느 길로 두는 '?' 알약에도 장애물입니다(검증 VQA-02: index.hits 가 이 선도 봅니다).
            index.add_line(leader["points"], (int(leader["white"]) + 2 * int(leader["black"])) / 2.0)
            counts["leader"] += 1
        counts["beside" if (how == "near" and final[2] * final[3] > it["area"]) else "moved"] += 1
    counts["suspect_shrunk"] = sum(1 for it in items[:n_pills] if it["suspect"] and it["final"] is not None
                                   and int(it["final"][4]) < int(it["target"]))
    counts["leaders"] = [(ld["text"], ld["start"], ld["end"], ld["white"], ld["black"], ld["rect"]) for ld in leaders]
    if stats is not None:
        stats.update(counts)
    out_pills = [(it["text"], it["final"], it["suspect"]) for it in items[:n_pills]]
    out_tags = [(it["text"], it["final"]) for it in items[n_pills:]]
    return out_tags, out_pills


def _box_gap(lay):
    """안내 상자와 알약 사이에 두는 여유(px)."""
    return max(2, int(lay["margin"]) // 2)


def _draw_text(img, text, x, pen_y, font_px, weight, color):
    """글 원점 (x, pen_y)에 글을 단색으로 씁니다(글자 모양의 덮임 정도로 섞음)."""
    mask, dx, dy = _text_ink(text, font_px, weight)
    _blend(img, x + dx, pen_y + dy, mask, color)


def _draw_notice(img, lay):
    """_notice_layout 대로 왼쪽 위 안내 상자를 그립니다(img 를 고침)."""
    if not lay or lay["box"] is None:
        return
    x0, y0, x1, y1 = lay["box"]
    _shade_round_rect(img, x0, y0, x1 - x0, y1 - y0, lay["radius"], LABEL_BG_COLOR, LABEL_BG_ALPHA)
    f = lay["font_px"]
    for row in lay["rows"]:
        if "label_x" in row:
            _draw_text(img, NOTICE_LABEL, row["label_x"], row["pen_y"], f, 600, BANNER_COLOR)
        if "swatch" in row:
            sx, sy, s = row["swatch"]
            b = lay["swatch_border"]
            ones = np.ones((s, s), dtype=np.uint8) * 255
            _blend(img, sx, sy, ones, HALO_COLOR)                                   # 바깥 검은 테두리
            _blend(img, sx + b, sy + b, ones[:s - 2 * b, :s - 2 * b], BANNER_COLOR)  # 흰 테두리
            _blend(img, sx + 2 * b, sy + 2 * b, ones[:s - 4 * b, :s - 4 * b], row["color"])   # 표본색
        _draw_text(img, row["text"], row["text_x"], row["pen_y"], f, 400, BANNER_COLOR)


# ---------------------------------------------------------------------------
# 'below': 사진 아래 흰 여백의 안내(주의 줄 + 범주 이름)
# ---------------------------------------------------------------------------

def _explains_mark(index, text):
    """접을 때도 남길 주의 줄: 첫 줄('축척 없음' 자리)과 그림 속 표시('?', '△', '싸', '!', '번호 옆')를 설명하는 줄."""
    return index == 0 or "번호 옆" in text or any(m in text for m in MARK_PRIORITY)


def _below_pick(items, cap, keep):
    """items 가 cap 개보다 많을 때만 cap - 1 개를 고릅니다(나머지 한 줄은 접은 줄 자리).

    keep(순번, 글) 이 참인 것을 먼저 남기고, 남은 자리는 앞에서부터 채웁니다. 순서는 받은 순서 그대로입니다.
    돌려주는 값: (고른 순번 목록, 숨긴 수).
    """
    n = len(items)
    if n <= cap:
        return list(range(n)), 0
    room = max(0, cap - 1)
    must = [i for i in range(n) if keep(i, items[i])][:room]
    rest = [i for i in range(n) if i not in set(must)]
    chosen = sorted(must + rest[:room - len(must)])
    return chosen, n - len(chosen)


def _below_metrics(font_px, width):
    """여백 글자 크기 f 에 따른 간격(px 정수). 화면 13 px 글자 기준 값(DESIGN 3장 보조 설명 13/20, 4장 간격 4의
    배수)을 s = f / NOTICE_PREVIEW_FONT_PX 배 합니다: 줄 높이 20, 좌우 여백 16(영상 너비의 1/12 이하), 위아래 여백 12,
    라벨·네모와 글 사이 8, 주의 묶음과 범주 묶음 사이 8, 나눔선·네모 테두리 1, 표본색 네모 12."""
    f = int(font_px)
    s = f / float(NOTICE_PREVIEW_FONT_PX)
    ascent, descent = _font(f, 400).getmetrics()
    pitch = max(f + 2, ascent + descent, _round(20 * s))
    return {
        "font_px": f,
        "pitch": pitch,
        "pad_x": max(2, min(_round(16 * s), int(width) // 12)),
        "pad_y": max(4, _round(12 * s)),
        "rule": max(1, _round(s)),
        "gap": max(3, _round(8 * s)),
        "section_gap": max(2, _round(8 * s)),
        "label_w": _text_width(NOTICE_LABEL, f, 600),
        "swatch": max(7, _round(12 * s)),
        "swatch_border": max(1, _round(s)),
        "pen_dy": (pitch - (ascent + descent)) // 2,
    }


def _split_word_evenly(word, limit, font_px):
    """줄 너비 limit(px)보다 넓은 낱말을 글자 수가 고른 가장 적은 조각으로 나눕니다(조각마다 limit 이하).

    앞에서부터 채워 나누면 '단위입니' + '다' 처럼 한 글자만 남는 줄이 생기므로, k 조각이면 글자 수를 len // k 나
    len // k + 1 로 고르게 나눕니다('단위입' + '니다'). 한 글자도 limit 에 들지 않으면 None.
    """
    n = len(word)
    for k in range(2, n + 1):
        base, extra = divmod(n, k)
        parts, i = [], 0
        for j in range(k):
            size = base + (1 if j < extra else 0)
            parts.append(word[i:i + size])
            i += size
        if all(_text_width(p, font_px, 400) <= limit for p in parts):
            return parts
    return None


def _below_text_x(width, m, has_label, has_swatch):
    """여백에서 라벨·네모 옆 글의 왼쪽 x 와 그 줄 너비(px). 라벨('주의')과 네모 가운데 넓은 것 + 간격 뒤입니다."""
    prefix = m["label_w"] if has_label else 0
    if has_swatch:
        prefix = max(prefix, m["swatch"])
    text_x = m["pad_x"] + prefix + m["gap"]
    return text_x, width - m["pad_x"] - text_x


def _below_rows(width, m, cautions, hidden, cats, hidden_k):
    """여백 m 으로 줄 dict 들과 여백 높이를 정합니다. 너비가 좁아 규칙대로 쓸 수 없으면 None.

    cautions : 쓸 주의 글 목록. hidden : 접은 주의 수('외 N건' 줄). cats : [(범주 순번, 이름, 색)].
    hidden_k : 접은 범주 수(CATEGORY_FOLD 줄). 돌려주는 값: (줄 목록, 여백 높이).

    줄 넘김(DESIGN 3장 keep-all): 낱말 사이에서만 줄을 바꿉니다. 기호만의 낱말('?)' 등)은 앞 낱말과 한 덩어리로
    다룹니다(_glue_symbol_words). '가' NOTICE_BELOW_LINE_CHARS 자보다 긴 낱말만 줄
    너비에서 글자 사이로 나눕니다. 그보다 짧은 낱말이 라벨·네모 옆 줄에 들지 않으면 라벨·네모만 한 줄에 두고 글은
    다음 줄부터 여백 너비로 씁니다. 그래도 들지 않을 때만(11 px 에서 너비 약 60~80 px 아래의 아주 좁은 사진) 낱말
    안에서도 나눕니다. 어느 경우든 글을 쓰는 줄 너비는 '가' NOTICE_BELOW_MIN_LINE_CHARS 자 이상이어야 하고(한 줄에
    한두 글자씩 쓰지 않음), 라벨·네모가 여백 너비에 들어야 합니다. 안 되면 None 입니다.
    """
    f = m["font_px"]
    x0 = m["pad_x"]
    avail = width - 2 * x0
    if avail <= 0:
        return None
    text_x, avail_text = _below_text_x(width, m, bool(cautions), bool(cats))
    char_w = _text_width("가", f, 400)
    long_word = NOTICE_BELOW_LINE_CHARS * char_w        # 이보다 넓은 낱말만 글자 사이에서 나눕니다
    min_line = NOTICE_BELOW_MIN_LINE_CHARS * char_w     # 이보다 좁은 줄에는 글을 쓰지 않습니다

    def wrap(text, limit, keep_all=True):
        """text 를 줄 너비 limit 안의 줄 조각들로 나눕니다. 규칙대로 안 되면 None."""
        if limit < min_line:
            return None

        def fits(t):
            return _text_width(t, f, 400) <= limit

        if fits(text):
            return [text]
        tokens = []                                      # (조각, 앞 조각에 빈칸 없이 붙는가)
        for word in _glue_symbol_words(text):            # 기호만의 낱말('?)')은 앞 낱말과 한 덩어리
            if fits(word):
                tokens.append((word, False))
                continue
            if keep_all and _text_width(word, f, 400) <= long_word:
                return None                              # 낱말 안에서 줄을 바꿔야 함(keep-all 어김)
            parts = _split_word_evenly(word, limit, f)
            if parts is None:
                return None
            tokens.append((parts[0], False))
            tokens.extend((part, True) for part in parts[1:])
        pieces, current = [], None
        for token, glued in tokens:
            if current is None:
                current = token
                continue
            candidate = current + ("" if glued else " ") + token
            if fits(candidate):
                current = candidate
            else:
                pieces.append(current)
                current = token
        if current is not None:
            pieces.append(current)
        return pieces if pieces and all(fits(p) for p in pieces) else None

    rows = []
    y = m["rule"] + m["pad_y"]

    def add(kind, text, x, colour, **extra):
        nonlocal y
        row = {"kind": kind, "top": y, "pen_y": y + m["pen_dy"], "text": text, "text_x": x, "text_color": colour}
        row.update(extra)
        rows.append(row)
        y += m["pitch"]

    def block(text, first_kind, own_kind, cont_kind, colour, head, head_w):
        """글 하나를 줄 조각으로 나눠 넣습니다. 앞머리(라벨·네모) 옆에 들지 않으면 앞머리만 한 줄에 둡니다.

        고르는 순서: 낱말 단위로 앞머리 옆 → 낱말 단위로 앞머리만 한 줄 + 여백 너비 → (11 px 의 아주 좁은 사진에서만
        생김) 낱말 안에서도 나눠 앞머리 옆 → 앞머리만 한 줄. 어느 것이든 줄 너비는 '가' NOTICE_BELOW_MIN_LINE_CHARS
        자 이상입니다. 다 안 되면 False.
        """
        if head_w > avail:
            return False                                 # 라벨·네모부터 여백 너비를 넘음(잘린 라벨을 쓰지 않음)
        for keep_all in (True, False):
            pieces = wrap(text, avail_text, keep_all)
            if pieces is not None:
                for i, piece in enumerate(pieces):
                    if i == 0:
                        add(first_kind, piece, text_x, colour, **head(y))
                    else:
                        add(cont_kind, piece, text_x, colour)
                return True
            pieces = wrap(text, avail, keep_all)
            if pieces is not None:
                add(own_kind, "", x0, colour, **head(y))
                for piece in pieces:
                    add(cont_kind, piece, x0, colour)
                return True
        return False

    def label_head(top):
        return {"label_x": x0}

    for text in cautions:
        if not block(text, "label", "label_only", "cont", NOTICE_TEXT_COLOR, label_head, m["label_w"]):
            return None
    if hidden:
        fold = NOTICE_FOLD % hidden
        pieces, x = wrap(fold, avail_text), text_x
        for limit, keep_all, x_try in ((avail, True, x0), (avail_text, False, text_x), (avail, False, x0)):
            if pieces is None:
                pieces, x = wrap(fold, limit, keep_all), x_try
        if pieces is None:
            return None
        for piece in pieces:
            add("fold", piece, x, NOTICE_SECONDARY_COLOR)
    if rows and (cats or hidden_k):
        y += m["section_gap"]
    for j, name, colour in cats:
        def swatch_head(top, j=j, colour=colour):
            return {"swatch": (x0, top + (m["pitch"] - m["swatch"]) // 2, m["swatch"]),
                    "color": tuple(int(v) for v in colour), "category_index": j}
        if not block(name, "category", "category_only", "category_cont", NOTICE_TEXT_COLOR, swatch_head,
                     m["swatch"]):
            return None
    if hidden_k:
        fold = CATEGORY_FOLD % hidden_k
        pieces, x = wrap(fold, avail_text), text_x
        for limit, keep_all, x_try in ((avail, True, x0), (avail_text, False, text_x), (avail, False, x0)):
            if pieces is None:
                pieces, x = wrap(fold, limit, keep_all), x_try
        if pieces is None:
            return None
        for piece in pieces:
            add("category_fold", piece, x, NOTICE_SECONDARY_COLOR)
    return rows, y + m["pad_y"]


def _below_font(height, width, has_label, has_swatch):
    """'below' 여백의 글자 크기(px). 사진의 (높이, 너비)만으로 정합니다(여백 높이는 넣지 않음).

    f_photo = max(MIN_FONT_PX, ceil(NOTICE_PREVIEW_FONT_PX × max(높이, 너비) / NOTICE_PREVIEW_SIDE)) 에서 시작해,
    라벨·네모 옆 줄 너비에 '가' NOTICE_BELOW_LINE_CHARS 자가 들어가는 가장 큰 크기까지 줄입니다(MIN_FONT_PX 까지).
    줄 너비 = 너비 - 좌우 여백 - (라벨·네모 너비 + 간격)이고, 글자 크기가 커지면 좁아지고 '가' 는 넓어지므로 들어가는
    크기는 어느 크기 아래로 모두이고, 그 경계를 둘로 나눠 찾습니다.
    예전에는 사진 + 여백의 긴 변으로 f 를 정해, 좁고 긴 사진에서 줄이 넘쳐 여백이 커지면 f 가 커지고 f 가 커지면
    또 줄이 넘치는 되먹임으로 여백이 사진보다 몇 배 커졌습니다(검증 QA-R3-1, VR3-01).
    """
    f_photo = max(MIN_FONT_PX, int(math.ceil(NOTICE_PREVIEW_FONT_PX * max(height, width)
                                             / float(NOTICE_PREVIEW_SIDE) - 1e-9)))

    def line_fits(f):
        m = _below_metrics(f, width)
        return _below_text_x(width, m, has_label, has_swatch)[1] >= NOTICE_BELOW_LINE_CHARS * _text_width("가", f, 400)

    if f_photo <= MIN_FONT_PX or line_fits(f_photo):
        return f_photo
    if not line_fits(MIN_FONT_PX):
        return MIN_FONT_PX
    lo, hi = MIN_FONT_PX, f_photo                   # line_fits(lo) 참, line_fits(hi) 거짓
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if line_fits(mid):
            lo = mid
        else:
            hi = mid
    return lo


def _below_layout(shape, cautions, categories=()):
    """사진 아래 흰 여백에 안내를 어떻게 쓸지 정합니다(그리지는 않음). shape 은 사진의 (높이, 너비)입니다.

    cautions   : 주의 줄(이유 글) 목록. 줄마다 앞에 '주의'(600) 라벨이 붙습니다.
    categories : [(범주 이름, (R, G, B))]. 줄마다 '표본색 네모(--text 테두리) + 이름'.

    규칙(모듈 설명 '안내를 쓰는 자리' 참고)
        1) 주의가 NOTICE_BELOW_MAX_CAUTIONS 개보다 많을 때만 접습니다: 첫 주의와 그림 속 표시를 설명하는 줄
           (_explains_mark)을 먼저 남기고 앞에서부터 채운 뒤 '외 N건' 줄. 범주도 NOTICE_BELOW_MAX_CATEGORIES 개보다
           많을 때만 앞에서부터 쓰고 CATEGORY_FOLD 줄(그 범주는 칠하지 않음). 영상 크기 때문에 접는 일은 없습니다.
        2) 글자 크기 f(_below_font) = max(MIN_FONT_PX, ceil(NOTICE_PREVIEW_FONT_PX × 사진 긴 변 / NOTICE_PREVIEW_SIDE)).
           여백 높이는 넣지 않습니다. 다만 라벨·네모 옆 줄에 '가' NOTICE_BELOW_LINE_CHARS(12) 자가 들지 않으면 들 때까지
           줄입니다(MIN_FONT_PX 까지). 그래서 여백은 사진 크기와 글의 양으로만 정해지고, 사진 높이가 커져도 여백은
           줄지 않으며(단조), 좁은 사진에서 글자가 커져 여백이 사진보다 몇 배 커지는 일이 없습니다.
        3) 너비를 넘는 줄은 낱말 사이에서 다음 줄로 넘깁니다(DESIGN 3장 keep-all). '가' NOTICE_BELOW_LINE_CHARS 자보다
           긴 낱말만 글자 사이에서 나눕니다. 라벨·네모 옆 줄에 낱말이 들지 않으면 라벨·네모만 한 줄에 두고 글은 다음
           줄부터 여백 너비로 씁니다. 11 px 에서도 여백 너비에 낱말이 들지 않는 아주 좁은 사진(너비 약 60~80 px 아래)
           에서만 낱말 안에서도 나눕니다. 글을 쓰는 줄 너비는 언제나 '가' NOTICE_BELOW_MIN_LINE_CHARS(4) 자 이상이고,
           그만큼도 안 되면(11 px 에서 너비 약 48 px 아래, 예: 너비 30 px) 여백을 붙이지 않습니다('drawn' = False.
           도구는 화면에 그 사실을 적습니다). 한 줄에 한두 글자씩 쓰거나 라벨을 잘라 쓰지 않습니다.

    돌려주는 값: {'rows': [줄 dict], 'height': 여백 높이(쓸 것이 없으면 0), 'hidden', 'hidden_categories',
                 'shown_categories', 'lines': [(주의 글, x, 글 원점 y)], 'drawn', 그리고 _below_metrics 값}.
    줄 dict: {'kind': 'label'|'label_only'|'cont'|'fold'|'category'|'category_only'|'category_cont'|'category_fold',
              'top', 'pen_y'(여백 위끝 기준), 'text', 'text_x', 'text_color', 'label_x'(라벨 줄),
              'swatch'·'color'·'category_index'(범주 첫 줄)}.
    """
    height, width = int(shape[0]), int(shape[1])
    cautions = [_drawable(t, 400) for t in cautions]
    cats = [(_drawable(str(name), 400), c) for name, c in categories]
    out = {"rows": [], "height": 0, "hidden": 0, "hidden_categories": 0, "shown_categories": [], "lines": [],
           "drawn": True, "font_px": None}
    if not cautions and not cats:
        return out
    keep_c, hidden = _below_pick(cautions, NOTICE_BELOW_MAX_CAUTIONS, _explains_mark)
    keep_k, hidden_k = _below_pick(cats, NOTICE_BELOW_MAX_CATEGORIES, lambda i, t: False)
    texts = [cautions[i] for i in keep_c]
    shown = [(j, cats[j][0], cats[j][1]) for j in keep_k]

    f = _below_font(height, width, bool(texts), bool(shown))
    best = None
    m = _below_metrics(f, width)
    res = _below_rows(width, m, texts, hidden, shown, hidden_k)
    if res is not None:
        best = (m, res)
    if best is None and f > MIN_FONT_PX:
        m = _below_metrics(MIN_FONT_PX, width)
        res = _below_rows(width, m, texts, hidden, shown, hidden_k)
        if res is not None:
            best = (m, res)
    if best is None:
        out.update({"hidden": len(cautions), "hidden_categories": len(cats), "drawn": False})
        return out
    m, (rows, margin_h) = best
    out.update(m)
    out["rows"] = rows
    out["height"] = int(margin_h)
    out["hidden"] = hidden
    out["hidden_categories"] = hidden_k
    out["shown_categories"] = [r["category_index"] for r in rows if "category_index" in r]
    out["lines"] = [(r["text"], r["text_x"], r["pen_y"]) for r in rows if r["kind"] in ("label", "cont", "fold")]
    return out


def _draw_below(img, lay):
    """_below_layout 대로 여백을 그립니다. img 는 여백 부분(돌려줄 배열의 아래 lay['height'] 행)이고, 고칩니다.

    바탕 --bg, 맨 위 lay['rule'] 행은 나눔선 --separator, '주의' 라벨 600 + 이유 400 은 --text, 접은 줄은
    --text-secondary, 표본색 네모는 --text 테두리(swatch_border) 안을 표본색으로 칠합니다.
    """
    img[...] = NOTICE_BG_COLOR
    if not lay["rows"]:
        return
    img[:lay["rule"]] = NOTICE_RULE_COLOR
    f = lay["font_px"]
    for row in lay["rows"]:
        if "label_x" in row:
            _draw_text(img, NOTICE_LABEL, row["label_x"], row["pen_y"], f, 600, NOTICE_TEXT_COLOR)
        if "swatch" in row:
            sx, sy, s = row["swatch"]
            b = lay["swatch_border"]
            ones = np.full((s, s), 255, dtype=np.uint8)
            _blend(img, sx, sy, ones, NOTICE_TEXT_COLOR)                              # 테두리
            _blend(img, sx + b, sy + b, ones[:s - 2 * b, :s - 2 * b], row["color"])    # 표본색
        if row["text"]:
            _draw_text(img, row["text"], row["text_x"], row["pen_y"], f, 400, row["text_color"])


# ---------------------------------------------------------------------------
# 예전 글자 테두리 도우미(지금 그림에는 쓰지 않지만 지우지 않고 남겨 둡니다)
# ---------------------------------------------------------------------------

def _halo_kernel(radius):
    """반지름 radius px 의 원판(테두리를 넓힐 때 쓰는 구조 요소)."""
    kernel = _HALO_KERNELS.get(radius)
    if kernel is None:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1, 2 * radius + 1))
        _HALO_KERNELS[radius] = kernel
    return kernel


def _draw_text_halo(img, text, org, scale, thick, halo):
    """cv2.putText 글자 둘레의 어두운 테두리(HALO_COLOR)만 그립니다(글자 자체는 그리지 않음). img 를 고칩니다.

    지금 QA 그림의 글자는 Pretendard 를 알약·안내 상자 바탕 위에 쓰므로 이 도우미를 쓰지 않습니다(DESIGN 1장
    '글자 그림자 금지'와도 겹치지 않게). cv2.putText 글자에 테두리가 꼭 필요한 다른 코드를 위해 남겨 둡니다.

    org 는 cv2.putText 의 기준점(글자 줄의 왼쪽 아래)입니다. 글자와 같은 글꼴·크기·굵기·자리로 작은 판에
    글자 모양을 그리고(LINE_AA 의 0~255 덮임 정도), 이것을 반지름 halo px 의 원판으로 넓힌(cv2.dilate, 이웃
    최댓값) 값을 불투명도로 HALO_COLOR 를 섞습니다. 그래서 테두리는 글자와 같은 자리에서 글자 둘레로
    halo px 씩 넓습니다. 굵기를 키운 cv2.putText 로 그리지 않는 까닭: OpenCV 5.x 의 cv2.putText 는 굵기 2 이상을
    모두 같은 굵은 글꼴로 그려서, 굵기를 키운 테두리는 글자에 덮이거나 어긋난 검정 글자가 되기 때문입니다.
    """
    x, y = int(org[0]), int(org[1])
    (tw, th), base = cv2.getTextSize(text, _FONT, scale, thick)
    pad = 2 * halo + max(2, th // 4) + 2
    while True:
        x0, y0 = x - pad, y - th - pad
        mask = np.zeros((th + base + 2 * pad, tw + 2 * pad), dtype=np.uint8)
        cv2.putText(mask, text, (x - x0, y - y0), _FONT, scale, 255, thick, cv2.LINE_AA)
        # 글자가 판 가장자리(테두리 폭 안)에 닿으면 넓힌 테두리가 판 밖으로 잘리므로 판을 키워 다시 그립니다.
        e = halo + 1
        touches = mask[:e].any() or mask[-e:].any() or mask[:, :e].any() or mask[:, -e:].any()
        if not touches or pad > 4 * (tw + th + base + halo):
            break
        pad *= 2
    ring = cv2.dilate(mask, _halo_kernel(int(halo)))
    height, width = img.shape[:2]
    ix0, iy0 = max(0, x0), max(0, y0)
    ix1, iy1 = min(width, x0 + mask.shape[1]), min(height, y0 + mask.shape[0])
    if ix0 >= ix1 or iy0 >= iy1:
        return
    a = ring[iy0 - y0:iy1 - y0, ix0 - x0:ix1 - x0]
    sel = a > 0
    if not sel.any():
        return
    part = img[iy0:iy1, ix0:ix1]
    alpha = a[sel].astype(np.float32)[:, None] / 255.0
    vals = part[sel].astype(np.float32)
    dark = np.asarray(HALO_COLOR, dtype=np.float32)[None, :]
    part[sel] = np.clip(np.rint(vals * (1.0 - alpha) + dark * alpha), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# 공개 함수
# ---------------------------------------------------------------------------

def draw_qa(rgb, labels, *, numbers=True, flags=None, excluded=None, category_labels=None,
            category_names=None, category_colors=None, category_background=("배경",), alpha=1.0,
            line_width=None, banner=None, notice_area="below", info=None, measure_lines=None, part_masks=None):
    """원본 위에 물체 분리 결과를 그린 QA 그림을 만듭니다(SPEC 11장 'QA/<원본 이름>_QA.jpg').

    그림 규칙은 docs/DESIGN.md 2.4 를 따릅니다(모듈 설명 참고). 색은 흰·검과 사진에서 찍은 표본색뿐이고,
    노랑·주황 같은 새 색을 쓰지 않습니다.

    매개변수
        rgb      : (H, W, 3) uint8 원본 영상. 바꾸지 않습니다(복사본에 그립니다).
        labels   : (H, W) 물체 라벨 영상(0 = 배경, 1 부터 물체 번호). pipeline.analyze_image 나
                   separate_objects 의 'labels' 를 그대로 넣습니다. 바꾸지 않습니다.
        numbers  : True 이면 물체마다 라벨 번호를 물체 안쪽(경계에서 가장 먼 픽셀)에 알약으로 씁니다
                   (흰 글자 600 + 검정 60 % 알약). False 이면 번호를 쓰지 않고, 주의 물체의 '!' 와 분리 의심의
                   '?' 만 알약에 씁니다. 알약 높이가 그 물체의 짧은 축보다 크거나 알약이 사진보다 크면 그 물체의
                   글자만 줄입니다(11 px 까지, _pill_font_within). 알약이 그 물체를 PILL_MAX_COVER(분리 의심은
                   SUSPECT_MAX_COVER)보다 많이
                   가리면 그 물체의 글자만 줄이고(11 px 까지), 그래도 가리면 물체 바깥 옆에 둡니다. 분리 의심 '?'
                   알약은 번호 글자 크기의 3/4(SUSPECT_MIN_FONT_RATIO, 사용자 결정 QA-R3-3) 이상입니다. 물체 가운데에
                   들면 물체 안에 둡니다. 들지 않으면 제 물체 곁의 깨끗한 자리(분리선·이웃 낟알을 가리지 않는 자리)에
                   두고, 그런 자리가 없으면 가까운 빈 배경에 두고 제 물체 안까지 지시선을 긋습니다(검증 VR-03. 정말
                   자리가 없을 때만 줄임, 모듈 설명 '분리 의심'). 어떤 두 알약도 겹치지 않고, 지시선은 제 알약 말고
                   어떤 알약과도 닿지 않습니다. 'overlay' 에서는 안내 상자와도 겹치지 않습니다(옮기는 규칙은 아래
                   '알약 자리').
        flags    : 주의 표시. pipeline 의 'objects' 목록([{'label': 번호, 'flags': ['split', 'edge']}, ...])
                   또는 {번호: ['split', ...]}. 'split'(분리로 생긴 물체), 'edge'(테두리에 닿음)는 윤곽을
                   흰·검 점선으로 그리고 번호 옆에 '!' 를 붙입니다. 'split_suspect'(분리 의심. 예: 세 알·네 알
                   덩어리 가운데에 따로 남은 쐐기 조각)도 같은 점선이고, 번호 옆에는 '!' 대신 '?' 를 붙입니다.
                   분리 의심 물체의 알약은 다른 번호보다 나중에 씁니다(알약끼리 겹치지 않으므로 가려지지 않음).
                   'odd_shape'(모양 다름)는 '△', 'short_piece'(싸라기 의심)는 '싸' 를 번호 옆에 붙이고 윤곽은
                   그대로입니다. 글자는 물체마다 하나(mark_for_flags: '?' > '△' > '싸' > '!')입니다.
                   다른 표시 이름은 무시합니다.
        excluded : 뺀 물체(측정하지 않은 물체). 보통 윤곽보다 가늘고 점이 짧은 흰·검 점선으로 그립니다.
                   - pipeline 의 'excluded' 목록([{'reason': 'edge'|'small', 'bbox': [x, y, 너비, 높이]}, ...]):
                     물체의 픽셀은 라벨 영상에 남아 있지 않으므로 경계 상자 바깥에 점선 사각형을 그리고,
                     상자 안 왼쪽 위에 이유를 작은 알약으로 적습니다(EXCLUDED_TAGS: '테두리', '작음').
                     원소에 'tag' 키가 있으면 EXCLUDED_TAGS 대신 그 글을 알약에 씁니다(2026-12-09 더함. 예: 사용자가
                     뺀 5번 물체를 라벨에서 지우고 {'bbox': [...], 'tag': '5 뺌'} 로 넘김). 'tag' 는 문자열이나
                     None 이고, None 이나 빈 글이면 알약을 쓰지 않습니다. 줄바꿈·제어 문자가 있으면 ValueError 입니다.
                     글꼴에 없는 글자는 '?' 로 바꿔 씁니다. 'tag' 키가 없으면 예전과 같은 그림입니다.
                   - 또는 (H, W) 라벨 영상(뺀 물체만 번호가 있는 영상): 물체마다 바깥 윤곽을 점선으로 그립니다.
        category_labels, category_names : 표본색 분류 결과(classify_by_samples 의 (labels, names)).
                   주면 배경 범주가 아닌 픽셀을 범주 색으로 칠합니다(물체 밖의 픽셀도 범주대로. 분류가 어디를
                   물체로 봤는지 보이도록). 칠한 범주는 안내에 '표본색 네모 + 이름' 줄로 적습니다('below' 는
                   여백에 범주마다 한 줄, 네모 테두리 --text. 'overlay' 는 상자에 흰·검 테두리). 이름을 쓰지 못한
                   범주는 칠하지 않고, 마지막 범주 줄에 CATEGORY_FOLD('외 N개 범주는 칠하지 않았습니다')를
                   씁니다. 글꼴에 없는 글자는 '?' 로 바꿔 씁니다.
        category_colors     : {범주 이름: (R, G, B)}. 스포이트로 찍은 표본색을 넣습니다. 없는 범주는 그 범주에
                   든 원본 픽셀의 평균색으로 칠합니다(새 색을 만들지 않음, DESIGN 2.4 '표본색 그대로').
        category_background : 칠하지 않을 범주 이름(하나 또는 여럿). 기본 '배경'.
        alpha    : 범주 색의 불투명도(0~1). 기본 1.0 입니다. 표본색은 그 범주 픽셀의 원래 색과 비슷하므로
                   반투명하게 겹치면 칠한 곳이 원본과 거의 구별되지 않습니다. 그래서 기본은 범주 픽셀을
                   표본색으로 칠한 분류 지도(불투명)입니다. 1 보다 작게 주면 round(원래 값 × (1 - alpha) +
                   범주 색 × alpha) 로 섞고, 0 이면 칠하지 않습니다(안내에도 범주를 쓰지 않음).
        line_width : 선 굵기(px). None 이면 qa_style 의 규칙으로 영상·물체 크기에 맞춥니다(긴 변 1600 px 로 볼 때
                   흰 선 2 px: 흰 선 = max(2, 반올림(2 × 긴 변 / 1600)), 바깥 검은 선은 그 절반(반올림). 검증 QA-6).
                   주면 예전 계약 그대로 흰 선은 2 × floor(선 굵기 / 2) px(최소 2), 그 바깥 검은 선은 그 절반입니다
                   (물체 안쪽에는 검은 선 없음).
        banner   : 그림 전체에 걸린 주의(SPEC 11장의 '축척 없음' 등). 문자열 하나 또는 여러 줄의 목록.
                   줄마다 이유 한 줄입니다. 줄마다 '주의'(NOTICE_LABEL, SemiBold 600)를 자동으로 붙이고 그 뒤에
                   이유(Regular 400)를 씁니다('below' 는 흰 여백에 --text 글자, 'overlay' 는 검정 60 % 상자에 흰
                   글자). 한국어를 받습니다(예전 영문 ASCII 줄도 그대로 받습니다). 줄바꿈·제어 문자가 있으면
                   ValueError 입니다. 줄 앞의 '주의:' 는 지웁니다(두 번 쓰지 않게). None 이나 빈 목록이면 주의
                   줄을 쓰지 않습니다. 첫 줄은 접어도 언제나 남습니다.
        notice_area : 안내(주의 줄·범주 이름)를 쓰는 자리. NOTICE_AREAS 의 하나이고 다른 값은 ValueError 입니다.
                   'below'(기본): 사진 아래에 흰 여백을 덧붙여 씁니다. 사진은 가리지 않으므로 상자 때문에 알약을
                     옮기는 일이 없고, 위쪽 H 행은 안내가 없을 때의 그림과 같은 픽셀입니다. 쓸 줄이 있으면 돌려주는
                     배열은 (H + 여백 높이, W, 3) 입니다. 여백 높이는 notice_height((H, W), banner, 칠할 범주 이름) 와
                     같고, 돌려받은 배열의 높이 - H 로도 압니다. 글자 크기·줄 넘김·접기 규칙은 모듈 설명과
                     _below_layout 에 있습니다(주의·범주는 상한 NOTICE_BELOW_MAX_* 까지 모두, 분리 의심 줄은 접지
                     않음).
                   'overlay': 예전처럼 왼쪽 위 검정 60 % 상자에 씁니다(돌려주는 배열 (H, W, 3)). 글자 크기 줄이기·
                     줄 나눔·'외 N건' 접기는 모듈 설명과 _notice_layout 의 규칙을 따릅니다. 숨긴 줄이 있으면 접은
                     줄을 언제나 씁니다. 영상이 너무 작아 상자를 그릴 수 없으면 주의·범주 이름을 쓰지 않고 범주도
                     칠하지 않습니다(info['notice_drawn'] = False. 미리 알려면 notice_plan(...)['drawn']).
        info     : dict 를 주면 그림에 대한 정보를 넣습니다(돌려주는 값은 그대로 배열 하나).
                   'notice_area', 'notice_height'(덧붙인 여백 높이, 'overlay' 는 0), 'notice_box'('overlay' 상자
                   (x0, y0, x1, y1) 또는 None), 'notice_drawn'(쓸 안내를 모두 그렸는가. 쓸 것이 없으면 True),
                   'notice_rows'([(줄 종류, 글)]), 'hidden_cautions', 'hidden_categories', 'notice_font_px',
                   'pills'([(글, (x, y, w, h, 글자 크기), 종류 'tag'|'number'|'suspect')] 그린 알약),
                   'pills_moved', 'pills_beside', 'pills_shrunk', 'pills_far', 'pills_unplaced'(빈자리가 없어
                   그리지 않은 알약 글 목록. 보통 빈 목록), 'pills_leader'(지시선을 그은 '?' 알약 수),
                   'suspect_shrunk'(글자를 번호 글자의 3/4 아래로 줄인 '?' 알약 수. 정말 자리가 없을 때만),
                   'leaders'([(글, (x0, y0, x1, y1), 흰 선 굵기, 바깥 검은 선 굵기)] 지시선. (x0, y0) 은 알약
                   가장자리 쪽 시작, (x1, y1) 은 제 물체 안 끝. 정수 px),
                   'measure_lines'([(물체 번호, ((x0, y0), (x1, y1)), 흰 선 굵기, 한쪽 검은 선 굵기)] 그린 계측 선.
                   좌표는 받은 그대로(OpenCV 방식). measure_lines 를 주지 않으면 빈 목록).
        measure_lines : 계측 선(SG 4단계, 사용자 결정 2026-12-10 추천 7). None(기본)이면 그리지 않고, 그림은 이 인자가
                   생기기 전과 픽셀까지 같습니다. 주면 {물체 번호: [((x0, y0), (x1, y1)), ...]} 입니다. 보통 SG 방식의
                   길이 선과 폭 선(plantimg.sg.measure_objects_sg 의 'SG_draw' 의 'L', 'W')을 그대로 넣습니다.
                   좌표는 OpenCV 방식(정수 = 픽셀 중심, 픽셀 (행 i, 열 j)의 중심 = (j, i))이고 픽셀 단위입니다(mm 아님).
                   번호는 labels 에 있는 물체여야 합니다(아니면 ValueError. 뺀 물체의 선은 넣지 않습니다). 좌표는
                   유한한 실수여야 하고, 사진 밖으로 나간 부분은 잘라 그립니다. 빈 dict 이면 아무것도 그리지 않습니다.
                   선은 흰 선 + 양쪽 검은 선(윤곽과 같은 흰·검, 새 색 없음)이고, 그 물체 윤곽의 흰 선보다 가늡니다
                   (_measure_line_widths). 물체 윤곽 아래(윤곽보다 먼저)에 그리고, 알약은 그 위에 그립니다(모듈 설명
                   '계측 선').
        part_masks : 부분 영역(배·강) 경계(Phase 6 재수정 F2). None(기본)이면 그리지 않고, 그림은 이 인자가 생기기
                   전과 픽셀까지 같습니다. 주면 {물체 번호: [(r0, c0, bool 마스크), ...]} 입니다(마스크[i, j] = 픽셀
                   (행 r0 + i, 열 c0 + j)). 번호는 labels 에 있는 물체여야 합니다(아니면 ValueError). 조각마다 바깥
                   경계를 계측 선과 같은 흰 선 + 양쪽 검은 선(새 색 없음, 채움 없음)으로 그립니다. 굵기는 계측 선과
                   같고(_measure_line_widths), 계측 선 다음·물체 윤곽 앞에 그립니다. info['part_outlines'] 에 그린
                   조각 수를 셉니다(part_masks 를 줄 때만 그 키가 있음).
    알약 자리(번호·'!'·'?'·'테두리'·'작음', _place_labels)
        어떤 두 알약도 겹치지 않습니다(알약 사이 여유 max(1, 글자 크기 // 8) px). 물체 안 첫 자리가 다른 알약이나
        'overlay' 상자에 막히면, 물체 경계 상자 둘레에서 PILL_MOVE_MAX × 알약 높이 안의 가장 가까운 빈자리로
        옮깁니다(어느 물체의 번호인지 가까이 있어 알 수 있게. 'overlay' 상자에 가린 물체는 상자 바깥까지의 거리 +
        PILL_UNDER_MOVE_MAX × 알약 높이). 없으면 글자를 3/4·1/2·11 px 로 차례로 줄여 다시 찾고, 그래도 없으면
        물체 안 첫 자리에 11 px(비어 있을 때만), 'overlay' 상자에 가린 물체는 상자 밖 가장 가까운 빈자리입니다. 끝까지 빈자리가 없으면 겹쳐 그리지 않고 그 알약을 빼고
        info['pills_unplaced'] 에 남깁니다.

    그리는 순서: 범주 지도 → 뺀 물체 점선(검은 띠, 흰 칸) → 계측 선(measure_lines 를 줄 때만. 모든 선의 검은 띠,
    그다음 흰 선) → 부분 영역 경계(part_masks 를 줄 때만. 검은 띠, 그다음 흰 선) → 물체 윤곽(먼저 모든 물체의 검은 띠, 그다음 흰 선·
    흰 칸. 이웃 물체의 검은 띠가 흰 선을 끊지 않게) → 'overlay' 상자 → 분리 의심 '?' 알약의 지시선(검은 띠, 그다음
    흰 선) → 뺀 물체 이유 알약 → 번호 알약 → 분리 의심 알약 → 'below' 여백. 윤곽은 물체의 바깥 경계에 걸치는 띠이고, 물체 안의 구멍 둘레는 그리지 않습니다.

    계측값은 이 그림이 아니라 원본 해상도의 라벨에서 잽니다. 이 함수는 어떤 계측값도 바꾸지 않습니다.

    돌려주는 값: uint8 RGB 새 배열. 'overlay' 와 쓸 안내가 없는 'below' 는 (H, W, 3), 쓸 안내가 있는 'below' 는
    (H + 여백 높이, W, 3)(위쪽 H 행이 사진).
    """
    _check_rgb(rgb)
    height, width = rgb.shape[:2]
    lab = _check_labels(labels, (height, width))
    if not isinstance(alpha, _numbers.Real) or isinstance(alpha, bool) or not (0.0 <= float(alpha) <= 1.0):
        raise ValueError("alpha 는 0~1 의 수여야 합니다. 받은 값: %r" % (alpha,))
    area = _check_notice_area(notice_area)
    if info is not None and not isinstance(info, dict):
        raise ValueError("info 는 None 이나 dict 여야 합니다(그림 정보를 넣을 그릇). 받은 것: %s"
                         % (type(info).__name__,))
    marks_by_label = _flags_by_label(flags)
    banner_lines = _check_banner(banner)
    if measure_lines is not None and not isinstance(measure_lines, dict):
        _check_measure_lines(measure_lines, ())         # 모양이 틀리면 그리기 전에 ValueError

    # 0) 범주 색(칠하기 전 원본에서 평균색을 셈)과 안내 배치. 'overlay' 상자 자리는 알약 자리를 정할 때 씁니다.
    legend = []
    cat = None
    if category_labels is not None:
        if category_names is None:
            raise ValueError("category_labels 를 주면 category_names(범주 이름 목록)도 주어야 합니다.")
        cat = _check_labels(category_labels, (height, width), "category_labels")
        cat_names = list(category_names)
        legend = _category_legend(rgb, cat, cat_names, category_colors, category_background, float(alpha))
    lay = None
    if banner_lines or legend:
        notes = [(name, c) for _, name, c in legend]
        if area == "overlay":
            lay = _notice_layout((height, width), banner_lines, notes)
        else:
            lay = _below_layout((height, width), banner_lines, notes)
    below_h = int(lay["height"]) if (lay is not None and area == "below") else 0

    # 사진 부분(out)은 돌려줄 배열의 위쪽 H 행입니다. 'below' 여백이 있으면 한 번에 만들어 복사를 두 번 하지 않습니다.
    if below_h:
        full = np.empty((height + below_h, width, 3), dtype=np.uint8)
        full[:height] = rgb
        out = full[:height]
    else:
        full = out = np.array(rgb, dtype=np.uint8, copy=True)

    # 1) 색 범주 지도(표본색 그대로). 안내에 이름을 쓴 범주만 칠합니다(이름 없는 색을 남기지 않음).
    if legend:
        shown = set(lay["shown_categories"])
        _paint_categories(out, cat, {i: c for j, (i, _, c) in enumerate(legend) if j in shown},
                          len(cat_names), float(alpha))

    shapes = _object_shapes(lab)
    median_d = None
    if shapes:
        median_d = 2.0 * math.sqrt(float(np.median([a for _, _, _, a in shapes])) / math.pi)
    style = qa_style((height, width), median_d, line_width)
    white_w, black_w = style["outline_white"], style["outline_black"]
    w_in, w_out = (white_w + 1) // 2, white_w // 2      # 흰 선: 물체 안 ceil(흰 / 2) + 밖 floor(흰 / 2)

    # 2) 뺀 물체: 가늘고 짧은 흰·검 점선(바깥 검은 선). 이유 알약은 6 에서 씁니다.
    tags = []                                            # (이유 글, 알약 사각형)
    if excluded is not None:
        ew, eb, edash = style["excluded_white"], style["excluded_black"], style["excluded_dash"]
        e_in, e_out = (ew + 1) // 2, ew // 2
        outlines = []                                    # (윤곽 목록, 이유 글, 알약 왼쪽 위, 경계 상자)
        if isinstance(excluded, np.ndarray):
            ex = _check_labels(excluded, (height, width), "excluded")
            for _, contours, _, _ in _object_shapes(ex):
                outlines.append((contours, None, None, None))
        else:
            pad = e_in + eb + 1                          # 점선 띠가 뺀 물체의 경계 상자를 덮지 않게 띄움
            for item in excluded:
                if not isinstance(item, dict) or "bbox" not in item:
                    raise ValueError("excluded 목록의 원소는 'bbox' 를 가진 dict 여야 합니다(pipeline 의 "
                                     "'excluded'). 받은 원소: %r" % (item,))
                x, y, w, h = (int(v) for v in item["bbox"])
                x0, y0 = max(0, x - pad), max(0, y - pad)
                x1, y1 = min(width - 1, x + w - 1 + pad), min(height - 1, y + h - 1 + pad)
                if "tag" in item:
                    tag = _check_excluded_tag(item["tag"])          # 부르는 쪽이 정한 글(예: '5 뺌')
                else:
                    tag = EXCLUDED_TAGS.get(item.get("reason"))
                corner = (x0 + pad, y0 + pad)
                ebox = (max(0, x), max(0, y), max(max(0, x), min(width - 1, x + w - 1)),
                        max(max(0, y), min(height - 1, y + h - 1)))    # 뺀 물체 경계 상자(알약을 옮길 때 기준)
                outlines.append(([_rect_points(x0, y0, x1, y1).reshape(-1, 1, 2)], tag, corner, ebox))
        whites = []
        for contours, _, _, _ in outlines:
            b = _outline_bands(contours, (height, width), e_in, e_out, eb, edash)
            _paint_bands(out, b, 4, HALO_COLOR)
            whites.append(_white_points(b))
        for w in whites:
            _paint_points(out, w, EXCLUDED_COLOR)
        tf = style["tag_font_px"]
        for _, tag, corner, ebox in outlines:
            if tag:
                tw, th, _ = _pill_size(tag, tf)
                centre = (corner[0] + tw / 2.0, corner[1] + th / 2.0)
                tags.append((tag, _pill_rect((height, width), tag, centre, tf), ebox))

    # 2b) 계측 선(measure_lines 를 줄 때만): 흰 선 + 양쪽 검은 선. 굵기는 그 물체 윤곽의 흰 선보다 가늘게
    #     (_measure_line_widths). 윤곽 아래에 그려 선 끝이 윤곽에 덮이게 합니다(선이 물체 밖으로 튀어나와 보이지 않게).
    drawn_lines = []
    if measure_lines is not None:
        areas = {k: a for k, _, _, a in shapes}
        segs = _check_measure_lines(measure_lines, areas)
        for k, p0, p1 in segs:
            if line_width is None:
                k_in, k_out, _, _ = _object_line(style, areas[k])
                ow = k_in + k_out
            else:
                ow = w_in + w_out
            mw, mb = _measure_line_widths(ow)
            drawn_lines.append((k, p0, p1, mw, mb))
        _draw_measure_lines(out, drawn_lines)

    # 2c) 부분 영역 경계(part_masks 를 줄 때만, Phase 6 재수정 F2): 계측 선과 같은 흰 선 + 양쪽 검은 선.
    #     QA 그림에는 틸블루를 쓰지 않으므로(모듈 설명) 화면의 '틸블루 35 % 채움' 대신 경계만 흰·검으로 그립니다.
    part_drawn = None
    if part_masks is not None:
        areas = {k: a for k, _, _, a in shapes}
        pieces = _check_part_masks(part_masks, areas)
        part_drawn = 0
        part_whites = []
        for k, r0, c0, m in pieces:
            if line_width is None:
                k_in, k_out, _, _ = _object_line(style, areas[k])
                ow = k_in + k_out
            else:
                ow = w_in + w_out
            mw, mb = _measure_line_widths(ow)
            sub = np.zeros((m.shape[0] + 2, m.shape[1] + 2), dtype=np.uint8)
            sub[1:-1, 1:-1] = m
            contours, _ = cv2.findContours(sub, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE,
                                           offset=(int(c0) - 1, int(r0) - 1))
            for c in contours:
                b = _outline_bands([c], (height, width), (mw + 1) // 2, mw // 2, mb, None, inner_black=mb)
                _paint_bands(out, b, 4, MEASURE_HALO_COLOR)
                part_whites.append(_white_points(b))
                part_drawn += 1
        for w in part_whites:
            _paint_points(out, w, MEASURE_LINE_COLOR)
        del part_whites

    # 3) 물체 윤곽: 모든 검은 띠를 먼저 칠하고 그다음 흰 선(주의 물체는 흰 칸만)을 칠합니다.
    #    검은 선은 흰 선 바깥에만 있습니다(DESIGN 2.4 '흰 선 2 px + 바깥 검은 선 1 px').
    #    line_width 를 주지 않았으면 물체마다 그 물체의 지름으로 선을 더 가늘게 할 수 있습니다(_object_line).
    whites = []
    for k, contours, _, area_k in shapes:
        marks = marks_by_label.get(k, ())
        dashed = SUSPECT_FLAG in marks or any(f in marks for f in CAUTION_FLAGS)
        if line_width is None:
            k_in, k_out, k_black, k_dash = _object_line(style, area_k)
        else:
            k_in, k_out, k_black, k_dash = w_in, w_out, black_w, style["dash"]
        b = _outline_bands(contours, (height, width), k_in, k_out, k_black, k_dash if dashed else None)
        _paint_bands(out, b, 4, HALO_COLOR)
        whites.append(_white_points(b))
    for w in whites:
        _paint_points(out, w, OUTLINE_COLORS["normal"])
    del whites

    # 4) 알약 자리: 물체를 다 가리지 않게, 알약끼리('overlay' 는 상자와도) 겹치지 않게(_place_labels).
    stats = {}
    tags, pills = _place_labels(lab, shapes, marks_by_label, numbers, style, tags,
                                lay if area == "overlay" else None, stats)

    # 5) 'overlay' 안내 상자(주의 줄 + 범주 이름)
    if area == "overlay" and lay is not None:
        _draw_notice(out, lay)
    # 5b) 분리 의심 '?' 알약의 지시선(흰 선 + 바깥 검은 선, 검증 VR-03). 알약은 그 위에 그립니다.
    for leader in stats.get("leaders", []):
        _draw_leader(out, leader)

    # 6) 알약: 뺀 물체 이유 → 번호 → 분리 의심. 알약끼리 겹치지 않고 'overlay' 상자와도 겹치지 않습니다.
    drawn = []
    for text, rect in tags:
        if rect is not None:
            drawn.append((text, rect, "tag"))
    for text, rect, suspect in pills:
        if rect is not None and not suspect:
            drawn.append((text, rect, "number"))
    for text, rect, suspect in pills:
        if rect is not None and suspect:
            drawn.append((text, rect, "suspect"))
    for text, (x, y, w, h, f), _ in drawn:
        _draw_pill(out, text, (x + w / 2.0, y + h / 2.0), f)

    # 7) 'below' 여백(사진 아래 흰 바탕의 주의 줄 + 범주 이름)
    if below_h:
        _draw_below(full[height:], lay)

    if info is not None:
        info.clear()
        info.update({
            "notice_area": area,
            "notice_height": below_h,
            "notice_box": lay["box"] if (lay is not None and area == "overlay") else None,
            "notice_drawn": True if lay is None else bool(lay["drawn"]),
            "notice_rows": [] if lay is None else [(r["kind"], r["text"]) for r in lay["rows"]],
            "hidden_cautions": 0 if lay is None else int(lay["hidden"]),
            "hidden_categories": 0 if lay is None else int(lay["hidden_categories"]),
            "notice_font_px": None if lay is None else lay["font_px"],
            "pills": [(t, tuple(int(v) for v in r), kind) for t, r, kind in drawn],
            "pills_moved": stats.get("moved", 0),
            "pills_beside": stats.get("beside", 0),
            "pills_shrunk": stats.get("shrunk", 0),
            "pills_far": stats.get("far", 0),
            "pills_unplaced": list(stats.get("unplaced", [])),
            "pills_leader": stats.get("leader", 0),
            "suspect_shrunk": stats.get("suspect_shrunk", 0),
            "leaders": [(t, (int(math.floor(p0[0])), int(math.floor(p0[1])), int(math.floor(p1[0])),
                             int(math.floor(p1[1]))), int(wt), int(bk))
                        for t, p0, p1, wt, bk, _ in stats.get("leaders", [])],
            "measure_lines": [(k, (p0, p1), int(mw), int(mb)) for k, p0, p1, mw, mb in drawn_lines],
        })
        if part_drawn is not None:
            info["part_outlines"] = int(part_drawn)
    return full


def notice_plan(shape, banner=None, category_names=(), notice_area="below"):
    """draw_qa 가 안내(주의 줄·범주 이름)를 어떻게 쓸지 그리지 않고 알려 줍니다.

    shape          : 사진의 (높이, 너비[, 3]).
    banner         : draw_qa 의 banner 와 같습니다(문자열 하나 또는 목록, None).
    category_names : 안내에 쓸(칠할) 범주 이름 목록. draw_qa 는 배경 범주(category_background)를 빼고, 표본색이
                     있거나 픽셀이 있는 범주만 씁니다(alpha = 0 이면 하나도 쓰지 않음). 그 이름들을 같은 순서로
                     넣으면 draw_qa 와 같은 배치가 나옵니다.
    notice_area    : 'below' 또는 'overlay'(draw_qa 와 같음).

    돌려주는 값: {'notice_area', 'height'('below' 여백 높이 px. 'overlay' 나 쓸 것이 없으면 0),
                 'box'('overlay' 상자 (x0, y0, x1, y1) 또는 None), 'drawn'(쓸 안내가 있을 때 그리는가. 쓸 것이 없으면
                 True), 'rows'([(줄 종류, 글)]), 'hidden'(접은 주의 수), 'hidden_categories'(접어서 칠하지 않을 범주
                 수), 'shown_categories'(이름을 쓸 범주의 category_names 안 순번), 'font_px'(안내 글자 크기 또는 None)}.
    """
    area = _check_notice_area(notice_area)
    height, width = int(shape[0]), int(shape[1])
    if height <= 0 or width <= 0:
        raise ValueError("shape 은 (높이, 너비) 양의 정수여야 합니다. 받은 값: %r" % (tuple(shape),))
    lines = _check_banner(banner)
    if isinstance(category_names, str):
        category_names = [category_names]
    cats = [(str(name), NOTICE_TEXT_COLOR) for name in (category_names or ())]
    if not lines and not cats:
        return {"notice_area": area, "height": 0, "box": None, "drawn": True, "rows": [], "hidden": 0,
                "hidden_categories": 0, "shown_categories": [], "font_px": None}
    if area == "overlay":
        lay = _notice_layout((height, width), lines, cats)
    else:
        lay = _below_layout((height, width), lines, cats)
    return {
        "notice_area": area,
        "height": int(lay["height"]) if area == "below" else 0,
        "box": lay["box"] if area == "overlay" else None,
        "drawn": bool(lay["drawn"]),
        "rows": [(r["kind"], r["text"]) for r in lay["rows"]],
        "hidden": int(lay["hidden"]),
        "hidden_categories": int(lay["hidden_categories"]),
        "shown_categories": list(lay["shown_categories"]),
        "font_px": lay["font_px"],
    }


def notice_height(shape, banner=None, category_names=()):
    """'below' 에서 draw_qa 가 사진 아래에 덧붙일 흰 여백의 높이(px). 쓸 안내가 없으면 0 입니다.

    draw_qa(..., notice_area='below') 가 돌려주는 배열의 높이 = shape[0] + 이 값입니다. 인자는 notice_plan 과 같습니다.
    """
    return notice_plan(shape, banner, category_names, "below")["height"]


def make_preview(rgb, max_side):
    """화면에 보여 줄 축소본을 만듭니다(긴 변이 max_side px 이하가 되게, 가로세로 비율 유지).

    긴 변이 이미 max_side 이하이면 원본과 같은 값의 복사본을 돌려줍니다. 줄일 때는 cv2.INTER_AREA
    (넓이 평균)를 쓰고, 새 크기는 반올림하되 1 px 보다 작아지지 않게 합니다.

    축소본은 보기 위한 것입니다. 계측(형태, 색 범주 비율, 평균 색)은 언제나 원본 해상도의 영상과 라벨에서
    합니다(SPEC 3장). 축소본에서 잰 값은 원본과 다릅니다.

    rgb      : (H, W, 3) uint8. 바꾸지 않습니다.
    max_side : 1 이상의 정수.
    돌려주는 값: (h, w, 3) uint8 새 배열.
    """
    _check_rgb(rgb)
    if isinstance(max_side, bool) or not isinstance(max_side, _numbers.Integral) or max_side < 1:
        raise ValueError("max_side 는 1 이상의 정수(px)여야 합니다. 받은 값: %r" % (max_side,))
    height, width = rgb.shape[:2]
    long_side = max(height, width)
    if long_side <= max_side:
        return np.array(rgb, copy=True)
    factor = max_side / float(long_side)
    new_w = max(1, min(int(max_side), int(round(width * factor))))
    new_h = max(1, min(int(max_side), int(round(height * factor))))
    return cv2.resize(np.ascontiguousarray(rgb), (new_w, new_h), interpolation=cv2.INTER_AREA)
