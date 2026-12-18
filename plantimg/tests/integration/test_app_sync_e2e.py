"""순서와 무관한 설정 맞추기의 흐름 시험: 실제 서버와 실제 브라우저에서 진짜 답의 차례만 바꿉니다(PHASE4_PLAN 24장,
구현 계획 10장 (ㄴ)).

하는 일
    1) 합성 정조 사진(tools/phase4_scenes.py --sg 의 600 dpi 사진, 1800 × 1200)과 그 장면을 3 × 3 으로 붙인 큰 사진
       (5400 × 3600, 분석이 1초 넘게 걸림)을 한글·공백·괄호가 든 폴더에 만듭니다. 실제 사진이 아닙니다.
    2) 화면 서버를 하나 띄웁니다(python -m plantimg.app --no-browser --port 0 --results <임시 폴더>).
    3) node 로 tools/phase4_sync_e2e.js 를 돌립니다(Playwright 의 Chromium). 그 도구는 걸음마다 새 창과 그 걸음만의 사진
       사본으로, 요청이 서버에 닿는 때와 답이 화면에 닿는 때만 늦춰 순서를 만들고(답을 지어내지 않음), 끝에 보이는 것을
       JSON 으로 적습니다. 보려는 순서가 만들어졌는지는 진짜 답에서 확인하고, 안 되면 세 번까지 다시 만듭니다.
    4) 이 파일이 그 JSON 을 봅니다. 걸음마다 시험 함수 하나입니다.
SG 흐름(test_app_sg_e2e.py)과 따로 둡니다(그 흐름의 90초 상한에 걸음을 보태지 않으려고).
node 나 Playwright(와 그 Chromium)가 없으면 이 파일의 시험은 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고
실패합니다(test_app_e2e.py 의 _no_browser).

시간 한도: 걸음 하나 30초(도구 안), 파일 전체 180초(도구의 --deadline 170초 + 이 파일의 subprocess timeout 180초).
걸린 시간과 보고를 남기려면 환경 변수 PLANTIMG_E2E_KEEP 에 폴더를 주십시오. 몇 걸음만 돌리려면
PLANTIMG_SYNC_E2E_ONLY 에 걸음 이름을 쉼표로 주십시오(그때 다른 걸음의 시험은 건너뜁니다).
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time

import numpy as np
import pytest

from plantimg.api import read_image, write_image
from tests.integration.test_app_e2e import Server, _folder_state, _no_browser, _node_env

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SYNC_E2E_JS = os.path.join(ROOT, "tools", "phase4_sync_e2e.js")
SCENES_PY = os.path.join(ROOT, "tools", "phase4_scenes.py")
FILE_LIMIT = 180          # 파일 전체(초)
NODE_DEADLINE = 170       # 도구가 새 걸음을 시작하지 않는 때(초). 남은 10초는 서버·브라우저를 닫는 몫
STEP_LIMIT = 30           # 걸음 하나(초)
BIG_TILES = (3, 3)        # 큰 사진: 합성 정조 장면을 세로 3 × 가로 3 으로 붙임
DPI = 600

GROUP = "plan"            # 도구의 걸음 묶음(계획 10장 ㄴ 의 아홉 걸음). 그 밖의 순서는 test_app_sync_e2e_orders.py
ONLY = [name for name in os.environ.get("PLANTIMG_SYNC_E2E_ONLY", "").split(",") if name]


def _make_scenes(base):
    """합성 사진 둘을 만듭니다. 돌려주는 값: {'base': 1800 × 1200 600 dpi, 'big': 3 × 3 으로 붙인 600 dpi 사진}"""
    made = subprocess.run([sys.executable, SCENES_PY, "--sg", os.path.join(base, "장면")], capture_output=True, cwd=ROOT,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8"), timeout=120)
    assert made.returncode == 0, made.stderr.decode("utf-8", "replace")
    scenes = json.loads(made.stdout.decode("utf-8").strip().splitlines()[-1])
    folder = os.path.join(base, "순서 흐름 원본 (합성)")
    os.makedirs(folder, exist_ok=True)
    rgb = read_image(scenes["sg"])
    out = {"base": os.path.join(folder, "정조 600dpi.png"), "big": os.path.join(folder, "정조 3x3 600dpi.png")}
    shutil.copyfile(scenes["sg"], out["base"])          # 600 dpi 가 적힌 PNG 그대로
    write_image(out["big"], np.ascontiguousarray(np.tile(rgb, (BIG_TILES[0], BIG_TILES[1], 1))))
    _scenes_module()._phase3_tool()._add_png_dpi(out["big"], DPI)     # 장면 도구와 같은 방법으로 해상도를 적음
    return out


def _scenes_module():
    """tools/phase4_scenes.py 를 모듈로 불러옵니다(PNG 에 해상도를 적는 함수를 같이 씀)."""
    spec = importlib.util.spec_from_file_location("phase4_scenes_for_sync", SCENES_PY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_tool(tmp_path_factory, group, only):
    """흐름 도구를 걸음 묶음(group) 하나로 한 번 돌리고 보고를 돌려줍니다. test_app_sync_e2e_orders.py 도 이것을 씁니다."""
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("순서 흐름 (합성)"))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.join(os.path.abspath(keep), group) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    scenes = _make_scenes(base)
    before = {k: _folder_state(os.path.dirname(v)) for k, v in scenes.items()}
    results = os.path.join(base, "결과 (순서)")
    work = os.path.join(base, "걸음 사본 (합성)")
    server = Server(results, {})
    try:
        config = {"url": server.url, "scenes": scenes, "work": work}
        config_path = os.path.join(out_dir, "sync_config.json")
        report_path = os.path.join(out_dir, "sync_report.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=1)
        command = [node, SYNC_E2E_JS, "--config", config_path, "--report", report_path, "--deadline", str(NODE_DEADLINE),
                   "--group", group]
        if only:
            command += ["--only", ",".join(only)]
        started = time.monotonic()
        try:
            done = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, timeout=FILE_LIMIT)
            stderr = done.stderr.decode("utf-8", "replace")
            exit_code = done.returncode
        except subprocess.TimeoutExpired as e:
            stderr = (e.stderr or b"").decode("utf-8", "replace")
            exit_code = None
        seconds = time.monotonic() - started
        assert os.path.isfile(report_path), "보고 파일이 없습니다: %s" % stderr
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
    finally:
        server.stop()
    after = {k: _folder_state(os.path.dirname(v)) for k, v in scenes.items()}
    return {"report": report, "steps": report["steps"], "seconds": seconds, "node_exit": exit_code,
            "node_stderr": stderr, "before": before, "after": after, "results": results, "work": work}


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """흐름 도구를 한 번 돌리고 보고를 돌려줍니다. 이 파일의 시험이 모두 이 결과를 봅니다."""
    return run_tool(tmp_path_factory, GROUP, ONLY)


def step(run, name):
    """걸음 하나의 보고. 그 걸음을 돌리지 않았으면(PLANTIMG_SYNC_E2E_ONLY) 건너뜁니다. 멈췄으면 그 까닭으로 실패합니다."""
    if ONLY and name not in ONLY:
        pytest.skip("PLANTIMG_SYNC_E2E_ONLY 에 없는 걸음")
    steps = run["steps"]
    assert name in steps, "걸음 %s 을 돌리지 못했습니다(멈춘 곳: %s)" % (name, run["report"].get("stopped"))
    s = steps[name]
    assert s["error"] is None, s["error"]
    assert s["made"] is True
    return s


# ---------------------------------------------------------------------------
# 파일 전체
# ---------------------------------------------------------------------------

def test_흐름_도구가_한도_안에_끝까지_갔다(run):
    """도구가 오류 없이 끝나고, 시간 한도로 멈춘 걸음이 없고, 파일 전체가 180초 안입니다(계획 10장 ㄴ)."""
    report = run["report"]
    assert run["node_exit"] == 0, (run["node_exit"], report.get("error"), run["node_stderr"][-2000:])
    assert report["stopped"] is None, "시간 한도로 멈춘 걸음: %s" % report["stopped"]
    assert report["seconds"] < NODE_DEADLINE + 5, report["seconds"]
    assert run["seconds"] < FILE_LIMIT, run["seconds"]


def test_걸음마다_30초_안이다(run):
    slow = {name: s["seconds"] for name, s in run["steps"].items() if s["seconds"] is None or s["seconds"] >= STEP_LIMIT}
    assert slow == {}, slow


def test_원본_사진은_그대로다(run):
    """걸음은 자기 사본만 바꿉니다. 원본 장면 폴더는 바이트와 시각까지 그대로입니다."""
    assert run["after"] == run["before"]


# ---------------------------------------------------------------------------
# 걸음에서 함께 보는 것(test_app_sync_e2e_orders.py 도 씀). 판단은 화면에 보이는 것(DOM)과 서버의 사진 상태로 합니다.
# getState().sync(규칙의 상태)는 따로 test_규칙_상태가_끝에_조용하다 에서만 봅니다.
# ---------------------------------------------------------------------------

def shown_errors(s, source="analyze"):
    """그 걸음에서 그 자리(source)의 오류 글이 나타난 사건들(같은 글이 떠 있는 동안은 한 번)"""
    return [n for n in (s.get("notices") or [])
            if n["ev"] == "show" and n["where"] == "notice" and n["source"] == source and n["kind"] == "error"]


def visible_error(look, source="analyze"):
    return [n for n in look["notices"] if n["error"] and n["source"] == source]


def dpi_text(info):
    """서버 축척의 dpi 를 화면 칸에 보이는 글로(파일의 599.9988 은 600)"""
    return str(int(round(info["scale"]["dpi"])))


def assert_quiet_end(s, kernel=None, thin=None, dpi=None):
    """끝 상태: 분석한 사진이 조용함(흐림 없음, 주 버튼 [내보내기], 목록 ↻ 없음, 기다리는 작업 없음), 화면에 보이는 설정·판
    번호·축척이 서버와 같음, '바뀌는 중' 축척 글이 없음. kernel·thin·dpi 를 주면 그 값인지도 봅니다(서버·화면 모두)."""
    look, info = s["end"]["look"], s["end"]["info"]
    assert look["status"] == "analyzed" and info["status"] == "analyzed", (look["status"], info["status"])
    assert look["tableDimmed"] is False
    assert look["primary"] == ["export-button"], look["primary"]
    assert look["fileShown"] == "analyzed", look["fileShown"]
    assert info["pending"] is None
    assert look["version"] == info["version"], (look["version"], info["version"])
    assert look["method"] == info["method"], (look["method"], info["method"])
    assert look["kernel"] == info["resolved"]["thin_kernel"], (look["kernel"], info["resolved"])
    assert look["thin"] == str(info["resolved"]["thin_iterations"]), (look["thin"], info["resolved"])
    assert look["dpi"] == dpi_text(info), (look["dpi"], info["scale"])
    assert "다시 분석이 끝나면 쓰입니다" not in look["scaleSource"], look["scaleSource"]
    if kernel is not None:
        assert info["resolved"]["thin_kernel"] == kernel, info["resolved"]
    if thin is not None:
        assert info["resolved"]["thin_iterations"] == thin, info["resolved"]
    if dpi is not None:
        assert dpi_text(info) == str(dpi), info["scale"]


def requests_of(s, kind):
    return [r for r in s.get("requests") or [] if r["kind"] == kind]


def assert_clean_watch(s):
    """콘솔 오류·실패한 요청·서버 밖 요청·토큰 없는 요청이 없음. 걸음이 일부러 끊은 요청(lost)의 실패와 그 콘솔 글만 허락합니다."""
    w = s["watch"]
    lost = s.get("lost") or []
    left = [u for u in w["unexpected"] if not any(path in u["text"] for path in lost)]
    assert left == [], left
    assert w["external"] == [] and w["noToken"] == [] and w["pending"] == [], w


def assert_one_asker(s):
    """작업마다 화면이 동시에 묻는 것은 하나뿐입니다(같은 작업을 둘이 따라가지 않음)."""
    many = {job: a for job, a in (s.get("asks") or {}).items() if a["most"] > 1}
    assert many == {}, many


# ---------------------------------------------------------------------------
# 걸음(계획 10장 ㄴ 의 아홉)
# ---------------------------------------------------------------------------

def _toggle_scale_end(s):
    """1·2 의 끝: 흐림 없음, [내보내기], 서버·화면 모두 [정사각형]·300 dpi, 모양을 실은 분석 요청 한 번, 오류 글 없음."""
    assert_quiet_end(s, kernel="rect", dpi=300)
    rect_posts = [r for r in requests_of(s, "analyze") if (r.get("body") or {}).get("settings", {}).get("thin_kernel") == "rect"]
    assert len(rect_posts) == 1, rect_posts
    assert len(requests_of(s, "scale")) == 1
    assert shown_errors(s) == [] and shown_errors(s, "analyze-request") == []
    assert s["end"]["look"]["scaleError"] == ""
    assert_one_asker(s)


def _sent_at_press_in_order(s):
    """[재수정 7차, 2026-12-18] 사진마다 한 줄을 없애 분석 요청은 축척 답을 기다리지 않고 누를 때 나갑니다(PHASE4_PLAN 24.8 의 60).
    재수정 4~6차에는 여기서 '축척 답을 화면에 주기 전에는 분석 요청이 나가지 않음'(postSentWhileHeld == 0)을 보았습니다. 이제는
    거꾸로 누를 때 나가는지(postSentAtPress == 1)와, 서버가 닿은 차례가 아니라 누른 차례(cseq)로 처리했는지(축척의 작업 번호가 분석의
    작업 번호보다 앞)를 봅니다. 서버에서 S 는 A 가 닿을 때 아직 돌면 밀리고 끝났으면 done 이며(서버 쪽 시간), 화면은 나중 작업 A 를
    따라 끝을 받습니다."""
    assert s["postSentAtPress"] == 1, "분석 요청이 누를 때 나가지 않았습니다(축척 답을 화면에 준 뒤에 나감)"
    assert s["cseq"]["put"] and s["cseq"]["post"] == s["cseq"]["put"] + 1, s["cseq"]
    assert s["order"]["post"] == 202 and s["order"]["put"] == 200
    job = lambda name: int("".join(ch for ch in name if ch.isdigit()))
    assert job(s["order"]["S"]) < job(s["order"]["A"]), ("서버가 누른 차례(축척 → 분석)로 처리하지 않았습니다", s["order"])
    assert s["ends"]["A"]["state"] == "done" and s["ends"]["S"]["state"] in ("superseded", "done"), s["ends"]
    assert s["asks"].get(s["order"]["A"], {}).get("asked", 0) >= 1


def test_1_축척_뒤_모양_서버에는_분석_요청_먼저(run):
    """RCK-01 의 순서: 분석 요청이 축척 요청보다 먼저 서버에 닿고, 화면에는 축척 답 먼저. 재수정 7차부터 분석 요청은 누를 때 나가고
    서버가 앞 번호(축척)를 기다렸다 누른 차례로 처리합니다(분석 요청만 닿은 0.3초 동안 답이 없음). 끝은 예전 기대값 그대로입니다."""
    s = step(run, "scale_then_toggle_post_first")
    assert s["order"]["serverFirst"] == "post"
    assert s["postAnsweredBeforePut"] is False, "서버가 앞 번호(축척 요청)를 기다리지 않고 분석 요청에 답했습니다"
    _sent_at_press_in_order(s)
    _toggle_scale_end(s)


def test_2_축척_뒤_모양_서버에는_축척_요청_먼저(run):
    """FUNC2-01 가 의 순서: 서버에 축척 요청 먼저(200 S), 분석 요청 나중(202 A), 화면에는 분석 답 먼저. 끝은 1 과 같습니다."""
    s = step(run, "scale_then_toggle_put_first")
    assert s["order"]["serverFirst"] == "put"
    _sent_at_press_in_order(s)
    _toggle_scale_end(s)


def test_1_2_서버에_닿는_차례와_답의_차례가_달라도_끝이_같음(run):
    """[재수정 7차] 1 과 2 는 누른 것이 같고 서버에 닿는 차례·답이 화면에 닿는 차례만 다릅니다. 끝에 보이는 것이 같아야 합니다."""
    keys = ("status", "method", "kernel", "thin", "minArea", "tableDimmed", "primary", "fileShown", "dpi", "chip", "scaleSource",
            "scaleError", "tableCount", "notices")
    ends = [{k: step(run, n)["end"]["look"][k] for k in keys}
            for n in ("scale_then_toggle_post_first", "scale_then_toggle_put_first")]
    assert ends[0] == ends[1], ends


def test_3_분석_요청_둘이_서버에_뒤바뀌어_닿음(run):
    """나중 요청([정사각형])이 서버에 먼저 닿으면 먼저 요청([원형])은 409 stale_request 이고 화면 글이 없습니다. 끝은 [정사각형]."""
    s = step(run, "two_posts_swapped_at_server")
    assert s["bodies"][0]["settings"] == {"thin_kernel": "disk"} and s["bodies"][1]["settings"] == {"thin_kernel": "rect"}
    assert (s["order"]["first"], s["order"]["second"], s["order"]["secondCode"]) == (202, 409, "stale_request")
    assert s["jobEnd"] == "done"
    assert_quiet_end(s, kernel="rect")
    assert shown_errors(s) == [] and shown_errors(s, "analyze-request") == []
    assert_one_asker(s)


def test_4_오류_뒤_다음_요청이_모두_실어_감과_다시_읽기(run):
    """C-1 의 순서: 오류로 끝난 요청 1([수동 값] 100) 뒤의 요청 2 는 방법과 값을 모두 싣습니다(120). 오류 글은 한 번이고
    [다시 읽기] 단추가 있으며, 누르면 다시 읽기 요청이 한 번(reload: true) 나갑니다(F8).
    [재수정 7차, 2026-12-18. PHASE4_PLAN 24.8 의 67] 끝이 달라졌습니다. 재수정 6차까지는 서버·화면 모두 [수동 값] 120 이었습니다(요청 2 가
    다시 실은 방법을 서버가 적용). 그 끝은 오류가 화면에 닿은 때에 달렸습니다: 오류가 먼저 닿았으면 화면이 방법을 되돌린 뒤라 요청 2 가
    방법을 싣지 않았습니다. 이제 요청 2 는 칸마다 변경 번호(marks)를 싣고, 서버는 요청 1 이 이미 실어 갔다가 작업 오류로 버려진 방법
    (옛 번호)을 다시 얹지 않습니다. 그래서 끝은 서버·화면 모두 분석해 둔 방법(otsu)이고 [수동 값] 칸은 숨으며, 화면은 오류를 받은 때
    방법을 되돌린 뒤 다시 뒤집지 않습니다(midLook 과 끝이 같음)."""
    s = step(run, "error_then_next_request_carries_all")
    assert s["first"]["body"]["method"] == "manual" and s["first"]["body"]["value"] == 100
    assert s["firstEnd"] == "error"
    assert s["beforeSecond"]["method"] == "manual" and s["beforeSecond"]["manualHidden"] is False
    body = s["second"]["body"]
    assert body["method"] == "manual" and body["value"] == 120, body
    assert s["second"]["status"] == 202 and s["secondEnd"] == "done"
    assert s["errorNotice"]["source"] == "analyze"
    assert any(b.endswith("다시 읽기") for b in s["errorNotice"]["buttons"]), s["errorNotice"]
    assert len(shown_errors(s)) == 1, shown_errors(s)
    # [재수정 5차 P1] 읽기 요청은 창 이름(client)도 싣습니다(PLAN 24.8 의 48). [재수정 6차] 창의 보낸 차례 번호(cseq)도 싣습니다
    # (24.8 의 58). 그 밖의 본문은 예전과 같아야 합니다
    reloads = [r for r in requests_of(s, "load")
               if {k: v for k, v in (r.get("body") or {}).items() if k not in ("client", "cseq")} == {"reload": True}]
    assert len(reloads) == 1 and s["reload"]["status"] == 202, (reloads, s["reload"])
    assert reloads[0]["body"].get("client"), reloads[0]
    assert isinstance(reloads[0]["body"].get("cseq"), int) and reloads[0]["body"]["cseq"] > 0, reloads[0]
    assert_quiet_end(s)
    info, look = s["end"]["info"], s["end"]["look"]
    marks = body.get("marks") or {}
    assert marks.get("method") == s["first"]["body"]["marks"]["method"], (marks, s["first"]["body"])     # 방법은 요청 1 때의 번호 그대로
    assert marks.get("value") > s["first"]["body"]["marks"]["value"], (marks, s["first"]["body"])        # 값 120 은 새 번호
    assert (s["midLook"]["method"], s["midLook"]["manualHidden"]) == ("otsu", True), s["midLook"]         # 오류를 받은 때 되돌림
    assert (info["method"], info["value"]) == ("otsu", None)
    assert (look["method"], look["manualHidden"], look["manualValue"]) == ("otsu", True, "")
    assert visible_error(look) == []
    assert_one_asker(s)


def test_5_다른_창의_분석을_5초_물음_뒤_따라감(run):
    """화면이 가만히 있는 동안 다른 창이 넣은 분석(X)을 5초 목록 물음 뒤 사진 정보로 알고 묻기 시작합니다(followed ≥ 1).
    끝나면 새 값([정사각형])이 보이고, 골라 둔 [수동 값]은 그대로 남습니다(보내지 않은 변경)."""
    s = step(run, "other_window_follow")
    job = s["other"]["job"]
    assert s["seenPending"]["pending"] == job
    assert s["asks"].get(job, {}).get("asked", 0) >= 1, s["asks"]
    assert s["ends"]["X"]["state"] == "done"
    look, info = s["end"]["look"], s["end"]["info"]
    assert info["resolved"]["thin_kernel"] == "rect" and look["kernel"] == "rect"
    assert look["version"] == info["version"] and info["pending"] is None
    assert look["method"] == "manual" and look["manualHidden"] is False and info["method"] == "otsu"
    assert "다시 분석이 끝나면 쓰입니다" not in look["scaleSource"]
    assert shown_errors(s) == []
    assert_one_asker(s)


def test_6_떠나_있는_동안_답과_끝남이_옴(run):
    """모양 단추 뒤 다른 사진으로 옮긴 사이에 답과 끝남이 와도, 돌아오면 흐림이 없고 목록 ↻ 가 없습니다(떠나 있는 동안도)."""
    s = step(run, "answer_while_away")
    a = s["ids"]["A"]
    away = {f["id"]: f for f in s["away"]["files"]}
    assert away[a]["shown"] != "stale", away[a]
    assert_quiet_end(s, kernel="rect")
    assert {f["id"]: f["shown"] for f in s["end"]["look"]["files"]}[a] == "analyzed"
    assert shown_errors(s) == []
    assert_one_asker(s)


def test_7_내_오류_글은_다른_창의_끝남_뒤에도_남음(run):
    """내 작업의 오류 글은 다른 창의 분석이 끝난 뒤(화면이 그 사진 정보를 받은 뒤)에도 그대로이고, [분석]을 누르면 지워집니다."""
    s = step(run, "error_text_survives_later_done")
    assert s["mineEnd"] == "error" and s["otherEnd"] == "done"
    after = s["afterOther"]
    assert after["version"] == s["otherVersion"] and after["thin"] == "2", (after["version"], after["thin"])
    assert len(visible_error(after)) == 1, after["notices"]
    assert len(shown_errors(s)) == 1
    assert_quiet_end(s, thin=2)
    assert visible_error(s["end"]["look"]) == []
    assert_one_asker(s)


def test_8_다른_창의_되돌리기를_5초_물음_뒤_따라감(run):
    """다른 창이 되돌리면 5초 물음 뒤 화면의 설정 칸·판 번호가 서버와 같고 '바뀌는 중' 축척 글이 없습니다. 같은 rev 의 목록을
    두 번 받습니다(목록을 다시 그린 횟수 listDraws 는 적기만 함)."""
    s = step(run, "other_window_undo_follow")
    want = s["serverAfterUndo"]
    assert want["kernel"] == "disk"
    assert_quiet_end(s, kernel="disk")
    assert s["end"]["look"]["version"] == want["version"]
    revs = [x["rev"] for x in s["lists"] if x["t"] >= s["followedAt"] - 6000]
    assert revs.count(want["rev"]) >= 2, s["lists"]
    assert isinstance(s["listDraws"], list)
    assert shown_errors(s) == []
    assert_one_asker(s)


def test_9_답을_잃은_축척_뒤_곧바로_내보내기(run):
    """축척 요청의 답을 잃고(서버는 받음) 곧바로 Ctrl+S: 서버에 그 작업이 기다리는 동안 누른 내보내기는 그 작업의 끝을 기다려
    한 번 내보냅니다. 내보낸 분석 조건의 축척은 300 dpi 입니다(F3).
    [재수정 6차] 예약은 누를 때 서버로 가고 서버가 그 작업이 끝난 뒤의 내용으로 정합니다(PLAN 24.8 의 51·53). 예전 단언('내보내기
    요청은 작업 끝 뒤, 사진 정보를 받은 뒤에 나감')은 화면이 기다리던 방식의 것이라, 누른 때가 작업 끝 앞이었고 내보낸 축척이 그
    작업의 300 dpi 인지(축척은 그 작업이 끝날 때 사진에 적용되므로, 끝을 기다리지 않았으면 600 dpi)로 봅니다."""
    s = step(run, "export_after_lost_answer")
    exports = requests_of(s, "export")
    assert len(exports) == 1, exports
    s_end = s["ends"]["S"]
    assert s_end["state"] == "done"
    assert s["pressedAt"] < s_end["t"], "작업이 끝나기 전에 누른 것이어야 합니다(보려는 순서): %s" % ((s["pressedAt"], s_end),)
    assert s["exported"]["status"] == "done"
    conditions = os.path.join(s["exported"]["folder"], "분석조건.json")
    with open(conditions, encoding="utf-8-sig") as f:
        images = json.load(f)["images"]
    exported = [im for im in images if im["name"] == s["fileName"]]
    assert len(exported) == 1, [im["name"] for im in images]
    assert exported[0]["scale"]["dpi"] == 300, exported[0]["scale"]
    assert_quiet_end(s, dpi=300)
    assert_clean_watch(s)


def test_걸음마다_콘솔_오류와_실패한_요청이_없다(run):
    """걸음이 일부러 거절받거나(409·400 을 걸음 안에서 허락) 끊은 요청 말고는 콘솔 오류·실패한 요청·서버 밖 요청이 없습니다."""
    for name, s in run["steps"].items():
        if s.get("watch"):
            assert_clean_watch(s)


def test_규칙_상태가_끝에_조용하다(run):
    """getState().sync(규칙의 상태): 끝에 도는 중·기다리는 숫자·모름이 없고, 보내지 않은 변경은 [수동 값]을 골라 둔 걸음 5 의
    지금 사진에만 있습니다."""
    for name, s in run["steps"].items():
        if not s.get("end"):
            continue
        sync = s["end"]["look"]["sync"]
        assert sync is not None, name
        assert sync["running"] is False and sync["wait"] is None and sync["pendingJob"] is None, (name, sync)
        assert sync["scaleChanging"] is False, (name, sync)
        if name == "other_window_follow":
            assert sync["overlay"] == {"settings": {}, "method": "manual"} and sync["waiting"] is True, sync
        else:
            assert sync["overlay"] is None and sync["unsent"] == [] and sync["waiting"] is False, (name, sync)
