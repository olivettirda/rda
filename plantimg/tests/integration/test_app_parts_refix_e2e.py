"""부분 영역(Phase 6) 검증 재수정의 화면 흐름 시험(UI-P6-01·02·03·04·05): 실제 서버와 실제 브라우저.

하는 일
    1) tools/phase6_scenes.py 로 합성 장면을 만듭니다(실제 사진이 아닙니다).
    2) 서버를 띄워(--regions 를 임시 폴더로) tools/phase6_refix_e2e.js --part 1 을 돌리고 서버를 멈춥니다.
    3) 같은 --regions 로 서버를 다시 띄워 --part 2(저장해 둔 영역 다시 읽기)를 돌립니다.
    4) 보고 JSON 을 이 파일에서 확인합니다.
node 나 Playwright 가 없으면 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다.
기대 글은 구현의 상수를 쓰지 않고 이 파일에 따로 적습니다.
"""

import importlib.util
import json
import os
import subprocess

import pytest

from tests.integration.test_app_e2e import _no_browser, _node_env
from tests.integration.test_app_parts_e2e import PartsServer

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E2E_JS = os.path.join(ROOT, "tools", "phase6_refix_e2e.js")
SCENES_PY = os.path.join(ROOT, "tools", "phase6_scenes.py")
NODE_TIMEOUT = 300

TEXT_OTHERS = "다른 낟알에도 걸쳐"
TEXT_SAMPLE_ADVICE = "'배' 범주에도 표본을 찍고"
TEXT_LOADED = "저장해 둔 영역 2개를 읽었습니다. 배 재는 법을 '직접 그리기'로 두었습니다."


def _run_node(node, env, config, out_dir, part):
    config_path = os.path.join(out_dir, "refix_config.json")
    report_path = os.path.join(out_dir, "refix_report_%d.json" % part)
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=1)
    done = subprocess.run([node, E2E_JS, "--config", config_path, "--report", report_path, "--part", str(part)],
                          cwd=ROOT, env=env, capture_output=True, timeout=NODE_TIMEOUT)
    assert os.path.isfile(report_path), "보고 파일이 없습니다: %s" % done.stderr.decode("utf-8", "replace")
    with open(report_path, encoding="utf-8") as f:
        report = json.load(f)
    assert report["error"] is None, json.dumps(report["error"], ensure_ascii=False, indent=1)
    return report


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("부분 영역 재수정 흐름 (합성)"))
    out_dir = os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    spec = importlib.util.spec_from_file_location("plantimg_phase6_scenes_refix", SCENES_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    truth = mod.make(base)
    results = os.path.join(base, "결과 (재수정)")
    my_recipes = os.path.join(base, "내 레시피 (재수정)")
    regions = os.path.join(base, "영역")
    os.makedirs(my_recipes, exist_ok=True)
    # 색 장면과 그리기 장면은 같은 낟알이라 그리기 장면의 '낟알 안 네모'를 색 장면에도 씁니다
    config = {"color": {"path": truth["color"]["path"], "points": truth["color"]["points"],
                        "rects": truth["draw"]["rects"]},
              "draw": {"path": truth["draw"]["path"], "points": truth["draw"]["points"],
                       "grains": truth["draw"]["grains"]}}
    reports = {}
    for part in (1, 2):
        server = PartsServer(results, my_recipes, regions)
        try:
            reports[part] = _run_node(node, env, dict(config, url=server.url), out_dir, part)
        finally:
            server.stop()
    return {"steps": dict(reports[1]["steps"], **reports[2]["steps"]), "reports": reports}


def test_UI_P6_01_되돌리기로_레시피가_바뀌면_그리기가_꺼진다(run):
    s = run["steps"]
    assert s["r1_draw_on"]["parts"]["drawing"] is True
    after = s["r1_after_undo"]
    assert after["parts"]["drawing"] is False and after["mode"] == "pan" and after["drawPressed"] == "false"
    clicks = s["r1_clicks"]
    assert clicks["mid"]["parts"]["draftPoints"] == 0 and clicks["mid"]["parts"]["drawing"] is False
    assert clicks["requests"]["regions"] == 0 and clicks["requests"]["failed"] == []


def test_UI_P6_02_그리던_꼭짓점이_있으면_되돌리기_단추는_꼭짓점을_지운다(run):
    r = run["steps"]["r2_undo_button"]
    assert r["before"]["parts"]["draftPoints"] == 2 and r["before"]["parts"]["regions"] == 1
    assert r["after"]["parts"]["draftPoints"] == 1 and r["after"]["parts"]["regions"] == 1
    assert r["requests"]["undo"] == 0 and r["requests"]["failed"] == []


def test_UI_P6_03_두_낟알에_걸친_영역의_알림은_까닭을_바르게_말한다(run):
    r = run["steps"]["r3_span"]
    assert r["requests"]["regions"] == 1 and r["requests"]["failed"] == []
    assert TEXT_OTHERS in r["after"]["live"]
    assert TEXT_SAMPLE_ADVICE not in r["after"]["live"]


def test_UI_P6_04_윤곽을_끄면_부분_영역도_꺼진다(run):
    r = run["steps"]["r4_toggle"]
    assert r["on"][3] > 0, r                       # 영역 채움이 보임
    assert r["off"][3] == 0, r                     # 윤곽을 끄면 영역도 없음(원래 색이 그대로 보임)
    assert r["again"] == r["on"]
    assert r["offState"]["outlinesPressed"] == "false"


def test_UI_P6_05_저장해_둔_영역을_읽으면_알린다(run):
    r = run["steps"]["r5_reopen"]
    assert r["parts"]["source"] == "draw" and r["info"]["parts"]["n_regions"] == 2
    assert r["info"]["parts"]["region_file"]["state"] == "loaded"
    assert r["fileNote"] == TEXT_LOADED


def test_콘솔_오류가_없다(run):
    for part, rep in run["reports"].items():
        w = rep["watch"]
        assert w["external"] == [] and w["noToken"] == [] and w["unexpected"] == [], (part, w)
