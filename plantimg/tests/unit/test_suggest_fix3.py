"""Phase 11 재수정 3차 시험(독립 검증 지적, 합성 장면만).

- V11a-P11V-E1(남은 경우): 규칙 S2 는 후보 물체의 다수 색을 낟알 색으로 보아, 글자 조각·카드·검은 티끌·겉겨 조각이
  낟알보다 많은 사진에서 [표본 자동 찍기]가 '고름'(ok)을 내면서 낟알 점을 그 물체 위에 놓았습니다. 규칙 S3 은 같은 색
  물체 무리마다 낟알다움(모양이 고른지: 충실도 중앙값, Phase 10 표시가 없는 몫)과 크기를 보고, 낟알 무리를 고르지 못하면
  실패로 알립니다. 판(카드)처럼 다른 물체를 품은 후보가 무리의 과반이면 그 색을 배경으로 더합니다.
- V11a-P11V-E2: 낟알 색이 둘 이상이면 점이 한 색에만 놓였습니다. 규칙 S3 은 지금까지 고른 표본으로는 배경으로 갈 색의
  낟알 무리마다 점을 더 찍습니다(최대 셋, 역할 '낟알 1'·'낟알 2'…). 종이·여백 색에 가까워 첫 임계값 아래인 낟알(백미)은
  알려진 색을 모두 배경처럼 보고 다시 찾습니다.
- 틀 대조(suggest_template_check)는 이 사진의 낟알 점마다 봅니다. 하나라도 틀과 맞지 않으면 '찍지 못함'입니다.
- R11-2-N2: 틀의 점을 손으로 찍었으면 T' 를 틀 사진의 규칙 임계값으로 채웁니다(예전에는 0 으로 보아 짙은 종이 틀에서
  같은 낟알 회색 종이 사진을 '찍지 못함'으로 돌렸음).
"""

import time

import numpy as np
import pytest

from plantimg import segment
from plantimg.api import write_image
from plantimg.pipeline import analyze_image
from plantimg.segment import SUGGEST_FAIL_TEXT, suggest_samples
from tests.unit import suggest_scenes as S
from tests.unit.p5_helpers import make_client, samples_req

DPI = 100
MM = 25.4 / DPI
AUTO = "자동 제안"


def _grain_points(r):
    return [p for p in r["points"] if p["category"] == "낟알"]


def _found(scene, r):
    """제안 점으로 표본색 분석을 했을 때 그린 낟알 가운데 한 물체가 절반 넘게 덮는 낟알 수."""
    bg = [tuple(p["rgb"]) for p in r["points"] if p["category"] == "배경"]
    gr = [tuple(p["rgb"]) for p in _grain_points(r)]
    res = analyze_image(scene["rgb"], samples={"배경": bg, "낟알": gr}, recipe="종자", mm_per_px=MM, with_color=False)
    lab = res["labels"]
    n = 0
    for g in range(1, scene["n_grains"] + 1):
        m = scene["grains"] == g
        v, c = np.unique(lab[m], return_counts=True)
        j = int(np.argmax(c))
        n += bool(v[j] and c[j] > 0.5 * m.sum())
    return n, [w["code"] for w in res["warnings"]]


# ---------------------------------------------------------------------------
# E1: 낟알 아닌 물체가 낟알보다 많은 사진
# ---------------------------------------------------------------------------

MANY_NOT_GRAIN = {"라벨 글자 + 5알": lambda: S.gray_margin_label(5), "라벨 글자 + 3알": lambda: S.gray_margin_label(3),
                  "흰 스캐너 위 회색 카드 셋": S.three_cards, "검은 티끌 40 + 8알": S.gray_margin_specks,
                  "겉겨 조각 30 + 8알": S.gray_margin_chaff, "흰 바탕 글자 + 5알": lambda: S.white_scan_label(5),
                  "흰 바탕 티끌 40 + 8알": S.white_scan_specks}


@pytest.mark.parametrize("name", list(MANY_NOT_GRAIN))
def test_낟알_아닌_물체가_더_많아도_낟알_점은_낟알_위이고_모든_낟알을_잰다(name):
    scene = MANY_NOT_GRAIN[name]()
    r = suggest_samples(scene["rgb"])
    assert r["ok"], (name, r["reason_code"])
    grains = _grain_points(r)
    assert [p["role"] for p in grains] == ["낟알"], (name, r["points"])
    for p in grains:
        assert scene["grains"][p["y"], p["x"]] > 0, (name, p)
    for p in r["points"]:
        if p["category"] == "배경":
            assert scene["grains"][p["y"], p["x"]] == 0, (name, p)
    found, codes = _found(scene, r)
    assert found == scene["n_grains"], (name, found, codes)
    assert "large_object" not in codes


def test_카드처럼_낟알을_품은_판은_배경으로_더한다():
    scene = S.three_cards()
    r = suggest_samples(scene["rgb"])
    assert r["ok"] and r["n_backgrounds"] == 2
    assert [p["role"] for p in r["points"]] == ["배경 1", "배경 2", "낟알"]
    # 더한 배경(카드 색)의 점은 카드 위입니다
    card = r["points"][1]
    assert scene["others"][card["y"], card["x"]] and scene["grains"][card["y"], card["x"]] == 0
    assert r["boards"] == [r["background_colors"][1]]


def test_낟알다운_무리가_없으면_점을_내지_않고_까닭을_알린다():
    scene = S.white_scan_label(0)
    assert scene["n_grains"] == 0
    r = suggest_samples(scene["rgb"])
    assert r["ok"] is False and r["points"] == [] and r["reason_code"] == "not_grainlike"
    assert r["reason"] == SUGGEST_FAIL_TEXT["not_grainlike"]


# ---------------------------------------------------------------------------
# E2: 색이 섞인 낟알
# ---------------------------------------------------------------------------

# 재수정 3.1(docs/DECISIONS.md H11-12): '현미 40 + 백미 40'·'현미 64 + 백미 16' 은 현미 점 하나로 백미까지 모두 잡히고
# (백미 가장자리 번짐이 현미 표본으로 가 고리가 닫히고 구멍 메우기로 채워짐), 백미 점을 더하면 종이·여백 경계에 낟알만 한
# 조각(84~1102 px)이 7~8개 생기므로 백미 점은 더하지 않습니다('not_needed', 얻음 0 ≤ 해침). 기대값을 '낟알 1·낟알 2' 에서
# '낟알 하나, 모든 낟알을 잼, 백미 점은 까닭과 함께 dropped' 로 바꿨습니다.
MIXED = {"현미 15 + 흑미 15": (lambda: S.gray_margin_mixed(15, 15), "first_black", 2),
         "현미 4 + 흑미 26": (lambda: S.gray_margin_mixed(4, 26), "first_black", 2),
         "현미 26 + 흑미 4": (lambda: S.gray_margin_mixed(26, 4), "first_black", 2),
         "흰 바탕 현미 15 + 흑미 15": (lambda: S.white_scan_mixed(15, 15), "first_black", 2),
         "현미 40 + 백미 40": (lambda: S.gray_margin_two_colors(40, 40), "first_b", 1),
         "현미 64 + 백미 16": (lambda: S.gray_margin_two_colors(64, 16), "first_b", 1),
         "적미 40 + 백미 40": (lambda: S.gray_margin_two_colors(40, 40, S.RED_RICE, S.WHITE_RICE), "first_b", 2)}


@pytest.mark.parametrize("name", list(MIXED))
def test_색이_섞인_낟알은_색마다_점이_놓이고_모든_낟알을_잰다(name):
    make, key, n_points = MIXED[name]
    scene = make()
    r = suggest_samples(scene["rgb"])
    assert r["ok"], (name, r["reason_code"])
    grains = _grain_points(r)
    ids = [int(scene["grains"][p["y"], p["x"]]) for p in grains]
    assert all(k > 0 for k in ids), (name, ids)
    if n_points == 2:
        assert [p["role"] for p in grains] == ["낟알 1", "낟알 2"], (name, r["points"])
        assert sorted(k >= scene[key] for k in ids) == [False, True], (name, ids)
    else:
        assert [p["role"] for p in grains] == ["낟알"], (name, r["points"])
        assert ids[0] < scene[key], (name, ids)
        drop = [d for d in r["dropped"] if d["why"] == "not_needed"]
        assert len(drop) == 1 and drop[0]["gain_px"] <= drop[0]["harm_px"], (name, r["dropped"])
    found, codes = _found(scene, r)
    assert found == scene["n_grains"], (name, found, codes)
    assert "large_object" not in codes


def test_한_색_낟알이면_낟알_점은_하나이고_역할은_낟알이다():
    for scene in (S.gray_margin(12), S.gray_margin(80), S.dark_paper(), S.white_scan(50), S.blue_paper_margin(50)):
        r = suggest_samples(scene["rgb"])
        assert [p["role"] for p in _grain_points(r)] == ["낟알"], scene["name"]


def test_기록에_규칙_S3_과_낟알_점_수를_남긴다():
    r = suggest_samples(S.gray_margin_mixed(15, 15)["rgb"])
    rec = segment.suggestion_record(r)
    assert rec["rule"] == "S3" and rec["n_grains"] == 2
    assert segment.suggestion_record(suggest_samples(S.gray_margin(12)["rgb"]))["n_grains"] == 1


# ---------------------------------------------------------------------------
# 틀 대조: 낟알 점마다
# ---------------------------------------------------------------------------

def _template(make):
    t = suggest_samples(make()["rgb"])
    assert t["ok"]
    return ([p["rgb"] for p in t["points"] if p["category"] == "배경"],
            [p["rgb"] for p in t["points"] if p["category"] == "낟알"], t["threshold"])


def test_틀_대조는_낟알_점마다_보고_하나라도_다르면_찍지_못함이다():
    photo = suggest_samples(S.gray_margin_mixed(4, 26)["rgb"])
    assert len(_grain_points(photo)) == 2
    # 같은 두 색이 든 틀이면 통과
    bg, gr, t = _template(lambda: S.gray_margin_mixed(15, 15))
    check = segment.suggest_template_check(photo, bg, gr, template_threshold=t)
    assert check["ok"] is True and [c["ok"] for c in check["points"]] == [True, True]
    # 현미만 든 틀이면 흑미 점이 걸려 찍지 못함
    bg, gr, t = _template(lambda: S.gray_margin(30))
    check = segment.suggest_template_check(photo, bg, gr, template_threshold=t)
    assert check["ok"] is False and check["code"] == "grain_mismatch"
    roles = {c["role"]: c["ok"] for c in check["points"]}
    black = [p["role"] for p in _grain_points(photo)
             if S.gray_margin_mixed(4, 26)["grains"][p["y"], p["x"]] >= S.gray_margin_mixed(4, 26)["first_black"]]
    assert roles[black[0]] is False and sum(roles.values()) == 1
    # 맨 위 값은 걸린 점의 값입니다
    bad = [c for c in check["points"] if not c["ok"]][0]
    assert check["grain_rgb"] == bad["grain_rgb"] and check["conditions"] == bad["conditions"]


# ---------------------------------------------------------------------------
# R11-2-N2: 손으로 찍은 틀의 T'
# ---------------------------------------------------------------------------

HAND_FOLDER = (("1 짙은 틀.tif", S.dark_paper_bright), ("2 회색 30알.tif", lambda: S.gray_margin(30)),
               ("3 회색 12알.tif", lambda: S.gray_margin(12)), ("4 회색 20알.tif", lambda: S.gray_margin(20)))


@pytest.fixture(scope="module")
def hand_folder(tmp_path_factory):
    base = tmp_path_factory.mktemp("손 틀 폴더 (합성, 재수정 3차)")
    for name, make in HAND_FOLDER:
        write_image(str(base / name), make()["rgb"], dpi=DPI)
    return str(base)


def _wait_batch(api, batch_id):
    end = time.monotonic() + 240
    while True:
        view = api.get("/api/jobs/" + batch_id).get_json()
        if view["status"] != "running":
            return view
        assert time.monotonic() < end, view
        time.sleep(0.05)


def _batch_failed(api, folder, hand):
    ids = api.open(folder)
    names = {pid: api.session.images[pid].name for pid in ids}
    by_name = {v: k for k, v in names.items()}
    tpl = by_name["1 짙은 틀.tif"]
    api.load(tpl)
    resp = api.post("/api/images/%s/suggest-samples" % tpl, {"base_version": api.version(tpl)})
    assert resp.status_code == 202, resp.get_json()
    api.job(resp.get_json()["job_id"])
    pts = [(c["name"], q["x"], q["y"]) for c in api.info(tpl)["settings"]["samples"] for q in c["points"]]
    if hand:
        # 자동 점을 지우고 같은 자리에 손으로 다시 찍습니다(기록 키 없음)
        for c in api.info(tpl)["settings"]["samples"]:
            for _ in range(len(c["points"])):
                assert samples_req(api, tpl, "remove_point", category=c["name"], index=0).status_code == 200
        for name, x, y in pts:
            assert samples_req(api, tpl, "add_point", category=name, x=x, y=y).status_code == 200
        api.analyze(tpl)
        assert all(q.get("origin") != AUTO for c in api.info(tpl)["settings"]["samples"] for q in c["points"])
    plan = api.get("/api/batch/plan?image_id=%s" % tpl).get_json()
    on = plan["suggest_each"]["plan"]
    targets = [x["id"] for x in on["targets"] + on["cannot"]]
    resp = api.post("/api/batch", {"image_id": tpl, "base_version": api.version(tpl), "image_ids": targets,
                                   "suggest_each": True})
    assert resp.status_code == 202, resp.get_json()
    view = _wait_batch(api, resp.get_json()["batch_id"])
    return sorted(f["name"] for f in view["batch"]["suggest"]["failed"])


def test_손으로_찍은_짙은_종이_틀도_자동_점_틀과_같게_회색_종이_같은_낟알_사진을_통과시킨다(tmp_path, hand_folder):
    auto = _batch_failed(make_client(tmp_path / "자동"), hand_folder, hand=False)
    hand = _batch_failed(make_client(tmp_path / "손"), hand_folder, hand=True)
    assert auto == [] and hand == auto, (auto, hand)


def test_틀_정의_글에_손으로_찍은_틀의_T_프라임을_적는다():
    d = segment.SUGGEST_TEMPLATE_DEFINITION
    assert "틀 사진에서 규칙" in d and "낟알 점마다" in d
