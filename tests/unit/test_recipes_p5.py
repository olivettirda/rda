"""Phase 5 레시피 파일·불러오기·이름 규칙(DESIGN_P5 1장, 시험 계획 6.2 ①)."""

import copy
import hashlib
import json
import os

import pytest

from plantimg.recipes import (
    BUILTIN_NAMES,
    BUILTIN_ORDER,
    MAX_CATEGORIES,
    MAX_POINTS,
    RECIPE_DIR,
    RecipeError,
    category_name_problem,
    list_recipes,
    load_recipe,
    recipe_name_problem,
)

# 1bf70fc 의 load_recipe('seed_shape') 그대로(바탕 트리에서 실행해 얻은 값을 글자 그대로 적음)
SEED_SHAPE_1BF70FC = {
    "format": "plantimg.recipe/1", "name": "종자 형태", "engine_recipe": "종자", "definition": "Feret",
    "segmentation": {"kind": "auto_threshold", "default_method": "otsu", "methods": ["otsu", "triangle", "manual"]},
    "settings": {},
    "note": "붙은 물체 분리, 구멍 메우기, 가장자리 물체 제외, 최소 면적, 까락·지경 제거(기본 끔)의 기본값은 엔진 레시피"
            "(plantimg.pipeline.RECIPE_DEFAULTS['종자'])에서 옵니다. 두 곳에 값이 생기지 않게 여기에 다시 적지 "
            "않습니다. 표본색(스포이트) 분리는 Phase 5에 넣습니다.",
    "id": "seed_shape",
}
SEED_SHAPE_SHA256 = "fd7f15a72ae88c6ac0d1ac106bf423b6b9fc7bacbb7b8c75a42d2dcc4549baa2"

# DESIGN_P5 1.1 의 세 파일(읽은 dict = 파일 내용 + id)
EXPECTED = {
    "seed_color": {
        "format": "plantimg.recipe/1", "name": "종자 색 비율", "engine_recipe": "종자", "definition": "Feret",
        "segmentation": {"kind": "samples"},
        "categories": [{"name": "배경", "background": True}, {"name": "투명부", "background": False},
                       {"name": "백색부", "background": False}],
        "with_color": True, "settings": {},
        "note": "표본색 분류(docs/SPEC.md 5.1)로 물체를 나누고, 물체마다 범주별 면적 비율과 평균 색을 냅니다. 범주는 "
                "배경, 투명부, 백색부이고 표본색은 화면에서 스포이트로 찍습니다(처음에는 비어 있음). 엔진 레시피가 "
                "'종자'라서 SG 여섯 열도 결과표 맨 끝에 나옵니다. 붙은 물체 분리 등 기본값은 엔진 레시피"
                "(plantimg.pipeline.RECIPE_DEFAULTS['종자'])에서 옵니다.",
        "id": "seed_color"},
    "leaf_shape": {
        "format": "plantimg.recipe/1", "name": "잎 면적·형태", "engine_recipe": "잎", "definition": "Feret",
        "segmentation": {"kind": "auto_threshold", "default_method": "otsu",
                         "methods": ["otsu", "triangle", "manual"]},
        "with_color": True, "settings": {},
        "note": "자동 임계값으로 잎을 나누고 면적·형태와 평균 색을 냅니다. 색 범주는 없습니다. 기본값(구멍 메우기 끔, "
                "가장자리 물체 제외 끔 등)은 엔진 레시피(plantimg.pipeline.RECIPE_DEFAULTS['잎'])에서 옵니다.",
        "id": "leaf_shape"},
    "leaf_lesion": {
        "format": "plantimg.recipe/1", "name": "잎 변색·병반", "engine_recipe": "잎", "definition": "Feret",
        "segmentation": {"kind": "samples"},
        "categories": [{"name": "배경", "background": True}, {"name": "건전", "background": False},
                       {"name": "황화", "background": False}, {"name": "괴사", "background": False}],
        "with_color": True, "settings": {},
        "note": "표본색 분류(docs/SPEC.md 5.1)로 잎을 나누고, 잎마다 건전·황화·괴사의 면적 비율과 평균 색을 냅니다. "
                "표본색은 화면에서 스포이트로 찍습니다(처음에는 비어 있음). 기본값은 엔진 레시피"
                "(plantimg.pipeline.RECIPE_DEFAULTS['잎'])에서 옵니다.",
        "id": "leaf_lesion"},
}


def test_seed_shape_는_1bf70fc_와_같다():
    assert load_recipe("seed_shape") == SEED_SHAPE_1BF70FC
    assert load_recipe() == SEED_SHAPE_1BF70FC
    with open(os.path.join(RECIPE_DIR, "seed_shape.json"), "rb") as f:
        assert hashlib.sha256(f.read()).hexdigest() == SEED_SHAPE_SHA256


@pytest.mark.parametrize("rid", sorted(EXPECTED))
def test_새_레시피_세_파일(rid):
    assert load_recipe(rid) == EXPECTED[rid]
    with open(os.path.join(RECIPE_DIR, rid + ".json"), "rb") as f:
        raw = f.read()
    assert not raw.startswith(b"\xef\xbb\xbf") and raw.endswith(b"}\n") and not raw.endswith(b"\n\n")
    # 새 키를 기본값으로 채우지 않습니다(1.2)
    assert "based_on" not in load_recipe(rid) and "saved_at" not in load_recipe(rid)


def test_목록과_순서():
    # Phase 11(결정 P11-C): 다섯째 기본 레시피 seed_shape_samples('종자 형태(표본색)')를 맨 끝에 더함(docs/DECISIONS.md)
    assert list_recipes() == ["leaf_lesion", "leaf_shape", "seed_color", "seed_shape", "seed_shape_samples"]
    assert BUILTIN_ORDER == ("seed_shape", "seed_color", "leaf_shape", "leaf_lesion", "seed_shape_samples")
    assert BUILTIN_NAMES == tuple(load_recipe(r)["name"] for r in BUILTIN_ORDER)


def test_돌려준_범주를_고쳐도_다음_불러오기에_영향이_없다():
    a = load_recipe("leaf_lesion")
    a["categories"][1]["name"] = "고침"
    a["categories"].append({"name": "더함", "background": False})
    assert load_recipe("leaf_lesion") == EXPECTED["leaf_lesion"]


def _write(tmp_path, data, name="시험.json"):
    path = tmp_path / name
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return str(path)


def _lesion(**change):
    d = {k: copy.deepcopy(v) for k, v in EXPECTED["leaf_lesion"].items() if k != "id"}
    d.update(change)
    return d


POINT = {"rgb": [58, 132, 53], "x": 385, "y": 137, "image": "잎두장_번짐.png"}


@pytest.mark.parametrize("data, words", [
    (_lesion(segmentation={"kind": "color_range"}), "segmentation.kind"),
    (_lesion(segmentation={"kind": "samples", "methods": ["otsu"]}), "methods"),
    (_lesion(segmentation={"kind": "samples", "default_method": "otsu"}), "methods"),
    ({k: v for k, v in _lesion().items() if k != "categories"}, "categories"),
    (_lesion(categories=[{"name": "배경", "background": True}]), "2개 이상"),
    (_lesion(categories=[{"name": "건전", "background": False}, {"name": "황화", "background": False}]), "정확히 하나"),
    (_lesion(categories=[{"name": "배경", "background": True}, {"name": "배경", "background": True}]), "배경"),
    (_lesion(categories=[{"name": "바탕", "background": True}, {"name": "건전", "background": False}]), "배경"),
    (_lesion(categories=[{"name": "배경", "background": True}, {"name": "=건전", "background": False}]),
     "category_name_start"),
    (_lesion(categories=[{"name": "배경", "background": True}, {"name": "a,b", "background": False}]),
     "category_name_chars"),
    (_lesion(categories=[{"name": "배경", "background": True}, {"name": "건전", "background": False},
                         {"name": "건전", "background": False}]), "category_name_taken"),
    (_lesion(categories=[{"name": "배경", "background": True}, {"name": "건전"}]), "background"),
    (_lesion(categories=[{"name": "배경", "background": True}] + [{"name": "c%d" % i, "background": False}
                                                                for i in range(MAX_CATEGORIES)]), "이하"),
    (_lesion(categories=[{"name": "배경", "background": True},
                         {"name": "건전", "background": False, "points": [dict(POINT, rgb=[1, 2])]}]), "points"),
    (_lesion(categories=[{"name": "배경", "background": True},
                         {"name": "건전", "background": False, "points": [dict(POINT, x=-1)]}]), "points"),
    (_lesion(categories=[{"name": "배경", "background": True},
                         {"name": "건전", "background": False, "points": [dict(POINT, rgb=[1, 2, 256])]}]), "points"),
    (_lesion(categories=[{"name": "배경", "background": True},
                         {"name": "건전", "background": False, "points": [dict(POINT, x=1.5)]}]), "points"),
    (_lesion(categories=[{"name": "배경", "background": True},
                         {"name": "건전", "background": False, "points": [POINT] * (MAX_POINTS + 1)}]), "points"),
    (_lesion(with_color="예"), "with_color"),
    (_lesion(based_on=3), "based_on"),
    (dict(EXPECTED["leaf_shape"], categories=[{"name": "배경", "background": True}]), "categories"),
])
def test_거절_규칙(tmp_path, data, words):
    data = {k: v for k, v in data.items() if k != "id"}
    with pytest.raises(RecipeError) as e:
        load_recipe(_write(tmp_path, data))
    assert words in str(e.value)


def test_기존_거절_글에_segmentation_이_든다(tmp_path):
    base = {k: v for k, v in SEED_SHAPE_1BF70FC.items() if k != "id"}
    with pytest.raises(RecipeError, match="segmentation"):
        load_recipe(_write(tmp_path, dict(base, segmentation={"kind": "samples"})))


def test_내_레시피_꼴은_읽힌다(tmp_path):
    data = _lesion(name="내 잎 병반", based_on="leaf_lesion", saved_at="2026-12-20T10:00:00+09:00",
                   categories=[{"name": "배경", "background": True, "points": [POINT]},
                               {"name": "건전", "background": False, "points": []}])
    r = load_recipe(_write(tmp_path, data, "내 잎 병반.json"))
    assert r["id"] == "내 잎 병반"
    assert r["categories"][0]["points"] == [POINT]
    r["categories"][0]["points"][0]["rgb"][0] = 0
    assert load_recipe(_write(tmp_path, data, "내 잎 병반.json"))["categories"][0]["points"][0]["rgb"][0] == 58


@pytest.mark.parametrize("name, others, background, code", [
    ("", (), False, "category_name_empty"),
    (None, (), False, "category_name_empty"),
    ("가" * 20, (), False, None),
    ("가" * 21, (), False, "category_name_long"),
    ("a,b", (), False, "category_name_chars"),
    ('a"b', (), False, "category_name_chars"),
    ("a\nb", (), False, "category_name_chars"),
    ("a\tb", (), False, "category_name_chars"),
    ("=1", (), False, "category_name_start"),
    ("+a", (), False, "category_name_start"),
    ("-a", (), False, "category_name_start"),
    ("@a", (), False, "category_name_start"),
    ("a-b", (), False, None),
    ("a=b", (), False, None),
    ("배경", (), False, "category_name_reserved"),
    ("배경으로분류", (), False, "category_name_reserved"),
    ("배경", (), True, None),
    ("건전", ("배경", "건전"), False, "category_name_taken"),
    ("건전", ("배경", "건전 "), False, None),
    ("Abc", ("abc",), False, None),
    # 표 순서대로 첫 code 하나: 길면서 쉼표 → long, 쉼표이면서 '=' 시작 → chars
    ("," * 21, (), False, "category_name_long"),
    ("=a,b", (), False, "category_name_chars"),
    ("=배경", ("=배경",), False, "category_name_start"),
])
def test_범주_이름_규칙(name, others, background, code):
    assert category_name_problem(name, others, background=background) == code


@pytest.mark.parametrize("name, code", [
    ("", "recipe_name_empty"),
    (None, "recipe_name_empty"),
    ("가" * 40, None),
    ("가" * 41, "recipe_name_long"),
    ("a/b", "recipe_name_chars"),
    ("a\\b", "recipe_name_chars"),
    ("a:b", "recipe_name_chars"),
    ("a*b", "recipe_name_chars"),
    ("a?b", "recipe_name_chars"),
    ('a"b', "recipe_name_chars"),
    ("a<b", "recipe_name_chars"),
    ("a>b", "recipe_name_chars"),
    ("a|b", "recipe_name_chars"),
    ("a\tb", "recipe_name_chars"),
    (".숨김", "recipe_name_chars"),
    ("끝점.", "recipe_name_chars"),
    ("끝 빈칸 ", "recipe_name_chars"),
    ("CON", "recipe_name_reserved"),                 # 재수정 UI-10: 예약 이름은 따로
    ("con.", "recipe_name_chars"),
    ("con.txt", "recipe_name_reserved"),
    ("Lpt9", "recipe_name_reserved"),
    ("COM10", None),
    ("=수식", None),
    ("종자 형태", "recipe_name_builtin"),
    ("잎 변색·병반", "recipe_name_builtin"),
    ("내 잎 병반", None),
    ("가" * 41 + "/", "recipe_name_long"),
])
def test_레시피_이름_규칙(name, code):
    assert recipe_name_problem(name) == code
