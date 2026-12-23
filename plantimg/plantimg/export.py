"""결과 폴더 쓰기(docs/SPEC.md 11장, docs/PHASE4_PLAN.md 8장, docs/DECISIONS.md P4-3·P4-4·P4-5·P4-6·P4-11).

화면 서버(Phase 4)와 일괄 처리(Phase 7)가 같은 함수를 씁니다. 공개 함수는 export_results 입니다.

결과 폴더: <out_root>/<YYYYMMDD_HHMMSS>_<레시피 이름(빈칸은 _)>/. 같은 초에 다시 내보내면 _2, _3 을 붙입니다.
    개체별_결과.xlsx        시트 셋('개체별 값', '영상별 요약', '분석 조건'). 글꼴·채우기·테두리를 지정하지 않습니다.
                            1행은 머리글이고 제목 행은 없습니다(DESIGN 11장).
    개체별_결과_서식.xlsx   같은 값. 머리글 굵게, 첫 행 고정, 자동 필터(DESIGN 11장).
    개체별_결과.csv         시트 1과 같은 내용. utf-8-sig, 줄 끝 CRLF, 실수는 repr(다시 읽으면 같은 값).
    QA/<원본 이름>_QA.jpg   plantimg.qa.draw_qa(notice_area='below') + plantimg.api.write_image.
                            사용자가 뺀 물체는 라벨에서 지운 사본을 그리고, 점선 상자 + '5 뺌' 알약으로 표시합니다.
                            기본 정의가 'SG' 이면(종자 레시피) 물체마다 SG 길이 선과 폭 선(sg_rows 의 SG_draw)을
                            흰 선 + 양쪽 검은 선으로 그립니다(SG 4단계). 다른 정의이면 선이 없는 예전 그림입니다.
    분석조건.json           재현에 필요한 기록 전부(PHASE4_PLAN 8장 '분석조건.json에 넣는 것').

SG 열(SG 3단계, 사용자 결정 2026-12-10 질문 B, 추천 2·4)
- 종자 레시피의 결과(analyze_image 의 'sg_rows' 가 있는 결과)를 내보내면 SmartGrain 논문 정의(Tanabata 등 2012)로
  잰 여섯 열 길이_SG, 폭_SG, 장폭비_SG, 면적_SG, 둘레_SG, 원형도_SG 를 시트 1·CSV 의 맨 끝(무게중심Y 뒤)에 이 순서로
  둡니다. 기본 정의를 무엇으로 고르든 이 자리는 움직이지 않고, 기존 열의 자리·이름·값은 그대로입니다.
  '영상별 요약'에도 이 여섯의 평균·표준편차를 맨 끝에 둡니다. SG_DS 는 넣지 않습니다.
- 값은 'sg_rows' 에서 물체 번호('label' = rows 의 'Label')로 맞춰 가져옵니다. 다시 재지 않습니다.
- 잎·줄기 단면 레시피의 결과('sg_rows' 가 None 이거나 없음)만 내보내면 SG 열 없이 예전과 같은 표를 냅니다. 'SG'
  정의도 받지 않습니다.
- SG 값이 있는 결과와 없는 결과를 함께 내보내면(예: 종자 사진과 잎 사진. V-NUM-02, 2026-12-10) 바탕 커밋처럼 한 표로
  받습니다. SG 여섯 열은 표 맨 끝에 있고, SG 값이 없는 사진의 행은 그 여섯 칸이 빈칸입니다(잴 수 없는 물체와 같은
  표기). 영상별 요약의 SG 평균·표준편차도 그 사진은 빈칸입니다. 이때만 분석 조건에 'SG 열 빈칸…' 두 줄과 사진마다
  'SG 열 값' 줄을, 분석조건.json 에 'sg_mixed' 키를 더합니다(섞이지 않은 내보내기의 파일은 그대로). SG 값이 없는
  사진은 잎·줄기 단면 레시피의 결과일 수도, SG 값을 재기 전 판에서 분석한 종자 결과일 수도 있습니다(빈칸의 뜻 글에
  둘 다 적음). 기본 정의 'SG' 도 받습니다(열 순서는 Feret 과 같고, QA 그림의 계측 선은 SG 값이 있는 사진에만
  그립니다).
- 분석조건.json 의 형식 이름은 'plantimg.export/1' 그대로입니다. 키와 열을 더하기만 했고(기존 키를 지우거나 뜻을
  바꾸지 않음), 열은 이름으로 찾으면 예전 파일을 읽던 방법이 그대로 맞기 때문입니다.

지키는 것
- 잰 값을 반올림·보정하지 않습니다. 다시 재지 않고 analyze_image 의 'rows' 를 그대로 씁니다(SG 열은 'sg_rows' 그대로).
  xlsx 의 실수는 openpyxl 이 유효숫자 16자리로 저장합니다(분석 조건에 적음). CSV 는 완전한 값입니다.
- 주의·경고 글은 엑셀·CSV 에 넣지 않습니다. 분석조건.json 에만 남깁니다(결정 V-07, P4-6).
- 사용자의 원본 폴더에는 아무것도 쓰지 않습니다. 결과 폴더가 원본 사진 폴더와 같거나 바로 아래이면 막습니다
  (source_out_relation, 결정 P4-13).
- 영상은 plantimg.api.read_image / write_image 로만 읽고 씁니다.
- 내보낼 때 원본 파일을 다시 읽어 SHA-256 이 열 때와 같은지 확인합니다.
"""

import csv
import datetime
import hashlib
import json
import math
import os
import platform
import sys
import warnings

import numpy as np
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from scipy import ndimage

from . import __version__
from .api import read_image, write_image
from .parts import measure_lumen, rasterize_polygon
from .pipeline import OBJECT_MARK_CODES, midtone_banner, object_mark_banner
from .qa import draw_qa
from .ratio import category_ratios
from .recipes import DEFINITIONS, SAMPLE_DIAMETER, SG_DEFINITION
from .segment import classify_by_samples

__all__ = [
    "ExportError",
    "export_results",
    "source_out_relation",
    "OUT_IN_SOURCE_TEXT",
    "OUT_IN_SOURCE_ADVICE",
    "export_folder_name",
    "make_export_folder",
    "qa_file_names",
    "sheet1_columns",
    "summary_columns",
    "column_definitions",
    "part_column_specs",
    "PART_COLUMN_SPECS",
    "PART_KINDS",
    "DEFINITIONS",
    "COLUMN_SPECS",
    "SHEET_NAMES",
    "XLSX_FILE",
    "XLSX_FORMATTED_FILE",
    "CSV_FILE",
    "JSON_FILE",
    "QA_DIR",
    "COMMON_IMAGE_NAME",
    "USER_EXCLUDED_TAG",
    "XLSX_DIGITS_NOTE",
    "LABEL_FORMULA",
    "SG_COLUMN_IDS",
    "COLUMN_ORDER_NOTE",
    "COLUMN_ORDER_NOTE_NO_SG",
    "SG_SUMMARY_ROW",
    "SG_SUMMARY_NOTE",
    "SG_MIXED_ROW",
    "SG_MIXED_IMAGES_ROW",
    "SG_MIXED_NOTE",
    "SG_PER_IMAGE_ROW",
    "SG_PER_IMAGE_YES",
    "SG_PER_IMAGE_NO",
    "SG_MIXED_IMAGES_LONG",
    "XLSX_CELL_MAX",
    "FAILURE_CSV_FILE",
    "FAILURE_CSV_HEADER",
    "write_failure_csv",
    "BATCH_ROW",
    "BATCH_FAILED_ROW",
    "BATCH_MODE_TEXT",
]

XLSX_FILE = "개체별_결과.xlsx"
XLSX_FORMATTED_FILE = "개체별_결과_서식.xlsx"
CSV_FILE = "개체별_결과.csv"
JSON_FILE = "분석조건.json"
QA_DIR = "QA"
# Phase 7 명령줄 일괄 처리(DESIGN_P7 4.8): 실패 목록과 시트 3 의 두 줄. export_results(batch=…) 를 줄 때만 씁니다
FAILURE_CSV_FILE = "실패_목록.csv"
FAILURE_CSV_HEADER = ("파일 이름", "폴더", "까닭 코드", "까닭", "권고")
BATCH_ROW = "일괄 처리"
BATCH_FAILED_ROW = "일괄 처리 실패 사진 수"
BATCH_MODE_TEXT = {"folder": "폴더 전체(python -m plantimg.batch)", "rerun": "다시 돌리기(--rerun)"}
SHEET_NAMES = ("개체별 값", "영상별 요약", "분석 조건")
# '분석 조건' 시트에서 사진 하나가 아니라 내보내기 전체에 대한 줄의 '영상 이름' 칸
COMMON_IMAGE_NAME = "(공통)"
# QA 그림에서 사용자가 뺀 물체의 알약 글(번호를 넣음. 예: '5 뺌')
USER_EXCLUDED_TAG = "%d 뺌"
XLSX_DIGITS_NOTE = ("엑셀 파일의 실수는 유효숫자 16자리로 저장되어 마지막 자리가 다를 수 있습니다. "
                    "완전한 값은 %s에 있습니다." % CSV_FILE)
SUMMARY_NOTE = ("평균과 표준편차는 개체별 값에서 그대로 계산했습니다. 표준편차는 n−1로 나눈 값입니다(엑셀 STDEV.S와 같음). "
                "물체가 1개이면 표준편차를 비웠습니다. 무게중심은 요약하지 않았습니다.")
# SG 열이 있는 표에서만 '요약 계산' 줄 바로 뒤에 두는 줄(SG 재수정 V-NUM-01·SV-01, 2026-12-10). 잎·줄기 단면의
# '요약 계산' 줄(SUMMARY_NOTE)은 바꾸지 않습니다. 계산은 그대로이고(_mean_sd 가 빈칸을 건너뜀), 설명만 더한 것입니다.
SG_SUMMARY_ROW = "SG 열 요약 계산"
SG_SUMMARY_NOTE = ("잴 수 없어 빈칸인 물체는 SG 열의 평균·표준편차에서 뺍니다. 그래서 SG 열은 개수보다 적은 물체로 "
                   "계산될 수 있고, 값이 하나뿐이면 표준편차가 빕니다.")
# SG 값이 있는 사진과 없는 사진을 함께 내보낼 때만(V-NUM-02, 2026-12-10) 시트 3 의 'SG 열(…)' 줄 바로 뒤에 두는 두 줄과
# 분석조건.json 의 'sg_mixed'. 섞이지 않은 내보내기에는 없어 그 파일은 예전과 같습니다.
# SG 값이 없는 까닭은 둘입니다: SG 값을 재지 않는 레시피(잎·줄기 단면)이거나, SG 값을 재기 전 판에서 분석한 결과(예전
# 결과를 API·일괄 처리로 넘긴 때. 엔진 레시피가 '종자'여도 'sg_rows' 가 없음). 그래서 뜻 글에 둘 다 적습니다(검증 V2-03).
SG_MIXED_ROW = "SG 열 빈칸(SG 값이 없는 사진)"
SG_MIXED_IMAGES_ROW = "SG 열 빈칸인 사진"
SG_MIXED_NOTE = ("SG 값이 없는 사진(SG 값을 재지 않는 잎·줄기 단면 레시피로 분석했거나, SG 값을 재기 전 판에서 분석한 "
                 "결과)의 행은 SG 여섯 칸이 빈칸이고, 영상별 요약에서도 그 사진의 SG 평균·표준편차가 빈칸입니다. 잴 수 "
                 "없어 빈칸인 물체('%s' 줄)와는 까닭이 다릅니다." % SG_SUMMARY_ROW)
# 섞인 내보내기에서 사진마다(시트 3 의 사진 블록, '엔진 레시피' 줄 바로 뒤) 두는 줄(검증 V2-01). 사진 이름을 한 칸에 이어
# 쓰는 'SG 열 빈칸인 사진' 줄은 사진이 많으면 엑셀 한 칸 한도를 넘으므로, 사진 수와 상관없이 잘리지 않는 이 줄에도 적습니다.
SG_PER_IMAGE_ROW = "SG 열 값"
SG_PER_IMAGE_YES = "있음"
SG_PER_IMAGE_NO = "없음(이 사진의 행과 영상별 요약의 SG 칸은 빈칸)"
# 엑셀 한 칸에 들어가는 글자 수(UTF-16 단위). openpyxl 은 이보다 긴 글을 알리지 않고 잘라 씁니다.
XLSX_CELL_MAX = 32767
SG_MIXED_IMAGES_LONG = ("%d장(이름을 이으면 엑셀 한 칸에 들어가지 않아 여기에 적지 않았습니다. 사진마다의 '" + SG_PER_IMAGE_ROW
                        + "' 줄과 분석조건.json 의 sg_mixed.images 에 있습니다)")
EXCLUDED_NOTE = "내가 뺀 물체와 프로그램이 뺀 물체(테두리·작음)는 개체별 값에 넣지 않았습니다."
# 열 순서 설명. SG 열이 있는 표(종자 레시피)는 COLUMN_ORDER_NOTE, 없는 표(잎·줄기 단면)는 예전 글 그대로인
# COLUMN_ORDER_NOTE_NO_SG 를 씁니다(SG 3단계, 2026-12-10).
COLUMN_ORDER_NOTE = ("길이·폭·장폭비는 네 정의(Feret, 타원, 사각형, SG)를 모두 적었습니다. Feret·타원·사각형은 레시피의 "
                     "기본 정의를 먼저 두고 나머지 정의는 뒤에 두었습니다(기본 정의가 SG 이면 Feret, 타원, 사각형 순서. "
                     "docs/SPEC.md 11장). SG 여섯 열(길이_SG, 폭_SG, 장폭비_SG, 면적_SG, 둘레_SG, 원형도_SG)은 "
                     "SmartGrain 논문 정의로 잰 값이고, 정의 선택과 상관없이 언제나 표 맨 끝에 둡니다. SG 열은 ImageJ "
                     "정의 열과 값이 다른 것이 정상입니다. 한 묶음 안에서 정의를 섞지 않았습니다.")
COLUMN_ORDER_NOTE_NO_SG = ("길이·폭·장폭비는 세 정의를 모두 적었습니다. 레시피의 기본 정의를 먼저 두고 나머지 정의는 뒤에 "
                           "두었습니다(docs/SPEC.md 11장). 한 묶음 안에서 정의를 섞지 않았습니다.")
# ---------------------------------------------------------------------------
# 색 범주·평균 색 열(Phase 5, DESIGN_P5 4장). 사진 항목의 표지('category_columns'·'color_columns')로만 켭니다.
# 표지가 없는 내보내기는 아래 글·키를 하나도 쓰지 않아 예전과 같은 파일입니다.
# ---------------------------------------------------------------------------
CATEGORY_BG_COLUMN = "배경으로분류_px"
# 평균색 열: (field, 시트 1 열 이름). field 는 ratio.mean_color 결과의 키입니다.
COLOR_FIELDS = (("R", "평균색_R"), ("G", "평균색_G"), ("B", "평균색_B"),
                ("L", "평균색_L*"), ("a", "평균색_a*"), ("b", "평균색_b*"))
CATEGORY_PX_FORMULA = ("물체 안에서 '%s' 범주로 분류된 픽셀 수입니다. 픽셀마다 CIELAB(D65)에서 가장 가까운 표본색"
                       "(CIE76 ΔE*ab)의 범주로 나눴습니다(docs/SPEC.md 5.1·6장). 축척과 상관없이 픽셀 수입니다.")
CATEGORY_PCT_FORMULA = ("%s_px ÷ 물체 면적(px) × 100. 물체 면적은 면적 열을 센 것과 같은 픽셀(구멍 메우기를 켠 사진은 "
                        "메운 구멍 포함, 끈 사진은 뺌)입니다. 사진에서 잰 2차원 면적비이고 무게비가 아닙니다.")
CATEGORY_BG_FORMULA = ("물체 안에서 배경 범주로 분류된 픽셀 수입니다. 이 픽셀도 비율의 분모(물체 면적)에 들어가므로 범주 "
                       "비율의 합이 100보다 작을 수 있습니다.")
COLOR_RGB_FORMULA = ("물체 픽셀의 sRGB %s 값(0~255)의 산술 평균입니다. 물체 픽셀은 면적 열을 센 것과 같은 픽셀입니다"
                     "(구멍 메우기를 켠 사진은 메운 구멍 픽셀도 들어감). 보정하지 않은 값입니다.")
COLOR_LAB_FORMULA = ("물체 픽셀(위와 같은 픽셀)마다 CIE L*a*b*(D65, sRGB 가정, plantimg/color.py rgb_to_lab)로 바꾼 뒤의 "
                     "평균입니다. 평균 RGB 를 바꾼 값이 아닙니다. 보정하지 않은 값입니다.")
COLOR_COLUMN_ORDER_NOTE = ("무게중심 다음에 색 범주 열(범주마다 _px 와 _비율_%, 그리고 배경으로분류_px)과 평균색 여섯 열을 "
                           "두었습니다. 기존 열의 자리·이름·값을 바꾸지 않으려고 docs/SPEC.md 11장의 '충실도, 색 범주 비율' "
                           "차례와 다르게 두었습니다.")
# 범주 열만 있고 평균색 열이 없는 표(예: 배 면적비 레시피)·평균색 열만 있는 표의 글(검증 UI-P6-06). 둘 다 있으면
# 위 COLOR_COLUMN_ORDER_NOTE 그대로입니다(Phase 5 파일과 같음).
CATEGORY_ONLY_ORDER_NOTE = ("무게중심 다음에 색 범주 열(범주마다 _px 와 _비율_%, 그리고 배경으로분류_px)을 두었습니다. 기존 "
                            "열의 자리·이름·값을 바꾸지 않으려고 docs/SPEC.md 11장의 '충실도, 색 범주 비율' 차례와 다르게 "
                            "두었습니다.")
COLOR_ONLY_ORDER_NOTE = ("무게중심 다음에 평균색 여섯 열을 두었습니다. 기존 열의 자리·이름·값을 바꾸지 않으려고 "
                         "docs/SPEC.md 11장의 '충실도, 색 범주 비율' 차례와 다르게 두었습니다.")


def _color_order_note(cats, color):
    """열 순서 글의 색 열 부분(없으면 None). 범주 열·평균색 열 가운데 실제로 둔 것만 말합니다."""
    if cats and color:
        return COLOR_COLUMN_ORDER_NOTE
    if cats:
        return CATEGORY_ONLY_ORDER_NOTE
    if color:
        return COLOR_ONLY_ORDER_NOTE
    return None


RECIPES_COUNT_ROW = "레시피별 사진 수"
MIXED_RECIPES_NAME = "여러 레시피"
DEFINITION_MIXED_NOTE = "(레시피마다 기본 정의가 달라 첫 사진의 레시피를 따랐습니다)"
CATEGORY_COLUMNS_ROW = "색 범주 열"
CATEGORY_COLUMNS_VALUE = "넣음: %s(배경 범주는 열로 두지 않음)"
CATEGORY_DENOMINATOR_ROW = "색 범주 비율의 분모"
CATEGORY_DENOMINATOR_NOTE = ("물체 면적(면적 열을 센 픽셀. 구멍 메우기를 켠 사진은 메운 구멍 포함)입니다. 사진에서 잰 2차원 "
                             "면적비이고 무게비가 아닙니다.")
CATEGORY_MIXED_ROW = "색 범주 열 빈칸"
CATEGORY_MIXED_NOTE = ("이 범주로 분석하지 않은 사진(다른 레시피, 다른 범주 이름, 색 범주 열을 내지 않는 레시피)의 행은 그 "
                       "범주 칸이 빈칸이고, 영상별 요약에서도 빈칸입니다.")
CATEGORY_MIXED_IMAGES_ROW = "색 범주 열 빈칸인 사진"
CATEGORY_PER_IMAGE_ROW = "색 범주 열 값"
CATEGORY_PER_IMAGE_NO = "없음(이 사진의 행과 영상별 요약의 색 범주 칸은 빈칸)"
# 범주가 일부만 같은 사진: 그 사진의 범주 칸에는 값이 있으므로 '없음'이라 적지 않습니다(재수정 V5N-02)
CATEGORY_PER_IMAGE_SOME = "일부: %s(이 사진에 없는 범주의 칸은 빈칸)"
CATEGORY_MIXED_IMAGES_LONG = "%d장(이름이 길어 줄였습니다. 사진마다 '" + CATEGORY_PER_IMAGE_ROW + "' 줄을 보십시오.)"
COLOR_NOTE_ROW = "평균 색"
COLOR_NOTE = "평균 색은 같은 장비·같은 설정으로 찍은 사진끼리만 비교합니다. 색 보정을 하지 않은 잰 값입니다."
COLOR_PIXELS_ROW = "평균 색 화소"
COLOR_PIXELS_NOTE = ("물체의 면적을 센 픽셀과 같은 픽셀의 평균입니다. 구멍 메우기를 켠 사진은 메운 구멍 픽셀도 들어가고, 끈 "
                     "사진은 들어가지 않습니다(사진마다 '구멍 메우기' 줄).")
COLOR_MIXED_ROW = "평균색 열 빈칸"
COLOR_MIXED_NOTE = ("평균 색을 내지 않는 레시피로 분석한 사진의 행은 평균색 칸이 빈칸이고, 영상별 요약에서도 "
                    "빈칸입니다.")
COLOR_MIXED_IMAGES_ROW = "평균색 열 빈칸인 사진"
COLOR_PER_IMAGE_ROW = "평균색 열 값"
COLOR_PER_IMAGE_NO = "없음(이 사진의 행과 영상별 요약의 평균색 칸은 빈칸)"
COLOR_MIXED_IMAGES_LONG = "%d장(이름이 길어 줄였습니다. 사진마다 '" + COLOR_PER_IMAGE_ROW + "' 줄을 보십시오.)"
PER_IMAGE_YES = "있음"
RECIPE_PER_IMAGE_ROW = "레시피"
SAMPLE_DISTANCE_ROW = "표본색 분류 거리"
SAMPLE_DIAMETER_ROW = "표본색 지름"
SAMPLE_DIAMETER_NOTE = "찍은 점 둘레 지름 %d px 원 안의 채널별 중앙값입니다(docs/SPEC.md 5.1)." % SAMPLE_DIAMETER
SAMPLE_ROW = "표본색: %s"
SAMPLE_POINT_TEXT = "R, G, B = %d, %d, %d ('%s' x %d, y %d)"
# Phase 11 기록(P11-H). 점에 출처('origin')가 있는 사진만 점 글 뒤에 ' · <출처>' 를 붙이고, 자동 제안 점이 있으면 그 규칙 줄을
# 더합니다. 최소 면적을 제안 값으로 정한 사진, 모두 분석에서 사진마다 표본을 찍은 사진에만 줄을 더합니다(그 밖은 예전과 같음).
SAMPLE_ORIGIN_TEXT = " · %s"
SUGGEST_RULE_ROW = "표본 자동 찍기"
SUGGEST_RULE_TEXT = "규칙 %s, 시작색 R, G, B = %s, 임계값(ΔE*ab) %.2f, 배경 색 %d개"
MIN_AREA_ORIGIN_ROW = "최소 면적 정한 방법"
MIN_AREA_ORIGIN_TEXT = "%s · '%s'의 %d번째로 큰 물체 넓이 %d px 에서 셈"
SAMPLE_SUGGESTION_ROW = "모두 분석의 사진마다 표본 자동 찍기"
SAMPLE_SUGGESTION_OK = "이 사진에서 찍음"
SAMPLE_SUGGESTION_FAILED = "찍지 못해 '%s' 사진의 표본으로 분석함(%s)"
COLOR_JSON = {"ratio_denominator": "물체 면적(면적 열을 센 픽셀)", "ratio_kind": "2차원 면적비(무게비 아님)",
              "mean_color": "픽셀별 L*a*b*(D65) 평균, RGB 산술 평균",
              "mean_color_pixels": "면적 열을 센 픽셀과 같음(구멍 메우기를 켜면 메운 구멍 포함)",
              "sample_diameter_px": SAMPLE_DIAMETER, "sample_statistic": "채널별 중앙값",
              "comparison_note": "평균 색은 같은 장비·같은 설정으로 찍은 사진끼리만 비교합니다.", "corrected": False}
CATEGORY_MISMATCH_TEXT = "'%s' 사진의 색 범주를 다시 셌더니 분석 때와 달라 내보내지 않았습니다."
CATEGORY_MISMATCH_ADVICE = "이 사진을 다시 분석한 뒤 내보내 주십시오."
LABEL_FORMULA = ("1부터 매긴 물체 번호(물체의 첫 픽셀을 래스터 순서로 만난 차례). ImageJ 결과표의 행 번호에 해당합니다. "
                 "ImageJ 의 'Label' 열(영상 제목)과는 다릅니다.")
_FORMAT = "plantimg.export/1"
# Phase 6 부분 영역(설계 5.5~5.7). 부분 영역 열이 있을 때만 씁니다(없으면 예전과 같은 파일).
PART_COLUMN_ORDER_NOTE = "부분 영역 열(배 또는 강)은 색 범주 열 뒤, SG 열 앞에 둡니다."
PART_SUMMARY_ROW = "부분 영역 열 요약 계산"
PART_SUMMARY_NOTE = ("부분 영역 열의 평균·표준편차는 빈칸(영역을 그리지 않은 낟알, 배가 없어 길이·폭을 잴 수 없는 낟알, "
                     "배유가 없는 낟알(낟알 전체가 배라서 배_배유_면적비를 셀 수 없음), 강을 찾지 못한 단면, 구멍 메우기를 "
                     "켜서 강을 잴 수 없는 단면)을 빼고 셉니다. 그래서 열마다 평균에 쓴 물체 수가 '개수'보다 적을 수 있고, 값이 "
                     "하나뿐이면 표준편차가 빕니다.")
PART_COLUMNS_ROW = "부분 영역 열"
PART_COLUMNS_VALUE = {"embryo": "넣음: 배(배면적, 배면적비, 배_배유_면적비, 배길이_Feret, 배폭_MinFeret)",
                      "lumen": "넣음: 강(바깥면적, 강면적, 강면적비, 벽면적, 등가벽두께, 그밖구멍)"}
PART_EMBRYO_ROWS = (
    ("배 면적비의 분모", "물체 면적(면적 열을 센 픽셀. 종자 레시피는 메운 구멍 포함)입니다."),
    ("면적비와 무게비", "배면적비와 배_배유_면적비는 사진에서 잰 2차원 면적비입니다. 문헌의 배 비율은 대부분 무게비(배/배유 "
                       "무게비, 현미 중 쌀눈 무게 비율)이므로 값을 바로 견주지 마십시오. 무게비가 필요하면 일부 시료로 둘의 "
                       "관계를 먼저 확인해 주십시오."),
    ("배 길이·폭", "배가 여러 조각이면 길이·폭은 가장 큰 조각(8-연결)의 ImageJ Feret·MinFeret 이고, 배면적·배면적비는 모든 "
                  "조각으로 셉니다. 조각 수에 문턱을 두지 않습니다."),
)
PART_DRAWN_ROW = ("직접 그린 영역", "픽셀 중심이 다각형 안에 드는 픽셀 가운데 그 물체의 픽셀만 셉니다. 다각형이 겹치면 한 번만 "
                                  "세고, 두 물체에 걸치면 더 많이 겹친 물체에만 넣습니다.")
PART_LUMEN_ROW = ("강의 정의", "단면 바깥 윤곽 안에서 단면이 아닌 픽셀의 4-연결 덩어리 가운데 가장 큰 것입니다. 벽면적 = "
                              "바깥면적 − 강면적이고, 등가벽두께 = (√(4·바깥면적/π) − √(4·강면적/π)) ÷ 2 입니다. 강을 찾지 "
                              "못한 단면은 강면적·강면적비·등가벽두께가 빈칸이고 벽면적은 바깥면적과 같습니다. 구멍 "
                              "메우기를 켠 사진은 강이 채워져 강면적·강면적비·벽면적·등가벽두께·그밖구멍이 모두 "
                              "빈칸입니다.")
PART_MIXED_ROW = "부분 영역 열 빈칸"
PART_MIXED_NOTE = "부분 영역을 재지 않은 레시피로 분석한 사진의 행은 부분 영역 칸이 빈칸이고, 영상별 요약에서도 빈칸입니다."
PART_MIXED_IMAGES_ROW = "부분 영역 열 빈칸인 사진"
PART_PER_IMAGE_ROW = "부분 영역 열 값"
PART_PER_IMAGE_NO = "없음(이 사진의 행과 영상별 요약의 부분 영역 칸은 빈칸)"
PART_MIXED_IMAGES_LONG = "%d장(이름이 길어 줄였습니다. 사진마다 '" + PART_PER_IMAGE_ROW + "' 줄을 보십시오.)"
PART_SOURCE_ROW = "배 재는 법"
PART_SOURCE_COLOR = "색으로(표본색 '%s' 범주)"
PART_SOURCE_DRAW = "직접 그림(영역 %d개)"
PART_NO_REGION_ROW = "영역을 그리지 않은 물체"
PART_NO_REGION_VALUE = "%d개(그 행의 배 칸은 빈칸): 번호 %s"
PART_REGION_FILE_ROW = "영역 파일"
PART_WARNINGS_ROW = "부분 영역 주의"
REGIONS_DIR = "영역"
PART_JSON = {
    "ratio_kind": "2차원 면적비(무게비 아님)",
    "embryo": {"area_denominator": "물체 면적(면적 열을 센 픽셀)",
               "length_width": "가장 큰 8-연결 조각의 ImageJ Feret·MinFeret",
               "region_rule": "픽셀 중심이 다각형 안(짝홀 규칙, 경계 반열림)인 픽셀 ∩ 물체 픽셀"},
    "lumen": {"lumen": "바깥 윤곽 안 비단면 픽셀의 4-연결 덩어리 중 가장 큰 것", "wall_area": "바깥면적 − 강면적",
              "wall_thickness": "(√(4·바깥/π) − √(4·강/π)) / 2"},
}
_HASH_CHUNK = 1 << 20

# 시트 1(개체별 값)의 열 정의. 열 이름과 ImageJ 키를 이곳 한 곳에만 둡니다(docs/PHASE4_PLAN.md 8장 표, 결정 P4-4).
#   id      : 열을 가리키는 이름(엔진 행의 키와 같거나, 계산한 열은 새 이름)
#   name    : 열 이름 틀. {L} 은 길이 단위(mm 또는 px), {A} 는 넓이 단위(mm2 또는 px2)
#   kind    : 'text'(영상 이름), 'int'(물체 번호), 'area', 'length', 'ratio'(단위 없음)
#   key     : 값을 가져올 엔진 행(plantimg.measure 4장 키)의 키. 계산한 열은 None
#   imagej  : ImageJ 결과표의 열 이름. ImageJ 열이 아니면 None(RectL·RectW 는 plantimg 추가 항목, SPEC 4장)
#   ratio   : 계산한 장폭비의 (분자 열 id, 분모 열 id). 엔진 행에 장폭비 키가 없어 이 표의 두 열 값으로 나눕니다
#   group   : 길이·폭·장폭비 정의 묶음(DEFINITIONS 의 하나) 또는 None
#   summary : '영상별 요약'에 평균·표준편차를 낼지(무게중심과 이름·번호는 내지 않음, 결정 P4-3)
#   source  : (SG 열만) 'sg'. 값을 엔진 행(rows)이 아니라 같은 번호의 sg_rows 행에서 가져옵니다(key 는 그 행의 키).
#             SG 열은 group 'SG' 이지만 정의 묶음 정렬에 끼지 않고, SG 값이 있는 표에서만 맨 끝에 붙습니다.
COLUMN_SPECS = (
    {"id": "image", "name": "영상 이름", "kind": "text", "key": None, "imagej": None, "group": None,
     "summary": False},
    # 물체 번호는 ImageJ 결과표의 이름 없는 행 번호에 해당합니다. ImageJ 의 'Label' 열은 영상 제목(+ROI 이름)이라
    # 대응하는 ImageJ 열 이름이 없습니다(imagej=None, 검증 V-VAL-01).
    {"id": "Label", "name": "물체 번호", "kind": "int", "key": "Label", "imagej": None, "group": None,
     "summary": False},
    {"id": "Area", "name": "면적_{A}(Area)", "kind": "area", "key": "Area", "imagej": "Area", "group": None,
     "summary": True},
    {"id": "Feret", "name": "최대지름_Feret_{L}(Feret)", "kind": "length", "key": "Feret", "imagej": "Feret",
     "group": "Feret", "summary": True},
    {"id": "MinFeret", "name": "최소지름_Feret_{L}(MinFeret)", "kind": "length", "key": "MinFeret",
     "imagej": "MinFeret", "group": "Feret", "summary": True},
    {"id": "AR_Feret", "name": "장폭비_Feret", "kind": "ratio", "key": None, "imagej": None,
     "ratio": ("Feret", "MinFeret"), "group": "Feret", "summary": True},
    {"id": "Major", "name": "장축_타원_{L}(Major)", "kind": "length", "key": "Major", "imagej": "Major",
     "group": "타원", "summary": True},
    {"id": "Minor", "name": "단축_타원_{L}(Minor)", "kind": "length", "key": "Minor", "imagej": "Minor",
     "group": "타원", "summary": True},
    {"id": "AR", "name": "장폭비_타원(AR)", "kind": "ratio", "key": "AR", "imagej": "AR", "group": "타원",
     "summary": True},
    {"id": "RectL", "name": "긴변_사각형_{L}", "kind": "length", "key": "RectL", "imagej": None,
     "group": "사각형", "summary": True},
    {"id": "RectW", "name": "짧은변_사각형_{L}", "kind": "length", "key": "RectW", "imagej": None,
     "group": "사각형", "summary": True},
    {"id": "AR_Rect", "name": "장폭비_사각형", "kind": "ratio", "key": None, "imagej": None,
     "ratio": ("RectL", "RectW"), "group": "사각형", "summary": True},
    {"id": "Perim.", "name": "둘레_{L}(Perim.)", "kind": "length", "key": "Perim.", "imagej": "Perim.",
     "group": None, "summary": True},
    {"id": "Circ.", "name": "원형도(Circ.)", "kind": "ratio", "key": "Circ.", "imagej": "Circ.", "group": None,
     "summary": True},
    {"id": "Solidity", "name": "충실도(Solidity)", "kind": "ratio", "key": "Solidity", "imagej": "Solidity",
     "group": None, "summary": True},
    {"id": "Round", "name": "둥글기(Round)", "kind": "ratio", "key": "Round", "imagej": "Round", "group": None,
     "summary": True},
    {"id": "X", "name": "무게중심X_{L}(X)", "kind": "length", "key": "X", "imagej": "X", "group": None,
     "summary": False},
    {"id": "Y", "name": "무게중심Y_{L}(Y)", "kind": "length", "key": "Y", "imagej": "Y", "group": None,
     "summary": False},
    # SG 여섯 열(SG 3단계, 사용자 결정 2026-12-10 질문 B). 순서는 plantimg.sg.SG_TABLE_KEYS 와 같습니다.
    # ImageJ 결과표에 없는 열이므로 이름 끝에 ImageJ 열 이름을 괄호로 붙이지 않습니다(긴변_사각형_mm 와 같은 규칙).
    {"id": "SG_L", "name": "길이_SG_{L}", "kind": "length", "key": "SG_L", "imagej": None, "group": "SG",
     "summary": True, "source": "sg"},
    {"id": "SG_W", "name": "폭_SG_{L}", "kind": "length", "key": "SG_W", "imagej": None, "group": "SG",
     "summary": True, "source": "sg"},
    {"id": "SG_LWR", "name": "장폭비_SG", "kind": "ratio", "key": "SG_LWR", "imagej": None, "group": "SG",
     "summary": True, "source": "sg"},
    {"id": "SG_AS", "name": "면적_SG_{A}", "kind": "area", "key": "SG_AS", "imagej": None, "group": "SG",
     "summary": True, "source": "sg"},
    {"id": "SG_PL", "name": "둘레_SG_{L}", "kind": "length", "key": "SG_PL", "imagej": None, "group": "SG",
     "summary": True, "source": "sg"},
    {"id": "SG_CS", "name": "원형도_SG", "kind": "ratio", "key": "SG_CS", "imagej": None, "group": "SG",
     "summary": True, "source": "sg"},
)
# SG 열의 id(표의 순서). plantimg.sg.SG_TABLE_KEYS 와 같습니다(시험으로 확인).
SG_COLUMN_IDS = tuple(s["id"] for s in COLUMN_SPECS if s.get("source") == "sg")
# SG 열 정의 글의 공통 뒷부분(사용자 결정 2026-12-10: 'SmartGrain 논문 정의로 잰 값', 'ImageJ 정의 열과 값이 다른 것이 정상')
SG_FORMULA_COMMON = ("SmartGrain 논문 정의(Tanabata 등 2012)로 잰 값입니다. 윤곽은 OpenCV 윤곽(픽셀 중심을 이은 "
                     "다각형)입니다. 그래서 픽셀 모서리를 따라 재는 ImageJ 정의 열과 값이 다른 것이 정상입니다. 기본 정의 "
                     "선택과 상관없이 표 맨 끝 여섯 열에 둡니다. 잴 수 없는 물체(한 줄짜리 등)는 빈칸이고, 영상별 요약의 "
                     "SG 평균·표준편차에서 뺍니다('%s' 줄). "
                     "정의: docs/SPEC_추가_SG방식_종자형태.md 3장." % SG_SUMMARY_ROW)
SG_FORMULAS = {
    "SG_L": "SG_L: 윤곽점 두 개 사이 거리의 최댓값(길이 선분).",
    "SG_W": "SG_W: 길이 선분에 수직인 직선으로 윤곽 다각형을 자른 단면(가장 바깥 두 교점 사이) 가운데 가장 긴 것.",
    "SG_LWR": "SG_LWR = SG_L ÷ SG_W(plantimg.sg 가 낸 값 그대로. 이 표의 두 열로 다시 나누지 않음).",
    "SG_AS": "SG_AS: 윤곽점을 차례로 이은 다각형의 넓이. 물체 안의 구멍은 채워서 셉니다(ImageJ 면적 열과 다름).",
    "SG_PL": "SG_PL: 같은 다각형(윤곽점을 차례로 이은 것)의 둘레.",
    "SG_CS": "SG_CS = 4π × SG_AS ÷ SG_PL².",
}
_SPEC_BY_ID = {s["id"]: s for s in COLUMN_SPECS}
_UNIT_TEXT = {
    "mm": {"length": "mm", "area": "mm²", "L": "mm", "A": "mm2"},
    "px": {"length": "px", "area": "px²", "L": "px", "A": "px2"},
}


class ExportError(Exception):
    """내보내기를 막거나 실패했을 때 냅니다. 화면에 그대로 보일 수 있는 글을 담습니다.

    code    : 'no_images', 'unit_mixed', 'same_name', 'duplicate_image', 'scale_changed', 'source_missing',
              'source_unreadable', 'source_changed', 'out_in_source', 'folder_failed', 'write_failed' 가운데 하나
    message : 무엇이 안 됐는지(한국어 존댓말)
    advice  : 할 일(한국어 존댓말)
    names   : 관련된 사진 파일 이름 목록(없으면 빈 목록)
    detail  : 운영체제 오류 글 등 덧붙일 것(없으면 '')
    """

    def __init__(self, code, message, advice, names=(), detail=""):
        super().__init__("%s %s" % (message, advice))
        self.code = code
        self.message = message
        self.advice = advice
        self.names = list(names)
        self.detail = detail


# ---------------------------------------------------------------------------
# 열과 이름
# ---------------------------------------------------------------------------

def _check_unit(unit):
    if unit not in _UNIT_TEXT:
        raise ValueError("unit 은 'mm' 또는 'px' 여야 합니다. 받은 값: %r" % (unit,))
    return unit


def _check_definition(definition):
    if definition not in DEFINITIONS:
        raise ValueError("definition 은 %s 가운데 하나여야 합니다. 받은 값: %r" % (list(DEFINITIONS), definition))
    return definition


def _check_sg(sg, definition):
    if not isinstance(sg, bool):
        raise ValueError("sg 는 True 또는 False 여야 합니다. 받은 값: %r" % (sg,))
    if definition == SG_DEFINITION and not sg:
        raise ValueError("기본 정의 'SG' 는 SG 열이 있는 표(sg=True. 종자 레시피의 결과)에서만 쓸 수 있습니다.")
    return sg


def _ordered_specs(definition, sg=False):
    """기본 정의 묶음을 먼저, 나머지 정의는 DEFINITIONS 순서로 둔 열 정의 목록(SPEC 11장 '기본 정의 먼저').

    SG 열(source 'sg')은 정의 묶음 정렬에 끼지 않고, sg 가 참일 때만 맨 끝(무게중심Y 뒤)에 붙습니다(사용자 결정
    2026-12-10 질문 B). 기본 정의가 'SG' 이면 나머지 세 정의는 DEFINITIONS 순서(Feret, 타원, 사각형)입니다.
    """
    groups = [definition] + [d for d in DEFINITIONS if d != definition]
    base = [s for s in COLUMN_SPECS if s.get("source") != "sg"]
    head = [s for s in base if s["group"] is None and s["id"] in ("image", "Label", "Area")]
    tail = [s for s in base if s["group"] is None and s["id"] not in ("image", "Label", "Area")]
    middle = [s for g in groups for s in base if s["group"] == g]
    sg_cols = [s for s in COLUMN_SPECS if s.get("source") == "sg"] if sg else []
    return head + middle + tail + sg_cols


def _resolved(spec, unit):
    text = _UNIT_TEXT[unit]
    out = dict(spec)
    out["name"] = spec["name"].replace("{L}", text["L"]).replace("{A}", text["A"])
    if spec["kind"] == "length":
        out["unit"] = text["length"]
    elif spec["kind"] == "area":
        out["unit"] = text["area"]
    else:
        out["unit"] = None
    return out


def color_column_specs(categories=(), color=False):
    """색 범주·평균 색 열 정의(DESIGN_P5 4.2). 부를 때마다 새 dict 를 만듭니다.
    categories : 열로 둘 범주 이름(합집합 순서, 배경 범주 뺌). 하나라도 있으면 끝에 '배경으로분류_px' 를 둡니다.
    color      : 평균색 여섯 열을 둘지."""
    out = []
    base = {"key": None, "imagej": None, "group": None, "source": "color"}
    for n in categories:
        out.append(dict(base, id="cat_px:" + n, name=n + "_px", kind="count", summary=False, category=n,
                        field="px", unit="px"))
        out.append(dict(base, id="cat_pct:" + n, name=n + "_비율_%", kind="percent", summary=True, category=n,
                        field="pct", unit="%"))
    if categories:
        out.append(dict(base, id="cat_bg_px", name=CATEGORY_BG_COLUMN, kind="count", summary=False, category=None,
                        field="bg_px", unit="px"))
    if color:
        for field, name in COLOR_FIELDS:
            out.append(dict(base, id="color_" + field, name=name, kind="color", summary=True, category=None,
                            field=field, unit=None))
    return out


# 부분 영역 열(Phase 6 설계 5.1). field 는 plantimg.parts 의 행 키(엔진 키)입니다. 값은 엔진 값 그대로입니다.
PART_KINDS = ("embryo", "lumen")
PART_COLUMN_SPECS = (
    {"id": "part:embryo_area", "name": "배면적_{A}", "kind": "area", "part": "embryo", "field": "area",
     "formula": ("물체 안 배 픽셀 수 × (mm/px)². 배는 '색으로'면 '배' 범주로 분류된 픽셀, '직접 그리기'면 그린 다각형(픽셀 "
                 "중심이 안에 드는 픽셀)과 물체가 겹친 픽셀입니다. 배가 여러 조각이면 모든 조각을 셉니다.")},
    {"id": "part:embryo_pct", "name": "배면적비_%", "kind": "percent", "part": "embryo", "field": "pct",
     "formula": "배 픽셀 수 ÷ 물체 면적(면적 열을 센 픽셀) × 100. 사진에서 잰 2차원 면적비이고 무게비가 아닙니다."},
    {"id": "part:embryo_rest_pct", "name": "배_배유_면적비_%", "kind": "percent", "part": "embryo", "field": "rest_pct",
     "formula": ("배 픽셀 수 ÷ (물체 면적 − 배 픽셀 수) × 100. 배유는 낟알에서 배를 뺀 나머지 픽셀입니다. 2차원 면적비이고 "
                 "무게비가 아닙니다.")},
    {"id": "part:embryo_feret", "name": "배길이_Feret_{L}", "kind": "length", "part": "embryo", "field": "feret",
     "formula": ("배의 가장 큰 8-연결 조각의 ImageJ Feret(최대 캘리퍼 지름)입니다. 배면적·배면적비는 모든 조각으로 "
                 "셉니다.")},
    {"id": "part:embryo_minferet", "name": "배폭_MinFeret_{L}", "kind": "length", "part": "embryo",
     "field": "minferet",
     "formula": ("배의 가장 큰 8-연결 조각의 ImageJ MinFeret(최소 캘리퍼 지름)입니다. 배면적·배면적비는 모든 조각으로 "
                 "셉니다.")},
    {"id": "part:outer_area", "name": "바깥면적_{A}", "kind": "area", "part": "lumen", "field": "outer_area",
     "formula": "단면 바깥 윤곽 안의 픽셀 수(강·구멍 포함) × (mm/px)²."},
    {"id": "part:lumen_area", "name": "강면적_{A}", "kind": "area", "part": "lumen", "field": "lumen_area",
     "formula": ("바깥 윤곽 안에서 단면이 아닌 픽셀의 4-연결 덩어리 가운데 가장 큰 것(강)의 픽셀 수 × (mm/px)². "
                 "강이 없으면 빈칸.")},
    {"id": "part:lumen_pct", "name": "강면적비_%", "kind": "percent", "part": "lumen", "field": "lumen_pct",
     "formula": "강 픽셀 수 ÷ 바깥 윤곽 안 픽셀 수 × 100(2차원 면적비). 강이 없으면 빈칸."},
    {"id": "part:wall_area", "name": "벽면적_{A}", "kind": "area", "part": "lumen", "field": "wall_area",
     "formula": ("바깥면적 − 강면적(강이 없으면 바깥면적). 강이 아닌 작은 구멍(그밖구멍)은 벽에 넣습니다. 면적 열 + "
                 "그밖구멍과 같습니다. 구멍 메우기를 켠 사진은 빈칸.")},
    {"id": "part:wall_thickness", "name": "등가벽두께_{L}", "kind": "length", "part": "lumen",
     "field": "wall_thickness",
     "formula": ("(√(4·바깥면적/π) − √(4·강면적/π)) ÷ 2. 바깥과 강을 같은 넓이의 원으로 본 두 지름 차의 절반입니다. "
                 "강이 없으면 빈칸.")},
    {"id": "part:other_holes_area", "name": "그밖구멍_{A}", "kind": "area", "part": "lumen",
     "field": "other_holes_area",
     "formula": "바깥 윤곽 안의 구멍 가운데 강이 아닌 것의 픽셀 수 합 × (mm/px)². 구멍 메우기를 켠 사진은 빈칸."},
)


def _part_kinds(parts):
    """parts 인자를 PART_KINDS 차례의 튜플로 바꿉니다(언제나 embryo → lumen). 모르는 값이면 ValueError."""
    if isinstance(parts, str):
        parts = (parts,)
    parts = tuple(parts or ())
    bad = [k for k in parts if k not in PART_KINDS]
    if bad:
        raise ValueError("부분 영역 종류는 %s 가운데 하나여야 합니다. 받은 값: %r" % (PART_KINDS, bad))
    return tuple(k for k in PART_KINDS if k in parts)


def part_column_specs(kinds=()):
    """부분 영역 열 정의(설계 5.1). 부를 때마다 새 dict 를 만듭니다. 이름의 {A}·{L} 은 아직 채우지 않은 틀입니다.
    kinds : ('embryo',), ('lumen',), ('embryo', 'lumen') 가운데 하나(차례는 언제나 embryo → lumen)."""
    kinds = _part_kinds(kinds)
    return [dict(s, key=None, imagej=None, group=None, summary=True, source="part")
            for k in kinds for s in PART_COLUMN_SPECS if s["part"] == k]


def _resolved_part(spec, unit):
    out = _resolved(spec, unit)
    if spec["kind"] == "percent":
        out["unit"] = "%"
    return out


def sheet1_columns(unit="mm", definition="Feret", sg=False, categories=(), color=False, parts=()):
    """시트 1(개체별 값)과 CSV 의 열 목록. 원소: COLUMN_SPECS 의 dict 에 'name'(단위를 넣은 열 이름)과
    'unit'('mm', 'mm²', 'px', 'px²' 또는 None)을 채운 새 dict 입니다.

    unit       : 'mm'(축척 있음) 또는 'px'(축척 없음. _mm → _px, _mm2 → _px2).
    definition : 기본 정의(DEFINITIONS 의 하나). 그 묶음을 먼저 둡니다. 'SG' 는 sg=True 일 때만 받습니다.
    sg         : SG 여섯 열을 맨 끝에 붙일지(종자 레시피의 결과를 내보낼 때 참). 기본 False 이면 예전과 같은 18열입니다.
    categories, color : 색 범주 열·평균색 열(color_column_specs). 무게중심Y 바로 뒤, SG 열 앞에 둡니다(DESIGN_P5 4.2).
                 기본값(없음)이면 예전과 같은 열입니다.
    parts      : 부분 영역 열의 종류(part_column_specs, Phase 6 설계 5.1). 색 열 뒤, SG 열 앞에 둡니다. 기본값(없음)이면
                 예전과 같은 열입니다.
    """
    unit = _check_unit(unit)
    definition = _check_definition(definition)
    sg = _check_sg(sg, definition)
    cols = [_resolved(s, unit) for s in _ordered_specs(definition, sg)]
    extra = color_column_specs(categories, color) + [_resolved_part(s, unit) for s in part_column_specs(parts)]
    if extra:
        at = next((i for i, c in enumerate(cols) if c.get("source") == "sg"), len(cols))
        cols[at:at] = extra
    return cols


def summary_columns(unit="mm", definition="Feret", sg=False, categories=(), color=False, parts=()):
    """시트 2(영상별 요약)의 열 이름 목록: 영상 이름, 개수, 그리고 요약하는 열마다 '평균_<열 이름>',
    '표준편차_<열 이름>'(시트 1 열 순서, 무게중심 제외. 결정 P4-3). sg 가 참이면 SG 여섯 열의 것이 맨 끝입니다."""
    names = ["영상 이름", "개수"]
    for col in sheet1_columns(unit, definition, sg, categories, color, parts):
        if col["summary"]:
            names.append("평균_" + col["name"])
            names.append("표준편차_" + col["name"])
    return names


def _formula(col, cols_by_id):
    if col.get("source") == "part":
        return col["formula"]
    if col.get("source") == "color":
        field = col["field"]
        if field == "px":
            return CATEGORY_PX_FORMULA % col["category"]
        if field == "pct":
            return CATEGORY_PCT_FORMULA % col["category"]
        if field == "bg_px":
            return CATEGORY_BG_FORMULA
        return COLOR_RGB_FORMULA % field if field in ("R", "G", "B") else COLOR_LAB_FORMULA
    if col.get("source") == "sg":
        return "%s %s" % (SG_FORMULAS[col["id"]], SG_FORMULA_COMMON)
    if col.get("ratio"):
        num, den = col["ratio"]
        return "%s ÷ %s(이 표의 '%s' 열 값 ÷ '%s' 열 값)" % (
            _SPEC_BY_ID[num]["key"], _SPEC_BY_ID[den]["key"], cols_by_id[num]["name"], cols_by_id[den]["name"])
    if col["id"] == "image":
        return "사진 파일 이름(확장자 포함)"
    if col["id"] == "Label":
        return LABEL_FORMULA
    if col["imagej"] is None:
        return "%s(plantimg 추가 항목, ImageJ 열 아님. docs/SPEC.md 4장)" % col["key"]
    return "ImageJ %s" % col["imagej"]


def column_definitions(unit="mm", definition="Feret", sg=False, categories=(), color=False, parts=()):
    """열 정의 목록(분석 조건 기록용): [{'name', 'id', 'imagej', 'engine_key', 'unit', 'formula'}] 시트 1 열 순서.
    SG 열의 engine_key 는 sg_rows 행의 키(SG_L 등)입니다. 색 열(categories, color)의 engine_key 는 None 입니다."""
    cols = sheet1_columns(unit, definition, sg, categories, color, parts)
    by_id = {c["id"]: c for c in cols}
    return [{"name": c["name"], "id": c["id"], "imagej": c["imagej"], "engine_key": c["key"], "unit": c["unit"],
             "formula": _formula(c, by_id)} for c in cols]


def export_folder_name(recipe_name, now):
    """결과 폴더 이름(뒤의 _2 같은 겹침 번호는 빼고): '<YYYYMMDD_HHMMSS>_<레시피 이름>'.

    레시피 이름의 빈칸은 '_' 로 바꿉니다. Windows 파일 이름에 쓸 수 없는 글자(<>:"/\\|?* 와 제어 문자)도 '_' 로
    바꿉니다.
    """
    if not isinstance(recipe_name, str) or not recipe_name.strip():
        raise ValueError("recipe_name 은 빈 글이 아닌 문자열이어야 합니다. 받은 값: %r" % (recipe_name,))
    safe = []
    for ch in recipe_name.strip():
        if ch.isspace() or ch in '<>:"/\\|?*' or ord(ch) < 32:
            safe.append("_")
        else:
            safe.append(ch)
    return "%s_%s" % (now.strftime("%Y%m%d_%H%M%S"), "".join(safe).rstrip(". "))


def make_export_folder(out_root, recipe_name, now=None):
    """out_root 아래에 결과 폴더를 새로 만들고 (전체 경로, 이름)을 돌려줍니다.

    이름은 export_folder_name 규칙입니다. 같은 이름이 이미 있으면 '_2', '_3', … 을 붙입니다(만드는 순간에
    확인하므로 동시에 두 번 불러도 같은 폴더를 함께 쓰지 않습니다). out_root 가 없으면 만듭니다.
    export_results 와 plantimg.app.paths.make_result_folder 가 이 함수를 씁니다(규칙을 한 곳에 둠, 검증 V4-10).
    now: datetime.datetime 또는 None(지금 시각).
    예외: OSError(폴더를 만들 수 없을 때), ValueError(레시피 이름이나 now 가 맞지 않을 때).
    """
    return _make_folder(out_root, export_folder_name(recipe_name, _now_local(now)))


def qa_file_names(paths):
    """사진 경로 목록에 대해 겹치지 않는 QA 그림 파일 이름 목록을 돌려줍니다(같은 순서).

    tools/phase3_qa.py 의 qa_file_names 와 같은 규칙입니다(그 함수는 그대로 둡니다).
    보통은 <원본 이름>_QA.jpg 입니다. 확장자만 다른 사진이 함께 있으면 그 사진들은 <원본 이름>_<확장자>_QA.jpg
    로 씁니다. 윈도우는 파일 이름의 대소문자를 가리지 않으므로 대소문자를 무시하고 겹침을 봅니다. 그래도
    겹치면(예: 낟알.png 와 낟알.PNG) 뒤에 _2, _3 을 붙입니다.
    """
    stems = [os.path.splitext(os.path.basename(p))[0] for p in paths]
    counts = {}
    for s in stems:
        counts[s.casefold()] = counts.get(s.casefold(), 0) + 1
    used = set()
    names = []
    for p, s in zip(paths, stems):
        if counts[s.casefold()] > 1:
            ext = os.path.splitext(p)[1].lstrip(".").lower()
            base = "%s_%s" % (s, ext)
        else:
            base = s
        name = base + "_QA.jpg"
        k = 2
        while name.casefold() in used:
            name = "%s_%d_QA.jpg" % (base, k)
            k += 1
        used.add(name.casefold())
        names.append(name)
    return names


# ---------------------------------------------------------------------------
# 값
# ---------------------------------------------------------------------------

def _finite(value):
    """유한한 실수면 float, 아니면 None(빈 칸)."""
    if value is None:
        return None
    v = float(value)
    return v if math.isfinite(v) else None


def _color_value(col, color_row):
    """색 열 하나의 값(DESIGN_P5 4.2 표). color_row: {'ratio': ratios[번호] 또는 None, 'color': colors[번호] 또는 None}
    또는 None(그 사진의 표지가 거짓). 값은 엔진 값 그대로이고 다시 세지 않습니다."""
    if color_row is None:
        return None
    field = col["field"]
    if field in ("px", "pct", "bg_px"):
        ratio = color_row.get("ratio")
        if ratio is None:
            return None
        if field == "bg_px":
            return int(ratio["excluded_px"])
        if col["category"] in (color_row.get("hidden") or ()):
            return None                          # 배 레시피 사진의 '배' 범주 칸(Phase 6 설계 5.1, C-03)
        if field == "px":
            v = (ratio.get("counts") or {}).get(col["category"])
            return int(v) if v is not None else None
        v = (ratio.get("ratios_pct") or {}).get(col["category"])
        return _finite(v) if v is not None else None
    colors = color_row.get("color")
    return _finite(colors.get(field)) if colors is not None else None


def _row_values(cols, name, row, sg_row=None, color_row=None, part_row=None):
    """엔진 행 하나(와 같은 번호의 sg_rows 행)를 시트 1 의 값 목록으로 바꿉니다(반올림 없음).
    유한하지 않은 값(NaN 등)은 None(빈 칸)입니다. sg_row 가 None 이면(SG 값이 없는 사진의 행. V-NUM-02) SG 칸도
    None(빈 칸)입니다. 잴 수 없는 물체(NaN)와 같은 표기입니다."""
    values = {}
    out = []
    for col in cols:
        if col["kind"] == "text":
            v = name
        elif col.get("source") == "sg":
            v = _finite(sg_row[col["key"]]) if sg_row is not None else None
        elif col.get("source") == "color":
            v = _color_value(col, color_row)
        elif col.get("source") == "part":
            # 부분 영역 열(Phase 6 설계 5.1): 그 사진의 parts.rows 행 값 그대로. 행이 없으면 빈칸
            v = _finite(part_row.get(col["field"])) if part_row is not None else None
        elif col["kind"] == "int":
            v = int(row[col["key"]])
        elif col["key"] is not None:
            v = _finite(row[col["key"]])
        else:
            num, den = values[col["ratio"][0]], values[col["ratio"][1]]
            v = _finite(num / den) if (num is not None and den is not None and den != 0.0) else None
        values[col["id"]] = v
        out.append(v)
    return out


def _mean_sd(values):
    """평균과 n−1 표준편차. 값이 없으면 (None, None), 하나면 (값, None)."""
    vals = [v for v in values if v is not None]
    if not vals:
        return None, None
    n = len(vals)
    mean = math.fsum(vals) / n
    if n < 2:
        return mean, None
    var = math.fsum((v - mean) ** 2 for v in vals) / (n - 1)
    return mean, math.sqrt(var)


def _csv_text(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    return str(value)


def _json_value(value):
    """JSON 으로 쓸 수 있는 값으로 바꿉니다(numpy 값·튜플·배열, NaN·무한대는 None)."""
    if isinstance(value, dict):
        return {str(k): _json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(v) for v in value]
    if isinstance(value, np.ndarray):
        return [_json_value(v) for v in value.tolist()]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def _on_off(value):
    return "켬" if value else "끔"


def _number_list(numbers):
    return ", ".join(str(int(n)) for n in numbers) if numbers else "없음"


# ---------------------------------------------------------------------------
# 입력 확인과 막는 경우
# ---------------------------------------------------------------------------

_REQUIRED_KEYS = ("path", "sha256", "result")
_RESULT_KEYS = ("rows", "unit", "objects", "excluded", "counts", "conditions", "warnings")


def _label_source(img, result, i):
    """사진 하나의 라벨을 어디서 얻을지 정합니다. 돌려주는 값: (라벨 배열 또는 None, 불러오는 함수 또는 None, 모양).

    'labels_loader' 를 주면 라벨을 지금 풀지 않고 모양(labels_shape)만 확인합니다. QA 그림을 그릴 때 그 사진의 라벨만
    불러 쓰고 버립니다(사진 여러 장의 라벨을 한꺼번에 메모리에 두지 않음, 검증 V4-01).
    """
    loader = img.get("labels_loader")
    if loader is not None:
        if not callable(loader):
            raise ValueError("images[%d] 의 labels_loader 는 함수여야 합니다." % i)
        shape = img.get("labels_shape")
        if (not isinstance(shape, (list, tuple)) or len(shape) != 2
                or not all(isinstance(v, (int, np.integer)) and not isinstance(v, bool) and v > 0 for v in shape)):
            raise ValueError("images[%d] 에 labels_loader 를 주면 labels_shape(세로, 가로 양의 정수)도 주십시오. "
                             "받은 값: %r" % (i, shape))
        return None, loader, (int(shape[0]), int(shape[1]))
    if "labels" not in result:
        raise ValueError("images[%d]['result'] 에 'labels' 가 없습니다. 라벨을 따로 주려면 images[%d] 에 "
                         "labels_loader 와 labels_shape 를 주십시오." % (i, i))
    labels = np.asarray(result["labels"])
    if labels.ndim != 2:
        raise ValueError("images[%d] 의 라벨 영상은 2차원이어야 합니다." % i)
    return labels, None, (int(labels.shape[0]), int(labels.shape[1]))


def _labels_of(it):
    """QA 그림에 쓸 사진 하나의 라벨(2차원 정수 배열). labels_loader 이면 지금 불러 모양을 확인합니다."""
    if it["labels"] is not None:
        return it["labels"]
    labels = np.asarray(it["labels_loader"]())
    if labels.ndim != 2 or (int(labels.shape[0]), int(labels.shape[1])) != it["shape"]:
        raise ValueError("'%s' 의 labels_loader 가 돌려준 라벨 모양 %s 가 labels_shape %s 와 다릅니다."
                         % (it["name"], labels.shape, it["shape"]))
    return labels


def _prepare(images):
    """입력을 확인하고 사진마다 쓸 값을 정리합니다. 구조가 약속과 다르면 ValueError(부르는 쪽 잘못)."""
    if not isinstance(images, (list, tuple)):
        raise ValueError("images 는 사진마다 dict 하나인 목록이어야 합니다. 받은 것: %s" % type(images).__name__)
    if not images:
        raise ExportError("no_images", "내보낼 사진이 없습니다.", "사진을 분석한 뒤 내보내 주십시오.")
    prepared = []
    for i, img in enumerate(images):
        if not isinstance(img, dict):
            raise ValueError("images[%d] 는 dict 여야 합니다." % i)
        missing = [k for k in _REQUIRED_KEYS if k not in img]
        if missing:
            raise ValueError("images[%d] 에 %s 키가 없습니다." % (i, missing))
        result = img["result"]
        if not isinstance(result, dict) or any(k not in result for k in _RESULT_KEYS):
            raise ValueError("images[%d]['result'] 는 analyze_image 가 돌려준 dict 여야 합니다(키 %s)."
                             % (i, list(_RESULT_KEYS)))
        path = os.path.abspath(str(img["path"]))
        name = str(img.get("name") or os.path.basename(path))
        folder = str(img.get("folder") or os.path.dirname(path))
        labels, loader, shape = _label_source(img, result, i)
        row_labels = {int(r["Label"]) for r in result["rows"]}
        sg = _sg_by_label(result, row_labels, i)
        excluded = img.get("user_excluded") or []
        user = sorted({int(k) for k in excluded})
        unknown = [k for k in user if k not in row_labels]
        if unknown:
            raise ValueError("images[%d] 의 user_excluded 에 결과에 없는 물체 번호 %s 가 있습니다." % (i, unknown))
        sha = str(img["sha256"]).strip().lower()
        if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
            raise ValueError("images[%d] 의 sha256 은 16진 64자리여야 합니다. 받은 값: %r" % (i, img["sha256"]))
        rgb = img.get("rgb")
        if rgb is not None:
            rgb = np.asarray(rgb)
            if tuple(rgb.shape[:2]) != shape:
                raise ValueError("images[%d] 의 rgb 크기 %s 가 라벨 크기 %s 와 다릅니다." % (i, rgb.shape, shape))
        scale = img.get("scale")
        if scale is not None and not isinstance(scale, dict):
            raise ValueError("images[%d] 의 scale 은 dict 나 None 이어야 합니다." % i)
        notes = img.get("read_notes") or []
        prepared.append({
            "index": i,
            "path": path,
            "name": name,
            "folder": folder,
            "sha256": sha,
            "size_bytes": img.get("size_bytes"),
            "analyzed_at": img.get("analyzed_at"),
            "result": result,
            "labels": labels,
            "labels_loader": loader,
            "shape": shape,
            "user_excluded": user,
            "scale": dict(scale) if scale is not None else None,
            "read_notes": [str(n) for n in notes],
            "rgb": rgb,
            "sg": sg,
        })
        _prepare_color(prepared[-1], img, result, i)
        _prepare_parts(prepared[-1], img, row_labels, i)
    return prepared


def _prepare_parts(item, img, row_labels, i):
    """부분 영역 입력(Phase 6 설계 5.8)을 확인해 item 에 'parts'·'part_sig' 를 둡니다. 없으면 part_sig 는 None."""
    parts = img.get("parts")
    item["part_sig"] = None
    if parts is None:
        return
    if not isinstance(parts, dict) or parts.get("kind") not in PART_KINDS:
        raise ValueError("images[%d] 의 parts 는 kind 가 %s 가운데 하나인 dict 여야 합니다." % (i, PART_KINDS))
    rows = parts.get("rows")
    if not isinstance(rows, dict):
        raise ValueError("images[%d] 의 parts['rows'] 는 {물체 번호: 행} 이어야 합니다." % i)
    rows = {int(k): v for k, v in rows.items()}
    if set(rows) != set(row_labels):
        raise ValueError("images[%d] 의 parts['rows'] 번호가 결과 rows 의 번호와 다릅니다(넘음 %s, 빠짐 %s)."
                         % (i, sorted(set(rows) - set(row_labels)), sorted(set(row_labels) - set(rows))))
    record = parts.get("region_record")
    if record is not None and (not isinstance(record, dict) or not isinstance(record.get("image"), dict)):
        raise ValueError("images[%d] 의 parts['region_record'] 는 영역 파일 꼴 dict 여야 합니다." % i)
    item["parts"] = dict(parts, rows=rows, regions=list(parts.get("regions") or []),
                         warnings=list(parts.get("warnings") or []),
                         warnings_summary=dict(parts.get("warnings_summary") or {}))
    item["part_sig"] = parts["kind"]


def _prepare_color(item, img, result, i):
    """색 열 표지와 표본색 키(DESIGN_P5 4.1·4.6)를 item 에 더합니다. 표지가 없으면 색 열 값이 없는 사진입니다."""
    for key in ("category_columns", "color_columns"):
        v = img.get(key, False)
        if not isinstance(v, bool):
            raise ValueError("images[%d] 의 %s 는 true·false 여야 합니다. 받은 값: %r" % (i, key, v))
        item[key] = v
    item["ratios"] = result.get("ratios") if item["category_columns"] else None
    item["colors"] = result.get("colors") if item["color_columns"] else None
    bg = img.get("category_background")
    if bg is None:
        bg = ((result.get("conditions") or {}).get("segmentation") or {}).get("background") or ()
    bg = {bg} if isinstance(bg, str) else set(bg)
    names = result.get("category_names") or []
    hidden = img.get("category_hidden")
    if hidden is not None:
        # 배 레시피 사진(Phase 6 설계 5.1, C-03): 이 범주의 색 범주 열은 내지 않습니다
        if not isinstance(hidden, (list, tuple)) or any(not isinstance(n, str) for n in hidden):
            raise ValueError("images[%d] 의 category_hidden 은 범주 이름(문자열) 목록이어야 합니다. 받은 값: %r"
                             % (i, hidden))
        item["category_hidden"] = list(hidden)
    hide = set(hidden or ())
    item["cat_sig"] = (tuple(n for n in names if n not in bg and n not in hide)
                       if item["ratios"] is not None else None)
    item["color_sig"] = item["colors"] is not None
    samples = img.get("category_samples")
    if samples is not None:
        if not isinstance(samples, dict) or not samples:
            raise ValueError("images[%d] 의 category_samples 는 {범주 이름: [(r, g, b), ...]} 여야 합니다." % i)
        for key in ("category_names", "category_colors", "category_background"):
            if key not in img:
                raise ValueError("images[%d] 에 category_samples 를 주면 %s 도 있어야 합니다." % (i, key))
    item["category_samples"] = samples
    item["category_names"] = list(img["category_names"]) if samples is not None else None
    item["category_colors"] = dict(img["category_colors"]) if samples is not None else None
    item["category_background"] = list(img["category_background"]) if samples is not None else None
    item["samples"] = img.get("samples")
    for key in ("min_area_origin", "sample_suggestion"):         # Phase 11 기록(P11-H, 선택)
        value = img.get(key)
        if value is not None and not isinstance(value, dict):
            raise ValueError("images[%d] 의 %s 는 dict 여야 합니다. 받은 값: %r" % (i, key, value))
        item[key] = value
    item["recipe_name"] = img.get("recipe_name")
    item["recipe_id"] = img.get("recipe_id")


def _sg_by_label(result, row_labels, i):
    """결과의 'sg_rows' 를 {물체 번호: 행} 으로 바꿉니다. 'sg_rows' 가 없거나 None 이면(잎·줄기 단면 레시피, 예전 결과)
    None 입니다. 번호는 rows 의 'Label' 과 하나씩 같아야 합니다(같은 최종 라벨로 잰 값. 아니면 ValueError)."""
    sg_rows = result.get("sg_rows")
    if sg_rows is None:
        return None
    if not isinstance(sg_rows, (list, tuple)) or any(not isinstance(r, dict) or "label" not in r for r in sg_rows):
        raise ValueError("images[%d]['result']['sg_rows'] 는 measure_objects_sg 가 돌려준 목록이어야 합니다." % i)
    out = {}
    for r in sg_rows:
        k = int(r["label"])
        if k in out:
            raise ValueError("images[%d] 의 sg_rows 에 물체 번호 %d 가 두 번 있습니다." % (i, k))
        out[k] = r
    if set(out) != row_labels:
        raise ValueError("images[%d] 의 sg_rows 물체 번호가 rows 의 물체 번호와 다릅니다(같은 최종 라벨로 잰 값이어야 "
                         "합니다). rows 에만 있음: %s, sg_rows 에만 있음: %s"
                         % (i, sorted(row_labels - set(out))[:10], sorted(set(out) - row_labels)[:10]))
    return out


def _sg_mode(items):
    """SG 열을 넣을지: 한 사진이라도 결과에 sg_rows 가 있으면 True, 아무 사진에도 없으면 False.

    SG 값이 있는 사진과 없는 사진이 섞여도 받습니다(V-NUM-02, 2026-12-10. 바탕 커밋처럼 종자 결과와 잎 결과를 한 번에
    내보냄). 없는 사진의 행은 SG 칸이 빈칸입니다(_row_values)."""
    return any(it["sg"] is not None for it in items)


def _no_sg_names(items, sg):
    """SG 열이 있는 표에서 SG 값이 없는 사진의 이름(사진 순서). SG 열이 없거나 모든 사진에 SG 값이 있으면 빈 목록이고,
    그때는 분석 조건과 분석조건.json 에 섞임 기록을 넣지 않습니다(섞이지 않은 내보내기의 파일은 예전과 같음)."""
    if not sg:
        return []
    return [it["name"] for it in items if it["sg"] is None]


def _result_scale(result):
    cond = result.get("conditions") or {}
    scale = cond.get("scale") or {}
    if "mm_per_px" in scale:
        return scale["mm_per_px"]
    return (cond.get("objects") or {}).get("mm_per_px")


def _check_blocks(items):
    """막는 경우(파일을 읽지 않고 알 수 있는 것): 단위 섞임, 축척 바뀜, 같은 이름."""
    units = {it["result"]["unit"] for it in items}
    if len(units) > 1:
        px = [it["name"] for it in items if it["result"]["unit"] == "px"]
        quoted = ", ".join("'%s'" % n for n in px)
        raise ExportError(
            "unit_mixed", "%s에 축척이 없어 mm 표에 넣을 수 없습니다." % quoted,
            "이 사진의 축척을 정해 주십시오." if len(px) == 1 else "이 사진들의 축척을 정해 주십시오.", names=px)
    for it in items:
        used = _result_scale(it["result"])
        given = (it["scale"] or {}).get("mm_per_px")
        if it["scale"] is not None and "mm_per_px" in it["scale"] and given != used:
            raise ExportError("scale_changed", "'%s'의 축척이 분석할 때와 다릅니다." % it["name"],
                              "다시 분석한 뒤 내보내 주십시오.", names=[it["name"]])
    seen = {}
    for it in items:
        key = it["name"].casefold()
        if key in seen:
            other = seen[key]
            same_file = (os.path.normcase(os.path.abspath(other["path"]))
                         == os.path.normcase(os.path.abspath(it["path"])))
            if same_file:
                raise ExportError("duplicate_image", "'%s' 사진이 두 번 들어 있습니다." % it["name"],
                                  "같은 사진은 한 번만 넣어 주십시오.", names=[it["name"]])
            raise ExportError(
                "same_name", "'%s' 사진과 이름이 같은 사진이 다른 폴더에도 있어 표에서 구별되지 않습니다." % it["name"],
                "한 폴더씩 내보내 주십시오.", names=[other["name"], it["name"]])
        seen[key] = it


def _real(path, pathmod=os.path):
    return pathmod.normcase(pathmod.realpath(pathmod.abspath(path)))


def _inside(child, parent, pathmod=os.path):
    try:
        return pathmod.commonpath([child, parent]) == parent
    except ValueError:                      # Windows 에서 드라이브가 다를 때
        return False


def _first_new_folder(root, pathmod, exists):
    """out_root 를 만들 때(os.makedirs) 새로 생기는 폴더 가운데 맨 위의 것. out_root 가 이미 있으면 None."""
    made = None
    cur = root
    while not exists(cur):
        parent = pathmod.dirname(cur)
        if parent == cur:                   # 뿌리까지 없음(없는 드라이브 등). 폴더를 만들 때 따로 실패합니다
            return None
        made, cur = cur, parent
    return made


def source_out_relation(source_folder, out_root, pathmod=None, exists=None):
    """원본 사진 폴더와 결과 폴더(out_root)가 어떤 사이인지 봅니다(docs/DECISIONS.md P4-13).

    화면에서 사진을 열 때(plantimg.app.paths)와 내보낼 때(export_results)가 이 함수 하나로 판정합니다.

    돌려주는 값
        'same'               결과 폴더가 사진 폴더와 같음
        'out_under_source'   결과 폴더가 사진 폴더 바로 아래에 있음(예: 사진을 프로그램 폴더에 둠)
        'source_in_out'      사진 폴더가 결과 폴더 안에 있음(깊이와 상관없이)
        'out_made_in_source' 결과 폴더는 사진 폴더의 두 단계 이상 아래인데, 거기까지 가는 폴더가 아직 없어서 결과 폴더를
                             만들면 사진 폴더 바로 아래에 새 폴더가 생김
        None                 위의 어느 것도 아님. 결과 폴더가 사진 폴더의 두 단계 이상 아래이고 가는 길의 폴더가 이미
                             있으면(예: 사진은 바탕 화면, 프로그램은 바탕 화면\\plantimg) 사진 폴더 자체에는 아무것도
                             생기지 않으므로 None 입니다.

    비교 규칙: 절대 경로로 바꾸고 링크를 따라간 실제 경로를 그 운영체제 규칙으로 비교합니다(normcase. Windows 는
    대소문자를 가리지 않고 '/' 와 '\\' 를 같게 봄). 끝의 구분자는 상관없습니다.
    pathmod : 경로 규칙 모듈(None 이면 os.path). ntpath 를 주면 Linux 에서도 Windows 경로를 글자로만 비교해 볼 수
              있습니다(시험용. 파일 시스템을 보지 않음).
    exists  : 경로가 있는지 보는 함수. None 이고 pathmod 도 None 이면 os.path.exists 입니다. pathmod 만 주면
              'out_made_in_source' 는 보지 않습니다(그 경로가 이 컴퓨터의 것이 아닐 수 있으므로).
    경로를 읽지 못하면(OSError, ValueError) None 입니다.
    """
    pm = pathmod if pathmod is not None else os.path
    try:
        src = _real(source_folder, pm)
        root = _real(out_root, pm)
    except (OSError, ValueError):
        return None
    if root == src:
        return "same"
    if pm.dirname(root) == src:
        return "out_under_source"
    if _inside(src, root, pm):
        return "source_in_out"
    if exists is None and pathmod is None:
        exists = os.path.exists
    if exists is not None and _inside(root, src, pm):
        made = _first_new_folder(root, pm, exists)
        if made is not None and pm.dirname(made) == src:
            return "out_made_in_source"
    return None


# 내보내기를 막는 사이와 그 글. 'source_in_out'(사진이 결과 폴더 안)은 원본 폴더에 쓰는 일이 아니라 여기서 막지 않습니다.
# 화면은 그런 사진을 열 때 막습니다(plantimg.app.paths 의 'in_results').
OUT_IN_SOURCE_TEXT = {
    "same": "결과 폴더가 원본 사진 폴더와 같아 내보내지 않았습니다.",
    "out_under_source": "결과 폴더가 원본 사진 폴더 바로 아래라 내보내지 않았습니다.",
    "out_made_in_source": "결과 폴더를 만들면 원본 사진 폴더에 새 폴더가 생겨 내보내지 않았습니다.",
}
OUT_IN_SOURCE_ADVICE = "원본 폴더 밖의 결과 폴더를 골라 주십시오."


def _check_out_root(out_root, items):
    for it in items:
        relation = source_out_relation(os.path.dirname(it["path"]), out_root)
        if relation in OUT_IN_SOURCE_TEXT:
            raise ExportError("out_in_source", OUT_IN_SOURCE_TEXT[relation], OUT_IN_SOURCE_ADVICE,
                              names=[it["name"]])


# 연 뒤에 원본이 바뀐 사진의 글. 한 장이면 이름을 글에 넣고, 여러 장이면 names 에 모두 담아 한 번에 알립니다(R1-06).
SOURCE_CHANGED_TEXT = "'%s' 파일이 연 뒤에 바뀌었습니다."
SOURCE_CHANGED_MANY_TEXT = "연 뒤에 바뀐 사진이 있습니다."
SOURCE_CHANGED_ADVICE = "사진을 다시 열어 분석해 주십시오."


def _file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(_HASH_CHUNK)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _check_source(it):
    """원본을 다시 읽어 SHA-256 이 열 때와 같은지 봅니다. 돌려주는 값: 지금 파일 크기(바이트)."""
    try:
        digest = _file_sha256(it["path"])
        size = os.path.getsize(it["path"])
    except FileNotFoundError:
        raise ExportError("source_missing", "'%s' 파일을 찾지 못했습니다." % it["name"],
                          "사진이 옮겨졌거나 지워졌는지 확인해 주십시오.", names=[it["name"]]) from None
    except OSError as e:
        raise ExportError("source_unreadable", "'%s' 파일을 읽지 못했습니다." % it["name"],
                          "파일이 다른 프로그램에서 쓰이고 있는지 확인해 주십시오.", names=[it["name"]],
                          detail=str(e)) from e
    if digest != it["sha256"]:
        raise ExportError("source_changed", SOURCE_CHANGED_TEXT % it["name"], SOURCE_CHANGED_ADVICE,
                          names=[it["name"]])
    return size


# ---------------------------------------------------------------------------
# 표 만들기
# ---------------------------------------------------------------------------

def _color_row(it, label):
    """그 사진·물체의 색 값 자리(_color_value). 표지가 둘 다 거짓이면 None."""
    if it.get("ratios") is None and it.get("colors") is None:
        return None
    ratios, colors = it.get("ratios"), it.get("colors")
    out = {"ratio": _by_label(ratios, label) if ratios is not None else None,
           "color": _by_label(colors, label) if colors is not None else None}
    if it.get("category_hidden"):
        out["hidden"] = tuple(it["category_hidden"])
    return out


def _part_row(it, label):
    """그 사진·물체의 부분 영역 행(Phase 6 설계 5.8). 부분 영역 사진이 아니면 None."""
    parts = it.get("parts")
    if parts is None:
        return None
    return parts["rows"].get(label)


def _by_label(table, label):
    """{물체 번호: 값} 에서 번호의 값(번호가 글자인 dict 도 받음. JSON 을 거친 결과)."""
    v = table.get(label)
    return v if v is not None else table.get(str(label))


def _sheet1_rows(it, cols):
    user = set(it["user_excluded"])
    sg = it["sg"] or {}
    return [_row_values(cols, it["name"], r, sg.get(int(r["Label"])), _color_row(it, int(r["Label"])),
                        _part_row(it, int(r["Label"])))
            for r in it["result"]["rows"] if int(r["Label"]) not in user]


def _parts_mode(items):
    """부분 영역 열을 넣을지와 섞임(Phase 6 설계 5.4). {'kinds': (...), 'blank': [빈칸인 사진 이름]}.
    섞임은 kinds 가 하나라도 있고 사진마다의 표지(part_sig)가 둘 이상일 때입니다."""
    kinds = tuple(k for k in PART_KINDS if any(it.get("part_sig") == k for it in items))
    blank = []
    if kinds and len({it.get("part_sig") for it in items}) > 1:
        blank = [it["name"] for it in items if it.get("part_sig") is None]
    return {"kinds": kinds, "blank": blank, "mixed": bool(kinds) and len({it.get("part_sig") for it in items}) > 1}


def _color_mode(items):
    """색 열을 넣을지와 섞임(DESIGN_P5 4.1·4.5). 돌려주는 값 dict:
    'categories' : 색 범주 열의 범주 이름(합집합 순서, 배경 범주 뺌). 넣지 않으면 ()
    'color'      : 평균색 열을 넣을지
    'cat_blank'  : 색 범주 열 섞임이면 빈칸인 사진 이름 목록(아니면 [])
    'color_blank': 평균색 열 섞임이면 빈칸인 사진 이름 목록(아니면 [])"""
    cats = []
    for it in items:
        for n in it.get("cat_sig") or ():
            if n not in cats:
                cats.append(n)
    color = any(it.get("color_sig") for it in items)
    cat_blank = []
    if cats:
        sigs = {it.get("cat_sig") for it in items}
        if len(sigs) > 1:
            # 순서만 다르고 범주가 같으면 빈칸이 없습니다(재수정 V5N-02)
            cat_blank = [it["name"] for it in items if set(it.get("cat_sig") or ()) != set(cats)]
    color_blank = []
    if color and len({bool(it.get("color_sig")) for it in items}) > 1:
        color_blank = [it["name"] for it in items if not it.get("color_sig")]
    return {"categories": tuple(cats), "color": color, "cat_blank": cat_blank, "color_blank": color_blank}


def _category_per_image(sig, cats):
    """사진마다 '색 범주 열 값' 줄의 글(재수정 V5N-02): 모든 범주 '있음', 하나도 없으면 '없음(...)',
    일부만 있으면 그 사진의 범주(합집합 순서)를 적습니다."""
    have = [n for n in cats if n in set(sig or ())]
    if len(have) == len(cats):
        return PER_IMAGE_YES
    if not have:
        return CATEGORY_PER_IMAGE_NO
    return CATEGORY_PER_IMAGE_SOME % ", ".join(have)


def _recipes_mode(recipes):
    """레시피 섞임 목록(DESIGN_P5 3.5). recipes 가 둘 이상일 때만 목록, 아니면 None."""
    if recipes is None:
        return None
    if not isinstance(recipes, (list, tuple)) or any(not isinstance(r, dict) for r in recipes):
        raise ValueError("recipes 는 [{'id', 'name', 'count', 'recipe'}] 목록이어야 합니다.")
    return list(recipes) if len(recipes) > 1 else None


def _summary_row(it, cols, rows):
    out = [it["name"], len(rows)]
    for j, col in enumerate(cols):
        if not col["summary"]:
            continue
        mean, sd = _mean_sd([r[j] for r in rows])
        out.append(mean)
        out.append(sd)
    return out


def _versions(items, app_info):
    libs = {}
    for it in items:
        libs.update((it["result"].get("conditions") or {}).get("versions") or {})
    libs["plantimg"] = __version__
    libs["openpyxl"] = _openpyxl_version()
    try:
        from importlib.metadata import version as _dist_version
        libs["Flask"] = _dist_version("flask")
    except Exception:                        # Flask 가 없으면(일괄 처리) 적지 않습니다
        pass
    if isinstance(app_info, dict):
        for k, v in (app_info.get("libraries") or {}).items():
            libs[str(k)] = v
    return libs


def _openpyxl_version():
    import openpyxl
    return openpyxl.__version__


def _scale_rows(scale, unit, mm_per_px):
    rows = [("단위", unit)]
    if mm_per_px is None:
        rows.append(("축척(mm/px)", "없음"))
    else:
        rows.append(("축척(mm/px)", float(mm_per_px)))
    if scale:
        if scale.get("source"):
            rows.append(("축척 출처", str(scale["source"])))
        if scale.get("method"):
            rows.append(("축척 방법", str(scale["method"])))
        dpi = scale.get("dpi")
        if dpi is not None:
            if isinstance(dpi, (list, tuple)):
                rows.append(("dpi", " × ".join(repr(float(v)) for v in dpi)))
            else:
                rows.append(("dpi", float(dpi)))
        raw = scale.get("raw")
        if raw is not None:
            raw_text = " × ".join(repr(v) for v in raw) if isinstance(raw, (list, tuple)) else repr(raw)
            unit_text = scale.get("raw_unit")
            rows.append(("축척 파일 원값", raw_text + (" " + str(unit_text) if unit_text else "")))
        points = scale.get("points")
        if points:
            rows.append(("축척 두 점(px)", "; ".join(", ".join(repr(float(c)) for c in p) for p in points)))
        if scale.get("real_length_mm") is not None:
            rows.append(("축척 두 점 사이 실제 길이(mm)", float(scale["real_length_mm"])))
        # 용지 축척(Phase 9 갈래 S): 용지 크기와 mm/px 를 셀 때 쓴 사진 크기, 그 축척의 주의. 다른 축척에는 없는 줄입니다
        paper = scale.get("paper_mm")
        if paper:
            rows.append(("축척 용지 크기(가로×세로 mm)", " × ".join("%g" % float(v) for v in paper)))
        size = scale.get("size_px")
        if size:
            rows.append(("축척 사진 크기(가로×세로 px)", " × ".join("%d" % int(v) for v in size)))
        # 축척의 주의: 용지 축척(Phase 9 갈래 S)과 카메라 EXIF dpi 를 쓴 축척(Phase 9b F1)에만 있습니다
        notes = scale.get("warnings")
        if isinstance(notes, list) and notes:
            rows.append(("축척 주의", " ".join(str(n.get("message", "")) for n in notes if isinstance(n, dict))))
    return rows


# 분석 조건 시트에 쓰는 이름(json 에는 엔진 값을 그대로 둡니다)
_THRESHOLD_NAMES = {"otsu": "Otsu", "triangle": "Triangle", "manual": "수동 값"}
_BACKGROUND_SOURCES = {"border": "가장자리 띠에서 추정", "given": "지정한 색"}
_THIN_KERNEL_NAMES = {"disk": "원형", "rect": "정사각형"}
_NO_RECORD = "기록 없음"
# 까락·지경 제거로 사라지는 폭: 폭이 이 값(2N + 1 px, 축척이 있으면 mm 로도)에 못 미치는 부분이 사라집니다.
THIN_WIDTH_PX_ROW = "까락·지경 제거로 사라지는 폭(px, 이 값 미만)"
THIN_WIDTH_MM_ROW = "까락·지경 제거로 사라지는 폭(mm, 이 값 미만)"
SG_COLUMNS_ROW = "SG 열(SmartGrain 논문 정의)"
SG_COLUMNS_YES = "넣음(표 맨 끝 여섯 열: 길이_SG, 폭_SG, 장폭비_SG, 면적_SG, 둘레_SG, 원형도_SG)"
SG_COLUMNS_NO = "넣지 않음(SG 값은 종자 레시피에서만 잽니다)"
# 시트 3 공통 줄: 기본 정의가 'SG' 일 때만 둡니다(그때만 QA 그림에 계측 선을 그림. SG 4단계)
QA_LINES_ROW = "QA 그림의 길이 선·폭 선"
QA_LINES_NOTE = ("기본 정의가 SG 라서 QA 그림에 물체마다 SG 길이 선(윤곽 위 가장 먼 두 점)과 폭 선(길이 선에 수직인 "
                 "가장 긴 단면)을 흰 선 + 양쪽 검은 선으로 그렸습니다(윤곽보다 가는 선). 사용자가 뺀 물체와 SG 값을 "
                 "잴 수 없는 물체에는 선이 없습니다.")
# SG 값이 없는 사진이 섞였을 때만 QA_LINES_NOTE 뒤에 붙입니다(V-NUM-02)
QA_LINES_MIXED_NOTE = "SG 값이 없는 사진의 QA 그림에는 선이 없습니다."


def _thin_rows(obj, counts):
    """까락·지경 제거(SG 2단계 설정, 추천 5)의 분석 조건 줄: [(항목, 값)]. 세기 0 이면 '끔'.

    결과에 기록이 없으면(이 설정이 생기기 전의 결과) '기록 없음' 으로 적습니다."""
    if "thin_iterations" not in obj:
        return [("까락·지경 제거", _NO_RECORD)]
    n = int(obj["thin_iterations"])
    kernel = obj.get("thin_kernel")
    rows = [
        ("까락·지경 제거", "세기 %d" % n if n else "끔"),
        ("까락·지경 제거 요소 모양", _THIN_KERNEL_NAMES.get(kernel, str(kernel))),
    ]
    if n:
        width_px = obj.get("thin_removed_width_px")
        width_mm = obj.get("thin_removed_width_mm")
        rows.append((THIN_WIDTH_PX_ROW, int(width_px) if width_px is not None else _NO_RECORD))
        rows.append((THIN_WIDTH_MM_ROW, float(width_mm) if width_mm is not None else "축척 없음"))
    else:
        rows.append((THIN_WIDTH_PX_ROW, "끔"))
        rows.append((THIN_WIDTH_MM_ROW, "끔"))
    rows.append(("까락·지경 제거로 지운 픽셀 수", int(counts.get("thin_removed_px", 0))))
    rows.append(("까락·지경 제거로 통째로 사라진 조각 수", int(counts.get("thin_removed_pieces", 0))))
    return rows


def _xlsx_length(text):
    """엑셀이 세는 글자 수(UTF-16 단위. 한글은 한 자, BMP 밖의 글자는 두 자)."""
    return len(text.encode("utf-16-le")) // 2


def _no_sg_images_text(no_sg):
    """'SG 열 빈칸인 사진' 줄의 값: 사진 이름을 ', ' 로 이은 글. 엑셀 한 칸(XLSX_CELL_MAX)에 들어가지 않으면 이름 대신
    장수와 이름이 있는 곳을 적습니다(openpyxl 이 알리지 않고 잘라 쓰지 않게. 검증 V2-01). 이름은 사진마다의
    'SG 열 값' 줄과 분석조건.json 의 sg_mixed.images 에 온전히 있습니다."""
    text = ", ".join(no_sg)
    if _xlsx_length(text) <= XLSX_CELL_MAX:
        return text
    return SG_MIXED_IMAGES_LONG % len(no_sg)


def _names_text(names, long_text):
    """사진 이름을 ', ' 로 이은 글. 엑셀 한 칸에 들어가지 않으면 long_text % 장수(_no_sg_images_text 와 같은 꼴)."""
    text = ", ".join(names)
    return text if _xlsx_length(text) <= XLSX_CELL_MAX else long_text % len(names)


def _definition_text(definition, recipes):
    """공통 줄 '기본 정의(열 순서)' 값. 섞인 레시피의 기본 정의가 서로 다르면 덧붙임 글(DESIGN_P5 4.7)."""
    if recipes and definition != SG_DEFINITION:
        defs = {(r.get("recipe") or {}).get("definition") for r in recipes}
        if len(defs) > 1:
            return definition + DEFINITION_MIXED_NOTE
    return definition


def _sample_lines(samples):
    """사진마다 '표본색: <범주>' 줄(범주 순서, 배경 포함). 점마다 'R, G, B = r, g, b ('사진' x, y)' 를 '; ' 로 이음.
    Phase 11(P11-H): 점에 'origin' 이 있으면 뒤에 ' · 자동 제안'·' · 사용자' 를 붙이고, 자동 제안 점이 있으면 마지막에
    '표본 자동 찍기' 줄(규칙·시작색·임계값·배경 색 수, 첫 자동 제안 점의 기록)을 더합니다. origin 이 없으면 예전과 같습니다."""
    out = []
    rule = None
    for c in samples or []:
        pts = []
        for p in c.get("points") or []:
            text = SAMPLE_POINT_TEXT % (int(p["rgb"][0]), int(p["rgb"][1]), int(p["rgb"][2]),
                                        str(p.get("image", "")), int(p["x"]), int(p["y"]))
            if p.get("origin"):
                text += SAMPLE_ORIGIN_TEXT % p["origin"]
            if rule is None and p.get("rule") is not None:
                rule = p
            pts.append(text)
        out.append((SAMPLE_ROW % c["name"], "; ".join(pts) if pts else "없음"))
    if rule is not None:
        start = ", ".join(str(int(v)) for v in rule.get("start_color") or [])
        out.append((SUGGEST_RULE_ROW, SUGGEST_RULE_TEXT % (rule["rule"], start, float(rule.get("threshold") or 0.0),
                                                           int(rule.get("n_backgrounds") or 0))))
    return out


def _condition_rows(items, unit, recipe_name, definition, exported_at, libs, qa_names, n_rows, sg=False, no_sg=(),
                    cmode=None, recipes=None, pmode=None):
    """시트 3(분석 조건): (영상 이름, 항목, 값) 목록. 주의·경고 글은 넣지 않습니다(V-07).
    no_sg: SG 열이 있는 표에서 SG 값이 없는 사진의 이름(_no_sg_names). 있을 때만 그 뜻과 이름을 두 줄로 적고, 사진마다
    'SG 열 값' 줄(있음·없음)을 더합니다(섞인 내보내기. 섞이지 않은 내보내기의 시트 3 은 예전과 같음).
    cmode: _color_mode 의 값(색 열), recipes: 섞인 레시피 목록(_recipes_mode). 둘 다 None 이면 예전과 같은 줄입니다.
    ★ 줄의 차례는 DESIGN_P5 4.5 의 고정 목록입니다."""
    common = COMMON_IMAGE_NAME
    cats = tuple(cmode["categories"]) if cmode else ()
    color = bool(cmode and cmode["color"])
    cat_blank = list(cmode["cat_blank"]) if cmode else []
    color_blank = list(cmode["color_blank"]) if cmode else []
    kinds = tuple(pmode["kinds"]) if pmode else ()
    part_blank = list(pmode["blank"]) if pmode else []
    order_note = COLUMN_ORDER_NOTE if sg else COLUMN_ORDER_NOTE_NO_SG
    if cats or color:
        order_note = order_note + " " + _color_order_note(cats, color)
    if kinds:
        order_note = order_note + " " + PART_COLUMN_ORDER_NOTE
    rows = [
        (common, "프로그램", "식물 영상 분석기(plantimg) %s" % __version__),
        (common, "파이썬", platform.python_version()),
        (common, "운영체제", platform.platform()),
        (common, "라이브러리", ", ".join("%s %s" % (k, v) for k, v in libs.items())),
        (common, "레시피", recipe_name),
    ]
    if recipes:
        rows.append((common, RECIPES_COUNT_ROW, ", ".join("%s %d장" % (r["name"], int(r["count"])) for r in recipes)))
    rows += [
        (common, "기본 정의(열 순서)", _definition_text(definition, recipes)),
        (common, "열 순서", order_note),
        (common, SG_COLUMNS_ROW, SG_COLUMNS_YES if sg else SG_COLUMNS_NO),
    ]
    if no_sg:
        rows.append((common, SG_MIXED_ROW, SG_MIXED_NOTE))
        rows.append((common, SG_MIXED_IMAGES_ROW, _no_sg_images_text(no_sg)))
    if definition == SG_DEFINITION:
        rows.append((common, QA_LINES_ROW, QA_LINES_NOTE + (" " + QA_LINES_MIXED_NOTE if no_sg else "")))
    if cats:
        rows.append((common, CATEGORY_COLUMNS_ROW, CATEGORY_COLUMNS_VALUE % ", ".join(cats)))
        rows.append((common, CATEGORY_DENOMINATOR_ROW, CATEGORY_DENOMINATOR_NOTE))
        if cat_blank:
            rows.append((common, CATEGORY_MIXED_ROW, CATEGORY_MIXED_NOTE))
            rows.append((common, CATEGORY_MIXED_IMAGES_ROW, _names_text(cat_blank, CATEGORY_MIXED_IMAGES_LONG)))
    if color:
        rows.append((common, COLOR_NOTE_ROW, COLOR_NOTE))
        rows.append((common, COLOR_PIXELS_ROW, COLOR_PIXELS_NOTE))
        if color_blank:
            rows.append((common, COLOR_MIXED_ROW, COLOR_MIXED_NOTE))
            rows.append((common, COLOR_MIXED_IMAGES_ROW, _names_text(color_blank, COLOR_MIXED_IMAGES_LONG)))
    if kinds:                                    # Phase 6 설계 5.5 의 '전체 줄'
        rows.append((common, PART_COLUMNS_ROW, "; ".join(PART_COLUMNS_VALUE[k] for k in kinds)))
        if "embryo" in kinds:
            rows.extend((common, k, v) for k, v in PART_EMBRYO_ROWS)
            if any((it.get("parts") or {}).get("source") == "draw" for it in items):
                rows.append((common,) + PART_DRAWN_ROW)
        if "lumen" in kinds:
            rows.append((common,) + PART_LUMEN_ROW)
        if part_blank:
            rows.append((common, PART_MIXED_ROW, PART_MIXED_NOTE))
            rows.append((common, PART_MIXED_IMAGES_ROW, _names_text(part_blank, PART_MIXED_IMAGES_LONG)))
    rows += [
        (common, "내보낸 시각", exported_at),
        (common, "사진 수", len(items)),
        (common, "개체별 값 행 수", n_rows),
        (common, "뺀 물체", EXCLUDED_NOTE),
        (common, "요약 계산", SUMMARY_NOTE),
    ]
    if sg:
        rows.append((common, SG_SUMMARY_ROW, SG_SUMMARY_NOTE))
    if kinds:
        rows.append((common, PART_SUMMARY_ROW, PART_SUMMARY_NOTE))
    rows += [
        (common, "엑셀 자릿수", XLSX_DIGITS_NOTE),
    ]
    for d in column_definitions(unit, definition, sg, cats, color, kinds):
        rows.append((common, "열 정의: %s" % d["name"], d["formula"]))
    for it, qa_name in zip(items, qa_names):
        res = it["result"]
        cond = res.get("conditions") or {}
        obj = cond.get("objects") or {}
        seg = cond.get("segmentation") or {}
        auto = res.get("auto_info") or {}
        counts = res.get("counts") or {}
        image = cond.get("image") or {}
        name = it["name"]
        lines = [
            ("폴더", it["folder"]),
            ("파일 크기(바이트)", it["size_now"]),
            ("SHA-256", it["sha256"]),
        ]
        if image:
            lines.append(("영상 크기(가로×세로 px)", "%d×%d" % (int(image.get("width", 0)), int(image.get("height", 0)))))
        lines.append(("분석 시각", it["analyzed_at"] or "기록 없음"))
        lines.append(("읽기 변환", "; ".join(it["read_notes"]) if it["read_notes"] else "없음"))
        lines.extend(_scale_rows(it["scale"], res["unit"], _result_scale(res)))
        lines.append(("분리 방식", seg.get("method", "")))
        if auto:
            method = auto.get("method")
            lines.append(("임계값 방법", _THRESHOLD_NAMES.get(method, str(method))))
            thr = auto.get("threshold")
            lines.append(("임계값(배경과의 색 차이 ΔE*ab)", float(thr) if thr is not None else "없음"))
            if auto.get("background_rgb") is not None:
                source = auto.get("background_source")
                lines.append(("배경색 R, G, B(%s)" % _BACKGROUND_SOURCES.get(source, str(source)),
                              ", ".join(repr(v) for v in _json_value(auto["background_rgb"]))))
        lines.append(("엔진 레시피", str(obj.get("recipe", ""))))
        if recipes:                                     # 레시피가 섞였을 때만(DESIGN_P5 4.5)
            lines.append((RECIPE_PER_IMAGE_ROW, str(it.get("recipe_name") or "")))
        if no_sg:                                       # 섞인 내보내기에서만(검증 V2-01)
            lines.append((SG_PER_IMAGE_ROW, SG_PER_IMAGE_YES if it["sg"] is not None else SG_PER_IMAGE_NO))
        if cat_blank:
            lines.append((CATEGORY_PER_IMAGE_ROW, _category_per_image(it.get("cat_sig"), cats)))
        if color_blank:
            lines.append((COLOR_PER_IMAGE_ROW, PER_IMAGE_YES if it.get("color_sig") else COLOR_PER_IMAGE_NO))
        if it.get("samples") is not None:               # 표본색 레시피 사진
            lines.append((SAMPLE_DISTANCE_ROW, str(seg.get("color_distance", ""))))
            lines.append((SAMPLE_DIAMETER_ROW, SAMPLE_DIAMETER_NOTE))
            lines.extend(_sample_lines(it["samples"]))
        lines.extend(_thin_rows(obj, counts))           # 까락·지경 제거는 다른 후처리보다 먼저 합니다(SG 2단계)
        lines.append(("붙은 물체 분리", _on_off(obj.get("split"))))
        lines.append(("구멍 메우기", _on_off(obj.get("fill"))))
        lines.append(("가장자리 물체 제외", _on_off(obj.get("exclude_edges"))))
        used = obj.get("min_area_used") or {}
        if used:
            lines.append(("최소 면적", used.get("value") if used.get("value") is not None else "끔"))
            lines.append(("최소 면적 단위", str(used.get("unit"))))
            lines.append(("최소 면적(이 사진의 px)", used.get("px_equivalent")))
            lines.append(("최소 면적 출처", str(used.get("source"))))
        origin = it.get("min_area_origin")
        if origin:                                      # Phase 11 P11-H: [제안 값으로 다시 분석]으로 정한 사진만
            lines.append((MIN_AREA_ORIGIN_ROW, MIN_AREA_ORIGIN_TEXT % (
                origin.get("min_area_origin"), origin.get("image", ""), int(origin.get("reference_rank", 0)),
                int(origin.get("reference_area_px", 0)))))
        sug = it.get("sample_suggestion")
        if sug:                                         # Phase 11 P11-G: 사진마다 표본 자동 찍기를 켠 모두 분석의 사진만
            lines.append((SAMPLE_SUGGESTION_ROW, SAMPLE_SUGGESTION_OK if sug.get("ok") else SAMPLE_SUGGESTION_FAILED
                          % (sug.get("template_image", ""), sug.get("reason", ""))))
        lines.append(("구멍 규칙", str(obj.get("hole_rule", ""))))
        lines.append(("구멍 안 물체를 바깥 물체에 넣은 수", int(counts.get("absorbed_objects", 0))))
        lines.append(("테두리 물체의 구멍 안에서 풀려 따로 센 물체 수", int(counts.get("released_kept", 0))))
        lines.append(("분석에서 잰 물체 수", len(res["rows"])))
        lines.append(("개체별 값 행 수", len(it["rows1"])))
        lines.append(("내가 뺀 물체 수", len(it["user_excluded"])))
        lines.append(("내가 뺀 물체 번호", _number_list(it["user_excluded"])))
        auto_ex = res.get("excluded") or []
        lines.append(("프로그램이 뺀 물체 수", len(auto_ex)))
        lines.append(("프로그램이 뺀 물체: 테두리", sum(1 for e in auto_ex if e.get("reason") == "edge")))
        lines.append(("프로그램이 뺀 물체: 작음", sum(1 for e in auto_ex if e.get("reason") == "small")))
        lines.append(("잡티로 지운 조각 수", int(counts.get("specks_removed", 0))))
        lines.append(("QA 그림", "%s/%s" % (QA_DIR, qa_name)))
        if kinds:
            lines.extend(_part_image_lines(it, bool(pmode and pmode.get("mixed"))))
        rows.extend((name, k, v) for k, v in lines)
    return rows


def _region_file_rel(it):
    """결과 폴더 안 영역 파일의 상대 경로(직접 그림이고 영역이 있을 때만) 또는 None."""
    parts = it.get("parts") or {}
    record = parts.get("region_record")
    if record is None:
        return None
    image = record["image"]
    return "%s/%s_%s.json" % (REGIONS_DIR, image["name"], str(image["sha256"])[:12])


def _part_image_lines(it, mixed):
    """시트 3 의 사진별 부분 영역 줄(설계 5.5): 그 사진의 'QA 그림' 줄 바로 다음."""
    parts = it.get("parts")
    lines = []
    if mixed:
        lines.append((PART_PER_IMAGE_ROW, PER_IMAGE_YES if parts is not None else PART_PER_IMAGE_NO))
    if parts is None:
        return lines
    if parts["kind"] == "embryo":
        if parts.get("source") == "draw":
            regions = parts.get("regions") or []
            lines.append((PART_SOURCE_ROW, PART_SOURCE_DRAW % len(regions)))
            gone = set(it["user_excluded"])
            missing = [k for k in (parts.get("warnings_summary") or {}).get("objects_without_region") or []
                       if k not in gone]
            if missing:
                lines.append((PART_NO_REGION_ROW, PART_NO_REGION_VALUE % (len(missing), _number_list(missing))))
            rel = _region_file_rel(it)
            if rel is not None:
                lines.append((PART_REGION_FILE_ROW, rel))
        else:
            lines.append((PART_SOURCE_ROW, PART_SOURCE_COLOR % (parts.get("category") or "")))
    messages = [w.get("message") for w in parts.get("warnings") or [] if isinstance(w, dict) and w.get("message")]
    if messages:
        lines.append((PART_WARNINGS_ROW, " / ".join(messages)))
    return lines


# ---------------------------------------------------------------------------
# 파일 쓰기
# ---------------------------------------------------------------------------

def _cell(ws, value, bold=False):
    c = WriteOnlyCell(ws, value=value)
    if isinstance(value, str):
        c.data_type = "s"                    # '=' 로 시작하는 파일 이름을 수식으로 읽지 않게
    if bold:
        c.font = Font(bold=True)
    return c


def _write_xlsx(path, sheets, formatted):
    """sheets: [(시트 이름, 머리글 목록, 행 목록)]. formatted 이면 머리글 굵게·첫 행 고정·자동 필터."""
    wb = Workbook(write_only=True)
    for title, header, rows in sheets:
        ws = wb.create_sheet(title)
        if formatted:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = "A1:%s%d" % (get_column_letter(len(header)), len(rows) + 1)
        ws.append([_cell(ws, h, bold=formatted) for h in header])
        for row in rows:
            ws.append([_cell(ws, v) for v in row])
    wb.save(path)


def _write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\r\n")
        w.writerow(header)
        for row in rows:
            w.writerow([_csv_text(v) for v in row])


def write_failure_csv(path, rows):
    """실패_목록.csv 를 씁니다(DESIGN_P7 4.8). 개체별_결과.csv 와 같은 쓰기 설정(utf-8-sig, CRLF)입니다.

    rows: [{'name', 'folder', 'code', 'reason', 'advice'}](사진 목록 순서). 비었으면 머리글만 씁니다.
    명령줄 일괄 처리(plantimg.batch)가 모두 실패한 때 이 함수를 바로 부르고, 내보내기(export_results(batch=…))도 씁니다."""
    _write_csv(path, list(FAILURE_CSV_HEADER),
               [[r.get("name", ""), r.get("folder", ""), r.get("code", ""), r.get("reason", ""), r.get("advice", "")]
                for r in rows])


def _batch_condition_rows(batch):
    """시트 3 '(공통)' 줄 끝에 더하는 두 줄(DESIGN_P7 4.8)."""
    mode = batch.get("mode")
    return [(COMMON_IMAGE_NAME, BATCH_ROW, BATCH_MODE_TEXT.get(mode, str(mode))),
            (COMMON_IMAGE_NAME, BATCH_FAILED_ROW, len(batch.get("failed") or []))]


def _banner_lines(result):
    """QA 그림 아래 여백에 쓸 주의 줄: 경고의 'banner' 를 나온 순서대로, 같은 글은 한 번(빈 글은 건너뜀).
    tools/phase3_qa.py 의 banner_lines 와 같은 규칙입니다."""
    out = []
    for w in result.get("warnings") or ():
        text = w.get("banner") if isinstance(w, dict) else None
        if not isinstance(text, str):
            continue
        text = text.strip()
        if text and text not in out:
            out.append(text)
    return out or None


# 용지 축척의 '주의'(Phase 9 갈래 S 의 paper_dpi·paper_ratio)를 QA 그림 주의 줄에 적는 짧은 글(재수정 V1-03,
# CLAUDE.md '주의·경고는 화면과 QA 그림에'). 화면의 두 주의는 글(두 값)과 할 일을 접지 않고 보이려고 짧은 글(banner)을
# 두지 않았습니다(DECISIONS S7). 그래서 QA 그림에만 쓰는 짧은 글을 여기 둡니다(40자 이하, cp949, 느낌표 없음).
# 축척 기록(it['scale']['warnings'], 분석 조건의 '축척 주의')의 code 로 찾고, 모르는 code 는 건너뜁니다.
SCALE_QA_BANNERS = {
    "paper_dpi": "용지 가정 축척이 파일 dpi와 1 % 넘게 다릅니다",
    "paper_ratio": "사진의 비가 용지와 달라 용지 축척이 맞지 않을 수 있습니다",
}
# 카메라 사진의 EXIF dpi 를 축척으로 쓴 '주의'(Phase 9b F1, plantimg.app.session.camera_warnings)의 QA 그림 주의 줄 글.
# 화면 주의의 짧은 글(EXIF_CAMERA_USED_BANNER)과 같습니다(40자 이하, cp949, 느낌표 없음). SCALE_QA_BANNERS 와 따로 둡니다
# (그 dict 의 키는 용지 주의 둘이고 기존 시험이 그 목록을 고정합니다).
EXIF_QA_BANNERS = {
    "exif_dpi_camera": "카메라가 적은 dpi를 축척으로 썼습니다",
}
# 모두 분석의 '사진마다 표본 자동 찍기'(Phase 11 P11-G)에서 이 사진의 점을 찍지 못해 틀 사진의 표본으로 분석했을 때의 QA 그림
# 주의 줄(재수정 1차, 독립 검증 V11UI-04: 화면에만 있고 QA 그림에 없었음). 화면 주의의 짧은 글(plantimg.app.session.
# SUGGEST_BATCH_FAILED_BANNER)과 같은 글입니다(40자 이하, cp949, 느낌표 없음). 기록(it['sample_suggestion'])의 'ok' 가 거짓일
# 때만 씁니다. 결과표·분석조건.json 의 warnings 에는 넣지 않습니다(분석조건.json 에는 sample_suggestion 으로 남음).
SUGGEST_FAILED_QA_BANNER = "표본 자동 찍기 실패: 틀 사진의 표본으로 분석했습니다"
# [표본 자동 찍기]가 점 없이 둔 낟알다운 물체 무리가 있을 때(재수정 3.2, 독립 재확인 R113-N6)의 QA 그림 주의 줄. 표본 점이
# 모두 이 사진에서 자동으로 찍은 점이고 그 기록에 'lost' 가 있을 때만 씁니다(화면 주의 suggest_lost 의 짧은 글과 같음).
SUGGEST_LOST_QA_BANNER = "자동 찍기가 낟알 점을 찍지 않은 물체 무리가 있습니다"


def suggest_lost_groups(samples, image_name):
    """표본(사진 설정의 samples 꼴) 점이 모두 image_name 사진에서 자동으로 찍은 점이면 그 기록의 'lost'(점 없이 빠지는
    낟알다운 무리 [{'n', 'color', 'length_px'}]) 를, 아니면 [] 를 돌려줍니다(재수정 3.2, R113-N6). 손으로 점을 더하거나
    다른 사진의 점이면 사용자가 이미 고른 표본이라 알리지 않습니다."""
    from .segment import SAMPLE_ORIGIN_SUGGESTED

    points = [p for c in samples or () for p in c.get("points") or ()]
    if not points or not all(p.get("origin") == SAMPLE_ORIGIN_SUGGESTED and p.get("image") == image_name
                             for p in points):
        return []
    for p in points:
        if p.get("lost"):
            return [dict(g) for g in p["lost"]]
    return []


def _scale_banner_lines(scale):
    """축척 기록의 주의(용지 축척과 카메라 EXIF dpi 를 쓴 축척만 'warnings' 가 있음)를 QA 그림 주의 줄의 짧은 글로
    (나온 순서, 같은 글 한 번)."""
    out = []
    notes = scale.get("warnings") if isinstance(scale, dict) else None
    for w in notes if isinstance(notes, list) else ():
        code = w.get("code") if isinstance(w, dict) else None
        text = SCALE_QA_BANNERS.get(code) or EXIF_QA_BANNERS.get(code)
        if text and text not in out:
            out.append(text)
    return out


MIDTONE_CODE = "background_midtone_category"


def _result_for_qa(it):
    """QA 그림 주의 줄에 쓸 결과 dict. 뺄 물체 후보 알림 둘(pipeline.OBJECT_MARK_CODES, Phase 10)의 banner 만 사용자가
    빼지 않은 물체로 다시 셉니다(Phase 10 재수정, 독립 검증 V1-V1-03: 표시가 붙은 물체를 모두 빼고 내보내도 '(번호 옆 △)'
    줄이 남았음). 남은 물체에 그 표시가 없으면 그 줄을 쓰지 않습니다. 배경 두 색 사이의 중간색 알림(background_midtone_
    category)도 근거 물체(details 'evidence_labels') 가운데 사용자가 빼지 않은 것으로 다시 세고, 모두 뺐으면 그 줄을 쓰지
    않습니다(Phase 11 재수정 2차, 독립 재확인 R11-1-N2: 화면 알림은 다시 세는데 QA 그림은 분석 때 수였음. 화면 규칙
    plantimg.app.session.screen_midtone_warning 과 같은 수). 뺀 물체가 없으면 결과 그대로입니다(분석 때의 banner 와 같은
    함수라 글도 같음). 결과 dict·분석조건.json 의 알림은 바꾸지 않습니다(분석 기록). 분리 의심 등 다른 주의는 예전대로
    분석 때의 줄입니다."""
    result = it["result"]
    gone = set(it.get("user_excluded") or ())
    recount = set(OBJECT_MARK_CODES) | {MIDTONE_CODE}
    if not gone or not any(isinstance(w, dict) and w.get("code") in recount for w in result.get("warnings") or ()):
        return result
    remaining = [o for o in result["objects"] if int(o["label"]) not in gone]
    warnings_out = []
    for w in result.get("warnings") or ():
        if isinstance(w, dict) and w.get("code") in OBJECT_MARK_CODES:
            banner = object_mark_banner(w["code"], remaining)
            if banner is None:
                continue
            w = dict(w, banner=banner)
        elif isinstance(w, dict) and w.get("code") == MIDTONE_CODE:
            evidence = (w.get("details") or {}).get("evidence_labels")
            if isinstance(evidence, list) and evidence and any(int(k) in gone for k in evidence):
                banner = midtone_banner(sum(1 for k in evidence if int(k) not in gone))
                if banner is None:
                    continue
                w = dict(w, banner=banner)
        warnings_out.append(w)
    return dict(result, warnings=warnings_out)


def _qa_banner(it):
    """QA 그림의 주의 줄(Phase 6 설계 5.10): 결과 경고 banner 다음에 그 사진 parts.warnings 의 banner 를 같은 규칙
    (빈 글 건너뜀, 같은 글 한 번)으로 잇습니다. 부분 영역 사진이 아니면 _banner_lines(result) 그대로입니다.
    용지 축척의 주의(재수정 V1-03)는 맨 앞에 둡니다(축척에 관한 주의를 먼저 적는 결과 경고의 규칙과 같음). 그 주의가
    없는 사진은 예전과 같은 줄입니다. 뺄 물체 후보 알림 둘은 사용자가 빼지 않은 물체로 다시 셉니다(_result_for_qa).
    모두 분석에서 표본 자동 찍기에 실패한 사진(it['sample_suggestion'] 의 'ok' 거짓)은 결과 경고 줄 뒤에
    SUGGEST_FAILED_QA_BANNER 한 줄을 더합니다(Phase 11 재수정 1차)."""
    lines = _banner_lines(_result_for_qa(it))
    scale_lines = _scale_banner_lines(it.get("scale"))
    sug = it.get("sample_suggestion")
    suggest_lines = [SUGGEST_FAILED_QA_BANNER] if isinstance(sug, dict) and sug.get("ok") is False else []
    if suggest_lost_groups(it.get("samples"), it.get("name")):
        suggest_lines.append(SUGGEST_LOST_QA_BANNER)
    parts = it.get("parts")
    if parts is None and not scale_lines and not suggest_lines:
        return lines
    out = list(scale_lines)
    for text in list(lines or ()) + suggest_lines:
        if text not in out:
            out.append(text)
    for w in (parts or {}).get("warnings") or ():
        text = w.get("banner") if isinstance(w, dict) else None
        if isinstance(text, str) and text.strip() and text.strip() not in out:
            out.append(text.strip())
    return out or None


def _measure_lines(it, definition, gone):
    """QA 그림에 그릴 계측 선(SG 4단계, 사용자 결정 2026-12-10 추천 7). 기본 정의가 'SG' 이고 SG 값이 있는 결과(종자
    레시피)이면 {물체 번호: [길이 선, 폭 선]} 이고, 아니면 None(선을 그리지 않음. 예전과 같은 그림)입니다.

    선은 sg_rows 의 'SG_draw'('L', 'W') 그대로입니다(OpenCV 방식 픽셀 좌표, 정수 = 픽셀 중심). 다시 재지 않습니다.
    사용자가 뺀 물체(gone)와 잴 수 없어 'SG_draw' 가 None 인 물체는 선이 없습니다.
    """
    if definition != SG_DEFINITION or it.get("sg") is None:
        return None
    lines = {}
    for k, row in it["sg"].items():
        draw = row.get("SG_draw")
        if k in gone or not isinstance(draw, dict):
            continue
        lines[int(k)] = [draw["L"], draw["W"]]
    return lines


def _qa_image(it, rgb, labels=None, in_place=False):
    """QA 그림 배열. 사용자가 뺀 물체는 그리지 않고 점선 상자 + 'N 뺌' 알약으로 그립니다.

    it['definition'](export_results 가 넣는 기본 정의)이 'SG'(SG_DEFINITION)이고 SG 값이 있는 결과이면 물체마다 SG
    길이 선과 폭 선을 그립니다(_measure_lines). 그 밖의 정의이거나 그 키가 없으면 draw_qa 를 예전과 같은 인자로 불러
    계측 선이 없는 예전 그림과 픽셀까지 같습니다.

    labels 를 주지 않으면 _labels_of(it) 로 얻습니다.
    in_place 가 거짓이면 라벨 사본에서 뺀 물체를 지웁니다(받은 배열을 건드리지 않음).
    in_place 가 참이면 받은 배열에서 뺀 물체의 자리만 잠깐 0 으로 두고 그린 뒤 되돌립니다. 라벨 전체를 한 벌 더
    두지 않으므로 큰 사진에서 최대 메모리가 라벨 한 장(int32)만큼 줄어듭니다(검증 P-05). 그리는 동안 다른 곳에서
    같은 배열을 읽지 않을 때만 씁니다(labels_loader 로 이 사진만을 위해 방금 푼 라벨). 쓸 수 없는 배열이면 사본을 씁니다.
    """
    result = it["result"]
    if labels is None:
        labels = _labels_of(it)
    category_args = {}
    if it.get("category_samples") is not None and result.get("ratios") is not None:
        # 표본색 레시피 사진(DESIGN_P5 4.6): 범주 지도를 원본에서 다시 세고, 분석 때와 같은지 확인한 뒤 그립니다.
        # 사용자 제외로 라벨을 지우기 전에 확인합니다. 다르면 값을 고쳐 쓰지 않고 내보내기를 멈춥니다.
        # Phase 11(결정 P11-C): 분석 때 범주 비율을 세지 않은 사진(with_color 거짓 표본색 레시피, 예: '종자 형태(표본색)')은
        # 견줄 값이 없으므로 범주를 칠하지 않습니다(그림은 '종자 형태'처럼 윤곽만). 예전에는 다시 센 범주를 빈 비율과
        # 견주어 늘 'category_mismatch' 로 멈췄습니다.
        category_args = _category_qa_args(it, rgb, labels)
    user = it["user_excluded"]
    lab = labels
    extra = []
    erased = []                                  # [(라벨 조각(보기), 그 물체 자리(bool), 번호)] 되돌릴 것
    if user:
        in_place = bool(in_place) and isinstance(labels, np.ndarray) and labels.flags.writeable
        if not in_place:
            lab = labels.copy()
        slices = ndimage.find_objects(labels, max_label=max(user))
        for k in user:
            sl = slices[k - 1]
            if sl is None:
                continue
            sy, sx = sl
            sub = lab[sy, sx]
            where = sub == k
            if in_place:
                erased.append((sub, where, k))
            sub[where] = 0
            extra.append({"bbox": [int(sx.start), int(sy.start), int(sx.stop - sx.start), int(sy.stop - sy.start)],
                          "tag": USER_EXCLUDED_TAG % k})
    gone = set(user)
    flags = [o for o in result["objects"] if int(o["label"]) not in gone]
    excluded = list(result["excluded"]) + extra
    try:
        extra_args = {}                          # 계측 선이 없으면 draw_qa 를 예전과 같은 인자로 부릅니다
        lines = _measure_lines(it, it.get("definition"), gone)
        if lines is not None:
            extra_args["measure_lines"] = lines
        extra_args.update(category_args)
        part_masks = _part_qa_masks(it, labels, category_args, gone)
        if part_masks is not None:
            extra_args["part_masks"] = part_masks
        return draw_qa(rgb, lab, flags=flags, excluded=excluded, banner=_qa_banner(it), notice_area="below",
                       **extra_args)
    finally:
        for sub, where, k in erased:
            sub[where] = k


def _part_qa_masks(it, labels, category_args, gone):
    """QA 그림에 그릴 부분 영역 조각(Phase 6 재수정 F2): {물체 번호: [(r0, c0, bool 마스크)]} 또는 None(부분 영역 사진이
    아님. 그림은 예전과 같음).

    값을 낸 것과 같은 정의로 다시 만듭니다. 색으로 잰 배 = 물체 ∩ 다시 센 범주 지도의 배 범주, 직접 그린 배 = 그린
    다각형(픽셀 중심 규칙) ∩ 그 영역의 주인 물체, 강 = measure_lumen 의 강(가장 큰 구멍). 사용자가 뺀 물체(gone)는
    넣지 않습니다. labels 는 사용자 제외를 지우기 전의 라벨입니다(읽기만 함).
    """
    parts = it.get("parts")
    if parts is None:
        return None
    rows = set(int(k) for k in (parts.get("rows") or {})) - set(gone)
    out = {}
    if parts.get("kind") == "lumen":
        masks = {}
        measure_lumen(labels, masks=masks)
        for k, piece in masks.items():
            if int(k) in rows:
                out[int(k)] = [piece]
        return out
    if parts.get("source") == "draw":
        shape = labels.shape
        for reg in parts.get("regions") or ():
            k = reg.get("object")
            if k is None or int(k) not in rows:
                continue
            r0, c0, m = rasterize_polygon(reg["points"], shape)
            if not m.size:
                continue
            m = m & (labels[r0:r0 + m.shape[0], c0:c0 + m.shape[1]] == int(k))
            if m.any():
                out.setdefault(int(k), []).append((r0, c0, m))
        # 같은 물체의 영역이 겹치면 합쳐 한 조각 경계로 그립니다(값도 합으로 셈)
        for k, items in out.items():
            if len(items) > 1:
                y0 = min(a for a, _, _ in items)
                x0 = min(b for _, b, _ in items)
                y1 = max(a + q.shape[0] for a, _, q in items)
                x1 = max(b + q.shape[1] for _, b, q in items)
                union = np.zeros((y1 - y0, x1 - x0), dtype=bool)
                for a, b, q in items:
                    union[a - y0:a - y0 + q.shape[0], b - x0:b - x0 + q.shape[1]] |= q
                out[k] = [(y0, x0, union)]
        return out
    cat = category_args.get("category_labels")
    names = list(category_args.get("category_names") or [])
    category = parts.get("category")
    if cat is None or category not in names:
        return out
    idx = names.index(category)
    for k, sl in enumerate(ndimage.find_objects(labels), start=1):
        if sl is None or k not in rows:
            continue
        m = (labels[sl] == k) & (cat[sl] == idx)
        if m.any():
            out[k] = [(int(sl[0].start), int(sl[1].start), m)]
    return out


def _category_qa_args(it, rgb, labels):
    """표본색 사진의 QA 그림 인자(category_labels 등). 다시 센 범주가 분석 때와 다르면 ExportError('category_mismatch').

    다시 세기는 classify_by_samples(원본, 분석에 쓴 표본색)이고, 확인은 범주 이름 목록과 물체마다 counts·excluded_px
    (category_ratios(다시 센 지도, 이름, 라벨, 배경 범주))가 결과의 ratios 와 같은지입니다(DESIGN_P5 2.4.1)."""
    cat, names = classify_by_samples(rgb, it["category_samples"])
    names = list(names)
    background = tuple(it["category_background"])
    same = names == list(it["category_names"])
    if same:
        done = it["result"].get("ratios") or {}
        again = category_ratios(cat, names, labels, exclude=background)
        same = len(again) == len(done)
        for label, r in again.items():
            old = _by_label(done, label)
            if (old is None or dict(old.get("counts") or {}) != dict(r["counts"])
                    or int(old.get("excluded_px", -1)) != int(r["excluded_px"])):
                same = False
                break
        del again
    if not same:
        del cat
        raise ExportError("category_mismatch", CATEGORY_MISMATCH_TEXT % it["name"], CATEGORY_MISMATCH_ADVICE,
                          names=[it["name"]])
    colors = {str(k): tuple(int(v) for v in rgb_) for k, rgb_ in it["category_colors"].items()}
    return {"category_labels": cat, "category_names": names, "category_colors": colors,
            "category_background": background}


# OpenCV 가 메모리를 얻지 못했을 때의 오류 표시(cv2.Error.StsNoMem = -4). plantimg.io 는 cv2.error 를 이 글이 든
# ImageReadError 로 바꿔 내므로, 글로 알아봅니다(검증 SEC-04).
_CV_NO_MEMORY_TEXT = "(-4:Insufficient memory)"


def _out_of_memory(exc):
    """exc(또는 그 원인)가 OpenCV 의 메모리 부족이면 True."""
    seen = 0
    while exc is not None and seen < 5:
        if type(exc).__module__ == "cv2" and getattr(exc, "code", None) == -4:
            return True
        if _CV_NO_MEMORY_TEXT in str(exc):
            return True
        exc = exc.__cause__ or exc.__context__
        seen += 1
    return False


def _read_rgb(it):
    if it["rgb"] is not None:
        return it["rgb"]
    try:
        with warnings.catch_warnings():
            # 16비트 축소·투명도 무시 알림은 열 때 이미 read_notes 로 받았습니다.
            warnings.simplefilter("ignore")
            rgb = read_image(it["path"])
    except OSError as e:
        # 원본을 읽다가 실패한 것은 결과 파일 쓰기 실패('write_failed')가 아닙니다.
        if _out_of_memory(e):
            raise MemoryError(str(e)) from e
        raise ExportError("source_unreadable", "'%s' 파일을 읽지 못했습니다." % it["name"],
                          "파일이 옮겨졌거나 다른 프로그램에서 쓰이고 있는지 확인해 주십시오.", names=[it["name"]],
                          detail=str(e)) from e
    if tuple(rgb.shape[:2]) != it["shape"]:
        raise ExportError("source_changed", SOURCE_CHANGED_TEXT % it["name"], SOURCE_CHANGED_ADVICE,
                          names=[it["name"]])
    return rgb


def _now_local(now):
    if now is None:
        now = datetime.datetime.now()
    if not isinstance(now, datetime.datetime):
        raise ValueError("now 는 datetime.datetime 이나 None 이어야 합니다. 받은 값: %r" % (now,))
    return now


def _make_folder(out_root, base):
    os.makedirs(out_root, exist_ok=True)
    k = 1
    while True:
        name = base if k == 1 else "%s_%d" % (base, k)
        folder = os.path.join(out_root, name)
        try:
            os.mkdir(folder)
            return folder, name
        except FileExistsError:
            k += 1


def export_results(images, out_root, recipe_name="종자 형태", definition="Feret", app_info=None, now=None,
                   progress=None, recipe=None, recipes=None, batch=None):
    """분석한 사진들을 결과 폴더 하나로 내보냅니다(결정 P4-5: 이번에 분석한 사진 모두를 한 폴더로).

    매개변수
        images : 사진마다 dict 하나인 목록(이 순서대로 표에 씁니다).
            'path'          (필수) 원본 파일 경로. 읽기만 합니다.
            'sha256'        (필수) 열 때 센 원본 파일의 SHA-256(16진 64자리). 내보낼 때 다시 세어 비교합니다.
            'result'        (필수) plantimg.api.analyze_image 가 돌려준 dict 그대로('labels', 'rows', 'unit',
                            'objects', 'excluded', 'counts', 'auto_info', 'conditions', 'warnings', 'sg_rows').
                            'sg_rows' 가 있으면(종자 레시피) SG 여섯 열을 맨 끝에 넣습니다. 없거나 None 이면(잎·줄기
                            단면 레시피, SG 값을 재기 전 판의 결과) 넣지 않습니다. 있는 사진과 없는 사진을 함께 주면 SG
                            열을 넣고, 없는 사진의 행과 영상별 요약의 SG 칸은 빈칸입니다(V-NUM-02).
                            'labels_loader' 를 주면 'labels' 는 없어도 되고, 있어도 쓰지 않습니다.
            'labels_loader' (선택) 인자 없이 부르면 이 사진의 라벨 영상(2차원 정수)을 돌려주는 함수. 주면 라벨을 QA
                            그림을 그릴 때만 사진마다 하나씩 불러 쓰고 버립니다(사진 여러 장의 라벨을 한꺼번에 메모리에
                            두지 않음). 표는 'rows' 만으로 만들므로 라벨이 필요하지 않습니다.
            'labels_shape'  labels_loader 를 줄 때 필수. 라벨 영상의 (세로, 가로). 불러온 라벨의 모양과 다르면
                            ValueError 입니다.
            'name'          파일 이름(없으면 path 의 끝 이름). 표의 '영상 이름'입니다.
            'folder'        원본 폴더(없으면 path 의 폴더). 기록용입니다.
            'size_bytes'    열 때의 파일 크기(기록용. 없어도 됨. 표에는 내보낼 때 잰 크기를 씁니다).
            'user_excluded' 사용자가 뺀 물체 번호 목록(없으면 빈 목록). 결과의 번호여야 합니다.
            'scale'         축척 기록 dict 또는 None(축척 없음). 키(모두 선택): 'mm_per_px'(분석에 쓴 값과 같아야
                            함), 'source'(출처 글. 예: '파일(PNG pHYs 청크)', '사용자 입력', '두 점'), 'method'
                            ('dpi'·'points'·'none' 등), 'dpi'(수 또는 (가로, 세로)), 'raw'·'raw_unit'(파일에 적힌 원값과
                            단위, scale.read_resolution 그대로), 'points'([(x, y), (x, y)]), 'real_length_mm',
                            용지 축척(method 'paper')이면 'paper_mm'([가로, 세로] mm), 'size_px'([가로, 세로] px),
                            'warnings'([{code, message}]; 분석 조건 시트의 '축척 주의' 줄).
                            JSON 으로 쓸 수 있는 다른 키도 분석조건.json 에 그대로 남깁니다.
            'read_notes'    읽기 알림 글 목록(16비트 축소·투명도 무시 등. 분석 조건에 남깁니다).
            'analyzed_at'   분석 시각(ISO 8601 문자열).
            'rgb'           (선택) 이미 메모리에 있는 원본 (H, W, 3) uint8. 없으면 QA 그림을 그릴 때 다시 읽습니다.
            색 범주·평균 색(Phase 5, DESIGN_P5 4장. 모두 선택. 없으면 예전과 같은 표입니다):
            'category_columns' bool. 참이면 이 사진의 result['ratios'] 로 색 범주 열(<범주>_px, <범주>_비율_%,
                            배경으로분류_px)을 채웁니다. 열은 이 표지가 참이고 ratios 가 있는 사진이 한 장이라도 있을 때만
                            넣습니다(결과 값으로 짐작하지 않음).
            'color_columns' bool. 참이면 이 사진의 result['colors'] 로 평균색 여섯 열을 채웁니다(위와 같은 규칙).
            'category_samples' {범주 이름: [(r, g, b), ...]}(범주 순서). 주면 QA 그림의 범주 지도를 원본에서 다시 세어
                            분석 때와 같은지 확인한 뒤 칠합니다(다르면 'category_mismatch'). 결과에 범주 비율(ratios)이
                            없으면(with_color 거짓 표본색 레시피, Phase 11) 칠하지 않습니다. 줄 때 'category_names'(분석
                            결과의 범주 이름 목록), 'category_colors'({이름: (r, g, b)} 첫 표본색),
                            'category_background'(배경 범주 이름 목록)도 함께 줍니다.
            'samples'       표본색 기록(사진 설정의 samples 꼴). 시트 3 의 '표본색: <범주>' 줄과 분석조건.json 에 남깁니다.
                            Phase 11: 점에 'origin'(자동 제안·사용자)과 자동 제안 기록 키('rule', 'start_color',
                            'threshold', 'n_backgrounds', 'role')가 있으면 json 에 그대로, 시트 3 에는 점 글 뒤 출처와
                            '표본 자동 찍기' 줄로 남깁니다.
            'min_area_origin' (선택, Phase 11) 최소 면적을 제안 값으로 정한 기록 dict(pipeline.min_area_suggestion_record
                            + 'image'). 시트 3 '최소 면적 정한 방법' 줄과 json images[].min_area_origin.
            'sample_suggestion' (선택, Phase 11) 모두 분석의 사진마다 표본 자동 찍기 기록 dict({'mode', 'ok', 'code',
                            'reason', 'template_image'}). 시트 3 한 줄과 json images[].sample_suggestion.
            'recipe_name', 'recipe_id' 레시피가 섞였을 때 사진마다의 레시피(시트 3 '레시피' 줄, json images[].recipe).
        out_root    : 결과 폴더를 만들 상위 폴더(보통 프로젝트의 results). 없으면 만듭니다.
        recipe_name : 레시피 이름. 결과 폴더 이름과 분석 조건에 씁니다(빈칸은 폴더 이름에서 _).
        definition  : 기본 정의(DEFINITIONS: 'Feret', '타원', '사각형', 'SG'). 열 순서를 정합니다. 'SG' 는 SG 값이
                      있는 결과(종자 레시피)가 한 장이라도 있을 때만 받습니다(SG 열이 있는 표). SG 여섯 열은 어느 정의든
                      맨 끝입니다. 'SG' 이면 QA 그림의 계측 선은 SG 값이 있는 사진에만 그립니다.
        app_info    : 분석조건.json 의 'app' 에 그대로 남길 dict(서버 판 등). 'libraries' 키({이름: 판})가 있으면
                      라이브러리 판에도 더합니다.
        now         : 내보낸 시각(datetime, 시간대 없으면 이 PC 의 시각). None 이면 지금.
        progress    : 진행 알림 함수 progress(done, total, text) 또는 None. done 은 끝낸 단계 수(0 부터),
                      total 은 전체 단계 수(사진 수 × 2 + 4), text 는 지금 하는 일(한국어. 마침표·쌍점 없이
                      "'현미.png' 사진의 원본을 확인하고 있습니다" 꼴)입니다. 지금 하는 단계의 번호는 done + 1 이고,
                      마지막 알림(done = total)의 글은 '내보내기를 마쳤습니다' 입니다.
        recipe      : load_recipe 가 돌려준 레시피 dict(선택). 분석조건.json 에 그대로 남깁니다.
        recipes     : 레시피가 섞였을 때 [{'id', 'name', 'count', 'recipe': 순수 레시피 dict}](처음 나온 순서). 둘
                      이상이면 시트 3 에 '레시피별 사진 수'·사진마다 '레시피' 줄을, json 에 'recipes' 를 둡니다. 이때
                      recipe_name 은 '여러 레시피', recipe 는 None 으로 부릅니다.
        batch       : 명령줄 일괄 처리(python -m plantimg.batch)의 기록 dict(선택, DESIGN_P7 4.8). 주면 실패_목록.csv
                      (batch['failed'] 의 {'name','folder','code','reason','advice'}, 분석조건.json 바로 앞)를 쓰고,
                      json 맨 위에 'batch' 키를, 시트 3 '(공통)' 줄 끝에 '일괄 처리'·'일괄 처리 실패 사진 수' 두 줄을
                      둡니다. None(기본)이면 예전과 바이트까지 같은 결과입니다(화면 내보내기는 주지 않음).

    돌려주는 값: dict
        'folder'      : 만든 결과 폴더의 절대 경로
        'folder_name' : 결과 폴더 이름(예: '20261209_153000_종자_형태' 또는 끝에 '_2')
        'files'       : 결과 폴더 안에 쓴 파일의 상대 경로 목록(쓴 순서. QA 는 'QA/<이름>_QA.jpg')
        'n_rows'      : 개체별 값 행 수(모든 사진)
        'images'      : [{'name', 'n_rows', 'qa_file'}] 사진 순서
        'exported_at' : 내보낸 시각(ISO 8601, 시간대 포함)
        (export_id 는 서버가 붙입니다.)

    예외
        ExportError : 막는 경우와 쓰기 실패(code·message·advice·names). 파일을 쓰기 전에 막는 경우를 모두 봅니다.
            'no_images'      사진이 없음
            'unit_mixed'     mm 사진과 px(축척 없음) 사진이 섞임. names = px 사진
            'scale_changed'  scale['mm_per_px'] 가 분석에 쓴 축척과 다름
            'same_name'      다른 폴더에 같은 파일 이름(대소문자 무시). 'duplicate_image' 같은 파일이 두 번
            'out_in_source'  결과 폴더(out_root)가 원본 사진 폴더와 같거나 바로 아래에 있음. 또는 결과 폴더를 만들면
                             원본 사진 폴더 바로 아래에 새 폴더가 생김(source_out_relation, 결정 P4-13).
                             결과 폴더가 원본 폴더의 두 단계 이상 아래이고 가는 길의 폴더가 이미 있으면 막지 않습니다
            'source_missing', 'source_unreadable', 'source_changed'  원본을 다시 읽어 보니 없음·못 읽음·SHA-256 다름
                             (QA 그림을 그리려고 원본을 다시 읽다 실패해도 'source_unreadable' 입니다)
                             'source_changed' 의 names 에는 바뀐 사진이 모두 들어 있습니다(한 장에서 멈추지 않음).
                             없거나 못 읽는 사진은 처음 만난 한 장만 알립니다
            'folder_failed'  결과 폴더를 만들지 못함(쓸 권한 없음, 디스크 가득 등. detail 에 운영체제 오류 글)
            'write_failed'   결과 파일을 쓰지 못함(detail 에 운영체제 오류 글). 이때 이번에 만든 파일과 폴더는 지웁니다.
        MemoryError : 메모리가 모자람(OpenCV 가 원본을 풀다 메모리를 얻지 못한 경우 포함). 만든 파일과 폴더는 지웁니다.
        ValueError  : 입력 구조가 약속과 다름(부르는 쪽 잘못. 키 빠짐, 없는 물체 번호, 모르는 정의,
                      labels_loader 가 돌려준 라벨의 모양이 labels_shape 와 다름, sg_rows 의 번호가 rows 와 다름,
                      SG 값이 있는 결과가 한 장도 없는데 'SG' 정의 등).
    """
    definition = _check_definition(definition)
    stamp = _now_local(now)
    base_name = export_folder_name(recipe_name, stamp)
    if progress is not None and not callable(progress):
        raise ValueError("progress 는 함수이거나 None 이어야 합니다.")
    items = _prepare(images)
    sg = _sg_mode(items)                         # SG 열을 넣을지(한 사진이라도 SG 값이 있으면. V-NUM-02)
    no_sg = _no_sg_names(items, sg)              # SG 값이 없는 사진(섞인 내보내기일 때만. 그 행의 SG 칸은 빈칸)
    sheet1_columns("mm", definition, sg)         # 'SG' 정의를 SG 값이 없는 결과에 주면 파일을 쓰기 전에 ValueError
    cmode = _color_mode(items)                   # 색 열(표지가 참인 사진이 있을 때만, DESIGN_P5 4.1)
    cats, color = cmode["categories"], cmode["color"]
    pmode = _parts_mode(items)                   # 부분 영역 열(parts 가 있는 사진이 있을 때만, Phase 6 설계 5.4)
    kinds = pmode["kinds"]
    recipes = _recipes_mode(recipes)
    _check_blocks(items)
    _check_out_root(out_root, items)
    n = len(items)
    total = 2 * n + 4
    step = [0]

    def tell(text):
        if progress is not None:
            progress(step[0], total, text)

    # 1) 원본 다시 읽기(SHA-256). 파일을 하나라도 쓰기 전에 모두 봅니다.
    #    연 뒤에 바뀐 사진은 처음 만난 한 장에서 멈추지 않고 모두 모아 한 번에 알립니다(검증 R1-06). 같은 이름으로
    #    여러 장을 다시 스캔해 덮어쓴 경우, 바뀐 장 수만큼 내보내기를 되풀이하지 않게 합니다.
    changed = []
    for i, it in enumerate(items):
        tell("'%s' 사진의 원본을 확인하고 있습니다" % it["name"])
        try:
            it["size_now"] = _check_source(it)
        except ExportError as e:
            if e.code != "source_changed":
                if changed:
                    break                        # 먼저 만난 '바뀐 사진'부터 알립니다
                raise
            changed.append(it["name"])
        step[0] += 1
    if len(changed) == 1:
        raise ExportError("source_changed", SOURCE_CHANGED_TEXT % changed[0], SOURCE_CHANGED_ADVICE, names=changed)
    if changed:
        raise ExportError("source_changed", SOURCE_CHANGED_MANY_TEXT, SOURCE_CHANGED_ADVICE, names=changed)

    unit = items[0]["result"]["unit"]
    cols = sheet1_columns(unit, definition, sg, cats, color, kinds)
    header1 = [c["name"] for c in cols]
    for it in items:
        it["rows1"] = _sheet1_rows(it, cols)
    rows1 = [r for it in items for r in it["rows1"]]
    header2 = summary_columns(unit, definition, sg, cats, color, kinds)
    rows2 = [_summary_row(it, cols, it["rows1"]) for it in items]
    qa_names = qa_file_names([it["path"] for it in items])
    exported_at = stamp.astimezone().isoformat(timespec="seconds")
    libs = _versions(items, app_info)
    if kinds:
        rows3 = _condition_rows(items, unit, recipe_name, definition, exported_at, libs, qa_names, len(rows1), sg,
                                no_sg, cmode=cmode, recipes=recipes, pmode=pmode)
    elif cats or color or recipes:
        rows3 = _condition_rows(items, unit, recipe_name, definition, exported_at, libs, qa_names, len(rows1), sg,
                                no_sg, cmode=cmode, recipes=recipes)
    else:
        rows3 = _condition_rows(items, unit, recipe_name, definition, exported_at, libs, qa_names, len(rows1), sg,
                                no_sg)
    if batch is not None:
        # 명령줄 일괄 처리(DESIGN_P7 4.8): '(공통)' 줄 끝에 두 줄. batch 가 None 이면 예전과 바이트까지 같습니다
        k = 0
        while k < len(rows3) and rows3[k][0] == COMMON_IMAGE_NAME:
            k += 1
        rows3[k:k] = _batch_condition_rows(batch)
    header3 = ["영상 이름", "항목", "값"]
    sheets = [(SHEET_NAMES[0], header1, rows1), (SHEET_NAMES[1], header2, rows2), (SHEET_NAMES[2], header3, rows3)]

    try:
        folder, folder_name = _make_folder(out_root, base_name)
    except OSError as e:
        # 결과 폴더를 만들지 못한 것도 '뜻밖의 오류'가 아니라 할 일이 있는 오류로 알립니다(검증 SEC-03).
        raise ExportError("folder_failed", "결과 폴더를 만들지 못했습니다.",
                          "'%s'에 쓸 수 있는지와 디스크에 빈 곳이 있는지 확인해 주십시오." % os.path.abspath(out_root),
                          detail=str(e)) from e
    written = []                                 # 이번에 쓰기 시작한 파일(실패하면 지움). 쓰기 전에 넣습니다
    made_dirs = [folder]
    current = ""
    try:
        for name, formatted in ((XLSX_FILE, False), (XLSX_FORMATTED_FILE, True)):
            current = name
            tell("'%s' 파일을 쓰고 있습니다" % name)
            written.append(name)
            _write_xlsx(os.path.join(folder, name), sheets, formatted=formatted)
            step[0] += 1
        current = CSV_FILE
        tell("'%s' 파일을 쓰고 있습니다" % CSV_FILE)
        written.append(CSV_FILE)
        _write_csv(os.path.join(folder, CSV_FILE), header1, rows1)
        step[0] += 1
        current = QA_DIR
        qa_dir = os.path.join(folder, QA_DIR)
        os.mkdir(qa_dir)
        made_dirs.append(qa_dir)
        for i, (it, qa_name) in enumerate(zip(items, qa_names)):
            current = "%s/%s" % (QA_DIR, qa_name)
            tell("'%s' 사진의 QA 그림을 그리고 있습니다" % it["name"])
            rgb = _read_rgb(it)
            labels = _labels_of(it)              # labels_loader 이면 이 사진의 라벨만 지금 풉니다(V4-01)
            # 방금 푼 라벨은 사본을 만들지 않고 뺀 물체의 자리만 잠깐 지웠다가 되돌립니다(검증 P-05).
            it["definition"] = definition        # QA 그림의 계측 선을 정합니다(기본 정의가 'SG' 일 때만 그림)
            qa = _qa_image(it, rgb, labels, in_place=it["labels"] is None)
            del rgb, labels
            written.append(current)
            write_image(os.path.join(qa_dir, qa_name), qa)
            del qa
            step[0] += 1
        # 영역 파일(Phase 6 설계 5.7): 직접 그림이고 영역이 있는 사진만. 진행 단계 수는 바꾸지 않습니다
        region_items = [it for it in items if _region_file_rel(it) is not None]
        if region_items:
            tell("영역 파일을 쓰고 있습니다")
            current = REGIONS_DIR
            regions_dir = os.path.join(folder, REGIONS_DIR)
            os.mkdir(regions_dir)
            made_dirs.append(regions_dir)
            for it in region_items:
                current = _region_file_rel(it)
                written.append(current)
                with open(os.path.join(folder, *current.split("/")), "w", encoding="utf-8", newline="\n") as f:
                    f.write(json.dumps(_json_value(it["parts"]["region_record"]), ensure_ascii=False, indent=1))
                    f.write("\n")
        if batch is not None:
            # 실패_목록.csv 는 분석조건.json 바로 앞(DESIGN_P7 4.8). 실패가 없으면 머리글만
            current = FAILURE_CSV_FILE
            written.append(FAILURE_CSV_FILE)
            write_failure_csv(os.path.join(folder, FAILURE_CSV_FILE), batch.get("failed") or [])
        current = JSON_FILE
        tell("'%s' 파일을 쓰고 있습니다" % JSON_FILE)
        record = _json_record(items, unit, recipe_name, definition, exported_at, libs, qa_names, app_info, recipe,
                              folder_name, written + [JSON_FILE], len(rows1), sg, no_sg, cmode, recipes,
                              pmode=pmode if kinds else None)
        if batch is not None:
            record["batch"] = _json_value(batch)
        written.append(JSON_FILE)
        with open(os.path.join(folder, JSON_FILE), "w", encoding="utf-8", newline="\n") as f:
            json.dump(record, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n")
        step[0] += 1
        tell("내보내기를 마쳤습니다")
    except BaseException as e:
        _cleanup(folder, written, made_dirs)
        if isinstance(e, OSError):
            raise ExportError("write_failed", "결과 파일 '%s'을(를) 쓰지 못했습니다." % current,
                              "결과 폴더에 쓸 수 있는지와 디스크에 빈 곳이 있는지 확인해 주십시오.",
                              detail=str(e)) from e
        raise
    return {
        "folder": os.path.abspath(folder),
        "folder_name": folder_name,
        "files": list(written),
        "n_rows": len(rows1),
        "images": [{"name": it["name"], "n_rows": len(it["rows1"]), "qa_file": "%s/%s" % (QA_DIR, q)}
                   for it, q in zip(items, qa_names)],
        "exported_at": exported_at,
    }


def _cleanup(folder, written, made_dirs):
    """실패했을 때 이번에 쓰기 시작한 파일과 만든 폴더만 지웁니다(다른 것은 건드리지 않음)."""
    for rel in written:
        p = os.path.join(folder, *rel.split("/"))
        try:
            if os.path.isfile(p):
                os.remove(p)
        except OSError:
            pass
    for d in reversed(made_dirs):
        try:
            os.rmdir(d)                          # 비어 있을 때만 지워집니다
        except OSError:
            pass


def _json_record(items, unit, recipe_name, definition, exported_at, libs, qa_names, app_info, recipe,
                 folder_name, files, n_rows, sg=False, no_sg=(), cmode=None, recipes=None, pmode=None):
    """분석조건.json 의 내용(PHASE4_PLAN 8장 '분석조건.json에 넣는 것' 전부).

    SG 3단계(2026-12-10)에 더한 키: images[].settings 의 'thin_iterations', 'thin_kernel', 'thin_removed_width_px',
    'thin_removed_width_mm', images[] 의 'thin_removed_px', 'thin_removed_pieces', 'sg_measured', output 의
    'sg_columns', 맨 위의 'summary_sg'(SG 열 요약 계산 글. SG 열이 없으면 None, SG 재수정).
    V-NUM-02(2026-12-10)에 더한 키: 맨 위의 'sg_mixed'({'note': SG_MIXED_NOTE, 'images': SG 값이 없는 사진 이름}).
    SG 값이 있는 사진과 없는 사진을 함께 내보낼 때만 있습니다(섞이지 않은 내보내기의 파일은 예전과 같음).
    Phase 5(DESIGN_P5 4.5)에 더한 키(해당할 때만 만듦): output 의 'category_columns'·'color_columns', 맨 위의 'color',
    'category_mixed', 'color_mixed', 'recipes', images[] 의 'color_output', 'samples', 'recipe'.
    기존 키는 그대로입니다(형식 이름 'plantimg.export/1' 그대로)."""
    cats = tuple(cmode["categories"]) if cmode else ()
    color = bool(cmode and cmode["color"])
    kinds = tuple(pmode["kinds"]) if pmode else ()
    images = []
    for it, qa_name in zip(items, qa_names):
        res = it["result"]
        cond = res.get("conditions") or {}
        obj = cond.get("objects") or {}
        counts = res.get("counts") or {}
        auto_ex = res.get("excluded") or []
        images.append({
            "name": it["name"],
            "folder": it["folder"],
            "path": it["path"],
            "size_bytes": it["size_now"],
            "size_bytes_when_opened": it["size_bytes"],
            "sha256": it["sha256"],
            "sha256_checked_at_export": True,
            "analyzed_at": it["analyzed_at"],
            "read_notes": it["read_notes"],
            "unit": res["unit"],
            "scale": it["scale"],
            "mm_per_px": _result_scale(res),
            "threshold": res.get("auto_info"),
            "settings": {k: obj.get(k) for k in ("recipe", "split", "fill", "exclude_edges", "min_area_px",
                                                 "min_area_mm2", "min_area_used", "thin_iterations", "thin_kernel",
                                                 "thin_removed_width_px", "thin_removed_width_mm")},
            "hole_rule": obj.get("hole_rule"),
            "absorbed_objects": int(counts.get("absorbed_objects", 0)),
            "released_kept": int(counts.get("released_kept", 0)),
            "thin_removed_px": int(counts.get("thin_removed_px", 0)),
            "thin_removed_pieces": int(counts.get("thin_removed_pieces", 0)),
            "sg_measured": it["sg"] is not None,
            "n_measured": len(res["rows"]),
            "n_rows": len(it["rows1"]),
            "user_excluded": list(it["user_excluded"]),
            "auto_excluded": {
                "count": len(auto_ex),
                "edge": sum(1 for e in auto_ex if e.get("reason") == "edge"),
                "small": sum(1 for e in auto_ex if e.get("reason") == "small"),
                "objects": auto_ex,
            },
            "counts": counts,
            "qa_file": "%s/%s" % (QA_DIR, qa_name),
            # 주의·경고 기록(결정 V-07: 재현용 기록이라 분석조건.json 에만 남김. 엑셀·CSV 에는 넣지 않음)
            "warnings": cond.get("warnings", []),
            "conditions": cond,
        })
        if cats or color:
            images[-1]["color_output"] = {"category_columns": bool(it.get("category_columns")),
                                          "color_columns": bool(it.get("color_columns"))}
        if it.get("samples") is not None:
            images[-1]["samples"] = [
                {"name": c["name"], "background": bool(c["background"]),
                 "points": [{k: v for k, v in p.items() if k != "image_id"} for p in c.get("points") or []]}
                for c in it["samples"]]
        if recipes:
            images[-1]["recipe"] = {"id": it.get("recipe_id"), "name": it.get("recipe_name")}
        for key in ("min_area_origin", "sample_suggestion"):     # Phase 11 P11-H: 기능을 쓴 사진만
            if it.get(key) is not None:
                images[-1][key] = _json_value(it[key])
        parts = it.get("parts")
        if parts is not None:                    # Phase 6 설계 5.6: 부분 영역 레시피 사진만
            ws = parts.get("warnings_summary") or {}
            images[-1]["parts"] = {
                "kind": parts["kind"], "source": parts.get("source"), "category": parts.get("category"),
                "n_regions": len(parts.get("regions") or []), "region_file": _region_file_rel(it),
                "objects_without_region": list(ws.get("objects_without_region") or []),
                "multi_piece_objects": list(ws.get("multi_piece_objects") or []),
                "lumen_missing": list(ws.get("lumen_missing") or []),
                "warnings": [w.get("code") for w in parts.get("warnings") or [] if isinstance(w, dict)]}
        if pmode and pmode.get("mixed"):
            images[-1]["part_output"] = {"part_columns": parts is not None}
    record = {
        "format": _FORMAT,
        "program": {"name": "식물 영상 분석기(plantimg)", "version": __version__},
        "python": {"version": platform.python_version(), "implementation": platform.python_implementation(),
                   "executable_version": sys.version},
        "os": {"platform": platform.platform(), "system": platform.system(), "release": platform.release()},
        "libraries": libs,
        "app": app_info,
        "recipe": {"name": recipe_name, "definition": definition, "file": recipe},
        "exported_at": exported_at,
        "output": {"folder_name": folder_name, "files": files, "sheets": list(SHEET_NAMES), "unit": unit,
                   "n_rows": n_rows, "sg_columns": sg},
        "columns": column_definitions(unit, definition, sg, cats, color, kinds),
        "summary_columns": summary_columns(unit, definition, sg, cats, color, kinds),
        "column_order": ((COLUMN_ORDER_NOTE if sg else COLUMN_ORDER_NOTE_NO_SG)
                         + (" " + _color_order_note(cats, color) if (cats or color) else "")
                         + (" " + PART_COLUMN_ORDER_NOTE if kinds else "")),
        "summary": SUMMARY_NOTE,
        "summary_sg": SG_SUMMARY_NOTE if sg else None,
        "excluded_note": EXCLUDED_NOTE,
        "xlsx_digits": XLSX_DIGITS_NOTE,
        "images": images,
    }
    if no_sg:
        record["sg_mixed"] = {"note": SG_MIXED_NOTE, "images": list(no_sg)}
    if cats:
        record["output"]["category_columns"] = list(cats)
    if color:
        record["output"]["color_columns"] = True
    if cats or color:
        record["color"] = dict(COLOR_JSON)
    if cmode and cmode["cat_blank"]:
        record["category_mixed"] = {"note": CATEGORY_MIXED_NOTE, "images": list(cmode["cat_blank"])}
    if cmode and cmode["color_blank"]:
        record["color_mixed"] = {"note": COLOR_MIXED_NOTE, "images": list(cmode["color_blank"])}
    if kinds:
        part_json = {"kinds": list(kinds), "ratio_kind": PART_JSON["ratio_kind"]}
        for k in kinds:
            part_json[k] = dict(PART_JSON[k])
        part_json["region_files"] = [rel for rel in (_region_file_rel(it) for it in items) if rel is not None]
        record["parts"] = part_json
        record["output"]["part_columns"] = [c["name"] for c in sheet1_columns(unit, definition, sg, cats, color, kinds)
                                            if c.get("source") == "part"]
        record["summary_parts"] = PART_SUMMARY_NOTE
    if recipes:
        record["recipe"] = {"name": recipe_name, "definition": definition, "file": None}
        record["recipes"] = [{"id": r.get("id"), "name": r.get("name"), "count": int(r.get("count", 0)),
                              "file": r.get("recipe")} for r in recipes]
    return _json_value(record)
