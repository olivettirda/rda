"""Phase 11 재수정 1차 시험(독립 검증 지적, 합성 장면만).

- V11a-P11V-E1·E2: 낟알 아닌 물체(글자·카드·티끌)가 낟알보다 많거나 낟알 색이 섞인 사진에서는 규칙 S2 의 낟알 점이 낟알
  아닌 물체나 다른 색 낟알에 놓입니다(한 사진만 보고는 가를 수 없음). 모두 분석의 '사진마다 표본 자동 찍기'는 틀 사진의
  표본색과 대조해(suggest_template_check) 그런 사진을 '찍지 못함'(code 'grain_mismatch')으로 돌리고 틀 표본으로
  분석하며 주의를 붙입니다.
- V11c-P11V-03: 배경 점의 역할 이름은 찾은 차례 번호('배경 1'·'배경 2')입니다('종이'·'여백'이 뒤바뀌어 보이던 문제).
- V11b-V11UI-01: [표본 자동 찍기]가 레시피를 바꿀 때 사용자가 고친 설정(최소 면적 등)과 최소 면적 기록을 그대로 둡니다.
- V11b-V11UI-05: 색 범주 레시피(종자 색 비율)에서는 받지 않습니다(400 suggest_not_seed).
- V11b-V11UI-06: 중간색 알림의 글(개수·번호)을 사용자가 뺀 물체를 빼고 다시 셉니다.
- V11b-V11UI-02: 이 사진에서 자동으로 찍은 점으로도 '큰 물체'가 남으면 [표본 자동 찍기]를 다시 권하지 않고 [구멍 메우기]를
  끄라고 권합니다.
- V11b-V11UI-04: QA 그림 주의 줄에 '표본 자동 찍기 실패' 줄을 넣습니다.
- V11a-P11V-E3: 테두리로 빠진 큰 물체만 있을 때의 화면 권고에 '배경 띠면 넘겨도 됨'을 적습니다.

재수정 3차(규칙 S2 → S3, docs/DECISIONS.md 재수정 3차 H11)에 고친 기대값: S3 은 낟알 아닌 물체가 많은 사진에서 점을 낟알 위에
놓고, 섞인 사진에서는 색마다 점을 놓습니다('낟알 1'·'낟알 2'). 틀 대조가 S2 의 점을 가르던 재현은 S2 가 고르던 표본색과
T(6818fc4 에서 잰 값, S2_PICKS)로 봅니다. 모두 분석의 '찍지 못함' 흐름은 흑미가 섞인 사진(흑미 점이 현미 틀과 다름)으로
봅니다.
"""

import json
import os
import time

import pytest

from plantimg import export, segment
from plantimg.api import write_image
from plantimg.app import session as SS
from plantimg.segment import SUGGEST_FAIL_TEXT, suggest_samples
from tests.unit import suggest_scenes as S
from tests.unit.p5_helpers import make_client, put_recipe
from tests.unit.test_pipeline_scan_warnings import grains_and_dots_scene

DPI = 100
AUTO = "자동 제안"


def _template_colors(make=lambda: S.gray_margin(30)):
    tpl = suggest_samples(make()["rgb"])
    assert tpl["ok"]
    bg = [p["rgb"] for p in tpl["points"] if p["category"] == "배경"]
    grain = [p["rgb"] for p in tpl["points"] if p["category"] == "낟알"]
    return bg, grain


def _on_grain(scene, r):
    p = r["points"][-1]
    return int(scene["grains"][p["y"], p["x"]]) > 0


# ---------------------------------------------------------------------------
# 엔진: 틀 대조(E1·E2)와 역할 이름(V11c-03)
# ---------------------------------------------------------------------------

NOT_GRAIN = {"라벨 글자가 낟알보다 많음": lambda: S.gray_margin_label(5),
             "라벨 글자 + 낟알 세 알": lambda: S.gray_margin_label(3),
             "카드 세 장": S.three_cards,
             "검은 티끌이 낟알보다 많음": S.gray_margin_specks}


# 규칙 S2(6818fc4)가 위 사진들에서 고른 낟알 점의 표본색과 그 사진의 임계값 T(독립 검증 E1 의 재현 값)
S2_PICKS = {"라벨 글자가 낟알보다 많음": ([25, 24, 24], 11.7762), "라벨 글자 + 낟알 세 알": ([25, 26, 26], 6.363),
            "카드 세 장": ([60, 68, 73], 33.1188), "검은 티끌이 낟알보다 많음": ([20, 20, 20], 12.521),
            "현미 15 + 흑미 15": ([44, 31, 37], 13.4547), "현미 4 + 흑미 26": ([43, 31, 37], 5.7663)}


def _s2_result(name):
    rgb, t = S2_PICKS[name]
    return {"ok": True, "threshold": t, "points": [{"category": "낟알", "role": "낟알", "x": 0, "y": 0, "rgb": rgb}]}


@pytest.mark.parametrize("name", list(NOT_GRAIN))
def test_낟알_아닌_물체가_많아도_규칙_S3_의_점은_낟알_위이고_틀_대조를_통과한다(name):
    scene = NOT_GRAIN[name]()
    r = suggest_samples(scene["rgb"])
    assert r["ok"] and _on_grain(scene, r), (name, r["points"])
    for make in (lambda: S.gray_margin(30), lambda: S.dark_paper(40)):
        bg, grain = _template_colors(make)
        assert segment.suggest_template_check(r, bg, grain)["ok"] is True, name


@pytest.mark.parametrize("name", list(NOT_GRAIN))
def test_규칙_S2_가_낟알_아닌_물체에_놓던_점은_틀_대조가_가른다(name):
    r = _s2_result(name)
    bg, grain = _template_colors()
    check = segment.suggest_template_check(r, bg, grain)
    assert check["ok"] is False and check["code"] == "grain_mismatch", (name, check)
    assert check["to_template_grain"] >= check["threshold"] == r["threshold"]
    assert check["to_template_background"] < check["to_template_grain"]
    # 틀이 짙은 종이 사진이어도 같습니다
    bg2, grain2 = _template_colors(lambda: S.dark_paper(40))
    assert segment.suggest_template_check(r, bg2, grain2)["ok"] is False


GRAIN_SCENES = {"회색 종이 12알": lambda: S.gray_margin(12), "회색 종이 80알": lambda: S.gray_margin(80),
                "짙은 종이": S.dark_paper, "검정 종이 + 흰 여백": S.black_paper_margin,
                "흰 종이 + 짙은 덮개 테": S.white_paper_darkframe, "그림자 띠": S.gray_margin_shadowband,
                "큰 비낟알 물체 다섯": S.gray_margin_big_objects, "라벨 + 낟알 30알": lambda: S.gray_margin_label(30)}
# 재수정 3차: '현미 26 + 흑미 4' 는 S3 이 흑미에도 점을 놓아 현미 틀과 '찍지 못함'이 되어 아래 섞인 사진 시험으로 옮겼습니다.


@pytest.mark.parametrize("name", list(GRAIN_SCENES))
def test_틀과_같은_낟알이면_대조를_통과한다(name):
    scene = GRAIN_SCENES[name]()
    r = suggest_samples(scene["rgb"])
    assert r["ok"] and _on_grain(scene, r)
    for make in (lambda: S.gray_margin(30), lambda: S.dark_paper(40)):
        bg, grain = _template_colors(make)
        check = segment.suggest_template_check(r, bg, grain)
        assert check["ok"] is True and check["code"] is None, (name, check)
        assert check["to_template_grain"] < check["threshold"]


def test_섞인_사진은_색마다_점이_놓이고_현미_틀과는_흑미_점이_달라_찍지_못함이다():
    """E2(색이 섞인 낟알), 재수정 3차: S3 은 현미·흑미에 점을 하나씩 놓습니다. 틀(현미만)과 대조하면 흑미 점이 틀과 달라
    '찍지 못함'입니다(현미 표본만으로 분석하면 흑미를 잃으므로). 두 색이 든 틀과는 통과합니다. S2 가 흑미에 놓던 점도
    현미 틀과의 대조가 가릅니다."""
    mixed_tpl = _template_colors(lambda: S.gray_margin_mixed(15, 15))
    for name, scene in (("현미 15 + 흑미 15", S.gray_margin_mixed(15, 15)), ("현미 4 + 흑미 26", S.gray_margin_mixed(4, 26)),
                        ("현미 26 + 흑미 4", S.gray_margin_mixed(26, 4))):
        r = suggest_samples(scene["rgb"])
        grains = [p for p in r["points"] if p["category"] == "낟알"]
        ids = [int(scene["grains"][p["y"], p["x"]]) for p in grains]
        assert r["ok"] and [p["role"] for p in grains] == ["낟알 1", "낟알 2"]
        assert sorted(k >= scene["first_black"] for k in ids) == [False, True] and min(ids) > 0
        bg, grain = _template_colors()
        check = segment.suggest_template_check(r, bg, grain)
        assert check["ok"] is False and check["code"] == "grain_mismatch", name
        assert segment.suggest_template_check(r, *mixed_tpl)["ok"] is True, name
        if name in S2_PICKS:
            assert segment.suggest_template_check(_s2_result(name), bg, grain)["ok"] is False


def test_틀_표본이_없으면_대조하지_않는다():
    r = suggest_samples(S.gray_margin_label(5)["rgb"])
    for bg, grain in (([], [[162, 143, 114]]), ([[59, 68, 72]], []), ([], [])):
        check = segment.suggest_template_check(r, bg, grain)
        assert check["ok"] is True and check["to_template_grain"] is None and check["to_template_background"] is None
    with pytest.raises(ValueError):
        segment.suggest_template_check(suggest_samples(S.blank()["rgb"]), [[0, 0, 0]], [[1, 1, 1]])


def test_대조_실패_글은_고정_글이다():
    # 재수정 2차(R11-1-N1): 틀 임계값 조건을 더해 '많이 다르고 … 더 가까워' → '많이 다르거나 … 가까워'(DECISIONS G11-1)
    assert SUGGEST_FAIL_TEXT["grain_mismatch"] == (
        "이 사진에서 고른 낟알 점의 색이 틀 사진의 낟알 표본색과 많이 다르거나 틀 사진의 배경 표본색에 가까워, "
        "글자·카드·티끌처럼 낟알이 아닌 물체나 색이 다른 낟알을 골랐을 수 있습니다.")


def test_배경_점의_역할은_찾은_차례_번호다():
    r = suggest_samples(S.gray_margin(12)["rgb"])
    assert [(p["category"], p["role"]) for p in r["points"]] == [("배경", "배경 1"), ("배경", "배경 2"),
                                                                 ("낟알", "낟알")]
    r = suggest_samples(S.dark_paper()["rgb"])
    assert [p["role"] for p in r["points"]] == ["배경 1", "낟알"]


# ---------------------------------------------------------------------------
# 화면 서버
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def scenes(tmp_path_factory):
    base = tmp_path_factory.mktemp("장면 (합성, 재수정 1차)")
    out = {}
    for name, rgb in (("회색 (1).tif", S.gray_margin(30)["rgb"]), ("짙은 (2).tif", S.dark_paper(40)["rgb"]),
                      ("라벨 (3).tif", S.gray_margin_label(5)["rgb"]), ("카드 (4).tif", S.three_cards()["rgb"]),
                      ("티끌 (5).tif", S.gray_margin_specks()["rgb"]), ("회색 (6).tif", S.gray_margin(20)["rgb"]),
                      ("점 (7).tif", grains_and_dots_scene(60, 200)),
                      ("백미 (8).tif", S.gray_margin_whiterice(80)["rgb"]),
                      ("흑미 (9).tif", S.gray_margin_mixed(4, 26)["rgb"])):
        path = str(base / name)
        write_image(path, rgb, dpi=DPI)
        out[name] = path
    return out


@pytest.fixture
def api(tmp_path):
    return make_client(tmp_path)


def _open(api, scenes, *names):
    return api.open(*[scenes[n] for n in names])


def _suggest(api, pid):
    resp = api.post("/api/images/%s/suggest-samples" % pid, {"base_version": api.version(pid)})
    assert resp.status_code == 202, resp.get_json()
    api.job(resp.get_json()["job_id"])
    return resp.get_json()


def _wait_batch(api, batch_id):
    end = time.monotonic() + 180
    while True:
        view = api.get("/api/jobs/" + batch_id).get_json()
        if view["status"] != "running":
            return view
        assert time.monotonic() < end, view
        time.sleep(0.05)


def test_모두_분석의_사진마다_찍기는_틀과_다른_낟알_점을_찍지_못함으로_돌린다(api, scenes):
    """재수정 3차에 고친 기대값: 라벨·카드·티끌 사진은 S3 이 낟알 위에 점을 놓아 자기 점으로 분석합니다(예전에는 S2 의 점이
    그 물체 위라 '찍지 못함'). 흑미가 섞인 사진은 흑미 점이 틀(현미)과 달라 '찍지 못함'입니다."""
    order = ("회색 (6).tif", "짙은 (2).tif", "라벨 (3).tif", "카드 (4).tif", "티끌 (5).tif", "회색 (1).tif", "흑미 (9).tif")
    ids = _open(api, scenes, *order)
    tpl = ids[0]
    api.load(tpl)
    _suggest(api, tpl)
    plan = api.get("/api/batch/plan?image_id=%s" % tpl).get_json()
    on = plan["suggest_each"]["plan"]
    targets = [x["id"] for x in on["targets"] + on["cannot"]]
    resp = api.post("/api/batch", {"image_id": tpl, "base_version": api.version(tpl), "image_ids": targets,
                                   "suggest_each": True})
    assert resp.status_code == 202, resp.get_json()
    view = _wait_batch(api, resp.get_json()["batch_id"])
    reason = SUGGEST_FAIL_TEXT["grain_mismatch"]
    names = dict(zip(ids, order))
    mixed = ids[6]
    assert view["batch"]["suggest"] == {"each": True, "failed": [
        {"id": mixed, "name": names[mixed], "code": "grain_mismatch", "reason": reason}]}
    # 낟알 점이 낟알 위인 사진은 자기 점(라벨·카드·티끌 사진도), 가른 사진은 틀의 점(현미 색)으로 분석하고 주의
    for iid, n in ((ids[1], 40), (ids[2], 5), (ids[3], 15), (ids[4], 8), (ids[5], 30)):
        pts = [p for c in api.info(iid)["settings"]["samples"] for p in c["points"]]
        assert pts and all(p["image_id"] == iid and p["origin"] == AUTO for p in pts), names[iid]
        assert len(api.result(iid)["rows"]) >= n, names[iid]
    pts = [p for c in api.info(mixed)["settings"]["samples"] for p in c["points"]]
    assert all(p["image_id"] == tpl for p in pts)
    [w] = [w for w in api.result(mixed)["warnings"] if w["code"] == "suggest_failed"]
    assert w["kind"] == "주의" and w["banner"] == SS.SUGGEST_BATCH_FAILED_BANNER
    assert w["message"] == SS.SUGGEST_BATCH_FAILED_MESSAGE % reason
    assert w["details"]["code"] == "grain_mismatch"
    briefs = {img["id"]: img for img in api.get("/api/state").get_json()["images"]}
    assert briefs[mixed]["suggest_failed"] is True
    assert all(briefs[i].get("suggest_failed") is not True for i in ids[1:6])
    # 내보내기 기록과 QA 그림 주의 줄(V11UI-04)
    out = api.done(api.post("/api/export", {}))
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        rec = json.load(f)
    by = {im["name"]: im for im in rec["images"]}
    failed = by["흑미 (9).tif"]["sample_suggestion"]
    assert failed["ok"] is False and failed["code"] == "grain_mismatch" and failed["template_image"] == "회색 (6).tif"
    assert by["짙은 (2).tif"]["sample_suggestion"] == {"mode": "each", "ok": True}
    assert by["라벨 (3).tif"]["sample_suggestion"] == {"mode": "each", "ok": True}


def test_QA_그림_주의_줄에_표본_자동_찍기_실패를_적는다():
    base = {"result": {"warnings": [], "objects": []}, "user_excluded": [], "scale": None}
    assert not export._qa_banner(base)
    ok = dict(base, sample_suggestion={"mode": "each", "ok": True})
    assert not export._qa_banner(ok)
    failed = dict(base, sample_suggestion={"mode": "each", "ok": False, "code": "uniform", "reason": "까닭",
                                           "template_image": "틀.tif"})
    assert export._qa_banner(failed) == [export.SUGGEST_FAILED_QA_BANNER]
    assert export.SUGGEST_FAILED_QA_BANNER == SS.SUGGEST_BATCH_FAILED_BANNER


def test_자동_찍기는_고친_설정과_최소_면적_기록을_그대로_둔다(api, scenes):
    (pid,) = _open(api, scenes, "점 (7).tif")
    api.load(pid)
    api.analyze(pid)
    api.analyze(pid, min_area_suggestion=True)
    api.analyze(pid, settings={"split": False})
    before = api.session.images[pid].settings
    assert before["given"] == {"min_area_mm2": 1.5, "split": False} and before.get("min_area_origin")
    _suggest(api, pid)
    after = api.session.images[pid].settings
    assert after["recipe"] == "seed_shape_samples"
    assert after["given"] == before["given"] and after["min_area_origin"] == before["min_area_origin"]
    r = api.result(pid)
    assert len(r["rows"]) == 60 and "many_small_objects" not in [w["code"] for w in r["warnings"]]
    # 되돌리기 한 번이면 앞 레시피·설정
    assert api.post("/api/images/%s/undo" % pid, {"base_version": api.version(pid)}).status_code in (200, 202)
    for _ in range(200):
        if api.session.images[pid].settings.get("recipe") == "seed_shape":
            break
        time.sleep(0.05)
    assert api.session.images[pid].settings["given"] == before["given"]


def test_종자_색_비율_레시피에서는_받지_않는다(api, scenes):
    (pid,) = _open(api, scenes, "회색 (1).tif")
    assert put_recipe(api, "seed_color", pid).status_code == 200
    api.load(pid)
    before = api.info(pid)
    resp = api.post("/api/images/%s/suggest-samples" % pid, {"base_version": api.version(pid)})
    assert resp.status_code == 400 and resp.get_json()["error"]["code"] == "suggest_not_seed"
    assert resp.get_json()["error"]["message"] == SS.TEXT["suggest_not_seed"][0]
    assert api.info(pid) == before
    views = {r["id"]: r for r in api.get("/api/state").get_json()["recipes"]}
    assert views["seed_color"]["with_color"] is True and views["seed_shape"]["with_color"] is False


def _midtone(warnings):
    found = [w for w in warnings if w["code"] == "background_midtone_category"]
    return found[0] if found else None


def test_중간색_알림의_글은_뺀_물체를_빼고_다시_센다(api, scenes):
    (pid,) = _open(api, scenes, "회색 (1).tif")
    api.load(pid)
    _suggest(api, pid)
    w = _midtone(api.result(pid)["warnings"])
    ev = list(w["details"]["evidence_labels"])
    n = len(ev)
    assert n >= 2 and w["banner"] == "배경 두 색 사이의 물체 %d개는 배경일 수 있습니다" % n
    # 하나를 빼면 n - 1
    resp = api.post("/api/images/%s/edit" % pid, {"action": "exclude", "labels": [ev[0]],
                                                    "base_version": api.version(pid)})
    assert resp.status_code == 200, resp.get_json()
    [m] = [x for x in resp.get_json()["mark_warnings"] if x["code"] == "background_midtone_category"]
    assert m["banner"] == "배경 두 색 사이의 물체 %d개는 배경일 수 있습니다" % (n - 1)
    rest = ", ".join(str(k) for k in ev[1:])
    assert ("이 사진에서는 두 배경 색 사이에 낀 물체가 %d개(번호 %s) 있습니다." % (n - 1, rest)) in m["message"]
    assert "뺀 물체 1개(번호 %d)는 세지 않았습니다." % ev[0] in m["message"]
    assert m["details"]["evidence_labels"] == ev and m["details"]["excluded_labels"] == [ev[0]]
    assert _midtone(api.result(pid)["warnings"]) == m
    # 모두 빼면 banner 가 없어 '알림'
    resp = api.post("/api/images/%s/edit" % pid, {"action": "exclude", "labels": ev[1:],
                                                    "base_version": api.version(pid)})
    [m] = [x for x in resp.get_json()["mark_warnings"] if x["code"] == "background_midtone_category"]
    assert m["banner"] == "" and m["kind"] == "알림"
    assert ("두 배경 색 사이에 낀 물체 %d개(번호 %s)를 모두 뺐습니다." % (n, ", ".join(str(k) for k in ev))) in m["message"]
    assert _midtone(api.result(pid)["warnings"]) == m
    # 되살리면 분석 때 글 그대로
    resp = api.post("/api/images/%s/edit" % pid, {"action": "include", "labels": ev,
                                                    "base_version": api.version(pid)})
    [m] = [x for x in resp.get_json()["mark_warnings"] if x["code"] == "background_midtone_category"]
    assert m == w


def test_자동_점으로도_큰_물체가_남으면_구멍_메우기를_끄라고_권한다(api, scenes):
    (pid,) = _open(api, scenes, "백미 (8).tif")
    api.load(pid)
    api.analyze(pid)
    [w0] = [w for w in api.result(pid)["warnings"] if w["code"] == "large_object"]
    assert not w0.get("own_suggested")
    _suggest(api, pid)
    r = api.result(pid)
    [w] = [w for w in r["warnings"] if w["code"] == "large_object"]
    assert w["own_suggested"] is True
    assert SS.LARGE_AFTER_SUGGEST_ADVICE in w["advice"]
    assert "배경 표본에 물체 둘레의 종이 색을 찍었는지" not in w["advice"]
    # 권고대로 [구멍 메우기]를 끄면 큰 물체가 없습니다
    api.analyze(pid, settings={"fill": False})
    r2 = api.result(pid)
    assert "large_object" not in [x["code"] for x in r2["warnings"]]
    assert len(r2["rows"]) >= 80


def test_테두리로_빠진_큰_물체만_있으면_배경_띠일_때_넘겨도_된다고_적는다():
    assert SS.LARGE_EDGE_ONLY_SENTENCE == (
        "[뺀 물체 보기]를 켜고 '테두리' 표시가 붙은 큰 물체를 확인해 주십시오. 그 물체가 스캐너 유리나 종이 밖 여백 같은 "
        "배경 띠이고 번호가 붙은 물체가 낟알이면 결과는 맞으니 이 알림은 넘겨도 됩니다.")
