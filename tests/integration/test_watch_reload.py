"""시험 도구(tools/phase4_lib.js 의 Watch)가 새로 고침 뒤에도 '답을 기다리는 요청 수'를 바르게 세는지 봅니다.

2026-12-20 Phase 6 전체 시험의 Python 3.11 한 판에서 Phase 4 흐름(tests/integration/test_app_e2e.py)의 left_out_reload
단계가 '화면이 가라앉지 않았습니다(답을 기다리는 요청 1개)'로 멈춰 그 흐름에 딸린 시험 10개가 실패했습니다. 같은 파일을 3.11 에서
다시 세 번 돌리면 세 번 모두 통과했습니다(164 passed). 까닭은 앱이 아니라 시험 도구였습니다: 이 컨테이너의 Playwright 1.63 +
Chromium 에서 답을 받기 전에 page.reload() 로 끊긴 요청은 'request' 사건만 오고 끝·실패 사건이 오지 않아(실험 20번 중 20번),
5 초마다 나가는 /api/ping 이 새로 고침과 겹치면 셈이 1 로 남았습니다.

tools/watch_reload_check.js 가 작은 서버로 네 경우를 돌린 보고를 여기서 판정합니다.
node 나 Playwright 가 없으면 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다.
"""

import json
import os
import subprocess

import pytest

from tests.integration.test_app_e2e import _no_browser, _node_env

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CHECK_JS = os.path.join(ROOT, "tools", "watch_reload_check.js")


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    out = os.path.join(str(tmp_path_factory.mktemp("새로 고침 셈 (확인)")), "보고.json")
    done = subprocess.run([node, CHECK_JS, "--report", out], cwd=ROOT, env=env, capture_output=True, timeout=180)
    assert os.path.isfile(out), "보고 파일이 없습니다: %s" % done.stderr.decode("utf-8", "replace")
    with open(out, encoding="utf-8") as f:
        data = json.load(f)
    assert data["error"] is None, data["error"]
    return data["cases"]


def test_끝난_요청은_세지_않는다(report):
    assert report["plain"]["inflight"] == 0


def test_새로_고침에_끊긴_GET_은_새_문서가_뜬_뒤_세지_않는다(report):
    case = report["get_orphan"]
    assert case["before"] == 1
    assert case["inflight"] == 0, case
    assert case["pending"] == []
    assert len(case["orphaned"]) == 1
    assert case["orphaned"][0].startswith("GET /slow?get=")


def test_새_문서가_보낸_요청은_답이_올_때까지_센다(report):
    case = report["new_doc_get"]
    assert case["during"] == 1, case
    assert case["after"] == 0, case


def test_기존의_오지_않은_응답_목록과_요약이_그대로_돈다(report):
    # 새 셈의 이름이 기존 pending() 함수를 덮으면 summary() 가 TypeError 로 멈춥니다(2026-12-20 에 실제로 한 번 그랬습니다).
    case = report["summary"]
    assert case["pending"] == ["404 GET /^\\/never-called$/"], case
    assert case["requests"] >= 5


def test_새로_고침에_끊긴_POST_는_그대로_세고_주소를_알린다(report):
    # 서버 쪽에서 무엇이 바뀌었을 수 있으므로 시험 도구가 조용히 넘기지 않습니다(가라앉기 기다림이 그 주소와 함께 실패).
    case = report["post_kept"]
    assert case["inflight"] == 1, case
    assert len(case["pending"]) == 1
    assert case["pending"][0].startswith("POST /slow?post=")
