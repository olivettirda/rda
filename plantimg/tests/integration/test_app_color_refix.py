"""색 범주(Phase 5) 검증 재수정 흐름 시험: 검증 지적 UI-01~UI-10 을 실제 서버와 실제 브라우저로 봅니다.

하는 일
    1) tools/phase5_scenes.py 로 합성 장면(잎 두 장, 낟알 셋)을 만듭니다. 실제 사진이 아닙니다.
    2) 화면 서버를 하나 띄우고(test_app_color_e2e.ColorServer, 이 시험이 띄운 것만 PID 로 멈춤)
    3) node 로 tools/phase5_refix_e2e.js 를 돌려 본 것을 JSON 으로 받고, 이 파일에서 판단합니다.
node 나 Playwright 가 없으면 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다.
보고 JSON 과 캡처를 남기려면 환경 변수 PLANTIMG_E2E_KEEP 에 폴더를 주십시오(<폴더>/refix_shots/).

기대값의 출처: 검증 지적 글(재수정 지시)과 DESIGN_P5 12장(재수정에서 정한 화면 글). 글은 이 파일에 따로 적습니다.
"""

import json
import os
import subprocess
import sys

import pytest

from tests.integration.test_app_color_e2e import ColorServer
from tests.integration.test_app_e2e import _no_browser, _node_env

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E2E_JS = os.path.join(ROOT, "tools", "phase5_refix_e2e.js")
SCENES_PY = os.path.join(ROOT, "tools", "phase5_scenes.py")
NODE_TIMEOUT = 300

TEXT_RECIPE_STALE = "레시피가 바뀌어 다시 분석해야 합니다."
TEXT_SAMPLES_STALE = "표본색이 바뀌어 다시 분석해야 합니다."
TEXT_MISSING_ERROR = "표본이 없는 범주가 있어 분석하지 않았습니다"
TEXT_RESERVED = "'CON'은(는) Windows가 쓰는 이름이라 파일 이름으로 쓸 수 없습니다. 다른 이름을 넣어 주십시오."
TEXT_LONG = "레시피 이름은 40자까지 쓸 수 있습니다. 더 짧은 이름을 넣어 주십시오."


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("색 범주 재수정 (합성)"))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.abspath(keep) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    made = subprocess.run([sys.executable, SCENES_PY, base], capture_output=True, cwd=ROOT, timeout=120,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8"))
    assert made.returncode == 0, made.stderr.decode("utf-8", "replace")
    with open(os.path.join(base, "scene_truth.json"), encoding="utf-8") as f:
        truth = json.load(f)
    leaf, seed = truth["leaf"], truth["seed"]
    results = os.path.join(base, "결과 (재수정)")
    my_recipes = os.path.join(base, "내 레시피 (재수정)")
    os.makedirs(my_recipes, exist_ok=True)
    server = ColorServer(results, my_recipes)
    try:
        config = {"url": server.url,
                  "leaf": {"path": os.path.join(base, leaf["file"]), "categories": leaf["categories"],
                           "points": leaf["points"]},
                  "seed": {"path": os.path.join(base, seed["file"])},
                  "shots": os.path.join(out_dir, "refix_shots") if keep else None}
        config_path = os.path.join(out_dir, "refix_config.json")
        report_path = os.path.join(out_dir, "refix_report.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=1)
        if os.path.exists(report_path):
            os.remove(report_path)
        done = subprocess.run([node, E2E_JS, "--config", config_path, "--report", report_path], cwd=ROOT, env=env,
                              capture_output=True, timeout=NODE_TIMEOUT)
        assert os.path.isfile(report_path), "보고 파일이 없습니다: %s" % done.stderr.decode("utf-8", "replace")
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
    finally:
        server.stop()
    return {"report": report, "steps": report["steps"], "leaf": leaf, "my_recipes": my_recipes,
            "stderr": done.stderr.decode("utf-8", "replace")}


def step(run, name):
    if name not in run["steps"]:
        pytest.fail("흐름이 '%s' 단계까지 가지 못했습니다. 멈춘 곳: %s\n%s"
                    % (name, json.dumps(run["report"]["error"], ensure_ascii=False, indent=1), run["stderr"]))
    return run["steps"][name]


def test_흐름이_끝까지_간다(run):
    assert run["report"]["error"] is None, run["report"]["error"]
    assert run["report"]["done"] == ["refix"]
    assert run["report"]["watch"]["external"] == []


def test_UI05_레시피만_바꾼_사진의_안내는_레시피_때문이라고_적는다(run):
    s = step(run, "to_seed_color")
    assert s["photoRecipe"] == "seed_color" and s["status"] == "stale", s
    assert TEXT_RECIPE_STALE in s["missing"], s["missing"]
    assert TEXT_SAMPLES_STALE not in s["missing"], s["missing"]


def test_UI01_분석이_거절된_뒤_표본색_칸과_레시피_목록이_풀린다(run):
    s = step(run, "refused")
    assert s["requests"]["failed"] == ["400 POST /api/images/%s/analyze" % s["requests"]["failed"][0].split("/")[3]]
    assert s["busy"] == [], s["busy"]
    assert s["pickDisabled"] is False and s["addDisabled"] is False, s
    assert s["recipeLocked"] == "false", s
    assert not any(s["rowButtonsDisabled"]), s["rowButtonsDisabled"]
    assert any(TEXT_MISSING_ERROR in e for e in s["errors"]), s["errors"]


def test_UI01_진짜_마우스로_레시피를_바꿀_수_있다(run):
    s = step(run, "mouse_recipe")
    assert s["recipeId"] == "leaf_lesion", s


def test_UI04_모든_범주를_찍으면_표본_없음_오류가_사라진다(run):
    s = step(run, "picked_seed_color")
    assert s["samplesMissing"] == [], s
    assert not any(TEXT_MISSING_ERROR in e for e in s["errors"]), s["errors"]


def test_UI09_빠르게_누른_자리는_차례로_모두_들어간다(run):
    s = step(run, "rapid")
    n = len(run["leaf"]["categories"])
    assert s["requests"]["samples"] == n, s["requests"]
    assert s["requests"]["failed"] == [], s["requests"]
    assert s["samplesMissing"] == [], s
    assert [c[1] for c in s["counts"]] == ["표본 1개"] * n, s["counts"]


def test_UI09_찍은_직후_Ctrl_Z_는_답을_기다려_되돌리고_오류가_없다(run):
    s = step(run, "click_then_undo")
    assert s["requests"]["failed"] == [], s["requests"]
    assert s["requests"]["samples"] == 1 and s["requests"]["undo"] == 1, s["requests"]
    assert s["errors"] == [], s["errors"]
    n = len(run["leaf"]["categories"])
    assert [c[1] for c in s["counts"]] == ["표본 1개"] * n, s["counts"]


def test_UI06_범주_지우기와_표본_지우기의_글이_다르다(run):
    s = step(run, "buttons")
    assert s["remove"] and s["point"], s
    assert s["remove"] != s["point"], s
    assert s["remove"] == "범주 지우기" and s["point"] == "표본 지우기", s


@pytest.mark.parametrize("width", ["1100", "1440", "1920"])
def test_UI03_범례가_맞춤_보기의_사진과_물체를_가리지_않는다(run, width):
    o = step(run, "widths")[width]["overlap"]
    assert o["legendShown"] is True and o["legendInStage"] is True, o
    assert o["photoCovered"] == 0, o
    assert max(o["objectsCovered"]) == 0, o


@pytest.mark.parametrize("width", ["1100", "1440", "1920"])
def test_UI08_색_범주_단추가_있어도_도구_줄은_한_줄(run, width):
    c = step(run, "widths")[width]["chrome"]
    assert c["toolRows"] == 1, c
    assert c["toolsHeight"] <= 48.5, c


@pytest.mark.parametrize("width", ["1440", "1920"])
def test_UI07_범주_열_셋이_붙어도_1440_에서_표가_넘치지_않는다(run, width):
    c = step(run, "widths")[width]["chrome"]
    assert c["hiddenHeads"] == [], c
    assert c["scrollWidth"] <= c["clientWidth"], c


def test_UI02_레시피가_섞인_내보내기는_레시피별_장수를_보인다(run):
    s = step(run, "exported")
    assert "여러_레시피" in s["folder"], s
    want = "레시피별: 잎 변색·병반 1장 · 종자 형태 1장"
    assert s["recipes"] == want, s
    assert "잎 변색·병반 1장" in s["toast"] and "종자 형태 1장" in s["toast"], s["toast"]


def test_UI10_저장_칸은_무엇을_저장하는지_적는다(run):
    s = step(run, "save_box")
    assert s["recipeId"] == "seed_shape" and s["photoRecipe"] == "leaf_lesion", s
    assert "'종자 형태'" in s["note"], s["note"]
    assert "'잎 변색·병반'" in s["note"], s["note"]


def test_UI10_예약_이름과_긴_이름의_글(run):
    con, long = step(run, "save_names")
    assert con["error"] == TEXT_RESERVED, con
    assert long["error"] == TEXT_LONG, long
    assert os.listdir(run["my_recipes"]) == []


# --- 재확인 N1~N3(재수정 뒤 독립 재확인이 새로 찾은 것) ---------------------------------------------------------

TEXT_SAVE_SAMPLES = "지금 표본색도 함께 저장합니다."
TEXT_NO_CATEGORY_ERROR = "배경이 아닌 범주가 없어 분석하지 않았습니다"


def test_N2_표본색_레시피를_저장하면_표본색도_담는다고_적는다(run):
    s = step(run, "save_box_samples")
    assert s["recipeId"] == "leaf_lesion" and s["photoRecipe"] == "leaf_lesion", s
    assert TEXT_SAVE_SAMPLES in s["note"], s["note"]


@pytest.mark.parametrize("width", ["1100", "1440", "1920"])
def test_N1_px_단위에서도_잰_값은_말줄임으로_잘리지_않는다(run, width):
    c = step(run, "px_cells")[width]
    assert "is-compact" in c["cls"], c
    assert any("px" in h for h in c["units"]), c["units"]
    assert c["cut"] == [], c
    assert c["noteNoTitle"] == [], c


def test_N1_px_단위_1440_에서도_표가_넘치지_않는다(run):
    c = step(run, "px_cells")["1440"]
    assert c["scrollWidth"] <= c["clientWidth"], c


def test_N3_배경만_남아_거절된_뒤_되돌리면_거절_오류가_사라진다(run):
    refused = step(run, "bg_only_refused")
    assert any(TEXT_NO_CATEGORY_ERROR in e for e in refused["errors"]), refused["errors"]
    s = step(run, "undo_after_refused")
    assert [c[0] for c in s["counts"]] == ["배경", "괴사"], s["counts"]
    assert not any(TEXT_NO_CATEGORY_ERROR in e for e in s["errors"]), s["errors"]


def test_N3_거절된_뒤_분석할_수_없는_레시피로_바꾸면_앞_레시피의_거절_오류가_사라진다(run):
    refused = step(run, "bg_only_refused2")
    assert refused["recipeId"] == "seed_color", refused
    assert any(TEXT_MISSING_ERROR in e for e in refused["errors"]), refused["errors"]
    s = step(run, "recipe_after_refused")
    assert s["recipeId"] == "leaf_lesion", s
    assert [c[0] for c in s["counts"]] == ["배경"], s["counts"]   # 분석할 수 없는 갈래(배경만 남은 잎 변색·병반)
    assert s["requests"]["failed"] == [], s["requests"]
    assert not any(TEXT_NO_CATEGORY_ERROR in e for e in s["errors"]), s["errors"]
    assert not any(TEXT_MISSING_ERROR in e for e in s["errors"]), s["errors"]
