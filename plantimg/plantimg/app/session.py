"""열린 사진과 사진별 상태(docs/PHASE4_PLAN.md 3장 '메모리', 4장 '빼기·되돌리기', 5장, 7장 '축척', 8장 '내보내기').

서버(server.py)는 요청을 받아 이 모듈의 Session 메서드를 부르고, 돌려받은 dict 를 JSON 으로 보냅니다.
이 모듈은 Flask 를 불러오지 않습니다. 엔진 함수는 plantimg.app.engine 에서만 가져옵니다(결정 P4-8 (나)).

사진 하나(ImageState)가 가진 것
    번호('p1', 'p2', …), 경로·이름·폴더·크기·SHA-256, 읽기 알림, 파일 해상도, 축척과 출처, 분리 설정,
    지금 쓰는 분석 결과(보관본 번호), 내가 뺀 물체 번호, 되돌리기·다시 하기 기록(100단계), 분석 결과 보관본(10개),
    판 번호(version). 판 번호는 이 사진의 상태가 바뀔 때마다 1 씩 오릅니다.
메모리
    지금 보는 사진(current) 하나만 원본·피라미드를 메모리에 둡니다. 다른 사진으로 가면 버립니다.
    분석 결과의 라벨은 plantimg.app.store.pack_labels 로 압축해 보관본에 둡니다(임시 폴더를 쓰지 않음).
    풀린 라벨(int32)은 분석이 끝나면 버리고, 내보낼 때 사진마다 한 번씩 풀어 씁니다(검증 R-05).
    원본은 다시 볼 때와 내보낼 때 파일에서 다시 읽습니다.
되돌리기(결정 P4-9)
    물체 빼기·되살리기, 분석(처음 분석과 설정을 바꿔 다시 분석), 축척 바꾸기(같은 폴더에 적용 포함)가 기록에 들어갑니다.
    빼기·되살리기는 번호 목록으로, 분석·축척은 앞뒤 상태(축척, 설정, 보관본 번호, 뺀 번호)로 적습니다.
    새 동작을 하면 다시 하기 기록을 비웁니다. 기록은 100단계, 보관본은 10개까지 두고 오래된 것부터 지웁니다.
    다시 분석한 라벨이 앞 라벨과 np.array_equal 이면 뺀 물체를 그대로 두고, 다르면 풀고 알림 글을 냅니다.
    예전 번호를 새 물체에 짝짓는 것은 추정이라 하지 않습니다.
판 번호
    편집 요청(빼기·되살리기·되돌리기·다시 하기·축척·분석)은 화면이 아는 판 번호(base_version)를 붙입니다.
    서버의 판과 다르면 SessionError(409, 'version_conflict')를 내고 최신 상태(image_info)를 함께 돌려줍니다.
분석 중
    분석(또는 축척을 바꿔 다시 분석)을 기다리는 사진은 빼기·되살리기·되돌리기·다시 하기·같은 폴더에 적용을 받지 않습니다
    (409 'busy'). 분석과 축척 요청은 받아서 앞 요청을 밀어냅니다(마지막 것만 계산, 계획 4장).
목록에서 빼기(검증 U-09)
    remove_image 는 사진을 목록에서만 뺍니다. 원본 파일은 읽지도 고치지도 않습니다. 뺀 사진의 상태(분석 결과 보관본,
    내가 뺀 물체, 되돌리기 기록, 축척, 설정)는 프로그램을 끌 때까지 간직하고(픽셀과 피라미드는 버림), 같은 경로를 다시
    열면 그 상태 그대로 목록에 되살립니다. 그 사진의 읽기·분석 작업이 돌고 있으면 빼지 않습니다(409).
"""

import collections
import copy
import datetime
import functools
import json
import math
import os
import re
import tempfile
import threading
import time
import warnings

from . import engine
from . import regions as region_files
from .. import io as image_io
from .jobs import JobError, JobQueue, Superseded, describe_error, is_memory_error
from .paths import DEFAULT_RESULTS_DIR, EMPTY_TEXT_ADVICE, EMPTY_TEXT_MESSAGE, HOLDS_RESULTS_ADVICE, \
    collect_images, open_pasted, same_file_key, sha256_file
from .store import pack_labels, unpack_labels, unpack_rows
from .viewer import (
    TILE_SIZE,
    build_pyramid,
    category_overlay,
    encode_outlines,
    encode_png_rgba,
    object_geometry,
    pyramid_info,
    pyramid_shapes,
    tile_jpeg,
)
from .winconsole import available_memory_bytes
from ..pipeline import (_MESSAGE_MAX_LABELS, OBJECT_MARK_CODES, _number_list, object_mark_banner, object_mark_groups,
                        object_mark_message)
from ..qa import mark_for_flags

__all__ = [
    "Session",
    "SessionError",
    "HISTORY_LIMIT",
    "ARCHIVE_LIMIT",
    "MEMORY_BYTES_PER_PIXEL",
    "SCREEN_NAMES",
    "SCREEN_DEFINITIONS",
    "IMAGEJ_DEFINITIONS",
    "SG_REPLACES",
    "notice_kind",
    "DPI_MIN",
    "DPI_MAX",
    "MM_PER_PX_MIN",
    "MM_PER_PX_MAX",
    "SCALE_RANGE_TEXT",
    "EXPORT_ADVICE",
    "EXPORT_ADVICE_MORE",
    "REGION_ACTIONS",
    "PART_SOURCE_TEXT",
]

HISTORY_LIMIT = 100               # 사진마다 되돌리기 기록 단계 수(계획 4장)
ARCHIVE_LIMIT = 10                # 사진마다 분석 결과 보관본 수(계획 4장)
# 분석 전 메모리 어림(계획 3장 '메모리'). Phase 3 기록: 9900×14000(1억 3860만 픽셀) 전체 흐름 최대 약 1.7 GB
# → 픽셀당 약 12.3 바이트. 올려서 13 바이트로 어림했습니다. '주의'를 띄울지만 정하고 분석을 막지 않습니다.
# Phase 9b 재수정(V2-9b-01)으로 '붙은 물체 분리'와 '까락·지경 제거'를 함께 켜면 까락 제거 경고를 세려고 세기 0
# 분석을 한 번 더 하여, 같은 사진의 최대가 1816 MiB(픽셀당 13.74 바이트)가 되었습니다(독립 재확인 R9b-RC-01).
# 가장 무거운 이 조합을 덮도록 올려서 15 바이트로 어림합니다.
MEMORY_BYTES_PER_PIXEL = 15
STATUS_NAMES = ("new", "ready", "analyzed", "stale", "failed")

# 화면 머리글(DESIGN 7장 '화면에는 한국어'). ImageJ 이름은 columns 의 'imagej' 로 따로 보냅니다.
SCREEN_NAMES = {
    "Area": "면적",
    "Feret": "최대 지름",
    "MinFeret": "최소 지름",
    "AR_Feret": "장폭비",
    "Major": "장축",
    "Minor": "단축",
    "AR": "장폭비",
    "RectL": "긴 변",
    "RectW": "짧은 변",
    "AR_Rect": "장폭비",
    "Perim.": "둘레",
    "Circ.": "원형도",
    "Solidity": "충실도",
    "Round": "둥글기",
    "X": "무게중심 X",
    "Y": "무게중심 Y",
    # SG 여섯 열(SmartGrain 논문 정의, SG 화면 단계 A). 정의 이름 'SG' 는 화면이 머리글에 붙입니다(예: '길이(SG)').
    "SG_L": "길이",
    "SG_W": "폭",
    "SG_LWR": "장폭비",
    "SG_AS": "면적",
    "SG_PL": "둘레",
    "SG_CS": "원형도",
}
# 화면에 보내는 길이·폭 정의(SG 화면 단계 A, 2026-12-10). 엔진의 네 정의(Feret, 타원, 사각형, SG) 그대로입니다.
# 'SG' 는 SG 값(엔진 결과의 'sg_rows')이 있을 때만 보냅니다: 레시피 보기(/api/state 의 recipe)는 엔진 레시피가
# SG 값을 재는 것(engine.SG_RECIPES, 종자)일 때, 결과(/result)는 그 결과에 sg_rows 가 있을 때입니다.
# SG 값이 없으면 앞의 세 정의(IMAGEJ_DEFINITIONS)만 보내고 SG 열도 넣지 않습니다(SG 3단계까지와 같은 응답).
# 기본 정의는 레시피의 기본 정의 그대로입니다(seed_shape 는 Feret, 추천 13). 레시피의 기본 정의가 'SG' 인데 SG 값이
# 없는 결과이면(엔진이 막으므로 생기지 않지만) 첫 정의(Feret)로 보냅니다.
SCREEN_DEFINITIONS = tuple(engine.DEFINITIONS)
IMAGEJ_DEFINITIONS = tuple(d for d in SCREEN_DEFINITIONS if d != engine.SG_DEFINITION)

# 정의 묶음 안에서 열이 맡는 자리(화면의 '길이', '폭', '장폭비' 열)
_ROLES = {"Feret": "length", "MinFeret": "width", "AR_Feret": "ratio",
          "Major": "length", "Minor": "width", "AR": "ratio",
          "RectL": "length", "RectW": "width", "AR_Rect": "ratio",
          "SG_L": "length", "SG_W": "width", "SG_LWR": "ratio"}
# SG 를 고른 표에서 SG 열이 맡는 정의 밖 열의 자리(추천 3: SG 를 고르면 면적·둘레·원형도도 SG 값으로 보임).
# 결과 columns 의 SG 열에 'replaces': <그 자리의 ImageJ 열 key> 로 보냅니다. 충실도(Solidity)는 SG 정의가 없어
# 맡는 열이 없습니다(SG 를 고른 동안 화면이 숨김). 다른 열의 'replaces' 는 None 입니다.
SG_REPLACES = {"SG_AS": "Area", "SG_PL": "Perim.", "SG_CS": "Circ."}

# 화면 문구(DESIGN 7장: 존댓말, 한 문장에 한 뜻, 느낌표 없음. 오류는 '무엇 + 할 일')
TEXT = {
    "not_found_image": ("사진 번호 '%s'을(를) 찾지 못했습니다.", "화면을 새로 고쳐 주십시오."),
    "version_conflict": ("사진 상태가 바뀌어 요청을 받지 않았습니다.", "바뀐 화면을 확인한 뒤 다시 해 주십시오."),
    "no_version": ("요청에 판 번호가 없습니다.", "화면을 새로 고쳐 주십시오."),
    "busy": ("분석이 끝나지 않아 받지 않았습니다.", "분석이 끝난 뒤 다시 해 주십시오."),
    # 검증 U-09: 읽는 중인 사진은 목록에서 빼지 않습니다(읽기가 끝나면 그 사진이 지금 보는 사진이 되기 때문입니다).
    "busy_load": ("사진을 읽는 중이라 받지 않았습니다.", "읽기가 끝난 뒤 다시 해 주십시오."),
    "not_analyzed": ("이 사진은 아직 분석하지 않았습니다.", "분석을 눌러 주십시오."),
    "not_loaded": ("이 사진은 아직 화면에 준비되지 않았습니다.", "목록에서 사진을 다시 눌러 주십시오."),
    "unknown_label": ("없는 물체 번호가 있습니다.", "화면을 새로 고쳐 주십시오."),
    "bad_labels": ("물체 번호 목록을 읽지 못했습니다.", "화면을 새로 고쳐 주십시오."),
    "bad_action": ("모르는 편집 동작입니다.", "화면을 새로 고쳐 주십시오."),
    "nothing_to_undo": ("되돌릴 것이 없습니다.", ""),
    "nothing_to_redo": ("다시 할 것이 없습니다.", ""),
    "not_found_path": ("이 경로에 파일이나 폴더가 없습니다.", "경로를 다시 확인해 주십시오."),
    "unreadable": ("이 파일을 사진으로 읽지 못했습니다.", "PNG·TIFF·JPEG·BMP 파일인지 확인해 주십시오."),
    "file_locked": ("이 파일을 열지 못했습니다.", "다른 프로그램이 쓰고 있는지 확인해 주십시오."),
    "source_changed": ("'%s'가 연 뒤에 바뀌었습니다.", "사진을 다시 열어 분석해 주십시오."),
    "same_points": ("두 점이 같은 자리입니다.", "자의 두 눈금을 따로 찍어 주십시오."),
    "non_square": ("이 사진은 가로와 세로 dpi가 다릅니다.", "자로 축척을 정해 주십시오."),
    "bad_scale": ("축척 값이 맞지 않습니다.", "0보다 큰 숫자를 넣어 주십시오."),
    "bad_method": ("모르는 축척 방법입니다.", "화면을 새로 고쳐 주십시오."),
    "no_file_dpi": ("이 사진 파일에는 dpi가 적혀 있지 않습니다.", "스캔한 dpi를 넣거나 자로 축척을 정해 주십시오."),
    "no_exif_dpi": ("이 사진 파일의 EXIF에는 dpi가 없습니다.", "스캔한 dpi를 넣거나 자로 축척을 정해 주십시오."),
    # 용지 축척(Phase 9 갈래 S): 사진 크기를 모르면 mm/px 를 셀 수 없습니다
    "paper_no_size": ("사진 크기를 읽지 못해 용지로 축척을 정할 수 없습니다.", "스캔한 dpi를 넣거나 자로 축척을 정해 주십시오."),
    "bad_threshold": ("임계값 방법이나 값이 맞지 않습니다.", "Otsu, Triangle, 수동 값 가운데 하나를 골라 주십시오."),
    "bad_manual_value": ("수동 임계값이 맞지 않습니다.", "0 이상의 숫자를 넣어 주십시오."),
    "bad_settings": ("분리 설정 값이 맞지 않습니다.", "설정을 다시 확인해 주십시오."),
    # 검증 U-10: 어느 칸의 값이 틀렸는지와 넣을 수 있는 값을 적습니다.
    "bad_min_area": ("최소 면적 값이 맞지 않습니다.", "0 이상의 숫자를 넣어 주십시오."),
    "min_area_needs_scale": ("축척이 없어 최소 면적을 mm²로 쓸 수 없습니다.", "축척을 정하거나 최소 면적을 px로 넣어 주십시오."),
    # 까락·지경 제거(SG 화면 단계 A): 세기는 정수 0~15(엔진 THIN_MAX_ITERATIONS), 모양은 'disk'(원형)·'rect'(정사각형)
    "bad_thin": ("까락·지경 제거 세기 값이 맞지 않습니다.",
                 "0부터 %d까지의 정수를 넣어 주십시오." % engine.THIN_MAX_ITERATIONS),
    "bad_thin_kernel": ("까락·지경 제거 모양 값이 맞지 않습니다.", "원형이나 정사각형을 골라 주십시오."),
    # 내보내기의 길이·폭 정의(SG 화면 단계 A): 엔진의 네 정의(Feret, 타원, 사각형, SG) 밖의 값
    "bad_definition": ("모르는 길이·폭 정의입니다.", "화면을 새로 고쳐 주십시오."),
    # 할 일 글의 단추 이름은 화면의 [결과 폴더 열기](index.html reveal-button, P8-26)와 같게 씁니다(독립 검증 V1-03).
    "unknown_export": ("이 내보내기 기록을 찾지 못했습니다.", "다시 내보낸 뒤 [결과 폴더 열기]를 눌러 주십시오."),
    "empty_text": (EMPTY_TEXT_MESSAGE, EMPTY_TEXT_ADVICE),
    "bad_paths": ("경로 목록을 읽지 못했습니다.", "파일이나 폴더 경로를 붙여 넣어 주십시오."),
    "stale_left_out": ("설정이나 축척이 바뀌어 다시 분석해야 합니다.", "이 사진을 다시 분석한 뒤 내보내 주십시오."),
    "not_analyzed_left_out": ("아직 분석하지 않았습니다.", "이 사진을 분석한 뒤 내보내 주십시오."),
    "no_images": ("내보낼 사진이 없습니다.", "사진을 분석한 뒤 내보내 주십시오."),
    "busy_left_out": ("분석이 끝나지 않았습니다.", "분석이 끝난 뒤 내보내 주십시오."),
    # Phase 5 색 범주(DESIGN_P5 3.8): 레시피·표본색·겹쳐 보기·내 레시피 저장
    "unknown_recipe": ("모르는 레시피입니다.", "화면을 새로 고쳐 주십시오."),
    "not_samples_recipe": ("이 사진의 레시피는 표본색을 쓰지 않습니다.",
                           "표본색 레시피(종자 색 비율, 잎 변색·병반)를 골라 주십시오."),
    "bad_samples_action": ("모르는 표본색 동작입니다.", "화면을 새로 고쳐 주십시오."),
    "bad_point": ("찍은 점의 좌표를 읽지 못했습니다.", "화면을 새로 고쳐 주십시오."),
    "point_outside": ("찍은 점이 사진 밖입니다.", "사진 안을 눌러 주십시오."),
    "unknown_category": ("'%s' 범주를 찾지 못했습니다.", "화면을 새로 고쳐 주십시오."),
    "unknown_sample": ("지울 표본을 찾지 못했습니다.", "화면을 새로 고쳐 주십시오."),
    "background_fixed": ("'배경' 범주는 이름을 바꾸거나 지울 수 없습니다.", "다른 범주를 골라 주십시오."),
    "category_name_empty": ("범주 이름이 비어 있습니다.", "이름을 넣어 주십시오."),
    "category_name_long": ("범주 이름은 20자까지 쓸 수 있습니다.", "더 짧은 이름을 넣어 주십시오."),
    "category_name_chars": ("범주 이름에 쉼표, 큰따옴표, 줄바꿈은 쓸 수 없습니다.", "다른 글자로 바꿔 주십시오."),
    "category_name_start": ("범주 이름은 =, +, -, @ 로 시작할 수 없습니다.",
                            "엑셀이 수식으로 읽지 않게 다른 글자로 시작해 주십시오."),
    "category_name_reserved": ("'%s'은(는) 범주 이름으로 쓸 수 없습니다.", "다른 이름을 넣어 주십시오."),
    "category_name_taken": ("'%s' 범주가 이미 있습니다.", "다른 이름을 넣어 주십시오."),
    "too_many_categories": ("범주는 배경을 빼고 11개까지 만들 수 있습니다.", "쓰지 않는 범주를 지운 뒤 더해 주십시오."),
    "too_many_samples": ("한 범주에 표본은 50개까지 찍을 수 있습니다.", "필요 없는 표본을 지운 뒤 찍어 주십시오."),
    "samples_missing": ("표본이 없는 범주가 있어 분석하지 않았습니다: %s.", "사진에서 그 범주의 부분을 찍어 주십시오."),
    "no_category": ("배경이 아닌 범주가 없어 분석하지 않았습니다.", "[범주 더하기]로 잴 범주를 하나 이상 더해 주십시오."),
    "no_overlay": ("이 분석에는 색 범주 그림이 없습니다.", "다시 분석해 주십시오."),
    "recipe_name_empty": ("레시피 이름이 비어 있습니다.", "이름을 넣어 주십시오."),
    "recipe_name_long": ("레시피 이름은 40자까지 쓸 수 있습니다.", "더 짧은 이름을 넣어 주십시오."),
    "recipe_name_chars": ("레시피 이름에 파일 이름으로 쓸 수 없는 글자가 있습니다.",
                          "빗금, 쌍점, 별표, 물음표, 큰따옴표, 꺾쇠, 세로줄과 줄바꿈을 빼 주십시오."),
    "recipe_name_reserved": ("'%s'은(는) Windows가 쓰는 이름이라 파일 이름으로 쓸 수 없습니다.",
                             "다른 이름을 넣어 주십시오."),
    "recipe_name_builtin": ("기본 레시피와 같은 이름은 쓸 수 없습니다.", "다른 이름을 넣어 주십시오."),
    "recipe_no_category": ("배경이 아닌 범주가 없어 레시피로 저장하지 않았습니다.",
                           "[범주 더하기]로 잴 범주를 하나 이상 더해 주십시오."),
    "recipe_exists": ("같은 이름의 내 레시피가 있습니다.", "덮어쓰려면 [덮어쓰기]를 눌러 주십시오."),
    "recipe_in_use": ("이 레시피로 분석한 사진이 열려 있어 덮어쓰지 않았습니다.", "다른 이름으로 저장해 주십시오."),
    "recipe_save_unavailable": ("'내 레시피' 폴더가 정해지지 않아 저장하지 않았습니다.",
                                "실행.bat 으로 프로그램을 다시 시작해 주십시오."),
    "recipe_save_failed": ("레시피 파일을 저장하지 못했습니다.", "'내 레시피' 폴더에 쓸 수 있는지 확인해 주십시오."),
    # Phase 6 부분 영역(설계 4.3)
    "not_part_recipe": ("이 사진의 레시피는 부분 영역을 재지 않습니다.", "'배 면적비' 레시피를 고른 뒤 그려 주십시오."),
    "regions_not_for_lumen": ("줄기 단면은 강을 자동으로 찾으므로 영역을 그리지 않습니다.",
                              "강이 이상하면 구멍 메우기가 꺼져 있는지 확인하고 다시 분석해 주십시오."),
    "bad_region_action": ("영역 요청의 종류를 알 수 없습니다.", "화면을 새로 고친 뒤 다시 해 주십시오."),
    "bad_part_source": ("배 재는 법은 '색으로'나 '직접 그리기'여야 합니다.", "화면을 새로 고친 뒤 다시 골라 주십시오."),
    "draw_not_chosen": ("지금은 배를 색으로 잽니다.", "[직접 그리기]를 고른 뒤 그려 주십시오."),
    "region_bad_points": ("영역의 꼭짓점 목록이 맞지 않습니다.", "다각형을 다시 그려 주십시오."),
    "region_too_few_points": ("꼭짓점이 3개보다 적어 영역을 닫을 수 없습니다.", "꼭짓점을 3개 이상 찍은 뒤 닫아 주십시오."),
    "region_too_many_points": ("꼭짓점이 1000개보다 많습니다.", "영역을 나눠 그려 주십시오."),
    "region_point_outside": ("사진 밖에 찍은 꼭짓점이 있습니다.", "사진 안에서만 꼭짓점을 찍어 주십시오."),
    "region_self_cross": ("다각형의 변이 서로 엇갈렸습니다.", "변이 엇갈리지 않게 다시 그려 주십시오."),
    "region_empty": ("다각형 안에 든 픽셀이 없습니다.", "조금 더 크게 그려 주십시오."),
    "region_flat": ("꼭짓점이 모두 한 직선 위에 있어 다각형에 넓이가 없습니다.", "배 둘레를 따라 꼭짓점을 찍어 주십시오."),
    "region_no_object": ("그린 영역이 어느 물체와도 겹치지 않습니다.", "배를 잴 낟알 위에 그려 주십시오."),
    "region_on_excluded": ("프로그램이 뺀 물체(사진 테두리에 닿음·작음) 위에는 영역을 그릴 수 없습니다.",
                           "그 낟알을 재려면 가장자리 물체 제외나 최소 면적을 바꿔 다시 분석한 뒤 그려 주십시오."),
    "parts_recipe_stale": ("지금 고른 레시피가 이 결과를 낸 레시피와 다릅니다.", "다시 분석한 뒤 영역을 그리거나 지워 주십시오."),
    "too_many_regions": ("이 사진의 영역이 2000개입니다. 더 그릴 수 없습니다.", "필요 없는 영역을 지운 뒤 그려 주십시오."),
    "unknown_region": ("그 영역을 찾지 못했습니다.", "화면을 새로 고친 뒤 다시 해 주십시오."),
    "part_category_fixed": ("'%s' 범주는 배 면적비에 쓰므로 이름을 바꾸거나 지울 수 없습니다.", "다른 범주를 고쳐 주십시오."),
    # Phase 7 모두 분석(DESIGN_P7 2.1·2.4·2.6·2.7)
    "batch_running": ("모두 분석하는 중이라 받지 않았습니다.", "[멈추기]를 누르거나 모두 분석이 끝난 뒤 다시 해 주십시오."),
    "batch_recipe_differs": ("지금 사진의 레시피('%s')가 지금 레시피('%s')와 달라 모두 분석을 시작하지 않았습니다.",
                             "레시피 목록에서 레시피를 고르거나 [지금 레시피로 다시 분석]을 누른 뒤 다시 해 주십시오."),
    "batch_failed_left_out": ("모두 분석에서 실패한 사진이라 넣지 않았습니다.",
                              "실패 목록에서 [다시 시도]를 누르거나 이 사진을 따로 분석해 주십시오."),
    "bad_batch_body": ("모두 분석 요청을 읽지 못했습니다.", "화면을 새로 고쳐 주십시오."),
    "batch_no_images": ("분석할 사진이 없습니다.", "모두 지금 설정으로 분석했습니다."),
    "unknown_job": ("이 작업 번호를 찾지 못했습니다.", "화면을 새로 고쳐 주십시오."),
    # Phase 11 화면(P11-D·E·G): 표본 자동 찍기, 최소 면적 제안 값, 모두 분석의 사진마다 찍기
    "suggest_not_seed": ("표본 자동 찍기는 색 범주가 없는 종자 레시피(종자 형태 등)의 사진에서만 쓸 수 있습니다.",
                         "종자 형태 레시피로 분석한 사진에서 다시 해 주십시오. 색 비율 레시피의 표본은 손으로 찍어 주십시오."),
    "suggest_no_recipe": ("'종자 형태(표본색)' 레시피가 없어 표본을 찍지 않았습니다.", "프로그램을 다시 시작해 주십시오."),
    "no_min_area_suggestion": ("이 결과에는 최소 면적 제안 값이 없습니다.", "다시 분석한 뒤 해 주십시오."),
    "batch_suggest_unavailable": ("사진마다 표본 자동 찍기는 '종자 형태(표본색)' 레시피에서만 쓸 수 있습니다.",
                                  "그 레시피를 고른 뒤 다시 해 주십시오."),
}
# Phase 11 화면(P11-D, docs/DECISIONS.md 2026-12-22 Phase 11 갈래 S11)
SUGGEST_HISTORY_TEXT = "표본 자동 찍기"          # 기록 kind 'suggest'(점 넣기와 다시 분석을 한 건으로)
SUGGEST_MANUAL_ADVICE = "손으로 찍어 주십시오."   # 실패 글 뒤에 붙이는 할 일(조용한 실패 금지)
# 모두 분석의 '사진마다 표본 자동 찍기'(P11-G)에서 한 사진의 제안이 실패했을 때 그 사진 결과에 붙이는 화면 '주의'.
# 결과표·분석조건.json 의 warnings 에는 넣지 않습니다(엔진 경고가 아님. 분석조건.json 에는 sample_suggestion 으로 남김)
# QA 그림 주의 줄에도 같은 글을 씁니다(plantimg.export.SUGGEST_FAILED_QA_BANNER, 재수정 1차 V11UI-04)
SUGGEST_BATCH_FAILED_BANNER = engine.SUGGEST_FAILED_QA_BANNER
SUGGEST_BATCH_FAILED_MESSAGE = "모두 분석에서 이 사진의 표본을 자동으로 찍지 못했습니다. %s"
SUGGEST_BATCH_FAILED_ADVICE = ("이 사진은 '%s' 사진의 표본으로 분석했습니다. 결과가 이상하면 이 사진에서 [표본 자동 찍기]를 "
                               "누르거나 표본을 손으로 찍어 주십시오.")
# [표본 자동 찍기]가 점 없이 둔 낟알다운 물체 무리(재수정 3.1 V3a-R11-3-E3, 재수정 3.2 R113-N6). 표본 점이 모두 이 사진에서
# 자동으로 찍은 점인 동안 결과마다 화면 '주의'로 보이고(다음 분석 뒤에도), QA 그림 주의 줄에도 같은 짧은 글을 적습니다
# (plantimg.export.SUGGEST_LOST_QA_BANNER). 무리를 뺀 까닭(크기·모양·색)은 하나로 말할 수 없어 적지 않습니다.
SUGGEST_LOST_BANNER = engine.SUGGEST_LOST_QA_BANNER
SUGGEST_LOST_GROUP = "같은 색 물체 %d개(길이 중앙값 약 %s)"
SUGGEST_LOST_MESSAGE = "%s에는 자동 찍기가 낟알 점을 찍지 않아 결과에 들지 않았습니다."
# 재수정 5차(C1, 독립 재확인 R1132-N3): 색이 다른 낟알이 여럿 빠지면 한 점만 더해서는 다른 색 낟알이 계속 빠지므로 '색이 다른
# 낟알마다 점을 하나씩'을 적습니다
SUGGEST_LOST_ADVICE = ("이 물체가 낟알이면 그 위에 '낟알' 표본을 한 점 더 찍어 주십시오. 색이 다른 낟알이 여럿이면 색이 다른 "
                       "낟알마다 점을 하나씩 찍어 주십시오. 그때 낟알 점이 낟알 아닌 물체(라벨 막대·글자 등) 위에 있으면 그 "
                       "점은 지워 주십시오. 낟알이 아니면 그대로 두십시오.")
# 가장자리 물체 제외로 빠진 큰 물체만 있는 large_object(엔진 E11-1)의 화면 권고. 빠진 물체는 윤곽선이 없고
# [뺀 물체 보기]를 켜면 '테두리' 표시와 함께 보입니다(viewer.js). 엔진 권고의 첫 문장(할 일)은 그대로 씁니다.
# 재수정 1차(독립 검증 V11a-P11V-E3): 짙은·회색 종이가 스캐너를 다 덮지 않아 흰 띠가 테두리에 닿는 사진은 결과가 맞는데도
# 이 알림이 뜹니다(종이가 테두리로 빠진 사진과 한 사진만 보고는 가를 수 없어 알림은 그대로 냄). 그래서 둘째 문장에 넘겨도
# 되는 때를 적습니다.
LARGE_EDGE_ONLY_SENTENCE = ("[뺀 물체 보기]를 켜고 '테두리' 표시가 붙은 큰 물체를 확인해 주십시오. 그 물체가 스캐너 유리나 "
                            "종이 밖 여백 같은 배경 띠이고 번호가 붙은 물체가 낟알이면 결과는 맞으니 이 알림은 넘겨도 "
                            "됩니다.")
# 재수정 1차(독립 검증 V11UI-02): 이 사진에서 자동으로 찍은 점으로 분석했는데도 large_object 가 남으면, 표본을 다시 찍으라는
# 엔진 권고의 첫 문장(표본색: '배경 표본에 물체 둘레의 종이 색을 찍었는지 확인해 주십시오.') 대신 이 글을 씁니다. 백미처럼
# 낟알 색이 흰 여백에 가까우면 종이·여백 경계의 중간색 고리가 낟알 범주로 닫혀 [구멍 메우기]가 종이를 채웁니다(SPEC 5.7
# 알려진 한계). 화면은 이때 [표본 자동 찍기]를 다시 두지 않습니다(같은 점이 다시 찍혀 되풀이됨).
LARGE_AFTER_SUGGEST_ADVICE = ("자동으로 찍은 점이 배경과 낟알 위에 있는지 확인해 주십시오. 점이 맞으면 [구멍 메우기]를 끄고 "
                              "다시 분석해 보십시오. 종이와 여백의 경계가 닫힌 고리로 잡혀 구멍 메우기로 종이가 채워졌을 "
                              "수 있습니다. ")
LARGE_SAMPLES_FIRST_SENTENCE = "배경 표본에 물체 둘레의 종이 색을 찍었는지 확인해 주십시오. "
# 재수정 1차(독립 검증 V11UI-06): 중간색 알림(background_midtone_category)의 글을 사용자가 뺀 물체를 빼고 다시 셉니다.
# 엔진 글(분석 기록·QA 그림)은 그대로이고 화면 사본만 바꿉니다. details['evidence_labels'] 는 분석 때 그대로 두고(단추가 뺀
# 물체를 빼고 셈) 'excluded_labels'(뺀 근거 번호)를 더합니다.
MIDTONE_ENGINE_THIRD = "이 사진에서는 두 배경 색 사이에 낀 물체가 %d개(번호 %s) 있습니다."
MIDTONE_ENGINE_BANNER = "배경 두 색 사이의 물체 %d개는 배경일 수 있습니다"
MIDTONE_SOME_EXCLUDED = "뺀 물체 %d개(번호 %s)는 세지 않았습니다."
MIDTONE_ALL_EXCLUDED = "두 배경 색 사이에 낀 물체 %d개(번호 %s)를 모두 뺐습니다."
# Phase 7 모두 분석(DESIGN_P7 2.4 (라)). 진행 글은 서버가 만들고 화면은 그대로 한 줄로 보입니다(C-14).
BATCH_PROGRESS_TEXT = "%d장 중 %d장 분석함"
BATCH_FAILED_TEXT = " · 실패 %d장"
BATCH_TAIL_TEXT = {"stopping": " · 멈추는 중", "done": " · 마쳤습니다", "stopped": " · 멈췄습니다", "error": " · 끊겼습니다"}
BATCH_HISTORY_TEXT = "모두 분석"           # 기록 kind 'batch'(2.5)
BATCH_NOW_TEXT = "%s 를 분석하고 있습니다"
BATCH_WAIT_TEXT = "다음 사진을 준비하고 있습니다"
BATCH_END_TEXT = "끝났습니다"
# 파일 자체를 읽지 못한 실패의 code(검증 재수정 U2). 이 까닭으로 실패한 사진은 설정 때문에 '못 함'이 되어도 이 까닭을 보입니다
BATCH_FILE_FAILURE_CODES = ("unreadable", "not_found", "file_locked")
# 대상에서 뺀 까닭(2.3·2.4 (나)): code → 글
BATCH_SKIP_TEXT = {
    "busy": "분석이 끝나지 않은 사진이라 넣지 않았습니다.",
    "already": "이미 같은 설정으로 분석한 사진이라 건너뛰었습니다.",
    "not_failed": "실패한 사진이 아니라 넣지 않았습니다.",
    "removed": "목록에서 빠진 사진이라 분석하지 않았습니다.",
}
# 계획의 임계값 방법 글(2.4 (가) method_text)
BATCH_METHOD_TEXT = {"otsu": "Otsu 자동", "triangle": "Triangle 자동", "manual": "수동 %s", "samples": "표본색"}
# 내보내기 오류 가운데 화면에서 할 수 있는 일로 권고를 바꾸는 것(plantimg.export 의 권고는 일괄 처리에도 쓰는 글입니다).
# 'out_in_source': 화면에는 결과 폴더를 고르는 방법이 없으므로 사진을 새 폴더에 넣게 합니다(검증 V4-03·R-01).
# 열 때의 'holds_results' 권고(plantimg.app.paths.HOLDS_RESULTS_ADVICE)와 같은 글입니다.
EXPORT_ADVICE = {
    "out_in_source": HOLDS_RESULTS_ADVICE,
}
# 내보내기 오류의 권고 뒤에 화면에서만 할 수 있는 다른 길을 한 문장 덧붙이는 것: (사진이 한 장일 때, 여러 장일 때).
# 'unit_mixed': 축척 없는 사진의 축척을 정하지 않고도, 그 사진을 목록에서 빼면 나머지를 내보낼 수 있습니다(검증 U-09).
# 엔진의 글(plantimg.export)은 일괄 처리에도 쓰므로 그대로 둡니다.
EXPORT_ADVICE_MORE = {
    "unit_mixed": ("이 사진 없이 내보내려면 사진 목록에서 빼 주십시오.",
                   "이 사진들 없이 내보내려면 사진 목록에서 빼 주십시오."),
}
RELEASED_NOTICE = "다시 분석해 뺀 물체 %d개가 풀렸습니다. Ctrl+Z로 되돌릴 수 있습니다."
CHANGED_NOTICE = "'%s'가 연 뒤에 바뀌어 새로 읽었습니다. 다시 분석해 주십시오."
# 화면에는 QA 그림이 없습니다(QA 그림은 내보낸 결과 폴더에 있습니다). 엔진의 권고에 'QA 그림에서 …'가 든 경고는
# 화면에서 따라 할 수 있는 글로 바꿔 보냅니다(검증 D-04, screen_advice). 엔진의 글과 내보낸 파일의 글은 그대로입니다.
# SCREEN_ADVICE 는 엔진 권고가 늘 같은 글인 경고의 권고 전체를 바꾸는 글이고, 사진마다 달라지는 경고는 아래
# SCREEN_SENTENCES 가 'QA 그림' 문장만 바꿉니다.
# Phase 9b 의 새 경고 셋도 같은 규칙으로 바꿉니다(독립 검증 V2-9b-02). 화면에서 할 수 있는 일만 적습니다.
# - edge_removed_largest: 테두리로 빠진 물체는 [뺀 물체 보기]를 켜면 '테두리' 표시와 함께 보입니다(viewer.js).
# - thin_fragments: 번호가 사진 위에 있고, 물체를 눌러 뺄 수 있으므로 '화면에서'를 뺍니다. 어느 번호인지는 message 에만
#   있고, 화면은 짧은 글(banner)이 있는 경고의 message 를 '자세히' 안에 두므로 그곳을 가리킵니다(검증 VA-02).
# - thin_removed_objects: 사라진 물체는 결과 물체가 아니어서 사진 위에 윤곽선 없이 남아 보입니다.
SCREEN_ADVICE = {
    "split_suspect": ("사진에서 번호 옆 ? 물체를 확인해 주십시오. 낟알이 아니면 빼 주십시오. "
                      "값은 보정하지 않고 ImageJ와 같이 한 물체로 두었습니다."),
    "edge_removed_largest": ("[뺀 물체 보기]를 켜고 '테두리' 표시가 붙은 물체를 확인해 주십시오. "
                             "낟알의 까락·지경이 사진 테두리에 닿았다면 '가장자리 물체 제외'를 꺼 주십시오. "
                             "값은 보정하지 않았습니다."),
    "thin_fragments": ("'자세히'에 적힌 번호의 물체를 사진에서 확인해 주십시오. "
                       "낟알이 아닌 조각(지경·까락 끝이나 비닐 조각)이면 그 번호를 빼 주십시오. "
                       "값은 보정하지 않았습니다."),
    "thin_removed_objects": ("사진에서 윤곽선 없이 남은 물체를 확인해 주십시오. "
                             "재야 할 물체가 사라졌으면 까락·지경 제거 세기를 낮춰 주십시오. "
                             "값은 보정하지 않았습니다."),
    # Phase 10(P10-2): 뺄 물체 후보 알림 둘. 재수정(독립 검증 V2-V2-04·V2-V2-02): 맞춤 배율에서는 번호 알약이 숨는 작은
    # 물체가 많고, 한 물체에 글자는 하나라 표시가 붙은 물체 가운데 번호 옆 글자가 다른 것도 있습니다. 그래서 '번호 옆 △
    # 물체를 확인'이 아니라, 표시가 붙은 물체를 모두 고르는 개체 표 위 단추(고른 물체는 어느 배율에서나 틸블루 윤곽)를
    # 가리킵니다.
    "odd_shape_objects": ("개체 표 위 [△] 단추를 누르면 그 물체들이 사진에 틸블루로 보입니다. "
                          "낟알이 아니면 [빼기]로 빼 주십시오. 값은 보정하지 않았습니다."),
    "short_pieces": ("개체 표 위 [싸] 단추를 누르면 그 물체들이 사진에 틸블루로 보입니다. "
                     "싸라기를 빼고 재려면 [빼기]로 빼 주십시오. 값은 보정하지 않았습니다."),
}
# Phase 9b 마무리(MC-6): 엔진 권고에 'QA 그림에서'가 남은 나머지 경고도 같은 규칙으로 바꿉니다. 이 경고들은 엔진 권고가
# 사진마다 달라집니다(흐린 테두리의 범주 이름과 배경 후보, 큰 물체의 첫 문장은 자동 임계값인지 표본색인지, 배경 두 색은
# 근거의 유무). 그래서 권고 전체를 고정 글로 바꾸지 않고 'QA 그림'이 든 문장만 화면 글로 바꿉니다. 나머지 문장(할 일,
# 값을 어떻게 두었는지)과 문장 수는 엔진 글 그대로입니다. 꼴: code → ((엔진 문장, 화면 문장), ...).
# '{name}' 은 엔진이 넣은 범주 이름(작은따옴표 포함)이고 화면 문장에 그대로 옮깁니다. 화면에서 할 수 있는 일만 적습니다.
# - large_object: [윤곽]이 처음부터 켜져 있어 사진 위에 큰 물체의 윤곽선이 보입니다.
# - auto_threshold_disagree: 놓친 물체나 부분은 윤곽선 밖에 남아 보입니다. '[Otsu]로 바꿔' 문장은 엔진 글 그대로입니다.
# - background_midtone_category: 근거가 있으면 message 에 그 번호가 있고 번호가 사진 위에 보입니다. 근거가 없으면(알림)
#   두 배경 색의 경계를 따라 잡힌 물체가 있는지 윤곽선으로 봅니다. 빼는 길('화면에서 빼 주십시오')은 엔진 글 그대로입니다.
#   '주의'에는 짧은 글(banner)이 있어 화면은 message 를 '자세히' 안에 둡니다. 그래서 번호가 있는 곳을 적습니다(검증 VA-02).
# - edge_midtone_category: 표본색 결과에만 나오고, 그 결과에는 [색 범주] 겹쳐 보기가 있어 물체 안을 범주 색으로 칠합니다
#   (범례에 범주 이름. QA 그림은 사진 전체를 칠하지만 테두리 픽셀은 물체 안이라 화면에서도 보임). 테두리 띠는 1~2 px 이라
#   100 %에서는 윤곽선에 가려 거의 보이지 않으므로 '사진을 확대해'를 넣습니다(검증 VA-01. 문장 수는 그대로).
SCREEN_SENTENCES = {
    "large_object": (
        ("QA 그림에서 큰 물체의 윤곽을 확인해 주십시오.",
         "사진에서 큰 물체의 윤곽선을 확인해 주십시오."),
    ),
    "auto_threshold_disagree": (
        ("QA 그림에서 놓친 물체가 없는지 확인해 주십시오.",
         "사진에서 윤곽선 밖에 남은 물체나 물체 일부가 없는지 확인해 주십시오."),
    ),
    "background_midtone_category": (
        ("QA 그림에서 그 물체가 재야 할 물체인지 확인해 주십시오.",
         "'자세히'에 적힌 번호의 물체가 재야 할 물체인지 사진에서 확인해 주십시오."),
        ("두 배경 색이 맞닿은 사진이면 QA 그림에서 그 경계에 잡힌 물체가 없는지 확인해 주십시오.",
         "두 배경 색이 맞닿은 사진이면 그 경계를 따라 윤곽선이 그려진 물체가 없는지 확인해 주십시오."),
    ),
    "edge_midtone_category": (
        ("QA 그림에서 테두리에 잡힌 {name} 픽셀을 확인해 주십시오.",
         "[색 범주]를 켜고 사진을 확대해 물체 테두리가 {name} 범주 색으로 칠해졌는지 확인해 주십시오."),
    ),
}


def _sentence_rule(engine_text, screen_text):
    """(엔진 문장, 화면 문장) → (정규식, 바꿀 글을 만드는 함수). '{name}' 자리는 작은따옴표로 싼 가장 짧은 글입니다."""
    pattern = re.compile("('.*?')".join(re.escape(part) for part in engine_text.split("{name}")))

    def replace(match):
        return screen_text.replace("{name}", match.group(1)) if match.groups() else screen_text
    return pattern, replace


_SCREEN_SENTENCE_RULES = {code: tuple(_sentence_rule(e, s) for e, s in rules)
                          for code, rules in SCREEN_SENTENCES.items()}


def screen_advice(code, advice):
    """화면 인스펙터로 보낼 권고(검증 D-04·V2-9b-02, Phase 9b 마무리 MC-6). 엔진의 권고는 바꾸지 않고 새 글을 돌려줍니다.

    SCREEN_ADVICE 에 있는 code 는 예전처럼 권고가 무엇이든 권고 전체를 그 글로 바꿉니다. SCREEN_SENTENCES 에 있는 code 는
    'QA 그림'이 든 문장만 화면 글로 바꿉니다. 그 밖의 code 와, SCREEN_SENTENCES 쪽의 글이 아닌 권고(None 등)는 그대로
    돌려줍니다."""
    if code in SCREEN_ADVICE:
        return SCREEN_ADVICE[code]
    if not isinstance(advice, str):
        return advice
    for pattern, replace in _SCREEN_SENTENCE_RULES.get(code, ()):
        advice = pattern.sub(replace, advice)
    return advice


# 화면 '자세히'에는 물체 번호를 모두 적습니다(Phase 9b 마무리 독립 재확인 N-01). 엔진 message 는 번호를 다섯 개까지만
# 적고 나머지는 '외 n개'로 줄입니다(QA 그림 주의 줄·콘솔용, 그대로 둠). 화면 권고는 "'자세히'에 적힌 번호의 물체"를
# 보라고 하므로, 여섯 개 이상이면 화면으로 보내는 message 사본에서 줄인 목록을 전체 목록으로 바꿉니다.
# code → details 안에서 전체 번호 목록이 든 키.
SCREEN_FULL_LABEL_KEYS = {
    "split_suspect": "labels",
    "thin_fragments": "labels",
    "large_object": "labels",
    "background_midtone_category": "evidence_labels",
    # Phase 10 의 두 알림은 번호를 '번호 옆에 실제로 그려지는 글자'로 묶어 적습니다(재수정 V1-V1-01). details['marks'] 는
    # [{'mark', 'labels'}] 이고 묶음마다 '(번호 …)' 하나씩을 차례로 바꿉니다(screen_message).
    "odd_shape_objects": "marks",
    "short_pieces": "marks",
}


def screen_message(code, message, details):
    """화면 인스펙터로 보낼 message(N-01). 엔진의 message 는 바꾸지 않고 새 글을 돌려줍니다.

    SCREEN_FULL_LABEL_KEYS 의 code 이고 details 의 번호 목록이 _MESSAGE_MAX_LABELS 개보다 많으면, message 안의
    줄인 목록('1, 2, 3, 4, 5 외 n개')을 번호 전체로 바꿉니다. 그 밖에는 그대로 돌려줍니다."""
    key = SCREEN_FULL_LABEL_KEYS.get(code)
    if key is None or not isinstance(message, str) or not isinstance(details, dict):
        return message
    if key == "marks":
        return _screen_group_message(message, details.get(key))
    labels = details.get(key)
    if not isinstance(labels, list) or len(labels) <= _MESSAGE_MAX_LABELS:
        return message
    short = _number_list(labels)
    if short not in message:
        return message
    return message.replace(short, ", ".join(str(k) for k in labels), 1)


def _screen_group_message(message, groups):
    """번호를 글자별 묶음으로 적은 message(Phase 10 재수정): 묶음마다 '(번호 줄인 목록)' 을 차례로 찾아 번호 전체로 바꿉니다.
    앞 묶음을 바꾼 자리 뒤에서만 찾으므로 한 묶음의 목록이 다른 곳과 겹쳐 바뀌지 않습니다. 찾지 못하면 엔진 글 그대로."""
    if not isinstance(groups, list):
        return message
    out, pos = message, 0
    for group in groups:
        labels = group.get("labels") if isinstance(group, dict) else None
        if not isinstance(labels, list):
            return message
        short = "(번호 %s)" % _number_list(labels)
        at = out.find(short, pos)
        if at < 0:
            return message
        full = "(번호 %s)" % ", ".join(str(k) for k in labels)
        out = out[:at] + full + out[at + len(short):]
        pos = at + len(full)
    return out


# 뺄 물체 후보 알림 둘(Phase 10)을 화면에서 사용자가 뺀 물체를 빼고 다시 셉니다(Phase 10 재수정 2차, 독립 재확인 R-01).
# 지적: 화면 권고가 '개체 표 위 [△] 단추를 누르면 …'인데, 표시가 붙은 물체를 모두 빼면 그 단추는 0 으로 꺼집니다. 알림이
# 분석 때 글 그대로 남아 누를 수 없는 단추를 누르라고 했습니다. 내보낸 QA 그림 주의 줄은 이미 뺀 물체를 빼고 다시 셉니다
# (plantimg.export._result_for_qa, 재수정 V1-V1-03).
# 세는 곳은 화면 서버입니다. 같은 엔진 함수(object_mark_banner·object_mark_message, QA 그림 줄과 같은 규칙)로 세어 글이 한
# 곳에서만 만들어지고, 화면(app.js)에 같은 규칙을 두 번 쓰지 않습니다. 뺀 물체가 바뀌는 요청(빼기·되살리기·되돌리기·다시
# 하기)의 답에 'mark_warnings' 로 붙이고, /result 도 같은 함수로 셉니다.
# - 표시가 붙은 물체 가운데 뺀 것이 없으면: 분석 때 글 그대로
# - 일부를 뺐으면: 남은 물체로 banner·message·details 를 다시 씀(권고는 그대로. 단추가 남은 수로 켜져 있음)
# - 모두 뺐으면: 아래 글로 바꿈(banner 없음 → 라벨 '알림'). 권고는 단추가 아니라 [되살리기]를 가리킵니다.
#   번호는 모두 적습니다(재수정 3차, 독립 재확인 R2-01). 예전에는 엔진 글처럼 다섯 개까지만 적고 '외 n개'로 줄여, 권고가
#   고르라는 물체 가운데 여섯째부터의 번호를 화면 어디에서도 알 수 없었습니다([△]/[싸] 단추는 뺀 물체를 고르지 않음).
#   화면 사본은 번호를 모두 적는다는 규칙(Phase 9b 마무리 MC-9·N-01, 위 screen_message)과 일부를 뺐을 때의 글에 맞춥니다.
# 엔진 결과(분석 기록)·분석조건.json 의 알림은 바꾸지 않습니다(SPEC 5.6).
MARK_ALL_EXCLUDED = {"odd_shape_objects": "모양이 다른 물체 %d개(번호 %s)를 모두 뺐습니다.",
                     "short_pieces": "짧은 물체 %d개(번호 %s)를 모두 뺐습니다."}
MARK_ALL_EXCLUDED_ADVICE = "되살리려면 개체 표에서 그 물체를 골라 [되살리기]를 누르십시오."
# details 안에서 물체마다 하나씩 든 값(details['labels'] 와 같은 차례). 일부를 뺐을 때 남은 번호와 같이 줄입니다.
_MARK_PER_OBJECT_KEYS = ("solidity", "area_to_median", "feret_to_median")


def screen_mark_warning(item, objects, excluded):
    """화면으로 보낼 뺄 물체 후보 알림 하나(위 설명). item 은 화면 사본(권고·message 를 화면 글로 바꾼 것), objects 는 엔진
    결과의 물체(번호·flags), excluded 는 사용자가 뺀 번호 모음입니다. 바꿀 것이 없으면 item 을 그대로 돌려주고, 바꾸면 새
    dict 를 돌려줍니다(item 은 바꾸지 않음). 다른 code 는 그대로입니다."""
    code = item.get("code")
    if code not in OBJECT_MARK_CODES or not excluded:
        return item
    flag = OBJECT_MARK_CODES[code][0]
    flagged = [int(o["label"]) for o in objects if flag in (o.get("flags") or ())]
    gone = [k for k in flagged if k in excluded]
    if not gone:
        return item
    out = dict(item)
    if len(gone) == len(flagged):
        out.update(banner="", message=MARK_ALL_EXCLUDED[code] % (len(flagged), ", ".join(str(k) for k in flagged)),
                   advice=MARK_ALL_EXCLUDED_ADVICE,
                   details={"all_excluded": True, "labels": [], "marks": [], "excluded_labels": gone})
    else:
        remaining = [o for o in objects if int(o["label"]) not in excluded]
        details = copy.deepcopy(item.get("details") or {})
        order = details.get("labels") if isinstance(details.get("labels"), list) else []
        keep = [i for i, k in enumerate(order) if k not in excluded]
        for key in _MARK_PER_OBJECT_KEYS:
            if isinstance(details.get(key), list) and len(details[key]) == len(order):
                details[key] = [details[key][i] for i in keep]
        details.update(labels=[k for k in flagged if k not in excluded], marks=object_mark_groups(code, remaining),
                       excluded_labels=gone)
        out.update(banner=object_mark_banner(code, remaining), details=details,
                   message=screen_message(code, object_mark_message(code, remaining), details))
    out["kind"] = notice_kind(out)
    return out


def screen_midtone_warning(item, excluded):
    """중간색 알림(background_midtone_category) 화면 사본 하나를 사용자가 뺀 근거 물체를 빼고 다시 씁니다(재수정 1차, 독립
    검증 V11UI-06: [사이에 낀 물체 n개 고르기] 단추는 뺀 물체를 빼고 세는데 알림 글은 분석 때 개수 그대로였음).
    item 은 화면 사본(screen_message 로 번호를 모두 적은 것). 뺀 근거가 없으면 item 그대로, 있으면 새 dict 를 돌려줍니다.
    - 일부를 뺐으면: banner 와 셋째 문장을 남은 수·번호로 쓰고 '뺀 물체 n개(번호 …)는 세지 않았습니다.'를 붙입니다.
    - 모두 뺐으면: banner 를 비우고 level 'info'(라벨 '알림'), 셋째 문장은 '… 모두 뺐습니다.', 권고는 [되살리기].
    details 의 'evidence_labels' 는 그대로(분석 때 근거) 두고 'excluded_labels'(뺀 근거 번호)를 더합니다. 엔진 글(분석 기록·
    QA 그림 주의 줄)은 바꾸지 않습니다."""
    if item.get("code") != "background_midtone_category" or not excluded:
        return item
    details = item.get("details") if isinstance(item.get("details"), dict) else {}
    evidence = details.get("evidence_labels")
    message = item.get("message")
    if not isinstance(evidence, list) or not evidence or not isinstance(message, str):
        return item
    gone = [k for k in evidence if k in excluded]
    if not gone:
        return item
    left = [k for k in evidence if k not in excluded]

    def full(labels):
        return ", ".join(str(k) for k in labels)
    third = MIDTONE_ENGINE_THIRD % (len(evidence), full(evidence))
    if third not in message:
        return item
    out = dict(item)
    out["details"] = dict(copy.deepcopy(details), excluded_labels=gone)
    if left:
        new_third = "%s %s" % (MIDTONE_ENGINE_THIRD % (len(left), full(left)), MIDTONE_SOME_EXCLUDED % (len(gone), full(gone)))
        out.update(message=message.replace(third, new_third, 1), banner=MIDTONE_ENGINE_BANNER % len(left))
    else:
        out.update(message=message.replace(third, MIDTONE_ALL_EXCLUDED % (len(gone), full(gone)), 1), banner="",
                   level="info", advice=MARK_ALL_EXCLUDED_ADVICE)
    out["kind"] = notice_kind(out)
    return out


HOLES_ABSORBED_TEXT = "구멍 안 물체 %d개를 바깥 물체에 넣었습니다."
HOLES_RELEASED_TEXT = "테두리 물체의 구멍 안에 있던 물체 %d개는 따로 셌습니다."
NO_SCALE_MESSAGE = "축척이 없어 길이·면적을 px 단위로 냅니다."
NO_SCALE_ADVICE = "mm 단위로 내려면 사진의 dpi를 입력하거나 자로 축척을 정해 주십시오."
DEFAULT_DPI_VALUES = (72, 96)
# 쓸 수 있는 축척 범위(검증 R-04): dpi 1~100000, 곧 1 px = 0.000254~25.4 mm. 이 밖의 값은 계산이 넘치거나
# (예: dpi 1e-152 이면 면적 합이 넘침) 뜻이 없으므로 상태를 바꾸기 전에 막습니다. 두 점 축척도 결과 mm/px 로 봅니다.
DPI_MIN = 1
DPI_MAX = 100000
MM_PER_PX_MIN = engine.MM_PER_INCH / DPI_MAX
MM_PER_PX_MAX = engine.MM_PER_INCH / DPI_MIN
_DPI_RANGE_WORDS = "%d~%d" % (DPI_MIN, DPI_MAX)
_OTHER_SCALE_ADVICE = "스캔한 dpi를 넣거나 자로 축척을 정해 주십시오."
# 범위 밖일 때의 글: 축척을 정한 길(build_scale 의 'from') → (무엇이 안 됐는지, 할 일). 코드는 모두 'bad_scale' 입니다.
SCALE_RANGE_TEXT = {
    "input": ("dpi가 쓸 수 있는 범위 밖입니다.", "%s 사이의 dpi를 넣어 주십시오." % _DPI_RANGE_WORDS),
    "file": ("파일에 적힌 dpi가 쓸 수 있는 범위 밖입니다.", _OTHER_SCALE_ADVICE),
    "exif": ("EXIF에 적힌 dpi가 쓸 수 있는 범위 밖입니다.", _OTHER_SCALE_ADVICE),
    "points": ("두 점으로 정한 축척이 쓸 수 있는 범위 밖입니다.", "두 점의 자리와 실제 길이(mm)를 다시 확인해 주십시오."),
}
# 용지 축척(Phase 9 갈래 S)에서 용지 한 변으로 받는 값(mm)과 범위 밖일 때의 글(코드는 'bad_scale').
# 'paper': 용지 한 변이 범위 밖이거나 수가 아님, 'paper_px': 용지·사진 크기로 센 mm/px 가 범위(MM_PER_PX_MIN~MAX) 밖.
# SCALE_RANGE_TEXT 와 따로 둡니다(그 dict 의 키는 축척을 정한 길이고 기존 시험이 그 목록을 고정합니다).
PAPER_MM_MIN = 10
PAPER_MM_MAX = 2000
PAPER_RANGE_TEXT = {
    "paper": ("용지 크기가 쓸 수 있는 범위 밖입니다.",
              "가로·세로에 %d~%d mm 사이의 값을 넣어 주십시오." % (PAPER_MM_MIN, PAPER_MM_MAX)),
    "paper_px": ("용지 크기와 사진 크기로 센 축척이 쓸 수 있는 범위 밖입니다.",
                 "용지 전체를 스캔한 사진이 아니면 스캔한 dpi를 넣거나 자로 축척을 정해 주십시오."),
}

# 용지 축척(Phase 9 갈래 S, 사용자 결정 DECISIONS D21): mm/px = 용지 짧은 변 mm ÷ 사진 짧은 변 px(정사각 화소 가정).
# 사진을 열 때 긴 변/짧은 변 비가 A4(297/210)와 PAPER_RATIO_TOLERANCE 안이면 A4 를 가정해 처음 축척으로 씁니다
# (그다음 파일 dpi, 그다음 축척 없음). A4·B5 등 ISO 용지는 비가 같으므로(√2) 출처 글에 '가정'을 늘 적습니다.
PAPER_A4_MM = (210.0, 297.0)
PAPER_RATIO_TOLERANCE = 0.01        # |비_사진 / 비_용지 − 1| ≤ 1 % 이면 비가 같은 것으로 봅니다
PAPER_DPI_TOLERANCE = 0.01          # 용지 mm/px 와 파일 dpi 의 mm/px 가 이만큼(상대) 넘게 다르면 '주의'
PAPER_A4_SOURCE = "A4 용지 가정(%s × %s mm)"
PAPER_SOURCE = "용지 가정(%s × %s mm)"
PAPER_DPI_MATCH = "파일 dpi와 맞음"
PAPER_FROM_FOLDER = "'%s'에서 가져옴"
PAPER_DPI_TEXT = "용지 가정 축척은 %s mm/px이고 파일의 dpi(%s)로는 %s mm/px입니다."
PAPER_DPI_ADVICE = "파일의 dpi가 맞으면 [파일 값 쓰기]를 눌러 주십시오."
PAPER_DPI_DEFAULT_ADVICE = "72·96 dpi는 흔한 기본값이라 스캔한 dpi와 같을 때만 [파일 값 쓰기]를 눌러 주십시오."
PAPER_RATIO_TEXT = "사진의 긴 변/짧은 변 비(%s)가 용지(%s × %s mm)의 비(%s)와 1 %% 넘게 다릅니다."
PAPER_RATIO_ADVICE = "용지 전체를 스캔한 사진이 아니면 스캔한 dpi를 넣거나 자로 축척을 정해 주십시오."
# 재수정 V1-01(독립 검증): 파일 dpi 가 없고 EXIF dpi 만 있는 사진의 용지 축척은 EXIF dpi 와도 같은 1 % 규칙으로 견줍니다.
# 1 % 안이면 출처 글에 'EXIF dpi와 맞음'을 덧붙이고, 넘게 다르면 '알림'(paper_exif_dpi)으로 두 값을 보입니다. EXIF dpi 는
# 이 앱에서 '참고 값'이라(자동으로 쓰지 않고 'EXIF 후보'로만 보임) 바탕의 EXIF 알림(exif_dpi)과 같은 '알림'으로 둡니다.
# 분석 조건의 '축척 주의'와 명령줄의 '주의' 줄(paper_warnings)에는 넣지 않고, 명령줄에는 '알림' 줄로 적습니다.
PAPER_EXIF_MATCH = "EXIF dpi와 맞음"
PAPER_EXIF_DPI_TEXT = "용지 가정 축척은 %s mm/px이고 EXIF에 적힌 dpi(%s)로는 %s mm/px입니다."
PAPER_EXIF_DPI_ADVICE = "EXIF의 dpi가 맞으면 'EXIF 후보' 옆 [이 값 쓰기]를 눌러 주십시오."
PAPER_EXIF_DPI_DEFAULT_ADVICE = ("72·96 dpi는 흔한 기본값이라 스캔한 dpi와 같을 때만 'EXIF 후보' 옆 [이 값 쓰기]를 "
                                 "눌러 주십시오.")
# 두 '주의'에는 짧은 글(banner)을 두지 않습니다. 그래야 화면(app.js warningNode)이 글(두 mm/px 값, 두 비)과 할 일을 접지 않고
# 함께 보입니다(설계 3 '두 값을 보이고 [파일 값 쓰기] 안내'). 글과 할 일은 합쳐 두 문장입니다.
# 파일에 적힌 dpi 가 범위 밖이라 쓰지 않았을 때의 '주의'(열 때. 축척 없음으로 둡니다)
FILE_DPI_RANGE_TEXT = "파일에 적힌 dpi(%s)가 쓸 수 있는 범위(" + _DPI_RANGE_WORDS + ") 밖이라 쓰지 않았습니다."
FILE_DPI_RANGE_BANNER = "파일의 dpi가 쓸 수 있는 범위 밖입니다"
# EXIF 후보 '알림'(검증 V4-06: 조사가 숫자 읽기에 따라 바뀌지 않게 '…은 N입니다' 꼴)
EXIF_DPI_TEXT = "EXIF에 적힌 dpi는 %g입니다."
EXIF_DPI_ADVICE = "스캔한 dpi와 같을 때만 이 값을 써 주십시오."
EXIF_DPI_DEFAULT_ADVICE = "72·96 dpi는 흔한 기본값이라 스캔한 dpi와 같은지 확인해 주십시오."
# 카메라 사진의 EXIF dpi(Phase 9b F1, GrainShape 대조 보고서 9장 F1). EXIF 에 카메라 제조사·모델과 촬영 정보가 있으면
# (file_info['exif_camera'], plantimg.io.read_exif_camera) 그 EXIF dpi 는 카메라가 적은 값이라 실제 크기와 관계없습니다.
# (가) 축척이 없을 때의 EXIF 후보 '알림'(exif_dpi)은 같은 code 로 글과 할 일만 카메라 글로 바꿉니다.
# (다) 그 EXIF dpi 를 축척으로 쓴 동안은 '주의'(exif_dpi_camera, 짧은 글 있음: 화면과 QA 그림)를 남깁니다. 72·96 dpi 의
#      '주의'(dpi_default)는 이 주의가 대신합니다(한 까닭에 주의 하나).
# 카메라의 EXIF dpi 는 용지 축척과 견주지 않습니다(paper_exif_dpi 알림·'EXIF dpi와 맞음' 없음. _exif_dpi_mm).
# 스캐너 사진(카메라가 아닌 EXIF)의 글과 규칙은 예전 그대로입니다.
EXIF_CAMERA_TEXT = "카메라가 적은 dpi는 실제 크기와 관계없습니다."
# (가) 알림의 글은 한 문장입니다(Phase 9b 합치기). 화면은 짧은 글 없는 글이 할 일까지 세 문장 이상이면 첫 문장만 보이므로
# (Phase 8 P8-12, app.js warningNode) 'EXIF에 적힌 dpi는 N입니다.' 와 카메라 문장을 두 문장으로 두면 카메라 문장과 할 일이
# [자세히] 안에 숨습니다. 한 문장으로 합쳐 할 일과 함께 바로 보이게 합니다.
EXIF_CAMERA_CANDIDATE_TEXT = "EXIF에 적힌 dpi(%g)는 카메라가 적은 값이라 실제 크기와 관계없습니다."
EXIF_CAMERA_ADVICE = "사진 속 자나 크기를 아는 기준물로 [자로 정하기]를 해 주십시오."
EXIF_CAMERA_USED_TEXT = "EXIF에 적힌 dpi(%s)로 축척을 정했습니다."
EXIF_CAMERA_USED_BANNER = "카메라가 적은 dpi를 축척으로 썼습니다"
DPI_DEFAULT_TEXT = "파일의 dpi가 %d입니다."
DPI_DEFAULT_ADVICE = "스캔한 dpi가 맞는지 확인해 주십시오."
# 읽기 알림(화면용 짧은 글). 엔진(plantimg.io)의 글은 details['engine_text'] 와 분석 조건에만 남깁니다(검증 V4-06).
READ_NOTE_TEXTS = (
    ("16비트 값을", "16비트 사진을 8비트로 줄여 읽었습니다."),
    ("알파(투명도) 채널을 버리고", "투명도 정보를 버리고 저장된 색을 그대로 읽었습니다."),
)
READ_NOTE_OTHER = "읽으면서 값이 달라지는 변환을 했습니다."



class _RowsMemo:
    """라벨 줄 읽기 함수(labels_rows)를 감싸 마지막에 푼 줄 범위를 기억합니다. 그 안의 줄을 다시 달라고 하면 다시 풀지
    않고 잘라 줍니다(압축이 한 흐름이라 사진 아래쪽 줄일수록 풀기가 오래 걸리므로, 검증 F5). 돌려주는 배열은 바꾸지
    마십시오(같은 배열을 나눠 씀)."""

    def __init__(self, read):
        self._read = read
        self._lo = self._hi = None
        self._rows = None

    def __call__(self, r0, r1):
        r0, r1 = int(r0), int(r1)
        if self._rows is None or r0 < self._lo or r1 > self._hi:
            self._lo, self._hi = r0, r1
            self._rows = self._read(r0, r1)
        return self._rows[r0 - self._lo:r1 - self._lo]


class SessionError(Exception):
    """요청을 받을 수 없을 때 냅니다. 서버는 status(HTTP 상태)와 {'error': as_dict()} 로 답합니다.

    code, message, advice : 화면에 보일 글(무엇이 안 됐는지 + 할 일)
    status : HTTP 상태 번호(400 잘못된 요청, 404 없음, 409 판 번호·분석 중 등)
    extra  : 응답 맨 위에 더할 dict(예: {'state': 최신 사진 정보}, {'skipped': [...]})
    """

    def __init__(self, code, message, advice, status=400, extra=None, detail=""):
        super().__init__("%s %s" % (message, advice))
        self.code = code
        self.message = message
        self.advice = advice
        self.status = int(status)
        self.extra = dict(extra or {})
        self.detail = detail

    def as_dict(self):
        out = {"code": self.code, "message": self.message, "advice": self.advice}
        if self.detail:
            out["detail"] = self.detail
        return out


def _err(code, status=400, args=None, extra=None, detail=""):
    message, advice = TEXT[code]
    if args is not None:
        message = message % args
    return SessionError(code, message, advice, status=status, extra=extra, detail=detail)


# ---------------------------------------------------------------------------
# 레시피·표본색(Phase 5, DESIGN_P5 2장)
# ---------------------------------------------------------------------------

GROUP_BUILTIN = "기본"            # /api/state recipes[].group: 프로그램에 든 레시피
GROUP_MINE = "내 레시피"          # '내 레시피' 폴더에서 읽은 레시피
USER_RECIPE_PREFIX = "user:"      # 내 레시피 id 의 앞(파일 이름 앞에 붙임)
SESSION_RECIPE_ID = "session"     # id 가 없는 생성자 레시피의 목록 id
SAMPLES_METHOD = "samples"        # 표본색 레시피 사진 설정의 method
SAMPLE_ACTIONS = ("add_point", "remove_point", "add_category", "rename_category", "remove_category", "use_current")
HISTORY_TEXT_SAMPLES = "표본색 바꾸기"   # 기록 kind 'samples'(DESIGN_P5 2.7)
HISTORY_TEXT_RECIPE = "레시피 바꾸기"    # 기록 kind 'recipe'
MY_RECIPE_NOTE = "plantimg 화면의 [레시피로 저장]으로 만든 레시피입니다."


def _is_samples_recipe(recipe):
    return bool(recipe) and (recipe.get("segmentation") or {}).get("kind") == "samples"


def _samples_from_categories(categories):
    """레시피 파일의 categories → 사진 설정 samples 꼴(2.2). 점의 image_id 는 None 입니다(파일에 없음)."""
    out = []
    for c in categories:
        points = []
        for p in c.get("points") or []:
            points.append({"rgb": [int(v) for v in p["rgb"]], "x": int(p["x"]), "y": int(p["y"]),
                           "image": p.get("image", ""), "image_id": None})
        out.append({"name": c["name"], "background": bool(c["background"]), "points": points})
    return out


# 화면 결과의 색 열(DESIGN_P5 4.3): field → (화면 이름, 단위, 자릿수)
_COLOR_SCREEN = {"R": ("평균 R", "", 1), "G": ("평균 G", "", 1), "B": ("평균 B", "", 1),
                 "L": ("평균 L*", "", 2), "a": ("평균 a*", "", 2), "b": ("평균 b*", "", 2)}


def _color_column(c):
    """엔진(export) 색 열 정의 → 화면 열 dict(BASE_COLUMN_KEYS + source·category·field)."""
    field = c["field"]
    if field == "px":
        name, unit, digits = "%s 픽셀" % c["category"], "px", 0
    elif field == "pct":
        name, unit, digits = "%s 비율" % c["category"], "%", 2
    elif field == "bg_px":
        name, unit, digits = "배경으로 분류", "px", 0
    else:
        name, unit, digits = _COLOR_SCREEN[field]
    return {"key": c["id"], "name": name, "unit": unit, "imagej": None, "digits": digits, "group": None, "role": None,
            "kind": c["kind"], "file_name": c["name"], "engine_key": None, "ratio_of": None,
            "source": "color", "category": c["category"], "field": field}


def _color_row(info, label):
    """_color_info 의 값과 물체 번호 → {'ratio', 'color'} 또는 None(색 열이 없는 결과)."""
    if info is None or (info[2] is None and info[3] is None):
        return None
    ratios, colors = info[2], info[3]
    return {"ratio": ratios.get(label) if ratios is not None else None,
            "color": colors.get(label) if colors is not None else None}


def _color_cell(col, color_row):
    """화면 색 열 값(엔진 값 그대로, plantimg.export 와 같은 규칙). 없으면 None."""
    if color_row is None:
        return None
    field = col["field"]
    if field in ("px", "pct", "bg_px"):
        ratio = color_row.get("ratio")
        if ratio is None:
            return None
        if field == "bg_px":
            return int(ratio["excluded_px"])
        table = ratio.get("counts") if field == "px" else ratio.get("ratios_pct")
        v = (table or {}).get(col["category"])
        if v is None:
            return None
        return int(v) if field == "px" else _finite(v)
    colors = color_row.get("color")
    return _finite(colors.get(field)) if colors is not None else None


def _finite_number(v):
    """JSON 수(불리언 아님)이고 유한한지."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _samples_missing(samples):
    """표본(점)이 하나도 없는 범주 이름(범주 순서)."""
    return [c["name"] for c in samples if not c.get("points")]


def _no_category(samples):
    """배경이 아닌 범주가 하나도 없는지(BRIEF P5-3 분석 조건 '배경이 아닌 범주 1개 이상', 재수정 V5N-01)."""
    return not any(not c.get("background") for c in samples)


# ---------------------------------------------------------------------------
# 부분 영역(Phase 6 설계 3장·4장)
# ---------------------------------------------------------------------------

REGION_ACTIONS = ("add", "remove", "clear_objects", "clear_orphans", "clear_all", "set_source")
# 기록 kind 'part_source' 의 글(바뀐 뒤 값, 설계 3.6)
PART_SOURCE_TEXT = {"color": "배 재는 법: 색으로", "draw": "배 재는 법: 직접 그리기"}
PARTS_PROGRESS_TEXT = "부분 영역을 재고 있습니다"
REGION_ORPHANS_TEXT = "주인 없는 영역 지우기(%d개)"
REGION_ALL_TEXT = "영역 모두 지우기(%d개)"
# 화면에 늘 보이는 부분 영역 열(설계 5.2). 나머지는 '고른 물체' 칸에서 봅니다(화면 몫)
_PART_SCREEN = {
    "part:embryo_area": ("배면적", None), "part:embryo_pct": ("배면적비", 2),
    "part:embryo_rest_pct": ("배/배유 면적비", 2), "part:embryo_feret": ("배 길이(Feret)", 3),
    "part:embryo_minferet": ("배 폭(MinFeret)", 3), "part:outer_area": ("바깥 면적", None),
    "part:lumen_area": ("강 면적", None), "part:lumen_pct": ("강면적비", 2), "part:wall_area": ("벽 면적", None),
    "part:wall_thickness": ("등가 벽 두께", 3), "part:other_holes_area": ("그 밖 구멍", None),
}


def _parts_of(recipe):
    """레시피의 parts dict(없으면 None)."""
    if not recipe:
        return None
    p = recipe.get("parts")
    return p if isinstance(p, dict) else None


def _fixed_part_categories(parts):
    """배 레시피에서 색 범주 열을 내지 않고 이름 바꾸기·지우기를 막는 범주 이름 목록(배 레시피가 아니면 []).

    parts.category('배')와 parts.rest_category('배유', 있으면)입니다. 두 범주의 색 범주 열은 배면적·배면적비·
    배_배유_면적비 열과 겹치고, 직접 그리기에서는 그린 배를 모르는 색 분류 값이라 '배유 비율 100 %' 처럼 헷갈리게
    나옵니다(2026-12-20 주 작업자 고침 R1). 사용자가 더한 범주는 들지 않습니다."""
    if parts is None or parts.get("kind") != "embryo":
        return []
    out = [parts.get("category")]
    rest = parts.get("rest_category")
    if rest and rest not in out:
        out.append(rest)
    return out


def _part_kind(recipe):
    p = _parts_of(recipe)
    return p.get("kind") if p is not None else None


def _part_column(c, unit):
    """엔진(export) 부분 영역 열 정의 → 화면 열 dict(BASE_COLUMN_KEYS + source·part·field, 설계 5.2)."""
    name, digits = _PART_SCREEN[c["id"]]
    if digits is None:                      # 넓이: mm 3 자리, px 0 자리
        digits = 0 if unit == "px" else 3
    return {"key": c["id"], "name": name, "unit": c["unit"] or "", "imagej": None, "digits": digits, "group": None,
            "role": None, "kind": c["kind"], "file_name": c["name"], "engine_key": None, "ratio_of": None,
            "source": "part", "part": c["part"], "field": c["field"]}


def _json_keys(value):
    """경고 details 의 번호 키를 글자로(JSON 으로 보낼 때 번호 키는 글자, 설계 2.8)."""
    if isinstance(value, dict):
        return {str(k): _json_keys(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_keys(v) for v in value]
    return value


def _part_notice(w):
    """parts 경고 dict → 화면 경고(기존 warnings 와 같은 꼴 + kind)."""
    item = {k: copy.deepcopy(w.get(k)) for k in ("code", "level", "banner", "message", "advice")}
    item["details"] = _json_keys(w.get("details") or {})
    item["kind"] = notice_kind(item)
    return item


def _region_view(region, owner=None):
    """영역 dict → 화면·파일로 보내는 꼴(설계 3.2). owner 는 parts_cache['owners'] 의 값(없으면 None·0)."""
    return {"id": region["id"], "points": region["points"].tolist(),
            "object": owner.get("object") if owner else None,
            "overlap_px": int(owner.get("overlap_px", 0)) if owner else 0,
            "drawn_at": region["drawn_at"]}


def _without_samples(settings):
    """설정 dict 에서 'samples' 만 뺀 얕은 사본(모두 분석의 사진마다 표본 찍기 판정, Phase 11 P11-G)."""
    return {k: v for k, v in settings.items() if k != "samples"}


def template_suggest_threshold(samples):
    """모두 분석 틀 대조(engine.suggest_template_check)의 틀 임계값 T': 틀 표본 가운데 [표본 자동 찍기]로 찍은 점('origin'
    '자동 제안')에 남은 'threshold'(그 틀 사진의 규칙 임계값). 자동 점이 없거나 값이 하나로 모이지 않으면 None 입니다
    (재수정 2차, 독립 재확인 R11-1-N1·V11c-P11V-04). 손으로 더 찍은 점은 보지 않습니다. None 이면 일괄 작업이 틀 사진에서
    규칙을 돌려 T' 를 셉니다(Session._batch_template_suggestion, 재수정 3차 R11-2-N2). 그것도 못 얻으면 대조는 T' 를 0 으로
    봅니다(더 엄격한 쪽)."""
    values = set()
    for c in samples or ():
        for p in (c.get("points") or ()) if isinstance(c, dict) else ():
            if isinstance(p, dict) and p.get("origin") == engine.SAMPLE_ORIGIN_SUGGESTED:
                t = p.get("threshold")
                if isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(t) or t <= 0:
                    return None
                values.add(float(t))
    return values.pop() if len(values) == 1 else None


def _settings_for_file(settings):
    """영역 파일·내보내기에 남기는 설정 사본: samples[].points[] 의 image_id 를 뺍니다(설계 4.4, C-18)."""
    out = copy.deepcopy(settings)
    if isinstance(out, dict) and isinstance(out.get("samples"), list):
        for c in out["samples"]:
            c["points"] = [{k: v for k, v in p.items() if k != "image_id"} for p in c.get("points") or []]
    return out


def notice_kind(warning):
    """경고 하나를 화면의 '주의'·'알림'으로 나눕니다(계획 2.5, 결정 V-D1-01).

    banner 가 있으면 '주의'. banner 가 비고 level 이 'info' 이면 '알림'. level 만으로 고르지 않습니다
    (축척 없음은 level 'info' 이지만 banner 가 있어 '주의'입니다). 그 밖(banner 가 빈 'warning')은 '주의'로 둡니다.
    """
    banner = warning.get("banner")
    if isinstance(banner, str) and banner.strip():
        return "주의"
    if warning.get("level") == "info":
        return "알림"
    return "주의"


def _notice(code, level, message, advice="", banner="", details=None):
    w = {"code": code, "level": level, "banner": banner, "message": message, "advice": advice,
         "details": dict(details or {})}
    w["kind"] = notice_kind(w)
    return w


def _finite(value):
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _now_text():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _label_text(labels, verb):
    labels = sorted(int(k) for k in labels)
    if len(labels) == 1:
        return "%d번 %s" % (labels[0], verb)
    if len(labels) <= 3:
        return "%s번 %s" % ("·".join(str(k) for k in labels), verb)
    return "물체 %d개 %s" % (len(labels), verb)


# ---------------------------------------------------------------------------
# 축척
# ---------------------------------------------------------------------------

def _file_info(res, size_px=None, exif_camera=None):
    """read_resolution 의 dict → 축척에 함께 적는 '파일에 적힌 값'. size_px 는 파일 머리에서 읽은 사진 크기
    [가로, 세로](px, 용지 축척에 씀. Phase 9 갈래 S) 또는 None(읽지 못함). exif_camera 는 EXIF 에 적힌 카메라
    '제조사 모델' 글(plantimg.io.read_exif_camera, Phase 9b F1) 또는 None(카메라 사진이 아님). 'exif_camera' 키는 카메라
    사진일 때만 둡니다(키가 없으면 카메라가 아님. 카메라가 아닌 사진의 파일 정보·분석 조건 기록을 Phase 9b 전과 같게 둡니다)."""
    if res is None:
        return None
    info = {k: copy.deepcopy(res.get(k)) for k in ("dpi", "format", "source", "raw", "raw_unit", "note", "exif_dpi")}
    info["size_px"] = [int(size_px[0]), int(size_px[1])] if size_px is not None else None
    if exif_camera:
        info["exif_camera"] = str(exif_camera)
    return info


def _exif_camera_of(file_info):
    """file_info 의 카메라 글(EXIF 에 제조사·모델과 촬영 정보가 있는 사진, Phase 9b F1) 또는 None. 이 키가 없는 예전
    기록(되살린 상태 등)은 카메라가 아닌 것으로 봅니다."""
    camera = (file_info or {}).get("exif_camera")
    return camera if isinstance(camera, str) and camera.strip() else None


def _base_scale(file_info):
    raw = file_info.get("raw") if file_info else None
    raw_unit = file_info.get("raw_unit") if file_info else None
    return {"method": "none", "from": "none", "mm_per_px": None, "dpi": None, "source": "없음",
            "raw": list(raw) if isinstance(raw, (list, tuple)) else raw, "raw_unit": raw_unit,
            "points": None, "real_length_mm": None, "paper_mm": None, "size_px": None, "unit": "px",
            "file": file_info}


# -- 용지 축척(Phase 9 갈래 S) ----------------------------------------------------------

def _size_px_of(file_info):
    """file_info 에 적힌 사진 크기 [가로, 세로](양의 정수 둘) 또는 None."""
    size = (file_info or {}).get("size_px")
    if not isinstance(size, (list, tuple)) or len(size) != 2:
        return None
    try:
        w, h = int(size[0]), int(size[1])
    except (TypeError, ValueError):
        return None
    return [w, h] if w > 0 and h > 0 else None


def _long_short_ratio(a, b):
    return max(float(a), float(b)) / min(float(a), float(b))


def _ratio_gap(size_px, paper_mm):
    """|비_사진 / 비_용지 − 1|(비는 긴 변/짧은 변)."""
    return abs(_long_short_ratio(*size_px) / _long_short_ratio(*paper_mm) - 1.0)


def _paper_mm_per_px(paper_mm, size_px):
    """mm/px = 용지 짧은 변 mm ÷ 사진 짧은 변 px(가로·세로를 바꿔 넣어도 짧은 변끼리 맞춥니다)."""
    return min(float(paper_mm[0]), float(paper_mm[1])) / min(int(size_px[0]), int(size_px[1]))


def _mm_words(v):
    """용지 크기 글: 210.0 → '210', 182.5 → '182.5'."""
    return "%g" % float(v)


def _paper_words(paper_mm):
    """출처 글의 용지 부분. 두 변이 A4(210·297, 어느 방향이든)이면 'A4 용지 가정(…)', 아니면 '용지 가정(…)'."""
    w, h = (float(v) for v in paper_mm)
    template = PAPER_A4_SOURCE if sorted((w, h)) == sorted(PAPER_A4_MM) else PAPER_SOURCE
    return template % (_mm_words(w), _mm_words(h))


def _file_dpi_mm(file_info):
    """파일에 적힌 dpi 를 쓸 수 있으면(가로·세로 같고 범위 안) (dpi, mm/px), 아니면 None."""
    dpi = (file_info or {}).get("dpi")
    if dpi is None:
        return None
    try:
        mm = engine.mm_per_px_from_dpi(list(dpi) if isinstance(dpi, (list, tuple)) else dpi)
    except engine.ScaleError:
        return None
    if not _mm_in_range(mm):
        return None
    return float(dpi[0] if isinstance(dpi, (list, tuple)) else dpi), mm


def _exif_dpi_mm(file_info):
    """파일 dpi 가 없고(바탕의 EXIF 알림과 같은 조건) EXIF 에 적힌 dpi 를 쓸 수 있으면(가로·세로 같고 범위 안)
    (dpi, mm/px), 아니면 None(재수정 V1-01). 카메라 사진(Phase 9b F1)의 EXIF dpi 는 실제 크기와 관계없으므로 None 입니다
    (용지 축척과 견주지 않음: 'EXIF dpi와 맞음'도 paper_exif_dpi 알림도 없음)."""
    info = file_info or {}
    if info.get("dpi") is not None or _exif_camera_of(info) is not None:
        return None
    return _file_dpi_mm({"dpi": info.get("exif_dpi")})


def _paper_scale(file_info, paper_mm, origin, size_px=None, applied_from=None):
    """용지 축척 dict. 사진 크기는 size_px(주면) 또는 file_info['size_px'] 입니다. 크기를 모르거나 mm/px 가 쓸 수 있는
    범위 밖이면 None 입니다(부르는 쪽이 오류 글을 냅니다).

    origin: 'auto'(열 때 비가 A4 와 맞아 가정함), 'input'(사용자가 넣음), 'folder'(같은 폴더에서 가져옴; applied_from 은
    그 사진 이름). 출처 글은 'A4 용지 가정(210 × 297 mm)'처럼 '가정'을 늘 적고, 파일 dpi 와 1 % 안이면 '파일 dpi와 맞음'을,
    파일 dpi 가 없고 EXIF dpi 와 1 % 안이면 'EXIF dpi와 맞음'(재수정 V1-01)을 덧붙입니다. 계산은 _paper_mm_per_px 한 줄뿐이고 결과 수치 계산식은 그대로입니다(축척 출처가 하나 늘 뿐)."""
    size = _size_px_of({"size_px": size_px}) if size_px is not None else _size_px_of(file_info)
    if size is None:
        return None
    paper = [float(paper_mm[0]), float(paper_mm[1])]
    mm = _paper_mm_per_px(paper, size)
    if not _mm_in_range(mm):
        return None
    words = [_paper_words(paper)]
    if origin == "folder" and applied_from:
        words.append(PAPER_FROM_FOLDER % applied_from)
    filed = _file_dpi_mm(file_info)
    if filed is not None and abs(mm / filed[1] - 1.0) <= PAPER_DPI_TOLERANCE:
        words.append(PAPER_DPI_MATCH)
    exifed = _exif_dpi_mm(file_info)
    if exifed is not None and abs(mm / exifed[1] - 1.0) <= PAPER_DPI_TOLERANCE:
        words.append(PAPER_EXIF_MATCH)              # 재수정 V1-01: EXIF dpi 와 1 % 안
    scale = _base_scale(file_info)
    scale.update({"method": "paper", "from": origin, "mm_per_px": mm, "dpi": engine.MM_PER_INCH / mm,
                  "source": " · ".join(words), "paper_mm": paper, "size_px": size, "unit": "mm"})
    if origin == "folder" and applied_from:
        scale["applied_from"] = applied_from
    return scale


def _auto_paper_scale(file_info):
    """처음 축척 (가): 사진 크기를 알고 긴 변/짧은 변 비가 A4 와 PAPER_RATIO_TOLERANCE(1 %) 안이면 A4 가정 축척,
    아니면 None. 카메라 4:3·3:2 사진에는 쓰지 않습니다."""
    size = _size_px_of(file_info)
    if size is None or _ratio_gap(size, PAPER_A4_MM) > PAPER_RATIO_TOLERANCE:
        return None
    return _paper_scale(file_info, PAPER_A4_MM, "auto")


def initial_scale(file_info, auto_paper=True):
    """사진을 열 때의 처음 축척(계획 7장, Phase 9 갈래 S 설계 2).

    (가) auto_paper 이고 사진 크기(파일 머리에서 읽은 file_info['size_px'])의 긴 변/짧은 변 비가 A4(297/210)와
         1 % 안이면 'A4 용지 가정' 축척(mm/px = 210 ÷ 짧은 변 px). 크기를 못 읽었으면 건너뜁니다.
    (나) 아니면 파일에 적힌 해상도(파일 dpi 를 그대로 쓰고 화면에 보임).
    (다) 둘 다 없으면 축척 없음(px).
    dpi 가 가로·세로가 다르면 (나)를 쓰지 않습니다(평균 내지 않음). dpi 가 쓸 수 있는 범위(DPI_MIN~DPI_MAX) 밖이어도
    쓰지 않고, scale_warnings 가 '주의'로 알립니다(화면에서 넣는 값과 같은 범위. 검증 R-04).
    auto_paper=False 는 명령줄 '--paper off'(자동 용지 끔)입니다.
    """
    if auto_paper:
        paper = _auto_paper_scale(file_info)
        if paper is not None:
            return paper
    scale = _base_scale(file_info)
    if not file_info or file_info.get("dpi") is None:
        return scale
    try:
        mm = engine.mm_per_px_from_dpi(file_info["dpi"])
    except engine.ScaleError:
        return scale
    if not _mm_in_range(mm):
        return scale
    dpi = file_info["dpi"]
    scale.update({"method": "dpi", "from": "file", "mm_per_px": mm,
                  "dpi": float(dpi[0]) if isinstance(dpi, (list, tuple)) else float(dpi),
                  "source": "파일(%s)" % (file_info.get("source") or "해상도"), "unit": "mm"})
    return scale


def _fmt_mm(mm):
    """mm/px 글(유효숫자 4자리, 화면의 toPrecision(4) 와 같은 꼴): 0.0846667 → '0.08467'(300 dpi), 0.1 → '0.1000'."""
    return "%#.4g" % float(mm)


def _fmt_dpi(dpi):
    """dpi 글: 소수 4자리까지, 끝의 0 은 뺌(화면의 '파일에 적힌 값'과 같은 꼴). 300.0 → '300'."""
    text = "%.4f" % float(dpi)
    return text.rstrip("0").rstrip(".")


def paper_warnings(scale):
    """용지 축척의 '주의'(Phase 9 갈래 S 설계 3). 용지 축척이 아니면 빈 목록.

    paper_dpi   파일에 쓸 수 있는 dpi 가 있고 두 mm/px 가 PAPER_DPI_TOLERANCE(1 %) 넘게 다름. 두 값을 함께 보이고
                [파일 값 쓰기]를 안내합니다(어느 쪽인지 사용자가 고름).
    paper_ratio 사진의 긴 변/짧은 변 비가 용지와 PAPER_RATIO_TOLERANCE(1 %) 넘게 다름(사용자가 넣은 용지·같은 폴더에서
                가져온 용지. 자동 A4 는 비가 맞을 때만 쓰므로 뜨지 않습니다).
    """
    if scale.get("method") != "paper" or scale.get("mm_per_px") is None:
        return []
    out = []
    mm = float(scale["mm_per_px"])
    filed = _file_dpi_mm(scale.get("file"))
    if filed is not None and abs(mm / filed[1] - 1.0) > PAPER_DPI_TOLERANCE:
        dpi, file_mm = filed
        out.append(_notice("paper_dpi", "warning", PAPER_DPI_TEXT % (_fmt_mm(mm), _fmt_dpi(dpi), _fmt_mm(file_mm)),
                           PAPER_DPI_DEFAULT_ADVICE if _is_default_dpi(dpi) else PAPER_DPI_ADVICE,
                           details={"paper_mm_per_px": mm, "file_dpi": dpi, "file_mm_per_px": file_mm,
                                    "difference": mm / file_mm - 1.0}))
    size, paper = scale.get("size_px"), scale.get("paper_mm")
    if size and paper and _ratio_gap(size, paper) > PAPER_RATIO_TOLERANCE:
        photo_ratio, paper_ratio = _long_short_ratio(*size), _long_short_ratio(*paper)
        out.append(_notice("paper_ratio", "warning",
                           PAPER_RATIO_TEXT % ("%.3f" % photo_ratio, _mm_words(paper[0]), _mm_words(paper[1]),
                                               "%.3f" % paper_ratio),
                           PAPER_RATIO_ADVICE,
                           details={"size_px": list(size), "paper_mm": list(paper), "photo_ratio": photo_ratio,
                                    "paper_ratio": paper_ratio}))
    return out


def paper_notices(scale):
    """용지 축척의 '알림'(재수정 V1-01). 용지 축척이 아니면 빈 목록.

    paper_exif_dpi 파일 dpi 는 없고 쓸 수 있는 EXIF dpi 가 있으며, 두 mm/px 가 PAPER_DPI_TOLERANCE(1 %) 넘게 다름. 두 값을
                   함께 보이고 'EXIF 후보' 옆 [이 값 쓰기]를 안내합니다(72·96 dpi 면 기본값 안내). paper_warnings 와 달리
                   분석 조건의 '축척 주의'에는 넣지 않습니다(EXIF 는 참고 값이고, 값 자체는 축척의 file.exif_dpi 에 남음).
    """
    if scale.get("method") != "paper" or scale.get("mm_per_px") is None:
        return []
    exifed = _exif_dpi_mm(scale.get("file"))
    if exifed is None:
        return []
    mm = float(scale["mm_per_px"])
    dpi, exif_mm = exifed
    if abs(mm / exif_mm - 1.0) <= PAPER_DPI_TOLERANCE:
        return []
    return [_notice("paper_exif_dpi", "info", PAPER_EXIF_DPI_TEXT % (_fmt_mm(mm), _fmt_dpi(dpi), _fmt_mm(exif_mm)),
                    PAPER_EXIF_DPI_DEFAULT_ADVICE if _is_default_dpi(dpi) else PAPER_EXIF_DPI_ADVICE,
                    details={"paper_mm_per_px": mm, "exif_dpi": dpi, "exif_mm_per_px": exif_mm,
                             "difference": mm / exif_mm - 1.0})]


def camera_warnings(scale):
    """카메라 사진의 EXIF dpi 를 축척으로 쓴 동안의 '주의'(Phase 9b F1 (다)). 그런 축척이 아니면 빈 목록.

    exif_dpi_camera 축척이 EXIF 후보(from 'exif')이고 파일 정보에 카메라(exif_camera)가 있음. 또는 그런 축척을 같은 폴더에
                    적용으로 옮겨 받음(from 'folder', 축척의 'exif_camera'). 짧은 글(banner)이 있어 화면과 QA 그림 주의 줄에
                    나옵니다. 분석 조건에는 용지 축척의 주의와 같이 code·message 를 남깁니다(_scale_record 의 'warnings',
                    분석 조건의 '축척 주의').
    """
    origin = scale.get("from")
    if origin == "exif":
        camera = _exif_camera_of(scale.get("file"))
    elif origin == "folder":
        # 같은 폴더에 적용으로 옮긴 축척: 옮긴 사진의 축척이 카메라 EXIF dpi 였으면 그 카메라를 'exif_camera' 에 적어 둡니다
        # (apply_scale_to_folder). 옮겨 받은 사진도 같은 dpi 를 쓰므로 같은 '주의'를 남깁니다.
        camera = _exif_camera_of({"exif_camera": scale.get("exif_camera")})
    else:
        camera = None
    if scale.get("mm_per_px") is None or camera is None:
        return []
    dpi = scale.get("dpi")
    return [_notice("exif_dpi_camera", "warning", EXIF_CAMERA_USED_TEXT % _fmt_dpi(dpi) + " " + EXIF_CAMERA_TEXT,
                    EXIF_CAMERA_ADVICE, banner=EXIF_CAMERA_USED_BANNER,
                    details={"dpi": dpi, "exif_camera": camera})]


def scale_warnings(scale):
    """지금 축척에 대한 '주의'·'알림' 목록(계획 7장). 용지 축척이면 paper_warnings 의 '주의'(Phase 9 갈래 S) 다음에
    paper_notices 의 '알림'(재수정 V1-01). 카메라 사진(Phase 9b F1)의 EXIF 후보 '알림'은 카메라 글이고, 그 EXIF dpi 를
    축척으로 쓴 동안은 camera_warnings 의 '주의'(72·96 dpi 의 dpi_default 대신)입니다."""
    out = []
    file_info = scale.get("file") or {}
    file_dpi = file_info.get("dpi")
    if scale.get("mm_per_px") is None:
        out.append(_notice("no_scale", "info", NO_SCALE_MESSAGE, NO_SCALE_ADVICE, banner=engine.NO_SCALE_BANNER))
        if isinstance(file_dpi, (list, tuple)):
            try:
                engine.mm_per_px_from_dpi(file_dpi)
            except engine.NonSquarePixelError:
                message, advice = TEXT["non_square"]
                out.append(_notice("non_square", "warning", message, advice, banner="가로와 세로 dpi가 다릅니다",
                                   details={"dpi": list(file_dpi)}))
            except engine.ScaleError:
                pass
        ranged = _file_dpi_out_of_range(file_dpi)
        if ranged is not None:
            # 유효숫자 10자리까지 적습니다('%g' 의 6자리로는 100000.0032 가 100000 으로 보여 범위 안처럼 읽힘)
            out.append(_notice("file_dpi_range", "warning", FILE_DPI_RANGE_TEXT % ("%.10g" % ranged),
                               _OTHER_SCALE_ADVICE, banner=FILE_DPI_RANGE_BANNER,
                               details={"dpi": copy.deepcopy(file_dpi), "min": DPI_MIN, "max": DPI_MAX}))
        exif = file_info.get("exif_dpi")
        if file_dpi is None and exif is not None:
            value = float(exif[0] if isinstance(exif, (list, tuple)) else exif)
            camera = _exif_camera_of(file_info)
            if camera is not None:
                # Phase 9b F1 (가): 카메라가 적은 EXIF dpi 는 실제 크기와 관계없습니다(72·96 기본값 안내도 이 글이 대신)
                out.append(_notice("exif_dpi", "info", EXIF_CAMERA_CANDIDATE_TEXT % value,
                                   EXIF_CAMERA_ADVICE, details={"exif_dpi": exif, "exif_camera": camera}))
            else:
                advice = EXIF_DPI_DEFAULT_ADVICE if _is_default_dpi(value) else EXIF_DPI_ADVICE
                out.append(_notice("exif_dpi", "info", EXIF_DPI_TEXT % value, advice, details={"exif_dpi": exif}))
    elif camera_warnings(scale):
        # Phase 9b F1 (다): 카메라 사진의 EXIF dpi 를 축척으로 쓴 동안의 '주의'(72·96 dpi 의 주의를 대신함)
        out.extend(camera_warnings(scale))
    elif scale.get("from") in ("file", "exif"):
        # 파일에 적힌 dpi(EXIF 후보를 쓴 것 포함)가 72·96 이면 '주의'(계획 7장, 검증 V4-05)
        dpi = scale.get("dpi")
        if dpi is not None and _is_default_dpi(dpi):
            n = int(round(dpi))
            out.append(_notice("dpi_default", "warning", DPI_DEFAULT_TEXT % n, DPI_DEFAULT_ADVICE,
                               banner=(DPI_DEFAULT_TEXT % n).rstrip("."),
                               details={"dpi": dpi, "from": scale.get("from")}))
    elif scale.get("method") == "paper":
        out.extend(paper_warnings(scale))
        out.extend(paper_notices(scale))
    return out


def _is_default_dpi(value):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(v) and int(round(v)) in DEFAULT_DPI_VALUES


def _number(value):
    if value is None or isinstance(value, (bool, str, bytes)):
        raise ValueError(value)
    v = float(value)
    if not math.isfinite(v):
        raise ValueError(value)
    return v


def _mm_in_range(mm):
    """mm/px 가 쓸 수 있는 범위(MM_PER_PX_MIN~MM_PER_PX_MAX, 곧 dpi DPI_MAX~DPI_MIN) 안의 유한한 수이면 True."""
    try:
        return bool(math.isfinite(mm) and MM_PER_PX_MIN <= mm <= MM_PER_PX_MAX)
    except (TypeError, ValueError, ArithmeticError):
        return False


def _file_dpi_out_of_range(file_dpi):
    """파일에 적힌 dpi(수 또는 (가로, 세로))가 가로·세로가 같은 바른 값인데 범위 밖이면 그 dpi(float), 아니면 None."""
    if file_dpi is None:
        return None
    try:
        mm = engine.mm_per_px_from_dpi(list(file_dpi) if isinstance(file_dpi, (list, tuple)) else file_dpi)
    except engine.ScaleError:               # 가로·세로가 다름(non_square 로 따로 알림), 0·음수 등
        return None
    if _mm_in_range(mm):
        return None
    try:
        return float(file_dpi[0] if isinstance(file_dpi, (list, tuple)) else file_dpi)
    except (TypeError, ValueError, IndexError):
        return None


def _check_mm(mm, detail, origin="input"):
    """mm/px 가 쓸 수 있는 범위(_mm_in_range) 안인지 봅니다. 아니면 SessionError(400, 'bad_scale')이고, 글은
    SCALE_RANGE_TEXT[origin](용지 축척은 PAPER_RANGE_TEXT[origin]. 무엇이 안 됐는지 + 할 일)입니다. 상태를 바꾸기 전에
    부릅니다.

    터무니없이 큰 dpi(예: 1e200)는 1 px 의 넓이가 0 으로 내려가 최소 면적의 px 문턱을 셀 때 0 으로 나누게 되고
    (검증 V4-08), 터무니없이 작은 dpi(예: 1e-152)는 면적의 합이 넘쳐 결과를 만들지 못합니다(검증 R-04).
    범위 안의 값은 1 px 의 넓이(mm²)와 그 역수가 모두 유한한 양수입니다."""
    if not _mm_in_range(mm):
        message, advice = PAPER_RANGE_TEXT[origin] if origin in PAPER_RANGE_TEXT else SCALE_RANGE_TEXT[origin]
        raise SessionError("bad_scale", message, advice, detail="%s: mm/px = %r (쓸 수 있는 범위 %r~%r)"
                           % (detail, mm, MM_PER_PX_MIN, MM_PER_PX_MAX))
    return mm


def build_scale(body, file_info, size_px=None):
    """PUT 축척 요청 본문 → 새 축척 dict. 잘못된 값은 SessionError(400).

    body['method']
        'dpi'    : body['dpi'] 가 숫자(또는 [가로, 세로])이면 그 값('사용자 입력'), null 이면 파일에 적힌 dpi.
                   body['from'] 이 'exif' 이면 EXIF 의 dpi 를 씁니다(사용자가 후보를 눌렀을 때).
        'points' : body['points'] = [[x1, y1], [x2, y2]](원본 픽셀 좌표), body['real_length_mm'] = 실제 길이(mm)
        'paper'  : body['paper_mm'] = [가로, 세로](mm, Phase 9 갈래 S). mm/px = 용지 짧은 변 ÷ 사진 짧은 변 px.
                   사진 크기는 size_px([가로, 세로], 읽은 사진의 크기) 또는 file_info['size_px'] 입니다.
                   가로·세로를 바꿔 넣어도 짧은 변끼리 맞춥니다.
        'none'   : 축척 없음(px)
    dpi 는 DPI_MIN~DPI_MAX(1~100000), 두 점·용지 축척은 결과 mm/px 가 MM_PER_PX_MIN~MM_PER_PX_MAX(0.000254~25.4)
    안이어야 합니다. 용지 한 변은 PAPER_MM_MIN~PAPER_MM_MAX(10~2000) mm 의 유한한 수입니다. 밖이면 'bad_scale' 이고
    글은 SCALE_RANGE_TEXT(용지는 PAPER_RANGE_TEXT)의 것입니다(검증 R-04). 사진 크기를 모르면 'paper_no_size' 입니다.
    """
    method = body.get("method")
    scale = _base_scale(file_info)
    if method == "none":
        return scale
    if method == "dpi":
        source = body.get("from")
        dpi = body.get("dpi")
        if source == "exif":
            exif = (file_info or {}).get("exif_dpi")
            if exif is None:
                raise _err("no_exif_dpi")
            dpi, origin, text = exif, "exif", "EXIF(참고 값)"
        elif dpi is None:
            dpi = (file_info or {}).get("dpi")
            if dpi is None:
                raise _err("no_file_dpi")
            origin, text = "file", "파일(%s)" % ((file_info or {}).get("source") or "해상도")
        else:
            origin, text = "input", "사용자 입력"
        try:
            mm = engine.mm_per_px_from_dpi(list(dpi) if isinstance(dpi, (list, tuple)) else dpi)
        except engine.NonSquarePixelError as e:
            raise _err("non_square", detail=str(e)) from None
        except engine.ScaleError as e:
            raise _err("bad_scale", detail=str(e)) from None
        _check_mm(mm, "dpi %r" % (dpi,), origin)
        value = dpi[0] if isinstance(dpi, (list, tuple)) else dpi
        scale.update({"method": "dpi", "from": origin, "mm_per_px": mm, "dpi": float(value), "source": text,
                      "unit": "mm"})
        return scale
    if method == "points":
        pts = body.get("points")
        length = body.get("real_length_mm")
        try:
            if not isinstance(pts, (list, tuple)) or len(pts) != 2:
                raise ValueError(pts)
            p1 = [_number(v) for v in pts[0]]
            p2 = [_number(v) for v in pts[1]]
            if len(p1) != 2 or len(p2) != 2:
                raise ValueError(pts)
        except (TypeError, ValueError):
            raise _err("bad_scale", detail="points: %r" % (pts,)) from None
        try:
            mm = engine.mm_per_px_from_points(p1, p2, length)
        except engine.ScaleError as e:
            if p1 == p2:
                raise _err("same_points", detail=str(e)) from None
            raise _err("bad_scale", detail=str(e)) from None
        _check_mm(mm, "points %r, %r mm" % ([p1, p2], length), "points")
        scale.update({"method": "points", "from": "points", "mm_per_px": mm, "dpi": engine.MM_PER_INCH / mm,
                      "source": "두 점", "points": [p1, p2], "real_length_mm": float(length), "unit": "mm"})
        return scale
    if method == "paper":
        paper = _check_paper(body.get("paper_mm"))
        size = _size_px_of({"size_px": size_px}) if size_px is not None else _size_px_of(file_info)
        if size is None:
            raise _err("paper_no_size", detail="paper_mm %r, file_info size %r" % (paper, (file_info or {}).get("size_px")))
        _check_mm(_paper_mm_per_px(paper, size), "paper %r mm, size %r px" % (paper, size), "paper_px")
        return _paper_scale(file_info, paper, "input", size_px=size)
    raise _err("bad_method", detail="method: %r" % (method,))


def _check_paper(value):
    """용지 크기 [가로, 세로](mm) → [float, float]. 유한한 수 둘이고 한 변이 PAPER_MM_MIN~PAPER_MM_MAX 안이어야
    합니다. 아니면 SessionError(400, 'bad_scale', PAPER_RANGE_TEXT['paper'])."""
    try:
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            raise ValueError(value)
        paper = [_number(v) for v in value]
    except (TypeError, ValueError):
        paper = None
    if paper is None or not all(PAPER_MM_MIN <= v <= PAPER_MM_MAX for v in paper):
        message, advice = PAPER_RANGE_TEXT["paper"]
        raise SessionError("bad_scale", message, advice, detail="paper_mm: %r (한 변 %r~%r mm)"
                           % (value, PAPER_MM_MIN, PAPER_MM_MAX))
    return paper


def _same_scale(a, b):
    """계측에 쓰는 값(방법, mm/px, 두 점, 실제 길이, 용지 크기·사진 크기)이 같으면 True. 출처 글만 다른 것은 같은
    축척으로 봅니다. 용지 크기는 mm/px 가 같아도(긴 변만 고침) 기록이 바뀌므로 다른 축척으로 봅니다(Phase 9 갈래 S)."""
    keys = ("method", "mm_per_px", "points", "real_length_mm", "paper_mm", "size_px")
    return all(a.get(k) == b.get(k) for k in keys)


def _rebase_scale(scale, old_info, new_info):
    """한 번도 읽지 않은 사진의 파일 해상도가 연 뒤에 바뀌었을 때(검증 V2-01) 축척 하나를 새 파일 정보에 맞춥니다.

    파일에서 온 축척(연 때의 처음 축척 그대로이거나, '파일에 적힌 값'을 고른 것)은 새 파일의 값으로 다시 정합니다.
    EXIF 후보를 고른 축척은 새 파일의 EXIF 값으로 다시 정하고, 새 파일에 쓸 수 있는 EXIF 값이 없으면 처음 축척으로
    둡니다. 사용자가 넣은 dpi·두 점·같은 폴더에서 가져온 축척·직접 고른 '축척 없음'은 값을 그대로 두고, 함께 적어 두는
    파일 정보('파일에 적힌 값')만 새 것으로 바꿉니다. 돌려주는 값: 새 축척 dict(받은 dict 는 고치지 않습니다).
    용지 축척(Phase 9 갈래 S): 자동 A4 가정('auto')은 새 파일로 처음 축척을 다시 정합니다. 사용자가 넣은 용지('input')와
    같은 폴더에서 가져온 용지('folder')는 용지 크기를 두고 새 파일의 사진 크기로 mm/px 를 다시 셉니다. 새 크기를 모르거나
    mm/px 가 범위 밖이면 처음 축척으로 둡니다(옛 크기의 mm/px 로 내지 않음).
    재수정 V1-02(독립 검증): 처음 축척과 다른데 '파일에 적힌 값'(from 'file')이나 EXIF 후보(from 'exif')를 고른 축척은
    사용자가 용지 가정 대신 파일의 값을 고른 것입니다. 그래서 새 파일에서 그 값을 쓸 수 없을 때 되돌아가는 곳은 자동 용지
    가정을 뺀 처음 축척(파일 dpi → 축척 없음, 바탕과 같음. initial_scale(auto_paper=False))입니다. 명령줄 '--paper off'
    가 둔 파일 dpi 축척도 같은 길이라 자동 A4 로 바뀌지 않습니다."""
    if scale == initial_scale(old_info) or scale.get("from") == "auto":
        return initial_scale(new_info)
    if scale.get("from") == "file":
        return initial_scale(new_info, auto_paper=False)
    if scale.get("from") == "exif":
        try:
            return build_scale({"method": "dpi", "from": "exif"}, new_info)
        except SessionError:
            return initial_scale(new_info, auto_paper=False)
    if scale.get("method") == "paper":
        out = _paper_scale(new_info, scale["paper_mm"], scale.get("from"), applied_from=scale.get("applied_from"))
        return out if out is not None else initial_scale(new_info)
    own = _base_scale(new_info)
    out = copy.deepcopy(scale)
    out.update({"file": own["file"], "raw": own["raw"], "raw_unit": own["raw_unit"]})
    return out


def _scale_record(scale):
    """내보내기에 넘길 축척 기록(분석조건.json 의 images[].scale, xlsx 분석 조건 시트). 분석에 쓴 축척의 깊은 사본이고,
    용지 축척이면 그 '주의'(paper_warnings)의 code·message 를 'warnings' 로 덧붙입니다(Phase 9 갈래 S 설계 5. 주의는
    결과표에 넣지 않고 분석 조건 기록에 남기는 기존 규칙). 카메라 사진의 EXIF dpi 를 쓴 축척(Phase 9b F1 (다))도 같은
    꼴로 그 '주의'(camera_warnings)를 덧붙입니다(QA 그림 주의 줄은 export.EXIF_QA_BANNERS). 다른 축척의 기록은 예전과
    같습니다."""
    out = copy.deepcopy(scale)
    if isinstance(out, dict) and out.get("method") == "paper":
        out["warnings"] = [{"code": w["code"], "message": w["message"]} for w in paper_warnings(scale)]
    elif isinstance(out, dict):
        camera = camera_warnings(scale)
        if camera:
            out["warnings"] = [{"code": w["code"], "message": w["message"]} for w in camera]
    return out


def _shape_size(img):
    """읽은 사진의 크기 [가로, 세로](px). 아직 읽지 않았으면 None(그때는 file_info 에 적힌 파일 머리의 크기를 씁니다)."""
    if img.shape is None:
        return None
    return [int(img.shape[1]), int(img.shape[0])]


# ---------------------------------------------------------------------------
# 사진 하나의 상태
# ---------------------------------------------------------------------------

class ImageState:
    """사진 하나의 상태. Session 의 잠금 안에서만 고칩니다."""

    def __init__(self, image_id, entry, file_info, resolution_error=""):
        self.id = image_id
        self.path = entry["path"]
        self.name = entry["name"]
        self.folder = entry["folder"]
        self.key = entry["key"]
        self.folder_key = same_file_key(self.folder)
        self.size_bytes = None
        self.sha256 = None
        self.file_stamp = None           # 읽은 때의 (크기, 고친 시각 ns). 분석 전에 원본이 바뀌었는지 싸게 봅니다
        self.shape = None
        self.read_notes = []
        self.error = None
        self.file_info = file_info
        self.resolution_error = resolution_error
        self.scale = initial_scale(file_info)
        self.settings = None             # Session 이 레시피 기본값으로 채웁니다
        self.analysis = None             # 지금 쓰는 보관본 번호(없으면 None)
        self.archives = {}               # 보관본 번호 → 보관본 dict
        self.archive_serial = 0
        self.user_excluded = set()
        self.undo = []
        self.redo = []
        self.version = 1
        self.pending = None              # {'job_id', 'kind', 'scale', 'settings'} 분석을 기다리는 동안
        self.opened_at = _now_text()
        # Phase 6 부분 영역(설계 3.1). snapshot() 의 키는 바꾸지 않습니다(영역은 분석과 무관한 원본 좌표 자료)
        self.regions = []                  # 영역 dict 목록(설계 3.2). 그린 차례. 영역 dict 는 만든 뒤 바꾸지 않습니다
        self.region_serial = 0             # 영역 번호 'r<n>' 의 n(되돌려도 줄이지 않음)
        self.part_source = None            # 'color' | 'draw' | None(고른 적 없음). 읽는 쪽은 Session._part_source
        self.region_file = None            # {'name', 'state', 'message'} 또는 None(regions_dir 없음·아직 SHA 모름)
        self.region_file_owned = False     # 이 세션이 그 파일을 읽었거나 썼는지(덮어쓰기 막기)
        self.region_file_backup = False    # loaded_some 파일을 처음 덮어쓰기 전에 .bak 를 만들었는지
        self.parts_cache = None            # 직접 그림의 주인·값 캐시(설계 3.5)
        # Phase 7(DESIGN_P7 2.2): 모두 분석에서 실패했으면 {'batch_id', 'code', 'message', 'advice', ('detail')}.
        # 이 사진의 분석이 끝나 보관본이 새로 생기면 _analysis_steps 가 지웁니다.
        self.batch_failed = None

    def snapshot(self):
        return {"scale": copy.deepcopy(self.scale), "settings": copy.deepcopy(self.settings),
                "analysis": self.analysis, "user_excluded": sorted(self.user_excluded)}

    def status(self):
        if self.analysis is not None:
            arch = self.archives[self.analysis]
            if arch["mm_per_px"] != self.scale.get("mm_per_px"):
                return "stale"
            # Phase 5(DESIGN_P5 2.5): 분석에 쓴 레시피·표본색과 지금 설정이 다르면 '다시 분석 필요'
            done, now = arch.get("settings") or {}, self.settings or {}
            if done.get("recipe") != now.get("recipe") or done.get("samples") != now.get("samples"):
                return "stale"
            return "analyzed"
        if self.error is not None:
            return "failed"
        return "ready" if self.sha256 else "new"

    def brief(self, current_id):
        out = {"id": self.id, "name": self.name, "folder": self.folder, "status": self.status(),
               "version": self.version, "busy": self.pending is not None, "current": self.id == current_id,
               "error": dict(self.error) if self.error else None}
        if self.batch_failed is not None:
            out["batch_error"] = self.batch_error()          # 모두 분석에서 실패한 사진만(DESIGN_P7 2.4 (마))
        if self.suggest_failed():
            out["suggest_failed"] = True                     # Phase 11 P11-G: 지금 결과가 표본 자동 찍기 실패로 낸 것만
        return out

    def suggest_failed(self):
        """지금 결과(보관본)가 모두 분석의 '사진마다 표본 자동 찍기'에서 점을 고르지 못해 틀 표본으로 낸 것인지(P11-G)."""
        if self.analysis is None:
            return False
        sug = self.archives[self.analysis].get("suggest")
        return sug is not None and not sug.get("ok")

    def batch_error(self):
        """화면에 보낼 모두 분석 실패 꼴 {'batch_id','code','message','advice'}(DESIGN_P7 2.4 (마))."""
        return {k: self.batch_failed.get(k) for k in ("batch_id", "code", "message", "advice")}

    def history(self):
        return {"can_undo": bool(self.undo), "undo_text": self.undo[-1]["text"] if self.undo else "",
                "can_redo": bool(self.redo), "redo_text": self.redo[-1]["text"] if self.redo else ""}


_UNSET = object()


class _Batch:
    """모두 분석(일괄) 하나의 기록(DESIGN_P7 2.2). Session 의 잠금 안에서만 고칩니다.

    실제 분석은 사진마다 기존 분석 작업 하나를 작업 줄에 차례로 넣어 돌립니다(D1). 이 객체는 그 작업들을 묶는 기록입니다.
    """

    __slots__ = ("id", "template", "templates", "template_from", "retry_from", "before_photo", "targets", "remaining",
                 "analyzed", "failed", "skipped", "current", "stop_requested", "stopped", "status", "error",
                 "warnings", "started", "finished", "cond", "total", "seq", "not_done", "done_order", "photo_info",
                 "suggest_each", "suggest_failed", "template_suggestion")

    def __init__(self, batch_id, templates, targets, lock):
        self.id = batch_id
        self.templates = dict(templates)               # 사진 번호 → 틀(틀이 하나면 모두 같은 dict)
        firsts = list({id(t): t for t in self.templates.values()}.values())
        self.template = firsts[0] if len(firsts) == 1 else None
        self.template_from = None
        # 틀 대조의 T'(사진마다 표본 자동 찍기). 틀 점에 자동 기록이 없을 때 틀 사진에서 규칙으로 한 번만 셉니다
        # (재수정 3차, 독립 재확인 R11-2-N2). _UNSET = 아직 세지 않음
        self.template_suggestion = _UNSET
        self.retry_from = []
        self.before_photo = None
        self.targets = list(targets)
        self.remaining = collections.deque(self.targets)
        self.analyzed = []
        self.failed = []
        self.skipped = []
        self.current = None
        self.stop_requested = False
        self.stopped = False
        self.status = "running"
        self.error = None
        self.warnings = []
        self.started = time.monotonic()
        self.finished = None
        self.cond = threading.Condition(lock)
        self.total = len(self.targets)
        self.seq = 0                                    # 분석 작업을 넣은 사진 수(관문의 k)
        self.not_done = []
        # 명령줄 콘솔 줄(4.7)에만 씁니다(화면 응답에는 넣지 않음): 끝난 차례의 사진 번호, 사진마다 {'seconds', 'n_rows'}
        self.done_order = []
        self.photo_info = {}
        # Phase 11 P11-G: 사진마다 표본 자동 찍기를 켰는지(틀의 'suggest_each'), 찍지 못한 사진 [{'id','name','code','reason'}]
        self.suggest_each = any(t.get("suggest_each") for t in self.templates.values())
        self.suggest_failed = []

    def add_warning(self, text):
        if text and text not in self.warnings:
            self.warnings.append(text)


# ---------------------------------------------------------------------------
# 세션: 열린 사진 전부
# ---------------------------------------------------------------------------

class Session:
    """열린 사진 목록과 지금 보는 사진의 메모리, 작업 줄, 내보내기 기록.

    Session(recipe=None, results_dir=DEFAULT_RESULTS_DIR, jobs=None, app_info=None, memory_probe=None,
            my_recipes_dir=None)
        recipe       : engine.load_recipe 가 돌려준 dict(None 이면 'seed_shape'). 처음 '지금 레시피'가 됩니다.
                       id 가 기본 레시피 id 와 같으면 목록의 그 자리를 바꾸고, 목록에 없는 id 이면 목록 맨 앞에
                       넣습니다(묶음 '기본'). id 가 'user:' 로 시작하면 ValueError 입니다(DESIGN_P5 2.1).
        results_dir  : 결과 폴더의 상위 폴더(이 안의 사진은 열지 않고, 내보내기는 이 안에 폴더를 만듭니다)
        jobs         : JobQueue(None 이면 새로 만듦)
        app_info     : 분석조건.json 의 'app' 에 남길 dict(None 이면 engine.library_versions())
        memory_probe : 남은 메모리(바이트)를 돌려주는 함수(시험용. None 이면 winconsole.available_memory_bytes)
        my_recipes_dir : '내 레시피' 폴더(DESIGN_P5 2.6). None 이면 내 레시피를 읽지도 쓰지도 않습니다
                       (목록은 기본 레시피뿐, 저장은 409 recipe_save_unavailable).
        part_recipes : 참이면 부분 영역 레시피 둘('배 면적비', '줄기 단면')을 기본 넷 다음에 넣습니다(Phase 6 설계 1.3).
                       기본 거짓(지금과 같음). 실행한 앱(python -m plantimg.app)은 참으로 만듭니다.
        regions_dir  : 영역 파일 폴더(Phase 6 설계 4.4). None 이면 영역 파일을 읽지도 쓰지도 않습니다.
    메서드는 모두 JSON 으로 쓸 수 있는 dict 를 돌려주고, 받을 수 없는 요청은 SessionError 를 냅니다.
    """

    def __init__(self, recipe=None, results_dir=DEFAULT_RESULTS_DIR, jobs=None, app_info=None, memory_probe=None,
                 my_recipes_dir=None, part_recipes=False, regions_dir=None):
        self.my_recipes_dir = os.path.abspath(my_recipes_dir) if my_recipes_dir else None
        # Phase 6(설계 1.3·4.4): 부분 영역 레시피 둘을 목록에 넣을지, 영역 파일 폴더(None 이면 읽지도 쓰지도 않음)
        self.part_recipes = bool(part_recipes)
        self.regions_dir = os.path.abspath(regions_dir) if regions_dir else None
        # 레시피 목록(DESIGN_P5 2.1): recipes 의 값은 load_recipe 가 돌려준 순수 dict 그대로이고 화면용 키를 붙이지
        # 않습니다. 화면용 정보는 recipe_meta·recipe_order 에 따로 둡니다.
        self.recipes = {}
        self.recipe_meta = {}
        self.recipe_order = []
        self.recipes_skipped = []
        self.current_samples = {}        # 표본색 레시피 id → 지금 표본색(2.3)
        first = self._load_recipes(recipe)
        # self.recipe·self.engine_recipe 는 '세션의 지금 레시피'(모든 새 사진이 쓰는 레시피)입니다. 함께 바꿉니다.
        self.recipe = self.recipes[first]
        self.engine_recipe = self.recipe["engine_recipe"]
        self.results_dir = os.path.abspath(results_dir)
        self.jobs = jobs if jobs is not None else JobQueue()
        self.app_info = app_info if app_info is not None else engine.library_versions()
        self.memory_probe = memory_probe if memory_probe is not None else available_memory_bytes
        self.lock = threading.RLock()
        self.images = {}
        self._serial = 0
        self.current_id = None
        # 지금 보는 사진 하나: {'id', 'rgb', 'levels', 'labels', 'labels_aid'}. 'labels'·'labels_aid' 는 늘 None 입니다
        # (라벨은 보관본의 압축본에만 둡니다, 검증 R-05)
        self._cache = None
        self.exports = {}
        self._export_serial = 0
        self.last_export = None
        # 목록에서 뺀 사진: 파일 열쇠(ImageState.key) → ImageState. 같은 경로를 다시 열면 되살립니다(검증 U-09)
        self._removed = {}
        # Phase 7 모두 분석(DESIGN_P7 2.2): 일괄 번호 'b<n>' → _Batch, 돌고 있는 일괄 번호(없으면 None)
        self._batch_serial = 0
        self.batches = {}
        self.batch_active = None
        self._batch_last = None
        # 시험 관문(4.6·7.6, C-15). 앱이 환경 변수 PLANTIMG_BATCH_TEST_GATE 를 받았을 때만 함수를 둡니다
        self.batch_before_photo = None

    def close(self):
        self.jobs.close()
        with self.lock:
            # 작업 줄을 닫았으므로 아직 시작하지 않은 사진 작업은 돌지 않습니다. 그 일괄을 여기서 끝내야 wait_batch 가
            # 돌아옵니다(2.9). 사진 작업이 도는 중이면 그 작업이 끝날 때 _batch_next 가 끝냅니다.
            b = self.batches.get(self.batch_active) if self.batch_active else None
            if b is not None and b.status == "running":
                b.stop_requested = True
                if b.current is not None:
                    view = self.jobs.get(b.current["job_id"])
                    if view is not None and view["status"] == "queued":
                        b.remaining.appendleft(b.current["id"])
                        b.current = None
                        img = self.images.get(b.remaining[0])
                        if img is not None and img.pending is not None and img.pending.get("batch_id") == b.id:
                            img.pending = None
                        self._batch_finish(b)
                else:
                    self._batch_finish(b)

    # -- 공통 ----------------------------------------------------------------

    # -- 레시피(DESIGN_P5 2.1~2.3) ---------------------------------------------

    def _register_recipe(self, rid, recipe, group, file=None, front=False):
        self.recipes[rid] = recipe
        self.recipe_meta[rid] = {"group": group, "file": file}
        if rid not in self.recipe_order:
            if front:
                self.recipe_order.insert(0, rid)
            else:
                self.recipe_order.append(rid)
        if _is_samples_recipe(recipe):
            self.current_samples[rid] = _samples_from_categories(recipe.get("categories") or [])
        else:
            self.current_samples.pop(rid, None)

    def _load_recipes(self, recipe):
        """기본 레시피 → 이 폴더의 나머지 파일(이름순) → 생성자 레시피 → 내 레시피(이름순). 처음 지금 레시피 id 를 돌려줍니다."""
        names = engine.list_recipes()
        order = [n for n in engine.BUILTIN_ORDER if n in names] + [n for n in names if n not in engine.BUILTIN_ORDER]
        builtin = [n for n in engine.BUILTIN_ORDER if n in names]
        for rid in builtin:
            self._register_recipe(rid, engine.load_recipe(rid), GROUP_BUILTIN)
        if self.part_recipes:
            # 기본 넷 다음, 이 폴더의 나머지 파일 앞(Phase 6 설계 1.3)
            for rid in engine.PART_RECIPE_ORDER:
                self._register_recipe(rid, engine.load_part_recipe(rid), GROUP_BUILTIN)
        for rid in order[len(builtin):]:
            self._register_recipe(rid, engine.load_recipe(rid), GROUP_BUILTIN)
        first = "seed_shape"
        if recipe is not None:
            rid = recipe.get("id")
            if rid is None:
                rid = SESSION_RECIPE_ID
            if isinstance(rid, str) and rid.startswith(USER_RECIPE_PREFIX):
                raise ValueError("생성자 레시피의 id 는 '%s' 로 시작할 수 없습니다(내 레시피 id 와 겹치지 않게). 받은 값: %r"
                                 % (USER_RECIPE_PREFIX, rid))
            self._register_recipe(rid, recipe, GROUP_BUILTIN, front=rid not in self.recipes)
            first = rid
        if self.my_recipes_dir is not None:
            self._load_my_recipes()
        return first

    def _load_my_recipes(self):
        try:
            files = sorted(f for f in os.listdir(self.my_recipes_dir) if f.lower().endswith(".json"))
        except OSError:
            return
        for f in files:
            path = os.path.join(self.my_recipes_dir, f)
            if not os.path.isfile(path):
                continue
            try:
                r = dict(engine.load_recipe(path))
            except engine.RecipeError as e:
                self.recipes_skipped.append({"file": f, "message": str(e)})
                continue
            rid = USER_RECIPE_PREFIX + os.path.splitext(f)[0]
            r["id"] = rid
            self._register_recipe(rid, r, GROUP_MINE, file=os.path.abspath(path))

    def _recipe_by_id(self, rid):
        """id 의 레시피 dict. 목록에 없으면 None(레시피를 목록에서 지우는 길은 없으므로 설정의 id 는 늘 있음)."""
        return self.recipes.get(rid)

    def _recipe_of(self, settings):
        """사진 설정의 레시피 dict(설정에 'recipe' 가 없으면 세션 지금 레시피)."""
        rid = settings.get("recipe") if settings else None
        r = self.recipes.get(rid) if rid is not None else None
        return r if r is not None else self.recipe

    def _engine_of(self, settings):
        return self._recipe_of(settings)["engine_recipe"]

    def _recipe_id(self, recipe):
        """레시피 dict 의 목록 id(세션이 든 그 객체를 찾음)."""
        for rid, r in self.recipes.items():
            if r is recipe:
                return rid
        return recipe.get("id")

    def default_settings(self, recipe=None):
        """새 사진 설정(DESIGN_P5 2.2). 사진 설정 dict 를 '새로' 만드는 곳은 여기 하나뿐입니다(2.2.1).
        recipe : 레시피 dict(None 이면 세션 지금 레시피)."""
        r = self.recipe if recipe is None else recipe
        rid = self._recipe_id(r)
        given = dict(r.get("settings") or {})
        if _is_samples_recipe(r):
            return {"method": SAMPLES_METHOD, "value": None, "given": given, "recipe": rid,
                    "samples": copy.deepcopy(self.current_samples.get(rid) or [])}
        seg = r["segmentation"]
        return {"method": seg["default_method"], "value": None, "given": given, "recipe": rid}

    def _engine_samples(self, settings):
        """엔진 analyze_image 의 표본색 인자 셋(samples dict, background 이름 목록, with_color)을 설정에서 만듭니다.
        표본색 레시피가 아니면 None. 분석 때와 내보낼 때(범주 지도 다시 세기) 같은 함수를 씁니다(3.4)."""
        return self._engine_samples_of(self._recipe_of(settings), settings)

    @staticmethod
    def _engine_samples_of(r, settings):
        """_engine_samples 의 본체: 레시피 dict(보관본 사본 포함)와 설정으로 만듭니다.
        Phase 6(설계 3.7 의 1, C-01): 배 레시피이고 parts.category 범주에 점이 하나도 없으면 그 범주를 뺍니다
        (직접 그리기에서 '배' 표본 없이 분석). 입력은 레시피와 설정뿐이라 분석 때와 내보낼 때가 같습니다."""
        if not _is_samples_recipe(r):
            return None
        samples = settings.get("samples") or []
        parts = _parts_of(r)
        if parts is not None and parts.get("kind") == "embryo":
            drop = parts.get("category")
            samples = [c for c in samples if not (c["name"] == drop and not c.get("points"))]
        # 부분 영역 레시피는 파일의 with_color 가 거짓(평균색 열을 내지 않음)이어도 엔진에는 참을 넘깁니다. 엔진은 이 인자로
        # 색 범주 비율(ratios)도 함께 켜기 때문입니다(설계 5.1 의 색 범주 열, '구현 중 바꾼 것' E5). 평균색 열은
        # _color_info 가 레시피의 with_color 로만 켜므로 나오지 않습니다.
        return ({c["name"]: [tuple(int(v) for v in p["rgb"]) for p in c.get("points") or []] for c in samples},
                [c["name"] for c in samples if c.get("background")],
                bool(r.get("with_color")) or parts is not None)

    def _follow_current_recipe(self, img):
        """분석 전·기다리는 분석 없는 사진의 설정을 세션 지금 레시피로 맞춥니다(3.1 의 2번, 2.2.1 되살린 사진).
        바꿨으면 True. 기록에서 표본색·레시피 항목을 지우고, 남은 분석 전 스냅숏의 settings 를 새 설정으로 바꿉니다."""
        if img.analysis is not None or img.pending is not None:
            return False
        if img.settings is not None and img.settings.get("recipe") == self._recipe_id(self.recipe):
            return False
        new = self.default_settings()
        img.settings = new
        for stack in (img.undo, img.redo):
            stack[:] = [e for e in stack if e.get("kind") not in ("samples", "recipe")]
            for e in stack:
                for side in ("before", "after"):
                    snap = e.get(side)
                    if snap is not None and snap.get("analysis") is None:
                        snap["settings"] = copy.deepcopy(new)
        keep = self._referenced(img)
        for aid in [a for a in img.archives if a not in keep]:
            del img.archives[aid]
        img.version += 1
        return True

    def _sync_unanalyzed(self, rid, except_id=None):
        """지금 표본색이 바뀐 뒤 분석하지 않은 사진 맞추기(2.3). 기록에는 넣지 않습니다."""
        cur = self.current_samples.get(rid)
        if cur is None:
            return
        for img in self.images.values():
            if (img.id == except_id or img.analysis is not None or img.pending is not None
                    or img.settings is None or img.settings.get("recipe") != rid):
                continue
            if img.settings.get("samples") != cur:
                img.settings = copy.deepcopy(img.settings)
                img.settings["samples"] = copy.deepcopy(cur)
                img.version += 1

    def _match_current_samples(self, img):
        """분석 전·기다리는 분석 없는 표본색 레시피 사진의 samples 를 지금 표본색으로(되살린 사진용)."""
        if img.analysis is not None or img.pending is not None or img.settings is None:
            return
        rid = img.settings.get("recipe")
        cur = self.current_samples.get(rid)
        if cur is not None and img.settings.get("samples") != cur:
            img.settings = copy.deepcopy(img.settings)
            img.settings["samples"] = copy.deepcopy(cur)
            img.version += 1

    def _recipes_view(self):
        """GET /api/state 의 'recipes'(2.5). 응답 때마다 새로 만들고 세션이 든 dict 를 고치지 않습니다."""
        out = []
        for rid in self.recipe_order:
            r = self.recipes[rid]
            meta = self.recipe_meta[rid]
            v = self._recipe_view(r)
            v["id"] = rid
            v["group"] = meta["group"]
            v["kind"] = r["segmentation"].get("kind", "auto_threshold")
            v["with_color"] = bool(r.get("with_color"))
            if _is_samples_recipe(r):
                v["categories"] = [{"name": c["name"], "background": bool(c["background"])}
                                   for c in r.get("categories") or []]
                v["samples"] = copy.deepcopy(self.current_samples.get(rid) or [])
            if meta["file"]:
                v["file"] = meta["file"]
            out.append(v)
        return out

    # -- 부분 영역: 레시피·배 재는 법(Phase 6 설계 3.3·3.7·3.11) ------------------------

    @staticmethod
    def _part_source(img, recipe):
        """배 재는 법(설계 3.3): img.part_source 가 있으면 그 값, 없으면 레시피의 parts.default_source.
        레시피가 배(embryo) 레시피가 아니면 None. 계산만 하고 img 에 쓰지 않습니다(GET 은 상태를 바꾸지 않음, C-21)."""
        parts = _parts_of(recipe)
        if parts is None or parts.get("kind") != "embryo":
            return None
        return img.part_source or parts.get("default_source") or "color"

    @staticmethod
    def _missing_for(recipe, settings, source):
        """모자란 범주(설계 3.7 의 2, C-09): _samples_missing 에서, 배 레시피이고 source 가 'draw' 이면
        parts.category 를 뺍니다. source=None 이면 _samples_missing 과 같습니다."""
        missing = _samples_missing((settings or {}).get("samples") or [])
        parts = _parts_of(recipe)
        if source == "draw" and parts is not None and parts.get("kind") == "embryo":
            missing = [n for n in missing if n != parts.get("category")]
        return missing

    def _img_source(self, img, settings=None):
        """사진의 그 설정(None 이면 지금 쓸 설정)의 레시피로 정한 배 재는 법."""
        settings = self._photo_settings(img) if settings is None else settings
        return self._part_source(img, self._recipe_of(settings))

    def _img(self, image_id):
        img = self.images.get(image_id)
        if img is None:
            raise _err("not_found_image", 404, args=(image_id,))
        return img

    def _img_job(self, image_id):
        img = self.images.get(image_id)
        if img is None:
            message, advice = TEXT["not_found_image"]
            raise JobError("not_found_image", message % (image_id,), advice)
        return img

    def _check_version(self, img, base_version):
        if isinstance(base_version, bool) or not isinstance(base_version, int):
            raise _err("no_version")
        if base_version != img.version:
            raise _err("version_conflict", 409, extra={"state": self._info(img)})

    def _check_idle(self, img):
        if img.pending is not None:
            raise _err("busy", 409, extra={"state": self._info(img)})

    def _is_current(self, img):
        return self._cache is not None and self._cache["id"] == img.id

    def _recipe_sg(self, engine_recipe=None):
        """이 레시피의 결과에 SG 값(sg_rows)이 있는지: 엔진 레시피가 engine.SG_RECIPES(종자)의 하나이면 True.
        engine_recipe 를 주지 않으면 세션 지금 레시피의 엔진 레시피."""
        return (self.engine_recipe if engine_recipe is None else engine_recipe) in engine.SG_RECIPES

    def _recipe_view(self, recipe=None):
        """GET /api/state 의 'recipe'. SG 화면 단계 A(2026-12-10)에 더한 키: 'sg'(이 레시피가 SG 값을 재는지),
        'thin_limits'(까락·지경 제거 세기의 범위와 모양 목록). 'definitions' 에는 'sg' 가 참일 때 'SG' 가 맨 뒤에
        더해집니다. 'defaults' 에는 엔진 기본값 그대로 thin_iterations(0)·thin_kernel('disk')이 들어 있습니다."""
        r = self.recipe if recipe is None else recipe
        eng = r["engine_recipe"]
        sg = self._recipe_sg(eng)
        seg = r["segmentation"]
        samples = _is_samples_recipe(r)
        # 표본색 레시피는 임계값 방법이 없습니다(methods [], default_method 'samples', DESIGN_P5 2.5)
        return {"id": r.get("id"), "name": r["name"], "engine_recipe": eng,
                "definition": self._screen_definition(sg, r), "definitions": self._definitions(sg),
                "methods": [] if samples else list(seg["methods"]),
                "default_method": SAMPLES_METHOD if samples else seg["default_method"],
                "settings": dict(r.get("settings") or {}), "setting_keys": list(engine.SETTING_KEYS),
                "defaults": dict(engine.RECIPE_DEFAULTS[eng]),
                "default_min_area_mm2": engine.DEFAULT_MIN_AREA_MM2,
                "sg": sg,
                # 화면의 '까락·지경 제거' 칸: 세기 정수 min~max, 모양은 화면 순서([원형 | 정사각형])
                "thin_limits": {"min": 0, "max": engine.THIN_MAX_ITERATIONS,
                                "kernels": sorted(engine.THIN_KERNELS, key=lambda k: k != "disk"),
                                "default_kernel": engine.THIN_DEFAULT_KERNEL},
                **({"parts": copy.deepcopy(_parts_of(r))} if _parts_of(r) is not None else {})}

    def _settings_view(self, settings, mm_per_px, pending=None, source=None):
        """사진 설정 보기. Phase 5 에서 레시피·표본색 키를 더했습니다(DESIGN_P5 2.5, 겹친 dict 라 엄격 키 시험 밖).
        pending : 기다리는 분석의 설정(있으면 samples_pending·recipe_pending 을 정함).
        source  : 배 재는 법(Phase 6 설계 3.7 의 2). 'draw' 이면 samples_missing 에서 '배' 를 뺍니다(_missing_for)."""
        r = self._recipe_of(settings)
        try:
            resolved = engine.resolve_settings(r["engine_recipe"], settings["given"], mm_per_px)
        except ValueError:
            resolved = None
        rid = settings.get("recipe", self._recipe_id(r))
        out = {"method": settings["method"], "value": settings["value"], "given": dict(settings["given"]),
               "resolved": resolved,
               "recipe": rid, "recipe_name": r["name"], "recipe_kind": r["segmentation"].get("kind", "auto_threshold"),
               "recipe_pending": None}
        if pending is not None and pending.get("recipe") != settings.get("recipe"):
            out["recipe_pending"] = pending.get("recipe")
        if _is_samples_recipe(r):
            samples = settings.get("samples") or []
            out["samples"] = copy.deepcopy(samples)
            out["samples_missing"] = self._missing_for(r, settings, source)
            out["samples_pending"] = None
            if pending is not None and pending.get("samples") != samples:
                out["samples_pending"] = copy.deepcopy(pending.get("samples"))
            out["samples_current"] = samples == self.current_samples.get(rid)
        return out

    def _min_area_view(self, settings, mm_per_px, used=None):
        if used is None:
            try:
                used = engine.min_area_preview(self._engine_of(settings), settings["given"], mm_per_px)
            except (ValueError, ArithmeticError):     # 응답을 만들다 500 이 나지 않게(검증 V4-08)
                return None
        unit = used.get("unit")
        return {"value": used.get("value"), "unit": unit,
                "mm2": used.get("value") if unit == "mm2" else None,
                "px": used.get("value") if unit == "px" else None,
                "px_equivalent": used.get("px_equivalent"), "source": used.get("source")}

    def _thin_view(self, settings, mm_per_px, cond=None, counts=None):
        """까락·지경 제거 보기(SG 화면 단계 A): {'iterations', 'kernel', 'removed_width_px', 'removed_width_mm'}.

        값은 엔진의 분석 조건 그대로입니다. 분석 전(cond 가 None)에는 engine.thin_preview(1×1 빈 마스크로 부른
        엔진)의 값이고, 분석 결과에서는 그 결과의 conditions['objects'] 입니다. 그래서 같은 설정·축척이면 두 값이
        같습니다. 지우는 폭은 세기 N 이 1 이상일 때 2N + 1 px, 축척이 있으면 그 값 × mm/px(mm)이고, 세기 0 이면 둘 다
        None, 축척이 없으면 mm 가 None 입니다. counts(분석 결과의 counts)를 주면 'removed_px'(이 단계에서 지운 픽셀
        수)와 'removed_pieces'(통째로 사라진 조각 수)를 더합니다. 설정이 엔진 규칙에 맞지 않으면 None 입니다."""
        if cond is None:
            try:
                cond = engine.thin_preview(self._engine_of(settings), settings["given"], mm_per_px)
            except (ValueError, ArithmeticError):     # 응답을 만들다 500 이 나지 않게(_min_area_view 와 같음)
                return None
        out = {"iterations": cond.get("thin_iterations"), "kernel": cond.get("thin_kernel"),
               "removed_width_px": cond.get("thin_removed_width_px"),
               "removed_width_mm": cond.get("thin_removed_width_mm")}
        if counts is not None:
            out["removed_px"] = int(counts.get("thin_removed_px", 0))
            out["removed_pieces"] = int(counts.get("thin_removed_pieces", 0))
        return out

    @staticmethod
    def _read_note_notices(notes):
        """읽기 알림 글(엔진 plantimg.io 의 글) → 화면 '알림' 목록. 화면에는 짧은 글을 쓰고, 엔진 글(전체 경로가 든
        자세한 글)은 details['engine_text'] 에 둡니다. 분석 조건에는 엔진 글을 그대로 남깁니다(검증 V4-06)."""
        out = []
        for n in notes:
            text = str(n)
            screens = [screen for key, screen in READ_NOTE_TEXTS if key in text] or [READ_NOTE_OTHER]
            for screen in screens:
                out.append(_notice("read_note", "info", screen, details={"engine_text": text}))
        return out

    def _info(self, img):
        loaded = self._is_current(img)
        if loaded:
            levels = pyramid_info(self._cache["levels"])
        elif img.shape is not None:
            levels = pyramid_info(pyramid_shapes(img.shape[0], img.shape[1]))
        else:
            levels = []
        mm = img.scale.get("mm_per_px")
        pend = img.pending
        swarn = scale_warnings(img.scale)
        return {
            "id": img.id, "name": img.name, "folder": img.folder, "path": img.path,
            "status": img.status(), "busy": pend is not None, "pending_job": pend["job_id"] if pend else None,
            "version": img.version, "size_bytes": img.size_bytes, "sha256": img.sha256,
            "width": img.shape[1] if img.shape else None, "height": img.shape[0] if img.shape else None,
            "current": self.current_id == img.id, "loaded": loaded,
            "tile_size": TILE_SIZE, "tile_version": img.sha256[:16] if img.sha256 else "", "levels": levels,
            "scale": copy.deepcopy(img.scale), "scale_warnings": swarn,
            "settings": self._settings_view(img.settings, mm, pend["settings"] if pend else None,
                                            source=self._img_source(img, img.settings)),
            "min_area": self._min_area_view(img.settings, mm),
            "thin": self._thin_view(img.settings, mm),
            "read_notes": list(img.read_notes), "warnings": swarn + self._read_note_notices(img.read_notes),
            "history": img.history(), "analyzed": img.analysis is not None,
            "error": dict(img.error) if img.error else None, "resolution_error": img.resolution_error,
            **self._info_parts(img),
            # Phase 7(DESIGN_P7 2.4 (마)): 해당할 때만 키를 둡니다(엄격 키 시험 보호)
            **({"batch_error": img.batch_error()} if img.batch_failed is not None else {}),
            **({"pending_batch": pend["batch_id"]} if pend is not None and pend.get("kind") == "batch" else {}),
        }

    # -- 상태 보기 -------------------------------------------------------------

    def state(self):
        """GET /api/state: 열린 사진 목록, 지금 사진, 레시피, 마지막 내보내기."""
        with self.lock:
            return {
                "app": {"program": "plantimg", "name": "식물 영상 분석기", "version": engine.VERSION},
                "recipe": self._recipe_view(),
                # Phase 5(DESIGN_P5 2.5): 레시피 목록과 '내 레시피' 폴더
                "recipe_id": self._recipe_id(self.recipe),
                "recipes": self._recipes_view(),
                "my_recipes_dir": self.my_recipes_dir,
                "recipes_skipped": copy.deepcopy(self.recipes_skipped),
                "images": [img.brief(self.current_id) for img in self.images.values()],
                "current": self.current_id,
                "results_dir": self.results_dir,
                "last_export": copy.deepcopy(self.last_export),
                "busy": self.jobs.busy(),
                # Phase 6(설계 3.10): 부분 영역 레시피를 켠 세션에만
                **({"regions_dir": self.regions_dir} if self.part_recipes else {}),
                # Phase 7(DESIGN_P7 2.4 (마)): 이 세션에서 모두 분석을 한 번이라도 시작했을 때만
                **({"batch": self._batch_state()} if self._batch_last is not None else {}),
            }

    def info(self, image_id):
        """GET /api/images/<id>: 크기, 타일 단계, 축척과 출처, 설정, 판 번호, 읽기 알림, 기록 상태."""
        with self.lock:
            return self._info(self._img(image_id))

    def job(self, job_id):
        if isinstance(job_id, str) and job_id.startswith("b"):
            # 모두 분석의 일괄 번호(DESIGN_P7 2.4 (라)). 작업 번호('j<n>')와 겹치지 않습니다
            with self.lock:
                b = self.batches.get(job_id)
                if b is None:
                    raise _err("unknown_job", 404)
                return self._batch_view(b)
        view = self.jobs.get(job_id)
        if view is None:
            raise _err("unknown_job", 404)
        return view

    # -- 열기 ----------------------------------------------------------------

    @staticmethod
    def _read_resolution(path):
        """파일에 적힌 해상도와 사진 크기(파일 머리만 읽음) → (file_info, 오류 글). 크기는 용지 축척(Phase 9 갈래 S)에
        씁니다. 크기를 읽지 못하면 file_info['size_px'] 가 None 이고, 처음 축척은 파일 dpi → 축척 없음 순서입니다."""
        try:
            res = engine.read_resolution(path)
        except (engine.ImageReadError, OSError, ValueError) as e:
            return None, str(e)
        size = image_io.read_image_size(path)          # (세로, 가로) 또는 None. 예외를 내지 않습니다
        camera = image_io.read_exif_camera(path)       # Phase 9b F1: '제조사 모델' 또는 None. 예외를 내지 않습니다
        return _file_info(res, (size[1], size[0]) if size is not None else None, camera), ""

    def open_paths(self, text=None, paths=None):
        """POST /api/open: 붙여 넣은 글(text) 또는 경로 목록(paths)의 사진을 목록에 더합니다.

        돌려주는 값: {'added': [사진 요약], 'skipped': [{'name', 'path', 'code', 'reason', 'advice'}], 'images': [...],
                     'restored': [사진 번호]}
        더한 사진이 없고 건너뛴 까닭 가운데 오류(없는 경로 등)가 있으면 SessionError(404 또는 400)를 내고
        'skipped' 를 함께 보냅니다. 이미 열린 사진만 있으면 오류가 아닙니다.
        목록에서 뺐던 사진(remove_image)의 경로면 새 번호를 만들지 않고 간직해 둔 상태(분석, 뺀 물체, 되돌리기 기록)를
        그 번호 그대로 되살립니다. 그런 사진은 'added' 에 들어가고 번호가 'restored' 에도 적힙니다(검증 U-09).
        그사이 파일 내용이 바뀌었는지는 여기서 보지 않습니다. 그 사진을 읽을 때(_load_work) 보고, 바뀌었으면 새로 읽습니다.
        다만 한 번도 읽지 않은 사진(되살릴 분석이 없음)은 '바뀐 사진' 규칙이 걸리지 않으므로, 파일에 적힌 해상도와
        축척을 여기서 방금 읽은 값으로 바꿉니다(_refresh_unread, 검증 V2-01). 뺄 때의 dpi 로 mm 값을 내지 않습니다.
        """
        with self.lock:
            known = {img.key for img in self.images.values()}
        if text is not None:
            if not isinstance(text, str):
                raise _err("bad_paths")
            found = open_pasted(text, results_dir=self.results_dir, known_keys=known)
            if not found["pieces"]:
                raise _err("empty_text")
        elif isinstance(paths, (list, tuple)) and all(isinstance(p, str) for p in paths) and paths:
            found = collect_images(list(paths), results_dir=self.results_dir, known_keys=known)
        else:
            raise _err("bad_paths")
        infos = [self._read_resolution(entry["path"]) for entry in found["images"]]
        added = []
        restored = []
        skipped = list(found["skipped"])
        with self.lock:
            for entry, (file_info, res_err) in zip(found["images"], infos, strict=True):
                if any(img.key == entry["key"] for img in self.images.values()):
                    continue
                back = self._removed.pop(entry["key"], None)
                if back is not None:
                    # 목록에서 뺐던 사진입니다. 간직해 둔 상태를 그 번호 그대로 목록 끝에 되살립니다(검증 U-09).
                    # 한 번도 읽지 않은 사진이면 뺄 때의 해상도 대신 지금 파일의 해상도를 씁니다(검증 V2-01).
                    self._refresh_unread(back, file_info, res_err)
                    # 분석 전 사진은 지금 레시피·지금 표본색을 따릅니다(DESIGN_P5 2.2.1, N-02)
                    if not self._follow_current_recipe(back):
                        self._match_current_samples(back)
                    self.images[back.id] = back
                    added.append(back.brief(self.current_id))
                    restored.append(back.id)
                    continue
                self._serial += 1
                img = ImageState("p%d" % self._serial, entry, file_info, res_err)
                img.settings = self.default_settings()
                self.images[img.id] = img
                added.append(img.brief(self.current_id))
            listing = [img.brief(self.current_id) for img in self.images.values()]
            # 이미 열린 사진은 화면이 그 사진으로 옮겨 가 새로 읽을 수 있게 번호를 함께 보냅니다(검증 U-02).
            by_key = {img.key: img.id for img in self.images.values()}
            for i, item in enumerate(skipped):
                if item.get("code") == "already_open":
                    found_id = by_key.get(same_file_key(item.get("path") or ""))
                    if found_id is not None:
                        skipped[i] = dict(item, image_id=found_id)
        if not added:
            errors = [s for s in skipped if s["code"] not in ("already_open", "duplicate", "hidden", "subfolder")]
            if errors:
                first = errors[0]
                status = 404 if all(s["code"] == "not_found" for s in errors) else 400
                raise SessionError(first["code"], first["reason"], first["advice"], status,
                                   extra={"added": [], "skipped": skipped})
        return {"added": added, "skipped": skipped, "images": listing, "restored": restored}

    def remove_image(self, image_id):
        """POST /api/images/<id>/remove: 사진을 목록에서 뺍니다(검증 U-09). 원본 파일은 건드리지 않습니다.

        뺀 사진은 GET /api/state 의 목록과 내보내기 대상에서 빠집니다. 그 사진의 상태(분석 결과 보관본, 내가 뺀 물체,
        되돌리기 기록, 축척, 설정)는 프로그램을 끌 때까지 간직하고, 같은 경로를 다시 열면(open_paths) 되살립니다.
        지금 보는 사진이면 메모리의 원본·피라미드를 버리고 지금 보는 사진을 비웁니다.
        그 사진의 분석을 기다리는 중이면 SessionError(409, 'busy'), 읽기 작업이 돌거나 기다리는 중이면
        SessionError(409, 'busy_load')를 냅니다. 내보내기 작업은 시작할 때 사진의 사본을 떠 두므로 막지 않습니다.
        돌려주는 값: {'removed': {'id', 'name', 'folder'}, 'images': [사진 요약], 'current': 지금 보는 사진 번호 또는
                     None, 'next_id': 뺀 자리 다음 사진의 번호(읽지 못한 사진은 건너뜀. 뒤에 없으면 앞쪽에서 가장
                     가까운 사진, 그것도 없으면 None)}
        """
        with self.lock:
            self._check_no_batch()            # 모두 분석 중에는 받지 않음(DESIGN_P7 2.6)
            img = self._img(image_id)
            self._check_idle(img)
            if self.jobs.active_for(image_id):
                raise _err("busy_load", 409)
            ids = list(self.images)
            at = ids.index(image_id)
            del self.images[image_id]
            if self._cache is not None and self._cache["id"] == image_id:
                self._cache = None                # 픽셀과 피라미드는 간직하지 않습니다(다시 열 때 파일에서 읽음)
            if self.current_id == image_id:
                self.current_id = None
            self._removed[img.key] = img
            near = ids[at + 1:] + ids[:at][::-1]
            next_id = next((i for i in near if self.images[i].status() != "failed"), None)
            return {"removed": {"id": img.id, "name": img.name, "folder": img.folder},
                    "images": [other.brief(self.current_id) for other in self.images.values()],
                    "current": self.current_id, "next_id": next_id}

    # -- 사진 준비(읽기 작업) ---------------------------------------------------

    def _read_rgb(self, path, name):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                rgb = engine.read_image(path)
            except engine.ImageNotFoundError as e:
                message, advice = TEXT["not_found_path"]
                raise JobError("not_found", message, advice, names=[name], detail=str(e)) from None
            except engine.ImageReadError as e:
                if is_memory_error(e):
                    # OpenCV 가 사진을 풀다 메모리를 얻지 못한 것은 '읽지 못하는 파일'이 아닙니다(검증 SEC-04).
                    raise MemoryError(str(e)) from e
                message, advice = TEXT["unreadable"]
                raise JobError("unreadable", message, advice, names=[name], detail=str(e)) from None
            except OSError as e:
                message, advice = TEXT["file_locked"]
                raise JobError("file_locked", message, advice, names=[name], detail=str(e)) from None
        notes = [str(w.message) for w in caught if issubclass(w.category, engine.ImageValueChangeWarning)]
        return rgb, notes

    @staticmethod
    def _file_digest(path, name):
        try:
            return sha256_file(path), os.path.getsize(path)
        except OSError as e:
            message, advice = TEXT["file_locked"]
            raise JobError("file_locked", message, advice, names=[name], detail=str(e)) from None

    @staticmethod
    def _file_stamp(path):
        """파일의 (크기, 고친 시각 ns). 읽지 못하면 None."""
        try:
            st = os.stat(path)
        except OSError:
            return None
        return (int(st.st_size), int(st.st_mtime_ns))

    def _source_changed(self, path, digest, stamp):
        """지금 보는 사진의 원본 파일이 읽은 뒤에 바뀌었는지 봅니다(검증 U-02).

        크기·고친 시각이 읽은 때와 같으면 바뀌지 않은 것으로 봅니다(큰 파일의 SHA-256 을 분석 때마다 세지 않음).
        다르면 SHA-256 을 다시 세어 내용이 달라졌을 때만 참입니다. 파일을 읽지 못하면 거짓입니다(메모리에 있는
        사진으로 분석은 할 수 있고, 내보낼 때 원본 확인에서 알립니다).
        """
        if digest is None:
            return False
        now = self._file_stamp(path)
        if now is None or (stamp is not None and now == stamp):
            return False
        try:
            return sha256_file(path) != digest
        except OSError:
            return False

    def request_load(self, image_id, reload=False):
        """POST /api/images/<id>/load: 사진을 읽어 지금 보는 사진으로 만드는 작업. 돌려주는 값: {'job_id'}.

        reload 가 참이면 지금 보는 사진이어도 파일을 다시 읽습니다(검증 U-02: 연 뒤에 파일이 바뀌었을 때 화면의
        [다시 읽기]). 내용이 바뀌었으면 앞 분석·기록을 지우고 작업 결과의 'notice' 에 CHANGED_NOTICE 를 담습니다.
        분석 중인 사진은 다시 읽지 않습니다(SessionError 409 'busy').
        """
        with self.lock:
            img = self._img(image_id)
            if reload:
                # [다시 읽기]는 파일이 바뀌었으면 분석·기록을 지우므로 모두 분석 중에는 받지 않습니다(DESIGN_P7 2.6, S-01)
                self._check_no_batch()
                self._check_idle(img)
            job_id = self.jobs.submit("load", lambda report: self._load_work(image_id, report, reload=reload),
                                      image_id=image_id, steps=3)
            return {"job_id": job_id, "image_id": image_id}

    def _load_result(self, img, notice):
        return {"image_id": img.id, "version": img.version, "status": img.status(),
                "width": img.shape[1], "height": img.shape[0], "levels": pyramid_info(self._cache["levels"]),
                "tile_size": TILE_SIZE, "tile_version": img.sha256[:16], "sha256": img.sha256,
                "read_notes": list(img.read_notes), "notice": notice}

    def _refresh_unread(self, img, file_info, res_err):
        """잠금 안에서 부릅니다. 한 번도 읽지 않은 사진(sha256 이 None: 읽기 전이거나 읽기에 실패함)의 파일 해상도를
        지금 파일의 값(file_info, res_err: _read_resolution 의 값)으로 바꿉니다(검증 V2-01).

        읽은 적이 없으니 SHA-256 으로 '바뀐 사진'인지 볼 수 없습니다. 그래서 연 때 읽어 둔 해상도로 mm 값을 내지 않게
        여기서 견줍니다. 축척은 _rebase_scale 의 규칙으로 맞춥니다(사용자가 정한 값은 그대로, 파일에서 온 값만 새로).
        되돌리기 기록과 기다리는 분석 요청에 든 축척도 같은 규칙으로 맞춥니다(되돌려도 옛 dpi 로 돌아가지 않게).
        읽은 적이 있는 사진은 건드리지 않습니다(_load_work 가 SHA-256 으로 보고 _reset_changed 로 새로 읽습니다).
        돌려주는 값: 바뀐 것이 있으면 True."""
        if img.sha256 is not None or (file_info == img.file_info and res_err == img.resolution_error):
            return False
        old = img.file_info
        img.file_info, img.resolution_error = file_info, res_err
        img.scale = _rebase_scale(img.scale, old, file_info)
        for entry in img.undo + img.redo:
            for side in ("before", "after"):
                snap = entry.get(side)
                if snap and snap.get("scale") is not None:
                    snap["scale"] = _rebase_scale(snap["scale"], old, file_info)
        if img.pending is not None:
            img.pending["scale"] = _rebase_scale(img.pending["scale"], old, file_info)
        img.version += 1
        return True

    def _reset_changed(self, img):
        """연 뒤에 파일이 바뀌었을 때: 앞 분석·기록을 지우고 파일 해상도부터 다시 봅니다."""
        img.analysis = None
        img.archives = {}
        img.undo = []
        img.redo = []
        img.user_excluded = set()
        img.file_info, img.resolution_error = self._read_resolution(img.path)
        img.scale = initial_scale(img.file_info)
        # Phase 6(설계 3.9): 영역 관련 상태도 처음 값으로. 옛 파일(이름에 옛 SHA)은 덮어쓰지 않습니다
        img.regions = []
        img.region_serial = 0
        img.parts_cache = None
        img.part_source = None
        img.region_file = None
        img.region_file_owned = False
        img.region_file_backup = False

    def _load_work(self, image_id, report, reload=False):
        report(1)
        with self.lock:
            img = self._img_job(image_id)
            if self._is_current(img) and not reload:
                return self._load_result(img, "")
            path, name = img.path, img.name
            first = img.sha256 is None    # 한 번도 읽지 않은 사진: 연 때 읽어 둔 해상도가 지금 파일과 같은지 봅니다
            self._cache = None            # 앞 사진의 원본·피라미드를 먼저 버려 최대 메모리를 줄입니다
            self.current_id = None
        try:
            stamp = self._file_stamp(path)
            rgb, notes = self._read_rgb(path, name)
            digest, size = self._file_digest(path, name)
            # 해상도는 머리만 읽으므로 큰 파일에서도 빠릅니다(검증 V2-01: 목록에 둔 채 읽기 전에 dpi 를 바꿔 저장한 경우)
            resolution = self._read_resolution(path) if first else None
            if stamp != self._file_stamp(path):
                stamp = None                  # 읽는 사이에 바뀌었으면 다음 확인 때 SHA-256 으로 봅니다
        except JobError as e:
            with self.lock:
                img.error = e.as_dict()
                img.version += 1
            raise
        levels = build_pyramid(rgb)
        with self.lock:
            notice = ""
            if img.sha256 is not None and img.sha256 != digest:
                self._reset_changed(img)
                notice = CHANGED_NOTICE % img.name
            elif resolution is not None:
                self._refresh_unread(img, *resolution)
            changed = img.sha256 != digest or img.error is not None
            new_sha = img.sha256 != digest
            img.sha256 = digest
            if new_sha:
                img.shape = (int(rgb.shape[0]), int(rgb.shape[1]))
                self._attach_region_file(img)        # Phase 6 설계 3.12
            img.size_bytes = size
            img.file_stamp = stamp
            img.shape = (int(rgb.shape[0]), int(rgb.shape[1]))
            img.read_notes = notes
            img.error = None
            if changed:
                img.version += 1
            self._cache = {"id": img.id, "rgb": rgb, "levels": levels, "labels": None, "labels_aid": None}
            self.current_id = img.id
            return self._load_result(img, notice)

    def tile(self, image_id, level, tx, ty):
        """타일 JPEG 바이트. 지금 보는 사진이 아니면 SessionError(409), 범위 밖이면 viewer.TileRangeError."""
        with self.lock:
            img = self._img(image_id)
            if not self._is_current(img):
                raise _err("not_loaded", 409)
            levels = self._cache["levels"]
        return tile_jpeg(levels, level, tx, ty)

    # -- 축척 ----------------------------------------------------------------

    def _validate_settings(self, settings, mm_per_px, overflow_code="bad_settings"):
        """설정과 축척을 엔진 규칙으로 확인합니다. 최소 면적의 px 문턱도 미리 세어 봅니다(셈이 넘치면
        overflow_code 로 SessionError). 상태를 바꾸기 전에 부릅니다."""
        given = settings["given"]
        eng = self._engine_of(settings)          # 그 사진 설정의 레시피(DESIGN_P5 2.1)
        try:
            engine.resolve_settings(eng, given, mm_per_px)
        except ValueError as e:
            if given.get("min_area_mm2") is not None and mm_per_px is None:
                raise _err("min_area_needs_scale", detail=str(e)) from None
            raise _err("bad_settings", detail=str(e)) from None
        try:
            engine.min_area_preview(eng, given, mm_per_px)
        except ArithmeticError as e:
            raise _err(overflow_code, detail="%s: %s" % (type(e).__name__, e)) from None

    def set_scale(self, image_id, body):
        """PUT /api/images/<id>/scale. body: build_scale 의 설명 + 'base_version'.

        분석하기 전이면 바로 바꾸고 기록에 '축척 바꾸기'를 넣습니다. 분석한 뒤면 새 축척으로 다시 분석하는 작업을 넣고
        (최소 면적의 px 문턱이 바뀌므로) 작업이 끝날 때 축척과 결과를 함께 바꿉니다(되돌리기 한 단계).
        돌려주는 값: {'image_id', 'version', 'status', 'scale', 'warnings', 'job_id'(다시 분석할 때만, 아니면 None),
                     'history', 'min_area', 'thin'(새 축척으로 본 까락·지경 제거 보기, _thin_view. SG 화면 단계 A)}
        """
        with self.lock:
            self._check_no_batch()            # 모두 분석 중에는 받지 않음(DESIGN_P7 2.6)
            img = self._img(image_id)
            self._check_version(img, body.get("base_version"))
            new = build_scale(body, img.file_info, size_px=_shape_size(img))
            pend = img.pending
            settings = copy.deepcopy(pend["settings"] if pend else img.settings)
            self._validate_settings(settings, new["mm_per_px"], overflow_code="bad_scale")
            # 응답에 쓸 값을 상태를 바꾸기 전에 셉니다(바꾼 뒤에 실패해 상태가 깨진 채 남지 않게, 검증 V4-08)
            min_area = self._min_area_view(settings, new["mm_per_px"])
            thin = self._thin_view(settings, new["mm_per_px"])
            warnings_out = scale_warnings(new)
            job_id = None
            if img.analysis is not None or pend is not None:
                if not _same_scale(new, img.scale):
                    job_id = self._submit_analysis(img, "scale", new, settings)
                elif pend is not None:
                    job_id = self._submit_analysis(img, "analysis", new, settings)
            elif not _same_scale(new, img.scale):
                before = img.snapshot()
                img.scale = new
                self._push(img, {"kind": "scale", "text": "축척 바꾸기", "before": before, "after": img.snapshot()})
                img.version += 1
            return {"image_id": img.id, "version": img.version, "status": img.status(), "scale": copy.deepcopy(new),
                    "warnings": warnings_out, "job_id": job_id, "history": img.history(), "min_area": min_area,
                    "thin": thin}

    def apply_scale_to_folder(self, image_id, base_version=None):
        """POST /api/images/<id>/scale/apply-folder: 이 사진의 축척을 같은 폴더의 다른 열린 사진에 적용합니다.

        base_version(이 사진의 판 번호)은 다른 편집 요청과 같이 꼭 있어야 합니다. 없거나 정수가 아니면
        SessionError(400, 'no_version'), 다르면 409 'version_conflict' 입니다(검증 SEC-09).
        사진마다 기록('축척 바꾸기(같은 폴더에 적용)')에 넣습니다. 이미 분석한 사진은 '다시 분석 필요'(stale)가 됩니다.
        돌려주는 값: {'applied': 적용한 장 수, 'needs_reanalysis': 다시 분석이 필요한 장 수, 'images': [사진 요약],
                     'skipped': [{'id', 'name', 'code', 'reason', 'advice'}]}
        이 사진의 축척이 용지이면(Phase 9 갈래 S) 'paper_ratio'(적용한 사진 가운데 비가 용지와 1 % 넘게 달라 '주의'가 붙은
        장 수)를 더합니다. 다른 축척의 답은 예전과 같습니다.
        """
        with self.lock:
            self._check_no_batch()            # 모두 분석 중에는 받지 않음(DESIGN_P7 2.6)
            src = self._img(image_id)
            self._check_version(src, base_version)
            targets = [i for i in self.images.values() if i.id != src.id and i.folder_key == src.folder_key]
            for i in [src] + targets:
                self._check_idle(i)
            applied, skipped = [], []
            needs = 0
            ratio = 0
            for t in targets:
                if src.scale.get("method") == "paper":
                    # 용지 축척은 용지 크기를 옮기고 사진마다 자기 짧은 변으로 mm/px 를 셉니다(Phase 9 갈래 S 설계 4).
                    # 비가 다른 사진에는 paper_ratio '주의'가 붙습니다(scale_warnings)
                    new = _paper_scale(t.file_info, src.scale["paper_mm"], "folder", size_px=_shape_size(t),
                                       applied_from=src.name)
                    if new is None:
                        code = "paper_no_size" if (_shape_size(t) or _size_px_of(t.file_info)) is None else "bad_scale"
                        message, advice = TEXT[code] if code == "paper_no_size" else PAPER_RANGE_TEXT["paper_px"]
                        skipped.append({"id": t.id, "name": t.name, "code": code, "reason": message, "advice": advice})
                        continue
                else:
                    new = copy.deepcopy(src.scale)
                    own = _base_scale(t.file_info)
                    new.update({"file": own["file"], "raw": own["raw"], "raw_unit": own["raw_unit"],
                                "from": "folder" if new["method"] != "none" else "none",
                                "applied_from": src.name})
                    if new["method"] != "none":
                        new["source"] = "%s · '%s'에서 가져옴" % (src.scale.get("source", ""), src.name)
                    camera = camera_warnings(src.scale)
                    if camera:
                        # Phase 9b F1 (다): 카메라가 적은 EXIF dpi 를 옮긴 축척에도 그 '주의'를 남깁니다(camera_warnings)
                        new["exif_camera"] = camera[0]["details"]["exif_camera"]
                try:
                    self._validate_settings(t.settings, new["mm_per_px"])
                except SessionError as e:
                    skipped.append({"id": t.id, "name": t.name, "code": e.code, "reason": e.message,
                                    "advice": e.advice})
                    continue
                if _same_scale(new, t.scale):
                    continue
                before = t.snapshot()
                t.scale = new
                self._push(t, {"kind": "scale", "text": "축척 바꾸기(같은 폴더에 적용)", "before": before,
                               "after": t.snapshot()})
                t.version += 1
                if t.status() == "stale":
                    needs += 1
                if any(w["code"] == "paper_ratio" for w in paper_warnings(new)):
                    ratio += 1
                applied.append(t.brief(self.current_id))
            out = {"applied": len(applied), "needs_reanalysis": needs, "images": applied, "skipped": skipped}
            if src.scale.get("method") == "paper":
                out["paper_ratio"] = ratio
            return out

    # -- 분석 ----------------------------------------------------------------

    def _parse_threshold(self, body, current):
        recipe = self._recipe_of(current)
        if _is_samples_recipe(recipe):
            # 표본색 레시피: method·value 는 없거나 'samples'·null 이어야 합니다(DESIGN_P5 3.4)
            method = body.get("method", SAMPLES_METHOD)
            value = body.get("value", None)
            if method != SAMPLES_METHOD or value is not None:
                raise _err("bad_threshold", detail="method: %r, value: %r" % (method, value))
            return SAMPLES_METHOD, None
        method = body.get("method", current["method"])
        value = body.get("value", current["value"] if method == current["method"] else None)
        if method not in recipe["segmentation"]["methods"]:
            raise _err("bad_threshold", detail="method: %r" % (method,))
        if method == "manual":
            try:
                value = _number(value)
            except (TypeError, ValueError):
                raise _err("bad_manual_value", detail="value: %r" % (value,)) from None
            if value < 0:
                raise _err("bad_manual_value", detail="value: %r" % (value,))
        else:
            value = None
        return method, value

    def _parse_settings(self, raw, current, reset=False):
        """분석 요청의 settings → 쓸 설정(given) dict.

        보낸 키만 지금 값(current['given']) 위에 덮어씁니다. 빠진 키는 지금 값 그대로입니다(검증 V4-02).
        최소 면적은 단위가 둘(min_area_px, min_area_mm2)이고 엔진이 둘을 함께 받지 않으므로, 둘 가운데 하나를 보내면
        지금 값의 두 키를 모두 지운 뒤 보낸 것을 씁니다. reset 이 참이면 지금 값 대신 레시피 설정에서 시작합니다
        (레시피 기본값으로 되돌리기. settings 를 함께 보내면 그 위에 덮어씀).
        까락·지경 제거(SG 화면 단계 A): 'thin_iterations' 는 JSON 정수 0~engine.THIN_MAX_ITERATIONS(15)만 받습니다
        (true·false, 4.0 같은 실수, '4' 같은 글자, null 은 'bad_thin'). 'thin_kernel' 은 'disk'(원형)나 'rect'(정사각형)만
        받습니다(그 밖은 'bad_thin_kernel'). 엔진 규칙(pipeline._check_thin_iterations·_check_thin_kernel)과 같습니다.
        """
        if raw is None:
            raw = {}
        if not isinstance(raw, dict):
            raise _err("bad_settings", detail="settings: %r" % (raw,))
        base = self._recipe_of(current).get("settings") if reset else current["given"]
        given = dict(base or {})
        if "min_area_px" in raw or "min_area_mm2" in raw:
            given.pop("min_area_px", None)
            given.pop("min_area_mm2", None)
        for key, value in raw.items():
            if key not in engine.SETTING_KEYS:
                raise _err("bad_settings", detail="모르는 설정 이름: %r" % (key,))
            if key in ("split", "fill", "exclude_edges"):
                if not isinstance(value, bool):
                    raise _err("bad_settings", detail="%s: %r" % (key, value))
            elif key == "thin_iterations":
                # 숫자 칸이지만 정수만 받습니다. _number 로 바꾸면 4.0 이 엔진에서 거절되어 '분리 설정' 오류가 됩니다.
                if (isinstance(value, bool) or not isinstance(value, int)
                        or not 0 <= value <= engine.THIN_MAX_ITERATIONS):
                    raise _err("bad_thin", detail="%s: %r" % (key, value))
                value = int(value)
            elif key == "thin_kernel":
                # 글자 값 설정입니다. 숫자 설정처럼 _number 로 바꾸지 않습니다.
                if not isinstance(value, str) or value not in engine.THIN_KERNELS:
                    raise _err("bad_thin_kernel", detail="%s: %r" % (key, value))
            elif value is not None:
                # 숫자 설정은 최소 면적 둘(min_area_px, min_area_mm2)입니다. 어느 칸인지 적어 알립니다(검증 U-10).
                code = "bad_min_area" if key in ("min_area_px", "min_area_mm2") else "bad_settings"
                try:
                    v = _number(value)
                except (TypeError, ValueError):
                    raise _err(code, detail="%s: %r" % (key, value)) from None
                if v < 0:
                    raise _err(code, detail="%s: %r" % (key, value))
                value = int(v) if isinstance(value, int) else v
            given[key] = value
        return given

    def _memory_warnings(self, img):
        return self._memory_warnings_for(img.shape)

    def _memory_warnings_for(self, shape):
        """사진 크기 (세로, 가로, …) 로 셈한 메모리 주의 목록(DESIGN_P7 2.4 (가)·2.5, C-09). shape 가 None 이면 빈 목록."""
        if shape is None:
            return []
        need = int(shape[0]) * int(shape[1]) * MEMORY_BYTES_PER_PIXEL
        try:
            avail = self.memory_probe()
        except Exception:                    # 메모리를 재지 못해도 분석은 막지 않습니다
            avail = None
        if avail is None or need <= avail:
            return []
        return [_notice("memory_low", "warning", "남은 메모리가 분석에 필요한 양보다 적어 보입니다.",
                        "다른 프로그램을 닫은 뒤 분석해 주십시오.", banner="메모리가 모자랄 수 있습니다",
                        details={"need_bytes": need, "available_bytes": int(avail)})]

    def request_analysis(self, image_id, body):
        """POST /api/images/<id>/analyze. body: {'method', 'value'(수동만), 'settings', 'base_version'}.

        method 는 레시피의 segmentation.methods('otsu', 'triangle', 'manual'), settings 는 엔진 SETTING_KEYS 의
        일부(split, fill, exclude_edges: bool, min_area_px·min_area_mm2: 0 이상의 수 또는 null, thin_iterations: 정수
        0~15, thin_kernel: 'disk'|'rect'. 엔진 규칙 그대로. 까락·지경 제거 두 키는 _parse_settings 를 보십시오).
        method·settings 를 빼면 지금 값(기다리는 분석이 있으면 그 요청의 값)을 씁니다. settings 는 보낸 키만 지금 값
        위에 덮어쓰고, 빠진 키는 지금 값 그대로입니다. 최소 면적은 두 키 가운데 하나를 보내면 그 값만 씁니다
        (다른 단위의 지금 값은 지움). 값(null 포함)의 뜻은 엔진 resolve_settings 규칙 그대로입니다.
        'reset_settings': true 를 함께 보내면 레시피 기본값에서 시작합니다(settings 를 보내면 그 위에 덮어씀).
        기다리는 분석이 있으면 그것을 밀어냅니다(마지막 것만 계산).
        돌려주는 값: {'job_id', 'image_id', 'version', 'warnings'(남은 메모리가 모자라 보이면 '주의' 하나)}
        """
        with self.lock:
            self._check_no_batch()            # 모두 분석 중에는 받지 않음(DESIGN_P7 2.6)
            img = self._img(image_id)
            self._check_version(img, body.get("base_version"))
            pend = img.pending
            current = pend["settings"] if pend else img.settings
            method, value = self._parse_threshold(body, current)
            if _is_samples_recipe(self._recipe_of(current)):
                missing = self._missing_for(self._recipe_of(current), current, self._img_source(img, current))
                if _no_category(current.get("samples") or []):
                    raise _err("no_category", extra={"missing": missing})
                if missing:
                    raise _err("samples_missing", args=(", ".join(missing),), extra={"missing": missing})
            reset = body.get("reset_settings", False)
            if not isinstance(reset, bool):
                raise _err("bad_settings", detail="reset_settings: %r" % (reset,))
            raw = body.get("settings")
            origin = None
            if "min_area_suggestion" in body:
                # [제안 값으로 다시 분석](Phase 11 P11-E): 지금 결과의 many_small_objects 제안 값을 최소 면적으로 씁니다
                raw, origin = self._min_area_suggestion(img, body, raw)
            given = self._parse_settings(raw, current, reset=reset)
            scale = copy.deepcopy(pend["scale"] if pend else img.scale)
            # 지금 설정의 깊은 사본 위에 method·value·given 만 덮어씁니다(recipe·samples 이어받기, DESIGN_P5 2.2.1)
            settings = copy.deepcopy(current)
            settings.update({"method": method, "value": value, "given": given})
            if origin is not None:
                settings["min_area_origin"] = origin
            elif reset or (isinstance(raw, dict) and ("min_area_px" in raw or "min_area_mm2" in raw)):
                # 최소 면적을 사용자가 다시 정했거나 기본값으로 되돌렸으면 제안 기록을 지웁니다(P11-H: 쓴 값의 출처만 남김)
                settings.pop("min_area_origin", None)
            self._validate_settings(settings, scale["mm_per_px"])
            kind = "scale" if not _same_scale(scale, img.scale) else "analysis"
            job_id = self._submit_analysis(img, kind, scale, settings)
            return {"job_id": job_id, "image_id": img.id, "version": img.version,
                    "warnings": self._memory_warnings(img)}

    def _min_area_suggestion(self, img, body, raw):
        """잠금 안. 분석 요청의 'min_area_suggestion': true(P11-E) → (settings 원본에 제안 값을 넣은 새 dict, 기록 dict).

        제안 값은 지금 결과(img.analysis)의 many_small_objects 알림 details 에 있는 값입니다(엔진 suggested_min_area).
        축척이 있으면 mm² 값, 없으면 px 값을 씁니다. 그 결과를 낸 뒤 축척이 바뀌었거나 기다리는 분석이 있으면(값의 뜻이
        달라짐) 400 'no_min_area_suggestion' 입니다. 함께 보낸 settings 의 다른 키는 그대로 쓰고 최소 면적 키는 이 값으로
        바꿉니다. 기록은 engine.min_area_suggestion_record 에 값을 낸 사진 이름('image')을 더한 것입니다."""
        flag = body.get("min_area_suggestion")
        if flag is not True:
            raise _err("bad_settings", detail="min_area_suggestion: %r" % (flag,))
        if raw is None:
            raw = {}
        if not isinstance(raw, dict):
            raise _err("bad_settings", detail="settings: %r" % (raw,))
        details = None
        if img.pending is None and img.analysis is not None:
            arch = img.archives[img.analysis]
            if _same_scale(arch["scale"], img.scale):
                for w in arch["result"].get("warnings") or []:
                    d = w.get("details") or {}
                    if w.get("code") == "many_small_objects" and d.get("suggested_min_area_px") is not None:
                        details = d
                        break
        if details is None:
            raise _err("no_min_area_suggestion")
        raw = {k: v for k, v in raw.items() if k not in ("min_area_px", "min_area_mm2")}
        if details.get("suggested_min_area_mm2") is not None:
            raw["min_area_mm2"] = details["suggested_min_area_mm2"]
        else:
            raw["min_area_px"] = details["suggested_min_area_px"]
        record = engine.min_area_suggestion_record(details)
        record["image"] = img.name
        return raw, record

    def _submit_analysis(self, img, kind, scale, settings):
        """잠금 안에서 부릅니다. 기다리는 분석이 있으면 이 작업이 밀어냅니다."""
        # 작업 번호는 submit 이 돌려준 뒤에야 압니다. 일꾼이 그 전에 작업을 집을 수 있으므로 번호는 holder 에 두고
        # _analysis_work 가 잠금을 쥔 뒤에 읽습니다(이 함수는 잠금 안에서 불리므로 그때는 늘 적혀 있음). 드물게 나던
        # KeyError: 'id'('처리 중에 뜻밖의 오류가 났습니다.')와 '분석 중'으로 남는 사진을 막습니다(2026-12-20, 백업 가지 c0c2889 를 옮김)
        holder = {}
        job_id = self.jobs.submit("analyze", lambda report: self._analysis_work(img.id, holder, report),
                                  image_id=img.id, steps=3)
        holder["id"] = job_id
        img.pending = {"job_id": job_id, "kind": kind, "scale": copy.deepcopy(scale),
                       "settings": copy.deepcopy(settings)}
        return job_id

    def _still_mine(self, img, job_id):
        if img.pending is None or img.pending["job_id"] != job_id:
            raise Superseded()

    def _labels_of(self, img, aid):
        """보관본 aid 의 라벨(int32)을 압축본에서 풀어 돌려줍니다. 지금은 부르는 곳이 없습니다.

        분석이 끝난 뒤 라벨을 캐시(_cache['labels'])에 두지 않으므로(검증 R-05) 캐시 쪽 가지는 늘 비어 있습니다.
        캐시의 'labels'·'labels_aid' 키는 꼴을 맞추려고 None 으로 남겨 둡니다."""
        if self._is_current(img) and self._cache.get("labels_aid") == aid and self._cache.get("labels") is not None:
            return self._cache["labels"]
        return unpack_labels(img.archives[aid]["packed"])

    def _analysis_work(self, image_id, holder, report):
        """분석 작업의 몸통(일꾼 스레드). holder['id'] 는 _submit_analysis 가 잠금 안에서 적으므로 잠금을 쥔 뒤에 읽습니다."""
        with self.lock:
            job_id = holder["id"]
            img = self._img_job(image_id)
            self._still_mine(img, job_id)
        try:
            return self._analysis_steps(img, job_id, report)
        except Superseded:
            raise
        except BaseException:
            with self.lock:
                if img.pending is not None and img.pending["job_id"] == job_id:
                    img.pending = None
            raise

    def _analysis_steps(self, img, job_id, report):
        with self.lock:
            pend = copy.deepcopy(img.pending)
            # 분석에 쓰는 레시피의 깊은 사본(보관본에 둠. 내 레시피를 나중에 덮어써도 지난 분석은 그대로, DESIGN_P5 2.1)
            recipe = copy.deepcopy(self._recipe_of(pend["settings"]))
            eng_samples = self._engine_samples(pend["settings"])
            rgb = self._cache["rgb"] if self._is_current(img) else None
            if self._is_current(img):
                # 앞 분석의 라벨(int32)을 엔진이 도는 동안 쥐고 있지 않습니다. 같은 라벨인지는 압축본으로 봅니다
                # (검증 SEC-10). 분석이 끝난 뒤에도 캐시에 다시 넣지 않습니다(검증 R-05).
                self._cache["labels"] = None
                self._cache["labels_aid"] = None
            path, name, digest, stamp = img.path, img.name, img.sha256, img.file_stamp
            regions_now = list(img.regions)          # 분석 중에는 /regions 가 409 busy 라 바뀌지 않습니다
        fresh = None
        if rgb is not None and self._source_changed(path, digest, stamp):
            # 메모리에 있는 사진은 바뀌기 전의 것입니다. 그대로 분석하면 내보낼 때에야 막힙니다(검증 U-02).
            message, advice = TEXT["source_changed"]
            raise JobError("source_changed", message % name, advice, names=[name], extra={"image_ids": [img.id]})
        if rgb is None:
            report(1)
            rgb, notes = self._read_rgb(path, name)
            now, size = self._file_digest(path, name)
            if digest is not None and now != digest:
                message, advice = TEXT["source_changed"]
                raise JobError("source_changed", message % name, advice, names=[name],
                               extra={"image_ids": [img.id]})
            fresh = {"sha256": now, "size_bytes": size, "read_notes": notes,
                     "shape": (int(rgb.shape[0]), int(rgb.shape[1]))}
        with self.lock:
            self._still_mine(img, job_id)
        suggest = None
        if pend.get("suggest_each"):
            # 모두 분석의 '사진마다 표본 자동 찍기'(Phase 11 P11-G): 이 사진에서 점을 고릅니다. 고르면 이 사진의 표본으로,
            # 못 고르면 틀 표본 그대로 분석하고 실패를 보관본에 적습니다(화면 '주의', 분석조건.json 의 sample_suggestion)
            found = engine.suggest_samples(rgb)
            if found["ok"]:
                # 틀 사진의 표본색과 대조합니다(재수정 1차, 독립 검증 V11a-P11V-E1·E2). 낟알 아닌 물체(글자·카드·티끌)나
                # 다른 색 낟알에 점이 놓인 사진은 '찍지 못함'(grain_mismatch)으로 보고 틀 표본으로 분석합니다.
                # 재수정 2차(독립 재확인 R11-1-N1·V11c-P11V-04): 틀 사진에서 자동으로 찍은 점의 임계값 T' 도 넘깁니다.
                # 흰·파란 바탕 틀의 글자·티끌·카드·흑미와 낟알 없이 라벨만 찍힌 사진을 이것으로 가릅니다.
                # 재수정 3차(독립 재확인 R11-2-N2): 틀의 점을 손으로 찍었으면(자동 기록 없음) T' 를 틀 사진에서 규칙을 돌려
                # 얻은 임계값으로 채웁니다(일괄마다 한 번). 예전에는 T' = 0 으로 보아 짙은 종이 틀에서 같은 낟알의 회색 종이
                # 사진을 '찍지 못함'으로 돌렸습니다.
                tpl = pend["settings"].get("samples") or []
                bg_tpl = [p["rgb"] for c in tpl if c.get("background") for p in c.get("points") or []]
                gr_tpl = [p["rgb"] for c in tpl if not c.get("background") for p in c.get("points") or []]
                # 재수정 3.1(독립 검증 V3b-F2): 손으로 찍은 틀이면 틀 사진의 규칙 점 색 가운데 손 표본으로 분류해 같은 쪽에
                # 드는 것도 대조 기준색에 더합니다(engine.suggest_template_reference). 손 점이 낟알 가장자리에 놓이면 그 색
                # 하나와만 견줘 같은 낟알 사진이 많이 '찍지 못함'이 됐습니다.
                t_tpl = template_suggest_threshold(tpl)
                if t_tpl is None and bg_tpl and gr_tpl:
                    tpl_found = self._batch_template_suggestion(pend.get("batch_id"), img.id, rgb)
                    if tpl_found is not None:
                        t_tpl = tpl_found["threshold"]
                        bg_tpl, gr_tpl = engine.suggest_template_reference(tpl_found, bg_tpl, gr_tpl)
                check = engine.suggest_template_check(found, bg_tpl, gr_tpl, template_threshold=t_tpl)
                if not check["ok"]:
                    found = dict(found, ok=False, reason_code=check["code"],
                                 reason=engine.SUGGEST_FAIL_TEXT[check["code"]])
            if found["ok"]:
                pend["settings"]["samples"] = self._suggested_samples(recipe, found, img.name, img.id)
                eng_samples = self._engine_samples_of(recipe, pend["settings"])
                suggest = {"mode": "each", "ok": True}
            else:
                suggest = {"mode": "each", "ok": False, "code": found["reason_code"],
                           "reason": engine.SUGGEST_FAIL_TEXT.get(found["reason_code"], found["reason"])}
                with self.lock:
                    b = self.batches.get(pend.get("batch_id"))
                    tf = b.template_from if b is not None else None
                suggest["template_image"] = tf["name"] if tf else ""
            with self.lock:
                self._still_mine(img, job_id)
        report(2)
        settings = pend["settings"]
        eng = recipe["engine_recipe"]
        try:
            if eng_samples is not None:
                # 표본색 레시피(DESIGN_P5 3.4): dict 의 넣는 순서 = 범주 순서
                samples_arg, background, with_color = eng_samples
                res = engine.analyze_image(rgb, samples=samples_arg, mm_per_px=pend["scale"]["mm_per_px"],
                                           recipe=eng, settings=dict(settings["given"]), background=background,
                                           with_color=with_color)
            else:
                auto = {"method": settings["method"]}
                if settings["method"] == "manual":
                    auto["value"] = settings["value"]
                # 평균 색을 내는 자동 임계값 레시피만 with_color 를 넘깁니다(없으면 지금과 글자까지 같은 부르기)
                extra = {"with_color": True} if recipe.get("with_color") else {}
                res = engine.analyze_image(rgb, auto=auto, mm_per_px=pend["scale"]["mm_per_px"],
                                           recipe=eng, settings=dict(settings["given"]), **extra)
        except ValueError as e:
            message, advice = TEXT["bad_settings"]
            raise JobError("bad_settings", message, advice, detail=str(e)) from None
        del rgb
        report(3)
        labels = res.pop("labels")
        cat = res.pop("category_labels", None)
        overlay = None
        if eng_samples is not None and cat is not None:
            # 겹쳐 보기 PNG 만 만들고 범주 지도는 버립니다(보관하지 않음, 내보낼 때 다시 셈. DESIGN_P5 2.4.1·2.4.2)
            by_name = {c["name"]: c for c in settings.get("samples") or []}
            names = list(res.get("category_names") or [])
            first = [list(by_name[n]["points"][0]["rgb"]) if n in by_name and by_name[n].get("points") else None
                     for n in names]
            bgs = [bool(by_name[n]["background"]) if n in by_name else False for n in names]
            rgba, info = category_overlay(cat, labels, first, bgs)
            overlay = {"png": encode_png_rgba(rgba), "info": info}
            del rgba
        outlines = encode_outlines(engine.outline_polygons(labels))
        geometry = object_geometry(labels)
        parts_arch, drawn_cache = None, None
        if _parts_of(recipe) is not None:
            # Phase 6(설계 3.4): 분석에 쓴 레시피에 parts 가 있을 때만. 라벨·범주 지도를 버리기 전에 잽니다
            report(3, PARTS_PROGRESS_TEXT)
            parts_arch, drawn_cache = self._measure_parts(recipe, res, labels, cat, geometry,
                                                          pend["scale"]["mm_per_px"], regions_now)
        del cat
        packed = pack_labels(labels)
        shape = (int(labels.shape[0]), int(labels.shape[1]))
        del labels                           # 풀린 라벨은 여기서 버립니다(압축본만 남김, 검증 R-05)
        with self.lock:
            self._still_mine(img, job_id)
            prev_aid = img.analysis
            prev_packed = img.archives[prev_aid]["packed"] if prev_aid is not None else None
        # 같은 라벨이면 압축본(모양·자료형·가장 큰 번호·압축 바이트)이 같고, 압축본이 같으면 풀어도 같은 라벨입니다
        # (같은 zlib 단계로 같은 줄 묶음씩 압축하므로 결정적). 그래서 np.array_equal(앞 라벨, 새 라벨)과 같은 판정입니다.
        same = prev_packed is not None and prev_packed == packed
        del prev_packed
        with self.lock:
            self._still_mine(img, job_id)
            if img.analysis != prev_aid:
                same = False
            before = img.snapshot()
            img.archive_serial += 1
            aid = "a%d" % img.archive_serial
            img.archives[aid] = {
                "id": aid, "result": res, "packed": packed, "outlines": outlines, "geometry": geometry,
                "mm_per_px": pend["scale"]["mm_per_px"], "scale": copy.deepcopy(pend["scale"]),
                "settings": copy.deepcopy(settings), "analyzed_at": _now_text(),
                "shape": shape,
                "recipe": recipe,
            }
            if eng_samples is not None:
                img.archives[aid]["categories"] = [
                    {"name": c["name"], "background": bool(c["background"]),
                     "rgb": list(c["points"][0]["rgb"]) if c.get("points") else None,
                     "n_points": len(c.get("points") or [])}
                    for c in settings.get("samples") or []]
                if overlay is not None:
                    img.archives[aid]["overlay_png"] = overlay["png"]
                    img.archives[aid]["overlay"] = dict(overlay["info"])
            if suggest is not None:
                img.archives[aid]["suggest"] = dict(suggest)       # P11-G 를 켠 모두 분석의 사진만
            released = []
            if not same and img.user_excluded:
                released = sorted(img.user_excluded)
                img.user_excluded = set()
            if fresh is not None:
                new_sha = img.sha256 != fresh["sha256"]
                img.sha256 = fresh["sha256"]
                img.size_bytes = fresh["size_bytes"]
                img.read_notes = fresh["read_notes"]
                img.shape = fresh["shape"]
                img.error = None
                if new_sha:
                    self._attach_region_file(img)    # Phase 6 설계 3.12(보지 않던 사진을 분석, C-02)
            if parts_arch is not None:
                img.archives[aid]["parts"] = parts_arch
                if drawn_cache is not None and drawn_cache["key"] == tuple(r["id"] for r in img.regions):
                    img.parts_cache = dict(drawn_cache, aid=aid)
            img.analysis = aid
            img.scale = copy.deepcopy(pend["scale"])
            img.settings = copy.deepcopy(settings)
            img.pending = None
            img.batch_failed = None              # 새 보관본이 생겼으므로 모두 분석 실패 표시를 지웁니다(DESIGN_P7 2.2)
            if pend["kind"] == "scale":
                text = "축척 바꾸기"
            elif pend["kind"] == "recipe":
                text = HISTORY_TEXT_RECIPE
            elif pend["kind"] == "batch":
                text = BATCH_HISTORY_TEXT        # 모두 분석이 넣은 사진 작업(DESIGN_P7 2.5)
            elif pend["kind"] == "suggest":
                text = SUGGEST_HISTORY_TEXT      # [표본 자동 찍기](P11-D): 점 넣기·레시피·다시 분석을 한 건으로
            else:
                text = "다시 분석" if before["analysis"] is not None else "분석"
            self._push(img, {"kind": pend["kind"], "text": text, "before": before, "after": img.snapshot()})
            img.version += 1
            # 새 라벨(int32, 픽셀당 4바이트)은 캐시(_cache['labels'])에 두지 않습니다. 읽는 곳이 없고, 내보낼 때는
            # 압축본에서 사진마다 한 번씩 풀어 쓰므로 두면 같은 라벨이 두 벌이 됩니다(검증 R-05).
            out = {"image_id": img.id, "version": img.version, "status": img.status(),
                   "n_rows": len(res["rows"]), "released": released,
                   "notice": RELEASED_NOTICE % len(released) if released else "",
                   "kept_exclusions": bool(same and img.user_excluded), "history": img.history()}
            if suggest is not None:
                out["suggest"] = dict(suggest)
            return out

    # -- 레시피·표본색 요청(DESIGN_P5 3장) ---------------------------------------

    @staticmethod
    def _photo_settings(img):
        """사진의 '지금 쓸' 설정(기다리는 분석이 있으면 그 설정)."""
        return img.pending["settings"] if img.pending is not None else img.settings

    def _can_analyze(self, settings, source=None):
        """그 설정으로 분석할 수 있는지(자동 임계값 레시피, 또는 배경이 아닌 범주가 있고 모든 범주에 표본이 있음).
        source: 배 재는 법(Phase 6 설계 3.7 의 2, 'draw' 이면 '배' 범주는 표본이 없어도 됨)."""
        r = self._recipe_of(settings)
        if not _is_samples_recipe(r):
            return True
        samples = settings.get("samples") or []
        return not self._missing_for(r, settings, source) and not _no_category(samples)

    def _recipe_change_view(self, img, job_id, settings):
        """POST /api/images/<id>/recipe 응답(3.2) 꼴."""
        pend = img.pending
        return {"image_id": img.id, "version": img.version, "status": img.status(), "history": img.history(),
                "job_id": job_id,
                "settings": self._settings_view(img.settings, img.scale.get("mm_per_px"),
                                                pend["settings"] if pend else None,
                                                source=self._img_source(img, img.settings)),
                "missing": self._missing_for(self._recipe_of(settings), settings, self._img_source(img, settings))
                if _is_samples_recipe(self._recipe_of(settings)) else [],
                "warnings": self._memory_warnings(img) if job_id is not None else []}

    def _check_image_recipe(self, img, rid):
        """사진 레시피 바꾸기를 받을 수 있는지 미리 봅니다(상태를 바꾸기 전). 바꿀 새 설정을 돌려줍니다(같으면 None)."""
        current = self._photo_settings(img)
        if current.get("recipe") == rid:
            return None
        new = self.default_settings(self.recipes[rid])
        if img.pending is not None and not self._can_analyze(new, self._img_source(img, new)):
            raise _err("busy", 409, extra={"state": self._info(img)})
        scale = img.pending["scale"] if img.pending is not None else img.scale
        self._validate_settings(new, scale["mm_per_px"])
        return new

    def _change_image_recipe(self, img, new):
        """사진 레시피 바꾸기(3.2 의 하는 일). new 는 _check_image_recipe 가 돌려준 새 설정. 작업 번호 또는 None."""
        pend = img.pending
        scale = copy.deepcopy(pend["scale"] if pend else img.scale)
        if self._can_analyze(new, self._img_source(img, new)) and (img.analysis is not None or pend is not None):
            return self._submit_analysis(img, "recipe", scale, new)
        before = img.snapshot()
        img.settings = copy.deepcopy(new)
        self._push(img, {"kind": "recipe", "text": HISTORY_TEXT_RECIPE, "before": before, "after": img.snapshot()})
        img.version += 1
        return None

    def set_recipe(self, body):
        """PUT /api/recipe(DESIGN_P5 3.1). body: {'recipe': id, 'image_id'(선택), 'base_version'(image_id 를 주면 필수)}.

        세션 지금 레시피를 바꾸고, 분석 전·기다리는 분석 없는 사진의 설정을 새 레시피 기본 설정으로 맞춥니다.
        image_id 의 사진이 분석했거나 기다리는 분석이 있고 레시피가 다르면 그 사진의 레시피도 바꿉니다(3.2).
        모두 확인한 뒤에 바꿉니다(400·409 이면 아무것도 바뀌지 않음).
        돌려주는 값: ({'recipe', 'recipe_id', 'recipes', 'changed_images', 'image'}, 상태 코드 200 또는 202)
        """
        if not isinstance(body, dict):
            body = {}
        with self.lock:
            self._check_no_batch()            # 모두 분석 중에는 받지 않음(DESIGN_P7 2.6)
            rid = body.get("recipe")
            if not isinstance(rid, str) or rid not in self.recipes:
                raise _err("unknown_recipe", detail="recipe: %r" % (rid,))
            img = None
            if body.get("image_id") is not None:
                img = self._img(body.get("image_id"))
                self._check_version(img, body.get("base_version"))
            new_for_img = None
            if img is not None and (img.analysis is not None or img.pending is not None):
                new_for_img = self._check_image_recipe(img, rid)
            # 1) 세션 지금 레시피
            self.recipe = self.recipes[rid]
            self.engine_recipe = self.recipe["engine_recipe"]
            # 2) 분석 전 사진이 지금 레시피를 따라감
            changed = [other.id for other in self.images.values() if self._follow_current_recipe(other)]
            image = None
            status = 200
            if new_for_img is not None:
                job_id = self._change_image_recipe(img, new_for_img)
                if img.id not in changed:
                    changed.append(img.id)
                image = self._recipe_change_view(img, job_id, new_for_img)
                status = 202 if job_id is not None else 200
            elif img is not None and img.id in changed:
                image = self._recipe_change_view(img, None, img.settings)
            return ({"recipe": self._recipe_view(), "recipe_id": rid, "recipes": self._recipes_view(),
                     "changed_images": changed, "image": image}, status)

    def set_image_recipe(self, image_id, body):
        """POST /api/images/<id>/recipe(DESIGN_P5 3.2). body: {'recipe': id, 'base_version'}. 세션 지금 레시피는 그대로.

        돌려주는 값: ({'image_id', 'version', 'status', 'history', 'job_id', 'settings', 'missing', 'warnings'},
                     상태 코드 200(바로 바꿈·그대로) 또는 202(작업))
        """
        if not isinstance(body, dict):
            body = {}
        with self.lock:
            self._check_no_batch()            # 모두 분석 중에는 받지 않음(DESIGN_P7 2.6)
            img = self._img(image_id)
            self._check_version(img, body.get("base_version"))
            rid = body.get("recipe")
            if not isinstance(rid, str) or rid not in self.recipes:
                raise _err("unknown_recipe", detail="recipe: %r" % (rid,))
            new = self._check_image_recipe(img, rid)
            if new is None:
                return self._recipe_change_view(img, None, self._photo_settings(img)), 200
            job_id = self._change_image_recipe(img, new)
            return self._recipe_change_view(img, job_id, new), (202 if job_id is not None else 200)

    def samples(self, image_id, body):
        """POST /api/images/<id>/samples(DESIGN_P5 3.3). 표본색을 바꾸고 기록 한 줄('표본색 바꾸기')을 남깁니다.
        분석 작업을 만들지 않습니다(분석한 사진은 '다시 분석 필요'가 됨). 확인 순서는 3.3 의 규칙 1~7 입니다.

        돌려주는 값: {'image_id', 'version', 'status', 'history', 'job_id'(늘 None), 'samples', 'missing',
                     'point'(add_point 일 때 {'category', 'index', 'rgb', 'x', 'y'}, 아니면 None), 'settings', 'warnings'}
        """
        if not isinstance(body, dict):
            body = {}
        with self.lock:
            self._check_no_batch()            # 모두 분석 중에는 받지 않음(DESIGN_P7 2.6)
            img = self._img(image_id)
            self._check_version(img, body.get("base_version"))
            self._check_idle(img)
            if not _is_samples_recipe(self._recipe_of(img.settings)):
                raise _err("not_samples_recipe")
            action = body.get("action")
            if not isinstance(action, str) or action not in SAMPLE_ACTIONS:
                raise _err("bad_samples_action", detail="action: %r" % (action,))
            rid = img.settings.get("recipe")
            samples = copy.deepcopy(img.settings.get("samples") or [])
            names = [c["name"] for c in samples]

            def find(name):
                if not isinstance(name, str) or name not in names:
                    raise _err("unknown_category", args=(str(name),))
                return samples[names.index(name)]

            point = None
            if action == "add_point":
                if not self._is_current(img):
                    raise _err("not_loaded", 409)
                x, y = body.get("x"), body.get("y")
                if not (_finite_number(x) and _finite_number(y)):
                    raise _err("bad_point", detail="x: %r, y: %r" % (x, y))
                rgb = self._cache["rgb"]
                height, width = int(rgb.shape[0]), int(rgb.shape[1])
                if not (0 <= x < width and 0 <= y < height):
                    raise _err("point_outside", detail="x: %r, y: %r" % (x, y))
                name = body.get("category")
                if isinstance(name, str) and name in names and len(samples[names.index(name)]["points"]) >= \
                        engine.MAX_POINTS:
                    raise _err("too_many_samples")
                cat = find(name)
                color = engine.sample_color(rgb, x, y, diameter=engine.SAMPLE_DIAMETER)
                p = {"rgb": [int(v) for v in color], "x": int(math.floor(x)), "y": int(math.floor(y)),
                     "image": img.name, "image_id": img.id}
                cat["points"].append(p)
                point = {"category": name, "index": len(cat["points"]) - 1, "rgb": list(p["rgb"]), "x": p["x"],
                         "y": p["y"]}
            elif action == "remove_point":
                cat = find(body.get("category"))
                index = body.get("index")
                if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(cat["points"]):
                    raise _err("unknown_sample", detail="index: %r" % (index,))
                del cat["points"][index]
            elif action == "add_category":
                name = body.get("name")
                name = name.strip() if isinstance(name, str) else name
                self._check_category_name(name, names)
                if len(samples) + 1 > engine.MAX_CATEGORIES:
                    raise _err("too_many_categories")
                samples.append({"name": name, "background": False, "points": []})
            elif action == "rename_category":
                cat = find(body.get("category"))
                if cat["background"]:
                    raise _err("background_fixed")
                self._check_part_category(img, cat["name"])
                name = body.get("name")
                name = name.strip() if isinstance(name, str) else name
                self._check_category_name(name, [n for n in names if n != cat["name"]])
                cat["name"] = name
            elif action == "remove_category":
                cat = find(body.get("category"))
                if cat["background"]:
                    raise _err("background_fixed")
                self._check_part_category(img, cat["name"])
                samples.remove(cat)
            else:                                   # use_current
                samples = copy.deepcopy(self.current_samples.get(rid) or [])
            if samples != (img.settings.get("samples") or []):
                before = img.snapshot()
                new = copy.deepcopy(img.settings)
                new["samples"] = samples
                img.settings = new
                self._push(img, {"kind": "samples", "text": HISTORY_TEXT_SAMPLES, "before": before,
                                 "after": img.snapshot()})
                img.version += 1
            # 지금 표본색과 분석 전 사진 맞추기(2.3 의 1번)
            self.current_samples[rid] = copy.deepcopy(samples)
            self._sync_unanalyzed(rid, except_id=img.id)
            return {"image_id": img.id, "version": img.version, "status": img.status(), "history": img.history(),
                    "job_id": None, "samples": copy.deepcopy(samples),
                    "missing": self._missing_for(self._recipe_of(img.settings), img.settings,
                                                 self._img_source(img, img.settings)),
                    "point": point,
                    "settings": self._settings_view(img.settings, img.scale.get("mm_per_px"),
                                                    source=self._img_source(img, img.settings)),
                    "warnings": []}

    def _batch_template_suggestion(self, batch_id, image_id, rgb):
        """잠금 밖(일괄 작업 안). 틀의 점을 손으로 찍었을 때 틀 사진에서 규칙(engine.suggest_samples)을 돌린 결과
        {'ok': True, 'threshold', 'points'} 를 냅니다(재수정 3차 R11-2-N2 의 T', 재수정 3.1 V3b-F2 의 대조 기준색).
        일괄마다 한 번만 세어 _Batch 에 둡니다. 틀 사진(일괄의 template_from)이 지금 사진이면 그 영상을, 아니면 메모리에
        있는 영상이나 파일을 읽습니다. 틀 사진을 알 수 없거나 읽지 못하거나 규칙이 점을 고르지 못하거나 임계값이 0 보다 큰
        유한한 수가 아니면 None(T' = 0 으로 보고 손 표본색만으로 대조, 예전과 같음)."""
        with self.lock:
            b = self.batches.get(batch_id)
            if b is None:
                return None
            if b.template_suggestion is not _UNSET:
                return b.template_suggestion
            tf = b.template_from
            tpl_img = self.images.get(tf["id"]) if tf else None
            if tpl_img is None:
                b.template_suggestion = None
                return None
            if tpl_img.id == image_id:
                tpl_rgb = rgb
            elif self._is_current(tpl_img) and self._cache.get("rgb") is not None:
                tpl_rgb = self._cache["rgb"]
            else:
                tpl_rgb = None
            path, name = tpl_img.path, tpl_img.name
        value = None
        try:
            if tpl_rgb is None:
                tpl_rgb, _ = self._read_rgb(path, name)
            found = engine.suggest_samples(tpl_rgb)
            t = found.get("threshold")
            if found.get("ok") and t is not None and math.isfinite(t) and t > 0:
                value = {"ok": True, "threshold": float(t),
                         "points": [{"category": p["category"], "rgb": [int(v) for v in p["rgb"]]}
                                    for p in found["points"]],
                         # 낟알 점마다 그 무리 색과 무리 색 목록(재수정 3.2 R113-N2: 손 낟알 표본과 같은 무리의 점만 더함)
                         "grain_colors": [[int(v) for v in c] for c in found.get("grain_colors") or ()],
                         "clusters": [{"color": [int(v) for v in cl["color"]]} for cl in found.get("clusters") or ()]}
        except (JobError, MemoryError):
            # 틀 사진을 읽지 못하면 T' 없이(0 으로 보아 더 엄격하게) 손 표본색만으로 대조합니다. 이 사진의 분석은 이어 갑니다.
            value = None
        del tpl_rgb
        with self.lock:
            b = self.batches.get(batch_id)
            if b is not None:
                b.template_suggestion = value
        return value

    @staticmethod
    def _suggested_samples(recipe, found, image_name, image_id):
        """suggest_samples 의 결과('ok' 참) → 사진 설정의 samples 꼴(레시피 범주 차례). 점마다 손으로 찍은 점과 같은 키
        ('rgb', 'x', 'y', 'image', 'image_id')에 기록 키(P11-H: 'origin' '자동 제안', 'rule', 'start_color', 'threshold',
        'n_backgrounds', 'n_grains', engine.suggestion_record)와 'role'(배경 1·배경 2·배경 3·낟알, 낟알 점이 여럿이면
        낟알 1·낟알 2·낟알 3)을 더합니다. rgb 는 엔진이 지름 9 px 원으로 잰
        값(손으로 찍은 점과 같은 sample_color)입니다."""
        record = engine.suggestion_record(found)
        out = [{"name": c["name"], "background": bool(c.get("background")), "points": []}
               for c in recipe.get("categories") or []]
        by_name = {c["name"]: c for c in out}
        for p in found["points"]:
            cat = by_name.get(p["category"])
            if cat is None:
                raise ValueError("제안 점의 범주 '%s' 가 레시피에 없습니다." % p["category"])
            point = {"rgb": [int(v) for v in p["rgb"]], "x": int(p["x"]), "y": int(p["y"]), "image": image_name,
                     "image_id": image_id}
            point.update(copy.deepcopy(record))
            point["role"] = p.get("role")
            cat["points"].append(point)
        return out

    def _suggest_check(self, image_id, body):
        """잠금 안. [표본 자동 찍기] 요청을 받을 수 있는지 봅니다(상태를 바꾸지 않음). 돌려주는 값: 사진."""
        self._check_no_batch()
        img = self._img(image_id)
        self._check_version(img, body.get("base_version"))
        self._check_idle(img)
        recipe = self._recipe_of(img.settings)
        # 색 범주 레시피(with_color: 종자 색 비율과 그렇게 만든 내 레시피)도 받지 않습니다. 바꾸면 색 범주·평균색 열이 말없이
        # 사라집니다(재수정 1차, 독립 검증 V11UI-05. 계획 '잎·색 레시피에서는 두지 않음')
        if (recipe.get("engine_recipe") not in engine.SG_RECIPES or _parts_of(recipe) is not None
                or recipe.get("with_color")):
            raise _err("suggest_not_seed")
        if engine.SUGGEST_RECIPE_ID not in self.recipes:
            raise _err("suggest_no_recipe", 409)
        return img

    def suggest_samples(self, image_id, body):
        """POST /api/images/<id>/suggest-samples(Phase 11 P11-D [표본 자동 찍기]). body: {'base_version'}.

        지금 보는 사진(메모리에 있는 원본)에서 engine.suggest_samples(규칙 S3)로 배경·낟알 점을 고릅니다. 고르는 셈은
        잠금 밖에서 하고, 끝나면 판 번호·기다리는 분석을 다시 봅니다(그 사이에 바뀌었으면 409, 아무것도 바뀌지 않음).
        - 고르지 못하면 상태를 바꾸지 않고 ({'ok': False, 'reason_code', 'message'(까닭), 'advice'('손으로 찍어
          주십시오.'), 'image_id', 'version', 'job_id': None}, 200) 입니다.
        - 고르면 세션 지금 레시피와 이 사진의 레시피를 '종자 형태(표본색)'(engine.SUGGEST_RECIPE_ID)로 바꾸고(이미 그
          레시피면 설정 그대로 표본만), 점을 한꺼번에 넣어 다시 분석하는 작업을 넣습니다. 작업이 끝날 때 기록 한 건
          ('표본 자동 찍기')이 남아 Ctrl+Z 한 번으로 앞 상태(레시피·표본·결과)로 돌아갑니다. 세션 지금 레시피는 레시피
          바꾸기의 되돌리기처럼 되돌리지 않습니다. 지금 표본색(current_samples)과 분석 전 사진도 표본색 찍기처럼 따라갑니다.
          ({'ok': True, 'image_id', 'version', 'job_id', 'points'([{'category', 'role', 'x', 'y', 'rgb'}]),
            'lost'(점 없이 빠지는 낟알다운 무리가 있을 때만 [{'n', 'color', 'length_px', 'length_mm'(축척 없으면 None)}],
            재수정 3.1),
            'suggestion'({'rule', 'start_color', 'threshold', 'n_backgrounds', 'n_grains'}), 'recipe', 'recipe_id', 'recipes',
            'changed_images', 'image'(사진 레시피 바꾸기 답 꼴)}, 202) 입니다.
        종자 레시피(엔진 레시피 '종자', 부분 영역 없음)의 사진만 받습니다(400 suggest_not_seed). 메모리에 없는 사진은
        409 not_loaded 입니다."""
        if not isinstance(body, dict):
            body = {}
        with self.lock:
            img = self._suggest_check(image_id, body)
            if not self._is_current(img):
                raise _err("not_loaded", 409)
            rgb = self._cache["rgb"]
        found = engine.suggest_samples(rgb)
        del rgb
        with self.lock:
            img2 = self._suggest_check(image_id, body)
            if img2 is not img:
                raise _err("version_conflict", 409, extra={"state": self._info(img2)})
            if not found["ok"]:
                code = found["reason_code"]
                return ({"ok": False, "image_id": img.id, "version": img.version, "status": img.status(),
                         "job_id": None, "reason_code": code,
                         "message": engine.SUGGEST_FAIL_TEXT.get(code, found["reason"]),
                         "advice": SUGGEST_MANUAL_ADVICE}, 200)
            rid = engine.SUGGEST_RECIPE_ID
            recipe = self.recipes[rid]
            samples = self._suggested_samples(recipe, found, img.name, img.id)
            if img.settings.get("recipe") == rid:
                new = copy.deepcopy(img.settings)
            else:
                new = self.default_settings(recipe)
                # 사용자가 고친 설정(최소 면적·분리·구멍 메우기 등, 내 레시피의 설정 포함)과 최소 면적을 정한 기록은 그대로
                # 둡니다. 엔진 레시피가 같은 '종자'라 같은 키입니다(재수정 1차, 독립 검증 V11UI-01·V11c-P11V-01: 예전에는
                # 새 레시피 기본값으로 말없이 돌아가 [제안 값으로 다시 분석]으로 정한 최소 면적을 잃었음)
                new["given"] = dict(img.settings.get("given") or {})
                if img.settings.get("min_area_origin") is not None:
                    new["min_area_origin"] = copy.deepcopy(img.settings["min_area_origin"])
            new["samples"] = samples
            self._validate_settings(new, img.scale["mm_per_px"])
            # 1) 세션 지금 레시피와 지금 표본색(표본색 찍기·레시피 고르기와 같은 규칙), 2) 분석 전 다른 사진이 따라감
            self.recipe = recipe
            self.engine_recipe = recipe["engine_recipe"]
            self.current_samples[rid] = copy.deepcopy(samples)
            changed = [o.id for o in self.images.values() if o.id != img.id and self._follow_current_recipe(o)]
            self._sync_unanalyzed(rid, except_id=img.id)
            # 3) 이 사진: 점을 넣고 다시 분석(작업이 끝날 때 기록 한 건)
            job_id = self._submit_analysis(img, "suggest", copy.deepcopy(img.scale), new)
            if img.id not in changed:
                changed.append(img.id)
            record = engine.suggestion_record(found)
            # 점 없이 빠지는 낟알다운 무리(재수정 3.1, 독립 검증 V3a-R11-3-E3): 화면이 주의로 알립니다(점은 그대로)
            mpp = img.scale.get("mm_per_px")
            lost = [{"n": int(c["n"]), "color": [int(v) for v in c["color"]],
                     "length_px": round(float(c["feret_median_px"]), 1),
                     "length_mm": (round(float(c["feret_median_px"]) * float(mpp), 1) if mpp else None)}
                    for c in found.get("lost") or ()]
            answer = {"ok": True, "image_id": img.id, "version": img.version, "status": img.status(),
                      "job_id": job_id,
                     "points": [{"category": p["category"], "role": p.get("role"), "x": int(p["x"]), "y": int(p["y"]),
                                 "rgb": [int(v) for v in p["rgb"]]} for p in found["points"]],
                     "suggestion": {k: record[k] for k in ("rule", "start_color", "threshold", "n_backgrounds",
                                                           "n_grains")},
                      "recipe": self._recipe_view(), "recipe_id": rid, "recipes": self._recipes_view(),
                      "changed_images": changed, "image": self._recipe_change_view(img, job_id, new)}
            if lost:
                answer["lost"] = lost         # 있을 때만(새 키는 그 경우에만 생김)
            return answer, 202

    def _check_part_category(self, img, name):
        """배 레시피의 parts.category·parts.rest_category 범주는 이름 바꾸기·지우기를 막습니다(Phase 6 설계 3.7,
        400 part_category_fixed. rest_category 는 주 작업자 고침 R1)."""
        if name in _fixed_part_categories(_parts_of(self._recipe_of(img.settings))):
            raise _err("part_category_fixed", args=(name,))

    @staticmethod
    def _check_category_name(name, others):
        code = engine.category_name_problem(name, others)
        if code is not None:
            args = (str(name),) if code in ("category_name_reserved", "category_name_taken") else None
            raise _err(code, args=args)

    def category_overlay(self, image_id, analysis_id):
        """GET /api/images/<id>/category-overlay?analysis=<aid>(3.6): (PNG 바이트, 판 번호, 보관본 번호)."""
        with self.lock:
            img = self._img(image_id)
            arch = img.archives.get(analysis_id) if isinstance(analysis_id, str) else None
            if arch is None or arch.get("overlay_png") is None:
                raise _err("no_overlay", 404)
            return arch["overlay_png"], img.version, analysis_id

    def _recipe_in_use(self, rid):
        """열린 사진의 설정·기다리는 분석·보관본이 그 레시피를 쓰는지."""
        for img in self.images.values():
            sets = [img.settings] + ([img.pending["settings"]] if img.pending else [])
            sets += [a.get("settings") or {} for a in img.archives.values()]
            if any((st or {}).get("recipe") == rid for st in sets):
                return True
        return False

    def save_recipe(self, body):
        """POST /api/recipes(DESIGN_P5 3.7). body: {'name', 'overwrite'(bool), 'image_id'(선택)}.
        세션 지금 레시피(와 지금 표본색)를 '내 레시피' 폴더에 <이름>.json 으로 씁니다. 지금 레시피는 바꾸지 않습니다.
        돌려주는 값: {'saved': {'id', 'name', 'file'}, 'overwritten', 'recipes'}"""
        if not isinstance(body, dict):
            body = {}
        with self.lock:
            self._check_no_batch()            # 모두 분석 중에는 받지 않음(DESIGN_P7 2.6)
            if self.my_recipes_dir is None:
                raise _err("recipe_save_unavailable", 409)
            name = body.get("name")
            builtin = engine.BUILTIN_NAMES + (engine.PART_RECIPE_NAMES if self.part_recipes else ())
            code = engine.recipe_name_problem(name, builtin)
            if code is not None:
                raise _err(code, args=(name,) if code == "recipe_name_reserved" else None, detail="name: %r" % (name,))
            overwrite = body.get("overwrite", False)
            if not isinstance(overwrite, bool):
                overwrite = False
            folder = self.my_recipes_dir
            file_name = name + ".json"
            try:
                existing = [f for f in os.listdir(folder) if f.casefold() == file_name.casefold()]
            except OSError:
                existing = []
            if existing and not overwrite:
                raise _err("recipe_exists", 409)
            old_ids = [USER_RECIPE_PREFIX + os.path.splitext(f)[0] for f in existing]
            if any(self._recipe_in_use(old) for old in old_ids):
                raise _err("recipe_in_use", 409)
            cur_id = self._recipe_id(self.recipe)
            if _is_samples_recipe(self.recipe) and _no_category(self.current_samples.get(cur_id) or []):
                raise _err("recipe_no_category")      # 파일을 쓰기 전에 까닭을 알립니다(재수정 V5N-01)
            content = copy.deepcopy(self.recipe)
            content.pop("id", None)
            content["name"] = name
            content["based_on"] = cur_id
            content["saved_at"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            content["note"] = MY_RECIPE_NOTE
            if _is_samples_recipe(self.recipe):
                content["categories"] = [
                    {"name": c["name"], "background": bool(c["background"]),
                     "points": [{"rgb": list(p["rgb"]), "x": int(p["x"]), "y": int(p["y"]),
                                 "image": str(p.get("image", ""))} for p in c.get("points") or []]}
                    for c in self.current_samples.get(cur_id) or []]
            img = self.images.get(body.get("image_id")) if isinstance(body.get("image_id"), str) else None
            if img is not None and img.settings.get("recipe") == cur_id:
                content["settings"] = dict(img.settings["given"])
                if not _is_samples_recipe(self.recipe):
                    content["segmentation"] = dict(content["segmentation"], default_method=img.settings["method"])
            target = os.path.join(folder, file_name)
            tmp = None
            try:
                os.makedirs(folder, exist_ok=True)
                fd, tmp = tempfile.mkstemp(prefix=".저장중_", suffix=".tmp", dir=folder)
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                    json.dump(content, f, ensure_ascii=False, indent=2)
                    f.write("\n")
                os.replace(tmp, target)
                tmp = None
            except OSError as e:
                if tmp is not None:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                raise _err("recipe_save_failed", 500, detail=str(e)) from None
            try:
                loaded = dict(engine.load_recipe(target))
            except engine.RecipeError as e:
                try:
                    os.remove(target)
                except OSError:
                    pass
                raise _err("recipe_save_failed", 500, detail=str(e)) from None
            for f in existing:                       # 대소문자만 다른 옛 파일(Windows 밖에서만 따로 남음)
                if f != file_name:
                    try:
                        os.remove(os.path.join(folder, f))
                    except OSError:
                        pass
            for old in old_ids:
                if old in self.recipes and old != USER_RECIPE_PREFIX + name:
                    del self.recipes[old]
                    del self.recipe_meta[old]
                    self.recipe_order.remove(old)
                    self.current_samples.pop(old, None)
            uid = USER_RECIPE_PREFIX + name
            loaded["id"] = uid
            self._register_recipe(uid, loaded, GROUP_MINE, file=os.path.abspath(target))
            if cur_id in old_ids:
                # 세션 지금 레시피를 덮어썼으면(쓰는 사진이 없을 때만 여기 옴) 지금 레시피도 새 파일의 dict 로 바꿉니다.
                # 옛 dict 를 붙들고 있으면 새로 여는 사진이 덮어쓰기 전 내용으로 설정을 만들기 때문입니다.
                self.recipe = loaded
                self.engine_recipe = loaded["engine_recipe"]
            mine = sorted(r for r in self.recipe_order if self.recipe_meta[r]["group"] == GROUP_MINE)
            self.recipe_order = [r for r in self.recipe_order if self.recipe_meta[r]["group"] != GROUP_MINE] + mine
            return {"saved": {"id": uid, "name": name, "file": os.path.abspath(target)},
                    "overwritten": bool(existing), "recipes": self._recipes_view()}

    # -- 부분 영역: 분석 때 재기·직접 그림 캐시(Phase 6 설계 3.4·3.5) -----------------------

    @staticmethod
    def _drawn_compute(regions, prev, shape, labels_rows, mm_per_px, object_px, all_labels, excluded, known=None):
        """직접 그림의 주인과 값(설계 3.5). 잠금 안·밖 어디서나 부를 수 있는 계산만 합니다(상태를 바꾸지 않음).

        prev  : 같은 분석의 앞 캐시(있으면 새로 생긴 영역의 주인만 정하고, 주인이 바뀐 물체만 다시 셈). None 이면 모두.
        known : {영역 id: 주인 값} 이미 정한 주인(영역 더하기에서 정한 것을 다시 정하지 않게).
        돌려주는 값: {'key', 'owners', 'rows', 'emb'}(aid 는 부르는 쪽이 넣음). emb 는 {물체 번호: 배 마스크}
        (engine.measure_embryo_regions 의 masks 꼴)이고, 영역 하나를 더할 때 그 물체의 다른 다각형을 다시 채우지 않고
        새 다각형만 더하는 데 씁니다(검증 F5. 값은 처음부터 잰 것과 같음)."""
        owners = {}
        changed = set()
        removed = set()                 # 영역이 빠진 물체(처음부터 다시 셈)
        fresh = set()                   # 이 계산에서 주인을 정한 영역이 있는 물체(처음부터 다시 셈)
        added = {}                      # {물체: [known 으로 더한 영역 points, ...]}(새 다각형만 더할 수 있음)
        keep = {r["id"] for r in regions}
        if prev is not None:
            for rid, o in prev["owners"].items():
                if rid in keep:
                    owners[rid] = o
                elif o["object"] is not None:
                    changed.add(o["object"])
                    removed.add(o["object"])
        for rid, o in (known or {}).items():
            if rid in keep and rid not in owners:
                owners[rid] = o
                if o["object"] is not None:
                    changed.add(o["object"])
                    added.setdefault(o["object"], []).append(rid)
        for r in regions:
            if r["id"] in owners:
                continue
            owner, overlap, others, on_ex = engine.assign_owner(r["points"], shape, labels_rows, excluded)
            owners[r["id"]] = {"object": owner, "overlap_px": int(overlap), "others": dict(others),
                               "on_excluded": bool(on_ex)}
            if owner is not None:
                changed.add(owner)
                fresh.add(owner)
        owned = {}
        for r in regions:
            k = owners[r["id"]]["object"]
            if k is not None:
                owned.setdefault(k, []).append(r["points"])
        prev_emb = prev.get("emb") if prev is not None else None
        if prev is None:
            rows, wanted, emb = {}, list(all_labels), {}
        else:
            rows = dict(prev["rows"])
            wanted = sorted(changed & set(all_labels))
            emb = dict(prev_emb or {})
        quick = []
        if prev_emb is not None:
            by_id = {r["id"]: r["points"] for r in regions}
            for k in wanted:
                old = prev["rows"].get(k) or {}
                if (k in added and k not in removed and k not in fresh
                        and (k in prev_emb or not old.get("part_px"))):
                    quick.append(k)
            for k in quick:
                mask = prev_emb.get(k)
                for rid in added[k]:
                    row, mask = engine.embryo_add_polygon(k, mask, by_id[rid], shape, labels_rows,
                                                          object_px.get(k, 0), mm_per_px)
                rows[k] = row
                if mask is None:
                    emb.pop(k, None)
                else:
                    emb[k] = mask
        slow = [k for k in wanted if k not in quick]
        if slow:
            masks = {}
            rows.update(engine.measure_embryo_regions(owned, shape, labels_rows, mm_per_px, labels_wanted=slow,
                                                      object_px=object_px, masks=masks))
            for k in slow:
                emb.pop(k, None)
            emb.update(masks)
        return {"key": tuple(r["id"] for r in regions), "owners": owners, "rows": rows, "emb": emb}

    @staticmethod
    def _excluded_boxes(res):
        return [e.get("bbox") for e in res.get("excluded") or [] if e.get("bbox") is not None]

    @staticmethod
    def _measure_parts(recipe, res, labels, cat, geometry, mm_per_px, regions):
        """분석 직후(라벨·범주 지도를 버리기 전) 부분 영역을 잽니다(설계 3.4). 잠금 밖에서 부릅니다.
        돌려주는 값: (보관본 parts dict, 직접 그림 캐시(영역이 있을 때. aid 없음) 또는 None)."""
        parts = _parts_of(recipe)
        kind = parts.get("kind")
        masks = {}
        drawn = None
        if kind == "embryo":
            names = list(res.get("category_names") or [])
            rows, warns = engine.measure_embryo_color(labels, cat, names, parts.get("category"), mm_per_px,
                                                      masks=masks)
            present = parts.get("category") in names and cat is not None
            if regions:
                object_px = {int(g["label"]): int(g["area_px"]) for g in geometry}
                drawn = Session._drawn_compute(regions, None, labels.shape, lambda r0, r1: labels[r0:r1], mm_per_px,
                                               object_px, sorted(int(r["Label"]) for r in res["rows"]),
                                               Session._excluded_boxes(res))
        else:
            cond = (res.get("conditions") or {}).get("objects") or {}
            edge = [int(o["label"]) for o in res.get("objects") or [] if "edge" in (o.get("flags") or [])]
            rows, warns = engine.measure_lumen(labels, mm_per_px, fill_used=bool(cond.get("fill")),
                                               edge_labels=edge, masks=masks)
            present = None
        outlines, cut = engine.part_outlines(labels, masks)
        del masks
        arch = {"kind": kind, "category": parts.get("category") if kind == "embryo" else None,
                "rows": rows, "outlines": outlines, "outlines_cut": int(cut), "warnings": warns,
                "category_present": bool(present) if kind == "embryo" else None}
        return arch, drawn

    def _drawn(self, img, known=None, labels_rows=None):
        """지금 분석·지금 영역의 직접 그림 캐시(설계 3.5). 맞으면 그대로, 아니면 다시 셉니다(잠금 안).
        labels_rows: (선택) 같은 보관본의 줄 읽기 함수(영역 더하기가 이미 푼 줄을 다시 풀지 않게, 검증 F5)."""
        arch = img.archives[img.analysis]
        key = tuple(r["id"] for r in img.regions)
        c = img.parts_cache
        if c is not None and c["aid"] == arch["id"] and c["key"] == key and not known:
            return c
        res = arch["result"]
        object_px = {int(g["label"]): int(g["area_px"]) for g in arch["geometry"]}
        all_labels = sorted(int(r["Label"]) for r in res["rows"])
        if c is not None and c["aid"] == arch["id"]:
            prev = c
            if labels_rows is None:
                labels_rows = functools.partial(unpack_rows, arch["packed"])
        else:
            prev = None
            # 분석이 달라졌으면 압축본 전체를 한 번 풉니다(되돌리기로 다른 보관본에 갈 때 한 번)
            full = unpack_labels(arch["packed"]) if img.regions else None

            def labels_rows(r0, r1):
                return full[r0:r1]
        new = self._drawn_compute(img.regions, prev, arch["shape"], labels_rows, arch["mm_per_px"], object_px,
                                  all_labels, self._excluded_boxes(res), known=known)
        new["aid"] = arch["id"]
        img.parts_cache = new
        return new

    @staticmethod
    def _drawn_warnings(regions, cache):
        """직접 그림 쪽 경고(설계 2.8): regions_missing·embryo_pieces·region_orphan·region_shared."""
        orphans = [r["id"] for r in regions if cache["owners"][r["id"]]["object"] is None]
        shared = [r["id"] for r in regions
                  if cache["owners"][r["id"]]["object"] is not None and cache["owners"][r["id"]]["others"]]
        shared_labels = sorted({cache["owners"][rid]["object"] for rid in shared})
        return engine.part_warnings("embryo", cache["rows"], "draw",
                                    {"orphans": len(orphans), "orphan_ids": orphans, "shared": len(shared),
                                     "shared_labels": shared_labels, "shared_ids": shared})

    def _parts_now(self, img, arch):
        """지금 보이는 부분 영역 값(보관본 레시피를 따름, 설계 3.11). 보관본에 parts 가 없으면 None.
        돌려주는 값: {'kind', 'source', 'category', 'rows', 'warnings'(엔진 꼴), 'outlines', 'outlines_cut',
                     'cache'(직접 그림 캐시 또는 None), 'category_present'}"""
        p = arch.get("parts")
        recipe = self._arch_recipe(arch, self.recipe)
        if p is None or _parts_of(recipe) is None:
            return None
        out = {"kind": p["kind"], "source": None, "category": p.get("category"), "rows": p["rows"],
               "warnings": list(p["warnings"]), "outlines": p["outlines"], "outlines_cut": p["outlines_cut"],
               "cache": None, "category_present": p.get("category_present")}
        if p["kind"] != "embryo":
            return out
        out["source"] = self._part_source(img, recipe)
        if img.regions:
            out["cache"] = self._drawn(img)
        if out["source"] == "draw":
            cache = out["cache"] or self._drawn(img)
            out["cache"] = cache
            out["rows"] = cache["rows"]
            out["warnings"] = self._drawn_warnings(img.regions, cache)
            out["outlines"], out["outlines_cut"] = {}, 0
        return out

    def _region_views(self, img, cache=None):
        owners = cache["owners"] if cache is not None else {}
        return [_region_view(r, owners.get(r["id"])) for r in img.regions]

    @staticmethod
    def _part_values(cols, now, label):
        """부분 영역 열 값({열 key: 값}). now 가 None 이거나 그 번호의 행이 없으면 빈칸."""
        row = (now or {}).get("rows", {}).get(label) if now is not None else None
        return {c["key"]: (_finite(row.get(c["field"])) if row is not None else None)
                for c in cols if c.get("source") == "part"}

    def _parts_screen(self, img, arch, now, outlines=True):
        """/result 맨 위 parts(설계 4.5). outlines=False 이면 'outlines' 를 뺍니다(/regions 답, 설계 4.2)."""
        cache = now["cache"]
        n_rows = len(arch["result"]["rows"])
        rows = now["rows"]
        if now["kind"] == "embryo":
            with_part = sum(1 for r in rows.values() if r.get("part_px"))
            multi = sum(1 for r in rows.values() if (r.get("pieces") or 0) >= 2)
            orphans = sum(1 for o in cache["owners"].values() if o["object"] is None) if cache is not None else 0
        else:
            with_part = sum(1 for r in rows.values() if r.get("lumen_px"))
            multi = orphans = 0
        warns = [_part_notice(w) for w in now["warnings"]]
        if now["outlines_cut"]:
            warns.append(_part_notice(engine.part_warning("part_outlines_cut", int(now["outlines_cut"]),
                                                          {"labels": []})))
        embryo = now["kind"] == "embryo"
        out = {"kind": now["kind"], "source": now["source"], "category": now["category"] if embryo else None,
               "color_ready": bool(now["category_present"]) if embryo else None}
        if outlines:
            out["outlines"] = {str(k): v for k, v in now["outlines"].items()}
        out.update({"outlines_cut": int(now["outlines_cut"]),
                    "regions": self._region_views(img, cache) if embryo else None,
                    "region_file": copy.deepcopy(img.region_file) if embryo else None,
                    "warnings": warns,
                    "counts": {"objects": n_rows, "with_part": with_part, "regions": len(img.regions) if embryo else 0,
                               "orphans": orphans, "multi_piece": multi}})
        return out

    def _row_part(self, img, now, label):
        """/result rows[].part(설계 4.5)."""
        row = now["rows"].get(label) or {}
        if now["kind"] != "embryo":
            found = row.get("lumen_px") is not None and bool(row.get("lumen_px"))
            return {"pieces": None, "outside_pct": None, "regions": None, "has_part": found, "lumen_found": found}
        cache = now["cache"]
        n = sum(1 for o in cache["owners"].values() if o["object"] == label) if cache is not None else 0
        return {"pieces": row.get("pieces"), "outside_pct": _finite(row.get("outside_pct")), "regions": n,
                "has_part": bool(row.get("part_px")), "lumen_found": None}

    def _parts_extra(self, img, outlines=False):
        """edit·undo·redo·/regions 답에 더하는 넷(설계 4.2): regions, parts, values, region_file."""
        arch = img.archives[img.analysis] if img.analysis is not None else None
        now = self._parts_now(img, arch) if arch is not None else None
        if now is None:
            cache = img.parts_cache if (arch is not None and img.parts_cache is not None
                                        and img.parts_cache["aid"] == arch["id"]) else None
            return {"regions": self._region_views(img, cache), "parts": None, "values": {},
                    "region_file": copy.deepcopy(img.region_file)}
        cols = [c for c in self._arch_columns(arch) if c.get("source") == "part"]
        values = {str(int(r["Label"])): self._part_values(cols, now, int(r["Label"])) for r in arch["result"]["rows"]}
        return {"regions": self._region_views(img, now["cache"]) if now["kind"] == "embryo" else [],
                "parts": self._parts_screen(img, arch, now, outlines=outlines), "values": values,
                "region_file": copy.deepcopy(img.region_file)}

    def _info_parts(self, img):
        """/api/images/<id> 의 'parts'(설계 4.5). 지금 설정 레시피나 보관본 레시피에 parts 가 있을 때만 {'parts': …}."""
        settings = self._photo_settings(img) if img.settings is not None else None
        cur = self._recipe_of(settings) if settings is not None else None
        arch = img.archives[img.analysis] if img.analysis is not None else None
        arecipe = self._arch_recipe(arch, self.recipe) if arch is not None else None
        if _parts_of(cur) is None and _parts_of(arecipe) is None:
            return {}
        akind = _part_kind(arecipe)
        n_orphans = 0
        if akind == "embryo" and img.regions and arch.get("parts") is not None:
            cache = self._drawn(img)
            n_orphans = sum(1 for o in cache["owners"].values() if o["object"] is None)
        category = None
        for r in (cur, arecipe):
            if _part_kind(r) == "embryo":
                category = _parts_of(r).get("category")
                break
        return {"parts": {"kind": _part_kind(cur), "analysis_kind": akind,
                          "recipe_stale": bool(arch is not None and (settings or {}).get("recipe")
                                               != arch["settings"].get("recipe")),
                          "source": self._part_source(img, cur), "category": category,
                          "n_regions": len(img.regions), "n_orphans": n_orphans,
                          "region_file": copy.deepcopy(img.region_file)}}

    # -- 부분 영역: 영역 파일(Phase 6 설계 3.12·4.4) ------------------------------------

    def _region_file_state(self, img, state, *args):
        name = region_files.file_name(img.name, img.sha256)
        img.region_file = {"name": name, "state": state, "message": region_files.region_message(state, *args)}

    def _attach_region_file(self, img):
        """사진의 SHA-256 이 정해지거나 바뀐 자리에서(잠금 안) 영역 파일을 붙입니다(설계 3.12)."""
        img.region_file_owned = False
        img.region_file_backup = False
        if self.regions_dir is None or img.sha256 is None:
            img.region_file = None
            return
        name = region_files.file_name(img.name, img.sha256)
        if engine.source_out_relation(img.folder, self.regions_dir) in ("same", "out_under_source",
                                                                        "out_made_in_source"):
            self._region_file_state(img, "in_source")
            return
        for other in list(self.images.values()) + list(self._removed.values()):
            if other is img or other.region_file is None:
                continue
            if other.region_file.get("name") == name and other.region_file.get("state") not in ("duplicate",
                                                                                                 "in_source"):
                self._region_file_state(img, "duplicate", other.name)
                return
        found, state, message, counts = region_files.read_regions(self.regions_dir, img.name, img.sha256,
                                                                  shape=img.shape)
        img.region_file = {"name": name, "state": state, "message": message}
        if state in ("loaded", "loaded_some"):
            img.region_file_owned = True
            img.regions = found
            img.region_serial = max(img.region_serial, int(counts["serial"]))
            img.parts_cache = None
            if found:
                img.part_source = "draw"
                # 배 재는 법을 직접 그리기로 바꾼 것도 함께 알립니다(검증 UI-P6-05)
                img.region_file["message"] = (message + " " + region_files.REGION_LOADED_SOURCE_TEXT).strip()

    def _region_record(self, img):
        """영역 파일 꼴 dict(설계 4.4)."""
        arch = img.archives[img.analysis] if img.analysis is not None else None
        recipe = self._arch_recipe(arch, self.recipe) if arch is not None else self._recipe_of(img.settings)
        owners = {}
        if arch is not None and arch.get("parts") is not None and _part_kind(recipe) == "embryo":
            owners = self._drawn(img)["owners"]
        rid = arch["settings"].get("recipe") if arch is not None else (img.settings or {}).get("recipe")
        return {"format": region_files.REGIONS_FORMAT,
                "image": {"name": img.name, "sha256": img.sha256,
                          "width": img.shape[1] if img.shape else None, "height": img.shape[0] if img.shape else None},
                "recipe": {"id": rid, "name": recipe["name"]},
                "part": (_parts_of(recipe) or {}).get("category"),
                "coordinates": region_files.COORDINATES_TEXT,
                "analysis": ({"analyzed_at": arch["analyzed_at"], "settings": _settings_for_file(arch["settings"])}
                             if arch is not None else None),
                "saved_at": _now_text(),
                "program": {"name": "plantimg", "version": engine.VERSION},
                "regions": [{"id": r["id"], "object": (owners.get(r["id"]) or {}).get("object"),
                             "points": r["points"].tolist(), "drawn_at": r["drawn_at"]} for r in img.regions]}

    def _write_region_file(self, img):
        """받아들인 영역 변경마다 영역 파일을 씁니다(설계 3.12 의 4). 실패해도 메모리의 영역은 그대로입니다."""
        rf = img.region_file
        if self.regions_dir is None or rf is None or img.sha256 is None:
            return
        if rf.get("state") in ("in_source", "duplicate", "blocked"):
            return
        path = region_files.region_path(self.regions_dir, img.name, img.sha256)
        if os.path.lexists(path) and not img.region_file_owned:
            self._region_file_state(img, "blocked", rf["name"])
            return
        try:
            if rf.get("state") == "loaded_some" and not img.region_file_backup:
                region_files.backup_regions(self.regions_dir, img.name, img.sha256)
                img.region_file_backup = True
            if img.regions:
                region_files.write_regions(self.regions_dir, self._region_record(img))
            else:
                region_files.remove_regions(self.regions_dir, img.name, img.sha256)
        except OSError as e:
            self._region_file_state(img, "failed", e.strerror or type(e).__name__)
            return
        img.region_file_owned = True
        if img.region_file.get("state") == "loaded_some":
            img.region_file_backup = True
        self._region_file_state(img, "saved")

    # -- 부분 영역: POST /api/images/<id>/regions(Phase 6 설계 4.1~4.3) ------------------

    def _region_arch(self, img):
        """add·remove·clear_* 를 받을 수 있는지(보관본 레시피를 봄, 설계 3.11). (보관본, 보관본 레시피)."""
        if img.analysis is None:
            raise _err("not_analyzed", 409)
        arch = img.archives[img.analysis]
        arecipe = self._arch_recipe(arch, self.recipe)
        kind = _part_kind(arecipe)
        if kind is None or arch.get("parts") is None:
            raise _err("not_part_recipe", 409)
        if kind == "lumen":
            raise _err("regions_not_for_lumen", 409)
        if self._photo_settings(img).get("recipe") != arch["settings"].get("recipe"):
            raise _err("parts_recipe_stale", 409)
        return arch, arecipe

    def _regions_answer(self, img, changed, text="", outlines=False):
        out = self._edit_view(img, changed, text)
        out.update(self._parts_extra(img, outlines=outlines))
        return out

    def _accept_regions(self, img, entry):
        self._apply(img, entry, True)
        self._push(img, entry)
        img.version += 1

    def regions(self, image_id, body):
        """POST /api/images/<id>/regions(설계 4.1). body: {'action', 'base_version', ...}.
        작업을 만들지 않고 값만 다시 셉니다. 돌려주는 값은 _edit_view 의 키에 regions·parts·values·region_file 을 더한
        것(add 는 region_clip, set_source 는 missing·settings 도)."""
        if not isinstance(body, dict):
            body = {}
        with self.lock:
            self._check_no_batch()            # 모두 분석 중에는 받지 않음(DESIGN_P7 2.6)
            img = self._img(image_id)
            self._check_version(img, body.get("base_version"))
            self._check_idle(img)
            action = body.get("action")
            if not isinstance(action, str) or action not in REGION_ACTIONS:
                raise _err("bad_region_action", detail="action: %r" % (action,))
            if action == "set_source":
                return self._set_part_source(img, body)
            arch, arecipe = self._region_arch(img)
            if action == "add":
                return self._add_region(img, arch, arecipe, body)
            cache = self._drawn(img)
            owners = cache["owners"]
            if action == "remove":
                rid = body.get("region_id")
                ids = [r["id"] for r in img.regions]
                if not isinstance(rid, str) or rid not in ids:
                    raise _err("unknown_region", detail="region_id: %r" % (rid,))
                drop = [rid]
                owner = owners[rid]["object"]
                text = _label_text([owner], "영역 지우기") if owner is not None else "영역 지우기"
            elif action == "clear_objects":
                labels = body.get("labels")
                if (not isinstance(labels, list) or not labels
                        or any(isinstance(k, bool) or not isinstance(k, int) for k in labels)):
                    raise _err("bad_labels", detail="labels: %r" % (labels,))
                unknown = sorted(set(labels) - self._labels_in_result(img))
                if unknown:
                    raise _err("unknown_label", detail="번호: %s" % unknown)
                want = set(labels)
                drop = [r["id"] for r in img.regions if owners[r["id"]]["object"] in want]
                text = _label_text(sorted({owners[rid]["object"] for rid in drop}), "영역 지우기") if drop else ""
            elif action == "clear_orphans":
                drop = [r["id"] for r in img.regions if owners[r["id"]]["object"] is None]
                text = REGION_ORPHANS_TEXT % len(drop)
            else:                                   # clear_all
                drop = [r["id"] for r in img.regions]
                text = REGION_ALL_TEXT % len(drop)
            if not drop:
                return self._regions_answer(img, [])
            gone = set(drop)
            entry = {"kind": "regions", "op": "remove", "text": text,
                     "items": [(i, r) for i, r in enumerate(img.regions) if r["id"] in gone]}
            self._accept_regions(img, entry)
            return self._regions_answer(img, ["regions"], text)

    def _add_region(self, img, arch, arecipe, body):
        if self._part_source(img, arecipe) != "draw":
            raise _err("draw_not_chosen", 409)
        points = body.get("points")
        shape = arch["shape"]
        code = engine.polygon_problem(points, shape)
        if code is not None:
            raise _err("region_" + code)
        if len(img.regions) >= region_files.MAX_REGIONS:
            raise _err("too_many_regions", 409)
        pts = region_files.frozen_points(engine.clean_points(points))
        self._drawn(img)                            # 지금 영역의 캐시를 맞춰 둡니다(새 영역만 더 셈)
        # 새 다각형의 줄만 한 번 풀어 주인 정하기·잘림 세기·배 값 더하기가 함께 씁니다(검증 F5)
        labels_rows = _RowsMemo(functools.partial(unpack_rows, arch["packed"]))
        owner, overlap, others, on_ex = engine.assign_owner(pts, shape, labels_rows,
                                                            self._excluded_boxes(arch["result"]))
        if owner is None:
            raise _err("region_on_excluded" if on_ex else "region_no_object")
        filled, kept = engine.clip_counts(pts, shape, labels_rows, owner)
        img.region_serial += 1
        region = {"id": "r%d" % img.region_serial, "points": pts, "drawn_at": _now_text()}
        text = _label_text([owner], "영역 그리기")
        entry = {"kind": "regions", "op": "add", "text": text, "items": [(len(img.regions), region)]}
        known = {region["id"]: {"object": owner, "overlap_px": int(overlap), "others": dict(others),
                                "on_excluded": False}}
        # 새 영역을 넣은 목록으로 캐시를 먼저 맞춥니다(주인을 다시 정하지 않고 그 물체만 다시 셈). 목록은 기록을 적용하는
        # _apply 가 바꾸므로 여기서는 잠시 넣었다 돌려 둡니다. 캐시의 key 는 넣은 뒤의 목록과 같아 그대로 쓰입니다
        img.regions = img.regions + [region]
        self._drawn(img, known=known, labels_rows=labels_rows)
        img.regions = img.regions[:-1]
        self._accept_regions(img, entry)
        out = self._regions_answer(img, ["regions"], text)
        # others_px: 그린 영역 가운데 다른 물체의 픽셀 수(화면 알림이 잘린 까닭을 바르게 말하게, 검증 UI-P6-03)
        out["region_clip"] = {"filled_px": int(filled), "kept_px": int(kept),
                              "others_px": int(sum(int(v) for v in others.values()))}
        return out

    def _set_part_source(self, img, body):
        settings = self._photo_settings(img)
        recipe = self._recipe_of(settings)
        kind = _part_kind(recipe)
        if kind is None:
            raise _err("not_part_recipe", 409)
        if kind == "lumen":
            raise _err("regions_not_for_lumen", 409)
        source = body.get("source")
        if not isinstance(source, str) or source not in engine.PART_SOURCES:
            raise _err("bad_part_source", detail="source: %r" % (source,))
        changed, text = [], ""
        if source != self._part_source(img, recipe):
            entry = {"kind": "part_source", "text": PART_SOURCE_TEXT[source], "source_before": img.part_source,
                     "source_after": source}
            self._accept_regions(img, entry)
            changed, text = ["part_source"], entry["text"]
        out = self._regions_answer(img, changed, text, outlines=True)
        pend = img.pending
        out["missing"] = self._missing_for(recipe, settings, source)
        out["settings"] = self._settings_view(img.settings, img.scale.get("mm_per_px"),
                                              pend["settings"] if pend else None,
                                              source=self._img_source(img, img.settings))
        return out

    # -- 기록(되돌리기) ----------------------------------------------------------

    def _referenced(self, img):
        refs = set()
        if img.analysis is not None:
            refs.add(img.analysis)
        for entry in img.undo + img.redo:
            for side in ("before", "after"):
                snap = entry.get(side)
                if snap and snap.get("analysis") is not None:
                    refs.add(snap["analysis"])
        return refs

    def _push(self, img, entry):
        """새 동작을 기록합니다. 다시 하기 기록을 비우고, 100단계·보관본 10개를 넘으면 오래된 것부터 지웁니다."""
        img.undo.append(entry)
        img.redo = []
        while len(img.undo) > HISTORY_LIMIT:
            img.undo.pop(0)
        refs = self._referenced(img)
        while len(refs) > ARCHIVE_LIMIT and img.undo:
            img.undo.pop(0)
            refs = self._referenced(img)
        for aid in list(img.archives):
            if aid not in refs:
                del img.archives[aid]

    def _restore(self, img, snap):
        img.scale = copy.deepcopy(snap["scale"])
        img.settings = copy.deepcopy(snap["settings"])
        img.analysis = snap["analysis"]
        img.user_excluded = set(snap["user_excluded"])
        if self._is_current(img) and self._cache.get("labels_aid") != img.analysis:
            self._cache["labels"] = None
            self._cache["labels_aid"] = None

    @staticmethod
    def _changed_parts(a, b):
        parts = []
        if not _same_scale(a["scale"], b["scale"]):
            parts.append("scale")
        if a["analysis"] != b["analysis"] or a["settings"] != b["settings"]:
            parts.append("analysis")
        if list(a["user_excluded"]) != list(b["user_excluded"]):
            parts.append("exclusions")
        # Phase 5(DESIGN_P5 2.5): 표본색·레시피가 다르면 알림(종자 형태 흐름에서는 생기지 않음)
        sa, sb = a["settings"] or {}, b["settings"] or {}
        if sa.get("samples") != sb.get("samples"):
            parts.append("samples")
        if sa.get("recipe") != sb.get("recipe"):
            parts.append("recipe")
        return parts

    def _apply_regions(self, img, entry, forward):
        """기록 kind 'regions'(설계 3.6): add 를 앞으로·remove 를 뒤로 → 그 자리에 넣음, 반대 → 그 id 들을 뺌."""
        items = entry["items"]
        if (entry["op"] == "add") == forward:
            new = list(img.regions)
            for pos, region in items:               # 자리 오름차순이라 차례로 넣으면 원래 자리가 됩니다
                assert pos <= len(new)
                new.insert(pos, region)
            img.regions = new
        else:
            gone = {region["id"] for _, region in items}
            assert gone <= {r["id"] for r in img.regions}
            img.regions = [r for r in img.regions if r["id"] not in gone]

    def _apply(self, img, entry, forward):
        # Phase 6(설계 3.6): 영역·배 재는 법 기록은 스냅숏을 쓰지 않습니다
        if entry["kind"] == "regions":
            self._apply_regions(img, entry, forward)
            self._write_region_file(img)
            return ["regions"]
        if entry["kind"] == "part_source":
            img.part_source = entry["source_after"] if forward else entry["source_before"]
            return ["part_source"]
        if entry["kind"] in ("exclude", "include"):
            labels = set(entry["labels"])
            if (entry["kind"] == "exclude") == forward:
                img.user_excluded |= labels
            else:
                img.user_excluded -= labels
            return ["exclusions"]
        before = img.snapshot()
        self._restore(img, entry["after"] if forward else entry["before"])
        rid = img.settings.get("recipe") if img.settings else None
        if rid in self.current_samples:
            if entry["kind"] == "samples":
                # '표본색 바꾸기' 항목만 지금 표본색을 바꿉니다(DESIGN_P5 2.3 의 2번)
                self.current_samples[rid] = copy.deepcopy(img.settings.get("samples") or [])
                self._sync_unanalyzed(rid, except_id=img.id)
            elif img.analysis is None and img.settings.get("samples") != self.current_samples[rid]:
                # 분석 전 상태로 가는 다른 항목은 samples 를 지금 표본색으로 둡니다(2.3, 고침 C-05)
                img.settings["samples"] = copy.deepcopy(self.current_samples[rid])
        return self._changed_parts(before, img.snapshot())

    @staticmethod
    def _screen_warning(w, res, excluded, own_suggested=False):
        """엔진 경고 하나 → 화면 사본(권고·message 를 화면 글로, 라벨 kind). 뺄 물체 후보 알림 둘은 사용자가 뺀 물체를
        빼고 다시 셉니다(screen_mark_warning, 재수정 2차 R-01). 중간색 알림도 같습니다(screen_midtone_warning, Phase 11
        재수정 1차). own_suggested: 그 결과를 이 사진에서 자동으로 찍은 점만으로 냈는지(_own_suggested). 참이면 large_object
        사본에 'own_suggested': True 를 붙이고 표본을 다시 찍으라는 첫 문장을 LARGE_AFTER_SUGGEST_ADVICE 로 바꿉니다(화면은
        이때 [표본 자동 찍기]를 두지 않음. 재수정 1차 V11UI-02)."""
        item = {k: copy.deepcopy(w.get(k)) for k in ("code", "level", "banner", "message", "advice", "details")}
        details = item["details"] if isinstance(item["details"], dict) else {}
        if (item["code"] == "large_object" and not details.get("labels") and details.get("edge_excluded")
                and isinstance(item["advice"], str)):
            # 빠진 큰 물체만 있으면 '사진에서 큰 물체의 윤곽선을' 볼 수 없습니다(윤곽선 없음, 갈래 E11 넘김 (1))
            item["advice"] = item["advice"].replace(SCREEN_SENTENCES["large_object"][0][0], LARGE_EDGE_ONLY_SENTENCE)
        if item["code"] == "large_object" and own_suggested:
            item["own_suggested"] = True
            if isinstance(item["advice"], str):
                item["advice"] = item["advice"].replace(LARGE_SAMPLES_FIRST_SENTENCE, LARGE_AFTER_SUGGEST_ADVICE, 1)
        item["advice"] = screen_advice(item["code"], item["advice"])
        item["message"] = screen_message(item["code"], item["message"], item["details"])
        item["kind"] = notice_kind(item)
        if item["code"] in OBJECT_MARK_CODES:
            item = screen_mark_warning(item, res.get("objects") or [], excluded)
        item = screen_midtone_warning(item, excluded)
        return item

    def _mark_warnings(self, img):
        """뺀 물체가 바뀌는 요청의 답에 붙이는, 지금 뺀 물체로 센 뺄 물체 후보 알림(/result 의 warnings 안 같은 code 의 것과
        같은 글. 재수정 2차 R-01). 분석하지 않았거나 결과에 그 알림이 없으면 []."""
        if img.analysis is None:
            return []
        res = img.archives[img.analysis]["result"]
        # 중간색 알림도 뺀 물체로 다시 셉니다(Phase 11 재수정 1차 V11UI-06. 화면 app.js 는 같은 code 의 알림을 바꿈)
        return [self._screen_warning(w, res, img.user_excluded) for w in res.get("warnings") or []
                if w.get("code") in OBJECT_MARK_CODES or w.get("code") == "background_midtone_category"]

    def _edit_view(self, img, changed, done_text=""):
        out = {"image_id": img.id, "version": img.version, "status": img.status(),
               "user_excluded": sorted(img.user_excluded),
               "summary": self._summary(img) if img.analysis is not None else None,
               "history": img.history(), "changed": changed, "done_text": done_text,
               "scale": copy.deepcopy(img.scale)}
        # 재수정 2차(R-01): 뺄 물체 후보 알림 둘을 지금 뺀 물체로 센 화면 사본. 화면은 같은 code 의 알림만 바꿉니다.
        # 결과에 그 알림이 있는 사진의 답에만 붙입니다(그 밖의 사진은 예전과 같은 키. 다시 셀 알림이 없음)
        marks = self._mark_warnings(img)
        if marks:
            out["mark_warnings"] = marks
        # Phase 6(설계 3.10): 보관본 레시피에 parts 가 있는 사진만 regions·parts·values·region_file 을 더합니다
        if img.analysis is not None and img.archives[img.analysis].get("parts") is not None and _parts_of(
                self._arch_recipe(img.archives[img.analysis], self.recipe)) is not None:
            out.update(self._parts_extra(img))
        return out

    def _labels_in_result(self, img):
        return {int(r["Label"]) for r in img.archives[img.analysis]["result"]["rows"]}

    def edit(self, image_id, body):
        """POST /api/images/<id>/edit. body: {'action': 'exclude'|'include', 'labels': [번호, …], 'base_version'}.

        돌려주는 값: {'image_id', 'version', 'status', 'user_excluded', 'summary', 'history', 'changed', 'done_text',
                     'scale', 'mark_warnings'}. 바뀐 것이 없으면(이미 뺀 번호를 또 빼기 등) 판 번호를 올리지 않고 changed 는 [].
        'mark_warnings' 는 뺄 물체 후보 알림 둘을 지금 뺀 물체로 센 화면 사본입니다(/result 의 warnings 안 같은 code 의 것과
        같음, Phase 10 재수정 2차 R-01). 결과에 그 알림이 있는 사진의 답에만 있습니다.
        """
        action = body.get("action")
        if action not in ("exclude", "include"):
            raise _err("bad_action", detail="action: %r" % (action,))
        labels = body.get("labels")
        if (not isinstance(labels, list) or not labels
                or any(isinstance(k, bool) or not isinstance(k, int) for k in labels)):
            raise _err("bad_labels", detail="labels: %r" % (labels,))
        with self.lock:
            self._check_no_batch()            # 모두 분석 중에는 받지 않음(DESIGN_P7 2.6)
            img = self._img(image_id)
            self._check_version(img, body.get("base_version"))
            self._check_idle(img)
            if img.analysis is None:
                raise _err("not_analyzed", 409)
            unknown = sorted(set(labels) - self._labels_in_result(img))
            if unknown:
                raise _err("unknown_label", detail="번호: %s" % unknown)
            if action == "exclude":
                change = sorted({k for k in labels if k not in img.user_excluded})
            else:
                change = sorted({k for k in labels if k in img.user_excluded})
            if not change:
                return self._edit_view(img, [])
            entry = {"kind": action, "labels": change,
                     "text": _label_text(change, "빼기" if action == "exclude" else "되살리기")}
            self._apply(img, entry, True)
            self._push(img, entry)
            img.version += 1
            return self._edit_view(img, ["exclusions"], entry["text"])

    def undo(self, image_id, base_version):
        """POST /api/images/<id>/undo. 돌려주는 값은 edit 과 같습니다(done_text 는 되돌린 동작의 글)."""
        with self.lock:
            self._check_no_batch()            # 모두 분석 중에는 받지 않음(DESIGN_P7 2.6)
            img = self._img(image_id)
            self._check_version(img, base_version)
            self._check_idle(img)
            if not img.undo:
                raise SessionError("nothing_to_undo", "되돌릴 것이 없습니다.",
                                   "물체를 빼거나 설정을 바꾼 뒤에 되돌릴 수 있습니다.", 409)
            entry = img.undo.pop()
            changed = self._apply(img, entry, False)
            img.redo.append(entry)
            img.version += 1
            return self._edit_view(img, changed, entry["text"])

    def redo(self, image_id, base_version):
        """POST /api/images/<id>/redo. 돌려주는 값은 edit 과 같습니다."""
        with self.lock:
            self._check_no_batch()            # 모두 분석 중에는 받지 않음(DESIGN_P7 2.6)
            img = self._img(image_id)
            self._check_version(img, base_version)
            self._check_idle(img)
            if not img.redo:
                raise SessionError("nothing_to_redo", "다시 할 것이 없습니다.", "되돌리기를 한 뒤에 다시 할 수 있습니다.", 409)
            entry = img.redo.pop()
            changed = self._apply(img, entry, True)
            img.undo.append(entry)
            img.version += 1
            return self._edit_view(img, changed, entry["text"])

    # -- 결과 보기 -------------------------------------------------------------

    @staticmethod
    def _definitions(sg):
        """화면에 보내는 정의 목록: SG 값이 있으면(sg 가 참) 네 정의(SCREEN_DEFINITIONS), 없으면 앞의 셋."""
        return list(SCREEN_DEFINITIONS if sg else IMAGEJ_DEFINITIONS)

    def _screen_definition(self, sg, recipe=None):
        """화면에 먼저 보이는 정의: 레시피의 기본 정의(seed_shape 는 Feret, 추천 13). 그 정의가 이 응답의 정의 목록
        (_definitions(sg))에 없으면(SG 값이 없는데 기본 정의가 'SG') 첫 정의(Feret)입니다.
        recipe : 정의를 가져올 레시피 dict(None 이면 세션 지금 레시피. 결과 보기는 보관본의 레시피 사본, DESIGN_P5 4.7)."""
        d = (self.recipe if recipe is None else recipe)["definition"]
        names = self._definitions(sg)
        return d if d in names else names[0]

    @staticmethod
    def _has_sg(res):
        """분석 결과에 SG 값(엔진의 'sg_rows', 종자 레시피)이 있으면 True."""
        return res.get("sg_rows") is not None

    @staticmethod
    def _arch_recipe(arch, fallback):
        """보관본의 레시피 사본(DESIGN_P5 2.1). Phase 5 전에 만든 보관본은 없으므로 fallback."""
        return arch.get("recipe") or fallback

    def _color_info(self, arch):
        """보관본의 색 열 정보(DESIGN_P5 4.1·4.3): (범주 이름(배경 뺌), 평균색 열인지, ratios, colors).
        열은 보관본 레시피의 표지(kind 'samples' → 색 범주, with_color → 평균색)로만 켭니다."""
        recipe = self._arch_recipe(arch, self.recipe)
        res = arch["result"]
        ratios = res.get("ratios") if _is_samples_recipe(recipe) else None
        colors = res.get("colors") if recipe.get("with_color") else None
        cats = ()
        if ratios is not None:
            bg = {c["name"] for c in arch.get("categories") or [] if c.get("background")}
            cats = tuple(n for n in res.get("category_names") or [] if n not in bg)
        return cats, colors is not None, ratios, colors

    def _arch_columns(self, arch):
        """보관본 결과의 화면 열(정의는 보관본 레시피, 색 열은 _color_info).
        Phase 6(설계 5.1·5.2): 보관본 레시피에 parts 가 있으면 부분 영역 열을 더하고, 배 레시피이면 parts.category
        범주의 색 범주 열(배_px, 배_비율_%)과 parts.rest_category('배유') 범주의 열은 뺍니다(R1, _color_info 는 그대로)."""
        res = arch["result"]
        cats, color, _, _ = self._color_info(arch)
        recipe = self._arch_recipe(arch, self.recipe)
        parts = _parts_of(recipe) if arch.get("parts") is not None else None
        kinds = ()
        if parts is not None:
            kinds = (parts["kind"],)
            if parts["kind"] == "embryo":
                hide = _fixed_part_categories(parts)          # '배'·'배유'(R1)
                cats = tuple(n for n in cats if n not in hide)
        return self._columns(res["unit"], self._has_sg(res), cats, color, recipe, parts=kinds)

    def _columns(self, unit, sg=False, categories=(), color=False, recipe=None, parts=()):
        """화면 표의 열 정의. 순서는 결과 파일의 시트 1 과 같습니다(레시피 기본 정의 먼저, SG 열은 맨 끝).

        sg 가 참이면(결과에 SG 값이 있으면) SG 여섯 열(길이 SG_L, 폭 SG_W, 장폭비 SG_LWR, 면적 SG_AS, 둘레 SG_PL,
        원형도 SG_CS. group 'SG')을 맨 끝에 더합니다(SG 화면 단계 A). 앞의 16열(Feret·타원·사각형과 정의 밖 열)은
        sg 와 상관없이 key·순서·값이 같습니다. SG 열에만 'source': 'sg' 와 'replaces'(SG_REPLACES: SG 를 고른 표에서
        맡는 ImageJ 열의 key 또는 None)가 있습니다. SG 면적(SG_AS)은 px 단위에서도 0.5 px² 단위의 값(윤곽 다각형의
        넓이)이라 자릿수를 1로 둡니다(ImageJ 면적은 픽셀 수라 0).
        Phase 5(DESIGN_P5 4.3): categories·color 를 주면 무게중심 다음(SG 열 앞)에 색 범주·평균색 열을 더합니다
        ('source': 'color', 'category', 'field'). recipe 는 정의 문구를 가져올 레시피(보관본의 레시피 사본)."""
        definition = self._screen_definition(sg, recipe)
        cols = []
        for c in engine.sheet1_columns(unit, definition, sg=sg, categories=categories, color=color, parts=parts):
            if c["id"] in ("image", "Label"):
                continue
            if c.get("source") == "color":
                cols.append(_color_column(c))
                continue
            if c.get("source") == "part":
                cols.append(_part_column(c, unit))
                continue
            ratio = c.get("ratio")
            is_sg = c.get("source") == "sg"
            if c["kind"] == "area" and unit == "px":
                digits = 1 if is_sg else 0
            else:
                digits = 3
            col = {
                "key": c["id"], "name": SCREEN_NAMES.get(c["id"], c["id"]), "unit": c["unit"] or "",
                "imagej": c["imagej"], "digits": digits,
                "group": c["group"], "role": _ROLES.get(c["id"]), "kind": c["kind"], "file_name": c["name"],
                "engine_key": c["key"], "ratio_of": list(ratio) if ratio else None,
            }
            if is_sg:
                col["source"] = "sg"
                col["replaces"] = SG_REPLACES.get(c["id"])
            cols.append(col)
        return cols

    @staticmethod
    def _row_values(cols, row, sg_row=None, color_row=None):
        """엔진 행 하나 → {열 key: 값}. 잰 값 그대로이고, 장폭비_Feret·장폭비_사각형만 이 표의 두 값으로 나눕니다
        (plantimg.export 와 같은 계산). 유한하지 않은 값은 None(JSON null)입니다.
        SG 열('source': 'sg')의 값은 같은 번호의 sg_rows 행(sg_row)의 값 그대로입니다(SG_LWR 도 다시 나누지 않음).
        잴 수 없는 물체(값 NaN)는 None 입니다."""
        values = {}
        for c in cols:
            if c.get("source") == "color":
                values[c["key"]] = _color_cell(c, color_row)
            elif c.get("source") == "part":
                values[c["key"]] = None             # 부분 영역 값은 부르는 쪽이 채웁니다(_part_values)
            elif c.get("source") == "sg":
                values[c["key"]] = _finite(sg_row.get(c["engine_key"])) if sg_row is not None else None
            elif c["engine_key"] is not None:
                values[c["key"]] = _finite(row.get(c["engine_key"]))
            else:
                num, den = values.get(c["ratio_of"][0]), values.get(c["ratio_of"][1])
                values[c["key"]] = _finite(num / den) if (num is not None and den is not None and den != 0.0) else None
        return values

    @staticmethod
    def _sg_by_label(res):
        """결과의 sg_rows → {물체 번호: 행}. SG 값이 없으면 빈 dict."""
        return {int(r["label"]): r for r in res.get("sg_rows") or []}

    def _result_values(self, res, cols, arch=None):
        """결과의 모든 행 → {물체 번호: {열 key: 값}}(_row_values). SG 열은 같은 번호의 sg_rows 행에서 가져옵니다.
        arch(보관본)를 주면 색 열 값도 넣습니다."""
        sg = self._sg_by_label(res)
        color = self._color_info(arch) if arch is not None else None
        return {int(r["Label"]): self._row_values(cols, r, sg.get(int(r["Label"])),
                                                  _color_row(color, int(r["Label"])))
                for r in res["rows"]}

    def _summary(self, img, cols=None, values=None):
        arch = img.archives[img.analysis]
        res = arch["result"]
        sg = self._has_sg(res)
        cols = cols if cols is not None else self._arch_columns(arch)
        if values is None:
            values = self._result_values(res, cols, arch)
            if any(c.get("source") == "part" for c in cols):
                now = self._parts_now(img, arch)
                for label, v in values.items():
                    v.update(self._part_values(cols, now, label))
        kept = [v for k, v in values.items() if k not in img.user_excluded]
        means = {}
        for c in cols:
            vals = [v[c["key"]] for v in kept if v[c["key"]] is not None]
            means[c["key"]] = math.fsum(vals) / len(vals) if vals else None
        counts = res.get("counts") or {}
        return {
            "n": len(kept), "n_measured": len(values), "user_excluded": sorted(img.user_excluded),
            "n_user_excluded": len(img.user_excluded), "auto_excluded": len(res.get("excluded") or []),
            "excluded_edge": int(counts.get("excluded_edge", 0)), "excluded_small": int(counts.get("excluded_small", 0)),
            "absorbed_objects": int(counts.get("absorbed_objects", 0)),
            "released_kept": int(counts.get("released_kept", 0)),
            "means": means, "unit": res["unit"],
            "definition": self._screen_definition(sg, self._arch_recipe(arch, self.recipe)),
        }

    @staticmethod
    def _hole_notices(counts):
        out = []
        absorbed = int(counts.get("absorbed_objects", 0))
        kept = int(counts.get("released_kept", 0))
        if absorbed > 0:
            out.append(_notice("holes_absorbed", "info", HOLES_ABSORBED_TEXT % absorbed,
                               details={"absorbed_objects": absorbed}))
        if kept > 0:
            out.append(_notice("holes_released", "info", HOLES_RELEASED_TEXT % kept, details={"released_kept": kept}))
        return out

    def result(self, image_id):
        """GET /api/images/<id>/result: 지금 쓰는 분석 결과(열 정의, 행, 요약, 주의·알림, 뺀 물체, 기록 상태).

        행(rows)은 분석에서 잰 모든 물체이고, 내가 뺀 물체는 'user_excluded': true 로 남깁니다(화면은 회색 행).
        values 에는 세 정의(Feret·타원·사각형)의 값이 모두 들어 있어 화면이 정의를 바꿔 볼 수 있습니다.

        SG 값(SG 화면 단계 A, 2026-12-10). 결과에 엔진의 sg_rows 가 있으면(종자 레시피)
        - 'sg_measured' 가 true 이고 'definitions' 맨 뒤에 'SG' 가 있습니다. 'definition'(먼저 보일 정의)은 레시피
          기본 정의 그대로입니다(seed_shape 는 Feret).
        - 'columns' 맨 끝에 SG 여섯 열(group 'SG', 'source': 'sg', 'replaces', _columns 참고)이 있고, rows[].values 에
          같은 key(SG_L, SG_W, SG_LWR, SG_AS, SG_PL, SG_CS)로 sg_rows 의 값이 그대로 들어 있습니다(NaN 은 null).
          summary.means 에도 SG 열의 평균이 있습니다.
        - rows[].sg_lines 는 그 물체의 sg_rows 'SG_draw' 그대로입니다({'L': [[x, y], [x, y]], 'W': [[x, y], [x, y]],
          'CG': [x, y], 'IS': [x, y]}, OpenCV 방식 픽셀 좌표: 정수 = 픽셀 중심). 잴 수 없는 물체는 null 입니다.
        SG 값이 없으면 'sg_measured' 는 false, 정의는 세 개, SG 열은 없고 rows[].sg_lines 는 모두 null 입니다.
        'thin' 은 이 분석의 까락·지경 제거 보기(_thin_view: 세기, 모양, 지운 폭 px·mm, 지운 픽셀 수, 사라진 조각 수)입니다.
        """
        with self.lock:
            img = self._img(image_id)
            if img.analysis is None:
                raise _err("not_analyzed", 404)
            arch = img.archives[img.analysis]
            res = arch["result"]
            sg = self._has_sg(res)
            arecipe = self._arch_recipe(arch, self.recipe)
            cols = self._arch_columns(arch)
            color = self._color_info(arch)
            sg_rows = self._sg_by_label(res)
            now = self._parts_now(img, arch)           # Phase 6: 보관본 레시피에 parts 가 없으면 None
            flags = {int(o["label"]): list(o.get("flags") or []) for o in res.get("objects") or []}
            geom = {g["label"]: g for g in arch["geometry"]}
            values = {}
            rows = []
            for r in res["rows"]:
                label = int(r["Label"])
                sg_row = sg_rows.get(label)
                v = self._row_values(cols, r, sg_row, _color_row(color, label))
                if now is not None:
                    v.update(self._part_values(cols, now, label))
                values[label] = v
                f = flags.get(label, [])
                # 물체마다 한 글자, QA 그림과 같은 우선순위 '?' > '△' > '싸' > '!'(Phase 10 P10-3, qa.mark_for_flags)
                mark = mark_for_flags(f)
                g = geom.get(label, {})
                draw = sg_row.get("SG_draw") if sg_row is not None else None
                rows.append({"label": label, "values": v, "flags": f, "mark": mark,
                             "user_excluded": label in img.user_excluded,
                             "bbox": g.get("bbox"), "anchor": g.get("anchor"), "area_px": g.get("area_px"),
                             "sg_lines": copy.deepcopy(draw) if isinstance(draw, dict) else None})
                if now is not None:
                    rows[-1]["part"] = self._row_part(img, now, label)
            auto_excluded = [{"reason": e.get("reason"), "tag": engine.EXCLUDED_TAGS.get(e.get("reason"), e.get("reason")),
                              "bbox": e.get("bbox"), "area_px": e.get("area_px"), "area_mm2": e.get("area_mm2"),
                              "centroid": e.get("centroid"), "first_pixel": e.get("first_pixel")}
                             for e in res.get("excluded") or []]
            own = self._own_suggested(arch.get("settings") or {}, img)
            warnings_out = [self._screen_warning(w, res, img.user_excluded, own) for w in res.get("warnings") or []]
            lost = engine.suggest_lost_groups((arch.get("settings") or {}).get("samples"), img.name) if own else []
            if lost:
                warnings_out.append(self._suggest_lost_notice(lost, arch.get("mm_per_px")))
            sug = arch.get("suggest")
            if sug is not None and not sug.get("ok"):
                # 모두 분석의 사진마다 표본 자동 찍기 실패(P11-G). 엔진 경고가 아니라 화면 '주의'이고 결과표·warnings 에는
                # 넣지 않습니다. QA 그림 주의 줄에는 내보내기가 기록(sample_suggestion)을 보고 같은 짧은 글을 적습니다
                # (export.SUGGEST_FAILED_QA_BANNER, 재수정 1차 F11-8. 재수정 2차 R11-1-N3 에서 주석을 바로잡음)
                warnings_out.append(_notice(
                    "suggest_failed", "warning", SUGGEST_BATCH_FAILED_MESSAGE % (sug.get("reason") or ""),
                    SUGGEST_BATCH_FAILED_ADVICE % (sug.get("template_image") or ""),
                    banner=SUGGEST_BATCH_FAILED_BANNER, details={"code": sug.get("code")}))
            warnings_out += self._hole_notices(res.get("counts") or {})
            warnings_out += self._read_note_notices(img.read_notes)
            parts_screen = self._parts_screen(img, arch, now) if now is not None else None
            if parts_screen is not None:
                # 2.8 의 경고는 기존 warnings 목록에도 같은 꼴로(설계 4.5)
                warnings_out += copy.deepcopy(parts_screen["warnings"])
            auto = res.get("auto_info") or {}
            objects_cond = (res.get("conditions") or {}).get("objects") or {}
            settings_view = {"method": arch["settings"]["method"], "value": arch["settings"]["value"],
                             "given": dict(arch["settings"]["given"]),
                             "resolved": {k: objects_cond.get(k) for k in engine.SETTING_KEYS},
                             # Phase 5(DESIGN_P5 2.5): 분석에 쓴 레시피·표본색(보관본 설정·레시피 사본)
                             "recipe": arch["settings"].get("recipe", arecipe.get("id")),
                             "recipe_name": arecipe["name"],
                             "recipe_kind": arecipe["segmentation"].get("kind", "auto_threshold")}
            if _is_samples_recipe(arecipe):
                settings_view["samples"] = copy.deepcopy(arch["settings"].get("samples") or [])
            out = {
                "image_id": img.id, "version": img.version, "status": img.status(), "analysis_id": arch["id"],
                "analyzed_at": arch["analyzed_at"], "unit": res["unit"],
                "definition": self._screen_definition(sg, arecipe), "definitions": self._definitions(sg),
                "sg_measured": sg,
                "columns": cols, "rows": rows, "auto_excluded": auto_excluded,
                "summary": self._summary(img, cols, values), "warnings": warnings_out,
                "threshold": {"method": auto.get("method"), "value": auto.get("threshold"),
                              "bin": auto.get("threshold_bin"),
                              "background_rgb": list(auto["background_rgb"]) if auto.get("background_rgb") is not None
                              else None,
                              "background_source": auto.get("background_source"),
                              "difference_min": auto.get("difference_min"), "difference_max": auto.get("difference_max"),
                              "note": auto.get("note", "")},
                "history": img.history(), "scale": copy.deepcopy(arch["scale"]),
                "min_area": self._min_area_view(arch["settings"], arch["mm_per_px"],
                                                used=objects_cond.get("min_area_used")),
                "settings": settings_view, "counts": dict(res.get("counts") or {}),
                "thin": self._thin_view(arch["settings"], arch["mm_per_px"], cond=objects_cond,
                                        counts=res.get("counts") or {}),
                "width": arch["shape"][1], "height": arch["shape"][0],
            }
            # Phase 5: 범주·평균 색이 있는 결과에만 더하는 맨 위 키(DESIGN_P5 2.5)
            if color[2] is not None and arch.get("categories") is not None:
                out["categories"] = copy.deepcopy(arch["categories"])
                if arch.get("overlay") is not None:
                    out["category_overlay"] = dict(arch["overlay"], analysis_id=arch["id"])
            if color[1]:
                out["colors_measured"] = True
            if parts_screen is not None:
                out["parts"] = parts_screen
            return out

    def outlines(self, image_id):
        """GET /api/images/<id>/outlines: (윤곽 2진 꼴 bytes(plantimg.app.viewer.encode_outlines), 판 번호)."""
        with self.lock:
            img = self._img(image_id)
            if img.analysis is None:
                raise _err("not_analyzed", 404)
            return img.archives[img.analysis]["outlines"], img.version

    # -- 내보내기 --------------------------------------------------------------

    def request_export(self, image_ids=None, definition=None, batch_record=None):
        """POST /api/export: 분석한 사진 모두(또는 image_ids)를 결과 폴더 하나로 내보내는 작업(결정 P4-5).

        '다시 분석 필요'(stale)·분석 중인 사진은 넣지 않고 left_out 에 적습니다. image_ids 를 주면 그 가운데 분석하지
        않은 사진도 left_out 에 적습니다. 넣을 사진이 없으면 SessionError(400, 'no_images', left_out 함께).
        definition(SG 화면 단계 A, 2026-12-10): 화면이 보고 있는 길이·폭 정의(선택). _export_definition 의 규칙으로
        내보낼 정의를 정합니다. 'SG' 이고 넣을 사진 모두에 SG 값이 있을 때만 'SG' 로 내보내고(QA 그림에 SG 길이·폭 선이
        들어가고 분석 조건의 기본 정의가 SG. 결과표의 열 순서는 Feret 과 같음), 빠지거나(None) 다른 정의이면 레시피의
        기본 정의입니다(예전과 같음). 엔진의 네 정의 밖의 값이면 SessionError(400, 'bad_definition')입니다.
        돌려주는 값: {'job_id', 'image_ids', 'left_out': [{'id', 'name', 'status', 'reason', 'advice'}], 'definition'}
        작업 결과: {'export_id', 'folder', 'folder_name', 'files', 'n_rows', 'images', 'exported_at', 'left_out',
                   'definition'(내보낸 정의), 'qa_lines'(QA 그림에 SG 길이·폭 선을 넣었으면 true)}
        같은 기록이 GET /api/state 의 'last_export' 에도 남습니다('left_out' 포함, 검증 R1-03).
        막는 경우(단위 섞임, 같은 이름, 원본이 바뀜 등)는 작업 오류로 plantimg.export.ExportError 의 code·message·advice
        를 보냅니다. 다만 화면에서 할 수 없는 권고는 EXPORT_ADVICE 의 글로 바꿉니다('out_in_source'). 화면에서만 할 수
        있는 다른 길이 있으면 EXPORT_ADVICE_MORE 의 한 문장을 권고 뒤에 덧붙입니다('unit_mixed': 목록에서 빼기).
        'same_name' 이면 작업 오류에 'folders': [{'folder', 'image_ids', 'names'}](내보내려던 사진의 폴더별 묶음)를
        더합니다. 화면은 이것으로 폴더마다 image_ids 를 보내 한 폴더씩 내보낼 수 있습니다.
        Phase 7(DESIGN_P7 2.7·4.8): 모두 분석에서 실패한 사진(batch_failed)은 앞선 보관본이 있어도 넣지 않고 left_out
        ('batch_failed_left_out')에 적습니다. batch_record 는 명령줄 일괄 처리만 주는 dict 이고, 주면 export_results 에
        batch= 로 넘겨 실패_목록.csv·json 'batch' 키·시트 3 의 두 줄을 씁니다(화면은 주지 않음).
        """
        self._check_definition(definition)
        with self.lock:
            self._check_no_batch()            # 모두 분석 중에는 받지 않음(DESIGN_P7 2.6)
            if image_ids is None:
                candidates = list(self.images.values())
            else:
                if not isinstance(image_ids, list) or not all(isinstance(i, str) for i in image_ids):
                    raise _err("bad_paths")
                candidates = [self._img(i) for i in image_ids]
            chosen, left_out = [], []
            for img in candidates:
                status = img.status()
                if img.batch_failed is not None:
                    # 이번 설정으로 분석하지 못한 사진을 예전 값으로 섞지 않습니다(DESIGN_P7 2.7)
                    message, advice = TEXT["batch_failed_left_out"]
                    left_out.append({"id": img.id, "name": img.name, "status": status, "code": "batch_failed_left_out",
                                     "reason": message, "advice": advice})
                    continue
                if status == "analyzed" and img.pending is None:
                    chosen.append(img)
                    continue
                if status == "stale" or img.pending is not None:
                    code = "busy_left_out" if img.pending is not None else "stale_left_out"
                elif image_ids is not None:
                    code = "not_analyzed_left_out"
                else:
                    continue
                message, advice = TEXT[code]
                left_out.append({"id": img.id, "name": img.name, "status": status, "code": code,
                                 "reason": message, "advice": advice})
            if not chosen:
                raise _err("no_images", extra={"left_out": left_out})
            items = [self._export_item(img) for img in chosen]
            used = self._export_definition(definition, items)
            job_id = self.jobs.submit("export", lambda report: self._export_work(items, left_out, report, used,
                                                                                 batch_record=batch_record),
                                      steps=2 * len(items) + 4)
            return {"job_id": job_id, "image_ids": [img.id for img in chosen], "left_out": left_out,
                    "definition": used}

    @staticmethod
    def _check_definition(definition):
        """내보내기 요청의 definition 이 None 이거나 엔진의 네 정의(engine.DEFINITIONS) 가운데 하나인지 봅니다.
        아니면 SessionError(400, 'bad_definition')."""
        if definition is not None and (not isinstance(definition, str) or definition not in engine.DEFINITIONS):
            raise _err("bad_definition", detail="definition: %r" % (definition,))

    def _export_definition(self, definition, items):
        """내보낼 기본 정의(SG 화면 단계 A, 계획 PHASE4_PLAN 336행 '열 순서는 레시피 기본 정의'를 지키면서).

        화면이 'SG' 를 보고 있고(definition == 'SG') 넣을 사진 모두의 결과에 SG 값(sg_rows)이 있으면 'SG' 입니다.
        그 밖(None, 'Feret'·'타원'·'사각형', SG 값이 없는 사진이 섞임)은 레시피의 기본 정의입니다. 'SG' 로 내보내도
        결과표(시트 1·CSV)의 열 순서는 Feret 과 같으므로(plantimg.export: SG 열은 언제나 맨 끝), 같은 레시피의 파일은
        언제나 열 순서가 같습니다. 바뀌는 것은 QA 그림의 SG 길이·폭 선과 분석 조건의 '기본 정의' 줄입니다."""
        if definition == engine.SG_DEFINITION and items and all(
                it["result"].get("sg_rows") is not None for it in items):
            return engine.SG_DEFINITION
        # 정의는 사진 보관본의 레시피 사본에서 옵니다. 여러 사진이면 첫 사진의 레시피(DESIGN_P5 4.7)
        if items:
            return items[0]["recipe"]["definition"]
        return self.recipe["definition"]

    def _export_item(self, img):
        arch = img.archives[img.analysis]
        return {"id": img.id, "path": img.path, "sha256": img.sha256, "name": img.name, "folder": img.folder,
                "size_bytes": img.size_bytes, "user_excluded": sorted(img.user_excluded),
                "scale": _scale_record(arch["scale"]), "read_notes": list(img.read_notes),
                "analyzed_at": arch["analyzed_at"], "result": dict(arch["result"]), "packed": arch["packed"],
                "shape": arch["shape"], "folder_key": img.folder_key,
                "rgb": self._cache["rgb"] if self._is_current(img) else None,
                # Phase 5: 분석에 쓴 레시피 사본·설정·범주 요약(DESIGN_P5 3.5·4.6)
                "recipe": copy.deepcopy(self._arch_recipe(arch, self.recipe)),
                "recipe_id": arch["settings"].get("recipe", self._recipe_id(self.recipe)),
                "settings": copy.deepcopy(arch["settings"]),
                "categories": copy.deepcopy(arch.get("categories")),
                "suggest": copy.deepcopy(arch.get("suggest")),      # Phase 11 P11-G(모두 분석의 사진마다 찍기만)
                **self._export_parts_input(img, arch)}

    def _export_parts_input(self, img, arch):
        """내보내기 항목의 부분 영역 입력(설계 3.5·5.8, 잠금 안). 부분 영역 레시피 사진만 {'parts_input': …}.
        영역 목록은 얕은 사본, 직접 그림 캐시는 지금 분석·영역과 맞을 때만 넣고, 다시 세기는 _export_work 에서 합니다."""
        recipe = self._arch_recipe(arch, self.recipe)
        p = arch.get("parts")
        if p is None or _parts_of(recipe) is None:
            return {}
        key = tuple(r["id"] for r in img.regions)
        c = img.parts_cache
        cache = None
        if c is not None and c["aid"] == arch["id"] and c["key"] == key:
            cache = {"key": c["key"], "owners": dict(c["owners"]), "rows": dict(c["rows"])}
        return {"parts_input": {"kind": p["kind"], "source": self._part_source(img, recipe), "parts": p,
                                "regions": list(img.regions), "cache": cache, "geometry": arch["geometry"],
                                "mm_per_px": arch["mm_per_px"],
                                "region_record": self._region_record_base(img, arch, recipe)}}

    def _region_record_base(self, img, arch, recipe):
        """영역 파일 꼴(설계 4.4)에서 영역 목록을 뺀 것(내보내기가 결과 폴더의 영역/ 에 씀, 설계 5.7)."""
        return {"format": region_files.REGIONS_FORMAT,
                "image": {"name": img.name, "sha256": img.sha256, "width": arch["shape"][1],
                          "height": arch["shape"][0]},
                "recipe": {"id": arch["settings"].get("recipe"), "name": recipe["name"]},
                "part": (_parts_of(recipe) or {}).get("category"),
                "coordinates": region_files.COORDINATES_TEXT,
                "analysis": {"analyzed_at": arch["analyzed_at"], "settings": _settings_for_file(arch["settings"])},
                "saved_at": None, "program": {"name": "plantimg", "version": engine.VERSION}, "regions": []}

    def _export_parts_entry(self, entry, it):
        """내보내기 사진 항목의 'parts'(설계 5.8). 잠금 밖(작업 안)에서 부릅니다. 직접 그림 캐시가 없으면 여기서 셉니다."""
        pin = it.get("parts_input")
        if pin is None:
            return
        p = pin["parts"]
        res = it["result"]
        kind = p["kind"]
        regions = pin["regions"] if kind == "embryo" else []
        source = pin["source"] if kind == "embryo" else None
        owners = {}
        if kind == "embryo" and regions:
            cache = pin["cache"]
            if cache is None:
                full = unpack_labels(it["packed"])
                cache = self._drawn_compute(regions, None, it["shape"], lambda r0, r1: full[r0:r1], pin["mm_per_px"],
                                            {int(g["label"]): int(g["area_px"]) for g in pin["geometry"]},
                                            sorted(int(r["Label"]) for r in res["rows"]), self._excluded_boxes(res))
                del full
            owners = cache["owners"]
        if kind == "embryo" and source == "draw":
            if not regions:
                cache = self._drawn_compute([], None, it["shape"], None, pin["mm_per_px"],
                                            {int(g["label"]): int(g["area_px"]) for g in pin["geometry"]},
                                            sorted(int(r["Label"]) for r in res["rows"]), [])
            rows = cache["rows"]
            warns = self._drawn_warnings(regions, cache)
        else:
            rows = p["rows"]
            warns = list(p["warnings"])
        views = [_region_view(r, owners.get(r["id"])) for r in regions]
        record = None
        if source == "draw" and regions:
            record = copy.deepcopy(pin["region_record"])
            record["saved_at"] = _now_text()
            record["regions"] = [{"id": v["id"], "object": v["object"], "points": v["points"],
                                  "drawn_at": v["drawn_at"]} for v in views]
        labels = sorted(rows)
        entry["parts"] = {
            "kind": kind, "source": source, "category": p.get("category") if kind == "embryo" else None,
            "rows": {int(k): dict(v) for k, v in rows.items()}, "regions": views, "region_record": record,
            "warnings": copy.deepcopy(warns),
            "warnings_summary": {
                "objects_without_region": [k for k in labels if rows[k].get("part_px") is None]
                if (kind == "embryo" and source == "draw") else [],
                "multi_piece_objects": [k for k in labels if (rows[k].get("pieces") or 0) >= 2]
                if kind == "embryo" else [],
                "lumen_missing": [k for k in labels if rows[k].get("lumen_px") is None] if kind == "lumen" else []},
        }

    def _export_work(self, items, left_out, report, definition=None, batch_record=None):
        report(0, "내보낼 준비를 하고 있습니다")
        images = []
        for it in items:
            result = dict(it["result"])
            result.pop("labels", None)
            result["category_labels"] = None
            entry = {k: it[k] for k in ("path", "sha256", "name", "folder", "size_bytes", "user_excluded", "scale",
                                        "read_notes", "analyzed_at")}
            entry["result"] = result
            # 라벨은 QA 그림을 그릴 때 사진마다 하나씩 풀고 버립니다(사진 수만큼 한꺼번에 풀지 않음, 검증 V4-01)
            entry["labels_loader"] = functools.partial(unpack_labels, it["packed"])
            entry["labels_shape"] = it["shape"]
            if it["rgb"] is not None:
                entry["rgb"] = it["rgb"]
            self._export_color_entry(entry, it)
            self._export_parts_entry(entry, it)      # Phase 6: 부분 영역 레시피 사진만 'parts'
            self._export_suggest_entry(entry, it)    # Phase 11 P11-H: 기능을 쓴 사진만
            images.append(entry)
        recipes = self._export_recipes(items)
        if recipes is not None:
            for entry, it in zip(images, items):
                entry["recipe_name"] = it["recipe"]["name"]
                entry["recipe_id"] = it["recipe_id"]

        def progress(done, total, text):
            # 엔진은 끝낸 단계 수(0 부터)를 알리고, 작업 줄은 '지금 하는 단계'(1 부터)를 보입니다(검증 V4-07).
            report(min(done + 1, total), text)

        if definition is None:
            definition = self._export_definition(None, items)
        if recipes is None:
            # 한 레시피: 보관본의 순수 레시피 dict(seed_shape 만이면 load_recipe('seed_shape') 와 같은 dict)
            kwargs = {"recipe_name": items[0]["recipe"]["name"], "recipe": items[0]["recipe"]}
        else:
            kwargs = {"recipe_name": engine.MIXED_RECIPES_NAME, "recipe": None, "recipes": recipes}
        if batch_record is not None:
            # 명령줄 일괄 처리만(DESIGN_P7 4.8). 화면 내보내기는 이 키워드를 넘기지 않습니다(엄격 키 시험 BASE_EXPORT_KWARGS)
            kwargs["batch"] = copy.deepcopy(batch_record)
        try:
            out = engine.export_results(images, self.results_dir, definition=definition, app_info=self.app_info,
                                        progress=progress, **kwargs)
        except engine.ExportError as e:
            extra = None
            if e.code == "same_name":
                # 화면이 폴더마다 [이 폴더만 내보내기]를 보일 수 있게 폴더별 사진 번호를 함께 보냅니다(검증 V4-11).
                extra = {"folders": self._export_folders(items)}
            elif e.code == "source_changed":
                # 화면이 그 사진에 [다시 읽기]를 보일 수 있게 사진 번호를 함께 보냅니다(검증 U-02).
                extra = {"image_ids": [it["id"] for it in items if it["name"] in (e.names or [])]}
            advice = EXPORT_ADVICE.get(e.code, e.advice)
            more = EXPORT_ADVICE_MORE.get(e.code)
            if more:
                advice = "%s %s" % (advice, more[0] if len(e.names or []) <= 1 else more[1])
            raise JobError(e.code, e.message, advice, names=e.names, detail=e.detail, extra=extra) from None
        with self.lock:
            self._export_serial += 1
            export_id = "e%d" % self._export_serial
            # 빠진 사진(left_out)도 기록에 넣습니다. 화면이 상태를 다시 받아도 '마지막 내보내기' 줄의 '빠진 사진 N장'이
            # 사라지지 않게 합니다(검증 R1-03).
            record = {"export_id": export_id, "folder": out["folder"], "folder_name": out["folder_name"],
                      "files": list(out["files"]), "n_rows": out["n_rows"], "images": copy.deepcopy(out["images"]),
                      "exported_at": out["exported_at"], "image_ids": [it["id"] for it in items],
                      "left_out": copy.deepcopy(left_out),
                      # 내보낸 정의와 QA 그림의 계측 선(SG 화면 단계 A). export_results 는 정의가 'SG' 이고 SG 값이
                      # 있는 결과일 때만 선을 그리고, _export_definition 은 모든 사진에 SG 값이 있을 때만 'SG' 를 줍니다.
                      "definition": definition,
                      "qa_lines": definition == engine.SG_DEFINITION}
            if recipes is not None:
                # 레시피가 섞였을 때만(DESIGN_P5 3.5. 섞이지 않으면 키가 없어 엄격 키 시험 그대로)
                record["recipes"] = [{"id": r["id"], "name": r["name"], "count": r["count"]} for r in recipes]
            self.exports[export_id] = record
            self.last_export = record
            return copy.deepcopy(record)

    def _export_color_entry(self, entry, it):
        """내보내기 사진 항목에 색 열 표지와 표본색 키를 붙입니다(DESIGN_P5 3.5·4.1·4.6).
        종자 형태(자동 임계값, with_color 없음)는 키를 하나도 넣지 않습니다(값이 거짓인 키도 두지 않음)."""
        recipe = it["recipe"]
        if _is_samples_recipe(recipe):
            entry["category_columns"] = True
        if recipe.get("with_color"):
            entry["color_columns"] = True
        eng = self._engine_samples_of(recipe, it["settings"])
        if eng is not None:
            samples_arg, background, _ = eng
            entry["category_samples"] = samples_arg
            entry["category_names"] = list(it["result"].get("category_names") or [])
            entry["category_colors"] = {c["name"]: tuple(int(v) for v in c["points"][0]["rgb"])
                                        for c in it["settings"].get("samples") or [] if c.get("points")}
            entry["category_background"] = list(background)
            entry["samples"] = [{"name": c["name"], "background": bool(c["background"]),
                                 "points": [{k: v for k, v in p.items() if k != "image_id"}
                                            for p in c.get("points") or []]}
                                for c in it["settings"].get("samples") or []]
        parts = _parts_of(recipe)
        if parts is not None and parts.get("kind") == "embryo" and _is_samples_recipe(recipe):
            # 배 레시피 사진은 '배'·'배유' 범주의 색 범주 열을 내지 않습니다(설계 5.1, C-03, 주 작업자 고침 R1)
            entry["category_hidden"] = _fixed_part_categories(parts)

    @staticmethod
    def _export_suggest_entry(entry, it):
        """Phase 11 기록(P11-H). 기능을 쓴 사진에만 키를 넣습니다(쓰지 않은 사진의 내보내기는 예전과 같음).
        - 자동 제안 점이 하나라도 있으면 다른 점(손으로 찍은 점)에 'origin': '사용자' 를 붙입니다(점마다 출처).
        - 최소 면적을 [제안 값으로 다시 분석]으로 정했으면 'min_area_origin'(engine.min_area_suggestion_record + 'image').
        - 모두 분석의 '사진마다 표본 자동 찍기'로 분석했으면 'sample_suggestion'({'mode': 'each', 'ok', 'code', 'reason',
          'template_image'})."""
        samples = entry.get("samples")
        if samples:
            points = [p for c in samples for p in c["points"]]
            if any(p.get("origin") == engine.SAMPLE_ORIGIN_SUGGESTED for p in points):
                for p in points:
                    p.setdefault("origin", engine.SAMPLE_ORIGIN_USER)
        origin = it["settings"].get("min_area_origin")
        if origin is not None:
            entry["min_area_origin"] = copy.deepcopy(origin)
        if it.get("suggest") is not None:
            entry["sample_suggestion"] = copy.deepcopy(it["suggest"])

    @staticmethod
    def _export_recipes(items):
        """레시피 섞임(보관본 레시피 id 가 둘 이상)이면 [{'id', 'name', 'count', 'recipe'}](처음 나온 순서), 아니면 None."""
        out = {}
        for it in items:
            rid = it["recipe_id"]
            if rid not in out:
                out[rid] = {"id": rid, "name": it["recipe"]["name"], "count": 0, "recipe": it["recipe"]}
            out[rid]["count"] += 1
        return list(out.values()) if len(out) > 1 else None

    @staticmethod
    def _export_folders(items):
        """내보내려던 사진을 폴더별로 묶습니다: [{'folder', 'image_ids', 'names'}](처음 나온 순서)."""
        groups = {}
        for it in items:
            g = groups.setdefault(it["folder_key"], {"folder": it["folder"], "image_ids": [], "names": []})
            g["image_ids"].append(it["id"])
            g["names"].append(it["name"])
        return list(groups.values())

    def export_folder(self, export_id):
        """POST /api/reveal 이 열 결과 폴더(서버가 만든 것만). 모르는 번호면 SessionError(404)."""
        with self.lock:
            record = self.exports.get(export_id) if isinstance(export_id, str) else None
            if record is None:
                raise _err("unknown_export", 404)
            return record["folder"]

    # -- 모두 분석(일괄, DESIGN_P7 2·3장) ------------------------------------------

    def _check_no_batch(self):
        """잠금 안. 모두 분석이 돌고 있으면 409 batch_running(2.6). 판 번호 확인보다 먼저 부릅니다."""
        if self.batch_active is not None:
            raise _err("batch_running", 409, extra={"batch_id": self.batch_active})

    def _batch_template(self, img, suggest_each=False):
        """잠금 안. 지금 사진의 설정으로 틀을 만듭니다(2.1). 레시피가 세션의 지금 레시피와 다르면 409, 분석할 수 없는
        틀이면 한 장 분석과 같은 400(no_category·samples_missing).
        suggest_each(Phase 11 P11-G): 참이면 틀에 'suggest_each': True 를 둡니다(사진마다 표본 자동 찍기). 틀 레시피가
        '종자 형태(표본색)'이 아니면 400 batch_suggest_unavailable 입니다. 거짓이면 틀에 키를 두지 않습니다(예전과 같은 틀)."""
        self._check_idle(img)
        settings = copy.deepcopy(img.settings)
        rid_now = self._recipe_id(self.recipe)
        if settings.get("recipe") != rid_now:
            mine = self._recipe_of(settings)
            raise _err("batch_recipe_differs", 409, args=(mine.get("name", ""), self.recipe.get("name", "")),
                       extra={"state": self._info(img)})
        source = self._img_source(img, settings)
        template = {"settings": settings, "part_source": source}
        if suggest_each:
            if settings.get("recipe") != engine.SUGGEST_RECIPE_ID:
                raise _err("batch_suggest_unavailable")
            template["suggest_each"] = True
        self._check_template(template)
        return template

    @staticmethod
    def _suggest_lost_notice(groups, mm_per_px):
        """점 없이 빠지는 낟알다운 무리의 화면 '주의'(재수정 3.2, R113-N6). 결과표·warnings 에는 넣지 않습니다."""
        parts = []
        for g in groups:
            px = float(g.get("length_px") or 0.0)
            size = ("%.1f mm" % (px * float(mm_per_px))) if mm_per_px else ("%.1f px" % px)
            parts.append(SUGGEST_LOST_GROUP % (int(g.get("n") or 0), size))
        return _notice("suggest_lost", "warning", SUGGEST_LOST_MESSAGE % ", ".join(parts), SUGGEST_LOST_ADVICE,
                       banner=SUGGEST_LOST_BANNER, details={"groups": copy.deepcopy(groups)})

    @staticmethod
    def _suggest_each_default(settings):
        """모두 분석 확인 상자의 '사진마다 표본 자동 찍기' 기본값(P11-G): 틀 표본의 점이 모두 자동 제안에서 왔으면 켬."""
        points = [p for c in settings.get("samples") or [] for p in c.get("points") or []]
        return bool(points) and all(p.get("origin") == engine.SAMPLE_ORIGIN_SUGGESTED for p in points)

    @staticmethod
    def _own_suggested(settings, img):
        """그 사진의 설정 표본이 모두 그 사진에서 자동으로 찍은 점인지(사진마다 찍기의 '이미 분석함' 판정)."""
        points = [p for c in settings.get("samples") or [] for p in c.get("points") or []]
        return bool(points) and all(p.get("origin") == engine.SAMPLE_ORIGIN_SUGGESTED and p.get("image_id") == img.id
                                    for p in points)

    def _check_template(self, template):
        settings, source = template["settings"], template["part_source"]
        recipe = self._recipe_of(settings)
        if _is_samples_recipe(recipe) and not self._can_analyze(settings, source):
            missing = self._missing_for(recipe, settings, source)
            if _no_category(settings.get("samples") or []):
                raise _err("no_category", extra={"missing": missing})
            raise _err("samples_missing", args=(", ".join(missing),), extra={"missing": missing})

    def batch_template_for(self, recipe_id, samples=None, part_source=None):
        """명령줄용 틀(3장): 그 레시피의 기본 설정(default_settings)에 표본(samples, 사진 설정 꼴)을 넣은 것.
        표본을 주지 않으면 레시피의 지금 표본색(내 레시피 파일의 표본)을 씁니다. part_source 를 주지 않으면 레시피의
        default_source(배 레시피가 아니면 None). 분석할 수 없는 틀이면 SessionError(400)."""
        with self.lock:
            recipe = self._recipe_by_id(recipe_id)
            if recipe is None:
                raise _err("unknown_recipe", detail="recipe: %r" % (recipe_id,))
            settings = self.default_settings(recipe)
            if samples is not None and "samples" in settings:
                settings["samples"] = copy.deepcopy(samples)
            parts = _parts_of(recipe)
            if parts is None or parts.get("kind") != "embryo":
                part_source = None
            elif part_source is None:
                part_source = parts.get("default_source") or "color"
            template = {"settings": settings, "part_source": part_source}
            self._check_template(template)
            return template

    def _judge(self, img, template):
        """대상 고르기(2.3) 한 장: ('busy'|'already'|'cannot'|'target', SessionError 또는 None). 상태를 바꾸지 않습니다."""
        if img.pending is not None:
            return "busy", None
        if img.analysis is not None and img.status() == "analyzed":
            arch = img.archives[img.analysis]
            done = arch.get("settings")
            if template.get("suggest_each"):
                # 사진마다 찍기(P11-G): 표본 밖의 설정이 같고 표본이 그 사진에서 자동으로 찍은 점이면 이미 분석함.
                # 앞 일괄에서 이 사진의 점을 찍지 못해 틀의 점으로 분석했고 그 점이 지금 틀의 점과 같아도 이미 분석함
                # (다시 해도 같은 사진·같은 규칙이라 또 찍지 못하고 같은 점으로 분석합니다)
                rest = done is not None and _without_samples(done) == _without_samples(template["settings"])
                failed_same = (rest and (arch.get("suggest") or {}).get("ok") is False
                               and done.get("samples") == template["settings"].get("samples"))
                same = rest and (self._own_suggested(done, img) or failed_same)
            else:
                same = done == template["settings"]
            if same and (template["part_source"] is None or self._img_source(img) == template["part_source"]):
                return "already", None
        try:
            self._validate_settings(template["settings"], img.scale.get("mm_per_px"))
        except SessionError as e:
            return "cannot", e
        return "target", None

    def _batch_order(self, image_ids):
        """사진 목록 순서로 고른 사진들과 목록에 없는 번호."""
        wanted = set(image_ids) if image_ids is not None else None
        imgs = [img for img in self.images.values() if wanted is None or img.id in wanted]
        missing = [] if wanted is None else [i for i in dict.fromkeys(image_ids) if i not in self.images]
        return imgs, missing

    def _size_of(self, img):
        """메모리 주의에 쓸 (세로, 가로): 연 사진이면 img.shape, 아니면 파일 머리에서(픽셀은 읽지 않음, C-09)."""
        if img.shape is not None:
            return img.shape
        return image_io.read_image_size(img.path)

    @staticmethod
    def _memory_text(warns):
        return ["%s %s" % (w["message"], w["advice"]) for w in warns]

    @staticmethod
    def _file_failure(img):
        """잠금 안. 이 사진 파일을 읽지 못했다고 이미 아는 까닭 {'code','message','advice'} 또는 None(검증 재수정 U2).
        사진을 고를 때의 읽기 오류(img.error)를 먼저 보고, 없으면 앞 모두 분석의 실패(batch_failed)를 봅니다."""
        for known in (img.error, img.batch_failed):
            if known and known.get("code") in BATCH_FILE_FAILURE_CODES:
                return known
        return None

    def _batch_plan(self, templates_by_id, image_ids=None, memory=True):
        """2.3 의 판정을 사진마다 합니다. 상태를 바꾸지 않습니다."""
        imgs, missing = self._batch_order(image_ids)
        out = {"targets": [], "already": [], "cannot": [], "busy": [], "recipe_change": [], "removed": missing}
        units, no_scale, warnings = set(), 0, []
        for img in imgs:
            template = templates_by_id.get(img.id)
            if template is None:
                continue
            verdict, err = self._judge(img, template)
            entry = {"id": img.id, "name": img.name}
            known_bad = img.error is not None or bool(img.resolution_error)
            if verdict == "busy":
                out["busy"].append(entry)
                continue
            if verdict == "already":
                out["already"].append(entry)
                if not known_bad:
                    units.add(img.scale.get("mm_per_px") is None)
                continue
            if verdict == "cannot":
                known = self._file_failure(img)
                if known is not None:
                    # 읽지 못한 파일은 설정(최소 면적 mm² 등)을 고쳐도 분석할 수 없으므로 파일의 까닭을 보입니다(검증 재수정 U2)
                    out["cannot"].append(dict(entry, code=known["code"], reason=known["message"],
                                              advice=known.get("advice", "")))
                    continue
                out["cannot"].append(dict(entry, code=err.code, reason=err.message, advice=err.advice))
                continue
            out["targets"].append(entry)
            mine = self._recipe_of(self._photo_settings(img))
            if self._recipe_id(mine) != template["settings"].get("recipe"):
                out["recipe_change"].append(dict(entry, recipe_name=mine.get("name", "")))
            if not known_bad:
                units.add(img.scale.get("mm_per_px") is None)
                if img.scale.get("mm_per_px") is None:
                    no_scale += 1
            if memory and not warnings:
                warnings = self._memory_text(self._memory_warnings_for(self._size_of(img)))
        out["no_scale"] = no_scale
        out["unit_mixed"] = len(units) > 1
        out["warnings"] = warnings
        return out

    @staticmethod
    def _method_text(settings):
        method = settings.get("method")
        text = BATCH_METHOD_TEXT.get(method, str(method))
        return text % (settings.get("value"),) if method == "manual" else text

    def batch_plan(self, image_id):
        """GET /api/batch/plan?image_id=…(2.4 (가)). 지금 사진의 설정을 틀로 모든 사진을 판정합니다. 상태를 바꾸지 않습니다."""
        with self.lock:
            self._check_no_batch()
            img = self._img(image_id)
            template = self._batch_template(img)
            plan = self._batch_plan({i: template for i in self.images}, None)
            recipe = self._recipe_of(template["settings"])
            return {"image_id": img.id, "version": img.version,
                    "recipe_id": template["settings"].get("recipe"), "recipe_name": recipe.get("name", ""),
                    "method_text": self._method_text(template["settings"]), "part_source": template["part_source"],
                    "targets": plan["targets"], "already": plan["already"], "cannot": plan["cannot"],
                    "busy": plan["busy"], "recipe_change": plan["recipe_change"], "no_scale": plan["no_scale"],
                    "unit_mixed": plan["unit_mixed"], "warnings": plan["warnings"],
                    # Phase 11 P11-G: 틀 레시피가 '종자 형태(표본색)'일 때만 키를 둡니다(그 밖의 계획은 예전과 같음).
                    # 'plan' 은 켰을 때의 판정(이미 분석한 사진이 다를 수 있음)입니다.
                    **self._suggest_plan(img, template)}

    def _suggest_plan(self, img, template):
        """잠금 안. batch_plan 의 'suggest_each' 키(해당할 때만): {'default', 'plan'(켰을 때의 targets·already·cannot·busy·
        recipe_change)}. 틀 레시피가 '종자 형태(표본색)'이 아니면 빈 dict."""
        if template["settings"].get("recipe") != engine.SUGGEST_RECIPE_ID:
            return {}
        on = dict(template, suggest_each=True)
        plan = self._batch_plan(self._suggest_templates(on, img.id, self.images), None, memory=False)
        return {"suggest_each": {"default": self._suggest_each_default(template["settings"]),
                                 "plan": {k: plan[k] for k in ("targets", "already", "cannot", "busy",
                                                               "recipe_change")}}}

    def start_batch(self, body):
        """POST /api/batch(2.4 (나)). 새 일괄 {'image_id','base_version','image_ids'} 또는 다시 시도 {'retry': true,
        'image_ids'}. 돌려주는 값: {'job_id','batch_id','total','targets','skipped','failed_now','warnings'}(202)."""
        if not isinstance(body, dict):
            body = {}
        with self.lock:
            self._check_no_batch()
            ids = body.get("image_ids")
            if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
                raise _err("bad_batch_body", detail="image_ids: %r" % (ids,))
            if "retry" in body:
                if body.get("retry") is not True:
                    raise _err("bad_batch_body", detail="retry: %r" % (body.get("retry"),))
                # 사진마다 그 사진이 실패한 일괄에서 그 사진에 쓴 틀(D9, C-16)
                templates, used, pre = {}, set(), []
                for iid in dict.fromkeys(ids):
                    img = self.images.get(iid)
                    if img is None:
                        continue
                    failed = img.batch_failed
                    b = self.batches.get(failed["batch_id"]) if failed is not None else None
                    t = b.templates.get(iid) if b is not None else None
                    if t is None:
                        pre.append({"id": img.id, "name": img.name, "code": "not_failed",
                                    "reason": BATCH_SKIP_TEXT["not_failed"]})
                        continue
                    templates[iid] = t
                    used.add(b.id)
                return self._start_batch(templates, [i for i in ids if i in templates or i not in self.images],
                                         retry_from=sorted(used, key=lambda x: int(x[1:])), pre_skipped=pre)
            img = self._img(body.get("image_id"))
            self._check_version(img, body.get("base_version"))
            each = body.get("suggest_each", False)
            if not isinstance(each, bool):
                raise _err("bad_batch_body", detail="suggest_each: %r" % (each,))
            template = self._batch_template(img, suggest_each=each)
            return self._start_batch(self._suggest_templates(template, img.id, ids), ids,
                                     template_from={"id": img.id, "name": img.name})

    @staticmethod
    def _suggest_templates(template, template_id, ids):
        """사진마다 쓸 틀 {id: 틀}. 틀이 '사진마다 표본 자동 찍기'(suggest_each)이면 틀 사진 자신에게는 그 키를 뺀 틀(틀 표본
        그대로)을 씁니다(재수정 3.2, 독립 재확인 R113-N2): 틀 사진의 표본은 사용자가 그 사진에서 고른 것이라(손으로 고친
        점이면 더욱) 규칙으로 다시 찍어 덮어쓰지 않습니다. 자동으로 찍은 틀이면 다시 찍어도 같은 점이라 결과는 같습니다."""
        if not template.get("suggest_each"):
            return {i: template for i in ids}
        plain = {k: v for k, v in template.items() if k != "suggest_each"}
        return {i: (plain if i == template_id else template) for i in ids}

    def _start_batch(self, templates_by_id, image_ids, retry_from=(), template_from=None, before_photo=None,
                     pre_skipped=()):
        """일괄을 만들고 첫 사진 작업을 넣습니다(2.5). 명령줄은 이 함수를 바로 부릅니다(틀을 직접 줌)."""
        with self.lock:
            self._check_no_batch()
            plan = self._batch_plan(templates_by_id, image_ids)
            skipped = list(pre_skipped)
            for code in ("busy", "already"):
                skipped += [dict(e, code=code, reason=BATCH_SKIP_TEXT[code]) for e in plan[code]]
            skipped += [{"id": i, "name": "", "code": "removed", "reason": BATCH_SKIP_TEXT["removed"]}
                        for i in plan["removed"]]
            failed_now = [{"id": e["id"], "name": e["name"], "code": e["code"], "message": e["reason"],
                           "advice": e["advice"]} for e in plan["cannot"]]
            targets = plan["targets"]
            if not targets and not failed_now:
                # code 는 내보내기와 같은 'no_images', 글은 모두 분석의 것(2.4 (나))
                message, advice = TEXT["batch_no_images"]
                raise SessionError("no_images", message, advice, 400, extra={"skipped": skipped})
            self._batch_serial += 1
            bid = "b%d" % self._batch_serial
            used = {e["id"]: templates_by_id[e["id"]] for e in targets + failed_now}
            b = _Batch(bid, used, [e["id"] for e in targets], self.lock)
            b.total = len(targets) + len(failed_now)
            b.template_from = dict(template_from) if template_from else None
            b.retry_from = list(retry_from)
            b.before_photo = before_photo if before_photo is not None else self.batch_before_photo
            for w in plan["warnings"]:
                b.add_warning(w)
            for f in failed_now:
                b.failed.append(dict(f))
                b.done_order.append(f["id"])
                self.images[f["id"]].batch_failed = {"batch_id": bid, "code": f["code"], "message": f["message"],
                                                     "advice": f["advice"]}
            self.batches[bid] = b
            self.batch_active = bid
            self._batch_last = bid
            self._batch_next(b)
            return {"job_id": bid, "batch_id": bid, "total": b.total, "targets": targets, "skipped": skipped,
                    "failed_now": failed_now, "warnings": list(plan["warnings"])}

    @staticmethod
    def _batch_err(err):
        """작업 오류 dict 에서 실패 목록에 둘 키만(code, message, advice, detail)."""
        return {k: err[k] for k in ("code", "message", "advice", "detail") if k in err}

    def _batch_fail(self, b, img, err):
        """잠금 안. 사진 하나를 실패로 적습니다."""
        err = self._batch_err(err)
        b.failed.append({"id": img.id, "name": img.name, **err})
        b.done_order.append(img.id)
        img.batch_failed = {"batch_id": b.id, **err}

    def _batch_next(self, b):
        """잠금 안. 다음 사진의 분석 작업을 넣거나 일괄을 끝냅니다(2.5)."""
        if b.status != "running":
            return
        while True:
            if b.stop_requested or not b.remaining:
                self._batch_finish(b)
                return
            iid = b.remaining.popleft()
            img = self.images.get(iid)
            if img is None:
                b.skipped.append({"id": iid, "name": "", "code": "removed", "reason": BATCH_SKIP_TEXT["removed"]})
                b.done_order.append(iid)
                continue
            if img.pending is not None:
                b.skipped.append({"id": iid, "name": img.name, "code": "busy", "reason": BATCH_SKIP_TEXT["busy"]})
                b.done_order.append(iid)
                continue
            t = b.templates[iid]
            try:
                self._validate_settings(t["settings"], img.scale.get("mm_per_px"))
            except SessionError as e:
                self._batch_fail(b, img, {"code": e.code, "message": e.message, "advice": e.advice})
                continue
            try:
                job_id = self._submit_batch_analysis(b, img, copy.deepcopy(img.scale), copy.deepcopy(t["settings"]))
            except RuntimeError:                       # 작업 줄이 닫힘(세션 닫기, 2.9)
                b.remaining.appendleft(iid)
                b.stop_requested = True
                self._batch_finish(b)
                return
            b.current = {"id": img.id, "name": img.name, "job_id": job_id}
            return

    def _submit_batch_analysis(self, b, img, scale, settings):
        """잠금 안. _submit_analysis 와 같되 기다리는 분석의 kind 가 'batch' 이고 작업 함수가 _batch_photo_work 입니다."""
        b.seq += 1
        holder = {"seq": b.seq}
        bid, iid = b.id, img.id
        job_id = self.jobs.submit("analyze", lambda report: self._batch_photo_work(bid, iid, holder, report),
                                  image_id=img.id, steps=3)
        holder["id"] = job_id
        img.pending = {"job_id": job_id, "kind": "batch", "batch_id": bid, "scale": copy.deepcopy(scale),
                       "settings": copy.deepcopy(settings)}
        if (b.templates.get(img.id) or {}).get("suggest_each"):
            img.pending["suggest_each"] = True          # Phase 11 P11-G(_analysis_steps 가 이 사진에서 점을 고름)
        return job_id

    def _batch_photo_work(self, bid, iid, holder, report):
        """일괄의 사진 하나(일꾼 스레드, 2.5): 메모리 주의 → 시험 관문 → 기존 분석 → 배 재는 법 맞추기."""
        with self.lock:
            b = self.batches[bid]
            img = self.images.get(iid)
            shape = img.shape if img is not None else None
            path = img.path if img is not None else None
            gate = b.before_photo
        try:
            try:
                size = shape if shape is not None else (image_io.read_image_size(path) if path else None)
                warns = self._memory_text(self._memory_warnings_for(size))
                if warns:
                    with self.lock:
                        for w in warns:
                            b.add_warning(w)
                if gate is not None:
                    gate(holder["seq"])
                t0 = time.monotonic()
                out = self._analysis_work(iid, holder, report)
                seconds = time.monotonic() - t0
            except Exception as exc:
                err = describe_error("analyze", exc)
                with self.lock:
                    img = self.images.get(iid)
                    if img is not None:
                        # 분석 작업에 닿기 전(관문 등)에 끊겼으면 기다리는 분석 표시를 여기서 지웁니다
                        if img.pending is not None and img.pending.get("job_id") == holder.get("id"):
                            img.pending = None
                        self._batch_fail(b, img, err)
                    else:
                        b.failed.append({"id": iid, "name": "", **self._batch_err(err)})
                        b.done_order.append(iid)
                raise
            with self.lock:
                b.analyzed.append(iid)
                b.done_order.append(iid)
                b.photo_info[iid] = {"seconds": seconds, "n_rows": (out or {}).get("n_rows")}
                img = self.images.get(iid)
                sug = (out or {}).get("suggest")
                if sug is not None and not sug.get("ok"):
                    b.suggest_failed.append({"id": iid, "name": img.name if img is not None else "",
                                             "code": sug.get("code"), "reason": sug.get("reason")})
                t = b.templates.get(iid) or {}
                want = t.get("part_source")
                if img is not None and want is not None and self._img_source(img) != want:
                    # 분석과 영역 파일 붙이기가 모두 끝난 뒤 배 재는 법을 틀로 맞춥니다(C-01). 기록에 남아 되돌릴 수 있습니다
                    entry = {"kind": "part_source", "text": PART_SOURCE_TEXT[want], "source_before": img.part_source,
                             "source_after": want}
                    self._accept_regions(img, entry)
            return out
        finally:
            with self.lock:
                b.current = None
                try:
                    self._batch_next(b)
                except Exception as exc:                # 일괄 구동 자체의 뜻밖의 오류(2.4 (라) 'error')
                    b.status = "error"
                    b.error = describe_error("batch", exc)
                    self._batch_finish(b)

    def _batch_finish(self, b):
        """잠금 안. 일괄을 끝냅니다(2.5)."""
        if b.status == "running":
            b.status = "done"
        b.stopped = bool(b.stop_requested and b.remaining)
        b.not_done = []
        for iid in b.remaining:
            img = self.images.get(iid)
            b.not_done.append({"id": iid, "name": img.name if img is not None else ""})
        b.finished = time.monotonic()
        if self.batch_active == b.id:
            self.batch_active = None
        b.cond.notify_all()

    def stop_batch(self, body):
        """POST /api/batch/stop(2.4 (다)). 지금 사진까지 분석하고 멈춥니다."""
        bid = body.get("batch_id") if isinstance(body, dict) else None
        with self.lock:
            b = self.batches.get(bid) if isinstance(bid, str) else None
            if b is None:
                raise _err("unknown_job", 404)
            if b.status != "running":
                return {"batch_id": b.id, "stopping": False}
            b.stop_requested = True
            return {"batch_id": b.id, "stopping": True}

    def wait_batch(self, batch_id, timeout=None):
        """끝날 때까지(또는 timeout 초) 기다렸다가 2.4 (라)의 꼴을 돌려줍니다(명령줄과 시험용)."""
        end = None if timeout is None else time.monotonic() + timeout
        with self.lock:
            b = self.batches.get(batch_id)
            if b is None:
                raise _err("unknown_job", 404)
            while b.status == "running":
                left = None if end is None else end - time.monotonic()
                if left is not None and left <= 0:
                    break
                b.cond.wait(left if left is not None else 1.0)
            return self._batch_view(b)

    def _batch_counts(self, b):
        return len(b.analyzed), len(b.failed), len(b.skipped)

    def _batch_progress_text(self, b):
        analyzed, failed, _ = self._batch_counts(b)
        text = BATCH_PROGRESS_TEXT % (b.total, analyzed)
        if failed:
            text += BATCH_FAILED_TEXT % failed
        if b.status == "error":
            text += BATCH_TAIL_TEXT["error"]
        elif b.status == "done":
            text += BATCH_TAIL_TEXT["stopped" if b.stopped else "done"]
        elif b.stop_requested:
            text += BATCH_TAIL_TEXT["stopping"]
        return text

    def _batch_dict(self, b):
        """2.4 (라)의 'batch' dict."""
        analyzed, failed, skipped = self._batch_counts(b)
        return {"total": b.total, "analyzed": analyzed, "failed": failed, "skipped": skipped,
                "done": analyzed + failed + skipped,
                "current": {"id": b.current["id"], "name": b.current["name"]} if b.current else None,
                "analyzed_ids": list(b.analyzed), "failures": copy.deepcopy(b.failed),
                "not_done": copy.deepcopy(b.not_done),
                "stop_requested": b.stop_requested, "stopped": b.stopped,
                "warnings": list(b.warnings), "retry_from": list(b.retry_from),
                # Phase 11 P11-G: 사진마다 표본 자동 찍기를 켠 일괄에만(엄격 키 시험 보호)
                **({"suggest": {"each": True, "failed": copy.deepcopy(b.suggest_failed)}} if b.suggest_each else {})}

    def _batch_view(self, b):
        """GET /api/jobs/b<n>(2.4 (라)). 기존 작업 꼴의 키를 모두 가집니다."""
        d = self._batch_dict(b)
        end = b.finished if b.finished is not None else time.monotonic()
        if b.status == "running":
            text = BATCH_NOW_TEXT % b.current["name"] if b.current else BATCH_WAIT_TEXT
        else:
            text = BATCH_END_TEXT
        out = {"id": b.id, "kind": "batch", "image_id": None, "status": b.status, "step": d["done"],
               "steps": b.total, "text": text, "progress_text": self._batch_progress_text(b),
               "elapsed_s": round(end - b.started, 3), "batch": d}
        if b.status == "done":
            out["result"] = copy.deepcopy(d)
        elif b.status == "error":
            out["error"] = dict(b.error or {})
        return out

    def _batch_state(self):
        """GET /api/state 의 'batch'(2.4 (마)): 마지막 일괄의 dict 에 id·status 를 더한 것."""
        b = self.batches[self._batch_last]
        return dict(self._batch_dict(b), id=b.id, status=b.status)

    def _restore_scale(self, image_id, scale):
        """명령줄 일괄 처리용(DESIGN_P7 4.4): 사진의 축척을 주어진 dict 의 깊은 사본으로 둡니다. 기록에 넣지 않습니다.
        --rerun 이 앞 결과 분석조건.json 의 축척(기록 글까지)을 그대로 되살리고, --dpi 가 출처 글을 적을 때 씁니다.
        분석 전에만 부릅니다."""
        with self.lock:
            img = self._img(image_id)
            img.scale = copy.deepcopy(scale)
            img.version += 1
            return {"image_id": img.id, "version": img.version}
