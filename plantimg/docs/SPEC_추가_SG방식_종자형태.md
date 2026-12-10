# 추가 명세: SG 방식 종자 형태 계측과 까락·지경 제거

`docs/`에 두고 `docs/SPEC.md`와 함께 읽는다. 적용은 11장의 프롬프트를 Claude Code에 붙여 넣어 시작한다.
SG는 SmartGrain 논문의 정의를 뜻한다. [G1]은 `docs/REFERENCES.md`의 그 논문이다([Tanabata 2012](https://doi.org/10.1104/pp.112.205120)).
작성 2026-12-09. 이 문서의 수치와 코드는 Python 3.13.18, NumPy 2.5.3, OpenCV 5.0.0, SciPy 1.18.1에서 실행해 확인했다.
2026-12-10 에 검토(`docs/검토_SG명세_2026-12-10.md`)와 사용자 결정(`docs/DECISIONS.md` 2026-12-10)에 따라 이 문서 안에서 고쳤다. 고친 곳은 끝의 '고친 곳(2026-12-10)'에 있고, 받은 그대로의 원문은 커밋 2e23b40 에 있다. 7장·8장의 코드는 한 글자도 고치지 않았다.

## 1. 무엇을 더하는가

| 더하는 것 | 내용 |
|---|---|
| SG 방식 계측 | 논문[G1]의 정의로 값 7개를 잰다: 길이, 폭, 장폭비, 넓이, 둘레, 원형도, 교점–중심 거리. 결과표에는 교점–중심 거리를 뺀 여섯을 `SG_` 열로 표 맨 끝에 더한다(종자 레시피만) |
| 까락·지경 제거 | 물체 분리 후처리의 맨 앞에 침식 → 팽창 단계를 더한다(정조용, 기본 끔) |

더하는 이유
- SPEC 4.1은 Feret·MinFeret를 'SmartGrain 계열 자료와 비교'에 맞는 정의로 적었다. 길이는 같은 개념이지만 폭은 정의가 다르고, 넓이·둘레는 재는 기준이 달라 값이 어긋난다(5장). SmartGrain으로 잰 자료와 나란히 놓으려면 같은 정의로 잰 열이 따로 있어야 한다.
- SPEC 2장은 정조에서 까락·지경 제거가 필요한지만 묻고 방법은 정하지 않았다.

바꾸지 않는 것: `measure_objects`와 기존 열, `tests/golden`, `tests/fixtures`, 지금 되는 화면 동작. `SG_` 열이 ImageJ 정의 열과 값이 다른 것은 의도된 차이다.

보장하는 범위: 논문에 적힌 정의를 따른다는 것까지다. SmartGrain 프로그램이 내는 숫자와 같은지는 확인하지 못했다. 그것은 9장의 대조로만 확인할 수 있다.

## 2. 논문에 적힌 것과 적히지 않은 것

| 단계 | 논문[G1]에 적힌 것 | 적히지 않은 것 | 이 명세의 선택 |
|---|---|---|---|
| 물체 분리 | 색 영상을 흑백(1-bit)으로 바꾼다. 방법은 다른 논문[G7]의 분할법이고, 사용자가 임계값을 정할 필요가 없다고 한다 | 분할법의 세부 | SG 전용 분리를 만들지 않는다. SPEC 5장의 물체 분리를 그대로 쓴다 |
| 까락·지경 제거 | OpenCV의 `cvErode` 뒤 `cvDilate`(1872쪽). 세기는 설정 항목이다. 그림 2C는 침식 9칸 뒤 팽창 9칸이고, 그림 2D의 잘린 끝은 위·아래가 같은 폭으로 평평하다 | 요소의 모양과 크기, 반복 횟수. 본문에는 없다. 그림은 3 × 3 정사각형을 9번 쓴 것과 맞지만, 그림을 잰 추정이다 | 4장 |
| 윤곽 | `cvFindContour`(논문 표기. Suzuki–Abe 경계 추적)로 물체마다 윤곽점 P_i(i = 0…n)를 얻는다. 원점은 영상의 왼쪽 위다 | 바깥 윤곽만 얻는지(mode), 윤곽점을 모두 쓰는지 꼭짓점만 쓰는지(method) | 바깥 윤곽만 얻고 점은 모두 쓴다. 꼭짓점만 쓰면 넓이·둘레·길이·폭은 같지만 CG가 평균 1.33 px, 최대 2.97 px 움직이고, 교점도 움직여 DS가 −0.96~+11.39 px 달라졌다(타원 36방향) |
| 넓이, 둘레 | `cvContourArea`, `cvArcLength` | 없음 | 같은 함수 |
| CG | 윤곽점 좌표의 평균. 수식은 i = 0…n의 합을 n으로 나눈다고 적혀 있다 | 점이 n + 1개인데 n으로 나누는 것이 표기 실수인지 | 산술평균으로 읽는다(넓이 중심이 아니다). 글자 그대로면 영상 안 위치에 따라 값이 달라진다 |
| 길이 | 윤곽점 모든 쌍의 거리 가운데 최댓값 | 같은 길이의 쌍이 여럿일 때 | 3장 규칙 1 |
| 폭 | 윤곽점 두 개를 이은 선분 가운데 길이 선분에 수직인 것(두 기울기의 곱 = −1) 중 가장 긴 것 | 정수 좌표에서 '정확히 수직'을 어떻게 다루는지, 길이 선분이 수평·수직일 때(수식의 분모가 0), 폭 선분이 길이 선분과 만나야 하는지 | 3장 규칙 2 |
| 교점, DS | 길이 선분과 폭 선분의 교점(IS), IS와 CG 사이 거리 | 폭이 최대인 곳이 여럿일 때 | 3장 규칙 3 |
| 겹친 종자 | 자동으로 찾아 분석에서 뺀다. 정도는 사용자가 정한다 | 찾는 방법 | 자동으로 빼지 않는다. SPEC 5.4대로 표시하고 사용자가 뺀다 |
| 축척 | 600 dpi 스캔(방법 절은 23.6 mm⁻¹로 적었다). 표 II는 0.04 mm/pixel(2,400 dpi는 0.01), 고찰은 0.024 mm/pixel로 서로 다르다 | 프로그램이 mm로 바꿀 때 곱하는 값 | 25.4 / dpi(SPEC 10장). 600 dpi면 0.04233 mm/px이고, 방법 절의 23.6 mm⁻¹와 같다 |
| 중앙값 필터 | OpenCV로 처리한 일의 목록에 들어 있다 | 어느 단계에 쓰는지 | 쓰지 않는다 |

## 3. 정의

물체 하나의 바깥 윤곽을 점 P_i = (x_i, y_i)로 둔다. 좌표는 픽셀 중심(정수)이고, 경계 위의 픽셀을 줄이지 않고 모두 점으로 쓴다(8-연결).

| 키 | 결과표 열 이름 | 정의 |
|---|---|---|
| `SG_AS` | `면적_SG_mm2` | 윤곽점을 차례로 이은 다각형의 넓이. 물체 안의 구멍은 채워서 센다 |
| `SG_PL` | `둘레_SG_mm` | 같은 다각형의 둘레 |
| `SG_L` | `길이_SG_mm` | 윤곽점 두 개 사이 거리의 최댓값. 그 두 점을 이은 것이 길이 선분이다 |
| `SG_W` | `폭_SG_mm` | 길이 선분에 수직인 직선으로 윤곽 다각형을 잘랐을 때 생기는 단면(가장 바깥 두 교점 사이) 가운데 가장 긴 것 |
| `SG_LWR` | `장폭비_SG` | SG_L / SG_W |
| `SG_CS` | `원형도_SG` | 4π × SG_AS / SG_PL² |
| `SG_DS` | (결과표에 넣지 않음) | IS와 CG 사이 거리. IS는 길이 선분과 폭 선분의 교점, CG는 윤곽점 좌표의 산술평균 |

규칙
1. 길이가 같은 점 쌍이 여럿이면, 쌍마다 (y, x)가 작은 점을 앞에 두고 (y0, x0, y1, x1)이 사전순으로 가장 앞선 쌍을 고른다.
2. 폭은 좌표를 길이 방향 u와 수직 방향 v로 옮겨 구한다. 단면의 길이 v_max(u) − v_min(u)는 이웃한 꼭짓점의 u 사이에서 일차식이므로, 꼭짓점의 u에서만 계산해 가장 큰 값을 고르면 된다. u와 v는 길이 L을 곱한 정수(U = Δx·Lx + Δy·Ly, V = −Δx·Ly + Δy·Lx)로 계산해 반올림 차이가 생기지 않게 한다.
3. 단면이 가장 긴 위치가 여럿이면 그 위치들의 평균에 가장 가까운 곳을, 그래도 같으면 U가 작은 곳을 고른다. IS는 길이 선분 위의 그 위치다.
4. 잴 수 없는 물체(윤곽점 3개 미만, 넓이 0, 길이 0)의 값은 NaN이다.
5. 단위는 SPEC 4.4를 따른다. QA 그림용 좌표는 픽셀이고 OpenCV 방식(정수 = 픽셀 중심)이다. ImageJ 방식 `X`, `Y`와는 반 픽셀 다르다.

논문과의 관계
- 폭: 논문의 수식은 윤곽점 두 개를 이은 선분 가운데 기울기 곱이 정확히 −1인 것만 고른다. 좌표가 정수라 이 조건을 글자 그대로 쓰면 맞는 쌍이 없는 낟알이 절반을 넘는다. 반장축 80·반단축 40 타원을 무작위 방향·중심으로 200개씩 그리면 그런 쌍이 하나도 없는 경우가 55.5~64.5 %였고(난수 씨앗 5개), 있는 쌍으로 잰 폭이 규칙 2의 폭의 99 % 이상인 경우는 16.0~24.5 %였다. 각도를 만드는 방법·씨앗·중심을 바꾼 64가지 조건으로 넓히면 53.5~76.0 %, 11.0~27.5 %다(2026-12-10 실행. 처음 문서의 52.0 %·27.0 %는 조건이 적혀 있지 않아 같은 숫자를 다시 내지 못했다). 맞는 쌍이 있어도 폭이 길이의 1/2, 1/3 같은 값으로만 나와 장폭비가 2, 2.5, 3으로 뭉친다. 길이 선분이 수평·수직이면 수식의 분모가 0이다. 실제 프로그램은 어떤 허용 방식을 쓸 텐데 논문에 없다. 그래서 같은 뜻을 허용 폭 없이 계산하는 규칙 2로 정했다.
- 규칙 2의 폭 선분은 끝이 윤곽점이 아니라 윤곽 다각형의 변 위에 놓일 수 있다. 허용 각 1° 안의 윤곽점 쌍으로 잰 폭보다 평균 0.13~0.26 px, 최대 0.50 px 작았다(타원 36방향, 뾰족한 낟알·비대칭 낟알 각 12방향. 2026-12-10 실행).
- 폭 선분이 길이 선분과 만나야 한다는 조건은 수식에 없다. 볼록한 물체에서는 항상 만난다. 오목한 물체에서는 만나지 않을 수 있고, 그때 IS는 물체 밖에 놓일 수 있다.
- IS는 논문의 S1·S2 식으로 구한 점과 같다.
- 규칙 3의 평균은 '같은 길이인 윤곽점들의 U 평균'이다. 같은 위치에 윤곽점이 둘이면 각각 센다.
- DS: 대칭에 가까운 물체에서는 단면 길이가 거의 같은 구간이 길어서, 교점 위치가 픽셀 한 칸의 차이로 움직인다. 타원(참값 0) 36방향(260 × 260 영상, 중심 (130.3, 129.6), 0~175° 5° 간격)에서 평균 1.55 px, 최대 3.45 px이었다(600 dpi에서 0.07, 0.15 mm). 중심의 소수부(0.1 간격 100가지)와 각도 간격(5°·10°)을 바꾼 200가지 조건에서는 평균 1.14~2.35 px, 최대 1.68~5.34 px 사이에서 움직였다(2026-12-10 실행. 처음 문서의 1.98·5.30 px는 조건이 적혀 있지 않아 같은 숫자를 다시 내지 못했다). 같은 마스크를 뒤집거나 90° 돌리기만 해도 최대 1.71 px 달라졌다. 그래서 `SG_DS`는 결과표에 넣지 않고 `measure_objects_sg`의 반환값에만 둔다(2026-12-10 결정, 추천 4. 9장 대조 뒤에 다시 정한다).

## 4. 까락·지경 제거

`remove_thin_parts(mask, iterations=N, kernel=...)`. 물체 마스크를 침식한 뒤 같은 만큼 팽창한다. 폭이 2N + 1 픽셀에 못 미치는 부분이 사라진다.

| 요소 모양 | 처리 | 성질 |
|---|---|---|
| `rect` | 3 × 3 정사각형으로 N회 침식, N회 팽창 | 논문이 이름을 든 OpenCV 함수에 요소를 주지 않았을 때의 기본 요소다[O1]. 낟알이 놓인 방향에 따라 깎이는 양이 다르다 |
| `disk` | 지름 2N + 1의 원판으로 1회 침식, 1회 팽창 | 방향의 영향이 작다. 논문에 없는 선택지다. 레시피·처리 흐름의 기본값이다(2026-12-10 결정, 12장) |

시험: 양 끝이 뾰족한 낟알 모양(길이 172, 폭 78 px. 600 dpi에서 7.28 × 3.30 mm)을 15° 간격 12방향으로 놓고 `SG_L`을 쟀다(px). 마지막 열은 같은 모양에 까락(폭 3 px)과 지경 토막(폭 7 px)을 붙였을 때다.

| 세기 N | 사라지는 폭 | `rect` 길이 평균 (방향 간 범위) | `disk` 길이 평균 (방향 간 범위) | 까락·지경 토막 |
|---|---|---|---|---|
| 0 | 없음 | 170.62 (1.12) | `rect`와 같다 | 둘 다 남는다(길이 241.5) |
| 1 | 3 px 미만 | 169.11 (2.28) | `rect`와 같다 | 까락이 끊겨 조각이 최대 7개 생긴다 |
| 2 | 5 px 미만 | 167.94 (3.63) | 168.30 (0.81) | 까락은 사라지고 지경 토막은 남는다 |
| 3 | 7 px 미만 | 166.76 (5.56) | 167.34 (1.45) | 지경 토막이 `rect`는 0°·90°에서만, `disk`는 모든 방향에서 남는다 |
| 4 | 9 px 미만 | 165.12 (7.04) | 165.97 (1.83) | 둘 다 사라진다 |
| 5 | 11 px 미만 | 163.87 (8.91) | 165.07 (0.69) | 둘 다 사라진다 |
| 6 | 13 px 미만 | 162.53 (11.05) | 163.92 (1.64) | 둘 다 사라진다 |

- 세기를 올릴수록 뾰족한 끝이 깎여 길이가 줄어든다. N = 4에서 `rect` −5.5 px, `disk` −4.6 px이다. 끝이 둥근 타원은 N = 6에서도 −0.3 px이다.
- 논문도 SmartGrain의 길이가 캘리퍼스 값보다 조금 짧았다고 적었다(1875~1877쪽)[G1]. 논문은 그 이유를 까락·지경의 자동 제거로 보았다. 손으로는 지경을 깨끗이 떼기 어려워 캘리퍼스 쪽이 길게 나왔을 수 있다는 것이다. 끝이 깎인다는 설명은 논문에 없다(그림 2D에는 양 끝이 평평하게 잘린 모습이 보인다).
- `rect`는 같은 낟알의 길이가 놓인 방향에 따라 달라진다. N = 4에서 방향 간 범위가 7.0 px(600 dpi에서 0.30 mm)이고, `disk`는 1.8 px(0.08 mm)다.
- 세기는 지우려는 부분의 폭(픽셀)으로 정한다. 폭 7 px 토막은 2N + 1 = 7인 N = 3에서 다 지워지지 않고, N = 4부터 두 모양 모두에서 지워졌다. 2N + 1이 지우려는 폭보다 한 단계 더 커야 한다.
- 세기가 약하면 까락이 끊겨 조각이 남는다(N = 1에서 최대 7개). 조각은 SPEC 5.3의 잡티 제거가 지운다.
- 이 수치는 합성 도형의 것이다. 실제 낟알에서의 크기는 `samples/`의 사진으로 확인한다(11장 완료 기준).

규칙
- 처리 순서(2026-12-10 결정. 처음 문서의 '구멍 메우기 → 까락·지경 제거 → 잡티 제거 → 가장자리 물체 제외 → (붙은 물체 분리)'를 바꿈): 까락·지경 제거 → 잡티 제거 → (붙은 물체 분리, 끄면 번호 붙이기) → 구멍 처리 → 가장자리 물체 제외 → 최소 면적 → 번호 → 계측. 까락·지경을 지운 마스크 하나로 기존 열과 `SG_` 열을 모두 잰다.
  - 까락·지경 제거는 다른 후처리보다 먼저 한다. 8-연결 조각 c 마다 c 혼자의 구멍을 메운 모양 F(c)를 열고(침식 → 팽창), c 의 픽셀 가운데 그 안에 남은 것만 둔다. 구멍은 구멍으로 남긴다. 반사광 구멍 때문에 낟알 몸통이 깎이지 않게 하려는 것이다.
  - 그 뒤의 기존 단계는 그대로 둔다. 처음 문서의 순서를 글자 그대로 만들면 까락·지경 제거를 꺼도(세기 0) 분리를 켠 결과가 지금과 달라지고(맞닿은 원 셋이 넷으로 나뉨), 네 변에 밝은 띠가 있는 스캔에서는 물체가 0개가 됐다(검토 1장).
  - 세기 0 이면 이 단계를 부르지 않는다. 결과는 이 기능을 넣기 전과 비트 단위로 같다.
  - 처리 흐름에서는 영상 밖을 배경으로 본다(조각마다 배경을 한 줄 덧대어 연다). 그래서 사진 테두리를 따라 붙은 까락도 지워진다. 7장의 `remove_thin_parts`는 코드 그대로 두었으므로 OpenCV 기본대로 영상 밖을 물체로 보고, 테두리를 따라 붙은 가는 띠가 남는다. 이 차이는 주석과 시험(`tests/unit/test_sg_shape_extra.py`, `tests/unit/test_pipeline_thin.py`)에 남겼다.
- 세기와 요소 모양은 레시피에 저장하고 `분석조건.json`에 남긴다. 사라지는 폭(px, 축척이 있으면 mm)과 이 단계에서 지운 픽셀 수, 통째로 사라진 조각 수도 남긴다. 한 실험 안에서는 바꾸지 않는다.
- 기본값은 세기 0(끔), 요소 모양 원형(`disk`)이다. 세기는 정수 0~15 다(2026-12-10 결정, 12장). 7장 `remove_thin_parts`의 인자 기본값은 코드 그대로 `kernel="rect"`이다. 정조 레시피의 세기는 정조 사진을 받은 뒤 정한다.
- 까락 제거로 갈린 낟알에는 '분리됨' 표시를 붙이지 않는다(까락으로만 이어진 두 알이 갈리는 것은 원하는 동작이다).
- 화면(화면 단계에서 만든다): 설정에 '까락·지경 제거' 세기(0~15)와 요소 모양(원형, 정사각형)을 둔다. 세기 옆에 사라지는 폭을 mm로 보여 준다((2N + 1) × mm/px). → 2026-12-10 SG 화면 단계에서 만들었다(`docs/PHASE4_PLAN.md` 23.1).

## 5. 기존 열과 무엇이 다른가

같은 마스크를 12월 7일 참조 구현의 `measure_objects`(ImageJ 정의)와 SG 방식으로 쟀다(px).

타원(반장축 80, 반단축 40) 36방향의 평균

| 항목 | SG 열 | ImageJ 정의 열 | SG − ImageJ | 참값 |
|---|---|---|---|---|
| 길이 | `SG_L` 159.60 | `Feret` 160.88 | −1.28 px (−0.80 %) | 160 |
| 폭 | `SG_W` 79.50 | `MinFeret` 80.96 | −1.46 px (−1.80 %) | 80 |
| 장폭비 | 2.008 | Feret / MinFeret 1.987, 타원 `AR` 2.000 | | 2 |
| 넓이 | `SG_AS` 9877.6 | `Area` 10052.0 | −1.74 % | 10053.1 |
| 둘레 | `SG_PL` 405.77 | `Perim.` 406.84 | −0.26 % | 387.54 |
| 원형도 | `SG_CS` 0.754 | `Circ.` 0.763 | −1.22 % | 0.841 |

- SG는 픽셀 중심을 이은 다각형을 재고(OpenCV 윤곽), ImageJ 정의는 픽셀 모서리를 따라 잰다. 그래서 길이와 폭이 1.3~1.5 px, 넓이가 1.7 % 작다.
- 둘레는 두 방식 모두 참값보다 길고(SG 4.7 %, ImageJ 5.0 %), 그만큼 원형도가 참값보다 낮다. SPEC 4.3에 적은 것과 같은 현상이다.
- (2026-12-10 덧붙임) 위 표는 타원의 중심과 각도 간격이 적혀 있지 않아 같은 숫자를 다시 내지 못했다. 260 × 260 영상, 중심 (130.3, 129.6), 0~175° 5° 간격으로 다시 내면 `SG_L` 159.66, `Feret` 160.93, `SG_W` 79.46, `MinFeret` 80.97, `SG_AS` 9879.2, `Area` 10053.6, `SG_PL` 406.01, `Perim.` 407.08 이다. 차이의 크기(길이 −1.28 px, 넓이 −1.7 %, 둘레 −0.26 %, 원형도 −1.22 %)는 표와 같다. `docs/SPEC.md` 4.1 에는 다시 낸 값을 적었다.

등쪽과 배쪽의 가장 볼록한 곳이 길이 방향으로 어긋난 낟알 모양 12방향의 평균

| 폭의 정의 | 폭 | 그 폭으로 낸 장폭비 |
|---|---|---|
| `SG_W`: 길이 선분에 수직인 가장 긴 단면 | 77.36 | 2.216 |
| `MinFeret`: 가장 좁은 캘리퍼 폭 | 78.19 | 2.209 |
| 길이 선분에 수직인 방향으로 투영한 폭(캘리퍼스로 길이 방향에 맞춰 쟀을 때) | 80.00 | |
| `Minor`: 타원 단축 | 76.80 | 2.192 |

- 모양이 비대칭일수록 단면(SG)과 투영 폭의 차이가 커진다. 이 모양에서는 2.6 px(3.4 %)다.

## 6. 제미나이 초안 코드를 실행해 본 결과

사용자가 받은 `analyze_seeds_smartgrain` 코드를 고치지 않고 정답을 아는 합성 영상에 실행했다. 오류 없이 돈다. 계측 계산식은 대부분 논문과 맞고, 그 앞 단계가 논문과 다르거나 비어 있다.

| 부분 | 코드가 하는 일 | 실행 결과 | 이 프로젝트에서 |
|---|---|---|---|
| 넓이, 둘레, 원형도, CG, 길이 | `contourArea`, `arcLength`, 윤곽점 평균, 볼록껍질에서 최대 거리 | 참조 구현과 같다(타원 36방향에서 길이 차이 최대 0.001 px) | 같은 방식을 쓴다 |
| 폭 | 길이 방향 1픽셀 구간마다 수직 좌표의 최대 − 최소 | 타원에서는 참조 구현과 평균 +0.03 px, 최대 0.27 px 차이. 101 × 41 직사각형에서는 43.45로, 수직 단면 43.08보다 0.37 px 크다(한 구간 안에서 위치가 다른 점끼리 묶여, 기울어진 변에서 폭이 부풀려진다) | 3장 규칙 2 |
| 교점, DS | 폭이 최대인 첫 구간을 교점으로 삼는다 | 타원(참값 0)에서 DS 평균 4.34 px, 최대 9.89 px(받은 코드가 없어 다시 확인하지 못함). 참조 구현은 1.98, 5.30(2026-12-10: 조건이 적혀 있지 않아 다시 내지 못함. 3장 조건에서 평균 1.55, 최대 3.45 px) | 3장 규칙 3 |
| 물체 분리 | 회색조 Otsu. 종자가 배경보다 밝다고 가정 | 밝은 배경 위 어두운 종자에서는 영상 전체를 종자 하나로 낸다(길이 = 폭 = 366.3 px). 오류는 나지 않는다 | 쓰지 않는다. SPEC 5장 |
| 까락·지경 제거 | 3 × 3 정사각형, 기본 3회 | 기본값에서 폭 7 px 지경 토막이 0°·90°에서만 남아, 같은 낟알의 길이가 방향에 따라 165.1~178.1 px(0.55 mm 차이). 까락 없는 몸통의 길이는 170.7. 1회로 낮추면 까락이 끊긴 조각 6~7개가 종자로 나온다 | 4장 |
| 붙은 종자 | 처리 없음 | 맞닿은 두 알을 한 행으로 낸다(길이 183.2, 폭 172.4, 장폭비 1.06) | SPEC 5.4. 참고로 `Solidity`는 한 알 0.981, 붙은 두 알 0.879 |
| 작은 물체 | 넓이 2.0 mm² 미만을 기본으로 버린다 | 논문 표 II의 애기장대 크기(0.44 × 0.28 mm, 2,400 dpi) 종자는 기본값에서 0행 | SPEC 5.3 잡티 제거(레시피별 최소 면적) |
| 영상 읽기, 쓰기 | `cv2.imread`, `cv2.imwrite` | 이번 시험 환경은 리눅스라 재현하지 못했다. Windows 한글 경로에서 실패할 수 있다(CLAUDE.md '함정', [W1]) | `read_image`, `write_image` |
| 가장자리 물체, 물체 번호 | 처리 없음. 번호는 윤곽이 나온 순서 | | SPEC 5.3, 라벨 번호 |
| 속도 | | 600 dpi A4 크기 영상의 낟알 300개에 1.0초(참조 구현은 마스크에서 0.7초) | 문제 없다 |

코드에 붙어 온 설명의 확인
- "구형 OpenCV의 기본 커널은 3 × 3 사각형": OpenCV 문서와 맞다[O1]. SmartGrain이 기본 요소를 썼는지는 논문에 없다.
- "가장 먼 점 쌍은 볼록껍질 위에 있다": 맞다.
- "원논문에 명세된 전처리를 그대로 구현": 맞지 않는다. 논문의 물체 분리는 색 정보를 쓰는 별도 분할법[G7]이다(임계값을 사용자가 정하지 않아도 된다고만 적혀 있다). 코드는 회색조 Otsu이고, 겹친 종자 제외와 중앙값 필터는 코드에 없다(코드를 받지 못해 2026-12-10 검토에서 다시 확인하지 못했다).

## 7. 참조 구현

`tools/reference/sg_reference.py`로 둔다(근거 자료). `plantimg/api.py`에서 `measure_objects_sg`, `remove_thin_parts` 두 함수를 내보낸다. 그대로 가져다 써도 되고 다시 써도 되지만, 다시 쓸 때는 8장의 테스트가 통과해야 한다.
붙은 물체 분리를 켠 경우에는 `labels=`에 그 라벨 영상을 넘겨 기존 열과 같은 물체 번호로 잰다.
(2026-12-10) 아래 코드는 글자 그대로 `tools/reference/sg_reference.py`에 두어 대조 기준으로 쓴다. 실제로 쓰는 코드는 `plantimg/sg.py`다(빠른 폭 계산, 입력 검사, `mask`만 줄 때 ImageJ 순서 번호). 두 코드의 값이 같은지 `tests/unit/test_sg_shape_extra.py`가 본다. 처리 흐름은 분리를 켜든 끄든 최종 라벨 영상을 `labels=`로 넘긴다.

```python
"""SmartGrain 방식 종자 형태 계측의 참조 구현.

근거: Tanabata 등 (2012) Plant Physiology 160:1871-1880 의 'Algorithm for Image Processing and
Measurement of Seed Shape Parameters' 절에 적힌 정의와 수식. 논문에 공개된 내용만으로 새로 쓴 것이며
SmartGrain 실행 파일을 분석해 얻은 것은 쓰지 않았다.

기존 measure_objects(ImageJ 정의)를 바꾸지 않는다. 같은 물체에 SG_ 로 시작하는 값을 더하는 용도다.
좌표는 OpenCV 방식(정수 좌표 = 픽셀 중심)이다.
"""
from __future__ import annotations

import math

import cv2
import numpy as np
from scipy import ndimage as ndi

__all__ = ["remove_thin_parts", "measure_objects_sg", "SG_VALUE_KEYS"]

# 결과표에 내보내는 값(길이는 mm_per_px 를 주면 mm, 넓이는 mm^2, 비율은 단위 없음)
SG_VALUE_KEYS = ("SG_AS", "SG_PL", "SG_L", "SG_W", "SG_LWR", "SG_CS", "SG_DS")


def remove_thin_parts(mask: np.ndarray, iterations: int = 0, kernel: str = "rect") -> np.ndarray:
    """까락·지경처럼 가는 부분을 지운다(침식 뒤 팽창). 논문 3단계(cvErode -> cvDilate)에 해당한다.

    iterations  세기 N. 0 이면 아무것도 하지 않는다. 폭이 2N + 1 픽셀에 못 미치는 부분이 사라진다.
    kernel      "rect": 3x3 정사각형 요소로 N 회 침식, N 회 팽창(OpenCV 함수의 기본 요소).
                "disk": 지름 2N + 1 픽셀의 원형 요소로 1 회 침식, 1 회 팽창(낟알이 놓인 방향의 영향이 작다).
    가는 부분뿐 아니라 뾰족한 끝도 조금 깎인다. 입력은 바꾸지 않고 새 bool 배열을 돌려준다.
    """
    m = np.asarray(mask).astype(bool)
    n = int(iterations)
    if n < 0:
        raise ValueError("iterations 는 0 이상이어야 합니다")
    if kernel not in ("rect", "disk"):
        raise ValueError("kernel 은 'rect' 또는 'disk' 입니다")
    if n == 0:
        return m.copy()
    src = m.astype(np.uint8)
    if kernel == "rect":
        k = np.ones((3, 3), np.uint8)
        return cv2.dilate(cv2.erode(src, k, iterations=n), k, iterations=n).astype(bool)
    yy, xx = np.ogrid[-n:n + 1, -n:n + 1]
    k = (xx * xx + yy * yy <= n * n + n).astype(np.uint8)   # 지름 2N + 1 의 원판(라이브러리 판과 무관하게 같은 모양)
    return cv2.dilate(cv2.erode(src, k), k).astype(bool)


def _length_pair(hull: np.ndarray):
    """볼록껍질 꼭짓점 가운데 가장 먼 두 점. 같은 길이의 쌍이 여럿이면 (y, x) 사전순으로 가장 앞선 쌍.

    윤곽 위 두 점 사이 최대 거리는 항상 볼록껍질 꼭짓점 사이에서 나오므로 껍질만 보면 된다.
    """
    h = hull.astype(np.int64)
    d2 = ((h[:, None, :] - h[None, :, :]) ** 2).sum(-1)
    best = int(d2.max())
    if best == 0:
        return None
    ii, jj = np.nonzero(np.triu(d2 == best, k=1))
    cands = []
    for i, j in zip(ii.tolist(), jj.tolist()):
        a, b = h[i], h[j]
        if (a[1], a[0]) > (b[1], b[0]):
            a, b = b, a
        cands.append((int(a[1]), int(a[0]), int(b[1]), int(b[0])))
    y0, x0, y1, x1 = min(cands)
    return np.array([x0, y0], np.int64), np.array([x1, y1], np.int64), best


def _widest_perpendicular_chord(U: np.ndarray, V: np.ndarray):
    """윤곽 다각형을 길이 축에 수직인 직선으로 잘랐을 때 가장 긴 단면.

    U, V 는 길이 축 방향·수직 방향 좌표에 길이 L 을 곱한 정수(반올림 오차가 없다).
    단면 길이 v_max(u) - v_min(u) 는 이웃한 꼭짓점 위치 사이에서 일차식이라
    꼭짓점의 u 에서만 재도 최댓값을 놓치지 않는다.
    최댓값이 여러 위치에서 같으면 그 위치들의 평균에 가장 가까운 곳(그래도 같으면 U 가 작은 쪽)을 고른다.
    돌려주는 값: (단면 길이 x L, U*, V_min, V_max)
    """
    n = U.size
    U2, V2 = np.roll(U, -1), np.roll(V, -1)
    lo, hi = np.minimum(U, U2), np.maximum(U, U2)
    dU = (U2 - U).astype(np.float64)
    dV = (V2 - V).astype(np.float64)
    safe = np.where(dU != 0.0, dU, 1.0)
    Uf, Vf = U.astype(np.float64), V.astype(np.float64)
    vmax = np.empty(n)
    vmin = np.empty(n)
    step = max(1, 2_000_000 // n)
    for s in range(0, n, step):
        q = U[s:s + step, None]
        hit = (lo[None, :] <= q) & (q <= hi[None, :])
        t = np.where(dU[None, :] != 0.0, (q.astype(np.float64) - Uf[None, :]) / safe[None, :], 0.0)
        vv = Vf[None, :] + t * dV[None, :]
        vmax[s:s + step] = np.where(hit, vv, -np.inf).max(axis=1)
        vmin[s:s + step] = np.where(hit, vv, np.inf).min(axis=1)
    width = vmax - vmin
    wmax = float(width.max())
    tied = np.nonzero(width >= wmax - 1e-9 * max(1.0, wmax))[0]
    centre = float(Uf[tied].mean())
    k = min(tied.tolist(), key=lambda i: (abs(float(Uf[i]) - centre), int(U[i])))
    return wmax, int(U[k]), float(vmin[k]), float(vmax[k])


def _measure_contour(cnt: np.ndarray, s: float) -> dict:
    row = {key: float("nan") for key in SG_VALUE_KEYS}
    row["SG_draw"] = None
    pts = cnt.reshape(-1, 2).astype(np.int64)
    if len(pts) < 3:
        return row
    area = float(cv2.contourArea(cnt))            # 픽셀 중심을 잇는 다각형의 넓이
    perim = float(cv2.arcLength(cnt, True))       # 같은 다각형의 둘레
    cg = pts.mean(axis=0)                         # 윤곽점 좌표의 산술평균(논문의 CG)
    pair = _length_pair(cv2.convexHull(cnt).reshape(-1, 2))
    if pair is None or area <= 0.0 or perim <= 0.0:
        return row
    p0, p1, l2 = pair
    d = p1 - p0                                   # 길이 축 벡터(정수)
    rel = pts - p0
    U = rel[:, 0] * d[0] + rel[:, 1] * d[1]       # = u * L
    V = -rel[:, 0] * d[1] + rel[:, 1] * d[0]      # = v * L
    wL, u_star, v_lo, v_hi = _widest_perpendicular_chord(U, V)
    length = math.sqrt(l2)
    width = wL / length
    df = d.astype(np.float64)
    nf = np.array([-df[1], df[0]])                # 수직 벡터(길이 L)
    isec = p0 + (u_star / l2) * df                # 길이 선분과 폭 선분의 교점(논문의 IS)
    w0 = isec + (v_lo / l2) * nf
    w1 = isec + (v_hi / l2) * nf
    row.update({
        "SG_AS": area * s * s,
        "SG_PL": perim * s,
        "SG_L": length * s,
        "SG_W": width * s,
        "SG_LWR": length / width if width > 0.0 else float("nan"),
        "SG_CS": 4.0 * math.pi * area / (perim * perim),
        "SG_DS": float(np.hypot(*(isec - cg))) * s,
        # QA 그림용 좌표(픽셀). 결과표에는 내보내지 않는다.
        "SG_draw": {
            "L": [p0.astype(float).tolist(), p1.astype(float).tolist()],
            "W": [w0.tolist(), w1.tolist()],
            "CG": cg.tolist(),
            "IS": isec.tolist(),
        },
    })
    return row


def measure_objects_sg(mask: np.ndarray, mm_per_px: float | None = None, labels: np.ndarray | None = None) -> list[dict]:
    """물체마다 SmartGrain 방식 값을 잰다.

    mask    이진 마스크. 물체는 8-연결로 묶고 cv2.connectedComponents 의 번호 순서로 돌려준다.
    labels  정수 라벨 영상(0 = 배경)을 주면 mask 대신 그 번호대로 잰다(split_touching 결과 등).
    돌려주는 dict 의 키
      label   물체 번호(1부터)
      SG_AS   넓이: 윤곽(픽셀 중심) 다각형의 넓이. 물체 안의 구멍은 채워서 센다
      SG_PL   둘레: 같은 다각형의 둘레
      SG_L    길이: 윤곽 위 두 점 사이 최대 거리
      SG_W    폭: 길이 축에 수직인 단면 가운데 가장 긴 것
      SG_LWR  장폭비 = SG_L / SG_W
      SG_CS   원형도 = 4 pi SG_AS / SG_PL^2
      SG_DS   길이·폭 선분의 교점(IS)과 윤곽점 평균(CG) 사이 거리
      SG_draw QA 그림용 좌표(픽셀): L, W 의 양 끝점, CG, IS
    잴 수 없는 물체(한 픽셀, 한 줄짜리)는 값이 NaN 이다.
    """
    if labels is None:
        m = np.asarray(mask).astype(bool)
        _, lab = cv2.connectedComponents(m.astype(np.uint8), connectivity=8)
    else:
        lab = np.asarray(labels)
    s = 1.0 if mm_per_px is None else float(mm_per_px)
    out: list[dict] = []
    for k, sl in enumerate(ndi.find_objects(lab), start=1):
        if sl is None:
            continue
        crop = np.pad((lab[sl] == k).astype(np.uint8), 1)      # 테두리 1픽셀을 비워 윤곽 추적이 잘리지 않게 한다
        cnts, _ = cv2.findContours(crop, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        cnt = max(cnts, key=cv2.contourArea) + np.array([sl[1].start - 1, sl[0].start - 1], np.int32)
        row = {"label": k}
        row.update(_measure_contour(cnt, s))
        out.append(row)
    return out
```

## 8. 완료 기준 테스트

`tests/unit/test_sg_shape.py`로 둔다. 도형을 파일 안에서 만들기 때문에 `tests/fixtures`가 필요 없다.

실행해 확인한 것(2026-12-09)
- 7장의 참조 구현: 29개 통과.
- 제미나이 코드의 계산식을 그대로 끼운 구현: 29개 가운데 13개 실패(폭과 DS의 회귀값, 직사각형의 폭, 타원 세 방향의 DS, 없는 기능).
- ImageJ 정의 값(`Feret`, `MinFeret`, `Area`, `Perim.`)을 `SG_` 열로 내보낸 구현: 19개 실패. 테스트가 두 정의를 구별한다.
- (2026-12-10 검토) 끼우는 방식에 따라 실패 수는 6장 초안 코드의 계산식을 끼운 구현 10~19개, ImageJ 정의 값을 내보낸 구현 18~21개였다. '시험이 두 정의를 구별한다'는 결론은 같다. 이 시험이 잡지 못하는 것(`SG_draw`의 값, 같은 길이 쌍의 평균, 마스크의 8-연결, 반 픽셀 좌표, 번호 순서)은 `tests/unit/test_sg_shape_extra.py`가 따로 본다.

```python
"""SG 방식 계측(measure_objects_sg)과 까락·지경 제거(remove_thin_parts)의 완료 기준 테스트.

도형은 이 파일 안에서 numpy 만으로 만든다(tests/fixtures 는 쓰지 않는다).
'회귀값'은 2026-12-09 참조 구현의 출력이다(Python 3.13.18, NumPy 2.5.3, OpenCV 5.0.0).
정의가 같으면 구현 언어가 달라도 같은 값이 나와야 한다.
"""
import math

import numpy as np
import pytest

from plantimg.api import measure_objects_sg, remove_thin_parts

KEYS = ("SG_AS", "SG_PL", "SG_L", "SG_W", "SG_LWR", "SG_CS", "SG_DS")
TOL = {"SG_AS": 1e-6, "SG_PL": 2e-3, "SG_L": 1e-6, "SG_W": 1e-6, "SG_LWR": 1e-6, "SG_CS": 2e-5, "SG_DS": 1e-6}


# ---------------------------------------------------------------- 도형
def _uv(h, w, cx, cy, angle_deg):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    th = np.deg2rad(angle_deg)
    dx, dy = xx - cx, yy - cy
    return dx * np.cos(th) + dy * np.sin(th), -dx * np.sin(th) + dy * np.cos(th)


def ellipse(h, w, cx, cy, a, b, angle_deg):
    u, v = _uv(h, w, cx, cy, angle_deg)
    return (u / a) ** 2 + (v / b) ** 2 <= 1.0


def lens(h, w, cx, cy, a, b, angle_deg):
    """양 끝이 뾰족한 낟알 모양. 길이 2a, 폭 2b."""
    u, v = _uv(h, w, cx, cy, angle_deg)
    t = u / a
    return (np.abs(t) <= 1.0) & (np.abs(v) <= b * (1.0 - t ** 2))


def asym_grain(h, w, cx, cy, a, bt, bb, skew, angle_deg):
    """등쪽과 배쪽의 가장 볼록한 곳이 길이 방향으로 어긋난 낟알 모양."""
    u, v = _uv(h, w, cx, cy, angle_deg)
    t = np.clip(u / a, -1.0, 1.0)
    base = np.maximum(1.0 - t ** 2, 0.0) ** 0.6
    return (np.abs(u) <= a) & (v <= bt * base * (1.0 + skew * t)) & (v >= -bb * base * (1.0 - skew * t))


def awned(h, w, cx, cy, a, b, angle_deg, awn_len=60.0, awn_w=3.0, ped_len=10.0, ped_w=7.0):
    """뾰족한 낟알 + 한쪽 끝의 까락(폭 3, 길이 60) + 반대쪽 끝의 지경 토막(폭 7, 길이 10)."""
    u, v = _uv(h, w, cx, cy, angle_deg)
    t = u / a
    body = (np.abs(t) <= 1.0) & (np.abs(v) <= b * (1.0 - t ** 2))
    awn = (u >= a - 6.0) & (u <= a + awn_len) & (np.abs(v) <= awn_w / 2.0)
    ped = (u <= -a + 6.0) & (u >= -a - ped_len) & (np.abs(v) <= ped_w / 2.0)
    return body | awn | ped


def one(mask, **kw):
    rows = measure_objects_sg(mask, **kw)
    assert len(rows) == 1
    return rows[0]


# ---------------------------------------------------------------- 1. 정의가 기하와 맞는가
@pytest.mark.parametrize("ang", [0, 17, 30, 45, 73, 90, 120, 163])
def test_ellipse_geometry(ang):
    """반장축 80, 반단축 40 타원: 길이 160, 폭 80, 넓이 pi*80*40."""
    r = one(ellipse(260, 260, 130.3, 129.6, 80, 40, ang))
    assert 158.5 <= r["SG_L"] <= 160.0          # 픽셀 중심 사이 거리라 참값보다 조금 짧다
    assert 78.5 <= r["SG_W"] <= 80.0
    assert abs(r["SG_LWR"] - 2.0) < 0.03
    assert 0.975 < r["SG_AS"] / (math.pi * 80 * 40) < 0.990   # 픽셀 중심 다각형이라 참값보다 작다
    assert r["SG_LWR"] == pytest.approx(r["SG_L"] / r["SG_W"], rel=1e-12)
    assert r["SG_CS"] == pytest.approx(4 * math.pi * r["SG_AS"] / r["SG_PL"] ** 2, rel=1e-12)
    assert 0.0 <= r["SG_DS"] < 6.0              # 대칭 도형의 참값은 0. 폭이 평평한 구간에서 교점이 흔들린다


def test_axis_aligned_rectangle():
    """가로 101, 세로 41 픽셀 직사각형: 길이는 대각선(픽셀 중심), 폭은 그 대각선에 수직인 가장 긴 단면."""
    m = np.zeros((80, 140), bool)
    m[20:61, 20:121] = True
    r = one(m)
    assert r["SG_L"] == pytest.approx(math.hypot(100, 40), abs=1e-9)
    assert r["SG_AS"] == pytest.approx(100 * 40, abs=1e-9)
    assert r["SG_PL"] == pytest.approx(2 * (100 + 40), abs=1e-3)
    # 대각선에 수직인 단면은 직사각형의 두 긴 변 사이를 잇는다: 40 / cos(대각선과 긴 변 사이 각)
    assert r["SG_W"] == pytest.approx(40 * math.hypot(100, 40) / 100, abs=1e-9)


# ---------------------------------------------------------------- 2. 회귀값(정의를 그대로 옮겼는지)
REGRESSION = {
    "E30": {"SG_AS": 9883.500000, "SG_PL": 406.374671, "SG_L": 159.511755, "SG_W": 79.755878, "SG_LWR": 2.000000, "SG_CS": 0.752086, "SG_DS": 0.547451},
    "E0": {"SG_AS": 9877.000000, "SG_PL": 405.705625, "SG_L": 159.201131, "SG_W": 79.099933, "SG_LWR": 2.012658, "SG_CS": 0.754072, "SG_DS": 1.588040},
    "LENS73": {"SG_AS": 8769.000000, "SG_PL": 403.303604, "SG_L": 170.496334, "SG_W": 77.403244, "SG_LWR": 2.202703, "SG_CS": 0.677479, "SG_DS": 0.154258},
    "ASYM20": {"SG_AS": 9967.000000, "SG_PL": 420.073156, "SG_L": 171.470114, "SG_W": 77.747319, "SG_LWR": 2.205479, "SG_CS": 0.709781, "SG_DS": 4.599897},
    "AWN45_rect4": {"SG_AS": 8753.500000, "SG_PL": 400.433546, "SG_L": 168.291414, "SG_W": 77.074639, "SG_LWR": 2.183486, "SG_CS": 0.686010, "SG_DS": 0.334499},
    "AWN45_disk4": {"SG_AS": 8763.500000, "SG_PL": 400.918828, "SG_L": 166.901168, "SG_W": 77.085709, "SG_LWR": 2.165138, "SG_CS": 0.685132, "SG_DS": 0.355116},
}


def _case(name):
    if name == "E30":
        return ellipse(260, 260, 130.3, 129.6, 80, 40, 30)
    if name == "E0":
        return ellipse(260, 260, 130.3, 129.6, 80, 40, 0)
    if name == "LENS73":
        return lens(420, 420, 210.2, 209.7, 86, 39, 73)
    if name == "ASYM20":
        return asym_grain(420, 420, 210.2, 209.7, 86, 44, 34, 0.30, 20)
    if name == "AWN45_rect4":
        return remove_thin_parts(awned(420, 420, 210.2, 209.7, 86, 39, 45), 4, "rect")
    if name == "AWN45_disk4":
        return remove_thin_parts(awned(420, 420, 210.2, 209.7, 86, 39, 45), 4, "disk")
    raise KeyError(name)


@pytest.mark.parametrize("name", sorted(REGRESSION))
def test_regression_values(name):
    r = one(_case(name))
    for k in KEYS:
        assert r[k] == pytest.approx(REGRESSION[name][k], abs=TOL[k]), (name, k)


# ---------------------------------------------------------------- 3. 낟알이 놓인 방향에 따라 값이 흔들리지 않는가
@pytest.mark.parametrize("maker,args", [(ellipse, (80, 40)), (lens, (86, 39))])
def test_orientation_consistency(maker, args):
    rows = [one(maker(420, 420, 210.2, 209.7, *args, ang)) for ang in range(0, 180, 15)]
    assert np.ptp([r["SG_L"] for r in rows]) < 1.5
    assert np.ptp([r["SG_W"] for r in rows]) < 1.5


# ---------------------------------------------------------------- 4. 단위 환산
def test_units():
    m = lens(420, 420, 210.2, 209.7, 86, 39, 73)
    px, mm = one(m), one(m, mm_per_px=25.4 / 600)
    s = 25.4 / 600
    for k in ("SG_PL", "SG_L", "SG_W", "SG_DS"):
        assert mm[k] == pytest.approx(px[k] * s, rel=1e-12)
    assert mm["SG_AS"] == pytest.approx(px["SG_AS"] * s * s, rel=1e-12)
    for k in ("SG_LWR", "SG_CS"):
        assert mm[k] == pytest.approx(px[k], rel=1e-12)
    assert mm["SG_draw"] == px["SG_draw"]       # 그림용 좌표는 항상 픽셀


# ---------------------------------------------------------------- 5. 물체 번호와 라벨 입력
def _three():
    m = np.zeros((300, 700), bool)
    m[20:280, 20:240] |= ellipse(260, 220, 110, 130, 60, 30, 20)
    m[20:280, 240:460] |= ellipse(260, 220, 110, 130, 70, 28, 100)
    m[20:280, 460:680] |= lens(260, 220, 110, 130, 80, 35, 160)
    return m


def test_rows_follow_label_numbers():
    m = _three()
    rows = measure_objects_sg(m)
    assert [r["label"] for r in rows] == [1, 2, 3]
    lab = np.zeros(m.shape, np.int32)
    lab[:, :240][m[:, :240]] = 9
    lab[:, 240:460][m[:, 240:460]] = 2
    lab[:, 460:][m[:, 460:]] = 5
    by_label = {r["label"]: r for r in measure_objects_sg(m, labels=lab)}
    assert sorted(by_label) == [2, 5, 9]        # 빈 번호는 건너뛰고, 번호는 준 그대로
    left = one(m[:, :240])
    for k in KEYS:
        assert by_label[9][k] == pytest.approx(left[k], abs=1e-9)


def test_position_does_not_change_values():
    a = one(np.pad(ellipse(200, 200, 100.3, 99.6, 70, 30, 40), ((0, 0), (0, 0))))
    b = one(np.pad(ellipse(200, 200, 100.3, 99.6, 70, 30, 40), ((37, 5), (11, 90))))
    for k in KEYS:
        assert a[k] == pytest.approx(b[k], abs=1e-9)


def test_object_touching_image_border():
    m = ellipse(200, 200, 100.3, 99.6, 70, 30, 40)[40:, :150]     # 위쪽과 오른쪽이 잘린 물체
    r = one(m)
    assert not math.isnan(r["SG_L"]) and r["SG_W"] > 0


# ---------------------------------------------------------------- 6. 잴 수 없는 입력
def test_degenerate_inputs():
    assert measure_objects_sg(np.zeros((10, 10), bool)) == []
    dot = np.zeros((7, 7), bool)
    dot[3, 3] = True
    r = one(dot)
    assert all(math.isnan(r[k]) for k in KEYS) and r["SG_draw"] is None
    line = np.zeros((9, 30), bool)
    line[4, 3:27] = True
    r = one(line)
    assert all(math.isnan(r[k]) for k in KEYS)


def test_input_is_not_modified_and_holes_are_filled():
    ring = ellipse(200, 200, 100, 100, 70, 50, 20) & ~ellipse(200, 200, 100, 100, 30, 20, 20)
    before = ring.copy()
    r = one(ring)
    assert np.array_equal(ring, before)
    assert r["SG_AS"] == pytest.approx(one(ellipse(200, 200, 100, 100, 70, 50, 20))["SG_AS"], abs=1e-9)


# ---------------------------------------------------------------- 7. 까락·지경 제거
@pytest.mark.parametrize("kernel", ["rect", "disk"])
def test_remove_thin_parts_basics(kernel):
    m = awned(420, 420, 210.2, 209.7, 86, 39, 30)
    before = m.copy()
    out0 = remove_thin_parts(m, 0, kernel)
    assert out0.dtype == bool and out0 is not m and np.array_equal(out0, m)
    for n in (1, 2, 4):
        out = remove_thin_parts(m, n, kernel)
        assert out.dtype == bool and out.shape == m.shape
        assert not (out & ~m).any()             # 원래 없던 픽셀이 생기지 않는다
    assert np.array_equal(m, before)            # 입력을 바꾸지 않는다
    line = np.zeros((60, 60), bool)
    line[28:31, 5:55] = True                    # 폭 3 픽셀의 선
    assert remove_thin_parts(line, 2, kernel).sum() == 0
    disc = ellipse(60, 60, 30, 30, 20, 20, 0)
    assert remove_thin_parts(disc, 3, kernel).sum() >= 0.99 * disc.sum()


def test_remove_thin_parts_rejects_bad_arguments():
    m = np.zeros((5, 5), bool)
    with pytest.raises(ValueError):
        remove_thin_parts(m, -1)
    with pytest.raises(ValueError):
        remove_thin_parts(m, 2, "cross")


@pytest.mark.parametrize("kernel", ["rect", "disk"])
def test_awn_and_pedicel_are_removed(kernel):
    """세기 4: 까락(폭 3)과 지경 토막(폭 7)이 모든 방향에서 사라지고, 길이가 까락 없는 낟알과 같아진다."""
    for ang in range(0, 180, 15):
        with_awn = awned(420, 420, 210.2, 209.7, 86, 39, ang)
        body = lens(420, 420, 210.2, 209.7, 86, 39, ang)
        assert one(with_awn)["SG_L"] > 230                      # 제거 전: 까락까지 길이에 들어간다
        rows = measure_objects_sg(remove_thin_parts(with_awn, 4, kernel))
        assert len(rows) == 1                                   # 조각이 남지 않는다
        ref = one(remove_thin_parts(body, 4, kernel))
        assert abs(rows[0]["SG_L"] - ref["SG_L"]) < 2.0
        assert abs(rows[0]["SG_W"] - ref["SG_W"]) < 1.0


def test_disk_kernel_depends_less_on_orientation():
    """뾰족한 낟알을 세기 4로 처리했을 때 방향에 따른 길이 차이: 원형 요소가 정사각형 요소보다 작다."""
    spread = {}
    for kernel in ("rect", "disk"):
        ls = [one(remove_thin_parts(lens(420, 420, 210.2, 209.7, 86, 39, ang), 4, kernel))["SG_L"] for ang in range(0, 180, 15)]
        spread[kernel] = float(np.ptp(ls))
    assert spread["disk"] < 2.5 < spread["rect"]
```

## 9. SmartGrain 실제 출력과의 대조

논문만으로는 정할 수 없는 것이 있다: 폭의 허용 방식, 침식 요소와 세기의 단위, 윤곽 함수의 인자, 중앙값 필터를 쓰는 단계, mm로 바꾸는 값, 겹친 종자 판정, 분할법. 같은 숫자가 나오는지는 SmartGrain을 실행해 낸 결과와 견줘야 알 수 있다. SmartGrain은 실행만 한다. 실행 파일을 디컴파일하거나 내부를 분석하지 않는다(출처의 [P1], [P2]).

사람이 준비할 것(`samples/`는 사람만 넣는다)

| 넣을 곳 | 내용 |
|---|---|
| `samples/smartgrain_manual/사진이름.tif` | SmartGrain에 넣은 영상 |
| `samples/smartgrain_manual/사진이름.csv` | SmartGrain이 내보낸 결과. 이름을 영상과 같게 한다 |
| `samples/smartgrain_manual/설정.txt` | SmartGrain에서 쓴 값: 종자 검출 방법과 지정한 색, 겹침 정도, 까락·지경 제거 세기, 해상도 |
| `samples/smartgrain_manual/사진이름_결과화면.png` | 종자 번호가 보이는 결과 화면 캡처 |

영상은 두 종류를 쓴다. 정답을 아는 도형 영상(아래 프롬프트의 1이 만든다)은 물체 분리의 영향 없이 계측 정의만 견주게 해 준다. 실제 스캔은 평소 쓰는 조건에서의 차이를 보여 준다.

프롬프트(`/effort high`)

```text
docs/SPEC_추가_SG방식_종자형태.md 9장의 대조를 하려고 합니다.
1) tests/unit/test_sg_shape.py 의 도형(타원 0°·30°·73°, 뾰족한 낟알, 비대칭 낟알, 까락 달린 낟알, 101 × 41 직사각형)을 어두운 배경 위 밝은 색 물체로 그려 600 dpi 정보가 든 TIFF 로 results/sg_대조용_도형/ 에 저장하고, 도형별 SG_ 값을 CSV 로 함께 저장해 주세요. 제가 이 영상을 SmartGrain 에 넣고 결과를 samples/smartgrain_manual/ 에 넣겠습니다.
2) samples/smartgrain_manual/ 에 CSV 가 있으면 열 이름, 단위, 행 수를 먼저 보여 주세요. 열의 뜻을 추측하지 말고, 모르는 열은 저에게 물어 주세요.
3) 같은 영상을 우리 프로그램으로 분석해 낟알을 짝지어 주세요. CSV 에 좌표가 있으면 좌표로, 없으면 결과 화면 캡처의 번호 위치로 짝짓습니다. 짝지을 수 없으면 그렇다고 알리고 분포(평균, 표준편차, 사분위수)만 비교합니다.
4) 요소 모양(rect, disk)과 세기 0~15 의 조합마다 길이, 폭, 장폭비, 넓이, 둘레, 원형도의 평균 차이, 차이의 표준편차, 상관계수를 표로 내 주세요. CG·DS(윤곽점을 모두 쓸 때와 꼭짓점만 쓸 때)와, SmartGrain 이 쓴 mm/px 도 함께 견줘 주세요.
5) 값을 맞추려고 계산식, 정의, 테스트를 고치지 마세요. 어느 설정이 SmartGrain 과 가장 가까운지, 남는 차이가 어디서 오는지(물체 분리, 까락·지경 제거, 폭 계산)만 보고해 주세요. 설정은 제가 정합니다.
6) SmartGrain 실행 파일은 건드리지 않습니다.
```

(2026-12-10) 1)의 도형 TIFF 와 CSV 는 `python tools/sg_shapes_tiff.py`로 만든다(결과 `results/sg_대조용_도형/`. 합성 도형이고, 까락 달린 낟알은 세기 0·2·4·6·8 × `rect`·`disk` 값도 적는다). 다시 읽은 픽셀과 dpi(600)가 맞는 것은 확인했다. SmartGrain 이 이런 두 색 합성 영상을 받아들이는지와 2)~5)는 사용자 PC 의 SmartGrain 결과가 와야 할 수 있다.

## 10. 기존 문서에 반영할 곳

| 파일 | 장 | 고칠 내용 |
|---|---|---|
| `docs/SPEC.md` | 2 | '길이·폭의 기본 정의' 선택지에 SG를 더한다. '종자 상태'가 정조이면 까락·지경 제거의 세기와 요소 모양을 정한다고 적는다 |
| `docs/SPEC.md` | 4.1 | 정의를 넷으로 고친다. SG 행을 더한다(길이 `SG_L`, 폭 `SG_W`, 열 이름 `장폭비_SG`, 쓰임: SmartGrain으로 잰 자료와 비교). Feret 행의 쓰임에서 'SmartGrain 계열 자료와 비교'를 뺀다. 이 문서 5장의 차이를 옮겨 적는다 |
| `docs/SPEC.md` | 4.4 | `SG_` 열의 결과표 이름(이 문서 3장) |
| `docs/SPEC.md` | 5.3 | 후처리 표에 '까락·지경 제거' 행(종자: 정조이면 켬, 잎·줄기: 끔)과 처리 순서(이 문서 4장) |
| `docs/SPEC.md` | 8 | 공개 함수에 `measure_objects_sg`, `remove_thin_parts`를 더한다. 테스트 표에 `tests/unit/test_sg_shape.py`(29개)를 더한다 |
| `docs/SPEC.md` | 9 | '종자 형태' 레시피에 까락·지경 제거 설정과 `SG_` 열을 넣는다 |
| `docs/SPEC.md` | 11 | 열 순서에서 `SG_` 열의 자리(2026-12-10 결정: 정의 선택과 상관없이 표 맨 끝 여섯 열. 처음 문서의 '다른 정의와 나란히'를 바꿈), `SG_DS`는 결과표에 넣지 않음, `분석조건.json`에 세기와 요소 모양, QA 그림에 길이 선과 폭 선(`SG_draw`) |
| `docs/REFERENCES.md` | B | G1 행을 보강한다(넓이·둘레는 OpenCV 윤곽 함수, CG는 윤곽점 평균, 물체 분리는 별도 논문의 분할법). G7 행을 더한다(이 문서의 출처) |
| `CLAUDE.md` | 코드만 봐서는 알 수 없는 결정 | "길이·폭·장폭비는 정의가 넷(타원, Feret, 최소 외접 사각형, SG)이다"로 고친다. "`SG_` 열은 논문대로 OpenCV 윤곽 함수를 쓴다. ImageJ 정의 열과 값이 다른 것이 정상이다"를 더한다 |

2026-12-10 에 위 표를 모두 반영했다(SG 5단계). `docs/REFERENCES.md`는 원본을 받지 못해 뼈대로 새로 만들었다(원래 묶음의 파일이 오면 그것이 먼저다).

## 11. Claude Code에 붙여 넣을 프롬프트

`docs/PROMPTS.md` 4장의 '기능 추가' 틀을 따른다.

```text
[추가할 것] docs/SPEC_추가_SG방식_종자형태.md 의 SG 방식 계측(SG_ 열)과 까락·지경 제거 후처리를 더합니다.
[쓰는 장면] 정조·현미 스캔 사진에서 길이·폭·장폭비를 SmartGrain 논문과 같은 정의로 내고, SmartGrain 으로 잰 기존 자료와 비교할 때.
먼저 그 문서를 끝까지 읽고, 10장대로 docs/SPEC.md, docs/REFERENCES.md, CLAUDE.md 에 써넣은 안을 보여 주세요. 제가 확인하면 구현합니다.
구현할 때
- 7장의 참조 구현을 tools/reference/sg_reference.py 로 두고, plantimg.api 에서 measure_objects_sg, remove_thin_parts 를 내보내 주세요. 그대로 가져다 써도 됩니다.
- 8장의 테스트를 tests/unit/test_sg_shape.py 로 넣어 주세요. 이 테스트가 완료 기준입니다. 통과시키려고 테스트를 고치지 마세요.
- 기존 measure_objects 와 그 열, tests/golden, tests/fixtures, 지금 되는 화면 동작은 바꾸지 않습니다. SG_ 열이 ImageJ 정의 열과 값이 다른 것은 의도된 차이이니 맞추려고 하지 마세요.
- SmartGrain 실행 파일은 디컴파일하거나 내부를 분석하지 않습니다.
- 12장의 '정하실 것'은 임의로 정하지 말고 저에게 물어 주세요.
완료 기준
- python -m pytest -q 전체 통과(새 테스트 29개 포함). 실행 출력을 보여 주세요.
- samples/종자_형태 의 사진 한 장을 '종자 형태' 레시피로 돌려, 길이 선과 폭 선이 그려진 QA 그림과 SG_ 열이 든 결과표를 보여 주세요.
- 같은 사진에서 까락·지경 제거 세기를 0, 2, 4, 6 으로, 요소 모양을 rect 와 disk 로 바꿨을 때 물체 수와 SG_L 평균·표준편차가 어떻게 달라지는지 표로 보여 주세요.
- 같은 사진의 낟알 마스크를 15° 씩 돌려(최근접 보간) 같은 처리를 했을 때 낟알별 SG_L 의 범위가 요소 모양에 따라 얼마나 다른지 보여 주세요.
- 00_README_작업요약.md 에 오늘 한 일을 적고 커밋해 주세요.
```

(2026-12-10) 이 저장소에는 `samples/`가 없어서, 위 완료 기준 중 사진 항목 셋(QA 그림과 결과표, 세기 × 요소 모양 표, 15° 회전 범위 표)은 합성 장면으로 대신 냈다(사용자 결정 추천 10). 도구는 `tools/sg_synthetic_check.py`(결과: `results/sg_합성_확인/`)이고, 그림·표·폴더 이름에 모두 '합성'이라고 적는다. 합성 장면(가로 1800 × 세로 1200 px, 600 dpi로 봄)의 결과는 다음과 같다. 세기 0에서 물체 19개, SG_L 평균 8.6805 mm. 세기 2·4·6에서 SG_L 평균 6.37~6.97 mm, 물체 20개(세기 6 정사각형만 21개). 까락 달린 낟알 13개를 15° 씩 돌린 SG_L 범위는 정사각형(`rect`)이 평균 6.70 px(최대 7.98 px), 원형(`disk`)이 평균 1.68 px(최대 3.09 px)이다. 실제 사진이 오면 같은 항목을 그 사진으로 다시 낸다.

## 12. 정하실 것과 확인하지 못한 것

정하실 것(2026-12-10 사용자 결정을 반영했다. 결정 기록은 `docs/DECISIONS.md` 2026-12-10)

| 항목 | 선택지 | 판단 근거 | 결정(2026-12-10) |
|---|---|---|---|
| 요소 모양의 기본값 | `rect` / `disk` | `rect`는 논문이 든 함수의 기본 요소지만 방향에 따라 길이가 달라진다(4장). 9장의 대조에서 SmartGrain과 더 가까운 쪽이 드러나면 그쪽으로, SmartGrain 자료와 이어 쓸 일이 없으면 `disk`로 정한다 | 원형 `disk`. 레시피·처리 흐름의 기본값이다. 공개 함수 `remove_thin_parts`의 인자 기본값은 8장 시험대로 `rect`로 둔다. 9장의 대조에서 SmartGrain과 더 가까운 쪽이 다르게 드러나면 다시 정한다 |
| 정조 레시피의 세기 N | 0~15 | `samples/`의 정조 사진에서 지경과 까락의 폭을 픽셀로 잰 뒤, 2N + 1이 그 폭보다 한 단계 크게 정한다. 600 dpi에서 N = 4는 0.38 mm 미만을 지운다 | 범위는 정수 0~15, 기본은 0(끔). 정조에 권할 세기는 정조 사진을 받은 뒤 정한다(미룸) |
| 화면에 먼저 보이는 길이·폭 정의 | Feret·MinFeret / 타원 / 사각형 / SG | SmartGrain 자료와 이어 쓰면 SG. 네 정의는 항상 모두 저장한다 | 기본은 Feret 그대로. SG 를 고르면 면적·둘레·원형도도 SG 값으로 보이게 하는 것은 화면 단계에서 한다 |
| 붙은 종자 표시 기준 | `Solidity`, `Area` 등 | `samples/`의 사진에서 분포를 본 뒤 정한다. 자동으로 빼지 않는다 | 미룸. 사진을 받은 뒤 정한다 |

확인하지 못한 것
- SmartGrain 프로그램의 실제 출력과 일치하는지(9장).
- SmartGrain이 쓰는 분할법의 세부. [G7]은 초록까지만 확인했다.
- SmartGrain 이용약관의 전문. 배포 페이지는 프리웨어라고 적고 약관을 별도 파일로 걸어 두었다[P3].
- Windows 한글 경로에서의 동작. 이 문서의 시험은 리눅스에서 했다.
- 실제 낟알 사진에서의 값. 이 문서의 수치는 모두 합성 도형의 것이다.
- 출처 [O1], [P3]의 웹 페이지와 [P1], [P2]의 원문은 2026-12-10 작업 환경에서 열리지 않아 다시 확인하지 못했다.

## 출처

| 번호 | 출처 | 확인 범위 |
|---|---|---|
| G1 | [Tanabata 2012](https://doi.org/10.1104/pp.112.205120) SmartGrain: high-throughput phenotyping software for measuring seed shape through image analysis. Plant Physiol 160:1871–1880 | 전문 |
| G7 | [Tanabata 2010](https://doi.org/10.2503/hrj.9.501) (not read in full) Development of automatic segmentation software for efficient measurement of area on the digital images of plant organs. Hort Res (Japan) 9:501–506 | 초록: 영상의 색 차이로 식물체와 배경을 나눈다 |
| O1 | OpenCV 문서, Eroding and Dilating: 요소를 주지 않으면 3 × 3이 기본 https://docs.opencv.org/3.2.0/db/df6/tutorial_erosion_dilatation.html | 해당 문장 |
| P1 | 법률신문 2026-11-05, 법무법인 세종 "AI 리버스 엔지니어링(REA)과 ArtCraft 사례로 살펴보는 저작권법적 쟁점" https://www.lawtimes.co.kr/news/articleView.html?idxno=228943 | 요지: 알고리즘(해법)은 저작권 보호 대상이 아니라는 점(제101조의2)을 들어, 원본 코드를 보지 않은 재구현은 침해로 보기 어렵다고 해설한다. 역분석 산출물을 참고해 짠 코드에는 침해 위험이 남는다고 본다 |
| P2 | 저작권법 제101조의3 제1항 제6호, 제101조의4 | 2014-07-01 시행본(법률 제12137호)의 조문 요지. 현행 조문은 국가법령정보센터에서 확인한다 |
| P3 | SmartGrain 배포 페이지 https://www.kazusa.or.jp/kazusalab/smartgrain.html | 저작권 표기, 프리웨어, 1.3판(2018-07-05) |

P1과 P2는 법률 자문이 아니다. 프로그램을 기관 밖에 배포하거나 공개하기 전에 기관의 지식재산 담당에게 확인한다.

## 고친 곳(2026-12-10)

받은 그대로의 원문은 커밋 2e23b40 에 있다. 근거는 `docs/검토_SG명세_2026-12-10.md`(4장 정오표, 부록 D)와 `docs/DECISIONS.md` 2026-12-10 의 사용자 결정이다. 7장·8장의 코드 블록은 한 글자도 고치지 않았다(`tests/unit/test_sg_shape_extra.py`가 두 블록을 `tools/reference/sg_reference.py`, `tests/unit/test_sg_shape.py`와 바이트 단위로 견준다).

| 곳 | 고친 것 | 근거 |
|---|---|---|
| 머리말 | 이 목록과 원문 커밋을 가리키는 줄을 더함 | 추천 15 |
| 1장 표 'SG 방식 계측' 행 | 값 7개를 재고, 결과표에는 교점–중심 거리를 뺀 여섯을 표 맨 끝에 둔다(종자 레시피만) | 질문 B, 추천 2·4 |
| 1장 표 '까락·지경 제거' 행 | 후처리의 맨 앞, 기본 끔 | 추천 1 |
| 2장 표 '물체 분리' 행 | '임계값을 정할 필요가 없다' → '사용자가 임계값을 정할 필요가 없다' | 정오표(1872쪽) |
| 2장 표 '까락·지경 제거' 행 | 쪽수, 그림 2C·2D 의 단서, '그림을 잰 추정'을 더함 | 부록 D |
| 2장 표 '윤곽' 행 | 논문 표기 `cvFindContour`, 바깥 윤곽만인지(mode)를 더함, 꼭짓점만 쓸 때 CG·DS 가 움직이는 폭(다시 낸 값) | 부록 D |
| 2장 표 'CG' 행 | 수식이 i = 0…n 의 합을 n 으로 나눈다는 것, 산술평균으로 읽는다는 것 | 정오표(1873쪽) |
| 2장 표 '폭' 행 | 윤곽점 두 개를 이은 선분이라는 것, 분모 0, 교차 여부 | 부록 D |
| 2장 표 '축척' 행 | 23.6 mm⁻¹, 표 II 와 고찰의 불일치를 '적힌 것' 칸으로 옮김, '적히지 않은 것'은 mm 로 바꿀 때 곱하는 값 | 정오표(1877~1879쪽) |
| 3장 표 `SG_DS` 행 | 열 이름 → '(결과표에 넣지 않음)' | 추천 4 |
| 3장 '논문과의 관계' | 폭 수식을 글자 그대로 쓸 때의 비율을 조건과 범위로 다시 적음(52.0 %·27.0 % 는 다시 내지 못함), 1/2·1/3 비율, 분모 0, 변 위의 끝점(허용 1° 쌍보다 평균 0.13~0.26 px, 최대 0.50 px 작음), 교차 조건, IS 와 S1·S2, 규칙 3 의 U 평균, DS 를 조건과 범위로 다시 적음(1.98·5.30 px 는 다시 내지 못함), 뒤집기의 영향, `SG_DS`는 반환값에만 | 부록 D, 정오표, 추천 4 |
| 4장 표 `disk` 행 | 레시피·처리 흐름의 기본값이라는 말을 더함 | 질문 A |
| 4장 캘리퍼스 문단 | 끝이 깎인다는 설명을 논문의 설명(손으로 지경을 떼기 어려움, 1875~1877쪽)으로 바꿈 | 정오표 |
| 4장 '규칙' | 처리 순서를 까락·지경 제거 맨 앞으로 바꾸고 F(c) 방식과 그 까닭, 세기 0 의 비트 동일성, 테두리 처리의 차이를 적음. 기록할 것(사라지는 폭, 지운 픽셀 수, 사라진 조각 수), 기본 세기 0·원형·정수 0~15, `remove_thin_parts` 인자 기본값 `rect`, '분리됨' 표시 없음, 화면 0~15 | 추천 1·5·6·12, 질문 A |
| 4장 '규칙'의 '화면' 줄 | '(화면 단계에서 만든다)'는 그대로 두고 끝에 '→ 2026-12-10 SG 화면 단계에서 만들었다'를 덧붙임 | 합치기 검증 재수정 R-05 |
| 5장 | 다시 낸 값과 그 조건(260 × 260, 중심 (130.3, 129.6), 5° 간격)을 더함 | 정오표 |
| 6장 표 '교점, DS' 행 | 4.34·9.89 px 에 '받은 코드가 없어 다시 확인하지 못함'을, 참조 구현의 1.98·5.30 px 에 '조건이 적혀 있지 않아 다시 내지 못함. 3장 조건에서 평균 1.55, 최대 3.45 px'를 덧붙임(3장과 맞춤) | 검토 2026-12-10 재검증 SV-02 |
| 6장 셋째 항목 | '임계값을 쓰지 않는 별도 분할법' → '색 정보를 쓰는 분할법[G7], 임계값을 사용자가 정하지 않아도 된다고만 적혀 있다' | 정오표(1872쪽) |
| 7장 머리말(코드 블록 앞) | `tools/reference/sg_reference.py`와 `plantimg/sg.py`의 관계를 더함 | 추천 8 |
| 8장 머리말(코드 블록 앞) | 끼우는 방식에 따른 실패 수(다시 낸 범위)와 보탬 시험 안내를 더함 | 검토 2장 |
| 9장 첫 문단과 프롬프트 | 논문만으로 정할 수 없는 것을 넓힘, 세기 0~8 → 0~15, CG·DS·mm/px 비교를 더함, 코드 블록 뒤에 `tools/sg_shapes_tiff.py` 안내 | 부록 D, 추천 6 |
| 10장 표 11장 행 | 열 자리를 '정의 선택과 상관없이 표 맨 끝 여섯 열'로, `SG_DS`는 넣지 않음. 표 뒤에 반영했다는 문장 | 질문 B, 추천 4·9 |
| 11장 프롬프트 뒤 | 사진 항목을 합성 장면으로 대신 냈다는 안내와 그 결과 | 추천 10 |
| 12장 '정하실 것' | '결정' 칸을 더하고 네 항목의 결정을 적음. 요소 모양의 '정하기 전까지는 `rect`다'를 지우고 세기 선택지 0~8 → 0~15 | 질문 A, 추천 6·13·14 |
| 12장 '확인하지 못한 것' | 다시 열지 못한 출처 줄을 더함 | 검토 6장 |
