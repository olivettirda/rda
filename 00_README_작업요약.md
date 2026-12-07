# 작업 요약 (식물 영상 분석기, plantimg)

## 타임라인

### 2026-12-07 (클라우드 세션, Linux·Python 3.13.18)

- 받은 것: `CLAUDE.md`, `docs/SPEC.md`, `docs/PROMPTS.md` 세 문서만 받았습니다.
- 받지 못한 것: `tests/golden/`, `tests/fixtures/`, `tools/reference/`, `samples/`, `docs/DESIGN.md`, `docs/REFERENCES.md`, 원래의 `requirements.txt`, `.claude/settings.json`.
  이 이름의 폴더와 파일은 일부러 만들지 않았습니다(묶음의 진짜 파일이 들어올 자리입니다).
- 한 일: 저장소 초기화, 가상환경(.venv), 패키지 설치와 버전 고정, `plantimg` 패키지 뼈대.
- (이어서 아래에 덧붙입니다)

#### 같은 날 이어서: Phase 1~3 코어 엔진

**한 일**
- Phase 1 `read_image`/`write_image`
  - 한글 경로, PNG·TIFF·JPEG·BMP 지원.
  - 16비트는 v//256으로 바꾸고 경고를 냅니다.
  - 회전 태그는 적용하지 않습니다.
  - `scale.py`: dpi 읽기, 두 점·기준 넓이로 축척 구하기.
- Phase 2 `measure_objects`
  - ImageJ 1.54p 자바 소스(ParticleAnalyzer, Wand, EllipseFitter, Feret, 볼록껍질)를 그대로 옮겼습니다.
  - 최소 외접 사각형 길이·폭(RectL/RectW)을 더했습니다.
- Phase 3 코어
  - 표본색 분류(CIELAB 최근접), 자동 임계값(Otsu·Triangle), 후처리, 붙은 물체 분리(ImageJ Watershed 이식 + 끊는 선 확인), 범주 비율, 평균 색.
  - 흐름 함수 `plantimg/pipeline.py`: 분리 뒤 물체마다 가장자리·구멍·크기를 처리합니다(ImageJ 순서).
  - QA 그림 `plantimg/qa.py`와 `tools/phase3_qa.py`.
- 검증 두 차례
  - 명세 대조, 독립 교차 이식, 공격형 시험, 수용 시험을 했습니다.
  - 재현된 문제만 고쳤고, 고칠 때마다 고치기 전 코드에서 실패하는 회귀 시험을 함께 넣었습니다.
- Python 3.11 대응: numpy 2.4.6, scipy 1.17.1, tifffile 2026.3.3으로 고정했습니다.

**결과(직접 돌려 확인한 것)**
- 전체 시험 `python -m pytest -q`: Python 3.13.18과 3.11.18 모두 **1096 passed, 3 xfailed**.
  - xfail 셋은 `tests/acceptance/test_a05_color_known_limits.py`의 알려진 한계입니다(아래 결정 S-01).
- `python tools/phase3_qa.py`(samples/가 없어 합성 시범 영상 3장)
  - 현미 600 dpi: 물체 40, 분리 7, 가장자리로 뺀 것 3. 합성 정답과 같습니다.
  - 잎 300 dpi: 물체 4. 정답과 같습니다.
  - 염색 줄기 단면 1200 dpi: 물체 41(정답 1), 넓이 합 −69.3 %. SPEC 5.2의 함정이 그대로 나타난 것입니다. 자동 임계값이 진한 조직만 잡으므로 표본색 방식을 써야 하는 장면입니다.
- `PYTHONIOENCODING=cp949`로 도구를 돌려도 끝 상태는 0입니다.

**결과(에이전트 보고, 수치는 보고서 기준)**
- 두 번째 독립 ImageJ 이식본과 대조
  - 무작위 마스크 35,300개에서 축척을 주지 않으면 차이가 0건입니다.
  - 축척을 줄 때는 Feret 동률 처리만 다릅니다(결정 M-01).
- SPEC 4.3 타원 예: 1402.590 / 0.6023(명세 1402.6 / 0.602).
- 속도, 4960×7016 영상에 낟알 300개 기준
  - 계측 0.45초
  - 분리 1.3~1.7초
  - 표본색 분류 0.39초
- 9900×14000 영상: 전체 흐름 25.5초, 최대 메모리 약 1.7 GB.

**확인하지 못한 것**
- ImageJ를 실제로 돌려 대조하지 못했습니다. 이 세션에서 java 실행이 허용되지 않았기 때문입니다. ImageJ와 같다는 근거는 1.54p 소스를 이식한 것과 독립 이식본끼리 대조한 것입니다.
- 기준값을 만든 1.54u 판은 구할 수 없었습니다(미러 최신 판이 1.54p). 두 판 사이에 계측 코드 차이가 있는지는 모릅니다.
- Windows에서는 돌려 보지 않았습니다. 한글 경로는 Linux에서만 확인했습니다.
- 실제 사진(samples/)으로는 돌려 보지 못했습니다.
- 묶음의 골든 시험(`tests/golden`), 기준값(`tests/fixtures/imagej_reference.csv`), `tools/reference/`, `docs/DESIGN.md`가 아직 없습니다.

**남은 일(사용자 결정 대기)**
- S-01: 흐린 테두리의 중간색이 제삼의 범주로 갑니다. 검정 배경 현미에서 배 면적비가 600 dpi에서 +4.2 %p, 300 dpi에서 +8.3 %p 커집니다(xfail 기록).
- V3-04: 세 알·네 알 덩어리를 나누면 가운데 쐐기 조각이 따로 남습니다(ImageJ와 같음).
- 분리 규칙: ImageJ 규칙에 끊는 선 확인을 더한 현재 방식(S-04)과 그 상수(S-05).
- 최소 면적 기본값 50 px(SG-01).
- 600 dpi가 599.9988로 읽히는 문제(SC-01).
- EXIF에만 dpi가 있는 사진(IO-02).
- 회전·16비트·알파 처리 규칙(IO-06).
- 축척을 줄 때 Feret 동률 처리(M-01).
- 공개 API 범위(A-01): api.py에는 SPEC 8장의 다섯 함수만 있습니다.
- 다음: Phase 4(화면). `docs/DESIGN.md`가 와야 하고, PROMPTS에 따라 계획을 먼저 보여 드립니다.
