"""Phase 7 재현성 시험(DESIGN_P7 7.4): 화면 세션으로 낸 결과 A → python -m plantimg.batch --rerun A/분석조건.json → B.
A 와 B 가 '재현성의 뜻'(설계 4.4) 1~6 을 == 로 만족하는지 봅니다. 사진은 모두 합성 사진입니다(실제 사진이 아닙니다).
"""

import json
import os
import shutil
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import batch_scenes as S  # noqa: E402

from plantimg import batch as B  # noqa: E402
from plantimg.app import engine  # noqa: E402

SEED_ORDER = ["배경", "투명부", "백색부"]
LEAF_ORDER = ["배경", "건전", "황화", "괴사"]


@pytest.fixture(scope="module")
def p5(tmp_path_factory):
    return S.phase5_scenes(tmp_path_factory.mktemp("색 장면"))


@pytest.fixture(scope="module")
def p6(tmp_path_factory):
    return S.phase6_scenes(tmp_path_factory.mktemp("부분 영역 장면"))


@pytest.fixture(scope="module")
def grains(tmp_path_factory):
    return S.make_folder(tmp_path_factory.mktemp("낟알"), n=3, extras=False)


def _paths(info):
    return [os.path.join(info["folder"], n) for n in info["photos"]]


def rerun(tmp_path, a_folder, extra=(), code=0, out_name="B"):
    out = os.path.join(str(tmp_path), out_name)
    rc, text = S.run_cli(["--rerun", os.path.join(a_folder, "분석조건.json"), "--out", out] + list(extra))
    assert rc == code, text
    return (S.only_folder(out) if os.path.isdir(out) and os.listdir(out) else None), text


def check(tmp_path, a_folder, **kw):
    b, text = rerun(tmp_path, a_folder, **kw)
    S.compare_results(a_folder, b)
    return b, text


def _close(api):
    api.session.close()


# -- 장면마다 A 만들기 -----------------------------------------------------------------

def scene_seed_basic(tmp_path, grains):
    api = S.client(tmp_path, name="A")
    try:
        ids = api.open(*_paths(grains))
        for pid in ids:
            api.load(pid)
            api.analyze(pid)
        return S.export(api)["folder"]
    finally:
        _close(api)


def test_seed_shape_기본(tmp_path, grains):
    a = scene_seed_basic(tmp_path, grains)
    b, text = check(tmp_path, a)
    assert S.read_json(b)["batch"]["mode"] == "rerun"
    assert S.read_json(b)["batch"]["rerun_of"]["path"] == os.path.join(a, "분석조건.json")
    assert "판 " not in text                    # 같은 판이면 판 주의 줄이 없음


def test_seed_shape_손댐(tmp_path, grains):
    api = S.client(tmp_path, name="A")
    try:
        ids = api.open(*_paths(grains))
        for pid in ids:
            api.load(pid)
            api.analyze(pid, method="manual", value=60,
                        settings={"split": True, "fill": False, "min_area_mm2": 0.05, "thin_iterations": 3,
                                  "thin_kernel": "rect"})
        r = api.edit(ids[0], "exclude", [1, 2])
        assert r.status_code == 200, r.get_json()
        a = S.export(api, {"definition": "SG"})["folder"]
    finally:
        _close(api)
    d = S.read_json(a)
    im = d["images"][0]
    assert im["user_excluded"] == [1, 2]
    assert im["conditions"]["segmentation"]["arguments"] == {"method": "manual", "value": 60.0} or \
        im["conditions"]["segmentation"]["arguments"]["method"] == "manual"
    assert im["settings"]["split"] is True and im["settings"]["fill"] is False and im["settings"]["thin_kernel"] == "rect"
    assert d["recipe"]["definition"] == "SG"
    check(tmp_path, a)


def test_seed_color_표본_셋(tmp_path, p5):
    api = S.client(tmp_path, name="A")
    try:
        (pid,) = api.open(p5["seed"]["path"])
        S.put_recipe(api, "seed_color", pid)
        api.load(pid)
        S.pick(api, pid, p5["seed"]["points"], SEED_ORDER)
        api.analyze(pid)
        a = S.export(api)["folder"]
    finally:
        _close(api)
    assert "arguments" not in S.read_json(a)["images"][0]["conditions"]["segmentation"]
    check(tmp_path, a)


@pytest.mark.parametrize("recipe", ["leaf_shape", "leaf_lesion"])
def test_잎_장면(tmp_path, p5, recipe):
    api = S.client(tmp_path, name="A")
    try:
        (pid,) = api.open(p5["leaf"]["path"])
        S.put_recipe(api, recipe, pid)
        api.load(pid)
        if recipe == "leaf_lesion":
            S.pick(api, pid, p5["leaf"]["points"], LEAF_ORDER)
        api.analyze(pid)
        a = S.export(api)["folder"]
    finally:
        _close(api)
    check(tmp_path, a)


def _embryo_draw_a(tmp_path, p6, recipe="embryo_area", save_as=None):
    api = S.client(tmp_path, name="A")
    try:
        t = p6["draw"]
        (pid,) = api.open(t["path"])
        S.put_recipe(api, "embryo_area", pid)
        api.load(pid)
        S.pick(api, pid, t["points"], ["배경", "배유"])
        if save_as:
            S.ok(api.post("/api/recipes", {"name": save_as, "image_id": pid}))
            S.put_recipe(api, "user:" + save_as, pid)
        S.ok(S.regions_req(api, pid, "set_source", source="draw"))
        api.analyze(pid)
        for rect in t["rects"][:2]:
            S.ok(S.regions_req(api, pid, "add", points=rect["points"]))
        return S.export(api)["folder"]
    finally:
        _close(api)


def test_embryo_area_색으로(tmp_path, p6):
    api = S.client(tmp_path, name="A")
    try:
        t = p6["color"]
        (pid,) = api.open(t["path"])
        S.put_recipe(api, "embryo_area", pid)
        api.load(pid)
        S.pick(api, pid, t["points"], ["배경", "배유", "배"])
        api.analyze(pid)
        a = S.export(api)["folder"]
    finally:
        _close(api)
    assert S.read_json(a)["images"][0]["parts"]["source"] == "color"
    check(tmp_path, a)


def test_embryo_area_직접_그리기(tmp_path, p6):
    a = _embryo_draw_a(tmp_path, p6)
    im = S.read_json(a)["images"][0]
    assert im["parts"]["source"] == "draw" and im["parts"]["region_file"].startswith("영역/")
    before = S.tree_state(a)
    b, _text = check(tmp_path, a)
    assert os.listdir(os.path.join(b, "영역")) == os.listdir(os.path.join(a, "영역"))
    assert S.tree_state(a) == before            # 앞 결과 폴더에 아무것도 쓰지 않음


def test_stem_section(tmp_path, p6):
    api = S.client(tmp_path, name="A")
    try:
        t = p6["stem"]
        (pid,) = api.open(t["path"])
        S.put_recipe(api, "stem_section", pid)
        api.load(pid)
        S.pick(api, pid, t["points"], ["배경", "조직"])
        api.analyze(pid)
        a = S.export(api)["folder"]
    finally:
        _close(api)
    check(tmp_path, a)


def _mixed_a(tmp_path, grains, p5):
    api = S.client(tmp_path, name="A")
    try:
        a_id, b_id = api.open(_paths(grains)[0], p5["leaf"]["path"])
        api.load(a_id)
        api.analyze(a_id)
        S.put_recipe(api, "leaf_shape", b_id)
        api.load(b_id)
        api.analyze(b_id)
        return S.export(api)["folder"]
    finally:
        _close(api)


def test_섞임(tmp_path, grains, p5):
    a = _mixed_a(tmp_path, grains, p5)
    d = S.read_json(a)
    assert isinstance(d.get("recipes"), list) and len(d["recipes"]) == 2
    b, _ = check(tmp_path, a)
    db = S.read_json(b)
    assert [r["file"] for r in db["recipes"]] == [r["file"] for r in d["recipes"]]
    assert [im["recipe"]["id"] for im in db["images"]] == [im["recipe"]["id"] for im in d["images"]]


def test_축척_없음(tmp_path):
    info = S.make_folder(tmp_path / "축척 없음", n=2, extras=False, no_dpi=(1, 2))
    api = S.client(tmp_path, name="A")
    try:
        for pid in api.open(*_paths(info)):
            api.load(pid)
            api.analyze(pid)
        a = S.export(api)["folder"]
    finally:
        _close(api)
    assert S.read_json(a)["output"]["unit"] == "px"
    check(tmp_path, a)


def _speck_folder(base):
    """낟알 사진 둘에 작은 점(4×4 px, 기본 최소 면적보다 작음)을 더한 폴더."""
    from plantimg.api import write_image
    tool = S._tool("phase7_scenes")
    folder = os.path.join(str(base), "작은 점")
    os.makedirs(folder)
    paths = []
    for i in (1, 2):
        rgb = tool.grain_photo(i)
        rgb[10:14, 150:154] = tool.GRAIN
        rgb[226:230, 60:64] = tool.GRAIN
        path = os.path.join(folder, "점 사진 (%d).png" % i)
        write_image(path, rgb)
        tool.add_png_dpi(path, 600)
        paths.append(path)
    return paths


def test_최소_면적_끔(tmp_path):
    paths = _speck_folder(tmp_path)
    api = S.client(tmp_path, name="A")
    try:
        ids = api.open(*paths)
        for pid in ids:
            api.load(pid)
            api.analyze(pid, settings={"min_area_px": None})
        a = S.export(api)["folder"]
    finally:
        _close(api)
    st = S.read_json(a)["images"][0]["settings"]
    assert st["min_area_px"] is None and st["min_area_mm2"] is None and st["min_area_used"]["source"] == "사용자 설정"
    b, _ = check(tmp_path, a)
    base = scene_seed_basic(tmp_path / "기본", {"folder": os.path.dirname(paths[0]),
                                                "photos": [os.path.basename(p) for p in paths]})
    with open(os.path.join(base, "개체별_결과.csv"), "rb") as f1, open(os.path.join(b, "개체별_결과.csv"), "rb") as f2:
        assert f1.read() != f2.read()            # 기본값으로 돌린 결과와는 다름(C-08)


def test_내_레시피_seed_color(tmp_path, p5):
    api = S.client(tmp_path, name="A")
    try:
        (pid,) = api.open(p5["seed"]["path"])
        S.put_recipe(api, "seed_color", pid)
        api.load(pid)
        S.pick(api, pid, p5["seed"]["points"], SEED_ORDER)
        S.ok(api.post("/api/recipes", {"name": "내 색", "image_id": pid}))
        S.put_recipe(api, "user:내 색", pid)
        api.analyze(pid)
        a = S.export(api)["folder"]
    finally:
        _close(api)
    assert S.read_json(a)["recipe"]["file"]["id"] == "user:내 색"
    b, _ = check(tmp_path, a)
    assert S.read_json(b)["recipe"]["file"]["id"] == "user:내 색"


def test_내_레시피_embryo_area_직접_그리기(tmp_path, p6):
    a = _embryo_draw_a(tmp_path, p6, save_as="내 배")
    assert S.read_json(a)["recipe"]["file"]["id"] == "user:내 배"
    check(tmp_path, a)


def test_내_레시피_둘_섞임(tmp_path, grains, p5):
    api = S.client(tmp_path, name="A")
    try:
        a_id, b_id = api.open(p5["seed"]["path"], p5["leaf"]["path"])
        S.put_recipe(api, "seed_color", a_id)
        api.load(a_id)
        S.pick(api, a_id, p5["seed"]["points"], SEED_ORDER)
        S.ok(api.post("/api/recipes", {"name": "내 색", "image_id": a_id}))
        S.put_recipe(api, "user:내 색", a_id)
        api.analyze(a_id)
        S.put_recipe(api, "leaf_shape", b_id)
        S.ok(api.post("/api/recipes", {"name": "내 잎", "image_id": b_id}))
        S.put_recipe(api, "user:내 잎", b_id)
        api.load(b_id)
        api.analyze(b_id)
        a = S.export(api)["folder"]
    finally:
        _close(api)
    d = S.read_json(a)
    assert [im["recipe"]["id"] for im in d["images"]] == ["user:내 색", "user:내 잎"]
    b, _ = check(tmp_path, a)
    db = S.read_json(b)
    assert [r["file"] for r in db["recipes"]] == [r["file"] for r in d["recipes"]]


def _session_recipe():
    r = dict(engine.load_recipe("seed_shape"))
    r.pop("id", None)
    r["name"] = "시험 생성자 레시피"
    return r


def test_생성자_레시피(tmp_path, grains, p5):
    api = S.client(tmp_path, name="A", recipe=_session_recipe())
    try:
        ids = api.open(*_paths(grains)[:2])
        for pid in ids:
            api.load(pid)
            api.analyze(pid)
        a = S.export(api)["folder"]
    finally:
        _close(api)
    # id 없는 생성자 레시피는 목록 id 'session' 으로 등록되고 파일 dict 에는 id 가 없음
    assert "id" not in S.read_json(a)["recipe"]["file"]
    assert S.read_json(a)["recipe"]["name"] == "시험 생성자 레시피"
    b, _ = check(tmp_path, a)
    assert S.read_json(b)["recipe"]["file"] == S.read_json(a)["recipe"]["file"]
    # 생성자 자리가 둘 필요한 섞임(json 을 고쳐 만듦) → 종료 3
    m = _mixed_a(tmp_path / "섞임", grains, p5)
    d = S.read_json(m)
    for k, r in enumerate(d["recipes"]):
        new = "다른 %d" % k
        for im in d["images"]:
            if im["recipe"]["id"] == r["id"]:
                im["recipe"]["id"] = new
        r["id"] = new
        r["file"] = dict(r["file"], id=new)
    bad = tmp_path / "고친 json"
    bad.mkdir()
    with open(bad / "분석조건.json", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    rc, text = S.run_cli(["--rerun", bad / "분석조건.json", "--out", tmp_path / "C"])
    assert rc == 3, text
    assert "분석조건.json 의 레시피 '다른 1'를 다시 만들 수 없습니다." in text
    assert "그 레시피를 .json 파일로 저장해 --recipe 로 주십시오." in text
    assert not os.path.exists(tmp_path / "C")


# -- 이어서 볼 것 -----------------------------------------------------------------------

def test_rerun_keys_present(tmp_path, grains, p5, p6):
    """여섯 레시피와 섞임 내보내기마다 REQUIRED_RERUN_KEYS 가 다 있음(표본색 레시피에 arguments 를 요구하지 않음)."""
    folders = {"seed_shape": scene_seed_basic(tmp_path / "1", grains), "mixed": _mixed_a(tmp_path / "2", grains, p5)}
    for recipe, scene, order in (("seed_color", p5["seed"], SEED_ORDER), ("leaf_shape", p5["leaf"], None),
                                 ("leaf_lesion", p5["leaf"], LEAF_ORDER),
                                 ("embryo_area", p6["color"], ["배경", "배유", "배"]),
                                 ("stem_section", p6["stem"], ["배경", "조직"])):
        api = S.client(tmp_path / recipe, name="A")
        try:
            (pid,) = api.open(scene["path"])
            S.put_recipe(api, recipe, pid)
            api.load(pid)
            if order:
                S.pick(api, pid, scene["points"], order)
            api.analyze(pid)
            folders[recipe] = S.export(api)["folder"]
        finally:
            _close(api)
    for name, folder in folders.items():
        d = S.read_json(folder)
        assert B.missing_rerun_keys(d) == [], name
        if name == "mixed":
            assert [r["file"]["id"] for r in d["recipes"]] == ["seed_shape", "leaf_shape"]
        else:
            ref = engine.load_part_recipe(name) if name in engine.PART_RECIPE_ORDER else engine.load_recipe(name)
            assert B._json_like(d["recipe"]["file"]) == B._json_like(ref), name
    # 표본색 레시피에는 segmentation.arguments 가 없고 요구하지도 않음
    assert "arguments" not in S.read_json(folders["seed_color"])["images"][0]["conditions"]["segmentation"]


def test_사진을_옮겨도_photos_로_같다(tmp_path, grains):
    src = tmp_path / "원본"
    shutil.copytree(grains["folder"], src)
    info = {"folder": str(src), "photos": grains["photos"]}
    api = S.client(tmp_path, name="A")
    try:
        for pid in api.open(*_paths(info)):
            api.load(pid)
            api.analyze(pid)
        a = S.export(api)["folder"]
    finally:
        _close(api)
    moved = tmp_path / "옮긴 곳"
    shutil.copytree(src, moved)
    os.rename(src, tmp_path / "원본 이름 바꿈")
    b, text = rerun(tmp_path, a, extra=["--photos", moved])
    S.compare_results(a, b)
    # --photos 없이는 사진을 찾지 못함 → 모두 실패, 종료 4
    rc, text = S.run_cli(["--rerun", os.path.join(a, "분석조건.json"), "--out", tmp_path / "C"])
    assert rc == 4, text
    assert "사진을 찾지 못했습니다." in text
    rows, _ = S.read_csv_rows(os.path.join(S.only_folder(tmp_path / "C"), "실패_목록.csv"))
    assert [r[2] for r in rows[1:]] == ["not_found"] * 3


def test_SHA_가_다른_사진은_실패이고_나머지는_같다(tmp_path, grains):
    from plantimg.api import read_image, write_image
    src = tmp_path / "원본"
    shutil.copytree(grains["folder"], src)
    info = {"folder": str(src), "photos": grains["photos"]}
    api = S.client(tmp_path, name="A")
    try:
        for pid in api.open(*_paths(info)):
            api.load(pid)
            api.analyze(pid)
        a = S.export(api)["folder"]
    finally:
        _close(api)
    target = os.path.join(str(src), grains["photos"][1])
    rgb = read_image(target)
    rgb[0, 0] = 255 - rgb[0, 0]
    write_image(target, rgb)
    b, text = rerun(tmp_path, a, code=1)
    rows, _ = S.read_csv_rows(os.path.join(b, "실패_목록.csv"))
    assert [(r[0], r[2]) for r in rows[1:]] == [(grains["photos"][1], "sha_mismatch")]
    assert rows[1][3] == "사진 파일이 앞 결과의 파일과 다릅니다(SHA-256 이 다름)."
    S.compare_results(a, b, drop_names=[grains["photos"][1]])


def test_다시_돌린_것을_또_다시_돌려도_같다(tmp_path, grains):
    a = scene_seed_basic(tmp_path, grains)
    b, _ = check(tmp_path, a, out_name="B")
    c, _ = check(tmp_path, b, out_name="C")
    S.compare_results(a, c)


def test_화면_일괄과_명령줄이_같다(tmp_path):
    info = S.make_folder(tmp_path / "폴더", n=4, extras=False)
    api = S.client(tmp_path, name="A")
    try:
        ids = api.open(info["folder"])
        r = api.post("/api/batch", {"image_id": ids[0], "base_version": api.version(ids[0]),
                                     "image_ids": ids})
        assert r.status_code == 202, r.get_json()
        view = api.job(r.get_json()["job_id"])
        assert view["status"] == "done" and view["batch"]["analyzed"] == 4
        a = S.export(api)["folder"]
    finally:
        _close(api)
    rc, text = S.run_cli([info["folder"], "--recipe", "seed_shape", "--out", tmp_path / "B"])
    assert rc == 0, text
    b = S.only_folder(tmp_path / "B")
    with open(os.path.join(a, "개체별_결과.csv"), "rb") as f1, open(os.path.join(b, "개체별_결과.csv"), "rb") as f2:
        assert f1.read() == f2.read()


def test_필요한_키가_없으면_종료_3(tmp_path, grains):
    a = scene_seed_basic(tmp_path, grains)
    d = S.read_json(a)
    del d["images"][0]["scale"]
    bad = tmp_path / "고친 json"
    bad.mkdir()
    with open(bad / "분석조건.json", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    rc, text = S.run_cli(["--rerun", bad / "분석조건.json", "--out", tmp_path / "C"])
    assert rc == 3, text
    assert "분석조건.json 에 다시 돌리는 데 필요한 값이 없습니다: images[0].scale" in text
    assert "이 판의 프로그램으로 내보낸 결과의 분석조건.json 을 주십시오." in text
    assert not os.path.exists(tmp_path / "C")


def test_판이_다르면_주의_한_줄(tmp_path, grains):
    a = scene_seed_basic(tmp_path, grains)
    d = S.read_json(a)
    d["program"]["version"] = "0.3.0"
    other = tmp_path / "판 바꿈"
    shutil.copytree(a, other)
    with open(other / "분석조건.json", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    b, text = rerun(tmp_path, str(other))
    assert "이 결과는 판 0.3.0 에서 만들었고 지금은 판 %s 입니다. 값이 다를 수 있습니다." % engine.VERSION in text
    S.compare_results(a, b)


def test_json_경로의_사진이_바뀌었으면_photos_의_같은_사진을_쓴다(tmp_path, grains):
    """검증 재수정 N1: json 의 path 에 내용이 바뀐 파일이 남아 있어도 --photos 에 SHA-256 이 같은 원래 파일이 있으면
    그 파일로 다시 돌립니다(실패 글의 권고 '같은 원본 파일을 찾아 --photos 로 그 폴더를 주십시오' 대로 하면 풀려야 함)."""
    from plantimg.api import read_image, write_image
    src = tmp_path / "원본"
    shutil.copytree(grains["folder"], src)
    keep = tmp_path / "원래 사진 (보관)"
    shutil.copytree(grains["folder"], keep)
    info = {"folder": str(src), "photos": grains["photos"]}
    api = S.client(tmp_path, name="A")
    try:
        for pid in api.open(*_paths(info)):
            api.load(pid)
            api.analyze(pid)
        a = S.export(api)["folder"]
    finally:
        _close(api)
    target = os.path.join(str(src), grains["photos"][1])
    rgb = read_image(target)
    rgb[0, 0] = 255 - rgb[0, 0]
    write_image(target, rgb)
    # --photos 없이는 앞과 같이 sha_mismatch(종료 1)
    rerun(tmp_path, a, code=1, out_name="B0")
    b, text = rerun(tmp_path, a, extra=["--photos", keep], code=0)
    assert "실패 ·" not in text and "분석 3장, 실패 0장" in text, text
    S.compare_results(a, b)
    # --photos 에도 바뀐 파일만 있으면 여전히 sha_mismatch 이고, 실패 목록의 폴더는 --photos 쪽이 아니라 json 쪽입니다
    other = tmp_path / "바뀐 것만"
    shutil.copytree(src, other)
    b2, _ = rerun(tmp_path, a, extra=["--photos", other], code=1, out_name="B2")
    rows, _ = S.read_csv_rows(os.path.join(b2, "실패_목록.csv"))
    assert [(r[0], r[2]) for r in rows[1:]] == [(grains["photos"][1], "sha_mismatch")]
