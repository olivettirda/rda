# 참고 문헌

> 이 파일은 초안(뼈대)이다. 2026-12-10 SG 방식 작업 때 만들었다(docs/DECISIONS.md 2026-12-10 추천 9, 근거는 `docs/검토_SG명세_2026-12-10.md` 부록 B).
> 원래 묶음의 `docs/REFERENCES.md`는 받지 못했다(`00_README_작업요약.md` 2026-12-07).
> 그래서 아래 표는 **지금 저장소의 문서가 실제로 쓰는 번호**를 모으고, 그 번호가 붙은 문장에서 알 수 있는 것만 적었다.
> '출처' 칸이 `받아야 함`인 행은 서지 정보를 지어내지 않았다. 원래 파일을 넣어 주시면 이 뼈대를 버리고 그 파일에 G1 보강과 G7 추가만 하면 된다.
> 절 이름(A, B, …)은 원래 파일의 것을 알 수 없다. 추가 명세 10장이 'B'에 G1·G7 이 있다고 적은 것만 확인된다. 아래 절 나눔은 번호의 머리글자에 맞춘 임시 구분이다.

번호 규칙: 본문에서 `[G1]`처럼 쓴다. '확인 범위'에는 전문을 읽었는지, 초록만 읽었는지, 해당 문장만 확인했는지 적는다.

## S. ImageJ

| 번호 | 출처 | 확인 범위 | 쓰인 곳 |
|---|---|---|---|
| S1 | 받아야 함(ImageJ 문서로 보임) | 모름 | SPEC 4장 "정의식은 ImageJ 문서와 소스에서 확인했다", SPEC 5.2 "자동 임계값 방법이 17가지" |
| S4 | 받아야 함(ImageJ 소스로 보임) | 모름 | SPEC 4장(같은 문장) |

## G. 종자 형태 계측 도구 (추가 명세 10장이 말한 'B' 절로 보임)

| 번호 | 출처 | 확인 범위 | 쓰인 곳 |
|---|---|---|---|
| G1 | Tanabata T, Shibaya T, Hori K, Ebana K, Yano M (2012) SmartGrain: high-throughput phenotyping software for measuring seed shape through image analysis. Plant Physiol 160:1871–1880. https://doi.org/10.1104/pp.112.205120 | 전문(2026-12-09) | SPEC 4.1(SG 정의: 길이 = 윤곽점 두 개 사이 최대 거리, 폭 = 길이 선분에 수직인 가장 긴 선분), 5.4(겹친 종자는 분석에서 뺀다), 14장(600 dpi TIFF, 유리 위에 고르게 펴 놓음), 추가 명세 전체 |
| G2 | 받아야 함(GrainScan 논문으로 보임) | 모름 | SPEC 4.1(적합 타원), 6장(컬러 기준판 보정), 14장(300 dpi, 검은 판지·무광 검정 상자) |
| G3 | 받아야 함(SeedExtractor 논문으로 보임) | 모름 | SPEC 4.1(적합 타원), 14장(600 dpi, 12.7 mm 기준 테이프) |
| G7 | Tanabata T, Yamada T, Shimizu Y, Shinozaki Y, Kanekatsu M, Takano M (2010) Development of automatic segmentation software for efficient measurement of area on the digital images of plant organs. Hort Res (Japan) 9:501–506. https://doi.org/10.2503/hrj.9.501 | 초록만(OpenAlex 기록의 일본어 초록. 전문은 읽지 않음) | 추가 명세 2장·6장(SmartGrain의 물체 분리는 이 논문의 분할법. 사용자가 임계값을 정하지 않는다) |

G1 에서 이 프로젝트가 쓰는 내용(본문 PDF 10쪽 전문에서 확인. 보충 자료 S1~S3 는 보지 않음. 쪽수는 학술지 쪽수)
- 처리 순서(1872쪽, 그림 1D): 영상 읽기 → 1-bit 변환 → 까락·지경 제거 → 윤곽 검출과 AS·PL·CG → 길이 축과 L → 폭 축과 W·IS → LWR·CS·DS.
- 물체 분리(1872쪽): 24-bit 색 영상을 G7 의 분할법으로 1-bit 로 바꾼다. 조명에 강하고 사용자가 임계값을 정할 필요가 없다고 적었다.
- 까락·지경 제거(1872~1873쪽): `cvErode` 뒤 `cvDilate`. 요소와 횟수는 본문에 없다. 그림 2C 는 침식 9칸 뒤 팽창 9칸이다(그림을 잰 것. 그림 설명이 'schematic'이라 단정할 수 없다).
- 윤곽·넓이·둘레(1872쪽): `cvFindContour`(논문 표기. Suzuki & Abe 1985), `cvContourArea`, `cvArcLength`. 원점은 영상의 왼쪽 위다. 함수의 인자(mode, method)는 적혀 있지 않다.
- 정의(1873쪽): CG 는 윤곽점 좌표의 평균이다(수식은 i = 0…n 의 합을 n 으로 나눈다). L 은 윤곽점 모든 쌍의 최대 거리다. W 는 L 선분에 수직인(기울기 곱 = −1) 윤곽점 쌍 선분 가운데 가장 긴 것이다. CS = 4π·AS/PL², LWR = L/W 이다. IS 는 L 선분과 W 선분의 교점(S1·S2 식)이고, DS 는 IS 와 CG 사이 거리다.
- 설정 항목(1872쪽): 종자 검출 방법, 겹침 정도, 까락·지경 제거 세기. 겹친 종자는 자동으로 찾아 분석에서 뺀다(방법은 적혀 있지 않다).
- 촬영(1879쪽): A4 평판 스캐너, 영상 보정 없이 TIFF 저장, 종자를 유리 위에 고르게 펴 놓음, 600 dpi(23.6 mm⁻¹). 애기장대만 2,400 dpi(1877쪽).
- 축척 표기: 표 II(1878쪽)는 0.04 mm/pixel(600 dpi), 0.01(2,400 dpi)이다. 고찰(1877쪽)은 0.024 mm/pixel 로 표와 다르다. 이 프로젝트는 25.4 / dpi(600 dpi 0.04233 mm/px)를 쓴다(SPEC 10장).
- 캘리퍼스와의 비교(1875~1877쪽): SmartGrain 의 길이가 조금 짧았다. 논문은 손으로 지경을 깨끗이 떼기 어려워 캘리퍼스 쪽이 길게 나왔을 수 있다고 보았다.
- 구현(1879쪽): Visual C++ 와 OpenCV(영상 입출력, 중앙값 필터, 모폴로지 연산, 윤곽 찾기, AS·PL 계산). 학술 목적에 무료.
- 분석에 쓴 값(1874~1876쪽): AS, PL, L, W, LWR, CS 여섯 가지. DS 값은 싣지 않았다.
- 구멍 메우기, 잡티 제거, 가장자리 물체 제외는 논문에 적혀 있지 않다(이 프로젝트의 SPEC 5.3 이 정한다).

※ 저자 목록의 근거: G1 은 논문 첫 쪽(Takanari Tanabata, Taeko Shibaya, Kiyosumi Hori, Kaworu Ebana, Masahiro Yano), G7 은 G1 의 인용문헌 목록(Tanabata T, Yamada T, Shimizu Y, Shinozaki Y, Kanekatsu M, Takano M (2010) … Hort Res 9: 501–506)에서 확인했다(사용자가 준 PDF 의 본문). 추가 명세의 출처 표에는 첫 저자와 연도만 있다. G7 의 DOI 는 추가 명세에 적힌 것을 옮겼고 따로 열어 보지 않았다. 논문 PDF 는 저장소에 넣지 않는다.

## E. 배(쌀눈)

| 번호 | 출처 | 확인 범위 | 쓰인 곳 |
|---|---|---|---|
| E4 | 받아야 함 | 모름 | SPEC 7장(배/배유 무게비) |
| E5 | 받아야 함 | 모름 | SPEC 7장(현미 무게에서 배가 차지하는 비율) |
| E6 | 받아야 함 | 모름 | SPEC 7장(배 길이·폭을 지표로 쓴 예) |
| E8 | 받아야 함 | 모름 | SPEC 7장(옥수수 배 영역 딥러닝 분할) |
| E9 | 받아야 함 | 모름 | SPEC 7장(micro-CT 내부 구조 정량) |
| E11 | 받아야 함 | 모름 | SPEC 7장(국내 품종 보고: 현미 중 쌀눈 비율과 쌀눈 무게) |

## C. 색·면적 비율

| 번호 | 출처 | 확인 범위 | 쓰인 곳 |
|---|---|---|---|
| C1 | 받아야 함 | 모름 | SPEC 14장(심복백 정도 = 낟알 투영 면적 대비 백색부 투영 면적) |
| C2 | 받아야 함 | 모름 | SPEC 14장(투과 조명판 위에서 백색부 면적) |
| C5 | 받아야 함 | 모름 | SPEC 14장(평판 스캐너로 병반 면적률) |
| C8 | 받아야 함(Easy Leaf Area 로 보임) | 모름 | SPEC 10장(붉은 기준 사각형의 픽셀 수로 면적 환산) |

## T. 줄기·조직

| 번호 | 출처 | 확인 범위 | 쓰인 곳 |
|---|---|---|---|
| T1 | 받아야 함 | 모름 | SPEC 14장(염색 절편을 색상(hue)으로 목질화·비목질화 조직 구분) |

## K. Claude Code 공식 문서

| 번호 | 출처 | 확인 범위 | 쓰인 곳 |
|---|---|---|---|
| K1 | 받아야 함 | 모름 | PROMPTS.md 1장(권고 세 줄, `/clear`, `/rewind`, `/effort`, `/context all`) |
| K2 | 받아야 함 | 모름 | PROMPTS.md 1장(CLAUDE.md 권장 200줄 미만, 지침은 강제되지 않음) |
| K3 | 받아야 함 | 모름 | PROMPTS.md 1장(편집 차단 규칙) |
| K4 | 받아야 함 | 모름 | PROMPTS.md 1·2장(Plan 모드, 데스크톱 앱 Code 탭) |
| K5 | 받아야 함 | 모름 | PROMPTS.md 2장(Git for Windows 없이도 동작) |

## O. 라이브러리 문서

| 번호 | 출처 | 확인 범위 | 쓰인 곳 |
|---|---|---|---|
| O1 | OpenCV 문서, Eroding and Dilating. https://docs.opencv.org/3.2.0/db/df6/tutorial_erosion_dilatation.html | 주소는 이 환경에서 열리지 않아 보지 못함. 동작은 이 PC 의 cv2 5.1.0 에서 확인(요소를 주지 않으면 3 × 3 정사각형과 결과가 같음, 내장 설명문도 같음) | 추가 명세 4장(`rect` 요소), 6장 |

## W. Windows

| 번호 | 출처 | 확인 범위 | 쓰인 곳 |
|---|---|---|---|
| W1 | 받아야 함(추가 명세 6장이 인용하지만 그 문서의 출처 표에 없다. Windows 한글 경로에서 `cv2.imread`·`cv2.imwrite` 실패에 대한 근거로 보임) | 모름 | 추가 명세 6장, CLAUDE.md '함정' |

## P. 법률·배포 조건

| 번호 | 출처 | 확인 범위 | 쓰인 곳 |
|---|---|---|---|
| P1 | 법률신문 2026-11-05, 법무법인 세종 "AI 리버스 엔지니어링(REA)과 ArtCraft 사례로 살펴보는 저작권법적 쟁점". https://www.lawtimes.co.kr/news/articleView.html?idxno=228943 | 추가 명세가 적은 요지. 원문은 확인하지 못함 | 추가 명세 9장(SmartGrain 은 실행만 하고 내부를 분석하지 않는다) |
| P2 | 저작권법 제101조의3 제1항 제6호, 제101조의4 | 추가 명세가 적은 것(2014-07-01 시행본의 조문 요지). 원문은 확인하지 못함. 현행 조문은 국가법령정보센터에서 확인한다 | 추가 명세 9장 |
| P3 | SmartGrain 배포 페이지. https://www.kazusa.or.jp/kazusalab/smartgrain.html | 추가 명세가 적은 것(저작권 표기, 프리웨어, 1.3판 2018-07-05). 이 환경에서는 열리지 않아 다시 확인하지 못함. 이용약관 전문은 확인하지 못함. 논문의 표현은 '학술 목적에 무료'(1879쪽) | 추가 명세 9장, 12장 |

P1 과 P2 는 법률 자문이 아니다. 프로그램을 기관 밖에 배포하거나 공개하기 전에 기관의 지식재산 담당에게 확인한다.

## R. 쌀 품질 규격(싸라기의 정의)

2026-12-22(Phase 10) 더함. 물체 표시 '싸라기 의심'(`short_piece`)의 길이 기준 0.75 의 근거다(docs/SPEC.md 5.6).

| 번호 | 출처 | 확인 범위 | 쓰인 곳 |
|---|---|---|---|
| R1 | Codex Alimentarius Commission. Standard for Rice, CXS 198-1995(1995 채택, 2019 개정. 사본 표지의 기록). 공식 파일: https://www.fao.org/input/download/standards/61/CXS_198e.pdf | 공식 파일은 이 작업 환경에서 열리지 않아 원문을 확인하지 못했다(2026-12-22). 웹 검색으로 찾은 사본 두 가지(https://ricenewstoday.com/wp-content/uploads/2023/08/CXS_198e.pdf , https://www.scribd.com/document/500487877/STANDARD-FOR-RICE)의 검색 발췌에서, 부속서(Annex)의 깨진 낟알 정의를 읽었다: head rice 는 길이가 해당 완전한 낟알 평균 길이의 3/4 이상인 낟알(사본의 번호 4.1.1), large broken kernel 은 3/4 미만 1/2 초과, medium broken kernel 은 1/2 이하 1/4 초과인 조각. 절 번호는 사본의 것이고 원문과 대조하지 않았다 | SPEC 5.6, `plantimg/pipeline.py` 의 `SHORT_PIECE_FERET_RATIO` 설명 |
| R2 | 농림축산식품부 고시 「쌀 등급 및 단백질함량 기준」(양곡관리법 제20조의2, 같은 법 시행규칙 제7조의3 [별표 4]에 따른 쌀 등급 표시 기준) | 고시 원문은 확인하지 못했다. 검색 발췌로 본 고시 번호와 날짜는 제2023-44호(2023.7.3.)이고, 이름은 발췌대로 '단백질함량'(붙여 씀)으로 적는다(농림축산식품부 보도자료와 정책브리핑 https://m.korea.kr/briefing/pressReleaseView.do?newsId=156611217 의 검색 발췌, 2026-12-22 재수정 V1-V1-05. 원문 미확인. 그 뒤 다시 개정됐는지는 모른다). 농림축산식품부 보도자료(https://www.mafra.go.kr/bbs/home/792/569179/artclView.do)와 기사(https://www.etoday.co.kr/news/view/2262202)의 검색 발췌에서 싸라기를 '완전한 낟알 평균 길이의 4분의 3 미만인 낟알'로 적은 것을 읽었다(2026-12-22). 등급별 싸라기 허용 비율 개정은 이 프로그램과 관계없어 옮기지 않았다 | SPEC 5.6 |

- 두 정의 모두 '완전한 낟알의 평균 길이'를 기준으로 삼는다. 이 프로그램은 그 평균 대신 사진 한 장 안 기준 물체의 최대 지름(Feret) 중앙값을 쓴다(근사. SPEC 5.6).
- 두 출처 모두 확인 범위가 검색 발췌라, 논문·보고서에 인용하실 때는 원문을 확인해 주십시오.

## X. 검증에 쓴 공개 자료

2026-12-21(Phase 9b) 더함. 대조 결과는 `docs/검증기록.md` 1장에 있다.

| 번호 | 출처 | 확인 범위 | 쓰인 곳 |
|---|---|---|---|
| X1 | Xu J (2025) GrainShape: A landmark-annotated image dataset of japonica rice grains for geometric morphometric analysis. Data in Brief 61:111781. https://doi.org/10.1016/j.dib.2025.111781 | 서지(제목, 저자, 권, 논문 번호, doi)와 초록을 OpenAlex 기록(W4411196884)에서 확인(2026-12-21). 본문은 읽지 않았다 | 검증기록 1장, 사용법 17장, SPEC 15장 |
| X2 | Xu J (2025) GrainShape(자료, Zenodo 판 v2, 2025-05-26). https://doi.org/10.5281/zenodo.15515366. 이용 허락 CC BY 4.0 | Zenodo 기록과 내려받은 자료(사진 231장, 표점 표, 원저자 표)를 대조 작업(2026-12-21)에서 읽었다. 자료에 든 원저자 스크립트는 글로만 읽고 실행하지 않았다 | 검증기록 1장(그림 `docs/img/thin_strength.png` 포함), 사용법 17장, SPEC 15장 |

- 초록은 장면마다 30 mm 자와 인쇄한 기준표가 있다고 적었지만, 내려받은 사진 231장에서는 보이지 않았다(검증기록 1.1).
- 저장소 문서에 옮긴 숫자는 이 자료를 이 프로그램으로 잰 값이다. 옮길 때는 X1·X2 를 함께 적는다(CC BY 4.0 의 출처 표시).

## 디자인 관련 출처

`docs/DESIGN.md` 부록 A 에 따로 있다(Apple HIG, Pretendard, WCAG 2.2). 여기에 옮기지 않는다.
