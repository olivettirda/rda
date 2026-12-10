"""화면 흐름 통합 시험: 레시피 파일에 settings 가 적혀 있을 때의 [기본값 쓰기](합치기 검증 재수정 SEAM-U1, 2026-12-10).

지적(SEAM-U1)
    레시피에 settings 가 적혀 있으면, 분석 전 사진에서 [기본값 쓰기]를 누른 화면은 엔진 기본값(토글, 까락·지경 제거 세기 0·
    원형)을 보였는데 서버는 레시피 파일의 값으로 분석했습니다. 화면은 엔진 기본값(/api/state 의 recipe.defaults)을, 서버는
    레시피 파일의 settings 를 바탕으로 삼았기 때문입니다. 이제 화면도 엔진 기본값 위에 레시피 파일의 값을 덮어 보입니다
    (plantimg/app/static/app.js 의 shownSettings). 지금 앱이 부르는 기본 레시피(seed_shape)는 settings 가 비어 있어 이 차이가
    보이지 않으므로, 이 시험은 settings 를 적은 레시피 파일로 서버를 띄웁니다.

하는 일
    1) 합성 정조 사진(600 dpi)을 한글·공백·괄호가 든 폴더에 만듭니다(tools/phase4_scenes.py --sg). 실제 사진이 아닙니다.
    2) 기본 레시피 파일을 읽어 settings 만 아래 RECIPE_SETTINGS 로 바꾼 사본을 임시 폴더에 씁니다.
    3) 그 레시피로 화면 서버를 띄웁니다(tests/integration/recipe_server.py. 앱의 시작 코드는 그대로이고 Session 의 recipe 만
       그 파일입니다. 앱에는 아직 레시피 파일을 고르는 인자가 없습니다).
    4) node 로 tools/phase4_recipe_e2e.js 를 돌립니다(Playwright 의 Chromium). 그 도구는 화면을 움직이고 본 것을 JSON 으로 적습니다.
    5) 그 JSON 을 이 파일에서 확인합니다.
node 나 Playwright(와 그 Chromium)가 없으면 이 파일의 시험은 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고
실패합니다(test_app_e2e.py 의 _no_browser 를 그대로 씁니다).

기대값의 출처
    - 화면에 보일 값: 레시피 파일에 적은 값(RECIPE_SETTINGS)과, 파일에 적지 않은 키(구멍 메우기)의 엔진 기본값
      (plantimg.pipeline.RECIPE_DEFAULTS['종자']). 파일에 적은 네 값은 엔진 기본값과 다르게 골랐고, 다르다는 것도 시험이
      봅니다(같으면 이 시험이 아무것도 가르지 못합니다). 구멍 메우기는 일부러 적지 않았습니다. 화면이 '레시피 파일의 값만'
      보이는 것도 틀린 것이라(파일에 없는 키는 엔진 기본값이어야 함), 그것을 가르려는 것입니다.
    - 분석 결과: 같은 사진을 plantimg.api.analyze_image 로 이 파일 안에서 다시 잰 값(행 수, 까락·지경 제거로 지운 픽셀 수·
      통째로 지워진 조각 수). 화면 서버를 거치지 않습니다.
    - 지우는 폭 글: 2N + 1 px 과 그 폭 × mm/px(docs/SPEC.md 5.3), 글의 꼴은 SG 화면 단계 B 에서 정한 것.
"""

import json
import os
import subprocess
import sys
import threading
import time

import pytest

from plantimg.api import analyze_image, read_image
from plantimg.pipeline import RECIPE_DEFAULTS
from plantimg.scale import mm_per_px_from_dpi, read_resolution
from tests.integration.test_app_e2e import START_TIMEOUT, Server, _folder_state, _no_browser, _node_env

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RECIPE_E2E_JS = os.path.join(ROOT, "tools", "phase4_recipe_e2e.js")
RECIPE_SERVER_PY = os.path.join(ROOT, "tests", "integration", "recipe_server.py")
SCENES_PY = os.path.join(ROOT, "tools", "phase4_scenes.py")
SEED_RECIPE = os.path.join(ROOT, "plantimg", "recipes", "seed_shape.json")
NODE_TIMEOUT = 300

# 레시피 파일에 적는 값. 엔진 기본값(분리 끔, 가장자리 제외 켬, 세기 0, 원형)과 모두 다릅니다. 구멍 메우기(fill)는 적지 않습니다.
RECIPE_SETTINGS = {"split": True, "exclude_edges": False, "thin_iterations": 3, "thin_kernel": "rect"}
# 그 레시피로 화면에 보이고 서버가 쓰는 값: 파일에 적은 값 + 적지 않은 키의 엔진 기본값(구멍 메우기 켬)
EFFECTIVE = dict(RECIPE_SETTINGS, fill=RECIPE_DEFAULTS["종자"]["fill"])
TYPED_BEFORE = "7"           # 분석 전에 세기 칸에 넣어 보는 값(레시피 파일의 3, 엔진 기본값 0 과 다름)
THIN_CHANGED = 5             # 분석한 뒤에 세기 칸에 넣는 값
THIN_OFF = "0이면 끕니다. 세기를 올릴수록 더 굵은 까락·지경까지 지웁니다."      # 세기 0 의 안내(고치기 전에 잘못 보이던 글)
ON = {True: "true", False: "false"}


class RecipeServer(Server):
    """Server 와 같되 tests/integration/recipe_server.py 로 띄웁니다(레시피 파일의 settings 를 쓰는 화면 서버)."""

    def __init__(self, recipe_path, results):
        env = dict(os.environ)
        env.update({"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"})
        self.lines = []
        self.url = None
        self._found = threading.Event()
        self.proc = subprocess.Popen([sys.executable, RECIPE_SERVER_PY, recipe_path, results], cwd=ROOT, env=env,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()
        if not self._found.wait(START_TIMEOUT) or self.url is None:
            self.stop()
            raise RuntimeError("서버가 뜨지 않았습니다: %s" % "".join(self.lines))
        self.port_ok = True


# ---------------------------------------------------------------------------
# 흐름 한 번
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """흐름을 한 번 돌리고 본 것을 모아 돌려줍니다. 이 파일의 시험이 모두 이 결과를 봅니다."""
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("레시피 설정 흐름 (합성)"))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.abspath(keep) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    made = subprocess.run([sys.executable, SCENES_PY, "--sg", os.path.join(base, "사진")], capture_output=True, cwd=ROOT,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8"), timeout=120)
    assert made.returncode == 0, made.stderr.decode("utf-8", "replace")
    scenes = json.loads(made.stdout.decode("utf-8").strip().splitlines()[-1])
    with open(SEED_RECIPE, encoding="utf-8") as f:
        recipe = json.load(f)
    assert recipe["settings"] == {}                       # 기본 레시피는 settings 가 비어 있습니다(그래서 따로 만듭니다)
    recipe["settings"] = dict(RECIPE_SETTINGS)
    recipe_dir = os.path.join(base, "레시피 (시험)")
    os.makedirs(recipe_dir)
    recipe_path = os.path.join(recipe_dir, "seed_with_settings.json")
    with open(recipe_path, "w", encoding="utf-8") as f:
        json.dump(recipe, f, ensure_ascii=False, indent=1)
    before = _folder_state(scenes["sg_folder"])
    server = RecipeServer(recipe_path, os.path.join(base, "결과 (레시피)"))
    try:
        config = {"url": server.url, "photo": scenes["sg"], "typed": TYPED_BEFORE, "thin": str(THIN_CHANGED)}
        config_path = os.path.join(out_dir, "recipe_config.json")
        report_path = os.path.join(out_dir, "recipe_report.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=1)
        started = time.monotonic()
        done = subprocess.run([node, RECIPE_E2E_JS, "--config", config_path, "--report", report_path], cwd=ROOT, env=env,
                              capture_output=True, timeout=NODE_TIMEOUT)
        seconds = time.monotonic() - started
        assert os.path.isfile(report_path), "보고 파일이 없습니다: %s" % done.stderr.decode("utf-8", "replace")
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
    finally:
        server.stop()
    return {"report": report, "steps": report["steps"], "scenes": scenes, "seconds": seconds,
            "node_exit": done.returncode, "node_stderr": done.stderr.decode("utf-8", "replace"),
            "before": before, "after": _folder_state(scenes["sg_folder"])}


@pytest.fixture(scope="module")
def engine(run):
    """같은 사진을 엔진으로 다시 잰 값(화면을 거치지 않음). 레시피 '종자', 자동 임계값(Otsu)은 화면의 기본값과 같습니다."""
    path = run["scenes"]["sg"]
    rgb = read_image(path)
    mm = mm_per_px_from_dpi(read_resolution(path)["dpi"])
    out = {"mm": mm}
    for name, settings in (("file", dict(RECIPE_SETTINGS)),
                           ("changed", dict(RECIPE_SETTINGS, thin_iterations=THIN_CHANGED)),
                           ("defaults", None)):
        res = analyze_image(rgb, auto={"method": "otsu"}, mm_per_px=mm, recipe="종자", settings=settings)
        out[name] = {"rows": len(res["rows"]), "removed_px": res["counts"]["thin_removed_px"],
                     "removed_pieces": res["counts"]["thin_removed_pieces"]}
    return out


def step(run, name):
    """그 단계에서 본 것. 흐름이 그 단계까지 가지 못했으면 멈춘 곳과 까닭을 보이며 실패합니다."""
    if name not in run["steps"]:
        pytest.fail("흐름이 '%s' 단계까지 가지 못했습니다. 멈춘 곳: %s\n%s"
                    % (name, json.dumps(run["report"]["error"], ensure_ascii=False, indent=1), run["node_stderr"]))
    return run["steps"][name]


def want_toggles(settings):
    return {key: ON[settings[key]] for key in ("split", "fill", "exclude_edges")}


def width_text(n, mm):
    """세기 N 의 지우는 폭 안내(축척이 있는 사진): '폭 X.XX mm(2N+1 px)보다 가는 부분을 지웁니다.'"""
    return "폭 %.2f mm(%d px)보다 가는 부분을 지웁니다." % ((2 * n + 1) * mm, 2 * n + 1)


def assert_screen(s, settings, mm):
    """화면의 토글 셋과 까락·지경 제거 칸이 그 설정을 보이는지."""
    assert s["toggles"] == want_toggles(settings)
    assert s["toggleWords"] == {k: ("켬" if settings[k] else "끔") for k in ("split", "fill", "exclude_edges")}
    assert s["thin"]["shown"] is True and s["thin"]["error"] == ""
    assert s["thin"]["value"] == str(settings["thin_iterations"])
    assert s["thin"]["kernel"] == settings["thin_kernel"]
    assert s["thin"]["help"] == width_text(settings["thin_iterations"], mm)
    assert s["app"] == {"shown": True, "iterations": settings["thin_iterations"], "kernel": settings["thin_kernel"],
                        "error": False}


def assert_result(s, given, settings, want):
    """서버의 결과가 그 설정으로 잰 것인지(설정 기록 given·resolved 와, 엔진으로 다시 잰 값)."""
    result = s["result"]
    assert result["given"] == given
    for key, value in settings.items():
        assert result["resolved"][key] == value, key
    assert (result["thin"]["iterations"], result["thin"]["kernel"]) == (settings["thin_iterations"],
                                                                         settings["thin_kernel"])
    assert result["rows"] == want["rows"]
    assert (result["thinRemovedPx"], result["thinRemovedPieces"]) == (want["removed_px"], want["removed_pieces"])


# ---------------------------------------------------------------------------
# 시험
# ---------------------------------------------------------------------------

def test_레시피_설정_흐름이_끝까지_갔다(run):
    report = run["report"]
    assert report["error"] is None, json.dumps(report["error"], ensure_ascii=False, indent=1)
    assert run["node_exit"] == 0, run["node_stderr"]
    assert list(run["steps"]) == ["opened", "typed_before_analysis", "reset_before_analysis", "analyzed_after_reset",
                                  "thin_changed", "reset_after_analysis"]


def test_시험의_레시피_값은_엔진_기본값과_모두_다르다(run, engine):
    """같은 값이 하나라도 있으면 '레시피 파일의 값을 보인다'와 '엔진 기본값을 보인다'를 가르지 못합니다. 분석 결과도 달라야
    합니다(행 수나 까락·지경 제거로 지운 픽셀 수)."""
    s = step(run, "opened")
    assert s["recipe"]["settings"] == RECIPE_SETTINGS
    for key, value in RECIPE_SETTINGS.items():
        assert s["recipe"]["defaults"][key] == RECIPE_DEFAULTS["종자"][key] != value, key
    assert "fill" not in RECIPE_SETTINGS and s["recipe"]["defaults"]["fill"] is True and EFFECTIVE["fill"] is True
    assert engine["file"] != engine["defaults"]
    assert engine["file"]["removed_px"] > 0 and engine["defaults"]["removed_px"] == 0
    assert engine["changed"]["removed_px"] > engine["file"]["removed_px"]


def test_분석_전에는_레시피_파일의_값이_보인다(run, engine):
    s = step(run, "opened")
    assert s["status"] == "ready" and s["result"] is None
    assert_screen(s, EFFECTIVE, engine["mm"])


def test_분석_전에_고친_값은_보내지_않고_기억만_한다(run, engine):
    s = step(run, "typed_before_analysis")
    assert s["status"] == "ready" and s["result"] is None
    typed = dict(EFFECTIVE, thin_iterations=int(TYPED_BEFORE), split=not EFFECTIVE["split"], fill=not EFFECTIVE["fill"])
    assert_screen(s, typed, engine["mm"])


def test_SEAM_U1_분석_전_기본값_쓰기는_레시피_파일의_값을_보인다(run, engine):
    """고치기 전에는 여기서 엔진 기본값이 보였습니다(분리 끔·가장자리 제외 켬, 세기 0·원형, '0이면 끕니다…').
    레시피 파일에 적지 않은 구멍 메우기는 엔진 기본값(켬)으로 돌아와야 합니다(앞 단계에서 껐습니다)."""
    s = step(run, "reset_before_analysis")
    assert s["status"] == "ready" and s["result"] is None            # 분석 전이라 아직 서버에 보내지 않았습니다
    assert_screen(s, EFFECTIVE, engine["mm"])
    assert s["thin"]["help"] != THIN_OFF
    assert s["thin"]["rectNote"] != ""                               # 정사각형 안내가 보입니다(원형이면 숨김)


def test_SEAM_U1_기본값_쓰기_뒤에_분석하면_화면에_보였던_값으로_잰다(run, engine):
    """[기본값 쓰기] 뒤에 보인 값과 서버가 쓴 값이 같습니다(서버는 레시피 파일의 settings 에서 시작합니다)."""
    shown = step(run, "reset_before_analysis")
    s = step(run, "analyzed_after_reset")
    assert s["status"] == "analyzed" and s["tableDimmed"] is False
    assert_result(s, RECIPE_SETTINGS, EFFECTIVE, engine["file"])
    assert_screen(s, EFFECTIVE, engine["mm"])
    assert (s["toggles"], s["thin"]["value"], s["thin"]["kernel"], s["thin"]["help"]) == (
        shown["toggles"], shown["thin"]["value"], shown["thin"]["kernel"], shown["thin"]["help"])
    assert "까락·지경 제거로 지운 픽셀 %d개" % engine["file"]["removed_px"] in s["thin"]["removed"]


def test_분석한_사진에서_세기를_바꾸면_레시피_파일의_값_위에_덮어쓴다(run, engine):
    s = step(run, "thin_changed")
    changed = dict(RECIPE_SETTINGS, thin_iterations=THIN_CHANGED)
    assert_result(s, changed, dict(EFFECTIVE, thin_iterations=THIN_CHANGED), engine["changed"])
    assert_screen(s, dict(EFFECTIVE, thin_iterations=THIN_CHANGED), engine["mm"])


def test_분석한_사진의_기본값_쓰기는_레시피_파일의_값으로_다시_분석한다(run, engine):
    s = step(run, "reset_after_analysis")
    assert s["status"] == "analyzed" and s["tableDimmed"] is False
    assert_result(s, RECIPE_SETTINGS, EFFECTIVE, engine["file"])
    assert_screen(s, EFFECTIVE, engine["mm"])


def test_최소_면적_칸은_기본값_쓰기_뒤에_다른_값을_보이지_않는다(run):
    """[기본값 쓰기] 뒤 분석 전에는 최소 면적 칸이 비어 있거나(서버가 정할 값을 화면이 아직 모름. SG 작업 전부터 이렇게 보임)
    분석 뒤에 보일 값과 같아야 합니다. 다른 값을 보이면 안 됩니다."""
    after = step(run, "analyzed_after_reset")["minArea"]
    assert after["value"] != ""
    assert step(run, "reset_before_analysis")["minArea"]["value"] in ("", after["value"])
    assert step(run, "reset_after_analysis")["minArea"] == after


def test_레시피_설정_흐름에_콘솔_오류와_실패한_요청과_외부_요청이_없다(run):
    step(run, "reset_after_analysis")
    watch = run["report"]["watch"]
    assert watch["unexpected"] == [] and watch["expected"] == [] and watch["pending"] == []
    assert watch["external"] == [] and watch["noToken"] == []
    assert watch["tiles"] == watch["tiles_ok"] and watch["tiles"] > 0
    assert watch["withToken"] >= 4                                   # 열기 1, 분석 3(분석, 세기, 기본값 쓰기)을 지켜봤는지


def test_레시피_설정_흐름은_원본_사진_폴더를_바꾸지_않는다(run):
    assert run["after"] == run["before"] and len(run["before"]) > 0
