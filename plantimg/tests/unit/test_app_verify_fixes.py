"""검증 지적 고치기 1차(2026-12-09)에서 서버·내보내기·정적 파일을 고친 것을 확인합니다.

지적 번호와 시험
- U-02  연 뒤에 원본 파일이 바뀐 사진: POST /api/images/<id>/load 에 {"reload": true} 를 주면 지금 보는 사진이어도
        파일을 다시 읽습니다. 내용이 바뀌었으면 앞 분석을 지우고 알림 글을 돌려줍니다. 분석과 내보내기가 막힐 때의
        오류에는 어느 사진인지(image_ids)가 들어 있어 화면이 [다시 읽기] 버튼을 붙일 수 있습니다.
        이미 열린 사진의 경로를 다시 넣으면 건너뛴 까닭에 그 사진의 번호(image_id)가 들어 있습니다.
- U-10  최소 면적 칸의 값이 틀리면 어느 칸인지와 넣을 수 있는 값을 적은 'bad_min_area' 를 냅니다.
- D-04  분리 의심 주의의 권고는 화면에서 할 수 있는 일만 적습니다('QA 그림'이라는 말이 없음). 엔진의 글은 그대로입니다.
- P-05  QA 그림을 그릴 때 labels_loader 로 방금 푼 라벨은 통째로 베끼지 않습니다(뺀 물체의 자리만 잠깐 지웠다 되돌림).
- D-05  고른 채 뺀 행의 글자색, 흐리게 둔 표의 글자 대비가 4.5:1 을 넘습니다(tokens.css 의 색으로 계산).
- D-08  표의 처음 높이는 280 px 과 창 높이의 35 % 가운데 작은 쪽입니다.
- D-09  값 옆 단위는 굵기 400 입니다.
- U-13  창 폭이 760 px 보다 좁으면 도구 막대를 줄입니다.
- U-04·U-08·U-11·U-12  화면에 새로 둔 자리(id)와 글, Ctrl+S.
- U-05  초점을 가진 요소가 잠기거나 사라질 때 초점을 돌려주는 함수가 있습니다.
- P-07  요청 함수는 fetch 를 부르기 전에 토큰 머리글을 붙입니다.

장면: 합성 현미 스캔(tools/phase3_qa.make_seed_scan)의 조각(600 × 400)과 합성 세 원 덩어리(tools/phase4_scenes.make_three_discs).
실제 사진(samples/)이 아닙니다.

기대값의 출처
- 글: 이 시험 안에 따로 적은 글(바뀐 글이 뜻한 대로인지 글자 그대로 봅니다)과 plantimg.app.session 의 글 상수.
- 물체 수·행: 이 시험 안에서 analyze_image 를 불러 얻은 값.
- 대비: WCAG 2 의 상대 휘도 식을 이 시험 안에서 계산합니다. 색은 tokens.css 에서 읽습니다.
"""

import hashlib
import importlib.util
import os
import re
import shutil
import time

import numpy as np
import pytest

import plantimg.export as export
from plantimg.api import analyze_image, read_image, write_image
from plantimg.app import session as S
from plantimg.app.server import TOKEN_HEADER, create_app
from plantimg.app.session import Session
from plantimg.export import export_results

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATIC = os.path.join(ROOT, "plantimg", "app", "static")
PORT = 8765
BASE = "http://127.0.0.1:%d" % PORT
TOKEN = "시험-토큰-아님-검증-고치기".encode("utf-8").hex()
COOKIE = "cookie-for-verify-fixes-0123456789"
WAIT_S = 120.0
MM_600 = 1000.0 / 23622                      # 600 dpi 를 PNG pHYs(px/m)로 적은 값에서 나온 mm/px
CHANGED = "'%s'가 연 뒤에 바뀌었습니다."
REREAD = "'%s'가 연 뒤에 바뀌어 새로 읽었습니다. 다시 분석해 주십시오."


def load_tool(name):
    spec = importlib.util.spec_from_file_location(name + "_for_app_verify_fixes", os.path.join(ROOT, "tools", name + ".py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def read_text(*parts):
    with open(os.path.join(STATIC, *parts), encoding="utf-8") as f:
        return f.read()


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    """합성 현미 스캔의 두 조각(내용이 다른 사진 둘)과 세 원 덩어리. PNG 에 600 dpi 를 적습니다."""
    tool = load_tool("phase3_qa")
    base = str(tmp_path_factory.mktemp("검증 고치기 (합성)"))
    full, _ = tool.make_seed_scan()
    paths = {}
    for name, crop in (("first", full[:400, :600]), ("second", full[400:800, 600:1200])):
        path = os.path.join(base, "조각 %s.png" % name)
        write_image(path, np.ascontiguousarray(crop))
        tool._add_png_dpi(path, 600)
        paths[name] = path
    discs = load_tool("phase4_scenes").make_three_discs()
    suspect = os.path.join(base, "세 원.png")
    write_image(suspect, discs)
    tool._add_png_dpi(suspect, 600)
    results = {name: analyze_image(read_image(path), auto=True, mm_per_px=MM_600, recipe="종자")
               for name, path in paths.items()}
    assert len(results["first"]["rows"]) >= 2 and len(results["second"]["rows"]) >= 2
    assert sha256(paths["first"]) != sha256(paths["second"])
    return {"base": base, "paths": paths, "suspect": suspect, "results": results}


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

    def job(self, resp):
        assert resp.status_code == 202, resp.get_json()
        end = time.monotonic() + WAIT_S
        while True:
            view = self.get("/api/jobs/%s" % resp.get_json()["job_id"]).get_json()
            if view["status"] in ("done", "error", "superseded"):
                return view
            assert time.monotonic() < end, view
            time.sleep(0.02)

    def done(self, resp):
        view = self.job(resp)
        assert view["status"] == "done", view
        return view["result"]

    def failed(self, resp):
        view = self.job(resp)
        assert view["status"] == "error", view
        return view["error"]

    def open(self, *paths):
        r = self.post("/api/open", {"paths": list(paths)})
        assert r.status_code == 200, r.get_json()
        return r.get_json()

    def info(self, image_id):
        r = self.get("/api/images/%s" % image_id)
        assert r.status_code == 200, r.get_json()
        return r.get_json()

    def load(self, image_id, **body):
        return self.post("/api/images/%s/load" % image_id, body or None)

    def analyze(self, image_id, **body):
        body.setdefault("base_version", self.info(image_id)["version"])
        return self.post("/api/images/%s/analyze" % image_id, body)

    def result(self, image_id):
        r = self.get("/api/images/%s/result" % image_id)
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


def opened(api, scene, tmp_path, analyze=True):
    """'first' 조각의 사본을 열고(읽고, 분석하고) 돌려줍니다: (사본 경로, 사진 번호)."""
    folder = tmp_path / "사진 (사본)"
    folder.mkdir()
    path = str(folder / "현미.png")
    shutil.copyfile(scene["paths"]["first"], path)
    image_id = api.open(path)["added"][0]["id"]
    api.done(api.load(image_id))
    if analyze:
        api.done(api.analyze(image_id))
    return path, image_id


def overwrite(path, source):
    """사본을 다른 합성 사진으로 덮어씁니다(쓰는 사람이 스캔을 다시 해 같은 이름으로 저장한 경우)."""
    shutil.copyfile(source, path)
    stamp = os.stat(path).st_mtime_ns + 5_000_000_000
    os.utime(path, ns=(stamp, stamp))


def assert_sentences(message, advice):
    """화면 글 규칙(DESIGN 7장): 존댓말 마침, 느낌표 없음."""
    assert message.endswith("다.") and "!" not in message, message
    assert advice.endswith("오.") and "!" not in advice, advice


# ---------------------------------------------------------------------------
# U-02: 연 뒤에 바뀐 원본
# ---------------------------------------------------------------------------

def test_U02_reload_는_바뀐_파일을_새로_읽고_앞_분석을_지운다(api, scene, tmp_path):
    path, pid = opened(api, scene, tmp_path)
    before = api.info(pid)
    assert before["status"] == "analyzed"
    assert len(api.result(pid)["rows"]) == len(scene["results"]["first"]["rows"])
    overwrite(path, scene["paths"]["second"])
    out = api.done(api.load(pid, reload=True))
    assert out["notice"] == REREAD % "현미.png"
    assert out["sha256"] == sha256(scene["paths"]["second"]) != before["sha256"]
    after = api.info(pid)
    assert after["status"] == "ready" and after["version"] > before["version"]
    assert api.get("/api/images/%s/result" % pid).status_code != 200, "앞 사진의 결과는 남지 않습니다"
    api.done(api.analyze(pid))
    assert len(api.result(pid)["rows"]) == len(scene["results"]["second"]["rows"]), "새 파일을 분석한 결과입니다"


def test_U02_reload_는_바뀌지_않은_파일이면_분석을_그대로_둔다(api, scene, tmp_path):
    _path, pid = opened(api, scene, tmp_path)
    before = api.info(pid)
    out = api.done(api.load(pid, reload=True))
    assert out["notice"] == "" and out["sha256"] == before["sha256"]
    after = api.info(pid)
    assert after["status"] == "analyzed" and after["version"] == before["version"]
    assert len(api.result(pid)["rows"]) == len(scene["results"]["first"]["rows"])


def test_U02_reload_없이는_지금_보는_사진을_다시_읽지_않는다(api, scene, tmp_path):
    """앞의 약속 그대로입니다: 지금 보는 사진의 load 는 파일을 읽지 않고 바로 끝납니다(목록에서 같은 사진을 누름)."""
    path, pid = opened(api, scene, tmp_path)
    before = api.info(pid)
    overwrite(path, scene["paths"]["second"])
    out = api.done(api.load(pid))
    assert out["notice"] == "" and out["sha256"] == before["sha256"]
    assert api.info(pid)["status"] == "analyzed"


@pytest.mark.parametrize("bad", ["yes", 1, 0, None, [True]])
def test_U02_reload_는_참거짓이어야_한다(api, scene, tmp_path, bad):
    _path, pid = opened(api, scene, tmp_path, analyze=False)
    r = api.post("/api/images/%s/load" % pid, {"reload": bad})
    assert r.status_code == 400, r.get_json()
    err = r.get_json()["error"]
    assert err["code"] == "bad_request"
    assert_sentences(err["message"], err["advice"])


def test_U02_분석_중인_사진은_다시_읽지_않는다(api, scene, tmp_path):
    """분석이 도는 동안의 reload 는 409 'busy' 입니다(분석이 읽는 사진을 바꿔 치우지 않습니다).
    분석 작업을 붙잡아 두려고 세션의 분석 단계 하나를 잠깐 멈춥니다."""
    import threading
    _path, pid = opened(api, scene, tmp_path, analyze=False)
    gate, entered = threading.Event(), threading.Event()
    real = api.session._analysis_steps

    def slow(*args, **kwargs):
        entered.set()
        assert gate.wait(WAIT_S)
        return real(*args, **kwargs)

    api.session._analysis_steps = slow
    try:
        started = api.analyze(pid)
        assert started.status_code == 202
        assert entered.wait(WAIT_S)
        r = api.load(pid, reload=True)
        assert r.status_code == 409, r.get_json()
        err = r.get_json()["error"]
        assert err["code"] == "busy"
        assert_sentences(err["message"], err["advice"])
    finally:
        gate.set()
        api.session._analysis_steps = real
    assert api.job(started)["status"] == "done"


def test_U02_분석은_원본이_바뀌면_막고_어느_사진인지_알린다(api, scene, tmp_path):
    path, pid = opened(api, scene, tmp_path)
    overwrite(path, scene["paths"]["second"])
    err = api.failed(api.analyze(pid, settings={"split": True}))
    assert err["code"] == "source_changed"
    assert err["message"] == CHANGED % "현미.png" and err["advice"] == S.TEXT["source_changed"][1]
    assert_sentences(err["message"], err["advice"])
    assert err["image_ids"] == [pid], "화면이 [다시 읽기] 버튼을 붙일 사진"
    assert err["names"] == ["현미.png"]
    info = api.info(pid)
    assert info["status"] == "analyzed", "앞 결과는 그대로 둡니다(새 파일로 몰래 바꿔 재지 않습니다)"
    assert len(api.result(pid)["rows"]) == len(scene["results"]["first"]["rows"])
    # [다시 읽기] 뒤에는 분석이 됩니다
    assert api.done(api.load(pid, reload=True))["notice"] == REREAD % "현미.png"
    api.done(api.analyze(pid))
    assert len(api.result(pid)["rows"]) == len(scene["results"]["second"]["rows"])


def test_U02_시각만_바뀌고_내용이_같으면_분석을_막지_않는다(api, scene, tmp_path):
    """백업 프로그램 등이 고친 시각만 바꾼 경우입니다. 크기·시각이 다르면 SHA-256 으로 내용을 봅니다."""
    path, pid = opened(api, scene, tmp_path)
    stamp = os.stat(path).st_mtime_ns + 7_000_000_000
    os.utime(path, ns=(stamp, stamp))
    api.done(api.analyze(pid, settings={"split": True}))
    assert api.info(pid)["status"] == "analyzed"


def test_U02_내보내기가_막힐_때도_어느_사진인지_알린다(api, scene, tmp_path):
    path, pid = opened(api, scene, tmp_path)
    overwrite(path, scene["paths"]["second"])
    err = api.failed(api.post("/api/export", {}))
    assert err["code"] == "source_changed"
    assert "현미.png" in err["message"] and err["advice"].strip()
    assert err["image_ids"] == [pid]
    assert not os.path.isdir(api.session.results_dir) or os.listdir(api.session.results_dir) == [], \
        "막힌 내보내기는 결과 폴더를 남기지 않습니다"


def test_U02_이미_열린_사진을_다시_열면_그_사진의_번호를_알린다(api, scene, tmp_path):
    path, pid = opened(api, scene, tmp_path, analyze=False)
    again = api.open(path)
    assert again["added"] == []
    assert [(s["code"], s["image_id"]) for s in again["skipped"]] == [("already_open", pid)]
    assert again["skipped"][0]["reason"] == "이미 열린 사진입니다."


# ---------------------------------------------------------------------------
# U-10: 최소 면적 값이 틀렸을 때의 글
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("key, value", [("min_area_mm2", "abc"), ("min_area_px", -1), ("min_area_mm2", [1]),
                                        ("min_area_px", "1e999")])
def test_U10_최소_면적_값이_틀리면_어느_칸인지와_넣을_값을_적는다(api, scene, tmp_path, key, value):
    _path, pid = opened(api, scene, tmp_path, analyze=False)
    r = api.analyze(pid, settings={key: value})
    assert r.status_code == 400, r.get_json()
    err = r.get_json()["error"]
    assert err["code"] == "bad_min_area"
    assert err["message"] == "최소 면적 값이 맞지 않습니다." and err["advice"] == "0 이상의 숫자를 넣어 주십시오."
    assert api.info(pid)["status"] == "ready", "틀린 값으로는 상태를 바꾸지 않습니다"


def test_U10_다른_설정_값이_틀리면_앞의_글_그대로다(api, scene, tmp_path):
    _path, pid = opened(api, scene, tmp_path, analyze=False)
    r = api.analyze(pid, settings={"split": "yes"})
    assert r.status_code == 400 and r.get_json()["error"]["code"] == "bad_settings"


# ---------------------------------------------------------------------------
# D-04: 분리 의심의 권고
# ---------------------------------------------------------------------------

def test_D04_분리_의심의_권고는_화면에서_할_수_있는_일만_적는다(api, scene, tmp_path):
    folder = tmp_path / "분리 의심 (사본)"
    folder.mkdir()
    path = str(folder / "세 원.png")
    shutil.copyfile(scene["suspect"], path)
    pid = api.open(path)["added"][0]["id"]
    api.done(api.load(pid))
    api.done(api.analyze(pid, settings={"split": True}))
    found = [w for w in api.result(pid)["warnings"] if w["code"] == "split_suspect"]
    assert len(found) == 1
    advice = found[0]["advice"]
    assert advice == ("사진에서 번호 옆 ? 물체를 확인해 주십시오. 낟알이 아니면 빼 주십시오. "
                      "값은 보정하지 않고 ImageJ와 같이 한 물체로 두었습니다.")
    assert "QA" not in advice, "화면에는 QA 그림이 없습니다(QA 그림은 내보낸 폴더에 있습니다)"
    # 엔진의 글은 그대로입니다(QA 그림과 결과 폴더에서 쓰는 글)
    engine_result = analyze_image(read_image(path), auto=True, mm_per_px=MM_600, recipe="종자", settings={"split": True})
    engine_advice = [w["advice"] for w in engine_result["warnings"] if w["code"] == "split_suspect"]
    assert len(engine_advice) == 1 and engine_advice[0] != advice
    assert found[0]["message"] == [w["message"] for w in engine_result["warnings"] if w["code"] == "split_suspect"][0]


# ---------------------------------------------------------------------------
# P-05: QA 그림을 그릴 때 라벨을 통째로 베끼지 않음
# ---------------------------------------------------------------------------

class CountingLabels(np.ndarray):
    """copy() 를 몇 번 불렀는지 세는 라벨 배열."""

    copies = 0

    def copy(self, *args, **kwargs):
        CountingLabels.copies += 1
        return np.asarray(self).copy(*args, **kwargs)


def qa_item(scene, user_excluded):
    result = scene["results"]["first"]
    return {"name": "조각 first.png", "result": {k: v for k, v in result.items() if k != "labels"},
            "user_excluded": list(user_excluded), "labels": None,
            "shape": tuple(int(n) for n in result["labels"].shape)}


def test_P05_제자리_그리기는_라벨을_베끼지_않고_끝나면_그대로_돌려놓는다(scene):
    result = scene["results"]["first"]
    rgb = read_image(scene["paths"]["first"])
    original = result["labels"].copy()
    excluded = [int(result["rows"][0]["Label"]), int(result["rows"][-1]["Label"])]
    it = qa_item(scene, excluded)
    plain = export._qa_image(it, rgb, original.copy())
    spy = original.copy().view(CountingLabels)
    CountingLabels.copies = 0
    drawn = export._qa_image(it, rgb, spy, in_place=True)
    in_place_copies = CountingLabels.copies
    assert np.array_equal(np.asarray(spy), original), "그린 뒤 라벨은 받은 그대로입니다"
    assert np.array_equal(drawn, plain), "그림은 사본으로 그린 것과 픽셀까지 같습니다"
    spy2 = original.copy().view(CountingLabels)
    CountingLabels.copies = 0
    export._qa_image(it, rgb, spy2)
    assert CountingLabels.copies == in_place_copies + 1, "사본 방식은 라벨 전체를 한 번 더 베낍니다"
    assert np.array_equal(np.asarray(spy2), original)


def test_P05_쓸_수_없는_배열이면_사본으로_그린다(scene):
    result = scene["results"]["first"]
    rgb = read_image(scene["paths"]["first"])
    locked = result["labels"].copy()
    locked.flags.writeable = False
    it = qa_item(scene, [int(result["rows"][0]["Label"])])
    drawn = export._qa_image(it, rgb, locked, in_place=True)
    assert np.array_equal(drawn, export._qa_image(it, rgb, result["labels"].copy()))
    assert np.array_equal(locked, result["labels"])


def test_P05_그리다_실패해도_라벨을_돌려놓는다(scene, monkeypatch):
    result = scene["results"]["first"]
    rgb = read_image(scene["paths"]["first"])
    labels = result["labels"].copy()
    seen = {}

    def broken(rgb_, lab, **kwargs):
        seen["erased"] = int((lab != result["labels"]).sum())
        raise RuntimeError("그리기 실패(시험)")

    monkeypatch.setattr(export, "draw_qa", broken)
    it = qa_item(scene, [int(result["rows"][0]["Label"])])
    with pytest.raises(RuntimeError):
        export._qa_image(it, rgb, labels, in_place=True)
    assert seen["erased"] > 0, "그리는 동안에는 뺀 물체의 자리가 지워져 있습니다"
    assert np.array_equal(labels, result["labels"])


def test_P05_내보내기는_불러온_라벨만_제자리에서_쓰고_받은_라벨은_건드리지_않는다(scene, tmp_path, monkeypatch):
    """export_results 가 _qa_image 를 부를 때: labels_loader 로 방금 푼 라벨이면 in_place, 'labels' 로 받은 배열이면 아님."""
    result = scene["results"]["first"]
    path = scene["paths"]["first"]
    calls = []
    real = export._qa_image

    def spy(it, rgb, labels=None, in_place=False):
        calls.append(bool(in_place))
        return real(it, rgb, labels, in_place=in_place)

    monkeypatch.setattr(export, "_qa_image", spy)
    base = {"path": path, "sha256": sha256(path), "user_excluded": [int(result["rows"][0]["Label"])],
            "scale": {"mm_per_px": MM_600, "method": "dpi"}, "read_notes": [],
            "analyzed_at": "2026-12-09T16:00:00+09:00"}
    given = result["labels"].copy()
    export_results([dict(base, result=dict(result, labels=given))], str(tmp_path / "결과 (라벨)"))
    assert calls == [False] and np.array_equal(given, result["labels"])
    loaded = result["labels"].copy()
    without = {k: v for k, v in result.items() if k != "labels"}
    out = export_results([dict(base, result=without, labels_loader=lambda: loaded, labels_shape=loaded.shape)],
                         str(tmp_path / "결과 (불러오기)"))
    assert calls == [False, True]
    assert np.array_equal(loaded, result["labels"]), "제자리에서 그린 뒤에도 불러온 라벨은 그대로입니다"
    assert os.path.isfile(os.path.join(out["folder"], "QA", "조각 first_QA.jpg"))


# ---------------------------------------------------------------------------
# 정적 파일: 색 대비(D-05), 표 높이(D-08), 단위 굵기(D-09), 좁은 창(U-13)
# ---------------------------------------------------------------------------

def strip_comments(text):
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def css_block(css, selector, start=0):
    """selector { … } 의 안쪽 글. 같은 선택자가 여럿이면 start 뒤의 첫 것."""
    at = css.index(selector + " {", start)
    return css[css.index("{", at) + 1:css.index("}", at)]


def token_colours():
    """tokens.css 의 색 토큰: (밝은 화면 dict, 어두운 화면 dict). 값은 (r, g, b)."""
    text = strip_comments(read_text("tokens.css"))
    dark_at = text.index("prefers-color-scheme: dark")

    def colours(part):
        return {name: tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
                for name, value in re.findall(r"(--[a-z0-9-]+)\s*:\s*#([0-9A-Fa-f]{6})\s*;", part)}

    light = colours(text[:dark_at])
    dark = dict(light)
    dark.update(colours(text[dark_at:]))
    return light, dark


def luminance(rgb):
    def channel(v):
        v = v / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def mixed(front, back, alpha):
    return tuple(alpha * f + (1 - alpha) * b for f, b in zip(front, back))


@pytest.fixture(scope="module")
def css():
    return strip_comments(read_text("app.css"))


def test_대비_계산이_맞는지(css):
    assert contrast((0, 0, 0), (255, 255, 255)) == pytest.approx(21.0)
    assert contrast((255, 255, 255), (255, 255, 255)) == pytest.approx(1.0)
    assert contrast((118, 118, 118), (255, 255, 255)) == pytest.approx(4.54, abs=0.01)   # WCAG 예시의 #767676


def test_D05_고른_채_뺀_행의_글자는_틸_틴트_위에서_대비가_넘는다(css):
    block = css_block(css, '.object-table tbody tr.is-excluded[aria-selected="true"] td')
    assert block.strip() == "color: var(--text);"
    assert css.index('.object-table tbody tr.is-excluded[aria-selected="true"] td {') \
        > css.index(".object-table tbody tr.is-excluded td {"), "뒤에 적어야 앞 규칙(3차 글자색)을 이깁니다"
    for name, tokens in zip(("밝은 화면", "어두운 화면"), token_colours()):
        ratio = contrast(tokens["--text"], tokens["--accent-tint"])
        assert ratio >= 4.5, (name, ratio)
    # 고치기 전의 색(3차)과 보조 글자색은 밝은 화면의 틸 틴트 위에서 4.5:1 에 못 미칩니다. 그래서 본문 글자색을 씁니다.
    light, _dark = token_colours()
    assert contrast(light["--text-tertiary"], light["--accent-tint"]) < 4.5
    assert contrast(light["--text-secondary"], light["--accent-tint"]) < 4.5


def test_D05_흐리게_둔_표는_머리글을_흐리지_않고_본문_글자의_대비가_넘는다(css):
    block = css_block(css, ".table-scroll.is-dimmed .object-table tbody")
    found = re.fullmatch(r"\s*opacity:\s*([0-9.]+);\s*", block)
    assert found, block
    alpha = float(found.group(1))
    assert not re.search(r"\.is-dimmed[^{]*\{[^}]*opacity", css.replace(".table-scroll.is-dimmed .object-table tbody", "")), \
        "흐리게 하는 규칙은 본문(tbody) 하나뿐입니다(머리글은 그대로 읽힙니다)"
    for name, tokens in zip(("밝은 화면", "어두운 화면"), token_colours()):
        ratio = contrast(mixed(tokens["--text"], tokens["--bg"], alpha), tokens["--bg"])
        assert ratio >= 4.5, (name, alpha, ratio)


def test_D08_표의_처음_높이는_280px_과_창_높이의_35퍼센트_가운데_작은_쪽이다(css):
    assert re.search(r"height:\s*min\(280px,\s*35vh\);", css_block(css, ".table-pane"))
    js = read_text("app.js")
    assert "const TABLE_HEIGHT_DEFAULT = 280;" in js and "const TABLE_HEIGHT_SHARE = 0.35;" in js, \
        "app.js 가 같은 값으로 처음 높이를 셉니다"


def test_D09_값_옆_단위는_굵기_400_이다(css):
    block = css_block(css, ".value-list .value-unit")
    assert re.search(r"font-weight:\s*400;", block) and re.search(r"margin-left:\s*4px;", block)


def test_U13_좁은_창에서는_도구_막대를_줄인다(css):
    at = css.index("@media (max-width: 759.98px)")
    part = css[at:css.index("@media (prefers-reduced-motion: reduce)", at)]
    assert re.search(r"\.toolbar \.recipe-name\s*\{\s*display:\s*none;", part), "레시피 이름은 사이드바에도 있습니다"
    hidden = css_block(part, ".toolbar .btn-text")
    assert "clip-path: inset(50%)" in hidden and "display: none" not in hidden, \
        "버튼 글은 눈에만 숨깁니다(화면 낭독기에는 그대로 읽힙니다)"
    html = read_text("index.html")
    assert '<span class="btn-text">되돌리기</span>' in html and '<span class="btn-text">다시 하기</span>' in html


# ---------------------------------------------------------------------------
# 정적 파일: 새로 둔 자리와 글(U-04·U-08·U-11·U-12), 초점(U-05), 토큰 머리글(P-07)
# ---------------------------------------------------------------------------

def test_새로_둔_자리가_index_html_에_있다():
    html = read_text("index.html")
    assert html.count('id="manual-help"') == 1 and 'aria-describedby="manual-help"' in html
    assert ('배경과의 색 차이입니다. 값이 클수록 배경과 뚜렷이 다른 곳만 물체로 봅니다. ImageJ의 0~255 값과 다릅니다.'
            in html)
    assert html.count('id="min-area-removed"') == 1
    assert re.search(r'<p class="note" id="empty-note" role="status" hidden></p>', html)
    assert 'title="내보내기(Ctrl+S)"' in html and 'aria-keyshortcuts="Control+S"' in html


def test_화면_글이_app_js_에_글자_그대로_있다():
    js = read_text("app.js")
    for text in ("'물체를 찾지 못했습니다. 임계값을 낮춰 보십시오.'",
                 "'열 수 있는 사진이 없습니다. 파일이나 폴더를 다시 열어 주십시오.'",
                 "'내보내지 않은 작업은 다시 열면 남아 있지 않습니다.'",
                 "'프로그램이 다시 시작되어 목록이 비었습니다.'",
                 "'내보내는 중에는 바꿀 수 없습니다. 내보내기가 끝난 뒤에 다시 해 주십시오.'",
                 "'두 점이 같은 자리입니다. 자의 두 눈금을 따로 찍어 주십시오.'",
                 "'다시 읽기'", "'ImageJ에 없는 값'"):
        assert js.count(text) >= 1, text
    for text in re.findall(r"'([^'\n]*[가-힣][^'\n]*)'", js):
        assert "!" not in text, text


def test_U12_CtrlS_는_글_칸_안에서도_내보내기다():
    """Ctrl+S 는 브라우저의 '쪽 저장' 창을 막아야 하므로 글 칸에 있는지 보기 전에 처리합니다."""
    js = read_text("app.js")
    body = js[js.index("  function onGlobalKey(e) {"):]
    body = body[:body.index("\n  }\n") + 1]
    save = body.index("key === 's'")
    assert save < body.index("isTextField(e.target)"), "글 칸 확인보다 앞에 있어야 합니다"
    part = body[save:body.index("isTextField(e.target)")]
    assert "e.preventDefault()" in part and "startExport()" in part
    assert "$('export-button').disabled" in part, "내보낼 수 없을 때는 내보내지 않습니다"


def test_U05_잠기거나_사라지는_요소의_초점을_돌려주는_함수가_있다():
    js = read_text("app.js")
    for name in ("function setDisabled(node, flag, fallback)", "function keepFocus(node, fallback)",
                 "function canFocus(node)", "function restoreFocus()"):
        assert js.count(name) == 1, name
    assert js.count("restoreFocus();") >= 5, "일이 끝나는 곳마다 부릅니다"
    assert not re.search(r"\$\('dpi-input'\)\.blur\(\)", js), "dpi 칸의 초점을 일부러 빼지 않습니다"
    # 버튼을 잠그는 곳은 setDisabled 를 거칩니다(초점을 가진 채 잠기면 돌려줄 자리를 적어 둠)
    for name in ("analyze-button", "export-button", "undo-button", "redo-button", "exclude-button", "include-button",
                 "scale-file-button", "scale-none-button", "scale-folder-button", "dpi-apply-button",
                 "ruler-apply-button"):
        assert not re.search(r"\$\('%s'\)\.disabled\s*=" % re.escape(name), js), name
    for name in ("analyze-button", "export-button", "exclude-button", "include-button", "scale-file-button",
                 "scale-none-button", "scale-folder-button", "ruler-apply-button"):
        assert re.search(r"setDisabled\(\$\('%s'\)" % re.escape(name), js), name
    assert "setDisabled(undo, " in js and "setDisabled(redo, " in js
    assert "setDisabled($(id), disabled, " in js, "[파일 열기]·[폴더 열기]도 파일 선택 창이 떠 있는 동안 같은 함수로 잠급니다"


def test_P07_요청_함수는_fetch_전에_토큰_머리글을_붙인다():
    js = read_text("app.js")
    assert "const TOKEN_HEADER = '%s';" % TOKEN_HEADER in js
    body = js[js.index("  async function request(method, url, body, options) {"):]
    body = body[:body.index("\n  }\n")]
    header = body.index("headers[TOKEN_HEADER] = state.token;")
    init = body.index("const init = {method: method, headers: headers,")
    call = body.index("await fetch(url, init)")
    assert header < init < call
    assert body.count("fetch(") == 1
    # 토큰은 index.html 의 meta 에서 읽습니다(서버가 그 자리를 실제 토큰으로 바꿉니다)
    assert re.search(r"state\.token\s*=\s*meta \? meta\.content : ''", js) or "state.token = " in js
