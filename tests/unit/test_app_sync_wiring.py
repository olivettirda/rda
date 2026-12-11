"""배선 시험: app.js 의 해석기를 떼어 모형 서버와 함께 돌립니다(순서와 무관한 설정 맞추기, PLAN 10장 (ㄷ)·9장 단계 5).

app.js 는 규칙(sync.js)이 낸 명령을 실행만 합니다. 이 파일은 app.js 에서 해석기 함수(runSync·syncExec·syncNote·adoptInfo·
pendingScaleOf·rereadActions·clearErrorOf·selectImage·onListAnswer·listTicket·fetchInfo·loadImage 등)를 글 그대로 떼어, 화면
함수(setError·toast·announce·loadResult 등)는 불린 차례와 인자만 적는 가짜로 두고, 요청은 모형 서버(tools/sync_model/server_rules.js)로
보내 걸음대로 돌립니다(tools/sync_model/wiring.js).

node 가 없으면 건너뜁니다. 환경 변수 PLANTIMG_REQUIRE_BROWSER=1 을 주면 건너뛰지 않고 실패합니다.
"""

import os
import re
import shutil

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP_JS = os.path.join(ROOT, "plantimg", "app", "static", "app.js")
NODE = shutil.which("node")
REQUIRE_BROWSER = "PLANTIMG_REQUIRE_BROWSER"

# 배선 시험이 app.js 에서 글 그대로 떼어 쓰는 함수(PLAN 10장 (ㄷ))
WIRING_FUNCTIONS = ("runSync", "syncExec", "syncNote", "syncTimer", "adoptInfo", "pendingScaleOf", "rereadActions",
                    "clearErrorOf", "makeClientName")


def _need_node():
    if NODE is None:
        if os.environ.get(REQUIRE_BROWSER) == "1":
            pytest.fail("node 가 없어 배선 시험을 돌릴 수 없습니다. %s=1 이므로 건너뛰지 않습니다." % REQUIRE_BROWSER)
        pytest.skip("node 가 없습니다.")


@pytest.fixture(scope="module")
def js_text():
    with open(APP_JS, encoding="utf-8") as f:
        return f.read()


def test_해석기_함수가_app_js_에_있다(js_text):
    for name in WIRING_FUNCTIONS:
        assert re.search(r"\n  (?:async )?function %s\(" % name, js_text), name
    assert "PlantimgSync.create(" in js_text
