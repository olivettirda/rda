"""'내 레시피' 저장과 읽기(DESIGN_P5 2.6·3.7, 시험 계획 6.2 ④) [C-15]."""

import datetime
import json
import os
import sys
import threading

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from p5_helpers import ROOT, make_client, make_scenes, pick_all, put_recipe  # noqa: E402
from test_app_api import assert_error  # noqa: E402

from plantimg.app import __main__ as launcher  # noqa: E402
from plantimg.app import session as session_mod  # noqa: E402
from plantimg.app.paths import DEFAULT_MY_RECIPES_DIR, DEFAULT_RESULTS_DIR  # noqa: E402
from plantimg.recipes import RecipeError, load_recipe  # noqa: E402

LEAF_ORDER = ["배경", "건전", "황화", "괴사"]
NOTE = "plantimg 화면의 [레시피로 저장]으로 만든 레시피입니다."
TEXT = {
    "recipe_name_empty": ("레시피 이름이 비어 있습니다.", "이름을 넣어 주십시오."),
    "recipe_name_long": ("레시피 이름은 40자까지 쓸 수 있습니다.", "더 짧은 이름을 넣어 주십시오."),
    "recipe_name_chars": ("레시피 이름에 파일 이름으로 쓸 수 없는 글자가 있습니다.",
                          "빗금, 쌍점, 별표, 물음표, 큰따옴표, 꺾쇠, 세로줄과 줄바꿈을 빼 주십시오."),
    "recipe_name_builtin": ("기본 레시피와 같은 이름은 쓸 수 없습니다.", "다른 이름을 넣어 주십시오."),
    "recipe_exists": ("같은 이름의 내 레시피가 있습니다.", "덮어쓰려면 [덮어쓰기]를 눌러 주십시오."),
    "recipe_in_use": ("이 레시피로 분석한 사진이 열려 있어 덮어쓰지 않았습니다.", "다른 이름으로 저장해 주십시오."),
    "recipe_save_unavailable": ("'내 레시피' 폴더가 정해지지 않아 저장하지 않았습니다.",
                                "실행.bat 으로 프로그램을 다시 시작해 주십시오."),
    "recipe_save_failed": ("레시피 파일을 저장하지 못했습니다.", "'내 레시피' 폴더에 쓸 수 있는지 확인해 주십시오."),
    "recipe_no_category": ("배경이 아닌 범주가 없어 레시피로 저장하지 않았습니다.",
                           "[범주 더하기]로 잴 범주를 하나 이상 더해 주십시오."),
    "recipe_name_reserved": ("'%s'은(는) Windows가 쓰는 이름이라 파일 이름으로 쓸 수 없습니다.",
                             "다른 이름을 넣어 주십시오."),
}


def fail(resp, status, code, arg=None):
    assert_error(resp, status, code)
    err = resp.get_json()["error"]
    message, advice = TEXT[code]
    if arg is not None:
        message = message % arg
    assert (err["message"], err["advice"]) == (message, advice)
    return resp.get_json()


@pytest.fixture(scope="module")
def scenes(tmp_path_factory):
    return make_scenes(tmp_path_factory.mktemp("장면 (저장)"))


@pytest.fixture
def api(tmp_path):
    client = make_client(tmp_path)
    yield client
    client.session.close()


def save(api, name, overwrite=False, image_id=None):
    body = {"name": name, "overwrite": overwrite}
    if image_id is not None:
        body["image_id"] = image_id
    return api.post("/api/recipes", body)


def files(folder):
    return sorted(os.listdir(folder)) if os.path.isdir(folder) else []


def lesion_with_points(api, scenes):
    (a,) = api.open(scenes["leaf"]["path"])
    assert put_recipe(api, "leaf_lesion").status_code == 200
    api.load(a)
    pick_all(api, a, scenes["leaf"]["points"], LEAF_ORDER)
    return a


def test_저장한_파일의_내용과_다시_읽기(api, scenes, tmp_path):
    a = lesion_with_points(api, scenes)
    api.analyze(a, settings={"fill": True})
    folder = api.session.my_recipes_dir
    assert files(folder) == []                       # 폴더는 저장할 때만 만듦
    r = save(api, "내 잎 병반", image_id=a)
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    path = os.path.join(folder, "내 잎 병반.json")
    assert body["saved"] == {"id": "user:내 잎 병반", "name": "내 잎 병반", "file": os.path.abspath(path)}
    assert body["overwritten"] is False
    assert [x["id"] for x in body["recipes"]][-1] == "user:내 잎 병반"
    assert files(folder) == ["내 잎 병반.json"]
    with open(path, "rb") as f:
        raw = f.read()
    assert "내 잎 병반".encode("utf-8") in raw and raw.endswith(b"}\n") and b'\n  "name"' in raw
    data = json.loads(raw.decode("utf-8"))
    base = load_recipe("leaf_lesion")
    assert set(data) == set(base) - {"id"} | {"based_on", "saved_at"}
    assert "id" not in data and "group" not in data and "file" not in data
    assert data["name"] == "내 잎 병반" and data["based_on"] == "leaf_lesion" and data["note"] == NOTE
    assert datetime.datetime.fromisoformat(data["saved_at"]).tzinfo is not None
    assert data["settings"] == {"fill": True}
    assert data["segmentation"] == {"kind": "samples"}
    for k in ("format", "engine_recipe", "definition", "with_color"):
        assert data[k] == base[k]
    samples = api.session.current_samples["leaf_lesion"]
    assert data["categories"] == [{"name": c["name"], "background": c["background"],
                                   "points": [{k: p[k] for k in ("rgb", "x", "y", "image")} for p in c["points"]]}
                                  for c in samples]
    assert all("image_id" not in p for c in data["categories"] for p in c["points"])
    loaded = load_recipe(path)                       # 1.2 규칙으로 다시 읽힘
    assert loaded["id"] == "내 잎 병반"
    # 지금 레시피는 바꾸지 않음
    assert api.get("/api/state").get_json()["recipe_id"] == "leaf_lesion"
    # 새 세션(같은 폴더)에서 '내 레시피' 로 보이고 지금 표본색은 파일의 점
    api2 = make_client(tmp_path, name="결과2")
    try:
        st = api2.get("/api/state").get_json()
        mine = [x for x in st["recipes"] if x["id"] == "user:내 잎 병반"]
        assert len(mine) == 1 and mine[0]["group"] == "내 레시피" and mine[0]["file"] == os.path.abspath(path)
        assert [x["id"] for x in st["recipes"]][:4] == ["seed_shape", "seed_color", "leaf_shape", "leaf_lesion"]
        assert mine[0]["samples"] == [dict(c, points=[dict(p, image_id=None) for p in c["points"]])
                                      for c in data["categories"]]
        held = api2.session.recipes["user:내 잎 병반"]
        assert "group" not in held and "file" not in held
        assert held == dict(loaded, id="user:내 잎 병반")
        assert st["recipes_skipped"] == []
        # 그 레시피로 고른 사진의 표본은 다 차 있어 바로 분석할 수 있음
        (b,) = api2.open(scenes["leaf"]["path"])
        assert put_recipe(api2, "user:내 잎 병반").status_code == 200
        s = api2.info(b)["settings"]
        assert s["samples_missing"] == [] and s["given"] == {"fill": True}
        res = api2.analyze(b)
        assert res["n_rows"] == 2
    finally:
        api2.session.close()


def test_자동_임계값_레시피는_사진의_방법을_default_method_로(api, scenes):
    (a,) = api.open(scenes["seed"]["path"])
    api.load(a)
    api.analyze(a, method="triangle", settings={"split": True})
    r = save(api, "낟알 세모", image_id=a)
    assert r.status_code == 200
    with open(r.get_json()["saved"]["file"], encoding="utf-8") as f:
        data = json.load(f)
    assert data["segmentation"] == {"kind": "auto_threshold", "default_method": "triangle",
                                    "methods": ["otsu", "triangle", "manual"]}
    assert data["settings"] == {"split": True} and data["based_on"] == "seed_shape"
    assert "categories" not in data
    # image_id 가 없으면 레시피 파일 값 그대로
    r = save(api, "낟알 그대로")
    with open(r.get_json()["saved"]["file"], encoding="utf-8") as f:
        data = json.load(f)
    assert data["segmentation"] == load_recipe("seed_shape")["segmentation"] and data["settings"] == {}


def test_같은_이름과_덮어쓰기와_쓰는_중인_레시피(api, scenes):
    folder = api.session.my_recipes_dir
    assert save(api, "내 레시피 하나").status_code == 200
    fail(save(api, "내 레시피 하나"), 409, "recipe_exists")
    fail(save(api, "내 레시피 하나".upper()), 409, "recipe_exists")      # 한글은 그대로라 같은 이름
    assert save(api, "Abc").status_code == 200
    fail(save(api, "aBC"), 409, "recipe_exists")                         # 대소문자 무시
    r = save(api, "내 레시피 하나", overwrite=True)
    assert r.status_code == 200 and r.get_json()["overwritten"] is True
    # 그 레시피를 쓰는 사진이 열려 있으면 덮어쓰지 않음
    assert put_recipe(api, "user:내 레시피 하나").status_code == 200
    (a,) = api.open(scenes["seed"]["path"])
    assert api.info(a)["settings"]["recipe"] == "user:내 레시피 하나"
    before = files(folder)
    with open(os.path.join(folder, "내 레시피 하나.json"), "rb") as f:
        old = f.read()
    fail(save(api, "내 레시피 하나", overwrite=True), 409, "recipe_in_use")
    with open(os.path.join(folder, "내 레시피 하나.json"), "rb") as f:
        assert f.read() == old
    assert files(folder) == before


def test_지금_레시피를_덮어쓰면_지금_레시피도_새_파일(api, scenes):
    assert save(api, "바꿀 레시피").status_code == 200
    assert put_recipe(api, "user:바꿀 레시피").status_code == 200
    # 지금 레시피를 다른 표본색 레시피로 바꾸지 않고, 쓰는 사진 없이 같은 이름으로 다시 저장
    r = save(api, "바꿀 레시피", overwrite=True)
    assert r.status_code == 200
    held = api.session.recipes["user:바꿀 레시피"]
    assert api.session.recipe is held
    assert api.get("/api/state").get_json()["recipe_id"] == "user:바꿀 레시피"
    (a,) = api.open(scenes["seed"]["path"])
    assert api.info(a)["settings"]["recipe"] == "user:바꿀 레시피"


@pytest.mark.parametrize("name, code", [
    ("", "recipe_name_empty"), (None, "recipe_name_empty"), ("가" * 41, "recipe_name_long"),
    ("a/b", "recipe_name_chars"), ("a:b", "recipe_name_chars"), ("끝 빈칸 ", "recipe_name_chars"),
    ("CON", "recipe_name_reserved"), ("con.txt", "recipe_name_reserved"), ("LPT1", "recipe_name_reserved"),
    ("종자 형태", "recipe_name_builtin"), ("잎 변색·병반", "recipe_name_builtin"),
])
def test_이름_규칙(api, name, code):
    # 재수정 UI-10: Windows 예약 이름은 '글자' 문제가 아니므로 따로 알립니다(글에 받은 이름을 넣음)
    fail(save(api, name), 400, code, arg=(name,) if code == "recipe_name_reserved" else None)
    assert files(api.session.my_recipes_dir) == []


def test_배경_범주만_남은_표본색은_저장하지_않고_까닭을_알린다(api, scenes):
    """재수정 V5N-01: 배경이 아닌 범주가 없으면 파일을 쓰기 전에 400 recipe_no_category(전에는 500 recipe_save_failed)."""
    a = lesion_with_points(api, scenes)
    for n in ("건전", "황화", "괴사"):
        r = api.post("/api/images/%s/samples" % a, {"action": "remove_category", "category": n,
                                                     "base_version": api.version(a)})
        assert r.status_code == 200, r.get_json()
    fail(save(api, "배경만", image_id=a), 400, "recipe_no_category")
    assert files(api.session.my_recipes_dir) == []


def test_쓰기에_실패하면_500_이고_남은_파일이_없다(api, monkeypatch):
    folder = api.session.my_recipes_dir
    real = os.replace

    def refuse(src, dst):
        raise PermissionError(13, "쓸 수 없음(시험)", dst)

    monkeypatch.setattr(session_mod.os, "replace", refuse)
    body = fail(save(api, "못 쓰는 레시피"), 500, "recipe_save_failed")
    assert "쓸 수 없음" in body["error"].get("detail", "")
    assert files(folder) == []
    monkeypatch.setattr(session_mod.os, "replace", real)
    # 다시 읽기에 실패하면 쓴 파일을 지우고 500
    monkeypatch.setattr(session_mod.engine, "load_recipe",
                        lambda path=None: (_ for _ in ()).throw(RecipeError("시험: 읽지 못함")))
    fail(save(api, "못 읽는 레시피"), 500, "recipe_save_failed")
    assert files(folder) == []
    assert "user:못 읽는 레시피" not in api.session.recipes


def test_폴더_자리가_파일이면_500(tmp_path):
    with open(str(tmp_path / "파일 자리"), "w", encoding="utf-8") as f:
        f.write("폴더가 아님")
    api = make_client(tmp_path, my_recipes_dir="파일 자리")
    try:
        fail(save(api, "어디에도"), 500, "recipe_save_failed")
    finally:
        api.session.close()


def test_권한_없는_폴더면_500_이고_남은_파일이_없다(tmp_path):
    """권한 0o500 폴더(root 는 권한을 무시하므로 root 가 아닐 때만 쓰기가 막히는지 확인)."""
    folder = tmp_path / "잠긴 폴더"
    folder.mkdir()
    os.chmod(str(folder), 0o500)
    api = make_client(tmp_path, my_recipes_dir="잠긴 폴더")
    try:
        r = save(api, "잠김")
        if os.geteuid() != 0:
            fail(r, 500, "recipe_save_failed")
            assert files(str(folder)) == []
        else:
            assert r.status_code == 200          # root: 쓰기가 막히지 않음(이 갈래는 위 시험이 대신 확인)
    finally:
        os.chmod(str(folder), 0o700)
        api.session.close()


def test_망가진_내_레시피_파일은_건너뛰고_알린다(tmp_path):
    folder = tmp_path / "내 레시피"
    folder.mkdir()
    (folder / "망가짐.json").write_text("{ 이건 JSON 이 아님", encoding="utf-8")
    good = dict(load_recipe("leaf_shape"), name="좋은 것")
    del good["id"]
    (folder / "좋은 것.json").write_text(json.dumps(good, ensure_ascii=False), encoding="utf-8")
    (folder / "메모.txt").write_text("json 이 아니라 읽지 않음", encoding="utf-8")
    api = make_client(tmp_path)
    try:
        st = api.get("/api/state").get_json()
        assert [x["file"] for x in st["recipes_skipped"]] == ["망가짐.json"]
        assert st["recipes_skipped"][0]["message"]
        assert [x["id"] for x in st["recipes"]] == ["seed_shape", "seed_color", "leaf_shape", "leaf_lesion",
                                                   "seed_shape_samples", "user:좋은 것"]   # Phase 11(P11-C) 다섯째
        assert st["recipes"][-1]["group"] == "내 레시피"
    finally:
        api.session.close()


def test_내_레시피_폴더가_없으면_목록에_없고_저장은_409(tmp_path):
    api = make_client(tmp_path, my_recipes_dir=None)
    try:
        st = api.get("/api/state").get_json()
        assert st["my_recipes_dir"] is None
        assert [x["group"] for x in st["recipes"]] == ["기본"] * 5            # Phase 11(P11-C): 기본 다섯
        fail(save(api, "아무거나"), 409, "recipe_save_unavailable")
        fail(api.post("/api/recipes", {"name": ""}), 409, "recipe_save_unavailable")
    finally:
        api.session.close()


# ---------------------------------------------------------------------------
# __main__ 의 --my-recipes 와 기본값 [C-15]
# ---------------------------------------------------------------------------

def run_main(argv, monkeypatch):
    seen = {}
    real = session_mod.Session

    class Recording(real):
        def __init__(self, *args, **kw):
            seen.update(kw)
            super().__init__(*args, **kw)

    monkeypatch.setattr(session_mod, "Session", Recording)
    monkeypatch.setenv("PLANTIMG_NO_BROWSER", "1")
    ready = threading.Event()
    box = {}

    def on_ready(server):
        box["server"] = server
        ready.set()

    def target():
        box["code"] = launcher.main(argv, open_browser=lambda url: None, ready=on_ready)

    t = threading.Thread(target=target, daemon=True)
    t.start()
    assert ready.wait(60)
    box["server"].shutdown()
    t.join(60)
    assert box["code"] == 0
    return seen


def test_main_은_my_recipes_를_세션에_넘긴다(tmp_path, monkeypatch, capsys):
    mine = tmp_path / "다른 곳" / "내 레시피들"
    seen = run_main(["--port", "0", "--results", str(tmp_path / "결과"), "--my-recipes", str(mine)], monkeypatch)
    assert seen["my_recipes_dir"] == os.path.abspath(str(mine))
    out = capsys.readouterr().out
    assert launcher.TEXT_MY_RECIPES % os.path.abspath(str(mine)) in out
    assert not mine.exists()                     # 시작할 때 폴더를 만들지 않음


def test_기본값은_결과_폴더와_상관없는_저장소_뿌리의_내_레시피(tmp_path, monkeypatch, capsys):
    assert DEFAULT_MY_RECIPES_DIR == os.path.join(os.path.dirname(DEFAULT_RESULTS_DIR), "내 레시피")
    assert os.path.dirname(DEFAULT_MY_RECIPES_DIR) == ROOT
    existed = os.path.exists(DEFAULT_MY_RECIPES_DIR)
    seen = run_main(["--port", "0", "--results", str(tmp_path / "결과")], monkeypatch)
    assert seen["my_recipes_dir"] == os.path.abspath(DEFAULT_MY_RECIPES_DIR)
    assert os.path.exists(DEFAULT_MY_RECIPES_DIR) == existed
    capsys.readouterr()
    with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as f:
        assert "내 레시피/" in f.read().splitlines()
