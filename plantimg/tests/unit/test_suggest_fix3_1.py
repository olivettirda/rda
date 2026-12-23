"""Phase 11 재수정 3.1 시험(독립 검증 V3a-R11-3-E1~E6·V3b-F1·F2 지적, 합성 장면만).

- E1: 반점·병반이 있는 낟알(조각 하나를 품음)이 판(카드)으로 벗겨져 낟알이 배경이 됐습니다. 판은 조각을 둘 이상 품은
  후보만이고, 조각이 하나면 두 색 물체로 보아 그 조각까지 모양 꼴에 넣습니다.
- E2: 크기를 견줄 만한 무리를 길이(Feret)만 보고 정해 파란 스티커·바코드 막대에 '낟알 2' 점이 놓였습니다. 길이와 평균
  폭(넓이 ÷ Feret)을 둘 다, 첫 무리와 서로 견줍니다.
- E3: 막대가 낟알보다 많으면 첫 무리가 막대가 되어 낟알을 말없이 잃었습니다. 점 없이 빠지는 낟알다운 무리를 'lost' 로
  알리고 화면이 주의로 띄웁니다(점은 그대로: 어느 무리가 낟알인지 영상만으로 가를 수 없음).
- E4·F1: 덧붙일 낟알 점을 '지금 표본으로는 배경으로 갈 색'으로 고르면 적미가 빠져 작게 재이고(E4), 분상질 섞임에서
  쓸모없는 점이 조각을 만들었습니다(F1). '더하면 그 무리 덩어리 안에서 얻는 픽셀 > 모든 후보 덩어리 밖에서 해치는
  픽셀'로 고릅니다.
- E5·E6: 콩 눈처럼 낟알 가장자리에 붙은 다른 색 부분을 잃었습니다. 고른 낟알 덩어리에 닿거나 겹치는(3 px) 무리는
  크기를 견주지 않고 덧붙임 판정으로 넘깁니다.
- F2: 손으로 찍은 틀 + 사진마다 찍기에서 손 점이 낟알 가장자리에 놓이면 같은 낟알 사진이 '찍지 못함'이 됐습니다. 틀
  사진의 규칙 점 색 가운데 손 표본으로 같은 쪽에 분류되는 것을 대조 기준색에 더합니다.
"""

import time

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


def _measure(scene, r):
    """제안 점으로 표본색 분석: (물체 수, 그린 낟알 가운데 한 물체와 IoU ≥ 0.9 인 낟알 수, 경고 code 목록)."""
    bg = [tuple(p["rgb"]) for p in r["points"] if p["category"] == "배경"]
    gr = [tuple(p["rgb"]) for p in _grain_points(r)]
    res = analyze_image(scene["rgb"], samples={"배경": bg, "낟알": gr}, recipe="종자", mm_per_px=MM, with_color=False)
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
# E1: 반점미(조각 하나를 품은 낟알)는 판이 아님
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("n_spotted, n_plain", [(30, 0), (20, 10)])
def test_반점이_있는_낟알은_판으로_벗기지_않고_모든_낟알을_잰다(n_spotted, n_plain):
    scene = S.gray_margin_spotted(n_spotted, n_plain)
    r = suggest_samples(scene["rgb"])
    assert r["ok"], r["reason_code"]
    assert r["boards"] == []
    assert set(_on(scene, r)) == {"g"}
    n, good, _ = _measure(scene, r)
    assert good == scene["n_grains"], (n, good)


def test_조각을_둘_이상_품은_카드는_계속_판으로_벗긴다():
    scene = S.three_cards()
    r = suggest_samples(scene["rgb"])
    assert r["ok"] and len(r["boards"]) == 1
    assert set(_on(scene, r)) == {"g"}


# ---------------------------------------------------------------------------
# E2: 스티커·막대 무늬에 '낟알 2' 를 찍지 않음(길이와 폭을 함께 견줌)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("make", [S.gray_margin_discs, lambda: S.gray_margin_bars(40)], ids=["파란 스티커", "막대 무늬"])
def test_길이는_비슷해도_폭이_다른_무리에는_낟알_점을_더하지_않는다(make):
    scene = make()
    r = suggest_samples(scene["rgb"])
    assert r["ok"]
    assert _on(scene, r) == "g", [(p["role"], p["rgb"]) for p in _grain_points(r)]
    n, good, _ = _measure(scene, r)
    assert good == scene["n_grains"]


# ---------------------------------------------------------------------------
# E3: 점 없이 빠지는 낟알 무리를 알림
# ---------------------------------------------------------------------------

def test_막대가_낟알보다_많아_낟알_무리에_점이_없으면_빠지는_무리로_알린다():
    scene = S.gray_margin_bars(10)
    r = suggest_samples(scene["rgb"])
    assert r["ok"]
    lost = r["lost"]
    assert len(lost) == 1 and lost[0]["n"] == scene["n_grains"] and lost[0]["n_covered"] == 0
    # 빠지는 무리의 색은 현미 색(막대 색이 아님)
    assert float(segment._suggest_delta([lost[0]["color"]], [S.BROWN]).min()) < float(
        segment._suggest_delta([lost[0]["color"]], [S.BAR_INK]).min())
    assert "lost" in segment.SUGGEST_DEFINITION


def test_한_색_낟알만_있으면_빠지는_무리가_없다():
    for scene in (S.gray_margin(30), S.gray_margin_spotted(30, 0), S.gray_margin_two_colors(40, 40, k=1.0, seed=880)):
        r = suggest_samples(scene["rgb"])
        assert r["ok"] and r["lost"] == [], scene["name"]


# ---------------------------------------------------------------------------
# E4·F1: 덧붙일 점은 얻음 > 해침으로
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("n_a, n_b, color_b, seed", [(40, 40, S.RED_RICE, 880), (20, 60, S.DARK_RED, 881)],
                         ids=["현미 40 + 적미 40", "현미 20 + 짙은 적미 60"])
def test_현미와_적미가_섞이면_적미에도_점이_놓여_적미를_줄이지_않고_잰다(n_a, n_b, color_b, seed):
    scene = S.gray_margin_two_colors(n_a, n_b, S.BROWN, color_b, k=1.0, seed=seed)
    r = suggest_samples(scene["rgb"])
    assert r["ok"] and _on(scene, r) == "gg"
    n, good, _ = _measure(scene, r)
    assert (n, good) == (scene["n_grains"], scene["n_grains"])


def test_분상질_섞임에서_쓸모없는_점을_더하지_않아_물체_수가_낟알_수와_같다():
    scene = S.gray_margin_two_colors(64, 16, S.BROWN, S.CHALKY, k=1.0, seed=264)
    r = suggest_samples(scene["rgb"])
    assert r["ok"]
    n, good, _ = _measure(scene, r)
    assert (n, good) == (80, 80), [(d["rgb"], d["why"], d.get("gain_px"), d.get("harm_px")) for d in r["dropped"]]


def test_버린_덧붙임_점에는_얻음과_해침_픽셀_수가_남는다():
    scene = S.gray_margin_two_colors(64, 16, S.BROWN, S.CHALKY, k=1.0, seed=264)
    r = suggest_samples(scene["rgb"])
    for d in r["dropped"]:
        if d["why"] == "not_needed":
            assert d["gain_px"] <= d["harm_px"]


# ---------------------------------------------------------------------------
# E5·E6: 낟알 가장자리에 붙은 다른 색 부분(콩 눈)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("frac, paper", [(0.7, True), (0.6, False)], ids=["회색 종이", "흰 바탕"])
def test_콩_눈처럼_낟알에_붙은_다른_색_부분도_점이_놓여_낟알_전체를_잰다(frac, paper):
    scene = S.eyed_beans(30, frac, paper)
    r = suggest_samples(scene["rgb"])
    assert r["ok"], r["reason_code"]
    assert _on(scene, r) == "gg"
    n, good, _ = _measure(scene, r)
    assert (n, good) == (30, 30)


# ---------------------------------------------------------------------------
# F2: 손으로 찍은 틀의 대조 기준색
# ---------------------------------------------------------------------------

def _edge_hand_color(scene, result):
    """틀 사진의 자동 낟알 점과 같은 낟알 안에서, 표본색이 배경색보다 자동 낟알 점 색에 가까우면서(눈으로도 낟알 위)
    자동 점 색과 가장 다른 자리의 표본색과 자리(손 점이 낟알 가장자리 쪽에 놓인 꼴)."""
    g = _grain_points(result)[0]
    bg = [p["rgb"] for p in result["points"] if p["category"] == "배경"]
    lab = scene["grains"][g["y"], g["x"]]
    ys, xs = np.nonzero(scene["grains"] == lab)
    colors = [[int(v) for v in sample_color(scene["rgb"], int(x), int(y), diameter=9)] for y, x in zip(ys, xs)]
    to_g = segment._suggest_delta(colors, [g["rgb"]])[:, 0]
    to_bg = segment._suggest_delta(colors, bg).min(axis=1)
    j = int(np.argmax(np.where(to_g < to_bg, to_g, -1.0)))
    return colors[j], (int(xs[j]), int(ys[j]))


def test_손_점이_낟알_가장자리여도_틀_사진의_같은_쪽_규칙_점_색으로_대조한다():
    tpl = S.gray_margin(30)
    rt = suggest_samples(tpl["rgb"])
    bg = [p["rgb"] for p in rt["points"] if p["category"] == "배경"]
    hand, _ = _edge_hand_color(tpl, rt)
    photos = [suggest_samples(S.gray_margin(n)["rgb"]) for n in (12, 20)]
    t_tpl = rt["threshold"]
    # 고치기 전: 손 표본색만으로 대조하면 같은 낟알 사진이 '찍지 못함'
    assert not any(segment.suggest_template_check(f, bg, [hand], template_threshold=t_tpl)["ok"] for f in photos)
    bg2, gr2 = segment.suggest_template_reference(rt, bg, [hand])
    assert gr2[0] == hand and _grain_points(rt)[0]["rgb"] in gr2 and bg2[:len(bg)] == bg
    assert all(segment.suggest_template_check(f, bg2, gr2, template_threshold=t_tpl)["ok"] for f in photos)


def test_손_표본과_다른_쪽에_드는_규칙_점은_더하지_않는다():
    tpl = S.gray_margin(30)
    rt = suggest_samples(tpl["rgb"])
    bg = [p["rgb"] for p in rt["points"] if p["category"] == "배경"]
    # 손으로 흑미 색만 낟알로 찍은 틀: 규칙의 현미 점은 손 표본으로 배경(회색 종이)에 더 가까워 더하지 않음
    bg2, gr2 = segment.suggest_template_reference(rt, bg, [list(S.BLACK_RICE)])
    assert gr2 == [list(S.BLACK_RICE)]
    # 규칙이 실패한 결과·빈 표본이면 그대로
    assert segment.suggest_template_reference({"ok": False}, bg, [[1, 2, 3]]) == (bg, [[1, 2, 3]])
    assert segment.suggest_template_reference(rt, [], [[1, 2, 3]]) == ([], [[1, 2, 3]])


HAND_FOLDER = (("1 회색 틀.tif", lambda: S.gray_margin(30)), ("2 회색 12알.tif", lambda: S.gray_margin(12)),
               ("3 회색 20알.tif", lambda: S.gray_margin(20)))


@pytest.fixture(scope="module")
def hand_folder(tmp_path_factory):
    base = tmp_path_factory.mktemp("손 틀 가장자리 (합성, 재수정 3.1)")
    for name, make in HAND_FOLDER:
        write_image(str(base / name), make()["rgb"], dpi=100)
    return str(base)


def _wait_batch(api, batch_id):
    end = time.monotonic() + 240
    while True:
        view = api.get("/api/jobs/" + batch_id).get_json()
        if view["status"] != "running":
            return view
        assert time.monotonic() < end, view
        time.sleep(0.05)


def _batch_failed(api, folder, edge):
    ids = api.open(folder)
    by_name = {api.session.images[pid].name: pid for pid in ids}
    tpl = by_name["1 회색 틀.tif"]
    api.load(tpl)
    resp = api.post("/api/images/%s/suggest-samples" % tpl, {"base_version": api.version(tpl)})
    assert resp.status_code == 202, resp.get_json()
    api.job(resp.get_json()["job_id"])
    if edge:
        # 자동 점을 지우고 손으로 다시 찍습니다. 배경 점은 같은 자리, 낟알 점은 같은 낟알의 가장자리 쪽
        scene = HAND_FOLDER[0][1]()
        _, (ex, ey) = _edge_hand_color(scene, suggest_samples(scene["rgb"]))
        pts = []
        for c in api.info(tpl)["settings"]["samples"]:
            for q in c["points"]:
                pts.append((c["name"], q["x"], q["y"]) if c["background"] else (c["name"], ex, ey))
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


def test_손_점을_낟알_가장자리에_찍은_틀도_자동_점_틀과_같게_같은_낟알_사진을_통과시킨다(tmp_path, hand_folder):
    auto = _batch_failed(make_client(tmp_path / "자동"), hand_folder, edge=False)
    edge = _batch_failed(make_client(tmp_path / "가장자리"), hand_folder, edge=True)
    assert auto == [] and edge == auto, (auto, edge)


# ---------------------------------------------------------------------------
# E3 화면 서버: 빠지는 무리가 있을 때만 답에 'lost'
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def bar_folder(tmp_path_factory):
    base = tmp_path_factory.mktemp("막대 라벨 (합성, 재수정 3.1)")
    out = {}
    for name, rgb in (("막대 10알.tif", S.gray_margin_bars(10)["rgb"]), ("회색 30알.tif", S.gray_margin(30)["rgb"])):
        write_image(str(base / name), rgb, dpi=DPI)
        out[name] = str(base / name)
    return out


def test_자동_찍기_답에_빠지는_무리가_있으면_개수와_길이를_싣고_없으면_키가_없다(tmp_path, bar_folder):
    api = make_client(tmp_path)
    bars, plain = api.open(bar_folder["막대 10알.tif"], bar_folder["회색 30알.tif"])
    api.load(bars)
    resp = api.post("/api/images/%s/suggest-samples" % bars, {"base_version": api.version(bars)})
    assert resp.status_code == 202, resp.get_json()
    body = resp.get_json()
    api.job(body["job_id"])
    assert [g["n"] for g in body["lost"]] == [10]
    g = body["lost"][0]
    assert set(g) == {"n", "color", "length_px", "length_mm"}
    assert g["length_mm"] == pytest.approx(g["length_px"] * 25.4 / DPI, abs=0.06)
    api.load(plain)
    resp = api.post("/api/images/%s/suggest-samples" % plain, {"base_version": api.version(plain)})
    assert resp.status_code == 202 and "lost" not in resp.get_json()
    api.job(resp.get_json()["job_id"])
