# tests/crosscheck — 형태 계측의 교차 검증

이 폴더는 `plantimg.api.measure_objects` 가 ImageJ 1.54p 의 Analyze Particles 와 같은 값을 내는지를
**구현과 따로 쓴 두 번째 이식본**으로 가려내는 곳입니다.

## 왜 두 번째 이식본을 둡니까

- 이 작업 환경에서는 ImageJ 를 실행할 수 없습니다. 기준값 파일(`tests/fixtures/imagej_reference.csv`)에 든
  물체는 19개뿐이어서, 한 픽셀·한 줄 물체, 구멍 속 물체, 대각선 사슬, 테두리에 닿은 물체 같은 경계 사례는
  기준값만으로는 확인할 수 없습니다.
- `plantimg/_measure_imagej.py` 도 ImageJ 소스를 옮긴 것이지만 속도를 위해 numpy 로 묶어 계산합니다.
  같은 소스를 **다른 사람이, 구현을 보지 않고, 자바의 반복문 그대로** 옮긴 것과 무작위 마스크 수천 개에서
  값이 모두 같다면, 두 쪽이 같은 곳을 같은 방식으로 잘못 읽었을 가능성만 남습니다.
- 값이 다르면 자바 소스를 다시 읽어 어느 쪽이 맞는지 판정할 수 있습니다(둘 다 소스의 줄 번호까지 따라갈 수 있습니다).

## 파일

| 파일 | 내용 |
|---|---|
| `ij_port_reference.py` | 두 번째 이식본. `analyze_particles(mask, pixel_size=1.0)` 가 ImageJ 결과표의 20개 열을 물체마다 dict 로 돌려줍니다. plantimg 의 코드를 하나도 불러오지 않습니다 |
| `test_measure_differential.py` | 마스크 생성기(11종류), 비교 함수, 고정 시드 300개의 차분 시험, 손으로 확인한 값과 경계 사례 시험 |
| `../../tools/crosscheck_measure.py` | 개수를 인자로 받아 크게 돌리는 스크립트. 다르면 가장 작은 재현 마스크로 줄여 보여 줍니다 |
| `test_imagej_include_holes.py` | 2026-12-08 추가. `plantimg.pipeline.separate_objects` 의 구멍 처리(V-D4-01)를 **실제 ImageJ 1.54p** 의 Analyze Particles 결과(Include holes · Exclude on edges · 최소 크기)와 견줍니다. java 없이 돌아갑니다 |
| `data/imagej_include_holes/` | 위 시험의 자료(npz)와 그 자료를 만든 스크립트·java 도구·README. 다시 만드는 법은 그 README 에 있습니다 |

## 돌리는 법

```
python -m pytest tests/crosscheck -q                  # 1초 안팎
python tools/crosscheck_measure.py 3000               # 3000개, 몇 초
python tools/crosscheck_measure.py 20000 --seed 3 --max-side 200
python tools/crosscheck_measure.py 3000 --third <폴더>   # plantimg/api.py 가 든 다른 구현도 함께 비교
```

비교하는 것: 물체 수, 순서, `Area, X, Y, Perim., BX, BY, Width, Height, Major, Minor, Angle, Circ., Feret, FeretX,
FeretY, FeretAngle, MinFeret, AR, Round, Solidity`. 허용오차는 상대오차 1e-9, 각도(`Angle`, `FeretAngle`)는 절대 1e-7 도입니다.
`RectL`, `RectW` 는 ImageJ 에 없는 항목이라 여기서 비교하지 않습니다.

## 이식본이 따라간 ImageJ 설정

- 8비트 이진 영상, 물체 = 255 (임계 255~255), Analyze Particles 의 Include holes 꺼짐, Exclude on edges 꺼짐,
  크기 0~무한대, 원형도 0~1.
- Set Measurements: Area, Centroid, Perimeter, Bounding rectangle, Fit ellipse, Shape descriptors, Feret's diameter.
  Limit to threshold 꺼짐.
- 축척은 정사각 픽셀(pixelWidth = pixelHeight), 원점 0.
- 자바의 자료형을 흉내 냅니다: int 는 32비트 넘침(`_i32`), float 는 32비트 반올림(`_f32`).

## 소스에서 확인한 것(손으로 따라간 값은 시험에 들어 있습니다)

1. **폭이나 높이가 1 인 물체에는 마스크가 없습니다.** `ParticleAnalyzer.analyzeParticle` 은 `r.width>1 && r.height>1`
   일 때만 `setMask` 를 부르고, 이어지는 `ImageProcessor.setRoi` 는 앞 물체의 마스크가 ROI 와 크기가 다르면 지웁니다
   (앞 마스크는 폭·높이가 모두 2 이상이므로 항상 지워집니다). 그래서 `EllipseFitter` 의 `mask==null` 갈래를 타고
   `Major = 2·max(w,h)/1.772453851`, `Minor = 2·min(w,h)/1.772453851`, `Angle` 은 가로이면 0, 세로이면 90 입니다.
2. **한 줄 물체의 둘레는 가로와 세로가 다릅니다.** `getTracedPerimeter` 는 길이 1 인 변이 이어지면 모서리를 하나 걸러
   세는데, 추적 시작점 때문에 가로 줄은 모서리를 3번, 세로 줄은 2번 셉니다. 가로 `2n+2−3(2−√2)`, 세로 `2n+2−2(2−√2)`.
3. **x 와 y 를 바꿔도 같은 모양(정확히 45도·135도)** 에서는 `a11 − a22` 가 정확히 0 이 되어 0.000001 로 바뀌고,
   각도와 장축이 정의값에서 벗어납니다(600 × 200 타원을 45도로 놓으면 Major 592.69, 정의대로는 599.96).
4. **좌우 대칭이라 u11 이 수학적으로 0 인 물체**에서 반올림 잡음으로 u11 이 아주 작은 양수가 되면
   `theta = HALFPI + HALFPI` (소스의 HALFPI = 1.5707963267949 는 π/2 보다 조금 큽니다)가 되어 `Angle` 이
   180.0000000000004 로 나오고 `Major`, `Minor` 가 정의값에서 몇 % 벗어납니다. 같은 물체를 위아래로 뒤집으면 값이 달라집니다.

3번과 4번은 ImageJ 소스의 동작이고 plantimg 는 이를 그대로 따릅니다(이식본과 비트까지 같습니다).
실제 사진의 물체는 정확히 대칭이 아니므로 해당하지 않고, 합성 시험 영상에서만 나타납니다.

## 알려진 차이(한 가지)

**축척을 준 경우의 Feret 동률.** `Roi.getFeretValues` 는 꼭짓점 좌표 차에 pixelWidth 를 곱한 뒤 거리 제곱을 비교합니다.
픽셀로는 거리가 똑같은 꼭짓점 쌍이 둘 이상이면(예: 1²+7² = 5²+5² = 50) 곱한 뒤의 반올림에 따라 다른 쌍이 뽑힐 수 있습니다.
plantimg 는 픽셀 단위에서 쌍을 정한 뒤 축척을 곱하므로, 이런 물체에서 `FeretX`, `FeretY`, `FeretAngle` 이 ImageJ 식과
달라집니다(`Feret` 값은 같습니다). 무작위 물체 15921개에서 mm_per_px = 0.1 일 때 6개, 0.0423 일 때 8개였습니다.
`tools/crosscheck_measure.py` 는 이 경우를 따로 세고, `--strict` 를 붙이면 실패로 칩니다.

## 이 폴더로 확인하지 못하는 것

- 실제 ImageJ 실행 결과와의 비교(이 환경에서는 ImageJ 를 실행할 수 없습니다). 여기서 보는 것은 '소스를 두 번 따로 옮긴 것이 같은가' 입니다.
- 자바의 `Math.atan`, `Math.sin`, `Math.cos`, `Math.atan2` 와 파이썬 `math` 의 마지막 자리(1 ulp) 차이.
- 폭이 46341 픽셀을 넘는 물체. 자바는 `EllipseFitter.computeSums` 의 int 곱이 넘쳐 엉뚱한 값을 내는데(이식본은 흉내 냅니다),
  plantimg 는 넘침 없이 계산합니다. 볼록껍질 넓이가 2³⁰ px² 이상일 때의 `Solidity` 도 같습니다.
- `RectL`, `RectW`(ImageJ 에 없는 항목).
