"""마무리 수정(2026-12-09)에서 서버와 정적 파일을 고친 것을 확인합니다.

지적 번호와 시험
- U-09   [목록에서 빼기]: POST /api/images/<id>/remove. 뺀 사진은 GET /api/state 와 내보내기 대상에서 빠지고, 원본 파일은
         그대로입니다. 그 사진을 읽거나 분석하는 중이면 409 입니다. 같은 경로를 다시 열면 분석·뺀 물체·되돌리기 기록이
         돌아옵니다('이미 열린 사진'이 아님). 그사이 파일이 바뀌었으면 읽을 때 앞의 다시 읽기 규칙대로 새로 읽습니다.
         축척이 섞여 막힌 내보내기의 권고에는 목록에서 빼는 길을 한 문장 덧붙입니다.
- D-10   물체가 0개여도 서버는 최소 면적으로 지운 조각 수(counts.specks_removed)를 줍니다(화면이 그 수로 글을 고릅니다).
- D-03, R2-01, R2-02, R2-03  화면 쪽 수정이 정적 파일(index.html, app.css, app.js)에 들어 있는지 봅니다.
         화면의 동작은 tests/integration/test_app_e2e.py 의 다섯째 흐름이 실제 브라우저로 봅니다.

장면: 합성 현미 스캔(tools/phase3_qa.make_seed_scan)의 조각(600 × 400)과 잡티만 있는 합성 사진
(tools/phase4_scenes.make_specks). 실제 사진(samples/)이 아닙니다.

기대값의 출처
- 글: 이 시험 안에 따로 적은 글(글자 그대로 봅니다). 화면 글은 docs/PHASE4_PLAN.md 22장에도 같은 글자로 있어야 합니다.
- 물체 수·지운 조각 수: 이 시험 안에서 analyze_image 를 불러 얻은 값.
"""

import csv
import hashlib
import importlib.util
import os
import re
import shutil
import threading
import time

import numpy as np
import pytest

from plantimg.api import analyze_image, read_image, write_image
from plantimg.app.jobs import JobQueue
from plantimg.app.server import TOKEN_HEADER, create_app
from plantimg.app.session import Session

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATIC = os.path.join(ROOT, "plantimg", "app", "static")
PLAN = os.path.join(ROOT, "docs", "PHASE4_PLAN.md")
PORT = 8765
BASE = "http://127.0.0.1:%d" % PORT
TOKEN = "시험-토큰-아님-마무리-수정".encode("utf-8").hex()
COOKIE = "cookie-for-finish-fixes-0123456789"
WAIT_S = 120.0
MM_600 = 1000.0 / 23622                      # 600 dpi 를 PNG pHYs(px/m)로 적은 값에서 나온 mm/px
CHANGED_NOTICE = "'%s'가 연 뒤에 바뀌어 새로 읽었습니다. 다시 분석해 주십시오."
MIXED_ONE = "이 사진의 축척을 정해 주십시오. 이 사진 없이 내보내려면 사진 목록에서 빼 주십시오."
MIXED_MANY = "이 사진들의 축척을 정해 주십시오. 이 사진들 없이 내보내려면 사진 목록에서 빼 주십시오."
BUSY_LOAD = ("사진을 읽는 중이라 받지 않았습니다.", "읽기가 끝난 뒤 다시 해 주십시오.")

# 이번에 화면(app.js)에 새로 적은 글. 글자 그대로 한 번씩 있어야 하고, 계획 문서 22장에도 있어야 합니다.
NEW_TEXTS = [
    "분석이 끝나면 이어서 내보냅니다.",                                        # R2-01
    "물체를 찾지 못했습니다.",                                                  # D-10 (뒤에 지운 조각 수와 할 일이 붙습니다)
    "최소 면적을 낮춰 보십시오.",                                              # D-10
    "최소 면적이나 임계값을 낮춰 보십시오.",                                    # D-10 (수동 임계값)
    "목록에서 빼기",                                                          # U-09 (버튼 이름)
    "원본 파일은 그대로입니다.",                                               # U-09
    "다시 열면 분석과 뺀 물체가 돌아옵니다.",                                   # U-09
    "분석과 뺀 물체를 되살렸습니다.",                                           # U-09 (다시 열었을 때)
]
# 수와 함께 이어 붙여 만드는 글의 조각(app.js 에 이 조각이 그대로 있어야 합니다)
NEW_PARTS = [
    "' 최소 면적보다 작아 지운 조각이 '",                                       # D-10
    "'개 있습니다. '",
    "'사진 1장을 목록에서 뺐습니다. '",                                         # U-09
    "'목록에서 뺐던 사진 '",
    "'장을 다시 열었습니다. '",
]


def load_tool(name):
    spec = importlib.util.spec_from_file_location(name + "_for_app_finish_fixes", os.path.join(ROOT, "tools", name + ".py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    """합성 현미 스캔의 조각 셋(내용이 다른 사진)과 잡티만 있는 사진. mm 사진에는 PNG 에 600 dpi 를 적습니다."""
    tool = load_tool("phase3_qa")
    scenes = load_tool("phase4_scenes")
    base = str(tmp_path_factory.mktemp("마무리 수정 (합성)"))
    full, _ = tool.make_seed_scan()
    crops = {"first": full[:400, :600], "second": full[400:800, 600:1200], "third": full[300:700, 200:800]}
    paths = {}
    for name, crop in crops.items():
        path = os.path.join(base, "조각 %s.png" % name)
        write_image(path, np.ascontiguousarray(crop))
        tool._add_png_dpi(path, 600)
        paths[name] = path
    specks = os.path.join(base, "잡티.png")
    write_image(specks, scenes.make_specks())
    tool._add_png_dpi(specks, 600)
    paths["specks"] = specks
    rows = {name: len(analyze_image(read_image(paths[name]), auto=True, mm_per_px=MM_600, recipe="종자")["rows"])
            for name in crops}
    assert all(n >= 2 for n in rows.values()), rows
    return {"base": base, "paths": paths, "rows": rows, "speck_count": scenes.SPECK_COUNT}


class Api:
    """시험 손님. 첫 화면을 불러 쿠키를 받고, POST·PUT 에는 토큰 머리글과 Origin 을 붙입니다."""

    def __init__(self, app):
        self.session = app.config["PLANTIMG"]["session"]
        self.c = app.test_client()
        assert self.c.get("/", base_url=BASE).status_code == 200

    def get(self, url):
        return self.c.get(url, base_url=BASE)

    def post(self, url, body=None, method="POST"):
        kw = {"json": body} if body is not None else {}
        return self.c.open(url, method=method, base_url=BASE, headers={TOKEN_HEADER: TOKEN, "Origin": BASE}, **kw)

    def wait_job(self, job_id):
        end = time.monotonic() + WAIT_S
        while True:
            view = self.get("/api/jobs/%s" % job_id).get_json()
            if view["status"] in ("done", "error", "superseded"):
                return view
            assert time.monotonic() < end, view
            time.sleep(0.02)

    def job(self, resp):
        assert resp.status_code == 202, resp.get_json()
        return self.wait_job(resp.get_json()["job_id"])

    def done(self, resp):
        view = self.job(resp)
        assert view["status"] == "done", view
        return view["result"]

    def failed(self, resp):
        view = self.job(resp)
        assert view["status"] == "error", view
        return view["error"]

    def info(self, image_id):
        r = self.get("/api/images/%s" % image_id)
        assert r.status_code == 200, r.get_json()
        return r.get_json()

    def state(self):
        r = self.get("/api/state")
        assert r.status_code == 200, r.get_json()
        return r.get_json()

    def result(self, image_id):
        r = self.get("/api/images/%s/result" % image_id)
        assert r.status_code == 200, r.get_json()
        return r.get_json()

    def load(self, image_id, **body):
        return self.post("/api/images/%s/load" % image_id, body or None)

    def analyze(self, image_id, **body):
        body.setdefault("base_version", self.info(image_id)["version"])
        return self.post("/api/images/%s/analyze" % image_id, body)

    def edit(self, image_id, action, labels):
        return self.post("/api/images/%s/edit" % image_id,
                         {"action": action, "labels": labels, "base_version": self.info(image_id)["version"]})

    def remove(self, image_id):
        return self.post("/api/images/%s/remove" % image_id)

    def open(self, *paths):
        r = self.post("/api/open", {"paths": list(paths)})
        assert r.status_code == 200, r.get_json()
        return r.get_json()


@pytest.fixture
def api(tmp_path):
    session = Session(results_dir=str(tmp_path / "결과 (시험)"), app_info={"program": "plantimg", "version": "시험"},
                      memory_probe=lambda: None)
    client = Api(create_app(token=TOKEN, cookie=COOKIE, port=PORT, session=session, dialog_platform="linux",
                            run_id="시험"))
    yield client
    session.close()


def assert_error(resp, status, code):
    assert resp.status_code == status, (resp.status_code, resp.get_data(as_text=True))
    err = resp.get_json()["error"]
    assert err["code"] == code, err
    assert isinstance(err["message"], str) and err["message"].strip() and isinstance(err["advice"], str)
    assert "!" not in err["message"] + err["advice"]
    assert resp.headers["Cache-Control"] == "no-store"
    return resp.get_json()


def copies(scene, tmp_path, plan):
    """plan: [(폴더 이름, 파일 이름, 장면 키, dpi 를 남길지)] → 사본의 경로 목록. dpi 를 남기지 않으면 축척 없는 사진입니다."""
    out = []
    for folder_name, file_name, key, keep_dpi in plan:
        folder = tmp_path / folder_name
        folder.mkdir(exist_ok=True)
        path = str(folder / file_name)
        if keep_dpi:
            shutil.copyfile(scene["paths"][key], path)
        else:
            write_image(path, read_image(scene["paths"][key]))      # 픽셀만 다시 씁니다(해상도 정보 없음)
        out.append(path)
    return out


def open_and_analyze(api, paths):
    ids = [item["id"] for item in api.open(*paths)["added"]]
    assert len(ids) == len(paths)
    for image_id in ids:
        api.done(api.load(image_id))
        api.done(api.analyze(image_id))
    return ids


def file_state(path):
    st = os.stat(path)
    with open(path, "rb") as f:
        return st.st_size, st.st_mtime_ns, hashlib.sha256(f.read()).hexdigest()


def overwrite(path, source):
    """사본을 다른 합성 사진으로 덮어씁니다(쓰는 사람이 스캔을 다시 해 같은 이름으로 저장한 경우)."""
    shutil.copyfile(source, path)
    stamp = os.stat(path).st_mtime_ns + 5_000_000_000
    os.utime(path, ns=(stamp, stamp))


def result_folders(api):
    root = api.session.results_dir
    return sorted(os.listdir(root)) if os.path.isdir(root) else []


def names_of(listing):
    return [item["name"] for item in listing]


# ---------------------------------------------------------------------------
# U-09: 목록에서 빼기
# ---------------------------------------------------------------------------

def test_U09_빼면_목록과_내보내기에서_빠지고_원본은_그대로다(api, scene, tmp_path):
    """mm 사진과 축척 없는 사진을 함께 내보내면 막힙니다. 축척 없는 사진을 목록에서 빼면 나머지만 나갑니다.
    뺀 사진의 원본 파일은 바이트와 시각까지 그대로이고, 그 폴더에 새 파일이 생기지 않습니다."""
    mm, px = copies(scene, tmp_path, [("사진 mm (합성)", "가.png", "first", True),
                                      ("사진 px (합성)", "나.png", "second", False)])
    first, second = open_and_analyze(api, [mm, px])
    assert api.result(second)["unit"] == "px" and api.result(first)["unit"] == "mm"
    before = file_state(px)
    err = api.failed(api.post("/api/export", {}))
    assert err["code"] == "unit_mixed" and err["names"] == ["나.png"]
    assert err["message"] == "'나.png'에 축척이 없어 mm 표에 넣을 수 없습니다."
    assert err["advice"] == MIXED_ONE, "권고 뒤에 목록에서 빼는 길을 한 문장 덧붙입니다"
    assert result_folders(api) == []

    r = api.remove(second)
    assert r.status_code == 200, r.get_json()
    assert r.headers["Cache-Control"] == "no-store"
    body = r.get_json()
    assert sorted(body) == ["current", "images", "next_id", "removed"]
    assert body["removed"] == {"id": second, "name": "나.png", "folder": os.path.dirname(px)}
    assert names_of(body["images"]) == ["가.png"] and body["next_id"] == first
    assert body["current"] is None, "지금 보던 사진을 뺐으므로 지금 보는 사진은 비어 있습니다"
    state = api.state()
    assert names_of(state["images"]) == ["가.png"] and state["current"] is None
    assert_error(api.get("/api/images/%s" % second), 404, "not_found_image")
    assert_error(api.get("/api/images/%s/result" % second), 404, "not_found_image")
    assert_error(api.remove(second), 404, "not_found_image")           # 두 번 빼지 못합니다

    out = api.done(api.post("/api/export", {}))
    assert names_of(out["images"]) == ["가.png"] and out["n_rows"] == scene["rows"]["first"]
    assert len(result_folders(api)) == 1
    with open(os.path.join(out["folder"], "개체별_결과.csv"), encoding="utf-8-sig", newline="") as f:
        table = list(csv.reader(f))
    assert set(line[0] for line in table[1:]) == {"가.png"}
    assert file_state(px) == before, "원본 파일은 건드리지 않습니다"
    assert os.listdir(os.path.dirname(px)) == ["나.png"]
    # 뺀 사진만 골라 내보낼 수도 없습니다(목록에 없는 사진입니다)
    assert_error(api.post("/api/export", {"image_ids": [second]}), 404, "not_found_image")


def test_U09_축척_없는_사진이_여럿이면_권고도_여러_장의_말로_붙는다(api, scene, tmp_path):
    paths = copies(scene, tmp_path, [("사진 mm (합성)", "가.png", "first", True),
                                     ("사진 px (합성)", "나.png", "second", False),
                                     ("사진 px (합성)", "다.png", "third", False)])
    ids = open_and_analyze(api, paths)
    err = api.failed(api.post("/api/export", {}))
    assert err["code"] == "unit_mixed" and err["names"] == ["나.png", "다.png"]
    assert err["advice"] == MIXED_MANY
    # 한 장만 빼면 아직 막히고(남은 한 장의 말로), 둘 다 빼면 나갑니다
    assert api.remove(ids[1]).status_code == 200
    err = api.failed(api.post("/api/export", {}))
    assert err["names"] == ["다.png"] and err["advice"] == MIXED_ONE
    assert api.remove(ids[2]).status_code == 200
    assert names_of(api.done(api.post("/api/export", {}))["images"]) == ["가.png"]


def test_U09_같은_경로를_다시_열면_분석과_뺀_물체와_되돌리기가_돌아온다(api, scene, tmp_path):
    """뺐다가 다시 연 사진은 같은 번호로 돌아오고('이미 열린 사진'이 아님), 분석하지 않아도 결과가 있습니다.
    뺐던 물체는 빠진 채이고, 되돌리기 기록도 남아 그 빼기를 되돌릴 수 있습니다."""
    (path, other) = copies(scene, tmp_path, [("사진 (합성)", "가.png", "first", True),
                                             ("사진 (합성)", "나.png", "second", True)])
    first, second = open_and_analyze(api, [path, other])
    api.done(api.load(first))
    edited = api.edit(first, "exclude", [2])
    assert edited.status_code == 200, edited.get_json()
    before_info = api.info(first)
    before_result = api.result(first)
    assert before_result["summary"]["user_excluded"] == [2] and before_info["history"]["can_undo"] is True

    assert api.remove(first).status_code == 200
    assert names_of(api.state()["images"]) == ["나.png"]
    again = api.open(path)
    assert [(item["id"], item["name"], item["status"]) for item in again["added"]] == [(first, "가.png", "analyzed")]
    assert again["restored"] == [first] and again["skipped"] == [], "이미 열린 사진으로 건너뛰지 않습니다"
    assert sorted(names_of(again["images"])) == ["가.png", "나.png"]
    # 픽셀은 간직하지 않으므로 다시 읽습니다. 파일이 그대로이면 알림 없이 앞의 분석이 그대로입니다.
    loaded = api.done(api.load(first))
    assert not loaded.get("notice")
    info = api.info(first)
    assert info["analyzed"] is True and info["version"] == before_info["version"]
    assert info["history"] == before_info["history"]
    result = api.result(first)
    assert result["summary"]["user_excluded"] == [2]
    assert [row["label"] for row in result["rows"]] == [row["label"] for row in before_result["rows"]]
    assert [row["values"] for row in result["rows"]] == [row["values"] for row in before_result["rows"]]
    assert [row["mark"] for row in result["rows"]] == [row["mark"] for row in before_result["rows"]]
    undone = api.post("/api/images/%s/undo" % first, {"base_version": info["version"]})
    assert undone.status_code == 200, undone.get_json()
    assert api.result(first)["summary"]["user_excluded"] == []
    # 다시 연 사진은 내보내기 대상으로 돌아옵니다
    assert sorted(names_of(api.done(api.post("/api/export", {}))["images"])) == ["가.png", "나.png"]
    # 다시 연 뒤에 같은 경로를 또 넣으면 그때는 이미 열린 사진입니다(되살릴 것이 남아 있지 않습니다)
    r = api.post("/api/open", {"paths": [path]})
    body = r.get_json()
    skipped = body["skipped"] if r.status_code == 200 else body["error"].get("skipped", body.get("skipped", []))
    assert [item["code"] for item in skipped] == ["already_open"]


def test_U09_그사이_파일이_바뀌면_다시_읽기_규칙대로_새로_읽는다(api, scene, tmp_path):
    """뺀 뒤에 같은 이름으로 다른 사진을 저장하고 다시 열었습니다. 읽을 때 서버가 바뀐 것을 알아채 앞 분석을 지우고
    '새로 읽었습니다'를 알립니다(연 채로 바뀐 사진과 같은 규칙)."""
    (path,) = copies(scene, tmp_path, [("사진 (합성)", "가.png", "first", True)])
    (image_id,) = open_and_analyze(api, [path])
    assert api.edit(image_id, "exclude", [1]).status_code == 200
    assert api.remove(image_id).status_code == 200
    overwrite(path, scene["paths"]["second"])
    again = api.open(path)
    assert again["restored"] == [image_id]
    loaded = api.done(api.load(image_id))
    assert loaded["notice"] == CHANGED_NOTICE % "가.png"
    info = api.info(image_id)
    assert info["analyzed"] is False and info["status"] == "ready"
    assert info["history"]["can_undo"] is False, "바뀐 사진의 앞 기록은 남기지 않습니다"
    api.done(api.analyze(image_id))
    assert len(api.result(image_id)["rows"]) == scene["rows"]["second"], "새로 읽은 사진으로 분석합니다"


MM_300 = 1000.0 / 11811                     # 300 dpi 를 PNG pHYs(px/m)로 적은 값에서 나온 mm/px


def resave_dpi(path, dpi):
    """같은 이름으로 해상도만 바꿔 다시 저장합니다(쓰는 사람이 스캔 설정을 고쳐 다시 저장한 경우). 픽셀은 그대로입니다."""
    write_image(path, read_image(path))
    load_tool("phase3_qa")._add_png_dpi(path, dpi)
    stamp = os.stat(path).st_mtime_ns + 5_000_000_000
    os.utime(path, ns=(stamp, stamp))


def scale_of(info):
    s = info["scale"]
    return {"dpi": s["dpi"], "mm_per_px": s["mm_per_px"], "from": s["from"], "file_dpi": (s["file"] or {}).get("dpi")}


def test_V2_01_읽지_않은_사진을_빼고_dpi_를_바꿔_다시_열면_새_dpi_로_잰다(api, scene, tmp_path):
    """한 번도 보지 않은(읽지 않은) 사진을 빼고, 같은 이름으로 300 dpi 로 다시 저장한 뒤 다시 열었습니다.
    읽은 적이 없어 '바뀐 사진' 규칙(SHA-256)이 걸리지 않으므로, 서버가 뺄 때의 600 dpi 를 되살리면 mm 값이 2배
    (면적 4배) 틀립니다. 다시 연 바로 그때부터 지금 파일의 300 dpi 이고, 분석 값도 300 dpi 로 엔진이 잰 값입니다."""
    paths = copies(scene, tmp_path, [("사진 (합성)", "가.png", "first", True), ("사진 (합성)", "나.png", "second", True)])
    first, second = [item["id"] for item in api.open(*paths)["added"]]
    api.done(api.load(first))
    assert scale_of(api.info(second)) == {"dpi": 599.9988, "mm_per_px": MM_600, "from": "file",
                                          "file_dpi": [599.9988, 599.9988]}
    assert api.remove(second).status_code == 200
    resave_dpi(paths[1], 300)
    again = api.open(paths[1])
    assert again["restored"] == [second], "번호는 그대로 돌아옵니다"
    want = {"dpi": 299.9994, "mm_per_px": MM_300, "from": "file", "file_dpi": [299.9994, 299.9994]}
    assert scale_of(api.info(second)) == want, "뺄 때의 600 dpi 를 되살리지 않습니다"
    loaded = api.done(api.load(second))
    assert not loaded.get("notice"), "본 적 없는 사진이라 '바뀌어 새로 읽었다'고 하지 않습니다"
    assert scale_of(api.info(second)) == want
    api.done(api.analyze(second))
    result = api.result(second)
    assert result["unit"] == "mm" and result["scale"]["mm_per_px"] == MM_300
    rows = analyze_image(read_image(paths[1]), auto=True, mm_per_px=MM_300, recipe="종자")["rows"]
    area = next(c["key"] for c in result["columns"] if c["engine_key"] == "Area")
    assert rows and [row["values"][area] for row in result["rows"]] == [row["Area"] for row in rows]
    assert scale_of(api.info(first))["mm_per_px"] == MM_600, "다른 사진은 그대로입니다"


def test_V2_01_목록에_둔_채_읽기_전에_dpi_가_바뀌어도_읽을_때_새_dpi_를_쓴다(api, scene, tmp_path):
    """뿌리가 같은 경우: 연 뒤 한 번도 보지 않은 사진을 목록에 둔 채 같은 이름으로 300 dpi 로 다시 저장했습니다.
    처음 읽을 때 지금 파일의 해상도를 다시 보고 그 값을 씁니다(연 때 읽어 둔 600 dpi 를 쓰지 않습니다)."""
    (path,) = copies(scene, tmp_path, [("사진 (합성)", "가.png", "first", True)])
    (image_id,) = [item["id"] for item in api.open(path)["added"]]
    assert scale_of(api.info(image_id))["mm_per_px"] == MM_600
    resave_dpi(path, 300)
    loaded = api.done(api.load(image_id))
    assert not loaded.get("notice")
    assert scale_of(api.info(image_id)) == {"dpi": 299.9994, "mm_per_px": MM_300, "from": "file",
                                            "file_dpi": [299.9994, 299.9994]}
    api.done(api.analyze(image_id))
    assert api.result(image_id)["scale"]["mm_per_px"] == MM_300
    # 읽은 뒤에 dpi 를 바꾸면 그때는 '바뀐 사진' 규칙입니다(앞 분석을 지우고 알림)
    resave_dpi(path, 600)
    reloaded = api.done(api.load(image_id, reload=True))
    assert reloaded["notice"] == CHANGED_NOTICE % "가.png"
    info = api.info(image_id)
    assert scale_of(info)["mm_per_px"] == MM_600 and info["analyzed"] is False


def test_V2_01_읽지_않은_사진에_사용자가_정한_축척은_그대로_두고_파일_값만_새로_적는다(api, scene, tmp_path):
    """같은 폴더의 첫 사진에 1200 dpi 를 넣고 [같은 폴더에 적용]으로 읽지 않은 둘째 사진에도 적용했습니다.
    둘째 사진을 빼고 300 dpi 로 다시 저장한 뒤 다시 열면, 사용자가 정한 1200 dpi 는 그대로이고 '파일에 적힌 값'만
    300 dpi 입니다. 그 적용을 되돌리면 뺄 때의 600 dpi 가 아니라 지금 파일의 300 dpi 로 돌아갑니다."""
    paths = copies(scene, tmp_path, [("사진 (합성)", "가.png", "first", True), ("사진 (합성)", "나.png", "second", True)])
    first, second = [item["id"] for item in api.open(*paths)["added"]]
    api.done(api.load(first))
    r = api.post("/api/images/%s/scale" % first, {"method": "dpi", "dpi": 1200, "base_version": api.info(first)["version"]},
                 method="PUT")
    assert r.status_code == 200, r.get_json()
    r = api.post("/api/images/%s/scale/apply-folder" % first, {"base_version": api.info(first)["version"]})
    assert r.status_code == 200 and r.get_json()["applied"] == 1, r.get_json()
    assert scale_of(api.info(second))["from"] == "folder"
    assert api.remove(second).status_code == 200
    resave_dpi(paths[1], 300)
    assert api.open(paths[1])["restored"] == [second]
    info = api.info(second)
    assert scale_of(info) == {"dpi": 1200.0, "mm_per_px": 25.4 / 1200, "from": "folder", "file_dpi": [299.9994, 299.9994]}
    assert info["history"]["can_undo"] is True
    undone = api.post("/api/images/%s/undo" % second, {"base_version": info["version"]})
    assert undone.status_code == 200, undone.get_json()
    assert scale_of(api.info(second)) == {"dpi": 299.9994, "mm_per_px": MM_300, "from": "file",
                                          "file_dpi": [299.9994, 299.9994]}, "되돌려도 옛 600 dpi 로 가지 않습니다"


def test_U09_뺀_자리_다음_사진을_알려_주고_읽지_못한_사진은_건너뛴다(api, scene, tmp_path):
    """next_id: 뺀 자리의 다음 사진, 뒤에 없으면 앞쪽에서 가장 가까운 사진, 없으면 None. 읽지 못한 사진은 건너뜁니다.
    지금 보던 사진을 빼면 서버는 메모리의 사진을 내려놓습니다(타일을 더 주지 않습니다)."""
    paths = copies(scene, tmp_path, [("사진 (합성)", "가.png", "first", True), ("사진 (합성)", "나.png", "second", True),
                                     ("사진 (합성)", "라.png", "third", True)])
    broken = str(tmp_path / "사진 (합성)" / "다.png")
    with open(broken, "wb") as f:
        f.write("이것은 PNG 가 아닙니다(시험).".encode("utf-8"))
    added = api.open(str(tmp_path / "사진 (합성)"))["added"]
    assert names_of(added) == ["가.png", "나.png", "다.png", "라.png"]
    a, b, c, d = [item["id"] for item in added]
    assert api.job(api.load(c))["status"] == "error"                   # 읽지 못한 사진
    assert api.info(c)["status"] == "failed"
    api.done(api.load(b))
    assert api.state()["current"] == b
    assert api.get("/api/images/%s/tiles/0/0_0.jpg" % b).status_code == 200
    body = api.remove(b).get_json()
    assert body["next_id"] == d and body["current"] is None, "바로 뒤의 읽지 못한 사진(다.png)은 건너뜁니다"
    assert api.state()["current"] is None
    assert api.get("/api/images/%s/tiles/0/0_0.jpg" % b).status_code == 404
    api.done(api.load(a))
    body = api.remove(d).get_json()                                    # 보고 있지 않은 마지막 사진
    assert body["next_id"] == a and body["current"] == a, "뒤에 없으면 앞쪽에서 가장 가까운 사진입니다"
    assert api.get("/api/images/%s/tiles/0/0_0.jpg" % a).status_code == 200, "보던 사진은 그대로 있습니다"
    body = api.remove(a).get_json()
    assert body["next_id"] is None and names_of(body["images"]) == ["다.png"]
    body = api.remove(c).get_json()
    assert body["next_id"] is None and body["images"] == [] and api.state()["images"] == []


def test_U09_분석하는_중인_사진은_빼지_않는다(api, scene, tmp_path):
    """분석 작업을 붙잡아 두려고 세션의 분석 단계 하나를 잠깐 멈춥니다. 그동안의 빼기는 409 'busy' 이고 사진은 남습니다."""
    (path,) = copies(scene, tmp_path, [("사진 (합성)", "가.png", "first", True)])
    (image_id,) = [item["id"] for item in api.open(path)["added"]]
    api.done(api.load(image_id))
    gate, entered = threading.Event(), threading.Event()
    real = api.session._analysis_steps

    def slow(*args, **kwargs):
        entered.set()
        assert gate.wait(WAIT_S)
        return real(*args, **kwargs)

    api.session._analysis_steps = slow
    try:
        started = api.analyze(image_id)
        assert started.status_code == 202
        assert entered.wait(WAIT_S)
        body = assert_error(api.remove(image_id), 409, "busy")
        assert body["state"]["id"] == image_id and body["state"]["busy"] is True
        assert names_of(api.state()["images"]) == ["가.png"]
    finally:
        gate.set()
        api.session._analysis_steps = real
    assert api.job(started)["status"] == "done"
    assert api.remove(image_id).status_code == 200


def test_U09_읽는_중인_사진은_빼지_않는다(api, scene, tmp_path):
    """읽기 작업을 붙잡아 두려고 세션의 사진 읽기를 잠깐 멈춥니다. 그동안의 빼기는 409 'busy_load' 입니다.
    다른 사진은 뺄 수 있습니다."""
    paths = copies(scene, tmp_path, [("사진 (합성)", "가.png", "first", True), ("사진 (합성)", "나.png", "second", True)])
    first, second = [item["id"] for item in api.open(*paths)["added"]]
    gate, entered = threading.Event(), threading.Event()
    real = api.session._read_rgb

    def slow(*args, **kwargs):
        entered.set()
        assert gate.wait(WAIT_S)
        return real(*args, **kwargs)

    api.session._read_rgb = slow
    try:
        started = api.load(first)
        assert started.status_code == 202
        assert entered.wait(WAIT_S)
        err = assert_error(api.remove(first), 409, "busy_load")["error"]
        assert (err["message"], err["advice"]) == BUSY_LOAD
        assert names_of(api.state()["images"]) == ["가.png", "나.png"]
        assert api.remove(second).status_code == 200, "읽고 있지 않은 사진은 뺄 수 있습니다"
    finally:
        gate.set()
        api.session._read_rgb = real
    assert api.job(started)["status"] == "done"
    assert api.remove(first).status_code == 200 and api.state()["images"] == []


def test_U09_빼기_요청도_다른_POST_와_같은_규칙을_따른다(api, scene, tmp_path):
    """토큰 머리글, Origin, 메서드, 본문, 없는 사진: 다른 POST 와 같은 답(번호와 오류 모양)입니다. 막힌 요청은 아무것도 빼지 않습니다."""
    (path,) = copies(scene, tmp_path, [("사진 (합성)", "가.png", "first", True)])
    (image_id,) = [item["id"] for item in api.open(path)["added"]]
    url = "/api/images/%s/remove" % image_id
    assert_error(api.c.post(url, base_url=BASE, headers={"Origin": BASE}), 403, "bad_token")
    assert_error(api.c.post(url, base_url=BASE, headers={TOKEN_HEADER: "0" * len(TOKEN), "Origin": BASE}), 403,
                 "bad_token")
    assert_error(api.c.post(url, base_url=BASE, headers={TOKEN_HEADER: TOKEN, "Origin": "http://example.com"}), 403,
                 "bad_origin")
    assert_error(api.get(url), 405, "method_not_allowed")
    assert_error(api.post(url, method="PUT"), 405, "method_not_allowed")
    assert_error(api.c.post(url, base_url=BASE, data="{본문이 아님", content_type="application/json",
                            headers={TOKEN_HEADER: TOKEN, "Origin": BASE}), 400, "bad_request")
    assert_error(api.post("/api/images/p99/remove"), 404, "not_found_image")
    assert names_of(api.state()["images"]) == ["가.png"], "막힌 요청은 아무것도 빼지 않습니다"
    assert api.remove(image_id).status_code == 200


def test_U09_내보내는_동안_뺀_사진은_그_내보내기에는_그대로_나간다(api, scene, tmp_path, monkeypatch):
    """내보내기 작업은 시작할 때 사진의 사본을 떠 둡니다. 그 뒤의 빼기는 다음 내보내기부터 반영됩니다
    (화면은 내보내는 동안 [목록에서 빼기]를 받지 않습니다)."""
    import plantimg.app.session as S
    paths = copies(scene, tmp_path, [("사진 (합성)", "가.png", "first", True), ("사진 (합성)", "나.png", "second", True)])
    first, second = open_and_analyze(api, paths)
    gate, entered = threading.Event(), threading.Event()
    real = S.engine.export_results

    def slow(*args, **kwargs):
        entered.set()
        assert gate.wait(WAIT_S)
        return real(*args, **kwargs)

    monkeypatch.setattr(S.engine, "export_results", slow)
    try:
        started = api.post("/api/export", {})
        assert started.status_code == 202
        assert entered.wait(WAIT_S)
        assert api.remove(second).status_code == 200
    finally:
        gate.set()
    assert sorted(names_of(api.done(started)["images"])) == ["가.png", "나.png"]
    monkeypatch.setattr(S.engine, "export_results", real)
    assert names_of(api.done(api.post("/api/export", {}))["images"]) == ["가.png"]


def test_작업_줄은_그_사진의_작업이_돌거나_기다리는지_알려_준다():
    jobs = JobQueue()
    gate, started = threading.Event(), threading.Event()

    def slow(report):
        started.set()
        gate.wait(WAIT_S)
        return {}

    try:
        first = jobs.submit("load", slow, image_id="p1")
        second = jobs.submit("load", lambda report: {}, image_id="p2")
        assert started.wait(WAIT_S)
        assert jobs.active_for("p1") is True, "도는 작업"
        assert jobs.active_for("p2") is True, "기다리는 작업"
        assert jobs.active_for("p3") is False
    finally:
        gate.set()
    jobs.wait(first, WAIT_S)
    jobs.wait(second, WAIT_S)
    assert jobs.active_for("p1") is False and jobs.active_for("p2") is False, "끝난 작업은 세지 않습니다"
    jobs.close()


# ---------------------------------------------------------------------------
# D-10: 물체가 0개일 때 서버가 주는 값
# ---------------------------------------------------------------------------

def test_D10_물체가_0개여도_서버는_지운_조각_수를_준다(api, scene):
    """화면은 이 수(counts.specks_removed)와 프로그램이 뺀 물체 수(summary.auto_excluded)로 0개 안내의 글을 고릅니다."""
    path = scene["paths"]["specks"]
    again = analyze_image(read_image(path), auto=True, mm_per_px=MM_600, recipe="종자")
    assert len(again["rows"]) == 0 and again["counts"]["specks_removed"] == scene["speck_count"] == 3
    (image_id,) = open_and_analyze(api, [path])
    result = api.result(image_id)
    assert result["rows"] == [] and result["counts"]["specks_removed"] == 3
    assert result["summary"]["n"] == 0 and result["summary"]["auto_excluded"] == 0
    assert result["settings"]["method"] == "otsu"


# ---------------------------------------------------------------------------
# 정적 파일: 화면 글, 도구 막대의 '주의 N', [목록에서 빼기], 이어 내보내기
# ---------------------------------------------------------------------------

def strip_css_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def css_blocks(css):
    """주석을 뺀 CSS → [(media 앞머리, 선택자, 선언 글)]. @media 안은 한 단계만 풉니다."""
    out, pos, css = [], 0, strip_css_comments(css)

    def walk(text, media):
        pos = 0
        while True:
            start = text.find("{", pos)
            if start < 0:
                return
            depth = 0
            for end in range(start, len(text)):
                if text[end] == "{":
                    depth += 1
                elif text[end] == "}":
                    depth -= 1
                    if depth == 0:
                        break
            prelude = " ".join(text[pos:start].split())
            body = text[start + 1:end]
            if prelude.startswith("@media"):
                walk(body, prelude)
            else:
                out.append((media, prelude, " ".join(body.split())))
            pos = end + 1

    walk(css, "")
    return out


@pytest.fixture(scope="module")
def js():
    return read_text(os.path.join(STATIC, "app.js"))


@pytest.fixture(scope="module")
def html():
    return read_text(os.path.join(STATIC, "index.html"))


@pytest.fixture(scope="module")
def css():
    return css_blocks(read_text(os.path.join(STATIC, "app.css")))


def rule(css, selector, media=""):
    found = [body for m, sel, body in css if sel == selector and (m == media or (media and media in m))]
    assert len(found) == 1, (selector, media, found)
    return found[0]


def function_body(js, name):
    """app.js 에서 그 이름의 함수 글(다음 함수 앞까지)."""
    start = re.search(r"\n  (?:async )?function %s\(" % re.escape(name), js)
    assert start, name
    rest = js[start.end():]
    end = re.search(r"\n  (?:async )?function \w+\(|\n  // -{20,}", rest)
    return rest[:end.start()] if end else rest


def test_새_화면_글은_app_js_에_한_번씩_있고_계획_문서에도_있다(js):
    plan = read_text(PLAN)
    for text in NEW_TEXTS:
        assert js.count("'" + text + "'") == 1, text
        assert text in plan, "docs/PHASE4_PLAN.md 에 같은 글자로 적어 주십시오: %s" % text
        assert "!" not in text
    for part in NEW_PARTS:
        assert js.count(part) == 1, part
    for whole in ("최소 면적보다 작아 지운 조각이 N개 있습니다.", "사진 1장을 목록에서 뺐습니다.",
                  "목록에서 뺐던 사진 N장을 다시 열었습니다.", "설정 · 주의 N", "오류 N · 주의 N"):
        assert whole in plan, whole


def test_D10_0개_안내는_지운_조각_수와_프로그램이_뺀_물체_수로_글을_고른다(js):
    body = function_body(js, "noObjectsText")
    assert "counts.specks_removed > 0" in body and "summary.auto_excluded > 0" in body
    assert "TEXT.lowerMinAreaOrValue : TEXT.lowerMinArea" in body, "수동 임계값이면 두 가지를 함께 권합니다"
    assert "TEXT.noObjectsManual : TEXT.noObjects" in body, "그 밖에는 앞의 글 그대로입니다"


def test_R2_01_분석이_도는_동안의_내보내기는_버리지_않고_이어_둔다(js):
    # 순서와 무관한 구조(PHASE4_PLAN 24장)부터 '도는 중이면 숫자 기다림보다 먼저 보고 걸어 둔다'는 판정은 규칙(sync.js)이
    # 합니다(test_app_sync_rules.py 의 test_R12_… 와 test_이어_내보내기는_도는_중을_먼저_보고_…). 여기서는 규칙의 알림
    # (note toast export-after-running)을 실행기가 지금 글 그대로 띄우는지 봅니다
    body = function_body(js, "startExport")
    assert "runSync({t: 'export'" in body
    note = function_body(js, "syncNote")
    running = note.split("if (cmd.source === 'export-after-running') {")[1].split("} else {")[0]
    assert "toast(TEXT.exportAfterRunning)" in running and "announce(TEXT.exportAfterRunning)" in running
    key = function_body(js, "onGlobalKey")
    # [재수정 4차] 내보내는 중(isBusy('export'))에 누른 Ctrl+S 도 startExport 에 넣습니다(예전에는 말없이 버림)
    assert re.search(r"!\$\('export-button'\)\.disabled\s*\|\|\s*isBusy\('export'\)\s*\|\|\s*analysisRunning\(\)", key), \
        "Ctrl+S 는 [내보내기]가 잠겨 있어도 분석이 도는 중이거나 내보내는 중이면 받습니다"
    # [재수정 6차 R4-04] 내보내는 중에 다시 누른 것도 내보냅니다(두 번 누르면 두 번). 예전처럼 받지 않는다는 글로 막지 않습니다
    assert "isBusy(" not in body and "TEXT.exportAgain" not in js, "내보내는 중에 다시 누른 것을 막지 않습니다"


def test_R2_03_이어_내보내기를_그만둘_때_그_잠깐_알림만_거둔다(js):
    drop = function_body(js, "dropExportAfter")
    # 재수정 3차 (ㅂ) R2-05: 앞 요청의 답만 기다릴 때의 알림 글(TEXT.exportAfterLine)도 같은 '…끝나면 이어서 내보냅니다.' 알림이라 함께 거둡니다
    assert "hideToast([TEXT.exportAfterAnalysis, TEXT.exportAfterRunning, TEXT.exportAfterLine])" in drop
    # 걸어 둔 것을 비우는 일(exportAfter = null)은 규칙이 알림 명령보다 먼저 합니다(test_app_sync_rules.py 의
    # test_이어_내보내기는_도는_중을_먼저_보고_…). 실행기는 잠깐 알림을 거둔 뒤에 그만뒀다는 글을 띄웁니다
    assert drop.index("hideToast(") < drop.index("setError('export-chain'")
    assert "dropExportAfter(cmd.id, true)" in function_body(js, "syncNote")
    hide = function_body(js, "hideToast")
    assert "texts.indexOf(" in hide and ".hidden = true" in hide, "보이는 글이 그 글일 때만 숨깁니다"


def test_R2_02_파일_목록은_보내지_않은_설정이_있으면_다시_분석_필요로_보인다(js):
    assert "return unsentIds.has(img.id) ? 'stale' : img.status;" in function_body(js, "shownStatus")
    listing = function_body(js, "renderFileList")
    assert "const status = shownStatus(img, unsentIds);" in listing
    assert "dataset: {imageId: img.id, status: img.status, shownStatus: status}" in listing, \
        "data-status 는 서버 상태 그대로 둡니다"
    assert "STATUS_TEXT[status]" in listing and "STATUS_ICON[status]" in listing
    waiting = function_body(js, "renderWaiting")
    assert "unsentKey() !== state.unsentShown" in waiting and "renderFileList()" in waiting, \
        "설정이 바뀌어 보내지 않은 사진이 달라지면 목록을 다시 그립니다"


def test_D03_주의_수는_도구_막대의_글자_버튼이다(html, css):
    bar = html[html.index('<header class="toolbar">'):html.index("</header>")]
    button = re.search(r'<button type="button" class="notice-counter" id="notice-counter"[^>]*\bhidden>', bar)
    assert button, "처음에는 숨겨 둡니다"
    assert bar.index('id="scale-chip"') < button.start() < bar.index('class="toolbar-space"'), "축척 글 옆입니다"
    inside = bar[button.end():bar.index("</button>", button.end())]
    assert '<span class="counter-label">오류</span>' in inside and '<span class="counter-label">주의</span>' in inside
    assert inside.index("오류") < inside.index("주의"), "오류를 앞에 적습니다"
    assert 'id="notice-section"' in html and re.search(r'id="notice-section"[^>]*tabindex="-1"', html), \
        "누르면 초점을 옮길 수 있게 합니다"
    base = rule(css, ".notice-counter")
    assert "border: 0;" in base and "background: none;" in base and "box-shadow" not in base, "상자·칩·배지가 아닙니다"
    assert rule(css, ".counter-label") == "font-weight: 600;"
    assert rule(css, ".counter-error") == "color: var(--danger);"
    assert rule(css, ".notice-counter:hover") == "background: var(--bg-secondary);"
    assert rule(css, ".notice-counter:hover .counter-error") == "color: var(--text);", \
        "빨강은 흰 바탕 위에만 씁니다(DESIGN 2.3)"
    assert not any("--accent" in body for _m, sel, body in css if "counter" in sel), "강조색을 쓰지 않습니다"


def test_D03_좁은_창에서는_설정_버튼에_한_가지만_붙인다(html, css, js):
    toggle = re.search(r'<button type="button" class="btn narrow-only inspector-toggle" id="inspector-toggle"[^>]*>'
                       r'설정<span class="toggle-part" id="toggle-error-part" hidden></span>'
                       r'<span\s+class="toggle-part toggle-caution" id="toggle-caution-part" hidden></span></button>', html)
    assert toggle, "처음 글은 '설정'뿐입니다"
    assert rule(css, ".notice-counter", media="max-width: 1099.98px") == "display: none;", "같은 글을 두 번 적지 않습니다"
    assert rule(css, ".inspector-toggle.has-both .toggle-caution", media="max-width: 1099.98px") == "display: none;"
    assert "flex: 0 1000 auto;" in rule(css, ".has-notices .toolbar .recipe-name", media="max-width: 1099.98px")
    assert rule(css, ".toggle-part") == "white-space: pre;"
    body = function_body(js, "renderNoticeCounter")
    assert "' · 오류 ' + errors" in body and "' · 주의 ' + cautions" in body
    assert "classList.toggle('has-both', errors > 0 && cautions > 0)" in body
    assert "document.body.dataset.notices = String(total)" in body
    notices = function_body(js, "renderNotices")
    assert "renderNoticeCounter(errors, list.childElementCount - errors)" in notices, \
        "두 수의 합은 '주의·알림' 칸에 보이는 항목 수입니다"
    assert "if (item.source !== 'scale')" in notices, "축척 칸에 보이는 오류는 세지 않습니다"


def test_U09_목록에서_빼기_버튼은_올리거나_초점이_갈_때만_보인다(css, js):
    base = rule(css, ".file-remove")
    assert "opacity: 0;" in base and "width: 24px;" in base and "height: 24px;" in base
    assert rule(css, ".file-row:hover .file-remove, .file-remove:focus-visible") == "opacity: 1;"
    assert rule(css, ".file-remove", media="hover: none") == "opacity: 1;", "터치 화면에서는 늘 보입니다"
    assert not any(("--danger" in body or "--accent" in body) for _m, sel, body in css if "file-remove" in sel), \
        "원본을 지우는 일이 아니므로 빨강을 쓰지 않습니다"
    listing = function_body(js, "renderFileList")
    assert "'aria-label': img.name + ' ' + TEXT.removeFromList" in listing
    assert "class: 'file-remove'" in listing and "type: 'button'" in listing and "icon icon-close" in listing
    assert "tabindex: img.id === tabTarget ? '0' : '-1'" in listing, "Tab 자리는 하나만 둡니다"
    remove = function_body(js, "removeImage")
    # 재수정 3차 (ㄹ): 빼기도 규칙의 줄 명령입니다. removeImage 는 규칙에 넣기만 하고, 요청은 실행기 sendRemove 가 보냅니다
    assert "runSync({t: 'remove', id: id});" in remove
    assert "'/api/images/' + encodeURIComponent(id) + '/remove'" in function_body(js, "sendRemove")
    assert "confirm(" not in js, "확인 창을 띄우지 않습니다(다시 열면 돌아옵니다)"
    # [재수정 4차 R3-05] 내보내는 동안에도 거절하지 않고 규칙에 넣습니다. [내보내기]를 누른 뒤 그 요청의 답 전이면 규칙이 그 답 뒤로 미룹니다
    # (예전에는 POST 가 가는 동안만 거절되어 누른 때에 따라 목록이 달랐음. 배선 시험 R3-05 가 세 때를 돌림)
    assert "exportLocked()" not in remove, "내보내는 동안에도 빼기를 받아 규칙에 넣습니다"
    assert os.path.isfile(os.path.join(STATIC, "icons", "close.svg"))


def test_V2_02_사진에_딸린_오류는_번호를_적어_두고_그_사진을_빼면_함께_지운다(js):
    """읽기에 실패한 사진은 지금 보는 사진이 아닙니다(currentId 가 비어 있음). 그래서 '지금 보던 사진을 뺐을 때'만 오류를
    지우면 뺀 파일의 읽기 오류와 도구 막대의 '오류 N'이 남습니다. 사진에 딸린 오류는 그 사진 번호(imageId)를 적어 두고,
    빼면 그 번호의 오류를 모두 지웁니다. 이름이 아니라 번호로 가르므로 다른 폴더의 같은 이름 사진의 오류는 남습니다."""
    assert "imageId: (extra && extra.imageId) || null," in function_body(js, "setError")
    # 사진 읽기는 명령 http load 의 실행기(loadImage)가 합니다(순서와 무관한 구조. id 는 cmd.id 를 받은 지역 변수)
    select = function_body(js, "loadImage")
    assert "reportError('load', e, {imageId: id});" in select and "setError('load', job.error, {imageId: id});" in select
    # 사진 정보 물음은 명령 http info 의 실행기(fetchInfo)가 보냅니다(순서와 무관한 구조. id 는 cmd.id 를 받은 지역 변수)
    assert "reportError('load', e, {imageId: id});" in function_body(js, "fetchInfo")
    assert "reportError('analyze', e, {imageId: id});" in function_body(js, "loadResult")
    # 분석 오류 두 가지(요청 거절, 작업 오류)는 규칙의 알림 명령을 실행기(syncNote)가 사진 번호와 함께 적습니다. 규칙이 그
    # 명령에 늘 사진 번호를 싣는 것은 test_app_sync_rules.py 의 test_오류_알림_명령에는_늘_사진_번호가_있다 가 봅니다
    note = function_body(js, "syncNote")
    job_error = note.split("if (cmd.source === 'analyze') {")[1].split("} else if")[0]
    assert "setError('analyze', cmd.error || {}, {actions: rereadActions(cmd.error || {}), imageId: cmd.id});" in job_error
    rejected = note.split("} else if (cmd.source === 'analyze-request') {")[1].split("} else if")[0]
    assert "reportError('analyze', syncError(cmd), {imageId: cmd.id});" in rejected
    assert "{imageId: id}" in function_body(js, "dropExportAfter"), "이어 내보내기를 그만둔 글도 그 사진에 딸립니다"
    # 편집 요청은 실행기(sendEdit → applyEdit)가 보냅니다(재수정 1차 func-3: 도는 동안 누른 되돌리기·다시 하기를 규칙이 줄에 두었다가
    # 보내므로 editRequest 밖으로 옮김. id 는 cmd.id 를 받은 지역 변수)
    assert "reportError('edit', e, {imageId: id});" in function_body(js, "applyEdit")
    assert "const id = cmd.id;" in function_body(js, "applyEdit")
    assert "reportError('tiles', e, {imageId: id," in function_body(js, "onViewerTileError")
    # 재수정 3차 (ㄹ): 빼기의 답을 받은 뒤의 일은 실행기 sendRemove 가 합니다(removeImage 는 규칙에 넣기만)
    remove = function_body(js, "sendRemove")
    keep = remove.index("state.errors = state.errors.filter((item) => item.imageId !== id")
    assert keep < remove.index("if (wasCurrent) {"), "지금 보던 사진이 아니어도(wasCurrent 갈래 밖에서) 지웁니다"


def test_V2_04_읽지_못함_상태_기호는_목록에서_빼기_버튼의_X_와_다른_그림이다(js):
    """읽지 못한 사진 줄에 마우스를 올리면 상태 기호(읽지 못함)와 [목록에서 빼기] 버튼이 나란히 보입니다. 둘 다 X 이면
    상태를 누르면 빠지는 것처럼, 또는 X 두 개로 읽힙니다. 상태 기호는 원 안 느낌표(alert.svg)로 두고 버튼은 X 그대로입니다.
    풍선 글·낭독 글 '읽지 못함'은 그대로입니다."""
    icons = re.search(r"const STATUS_ICON = \{(.*?)\};", js, re.S).group(1)
    assert "failed: 'icon-alert'" in icons and "icon-close" not in icons
    assert "icon icon-close" in function_body(js, "renderFileList"), "빼기 버튼은 X 그대로입니다"
    alert = read_text(os.path.join(STATIC, "icons", "alert.svg"))
    assert "<circle" in alert and 'stroke-width="1.5"' in alert and 'stroke="currentColor"' in alert
    css = read_text(os.path.join(STATIC, "app.css"))
    assert re.search(r'\.icon-alert \{\s*-webkit-mask-image: url\("/static/icons/alert\.svg"\);\s*mask-image: url\("/static/icons/alert\.svg"\);', css)


def test_RC2_01_아주_좁은_창에서_축척_글_칸은_넘친_글을_자른다():
    """480 px 보다 좁은 창에서 도구 막대의 사이를 좁히면 축척 글 칸도 줄어듭니다. 칸 안의 '축척' 글은 줄지 않으므로
    칸 밖으로 나와 되돌리기 버튼 밑으로 들어갔습니다(380 px 에서 7 px). 칸의 안쪽 여백과 글 사이를 4 px 로 줄이고,
    그래도 모자라면 칸 안에서 자릅니다. 값은 4 의 배수입니다(DESIGN 4장)."""
    css = read_text(os.path.join(STATIC, "app.css"))
    rule = css[css.index("@media (max-width: 479.98px)"):]
    rule = rule[:rule.index("\n}\n")]
    chip = re.search(r"\.scale-chip \{([^}]*)\}", rule).group(1)
    assert "overflow: hidden;" in chip and "gap: 4px;" in chip and "padding: 0 4px;" in chip and "margin-left: 0;" in chip
