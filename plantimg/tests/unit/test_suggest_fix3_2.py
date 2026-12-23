"""Phase 11 재수정 3.2 시험(독립 재확인 R113-N1~N6·V3a-R11-3-E5 지적, 합성 장면만).

- N1: 낟알 한쪽에 붙은 그림자가 '고른 낟알에 닿는 다른 색 부분'으로 덧붙여져 '낟알 2' 가 그림자 위에 놓이고 낟알마다
  그림자까지 재었습니다(넓이 약 1.45 배, 주의 없음). 낟알에 닿는 무리는 작은 쪽이 큰 쪽의 볼록 껍질 안에 과반이 들 때
  (낟알의 눈·반점·병반처럼 한 물체 안)만 두 색 낟알의 부분으로 봅니다. 껍질 밖에 붙은 무리(그림자)는 더하지 않고 '빠지는
  무리' 알림도 내지 않습니다.
- N3·E5: 작은 반점이 둘 이상인 낟알·점이 여럿인 콩은 반점 하나하나가 '품은 조각' 기준보다 작아 제 색 꼴에 구멍이 남아
  충실도가 낮아져 'not_grainlike' 가 됐습니다. 제 색 꼴의 구멍 가운데 과반이 물체 픽셀(배경색들과 T 넘게 다름)인 것은
  메워 모양을 잽니다(글자 'O' 의 속처럼 배경색이 보이는 구멍은 그대로).
- N2: 손으로 고친 틀(규칙 점이 막대 위라 손으로 바탕·낟알을 찍음) + 사진마다 찍기에서, 막대 색이 손 표본으로 낟알 쪽에
  들어 대조 기준색에 더해졌고, 같은 꼴 사진의 막대 위 점이 대조를 넘겨 낟알 0개로 분석됐습니다. 규칙 점의 무리가 손
  낟알 표본이 드는 무리(가장 가까운 무리 색)와 같을 때만 더합니다. 틀 사진 자신은 사진마다 찍기에서도 틀 표본 그대로
  둡니다(손으로 고친 점을 자동 점으로 덮어쓰지 않음).
- N5: 둘째·셋째 낟알 점(색이 다른 낟알 무리)은 틀 표본으로 분류하면 배경에 드는 경우(조건 (1))에만 틀과 맞지 않다고
  봅니다. 틀 표본으로도 낟알에 드는 색(녹색빛 낟알 등)은 그 사진의 점으로 분석해도 잃는 낟알이 없습니다.
"""

import time

import cv2
import numpy as np
import pytest

from plantimg import segment
from plantimg.api import write_image
from plantimg.pipeline import analyze_image
from plantimg.segment import sample_color, suggest_samples
from tests.unit import suggest_scenes as S
from tests.unit.p5_helpers import make_client, samples_req

DPI = 200
MM = 25.4 / DPI
AUTO = "자동 제안"


def _grain_points(r):
    return [p for p in r["points"] if p["category"] == "낟알"]


def _measure(scene, r=None, bg=None, gr=None):
    """표본으로 분석: (물체 수, 그린 낟알 가운데 한 물체와 IoU ≥ 0.9 인 낟알 수, 경고 code 목록)."""
    if r is not None:
        bg = [tuple(p["rgb"]) for p in r["points"] if p["category"] == "배경"]
        gr = [tuple(p["rgb"]) for p in _grain_points(r)]
    res = analyze_image(scene["rgb"], samples={"배경": [tuple(c) for c in bg], "낟알": [tuple(c) for c in gr]},
                        recipe="종자", mm_per_px=MM, with_color=False)
    lab = res["labels"]
    good = 0
    for g in range(1, scene["n_grains"] + 1):
        m = scene["grains"] == g
        v, c = np.unique(lab[m], return_counts=True)
        j = int(np.argmax(c))
        if v[j]:
            o = lab == v[j]
            good += float((o & m).sum()) >= 0.9 * float((o | m).sum())
    return len(res["rows"]), good, [w["code"] for w in res["warnings"]]


def _on(scene, r):
    """낟알 점마다 'g'(낟알 위) / 'o'(낟알 아닌 물체 위) / 'b'(배경 위)."""
    return "".join("g" if scene["grains"][p["y"], p["x"]] else ("o" if scene["others"][p["y"], p["x"]] else "b")
                   for p in _grain_points(r))


# ---------------------------------------------------------------------------
# N1: 낟알 밖에 붙은 그림자는 낟알의 부분이 아님
# ---------------------------------------------------------------------------

SHADOWS = {"흰 바탕 옅은 그림자 8 px": lambda: S.white_shadowed(),
           "흰 바탕 중간 그림자 8 px": lambda: S.white_shadowed(shade=S.SHADE_MID),
           "흰 바탕 옅은 그림자 12 px": lambda: S.white_shadowed(d=12),
           "흰 바탕 옅은 그림자 5 px": lambda: S.white_shadowed(d=5),
           "회색 종이 짙은 그림자 8 px": lambda: S.gray_shadowed()}


@pytest.mark.parametrize("name", list(SHADOWS))
def test_낟알에_붙은_그림자에는_낟알_점을_놓지_않고_낟알만_잰다(name):
    scene = SHADOWS[name]()
    r = suggest_samples(scene["rgb"])
    assert r["ok"], (name, r["reason_code"])
    assert set(_on(scene, r)) == {"g"}, (name, r["points"])
    n, good, _ = _measure(scene, r)
    assert (n, good) == (40, 40), name
    # 그림자 무리는 '낟알 밖에 붙음' 으로 버린 점에 남고, 빠지는 낟알 무리로 알리지 않습니다
    assert any(d["why"] == "outside" for d in r["dropped"]), r["dropped"]
    assert r["lost"] == []


def test_콩_눈처럼_한_물체_안의_다른_색_부분은_계속_덧붙인다():
    """N1 고침의 지킴: 흰 바탕 콩은 첫 무리가 눈이고 크림색 몸통이 다시 찾기의 닿는 무리입니다(눈이 몸통 껍질 안)."""
    scene = S.eyed_beans(30, 0.6, paper=False)
    r = suggest_samples(scene["rgb"])
    assert r["ok"] and _on(scene, r) == "gg", r["points"]
    n, good, _ = _measure(scene, r)
    assert (n, good) == (30, 30)


# ---------------------------------------------------------------------------
# N3·E5: 작은 반점이 여럿인 낟알
# ---------------------------------------------------------------------------

SPOTTED = {"반점 둘 현미": lambda: S.gray_margin_multi_spotted(30, 2), "반점 셋 현미": lambda: S.gray_margin_multi_spotted(30, 3),
           "점 여섯 콩": lambda: S.speckled_beans(30, 6),
           # 장축 위 반점 둘. 0.6 은 반점마다 품은 조각이라 판으로 벗겨졌다가 되돌림(판 벗기기 되돌림)
           "장축 반점 둘 0.4": lambda: S.gray_margin_pecky_pair(30, 0.4),
           "장축 반점 둘 0.6": lambda: S.gray_margin_pecky_pair(30, 0.6)}


@pytest.mark.parametrize("name", list(SPOTTED))
def test_작은_반점이_여럿인_낟알도_낟알다운_무리로_보아_모든_낟알을_잰다(name):
    scene = SPOTTED[name]()
    r = suggest_samples(scene["rgb"])
    assert r["ok"], (name, r["reason_code"], r["clusters"])
    assert set(_on(scene, r)) == {"g"}, (name, r["points"])
    # 물체 수는 보지 않습니다: 회색 종이와 흰 여백 경계의 중간색 픽셀 몇 개가 물체로 잡힐 수 있습니다(주의
    # 'background_midtone_category' 로 알림, 이 장면 꼴의 앞 시험과 같음)
    n, good, _ = _measure(scene, r)
    assert good == 30, (name, n, good)


def test_판을_벗기고_낟알다운_무리가_없으면_되돌리고_카드_위_낟알은_그대로_벗긴다():
    r = suggest_samples(S.gray_margin_pecky_pair(30, 0.6)["rgb"])
    assert r["ok"] and r["boards"] == [], r["boards"]
    # 지킴: 카드 위 낟알(재수정 3차 장면)은 카드가 계속 판으로 벗겨지고 점은 낟알 위입니다
    scene = S.three_cards()
    r = suggest_samples(scene["rgb"])
    assert r["ok"] and len(r["boards"]) == 1 and set(_on(scene, r)) == {"g"}


def test_크기가_다른_색_낟알_무리를_잃으면_알림의_개수는_잃은_낟알_수():
    """N4(지킴): 가는 현미 60 + 둥근 흑미 20(평균 폭이 25 % 넘게 다름). 흑미는 현미 표본으로 배경에 들어 점이 놓이지 않고
    (스티커·막대와 가를 수 없음) 알림이 잃은 흑미 수를 적습니다. 이 장면은 흑미 후보가 모두 무리에 들어 예전 판에서도 20 이고,
    후보 수가 잃은 수보다 작던 경우(조각난 흑미)는 저장소 밖 검증자 장면으로 확인했습니다(7 → 20, docs/DECISIONS.md H11-21)."""
    scene = S.gray_margin_two_shapes()
    r = suggest_samples(scene["rgb"])
    assert r["ok"] and _on(scene, r) == "g"
    [lost] = r["lost"]
    assert lost["n"] == 20 and lost["n_covered"] == 0


@pytest.mark.parametrize("n_a,n_b", [(40, 40), (60, 20)])
def test_크기가_다르지만_이미_낟알로_잡히는_색의_낟알에는_점을_더해_낟알_전체를_잰다(n_a, n_b):
    """N4: 가는 현미 + 둥근 적미(평균 폭이 25 % 넘게 다름). 적미는 현미 표본으로도 물체가 되지만 가장자리가 배경으로 가
    작게 재였습니다(IoU 0.63 까지). 지금 표본으로 그 무리가 낟알로 덮이면 크기를 견주지 않고 덧붙임 판정으로 넘깁니다."""
    scene = S.gray_margin_two_shapes(n_a, n_b, S.RED_RICE)
    r = suggest_samples(scene["rgb"])
    assert r["ok"] and set(_on(scene, r)) == {"g"} and len(r["grain_colors"]) == 2, r["points"]
    assert r["lost"] == []
    n, good, _ = _measure(scene, r)
    assert (n, good) == (n_a + n_b, n_a + n_b)


# ---------------------------------------------------------------------------
# N2: 손으로 고친 틀의 대조 기준색과 틀 사진 자신
# ---------------------------------------------------------------------------

def _deepest(mask):
    pad = np.pad(mask.astype(np.uint8), 1)
    d = cv2.distanceTransform(pad, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)[1:-1, 1:-1]
    k = int(np.argmax(d))
    y, x = divmod(k, mask.shape[1])
    return int(x), int(y)


def _hand_points(scene):
    """손 점: 바탕(낟알·물체·라벨 밖의 가장 깊은 곳) 하나와 첫 낟알의 가장 깊은 곳 하나. 자리 (x, y) 둘."""
    free = (scene["grains"] == 0) & ~scene["others"]
    free &= np.all(np.abs(scene["rgb"].astype(np.int16) - np.asarray(S.MARGIN, np.int16)) < 20, axis=2)
    return _deepest(free), _deepest(scene["grains"] == 1)


def test_막대_위_규칙_점은_손_낟알_표본과_다른_무리라_대조_기준색에_더하지_않는다():
    tpl = S.white_scan_bars(10, 20, seed=652)
    rt = suggest_samples(tpl["rgb"])
    assert rt["ok"] and _on(tpl, rt) == "o"            # 규칙의 낟알 점이 막대 위(이 꼴은 손으로 고침)
    (bx, by), (gx, gy) = _hand_points(tpl)
    bg = [[int(v) for v in sample_color(tpl["rgb"], bx, by, diameter=9)]]
    gr = [[int(v) for v in sample_color(tpl["rgb"], gx, gy, diameter=9)]]
    bg2, gr2 = segment.suggest_template_reference(rt, bg, gr)
    assert gr2 == gr, gr2
    # 같은 꼴 사진의 막대 위 점은 틀 대조에서 걸립니다
    photo = suggest_samples(S.white_scan_bars(10, 20, seed=701)["rgb"])
    check = segment.suggest_template_check(photo, bg2, gr2, template_threshold=rt["threshold"])
    assert check["ok"] is False and check["code"] == "grain_mismatch"


BAR_FOLDER = (("1 막대 틀.tif", lambda: S.white_scan_bars(10, 20, seed=652)),
              ("2 막대.tif", lambda: S.white_scan_bars(10, 20, seed=701)),
              ("3 막대.tif", lambda: S.white_scan_bars(10, 20, seed=702)))


@pytest.fixture(scope="module")
def bar_folder(tmp_path_factory):
    base = tmp_path_factory.mktemp("막대 손 틀 (합성, 재수정 3.2)")
    for name, make in BAR_FOLDER:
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


def test_손으로_고친_막대_틀에서_사진마다_찍기는_막대_점_사진을_찍지_못함으로_돌리고_틀_사진은_그대로_둔다(tmp_path, bar_folder):
    api = make_client(tmp_path)
    ids = api.open(bar_folder)
    by_name = {api.session.images[pid].name: pid for pid in ids}
    tpl = by_name["1 막대 틀.tif"]
    api.load(tpl)
    resp = api.post("/api/images/%s/suggest-samples" % tpl, {"base_version": api.version(tpl)})
    assert resp.status_code == 202, resp.get_json()
    api.job(resp.get_json()["job_id"])
    cats = api.info(tpl)["settings"]["samples"]
    for c in cats:
        for _ in range(len(c["points"])):
            assert samples_req(api, tpl, "remove_point", category=c["name"], index=0).status_code == 200
    (bx, by), (gx, gy) = _hand_points(BAR_FOLDER[0][1]())
    bgname = [c["name"] for c in cats if c["background"]][0]
    grname = [c["name"] for c in cats if not c["background"]][0]
    assert samples_req(api, tpl, "add_point", category=bgname, x=bx, y=by).status_code == 200
    assert samples_req(api, tpl, "add_point", category=grname, x=gx, y=gy).status_code == 200
    api.analyze(tpl)
    hand_rows = len(api.result(tpl)["rows"])
    assert hand_rows == 30                              # 낟알 10 + 막대 20(손 표본으로도 막대는 물체)
    plan = api.get("/api/batch/plan?image_id=%s" % tpl).get_json()
    on = plan["suggest_each"]["plan"]
    assert plan["suggest_each"]["default"] is False
    assert tpl in [x["id"] for x in on["already"]]      # 틀 사진은 틀 표본 그대로라 이미 분석함
    targets = [x["id"] for x in on["targets"] + on["cannot"]]
    resp = api.post("/api/batch", {"image_id": tpl, "base_version": api.version(tpl), "image_ids": targets,
                                   "suggest_each": True})
    assert resp.status_code == 202, resp.get_json()
    view = _wait_batch(api, resp.get_json()["batch_id"])
    failed = sorted(f["name"] for f in view["batch"]["suggest"]["failed"])
    assert failed == ["2 막대.tif", "3 막대.tif"], failed
    # 틀 사진의 손 점은 그대로입니다
    pts = [p for c in api.info(tpl)["settings"]["samples"] for p in c["points"]]
    assert pts and all(p.get("origin") != AUTO for p in pts)
    assert len(api.result(tpl)["rows"]) == hand_rows
    # 찍지 못한 사진은 틀 표본으로 분석해 낟알을 잽니다(막대만 재지 않음)
    for name in failed:
        assert len(api.result(by_name[name])["rows"]) == 30, name


# ---------------------------------------------------------------------------
# N5: 둘째 낟알 점의 틀 대조
# ---------------------------------------------------------------------------

GREENISH = (140, 150, 95)      # 녹색빛 낟알(틀 표본으로도 낟알 쪽)


def test_둘째_낟알_점은_틀_표본으로_배경에_들_때만_틀과_맞지_않다고_본다():
    tpl = suggest_samples(S.gray_margin(30)["rgb"])
    bg = [p["rgb"] for p in tpl["points"] if p["category"] == "배경"]
    gr = [p["rgb"] for p in _grain_points(tpl)]
    green = suggest_samples(S.gray_margin_two_colors(30, 10, S.BROWN, GREENISH)["rgb"])
    assert [p["role"] for p in _grain_points(green)] == ["낟알 1", "낟알 2"]
    check = segment.suggest_template_check(green, bg, gr, template_threshold=tpl["threshold"])
    second = check["points"][1]
    assert second["to_template_background"] > second["to_template_grain"] >= tpl["threshold"]
    assert check["ok"] is True, check["points"]
    # 회색 종이의 흑미는 틀 표본으로 분류하면 배경(회색 종이)에 들어 계속 '찍지 못함'
    black = suggest_samples(S.gray_margin_two_colors(30, 10, S.BROWN, S.BLACK_RICE)["rgb"])
    check = segment.suggest_template_check(black, bg, gr, template_threshold=tpl["threshold"])
    assert check["ok"] is False and [c["ok"] for c in check["points"]] == [True, False]
    # 첫 낟알 점은 예전처럼 세 조건을 모두 봅니다(녹색빛 낟알이 첫 무리면 조건 (2) 로 걸림)
    only_green = suggest_samples(S.gray_margin(20, grain=GREENISH)["rgb"])
    check = segment.suggest_template_check(only_green, bg, gr, template_threshold=tpl["threshold"])
    assert check["ok"] is False and check["conditions"]["a_ge_both_thresholds"] is True


# ---------------------------------------------------------------------------
# N6: 점 없이 빠지는 무리 알림(글·남음·QA 그림)
# ---------------------------------------------------------------------------

def _lost_notices(api, image_id):
    return [w for w in api.result(image_id)["warnings"] if w["code"] == "suggest_lost"]


def test_빠지는_무리_알림은_까닭을_단정하지_않고_자동_점을_쓰는_동안_다시_분석해도_남는다(tmp_path, bar_folder):
    api = make_client(tmp_path)
    ids = api.open(bar_folder)
    pid = {api.session.images[i].name: i for i in ids}["2 막대.tif"]
    api.load(pid)
    resp = api.post("/api/images/%s/suggest-samples" % pid, {"base_version": api.version(pid)})
    assert resp.status_code == 202 and resp.get_json()["lost"], resp.get_json()
    api.job(resp.get_json()["job_id"])
    [n] = _lost_notices(api, pid)
    from plantimg.export import SUGGEST_LOST_QA_BANNER

    assert n["kind"] == "주의" and n["banner"] == SUGGEST_LOST_QA_BANNER
    assert n["message"].startswith("같은 색 물체 10개(길이 중앙값 약 ") and "크기가 달라" not in n["message"]
    assert "그 점은 지워 주십시오" in n["advice"]
    # 결과표·엔진 경고에는 넣지 않습니다
    assert all(w["code"] != "suggest_lost" for w in api.session.images[pid].archives[
        api.session.images[pid].analysis]["result"]["warnings"])
    api.analyze(pid)
    assert len(_lost_notices(api, pid)) == 1          # 다음 분석 뒤에도 남음(예전에는 사라짐)
    # 손으로 낟알 점을 더하면(사용자가 고른 표본) 알림을 거둡니다
    (bx, by), (gx, gy) = _hand_points(BAR_FOLDER[1][1]())
    grname = [c["name"] for c in api.info(pid)["settings"]["samples"] if not c["background"]][0]
    assert samples_req(api, pid, "add_point", category=grname, x=gx, y=gy).status_code == 200
    api.analyze(pid)
    assert _lost_notices(api, pid) == []


def test_빠지는_무리는_자동_점의_기록에_남고_QA_그림_주의_줄에도_적힌다():
    from plantimg.export import SUGGEST_LOST_QA_BANNER, _qa_banner, suggest_lost_groups

    scene = S.white_scan_bars(10, 20, seed=701)
    r = suggest_samples(scene["rgb"])
    rec = segment.suggestion_record(r)
    assert rec["lost"] == [{"n": 10, "color": r["lost"][0]["color"],
                            "length_px": round(r["lost"][0]["feret_median_px"], 1)}]
    # 빠지는 무리가 없으면 기록에 키를 두지 않습니다(예전 기록과 같음)
    assert "lost" not in segment.suggestion_record(suggest_samples(S.gray_margin(30)["rgb"]))
    pts = [dict(rgb=p["rgb"], x=p["x"], y=p["y"], image="a.tif", **rec) for p in r["points"]]
    samples = [{"name": "배경", "background": True, "points": pts[:1]},
               {"name": "낟알", "background": False, "points": pts[1:]}]
    assert suggest_lost_groups(samples, "a.tif") == rec["lost"]
    assert suggest_lost_groups(samples, "b.tif") == []          # 다른 사진의 점(틀 표본)이면 알리지 않음
    hand = [dict(c, points=c["points"] + ([{"rgb": [1, 2, 3], "x": 1, "y": 1, "image": "a.tif"}]
                                          if not c["background"] else [])) for c in samples]
    assert suggest_lost_groups(hand, "a.tif") == []             # 손 점이 섞이면 알리지 않음
    result = {"warnings": [], "rows": []}
    assert SUGGEST_LOST_QA_BANNER in (_qa_banner({"name": "a.tif", "samples": samples, "result": result}) or [])
    assert SUGGEST_LOST_QA_BANNER not in (_qa_banner({"name": "a.tif", "samples": hand, "result": result}) or [])
