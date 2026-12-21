"""화면 다듬기(Phase 8) 고침 흐름 시험: 실제 서버와 브라우저로 docs/PHASE8_LIST.md 의 '고침' 항목을 잽니다.

잰 항목: P8-03(표 머리글 초점), P8-04(범주 줄 단추), P8-06(구획 버튼 초점), P8-07(실패 목록 첫 항목),
P8-08(지금 사진 줄), P8-09(읽지 못한 사진을 고른 화면), P8-10(내보내지 않은 사진 알림), P8-11(알림 수),
P8-15(채운 단추), P8-16(줄 끝 가운뎃점), P8-22(빈 목록 Tab), P8-23(다시 시도 뒤 초점).
검증 재수정(2026-12-21): VD-01(머리글 초점 링이 글자를 덮지 않고 틀 안), VD-03(실패 목록에서 고른 읽지 못한 사진 줄이
보임), VF-01(Ctrl+S 뒤 초점은 구획 버튼 묶음의 고른 칸), P8-15(모두 분석 확인 상자가 열린 동안 채운 단추 없음).
재확인(2026-12-21): NF-01(모두 분석 중 굴린 사진 목록이 진행 갱신마다 지금 사진으로 되돌아가지 않음).
CSS·글·그리는 순서처럼 화면을 움직이지 않고 볼 수 있는 것은 tests/unit/test_app_static_p8.py 가 봅니다.

하는 일
    1) tools/phase7_scenes.py 로 정상 낟알 사진 3장을 만들고, 같은 폴더에 깨진 PNG 6장(이름이 길고 뒤에서만 갈림)과
       0바이트 PNG 1장을 둡니다. tools/phase6_scenes.py 의 '배 낟알(그리기)' 장면을 다른 폴더에 세 장 복사합니다.
       모두 합성 사진입니다(실제 사진이 아닙니다). 꼴은 test_app_batch_refix_e2e.py 와 같습니다.
    2) 화면 서버를 띄웁니다(시험 관문 PLANTIMG_BATCH_TEST_GATE 켬).
    3) node 로 tools/phase8_fix_e2e.js 를 돌립니다(Chromium, 1440 × 900·1100 × 700·1100 × 600, ko-KR).
node·Playwright 가 없으면 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다.
보고 JSON 과 캡처를 남기려면 PLANTIMG_E2E_KEEP 에 폴더를 주십시오.
"""

import importlib.util
import json
import os
import shutil
import subprocess

import numpy as np
import pytest

from tests.integration.test_app_batch_e2e import BatchServer
from tests.integration.test_app_e2e import _no_browser, _node_env

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E2E_JS = os.path.join(ROOT, "tools", "phase8_fix_e2e.js")
NODE_TIMEOUT = 480

FIRST = "현미 (001).png"
N_GOOD = 3
BROKEN = ["현미 (깨진 사진, 이름이 길어 뒤에서만 갈리는 사진 %d번).png" % i for i in range(1, 7)]
ZERO = "현미 (빈 0바이트).png"
N_FAIL = len(BROKEN) + 1
DRAW_NAMES = ["배 낟알 (%d).png" % i for i in (1, 2, 3)]

# 화면 글(app.js TEXT 와 docs/PHASE4_PLAN.md 에 같은 글자로 있음)
PHOTO_UNREADABLE = "이 사진을 읽지 못했습니다. 목록에서 다른 사진을 골라 주십시오."
BATCH_NEED_READABLE = "읽을 수 있는 사진을 고르면 모두 분석할 수 있습니다."
NOW_ANALYZED = "이제 분석했습니다. 다시 내보내면 들어갑니다."
FOCUS_RING = 4          # 2 px 띄움 + 2 px 링(DESIGN 6장)


def _tool(name):
    spec = importlib.util.spec_from_file_location("plantimg_p8_" + name, os.path.join(ROOT, "tools", name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("화면 다듬기 고침 (합성)"))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.abspath(keep) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    folder = os.path.join(base, "벼 사진 (합성)", "실패 많은 [다듬기] 폴더")
    _tool("phase7_scenes").make_folder(base, n=N_GOOD, extras=False, folder=folder)
    rng = np.random.default_rng(11)
    for name in BROKEN:       # 일부러 망가뜨린 바이트(사진이 아님)라 write_image 를 쓰지 않습니다
        with open(os.path.join(folder, name), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + rng.integers(0, 256, 2048, dtype=np.uint8).tobytes())
    open(os.path.join(folder, ZERO), "wb").close()
    truth = _tool("phase6_scenes").make(os.path.join(base, "p6"))
    draw = os.path.join(base, "배 그리기 (합성)")
    os.makedirs(draw)
    for name in DRAW_NAMES:
        shutil.copy2(truth["draw"]["path"], os.path.join(draw, name))
    results = os.path.join(base, "결과")
    my_recipes = os.path.join(base, "내 레시피")
    regions = os.path.join(base, "영역 (시험)", "영역")
    gate = os.path.join(base, "관문")
    for d in (my_recipes, gate):
        os.makedirs(d, exist_ok=True)
    server = BatchServer(results, my_recipes, regions, gate)
    try:
        config = {"url": server.url, "folder": folder, "count": N_GOOD + N_FAIL, "first": FIRST,
                  "broken": BROKEN[0], "broken2": BROKEN[1], "draw": draw, "drawFirst": DRAW_NAMES[0], "gate": gate,
                  "shots": os.path.join(out_dir, "shots") if keep else None}
        config_path = os.path.join(out_dir, "p8_config.json")
        report_path = os.path.join(out_dir, "p8_report.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=1)
        if os.path.exists(report_path):
            os.remove(report_path)
        done = subprocess.run([node, E2E_JS, "--config", config_path, "--report", report_path], cwd=ROOT, env=env,
                              capture_output=True, timeout=NODE_TIMEOUT)
        assert os.path.isfile(report_path), "보고 파일이 없습니다: %s" % done.stderr.decode("utf-8", "replace")
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
    finally:
        server.stop()
    return {"report": report, "steps": report["steps"], "node_exit": done.returncode,
            "node_stderr": done.stderr.decode("utf-8", "replace")}


def step(run, name):
    if name not in run["steps"]:
        pytest.fail("흐름이 '%s' 걸음까지 가지 못했습니다. 멈춘 곳: %s\n%s"
                    % (name, run["report"]["error"], run["node_stderr"]))
    return run["steps"][name]


def test_흐름이_끝까지_간다(run):
    report = run["report"]
    assert report["error"] is None, "%s\n%s" % (report["error"], run["node_stderr"])
    assert run["node_exit"] == 0
    for part in ("a", "b"):
        assert report["watch"][part]["external"] == []


def test_P8_22_빈_목록은_Tab_으로_가지_않고_사진이_있으면_간다(run):
    assert step(run, "s0_empty")["fileListTabIndex"] == -1
    assert step(run, "s1_listed")["fileListTabIndex"] == 0


def test_P8_09_읽지_못한_사진을_고르면_그렇다고_적고_그_줄을_고른_꼴로_둔다(run):
    view = step(run, "s2_broken_pick")
    assert view["currentId"] is None
    assert view["stageMessage"] == PHOTO_UNREADABLE, view["stageMessage"]
    assert view["failedPickRows"] == [BROKEN[0]], view["failedPickRows"]
    assert BATCH_NEED_READABLE in view["batchText"], view["batchText"]
    # 사진을 다시 고르면 그 꼴은 사라집니다
    assert step(run, "s3_first_analyzed")["failedPickRows"] == []


def test_P8_15_읽지_못한_사진을_고른_동안_내보낼_사진이_있으면_내보내기가_채운_단추(run):
    view = step(run, "s6_broken_with_analyzed")
    assert view["currentId"] is None and view["exportDisabled"] is False
    assert view["primary"] == ["export-button"], view["primary"]
    # 내보낼 사진이 없을 때는 전과 같습니다(채운 단추가 누를 수 없는 [분석]이라 보이는 채움은 없음)
    assert "export-button" not in step(run, "s2_broken_pick")["primary"]


def test_P8_15_모두_분석_확인_상자가_열린_동안은_도구_막대_단추를_채우지_않는다(run):
    # 확인 단계의 할 일은 [분석 시작]입니다. 확인 상자가 열린 동안 채운 단추는 그 [분석 시작] 하나이고(사용자 확인
    # 2026-12-21. 전에는 채운 단추 없음), 다른 일을 하는 도구 막대 [분석]·[내보내기]는 채우지 않습니다.
    # 확인 상자를 닫거나 끝나면 전처럼 채웁니다.
    plan = step(run, "s7_plan")
    assert "분석 시작" in plan["batchText"], plan["batchText"]
    assert plan["primary"] == ["batch:begin"], plan["primary"]
    # 실제로 틸블루로 채워 그려진 단추도 [분석 시작] 하나입니다(계산된 바탕색으로 잼)
    assert len(plan["filledButtons"]) == 1 and "is-primary" in plan["filledButtons"][0], plan["filledButtons"]
    assert step(run, "s8_done_1440")["primary"] == ["export-button"]


def test_VD_03_실패_목록에서_고른_읽지_못한_사진_줄이_1100_창에서도_보인다(run):
    view = step(run, "s10b_failpick_1100x720")
    assert view["currentId"] is None and view["failedPickRows"] == [BROKEN[1]], view["failedPickRows"]
    assert view["failedPickRow"] is not None and view["failedPickRow"]["visible"] is True, (view["failedPickRow"],
                                                                                          view["sideScroll"])
    # 실패 목록에서 누른 이름 단추 등 사이드바 안에 초점이 있으면 그 조작도 밀려 나가지 않습니다
    assert view["activeInSidebarVisible"] is not False, (view["active"], view["sideScroll"])


def test_VF_01_구획_버튼에서_Ctrl_S_로_내보낸_뒤_초점은_그_묶음의_고른_칸(run):
    r = step(run, "s3b_export_from_seg")
    assert r["before"]["active"] is True and r["before"]["value"] != r["before"]["checked"], r
    assert r["after"]["inGroup"] is True and r["after"]["checked"] == "true", r
    assert r["after"]["value"] == r["before"]["checked"], r


def _left_out_note(view):
    note = [n for n in view["notices"] if "내보내지 않은 사진" in n["text"]]
    assert len(note) == 1, view["notices"]
    return note[0]["text"]


def test_P8_10_내보낸_뒤_다시_시도로_분석한_사진은_알림에서_이제_분석했다고_적는다(run):
    before = _left_out_note(step(run, "s13_exported"))
    # 사진 수는 '장'으로 셉니다(Phase 8 P8-25, 사용자 확인 2026-12-21. 전에는 '…사진 N개')
    assert before.startswith("알림 내보내지 않은 사진 %d장" % N_FAIL), before
    assert (BROKEN[0] + ": ") in before and NOW_ANALYZED not in before, before
    after_view = step(run, "s14_fixed_retried")
    after = _left_out_note(after_view)
    # 알림 제목은 그대로, 고친 사진의 줄만 할 일이 바뀝니다. 아직 실패인 사진은 전 글 그대로입니다
    assert after.startswith("알림 내보내지 않은 사진 %d장" % N_FAIL), after
    assert (BROKEN[0] + ": ") in after and after.count(NOW_ANALYZED) == 1, after
    tail = after.split(BROKEN[0] + ": ", 1)[1]
    assert NOW_ANALYZED in tail.split("현미 (", 1)[0], after
    for name in BROKEN[1:]:
        assert (name + ": ") in after


def test_P8_11_알림_수는_주의와_따로_센다(run):
    for name in ("s13_exported", "s14_fixed_retried"):
        view = step(run, name)
        kinds = [n["kind"] for n in view["notices"]]
        infos = kinds.count("알림")
        assert infos >= 1, (name, kinds)
        errors = kinds.count("오류")
        cautions = len(kinds) - infos - errors
        counter = view["noticeCounter"]
        assert "알림 %d" % infos in counter, (name, counter, kinds)
        if cautions:
            assert "주의 %d" % cautions in counter, (name, counter, kinds)
        else:
            assert "주의" not in counter, (name, counter, kinds)


def test_P8_03_오른쪽_끝_머리글에_초점이_가면_링까지_틀_안에_보인다(run):
    h = step(run, "s3_header")
    assert h["wide"] is True, h          # 표가 틀보다 넓어야 잴 뜻이 있습니다(1100 px)
    assert h["isLast"] is True, h
    # 링은 단추 바깥(2 px 띄움, DESIGN 6장)이고, 링 바깥 끝까지 틀 안에 보입니다(검증 재수정 VD-01)
    assert h["outlineOffset"] == "2px" and h["outlineWidth"] == "2px" and h["outlineStyle"] == "solid", h
    assert h["ringRight"] <= h["boxRight"] + 0.5 and h["ringLeft"] >= h["boxLeft"] - 0.5, h
    assert h["ringTop"] >= h["boxTop"] - 0.5, h
    assert h["scrollLeft"] > 0, h


def test_VD_01_머리글_초점_링은_글자를_덮지_않고_틀_왼쪽_위_끝_안에_있다(run):
    first = step(run, "s3_header")["first"]
    assert first["text"].startswith("번호"), first
    assert first["outlineOffset"] == "2px", first          # 링이 단추(글자) 바깥이라 글자를 덮지 않습니다
    assert first["ringLeft"] >= first["boxLeft"] - 0.5 and first["ringTop"] >= first["boxTop"] - 0.5, first


def test_VD_01_좁은_꼴_두_줄_머리글도_링_윗변이_틀_안에_있다(run):
    c = step(run, "s3_header_compact")
    assert c["compact"] is True and c["unitBelow"] is True, c       # 이름 아래 단위(두 줄) 머리글을 잼
    assert c["outlineOffset"] == "2px", c
    assert c["ringTop"] >= c["boxTop"] - 0.5, c                     # 전에는 4 px 가 틀 위로 나가 윗변이 안 보였음
    assert c["thHeight"] == 37, c                                    # 위 4 + 두 줄 32 + 아래 선 1


def test_P8_07_실패_목록이_줄어도_첫_항목은_다_보인다(run):
    for name in ("s8_done_1440", "s9_done_1100x700", "s9_done_1100x600"):
        f = step(run, name)["failFirst"]
        assert f is not None, name
        assert f["itemBottom"] <= f["boxBottom"], (name, f)
        assert f["itemTop"] >= f["boxTop"], (name, f)


def test_P8_08_지금_사진_줄은_위_칸이_커져도_보인다(run):
    for name in ("s8_done_1440", "s9_done_1100x700", "s9_done_1100x600", "s10_more_1100x600"):
        view = step(run, name)
        assert view["currentRow"] is not None and view["currentRow"]["visible"] is True, (name, view["currentRow"],
                                                                                          view["sideScroll"])


def test_NF_01_모두_분석_중_굴린_사진_목록이_진행마다_지금_사진으로_되돌아가지_않는다(run):
    before = step(run, "n1_scrolled")
    after = step(run, "n1_after_progress")
    # 목록이 넘쳐 굴릴 수 있었고, 굴린 뒤 지금 사진 줄은 목록 칸 밖이었습니다(재는 조건이 섰는지)
    assert before["maxScroll"] > 0 and before["scrollTop"] > 0, before
    assert before["currentInList"] is False, before
    assert before["status"] == "running", before
    # 한 장이 끝나 진행이 갱신된 뒤에도 사용자가 굴린 자리 그대로입니다(P8-08 이 진행 갱신마다 굴려 되돌렸음)
    assert after["done"] > before["done"], (before, after)
    assert after["scrollTop"] == before["scrollTop"], (before, after)


def test_P8_16_줄_끝에_가운뎃점만_남지_않는다(run):
    seen = 0
    for name in ("s8_done_1440", "s9_done_1100x700", "s9_done_1100x600", "s12_retry_done"):
        view = step(run, name)
        assert view["dotAtLineEnd"] == [], (name, view["dotAtLineEnd"])
        for dot in view["keepDots"]:
            assert dot["rects"] == 1, (name, dot)
        seen += len(view["keepDots"])
    assert seen > 0


def test_P8_23_한_장_다시_시도가_끝나면_초점은_그_항목의_다시_시도(run):
    key = step(run, "s11_retry_key")
    assert key and key.startswith("retry:")
    view = step(run, "s12_retry_done")
    assert view["batchStatus"] != "running"
    assert view["active"]["key"] == key, view["active"]


def test_P8_04_범주_줄_단추는_잘리거나_겹치지_않는다(run):
    for width in (1440, 1100):
        rows = step(run, "t1_categories_%d" % width)
        assert [row for row in rows if row["buttons"]], width
        for row in rows:
            if not row["buttons"]:
                continue          # 배경 범주는 지울 수 없어 단추가 없습니다
            assert row["overlap"] == 0 and row["outside"] == 0 and row["sameLine"], (width, row)
            assert not [b for b in row["buttons"] if b["clipped"]], (width, row)


def test_P8_06_구획_버튼을_키로_바꾸면_초점이_그_무리에_남는다(run):
    before = step(run, "t2_seg_before")
    view = step(run, "t2_seg_after")
    assert view["active"]["inSegmented"] is True, view["active"]
    assert view["active"]["segValue"] and view["active"]["segValue"] != before, view["active"]
