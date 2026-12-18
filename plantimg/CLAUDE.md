# 식물 영상 분석기 (작업명 plantimg)

ImageJ 대신 쓰는 식물 영상 계측 도구다. 종자·잎·줄기 사진에서 형태(길이·폭·장폭비 등), 색 범주별 면적 비율, 부분 영역 비율(배/배유 등)을 잰다.
쓰는 사람은 개발자가 아닌 벼 육종 연구자다. 답변, 주석, 화면 문구는 한국어 존댓말로 쓴다.

## 확인 명령
- 전체 테스트: `python -m pytest -q`
- 기준(골든) 테스트만: `python -m pytest tests/golden -q`
- 한 파일만: `python -m pytest tests/golden/test_02_measure_imagej.py -q`
- 화면까지 확인: `PLANTIMG_REQUIRE_BROWSER=1 python -m pytest -q` (node·Playwright가 없으면 화면 시험이 건너뛰어지는데, 이 변수를 주면 건너뛰지 않고 실패한다. 보고에는 skipped 수도 적는다)
- 순서 탐색기 깊은 묶음: `PLANTIMG_SYNC_DEEP=1 python -m pytest tests/unit/test_app_sync_orders.py -q` (한 시간 넘게 걸린다. 빠른 묶음은 전체 테스트 안에서 늘 돈다)
- 앱 실행: `실행.bat`을 두 번 누른다(같은 명령: `python -m plantimg.app`. 127.0.0.1에서만 뜨고 브라우저가 열린다. 시험용: `python -m plantimg.app --no-browser --port 0`)

## 코드만 봐서는 알 수 없는 결정
- 형태 계측값의 기준은 ImageJ 1.x다. 기준값은 `tests/fixtures/imagej_reference.csv`(ImageJ 1.54u로 생성), 정의는 `docs/SPEC.md` 4장.
- OpenCV의 `contourArea`·`fitEllipse`, scikit-image의 `axis_major_length`·`perimeter`는 ImageJ와 값이 다르다(직사각형에서 장축 최대 14 %, 속 빈 물체에서 면적 63 % 차이를 확인함). 검증된 구현은 `tools/reference/reference_impl.py`에 있고 그대로 가져다 써도 된다.
- 길이·폭·장폭비는 정의가 넷(타원, Feret, 최소 외접 사각형, SG)이다. 결과 열 이름에 정의를 밝히고, 한 표 안에서 정의를 섞지 않는다.
- `SG_` 열은 SmartGrain 논문 정의대로 OpenCV 윤곽(픽셀 중심 다각형)으로 잰다. ImageJ 정의 열과 값이 다른 것이 정상이며 맞추지 않는다. 종자 레시피에서만 내고 결과표 맨 끝 여섯 열이다. 구현 `plantimg/sg.py`, 대조 기준 `tools/reference/sg_reference.py`(명세 7장 그대로), 정의 `docs/SPEC_추가_SG방식_종자형태.md` 3장.
- '배 비율'은 사진에서 잰 2차원 면적비다. 문헌의 배 비율은 대부분 무게비이므로 화면과 결과표에 '면적비'라고 적는다.
- 결과 수치는 잰 값 그대로 낸다. 보정·평활·추정으로 값을 바꾸지 않는다. 영상 전처리(밝기 보정 등)를 켰으면 분석 조건 기록에 남긴다.
- 주의·경고는 화면과 QA 그림에 보여 주고, 결과표에는 기본으로 넣지 않는다.
- 화면·문서·그림은 docs/DESIGN.md를 따른다. 색은 토큰만 쓰고 강조색은 틸블루 #017F97 하나다.
- 받지 않은 설정의 판정은 `plantimg/app/static/sync.js` 한 곳이다. app.js 에 판정을 넣지 않는다. 보이는 사진 정보는 명령 `view` 로만 바꾼다(`adoptInfo` 를 다른 곳에서 부르지 않는다). 규칙을 바꾸면 `tools/sync_model` 의 탐색기를, 해석기를 바꾸면 배선 시험(`tests/unit/test_app_sync_wiring.py`)을 돌린다. 설명은 `docs/PHASE4_PLAN.md` 24장.

## 함정
- Windows에서 `cv2.imread`/`cv2.imwrite`는 한글 경로에서 실패할 수 있다. 영상은 `plantimg.api.read_image`/`write_image`로만 읽고 쓴다.
- CSV는 `utf-8-sig`로 쓴다(엑셀에서 한글이 깨지지 않게).
- 사용자의 원본 사진은 읽기만 한다. 결과는 항상 별도 결과 폴더에 쓴다.
- `tests/fixtures`, `tests/golden`, `samples`는 편집이 차단돼 있다. 기준 테스트가 틀렸다고 판단되면 고치지 말고 실행 출력과 함께 보고한다.
- 인터넷이 안 되는 PC에서도 돌아가야 한다. 글꼴·스크립트를 CDN에서 불러오지 않는다.
- 이 프로젝트는 olivettirda/rda 저장소의 `plantimg/` 폴더에도 들어간다. 이 폴더 안에서는 이 폴더의 `docs/DESIGN.md`를 따른다. rda 루트의 디자인 규칙도 2026-12-08(rda PR #393)부터 같은 DESIGN.md 기준(흑백 + 틸블루 하나)이다. 확인 명령은 이 폴더에서 돌린다.

## 일하는 방식
- `docs/PROMPTS.md`의 단계 순서를 따른다. 한 단계가 끝나면 실행한 명령과 출력(증거)을 보여 주고 커밋한다.
- 기존 기능은 지우지 않는다. 지정된 부분만 고치거나 새로 추가한다. 큰 파일은 여러 번에 나눠 쓴다.
- 수치는 추정하지 않고 실행해서 확인한다. 확인하지 못한 것은 못 했다고 적는다.
- 작업한 날마다 `00_README_작업요약.md`의 타임라인에 한 일·결과·남은 일을 덧붙인다.
