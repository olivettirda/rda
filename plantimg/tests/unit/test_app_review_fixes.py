"""화면(plantimg.app) 독립 검증 지적의 수정(2026-12-09)을 확인합니다.

지적 번호와 시험
- V4-01  내보내기 작업은 라벨을 사진마다 QA 그림을 그릴 때 한 번씩만 풉니다(사진 수만큼 한꺼번에 풀지 않음).
- V4-02  분석 요청의 settings 는 보낸 키만 지금 값 위에 덮어쓰고, reset_settings 는 레시피 기본값에서 시작합니다.
- V4-03  결과 폴더를 바로 아래에 둔 폴더의 사진은 열 때 'holds_results' 로 알립니다. 내보내기의 'out_in_source' 권고는
         화면에서 할 수 있는 일로 바꿉니다. (2026-12-09 결정 P4-13 으로 '안에 담은'을 '바로 아래에 둔'으로 좁혔습니다.
         결과 폴더가 두 단계 이상 아래이면 엽니다. 자세한 시험은 test_app_recheck_fixes.py 에 있습니다.)
- V4-04  판 번호가 다를 때의 글.
- V4-05·V4-06  EXIF dpi 후보 글('…은 N입니다'), 72·96 dpi 주의(EXIF 후보를 쓴 때 포함), 읽기 알림의 짧은 글.
- V4-07  내보내기 진행 단계는 1 부터 세고 마지막 글은 '내보내기를 마쳤습니다' 입니다.
- V4-08  터무니없는 dpi 는 상태를 바꾸기 전에 400 'bad_scale' 이고, 사진 정보는 계속 200 입니다.
- V4-11  'same_name' 작업 오류에 폴더별 사진 번호('folders')를 함께 보냅니다.
- SEC-01 앞 포트가 비어 있어도 뒤 포트에 떠 있는 이 프로그램을 찾습니다.
- SEC-02 %XX 가 UTF-8 로 풀리지 않는 file 주소 한 줄 때문에 다른 줄을 못 여는 일이 없습니다.
- SEC-04 OpenCV 의 메모리 부족(code -4)은 '메모리 부족' 오류이고, 사진을 '읽지 못함'(failed)으로 적지 않습니다.
- SEC-05·SEC-07 설치 명령은 지금 파이썬으로 쓰고, 설치됐지만 불러오지 못하는 꾸러미는 다시 설치 명령과 끝 코드 2 입니다.
- SEC-06·SEC-08 인자 오류(포트 범위 밖 포함)는 한국어와 끝 코드 3 이고, 끌어다 놓은 파일은 열지 않는다고 알립니다.
         65535 를 넘는 포트는 보지 않습니다.
- SEC-12 는 tests/unit/test_app_main.py 의 소켓 넘기기 시험이 봅니다.
- SEC-09 같은 폴더에 적용은 판 번호가 꼭 있어야 합니다.
- SEC-10 다시 분석할 때 앞 라벨을 풀지 않고 압축본으로 같은지 봅니다(뺀 물체를 그대로 두는 판정은 같음).
- SEC-11 GET 요청도 Sec-Fetch-Site 가 다른 사이트이면 403 입니다.
- V-TQ-04 화면 서버로 내보낸 분석 조건(json)의 sha256·축척 원래 값·뺀 번호와, CSV 값이 analyze_image 와 같은지.

장면: 합성 현미 스캔(tools/phase3_qa.make_seed_scan, 1600 × 1100, PNG 에 600 dpi 를 적음 → 파일 값 23622 px/m).
레시피 기본(분리 끔)이면 물체 36, 분리를 켜면 40 입니다(test_app_api 와 같은 장면).

기대값의 출처
- 글: plantimg.app.session·paths·__main__ 의 글 상수(화면에 보이는 글을 한 곳에서 비교).
- mm/px: pHYs 23622 px/m 이면 1 px = 1000/23622 mm(이 시험 안에서 계산).
- CSV 값: 이 시험 안에서 analyze_image 를 불러 얻은 행.
- EXIF 사진: write_image 로 쓴 JPEG 에 Pillow 로 만든 EXIF 조각(APP1)을 넣습니다. 16비트 TIFF 는 write_image 가 8비트만
  쓰므로 tifffile 로 씁니다(시험 자료 만들기에만 씀).
"""

import csv
import hashlib
import http.server
import importlib.util
import json
import os
import socket
import struct
import sys
import threading
import time
import urllib.parse

import numpy as np
import pytest
import tifffile
from PIL import Image

from plantimg.api import analyze_image, read_image, write_image
from plantimg.app import __main__ as launcher
from plantimg.app import engine
from plantimg.app import paths as P
from plantimg.app import session as S
from plantimg.app.jobs import CV_NO_MEMORY_TEXT, MEMORY_TEXT, JobQueue, is_memory_error
from plantimg.app.server import TOKEN_HEADER, create_app
from plantimg.app.session import (
    DPI_DEFAULT_TEXT,
    EXIF_DPI_ADVICE,
    EXIF_DPI_DEFAULT_ADVICE,
    EXIF_DPI_TEXT,
    EXPORT_ADVICE,
    READ_NOTE_OTHER,
    READ_NOTE_TEXTS,
    Session,
)
from plantimg.app.store import pack_labels
from plantimg.scale import read_resolution

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PORT = 8765
BASE = "http://127.0.0.1:%d" % PORT
TOKEN = "시험-토큰-아님-검증수정".encode("utf-8").hex()
COOKIE = "cookie-for-review-fixes-0123456789"
PPM = 23622
MM_FILE = 1000.0 / PPM
N_DEFAULT = 36
N_SPLIT = 40
WAIT_S = 120.0
SOURCE = ["Label", "Area", "Feret", "MinFeret", ("Feret", "MinFeret"), "Major", "Minor", "AR", "RectL", "RectW",
          ("RectL", "RectW"), "Perim.", "Circ.", "Solidity", "Round", "X", "Y"]
# SG 3단계(2026-12-10, 사용자 결정 질문 B): 종자 레시피를 내보낸 CSV 에는 SG 여섯 열이 맨 끝에 붙습니다.
# 값은 analyze_image 의 'sg_rows' 에서 같은 물체 번호의 행(이 키)입니다. 화면 API 의 결과(columns·rows)에도 SG 화면
# 단계 A(2026-12-10)부터 이 여섯 열이 있습니다(tests/unit/test_app_sg_api.py. SG 3단계에 적은 '아직 없습니다'를 고쳤습니다).
SG_SOURCE = ["SG_L", "SG_W", "SG_LWR", "SG_AS", "SG_PL", "SG_CS"]


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_for_app_review",
                                                  os.path.join(ROOT, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def jpeg_with_exif_dpi(path, rgb, dpi):
    """write_image 로 JPEG 을 쓰고, EXIF(XResolution·YResolution = dpi, 단위 인치) 조각을 JFIF 조각 뒤에 넣습니다."""
    write_image(path, rgb)
    with open(path, "rb") as f:
        data = f.read()
    assert data[:2] == b"\xff\xd8"
    ex = Image.Exif()
    ex[282] = float(dpi)
    ex[283] = float(dpi)
    ex[296] = 2
    payload = ex.tobytes()
    seg = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    pos = 2
    if data[2:4] == b"\xff\xe0":
        pos = 4 + struct.unpack(">H", data[4:6])[0]
    with open(path, "wb") as f:
        f.write(data[:pos] + seg + data[pos:])


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    tool = load_tool()
    base = str(tmp_path_factory.mktemp("검증 수정 화면"))
    src = os.path.join(base, "시범 사진 (합성)")
    os.makedirs(src)
    rgb, _ = tool.make_seed_scan()
    path = os.path.join(src, "현미 600dpi.png")
    write_image(path, rgb)
    tool._add_png_dpi(path, 600)
    path2 = os.path.join(src, "현미 600dpi 둘째.png")
    write_image(path2, rgb)
    tool._add_png_dpi(path2, 600)
    same = []
    for folder in ("가", "나"):
        os.makedirs(os.path.join(base, folder))
        p = os.path.join(base, folder, "현미.png")
        write_image(p, rgb)
        tool._add_png_dpi(p, 600)
        same.append(p)
    exif = os.path.join(base, "EXIF 사진")
    os.makedirs(exif)
    exif72 = os.path.join(exif, "현미 EXIF 72.jpg")
    jpeg_with_exif_dpi(exif72, rgb[:200, :300], 72)
    exif600 = os.path.join(exif, "현미 EXIF 600.jpg")
    jpeg_with_exif_dpi(exif600, rgb[:200, :300], 600)
    png96 = os.path.join(exif, "현미 96dpi.png")
    write_image(png96, rgb[:200, :300])
    tool._add_png_dpi(png96, 96)
    deep = os.path.join(base, "16비트")
    os.makedirs(deep)
    tif16 = os.path.join(deep, "현미 16비트.tif")
    tifffile.imwrite(tif16, rgb.astype(np.uint16) * 257, photometric="rgb", resolution=(600, 600),
                     resolutionunit="INCH")
    return {"base": base, "src": src, "path": path, "path2": path2, "same": same, "exif72": exif72,
            "exif600": exif600, "png96": png96, "tif16": tif16, "rgb": rgb, "tool": tool}


class Api:
    """시험 손님. 첫 화면을 불러 쿠키를 받고, POST·PUT 에는 토큰 머리글과 Origin 을 붙입니다."""

    def __init__(self, app):
        self.app = app
        self.session = app.config["PLANTIMG"]["session"]
        self.c = app.test_client()
        assert self.c.get("/", base_url=BASE).status_code == 200

    def get(self, url, **kw):
        return self.c.get(url, base_url=BASE, **kw)

    def post(self, url, body=None, method="POST"):
        kw = {"json": body} if body is not None else {}
        return self.c.open(url, method=method, base_url=BASE, headers={TOKEN_HEADER: TOKEN, "Origin": BASE}, **kw)

    def put(self, url, body=None):
        return self.post(url, body, method="PUT")

    def job(self, job_id):
        end = time.monotonic() + WAIT_S
        while True:
            view = self.get("/api/jobs/%s" % job_id).get_json()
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

    def analyze(self, image_id, **body):
        body.setdefault("base_version", self.version(image_id))
        return self.done(self.post("/api/images/%s/analyze" % image_id, body))

    def result(self, image_id):
        r = self.get("/api/images/%s/result" % image_id)
        assert r.status_code == 200, r.get_json()
        return r.get_json()

    def scale(self, image_id, **body):
        body.setdefault("base_version", self.version(image_id))
        return self.put("/api/images/%s/scale" % image_id, body)


def make_app(tmp_path, results=None, jobs=None):
    results = results or os.path.join(str(tmp_path), "결과 (시험)")
    session = Session(results_dir=results, jobs=jobs, app_info={"program": "plantimg", "version": "시험"},
                      memory_probe=lambda: None)
    return create_app(token=TOKEN, cookie=COOKIE, port=PORT, session=session, dialog_platform="linux", run_id="시험")


@pytest.fixture
def api(tmp_path):
    client = Api(make_app(tmp_path))
    yield client
    client.session.close()


def assert_error(resp, status, code):
    assert resp.status_code == status, (resp.status_code, resp.get_data(as_text=True))
    err = resp.get_json()["error"]
    assert err["code"] == code
    assert err["message"].strip() and isinstance(err["advice"], str)
    assert "!" not in err["message"] + err["advice"]
    return resp.get_json()


# ---------------------------------------------------------------------------
# V4-02: settings 덮어쓰기와 reset_settings
# ---------------------------------------------------------------------------

def test_V4_02_settings_는_보낸_키만_덮어쓰고_reset_settings_는_레시피에서_시작한다(api, scene):
    recipe_settings = api.get("/api/state").get_json()["recipe"]["settings"]
    (pid,) = api.open(scene["path"])
    out = api.analyze(pid, settings={"split": True})
    assert out["n_rows"] == N_SPLIT
    assert api.result(pid)["settings"]["given"] == dict(recipe_settings, split=True)
    # 다른 키 하나만 보내도 분리는 켠 채로 남습니다(고치기 전에는 분리가 꺼져 36개였음)
    out = api.analyze(pid, settings={"exclude_edges": True})
    assert api.result(pid)["settings"]["given"] == dict(recipe_settings, split=True, exclude_edges=True)
    assert out["n_rows"] == N_SPLIT
    # settings 없이 문턱만 바꿔도 설정은 그대로입니다
    api.analyze(pid, method="triangle")
    assert api.result(pid)["settings"]["given"] == dict(recipe_settings, split=True, exclude_edges=True)
    api.analyze(pid, method="otsu")
    # 최소 면적은 한 단위만 남깁니다
    api.analyze(pid, settings={"min_area_px": 30})
    given = api.result(pid)["settings"]["given"]
    assert given["min_area_px"] == 30 and "min_area_mm2" not in given and given["split"] is True
    api.analyze(pid, settings={"min_area_mm2": 0.05})
    given = api.result(pid)["settings"]["given"]
    assert given["min_area_mm2"] == 0.05 and "min_area_px" not in given and given["split"] is True
    # reset_settings: 레시피 기본값에서 시작합니다
    out = api.analyze(pid, reset_settings=True)
    assert api.result(pid)["settings"]["given"] == dict(recipe_settings)
    assert out["n_rows"] == N_DEFAULT
    out = api.analyze(pid, reset_settings=True, settings={"split": True})
    assert api.result(pid)["settings"]["given"] == dict(recipe_settings, split=True)
    assert out["n_rows"] == N_SPLIT
    v = api.version(pid)
    for bad in ("예", 1, None):
        assert_error(api.post("/api/images/%s/analyze" % pid, {"reset_settings": bad, "base_version": v}),
                     400, "bad_settings")


# ---------------------------------------------------------------------------
# V4-03: 결과 폴더를 담은 폴더의 사진
# ---------------------------------------------------------------------------

def test_V4_03_결과_폴더를_담은_폴더의_사진은_열지_않고_까닭과_할_일을_알린다(tmp_path, scene):
    prog = tmp_path / "프로그램 폴더"
    results = prog / "results"
    sub = prog / "사진 모음"
    sub.mkdir(parents=True)
    client = Api(make_app(tmp_path, results=str(results)))
    try:
        rgb = scene["rgb"][:64, :64]
        direct = str(prog / "바로 둔 사진.png")
        write_image(direct, rgb)
        above = str(tmp_path / "한 단계 위 사진.png")
        write_image(above, rgb)
        inside = str(sub / "하위 폴더 사진.png")
        write_image(inside, rgb)
        message, advice = P.SKIP_TEXT["holds_results"]
        body = assert_error(client.post("/api/open", {"paths": [direct]}), 400, "holds_results")
        assert body["error"]["message"] == message and body["error"]["advice"] == advice
        assert [s["code"] for s in body["skipped"]] == ["holds_results"]
        # 폴더를 열어도 같습니다
        body = assert_error(client.post("/api/open", {"text": str(prog)}), 400, "holds_results")
        assert body["added"] == []
        # 고친 까닭(결정 P4-13, 재확인 R-01·R-02): 예전에는 'above'(프로그램 폴더의 부모에 둔 사진)도 holds_results 로
        # 막았습니다. 그러면 프로그램을 바탕 화면에 풀고 사진도 바탕 화면에 둔 흔한 배치에서 사진을 열 수 없습니다.
        # 이제 결과 폴더가 사진 폴더의 두 단계 이상 아래이면(사진 폴더 자체에는 아무것도 생기지 않음) 엽니다.
        assert client.open(above) == ["p1"]
        # 결과 폴더를 담지 않은 하위 폴더의 사진도 엽니다
        assert client.open(inside) == ["p2"]
        assert not results.exists()
    finally:
        client.session.close()


def test_V4_03_내보내기의_out_in_source_권고는_화면의_할_일로_바꾼다(api, scene, monkeypatch):
    (pid,) = api.open(scene["path"])
    api.analyze(pid)
    real = engine.export_results

    def blocked(code):
        def fake(*args, **kwargs):
            raise engine.ExportError(code, "막혔습니다.", "엔진의 권고입니다.", names=["현미 600dpi.png"])
        return fake

    monkeypatch.setattr(engine, "export_results", blocked("out_in_source"))
    view = api.job(api.post("/api/export").get_json()["job_id"])
    err = view["error"]
    assert view["status"] == "error" and err["code"] == "out_in_source"
    assert err["message"] == "막혔습니다." and err["advice"] == EXPORT_ADVICE["out_in_source"]
    assert "folders" not in err
    # 다른 code 는 엔진의 권고 그대로입니다
    monkeypatch.setattr(engine, "export_results", blocked("write_failed"))
    err = api.job(api.post("/api/export").get_json()["job_id"])["error"]
    assert err["code"] == "write_failed" and err["advice"] == "엔진의 권고입니다."
    monkeypatch.setattr(engine, "export_results", real)


# ---------------------------------------------------------------------------
# V4-04: 판 번호가 다를 때의 글
# ---------------------------------------------------------------------------

def test_V4_04_판_번호가_다르면_바뀐_화면을_확인하게_한다(api, scene):
    (pid,) = api.open(scene["path"])
    v = api.version(pid)
    assert api.scale(pid, method="dpi", dpi=1200, base_version=v).status_code == 200
    body = assert_error(api.scale(pid, method="none", base_version=v), 409, "version_conflict")
    assert body["error"]["message"] == "사진 상태가 바뀌어 요청을 받지 않았습니다."
    assert body["error"]["advice"] == "바뀐 화면을 확인한 뒤 다시 해 주십시오."
    assert body["state"]["version"] == v + 1


# ---------------------------------------------------------------------------
# V4-05·V4-06: EXIF 후보, 72·96 dpi, 읽기 알림
# ---------------------------------------------------------------------------

def test_V4_05_EXIF_72dpi_후보는_기본값일_수_있다고_알리고_쓰면_주의(api, scene):
    info = read_resolution(scene["exif72"])
    assert info["dpi"] is None and info["exif_dpi"] is not None
    (pid,) = api.open(scene["exif72"])
    got = api.info(pid)
    assert got["scale"]["mm_per_px"] is None
    (n,) = [w for w in got["warnings"] if w["code"] == "exif_dpi"]
    assert n["kind"] == "알림"
    assert n["message"] == EXIF_DPI_TEXT % 72 == "EXIF에 적힌 dpi는 72입니다."
    assert n["advice"] == EXIF_DPI_DEFAULT_ADVICE
    r = api.scale(pid, method="dpi", **{"from": "exif"})
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert body["scale"]["from"] == "exif" and body["scale"]["mm_per_px"] == pytest.approx(25.4 / 72, rel=1e-12)
    (w,) = [w for w in body["warnings"] if w["code"] == "dpi_default"]
    assert w["kind"] == "주의" and w["message"] == DPI_DEFAULT_TEXT % 72 == "파일의 dpi가 72입니다."
    assert w["banner"] == "파일의 dpi가 72입니다" and w["details"]["from"] == "exif"
    assert [x["code"] for x in api.info(pid)["scale_warnings"]] == ["dpi_default"]


def test_V4_05_EXIF_600dpi_후보와_파일의_96dpi(api, scene):
    p600, p96 = api.open(scene["exif600"], scene["png96"])
    (n,) = [w for w in api.info(p600)["warnings"] if w["code"] == "exif_dpi"]
    assert n["message"] == "EXIF에 적힌 dpi는 600입니다." and n["advice"] == EXIF_DPI_ADVICE
    body = api.scale(p600, method="dpi", **{"from": "exif"}).get_json()
    assert body["warnings"] == []
    # 파일(PNG pHYs)에 적힌 96 dpi 는 열 때 바로 '주의'
    (w,) = api.info(p96)["scale_warnings"]
    assert w["code"] == "dpi_default" and w["kind"] == "주의" and w["details"]["from"] == "file"
    assert w["message"] == "파일의 dpi가 96입니다."


def test_V4_06_읽기_알림은_짧은_글이고_분석_조건에는_엔진_글을_남긴다(api, scene):
    (pid,) = api.open(scene["tif16"])
    load = api.done(api.post("/api/images/%s/load" % pid))
    (engine_text,) = load["read_notes"]
    assert "16비트 값을" in engine_text and scene["tif16"] in engine_text      # 엔진 글은 전체 경로가 든 긴 글
    (n,) = [w for w in api.info(pid)["warnings"] if w["code"] == "read_note"]
    assert n["kind"] == "알림" and n["message"] == READ_NOTE_TEXTS[0][1] == "16비트 사진을 8비트로 줄여 읽었습니다."
    assert n["details"]["engine_text"] == engine_text and scene["tif16"] not in n["message"]
    api.analyze(pid, settings={"split": True})
    (r,) = [w for w in api.result(pid)["warnings"] if w["code"] == "read_note"]
    assert r["message"] == n["message"]
    out = api.done(api.post("/api/export"))
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        im = json.load(f)["images"][0]
    assert im["read_notes"] == [engine_text]
    # 글 나누기: 알파 글, 모르는 글, 둘 다 든 글
    alpha = "알파(투명도) 채널을 버리고 저장된 색 값을 그대로 썼습니다."
    notes = Session._read_note_notices([alpha, "다른 변환을 했습니다.", engine_text + " " + alpha])
    assert [x["message"] for x in notes] == [READ_NOTE_TEXTS[1][1], READ_NOTE_OTHER, READ_NOTE_TEXTS[0][1],
                                             READ_NOTE_TEXTS[1][1]]
    assert all(x["kind"] == "알림" and "!" not in x["message"] for x in notes)


# ---------------------------------------------------------------------------
# V4-07: 내보내기 진행 단계
# ---------------------------------------------------------------------------

def test_V4_07_내보내기_진행은_1_부터_세고_마지막은_마쳤습니다(api, scene):
    (pid,) = api.open(scene["path"])
    api.analyze(pid)
    sess = api.session
    with sess.lock:
        items = [sess._export_item(sess.images[pid])]
    steps = []
    sess._export_work(items, [], lambda step, text=None: steps.append((step, text)))
    assert steps == [(0, "내보낼 준비를 하고 있습니다"),
                     (1, "'현미 600dpi.png' 사진의 원본을 확인하고 있습니다"),
                     (2, "'개체별_결과.xlsx' 파일을 쓰고 있습니다"),
                     (3, "'개체별_결과_서식.xlsx' 파일을 쓰고 있습니다"),
                     (4, "'개체별_결과.csv' 파일을 쓰고 있습니다"),
                     (5, "'현미 600dpi.png' 사진의 QA 그림을 그리고 있습니다"),
                     (6, "'분석조건.json' 파일을 쓰고 있습니다"),
                     (6, "내보내기를 마쳤습니다")]
    # 작업 줄의 단계 수(2 × 사진 수 + 4)와 엔진의 단계 수가 같습니다
    jobs = JobQueue()
    gate = threading.Event()
    reached = threading.Event()

    def work(report):
        report(6, "내보내기를 마쳤습니다")
        reached.set()
        gate.wait(WAIT_S)

    job_id = jobs.submit("export", work, steps=2 * len(items) + 4)
    assert reached.wait(WAIT_S)
    assert jobs.get(job_id)["progress_text"].startswith("6단계 중 6단계: 내보내기를 마쳤습니다(")
    gate.set()
    jobs.close()


# ---------------------------------------------------------------------------
# V4-08: 터무니없는 dpi
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("dpi", [1e200, 1e-200, 1e308])   # 1e154 는 셀 수 있는 값이라 받습니다(물체 0개)
def test_V4_08_터무니없는_dpi_는_상태를_바꾸기_전에_bad_scale(api, scene, dpi):
    (pid,) = api.open(scene["path"])
    before = api.info(pid)
    assert_error(api.scale(pid, method="dpi", dpi=dpi), 400, "bad_scale")
    after = api.info(pid)
    assert after["scale"] == before["scale"] and after["version"] == before["version"]
    assert after["history"] == before["history"] and after["min_area"] == before["min_area"]
    # 분석한 뒤에도 작업을 넣지 않고 400 입니다
    api.analyze(pid)
    res = api.result(pid)
    assert_error(api.scale(pid, method="dpi", dpi=dpi), 400, "bad_scale")
    info = api.info(pid)
    assert info["busy"] is False and info["scale"]["mm_per_px"] == pytest.approx(MM_FILE, rel=1e-12)
    assert api.result(pid)["rows"] == res["rows"]


def test_V4_08_두_점의_실제_길이가_터무니없어도_bad_scale(api, scene):
    (pid,) = api.open(scene["path"])
    for length in (1e300, 1e-300):
        r = api.scale(pid, method="points", points=[[10, 20], [610, 20]], real_length_mm=length)
        assert_error(r, 400, "bad_scale")
    assert api.info(pid)["scale"]["mm_per_px"] == pytest.approx(MM_FILE, rel=1e-12)


# ---------------------------------------------------------------------------
# V4-11: 같은 이름 오류의 폴더별 묶음
# ---------------------------------------------------------------------------

def test_V4_11_같은_이름이면_폴더별_사진_번호를_함께_보내고_한_폴더씩_내보낼_수_있다(api, scene):
    a, b = api.open(*scene["same"])
    api.analyze(a)
    api.analyze(b)
    view = api.job(api.post("/api/export").get_json()["job_id"])
    err = view["error"]
    assert view["status"] == "error" and err["code"] == "same_name"
    assert err["folders"] == [
        {"folder": api.info(a)["folder"], "image_ids": [a], "names": ["현미.png"]},
        {"folder": api.info(b)["folder"], "image_ids": [b], "names": ["현미.png"]},
    ]
    for group in err["folders"]:
        out = api.done(api.post("/api/export", {"image_ids": group["image_ids"]}))
        assert out["n_rows"] == N_DEFAULT
    # 원본 폴더에는 아무것도 쓰지 않았습니다
    assert [os.listdir(os.path.dirname(p)) for p in scene["same"]] == [["현미.png"], ["현미.png"]]


# ---------------------------------------------------------------------------
# SEC-02: 풀리지 않는 file 주소
# ---------------------------------------------------------------------------

def test_SEC_02_풀리지_않는_file_주소_한_줄은_건너뛰고_다른_줄은_연다(api, scene):
    for text in ("file:///D:/%ff.tif", "file:///D:/%ED%98.tif"):
        out = P.clean_pasted_paths(text, flavor="windows")         # 고치기 전에는 UnicodeDecodeError
        assert len(out) == 1 and not P.is_absolute(out[0], "windows")
    # cp949 로 풀리는 주소(옛 Windows 프로그램)는 풉니다
    assert P.clean_pasted_paths("file:///D:/%C7%F6%B9%CC.tif", flavor="windows") == ["D:\\현미.tif"]
    broken = "file:///tmp/%ff.png"
    good = "file://" + urllib.parse.quote(scene["path"])
    r = api.post("/api/open", {"text": broken + "\n" + good + "\n"})
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert [a["name"] for a in body["added"]] == ["현미 600dpi.png"]
    assert [s["code"] for s in body["skipped"]] == ["not_absolute"]


# ---------------------------------------------------------------------------
# SEC-04: OpenCV 메모리 부족
# ---------------------------------------------------------------------------

class FakeCvError(Exception):
    pass


FakeCvError.__module__ = "cv2"


def test_SEC_04_메모리_부족_알아보기():
    import cv2

    real = cv2.error("OpenCV(5.1.0) Failed to allocate 63360000 bytes")
    real.code = -4
    assert is_memory_error(real)
    other = cv2.error("bad argument")
    other.code = -5
    assert not is_memory_error(other)
    fake = FakeCvError("메모리")
    fake.code = -4
    assert is_memory_error(fake) and is_memory_error(MemoryError())
    assert is_memory_error(ValueError("풀지 못했습니다: %s" % CV_NO_MEMORY_TEXT))
    try:
        try:
            raise MemoryError()
        except MemoryError as e:
            raise RuntimeError("감쌈") from e
    except RuntimeError as wrapped:
        assert is_memory_error(wrapped)
    assert not is_memory_error(KeyError("뜻밖")) and not is_memory_error(None)


def test_SEC_04_작업_줄은_OpenCV_메모리_부족을_memory_로_알린다():
    jobs = JobQueue()

    def cv_oom(report):
        e = FakeCvError("Insufficient memory")
        e.code = -4
        raise e

    def other(report):
        e = FakeCvError("bad argument")
        e.code = -5
        raise e

    first = jobs.submit("analyze", cv_oom)
    second = jobs.submit("export", other)
    end = time.monotonic() + WAIT_S
    while jobs.get(second)["status"] not in ("done", "error"):
        assert time.monotonic() < end
        time.sleep(0.01)
    err = jobs.get(first)["error"]
    assert err["code"] == "memory" and (err["message"], err["advice"]) == MEMORY_TEXT["analyze"]
    assert "Insufficient memory" in err["detail"]
    assert jobs.get(second)["error"]["code"] == "internal"
    jobs.close()


def test_SEC_04_사진을_풀다_메모리가_모자라면_읽지_못함으로_적지_않는다(api, scene, monkeypatch):
    (pid,) = api.open(scene["path"])

    def oom(path):
        raise engine.ImageReadError("영상을 풀지 못했습니다: %s (OpenCV(5.1.0) error: %s Failed to allocate)"
                                    % (path, CV_NO_MEMORY_TEXT))

    monkeypatch.setattr(engine, "read_image", oom)
    view = api.job(api.post("/api/images/%s/load" % pid).get_json()["job_id"])
    assert view["status"] == "error" and view["error"]["code"] == "memory"
    assert (view["error"]["message"], view["error"]["advice"]) == MEMORY_TEXT["load"]
    info = api.info(pid)
    assert info["status"] != "failed" and info["error"] is None
    # 깨진 파일(메모리 글이 없음)은 그대로 'unreadable' 입니다
    monkeypatch.setattr(engine, "read_image", lambda path: (_ for _ in ()).throw(
        engine.ImageReadError("영상을 풀지 못했습니다: %s" % path)))
    view = api.job(api.post("/api/images/%s/load" % pid).get_json()["job_id"])
    assert view["error"]["code"] == "unreadable" and api.info(pid)["status"] == "failed"


# ---------------------------------------------------------------------------
# SEC-09: 같은 폴더에 적용은 판 번호가 꼭 있어야 함
# ---------------------------------------------------------------------------

def test_SEC_09_같은_폴더에_적용은_판_번호가_없으면_400(api, scene):
    p1, p2 = api.open(scene["path"], scene["path2"])
    api.scale(p1, method="dpi", dpi=1200)
    for body in ({}, {"base_version": None}, {"base_version": "1"}, {"base_version": True}):
        assert_error(api.post("/api/images/%s/scale/apply-folder" % p1, body), 400, "no_version")
    assert_error(api.post("/api/images/%s/scale/apply-folder" % p1, {"base_version": 1}), 409, "version_conflict")
    assert api.info(p2)["scale"]["mm_per_px"] == pytest.approx(MM_FILE, rel=1e-12)
    out = api.post("/api/images/%s/scale/apply-folder" % p1, {"base_version": api.version(p1)}).get_json()
    assert out["applied"] == 1
    assert api.info(p2)["scale"]["mm_per_px"] == pytest.approx(25.4 / 1200, rel=1e-12)


# ---------------------------------------------------------------------------
# SEC-10·V4-01: 라벨 풀기 횟수
# ---------------------------------------------------------------------------

def test_SEC_10_다시_분석할_때_앞_라벨을_풀지_않고_압축본으로_같은지_본다(api, scene, monkeypatch):
    calls = []
    real = S.unpack_labels

    def counting(packed):
        calls.append(packed.shape)
        return real(packed)

    monkeypatch.setattr(S, "unpack_labels", counting)
    p1, p2 = api.open(scene["path"], scene["path2"])
    api.done(api.post("/api/images/%s/load" % p1))
    api.analyze(p1)
    assert api.post("/api/images/%s/edit" % p1, {"action": "exclude", "labels": [3],
                                                  "base_version": api.version(p1)}).status_code == 200
    same = api.analyze(p1)
    assert same["kept_exclusions"] is True and same["released"] == []
    split = api.analyze(p1, settings={"split": True})
    assert split["released"] == [3] and split["kept_exclusions"] is False
    # 지금 보는 사진이 아닐 때(p2 를 불러온 뒤)도 같습니다
    api.done(api.post("/api/images/%s/load" % p2))
    assert api.post("/api/images/%s/edit" % p1, {"action": "exclude", "labels": [7],
                                                  "base_version": api.version(p1)}).status_code == 200
    again = api.analyze(p1)
    assert again["kept_exclusions"] is True
    assert calls == []
    # 내보내기는 사진마다 한 번만 풉니다(V4-01)
    api.analyze(p2)
    out = api.done(api.post("/api/export"))
    assert out["n_rows"] == N_SPLIT - 1 + N_DEFAULT
    assert calls == [(1100, 1600), (1100, 1600)]


def test_SEC_10_압축본이_같은_것은_라벨이_같은_것과_같다():
    rng = np.random.default_rng(20261209)
    labels = rng.integers(0, 50, size=(300, 401)).astype(np.int32)
    assert pack_labels(labels) == pack_labels(labels.copy())
    changed = labels.copy()
    changed[150, 200] = (changed[150, 200] + 1) % 50
    assert pack_labels(changed) != pack_labels(labels)
    assert pack_labels(labels[:, :400]) != pack_labels(labels[:, 1:])


# ---------------------------------------------------------------------------
# SEC-11: GET 의 Sec-Fetch-Site
# ---------------------------------------------------------------------------

def test_SEC_11_다른_사이트에서_온_GET_은_403(api, scene):
    (pid,) = api.open(scene["path"])
    for url in ("/api/state", "/api/images/%s" % pid):
        for site in ("cross-site", "same-site", "CROSS-SITE"):
            assert_error(api.get(url, headers={"Sec-Fetch-Site": site}), 403, "bad_origin")
        for site in ("same-origin", "none", "Same-Origin"):
            assert api.get(url, headers={"Sec-Fetch-Site": site}).status_code == 200
        assert api.get(url).status_code == 200
    # 첫 화면과 ping 은 다른 곳에서 열어도 됩니다(주소 칸·실행.bat 확인)
    assert api.get("/", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 200
    assert api.get("/api/ping", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 200


# ---------------------------------------------------------------------------
# V-TQ-04: 화면 서버로 내보낸 결과의 값
# ---------------------------------------------------------------------------

def test_V_TQ_04_화면_서버로_내보낸_json_과_CSV_가_원본과_엔진_값과_같다(api, scene):
    state = api.get("/api/state").get_json()["recipe"]
    (pid,) = api.open(scene["path"])
    api.analyze(pid, settings={"split": True})
    assert api.post("/api/images/%s/edit" % pid, {"action": "exclude", "labels": [5, 12],
                                                   "base_version": api.version(pid)}).status_code == 200
    out = api.done(api.post("/api/export"))
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        cond = json.load(f)
    (im,) = cond["images"]
    assert im["sha256"] == sha256(scene["path"])
    assert im["scale"]["raw"] == [PPM, PPM] and im["scale"]["raw_unit"] == "px/m"
    assert im["scale"]["mm_per_px"] == MM_FILE
    assert im["user_excluded"] == [5, 12]
    res = analyze_image(read_image(scene["path"]), auto={"method": state["default_method"]}, mm_per_px=MM_FILE,
                        recipe=state["engine_recipe"], settings={"split": True})
    sg = {x["label"]: x for x in res["sg_rows"]}                      # SG 3단계: 맨 끝 여섯 열
    want = [[r[s[0]] / r[s[1]] if isinstance(s, tuple) else r[s] for s in SOURCE]
            + [sg[r["Label"]][k] for k in SG_SOURCE]
            for r in res["rows"] if r["Label"] not in (5, 12)]
    with open(os.path.join(out["folder"], "개체별_결과.csv"), encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))[1:]
    assert len(rows) == len(want) == N_SPLIT - 2
    for got, exp in zip(rows, want):
        assert got[0] == "현미 600dpi.png" and int(got[1]) == exp[0]
        assert [float(v) for v in got[2:]] == exp[1:]


# ---------------------------------------------------------------------------
# SEC-01·SEC-08: 포트 고르기
# ---------------------------------------------------------------------------

class FakeSock:
    def __init__(self, port, log):
        self.port = port
        self.log = log

    def close(self):
        self.log.append(("close", self.port))


def fake_binder(busy, log):
    def bind(port):
        log.append(("bind", port))
        if port in busy:
            raise OSError("쓰는 포트")
        return FakeSock(port, log)
    return bind


def test_SEC_01_앞_포트가_비어도_뒤_포트의_이_프로그램을_찾는다():
    log = []
    asked = []
    found = launcher.find_port(8765, tries=5, bind=fake_binder({8767}, log),
                               is_ours=lambda p: asked.append(p) or p == 8767)
    assert found == ("running", 8767, None)
    assert asked == [8767]
    # 쥐고 있던 8765 와 바로 닫은 8766 은 모두 닫았습니다
    assert log == [("bind", 8765), ("bind", 8766), ("close", 8766), ("bind", 8767), ("close", 8765)]
    # 이 프로그램이 없으면 처음 빈 포트를 쥐고, 남의 포트에만 묻습니다
    log, asked = [], []
    kind, port, sock = launcher.find_port(8765, tries=4, bind=fake_binder({8765, 8767}, log),
                                          is_ours=lambda p: asked.append(p) or False)
    assert (kind, port, sock.port) == ("free", 8766, 8766) and asked == [8765, 8767]
    assert ("close", 8766) not in log and ("close", 8768) in log
    assert launcher.find_port(8765, tries=3, bind=fake_binder({8765, 8766, 8767}, []),
                              is_ours=lambda p: False) == ("none", None, None)


def test_SEC_08_65535_를_넘는_포트는_보지_않는다():
    log = []
    kind, port, sock = launcher.find_port(65533, tries=20, bind=fake_binder(set(), log), is_ours=lambda p: False)
    assert (kind, port) == ("free", 65533)
    assert [x[1] for x in log if x[0] == "bind"] == [65533, 65534, 65535]
    log = []
    assert launcher.find_port(70000, bind=fake_binder(set(), log), is_ours=lambda p: False) == ("none", None, None)
    assert log == []

    def overflow(port):
        raise OverflowError("port must be 0-65535.")

    assert launcher.find_port(65535, tries=1, bind=overflow, is_ours=lambda p: False) == ("none", None, None)


class PingStub(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"app": "plantimg", "version": "시험", "run_id": "가짜"}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def free_port_below_stub():
    """빈 포트 a 와, a+1 에서 /api/ping 에 plantimg 라고 답하는 서버를 찾습니다."""
    for _ in range(50):
        stub = http.server.ThreadingHTTPServer(("127.0.0.1", 0), PingStub)
        a = stub.server_address[1] - 1
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind(("127.0.0.1", a))
        except OSError:
            stub.server_close()
            continue
        finally:
            probe.close()
        return a, stub
    pytest.skip("붙어 있는 빈 포트 두 개를 찾지 못했습니다")


def test_SEC_01_실행하면_뒤_포트의_이_프로그램_주소를_알리고_끝_코드_0(tmp_path, capsys):
    a, stub = free_port_below_stub()
    t = threading.Thread(target=stub.serve_forever, daemon=True)
    t.start()
    try:
        code = launcher.main(["--port", str(a), "--no-browser", "--results", str(tmp_path / "결과")])
    finally:
        stub.shutdown()
        stub.server_close()
    out = capsys.readouterr().out
    assert code == 0
    assert launcher.TEXT_ALREADY in out and "PLANTIMG_URL http://127.0.0.1:%d/" % (a + 1) in out
    assert launcher.TEXT_STARTED not in out
    assert not (tmp_path / "결과").exists()


# ---------------------------------------------------------------------------
# SEC-05~SEC-08: 설치 명령, 불러오기 실패, 인자 오류, 끌어다 놓은 파일
# ---------------------------------------------------------------------------

def test_SEC_05_SEC_07_불러오지_못하는_꾸러미는_다시_설치_명령과_끝_코드_2(capsys):
    def import_module(name):
        if name == "cv2":
            raise ImportError("DLL load failed while importing cv2: 지정된 모듈을 찾을 수 없습니다.\n둘째 줄")
        return object()

    assert launcher.main(["--no-browser"], import_module=import_module) == 2
    out = capsys.readouterr().out
    assert launcher.TEXT_BROKEN % "opencv-python-headless" in out
    assert launcher.TEXT_BROKEN_ADVICE in out
    # 고친 까닭(재확인 R-03): 꾸러미 이름만 적어 --force-reinstall 하면 판 고정 없이 최신 판(3.13 에서 numpy 2.5 등)이
    # 들어옵니다. requirements.txt 의 고정 판으로 다시 설치하게 하고, 꾸러미 이름은 명령에 적지 않습니다.
    assert '"%s" -m pip install --force-reinstall -r "%s"' % (sys.executable, os.path.join(ROOT, "requirements.txt")) \
        in out
    assert "--force-reinstall opencv-python-headless" not in out
    assert "(ImportError: DLL load failed while importing cv2: 지정된 모듈을 찾을 수 없습니다.)" in out
    assert "둘째 줄" not in out and "PLANTIMG_URL" not in out and "!" not in out
    assert launcher.install_command(executable="C:\\파이썬\\python.exe") == \
        '    "C:\\파이썬\\python.exe" -m pip install -r "%s"' % os.path.join(ROOT, "requirements.txt")
    assert launcher.broken_packages(import_module=lambda name: object()) == []


@pytest.mark.parametrize("argv, detail", [
    (["--port", "70000"], launcher.TEXT_BAD_PORT % "70000"),
    (["--port", "-1"], launcher.TEXT_BAD_PORT % "-1"),
    (["--port", "abc"], launcher.TEXT_BAD_PORT % "abc"),
    (["--모름"], None),
])
def test_SEC_06_SEC_08_인자를_읽지_못하면_한국어와_끝_코드_3(capsys, argv, detail):
    assert launcher.main(argv + ["--no-browser"]) == 3
    cap = capsys.readouterr()
    assert launcher.TEXT_BAD_ARGS in cap.out and launcher.TEXT_BAD_ARGS_ADVICE in cap.out
    if detail is not None:
        assert detail in cap.out
    assert "usage" not in cap.out + cap.err and "error:" not in cap.out + cap.err
    assert "PLANTIMG_URL" not in cap.out and "!" not in cap.out


def test_SEC_06_끌어다_놓은_파일은_열지_않는다고_알리고_띄운다(tmp_path, capsys):
    ready = threading.Event()
    box = {}

    def on_ready(server):
        box["server"] = server
        ready.set()

    def target():
        box["code"] = launcher.main(["--port", "0", "--no-browser", "--results", str(tmp_path),
                                     "C:\\사진\\현미 1.png", "C:\\사진\\현미 2.png"], ready=on_ready)

    t = threading.Thread(target=target, daemon=True)
    t.start()
    assert ready.wait(WAIT_S)
    box["server"].shutdown()
    t.join(WAIT_S)
    assert box["code"] == 0
    out = capsys.readouterr().out
    assert launcher.TEXT_DROPPED in out and launcher.TEXT_DROPPED_ADVICE in out
    assert out.index(launcher.TEXT_DROPPED) < out.index("PLANTIMG_URL")
    assert launcher.TEXT_STOPPED in out


# ---------------------------------------------------------------------------
# Q-03(SG 재수정, 2026-12-10)과 SG 화면 단계: 까락·지경 제거 두 설정은 화면 API 가 함께 받습니다
# ---------------------------------------------------------------------------
# Q-03 의 지적은 화면 서버가 두 키를 서로 다르게 다룬 것이었습니다(thin_iterations 는 받고, thin_kernel 은 엉뚱한 글로
# 거절). SG 재수정은 '화면 단계 전까지' 두 키를 함께 거절하게 했고, 같은 날 SG 화면 단계 A 가 두 키를 화면 설정으로
# 넣었습니다(값의 규칙은 tests/unit/test_app_sg_api.py). 두 갈래를 합치며(2026-12-10) 화면 단계의 규칙을 남겼으므로,
# 거절을 보던 시험을 '두 키를 같은 규칙으로 함께 받는다'를 보는 시험으로 바꿨습니다(매개변수 여섯 개는 그대로).

# 엔진 SETTING_KEYS 와 같은 일곱 이름. 이 시험 안에 따로 적었습니다.
SCREEN_KEYS = ["split", "fill", "exclude_edges", "min_area_px", "min_area_mm2", "thin_iterations", "thin_kernel"]


@pytest.mark.parametrize("settings", [
    {"thin_iterations": 4},
    {"thin_iterations": 0},
    {"thin_kernel": "rect"},
    {"thin_kernel": "disk"},
    {"thin_iterations": 4, "thin_kernel": "rect"},
    {"split": True, "thin_kernel": "disk"},
])
def test_Q_03_까락_지경_제거_두_키는_화면_API_가_함께_받는다(api, scene, settings):
    state = api.get("/api/state").get_json()
    assert state["recipe"]["setting_keys"] == SCREEN_KEYS
    assert not hasattr(S, "SCREEN_SETTING_KEYS") and not hasattr(S, "THIN_SETTING_KEYS")   # 거절 목록은 남지 않았습니다
    (pid,) = api.open(scene["path"])
    api.analyze(pid, settings=settings)                 # 400 이면 여기서 실패합니다
    got = api.result(pid)["settings"]
    assert got["given"] == settings
    for key, value in settings.items():
        assert got["resolved"][key] == value
    # 보내지 않은 쪽은 엔진 기본값입니다(세기 0, 원형)
    if "thin_iterations" not in settings:
        assert got["resolved"]["thin_iterations"] == 0
    if "thin_kernel" not in settings:
        assert got["resolved"]["thin_kernel"] == "disk"


def test_Q_03_레시피_파일의_까락_설정은_화면_분석에도_쓰인다(tmp_path, scene):
    """레시피의 settings 에 적은 까락·지경 제거는 엔진이 그대로 쓰고, 화면에서 보낸 설정은 그 위에 덮어씁니다."""
    from plantimg.recipes import load_recipe

    recipe = load_recipe()
    recipe["settings"] = {"thin_iterations": 2, "thin_kernel": "rect"}
    session = Session(recipe=recipe, results_dir=str(tmp_path / "결과 (시험)"),
                      app_info={"program": "plantimg", "version": "시험"}, memory_probe=lambda: None)
    client = Api(create_app(token=TOKEN, cookie=COOKIE, port=PORT, session=session, dialog_platform="linux",
                            run_id="시험"))
    try:
        assert client.get("/api/state").get_json()["recipe"]["setting_keys"] == SCREEN_KEYS
        (pid,) = client.open(scene["path"])
        client.analyze(pid)
        res = client.result(pid)
        assert res["settings"]["given"] == {"thin_iterations": 2, "thin_kernel": "rect"}
        assert res["settings"]["resolved"]["thin_iterations"] == 2
        assert res["settings"]["resolved"]["thin_kernel"] == "rect"
        # reset_settings 도 레시피 설정(까락 포함)에서 시작합니다
        client.analyze(pid, reset_settings=True, settings={"split": True})
        assert client.result(pid)["settings"]["given"] == {"thin_iterations": 2, "thin_kernel": "rect", "split": True}
    finally:
        client.session.close()


# ---------------------------------------------------------------------------
# SEAM-T1(합치기 검증 재수정, 2026-12-10): 레시피 파일에 까락·지경 제거 설정이 있어도 화면에서 보낸 값이 이깁니다
# ---------------------------------------------------------------------------
# 바로 위 시험은 화면에서 {"split": True} 만 보냅니다. 레시피 파일의 thin_iterations·thin_kernel 을 화면에서 보낸 값이
# 덮어쓰는지는 어느 시험도 보지 않아, '레시피 파일 값이 화면 값을 이기게' 바꾼 변종이 전체 시험을 모두 통과했습니다.
# 여기서는 설정 기록(given·resolved)과 함께, 결과가 정말 그 값으로 잰 것인지(지우는 폭, 지운 픽셀 수, 통째로 지워진 조각 수,
# 물체마다의 면적)를 봅니다. 기대값은 이 시험 안에서 같은 사진을 analyze_image 로 다시 잰 값입니다(화면 서버를 거치지 않음).

THIN_FILE = {"thin_iterations": 2, "thin_kernel": "rect"}       # 레시피 파일에 적은 값(엔진 기본값 0·'disk' 와 다르게)


def _engine_thin(scene, iterations, kernel):
    """엔진으로 다시 잰 값: {'removed_px', 'removed_pieces', 'areas'(번호 순 Area)}. 레시피 '종자', 임계값 Otsu, 600 dpi."""
    out = analyze_image(read_image(scene["path"]), auto={"method": "otsu"}, mm_per_px=MM_FILE, recipe="종자",
                        settings={"thin_iterations": iterations, "thin_kernel": kernel})
    return {"removed_px": out["counts"]["thin_removed_px"], "removed_pieces": out["counts"]["thin_removed_pieces"],
            "areas": [r["Area"] for r in out["rows"]]}


def _assert_thin_result(client, pid, scene, iterations, kernel):
    """화면 API 의 결과가 그 세기·모양으로 잰 것인지 봅니다. 돌려주는 값: 엔진으로 다시 잰 값(다른 설정과 견줄 때 씀)."""
    want = _engine_thin(scene, iterations, kernel)
    res = client.result(pid)
    assert res["settings"]["given"] == {"thin_iterations": iterations, "thin_kernel": kernel}
    assert res["settings"]["resolved"]["thin_iterations"] == iterations
    assert res["settings"]["resolved"]["thin_kernel"] == kernel
    thin = res["thin"]
    assert (thin["iterations"], thin["kernel"]) == (iterations, kernel)
    assert thin["removed_width_px"] == (2 * iterations + 1 if iterations else None)
    assert (thin["removed_px"], thin["removed_pieces"]) == (want["removed_px"], want["removed_pieces"])
    assert res["counts"]["thin_removed_px"] == want["removed_px"]
    assert [r["values"]["Area"] for r in res["rows"]] == want["areas"]
    return want


def test_SEAM_T1_레시피_파일의_까락_설정_위에_화면에서_보낸_까락_설정을_덮어쓴다(tmp_path, scene):
    from plantimg.recipes import load_recipe

    recipe = load_recipe()
    recipe["settings"] = dict(THIN_FILE)
    session = Session(recipe=recipe, results_dir=str(tmp_path / "결과 (시험)"),
                      app_info={"program": "plantimg", "version": "시험"}, memory_probe=lambda: None)
    client = Api(create_app(token=TOKEN, cookie=COOKIE, port=PORT, session=session, dialog_platform="linux",
                            run_id="시험"))
    try:
        (pid,) = client.open(scene["path"])
        # 0) 아무것도 보내지 않으면 레시피 파일의 값(세기 2, 정사각형)으로 잽니다
        client.analyze(pid)
        file_2_rect = _assert_thin_result(client, pid, scene, 2, "rect")
        assert file_2_rect["removed_px"] > 0                                  # 이 장면에서 실제로 지워지는 것이 있습니다
        # 1) 화면에서 세기만 보내면 세기는 보낸 값, 모양은 레시피 파일 값 그대로입니다
        client.analyze(pid, settings={"thin_iterations": 5})
        sent_5_rect = _assert_thin_result(client, pid, scene, 5, "rect")
        assert sent_5_rect["removed_px"] > file_2_rect["removed_px"]          # 세기를 올리면 더 지웁니다
        assert sent_5_rect["areas"] != file_2_rect["areas"]
        # 2) 화면에서 모양만 보내면 모양은 보낸 값, 세기는 앞에서 보낸 값 그대로입니다
        client.analyze(pid, settings={"thin_kernel": "disk"})
        sent_5_disk = _assert_thin_result(client, pid, scene, 5, "disk")
        assert sent_5_disk["removed_px"] != sent_5_rect["removed_px"]
        assert sent_5_disk["areas"] != sent_5_rect["areas"]
        # 3) reset_settings 는 레시피 파일 값에서 시작하고, 함께 보낸 값이 그 위에 덮어씁니다(세기 0 = 끔)
        client.analyze(pid, reset_settings=True, settings={"thin_iterations": 0})
        off = _assert_thin_result(client, pid, scene, 0, "rect")
        assert (off["removed_px"], off["removed_pieces"]) == (0, 0)
        assert off["areas"] != file_2_rect["areas"]
        # 4) reset_settings 와 함께 모양만 보내면 세기는 레시피 파일 값(2), 모양은 보낸 값입니다
        client.analyze(pid, reset_settings=True, settings={"thin_kernel": "disk"})
        reset_2_disk = _assert_thin_result(client, pid, scene, 2, "disk")
        assert reset_2_disk["removed_px"] != file_2_rect["removed_px"]
        assert reset_2_disk["areas"] != file_2_rect["areas"]
        # 5) reset_settings 만 보내면 레시피 파일 값으로 돌아옵니다
        client.analyze(pid, reset_settings=True)
        assert _assert_thin_result(client, pid, scene, 2, "rect") == file_2_rect
    finally:
        client.session.close()
