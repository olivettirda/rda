"""Phase 5(색 범주) 단위 시험이 함께 쓰는 도움 함수(시험 파일 아님. DESIGN_P5 6.2).

장면은 tools/phase5_scenes.py 로 만들고(scene_truth.json), 화면 서버 손님은 test_app_api.Api 꼴입니다.
"""

import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_app_api import COOKIE, PORT, TOKEN, Api  # noqa: E402

from plantimg.app.server import create_app  # noqa: E402
from plantimg.app.session import Session  # noqa: E402


def load_scenes_tool():
    spec = importlib.util.spec_from_file_location("plantimg_phase5_scenes",
                                                  os.path.join(ROOT, "tools", "phase5_scenes.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_scenes(base):
    """장면 ㄱ·ㄴ 을 base 에 만들고 정답 dict 를 돌려줍니다('leaf'·'seed' 에 'path' 를 더함)."""
    tool = load_scenes_tool()
    truth = tool.make(str(base))
    for key in ("leaf", "seed"):
        truth[key]["path"] = os.path.join(str(base), *truth[key]["file"].split("/"))
        truth[key]["clean_path"] = os.path.join(str(base), *truth[key]["clean_file"].split("/"))
    with open(os.path.join(str(base), "scene_truth.json"), encoding="utf-8") as f:
        assert json.load(f)["leaf"]["points"] == truth["leaf"]["points"]
    return truth


def make_client(tmp_path, recipe=None, my_recipes_dir="내 레시피", name="결과", jobs=None):
    """Session(my_recipes_dir=tmp 아래 폴더) 와 Flask 손님. my_recipes_dir 가 None 이면 내 레시피 없음."""
    mine = os.path.join(str(tmp_path), my_recipes_dir) if my_recipes_dir is not None else None
    kw = {"jobs": jobs} if jobs is not None else {}
    session = Session(recipe=recipe, results_dir=os.path.join(str(tmp_path), name),
                      app_info={"program": "plantimg", "version": "시험"}, memory_probe=lambda: None,
                      my_recipes_dir=mine, **kw)
    app = create_app(token=TOKEN, cookie=COOKIE, port=PORT, session=session, reveal=None, dialog_runner=None,
                     dialog_platform="linux", run_id="시험")
    return Api(app)


def put_recipe(api, recipe, image_id=None, base_version=None):
    body = {"recipe": recipe}
    if image_id is not None:
        body["image_id"] = image_id
        body["base_version"] = api.version(image_id) if base_version is None else base_version
    return api.put("/api/recipe", body)


def samples_req(api, image_id, action, base_version=None, **body):
    body = dict(body, action=action)
    body["base_version"] = api.version(image_id) if base_version is None else base_version
    return api.post("/api/images/%s/samples" % image_id, body)


def pick_all(api, image_id, points, order):
    """범주 순서(order)대로 scene_truth 의 점을 찍습니다. 돌려주는 값: 마지막 응답 본문."""
    body = None
    for name in order:
        x, y = points[name]
        r = samples_req(api, image_id, "add_point", category=name, x=x, y=y)
        assert r.status_code == 200, r.get_json()
        body = r.get_json()
    return body


def match_objects(rows, truth_objects):
    """결과 행(/result 의 rows)과 정답 물체를 무게중심으로 짝짓습니다: [(행, 정답)]. 행의 자리는 경계 상자 가운데."""
    def centre(r):
        x, y, w, h = r["bbox"]
        return x + w / 2.0, y + h / 2.0
    out = []
    for t in truth_objects:
        cx, cy = t["centroid"]
        best = min(rows, key=lambda r: (centre(r)[0] - cx) ** 2 + (centre(r)[1] - cy) ** 2)
        out.append((best, t))
    return out


# ---------------------------------------------------------------------------
# 엔진을 직접 부르는 시험(②·⑤)이 쓰는 도움 함수
# ---------------------------------------------------------------------------

MM_600 = 25.4 / 600
ANALYZED_AT = "2026-12-20T09:00:00+09:00"


def load_synth():
    """tests/acceptance/synth.py(C02 장면)를 importlib 로 읽습니다(그 파일은 고치지 않음)."""
    spec = importlib.util.spec_from_file_location("plantimg_acceptance_synth_p5",
                                                  os.path.join(ROOT, "tests", "acceptance", "synth.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def samples_from_points(rgb, points, order, image):
    """scene_truth 의 점(픽셀 중심)으로 세션과 같은 꼴의 표본색 목록(2.2, image_id 없음)을 만듭니다."""
    import math
    from plantimg.segment import sample_color
    out = []
    for name in order:
        x, y = points[name]
        fx, fy = math.floor(x), math.floor(y)
        rgbv = [int(v) for v in sample_color(rgb, fx, fy, diameter=9)]
        out.append({"name": name, "background": name == "배경",
                    "points": [{"rgb": rgbv, "x": fx, "y": fy, "image": image}]})
    return out


def engine_samples(samples):
    return {c["name"]: [tuple(p["rgb"]) for p in c["points"]] for c in samples}


def analyze_samples(rgb, samples, recipe, mm=MM_600, with_color=True, settings=None):
    from plantimg.pipeline import analyze_image
    bg = [c["name"] for c in samples if c["background"]]
    return analyze_image(rgb, samples=engine_samples(samples), mm_per_px=mm, recipe=recipe,
                         settings=dict(settings or {}), background=bg, with_color=with_color)


def sha256_file(path):
    import hashlib
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def color_entry(path, result, samples=None, excluded=(), mm=MM_600, category=True, color=True):
    """export_results 의 사진 항목(세션 _export_work 와 같은 키). samples 가 있으면 QA 용 키도 붙입니다."""
    res = dict(result)
    res["category_labels"] = None                 # 세션처럼 범주 지도를 넘기지 않음(내보낼 때 다시 셈)
    e = {"path": path, "sha256": sha256_file(path), "result": res, "user_excluded": list(excluded),
         "scale": {"mm_per_px": mm, "method": "dpi", "source": "시험(600 dpi)"} if mm else None,
         "read_notes": [], "analyzed_at": ANALYZED_AT, "size_bytes": os.path.getsize(path)}
    if category:
        e["category_columns"] = True
    if color:
        e["color_columns"] = True
    if samples is not None:
        e["category_samples"] = engine_samples(samples)
        e["category_names"] = [c["name"] for c in samples]
        e["category_colors"] = {c["name"]: tuple(c["points"][0]["rgb"]) for c in samples}
        e["category_background"] = [c["name"] for c in samples if c["background"]]
        e["samples"] = samples
    return e
