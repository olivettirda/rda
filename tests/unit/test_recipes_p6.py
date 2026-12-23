"""Phase 6 부분 영역 레시피 둘과 parts 키 검증(설계 1.1·1.2·1.3)."""

import copy
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from plantimg import recipes  # noqa: E402
from plantimg.recipes import RecipeError, load_part_recipe, load_recipe  # noqa: E402


def test_two_part_recipes():
    e = load_part_recipe("embryo_area")
    s = load_part_recipe("stem_section")
    assert (e["id"], e["name"], e["engine_recipe"]) == ("embryo_area", "배 면적비", "종자")
    # rest_category(배유)는 주 작업자 고침 R1(2026-12-20)에서 더함: 배·배유 색 범주 열을 내지 않음
    assert e["parts"] == {"kind": "embryo", "category": "배", "default_source": "color", "rest_category": "배유"}
    assert [c["name"] for c in e["categories"]] == ["배경", "배유", "배"]
    assert (s["id"], s["name"], s["engine_recipe"]) == ("stem_section", "줄기 단면", "줄기 단면")
    assert s["parts"] == {"kind": "lumen"}
    assert [c["name"] for c in s["categories"]] == ["배경", "조직"]
    assert e["segmentation"] == {"kind": "samples"} and s["segmentation"] == {"kind": "samples"}
    assert recipes.PART_RECIPE_ORDER == ("embryo_area", "stem_section")
    assert recipes.PART_RECIPE_NAMES == ("배 면적비", "줄기 단면")
    # 레시피 note 는 '배_비율_%' 열을 내지 않는다고 적습니다(5.1, C-03)
    assert "배_비율_%" in e["note"] and "무게비가 아닙니다" in e["note"]
    assert "배 비율" not in e["note"] + s["note"]


def test_builtin_list_unchanged():
    # 부분 영역 레시피는 기본 목록에 들지 않습니다. Phase 11(결정 P11-C)에 '종자 형태(표본색)'만 맨 끝에 더했습니다.
    assert recipes.list_recipes() == ["leaf_lesion", "leaf_shape", "seed_color", "seed_shape", "seed_shape_samples"]
    assert recipes.BUILTIN_ORDER == ("seed_shape", "seed_color", "leaf_shape", "leaf_lesion", "seed_shape_samples")
    assert recipes.BUILTIN_NAMES == ("종자 형태", "종자 색 비율", "잎 면적·형태", "잎 변색·병반", "종자 형태(표본색)")
    for rid in recipes.list_recipes():
        assert "parts" not in load_recipe(rid)


def _write(tmp_path, data, name="r.json"):
    path = os.path.join(str(tmp_path), name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return path


def _base():
    with open(os.path.join(recipes.PART_RECIPE_DIR, "embryo_area.json"), encoding="utf-8") as f:
        return json.load(f)


@pytest.mark.parametrize("parts,needle", [
    ("배", "의 parts 는 JSON 객체여야 합니다."),
    ({"kind": "core"}, "의 parts.kind 는 'embryo' 나 'lumen' 이어야 합니다. 받은 값: 'core'"),
    ({"kind": "embryo", "category": "배경", "default_source": "color"},
     "의 parts.category '배경' 은(는) 배경이 아닌 범주 이름이어야 합니다."),
    ({"kind": "embryo", "category": "씨눈", "default_source": "color"},
     "의 parts.category '씨눈' 은(는) 배경이 아닌 범주 이름이어야 합니다."),
    ({"kind": "lumen", "category": "배"}, "의 parts 에 모르는 키가 있습니다: category"),
    ({"kind": "embryo", "category": "배", "default_source": "color", "extra": 1},
     "의 parts 에 모르는 키가 있습니다: extra"),
    ({"kind": "embryo", "category": "배", "default_source": "brush"}, "의 parts.default_source 는"),
])
def test_parts_errors(tmp_path, parts, needle):
    data = _base()
    data["parts"] = parts
    path = _write(tmp_path, data)
    with pytest.raises(RecipeError) as e:
        load_recipe(path)
    assert ("레시피 파일 '%s'" % path) in str(e.value)
    assert needle in str(e.value)


def test_embryo_needs_samples_segmentation(tmp_path):
    data = copy.deepcopy(load_recipe("seed_shape"))
    for k in ("id",):
        data.pop(k)
    data["parts"] = {"kind": "embryo", "category": "배", "default_source": "color"}
    with pytest.raises(RecipeError) as e:
        load_recipe(_write(tmp_path, data))
    assert "parts.category '배' 은(는) 배경이 아닌 범주 이름이어야 합니다." in str(e.value)
    # lumen 은 자동 임계값 레시피에도 됩니다
    data["parts"] = {"kind": "lumen"}
    assert load_recipe(_write(tmp_path, data, "l.json"))["parts"] == {"kind": "lumen"}


def test_parts_is_a_copy(tmp_path):
    data = _base()
    path = _write(tmp_path, data)
    a = load_recipe(path)
    a["parts"]["category"] = "바뀜"
    assert load_recipe(path)["parts"]["category"] == "배"


def test_saved_my_recipe_keeps_parts(tmp_path):
    # [레시피로 저장]은 바탕 레시피의 키를 모두 옮겨 적습니다(session.save_recipe). 그 꼴의 파일이 다시 읽힙니다.
    content = copy.deepcopy(load_part_recipe("embryo_area"))
    content.pop("id")
    content.update({"name": "내 배", "based_on": "embryo_area", "saved_at": "2026-12-20T10:00:00+09:00"})
    content["categories"] = [dict(c, points=[]) for c in content["categories"]]
    back = load_recipe(_write(tmp_path, content, "내 배.json"))
    assert back["parts"] == {"kind": "embryo", "category": "배", "default_source": "color", "rest_category": "배유"}
