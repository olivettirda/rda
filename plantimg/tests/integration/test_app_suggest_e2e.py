"""Phase 11 화면 흐름 시험: [표본 자동 찍기](P11-D), [제안 값으로 다시 분석](P11-E), [사이에 낀 물체 고르기](P11-F),
모두 분석의 '사진마다 표본 자동 찍기'(P11-G). 실제 서버와 실제 브라우저로 봅니다. 장면은 모두 합성입니다.

본 것(한 폴더, mode 'main')
    - 작은 점이 많은 사진: '작은 물체가 많음' 알림 안에 제안 값 글('제안 값은 1.5 mm²입니다…')과 보조 단추
      [제안 값으로 다시 분석]이 있습니다. 누르면 최소 면적 1.5 mm² 로 다시 분석해 점이 빠지고(낟알 60개) 알림이 사라집니다.
    - 회색 종이 + 흰 여백: 기본 분석(종자 형태)은 물체 하나와 '큰 물체' 알림, 알림 안 [표본 자동 찍기](채우지 않은 단추)입니다.
      누르면 레시피가 '종자 형태(표본색)'으로 바뀌고 배경 둘('배경 1'·'배경 2')·낟알 하나의 점이 찍혀 다시 분석됩니다(기록 한 건
      '표본 자동 찍기'). 표본색 칸의 점 줄에 '자동' 글자가 붙고, 사진 위 점을 확인하라는 글이 보입니다.
    - Ctrl+Z 한 번이면 앞 상태(종자 형태, 물체 하나, 큰 물체 알림)로, Ctrl+Y 로 다시 자동 찍기 뒤로 갑니다.
    - 중간색 알림 안 [사이에 낀 물체 n개 고르기]: 근거 물체(서버 details.evidence_labels)만 고르고, [빼기] 뒤 0개로 꺼집니다.
      낟알 30개가 남습니다. 새로 고쳐도 같습니다.
    - 빈 종이 사진의 [표본 자동 찍기]: 찍지 못하면 '주의' 알림(까닭 + '손으로 찍어 주십시오.')만 보이고 점·판 번호는 그대로입니다.
    - 잎 레시피(잎 변색·병반)에서는 표본색 칸에 [표본 자동 찍기]가 없습니다.
    - (재수정 3.1) 막대 무늬 20줄 + 현미 10알: [표본 자동 찍기]가 점을 찍고 다시 분석한 뒤 '주의' 알림('낟알 점을 찍지 않은
      물체 무리가 있습니다.' + '같은 색 물체 10개' + 한 점 더 찍으라는 권고)이 보이고, [분석]으로 다시 분석하면 거둡니다.
    - (재수정 1차) 백미 + 회색 종이 + 흰 여백: [표본 자동 찍기] 요청이 가는 동안 [빼기]·[되살리기]가 잠기고 Delete 가 빼기
      요청을 보내지 않습니다(V11UI-03). 끝나면 레시피가 바뀌었다는 잠깐 알림이 보이고(V11UI-01), 자동 점으로도 남은 '큰 물체'
      알림에는 [표본 자동 찍기]가 다시 없고 [구멍 메우기]를 끄라는 권고가 있습니다(V11UI-02).
본 것(섞인 폴더, mode 'mixed')
    - 짙은 종이가 앞인 폴더: 처음 [모두 분석](종자 형태)에서 회색 종이 사진에 '큰 물체' 알림 → 회색 종이 하나에서 [표본 자동
      찍기] → [모두 분석] 확인 상자에 '사진마다 표본 자동 찍기'(기본 켬). 끄고 돌리면 모든 사진이 그 사진의 점을 씁니다.
      켜고 돌리면 사진마다 자기 점을 찍고, 찍지 못한 빈 종이 사진은 틀 사진의 점으로 분석하고 '주의'(목록과 알림)를 붙입니다.
    - 새로 고쳐도 같고, 내보낸 결과표의 열은 '종자 형태'로 내보낸 것과 같습니다.

node·Playwright 가 없으면 건너뜁니다. PLANTIMG_REQUIRE_BROWSER=1 이면 건너뛰지 않고 실패합니다.
보고 JSON 과 그림(PNG)을 남기려면 PLANTIMG_E2E_KEEP 에 폴더를 주십시오.
"""

import csv
import json
import os
import subprocess

import pytest

from plantimg.api import write_image
from tests.integration.test_app_e2e import _no_browser, _node_env
from tests.integration.test_app_parts_e2e import PartsServer
from tests.unit import suggest_scenes as S
from tests.unit.test_pipeline_scan_warnings import grains_and_dots_scene

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E2E_JS = os.path.join(ROOT, "tools", "phase11_suggest_e2e.js")
NODE_TIMEOUT = 600
DPI = 100

MAIN = ["작은 점 (1).tif", "회색 종이 (2).tif", "빈 종이 (3).tif", "백미 (4).tif", "막대 (5).tif"]
MIXED = ["짙은 종이 (1).tif", "회색 종이 (2).tif", "회색 종이 (3).tif", "빈 종이 (4).tif"]
N_GRAY = 30            # 'main' 회색 종이 장면의 낟알 수
N_DARK = 40

AUTO = "자동 제안"
SUGGEST_TEXT = "표본 자동 찍기"


def _scenes(mode):
    if mode == "main":
        return [grains_and_dots_scene(60, 200), S.gray_margin(N_GRAY)["rgb"], S.blank()["rgb"],
                S.gray_margin_whiterice(80)["rgb"], S.gray_margin_bars(10, 20)["rgb"]]
    return [S.dark_paper(N_DARK)["rgb"], S.gray_margin(20)["rgb"], S.gray_margin(25, seed=3)["rgb"], S.blank()["rgb"]]


def _run(tmp_path_factory, mode):
    node, env = _node_env()
    if node is None:
        _no_browser(env)
    base = str(tmp_path_factory.mktemp("표본 자동 찍기 (합성) " + mode))
    keep = os.environ.get("PLANTIMG_E2E_KEEP")
    out_dir = os.path.join(os.path.abspath(keep), mode) if keep else os.path.join(base, "보고")
    os.makedirs(out_dir, exist_ok=True)
    folder = os.path.join(base, "스캔 [합성] 사진")
    os.makedirs(folder)
    names = MAIN if mode == "main" else MIXED
    for name, rgb in zip(names, _scenes(mode)):
        write_image(os.path.join(folder, name), rgb, dpi=DPI)
    results = os.path.join(base, "결과")
    my_recipes = os.path.join(base, "내 레시피")
    regions = os.path.join(base, "영역 (시험)", "영역")
    os.makedirs(my_recipes)
    server = PartsServer(results, my_recipes, regions)
    try:
        config = {"mode": mode, "url": server.url, "folder": folder, "names": names,
                  "shots": os.path.join(out_dir, "그림") if keep else None}
        config_path = os.path.join(out_dir, "suggest_config.json")
        report_path = os.path.join(out_dir, "suggest_report.json")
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
            "node_stderr": done.stderr.decode("utf-8", "replace"), "results": results}


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    return _run(tmp_path_factory, "main")


@pytest.fixture(scope="module")
def mixed(tmp_path_factory):
    return _run(tmp_path_factory, "mixed")


def step(run, name):
    if name not in run["steps"]:
        pytest.fail("흐름이 '%s' 걸음까지 가지 못했습니다. 멈춘 곳: %s\n%s"
                    % (name, run["report"]["error"], run["node_stderr"]))
    return run["steps"][name]


def notice(s, code):
    found = [n for n in s["notices"] if n["code"] == code]
    return found[0] if found else None


def codes(s):
    return [w["code"] for w in s["server"]["result"]["warnings"]]


def warning(s, code):
    return [w for w in s["server"]["result"]["warnings"] if w["code"] == code][0]


def all_points(samples):
    return [p for c in samples or [] for p in c["points"]]


def check_secondary(button):
    """알림 안 단추는 보조 단추입니다(채우지 않음, DESIGN 6장: 채운 주 버튼은 한 화면에 하나)."""
    assert button["shown"] and not button["primary"], button
    assert button["background"] != "rgb(1, 127, 151)", "틸블루로 채우지 않습니다"


def check_ran(r):
    assert r["report"]["error"] is None, r["report"]["error"]
    assert r["node_exit"] == 0, r["node_stderr"]
    watch = r["report"]["watch"]
    assert watch["external"] == [] and watch["unexpected"] == [], watch


# ---------------------------------------------------------------------------
# 한 폴더(main)
# ---------------------------------------------------------------------------

def test_흐름이_끝까지_돈다(run):
    check_ran(run)


def test_작은_물체_알림_안의_제안_값으로_다시_분석한다(run):
    a = step(run, "dotsAnalyzed")
    assert a["server"]["result"]["rows"] == 260 and "many_small_objects" in codes(a)
    d = warning(a, "many_small_objects")["details"]
    assert d["suggested_min_area_mm2"] == 1.5 and d["reference_rank"] == 10 and d["reference_area_px"] == 240
    n = notice(a, "many_small_objects")
    assert n["actionNote"] == ("제안 값은 1.5 mm²입니다. 10번째로 큰 물체 넓이의 10분의 1을 유효숫자 두 자리로 내린 값으로, "
                               "낟알을 잃지 않는 아래쪽 값입니다.")
    [b] = n["buttons"]
    assert b["id"] == "notice-min-area-button" and b["text"] == "제안 값으로 다시 분석" and not b["disabled"]
    check_secondary(b)
    assert a["primary"] == ["analyze-button"] or len(a["primary"]) <= 1
    s = step(run, "dotsSuggested")
    # 값은 잰 그대로이고, 입력(최소 면적)만 제안 값이 됩니다. 점 200개가 빠지고 낟알 60개가 남습니다
    assert s["server"]["result"]["rows"] == 60
    assert s["server"]["given"]["min_area_mm2"] == 1.5 and s["minArea"] == "1.5"
    assert "many_small_objects" not in codes(s) and notice(s, "many_small_objects") is None
    assert s["undo"]["title"] == "다시 분석 되돌리기"


def test_큰_물체_알림_안의_표본_자동_찍기(run):
    a = step(run, "grayAnalyzed")
    assert a["photoRecipe"] == "seed_shape" and a["server"]["result"]["rows"] == 1
    assert codes(a) == ["large_object"]
    n = notice(a, "large_object")
    [b] = n["buttons"]
    assert b["id"] == "notice-suggest-button" and b["text"] == SUGGEST_TEXT and not b["disabled"]
    assert "'종자 형태(표본색)'" in b["title"] and "Ctrl+Z" in b["title"]
    check_secondary(b)
    assert len(a["primary"]) <= 1
    assert not a["samples"]["shown"], "종자 형태(자동 임계값)에는 표본색 칸이 없습니다"

    s = step(run, "graySuggested")
    assert s["photoRecipe"] == "seed_shape_samples" and s["recipeId"] == "seed_shape_samples"
    assert s["server"]["recipe"] == "seed_shape_samples" and s["server"]["result"]["recipe"] == "seed_shape_samples"
    samples = s["server"]["samples"]
    assert [(c["name"], c["background"], len(c["points"])) for c in samples] == [("배경", True, 2), ("낟알", False, 1)]
    assert [p["role"] for p in samples[0]["points"]] == ["배경 1", "배경 2"]
    for p in all_points(samples):
        assert p["origin"] == AUTO and p["rule"] == "S3" and p["image_id"] == s["currentId"]
    # 기록 한 건: 되돌리기 설명이 '표본 자동 찍기'
    assert s["undo"]["title"] == "표본 자동 찍기 되돌리기" and not s["undo"]["disabled"]
    # 표본색 칸: [표본 자동 찍기](보조), 확인하라는 글, 점 줄의 '자동' 글자
    assert s["samples"]["shown"] and s["samples"]["suggest"]["shown"] and not s["samples"]["suggest"]["disabled"]
    check_secondary(s["samples"]["suggest"])
    assert s["samples"]["note"].startswith("자동으로 찍은 점입니다. 사진 위 점이 종이·여백과 낟알 위에 있는지")
    assert s["samples"]["selected"] == "배경"
    assert [p["origin"] for p in s["samples"]["points"]] == ["자동 · 배경 1", "자동 · 배경 2"]
    assert [p["text"] for p in s["samples"]["points"]] == ["R %d · G %d · B %d" % tuple(q["rgb"])
                                                          for q in samples[0]["points"]]
    assert all(p["textHeight"] <= 20.5 for p in s["samples"]["points"]), "색 글이 꺾이지 않습니다"
    assert "large_object" not in codes(s) and notice(s, "large_object") is None
    assert len(s["primary"]) <= 1


def test_되돌리기_한_번이면_앞_상태로_다시_하기로_뒤_상태로(run):
    u = step(run, "grayUndo")
    a = step(run, "grayAnalyzed")
    assert u["photoRecipe"] == "seed_shape" and u["server"]["recipe"] == "seed_shape"
    assert u["server"]["result"]["rows"] == 1 and codes(u) == codes(a)
    assert u["server"]["samples"] is None
    assert notice(u, "large_object")["buttons"][0]["id"] == "notice-suggest-button"
    assert u["redo"]["title"] == "표본 자동 찍기 다시 하기"
    # 세션의 지금 레시피는 레시피 바꾸기처럼 되돌리지 않습니다(사진 레시피와 다르다는 안내가 보임)
    assert u["recipeId"] == "seed_shape_samples" and u["mismatch"] != ""
    r = step(run, "grayRedo")
    s = step(run, "graySuggested")
    assert r["photoRecipe"] == "seed_shape_samples" and r["server"]["result"]["rows"] == s["server"]["result"]["rows"]
    assert r["server"]["samples"] == s["server"]["samples"]
    assert r["undo"]["title"] == "표본 자동 찍기 되돌리기"


def test_사이에_낀_물체를_골라_빼면_낟알만_남는다(run):
    s = step(run, "grayRedo")
    w = warning(s, "background_midtone_category")
    evidence = sorted(w["details"]["evidence_labels"])
    n = len(evidence)
    assert n > 0 and s["server"]["result"]["rows"] == N_GRAY + n
    [b] = notice(s, "background_midtone_category")["buttons"]
    assert b["id"] == "notice-midtone-button" and b["text"] == "사이에 낀 물체 %d개 고르기" % n and not b["disabled"]
    check_secondary(b)
    p = step(run, "midtonePicked")
    assert sorted(p["selection"]) == evidence
    assert p["live"] == "두 배경 색 사이에 낀 물체 %d개를 골랐습니다. 빼려면 [빼기]를 누르십시오." % n
    assert p["excludeEnabled"] and p["excludedRows"] == []
    e = step(run, "midtoneExcluded")
    assert e["server"]["result"]["excluded"] == evidence and e["excludedRows"] == evidence
    [b] = notice(e, "background_midtone_category")["buttons"]
    assert b["text"] == "사이에 낀 물체 0개 고르기" and b["disabled"]
    assert b["title"] == "두 배경 색 사이에 낀 물체 가운데 빼지 않은 것이 없습니다."
    assert e["server"]["result"]["rows"] - len(e["server"]["result"]["excluded"]) == N_GRAY


def test_새로_고쳐도_같다(run):
    e = step(run, "midtoneExcluded")
    r = step(run, "reloaded")
    assert r["photoRecipe"] == "seed_shape_samples" and r["server"]["samples"] == e["server"]["samples"]
    assert r["server"]["result"]["excluded"] == e["server"]["result"]["excluded"]
    [b] = notice(r, "background_midtone_category")["buttons"]
    assert b["text"] == "사이에 낀 물체 0개 고르기" and b["disabled"]
    assert [p["origin"] for p in r["samples"]["points"]] == ["자동 · 배경 1", "자동 · 배경 2"]
    assert r["samples"]["note"] != ""
    assert r["undo"]["title"] == e["undo"]["title"] and not r["undo"]["disabled"]


def test_찍지_못하면_알림만_보이고_점과_판_번호는_그대로다(run):
    o = step(run, "blankOpened")
    assert o["photoRecipe"] == "seed_shape_samples" and o["samples"]["suggest"]["shown"]
    f = step(run, "blankFailed")
    assert f["version"] == o["version"] and f["server"]["samples"] == o["server"]["samples"]
    assert f["server"]["status"] == o["server"]["status"] and f["server"]["history"] == o["server"]["history"]
    n = [x for x in f["notices"] if x["source"] == "suggest"]
    assert len(n) == 1 and n[0]["kind"] == "주의"
    assert n[0]["text"] == ("주의 표본을 자동으로 찍지 못했습니다. 사진 전체가 거의 한 색이라 배경과 물체를 가를 임계값을 "
                            "정하지 못했습니다. 손으로 찍어 주십시오.")
    # 이 사진에서 자동으로 찍은 점이 없으므로 확인하라는 글은 없습니다
    assert f["samples"]["note"] == ""


def test_자동_찍기_요청_중에는_빼기가_잠기고_끝나면_레시피가_바뀐_것을_알린다(run):
    """재수정 1차 V11UI-03·V11UI-01. 고치기 전에는 요청 중에도 [빼기]가 켜져 있었고 Delete 가 빼기 요청을 보내 409 였습니다."""
    a = step(run, "whiteAnalyzed")
    assert a["photoRecipe"] == "seed_shape" and "large_object" in codes(a)
    picked = step(run, "whiteRowPicked")
    assert picked["selection"] and picked["excludeEnabled"]
    d = step(run, "whiteSuggestDuring")
    assert "suggest" in d["busy"] and d["selection"] == picked["selection"]
    assert not d["excludeEnabled"] and not d["includeEnabled"]
    done = step(run, "whiteSuggestDone")
    assert done["toast"] == ("표본 3개를 자동으로 찍고 레시피를 '종자 형태(표본색)'으로 바꿔 다시 분석합니다. "
                             "고친 설정(최소 면적 등)은 그대로 둡니다. 사진 위 점을 확인해 주십시오.")
    s = step(run, "whiteSuggested")
    assert s["edits"] == 0, "요청 중 Delete 가 빼기 요청을 보냈습니다"
    assert [n for n in s["notices"] if n["kind"] == "오류"] == []
    assert s["server"]["result"]["excluded"] == []


def test_자동_점으로도_큰_물체가_남으면_표본_자동_찍기를_다시_두지_않는다(run):
    """재수정 1차 V11UI-02. 고치기 전에는 같은 알림이 [표본 자동 찍기]를 다시 권해 되풀이되었습니다."""
    s = step(run, "whiteSuggested")
    assert s["photoRecipe"] == "seed_shape_samples"
    w = warning(s, "large_object")
    assert "[구멍 메우기]를 끄고" in w["advice"]
    n = notice(s, "large_object")
    assert n is not None and n["buttons"] == []
    # 재수정 3차(규칙 S3): 색마다 '낟알 1'·'낟알 2' 를 찍으므로 확인 글이 바뀌었습니다(docs/DECISIONS.md 재수정 3차 H11)
    assert "색마다 '낟알 1'·'낟알 2'처럼 점을 찍습니다." in s["samples"]["note"]
    assert s["samples"]["note"].endswith("틀린 점은 [표본 지우기]로 지우고 손으로 찍어 주십시오.")


def test_잎_레시피에는_표본_자동_찍기가_없다(run):
    s = step(run, "leaf")
    assert s["photoRecipe"] == "leaf_lesion" and s["samples"]["shown"]
    assert not s["samples"]["suggest"]["shown"]
    assert [x for x in s["notices"] if x["source"] == "suggest"] == []
    assert s["noticeActions"] == []


# ---------------------------------------------------------------------------
# 섞인 폴더(mixed)
# ---------------------------------------------------------------------------

def photos_by_name(s):
    return {p["name"]: p for p in s["photos"]}


def own_points(p):
    return all(q["image_id"] == p["id"] and q["origin"] == AUTO for q in all_points(p["samples"]))


def test_섞인_폴더_흐름이_끝까지_돈다(mixed):
    check_ran(mixed)


def test_처음_모두_분석에서_회색_종이_사진에_큰_물체_알림(mixed):
    p1 = step(mixed, "plan1")
    assert p1["batchToggle"] is None and p1["batchSuggest"] is None, "종자 형태(자동 임계값)에는 선택이 없습니다"
    b = photos_by_name(step(mixed, "batch1"))
    assert b[MIXED[0]]["rows"] == N_DARK and b[MIXED[0]]["warnings"] == []
    for name in MIXED[1:3]:
        assert b[name]["recipe"] == "seed_shape" and [w["code"] for w in b[name]["warnings"]] == ["large_object"]


def test_모두_분석_확인_상자의_선택은_기본_켬이고_끄고_켤_수_있다(mixed):
    p = step(mixed, "plan2")
    t = p["batchToggle"]
    assert t == {"checked": "true", "role": "switch", "name": "사진마다 표본 자동 찍기", "disabled": False,
                 "background": t["background"]}
    assert p["batchSuggest"] is True
    assert ("사진마다 표본을 자동으로 찍습니다. 찍지 못한 사진은 이 사진의 표본으로 분석하고 주의를 붙입니다."
            in p["batchPlanLines"])
    off = step(mixed, "plan2Off")
    assert off["batchToggle"]["checked"] == "false" and off["batchSuggest"] is False
    assert "모든 사진을 이 사진의 표본으로 분석합니다." in off["batchPlanLines"]
    assert off["focus"] == "batch-suggest-toggle"


def test_선택을_끄면_모든_사진이_틀_사진의_점을_쓴다(mixed):
    gray = step(mixed, "graySuggested")["currentId"]
    b = photos_by_name(step(mixed, "batchOff"))
    for p in b.values():
        assert p["recipe"] == "seed_shape_samples" and not p["suggest_failed"]
        assert all(q["image_id"] == gray for q in all_points(p["samples"])), p["name"]
        assert "suggest_failed" not in [w["code"] for w in p["warnings"]]
    assert "표본 자동 찍기 실패" not in step(mixed, "batchOff")["batchBox"]


def test_선택을_켜면_사진마다_자기_점을_찍고_못_찍은_사진에_주의를_붙인다(mixed):
    p3 = step(mixed, "plan3")
    assert p3["batchToggle"]["checked"] == "true"
    on = step(mixed, "batchOn")
    b = photos_by_name(on)
    gray = step(mixed, "graySuggested")["currentId"]
    for name in MIXED[:3]:
        assert own_points(b[name]), name
        assert not b[name]["suggest_failed"]
    assert b[MIXED[0]]["rows"] == N_DARK and b[MIXED[0]]["warnings"] == []
    blank = b[MIXED[3]]
    assert blank["suggest_failed"] and all(q["image_id"] == gray for q in all_points(blank["samples"]))
    [w] = [w for w in blank["warnings"] if w["code"] == "suggest_failed"]
    assert w["kind"] == "주의" and w["banner"] == "표본 자동 찍기 실패: 틀 사진의 표본으로 분석했습니다"
    assert "'%s' 사진의 표본으로 분석했습니다" % MIXED[1] in w["advice"]
    assert "표본 자동 찍기 실패 1장(이 사진의 표본으로 분석함)" in on["batchBox"]
    files = {f["name"]: f for f in on["files"]}
    assert files[MIXED[3]]["caution"] == "주의" and "표본 자동 찍기 실패" in files[MIXED[3]]["hidden"]
    assert "표본 자동 찍기 실패" in files[MIXED[3]]["title"]
    assert all(files[n]["caution"] is None for n in MIXED[:3])
    f = step(mixed, "failedPhoto")
    n = notice(f, "suggest_failed")
    assert n is not None and n["kind"] == "주의"


def test_섞인_폴더도_새로_고쳐도_같다(mixed):
    on = photos_by_name(step(mixed, "batchOn"))
    r = step(mixed, "reloaded")
    again = photos_by_name(r)
    for name in MIXED:
        assert again[name]["samples"] == on[name]["samples"] and again[name]["suggest_failed"] == on[name]["suggest_failed"]
    files = {f["name"]: f for f in r["files"]}
    assert files[MIXED[3]]["caution"] == "주의"


def _header(results, last_export):
    folder = last_export["folder"]
    assert os.path.dirname(os.path.abspath(folder)) == os.path.abspath(results)
    with open(os.path.join(folder, "개체별_결과.csv"), encoding="utf-8-sig") as f:
        return next(csv.reader(f))


def test_내보낸_결과표의_열은_종자_형태와_같다(mixed):
    one = _header(mixed["results"], step(mixed, "export1"))
    two = _header(mixed["results"], step(mixed, "export2"))
    assert one == two
    with open(os.path.join(step(mixed, "export2")["folder"], "분석조건.json"), encoding="utf-8") as f:
        record = json.load(f)
    by = {im["name"]: im for im in record["images"]}
    assert by[MIXED[0]]["sample_suggestion"] == {"mode": "each", "ok": True}
    failed = by[MIXED[3]]["sample_suggestion"]
    assert failed["mode"] == "each" and failed["ok"] is False and failed["code"] == "uniform"
    assert failed["template_image"] == MIXED[1]


def test_점_없이_빠지는_낟알_무리는_주의로_보이고_자동_점을_쓰는_동안_남는다(run):
    """재수정 3.1(V3a-R11-3-E3): 막대 무늬가 낟알보다 많으면 점은 막대 위에 놓이고(고를 수 없음), 현미 무리는 '주의'로 알립니다.
    재수정 3.2(R113-N6): 결과의 화면 '주의'(suggest_lost)라 다시 분석해도 남고, 까닭을 '크기가 달라'로 단정하지 않으며,
    막대 위의 낟알 점을 지우라는 권고가 있습니다(예전: 다음 분석에서 거둠, 권고는 점 더하기뿐)."""
    s = step(run, "barsSuggested")
    assert s["photoRecipe"] == "seed_shape_samples" and s["status"] == "analyzed"
    pts = all_points(s["server"]["samples"])
    assert pts and all(p["origin"] == AUTO for p in pts)
    n = notice(s, "suggest_lost")
    assert n is not None and n["kind"] == "주의", s["notices"]
    # 보이는 글 = 제목(QA 그림 주의 줄과 같은 글) + 권고. 무리마다 개수·길이는 [자세히] 안의 글(서버 message)입니다
    assert "자동 찍기가 낟알 점을 찍지 않은 물체 무리가 있습니다" in n["text"], n["text"]
    w = warning(s, "suggest_lost")
    assert "같은 색 물체 10개(길이 중앙값 약 " in w["message"], w["message"]
    assert "자동 찍기가 낟알 점을 찍지 않아 결과에 들지 않았습니다." in w["message"], w["message"]
    assert "크기가 달라" not in n["text"] and "크기가 달라" not in w["message"]
    assert "이 물체가 낟알이면 그 위에 '낟알' 표본을 한 점 더 찍어 주십시오." in n["text"]
    assert "낟알 아닌 물체(라벨 막대·글자 등) 위에 있으면 그 점은 지워 주십시오." in n["text"]
    assert not any(b["primary"] for b in n["buttons"])
    assert "suggest_lost" in codes(s)
    r = step(run, "barsReanalyzed")
    again = notice(r, "suggest_lost")
    assert again is not None and again["text"] == n["text"]
    assert warning(r, "suggest_lost")["message"] == w["message"]
