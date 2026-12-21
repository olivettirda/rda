"""색 범주(Phase 5) 화면 흐름 통합 시험: 실제 서버와 실제 브라우저로 표본색 찍기부터 내보내기까지 갑니다(DESIGN_P5 6.3).

하는 일
    1) tools/phase5_scenes.py 로 합성 장면 둘(잎 두 장 860×940, 낟알 셋)을 한글·공백·괄호가 든 폴더에 만듭니다.
       실제 사진이 아닙니다. 정답은 깨끗한 판의 픽셀 수입니다(scene_truth.json).
    2) 화면 서버를 하나 띄웁니다(python -m plantimg.app --no-browser --port 0 --results <임시> --my-recipes <임시>).
    3) node 로 tools/phase5_color_e2e.js 를 돌립니다(Playwright 의 Chromium, 기기 픽셀 2배). 그 도구는 화면을 움직이고
       본 것을 JSON 으로 적습니다.
    4) 그 JSON 과 결과 폴더·내 레시피 폴더를 이 파일에서 확인합니다.
node 나 Playwright(와 그 Chromium)가 없으면 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다
(test_app_e2e.py 의 _no_browser 를 그대로 씁니다).

기대값의 출처
    - 범주 비율: 장면 정답(깨끗한 판의 픽셀 수). 번짐 판을 재므로 0.5 %p 안을 봅니다(DESIGN_P5 6.1)
    - 표본색: 서버가 적은 찍은 점에서 plantimg.segment.sample_color(지름 9)로 이 파일이 다시 센 값. 완전 일치
    - 겹쳐 보기 화소: 그 범주 첫 표본색(알파 255), 배경 범주·물체 밖은 알파 0(plantimg/app/viewer.py category_overlay 의 정의)
    - 화면 글: DESIGN_P5 5장과 화면 구현에서 정한 글(아래 상수. 구현의 상수를 쓰지 않습니다)
보고 JSON 과 캡처를 남기려면 환경 변수 PLANTIMG_E2E_KEEP 에 폴더를 주십시오(캡처는 <폴더>/shots/ 에 남습니다).
"""

import csv
import glob
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time

import numpy as np
import pytest
from scipy import ndimage

from plantimg.api import read_image
from plantimg.segment import sample_color
from tests.integration.test_app_e2e import START_TIMEOUT, URL_MARK, _folder_state, _no_browser, _node_env

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E2E_JS = os.path.join(ROOT, "tools", "phase5_color_e2e.js")
SCENES_PY = os.path.join(ROOT, "tools", "phase5_scenes.py")
NODE_TIMEOUT = 300
TOLERANCE_PCT = 0.5            # 정답과 화면 비율의 차이 상한(%p, DESIGN_P5 6.1)
SAVE_NAME = "잎 병반 (시험)"

LEAF_NAME = "잎 변색·병반"
SEED_COLOR_NAME = "종자 색 비율"
SEED_SHAPE_NAME = "종자 형태"
TEXT_DROPPED = "레시피를 바꿔 보내지 않은 설정은 버렸습니다."
TEXT_MEAN_NOTE = "평균 색은 같은 장비·같은 설정으로 찍은 사진끼리만 비교합니다."
# 범례 아래 글: 첫 문장만 보이고 둘째 문장은 [자세히] 안(Phase 8 P8-24, 사용자 확인 2026-12-21)
TEXT_LEGEND_NOTE = "분석한 물체 안만 칠합니다(내가 뺀 물체는 칠하고, 프로그램이 뺀 가장자리·작은 물체는 칠하지 않습니다)."
TEXT_LEGEND_MORE = "QA 그림에는 사진 전체의 분류를 칠합니다."
TEXT_SUMMARY_NOTE = ("사진에서 잰 면적비입니다(무게비가 아닙니다). 물체 안에서 배경으로 분류된 픽셀이 있으면 합이 100보다 "
                     "작습니다.")
TEXT_MISMATCH = "이 사진은 '%s'으로 분석했습니다. 지금 레시피는 '%s'입니다." % (LEAF_NAME, SEED_SHAPE_NAME)
TEXT_OVERWRITE_ASK = "같은 이름의 내 레시피가 있습니다. 덮어쓸까요?"


# ---------------------------------------------------------------------------
# 장면과 서버
# ---------------------------------------------------------------------------

def _check_points(truth_masks, names, points, min_depth=6.0, min_gap=20.0):
    """범주마다 겹쳐 보기 화소를 볼 점(픽셀 가운데): 그 범주 안으로 min_depth px 이상 들어가고, 표본 점에서 min_gap px
    이상 떨어진 픽셀 가운데 가장 깊은 곳. 표본 점 둘레의 표시(동그라미)가 화소를 가리지 않게 떨어뜨립니다."""
    out = {}
    for k, name in enumerate(names):
        mask = truth_masks == k
        depth = ndimage.distance_transform_edt(np.pad(mask, 1, constant_values=False))[1:-1, 1:-1]
        ys, xs = np.mgrid[0:mask.shape[0], 0:mask.shape[1]]
        px, py = points[name]
        far = (xs + 0.5 - px) ** 2 + (ys + 0.5 - py) ** 2 >= min_gap ** 2
        ok = np.where((depth >= min_depth) & far, depth, 0.0)
        y, x = np.unravel_index(int(np.argmax(ok)), ok.shape)
        assert ok[y, x] >= min_depth, "범주 '%s' 에서 볼 점을 찾지 못했습니다" % name
        out[name] = [float(x) + 0.5, float(y) + 0.5]
    return out


class ColorServer:
    """python -m plantimg.app --no-browser --port 0 --results <폴더> --my-recipes <폴더>. 이 시험이 띄운 것만 PID 로 멈춥니다."""

    def __init__(self, results, my_recipes):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        self.lines = []
        self.url = None
        self._found = threading.Event()
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "plantimg.app", "--no-browser", "--port", "0", "--results", results,
             "--my-recipes", my_recipes], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()
        if not self._found.wait(START_TIMEOUT) or self.url is None:
            self.stop()
            raise RuntimeError("서버가 뜨지 않았습니다: %s" % "".join(self.lines))

    def _read(self):
        for raw in self.proc.stdout:
            line = raw.decode("utf-8", "replace")
            self.lines.append(line)
            if line.startswith(URL_MARK) and self.url is None:
                self.url = line[len(URL_MARK):].strip()
                self._found.set()
        self._found.set()

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(10)
        self._reader.join(5)


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """색 범주 흐름을 한 번 돌리고 본 것을 모아 돌려줍니다. 이 파일의 시험이 모두 이 결과를 봅니다."""
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("색 범주 흐름 (합성)"))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.abspath(keep) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    made = subprocess.run([sys.executable, SCENES_PY, base], capture_output=True, cwd=ROOT, timeout=120,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8"))
    assert made.returncode == 0, made.stderr.decode("utf-8", "replace")
    with open(os.path.join(base, "scene_truth.json"), encoding="utf-8") as f:
        truth = json.load(f)
    spec = importlib.util.spec_from_file_location("plantimg_phase5_scenes_e2e", SCENES_PY)
    scenes_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scenes_mod)
    _, leaf_truth, leaf_names, _ = scenes_mod.leaf_scene(scenes_mod._synth())
    leaf = truth["leaf"]
    seed = truth["seed"]
    checks = _check_points(leaf_truth, leaf_names, leaf["points"])
    leaf_path = os.path.join(base, leaf["file"])
    seed_path = os.path.join(base, seed["file"])
    folder = os.path.dirname(leaf_path)
    before = _folder_state(folder)
    results = os.path.join(base, "결과 (색 범주)")
    my_recipes = os.path.join(base, "내 레시피 (시험)")
    os.makedirs(my_recipes, exist_ok=True)
    server = ColorServer(results, my_recipes)
    try:
        config = {"url": server.url, "saveName": SAVE_NAME,
                  "leaf": {"path": leaf_path, "categories": leaf["categories"], "points": leaf["points"],
                           "checks": checks, "objects": len(leaf["objects"])},
                  "seed": {"path": seed_path, "categories": seed["categories"], "points": seed["points"],
                           "objects": len(seed["objects"])},
                  "shots": os.path.join(out_dir, "shots") if keep else None}
        config_path = os.path.join(out_dir, "color_config.json")
        report_path = os.path.join(out_dir, "color_report.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=1)
        if os.path.exists(report_path):
            os.remove(report_path)
        started = time.monotonic()
        done = subprocess.run([node, E2E_JS, "--config", config_path, "--report", report_path], cwd=ROOT, env=env,
                              capture_output=True, timeout=NODE_TIMEOUT)
        seconds = time.monotonic() - started
        assert os.path.isfile(report_path), "보고 파일이 없습니다: %s" % done.stderr.decode("utf-8", "replace")
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
    finally:
        server.stop()
    return {"report": report, "steps": report["steps"], "truth": truth, "checks": checks, "seconds": seconds,
            "leaf_rgb": read_image(leaf_path), "seed_rgb": read_image(seed_path), "results": results,
            "my_recipes": my_recipes, "node_exit": done.returncode,
            "node_stderr": done.stderr.decode("utf-8", "replace"), "before": before, "after": _folder_state(folder),
            "server_lines": server.lines}


def step(run, name):
    """그 단계에서 본 것. 흐름이 그 단계까지 가지 못했으면 멈춘 곳과 까닭을 보이며 실패합니다."""
    if name not in run["steps"]:
        pytest.fail("흐름이 '%s' 단계까지 가지 못했습니다. 멈춘 곳: %s\n%s"
                    % (name, json.dumps(run["report"]["error"], ensure_ascii=False, indent=1), run["node_stderr"]))
    return run["steps"][name]


def match(rows, objects):
    """결과 행과 정답 물체를 경계 상자 가운데 ↔ 무게중심으로 짝짓습니다."""
    out = []
    for t in objects:
        cx, cy = t["centroid"]
        best = min(rows, key=lambda r: (r["bbox"][0] + r["bbox"][2] / 2.0 - cx) ** 2
                   + (r["bbox"][1] + r["bbox"][3] / 2.0 - cy) ** 2)
        out.append((best, t))
    return out


def samples_of(api):
    return {c["name"]: c for c in api["info"]["settings"]["samples"]}


# ---------------------------------------------------------------------------
# 흐름 전체
# ---------------------------------------------------------------------------

def test_색_범주_흐름이_끝까지_갔다(run):
    report = run["report"]
    assert report["error"] is None, json.dumps(report["error"], ensure_ascii=False, indent=1)
    assert report["done"] == ["color"]
    assert run["node_exit"] == 0, run["node_stderr"]


def test_콘솔_오류와_밖으로_나간_요청이_없다(run):
    for name, w in run["report"]["watch"].items():
        assert w["external"] == [], (name, w["external"])
        assert w["unexpected"] == [], (name, w["unexpected"])
        assert w["noToken"] == [], (name, w["noToken"])
        assert w["pending"] == [], (name, w["pending"])


def test_원본_사진_폴더는_그대로다(run):
    assert run["before"] == run["after"]


# ---------------------------------------------------------------------------
# 레시피 바꾸기·표본색 찍기
# ---------------------------------------------------------------------------

def test_레시피를_바꾸면_보내지_않은_설정을_버리고_실패한_요청이_없다(run):
    s = step(run, "recipe_switched")
    assert s["requests"]["failed"] == []
    assert s["toast"].endswith(TEXT_DROPPED) or TEXT_DROPPED in s["toast"], s["toast"]
    c = s["color"]
    assert c["recipeId"] == "leaf_lesion"
    assert c["samplesShown"] is True
    assert c["methodShown"] is False and c["thresholdShown"] is False
    assert c["meanColorNote"] == TEXT_MEAN_NOTE
    names = {i["id"]: i for i in c["recipeItems"]}
    assert names["leaf_lesion"]["selected"] is True
    assert names["leaf_lesion"]["name"].endswith(LEAF_NAME)
    assert [x["name"] for x in c["categories"]] == run["truth"]["leaf"]["categories"]
    assert s["problems"] == [], s["problems"]


def test_찍는_동안_분석_요청이_없고_다음_빈_범주로_넘어간다(run):
    s = step(run, "picked")
    names = run["truth"]["leaf"]["categories"]
    assert s["requests"]["analyze"] == 0 and s["requests"]["jobs"] == 0, s["requests"]
    assert s["requests"]["samples"] == len(names)
    assert s["requests"]["failed"] == []
    after = [p["selectedAfter"] for p in s["picked"]]
    # 찍고 나면 다음 빈 범주가 골라집니다. 마지막은 빈 범주가 없어 그대로 둡니다
    assert after[:-1] == names[1:], after
    assert s["picked"][-1]["missing"] == []
    assert all(row["measured"] for row in s["color"]["categories"]), s["color"]["categories"]
    assert s["problems"] == [], s["problems"]


def test_표본색은_엔진의_스포이트_값과_같다(run):
    s = step(run, "picked")
    samples = samples_of(s["api"])
    rgb = run["leaf_rgb"]
    for name, (px, py) in run["truth"]["leaf"]["points"].items():
        point = samples[name]["points"][0]
        assert abs(point["x"] - int(px)) <= 1 and abs(point["y"] - int(py)) <= 1, (name, point, px, py)
        assert list(point["rgb"]) == list(sample_color(rgb, point["x"], point["y"], diameter=9)), name


def test_되돌리기는_표본_하나를_빼고_다시_하기는_되살린다(run):
    assert step(run, "undone")["color"]["samplesMissing"] == [run["truth"]["leaf"]["categories"][-1]]
    s = step(run, "redone")
    assert s["color"]["samplesMissing"] == []
    assert s["requests"]["analyze"] == 0 and s["requests"]["jobs"] == 0, s["requests"]


# ---------------------------------------------------------------------------
# 분석 결과
# ---------------------------------------------------------------------------

def test_찍기를_끝내면_분석을_한_번_한다(run):
    s = step(run, "analyzed")
    assert s["requests"]["analyze"] == 1, s["requests"]
    assert s["requests"]["failed"] == []
    assert s["color"]["pickButton"]["pressed"] == "false"
    assert s["problems"] == [], s["problems"]


def test_잎_범주_비율이_정답과_0점5퍼센트포인트_안이다(run):
    s = step(run, "analyzed")
    rows = s["api"]["result"]["rows"]
    lines = []
    for row, t in match(rows, run["truth"]["leaf"]["objects"]):
        for name, want in t["pct"].items():
            got = row["values"]["cat_pct:" + name]
            lines.append((name, round(got, 3), round(want, 3)))
            assert abs(got - want) <= TOLERANCE_PCT, (name, got, want)
    print(lines)


def test_표에_범주_비율_열과_요약_줄이_있다(run):
    s = step(run, "analyzed")
    c = s["color"]
    for name in run["truth"]["leaf"]["categories"][1:]:
        assert any(h.startswith(name) and "비율" in h for h in c["heads"]), (name, c["heads"])
    assert not any(h.startswith("배경") for h in c["heads"]), c["heads"]
    assert c["summaryCategory"].startswith("범주 평균 비율"), c["summaryCategory"]
    assert c["summaryCategoryNote"] == TEXT_SUMMARY_NOTE


def test_겹쳐_보기_범례와_진하기(run):
    s = step(run, "overlay60")
    legend = s["color"]["legend"]
    assert legend is not None
    assert legend["items"] == run["truth"]["leaf"]["categories"][1:]
    assert legend["chips"] == len(legend["items"])
    assert legend["alpha"] == "60 %"
    assert legend["note"] == TEXT_LEGEND_NOTE and legend["noteShown"] is True
    assert legend["more"] == {"summary": "자세히", "open": False, "text": TEXT_LEGEND_MORE}, legend["more"]
    assert s["color"]["categoryButton"]["pressed"] == "true"
    assert s["problems"] == [], s["problems"]
    assert s["pixelAudit"]["offHue"] == 0, s["pixelAudit"]


def test_겹쳐_보기_그림은_첫_표본색이고_배경은_투명하다(run):
    s = step(run, "overlay60")
    over = s["overlay"]
    assert over["status"] == 200
    samples = samples_of(step(run, "analyzed")["api"])
    for name, px in over["pixels"].items():
        if samples[name]["background"]:
            assert px[3] == 0, (name, px)
        else:
            assert px == list(samples[name]["points"][0]["rgb"]) + [255], (name, px)


def test_진하기_100은_범주색_0은_사진이다(run):
    samples = samples_of(step(run, "analyzed")["api"])
    full = step(run, "overlay100")["tile"]
    none = step(run, "overlay0")["tile"]
    rgb = run["leaf_rgb"]
    for name, (x, y) in run["checks"].items():
        photo = rgb[int(y) - 2:int(y) + 3, int(x) - 2:int(x) + 3].reshape(-1, 3).mean(axis=0)
        zero = np.array(none[name][:3], float)
        assert np.abs(zero - photo).max() <= 12, (name, none[name], photo.tolist())
        if samples[name]["background"]:
            continue
        want = np.array(samples[name]["points"][0]["rgb"], float)
        assert np.abs(np.array(full[name][:3], float) - want).max() <= 2, (name, full[name], want.tolist())


def test_1100px_에서도_잘리지_않고_범례가_사진_칸_안에_있다(run):
    s = step(run, "w1100")
    assert s["legendInside"] is True
    assert s["problems"] == [], s["problems"]


def test_어두운_화면도_감사를_지난다(run):
    s = step(run, "dark")
    assert s["problems"] == [], s["problems"]
    assert s["pixelAudit"]["offHue"] == 0, s["pixelAudit"]
    assert s["color"]["legend"] is not None


# ---------------------------------------------------------------------------
# 내보내기·레시피 저장
# ---------------------------------------------------------------------------

def test_내보낸_CSV_에_범주_비율_열이_있고_값이_화면과_같다(run):
    s = step(run, "exported")
    files = glob.glob(os.path.join(run["results"], "**", "*.csv"), recursive=True)
    assert files, run["results"]
    rows = s["api"]["result"]["rows"]
    found = False
    for path in files:
        with open(path, encoding="utf-8-sig", newline="") as f:
            table = list(csv.reader(f))
        head = table[0]
        if "건전_비율_%" not in head:
            continue
        found = True
        for name in run["truth"]["leaf"]["categories"][1:]:
            k = head.index(name + "_비율_%")
            got = sorted(float(line[k]) for line in table[1:] if line and line[k] not in ("", None))
            want = sorted(r["values"]["cat_pct:" + name] for r in rows if not r.get("user_excluded"))
            assert len(got) == len(want), (name, got, want)
            for g, w in zip(got, want):
                assert abs(g - w) <= 0.01, (name, g, w)
    assert found, files


def test_레시피로_저장하고_덮어쓰고_새로_고쳐도_내_레시피에_있다(run):
    s = step(run, "saved")
    assert SAVE_NAME in s["savedToast"], s["savedToast"]
    assert s["askText"] == TEXT_OVERWRITE_ASK
    assert SAVE_NAME in s["overwrittenToast"], s["overwrittenToast"]
    files = [f for f in os.listdir(run["my_recipes"]) if f.endswith(".json")]
    assert len(files) == 1, files
    with open(os.path.join(run["my_recipes"], files[0]), encoding="utf-8") as f:
        saved = json.load(f)
    assert json.dumps(saved, ensure_ascii=False).count(SAVE_NAME) >= 1
    mine = [i for i in s["color"]["recipeItems"] if i["group"] == "내 레시피"]
    assert [i["name"] for i in mine] == [SAVE_NAME], s["color"]["recipeItems"]
    # 기본 넷과 내 레시피 하나가 목록을 굴리지 않고 다 보입니다(1440 × 900)
    assert all(i["inView"] for i in s["color"]["recipeItems"]), s["color"]["recipeItems"]
    assert all(i["inView"] for i in step(run, "mismatch")["color"]["recipeItems"])


# ---------------------------------------------------------------------------
# 낟알 색 비율·다른 레시피로 분석한 사진
# ---------------------------------------------------------------------------

def test_종자_색_비율이_정답과_0점5퍼센트포인트_안이다(run):
    s = step(run, "seed_color")
    assert s["color"]["recipeId"] == "seed_color"
    rows = s["api"]["result"]["rows"]
    assert len(rows) == len(run["truth"]["seed"]["objects"])
    for row, t in match(rows, run["truth"]["seed"]["objects"]):
        for name, want in t["pct"].items():
            got = row["values"]["cat_pct:" + name]
            assert abs(got - want) <= TOLERANCE_PCT, (name, got, want)
    samples = samples_of(s["api"])
    for name in run["truth"]["seed"]["categories"]:
        point = samples[name]["points"][0]
        assert list(point["rgb"]) == list(sample_color(run["seed_rgb"], point["x"], point["y"], diameter=9)), name


def test_다른_레시피로_분석한_사진은_안내와_다시_분석_단추를_보인다(run):
    s = step(run, "mismatch")
    c = s["color"]
    assert c["recipeId"] == "seed_shape"
    assert c["photoRecipe"] == "leaf_lesion"
    assert c["mismatch"] == TEXT_MISMATCH
    assert c["reanalyzeShown"] is True
    assert s["problems"] == [], s["problems"]


def test_캡처를_남겼다(run):
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    if not keep:
        return          # 캡처를 남기지 않는 돌림(건너뜀 수를 늘리지 않으려고 그냥 지납니다)
    shots = os.path.join(os.path.abspath(keep), "shots")
    want = ["p5_%02d_%s.png" % (k, n) for k, n in ((1, "recipe"), (2, "picking"), (3, "samples_done"), (4, "result"),
                                                  (5, "overlay60"), (6, "overlay100"), (7, "seed_color"),
                                                  (8, "mismatch"), (9, "overlay_dark"), (10, "1100"))]
    missing = [w for w in want if not os.path.isfile(os.path.join(shots, w))]
    assert missing == [], missing
