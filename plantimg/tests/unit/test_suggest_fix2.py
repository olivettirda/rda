"""Phase 11 재수정 2차 시험(독립 재확인 지적, 합성 장면만).

- R11-1-N1(V11a-P11V-E1·E2 의 남은 경우): 재수정 1차의 틀 대조('a ≥ T 이고 b < a')는 틀 배경이 글자·티끌·카드 색에
  가까울 때만 갈랐습니다. 흰 스캐너 바탕·파란 종이 틀에서는 글자·티끌·카드·흑미가 틀 배경보다 틀 낟알에 더 가까워
  (b ≥ a) 모두 분석이 말없이 그 물체를 낟알로 쟀습니다. 대조에 틀 사진의 임계값 T' 를 더합니다:
  (2) a ≥ max(T, T') 이거나 (3) b < T'(틀 사진에서라면 배경으로 볼 색)이면 '찍지 못함'.
- V11c-P11V-04: 낟알 없이 라벨만 찍힌 짙은 종이 사진은 점이 라벨 위에 놓여도 'a ≥ T' 가 아니라(라벨이 짙은 종이에서
  멀어 T 가 큼) 갈리지 않았습니다. (3) 이 가릅니다(라벨 색이 틀의 흰 여백에 가까움).
- R11-1-N2: QA 그림 주의 줄의 중간색 줄도 사용자가 뺀 근거 물체를 빼고 다시 셉니다(화면 알림과 같은 수).

재수정 3차(규칙 S2 → S3, docs/DECISIONS.md 재수정 3차 H11)에 고친 기대값: 규칙 S3 은 글자·티끌·카드 사진에서 점을 낟알 위에 놓고,
섞인 사진에서는 색마다 점을 놓습니다. 그래서 '점이 그 물체 위에 놓인다'는 재현은 규칙 S2 가 고르던 표본색과 T(6818fc4
에서 잰 값, S2_PICKS)로 대조 함수(순수 함수)를 봅니다. 흰 바탕 폴더의 모두 분석에서 '찍지 못함'은 섞인 사진(흑미 점이 틀과
다름)과 라벨만 찍힌 사진만 남습니다.
"""

import json
import math
import os
import time

import pytest

from plantimg import export, segment
from plantimg.api import write_image
from plantimg.app import session as SS
from plantimg.segment import SUGGEST_FAIL_TEXT, suggest_samples
from tests.unit import suggest_scenes as S
from tests.unit.p5_helpers import make_client

DPI = 100
AUTO = "자동 제안"


def _template(make):
    """틀 사진에서 자동으로 찍은 점의 (배경색들, 낟알색들, 임계값 T')."""
    tpl = suggest_samples(make()["rgb"])
    assert tpl["ok"]
    p = tpl["points"][-1]
    assert int(make()["grains"][p["y"], p["x"]]) > 0
    bg = [q["rgb"] for q in tpl["points"] if q["category"] == "배경"]
    grain = [q["rgb"] for q in tpl["points"] if q["category"] == "낟알"]
    return bg, grain, tpl["threshold"]


TEMPLATES = {"흰 스캐너 바탕": lambda: S.white_scan(30), "파란 종이 + 흰 여백": lambda: S.blue_paper_margin(30),
             "회색 종이 + 흰 여백": lambda: S.gray_margin(30), "짙은 종이": lambda: S.dark_paper(40)}

# 점이 낟알 아닌 물체나 틀(현미)과 다른 색 낟알(흑미)에 놓이는 사진
WRONG = {"흰 바탕 글자 + 5알": lambda: S.white_scan_label(5), "흰 바탕 티끌 40 + 8알": S.white_scan_specks,
         "흰 바탕 현미 15 + 흑미 15": lambda: S.white_scan_mixed(15, 15),
         "흰 바탕 현미 4 + 흑미 26": lambda: S.white_scan_mixed(4, 26),
         "회색 종이 라벨 + 5알": lambda: S.gray_margin_label(5), "회색 종이 티끌 40 + 8알": S.gray_margin_specks,
         "흰 스캐너 위 회색 카드 셋": S.three_cards, "회색 종이 현미 15 + 흑미 15": lambda: S.gray_margin_mixed(15, 15)}


# 규칙 S2(6818fc4)가 이 사진들에서 고른 낟알 점의 표본색과 그 사진의 임계값 T. 규칙 S3 은 여기에 점을 놓지 않습니다.
S2_PICKS = {"흰 바탕 글자 + 5알": ([25, 24, 25], 36.0701), "흰 바탕 티끌 40 + 8알": ([20, 20, 20], 33.5473),
            "흰 바탕 현미 15 + 흑미 15": ([43, 31, 37], 30.1482), "흰 바탕 현미 4 + 흑미 26": ([44, 31, 37], 36.3536),
            "회색 종이 라벨 + 5알": ([25, 24, 24], 11.7762), "회색 종이 티끌 40 + 8알": ([20, 20, 20], 12.521),
            "흰 스캐너 위 회색 카드 셋": ([60, 68, 73], 33.1188),
            "회색 종이 현미 15 + 흑미 15": ([44, 31, 37], 13.4547)}


def _s2_result(pname):
    """규칙 S2 가 낸 꼴의 결과(낟알 점 하나): 대조 함수가 보는 키('ok', 'points', 'threshold')만."""
    rgb, t = S2_PICKS[pname]
    return {"ok": True, "threshold": t, "points": [{"category": "낟알", "role": "낟알", "x": 0, "y": 0, "rgb": rgb}]}


def _point_on_template_grain(scene, r):
    """낟알 점이 현미(틀과 같은 색 낟알) 위인지."""
    p = r["points"][-1]
    k = int(scene["grains"][p["y"], p["x"]])
    return k > 0 and k < scene.get("first_black", math.inf)


def _old_rule(check):
    """재수정 1차 규칙(a ≥ T 이고 b < a)."""
    return check["to_template_grain"] >= check["threshold"] and check["to_template_background"] < \
        check["to_template_grain"]


@pytest.mark.parametrize("tname", ["흰 스캐너 바탕", "파란 종이 + 흰 여백"])
@pytest.mark.parametrize("pname", list(WRONG))
def test_흰_바탕과_파란_종이_틀에서도_낟알_아닌_물체와_다른_색_낟알_위_점을_가른다(tname, pname):
    r = _s2_result(pname)
    bg, grain, t_tpl = _template(TEMPLATES[tname])
    check = segment.suggest_template_check(r, bg, grain, template_threshold=t_tpl)
    assert check["ok"] is False and check["code"] == "grain_mismatch", (tname, pname, check)
    assert check["template_threshold"] == t_tpl
    assert check["conditions"]["a_ge_both_thresholds"] or check["conditions"]["b_lt_template_threshold"] \
        or check["conditions"]["a_ge_t_and_b_lt_a"]


def test_흰_바탕_틀에서는_재수정_1차_규칙만으로_가르지_못했다():
    """R11-1-N1 의 재현: 흰 바탕 틀에서는 글자·티끌·카드·흑미가 틀 배경보다 틀 낟알에 가까워 b ≥ a 입니다."""
    bg, grain, t_tpl = _template(TEMPLATES["흰 스캐너 바탕"])
    for pname in WRONG:
        check = segment.suggest_template_check(_s2_result(pname), bg, grain, template_threshold=t_tpl)
        assert not _old_rule(check), pname
        assert check["conditions"]["a_ge_t_and_b_lt_a"] is False
        assert check["conditions"]["a_ge_both_thresholds"] is True, (pname, check)


@pytest.mark.parametrize("pname", list(WRONG))
def test_규칙_S3_은_글자_티끌_카드_사진에서_낟알에_점을_놓고_섞인_사진은_색마다_놓는다(pname):
    """재수정 3차: S2 가 낟알 아닌 물체·흑미에 놓던 사진. 한 색 낟알 사진은 틀(현미)과 같은 낟알 점 하나로 대조를 통과하고,
    섞인 사진은 흑미 점이 틀과 달라 '찍지 못함'입니다(현미만 든 틀로는 흑미를 잴 표본이 없음)."""
    scene = WRONG[pname]()
    r = suggest_samples(scene["rgb"])
    grains = [p for p in r["points"] if p["category"] == "낟알"]
    assert r["ok"] and all(scene["grains"][p["y"], p["x"]] > 0 for p in grains), (pname, r["points"])
    mixed = "흑미" in pname
    assert len(grains) == (2 if mixed else 1)
    for tname in ("흰 스캐너 바탕", "파란 종이 + 흰 여백"):
        bg, grain, t_tpl = _template(TEMPLATES[tname])
        check = segment.suggest_template_check(r, bg, grain, template_threshold=t_tpl)
        assert check["ok"] is (not mixed), (pname, tname, check)
        if mixed:
            bad = [c for c in check["points"] if not c["ok"]]
            assert len(bad) == 1 and segment.suggest_template_check(
                dict(r, points=[p for p in r["points"] if p["role"] != bad[0]["role"]]), bg, grain,
                template_threshold=t_tpl)["ok"] is True


@pytest.mark.parametrize("tname", ["흰 스캐너 바탕", "파란 종이 + 흰 여백", "회색 종이 + 흰 여백"])
def test_낟알_없이_라벨만_찍힌_짙은_종이_사진은_라벨_색이_틀_배경에_가까워_가른다(tname):
    scene = S.dark_paper_labels()
    assert scene["n_grains"] == 0
    r = suggest_samples(scene["rgb"])
    p = r["points"][-1]
    assert r["ok"] and scene["others"][p["y"], p["x"]], r["points"]
    bg, grain, t_tpl = _template(TEMPLATES[tname])
    check = segment.suggest_template_check(r, bg, grain, template_threshold=t_tpl)
    # 라벨이 짙은 종이에서 멀어 T 가 커 a < T 입니다(재수정 1차 규칙으로는 통과). 라벨 색은 틀의 흰 여백에 가깝습니다.
    assert check["to_template_grain"] < check["threshold"] and not _old_rule(check)
    assert check["to_template_background"] < t_tpl
    assert check["ok"] is False and check["code"] == "grain_mismatch"
    assert check["conditions"] == {"a_ge_t_and_b_lt_a": False, "a_ge_both_thresholds": False,
                                   "b_lt_template_threshold": True}


def test_짙은_종이_틀이면_라벨만_찍힌_짙은_종이_사진을_가르지_못한다():
    """알려진 한계(SPEC 5.7): 틀도 짙은 종이면 라벨 색이 틀 배경에서 멀고 틀 낟알과의 차이가 T 보다 작습니다."""
    r = suggest_samples(S.dark_paper_labels()["rgb"])
    bg, grain, t_tpl = _template(TEMPLATES["짙은 종이"])
    assert segment.suggest_template_check(r, bg, grain, template_threshold=t_tpl)["ok"] is True


SAME = {"흰 바탕 50알": lambda: S.white_scan(50), "파란 종이 50알": lambda: S.blue_paper_margin(50),
        "회색 종이 12알": lambda: S.gray_margin(12), "회색 종이 80알": lambda: S.gray_margin(80),
        "짙은 종이": S.dark_paper, "검정 종이 + 흰 여백": S.black_paper_margin,
        "흰 종이 + 짙은 덮개 테": S.white_paper_darkframe, "그림자 띠": S.gray_margin_shadowband,
        "큰 비낟알 물체 다섯": S.gray_margin_big_objects, "라벨 + 낟알 30알": lambda: S.gray_margin_label(30),
        "회색 종이 라벨 + 5알": lambda: S.gray_margin_label(5), "흰 스캐너 위 회색 카드 셋": S.three_cards}
# 재수정 3차: '현미 26 + 흑미 4' 는 S3 이 흑미에도 점을 놓아 현미만 든 틀과는 '찍지 못함'이 되어 이 목록에서 뺐습니다
# (test_규칙_S3_은_… 과 test_suggest_fix1). 라벨·카드 사진은 S3 의 점이 현미 위라 이 목록에 더했습니다.


@pytest.mark.parametrize("pname", list(SAME))
def test_같은_낟알이면_어느_틀에서도_대조를_통과한다(pname):
    scene = SAME[pname]()
    r = suggest_samples(scene["rgb"])
    assert r["ok"] and _point_on_template_grain(scene, r)
    for tname, make in TEMPLATES.items():
        bg, grain, t_tpl = _template(make)
        check = segment.suggest_template_check(r, bg, grain, template_threshold=t_tpl)
        assert check["ok"] is True and check["code"] is None, (pname, tname, check)
        assert not any(check["conditions"].values())


def test_틀_임계값을_모르면_a_가_T_이상일_때_가르고_틀_배경_조건은_보지_않는다():
    """손으로 찍은 틀(점에 임계값 기록이 없음)은 T' 를 0 으로 봅니다: (2) 는 a ≥ T, (3) 은 보지 않습니다(더 엄격한 쪽)."""
    bg, grain, _ = _template(TEMPLATES["흰 스캐너 바탕"])
    label = _s2_result("흰 바탕 글자 + 5알")
    check = segment.suggest_template_check(label, bg, grain)
    assert check["ok"] is False and check["template_threshold"] is None
    assert check["conditions"]["a_ge_both_thresholds"] is True
    same = suggest_samples(S.white_scan(50)["rgb"])
    assert segment.suggest_template_check(same, bg, grain)["ok"] is True
    gbg, ggrain, _ = _template(TEMPLATES["회색 종이 + 흰 여백"])
    labels_only = suggest_samples(S.dark_paper_labels()["rgb"])
    check = segment.suggest_template_check(labels_only, gbg, ggrain)
    assert check["ok"] is True and check["conditions"]["b_lt_template_threshold"] is False


@pytest.mark.parametrize("bad", [-1.0, 0.0, float("nan"), float("inf"), True, "16", [16.0]])
def test_틀_임계값이_틀리면_거절한다(bad):
    bg, grain, _ = _template(TEMPLATES["회색 종이 + 흰 여백"])
    r = suggest_samples(S.white_scan(50)["rgb"])
    with pytest.raises((ValueError, TypeError)):
        segment.suggest_template_check(r, bg, grain, template_threshold=bad)


def test_정의_글에_세_조건과_틀_임계값을_적는다():
    d = segment.SUGGEST_TEMPLATE_DEFINITION
    # 재수정 3차: 손으로 찍은 틀의 T' 는 틀 사진에서 규칙으로 셈(R11-2-N2). 그것도 못 얻을 때만 T' = 0
    for words in ("a ≥ T 이고 b < a", "a ≥ max(T, T')", "b < T'", "임계값을 얻지 못하면 T' = 0", "낟알 점마다"):
        assert words in d, words
    assert SUGGEST_FAIL_TEXT["grain_mismatch"] == (
        "이 사진에서 고른 낟알 점의 색이 틀 사진의 낟알 표본색과 많이 다르거나 틀 사진의 배경 표본색에 가까워, "
        "글자·카드·티끌처럼 낟알이 아닌 물체나 색이 다른 낟알을 골랐을 수 있습니다.")


# ---------------------------------------------------------------------------
# 화면 서버: 흰 바탕 폴더의 모두 분석(R11-1-N1 재현 흐름)과 틀 임계값 넘기기(V11c-P11V-04)
# ---------------------------------------------------------------------------

WHITE_FOLDER = (("1 틀 30알.tif", lambda: S.white_scan(30)), ("2 같은 50알.tif", lambda: S.white_scan(50)),
                ("3 글자 5알.tif", lambda: S.white_scan_label(5)), ("4 티끌40 8알.tif", S.white_scan_specks),
                ("5 현미15 흑미15.tif", lambda: S.white_scan_mixed(15, 15)), ("6 회색 카드 셋.tif", S.three_cards),
                ("7 라벨만.tif", S.dark_paper_labels))


@pytest.fixture(scope="module")
def white_folder(tmp_path_factory):
    base = tmp_path_factory.mktemp("흰 바탕 폴더 (합성, 재수정 2차)")
    for name, make in WHITE_FOLDER:
        write_image(str(base / name), make()["rgb"], dpi=DPI)
    return str(base)


@pytest.fixture
def api(tmp_path):
    return make_client(tmp_path)


def _wait_batch(api, batch_id):
    end = time.monotonic() + 240
    while True:
        view = api.get("/api/jobs/" + batch_id).get_json()
        if view["status"] != "running":
            return view
        assert time.monotonic() < end, view
        time.sleep(0.05)


def test_흰_바탕_폴더의_모두_분석은_흑미가_섞인_사진과_라벨만_사진을_찍지_못함으로_돌린다(api, white_folder):
    """재수정 3차에 고친 기대값: 글자·티끌·카드 사진은 S3 이 낟알 위에 점을 놓아 자기 점으로 분석합니다(예전에는 S2 의 점이
    그 물체 위라 '찍지 못함'). 현미·흑미 사진은 흑미 점이 틀(현미)과 달라, 라벨만 사진은 라벨 색이 틀 배경에 가까워
    '찍지 못함'입니다."""
    ids = api.open(white_folder)
    names = {pid: api.session.images[pid].name for pid in ids}
    by_name = {v: k for k, v in names.items()}
    tpl = by_name["1 틀 30알.tif"]
    api.load(tpl)
    resp = api.post("/api/images/%s/suggest-samples" % tpl, {"base_version": api.version(tpl)})
    assert resp.status_code == 202, resp.get_json()
    api.job(resp.get_json()["job_id"])
    tpl_points = [p for c in api.info(tpl)["settings"]["samples"] for p in c["points"]]
    assert tpl_points and all(p["origin"] == AUTO for p in tpl_points)
    t_tpl = tpl_points[0]["threshold"]
    plan = api.get("/api/batch/plan?image_id=%s" % tpl).get_json()
    assert plan["suggest_each"]["default"] is True
    on = plan["suggest_each"]["plan"]
    targets = [x["id"] for x in on["targets"] + on["cannot"]]
    resp = api.post("/api/batch", {"image_id": tpl, "base_version": api.version(tpl), "image_ids": targets,
                                   "suggest_each": True})
    assert resp.status_code == 202, resp.get_json()
    view = _wait_batch(api, resp.get_json()["batch_id"])
    failed = {f["name"]: f for f in view["batch"]["suggest"]["failed"]}
    wrong = ["5 현미15 흑미15.tif", "7 라벨만.tif"]
    assert sorted(failed) == wrong, failed
    # 글자·티끌·카드 사진: 자기 점(낟알 점이 낟알 위)으로 분석해 낟알을 모두 잽니다
    for name, n in (("3 글자 5알.tif", 5), ("4 티끌40 8알.tif", 8), ("6 회색 카드 셋.tif", 15)):
        iid = by_name[name]
        pts = [p for c in api.info(iid)["settings"]["samples"] for p in c["points"]]
        assert pts and all(p["image_id"] == iid and p["origin"] == AUTO for p in pts), name
        assert len(api.result(iid)["rows"]) >= n, name
    assert all(f["code"] == "grain_mismatch" and f["reason"] == SUGGEST_FAIL_TEXT["grain_mismatch"]
               for f in failed.values())
    # 같은 낟알 사진은 자기 점으로, 가른 사진은 틀의 점으로 분석하고 주의를 붙입니다
    same = by_name["2 같은 50알.tif"]
    pts = [p for c in api.info(same)["settings"]["samples"] for p in c["points"]]
    assert pts and all(p["image_id"] == same and p["origin"] == AUTO for p in pts)
    assert "suggest_failed" not in [w["code"] for w in api.result(same)["warnings"]]
    for name in wrong:
        iid = by_name[name]
        pts = [p for c in api.info(iid)["settings"]["samples"] for p in c["points"]]
        assert all(p["image_id"] == tpl for p in pts), name
        [w] = [w for w in api.result(iid)["warnings"] if w["code"] == "suggest_failed"]
        assert w["kind"] == "주의" and w["details"]["code"] == "grain_mismatch"
    # 라벨만 찍힌 사진은 틀 사진의 임계값(T')이 있어야 갈립니다(V11c-P11V-04)
    labels_only = suggest_samples(S.dark_paper_labels()["rgb"])
    tbg = [p["rgb"] for c in api.info(tpl)["settings"]["samples"] if c["background"] for p in c["points"]]
    tgr = [p["rgb"] for c in api.info(tpl)["settings"]["samples"] if not c["background"] for p in c["points"]]
    assert segment.suggest_template_check(labels_only, tbg, tgr)["ok"] is True
    assert segment.suggest_template_check(labels_only, tbg, tgr, template_threshold=t_tpl)["ok"] is False
    # 내보낸 분석 조건에 찍지 못한 까닭이 남습니다
    out = api.done(api.post("/api/export", {}))
    with open(os.path.join(out["folder"], "분석조건.json"), encoding="utf-8") as f:
        rec = json.load(f)
    sug = {im["name"]: im.get("sample_suggestion") for im in rec["images"]}
    assert sug["2 같은 50알.tif"] == {"mode": "each", "ok": True}
    assert all(sug[n]["ok"] is False and sug[n]["code"] == "grain_mismatch" for n in wrong)


def test_틀_점의_임계값은_자동_점에서만_읽는다():
    tpl = suggest_samples(S.gray_margin(30)["rgb"])
    record = segment.suggestion_record(tpl)
    auto = [dict(p, origin=AUTO, **{k: v for k, v in record.items() if k != "origin"}) for p in tpl["points"]]
    samples = [{"name": "배경", "background": True, "points": auto[:-1]},
               {"name": "낟알", "background": False, "points": auto[-1:]}]
    assert SS.template_suggest_threshold(samples) == pytest.approx(tpl["threshold"])
    # 손으로 더 찍은 점(기록 없음)이 있어도 자동 점의 값
    manual = {"rgb": [10, 10, 10], "x": 1, "y": 1, "origin": "사용자"}
    samples2 = [dict(samples[0]), dict(samples[1], points=auto[-1:] + [manual])]
    assert SS.template_suggest_threshold(samples2) == pytest.approx(tpl["threshold"])
    # 손으로만 찍은 틀, 기록이 서로 다른 틀은 None(엄격한 쪽)
    plain = [{"name": "배경", "background": True, "points": [{"rgb": [1, 2, 3], "x": 0, "y": 0}]},
             {"name": "낟알", "background": False, "points": [{"rgb": [9, 9, 9], "x": 2, "y": 2}]}]
    assert SS.template_suggest_threshold(plain) is None
    odd = [dict(samples[0]), dict(samples[1], points=[dict(auto[-1], threshold=tpl["threshold"] + 1.0)])]
    assert SS.template_suggest_threshold(odd) is None
    assert SS.template_suggest_threshold([]) is None


# ---------------------------------------------------------------------------
# R11-1-N2: QA 그림 주의 줄의 중간색 줄도 뺀 물체를 빼고 다시 셉니다
# ---------------------------------------------------------------------------

def _midtone_item(evidence, excluded):
    n = len(evidence)
    w = {"code": "background_midtone_category", "level": "warning",
         "message": "… 이 사진에서는 두 배경 색 사이에 낀 물체가 %d개(번호 %s) 있습니다." % (
             n, ", ".join(str(k) for k in evidence)),
         "advice": "…", "banner": "배경 두 색 사이의 물체 %d개는 배경일 수 있습니다" % n,
         "details": {"evidence_objects": n, "evidence_labels": list(evidence)}}
    objects = [{"label": k, "flags": []} for k in range(1, 11)]
    return {"result": {"warnings": [w], "objects": objects}, "user_excluded": list(excluded), "scale": None}


def test_QA_그림_주의_줄의_중간색_줄은_뺀_근거_물체를_빼고_센다():
    assert export._qa_banner(_midtone_item([3, 5, 7], [])) == ["배경 두 색 사이의 물체 3개는 배경일 수 있습니다"]
    assert export._qa_banner(_midtone_item([3, 5, 7], [5])) == ["배경 두 색 사이의 물체 2개는 배경일 수 있습니다"]
    # 근거가 아닌 물체를 뺀 것은 세지 않습니다
    assert export._qa_banner(_midtone_item([3, 5, 7], [1, 2])) == ["배경 두 색 사이의 물체 3개는 배경일 수 있습니다"]
    # 모두 빼면 그 줄이 없습니다(화면은 '알림'으로 바뀌고 banner 가 빔)
    assert not export._qa_banner(_midtone_item([3, 5, 7], [3, 5, 7]))
    # 결과 dict 의 알림(분석 기록)은 바꾸지 않습니다
    it = _midtone_item([3, 5, 7], [3, 5, 7])
    before = json.dumps(it, ensure_ascii=False, sort_keys=True)
    export._qa_banner(it)
    assert json.dumps(it, ensure_ascii=False, sort_keys=True) == before


@pytest.fixture(scope="module")
def gray_folder(tmp_path_factory):
    base = tmp_path_factory.mktemp("회색 종이 (합성, 재수정 2차)")
    write_image(str(base / "회색 (1).tif"), S.gray_margin(30)["rgb"], dpi=DPI)
    return str(base)


def test_내보낸_QA_그림의_중간색_줄은_화면_알림과_같은_수다(api, gray_folder, monkeypatch):
    seen = []
    orig = export.draw_qa

    def spy(*a, **k):
        seen.append(k.get("banner"))
        return orig(*a, **k)

    monkeypatch.setattr(export, "draw_qa", spy)
    (pid,) = api.open(gray_folder)
    api.load(pid)
    resp = api.post("/api/images/%s/suggest-samples" % pid, {"base_version": api.version(pid)})
    assert resp.status_code == 202, resp.get_json()
    api.job(resp.get_json()["job_id"])
    [w] = [w for w in api.result(pid)["warnings"] if w["code"] == "background_midtone_category"]
    ev = list(w["details"]["evidence_labels"])
    assert len(ev) >= 2
    # 하나를 빼고 내보내면 QA 줄도 n - 1
    resp = api.post("/api/images/%s/edit" % pid, {"action": "exclude", "labels": [ev[0]],
                                                    "base_version": api.version(pid)})
    assert resp.status_code == 200, resp.get_json()
    [screen] = [x for x in api.result(pid)["warnings"] if x["code"] == "background_midtone_category"]
    api.done(api.post("/api/export", {}))
    assert screen["banner"] in seen[-1]
    assert "배경 두 색 사이의 물체 %d개는 배경일 수 있습니다" % len(ev) not in seen[-1]
    # 모두 빼면 화면은 '알림'(banner 없음), QA 줄에도 중간색 줄이 없습니다
    resp = api.post("/api/images/%s/edit" % pid, {"action": "exclude", "labels": ev[1:],
                                                    "base_version": api.version(pid)})
    assert resp.status_code == 200, resp.get_json()
    [screen] = [x for x in api.result(pid)["warnings"] if x["code"] == "background_midtone_category"]
    assert screen["banner"] == "" and screen["kind"] == "알림"
    api.done(api.post("/api/export", {}))
    assert not any("배경 두 색 사이의 물체" in line for line in (seen[-1] or []))


def test_중간색_짧은_글은_엔진_화면_내보내기가_같은_틀이다():
    from plantimg import pipeline
    assert SS.MIDTONE_ENGINE_BANNER == pipeline.MIDTONE_BANNER
    assert pipeline.midtone_banner(3) == "배경 두 색 사이의 물체 3개는 배경일 수 있습니다"
    assert pipeline.midtone_banner(0) is None
