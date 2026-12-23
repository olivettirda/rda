"""화면 서버가 쓰는 엔진 함수를 한 곳에서 가져옵니다(docs/DECISIONS.md P4-8 (나)).

화면 서버(plantimg.app 의 server·session·jobs)는 plantimg 의 엔진 모듈을 직접 불러오지 않고 이 파일만 거칩니다.
그래서 화면이 엔진의 무엇에 기대는지가 이 파일 하나에 모입니다. SPEC 8장('화면은 api.py 만 부른다')과 다른 점이며,
결정 P4-8 에 적었습니다. plantimg/api.py 와 그 시험(tests/unit/test_api.py)은 바꾸지 않습니다.

- 사진 읽기·쓰기는 여기서도 plantimg.api.read_image / write_image 만 씁니다(CLAUDE.md '함정').
- 이 파일은 이름을 옮겨 줄 뿐이고 값을 바꾸지 않습니다. 새로 만든 함수는 min_area_preview, thin_preview,
  library_versions 셋이고, 모두 엔진 함수를 그대로 부릅니다(thin_preview 는 SG 화면 단계 A, 2026-12-10).
- Phase 5(색 범주, 2026-12-20)에 옮긴 이름: sample_color(스포이트, plantimg.segment), list_recipes, RECIPE_DIR,
  BUILTIN_ORDER, BUILTIN_NAMES, category_name_problem, recipe_name_problem, MAX_CATEGORIES, MAX_POINTS, SAMPLE_DIAMETER,
  BACKGROUND_NAME(plantimg.recipes).
- Phase 6(부분 영역, 2026-12-20)에 옮긴 이름: plantimg.parts 의 함수·상수(설계 2.9), PART_RECIPE_DIR·PART_RECIPE_ORDER·
  PART_RECIPE_NAMES·PART_SOURCES·load_part_recipe(plantimg.recipes), part_column_specs(plantimg.export).
- Phase 11(표본 자동 제안, 2026-12-22)에 옮긴 이름: suggest_samples·suggestion_record·SUGGEST_RULE·SUGGEST_FAIL_TEXT·
  SAMPLE_ORIGIN_SUGGESTED·SAMPLE_ORIGIN_USER(plantimg.segment), SUGGEST_RECIPE_ID(plantimg.recipes),
  MIN_AREA_ORIGIN_SUGGESTED·min_area_suggestion_record·suggested_min_area(plantimg.pipeline). 화면 단추와 API 는 화면 단계가
  더합니다(docs/SPEC.md 5.7). 재수정 1차에 suggest_template_check(plantimg.segment, 모두 분석의 틀 대조)를 더했습니다.
"""

import importlib.metadata
import platform

import numpy as np

from .. import __version__
from ..api import analyze_image, read_image, write_image
from ..export import (
    COLUMN_SPECS,
    MIXED_RECIPES_NAME,
    SUGGEST_FAILED_QA_BANNER,
    SUGGEST_LOST_QA_BANNER,
    ExportError,
    column_definitions,
    export_results,
    part_column_specs,
    suggest_lost_groups,
    sheet1_columns,
    source_out_relation,
)
from ..io import ImageNotFoundError, ImageReadError, ImageValueChangeWarning
from ..measure import outline_polygons
from ..parts import (
    EMBRYO_FIELDS,
    LUMEN_FIELDS,
    MAX_PART_OUTLINE_VERTICES,
    MAX_REGION_POINTS,
    PART_KINDS,
    assign_owner,
    clean_points,
    clip_counts,
    embryo_add_polygon,
    embryo_none_row,
    measure_embryo_color,
    measure_embryo_regions,
    measure_lumen,
    part_outlines,
    part_warning,
    part_warnings,
    polygon_problem,
    rasterize_polygon,
)
from ..pipeline import (
    DEFAULT_MIN_AREA_MM2,
    MIN_AREA_ORIGIN_SUGGESTED,
    NO_SCALE_BANNER,
    RECIPE_DEFAULTS,
    SETTING_KEYS,
    SG_RECIPES,
    min_area_suggestion_record,
    resolve_settings,
    separate_objects,
    suggested_min_area,
)
from ..qa import EXCLUDED_TAGS
from ..recipes import (
    BACKGROUND_NAME,
    BUILTIN_NAMES,
    BUILTIN_ORDER,
    DEFINITIONS,
    MAX_CATEGORIES,
    MAX_POINTS,
    PART_RECIPE_DIR,
    PART_RECIPE_NAMES,
    PART_RECIPE_ORDER,
    PART_SOURCES,
    RECIPE_DIR,
    SAMPLE_DIAMETER,
    SG_DEFINITION,
    SUGGEST_RECIPE_ID,
    THRESHOLD_METHODS,
    RecipeError,
    category_name_problem,
    list_recipes,
    load_part_recipe,
    load_recipe,
    recipe_name_problem,
)
from ..scale import (
    MM_PER_INCH,
    NonSquarePixelError,
    ScaleError,
    mm_per_px_from_dpi,
    mm_per_px_from_points,
    read_resolution,
)
from ..ratio import category_ratios
from ..segment import (
    SAMPLE_ORIGIN_SUGGESTED,
    SAMPLE_ORIGIN_USER,
    SUGGEST_FAIL_TEXT,
    SUGGEST_RULE,
    classify_by_samples,
    sample_color,
    suggest_samples,
    suggest_template_check,
    suggest_template_reference,
    suggestion_record,
)
from ..sg import THIN_DEFAULT_KERNEL, THIN_KERNELS, THIN_MAX_ITERATIONS

__all__ = [
    "VERSION",
    "read_image",
    "write_image",
    "analyze_image",
    "ImageReadError",
    "ImageNotFoundError",
    "ImageValueChangeWarning",
    "read_resolution",
    "mm_per_px_from_dpi",
    "mm_per_px_from_points",
    "ScaleError",
    "NonSquarePixelError",
    "MM_PER_INCH",
    "resolve_settings",
    "RECIPE_DEFAULTS",
    "SETTING_KEYS",
    "SG_RECIPES",
    "THIN_KERNELS",
    "THIN_DEFAULT_KERNEL",
    "THIN_MAX_ITERATIONS",
    "NO_SCALE_BANNER",
    "DEFAULT_MIN_AREA_MM2",
    "outline_polygons",
    "export_results",
    "MIXED_RECIPES_NAME",
    "category_ratios",
    "classify_by_samples",
    "ExportError",
    "sheet1_columns",
    "column_definitions",
    "COLUMN_SPECS",
    "load_recipe",
    "RecipeError",
    "DEFINITIONS",
    "SG_DEFINITION",
    "THRESHOLD_METHODS",
    "EXCLUDED_TAGS",
    "min_area_preview",
    "thin_preview",
    "THIN_PREVIEW_KEYS",
    "library_versions",
    "sample_color",
    "list_recipes",
    "RECIPE_DIR",
    "BUILTIN_ORDER",
    "BUILTIN_NAMES",
    "category_name_problem",
    "recipe_name_problem",
    "MAX_CATEGORIES",
    "MAX_POINTS",
    "SAMPLE_DIAMETER",
    "BACKGROUND_NAME",
    # Phase 6 부분 영역
    "PART_KINDS",
    "MAX_REGION_POINTS",
    "MAX_PART_OUTLINE_VERTICES",
    "EMBRYO_FIELDS",
    "LUMEN_FIELDS",
    "clean_points",
    "polygon_problem",
    "rasterize_polygon",
    "assign_owner",
    "clip_counts",
    "embryo_none_row",
    "embryo_add_polygon",
    "measure_embryo_color",
    "measure_embryo_regions",
    "measure_lumen",
    "part_outlines",
    "part_warning",
    "part_warnings",
    "PART_RECIPE_DIR",
    "PART_RECIPE_ORDER",
    "PART_RECIPE_NAMES",
    "PART_SOURCES",
    "load_part_recipe",
    "part_column_specs",
    "source_out_relation",
    # Phase 11 표본 자동 제안·최소 면적 제안
    "suggest_samples",
    "suggest_template_check",
    "suggest_template_reference",
    "suggestion_record",
    "SUGGEST_FAILED_QA_BANNER",
    "SUGGEST_LOST_QA_BANNER",
    "suggest_lost_groups",
    "SUGGEST_RULE",
    "SUGGEST_FAIL_TEXT",
    "SAMPLE_ORIGIN_SUGGESTED",
    "SAMPLE_ORIGIN_USER",
    "SUGGEST_RECIPE_ID",
    "MIN_AREA_ORIGIN_SUGGESTED",
    "min_area_suggestion_record",
    "suggested_min_area",
]

VERSION = __version__


def min_area_preview(engine_recipe, settings=None, mm_per_px=None):
    """분석 전에 '이 사진에서 쓸 최소 면적'을 엔진과 같은 값으로 미리 봅니다(계획 7장 끝 줄).

    엔진의 separate_objects 를 1×1 빈 마스크로 불러, 그 분석 조건의 'min_area_used' 를 그대로 돌려줍니다.
    그래서 mm² 를 px 로 바꾸는 규칙(정수 px 와 상대 1e-9 안이면 그 정수로 봄)을 화면 쪽에서 다시 짜지 않습니다.

    돌려주는 값: {'value', 'unit'('mm2' 또는 'px'), 'px_equivalent', 'source'} (엔진 그대로)
    예외: ValueError(설정이 엔진 규칙에 맞지 않을 때. resolve_settings 와 같음)
    """
    seg = separate_objects(np.zeros((1, 1), dtype=bool), recipe=engine_recipe, settings=settings,
                           mm_per_px=mm_per_px)
    return dict(seg["conditions"]["min_area_used"])


# 까락·지경 제거의 분석 조건 키(plantimg.pipeline 의 conditions['objects']). thin_preview 가 이 넷을 돌려줍니다.
THIN_PREVIEW_KEYS = ("thin_iterations", "thin_kernel", "thin_removed_width_px", "thin_removed_width_mm")


def thin_preview(engine_recipe, settings=None, mm_per_px=None):
    """분석 전에 까락·지경 제거 설정과 '지우는 폭'을 엔진과 같은 값으로 미리 봅니다(SG 화면 단계 A, 2026-12-10).

    min_area_preview 와 같이 엔진의 separate_objects 를 1×1 빈 마스크로 불러, 그 분석 조건(conditions)의
    THIN_PREVIEW_KEYS 넷을 그대로 돌려줍니다. 그래서 지우는 폭(2N + 1 px, 축척이 있으면 그 값 × mm/px)을 화면
    쪽에서 다시 세지 않고, 같은 설정·축척으로 분석한 결과의 조건과 언제나 같은 값입니다.

    돌려주는 값: {'thin_iterations', 'thin_kernel', 'thin_removed_width_px', 'thin_removed_width_mm'} (엔진 그대로.
                 세기 0 이면 두 폭은 None, 축척이 없으면 thin_removed_width_mm 이 None)
    예외: ValueError(설정이 엔진 규칙에 맞지 않을 때. resolve_settings 와 같음)
    """
    seg = separate_objects(np.zeros((1, 1), dtype=bool), recipe=engine_recipe, settings=settings,
                           mm_per_px=mm_per_px)
    cond = seg["conditions"]
    return {k: cond[k] for k in THIN_PREVIEW_KEYS}


def library_versions():
    """분석조건.json 의 'app' 에 남길 판 정보: 프로그램, 파이썬, 운영체제, Flask·Werkzeug."""
    libs = {}
    for dist in ("flask", "werkzeug"):
        try:
            libs[dist.capitalize()] = importlib.metadata.version(dist)
        except importlib.metadata.PackageNotFoundError:
            pass
    return {
        "program": "plantimg",
        "version": __version__,
        "python": platform.python_version(),
        "os": platform.platform(),
        "libraries": libs,
    }
