"""다시 확인 지적 R-01~R-06 과 깊게 겹친 JSON 본문의 수정(2026-12-09)을 확인합니다.

지적 번호와 시험
- P4-13(R-02) 결과 폴더와 사진 폴더의 사이를 plantimg.export.source_out_relation 한 함수로 봅니다. 열기(paths)와
              내보내기(export)가 그 함수를 함께 씁니다. 막는 경우: 결과 폴더가 사진 폴더와 같음, 바로 아래에 있음,
              사진이 결과 폴더 안에 있음(이것은 열 때만). 결과 폴더가 두 단계 이상 아래이면 막지 않습니다.
              다만 가는 길의 폴더가 아직 없어 결과 폴더를 만들면 사진 폴더 바로 아래에 새 폴더가 생기는 경우는 막습니다
              (원본 폴더에는 아무것도 쓰지 않는다는 약속. 기본 배치에서는 생기지 않음).
- R-01  'holds_results'·'out_in_source' 의 글이 실제 상황과 맞고, 권고대로 하면(새 폴더에 넣고 그 폴더를 엶) 열립니다.
- R-03  꾸러미를 불러오지 못할 때의 다시 설치 명령은 requirements.txt 의 고정 판으로 다시 설치합니다.
- R-04  dpi 는 1~100000, mm/px 는 0.000254~25.4 안이어야 합니다. 밖이면 상태를 바꾸기 전에 400 'bad_scale' 이고
        글은 '무엇 + 할 일'입니다. 파일에 적힌 dpi 가 범위 밖이면 축척 없음으로 두고 '주의'를 냅니다(500 이 아님).
- R-05  분석이 끝나면 풀린 라벨(int32)을 메모리에 두지 않습니다.
- R-06  인자 오류의 자세한 글 가운데 흔한 것은 한국어입니다.
- 깊은 JSON  아주 깊게 겹친 JSON 본문은 500 'internal' 이 아니라 400 'bad_request' 입니다.
- 도움말  실행_도움말.txt 의 설치 명령 순서(py -3 → python)가 실행.bat 이 파이썬을 고르는 순서와 같습니다.

장면: 합성 현미 스캔(tools/phase3_qa.make_seed_scan)의 왼쪽 위 600 × 400 조각. PNG 에 600 dpi 를 적습니다.
실제 사진(samples/)이 아닙니다.

기대값의 출처
- 글: plantimg.app.paths·session·__main__, plantimg.export 의 글 상수와, 이 시험 안에 따로 적은 글(바뀐 글이 뜻한
  대로인지 한 번은 글자 그대로 봅니다).
- 범위: dpi 1~100000 은 지적 R-04 의 권고 값. mm/px = 25.4 ÷ dpi 는 이 시험 안에서 계산합니다.
"""

import gc
import hashlib
import importlib.util
import ntpath
import os
import posixpath
import re
import shutil
import struct
import sys
import time
import weakref

import numpy as np
import pytest

import plantimg.export as export
from plantimg.api import analyze_image, read_image, write_image
from plantimg.app import __main__ as launcher
from plantimg.app import paths as P
from plantimg.app import session as S
from plantimg.app.server import TOKEN_HEADER, create_app
from plantimg.app.session import Session
from plantimg.export import ExportError, export_results, source_out_relation

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PORT = 8765
BASE = "http://127.0.0.1:%d" % PORT
TOKEN = "시험-토큰-아님-다시확인".encode("utf-8").hex()
COOKIE = "cookie-for-recheck-fixes-0123456789"
WAIT_S = 120.0
PPM_600 = 23622                      # 600 dpi 를 PNG pHYs(px/m)로 적은 값
MM_600 = 1000.0 / PPM_600


def load_tool():
    spec = importlib.util.spec_from_file_location("phase3_qa_for_app_recheck",
                                                  os.path.join(ROOT, "tools", "phase3_qa.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def put_phys(tool, path, ppm):
    """PNG 의 IHDR 바로 뒤에 pHYs(px/m) 조각을 넣습니다(시험 자료 만들기)."""
    with open(path, "rb") as f:
        data = f.read()
    end = 8 + 8 + 13 + 4
    with open(path, "wb") as f:
        f.write(data[:end] + tool._png_chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1)) + data[end:])


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    tool = load_tool()
    base = str(tmp_path_factory.mktemp("다시 확인 화면"))
    src = os.path.join(base, "시범 사진 (합성)")
    os.makedirs(src)
    full, _ = tool.make_seed_scan()
    small = np.ascontiguousarray(full[:400, :600])
    path = os.path.join(src, "현미 조각 600dpi.png")
    write_image(path, small)
    tool._add_png_dpi(path, 600)
    result = analyze_image(read_image(path), auto=True, mm_per_px=MM_600)
    assert len(result["rows"]) >= 1
    return {"tool": tool, "base": base, "src": src, "path": path, "small": small, "result": result,
            "sha256": sha256(path)}


def copy_photo(scene, folder, name="현미.png"):
    os.makedirs(str(folder), exist_ok=True)
    target = os.path.join(str(folder), name)
    shutil.copyfile(scene["path"], target)
    return target


def export_entry(scene, path):
    return {"path": path, "sha256": scene["sha256"], "result": scene["result"], "user_excluded": [],
            "scale": {"mm_per_px": MM_600, "method": "dpi"}, "read_notes": [],
            "analyzed_at": "2026-12-09T15:00:00+09:00", "size_bytes": os.path.getsize(path)}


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

    def raw(self, url, text, method="POST"):
        return self.c.open(url, method=method, base_url=BASE, data=text, content_type="application/json",
                           headers={TOKEN_HEADER: TOKEN, "Origin": BASE})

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

    def load(self, image_id):
        return self.done(self.post("/api/images/%s/load" % image_id))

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


def make_app(results):
    session = Session(results_dir=str(results), app_info={"program": "plantimg", "version": "시험"},
                      memory_probe=lambda: None)
    return create_app(token=TOKEN, cookie=COOKIE, port=PORT, session=session, dialog_platform="linux", run_id="시험")


@pytest.fixture
def api(tmp_path):
    client = Api(make_app(tmp_path / "결과 (시험)"))
    yield client
    client.session.close()


def assert_sentences(message, advice):
    """화면 글 규칙(DESIGN 7장): 존댓말 마침, 느낌표 없음."""
    assert message.endswith("다.") and "!" not in message, message
    assert advice.endswith("오.") and "!" not in advice, advice


def assert_error(resp, status, code):
    assert resp.status_code == status, (resp.status_code, resp.get_data(as_text=True))
    err = resp.get_json()["error"]
    assert err["code"] == code, err
    assert err["message"].strip() and isinstance(err["advice"], str)
    assert "!" not in err["message"] + err["advice"]
    return resp.get_json()


# ---------------------------------------------------------------------------
# P4-13(R-02): 결과 폴더와 사진 폴더의 사이를 보는 한 함수
# ---------------------------------------------------------------------------

def test_P4_13_사이_판정_실제_폴더(tmp_path):
    photos = tmp_path / "사진 (원본)"
    photos.mkdir()
    rel = source_out_relation
    assert rel(str(photos), str(photos)) == "same"
    assert rel(str(photos) + os.sep, str(photos)) == "same"                       # 끝의 구분자는 상관없음
    assert rel(str(photos), str(photos / "results")) == "out_under_source"        # 결과 폴더가 아직 없어도
    (photos / "results").mkdir()
    assert rel(str(photos), str(photos / "results") + os.sep) == "out_under_source"
    assert rel(str(photos / "results"), str(photos / "results")) == "same"
    assert rel(str(photos / "results" / "20261209_종자_형태" / "QA"), str(photos / "results")) == "source_in_out"
    # 두 단계 이상 아래: 가는 길의 폴더가 아직 없으면 사진 폴더 바로 아래에 새 폴더가 생기므로 막고, 있으면 막지 않습니다
    assert rel(str(photos), str(photos / "plantimg" / "results")) == "out_made_in_source"
    (photos / "plantimg").mkdir()
    assert rel(str(photos), str(photos / "plantimg" / "results")) is None
    assert rel(str(photos), str(photos / "plantimg" / "다음" / "results")) is None  # 새 폴더는 plantimg 아래에 생김
    assert rel(str(tmp_path), str(photos / "plantimg" / "results")) is None        # 세 단계 위의 사진 폴더
    assert rel(str(photos), str(tmp_path / "다른 곳" / "results")) is None          # 서로 상관없는 폴더
    assert rel(str(photos / "plantimg"), str(photos / "results")) is None          # 이웃 폴더
    # 읽을 수 없는 경로(널 문자)는 막지 않습니다(예전 paths.is_inside 와 같음)
    assert rel("사진\0", str(photos)) is None


def test_P4_13_사이_판정은_링크를_따라간_실제_경로로_본다(tmp_path):
    photos = tmp_path / "사진 (원본)"
    photos.mkdir()
    link = tmp_path / "바로 가기"
    try:
        os.symlink(str(photos), str(link), target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("이 환경에서는 링크를 만들 수 없습니다")
    assert source_out_relation(str(link), str(photos / "results")) == "out_under_source"
    assert source_out_relation(str(photos), str(link)) == "same"
    assert P.results_skip_code(str(link), str(photos / "results")) == "holds_results"


@pytest.mark.parametrize("source, out_root, expected", [
    # 프로그램을 바탕 화면에 풀고 사진도 바탕 화면에 둔 배치: 막지 않습니다(결정 P4-13)
    ("D:\\바탕 화면", "D:\\바탕 화면\\plantimg\\results", None),
    ("D:\\", "D:\\plantimg\\results", None),
    ("\\\\서버\\공유", "\\\\서버\\공유\\plantimg\\results", None),
    # 사진을 프로그램 폴더(실행.bat 옆)에 둠: 결과 폴더가 바로 아래
    ("D:\\바탕 화면\\plantimg", "D:\\바탕 화면\\plantimg\\results", "out_under_source"),
    ("D:\\Plantimg", "d:/plantimg/RESULTS/", "out_under_source"),          # 대소문자, '/', 끝의 구분자
    ("D:\\사진\\..\\plantimg", "D:\\plantimg\\.\\results", "out_under_source"),
    ("D:\\", "D:\\results", "out_under_source"),                           # 드라이브 뿌리
    ("\\\\서버\\공유\\사진", "\\\\서버\\공유\\사진\\results", "out_under_source"),
    ("D:\\plantimg\\results", "D:\\PLANTIMG\\results\\", "same"),
    ("D:\\plantimg\\results\\20261209_종자\\QA", "D:\\plantimg\\results", "source_in_out"),
    ("C:\\사진", "D:\\plantimg\\results", None),                           # 다른 드라이브
    ("D:\\사진", "D:\\사진2\\results", None),                              # 이름 앞부분만 같은 이웃 폴더
])
def test_P4_13_사이_판정_Windows_경로_규칙(source, out_root, expected):
    """ntpath 를 주면 Linux 에서도 Windows 경로를 글자로만 비교합니다(파일 시스템을 보지 않음)."""
    assert source_out_relation(source, out_root, pathmod=ntpath) == expected


def test_P4_13_사이_판정_posix_는_대소문자를_가리고_exists_를_넣어_볼_수_있다():
    assert source_out_relation("/data/Photos", "/data/photos/results", pathmod=posixpath) is None
    assert source_out_relation("/data/photos", "/data/photos/results/", pathmod=posixpath) == "out_under_source"
    # pathmod 만 주면 '새 폴더가 생김'은 보지 않고, exists 를 주면 봅니다
    args = ("D:\\사진", "D:\\사진\\a\\b")
    assert source_out_relation(*args, pathmod=ntpath) is None
    assert source_out_relation(*args, pathmod=ntpath, exists=lambda p: p in ("d:\\", "d:\\사진")) == "out_made_in_source"
    assert source_out_relation(*args, pathmod=ntpath, exists=lambda p: p in ("d:\\", "d:\\사진", "d:\\사진\\a")) is None
    assert source_out_relation(*args, pathmod=ntpath, exists=lambda p: False) is None      # 없는 드라이브


def test_P4_13_열기와_내보내기는_같은_함수로_판정한다(tmp_path, scene, monkeypatch):
    calls = []
    real = export.source_out_relation

    def spy(source_folder, out_root, *args, **kwargs):
        calls.append((os.path.abspath(source_folder), os.path.abspath(out_root)))
        return real(source_folder, out_root, *args, **kwargs)

    monkeypatch.setattr(export, "source_out_relation", spy)
    prog = tmp_path / "프로그램 폴더"
    results = prog / "results"
    photo = copy_photo(scene, prog)
    # 열기: 파일 하나, 폴더 하나
    found = P.collect_images([photo], results_dir=str(results))
    assert [s["code"] for s in found["skipped"]] == ["holds_results"] and found["images"] == []
    assert calls == [(str(prog), str(results))]
    images, skipped = P.list_folder_images(str(prog), results_dir=str(results))
    assert images == [] and [s["code"] for s in skipped] == ["holds_results"]
    assert calls == [(str(prog), str(results))] * 2
    # 내보내기: 같은 함수가 같은 인자로 불리고 같은 까닭으로 막습니다
    with pytest.raises(ExportError) as e:
        export_results([export_entry(scene, photo)], str(results))
    assert e.value.code == "out_in_source" and calls == [(str(prog), str(results))] * 3
    assert not results.exists()


def test_P4_13_열_때의_까닭_코드(tmp_path, scene):
    prog = tmp_path / "바탕 화면" / "plantimg"
    results = prog / "results"
    in_prog = copy_photo(scene, prog)
    on_desk = copy_photo(scene, tmp_path / "바탕 화면", "현미2.png")
    above = copy_photo(scene, tmp_path, "현미3.png")
    in_sub = copy_photo(scene, tmp_path / "바탕 화면" / "사진", "현미4.png")
    in_results = copy_photo(scene, results / "20261209_종자_형태" / "QA", "현미_QA.png")
    at_results = copy_photo(scene, results, "결과 폴더에 둔 사진.png")
    code = {p: None for p in (in_prog, on_desk, above, in_sub, in_results, at_results)}
    found = P.collect_images(list(code), results_dir=str(results))
    for s in found["skipped"]:
        code[s["path"]] = s["code"]
    assert code == {in_prog: "holds_results", on_desk: None, above: None, in_sub: None,
                    in_results: "in_results", at_results: "in_results"}
    assert [e["path"] for e in found["images"]] == [on_desk, above, in_sub]
    # 폴더로 열어도 같습니다
    for folder, expected in ((prog, "holds_results"), (results, "in_results"),
                             (results / "20261209_종자_형태" / "QA", "in_results")):
        images, skipped = P.list_folder_images(str(folder), results_dir=str(results))
        assert images == [] and [s["code"] for s in skipped] == [expected], folder
    images, skipped = P.list_folder_images(str(tmp_path / "바탕 화면"), results_dir=str(results))
    assert images == [on_desk] and "holds_results" not in [s["code"] for s in skipped]
    # results_dir=None 이면 보지 않습니다
    assert P.results_skip_code(str(prog), None) is None
    assert [e["path"] for e in P.collect_images([in_prog], results_dir=None)["images"]] == [in_prog]


def test_P4_13_결과_폴더_안의_그림을_가리키는_링크_파일은_열지_않는다(tmp_path, scene):
    results = tmp_path / "프로그램" / "results"
    target = copy_photo(scene, results / "20261209_종자_형태" / "QA", "현미_QA.png")
    photos = tmp_path / "사진"
    photos.mkdir()
    link = photos / "링크.png"
    try:
        os.symlink(target, str(link))
    except (OSError, NotImplementedError):
        pytest.skip("이 환경에서는 링크를 만들 수 없습니다")
    found = P.collect_images([str(link)], results_dir=str(results))
    assert found["images"] == [] and [s["code"] for s in found["skipped"]] == ["in_results"]


def test_P4_13_내보내기는_두_단계_이상_아래의_결과_폴더를_막지_않는다(tmp_path, scene):
    desk = tmp_path / "바탕 화면"
    prog = desk / "plantimg"
    prog.mkdir(parents=True)
    photo = copy_photo(scene, desk)
    before = sorted(os.listdir(str(desk)))
    out = export_results([export_entry(scene, photo)], str(prog / "results"))
    assert os.path.isdir(out["folder"]) and os.path.dirname(out["folder"]) == str(prog / "results")
    assert sorted(os.listdir(str(desk))) == before == ["plantimg", "현미.png"]       # 사진 폴더 자체에는 아무것도 생기지 않음
    assert sha256(photo) == scene["sha256"]


def test_P4_13_내보내기가_막는_세_가지와_글(tmp_path, scene):
    photos = tmp_path / "사진 (원본)"
    photo = copy_photo(scene, photos)
    before = sorted(os.listdir(str(photos)))
    cases = [(str(photos), "same", "결과 폴더가 원본 사진 폴더와 같아 내보내지 않았습니다."),
             (str(photos / "results"), "out_under_source", "결과 폴더가 원본 사진 폴더 바로 아래라 내보내지 않았습니다."),
             (str(photos / "가" / "나"), "out_made_in_source",
              "결과 폴더를 만들면 원본 사진 폴더에 새 폴더가 생겨 내보내지 않았습니다.")]
    for out_root, relation, message in cases:
        assert source_out_relation(str(photos), out_root) == relation
        with pytest.raises(ExportError) as e:
            export_results([export_entry(scene, photo)], out_root)
        err = e.value
        assert err.code == "out_in_source" and err.names == ["현미.png"]
        assert err.message == export.OUT_IN_SOURCE_TEXT[relation] == message
        assert err.advice == export.OUT_IN_SOURCE_ADVICE == "원본 폴더 밖의 결과 폴더를 골라 주십시오."
        assert_sentences(err.message, err.advice)
        assert sorted(os.listdir(str(photos))) == before                           # 원본 폴더에 아무것도 생기지 않음
    # 사진이 결과 폴더 안에 있는 것('source_in_out')은 내보내기에서 막지 않습니다(화면은 열 때 막음. 전과 같음)
    assert "source_in_out" not in export.OUT_IN_SOURCE_TEXT
    deep = copy_photo(scene, tmp_path / "결과 뿌리" / "사진")
    assert source_out_relation(os.path.dirname(deep), str(tmp_path / "결과 뿌리")) == "source_in_out"
    out = export_results([export_entry(scene, deep)], str(tmp_path / "결과 뿌리"))
    assert os.path.isdir(out["folder"])


# ---------------------------------------------------------------------------
# R-01·R-02: 화면 서버에서의 열기와 권고
# ---------------------------------------------------------------------------

def test_R_01_글은_실제_상황을_말하고_열기와_내보내기의_권고가_같다():
    message, advice = P.SKIP_TEXT["holds_results"]
    assert message == "프로그램이 결과 폴더를 두는 폴더에 있는 사진입니다."
    assert advice == P.HOLDS_RESULTS_ADVICE == "사진을 새 폴더에 넣은 뒤 그 폴더를 열어 주십시오."
    assert S.EXPORT_ADVICE["out_in_source"] == advice
    path_message, path_advice = P.SKIP_TEXT["holds_results_path"]
    assert path_message == "프로그램이 결과 폴더를 만들면 사진이 있는 폴더에 새 폴더가 생깁니다." and path_advice == advice
    for code in ("holds_results", "holds_results_path", "in_results"):
        assert_sentences(*P.SKIP_TEXT[code])
        assert "프로그램 폴더 밖" not in "".join(P.SKIP_TEXT[code])            # 예전 권고(이미 밖에 있는 사진에도 나옴)
    assert set(P.RELATION_SKIP_CODES.values()) <= set(P.SKIP_TEXT)
    assert P.RELATION_SKIP_CODES == {"same": "in_results", "source_in_out": "in_results",
                                     "out_under_source": "holds_results",
                                     "out_made_in_source": "holds_results_path"}


def test_R_01_R_02_바탕_화면_배치에서_열기와_권고대로_하기(tmp_path, scene):
    desk = tmp_path / "바탕 화면"
    prog = desk / "plantimg"
    results = prog / "results"
    prog.mkdir(parents=True)
    in_prog = copy_photo(scene, prog)
    on_desk = copy_photo(scene, desk, "현미2.png")
    above = copy_photo(scene, tmp_path, "현미3.png")
    client = Api(make_app(results))
    try:
        # 프로그램 폴더(결과 폴더가 바로 아래)의 사진만 막습니다
        body = assert_error(client.post("/api/open", {"paths": [in_prog]}), 400, "holds_results")
        assert (body["error"]["message"], body["error"]["advice"]) == P.SKIP_TEXT["holds_results"]
        assert [s["code"] for s in body["skipped"]] == ["holds_results"] and body["added"] == []
        body = assert_error(client.post("/api/open", {"text": str(prog)}), 400, "holds_results")
        assert body["error"]["advice"] == "사진을 새 폴더에 넣은 뒤 그 폴더를 열어 주십시오."
        # 바탕 화면과 그 위 폴더의 사진은 엽니다(고치기 전에는 둘 다 400 holds_results)
        assert client.open(on_desk) == ["p1"]
        assert client.open(above) == ["p2"]
        # 권고대로: 사진을 새 폴더에 넣고 그 폴더를 엽니다. 새 폴더가 프로그램 폴더 안이어도, 밖이어도 열립니다
        new_inside = prog / "새 폴더"
        new_inside.mkdir()
        shutil.move(in_prog, str(new_inside / "현미.png"))
        r = client.post("/api/open", {"text": str(new_inside)})
        assert r.status_code == 200 and [a["name"] for a in r.get_json()["added"]] == ["현미.png"]
        new_outside = tmp_path / "새 폴더 (밖)"
        copy_photo(scene, new_outside, "현미5.png")
        r = client.post("/api/open", {"text": str(new_outside)})
        assert r.status_code == 200 and [a["name"] for a in r.get_json()["added"]] == ["현미5.png"]
        assert not results.exists()
        # 바탕 화면의 사진을 끝까지: 읽기, 분석, 내보내기. 바탕 화면에는 아무것도 생기지 않습니다
        before = sorted(os.listdir(str(desk)))
        client.load("p1")
        client.analyze("p1")
        out = client.done(client.post("/api/export", {"image_ids": ["p1"]}))
        assert os.path.dirname(out["folder"]) == str(results) and os.path.isdir(out["folder"])
        assert sorted(os.listdir(str(desk))) == before == ["plantimg", "현미2.png"]
        assert sha256(on_desk) == scene["sha256"]
    finally:
        client.session.close()


def test_R_01_새_폴더가_생기는_경우는_열_때_알리고_내보낼_때도_같은_권고(tmp_path, scene):
    photos = tmp_path / "사진"
    results = photos / "가" / "나"                    # 두 단계 아래. '가' 가 아직 없음
    photo = copy_photo(scene, photos)
    client = Api(make_app(results))
    try:
        body = assert_error(client.post("/api/open", {"paths": [photo]}), 400, "holds_results_path")
        assert (body["error"]["message"], body["error"]["advice"]) == P.SKIP_TEXT["holds_results_path"]
        # '가' 가 이미 있으면 엽니다(사진 폴더에 새로 생기는 것이 없음)
        (photos / "가").mkdir()
        (pid,) = client.open(photo)
        client.analyze(pid)
        # 연 뒤에 '가' 가 없어지면 내보내기가 같은 함수로 막고, 화면의 할 일로 권고를 바꿉니다
        os.rmdir(str(photos / "가"))
        view = client.job(client.post("/api/export").get_json()["job_id"])
        assert view["status"] == "error", view
        err = view["error"]
        assert err["code"] == "out_in_source" and err["names"] == ["현미.png"]
        assert err["message"] == export.OUT_IN_SOURCE_TEXT["out_made_in_source"]
        assert err["advice"] == P.HOLDS_RESULTS_ADVICE
        assert sorted(os.listdir(str(photos))) == ["현미.png"]
    finally:
        client.session.close()


# ---------------------------------------------------------------------------
# R-03: 다시 설치 명령은 고정 판으로
# ---------------------------------------------------------------------------

def test_R_03_다시_설치_명령은_requirements_의_고정_판을_쓴다(capsys):
    req = os.path.join(ROOT, "requirements.txt")
    assert launcher.REQUIREMENTS == req and os.path.isfile(req)
    exe = "C:\\Program Files\\파이썬\\python.exe"
    assert launcher.install_command(["opencv-python-headless", "scikit-image"], executable=exe) == \
        '    "%s" -m pip install --force-reinstall -r "%s"' % (exe, req)
    assert launcher.install_command(executable=exe) == '    "%s" -m pip install -r "%s"' % (exe, req)
    # requirements.txt 에는 실행에 필요한 꾸러미가 모두 '==판' 으로 적혀 있습니다(이 파일로 설치하면 고정 판이 됨)
    with open(req, encoding="utf-8") as f:
        pins = dict(line.strip().split("==") for line in f if "==" in line and not line.lstrip().startswith("#"))
    assert {dist for _module, dist in launcher.REQUIRED_MODULES} <= set(pins)

    def import_module(name):
        if name in ("cv2", "skimage"):
            raise ImportError("DLL load failed while importing %s" % name)
        return object()

    assert launcher.main(["--no-browser"], import_module=import_module) == 2
    out = capsys.readouterr().out
    command = [line for line in out.splitlines() if "pip install" in line]
    assert command == ['    "%s" -m pip install --force-reinstall -r "%s"' % (sys.executable, req)]
    # 꾸러미 이름은 명령이 아니라 앞줄(무엇이 안 됐는지)에 적습니다
    assert launcher.TEXT_BROKEN % "opencv-python-headless, scikit-image" in out
    assert "opencv-python-headless" not in command[0] and "scikit-image" not in command[0]


# ---------------------------------------------------------------------------
# R-04: 축척 범위
# ---------------------------------------------------------------------------

def test_R_04_범위_값과_글():
    assert (S.DPI_MIN, S.DPI_MAX) == (1, 100000)
    assert S.MM_PER_PX_MIN == pytest.approx(0.000254, rel=1e-12) and S.MM_PER_PX_MAX == 25.4
    assert S.SCALE_RANGE_TEXT["input"] == ("dpi가 쓸 수 있는 범위 밖입니다.", "1~100000 사이의 dpi를 넣어 주십시오.")
    assert set(S.SCALE_RANGE_TEXT) == {"input", "file", "exif", "points"}
    for message, advice in S.SCALE_RANGE_TEXT.values():
        assert_sentences(message, advice)


@pytest.mark.parametrize("dpi", [1e-152, 1e-150, 1e-10, 0.5, 0.999999, 100000.001, 100001, 1e6, 1e154])
def test_R_04_범위_밖의_dpi_는_상태를_바꾸기_전에_bad_scale(api, scene, dpi):
    (pid,) = api.open(scene["path"])
    before = api.info(pid)
    body = assert_error(api.scale(pid, method="dpi", dpi=dpi), 400, "bad_scale")
    assert (body["error"]["message"], body["error"]["advice"]) == S.SCALE_RANGE_TEXT["input"]
    after = api.info(pid)
    assert after["scale"] == before["scale"] and after["version"] == before["version"]
    assert after["history"] == before["history"] and after["min_area"] == before["min_area"]
    # 분석한 뒤에도 작업을 넣지 않고 400 이고, 결과와 사진 정보는 계속 200 입니다(고치기 전: dpi 1e-152 뒤 결과가 500)
    api.analyze(pid)
    rows = api.result(pid)["rows"]
    assert_error(api.scale(pid, method="dpi", dpi=dpi), 400, "bad_scale")
    info = api.info(pid)
    assert info["busy"] is False and info["scale"]["mm_per_px"] == pytest.approx(MM_600, rel=1e-12)
    assert api.result(pid)["rows"] == rows


@pytest.mark.parametrize("dpi", [1, 1.0, 72, 600, 9600, 100000])
def test_R_04_범위_안의_dpi_는_받고_결과와_내보내기가_된다(api, scene, dpi):
    (pid,) = api.open(scene["path"])
    r = api.scale(pid, method="dpi", dpi=dpi)
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["scale"]["mm_per_px"] == pytest.approx(25.4 / dpi, rel=1e-12)
    api.analyze(pid)
    res = api.result(pid)
    assert res["unit"] == "mm" and res["scale"]["mm_per_px"] == pytest.approx(25.4 / dpi, rel=1e-12)
    assert api.get("/api/images/%s" % pid).status_code == 200
    out = api.done(api.post("/api/export"))
    assert out["n_rows"] == len([row for row in res["rows"] if not row["user_excluded"]])


def test_R_04_두_점_축척도_결과가_범위_밖이면_bad_scale(api, scene):
    (pid,) = api.open(scene["path"])
    points = [[10, 20], [510, 20]]                      # 500 px
    for length in (500 * 25.4 * 1.001, 500 * 0.000254 * 0.999, 1e300, 1e-300):
        body = assert_error(api.scale(pid, method="points", points=points, real_length_mm=length), 400, "bad_scale")
        assert (body["error"]["message"], body["error"]["advice"]) == S.SCALE_RANGE_TEXT["points"]
    assert api.info(pid)["scale"]["mm_per_px"] == pytest.approx(MM_600, rel=1e-12)
    for length in (500 * 25.4 * 0.999, 500 * 0.000254 * 1.001, 21.2):
        r = api.scale(pid, method="points", points=points, real_length_mm=length)
        assert r.status_code == 200, r.get_json()
        assert r.get_json()["scale"]["mm_per_px"] == pytest.approx(length / 500, rel=1e-12)


def test_R_04_EXIF_후보가_범위_밖이면_EXIF_글로_막는다():
    file_info = {"dpi": None, "exif_dpi": (0.5, 0.5), "source": None, "raw": None, "raw_unit": None}
    with pytest.raises(S.SessionError) as e:
        S.build_scale({"method": "dpi", "from": "exif"}, file_info)
    assert e.value.code == "bad_scale" and e.value.status == 400
    assert (e.value.message, e.value.advice) == S.SCALE_RANGE_TEXT["exif"]
    ok = S.build_scale({"method": "dpi", "from": "exif"}, dict(file_info, exif_dpi=(300.0, 300.0)))
    assert ok["from"] == "exif" and ok["mm_per_px"] == pytest.approx(25.4 / 300, rel=1e-12)


@pytest.mark.parametrize("ppm, used", [
    (1, False),                 # 0.0254 dpi
    (39, False),                # 0.9906 dpi
    (40, True),                 # 1.016 dpi
    (PPM_600, True),            # 599.9988 dpi
    (3937007, True),            # 99999.978 dpi
    (3937008, False),           # 100000.0032 dpi
    (4294967295, False),        # pHYs 에 적을 수 있는 가장 큰 값(약 1.09e8 dpi)
])
def test_R_04_파일에_적힌_dpi_가_범위_밖이면_쓰지_않고_주의를_낸다(api, scene, tmp_path, ppm, used):
    photos = tmp_path / "파일 dpi"
    photos.mkdir()
    path = str(photos / ("현미 %d.png" % ppm))
    write_image(path, scene["small"])
    put_phys(scene["tool"], path, ppm)
    file_dpi = ppm * 0.0254
    (pid,) = api.open(path)
    info = api.info(pid)
    codes = [w["code"] for w in info["warnings"]]
    if used:
        assert info["scale"]["mm_per_px"] == pytest.approx(1000.0 / ppm, rel=1e-12)
        assert info["scale"]["from"] == "file" and "file_dpi_range" not in codes
    else:
        assert info["scale"]["mm_per_px"] is None and info["scale"]["method"] == "none"
        (w,) = [w for w in info["warnings"] if w["code"] == "file_dpi_range"]
        assert w["kind"] == "주의" and w["banner"] == "파일의 dpi가 쓸 수 있는 범위 밖입니다"
        assert w["message"] == "파일에 적힌 dpi(%.10g)가 쓸 수 있는 범위(1~100000) 밖이라 쓰지 않았습니다." % file_dpi
        assert w["advice"] == "스캔한 dpi를 넣거나 자로 축척을 정해 주십시오."
        assert_sentences(w["message"], w["advice"])
        assert "no_scale" in codes
        # 화면에서 '파일 값'을 다시 골라도 같은 범위로 막습니다
        body = assert_error(api.scale(pid, method="dpi", dpi=None), 400, "bad_scale")
        assert (body["error"]["message"], body["error"]["advice"]) == S.SCALE_RANGE_TEXT["file"]
    # 어느 쪽이든 읽기·분석·결과·내보내기가 500 없이 됩니다
    api.load(pid)
    api.analyze(pid)
    assert api.result(pid)["unit"] == ("mm" if used else "px")
    assert api.get("/api/images/%s" % pid).status_code == 200 and api.get("/api/state").status_code == 200
    out = api.done(api.post("/api/export"))
    assert os.path.isdir(out["folder"])
    # 범위 안의 dpi 를 넣으면 '주의'가 사라집니다
    r = api.scale(pid, method="dpi", dpi=600)
    assert r.status_code == 200, r.get_json()
    assert "file_dpi_range" not in [w["code"] for w in r.get_json()["warnings"]]
    if r.get_json()["job_id"]:                            # 분석한 사진이라 새 축척으로 다시 분석합니다
        assert api.job(r.get_json()["job_id"])["status"] == "done"
    info = api.info(pid)
    assert info["scale"]["mm_per_px"] == pytest.approx(25.4 / 600, rel=1e-12)
    assert "file_dpi_range" not in [w["code"] for w in info["warnings"]]
    assert api.result(pid)["unit"] == "mm"


def test_R_04_initial_scale_과_scale_warnings(scene):
    def file_info(dpi):
        return {"dpi": dpi, "format": "PNG", "source": "PNG pHYs 청크", "raw": None, "raw_unit": None, "note": "",
                "exif_dpi": None}

    for dpi in ((0.5, 0.5), 0.5, (100000.5, 100000.5), 2.3e-10, 1.1e10):
        scale = S.initial_scale(file_info(dpi))
        assert scale["mm_per_px"] is None and scale["method"] == "none" and scale["unit"] == "px"
        assert [w["code"] for w in S.scale_warnings(scale)] == ["no_scale", "file_dpi_range"]
    for dpi in ((1.0, 1.0), 600.0, (100000.0, 100000.0)):
        scale = S.initial_scale(file_info(dpi))
        assert scale["mm_per_px"] == pytest.approx(25.4 / (dpi[0] if isinstance(dpi, tuple) else dpi), rel=1e-12)
        assert "file_dpi_range" not in [w["code"] for w in S.scale_warnings(scale)]
    # 가로·세로가 다른 것은 예전처럼 non_square 만 알립니다
    scale = S.initial_scale(file_info((0.5, 300.0)))
    assert [w["code"] for w in S.scale_warnings(scale)] == ["no_scale", "non_square"]


# ---------------------------------------------------------------------------
# R-05: 분석이 끝나면 풀린 라벨을 두지 않는다
# ---------------------------------------------------------------------------

def test_R_05_분석이_끝나면_풀린_라벨을_메모리에_두지_않는다(api, scene, monkeypatch):
    refs = []
    real_pack = S.pack_labels

    def spy(labels):
        refs.append(weakref.ref(labels))
        return real_pack(labels)

    monkeypatch.setattr(S, "pack_labels", spy)
    (pid,) = api.open(scene["path"])
    api.load(pid)                                         # 지금 보는 사진(고치기 전에는 이때 라벨을 캐시에 둠)
    sess = api.session

    def cache_is_clean():
        cache = sess._cache
        assert cache["id"] == pid and cache["labels"] is None and cache["labels_aid"] is None
        assert not any(isinstance(v, np.ndarray) and v.dtype == np.int32 for v in cache.values())

    api.analyze(pid)
    cache_is_clean()
    api.analyze(pid, settings={"split": True})            # 설정을 바꿔 다시 분석
    cache_is_clean()
    r = api.scale(pid, method="dpi", dpi=1200)            # 축척을 바꿔 다시 분석
    assert r.status_code == 200 and api.job(r.get_json()["job_id"])["status"] == "done"
    cache_is_clean()
    gc.collect()
    assert len(refs) == 3 and all(ref() is None for ref in refs)     # 라벨 배열을 쥔 곳이 어디에도 없음
    # 보관본에는 압축본만 있고, 내보내기는 그 압축본에서 풀어 씁니다
    img = sess.images[pid]
    arch = img.archives[img.analysis]
    assert not any(isinstance(v, np.ndarray) for v in arch.values())
    unpacked = S.unpack_labels(arch["packed"])
    assert unpacked.dtype == np.int32 and unpacked.shape == (400, 600)
    out = api.done(api.post("/api/export"))
    assert out["n_rows"] == len(api.result(pid)["rows"])
    cache_is_clean()


# ---------------------------------------------------------------------------
# R-06: 인자 오류의 자세한 글
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("message, expected", [
    ("unrecognized arguments: --foo", "모르는 인자: --foo"),
    ("unrecognized arguments: --foo bar --모름", "모르는 인자: --foo bar --모름"),
    ("argument --port: expected one argument", "--port 뒤에 값이 없습니다."),
    ("argument --results: expected one argument", "--results 뒤에 값이 없습니다."),
    ("argument --no-browser: ignored explicit argument '1'", "--no-browser 에는 값을 붙이지 않습니다. 받은 값: 1"),
    ("argument --port: " + launcher.TEXT_BAD_PORT % "abc", "포트는 0~65535 사이의 정수여야 합니다. 받은 값: abc"),
    # 바꾸지 못하는 글은 그대로 둡니다
    ("argument --port: not allowed with argument --results", "argument --port: not allowed with argument --results"),
    ("the following arguments are required: paths", "the following arguments are required: paths"),
])
def test_R_06_argparse_글을_한국어로(message, expected):
    assert launcher.argument_error_text(message) == expected


@pytest.mark.parametrize("argv, detail", [
    (["--foo"], "모르는 인자: --foo"),
    (["-x"], "모르는 인자: -x"),
    (["--port"], "--port 뒤에 값이 없습니다."),
    (["--results"], "--results 뒤에 값이 없습니다."),
    (["--no-browser=1"], "--no-browser 에는 값을 붙이지 않습니다. 받은 값: 1"),
    (["--port", "abc"], "포트는 0~65535 사이의 정수여야 합니다. 받은 값: abc"),
    (["--port", "70000"], "포트는 0~65535 사이의 정수여야 합니다. 받은 값: 70000"),
])
def test_R_06_실제_인자_오류는_한국어_세_줄과_끝_코드_3(capsys, argv, detail):
    assert launcher.main(argv) == 3
    cap = capsys.readouterr()
    assert cap.err == ""
    assert cap.out.splitlines() == [launcher.TEXT_BAD_ARGS, launcher.TEXT_BAD_ARGS_ADVICE, "    (%s)" % detail]
    for english in ("unrecognized", "expected", "argument", "ignored", "usage", "error"):
        assert english not in cap.out
    assert "!" not in cap.out


# ---------------------------------------------------------------------------
# 깊게 겹친 JSON 본문
# ---------------------------------------------------------------------------

DEEP_ARRAY = "[" * 200000 + "]" * 200000
DEEP_OBJECT = '{"a":' * 100000 + "1" + "}" * 100000
DEEP_INSIDE = '{"paths": ' + "[" * 150000 + "]" * 150000 + "}"


@pytest.mark.parametrize("method, url", [
    ("POST", "/api/open"), ("POST", "/api/dialog"), ("PUT", "/api/images/p1/scale"),
    ("POST", "/api/images/p1/scale/apply-folder"), ("POST", "/api/images/p1/analyze"),
    ("POST", "/api/images/p1/edit"), ("POST", "/api/images/p1/undo"), ("POST", "/api/images/p1/redo"),
    ("POST", "/api/export"), ("POST", "/api/reveal"),
])
def test_깊게_겹친_JSON_본문은_400_bad_request(api, method, url):
    for text in (DEEP_ARRAY, DEEP_OBJECT, DEEP_INSIDE):
        body = assert_error(api.raw(url, text, method=method), 400, "bad_request")
        assert body["error"]["message"] == "요청 내용을 읽지 못했습니다."
        assert body["error"]["advice"] == "화면을 새로 고쳐 주십시오."
        assert "RecursionError" not in body["error"].get("detail", "")
    # 그 뒤에도 서버는 평소대로 답합니다
    assert api.get("/api/state").status_code == 200
    assert_error(api.raw("/api/open", '{"text": "   "}'), 400, "empty_text")


def test_겹침이_얕은_JSON_은_전과_같다(api, scene):
    r = api.raw("/api/open", '{"paths": [%s]}' % ('"%s"' % scene["path"].replace("\\", "\\\\")))
    assert r.status_code == 200 and [a["name"] for a in r.get_json()["added"]] == ["현미 조각 600dpi.png"]
    assert_error(api.raw("/api/open", "[1, 2, 3]"), 400, "bad_request")         # 맨 위가 목록이면 전처럼 400
    assert_error(api.raw("/api/open", '{"text": '), 400, "bad_request")         # 끊긴 JSON 도 전처럼 400


# ---------------------------------------------------------------------------
# 실행_도움말.txt 의 설치 명령과 실행.bat 의 파이썬 고르는 순서
# ---------------------------------------------------------------------------

def test_도움말의_설치_명령_순서는_실행_bat_이_파이썬을_고르는_순서와_같다():
    with open(os.path.join(ROOT, "실행.bat"), "rb") as f:
        bat = f.read().decode("ascii")
    with open(os.path.join(ROOT, "실행_도움말.txt"), encoding="utf-8-sig", newline="") as f:
        text = f.read()
    # 실행.bat: .venv → py -3 → python 순서로 돌려 보고 처음 되는 것을 씁니다
    order = [bat.index('".venv\\Scripts\\python.exe" -c "import sys"'),
             re.search(r'(?m)^py -3 -c "import sys"', bat).start(),
             re.search(r'(?m)^python -c "import sys"', bat).start()]
    assert order == sorted(order)
    # 도움말: py -3 로 설치하는 명령이 먼저이고, python 명령은 'py 가 명령이 아니라는 글이 나오면' 쓰라고 적습니다.
    # (.venv 는 도움말이 만들라고 하지 않습니다. .venv 가 있어 그 파이썬이 골라졌을 때는 콘솔이 그 파이썬의 전체 경로로
    #  설치 명령을 보입니다: install_command)
    first = text.index("    py -3 -m pip install -r requirements.txt")
    condition = text.index("py 가 명령이 아니라는 글이 나오면 py -3 대신 python 을 써서 다시 입력합니다.")
    second = text.index("    python -m pip install -r requirements.txt")
    assert first < condition < second
    assert ".venv" not in text
    command = launcher.install_command(executable="D:\\plantimg\\.venv\\Scripts\\python.exe")
    assert command.startswith('    "D:\\plantimg\\.venv\\Scripts\\python.exe" -m pip install -r "')
