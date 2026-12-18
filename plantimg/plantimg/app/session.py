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
순서와 무관한 설정 맞추기(PHASE4_PLAN 24장. 있던 답의 꼴은 그대로이고 열쇠만 보탭니다)
    사진 정보(GET /api/images/<id> 와 409 답의 'state')에 열쇠 'sync' 하나를 보탭니다(_sync_view). 화면은 이 '사실'로만
    받지 않은 변경을 지우거나 되돌립니다.
    - 'rev': 사진 상태의 번호. 실행 전체에서 하나씩 커지는 수(_REV). 판 번호(version)나 기다리는 요청(pending)이 바뀔 때마다
      (ImageState 의 property 가 대입마다 올림), 읽기 작업이 읽은 값(sha256 등)을 바꿀 때, 목록에서 빼거나 다시 열 때 오릅니다.
      사진 정보 가운데 rev 없이 바뀌는 열쇠는 'loaded'·'current'·'levels' 셋뿐입니다.
    - 'opened': 열기 번호. 사진을 열 때마다(처음 열기·뺀 사진 다시 열기) 실행 전체에서 하나씩 커지는 수(_OPENED).
    - 'pending': 기다리는 요청의 보기(설정·축척과 그 표시값, 'scale_changed', 'warnings', 'acks', 'since', 'by') 또는 None.
    - 'applied': 마지막으로 끝난 분석이 쥐고 있던 화면별 번호. 'seen': 받아들인 분석 요청 번호 가운데 화면별 가장 큰 것.
    - 'fails': 오류로 버려진 작업(최근 SYNC_FAILS_KEEP 개). 'done': 마지막으로 끝난 분석.
    분석 요청 본문의 선택 값 'client'(화면 이름, 1~64자)·'seq'(0 이상의 정수)가 둘 다 맞으면 'seq' 가 그 화면의 'seen' 보다 작은
    요청을 409 'stale_request' 로 거절합니다(판 번호를 본 뒤). 분석·축척 요청 본문의 선택 값 'opened' 가 정수이고 지금 열기
    번호와 다르면(목록에서 빼기 전에 떠난 요청이 다시 연 뒤에 닿음) 판 번호보다 먼저 409 'stale_request' 로 거절합니다.
    선택 값이 없거나 꼴이 맞지 않으면 지금과 똑같이 동작합니다(옛 화면·시험 도구). 화면 이름은 사진마다 SYNC_NAMES_KEEP 개까지
    간직합니다(가장 오래 쓰지 않은 이름부터 버림).
    [재수정 5차 P1] 줄 명령(편집·되돌리기·다시 하기·축척)에 화면 이름 'client' 가 있으면 판 번호(base_version)를 보지 않고 서버의
    기록으로 정합니다: 그 화면이 이 사진에 마지막으로 맞닿은 뒤(읽기 요청, 받아들여지거나 'other_changed' 로 거절된 줄 명령) 다른
    화면(또는 이름 없는 요청, 다른 화면이 함께 실은 분석 작업)이 판을 올렸으면 409 'other_changed'(최신 상태를 함께. 이 답으로
    맞닿음). 화면이 그 바뀜을 보았는지(답이 화면에 닿은 차례)와 상관없이 같은 답이 되게 하려는 것입니다(R3-06·R4-05). 이름이
    없으면 예전처럼 판 번호를 봅니다. 파일 쪽 판 올림(읽기·해상도)은 누구의 바꿈으로도 치지 않습니다.
"""

import collections
import copy
import datetime
import functools
import itertools
import math
import os
import threading
import warnings

from . import engine
from .jobs import JobError, JobQueue, Superseded, describe_error, is_memory_error
from .paths import DEFAULT_RESULTS_DIR, EMPTY_TEXT_ADVICE, EMPTY_TEXT_MESSAGE, HOLDS_RESULTS_ADVICE, \
    collect_images, open_pasted, same_file_key, sha256_file
from .store import pack_labels, unpack_labels
from .viewer import (
    TILE_SIZE,
    build_pyramid,
    encode_outlines,
    object_geometry,
    pyramid_info,
    pyramid_shapes,
    tile_jpeg,
)
from .winconsole import available_memory_bytes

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
    "SYNC_FAILS_KEEP",
    "SYNC_NAMES_KEEP",
]

HISTORY_LIMIT = 100               # 사진마다 되돌리기 기록 단계 수(계획 4장)
SYNC_FAILS_KEEP = 8               # 사진마다 간직하는 '오류로 버려진 작업'(sync.fails) 수(PHASE4_PLAN 24장)
SYNC_NAMES_KEEP = 16              # 사진마다 간직하는 화면 이름(sync.seen·applied) 수. 넘치면 가장 오래 쓰지 않은 것부터 버림
SYNC_CLIENTS_KEEP = 64            # 세션이 아는 화면 이름(재수정 5차 P1) 수. 넘치면 가장 오래 쓰지 않은 것부터 버림
EXPORT_RESERVE_KEEP = 16          # [재수정 6차] 기다리는 내보내기 예약 수. 넘치면 가장 옛 예약을 오류로 끝냄
SYNC_NAME_MAX = 64                # 화면 이름(본문의 'client')의 최대 글자 수
# 사진 상태 번호(rev)와 열기 번호(opened). 실행 전체에서 하나씩 커집니다(Session 의 잠금 안에서만 부릅니다)
_REV = itertools.count(1)
_OPENED = itertools.count(1)
_REJ = itertools.count(1)          # [재수정 7차] 축척 요청 거절에 매기는 번호('srej:번호'. _unseen_reject)
ARCHIVE_LIMIT = 10                # 사진마다 분석 결과 보관본 수(계획 4장)
# 분석 전 메모리 어림(계획 3장 '메모리'). Phase 3 기록: 9900×14000(1억 3860만 픽셀) 전체 흐름 최대 약 1.7 GB
# → 픽셀당 약 12.3 바이트. 올려서 13 바이트로 어림합니다. '주의'를 띄울지만 정하고 분석을 막지 않습니다.
MEMORY_BYTES_PER_PIXEL = 13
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
    # 재수정 5차 P1: 다른 창이 이 사진을 바꾼 뒤 이 창의 첫 줄 명령(서버 기록으로 정함)
    "other_changed": ("다른 창에서 이 사진을 바꿔 요청을 받지 않았습니다.", "바뀐 화면을 확인한 뒤 다시 해 주십시오."),
    "no_version": ("요청에 판 번호가 없습니다.", "화면을 새로 고쳐 주십시오."),
    "busy": ("분석이 끝나지 않아 받지 않았습니다.", "분석이 끝난 뒤 다시 해 주십시오."),
    # 검증 U-09: 읽는 중인 사진은 목록에서 빼지 않습니다(읽기가 끝나면 그 사진이 지금 보는 사진이 되기 때문입니다).
    "busy_load": ("사진을 읽는 중이라 받지 않았습니다.", "읽기가 끝난 뒤 다시 해 주십시오."),
    "not_analyzed": ("이 사진은 아직 분석하지 않았습니다.", "분석을 눌러 주십시오."),
    "not_loaded": ("이 사진은 아직 화면에 준비되지 않았습니다.", "목록에서 사진을 다시 눌러 주십시오."),
    "unknown_label": ("없는 물체 번호가 있습니다.", "화면을 새로 고쳐 주십시오."),
    "bad_labels": ("물체 번호 목록을 읽지 못했습니다.", "화면을 새로 고쳐 주십시오."),
    # [재수정 6차] 내보내기 예약·cap 본문의 hold·seqs·cur·ok_job·abort 가 맞지 않음(server.py ERRORS 와 같은 글)
    "bad_request": ("요청 내용을 읽지 못했습니다.", "화면을 새로 고쳐 주십시오."),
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
    "unknown_export": ("이 내보내기 기록을 찾지 못했습니다.", "다시 내보낸 뒤 폴더 열기를 눌러 주십시오."),
    "empty_text": (EMPTY_TEXT_MESSAGE, EMPTY_TEXT_ADVICE),
    "bad_paths": ("경로 목록을 읽지 못했습니다.", "파일이나 폴더 경로를 붙여 넣어 주십시오."),
    "stale_left_out": ("설정이나 축척이 바뀌어 다시 분석해야 합니다.", "이 사진을 다시 분석한 뒤 내보내 주십시오."),
    "not_analyzed_left_out": ("아직 분석하지 않았습니다.", "이 사진을 분석한 뒤 내보내 주십시오."),
    "no_images": ("내보낼 사진이 없습니다.", "사진을 분석한 뒤 내보내 주십시오."),
    "busy_left_out": ("분석이 끝나지 않았습니다.", "분석이 끝난 뒤 내보내 주십시오."),
    # 재수정 6차: 내보내기를 누를 때 기다리던 분석(보던 사진이 아닌 사진)이 오류로 끝나 그 사진을 뺌
    # 순서와 무관한 설정 맞추기(PHASE4_PLAN 24장): 같은 화면의 더 새 분석 요청을 이미 받았거나, 목록에서 빼기 전에 떠난
    # 요청이 다시 연 뒤에 닿음. 화면은 이 글을 보이지 않습니다(더 새 요청이 다 실어 감).
    "stale_request": ("더 새 요청을 이미 받았습니다.", "그대로 두시면 됩니다."),
    # 재수정 7차: 편집(물체 빼기·되살리기)을 누를 때 보던 분석이 서버에서 바뀜(물체 번호가 다른 물체일 수 있음)
    "edit_stale": ("누른 뒤에 분석이 바뀌어 물체 편집을 받지 않았습니다.", "바뀐 표를 확인한 뒤 다시 골라 주십시오."),
    # [재수정 6차] 내보내기 예약: [내보내기]를 누르기 전에 걸어 둔 작업이 오류로 끝나 내보내지 않음(화면의 '이어 내보내기를
    # 그만둠' 글과 같은 뜻), 화면이 그만둠(받지 않은 변경·오류 글), 예약이 너무 많이 쌓여 옛 것을 그만둠
    "export_chain": ("앞서 누른 작업이 오류로 끝나 내보내지 않았습니다.", "오류를 확인한 뒤 다시 내보내 주십시오."),
    "export_stopped": ("내보내기를 그만두었습니다.", "화면의 안내를 확인한 뒤 다시 내보내 주십시오."),
    "export_crowded": ("기다리는 내보내기가 너무 많아 앞의 것을 그만두었습니다.", "앞 작업이 끝난 뒤 다시 내보내 주십시오."),
}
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
# 화면에는 QA 그림이 없습니다(QA 그림은 내보낸 결과 폴더에 있습니다). 엔진의 권고 가운데 'QA 그림에서 확인'으로
# 시작하는 것은 화면에서 따라 할 수 있는 글로 바꿔 보냅니다(검증 D-04). 엔진의 글과 내보낸 파일의 글은 그대로입니다.
SCREEN_ADVICE = {
    "split_suspect": ("사진에서 번호 옆 ? 물체를 확인해 주십시오. 낟알이 아니면 빼 주십시오. "
                      "값은 보정하지 않고 ImageJ와 같이 한 물체로 두었습니다."),
}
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
# 파일에 적힌 dpi 가 범위 밖이라 쓰지 않았을 때의 '주의'(열 때. 축척 없음으로 둡니다)
FILE_DPI_RANGE_TEXT = "파일에 적힌 dpi(%s)가 쓸 수 있는 범위(" + _DPI_RANGE_WORDS + ") 밖이라 쓰지 않았습니다."
FILE_DPI_RANGE_BANNER = "파일의 dpi가 쓸 수 있는 범위 밖입니다"
# EXIF 후보 '알림'(검증 V4-06: 조사가 숫자 읽기에 따라 바뀌지 않게 '…은 N입니다' 꼴)
EXIF_DPI_TEXT = "EXIF에 적힌 dpi는 %g입니다."
EXIF_DPI_ADVICE = "스캔한 dpi와 같을 때만 이 값을 써 주십시오."
EXIF_DPI_DEFAULT_ADVICE = "72·96 dpi는 흔한 기본값이라 스캔한 dpi와 같은지 확인해 주십시오."
DPI_DEFAULT_TEXT = "파일의 dpi가 %d입니다."
DPI_DEFAULT_ADVICE = "스캔한 dpi가 맞는지 확인해 주십시오."
# 읽기 알림(화면용 짧은 글). 엔진(plantimg.io)의 글은 details['engine_text'] 와 분석 조건에만 남깁니다(검증 V4-06).
READ_NOTE_TEXTS = (
    ("16비트 값을", "16비트 사진을 8비트로 줄여 읽었습니다."),
    ("알파(투명도) 채널을 버리고", "투명도 정보를 버리고 저장된 색을 그대로 읽었습니다."),
)
READ_NOTE_OTHER = "읽으면서 값이 달라지는 변환을 했습니다."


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

def _file_info(res):
    if res is None:
        return None
    return {k: copy.deepcopy(res.get(k)) for k in ("dpi", "format", "source", "raw", "raw_unit", "note", "exif_dpi")}


def _base_scale(file_info):
    raw = file_info.get("raw") if file_info else None
    raw_unit = file_info.get("raw_unit") if file_info else None
    return {"method": "none", "from": "none", "mm_per_px": None, "dpi": None, "source": "없음",
            "raw": list(raw) if isinstance(raw, (list, tuple)) else raw, "raw_unit": raw_unit,
            "points": None, "real_length_mm": None, "unit": "px", "file": file_info}


def initial_scale(file_info):
    """파일에 적힌 해상도로 처음 축척을 정합니다(계획 7장: 파일 dpi 를 그대로 쓰고 화면에 보임).

    dpi 가 없거나 가로·세로가 다르면 축척 없음(px)으로 둡니다. 가로·세로가 다를 때 평균 내지 않습니다.
    dpi 가 쓸 수 있는 범위(DPI_MIN~DPI_MAX) 밖이어도 축척 없음으로 두고, scale_warnings 가 '주의'로 알립니다
    (화면에서 넣는 값과 같은 범위. 검증 R-04).
    """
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


def scale_warnings(scale):
    """지금 축척에 대한 '주의'·'알림' 목록(계획 7장)."""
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
            advice = EXIF_DPI_DEFAULT_ADVICE if _is_default_dpi(value) else EXIF_DPI_ADVICE
            out.append(_notice("exif_dpi", "info", EXIF_DPI_TEXT % value, advice, details={"exif_dpi": exif}))
    elif scale.get("from") in ("file", "exif"):
        # 파일에 적힌 dpi(EXIF 후보를 쓴 것 포함)가 72·96 이면 '주의'(계획 7장, 검증 V4-05)
        dpi = scale.get("dpi")
        if dpi is not None and _is_default_dpi(dpi):
            n = int(round(dpi))
            out.append(_notice("dpi_default", "warning", DPI_DEFAULT_TEXT % n, DPI_DEFAULT_ADVICE,
                               banner=(DPI_DEFAULT_TEXT % n).rstrip("."),
                               details={"dpi": dpi, "from": scale.get("from")}))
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
    SCALE_RANGE_TEXT[origin](무엇이 안 됐는지 + 할 일)입니다. 상태를 바꾸기 전에 부릅니다.

    터무니없이 큰 dpi(예: 1e200)는 1 px 의 넓이가 0 으로 내려가 최소 면적의 px 문턱을 셀 때 0 으로 나누게 되고
    (검증 V4-08), 터무니없이 작은 dpi(예: 1e-152)는 면적의 합이 넘쳐 결과를 만들지 못합니다(검증 R-04).
    범위 안의 값은 1 px 의 넓이(mm²)와 그 역수가 모두 유한한 양수입니다."""
    if not _mm_in_range(mm):
        message, advice = SCALE_RANGE_TEXT[origin]
        raise SessionError("bad_scale", message, advice, detail="%s: mm/px = %r (쓸 수 있는 범위 %r~%r)"
                           % (detail, mm, MM_PER_PX_MIN, MM_PER_PX_MAX))
    return mm


def build_scale(body, file_info):
    """PUT 축척 요청 본문 → 새 축척 dict. 잘못된 값은 SessionError(400).

    body['method']
        'dpi'    : body['dpi'] 가 숫자(또는 [가로, 세로])이면 그 값('사용자 입력'), null 이면 파일에 적힌 dpi.
                   body['from'] 이 'exif' 이면 EXIF 의 dpi 를 씁니다(사용자가 후보를 눌렀을 때).
        'points' : body['points'] = [[x1, y1], [x2, y2]](원본 픽셀 좌표), body['real_length_mm'] = 실제 길이(mm)
        'none'   : 축척 없음(px)
    dpi 는 DPI_MIN~DPI_MAX(1~100000), 두 점 축척은 결과 mm/px 가 MM_PER_PX_MIN~MM_PER_PX_MAX(0.000254~25.4)
    안이어야 합니다. 밖이면 'bad_scale' 이고 글은 SCALE_RANGE_TEXT 의 것입니다(검증 R-04).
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
    raise _err("bad_method", detail="method: %r" % (method,))


def _same_scale(a, b):
    """계측에 쓰는 값(방법, mm/px, 두 점, 실제 길이)이 같으면 True. 출처 글만 다른 것은 같은 축척으로 봅니다."""
    keys = ("method", "mm_per_px", "points", "real_length_mm")
    return all(a.get(k) == b.get(k) for k in keys)


def _rebase_scale(scale, old_info, new_info):
    """한 번도 읽지 않은 사진의 파일 해상도가 연 뒤에 바뀌었을 때(검증 V2-01) 축척 하나를 새 파일 정보에 맞춥니다.

    파일에서 온 축척(연 때의 처음 축척 그대로이거나, '파일에 적힌 값'을 고른 것)은 새 파일의 값으로 다시 정합니다.
    EXIF 후보를 고른 축척은 새 파일의 EXIF 값으로 다시 정하고, 새 파일에 쓸 수 있는 EXIF 값이 없으면 처음 축척으로
    둡니다. 사용자가 넣은 dpi·두 점·같은 폴더에서 가져온 축척·직접 고른 '축척 없음'은 값을 그대로 두고, 함께 적어 두는
    파일 정보('파일에 적힌 값')만 새 것으로 바꿉니다. 돌려주는 값: 새 축척 dict(받은 dict 는 고치지 않습니다)."""
    if scale == initial_scale(old_info) or scale.get("from") == "file":
        return initial_scale(new_info)
    if scale.get("from") == "exif":
        try:
            return build_scale({"method": "dpi", "from": "exif"}, new_info)
        except SessionError:
            return initial_scale(new_info)
    own = _base_scale(new_info)
    out = copy.deepcopy(scale)
    out.update({"file": own["file"], "raw": own["raw"], "raw_unit": own["raw_unit"]})
    return out


def _sync_name(value):
    """본문의 'client'(화면 이름): 1~SYNC_NAME_MAX 자의 글자면 그대로, 꼴이 맞지 않으면 None(없는 것으로 봄)."""
    if isinstance(value, str) and 0 < len(value) <= SYNC_NAME_MAX:
        return value
    return None


def _sync_count(value):
    """본문의 'seq'·'opened': 0 이상의 정수(true·false·실수·글자 아님)면 그대로, 꼴이 맞지 않으면 None."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


# ---------------------------------------------------------------------------
# 사진 하나의 상태
# ---------------------------------------------------------------------------

class ImageState:
    """사진 하나의 상태. Session 의 잠금 안에서만 고칩니다.

    version·pending 은 property 입니다. 대입할 때마다 rev(사진 상태 번호)를 새로 매깁니다(대입하는 자리를 하나하나
    고치지 않아도 놓치는 곳이 없게. PHASE4_PLAN 24장). sync_* 는 순서와 무관한 설정 맞추기의 사실입니다(Session._sync_view).
    """

    @property
    def version(self):
        return self._version

    @version.setter
    def version(self, value):
        self._version = value
        self.rev = next(_REV)

    @property
    def pending(self):
        return self._pending

    @pending.setter
    def pending(self, value):
        self._pending = value
        self.rev = next(_REV)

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
        self.rev = 0
        self.version = 1
        # 분석을 기다리는 동안: {'job_id', 'kind', 'scale', 'settings', 'acks', 'since', 'by', 'warnings'}
        self.pending = None
        self.opened_at = _now_text()
        self.opened = next(_OPENED)      # 열기 번호(뺀 사진을 다시 열면 새 번호. Session.open_paths)
        self.sync_seen = {}              # 화면 이름 → 받아들인 분석 요청 번호 가운데 가장 큰 것(줄지 않음)
        self.sync_applied = {}           # 화면 이름 → 마지막으로 끝난 분석이 쥐고 있던 번호
        self.sync_fails = []             # 오류로 버려진 작업(최근 SYNC_FAILS_KEEP 개)
        self.sync_done = None            # 마지막으로 끝난 분석
        self.sync_names = collections.OrderedDict()   # 화면 이름을 쓴 차례(오래 쓰지 않은 것이 앞)
        self.sync_dirty = set()          # 재수정 5차 P1: 마지막으로 맞닿은 뒤 남이 판을 올린 화면 이름
        # 재수정 7차: 화면 이름 → 그 화면이 이 사진에 보낸 마지막 분석 요청 {'seq', 'rejected'}(서버에 닿은 차례로 마지막. 내보내기가 봄)
        self.sync_last = {}
        self.sync_scale_rej = {}         # [재수정 7차] 화면 이름 → 그 화면의 마지막 축척 요청이 거절됐으면 'srej:번호'(받아들이면 지움)
        # [재수정 7차] 화면 이름 → (lo, hi): 분석 전 사진의 작업 오류로 버려진 그 화면의 변경 번호(lo < 번호 <= hi). 다음에 받아들이는 분석
        # 요청이 그 변경을 다시 실으면 다시 얹습니다(_drop_resent. 화면도 분석 전 사진은 그 변경을 남겨 다음 [분석]에 다시 실음)
        self.sync_retry = {}

    def snapshot(self):
        return {"scale": copy.deepcopy(self.scale), "settings": copy.deepcopy(self.settings),
                "analysis": self.analysis, "user_excluded": sorted(self.user_excluded)}

    def status(self):
        if self.analysis is not None:
            arch = self.archives[self.analysis]
            return "analyzed" if arch["mm_per_px"] == self.scale.get("mm_per_px") else "stale"
        if self.error is not None:
            return "failed"
        return "ready" if self.sha256 else "new"

    def brief(self, current_id):
        return {"id": self.id, "name": self.name, "folder": self.folder, "status": self.status(),
                "version": self.version, "busy": self.pending is not None, "current": self.id == current_id,
                "error": dict(self.error) if self.error else None, "rev": self.rev}

    def read_facts(self):
        """읽기 작업이 바꾸는 값(사진 정보에 보이는 것). 바뀌면 rev 를 새로 매깁니다(Session._load_work)."""
        return (self.sha256, self.shape, self.size_bytes, list(self.read_notes),
                dict(self.error) if self.error else None, self.resolution_error)

    def sync_touch(self, client):
        """화면 이름 client 를 방금 쓴 것으로 적습니다. SYNC_NAMES_KEEP 개를 넘으면 가장 오래 쓰지 않은 이름을
        seen·applied 와 기다리는 요청의 acks·by 에서 함께 지웁니다(오류 기록 fails·끝남 done 은 그때의 사실이라 두고)."""
        self.sync_names.pop(client, None)
        self.sync_names[client] = True
        while len(self.sync_names) > SYNC_NAMES_KEEP:
            old, _ = self.sync_names.popitem(last=False)
            self.sync_seen.pop(old, None)
            self.sync_applied.pop(old, None)
            self.sync_retry.pop(old, None)
            if self._pending is not None:
                self._pending["acks"].pop(old, None)
                if old in self._pending["by"]:
                    self._pending["by"].remove(old)

    def history(self):
        return {"can_undo": bool(self.undo), "undo_text": self.undo[-1]["text"] if self.undo else "",
                "can_redo": bool(self.redo), "redo_text": self.redo[-1]["text"] if self.redo else ""}


# ---------------------------------------------------------------------------
# 세션: 열린 사진 전부
# ---------------------------------------------------------------------------

class Session:
    """열린 사진 목록과 지금 보는 사진의 메모리, 작업 줄, 내보내기 기록.

    Session(recipe=None, results_dir=DEFAULT_RESULTS_DIR, jobs=None, app_info=None, memory_probe=None)
        recipe       : engine.load_recipe 가 돌려준 dict(None 이면 'seed_shape')
        results_dir  : 결과 폴더의 상위 폴더(이 안의 사진은 열지 않고, 내보내기는 이 안에 폴더를 만듭니다)
        jobs         : JobQueue(None 이면 새로 만듦)
        app_info     : 분석조건.json 의 'app' 에 남길 dict(None 이면 engine.library_versions())
        memory_probe : 남은 메모리(바이트)를 돌려주는 함수(시험용. None 이면 winconsole.available_memory_bytes)
    메서드는 모두 JSON 으로 쓸 수 있는 dict 를 돌려주고, 받을 수 없는 요청은 SessionError 를 냅니다.
    """

    def __init__(self, recipe=None, results_dir=DEFAULT_RESULTS_DIR, jobs=None, app_info=None, memory_probe=None):
        self.recipe = recipe if recipe is not None else engine.load_recipe("seed_shape")
        self.engine_recipe = self.recipe["engine_recipe"]
        self.results_dir = os.path.abspath(results_dir)
        self.jobs = jobs if jobs is not None else JobQueue()
        self.app_info = app_info if app_info is not None else engine.library_versions()
        self.memory_probe = memory_probe if memory_probe is not None else available_memory_bytes
        self.lock = threading.RLock()
        self.images = {}
        self.sync_clients = collections.OrderedDict()   # 재수정 5차 P1: 요청에 이름을 실어 온 화면(오래 쓰지 않은 것이 앞)
        # [재수정 6차] 내보내기 예약: (화면 이름, 예약 열쇠) → 예약. 핀: 작업 번호 → {'pend': 그 작업의 pending 사본, 'by': [(화면, 열쇠)]}
        self._reserved = collections.OrderedDict()
        self._pins = {}
        self._chained = {}    # (화면, 사진) → 그 화면의 내보내기 예약을 이미 한 번 그만두게 한 오류들(분석 오류 작업 번호, 'rej:번호',
                              # 'srej:번호')의 집합. [재수정 7차] 하나만 두면 두 오류가 번갈아 막을 수 있어 집합으로 둠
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
        # 목록의 번호: 사진을 열거나(되살리기 포함) 뺄 때 새로 매깁니다. GET /api/state 의 'rev' 는 이것과 열린 사진들의
        # rev 가운데 가장 큰 것입니다(PHASE4_PLAN 24장)
        self.list_rev = next(_REV)

    def close(self):
        self.jobs.close()

    # -- 공통 ----------------------------------------------------------------

    def default_settings(self):
        seg = self.recipe["segmentation"]
        return {"method": seg["default_method"], "value": None, "given": dict(self.recipe.get("settings") or {})}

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

    def _sync_known(self, client):
        """잠금 안에서. 화면 이름 client 를 아는 화면으로 적습니다(재수정 5차 P1). SYNC_CLIENTS_KEEP 개를 넘으면 가장 오래 쓰지
        않은 이름을 버립니다(그 이름의 '남이 바꿈' 표시도). client 가 None 이면 아무것도 하지 않습니다."""
        if client is None:
            return
        self.sync_clients.pop(client, None)
        self.sync_clients[client] = True
        while len(self.sync_clients) > SYNC_CLIENTS_KEEP:
            old, _ = self.sync_clients.popitem(last=False)
            for other in list(self.images.values()) + list(self._removed.values()):
                other.sync_dirty.discard(old)

    def _sync_changed(self, img, actors):
        """잠금 안에서, 사용자의 바꿈으로 img 의 판을 올릴 때 부릅니다(재수정 5차 P1). actors: 바꾼 화면 이름들(분석 작업이면 그 작업을
        실은 화면들) 또는 None(이름 없는 요청). 아는 화면 가운데 바꾼 이가 '그 화면 하나'가 아닌 화면에 '남이 바꿈'을 적습니다."""
        who = set(actors) if actors else None
        for name in self.sync_clients:
            if who != {name}:
                img.sync_dirty.add(name)

    def _check_line(self, img, body, client):
        """줄 명령(편집·되돌리기·다시 하기·축척)의 판정(재수정 5차 P1). client 가 없으면 예전처럼 판 번호(_check_version).
        있으면 판 번호를 보지 않고, 이 화면이 마지막으로 맞닿은 뒤 남이 판을 올렸으면 409 'other_changed'(최신 상태를 함께) — 이 거절이
        맞닿음이라 같은 명령을 다시 누르면 받습니다."""
        if client is None:
            self._check_version(img, body.get("base_version"))
            return
        if client not in self.sync_clients:
            # [재수정 6차 R5-02] 서버가 모르는 화면(열 때 이름을 싣지 않은 옛 화면, 아는 화면이 많아 밀려난 이름): 맞닿은 때를 모르므로
            # 이름 없는 요청처럼 판 번호로 판정한 뒤 아는 화면으로 적습니다(보지 못한 남의 변경을 말없이 되돌리지 않게). 판 충돌(409)도
            # 최신 상태를 함께 보내므로 맞닿음이라 적습니다(받아들였든 거절했든 같게 앎)
            try:
                self._check_version(img, body.get("base_version"))
            finally:
                self._sync_known(client)
            return
        self._sync_known(client)
        if client in img.sync_dirty:
            img.sync_dirty.discard(client)
            raise _err("other_changed", 409, extra={"state": self._info(img)})

    def _check_idle(self, img):
        if img.pending is not None:
            raise _err("busy", 409, extra={"state": self._info(img)})

    def _check_opened(self, img, body):
        """분석·축척 요청 본문의 선택 값 'opened'(열기 번호)가 0 이상의 정수인데 지금 열기 번호와 다르면 409 'stale_request'
        (목록에서 빼기 전에 떠난 요청이 다시 연 뒤에 닿음. 받아들이면 다시 연 사진에 옛 화면의 설정이 들어감). 없거나 꼴이
        맞지 않으면 보지 않습니다(옛 화면과 같게)."""
        opened = _sync_count(body.get("opened"))
        if opened is not None and opened != img.opened:
            raise _err("stale_request", 409, extra={"state": self._info(img)})

    def _is_current(self, img):
        return self._cache is not None and self._cache["id"] == img.id

    def _recipe_sg(self):
        """이 레시피의 결과에 SG 값(sg_rows)이 있는지: 엔진 레시피가 engine.SG_RECIPES(종자)의 하나이면 True."""
        return self.engine_recipe in engine.SG_RECIPES

    def _recipe_view(self):
        """GET /api/state 의 'recipe'. SG 화면 단계 A(2026-12-10)에 더한 키: 'sg'(이 레시피가 SG 값을 재는지),
        'thin_limits'(까락·지경 제거 세기의 범위와 모양 목록). 'definitions' 에는 'sg' 가 참일 때 'SG' 가 맨 뒤에
        더해집니다. 'defaults' 에는 엔진 기본값 그대로 thin_iterations(0)·thin_kernel('disk')이 들어 있습니다."""
        r = self.recipe
        sg = self._recipe_sg()
        return {"id": r.get("id"), "name": r["name"], "engine_recipe": self.engine_recipe,
                "definition": self._screen_definition(sg), "definitions": self._definitions(sg),
                "methods": list(r["segmentation"]["methods"]), "default_method": r["segmentation"]["default_method"],
                "settings": dict(r.get("settings") or {}), "setting_keys": list(engine.SETTING_KEYS),
                "defaults": dict(engine.RECIPE_DEFAULTS[self.engine_recipe]),
                "default_min_area_mm2": engine.DEFAULT_MIN_AREA_MM2,
                "sg": sg,
                # 화면의 '까락·지경 제거' 칸: 세기 정수 min~max, 모양은 화면 순서([원형 | 정사각형])
                "thin_limits": {"min": 0, "max": engine.THIN_MAX_ITERATIONS,
                                "kernels": sorted(engine.THIN_KERNELS, key=lambda k: k != "disk"),
                                "default_kernel": engine.THIN_DEFAULT_KERNEL}}

    def _settings_view(self, settings, mm_per_px):
        try:
            resolved = engine.resolve_settings(self.engine_recipe, settings["given"], mm_per_px)
        except ValueError:
            resolved = None
        return {"method": settings["method"], "value": settings["value"], "given": dict(settings["given"]),
                "resolved": resolved}

    def _min_area_view(self, settings, mm_per_px, used=None):
        if used is None:
            try:
                used = engine.min_area_preview(self.engine_recipe, settings["given"], mm_per_px)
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
                cond = engine.thin_preview(self.engine_recipe, settings["given"], mm_per_px)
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

    def _sync_view(self, img):
        """사진 정보의 'sync'(PHASE4_PLAN 24장, 모듈 설명 '순서와 무관한 설정 맞추기'). 기다리는 요청의 표시값(settings·scale·
        scale_warnings·min_area·thin)은 그 요청이 끝난 뒤의 사진 정보와 같은 함수로 만듭니다."""
        pend = img.pending
        view = None
        if pend is not None:
            mm = pend["scale"].get("mm_per_px")
            view = {"job_id": pend["job_id"], "kind": pend["kind"],
                    "settings": self._settings_view(pend["settings"], mm),
                    "scale": copy.deepcopy(pend["scale"]), "scale_warnings": scale_warnings(pend["scale"]),
                    "min_area": self._min_area_view(pend["settings"], mm), "thin": self._thin_view(pend["settings"], mm),
                    "scale_changed": pend["scale"] != img.scale,
                    "warnings": copy.deepcopy(pend["warnings"]),
                    "acks": dict(pend["acks"]), "since": pend["since"], "by": list(pend["by"])}
        return {"rev": img.rev, "opened": img.opened, "pending": view, "aid": img.analysis,
                "applied": dict(img.sync_applied), "seen": dict(img.sync_seen),
                "fails": copy.deepcopy(img.sync_fails), "done": copy.deepcopy(img.sync_done)}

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
            "settings": self._settings_view(img.settings, mm), "min_area": self._min_area_view(img.settings, mm),
            "thin": self._thin_view(img.settings, mm),
            "read_notes": list(img.read_notes), "warnings": swarn + self._read_note_notices(img.read_notes),
            "history": img.history(), "analyzed": img.analysis is not None,
            "error": dict(img.error) if img.error else None, "resolution_error": img.resolution_error,
            "sync": self._sync_view(img),
        }

    # -- 상태 보기 -------------------------------------------------------------

    def state(self, client=None):
        """GET /api/state: 열린 사진 목록, 지금 사진, 레시피, 마지막 내보내기. 'rev' 는 목록의 번호(self.list_rev)와 열린
        사진들의 rev 가운데 가장 큰 것입니다. 화면은 이 수로 늦게 온 옛 목록 답을 가립니다(PHASE4_PLAN 24장).
        client(선택, ?client=): [재수정 6차 R5-02] 화면을 열거나 되살릴 때 이름을 실으면 서버가 그 화면을 압니다(_sync_known).
        맞닿음은 아닙니다(남이 바꿨다는 표시를 지우지 않음): 그 뒤 남이 바꾼 사진의 첫 줄 명령은 409 'other_changed'."""
        client = _sync_name(client)
        with self.lock:
            self._sync_known(client)
            return {
                "app": {"program": "plantimg", "name": "식물 영상 분석기", "version": engine.VERSION},
                "recipe": self._recipe_view(),
                "images": [img.brief(self.current_id) for img in self.images.values()],
                "current": self.current_id,
                "results_dir": self.results_dir,
                "last_export": copy.deepcopy(self.last_export),
                "busy": self.jobs.busy(),
                "rev": max([self.list_rev] + [img.rev for img in self.images.values()]),
            }

    def info(self, image_id, client=None):
        """GET /api/images/<id>: 크기, 타일 단계, 축척과 출처, 설정, 판 번호, 읽기 알림, 기록 상태.
        client(선택, ?client=): state 와 같이 그 화면을 아는 화면으로 적습니다(맞닿음 아님. 재수정 6차 R5-02)."""
        client = _sync_name(client)
        with self.lock:
            img = self._img(image_id)
            self._sync_known(client)
            return self._info(img)

    def job(self, job_id):
        view = self.jobs.get(job_id)
        if view is None:
            raise SessionError("unknown_job", "이 작업 번호를 찾지 못했습니다.", "화면을 새로 고쳐 주십시오.", 404)
        return view

    # -- 열기 ----------------------------------------------------------------

    @staticmethod
    def _read_resolution(path):
        try:
            return _file_info(engine.read_resolution(path)), ""
        except (engine.ImageReadError, OSError, ValueError) as e:
            return None, str(e)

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
                    back.opened = next(_OPENED)      # 새 열기 번호: 빼기 전에 떠난 요청을 가려냄(_check_opened)
                    back.rev = next(_REV)
                    self.list_rev = next(_REV)
                    self.images[back.id] = back
                    added.append(back.brief(self.current_id))
                    restored.append(back.id)
                    continue
                self._serial += 1
                img = ImageState("p%d" % self._serial, entry, file_info, res_err)
                img.settings = self.default_settings()
                self.images[img.id] = img
                self.list_rev = next(_REV)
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
            img = self._img(image_id)
            self._check_idle(img)
            if self.jobs.active_for(image_id):
                raise _err("busy_load", 409)
            self._settle_caps(img, None)          # 이 사진의 cap 을 기다리는 예약은 빼기 직전 내용으로 정함(재수정 6차)
            ids = list(self.images)
            at = ids.index(image_id)
            del self.images[image_id]
            if self._cache is not None and self._cache["id"] == image_id:
                self._cache = None                # 픽셀과 피라미드는 간직하지 않습니다(다시 열 때 파일에서 읽음)
            if self.current_id == image_id:
                self.current_id = None
            self._removed[img.key] = img
            img.sync_last = {}                    # [재수정 7차] 화면은 뺀 사진의 요청 거절 글을 다시 열 때 넘기지 않음(R14)
            img.sync_scale_rej = {}
            img.rev = next(_REV)                  # 빼기도 사진 상태의 번호를 올립니다(다시 열면 또 오름)
            self.list_rev = next(_REV)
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

    def request_load(self, image_id, reload=False, client=None):
        """POST /api/images/<id>/load: 사진을 읽어 지금 보는 사진으로 만드는 작업. 돌려주는 값: {'job_id'}.

        reload 가 참이면 지금 보는 사진이어도 파일을 다시 읽습니다(검증 U-02: 연 뒤에 파일이 바뀌었을 때 화면의
        [다시 읽기]). 내용이 바뀌었으면 앞 분석·기록을 지우고 작업 결과의 'notice' 에 CHANGED_NOTICE 를 담습니다.
        분석 중인 사진은 다시 읽지 않습니다(SessionError 409 'busy').
        client(화면 이름, 재수정 5차 P1): 그 화면이 이 사진에 맞닿음(뒤의 줄 명령은 이 뒤에 남이 바꾼 것만 봄).
        """
        client = _sync_name(client)
        with self.lock:
            img = self._img(image_id)
            if reload:
                self._check_idle(img)
            self._sync_known(client)
            if client is not None:
                img.sync_dirty.discard(client)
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
            facts, version_before = img.read_facts(), img.version
            notice = ""
            if img.sha256 is not None and img.sha256 != digest:
                self._reset_changed(img)
                notice = CHANGED_NOTICE % img.name
            elif resolution is not None:
                self._refresh_unread(img, *resolution)
            changed = img.sha256 != digest or img.error is not None
            img.sha256 = digest
            img.size_bytes = size
            img.file_stamp = stamp
            img.shape = (int(rgb.shape[0]), int(rgb.shape[1]))
            img.read_notes = notes
            img.error = None
            if changed:
                img.version += 1
            if img.version == version_before and img.read_facts() != facts:
                img.rev = next(_REV)      # 사진 정보에 보이는 값이 판 번호 없이 바뀜: 사진 상태의 번호는 올립니다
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
        try:
            engine.resolve_settings(self.engine_recipe, given, mm_per_px)
        except ValueError as e:
            if given.get("min_area_mm2") is not None and mm_per_px is None:
                raise _err("min_area_needs_scale", detail=str(e)) from None
            raise _err("bad_settings", detail=str(e)) from None
        try:
            engine.min_area_preview(self.engine_recipe, given, mm_per_px)
        except ArithmeticError as e:
            raise _err(overflow_code, detail="%s: %s" % (type(e).__name__, e)) from None

    def set_scale(self, image_id, body):
        """PUT /api/images/<id>/scale. body: build_scale 의 설명 + 'base_version'.

        분석하기 전이면 바로 바꾸고 기록에 '축척 바꾸기'를 넣습니다. 분석한 뒤면 새 축척으로 다시 분석하는 작업을 넣고
        (최소 면적의 px 문턱이 바뀌므로) 작업이 끝날 때 축척과 결과를 함께 바꿉니다(되돌리기 한 단계).
        돌려주는 값: {'image_id', 'version', 'status', 'scale', 'warnings', 'job_id'(다시 분석할 때만, 아니면 None),
                     'history', 'min_area', 'thin'(새 축척으로 본 까락·지경 제거 보기, _thin_view. SG 화면 단계 A)}
        본문의 선택 값(PHASE4_PLAN 24장): 'client'(화면 이름) — 작업을 만들면 그 작업 줄의 sync.pending.by 에 넣습니다(번호는
        받지 않음: 축척 요청은 화면의 변경을 싣지 않습니다). 'opened'(열기 번호) — 지금 열기와 다르면 409 'stale_request'.
        """
        client = _sync_name(body.get("client"))
        with self.lock:
            img = self._img(image_id)
            try:
                out = self._set_scale(img, body, client)
            except SessionError as e:
                # [재수정 7차] 이 화면의 마지막 축척 요청이 거절됨(글이 뜨는 거절만): 보던 사진의 내보내기를 한 번 막습니다(_unseen_reject.
                # 예전에는 화면이 그 축척을 기다리던 예약을 그만둬, 거절 답이 누름 앞에 닿았는지에 따라 막거나 내보냈음)
                if client is not None and e.code not in ("stale_request", "version_conflict", "no_version"):
                    img.sync_scale_rej[client] = "srej:%d" % next(_REJ)
                raise
            if client is not None:
                img.sync_scale_rej.pop(client, None)
            return out

    def _set_scale(self, img, body, client):
        """잠금 안(set_scale 의 몸통)."""
        self._check_opened(img, body)
        self._check_line(img, body, client)
        new = build_scale(body, img.file_info)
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
                job_id = self._submit_analysis(img, "scale", new, settings, client=client)
            elif pend is not None:
                job_id = self._submit_analysis(img, "analysis", new, settings, client=client)
        elif not _same_scale(new, img.scale):
            self._settle_caps(img, client)
            before = img.snapshot()
            img.scale = new
            self._push(img, {"kind": "scale", "text": "축척 바꾸기", "before": before, "after": img.snapshot()})
            img.version += 1
            self._sync_changed(img, [client] if client else None)
        return {"image_id": img.id, "version": img.version, "status": img.status(), "scale": copy.deepcopy(new),
                "warnings": warnings_out, "job_id": job_id, "history": img.history(), "min_area": min_area,
                "thin": thin}

    def apply_scale_to_folder(self, image_id, base_version=None, client=None):
        """POST /api/images/<id>/scale/apply-folder: 이 사진의 축척을 같은 폴더의 다른 열린 사진에 적용합니다.

        base_version(이 사진의 판 번호)은 다른 편집 요청과 같이 꼭 있어야 합니다. 없거나 정수가 아니면
        SessionError(400, 'no_version'), 다르면 409 'version_conflict' 입니다(검증 SEC-09).
        [재수정 6차 R5-03] client(화면 이름)가 있으면 다른 줄 명령과 같이 _check_line 으로 판정합니다(판 번호는 보지 않고, 이 화면이
        맞닿은 뒤 남이 이 사진을 바꿨으면 409 'other_changed').
        사진마다 기록('축척 바꾸기(같은 폴더에 적용)')에 넣습니다. 이미 분석한 사진은 '다시 분석 필요'(stale)가 됩니다.
        돌려주는 값: {'applied': 적용한 장 수, 'needs_reanalysis': 다시 분석이 필요한 장 수, 'images': [사진 요약],
                     'skipped': [{'id', 'name', 'code', 'reason', 'advice'}]}
        """
        client = _sync_name(client)
        with self.lock:
            src = self._img(image_id)
            self._check_line(src, {"base_version": base_version}, client)
            targets = [i for i in self.images.values() if i.id != src.id and i.folder_key == src.folder_key]
            for i in [src] + targets:
                self._check_idle(i)
            applied, skipped = [], []
            needs = 0
            for t in targets:
                new = copy.deepcopy(src.scale)
                own = _base_scale(t.file_info)
                new.update({"file": own["file"], "raw": own["raw"], "raw_unit": own["raw_unit"],
                            "from": "folder" if new["method"] != "none" else "none",
                            "applied_from": src.name})
                if new["method"] != "none":
                    new["source"] = "%s · '%s'에서 가져옴" % (src.scale.get("source", ""), src.name)
                try:
                    self._validate_settings(t.settings, new["mm_per_px"])
                except SessionError as e:
                    skipped.append({"id": t.id, "name": t.name, "code": e.code, "reason": e.message,
                                    "advice": e.advice})
                    continue
                if _same_scale(new, t.scale):
                    continue
                self._settle_caps(t, client)
                before = t.snapshot()
                t.scale = new
                self._push(t, {"kind": "scale", "text": "축척 바꾸기(같은 폴더에 적용)", "before": before,
                               "after": t.snapshot()})
                t.version += 1
                self._sync_changed(t, [client] if client else None)
                if t.status() == "stale":
                    needs += 1
                applied.append(t.brief(self.current_id))
            return {"applied": len(applied), "needs_reanalysis": needs, "images": applied, "skipped": skipped}

    # -- 분석 ----------------------------------------------------------------

    def _parse_threshold(self, body, current):
        method = body.get("method", current["method"])
        value = body.get("value", current["value"] if method == current["method"] else None)
        if method not in self.recipe["segmentation"]["methods"]:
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
        base = self.recipe.get("settings") if reset else current["given"]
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
        if img.shape is None:
            return []
        need = int(img.shape[0]) * int(img.shape[1]) * MEMORY_BYTES_PER_PIXEL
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
        돌려주는 값: {'job_id', 'image_id', 'version', 'warnings'(남은 메모리가 모자라 보이면 '주의' 하나. 사진 정보의
                     sync.pending.warnings 와 같은 값)}
        본문의 선택 값(PHASE4_PLAN 24장): 'client'(화면 이름, 1~64자)·'seq'(0 이상의 정수) — 둘 다 맞을 때만, 판 번호를 본 뒤
        seq 가 그 화면의 sync.seen 보다 작으면 409 'stale_request'(같은 화면의 더 새 요청을 이미 받음), 받아들이면 sync.seen 과
        sync.pending.acks 에 그 번호를 적습니다. 'opened'(열기 번호) — 지금 열기와 다르면 판 번호보다 먼저 409 'stale_request'.
        """
        client = _sync_name(body.get("client"))
        seq = _sync_count(body.get("seq"))
        if client is None or seq is None:
            client = seq = None
        with self.lock:
            img = self._img(image_id)
            try:
                return self._request_analysis(img, body, client, seq)
            except SessionError as e:
                # [재수정 7차] 이 화면의 마지막 분석 요청이 거절됨(오류 글이 뜨는 거절만. stale_request 는 화면이 조용히 넘기고,
                # version_conflict 는 화면이 한 번 다시 보냄). 내보내기가 보던 사진에서 이것을 보고 한 번 막습니다(_unseen_reject)
                if client is not None and e.code not in ("stale_request", "version_conflict", "no_version"):
                    img.sync_last[client] = {"seq": seq, "rejected": True}
                raise

    def _request_analysis(self, img, body, client, seq):
        """잠금 안(request_analysis 의 몸통). [재수정 7차] 아는 화면(이름·번호가 맞고 서버가 아는 이름)의 요청은 판 번호를 보지 않습니다:
        화면은 앞 편집·축척의 답을 기다리지 않고 보내므로(서버가 창마다 cseq 차례로 받음) 실은 판 번호가 옛것일 수 있고, 판 충돌로 거절해
        다시 보내면 그 사이 누른 요청 뒤로 밀려 누른 차례가 바뀝니다. 설정은 보낸 칸만 지금 값(기다리는 요청의 값) 위에 얹으므로 판 번호가
        달라도 같은 끝입니다. 이름이 없거나 모르는 화면은 예전처럼 판 번호를 봅니다."""
        self._check_opened(img, body)
        if client is None or client not in self.sync_clients:
            self._check_version(img, body.get("base_version"))
        if client is not None and seq < img.sync_seen.get(client, 0):
            raise _err("stale_request", 409, extra={"state": self._info(img)})
        self._sync_known(client)
        body = self._drop_resent(img, body, client)
        pend = img.pending
        current = pend["settings"] if pend else img.settings
        method, value = self._parse_threshold(body, current)
        reset = body.get("reset_settings", False)
        if not isinstance(reset, bool):
            raise _err("bad_settings", detail="reset_settings: %r" % (reset,))
        given = self._parse_settings(body.get("settings"), current, reset=reset)
        scale = copy.deepcopy(pend["scale"] if pend else img.scale)
        settings = {"method": method, "value": value, "given": given}
        self._validate_settings(settings, scale["mm_per_px"])
        kind = "scale" if not _same_scale(scale, img.scale) else "analysis"
        job_id = self._submit_analysis(img, kind, scale, settings, client=client)
        if client is not None:
            img.sync_seen[client] = max(img.sync_seen.get(client, 0), seq)
            img.pending["acks"][client] = max(img.pending["acks"].get(client, 0), seq)
            img.sync_last[client] = {"seq": seq, "rejected": False}
            img.sync_retry.pop(client, None)
        return {"job_id": job_id, "image_id": img.id, "version": img.version,
                "warnings": copy.deepcopy(img.pending["warnings"])}

    def _drop_resent(self, img, body, client):
        """잠금 안. [재수정 7차] 분석 요청 본문에서, 이 화면이 앞서 보내 받아들여진 요청이 이미 실어 간 변경을 뺀 사본을 돌려줍니다.
        본문의 선택 값 'marks'({칸: 변경 번호}. 칸은 'method'·'value'·'reset'·'s:<설정 키>')가 dict 이고 화면 이름이 있을 때만 봅니다
        (없으면 본문 그대로: 옛 화면·시험 도구). 번호가 그 화면의 sync.seen(받아들인 요청 번호 가운데 가장 큰 것) 이하인 칸은 그 요청이
        이미 실어 갔으므로(화면은 요청마다 그때 받지 않은 변경을 다 실음) 다시 얹지 않습니다. 화면이 앞 답을 기다리지 않고 보내므로, 그
        사이 다른 창이 바꾼 칸이나 되돌리기가 되돌린 칸을 옛 값으로 다시 덮으면 답이 화면에 닿은 차례에 따라 끝이 갈립니다(PLAN 24.8 의 67).
        다만 분석 전 사진의 작업 오류로 버려진 변경(sync_retry)은 다시 얹습니다(화면이 남겨 다음 요청에 다시 실음). 거절된 요청이 실은
        변경은 seen 에 들지 않으므로 다시 얹습니다(예전과 같음)."""
        marks = body.get("marks")
        if client is None or not isinstance(marks, dict):
            return body
        seen = img.sync_seen.get(client, 0)
        lo, hi = img.sync_retry.get(client, (0, 0))

        def resent(slot):
            mark = _sync_count(marks.get(slot))
            return mark is not None and mark <= seen and not lo < mark <= hi

        out = dict(body)
        for key, slot in (("method", "method"), ("value", "value"), ("reset_settings", "reset")):
            if key in out and resent(slot):
                del out[key]
        raw = out.get("settings")
        if isinstance(raw, dict):
            kept = {key: val for key, val in raw.items() if not resent("s:" + str(key))}
            if kept:
                out["settings"] = kept
            else:
                del out["settings"]
        return out

    def _submit_analysis(self, img, kind, scale, settings, client=None):
        """잠금 안에서 부릅니다. 기다리는 분석이 있으면 이 작업이 밀어냅니다.

        순서와 무관한 설정 맞추기(PHASE4_PLAN 24장): 새 요청은 앞 요청이 쥔 것을 이어받습니다. 'acks' = 앞 pending 의 acks
        (없으면 sync.applied)의 사본, 'since' = 앞 것의 since(없으면 이번에 매겨진 rev: 이 사진이 바빠지기 시작한 때),
        'by' = 앞 것의 by + client(이 요청을 넣은 화면), 'warnings' = 이 요청을 받을 때의 메모리 주의(_memory_warnings)."""
        self._settle_caps(img, client)           # 남의 예약의 cap 은 이 바꿈 앞 내용으로(재수정 6차)
        prev = img.pending
        # 작업 번호는 submit 이 돌려준 뒤에야 압니다. 일꾼이 그 전에 작업을 집을 수 있으므로 번호는 holder 에 두고
        # _analysis_work 가 잠금을 쥔 뒤에 읽습니다(이 함수는 잠금 안에서 불리므로 그때는 늘 적혀 있음. 단계 8 에서 찾은
        # 드문 KeyError: 'id' 'internal' 오류와 남는 pending 을 막음)
        holder = {}
        job_id = self.jobs.submit("analyze", lambda report: self._analysis_work(img.id, holder, report),
                                  image_id=img.id, steps=3)
        holder["id"] = job_id
        by = list(prev["by"]) if prev is not None else []
        if client is not None and client not in by:
            by.append(client)
        img.pending = {"job_id": job_id, "kind": kind, "scale": copy.deepcopy(scale),
                       "settings": copy.deepcopy(settings),
                       "acks": dict(prev["acks"] if prev is not None else img.sync_applied),
                       "since": prev["since"] if prev is not None else None, "by": by,
                       "warnings": self._memory_warnings(img)}
        if prev is None:
            img.pending["since"] = img.rev
        if client is not None:
            img.sync_touch(client)
        return job_id

    def _still_mine(self, img, job_id):
        """잠금 안. 그 작업이 아직 사진의 기다리는 작업이면 True. 밀렸지만 내보내기 예약이 핀했으면 False(계산은 이어 감. 재수정 6차),
        둘 다 아니면 Superseded."""
        if img.pending is not None and img.pending["job_id"] == job_id:
            return True
        if job_id in self._pins:
            return False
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
        except BaseException as exc:
            with self.lock:
                if img.pending is not None and img.pending["job_id"] == job_id:
                    pend = img.pending
                    img.pending = None
                    self._sync_failed(img, job_id, pend, describe_error("analyze", exc))
                self._pinned_done(img, job_id, failed=True)       # 이 작업을 기다리던 내보내기 예약: 보던 사진이면 그만둠(재수정 6차)
            raise

    def _sync_failed(self, img, job_id, pend, error):
        """잠금 안에서, 기다리던 분석이 오류로 끝나 pending 을 비운 바로 뒤에 부릅니다. sync.fails 에 한 줄을 넣습니다:
        {'job_id', 'rev'(pending 을 비운 뒤의 rev), 'error'(작업 보기의 error 와 같은 dict: jobs.describe_error),
         'lost'(그 작업이 쥐고 있었으나 적용되지 못한 화면별 번호: acks 가운데 applied 보다 큰 것), 'by', 'since',
         'analyzed'(오류가 난 때 분석한 사진이었는지),
         'low'(lost 에 든 화면마다 그때의 applied: 버려진 변경은 번호가 low 보다 크고 lost 이하인 것. 재수정 7차)}.
        SYNC_FAILS_KEEP 개를 넘으면 가장 옛 것부터 버립니다. 밀려난 작업(Superseded)은 부르지 않습니다.
        [재수정 7차] low 를 싣는 까닭: 화면은 사진 상태를 건너뛰어 받을 수 있어(앞 작업의 끝남을 못 보고 오류와 그 뒤 끝남을 한 장에서
        받음) 앞 작업이 이미 적용한 변경까지 이 오류로 버려진 것으로 칠 수 있었습니다(c12-toggle2-number-error 의 합류 어김)."""
        lost = {c: n for c, n in pend["acks"].items() if n > img.sync_applied.get(c, 0)}
        low = {c: img.sync_applied.get(c, 0) for c in lost}
        img.sync_fails.append({"job_id": job_id, "rev": img.rev, "error": error, "lost": lost,
                               "by": list(pend["by"]), "since": pend["since"],
                               "analyzed": img.analysis is not None, "low": low})
        del img.sync_fails[:-SYNC_FAILS_KEEP]
        if img.analysis is None:
            # [재수정 7차] 분석 전 사진: 화면은 버려진 변경을 남겨 다음 요청에 다시 싣습니다. 그 번호는 seen 이하이므로 _drop_resent 가
            # 빼지 않게 적어 둡니다(다음에 받아들이는 요청까지. 오류가 화면에 닿기 전에 보낸 요청이든 뒤에 보낸 요청이든 같게)
            for c, n in lost.items():
                was = img.sync_retry.get(c)
                img.sync_retry[c] = (min(low[c], was[0]), max(n, was[1])) if was else (low[c], n)

    def _analysis_steps(self, img, job_id, report):
        with self.lock:
            # 밀렸지만 내보내기 예약이 핀한 작업은 핀할 때 떠 둔 자기 요청(pend)으로 계산합니다(재수정 6차)
            pin = self._pins.get(job_id)
            if img.pending is not None and img.pending["job_id"] == job_id:
                pend = copy.deepcopy(img.pending)
            elif pin is not None:
                pend = copy.deepcopy(pin["pend"])
            else:
                raise Superseded()
            rgb = self._cache["rgb"] if self._is_current(img) else None
            if self._is_current(img):
                # 앞 분석의 라벨(int32)을 엔진이 도는 동안 쥐고 있지 않습니다. 같은 라벨인지는 압축본으로 봅니다
                # (검증 SEC-10). 분석이 끝난 뒤에도 캐시에 다시 넣지 않습니다(검증 R-05).
                self._cache["labels"] = None
                self._cache["labels_aid"] = None
            path, name, digest, stamp = img.path, img.name, img.sha256, img.file_stamp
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
        report(2)
        settings = pend["settings"]
        auto = {"method": settings["method"]}
        if settings["method"] == "manual":
            auto["value"] = settings["value"]
        try:
            res = engine.analyze_image(rgb, auto=auto, mm_per_px=pend["scale"]["mm_per_px"],
                                       recipe=self.engine_recipe, settings=dict(settings["given"]))
        except ValueError as e:
            message, advice = TEXT["bad_settings"]
            raise JobError("bad_settings", message, advice, detail=str(e)) from None
        del rgb
        report(3)
        labels = res.pop("labels")
        res.pop("category_labels", None)
        outlines = encode_outlines(engine.outline_polygons(labels))
        geometry = object_geometry(labels)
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
            if not self._still_mine(img, job_id):
                # [재수정 6차] 뒤 요청에 밀렸지만 내보내기 예약이 기다리던 작업: 사진에는 적용하지 않고 계산한 내용을 그 예약에 넣습니다
                if img.analysis != prev_aid:
                    same = False
                item = {"id": img.id, "path": img.path, "name": img.name, "folder": img.folder,
                        "sha256": fresh["sha256"] if fresh is not None else img.sha256,
                        "size_bytes": fresh["size_bytes"] if fresh is not None else img.size_bytes,
                        "read_notes": list(fresh["read_notes"] if fresh is not None else img.read_notes),
                        "user_excluded": sorted(img.user_excluded) if same else [],
                        "scale": copy.deepcopy(pend["scale"]), "analyzed_at": _now_text(), "result": dict(res),
                        "packed": packed, "shape": shape, "folder_key": img.folder_key,
                        "rgb": self._cache["rgb"] if self._is_current(img) else None}
                self._pinned_done(img, job_id, item)
                raise Superseded()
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
            }
            released = []
            if not same and img.user_excluded:
                released = sorted(img.user_excluded)
                img.user_excluded = set()
            if fresh is not None:
                img.sha256 = fresh["sha256"]
                img.size_bytes = fresh["size_bytes"]
                img.read_notes = fresh["read_notes"]
                img.shape = fresh["shape"]
                img.error = None
            img.analysis = aid
            img.scale = copy.deepcopy(pend["scale"])
            img.settings = copy.deepcopy(settings)
            done_pend = img.pending
            img.sync_applied = dict(done_pend["acks"])     # 끝난 요청이 쥐고 있던 번호가 서버 설정에 적용됨
            img.pending = None
            if pend["kind"] == "scale":
                text = "축척 바꾸기"
            else:
                text = "다시 분석" if before["analysis"] is not None else "분석"
            self._push(img, {"kind": pend["kind"], "text": text, "before": before, "after": img.snapshot()})
            img.version += 1
            self._sync_changed(img, done_pend["by"])     # 재수정 5차 P1: 그 작업을 실은 화면들의 바꿈
            # 새 라벨(int32, 픽셀당 4바이트)은 캐시(_cache['labels'])에 두지 않습니다. 읽는 곳이 없고, 내보낼 때는
            # 압축본에서 사진마다 한 번씩 풀어 쓰므로 두면 같은 라벨이 두 벌이 됩니다(검증 R-05).
            out = {"image_id": img.id, "version": img.version, "status": img.status(),
                   "n_rows": len(res["rows"]), "released": released,
                   "notice": RELEASED_NOTICE % len(released) if released else "",
                   "kept_exclusions": bool(same and img.user_excluded), "history": img.history()}
            # 마지막으로 끝난 분석(PHASE4_PLAN 24장). n_rows·notice 는 작업 보기 result 와 같은 값입니다
            img.sync_done = {"job_id": job_id, "rev": img.rev, "since": done_pend["since"], "by": list(done_pend["by"]),
                             "n_rows": out["n_rows"], "notice": out["notice"]}
            self._pinned_done(img, job_id)               # 이 작업을 기다리던 내보내기 예약은 지금 사진을 뜸(재수정 6차)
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
        return parts

    def _apply(self, img, entry, forward):
        if entry["kind"] in ("exclude", "include"):
            labels = set(entry["labels"])
            if (entry["kind"] == "exclude") == forward:
                img.user_excluded |= labels
            else:
                img.user_excluded -= labels
            return ["exclusions"]
        before = img.snapshot()
        self._restore(img, entry["after"] if forward else entry["before"])
        return self._changed_parts(before, img.snapshot())

    def _edit_view(self, img, changed, done_text=""):
        return {"image_id": img.id, "version": img.version, "status": img.status(),
                "user_excluded": sorted(img.user_excluded),
                "summary": self._summary(img) if img.analysis is not None else None,
                "history": img.history(), "changed": changed, "done_text": done_text,
                "scale": copy.deepcopy(img.scale)}

    def _labels_in_result(self, img):
        return {int(r["Label"]) for r in img.archives[img.analysis]["result"]["rows"]}

    def edit(self, image_id, body):
        """POST /api/images/<id>/edit. body: {'action': 'exclude'|'include', 'labels': [번호, …], 'base_version'}.

        돌려주는 값: {'image_id', 'version', 'status', 'user_excluded', 'summary', 'history', 'changed', 'done_text',
                     'scale'}. 바뀐 것이 없으면(이미 뺀 번호를 또 빼기 등) 판 번호를 올리지 않고 changed 는 [].
        """
        action = body.get("action")
        if action not in ("exclude", "include"):
            raise _err("bad_action", detail="action: %r" % (action,))
        labels = body.get("labels")
        if (not isinstance(labels, list) or not labels
                or any(isinstance(k, bool) or not isinstance(k, int) for k in labels)):
            raise _err("bad_labels", detail="labels: %r" % (labels,))
        client = _sync_name(body.get("client"))
        aid = body.get("aid")
        with self.lock:
            img = self._img(image_id)
            self._check_line(img, body, client)
            self._check_idle(img)
            if img.analysis is None:
                raise _err("not_analyzed", 409)
            if isinstance(aid, str) and aid != img.analysis:
                # [재수정 7차] 누를 때 보던 분석(보관본 번호 aid. 사진 정보의 sync.aid)이 그 뒤 바뀜: 그 물체 번호는 다른 물체일 수 있음
                raise _err("edit_stale", 409, extra={"state": self._info(img)})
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
            self._settle_caps(img, client)
            self._apply(img, entry, True)
            self._push(img, entry)
            img.version += 1
            self._sync_changed(img, [client] if client else None)
            return self._edit_view(img, ["exclusions"], entry["text"])

    def undo(self, image_id, base_version, client=None):
        """POST /api/images/<id>/undo. 돌려주는 값은 edit 과 같습니다(done_text 는 되돌린 동작의 글).
        client(화면 이름)가 있으면 판 번호 대신 서버 기록으로 정합니다(_check_line, 재수정 5차 P1)."""
        client = _sync_name(client)
        with self.lock:
            img = self._img(image_id)
            self._check_line(img, {"base_version": base_version}, client)
            self._check_idle(img)
            if not img.undo:
                raise SessionError("nothing_to_undo", "되돌릴 것이 없습니다.",
                                   "물체를 빼거나 설정을 바꾼 뒤에 되돌릴 수 있습니다.", 409)
            self._settle_caps(img, client)
            entry = img.undo.pop()
            changed = self._apply(img, entry, False)
            img.redo.append(entry)
            img.version += 1
            self._sync_changed(img, [client] if client else None)
            return self._edit_view(img, changed, entry["text"])

    def redo(self, image_id, base_version, client=None):
        """POST /api/images/<id>/redo. 돌려주는 값은 edit 과 같습니다. client 는 undo 와 같습니다."""
        client = _sync_name(client)
        with self.lock:
            img = self._img(image_id)
            self._check_line(img, {"base_version": base_version}, client)
            self._check_idle(img)
            if not img.redo:
                raise SessionError("nothing_to_redo", "다시 할 것이 없습니다.", "되돌리기를 한 뒤에 다시 할 수 있습니다.", 409)
            self._settle_caps(img, client)
            entry = img.redo.pop()
            changed = self._apply(img, entry, True)
            img.undo.append(entry)
            img.version += 1
            self._sync_changed(img, [client] if client else None)
            return self._edit_view(img, changed, entry["text"])

    # -- 결과 보기 -------------------------------------------------------------

    @staticmethod
    def _definitions(sg):
        """화면에 보내는 정의 목록: SG 값이 있으면(sg 가 참) 네 정의(SCREEN_DEFINITIONS), 없으면 앞의 셋."""
        return list(SCREEN_DEFINITIONS if sg else IMAGEJ_DEFINITIONS)

    def _screen_definition(self, sg):
        """화면에 먼저 보이는 정의: 레시피의 기본 정의(seed_shape 는 Feret, 추천 13). 그 정의가 이 응답의 정의 목록
        (_definitions(sg))에 없으면(SG 값이 없는데 기본 정의가 'SG') 첫 정의(Feret)입니다."""
        d = self.recipe["definition"]
        names = self._definitions(sg)
        return d if d in names else names[0]

    @staticmethod
    def _has_sg(res):
        """분석 결과에 SG 값(엔진의 'sg_rows', 종자 레시피)이 있으면 True."""
        return res.get("sg_rows") is not None

    def _columns(self, unit, sg=False):
        """화면 표의 열 정의. 순서는 결과 파일의 시트 1 과 같습니다(레시피 기본 정의 먼저, SG 열은 맨 끝).

        sg 가 참이면(결과에 SG 값이 있으면) SG 여섯 열(길이 SG_L, 폭 SG_W, 장폭비 SG_LWR, 면적 SG_AS, 둘레 SG_PL,
        원형도 SG_CS. group 'SG')을 맨 끝에 더합니다(SG 화면 단계 A). 앞의 16열(Feret·타원·사각형과 정의 밖 열)은
        sg 와 상관없이 key·순서·값이 같습니다. SG 열에만 'source': 'sg' 와 'replaces'(SG_REPLACES: SG 를 고른 표에서
        맡는 ImageJ 열의 key 또는 None)가 있습니다. SG 면적(SG_AS)은 px 단위에서도 0.5 px² 단위의 값(윤곽 다각형의
        넓이)이라 자릿수를 1로 둡니다(ImageJ 면적은 픽셀 수라 0)."""
        definition = self._screen_definition(sg)
        cols = []
        for c in engine.sheet1_columns(unit, definition, sg=sg):
            if c["id"] in ("image", "Label"):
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
    def _row_values(cols, row, sg_row=None):
        """엔진 행 하나 → {열 key: 값}. 잰 값 그대로이고, 장폭비_Feret·장폭비_사각형만 이 표의 두 값으로 나눕니다
        (plantimg.export 와 같은 계산). 유한하지 않은 값은 None(JSON null)입니다.
        SG 열('source': 'sg')의 값은 같은 번호의 sg_rows 행(sg_row)의 값 그대로입니다(SG_LWR 도 다시 나누지 않음).
        잴 수 없는 물체(값 NaN)는 None 입니다."""
        values = {}
        for c in cols:
            if c.get("source") == "sg":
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

    def _result_values(self, res, cols):
        """결과의 모든 행 → {물체 번호: {열 key: 값}}(_row_values). SG 열은 같은 번호의 sg_rows 행에서 가져옵니다."""
        sg = self._sg_by_label(res)
        return {int(r["Label"]): self._row_values(cols, r, sg.get(int(r["Label"]))) for r in res["rows"]}

    def _summary(self, img, cols=None, values=None):
        arch = img.archives[img.analysis]
        res = arch["result"]
        sg = self._has_sg(res)
        cols = cols if cols is not None else self._columns(res["unit"], sg)
        if values is None:
            values = self._result_values(res, cols)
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
            "means": means, "unit": res["unit"], "definition": self._screen_definition(sg),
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
            cols = self._columns(res["unit"], sg)
            sg_rows = self._sg_by_label(res)
            flags = {int(o["label"]): list(o.get("flags") or []) for o in res.get("objects") or []}
            geom = {g["label"]: g for g in arch["geometry"]}
            values = {}
            rows = []
            for r in res["rows"]:
                label = int(r["Label"])
                sg_row = sg_rows.get(label)
                v = self._row_values(cols, r, sg_row)
                values[label] = v
                f = flags.get(label, [])
                mark = "?" if "split_suspect" in f else ("!" if ("split" in f or "edge" in f) else "")
                g = geom.get(label, {})
                draw = sg_row.get("SG_draw") if sg_row is not None else None
                rows.append({"label": label, "values": v, "flags": f, "mark": mark,
                             "user_excluded": label in img.user_excluded,
                             "bbox": g.get("bbox"), "anchor": g.get("anchor"), "area_px": g.get("area_px"),
                             "sg_lines": copy.deepcopy(draw) if isinstance(draw, dict) else None})
            auto_excluded = [{"reason": e.get("reason"), "tag": engine.EXCLUDED_TAGS.get(e.get("reason"), e.get("reason")),
                              "bbox": e.get("bbox"), "area_px": e.get("area_px"), "area_mm2": e.get("area_mm2"),
                              "centroid": e.get("centroid"), "first_pixel": e.get("first_pixel")}
                             for e in res.get("excluded") or []]
            warnings_out = []
            for w in res.get("warnings") or []:
                item = {k: copy.deepcopy(w.get(k)) for k in ("code", "level", "banner", "message", "advice", "details")}
                if item["code"] in SCREEN_ADVICE:
                    item["advice"] = SCREEN_ADVICE[item["code"]]
                item["kind"] = notice_kind(item)
                warnings_out.append(item)
            warnings_out += self._hole_notices(res.get("counts") or {})
            warnings_out += self._read_note_notices(img.read_notes)
            auto = res.get("auto_info") or {}
            objects_cond = (res.get("conditions") or {}).get("objects") or {}
            settings_view = {"method": arch["settings"]["method"], "value": arch["settings"]["value"],
                             "given": dict(arch["settings"]["given"]),
                             "resolved": {k: objects_cond.get(k) for k in engine.SETTING_KEYS}}
            return {
                "image_id": img.id, "version": img.version, "status": img.status(), "analysis_id": arch["id"],
                "analyzed_at": arch["analyzed_at"], "unit": res["unit"],
                "definition": self._screen_definition(sg), "definitions": self._definitions(sg),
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

    def outlines(self, image_id):
        """GET /api/images/<id>/outlines: (윤곽 2진 꼴 bytes(plantimg.app.viewer.encode_outlines), 판 번호)."""
        with self.lock:
            img = self._img(image_id)
            if img.analysis is None:
                raise _err("not_analyzed", 404)
            return img.archives[img.analysis]["outlines"], img.version

    # -- 내보내기 --------------------------------------------------------------

    def request_export(self, image_ids=None, definition=None, client=None, key=None, hold=None, seqs=None, cur=None,
                       ok_job=None, away=None):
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

        [재수정 6차] 내보내기 예약(docs/PHASE4_PLAN.md 24.8 의 51): client(화면 이름)와 key(그 화면이 매긴 예약 열쇠, 1~64자)를
        함께 보내면, 서버가 이 요청이 닿은 때(창마다 cseq 차례)를 [내보내기]를 누른 때로 삼아 사진마다 내보낼 내용을 정합니다.
          - hold(사진 번호 목록): 화면의 그 사진 줄에 누르기 전 명령이 남은 사진. 화면이 그 명령들을 보내고 답을 받은 뒤
            capture_export 를 보내면 그때 정합니다.
          - seqs({사진 번호: 분석 요청 번호}): 누를 때 답을 받지 못한 내 분석 요청의 가장 새 번호. 서버의 기다리는 작업이 그 번호를
            쥐었으면 그 작업에 핀, 이미 적용했으면 지금 정함, 둘 다 아니면(거절돼 다시 보낼 수 있음) capture_export 를 기다림.
          - 그 밖의 사진: 기다리는 분석이 있고 그 작업에 이 화면이 실었거나(by) 지금 보는 사진(cur)이면 그 작업에 핀, 아니면 지금 정함.
          핀: 그 작업이 끝나는 때(잠금 안)에 정합니다. 그 작업이 뒤에 온 요청에 밀려도 계산은 끝까지 하고 그 결과를 내보냅니다(서버
          사진에는 적용하지 않음). 그래서 누른 뒤의 설정 바꾸기·물체 빼기는 거절도 미룸도 없이 평소대로 보내도 내보낸 파일에 들지
          않습니다. 핀한 작업이 오류로 끝나면 예약은 오류 'export_chain' 으로 끝납니다.
        기다릴 것이 없으면 예전과 같이 바로 작업을 넣습니다. 있으면 작업 번호만 매겨(JobQueue.reserve) 돌려주고 'waiting'(기다리는
        사진 번호)을 함께 보냅니다. 다 정해지면 그 번호로 내보내기 작업을 돌리고, 넣을 사진이 없으면 작업 오류 'no_images'.
        [재수정 7차] seqs 의 요청을 받아들이지 않았으면(거절·끊김) cap 을 기다리지 않고 지금 정합니다(화면은 누른 명령을 다 누를 때 보내고
        hold 는 늘 빈 목록. 서버가 창마다 cseq 차례로 받으므로 누르기 전 명령은 이미 처리됨). cur 에 이 화면이 보낸 마지막 분석 요청이
        거절됐으면 예약을 한 번 'export_chain'(job_id 'rej:번호')으로 그만둡니다(_unseen_reject). away: 화면이 그 사진을 떠난 뒤로
        글을 띄우지 않는 내 분석 요청 번호 가운데 가장 큰 것(0 이상의 정수. 그 이하 번호의 거절로는 막지 않음).
        """
        self._check_definition(definition)
        client = _sync_name(client)
        if client is not None and isinstance(key, str) and 0 < len(key) <= 64:
            return self._reserve_export(image_ids, definition, client, key, hold, seqs, cur, ok_job, away)
        with self.lock:
            if image_ids is None:
                candidates = list(self.images.values())
            else:
                if not isinstance(image_ids, list) or not all(isinstance(i, str) for i in image_ids):
                    raise _err("bad_paths")
                candidates = [self._img(i) for i in image_ids]
            chosen, left_out = [], []
            for img in candidates:
                status = img.status()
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
            job_id = self.jobs.submit("export", lambda report: self._export_work(items, left_out, report, used),
                                      steps=2 * len(items) + 4)
            return {"job_id": job_id, "image_ids": [img.id for img in chosen], "left_out": left_out,
                    "definition": used}

    # -- 내보내기 예약(재수정 6차) ------------------------------------------------------

    def _reserve_export(self, image_ids, definition, client, key, hold, seqs, cur, ok_job=None, away=None):
        if hold is None:
            hold = []
        if seqs is None:
            seqs = {}
        if away is None:
            away = 0
        if (not isinstance(hold, list) or not all(isinstance(i, str) for i in hold) or not isinstance(seqs, dict)
                or not all(isinstance(k, str) and _sync_count(v) is not None for k, v in seqs.items())
                or (cur is not None and not isinstance(cur, str)) or (ok_job is not None and not isinstance(ok_job, str))
                or _sync_count(away) is None):
            raise _err("bad_request")
        with self.lock:
            self._sync_known(client)
            if image_ids is None:
                candidates = list(self.images.values())
            else:
                if not isinstance(image_ids, list) or not all(isinstance(i, str) for i in image_ids):
                    raise _err("bad_paths")
                candidates = [self._img(i) for i in image_ids]
            r = {"client": client, "key": key, "job_id": None, "definition": definition, "named": image_ids is not None,
                 "cur": cur, "ok_job": ok_job, "away": away, "order": [img.id for img in candidates], "items": {}, "left_out": [], "waits": {},
                 "seqs": {i: _sync_count(n) for i, n in seqs.items()}}
            chain = None
            for img in candidates:
                if img.id in hold:
                    r["waits"][img.id] = "cap"
                    continue
                s_ = r["seqs"].get(img.id)
                if s_:
                    how = self._seq_state(img, client, s_)
                    if how == "pin":
                        self._pin(r, img)
                        continue
                    # [재수정 7차 R6-04] 'wait'(받아들여지지 않음)는 cap 을 기다리지 않고 아래에서 지금 정합니다: 서버가 창마다 cseq
                    # 차례로 받으므로 누르기 전 요청은 이미 다 닿았고(거절됐거나 끊김), 화면은 cap 을 보내지 않습니다
                if img.id == cur:
                    failed = self._unseen_fail(img, r)
                    if failed is None:
                        failed = self._unseen_reject(img, r)
                    if failed is not None:                # 화면이 모르는 채 끝난 내 작업의 오류·내 요청 거절: 핀한 작업의 오류와 같게
                        chain = {"image_id": img.id, "job_id": failed}
                        continue
                if img.pending is not None and (img.id == cur or client in img.pending["by"]):
                    self._pin(r, img)
                    continue
                self._take(r, img)
            if chain is not None:
                for pin in self._pins.values():          # 이 예약의 핀은 걷습니다(작업이 끝나도 이 예약을 찾지 않게)
                    pin["by"] = [ref for ref in pin["by"] if ref != (client, key)]
                r["job_id"] = self.jobs.reserve("export", steps=4)
                self._end_reservation(r, "export_chain", chain)
                return {"job_id": r["job_id"], "image_ids": [], "left_out": [], "definition": None, "waiting": []}
            if not r["waits"]:
                items = [r["items"][i] for i in r["order"] if i in r["items"]]
                if not items:
                    raise _err("no_images", extra={"left_out": r["left_out"]})
                used = self._export_definition(definition, items)
                left_out = r["left_out"]
                job_id = self.jobs.submit("export", lambda report: self._export_work(items, left_out, report, used),
                                          steps=2 * len(items) + 4)
                return {"job_id": job_id, "image_ids": [it["id"] for it in items], "left_out": left_out,
                        "definition": used, "waiting": []}
            r["job_id"] = self.jobs.reserve("export", steps=2 * len(r["order"]) + 4)
            self._reserved[(client, key)] = r
            while len(self._reserved) > EXPORT_RESERVE_KEEP:
                _, old = self._reserved.popitem(last=False)
                self._end_reservation(old, "export_crowded")
            return {"job_id": r["job_id"], "image_ids": [i for i in r["order"] if i in r["items"] or i in r["waits"]],
                    "left_out": copy.deepcopy(r["left_out"]), "definition": None, "waiting": sorted(r["waits"])}

    def capture_export(self, key, image_id, client=None, abort=False):
        """POST /api/export/capture(재수정 6차): 예약한 내보내기의 hold 사진(또는 seqs 로 정하지 못한 사진)에서, 화면이 누르기 전의
        명령을 다 보내고 답을 받았음을 알립니다. 서버는 이때 그 사진의 내용을 정합니다(기다리는 분석에 핀하거나 지금 뜸).
        abort 가 참이면 예약을 그만둡니다(화면이 받지 않은 변경·오류 글 때문에 그만둠: 작업 오류 'export_stopped').
        모르는 예약·이미 정한 사진이면 아무것도 하지 않습니다. 돌려주는 값: {'ok', 'job_id', 'waiting'}"""
        client = _sync_name(client)
        if not isinstance(abort, bool):
            raise _err("bad_request")
        with self.lock:
            r = self._reserved.get((client, key)) if isinstance(key, str) else None
            if r is None:
                return {"ok": False, "job_id": None, "waiting": []}
            if abort:
                self._end_reservation(r, "export_stopped")
                return {"ok": True, "job_id": r["job_id"], "waiting": []}
            if r["waits"].get(image_id) == "cap":
                img = self.images.get(image_id)
                if img is None:                        # 예약 뒤에 빠진 사진은 빠질 때 이미 정했으므로 여기 오지 않습니다(지킴)
                    del r["waits"][image_id]
                    self._maybe_finish(r)
                elif self._settle_cap(r, img):
                    return {"ok": True, "job_id": r["job_id"], "waiting": []}
            return {"ok": True, "job_id": r["job_id"], "waiting": sorted(r["waits"])}

    def _settle_cap(self, r, img):
        """잠금 안(재수정 6차). 예약 r 이 cap 을 기다리던 사진 img 의 내보낼 내용을 지금 정합니다. capture_export 가 부르고, 그 사진이
        목록에서 빠지기 직전에 remove_image 도 부릅니다: 예약이 서버에 닿은 뒤에 닿은 빼기는 그 사진을 빼기 직전의 내용으로 넣습니다.
        그래서 화면이 그 사진을 hold 했는지(누를 때 축척 답을 이미 받았는지)와 무관하게 예약과 빼기가 서버에 닿은 차례로만 정해집니다
        (hold 하지 않았으면 예약 때 이미 떴으므로 같음. 재수정 6차 짝 시험 t3-scale-export+otherRemove1 이 찾음).
        누를 때 화면이 모르던 내 작업의 오류(cap 앞에 끝남)는 핀한 작업의 오류와 같게 예약을 그만둡니다. 돌려주는 값: 그만두었으면 True."""
        del r["waits"][img.id]
        s_ = r["seqs"].get(img.id)
        how = self._seq_state(img, r["client"], s_) if s_ else None
        failed = self._unseen_fail(img, r) if how != "pin" and img.id == r["cur"] else None
        if failed is not None:
            self._end_reservation(r, "export_chain", {"image_id": img.id, "job_id": failed})
            return True
        if how == "pin" or (img.pending is not None and (img.id == r["cur"] or r["client"] in img.pending["by"])):
            self._pin(r, img)
        else:
            self._take(r, img)
        self._maybe_finish(r)
        return False

    def _settle_caps(self, img, client):
        """잠금 안(재수정 6차). 남(client 가 아닌 화면. client 가 None 이면 모든 화면)의 예약 가운데 사진 img 의 cap 을 기다리는 것을
        img 를 바꾸기 직전 내용으로 정합니다. 사진을 바꾸는 곳(분석·축척 작업을 넣음, 축척 바로 바꿈, 같은 폴더에 적용, 물체 빼기·
        되돌리기·다시 하기, 목록에서 빼기)이 바꾸기 바로 앞에 부릅니다. 규칙: 예약이 서버에 닿은 뒤에 닿은 남의 바꿈은 그 예약의
        내보낸 내용에 들지 않습니다. 화면이 그 사진을 hold 했는지(누를 때 제 요청의 답을 받았는지)와 무관하게, 예약과 남의 바꿈이
        서버에 닿은 차례로만 정해집니다(hold 하지 않았으면 예약 때 이미 떴으므로 같음). 제 바꿈은 cap 앞에 닿는 것이 누르기 전
        명령이므로(사진마다 한 줄) 정하지 않습니다."""
        for r in list(self._reserved.values()):
            if r["waits"].get(img.id) == "cap" and (client is None or r["client"] != client):
                self._settle_cap(r, img)

    @staticmethod
    def _seq_state(img, client, seq):
        """잠금 안. 화면 client 의 분석 요청 번호 seq 가 서버에서 어떻게 되었는지(재수정 6차, 내보내기 예약):
        'applied'(적용됨), 'pin'(기다리는 작업이 쥠), 'lost'(그 번호를 쥔 작업이 오류로 끝남: sync.fails 의 lost. 보던 사진이면
        _unseen_fail 이 정함), 'wait'(그 밖: 거절됐거나 아직 닿지 않음)."""
        if img.sync_applied.get(client, 0) >= seq:
            return "applied"
        if img.pending is not None and img.pending["acks"].get(client, 0) >= seq:
            return "pin"
        if any(f["lost"].get(client, 0) >= seq for f in img.sync_fails):
            return "lost"
        return "wait"

    def _unseen_fail(self, img, r):
        """잠금 안. 누를 때 보던 사진(cur) img 에서, 이 화면이 실은 작업(by)이 마지막으로 끝난 분석(sync_done) 뒤에 오류로 끝났고
        그 오류가 아직 내보내기를 한 번도 막지 않았으면 그 작업 번호(재수정 6차). 한 오류는 내보내기를 한 번만 막습니다: 화면이 그
        오류 글로 [내보내기]를 막았거나(누를 때·cap 때의 func-7, 본문 ok_job) 서버가 앞 예약을 그 오류로 그만두었으면(_chained) 아님.
        그래서 그 작업의 끝이 누름 앞이었든 뒤였든, 화면이 그 끝을 받았든 아니든 같은 누름은 같게 끝납니다."""
        done_rev = img.sync_done["rev"] if img.sync_done else -1
        for f in reversed(img.sync_fails):
            if f["rev"] <= done_rev:
                return None
            if r["client"] in f["by"]:
                job_id = f["job_id"]
                if job_id == r.get("ok_job") or job_id in self._chained.get((r["client"], img.id), ()):
                    return None
                return job_id
        return None

    def _unseen_reject(self, img, r):
        """잠금 안(재수정 7차). 누를 때 보던 사진(cur) img 에 이 화면이 보낸 마지막 분석 요청(서버에 닿은 차례로)이 거절됐고(오류 글이 뜨는
        거절), 그 거절이 아직 내보내기를 한 번도 막지 않았으면 'rej:번호'. 화면은 그 거절 글을 보고도 스스로 막지 않고 보내므로(예전에는
        화면이 막아, 거절 답이 누름 앞에 닿았는지에 따라 내보내기 요청이 나가거나 말았음), 답이 언제 닿든 서버가 같은 차례로 정합니다.
        화면이 그 글을 닫았거나 막힌 것을 받았으면(ok_job) 또는 서버가 이미 그 거절로 막았으면(_chained) 아님. 그 요청을 보낸 뒤 화면이
        그 사진을 떠났으면(번호가 본문 away 이하) 화면은 그 거절 글을 띄우지 않으므로 막지 않습니다."""
        done = self._chained.get((r["client"], img.id), ())
        last = img.sync_last.get(r["client"])
        if last and last["rejected"] and last["seq"] > r.get("away", 0):
            token = "rej:%d" % last["seq"]
            if token != r.get("ok_job") and token not in done:
                return token
        # 이 화면의 마지막 축척 요청이 거절됨(축척은 보는 사진에만 보내므로 away 없음)
        token = img.sync_scale_rej.get(r["client"])
        if token is not None and token != r.get("ok_job") and token not in done:
            return token
        return None

    def _take(self, r, img, item=None):
        """잠금 안. 예약 r 에 사진 img 의 지금 내용(item 이 있으면 그것)을 넣거나, 넣지 못하면 left_out 에 적습니다(request_export 와 같은 규칙)."""
        status = img.status()
        if item is not None or (status == "analyzed" and img.pending is None):
            r["items"][img.id] = item if item is not None else self._export_item(img)
            return
        if status == "stale" or img.pending is not None:
            code = "busy_left_out" if img.pending is not None else "stale_left_out"
        elif r["named"]:
            code = "not_analyzed_left_out"
        else:
            return
        message, advice = TEXT[code]
        r["left_out"].append({"id": img.id, "name": img.name, "status": status, "code": code,
                              "reason": message, "advice": advice})

    def _pin(self, r, img):
        """잠금 안. 예약 r 이 img 의 기다리는 분석 작업이 끝날 때 그 사진을 정하게 합니다."""
        job_id = img.pending["job_id"]
        pin = self._pins.setdefault(job_id, {"pend": copy.deepcopy(img.pending), "by": []})
        pin["by"].append((r["client"], r["key"]))
        r["waits"][img.id] = ("job", job_id)

    def _pinned_done(self, img, job_id, item=None, failed=False):
        """잠금 안. 핀한 작업이 끝남(item: 밀린 작업이 뜬 내용. None 이면 지금 사진에서 뜸) 또는 오류(failed).
        오류면, 누를 때 보고 있던 사진(cur)이면 예약을 그만두고(export_chain), 다른 사진이면 지금(오류 앞의) 분석을 내보냅니다
        (화면이 그 오류를 받은 뒤 눌렀을 때 서버가 지금 사진을 내보내는 것과 같게. 재수정 6차).
        한 오류는 내보내기를 한 번만 막습니다: 같은 작업에 핀한 예약이 여럿이면 먼저 누른 것만 그만두고(그때 _chained 에 적힘) 뒤의 것은
        지금 분석을 내보냅니다(그 오류를 받은 뒤 다시 누른 것과 같게)."""
        pin = self._pins.pop(job_id, None)
        if pin is None:
            return
        for ref in pin["by"]:
            r = self._reserved.get(ref)
            if r is None or r["waits"].get(img.id) != ("job", job_id):
                continue
            if (failed and img.id == r["cur"] and job_id != r.get("ok_job")
                    and job_id not in self._chained.get((r["client"], img.id), ())):
                self._end_reservation(r, "export_chain", {"image_id": img.id, "job_id": job_id})   # 보던 사진의 분석이 오류
                continue
            del r["waits"][img.id]
            self._take(r, img, None if failed else item)  # 다른 사진의 오류: 지금(오류 앞의) 분석
            self._maybe_finish(r)

    def _maybe_finish(self, r):
        if r["waits"] or self._reserved.get((r["client"], r["key"])) is not r:
            return
        del self._reserved[(r["client"], r["key"])]
        items = [r["items"][i] for i in r["order"] if i in r["items"]]
        if not items:
            message, advice = TEXT["no_images"]
            self.jobs.fail(r["job_id"], {"code": "no_images", "message": message, "advice": advice,
                                         "left_out": copy.deepcopy(r["left_out"])})
            return
        used = self._export_definition(r["definition"], items)
        left_out = r["left_out"]
        self.jobs.start(r["job_id"], lambda report: self._export_work(items, left_out, report, used),
                        steps=2 * len(items) + 4)

    def _end_reservation(self, r, code, extra=None):
        """잠금 안. 예약을 그만두고 그 작업 번호를 오류로 끝냅니다. extra: 오류에 보탤 값(export_chain 이면 image_id·job_id:
        그 사진과 오류로 끝난 분석 작업. 화면이 그 사진의 오류 글과 맞춰 봄)."""
        if self._reserved.get((r["client"], r["key"])) is r:
            del self._reserved[(r["client"], r["key"])]
        r["waits"] = {}
        if code == "export_chain" and extra and extra.get("image_id") and extra.get("job_id"):
            self._chained.setdefault((r["client"], extra["image_id"]), set()).add(extra["job_id"])   # 한 오류는 내보내기를 한 번만 막음
        message, advice = TEXT[code]
        error = {"code": code, "message": message, "advice": advice}
        error.update(extra or {})
        self.jobs.fail(r["job_id"], error)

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
        return self.recipe["definition"]

    def _export_item(self, img):
        arch = img.archives[img.analysis]
        return {"id": img.id, "path": img.path, "sha256": img.sha256, "name": img.name, "folder": img.folder,
                "size_bytes": img.size_bytes, "user_excluded": sorted(img.user_excluded),
                "scale": copy.deepcopy(arch["scale"]), "read_notes": list(img.read_notes),
                "analyzed_at": arch["analyzed_at"], "result": dict(arch["result"]), "packed": arch["packed"],
                "shape": arch["shape"], "folder_key": img.folder_key,
                "rgb": self._cache["rgb"] if self._is_current(img) else None}

    def _export_work(self, items, left_out, report, definition=None):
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
            images.append(entry)

        def progress(done, total, text):
            # 엔진은 끝낸 단계 수(0 부터)를 알리고, 작업 줄은 '지금 하는 단계'(1 부터)를 보입니다(검증 V4-07).
            report(min(done + 1, total), text)

        if definition is None:
            definition = self.recipe["definition"]
        try:
            out = engine.export_results(images, self.results_dir, recipe_name=self.recipe["name"],
                                        definition=definition, app_info=self.app_info,
                                        progress=progress, recipe=self.recipe)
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
            self.exports[export_id] = record
            self.last_export = record
            return copy.deepcopy(record)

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
