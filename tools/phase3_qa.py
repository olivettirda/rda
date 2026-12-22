"""Phase 3 의 3)·4)번: 사진마다 물체 분리 결과를 QA 그림으로 그리고, 물체 수와 걸린 시간을 표로 냅니다.

쓰는 법(프로젝트 루트에서)
    python tools/phase3_qa.py                         # samples/ 가 있으면 그것, 없으면 합성 시범 영상 세 장
    python tools/phase3_qa.py <입력 폴더>              # 그 폴더의 영상 전부(.png .tif .tiff .jpg .jpeg .bmp)
    python tools/phase3_qa.py <입력 폴더> --out results/phase3_QA --recipe 종자 --no-split
    python tools/phase3_qa.py <입력 폴더> --dpi 600    # 모든 사진에 600 dpi 축척(파일에 적힌 dpi 보다 먼저)

하는 일
    1) 입력 폴더를 정합니다. 주지 않았고 samples/ 도 없으면 합성 시범 영상 세 장(검정 배경 현미 스캔 600 dpi,
       흰 배경 잎 300 dpi, 밝은 배경 염색 줄기 단면 1200 dpi)과 그 정답(phase3_demo_truth.json)을
       results/phase3_demo_input/ 에 만들어 씁니다. 실제 사진이 아니라는 것을 표에 '합성'으로 적습니다.
    2) 사진마다 read_image → 축척(아래 '축척(dpi)') → plantimg.pipeline.analyze_image(자동 임계값 Otsu.
       사용자 표본색이 없으므로) → plantimg.qa.draw_qa(notice_area='below') → <out>/<원본 이름>_QA.jpg(write_image).
       이름이 같고 확장자만 다른 사진(낟알.png, 낟알.tif)은 확장자를 넣어 <원본 이름>_<확장자>_QA.jpg 로
       씁니다(덮어쓰지 않게).
       QA 그림의 표시는 docs/DESIGN.md 2.4 를 따릅니다(그리는 것은 plantimg.qa.draw_qa 입니다).
       - 흰 실선(바깥에 검은 선) = 잰 물체. 번호 알약의 숫자는 결과표의 물체 번호와 같습니다.
       - 흰·검 점선 + 번호 옆 '!' = 주의 물체(붙은 물체를 나눠 생긴 물체, 영상 테두리에 닿은 물체).
       - 흰·검 점선 + 번호 옆 '?' = 분리 의심(사용자 결정 D2). '?' 알약 글자는 번호 글자의 3/4 이상입니다
         (plantimg.qa.SUSPECT_MIN_FONT_RATIO, 사용자 결정 QA-R3-3). 물체 가운데에 들면 물체 안에 놓입니다. 들지
         않으면 제 물체 곁의 깨끗한 자리(분리선과 이웃 낟알을 가리지 않는 자리)에 놓입니다. 그런 자리가 없으면
         가까운 빈 배경에 놓이고, 곧은 흰 선(바깥에 검은 선, 지시선)이 알약에서 제 물체 안까지 이어집니다(검증 VR-03,
         DOC-02). 빈 배경에도 자리가 없을 때만 글자를 줄여 물체 안이나 물체 가장자리·바로 곁에 놓습니다.
       - 가는 점선 상자 + '테두리'·'작음' 알약 = 뺀 물체(재지 않은 물체).
       - 작은 물체이거나 번호가 몰린 곳에서는 번호 알약이 물체 밖 가까이(물체 경계 상자에서 알약 높이의
         plantimg.qa.PILL_MOVE_MAX 배 안)에 놓일 수 있습니다. 이때 물체와 잇는 선(지시선)은 없습니다(흰·검 선은 이미
         윤곽과 점선의 뜻이라서. plantimg.qa 의 '알약 자리'). 지시선은 위의 '?' 알약에만 씁니다.
       - 사진 아래 흰 여백 = 줄마다 '주의' 라벨 + 이유 한 줄(analyze_image 경고의 banner). 범주 지도를 그리면
         그 아래에 표본색 네모와 범주 이름이 붙습니다. 맨 위에 가는 회색 나눔선이 있습니다(DESIGN 1장 '흑백이
         기본·상자보다 여백'. 사진을 가리지 않습니다).
       그래서 주의가 있는 사진의 QA 그림은 원본보다 여백 높이만큼 높습니다(예: 240×420 사진 → 278×420).
       가로로 긴 띠 사진에서는 여백이 사진 높이보다 클 수 있습니다(plantimg.qa.STRIP_MARGIN_NOTE, 범례에도 적음).
       위쪽 H 행은 사진 좌표 그대로이고 주의 없이 그린 그림과 픽셀까지 같습니다. 주의가 없으면 여백도 없습니다.
       여백 높이는 plantimg.qa.notice_height 와 같고 process_one 의 extra['notice_height'] 에 남깁니다.
       analyze_image 가 돌려준 경고('warnings')의 banner(이유 한 줄)를 나온 순서대로, 같은 글은 한 번만
       draw_qa(banner=...) 에 넘깁니다. '주의' 라벨은 draw_qa 가 붙이므로 여기서는 붙이지 않습니다.
       경고가 없으면 banner=None 입니다. 'warnings' 키가 없는 예전 결과이면 예전처럼 축척이 없을 때만
       NO_SCALE_BANNER 를 넘깁니다. NO_SCALE_BANNER 는 plantimg.pipeline.NO_SCALE_BANNER 와 같은 객체입니다
       (두 곳에 다른 글이 생기지 않게 그대로 가져다 씁니다).
    3) 표준 출력과 <out>/phase3_summary.csv(utf-8-sig)에 표를 냅니다. 사진마다 주의의 설명(message)과
       권고(advice)를 표준 출력에 적습니다. '축척 없음'(no_scale)은 권고 줄 다음에 이 도구에서 할 일
       (NO_SCALE_TOOL_HINT: --dpi)을 한 줄 덧붙입니다. 주의 이름(축척 없음, 흐린 테두리, 분리 의심. WARNING_NAMES)은
       표준 출력의 표에만 '주의' 칸으로 적고 CSV 에는 쓰지 않습니다(CLAUDE.md, DESIGN 6장 '주의'·11장: 주의는
       화면과 QA 그림에만 보이고 산출 파일에는 쓰지 않습니다).
       '알림'(사용자 결정 V-D1-01): 근거가 0 인 흐린 테두리 경고는 코어가 level 'info', banner ''(빈 글)로 냅니다.
       이 도구는 level 이 'info' 이고 banner 가 빈 경고(is_alert)를 '알림'으로 다룹니다. QA 그림에는 그리지 않고
       (빈 banner 는 넘기지 않음), 화면 표의 '주의' 칸에도 적지 않으며(notice_names), 사진별 설명 줄에서만
       '    알림 - <짧은 이름>: <설명>' 으로 씁니다. 범례에는 이번 실행에 '알림'이 하나라도 있을 때만 두 문장(뜻, 적지 않는 곳)으로
       적습니다(ALERT_LEGEND, 검증 VI-05. 시범 세 장처럼 '알림'이 없는 실행에서는 적지 않음). level 만으로
       정하지 않습니다: '축척 없음'은 level 'info' 이지만 banner 가 있어 예전처럼 '주의'입니다.
       DESIGN 6장의 '주의'는 "'주의' 글자 라벨 + 이유 한 줄. 화면에만 보이고 산출 파일에는 쓰지 않는다"이고, 이 도구의
       '주의'·'알림' 설명 줄과 표의 '주의' 칸이 이를 따릅니다(CSV 에는 둘 다 쓰지 않음). DESIGN 6장의 '알림'("화면 아래
       가운데, 3초 뒤 사라짐")은 화면(Phase 4)의 떠 있는 알림 구성 요소입니다. 이 도구는 글자만 내는 콘솔이라 그
       모양을 쓸 수 없어, 같은 이름을 설명 줄의 라벨로만 씁니다.
       표준 출력에는 cp949 로 인코딩되는 글자만 씁니다(한국어 Windows 에서 출력을 파일·파이프로 돌리면 cp949
       입니다). 파일·폴더 이름에 cp949 밖 글자(이모지 등)가 있으면 화면에는 그 글자를 '?'(CONSOLE_REPLACEMENT)로
       적고 끝에 안내 한 줄(CONSOLE_REPLACED_NOTE)을 씁니다. 실제 파일 경로, QA 그림 파일 이름, CSV 의 '파일' 칸은
       원래 이름 그대로입니다(검증 지적 V-03: 예전에는 UnicodeEncodeError 로 멈춰 CSV 가 만들어지지 않았습니다).
       물체가 아주 빽빽해 QA 그림에 빈자리가 없어 draw_qa 가 알약을 빼면(info['pills_unplaced'], 드묾) 그 사진의
       진행 줄 아래에 종류별로 수를 적습니다(unplaced_pill_lines). 번호 알약(번호, 번호 + '!'·'?')과 뺀 물체의
       이유 알약('테두리'·'작음')을 나눠 적습니다. 예전에는 모두 '번호 알약'으로 셌습니다(검증 지적 TOOL-R3-1).
    4) '이상해 보이는 점' 칸에는 기계적으로 알 수 있는 것만 적습니다(물체 0개, 한 물체가 영상 넓이의 30 % 초과,
       분리된 물체가 절반 이상, 합성 정답과 개수·넓이가 다름, 자동 임계값의 알림).
       고치지 않습니다(docs/PROMPTS.md Phase 3 의 4: 고치는 방법은 사용자가 그림을 본 뒤에 정합니다).
       이 표는 QA 요약표이며 결과표(개체별 값)가 아닙니다. 그래서 화면에는 표 바로 위에 SUMMARY_TABLE_NOTE('이 표는
       QA 점검 기록입니다. 개체별 결과표가 아닙니다.')를 한 줄 씁니다(검증 V-06). CSV 의 열 이름·순서는 그대로이고
       안내 행을 넣지 않습니다(DESIGN 11장).

축척(dpi)
    --dpi 를 주면 모든 사진에 그 dpi 로 mm/px = 25.4 / dpi 를 씁니다. 사진 파일에 적힌 dpi 보다 먼저입니다(스캐너가
    72·96 dpi 를 잘못 적는 경우가 있어서. plantimg.scale.read_dpi 설명 참고). 주지 않으면 read_dpi 로 읽은 파일 값을
    반올림하지 않고 씁니다(SC-01). 파일에 dpi 가 없거나 가로·세로가 달라 쓸 수 없으면 px 단위로 냅니다.
    - 파일에도 dpi 가 있고 --dpi 와 값이 다르면 진행 줄에 둘 다 적습니다. PNG·BMP 는 해상도를 미터당 픽셀 수(정수)로
      적으므로 0.5 px/m(DPI_SAME_TOLERANCE = 0.0127 dpi) 안의 차이(예: 600 → 599.9988)는 같은 값으로 봅니다.
    - 어떤 dpi 를 썼는지는 표의 기존 'dpi' 칸에 '값(출처)' 로 적습니다. 열을 새로 만들지 않습니다.
      예: '600(사용자, 파일 72.01)', '600(사용자)', '600(파일)', '300×600(파일, 축척에 쓰지 않음)', '없음(px 단위)'.
      process_one 의 extra 에도 'dpi_source'('사용자'·'파일'·'없음'), 'dpi_used', 'file_dpi', 'mm_per_px' 로 남깁니다.
    - 0 이하·숫자 아님·무한대는 무엇이 안 됐는지와 할 일을 적은 글로 멈춥니다(아무것도 쓰기 전에. check_dpi).
    --dpi 는 축척만 정합니다. 계측은 그 축척으로 analyze_image 를 부른 것과 같습니다.

레시피
    합성 시범 영상은 정답 파일에 적힌 레시피를 씁니다(현미: 종자 + 붙은 물체 분리 켬, 잎: 잎, 줄기: 줄기 단면).
    다른 폴더는 --recipe(기본 종자)를 모든 사진에 씁니다. 종자 레시피에서는 붙은 물체 분리를 켭니다
    (--no-split 으로 끕니다). 염색 줄기 단면은 SPEC 5.2 의 함정 때문에 자동 임계값이 진한 조직만 잡을 수
    있습니다. 그런 결과도 고치지 않고 그대로 그려 이상한 점으로만 적습니다.

입력 폴더에는 아무것도 쓰지 않습니다. --out 이 입력 폴더 안이면 멈춥니다. 한 장이 실패해도 나머지를
계속하고 실패 목록을 끝에 적습니다(실패가 있으면 끝 상태 1).
"""

import argparse
import codecs
import csv
import json
import math
import numbers
import os
import struct
import sys
import time
import traceback
import unicodedata
import zlib

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from plantimg.api import read_image, write_image  # noqa: E402
from plantimg.pipeline import DEFAULT_MIN_AREA_MM2, NO_SCALE_BANNER, analyze_image  # noqa: E402
from plantimg.qa import (  # noqa: E402
    CAUTION_MARK, EXCLUDED_TAGS, MARK_PRIORITY, NOTICE_BELOW_MAX_CAUTIONS, NOTICE_FOLD, NOTICE_LABEL, ODD_MARK,
    PILL_MOVE_MAX, SHORT_MARK, STRIP_MARGIN_NOTE, SUSPECT_FLAG, SUSPECT_MARK, draw_qa,
)
from plantimg.scale import mm_per_px_from_dpi, read_dpi  # noqa: E402

IMAGE_EXTENSIONS = (".png", ".tif", ".tiff", ".jpg", ".jpeg", ".bmp")
# 입력 폴더에 읽을 사진이 한 장도 없을 때 화면에 쓰는 안내(무엇이 안 됐는지 + 할 일. 3차 검증 지적 TOOL-R3-3).
# 예전처럼 빈 표 파일은 그대로 씁니다.
NO_IMAGES_NOTE = ("이 폴더에서 사진(jpg·png·tif·bmp)을 찾지 못했습니다. 입력 폴더가 맞는지, 사진 확장자가 "
                  "맞는지 확인해 주십시오.")
TRUTH_FILE = "phase3_demo_truth.json"
SUMMARY_FILE = "phase3_summary.csv"
DEMO_DIR = os.path.join(ROOT, "results", "phase3_demo_input")
DEFAULT_OUT = os.path.join(ROOT, "results", "phase3_QA")

LARGE_OBJECT_FRACTION = 0.30      # 한 물체가 영상 넓이의 30 % 를 넘으면 이상한 점으로 적습니다.
AREA_MISMATCH_FRACTION = 0.05     # 합성 정답과 물체 넓이 합이 5 % 넘게 다르면 적습니다.

# QA 요약표의 열(phase3_summary.csv 와 표준 출력의 표). '뺀 물체' 의 이유 이름은 QA 그림의 알약 글자
# (plantimg.qa.EXCLUDED_TAGS: '테두리', '작음')와 같게 씁니다.
# EXCLUDED_COLUMN 은 뺀 물체의 이유별 수 칸이고, 화면 안내 PILLS_UNPLACED_TAG_NOTE 도 이 이름을 씁니다.
EXCLUDED_COLUMN = "뺀 물체 수(테두리·작음)"
COLUMNS = [
    "파일", "합성 여부", "레시피", "크기(px)", "dpi", "물체 수", "분리로 생긴 물체 수",
    EXCLUDED_COLUMN, "걸린 시간(초)", "분석만(초)", "이상해 보이는 점",
]
# 표준 출력(화면)의 표에만 더하는 열. 주의는 화면과 QA 그림에만 보이고 CSV 에는 쓰지 않습니다(DESIGN 6·11장).
NOTICE_COLUMN = "주의"
TABLE_COLUMNS = COLUMNS + [NOTICE_COLUMN]
# 화면의 요약 표 바로 위(표 머리)에 쓰는 한 줄(검증 V-06, 사용자 결정 '추천안대로'). '이상해 보이는 점' 칸을 포함한
# 이 표가 결과표가 아니라 QA 점검 기록이라는 뜻입니다. 화면에만 쓰고 CSV 에는 쓰지 않습니다(CSV 의 열 이름·순서는
# 그대로. DESIGN 11장 '엑셀 1행은 머리글이다. 제목·안내 행을 넣지 않는다').
SUMMARY_TABLE_NOTE = "이 표는 QA 점검 기록입니다. 개체별 결과표가 아닙니다."

# analyze_image 경고 code 의 한국어 짧은 이름(화면의 표와 사진별 설명 줄에 씁니다). 순서는
# plantimg.pipeline.WARNING_ORDER 와 같습니다. 여기에 없는 code 는 code 그대로 적습니다.
# Phase 9(실제 스캔 경고 다섯 가지)에서 code 다섯을 WARNING_ORDER 의 자리대로 더했습니다. 예전 세 이름은 그대로입니다.
# Phase 9b(GrainShape 대조 F5·F3)에서 둘을 같은 방법으로 더했습니다. 앞의 여덟 이름은 그대로입니다.
# Phase 10(뺄 물체 후보 알림)에서 둘을 맨 끝에 더했습니다. 앞의 열 이름은 그대로입니다.
WARNING_NAMES = {
    "no_scale": "축척 없음",
    "auto_threshold_disagree": "임계값 차이",
    "large_object": "큰 물체",
    "edge_midtone_category": "흐린 테두리",
    "background_midtone_category": "배경 두 색",
    "thin_removed_objects": "까락 제거로 사라짐",
    "thin_fragments": "까락 제거로 잘린 조각",
    "many_small_objects": "작은 물체 많음",
    "split_suspect": "분리 의심",
    "edge_removed_largest": "가장자리로 빠진 큰 물체",
    "odd_shape_objects": "모양 다름",
    "short_pieces": "싸라기 의심",
}

# '알림'(사용자 결정 V-D1-01): 표본색 구성만으로 경고 조건이 맞지만 이 사진에서는 근거가 0 인 경고입니다. 코어
# (plantimg.pipeline)는 그런 경고를 level 'info', banner ''(빈 글)로 냅니다. 판정은 is_alert 입니다:
# level 이 'info' 이고 banner 가 비었을 때만 '알림'입니다. level 만으로 정하지 않습니다('축척 없음'은 level 'info'
# 이지만 banner 가 있어 '주의'입니다). '알림'은 QA 그림에 주의 줄로 그리지 않고(빈 banner), 화면의 표 '주의' 칸에도
# 적지 않습니다. 사진별 설명 줄에서만 '주의' 대신 이 라벨로 씁니다.
ALERT_LABEL = "알림"
# 범례에 쓰는 '알림'의 뜻(한 문장에 한 뜻, DESIGN 7장). 둘째 문장은 어디에 적지 않는지입니다. 이번 실행에 '알림'이
# 하나라도 있을 때만 범례에 넣습니다(legend_lines(alerts=True), 검증 VI-05).
ALERT_LEGEND = ("  - 사진별 설명 줄의 '%s': 이 사진에서는 근거를 찾지 못한 주의입니다. QA 그림과 표의 '%s' 칸에는 "
                "적지 않습니다." % (ALERT_LABEL, NOTICE_COLUMN))

# 표준 출력(화면)에 쓰는 글의 글자표. 한국어 Windows 에서 출력을 파일·파이프로 돌리면 cp949 이므로, 화면에는
# cp949 로 인코딩되는 글자만 씁니다. 그렇지 않은 글자(사용자가 정한 파일 이름의 이모지 등)는 CONSOLE_REPLACEMENT
# 로 바꿔 적고, 그런 일이 있었으면 끝에 CONSOLE_REPLACED_NOTE 를 한 번 씁니다(검증 지적 V-03).
CONSOLE_ENCODING = "cp949"
CONSOLE_REPLACEMENT = "?"
CONSOLE_REPLACED_NOTE = ("파일·폴더 이름에서 화면에 쓸 수 없는 글자(이모지 등)는 '?'로 적었습니다. "
                         "표 파일(CSV)의 '파일' 칸과 QA 그림 파일 이름은 원래 이름 그대로입니다.")

# QA 그림의 안내(주의 줄·범주 이름)를 쓰는 자리. plantimg.qa 의 'below' = 사진 아래 흰 여백(DESIGN 1장 '흑백이 기본·
# 상자보다 여백'). 사진을 가리지 않습니다. draw_qa 의 기본값도 'below' 이지만 뜻을 분명히 하려고 넘깁니다.
QA_NOTICE_AREA = "below"
# 영상이 너무 좁아(글자 하나보다 좁음) 여백에도 주의 줄을 쓰지 못했을 때 화면에 적는 줄(draw_qa info['notice_drawn'])
NOTICE_NOT_DRAWN_NOTE = "    QA 그림이 너무 좁아 주의 줄을 그림에 쓰지 못했습니다. 주의 내용은 아래 설명 줄에 있습니다."
# QA 그림에 빈자리가 없어 draw_qa 가 그리지 않은 알약(info['pills_unplaced'])을 화면에 알리는 줄(unplaced_pill_lines).
# 번호 알약(번호, 번호 + '!'·'?')과 뺀 물체의 이유 알약('테두리'·'작음', EXCLUDED_TAGS)을 나눠 셉니다. 예전에는
# 빠진 알약을 모두 '번호 알약'으로 세어, 뺀 물체의 '테두리' 알약만 빠져도 '번호 알약 1개'라고 적었습니다
# (검증 지적 TOOL-R3-1). %d 는 빠진 번호 알약 수, %s 는 "'테두리' 1개, '작음' 2개" 꼴의 글입니다.
PILLS_UNPLACED_NUMBER_NOTE = "    QA 그림에 빈자리가 없어 번호 알약 %d개를 쓰지 못했습니다. 결과표의 번호는 그대로입니다."
PILLS_UNPLACED_TAG_NOTE = ("    QA 그림에 빈자리가 없어 뺀 물체의 이유 알약 %s를 쓰지 못했습니다. 이유별 수는 표의 '%s' "
                           "칸에 있습니다.")
# 번호도 이유도 아닌 알약(이 도구는 번호를 늘 쓰므로 보통 없습니다. 번호 없이 그린 '!'·'?' 등)
PILLS_UNPLACED_OTHER_NOTE = "    QA 그림에 빈자리가 없어 알약 %s를 쓰지 못했습니다."

# 축척(dpi). 표의 'dpi' 칸과 process_one 의 extra['dpi_source'] 에 적는 출처 이름입니다.
DPI_SOURCE_USER = "사용자"           # --dpi 로 준 값
DPI_SOURCE_FILE = "파일"             # 사진 파일에 적힌 값(read_dpi)
DPI_SOURCE_NONE = "없음"             # 축척 없음(px 단위)
# --dpi 와 파일에 적힌 dpi 를 같다고 보는 차이(dpi). PNG·BMP 는 해상도를 미터당 픽셀 수(정수)로 적으므로 적힌 값이
# 실제보다 0.5 px/m(= 0.0127 dpi)까지 다를 수 있습니다(600 dpi → 23622 px/m → 599.9988 dpi).
DPI_SAME_TOLERANCE = 0.5 * 0.0254
# --dpi 값이 잘못됐을 때의 글(무엇이 안 됐는지 + 할 일, DESIGN 7장). %s 는 받은 값입니다.
DPI_ERROR = "--dpi 값 '%s'은(는) 쓸 수 없습니다. 0보다 큰 숫자로 주십시오(예: --dpi 600)."
# --dpi 로 받는 범위(dpi). 숫자가 터무니없으면 넓이 계산(mm/px 의 제곱)이 0 이나 무한대가 되어 엉뚱한 곳에서 실패하므로
# 아무것도 쓰기 전에 멈춥니다(3차 검증 지적 VR3-03). 1 dpi = 25.4 mm/px, 1000000 dpi = 0.0254 마이크로미터/px(광학 현미경
# 분해능보다 작음)로 이 도구가 다루는 종자·잎·줄기 단면 사진을 넉넉히 감쌉니다. 범위 밖 값의 글: DPI_RANGE_ERROR.
DPI_MIN = 1.0
DPI_MAX = 1000000.0
DPI_RANGE_ERROR = "--dpi 값 '%s'은(는) 쓸 수 없습니다. %d~%d 사이의 숫자로 주십시오(예: --dpi 600)."
# 'no_scale'(축척 없음) 경고의 권고 줄 다음에 덧붙이는, 이 도구에서 할 일
NO_SCALE_TOOL_HINT = "이 도구에서는 --dpi 600처럼 스캔한 dpi를 주면 mm 단위로 냅니다."


# ---------------------------------------------------------------------------
# 합성 시범 영상(정답을 알고 만듭니다. plantimg 를 쓰지 않습니다)
# ---------------------------------------------------------------------------

def _shape_in_box(shape, cx, cy, reach, inside):
    """(cx, cy) 둘레 reach px 상자 안에서 inside(u, v 계산 함수)가 True 인 픽셀의 (행 조각, 열 조각, bool)."""
    h, w = shape
    x0, x1 = max(int(math.floor(cx - reach)) - 1, 0), min(int(math.ceil(cx + reach)) + 2, w)
    y0, y1 = max(int(math.floor(cy - reach)) - 1, 0), min(int(math.ceil(cy + reach)) + 2, h)
    x1, y1 = max(x0, x1), max(y0, y1)          # 영상 밖이면 빈 조각
    yy, xx = np.mgrid[y0:y1, x0:x1]
    return slice(y0, y1), slice(x0, x1), inside(xx + 0.5 - cx, yy + 0.5 - cy)


def _ellipse(shape, cx, cy, a, b, deg):
    """픽셀 중심이 타원 안(경계 포함)이면 True(픽셀 중심 규칙)."""
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)

    def inside(x, y):
        u = x * c + y * s
        v = -x * s + y * c
        return (u / a) ** 2 + (v / b) ** 2 <= 1.0
    return _shape_in_box(shape, cx, cy, max(a, b), inside)


def _lens(shape, cx, cy, a, b, deg):
    """양끝이 뾰족한 잎 모양: |v| <= b (1 - (u/a)²), |u| <= a."""
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)

    def inside(x, y):
        u = x * c + y * s
        v = -x * s + y * c
        return (np.abs(u) <= a) & (np.abs(v) <= b * (1.0 - (u / a) ** 2))
    return _shape_in_box(shape, cx, cy, max(a, b), inside)


def _disc(shape, cx, cy, r):
    return _ellipse(shape, cx, cy, r, r, 0.0)


def _paint(img, region, color):
    sy, sx, sel = region
    img[sy, sx][sel] = color


def _stamp(mask, region):
    sy, sx, sel = region
    mask[sy, sx] |= sel


def _noisy(img, rng, amount):
    noise = rng.integers(-amount, amount + 1, size=img.shape, dtype=np.int16)
    return np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)


def _components(mask):
    import cv2
    n, _ = cv2.connectedComponents(mask.astype(np.uint8), connectivity=8)
    return n - 1


def _touches_border(mask):
    return bool(mask[0].any() or mask[-1].any() or mask[:, 0].any() or mask[:, -1].any())


def default_min_area_px(dpi):
    """그 dpi 에서 최소 면적 기본값(plantimg.pipeline.DEFAULT_MIN_AREA_MM2, 사용자 결정 D4)을 px 로 바꾼 값.

    예: 600 dpi 50 px, 300 dpi 12.5 px, 1200 dpi 200 px. 합성 장면의 잡티를 이 문턱보다 넉넉히 작게 만들 때
    씁니다(계측에는 쓰지 않습니다).
    """
    mm_per_px = 25.4 / float(dpi)
    return DEFAULT_MIN_AREA_MM2 / (mm_per_px * mm_per_px)


def make_seed_scan(seed=20261207):
    """검정 배경 현미 스캔(600 dpi, 1600 × 1100). 돌려주는 값: (rgb, 정답 dict)."""
    rng = np.random.default_rng(seed)
    h, w = 1100, 1600
    shape = (h, w)
    bg = (10, 10, 12)
    img = np.empty((h, w, 3), dtype=np.uint8)
    img[...] = bg
    grain_masks = []              # (종류, 마스크)

    def grain_color():
        return tuple(int(v) for v in np.array([196, 160, 104]) + rng.integers(-12, 13, size=3))

    def add_grain(kind, cx, cy, a, b, deg):
        m = np.zeros(shape, dtype=bool)
        region = _ellipse(shape, cx, cy, a, b, deg)
        _stamp(m, region)
        _paint(img, region, grain_color())
        grain_masks.append((kind, m))
        return m

    cols, rows = 9, 6
    cell = 175.0

    def centre(c, r):
        return 90.0 + cell * c, 90.0 + cell * r

    blocked = set()
    # 맞닿은 쌍 1: 세로로 선 두 알이 옆구리로 3 px 겹침(칸 (1,1)~(2,1))
    cx, cy = centre(1, 1)
    cx += cell / 2
    b = 31.0
    add_grain("pair", cx - (2 * b - 3) / 2, cy, 58.0, b, 90.0)
    add_grain("pair", cx + (2 * b - 3) / 2, cy, 58.0, b, 90.0)
    blocked |= {(1, 1), (2, 1)}
    # 맞닿은 쌍 2: 가로로 누운 두 알이 끝으로 4 px 겹침(칸 (4,3)~(5,3))
    cx, cy = centre(4, 3)
    cx += cell / 2
    a = 58.0
    add_grain("pair", cx - (2 * a - 4) / 2, cy, a, 30.0, 0.0)
    add_grain("pair", cx + (2 * a - 4) / 2, cy, a, 30.0, 0.0)
    blocked |= {(4, 3), (5, 3)}
    # 세 알 묶음: 세로 두 알이 옆구리로 3 px 겹치고, 그 아래에 누운 한 알이 두 알의 아래 끝에 걸침(칸 (6,1)~(7,2))
    cx, cy = centre(6, 1)
    cx += cell / 2
    cy += 20.0
    b = 30.0
    add_grain("triple", cx - (b - 1.5), cy - 30.0, 56.0, b, 90.0)
    add_grain("triple", cx + (b - 1.5), cy - 30.0, 56.0, b, 90.0)
    add_grain("triple", cx, cy - 30.0 + 56.0 + 20.0, 58.0, 30.0, 0.0)
    blocked |= {(6, 1), (7, 1), (6, 2), (7, 2)}
    # 테두리에 닿은 낟알 3개(왼쪽·위·오른쪽 변)
    add_grain("edge", 20.0, centre(0, 3)[1], 58.0, 31.0, 0.0)
    add_grain("edge", centre(3, 0)[0], 15.0, 58.0, 31.0, 90.0)
    add_grain("edge", w - 25.0, centre(8, 4)[1], 58.0, 31.0, 20.0)
    blocked |= {(0, 3), (3, 0), (8, 4)}

    free = [(c, r) for r in range(rows) for c in range(cols) if (c, r) not in blocked]
    order = rng.permutation(len(free))
    n_single = 33
    singles = [free[i] for i in order[:n_single]]
    empties = [free[i] for i in order[n_single:]]
    hole_targets = set(range(0, n_single, 8))          # 낟알 몇 개에 반사광 구멍
    holes = []
    for i, (c, r) in enumerate(singles):
        cx, cy = centre(c, r)
        cx += float(rng.uniform(-12, 12))
        cy += float(rng.uniform(-12, 12))
        a = float(rng.uniform(52, 62))
        b = float(rng.uniform(28, 34))
        deg = float(rng.uniform(0, 180))
        add_grain("single", cx, cy, a, b, deg)
        if i in hole_targets:
            hx = cx + 0.3 * a * math.cos(math.radians(deg))
            hy = cy + 0.3 * a * math.sin(math.radians(deg))
            holes.append((hx, hy, 5.0))
    # 반사광 구멍: 낟알 안의 지름 약 10 px 점을 배경과 같은 어두운 색으로(구멍 메우기로 채워져야 합니다)
    for hx, hy, r in holes:
        _paint(img, _disc(shape, hx, hy, r), bg)
    # 잡티: 빈 칸에 최소 면적 기본값(600 dpi 에서 50 px)보다 작은 먼지
    specks = 0
    for c, r in empties:
        cx, cy = centre(c, r)
        for _ in range(2):
            rr = float(rng.uniform(1.0, 3.2))
            _paint(img, _disc(shape, cx + rng.uniform(-50, 50), cy + rng.uniform(-50, 50), rr), (150, 140, 120))
            specks += 1

    union = np.zeros(shape, dtype=bool)
    for _, m in grain_masks:
        union |= m
    inner = [m for k, m in grain_masks if not _touches_border(m)]
    kinds = [k for k, m in grain_masks]
    expected_components = kinds.count("single") + kinds.count("edge") + 3   # 쌍 2 + 묶음 1
    if _components(union) != expected_components:
        raise RuntimeError("합성 현미 영상의 덩어리 수가 설계와 다릅니다(생성기 오류).")
    if sum(_touches_border(m) for _, m in grain_masks) != 3:
        raise RuntimeError("합성 현미 영상에서 테두리에 닿은 낟알 수가 설계와 다릅니다(생성기 오류).")
    kept_area = int(np.logical_or.reduce(inner).sum())
    truth = {
        "description": "합성: 검정 배경 현미 스캔 600 dpi(낟알 %d개: 혼자 %d, 맞닿은 쌍 2, 세 알 묶음 1, 테두리에 닿음 3, "
                       "반사광 구멍 %d, 잡티 %d)" % (len(grain_masks), kinds.count("single"), len(holes), specks),
        "recipe": "종자",
        "settings": {"split": True},
        "dpi": 600,
        "n_grains_total": len(grain_masks),
        "n_objects": len(inner),
        "n_split_objects": kinds.count("pair") + kinds.count("triple"),
        "n_excluded_edge": 3,
        "object_area_px": kept_area,
        "area_note": "테두리에 닿지 않은 낟알의 합집합 픽셀 수(반사광 구멍은 메워지므로 넣음). 분리선 픽셀만큼 작게 나올 수 있습니다.",
    }
    return _noisy(img, rng, 3), truth


def make_leaf_scan(seed=20261208):
    """흰 배경의 잎(300 dpi, 1200 × 900). 잎 4장 가운데 1장은 오른쪽 변에 닿습니다."""
    rng = np.random.default_rng(seed)
    h, w = 900, 1200
    shape = (h, w)
    img = np.empty((h, w, 3), dtype=np.uint8)
    img[...] = (245, 245, 240)
    leaves = [
        (300.0, 220.0, 240.0, 55.0, 15.0),
        (330.0, 600.0, 260.0, 60.0, -10.0),
        (760.0, 330.0, 220.0, 50.0, 70.0),
        (1100.0, 700.0, 230.0, 55.0, 0.0),    # 오른쪽 변에 닿음(잎 레시피는 가장자리 제외를 끔 → 'edge' 표시)
    ]
    masks = []
    for cx, cy, a, b, deg in leaves:
        region = _lens(shape, cx, cy, a, b, deg)
        m = np.zeros(shape, dtype=bool)
        _stamp(m, region)
        masks.append(m)
        _paint(img, region, (62, 138, 52))
        # 가운데 잎맥(옅은 녹색)과 병반(갈색) 몇 개
        t = math.radians(deg)
        for k in np.linspace(-0.7, 0.7, 15):
            _paint(img, _disc(shape, cx + k * a * math.cos(t), cy + k * a * math.sin(t), 3.0), (120, 180, 90))
        for _ in range(3):
            k = float(rng.uniform(-0.5, 0.5))
            off = float(rng.uniform(-0.4, 0.4)) * b
            px = cx + k * a * math.cos(t) - off * math.sin(t)
            py = cy + k * a * math.sin(t) + off * math.cos(t)
            _paint(img, _disc(shape, px, py, float(rng.uniform(6, 10))), (140, 105, 55))
    # 부스러기 잡티 두 개(최소 면적 기본값보다 작음). 넓이는 이 시범 dpi 에서의 기본 문턱(DEFAULT_MIN_AREA_MM2
    # 를 px 로 바꾼 값, 300 dpi 에서 12.5 px)의 절반 이하로 만듭니다. 잡티 제거로 빠지는 것이 분명해야 합성 정답
    # (잎 4장)과 맞습니다. 예전 잡티(반지름 3.0·2.5 px, 넓이 32·16 px)는 최소 면적이 mm² 기본값으로 바뀐 뒤
    # (사용자 결정 D4) 300 dpi 문턱 12.5 px 를 넘어 물체로 남았습니다.
    dpi = 300
    speck_limit_px = 0.5 * default_min_area_px(dpi)
    speck_areas = []
    for sx, sy in ((600.0, 820.0), (1000.0, 120.0)):
        region = _disc(shape, sx, sy, 1.0)
        area = int(region[2].sum())
        if not 0 < area <= speck_limit_px:
            raise RuntimeError("합성 잎 영상의 잡티 넓이 %d px 가 최소 면적 기본값의 절반(%.2f px)을 넘습니다"
                               "(생성기 오류)." % (area, speck_limit_px))
        _paint(img, region, (90, 120, 70))
        speck_areas.append(area)
    union = np.logical_or.reduce(masks)
    if _components(union) != 4:
        raise RuntimeError("합성 잎 영상의 잎 수가 설계와 다릅니다(생성기 오류).")
    truth = {
        "description": "합성: 흰 배경의 잎 300 dpi(잎 4장, 그중 1장은 오른쪽 변에 닿음, 병반·잎맥, "
                       "잡티 2: 최소 면적 기본값보다 작음)",
        "recipe": "잎",
        "settings": {},
        "dpi": dpi,
        "speck_area_px": speck_areas,
        "min_area_default_px": round(default_min_area_px(dpi), 4),
        "n_objects": 4,
        "n_split_objects": 0,
        "n_excluded_edge": 0,
        "n_edge_flagged": 1,
        "object_area_px": int(union.sum()),
        "area_note": "잎 4장의 픽셀 수 합(병반·잎맥 포함).",
    }
    return _noisy(img, rng, 2), truth


def make_stem_section(seed=20261209):
    """밝은 배경의 염색 줄기 단면(1200 dpi, 900 × 900). 옅은 유조직과 진하게 염색된 고리·관다발, 속 빈 가운데."""
    rng = np.random.default_rng(seed)
    h, w = 900, 900
    shape = (h, w)
    bg = (238, 236, 230)
    img = np.empty((h, w, 3), dtype=np.uint8)
    img[...] = bg
    cx, cy = 450.0, 450.0
    r_out, r_ring, r_lumen = 330.0, 300.0, 150.0
    _paint(img, _disc(shape, cx, cy, r_out), (150, 30, 70))          # 바깥 후벽 조직 고리(진하게 염색)
    _paint(img, _disc(shape, cx, cy, r_ring), (226, 210, 205))       # 유조직(옅음)
    for radius, n, size in ((265.0, 24, 13.0), (200.0, 16, 15.0)):   # 관다발(진하게 염색)
        for i in range(n):
            ang = 2 * math.pi * i / n + float(rng.uniform(-0.05, 0.05))
            _paint(img, _disc(shape, cx + radius * math.cos(ang), cy + radius * math.sin(ang), size), (140, 25, 60))
    _paint(img, _disc(shape, cx, cy, r_lumen), bg)                   # 속 빈 가운데(배경과 같은 색)
    obj = np.zeros(shape, dtype=bool)
    _stamp(obj, _disc(shape, cx, cy, r_out))
    hole = np.zeros(shape, dtype=bool)
    _stamp(hole, _disc(shape, cx, cy, r_lumen))
    obj &= ~hole
    truth = {
        "description": "합성: 밝은 배경의 염색 줄기 단면 1200 dpi(한 개. 진한 고리·관다발 + 옅은 유조직, 가운데 빈 곳). "
                       "SPEC 5.2 의 함정 장면",
        "recipe": "줄기 단면",
        "settings": {},
        "dpi": 1200,
        "n_objects": 1,
        "n_split_objects": 0,
        "n_excluded_edge": 0,
        "object_area_px": int(obj.sum()),
        "area_note": "단면 고리(유조직 + 염색 조직)의 픽셀 수. 가운데 빈 곳은 넣지 않음.",
    }
    return _noisy(img, rng, 2), truth


DEMO_IMAGES = [
    ("합성_현미_검정배경_600dpi.png", make_seed_scan),
    ("합성_잎_흰배경_300dpi.png", make_leaf_scan),
    ("합성_줄기단면_염색_1200dpi.png", make_stem_section),
]


def _png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def _add_png_dpi(path, dpi):
    """write_image 로 쓴 PNG 에 해상도(pHYs) 청크를 끼워 넣습니다(스캐너가 저장한 파일처럼)."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise RuntimeError("PNG 머리가 예상과 다릅니다: %s" % path)
    end = 8 + 8 + 13 + 4
    ppm = int(round(dpi / 0.0254))
    with open(path, "wb") as f:
        f.write(data[:end] + _png_chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1)) + data[end:])


def make_demo_inputs(folder=DEMO_DIR):
    """합성 시범 영상 세 장과 정답 파일을 folder 에 씁니다. 돌려주는 값: folder."""
    os.makedirs(folder, exist_ok=True)
    truth = {"note": "이 폴더의 영상은 모두 합성 영상입니다(실제 사진이 아닙니다). tools/phase3_qa.py 가 만들었습니다.",
             "images": {}}
    for name, maker in DEMO_IMAGES:
        rgb, info = maker()
        path = os.path.join(folder, name)
        write_image(path, rgb)
        _add_png_dpi(path, info["dpi"])
        truth["images"][name] = info
    with open(os.path.join(folder, TRUTH_FILE), "w", encoding="utf-8") as f:
        json.dump(truth, f, ensure_ascii=False, indent=2)
    return folder


# ---------------------------------------------------------------------------
# 표
# ---------------------------------------------------------------------------

def odd_points(n_objects, n_split, largest_area, image_area, object_area_sum=None, truth=None, notes=()):
    """'이상해 보이는 점' 목록(문장). 기계적으로 알 수 있는 것만 봅니다. 아무것도 고치지 않습니다."""
    out = []
    if n_objects == 0:
        out.append("물체 0개")
    if image_area > 0 and largest_area > LARGE_OBJECT_FRACTION * image_area:
        out.append("한 물체가 영상 넓이의 %.1f %%(30 %% 초과)" % (100.0 * largest_area / image_area))
    if n_objects > 0 and 2 * n_split >= n_objects:
        out.append("분리된 물체가 절반 이상(%d/%d)" % (n_split, n_objects))
    if truth:
        want = truth.get("n_objects")
        if want is not None and n_objects != want:
            out.append("합성 정답 %d개와 다름(%+d)" % (want, n_objects - want))
        want_split = truth.get("n_split_objects")
        if want_split is not None and n_split != want_split:
            out.append("분리로 생긴 물체가 합성 정답 %d개와 다름(%+d)" % (want_split, n_split - want_split))
        want_area = truth.get("object_area_px")
        if want_area and object_area_sum is not None:
            rel = (object_area_sum - want_area) / float(want_area)
            if abs(rel) > AREA_MISMATCH_FRACTION:
                out.append("물체 넓이 합이 합성 정답보다 %+.1f %%" % (100.0 * rel))
    for note in notes:
        if note:
            out.append(str(note))
    return out


def _dpi_text(dpi):
    """dpi((가로, 세로) 또는 숫자 하나)를 화면·표에 쓰는 글로. 소수 둘째 자리에서 반올림합니다. None 이면 '없음(px 단위)'."""
    if dpi is None:
        return "없음(px 단위)"
    if isinstance(dpi, numbers.Real):
        dpi = (dpi, dpi)
    x, y = dpi
    if math.isclose(x, y, rel_tol=1e-6):
        return "%g" % round(x, 2)
    return "%g×%g" % (round(x, 2), round(y, 2))


def check_dpi(value):
    """--dpi 값을 확인해 float 로 돌려줍니다. None 이면 None(주지 않음)입니다.

    숫자나 숫자 글('600', ' 1200 ', '6e2')을 받습니다. 0 이하, 숫자가 아닌 값('600dpi', 빈 글, True 등), 무한대·NaN
    이면 ValueError(DPI_ERROR: 무엇이 안 됐는지 + 할 일)입니다. 0보다 크지만 DPI_MIN~DPI_MAX 밖이면
    ValueError(DPI_RANGE_ERROR)입니다.
    """
    if value is None:
        return None
    number = None
    if isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            number = None
    elif isinstance(value, numbers.Real) and not isinstance(value, bool):
        number = float(value)
    if number is None or not math.isfinite(number) or number <= 0:
        raise ValueError(DPI_ERROR % (value,))
    if not DPI_MIN <= number <= DPI_MAX:
        raise ValueError(DPI_RANGE_ERROR % (value, int(DPI_MIN), int(DPI_MAX)))
    return number


def dpi_differs(file_dpi, dpi):
    """파일에 적힌 dpi((가로, 세로) 또는 None)가 dpi 와 다르면 True. 어느 한 축이라도 DPI_SAME_TOLERANCE 보다 크게
    다르면 다릅니다. 파일에 dpi 가 없으면(None) False 입니다."""
    if file_dpi is None:
        return False
    return any(abs(float(v) - float(dpi)) > DPI_SAME_TOLERANCE for v in file_dpi)


def choose_scale(file_dpi, dpi=None):
    """이 사진에 쓸 축척을 정합니다(--dpi 가 파일 값보다 먼저). 값을 바꾸거나 반올림하지 않습니다.

    file_dpi : read_dpi 가 읽은 (가로, 세로) dpi 또는 None. dpi : check_dpi 를 거친 --dpi 값 또는 None.
    돌려주는 값: {'mm_per_px': analyze_image 에 넘길 축척(mm/px) 또는 None, 'dpi_used': 쓴 dpi 또는 None,
                 'dpi_source': DPI_SOURCE_USER | DPI_SOURCE_FILE | DPI_SOURCE_NONE, 'file_dpi': file_dpi,
                 'dpi_differs': --dpi 와 파일 값이 다른가, 'note': 파일 dpi 를 축척에 쓰지 못한 까닭(없으면 '')}.
    """
    out = {"mm_per_px": None, "dpi_used": None, "dpi_source": DPI_SOURCE_NONE, "file_dpi": file_dpi,
           "dpi_differs": False, "note": ""}
    if dpi is not None:
        out.update(mm_per_px=mm_per_px_from_dpi(dpi), dpi_used=float(dpi), dpi_source=DPI_SOURCE_USER,
                   dpi_differs=dpi_differs(file_dpi, dpi))
    elif file_dpi is not None:
        try:
            out.update(mm_per_px=mm_per_px_from_dpi(file_dpi), dpi_used=float(file_dpi[0]),
                       dpi_source=DPI_SOURCE_FILE)
        except Exception as e:      # 가로·세로가 다르거나 0 등: 축척 없이(px 단위) 계속합니다(예전과 같음)
            out["note"] = "축척을 쓰지 않음(%s)" % (e,)
    return out


def dpi_record(choice):
    """표의 'dpi' 칸에 적는 글: 쓴 dpi 와 그 출처(choose_scale 의 결과). 결과 수치 열이 아니라 분석 조건 기록입니다.

    '600(사용자, 파일 72.01)'(--dpi 가 파일 값과 다름), '600(사용자)', '600(파일)',
    '300×600(파일, 축척에 쓰지 않음)'(파일 값을 쓰지 못함), '없음(px 단위)'.
    """
    source = choice["dpi_source"]
    if source == DPI_SOURCE_USER:
        if choice["dpi_differs"]:
            return "%s(%s, 파일 %s)" % (_dpi_text(choice["dpi_used"]), DPI_SOURCE_USER, _dpi_text(choice["file_dpi"]))
        return "%s(%s)" % (_dpi_text(choice["dpi_used"]), DPI_SOURCE_USER)
    if source == DPI_SOURCE_FILE:
        return "%s(%s)" % (_dpi_text(choice["file_dpi"]), DPI_SOURCE_FILE)
    if choice["file_dpi"] is not None:
        return "%s(%s, 축척에 쓰지 않음)" % (_dpi_text(choice["file_dpi"]), DPI_SOURCE_FILE)
    return _dpi_text(None)


# QA 그림의 '축척 없음' 주의 줄(이유 한 줄)입니다. plantimg.pipeline.NO_SCALE_BANNER 를 그대로 가져다 쓰므로
# (위의 import) 이 도구와 analyze_image 의 글이 언제나 같습니다. 'warnings' 키가 없는 예전 결과에서만 직접 씁니다.
# 예전 값은 영문 'NO SCALE - values in px' 였습니다(그때 draw_qa 는 ASCII 만 받았습니다).


def banner_lines(res):
    """analyze_image 결과에서 QA 그림 아래 흰 여백에 쓸 주의 줄(이유) 목록을 만듭니다. 쓸 줄이 없으면 None.

    - res 에 'warnings' 가 있으면: 경고마다의 'banner' 를 나온 순서대로, 같은 글은 한 번만 씁니다(앞뒤 빈칸은
      지우고 비교합니다). banner 가 비었거나 없는 경고는 건너뜁니다. 경고가 없으면(빈 목록) None 입니다.
    - 'warnings' 가 없는 예전 결과이면: 예전처럼 단위가 'px'(축척 없음)일 때만 [NO_SCALE_BANNER] 입니다.
    '주의' 라벨은 draw_qa 가 줄마다 붙이므로 여기서는 붙이지 않습니다.
    """
    warnings = res.get("warnings")
    if warnings is None:
        return [NO_SCALE_BANNER] if res.get("unit") == "px" else None
    out = []
    for w in warnings:
        text = w.get("banner") if isinstance(w, dict) else None
        if not isinstance(text, str):
            continue
        text = text.strip()
        if text and text not in out:
            out.append(text)
    return out or None


def warning_codes(res):
    """analyze_image 결과의 경고 code 목록(나온 순서, 같은 code 는 한 번). 'warnings' 가 없으면 빈 목록."""
    out = []
    for w in res.get("warnings") or ():
        code = w.get("code") if isinstance(w, dict) else None
        if code and code not in out:
            out.append(str(code))
    return out


def warning_name(code):
    """경고 code 의 한국어 짧은 이름(WARNING_NAMES). 없으면 code 그대로."""
    return WARNING_NAMES.get(code, str(code))


def warning_names(res):
    """analyze_image 결과의 경고 이름 목록(한국어 짧은 이름, 나온 순서, 같은 이름은 한 번). '알림'도 넣습니다.

    화면 표의 '주의' 칸에는 이것이 아니라 notice_names(알림을 뺀 이름)를 씁니다.
    """
    out = []
    for code in warning_codes(res):
        name = warning_name(code)
        if name not in out:
            out.append(name)
    return out


def is_alert(w):
    """경고 w 가 '알림'(ALERT_LABEL)인가: level 이 'info' 이고 banner 가 비었을 때(빈칸뿐이거나 None 포함)만 참입니다.

    사용자 결정 V-D1-01: 근거가 0 인 흐린 테두리 경고는 코어가 level 'info', banner '' 로 냅니다. QA 그림에 주의 줄을
    쓸지는 banner 로 정하고(banner_lines), 화면의 '알림'은 level 과 banner 를 함께 봅니다. level 만으로 정하지
    않습니다: 'no_scale'(축척 없음)은 level 'info' 이지만 banner 가 있어 '주의'입니다. level 이 없는 예전 결과나
    dict 가 아닌 것은 '알림'이 아닙니다(예전처럼 '주의').
    """
    if not isinstance(w, dict) or w.get("level") != "info":
        return False
    banner = w.get("banner")
    return not (isinstance(banner, str) and banner.strip())


def warning_label(w):
    """사진별 설명 줄의 라벨: '알림'(is_alert)이면 ALERT_LABEL, 아니면 NOTICE_LABEL('주의')."""
    return ALERT_LABEL if is_alert(w) else NOTICE_LABEL


def _names_where(res, keep):
    out = []
    for w in res.get("warnings") or ():
        if not isinstance(w, dict) or not w.get("code") or not keep(w):
            continue
        name = warning_name(str(w["code"]))
        if name not in out:
            out.append(name)
    return out


def notice_names(res):
    """화면 표의 '주의' 칸에 적을 이름(나온 순서, 같은 이름은 한 번): '알림'(is_alert)이 아닌 경고만입니다.

    예: 축척 없음(level 'info' + banner), 근거가 있는 흐린 테두리, 분리 의심. 근거가 0 인 흐린 테두리('알림')는
    넣지 않습니다(사용자 결정 V-D1-01). 같은 이름이 '주의'로도 나오면(범주가 둘이고 하나만 근거가 있음) 넣습니다.
    """
    return _names_where(res, lambda w: not is_alert(w))


def alert_names(res):
    """'알림'(is_alert)인 경고의 이름(나온 순서, 같은 이름은 한 번). 표에는 쓰지 않고 extra 에만 남깁니다."""
    return _names_where(res, is_alert)


def warning_text_lines(res):
    """표준 출력에 사진마다 적을 주의 설명 줄(들여쓰기 포함). 'warnings' 가 없거나 비었으면 빈 목록.

    꼴: '    주의 - <짧은 이름>: <message>' 와, 권고가 있으면 그 아래 '      권고: <advice>'.
    'no_scale'(축척 없음)은 그 다음(권고가 없으면 설명 줄 다음)에 이 도구에서 할 일 '      NO_SCALE_TOOL_HINT'
    (--dpi)를 한 줄 덧붙입니다. pipeline 의 권고는 화면·도구 어디서나 쓰이므로 이 도구의 선택지 이름이 없습니다.
    라벨은 warning_label 입니다: '알림'(level 'info' + 빈 banner, 사용자 결정 V-D1-01)이면 '    알림 - …', 그 밖은
    예전처럼 '    주의 - …'(축척 없음은 level 'info' 이지만 banner 가 있어 '주의').
    """
    lines = []
    for w in res.get("warnings") or ():
        if not isinstance(w, dict):
            continue
        lines.append("    %s - %s: %s" % (warning_label(w), warning_name(w.get("code", "")),
                                         str(w.get("message", "")).strip()))
        advice = str(w.get("advice") or "").strip()
        if advice:
            lines.append("      권고: %s" % advice)
        if w.get("code") == "no_scale":
            lines.append("      %s" % NO_SCALE_TOOL_HINT)
    return lines


def qa_file_names(paths):
    """사진 경로 목록에 대해 겹치지 않는 QA 그림 파일 이름 목록을 돌려줍니다(같은 순서).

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


def process_one(path, out_dir, recipe, settings, truth=None, qa_name=None, dpi=None):
    """사진 한 장을 처리해 QA 그림을 쓰고 표의 한 줄(dict)을 돌려줍니다. 돌려주는 값: (row, extra).

    qa_name: QA 그림 파일 이름. None 이면 <원본 이름>_QA.jpg 입니다(run 은 qa_file_names 로 정해 넘깁니다).
    dpi    : --dpi 값(None 이면 파일에 적힌 dpi). 주면 파일 값보다 먼저 씁니다(choose_scale). 잘못된 값은
             ValueError(check_dpi).
    QA 그림은 draw_qa(notice_area=QA_NOTICE_AREA) 로 그립니다(주의 줄은 사진 아래 흰 여백).
    """
    dpi = check_dpi(dpi)
    t0 = time.perf_counter()
    rgb = read_image(path)
    try:
        file_dpi = read_dpi(path)
    except Exception:              # 해상도 머리를 못 읽어도 px 단위로 계속합니다
        file_dpi = None
    choice = choose_scale(file_dpi, dpi)
    scale = choice["mm_per_px"]
    scale_note = choice["note"]
    t1 = time.perf_counter()
    res = analyze_image(rgb, auto=True, mm_per_px=scale, recipe=recipe, settings=settings)
    t_analysis = time.perf_counter() - t1
    banner = banner_lines(res)
    notice = {}
    qa = draw_qa(rgb, res["labels"], flags=res["objects"], excluded=res["excluded"], banner=banner,
                 notice_area=QA_NOTICE_AREA, info=notice)
    if qa_name is None:
        stem = os.path.splitext(os.path.basename(path))[0]
        qa_name = stem + "_QA.jpg"
    qa_path = os.path.join(out_dir, qa_name)
    write_image(qa_path, qa)
    elapsed = time.perf_counter() - t0

    objects = res["objects"]
    n = len(objects)
    n_split = sum(1 for o in objects if "split" in o["flags"])
    n_edge_flag = sum(1 for o in objects if "edge" in o["flags"])
    n_ex_edge = sum(1 for e in res["excluded"] if e["reason"] == "edge")
    n_ex_small = sum(1 for e in res["excluded"] if e["reason"] == "small")
    areas = [o["area_px"] for o in objects]
    h, w = rgb.shape[:2]
    notes = []
    if res["auto_info"] and res["auto_info"].get("note"):
        notes.append(res["auto_info"]["note"])
    if scale_note:
        notes.append(scale_note)
    if truth and truth.get("n_excluded_edge") is not None and n_ex_edge != truth["n_excluded_edge"]:
        notes.append("테두리에 닿아 뺀 물체가 합성 정답 %d개와 다름(%+d)"
                     % (truth["n_excluded_edge"], n_ex_edge - truth["n_excluded_edge"]))
    # 분석의 주의(경고)는 '이상해 보이는 점'(CSV 에도 쓰는 칸)에 넣지 않고 화면의 '주의' 칸에만 둡니다.
    # '주의' 칸에는 '알림'(근거가 0 인 경고, 사용자 결정 V-D1-01)을 빼고 적습니다(notice_names).
    codes = warning_codes(res)
    names = warning_names(res)
    shown = notice_names(res)
    odd = odd_points(n, n_split, max(areas) if areas else 0, h * w,
                     object_area_sum=int(sum(areas)), truth=truth, notes=notes)
    row = {
        "파일": os.path.basename(path),
        "합성 여부": "합성" if truth is not None else "아니오",
        "레시피": recipe + (" + 분리" if settings.get("split") else ""),
        "크기(px)": "%d×%d" % (w, h),
        "dpi": dpi_record(choice),             # 쓴 dpi 와 출처(사용자·파일·없음). 분석 조건 기록
        "물체 수": n,
        "분리로 생긴 물체 수": n_split,
        EXCLUDED_COLUMN: "%d(%s %d, %s %d)" % (n_ex_edge + n_ex_small, EXCLUDED_TAGS["edge"], n_ex_edge,
                                               EXCLUDED_TAGS["small"], n_ex_small),
        "걸린 시간(초)": "%.2f" % elapsed,
        "분석만(초)": "%.2f" % t_analysis,
        "이상해 보이는 점": "; ".join(odd) if odd else "",
        NOTICE_COLUMN: ", ".join(shown),        # 화면의 표에만 씁니다(CSV 에는 쓰지 않음). '알림'은 빼고
    }
    extra = {
        "qa_path": qa_path,
        "edge_flagged": n_edge_flag,
        "threshold": res["auto_info"].get("threshold") if res["auto_info"] else None,
        "object_area_sum": int(sum(areas)),
        "unit": res["unit"],
        "banner": banner,
        "warning_codes": codes,
        "warning_names": names,                 # 모든 경고의 이름('알림' 포함)
        "notice_names": shown,                  # 표의 '주의' 칸에 적은 이름('알림' 뺌)
        "alert_names": alert_names(res),        # '알림'의 이름(사진별 설명 줄에서만 '알림 - …')
        "warning_lines": warning_text_lines(res),
        "split_suspect": sum(1 for o in objects if SUSPECT_FLAG in o.get("flags", ())),
        # 축척 기록(어떤 dpi 를 썼는지). 표에는 'dpi' 칸(dpi_record)으로 적습니다.
        "dpi_source": choice["dpi_source"],
        "dpi_used": choice["dpi_used"],
        "file_dpi": choice["file_dpi"],
        "mm_per_px": scale,
        "dpi_differs": choice["dpi_differs"],
        # QA 그림의 안내 배치(draw_qa(info=...) 그대로). notice_height = 사진 아래 여백 높이(px)
        "qa_shape": tuple(int(v) for v in qa.shape),
        "notice_height": notice.get("notice_height", 0),
        "notice_drawn": notice.get("notice_drawn", True),
        "notice_rows": list(notice.get("notice_rows", [])),
        "pills_unplaced": list(notice.get("pills_unplaced", [])),
    }
    return row, extra


def unplaced_pill_counts(unplaced):
    """draw_qa 가 빈자리가 없어 그리지 않은 알약 글 목록(info['pills_unplaced'])을 종류별로 셉니다.

    돌려주는 값: {'numbers': 번호 알약 수, 'tags': [(이유 글, 수)], 'others': [(글, 수)]}.
    - 번호 알약: 숫자만이거나 숫자 뒤에 표시 글자(MARK_PRIORITY: 분리 의심 '?', 모양 다름 '△', 싸라기 의심 '싸',
      주의 '!') 하나가 붙은 글(plantimg.qa 가 str(번호) + 표시로 만듭니다).
    - 이유 알약: 뺀 물체의 이유 글(EXCLUDED_TAGS 의 값 '테두리'·'작음'). EXCLUDED_TAGS 순서로, 빠진 것만 적습니다.
    - 그 밖의 글: 처음 나온 순서로 적습니다(번호 없이 그린 '!'·'?' 등).
    """
    tag_texts = list(EXCLUDED_TAGS.values())
    numbers_n = 0
    tags, others = {}, {}
    for text in unplaced or ():
        text = str(text)
        core = text[:-1] if text[-1:] in MARK_PRIORITY else text
        if core and core.isascii() and core.isdigit():
            numbers_n += 1
        elif text in tag_texts:
            tags[text] = tags.get(text, 0) + 1
        else:
            others[text] = others.get(text, 0) + 1
    return {
        "numbers": numbers_n,
        "tags": [(t, tags[t]) for t in tag_texts if t in tags],
        "others": list(others.items()),
    }


def _count_text(pairs):
    """[(글, 수)] → "'테두리' 1개, '작음' 2개"."""
    return ", ".join("'%s' %d개" % (text, n) for text, n in pairs)


def unplaced_pill_lines(unplaced):
    """빈자리가 없어 그리지 못한 알약(draw_qa 의 info['pills_unplaced'])을 화면에 알리는 줄 목록(들여쓰기 포함).

    빠진 알약이 없으면 빈 목록입니다. 종류마다 한 줄이고, 빠진 종류만 씁니다(unplaced_pill_counts).
    - 번호 알약: PILLS_UNPLACED_NUMBER_NOTE(번호 알약 N개. 결과표의 번호는 그대로).
    - 뺀 물체의 이유 알약: PILLS_UNPLACED_TAG_NOTE("'테두리' M개, '작음' L개". 이유별 수는 표의 '뺀 물체 수' 칸).
    - 그 밖의 알약: PILLS_UNPLACED_OTHER_NOTE.
    뺀 물체의 이유 알약만 빠졌을 때 '번호 알약'이라고 적지 않습니다(검증 지적 TOOL-R3-1).
    """
    counts = unplaced_pill_counts(unplaced)
    lines = []
    if counts["numbers"]:
        lines.append(PILLS_UNPLACED_NUMBER_NOTE % counts["numbers"])
    if counts["tags"]:
        lines.append(PILLS_UNPLACED_TAG_NOTE % (_count_text(counts["tags"]), EXCLUDED_COLUMN))
    if counts["others"]:
        lines.append(PILLS_UNPLACED_OTHER_NOTE % _count_text(counts["others"]))
    return lines


def _encodable(text, encodings):
    """text 가 encodings 의 글자표 모두로 인코딩되면 True."""
    for enc in encodings:
        try:
            text.encode(enc)
        except UnicodeError:
            return False
    return True


def _console_convert(text, encoding=None):
    """console_text 의 본체. (바꾼 글, '?' 로 바꾼 글자 수)를 돌려줍니다."""
    text = unicodedata.normalize("NFC", str(text))
    encodings = [CONSOLE_ENCODING]
    if isinstance(encoding, str) and encoding:
        try:
            name = codecs.lookup(encoding).name
        except LookupError:            # 알 수 없는 글자표 이름이면 cp949 기준만 씁니다
            name = None
        if name and name != codecs.lookup(CONSOLE_ENCODING).name:
            encodings.append(name)
    if _encodable(text, encodings):
        return text, 0
    out = []
    replaced = 0
    for ch in text:
        if _encodable(ch, encodings):
            out.append(ch)
        else:
            out.append(CONSOLE_REPLACEMENT)
            replaced += 1
    return "".join(out), replaced


def console_text(text, encoding=None):
    """표준 출력(화면)에 쓸 글을 만듭니다. cp949(CONSOLE_ENCODING)로 인코딩되지 않는 글자는 '?' 로 바꿉니다.

    - encoding: 내보낼 곳(stream)의 글자표 이름. 주면 그 글자표로 인코딩되지 않는 글자도 '?' 로 바꿉니다
      (알 수 없는 이름이면 무시합니다).
    - 맥에서 온 파일 이름처럼 한글 자모가 풀어진 글(NFD)은 먼저 합칩니다(NFC). 그래서 '?' 로 바뀌지 않습니다.
    - 화면에 쓰는 글만 바꿉니다. 파일 경로, CSV 의 '파일' 칸, QA 그림 파일 이름에는 쓰지 않습니다.
    """
    return _console_convert(text, encoding)[0]


def format_table(rows):
    """표준 출력(화면)에 낼 마크다운 표 문자열. 열은 TABLE_COLUMNS(CSV 의 COLUMNS + '주의')입니다."""
    lines = ["| " + " | ".join(TABLE_COLUMNS) + " |", "|" + "---|" * len(TABLE_COLUMNS)]
    for r in rows:
        lines.append("| " + " | ".join(str(r.get(c, "")).replace("|", "\\|") for c in TABLE_COLUMNS) + " |")
    return "\n".join(lines)


def write_summary_csv(path, rows):
    """QA 요약표를 CSV(utf-8-sig)로 씁니다. 열은 COLUMNS 뿐이고 '주의' 칸은 쓰지 않습니다(DESIGN 6·11장)."""
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for r in rows:
            writer.writerow({c: r[c] for c in COLUMNS})


def _is_inside(child, parent):
    child = os.path.realpath(child)
    parent = os.path.realpath(parent)
    return child == parent or child.startswith(parent.rstrip(os.sep) + os.sep)


def list_images(folder):
    names = sorted(n for n in os.listdir(folder)
                   if os.path.splitext(n)[1].lower() in IMAGE_EXTENSIONS
                   and os.path.isfile(os.path.join(folder, n)))
    return [os.path.join(folder, n) for n in names]


def legend_lines(alerts=False):
    """표준 출력에 낼 'QA 그림 읽는 법' 줄 목록. 그림 규칙(docs/DESIGN.md 2.4, plantimg.qa)과 같은 말을 씁니다.

    alerts: 이번 실행의 사진별 설명 줄에 '알림'(is_alert)이 하나라도 있었는가. 참일 때만 '알림'의 뜻 줄
            (ALERT_LEGEND)을 마지막 줄 바로 앞에 넣습니다(검증 VI-05: '알림'이 없는 실행(시범 세 장 등)에서는 화면에
            없는 라벨을 설명하지 않게). 기본은 거짓입니다. 다른 줄과 순서는 alerts 와 상관없이 같습니다.
    """
    fold = NOTICE_FOLD.replace("%d", "N")
    lines = [
        "QA 그림 읽는 법",
        "  - 흰 실선(바깥에 검은 선): 잰 물체입니다. 알약 안 숫자는 물체 번호이고 결과표의 번호와 같습니다.",
        "  - 흰·검 점선 + 번호 옆 '%s': 주의 물체입니다. 붙은 물체를 나눠 생긴 물체이거나 영상 테두리에 닿은 "
        "물체입니다." % CAUTION_MARK,
        "  - 흰·검 점선 + 번호 옆 '%s': 분리 의심입니다. 덩어리 가운데에 생긴 낟알 아닌 조각이거나 사방이 다른 "
        "낟알에 둘러싸인 낟알일 수 있습니다. 그림을 보고 판단해 주십시오. '%s' 알약은 물체 안에 들어가면 물체 안에 "
        "놓입니다. 들어가지 않으면 분리선과 이웃 낟알을 가리지 않는 곳에 놓습니다. 제 물체 곁에 그런 자리가 없으면 "
        "가까운 빈 배경에 놓고, 곧은 흰 선(바깥에 검은 선)이 알약에서 제 물체 안까지 이어집니다. 이 선은 물체 윤곽이 아닙니다. 빈 배경에도 자리가 "
        "없을 때만 글자를 줄여 물체 안, 물체 가장자리나 바로 곁에 둡니다." % (SUSPECT_MARK, SUSPECT_MARK),
        "  - 번호 옆 '%s'·'%s': 뺄 물체 후보입니다(윤곽은 그대로). '%s'는 다른 물체와 모양이 다른 물체(붙은 낟알이거나 "
        "낟알이 아닌 물체), '%s'는 싸라기(깨진 낟알)로 보이는 짧은 물체입니다. 한 물체에는 '%s' 가운데 앞의 것 "
        "하나만 붙습니다." % (ODD_MARK, SHORT_MARK, ODD_MARK, SHORT_MARK, "'·'".join(MARK_PRIORITY)),
        "  - 가는 점선 상자 + '%s'·'%s': 뺀 물체입니다(재지 않음). '%s'는 영상 테두리에 닿아서 뺐습니다. '%s'은 "
        "최소 면적보다 작아서 뺐습니다." % (EXCLUDED_TAGS["edge"], EXCLUDED_TAGS["small"], EXCLUDED_TAGS["edge"],
                                        EXCLUDED_TAGS["small"]),
        "  - 작은 물체이거나 번호가 몰린 곳에서는 번호 알약이 물체 밖 가까이(알약 높이의 %g배 안)에 놓일 수 "
        "있습니다. 이때 물체와 잇는 선(지시선)은 없습니다(지시선은 분리 의심 '%s' 알약에만 씁니다)." % (PILL_MOVE_MAX, SUSPECT_MARK),
        "  - 사진 아래 흰 여백: 줄마다 '%s' 라벨과 이유 한 줄입니다. 범주 지도를 그리면 그 아래에 표본색 네모와 "
        "범주 이름이 붙습니다. 주의가 없는 사진에는 여백이 없습니다." % NOTICE_LABEL,
        "  - " + STRIP_MARGIN_NOTE,                       # 검증 R3C-02(동작은 그대로)
        "  - 주의 줄이 %d개보다 많으면 마지막 줄 '%s'에 그림에 쓰지 못한 주의 수를 적습니다. 내용은 위의 사진별 "
        "주의 설명에 있습니다." % (NOTICE_BELOW_MAX_CAUTIONS, fold),
        "  - 값은 그림과 상관없이 잰 그대로입니다. 주의 표시는 값을 바꾸지 않습니다.",
    ]
    if alerts:
        lines.insert(len(lines) - 1, ALERT_LEGEND)
    return lines


def run(input_dir=None, out_dir=DEFAULT_OUT, recipe="종자", split=True, stream=None, dpi=None):
    """표를 만들고 (rows, failures) 를 돌려줍니다. stream 이 있으면 진행 상황과 표를 씁니다.

    stream 에 쓰는 글은 모두 console_text 를 거칩니다(cp949 로 인코딩되지 않는 글자는 '?'). 그래서 파일 이름에
    이모지가 있어도 cp949 표준 출력에서 멈추지 않습니다(검증 지적 V-03). rows 와 CSV 는 원래 이름 그대로입니다.
    dpi: --dpi 값(숫자나 숫자 글). 주면 모든 사진에 mm/px = 25.4 / dpi 를 씁니다(파일에 적힌 dpi 보다 먼저).
         잘못된 값이면 아무것도 쓰기 전에 SystemExit(DPI_ERROR: 무엇이 안 됐는지 + 할 일)로 멈춥니다.
    """
    try:
        dpi = check_dpi(dpi)
    except ValueError as e:
        raise SystemExit(console_text(str(e)))
    stream = stream if stream is not None else sys.stdout
    encoding = getattr(stream, "encoding", None)
    replaced = [0]

    def say(text=""):
        line, n = _console_convert(text, encoding)
        replaced[0] += n
        print(line, file=stream)

    made_demo = False
    if input_dir is None:
        samples = os.path.join(ROOT, "samples")
        if os.path.isdir(samples):
            input_dir = samples
        else:
            input_dir = make_demo_inputs(DEMO_DIR)
            made_demo = True
    if not os.path.isdir(input_dir):
        raise SystemExit(console_text("입력 폴더가 없습니다: %s. 폴더 경로를 확인해 주십시오." % input_dir))
    if _is_inside(out_dir, input_dir):
        raise SystemExit(console_text("결과 폴더(%s)가 입력 폴더 안에 있습니다. 입력 폴더에는 아무것도 쓰지 "
                                      "않으므로 다른 곳을 주십시오." % out_dir))
    truth_all = {}
    truth_path = os.path.join(input_dir, TRUTH_FILE)
    if os.path.isfile(truth_path):
        with open(truth_path, encoding="utf-8") as f:
            truth_all = json.load(f).get("images", {})

    os.makedirs(out_dir, exist_ok=True)
    if made_demo:
        say("samples/ 가 없어 합성 시범 영상 세 장을 만들었습니다(실제 사진이 아닙니다): %s" % input_dir)
    say("입력: %s" % input_dir)
    say("결과: %s" % out_dir)
    say("분리 방식: 자동 임계값(Otsu, 배경색은 영상 가장자리에서 추정). 사용자 표본색이 없어서입니다.")
    if dpi is not None:
        say("축척: --dpi로 준 %s dpi를 모든 사진에 씁니다(%.6g mm/px). 사진 파일에 적힌 dpi보다 이 값을 먼저 "
            "씁니다." % (_dpi_text(dpi), mm_per_px_from_dpi(dpi)))
    else:
        say("축척: 사진 파일에 적힌 dpi를 씁니다. dpi가 없는 사진은 px 단위로 냅니다.")

    rows, failures = [], []
    any_alert = False                  # 사진별 설명 줄에 '알림'이 하나라도 있었는가(범례의 ALERT_LEGEND, 검증 VI-05)
    paths = list_images(input_dir)
    if not paths:
        say(NO_IMAGES_NOTE)
    for path, qa_name in zip(paths, qa_file_names(paths)):
        name = os.path.basename(path)
        truth = truth_all.get(name)
        if truth is not None:
            r_name = truth.get("recipe", recipe)
            settings = dict(truth.get("settings", {}))
        else:
            r_name = recipe
            settings = {"split": bool(split)} if r_name == "종자" else {}
        try:
            row, extra = process_one(path, out_dir, r_name, settings, truth, qa_name=qa_name, dpi=dpi)
        except Exception as e:  # 한 장이 실패해도 나머지를 계속합니다
            failures.append((name, "%s: %s" % (type(e).__name__, e)))
            traceback.print_exc(file=sys.stderr)
            continue
        rows.append(row)
        detail = ""
        if extra.get("dpi_differs"):          # --dpi 와 파일에 적힌 dpi 가 다르면 둘 다 적습니다
            detail = ", --dpi %s 사용, 파일에 적힌 dpi %s" % (_dpi_text(extra["dpi_used"]),
                                                          _dpi_text(extra["file_dpi"]))
        say("  %s → %s (물체 %s개, %s초%s)" % (name, os.path.basename(extra["qa_path"]), row["물체 수"],
                                            row["걸린 시간(초)"], detail))
        if not extra.get("notice_drawn", True):
            say(NOTICE_NOT_DRAWN_NOTE)
        for line in unplaced_pill_lines(extra.get("pills_unplaced")):    # 번호 알약과 뺀 물체의 이유 알약을 나눠 셈
            say(line)
        for line in extra["warning_lines"]:
            say(line)
        if extra.get("alert_names"):
            any_alert = True

    csv_path = os.path.join(out_dir, SUMMARY_FILE)
    write_summary_csv(csv_path, rows)
    say()
    if any(r["합성 여부"] == "합성" for r in rows):
        say("※ '합성' 표시 줄은 프로그램이 만든 합성 영상입니다. 실제 사진의 결과가 아닙니다.")
    say(SUMMARY_TABLE_NOTE)                    # 표 머리 바로 위(V-06): 결과표가 아니라 QA 점검 기록
    say(format_table(rows))
    say()
    for line in legend_lines(alerts=any_alert):
        say(line)
    say("걸린 시간(초) = 읽기부터 QA 그림 저장까지, 분석만(초) = analyze_image(분류·분리·계측).")
    say("'%s' 칸은 화면에만 보입니다. 표 파일(CSV)에는 쓰지 않습니다." % NOTICE_COLUMN)
    say("표: %s" % csv_path)
    if failures:
        say()
        say("실패한 사진 %d장(QA 그림을 만들지 못했습니다):" % len(failures))
        for name, msg in failures:
            say("  - %s: %s" % (name, msg))
        say("사진 파일이 그림 프로그램에서 열리는지 확인한 뒤 다시 돌려 주십시오.")
    if replaced[0]:
        say()
        say(CONSOLE_REPLACED_NOTE)
    return rows, failures


def main(argv=None):
    parser = argparse.ArgumentParser(description="사진마다 물체 분리 QA 그림과 물체 수·걸린 시간 표를 만듭니다(Phase 3).")
    parser.add_argument("input", nargs="?", default=None,
                        help="입력 폴더. 주지 않으면 samples/, 없으면 합성 시범 영상을 만들어 씁니다.")
    parser.add_argument("--out", default=DEFAULT_OUT, help="결과 폴더(기본 results/phase3_QA).")
    parser.add_argument("--recipe", default="종자", choices=["종자", "잎", "줄기 단면"],
                        help="정답 파일이 없는 사진에 쓸 레시피(기본 종자).")
    parser.add_argument("--no-split", action="store_true", help="종자 레시피에서 붙은 물체 분리를 끕니다.")
    parser.add_argument("--dpi", default=None, metavar="DPI",
                        help="모든 사진에 쓸 스캔 해상도(0보다 큰 숫자, 예: 600). 주면 mm/px = 25.4/dpi 로 길이·면적을 "
                             "mm 단위로 냅니다. 사진 파일에 적힌 dpi보다 먼저 씁니다(스캐너가 72·96 dpi를 잘못 적는 "
                             "경우가 있습니다). 파일에 적힌 값과 다르면 진행 줄에 둘 다 적습니다. 쓴 값과 출처는 "
                             "표의 'dpi' 칸에 적습니다. 주지 않으면 파일에 적힌 dpi를 씁니다. 파일에도 없으면 "
                             "px 단위로 냅니다.")
    args = parser.parse_args(argv)
    _, failures = run(args.input, args.out, args.recipe, not args.no_split, dpi=args.dpi)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
