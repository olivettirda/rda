"""레시피 파일(docs/SPEC.md 9장, docs/PHASE4_PLAN.md 1장 '레시피 기본값').

레시피 파일은 이 폴더의 <이름>.json 입니다. 기본 레시피는 넷입니다(Phase 5, 2026-12-20): seed_shape.json('종자 형태'),
seed_color.json('종자 색 비율'), leaf_shape.json('잎 면적·형태'), leaf_lesion.json('잎 변색·병반'). Phase 11(2026-12-22)에
다섯째 seed_shape_samples.json('종자 형태(표본색)': 범주 배경 + 낟알, with_color 거짓, 열은 '종자 형태'와 같음)을 더했습니다.
화면의 고르기 상자
순서는 BUILTIN_ORDER 입니다. 화면의 [레시피로 저장]이 만드는 '내 레시피' 파일도 같은 형식이고 경로로 읽습니다.

레시피 파일에는 화면 쪽 설정만 둡니다.
- 'name'          : 화면과 결과 폴더 이름에 쓰는 레시피 이름(예: '종자 형태')
- 'engine_recipe' : 엔진 레시피 이름(plantimg.pipeline.RECIPE_DEFAULTS 의 키, 예: '종자')
- 'definition'    : 기본 길이·폭 정의(DEFINITIONS 가운데 하나). 결과표의 열 순서를 정합니다.
                    'SG' 는 종자 레시피(engine_recipe 가 plantimg.pipeline.SG_RECIPES 의 하나)에서만 받습니다(SG 3단계,
                    사용자 결정 2026-12-10 추천 2). SG 열 여섯은 어느 정의를 고르든 결과표 맨 끝에 있으므로, 'SG' 를
                    골라도 결과표의 열 순서는 'Feret' 과 같습니다(분석 조건에 고른 정의가 남습니다).
- 'segmentation'  : 물체 분리 방식. 'kind' 는 둘입니다.
                    'auto_threshold'(자동 임계값, 결정 P4-2):
                        {'kind': 'auto_threshold', 'default_method': 'otsu', 'methods': ['otsu', 'triangle', 'manual']}
                    'samples'(표본색 분류, docs/SPEC.md 5.1. Phase 5): {'kind': 'samples'}. methods·default_method 를
                        두지 않고, 대신 맨 위에 'categories' 를 둡니다.
- 'categories'    : (표본색 레시피만) [{'name': '배경', 'background': true}, {'name': ..., 'background': false}, ...].
                    범주 순서 = 결과 열 순서. 배경 범주는 정확히 하나이고 이름은 '배경'입니다. '내 레시피' 파일에는
                    범주마다 'points'([{'rgb': [r, g, b], 'x', 'y', 'image'}], 스포이트로 찍은 표본)가 있을 수 있습니다.
- 'with_color'    : (선택) 평균 색 열을 낼지(bool). 없으면 쓰는 쪽에서 .get('with_color', False) 로 거짓으로 봅니다.
- 'based_on', 'saved_at' : (선택, 내 레시피) 바탕 레시피 id 와 저장 시각(문자열).
- 'settings'      : 엔진 기본값을 덮어쓸 값(pipeline.SETTING_KEYS 의 일부). 보통 빈 dict 입니다.
                    까락·지경 제거의 'thin_iterations'(정수 0~15), 'thin_kernel'('rect'|'disk')는 읽을 때 값도 확인합니다
                    (엔진과 같은 규칙. 2026-12-10 SG 2단계).
- 'parts'         : (선택, Phase 6 부분 영역) {'kind': 'embryo', 'category': <배경이 아닌 범주 이름>,
                    'default_source': 'color'|'draw'}(segmentation.kind 가 'samples' 일 때만) 또는 {'kind': 'lumen'}.
                    embryo 에는 'rest_category'(선택, <배경도 category 도 아닌 범주 이름>)를 더 둘 수 있습니다.
                    category 와 rest_category 범주의 색 범주 열은 부분 영역 열과 겹치므로 내지 않습니다(2026-12-20 R1).
                    없으면 부분 영역을 재지 않습니다(기본 넷에는 없음). 부분 영역 레시피 둘('배 면적비', '줄기 단면')은
                    하위 폴더 parts/ 에 있어 list_recipes() 의 목록에 들지 않습니다(PART_RECIPE_DIR, load_part_recipe).
엔진 기본값(붙은 물체 분리, 구멍 메우기, 가장자리 물체 제외, 최소 면적, 까락·지경 제거)은 RECIPE_DEFAULTS 에만 있습니다.
두 곳에 값이 생기지 않게 레시피 파일에 다시 적지 않습니다.
"""

import json
import os
import unicodedata

from ..pipeline import RECIPE_DEFAULTS, SETTING_KEYS, SG_RECIPES, _check_thin_iterations, _check_thin_kernel

__all__ = ["DEFINITIONS", "SG_DEFINITION", "THRESHOLD_METHODS", "RECIPE_DIR", "RecipeError", "list_recipes",
           "load_recipe", "BUILTIN_ORDER", "SEGMENTATION_KINDS", "MAX_CATEGORIES", "MAX_POINTS", "CATEGORY_NAME_MAX",
           "RECIPE_NAME_MAX", "SAMPLE_DIAMETER", "BACKGROUND_NAME", "BUILTIN_NAMES", "category_name_problem",
           "recipe_name_problem", "PART_KINDS", "PART_RECIPE_DIR", "PART_RECIPE_ORDER", "PART_RECIPE_NAMES",
           "PART_SOURCES", "load_part_recipe", "SUGGEST_RECIPE_ID"]

# 길이·폭·장폭비의 네 정의(docs/SPEC.md 4.1). 결과표 열 이름에 쓰는 이름 그대로입니다(장폭비_Feret, 장폭비_SG 등).
# 처음 셋은 ImageJ 정의 값(rows)으로 재고, 'SG' 는 SmartGrain 논문 정의(plantimg.sg, sg_rows)로 잽니다.
# 'SG' 는 2026-12-10 SG 3단계에서 맨 뒤에 더했습니다(앞의 셋과 그 순서는 그대로).
DEFINITIONS = ("Feret", "타원", "사각형", "SG")
SG_DEFINITION = "SG"
# 자동 임계값 방법(plantimg.segment.segment_auto 의 method)
THRESHOLD_METHODS = ("otsu", "triangle", "manual")
RECIPE_DIR = os.path.dirname(os.path.abspath(__file__))
_FORMAT = "plantimg.recipe/1"
# 화면 고르기 상자의 기본 레시피 순서(Phase 5). 이 목록에 없는 파일은 그 뒤에 이름순으로 둡니다.
# Phase 11(2026-12-22, 결정 P11-C): '종자 형태(표본색)'(seed_shape_samples.json)을 맨 끝에 더했습니다(앞 넷의 차례는 그대로).
BUILTIN_ORDER = ("seed_shape", "seed_color", "leaf_shape", "leaf_lesion", "seed_shape_samples")
# 기본 레시피의 이름(내 레시피 이름으로 쓰지 못함). BUILTIN_ORDER 와 같은 순서입니다.
BUILTIN_NAMES = ("종자 형태", "종자 색 비율", "잎 면적·형태", "잎 변색·병반", "종자 형태(표본색)")
# 표본 자동 제안(plantimg.segment.suggest_samples)이 쓰는 레시피(Phase 11 결정 P11-C·P11-D). 범주는 '배경' + '낟알'이고
# 제안 점의 범주 이름(segment.SUGGEST_BACKGROUND·SUGGEST_GRAIN)과 같습니다.
SUGGEST_RECIPE_ID = "seed_shape_samples"
# 부분 영역 레시피(Phase 6 설계 1.3): 하위 폴더 parts/ 에 두어 list_recipes()·BUILTIN_ORDER 는 그대로입니다.
# 화면 서버는 Session(part_recipes=True)일 때만 기본 넷 다음에 이 둘을 '기본' 묶음으로 넣습니다.
PART_RECIPE_DIR = os.path.join(RECIPE_DIR, "parts")
PART_RECIPE_ORDER = ("embryo_area", "stem_section")
PART_RECIPE_NAMES = ("배 면적비", "줄기 단면")
PART_KINDS = ("embryo", "lumen")       # plantimg.parts.PART_KINDS 와 같습니다
PART_SOURCES = ("color", "draw")       # 배 재는 법: 색으로, 직접 그리기
# 분리 방식. 앞으로 'color_range'(색공간 범위, 후순위)를 더할 자리는 이 튜플 하나입니다.
SEGMENTATION_KINDS = ("auto_threshold", "samples")
BACKGROUND_NAME = "배경"
# 상한(Phase 5 설계 1.3. 12·50 은 어림으로 정함): 범주 수(배경 포함), 범주 하나의 표본 수, 이름 길이
MAX_CATEGORIES = 12
MAX_POINTS = 50
CATEGORY_NAME_MAX = 20
RECIPE_NAME_MAX = 40
# 스포이트 지름(px, docs/SPEC.md 5.1 '지름 9 px 원 안의 중앙값')
SAMPLE_DIAMETER = 9
# 범주 이름으로 쓰지 못하는 이름(배경 범주가 아닐 때): '배경', 그리고 결과 열 '배경으로분류_px' 와 겹치는 이름
_RESERVED_CATEGORY_NAMES = (BACKGROUND_NAME, "배경으로분류")
_FORMULA_STARTS = ("=", "+", "-", "@")
_FILE_NAME_BAD = '/\\:*?"<>|'
_WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % i for i in range(1, 10)} | {"LPT%d" % i for i in range(1, 10)}


def _has_control(text):
    return any(unicodedata.category(ch)[0] == "C" for ch in text)


def category_name_problem(name, others=(), background=False):
    """범주 이름의 문제 code 하나(없으면 None). 이름은 부르는 쪽이 앞뒤 빈칸을 지운 뒤 넘깁니다.

    아래 순서대로 보고 처음 걸린 것 하나만 돌려줍니다(글은 화면 서버 session.TEXT 에 있음).
    1 'category_name_empty'    : 문자열이 아니거나 빈 글
    2 'category_name_long'     : CATEGORY_NAME_MAX(20)자 넘음
    3 'category_name_chars'    : 쉼표, 큰따옴표, 줄바꿈 등 제어 문자
    4 'category_name_start'    : 첫 글자가 =, +, -, @ (범주 이름이 CSV 머리글 '<이름>_px' 의 맨 앞에 오므로)
    5 'category_name_reserved' : background 가 거짓인데 '배경' 이나 '배경으로분류'
    6 'category_name_taken'    : others(다른 범주 이름들)에 같은 이름이 있음(대소문자 그대로 비교)
    """
    if not isinstance(name, str) or not name:
        return "category_name_empty"
    if len(name) > CATEGORY_NAME_MAX:
        return "category_name_long"
    if "," in name or '"' in name or _has_control(name):
        return "category_name_chars"
    if name[0] in _FORMULA_STARTS:
        return "category_name_start"
    if not background and name in _RESERVED_CATEGORY_NAMES:
        return "category_name_reserved"
    if name in tuple(others):
        return "category_name_taken"
    return None


def recipe_name_problem(name, builtin_names=BUILTIN_NAMES):
    """'내 레시피' 이름의 문제 code 하나(없으면 None). 순서대로 보고 처음 걸린 것만 돌려줍니다.
    1 'recipe_name_empty'   : 문자열이 아니거나 빈 글
    2 'recipe_name_long'    : RECIPE_NAME_MAX(40)자 넘음
    3 'recipe_name_chars'   : 제어 문자, 파일 이름에 못 쓰는 글자(/ \\ : * ? " < > |), '.' 으로 시작, '.'·빈칸으로 끝남
    4 'recipe_name_reserved': Windows 예약 이름(CON PRN AUX NUL COM1~9 LPT1~9, 대소문자 무시. 확장자가 붙어도).
                              글자 문제가 아니므로 따로 알립니다(재수정 UI-10)
    5 'recipe_name_builtin' : 기본 레시피 이름과 같음
    """
    if not isinstance(name, str) or not name:
        return "recipe_name_empty"
    if len(name) > RECIPE_NAME_MAX:
        return "recipe_name_long"
    stem = name.split(".")[0].strip().upper()
    if (_has_control(name) or any(ch in _FILE_NAME_BAD for ch in name) or name.startswith(".")
            or name.endswith(".") or name.endswith(" ")):
        return "recipe_name_chars"
    if stem in _WINDOWS_RESERVED:
        return "recipe_name_reserved"
    if name in tuple(builtin_names):
        return "recipe_name_builtin"
    return None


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


def load_part_recipe(rid):
    """부분 영역 레시피 파일(PART_RECIPE_DIR 의 <rid>.json)을 읽습니다. rid 는 'embryo_area'·'stem_section' 등.
    돌려주는 값과 예외는 load_recipe 와 같습니다(id 는 파일 이름)."""
    if not isinstance(rid, str) or not rid or os.sep in rid or (os.altsep and os.altsep in rid):
        raise RecipeError("부분 영역 레시피 이름은 빈 글이 아닌 파일 이름이어야 합니다. 받은 값: %r" % (rid,))
    return load_recipe(os.path.join(PART_RECIPE_DIR, rid + ".json"))


def _check_parts(parts, out, path):
    """레시피의 parts 키(Phase 6 설계 1.2)를 확인하고 새 사본을 돌려줍니다."""
    if not isinstance(parts, dict):
        raise RecipeError("레시피 파일 '%s'의 parts 는 JSON 객체여야 합니다." % path)
    kind = parts.get("kind")
    if kind not in PART_KINDS:
        raise RecipeError("레시피 파일 '%s'의 parts.kind 는 'embryo' 나 'lumen' 이어야 합니다. 받은 값: %r"
                          % (path, kind))
    allowed = ("kind", "category", "default_source", "rest_category") if kind == "embryo" else ("kind",)
    unknown = sorted(str(k) for k in parts if k not in allowed)
    if unknown:
        raise RecipeError("레시피 파일 '%s'의 parts 에 모르는 키가 있습니다: %s" % (path, ", ".join(unknown)))
    if kind == "embryo":
        cats = out.get("categories") if (out.get("segmentation") or {}).get("kind") == "samples" else None
        names = [c["name"] for c in cats or [] if not c.get("background")]
        if parts.get("category") not in names:
            raise RecipeError("레시피 파일 '%s'의 parts.category %r 은(는) 배경이 아닌 범주 이름이어야 합니다."
                              % (path, parts.get("category")))
        if parts.get("default_source") not in PART_SOURCES:
            raise RecipeError("레시피 파일 '%s'의 parts.default_source 는 'color' 나 'draw' 여야 합니다. 받은 값: %r"
                              % (path, parts.get("default_source")))
        if "rest_category" in parts and (parts["rest_category"] not in names
                                         or parts["rest_category"] == parts.get("category")):
            raise RecipeError("레시피 파일 '%s'의 parts.rest_category %r 은(는) 배경도 parts.category 도 아닌 범주 "
                              "이름이어야 합니다." % (path, parts.get("rest_category")))
    return dict(parts)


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
    kind = seg.get("kind") if isinstance(seg, dict) else None
    if kind not in SEGMENTATION_KINDS:
        raise RecipeError("레시피 파일 '%s'의 segmentation.kind 는 %s 여야 합니다. 받은 값: %r"
                          % (path, " 나 ".join("'%s'" % k for k in SEGMENTATION_KINDS), kind))
    if kind == "auto_threshold":
        if "categories" in out:
            raise RecipeError("레시피 파일 '%s'의 segmentation.kind 가 'auto_threshold' 이면 categories 를 두지 않습니다"
                              "(자동 임계값 레시피에는 범주가 없습니다)." % path)
        methods = seg.get("methods")
        if (not isinstance(methods, list) or not methods
                or any(m not in THRESHOLD_METHODS for m in methods)):
            raise RecipeError("레시피 파일 '%s'의 segmentation.methods 는 %s 의 일부여야 합니다. 받은 값: %r"
                              % (path, list(THRESHOLD_METHODS), methods))
        if seg.get("default_method") not in methods:
            raise RecipeError("레시피 파일 '%s'의 segmentation.default_method 는 methods 가운데 하나여야 합니다. "
                              "받은 값: %r" % (path, seg.get("default_method")))
        out_seg = dict(seg, methods=list(methods))
    else:
        if "methods" in seg or "default_method" in seg:
            raise RecipeError("레시피 파일 '%s'의 segmentation.kind 가 'samples' 이면 methods·default_method 를 두지 "
                              "않습니다(표본색 레시피는 임계값 방법을 쓰지 않습니다)." % path)
        out["categories"] = _check_categories(out.get("categories"), path)
        out_seg = dict(seg)
    if "with_color" in out and not isinstance(out["with_color"], bool):
        raise RecipeError("레시피 파일 '%s'의 with_color 는 true 나 false 여야 합니다. 받은 값: %r"
                          % (path, out["with_color"]))
    for key in ("based_on", "saved_at"):
        if key in out and not isinstance(out[key], str):
            raise RecipeError("레시피 파일 '%s'의 %s 는 문자열이어야 합니다. 받은 값: %r" % (path, key, out[key]))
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
    out["segmentation"] = out_seg
    if "parts" in out:
        out["parts"] = _check_parts(out["parts"], out, path)
    out["id"] = os.path.splitext(os.path.basename(path))[0]
    return out


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _check_categories(cats, path):
    """표본색 레시피의 categories 를 확인하고 새 dict 의 목록으로 돌려줍니다(부르는 쪽이 고쳐도 파일 값이 바뀌지 않게)."""
    if not isinstance(cats, list):
        raise RecipeError("레시피 파일 '%s'의 segmentation.kind 가 'samples' 이면 categories(범주 목록)가 있어야 "
                          "합니다. 받은 값: %r" % (path, cats))
    if not 2 <= len(cats) <= MAX_CATEGORIES:
        raise RecipeError("레시피 파일 '%s'의 categories 는 배경을 포함해 2개 이상 %d개 이하여야 합니다. 받은 수: %d"
                          % (path, MAX_CATEGORIES, len(cats)))
    out = []
    names = []
    n_bg = 0
    for i, c in enumerate(cats):
        if not isinstance(c, dict) or not isinstance(c.get("name"), str) or not isinstance(c.get("background"), bool):
            raise RecipeError("레시피 파일 '%s'의 categories[%d] 는 name(문자열)과 background(true·false)를 가진 "
                              "객체여야 합니다. 받은 값: %r" % (path, i, c))
        name, bg = c["name"], c["background"]
        if bg:
            n_bg += 1
            if name != BACKGROUND_NAME:
                raise RecipeError("레시피 파일 '%s'의 배경 범주 이름은 '%s' 여야 합니다. 받은 값: %r"
                                  % (path, BACKGROUND_NAME, name))
        code = category_name_problem(name.strip(), names, background=bg)
        if code is not None or name != name.strip():
            raise RecipeError("레시피 파일 '%s'의 범주 이름 %r 을(를) 쓸 수 없습니다(%s)."
                              % (path, name, code or "앞뒤 빈칸"))
        names.append(name)
        item = dict(c)
        if "points" in c:
            item["points"] = _check_points(c["points"], path, name)
        out.append(item)
    if n_bg != 1:
        raise RecipeError("레시피 파일 '%s'의 categories 에는 background 가 true 인 범주('%s')가 정확히 하나 있어야 "
                          "합니다. 받은 수: %d" % (path, BACKGROUND_NAME, n_bg))
    if len(out) - n_bg < 1:
        raise RecipeError("레시피 파일 '%s'의 categories 에 배경이 아닌 범주가 하나 이상 있어야 합니다." % path)
    return out


def _check_points(points, path, name):
    if not isinstance(points, list) or len(points) > MAX_POINTS:
        raise RecipeError("레시피 파일 '%s'의 범주 '%s' points 는 %d개 이하의 목록이어야 합니다."
                          % (path, name, MAX_POINTS))
    out = []
    for j, p in enumerate(points):
        rgb = p.get("rgb") if isinstance(p, dict) else None
        ok = (isinstance(p, dict) and isinstance(rgb, list) and len(rgb) == 3
              and all(_is_int(v) and 0 <= v <= 255 for v in rgb)
              and _is_int(p.get("x")) and p["x"] >= 0 and _is_int(p.get("y")) and p["y"] >= 0
              and isinstance(p.get("image"), str))
        if not ok:
            raise RecipeError("레시피 파일 '%s'의 범주 '%s' points[%d] 는 {'rgb': [r, g, b](0~255 정수), 'x', 'y'(0 이상 "
                              "정수), 'image'(문자열)} 꼴이어야 합니다. 받은 값: %r" % (path, name, j, p))
        item = dict(p)
        item["rgb"] = list(rgb)
        out.append(item)
    return out
