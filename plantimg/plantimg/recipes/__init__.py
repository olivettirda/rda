"""레시피 파일(docs/SPEC.md 9장, docs/PHASE4_PLAN.md 1장 '레시피 기본값').

레시피 파일은 이 폴더의 <이름>.json 입니다. 지금은 seed_shape.json('종자 형태') 하나입니다.

레시피 파일에는 화면 쪽 설정만 둡니다.
- 'name'          : 화면과 결과 폴더 이름에 쓰는 레시피 이름(예: '종자 형태')
- 'engine_recipe' : 엔진 레시피 이름(plantimg.pipeline.RECIPE_DEFAULTS 의 키, 예: '종자')
- 'definition'    : 기본 길이·폭 정의(DEFINITIONS 가운데 하나). 결과표의 열 순서를 정합니다.
                    'SG' 는 종자 레시피(engine_recipe 가 plantimg.pipeline.SG_RECIPES 의 하나)에서만 받습니다(SG 3단계,
                    사용자 결정 2026-12-10 추천 2). SG 열 여섯은 어느 정의를 고르든 결과표 맨 끝에 있으므로, 'SG' 를
                    골라도 결과표의 열 순서는 'Feret' 과 같습니다(분석 조건에 고른 정의가 남습니다).
- 'segmentation'  : 물체 분리 방식. Phase 4 는 자동 임계값만 씁니다(결정 P4-2).
                    {'kind': 'auto_threshold', 'default_method': 'otsu', 'methods': ['otsu', 'triangle', 'manual']}
- 'settings'      : 엔진 기본값을 덮어쓸 값(pipeline.SETTING_KEYS 의 일부). 보통 빈 dict 입니다.
                    까락·지경 제거의 'thin_iterations'(정수 0~15), 'thin_kernel'('rect'|'disk')는 읽을 때 값도 확인합니다
                    (엔진과 같은 규칙. 2026-12-10 SG 2단계).
엔진 기본값(붙은 물체 분리, 구멍 메우기, 가장자리 물체 제외, 최소 면적, 까락·지경 제거)은 RECIPE_DEFAULTS 에만 있습니다.
두 곳에 값이 생기지 않게 레시피 파일에 다시 적지 않습니다.
"""

import json
import os

from ..pipeline import RECIPE_DEFAULTS, SETTING_KEYS, SG_RECIPES, _check_thin_iterations, _check_thin_kernel

__all__ = ["DEFINITIONS", "SG_DEFINITION", "THRESHOLD_METHODS", "RECIPE_DIR", "RecipeError", "list_recipes",
           "load_recipe"]

# 길이·폭·장폭비의 네 정의(docs/SPEC.md 4.1). 결과표 열 이름에 쓰는 이름 그대로입니다(장폭비_Feret, 장폭비_SG 등).
# 처음 셋은 ImageJ 정의 값(rows)으로 재고, 'SG' 는 SmartGrain 논문 정의(plantimg.sg, sg_rows)로 잽니다.
# 'SG' 는 2026-12-10 SG 3단계에서 맨 뒤에 더했습니다(앞의 셋과 그 순서는 그대로).
DEFINITIONS = ("Feret", "타원", "사각형", "SG")
SG_DEFINITION = "SG"
# 자동 임계값 방법(plantimg.segment.segment_auto 의 method)
THRESHOLD_METHODS = ("otsu", "triangle", "manual")
RECIPE_DIR = os.path.dirname(os.path.abspath(__file__))
_FORMAT = "plantimg.recipe/1"


class RecipeError(ValueError):
    """레시피 파일이 없거나 내용이 약속과 다를 때 냅니다."""


def list_recipes():
    """이 폴더에 있는 레시피 파일 이름(확장자를 뺀 것)의 목록. 이름순입니다."""
    return sorted(os.path.splitext(f)[0] for f in os.listdir(RECIPE_DIR) if f.lower().endswith(".json"))


def load_recipe(name="seed_shape"):
    """레시피 파일을 읽어 확인한 dict 를 돌려줍니다.

    name : 이 폴더의 파일 이름(확장자 없이, 예: 'seed_shape') 또는 .json 파일 경로.
    돌려주는 값: 파일 내용 dict 에 'id'(파일 이름에서 확장자를 뺀 것)를 더한 새 dict.
        'name'(str), 'engine_recipe'(str), 'definition'(DEFINITIONS 의 하나), 'segmentation'(dict),
        'settings'(dict, 없으면 빈 dict), 'format', 'note'(있으면) 가 들어 있습니다.
    예외
        RecipeError : 파일이 없거나, JSON 이 아니거나, 값이 약속과 다를 때.
    """
    if not isinstance(name, str) or not name:
        raise RecipeError("레시피 이름은 빈 글이 아닌 문자열이어야 합니다. 받은 값: %r" % (name,))
    if name.lower().endswith(".json") or os.sep in name or (os.altsep and os.altsep in name):
        path = name
    else:
        path = os.path.join(RECIPE_DIR, name + ".json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise RecipeError("레시피 파일 '%s'을(를) 찾지 못했습니다. 쓸 수 있는 레시피: %s"
                          % (path, list_recipes())) from None
    except (OSError, ValueError) as e:
        raise RecipeError("레시피 파일 '%s'을(를) 읽지 못했습니다(%s)." % (path, e)) from e
    return _check(data, path)


def _check(data, path):
    if not isinstance(data, dict):
        raise RecipeError("레시피 파일 '%s'의 내용은 JSON 객체여야 합니다." % path)
    if data.get("format") != _FORMAT:
        raise RecipeError("레시피 파일 '%s'의 format 은 '%s' 여야 합니다. 받은 값: %r" % (path, _FORMAT, data.get("format")))
    out = dict(data)
    name = out.get("name")
    if not isinstance(name, str) or not name.strip():
        raise RecipeError("레시피 파일 '%s'의 name 이 비어 있습니다." % path)
    if out.get("engine_recipe") not in RECIPE_DEFAULTS:
        raise RecipeError("레시피 파일 '%s'의 engine_recipe %r 을(를) 엔진이 모릅니다. 쓸 수 있는 이름: %s"
                          % (path, out.get("engine_recipe"), list(RECIPE_DEFAULTS)))
    if out.get("definition") not in DEFINITIONS:
        raise RecipeError("레시피 파일 '%s'의 definition 은 %s 가운데 하나여야 합니다. 받은 값: %r"
                          % (path, list(DEFINITIONS), out.get("definition")))
    if out["definition"] == SG_DEFINITION and out["engine_recipe"] not in SG_RECIPES:
        raise RecipeError("레시피 파일 '%s'의 definition 'SG' 는 종자 레시피(engine_recipe %s)에서만 쓸 수 있습니다. "
                          "받은 engine_recipe: %r" % (path, " 또는 ".join("'%s'" % r for r in SG_RECIPES),
                                                    out["engine_recipe"]))
    seg = out.get("segmentation")
    if not isinstance(seg, dict) or seg.get("kind") != "auto_threshold":
        raise RecipeError("레시피 파일 '%s'의 segmentation.kind 는 'auto_threshold' 여야 합니다"
                          "(Phase 4 는 자동 임계값만 씁니다)." % path)
    methods = seg.get("methods")
    if (not isinstance(methods, list) or not methods
            or any(m not in THRESHOLD_METHODS for m in methods)):
        raise RecipeError("레시피 파일 '%s'의 segmentation.methods 는 %s 의 일부여야 합니다. 받은 값: %r"
                          % (path, list(THRESHOLD_METHODS), methods))
    if seg.get("default_method") not in methods:
        raise RecipeError("레시피 파일 '%s'의 segmentation.default_method 는 methods 가운데 하나여야 합니다. "
                          "받은 값: %r" % (path, seg.get("default_method")))
    settings = out.get("settings", {})
    if not isinstance(settings, dict) or any(k not in SETTING_KEYS for k in settings):
        raise RecipeError("레시피 파일 '%s'의 settings 키는 %s 가운데에서만 쓸 수 있습니다. 받은 값: %r"
                          % (path, list(SETTING_KEYS), settings))
    for key, check in (("thin_iterations", _check_thin_iterations), ("thin_kernel", _check_thin_kernel)):
        if key in settings:
            try:
                check(settings[key])
            except ValueError as e:
                raise RecipeError("레시피 파일 '%s'의 settings.%s 값이 맞지 않습니다. %s" % (path, key, e)) from None
    out["settings"] = dict(settings)
    out["segmentation"] = dict(seg, methods=list(methods))
    out["id"] = os.path.splitext(os.path.basename(path))[0]
    return out
