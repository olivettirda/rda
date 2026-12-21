"""화면 서버(plantimg.app.server·session·jobs)를 Flask 시험 손님으로 부릅니다(docs/PHASE4_PLAN.md 5장 경로, 13장).

장면: 합성 현미 스캔(tools/phase3_qa.make_seed_scan, 1600 × 1100, PNG 에 600 dpi 를 적음 → 파일 값 23622 px/m).
레시피 기본(분리 끔)이면 물체 36, settings={'split': True} 이면 40 입니다(PHASE4_PLAN 0장, test_export_xlsx 와 같은 값).
사진은 한글·공백·괄호가 든 '시범 사진 (합성)/현미 600dpi.png' 에 두고, 결과는 시험마다 다른 임시 폴더에 냅니다.

기대값의 출처
- mm/px: pHYs 23622 px/m 이면 1 px = 1000/23622 mm(이 시험 안에서 계산). 두 점 600 px = 25.4 mm 이면 25.4/600.
- 행 수 36·40: 위 장면을 analyze_image 로 잰 값(test_export_xlsx 의 scene 이 같은 값을 확인함).
- 오류 꼴: 계획 5장 '오류는 {"error": {"code", "message", "advice"}}', DESIGN 7장 '느낌표 없음'.
- 보안: 계획 12장(Host, 토큰 머리글과 Origin, 쿠키).
"""

import importlib.util
import json
import math
import os
import struct
import threading
import time

import numpy as np
import pytest

from plantimg.api import read_image, write_image
from plantimg.app import engine
from plantimg.app.jobs import JobQueue
from plantimg.app.server import (
    FALLBACK_HTML,
    MIME_TYPES,
    TOKEN_HEADER,
    TOKEN_META,
    clean_json,
    cookie_name_for,
    create_app,
)
from plantimg.app.session import (
    HOLES_ABSORBED_TEXT,
    HOLES_RELEASED_TEXT,
    RELEASED_NOTICE,
    Session,
    notice_kind,
)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PORT = 8765
BASE = "http://127.0.0.1:%d" % PORT
TOKEN = "시험-토큰-아님".encode("utf-8").hex()
COOKIE = "cookie-for-test-0123456789"
PPM = 23622                                     # 600 dpi 를 미터당 픽셀로 반올림한 값(pHYs)
MM_FILE = 1000.0 / PPM
N_DEFAULT = 36
N_SPLIT = 40
WAIT_S = 120.0


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_for_app_api", os.path.join(ROOT, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def snapshot(folder):
    out = []
    for dirpath, dirnames, filenames in os.walk(folder):
        for name in sorted(dirnames + filenames):
            p = os.path.join(dirpath, name)
            st = os.stat(p)
            out.append((os.path.relpath(p, folder), st.st_size if os.path.isfile(p) else -1, st.st_mtime_ns))
    return sorted(out)


def put_phys(tool, path, ppm_x, ppm_y):
    """write_image 로 쓴 PNG 에 가로·세로가 다를 수 있는 pHYs 청크를 넣습니다(IHDR 바로 뒤)."""
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
    end = 8 + 8 + 13 + 4
    with open(path, "wb") as f:
        f.write(data[:end] + tool._png_chunk(b"pHYs", struct.pack(">IIB", ppm_x, ppm_y, 1)) + data[end:])


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    tool = load_tool()
    base = str(tmp_path_factory.mktemp("화면 서버 시험"))
    src = os.path.join(base, "시범 사진 (합성)")
    os.makedirs(src)
    path = os.path.join(src, "현미 600dpi.png")
    rgb, _ = tool.make_seed_scan()
    write_image(path, rgb)
    tool._add_png_dpi(path, 600)
    # 같은 폴더의 두 번째 사진(같은 폴더에 축척 적용 시험용)
    path2 = os.path.join(src, "현미 600dpi 둘째.png")
    write_image(path2, rgb)
    tool._add_png_dpi(path2, 600)
    # 가로·세로 dpi 가 다른 사진(다른 폴더)
    other = os.path.join(base, "가로세로 다름")
    os.makedirs(other)
    odd = os.path.join(other, "현미 600x300dpi.png")
    write_image(odd, rgb)
    put_phys(tool, odd, PPM, 11811)
    # 정렬·확장자 시험용 폴더
    mixed = os.path.join(base, "여러 파일")
    os.makedirs(os.path.join(mixed, "하위 폴더"))
    small = np.zeros((8, 8, 3), dtype=np.uint8)
    for name in ("현미 10.png", "현미 2.png", "현미 1.png", ".숨김.png"):
        write_image(os.path.join(mixed, name), small)
    write_image(os.path.join(mixed, "upper.png"), small)
    os.replace(os.path.join(mixed, "upper.png"), os.path.join(mixed, "현미 3.PNG"))
    with open(os.path.join(mixed, "메모.txt"), "w", encoding="utf-8") as f:
        f.write("사진이 아닙니다.\n")
    before = {"src": snapshot(src), "other": snapshot(other)}
    yield {"base": base, "src": src, "path": path, "path2": path2, "odd": odd, "mixed": mixed, "tool": tool}
    assert snapshot(src) == before["src"]
    assert snapshot(other) == before["other"]


class Api:
    """시험 손님. 첫 화면을 불러 쿠키를 받고, POST·PUT 에는 토큰 머리글과 Origin 을 붙입니다."""

    def __init__(self, app):
        self.app = app
        self.cfg = app.config["PLANTIMG"]
        self.session = self.cfg["session"]
        self.c = app.test_client()
        first = self.c.get("/", base_url=BASE)
        assert first.status_code == 200

    def get(self, url, **kw):
        return self.c.get(url, base_url=BASE, **kw)

    def post(self, url, body=None, headers=None, method="POST"):
        h = {TOKEN_HEADER: TOKEN, "Origin": BASE}
        h.update(headers or {})
        kw = {"json": body} if body is not None else {}
        return self.c.open(url, method=method, base_url=BASE, headers=h, **kw)

    def put(self, url, body=None, headers=None):
        return self.post(url, body, headers, method="PUT")

    def job(self, job_id):
        end = time.monotonic() + WAIT_S
        while True:
            r = self.get("/api/jobs/%s" % job_id)
            assert r.status_code == 200, r.get_json()
            view = r.get_json()
            if view["status"] in ("done", "error", "superseded"):
                return view
            assert time.monotonic() < end, view
            time.sleep(0.02)

    def done(self, resp):
        assert resp.status_code == 202, resp.get_json()
        view = self.job(resp.get_json()["job_id"])
        assert view["status"] == "done", view
        return view["result"]

    def open(self, *paths):
        r = self.post("/api/open", {"paths": list(paths)})
        assert r.status_code == 200, r.get_json()
        return [a["id"] for a in r.get_json()["added"]]

    def info(self, image_id):
        r = self.get("/api/images/%s" % image_id)
        assert r.status_code == 200, r.get_json()
        return r.get_json()

    def version(self, image_id):
        return self.info(image_id)["version"]

    def load(self, image_id):
        return self.done(self.post("/api/images/%s/load" % image_id))

    def analyze(self, image_id, **body):
        body.setdefault("base_version", self.version(image_id))
        return self.done(self.post("/api/images/%s/analyze" % image_id, body))

    def result(self, image_id):
        r = self.get("/api/images/%s/result" % image_id)
        assert r.status_code == 200, r.get_json()
        return r.get_json()

    def edit(self, image_id, action, labels, base_version=None):
        v = self.version(image_id) if base_version is None else base_version
        return self.post("/api/images/%s/edit" % image_id, {"action": action, "labels": labels, "base_version": v})

    def undo(self, image_id, kind="undo"):
        return self.post("/api/images/%s/%s" % (image_id, kind), {"base_version": self.version(image_id)})


def make_app(tmp_path, static_dir=None, fonts_dir=None, reveal=None, dialog_runner=None, jobs=None,
             memory_probe=None):
    results = os.path.join(str(tmp_path), "결과 (시험)")
    session = Session(results_dir=results, jobs=jobs, app_info={"program": "plantimg", "version": "시험"},
                      memory_probe=memory_probe or (lambda: None))
    kw = {}
    if static_dir is not None:
        kw["static_dir"] = static_dir
    if fonts_dir is not None:
        kw["fonts_dir"] = fonts_dir
    app = create_app(token=TOKEN, cookie=COOKIE, port=PORT, session=session, reveal=reveal,
                     dialog_runner=dialog_runner, dialog_platform="linux", run_id="시험", **kw)
    return app


@pytest.fixture
def api(tmp_path):
    app = make_app(tmp_path)
    client = Api(app)
    yield client
    client.session.close()


def assert_error(resp, status, code):
    assert resp.status_code == status, (resp.status_code, resp.get_data(as_text=True))
    body = resp.get_json()
    err = body["error"]
    assert err["code"] == code
    assert isinstance(err["message"], str) and err["message"].strip()
    assert isinstance(err["advice"], str)
    assert "!" not in err["message"] and "!" not in err["advice"]
    assert resp.headers["Cache-Control"] == "no-store"
    return body


# ---------------------------------------------------------------------------
# 첫 화면, 정적 파일, 보안
# ---------------------------------------------------------------------------

def test_ping은_토큰_없이_답한다(api):
    r = api.c.get("/api/ping", base_url=BASE)
    assert r.status_code == 200
    body = r.get_json()
    assert body["app"] == "plantimg"
    assert body["version"] == engine.VERSION
    assert body["run_id"] == "시험"
    assert r.headers["Cache-Control"] == "no-store"
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_첫_화면에_토큰을_넣고_쿠키를_심는다(tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<!DOCTYPE html><html><head>%s</head><body>화면</body></html>" % TOKEN_META,
                                       encoding="utf-8")
    app = make_app(tmp_path, static_dir=str(static))
    c = app.test_client()
    r = c.get("/", base_url=BASE)
    assert r.status_code == 200
    assert r.headers["Content-Type"] == "text/html; charset=utf-8"
    assert r.headers["Cache-Control"] == "no-store"
    html = r.get_data(as_text=True)
    assert '<meta name="plantimg-token" content="%s">' % TOKEN in html
    assert "__PLANTIMG_TOKEN__" not in html
    cookie = r.headers["Set-Cookie"]
    assert cookie.startswith("%s=%s" % (cookie_name_for(PORT), COOKIE))
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    app.config["PLANTIMG"]["session"].close()


def test_화면_파일이_없으면_안내_화면(tmp_path):
    app = make_app(tmp_path, static_dir=str(tmp_path / "없는 폴더"))
    r = app.test_client().get("/", base_url=BASE)
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "화면 파일이 없습니다." in html
    assert TOKEN in html
    assert "!" not in html.replace("<!DOCTYPE html>", "")
    assert FALLBACK_HTML.replace("__PLANTIMG_TOKEN__", TOKEN) == html
    app.config["PLANTIMG"]["session"].close()


def test_쿠키_이름은_포트마다_다르다():
    assert cookie_name_for(8765) != cookie_name_for(8766)


@pytest.mark.parametrize("host", ["evil.example", "evil.example:8765", "127.0.0.1:9999", "localhost", "0.0.0.0:8765"])
def test_Host_가_다르면_거절(api, host):
    assert_error(api.c.get("/api/ping", base_url=BASE, headers={"Host": host}), 403, "bad_host")
    assert_error(api.c.get("/", base_url=BASE, headers={"Host": host}), 403, "bad_host")
    r = api.c.post("/api/open", base_url=BASE, json={"text": "x"},
                   headers={"Host": host, TOKEN_HEADER: TOKEN, "Origin": BASE})
    assert_error(r, 403, "bad_host")


def test_localhost_이름도_받는다(api):
    r = api.c.get("/api/ping", base_url="http://localhost:%d" % PORT)
    assert r.status_code == 200


def test_토큰이_없거나_틀리면_거절(api):
    r = api.c.post("/api/open", base_url=BASE, json={"text": "x"}, headers={"Origin": BASE})
    assert_error(r, 403, "bad_token")
    r = api.post("/api/open", {"text": "x"}, headers={TOKEN_HEADER: TOKEN + "x"})
    assert_error(r, 403, "bad_token")
    r = api.c.put("/api/images/p1/scale", base_url=BASE, json={"method": "none"})
    assert_error(r, 403, "bad_token")


@pytest.mark.parametrize("headers", [
    {"Origin": "http://evil.example"},
    {"Origin": "http://127.0.0.1:9999"},
    {"Origin": "null"},
    {"Origin": BASE, "Sec-Fetch-Site": "cross-site"},
    {"Origin": BASE, "Sec-Fetch-Site": "same-site"},
    {"Origin": None, "Referer": "http://evil.example/page"},
])
def test_다른_사이트에서_온_요청은_거절(api, headers):
    h = {TOKEN_HEADER: TOKEN}
    h.update({k: v for k, v in headers.items() if v is not None})
    r = api.c.post("/api/open", base_url=BASE, json={"text": "x"}, headers=h)
    assert_error(r, 403, "bad_origin")


def test_같은_주소에서_온_요청은_받는다(api):
    for h in ({"Origin": "http://localhost:%d" % PORT}, {"Origin": BASE, "Sec-Fetch-Site": "same-origin"},
              {"Referer": BASE + "/"}):
        hh = {TOKEN_HEADER: TOKEN}
        hh.update(h)
        r = api.c.post("/api/open", base_url=BASE, json={"text": "   "}, headers=hh)
        assert_error(r, 400, "empty_text")          # 보안 검사는 지나고, 빈 붙여넣기라 400


def test_쿠키_없는_GET_은_거절(tmp_path):
    app = make_app(tmp_path)
    c = app.test_client()
    for url in ("/api/state", "/api/images/p1", "/api/jobs/j1", "/static/app.js", "/fonts/Pretendard-Medium.otf",
                "/api/images/p1/tiles/0/0_0.jpg"):
        assert_error(c.get(url, base_url=BASE), 403, "no_cookie")
    c.set_cookie(cookie_name_for(PORT), "틀린값".encode("utf-8").hex(), domain="127.0.0.1")
    assert_error(c.get("/api/state", base_url=BASE), 403, "no_cookie")
    # 다른 포트의 쿠키 이름이면 받지 않습니다
    c2 = app.test_client()
    c2.set_cookie(cookie_name_for(PORT + 1), COOKIE, domain="127.0.0.1")
    assert_error(c2.get("/api/state", base_url=BASE), 403, "no_cookie")
    # 토큰 머리글이 맞으면 쿠키 없이도 받습니다
    assert c2.get("/api/state", base_url=BASE, headers={TOKEN_HEADER: TOKEN}).status_code == 200
    # 첫 화면을 거치면 받습니다
    c3 = app.test_client()
    c3.get("/", base_url=BASE)
    assert c3.get("/api/state", base_url=BASE).status_code == 200
    app.config["PLANTIMG"]["session"].close()


def test_정적_파일과_글꼴의_Content_Type(tmp_path):
    static = tmp_path / "static"
    (static / "sub").mkdir(parents=True)
    files = {"app.js": "text/javascript; charset=utf-8", "mod.mjs": "text/javascript; charset=utf-8",
             "app.css": "text/css; charset=utf-8", "icon.svg": "image/svg+xml", "data.json": "application/json",
             "sub/pic.png": "image/png", "readme.txt": "text/plain; charset=utf-8",
             "page.html": "text/html; charset=utf-8"}
    for name in files:
        (static / name).write_bytes(b"x")
    (static / "run.py").write_text("print(1)\n", encoding="utf-8")
    (static / "tool.exe").write_bytes(b"MZ")
    fonts = tmp_path / "fonts"
    fonts.mkdir()
    (fonts / "a.otf").write_bytes(b"OTTO")
    (fonts / "b.woff2").write_bytes(b"wOF2")
    (fonts / "c.css").write_text("x", encoding="utf-8")
    app = make_app(tmp_path, static_dir=str(static), fonts_dir=str(fonts))
    client = Api(app)
    for name, ctype in files.items():
        r = client.get("/static/" + name)
        assert r.status_code == 200, name
        assert r.headers["Content-Type"] == ctype, name
        assert r.headers["Cache-Control"] == "no-store", name
        assert r.headers["X-Content-Type-Options"] == "nosniff"
    for name, ctype in (("a.otf", "font/otf"), ("b.woff2", "font/woff2")):
        r = client.get("/fonts/" + name)
        assert r.status_code == 200 and r.headers["Content-Type"] == ctype
    assert MIME_TYPES[".otf"] == "font/otf"
    assert_error(client.get("/static/run.py"), 404, "not_found")
    assert_error(client.get("/static/tool.exe"), 404, "not_found")
    assert_error(client.get("/fonts/c.css"), 404, "not_found")
    assert_error(client.get("/static/없음.js"), 404, "not_found")
    assert client.get("/static/../fonts/a.otf").status_code == 404
    assert client.get("/static/%2e%2e/fonts/a.otf").status_code == 404
    client.session.close()


def test_실제_글꼴_파일(api):
    r = api.get("/fonts/Pretendard-Medium.otf")
    assert r.status_code == 200
    assert r.headers["Content-Type"] == "font/otf"
    assert r.get_data()[:4] == b"OTTO"


def test_모르는_주소와_방법은_같은_오류_꼴(api):
    assert_error(api.get("/api/없는주소"), 404, "not_found")
    assert_error(api.post("/api/state"), 405, "method_not_allowed")
    assert_error(api.get("/api/jobs/j999"), 404, "unknown_job")
    assert_error(api.get("/api/images/p9"), 404, "not_found_image")
    r = api.c.post("/api/open", base_url=BASE, data="{깨진", content_type="application/json",
                   headers={TOKEN_HEADER: TOKEN, "Origin": BASE})
    assert_error(r, 400, "bad_request")


# ---------------------------------------------------------------------------
# 열기
# ---------------------------------------------------------------------------

def test_따옴표와_여러_줄_붙여넣기(api, scene):
    text = '"%s"\r\n\n   \'%s\'  \n‪%s\n' % (scene["path"], scene["path2"], scene["path"])
    r = api.post("/api/open", {"text": text})
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert [a["name"] for a in body["added"]] == ["현미 600dpi.png", "현미 600dpi 둘째.png"]
    assert [a["id"] for a in body["added"]] == ["p1", "p2"]
    # 셋째 줄(앞에 U+202A 가 붙은 첫 경로)은 정리하면 첫 줄과 같은 경로라 한 번만 넣습니다
    assert body["skipped"] == []
    assert all(a["status"] == "new" for a in body["added"])
    # 다시 열면 오류가 아니고 '이미 열린 사진'으로 알립니다
    r = api.post("/api/open", {"text": scene["path"]})
    assert r.status_code == 200
    assert r.get_json()["added"] == []
    assert [s["code"] for s in r.get_json()["skipped"]] == ["already_open"]
    state = api.get("/api/state").get_json()
    assert [i["id"] for i in state["images"]] == ["p1", "p2"]
    assert state["recipe"]["methods"] and state["results_dir"].endswith("결과 (시험)")


def test_폴더는_숫자_이름순이고_사진_확장자만(api, scene):
    r = api.post("/api/open", {"text": scene["mixed"] + "\n"})
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert [a["name"] for a in body["added"]] == ["현미 1.png", "현미 2.png", "현미 3.PNG", "현미 10.png"]
    codes = {s["name"]: s["code"] for s in body["skipped"]}
    assert codes == {".숨김.png": "hidden", "메모.txt": "not_image", "하위 폴더": "subfolder"}
    for s in body["skipped"]:
        assert s["reason"] and "!" not in s["reason"] + s["advice"]


def test_없는_경로는_message_advice_로_알린다(api, scene):
    missing = os.path.join(scene["base"], "없는 폴더", "현미.png")
    body = assert_error(api.post("/api/open", {"text": '"%s"' % missing}), 404, "not_found")
    assert body["error"]["message"] == "이 경로에 파일이나 폴더가 없습니다."
    assert body["error"]["advice"] == "경로를 다시 확인해 주십시오."
    assert [s["path"] for s in body["skipped"]] == [missing]
    assert body["added"] == []
    assert_error(api.post("/api/open", {"text": "  \n\t\n"}), 400, "empty_text")
    assert_error(api.post("/api/open", {"paths": "문자열"}), 400, "bad_paths")
    assert_error(api.post("/api/open", {"text": "상대경로/사진.png"}), 400, "not_absolute")


def test_대화상자가_없으면_no_dialog(tmp_path):
    def runner(argv, timeout):
        raise OSError("실행 파일이 없습니다")

    app = make_app(tmp_path, dialog_runner=runner)
    client = Api(app)
    body = assert_error(client.post("/api/dialog", {"kind": "files"}), 503, "no_dialog")
    assert body["status"] == "no_dialog"
    assert [t["method"] for t in body["tried"]] == ["tkinter"]
    assert_error(client.post("/api/dialog", {"kind": "사진"}), 400, "bad_kind")
    client.session.close()


def test_대화상자에서_고른_경로(tmp_path, scene):
    line = json.dumps({"plantimg_dialog": 1, "status": "ok", "paths": [scene["path"]]})

    def runner(argv, timeout):
        return 0, (line + "\n").encode("utf-8"), b""

    app = make_app(tmp_path, dialog_runner=runner)
    client = Api(app)
    r = client.post("/api/dialog", {"kind": "files"})
    assert r.status_code == 200
    assert r.get_json()["status"] == "ok"
    assert r.get_json()["paths"] == [scene["path"]]
    client.session.close()


# ---------------------------------------------------------------------------
# 사진 준비, 타일, 축척
# ---------------------------------------------------------------------------

def test_사진_준비와_타일(api, scene):
    (pid,) = api.open(scene["path"])
    assert_error(api.get("/api/images/%s/tiles/0/0_0.jpg" % pid), 409, "not_loaded")
    out = api.load(pid)
    assert (out["width"], out["height"]) == (1600, 1100)
    info = api.info(pid)
    assert info["loaded"] and info["current"] and info["status"] == "ready"
    assert info["levels"] and info["tile_version"] == info["sha256"][:16]
    r = api.get("/api/images/%s/tiles/0/0_0.jpg?v=%s" % (pid, info["tile_version"]))
    assert r.status_code == 200
    assert r.headers["Content-Type"] == "image/jpeg"
    assert r.get_data()[:2] == b"\xff\xd8"
    assert "max-age" in r.headers["Cache-Control"]
    assert_error(api.get("/api/images/%s/tiles/0/99_99.jpg" % pid), 404, "no_tile")
    view = api.job(api.post("/api/images/%s/load" % pid).get_json()["job_id"])
    assert view["steps"] == 3 and view["status"] == "done"
    assert isinstance(view["elapsed_s"], (int, float))


def test_축척_파일_dpi(api, scene):
    (pid,) = api.open(scene["path"])
    info = api.info(pid)
    s = info["scale"]
    assert s["method"] == "dpi" and s["from"] == "file" and s["unit"] == "mm"
    assert s["mm_per_px"] == pytest.approx(MM_FILE, rel=1e-12)
    assert s["raw"] == [PPM, PPM] and s["raw_unit"] == "px/m"
    assert info["scale_warnings"] == []


def test_축척_dpi_입력(api, scene):
    (pid,) = api.open(scene["path"])
    r = api.put("/api/images/%s/scale" % pid, {"method": "dpi", "dpi": 1200, "base_version": api.version(pid)})
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert body["scale"]["mm_per_px"] == pytest.approx(25.4 / 1200, rel=1e-12)
    assert body["scale"]["from"] == "input" and body["job_id"] is None
    assert body["history"]["undo_text"] == "축척 바꾸기"
    # 파일 값으로 되돌리기(dpi null)
    r = api.put("/api/images/%s/scale" % pid, {"method": "dpi", "dpi": None, "base_version": body["version"]})
    assert r.get_json()["scale"]["mm_per_px"] == pytest.approx(MM_FILE, rel=1e-12)
    assert_error(api.put("/api/images/%s/scale" % pid, {"method": "dpi", "dpi": 0, "base_version": api.version(pid)}),
                 400, "bad_scale")
    assert_error(api.put("/api/images/%s/scale" % pid, {"method": "dpi", "dpi": "육백",
                                                         "base_version": api.version(pid)}), 400, "bad_scale")


def test_축척_두_점(api, scene):
    (pid,) = api.open(scene["path"])
    body = {"method": "points", "points": [[10, 20], [610, 20]], "real_length_mm": 25.4,
            "base_version": api.version(pid)}
    r = api.put("/api/images/%s/scale" % pid, body)
    assert r.status_code == 200, r.get_json()
    s = r.get_json()["scale"]
    assert s["method"] == "points" and s["source"] == "두 점"
    assert s["mm_per_px"] == pytest.approx(25.4 / 600, rel=1e-12)
    assert s["points"] == [[10.0, 20.0], [610.0, 20.0]] and s["real_length_mm"] == 25.4
    same = dict(body, points=[[5, 5], [5, 5]], base_version=api.version(pid))
    assert_error(api.put("/api/images/%s/scale" % pid, same), 400, "same_points")
    bad = dict(body, real_length_mm=-1, base_version=api.version(pid))
    assert_error(api.put("/api/images/%s/scale" % pid, bad), 400, "bad_scale")


def test_축척_없음은_주의(api, scene):
    (pid,) = api.open(scene["path"])
    r = api.put("/api/images/%s/scale" % pid, {"method": "none", "base_version": api.version(pid)})
    assert r.status_code == 200
    body = r.get_json()
    assert body["scale"]["mm_per_px"] is None and body["scale"]["unit"] == "px"
    (w,) = [w for w in body["warnings"] if w["code"] == "no_scale"]
    assert w["kind"] == "주의" and w["banner"] == engine.NO_SCALE_BANNER
    assert notice_kind(w) == "주의"


def test_축척_가로세로_다름(api, scene):
    (pid,) = api.open(scene["odd"])
    info = api.info(pid)
    assert info["scale"]["method"] == "none" and info["scale"]["mm_per_px"] is None
    codes = {w["code"]: w["kind"] for w in info["scale_warnings"]}
    assert codes == {"no_scale": "주의", "non_square": "주의"}
    v = info["version"]
    assert_error(api.put("/api/images/%s/scale" % pid, {"method": "dpi", "dpi": None, "base_version": v}),
                 400, "non_square")
    assert_error(api.put("/api/images/%s/scale" % pid, {"method": "dpi", "dpi": [600, 300], "base_version": v}),
                 400, "non_square")
    # 두 점으로는 정할 수 있습니다
    r = api.put("/api/images/%s/scale" % pid, {"method": "points", "points": [[0, 0], [0, 300]],
                                                "real_length_mm": 12.7, "base_version": v})
    assert r.status_code == 200
    assert r.get_json()["scale"]["mm_per_px"] == pytest.approx(12.7 / 300, rel=1e-12)


def test_같은_폴더에_축척_적용(api, scene):
    p1, p2 = api.open(scene["path"], scene["path2"])
    v = api.version(p1)
    api.put("/api/images/%s/scale" % p1, {"method": "dpi", "dpi": 1200, "base_version": v})
    r = api.post("/api/images/%s/scale/apply-folder" % p1, {"base_version": api.version(p1)})
    assert r.status_code == 200, r.get_json()
    out = r.get_json()
    assert out["applied"] == 1 and out["needs_reanalysis"] == 0
    s = api.info(p2)["scale"]
    assert s["from"] == "folder" and s["applied_from"] == "현미 600dpi.png"
    assert s["mm_per_px"] == pytest.approx(25.4 / 1200, rel=1e-12)
    assert api.info(p2)["history"]["undo_text"] == "축척 바꾸기(같은 폴더에 적용)"


# ---------------------------------------------------------------------------
# 분석, 결과, 윤곽
# ---------------------------------------------------------------------------

def test_분석_작업을_끝까지(api, scene):
    (pid,) = api.open(scene["path"])
    api.load(pid)
    r = api.post("/api/images/%s/analyze" % pid, {"base_version": api.version(pid)})
    assert r.status_code == 202
    job_id = r.get_json()["job_id"]
    view = api.job(job_id)
    assert view["status"] == "done" and view["kind"] == "analyze" and view["steps"] == 3
    assert view["result"]["n_rows"] == N_DEFAULT
    res = api.result(pid)
    assert res["status"] == "analyzed" and res["unit"] == "mm"
    assert len(res["rows"]) == N_DEFAULT
    assert [row["label"] for row in res["rows"]] == list(range(1, N_DEFAULT + 1))
    names = [c["name"] for c in res["columns"]]
    assert names[0] == "면적" and "최대 지름" in names and "장축" in names and "긴 변" in names
    # SG 화면 단계 A(2026-12-10): 종자 레시피 결과에는 기존 16열 뒤에 SG 여섯 열(group 'SG')이 더해집니다
    assert ({c["group"] for c in res["columns"]} >= {"feret", "ellipse", "rect"} or len(res["columns"]) == 16
            or (len(res["columns"]) == 16 + 6 and [c["group"] for c in res["columns"][16:]] == ["SG"] * 6))
    assert res["summary"]["n"] == N_DEFAULT and res["summary"]["n_measured"] == N_DEFAULT
    area = [row["values"]["Area"] for row in res["rows"]]
    assert res["summary"]["means"]["Area"] == pytest.approx(math.fsum(area) / len(area), rel=1e-15)
    assert res["history"]["undo_text"] == "분석"
    assert res["threshold"]["method"]
    # 결과 값은 analyze_image 를 바로 부른 값과 같습니다(잰 값 그대로)
    direct = engine.analyze_image(read_image(scene["path"]), auto={"method": res["threshold"]["method"]},
                                  mm_per_px=MM_FILE, recipe=api.session.engine_recipe)
    assert len(direct["rows"]) == N_DEFAULT
    for row, d in zip(res["rows"], direct["rows"], strict=True):
        assert row["values"]["Area"] == d["Area"] and row["values"]["Feret"] == d["Feret"]
    # 윤곽
    o = api.get("/api/images/%s/outlines?v=%d" % (pid, res["version"]))
    assert o.status_code == 200 and o.headers["Content-Type"] == "application/octet-stream"
    assert int(o.headers["X-Plantimg-Version"]) == res["version"] and len(o.get_data()) > 0
    # 분리 켜고 다시 분석하면 40
    out = api.analyze(pid, settings={"split": True})
    assert out["n_rows"] == N_SPLIT
    assert len(api.result(pid)["rows"]) == N_SPLIT
    assert api.info(pid)["history"]["undo_text"] == "다시 분석"


def test_화면에_준비하지_않은_사진도_분석한다(api, scene):
    (pid,) = api.open(scene["path"])
    out = api.analyze(pid)
    assert out["n_rows"] == N_DEFAULT
    assert api.info(pid)["sha256"]


def test_축척_없이_분석하면_px_와_주의(api, scene):
    (pid,) = api.open(scene["path"])
    api.put("/api/images/%s/scale" % pid, {"method": "none", "base_version": api.version(pid)})
    api.analyze(pid)
    res = api.result(pid)
    assert res["unit"] == "px"
    area = [c for c in res["columns"] if c["key"] == "Area"][0]
    assert area["unit"] == "px²" or area["unit"].startswith("px")
    assert area["digits"] == 0
    (w,) = [w for w in res["warnings"] if w["code"] == "no_scale"]
    assert w["kind"] == "주의"


def test_분석_설정_오류(api, scene):
    (pid,) = api.open(scene["path"])
    v = api.version(pid)
    assert_error(api.post("/api/images/%s/analyze" % pid, {"method": "모름", "base_version": v}), 400, "bad_threshold")
    assert_error(api.post("/api/images/%s/analyze" % pid, {"method": "manual", "value": -3, "base_version": v}),
                 400, "bad_manual_value")
    assert_error(api.post("/api/images/%s/analyze" % pid, {"settings": {"모름": 1}, "base_version": v}),
                 400, "bad_settings")
    assert_error(api.post("/api/images/%s/analyze" % pid, {"settings": {"split": "예"}, "base_version": v}),
                 400, "bad_settings")
    assert_error(api.post("/api/images/%s/analyze" % pid, {}), 400, "no_version")
    assert_error(api.get("/api/images/%s/result" % pid), 404, "not_analyzed")
    assert_error(api.get("/api/images/%s/outlines" % pid), 404, "not_analyzed")


def test_남은_메모리가_모자라_보이면_주의(tmp_path, scene):
    app = make_app(tmp_path, memory_probe=lambda: 1000)
    client = Api(app)
    (pid,) = client.open(scene["path"])
    client.load(pid)
    r = client.post("/api/images/%s/analyze" % pid, {"base_version": client.version(pid)})
    (w,) = r.get_json()["warnings"]
    assert w["code"] == "memory_low" and w["kind"] == "주의"
    assert w["details"]["need_bytes"] == 1600 * 1100 * 15     # 픽셀당 15 바이트(Phase 9b R9b-RC-01)
    assert client.job(r.get_json()["job_id"])["status"] == "done"     # 막지 않습니다
    client.session.close()


# ---------------------------------------------------------------------------
# 빼기·되돌리기·다시 하기, 판 번호
# ---------------------------------------------------------------------------

def test_빼기_되돌리기_다시하기_새_동작이면_다시하기_비움(api, scene):
    (pid,) = api.open(scene["path"])
    api.analyze(pid)
    v0 = api.version(pid)
    r = api.edit(pid, "exclude", [5])
    assert r.status_code == 200, r.get_json()
    e = r.get_json()
    assert e["user_excluded"] == [5] and e["version"] == v0 + 1 and e["done_text"] == "5번 빼기"
    assert e["summary"]["n"] == N_DEFAULT - 1 and e["changed"] == ["exclusions"]
    assert [row["user_excluded"] for row in api.result(pid)["rows"]][4] is True
    # 이미 뺀 번호를 또 빼면 바뀌지 않음(판 번호 그대로)
    again = api.edit(pid, "exclude", [5]).get_json()
    assert again["changed"] == [] and again["version"] == v0 + 1
    u = api.undo(pid).get_json()
    assert u["user_excluded"] == [] and u["history"]["can_redo"] and u["history"]["redo_text"] == "5번 빼기"
    d = api.undo(pid, "redo").get_json()
    assert d["user_excluded"] == [5] and not d["history"]["can_redo"]
    api.undo(pid)
    assert api.info(pid)["history"]["can_redo"]
    n = api.edit(pid, "exclude", [7, 8]).get_json()
    assert n["user_excluded"] == [7, 8] and n["history"]["can_redo"] is False
    assert_error(api.undo(pid, "redo"), 409, "nothing_to_redo")
    # 되살리기
    i = api.edit(pid, "include", [8]).get_json()
    assert i["user_excluded"] == [7] and i["done_text"] == "8번 되살리기"
    # 처음 분석까지 되돌리면 분석 전 상태
    while api.info(pid)["history"]["can_undo"]:
        assert api.undo(pid).status_code == 200
    assert api.info(pid)["status"] == "ready"
    assert_error(api.get("/api/images/%s/result" % pid), 404, "not_analyzed")
    assert_error(api.undo(pid), 409, "nothing_to_undo")
    redo = api.undo(pid, "redo").get_json()
    assert redo["status"] == "analyzed" and redo["done_text"] == "분석"


def test_빼기_요청_오류(api, scene):
    (pid,) = api.open(scene["path"])
    assert_error(api.edit(pid, "exclude", [1]), 409, "not_analyzed")
    api.analyze(pid)
    assert_error(api.edit(pid, "exclude", [999]), 400, "unknown_label")
    assert_error(api.edit(pid, "지우기", [1]), 400, "bad_action")
    assert_error(api.edit(pid, "exclude", ["1"]), 400, "bad_labels")
    assert_error(api.edit(pid, "exclude", []), 400, "bad_labels")
    assert_error(api.edit(pid, "exclude", [True]), 400, "bad_labels")


def test_판_번호가_다르면_409_와_최신_상태(api, scene):
    (pid,) = api.open(scene["path"])
    api.analyze(pid)
    v = api.version(pid)
    api.edit(pid, "exclude", [3], base_version=v)
    body = assert_error(api.edit(pid, "exclude", [4], base_version=v), 409, "version_conflict")
    assert body["state"]["version"] == v + 1 and body["state"]["id"] == pid
    assert_error(api.post("/api/images/%s/undo" % pid, {"base_version": v}), 409, "version_conflict")
    assert_error(api.put("/api/images/%s/scale" % pid, {"method": "none", "base_version": v}), 409, "version_conflict")
    assert_error(api.post("/api/images/%s/analyze" % pid, {"base_version": v}), 409, "version_conflict")
    assert_error(api.post("/api/images/%s/undo" % pid, {"base_version": "1"}), 400, "no_version")
    assert api.result(pid)["summary"]["user_excluded"] == [3]


def test_다시_분석_되돌리기와_라벨이_같으면_뺀_물체_유지(api, scene):
    (pid,) = api.open(scene["path"])
    api.load(pid)
    api.analyze(pid)
    api.edit(pid, "exclude", [3])
    first_id = api.result(pid)["analysis_id"]
    # 같은 설정으로 다시 분석: 라벨이 np.array_equal 이므로 뺀 물체를 그대로 둡니다
    same = api.analyze(pid)
    assert same["kept_exclusions"] is True and same["released"] == [] and same["notice"] == ""
    res = api.result(pid)
    assert res["summary"]["user_excluded"] == [3] and res["analysis_id"] != first_id
    # 분리를 켜면 라벨이 달라지므로 풀고 알립니다
    split = api.analyze(pid, settings={"split": True})
    assert split["released"] == [3] and split["kept_exclusions"] is False
    assert split["notice"] == RELEASED_NOTICE % 1
    assert "!" not in split["notice"]
    res = api.result(pid)
    assert len(res["rows"]) == N_SPLIT and res["summary"]["user_excluded"] == []
    # 되돌리면 앞 결과(36개)와 뺀 번호가 돌아옵니다
    u = api.undo(pid).get_json()
    assert u["done_text"] == "다시 분석" and set(u["changed"]) == {"analysis", "exclusions"}
    assert u["user_excluded"] == [3]
    res = api.result(pid)
    assert len(res["rows"]) == N_DEFAULT and res["settings"]["given"].get("split") in (False, None)
    o = api.get("/api/images/%s/outlines" % pid)
    assert int(o.headers["X-Plantimg-Version"]) == u["version"]
    # 다시 하기
    d = api.undo(pid, "redo").get_json()
    assert d["user_excluded"] == [] and len(api.result(pid)["rows"]) == N_SPLIT


def test_분석한_뒤_축척을_바꾸면_다시_분석하고_한_단계로_되돌린다(api, scene):
    (pid,) = api.open(scene["path"])
    api.analyze(pid)
    area_file = api.result(pid)["rows"][0]["values"]["Area"]
    r = api.put("/api/images/%s/scale" % pid, {"method": "dpi", "dpi": 1200, "base_version": api.version(pid)})
    body = r.get_json()
    assert body["job_id"]
    view = api.job(body["job_id"])
    assert view["status"] == "done"
    res = api.result(pid)
    assert res["scale"]["mm_per_px"] == pytest.approx(25.4 / 1200, rel=1e-12)
    assert res["history"]["undo_text"] == "축척 바꾸기"
    assert res["rows"][0]["values"]["Area"] != area_file
    api.undo(pid)
    res = api.result(pid)
    assert res["scale"]["mm_per_px"] == pytest.approx(MM_FILE, rel=1e-12)
    assert res["rows"][0]["values"]["Area"] == area_file
    assert api.info(pid)["status"] == "analyzed"


def test_분석을_기다리는_동안_편집은_409_이고_마지막_요청만_계산(tmp_path, scene):
    jobs = JobQueue()
    app = make_app(tmp_path, jobs=jobs)
    client = Api(app)
    (pid,) = client.open(scene["path"])
    client.analyze(pid)
    gate = threading.Event()
    blocker = jobs.submit("시험", lambda report: gate.wait(WAIT_S))
    v = client.version(pid)
    first = client.post("/api/images/%s/analyze" % pid, {"base_version": v, "settings": {"split": True}})
    second = client.post("/api/images/%s/analyze" % pid, {"base_version": v, "settings": {"split": False}})
    assert first.status_code == 202 and second.status_code == 202
    assert client.info(pid)["busy"] is True
    assert_error(client.edit(pid, "exclude", [1], base_version=v), 409, "busy")
    assert_error(client.post("/api/images/%s/undo" % pid, {"base_version": v}), 409, "busy")
    body = assert_error(client.post("/api/export"), 400, "no_images")
    assert [x["code"] for x in body["left_out"]] == ["busy_left_out"]
    gate.set()
    assert client.job(blocker)["status"] == "done"
    assert client.job(first.get_json()["job_id"])["status"] == "superseded"
    last = client.job(second.get_json()["job_id"])
    assert last["status"] == "done" and last["result"]["n_rows"] == N_DEFAULT
    assert client.info(pid)["busy"] is False
    client.session.close()


# ---------------------------------------------------------------------------
# 내보내기와 결과 폴더 열기
# ---------------------------------------------------------------------------

def test_내보내기_작업과_폴더_열기(tmp_path, scene):
    opened = []
    app = make_app(tmp_path, reveal=opened.append)
    client = Api(app)
    assert_error(client.post("/api/export"), 400, "no_images")
    p1, p2 = client.open(scene["path"], scene["path2"])
    client.load(p1)
    client.analyze(p1, settings={"split": True})
    client.edit(p1, "exclude", [5, 12])
    r = client.post("/api/export")
    assert r.status_code == 202
    assert r.get_json()["image_ids"] == [p1] and r.get_json()["left_out"] == []
    view = client.job(r.get_json()["job_id"])
    assert view["status"] == "done", view
    out = view["result"]
    assert out["export_id"] == "e1" and out["n_rows"] == N_SPLIT - 2
    results = client.session.results_dir
    assert os.path.dirname(out["folder"]) == results
    for rel in out["files"]:
        assert os.path.isfile(os.path.join(out["folder"], *rel.split("/"))), rel
    assert any(f.endswith(".xlsx") for f in out["files"]) and any(f.endswith(".csv") for f in out["files"])
    assert client.get("/api/state").get_json()["last_export"]["export_id"] == "e1"
    # 고른 사진 가운데 분석하지 않은 것은 left_out
    body = client.post("/api/export", {"image_ids": [p1, p2]}).get_json()
    assert [(x["id"], x["code"]) for x in body["left_out"]] == [(p2, "not_analyzed_left_out")]
    assert client.job(body["job_id"])["status"] == "done"
    # 결과 폴더 열기는 export_id 로만
    r = client.post("/api/reveal", {"export_id": "e1"})
    assert r.status_code == 200 and r.get_json()["folder"] == out["folder"]
    assert opened == [out["folder"]]
    assert_error(client.post("/api/reveal", {"export_id": "e99"}), 404, "unknown_export")
    assert_error(client.post("/api/reveal", {"folder": scene["src"]}), 404, "unknown_export")
    assert opened == [out["folder"]]
    client.session.close()


def test_축척이_바뀐_사진은_내보내지_않는다(api, scene):
    p1, p2 = api.open(scene["path"], scene["path2"])
    api.analyze(p1)
    api.analyze(p2)
    r = api.put("/api/images/%s/scale" % p1, {"method": "dpi", "dpi": 1200, "base_version": api.version(p1)})
    job_id = r.get_json()["job_id"]
    # p1 이 새 축척으로 다시 분석하는 동안에는 같은 폴더에 적용을 받지 않습니다
    # (판 번호는 다른 편집처럼 꼭 보냅니다. 검증 SEC-09)
    now = api.info(p1)
    if now["busy"]:
        assert_error(api.post("/api/images/%s/scale/apply-folder" % p1, {"base_version": now["version"]}), 409, "busy")
    assert api.job(job_id)["status"] == "done"
    out = api.post("/api/images/%s/scale/apply-folder" % p1, {"base_version": api.version(p1)}).get_json()
    assert out["applied"] == 1 and out["needs_reanalysis"] == 1
    assert api.info(p2)["status"] == "stale"
    body = api.post("/api/export").get_json()
    assert body["image_ids"] == [p1]
    assert [(x["id"], x["code"]) for x in body["left_out"]] == [(p2, "stale_left_out")]
    api.job(body["job_id"])


def test_폴더_열기에_실패하면_500_과_할_일(tmp_path, scene):
    def broken(folder):
        raise OSError("열 수 없습니다")

    app = make_app(tmp_path, reveal=broken)
    client = Api(app)
    (pid,) = client.open(scene["path"])
    client.analyze(pid)
    client.done(client.post("/api/export"))
    body = assert_error(client.post("/api/reveal", {"export_id": "e1"}), 500, "reveal_failed")
    assert body["error"]["advice"] == "탐색기에서 결과 폴더를 직접 열어 주십시오."
    assert os.path.isdir(body["folder"])
    client.session.close()


# ---------------------------------------------------------------------------
# JSON 값과 알림 나누기
# ---------------------------------------------------------------------------

def test_NaN_과_무한대는_null(api):
    value = {"a": float("nan"), "b": np.float32("inf"), "c": [np.nan, 1.5, np.int64(3)], "d": (np.float64(-np.inf),),
             "e": np.array([0.25, np.nan])}
    assert clean_json(value) == {"a": None, "b": None, "c": [None, 1.5, 3], "d": [None], "e": [0.25, None]}
    with api.app.app_context():
        text = api.app.json.dumps(value)
    assert "NaN" not in text and "Infinity" not in text
    assert json.loads(text)["c"] == [None, 1.5, 3]


def test_주의와_알림_나누기():
    assert notice_kind({"level": "info", "banner": "축척 없음"}) == "주의"
    assert notice_kind({"level": "info", "banner": ""}) == "알림"
    assert notice_kind({"level": "warning", "banner": ""}) == "주의"
    notes = Session._hole_notices({"absorbed_objects": 2, "released_kept": 1})
    assert [(n["code"], n["kind"], n["message"]) for n in notes] == [
        ("holes_absorbed", "알림", HOLES_ABSORBED_TEXT % 2),
        ("holes_released", "알림", HOLES_RELEASED_TEXT % 1),
    ]
    assert Session._hole_notices({}) == []


def test_작업이_오류면_code_message_advice(tmp_path, scene):
    app = make_app(tmp_path)
    client = Api(app)
    # 결과 폴더(tmp_path/결과 (시험))를 담은 폴더의 사진은 열지 않으므로 하위 폴더에 둡니다(검증 V4-03)
    os.makedirs(os.path.join(str(tmp_path), "사진"))
    victim = os.path.join(str(tmp_path), "사진", "잠시 있는 사진.png")
    write_image(victim, read_image(scene["path"])[:64, :64])
    (pid,) = client.open(victim)
    os.remove(victim)
    r = client.post("/api/images/%s/load" % pid)
    view = client.job(r.get_json()["job_id"])
    assert view["status"] == "error"
    err = view["error"]
    assert err["code"] == "not_found" and err["message"] and err["advice"]
    assert "!" not in err["message"] + err["advice"]
    assert client.info(pid)["status"] == "failed"
    client.session.close()


def test_작업_줄은_하나씩_돌고_오류를_문구로_바꾼다():
    jobs = JobQueue()
    gate = threading.Event()
    started = threading.Event()

    def slow(report):
        report(2)
        started.set()
        gate.wait(WAIT_S)
        return {"ok": 1}

    def oom(report):
        raise MemoryError()

    def broken(report):
        raise KeyError("뜻밖")

    first = jobs.submit("analyze", slow)
    second = jobs.submit("analyze", oom)
    third = jobs.submit("load", oom)
    fourth = jobs.submit("export", broken)
    assert started.wait(WAIT_S)
    assert jobs.get(first)["progress_text"].startswith("3단계 중 2단계: 물체를 나누고 있습니다(")
    assert jobs.get(second)["status"] == "queued" and jobs.busy()
    gate.set()
    assert jobs.wait(first, WAIT_S)["result"] == {"ok": 1}
    e2 = jobs.wait(second, WAIT_S)["error"]
    assert (e2["code"], e2["message"], e2["advice"]) == ("memory", "메모리가 모자라 분석하지 못했습니다.",
                                                         "다른 프로그램을 닫고 다시 분석해 주십시오.")
    assert jobs.wait(third, WAIT_S)["error"]["message"] == "메모리가 모자라 사진을 읽지 못했습니다."
    e4 = jobs.wait(fourth, WAIT_S)["error"]
    assert e4["code"] == "internal" and e4["detail"].startswith("KeyError")
    assert not jobs.busy()
    jobs.close()


def test_분석_중_메모리가_모자라면_계획_문구로_알리고_다시_할_수_있다(api, scene, monkeypatch):
    (pid,) = api.open(scene["path"])
    real = engine.analyze_image

    def oom(*args, **kwargs):
        raise MemoryError()

    monkeypatch.setattr(engine, "analyze_image", oom)
    r = api.post("/api/images/%s/analyze" % pid, {"base_version": api.version(pid)})
    view = api.job(r.get_json()["job_id"])
    assert view["status"] == "error"
    assert view["error"]["message"] == "메모리가 모자라 분석하지 못했습니다."
    assert view["error"]["advice"] == "다른 프로그램을 닫고 다시 분석해 주십시오."
    assert api.info(pid)["busy"] is False
    monkeypatch.setattr(engine, "analyze_image", real)
    assert api.analyze(pid)["n_rows"] == N_DEFAULT


def test_대화상자가_이미_열려_있으면_409_busy(tmp_path):
    entered = threading.Event()
    gate = threading.Event()
    line = json.dumps({"plantimg_dialog": 1, "status": "cancelled"})

    def runner(argv, timeout):
        entered.set()
        gate.wait(WAIT_S)
        return 0, (line + "\n").encode("utf-8"), b""

    app = make_app(tmp_path, dialog_runner=runner)
    first, second = Api(app), Api(app)
    box = {}
    t = threading.Thread(target=lambda: box.setdefault("r", first.post("/api/dialog", {"kind": "folder"})))
    t.start()
    try:
        assert entered.wait(WAIT_S)
        body = assert_error(second.post("/api/dialog", {"kind": "files"}), 409, "busy")
        assert body["status"] == "busy"
    finally:
        gate.set()
        t.join(WAIT_S)
    assert box["r"].status_code == 200 and box["r"].get_json()["status"] == "cancelled"
    first.session.close()
