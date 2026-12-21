"""화면 흐름 통합 시험: 카메라 사진의 'EXIF 후보' 줄(Phase 9b F1).

하는 일
    1) 합성 낟알 JPEG 둘을 한글·공백·괄호가 든 폴더에 만듭니다(tools/phase7_scenes.grain_photo. 실제 사진이 아닙니다).
       가: EXIF 에 카메라(OLYMPUS CORPORATION / TG-6), 촬영 정보(노출 시간·조리개), 314 dpi
       나: EXIF 에 스캐너처럼 제조사·모델과 600 dpi 만(촬영 정보 없음)
    2) 화면 서버를 띄웁니다(이 시험이 띄운 것만 멈춤).
    3) node 로 tools/phase9b_exif_camera_e2e.js 를 돌립니다(Playwright 의 Chromium). 그 도구는 화면을 움직이고 본 것을
       JSON 으로 적습니다. 4) 그 JSON 을 이 파일에서 확인합니다.
node 나 Playwright(와 그 Chromium)가 없으면 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다.

기대값의 출처
    - 설명서 갈래 G F1 (나): 카메라 사진이면 'EXIF 후보 … [이 값 쓰기]' 줄을 접는 칸([자세히] 꼴) 안으로 넣고 접힌 줄에
      '카메라 값'을 적음. 기능([이 값 쓰기])은 남김. 스캐너 사진의 줄은 그대로.
    - (가): 축척이 없을 때의 '알림'은 'EXIF에 적힌 dpi(N)는 카메라가 적은 값이라 실제 크기와 관계없습니다.'와 할 일이
      [자세히]를 펼치지 않아도 보임(Phase 9b 합치기에서 한 문장으로 합침. docs/DECISIONS.md 2026-12-21 Phase 9b).
    - (다): 카메라 EXIF dpi 를 쓴 동안 '주의'(짧은 글 '카메라가 적은 dpi를 축척으로 썼습니다'와 할 일).
    - 디자인 점검(tools/phase4_lib.js auditProblems: 채운 버튼 하나, 토큰 색, 잘린 글자, 꺾인 버튼, 쪽 넘침 등)에 문제 없음.
      1100 × 700·1440 × 900, 밝은·어두운 화면, 접힘·펼침.
"""

import json
import os
import subprocess
import sys
import time

import pytest

from tests.integration.test_app_e2e import Server, _folder_state, _no_browser, _node_env

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E2E_JS = os.path.join(ROOT, "tools", "phase9b_exif_camera_e2e.js")
NODE_TIMEOUT = 300
UNIT = os.path.join(ROOT, "tests", "unit")

CAMERA, SCANNER = "가 카메라 (TG-6).jpg", "나 스캐너 EXIF.jpg"
OLYMPUS = "OLYMPUS CORPORATION TG-6"
LAYOUTS = ["%dx%d_%s_%s" % (w, h, s, o) for s in ("light", "dark") for (w, h) in ((1100, 700), (1440, 900))
           for o in ("접힘", "펼침")]


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    if UNIT not in sys.path:
        sys.path.insert(0, UNIT)
    from test_exif_camera_f1 import camera_jpeg
    base = str(tmp_path_factory.mktemp("카메라 EXIF 흐름 (합성)"))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.abspath(keep) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    folder = os.path.join(base, "사진 (합성)")
    camera_jpeg(folder, CAMERA, size_hw=(300, 400), index=1)
    camera_jpeg(folder, SCANNER, size_hw=(300, 400), index=2, make="EPSON", model="Perfection V850", dpi=600,
                capture=())
    before = _folder_state(folder)
    server = Server(os.path.join(base, "결과 (카메라)"), {})
    try:
        config = {"url": server.url, "folder": folder, "camera": CAMERA, "scanner": SCANNER, "count": 2,
                  "shots": os.path.join(out_dir, "그림") if keep else None}
        config_path = os.path.join(out_dir, "exif_camera_config.json")
        report_path = os.path.join(out_dir, "exif_camera_report.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=1)
        started = time.monotonic()
        done = subprocess.run([node, E2E_JS, "--config", config_path, "--report", report_path], cwd=ROOT,
                              env=env, capture_output=True, timeout=NODE_TIMEOUT)
        seconds = time.monotonic() - started
        assert os.path.isfile(report_path), "보고 파일이 없습니다: %s" % done.stderr.decode("utf-8", "replace")
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
    finally:
        server.stop()
    return {"report": report, "steps": report["steps"], "seconds": seconds, "node_exit": done.returncode,
            "node_stderr": done.stderr.decode("utf-8", "replace"), "before": before, "after": _folder_state(folder)}


def step(run, name):
    if name not in run["steps"]:
        pytest.fail("흐름이 '%s' 단계까지 가지 못했습니다. 멈춘 곳: %s\n%s"
                    % (name, json.dumps(run["report"]["error"], ensure_ascii=False, indent=1), run["node_stderr"]))
    return run["steps"][name]


def test_흐름이_끝까지_감(run):
    assert run["report"]["error"] is None, run["report"]["error"]
    assert run["node_exit"] == 0, run["node_stderr"]
    watch = run["report"]["watch"]
    assert watch["unexpected"] == [] and watch["pending"] == [], watch
    assert watch["external"] == [] and watch["noToken"] == [], watch
    assert [e for e in watch["expected"] if e["kind"] == "http"] == [], watch["expected"]
    assert run["before"] == run["after"], "원본 사진은 읽기만 합니다"


def test_카메라_사진은_EXIF_후보가_접힌_칸에_카메라_값으로(run):
    s = step(run, "camera_opened")
    assert s["scale"]["camera"] == OLYMPUS and s["scale"]["exif"] == [314.0, 314.0]
    assert s["scale"]["from"] == "none" and s["scale"]["warnings"] == ["no_scale", "exif_dpi"]
    assert s["rowParent"] == "scale-exif-camera-box"
    assert s["foldShown"] is True and s["foldOpen"] is False
    assert s["summary"] == "EXIF 후보: 314 dpi · 카메라 값"
    assert s["buttonShown"] is False and s["noteShown"] is False         # 펼치기 전에는 단추가 보이지 않습니다
    assert s["line"] == ""                                               # 줄의 글은 접힌 줄(summary)이 대신합니다
    (n,) = [x for x in s["notices"] if x["code"] == "exif_dpi"]
    # (가) 알림은 한 문장 + 할 일 한 문장이라 접히지 않고 모두 보입니다(Phase 9b 합치기: 두 문장이던 글은 Phase 8 P8-12
    # 규칙으로 첫 문장만 보이고 카메라 문장과 할 일이 [자세히] 안에 숨었음)
    assert n["kind"] == "알림"
    assert n["text"].startswith("알림 EXIF에 적힌 dpi(314)는 카메라가 적은 값이라 실제 크기와 관계없습니다.")
    assert "사진 속 자나 크기를 아는 기준물로 [자로 정하기]를 해 주십시오." in n["text"] and "자세히" not in n["text"]


def test_펼치면_까닭과_이_값_쓰기(run):
    s = step(run, "camera_open")
    assert s["foldOpen"] is True and s["buttonShown"] is True and s["buttonText"] == "이 값 쓰기"
    assert s["noteShown"] is True
    assert s["note"] == "카메라(%s)가 적은 dpi는 실제 크기와 관계없습니다." % OLYMPUS


def test_이_값_쓰기를_누르면_주의(run):
    s = step(run, "camera_used")
    assert s["scale"]["from"] == "exif" and s["scale"]["mm_per_px"] == pytest.approx(25.4 / 314, rel=1e-12)
    assert s["scale"]["warnings"] == ["exif_dpi_camera"]
    assert s["foldShown"] is False and s["rowShown"] is False            # 쓰는 동안은 후보를 보이지 않습니다(예전과 같음)
    (n,) = s["notices"]
    assert n["code"] == "exif_dpi_camera" and n["kind"] == "주의"
    assert n["text"].startswith("주의 카메라가 적은 dpi를 축척으로 썼습니다")
    assert "사진 속 자나 크기를 아는 기준물로 [자로 정하기]를 해 주십시오." in n["text"]


def test_스캐너_EXIF_사진은_예전_줄(run):
    s = step(run, "scanner")
    assert s["scale"]["camera"] is None and s["scale"]["exif"] == [600.0, 600.0]
    assert s["rowParent"] == "scale-section" and s["rowShown"] is True and s["foldShown"] is False
    assert s["line"] == "EXIF 후보: 600 dpi" and s["buttonShown"] is True
    (n,) = [x for x in s["notices"] if x["code"] == "exif_dpi"]
    assert "카메라" not in n["text"]


def test_카메라_사진으로_돌아와_축척_없이_쓰면_다시_접힌_후보(run):
    back = step(run, "camera_back")
    assert back["scale"]["warnings"] == ["exif_dpi_camera"] and back["foldShown"] is False
    s = step(run, "camera_none")
    assert s["scale"]["from"] == "none" and "exif_dpi_camera" not in s["scale"]["warnings"]
    assert s["rowParent"] == "scale-exif-camera-box" and s["foldShown"] is True and s["foldOpen"] is False
    assert s["buttonShown"] is False


@pytest.mark.parametrize("key", LAYOUTS)
def test_창_크기와_밝기마다_축척_칸_디자인_점검(run, key):
    step(run, "camera_opened")
    lay = run["report"]["layout"].get(key)
    assert lay is not None, run["report"]["layout"].keys()
    assert lay["problems"] == [], lay["problems"]
    sec, fold, summ = lay["section"], lay["fold"], lay["summary"]
    assert sec["left"] - 0.5 <= fold["left"] and fold["right"] <= sec["right"] + 0.5, (sec, fold)
    assert lay["summaryFits"] is True
    if key.endswith("펼침"):
        b = lay["button"]
        assert b is not None and sec["left"] - 0.5 <= b["left"] and b["right"] <= sec["right"] + 0.5, (sec, b)
        assert lay["buttonLook"] == lay["plainButtonLook"]                # 채우지 않은 단추([자로 정하기]와 같은 모습)
    else:
        assert lay["button"] is None
    assert summ["height"] > 0
