"""plantimg/recipes/seed_shape.json 과 plantimg.recipes.load_recipe(2026-12-09 더함, docs/PHASE4_PLAN.md 1장·10장).

'종자 형태' 레시피 파일에는 이름, 엔진 레시피 '종자', 기본 정의 Feret, 분리 방식(자동 임계값)만 둡니다.
엔진 기본값(RECIPE_DEFAULTS['종자'])은 다시 적지 않습니다(두 곳에 값이 생기지 않게).
"""

import datetime
import json
import os

import pytest

from plantimg.export import export_folder_name
from plantimg.pipeline import RECIPE_DEFAULTS, SETTING_KEYS
from plantimg.recipes import DEFINITIONS, RECIPE_DIR, RecipeError, list_recipes, load_recipe


def test_종자_형태_레시피():
    r = load_recipe()
    assert r["id"] == "seed_shape" and r == load_recipe("seed_shape")
    assert r["name"] == "종자 형태"
    assert r["engine_recipe"] == "종자" and r["engine_recipe"] in RECIPE_DEFAULTS
    # SG 3단계(2026-12-10): 네 번째 정의 'SG' 를 맨 뒤에 더했습니다(앞의 셋과 순서는 그대로, 기본 정의는 Feret 그대로)
    assert r["definition"] == "Feret" and DEFINITIONS == ("Feret", "타원", "사각형") + ("SG",)
    assert r["segmentation"] == {"kind": "auto_threshold", "default_method": "otsu",
                                 "methods": ["otsu", "triangle", "manual"]}
    assert r["settings"] == {}
    assert "seed_shape" in list_recipes()
    assert export_folder_name(r["name"], datetime.datetime(2026, 12, 9, 15, 30, 0)) == "20261209_153000_종자_형태"


def test_엔진_기본값을_다시_적지_않는다():
    with open(os.path.join(RECIPE_DIR, "seed_shape.json"), encoding="utf-8") as f:
        data = json.load(f)

    def keys(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                yield k
                yield from keys(v)
        elif isinstance(obj, list):
            for v in obj:
                yield from keys(v)

    assert not set(keys(data)) & set(SETTING_KEYS)


@pytest.mark.parametrize("change, words", [
    ({"format": "옛 형식"}, "format"),
    ({"name": " "}, "name"),
    ({"engine_recipe": "벼"}, "engine_recipe"),
    ({"definition": "최대"}, "definition"),
    ({"segmentation": {"kind": "samples"}}, "segmentation"),
    ({"segmentation": {"kind": "auto_threshold", "default_method": "otsu", "methods": ["otsu", "huang"]}}, "methods"),
    ({"segmentation": {"kind": "auto_threshold", "default_method": "triangle", "methods": ["otsu"]}}, "default_method"),
    ({"settings": {"split": True, "모름": 1}}, "settings"),
])
def test_약속과_다른_레시피는_RecipeError(tmp_path, change, words):
    with open(os.path.join(RECIPE_DIR, "seed_shape.json"), encoding="utf-8") as f:
        data = json.load(f)
    data.update(change)
    p = tmp_path / "고친 레시피.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(RecipeError, match=words):
        load_recipe(str(p))


def test_엔진_설정을_덮어쓰는_키는_받는다(tmp_path):
    with open(os.path.join(RECIPE_DIR, "seed_shape.json"), encoding="utf-8") as f:
        data = json.load(f)
    data["settings"] = {"split": True}
    p = tmp_path / "분리 켬.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    r = load_recipe(str(p))
    assert r["settings"] == {"split": True} and r["id"] == "분리 켬"


def test_없는_레시피와_JSON_아닌_파일(tmp_path):
    with pytest.raises(RecipeError, match="찾지 못했습니다"):
        load_recipe("없는_레시피")
    p = tmp_path / "깨진.json"
    p.write_text("{", encoding="utf-8")
    with pytest.raises(RecipeError, match="읽지 못했습니다"):
        load_recipe(str(p))
    with pytest.raises(RecipeError):
        load_recipe("")
