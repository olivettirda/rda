"""검증 지적 고치기 2차(2026-12-09)에서 서버와 정적 파일을 고친 것을 확인합니다.

지적 번호와 시험
- R1-03  서버가 기억하는 '마지막 내보내기'(GET /api/state 의 last_export)에 빠진 사진(left_out)이 함께 들어 있습니다.
         화면은 서버 상태를 받을 때마다 '마지막 내보내기' 줄을 그것으로 고칩니다. 그 기록에 빠진 사진이 없으면
         새로 내보내지 않았는데도 '빠진 사진 N장'이 사라집니다.
- R1-06  연 뒤에 바뀐 사진이 여럿이면 내보내기 오류 하나에 그 사진이 모두 들어 있습니다(image_ids·names).
         한 장을 다시 읽고 분석하면 다음 내보내기는 남은 사진만 알립니다.
- R1-01  수동 값을 고르고 아직 그 값으로 분석하지 않았을 때의 안내 줄(manual-pending)이 화면에 있습니다.
         화면의 동작(표를 흐리게 함, 내보내지 않음, 다른 설정과 함께 다시 분석)은 tests/integration/test_app_e2e.py 가 봅니다.

장면: 합성 현미 스캔(tools/phase3_qa.make_seed_scan)의 조각 둘(600 × 400). 실제 사진(samples/)이 아닙니다.

기대값의 출처
- 글: 이 시험 안에 따로 적은 글(글자 그대로 봅니다).
- 빠진 사진의 까닭(code): plantimg.app.session 의 약속('stale_left_out': 설정이나 축척이 바뀌어 다시 분석해야 하는 사진).
- 물체 수: 이 시험 안에서 analyze_image 를 불러 얻은 값.
"""

import importlib.util
import os
import re
import shutil
import time

import numpy as np
import pytest

from plantimg.api import analyze_image, read_image, write_image
from plantimg.app.server import TOKEN_HEADER, create_app
from plantimg.app.session import Session

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATIC = os.path.join(ROOT, "plantimg", "app", "static")
PORT = 8765
BASE = "http://127.0.0.1:%d" % PORT
TOKEN = "시험-토큰-아님-검증-고치기-2차".encode("utf-8").hex()
COOKIE = "cookie-for-round2-fixes-0123456789"
WAIT_S = 120.0
MM_600 = 1000.0 / 23622                      # 600 dpi 를 PNG pHYs(px/m)로 적은 값에서 나온 mm/px
CHANGED_ONE = "'%s' 파일이 연 뒤에 바뀌었습니다."
CHANGED_MANY = "연 뒤에 바뀐 사진이 있습니다."
CHANGED_ADVICE = "사진을 다시 열어 분석해 주십시오."
NAMES = ["가.png", "나.png"]


def load_tool(name):
    spec = importlib.util.spec_from_file_location(name + "_for_app_round2_fixes", os.path.join(ROOT, "tools", name + ".py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    """합성 현미 스캔의 두 조각(내용이 다른 사진 둘). PNG 에 600 dpi 를 적습니다."""
    tool = load_tool("phase3_qa")
    base = str(tmp_path_factory.mktemp("검증 고치기 2차 (합성)"))
    full, _ = tool.make_seed_scan()
    paths = {}
    for name, crop in (("first", full[:400, :600]), ("second", full[400:800, 600:1200])):
        path = os.path.join(base, "조각 %s.png" % name)
        write_image(path, np.ascontiguousarray(crop))
        tool._add_png_dpi(path, 600)
        paths[name] = path
    rows = {name: len(analyze_image(read_image(path), auto=True, mm_per_px=MM_600, recipe="종자")["rows"])
            for name, path in paths.items()}
    assert rows["first"] >= 2 and rows["second"] >= 2
    return {"base": base, "paths": paths, "rows": rows}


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

    def load(self, image_id, **body):
        return self.post("/api/images/%s/load" % image_id, body or None)

    def analyze(self, image_id, **body):
        body.setdefault("base_version", self.info(image_id)["version"])
        return self.post("/api/images/%s/analyze" % image_id, body)


@pytest.fixture
def api(tmp_path):
    session = Session(results_dir=str(tmp_path / "결과 (시험)"), app_info={"program": "plantimg", "version": "시험"},
                      memory_probe=lambda: None)
    client = Api(create_app(token=TOKEN, cookie=COOKIE, port=PORT, session=session, dialog_platform="linux",
                            run_id="시험"))
    yield client
    session.close()


def two_photos(api, scene, tmp_path):
    """한 폴더에 사본 둘('가.png', '나.png')을 두고 열어 둘 다 분석합니다. 돌려주는 값: ([경로 둘], [사진 번호 둘])."""
    folder = tmp_path / "두 장 (합성)"
    folder.mkdir()
    paths = [str(folder / name) for name in NAMES]
    shutil.copyfile(scene["paths"]["first"], paths[0])
    shutil.copyfile(scene["paths"]["second"], paths[1])
    r = api.post("/api/open", {"paths": [str(folder)]})
    assert r.status_code == 200, r.get_json()
    added = r.get_json()["added"]
    assert [item["name"] for item in added] == NAMES
    ids = [item["id"] for item in added]
    for image_id in ids:
        api.done(api.load(image_id))
        api.done(api.analyze(image_id))
    return paths, ids


def overwrite(path, source):
    """사본을 다른 합성 사진으로 덮어씁니다(쓰는 사람이 스캔을 다시 해 같은 이름으로 저장한 경우)."""
    shutil.copyfile(source, path)
    stamp = os.stat(path).st_mtime_ns + 5_000_000_000
    os.utime(path, ns=(stamp, stamp))


def result_folders(api):
    root = api.session.results_dir
    return sorted(os.listdir(root)) if os.path.isdir(root) else []


# ---------------------------------------------------------------------------
# R1-03: 마지막 내보내기 기록의 빠진 사진
# ---------------------------------------------------------------------------

def test_R1_03_마지막_내보내기_기록에_빠진_사진이_들어_있다(api, scene, tmp_path):
    """둘째 사진의 축척을 바꿔 같은 폴더에 적용하면 첫째 사진은 '다시 분석 필요'가 됩니다. 그대로 내보내면 첫째 사진이
    빠지고, 그 뒤 서버 상태(GET /api/state)의 last_export 에도 빠진 사진이 그대로 들어 있습니다.
    다른 사진을 다시 분석해도(새로 내보내지 않음) 바뀌지 않습니다."""
    _paths, (p1, p2) = two_photos(api, scene, tmp_path)
    assert api.state()["last_export"] is None
    put = api.post("/api/images/%s/scale" % p2, {"method": "dpi", "dpi": 300, "base_version": api.info(p2)["version"]},
                   method="PUT")
    assert put.status_code == 200, put.get_json()
    api.wait_job(put.get_json()["job_id"])           # 새 축척으로 다시 분석이 끝날 때까지
    assert api.info(p2)["status"] == "analyzed"
    applied = api.post("/api/images/%s/scale/apply-folder" % p2, {"base_version": api.info(p2)["version"]})
    assert applied.status_code == 200, applied.get_json()
    assert applied.get_json()["needs_reanalysis"] == 1 and api.info(p1)["status"] == "stale"

    out = api.done(api.post("/api/export", {}))
    assert [(item["id"], item["name"], item["code"]) for item in out["left_out"]] == [(p1, "가.png", "stale_left_out")]
    assert out["image_ids"] == [p2]
    last = api.state()["last_export"]
    assert last["export_id"] == out["export_id"] and last["folder"] == out["folder"]
    assert last["left_out"] == out["left_out"], "서버가 기억하는 기록에도 빠진 사진이 들어 있습니다"
    assert last == out, "기억한 기록은 작업이 돌려준 것과 같습니다"

    # 지금 사진만 다시 분석합니다(새로 내보내지 않음). 기록은 그대로입니다.
    api.done(api.load(p2))
    api.done(api.analyze(p2, settings={"fill": False}))
    assert api.state()["last_export"] == last
    assert result_folders(api) == [os.path.basename(out["folder"])]


def test_R1_03_빠진_사진이_없는_내보내기의_기록에는_빈_목록이_들어_있다(api, scene, tmp_path):
    _paths, (p1, p2) = two_photos(api, scene, tmp_path)
    out = api.done(api.post("/api/export", {}))
    assert out["left_out"] == [] and out["image_ids"] == [p1, p2]
    last = api.state()["last_export"]
    assert last["left_out"] == [] and last["export_id"] == out["export_id"]
    assert [image["name"] for image in last["images"]] == NAMES
    assert last["n_rows"] == scene["rows"]["first"] + scene["rows"]["second"]


# ---------------------------------------------------------------------------
# R1-06: 연 뒤에 바뀐 사진이 여럿일 때
# ---------------------------------------------------------------------------

def test_R1_06_내보내기는_바뀐_사진을_모두_모아_한_번에_알린다(api, scene, tmp_path):
    """두 사본을 서로의 내용으로 덮어씁니다. 내보내기 오류 하나에 두 장이 모두 들어 있고(화면이 사진마다 [다시 읽기]를
    붙입니다), 결과 폴더는 생기지 않습니다. 한 장을 다시 읽고 분석하면 다음 내보내기는 남은 한 장만 알립니다."""
    paths, (p1, p2) = two_photos(api, scene, tmp_path)
    overwrite(paths[0], scene["paths"]["second"])
    overwrite(paths[1], scene["paths"]["first"])
    err = api.failed(api.post("/api/export", {}))
    assert err["code"] == "source_changed"
    assert err["image_ids"] == [p1, p2] and err["names"] == NAMES
    assert err["message"] == CHANGED_MANY and err["advice"] == CHANGED_ADVICE
    assert "!" not in err["message"] + err["advice"]
    assert result_folders(api) == [], "막힌 내보내기는 결과 폴더를 남기지 않습니다"
    assert api.state()["last_export"] is None

    # 첫째 사진만 다시 읽고 분석합니다. 남은 둘째 사진만 알립니다(글은 한 장일 때의 글).
    assert api.done(api.load(p1, reload=True))["notice"] != ""
    api.done(api.analyze(p1))
    err = api.failed(api.post("/api/export", {}))
    assert err["code"] == "source_changed"
    assert err["image_ids"] == [p2] and err["names"] == ["나.png"]
    assert err["message"] == CHANGED_ONE % "나.png" and err["advice"] == CHANGED_ADVICE
    assert result_folders(api) == []

    # 둘째 사진도 다시 읽고 분석하면 내보내집니다
    assert api.done(api.load(p2, reload=True))["notice"] != ""
    api.done(api.analyze(p2))
    out = api.done(api.post("/api/export", {}))
    assert out["image_ids"] == [p1, p2] and out["left_out"] == []
    assert out["n_rows"] == scene["rows"]["first"] + scene["rows"]["second"]
    assert result_folders(api) == [os.path.basename(out["folder"])]


# ---------------------------------------------------------------------------
# R1-01: 수동 값 안내 줄(정적 파일)
# ---------------------------------------------------------------------------

def read_text(*parts):
    with open(os.path.join(STATIC, *parts), encoding="utf-8") as f:
        return f.read()


def test_R1_01_수동_값_안내_줄은_수동_값_칸과_풀이_사이에_있고_처음에는_숨겨져_있다():
    html = read_text("index.html")
    found = re.findall(r'<p\b[^>]*\bid="manual-pending"[^>]*>(.*?)</p>', html, flags=re.S)
    assert len(found) == 1 and found[0].strip() == "", "글은 화면 코드가 상태에 맞춰 넣습니다"
    tag = re.search(r'<p\b[^>]*\bid="manual-pending"[^>]*>', html).group(0)
    assert re.search(r"\bhidden\b", tag) and 'role="status"' in tag, tag
    assert html.index('id="manual-row"') < html.index('id="manual-pending"') < html.index('id="manual-help"')


def test_R1_01_R1_02_화면_글은_한_문장에_한_뜻이고_느낌표가_없다():
    """새로 넣은 화면 글(글자 그대로). 무엇이 안 됐는지와 할 일을 따로 적습니다."""
    js = read_text("app.js")
    for text in (
        "Enter를 누르면 이 값으로 다시 분석합니다.",
        "값을 넣으면 그 값으로 다시 분석합니다.",
        "값을 넣고 분석을 눌러 주십시오.",
        "아직 분석하지 않은 설정이 있어 내보내지 않았습니다.",
        "분석을 누른 뒤 다시 내보내 주십시오.",
        "아래 사진을 골라 분석을 누른 뒤 다시 내보내 주십시오.",
        "고친 값으로 먼저 다시 분석합니다. 끝나면 이어서 내보냅니다.",
        "다시 분석하지 못해 내보내지 않았습니다.",
        "오류를 확인한 뒤 다시 내보내 주십시오.",
    ):
        assert js.count("'" + text + "'") == 1, text
        assert "!" not in text and text.endswith(("니다.", "시오."))
